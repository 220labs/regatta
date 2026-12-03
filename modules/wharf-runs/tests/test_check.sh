#!/usr/bin/env bash
# Tests for bin/check — scratch checkouts whose check lines run tiny scripts, a scratch slot folder;
# never the real ~/Library/Caches/check-slots.   bash modules/wharf-runs/tests/test_check.sh
# --ci (by hand; wharf-runs' check.sh passes no flag) runs only the CI scope and workflow cases, without the
# local slot/process tests.
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B7: the suites moved to tests/)
T=$(cd "$(mktemp -d)" && pwd -P); trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$T"' EXIT
fails=0
check() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
# this suite runs inside unattended /finish runs too; its cases set CLAUDE_UNATTENDED themselves
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED TURN_RELEASE
# A hand run of check.sh may set this flag; nested fixtures select their own share.
unset WHARF_RUNS_SKIP_LINUX_OK
# PyYAML, installed per user on the Macs (the workflow cases read check.yml with it): keep its site when HOME moves
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home" REGATTA_CONFIG="$T/config" CLAUDE_CONFIG_DIR="$T/claude"
mkdir -p "$HOME"
export CHECK_SLOT_DIR="$T/slots" CHECK_LOGS="$T/logs" CHECK_SLOT_POLL=0.2 CHECK_SLOTS=1 CHECK_PASS_TTL=0   # the memory off; its own cases turn it on
# wait up to 10 s for a condition
until_() { local i; for i in $(seq 1 50); do eval "$1" && return 0; sleep 0.2; done; return 1; }

# a checkout: AGENTS.md's check line, then the scripts it runs
mk() {
  local d="$T/$1"; shift; mkdir -p "$d"
  printf '# x\n\n- check: `%s` — a description after the code\n' "$1" > "$d/AGENTS.md"
  cat > "$d/ok.sh" <<'EOF'
echo "ok ran in $PWD"
EOF
  cat > "$d/fail.sh" <<'EOF'
echo "about to fail" >&2; exit 3
EOF
  cat > "$d/third.sh" <<'EOF'
#!/usr/bin/env bash
echo "third $*"
EOF
  chmod +x "$d/third.sh"
  # turn.sh: records who ran when, then holds until released or for $HOLD seconds
  cat > "$d/turn.sh" <<'EOF'
echo "${WHO:-?} start" >> "$ORDER"; echo $$ > "$ORDER.$WHO.pid"
if [ -n "${TURN_RELEASE:-}" ]; then
  while [ ! -f "$TURN_RELEASE" ]; do sleep 0.1; done
else
  sleep "${HOLD:-1}"
fi
echo "${WHO:-?} end" >> "$ORDER"
EOF
  echo "$d"
}

case "${1:-}" in --ci|"") ;; *) echo "usage: $0 [--ci]" >&2; exit 2 ;; esac
if [ "${1:-}" != --ci ]; then
echo "summary form and exit codes"
A=$(mk a 'bash ok.sh && bash fail.sh && ./third.sh --flag')
o=$("$B/check" --local "$A" --out "$T/r1"); rc=$?
check "$rc" "1" "a failed script: exit 1"
check "$(echo "$o" | head -1)" "logs: $T/r1" "the log folder is the first line printed"
check "$(sed -n 1p "$T/r1/summary" | sed -E 's/^[0-2][0-9]:[0-5][0-9] rc=0 [0-9]+s bash ok\.sh$/FORM/')" "FORM" "a line: time, rc, seconds, command"
check "$(sed -n 2p "$T/r1/summary" | sed -E 's/^.* (rc=[0-9]+) [0-9]+s (.*)$/\1 \2/')" "rc=3 bash fail.sh" "the script's own exit code"
check "$(sed -n 3p "$T/r1/summary" | sed -E 's/^.* (rc=[0-9]+) [0-9]+s (.*)$/\1 \2/')" "rc=0 ./third.sh --flag" "a command with arguments, whole"
check "$(tail -1 "$T/r1/summary")" "DONE 2/3" "then DONE passed/total"
check "$(wc -l < "$T/r1/summary" | tr -d ' ')" "4" "one line per script, one DONE"
check "$(ls "$T/r1" | tr '\n' ' ')" "01-ok.sh.log 02-fail.sh.log 03-third.sh.log summary " "one log per script, in order"
check "$(cat "$T/r1/02-fail.sh.log")" "about to fail" "a log holds the script's stderr"
check "$(cat "$T/r1/01-ok.sh.log")" "ok ran in $(cd "$A" && pwd -P)" "scripts run in the checkout"
check "$(ls "$T/slots" | grep -c slot-)" "0" "the slot is given back"
G=$(mk g 'bash ok.sh && ./third.sh')
"$B/check" --local "$G" > "$T/g.out"; check "$?" "0" "every script passed: exit 0"
check "$(tail -1 "$T/g.out")" "DONE 2/2" "DONE on stdout too"
case "$(head -1 "$T/g.out")" in "logs: $T/logs/g-"*) r=default ;; *) r="$(head -1 "$T/g.out")" ;; esac
check "$r" "default" "default log folder: \$CHECK_LOGS/<checkout>-<stamp>-<pid>"
N=$(mk n 'x'); printf '# no line\n' > "$N/AGENTS.md"
"$B/check" --local "$N" > /dev/null 2>&1; check "$?" "2" "no check line: exit 2"
"$B/check" --local "$T/nowhere" > /dev/null 2>&1; check "$?" "2" "no such checkout: exit 2"
"$B/check" --local "$G" --bogus > /dev/null 2>&1; check "$?" "2" "an unknown option: exit 2"
"$B/check" --local "$G" --only > /dev/null 2>&1; check "$?" "2" "--only with no script: exit 2"
"$B/check" --local "$G" --only --out "$T/r0" > /dev/null 2>&1; check "$?" "2" "--only with no script, then --out: exit 2, nothing run"
check "$(cat "$T/r0/summary")" "REFUSED --only needs a script" "…and the summary says why, for a caller polling it"
P=$(mk p 'x'); printf '# x\n\n- check: run the suite by hand, then compare\n' > "$P/AGENTS.md"
"$B/check" --local "$P" > /dev/null 2>&1; check "$?" "2" "a prose check line: exit 2, never run"

echo "--only"
"$B/check" --local "$A" --only fail --out "$T/r2" > /dev/null; rc=$?
check "$rc" "1" "--only the failing one: exit 1"
check "$(cut -d' ' -f2,4- "$T/r2/summary" | tr '\n' '|')" "rc=3 bash fail.sh|0/1|" "only that script ran"
"$B/check" --local "$A" --only third.sh ok.sh --out "$T/r3" > /dev/null; rc=$?
check "$rc" "0" "--only two that pass: exit 0"
check "$(cut -d' ' -f4- "$T/r3/summary" | tr '\n' '|')" "bash ok.sh|./third.sh --flag||" "in the check line's order, not the arguments'"
check "$(tail -1 "$T/r3/summary")" "DONE 2/2" "DONE counts the subset"
"$B/check" --local "$A" --only ok nope > "$T/r4.out" 2>&1; rc=$?
check "$rc" "2" "--only a name not in the line: exit 2"
check "$(grep -c 'nope: not in the check line' "$T/r4.out")" "1" "…naming it"
check "$(grep -c '^logs:' "$T/r4.out")" "0" "…before anything runs"

echo "a stale slot is reclaimed"
mkdir -p "$T/slots/slot-1"; echo 999999 > "$T/slots/slot-1/pid"; echo "Thu Jan  1 00:00:00 1970" > "$T/slots/slot-1/start"
o=$("$B/check" --local "$G" 2>&1); rc=$?
check "$rc" "0" "a slot whose pid is dead: the run goes ahead"
check "$(echo "$o" | grep -c 'reclaimed slot-1 from pid 999999, no longer running')" "1" "…and says it reclaimed it"
check "$(echo "$o" | grep -c 'waiting')" "0" "…without waiting"
sleep 60 & lp=$!   # a live process of the test's own, never the runner (AGENTS.md: stub pids)
mkdir -p "$T/slots/slot-1"; echo $lp > "$T/slots/slot-1/pid"; echo "Thu Jan  1 00:00:00 1970" > "$T/slots/slot-1/start"
o=$("$B/check" --local "$G" 2>&1)
check "$(echo "$o" | grep -c "reclaimed slot-1 from pid $lp, no longer running")" "1" "a live pid that started at another time (reused) is not the holder"
# a ps that fails for the holder: live, not reclaimed (fail closed)
mkdir -p "$T/bin" "$T/slots/slot-1"; echo $lp > "$T/slots/slot-1/pid"; echo "Thu Jan  1 00:00:00 1970" > "$T/slots/slot-1/start"
printf '#!/bin/bash\ncase " $* " in *" %s "*) exit 1 ;; esac\nexec /bin/ps "$@"\n' "$lp" > "$T/bin/ps"; chmod +x "$T/bin/ps"
PATH="$T/bin:$PATH" "$B/check" --local "$G" > "$T/psfail.out" 2>&1 & pf=$!
until_ "grep -q waiting '$T/psfail.out'"; check "$?" "0" "a holder ps cannot read is waited for, not reclaimed"
kill $lp; wait $lp 2>/dev/null; wait $pf; check "$?" "0" "…and taken once it is gone"
check "$(grep -c 'from pid '"$lp"', no longer running' "$T/psfail.out")" "1" "…saying so once"
mkdir -p "$T/slots/slot-1"; touch -t 202001010000 "$T/slots/slot-1"
o=$("$B/check" --local "$G" 2>&1)
check "$(echo "$o" | grep -c 'reclaimed slot-1 from a holder that never wrote its pid, no longer running')" "1" "no pid, older than 2 min: a crash between mkdir and the write"
mkdir -p "$T/slots/slot-1"
"$B/check" --local "$G" > "$T/young.out" 2>&1 & y=$!
until_ "grep -q waiting '$T/young.out'"; check "$?" "0" "no pid, younger than 2 min: a holder still writing, waited for"
rmdir "$T/slots/slot-1"; wait $y; check "$?" "0" "…and taken once it goes"
"$B/check" --local "$G" > /dev/null; check "$(ls -A "$T/slots/queue" | wc -l | tr -d ' ')" "0" "no ticket left in the queue"
# a run between taking its slot and dropping its ticket: one holder, never also one ahead
sleep 60 & lp=$!; ls="$(TZ=UTC LC_ALL=C ps -o lstart= -p $lp | xargs)"
mkdir -p "$T/slots/slot-1"; echo $lp > "$T/slots/slot-1/pid"; echo "$ls" > "$T/slots/slot-1/start"
printf '%s\n%s\n%s\n' "$lp" "$ls" "$G" > "$T/slots/queue/0000000001.000000.$lp"
# in the background, bounded: the old double count waited until the holder (60 s) went
CHECK_SLOTS=2 "$B/check" --local "$G" > "$T/held.out" 2>&1 & hp=$!
until_ "grep -q '^DONE\|waiting' '$T/held.out'"
check "$(grep -c waiting "$T/held.out")" "0" "a holder whose ticket is still queued is not also ahead (2026-10-27)"
check "$(grep -c '^DONE' "$T/held.out")" "1" "…and it ran"
kill $lp $hp 2>/dev/null; wait $lp $hp 2>/dev/null; rm -rf "$T/slots/slot-1" "$T/slots/queue/0000000001.000000.$lp"

echo "a slot taken, the rest queued in turn"
Q=$(mk q 'bash turn.sh')
export ORDER="$T/order"; : > "$ORDER"
WHO=A HOLD=2 "$B/check" --local "$Q" > "$T/A.out" 2>&1 & pa=$!
until_ "[ -s '$T/slots/slot-1/since' ]"   # written last since 2026-10-27, after pid and checkout
check "$(cat "$T/slots/slot-1/pid")" "$pa" "the slot holds the holder's pid"
check "$(cat "$T/slots/slot-1/checkout")" "$(cd "$Q" && pwd -P)" "…and its checkout"
WHO=B HOLD=0 "$B/check" --local "$Q" > "$T/B.out" 2>&1 & pb=$!
until_ "grep -q waiting '$T/B.out'"
WHO=C HOLD=0 "$B/check" --local "$Q" > "$T/C.out" 2>&1 & pc=$!
until_ "grep -q waiting '$T/C.out'"
check "$(grep -c "waiting for a slot — all 1 taken: pid $pa $(cd "$Q" && pwd -P) (since " "$T/B.out")" "1" "a waiter says it waits, and for whom"
check "$(grep -c '1 ahead in the queue' "$T/C.out")" "1" "the next one says how many are ahead"
wait $pa $pb $pc
check "$(tr '\n' ' ' < "$ORDER")" "A start A end B start B end C start C end " "one at a time, in order of arrival"
check "$(grep -c waiting "$T/B.out")" "1" "the wait is printed once"
check "$(tail -1 "$T/C.out")" "DONE 1/1" "the last in the queue still runs"
: > "$ORDER"
TURN_RELEASE="$T/release2" CHECK_SLOTS=2 WHO=A2 "$B/check" --local "$Q" > "$T/A2.out" 2>&1 & pa=$!
TURN_RELEASE="$T/release2" CHECK_SLOTS=2 WHO=B2 "$B/check" --local "$Q" > "$T/B2.out" 2>&1 & pb=$!
# A waiter may see the other run's ticket before its slot has a pid and print `waiting` for one poll.
# Hold both scripts until their start markers exist: overlap is the contract, regardless of that message.
until_ "[ -s '$ORDER.A2.pid' ] && [ -s '$ORDER.B2.pid' ]"
check "$?" "0" "two slots: two checks run together"
check "$(head -2 "$ORDER" | grep -c start)" "2" "…both started before either was released"
touch "$T/release2"   # release even on a timeout, so a serialized pair fails without hanging the suite
wait $pa; ra=$?; wait $pb; rb=$?
check "$ra:$rb" "0:0" "…both checks passed"

echo "the count per host, from wharf-runs/check-slots (2026-10-23)"
mkdir -p "$T/cfg/wharf-runs"; printf 'other:5\nlaptopx: 3\n*:1\n' > "$T/cfg/wharf-runs/check-slots"
: > "$ORDER"
for w in A B C; do env -u CHECK_SLOTS REGATTA_CONFIG="$T/cfg" CHECK_HOST=laptopx WHO=$w HOLD=3 "$B/check" --local "$Q" > "$T/${w}3.out" 2>&1 & eval "p$w=\$!"; done
wait $pA $pB $pC
# what matters is that all three ran at once, as the two-slot case asks of two; a `waiting` line can
# still slip into the instant between a run's mkdir and its pid, and costs one poll at most
check "$(head -3 "$ORDER" | grep -c start)" "3" "this host's line, 3: three checks run together"
: > "$ORDER"
env -u CHECK_SLOTS REGATTA_CONFIG="$T/cfg" CHECK_HOST=nobody WHO=A HOLD=2 "$B/check" --local "$Q" > "$T/A4.out" 2>&1 & pa=$!
until_ "[ -s '$T/slots/slot-1/pid' ]"
env -u CHECK_SLOTS REGATTA_CONFIG="$T/cfg" CHECK_HOST=nobody WHO=B HOLD=0 "$B/check" --local "$Q" > "$T/B4.out" 2>&1 & pb=$!
wait $pa $pb
check "$(grep -c 'all 1 taken' "$T/B4.out")" "1" "a host without a line takes *'s, 1"
env -u CHECK_SLOTS REGATTA_CONFIG="$T/none" CHECK_HOST=laptopx WHO=A HOLD=0 "$B/check" --local "$Q" > "$T/A5.out" 2>&1
check "$?" "0" "no file: the default, and the check runs"
printf 'laptopx:many\n' > "$T/cfg/wharf-runs/check-slots"
env -u CHECK_SLOTS REGATTA_CONFIG="$T/cfg" CHECK_HOST=laptopx WHO=A HOLD=0 "$B/check" --local "$Q" > "$T/A6.out" 2>&1
check "$?" "2" "a line that is no number: refused, never a guess"

echo "killed"
: > "$ORDER"
WHO=K HOLD=30 "$B/check" --local "$Q" --out "$T/rk" > "$T/K.out" 2>&1 & pk=$!
until_ "[ -s '$ORDER.K.pid' ]"; sp=$(cat "$ORDER.K.pid")
kill -TERM $pk; wait $pk; rc=$?
check "$rc" "143" "SIGTERM: exit 143"
check "$(tail -1 "$T/rk/summary")" "INTERRUPTED 0/1 by SIGTERM" "the summary says it was interrupted, not failed"
until_ "! kill -0 $sp 2>/dev/null"; check "$?" "0" "the running script is stopped with it"
check "$(ls "$T/slots" | grep -c slot-)" "0" "the slot is given back"
WHO=K9 HOLD=30 "$B/check" --local "$Q" > /dev/null 2>&1 & pk=$!
until_ "[ -s '$ORDER.K9.pid' ]"; sp=$(cat "$ORDER.K9.pid")
kill -KILL $pk; wait $pk 2>/dev/null; pkill -P $sp 2>/dev/null; kill $sp 2>/dev/null
check "$(cat "$T/slots/slot-1/pid")" "$pk" "SIGKILL: the slot stays behind"
o=$(WHO=after HOLD=0 "$B/check" --local "$Q" 2>&1)
check "$(echo "$o" | grep -c "reclaimed slot-1 from pid $pk, no longer running")" "1" "…and the next check takes it over"

echo "unattended: the check line is main's, never the branch's"
P="$T/primary"; mkdir -p "$P"; cp "$G"/*.sh "$P/"
printf -- '- check: `bash ok.sh`\n' > "$P/AGENTS.md"
( cd "$P" && git init -q && git checkout -q -b main && git add -A \
  && git -c user.name=t -c user.email=t@t commit -qm init && git worktree add -q -b claude/x "$T/wtx" main ) > /dev/null 2>&1
printf -- '- check: `bash ok.sh && bash fail.sh`\n' > "$T/wtx/AGENTS.md"
"$B/check" --local "$T/wtx" --out "$T/u1" > "$T/u1.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u1/summary")" "1:DONE 1/2" "attended: the branch's own line, its new script with it"
check "$(head -1 "$T/u1.out" | cut -c1-6)" "logs: " "…and the log folder first, as before"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u2" > "$T/u2.out" 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u2/summary")" "3:DONE 1/1" "unattended: main's line, the branch's addition not run — exit 3"
check "$(grep '^UNRUN' "$T/u2/summary")" "UNRUN bash fail.sh" "…named UNRUN, before DONE"
check "$(head -1 "$T/u2.out")" "check: unattended — the check line from main, not this branch's" "…said on the first line"
check "$(sed -n 1p "$T/u2/summary" | cut -d' ' -f4-)" "bash ok.sh" "…run in the branch's worktree"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --only fail > /dev/null 2>&1
check "$?" "2" "unattended --only a script main's line lacks: refused"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$G" --out "$T/u3" > "$T/u3.out" 2>&1; rc=$?
check "$rc:$(grep -c 'not a git checkout' "$T/u3.out")" "2:1" "unattended outside git: refused, nothing run"
check "$(cut -c1-8 "$T/u3/summary")" "REFUSED " "…written to the summary too"
# main gains a script after the branch forked: absent here, said, not a failure
printf 'echo new\n' > "$P/new.sh"; printf -- '- check: `bash ok.sh && bash new.sh`\n' > "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm more ) > /dev/null 2>&1
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u5" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u5/summary")" "3:DONE 1/1" "a script main added since the fork: not run, not counted"
check "$(grep -c '^ABSENT bash new.sh' "$T/u5/summary")" "1" "…named ABSENT"
# a `~/` path in main's line is outside the branch: expanded, run when it exists, ABSENT when not
# TL is spelled in two halves so the publish gate's home-path pattern reads no real home here
H="$T/home"; TL="~"/tools/out.sh; mkdir -p "$H/tools"; printf 'echo outside >> "%s"\n' "$T/outside.ran" > "$H/tools/out.sh"
printf -- '- check: `bash ok.sh && bash %s`\n' "$TL" > "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm home ) > /dev/null 2>&1
cp "$P/AGENTS.md" "$T/wtx/AGENTS.md"
HOME="$H" CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u6" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u6/summary")" "0:DONE 2/2" "a ~/ path main's line names: run and counted, not ABSENT"
check "$(cat "$T/outside.ran" 2>/dev/null)" "outside" "…the script under \$HOME ran"
rm "$H/tools/out.sh"
HOME="$H" CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u7" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u7/summary")" "1:DONE 1/2" "the ~/ script missing on this Mac: counted and failed, as an attended run fails"
want="rc=127 0s bash $TL — this Mac has no $H/tools/out.sh"
check "$(grep -cF "$want" "$T/u7/summary")" "1" "…rc=127, the expanded path in the line"
check "$(grep -c '^ABSENT' "$T/u7/summary")" "0" "…never ABSENT"
# the \$HOME spelling and a leading assignment resolve the same way
printf 'echo outside >> "%s"\n' "$T/outside2.ran" > "$H/tools/out.sh"
printf -- '- check: `bash ok.sh && V=a/b bash %s`\n' '$''HOME'/tools/out.sh > "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm home2 ) > /dev/null 2>&1
cp "$P/AGENTS.md" "$T/wtx/AGENTS.md"
HOME="$H" CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u8" > /dev/null 2>&1; rc=$?
check "$rc:$(tail -1 "$T/u8/summary")" "0:DONE 2/2" "a HOME-variable path behind an assignment: run and counted"
check "$(cat "$T/outside2.ran" 2>/dev/null)" "outside" "…the script under \$HOME ran"
# main's AGENTS.md a symlink (-> CLAUDE.md): the line comes from the file it names
printf -- '- check: `bash ok.sh`\n' > "$P/CLAUDE.md"; rm "$P/AGENTS.md"; ln -s CLAUDE.md "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm link ) > /dev/null 2>&1
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u9" > "$T/u9.out" 2>&1; rc=$?
check "$(grep -c 'no `- check:`' "$T/u9.out")" "0" "unattended, main's AGENTS.md a symlink: its target's line read, not refused"
check "$(sed -n 1p "$T/u9/summary" | cut -d' ' -f4-)" "bash ok.sh" "…and run"
rm "$P/AGENTS.md"; ln -s ../CLAUDE.md "$P/AGENTS.md"
( cd "$P" && git add -A && git -c user.name=t -c user.email=t@t commit -qm uplink ) > /dev/null 2>&1
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtx" --out "$T/u10" > "$T/u10.out" 2>&1; rc=$?
check "$rc:$(grep -c 'links outside its tree' "$T/u10.out")" "2:1" "…a link out of the tree: refused"

echo "the scope: a module's suite runs when its module, or one it uses, changed since main"
R="$T/scoped"
for m in a b c d; do mkdir -p "$R/modules/$m/tests" "$R/modules/$m/.claude-plugin"; printf 'echo %s\n' "$m" > "$R/modules/$m/tests/check.sh"; done
echo '{"name":"a"}' > "$R/modules/a/.claude-plugin/plugin.json"
echo '{"name":"b","dependencies":["a"]}' > "$R/modules/b/.claude-plugin/plugin.json"   # b uses a, declared
echo '{"name":"c"}' > "$R/modules/c/.claude-plugin/plugin.json"
echo '{"name":"d"}' > "$R/modules/d/.claude-plugin/plugin.json"
mkdir -p "$R/modules/d/bin" "$R/docs"; printf 'x=modules/c/bin/tool\n' > "$R/modules/d/bin/tool"   # d uses c, by path
printf 'modules/a is a fixture\n' > "$R/modules/c/tests/NOTES.md"   # a mention in prose is not use
printf 'echo always\n' > "$R/always.sh"; printf 'a doc\n' > "$R/docs/one.md"; printf 'lib\n' > "$R/modules/a/lib.txt"
printf -- '- check: `bash always.sh && bash modules/a/tests/check.sh && bash modules/b/tests/check.sh && bash modules/c/tests/check.sh && bash modules/d/tests/check.sh`\n' > "$R/AGENTS.md"
( cd "$R" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm init \
  && git worktree add -q -b claude/s "$T/wts" main ) > /dev/null 2>&1
S="$T/wts"
ran() { cut -d' ' -f4- "$1/summary" | grep -v '^$' | sed -n '/^bash/p' | tr '\n' '|'; }   # the commands run, in order
"$B/check" --local "$S" --out "$T/s0" > "$T/s0.out"; rc=$?
check "$rc:$(tail -1 "$T/s0/summary")" "0:DONE 5/5" "nothing changed since main: the whole line"
check "$(grep '^check: scope' "$T/s0.out")" "check: scope — the whole line: nothing changed since main" "…said after the logs line"
echo x > "$S/modules/a/new"   # uncommitted counts
"$B/check" --local "$S" --out "$T/s1" > "$T/s1.out"; rc=$?
check "$rc:$(tail -1 "$T/s1/summary")" "0:DONE 3/3" "a changed: its suite, b's (uses a) and the plain command; DONE counts what ran"
check "$(ran "$T/s1")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/b/tests/check.sh|" "…in the line's order"
check "$(grep '^SKIP' "$T/s1/summary" | tr '\n' '|')" "SKIP bash modules/c/tests/check.sh — no change under modules/c or what it uses since main|SKIP bash modules/d/tests/check.sh — no change under modules/d or what it uses since main|" "the suites left out: SKIP lines first, with why"
check "$(grep '^check: scope' "$T/s1.out")" "check: scope — 3 of 5 script(s): modules/a changed since main" "the scope line names what changed"
check "$(grep -c '^SKIP' "$T/s1.out")" "2" "SKIP lines on stdout too"
check "$(ls "$T/s1" | grep -c '\.log$')" "3" "one log per script that ran"
( cd "$S" && git add -A && git -c user.name=t -c user.email=t@t commit -qm a ) > /dev/null 2>&1
echo y > "$S/modules/c/new"
"$B/check" --local "$S" --out "$T/s2" > /dev/null
check "$(tail -1 "$T/s2/summary")" "DONE 5/5" "a's change committed, c's not: the branch's whole diff since main counts, not the last change's"
back() { ( cd "$S" && git reset -q --hard main && git clean -fdq ) > /dev/null 2>&1; }   # the fixture branch as main again
back; echo y > "$S/modules/c/new"
"$B/check" --local "$S" --out "$T/s2b" > /dev/null
check "$(ran "$T/s2b")" "bash always.sh|bash modules/c/tests/check.sh|bash modules/d/tests/check.sh|" "c changed: c's suite and d's (names modules/c in its code), not a's or b's"
check "$(grep -c '^SKIP' "$T/s2b/summary")" "2" "…the other two skipped"
back; printf 'more\n' >> "$S/docs/one.md"
"$B/check" --local "$S" --out "$T/s3" > /dev/null
check "$(ran "$T/s3")" "bash always.sh|" "a docs/ change: only the plain command"
check "$(tail -1 "$T/s3/summary")" "DONE 1/1" "…DONE 1/1"
back; printf 'a line\n' >> "$S/AGENTS.md"
"$B/check" --local "$S" --out "$T/s4" > "$T/s4.out"
check "$(ran "$T/s4")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/c/tests/check.sh|bash modules/d/tests/check.sh|" "a root Markdown file: the suites of the modules that depend on nothing (the core's), not b's"
check "$(grep '^check: scope' "$T/s4.out")" "check: scope — 4 of 5 script(s): a root Markdown file changed since main" "…said so"
back; printf 'x\n' > "$S/stray.txt"
"$B/check" --local "$S" --out "$T/s5" > "$T/s5.out"
check "$(tail -1 "$T/s5/summary")" "DONE 5/5" "a file outside modules/ that is not Markdown, docs/ or .github/: the whole line"
check "$(grep '^check: scope' "$T/s5.out")" "check: scope — the whole line: stray.txt changed, outside modules/" "…naming it"
back; mkdir -p "$S/.github"; printf 'x\n' > "$S/.github/w.yml"
"$B/check" --local "$S" --out "$T/s5b" > /dev/null
check "$(tail -1 "$T/s5b/summary")" "DONE 1/1" "a .github/ change: only the plain command"
back; mkdir -p "$S/.c"; printf 'x\n' > "$S/.c/list"
"$B/check" --local "$S" --out "$T/s5c" > /dev/null
check "$(ran "$T/s5c")" "bash always.sh|bash modules/c/tests/check.sh|" "a .<module>/ folder is that module's: its own suite, not its users'"
back; echo z > "$S/modules/a/new"
"$B/check" --local "$S" --full --out "$T/s6" > "$T/s6.out"
check "$(tail -1 "$T/s6/summary"):$(grep '^check: scope' "$T/s6.out")" "DONE 5/5:check: scope — the whole line (--full)" "--full: the whole line, whatever changed"
"$B/check" --local "$S" --only modules/c/tests/check.sh --out "$T/s7" > "$T/s7.out"
check "$(ran "$T/s7"):$(grep -c '^check: scope' "$T/s7.out")" "bash modules/c/tests/check.sh|:0" "--only: what is named runs, no scope"
"$B/check" --local "$G" --out "$T/s8" > "$T/s8.out"
check "$(tail -1 "$T/s8/summary"):$(grep -c '^check: scope' "$T/s8.out")" "DONE 2/2:0" "no modules/ or no git: the whole line, as before"
back; ( cd "$S" && git mv -q modules/a/lib.txt modules/c/moved.txt ) > /dev/null 2>&1
"$B/check" --local "$S" --out "$T/s9" > /dev/null
check "$(tail -1 "$T/s9/summary")" "DONE 5/5" "a file moved out of a module (uncommitted): the module it left changed too, and what uses it"
( cd "$S" && git -c user.name=t -c user.email=t@t commit -qm mv ) > /dev/null 2>&1
"$B/check" --local "$S" --out "$T/s9b" > /dev/null
check "$(tail -1 "$T/s9b/summary")" "DONE 5/5" "…committed as a rename: the same"
back; printf 'x\n' > "$S/modules/a/tests/helper.txt"
"$B/check" --local "$S" --out "$T/s10" > /dev/null
check "$(ran "$T/s10")" "bash always.sh|bash modules/a/tests/check.sh|" "a change under a module's tests/: its own suite, not its users'"
back; printf 'x\n' >> "$S/modules/a/README.md"
"$B/check" --local "$S" --out "$T/s10b" > /dev/null
check "$(ran "$T/s10b")" "bash always.sh|bash modules/a/tests/check.sh|" "a module's Markdown: the same"
back; mkdir -p "$S/modules/a/skills/x"; printf 'a skill\n' > "$S/modules/a/skills/x/SKILL.md"
"$B/check" --local "$S" --out "$T/s10c" > /dev/null
check "$(ran "$T/s10c")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/b/tests/check.sh|" "…but a skill or an agent file is behaviour: its users' suites run"
back; rm -rf "$S/modules/c"
"$B/check" --local "$S" --out "$T/s11" > /dev/null
check "$(grep -c '^SKIP' "$T/s11/summary"):$(grep -c 'modules/d/tests/check.sh' "$T/s11/summary")" "2:1" "a module removed: its users' suites run (d names modules/c), the rest skip"
back
U="$T/core"
for m in core p q; do mkdir -p "$U/modules/$m/tests" "$U/modules/$m/.claude-plugin"; printf 'echo %s\n' "$m" > "$U/modules/$m/tests/check.sh"; done
echo '{"name":"core"}' > "$U/modules/core/.claude-plugin/plugin.json"
echo '{"name":"p","dependencies":["core"]}' > "$U/modules/p/.claude-plugin/plugin.json"
echo '{"name":"q","dependencies":["core"]}' > "$U/modules/q/.claude-plugin/plugin.json"
printf 'echo gate %s\n' '"$@"' > "$U/gate.sh"
printf -- '- check: `bash modules/core/tests/check.sh && bash modules/p/tests/check.sh && bash modules/q/tests/check.sh && bash gate.sh --ref HEAD`\n' > "$U/AGENTS.md"
( cd "$U" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm init \
  && git worktree add -q -b claude/u "$T/wtu" main ) > /dev/null 2>&1
echo x > "$T/wtu/modules/p/new"
"$B/check" --local "$T/wtu" --out "$T/s12" > "$T/s12.out"
check "$(ran "$T/s12")" "bash modules/core/tests/check.sh|bash modules/p/tests/check.sh|bash gate.sh --ref HEAD|" "a module every other module declares (the core) runs on any change under modules/: its suite checks them all"
check "$(grep -c 'modules/core checks every module' "$T/s12.out")" "0" "…said in the summary's reason, not the scope line"

echo "the scope map: .claude/check-scope.json, for a line that is not one suite per module (check-scope-repos, 2026-11-24; regatta#159's cases)"
V="$T/mapped"; mkdir -p "$V/hooks" "$V/bin" "$V/lib" "$V/docs" "$V/.claude"
printf 'echo lint\n' > "$V/lint.sh"; printf 'echo hooks\n' > "$V/hooks/test_hooks.sh"; printf 'echo tool\n' > "$V/bin/test_tool.sh"
printf 'h\n' > "$V/hooks/h.py"; printf 't\n' > "$V/bin/tool"; printf 'l\n' > "$V/lib/a.py"; printf 'd\n' > "$V/docs/d.md"
printf -- '- check: `bash lint.sh && bash hooks/test_hooks.sh && bash bin/test_tool.sh`\n' > "$V/AGENTS.md"
cat > "$V/.claude/check-scope.json" <<'J'
{"commands": {"hooks/test_hooks.sh": ["hooks/"], "test_tool": ["bin/tool*", "lib/*.py"]},
 "untested": ["docs/", "*.md"]}
J
( cd "$V" && git init -q && git checkout -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm init \
  && git worktree add -q -b claude/v "$T/wtv" main ) > /dev/null 2>&1
W="$T/wtv"
vback() { ( cd "$W" && git reset -q --hard main && git clean -fdq ) > /dev/null 2>&1; }
"$B/check" --local "$W" --out "$T/v0" > "$T/v0.out"
check "$(tail -1 "$T/v0/summary"):$(grep '^check: scope' "$T/v0.out")" "DONE 3/3:check: scope — the whole line: nothing changed since main" "a map, nothing changed: the whole line"
echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v1" > "$T/v1.out"
check "$(ran "$T/v1")" "bash lint.sh|bash hooks/test_hooks.sh|" "a path a command's glob claims (a trailing /: the folder): that command, and every command the map does not name"
check "$(grep '^SKIP' "$T/v1/summary")" "SKIP bash bin/test_tool.sh — no change in what .claude/check-scope.json gives it since main" "…the other named one skipped, with why"
check "$(grep '^check: scope' "$T/v1.out")" "check: scope — 2 of 3 script(s): hooks/h.py changed since main" "…the scope line names the path"
vback; echo x >> "$W/lib/a.py"; echo y >> "$W/bin/tool"
"$B/check" --local "$W" --out "$T/v2" > "$T/v2.out"
check "$(ran "$T/v2")" "bash lint.sh|bash bin/test_tool.sh|" "a key by basename without .sh; a * glob"
check "$(grep '^check: scope' "$T/v2.out")" "check: scope — 2 of 3 script(s): bin/tool and 1 more changed since main" "…more than one path: the first and a count"
vback; echo x >> "$W/docs/d.md"; echo x >> "$W/AGENTS.md"
"$B/check" --local "$W" --out "$T/v3" > /dev/null
check "$(ran "$T/v3"):$(tail -1 "$T/v3/summary")" "bash lint.sh|:DONE 1/1" "paths the untested globs match: only the commands the map does not name"
vback; echo x > "$W/stray.txt"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v4" > "$T/v4.out"
check "$(tail -1 "$T/v4/summary")" "DONE 3/3" "a path no glob claims: the whole line (a wrong map fails safe)"
check "$(grep '^check: scope' "$T/v4.out")" "check: scope — the whole line: stray.txt changed, which no command in .claude/check-scope.json claims" "…naming it"
vback; printf '{"commands": {"gone.sh": ["x/"], "test_tool": ["bin/"]}}\n' > "$W/.claude/check-scope.json"
"$B/check" --local "$W" --out "$T/v5" > "$T/v5.out"
check "$(tail -1 "$T/v5/summary")" "DONE 3/3" "the map itself changed, unclaimed: the whole line"
check "$(grep '^check: note' "$T/v5.out")" "check: note — .claude/check-scope.json names gone.sh, which the check line has not" "a key that names no command of the line: said"
vback; printf '{"commands": [' > "$W/.claude/check-scope.json"
"$B/check" --local "$W" --out "$T/v6" > "$T/v6.out"; rc=$?
check "$rc:$(tail -1 "$T/v6/summary")" "0:DONE 3/3" "a map that cannot be read: the whole line, and the check still runs"
check "$(grep -c '^check: scope — the whole line: .claude/check-scope.json could not be read' "$T/v6.out")" "1" "…said"
vback; printf '{"commands": {"test_tool": "bin/"}}\n' > "$W/.claude/check-scope.json"
"$B/check" --local "$W" --out "$T/v6b" > "$T/v6b.out"
check "$(grep -c 'could not be read (not {' "$T/v6b.out")" "1" "a map of the wrong shape (a glob not in a list): the same"
vback; rm "$W/.claude/check-scope.json"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v7" > "$T/v7.out"
check "$(tail -1 "$T/v7/summary"):$(grep -c '^check: scope' "$T/v7.out")" "DONE 3/3:0" "no map and no modules/: the whole line, no scope said"
vback; printf '{"commands": {"test_tool": ["bin/"]}, "untested": [".claude/", "stray.txt"]}\n' > "$W/.claude/check-scope.json"; echo x > "$W/stray.txt"
"$B/check" --local "$W" --out "$T/v8" > /dev/null
check "$(ran "$T/v8")" "bash lint.sh|bash hooks/test_hooks.sh|" "attended: the branch's own map (it places its own change and stray.txt)"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9" > "$T/v9.out"
check "$(tail -1 "$T/v9/summary")" "DONE 3/3" "unattended: main's map, never the branch's: a branch cannot widen its own skips"
check "$(grep '^check: scope' "$T/v9.out")" "check: scope — the whole line: .claude/check-scope.json changed, which no command in main:.claude/check-scope.json claims" "…said with the ref"
vback; mkdir -p "$W/modules/x/.claude-plugin"; echo '{"name":"x"}' > "$W/modules/x/.claude-plugin/plugin.json"; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9b" > "$T/v9b.out"
check "$(tail -1 "$T/v9b/summary")" "DONE 3/3" "unattended: a modules/ folder the branch made (plugin.json and all) is no module: main's map must place it, so the whole line"
check "$(grep '^check: scope' "$T/v9b.out")" "check: scope — the whole line: modules/x/.claude-plugin/plugin.json changed, which no command in main:.claude/check-scope.json claims" "…said"
vback; printf '{"commands": {"hooks/test_hooks.sh": ["hooks/"], "gone\\nmore": ["y/"]}, "untested": [".claude/"]}\n' > "$W/.claude/check-scope.json"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v9c" > "$T/v9c.out" 2>&1; rc=$?
check "$rc:$(ran "$T/v9c")" "0:bash lint.sh|bash hooks/test_hooks.sh|bash bin/test_tool.sh|" "a map key holding a line break: no crash, its verdicts read as before"
check "$(grep '^check: note' "$T/v9c.out")" "check: note — .claude/check-scope.json names gone more, which the check line has not" "…its note on one line"
# a map that is a link: unattended, read through it, one level, as attended `cat` reads it
vback; ( cd "$V" && git mv .claude/check-scope.json scope.json && ln -s ../scope.json .claude/check-scope.json && git add -A \
  && git -c user.name=t -c user.email=t@t commit -qm link ) > /dev/null 2>&1; vback; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9d" > /dev/null
check "$(ran "$T/v9d")" "bash lint.sh|bash hooks/test_hooks.sh|" "unattended, main's map a link: the file it names is read"
( cd "$V" && rm .claude/check-scope.json && ln -s ../../elsewhere.json .claude/check-scope.json && git add -A \
  && git -c user.name=t -c user.email=t@t commit -qm uplink ) > /dev/null 2>&1; vback; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9e" > "$T/v9e.out"
check "$(tail -1 "$T/v9e/summary"):$(grep -c 'main:.claude/check-scope.json (a link out of its tree) could not be read' "$T/v9e.out")" "DONE 3/3:1" "…a link out of the tree: the whole line, said"
( cd "$V" && git reset -q --hard HEAD~2 ) > /dev/null 2>&1
vback; ln -sf nowhere.json "$W/.claude/check-scope.json"; echo x >> "$W/hooks/h.py"
"$B/check" --local "$W" --out "$T/v9f" > "$T/v9f.out"
check "$(tail -1 "$T/v9f/summary"):$(grep -c '^check: scope — the whole line: .claude/check-scope.json could not be read' "$T/v9f.out")" "DONE 3/3:1" "attended, a map that is a dangling link: a map that cannot be read, the whole line, said"
# .claude itself a link on the ref: unattended, followed one level to its folder in the tree
( cd "$V" && git mv .claude conf && ln -s conf .claude && git add -A && git -c user.name=t -c user.email=t@t commit -qm dirlink ) > /dev/null 2>&1
vback; echo x >> "$W/hooks/h.py"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$W" --out "$T/v9g" > /dev/null
check "$(ran "$T/v9g")" "bash lint.sh|bash hooks/test_hooks.sh|" "unattended, main's .claude a link: the map in the folder it names is read"
( cd "$V" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
vback
# with modules/: the module rule and the map add up
mkdir -p "$R/tools" && printf 't\n' > "$R/tools/t.sh"
printf '{"commands": {"modules/c/tests/check.sh": ["tools/"]}}\n' > "$R/.claude-scope.tmp"; mkdir -p "$R/.claude"; mv "$R/.claude-scope.tmp" "$R/.claude/check-scope.json"
( cd "$R" && git add -A && git -c user.name=t -c user.email=t@t commit -qm map ) > /dev/null 2>&1
back; echo x >> "$S/tools/t.sh"
"$B/check" --local "$S" --out "$T/v10" > "$T/v10.out"
check "$(ran "$T/v10")" "bash always.sh|bash modules/c/tests/check.sh|" "modules/ and a map: a path outside modules/ the map gives a module's suite runs that suite alone"
back; echo x >> "$S/tools/t.sh"; echo x > "$S/modules/a/new"
"$B/check" --local "$S" --out "$T/v11" > /dev/null
check "$(ran "$T/v11")" "bash always.sh|bash modules/a/tests/check.sh|bash modules/b/tests/check.sh|bash modules/c/tests/check.sh|" "…beside the module rule's own: either runs a suite"
back; printf 'more\n' >> "$S/docs/one.md"
"$B/check" --local "$S" --out "$T/v12" > "$T/v12.out"
check "$(tail -1 "$T/v12/summary"):$(grep '^check: scope' "$T/v12.out")" "DONE 5/5:check: scope — the whole line: docs/one.md changed, which no command in .claude/check-scope.json claims" "…with a map, the module rule's docs/ leniency is the map's to give: unplaced, the whole line"
back; printf 'more\n' >> "$S/docs/one.md"; printf '{"commands": {"modules/c/tests/check.sh": ["tools/"]}, "untested": ["docs/", ".claude/"]}\n' > "$S/.claude/check-scope.json"
"$B/check" --local "$S" --out "$T/v12b" > /dev/null
check "$(ran "$T/v12b")" "bash always.sh|" "…placed by its untested, as the module rule alone placed it"
back; printf 'x\n' > "$S/stray.txt"
"$B/check" --local "$S" --out "$T/v13" > "$T/v13.out"
check "$(tail -1 "$T/v13/summary"):$(grep '^check: scope' "$T/v13.out")" "DONE 5/5:check: scope — the whole line: stray.txt changed, which no command in .claude/check-scope.json claims" "…and a path neither places runs the whole line"
# check_scope.py itself: no CHECK_MAP_SRC, no map, whatever the checkout holds (share.sh's road: regatta's PR CI
# judges by the module rule alone, unchanged)
sc() { CHECK_CMDS="$(printf '%s\n' "bash always.sh" "bash modules/c/tests/check.sh")" python3 "$B/check_scope.py" "$R" main "$@"; }
check "$(sc tools/t.sh | head -1)" "SCOPE	the whole line: tools/t.sh changed, outside modules/" "check_scope.py with no CHECK_MAP_SRC: the module rule alone, the checkout's map unread"
check "$(CHECK_MAP_SRC=m CHECK_MAP="$(cat "$R/.claude/check-scope.json")" sc tools/t.sh | tr '\n' '|')" \
  "SCOPE	2 of 2 script(s): tools/t.sh changed since main|RUN	not a module's suite: runs every time|RUN	tools/t.sh changed, which m gives it|" "…given the map, its verdicts"
# keys: a command led by an assignment names its script; the whole command names it too
N="$T/nomods"; mkdir -p "$N/docs"
nc() { CHECK_CMDS="$(printf '%s\n' "V=1 bash x/one.sh --fast" "python3 two.py check ." "bash three.sh")" CHECK_MAP_SRC=m CHECK_MAP="$1" \
  python3 "$B/check_scope.py" "$N" main "$2" | sed 1d | cut -f1 | tr '\n' ' '; }
check "$(nc '{"commands": {"one": ["a/"], "python3 two.py check .": ["b/"], "three.sh": ["c/"]}}' a/f)" "RUN SKIP SKIP " "a key by basename past a NAME=value word; one by the whole command"
check "$(nc '{"commands": {"one": ["a/"], "python3 two.py check .": ["b/"], "three.sh": ["c/"]}}' b/f)" "SKIP RUN SKIP " "…the whole command's globs"
check "$(nc '{"commands": {"one": ["a/"]}}' docs/d.md)" "RUN RUN RUN " "no modules/: docs/ is no exception, a path the map leaves unplaced runs the whole line"
check "$(nc '{"commands": {"one": ["a/"]}, "untested": ["docs/"]}' docs/d.md)" "SKIP RUN RUN " "…placed by untested: only the commands the map does not name run"
check "$(nc '[]' a/f)" "RUN RUN RUN " "a map that is no JSON object: the whole line"
mkdir -p "$N/modules/vpc"; printf 'x\n' > "$N/modules/vpc/main.tf"
check "$(nc '{"commands": {"one": ["a/"]}}' modules/vpc/main.tf)" "RUN RUN RUN " "a plain modules/ folder (no plugin.json): no module rule, the map must place its paths"
check "$(CHECK_MAP_REF=no-such-ref nc '{"commands": {"one": ["a/"]}}' a/f)" "RUN RUN RUN " "the modules of an unreadable ref: the whole line"
# a plugin module whose suite the line lacks (a line that is one runner): the map must place its paths
mkdir -p "$N/modules/p/.claude-plugin" "$N/modules/p/bin"; echo '{"name":"p"}' > "$N/modules/p/.claude-plugin/plugin.json"
all3='"python3 two.py check .": ["b/"], "three.sh": ["c/"]'
# the JSON is made outside "$(…)": macOS bash 3.2 brace-expands a {a, b} there (AGENTS.md's Traps)
j1="{\"commands\": {\"one\": [\"a/\"], $all3}}"; j2="{\"commands\": {\"one\": [\"a/\", \"modules/p/\"], $all3}}"
check "$(nc "$j1" modules/p/bin/tool)" "RUN RUN RUN " "a plugin module with no suite on the line: the module rule leaves its path unplaced, so the whole line"
check "$(nc "$j2" modules/p/bin/tool)" "RUN SKIP SKIP " "…placed by the map: the command its glob names"
check "$(CHECK_CMDS="bash x/one.sh" CHECK_MAP_SRC=m CHECK_MAP='{"commands": []}' python3 "$B/check_scope.py" "$N" main a/f | head -1)" \
  'SCOPE	the whole line: m could not be read (not {"commands": {name: [glob, …]}, "untested": [glob, …]})' "a falsy value of the wrong shape: a map that cannot be read, not an empty one"
rm -rf "$N/modules/p"
# a key in the ~ spelling of a command led by HOME, as --only takes it; a ~ command matches its expanded path
tl="~"
hk() { HOME="$T/hm" CHECK_CMDS="$1" CHECK_MAP_SRC=m CHECK_MAP="{\"commands\": {\"$2\": [\"a/\"]}, \"untested\": [\"b/\"]}" \
  python3 "$B/check_scope.py" "$N" main b/f | sed 1d | cut -f1 | tr '\n' ' '; }
check "$(hk "bash $T/hm/x/lint.sh" "$tl/x/lint.sh")" "SKIP " "a key in the ~ spelling names a command led by HOME's path"
check "$(hk "bash $tl/x/lint.sh" "$T/hm/x/lint.sh")" "SKIP " "…and a key of the expanded path names a ~ command"
( cd "$R" && git rm -rq .claude tools && git -c user.name=t -c user.email=t@t commit -qm unmap ) > /dev/null 2>&1; back

echo "the pass memory: a script that passed on this exact tree is not run again"
export CHECK_PASS_TTL=3600
"$B/check" --local "$T/wtu" --out "$T/u1" > /dev/null; ( cd "$T/wtu" && git add -A && git -c user.name=t -c user.email=t@t commit -qm p ) > /dev/null 2>&1
"$B/check" --local "$T/wtu" --out "$T/u2" > /dev/null
check "$(grep -c '^PASSED' "$T/u2/summary"):$(grep -c 'rc=0 [0-9]*s bash gate.sh --ref HEAD' "$T/u2/summary")" "2:1" "a command naming HEAD is remembered with the commit: after a commit of the same tree it runs again, the others are PASSED"
"$B/check" --local "$T/wtu" --out "$T/u3" > /dev/null
check "$(grep -c '^PASSED' "$T/u3/summary")" "3" "…and is remembered for that commit"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtu" --out "$T/u4" > /dev/null
check "$(grep -c '^PASSED' "$T/u4/summary")" "0" "an attended pass does not answer an unattended run: the mode is in the record"
CLAUDE_UNATTENDED=dispatch "$B/check" --local "$T/wtu" --out "$T/u5" > /dev/null
check "$(grep -c '^PASSED' "$T/u5/summary")" "3" "…an unattended one does"
sleep 60 & lp=$!; mkdir -p "$T/slots/slot-1"; echo $lp > "$T/slots/slot-1/pid"; echo "$(TZ=UTC LC_ALL=C ps -o lstart= -p $lp | xargs)" > "$T/slots/slot-1/start"
"$B/check" --local "$T/wtu" --out "$T/u6" > "$T/u6.out"; rc=$?
check "$rc:$(tail -1 "$T/u6/summary"):$(grep -c waiting "$T/u6.out")" "0:DONE 3/3:0" "a run remembered whole takes no slot: DONE at once while the slot is held"
kill $lp 2>/dev/null; wait $lp 2>/dev/null; rm -rf "$T/slots/slot-1"
rm -rf "$T/logs/passed"
echo m > "$S/modules/a/new"
"$B/check" --local "$S" --out "$T/m1" > /dev/null; rc=$?
check "$rc:$(tail -1 "$T/m1/summary")" "0:DONE 3/3" "a first run: runs and passes"
check "$(ls "$T/logs/passed" | wc -l | tr -d ' ')" "1" "…remembered under \$CHECK_LOGS/passed/<tree>"
"$B/check" --local "$S" --out "$T/m2" > "$T/m2.out"; rc=$?
check "$rc:$(tail -1 "$T/m2/summary")" "0:DONE 3/3" "the same tree again: passed, nothing run"
check "$(ls "$T/m2" | grep -c '\.log$')" "0" "…no script log"
check "$(sed -n 3p "$T/m2/summary" | sed -E 's/^PASSED [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} bash always\.sh$/FORM/')" "FORM" "…a line: PASSED, when, the command"
check "$(grep -c '^PASSED' "$T/m2.out")" "3" "…on stdout too"
"$B/check" --local "$S" --fresh --out "$T/m3" > /dev/null
check "$(ls "$T/m3" | grep -c '\.log$')" "3" "--fresh: run again"
echo n > "$S/modules/a/new"
"$B/check" --local "$S" --out "$T/m4" > /dev/null
check "$(ls "$T/m4" | grep -c '\.log$')" "3" "a changed tree (uncommitted): run again"
"$B/check" --local "$S" --only modules/a/tests/check.sh --out "$T/m5" > /dev/null
check "$(grep -c '^PASSED' "$T/m5/summary")" "1" "--only: the memory still answers"
printf 'exit 4\n' > "$S/modules/a/tests/check.sh"
"$B/check" --local "$S" --out "$T/m6" > /dev/null; "$B/check" --local "$S" --out "$T/m7" > /dev/null; rc=$?
check "$rc:$(grep -c '^PASSED' "$T/m7/summary"):$(grep -c 'rc=4' "$T/m7/summary")" "1:2:1" "a failed script is not remembered: it runs again, the passed ones are not"
( cd "$S" && git checkout -q -- . ) > /dev/null 2>&1
CHECK_PASS_TTL=1 "$B/check" --local "$S" --out "$T/m8" > /dev/null; sleep 2
CHECK_PASS_TTL=1 "$B/check" --local "$S" --out "$T/m9" > /dev/null
check "$(grep -c '^PASSED' "$T/m9/summary")" "0" "a record older than CHECK_PASS_TTL is not used"
CHECK_PASS_TTL=0 "$B/check" --local "$S" --out "$T/m10" > /dev/null
check "$(grep -c '^PASSED' "$T/m10/summary")" "0" "CHECK_PASS_TTL=0: the memory is off"
CHECK_PASS_TTL=x "$B/check" --local "$S" > /dev/null 2>&1; check "$?" "2" "CHECK_PASS_TTL that is not a number: exit 2"
export CHECK_PASS_TTL=0

fi

echo "the Linux PR trigger asks the same scope: .github/ci/share.sh scope (check_scope.py)"
# The repo's own share.sh over a clone of this checkout, the base its tip, so only the case's commit
# counts. Public since free CI's S2 (.github/ci/); a copy without it says skip.
ROOT="$(cd "$B/../../.." && pwd)"
if [ -f "$ROOT/.github/ci/share.sh" ] && git -C "$ROOT" rev-parse -q --verify HEAD > /dev/null 2>&1; then
  # --shared: alternates to ROOT's objects, no hard links (--local fails across devices or where a sandbox
  # refuses links, and its output is discarded) and no copy of the object store.
  git clone -q --shared "$ROOT" "$T/sc" > /dev/null 2>&1
  mkdir -p "$T/sc/.github/ci"; cp "$ROOT/.github/ci/share.sh" "$ROOT/.github/ci/linux-ids" "$T/sc/.github/ci/"; cp "$B/check_scope.py" "$T/sc/modules/wharf-runs/bin/check_scope.py"
  ( cd "$T/sc" && git add -A && git -c user.name=t -c user.email=t@t commit -qm here --allow-empty ) > /dev/null 2>&1
  at=$(git -C "$T/sc" rev-parse HEAD)
  commit() { ( cd "$T/sc" && mkdir -p "$(dirname "$1")" && echo x >> "$1" && git add -A && git -c user.name=t -c user.email=t@t commit -qm "$1" ) > /dev/null 2>&1; }
  commit docs/scope-case.md
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "NONE no Linux suite is reached by what changed since $at" "a docs-only change: NONE, no credits"
  commit modules/helm/bin/scope-case
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at" | cut -c1-4)" "RUN " "a change under a module on the Linux list: RUN"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit .github/workflows/check.yml
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "RUN .github/workflows/check.yml changed: the CI that runs the line" "a change to the CI that holds the line: RUN"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit .github/ci/linux-tools.sh
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "RUN .github/ci/linux-tools.sh changed: the CI that runs the line" "a change to the shares' list or scripts: RUN"
  # the Macs' scope too: .github/ci/ is the shares' code, which wharf's and wharf-runs' suites test
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/ci/share.sh | head -1)" \
    "$(printf 'SCOPE\tthe whole line: .github/ci/share.sh changed, outside modules/')" "…and the session's check: the whole line, as under .circleci/"
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/ISSUE_TEMPLATE/bug.yml | grep -c '^RUN')" \
    "3" "…another .github/ file still reaches no module suite (plugin and the line's own commands, todo-md and quality, run)"
  check "$(CHECK_CMDS="$(bash "$T/sc/.github/ci/share.sh" line "$T/sc")" python3 "$B/check_scope.py" "$T/sc" "$at" .github/workflows/check.yml | grep -c '^RUN.*modules/wharf changed')" \
    "1" "…check.yml reaches wharf's suite, which reads it (its roads and trigger cases)"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit "docs/café-scope-case.md"
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at" | cut -c1-4)" "NONE" "a docs file with a non-ASCII name: NONE (paths unquoted)"
  ( cd "$T/sc" && git reset -q --hard HEAD~1 ) > /dev/null 2>&1
  commit stray-scope-case.txt
  check "$(bash "$T/sc/.github/ci/share.sh" scope "$at")" "RUN the whole line: stray-scope-case.txt changed, outside modules/" "a change outside modules/: the whole line, RUN"
  check "$(bash "$T/sc/.github/ci/share.sh" scope no-such-base > /dev/null 2>&1; echo $?)" "2" "a base it cannot read: exit 2 (the trigger runs)"
  # the list check-linux.yml's carry judges by (`pr carry --scope`, ci-linux-scope S2): the Linux list's module suites
  bash "$T/sc/.github/ci/share.sh" linux-cmds > "$T/lxc.out" 2>&1; check "$?" "0" "share.sh linux-cmds: exit 0"
  check "$(grep -c 'plugin validate' "$T/lxc.out")" "0" "…no \`plugin\` (no module's suite, left out as \`scope\` leaves it)"
  check "$(grep -cx 'bash modules/regatta/tests/check.sh' "$T/lxc.out")" "1" "…the core's suite, one command a line"
  check "$(grep -c -- '--shard' "$T/lxc.out")" "$(grep -c '^wharf-runs-' "$T/sc/.github/ci/linux-ids")" "…a shard id is its own command"
  echo "the Macs' PR job is scoped: share.sh macos --scoped (free-ci S3)"
  # A fixture repo: three module suites that each leave a `ran-<name>` file, a on the Linux list, c declaring
  # nothing, so the macOS share holds b and c. A pull request's checkout is a merge commit: HEAD^1 the base.
  mk() {   # a fresh fixture in $T/mac, base committed
    rm -rf "$T/mac"; mkdir -p "$T/mac/.circleci/parts" "$T/mac/.github/workflows" "$T/mac/.github/ci" "$T/mac/modules/wharf-runs/bin"
    cp "$ROOT/.github/ci/share.sh" "$T/mac/.github/ci/"; printf 'a\n' > "$T/mac/.github/ci/linux-ids"
    [ ! -f "$ROOT/.circleci/twin-linux.sh" ] || cp "$ROOT/.circleci/twin-linux.sh" "$T/mac/.circleci/"
    cp "$B/check_scope.py" "$T/mac/modules/wharf-runs/bin/check_scope.py"
    printf '          id: [a]\n' > "$T/mac/.circleci/parts/check-linux.yml"
    printf 'jobs:\n  check:\n    steps:\n      - name: check, the macOS share\n        run: bash .github/ci/share.sh macos --scoped\n      - name: check\n        run: |\n          bash modules/a/tests/check.sh && bash modules/b/tests/check.sh && bash modules/c/tests/check.sh\n' \
      > "$T/mac/.github/workflows/check.yml"
    for m in a b c; do
      mkdir -p "$T/mac/modules/$m/tests" "$T/mac/modules/$m/.claude-plugin" "$T/mac/modules/$m/bin"
      echo '{}' > "$T/mac/modules/$m/.claude-plugin/plugin.json"; echo x > "$T/mac/modules/$m/bin/tool"
      printf 'touch "$(dirname "$0")/../../../ran-%s"\n' "$m" > "$T/mac/modules/$m/tests/check.sh"
    done
    ( cd "$T/mac" && git init -q -b main . && git add -A && git -c user.name=t -c user.email=t@t commit -qm base ) > /dev/null 2>&1
  }
  pr() {   # <path…>: a head branch changing each path, merged --no-ff into the base, as GitHub's merge ref
    ( cd "$T/mac" && git checkout -q -b topic && for f in "$@"; do mkdir -p "$(dirname "$f")"; echo "# y" >> "$f"; done \
      && git add -A && git -c user.name=t -c user.email=t@t commit -qm head \
      && git checkout -q main && git -c user.name=t -c user.email=t@t merge -q --no-ff -m pr topic ) > /dev/null 2>&1
    # a name no root ref can match (`head` is .git/HEAD on a case-insensitive disk); no merge commit would run every case whole
    [ "$(git -C "$T/mac" rev-list --parents -n 1 HEAD | wc -w | tr -d ' ')" = 3 ] || { echo "  FAIL the fixture's pull request made no merge commit"; fails=$((fails + 1)); }
    true
  }
  ranof() { ( cd "$T/mac" && ls ran-* 2>/dev/null | sed 's/ran-//' | tr '\n' ' ' | sed 's/ $//' ); }
  mac() { ( cd "$T/mac" && bash .github/ci/share.sh macos "$@" 2>&1 ); }
  mk; pr docs/note.md
  check "$(mac --scoped | grep -c '^SKIP [bc]:')" "2" "a docs-only head: both macOS suites say SKIP"
  check "$(ranof)" "" "a docs-only head: no suite ran"
  check "$(mac --scoped | grep -E '^(SKIP|PASS|FAIL|===)' | sed -E 's/ [0-9]+s//' | grep 'SKIP b')" "SKIP b: no change under modules/b or what it uses since the pull request's base" "…the line names the suite and why"
  check "$(cd "$T/mac" && bash .github/ci/share.sh macos-scope 2>/dev/null | grep -v '^SCOPE' | cut -f1,2 | tr '\t' ' ' | tr '\n' ',')" "a SKIP,b SKIP,c SKIP," "macos-scope says it, runs nothing (a, on Linux, is judged too)"
  check "$(ranof)" "" "…and ran nothing"
  # a command outside any module's suite is a `line-<n>` id, as wharf's quality and todo-md are: it runs on every
  # change, a docs-only one included (code-quality S2; the design's risk that the Mac share's line id had no fixture)
  mk
  printf 'jobs:\n  check:\n    steps:\n      - name: check\n        run: |\n          bash modules/a/tests/check.sh && bash modules/b/tests/check.sh && bash modules/c/tests/check.sh && python3 gate.py . --base auto\n' \
    > "$T/mac/.github/workflows/check.yml"
  printf 'import sys\nassert sys.argv[1:] == [".", "--base", "auto"]\nopen("ran-line", "w").close()\n' > "$T/mac/gate.py"
  ( cd "$T/mac" && git add -A && git -c user.name=t -c user.email=t@t commit -qm gate ) > /dev/null 2>&1
  pr docs/note.md
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "line" "a docs-only head: the line's own command (line-4) runs, every suite says SKIP"
  check "$(cd "$T/mac" && bash .github/ci/share.sh macos-scope 2>/dev/null | grep '^line-4' | cut -f2,3 | tr '\t' ' ')" \
    "RUN not a module's suite: runs every time" "…macos-scope gives it its line id and says why it runs"
  mk; pr modules/c/bin/tool
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "c" "a one-module head: that module's suite runs, the other is left out"
  check "$(grep -c '^SKIP b' "$T/mac.out"):$(grep -c 'PASS.* c$' "$T/mac.out"):$(grep -c 'LINUX  a' "$T/mac.out")" "1:1:1" "…SKIP b, PASS c, a left to Linux"
  mk; pr modules/c/bin/tool
  printf 'import sys\nsys.exit(1)\n' > "$T/mac/modules/wharf-runs/bin/check_scope.py"
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b c" "a scope that cannot be read (check_scope.py fails): the whole share runs"
  check "$(grep -c 'the whole line: check_scope.py could not judge the change' "$T/mac.out")" "1" "…and says why"
  mk; pr modules/c/bin/tool; ( cd "$T/mac" && git reset -q --hard HEAD^1 ) > /dev/null 2>&1
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b c" "a head that is no merge: the whole share runs"
  check "$(grep -c 'the whole line: HEAD is not the merge of a pull request' "$T/mac.out")" "1" "…and says why"
  mk; pr .github/workflows/check.yml
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: .github/workflows/check.yml changed' "$T/mac.out")" "b c:1" "a changed workflow: the whole share runs, and says why"
  mk; pr .github/ci/share.sh
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: .github/ci/share.sh changed: the CI or the scope' "$T/mac.out")" "b c:1" "a change to the shares' own scripts: the whole share runs (share.sh does not judge its own change)"
  mk; pr stray.txt
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: stray.txt changed, outside modules/' "$T/mac.out")" "b c:1" "a change outside modules/: the whole share runs, and says why"
  mk; pr docs/note.md
  mac > /dev/null
  check "$(ranof)" "b c" "no --scoped (a push, the nightly run, a hand start run the whole line): every suite runs"
  check "$(mac bogus > /dev/null; echo $?)" "2" "an unknown flag: exit 2"
  mk; pr modules/b/tests/check.sh
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b" "a suite's own change: that suite alone"
  check "$(grep -c '^SKIP c:' "$T/mac.out"):$(grep -c 'PASS.* b$' "$T/mac.out")" "1:1" "…SKIP c, PASS b"
  mk; pr modules/wharf-runs/bin/check_scope.py
  mac --scoped > "$T/mac.out"
  check "$(ranof)" "b c" "a change to check_scope.py itself: the whole share runs (a scope does not judge its own change)"
  check "$(grep -c 'the whole line: modules/wharf-runs/bin/check_scope.py changed' "$T/mac.out")" "1" "…and says why"
  mk; pr modules/c/bin/tool
  printf 'print("SCOPE\\tx")\nprint("RUN\\tz")\n' > "$T/mac/modules/wharf-runs/bin/check_scope.py"
  mac --scoped > "$T/mac.out"
  check "$(ranof):$(grep -c 'the whole line: check_scope.py gave a verdict list that does not match' "$T/mac.out")" "b c:1" "a verdict list shorter than the line: the whole share runs, and says why"
  mk; printf '          id: [a, b]\n' > "$T/mac/.circleci/parts/check-linux.yml"; printf 'a\nb\n' > "$T/mac/.github/ci/linux-ids"
  ( cd "$T/mac" && git -c user.name=t -c user.email=t@t commit -qam two ) > /dev/null 2>&1
  pr modules/wharf-runs/bin/check_scope.py modules/a/bin/tool
  check "$(cd "$T/mac" && bash .github/ci/share.sh linux-ids HEAD^1)" '["a", "b"]' "linux-ids: an edited check_scope.py does not cut the Linux matrix"
  echo "the whole-line PR check while the Linux share is off"
  # Read the real workflow's four check-step conditions, with stubbed GitHub contexts. Only
  # their suite commands run, in the fixture above; no setup, credentials, network or live HOME.
  cat > "$T/event.py" <<'PYEVENT'
import json, re, subprocess, sys
workflow, fixture, payload = sys.argv[1:]
context = json.load(open(payload))
carry = context["needs"]["carry"]["outputs"]["carry"]
def value(match):
    v = context
    for key in match[0].split("."): v = v[key]
    return repr(v)
selected = []
for block in re.split(r"(?m)^      - name: ", open(workflow).read())[1:]:
    name = block.splitlines()[0]
    if name not in ("check", "check, the rest", "check, the macOS share", "check, the scoped whole line"): continue
    cond = re.search(r"(?m)^        if: (.*)$", block)[1].replace("${{", "").replace("}}", "")
    cond = re.sub(r"\b(?:github|vars|needs)\.[\w.]+", value, cond)
    cond = re.sub(r"!(?!=)", " not ", cond).replace("&&", " and ").replace("||", " or ")
    if not eval(cond, {"__builtins__": {}}): continue
    cmd = re.search(r"(?m)^        run: (.*)$", block)[1]
    if cmd == "|":
        # The canonical whole line is fixture suites, read by the real parser.
        cmd = subprocess.check_output(["bash", ".github/ci/share.sh", "line", fixture], cwd=fixture, text=True)
        cmd = " && ".join(cmd.splitlines())
    selected.append((name, cmd))
# main's nightly run and a hand start (schedule or workflow_dispatch, a runner variable; a hand start is a night since
# night-dispatch, 2026-11-23) run their `nightly <id>` steps instead of these four
nightly = context["github"]["event_name"] in ("schedule", "workflow_dispatch") and (context["vars"]["CI_RUNS_ON"] or context["vars"]["CI_RUNS_ON_FULL"])
assert len(selected) == (0 if carry == "true" or nightly else 1), selected
for name, cmd in selected:
    print("selected: " + name, flush=True)
    subprocess.run(["bash", "-e", "-c", cmd], cwd=fixture, check=True)
PYEVENT
  event() {
    printf '{"github":{"event_name":"%s","event":{"pull_request":{"draft":false}}},"vars":{"CI_LINUX_ELSEWHERE":"%s","CI_RUNS_ON":"%s","CI_RUNS_ON_FULL":""},"needs":{"carry":{"outputs":{"carry":"%s"}}}}\n' \
      "$1" "${2-false}" "${4-mac}" "${3-}" > "$T/event.json"
    python3 "$T/event.py" "$ROOT/.github/workflows/check.yml" "$T/mac" "$T/event.json" > "$T/mac.out" 2>&1
  }
  mk; pr docs/note.md
  event pull_request; check "$?" "0" "share off, docs-only PR: the workflow step succeeds"
  check "$(ranof):$(grep -c '^SKIP [abc]:' "$T/mac.out")" ":3" "…every module suite, including the Linux list, says SKIP"
  mk; pr modules/a/bin/tool
  event pull_request
  check "$(ranof):$(grep -c '^SKIP [bc]:' "$T/mac.out")" "a:2" "share off, one Linux module: it runs on the Mac, the other suites skip"
  mk; pr modules/c/bin/tool
  printf 'raise RuntimeError("unreadable")\n' > "$T/mac/modules/wharf-runs/bin/check_scope.py"
  event pull_request
  check "$(ranof):$(grep -c 'the whole line: check_scope.py could not judge' "$T/mac.out")" "a b c:1" "share off, unreadable scope: every suite runs, Linux included"
  for path in .github/ISSUE_TEMPLATE/bug.yml .github/ci/share.sh modules/wharf-runs/bin/check_scope.py; do
    mk; pr "$path"
    event pull_request
    check "$(ranof)" "a b c" "share off, $path changed: the whole line runs"
  done
  for event_name in schedule workflow_dispatch; do
    mk; pr docs/note.md
    event "$event_name"
    check "$?:$(ranof):$(grep -c '^selected:' "$T/mac.out")" "0::0" "$event_name with a runner variable: none of the four, the nightly steps stand in"
  done
  for event_name in push; do
    mk; pr docs/note.md
    event "$event_name"
    check "$(ranof):$(grep -c '^SKIP ' "$T/mac.out")" "a b c:0" "$event_name keeps the whole line even for docs only"
  done
  mk; pr modules/a/bin/tool
  event pull_request ''
  check "$(ranof)" "a" "an unset share variable also scopes the whole-line PR"
  mk; pr modules/c/bin/tool
  event pull_request true
  check "$(ranof)" "c" "share on: the workflow keeps the scoped macOS share"
  mk; pr docs/note.md
  event pull_request false true
  check "$(ranof):$(grep -c '^selected:' "$T/mac.out")" ":0" "a carried green skips every check step"
  event pull_request false '' ''
  check "$(ranof):$(grep -c '^selected: check, the rest$' "$T/mac.out")" "b c:1" "without runner variables, the twin keeps its rest job"
  mk; pr docs/note.md
  event pull_request false true ''
  check "$(ranof):$(grep -c '^selected:' "$T/mac.out")" ":0" "the twin's rest job yields to a carried green too"
  # whole must run a Linux-list id here too, all its scripts, without the share-only flag.
  mk
  mkdir -p "$T/mac/modules/wharf-runs/tests" "$T/mac/modules/wharf-runs/.claude-plugin"
  echo '{}' > "$T/mac/modules/wharf-runs/.claude-plugin/plugin.json"
  printf 'printf "%%s\\n" "${WHARF_RUNS_SKIP_LINUX_OK-unset}" > ran-wharf-runs\n' > "$T/mac/modules/wharf-runs/tests/check.sh"
  printf 'a\nwharf-runs\n' > "$T/mac/.github/ci/linux-ids"
  printf '          id: [a, wharf-runs]\n' > "$T/mac/.circleci/parts/check-linux.yml"
  python3 - "$T/mac/.github/workflows/check.yml" <<'PYLINE'
from pathlib import Path
import sys
p = Path(sys.argv[1])
p.write_text(p.read_text().replace("bash modules/c/tests/check.sh", "bash modules/c/tests/check.sh && bash modules/wharf-runs/tests/check.sh"))
PYLINE
  ( cd "$T/mac" && git add -A && git -c user.name=t -c user.email=t@t commit -qm spanning ) > /dev/null 2>&1
  pr modules/wharf-runs/tests/check.sh
  event pull_request false
  check "$(cat "$T/mac/ran-wharf-runs")" "unset" "whole runs wharf-runs without WHARF_RUNS_SKIP_LINUX_OK"
  # since wharf-runs-linux each wharf-runs shard is an id of its own, so the macOS share no longer runs a Linux-list
  # id with a split flag: it leaves the id to its Linux job, as any other
  rm -f "$T/mac/ran-wharf-runs"
  event pull_request true
  check "$(cat "$T/mac/ran-wharf-runs" 2>/dev/null || echo none)" "none" "the scoped macOS share leaves a Linux-list id to its Linux job"
  mk; pr docs/note.md
  ( cd "$T/mac" && bash .github/ci/share.sh macos-scope ) > "$T/local.scope" 2>&1
  check "$(grep -c 'scope input: HEAD\^1 (.*)\.\.HEAD (.*); a local merge reads its first-parent delta' "$T/local.scope")" "1" "macos-scope names its input on a local merge HEAD"
  # The real tree: a suite that runs a peer by name is reached by that peer's change (the landing review:
  # check_scope.py reads paths, and a SKIP here is run by nothing on the pull request).
  verdict_of() {   # <path> <id>: RUN or SKIP for the real line
    local pairs n
    pairs="$(bash "$ROOT/.github/ci/share.sh" ids)"
    n="$(printf '%s\n' "$pairs" | cut -f1 | grep -n -x "$2" | cut -d: -f1)"
    [ -n "$n" ] || { echo "MISSING $2"; return; }   # an empty n would print every verdict
    CHECK_CMDS="$(printf '%s\n' "$pairs" | cut -f2-)" python3 "$B/check_scope.py" "$ROOT" base "$1" | grep -v '^SCOPE' | sed -n "${n}p" | cut -f1
  }
  for m in keel wharf-runs wharf plumb; do check "$(verdict_of "modules/$m/bin/zz" sextant)" "RUN" "sextant's suite is reached by modules/$m, which it runs by name"; done
  # wharf-runs runs as shards (`wharf-runs-<shard>` ids): judge a Linux one and a Mac one, never the gone `wharf-runs`
  # id, whose empty line number made `sed -n "p"` print every verdict
  for m in lighthouse plumb aurora atlas helloworld; do
    for id in wharf-runs-core wharf-runs-macos; do
      check "$(verdict_of "modules/$m/bin/zz" "$id")" "RUN" "wharf-runs' suite ($id) is reached by modules/$m, which its tools resolve by name"
    done
  done
  # -B4: the step's `env:` (CI_SHARE_JOBS, mac-share-speed) sits between its `if:` and its `run:`
  check "$(grep -B4 -F 'run: exec bash .github/ci/share.sh macos --scoped' "$ROOT/.github/workflows/check.yml" | grep -c "needs.carry.outputs.carry != 'true'")" "1" "check.yml's macOS step yields to a carried green"
  check "$(grep -c -F 'run: exec bash .github/ci/share.sh macos --scoped' "$ROOT/.github/workflows/check.yml")" "1" "check.yml's macOS step asks for the scope"
  check "$(grep -B4 -F 'run: exec bash .github/ci/share.sh macos --scoped' "$ROOT/.github/workflows/check.yml" | grep -c "github.event_name == 'pull_request'")" "1" "…on a pull_request event only"
  check "$(grep -c "fetch-depth: \${{ github.event_name == 'pull_request' && 2 || 1 }}" "$ROOT/.github/workflows/check.yml")" "1" "…its checkout holds both parents of the merge commit"
  echo "the carry is a job of its own on the automerge lane (carry-quick-lane)"
  # The real workflow's jobs, judged as GitHub does: a job whose needed job did not succeed is skipped
  # unless its `if` holds a status function; a skipped job is not evaluated and reports its name's text;
  # `&&` and `||` return an operand (Python's and/or do too). Every event, road and carry verdict: exactly
  # one live job reports `check` (none on a draft), a carried head's on the automerge lane, any other's
  # where check.yml ran it before the carry moved.
  cat > "$T/jobs.py" <<'PYJOBS'
import itertools, json, os, re, subprocess, sys
import yaml
jobs = yaml.safe_load(open(sys.argv[1]))["jobs"]
def ev(expr, ctx):
    e = " ".join(str(expr).split())
    if "${{" not in e and not e.startswith(("(", "!", "github", "vars", "needs", "matrix", "inputs")): return e   # a literal name or label
    if "${{" in e and not (e.startswith("${{") and e.endswith("}}") and e.count("${{") == 1):
        # text with expressions inside it (`nightly-linux (${{ matrix.id }})`): each one's value as a string
        return re.sub(r"\$\{\{(.*?)\}\}", lambda m: str(ev("${{" + m[1] + "}}", ctx)), e)
    if e.startswith("${{"): e = e[3:-2]
    def value(m):
        v = ctx
        for k in m[0].split("."): v = v.get(k, "") if isinstance(v, dict) else ""
        return repr(v)
    e = re.sub(r"\b(?:github|vars|needs|matrix|inputs)\.[\w.-]+", value, e)   # a job id may hold a hyphen (nightly-plan)
    e = e.replace("!cancelled()", "True").replace("fromJSON", "json.loads").replace("format(", "fmt(")
    e = re.sub(r"!(?!=)", " not ", e).replace("&&", " and ").replace("||", " or ")
    return eval(e, {"__builtins__": {}, "json": json, "True": True, "fmt": lambda f, *a: f.format(*a)})
def matrix_rows(job, ctx):
    """A job's matrix as GitHub expands it: its keys' lists crossed, then each `include` entry merged into the rows
    whose matrix values it matches, or added as a row of its own where it matches none (heavy-suites-fast: the
    nightly's `include` adds a fast lane's `runs_on` to a heavy id's row). A matrix, a key or an `include` may be an
    expression; [] where one reads from a job's outputs this model leaves empty"""
    m = (job.get("strategy") or {}).get("matrix")
    try:
        m = ev(m, ctx) if isinstance(m, str) else m
        if not isinstance(m, dict): return []
        m = {k: ev(v, ctx) if isinstance(v, str) else v for k, v in m.items()}
    except Exception:
        return []
    base = {k: v for k, v in m.items() if k not in ("include", "exclude")}
    rows = [dict(zip(base, c)) for c in itertools.product(*base.values())] if base else []
    for extra in m.get("include") or []:
        hit = [r for r in rows if all(r[k] == extra[k] for k in base if k in extra)] if base else []
        for r in hit: r.update({k: v for k, v in extra.items() if k not in base})
        if not hit: rows.append(dict(extra))
    return rows
def matrix_of(job, ctx):
    """The first entry of a job's matrix (check.yml's nightly parts: `matrix.part` in the name), or {}"""
    return (matrix_rows(job, ctx) or [{}])[0]
def needs_of(job):
    n = job.get("needs", [])
    return [n] if isinstance(n, str) else n
ordered, left = [], dict(jobs)   # GitHub runs a job after its needs, whatever the file's order
while left:
    ready = [j for j in left if all(n not in left for n in needs_of(left[j]))]
    assert ready, "a needs cycle"
    ordered += [(j, left.pop(j)) for j in ready]
STATUS = re.compile(r"\b(?:cancelled|always|success|failure)\(\)")
bad = judged = 0
roads = {"runner": {"CI_RUNS_ON": '["mac"]', "CI_RUNS_ON_FULL": "", "CI_RUNS_ON_AUTOMERGE": '["quick"]'},
         "runner, no automerge lane": {"CI_RUNS_ON": '["mac"]', "CI_RUNS_ON_FULL": "", "CI_RUNS_ON_AUTOMERGE": ""},
         "twin": {"CI_RUNS_ON": "", "CI_RUNS_ON_FULL": "", "CI_RUNS_ON_AUTOMERGE": ""}}
events = [("pull_request", "synchronize", False), ("pull_request", "synchronize", True), ("pull_request", "opened", False),
          ("pull_request", "ready_for_review", False), ("pull_request", "closed", False), ("push", "", False), ("schedule", "", False)]
# a carry that judged CARRY, one that judged anything else, and one whose job failed (its runner gone): the
# last two must run the check as before
for (road, vs), (name, action, draft), verdict in itertools.product(roads.items(), events, ("carried", "not carried", "carry failed")):
    carried = verdict == "carried"
    vs = dict(vs, CI_SKIP_MAIN_PUSH="", CI_LINUX_ELSEWHERE="")
    ctx = {"github": {"event_name": name, "event": {"action": action, "before": "b",
           "pull_request": {"draft": draft}, "repository": {"private": road != "twin"}}}, "vars": vs, "needs": {}}
    results, live, skipped_check = {}, [], []
    for jid, job in ordered:
        needs = job.get("needs", [])
        needs = [needs] if isinstance(needs, str) else needs
        ctx["needs"] = {n: {"result": results[n], "outputs": {"carry": "true" if n == "carry" and carried and results[n] == "success" else ""}} for n in needs}
        ctx["matrix"] = matrix_of(job, ctx)
        cond = str(job.get("if", "true"))
        gate = STATUS.search(cond) or all(results[n] == "success" for n in needs)
        runs = bool(gate and ev(cond, ctx))
        results[jid] = ("failure" if jid == "carry" and verdict == "carry failed" else "success") if runs else "skipped"
        # a skipped job was seen to report its name's text; were it evaluated, it must still not be `check`
        if not runs and ev(job.get("name", jid), ctx) == "check": skipped_check.append(jid)
        if runs: live.append((ev(job.get("name", jid), ctx), jid, ev(job["runs-on"], ctx)))
    if results.get("carry") not in ("success", "failure") and verdict != "not carried": continue   # no carry judged: the not-carried row covers it
    if carried and road != "twin": judged += 1
    said = "%s, %s %s%s, %s" % (road, name, action, " draft" if draft else "", verdict)
    named = [l for l in live if l[0] == "check"]
    # a scheduled run on the runners is the nightly's three parts (nightly-split, 2026-11-08), each `check (nightly
    # N/3)`: the check job runs, and no job reports `check`, which only a pull request's head needs
    nightly = name == "schedule" and road != "twin"
    if nightly and not any(l[1] == "check" and str(l[0]).startswith("check (nightly ") for l in live):
        print("  FAIL %s: the nightly ran no part: %s" % (said, live)); bad += 1
    want = 0 if draft or action == "closed" or nightly else 1
    # on a head that wants its check (main's draft and closed shapes rest on the seen raw text, as before)
    if want and skipped_check:
        print("  FAIL %s: a skipped job would read as check, were its name evaluated: %s" % (said, skipped_check)); bad += 1
    if len(named) != want:
        print("  FAIL %s: %d live jobs named check %s" % (said, len(named), named)); bad += 1; continue
    if not named: continue
    _, jid, on = named[0]
    if road == "twin": expect = ("gather", "ubuntu-latest")
    elif carried and name == "pull_request" and action == "synchronize": expect = ("carried", ["quick"] if vs["CI_RUNS_ON_AUTOMERGE"] else ["mac"])
    else: expect = ("check", ["mac"])
    if (jid, on) != expect:
        print("  FAIL %s: check from %s on %s, not %s on %s" % ((said, jid, on) + expect)); bad += 1
    if carried and results["carry"] == "success" and road != "twin" and results["check"] != "skipped":
        print("  FAIL %s: the Mac job ran on a carried head" % said); bad += 1
    if not carried and results["check"] == "skipped" and want:
        print("  FAIL %s: the check job did not run" % said); bad += 1
if judged != 2:   # each runner road's synchronize, carried
    print("  FAIL %d carried heads judged on the runner roads, not 2: no carry job of its own?" % judged); bad += 1
# mac-light (2026-11-22): with the Linux share on, a weekday night is the Mac's macOS share plus the Linux list on Linux
# runners; Sunday's cron, a night without the share, and one whose share is on CircleCI (the nightly's Linux jobs run on
# Actions only) keep the whole line's parts on the Mac and no Linux job
# A hand start is a night too (night-dispatch, 2026-11-23): the weekday split by default, `whole` the Macs' whole line
# heavy-suites-fast (2026-12-02): the nightly's Linux jobs take linux-routing.py's rows, so a heavy id runs on the
# lane's labels plus linux-fast.json's, any other id on the lane's alone (and every id on the lane's once it is off)
ci = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))), "ci")
fast = json.load(open(os.path.join(ci, "linux-fast.json")))
lane = ["self-hosted", "lx"]
known = [l.split("#", 1)[0].strip() for l in open(os.path.join(ci, "linux-ids"))]
night_ids = [fast["suites"][0], next(i for i in known if i and i not in fast["suites"])]
routing = subprocess.run([sys.executable, os.path.join(ci, "linux-routing.py"), json.dumps(night_ids)], capture_output=True,
                         text=True, check=True, env=dict(os.environ, CI_LINUX_RUNS_ON=json.dumps(lane))).stdout.strip()
plan_out = {"ids": json.dumps(night_ids), "routing": routing}
def night_lane(i):
    return lane + [l for l in fast["labels"] if l not in lane] if fast["enabled"] and i in fast["suites"] else lane
for event, cron, whole, elsewhere, target, want_mac, want_linux in (
        ("schedule", "17 9 * * 1-6", None, "true", "actions", "check (nightly the macOS share)", True),
        ("schedule", "17 9 * * 0", None, "true", "actions", "check (nightly 1/3)", False),
        ("schedule", "17 9 * * 1-6", None, "", "actions", "check (nightly 1/3)", False),
        ("schedule", "17 9 * * 1-6", None, "true", "acct/proj", "check (nightly 1/3)", False),
        ("workflow_dispatch", "", False, "true", "actions", "check (nightly the macOS share)", True),
        ("workflow_dispatch", "", True, "true", "actions", "check (nightly 1/3)", False),
        ("workflow_dispatch", "", False, "", "actions", "check (nightly 1/3)", False)):
    vs = {"CI_RUNS_ON": '["mac"]', "CI_RUNS_ON_FULL": '["full"]', "CI_RUNS_ON_AUTOMERGE": '["quick"]', "CI_SKIP_MAIN_PUSH": "",
          "CI_LINUX_ELSEWHERE": elsewhere, "CI_LINUX_TARGET": target, "CI_LINUX_RUNS_ON": json.dumps(lane)}
    ctx = {"github": {"event_name": event, "event": {"schedule": cron, "repository": {"private": True}}}, "vars": vs, "needs": {},
           "inputs": {} if whole is None else {"whole": whole}}
    results, live = {}, []
    for jid, job in ordered:
        ctx["needs"] = {n: {"result": results[n], "outputs": plan_out if n == "nightly-plan" else {}} for n in needs_of(job)}
        ctx["matrix"] = matrix_of(job, ctx)
        cond = str(job.get("if", "true"))
        runs = bool((STATUS.search(cond) or all(results[n] == "success" for n in needs_of(job))) and ev(cond, ctx))
        results[jid] = "success" if runs else "skipped"
        for row in (matrix_rows(job, ctx) or [{}]) if runs else []:   # every row of a matrix job: one job each
            ctx["matrix"] = row
            live.append((ev(job.get("name", jid), ctx), jid, ev(job["runs-on"], ctx)))
    said = "a night, %s cron %s whole %s, share %s, target %s" % (event, cron, whole, elsewhere or "off", target)
    mac = [l for l in live if l[1] == "check"]
    if mac[:1] != [(want_mac, "check", ["full"])] or any(l[2] != ["full"] for l in mac):
        print("  FAIL %s: the Mac job %s, not %s on full" % (said, mac, want_mac)); bad += 1
    lx = [l for l in live if l[1] in ("nightly-plan", "nightly-linux")]
    if lx != ([("nightly-plan", "nightly-plan", ["quick"])] + [("nightly-linux (%s)" % i, "nightly-linux", night_lane(i))
                                                              for i in night_ids] if want_linux else []):
        print("  FAIL %s: the Linux jobs %s" % (said, lx)); bad += 1
print("bad=%d" % bad)
PYJOBS
  python3 "$T/jobs.py" "$ROOT/.github/workflows/check.yml" > "$T/jobs.out" 2>&1
  grep '  FAIL' "$T/jobs.out"
  check "$(tail -1 "$T/jobs.out")" "bad=0" "every event, road and carry verdict: one live check, the carried one on the automerge lane"
  check "$(python3 -c 'import sys, yaml; j = yaml.safe_load(open(sys.argv[1]))["jobs"]; print(j["carry"]["runs-on"] == j["carried"]["runs-on"], j["check"]["needs"], any(s.get("id") == "carry" for s in j["carry"]["steps"]))' "$ROOT/.github/workflows/check.yml")" \
    "True carry True" "the carry job and its carried check share one lane, and check waits for the carry"
  check "$(python3 -c 'import sys, yaml; j = yaml.safe_load(open(sys.argv[1]))["jobs"]; print([s.get("id") for s in j["check"]["steps"] if s.get("id") == "carry"])' "$ROOT/.github/workflows/check.yml")" \
    "[]" "the carry is no step of the Mac job any more"
else
  echo "  --   skipped: no .github/ci/share.sh or not a git checkout"
fi

echo
[ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }

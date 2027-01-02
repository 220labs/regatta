#!/usr/bin/env bash
# The bound on the suites' `say` and `afconvert` (lib/bounded_audio.sh), on a stand-in that never returns: no real
# speech and no converter, so any OS.        bash modules/sextant/tests/say_hang.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0

# The stand-in for both tools: its first HANGS calls write half a file and never return; a later one writes it whole
# and exits STATUS (USR1: it dies of that signal). Every call leaves its pid and its arguments.
cat > "$T/standin" <<'EOF'
#!/bin/sh
echo $$ >> "$CASE/pids"
printf '%s|' "$@" > "$CASE/args"
if [ "$(wc -l < "$CASE/pids")" -le "$HANGS" ]; then printf 'half' > "$CASE/$OUT"; exec sleep 300; fi
printf 'whole' > "$CASE/$OUT"
[ "$STATUS" != USR1 ] || kill -USR1 $$   # never a crash signal: a Mac raises a dialog for one
exit "$STATUS"
EOF
chmod +x "$T/standin"
export LIB="$D/lib/bounded_audio.sh" STANDIN="$T/standin" LIMIT=5

run() {  # run CASE HANGS STATUS OUTPUT BODY — a little suite of its own, ending as sparks.sh does
  local c="$T/$1"; mkdir "$c"
  printf '%s\n' "$5" > "$c/body.sh"
  CASE="$c" HANGS="$2" STATUS="$3" OUT="$4" bash -c '
    set -u; T="$CASE"; fails=0
    . "$LIB"
    SAY_BIN="$STANDIN" AFCONVERT_BIN="$STANDIN" AUDIO_LIMIT="$LIMIT"
    . "$CASE/body.sh"
    n=0; for p in $(cat "$CASE/pids"); do kill -0 "$p" 2>/dev/null && n=$((n+1)); done
    echo "$n" > "$CASE/left"   # asked here, right after the calls: a stand-in left alive ends on its own later
    audio_verdict; [ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }' > "$c/out" 2>&1
  echo $? > "$c/rc"
}
calls() { wc -l < "$T/$1/pids" | tr -d ' '; }
left() { cat "$T/$1/left"; }

# The cases wait out their limits side by side.
run once 1 0 "memo one.aiff" 'say -o "$T/memo one.aiff" "the words" 2>/dev/null; echo "call=$?"' &
run twice 2 0 r1.aiff 'got=$(say -o "$T/r1.aiff" "words" 2>/dev/null; echo "call=$?"); echo "captured: $got"' &
run background 2 0 bg.aiff 'say -o "$T/bg.aiff" "words" 2>/dev/null & wait $!' &
run convert-once 1 0 b.wav 'afconvert -f WAVE -d LEI16 "$T/a.aiff" "$T/b.wav"; echo "call=$?"' &
run convert-twice 2 0 b.wav 'afconvert -f WAVE -d LEI16 "$T/a.aiff" "$T/b.wav"; echo "call=$?"' &
LIMIT=60 run failing 0 3 f.aiff 'say -o "$T/f.aiff" "words"; echo "call=$?"' &   # never hangs: no short limit
LIMIT=60 run signalled 0 USR1 s.aiff 'say -o "$T/s.aiff" "words"; echo "call=$?"' &
wait

echo "say and afconvert are bounded"
check "$(cat "$T/once/rc") $(grep -c '^call=0$' "$T/once/out") $(calls once)" "0 1 2" "one hang, then success: the call and the suite pass"
check "$(cat "$T/once/memo one.aiff")" "whole" "  the file is the second try's"
check "$(cat "$T/once/args")" "-o|$T/once/memo one.aiff|the words|" "  with the call site's arguments, a space and all"
has "$T/once/out" "say hung writing $T/once/memo one.aiff: killed after 5 s, trying once more" "  and the suite says it hung"
check "$(left once)" "0" "  the hung process is gone"

check "$(cat "$T/twice/rc") $(calls twice)" "1 2" "two hangs: tried twice, and the suite fails"
has "$T/twice/out" "  FAIL say hung twice, killed after 5 s each: $T/twice/r1.aiff" "  with a line naming say and the file, past a hidden stderr"
check "$(grep '^captured:' "$T/twice/out")" "captured: call=124" "  from inside a command substitution, which captures none of it"
has "$T/twice/out" "1 FAILED" "  and the summary counts it"
check "$([ -e "$T/twice/r1.aiff" ] && echo there || echo gone) $(left twice)" "gone 0" "  no half-written file and no process left"

check "$(cat "$T/background/rc") $(grep -c '^  FAIL say hung twice' "$T/background/out") $(left background)" "1 1 0" "two hangs in a background job are not lost"

check "$(cat "$T/convert-once/rc") $(grep -c '^call=0$' "$T/convert-once/out") $(calls convert-once)" "0 1 2" "afconvert: one hang, then success"
check "$(cat "$T/convert-twice/rc") $(left convert-twice)" "1 0" "afconvert: two hangs fail the suite"
has "$T/convert-twice/out" "  FAIL afconvert hung twice, killed after 5 s each: $T/convert-twice/b.wav" "  naming its output, never its input"

check "$(grep -c '^call=3$' "$T/failing/out") $(calls failing) $(cat "$T/failing/rc")" "1 1 0" "a call that fails without hanging keeps its status, once"
check "$(grep -c "^call=$((128 + $(kill -l USR1)))\$" "$T/signalled/out") $(calls signalled)" "1 1" "  one a signal ends reports 128+N"

check "$(bash -c 'T=$1; fails=0; . "$LIB"; echo "$SAY_BIN $AFCONVERT_BIN $AUDIO_LIMIT"' _ "$T")" \
  "/usr/bin/say /usr/bin/afconvert 60" "a suite gets the system's two tools and a minute's limit"
check "$(grep -c '^\. .*/lib/bounded_audio\.sh' "$D/sparks.sh") $(tail -n 1 "$D/sparks.sh" | grep -c 'audio_verdict')" "1 1" \
  "sparks.sh takes the bound and counts its hangs before the summary"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }

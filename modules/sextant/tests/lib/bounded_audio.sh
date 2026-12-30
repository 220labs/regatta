# shellcheck shell=bash
# A bound on the `say` and `afconvert` calls of sextant's suites: sourced by sparks.sh and say_hang.sh, never run.
# macOS's `say -o` sometimes never returns, at 0 % CPU, and one unbounded call held the whole Mac check until the
# job's cap (issue [sparks-say-hang]). The functions below shadow the two commands, so a call site stays as it is.
# A call past AUDIO_LIMIT seconds is killed and tried once more. Two hangs in a row print a FAIL line naming the
# output file and record it in $T/audio-hung, which audio_verdict counts: a subshell's or a background job's is not
# lost. The caller has set T (its scratch dir) and fails before sourcing this, and calls audio_verdict before its
# summary: without it a double hang prints its FAIL line and the suite still passes.
SAY_BIN=/usr/bin/say AFCONVERT_BIN=/usr/bin/afconvert AUDIO_LIMIT=60
exec 7>&1   # the suite's own stdout: a call site may hide stderr (2>/dev/null) or capture stdout ($(memo a))

audio_limited() {  # audio_limited SECS CMD… — CMD killed past SECS: exit 124 (macOS has no `timeout`)
  python3 -c 'import subprocess, sys
p = subprocess.Popen(sys.argv[2:], stdout=subprocess.DEVNULL)   # never the pipe of a $(…) around the call
try:
    rc = p.wait(float(sys.argv[1]))
    sys.exit(128 - rc if rc < 0 else rc)   # a signal death is 128+N, as the shell reports it
except subprocess.TimeoutExpired:
    sys.exit(124)
finally:
    if p.returncode is None:
        p.kill()
        try: p.wait(5)   # a process stuck in the kernel takes no kill, and must not hold the suite
        except subprocess.TimeoutExpired: pass' "$@"
}

# 124 is the limit's own status, as `timeout`'s is: a CMD that exits 124 by itself reads as hung.
audio_bounded() {  # audio_bounded NAME OUTPUT CMD… — CMD's own status, or 124 after two hangs
  local name="$1" out="$2" try rc; shift 2
  for try in 1 2; do
    audio_limited "$AUDIO_LIMIT" "$@"; rc=$?
    [ "$rc" = 124 ] || return "$rc"
    case "$out" in "$T"/*) rm -f -- "$out" ;; esac   # the killed call's half-written file
    [ "$try" = 2 ] || echo "  $name hung writing $out: killed after $AUDIO_LIMIT s, trying once more" >&7
  done
  echo "  FAIL $name hung twice, killed after $AUDIO_LIMIT s each: $out" | tee -a "$T/audio-hung" >&7
  return 124
}

say() {  # the output is the file after -o
  local a prev="" out="(no -o file)"
  for a; do [ "$prev" = -o ] && out="$a"; prev="$a"; done
  audio_bounded say "$out" "$SAY_BIN" "$@"
}
afconvert() { audio_bounded afconvert "${!#}" "$AFCONVERT_BIN" "$@"; }   # the output is the last argument: name one, a hang deletes it

audio_verdict() {  # before the summary: each double hang is a failed case, wherever it ran
  [ ! -s "$T/audio-hung" ] || fails=$((fails + $(wc -l < "$T/audio-hung")))
}

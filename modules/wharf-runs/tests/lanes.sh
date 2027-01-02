# lanes.sh: sourced by a suite with one long chain of cases on one fixture ($T): a block of it runs beside the rest, on a
# copy of the fixture (wharf-runs-test-time, 2026-12-28). Every case still runs; nothing a lane writes reaches the chain.
#   lane_copy 1; ( lane_in 1
#   …the block, unchanged…
#   lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
#   lanes_end      # before the summary: waits, adds each lane's failures to $fails
# A block may use what came before it. What a later line needs (a function, a variable, a file, a config key it moved) must
# not come from one: set it again after lane_on. lanes_end prints each lane's output whole and unmarked, as ci_log.py reads a
# suite's cases; until then its last line is noted every half minute (beside.py), so a job killed at its timeout shows how
# far each got. The suite's EXIT trap becomes this file's: a suite that ends early, by a TERM too, stops its lanes and
# prints what each had said, then removes $T. A lane starts in the suite's own folder: cd to the copy's where the block needs it.
LANES=""      # <lane>:<its pid>…, each until lanes_end
LANE_NOTES=""   # the pids that note how far they are
LANE_BESIDE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/beside.py"
LANE_JOBS=$(python3 "$LANE_BESIDE" --width) || LANE_JOBS=1
lanes_running() {   # into LANE_N, how many have not ended: an ended one left its count, a killed one is no child that runs
  local one
  LANE_N=0; lanes_live
  for one in $LANES; do [ -f "$T/lane${one%%:*}.rc" ] || case "$LANE_LIVE" in *" ${one#*:} "*) LANE_N=$((LANE_N+1));; esac; done
}
lane_copy() {   # <lane>: once fewer than LANE_JOBS run, its copy of the fixture as it now is
  while lanes_running; [ "$LANE_N" -ge "$LANE_JOBS" ]; do sleep 0.2; done
  python3 "$(dirname "$LANE_BESIDE")/own_copy.py" "$T" "$T/lane$1" || { echo "FAIL lane $1: no copy of the fixture"; exit 2; }
}
lane_in() {   # <lane>: this subshell's $T, and each variable and array element that names it, become the copy
  local _was="$T" _now="$T/lane$1" _v _k _keys _val
  set +u   # bash 3.2 calls an empty array unbound
  for _v in $(compgen -v); do
    case "$_v" in BASH*|_|PWD|OLDPWD|_was|_now|_v|_k|_keys|_val|LANE*) continue;; esac
    case "${!_v-}" in *"$_was"*) printf -v "$_v" '%s' "${!_v//"$_was"/$_now}";; esac
    eval "_keys=\"\${!${_v}[*]}\""
    case "$_keys" in ''|0|*[!0-9\ ]*) continue;; esac   # a plain variable; a named key is bash 4's, which no suite here uses
    for _k in $_keys; do   # an array: element 0 is done above
      eval "_val=\"\${${_v}[$_k]}\""
      case "$_k:$_val" in 0:*) ;; *"$_was"*) _val="${_val//"$_was"/$_now}"; eval "${_v}[$_k]=\$_val";; esac
    done
  done
  set -u
  fails=0
}
lane_out() { echo "$fails" > "$T.rc-"; mv "$T.rc-" "$T.rc"; exit 0; }   # $T is the lane's: <the suite's>/lane1.rc, whole once there
lane_on() {   # <lane>, right after its `&`
  LANES="$LANES $1:$!"
  python3 "$LANE_BESIDE" --notes "lane $1" "$T/lane$1.out" "$T/lane$1.rc" "$!" & LANE_NOTES="$LANE_NOTES $!"
  [ "$LANE_JOBS" -gt 1 ] || lanes_wait   # one CPU: in turn, as before
}
notes_wait() { local p; for p in $LANE_NOTES; do wait "$p" 2>/dev/null; done; LANE_NOTES=""; }   # one that notes ends once its lane did
lanes_wait() { local one; notes_wait; for one in $LANES; do wait "${one#*:}" 2>/dev/null; done; return 0; }   # the lanes too: a note may end first
lanes_end() {
  local one r
  lanes_wait
  for one in $LANES; do
    echo "lane ${one%%:*}:"; cat "$T/lane${one%%:*}.out"
    r=$(cat "$T/lane${one%%:*}.rc" 2>/dev/null)
    case "$r" in ''|*[!0-9]*) echo "  FAIL lane ${one%%:*} ended before its last line"; r=1;; esac
    fails=$((fails+r))
  done
  LANES=""
}
lanes_live() { LANE_LIVE=$(jobs -pr); LANE_LIVE=" ${LANE_LIVE//$'\n'/ } "; }   # this shell's children that still run: one that died may have left its pid to another process
lanes_stop() {   # the suite is ending: no lane outlives it, nor writes in $T after it is removed
  local one list=""
  lanes_live
  for one in $LANES; do case "$LANE_LIVE" in *" ${one#*:} "*) list="$list ${one#*:}";; esac; done
  # shellcheck disable=SC2086  # a list of pids
  [ -z "$list" ] || python3 "$LANE_BESIDE" --end $list   # each one's tree, up to 5 s for it to go, then KILL for what is still the same process
  notes_wait
  for one in $LANES; do echo "lane ${one%%:*}, cut off:"; cat "$T/lane${one%%:*}.out"; done
  LANES=""
}
trap 'trap "" INT TERM HUP; lanes_stop; rm -rf "$T"' EXIT   # a second signal would end the clean-up half done

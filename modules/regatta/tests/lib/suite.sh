# Shared suite helpers: check, has, rm_own, sedi, dateat (code-quality S6).
# Sourced by module suites, never run; bash 3.2 safe. The bodies are byte-for-byte
# the majority copies, because a suite's output is its contract: a helper that prints
# differently stays local with a line saying why (defined after sourcing this file).
#   _SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"
#   [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2
#   . "$_SL"
# (Core suites under modules/regatta/tests/ source `$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh`;
# wharf and wharf-runs use `../lib/core_path.py`.)
# The caller keeps `fails=0` and its own summary; nothing here exits or changes the environment on source.
[ -n "${_REGATTA_SUITE_LIB:-}" ] && return 0
_REGATTA_SUITE_LIB=1
# A call with other than three arguments, or no description, is a case whose arguments broke (bash 3.2
# brace-expanding a `{a, b}` inside "$(…)": a two-word expansion shifts every argument, a longer one
# leaves them empty) and would print a bare `ok`: it fails instead, and so does a `has` with an empty
# needle, which grep (or a `case` pattern) matches in any text (issue [keel-check-empty-ok]).
# `broke [--first] NAME ARGS…` is that rule, for these two and for every suite's own check, has, hasnt or
# lacks, whose body starts with it and counts the failure its own way (the core's check lints it,
# suite_helpers.py):
#   has() { broke has "$@" && { fails=$((fails+1)); return; }; …the suite's own body…; }
# It prints a FAIL line naming the rule that broke and is true when the call broke. Every NAME but check
# wants a needle. --first: the description comes first (label, got, want), as in a few suites; it goes
# before NAME, so no case's data is ever read as it.
broke() { local d=3 k=2 n why=; if [ "$1" = --first ]; then d=1 k=3; shift; fi; n="$1"; shift
  if [ $# -ne 3 ]; then why="got $# arguments, wants 3"
  elif [ -z "${!d}" ]; then why="no description"
  elif [ "$n" != check ] && [ -z "${!k}" ]; then why="an empty needle, which any text holds"
  else return 1; fi
  echo "  FAIL ($n: $why): $*"; return 0; }
check() { broke check "$@" && { fails=$((fails+1)); return; }; if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
has() { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; fails=$((fails+1)); fi; }
rm_own() { local p; for p; do case "$p" in */..|*/../*|*//*) ;; "${T:?}"/?*) rm -rf -- "$p"; continue ;; esac; echo "rm_own: refused $p, outside $T" >&2; return 1; done; }
sedi() { local f="${!#}"; sed -i.bak "$@" && rm -f "$f.bak"; }
dateat() { date -r "$1" "$2" 2>/dev/null || date -d "@$1" "$2"; }

# Launcher sentinel (suite-job-guard; launchd-home-guard, 2026-11-14):
# `launchctl` first on PATH and, where the host has them, `systemctl` and `systemd-run` (a name the
# host lacks stays absent, so `command -v` reads as before). Each refuses a verb that would change a
# job — exit 1, the call recorded — and hands a read (print, show, is-system-running…) to the real
# command. A suite stubs its launcher in front of it, so a call that reaches it would have reached
# this login's launchd or user manager. Only the reads listed in launcher_sentinel_init pass: a new form is added there.
# Not seen: a launcher called by its absolute path or under a PATH set outright, and a process in a session or group
# of its own once the run has ended and its stand-ins are gone.
#   launcher_sentinel_init DIR [WHO]        populate DIR/bin and DIR/calls; sets LAUNCHER_SENTINEL_DIR,
#                                           LAUNCHER_SENTINEL_BIN and LAUNCHER_SENTINEL_CALLS (caller
#                                           prepends BIN to PATH; DIR is canonicalized so cd is safe)
#   launcher_sentinel_report CALLS [WHO]    when CALLS is non-empty, print a FAIL line naming every
#                                           recorded call (and, for several, a last line that counts
#                                           them) and return 1; else return 0
#   launcher_sentinel_pg_alive PGID         return 0 if any non-zombie process still lives in -PGID
#   launcher_sentinel_drain PGID [--kill|SECONDS]  drain surviving non-zombie members of -PGID (TERM, a wait
#                                           of SECONDS, 3 by default, KILL and wait; --kill skips TERM)
#   launcher_sentinel_run WHO CMD...        run CMD... under a fresh sentinel (cleaned on exit/signal),
#                                           failing if CMD fails or reaches the real launcher; stopped by
#                                           TERM or HUP, CMD has 20 s to clean up (LAUNCHER_SENTINEL_GRACE);
#                                           an INT waits for CMD until a second signal. CMD runs in a group
#                                           of its own and has no terminal: a terminal's stdin is /dev/null
#   launcher_sentinel_wrap WHO SCRIPT ARGS  re-run SCRIPT under launcher_sentinel_run and exit; under a live
#                                           sentinel return instead, its stand-ins put first on PATH
_launcher_sentinel_sq() {
  local s="$1" out=""
  while case "$s" in *"'"*) true ;; *) false ;; esac; do
    out="${out}${s%%\'*}'\\''"
    s="${s#*\'}"
  done
  printf "'%s'" "${out}${s}"
}

launcher_sentinel_init() {
  local dir="$1" who="${2:-suite check}" name real real_dir q_real q_calls q_who q_name
  [ -n "$dir" ] || { echo "launcher_sentinel_init: missing dir" >&2; return 2; }
  mkdir -p "$dir/bin" || return 2
  dir="$(CDPATH= cd -- "$dir" && pwd -P)" && [ -n "$dir" ] && [ -d "$dir/bin" ] || return 2
  : > "$dir/calls" || return 2
  LAUNCHER_SENTINEL_DIR="$dir"
  LAUNCHER_SENTINEL_BIN="$dir/bin"
  LAUNCHER_SENTINEL_CALLS="$dir/calls"
  q_calls="$(_launcher_sentinel_sq "$dir/calls")"
  q_who="$(_launcher_sentinel_sq "$who")"
  for name in launchctl systemctl systemd-run; do
    real=$(type -P "$name" 2>/dev/null) || continue
    case "$real" in
      /*)
        if real_dir="$(CDPATH= cd -- "$(dirname -- "$real")" 2>/dev/null && pwd -P)" && [ -n "$real_dir" ]; then
          real="${real_dir%/}/$(basename -- "$real")"
        fi
        ;;
      */*)
        real_dir="$(CDPATH= cd -- "$(dirname -- "$real")" 2>/dev/null && pwd -P)" && [ -n "$real_dir" ] || continue
        real="${real_dir%/}/$(basename -- "$real")"
        ;;
      *) continue ;;
    esac
    [ -n "$real" ] && [ "$real" != "$dir/bin/$name" ] || continue
    q_real="$(_launcher_sentinel_sq "$real")"
    q_name="$(_launcher_sentinel_sq "$name")"
    # Written with printf, never a heredoc (bash 3.2 needs a temp file for a heredoc in a sandbox).
    # Fail closed: allow only known read-only verbs and pre-verb flags; refuse everything else.
    printf '%s\n' \
      '#!/bin/sh' \
      "name=$q_name" \
      "real=$q_real" \
      "calls=$q_calls" \
      "who=$q_who" \
      'ok=0' \
      'case "$name" in' \
      '  launchctl)' \
      '    case "${1:-}" in' \
      '      print|list|print-disabled|getenv|version|help|error|blame|procinfo|dumpstate) ok=1 ;;' \
      '      -h|--help) [ "$#" -eq 1 ] && ok=1 ;;' \
      '    esac' \
      '    ;;' \
      '  systemctl)' \
      '    if [ "$#" -eq 1 ]; then' \
      '      case "$1" in --version|--help|-h) ok=1 ;; esac' \
      '    fi' \
      '    if [ "$ok" != 1 ]; then' \
      '      skip=0' \
      '      for a in "$@"; do' \
      '        if [ "$skip" = 1 ]; then skip=0; continue; fi' \
      '        case "$a" in' \
      '          -p|--property|-t|--type|-o|--output|-n|--lines|--state|-H|--host|-M|--machine|--root|--image|--timestamp) skip=1 ;;' \
      '          --user|--system|-q|--quiet|--no-pager|--no-legend|--no-ask-password|--plain|-l|--full|--value|-a|--all|--failed|-r|--recursive|--reverse|--after|--before|--with-dependencies|--show-types|--property=*|--type=*|--output=*|--lines=*|--state=*|--host=*|--machine=*|--root=*|--image=*|--timestamp=*) ;;' \
      '          -*) break ;;' \
      '          show|status|cat|list-units|list-unit-files|list-timers|list-sockets|list-jobs|list-dependencies|list-machines|list-automounts|list-paths|is-active|is-enabled|is-failed|is-system-running|show-environment|get-default|help) ok=1; break ;;' \
      '          *) break ;;' \
      '        esac' \
      '      done' \
      '    fi' \
      '    ;;' \
      '  systemd-run)' \
      '    ;;' \
      'esac' \
      'if [ "$ok" != 1 ]; then' \
      '  { printf "%s %s\n" "$name" "$*"' \
      '    printf "    cwd %s, HOME %s\n" "$PWD" "$HOME"' \
      '    p=$$' \
      '    for i in 1 2 3 4 5 6; do' \
      '      p=$(ps -o ppid= -p "$p" 2>/dev/null | tr -d " ")' \
      '      case "$p" in ""|0|1) break ;; esac' \
      '      printf "    < %s\n" "$(ps -o args= -p "$p" 2>/dev/null | awk '\''{print substr($0,1,200)}'\'')"' \
      '    done; } >> "$calls"' \
      '  printf "%s: refused by %s (its launcher sentinel): a suite reached the real %s\n" "$name" "$who" "$name" >&2' \
      '  exit 1' \
      'fi' \
      'exec "$real" "$@"' > "$dir/bin/$name" || return 2
    chmod +x "$dir/bin/$name" || return 2
  done
  return 0
}

launcher_sentinel_report() {
  local calls="$1" who="${2:-suite check}"
  [ -s "$calls" ] || return 0
  printf '  FAIL %s: a suite reached the real launcher (launcher sentinel refused each call; stub it, as bin/jobguard.py says):\n' "$who"
  sed 's/^/    /' "$calls"
  # several calls push the line above out of a repair turn's last 30 lines: the last line says it again
  awk -v w="$who" '/^[^ ]/ { n++; if (n == 1) f = $0 }
    END { if (n > 1) printf "  FAIL %s: %d calls to the real launcher refused, the first: %s\n", w, n, f }' "$calls"
  return 1
}

launcher_sentinel_pg_alive() {
  local _pg="$1" _ps="" _rc=0
  [ -n "$_pg" ] || return 1
  kill -0 -- -"$_pg" 2>/dev/null || return 1
  # On Linux (e.g. a container whose PID 1 does not reap orphans), kill -0 -- -PGID still
  # succeeds when only zombie (Z) descendants remain in the group. Check ps and treat Z/X as
  # gone; if ps fails or returns empty (or awk fails), fall back to assuming it is still alive.
  _ps="$(LC_ALL=C ps -A -o pgid=,stat= 2>/dev/null)" || return 0
  [ -n "$_ps" ] || return 0
  printf '%s\n' "$_ps" | awk -v g="$_pg" '$1 == g && $2 !~ /^[ZX]/ { f=1 } END { exit !f }' || _rc=$?
  [ "$_rc" -ne 1 ]
}

launcher_sentinel_drain() {
  local _pg="$1" _mode="${2:-3}" _i=0 _t0="$SECONDS"
  [ -n "$_pg" ] || return 0
  if [ "$_mode" != "--kill" ] && launcher_sentinel_pg_alive "$_pg"; then
    kill -TERM -- -"$_pg" 2>/dev/null || true
    while [ $((SECONDS - _t0)) -le "$_mode" ] && launcher_sentinel_pg_alive "$_pg"; do
      sleep 0.1 2>/dev/null || sleep 1
    done
  fi
  if launcher_sentinel_pg_alive "$_pg"; then
    kill -KILL -- -"$_pg" 2>/dev/null || true
    _i=0
    while [ "$_i" -lt 10 ] && launcher_sentinel_pg_alive "$_pg"; do
      sleep 0.05 2>/dev/null || break
      _i=$((_i + 1))
    done
  fi
}

launcher_sentinel_run() {
  # a background group that reads the terminal is stopped, and the wait below would never end
  if [ -t 0 ]; then launcher_sentinel_run "$@" </dev/null; return $?; fi
  local who="$1" dir="" rc=0 child="" _ls_m=0 _ls_pg=0 _ls_drain_pg="" _wd="" _ls_guard="" _ls_me="" _ls_got=""
  local _ls_grace="${LAUNCHER_SENTINEL_GRACE:-20}"
  shift
  dir=$(mktemp -d "${TMPDIR:-/tmp}/launcher-sentinel.XXXXXX") && [ -n "$dir" ] && [ -d "$dir" ] \
    || { echo "  FAIL $who: could not create launcher sentinel dir" >&2; return 2; }
  if ! launcher_sentinel_init "$dir" "$who"; then
    rm -rf "$dir"
    return 2
  fi
  dir="$LAUNCHER_SENTINEL_DIR"
  _ls_sig() {
    if [ "$_ls_pg" = 1 ]; then
      kill -"$1" -- -"$child" 2>/dev/null || kill -"$1" "$child" 2>/dev/null || true
    else
      kill -"$1" "$child" 2>/dev/null || true
    fi
  }
  _ls_stop_wd() {
    if [ -n "$_wd" ]; then
      kill -KILL -- -"$_wd" 2>/dev/null || kill -KILL "$_wd" 2>/dev/null || true
      wait "$_wd" 2>/dev/null || true
      _wd=""
    fi
  }
  _ls_drain() {
    launcher_sentinel_drain "$_ls_drain_pg" ${1+"$@"}
  }
  _ls_stop_guard() {
    if [ -n "$_ls_guard" ]; then
      kill -KILL -- -"$_ls_guard" 2>/dev/null || kill -KILL "$_ls_guard" 2>/dev/null || true
      wait "$_ls_guard" 2>/dev/null || true
      _ls_guard=""
    fi
  }
  _ls_kill_now() {
    trap '' INT TERM HUP
    _ls_stop_wd
    if [ -n "$child" ]; then
      _ls_sig KILL
      wait "$child" 2>/dev/null || true
      child=""
    fi
    launcher_sentinel_drain "$_ls_drain_pg" --kill
    _ls_drain_pg=""
    _ls_stop_guard
    rm -rf "$dir"
    exit "$1"
  }
  _ls_stop() {
    local _sig="$1" _erc="$2" _wm=0 _t0="$SECONDS" _rest
    if [ "$_sig" = INT ]; then
      # Keep TERM/HUP armed so a follow-up SIGTERM escalates instead of hanging on an INT trap;
      # a second SIGINT also escalates to SIGTERM.
      trap '_ls_stop TERM 130' INT
      trap '_ls_stop TERM 143' TERM
      trap '_ls_stop HUP 129' HUP
      if [ -n "$child" ]; then
        _ls_sig INT
        wait "$child" 2>/dev/null || true
        child=""
      fi
      _ls_drain "$_ls_grace"
      _ls_drain_pg=""
      _ls_stop_guard
      rm -rf "$dir"
      exit "$_erc"
    fi
    trap '' INT HUP
    trap "_ls_kill_now $_erc" TERM
    if [ -n "$child" ]; then
      _ls_sig "$_sig"
      case $- in *m*) _wm=1 ;; *) _wm=0 ;; esac
      set -m 2>/dev/null || true
      (sleep "$_ls_grace" 2>/dev/null; if [ "$_ls_pg" = 1 ]; then kill -KILL -- -"$child" 2>/dev/null || kill -KILL "$child" 2>/dev/null; else kill -KILL "$child" 2>/dev/null; fi) </dev/null >/dev/null 2>&1 &
      _wd=$!
      [ "$_wm" = 1 ] || set +m 2>/dev/null || true
      wait "$child" 2>/dev/null || true
      child=""
      _ls_stop_wd
    fi
    # what the script left behind has the rest of the same time: a suite's own cleanup may still run once its check is gone
    _rest=$((_ls_grace - (SECONDS - _t0))); [ "$_rest" -ge 1 ] || _rest=1
    _ls_drain "$_rest"
    _ls_drain_pg=""
    _ls_stop_guard
    rm -rf "$dir"
    exit "$_erc"
  }
  # Until the child's pid is known a signal is only noted: a stop that knew no child would take the stand-ins away and
  # leave the suite running without them.
  trap '_ls_got="INT 130"' INT
  trap '_ls_got="TERM 143"' TERM
  trap '_ls_got="HUP 129"' HUP
  _ls_me="$(exec sh -c 'echo $PPID')"
  case $- in *m*) _ls_m=1 ;; *) _ls_m=0 ;; esac
  if set -m 2>/dev/null; then
    _ls_pg=1
  fi
  # BASH_ENV is emptied: a file that prepends to PATH would put the real launcher ahead again in every bash below
  if [ "$_ls_pg" = 1 ]; then
    BASH_ENV="" PATH="$LAUNCHER_SENTINEL_BIN:$PATH" _LAUNCHER_SENTINEL="$dir" ${1+"$@"} &
  elif command -v perl >/dev/null 2>&1; then
    BASH_ENV="" PATH="$LAUNCHER_SENTINEL_BIN:$PATH" _LAUNCHER_SENTINEL="$dir" perl -e '$SIG{INT} = $SIG{QUIT} = "DEFAULT"; exec { $ARGV[0] } @ARGV or exit 127' ${1+"$@"} &
  else
    BASH_ENV="" PATH="$LAUNCHER_SENTINEL_BIN:$PATH" _LAUNCHER_SENTINEL="$dir" ${1+"$@"} &
  fi
  child=$!
  if [ "$_ls_pg" = 1 ]; then
    _ls_drain_pg="$child"
    # A SIGKILL to this shell's group reaches neither the suite, in a group of its own, nor any trap here: the guard, in
    # a third group, ends the suite once this shell is gone.
    # A killed shell nobody has reaped still answers kill -0; an empty ps answer says nothing, so it counts as alive.
    (while kill -0 "$_ls_me" 2>/dev/null; do
      _st="$(ps -o stat= -p "$_ls_me" 2>/dev/null)"
      [ "${_st#Z}" = "$_st" ] || break
      sleep 1
    done; launcher_sentinel_drain "$child"; rm -rf "$dir") </dev/null >/dev/null 2>&1 &
    _ls_guard=$!
  fi
  [ "$_ls_m" = 1 ] || set +m 2>/dev/null || true
  trap '_ls_stop INT 130' INT
  trap '_ls_stop TERM 143' TERM
  trap '_ls_stop HUP 129' HUP
  # shellcheck disable=SC2086 # two words on purpose: the signal and the exit code
  [ -z "$_ls_got" ] || _ls_stop $_ls_got
  rc=0
  wait "$child" || rc=$?
  child=""
  _ls_drain
  _ls_drain_pg=""
  _ls_stop_guard
  trap - INT TERM HUP
  if [ -s "$LAUNCHER_SENTINEL_CALLS" ]; then
    launcher_sentinel_report "$LAUNCHER_SENTINEL_CALLS" "$who" || true
    [ "$rc" -ne 0 ] || rc=1
  fi
  rm -rf "$dir"
  return "$rc"
}

launcher_sentinel_wrap() {
  local who="$1" script="$2" s="${_LAUNCHER_SENTINEL:-}" rc=0
  shift 2
  case "$s" in
    /*)
      if [ -d "$s/bin" ] && [ -f "$s/calls" ]; then
        case "$PATH" in
          "$s/bin:"*|"$s/bin") ;;
          # a BASH_ENV file or a suite's stub in front of it: back to the front, never one more run inside the last
          *) PATH="$s/bin:$PATH"; export PATH ;;
        esac
        return 0
      fi
      ;;
  esac
  launcher_sentinel_run "$who" "${BASH:-bash}" "$script" ${1+"$@"} || rc=$?
  exit "$rc"
}

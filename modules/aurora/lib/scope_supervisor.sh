# shellcheck shell=bash
# shellcheck disable=SC2034 # the sourcing script reads these variables
# Source from weekly-run in S12; bash 3.2. Reserve descriptors 7/8 for this channel (and 9 while it starts).
# EVERY child while active closes them, or the supervisor cannot see this shell die before that child ends:
#   foreground                scope_supervisor_child cmd ...
#   substitution, background  $(scope_supervisor_exec cmd ...), scope_supervisor_exec cmd ... &   ($! is then cmd)
#   a shell function there    $(exec 7>&- 8<&-; fn ...)
# The cap and SCOPE_SUPERVISOR_WAIT are whole seconds, at least 1.
scope_supervisor_child() ( exec 7>&- 8<&-; "$@"; )
scope_supervisor_exec() { exec 7>&- 8<&-; exec "$@"; } # only where bash has forked already: it replaces its process
scope_supervisor_close() { exec 7>&- 8<&-; SCOPE_SUPERVISOR_LIVE=; }
scope_supervisor_seconds() { case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac; }
scope_supervisor_reply() {
  local tok='' seq='' method='' receipt='' IFS=' ' # never `IFS=' ' read`: on 3.2 a trap that returns garbles its split
  if scope_supervisor_seconds "${SCOPE_SUPERVISOR_WAIT:-}" &&
     read -r -t "$SCOPE_SUPERVISOR_WAIT" tok seq method receipt <&8; then
    if [ "$tok $seq $method" = "$SCOPE_SUPERVISOR_TOKEN $1 $2" ] &&
       [ "${#receipt}" = 32 ]; then
      case "$receipt" in *[!0-9a-f]*) ;; *) SCOPE_SUPERVISOR_RECEIPT="$receipt"; return 0 ;; esac
    fi
  fi
  scope_supervisor_close
  return 1
}
scope_supervisor_start() { # module-lib-dir scope anchor day cap; only this shell opens the request writer
  [ -z "${SCOPE_SUPERVISOR_LIVE:-}" ] || return 1
  scope_supervisor_seconds "$5" || return 1
  local pipes seq='' method='' receipt='' ready='' IFS=' '
  SCOPE_SUPERVISOR_PID='' SCOPE_SUPERVISOR_TOKEN=''
  pipes="$(mktemp -d)" && [ -n "$pipes" ] || return 1
  # RDWR opens never block; 9 holds the reply writer until the child has it, so 8 meets no early end of input
  if ! { mkfifo "$pipes/request" "$pipes/reply" && exec 7<>"$pipes/request" && exec 8<>"$pipes/reply" &&
         exec 9>"$pipes/reply" && exec 8<"$pipes/reply"; }; then
    exec 7>&- 8<&- 9>&-
    rm -rf "$pipes"
    return 1
  fi
  # the closes stand apart from python's exec: bash 3.2 hands a program its saved copy of what that exec closes
  ( exec <"$pipes/request" >&9 7>&- 8<&- 9>&- || exit 1
    rm -rf "$pipes" # here too: this shell may end before its own rm below
    exec python3 "$1/scope_supervisor.py" "$2" "$3" "$4" "$$" "$5" ) &
  SCOPE_SUPERVISOR_PID=$! # this shell's own job: close the channel, then `wait` for it
  exec 9>&-
  SCOPE_SUPERVISOR_WAIT="$5" SCOPE_SUPERVISOR_LIVE=1 SCOPE_SUPERVISOR_SEQUENCE=0
  if read -r -t "$SCOPE_SUPERVISOR_WAIT" SCOPE_SUPERVISOR_TOKEN seq method receipt <&8 &&
     [ "$seq $method" = '0 claim' ] && [ "${#receipt}" = 32 ] &&
     [ "${#SCOPE_SUPERVISOR_TOKEN}" = 32 ]; then
    case "$SCOPE_SUPERVISOR_TOKEN$receipt" in *[!0-9a-f]*) ;; *)
      SCOPE_SUPERVISOR_RECEIPT="$receipt"; ready=1 ;;
    esac
  fi
  scope_supervisor_child rm -rf "$pipes" # readiness proves the supervisor has opened both pipes
  [ "$ready" != 1 ] || return 0
  scope_supervisor_close
  return 1
}
scope_supervisor_request() { # owner method, JSON positional-args array; failure permanently closes this channel
  [ "${SCOPE_SUPERVISOR_LIVE:-}" = 1 ] || return 1
  SCOPE_SUPERVISOR_SEQUENCE=$((SCOPE_SUPERVISOR_SEQUENCE + 1))
  local data LC_ALL=C
  printf -v data '["%s",%d,"%s",%s,"%s"]' "$SCOPE_SUPERVISOR_TOKEN" "$SCOPE_SUPERVISOR_SEQUENCE" "$1" "$2" "$SCOPE_SUPERVISOR_RECEIPT"
  if [ "${#data}" -le 4095 ] && scope_supervisor_seconds "${SCOPE_SUPERVISOR_WAIT:-}" && # unusable: send nothing
     printf '%s\n' "$data" >&7 &&
     scope_supervisor_reply "$SCOPE_SUPERVISOR_SEQUENCE" "$1"; then
    [ "$1" != retire ] || scope_supervisor_close
    return 0
  fi
  scope_supervisor_close
  return 1
}

#!/usr/bin/env bash
# One round trip on the real Drive, by hand in an attended session, never part of check.sh:
#   bash modules/drive-rig/tests/live.sh <a scratch file: id, link or synced path> <an address of your own>
# It shares the file with the address (no mail), reads it back, takes it back, and compares the list before and after.
set -eu
[ $# = 2 ] || { sed -n '2,4p' "$0" >&2; exit 2; }
rig="$(cd "$(dirname "$0")/../bin" && pwd)/drive-rig"
plan="$("$rig" share "$1" --to "$2" --quiet --dry-run)"   # ends here where the address has more already
case "$plan" in *": already so"*) echo "live: $2 is on the file already: take another address" >&2; exit 2 ;; esac
before="$("$rig" access "$1")"
# from here any end tries the take-back: a scratch file left shared is said, never silent
trap '"$rig" unshare "$1" --from "$2" || echo "live: $2 MAY STILL HAVE THE FILE: $rig access $1" >&2' EXIT
rc=0
"$rig" share "$1" --to "$2" --quiet || rc=$?
case "$rc" in 0) ;; 3) exit 3 ;; *) trap - EXIT; exit "$rc" ;; esac   # 3 may have changed it, another refusal has not
during="$("$rig" access "$1")"
"$rig" unshare "$1" --from "$2"
trap - EXIT
after="$("$rig" access "$1")"
printf '%s\n' "-- before" "$before" "-- shared" "$during" "-- after" "$after"
[ "$before" != "$during" ] || { echo "live: FAIL, nobody more was listed while shared" >&2; exit 1; }
[ "$before" = "$after" ] || { echo "live: FAIL, the list after is not the list before" >&2; exit 1; }
echo "live: ok"

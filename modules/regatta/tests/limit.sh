#!/usr/bin/env bash
# `regatta limit` and the live layer it writes (live-limits, 2026-11-01): set, get and list on this host
# and a peer; the layer read in front of the config by every reader (the core's config_read,
# dispatch's cap, headroom, berth, account's week ceiling); a value that outlives the overlay rewriting the
# config; a value the key's reader would refuse; a peer that cannot be reached; unset back to the config.
# Scratch HOME and config dirs; every host and login name made up (host-a, peer-b, peer-c, acct-x).
#   bash modules/regatta/tests/limit.sh
set -u
. "$(dirname "${BASH_SOURCE[0]}")/lib/suite.sh"
M="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$M/../.." && pwd)"
T="$(mktemp -d)"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset HEADROOM_HOST ACCOUNT_HOST CODEX_SESSION_ID AUTOFINISH_CALLER_UNATTENDED
export HOME="$T/home" REGATTA_CONFIG="$T/config" LIMIT_HOST=host-a
mkdir -p "$HOME" "$(cfg_own wharf-runs)" "$T/peer-b/wharf-runs" "$T/peer-c"
C="$(cfg_own)"
L="$M/bin/regatta"
W="$ROOT/modules/wharf-runs"
printf '%s\n' "$ROOT" > "$(cfg_own home)"

# the ssh stand-in: alias-b runs the command on peer-b's config dir, any other alias is unreachable
cat > "$T/ssh" <<'EOF'
#!/bin/sh
while [ "$1" = -o ]; do shift 2; done
[ "$1" = -- ] && shift
alias="$1"; shift
case "$alias" in
  alias-b) HOME="$PEER_B_HOME" REGATTA_CONFIG="$PEER_B" exec /bin/sh -c "$1" ;;
  *) echo "ssh: connect to host $alias port 22: Connection refused" >&2; exit 255 ;;
esac
EOF
chmod +x "$T/ssh"
export REGATTA_SSH="$T/ssh" PEER_B="$T/peer-b" PEER_B_HOME="$T/peer-b-home"
mkdir -p "$PEER_B_HOME"
printf 'peer-b:alias-b\npeer-c:alias-c\n' > "$C/wharf-runs/ssh"

fails=0
# what this host's readers read, each in a fresh process
cap() { DISPATCH_HOST="${1:-host-a}" "$W/bin/dispatch" --cap 2>/dev/null; }
floor() { DISPATCH_HOST="${1:-host-a}" "$W/bin/dispatch-queue" claim-floor 2>/dev/null; }
lines() { python3 -I -c "
import sys; sys.path.insert(0, '$M/hooks'); import common
print(' '.join(common.config_lines(sys.argv[1]) or []))" "$1"; }

if [ "${1:-}" = --groups ]; then
  python3 "$M/tests/limit_groups.py" "$M" "$T"
  exit "$?"
fi

echo "limit: the merge"
mrg() { python3 -I -c "
import sys, json; sys.path.insert(0, '$M/hooks'); import common
print(' '.join(common.live_merge(json.loads(sys.argv[1]), json.loads(sys.argv[2])) or []))" "$1" "$2"; }
check "$(mrg '["host-a:5"]' '["host-a:3","host-b:4","*:2"]')" "host-a:5 host-b:4 *:2" "a layer line for a host replaces the config's line for it, and stands first"
check "$(mrg '["HOST-A:5"]' '["host-a:3"]')" "HOST-A:5" "  words compare lower-case"
check "$(mrg '["2"]' '["1.5","log"]')" "2" "a plain layer line replaces every plain line"
check "$(mrg '["2"]' '["host-a:3","1.5"]')" "2 host-a:3" "  and keeps the config's host lines"
check "$(mrg '[]' '["1.5"]')" "1.5" "an empty layer is no layer"
check "$(mrg '["*:90"]' 'null')" "*:90" "a layer over no config file"

echo "limit: set and get on this host"
printf 'host-a:3\n' > "$C/wharf-runs/run-cap"
check "$(cap)" 3 "before: dispatch --cap reads the config's 3"
out=$("$L" limit set --why t run-cap host-a:5 2>&1); rc=$?
check "$rc" 0 "set run-cap host-a:5"
check "$(cat "$C/live/wharf-runs/run-cap")" "host-a:5" "  the line is in this host's live layer"
check "$(cat "$C/wharf-runs/run-cap")" "host-a:3" "  and the config file is untouched"
check "$(cap)" 5 "  dispatch --cap reads 5 on its next call"
check "$("$L" limit get run-cap --on host-a | awk '{print $3, $4}')" "5 live" "  get: 5, from the live layer"
check "$(grep -c '"key": "wharf-runs/run-cap"' "$HOME/.local/state/regatta/limits.jsonl")" 1 "  a log row"

echo "limit: a run cap of 0 is a value, the host's pause"
out=$("$L" limit set --why t run-cap host-a:0 2>&1); rc=$?
check "$rc" 0 "set run-cap host-a:0: its trial reads 0 back"
check "$(cap) $("$L" limit get run-cap --on host-a | awk '{print $3, $4}')" "0 0 live" "  dispatch --cap and limit get read 0, never the default"
out=$("$L" limit set --why t run-cap host-a:00 2>&1); rc=$?
check "$([ "$rc" != 0 ] && echo refused) $(cap)" "refused 0" "  a 00 is no cap: refused, the pause kept"
"$L" limit set --why t run-cap host-a:5 > /dev/null 2>&1
check "$(cap)" 5 "  a positive value resumes it"

echo "limit: it outlives the overlay's --config"
# the overlay rewrites every key it holds, through a temporary file and a rename (bootstrap.sh's cmd_config)
printf 'host-a:3\n' > "$C/wharf-runs/run-cap.tmp" && mv -f "$C/wharf-runs/run-cap.tmp" "$C/wharf-runs/run-cap"
printf 'host-a:normal\n*:low\n' > "$C/wharf-runs/claim-floor"
check "$(cap)" 5 "a run-cap rewritten by --config: dispatch still reads 5"
"$L" limit set --why t claim-floor host-a:high > /dev/null 2>&1
printf 'host-a:normal\n*:low\n' > "$C/wharf-runs/claim-floor"
check "$(floor)" high "claim-floor reads the layer's high over the config's normal"
check "$(floor other-host)" low "  and another host still reads the config's *:low"
check "$(lines wharf-runs/claim-floor)" "host-a:high *:low" "  the core's config_lines merges the same"

echo "limit: the other readers"
# finish-linger (finish-two-phase S1): check --linger is its trial reader, plain whole minutes from 0, 240 at most
"$L" limit set --why t wharf-runs/finish-linger host-a:45 > /dev/null 2>&1
check "$?:$("$W/bin/check" --linger)" "0:45" "set finish-linger 45, including its trial read: check --linger reads it"
for v in 045 241 soon -1; do
  "$L" limit set --why t finish-linger "host-a:$v" > /dev/null 2>&1
  check "$?" 2 "finish-linger refuses $v"
done
"$L" limit unset --why t finish-linger host-a > /dev/null 2>&1
check "$("$W/bin/check" --linger)" 30 "unset finish-linger: check --linger reads the default 30"
# verdict-wait (finish-two-phase S3): autofinish-run verdict-wait is its trial reader, plain whole hours 1..168, default 6
"$L" limit set --why t wharf-runs/verdict-wait host-a:12 > /dev/null 2>&1
check "$?:$("$W/bin/autofinish-run" verdict-wait)" "0:12" "set verdict-wait 12, including its trial read: autofinish-run verdict-wait reads it"
for v in 0 06 169 soon -1; do
  "$L" limit set --why t verdict-wait "host-a:$v" > /dev/null 2>&1
  check "$?" 2 "verdict-wait refuses $v"
done
"$L" limit unset --why t verdict-wait host-a > /dev/null 2>&1
check "$("$W/bin/autofinish-run" verdict-wait)" 6 "unset verdict-wait: autofinish-run verdict-wait reads the default 6"
# reserve-ttl (queue-no-eat S5): dispatch-queue reserve-ttl is its trial reader, whole minutes 1..240, default 30
"$L" limit set --why t wharf-runs/reserve-ttl host-a:45 > /dev/null 2>&1
check "$?:$(python3 "$W/bin/dispatch-queue" reserve-ttl)" "0:45" "set reserve-ttl 45, including its trial read: dispatch-queue reserve-ttl reads it"
for v in 0 045 241 soon -1; do
  "$L" limit set --why t reserve-ttl "host-a:$v" > /dev/null 2>&1
  check "$?" 2 "reserve-ttl refuses $v"
done
"$L" limit unset --why t reserve-ttl host-a > /dev/null 2>&1
check "$(python3 "$W/bin/dispatch-queue" reserve-ttl)" 30 "unset reserve-ttl: dispatch-queue reserve-ttl reads the default 30"
# high-slot-below (the slot a small run cap keeps for high work): dispatch-queue high-slot-below is its trial reader
"$L" limit set --why t wharf-runs/high-slot-below host-a:4 > /dev/null 2>&1
check "$?:$(DISPATCH_HOST=host-a python3 "$W/bin/dispatch-queue" high-slot-below)" "0:4" "set high-slot-below 4, including its trial read"
for v in 33 -1 many; do
  "$L" limit set --why t high-slot-below "host-a:$v" > /dev/null 2>&1
  check "$?" 2 "high-slot-below refuses $v"
done
"$L" limit unset --why t high-slot-below host-a > /dev/null 2>&1
check "$(DISPATCH_HOST=host-a python3 "$W/bin/dispatch-queue" high-slot-below)" 3 "unset high-slot-below reads the default 3"
check "$(DISPATCH_HOST=host-a "$W/bin/dispatch-rc" own-cap)" none "own-cap absent: no own ceiling"
"$L" limit set --why t wharf-runs/own-cap 4 --on host-a > "$T/own-cap.out" 2>&1
check "$?" 0 "set own-cap 4 --on host-a, including its trial read"
check "$(DISPATCH_HOST=host-a "$W/bin/dispatch-rc" own-cap)" 4 "the own reader sees the live line"
check "$("$L" limit get own-cap --on host-a | awk '{print $3, $4}')" "4 live" "get own-cap: 4 live"
for v in 0 04 1000 many; do
  "$L" limit set --why t own-cap "$v" --on host-a > /dev/null 2>&1
  check "$?" 2 "own-cap refuses $v through its trial reader"
done
"$L" limit unset --why t own-cap host-a > /dev/null 2>&1
check "$(DISPATCH_HOST=host-a "$W/bin/dispatch-rc" own-cap)" none "unset own-cap restores the absent default"
# run-memory-cap: systemd-launchctl memory-cap is its trial reader
check "$(DISPATCH_HOST=host-a python3 "$W/bin/systemd-launchctl" memory-cap)" auto "run-memory-cap absent: auto"
for v in 16G off 0 auto; do
  "$L" limit set --why t run-memory-cap "host-a:$v" > /dev/null 2>&1
  check "$?:$(DISPATCH_HOST=host-a python3 "$W/bin/systemd-launchctl" memory-cap)" "0:$v" "set run-memory-cap $v, including its trial read"
done
for v in 16 0G lots; do
  "$L" limit set --why t run-memory-cap "host-a:$v" > /dev/null 2>&1
  check "$?" 2 "run-memory-cap refuses $v"
done
"$L" limit unset --why t run-memory-cap host-a > /dev/null 2>&1
check "$(DISPATCH_HOST=host-a python3 "$W/bin/systemd-launchctl" memory-cap)" auto "unset run-memory-cap reads auto again"
printf 'host-a:abc\n' > "$C/wharf-runs/own-cap"
"$L" limit get own-cap --on host-a > /dev/null 2>&1
check "$?" 3 "get own-cap over a malformed config: its reader refuses, never a value"
rm -f "$C/wharf-runs/own-cap"
printf 'host-a:avail=10,rate=40\n*:avail=15,rate=30\n' > "$C/wharf-runs/headroom"
"$L" limit set --why t headroom host-a:avail=20,rate=30 > /dev/null 2>&1
check "$(HEADROOM_HOST=host-a "$W/bin/headroom" limits 2>/dev/null)" "avail=20,rate=30" "headroom reads the layer's line"
printf '1.5\nlog\n' > "$C/wharf-runs/load-max"
"$L" limit set --why t load-max host-a:2 > /dev/null 2>&1
check "$("$W/bin/berth" --load-key wharf-runs/load-max)" 2 "berth's load key: the plain layer replaces 1.5 log"
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "opus-high=1,sonnet-high=1,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=1,neon-xhigh=1" "the builder coin's odds: no value reads the default, every arm 1 but Argon, Hydrogen in Argon's place (Neon 1 and Hydrogen xhigh 1, the owner's 2026-11-23 odds; Opus xhigh 1, appended by opus-xhigh)"
printf 'opus-high=1,\nsonnet-high=2,\nargon-high=2\n' > "$C/wharf-runs/builder-odds"   # the overlay's one word per line
"$L" limit set --why t builder-odds 'host-a:argon-high=0, carbon-high=2, opus-high=2,sonnet-high=1' > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "opus-high=2,sonnet-high=1,argon-high=0,carbon-high=2" "  set over the config's lines: the draw reads the layer's alone, in the arms' order"
printf 'shadow\n' > "$C/wharf-runs/diverge-mode"
"$L" limit set --why t diverge-mode host-a:arm > /dev/null 2>&1
check "$("$W/bin/build-review" limit diverge-mode)" arm "build-review's diverge-mode: armed live over the config's shadow (rabbit-holes S1, D2-B)"
"$L" limit unset --why t diverge-mode host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit diverge-mode)" shadow "  unset: the config's shadow again"
for v in 0 15 30; do   # the third reader's trial (third-reader-redo S2): a fleet count, 0 its off
  "$L" limit set --why t third-reader "host-a:$v" > /dev/null 2>&1
  check "$?:$("$W/bin/build-review" limit third-reader)" "0:$v" "set third-reader $v, including its trial read"
done
"$L" limit unset --why t third-reader host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit wharf-runs/third-reader 2>&1)" 30 "  unset: the default 30"
printf 'many\n' > "$(cfg_own wharf-runs/third-reader)"
check "$("$W/bin/build-review" limit third-reader 2>/dev/null)" 0 "  a config line that does not read: off, never the default"
rm -f "$(cfg_own wharf-runs/third-reader)"
# handback-* (park-prevention S4, R17): `dispatch-queue limit` is their trial reader, as every queue limit's: whole numbers in bounds, the waits in seconds and -park a count
"$L" limit set --why t wharf-runs/handback-park host-a:7 > /dev/null 2>&1
check "$?:$("$W/bin/dispatch-queue" limit wharf-runs/handback-park)" "0:7" "set handback-park 7, including its trial read"
for v in 0 07 51 many; do
  "$L" limit set --why t handback-park "host-a:$v" > /dev/null 2>&1
  check "$?" 2 "handback-park refuses $v through its trial reader"
done
"$L" limit unset --why t handback-park host-a > /dev/null 2>&1
check "$("$W/bin/dispatch-queue" limit wharf-runs/handback-park 2>/dev/null)" 5 "  unset: the default 5"
"$L" limit set --why t wharf-runs/neutral-side-refs host-a:on > /dev/null 2>&1
check "$?:$("$W/bin/dispatch-queue" limit wharf-runs/neutral-side-refs)" "0:on" "set neutral-side-refs on through its trial reader (lib/siderefs.py)"
"$L" limit set --why t neutral-side-refs host-a:maybe > /dev/null 2>&1; check "$?" 2 "  which refuses another word"
"$L" limit unset --why t neutral-side-refs host-a > /dev/null 2>&1
check "$("$W/bin/dispatch-queue" limit wharf-runs/neutral-side-refs)" off "  unset: off"
"$L" limit set --why t handback-wait host-a:900 > /dev/null 2>&1
check "$?:$("$W/bin/dispatch-queue" limit wharf-runs/handback-wait)" "0:900" "set handback-wait 900 through the same reader"
"$L" limit unset --why t handback-wait host-a > /dev/null 2>&1
printf '8 (a hand-written note)\n' > "$(cfg_own wharf-runs/handback-park)"
check "$("$W/bin/dispatch-queue" limit wharf-runs/handback-park 2>&1)" 8 "  a config line's note after the value, by the core's rule (a token opening with \`(\`)"
printf '8\n#\nraised\nfor\nthe\nweek\n' > "$(cfg_own wharf-runs/handback-park)"
check "$("$W/bin/dispatch-queue" limit wharf-runs/handback-park 2>&1)" 8 "  a \`#\` note the overlay writes one word per line, after the value"
printf '# a comment line\n8\n' > "$(cfg_own wharf-runs/handback-park)"
check "$("$W/bin/dispatch-queue" limit wharf-runs/handback-park 2>&1)" 8 "  a comment line before the value"
rm -f "$(cfg_own wharf-runs/handback-park)"
# the review keys take the project shape since overhead-roi S5 (D3-B): `<project>:<value>`, `*:` for the rest
"$L" limit set --why t build-review-narrow '*:off' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-narrow)" off "build-review's narrow round: off live (review-narrow-round)"
"$L" limit unset --why t build-review-narrow '*' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-narrow)" on "  unset: on, the default"
"$L" limit set --why t build-review-bar '*:any' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-bar)" any "build-review's round bar: any live (review-economy S1)"
"$L" limit unset --why t build-review-bar '*' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-bar)" code "  unset: code, the default"
"$L" limit set --why t build-review-cap-action '*:stop' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-cap-action)" stop "build-review's cap action: stop live (review-economy S2)"
"$L" limit unset --why t build-review-cap-action '*' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-cap-action)" fix-and-land "  unset: fix-and-land, the default"
"$L" limit set --why t build-review-rounds '*:4' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-rounds)" 4 "build-review's round cap: 4 live"
# a project and a wildcard trial read (overhead-roi S5): each value is tried by build-review's reader for its own project
out=$("$L" limit set --why t build-review-rounds 'shop:docs=0,lt100=1,lt300=1,ge1000=3' --on host-a 2>&1); rc=$?
check "$rc" 0 "a project's banded round cap passes its trial read for that project: $out"
check "$("$W/bin/build-review" limit build-review-rounds --project shop)" "docs=0,lt100=1,lt300=1,lt1000=3,ge1000=3" \
  "  build-review reads the project's own line"
check "$("$W/bin/build-review" limit build-review-rounds --project other)" 4 "  and another project the wildcard's"
out=$("$L" limit set --why t build-review-rounds 'shop:docs=0,lt100=0,ge1000=3' --on host-a 2>&1); rc=$?
check "$rc" 2 "a code band under one round is refused before any write (the floor F8): $out"
"$L" limit unset --why t build-review-rounds '*' shop --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit build-review-rounds 2>/dev/null)" "docs=0,lt100=1,lt300=2,lt1000=2,ge1000=2" \
  "  unset: the file default, the owner's cap of 2 with one round under 100 lines spelt out"
# the upgrade: a live value written while the key was plain (a bare line) still reads, for every project
printf '2\n' > "$(cfg_own live/wharf-runs/build-review-rounds)"
check "$("$W/bin/build-review" limit build-review-rounds --project shop)" 2 "a plain past's live cap of 2 still reads, as \`*:\`"
check "$("$L" limit get build-review-rounds --project shop --on host-a 2>&1 | grep -c 'live')" 1 "  and the core says it is live"
rm -f "$(cfg_own live/wharf-runs/build-review-rounds)"
# the tug's switches (queue-root-cause S19): a line per scope, a file per writer, so neither set carries the other's word
# (their reader clears a scope's name by the caller's own registry, which the trial hands it; one under HOME, here with
# sealed-x open, judges nothing)
printf '{"repos": {}, "scopes": {"shop": {"repos": ["shop"]}, "other": {"repos": ["other"]}, "sealed-x": {"repos": ["x"], "confidential": true}}}\n' > "$T/tug-repos.json"
H="$T/home"; mkdir -p "$H/.config/regatta/wharf" "$(cfg_own wharf)"; cp "$T/tug-repos.json" "$(cfg_own wharf/repos.json)"
printf '{"repos": {}, "scopes": {"sealed-x": {"repos": ["x"]}}}\n' > "$H/.config/regatta/wharf/repos.json"
"$L" limit set --why t tug-s1 shop:pass --on host-a > /dev/null 2>&1; rc=$?
"$L" limit set --why t tug-s2 shop:pass other:fail --on host-a > /dev/null 2>&1
check "$rc:$("$W/bin/dispatch-queue" limit tug-s1 --project shop):$("$W/bin/dispatch-queue" limit tug-s2 --project shop)" "0:pass:pass" \
  "tug-s1 and tug-s2 pass their trial reads, each set leaving the other's file"
"$L" limit set --why t tug-s1 shop:fail --on host-a > /dev/null 2>&1
check "$("$W/bin/dispatch-queue" limit tug-s1 --project shop):$("$W/bin/dispatch-queue" limit tug-s2 --project other)" "fail:fail" \
  "  a fail after a pass takes its line, another scope's stays"
for v in tug-s1=shop:maybe 'tug-s1=*:pass' tug-live=shop:pass 'tug-live=*:on' tug-live=shpo:off; do
  "$L" limit set --why t "${v%%=*}" "${v#*=}" --on host-a > /dev/null 2>&1
  check "$?" 2 "  $v is refused before any write"
done
"$L" limit set --why t tug-live '*:off' --on host-a > /dev/null 2>&1; rc=$?
check "$rc:$("$W/bin/dispatch-queue" limit tug-live --project shop)" "0:off" "  the brake, *:off on tug-live, passes its trial read"
"$L" limit list --project web --on host-a > "$T/tug-list" 2>&1
check "$?:$(grep -c 'wharf-runs/tug-.* off  *' "$T/tug-list")" "0:3" "  list --project of a repo no scope is named after answers, the switches with it"
out=$("$L" limit set --why t tug-live shop:canary --on host-a 2>&1); rc=$?
case "$rc:$out" in 3:*"the brake"*) said=yes;; *) said="$rc:$out";; esac
check "$said" yes "  a scope's own line set under the brake exits 3 and names it"
"$L" limit unset --why t tug-live shop --on host-a > /dev/null 2>&1
"$L" limit unset --why t tug-live '*' --on host-a > /dev/null 2>&1
# a partial rollout: a pass that reached some hosts holds only where both stand
printf '%s\n' "$ROOT" > "$PEER_B/home"
mkdir -p "$PEER_B/wharf"; cp "$T/tug-repos.json" "$PEER_B/wharf/repos.json"
"$L" limit set --why t tug-s1 shop:pass --on host-a --over > /dev/null 2>&1
"$L" limit set --why t tug-s1 shop:off --on peer-b --over > /dev/null 2>&1
check "$?" 0 "  a peer alone takes its line and reads it back"
out=$("$L" limit set --why t tug-s1 shop:pass --on peer-b,peer-c --over 2>&1); rc=$?
view() { REGATTA_CONFIG="$1" "$W/bin/dispatch-queue" limit tug-live --project shop --effective 2>/dev/null; }
case "$rc:$out" in 3:*"could not reach peer-c"*) said=yes;; *) said="$rc:$out";; esac
check "$said $(view "$C") $(view "$PEER_B")" "yes mode=canary,s1=pass,s2=pass mode=off,s1=pass,s2=off" \
  "  a pass that missed peer-c exits 3 and names it, and peer-b, with one of the two, stays off"
"$L" limit unset --why t tug-s1 shop --on peer-b > /dev/null 2>&1; rm -f "$PEER_B/home" "$PEER_B/wharf/repos.json"
# a confidential scope's name is refused by the trial, from the caller's registry, before any host or log holds it
"$L" limit set --why t tug-live sealed-x:off --on host-a > /dev/null 2>&1
check "$?:$(grep -rl sealed-x "$C/live" "$H/.local" 2>/dev/null)" "2:" "  a confidential scope's name is written nowhere"
out=$("$L" limit unset --why t tug-live sealed-x --on host-a 2>&1); rc=$?
check "$rc:$(grep -rl sealed-x "$C/live" "$H/.local" 2>/dev/null)" "2:" "  nor by an unset with no line to take ($out)"
printf 'sealed-x:off\nshop:off\n' > "$(cfg_own live/wharf-runs/tug-live)"
"$L" limit unset --why t tug-live sealed-x --on host-a > /dev/null 2>&1
check "$?:$(cat "$C/live/wharf-runs/tug-live"):$(grep -rl sealed-x "$H/.local" 2>/dev/null)" "0:shop:off:" "  a line under it goes, logged by the hex"
"$L" limit unset --why t tug-live shop --on host-a > /dev/null 2>&1
"$L" limit unset --why t tug-s1 shop --on host-a > /dev/null 2>&1
"$L" limit unset --why t tug-s2 shop other --on host-a > /dev/null 2>&1
check "$("$W/bin/dispatch-queue" limit tug-live --project shop):$("$W/bin/dispatch-queue" limit tug-s1 --project shop)" "auto:off" \
  "  unset: auto, and no verdict"
# a live layer that holds every scope off with no line saying so is never written over (round 1 of the landing review)
tl="$(cfg_own live/wharf-runs/tug-live)"; mkdir -p "${tl%/*}"
for bad in '*:off \377\n' '# brake\n' '# hold every scope\noff\n' ''; do
  printf "$bad" > "$tl"; cp "$tl" "$T/tug-held"
  out=$("$L" limit set --why t tug-live shop:canary --on host-a 2>&1); rc=$?
  "$L" limit unset --why t tug-live shop --on host-a > /dev/null 2>&1; rcu=$?
  case "$out" in *"repair or remove that file"*) said=yes;; *) said="$out";; esac
  check "$rc:$rcu:$said:$(cmp "$tl" "$T/tug-held" 2>&1)" "3:3:yes:" "  a live tug-live of '$bad' is written over by no set or unset"
  out=$("$L" limit get tug-live --on host-a 2>&1); rc=$?
  case "$rc:$out" in 3:*" off "*"does not read as lines"*) said=yes;; *) said="$rc:$out";; esac
  check "$said" yes "    and a get with no --project says off, never the default"
done
printf '# a note\nother:off\n' > "$tl"
"$L" limit set --why t tug-live shop:off --on host-a > /dev/null 2>&1
check "$?:$(sort "$tl" | tr '\n' ' ')" "0:other:off shop:off " "  a note beside lines that read holds nothing"
rm -f "$tl"
mkdir -p "$PEER_B/live/wharf-runs"; rm -f "$PEER_B/live/wharf-runs/tug-live"
for bad in link bytes; do
  if [ "$bad" = link ]; then ln -s "$T/gone" "$PEER_B/live/wharf-runs/tug-live"; else printf '*:off \377\n' > "$PEER_B/live/wharf-runs/tug-live"; fi
  out=$("$L" limit set --why t tug-live shop:off --on host-a,peer-b --over 2>&1); rc=$?
  case "$out" in *"tug-live on peer-b: not written"*) said=yes;; *) said="$out";; esac
  check "$rc:$said:$(cat "$tl"):$(grep -c shop "$PEER_B/live/wharf-runs/tug-live" 2>/dev/null)" "3:yes:shop:off:$([ "$bad" = link ] || echo 0)" \
    "  a peer's ($bad) is left alone too, the other host written"
  out=$("$L" limit get tug-live --on peer-b 2>&1); rc=$?
  case "$rc:$out" in 3:*" off "*"does not read as lines"*) said=yes;; *) said="$rc:$out";; esac
  check "$said" yes "    and a get of it with no --project says off"
  rm -f "$PEER_B/live/wharf-runs/tug-live" "$tl"
done
# an upper-case stop is a stop, and a brake in the config is lifted by its own word
out=$("$L" limit set --why t tug-live '*:OFF' --on host-a 2>&1)
check "$?:$("$W/bin/dispatch-queue" limit tug-live --project shop)" "0:off" "  *:OFF takes effect and says nothing of another brake"
"$L" limit unset --why t tug-live '*' --on host-a > /dev/null 2>&1
printf '*:off\n' > "$(cfg_own wharf-runs/tug-live)"
out=$("$L" limit set --why t tug-live shop:canary --on host-a 2>&1); rc=$?
case "$rc:$out" in 3:*'set to `*:auto`'*) said=yes;; *) said="$rc:$out";; esac
check "$said" yes "  a config's brake: the message names the set that lifts it"
"$L" limit unset --why t tug-live shop --on host-a > /dev/null 2>&1; rm -f "$(cfg_own wharf-runs/tug-live)"
# an unset clears its word as a set does: a name the registry lacks, or one shaped as a hex, reaches no log
printf '{"repos": {}, "scopes": {"shop": {"repos": ["shop"]}, "sealed-x": {"repos": ["x"], "confidential": true}, "deadbeef": {"repos": [], "confidential": true}}}\n' > "$(cfg_own wharf/repos.json)"
for w in hidden-z deadbeef; do
  out=$("$L" limit unset --why t tug-live "$w" --on host-a,peer-b 2>&1); rc=$?
  case "$out" in *"$w"*) said=named;; *) said=unnamed;; esac
  check "$rc:$said:$(grep -rl "$w" "$H/.local" "$PEER_B_HOME" 2>/dev/null)" "2:unnamed:" "  an unset of $w, no line under it, is refused, unprinted and unlogged"
done
printf 'hidden-z:off\nshop:off\n' > "$tl"
out=$("$L" limit unset --why t tug-live hidden-z --on host-a 2>&1); rc=$?
case "$out" in *hidden-z*) said=named;; *) said=unnamed;; esac
check "$rc:$said:$(cat "$tl"):$(grep -rl hidden-z "$H/.local" 2>/dev/null)" "0:unnamed:shop:off:" "  a line under it goes, logged by its hex"
rm -f "$tl"
# get by a confidential scope's name reads the line under its hex, source and history too, and hands no peer the name
hx=$(python3 -I -c "import sys; sys.path.insert(0, '$M/hooks'); import common; print(common.scope_marker('sealed-x')[len(common.SCOPE_MARK):])")
"$L" limit set --why t tug-live "$hx:canary" --on host-a --over > /dev/null 2>&1
out=$("$L" limit get tug-live --project sealed-x --on host-a 2>&1)
case "$out" in *"canary"*"live (project $hx)"*"auto → canary"*) said=yes;; *) said="$out";; esac
check "$said" yes "  get --project of its name says live, with the line's last change"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\nexec "%s" "$@"\n' "$T/ssh-said" "$T/ssh" > "$T/ssh-log"; chmod +x "$T/ssh-log"
REGATTA_SSH="$T/ssh-log" "$L" limit get tug-live --project sealed-x --on peer-b > /dev/null 2>&1
check "$([ -s "$T/ssh-said" ] && grep -c sealed-x "$T/ssh-said")" 0 "  and no peer is handed the name"
"$L" limit unset --why t tug-live "$hx" --on host-a --over > /dev/null 2>&1
# --why is kept by every log too
printf 'sealed-x:off\n' > "$tl"
"$L" limit set --why 'Sealed-X parks' tug-live "$hx:off" --on host-a,peer-b --over > /dev/null 2>&1; rc=$?
"$L" limit unset --why 'sealed-x, flagged' tug-live sealed-x --on host-a --over > /dev/null 2>&1; rcu=$?
check "$rc:$rcu:$(cat "$tl"):$(grep -ril sealed-x "$H/.local" "$PEER_B_HOME" 2>/dev/null)" "2:2:sealed-x:off:" "  a --why naming a confidential scope is refused, by set and unset, and logged nowhere"
rm -f "$tl"
# a stop stored on a peer whose registry lacks the scope: said so, never an unset advised
printf '%s\n' "$ROOT" > "$PEER_B/home"; mkdir -p "$PEER_B/wharf"; printf '{"repos": {}, "scopes": {}}\n' > "$PEER_B/wharf/repos.json"
out=$("$L" limit set --why t tug-live shop:off --on peer-b --over 2>&1); rc=$?
case "$rc:$out" in *"takes the value back"*) said="$out";; 3:*"repair that registry"*) said=yes;; *) said="$rc:$out";; esac
check "$said:$(cat "$PEER_B/live/wharf-runs/tug-live")" "yes:shop:off" "  a stop a peer's registry cannot clear is said stored, with no unset advised"
rm -rf "$PEER_B/live/wharf-runs/tug-live" "$PEER_B/home" "$PEER_B/wharf/repos.json"
# a torn registry, or a name two scopes share by case, cannot say whose name it is: no host is asked
: > "$T/ssh-said"
printf '{"repos": {}, "scopes": {"Quay": {"repos": [], "confidential": true}, "quay": {"repos": []}}}\n' > "$(cfg_own wharf/repos.json)"
REGATTA_SSH="$T/ssh-log" "$L" limit get tug-live --project quay --on peer-b > /dev/null 2>&1; rc=$?
printf '{' > "$(cfg_own wharf/repos.json)"
REGATTA_SSH="$T/ssh-log" "$L" limit get tug-live --project sealed-x --on peer-b > /dev/null 2>&1
check "$rc:$?:$(grep -c 'sealed-x\|quay' "$T/ssh-said")" "3:3:0" "  a registry that cannot clear the name: could not tell, and no peer is handed it"
# the brake still works under it, its --why kept nowhere
"$L" limit set --why 'sealed-x parks' tug-live '*:off' --on host-a,peer-b --over > /dev/null 2>&1; rc=$?
got=$(cat "$tl" "$PEER_B/live/wharf-runs/tug-live" | tr '\n' ' ')
"$L" limit unset --why 'sealed-x is fine' tug-live '*' --on host-a,peer-b --over > /dev/null 2>&1; rcu=$?
kept=$(cat "$H/.local/state/regatta/limits.jsonl" "$PEER_B_HOME/.local/state/regatta/limits.jsonl" | grep -c 'not kept: the registry did not read here')
check "$rcu:$got:$kept:$(grep -rl sealed-x "$H/.local" "$PEER_B_HOME" 2>/dev/null)" "0:*:off *:off :6:" "  with a torn registry the brake is set and lifted (set exit $rc), its --why kept in no log"
printf '{"repos": {}, "scopes": {"shop": {"repos": ["shop"]}}}\n' > "$(cfg_own wharf/repos.json)"
"$L" limit set --why t tug-live sealed-x:off --on host-a > /dev/null 2>&1
check "$?:$(grep -rl sealed-x "$C/live" "$H/.local" 2>/dev/null)" "2:" "  nor where the registry found does not list it"
rm -f "$(cfg_own wharf/repos.json)" "$T/tug-repos.json"
"$L" limit set --why t tug-live sealed-x:off --on host-a > /dev/null 2>&1
check "$?:$(grep -rl sealed-x "$C/live" "$H/.local" 2>/dev/null)" "2:" "  nor where no registry is found to clear it"
rm -f "$H/.config/regatta/wharf/repos.json"
# review-gate's tiers: a trial read per project, the bounds the reader's
out=$("$L" limit set --why t review-tiers 'shop:one=50,xhigh=1000' --on host-a 2>&1); rc=$?
check "$rc" 0 "review-gate's tiers pass their trial read: $out"
check "$("$W/../wharf/bin/review-gate" limit wharf/review-tiers --project shop)" "one=50,xhigh=1000" "  review-gate reads them for the project"
out=$("$L" limit set --why t review-tiers '*:one=400' --on host-a 2>&1); rc=$?
check "$rc" 2 "  one=400 is refused, past one's bound of 300: $out"
out=$("$L" limit set --why t review-tiers 'shop:one=150' --on host-a 2>&1); rc=$?
check "$rc" 0 "  a value naming one tier reads back as itself (the other keeps its default): $out"
"$L" limit unset --why t review-tiers shop --on host-a > /dev/null 2>&1
# todo-md's bug-file-max (issue loop S4): a plain fleet limit, 1 to 999, tried through `todo-md limit`
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max)" 3 "todo-md's bug-file-max: 3 by default"
out=$("$L" limit set --why t bug-file-max host-a:5 2>&1); rc=$?
check "$rc" 0 "  bug-file-max passes its trial read: $out"
check "$("$W/../wharf/bin/todo-md" limit)" 5 "  and todo-md reads the live layer's 5"
check "$("$L" limit get bug-file-max --on host-a | awk '{print $3, $4}')" "5 live" "  get bug-file-max: 5 live"
mkdir -p "$(cfg_own wharf)" && printf '\377\376' > "$(cfg_own wharf/bug-file-max)"
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>/dev/null)" 5 "  an unreadable base file leaves the live layer's 5 in force"
printf '# the owner\n4\n' > "$(cfg_own wharf/bug-file-max)"
"$L" limit unset --why t bug-file-max host-a > /dev/null 2>&1
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max)" 4 "  unset restores the base file's 4 (past a note line)"
printf '4\n#\nwas\n2\n' > "$(cfg_own wharf/bug-file-max)"
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>&1)" 4 "  one-word-per-line # note after the count keeps 4 with no warning"
printf '4\n(was\n2)\n' > "$(cfg_own wharf/bug-file-max)"
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>&1)" 4 "  one-word-per-line ( note after the count keeps 4 with no warning"
printf '(the owner, 2026-12-01)\n4\n' > "$(cfg_own wharf/bug-file-max)"
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>&1)" 4 "  a ( note closed on its own line before the count keeps 4 with no warning"
for v in '#\nthe\nowner\n4' '(set\nby\nme)\n4'; do
  printf "$v\n" > "$(cfg_own wharf/bug-file-max)"
  out=$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>&1)
  check "$(printf '%s' "$out" | tail -1)|$(printf '%s' "$out" | grep -c 'holds no count outside its notes.*the default, 3, used')" "3|1" \
    "  a one-word-per-line note before the count ($v) reads as the default, said, never silently"
done
printf 'laptop:5\n' > "$(cfg_own wharf/bug-file-max)"
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>/dev/null)" 3 "  a worded base line alone is no plain fleet value: the default, 3"
check "$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>&1 | grep -c "is 'laptop:5'.*the default, 3, used")" 1 "  …and warns on stderr"
out=$("$L" limit set --why t bug-file-max host-a:4 2>&1); rc=$?
check "$rc|$("$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>&1)" "0|4" "  regatta limit set succeeds over a worded base file ($out)"
"$L" limit unset --why t bug-file-max host-a > /dev/null 2>&1
rm -f "$(cfg_own wharf/bug-file-max)"
# a core that does not import (a relative log-dir fails config_problems): `todo-md limit` could not tell, exit 4,
# never the default printed as this host's value
mkdir -p "$T/broken-cfg/regatta" && printf 'relative/logs\n' > "$T/broken-cfg/regatta/log-dir"
out=$(REGATTA_CONFIG="$T/broken-cfg" "$W/../wharf/bin/todo-md" limit wharf/bug-file-max 2>&1); rc=$?
check "$rc|$(printf '%s' "$out" | grep -c 'stopped on ImportError')" "4|1" "  a core that does not import: todo-md limit exits 4, said ($out)"
# a real preset, against the modules' own table (overhead-roi S8: every recipe reader takes its value, landing-road its
# bands): lean writes each key on host-a under one why and the preset's name, every reader reads it back, and a second
# run keeps every key; then each key is unset again for the cases below
out=$("$L" limit preset overhead lean --on host-a --why "D4-B: the lean preset" 2>&1); rc=$?
check "$rc" 0 "a real lean preset passes every reader's trial and writes: $out"
check "$(AUTOFINISH_HOST=host-a "$W/bin/autofinish-run" landing-road --band lt1000 2>/dev/null) $("$W/bin/build-review" limit landing-audit) $("$W/bin/build-review" limit build-review-rounds)" \
  "yard 20 docs=0,lt100=1,lt300=1,lt1000=1,ge1000=1" "  the yard's road, the audit share and one round a band read back by their own readers"
check "$(python3 -c 'import json, sys; rows = [json.loads(l) for l in open(sys.argv[1])]
p = [r for r in rows if r.get("preset") == "overhead/lean"]
print(len({r["key"] for r in p}), all(r["why"] == "D4-B: the lean preset" for r in p))' "$HOME/.local/state/regatta/limits.jsonl")" \
  "$(printf '%s\n' "$out" | grep -c '^set ') True" "  a row for each key it set (the rest already read the recipe: kept), each with the preset's name and the one why"
out=$("$L" limit preset overhead lean --on host-a --why again 2>&1); rc=$?
check "$rc" 0 "  a second run: done"
check "$(printf '%s\n' "$out" | grep -c '^keep ')" "7" "  every key kept, nothing written twice"
"$L" limit unset --why t landing-road host-a > /dev/null 2>&1
for k in build-review-rounds build-review-narrow build-review-bar build-review-cap-action review-tiers landing-audit; do
  "$L" limit unset --why t "$k" '*' --on host-a > /dev/null 2>&1
done
check "$(AUTOFINISH_HOST=host-a "$W/bin/autofinish-run" landing-road 2>/dev/null) $("$W/bin/build-review" limit landing-audit)" "finish 0" "  unset again: today's road, no audit"
# builder-oversight and its old key
out=$("$L" limit set --why t builder-oversight '*:codex=100' --on host-a 2>&1); rc=$?
check "$rc" 0 "builder-oversight passes its trial read: $out"
check "$("$W/bin/build-review" limit builder-oversight)" "codex=100" "  and reads back the family it names (the rest keep their defaults)"
out=$("$L" limit set --why t builder-oversight '*:gpt=all' --on host-a 2>&1); rc=$?
check "$rc" 2 "  a family it does not know is refused: $out"
"$L" limit unset --why t builder-oversight '*' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit trust-vendor-review)" off "trust-vendor-review: off by default, an alias builder-oversight replaces"
# landing-reviewer (review-vendors): claude by default, a vendor's name read back, anything else refused
check "$("$W/bin/build-review" limit landing-reviewer)" claude "landing-reviewer: claude by default (today's landing review)"
out=$("$L" limit set --why t landing-reviewer '*:codex' --on host-a 2>&1); rc=$?
check "$rc" 0 "landing-reviewer passes its trial read: $out"
check "$("$W/bin/build-review" limit landing-reviewer)" codex "  and reads back the vendor it names"
out=$("$L" limit set --why t landing-reviewer '*:gpt' --on host-a 2>&1); rc=$?
check "$rc" 2 "  a reviewer it does not know is refused: $out"
"$L" limit unset --why t landing-reviewer '*' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit landing-reviewer)" claude "  unset again: claude"
check "$("$W/bin/build-review" limit reader-rule)" "looks=30,items=20,a=10,s=15,commits=20,pool=60,margin=15,noise=2,minutes=1.5,credit=0.2" \
  "reader-rule: compare --readers' defaults (review-quality S4)"
"$L" limit set --why t reader-rule looks=60,a=8 --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit reader-rule)" "looks=60,a=8" "  a live value reads back as itself"
"$L" limit set --why t reader-rule looks=5 --on host-a > /dev/null 2>&1; rc=$?
check "$rc" 2 "  and one under the least sample is refused"
"$L" limit unset --why t reader-rule --on host-a > /dev/null 2>&1
# landing-review-edges: a project's own vendor line beside a `*:claude` one, read for each project
"$L" limit set --why t landing-reviewer '*:claude' 'shop:codex' --on host-a > /dev/null 2>&1
check "$("$L" limit get landing-reviewer --project shop --on host-a 2>/dev/null | awk '{print $3}')" codex \
  "  get --project reads the project's own vendor line over *:claude"
check "$("$L" limit get landing-reviewer --project other --on host-a 2>/dev/null | awk '{print $3}')" claude \
  "  and another project's is the *: line"
# review.md's fallback for a build-review that will not import: the plain read names every line, that tool unasked
mkdir -p "$T/broken/modules"; cp -R "$M" "$W" "$T/broken/modules/"
printf 'raise ImportError("planted")\n' > "$T/broken/modules/wharf-runs/bin/build-review"
printf '%s\n' "$T/broken" > "$(cfg_own home)"   # the reader is found through the home, not beside the verb
"$T/broken/modules/regatta/bin/regatta" limit get landing-reviewer --project shop --on host-a > /dev/null 2>&1
check "$?" 3 "  with build-review broken, get --project asks it and could not tell"
check "$("$T/broken/modules/regatta/bin/regatta" limit get landing-reviewer --on host-a 2>/dev/null | grep -c 'host-a  *\*:claude shop:codex ')" 1 \
  "  and the plain get still prints every project's line (/finish's crash fallback reads it)"
printf '%s\n' "$ROOT" > "$(cfg_own home)"
"$L" limit unset --why t landing-reviewer '*' 'shop' --on host-a > /dev/null 2>&1
check "$("$W/bin/build-review" limit landing-reviewer)" claude "  unset: claude"
CX="$W/bin/harness_adapters/codex.py"
# a caller's import: the core on the path first (bin/harness, vendorlib), as the adapter never derives one itself
CXI='import sys; sys.path.append("../../lib"); import core_path; core_path.add(); import codex'
cx() { (cd "$W/bin/harness_adapters" && python3 -c "$CXI; $1" 2>/dev/null); }
check "$(python3 "$CX" effort-max)" xhigh "codex's effort ceiling: xhigh by default (the owner, 2026-11-09)"
check "$(cx 'print(codex.effort_capped("ultra"), codex.effort_capped("high"), codex.effort_capped("turbo"))')" \
  "xhigh high xhigh" "  an ask above it runs at it, one below as asked, an unknown level at the ceiling"
check "$(cx 'print(codex.effort_capped("none"), codex.effort_capped("minimal"))')" "none minimal" \
  "  codex's own lowest levels pass as asked, never raised to the ceiling"
"$L" limit set --why t codex-effort-max host-a:max > /dev/null 2>&1
check "$(python3 "$CX" effort-max)" max "  raised live to max"
check "$(cx 'print(codex.effort_capped("ultra"))')" max "  then ultra runs at max"
check "$("$L" limit set --why t codex-effort-max host-a:huge 2>&1 | grep -c 'its reader reads xhigh, not huge')" 1 \
  "  a value that is no level is refused by its trial read"
check "$(python3 "$CX" effort-max)" max "  and the refused value leaves max in place"
"$L" limit set --why t codex-effort-max host-a:high > /dev/null 2>&1
CXB="$(cfg_own wharf-runs)" && mkdir -p "$CXB" && printf '\377\376' > "$CXB/codex-effort-max"
check "$(cx 'print(codex.effort_capped("ultra"))')" high "  a base file that does not read leaves the live layer's high in force"
printf '# the owner, a note line first\nmax\n' > "$CXB/codex-effort-max"
check "$(cx 'print(codex.effort_capped("ultra"))')" high "  the live layer's line comes first over a base file's"
"$L" limit unset --why t codex-effort-max host-a > /dev/null 2>&1
check "$(cx 'print(codex.effort_capped("ultra"))')" max "  a base file whose first line is a note reads its value"
printf 'laptop:max\n' > "$CXB/codex-effort-max"
check "$(cx 'print(codex.effort_max())')" xhigh "  a worded line is no fleet value: the default"
rm -f "$CXB/codex-effort-max"
"$L" limit set --why t codex-effort-max host-a:high > /dev/null 2>&1
check "$(cx 'print(codex.argv_effort(["codex", "-c", "model_reasoning_effort=\"high\"", "-"]), codex.argv_effort(["codex", "-"]))')" \
  "high None" "  a record reads the effort sent back from the argv, never a second read of the ceiling"
mkdir -p "$T/cxw/a/b" && cat > "$T/cxw/load.py" <<'PY'
import sys, types
w = sys.argv[1]
sys.path.append(w + "/lib"); import core_path; core_path.add()
sys.path.insert(0, w + "/bin/harness_adapters")
before = list(sys.path)
mod = types.ModuleType("codex"); mod.__file__ = "codex.py"   # the load bin/harness does: a bare __file__
exec(compile(open(w + "/bin/harness_adapters/codex.py").read(), "codex.py", "exec"), mod.__dict__)
print(mod.effort_capped("ultra"), sys.path == before)
PY
check "$(cd "$T/cxw/a/b" && python3 "$T/cxw/load.py" "$W" 2>/dev/null)" "high True" "  loaded as bin/harness loads it, the live value reads and sys.path is left as it was"
"$L" limit unset --why t codex-effort-max host-a > /dev/null 2>&1
check "$(python3 "$CX" effort-max)" xhigh "  unset: xhigh again"
"$L" limit set --why t builder-odds 'host-a:0:0:0:1:1' > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "0:0:0:1:1" "five positional weights override a named base line"
"$L" limit set --why t builder-odds '0:0:0:1:1' --on host-a > /dev/null 2>&1
check "$?" 0 "  the same positional value is a bare value with --on"
"$L" limit set --why t builder-odds '1:2:0:1:1:2' --on host-a > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "1:2:0:1:1:2" "  six positional weights (Carbon included) read the same"
"$L" limit set --why t builder-odds '1:2:0:1:1:2:0:1' --on host-a > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "1:2:0:1:1:2:0:1" "  eight positional weights (Neon, Hydrogen) read the same (google-models S3)"
"$L" limit set --why t builder-odds '1:2:0:1:1:2:0:1:1' --on host-a > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "1:2:0:1:1:2:0:1:1" "  nine positional weights (Hydrogen xhigh) read the same (hydrogen-xhigh)"
"$L" limit set --why t builder-odds '1:2:0:1:1:2:0:1:1:1' --on host-a > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "1:2:0:1:1:2:0:1:1:1" "  ten positional weights (Opus xhigh) read the same (opus-xhigh)"
"$L" limit set --why t builder-odds '1:2:0:1:1:2:0:1:1:1:1' --on host-a > /dev/null 2>&1
check "$?|$("$W/bin/buildercoin.py" odds 2>/dev/null)" "0|1:2:0:1:1:2:0:1:1:1:1" "  eleven positional weights include Neon xhigh"
"$L" limit set --why t builder-odds-sr-worker 'host-a:neon-xhigh=1,neon-high=2,opus-high=3,gpt-big=1,gpt-mid=1,carbon-high=1,opus-xhigh=1' > /dev/null 2>&1
check "$?|$("$W/bin/buildercoin.py" odds --size gpt-big 2>/dev/null)" "0|opus-high=3,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=2,opus-xhigh=1,neon-xhigh=1" "  named Neon xhigh reads in coin order (2026-12-05)"
"$L" limit set --why t builder-odds-sr-worker 'host-a:opus-xhigh=1,opus-high=3,gpt-big=1,gpt-mid=1,hydrogen-high=2,hydrogen-xhigh=1,carbon-high=1' > /dev/null 2>&1
check "$?|$("$W/bin/buildercoin.py" odds --size gpt-big 2>/dev/null)" "0|opus-high=3,gpt-big=1,gpt-mid=1,carbon-high=1,hydrogen-high=2,hydrogen-xhigh=1,opus-xhigh=1" "  a named value takes opus-xhigh (the owner's 2026-11-24 sr-worker odds, as written), in the arms' order"
"$L" limit set --why t builder-odds-sr-worker 'host-a:opus-high=4,gpt-big=2,carbon-high=1,hydrogen-high=1,hydrogen-xhigh=1' > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds --size gpt-big 2>/dev/null)" "opus-high=4,gpt-big=2,carbon-high=1,hydrogen-high=1,hydrogen-xhigh=1" "  a named value takes hydrogen-xhigh (the owner's 2026-11-23 sr-worker write)"
"$L" limit unset --why t builder-odds-sr-worker host-a > /dev/null 2>&1
"$L" limit set --why t builder-odds 'host-a:opus-high=1,sonnet-high=2,argon-high=0,carbon-high=2,hydrogen-high=1' > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "opus-high=1,sonnet-high=2,argon-high=0,carbon-high=2,hydrogen-high=1" "  a named value takes the new arms' names (D1-B's write shape)"
"$L" limit set --why t builder-odds 'host-a:opus-high=1,krypton-high=1' > /dev/null 2>&1
check "$?" 2 "  an arm the coin lacks is refused"
"$L" limit set --why t builder-odds '1:2:0:1:1:2' --on host-a > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds --size gpt-mid 2>/dev/null)" "opus-high=1,sonnet-high=2,argon-high=0,gpt-big=1,gpt-mid=2,carbon-high=0,neon-high=1,hydrogen-high=1,hydrogen-xhigh=1,opus-xhigh=0,neon-xhigh=0" \
  "a worker brief's weights: no value reads SIZE_ODDS (the owner, 2026-11-16, 2026-11-17 and 2026-11-23)"
check "$("$W/bin/buildercoin.py" odds --size gpt-big 2>/dev/null)" "opus-high=3,sonnet-high=0,argon-high=0,gpt-big=1,gpt-mid=1,carbon-high=1,neon-high=2,hydrogen-high=0,hydrogen-xhigh=0,opus-xhigh=1,neon-xhigh=1" "  and an sr-worker brief's"
check "$("$W/bin/buildercoin.py" odds --size principal-worker 2>/dev/null)" "opus-high=0,sonnet-high=0,argon-high=0,gpt-big=0,gpt-mid=0,carbon-high=0,neon-high=0,hydrogen-high=0,hydrogen-xhigh=0,opus-xhigh=1,neon-xhigh=1" "  and a principal-worker brief's (1:1 opus-xhigh and neon-xhigh)"
for k in builder-odds-worker:gpt-mid builder-odds-sr-worker:gpt-big builder-odds-principal-worker:principal-worker; do
  check "$(awk -v k="wharf-runs/${k%%:*}" '$1==k {print $3}' "$W/limits")" "$("$W/bin/buildercoin.py" odds --size "${k#*:}" 2>/dev/null)" "  the limits file's ${k%%:*} default is SIZE_ODDS"
done
check "$(awk '$1=="wharf-runs/builder-odds-fix" {print $3}' "$W/limits"):$("$W/bin/buildercoin.py" odds --fix 2>/dev/null)" "none:none" \
  "builder-odds-fix: the limits file's default, none, is what its reader reads with no value (a fix draws as a build)"
"$L" limit set --why t builder-odds-fix 'host-a:gpt-big=1,neon-high=1' > /dev/null 2>&1
check "$?:$("$W/bin/buildercoin.py" odds --fix 2>/dev/null)" "0:gpt-big=1,neon-high=1" "  set through its trial read, and read back"
"$L" limit set --why t builder-odds-fix 'host-a:haiku=1' > /dev/null 2>&1
check "$?" "2" "  an arm the coin lacks: refused by its trial read"
"$L" limit unset --why t builder-odds-fix host-a > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds --fix 2>/dev/null)" "none" "  unset: none again"
"$L" limit set --why t builder-odds-principal-worker 'host-a:neon-high=1,opus-xhigh=1' > /dev/null 2>&1
check "$?" 2 "  a principal-worker value weighing an arm its draw never rolls is refused (principal-draw's landing review)"
check "$("$W/bin/buildercoin.py" odds --size principal-worker 2>/dev/null)" "opus-high=0,sonnet-high=0,argon-high=0,gpt-big=0,gpt-mid=0,carbon-high=0,neon-high=0,hydrogen-high=0,hydrogen-xhigh=0,opus-xhigh=1,neon-xhigh=1" "  and the default still reads"
"$L" limit set --why t builder-odds-worker 'host-a:sonnet-high=3,gpt-mid=1' > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds --size gpt-mid 2>/dev/null)" "sonnet-high=3,gpt-mid=1" "  set live, no build: the worker weights read the layer"
"$L" limit set --why t builder-odds-sr-worker '4:0:1:1:0:2' --on host-a > /dev/null 2>&1
check "$("$W/bin/buildercoin.py" odds --size gpt-big 2>/dev/null)" "4:0:1:1:0:2" "  the sr-worker weights take positional values too"
check "$("$W/bin/buildercoin.py" odds 2>/dev/null)" "1:2:0:1:1:2" "  and leave builder-odds as it was"
check "$("$L" limit set --why t week-max 'acct-x:95' 2>&1 | head -1)" "regatta limit: lighthouse/week-max is a login's: name the hosts it is set on (--on H[,H…] or --all)" \
  "a login's limit names its hosts"
"$L" limit set --why t week-max 'acct-x:95' '*:88' --on host-a > /dev/null 2>&1
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-x 2>/dev/null)" "95 (lighthouse/week-max acct-x:)" "account's week ceiling: the login's own line"
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-other 2>/dev/null)" "88 (lighthouse/week-max *:)" "  else the * line"

echo "limit: a finish-only week ceiling"
"$L" limit set --why t week-max-finish 'acct-x:97' '*:96' --on host-a > "$T/finish-limit.out" 2>&1
check "$?" 0 "the finish ceiling is a live login limit"
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-x --for finish 2>/dev/null)" "97 (lighthouse/week-max-finish acct-x:)" "its trial reader sees the own line"
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-other --for finish 2>/dev/null)" "96 (lighthouse/week-max-finish *:)" "its trial reader sees the wildcard"
check "$("$L" limit get week-max-finish --on host-a | grep -c 'acct-x:97')" 1 "get reports the live finish line"
check "$(grep -c 'serves only a login whose registry' "$T/finish-limit.out")" 0 "the writer does not claim the normal wildcard rule for a finish"
out=$("$L" limit set --why t week-max-finish 'acct-x:101' --on host-a 2>&1)
check "$?" 2 "a finish ceiling above 100 is refused by its reader"
"$L" limit unset --why t week-max-finish acct-x --on host-a > /dev/null 2>&1
check "$(cat "$C/live/lighthouse/week-max-finish")" '*:96' "unset keeps other finish lines"

echo "limit: an overdraw week ceiling"
"$L" limit set --why t overdraw-max 'acct-x:60' '*:80' --on host-a > "$T/od-limit.out" 2>&1
check "$?" 0 "the overdraw ceiling is a live login limit"
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-x --for overdraw 2>/dev/null)" "60 (lighthouse/overdraw-max acct-x:)" "its trial reader sees the own line"
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-other --for overdraw 2>/dev/null)" "80 (lighthouse/overdraw-max *:)" "its trial reader sees the wildcard"
check "$("$L" limit get overdraw-max --on host-a | grep -c 'acct-x:60')" 1 "get reports the live overdraw line"
check "$(grep -c -E 'serves only a login whose registry|stands over its registry row' "$T/od-limit.out")" 0 "the writer does not claim week-max's registry rules for overdraw-max"
out=$("$L" limit set --why t overdraw-max 'acct-x:101' --on host-a 2>&1)
check "$?" 2 "an overdraw ceiling above 100 is refused by its reader"
out=$("$L" limit set --why t overdraw-max 'acct-x:0' --on host-a 2>&1)
check "$?" 2 "an overdraw ceiling of 0 is refused by its reader"
"$L" limit unset --why t overdraw-max acct-x --on host-a > /dev/null 2>&1
check "$(cat "$C/live/lighthouse/overdraw-max")" '*:80' "unset keeps other overdraw lines"

python3 - "$M/hooks" > "$T/receipt.out" <<'PY'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import common
code = 'import common, os; print(common.consume_finish_pick(), common.consume_finish_pick(), "REGATTA_FINISH_PICK_FD" in os.environ)'
with common.finish_pick_env() as (env, fds):
    subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); " + code, sys.argv[1]],
                   env=env, pass_fds=fds, check=True)
with common.finish_pick_env(target="dispatch") as (env, fds):
    subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); " + code, sys.argv[1]],
                   env=env, pass_fds=fds, check=True)
PY
check "$(cat "$T/receipt.out")" 'True False False
False False False' "a receipt is consumed once, removed from the environment, and valid only on its own road"

echo "limit: a value the reader refuses"
before=$(cd "$C/live" && find . -type f -exec cat {} + | sort | tr '\n' ' ')
for bad in "run-cap host-a:00" "run-cap host-a:abc" "run-cap host-a:1000" "claim-floor host-a:0" "claim-floor host-a:x" \
           "headroom host-a:avail=x" "headroom host-a:free=10" "load-max host-a:fast" "claim-floor host-a:High!" \
           "builder-odds host-a:2:1" "builder-odds host-a:3/5" "builder-odds host-a:opus-high=x" "builder-odds host-a:haiku=1" \
           "builder-odds host-a:opus-high=1,opus-high=2" \
           "builder-odds-worker host-a:haiku=1" "builder-odds-sr-worker host-a:2:1" \
           "diverge-mode host-a:maybe" "diverge-floor host-a:x" "diverge-ratio host-a:-1" \
           "diverge-early-mode host-a:maybe" "diverge-early-gated host-a:shadow" "diverge-r1-floor host-a:x" "diverge-r2-delta host-a:-1" \
           "early-redesign-max host-a:3" "early-redesign-bloat-ratio host-a:-1" "early-redesign-bloat-lines host-a:x" \
           "diverge-early-ab-share host-a:1.5" "diverge-early-ab-share host-a:half" \
           "third-reader host-a:-1" "third-reader host-a:1001" "third-reader host-a:many" \
           "bug-file-max host-a:0" "bug-file-max host-a:03" "bug-file-max host-a:3.0" \
           "bug-file-max host-a:1000" "bug-file-max host-a:many"; do
  out=$("$L" limit set --why t $bad 2>&1); rc=$?
  check "$rc" 2 "refused: $bad"
  case "$out" in *"refused"*"nothing written"*) ;; *) echo "  FAIL   says so: $out"; fails=$((fails+1));; esac
done
for bad in "build-review-narrow *:maybe" "build-review-bar *:strict" "build-review-cap-action *:land" \
           "build-review-rounds *:0" "build-review-rounds *:21" "build-review-rounds *:docs=2,ge1000=2" \
           "review-tiers *:one=10,xhigh=5" "builder-oversight *:codex=-1"; do
  out=$("$L" limit set --why t "${bad%% *}" "${bad#* }" --on host-a 2>&1); rc=$?
  check "$rc" 2 "refused: $bad"
  case "$out" in *"refused"*"nothing written"*) ;; *) echo "  FAIL   says so: $out"; fails=$((fails+1));; esac
done
out=$("$L" limit set --why t week-max 'acct-x:150' --on host-a 2>&1); rc=$?
check "$rc" 2 "refused: week-max acct-x:150"
check "$(cd "$C/live" && find . -type f -exec cat {} + | sort | tr '\n' ' ')" "$before" "  no layer changed by any refusal"
out=$("$L" limit set --why t run-cap host-a:4 host-a:zero 2>&1); rc=$?
check "$rc:$(cap)" "2:5" "one bad value refuses the whole set: the good one is not written either"
check "$("$L" limit set --why t run-cap nohost:4 2>&1)" "regatta limit: no road to nohost: not this host, nor a peer regatta/fleet-ssh (else wharf-runs/ssh) names" \
  "a host with no road is refused, named"
check "$("$L" limit set --why t run-cap 4 2>&1)" "regatta limit: wharf-runs/run-cap takes HOST:VALUE (or VALUE --all)" "a bare value needs --all"

echo "limit: a peer, and one that cannot be reached"
printf 'peer-b:3\n' > "$T/peer-b/wharf-runs/run-cap"
out=$("$L" limit set --why t run-cap peer-b:6 2>&1); rc=$?
check "$rc" 0 "set run-cap peer-b:6 over ssh"
check "$(cat "$T/peer-b/live/wharf-runs/run-cap")" "peer-b:6" "  written in peer-b's own layer"
check "$(cat "$C/live/wharf-runs/run-cap")" "host-a:5" "  and this host's layer untouched"
check "$(REGATTA_CONFIG="$T/peer-b" DISPATCH_HOST=peer-b "$W/bin/dispatch" --cap 2>/dev/null)" 6 "  peer-b's dispatch --cap reads 6"
out=$("$L" limit set --why t run-cap 4 --all 2>&1); rc=$?
check "$rc" 3 "set --all with peer-c unreachable: exit 3"
case "$out" in *"could not reach peer-c (alias-c)"*"unchanged"*) echo "  ok     names peer-c and says it is unchanged";;
  *) echo "  FAIL   names peer-c: $out"; fails=$((fails+1));; esac
check "$(cap):$(cat "$T/peer-b/live/wharf-runs/run-cap")" "4:peer-b:4" "  the hosts it reached have each their own line"
out=$("$L" limit get run-cap --all 2>&1); rc=$?
check "$rc" 3 "get --all with peer-c unreachable: exit 3"
check "$(printf '%s\n' "$out" | awk '$2=="peer-b"{print $3, $4} $2=="peer-c"{print $3, $4, $5, $6, $7}' | tr '\n' ';')" \
  "4 live;;? could not reach peer-c:;" "  each host's value and source; the unreachable one named"
check "$("$L" limit get claim-floor --on peer-b | awk '{print $3, $4, $5}')" "low default; not" "a peer with no line and no file: the default"
printf '*:normal\n' > "$T/peer-b/wharf-runs/claim-floor"
check "$("$L" limit get claim-floor --on peer-b | awk '{print $3, $4, $5}')" "normal config (*:);" "  a * line serves it, said"

echo "limit: unset"
"$L" limit unset --why t run-cap host-a > /dev/null 2>&1
check "$(cap):$([ -e "$C/live/wharf-runs/run-cap" ] && echo there || echo gone)" "3:gone" "unset run-cap host-a: back to the config's 3"
"$L" limit unset --why t week-max acct-x --on host-a > /dev/null 2>&1
check "$(cat "$C/live/lighthouse/week-max")" "*:88" "unset of a login keeps the other logins' lines"
"$L" limit unset --why t load-max host-a > /dev/null 2>&1
check "$("$W/bin/berth" --load-key wharf-runs/load-max)" "1.5 log" "unset load-max: the config's 1.5 log again"

echo "limit: the review's cases (round 1)"
mkdir -p "$C/live/regatta" "$C/regatta"; printf 'repo-x\n' > "$C/regatta/orca-deny"; printf 'nothing\n' > "$C/live/regatta/orca-deny"
check "$(lines regatta/orca-deny)" "repo-x" "a file under live/ for a key no module's limits declares is read by nobody"
rm_own "$C/live/regatta"
printf 'host-a:\xff\n' > "$C/wharf-runs/headroom"
check "$(python3 -I -c "
import sys; sys.path.insert(0, '$M/hooks'); import common
print(common.config_read('wharf-runs/headroom'))")" "(['host-a:avail=20,rate=30'], 'not UTF-8')" "an unreadable config under a live line: the lines, and the config's trouble still said"
check "$(HEADROOM_HOST=host-a "$W/bin/headroom" limits > /dev/null 2>&1; echo $?)" 2 "  so headroom still reads no limits there, as before the layer"
printf 'host-a:avail=10,rate=40\n' > "$C/wharf-runs/headroom"
for bad in "headroom host-a:avail=nan" "headroom host-a:rate=inf" "headroom host-a:avail=-5" "load-max host-a:nan" "headroom host-a:,"; do
  "$L" limit set --why t $bad > /dev/null 2>&1; check "$?" 2 "refused: $bad (a rule nan, inf or negative would be off unsaid)"
done
out=$(DISPATCH_MAX_RUNS=7 "$L" limit set --why t run-cap host-a:6 2>&1); rc=$?
check "$rc" 3 "set under DISPATCH_MAX_RUNS: written, but exit 3"
case "$out" in *"its reader reads 7, not 6"*) echo "  ok     naming what the reader reads";; *) echo "  FAIL   names the override: $out"; fails=$((fails+1));; esac
"$L" limit unset --why t run-cap host-a > /dev/null 2>&1
check "$("$L" limit unset --why t run-cap host-a 2>&1 >/dev/null | grep -m1 'to unset')" "regatta limit: wharf-runs/run-cap on host-a has no live line for host-a to unset" "an unset with nothing there says so"
printf 'host-a:00\n' > "$C/wharf-runs/run-cap"
check "$("$L" limit get run-cap --on host-a | awk '{print $3, $4, $5, $6, $7, $8}')" "3 config; its reader reads 3" "get on this host: what its reader reads, not a line it ignores"
printf 'host-a:3\n' > "$C/wharf-runs/run-cap"
printf 'host-a:force' > "$C/live/wharf-runs/claim-floor"
check "$(floor)" force "claim-floor reads a live line with no newline at its end, alone"
printf 'host-a:high\n' > "$C/live/wharf-runs/claim-floor"
mkdir -p "$C/lighthouse"; printf 'host-a\npeer-b\nhost-z\n' > "$C/lighthouse/hosts"
check "$("$L" limit get load-margin --all 2>&1 >/dev/null | head -1)" "regatta limit: --all is host-a, peer-b, peer-c; no road to host-z (regatta/fleet-ssh names none)" \
  "--all names the hosts it reaches, and each known host with no road"
rm_own "$C/lighthouse/hosts"
cat > "$T/ceil.py" <<'EOF'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("acct_lim", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("acct_lim", l)); l.exec_module(m)
rows = [{"label": "acct-x", "rules": {"week_max": 50}}, {"label": "acct-y", "rules": {"week_max": 50}}, {"label": "acct-z", "rules": {}}]
print(" ".join("%s=%s" % (a["label"], m.ceiling(a, None, 0)[0]) for a in rows))
EOF
"$L" limit set --why t week-max acct-x:60 '*:95' --on host-a > /dev/null 2>&1
check "$(python3 "$T/ceil.py" "$ROOT/modules/lighthouse/bin/account" 2>&1)" "acct-x=60 acct-y=50 acct-z=95" \
  "the week ceiling: a login's own live line stands; * only over a row that sets none"

echo "limit: the review's cases (round 2)"
check "$(REGATTA_UNATTENDED=dispatch "$L" limit set --why t run-cap host-a:4 2>&1; echo "rc=$?")" \
  "regatta limit: set writes a host's live limits — refused under REGATTA_UNATTENDED=dispatch; the owner's session runs it
rc=2" "an unattended caller may not set"
check "$(CLAUDE_UNATTENDED=1 "$L" limit unset --why t claim-floor host-a > /dev/null 2>&1; echo $?):$(cat "$C/live/wharf-runs/claim-floor")" "2:host-a:high" \
  "  nor unset (the old marker too), and nothing is written"
check "$(REGATTA_UNATTENDED=dispatch "$L" limit get claim-floor --on host-a | awk '{print $3}')" high "  get still reads"
printf '1.5\nlog\n' > "$C/wharf-runs/load-max"
check "$("$L" limit set --why t load-max host-a:2 2>&1 >/dev/null | grep -m1 'stands over')" "regatta limit: wharf-runs/load-max on host-a: 2 stands over the config's 1.5 log, whole" \
  "a set says what config value it stands over, whole (log is not kept)"
"$L" limit unset --why t load-max host-a > /dev/null 2>&1
check "$("$L" limit set --why t week-max '*:90' --on host-a 2>&1 >/dev/null | grep -c 'serves only a login whose registry row sets no week ceiling')" 1 \
  "a * week line says whom it serves"
printf 'host-a:6\n' > "$C/wharf-runs/run-cap"
check "$("$L" limit set --why t run-cap 6 --all 2>&1 >/dev/null | grep -c 'no road to')" 0 "--all: no roadless note while every host the key names has a road"
printf 'host-a:6\nhost-q:4\n' > "$C/wharf-runs/run-cap"
check "$("$L" limit get run-cap --all 2>&1 >/dev/null | head -1)" "regatta limit: --all is host-a, peer-b, peer-c" "  get names no road (it reads; the key's hosts are a set's)"
check "$("$L" limit set --why t run-cap 6 --all 2>&1 >/dev/null | head -1)" "regatta limit: --all is host-a, peer-b, peer-c; no road to host-q (regatta/fleet-ssh names none)" \
  "  a set names a host the key's config names that has no road"
printf 'host-a:3\n' > "$C/wharf-runs/run-cap"; "$L" limit unset --why t run-cap --all > /dev/null 2>&1
mkdir -p "$C/live/regatta"; printf 'nothing\n' > "$C/live/regatta/orca-deny"
check "$("$L" check 2>/dev/null | grep -c 'live/regatta/orca-deny: read by nobody')" 1 "regatta check: an undeclared live file is read by nobody, said"
rm_own "$C/live/regatta"

echo "limit: the review's cases (round 3)"
check "$(mrg '["host-a:5"]' '["host-a:3 host-b:6","*:2"]')" "host-a:5 host-b:6 *:2" "a config line holding two hosts keeps the other one's value"
check "$(mrg '["host-a:avail=5"]' '["host-a: avail=15,rate=30","*:avail=12"]')" "host-a:avail=5 *:avail=12" "  a spaced entry goes whole, value and all (round 4)"
check "$(mrg '["host-a:avail=5"]' '["host-a:avail=15, rate=30"]')" "host-a:avail=5" "  and one spaced after a comma"
check "$(mrg '["host-a:5"]' '["host-a: 3 host-b: 6"]')" "host-a:5 host-b: 6" "  the next word's entry stays"
check "$(mrg '["host-a:5"]' '["host-a:3 # was 4"]')" "host-a:5" "  a note alone is no line"
check "$(mrg '["host-a:7"]' '["host-a:","5","host-c:","4"]')" "host-a:7 host-c: 4" "  an entry split one word per line goes whole (round 5)"
check "$(mrg '["2"]' '["host-a:3","1.5"]')" "2 host-a:3" "  a plain layer still judges each line alone"
printf 'host-a:avail=15, rate=30\n*:avail=12\n' > "$C/wharf-runs/headroom"; mkdir -p "$C/live/wharf-runs"; printf 'host-a:avail=20\n' > "$C/live/wharf-runs/headroom"
check "$(HEADROOM_HOST=host-a "$W/bin/headroom" limits 2>/dev/null; HEADROOM_HOST=host-b "$W/bin/headroom" limits 2>/dev/null)" "avail=20
avail=12" "  so headroom reads the layer here and the * line elsewhere"
rm_own "$C/live/wharf-runs/headroom"
printf 'host-a:3 host-b:6\n' > "$C/wharf-runs/run-cap"
check "$(LIMIT_HOST=host-b "$L" limit set --why t run-cap host-b:7 2>&1 >/dev/null | grep -m1 'stands over')" "regatta limit: wharf-runs/run-cap on host-b: host-b:7 stands over the config's host-b:6, whole" \
  "  a set names the entry it stands over on a line of two"
check "$(LIMIT_HOST=host-b "$L" limit get run-cap --on host-b | awk '{print $3, $4}')" "7 live" "  and get reads it"
LIMIT_HOST=host-b "$L" limit unset --why t run-cap host-b > /dev/null 2>&1
check "$(LIMIT_HOST=host-b "$L" limit get run-cap --on host-b | awk '{print $3, $4}')" "6 config" "  back to the config's entry on that line"
check "$("$L" check 2>/dev/null | grep -c 'live/.lock')" 0 "regatta check never lists the lock file"
printf 'host-a:5\n' > "$C/wharf-runs/run-cap"
check "$("$L" limit set --why t run-cap host-a:5 2>&1 >/dev/null | grep -c 'stands over')" 0 "a set of the config's own value says nothing over it (round 5)"
"$L" limit unset --why t run-cap host-a > /dev/null 2>&1; printf 'host-a:3\n' > "$C/wharf-runs/run-cap"
printf 'host-a:3 host-b:6\n' > "$C/wharf-runs/run-cap"; mkdir -p "$C/live/wharf-runs"; printf 'host-a:5\n' > "$C/live/wharf-runs/run-cap"
check "$(cap host-b)" 6 "  so host-b's dispatch still reads 6"
rm_own "$C/live/wharf-runs/run-cap"; printf 'host-a:3\n' > "$C/wharf-runs/run-cap"
printf '*:avail=15,rate=30\n' > "$C/wharf-runs/headroom"; rm_own "$C/live/wharf-runs/headroom"
check "$("$L" limit set --why t headroom host-a:avail=20 2>&1 >/dev/null | grep -m1 'stands over')" "regatta limit: wharf-runs/headroom on host-a: host-a:avail=20 stands over the config's *:avail=15,rate=30, whole" \
  "a host on the * line is told what it stands over"
rm_own "$C/live/wharf-runs/headroom"

echo "limit: the review's cases (the laptop run's round 1)"
out=$("$L" limit set --why t run-cap host-a:03 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'only by its default')" "2:1" "a cap its reader meets with its default (03) is refused"
"$L" limit set --why t headroom host-a:rate=50,avail=20 > /dev/null 2>&1; rc=$?
check "$rc:$(cat "$C/live/wharf-runs/headroom" 2>/dev/null)" "0:host-a:rate=50,avail=20" "  a headroom value in another order is no default: set (round 2)"
rm_own "$C/live/wharf-runs/headroom"
printf 'host-a :avail=20\n' > "$C/wharf-runs/headroom"; mkdir -p "$C/live/wharf-runs"; printf 'host-a:avail=5\n' > "$C/live/wharf-runs/headroom"
check "$(HEADROOM_HOST=host-a "$W/bin/headroom" limits 2>/dev/null)" "avail=5" "headroom: the layer's line wins over a config line the merge could not take out"
rm_own "$C/live/wharf-runs/headroom"; rm -f "$C/wharf-runs/headroom"
mkdir -p "$C/live/lighthouse"; printf 'acct-y:\n80\n' > "$C/live/lighthouse/week-max"
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-y 2>/dev/null)" "80 (lighthouse/week-max acct-y:)" "account's week ceiling reads an entry split one word per line"
rm_own "$C/live/lighthouse/week-max"
printf 'acct-y:\n70\n#\nwas\n4\n' > "$C/lighthouse/week-max"; printf 'acct-y:80\n' > "$C/live/lighthouse/week-max"
check "$("$ROOT/modules/lighthouse/bin/account" week-max acct-y 2>/dev/null | awk '{print $1}')" "80" "a config entry split one word per line with a note: the note's words go with the dropped entry (the landing review)"
rm_own "$C/live/lighthouse/week-max"; rm -f "$C/lighthouse/week-max"
printf 'host-b:abc\n' > "$C/wharf-runs/claim-floor"
out=$(LIMIT_HOST=host-b "$L" limit get claim-floor --on host-b 2>/dev/null); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'refuses')" "3:1" "get shows a reader that refuses the config as refused (exit 3)"
printf 'host-a:normal\n*:low\n' > "$C/wharf-runs/claim-floor"
printf 'peer-b:3\n' > "$T/peer-b/wharf-runs/run-cap"; rm_own "$T/peer-b/live"
out=$("$L" limit set --why t run-cap peer-b:7 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'no regatta checkout there')" "0:1" "a peer with no regatta home: written, and said it was not read back"
printf '%s\n' "$ROOT" > "$T/peer-b/home"
out=$("$L" limit set --why t run-cap peer-b:8 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'written, but')" "0:0" "a peer's own reader reads the value back through its home file"
check "$("$L" limit get run-cap --on peer-b | awk '{print $3, $4}')" "8 live" "  and get shows it"
mkdir -p "$T/old/modules/wharf-runs/bin"; printf '#!/bin/sh\necho 3\n' > "$T/old/modules/wharf-runs/bin/dispatch"; chmod +x "$T/old/modules/wharf-runs/bin/dispatch"
printf '%s\n' "$T/old" > "$T/peer-b/home"
out=$("$L" limit set --why t run-cap peer-b:9 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'predates the live layer')" "3:1" "a peer whose checkout has no limits file predates the layer: written, said, exit 3 (round 2)"
out=$("$L" limit get run-cap --on peer-b 2>/dev/null); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'predates the live layer')" "0:1" "  get says it, and is no failure"
check "$("$L" limit get run-cap --on peer-b 2>/dev/null | awk '{print $3}')" "3" "  and its value column is the config's, which that host reads (the landing review)"
cp "$W/limits" "$T/old/modules/wharf-runs/limits"
out=$("$L" limit set --why t run-cap peer-b:9 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'its reader reads 3, not 9')" "3:1" "a peer whose reader reads another value: written, but its reader reads 3 (exit 3)"
check "$("$L" limit get run-cap --on peer-b | awk '{print $3}')" "3" "  and get shows what that reader reads"
printf '#!/bin/sh\nexit 1\n' > "$T/old/modules/wharf-runs/bin/dispatch"
out=$("$L" limit get run-cap --on peer-b 2>/dev/null); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'could not tell (exit 1)'):$(printf '%s\n' "$out" | grep -c 'refuses')" "3:1:0" "a reader that crashes (exit 1) could not tell; it is no refusal (the landing review)"
rm -f "$T/peer-b/home"
check "$("$L" limit get run-cap --on peer-b | grep -c 'not read back (no regatta checkout there)')" 1 "  get says a peer with no checkout was not read back"
rm -f "$T/peer-b/home"; rm_own "$T/peer-b/live" "$T/old"

echo "limit: this host reads through its home checkout, even from a stale worktree"
RC="$(REGATTA_CONFIG="$T/read-config" cfg_own)"
STALE="$T/read-checkouts/stale"
CURRENT="$T/read-checkouts/current checkout"
mkdir -p "$RC/live/wharf-runs" "$STALE/.claude-plugin" "$STALE/modules" "$CURRENT/modules/wharf-runs/bin"
cp -R "$M" "$STALE/modules/regatta"
printf '{}\n' > "$STALE/.claude-plugin/marketplace.json"
mkdir -p "$STALE/modules/wharf-runs/bin"
printf 'wharf-runs/builder-odds plain - bin/odds\n' > "$STALE/modules/wharf-runs/limits"
cp "$STALE/modules/wharf-runs/limits" "$CURRENT/modules/wharf-runs/limits"
cat > "$STALE/modules/wharf-runs/bin/odds" <<'EOF'
#!/bin/sh
[ "$#" -eq 0 ] || exit 2
value=$(head -1 "$REGATTA_CONFIG/live/wharf-runs/builder-odds")
[ "$value" = "$(cat accepted)" ] || exit 2
printf '%s\n' "$value"
EOF
chmod +x "$STALE/modules/wharf-runs/bin/odds"
cp "$STALE/modules/wharf-runs/bin/odds" "$CURRENT/modules/wharf-runs/bin/odds"
printf 'old-arm=1\n' > "$STALE/modules/wharf-runs/accepted"
printf 'new-arm=1\n' > "$CURRENT/modules/wharf-runs/accepted"
printf 'new-arm=1\n' > "$RC/live/wharf-runs/builder-odds"
# A second line must not become part of the checkout path; the first path also holds a space.
printf '%s\nignored second line\n' "$CURRENT" > "$RC/home"
rl() { REGATTA_CONFIG="$RC" "$STALE/modules/regatta/bin/regatta" limit "$@"; }
(cd "$STALE/modules/wharf-runs" && REGATTA_CONFIG="$RC" bin/odds) > "$T/stale.out" 2>&1
check "$?" 2 "the running checkout's reader really refuses the live value"
for args in 'get builder-odds --on host-a' 'get builder-odds' 'list --on host-a'; do
  rl $args > "$T/read.out" 2> "$T/read.err"; rc=$?
  check "$rc:$(awk '{print $3, $4}' "$T/read.out")" "0:new-arm=1 live" "$args: the home checkout accepts the live value"
  check "$(cat "$T/read.err"):$(grep -c 'refuses' "$T/read.out")" ":0" "  no fallback or false refusal"
done
# Declarations accept leading whitespace, both when loading the table and when checking the home reader.
printf 'new-arm=1\n' > "$STALE/modules/wharf-runs/accepted"
for indent in space tab; do
  for checkout in "$STALE" "$CURRENT"; do
    case "$indent" in
      space) printf '  wharf-runs/builder-odds plain - bin/odds\n' > "$checkout/modules/wharf-runs/limits" ;;
      tab) printf '\twharf-runs/builder-odds plain - bin/odds\n' > "$checkout/modules/wharf-runs/limits" ;;
    esac
  done
  for args in 'get builder-odds --on host-a' 'list --on host-a'; do
    rl $args > "$T/read.out" 2> "$T/read.err"; rc=$?
    check "$rc:$(awk '{print $3, $4}' "$T/read.out"):$(cat "$T/read.err")" "0:new-arm=1 live:" \
      "$args: a $indent-indented declaration reads the home value without NOKEY"
  done
  printf 'old-arm=1\n' > "$RC/live/wharf-runs/builder-odds"
  rl set builder-odds new-arm=1 --on host-a --why t > "$T/read.out" 2> "$T/read.err"; rc=$?
  check "$rc:$(cat "$T/read.err")" "0:" "set: a $indent-indented declaration passes post-write verification"
  check "$(cat "$RC/live/wharf-runs/builder-odds")" new-arm=1 "  the proposed value was written"
done
printf 'wharf-runs/builder-odds plain - bin/odds\n' > "$STALE/modules/wharf-runs/limits"
cp "$STALE/modules/wharf-runs/limits" "$CURRENT/modules/wharf-runs/limits"
printf 'old-arm=1\n' > "$STALE/modules/wharf-runs/accepted"
rl set builder-odds new-arm=1 --on host-a --why t > "$T/read.out" 2>&1; rc=$?
check "$rc:$(grep -c 'its reader refuses it' "$T/read.out")" "2:1" "set's trial still refuses a value the running checkout cannot read"
check "$(cat "$RC/live/wharf-runs/builder-odds")" "new-arm=1" "  the refused trial leaves the live file alone"

printf 'old-arm=1\n' > "$RC/live/wharf-runs/builder-odds"
rl get builder-odds --on host-a > "$T/read.out" 2> "$T/read.err"; rc=$?
check "$rc:$(grep -c 'refuses the config as merged (exit 2)' "$T/read.out"):$(cat "$T/read.err")" "3:1:" \
  "an existing home reader's refusal stays a refusal; no fallback to the accepting running reader"
# That same refusing reader is never called when its checkout predates the layer or this key.
mkdir -p "$RC/wharf-runs"
printf 'base-arm=1\n' > "$RC/wharf-runs/builder-odds"
for compatibility in layer key; do
  case "$compatibility" in
    layer) rm -f "$CURRENT/modules/wharf-runs/limits"; note='predates the live layer'; value='base-arm=1 config;' ;;
    key) printf 'wharf-runs/builder-odds-worker plain - bin/odds\n' > "$CURRENT/modules/wharf-runs/limits"
         note='predates this key'; value='old-arm=1 live;' ;;
  esac
  for args in 'get builder-odds --on host-a' 'list --on host-a'; do
    rl $args > "$T/read.out" 2> "$T/read.err"; rc=$?
    check "$rc:$(grep -c "$note" "$T/read.out"):$(grep -c 'refuses' "$T/read.out"):$(cat "$T/read.err")" \
      "0:1:0:" "$args: a home checkout that $note is said, never a false refusal"
    check "$(awk '{print $3, $4}' "$T/read.out")" "$value" "  the value and source match a peer's compatibility result"
  done
done
# The home checkout's own declaration names the probe: here home moved the key to bin/odds2, which accepts the
# live value, while the running checkout still declares bin/odds, which home's copy refuses it with.
printf '#!/bin/sh\nhead -1 "$REGATTA_CONFIG/live/wharf-runs/builder-odds"\n' > "$CURRENT/modules/wharf-runs/bin/odds2"
chmod +x "$CURRENT/modules/wharf-runs/bin/odds2"
printf 'wharf-runs/builder-odds plain - bin/odds2\n' > "$CURRENT/modules/wharf-runs/limits"
rl get builder-odds --on host-a > "$T/read.out" 2> "$T/read.err"; rc=$?
check "$rc:$(awk '{print $3, $4}' "$T/read.out"):$(grep -c 'refuses' "$T/read.out")" "0:old-arm=1 live:0" \
  "read-back probes as the home checkout declares the key, not as the running checkout does"
cp "$STALE/modules/wharf-runs/limits" "$CURRENT/modules/wharf-runs/limits"
for missing in absent empty module unreadable; do
  case "$missing" in
    absent) rm -f "$RC/home" ;;
    empty) : > "$RC/home" ;;
    module) printf '%s\n' "$T/read-checkouts/absent" > "$RC/home" ;;
    unreadable) printf '\377\376' > "$RC/home" ;;
  esac
  rl get builder-odds --on host-a > "$T/read.out" 2> "$T/read.err"; rc=$?
  check "$rc:$(awk '{print $3, $4}' "$T/read.out"):$(grep -c "using the running checkout's wharf-runs module" "$T/read.err")" \
    "0:old-arm=1 live:1" "home $missing: the running reader answers, with its fallback said"
done
# list resolves each module once, so a missing home produces one note even for several keys.
printf 'wharf-runs/another-odds plain - bin/odds\n' >> "$STALE/modules/wharf-runs/limits"
rm -f "$RC/home"
rl list --on host-a > "$T/read.out" 2> "$T/read.err"; rc=$?
check "$rc:$(grep -c "using the running checkout's wharf-runs module" "$T/read.err")" "0:1" \
  "list says the fallback once per module"
rm_own "$RC" "$T/read-checkouts"

echo "limit: history, --why and the undo guard (limit-history)"
H="$HOME/.local/state/regatta/limits.jsonl"; HB="$PEER_B_HOME/.local/state/regatta/limits.jsonl"
rm_own "$H"; rm_own "$C/live/wharf-runs/run-cap"; printf 'host-a:3\n' > "$C/wharf-runs/run-cap"
ago() { python3 -c 'import datetime as d, sys; print((d.datetime.now(d.timezone.utc) - d.timedelta(hours=float(sys.argv[1]))).isoformat(timespec="seconds"))' "$1"; }
out=$("$L" limit set run-cap host-a:4 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'takes --why TEXT'):$(cap)" "2:1:3" "a set without --why is refused, and nothing written"
check "$("$L" limit set run-cap host-a:4 --why '  ' > /dev/null 2>&1; echo $?)" 2 "  a blank --why too"
check "$("$L" limit unset run-cap host-a > /dev/null 2>&1; echo $?)" 2 "  and an unset without one"
out=$("$L" limit set run-cap host-a:4 --why 'first word' 2>/dev/null); rc=$?
check "$rc:$out" "0:wharf-runs/run-cap on host-a: no change on record
set wharf-runs/run-cap on host-a: host-a:4" "a host with no history: said, then set"
check "$(tail -1 "$H" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["why"], r["old"], r["new"], r["session"])')" "first word 3 4 None" \
  "  the row holds the why and the value before and after"
out=$("$L" limit set run-cap host-a:5 --why 'second word' 2>/dev/null); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c '^wharf-runs/run-cap on host-a: last changed .* ago) by host-a, no session: 3 → 4 — first word$')" "0:1" \
  "the history printed before the write: when, from whom, old → new and its why"
check "$("$L" limit get run-cap --on host-a | grep -c '· last: [0-9]* min ago by host-a, no session, 4 → 5, "second word"$')" 1 \
  "get shows the last change on the value's line"
check "$("$L" limit list --on host-a 2>/dev/null | grep -c '^wharf-runs/claim-floor .* · last: ')" 1 "  and list, on each line"
out=$(CLAUDE_CODE_SESSION_ID=sess-other-b "$L" limit set run-cap host-a:3 --why 'take it back' 2>&1); rc=$?
check "$rc:$(cap)" "2:5" "a recent opposite change from another session: refused, nothing written"
case "$out" in *"refused set wharf-runs/run-cap"*"5 → 3 would undo the change of"*"4 → 5 — second word"*"--over"*) echo "  ok     the refusal quotes the change it would undo";;
  *) echo "  FAIL   the refusal quotes it: $out"; fails=$((fails+1));; esac
out=$(CLAUDE_CODE_SESSION_ID=sess-other-b "$L" limit set run-cap host-a:6 --why 'same way' 2>&1); rc=$?
check "$rc:$(cap)" "0:6" "  the same way from another session passes"
out=$(CLAUDE_CODE_SESSION_ID=sess-other-c "$L" limit set run-cap host-a:4 --why 'owner said 4' --over 2>&1); rc=$?
check "$rc:$(cap):$(printf '%s\n' "$out" | grep -c '^regatta limit: --over: ')" "0:4:1" "  --over writes it, and says what it stands over"
check "$(tail -1 "$H" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["session"], r["why"])')" "sess-other-c owner said 4" "  the row holds the session id"
check "$(CLAUDE_CODE_SESSION_ID=sess-other-c "$L" limit set run-cap host-a:5 --why 'mine again' > /dev/null 2>&1; echo $?):$(cap)" "0:5" \
  "  the same session may undo its own change"
check "$(CLAUDE_CODE_SESSION_ID=sess-other-d "$L" limit unset run-cap host-a --why 'back to config' > /dev/null 2>&1; echo $?):$(cap)" "2:5" \
  "an unset that takes a recent change back is held the same way"
check "$(REGATTA_UNATTENDED=dispatch "$L" limit set run-cap host-a:3 --why x --over > /dev/null 2>&1; echo $?):$(cap)" "2:5" \
  "an unattended caller gets no --over"
CLAUDE_CODE_SESSION_ID=sess-other-c "$L" limit unset run-cap host-a --why 'clean up' > /dev/null 2>&1
check "$(tail -1 "$H" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["verb"], r["old"], r["new"])')" "unset 5 3" "  an unset's row: the value back to the config's"

echo "limit: history on a peer's own log"
rm_own "$H" "$T/peer-b/live"; mkdir -p "$(dirname "$HB")"; rm -f "$T/peer-b/home"
printf 'peer-b:3\n' > "$T/peer-b/wharf-runs/run-cap"
printf '{"at": "%s", "by": "peer-b", "host": "peer-b", "key": "wharf-runs/run-cap", "verb": "set", "line": "peer-b:6", "word": "peer-b", "why": "busy night", "old": "2", "new": "6", "session": "sess-peer-b1"}\n' "$(ago 2)" > "$HB"
out=$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:2 --why 'too hot' 2>&1); rc=$?
check "$rc:$([ -e "$T/peer-b/live/wharf-runs/run-cap" ] && echo written || echo none)" "2:none" "a change made on a peer, read from its own limits.jsonl, holds a set here"
case "$out" in *"by peer-b, session sess-pee: 2 → 6 — busy night"*) echo "  ok     quoted with the peer's host and session";;
  *) echo "  FAIL   quoted: $out"; fails=$((fails+1));; esac
printf '{"at": "%s", "by": "peer-b", "host": "peer-b", "key": "wharf-runs/run-cap", "verb": "set", "line": "peer-b:6", "word": "peer-b", "why": "busy night", "old": "2", "new": "6", "session": "sess-peer-b1"}\n' "$(ago 30)" > "$HB"
out=$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:2 --why 'too hot' 2>&1); rc=$?
check "$rc:$(cat "$T/peer-b/live/wharf-runs/run-cap" 2>/dev/null)" "0:peer-b:2" "  the same change 30 h old: printed, and the set passes"
check "$(printf '%s\n' "$out" | grep -c '(30 h ago) by peer-b')" 1 "  its age said"
grep -v 'too hot' "$HB" > "$HB.k"; mv "$HB.k" "$HB"   # the set above is a row in the peer's log too (round 1)
printf '{"at": "%s", "by": "host-a", "host": "peer-b", "key": "wharf-runs/run-cap", "verb": "set", "line": "peer-b:4", "word": "peer-b"}\n' "$(ago 0.5)" > "$H"
check "$("$L" limit get run-cap --on peer-b | grep -c '· last: [0-9]* min ago by host-a, no session, 6 → 4$')" 1 \
  "a row from before --why: its old is the row before's new, and no why is shown"
rm_own "$H" "$HB" "$T/peer-b/live"

echo "limit: the review's cases (limit-history round 1)"
printf 'peer-b:3\n' > "$T/peer-b/wharf-runs/run-cap"
CLAUDE_CODE_SESSION_ID=sess-x "$L" limit set run-cap peer-b:5 --why 'raise it' > /dev/null 2>&1
check "$(grep -c '"why": "raise it"' "$HB" 2>/dev/null)" 1 "a change made to a peer is a row in the peer's own limits.jsonl too"
pb() { HOME="$PEER_B_HOME" REGATTA_CONFIG="$T/peer-b" LIMIT_HOST=peer-b "$L" "$@"; }
out=$(CLAUDE_CODE_SESSION_ID=sess-y pb limit set run-cap peer-b:3 --why 'from the peer itself' 2>&1); rc=$?
check "$rc:$(cat "$T/peer-b/live/wharf-runs/run-cap")" "2:peer-b:5" "  so the peer, whose fleet cannot reach the maker, still refuses the undo"
case "$out" in *"by host-a, session sess-x: 3 → 5 — raise it"*) echo "  ok     quoting the maker";; *) echo "  FAIL   quoting the maker: $out"; fails=$((fails+1));; esac
CLAUDE_CODE_SESSION_ID=sess-z "$L" limit set run-cap peer-b:5 --why 'reassert' > /dev/null 2>&1
check "$(CLAUDE_CODE_SESSION_ID=sess-y "$L" limit set run-cap peer-b:3 --why 'after a reassert' > /dev/null 2>&1; echo $?)" 2 \
  "a value set again (5 → 5) by a third session does not hide the change under it"
check "$("$L" limit get run-cap --on peer-b | grep -c '3 → 5, "raise it"$')" 1 "  and get shows the real change"
mkdir -p "$C/lighthouse"; printf 'host-a\npeer-b\nhost-z\n' > "$C/lighthouse/hosts"
check "$("$L" limit get run-cap --on host-a 2>&1 >/dev/null | grep -c 'limits.jsonl on host-z not read (no road from here')" 1 \
  "a known host with no road: its history said unread"
rm_own "$C/lighthouse/hosts"
printf '{"at": "%s", "by": "host-a", "host": "host-a", "key": "lighthouse/week-max", "verb": "set", "line": "acct-x:60", "word": "acct-x"}\n{"at": "%s", "by": "host-a", "host": "host-a", "key": "lighthouse/week-max", "verb": "set", "line": "acct-y:90", "word": "acct-y"}\n' "$(ago 2)" "$(ago 1)" > "$H"
check "$("$L" limit get week-max --on host-a | grep -c 'by host-a, no session, ? → 90$')" 1 "a login key: each login its own series, never another's value as old"
printf '{"at": "%s", "by": 5, "host": 5, "key": "wharf-runs/run-cap", "session": 7}\n' "$(ago 1)" >> "$H"
check "$("$L" limit get run-cap --on host-a > /dev/null 2>&1; echo $?)" 0 "a hand-edited row of another shape is skipped, no crash"
rm_own "$H" "$HB" "$T/peer-b/live"

echo "limit: history from the overlay alone"
O="$T/overlay"; mkdir -p "$O" "$C/regatta"
og() { git -C "$O" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false "$@" > /dev/null 2>&1; }
og init -q; printf 'config_values() {\ncat <<EOF\nwharf-runs/run-cap host-q:4 peer-b:5\nEOF\n}\n' > "$O/rows.sh"; og add rows.sh; og commit -q -m 'rows: peer-b at 5'
printf 'config_values() {\ncat <<EOF\nwharf-runs/run-cap host-q:4\nEOF\n}\n' > "$O/rows.sh"; og commit -q -am 'rows: peer-b back to the default'
# a named overlay makes the core want its other keys (config_problems)
printf 'tester\n' > "$C/regatta/owner"; printf 'repo-x\n' > "$C/regatta/guarded"; : > "$C/regatta/orca-deny"
printf '%s\n' "$T/logs" > "$C/regatta/log-dir"; printf '%s\n' "$T/projects" > "$C/regatta/projects"
printf '%s\n' "$O" > "$C/regatta/overlay"
printf 'peer-b:3\n' > "$T/peer-b/wharf-runs/run-cap"
out=$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:5 --why 'the line looked like drift' 2>&1); rc=$?
check "$rc:$([ -e "$T/peer-b/live/wharf-runs/run-cap" ] && echo written || echo none)" "2:none" \
  "no row anywhere: the overlay's commit that dropped peer-b's line holds a set that writes it back"
case "$out" in *"by the overlay's "*": 5 → 3 — rows: peer-b back to the default"*) echo "  ok     quoted: the commit, 5 → the default 3, its subject";;
  *) echo "  FAIL   quoted: $out"; fails=$((fails+1));; esac
printf 'peer-b:5\n' > "$T/peer-b/wharf-runs/run-cap"
check "$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:5 --why 'the file still says 5' > /dev/null 2>&1; echo $?)" 2 \
  "  a host whose config still holds the value the commit dropped (not yet deployed): writing it back is held too (round 2)"
check "$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:4 --why 'halfway back' > /dev/null 2>&1; echo $?)" 2 "  and so is a step back toward it"
mkdir -p "$T/peer-b/live/wharf-runs"; printf 'peer-b:5\n' > "$T/peer-b/live/wharf-runs/run-cap"
check "$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit unset run-cap peer-b --why 'take the written-back line away' > /dev/null 2>&1; echo $?):$([ -e "$T/peer-b/live/wharf-runs/run-cap" ] && echo kept || echo gone)" "0:gone" \
  "  an unset that leaves what the host reads as it was (5 → 5) is cleanup, never held (the finish review)"
printf 'peer-b:3\n' > "$T/peer-b/wharf-runs/run-cap"
check "$("$L" limit get run-cap --on host-a | grep -c '· last: none on record$')" 1 "  a host the row never moved: none on record"
check "$("$L" limit get run-cap --on peer-b | grep -c "by the overlay's [0-9a-f]*, 5 → 3, \"rows: peer-b back to the default\"$")" 1 "  get shows the commit beside peer-b's value"
check "$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:2 --why 'lower still' > /dev/null 2>&1; echo $?)" 0 "  the same way as that commit passes"
rm_own "$T/peer-b/live"
printf '%s\n' "$T/no-such-overlay" > "$C/regatta/overlay"
out=$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:5 --why 'no overlay to read' 2>&1 >/dev/null); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c "the overlay's history at $T/no-such-overlay not read")" "0:1" "an overlay named but unreadable: said, and skipped"
rm_own "$T/peer-b/live"
printf 'config_values() {\ncat <<EOF\nwharf-runs/claim-floor host-q:low\nEOF\n}\n' > "$O/rows.sh"; og commit -q -am 'rows: the run-cap row gone'
printf '%s\n' "$O" > "$C/regatta/overlay"
check "$(LIMIT_HOST=host-q "$L" limit get run-cap --on host-q 2>/dev/null | grep -c "by the overlay's [0-9a-f]*, 4 → 3, \"rows: the run-cap row gone\"$")" 1 \
  "a commit that drops the key's whole row is read as the change it is"
rm_own "$T/peer-b/live" "$O" "$H" "$HB"

echo "limit: history across a move from bootstrap.sh to values (coding-scope S2)"
O="$T/overlay-move"; mkdir -p "$O"
og() { git -C "$O" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false "$@" > /dev/null 2>&1; }
og init -q
OLD_AT="$(ago 48)"
printf 'config_table() {\ncat <<EOF\nwharf-runs/run-cap host-q:4 peer-b:5\nEOF\n}\n' > "$O/bootstrap.sh"
og add bootstrap.sh; GIT_AUTHOR_DATE="$OLD_AT" GIT_COMMITTER_DATE="$OLD_AT" og commit -q -m 'bootstrap: set host-q 4 peer-b 5'
OLD_AT2="$(ago 36)"
printf 'config_table() {\ncat <<EOF\nwharf-runs/run-cap host-q:4 peer-b:2\nEOF\n}\n' > "$O/bootstrap.sh"
GIT_AUTHOR_DATE="$OLD_AT2" GIT_COMMITTER_DATE="$OLD_AT2" og commit -q -am 'bootstrap: peer-b down to 2'
# S3 move commit (today): identical row leaves bootstrap.sh and enters values — must not date either row anew
printf 'config_table() {\ncat values\n}\n' > "$O/bootstrap.sh"
printf 'wharf-runs/run-cap host-q:4 peer-b:2\n' > "$O/values"
og add bootstrap.sh values; og commit -q -m 'S3: move config_table into values'
printf '%s\n' "$O" > "$C/regatta/overlay"
printf 'host-q:4\npeer-b:2\n' > "$T/peer-b/wharf-runs/run-cap"
check "$("$L" limit get run-cap --on peer-b 2>/dev/null | grep -c "by the overlay's [0-9a-f]*, 5 → 2, \"bootstrap: peer-b down to 2\"$")" 1 \
  "  a move from bootstrap.sh to values with unchanged tokens does not date peer-b anew"
check "$(LIMIT_HOST=host-q "$L" limit get run-cap --on host-q 2>/dev/null | grep -c "by the overlay's [0-9a-f]*, 3 → 4, \"bootstrap: set host-q 4 peer-b 5\"$")" 1 \
  "  nor host-q, whose last real change was the earlier bootstrap.sh commit"
check "$(CLAUDE_CODE_SESSION_ID=sess-here "$L" limit set run-cap peer-b:5 --why 'old change, not held by today move' > /dev/null 2>&1; echo $?)" 0 \
  "  and today's move commit does not falsely trigger the 24 h reversal guard"
rm_own "$T/peer-b/live" "$H" "$HB"
# A move commit that also changes one host dates only that host, keeping the other's earlier bootstrap.sh commit
printf 'wharf-runs/run-cap host-q:6 peer-b:2\n' > "$O/values"
og commit -q -am 'values: host-q up to 6'
check "$("$L" limit get run-cap --on peer-b 2>/dev/null | grep -c "by the overlay's [0-9a-f]*, 5 → 2, \"bootstrap: peer-b down to 2\"$")" 1 \
  "  a later values edit to host-q still keeps peer-b's earlier bootstrap.sh commit"
check "$(LIMIT_HOST=host-q "$L" limit get run-cap --on host-q 2>/dev/null | grep -c "by the overlay's [0-9a-f]*, 4 → 6, \"values: host-q up to 6\"$")" 1 \
  "  while dating host-q to the values edit"
# Move commit that edits one host simultaneously with moving from bootstrap.sh to values
O2="$T/overlay-move2"; mkdir -p "$O2"
og2() { git -C "$O2" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false "$@" > /dev/null 2>&1; }
og2 init -q
printf 'config_table() {\ncat <<EOF\nwharf-runs/run-cap host-q:4 peer-b:5\nEOF\n}\n' > "$O2/bootstrap.sh"
og2 add bootstrap.sh; GIT_AUTHOR_DATE="$OLD_AT" GIT_COMMITTER_DATE="$OLD_AT" og2 commit -q -m 'bootstrap: initial caps'
printf 'config_table() {\ncat values\n}\n' > "$O2/bootstrap.sh"
printf 'wharf-runs/run-cap host-q:4 peer-b:2\n' > "$O2/values"
og2 add bootstrap.sh values; og2 commit -q -m 'S3: move and lower peer-b'
printf '%s\n' "$O2" > "$C/regatta/overlay"
check "$("$L" limit get run-cap --on peer-b 2>/dev/null | grep -c "by the overlay's [0-9a-f]*, 5 → 2, \"S3: move and lower peer-b\"$")" 1 \
  "  a move commit that also changes peer-b dates peer-b to that commit"
check "$(LIMIT_HOST=host-q "$L" limit get run-cap --on host-q 2>/dev/null | grep -c "by the overlay's [0-9a-f]*, 3 → 4, \"bootstrap: initial caps\"$")" 1 \
  "  while leaving unchanged host-q dated to its bootstrap.sh commit"
rm_own "$T/peer-b/live" "$O" "$O2" "$C/regatta"

echo "limit: the finish review's cases"
rm_own "$H" "$C/live/wharf-runs/run-cap"; printf 'host-a:3\n' > "$C/wharf-runs/run-cap"
CLAUDE_CODE_SESSION_ID=sess-a "$L" limit set run-cap host-a:5 --why 'owner: room tonight' > /dev/null 2>&1
check "$(CLAUDE_CODE_SESSION_ID=sess-b "$L" limit set run-cap host-a:6 --why 'same way' > /dev/null 2>&1; echo $?)" 0 "another session's change the same way passes"
check "$(CLAUDE_CODE_SESSION_ID=sess-b "$L" limit set run-cap host-a:3 --why 'and back' > /dev/null 2>&1; echo $?):$(cap)" "2:6" \
  "  then its step back past the first change is refused: its own newer row hides nothing"
check "$(CLAUDE_CODE_SESSION_ID=sess-b "$L" limit set run-cap host-a:3 --why 'the owner said so' --over > /dev/null 2>&1; echo $?)" 0 "  --over writes it"
check "$(tail -1 "$H" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("over"))')" True "  and its row says so"
check "$(CLAUDE_CODE_SESSION_ID=sess-b "$L" limit set run-cap host-a:4 --why 'a little more' > /dev/null 2>&1; echo $?)" 0 \
  "  its own --over row ends the walk: what lay under it was answered"
check "$(AUTOFINISH_CALLER_UNATTENDED=1 "$L" limit set run-cap host-a:5 --why x > /dev/null 2>&1; echo $?):$(cap)" "2:4" \
  "a caller peer-start marked unattended is refused the verb"
check "$(CODEX_SESSION_ID=codex-1 "$L" limit set run-cap host-a:3 --why 'codex' > /dev/null 2>&1; echo $?):$(cap)" "2:4" \
  "a Codex session is its own session, not the terminal's"
rm_own "$H" "$C/live/wharf-runs/run-cap"
printf '{"at": "%s", "by": "host-z", "host": "host-a", "key": "wharf-runs/run-cap", "verb": "set", "line": "host-a:6", "word": "host-a", "why": "a clock a day ahead", "old": "3", "new": "6", "session": "sess-f"}\n' "$(ago -30)" > "$H"
check "$(CLAUDE_CODE_SESSION_ID=sess-g "$L" limit set run-cap host-a:3 --why 'past a skewed row' > /dev/null 2>&1; echo $?)" 0 \
  "a row far ahead of the clock holds nothing for a day past its time"
rm_own "$H" "$C/live/wharf-runs/run-cap"
mkdir -p "$(dirname "$HB")"; printf '\351\n' > "$HB"
check "$("$L" limit get run-cap --on host-a > /dev/null 2>&1; echo $?)" 0 "a byte that is not UTF-8 in a peer's log: no crash"
rm_own "$HB"; mkdir -p "$HB"
out=$(CLAUDE_CODE_SESSION_ID=sess-x "$L" limit set run-cap peer-b:4 --why 'blind' 2>&1); rc=$?
check "$rc:$([ -e "$T/peer-b/live/wharf-runs/run-cap" ] && echo written || echo none):$(printf '%s\n' "$out" | grep -c 'its own limits.jsonl could not be read')" "2:none:1" \
  "a target whose own limits.jsonl is there and will not read: held, never judged blind"
rm_own "$HB" "$T/peer-b/live"
rm_own "$C/live/lighthouse"
CLAUDE_CODE_SESSION_ID=sess-a "$L" limit set week-max acct-x:60 --on host-a --why 'hold acct-x' > /dev/null 2>&1
check "$(CLAUDE_CODE_SESSION_ID=sess-b "$L" limit set week-max acct-x:95 --on host-a --why 'other way' > /dev/null 2>&1; echo $?)" 2 \
  "a login's first line (old none, no direction): another value from another session is held"
rm_own "$C/live/lighthouse" "$H"
CLAUDE_CODE_SESSION_ID=sess-a "$L" limit set week-max '*:90' --on host-a --why 'every login' > /dev/null 2>&1
CLAUDE_CODE_SESSION_ID=sess-a "$L" limit set week-max '*:50' --on host-a --why 'lower every login' > /dev/null 2>&1
check "$(CLAUDE_CODE_SESSION_ID=sess-b "$L" limit set week-max acct-y:90 --on host-a --why 'acct-y back up' > /dev/null 2>&1; echo $?)" 2 \
  "a login that reads the *: line: a recent *: change by another session holds it"
check "$(CLAUDE_CODE_SESSION_ID=sess-b "$L" limit set week-max acct-y:30 --on host-a --why 'acct-y lower' > /dev/null 2>&1; echo $?)" 0 "  the same way passes"
rm_own "$C/live/lighthouse" "$H"

echo "limit: regatta check names the live layer"
check "$("$L" check 2>/dev/null | grep -c 'live/wharf-runs/claim-floor: host-a:high (regatta limit')" 1 "a note per live key"
# the check slots are gone (checks-ci-only, 2026-12-22): a host that still holds the key's files reads as any other
printf 'host-a:4\n' > "$C/live/wharf-runs/check-slots"; printf 'host-a:3\n*:2\n' > "$C/wharf-runs/check-slots"
out=$("$L" limit list --on host-a 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c check-slots)" "0:0" "a leftover check-slots value, live and config: list passes over it, exit 0"
check "$("$L" check 2>/dev/null | grep -c "live/wharf-runs/check-slots: read by nobody (no module's limits declares wharf-runs/check-slots)")" 1 "  regatta check says it is read by nobody"
out=$("$L" limit get check-slots --on host-a 2>&1); rc=$?
check "$rc:$out" "2:regatta limit: no limit 'check-slots' (regatta limit list names them)" "  get names no such limit"
rm -f "$C/live/wharf-runs/check-slots" "$C/wharf-runs/check-slots"

echo "limit: lighthouse account limit pairs and alias listing"
lst=$("$L" limit list --on host-a 2>/dev/null)
for k in week-soft-max week-hard-max week-finish-hard-max window-soft-max window-hard-max; do
  check "$(printf '%s\n' "$lst" | grep -c "^lighthouse/$k ")" 1 "list includes lighthouse/$k"
  check "$(printf '%s\n' "$lst" | grep "^lighthouse/$k " | grep -c 'alias of')" 0 "  lighthouse/$k is not an alias"
done
check "$(printf '%s\n' "$lst" | grep '^lighthouse/week-max ' | grep -c 'alias of lighthouse/week-soft-max (\*:) and lighthouse/week-hard-max (LOGIN:)')" 1 \
  "list marks lighthouse/week-max as an alias of week-soft-max and week-hard-max"
check "$(printf '%s\n' "$lst" | grep '^lighthouse/week-max-finish ' | grep -c 'alias of lighthouse/week-finish-hard-max')" 1 \
  "list marks lighthouse/week-max-finish as an alias of week-finish-hard-max"
check "$(printf '%s\n' "$lst" | grep '^lighthouse/overdraw-max ' | grep -c 'alias of lighthouse/week-hard-max')" 1 \
  "list marks lighthouse/overdraw-max as an alias of week-hard-max"
for k in week-soft-max week-hard-max window-soft-max window-hard-max; do
  "$L" limit set --why t "$k" 'acct-x:0' '*:80' --on host-a > /dev/null 2>&1
  check "$?" 0 "set $k accepts 0 and 80"
  check "$("$ROOT/modules/lighthouse/bin/account" limit-read "$k" acct-x 2>/dev/null)" "0 (lighthouse/$k acct-x:)" "  limit-read $k own line"
  check "$("$ROOT/modules/lighthouse/bin/account" limit-read "$k" acct-z 2>/dev/null)" "80 (lighthouse/$k *:)" "  limit-read $k wildcard"
  "$L" limit set --why t "$k" 'acct-x:101' --on host-a > /dev/null 2>&1; check "$?" 2 "  refused: $k > 100"
  "$L" limit set --why t "$k" 'acct-x:nan' --on host-a > /dev/null 2>&1; check "$?" 2 "  refused: $k nan"
  "$L" limit unset --why t "$k" acct-x '*' --on host-a > /dev/null 2>&1
done
"$L" limit set --why t week-finish-hard-max 'acct-x:80' '*:75' --on host-a > "$T/wfhm.out" 2>&1
check "$?" 0 "set week-finish-hard-max"
check "$("$ROOT/modules/lighthouse/bin/account" limit-read week-finish-hard-max acct-x 2>/dev/null)" "80 (lighthouse/week-finish-hard-max acct-x:)" "  limit-read week-finish-hard-max own line"
check "$(grep -c 'the finish ceiling raises the week ceiling only for a launcher' "$T/wfhm.out")" 1 "  week-finish-hard-max prints the finish ceiling note"
"$L" limit set --why t week-finish-hard-max 'acct-x:0' --on host-a > /dev/null 2>&1; check "$?" 2 "  refused: week-finish-hard-max 0"
"$L" limit set --why t week-finish-hard-max 'acct-x:101' --on host-a > /dev/null 2>&1; check "$?" 2 "  refused: week-finish-hard-max 101"
"$L" limit unset --why t week-finish-hard-max acct-x '*' --on host-a > /dev/null 2>&1
# A peer checkout whose limits file exists but predates a newly added key reports NOKEY, not a reader refusal
mkdir -p "$T/old-pair/modules/wharf-runs/bin"; printf '#!/bin/sh\nexit 2\n' > "$T/old-pair/modules/wharf-runs/bin/dispatch"; chmod +x "$T/old-pair/modules/wharf-runs/bin/dispatch"
grep -v '^wharf-runs/run-cap' "$W/limits" > "$T/old-pair/modules/wharf-runs/limits"
printf '%s\n' "$T/old-pair" > "$T/peer-b/home"
out=$("$L" limit set --why t run-cap peer-b:4 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'predates this key and reads no value for it')" "3:1" "a peer whose limits file predates a newly added key says it reads no value for it, not refused (nor that it reads the config)"
rm -f "$T/peer-b/home"; rm_own "$T/peer-b/live" "$T/old-pair" "$C/live/lighthouse" "$H"

echo "limit: builder rows (limit-builder-rows)"
# host-a's builder users are rows of their own, host-a-gpt and host-a-agy, each with its own config dir; a key
# set on the owner row alone left them as they were (wharf-runs/start-floor, 2026-11-14 to 12-09)
mkdir -p "$T/cx/wharf-runs" "$T/ag/wharf-runs" "$T/cx-home" "$T/ag-home"
cat > "$T/ssh-rows" <<'EOF'
#!/bin/sh
while [ "$1" = -o ]; do shift 2; done
[ "$1" = -- ] && shift
alias="$1"; shift
case "$alias" in
  alias-cx) HOME="$T_ROWS/cx-home" REGATTA_CONFIG="$T_ROWS/cx" exec /bin/sh -c "$1" ;;
  alias-ag) HOME="$T_ROWS/ag-home" REGATTA_CONFIG="$T_ROWS/ag" exec /bin/sh -c "$1" ;;
  *) echo "ssh: connect to host $alias port 22: Connection refused" >&2; exit 255 ;;
esac
EOF
chmod +x "$T/ssh-rows"
SAVED_SSH="$REGATTA_SSH"; export REGATTA_SSH="$T/ssh-rows" T_ROWS="$T"
printf 'host-a-gpt:alias-cx\nhost-a-agy:alias-ag\n' > "$C/wharf-runs/ssh"
rm_own "$C/live/wharf-runs"
floor() { cat "$1/live/wharf-runs/start-floor" 2>/dev/null | tr '\n' ' ' || echo none; }
nofloor() { [ -e "$1/live/wharf-runs/start-floor" ] && echo there || echo none; }
out=$("$L" limit set start-floor '*:force' --on host-a --with-builders --why 'seed: force on the row and its builders' 2>&1); rc=$?
check "$rc:$(floor "$C")$(floor "$T/cx")$(floor "$T/ag")" "0:*:force *:force *:force " "--with-builders writes the owner row and both builder rows, each its own live layer"
check "$(printf '%s\n' "$out" | grep -c 'still reads')" 0 "  the rows agree: no warning"
check "$(cat "$T/cx-home/.local/state/regatta/limits.jsonl" "$T/ag-home/.local/state/regatta/limits.jsonl" | grep -c 'seed: force on the row and its builders')" 2 "  each row's history holds the same --why"
out=$("$L" limit set start-floor '*:low' --on host-a --why 'lift the floor' 2>&1); rc=$?
check "$rc:$(floor "$C")$(floor "$T/cx")$(floor "$T/ag")" "0:*:low *:force *:force " "an owner row set alone: the builder rows keep their value"
check "$(printf '%s\n' "$out" | grep -c '^regatta limit: builder row host-a-\(gpt\|agy\) still reads force for wharf-runs/start-floor for \*, not low as host-a does now')" 2 \
  "  one line per builder row: its value, and the owner row's"
check "$(printf '%s\n' "$out" | grep 'builder row host-a-gpt still reads' | grep -c 'last change: .* ago) by host-a, no session: low → force — seed: force on the row and its builders; to align it: ')" 1 \
  "  with its last change: when, by whom, old → new and why"
cmd=$(printf '%s\n' "$out" | sed -n 's/.*to align it: //p' | grep -- '--on host-a-gpt')
check "$cmd" "regatta limit set wharf-runs/start-floor '*:low' --on host-a-gpt --why 'align builder row host-a-gpt with host-a'" "  and the command that aligns it"
# the printed command, run as printed (the core's shim stands in for `regatta`)
out=$(eval "\"\$L\" ${cmd}" 2>&1); rc=$?
check "$rc:$(floor "$T/cx")$(floor "$T/ag")" "0:*:low *:force " "the printed command runs, and the row reads the owner row's value"
check "$(printf '%s\n' "$out" | grep -c 'still reads')" 0 "  setting a builder row asks nothing of its own builder rows"
out=$("$L" limit set start-floor '*:low' --on host-a --why 'again' 2>&1)
check "$(printf '%s\n' "$out" | grep -c 'builder row host-a-agy still reads force')" 1 "a set that changes nothing still names the row left behind"
check "$(printf '%s\n' "$out" | grep -c 'builder row host-a-gpt')" 0 "  and not the one that agrees"
out=$("$L" limit set start-floor '*:normal' --on host-a --with-builders --why 'all three' 2>&1); rc=$?
check "$rc:$(floor "$C")$(floor "$T/cx")$(floor "$T/ag"):$(printf '%s\n' "$out" | grep -c 'still reads')" "0:*:normal *:normal *:normal :0" \
  "--with-builders over rows that disagreed brings them to the value: no warning"
out=$("$L" limit set start-floor '*:high' --on host-a-gpt --why 'a builder row alone' 2>&1)
check "$(printf '%s\n' "$out" | grep -c 'still reads')" 0 "a builder row set on its own warns of nothing: it has no builder rows"
# an unset on the owner row, a builder row still holding a live line: the aligning command is an unset
out=$("$L" limit unset start-floor '*' --on host-a --why 'back to the config' 2>&1); rc=$?
check "$rc:$(nofloor "$C")" "0:none" "unset on the owner row"
check "$(printf '%s\n' "$out" | grep -c 'builder row host-a-gpt still reads high for wharf-runs/start-floor for \*, not low as host-a does now')" 1 \
  "  the builder row left on high is named against the config's low"
check "$(printf '%s\n' "$out" | sed -n 's/.*to align it: //p' | grep -c "^regatta limit unset wharf-runs/start-floor '\*' --on host-a-\(gpt\|agy\) --why ")" 2 \
  "  and the command is an unset, the owner row holding no live line"
printf '*:force\n' > "$C/live/wharf-runs/start-floor"
out=$("$L" limit unset start-floor '*' --on host-a --with-builders --why 'all three back' 2>&1); rc=$?
check "$rc:$(nofloor "$C")$(nofloor "$T/cx")$(nofloor "$T/ag"):$(printf '%s\n' "$out" | grep -c 'still reads')" "0:nonenonenone:0" "unset --with-builders takes the value from each row"
# a word of a provider key: antigravity's own floor, and a read of the rows
"$L" limit set start-floor 'agy:high' --on host-a --with-builders --why 'one provider' > /dev/null 2>&1
check "$(floor "$T/cx")" "antigravity:high " "a provider key's word goes to the builder rows as its own line, the alias normalized"
check "$("$L" limit get start-floor --on host-a 2>/dev/null | awk '{print $2}' | tr '\n' ' ')" "host-a host-a-gpt host-a-agy " \
  "get --on host-a shows the owner row and each builder row"
check "$("$L" limit get start-floor --on host-a-gpt 2>/dev/null | awk '{print $2}' | tr '\n' ' ')" "host-a-gpt " "  a builder row asked for by name: itself only"
check "$("$L" limit list --on host-a 2>/dev/null | grep -c '^wharf-runs/start-floor .*host-a-agy')" 1 "  list --on shows them too"
"$L" limit unset start-floor antigravity --on host-a --with-builders --why 'clean up' > /dev/null 2>&1
# a host key: each builder row's own line
"$L" limit set run-cap 4 --on host-a --with-builders --why 'caps' > /dev/null 2>&1
check "$(cat "$T/cx/live/wharf-runs/run-cap" "$T/ag/live/wharf-runs/run-cap" | tr '\n' ' ')" "host-a-gpt:4 host-a-agy:4 " "a host key: each builder row gets a line of its own name"
# a number differs per row on purpose: a cap set on the owner row warns of nothing, a floor (a word) still does
out=$("$L" limit set run-cap 6 --on host-a --why 'owner cap' 2>&1)
check "$(printf '%s\n' "$out" | grep -c 'still reads'):$(cat "$T/cx/live/wharf-runs/run-cap")" "0:host-a-gpt:4" "a run-cap set on the owner row: no warning, the builder row's cap kept"
"$L" limit set start-floor '*:force' --on host-a --with-builders --why 'seed' > /dev/null 2>&1
out=$("$L" limit set start-floor '*:low' --on host-a --why 'lift' 2>&1)
check "$(printf '%s\n' "$out" | grep -c 'still reads force for wharf-runs/start-floor')" 2 "  a start-floor set on the owner row still names both builder rows"
# a tagged key compares whatever its value's type: build-review-rounds' plain number is a cap builders read alike, so a
# builder row left on another names its drift (only the untagged per-row caps, run-cap above, go without)
"$L" limit set build-review-rounds '*:2' --on host-a --with-builders --why 'seed rounds' > /dev/null 2>&1
out=$("$L" limit set build-review-rounds '*:3' --on host-a --why 'owner rounds' 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'still reads 2 for wharf-runs/build-review-rounds for \*, not 3 as host-a does now')" "0:2" \
  "a tagged key's number set on the owner row alone names each builder row left on another"
"$L" limit unset build-review-rounds '*' --on host-a --with-builders --why 'tidy' > /dev/null 2>&1
# a key no builder user reads (its limits file gives it no `# builders: same`): a set on the owner row names no row
out=$("$L" limit set helm/adopt on --on host-a --why 'owner only' 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c 'builder row')" "0:0" "a helm key set on the owner row names no builder row: none reads it"
"$L" limit unset helm/adopt --on host-a --why 'tidy' > /dev/null 2>&1
"$L" limit unset start-floor '*' --on host-a --with-builders --why 'tidy' > /dev/null 2>&1
"$L" limit unset run-cap --on host-a --with-builders --why 'caps off' > /dev/null 2>&1
# a row whose fleet name and own name differ (builder-short-names mid-move, logbook #3041): the fleet's ssh line names
# host-a-gpt while the builder's readers take host-a-codex from its wharf-runs/host, so a host key's line is written,
# read back and compared under host-a-codex, the line the builder reads
printf 'host-a-codex\n' > "$T/cx/wharf-runs/host"
# and a line an older limit wrote under the fleet name: it would become what the builder reads once the rename completes
mkdir -p "$T/cx/live/wharf-runs"; printf 'host-a-gpt:force\n' > "$T/cx/live/wharf-runs/claim-floor"
out=$("$L" limit set claim-floor high --on host-a --with-builders --why 'mid-move' 2>&1); rc=$?
check "$rc:$(cat "$T/cx/live/wharf-runs/claim-floor" | tr '\n' ' ')$(cat "$T/ag/live/wharf-runs/claim-floor" | tr '\n' ' ')" \
  "0:host-a-codex:high host-a-agy:high " "a host key --with-builders: the renamed row's line under the name its wharf-runs/host gives"
check "$(printf '%s\n' "$out" | grep -c 'builder row host-a-gpt reads its host lines as host-a-codex (its wharf-runs/host): written under that name')" 1 \
  "  the two names said"
check "$(printf '%s\n' "$out" | grep -c 'builder row host-a-gpt holds a line under its fleet name host-a-gpt, which it does not read today: taken away')" 1 \
  "  the fleet-name line an older limit left is taken away in the same write, and said"
# limit get --on <owner row> during a rename asks the builder's reader as its wharf-runs/host (host-a-codex), not its
# fleet name (host-a-gpt): put a stale fleet-name line beside host-a-codex's and give the builder a real checkout so
# both effective() and peer_reads() run against the builder's live reader
printf '%s\n' "$ROOT" > "$T/cx/home"
printf 'host-a-gpt:force\n' >> "$T/cx/live/wharf-runs/claim-floor"
out=$("$L" limit get claim-floor --on host-a 2>&1); rc=$?
row=$(printf '%s\n' "$out" | grep '^wharf-runs/claim-floor  *host-a-gpt  ')
check "$rc:$(printf '%s\n' "$row" | awk '{print $3}')" "0:high" \
  "  get --on host-a shows the renamed builder row's own line (high), not the stale fleet-name line (force)"
check "$(printf '%s\n' "$row" | grep -c 'live (as host-a-codex)')" 1 \
  "  and names the wharf-runs/host it read as"
check "$(printf '%s\n' "$row" | grep -c 'its reader reads')" 0 \
  "  its reader agreed (asked as host-a-codex, never host-a-gpt)"
check "$(printf '%s\n' "$row" | grep -c 'not read back')" 0 \
  "  and its reader answered (peer_reads ran against the builder's real checkout)"
check "$(printf '%s\n' "$row" | grep -c 'low → high, "mid-move"')" 1 \
  "  and its last change comes from the host-a-codex write, not the fleet-name line that write took away"
# remove the stale fleet-name line and home again before the drift check
printf 'host-a-codex:high\n' > "$T/cx/live/wharf-runs/claim-floor"
rm -f "$T/cx/home"
out=$("$L" limit set claim-floor low --on host-a --why 'owner alone' 2>&1)
check "$(printf '%s\n' "$out" | grep -c 'builder row host-a-gpt still reads high for wharf-runs/claim-floor, not low as host-a does now')" 1 \
  "  the drift check compares the line the builder reads, not one under its fleet name (none: the default, low)"
cmd=$(printf '%s\n' "$out" | sed -n 's/.*to align it: //p' | grep -- '--on host-a-gpt')
out=$(eval "\"\$L\" ${cmd}" 2>&1); rc=$?
check "$rc:$(cat "$T/cx/live/wharf-runs/claim-floor" | tr '\n' ' ')" "0:host-a-codex:low " "  its align command, run as printed, lands on that line too"
"$L" limit unset claim-floor --on host-a --with-builders --why 'tidy' > /dev/null 2>&1
check "$(cat "$T/cx/live/wharf-runs/claim-floor" 2>/dev/null | wc -l | tr -d ' ')" 0 "  and an unset --with-builders takes it away"
rm -f "$T/cx/wharf-runs/host"
# headroom: a builder row with no line of its own reads its host's by itself (`# builders: inherit`): no drift, and no
# command that would pin it; one with its own line is named as any
mkdir -p "$T/cx/live/wharf-runs"; printf 'host-a-gpt:avail=7\n' > "$T/cx/live/wharf-runs/headroom"
out=$("$L" limit set headroom avail=20,rate=30 --on host-a --why 'the host alone' 2>&1)
check "$(printf '%s\n' "$out" | grep -c 'host-a-agy still reads')" 0 "a headroom set on the owner row: a builder row with no line is no drift"
check "$(printf '%s\n' "$out" | grep -c 'host-a-gpt still reads avail=7 for wharf-runs/headroom')" 1 "  one with its own line is named"
rm -f "$T/cx/live/wharf-runs/headroom"; "$L" limit unset headroom --on host-a --why 'tidy' > /dev/null 2>&1
# a builder row the registry knows with no road from here: said, exit 3, the others written
printf 'host-a-gpt:alias-cx\n' > "$C/wharf-runs/ssh"
mkdir -p "$C/lighthouse"; printf 'host-a\nhost-a-agy\n' > "$C/lighthouse/hosts"
out=$("$L" limit set start-floor '*:force' --on host-a --with-builders --why 'one row has no road' 2>&1); rc=$?
check "$rc:$(floor "$C")$(floor "$T/cx")" "3:*:force *:force " "a builder row with no road: the others are written, exit 3"
check "$(printf '%s\n' "$out" | grep -c 'no road to builder row host-a-agy')" 1 "  and the row is named"
"$L" limit unset start-floor '*' --on host-a --with-builders --why 'tidy' > /dev/null 2>&1
check "$("$L" limit get start-floor --on host-a 2>&1 | grep -c 'builder row host-a-agy has no road from here')" 1 "get says a builder row it cannot read"
# a builder row with a road that fails: reef and helm read `get --on <owner row>` and need its exit 0
printf 'host-a-gpt:alias-cx\nhost-a-agy:alias-dead\n' > "$C/wharf-runs/ssh"
out=$("$L" limit get start-floor --on host-a 2>&1); rc=$?
check "$rc:$(printf '%s\n' "$out" | grep -c '^wharf-runs/start-floor  *host-a  ')" "0:1" \
  "get --on host-a with one builder row unreachable: exit 0, host-a's row printed"
check "$(printf '%s\n' "$out" | grep -c 'builder row host-a-agy: not read')" 1 "  the unreachable row is a note"
"$L" limit get start-floor --on host-a-agy > /dev/null 2>&1
check "$?" 3 "  the same row named by the caller still exits 3"
# a row the fleet has not moved yet (builder-short-names: readers take -codex and -antigravity while it moves row by
# row) is found as its vendor's row; a builder user bound under both names is read and written once, by the new one
printf 'host-a-codex:alias-cx\nhost-a-agy:alias-ag\nhost-a-antigravity:alias-ag\n' > "$C/wharf-runs/ssh"
check "$("$L" limit get start-floor --on host-a 2>/dev/null | awk '{print $2}' | tr '\n' ' ')" "host-a host-a-codex host-a-agy " \
  "a legacy -codex row is read beside its owner row, and an agy builder under both names once, by its new name"
out=$("$L" limit set start-floor '*:force' --on host-a --with-builders --why 'legacy rows' 2>&1); rc=$?
check "$rc:$(floor "$T/cx")$(floor "$T/ag")" "0:*:force *:force " "  --with-builders writes the legacy row too"
check "$(grep -c 'legacy rows' "$T/ag-home/.local/state/regatta/limits.jsonl")" 1 "  and the builder under both names once"
"$L" limit unset start-floor '*' --on host-a --with-builders --why 'tidy' > /dev/null 2>&1
check "$("$L" limit set --with-builders --why x check-timeout 5 --repo . 2>&1 | grep -c 'goes with a host')" 1 "--with-builders on a repository limit is refused"
rm_own "$C/lighthouse/hosts" "$C/live/wharf-runs" "$T/cx" "$T/ag" "$T/cx-home" "$T/ag-home" "$T/ssh-rows"
printf 'peer-b:alias-b\npeer-c:alias-c\n' > "$C/wharf-runs/ssh"; export REGATTA_SSH="$SAVED_SSH"

python3 "$M/tests/limit_groups.py" "$M" "$T"
check "$?" 0 "group directives, bands, project values and flat preset writes"

echo
[ "$fails" = 0 ] && echo "limit: all passed" || echo "limit: $fails failed"
[ "$fails" = 0 ]

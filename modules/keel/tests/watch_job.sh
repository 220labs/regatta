#!/usr/bin/env bash
# The lookout watch's standing job (docs/lookout-realtime-2026-11-20.md S5): install.sh's --plist, --schedule,
# --check and --remove, and `keel lookout --arm` / `--disarm` loading and unloading it, on each system's road — a
# Mac's launchctl (a stand-in that keeps its state in files) and a Linux node's wharf-runs systemd-launchctl (over a
# stand-in systemctl, the unit folder under the suite's own folder). No launchd job, user manager or network is
# touched, so the suite runs alike on a Mac and on Linux; jobguard's own rule is asked with the real launcher's word
# and must refuse before any call. Every name is synthetic.
#   bash modules/keel/tests/watch_job.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
. "$(dirname "$0")/config.sh"; keel_config "$T/config"
K="$(cd "$(dirname "$0")/.." && pwd)"; B="$K/bin"; WR="$(cd "$K/../wharf-runs/bin" && pwd)"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
unset XPC_SERVICE_NAME DISPATCH_LAUNCHD_DOMAIN KEEL_WATCH_LABEL KEEL_WATCH_OS KEEL_WATCH_LAUNCHCTL KEEL_WATCH_AUTO SPACESHEEP_CONFIG_DIR
unset $(compgen -v | grep '^DISPATCH_')
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export MEMO_STATE_DIR="$T/state" KEEL_WATCH_LAUNCH_DIR="$T/agents" KEEL_WATCH_LOG="$T/watch.log" KEEL_WATCH_RETRY=0
ARMED="$MEMO_STATE_DIR/lookout-armed"; LABEL=dev.regatta.keel.lookout-watch; PL="$KEEL_WATCH_LAUNCH_DIR/$LABEL.plist"; U=$(id -u)
pl() { python3 -c 'import plistlib, sys; p = plistlib.load(open(sys.argv[1], "rb")); print(eval(sys.argv[2]))' "$PL" "$1"; }

# A Mac's launchctl: loaded while $LC/loaded exists, running while $LC/running does; each call one line in
# $T/lc.calls, a bootout's line noting whether the armed file still stood (the disarm removes it first)
LC="$T/lc"; mkdir -p "$LC" "$T/stub"
cat > "$T/stub/launchctl" <<EOF
#!/bin/sh
printf '%s' "\$*" >> "$T/lc.calls"
[ "\$1" = bootout ] && { [ -f "$ARMED" ] && printf ' armed' >> "$T/lc.calls" || printf ' disarmed' >> "$T/lc.calls"; }
printf '\n' >> "$T/lc.calls"
case "\$1" in
  print) [ -f "$LC/loaded" ] || exit 113; echo "\$2 = {"; [ -f "$LC/running" ] && printf '\tstate = running\n\tpid = %s\n' "\$(cat "$LC/pid" 2>/dev/null || echo 41)"; echo "}" ;;
  kill) case "\${STUB_TERM:-}" in ignored) ;; again) echo 42 > "$LC/pid" ;; *) rm -f "$LC/running" ;; esac ;;
  bootstrap) [ -n "\${STUB_BOOT_RC:-}" ] && { echo "Bootstrap failed: 5: Input/output error" >&2; exit "\$STUB_BOOT_RC"; }
             : > "$LC/loaded"; : > "$LC/running" ;;
  bootout) [ -f "$LC/loaded" ] || exit 3; rm -f "$LC/loaded" "$LC/running" ;;
  kickstart) : > "$LC/running" ;;
esac
EOF
chmod +x "$T/stub/launchctl"

echo "the job's plist (install.sh --plist)"
sh "$K/install.sh" --plist > "$T/p.plist"; check "$?" 0 "--plist: exit 0"
cp "$T/p.plist" "$T/pp.plist"; PL="$T/pp.plist"
check "$(pl 'p["Label"]')" "$LABEL" "its label: the module's, naming no host or login (R7)"
check "$(pl 'p["ProgramArguments"][0] + " " + " ".join(p["ProgramArguments"][2:])')" "/usr/bin/python3 lookout watch" "it runs keel lookout watch"
check "$(pl 'p["ProgramArguments"][1].endswith("/modules/keel/bin/keel") and __import__("os").path.isfile(p["ProgramArguments"][1])')" True "…a checkout's keel (the main one's from a worktree)"
check "$(pl 'p["KeepAlive"]')" "{'PathState': {'$ARMED': True}}" "kept alive while the armed file exists, and only then (R1)"
check "$(pl 'p["ThrottleInterval"], p["RunAtLoad"], "StartInterval" in p')" "(60, True, False)" "a minute between restarts (no client re-initialised in a loop, R5), started at load, no timer"
check "$(pl 'p["EnvironmentVariables"]["MEMO_STATE_DIR"], p["EnvironmentVariables"]["REGATTA_CONFIG"]')" "('$MEMO_STATE_DIR', '$REGATTA_CONFIG')" "the installer's state and config dirs carried"
check "$(pl 'p["StandardOutPath"] + " " + p["StandardErrorPath"]')" "$T/watch.log $T/watch.log" "its log"
out=$("$B/keel" lookout --arm 2>/dev/null | head -1)
check "$out" "lookout: armed ($ARMED) — every pass now hails, records, and starts a run where no session holds the doc" \
  "the plist's path is the one keel --arm writes (watchjob's armed_file, keel's state_dir: one rule)"
"$B/keel" lookout --disarm > /dev/null 2>&1
PL="$KEEL_WATCH_LAUNCH_DIR/$LABEL.plist"

echo "a Mac: launchctl"
export KEEL_WATCH_OS=Darwin KEEL_WATCH_LAUNCHCTL="$T/stub/launchctl"
out=$("$B/keel" lookout --arm 2>&1); check "$?" 0 "--arm with no job installed: exit 0"
check "$(echo "$out" | tail -1 | cut -d'(' -f1)" "watch job: not installed " "…says the job is not installed"
check "$([ -f "$T/lc.calls" ] && echo called)" "" "…and calls no launcher"
"$B/keel" lookout --disarm > /dev/null 2>&1
sh "$K/install.sh" --schedule > "$T/out" 2>&1; check "$?" 0 "--schedule: exit 0"
has "$T/out" "keel: scheduled $LABEL — the lookout watch, alive while $ARMED exists — $PL" "…saying where"
check "$([ -f "$PL" ] && echo y)" y "the plist written to LaunchAgents (a standing job, written once)"
check "$(cat "$T/lc.calls")" "bootout gui/$U/$LABEL disarmed
bootstrap gui/$U $PL" "…booted out, then loaded"
sh "$K/install.sh" --check > "$T/out" 2>&1
has "$T/out" "watch job:    running ($LABEL, alive while the lookout is armed)" "--check: the job's state"
: > "$T/lc.calls"
out=$("$B/keel" lookout --arm 2>&1); check "$?" 0 "--arm: exit 0"
check "$(echo "$out" | tail -1)" "watch job: started ($LABEL)" "…the job loaded: started, never restarted (kickstart, no -k)"
check "$(cat "$T/lc.calls")" "print gui/$U/$LABEL
kickstart gui/$U/$LABEL" "…print, then kickstart"
check "$([ -f "$ARMED" ] && echo y)" y "…the armed file written"
: > "$T/lc.calls"
out=$("$B/keel" lookout --disarm 2>&1); check "$?" 0 "--disarm: exit 0"
check "$(echo "$out" | tail -1)" "watch job: unloaded ($LABEL)" "…the job unloaded"
check "$(cat "$T/lc.calls")" "bootout gui/$U/$LABEL disarmed" "…booted out once the armed file was gone"
check "$([ -f "$PL" ] && echo y)" y "…the plist kept (a login loads it again; it keeps nothing alive while disarmed)"
: > "$T/lc.calls"
out=$("$B/keel" lookout --arm 2>&1)
check "$(echo "$out" | tail -1)" "watch job: loaded ($LABEL)" "--arm with the job not loaded: bootstrapped"
check "$(cat "$T/lc.calls")" "print gui/$U/$LABEL
bootstrap gui/$U $PL" "…print, then bootstrap"
"$B/keel" lookout --disarm > /dev/null 2>&1; : > "$T/lc.calls"
out=$(STUB_BOOT_RC=5 "$B/keel" lookout --arm 2>"$T/err"); check "$?" 0 "a bootstrap that fails twice: --arm still exits 0"
has "$T/err" "watch job: $T/stub/launchctl bootstrap failed (exit 5)" "…naming the failure on stderr"
check "$(grep -c '^bootstrap' "$T/lc.calls")" 2 "…after one retry"
check "$([ -f "$ARMED" ] && echo y)" y "…the arm stands (the 15-minute pass still runs, R4)"
"$B/keel" lookout --disarm > /dev/null 2>&1
# a suite's own armed file while this host's job is installed: the job watches another file, and is left alone
: > "$T/lc.calls"
out=$(MEMO_STATE_DIR="$T/other" "$B/keel" lookout --arm 2>&1)
check "$(echo "$out" | tail -1)" "watch job: the installed one ($PL) watches another armed file; left alone" "an arm of another state dir leaves the job alone"
out=$(MEMO_STATE_DIR="$T/other" "$B/keel" lookout --disarm 2>&1)
check "$(echo "$out" | tail -1)" "watch job: the installed one ($PL) watches another armed file; left alone" "…and so does its disarm"
check "$(wc -c < "$T/lc.calls" | tr -d ' ')" 0 "…no launcher call either way"
out=$(CLAUDE_UNATTENDED=1 "$B/keel" lookout --arm 2>&1); check "$?" 1 "--arm unattended: refused before any load"
check "$(wc -c < "$T/lc.calls" | tr -d ' ')" 0 "…no launcher call"
# the real launcher's word with this suite's plist: jobguard refuses before any call (launchd-home-guard). The word is
# bare, so PATH finds it: recording stand-ins named launchctl and systemctl go first (jobguard judges a bare word real
# whatever PATH finds), and a case passes only while they record nothing — a broken guard fails here, never live
RR="$T/realrec"; mkdir -p "$RR"
for n in launchctl systemctl; do printf '#!/bin/sh\necho "%s $*" >> "%s"\n' "$n" "$T/realrec.calls" > "$RR/$n"; chmod +x "$RR/$n"; done
: > "$T/realrec.calls"
real() { PATH="$RR:$PATH" KEEL_WATCH_LAUNCHCTL=launchctl "$@"; }
out=$(real "$B/keel" lookout --arm 2>&1 >/dev/null)
case "$out" in *"refused: launchctl bootstrap of $PL"*) r=refused ;; *) r="$out" ;; esac
check "$r" refused "the real launchctl with a plist outside the real LaunchAgents: refused by jobguard"
out=$(real "$B/keel" lookout --disarm 2>&1 >/dev/null)
case "$out" in *"refused: launchctl bootstrap of $PL"*) r=refused ;; *) r="$out" ;; esac
check "$r" refused "…its disarm too: no bootout of the real job by its label"
real sh "$K/install.sh" --schedule > /dev/null 2> "$T/err"; check "$?" 1 "…and --schedule: exit 1"
has "$T/err" "— written, not loaded" "…the plist written, not loaded"
for i in 1 2; do real sh "$K/install.sh" --remove > /dev/null 2>&1
  check "$([ -f "$PL" ] && echo present)" "" "--remove with the real launchctl's word, run $i: the plist gone, no bootout asked"
done
check "$(cat "$T/realrec.calls")" "" "…and the real launcher's word was never run, arm, disarm, schedule or remove"
real sh "$K/install.sh" --schedule > /dev/null 2>&1
sh "$K/install.sh" --remove > "$T/out" 2>&1; check "$?" 0 "--remove: exit 0"
check "$([ -f "$PL" ] && echo y)" "" "…the plist gone"
has "$T/lc.calls" "bootout gui/$U/$LABEL" "…the job booted out"
sh "$K/install.sh" --check > "$T/out" 2>&1
has "$T/out" "watch job:    off (sh $K/install.sh --schedule)" "--check once removed: off"

echo "the watch follows the arm (watchjob.ensure: --arm and each --if-due pass write a missing job)"
# on a suite's own state or agents folder ensure writes nothing (auto_ok), so every case above held without it
: > "$T/lc.calls"
out=$("$B/keel" lookout --arm 2>&1)
check "$(echo "$out" | tail -1 | cut -d'(' -f1)" "watch job: not installed " "a suite's own paths: --arm writes no job (KEEL_WATCH_AUTO unset)"
check "$([ -f "$PL" ] && echo y)" "" "…no plist"
out=$(KEEL_WATCH_AUTO=0 python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "KEEL_WATCH_AUTO=0: ensure does nothing"
"$B/keel" lookout --disarm > /dev/null 2>&1; : > "$T/lc.calls"
export KEEL_WATCH_AUTO=1   # the real paths' road, on the suite's stand-ins
out=$("$B/keel" lookout --arm 2>&1); check "$?" 0 "--arm with no job: exit 0"
check "$(echo "$out" | tail -1)" "watch job: written and loaded ($LABEL), alive while $ARMED exists" "…the job written and loaded"
check "$(pl 'p["KeepAlive"]')" "{'PathState': {'$ARMED': True}}" "…watching this host's armed file"
check "$(cat "$T/lc.calls")" "bootout gui/$U/$LABEL armed
bootstrap gui/$U $PL" "…booted out, then loaded"
: > "$T/lc.calls"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "ensure with the job loaded: nothing to do"
check "$(cat "$T/lc.calls")" "print gui/$U/$LABEL" "…one print, no load"
printf '{"ts": %s, "started": %s, "stopped": null}\n' "$(date +%s)" "$(( $(date +%s) + 3600 ))" > "$MEMO_STATE_DIR/lookout-watch.json"
: > "$T/lc.calls"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "a live watch started after keel on disk: left running"
check "$(cat "$T/lc.calls")" "print gui/$U/$LABEL" "…print alone, no restart"
printf '{"ts": %s, "started": 1, "stopped": "signal 15"}\n' "$(date +%s)" > "$MEMO_STATE_DIR/lookout-watch.json"
: > "$T/lc.calls"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "a stopped watch heartbeat older than keel: not kickstarted in a loop"
python3 -c 'import sys; open(sys.argv[1], "wb").write(b"\xff[" * 2500)' "$MEMO_STATE_DIR/lookout-watch.json"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1); check "$?" 0 "a torn or deeply nested heartbeat file: ensure stays safe"
printf '{"ts": %s, "started": 1, "stopped": null}\n' "$(date +%s)" > "$MEMO_STATE_DIR/lookout-watch.json"
: > "$T/realrec.calls"
out=$(real python3 "$K/lib/watchjob.py" ensure 2>&1); check "$?" 1 "a stale watch restart refused by jobguard: exit 1"
check "$(cat "$T/realrec.calls")" "" "…the real launcher's word never run"
: > "$T/lc.calls"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1); check "$?" 0 "a live watch started before keel changed on disk: exit 0"
check "$out" "watch job: restarted ($LABEL): its code updated since it started" "…restarted by ensure on the next poll"
check "$(cat "$T/lc.calls")" "print gui/$U/$LABEL
kill SIGTERM gui/$U/$LABEL
print gui/$U/$LABEL
kickstart gui/$U/$LABEL" "…a TERM, so the watch hands over, then a start: never kickstart -k, which SIGKILLs"
: > "$T/lc.calls"
out=$(STUB_TERM=again python3 "$K/lib/watchjob.py" ensure 2>&1); rm -f "$LC/pid"
check "$out" "watch job: restarted ($LABEL): its code updated since it started" "a watch launchd started again by itself: restarted"
check "$(cat "$T/lc.calls")" "print gui/$U/$LABEL
kill SIGTERM gui/$U/$LABEL
print gui/$U/$LABEL" "…a new pid: no second start"
: > "$T/lc.calls"
out=$(STUB_TERM=ignored KEEL_WATCH_TERM_WAIT=0 python3 "$K/lib/watchjob.py" ensure 2>&1); check "$?" 0 "a watch that outlives the wait: exit 0"
check "$(tail -1 "$T/lc.calls")" "kickstart -k gui/$U/$LABEL" "…killed and started, never left on the old code"
rm -f "$MEMO_STATE_DIR/lookout-watch.json"
rm -f "$LC/loaded" "$LC/running"; : > "$T/lc.calls"   # a job gone from the launcher (a logout, a bootout by hand)
printf '{"ts": %s}\n' "$(date +%s)" > "$MEMO_STATE_DIR/lookout-at"   # the pass not due: ensure runs, the pass returns
out=$("$B/keel" lookout --if-due 2>&1); check "$?" 0 "the --if-due pass with the job unloaded: exit 0"
check "$out" "watch job: loaded ($LABEL)" "…loads it again, the pass itself not due"
check "$(cat "$T/lc.calls")" "print gui/$U/$LABEL
print gui/$U/$LABEL
bootstrap gui/$U $PL" "…print, then load's own print and bootstrap"
rm -f "$PL"; : > "$T/lc.calls"   # a host armed before the job existed
out=$("$B/keel" lookout --if-due 2>&1)
check "$out" "watch job: written and loaded ($LABEL), alive while $ARMED exists" "the --if-due pass with no plist: written and loaded"
check "$([ -f "$PL" ] && echo y)" y "…the plist written"
python3 - "$PL" <<'PY'
import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb")); p["ProgramArguments"][1] = "/gone/checkout/modules/keel/bin/keel"
plistlib.dump(p, open(sys.argv[1], "wb"))
PY
: > "$T/lc.calls"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$(echo "$out" | cut -d: -f1-2)" "watch job: rewritten and reloaded" "a job of a moved checkout's keel: rewritten and reloaded"
check "$(pl 'p["ProgramArguments"][1] != "/gone/checkout/modules/keel/bin/keel"')" True "…its program this checkout's keel again"
echo "  the off switch: the config key keel/watch-auto (helm's poll carries REGATTA_CONFIG, not the shell's variables)"
sh "$K/install.sh" --remove > "$T/out" 2>&1
has "$T/out" "keel: the lookout is armed, so its next pass writes the job again" "--remove on an armed host: says the next pass writes it again"
mkdir -p "$(cfg_own keel)"; printf 'off\n' > "$(cfg_own keel/watch-auto)"; : > "$T/lc.calls"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "keel/watch-auto off: ensure does nothing, KEEL_WATCH_AUTO=1 too"
check "$([ -f "$PL" ] && echo y)" "" "…no plist"
check "$(wc -c < "$T/lc.calls" | tr -d ' ')" 0 "…no launcher call"
sh "$K/install.sh" --remove > "$T/out" 2>&1
lacks "$T/out" "next pass writes the job again" "--remove with the key off: no such notice"
rm -f "$(cfg_own keel/watch-auto)"
out=$(KEEL_WATCH_AUTO=off python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "KEEL_WATCH_AUTO=off reads as 0"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: written and loaded ($LABEL), alive while $ARMED exists" "the key gone: written and loaded again"
python3 - "$PL" <<'PY2'
import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb")); p["ProgramArguments"][1] = "/gone/checkout/modules/keel/bin/keel"
p["EnvironmentVariables"]["SPACESHEEP_CONFIG_DIR"] = "/kept/spacesheep"
plistlib.dump(p, open(sys.argv[1], "wb"))
PY2
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$(echo "$out" | cut -d: -f1-2)" "watch job: rewritten and reloaded" "a moved job rewritten by a caller without SPACESHEEP_CONFIG_DIR…"
check "$(pl 'p["EnvironmentVariables"].get("SPACESHEEP_CONFIG_DIR")')" "/kept/spacesheep" "…keeps the old job's carried variable"
python3 - "$PL" <<'PY3'
import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb")); p["ProgramArguments"][1] = "/gone/checkout/modules/keel/bin/keel"
plistlib.dump(p, open(sys.argv[1], "wb"))
PY3
: > "$T/realrec.calls"
out=$(real python3 "$K/lib/watchjob.py" ensure 2>&1); check "$?" 1 "a moved job's rewrite that jobguard refuses: exit 1"
case "$out" in *"not loaded, the old job kept"*) r=kept ;; *) r="$out" ;; esac
check "$r" kept "…says the old job is kept"
check "$(pl 'p["ProgramArguments"][1]')" "/gone/checkout/modules/keel/bin/keel" "…the old plist's bytes back, so the next pass tries again"
check "$(wc -c < "$T/realrec.calls" | tr -d ' ')" 0 "…the real launcher's word never run"
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$(echo "$out" | cut -d: -f1-2)" "watch job: rewritten and reloaded" "…the next pass rewrites it"
rm -f "$PL"; mkdir -p "$T/moved-home/.local/state/memo"; : > "$T/moved-home/.local/state/memo/lookout-armed"; : > "$T/lc.calls"
out=$(env -u MEMO_STATE_DIR -u KEEL_WATCH_LAUNCH_DIR -u KEEL_WATCH_AUTO HOME="$T/moved-home" python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "a moved HOME with no stand-in variable: ensure writes nothing"
check "$(wc -c < "$T/lc.calls" | tr -d ' ')" 0 "…no launcher call"
# Library/LaunchAgents alone: on a Mac the Command Line Tools Python writes its bytecode cache under the
# moved HOME's Library/Caches/com.apple.python when PYTHONPYCACHEPREFIX is unset (issue [watchjob-moved-home]).
check "$([ -e "$T/moved-home/Library/LaunchAgents" ] && echo y)" "" "…no plist under the moved HOME"
rm -f "$PL"; mkdir -p "$(cfg_own keel/watch-auto)"; : > "$T/lc.calls"   # a key there that cannot be read as a file
out=$(python3 "$K/lib/watchjob.py" ensure 2>&1)
check "$out" "watch job: nothing to do (not armed, already loaded, or not on the real paths)" "an unreadable keel/watch-auto: ensure writes nothing (an off may be in it)"
check "$(wc -c < "$T/lc.calls" | tr -d ' ')" 0 "…no launcher call"
rmdir "$(cfg_own keel/watch-auto)"
printf '{"ts": %s}\n' "$(date +%s)" > "$MEMO_STATE_DIR/lookout-at"; : > "$T/lc.calls"
"$B/keel" lookout --dry-run --if-due > "$T/out" 2>&1
lacks "$T/out" "watch job:" "a --dry-run --if-due pass: no watch job line"
check "$([ -f "$PL" ] && echo y)" "" "…no plist written"
check "$(wc -c < "$T/lc.calls" | tr -d ' ')" 0 "…no launcher call"
python3 "$K/lib/watchjob.py" ensure > /dev/null 2>&1
"$B/keel" lookout --disarm > /dev/null 2>&1; : > "$T/lc.calls"
out=$("$B/keel" lookout --if-due 2>&1)
check "$out" "" "a disarmed host's --if-due: nothing, no job written or loaded"
check "$(wc -c < "$T/lc.calls" | tr -d ' ')" 0 "…no launcher call"
out=$(MEMO_STATE_DIR="$T/other2" KEEL_WATCH_AUTO=1 "$B/keel" lookout --arm 2>&1)
check "$(echo "$out" | tail -1)" "watch job: the installed one ($PL) watches another armed file; left alone" "an arm of another state dir leaves an installed job alone, ensure too"
MEMO_STATE_DIR="$T/other2" "$B/keel" lookout --disarm > /dev/null 2>&1
unset KEEL_WATCH_AUTO
sh "$K/install.sh" --remove > /dev/null 2>&1

echo "a Linux node: wharf-runs' systemd-launchctl over a stand-in systemctl"
unset KEEL_WATCH_LAUNCHCTL; export KEEL_WATCH_OS=Linux
SD="$T/sd"; UN="$T/units"; mkdir -p "$SD"
cat > "$T/stub/sd.py" <<'PY'
import sys
from pathlib import Path
sd, un, calls, me, a = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], [x for x in sys.argv[5:] if x != "--user"]
open(calls, "a").write("%s %s\n" % (me, " ".join(a)))
if me == "systemd-run":
    sys.exit("stub: a standing job never takes a transient unit")
verb, units = a[0], [x for x in a[1:] if not x.startswith("-") and x not in ("Id", "LoadState", "ActiveState", "MainPID")]
act = lambda u: sd / (u + ".active")
if verb == "show":
    print("\n\n".join("Id=%s\nLoadState=%s\nActiveState=%s\nMainPID=%s" % (u, "loaded" if (un / u).exists() else "not-found",
          "active" if act(u).exists() else "inactive", "77" if act(u).exists() else "0") for u in units))
elif verb in ("start", "restart"):
    [act(u).write_text("") for u in units]
elif verb == "stop":
    [act(u).unlink(missing_ok=True) for u in units]
PY
printf '#!/bin/sh\nexec python3 "%s" "%s" "%s" "%s" systemctl "$@"\n' "$T/stub/sd.py" "$SD" "$UN" "$T/sd.calls" > "$T/stub/systemctl"
printf '#!/bin/sh\nexec python3 "%s" "%s" "%s" "%s" systemd-run "$@"\n' "$T/stub/sd.py" "$SD" "$UN" "$T/sd.calls" > "$T/stub/systemd-run"
chmod +x "$T/stub/systemctl" "$T/stub/systemd-run"
export SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/stub/systemctl" SYSTEMD_LAUNCHCTL_RUN="$T/stub/systemd-run" SYSTEMD_LAUNCHCTL_UNITS="$UN"
sh "$K/install.sh" --schedule > "$T/out" 2>&1; check "$?" 0 "--schedule: exit 0 (the launcher found: wharf-runs' systemd-launchctl)"
SV="$UN/$LABEL.service"
has "$SV" 'ExecStart="/usr/bin/python3"' "a user unit running the watch"
has "$SV" '"lookout" "watch"' "…keel lookout watch"
has "$SV" "Restart=always" "…restarted always (R1)"
has "$SV" "RestartSec=60" "…a minute apart"
has "$SV" 'ExecCondition="/usr/bin/test" "-e" "'"$ARMED"'"' "…only while the armed file exists, tested on every restart"
has "$SV" "WantedBy=default.target" "…enabled: started at boot"
has "$T/sd.calls" "systemctl enable $LABEL.service" "the service enabled"
lacks "$T/sd.calls" "systemd-run" "never a transient unit"
sh "$K/install.sh" --check > "$T/out" 2>&1
has "$T/out" "watch job:    running ($LABEL, alive while the lookout is armed)" "--check: running"
: > "$T/sd.calls"
out=$("$B/keel" lookout --arm 2>&1)
check "$(echo "$out" | tail -1)" "watch job: started ($LABEL)" "--arm: the loaded unit started (systemd never starts one when a path appears)"
has "$T/sd.calls" "systemctl start --no-block $LABEL.service" "…through kickstart's start"
printf '{"ts": %s, "started": 1, "stopped": null}\n' "$(date +%s)" > "$MEMO_STATE_DIR/lookout-watch.json"
: > "$T/sd.calls"
out=$(KEEL_WATCH_AUTO=1 python3 "$K/lib/watchjob.py" ensure 2>&1); rm -f "$MEMO_STATE_DIR/lookout-watch.json"
check "$out" "watch job: restarted ($LABEL): its code updated since it started" "a watch older than keel on disk: restarted here too"
has "$T/sd.calls" "systemctl restart" "…by systemctl's restart, a TERM of its own"
: > "$T/sd.calls"
out=$("$B/keel" lookout --disarm 2>&1)
check "$(echo "$out" | tail -1)" "watch job: unloaded ($LABEL)" "--disarm: unloaded"
has "$T/sd.calls" "systemctl disable $LABEL.service" "…the service disabled"
has "$T/sd.calls" "systemctl stop $LABEL.timer $LABEL.service" "…and stopped"
check "$([ -f "$SV" ] && echo unit)$([ -f "$PL" ] && echo plist)" plist "…its unit file gone, the plist kept"
: > "$T/sd.calls"
out=$("$B/keel" lookout --arm 2>&1)
check "$(echo "$out" | tail -1)" "watch job: loaded ($LABEL)" "--arm again: the plist loaded as the unit once more"
has "$SV" "Restart=always" "…the unit written again"
has "$T/sd.calls" "systemctl start --no-block $LABEL.service" "…and started"
"$B/keel" lookout --disarm > /dev/null 2>&1
out=$(env -u SYSTEMD_LAUNCHCTL_SYSTEMCTL PATH="$RR:$PATH" "$B/keel" lookout --arm 2>&1 >/dev/null)
case "$out" in *"watch job: refused: "*) r=refused ;; *) r="$out" ;; esac
check "$r" refused "the real systemctl with a plist outside the real LaunchAgents: refused by jobguard"
check "$(cat "$T/realrec.calls")" "" "…the real systemctl's word never run"
"$B/keel" lookout --disarm > /dev/null 2>&1
sh "$K/install.sh" --remove > /dev/null 2>&1
check "$([ -f "$PL" ] && echo plist)$([ -f "$SV" ] && echo unit)" "" "--remove: the plist and the unit gone"

echo "ship-priority S4: the standing job carries no agent or unattended marker past dispatch-queue's page door"
plist_clean=$(python3 - "$K/lib/watchjob.py" "$K/../wharf-runs/bin/dispatch-queue" <<'PY'
import os, plistlib, subprocess, sys
wj, dq = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.dirname(os.path.dirname(wj)) + "/../regatta/hooks")
import common
q = common.load_source("dq_watch_job", dq)
bad = tuple(q.SESSION_VARS) + tuple(q.PAGE_AGENT_VARS) + ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "WEEKLY_RUN", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")
env = dict(os.environ, **{k: "1" for k in bad})
out = subprocess.check_output([sys.executable, wj, "plist"], env=env)
ev = plistlib.loads(out).get("EnvironmentVariables") or {}
leaked = sorted(k for k in bad if k in ev)
print("clean" if not leaked else "leaked:" + ",".join(leaked))
PY
)
check "$plist_clean" clean "the standing job's plist drops every agent and unattended variable (passes --by page's door)"

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }

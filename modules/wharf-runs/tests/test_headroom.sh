#!/usr/bin/env bash
# Tests for bin/headroom — the per-host limits, the judgement, and both readers: macOS's live (on a
# Mac) and Linux's from a stand-in /proc. Scratch HOME and config dir; nothing outside them is written.
#   bash modules/wharf-runs/tests/test_headroom.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset HEADROOM_SAMPLE HEADROOM_HOST HEADROOM_OS HEADROOM_PROC HEADROOM_PMSET HEADROOM_DISK DISPATCH_HOST
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
unset HEADROOM_SAMPLE   # the fixture's calm reading is for the other suites; these cases set their own
export HOME="$T/home"; mkdir -p "$HOME"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if printf '%s' "$1" | grep -qF -- "$2"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2] in [$1]"; fails=$((fails+1)); fi; }
hr() { "$B/headroom" "$@" 2>&1; }

echo "== limits: none set is the neutral default"
out=$(HEADROOM_HOST=a HEADROOM_SAMPLE="50 3 10" hr); check "$?" "0" "room under the default"
has "$out" "default (no wharf-runs/headroom)" "  naming where the limits came from"
out=$(HEADROOM_HOST=a HEADROOM_SAMPLE="9 0 0" hr); check "$?" "3" "under the default's 10 % free: no room (exit 3, never Python's own 1)"
has "$out" "no room: 9 % free, under 10 %" "  saying which"
out=$(HEADROOM_HOST=a HEADROOM_SAMPLE="50 99 0" hr); check "$?" "0" "the default has no swap rule"

echo "== limits: per host, then *, then the default"
mkdir -p "$T/config/wharf-runs"
printf '%s\n' "Busy :avail=5, swap = 12,rate=60" "calm:avail=25,swap=6,rate=15" "*:avail=15" > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=busy HEADROOM_SAMPLE="8 11 50" hr); check "$?" "0" "a host loaded to its own line still has room (its name and rules read past case and spaces)"
has "$out" "wharf-runs/headroom busy:" "  read from its own line"
out=$(HEADROOM_HOST=calm HEADROOM_SAMPLE="8 11 50" hr); check "$?" "3" "the same reading on a stricter host: no room"
has "$out" "8 % free, under 25 %; 11 GB swap, over 6 GB; 50 MB/s swapping, over 15 MB/s" "  every rule it breaks, in order"
out=$(HEADROOM_HOST=other HEADROOM_SAMPLE="14 40 900" hr); check "$?" "3" "a host without a line takes *:"
has "$out" "wharf-runs/headroom *:" "  saying so"
out=$(HEADROOM_HOST=other HEADROOM_SAMPLE="16 40 900" hr); check "$?" "0" "  and only the rules * names"
echo "== --floor: the force's line (dispatch-queue S4, D2-A)"
printf '%s\n' "calm:avail=25,swap=6,rate=15" "bare:rate=15" > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=calm HEADROOM_SAMPLE="7 1 2" hr --floor 5); check "$?" "0" "7 % free passes the force's 5 % floor where the host's line asks 25 %"
has "$out" "floor 5 %" "  saying the floor read it"
out=$(HEADROOM_HOST=calm HEADROOM_SAMPLE="4 1 2" hr --floor 5); check "$?" "3" "under the floor: no room, force or not"
out=$(HEADROOM_HOST=calm HEADROOM_SAMPLE="50 9 2" hr --floor 5); check "$?" "3" "  the swap rule kept"
out=$(HEADROOM_HOST=calm HEADROOM_SAMPLE="50 1 40" hr --floor 5); check "$?" "3" "  the rate rule kept: a force run never passes a host that swaps"
out=$(HEADROOM_HOST=bare HEADROOM_SAMPLE="2 1 2" hr --floor 5); check "$?" "0" "a line with no avail rule gains none: the floor only lowers a limit"
out=$(HEADROOM_HOST=calm HEADROOM_SAMPLE="7 1 2" hr --floor 500); check "$?" "2" "a floor that is no percentage is no reading"
printf '%s\n' "busy:avail=5,swp=12" > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=busy HEADROOM_SAMPLE="50 0 0" hr); check "$?" "2" "a rule it cannot read is no reading, never a dropped rule"
has "$out" "unknown rule 'swp'" "  naming it"
printf '%s\n' "busy avail=5" > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=busy HEADROOM_SAMPLE="50 0 0" hr); check "$?" "2" "a line without <host>: is no reading, never skipped"
printf '\377\n' > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=busy HEADROOM_SAMPLE="50 0 0" hr); check "$?" "2" "a file it cannot read is no reading, never the default"
has "$out" "not UTF-8" "  saying why"
printf '%s\n' "elsewhere:avail=90" > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=busy HEADROOM_SAMPLE="50 0 0" hr); check "$?" "0" "a file without this host or *: the default"
rm "$T/config/wharf-runs/headroom"

echo "== a builder user's row takes its host's line (memory-refusal-silent)"
printf '%s\n' "calm:avail=25,rate=10" "own-gpt:avail=7" "own:avail=25" "*:avail=15,rate=30" > "$T/config/wharf-runs/headroom"
lim() { HEADROOM_HOST="$1" "$B/headroom" limits 2>/dev/null; }
check "$(lim calm-gpt)" "avail=25,rate=10" "no line of its own: its host's, before *:"
check "$(lim own-gpt)" "avail=7" "  its own line still wins"
check "$(lim else-gpt)" "avail=15,rate=30" "  a host with no line either: *:"
# its config holds no copy: the line is the owner's publication in the slot share, written by the owner's own dispatch-rc
SH="$T/share"; me=$(id -un); mkdir -p "$SH/$me"; chmod 700 "$SH/$me"
printf '%s\n' "$SH" > "$T/config/wharf-runs/slot-share"
cat > "$T/publish.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
os.environ["DISPATCH_HOST"] = "calm"
ld = importlib.machinery.SourceFileLoader("rc", sys.argv[1] + "/dispatch-rc")
rc = importlib.util.module_from_spec(importlib.util.spec_from_loader("rc", ld))
ld.exec_module(rc)
sys.exit(0 if rc.publish_slots(runs=[], held=0) else 1)
PY
python3 "$T/publish.py" "$B"; check "$?" "0" "the owner publishes its slots"
pub() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("headroom"))' "$SH/$me/runs.json"; }
check "$(pub)" "avail=25.0,rate=10.0" "  its own headroom line among them"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["host"])' "$SH/$me/runs.json")" "calm" "  and its host's name"
rm "$T/config/wharf-runs/headroom"
check "$(lim calm-gpt)" "avail=10,rate=50" "no builder here: the publication is not read"
printf '{"owner": "%s"}\n' "$me" > "$T/config/wharf-runs/builder-source"
check "$(lim calm-gpt)" "avail=25,rate=10" "a builder with no headroom file reads its host's published line"
check "$(lim custom)" "avail=25,rate=10" "  under a custom row name too"
printf '%s\n' "calm-gpt:avail=7" "*:avail=15" > "$T/config/wharf-runs/headroom"
check "$(lim calm-gpt)" "avail=7" "  its own line wins over it"
check "$(lim calm-agy)" "avail=25,rate=10" "  and it over *:"
printf '%s\n' "calm:" "*:avail=15" > "$T/config/wharf-runs/headroom"
mv "$T/config/wharf-runs/builder-source" "$T/bsource"; python3 "$T/publish.py" "$B"; mv "$T/bsource" "$T/config/wharf-runs/builder-source"   # as the owner
check "$(pub)" "" "a host line with no rules is published as one"
rm "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=calm-gpt HEADROOM_SAMPLE="1 99 900" hr); check "$?" "0" "  and its builder takes it: no rule, never the default"
printf '%s\n' "*:avail=15" > "$T/config/wharf-runs/headroom"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["at"]=1; json.dump(d, open(p, "w"))' "$SH/$me/runs.json"
check "$(lim calm-agy)" "avail=15" "  a stale publication is no line"
rm "$T/config/wharf-runs/headroom" "$T/config/wharf-runs/builder-source" "$T/config/wharf-runs/slot-share"

echo "== battery: a floor on battery power alone (a stand-in pmset; the fixture's laptop is \`laptop\`)"
printf '#!/bin/sh\ncat "%s"\n' "$T/pmset.out" > "$T/pmset"; printf '#!/bin/sh\nexit 1\n' > "$T/broken"; chmod +x "$T/pmset" "$T/broken"
batt() { printf "Now drawing from '%s'\n -InternalBattery-0 (id=4)\t%s%%; %s; 1:20 remaining present: true\n" "$1" "$2" "$3" > "$T/pmset.out"; }
bt() { HEADROOM_HOST="${H:-desk}" HEADROOM_PMSET="$T/pmset" HEADROOM_SAMPLE="60 0 0" hr "$@"; }
batt "Battery Power" 25 discharging; out=$(bt); check "$?" "3" "25 % charge on battery power: no room"
has "$out" "no room: 25 % charge on battery power, under 30 %" "  naming the battery and its floor"
out=$(bt --floor 5); check "$?" "3" "  a force start meets it too"
batt "Battery Power" 30 discharging; out=$(bt); check "$?" "0" "at the floor: room"
has "$out" "on battery power at 30 %" "  the room line says it"
batt "AC Power" 25 charging; out=$(bt); check "$?" "0" "the same 25 % plugged in: room"
batt "AC Power" 1 charging; out=$(bt); check "$?" "0" "  and at 1 %"
printf "Now drawing from 'AC Power'\n" > "$T/pmset.out"; out=$(bt); check "$?" "0" "a host with no battery: room"
printf "Now drawing from 'UPS Power'\n -UPS (id=9)\t10%%; discharging present: true\n" > "$T/pmset.out"; out=$(bt); check "$?" "0" "  and one on a UPS"
printf 'nonsense\n' > "$T/pmset.out"; out=$(bt); check "$?" "0" "a pmset that says something else refuses nothing"
has "$out" "battery unreadable here" "  and the line says so"
batt "Battery Power" 25 discharging
out=$(HEADROOM_HOST=desk HEADROOM_PMSET="$T/broken" HEADROOM_SAMPLE="60 0 0" hr); check "$?" "0" "  nor one that fails"
out=$(HEADROOM_HOST=desk HEADROOM_SAMPLE="60 0 0" hr --json --no-log)
check "$(printf '%s' "$out" | python3 -c 'import json,sys; print(sorted(json.load(sys.stdin)["sample"]))')" "['avail', 'rate', 'swap']" \
  "the suites' calm three numbers read neither this host's battery nor its disk"

echo "== swap in use: a share of the swap space, on a laptop alone unless a line says so"
out=$(HEADROOM_HOST=laptop HEADROOM_SAMPLE="60 9 0 85" hr); check "$?" "3" "85 % of swap in use on the laptop: no room"
has "$out" "no room: 85 % of swap in use, over 80 %" "  naming the share and its limit"
out=$(HEADROOM_HOST=laptop-codex HEADROOM_SAMPLE="60 9 0 85" hr); check "$?" "3" "  the same for a builder user on it"
out=$(HEADROOM_HOST=laptop HEADROOM_SAMPLE="60 9 0 80" hr); check "$?" "0" "80 %: room"
# a builder user's config dir as builder-host makes it: the laptop's name is there only while KEYS copies it
if [ -f "$B/builder-host" ]; then   # not public: the published tree has none
mkdir -p "$T/builder/regatta"; cp "$T/config/home" "$T/builder/home"
! "$B/builder-host" keys | grep -q '^regatta/laptop .*copy' || echo travelbook > "$T/builder/regatta/laptop"
out=$(REGATTA_CONFIG="$T/builder" HEADROOM_HOST=travelbook-agy HEADROOM_SAMPLE="60 9 0 85" hr); check "$?" "3" "  and on a laptop of another name, by the config builder-host copies"
else echo "  SKIP   a laptop of another name, by the config builder-host copies (builder-host is not in this tree)"; fi
out=$(HEADROOM_HOST=desk HEADROOM_SAMPLE="60 9 0 99" hr); check "$?" "0" "99 % on a host that is no laptop: room (macOS swap is sticky)"

echo "== macOS memory compressor: a maximum even on a line written before segments"
printf '%s\n' "old:avail=5" "custom:segments=75" "bad:segments=101" > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=old HEADROOM_SAMPLE="60 0 0 0 69" hr); check "$?" "0" "under 70 %: room"
has "$out" "69 % of the memory compressor in use" "  the room line shows the reading"
out=$(HEADROOM_HOST=old HEADROOM_SAMPLE="60 0 0 0 70" hr); check "$?" "0" "at 70 %: room"
out=$(HEADROOM_HOST=old HEADROOM_SAMPLE="60 0 0 0 72" hr); check "$?" "3" "over 70 %: no room"
has "$out" "no room: 72 % of the memory compressor in use, over 70 %" "  naming the share and its limit"
python3 - "$B" "$out" <<'PY'
import runpy, sys, time
queue = runpy.run_path(sys.argv[1] + "/dispatch-queue")
assert queue["room_word"](sys.argv[2]) == "memory"
assert queue["memory_run"]("old", time.time())[-1]["held"] == ["segments"]
PY
check "$?" "0" "the queue reads the refusal and its log row as memory"
out=$(HEADROOM_HOST=custom HEADROOM_SAMPLE="60 0 0 0 72" hr); check "$?" "0" "a line can raise the limit"
out=$(HEADROOM_HOST=custom HEADROOM_SAMPLE="60 0 0 0 76" hr --floor 5); check "$?" "3" "a force start still meets it"
has "$out" "over 75 %" "  the line's own maximum"
check "$(lim custom)" "segments=75" "the trial read prints the new word"
printf '%s\n' "precise:avail=10.123456789,rate=50.123456789,segments=75.12345" >> "$(cfg_own wharf-runs/headroom)"
check "$(lim precise)" "avail=10.1235,rate=50.1235,segments=75.12345" \
  "the trial read round-trips a precise compressor limit and keeps other fields' formatting"
out=$(HEADROOM_HOST=bad HEADROOM_SAMPLE="60 0 0" hr); check "$?" "2" "a segments limit over 100 % is invalid"
rm "$T/config/wharf-runs/headroom"

echo "== disk: a floor on every host"
out=$(HEADROOM_HOST=desk HEADROOM_SAMPLE="60 0 0" HEADROOM_DISK=19 hr); check "$?" "3" "19 GB free: no room, though memory has it"
has "$out" "no room: 19 GB free on disk, under 20 GB" "  naming the disk and its floor"
out=$(HEADROOM_HOST=desk HEADROOM_SAMPLE="60 0 0" HEADROOM_DISK=20 hr); check "$?" "0" "20 GB free: room"
out=$(HEADROOM_HOST=desk HEADROOM_SAMPLE="60 0 0" HEADROOM_DISK=x hr); check "$?" "0" "a disk that does not read refuses nothing"
has "$out" "disk unreadable here" "  and the line says so"
out=$(HEADROOM_HOST=laptop HEADROOM_PMSET="$T/pmset" HEADROOM_SAMPLE="5 9 0 85" HEADROOM_DISK=1 hr); check "$?" "3" "every limit passed at once"
has "$out" "25 % charge on battery power, under 30 %; 5 % free, under 10 %; 85 % of swap in use, over 80 %; 1 GB free on disk, under 20 GB" "  each one named"
check "$(HEADROOM_HOST=laptop HEADROOM_PMSET="$T/pmset" HEADROOM_SAMPLE="60 9 0 85" HEADROOM_DISK=1 "$B/headroom" --json --no-log | python3 -c 'import json,sys; print(json.load(sys.stdin)["held"])')" \
  "['battery', 'swapuse', 'disk']" "  the row names each rule that held (dispatch-queue's memory alarm reads it)"
mkdir -p "$T/noproc"
out=$(HEADROOM_OS=Linux HEADROOM_PROC="$T/noproc" HEADROOM_HOST=desk HEADROOM_DISK=19 hr); check "$?" "3" "a memory that does not read never hides a full disk"
has "$out" "19 GB free on disk, under 20 GB; memory unreadable here" "  both said"
out=$(HEADROOM_OS=Linux HEADROOM_PROC="$T/noproc" HEADROOM_HOST=desk HEADROOM_DISK=50 hr); check "$?" "2" "  and with room on the disk it is no reading, as before"
out=$(HEADROOM_HOST=desk HEADROOM_SAMPLE="5 0 0" HEADROOM_DISK=x HEADROOM_PMSET="$T/broken" hr); check "$?" "3" "a disk and a battery that do not read never hide the memory"

echo "== a line's own battery=, swapuse= and disk="
printf '%s\n' "off:avail=5,battery=0,swapuse=100,disk=0" "strict:battery=40,swapuse=50,disk=60" "old:avail=5" > "$T/config/wharf-runs/headroom"
all() { HEADROOM_PMSET="$T/pmset" HEADROOM_SAMPLE="$1" HEADROOM_DISK="$2" hr; }
batt "Battery Power" 1 discharging
out=$(HEADROOM_HOST=off all "60 9 0 99" 0.5); check "$?" "0" "battery=0, swapuse=100 and disk=0 turn all three off"
batt "Battery Power" 35 discharging
out=$(HEADROOM_HOST=strict all "60 9 0 60" 59); check "$?" "3" "a line's own values stand over the defaults"
has "$out" "under 40 %; 60 % of swap in use, over 50 %; 59 GB free on disk, under 60 GB" "  each of them"
out=$(HEADROOM_HOST=old HEADROOM_SAMPLE="60 0 0" HEADROOM_DISK=19 hr); check "$?" "3" "a line written for memory alone still has the disk floor"
check "$(HEADROOM_HOST=off "$B/headroom" limits 2>/dev/null) $(HEADROOM_HOST=old "$B/headroom" limits 2>/dev/null)" "avail=5,battery=0,swapuse=100,disk=0 avail=5" \
  "headroom limits prints the line's own words, never a default (regatta limit's trial read)"
check "$(HEADROOM_HOST=old HEADROOM_SAMPLE="60 0 0" "$B/headroom" --json --no-log | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["line"], sorted(r["limits"]))')" \
  "{'avail': 5.0} ['avail', 'battery', 'disk']" "  and --json names both: the line's words, and every limit judged"
printf '%s\n' "desk:battery=150" > "$T/config/wharf-runs/headroom"
out=$(HEADROOM_HOST=desk HEADROOM_SAMPLE="60 0 0" hr); check "$?" "2" "a battery floor over 100 % is no limit"
rm "$T/config/wharf-runs/headroom"

echo "== the log: one row per check, none with --no-log"
L="$HOME/Library/Logs/claude-weekly/headroom.jsonl"; n0=$(wc -l < "$L" | tr -d ' ')
HEADROOM_HOST=a HEADROOM_SAMPLE="9 1 2" "$B/headroom" >/dev/null
check "$(( $(wc -l < "$L") - n0 ))" "1" "a row per check"
check "$(tail -1 "$L" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r["host"], r["room"], r["sample"]["avail"])')" "a False 9.0" "  holding the host, the verdict and the sample"
HEADROOM_HOST=a HEADROOM_SAMPLE="9 1 2" "$B/headroom" --no-log >/dev/null
check "$(( $(wc -l < "$L") - n0 ))" "1" "  and none with --no-log"

echo "== Linux: /proc/meminfo and /proc/vmstat"
P="$T/proc"; mkdir -p "$P"
printf '%s\n' "MemTotal:       16000000 kB" "MemFree:          500000 kB" "MemAvailable:    2400000 kB" "SwapTotal:       4194304 kB" "SwapFree:        3145728 kB" "HugePages_Total:       0" > "$P/meminfo"
printf '%s\n' "nr_free_pages 125000" "pswpin 1000" "pswpout 2000" > "$P/vmstat"
out=$(HEADROOM_OS=Linux HEADROOM_PROC="$P" HEADROOM_HOST=vm "$B/headroom" --json --no-log)
check "$(printf '%s' "$out" | python3 -c 'import json,sys; r=json.load(sys.stdin); print("segments" in r["sample"], "segments" in r["limits"])')" "False False" \
  "Linux has no compressor reading or default"
check "$(printf '%s' "$out" | python3 -c 'import json,sys; s=json.load(sys.stdin)["sample"]; print(s["avail"], s["swap"], s["rate"], s["swapuse"], s["disk"] >= 0)')" "15.0 1.0 0.0 25.0 True" \
  "MemAvailable/MemTotal as % free, SwapTotal-SwapFree in GB and as a share, an idle swap rate, the GB free on HOME's volume"
# the counters move during the 2 s sample: a writer bumps them halfway
# the counters move during a 6 s sample: a writer bumps them 2 s in, well clear of start-up on a loaded Mac
( sleep 2; printf '%s\n' "nr_free_pages 125000" "pswpin 3560" "pswpout 2000" > "$P/vmstat" ) &
out=$(HEADROOM_SAMPLE_S=6 HEADROOM_OS=Linux HEADROOM_PROC="$P" HEADROOM_HOST=vm "$B/headroom" --json --no-log); wait
check "$(printf '%s' "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["sample"]["rate"])')" \
  "$(python3 -c 'import os; print(round(2560 * os.sysconf("SC_PAGE_SIZE") / 1024**2 / 6, 1))')" "  pages swapped in the sample, as MB/s at the host's page size"
printf '%s\n' "MemTotal:       16000000 kB" > "$P/meminfo"
HEADROOM_DISK=500 HEADROOM_OS=Linux HEADROOM_PROC="$P" HEADROOM_HOST=vm "$B/headroom" --no-log >/dev/null 2>&1; check "$?" "2" "  a meminfo without MemAvailable: no reading (exit 2)"
printf '%s\n' "MemTotal:              0 kB" "MemAvailable:          0 kB" > "$P/meminfo"
HEADROOM_DISK=500 HEADROOM_OS=Linux HEADROOM_PROC="$P" HEADROOM_HOST=vm "$B/headroom" --no-log >/dev/null 2>&1; check "$?" "2" "  a crash inside the reading (MemTotal 0): no reading, never a refusal (review, 2026-10-22)"

echo "== macOS: the compressor counters are optional"
mkdir "$T/mac"
cat > "$T/mac/sysctl" <<'SH'
#!/bin/sh
case "$*" in
  "-n kern.memorystatus_level") echo "${FREE:-60}" ;;
  "vm.swapusage") echo "vm.swapusage: total = 1024.00M used = 0.00M" ;;
  "-n vm.compressor.segment.total vm.compressor.segment.limit")
    [ -n "$TOTAL" ] && [ -n "$LIMIT" ] || exit 1
    printf '%s\n' "$TOTAL" "$LIMIT" ;;
  *) exit 1 ;;
esac
SH
printf '#!/bin/sh\necho "page size of 4096 bytes"\necho "Swapins: 0"\necho "Swapouts: 0"\n' > "$T/mac/vm_stat"
chmod +x "$T/mac/sysctl" "$T/mac/vm_stat"
mac() {
  PATH="$T/mac:$PATH" HEADROOM_OS=Darwin HEADROOM_HOST=desk HEADROOM_SAMPLE_S=0.01 HEADROOM_DISK=50 HEADROOM_PMSET="$T/pmset" \
    TOTAL="$1" LIMIT="$2" FREE="${3:-60}" hr
}
batt "AC Power" 100 charged
out=$(mac 5 7); check "$?" "3" "the Mac reader uses total divided by limit"
has "$out" "71.4 % of the memory compressor in use, over 70 %" "  rounded to one decimal"
out=$(mac 5 0); check "$?" "0" "a zero segment limit gives no reading"
out=$(mac bad 7); check "$?" "0" "a malformed total gives no reading"
out=$(mac 5 bad); check "$?" "0" "a malformed limit gives no reading"
out=$(mac "" 7); check "$?" "0" "a missing total refuses nothing"
has "$out" "0 % of swap in use, 50 GB free on disk" "  no compressor reading between swap and disk"
out=$(mac 5 "" 9); check "$?" "3" "a missing limit never hides another memory refusal"
has "$out" "9 % free, under 10 %" "  the original refusal"

printf 'desk:segments=75\n' > "$(cfg_own wharf-runs/headroom)"
PATH="$T/mac:$PATH" HEADROOM_OS=Darwin HEADROOM_HOST=desk HEADROOM_SAMPLE_S=0.01 HEADROOM_DISK=50 HEADROOM_PMSET="$T/pmset" \
  LIMIT=100 FREE=60 python3 - "$B/headroom" <<'PY'
import contextlib, io, json, os, runpy, subprocess, sys
from unittest.mock import patch

main = runpy.run_path(sys.argv[1])["main"]
run = subprocess.run
for fail_at in (1, 2):
    for used, expected in ((80, 3), (75, 2)):
        os.environ["TOTAL"] = str(used)
        calls = 0
        def timeout(cmd, **kwargs):
            global calls
            if cmd[0] == "vm_stat":
                calls += 1
                if calls == fail_at:
                    raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
            return run(cmd, **kwargs)
        with patch.object(subprocess, "run", timeout), contextlib.redirect_stdout(io.StringIO()) as output:
            code = main(["--json", "--no-log"])
        row = json.loads(output.getvalue())
        assert code == expected and row["sample"]["segments"] == used and "TimeoutExpired" in row["reason"], row
        if expected == 3:
            assert row["held"] == ["segments"] and "over 75 %" in row["reason"], row
        else:
            assert row["room"] is None, row
PY
check "$?" "0" "either swap sample timing out keeps an over-limit compressor refusal and otherwise exits 2"
rm -f "$(cfg_own wharf-runs/headroom)"

echo "== macOS: the live reading"
if [ "$(uname)" = Darwin ]; then
  out=$(HEADROOM_HOST=mac "$B/headroom" --json --no-log)
  check "$(printf '%s' "$out" | python3 -c 'import json,sys; r=json.load(sys.stdin); s=r["sample"]; print(r["room"] is not None and 0 <= s["avail"] <= 100 and s["swap"] >= 0 and s["rate"] >= 0 and 0 <= s.get("swapuse", 0) <= 100 and s["disk"] >= 0 and "unreadable" not in r["reason"])')" "True" \
    "kern.memorystatus_level, vm.swapusage, vm_stat's swap counters, pmset and the disk read as numbers in range"
else
  echo "  --   skipped: not macOS"
fi

[ "$fails" = 0 ] && echo "test_headroom: all passed" || echo "test_headroom: $fails FAILED"
[ "$fails" = 0 ]

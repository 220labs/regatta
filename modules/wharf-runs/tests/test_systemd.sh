#!/usr/bin/env bash
# Tests for the Linux launcher (dispatch-queue S7's Linux half, the linux-queue-node brief): bin/systemd-launchctl,
# launchctl's verbs over systemd's user manager, and the queue's two Linux roads through it — `jobs` installing
# the sweep as a user timer, a claim starting its job as a transient unit — plus the fleet fence a node keeps
# (wharf-runs/queue-repos, a confidential scope's repo, a torn registry). systemctl and systemd-run are stood in
# by one script that keeps each unit's state in files; no user manager, launchd job or network is touched, so
# the suite runs alike on a Mac and on Linux. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_systemd.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home"; HL="$HOME"/Library; mkdir -p "$HL/LaunchAgents"   # every home path through $HL or $PJ (the publish gate)
export ACCOUNTS_FILE="$T/no-accounts.json"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"

# The stand-in user manager: `systemd-run` and `systemctl --user` in one script, chosen by its name. A unit
# is loaded while $SD/<unit>.loaded exists (a transient one) or its file is in the unit folder; active while
# $SD/<unit>.active exists. Each call is one line in $T/sd.calls.
SD="$T/sd"; UN="$T/units"; mkdir -p "$SD" "$T/stub"
cat > "$T/stub/sdstub.py" <<'PY'
import os, sys
from pathlib import Path
sd, un, calls = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
me, a = sys.argv[4], sys.argv[5:]
with open(calls, "a") as f:
    f.write("%s %s\n" % (me, " ".join(a)))
def mark(u, kind, on=True):
    p = sd / ("%s.%s" % (u, kind))
    p.write_text("") if on else p.unlink(missing_ok=True)
def loaded(u):
    return (sd / (u + ".loaded")).exists() or (un / u).exists()
if me == "systemd-run":
    i = a.index("--unit")
    u = a[i + 1] + ".service"
    if loaded(u):
        print("Failed to start transient service unit: Unit %s was already loaded" % u, file=sys.stderr); sys.exit(1)
    if os.environ.get("STUB_RUN_RC"):
        sys.exit(int(os.environ["STUB_RUN_RC"]))
    flaky = sd / "flaky"   # that many calls fail as a busy bus does, whatever they carry
    left = int(flaky.read_text()) if flaky.exists() else 0
    if left:
        flaky.write_text(str(left - 1))
        print("Failed to start transient service unit: Connection timed out", file=sys.stderr); sys.exit(1)
    refuse = os.environ.get("STUB_REFUSE")   # a systemd that knows no such property
    for x in a[:a.index("--")]:
        if refuse and x.startswith(refuse + "="):
            print("Unknown assignment: %s" % x, file=sys.stderr); sys.exit(1)
    mark(u, "loaded"); mark(u, "active")
    sys.exit(0)
a = [x for x in a if x != "--user"]
verb, rest = a[0], [x for x in a[1:] if not x.startswith("-")]
if verb == "show" and "ControlGroup" in a:   # the manager's own cgroup
    print(os.environ.get("STUB_CGROUP") or "/user.slice/u"); sys.exit(0)
if verb == "show" and "--value" in a:   # `show UNIT -p SubState --value`: the one property, bare
    print(os.environ.get("STUB_SUBSTATE") or "running"); sys.exit(0)
if verb == "show":
    units = []
    for x in a[1:]:
        if x in ("-p",) or x.startswith("-"):
            continue
        if x in ("Id", "LoadState", "ActiveState", "MainPID"):
            continue
        units.append(x)
    blocks = []
    for u in units:
        st = (os.environ.get("STUB_ACTIVE") or "active") if (sd / (u + ".active")).exists() else "inactive"
        # systemd's own order, not the order asked: Id last on purpose
        blocks.append("MainPID=%s\nLoadState=%s\nActiveState=%s\nId=%s" % ("4242" if st == "active" and u.endswith(".service") else "0",
                      "loaded" if loaded(u) else "not-found", st, u))
    print("\n\n".join(blocks))
elif verb == "stop":
    for u in rest:
        mark(u, "active", False)
        if u.endswith(".service"):
            mark(u, "loaded", False)   # --collect: a transient unit goes once it stops
elif verb == "enable":
    for u in rest:
        mark(u, "active")
elif verb == "disable":
    for u in rest:
        mark(u, "active", False)
elif verb == "start" or verb == "restart":
    for u in rest:
        mark(u, "active")
elif verb in ("daemon-reload", "reset-failed", "clean"):
    pass
elif verb == "is-system-running":
    v = os.environ.get("STUB_MANAGER") or "running"
    print(v); sys.exit(0 if v == "running" else 1)
else:
    print("stub: unknown verb %s" % verb, file=sys.stderr); sys.exit(1)
PY
for n in systemd-run systemctl; do
  printf '#!/bin/sh\nexec python3 "%s" "%s" "%s" "%s" %s "$@"\n' "$T/stub/sdstub.py" "$SD" "$UN" "$T/sd.calls" "$n" > "$T/stub/$n"
  chmod +x "$T/stub/$n"
done
export SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/stub/systemctl" SYSTEMD_LAUNCHCTL_RUN="$T/stub/systemd-run" SYSTEMD_LAUNCHCTL_UNITS="$UN"
# a 64 GiB machine whose user manager holds the memory controller, whatever the suite's own host is
CG="$T/cgroup"; mkdir -p "$CG/user.slice/u" "$CG/user.slice/bare"
echo "cpu memory pids" > "$CG/user.slice/u/cgroup.controllers"; echo "cpu pids" > "$CG/user.slice/bare/cgroup.controllers"
echo "MemTotal:       67108864 kB" > "$T/meminfo"
export SYSTEMD_LAUNCHCTL_CGROUP="$CG" SYSTEMD_LAUNCHCTL_MEMINFO="$T/meminfo"
SL="$B/systemd-launchctl"; U=$(id -u)
mkplist() {   # <file> <python dict literal>
  python3 -c 'import plistlib, sys; plistlib.dump(eval(sys.argv[2]), open(sys.argv[1], "wb"))' "$1" "$2"
}

echo "systemd-launchctl: a RunAtLoad job is a transient unit"
mkplist "$T/once.plist" "{'Label': 'org.example.claude.dispatch.repo.t.q20261030120000', 'ProgramArguments': ['/x/dispatch', 'claude/laptop/2026-10-30-t', '--from-queue', 'fleet:repo--t'], 'EnvironmentVariables': {'DISPATCH_LOG': '$T/run.log', 'DISPATCH_LABEL': 'org.example.claude.dispatch.repo.t.q20261030120000'}, 'RunAtLoad': True, 'StandardOutPath': '$T/run.log', 'StandardErrorPath': '$T/run.log'}"
L1=org.example.claude.dispatch.repo.t.q20261030120000
"$SL" bootstrap "gui/$U" "$T/once.plist"; check "$?" 0 "  bootstrap: exit 0"
has "$T/sd.calls" "systemd-run --user --unit $L1 --collect --quiet --service-type=exec --expand-environment=no -p KillMode=process" "  systemd-run, collected once it exits, no \${VAR} expanded in its argv, its detached children left alone (KillMode=process)"
has "$T/sd.calls" "-p StandardOutput=append:$T/run.log -p StandardError=append:$T/run.log" "  the plist's log, appended"
has "$T/sd.calls" "--setenv=DISPATCH_LOG=$T/run.log" "  the plist's variables"
has "$T/sd.calls" "--setenv=XPC_SERVICE_NAME=$L1" "  and launchd's own: the job's label"
has "$T/sd.calls" "-- /x/dispatch claude/laptop/2026-10-30-t --from-queue fleet:repo--t" "  the plist's program, after --"
check "$(ls "$UN" 2>/dev/null | wc -l | tr -d ' ')" 0 "  no unit file for a transient job"
out=$("$SL" print "gui/$U/$L1"); check "$?" 0 "  print while it runs: exit 0"
check "$(echo "$out" | grep -c "$(printf '\tstate = running')")" 1 "  and launchd's running line (the line dispatch-queue's job_running reads)"
"$SL" bootstrap "gui/$U" "$T/once.plist" 2>"$T/err"; check "$?" 5 "  a second bootstrap while loaded: exit 5, as launchd's"
"$SL" bootout "gui/$U/$L1"; check "$?" 0 "  bootout: exit 0"
"$SL" print "gui/$U/$L1" >/dev/null 2>&1; check "$?" 113 "  print once gone: 113, launchd's not-found"
out=$("$SL" print "gui/$U/$L1" 2>&1); check "$(echo "$out" | grep -c "Could not find service")" 1 "  …in launchd's words"
out=$(SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/no-systemctl" "$SL" print "gui/$U/$L1" 2>&1); rc=$?
check "$rc:$(echo "$out" | grep -c "Could not find service"):$(echo "$out" | grep -c "did not answer")" "113:0:1" "  a systemctl that does not answer: never those words (dispatch-queue's job_read, stop_claim_job)"
"$SL" bootout "gui/$U/$L1" 2>/dev/null; check "$?" 3 "  bootout of nothing: 3, launchd's no-such-process"
# XPC_SERVICE_NAME set by hand kills any process on macOS (SIGTRAP, exit 133: libxpc takes it for a launchd
# job's), so the inside case runs off macOS only, where the shim sets it in every unit
if [ "$(uname)" != Darwin ]; then
  "$SL" bootstrap "gui/$U" "$T/once.plist"; : > "$T/sd.calls"
  XPC_SERVICE_NAME=$L1 "$SL" bootout "gui/$U/$L1"
  has "$T/sd.calls" "systemctl --user stop --no-block $L1.timer $L1.service" "  from inside the job (its cleanup): a stop that does not wait on its own caller"
else
  echo "  --   skipped on macOS: from inside the job (XPC_SERVICE_NAME is launchd's there)"
fi
: > "$T/sd.calls"
"$SL" bootstrap "gui/$U" "$T/once.plist" >/dev/null 2>&1; "$SL" bootout "gui/$U/$L1" >/dev/null 2>&1
has "$T/sd.calls" "systemctl --user stop $L1.timer $L1.service" "  from anywhere else: a stop that waits"
STUB_RUN_RC=1 "$SL" bootstrap "gui/$U" "$T/once.plist" 2>/dev/null; check "$?" 5 "  systemd-run refusing: bootstrap fails, as launchctl's does (the callers retry once, then refuse)"
"$SL" print "gui/$U/bad/label!" >/dev/null 2>&1; check "$([ $? -ne 0 ] && echo refused)" refused "  a label with no unit name's characters is refused"

echo "systemd-launchctl: a dispatched run's unit has its own memory cap (run-memory-cap)"
RL=org.example.claude.dispatch.repo.cap.q1
mkplist "$T/cap.plist" "{'Label': '$RL', 'ProgramArguments': ['/x/dispatch'], 'EnvironmentVariables': {'DISPATCH_LABEL': '$RL'}, 'RunAtLoad': True, 'StandardOutPath': '$T/cap.log', 'StandardErrorPath': '$T/cap.log'}"
CK="$(cfg_own wharf-runs/run-memory-cap)"; rm -f "$CK"
caprun() {   # [VAR=word…]: one bootstrap of the run, its log and the stub's calls fresh
  rm -f "$SD/$RL.service.loaded" "$SD/$RL.service.active"; : > "$T/sd.calls"; : > "$T/cap.log"
  env DISPATCH_HOST=laptop "$@" "$SL" bootstrap "gui/$U" "$T/cap.plist" 2> "$T/err"
}
caprun; check "$?" 0 "  bootstrap: exit 0"
has "$T/sd.calls" "-p MemoryMax=16384M -p OOMPolicy=continue -p ExecStopPost=-\"" "  a quarter of 64 GiB, the kernel's victim inside the run, the unit not stopped for it, the note at its end"
has "$T/sd.calls" "systemd-launchctl\" \"oom-note\"" "  …the note being this file's oom-note"
check "$(wc -c < "$T/cap.log" | tr -d ' ')" 0 "  a cap applied says nothing"
echo "MemTotal:       16384000 kB" > "$T/meminfo.small"
caprun SYSTEMD_LAUNCHCTL_MEMINFO="$T/meminfo.small"
has "$T/sd.calls" "-p MemoryMax=8192M " "  a small machine: never under 8 GiB"
printf '*:4G\nlaptop:2G\n' > "$CK"; caprun
has "$T/sd.calls" "-p MemoryMax=2048M " "  the host's own line over *:"
printf '*:4G\n' > "$CK"; caprun
has "$T/sd.calls" "-p MemoryMax=4096M " "  …else *:"
for w in off 0; do
  printf 'laptop:%s\n' "$w" > "$CK"; caprun
  hasnt "$T/sd.calls" "MemoryMax" "  $w: no cap"
  has "$T/sd.calls" "-p OOMPolicy=continue " "  …the unit still not stopped for a kill"
done
printf 'laptop:lots\n' > "$CK"; caprun; check "$?" 0 "  an unreadable value: the run starts"
has "$T/sd.calls" "-p MemoryMax=16384M " "  …with the default cap"
has "$T/cap.log" "run memory cap: wharf-runs/run-memory-cap did not read (ValueError: \`lots\` is no cap" "  …said in its log"
rm -f "$CK"
caprun STUB_CGROUP=/user.slice/bare; check "$?" 0 "  no memory controller: the run starts"
hasnt "$T/sd.calls" "OOMPolicy" "  …as before, no property of the cap's"
check "$(cat "$T/cap.log")" "run memory cap: none — the user manager has no memory controller; the run starts without one" "  …one line in its log"
caprun SYSTEMD_LAUNCHCTL_CGROUP="$T/no-cgroup2"; check "$?:$(grep -c 'no cgroup v2' "$T/cap.log")" "0:1" "  no cgroup v2: the same"
caprun STUB_CGROUP=unanswered; check "$?" 0 "  a manager that does not name its cgroup: no proof it cannot cap"
has "$T/sd.calls" "-p MemoryMax=16384M -p OOMPolicy=continue " "  …so the properties go"
caprun STUB_CGROUP=/user.slice/bare LC_ALL=C PYTHONUTF8=0 PYTHONCOERCECLOCALE=0; check "$?:$(grep -c 'starts without one' "$T/cap.log")" "0:1" "  an ASCII locale: the line is written, the start not failed for it"
for prop in MemoryMax OOMPolicy ExecStopPost; do
  caprun STUB_REFUSE="$prop"; check "$?" 0 "  a systemd-run refusing $prop: the run starts"
  check "$(grep -c '^systemd-run ' "$T/sd.calls"):$(grep '^systemd-run ' "$T/sd.calls" | tail -1 | grep -c -e MemoryMax -e OOMPolicy -e ExecStopPost)" "2:0" "  …on a second call with none of them"
  has "$T/cap.log" "run memory cap: none — systemd-run did not start the run with it (Unknown assignment: $prop=" "  …said in its log"
done
echo 1 > "$SD/flaky"; caprun; check "$?" 0 "  a passing systemd-run error: the run starts"
check "$(grep -c '^systemd-run ' "$T/sd.calls"):$(grep '^systemd-run ' "$T/sd.calls" | tail -1 | grep -c -e MemoryMax):$(wc -c < "$T/cap.log" | tr -d ' ')" "2:1:0" "  …tried again with its cap, nothing said"
echo 2 > "$SD/flaky"; caprun; check "$?" 0 "  one that stays: the run still starts"
check "$(grep -c '^systemd-run ' "$T/sd.calls"):$(grep '^systemd-run ' "$T/sd.calls" | tail -1 | grep -c -e MemoryMax):$(grep -c 'did not start the run with it (Failed to start transient service unit: Connection timed out)' "$T/cap.log")" "3:0:1" "  …without it, and says why"
rm -f "$SD/flaky"
caprun STUB_RUN_RC=1; check "$?:$(wc -c < "$T/cap.log" | tr -d ' ')" "5:0" "  a start that fails with or without the cap: exit 5, nothing blamed on it"
mkplist "$T/stand.plist" "{'Label': '$RL', 'ProgramArguments': ['/x/dispatch', '--load-jobs'], 'RunAtLoad': True, 'StandardOutPath': '$T/cap.log'}"
rm -f "$SD/$RL.service.loaded" "$SD/$RL.service.active"; : > "$T/sd.calls"
"$SL" bootstrap "gui/$U" "$T/stand.plist"; check "$?" 0 "  a standing job run at load"
hasnt "$T/sd.calls" "MemoryMax" "  …no cap"
hasnt "$T/sd.calls" "OOMPolicy" "  …and its policy as before"
"$SL" bootout "gui/$U/$RL" >/dev/null 2>&1
AL=org.example.claude.dispatch.repo.cap.at
mkplist "$T/at.plist" "{'Label': '$AL', 'ProgramArguments': ['/x/dispatch'], 'EnvironmentVariables': {'DISPATCH_LABEL': '$AL'}, 'StartCalendarInterval': {'Hour': 3, 'Minute': 0}, 'StandardOutPath': '$T/cap.log'}"
"$SL" bootstrap "gui/$U" "$T/at.plist"; check "$?" 0 "  a one-shot run (--at): a unit pair"
has "$UN/$AL.service" "MemoryMax=16384M" "  …its service capped"
has "$UN/$AL.service" "OOMPolicy=continue" "  …never stopped for a kill"
has "$UN/$AL.service" "ExecStopPost=-\"" "  …and noting one"
"$SL" bootout "gui/$U/$AL" >/dev/null 2>&1
# a `%` in the checkout's path: doubled in a unit file, left alone in a systemd-run property (which keeps `%%`)
PC="$T/a%b"; mkdir -p "$PC/bin" "$PC/lib"; cp "$SL" "$B/jobguard.py" "$PC/bin/"; cp "$B/../lib/core_path.py" "$PC/lib/"
rm -f "$SD/$RL.service.loaded" "$SD/$RL.service.active"; : > "$T/sd.calls"
"$PC/bin/systemd-launchctl" bootstrap "gui/$U" "$T/cap.plist"; check "$?" 0 "  a checkout path holding %"
has "$T/sd.calls" "a%b/bin/systemd-launchctl\" \"oom-note\"" "  …as it is on systemd-run's line"
"$PC/bin/systemd-launchctl" bootstrap "gui/$U" "$T/at.plist"
has "$UN/$AL.service" "a%%b/bin/systemd-launchctl\" \"oom-note\"" "  …doubled in a unit file"
"$SL" bootout "gui/$U/$AL" >/dev/null 2>&1

echo "systemd-launchctl: oom-note and memory-cap"
mkdir -p "$CG/run.service"; echo "0::/run.service" > "$T/self"; echo 8589934592 > "$CG/run.service/memory.max"
note() {   # <oom> <oom_kill>
  printf 'low 0\nhigh 0\nmax 3\noom %s\noom_kill %s\n' "$1" "$2" > "$CG/run.service/memory.events"
  DISPATCH_LABEL=run SYSTEMD_LAUNCHCTL_SELF_CGROUP="$T/self" "$SL" oom-note
}
check "$(note 1 3)" "run memory cap: the kernel killed 3 process(es) of this run; its own memory cap (8192 MiB) ran out 1 time(s)" "  kills and the cap's own count, never one cause for all"
check "$(note 0 2)" "run memory cap: the kernel killed 2 process(es) of this run when memory ran short outside this run's own cap" "  a kill from outside it"
check "$(note 0 0)" "" "  no kill, no line"
out=$(DISPATCH_LABEL=run SYSTEMD_LAUNCHCTL_SELF_CGROUP="$T/no-self" "$SL" oom-note 2>&1); check "$?:$out" "0:" "  nothing to read: silent, never a failure"
note 1 1 >/dev/null
out=$(DISPATCH_LABEL=other SYSTEMD_LAUNCHCTL_SELF_CGROUP="$T/self" "$SL" oom-note); check "$?:$out" "0:" "  a caller outside its run's unit: silent"
# dispatch drops DISPATCH_LABEL for a landing it starts itself: the unit's XPC_SERVICE_NAME still names it (set by
# hand it kills any process on macOS, so off macOS only, as above)
if [ "$(uname)" != Darwin ]; then
  has_note=$(XPC_SERVICE_NAME=run SYSTEMD_LAUNCHCTL_SELF_CGROUP="$T/self" "$SL" oom-note | grep -c 'killed 1 process')
  check "$has_note" 1 "  the unit named by XPC_SERVICE_NAME alone"
fi
# a claimed landing's waiter outlives its unit's main process, so ExecStopPost read the counters before the work
cat > "$T/waiter.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("af", sys.argv[1])
af = importlib.util.module_from_spec(importlib.util.spec_from_loader("af", loader))
loader.exec_module(af)
af.wait_for_end = lambda t: print("the landing ran", flush=True)
sys.exit(af.waiter_main())
PY
out=$(DISPATCH_LABEL=run SYSTEMD_LAUNCHCTL_SELF_CGROUP="$T/self" AUTOFINISH_WAITER_SPEC='{"waiter":"wait_for_end","tree":{},"args":[]}' python3 "$T/waiter.py" "$B/autofinish-run" 2>&1); check "$?:$out" "0:the landing ran
run memory cap: the kernel killed 1 process(es) of this run; its own memory cap (8192 MiB) ran out 1 time(s)" "  a detached landing's waiter notes it at its end"
check "$(DISPATCH_HOST=laptop "$SL" memory-cap)" auto "  memory-cap with no line: auto"
printf 'laptop:16g\n' > "$CK"; check "$(DISPATCH_HOST=laptop "$SL" memory-cap)" 16G "  a size"
for w in 16 0G 1T lots; do
  printf 'laptop:%s\n' "$w" > "$CK"; DISPATCH_HOST=laptop "$SL" memory-cap >/dev/null 2>&1; check "$?" 2 "  $w is refused"
done
rm -f "$CK"

echo "systemd-launchctl: a StartInterval job is a unit pair and an enabled timer"
L2=org.example.claude.queue-sweep
mkplist "$T/sweep.plist" "{'Label': '$L2', 'ProgramArguments': ['/x/dispatch', '--sweep', '50% \$HOME \"q\"'], 'EnvironmentVariables': {'PATH': '/usr/bin:/bin', 'DISPATCH_ORIGIN': '/p/a\$b 5%'}, 'WorkingDirectory': '$T/w d', 'StartInterval': 600, 'ProcessType': 'Background', 'StandardOutPath': '$T/q.log', 'StandardErrorPath': '$T/q.log'}"
: > "$T/sd.calls"
"$SL" bootstrap "gui/$U" "$T/sweep.plist"; check "$?" 0 "  bootstrap: exit 0"
has "$UN/$L2.service" 'ExecStart="/x/dispatch" "--sweep" "50%% $$HOME \"q\""' "  ExecStart quoted as systemd unquotes it (%, \$ and a quote)"
has "$UN/$L2.service" 'Environment="PATH=/usr/bin:/bin"' "  its variables"
has "$UN/$L2.service" 'Environment="DISPATCH_ORIGIN=/p/a$b 5%%"' "  a variable's \$ as it is (no expansion in Environment=), its % doubled"
has "$UN/$L2.service" "WorkingDirectory=$T/w d" "  WorkingDirectory= unquoted (a path setting is not unquoted)"
hasnt "$UN/$L2.service" 'WorkingDirectory="' "    never in quotes"
hasnt "$UN/$L2.timer" "Persistent=" "  an interval timer: no Persistent= (OnCalendar only)"
has "$UN/$L2.service" "KillMode=process" "  its children left alone"
hasnt "$UN/$L2.service" "Nice=" "  ProcessType Background alone stays at normal CPU priority (the queue's poll stays ahead of housekeeping)"
hasnt "$UN/$L2.service" "CPUWeight=" "    no CPUWeight throttling"
hasnt "$UN/$L2.service" "IOSchedulingClass=" "    no I/O throttling"
has "$UN/$L2.service" "StandardOutput=append:$T/q.log" "  its log"
has "$UN/$L2.timer" "OnActiveSec=600" "  first run one interval after load, as launchd's"
has "$UN/$L2.timer" "OnUnitActiveSec=600" "  then every interval"
has "$UN/$L2.timer" "WantedBy=timers.target" "  enabled: it outlives a reboot, as a plist outlives a login"
has "$T/sd.calls" "systemctl --user daemon-reload" "  the manager reloaded"
has "$T/sd.calls" "systemctl --user enable --now $L2.timer" "  the timer enabled and started"
hasnt "$T/sd.calls" "start --no-block $L2.service" "  no RunAtLoad: the service is not started at once"
out=$("$SL" print "gui/$U/$L2"); check "$?" 0 "  print: loaded"
echo "$out" | grep -q "state = not running"; check "$?" 0 "  and not running between passes"
"$SL" bootout "gui/$U/$L2"; check "$?:$(ls "$UN" | wc -l | tr -d ' ')" "0:0" "  bootout: both unit files gone"
LP=org.example.claude.housekeep
mkplist "$T/lowprio.plist" "{'Label': '$LP', 'ProgramArguments': ['/x/housekeep'], 'StartInterval': 600, 'Nice': 15, 'LowPriorityIO': True}"
"$SL" bootstrap "gui/$U" "$T/lowprio.plist"; check "$?" 0 "  low-priority housekeeping plist: exit 0"
has "$UN/$LP.service" "Nice=15" "    Nice=15 rendered"
has "$UN/$LP.service" "CPUWeight=20" "    CPUWeight=20 rendered (Nice >= 10)"
has "$UN/$LP.service" "IOSchedulingClass=best-effort" "    IOSchedulingClass=best-effort rendered (LowPriorityIO)"
has "$UN/$LP.service" "IOSchedulingPriority=7" "    IOSchedulingPriority=7 rendered"
has "$UN/$LP.service" "IOWeight=20" "    IOWeight=20 rendered"
"$SL" bootout "gui/$U/$LP" >/dev/null
mkplist "$T/midprio.plist" "{'Label': 'org.example.claude.mid', 'ProgramArguments': ['/x/mid'], 'StartInterval': 600, 'Nice': 5}"
"$SL" bootstrap "gui/$U" "$T/midprio.plist" >/dev/null
has "$UN/org.example.claude.mid.service" "Nice=5" "  Nice=5 alone: Nice=5 rendered"
hasnt "$UN/org.example.claude.mid.service" "CPUWeight=" "    without CPUWeight=20 (only Nice >= 10)"
hasnt "$UN/org.example.claude.mid.service" "IOSchedulingClass=" "    and without I/O throttling"
"$SL" bootout "gui/$U/org.example.claude.mid" >/dev/null
: > "$T/sd.calls"
mkplist "$T/lowonce.plist" "{'Label': 'org.example.claude.lowonce', 'ProgramArguments': ['/x/low'], 'RunAtLoad': True, 'Nice': 15, 'LowPriorityIO': True}"
"$SL" bootstrap "gui/$U" "$T/lowonce.plist"; check "$?" 0 "  transient unit with Nice=15 + LowPriorityIO: exit 0"
has "$T/sd.calls" "-p Nice=15 -p CPUWeight=20 -p IOSchedulingClass=best-effort -p IOSchedulingPriority=7 -p IOWeight=20" "    priority properties passed to systemd-run"
"$SL" bootout "gui/$U/org.example.claude.lowonce" >/dev/null
mkplist "$T/cal.plist" "{'Label': 'org.example.claude.dispatch.repo.t.202610310905', 'ProgramArguments': ['/x/dispatch', 'b'], 'StartCalendarInterval': {'Month': 10, 'Day': 31, 'Hour': 9, 'Minute': 5}}"
"$SL" bootstrap "gui/$U" "$T/cal.plist"
has "$UN/org.example.claude.dispatch.repo.t.202610310905.timer" "OnCalendar=*-10-31 09:05:00" "  a one-shot's calendar: no year, as launchd's"
has "$UN/org.example.claude.dispatch.repo.t.202610310905.timer" "Persistent=true" "  a minute missed while the host was down fires at boot, as launchd's at wake"
: > "$T/sd.calls"
"$SL" bootout "gui/$U/org.example.claude.dispatch.repo.t.202610310905" >/dev/null
has "$T/sd.calls" "systemctl --user clean --what=state org.example.claude.dispatch.repo.t.202610310905.timer" "  bootout cleans its stamp: a label loaded again never fires on an old one"

echo "systemd-launchctl: a KeepAlive job is an enabled unit that restarts always (keel's lookout watch, lookout-realtime S5)"
L3=org.example.keel.lookout-watch
mkplist "$T/watch.plist" "{'Label': '$L3', 'ProgramArguments': ['/usr/bin/python3', '/x/keel', 'lookout', 'watch'], 'RunAtLoad': True, 'KeepAlive': {'PathState': {'$T/state 5%/lookout-armed': True}}, 'ThrottleInterval': 60, 'StandardOutPath': '$T/w.log', 'StandardErrorPath': '$T/w.log'}"
: > "$T/sd.calls"
"$SL" bootstrap "gui/$U" "$T/watch.plist"; check "$?" 0 "  bootstrap: exit 0"
check "$([ -f "$UN/$L3.service" ] && echo y)$([ -f "$UN/$L3.timer" ] && echo timer)" y "  a unit file, never a transient unit (it outlives a reboot, as the plist a login), no timer"
hasnt "$T/sd.calls" "systemd-run" "    systemd-run never called"
has "$UN/$L3.service" "Restart=always" "  Restart=always"
has "$UN/$L3.service" "RestartSec=60" "  RestartSec= the plist's ThrottleInterval"
has "$UN/$L3.service" "StartLimitIntervalSec=0" "  never given up after a burst of restarts"
has "$UN/$L3.service" 'ExecCondition="/usr/bin/test" "-e" "'"$T"'/state 5%%/lookout-armed"' "  PathState true: an ExecCondition systemd tests on every restart, so the job stays down once the path is gone"
has "$UN/$L3.service" "ConditionPathExists=$T/state 5%%/lookout-armed" "  …and a Condition (unquoted, % doubled) that skips the boot start quietly"
has "$UN/$L3.service" "WantedBy=default.target" "  an [Install] section: the user manager starts it at boot"
has "$UN/$L3.service" 'ExecStart="/usr/bin/python3" "/x/keel" "lookout" "watch"' "  its program"
has "$T/sd.calls" "systemctl --user enable $L3.service" "  the service enabled"
has "$T/sd.calls" "systemctl --user start --no-block $L3.service" "  and started now, as launchd starts a KeepAlive job at load"
out=$("$SL" print "gui/$U/$L3"); check "$?" 0 "  print: loaded"
echo "$out" | grep -q "state = running"; check "$?" 0 "  and running"
: > "$T/sd.calls"
"$SL" bootout "gui/$U/$L3"; check "$?" 0 "  bootout: exit 0"
has "$T/sd.calls" "systemctl --user disable $L3.service" "  bootout disables the service"
has "$T/sd.calls" "systemctl --user stop $L3.timer $L3.service" "  and stops it"
check "$(ls "$UN" | wc -l | tr -d ' ')" 0 "  its unit file gone"
mkplist "$T/k2.plist" "{'Label': 'org.example.k2', 'ProgramArguments': ['/x/y'], 'KeepAlive': {'SuccessfulExit': False}}"
"$SL" bootstrap "gui/$U" "$T/k2.plist"
has "$UN/org.example.k2.service" "Restart=on-failure" "  SuccessfulExit false alone: Restart=on-failure"
has "$UN/org.example.k2.service" "RestartSec=10" "  no ThrottleInterval: launchd's 10 s"
"$SL" bootout "gui/$U/org.example.k2" > /dev/null
mkplist "$T/k3.plist" "{'Label': 'org.example.k3', 'ProgramArguments': ['/x/y'], 'KeepAlive': {'PathState': {'/x/off': False}}}"
"$SL" bootstrap "gui/$U" "$T/k3.plist"
has "$UN/org.example.k3.service" "ConditionPathExists=!/x/off" "  PathState false: the condition negated"
has "$UN/org.example.k3.service" 'ExecCondition="/usr/bin/test" "!" "-e" "/x/off"' "  …the ExecCondition too"
hasnt "$UN/org.example.k3.service" "WantedBy=timers.target" "    (no timer's install)"
"$SL" bootout "gui/$U/org.example.k3" > /dev/null
mkplist "$T/k5.plist" "{'Label': 'org.example.k5', 'ProgramArguments': ['/x/y'], 'KeepAlive': {'SuccessfulExit': True}}"
"$SL" bootstrap "gui/$U" "$T/k5.plist"
has "$UN/org.example.k5.service" "Restart=on-success" "  SuccessfulExit true alone: Restart=on-success"
mkplist "$T/k9.plist" "{'Label': 'org.example.k9', 'ProgramArguments': ['/x/y'], 'KeepAlive': {'Crashed': True}, 'ThrottleInterval': 0}"
: > "$T/sd.calls"; "$SL" bootstrap "gui/$U" "$T/k9.plist"
has "$UN/org.example.k9.service" "Restart=on-abnormal" "  Crashed true alone: Restart=on-abnormal"
hasnt "$UN/org.example.k9.service" "WantedBy=" "  …with no RunAtLoad neither enabled at boot"
hasnt "$T/sd.calls" "enable org.example.k9.service" "  …nor enabled"
hasnt "$T/sd.calls" "start --no-block org.example.k9.service" "  …nor started now (launchd starts it only on demand)"
has "$UN/org.example.k9.service" "RestartSec=0" "  ThrottleInterval 0 is 0, not the default"
"$SL" bootout "gui/$U/org.example.k9" > /dev/null
"$SL" bootout "gui/$U/org.example.k5" > /dev/null
for d in "{'PathState': {'/a': True, '/b': True}}" "{'PathState': {'/a': True}, 'SuccessfulExit': False}" "{'Crashed': False}"; do
  mkplist "$T/k6.plist" "{'Label': 'org.example.k6', 'ProgramArguments': ['/x/y'], 'RunAtLoad': True, 'KeepAlive': $d}"
  : > "$T/sd.calls"; "$SL" bootstrap "gui/$U" "$T/k6.plist" 2> "$T/err"
  check "$?:$([ -f "$UN/org.example.k6.service" ] && echo unit):$(grep -c systemd-run "$T/sd.calls")" "5::0" "  KeepAlive $d: refused (launchd ORs, systemd would AND), no unit, no transient"
done
has "$T/err" "Bootstrap failed: 5: KeepAlive" "    …naming the KeepAlive"
for d in "{}" "{'PathState': {}}"; do
  mkplist "$T/k7.plist" "{'Label': 'org.example.k7', 'ProgramArguments': ['/x/y'], 'RunAtLoad': True, 'KeepAlive': $d}"
  : > "$T/sd.calls"; "$SL" bootstrap "gui/$U" "$T/k7.plist"
  has "$T/sd.calls" "systemd-run --user --unit org.example.k7" "  KeepAlive $d, no condition in effect: keeps nothing alive (a transient unit, as RunAtLoad alone)"
  "$SL" bootout "gui/$U/org.example.k7" > /dev/null
done
mkplist "$T/k8.plist" "{'Label': 'org.example.k8', 'ProgramArguments': ['/x/y'], 'KeepAlive': True}"
"$SL" bootstrap "gui/$U" "$T/k8.plist"
out=$(STUB_ACTIVE=activating STUB_SUBSTATE=auto-restart "$SL" print "gui/$U/org.example.k8"); check "$?" 0 "  print of a job waiting out RestartSec: loaded"
echo "$out" | grep -q "state = not running"; check "$?" 0 "  …and not running (auto-restart is launchd's spawn scheduled)"
out=$(STUB_ACTIVE=activating STUB_SUBSTATE=auto-restart-queued "$SL" print "gui/$U/org.example.k8")
echo "$out" | grep -q "state = not running"; check "$?" 0 "  …auto-restart-queued too"
out=$(STUB_ACTIVE=activating STUB_SUBSTATE=start "$SL" print "gui/$U/org.example.k8")
echo "$out" | grep -q "state = running"; check "$?" 0 "  a job starting up (activating, start): running"
"$SL" bootout "gui/$U/org.example.k8" > /dev/null
mkplist "$T/k4.plist" "{'Label': 'org.example.k4', 'ProgramArguments': ['/x/y'], 'RunAtLoad': True, 'KeepAlive': False}"
: > "$T/sd.calls"; "$SL" bootstrap "gui/$U" "$T/k4.plist"
has "$T/sd.calls" "systemd-run --user --unit org.example.k4" "  KeepAlive false: today's transient unit, unchanged"
"$SL" bootout "gui/$U/org.example.k4" > /dev/null

echo "systemd-launchctl: kickstart and the manager probe"
"$SL" kickstart -k 2>/dev/null; check "$?" 2 "  kickstart with flags alone: usage, exit 2 (never a traceback)"
"$SL" manager; check "$?" 0 "  manager: a user manager that answers running: exit 0"
STUB_MANAGER=degraded "$SL" manager >/dev/null; check "$?" 0 "  degraded is up (a failed unit is no dead manager)"
STUB_MANAGER=offline "$SL" manager >/dev/null; check "$?" 1 "  offline: exit 1"
SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/no-systemctl" "$SL" manager; check "$?" 1 "  no systemctl at all: exit 1"

echo "dispatch-queue on Linux: the sweep installed and removed through systemd-launchctl"
git init -q -b main "$T/repo"; (cd "$T/repo" && echo x > f && git add f && git commit -qm init)
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
QB="$B/dispatch-queue"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; QL="$HL/Logs/claude-weekly/queue.jsonl"
QC=(--cap 3 --launchctl "$SL" --prefix org.example.claude --jobbin "$B/dispatch" --host node1)
export DISPATCH_HOST=node1 HEADROOM_SAMPLE="60 0 0"
# the builder relay's sudo: a stand-in, so the receiver cases below never reach a node's real builder accounts
printf '#!/bin/sh\nexit 3\n' > "$T/sudo"; chmod +x "$T/sudo"; export DISPATCH_SUDO="$T/sudo"
: > "$T/sd.calls"
out=$(python3 "$QB" jobs "${QC[@]}"); check "$?" 0 "  jobs: exit 0"
echo "$out" | grep -q "queue jobs: org.example.claude.queue-sweep loaded, every 10 min"; check "$?" 0 "  the sweep said loaded"
check "$([ -f "$LA/org.example.claude.queue-sweep.plist" ] && echo y)" y "  its plist, the job's definition, where every reader looks"
check "$(grep -cx OnStartupSec=60 "$UN/org.example.claude.queue-sweep.timer")" 1 "  first sweep 1 min after the user manager starts (within 2 min)"
has "$UN/org.example.claude.queue-sweep.timer" "OnUnitActiveSec=600" "  and a user timer every 10 min"
check "$(grep -cx OnActiveSec=600 "$UN/org.example.claude.queue-sweep.timer")" 1 "    no short OnActiveSec=, which every daemon-reload would arm again"
hasnt "$UN/org.example.claude.queue-sweep.timer" "OnBootSec=" "    no OnBootSec="
has "$UN/org.example.claude.queue-sweep.service" "\"--sweep\"" "  running dispatch --sweep"
: > "$T/sd.calls"
out=$(python3 "$QB" jobs "${QC[@]}"); check "$out" "" "  again: the plist the same and the timer loaded, nothing reloaded"
hasnt "$T/sd.calls" "enable" "    (no enable call)"
echo off > "$(cfg_own wharf-runs/queue-repo)"
out=$(python3 "$QB" jobs "${QC[@]}")
echo "$out" | grep -q "no queue home here — removed org.example.claude.queue-sweep"; check "$?" 0 "  home off: the sweep removed"
check "$(ls "$UN" | wc -l | tr -d ' '):$([ -f "$LA/org.example.claude.queue-sweep.plist" ] && echo plist)" "0:" "    its unit files and plist gone"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
if [ "$(uname)" != Darwin ]; then
  out=$(STUB_MANAGER=offline python3 "$QB" jobs "${QC[@]}")
  check "$out" "queue jobs: no launchd or systemd user manager here; no sweep" "  no user manager answering: no sweep (a systemctl on PATH is no manager)"
else
  echo "  --   skipped on macOS: no user manager (launchd is always there)"
fi

echo "dispatch-queue on Linux: a claim starts its job as a transient unit"
enq() { python3 "$QB" enqueue --repo "$T/repo" --branch "claude/laptop/2026-10-30-$1" "${QC[@]}" "${@:2}"; }
: > "$T/sd.calls"
out=$(enq one --claim); check "$?" 0 "  enqueue --claim: exit 0"
has "$T/sd.calls" "systemd-run --user --unit org.example.claude.dispatch.repo.one.q" "  the claimed job: a transient unit named by its label"
has "$T/sd.calls" "claude/laptop/2026-10-30-one --repo $(cd "$T/repo" && pwd -P) --from-queue fleet:repo--one" "  running the fired dispatch on its entry"
has "$T/sd.calls" "--setenv=DISPATCH_LABEL=org.example.claude.dispatch.repo.one.q" "  its label in its environment, as the plist's"
check "$(ls "$JD"/org.example.claude.dispatch.repo.one.q*.plist 2>/dev/null | wc -l | tr -d ' ')" 1 "  its plist written beside it (the reservation reads it)"
lab=$(basename "$(ls "$JD"/org.example.claude.dispatch.repo.one.q*.plist)" .plist)
check "$(python3 "$QB" reserved "${QC[@]}")" 1 "  the reservation holds a slot while the unit runs"
grep -q '"event": "claimed".*"host": "node1"' "$QL"; check "$?" 0 "  queue.jsonl's claimed line"

echo "the fleet fence: what a node claims from the fleet ref"
# room for every entry below, so a "not claimed" is the fence's and never a full host's (at --cap 3 the three
# claims above filled it, and each such case passed whatever the fence said)
QC=(--cap 9 --launchctl "$SL" --prefix org.example.claude --jobbin "$B/dispatch" --host node1)
# wharf-runs/queue-repos narrows the claim to the repos it lists
PJ="$HOME"/projects   # the projects folder, one definition (the publish gate reads every home path)
mkdir -p "$PJ"; git init -q -b main "$PJ/open"; (cd "$PJ/open" && echo x > f && git add f && git commit -qm init)
git init -q -b main "$PJ/vault"; (cd "$PJ/vault" && echo x > f && git add f && git commit -qm init)
echo other > "$(cfg_own wharf-runs/queue-repos)"
: > "$T/sd.calls"
python3 "$QB" enqueue --repo "$PJ/open" --branch claude/laptop/2026-10-30-two "${QC[@]}" --claim >/dev/null
hasnt "$T/sd.calls" "systemd-run" "  a repo queue-repos does not list: not claimed"
python3 "$QB" list "${QC[@]}" > "$T/list" 2>&1
has "$T/list" "not here: open is not one wharf-runs/queue-repos lets this host claim" "  list says why"
echo open > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" claim "${QC[@]}" >/dev/null
has "$T/sd.calls" "--unit org.example.claude.dispatch.open.two.q" "  listed: claimed"
# `<key> pinned`: only an entry pinned to this host
echo "open pinned" > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" enqueue --repo "$PJ/open" --branch claude/laptop/2026-10-30-four "${QC[@]}" >/dev/null
: > "$T/sd.calls"
python3 "$QB" claim "${QC[@]}" >/dev/null
hasnt "$T/sd.calls" "systemd-run" "  a pinned-only repo's unpinned entry: not claimed"
python3 "$QB" list "${QC[@]}" > "$T/list" 2>&1
has "$T/list" "lets this host claim open only when pinned here" "  list says why"
python3 "$QB" enqueue --repo "$PJ/open" --branch claude/laptop/2026-10-30-four --pin node1 "${QC[@]}" >/dev/null
python3 "$QB" claim "${QC[@]}" >/dev/null
has "$T/sd.calls" "--unit org.example.claude.dispatch.open.four.q" "  pinned to this host: claimed"
# the overlay's bootstrap writes a value one word per line (AGENTS.md's trap): `pinned` alone is the key's before it
printf 'open\npinned\n' > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" enqueue --repo "$PJ/open" --branch claude/laptop/2026-10-30-five "${QC[@]}" >/dev/null
: > "$T/sd.calls"
python3 "$QB" claim "${QC[@]}" >/dev/null
hasnt "$T/sd.calls" "systemd-run" "  \`pinned\` on a line of its own still pins the key before it: the unpinned entry not claimed"
python3 "$QB" list "${QC[@]}" > "$T/list" 2>&1
has "$T/list" "lets this host claim open only when pinned here" "  list says why"
hasnt "$T/list" "pinned is not one" "  and \`pinned\` is no key of its own"
# a file that is there but will not read refuses every entry (read as absent it would open every repo)
printf 'open\n\377\376\n' > "$(cfg_own wharf-runs/queue-repos)"
python3 "$QB" claim "${QC[@]}" >/dev/null
hasnt "$T/sd.calls" "systemd-run" "  an unreadable queue-repos: nothing claimed"
python3 "$QB" list "${QC[@]}" > "$T/list" 2>&1
has "$T/list" "wharf-runs/queue-repos does not read here (not UTF-8): this host claims nothing from the fleet" "  list says why"
echo open > "$(cfg_own wharf-runs/queue-repos)"; python3 "$QB" claim "${QC[@]}" >/dev/null
has "$T/sd.calls" "--unit org.example.claude.dispatch.open.five.q" "  readable again, unpinned: claimed (the entry out of the cases below)"
# a confidential scope's repo on the fleet ref is never claimed, whatever lists it
printf 'open\nvault\n' > "$(cfg_own wharf-runs/queue-repos)"
printf '{"repos": {"open": {}, "vault": {}}, "scopes": {"wide": {"repos": ["*"]}, "secret": {"confidential": true, "repos": ["vault"]}}}\n' > "$T/reg.json"
export CLAUDE_REPOS_JSON="$T/reg.json"
# the put itself would be routed to the scope's local queue; this one stands for a put no registry here made
CLAUDE_REPOS_JSON="$T/no-reg.json" python3 "$QB" enqueue --repo "$PJ/vault" --branch claude/laptop/2026-10-30-three "${QC[@]}" >/dev/null
: > "$T/sd.calls"
python3 "$QB" claim "${QC[@]}" >/dev/null
hasnt "$T/sd.calls" "systemd-run" "  a confidential scope's repo (behind an umbrella scope listed first): not claimed"
python3 "$QB" list "${QC[@]}" > "$T/list" 2>&1
has "$T/list" "its repo is in a confidential scope: a fleet entry never runs one" "  list says why"
# a glob member matches a key the registry's repos lack (scope_of_repo per scope, as route() judges it)
printf '{"repos": {"open": {}}, "scopes": {"wide": {"repos": ["*"]}, "secret": {"confidential": true, "repos": ["vau*"]}}}\n' > "$T/reg-glob.json"
: > "$T/sd.calls"
CLAUDE_REPOS_JSON="$T/reg-glob.json" python3 "$QB" claim "${QC[@]}" >/dev/null
hasnt "$T/sd.calls" "systemd-run" "  a glob member the registry's repos lack: not claimed"
CLAUDE_REPOS_JSON="$T/reg-glob.json" python3 "$QB" list "${QC[@]}" > "$T/list" 2>&1
has "$T/list" "its repo is in a confidential scope: a fleet entry never runs one" "  list says why"
head -c 20 "$T/reg.json" > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" python3 "$QB" list "${QC[@]}" > "$T/list" 2>&1
has "$T/list" "not here: the registry" "  a torn registry: nothing claimed from the fleet (S5's eligibility says it first, the fence after)"
rm -f "$(cfg_own wharf-runs/queue-repos)"; unset CLAUDE_REPOS_JSON

echo "the node's cap and kick (node-cap-kick): a host's run-cap, and an ssh road only the kick reads"
RC="$(cfg_own wharf-runs)"
printf 'node1:4\nother:5\n' > "$RC/run-cap"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap) $(DISPATCH_HOST=mac1 "$B/dispatch" --cap)" "4 3" "dispatch --cap: this host's line in wharf-runs/run-cap, the default elsewhere"
check "$(DISPATCH_HOST=node1 DISPATCH_MAX_RUNS=2 "$B/dispatch" --cap)" "2" "  DISPATCH_MAX_RUNS over it"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --slots | cut -d' ' -f2)" "4" "  --slots, berth's read over ssh, says the same"
echo node1:0 > "$RC/run-cap"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2> "$T/err")$(cat "$T/err")" "0" "  node1:0 is a cap, the host's pause: 0, nothing on stderr"
for bad in node1:00 node1:many node1: node1:-1 node1:99999999999999999999; do
  echo "$bad" > "$RC/run-cap"
  check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2> "$T/err")" "3" "  $bad is no cap: the default…"
  has "$T/err" "wharf-runs/run-cap" "  …said on stderr"
done
printf 'node1:\n4\n' > "$RC/run-cap"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2>&1)" "4" "  a value split one word per line, as the overlay writes it, reads as one line"
printf '# node1:9\nnode1:4  # the owner\n' > "$RC/run-cap"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2>&1)" "4" "  a commented line is no line, and a note after the value is no value"
for spelt in 'node1:4\n5\n' 'node1:4 5\n' 'node1:4 (the owner)\n' 'node1: 4\n' 'node1 : 4\n' 'other:\nnode1:4\n' '(node1:9 was too many)\nnode1:4\n'; do
  printf "$spelt" > "$RC/run-cap"
  check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2>&1)" "4" "  [$spelt] reads 4: one value per host, whatever stands beside it"
done
printf 'node1:\nother:5\n' > "$RC/run-cap"
check "$(DISPATCH_HOST=other "$B/dispatch" --cap 2>&1)" "5" "  a bare host: takes no other host's line"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2>&1 | tail -1)" "3" "  …and is no cap itself"
rm -f "$RC/run-cap"; mkdir "$RC/run-cap"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2>/dev/null)" "3" "  a key that will not read: the default…"
DISPATCH_HOST=node1 "$B/dispatch" --cap 2> "$T/err" > /dev/null; has "$T/err" "wharf-runs/run-cap" "  …said on stderr"
rmdir "$RC/run-cap"
printf 'srv_01:6\n*:9\n' > "$RC/run-cap"
check "$(DISPATCH_HOST=srv-01 "$B/dispatch" --cap 2>&1) $(DISPATCH_HOST=node1 "$B/dispatch" --cap 2>&1)" "6 3" "  a host spelled as the kernel does matches as local_host spells it; a * line is no line: the default stays dispatch's"
check "$(DISPATCH_HOST=srv_01 "$B/dispatch" --cap 2>&1)" "6" "  DISPATCH_HOST spelled with an underscore reads its own line too, spelled as local_host spells it"
rm -f "$RC/run-cap"
check "$(DISPATCH_HOST=node1 "$B/dispatch" --cap 2> "$T/err") $(wc -c < "$T/err" | tr -d ' ')" "3 0" "  no key: the default, nothing said"

# The node in kick-ssh and not in wharf-runs/ssh: the kick reaches it, and berth and dispatch --on do not.
RGY="$T/reg-kick.json"
printf '{"repos": {"open": {"hosts": ["mac1", "node1"]}, "plain": {"hosts": ["mac1", "node1"]}}, "scopes": {"s": {"repos": ["open"], "berths": ["mac1", "node1"]}}}\n' > "$RGY"
SSHKEPT="$(cat "$RC/ssh" 2>/dev/null)"; echo "mac2:mac2-alias" > "$RC/ssh"
echo "node1:node1-alias" > "$RC/kick-ssh"; echo "node1:ssh" > "$RC/kick-roads"
printf '#!/bin/sh\necho "$*" >> "$T/kick.calls"\n' | sed "s|\$T|$T|" > "$T/stub/kickssh"; chmod +x "$T/stub/kickssh"
kl() { CLAUDE_REPOS_JSON="$RGY" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import kicklib as k; exec(sys.argv[2])' "$B" "$1"; }
check "$(kl 'print(k.roads_for("node1", "mac1"), k.reached("node1"), k.reached("mac9"))')" "(['ssh'], 'kick-roads') True False" "the kick's roads: the node's line, reached"
check "$(DISPATCH_SSH="$T/stub/kickssh" kl 'print(k.road_ssh("node1", k.payload("mac1", ["mac1"]))[1])')" "ssh node1-alias" "  the ssh road takes the alias from kick-ssh"
has "$T/kick.calls" "--claim --full mac1 --from mac1" "  host names only, to the peer's own dispatch"
hasnt "$T/kick.calls" "fleet:" "  no entry crosses"
check "$(kl 'print(sorted(ln for ln in k.roads_lines("mac1", "/nonexistent") if not ln.startswith("#")))')" "['mac2:ssh', 'node1:ssh']" "  dispatch --roads names both"
: > "$RC/kick-roads"
check "$(kl 'print(k.derived("node1", "mac1"), k.reached("node1"))')" "['ssh'] True" "  no line: ssh derived from kick-ssh, as from wharf-runs/ssh"
printf 'node1:\nnode1-alias\n# none\nmac3:mac3-alias # a note\nmac4:mac4-alias (a note)\n' > "$RC/kick-ssh"
check "$(kl 'print(k.ssh_alias("node1"), k.ssh_alias("mac3"), k.ssh_alias("mac4"))')" "node1-alias mac3-alias mac4-alias" "  a value split one word per line reads as one, and a note is no alias"
echo "node1:node1-alias" > "$RC/kick-ssh"
berthc() { CLAUDE_REPOS_JSON="$RGY" BERTH_HOST=mac1 python3 -c 'import sys, importlib.machinery as m, importlib.util as u
l = m.SourceFileLoader("berth", sys.argv[1] + "/berth"); b = u.module_from_spec(u.spec_from_loader("berth", l)); l.exec_module(b)
print(b.sample_peer("node1").get("answered"), sorted(b.ssh_aliases()))' "$B"; }
check "$(berthc)" "False ['mac2']" "  berth holds no alias for it: never probed, so never placed on"
check "$(DISPATCH_HOST=mac1 "$B/dispatch" claude/mac1/2026-10-31-x --on node1 --dry-run 2>&1 | grep -c 'unknown host node1')" "1" "  dispatch --on does not know it"
# the receiver: on Linux through systemd-launchctl, whose kickstart never waits on the unit, the road's bound being 15 s
: > "$T/sd.calls"
python3 "$QB" kicked --full mac1 --from mac1 "${QC[@]}" > "$T/out" 2>&1
has "$T/sd.calls" "systemctl --user start --no-block org.example.claude.queue-sweep.service" "the kick heard here starts this host's sweep through the launcher"
has "$T/out" "kick heard from mac1" "  said"
# the same on the road's own line, through dispatch's choice of launcher (its own on Linux; a Mac has no OSTYPE road to it)
: > "$T/sd.calls"; DL=""; [ "$(uname)" = Darwin ] && DL="$SL"
DISPATCH_LAUNCHCTL="$DL" "$B/dispatch" --claim --full mac1 --from mac1 > "$T/out" 2>&1; check "$?" 0 "  the ssh road's command line, on dispatch itself: exit 0"
has "$T/sd.calls" "--no-block" "  …the launcher's kickstart, which never waits on the unit"
has "$T/sd.calls" "queue-sweep.service" "  …of this host's sweep"
cat > "$T/stub/xdgctl" <<'SH'
#!/bin/sh
echo "[$XDG_RUNTIME_DIR]" >> "$XDGLOG"
SH
chmod +x "$T/stub/xdgctl"
( unset XDG_RUNTIME_DIR; XDGLOG="$T/xdg" SYSTEMD_LAUNCHCTL_SYSTEMCTL="$T/stub/xdgctl" "$SL" kickstart "gui/$(id -u)/org.example.x" )
has "$T/xdg" "[/run/user/$(id -u)]" "  a session with no XDG_RUNTIME_DIR, an ssh command's: the user manager is found all the same"
rm -f "$RC/kick-ssh" "$RC/kick-roads"; if [ -n "$SSHKEPT" ]; then echo "$SSHKEPT" > "$RC/ssh"; else rm -f "$RC/ssh"; fi

echo "the real-launcher guard (launchd-home-guard): jobguard.py's rule, and systemd-launchctl's own"
# The real home is the password database's, never $HOME: this suite's HOME is a temp folder, so a refusal names both.
RH=$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)')
cat > "$T/jg.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("jobguard", sys.argv[1] + "/jobguard.py")
jg = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(jg)
T, RH, HL = sys.argv[2], sys.argv[3], sys.argv[4]
both = {"SYSTEMD_LAUNCHCTL_SYSTEMCTL": T + "/stub/systemctl", "SYSTEMD_LAUNCHCTL_RUN": T + "/stub/systemd-run"}
shim = sys.argv[1] + "/systemd-launchctl"
print(jg.real_word("launchctl"), jg.real_word(T + "/launchctl"), jg.real_word(T + "/lc"), jg.real_word(""))
print(jg.real_word(shim, both), jg.real_word(shim, dict(both, SYSTEMD_LAUNCHCTL_RUN="")),
      jg.real_word(shim, dict(both, SYSTEMD_LAUNCHCTL_SYSTEMCTL="systemctl")), jg.real_word(shim, {}))
why = jg.refusal("launchctl", HL + "/LaunchAgents/org.example.x.plist")
print(why.startswith("refused: ") and (HL + "/LaunchAgents/org.example.x.plist") in why and RH in why and "\n" not in why)
print(jg.refusal("launchctl", RH + "/Library/LaunchAgents/org.example.never-written.plist"),
      jg.refusal(T + "/lc", HL + "/LaunchAgents/org.example.x.plist"),
      jg.refusal(shim, T + "/x.plist", both))
ctl = {"SYSTEMD_LAUNCHCTL_SYSTEMCTL": T + "/stub/systemctl"}
print(jg.real_word(shim, ctl, {"StartInterval": 600}), jg.real_word(shim, ctl, {"RunAtLoad": True, "StartCalendarInterval": {"Hour": 9}}),
      jg.real_word(shim, ctl, {"RunAtLoad": True}), jg.real_word(shim, ctl, T + "/sweep.plist"),
      jg.real_word(shim, ctl, T + "/no.plist"), jg.real_word(shim, ctl, T + "/no.plist", timed=True))
print(jg.in_temp("/var/folders/ab/T/tmp.X/hl/LaunchAgents/a.plist"), jg.in_temp("/private/tmp/x/a.plist"),
      jg.in_temp("/tmp/a.plist"), jg.in_temp("/tmpfoo/a.plist"), jg.in_temp(RH + "/Library/LaunchAgents/a.plist"))
sys.path.insert(0, sys.argv[1])
from harness_adapters import codex
print(jg.in_temp(RH + "/" + codex.SCRATCH_HOME + "/12345678/vendor-turn.x/tmp.X/hl/LaunchAgents/a.plist"),
      jg.in_temp(RH + "/" + codex.SCRATCH_HOME + "foo/a.plist"))
PY
python3 "$T/jg.py" "$B" "$T" "$RH" "$HL" > "$T/jg.out" 2>&1
check "$(sed -n 1p "$T/jg.out")" "True False False False" "  the bare word launchctl is the real one (a stand-in so named included); a path to another file is a stub"
check "$(sed -n 2p "$T/jg.out")" "False True True True" "  systemd-launchctl is a stub only while both its commands are; one real (unset, empty, the bare name) makes it real"
check "$(sed -n 3p "$T/jg.out")" "True" "  a refusal: one line naming the plist and the real home"
check "$(sed -n 4p "$T/jg.out")" "None None None" "  allowed: a plist in the real LaunchAgents (only its path is read), a stub word, the shim with both commands stubbed"
check "$(sed -n 5p "$T/jg.out")" "False False True False True False" "  …judged by what its bootstrap of the plist runs: a timer's runs systemctl alone, a transient unit systemd-run too; a plist that will not read runs both unless --timed"
check "$(sed -n 6p "$T/jg.out")" "True True True False False" "  a temp folder: /var/folders, /private/tmp, /tmp — never a name that only starts so, nor the real LaunchAgents"
check "$(sed -n 7p "$T/jg.out")" "True False" "  …nor does a job leaked by a suite inside a Mac Codex run pass: its scratch under the real home is one too"
python3 "$B/jobguard.py" check launchctl "$HL/LaunchAgents/org.example.x.plist" > "$T/jg.cli"; check "$?" 3 "  the command line: a refusal exits 3, never 1 (a crash's)"
has "$T/jg.cli" "refused: launchctl bootstrap of $HL/LaunchAgents/org.example.x.plist" "  …its line on stdout"
python3 "$B/jobguard.py" check "$T/lc" "$HL/LaunchAgents/org.example.x.plist" > "$T/jg.cli"; check "$?:$(wc -c < "$T/jg.cli" | tr -d ' ')" "0:0" "  …a stub word: exit 0, nothing said"
echo "the run jobs' folder (quiet-dispatch): a run's plist outside LaunchAgents, loaded again at each login"
cat > "$T/jl.py" <<'PY'
import importlib.machinery, importlib.util, io, os, plistlib, sys
ld = importlib.machinery.SourceFileLoader("jobguard", sys.argv[1] + "/jobguard.py")
jg = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(jg)
T, RH = sys.argv[2], sys.argv[3]
H = os.environ["HOME"]
print(jg.jobs_dir() == H + "/.local/state/wharf-runs/jobs", jg.plist_dirs() == [H + "/.local/state/wharf-runs/jobs", H + "/Library/LaunchAgents"])
print(jg.refusal("launchctl", RH + "/.local/state/wharf-runs/jobs/org.example.never-written.plist"),
      jg.refusal("launchctl", H + "/.local/state/wharf-runs/jobs/org.example.x.plist") is not None)
# the loader: written once, the same again, rewritten when its program moves; never for a stub, the shim or a temp HOME
lh = T + "/lh"
# a temp folder's HOME: one spelt under /tmp, whatever folder this suite's $T is in (a CI runner's is not a temp root);
# the guard refuses before any write, so nothing is made there
th = "/tmp/jobguard-loader-never-%d" % os.getpid()
print(jg.ensure_loader(T + "/lc", "org.example.claude.jobs-load", ["/x/dispatch", "--load-jobs"], home=lh),
      jg.ensure_loader(sys.argv[1] + "/systemd-launchctl", "org.example.claude.jobs-load", ["/x/dispatch"], home=lh),
      jg.ensure_loader("launchctl", "org.example.claude.jobs-load", ["/x/dispatch", "--load-jobs"], home=th),
      os.path.exists(lh + "/Library/LaunchAgents/org.example.claude.jobs-load.plist") or os.path.exists(th))
jg.in_temp = lambda p: False   # the suite's HOME is a temp folder: stand the real home's road in
print(jg.ensure_loader("launchctl", "org.example.claude.jobs-load", ["/x/claude-host", "/x/dispatch", "--load-jobs"], home=lh),
      jg.ensure_loader("launchctl", "org.example.claude.jobs-load", ["/x/claude-host", "/x/dispatch", "--load-jobs"], home=lh),
      jg.ensure_loader("launchctl", "org.example.claude.jobs-load", ["/x/dispatch", "--load-jobs"], home=lh),
      jg.ensure_loader("launchctl", "org.example.claude.jobs-load", ["/y/dispatch", "--load-jobs"], home=lh))
la = lh + "/Library/LaunchAgents"
open(la + "/org.old.claude.jobs-load.plist", "w").write("old")
print(jg.ensure_loader("launchctl", "org.example.claude.jobs-load", ["/y/dispatch", "--load-jobs"], home=lh,
                       drop=["org.old.claude.jobs-load"]),
      sorted(os.listdir(la)), [n for n in os.listdir(jg.jobs_dir(lh)) if "tmp" in n])
d = plistlib.load(open(lh + "/Library/LaunchAgents/org.example.claude.jobs-load.plist", "rb"))
print(d["ProgramArguments"], d["RunAtLoad"], "StartInterval" in d, "StartCalendarInterval" in d,
      d["StandardOutPath"] == lh + "/Library/Logs/claude-weekly/jobs-load.log")
PY
python3 "$T/jl.py" "$B" "$T" "$RH" > "$T/jl.out" 2>&1
check "$(sed -n 1p "$T/jl.out")" "True True" "  the folder: HOME's .local/state/wharf-runs/jobs, read before LaunchAgents (a plist written before this change)"
check "$(sed -n 2p "$T/jl.out")" "None True" "  the guard: a plist in the real user's run jobs' folder may load; a temp HOME's still refused"
check "$(sed -n 3p "$T/jl.out")" "None None None False" "  the login loader: nothing for a stub, the shim, or a temp folder's HOME (launchd never reads one)"
check "$(sed -n 4p "$T/jl.out")" "written same same written" "  …written where absent, left when the same or the same behind its launcher (a launcher that did not answer once never rewrites it bare), rewritten when its program moves"
check "$(sed -n 5p "$T/jl.out")" "same ['org.example.claude.jobs-load.plist'] []" "  …the previous prefix's loader dropped (one per login), its temp file made outside LaunchAgents and none left"
check "$(sed -n 6p "$T/jl.out")" "['/y/dispatch', '--load-jobs'] True False False True" "  …a RunAtLoad job, no timer: it runs once per login, logging beside the runs"
# load: a stub launchctl that holds `held` and records the rest; the folder's plists by age and by name
JL="$T"/jlh/.local/state/wharf-runs/jobs; mkdir -p "$JL"   # a home of its own: the claims above left theirs in HOME's
cat > "$T/jlc" <<EOF
#!/bin/sh
echo "\$*" >> "$T/jlc.calls"
case "\$1 \$2" in "print gui/$U/org.example.claude.dispatch.repo.held.209901010101") exit 0;; print*) exit 113;; esac
exit 0
EOF
chmod +x "$T/jlc"; : > "$T/jlc.calls"
for l in pend.209901010101 held.209901010101 young.209901010101; do
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>Label</key><string>org.example.claude.dispatch.repo.%s</string><key>RunAtLoad</key><true/></dict></plist>\n' "$l" > "$JL/org.example.claude.dispatch.repo.$l.plist"
done
printf '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>Label</key><string>org.example.other</string></dict></plist>\n' > "$JL/org.example.misnamed.plist"
touch -t 202601010000 "$JL"/*pend* "$JL"/*held* "$JL"/*misnamed*
t0=$(date +%s)
HOME="$T/jlh" python3 "$B/jobguard.py" load "$T/jlc" "gui/$U" --min-age 3 > "$T/jl.load" 2>&1; rc=$?
t1=$(date +%s)
has "$T/jl.load" "jobs-load: org.example.claude.dispatch.repo.pend.209901010101 loaded" "  load: a plist launchd does not hold is bootstrapped, as LaunchAgents' was at login"
has "$T/jlc.calls" "bootstrap gui/$U $JL/org.example.claude.dispatch.repo.pend.209901010101.plist" "  …from where it sits"
hasnt "$T/jlc.calls" "bootstrap gui/$U $JL/org.example.claude.dispatch.repo.held" "  …never one launchd holds (its writer's, or this login's already)"
check "$(grep -n "young" "$T/jlc.calls" | head -1 | cut -d: -f1) $(grep -c 'print gui' "$T/jlc.calls")" "4 3" \
  "  …and one younger than the age only on its second look, once it is old enough (a writer's, between its write and its own bootstrap)"
check "$([ $((t1 - t0)) -ge 3 ] && [ $((t1 - t0)) -le 30 ] && echo waited)" "waited" "  …the pass waiting for it, about the age"
has "$T/jl.load" "org.example.misnamed.plist — its Label does not read as its name; not loaded" "  …nor one whose Label is not its name"
check "$rc" "1" "  …which makes the pass exit 1"
: > "$T/jlc.calls"
rm -f "$JL"/*.plist; : > "$T/jlc.calls"
printf '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>Label</key><string>org.example.claude.dispatch.repo.ahead.209901010101</string></dict></plist>\n' > "$JL/org.example.claude.dispatch.repo.ahead.209901010101.plist"
touch -t 209901010000 "$JL/org.example.claude.dispatch.repo.ahead.209901010101.plist"
t0=$(date +%s); HOME="$T/jlh" python3 "$B/jobguard.py" load "$T/jlc" "gui/$U" --min-age 3 > "$T/jl.load" 2>&1; t1=$(date +%s)
has "$T/jlc.calls" "bootstrap gui/$U $JL/org.example.claude.dispatch.repo.ahead.209901010101.plist" "  a plist dated ahead of the clock (a clock stepped back since): loaded, never young for good"
has "$T/jl.load" "ahead of the clock — taken as old" "  …and said"
check "$([ $((t1 - t0)) -lt 3 ] && echo quick)" "quick" "  …with no wait"
: > "$T/jlc.calls"
HOME="$T/jlh" python3 "$B/jobguard.py" load "$B/systemd-launchctl" "gui/$U" > "$T/jl.load" 2>&1
check "$?:$(wc -c < "$T/jlc.calls" | tr -d ' ')" "0:0" "  load with systemd-launchctl: nothing (its timers outlive a reboot, its ended units' plists are kept on purpose)"
python3 "$B/jobguard.py" load "$T/jlc" "gui/$U" --min-age x > /dev/null 2>&1; check "$?" "2" "  a bad --min-age: usage, exit 2"
# the shim with its commands real: a recording systemctl and systemd-run first on PATH (bare words, so judged real);
# the guard refuses before either is run, so the user manager is never reached
mkdir -p "$T/realrec"
for n in systemctl systemd-run; do printf '#!/bin/sh\necho "%s $*" >> "%s"\n' "$n" "$T/realrec.calls" > "$T/realrec/$n"; chmod +x "$T/realrec/$n"; done
: > "$T/realrec.calls"
env -u SYSTEMD_LAUNCHCTL_SYSTEMCTL -u SYSTEMD_LAUNCHCTL_RUN PATH="$T/realrec:$PATH" "$SL" bootstrap "gui/$U" "$T/once.plist" 2> "$T/err"
check "$?" 5 "  systemd-launchctl, its commands real: a temp HOME's plist refused, exit 5 (launchctl's failure)"
has "$T/err" "refused: launchctl bootstrap of $T/once.plist — not under $RH/Library/LaunchAgents" "  …one line naming the plist and the real home"
check "$(wc -l < "$T/err" | tr -d ' ')" 1 "  …one line"
env -u SYSTEMD_LAUNCHCTL_SYSTEMCTL SYSTEMD_LAUNCHCTL_RUN="$T/stub/systemd-run" PATH="$T/realrec:$PATH" "$SL" bootstrap "gui/$U" "$T/once.plist" 2> "$T/err"
check "$?" 5 "  …refused too with only systemd-run stubbed (systemctl real)"
env -u SYSTEMD_LAUNCHCTL_SYSTEMCTL -u SYSTEMD_LAUNCHCTL_RUN PATH="$T/realrec:$PATH" "$SL" bootstrap "gui/$U" "$RH/Library/LaunchAgents/org.example.never-written.plist" 2> "$T/err"
check "$?" 5 "  the same rule for its unit folder: a plist path in the real LaunchAgents, the units in a temp folder, refused"
has "$T/err" "refused: systemd-launchctl's unit folder $UN — not under $RH/.config/systemd/user" "  …naming the unit folder and the real home's"
env -u SYSTEMD_LAUNCHCTL_RUN PATH="$T/realrec:$PATH" "$SL" bootstrap "gui/$U" "$T/once.plist" 2> "$T/err"
check "$?" 5 "  a transient unit with only systemctl stubbed: refused (systemd-run would run real)"
check "$(wc -c < "$T/realrec.calls" | tr -d ' ')" 0 "  …and neither real command was ever run"
LG=org.example.claude.guard-timer
mkplist "$T/gt.plist" "{'Label': '$LG', 'ProgramArguments': ['/x/dispatch', '--sweep'], 'StartInterval': 600}"
: > "$T/sd.calls"; env -u SYSTEMD_LAUNCHCTL_RUN PATH="$T/realrec:$PATH" "$SL" bootstrap "gui/$U" "$T/gt.plist"
check "$?" 0 "  a timer's plist with only systemctl stubbed: loads (its bootstrap never runs systemd-run)"
has "$T/sd.calls" "systemctl --user enable --now $LG.timer" "  …through the stub"
"$SL" bootout "gui/$U/$LG" > /dev/null 2>&1
mkplist "$T/gk.plist" "{'Label': 'org.example.guard-keep', 'ProgramArguments': ['/x/keel'], 'RunAtLoad': True, 'KeepAlive': True}"
: > "$T/sd.calls"; env -u SYSTEMD_LAUNCHCTL_RUN PATH="$T/realrec:$PATH" "$SL" bootstrap "gui/$U" "$T/gk.plist"
check "$?" 0 "  a KeepAlive plist with only systemctl stubbed: loads (a standing job's bootstrap never runs systemd-run)"
has "$T/sd.calls" "systemctl --user enable org.example.guard-keep.service" "  …through the stub"
"$SL" bootout "gui/$U/org.example.guard-keep" > /dev/null 2>&1
for d in 1 "'yes'" "{}"; do
  mkplist "$T/gk2.plist" "{'Label': 'org.example.guard-keep2', 'ProgramArguments': ['/x/keel'], 'RunAtLoad': True, 'KeepAlive': $d}"
  : > "$T/sd.calls"; env -u SYSTEMD_LAUNCHCTL_RUN PATH="$T/realrec:$PATH" "$SL" bootstrap "gui/$U" "$T/gk2.plist" 2>/dev/null
  check "$?:$(grep -c . "$T/sd.calls")" "5:0" "  KeepAlive $d (no standing job: the transient road) with only systemctl stubbed: refused, as the shim would run systemd-run"
done
: > "$T/sd.calls"; "$SL" bootstrap "gui/$U" "$T/once.plist"; check "$?" 0 "  both commands stubbed: the same plist loads (the guard does not apply)"
"$SL" bootout "gui/$U/$L1" > /dev/null 2>&1

echo "node boot sweep: unit text, update rewrite, boot with poll unloaded, loaded long after boot"
cat > "$T/timer_eval.py" <<'PY'
"""When a .timer file fires, as systemd 255's timer_enter_waiting and timer_coldplug arm it.
FILE MANAGER_START TIMER_LOADED UNTIL [RELOAD ...], in seconds: prints the fire times up to UNTIL; a run takes 120 s."""
import sys
from pathlib import Path

RUN = 120
ONCE = ("OnStartupSec", "OnActiveSec")
spec, in_timer = [], False
for raw in Path(sys.argv[1]).read_text().splitlines():
    key, _, val = raw.strip().partition("=")
    if key.startswith("["):
        in_timer = key == "[Timer]"
    elif in_timer and key in ONCE + ("OnUnitActiveSec",):
        spec.append((key, int(val)))
manager, loaded, until = map(int, sys.argv[2:5])
reloads = sorted(map(int, sys.argv[5:]))
now, last, spent, armed, fires = loaded, None, set(), loaded, []
while True:
    due = []
    for key, val in spec:
        base = {"OnStartupSec": manager, "OnActiveSec": armed, "OnUnitActiveSec": last}[key]
        if key in spent or base is None:
            continue
        if key in ONCE and last is not None and base + val < now:
            spent.add(key)   # a one-time trigger already past, once the timer has fired
        else:
            due.append(base + val)
    if not due:
        break
    at = max(now, min(due))
    while reloads and reloads[0] < now:
        reloads.pop(0)   # it met a run: the timer was not waiting, so nothing is armed again
    if reloads and reloads[0] < at:
        now = armed = reloads.pop(0)   # a reload keeps no spent mark, and counts OnActiveSec from now
        spent = set()
        continue
    if at > until:
        break
    fires.append(at)
    last, now, armed = at, at + RUN, loaded
print(*fires)
PY
fires() { python3 "$T/timer_eval.py" "$@"; }
line()  { check "$(grep -cxF -- "$2" "$1")" 1 "$3"; }   # a whole line: OnActiveSec=600 holds the text OnActiveSec=60
QS="$UN/org.example.claude.queue-sweep.timer"
printf '[Timer]\nOnActiveSec=60\nOnUnitActiveSec=600\n' > "$T/short.timer"
check "$(fires "$T/short.timer" 0 0 1600 900)" "60 660 960 1560" "  the model: a reload at 900 s re-arms a short OnActiveSec= (an extra run at 960 s)"

# Unit text: OnStartupSec on a StartInterval plist, clamping, an invalid one left out, and untouched peers.
LB=org.example.claude.boot-unit
mkplist "$T/boot-ok.plist" "{'Label': '$LB', 'ProgramArguments': ['/x/dispatch', '--sweep'], 'StartInterval': 600, 'OnStartupSec': 60}"
"$SL" bootstrap "gui/$U" "$T/boot-ok.plist"; check "$?" 0 "  StartInterval + OnStartupSec: bootstrap exit 0"
line "$UN/$LB.timer" "OnStartupSec=60" "  renders OnStartupSec=60"
line "$UN/$LB.timer" "OnActiveSec=600" "  keeps OnActiveSec=600"
line "$UN/$LB.timer" "OnUnitActiveSec=600" "  keeps OnUnitActiveSec=600"
hasnt "$UN/$LB.timer" "OnBootSec=" "  no OnBootSec="
"$SL" bootout "gui/$U/$LB" > /dev/null 2>&1

mkplist "$T/boot-clamp.plist" "{'Label': '$LB', 'ProgramArguments': ['/x/dispatch', '--sweep'], 'StartInterval': 600, 'OnStartupSec': 900}"
"$SL" bootstrap "gui/$U" "$T/boot-clamp.plist" > /dev/null
line "$UN/$LB.timer" "OnStartupSec=600" "  OnStartupSec past StartInterval is clamped to StartInterval"
"$SL" bootout "gui/$U/$LB" > /dev/null 2>&1

for bad in 0 -5 True "'bad'"; do
  mkplist "$T/boot-bad.plist" "{'Label': '$LB', 'ProgramArguments': ['/x/dispatch', '--sweep'], 'StartInterval': 600, 'OnStartupSec': $bad}"
  "$SL" bootstrap "gui/$U" "$T/boot-bad.plist" > /dev/null
  hasnt "$UN/$LB.timer" "OnStartupSec=" "  invalid OnStartupSec ($bad) is left out"
  line "$UN/$LB.timer" "OnActiveSec=600" "  …the interval alone"
  "$SL" bootout "gui/$U/$LB" > /dev/null 2>&1
done

LO=org.example.claude.other-timer
mkplist "$T/other-timer.plist" "{'Label': '$LO', 'ProgramArguments': ['/x/other'], 'StartInterval': 600}"
"$SL" bootstrap "gui/$U" "$T/other-timer.plist" > /dev/null
line "$UN/$LO.timer" "OnActiveSec=600" "  other StartInterval timer keeps OnActiveSec=600"
line "$UN/$LO.timer" "OnUnitActiveSec=600" "  and OnUnitActiveSec=600"
hasnt "$UN/$LO.timer" "OnStartupSec=" "  and has no OnStartupSec="
check "$(fires "$UN/$LO.timer" 0 0 1300) $(fires "$UN/$LO.timer" 0 3600 4300)" "600 1200 4200" \
  "  other timer fires every 600 s from its load, at boot and at t=3600 s"
"$SL" bootout "gui/$U/$LO" > /dev/null 2>&1

LCAL=org.example.claude.cal-only
mkplist "$T/cal-only.plist" "{'Label': '$LCAL', 'ProgramArguments': ['/x/cal'], 'StartCalendarInterval': {'Hour': 4, 'Minute': 0}, 'OnStartupSec': 60}"
"$SL" bootstrap "gui/$U" "$T/cal-only.plist" > /dev/null
hasnt "$UN/$LCAL.timer" "OnStartupSec=" "  StartCalendarInterval-only job ignores OnStartupSec"
"$SL" bootout "gui/$U/$LCAL" > /dev/null 2>&1

# Mac launchctl road: sweep plist omits OnStartupSec (Mac launchd jobs keep their present times).
printf '#!/bin/sh\n[ "$1" = print ] && exit 113\nexit 0\n' > "$T/mac-lc"; chmod +x "$T/mac-lc"
rm -f "$LA/org.example.mac.queue-sweep.plist"
python3 "$QB" jobs --cap 3 --launchctl "$T/mac-lc" --prefix org.example.mac --jobbin "$B/dispatch" --host mac1 > /dev/null
check "$(python3 -c 'import plistlib, sys; print("OnStartupSec" in plistlib.load(open(sys.argv[1], "rb")))' "$LA/org.example.mac.queue-sweep.plist")" \
  "False" "  non-systemd (Mac launchctl) sweep plist omits OnStartupSec"
rm -f "$LA/org.example.mac.queue-sweep.plist"

# Existing node update road: an old sweep plist (identical except missing OnStartupSec) is rewritten by dispatch-queue jobs.
"$SL" bootout "gui/$U/org.example.claude.queue-sweep" > /dev/null 2>&1
"$SL" bootout "gui/$U/org.example.claude.queue-poll" > /dev/null 2>&1
rm -f "$LA/org.example.claude.queue-sweep.plist" "$LA/org.example.claude.queue-poll.plist" \
  "$SD"/org.example.claude.queue-sweep.* "$SD"/org.example.claude.queue-poll.*
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" jobs "${QC[@]}" > /dev/null
"$SL" bootout "gui/$U/org.example.claude.queue-sweep" > /dev/null 2>&1
python3 -c 'import plistlib, sys; p = plistlib.load(open(sys.argv[1], "rb")); p.pop("OnStartupSec"); plistlib.dump(p, open(sys.argv[1], "wb"))' "$LA/org.example.claude.queue-sweep.plist"
"$SL" bootstrap "gui/$U" "$LA/org.example.claude.queue-sweep.plist" > /dev/null
hasnt "$QS" "OnStartupSec=" "  pre-update node starts with no OnStartupSec="
: > "$T/sd.calls"
out=$(python3 "$QB" jobs "${QC[@]}"); check "$?" 0 "  dispatch-queue jobs updates existing sweep unit: exit 0"
line "$QS" "OnStartupSec=60" "  rewritten .timer has OnStartupSec=60"
line "$QS" "OnUnitActiveSec=600" "  rewritten .timer keeps OnUnitActiveSec=600"
check "$(python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb")).get("OnStartupSec"))' "$LA/org.example.claude.queue-sweep.plist")" \
  "60" "  rewritten plist records OnStartupSec=60"
has "$T/sd.calls" "systemctl --user enable --now org.example.claude.queue-sweep.timer" "  re-bootstrapped through systemd-launchctl"
: > "$T/sd.calls"
out=$(python3 "$QB" jobs "${QC[@]}"); check "$out" "" "  second jobs call after update is a no-op"
hasnt "$T/sd.calls" "enable" "  no second reload"

# Boot with the poll unloaded: timer fires within 2 min of user-manager startup, sweep reloads poll and claims work.
rm_own "$JD"/*.plist
rm -f "$SD"/*.active "$SD"/*.loaded "$LA/org.example.claude.queue-poll.plist" "$UN/org.example.claude.queue-poll.timer" "$UN/org.example.claude.queue-poll.service"
touch "$SD/org.example.claude.queue-sweep.timer.active"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-12-26-boot1 "${QC[@]}" > /dev/null
check "$(fires "$QS" 0 0 1300)" "60 600 1200" "  boot (t=0): the sweep fires at 60 s (within 2 min), then every 10 min"
check "$(fires "$QS" 0 0 1300 200 900)" "60 660 1260" "  a daemon-reload while the timer waits adds no sweep"
: > "$T/sd.calls"
out=$(python3 "$QB" sweep "${QC[@]}" 2>&1); check "$?" 0 "  boot sweep runs: exit 0"
check "$([ -f "$LA/org.example.claude.queue-poll.plist" ] && echo y):$([ -f "$UN/org.example.claude.queue-poll.timer" ] && echo y)" \
  "y:y" "  boot sweep reloads the previously unloaded queue-poll plist and timer"
check "$(python3 -c 'import plistlib, sys; print("OnStartupSec" in plistlib.load(open(sys.argv[1], "rb")))' "$LA/org.example.claude.queue-poll.plist")" \
  "False" "  queue-poll plist omits OnStartupSec (keeps its 60 s StartInterval)"
line "$UN/org.example.claude.queue-poll.timer" "OnActiveSec=60" "  queue-poll timer has OnActiveSec=60"
line "$UN/org.example.claude.queue-poll.timer" "OnUnitActiveSec=60" "  queue-poll timer has OnUnitActiveSec=60"
has "$T/sd.calls" "systemctl --user enable --now org.example.claude.queue-poll.timer" "  queue-poll timer enabled and started"
has "$T/sd.calls" "systemd-run --user --unit org.example.claude.dispatch.repo.boot1.q" "  boot sweep claims queued work at once"

# Boot with network/queue unreachable: sweep handles failure cleanly, still reloads poll, next sweep stays on time.
"$SL" bootout "gui/$U/org.example.claude.queue-poll" > /dev/null 2>&1
rm_own "$JD"/*.plist
rm -f "$LA/org.example.claude.queue-poll.plist" "$SD"/*.active "$SD"/*.loaded
touch "$SD/org.example.claude.queue-sweep.timer.active"
echo "$T/no-network.git" > "$(cfg_own wharf-runs/queue-repo)"
: > "$T/sd.calls"
out=$(python3 "$QB" sweep "${QC[@]}" 2>&1); check "$?" 0 "  boot sweep with unreachable queue: exit 0"
echo "$out" | grep -q "queue unreachable"; check "$?" 0 "  reports queue unreachable"
has "$T/sd.calls" "systemctl --user enable --now org.example.claude.queue-poll.timer" "  still reloads queue-poll even when network is down"
check "$(fires "$QS" 0 0 700)" "60 600" "  the next sweep stays on time: the failed one left its timer as it was"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"

# Job loaded long after boot (t=3600 s): one sweep at once, which sweep.lock keeps from overlapping (below), then every 600 s.
"$SL" bootout "gui/$U/org.example.claude.queue-sweep" > /dev/null 2>&1
rm -f "$LA/org.example.claude.queue-sweep.plist"
: > "$T/sd.calls"
python3 "$QB" jobs "${QC[@]}" > /dev/null; check "$?" 0 "  sweep loaded long after boot: exit 0"
check "$(fires "$QS" 0 3600 4900)" "3600 4200 4800" "  loaded at t=3600 s: one sweep at once, then every 10 min"

# Overlap guard: a sweep started while another holds sweep.lock skips cleanly and never overlaps.
cat > "$T/hold_sweep_lock.py" <<'PY'
import fcntl, subprocess, sys
from pathlib import Path
lock = Path(sys.argv[1])
lock.parent.mkdir(parents=True, exist_ok=True)
with open(lock, "a") as f:
    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    r = subprocess.run(sys.argv[2:], capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    sys.exit(r.returncode)
PY
out=$(python3 "$T/hold_sweep_lock.py" "$HL/Caches/run-seed/queue/sweep.lock" python3 "$QB" sweep "${QC[@]}" 2>&1)
check "$?" 0 "  overlapping sweep while sweep.lock is held: exit 0"
echo "$out" | grep -q "another sweep is still running; skipped"; check "$?" 0 "  skips cleanly instead of overlapping"

"$SL" bootout "gui/$U/org.example.claude.queue-sweep" > /dev/null 2>&1
"$SL" bootout "gui/$U/org.example.claude.queue-poll" > /dev/null 2>&1

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }

"""check's watch on whoever started it; internal, never a second command.

  check_owner.py <check's pid> <out>

A check that runs scripts here must not outlive its caller (checks-ci-only, 2026-12-22: a landing's check went on for two
hours after its session had ended, one of six whole suites on that Mac). bin/check runs each script in a process group of
its own, so nothing that ends the session's group reaches it. This process, a session of its own for the same reason, ends:

  the owner ends     <out>/.check-owner-ended names it and check gets USR1: its trap stops what it runs (INTERRUPTED).
  check itself dies  past its traps (SIGKILL): what it left running, named in <out>/.check-running, is stopped here.
  check ends         nothing to do.

The owner is the nearest ancestor that is no shell and no wrapper: the claude, codex or agy process, run-vendor, a python
caller. A check started detached has none left and takes CLAUDE_PID, the session the CLI names to its Bash calls. A
session that restarts under the same id (a reloaded window) is followed to its new process: GRACE seconds to show itself.
A person's `nohup check &` outside any session or unattended run asked to outlive its terminal, and is left alone. Where
`ps` is refused (a vendor's sandbox) nothing tells an owner from a shell that returns, so nothing is watched. A
`check --main-red` compare is not watched itself: it is the owner of the checks it starts.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

# a login shell's comm starts with `-`; sudo and login stand between a terminal and its shell
WRAPPERS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "nohup", "env", "timeout", "gtimeout", "caffeinate", "nice",
            "time", "login", "sudo", "su", "setsid", "script"}
# what adopts an orphan: pid 1, and on Linux the login's own `systemd --user`, whose pid is not 1
REAPERS = {"systemd", "init", "launchd"}
UNATTENDED = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")


def seconds(name: str, default: float) -> float:
    """The suites' knob, the default on anything that is no positive number."""
    try:
        v = float(os.environ.get(name) or default)
    except ValueError:
        return default
    return v if v > 0 else default


POLL, GRACE = seconds("CHECK_OWNER_POLL", 5.0), seconds("CHECK_OWNER_GRACE", 60.0)


def ps(field: str, pid: int) -> str:
    try:
        return subprocess.run(["ps", "-o", field + "=", "-p", str(pid)], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, errors="replace", timeout=10, env=dict(os.environ, LC_ALL="C", TZ="UTC")).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def lives(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def read(field: str, pid: int) -> str:
    """ps's answer, asked up to three times while PID lives: on a loaded Mac one ask times out and says nothing."""
    for _ in range(3):
        said = ps(field, pid)
        if said or not lives(pid):
            return said
        time.sleep(0.2)
    return ""


def runs(pid: int, start: str) -> bool:
    """Whether PID still runs as the process that began at START; a start that does not read is no proof it ended."""
    if not lives(pid):
        return False
    if ps("stat", pid).startswith("Z"):
        return False
    now = ps("lstart", pid)
    return not start or not now or now == start


def owner(check: int) -> int:
    """The pid to watch, 0 for none."""
    pid = check
    for _ in range(64):
        above = read("ppid", pid)
        if not above.isdigit():
            if not lives(pid):
                break   # a shell that returned meanwhile: the session's own pid is asked
            return 0   # ps refused: nothing to judge by
        pid = int(above)
        if pid <= 1:
            break
        comm = os.path.basename(read("comm", pid)).lstrip("-")
        if comm in REAPERS:
            break
        if comm and comm not in WRAPPERS:   # one that does not read is no owner: look further up
            return pid
    named = os.environ.get("CLAUDE_PID", "")
    return int(named) if named.isdigit() and int(named) > 1 and runs(int(named), "") else 0


def resumed() -> int:
    """The live process of CLAUDE_CODE_SESSION_ID in its login's session registry, else 0."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    for f in (home / "sessions").glob("*.json") if sid else ():
        try:
            row = json.loads(f.read_text())
            pid = int(row["pid"]) if row.get("sessionId") == sid else 0
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
        if pid > 1 and runs(pid, ""):
            return pid
    return 0


def stop_left(out: Path) -> None:
    """What a killed check left running: `<pid>` its CI helper, `-<pid>` a script's group. TERM, 10 s, then KILL."""
    try:
        left = int((out / ".check-running").read_text())
    except (OSError, ValueError):
        return
    if abs(left) <= 1:
        return
    for sig, wait in ((signal.SIGTERM, 10.0), (signal.SIGKILL, 0.0)):
        try:
            os.kill(left, sig)
            end = time.monotonic() + wait
            while time.monotonic() < end:
                time.sleep(0.2)
                os.kill(left, 0)
        except OSError:
            return


def main() -> int:
    check, out = int(sys.argv[1]), Path(sys.argv[2])
    if os.getppid() != check:
        return 0
    os.setsid()
    pid = owner(check)
    detached = signal.getsignal(signal.SIGHUP) == signal.SIG_IGN
    if detached and not os.environ.get("CLAUDE_PID") and not any(os.environ.get(k) for k in UNATTENDED):
        pid = 0
    start, gone = ps("lstart", pid) if pid else "", None
    while True:
        time.sleep(POLL)
        if os.getppid() != check:   # the only child whose parent can change is one whose check ended
            stop_left(out)
            return 0
        if not pid or runs(pid, start):
            gone = None
            continue
        again = resumed()
        if again:
            pid, start, gone = again, ps("lstart", again), None
            continue
        gone = gone or time.monotonic()
        if os.environ.get("CLAUDE_CODE_SESSION_ID") and time.monotonic() - gone < GRACE:
            continue
        try:
            (out / ".check-owner-ended").write_text("%d\n" % pid)
        except OSError:
            pass
        os.kill(check, signal.SIGUSR1)
        pid = 0   # said once; what follows is check's trap, or its death


if __name__ == "__main__":
    sys.exit(main())

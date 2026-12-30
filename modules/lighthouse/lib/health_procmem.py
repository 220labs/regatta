"""The daily health pass's macOS process-footprint reading (no writes).

Linux is quietly n/a: RSS there is a different measurement from macOS's MEM,
which includes compressed/swapped memory. HEALTH_TOP_CMD lets the suite exercise
the macOS reader anywhere. Both commands are bounded, including their children.
Logs go to stderr; stdout holds only a stable post_once reason (no moving sizes).
Exit: 0 ok, 10 warn, 20 alarm, 30 blind, 40 n/a. Distinct codes keep an
unexpected Python failure (1) from reading as warn. Nothing restarts a process.
"""
import math
import os
import re
import signal
import subprocess
import sys


def bounded(args: list[str], seconds: float) -> str:
    """Stop waiting even if a kernel call never returns; leave no pipe to health."""
    try:
        p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, start_new_session=True)
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    try:
        out, err = p.communicate(timeout=seconds)
    except subprocess.TimeoutExpired as exc:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        # No wait/communicate: a process stuck in the kernel may not die yet.
        raise ValueError("no answer in %g s" % seconds) from exc
    if p.returncode:
        raise ValueError("exit %s: %s" % (p.returncode, err.decode("utf-8", "replace")[:400].strip()))
    return out.decode("utf-8", "replace")


def memory(text: str) -> float:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([BKMG])[+-]?", text)
    if not m:
        raise ValueError("unreadable MEM: " + text)
    n = float(m[1]) * 1024 ** "BKMG".index(m[2])
    if not math.isfinite(n):
        raise ValueError("non-finite MEM")
    return n


def processes(text: str) -> list[tuple[float, int, str]]:
    rows, header = [], False
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.split() == ["PID", "COMMAND", "MEM"]:
            header = True
            continue
        if not header:
            continue
        m = re.fullmatch(r"\s*(\d+)\s+(.+?)\s+(\S+)\s*", line)
        if not m:
            raise ValueError("unreadable top process row")
        if int(m[1]) == 0:   # macOS kernel_task is not a process to restart.
            continue
        name = "".join(c if c.isprintable() and c != "·" else "?" for c in m[2])
        rows.append((memory(m[3]), int(m[1]), name))
    if not rows:
        raise ValueError("top gave no PID/COMMAND/MEM reading")
    return sorted(rows, key=lambda row: (-row[0], row[1]))


def top_rows(seconds: float) -> list[tuple[float, int, str]]:
    """top's largest footprints, largest first, or ValueError: the reading `main` judges, and dispatch-queue's
    memory alarm names a process from. macOS only (RSS elsewhere is another measurement) unless HEALTH_TOP_CMD."""
    top = os.environ.get("HEALTH_TOP_CMD")
    if sys.platform != "darwin" and not top:
        raise ValueError("no footprint reading off macOS")
    return processes(bounded([top or "/usr/bin/top", "-l", "1", "-o", "mem", "-n", "20",
                              "-stats", "pid,command,mem"], seconds))


def size(n: float) -> str:
    return "%.2f GiB" % (n / 1024 ** 3) if n >= 1024 ** 3 else "%.1f MiB" % (n / 1024 ** 2)


def swap() -> str:
    try:
        text = bounded([os.environ.get("HEALTH_SYSCTL_CMD") or "/usr/sbin/sysctl", "vm.swapusage"], 5)
        values = dict(re.findall(r"\b(total|used)\s*=\s*(\d+(?:\.\d+)?[BKMG])", text))
        return "swap %s used of %s" % (size(memory(values["used"])), size(memory(values["total"])))
    except (ValueError, KeyError):
        return "swap not read"


def main() -> int:
    if sys.platform != "darwin" and not os.environ.get("HEALTH_TOP_CMD"):
        print("procmem: n/a — macOS footprint watch", file=sys.stderr)
        return 40
    try:
        timeout = float(os.environ.get("HEALTH_TOP_TIMEOUT", "60"))
        if not 0 < timeout <= 86400:
            timeout = 60
    except ValueError:
        timeout = 60
    swap_text = swap()
    try:
        rows = top_rows(timeout)
    except ValueError as exc:
        why = " ".join(str(exc).split())
        print("procmem: not read — top %s; %s" % (why, swap_text), file=sys.stderr)
        print("top did not give a process footprint reading, so the process-memory watch is blind — run top -l 1 -o mem -n 20 -stats pid,command,mem by hand to see why")
        return 30
    warn, alarm = (float(x) for x in sys.argv[1:])
    n, pid, name = rows[0]
    level = 2 if n >= alarm * 1024 ** 3 else 1 if n >= warn * 1024 ** 3 else 0
    label = ("", "warn ", "ALARM ")[level]
    print("procmem: %s%s footprint — %s (pid %s; warn at %g GiB, alarm at %g); %s" %
          (label, size(n), name, pid, warn, alarm, swap_text), file=sys.stderr)
    for n, pid, name in rows[1:]:
        if n >= warn * 1024 ** 3:
            print("  procmem: %s%s footprint — %s (pid %s)" %
                  ("ALARM " if n >= alarm * 1024 ** 3 else "warn ", size(n), name, pid), file=sys.stderr)
    if level == 2:
        names = sorted("%s (pid %s)" % (name, pid) for n, pid, name in rows if n >= alarm * 1024 ** 3)
        print("process footprint is at or over %g GiB: %s; restart the named process to free its memory (for a launchd daemon: sudo killall <name>)" %
              (alarm, "; ".join(names)))
    return level * 10


if __name__ == "__main__":
    sys.exit(main())

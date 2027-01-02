"""check's time bound on one test file of a build or merge run; internal, never a second command.

  check_bound.py seconds <mark>              the bound the run's mark gives, nothing where none stands; `<s> ask`
                                             where it holds only if check's own read of the road says CI
  check_bound.py watch <pid> <seconds> <log> <said> <word>   stops the file (process group <pid>) still running at the
                                             bound: exit 3, or 4 where a case had failed by
                                             then; 0 where the file ended by itself

A merge run has one hour, and on 2026-12-22 one spent it on three runs of one slow test file: its resolved merge was lost
to the branch. So where the PR's CI runs the suites, run-vendor's merge_run leaves a mark in the worktree's git dir while
its session or turn works (mergeprompt's FILE_MARK, the bound and its own end in it), and `check --only <test file>` there
stops a file at the bound and leaves it to that CI. A session that merges main itself may bring the CI in, so where there
was none its mark says `ask`, and holds only where check then finds one. No flag carries the bound, so no run leaves it
out by accident: while the run works, every `--only` test file in its worktree is bounded, whoever calls (a person has
--local-why). A vendor's build or fix turn leaves a mark too, with a longer bound. Marks nest: each holds the one it
replaced in `enclosing`, and the newest live merge's bound counts, else the newest live build's. Elsewhere no check finds
a mark or has a bound.

A mark whose launcher is gone counts for nothing. The launcher is told by its start, on Linux /proc's, which no clock step
moves, else `ps`'s; where that does not read, when the mark is left or read (a loaded Mac, a sandbox without `ps`), it is
not gone: the mark stands while its pid lives, up to five minutes past the mark's own end. Past that end (the clock
jumped, a slow start) the bound is the smallest one, never none, and goes on for as long as the launcher still reads as
the same process. A sandbox with a process space of its own cannot see it: there the mark stands while a merge is open
or the mark explicitly names a build turn, up to the same five minutes. The build field never replaces the PID and
start checks where the launcher is visible; an unseen launcher's death is known only at that deadline, as for a merge.

watch sends TERM to the file's group and to its children in groups of their own, waits 10 s, and sends KILL. Then it
writes <said>: the failing cases the file had printed before the stop, one a line, so a real failure still counts. A helper
that left the file's process tree is found by WORD, which check puts in the file's environment, on Linux alone; on a Mac
one in a session of its own whose parent has ended is not stopped. Where `ps` is refused the tree does not read either.
"""
import calendar
import contextlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from check_owner import lives, read, runs

GRACE = 10.0
STOPPED = 3
STOPPED_RED = 4   # with a failing case printed before the stop
SCAN = 16 << 20   # bytes read at each end of a longer log: a file hung in a printing loop writes gigabytes
WORD = "CHECK_BOUND_RUN"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# a failing case's line: the house suites' and unittest's, TAP's, a cross mark, each behind a parallel suite's `[k]`. Fewer
# forms than check_compare knows: a line wrongly read as one holds the merge, one missed here is still red in the PR's CI
PREFIX = re.compile(r"^(?:\[[^\]]{1,20}\]\s+)+")
# (a total of none, `FAIL: 0, PASS: 3`, is no case, bar a label that starts so and has the house helpers' `expected [`; nor
# is a log's own `ERROR: connect (a.host)` or `Connecting ... FAIL`: unittest's have a test's name). pytest's: a case's own
# line, its summary's, and a file's marks
NONE = r"(?!(?:0+|(?i:none))\b(?!.*\[))"
NAME = r"(?:test\w*|(?:setUp|tearDown)(?:Class|Module))"
FAILED = re.compile(r"^(?:FAIL(?::\s*|\s+)" + NONE + r"(?P<a>\S.*)|"
                    r"ERROR: (?P<b>(?:" + NAME + r" \([\w<>.]+\)|\S+ \(unittest\.[\w.]+\))(?: [\[(].*)?)|"
                    r"not ok\b\s*(?P<c>(?!.*#\s*(?i:TODO|SKIP)\b).*)|[✗✘✖❌×]\s*" + NONE + r"(?P<d>\S.*)|"
                    r"(?P<e>" + NAME + r" \([^)]*\).*) \.\.\. (?:FAIL|ERROR)|(?:FAILED|ERROR) (?P<f>\S+\.py(?:::\S.*)?)|"
                    r"(?P<g>\S+\.py::\S.*?) (?:FAILED|ERROR)(?:\s+\[\s*\d+%\])?|"
                    r"(?P<h>\S+\.py) [.FEsxX]*[FE][.FEsxX]*(?:\s+\[\s*\d+%\])?)$")
PASSED = re.compile(r"^(?:ok\b|PASS\b|[✓✔])")
# unittest's verdict where its case printed something first (verbose: alone on its line, the case named on an earlier one),
# and its progress marks (not verbose). DOC: the second line of a case with a docstring
CASE = re.compile(r"^(test\w* \([^)]*\))")
DOC = re.compile(r"^\S.* \.\.\. (?:FAIL|ERROR)$")
LINE = 4000   # characters of a line the patterns read: past them some take the square of its length
LATE_S = 300   # how long a mark whose launcher is not read as running outlasts its end: a turn's clock starts after the mark's
VERDICT_S = 90   # a merge run's last seconds, kept for its verdict: a file started late is stopped before them


def space() -> str:
    """This process's pid namespace, nothing where the system has none (macOS)."""
    try:
        return os.readlink("/proc/self/ns/pid")
    except OSError:
        return ""


def leave(mark: Path, bound: int, run_s: int, ask: bool = False, *, build: bool = False, scope: str = "", enclosing: str = "") -> None:
    """Leave MARK for a run of at most RUN_S seconds that this process waits on. ASK: no CI was the road before the
    merge, which may bring one in, so check asks again. BUILD: a turn needs no open merge in another PID namespace.
    SCOPE and ENCLOSING are included before the one atomic replacement."""
    tmp = mark.with_name(".%s.%d" % (mark.name, os.getpid()))
    tmp.write_text(json.dumps({"seconds": bound, "until": time.time() + run_s, "pid": os.getpid(), "ask": ask,
                               "start": began(os.getpid()), "space": space(), "build": build, "scope": scope, "enclosing": enclosing}))
    tmp.replace(mark)


def ticks(pid: int) -> str:
    """PID's start in Linux's own count since the boot, which no clock step moves; nothing where there is none (macOS)."""
    try:
        return "ticks " + Path("/proc/%d/stat" % pid).read_text(errors="replace").rpartition(")")[2].split()[19]
    except (OSError, IndexError):
        return ""


def began(pid: int) -> str:
    return ticks(pid) or read("lstart", pid)


def same(start: str, now: str) -> bool:
    """Whether two starts are one process's, one of each kind being no proof that they are not; two of ps's are a second
    apart at most, as Linux works it out from the boot time."""
    if start.startswith("ticks") != now.startswith("ticks"):
        return True
    try:
        a, b = (calendar.timegm(time.strptime(" ".join(s.split()), "%a %b %d %H:%M:%S %Y")) for s in (start, now))
    except (ValueError, OverflowError):
        return start == now
    return abs(a - b) <= 1


def dead(row: dict) -> bool:
    """Only a launcher provably dead in this namespace; an unread start or another namespace is no proof."""
    if row.get("space") != space():
        return False
    pid, start = int(row.get("pid") or 0), str(row.get("start") or "")
    return pid <= 1 or not runs(pid, "") or bool(start and (now := began(pid)) and not same(start, now))


def _seconds(mark: Path, row: dict) -> int:
    """One scope's bound with its own launcher and deadline checks; 0 where it does not stand."""
    try:
        bound, left, pid = int(row["seconds"]), float(row["until"]) - time.time(), int(row["pid"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return 0
    if bound <= 0:
        return 0
    if row.get("space") == space():   # the launcher can be seen from here, or is gone
        start = str(row.get("start") or "")
        if pid <= 1 or not runs(pid, ""):
            return 0
        now = began(pid) if start else ""
        if not same(start, now) if now else left <= -LATE_S:
            return 0
    elif left <= -LATE_S or not (row.get("build") is True or (mark.parent.parent / "MERGE_HEAD").exists()):
        return 0
    left = float(row["until"]) - time.time()   # again: a slow ps took its time off it
    return max(1, min(bound, int(left - VERDICT_S)))


def active(mark: Path) -> tuple:
    """The newest live merge, else the newest live build, with that scope's bound and CI question."""
    build = (0, {})
    with contextlib.suppress(OSError, ValueError, TypeError, AttributeError, RecursionError):
        row = json.loads(mark.read_text())
        while row:
            if bound := _seconds(mark, row):
                if row.get("build") is not True:
                    return bound, row
                if not build[0]:
                    build = bound, row
            row = json.loads(row.get("enclosing") or "{}")
    return build


def seconds(mark: Path) -> int:
    """MARK's effective bound; a dead scope cannot hide its live enclosing build."""
    return active(mark)[0]


def asks(mark: Path) -> bool:
    """Whether the effective scope was left on a no (leave's ASK)."""
    return bool(active(mark)[1].get("ask"))


def children(tops: set[int]) -> set[int]:
    """The descendants of TOPS in one ps answer, a zombie left out; none where ps does not answer in three asks (on a
    loaded Mac one says nothing, and a full list is never empty)."""
    said = ""
    for again in range(3):
        time.sleep(0.2 if again else 0)
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            said = subprocess.run(["ps", "-axo", "pid=,ppid=,stat="], stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, errors="replace", timeout=10, env=dict(os.environ, LC_ALL="C")).stdout
        if said.strip():
            break
    below: dict[int, list[int]] = {}
    for line in said.splitlines():
        w = line.split()
        if len(w) >= 3 and w[0].isdigit() and w[1].isdigit() and not w[2].startswith("Z"):
            below.setdefault(int(w[1]), []).append(int(w[0]))
    found, left = set(), list(tops)
    while left:
        for pid in below.get(left.pop(), ()):
            if pid > 1 and pid not in found and pid != os.getpid():
                found.add(pid)
                left.append(pid)
    return found


def strays(word: str) -> set[int]:
    """The processes with WORD in their environment, wherever they went (Linux's /proc; none elsewhere)."""
    found = set()
    for env in Path("/proc").glob("[0-9]*/environ"):
        try:
            if ("%s=%s" % (WORD, word)).encode() in env.read_bytes().split(b"\0"):
                found.add(int(env.parent.name))
        except OSError:   # another login's, or gone
            continue
    return found - {os.getpid()}


def group_of(pid: int) -> int:
    try:
        return os.getpgid(pid)
    except OSError:
        return 0


def signalled(top: int, pids: set[int], sig: int) -> bool:
    """SIG to TOP's group (0 for none) and to those of PIDS outside it, once each: a second TERM would cut a clean-up short.
    Whether any of them was there to take it."""
    took = False
    if top:
        pids = {p for p in pids if group_of(p) != top}
    for send, pid in [(os.killpg, top)] * bool(top) + [(os.kill, p) for p in sorted(pids)]:
        try:
            send(pid, sig)
            took = True
        except OSError:   # gone, or on macOS a group whose last member is its unreaped leader
            pass
    return took


def failing(log: Path, size: int) -> list[str]:
    """The cases LOG's first SIZE bytes say failed (FAILED), each once, one line a case; past 2 SCAN bytes the middle is
    not read."""
    try:
        with log.open("rb") as f:
            text = f.read(min(size, 2 * SCAN))
            if size > 2 * SCAN:
                f.seek(size - SCAN)
                text = text[:SCAN] + b"\n" + f.read(SCAN).partition(b"\n")[2]   # never the tail's cut first line
    except OSError:
        return []
    lines = text.decode("utf-8", errors="replace").splitlines()
    found, last, above = [], {}, {}   # by `[k]`: the case named last, and the one the line above names
    for line in lines:
        text = ANSI.sub("", line).strip()
        k = PREFIX.match(text)
        k = k.group() if k else ""
        text, over = text[len(k):], above.pop(k, "")
        if set(text) <= set(".FEsxu") and set(text) & set("FE"):   # unittest's marks, however many
            found.append(last.get(k, "a case with no name"))
            continue
        text = text[:LINE]
        if PASSED.match(text):   # a passing case, whatever its label says
            continue
        case, m = CASE.match(text), FAILED.match(text)
        if case:
            last[k] = above[k] = case.group(1)
        if m:
            found.append(m[m.lastgroup] or "a case with no name")
        elif text in ("FAIL", "ERROR"):
            found.append(last.get(k, "a case with no name"))
        elif over and DOC.match(text):
            found.append(over)
    return list(dict.fromkeys(" ".join(f.split())[:200] for f in found))


def watch(top: int, bound: int, log: Path, said: Path, word: str) -> int:
    end = time.monotonic() + bound
    while time.monotonic() < end:
        time.sleep(min(0.5, max(0.0, end - time.monotonic())))
        if not lives(top):
            return 0
    pids = children({top}) | strays(word)
    try:
        size = log.stat().st_size   # what it prints as it is stopped is no failure
    except OSError:
        size = 0
    if not lives(top):   # it ended while ps was asked: its own exit code stands
        return 0
    signalled(top, pids, signal.SIGTERM)
    end = time.monotonic() + GRACE
    group = top   # it and PIDS lose what has ended: by the KILL that number may be another process's
    while time.monotonic() < end and signalled(group, pids, 0):
        time.sleep(0.2)
        pids = {p for p in pids if lives(p)}
        group = group if signalled(group, set(), 0) else 0
    pids |= children(pids | {top}) | strays(word)
    signalled(group, {p for p in pids if lives(p)}, signal.SIGKILL)
    cases = failing(log, size)   # after the stop, which no long log may delay
    try:
        said.write_text("".join("%s\n" % k for k in cases), encoding="utf-8")
    except OSError as ex:   # a full disk, a removed folder: the exit code says it all the same
        print("check_bound: %s" % ex, file=sys.stderr)
    return STOPPED_RED if cases else STOPPED


def main(argv: list[str]) -> int:
    if argv[:1] == ["seconds"] and len(argv) == 2:
        mark = Path(argv[1])
        ask, bound = asks(mark), seconds(mark)
        if bound:
            print(bound, *["ask"] * ask)
        return 0
    if argv[:1] == ["watch"] and len(argv) == 6 and int(argv[1]) > 1:
        return watch(int(argv[1]), int(argv[2]), Path(argv[3]), Path(argv[4]), argv[5])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

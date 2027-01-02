"""beside.py <title> <test file> [<title> <test file>]…: self-contained test files, a few at once (wharf-runs-test-time).

A suite that runs whole files one after another, each with a scratch HOME and config dir of its own, waits on one process at
a time. This starts them side by side, three at once or fewer where the runner's CPU quota is smaller (test_vendor.sh's
rule), and prints each file's title and whole output in the order given: whole
and unmarked, as ci_log.py reads a suite's cases, and check_compare.py numbers a label two files share by its place. Exit: how many files failed. Every file runs, a failed one before it or not.
TERM, INT or HUP, or the suite's own end, stops them and all they started, then prints what each had said; a job killed at
its timeout shows each one's last line, noted
every half minute (Notes). cases() does the same inside one file whose unittest cases each make their own fixture (test_check_ci.sh).
--notes <title> <file> <end file> <pid>: the notes alone, on a file another process writes, until it ended (lanes.sh).
--end <pid>…: stop these and all they started (lanes.sh).
"""
import contextlib
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
AT_ONCE = 3
NOTE_S = float(os.environ.get("BESIDE_NOTE_S") or 30)
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
END_S = 5   # a cut file's time to end by itself
cut = []   # the signal that stops this run, once one came


def width() -> int:
    if os.environ.get("WHARF_RUNS_CHECK_LANES") == "1":   # check.sh's word for one after another, to bisect a flake; a shard's job does not set it
        return 1
    sys.path.insert(0, str(HERE.parent / "lib"))
    import core_path
    hooks = core_path.find_hooks()
    if not hooks:
        return 1
    sys.path.insert(0, str(hooks))
    import cgroup
    return cgroup.pool_jobs(AT_ONCE)


class Notes:
    """How far each growing output got, a line of it every NOTE_S while it grows. ci_log.py takes a line with `fail` or
    `error` in it for a failed case, so a note never spells either."""

    def __init__(self):
        self.next, self.told = time.monotonic() + NOTE_S, {}

    def look(self, outs):
        """`outs`: (title, open file)…"""
        if time.monotonic() < self.next:
            return
        self.next = time.monotonic() + NOTE_S
        for title, out in outs:
            size = os.fstat(out.fileno()).st_size
            lines = os.pread(out.fileno(), 4096, max(0, size - 4096)).decode(errors="replace").splitlines()   # pread: the writer shares the offset
            if self.told.get(title) == size or not lines:
                continue
            self.told[title] = size
            note = f'  .. {title[:60]}: {size} bytes so far, at "{lines[-1].strip()[:160]}"'
            note = re.sub(r"(?i)(err|fai)(or|l)", r"\1-\2", note.encode("ascii", "replace").decode())
            os.write(1, note.encode() + b"\n")   # one write: a suite's own lines come beside it


def say(title, out, end=""):
    out.seek(0)
    text = out.read()
    if text and not text.endswith(b"\n"):   # a verdict or a title starts a line of its own, as ci_log.py reads it
        text += b"\n"
    sys.stdout.buffer.write(b"%s\n%s%s" % (title.encode(), text, end.encode()))
    sys.stdout.buffer.flush()
    out.close()


def listed():
    """{pid: (its parent, its start)} of every process that still runs, or None where ps does not say."""
    try:
        said = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid=", "-o", "stat=", "-o", "lstart="], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=10, check=False).stdout.decode(errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    rows = [line.split(None, 3) for line in said.splitlines()]
    return {int(r[0]): (int(r[1]), r[3]) for r in rows if len(r) == 4 and r[0].isdigit() and r[1].isdigit() and r[2][0] != "Z"} or None


def end(pids):
    """Stop these children, none of them waited for yet, and all they started: TERM, and KILL for what still runs END_S later.
    Each is held still first, and the list read again until it grows no more: one started since the last look is in it too."""
    rows = listed()
    left = {pid: rows[pid][1] for pid in pids if pid in rows} if rows else dict.fromkeys(pids)
    new, held = list(left), set()
    while rows and new:
        for pid in new:
            held.add(pid)
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGSTOP)
        rows, new = listed(), []
        more = list(left)
        while rows and more:
            up = more.pop()
            kin = {pid: start for pid, (parent, start) in rows.items() if parent == up and pid not in left}
            left.update(kin)
            new += kin
            more += kin
    for sig in (signal.SIGTERM, signal.SIGCONT, signal.SIGKILL):
        if sig == signal.SIGCONT and not held:
            continue
        for pid in left:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, sig)
        if held and sig == signal.SIGTERM:   # it waits for the CONT
            continue
        late = time.monotonic() + END_S
        while left and time.monotonic() < late:
            time.sleep(0.05)
            rows = listed()
            if rows:   # the start too: a pid that is another process's by now is not signalled
                left = {pid: start for pid, start in left.items() if pid in rows and start in (None, rows[pid][1])}


@contextlib.contextmanager
def none_left(pids):
    """An error in the loop that runs them (a closed stdout, no room for a temp file) leaves none of `pids()` running."""
    try:
        yield
    except BaseException:
        end(pids())
        raise


def on_cut(was):
    """Each signal of SIGNALS is noted in `cut` alone: the loop that runs the files acts on it, never in the middle of a print."""
    for n, how in was.items():
        if how != signal.SIG_IGN:   # a nohup run's HUP stays ignored
            signal.signal(n, lambda n, _frame: cut.append(n))


def orphaned(suite):
    """The suite that started this ended: nothing more starts."""
    if os.getppid() != suite:
        cut.append(signal.SIGTERM)


def cases(suite) -> int:
    """One unittest suite whose every case makes its own fixture, a slice of it a process: how many ran, or 0 where one failed."""
    every, stack = [], [suite]
    while stack:
        one = stack.pop()
        if isinstance(one, unittest.TestSuite):
            stack += reversed(list(one))
        else:
            every.append(one)
    room, pids = min(width(), len(every)), {}
    if room < 2:
        got = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(every))
        return got.testsRun if got.wasSuccessful() else 0
    was, parent = {n: signal.getsignal(n) for n in SIGNALS}, os.getppid()
    on_cut(was)
    sys.stdout.flush()
    failed, notes = 0, Notes()
    with none_left(lambda: list(pids)):
        for k in range(room):
            out = tempfile.TemporaryFile()  # noqa: SIM115 (say() closes it)
            pid = os.fork()
            if not pid:
                code = 1
                try:   # whatever it meets, a slice never comes back into the loop
                    for n, how in was.items():
                        signal.signal(n, how)
                    os.dup2(out.fileno(), 1)
                    os.dup2(out.fileno(), 2)
                    code = not unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(every[k::room])).wasSuccessful()
                finally:
                    try:
                        sys.stdout.flush()
                        sys.stderr.flush()
                    except BaseException:  # noqa: BLE001 (a full disk: it ends here all the same)
                        code = 1
                    finally:
                        os._exit(code)
            pids[pid] = out
        while pids and not cut:
            pid, status = os.waitpid(-1, os.WNOHANG)
            if pid:
                failed += status != 0
                out = pids.pop(pid)
                say(f"slice {room - len(pids)} of {room} to end", out)
            else:
                notes.look([(f"slice of pid {one}", out) for one, out in pids.items()])
                time.sleep(0.1)
                orphaned(parent)
    if cut:
        end(pids)
        for out in pids.values():
            say("a slice, cut", out)
        signal.signal(cut[0], signal.SIG_DFL)
        os.kill(os.getpid(), cut[0])
    for n, how in was.items():
        signal.signal(n, how)
    return 0 if failed else len(every)


def notes_on(title, path, ended, pid) -> int:
    suite, notes, pid, ask = os.getppid(), Notes(), int(pid), time.monotonic() + END_S
    start = (listed() or {}).get(pid, (0, None))[1]
    with open(path, "rb") as out:
        while not os.path.exists(ended) and os.getppid() == suite:
            try:
                os.kill(pid, 0)
            except (ProcessLookupError, PermissionError):   # gone, or its pid is another login's process by now
                break
            if start and time.monotonic() > ask:
                ask = time.monotonic() + END_S
                if (listed() or {}).get(pid, (0, start))[1] != start:   # or another of ours
                    break
            notes.look([(title, out)])
            time.sleep(0.1)
    return 0


def main(words) -> int:
    if words == ["--width"]:   # how many run at once here, for a suite that starts its own
        print(width())
        return 0
    if words[:1] == ["--end"] and words[1:]:
        end([int(pid) for pid in words[1:]])
        return 0
    if words[:1] == ["--notes"] and len(words) == 5:
        return notes_on(*words[1:])
    if not words or len(words) % 2:
        sys.exit("usage: beside.py <title> <test file> [<title> <test file>]… | --width | --notes <title> <file> <end file> <pid> | --end <pid>…")
    suite = os.getppid()
    on_cut({n: signal.getsignal(n) for n in SIGNALS})
    left, running, failed, notes = list(enumerate(zip(words[::2], words[1::2]))), [], 0, Notes()
    ended, shown = {}, 0   # the files that ended before one named ahead of them, until their turn
    room = max(1, width())
    with none_left(lambda: [run.pid for run, *_ in running]):
        while (left or running) and not cut:
            while left and len(running) < room:
                n, (title, path) = left.pop(0)
                out = tempfile.TemporaryFile()  # noqa: SIM115 (say() closes it)
                running.append((subprocess.Popen(["bash" if path.endswith(".sh") else "python3", path],
                                                 stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT), title, path, out, n))
            time.sleep(0.1)
            orphaned(suite)
            notes.look([(title, out) for _, title, _, out, _ in running])
            for one in [r for r in running if r[0].poll() is not None]:
                running.remove(one)
                run, title, path, out, n = one
                failed += run.returncode != 0
                ended[n] = title, out, f"FAIL {Path(path).name}: exit {run.returncode}\n" if run.returncode else ""
            while shown in ended:
                say(*ended.pop(shown))
                shown += 1
    if cut:
        end([run.pid for run, *_ in running])
    for run, title, path, out, n in running:
        run.poll()
        ended[n] = title, out, f"FAIL {Path(path).name}: cut by {signal.Signals(cut[0]).name}\n"
    for n in sorted(ended):
        say(*ended[n])
    return 128 + cut[0] if cut else min(failed, 100)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

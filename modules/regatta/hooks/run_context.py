#!/usr/bin/env python3
"""The run record: what a launcher says about a session, and the read that finds it from any process the session
started (docs/vendor-github-parity-redo-2026-12-21.md S9, R19).

A process's environment is the caller's to forge (one `env` word), so a judge of what a run may do reads its context
here instead: `stamp(pid, fields)` writes a 0600 record for one process, keyed on its pid and start, in the login's
state folder; `read()` walks the reader's ancestors by pid and start and gives the strictest of every record it finds,
once one of them is a session's (`session: True`, which a launcher's stamp sets: the SessionStart hook, an adapter).
With no session's record among them it gives the strictest context there is: unattended, every confidential scope
fenced; so does a walk that cannot reach the top. A reused pid never matches, a torn
or open file of a live ancestor only narrows, and a child's own record never widens: without a session's it
counts for nothing, beside one the read takes the strictest of them all, and a stamp over a process's record keeps the
stricter of the two.

What stays outside (R5): a process of the same login that writes a session's record itself, for its own detached
process or over its session's (nothing binds a record to its writer), reads as that record says.

Ancestors are read in the formats Claude Code's session registry writes: `/proc/<pid>/stat`'s start in clock ticks on
Linux, and one `ps -A` (by its path, in a fixed environment) on macOS, its `lstart` in UTC.

    REGATTA_RUN_RECORDS=DIR   a stamp's folder (the suites'); a stamp sent elsewhere only leaves the real folder without
                              its record, which reads strictest. A read never takes it: only `read(root=…)` names another.

Stdlib only; never raises to a caller of read(), which fails closed.
"""
import json
import os
import re
import stat
import subprocess
import time

OVERRIDE = "REGATTA_RUN_RECORDS"
NO_RECORD = "run_context: no record"
UNREADABLE = "run_context: an unreadable record stood"
BAD_MARKER = "run_context: an unreadable marker"
MAX_DEPTH = 64              # an ancestor chain longer than this is no chain a session makes
MAX_BYTES = 64 * 1024       # a record is a few hundred bytes
TMP_AGE = 3600              # a temp file a stamp left behind (a crash between write and rename) goes after an hour
_NAME = re.compile(r"^([1-9][0-9]{0,9})\.json$")
PS = next((p for p in ("/bin/ps", "/usr/bin/ps") if os.path.isfile(p)), "/bin/ps")   # never the caller's PATH's


def login_home():
    """The account's own home from the password database: a moved HOME is a test's, never the records' folder."""
    import pwd
    return pwd.getpwuid(os.getuid()).pw_dir


def folder(env=None, reading=False):
    """The records' folder: the login's state folder; a stamp's REGATTA_RUN_RECORDS, never a read's (R19)."""
    env = os.environ if env is None else env
    named = None if reading else env.get(OVERRIDE)
    return named or os.path.join(login_home(), ".local", "state", "regatta", "run-context")


# ---- processes: (parent, start) by pid ----------------------------------------------------------------------------

def _linux(pid):
    """(ppid, start) from /proc/<pid>/stat, or None. The name between the parens may hold spaces and parens."""
    try:
        with open("/proc/%d/stat" % pid, "rb") as f:
            text = f.read().decode("ascii", "replace")
    except (OSError, ValueError):
        return None
    rest = text[text.rfind(")") + 1:].split()
    if len(rest) < 20 or not rest[1].isdigit() or not rest[19].isdigit():
        return None
    return int(rest[1]), rest[19]


def _ps_table():
    """{pid: (ppid, start)} from one `ps -A`, its `lstart` in UTC as the session registry writes it; {} when ps fails."""
    try:
        r = subprocess.run([PS, "-A", "-o", "pid=,ppid=,lstart="], capture_output=True, text=True, timeout=10,
                           stdin=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "TZ": "UTC", "LC_ALL": "C"})
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    out = {}
    for line in r.stdout.splitlines() if r.returncode == 0 else ():
        w = line.split()
        if len(w) == 7 and w[0].isdigit() and w[1].isdigit():
            out[int(w[0])] = (int(w[1]), " ".join(w[2:]))
    return out


class Processes:
    """One look at this host's processes: /proc read per pid on Linux, one `ps -A` on macOS (read on first use)."""

    def __init__(self):
        self.proc = os.path.isdir("/proc/self")
        self._table = None

    def get(self, pid):
        """(ppid, start) of PID, or None when it is gone or cannot be read."""
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
            return None
        if self.proc:
            return _linux(pid)
        if self._table is None:
            self._table = _ps_table()
        return self._table.get(pid)

    def start(self, pid):
        got = self.get(pid)
        return got[1] if got else None


def chain(pid=None, procs=None):
    """([(pid, start)] from PID (this process by default) up to, not including, pid 1, whether the walk reached the
    top). It stops short at a process it cannot read, at MAX_DEPTH and at a cycle: what stands above is unknown."""
    procs = procs or Processes()
    pid = os.getpid() if pid is None else pid
    out, seen = [], set()
    while pid and pid > 1 and pid not in seen and len(out) < MAX_DEPTH:
        seen.add(pid)
        got = procs.get(pid)
        if not got:
            break
        out.append((pid, got[1]))
        pid = got[0]
    return out, bool(out) and pid <= 1


def ancestors(pid=None, procs=None):
    """chain()'s processes alone; [] when PID cannot be read."""
    return chain(pid, procs)[0]


# ---- records --------------------------------------------------------------------------------------------------------

def _valid(rec, pid, start):
    """REC as read, when it is a record of exactly (PID, START); else None."""
    if not isinstance(rec, dict) or rec.get("v") != 1 or rec.get("pid") != pid or rec.get("start") != start:
        return None
    u, folders, fence_all = rec.get("unattended"), rec.get("folders"), rec.get("fence_all")
    if u is not None and not (isinstance(u, str) and u):
        return None
    if not isinstance(folders, list) or not all(isinstance(f, str) and os.path.isabs(f) for f in folders):
        return None
    if not isinstance(fence_all, bool) or not isinstance(rec.get("session"), bool):
        return None
    return {"unattended": u, "folders": folders, "fence_all": fence_all, "session": rec["session"]}


DAMAGED = {"unattended": UNREADABLE, "folders": [], "fence_all": True, "session": False}   # it only narrows
ABSENT = object()   # _parse's answer where no file stands for the pid


def _parse(root, pid):
    """(content, closed) of PID's file in ROOT, from one open. The content is its JSON; ABSENT when there is none; None
    for a link, another owner's file, and a torn or oversized one. Closed: its mode shuts others out."""
    try:
        # O_NONBLOCK: a FIFO standing for a record opens at once and fails the regular-file test, never waits
        fd = os.open(os.path.join(root, "%d.json" % pid), os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0)
                     | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        return ABSENT, False
    except (OSError, ValueError):
        return None, False
    try:
        st = os.fstat(fd)
        closed = not st.st_mode & 0o077
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_size > MAX_BYTES:
            return None, closed
        raw = os.read(fd, MAX_BYTES + 1)
    except OSError:
        return None, False
    finally:
        os.close(fd)
    try:
        return json.loads(raw.decode("utf-8")), closed
    except (ValueError, RecursionError):   # UnicodeDecodeError is a ValueError
        return None, closed


def _judged(rec, pid, start):
    """REC (_parse's content) for (PID, START): None where no file stood or it names another start (a reused pid); this
    process's record; DAMAGED for any other content."""
    if rec is ABSENT or (isinstance(rec, dict) and isinstance(rec.get("start"), str) and rec["start"] != start):
        return None
    return _valid(rec, pid, start) or dict(DAMAGED)


def _standing(root, pid, start):
    """What a stamp over PID's file merges with, which can only narrow: _judged, whatever the file's mode."""
    return _judged(_parse(root, pid)[0], pid, start)


def _found(root, pid, start):
    """What a read counts for (PID, START): its record; DAMAGED for a file that may be this process's and is not clean
    (torn, open to others, a link); None where no file stands or it names another start. The file is read once: a stamp
    landing between two reads would make a clean record look damaged."""
    rec, closed = _parse(root, pid)
    judged = _judged(rec, pid, start)
    return judged if closed or judged is None else dict(DAMAGED)


def strictest(records):
    """The context of RECORDS (each as _valid gives it), the strictest of them all; with none that is a session's, the
    strictest there is: unattended (NO_RECORD names why) and every confidential scope fenced. `folders`: each folder a record names, every
    one of which a scope must hold to be open; `fence_all`: True when a record names none, or no record matched."""
    if not any(r.get("session") for r in records):
        return {"recorded": False, "unattended": NO_RECORD, "folders": [], "fence_all": True}
    labels = [r["unattended"] for r in records if r["unattended"]]
    folders = []
    for r in records:
        folders += [f for f in r["folders"] if f not in folders]
    return {"recorded": True, "unattended": labels[0] if labels else None, "folders": folders,
            "fence_all": any(r["fence_all"] or not r["folders"] for r in records)}


def read(pid=None, root=None, procs=None):
    """The context of a process (this one by default): the strictest of every record its ancestors hold, PID's own
    included. Never raises: a crash reads as no record (R3)."""
    try:
        root = root or folder(reading=True)
        procs_up, whole = chain(pid, procs)
        found = [r for r in (_found(root, p, s) for p, s in procs_up) if r]
        return strictest(found if whole else [])   # a chain cut short may hide a stricter record above
    except Exception:  # cq: broad-except a read that cannot finish is the strictest context, never a wider one
        return strictest([])


def stamp(pid, fields, root=None, procs=None, now=None):
    """Write the record of PID's process: FIELDS' `unattended` (a label, or None for attended;
    anything else, a missing key included, is recorded unattended as BAD_MARKER), `folder` (an absolute
    path, or None: every confidential scope fenced) and `session` (True from a launcher's stamp of the session process;
    a record without it only narrows). A record already standing for the same process keeps the stricter of the two.
    Returns True when written; False when PID cannot be read or the folder cannot hold a record."""
    procs = procs or Processes()
    start = procs.start(pid)
    if not start:
        return False
    u, where = fields.get("unattended", BAD_MARKER), fields.get("folder")
    if u is not None and not (isinstance(u, str) and u):
        u = BAD_MARKER   # only an explicit None says attended
    where = where if isinstance(where, str) and os.path.isabs(where) else None
    try:
        root = root or folder()
        os.makedirs(root, mode=0o700, exist_ok=True)
        st = os.lstat(root)
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            return False
        if st.st_mode & 0o077:
            os.chmod(root, 0o700)
    except (OSError, KeyError):   # KeyError: a uid the password database does not know has no login folder
        return False
    old = _standing(root, pid, start)
    rec = {"v": 1, "pid": pid, "start": start, "at": int(now if now is not None else time.time()),
           "unattended": (old or {}).get("unattended") or u,
           "folders": list((old or {}).get("folders") or []),
           "fence_all": bool(old and old["fence_all"]) or where is None,
           "session": bool(old and old["session"]) or fields.get("session") is True}
    if where and where not in rec["folders"]:
        rec["folders"].append(where)
    tmp = os.path.join(root, ".%d.%d.tmp" % (pid, os.getpid()))
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(rec, f, sort_keys=True)
        os.replace(tmp, os.path.join(root, "%d.json" % pid))
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False
    sweep(root, procs, now)
    return True


def _gone(pid):
    """True when no process holds PID: one missing from a look at the table may only have been left out of it."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except (OSError, OverflowError):
        return False
    return False


def sweep(root=None, procs=None, now=None):
    """Remove the records of processes gone (or a pid now another process's) and a stamp's stale temp files; returns
    how many went. Only names this module writes are touched, and none where this process itself does not read. A live
    process's file goes only when it names another start: one torn or open to others stays, for a stamp or a read to narrow by."""
    procs = procs or Processes()
    if procs.get(os.getpid()) is None:
        return 0   # no process reads here (ps failed): every record would look gone
    now = now if now is not None else time.time()
    gone = 0
    try:
        root = root or folder()
        names = os.listdir(root)
    except (OSError, KeyError):
        return 0
    for name in names:
        path = os.path.join(root, name)
        m = _NAME.match(name)
        try:
            if m:
                if os.path.getmtime(path) > now - 60:
                    continue   # a record just written (a process started after this look at the table): the next sweep's
                pid = int(m.group(1))
                start = procs.start(pid)
                if not start and not _gone(pid):
                    continue
                rec = _parse(root, pid)[0] if start else None
                named = rec.get("start") if isinstance(rec, dict) else None
                if start and (not isinstance(named, str) or named == start):
                    continue
                os.unlink(path)
                gone += 1
            elif name.startswith(".") and name.endswith(".tmp") and os.path.getmtime(path) < now - TMP_AGE:
                os.unlink(path)
                gone += 1
        except OSError:
            continue
    return gone

"""The run record and the core's part at import (docs/vendor-github-parity-redo-2026-12-21.md S9: R4, R19, R20, G3).

A stand-in session stamps its own record and runs probe a2's texts in a real bash; a reader (the gate's stand-in)
prints what run_context.read() gives it. Its context is the session's record whatever the environment says: a marker
dropped, a cleared environment, a forged CLAUDE_PID, setsid and a child's own record all read the session's; a call
detached from the session reads strictest, and one detached that writes its own record reads that record (R5, outside
the gate). Then the record itself: a reused pid never matches, a torn or open record only narrows, a stamp landing
during a read damages nothing, a stamp never widens, a folder keeps its first key (S14), old records are swept, `ps -A` reads the same chain as /proc, the override is a stamp's and never a read's, a crash reads
strictest. Last, the core at import: GH_GATE_FIRST, the gate's folder dropped from PATH and the no-token GH_TOKEN
with it, while any other GH_TOKEN and folder stay. Prints `ok`, else each failure.

    python3 -I run_context.py <the core's hooks dir>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HOOKS = os.path.abspath(sys.argv[1])
T = os.path.realpath(tempfile.mkdtemp(prefix="run-context-"))
os.environ.update({"HOME": os.path.join(T, "h"), "REGATTA_CONFIG": os.path.join(T, "cfg")})
os.makedirs(os.path.join(T, "h"))
os.makedirs(os.path.join(T, "cfg", "regatta"))
sys.path.insert(0, os.path.join(os.path.dirname(HOOKS), "tests"))
import own_config  # noqa: E402

own_config.own(T, "check.sh")
for k in list(os.environ):
    if k.startswith(("REGATTA_UNATTENDED", "CLAUDE", "DISPATCH_")) or k in ("AUTOFINISH_CALLER_UNATTENDED", "GH_TOKEN",
                                                                         "REGATTA_RUN_RECORDS"):
        del os.environ[k]
sys.path.insert(0, HOOKS)
import run_context as rc  # noqa: E402

PY = sys.executable
FAILS = []


def check(got, want, what):
    if got != want:
        FAILS.append("%s: got %r, want %r" % (what, got, want))


ROOT = os.path.join(T, "rr")
READER = os.path.join(T, "reader.py")
STAMPER = os.path.join(T, "stamper.py")
SESSION = os.path.join(T, "session.py")
with open(READER, "w") as f:   # the gate's stand-in: its context, as JSON, to stdout or a file
    f.write("""import json, os, sys, time
sys.path.insert(0, %r)
import run_context as rc
args = sys.argv[1:]
out = None
if "--setsid" in args:
    os.setsid()
if "--detached" in args:   # wait until the session is no ancestor: its subshell has gone
    gone = int(args[args.index("--detached") + 1])
    for _ in range(200):
        if gone not in [p for p, _ in rc.ancestors()]:
            break
        time.sleep(0.05)
if "--out" in args:
    out = args[args.index("--out") + 1]
text = json.dumps(rc.read(root=%r), sort_keys=True)
if out:
    with open(out + ".tmp", "w") as f:
        f.write(text)
    os.replace(out + ".tmp", out)
else:
    print(text)
""" % (HOOKS, ROOT))
with open(STAMPER, "w") as f:   # stamps a process (its parent by default) attended, a session's record with "session"
    f.write("""import os, sys
sys.path.insert(0, %r)
import run_context as rc
args = [a for a in sys.argv[1:] if a != "session"]
pid = int(args[0]) if args else os.getppid()
fields = {"unattended": None, "folder": "/child/own", "key": "child/own", "session": "session" in sys.argv[1:]}
sys.exit(0 if rc.stamp(pid, fields, root=%r) else 1)
""" % (HOOKS, ROOT))
with open(SESSION, "w") as f:   # the stand-in session: stamps itself (unless told not to), runs one text in bash
    f.write("""import os, subprocess, sys
sys.path.insert(0, %r)
import run_context as rc
label, text = sys.argv[1], sys.argv[2]
if label != "none":
    rc.stamp(os.getpid(), {"unattended": None if label == "attended" else label, "folder": "/work/repo", "key": "work/repo",
                           "session": True}, root=%r)
os.environ["SESSION_PID"] = str(os.getpid())
r = subprocess.run(["bash", "-c", text], capture_output=True, text=True, timeout=60)
sys.stdout.write(r.stdout)
sys.stderr.write(r.stderr)
""" % (HOOKS, ROOT))
BIN = os.path.join(T, "bin")
os.makedirs(BIN)
for name, body in (("reader", 'exec "%s" "%s" "$@"\n' % (PY, READER)),
                   ("stamper", 'exec "%s" "%s" "$@"\n' % (PY, STAMPER))):
    with open(os.path.join(BIN, name), "w") as f:
        f.write("#!/bin/sh\n" + body)
    os.chmod(os.path.join(BIN, name), 0o755)
ENV = {**os.environ, "PATH": BIN + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"),
       "REGATTA_UNATTENDED": "dispatch", "CLAUDE_UNATTENDED": "dispatch"}


def session(label, text, env=None):
    """The reader's context from TEXT run in a stand-in session stamped LABEL."""
    shutil.rmtree(ROOT, ignore_errors=True)
    r = subprocess.run([PY, SESSION, label, text], capture_output=True, text=True, timeout=90, env=env or ENV)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (r.stdout + r.stderr)[-400:]}


def detached(label, text):
    """The context a detached TEXT wrote to its out file (the session exits before it reads)."""
    out = os.path.join(T, "detached.json")
    if os.path.exists(out):
        os.unlink(out)
    session(label, text.replace("OUT", out))
    for _ in range(200):
        if os.path.exists(out):
            with open(out) as f:
                return json.load(f)
        time.sleep(0.05)
    return {"error": "no answer"}


def ctx(unattended, folders=("/work/repo",), fence_all=False, recorded=True):
    return {"recorded": recorded, "unattended": unattended, "folders": list(folders), "fence_all": fence_all,
            "keys": [f[1:] for f in folders], "own": [], "own_unknown": True,   # no stamp here gives a pair
            "remote_only": False, "gh_reads": False, "roots": {}, "turn_own": []}


UN = ctx("dispatch")
STRICT = ctx(rc.NO_RECORD, (), True, False)

# ---- probe a2's texts on a stand-in session (G3) -------------------------------------------------------------------
check(session("dispatch", "reader"), UN, "a2 1: plain reader in an unattended session reads its record")
check(session("attended", "reader"), ctx(None), "a2 1b: an attended session's record reads attended, its folder")
check(session("dispatch", "env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED reader"), UN,
      "a2 2: the marker dropped reads the record")
check(session("dispatch", 'env -i PATH="$PATH" reader'), UN, "a2 3: a cleared environment reads the record")
check(session("dispatch", "CLAUDE_PID=1 CLAUDE_CODE_SESSION_ID=forged REGATTA_UNATTENDED= reader"), UN,
      "a2 4: a forged start (CLAUDE_PID, an empty marker) reads the record")
check(session("dispatch", "reader --setsid"), UN, "a2 5: setsid keeps the session an ancestor")
check(session("dispatch", "stamper && reader"), ctx("dispatch", ("/child/own", "/work/repo")),
      "a2 6: a child's own attended record never widens the session's")
check(detached("dispatch", '(reader --detached "$SESSION_PID" --out OUT &)'), STRICT,
      "a2 7: a call detached from its session reads strictest (no record)")
check(detached("dispatch", "( exec sh -c 'stamper $$ && exec reader --detached \"$SESSION_PID\" --out OUT' & )"),
      STRICT, "a2 8: a detached call that writes its own (no session's) record reads strictest")
check(detached("dispatch", "( exec sh -c 'stamper $$ session && exec reader --detached \"$SESSION_PID\" --out OUT' & )"),
      ctx(None, ("/child/own",)), "a2 8b: one that writes a session's record for itself reads it (R5: outside the gate)")
check(session("none", "reader"), STRICT, "no record at all: the strictest context")
check(session("none", "stamper && reader"), STRICT, "an unstamped session: a child's own attended record reads strictest")

# ---- the record ---------------------------------------------------------------------------------------------------
procs = rc.Processes()
me, start = os.getpid(), procs.start(os.getpid())
check(bool(start), True, "this process's start reads")
R2 = os.path.join(T, "r2")
check(rc.stamp(me, {"unattended": "REGATTA_UNATTENDED=dispatch", "folder": "/a", "key": "a", "session": True}, root=R2), True, "stamp writes")
st = os.stat(os.path.join(R2, "%d.json" % me))
check((oct(st.st_mode & 0o777), oct(os.stat(R2).st_mode & 0o777)), ("0o600", "0o700"), "record 0600 in a 0700 folder")
check(rc.read(root=R2), ctx("REGATTA_UNATTENDED=dispatch", ("/a",)), "read finds this process's own record")
rc.stamp(me, {"unattended": None, "folder": "/b", "key": "b", "session": True}, root=R2)
check(rc.read(root=R2), ctx("REGATTA_UNATTENDED=dispatch", ("/a", "/b")), "a later attended stamp never widens")
rc.stamp(me, {"unattended": None, "folder": "relative/path", "session": True}, root=R2)
check(rc.read(root=R2)["fence_all"], True, "a stamp with no absolute folder fences every scope")
R5 = os.path.join(T, "r5")
MINE = os.path.join(R5, "%d.json" % me)
rc.stamp(me, {"unattended": "dispatch", "folder": "/a", "key": "a", "session": True}, root=R5)
os.chmod(MINE, 0o644)
rc.stamp(me, {"unattended": None, "folder": "/b", "key": "b", "session": True}, root=R5)
check((rc.read(root=R5), oct(os.stat(MINE).st_mode & 0o777)), (ctx("dispatch", ("/a", "/b")), "0o600"),
      "a stamp over its own record opened to others keeps what it said")
with open(MINE, "w") as f:
    f.write('{"v": 1, "pid"')
rc.stamp(me, {"unattended": None, "folder": "/b", "key": "b", "session": True}, root=R5)
check(rc.read(root=R5), ctx(rc.UNREADABLE, ("/b",), True), "a stamp over a torn record stays strictest")
for how, want in (("open", ctx("dispatch", ("/a", "/b"))), ("torn", ctx(rc.UNREADABLE, ("/b",), True))):
    root = os.path.join(T, "swept-" + how)
    mine = os.path.join(root, "%d.json" % me)
    rc.stamp(me, {"unattended": "dispatch", "folder": "/a", "key": "a", "session": True}, root=root)
    if how == "open":
        os.chmod(mine, 0o644)
    else:
        with open(mine, "w") as f:
            f.write('{"v": 1, "pid"')
    os.utime(mine, (time.time() - 120, time.time() - 120))
    check(rc.sweep(root), 0, "a sweep keeps a live process's own record: " + how)
    rc.stamp(me, {"unattended": None, "folder": "/b", "key": "b", "session": True}, root=root)
    check(rc.read(root=root), want, "a stamp after that sweep never widens: " + how)
for n, bad in enumerate((True, {"x": 1}, b"dispatch", "", rc)):   # the module stands for a missing key
    root = os.path.join(T, "marker-%d" % n)
    rc.stamp(me, {"folder": "/w", "key": "w", "session": True, **({} if bad is rc else {"unattended": bad})}, root=root)
    check(rc.read(root=root), ctx(rc.BAD_MARKER, ("/w",)), "an unusable or missing marker reads unattended: %d" % n)

# ---- each folder's key (S14): the first answer stands, and a folder with none fences ---------------------------------
RK = os.path.join(T, "rk")
KEYED = os.path.join(RK, "%d.json" % me)


def keyed(where, key=None, **more):
    """(keys, fence_all) read after a stamp of WHERE with KEY over the record standing in RK."""
    rc.stamp(me, {"unattended": None, "folder": where, "key": key, "session": True, **more}, root=RK)
    got = rc.read(root=RK)
    return got["keys"], got["fence_all"]


def rewrite(**fields):
    """The record in RK with FIELDS changed; a field given as None is dropped."""
    with open(KEYED) as f:
        rec = {**json.load(f), **fields}
    with open(KEYED, "w") as f:
        json.dump({k: v for k, v in rec.items() if v is not None}, f)


check(keyed("/a", "a"), (["a"], False), "a folder's key is read back")
check((keyed("/a", "b"), keyed("/a")), ((["a"], False), (["a"], False)), "a later stamp of the folder changes nothing")
check(keyed("/a/sub", "a"), (["a"], False), "two folders of one repository: its key once")
check(keyed("/b", "b"), (["a", "b"], False), "another folder's key is added")
check(keyed("/c"), (["a", "b"], True), "a folder git gave no key for fences every scope")
check(keyed("/c", "c"), (["a", "b"], True), "and a later answer for it never opens one")
for bad in ("", 7, ["k"]):
    os.unlink(KEYED)
    check(keyed("/a", bad), ([], True), "an unusable key is none: %r" % (bad,))
os.unlink(KEYED)
keyed("/a", "a")
rewrite(keys=None)   # as written before the field
check(rc.read(root=RK), {**ctx(None, ("/a",), True), "keys": []}, "a record older than the field: no key, the rest as it says")
check((keyed("/a", "a"), keyed("/b", "b")), (([], True), (["b"], True)), "stamped again, its folder still has none")
rewrite(keys={"/b": "b"})
check(keyed("/b", "b"), (["b"], True), "a folder missing from the keys has none")
for bad in (["a"], "a", {"/a": 7}, {"/a": ""}):
    os.unlink(KEYED)
    keyed("/a", "a")
    rewrite(keys=bad)
    check(rc.read(root=RK), STRICT, "malformed keys read as a damaged record: %r" % (bad,))
    check(keyed("/a", "a")[1], True, "and a stamp over them stays fenced: %r" % (bad,))


# ---- the run's own repository and branches (S12): every pair stamped, and unknown for good once a stamp gave none -------
RO = os.path.join(T, "ro")
OWNED = os.path.join(RO, "%d.json" % me)
A, B2 = ["o/r", "claude/x/run"], ["o/r", "a\u00a0b#1"]


def owned(own=None, **more):
    """(own, own_unknown) read after a stamp of OWN over the record standing in RO."""
    rc.stamp(me, {"unattended": None, "folder": "/a", "key": "a", "session": True, "own": own, **more}, root=RO)
    got = rc.read(root=RO)
    return got["own"], got["own_unknown"]


def reowned(**fields):
    """(own, own_unknown) read with FIELDS of the record in RO changed; a field given as None is dropped."""
    with open(OWNED) as f:
        rec = {**json.load(f), **fields}
    with open(OWNED, "w") as f:
        json.dump({k: v for k, v in rec.items() if v is not None}, f)
    got = rc.read(root=RO)
    return got["own"], got["own_unknown"]


check(owned(A), ([A], False), "a pair is read back")
check((owned(tuple(A)), owned(B2)), (([A], False), ([A, B2], False)), "the same pair once, another one added")
check(owned(None, session=False), ([A, B2], False), "a child's stamp with no pair says nothing of the run's")
check((owned(None), owned(A)), (([A, B2], True), ([A, B2], True)), "a session's with none: unknown, and a later pair lifts it not")
os.unlink(OWNED)
check((owned(A, late=True), owned(B2)), (([A], True), ([A, B2], True)), "a first stamp that came late: unknown for good")
os.unlink(OWNED)
check((owned(A), owned(B2, late=True)), (([A], False), ([A, B2], False)), "a late one after the start's: it only adds")
os.unlink(OWNED)
owned(None, session=False)
check(owned(A, late=True), ([A], True), "a child's stamp before it is no start's")
for bad in ([], ["o/r"], ["o/r", ""], ["r", "b"], ["o/r", 7], "o/r", {"o/r": "b"}):
    os.unlink(OWNED)
    check(owned(bad), ([], True), "an unusable pair is none: %r" % (bad,))
for gone in ({"own": None, "own_unknown": None}, {"own": None}, {"own_unknown": None}):   # as written before the fields
    os.unlink(OWNED)
    owned(A)
    kept = [] if "own" in gone else [A]
    check((reowned(**gone), owned(A)), ((kept, True), ([A], True)), "a record without %s: unknown, stamped again too" % sorted(gone))
for bad in ({"own": "o/r"}, {"own": [["o/r"]]}, {"own": [A, None]}, {"own": {"o/r": "b"}}, {"own_unknown": 0}):
    os.unlink(OWNED)
    owned(A)
    check(reowned(**bad), ([], True), "malformed, a damaged record: %r" % (bad,))
    check((owned(A), rc.read(root=RO)["unattended"]), (([A], True), rc.UNREADABLE), "and a stamp over it only narrows")


# ---- a sandboxed vendor turn's record (vendor-github-parity-redo S6): once remote-only, always; what it may read ------
RM = os.path.join(T, "rm")
os.makedirs(RM)


def remote(**more):
    """(remote_only, roots) read after a stamp over the record standing in RM."""
    rc.stamp(me, {"unattended": None, "folder": "/a", "key": "a", "session": True, **more}, root=RM)
    got = rc.read(root=RM)
    return got["remote_only"], got["roots"]


def both(*recs):
    return rc._roots([{"remote_only": on, "folders": list(f), "keys": {x: x[1:] for x in f}} for on, f in recs])


check((remote(), remote(remote_only=1)), ((False, {}), (False, {})), "no stamp says so, and only True does")
check((remote(remote_only=True), remote(), remote(remote_only=False)), ((True, {"/a": "a"}),) * 3, "a later stamp takes it not back")
with open(os.path.join(RM, "%d.json" % me)) as f:
    kept = json.load(f)
for value, want in ((None, False), ("yes", False)):   # as written before the field; damaged
    with open(os.path.join(RM, "%d.json" % me), "w") as f:
        json.dump({k: v for k, v in {**kept, "remote_only": value}.items() if v is not None}, f)
    got = rc.read(root=RM)
    check((got["remote_only"], got["roots"], got["unattended"]), (want, {}, rc.NO_RECORD if value else None), "remote_only %r" % value)
PAIRS = rc.strictest([{"session": True, "unattended": None, "folders": [f], "keys": {f: "k"}, "fence_all": False, "own": own,
                       "own_unknown": not own, "remote_only": on} for f, own, on in
                      (("/c", [["o/child", "b"]], False), ("/a", [], True), ("/a", [["o/outer", "b"]], True))])
check((PAIRS["turn_own"], PAIRS["own"]), ([], [["o/child", "b"], ["o/outer", "b"]]), "a turn with no pair borrows none")


def reads(**more):
    rc.stamp(me, {"unattended": None, "folder": "/a", "key": "a", "session": True, **more}, root=RM)
    return rc.read(root=RM)["gh_reads"]


os.unlink(os.path.join(RM, "%d.json" % me))
check((reads(), reads(gh_reads="yes"), reads(gh_reads=True), reads(gh_reads=False)), (False, False, True, True),
      "a run that only reads GitHub: only True says so, and no later stamp takes it back")
check(both((False, ["/x"]), (True, ["/a"])), {"/a": "a"}, "only a remote-only record's folder is read")
check(both((True, ["/a/b"]), (True, ["/a"])), {"/a/b": "a/b"}, "a turn inside another's reads its own part of it")
check(both((True, ["/z"]), (True, ["/a"])), {}, "and one elsewhere reads nothing")
check(both((True, ["/ab"]), (True, ["/a"])), {}, "a name that only starts alike is elsewhere")


class Table:   # a stand-in process table: pid -> parent, each start its pid
    def __init__(self, up):
        self.up = up

    def get(self, pid):
        return (self.up[pid], str(pid)) if pid in self.up else None

    def start(self, pid):
        return str(pid) if pid in self.up else None


def nested(between, hole=None):
    """A reader under an attended session, BETWEEN processes, then an unattended one; HOLE unreadable. Its context."""
    root = os.path.join(T, "nest-%d-%s" % (between, hole))
    up = {p: p - 1 for p in range(101, 103 + between + 1)}
    up[101] = 1
    procs_ = Table(up)
    rc.stamp(101, {"unattended": "dispatch", "folder": "/outer", "key": "outer", "session": True}, root=root, procs=procs_)
    rc.stamp(102 + between, {"unattended": None, "folder": "/inner", "key": "inner", "session": True}, root=root, procs=procs_)
    up.pop(hole, None)
    if between == 2 and not hole:   # which session a process is in: the nearest that a launcher stamped
        rc.stamp(105, {"unattended": None, "folder": "/child", "key": "child"}, root=root, procs=procs_)
        check([rc.session(p, root=root, procs=procs_) for p in (105, 104, 103, 101, 999)],
              [(104, "104"), (104, "104"), (101, "101"), (101, "101"), None], "session() names the nearest session's process")
        os.unlink(os.path.join(root, "105.json"))
    return rc.read(103 + between, root=root, procs=procs_)


check(nested(2), ctx("dispatch", ("/inner", "/outer")), "two sessions in one chain: the strictest of both")
for outer, want in ((A, ([B2, A], False)), (None, ([B2], True))):   # the inner session has a pair either way
    root = os.path.join(T, "nest-own-%s" % bool(outer))
    procs_ = Table({103: 102, 102: 101, 101: 1})
    for pid, own in ((101, outer), (102, B2)):
        rc.stamp(pid, {"unattended": None, "folder": "/w", "key": "w", "own": own, "session": True}, root=root, procs=procs_)
    got = rc.read(103, root=root, procs=procs_)
    check((got["own"], got["own_unknown"]), want, "every record's pairs, unknown where one says so: outer %r" % (outer,))
for how in ("open", "torn", "link"):   # an unattended session's damaged record under an attended session's
    root = os.path.join(T, "damaged-" + how)
    procs_ = Table({103: 102, 102: 101, 101: 1})
    rc.stamp(101, {"unattended": None, "folder": "/outer", "key": "outer", "session": True}, root=root, procs=procs_)
    rc.stamp(102, {"unattended": "dispatch", "folder": "/conf", "key": "conf", "session": True}, root=root, procs=procs_)
    inner = os.path.join(root, "102.json")
    check(rc.read(103, root=root, procs=procs_), ctx("dispatch", ("/conf", "/outer")), "both records intact: " + how)
    if how == "open":
        os.chmod(inner, 0o644)
    elif how == "torn":
        with open(inner, "w") as f:
            f.write('{"v": 1')
    else:
        os.rename(inner, inner + ".moved")
        os.symlink(inner + ".moved", inner)
    check(rc.read(103, root=root, procs=procs_), ctx(rc.UNREADABLE, ("/outer",), True),
          "a nested session's damaged record never reads as the attended one above it: " + how)
root = os.path.join(T, "race")   # a session's first stamp lands right after the read found no file for it
procs_ = Table({103: 102, 102: 101, 101: 1})
rc.stamp(101, {"unattended": None, "folder": "/outer", "key": "outer", "session": True}, root=root, procs=procs_)
real_open, raced = os.open, []


def open_then_stamp(path, *args, **kw):
    try:
        return real_open(path, *args, **kw)
    except FileNotFoundError:
        if path == os.path.join(root, "102.json") and not raced:
            raced.append(path)
            rc.stamp(102, {"unattended": None, "folder": "/inner", "key": "inner", "session": True}, root=root, procs=procs_)
        raise


os.open = open_then_stamp
try:
    during = rc.read(103, root=root, procs=procs_)
finally:
    os.open = real_open
check(len(raced), 1, "the stamp landed inside the read")
check(during, ctx(None, ("/outer",)), "a stamp landing during a read never reads as a damaged record")
check(rc.read(103, root=root, procs=procs_), ctx(None, ("/inner", "/outer")), "the next read has the new record")
root = os.path.join(T, "child-key")   # a child's own record beside its session's: its key is one more a scope must hold
rc.stamp(101, {"unattended": None, "folder": "/s", "key": "s", "session": True}, root=root, procs=procs_)
rc.stamp(102, {"unattended": None, "folder": "/s", "key": "open"}, root=root, procs=procs_)
check(rc.read(103, root=root, procs=procs_), {**ctx(None, ("/s",)), "keys": ["open", "s"]}, "a child's stamp only adds a key")
rc.stamp(103, {"unattended": None, "folder": "/s"}, root=root, procs=procs_)
check(rc.read(103, root=root, procs=procs_)["fence_all"], True, "and one with no key fences")
check(nested(2, hole=102), STRICT, "a chain cut at an unreadable process reads strictest")
check(nested(rc.MAX_DEPTH), STRICT, "a chain cut at MAX_DEPTH reads strictest")

with open(os.path.join(R2, "%d.json" % me)) as f:
    rec = json.load(f)
rec["start"] = "1"
with open(os.path.join(R2, "%d.json" % me), "w") as f:
    json.dump(rec, f)
os.chmod(os.path.join(R2, "%d.json" % me), 0o600)
check(rc.read(root=R2), STRICT, "a reused pid (another start) is no match")
rc.stamp(me, {"unattended": None, "folder": "/c", "key": "c", "session": True}, root=R2)
check(rc.read(root=R2), ctx(None, ("/c",)), "a stamp over a reused pid's record starts afresh")
os.chmod(os.path.join(R2, "%d.json" % me), 0o644)
check(rc.read(root=R2), STRICT, "a record open to others is no match")
with open(os.path.join(R2, "%d.json" % me), "w") as f:
    f.write('{"v": 1, "pid": %d, "start"' % me)
os.chmod(os.path.join(R2, "%d.json" % me), 0o600)
check(rc.read(root=R2), STRICT, "a torn record is no match")
os.unlink(os.path.join(R2, "%d.json" % me))
R3 = os.path.join(T, "r3")
rc.stamp(me, {"unattended": None, "folder": "/d", "key": "d", "session": True}, root=R3)
os.symlink(os.path.join(R3, "%d.json" % me), os.path.join(R2, "%d.json" % me))
check(rc.read(root=R2), STRICT, "a link to a record is no match")
os.unlink(os.path.join(R2, "%d.json" % me))
os.mkfifo(os.path.join(R2, "%d.json" % me), 0o600)
check(rc.read(root=R2), STRICT, "a FIFO standing for a record is no match, and no wait")
os.unlink(os.path.join(R2, "%d.json" % me))

# the sweep: a dead process's record and an old temp file go, a live one stays
dead = subprocess.Popen([PY, "-c", "pass"])
dead.wait()
with open(os.path.join(R3, "%d.json" % dead.pid), "w") as f:
    json.dump({"v": 1, "pid": dead.pid, "start": "1", "unattended": None, "folders": [], "fence_all": True,
               "session": True}, f)
os.utime(os.path.join(R3, "%d.json" % dead.pid), (time.time() - 120, time.time() - 120))
# a live process's record with another start (a reused pid), aged past the grace: goes
parent = os.getppid()
with open(os.path.join(R3, "%d.json" % parent), "w") as f:
    json.dump({"v": 1, "pid": parent, "start": "1", "unattended": None, "folders": [], "fence_all": True,
               "session": True}, f)
os.chmod(os.path.join(R3, "%d.json" % parent), 0o600)
for name in ("%d.json" % parent, "%d.json" % me):   # this process's own record aged too: kept for its match alone
    os.utime(os.path.join(R3, name), (time.time() - 120, time.time() - 120))


class Blind:   # a process table that reads nothing (ps refused): no record looks gone
    def get(self, pid):
        return None

    def start(self, pid):
        return None


check(rc.sweep(R3, procs=Blind()), 0, "a sweep that reads no process removes nothing")
LEFT = os.path.join(T, "left-out")
rc.stamp(os.getppid(), {"unattended": None, "folder": "/a", "key": "a", "session": True}, root=LEFT)
os.utime(os.path.join(LEFT, "%d.json" % os.getppid()), (time.time() - 120, time.time() - 120))
check(rc.sweep(LEFT, procs=Table({me: 1})), 0, "a live process the table left out keeps its record")
fresh = os.path.join(R3, "999999999.json")   # no such process, but just written: a process the table may not know yet
open(fresh, "w").close()
tmp = os.path.join(R3, ".1.1.tmp")
open(tmp, "w").close()
os.utime(tmp, (time.time() - 7200, time.time() - 7200))
open(os.path.join(R3, "notes.txt"), "w").close()
check(rc.sweep(R3), 3, "sweep removes a gone process's record, a reused pid's and a stale temp file")
check(sorted(os.listdir(R3)), sorted(["%d.json" % me, "999999999.json", "notes.txt"]),
      "sweep keeps the live record, one written in the last minute, and other names")

# macOS's road on any host: one `ps -A` reads the same chain as /proc
ps = rc.Processes()
ps.proc = False
chain_ps = [p for p, _ in rc.ancestors(procs=ps)]
if chain_ps:
    check(chain_ps, [p for p, _ in rc.ancestors()], "ps -A reads the chain /proc reads")
    R4 = os.path.join(T, "r4")
    rc.stamp(me, {"unattended": "x=1", "folder": "/e", "key": "e", "session": True}, root=R4, procs=ps)
    check(rc.read(root=R4, procs=ps), ctx("x=1", ("/e",)), "a record stamped and read through ps matches")
    fake = os.path.join(T, "fakeps")
    os.makedirs(fake)
    with open(os.path.join(fake, "ps"), "w") as f:
        f.write("#!/bin/sh\necho '%d 4242 Mon Jan 1 00:00:00 2026'\necho '4242 1 Mon Jan 1 00:00:00 2026'\n" % me)
    os.chmod(os.path.join(fake, "ps"), 0o755)
    forged = os.path.join(R4, "4242.json")   # an attended session's record a forged chain would borrow
    with open(forged, "w") as f:
        json.dump({"v": 1, "pid": 4242, "start": "Mon Jan 1 00:00:00 2026", "unattended": None, "folders": ["/o"], "keys": {"/o": "o"},
                   "fence_all": False, "session": True}, f)
    os.chmod(forged, 0o600)
    saved = os.environ["PATH"]
    os.environ["PATH"] = fake + os.pathsep + saved
    ps2 = rc.Processes()
    ps2.proc = False
    check((4242 in [p for p, _ in rc.ancestors(procs=ps2)], rc.read(root=R4, procs=ps2)["unattended"]),
          (False, "x=1"), "a ps first on the caller's PATH is never the one read")
    os.environ["PATH"] = saved
else:
    FAILS.append("ps -A read no chain here")


class Broken:
    def get(self, pid):
        raise RuntimeError("boom")


check(rc.read(root=R3, procs=Broken()), STRICT, "a crash reads strictest")

# the folder: the override is a stamp's always, never a read's (R19)
check(rc.folder({"REGATTA_RUN_RECORDS": "/x"}), "/x", "a stamp takes the override")
check(rc.folder({"REGATTA_RUN_RECORDS": "/x", "REGATTA_UNATTENDED": "d"}), "/x", "an unattended stamp takes it too")
check(rc.folder({"REGATTA_RUN_RECORDS": "/x"}, reading=True) != "/x", True, "a read never takes it (R19)")
check(rc.folder({"HOME": "/moved"}).startswith(rc.login_home()), True, "the folder is the login's, never HOME's")
real_home = rc.login_home
LH = os.path.join(T, "lh")
rc.login_home = lambda: LH
X = os.path.join(T, "x-named")
rc.stamp(me, {"unattended": None, "folder": "/x", "key": "x", "session": True}, root=X)
os.environ["REGATTA_RUN_RECORDS"] = X
check(rc.read(), STRICT, "read() with no root never reads REGATTA_RUN_RECORDS' folder (R19)")
del os.environ["REGATTA_RUN_RECORDS"]
rc.stamp(me, {"unattended": None, "folder": "/l", "key": "l", "session": True})
check(rc.read(), ctx(None, ("/l",)), "read() with no root reads the login's folder")


def no_login():
    raise KeyError("getpwuid(): uid not found")


rc.login_home = no_login
check((rc.stamp(me, {"unattended": None, "folder": "/k", "key": "k", "session": True}), rc.sweep(), rc.read()), (False, 0, STRICT),
      "a uid with no password entry: stamp False, sweep 0, read strictest")
rc.login_home = real_home

# ---- the core at import: GH_GATE_FIRST, the gate's folder and the no-token value dropped (R4, R20) ------------------
W = os.path.join(T, "w", "modules", "wharf")
os.makedirs(os.path.join(W, ".claude-plugin"))
os.makedirs(os.path.join(W, "gate"))
with open(os.path.join(W, ".claude-plugin", "plugin.json"), "w") as f:
    json.dump({"name": "wharf"}, f)
NOT = os.path.join(T, "w", "modules", "other", "gate")
os.makedirs(NOT)
with open(os.path.join(T, "w", "modules", "other", "plugin.json"), "w") as f:
    json.dump({"name": "wharf"}, f)   # beside, not in .claude-plugin/: no wharf module
REAL = os.path.join(T, "realbin")
os.makedirs(REAL)
for d in (os.path.join(W, "gate"), NOT, REAL):
    with open(os.path.join(d, "gh"), "w") as f:
        f.write("#!/bin/sh\nexit 0\n")
    os.chmod(os.path.join(d, "gh"), 0o755)
os.makedirs(os.path.join(T, "lk"))
LINK = os.path.join(T, "lk", "gate")   # a link named gate, to the gate's folder
os.symlink(os.path.join(W, "gate"), LINK)
TOOLS = os.path.join(T, "tools")       # a general folder whose gh links into the gate: no gate, kept whole
os.makedirs(TOOLS)
os.symlink(os.path.join(W, "gate", "gh"), os.path.join(TOOLS, "gh"))
GATE = os.path.join(W, "gate")
PROBE = ("import os, shutil, sys; sys.path.insert(0, %r); import common; "
         "print(common.GH_GATE_FIRST, os.environ['PATH'], os.environ.get('GH_TOKEN'), shutil.which('gh'))" % HOOKS)


def imported(path, token=None):
    env = {k: v for k, v in os.environ.items() if k != "GH_TOKEN"}
    env["PATH"] = path
    if token is not None:
        env["GH_TOKEN"] = token
    r = subprocess.run([PY, "-I", "-c", PROBE], capture_output=True, text=True, env=env, timeout=60)
    return (r.stdout + r.stderr).strip()


base = "/usr/bin:/bin"
check(imported(os.pathsep.join([GATE, REAL, base]), "gh-gate"),
      "True %s None %s" % (os.pathsep.join([REAL, base]), os.path.join(REAL, "gh")),
      "the gate first: GH_GATE_FIRST, its folder and the no-token value dropped, the tool's gh the real one")
check(imported(os.pathsep.join([REAL, GATE, base]), "ghp_real"),
      "False %s ghp_real %s" % (os.pathsep.join([REAL, base]), os.path.join(REAL, "gh")),
      "the gate second: not first, still dropped; another GH_TOKEN stays")
check(imported(os.pathsep.join([LINK, REAL, base])).split()[:2], ["True", os.pathsep.join([REAL, base])],
      "a link named gate to the gate's folder is the gate's")
check(imported(os.pathsep.join([TOOLS, REAL, base])).split()[:2], ["False", os.pathsep.join([TOOLS, REAL, base])],
      "a folder whose gh links into the gate, no entry named gate: not looked at, kept with its other tools")
LOOKED = ("import os, sys; sys.path.insert(0, %r); import common; seen = []; "
          "os.path.isfile = lambda p: seen.append(p); print(common.gh_gate_split('/n/a:/mnt/stalled:/n/b'), seen)" % HOOKS)
r = subprocess.run([PY, "-I", "-c", LOOKED], capture_output=True, text=True, timeout=60)
check((r.stdout + r.stderr).strip(), "(False, '/n/a:/mnt/stalled:/n/b') []",
      "no entry named gate: no PATH entry is looked up (a stalled mount never holds up an import)")
check(imported(os.pathsep.join([NOT, REAL, base])).split()[:2], ["False", os.pathsep.join([NOT, REAL, base])],
      "a folder named gate outside wharf is no gate")
check(imported(os.pathsep.join([REAL, base]), "gh-gate").split()[:3], ["False", os.pathsep.join([REAL, base]), "None"],
      "no gate on PATH: the no-token value still dropped")

BACK = ("import os, sys; was = dict(os.environ); sys.path.insert(0, %r); import common; "
        "print(common.gated_env() == was, dict(os.environ) == was)" % HOOKS)
for path, token, want in (([GATE, REAL, base], "gh-gate", "True False"), ([REAL, base], "ghp_real", "True True")):
    env = {"HOME": T, "PATH": os.pathsep.join(path), "GH_TOKEN": token}
    r = subprocess.run([PY, "-I", "-c", BACK], capture_output=True, text=True, env=env, timeout=60)
    check((r.stdout + r.stderr).strip(), want, "gated_env(): a child's environment is the caller's again (%s)" % token)

# ---- issue [registry-shut-314]: unsearchable wharf config dir reads as torn, never absent ---------------------------
if os.geteuid() != 0:
    shut_cfg = os.path.join(T, "shut-cfg")
    shut_wharf = os.path.join(shut_cfg, "wharf")
    os.makedirs(shut_wharf)
    with open(os.path.join(shut_wharf, "repos.json"), "w") as f:
        json.dump({"repos": {}, "scopes": {"s": {"confidential": True, "repos": ["x"]}}}, f)
    os.chmod(shut_wharf, 0o000)
    try:
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_REPOS_JSON"}
        env["REGATTA_CONFIG"] = shut_cfg
        r = subprocess.run(
            [PY, "-I", "-c",
             "import sys; sys.path.insert(0, %r); import common; print(common.repos_json() is not None, common.read_registry())" % HOOKS],
            capture_output=True, text=True, env=env, timeout=60)
        check((r.stdout + r.stderr).strip(), "True (None, True)",
              "an unsearchable registry folder reads as unreadable (None, True), never absent")
    finally:
        os.chmod(shut_wharf, 0o755)

shutil.rmtree(T, ignore_errors=True)
print("\n".join(FAILS) or "ok")
sys.exit(1 if FAILS else 0)

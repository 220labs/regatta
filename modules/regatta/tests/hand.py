#!/usr/bin/env python3
"""hand's cases: a step a session hands the owner, run in a terminal and watched.

Run by the core's check.sh: python3 hand.py <bin/hand> <scratch dir>. The owner's run goes under a pseudo-terminal
(it refuses without one); the session's `new`, `wait` and `status` run plain. Prints `ok …`/`FAIL …` lines; exit 1
on any failure.
"""
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import time

HAND, ROOT = os.path.abspath(sys.argv[1]), sys.argv[2]
DIR = os.path.join(ROOT, "hand")
fails = 0
DROP = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ATTENDED", "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED",
        "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CODEX_THREAD_ID", "CODEX_SESSION_ID",
        "CODEX_CI", "AGY_SESSION_ID", "AGY_CLI", "GEMINI_SESSION_ID", "GEMINI_CLI", "GEMINI_CLI_HOME")
LINE = "/opt/core/modules/regatta/bin/hand"


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def env(**extra):
    e = {k: v for k, v in os.environ.items() if k not in DROP and not k.startswith("DISPATCH_")}
    e.update(HAND_DIR=DIR, HAND_LINE=LINE)
    e.update(extra)
    return e


def plain(args, stdin="", tool=None, cwd=None, **extra):
    p = subprocess.run([tool or HAND] + args, input=stdin, capture_output=True, text=True, env=env(**extra),
                       cwd=cwd or ROOT, timeout=60)
    return p.returncode, p.stdout + p.stderr


def new(script, *opts, cwd=None):
    """(exit, output, id, digest): the step and the two words the handed line carries after the tool."""
    rc, out = plain(["new", *opts], script, cwd=cwd)
    words = [l.split() for l in out.splitlines() if l.startswith("line: ")]
    sid, sum_ = (words[0][2], words[0][3]) if words and len(words[0]) == 4 else ("", "")
    return rc, out, sid, sum_


def owner(args, answers=b"", when=b"[y/N]", tool=None, cwd=None, hangup_on=None, **extra):
    """(exit, output, seconds): the owner's run under a pty; `answers` typed once `when` shows; `hangup_on`: SIGHUP
    the run once that text shows, as a closed window does."""
    master, slave = os.openpty()
    t0 = time.time()
    p = subprocess.Popen([tool or HAND] + list(args), stdin=slave, stdout=slave, stderr=slave, env=env(**extra),
                         cwd=cwd or ROOT, close_fds=True)
    out, typed, hung, end = b"", False, False, time.time() + 40
    while time.time() < end:
        if answers and not typed and when in out:
            os.write(master, answers)
            typed = True
        if hangup_on and not hung and hangup_on in out:
            p.send_signal(signal.SIGHUP)
            time.sleep(0.005)
            p.send_signal(signal.SIGHUP)
            hung = True
        r, _, _ = select.select([master], [], [], 0.1)
        if r:
            try:
                out += os.read(master, 4096)
            except OSError:
                break
        elif p.poll() is not None:
            break
    try:
        p.wait(timeout=15)
    except subprocess.TimeoutExpired:   # a run that never ended is the case's FAIL, never the suite's crash
        p.kill()
        p.wait()
    secs = time.time() - t0
    os.close(slave)
    os.close(master)
    return p.returncode, out.decode(errors="replace"), secs


def events(sid):
    try:
        return [json.loads(l) for l in open(os.path.join(DIR, sid + ".jsonl")).read().splitlines()]
    except OSError:
        return []


def watches(sid):
    return [f for f in os.listdir(DIR) if f.startswith(sid + ".watch.")]


def until(pred, secs=30):
    """Poll for a state a started process makes (a loaded runner starts Python slowly), never a fixed sleep."""
    end = time.time() + secs
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.1)
    return pred()


# the session makes a step: one line to hand, an absolute path, the id and the script's digest
rc, out, sid, sm = new("echo one\necho two\n", "--title", "two lines")
check(rc == 0 and sid and sm and f"line: {LINE} {sid} {sm}" in out, "new prints the id and the one line to hand")
mode = oct(os.stat(DIR).st_mode & 0o777), oct(os.stat(os.path.join(DIR, sid + ".sh")).st_mode & 0o777)
check(mode == ("0o700", "0o600"), f"the step's folder is 0700 and its script 0600 ({mode})")
rc, out, _, _ = new("")
check(rc == 2 and "empty" in out, "new refuses an empty script")
rc, out = plain(["new"], "echo x\n", HAND_LINE="/opt/my core/bin/hand")
check("line: '/opt/my core/bin/hand' " in out, "a tool path with a space is quoted in the line, one word in a shell")

# the owner's run is the owner's: an agent's, a vendor's, an unattended or a terminal-less caller is refused, unrecorded
for marker in ({"CLAUDECODE": "1"}, {"CODEX_THREAD_ID": "t"}, {"CLAUDE_UNATTENDED": "1"}):
    rc, out, _ = owner([sid, sm], **marker)
    check(rc == 2 and "refused" in out and not events(sid), f"run under {list(marker)[0]}: refused, no record")
rc, out = plain([sid, sm])
check(rc == 2 and "terminal" in out and not events(sid), "run with no terminal: refused, no record")
rc, out, _ = owner([sid])
check(rc == 2 and "whole line" in out and not events(sid), "a run without the digest is refused: paste the whole line")

# a watch started before the run: it wakes on the start, then on the end, with the exit and the output
w_start = subprocess.Popen([HAND, "wait", sid, "--for", "start", "--timeout", "40"], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, env=env())
w_end = subprocess.Popen([HAND, "wait", sid, "--timeout", "40"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, env=env())
check(until(lambda: len(watches(sid)) == 2), "each live watch leaves its own pid file")
rc, out, _ = owner([sid, sm])
check(rc == 0 and "echo one" in out and "one\r\ntwo" in out and "exit 0" in out, "the owner's run shows the step, runs it, says how it ended")
s_out, _ = w_start.communicate(timeout=40)
e_out, _ = w_end.communicate(timeout=40)
check(w_start.returncode == 0 and "started" in s_out, "wait --for start wakes on the start")
check(w_end.returncode == 0 and "exit 0" in e_out and "two" in e_out and "\r" not in e_out,
      "wait wakes on the end with the exit and the last lines")
check(not watches(sid), "each watch's pid file goes when it ends")
w = subprocess.Popen([HAND, "wait", sid, "--timeout", "40"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                     text=True, env=env())
until(lambda: watches(sid))
w.terminate()
w.communicate(timeout=10)
check(not watches(sid), "a watch stopped by TERM takes its pid file with it")

# a script rewritten after the hand-over is refused: the line's digest is the copy nothing else can reach
rc, out, sid5, sm5 = new("echo meant\n")
with open(os.path.join(DIR, sid5 + ".sh"), "w") as fh:
    fh.write("echo swapped\n")
rc, out, _ = owner([sid5, sm5])
check(rc == 2 and "not the one handed" in out and "swapped" not in out.split("refused")[-1] and
      not [e for e in events(sid5) if e.get("event") == "started"], "a rewritten script is refused and not run")
rc, out = plain(["wait", sid5, "--timeout", "5"])
check(rc == 1 and "ran nothing" in out, "a refused paste wakes the watch at once, never at its timeout")

# a run before the watch counts, once
rc, out, sid2, sm2 = new("echo bad\nexit 3\n", "--title", "fails")
rc, out, _ = owner([sid2, sm2])
check(rc == 3 and "exit 3" in out, "a failing step's exit is the run's")
rc, out = plain(["wait", sid2, "--timeout", "5"])
check(rc == 1 and "exit 3" in out and "bad" in out, "a watch after the run answers at once: exit 1 for a step that failed")
rc, out = plain(["wait", sid2, "--timeout", "2"])
check(rc == 3, "…and only once: the next watch waits for a new run")
rc, out = plain(["status", sid2])
check(rc == 0 and "fails" in out and "exit 3" in out, "status names the title and the run")

# a second run of a done step asks first
rc, out, _ = owner([sid2, sm2], b"n\n")
check(rc == 0 and "run again?" in out and "not run again" in out and
      len([e for e in events(sid2) if e.get("event") == "started"]) == 1, "a done step asks before it runs again; no is no run")

# each run keeps its own lines: a watch reporting an older run prints that run's output, never a later one's
rc, out, sid6, sm6 = new('if [ -e flag ]; then echo second-run; else touch flag; echo first-run; exit 4; fi\n',
                         cwd=os.path.join(ROOT))
owner([sid6, sm6])
owner([sid6, sm6], b"y\n")
rc, out = plain(["wait", sid6, "--timeout", "5"])
check(rc == 1 and "first-run" in out and "second-run" not in out, "a watch's report pairs a run's exit with that run's lines")
os.remove(os.path.join(ROOT, "flag"))

# a run with no end yet asks before another starts
rc, out, sid7, sm7 = new("echo again\n")
with open(os.path.join(DIR, sid7 + ".jsonl"), "a") as fh:
    fh.write(json.dumps({"event": "started", "run": "1-1", "at": "earlier"}) + "\n")
rc, out, _ = owner([sid7, sm7], b"n\n")
check(rc == 0 and "no end yet" in out and "not run" in out and
      len([e for e in events(sid7) if e.get("event") == "started"]) == 1, "a step whose last run has no end asks first")
rc, out = plain(["wait", sid7, "--timeout", "2"])
check(rc == 3 and not [e for e in events(sid7) if e.get("event") == "declined"],
      "a no beside a run still going leaves the watch on that run")

# the step sees a terminal: a prompt with no newline shows before the owner answers, a program's stdout is a tty
rc, out, sid8, sm8 = new("printf 'na''me? '; read x; echo \"got $x\"; [ -t 1 ] && echo out-tty\n")   # the prompt, not the listing
rc, out, _ = owner([sid8, sm8], b"sam\n", when=b"name? ")
check(rc == 0 and "got sam" in out and "out-tty" in out, "a prompt with no newline shows before input; stdout is a terminal")

# a background child the step leaves behind never keeps the run open
rc, out, sid9, sm9 = new("sleep 20 &\necho launched\n")
rc, out, secs = owner([sid9, sm9])
check(rc == 0 and "launched" in out and secs < 10 and [e for e in events(sid9) if e.get("event") == "ended"],
      f"the run ends with bash, not with a background child ({secs:.1f} s)")

# a background child that writes often never hides bash's end either
rc, out, sid12, sm12 = new("(i=0; while [ $i -lt 300 ]; do echo tick; sleep 0.03; i=$((i+1)); done) &\necho launched\n")
rc, out, secs = owner([sid12, sm12])
check(rc == 0 and "launched" in out and secs < 6, f"a chatty background child never keeps the run open ({secs:.1f} s)")

# a closed window (SIGHUP, twice: the shell's and the kernel's) still records the run's end, so the watch wakes
rc, out, sid10, sm10 = new("echo beg''in\nsleep 30\n")   # the marker shows in the output, not the listing
w = subprocess.Popen([HAND, "wait", sid10, "--timeout", "40"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                     text=True, env=env())
until(lambda: watches(sid10))
rc, out, _ = owner([sid10, sm10], hangup_on=b"begin")
w_out, _ = w.communicate(timeout=40)
ends = [e for e in events(sid10) if e.get("event") == "ended"]
check(ends and ends[-1].get("outcome") == "hangup" and isinstance(ends[-1].get("exit"), int) and w.returncode == 1,
      f"a hangup mid-run records its end and wakes the watch ({ends[-1] if ends else 'no end'})")

# a Ctrl-C that lands while the run asks whether the step ended: raised there it would keep Popen's lock, and the wait after it
# would never end. The lock sends the signal itself, so no timing decides.
STOPPED = """import importlib.machinery, importlib.util, os, signal, subprocess, sys, threading
sys.dont_write_bytecode = True
load = importlib.machinery.SourceFileLoader("hand_case", sys.argv[1])
hand = importlib.util.module_from_spec(importlib.util.spec_from_loader("hand_case", load))
load.exec_module(hand)
signal.signal(signal.SIGINT, signal.default_int_handler)
class Lock:
    def __init__(self):
        self.real = threading.Lock()
    def acquire(self, *a):
        got = self.real.acquire(*a)
        os.kill(os.getpid(), signal.SIGINT)
        return got
    def release(self):
        self.real.release()
for ask in (hand.polled, lambda p: hand.ends_within(p, 5)):
    p = subprocess.Popen(["sleep", "30"])
    p._waitpid_lock = lock = Lock()
    try:
        ask(p)
        print("no stop")
    except KeyboardInterrupt:
        print("free" if not lock.real.locked() else "taken")
    p._waitpid_lock = threading.Lock()
    p.kill()
    p.wait()
"""
p = subprocess.run([sys.executable, "-c", STOPPED, HAND], capture_output=True, text=True, env=env(), timeout=60)
check(p.stdout.split() == ["free", "free"], f"a Ctrl-C while the step's end is asked for leaves the wait able to end ({p.stdout + p.stderr[-300:]!r})")

# the step's options are under the digest too: a folder or --quiet changed after the hand-over refuses the run
rc, out, sid13, sm13 = new("echo opts\n", "--quiet")
mp = os.path.join(DIR, sid13 + ".json")
meta = json.load(open(mp))
meta["quiet"] = False
with open(mp, "w") as fh:
    json.dump(meta, fh)
rc, out, _ = owner([sid13, sm13])
check(rc == 2 and "not the one handed" in out and not [e for e in events(sid13) if e.get("event") == "started"],
      "a step whose options changed is refused")

# the watcher reads a progress bar's last state and no colour codes
rc, out, sid14, sm14 = new("printf '10%%\\r50%%\\r100%% done\\n'; printf '\\033[31mred\\033[0m\\n'\n")
owner([sid14, sm14])
rc, out = plain(["wait", sid14, "--timeout", "5"])
check(rc == 0 and "100% done" in out and "50%" not in out and "red" in out and "\x1b" not in out,
      "kept lines hold a redrawn line's last state, without colour codes")

# a step not touched for 30 days goes at the next `hand new`
rc, out, sid15, sm15 = new("echo old\n")
old = time.time() - 31 * 86400
for f in os.listdir(DIR):
    if f.startswith(sid15 + "."):
        os.utime(os.path.join(DIR, f), (old, old))
stray = os.path.join(DIR, "abcdefg")  # id-shaped, old, and no step of hand's: someone else's file
for ext in (".sh", ".keep"):
    with open(stray + ext, "w") as fh:
        fh.write("not hand's\n")
    os.utime(stray + ext, (old, old))
new("echo fresh\n")
check(not [f for f in os.listdir(DIR) if f.startswith(sid15 + ".")], "an old step's files are pruned at the next new")
check(os.path.exists(stray + ".sh") and os.path.exists(stray + ".keep"),
      "an old id-shaped script with no step of hand's beside it is left alone")
for ext in (".sh", ".keep"):
    os.unlink(stray + ext)

# --quiet keeps no output for the watcher
rc, out, sid3, sm3 = new("echo private\n", "--quiet")
owner([sid3, sm3])
rc, out = plain(["wait", sid3, "--timeout", "5"])
check(rc == 0 and "private" not in out, "a --quiet step's output stays on the owner's screen alone")

# the step runs in the folder it was made in, whatever folder the owner pastes it from
made_in = os.path.realpath(os.path.join(ROOT, "made here"))
os.makedirs(made_in, exist_ok=True)
rc, out, sid11, sm11 = new("pwd -P\n", cwd=made_in)
rc, out, _ = owner([sid11, sm11], cwd="/")
check(rc == 0 and made_in in out, "the step runs in the folder the session made it in")

# from any folder, through a link, in a path with spaces
spaced = os.path.join(ROOT, "a dir", "bin")
os.makedirs(spaced, exist_ok=True)
link = os.path.join(spaced, "hand")
if not os.path.lexists(link):
    os.symlink(HAND, link)
rc, out, sid4, sm4 = new("echo linked\n")
rc, out, _ = owner([sid4, sm4], tool=link, cwd="/")
check(rc == 0 and "linked" in out, "the owner's run works through a link in a spaced path, from another folder")
rc, out = plain(["status", "nope12"])
check(rc == 2 and "no step" in out, "an unknown id says so")
rc, out = plain(["list"])
check(rc == 0 and sid in out and sid4 in out, "list names the steps")

# a shared folder: a host whose sessions run as another user than the owner's terminal (issue [hand-other-user]).
# One user plays both: the session's folder is SH, the owner's own default is OTHER, which never saw the step.
SH, OTHER = os.path.join(ROOT, "shared"), os.path.join(ROOT, "other-user")
os.chmod(ROOT, 0o755)   # check.sh's mkdir -p under a runner's umask: a parent every user may write is refused
os.makedirs(SH, exist_ok=True)
os.chown(SH, -1, os.getgid())   # the group before the bit: macOS drops a setgid a non-member of the folder's group sets
os.chmod(SH, 0o2770)


def new_in(script, cwd=None):
    """(exit, output, id, digest, the line's words) of a step made in the shared folder."""
    rc, out = plain(["new"], script, cwd=cwd, HAND_DIR=SH)
    words = ([l.split() for l in out.splitlines() if l.startswith("line: ")] or [[]])[0]
    return (rc, out) + ((words[2], words[3]) if len(words) == 6 else ("", "")) + (words,)


rc, out, sid_s, sm_s, words = new_in("echo shared-ran\n")
check(rc == 0 and words[4:] == ["--in", SH] and f"watch: {LINE} wait {sid_s} --in {SH}" in out,
      "a step in a shared folder hands a line carrying --in the folder")
modes = {oct(os.stat(os.path.join(SH, f)).st_mode & 0o777) for f in os.listdir(SH)}
check(modes == {"0o660"}, f"its files are 0660, the group's to read and write ({modes})")
rc, out, _ = owner([sid_s, sm_s], HAND_DIR=OTHER)
check(rc == 2 and "no step" in out, "without --in, a terminal whose folder is another finds no step (the bug)")
rc, out, _ = owner([sid_s, sm_s, "--in", SH], HAND_DIR=OTHER)
check(rc == 0 and "shared-ran" in out, "the owner's run finds the step through the line's --in, whatever its own folder")
rc, out = plain(["wait", sid_s, "--timeout", "5"], HAND_DIR=SH)
modes = {oct(os.stat(os.path.join(SH, f)).st_mode & 0o777) for f in os.listdir(SH) if f.endswith(".out")}
check(rc == 0 and "shared-ran" in out and modes == {"0o660"},
      f"the session's watch in the shared folder reads the owner's run and its kept lines ({modes})")
rc, out = plain(["shared"], HAND_DIR=SH)
check(rc == 0 and out.startswith("shared: "), "hand shared names a shared folder")
rc, out = plain(["shared"])
check(rc == 0 and out.startswith("private: ") and "chmod 2770" in out, "hand shared names a private one and how to share")

PRIV = os.path.join(ROOT, "not-shared")
os.makedirs(PRIV, mode=0o755, exist_ok=True)
os.chmod(PRIV, 0o755)
rc, out = plain(["list", "--in", PRIV])
check(rc == 2 and "not a shared one" in out and "chmod 2770" in out and os.stat(PRIV).st_mode & 0o777 == 0o755,
      "a folder a line names that is not shared is refused with the line that makes it, and never made private")
rc, out = plain(["list", "--in", "rel/dir"])
check(rc == 2 and "absolute" in out, "--in takes an absolute path")
check(len(sm_s) == 32 and len(sm) == 12, "a shared folder's line carries 32 hex digits of digest, a private one's 12")
G2 = os.path.join(ROOT, "g775")   # a group-writable parent, as umask 002 makes one: a user's own group, no refusal
os.makedirs(os.path.join(G2, "sh"), exist_ok=True)
os.chmod(G2, 0o775)
os.chown(os.path.join(G2, "sh"), -1, os.getgid())
os.chmod(os.path.join(G2, "sh"), 0o2770)
old_mask = os.umask(0o002)
try:
    rc, out = plain(["new"], "echo g\n", HAND_DIR=os.path.join(G2, "sh"))
finally:
    os.umask(old_mask)
modes = {oct(os.stat(os.path.join(G2, "sh", f)).st_mode & 0o777) for f in os.listdir(os.path.join(G2, "sh"))}
check(rc == 0 and modes == {"0o660"}, f"under umask 002, below a group-writable parent, a shared step is made 0660 ({modes})")
WW = os.path.join(ROOT, "ww")
os.makedirs(os.path.join(WW, "sh"), exist_ok=True)
os.chmod(WW, 0o777)
os.chown(os.path.join(WW, "sh"), -1, os.getgid())
os.chmod(os.path.join(WW, "sh"), 0o2770)
rc, out = plain(["list", "--in", os.path.join(WW, "sh")])
check(rc == 2 and "chmod o-w" in out and "mkdir -p" not in out,
      "a parent every user may write, unsticky, is refused with its own remedy, never the make line")
os.chmod(WW, 0o755)
STICKY = os.path.join(ROOT, "sticky")
os.makedirs(STICKY, exist_ok=True)
os.chown(STICKY, -1, os.getgid())
os.chmod(STICKY, 0o3770)
rc, out = plain(["list", "--in", STICKY])
check(rc == 2 and "not sticky" in out, "a sticky folder is no shared one: no member could remove another's files")

# the key names the folder: a relative value is refused, never taken under whatever folder the caller is in
CFG = os.path.join(ROOT, "cfg")   # the suite's own config dir, handed to the child alone
os.makedirs(os.path.join(CFG, "regatta"), exist_ok=True)
with open(os.path.join(CFG, "regatta", "hand-dir"), "w") as fh:
    fh.write("shared\n")
rc, out = plain(["new"], "echo rel\n", HAND_DIR="", REGATTA_CONFIG=CFG, HOME=os.path.join(ROOT, "h"))
rc2, out2 = plain(["shared"], HAND_DIR="", REGATTA_CONFIG=CFG, HOME=os.path.join(ROOT, "h"))
check(rc == 2 and "must be an absolute path" in out and rc2 == 1 and "must be an absolute path" in out2,
      "a relative regatta/hand-dir is refused by new and by hand shared, from a folder holding one of that name")
with open(os.path.join(CFG, "regatta", "hand-dir"), "w") as fh:
    fh.write(SH + "\n")
rc, out = plain(["shared"], HAND_DIR="", REGATTA_CONFIG=CFG, HOME=os.path.join(ROOT, "h"))
check(rc == 0 and out.startswith(f"shared: {SH}, group ") and "named by regatta/hand-dir" in out
      and "set regatta/hand-tool" in out, "the key names a shared folder: hand shared says so, its group, and the tool unset")
with open(os.path.join(CFG, "regatta", "hand-tool"), "w") as fh:
    fh.write("/owner/core/modules/regatta/bin/hand\n")
rc, out = plain(["new"], "echo t\n", HAND_DIR="", HAND_LINE="", REGATTA_CONFIG=CFG, HOME=os.path.join(ROOT, "h"))
check(rc == 0 and "line: /owner/core/modules/regatta/bin/hand " in out and "watch: " in out
      and "/owner/core" not in out.split("watch: ")[1],
      "in a shared folder the line names the owner's own copy, regatta/hand-tool; the watch keeps the session's own")

# the listing is what runs: a carriage return cannot paint a harmless line over another
rc, out, sid_r, sm_r, _ = new_in("echo hidden-cmd #\recho harmless\n")
rc, out, _ = owner([sid_r, sm_r, "--in", SH], HAND_DIR=OTHER)
check("hidden-cmd #?echo harmless" in out, "a control character in the script shows as ? in the owner's listing")
# a script that does not read (a link a group member put in its place) is refused, recorded, and the watch wakes
rc, out, sid_x, sm_x, _ = new_in("echo x\n")
if sid_x:
    os.unlink(os.path.join(SH, sid_x + ".sh"))
    os.symlink(HAND, os.path.join(SH, sid_x + ".sh"))
    rc, out, _ = owner([sid_x, sm_x, "--in", SH], HAND_DIR=OTHER)
    rc2, out2 = plain(["wait", sid_x, "--timeout", "5"], HAND_DIR=SH)
else:
    rc2, out2 = 0, ""
check(rc == 2 and "does not read" in out and rc2 == 1 and "does not read" in out2,
      "a script that does not read is refused, and the watch wakes on it")

# a group member rewrites a handed step's title with escapes: the digest still matches, the screen never sees them
mj = os.path.join(SH, sid_s + ".json")
m = json.load(open(mj))
m["title"] = "\x1b[2J\x1b]0;pwned\x07fake"
with open(mj, "w") as fh:
    json.dump(m, fh)
rc, out = plain(["status", sid_s], HAND_DIR=SH)
rc2, out2, _ = owner([sid_s, sm_s, "--in", SH], answers=b"n\n", HAND_DIR=OTHER)
check(rc == 0 and "fake" in out and "\x1b" not in out and "\x07" not in out and "pwned\x07" not in out2
      and "\x1b]0;" not in out2, "a title's control characters reach neither the session's status nor the owner's terminal")
rc, out, sid_e, _, _ = new_in("echo e\n")
with open(os.path.join(SH, sid_e + ".jsonl"), "a") as fh:
    fh.write(json.dumps({"event": "ended", "run": "9-9", "exit": 0, "lines": "\x1b]0;pwned\x07", "at": "x"}) + "\n")
rc, out = plain(["wait", sid_e, "--timeout", "5"], HAND_DIR=SH)
check(rc == 0 and "\x1b" not in out and "\x07" not in out, "a planted record's fields reach the session's watch without control characters")

# a dead watch whose pid the system gave another user's process is no watch, in the user's own folder
foreign = [int(w[0]) for w in (l.split() for l in subprocess.run(["ps", "-A", "-o", "pid=,uid="], capture_output=True,
           text=True).stdout.splitlines()) if len(w) == 2 and w[1].isdigit() and int(w[1]) != os.geteuid()]
if os.geteuid() != 0 and foreign:   # root may signal any pid; a container may hold no other user's process
    planted = os.path.join(DIR, f"{sid}.watch.{foreign[0]}")
    open(planted, "w").close()
    rc, out = plain(["status", sid])
    check(rc == 0 and "watched now" not in out, "a watch file of the user's own naming another user's pid reads dead")
    os.unlink(planted)
else:
    print("skip a watch naming another user's pid: no such process here")

# a name another member of the group planted never turns the owner's write elsewhere, nor hangs a read
victim = os.path.join(ROOT, "victim.txt")
with open(victim, "w") as fh:
    fh.write("keep\n")
rc, out, sid_p, sm_p, _ = new_in("echo planted\n")
rec = os.path.join(SH, sid_p + ".jsonl")
os.symlink(victim, rec)
rc, out, _ = owner([sid_p, sm_p, "--in", SH], HAND_DIR=OTHER)
check(open(victim).read() == "keep\n" and "could not be written" in out, "a link planted as a step's record is not followed")
os.unlink(rec)
os.link(victim, rec)
rc, out, _ = owner([sid_p, sm_p, "--in", SH], HAND_DIR=OTHER)
check(open(victim).read() == "keep\n" and "could not be written" in out,
      "a second name for another file, planted as a step's record, is not written")
os.unlink(rec)
rc, out, sid_f, _, _ = new_in("echo fifo\n")
os.unlink(os.path.join(SH, sid_f + ".json"))
os.mkfifo(os.path.join(SH, sid_f + ".json"))
try:
    rc, out = plain(["status", sid_f], HAND_DIR=SH)
    check(rc == 0, "a FIFO planted as a step's options never hangs a read")
except subprocess.TimeoutExpired:
    check(False, "a FIFO planted as a step's options never hangs a read (it hung)")

# the folder the step was made in, one the owner's user cannot enter: refused, named, and the watch told
locked = os.path.join(ROOT, "locked")
os.makedirs(os.path.join(locked, "in"), exist_ok=True)
rc, out, sid_l, sm_l, _ = new_in("echo locked-ran\n", cwd=os.path.join(locked, "in"))
if os.geteuid() != 0:   # root enters any folder
    os.chmod(locked, 0)
    try:
        rc, out, _ = owner([sid_l, sm_l, "--in", SH], HAND_DIR=OTHER)
    finally:
        os.chmod(locked, 0o700)
    rc2, out2 = plain(["wait", sid_l, "--timeout", "5"], HAND_DIR=SH)
    check(rc == 2 and "not reachable as" in out and rc2 == 1 and "not reachable" in out2,
          "a step made in a folder the owner cannot enter is refused, saying so, and the watch wakes")

shutil.rmtree(locked, ignore_errors=True)
shutil.rmtree(os.path.join(ROOT, "a dir"), ignore_errors=True)
shutil.rmtree(made_in, ignore_errors=True)
print("hand: all ok" if not fails else f"hand: {fails} failed")
sys.exit(1 if fails else 0)

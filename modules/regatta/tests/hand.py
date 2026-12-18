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
new("echo fresh\n")
check(not [f for f in os.listdir(DIR) if f.startswith(sid15 + ".")], "an old step's files are pruned at the next new")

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

shutil.rmtree(os.path.join(ROOT, "a dir"), ignore_errors=True)
shutil.rmtree(made_in, ignore_errors=True)
print("hand: all ok" if not fails else f"hand: {fails} failed")
sys.exit(1 if fails else 0)

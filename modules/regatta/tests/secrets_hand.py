#!/usr/bin/env python3
"""secrets paste --hand's cases: the step a session makes, and the owner's run of it through `hand`.

Run by the core's check.sh: python3 secrets_hand.py <bin/secrets> <scratch dir>. The session's half runs plain; the
owner's under a pseudo-terminal of its own, whose session leader outlives it, so what it left queued and the terminal's
settings can still be read. Prints `ok …`/`FAIL …` lines; exit 1 on any failure.
"""
import atexit
import hashlib
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time
from concurrent.futures import ThreadPoolExecutor

if len(sys.argv) < 3:   # by itself, as `check --only` runs it
    sys.argv[1:] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "secrets"), tempfile.mkdtemp()]
    atexit.register(shutil.rmtree, sys.argv[2], ignore_errors=True)
SC, ROOT = os.path.realpath(sys.argv[1]), os.path.realpath(sys.argv[2])
HAND = os.path.join(os.path.dirname(SC), "hand")
VAULT, STEPS, BIN, CFG = (os.path.join(ROOT, n) for n in ("vault", "steps", "stand-in", "cfg"))
LINE = os.path.join(BIN, "hand")   # the tool the handed line names: the step runs the `secrets` beside it
DROP = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ATTENDED", "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED",
        "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CODEX_THREAD_ID", "CODEX_SESSION_ID",
        "CODEX_CI", "AGY_SESSION_ID", "AGY_CLI", "GEMINI_SESSION_ID", "GEMINI_CLI", "GEMINI_CLI_HOME", "SSH_CONNECTION",
        "SSH_TTY", "TMUX", "STY")
ON, OFF, PROMPT, YN = b"\x1b[?2004h", b"\x1b[?2004l", b"to stop): ", b"? [y/N] "
NEW = b"new-1234567890wxyz"
SET = b"\x1b[200~" + NEW + b"\x1b[201~\n"
LEADER = """import fcntl, os, signal, subprocess, sys, termios
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
STOPS = (signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM)
for s in STOPS:
    signal.signal(s, signal.SIG_IGN)
def as_a_shell():   # which starts a command with none of them ignored
    for s in STOPS:
        signal.signal(s, signal.SIG_DFL)
os.write(int(sys.argv[1]), b"%d" % subprocess.run(sys.argv[3:], preexec_fn=as_a_shell).returncode)
os.read(int(sys.argv[2]), 1)
"""
fails = 0


def check(ok, what, why=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else " (%r)" % (why,)))
    fails += not ok


def env(**extra):
    e = {k: v for k, v in os.environ.items() if k not in DROP and not k.startswith("DISPATCH_")}
    return dict(e, **dict({"SECRETS_DIR": VAULT, "SECRETS_HOST": "h", "HAND_DIR": STEPS, "HAND_LINE": LINE, "REGATTA_CONFIG": CFG,
                           "PATH": BIN + ":" + e["PATH"]}, **extra))


def plain(args, tool=SC, **extra):
    p = subprocess.run([tool, *args], input=NEW.decode() + "\n", capture_output=True, text=True, env=env(**extra), cwd=ROOT, timeout=60)
    return p.returncode, p.stdout, p.stderr


def made(*args, folder=STEPS, **extra):
    """The step `--hand` made: its id, the line's words after the tool, the script, the options, and what was said."""
    rc, out, err = plain(["paste", "--hand", *args], CLAUDECODE="1", **extra)   # an agent's shell, as a session's is
    line = next((l.split()[1:] for l in out.splitlines() if l.startswith("line: ")), [])
    if rc or len(line) < 3:
        return "", [], "", {}, "%s %s%s" % (rc, out, err)
    with open(os.path.join(folder, line[1] + ".sh")) as sh, open(os.path.join(folder, line[1] + ".json")) as js:
        return line[1], line, sh.read(), json.load(js), out


def owner(args, typed, tool=HAND, **extra):
    """(exit, output, left, same): the owner's run. typed, in order: bytes are typed, a string is waited for in the output,
    a number sleeps, a function is called. left: what it left queued; same: the terminal's settings are as they were."""
    master, slave = os.openpty()
    was = termios.tcgetattr(slave)
    (rc_r, rc_w), (hold_r, hold_w) = os.pipe(), os.pipe()
    p = subprocess.Popen([sys.executable, "-c", LEADER, str(rc_w), str(hold_r), tool, *args], stdin=slave, stdout=slave,
                         stderr=slave, env=env(**extra), cwd="/", pass_fds=(rc_w, hold_r), start_new_session=True)
    out, rc, typed, end = b"", None, list(typed), time.time() + 40
    while time.time() < end and (rc is None or select.select([master], [], [], 0.1)[0]):
        if typed and rc is None and (not isinstance(typed[0], str) or typed[0].encode() in out):
            t = typed.pop(0)
            if isinstance(t, bytes):
                os.write(master, t)
            elif callable(t):
                t()
            elif not isinstance(t, str):
                time.sleep(t)
            continue
        ready = select.select([master, rc_r] if rc is None else [master], [], [], 0.2)[0]
        if master in ready:
            out += os.read(master, 4096)
        if rc_r in ready:
            rc = int(os.read(rc_r, 16))
    if rc is None:
        os.killpg(p.pid, 9)
    mode = termios.tcgetattr(slave)
    mode[3] &= ~getattr(termios, "PENDIN", 0)   # the kernel sets it by itself
    same = mode == was
    mode[3] &= ~termios.ICANON
    mode[6][termios.VMIN], mode[6][termios.VTIME] = 0, 2
    termios.tcsetattr(slave, termios.TCSANOW, mode)
    left = os.read(slave, 4096) if rc is not None else b""
    os.write(hold_w, b"x")
    p.wait(timeout=10)
    for fd in (master, slave, rc_r, rc_w, hold_r, hold_w):
        os.close(fd)
    return rc, out, left, same


def body(name="app.env"):
    with open(os.path.join(VAULT, name), "rb") as fh:
        return fh.read()


def seen(path):
    """A function that waits for that file: the stand-in is inside its write."""
    def wait():
        end = time.time() + 15
        while not os.path.exists(path) and time.time() < end:
            time.sleep(0.02)
    return wait


for folder in (VAULT, BIN, CFG):
    os.makedirs(folder)
ODD = "it's $(id); x"
for name in ("app", "refused", "stopped", "quit", "late", "killed", "waited", "stuck", "own.h", ODD):
    with open(os.path.join(VAULT, name + ".env"), "w") as fh:
        fh.write("K=old\n")
os.mkfifo(os.path.join(VAULT, "pipe.env"))   # opening it would hang: --hand reads the listing alone
with open(os.path.join(BIN, "pbcopy"), "w") as fh:   # no case clears the clipboard of the host it runs on
    fh.write("#!/bin/sh\nexit 0\n")
# The verb beside the line's `hand`: with STALL its write to the file says so and then takes STALL_FOR
# seconds, or until a file of that name with `.go` after it is there.
with open(os.path.join(BIN, "secrets"), "w") as fh:
    fh.write("""#!%s
import os, runpy, sys, time
real = os.write
def w(fd, data):
    if not os.isatty(fd) and os.environ.get("STALL"):
        open(os.environ["STALL"], "w").close()
        end = time.monotonic() + float(os.environ["STALL_FOR"])
        while time.monotonic() < end and not os.path.exists(os.environ["STALL"] + ".go"):
            time.sleep(0.05)
    return real(fd, data)
os.write = w
sys.argv = [%r] + sys.argv[1:]
runpy.run_path(%r, run_name="__main__")
""" % (sys.executable, SC, SC))
UNKILLED = os.path.join(BIN, "hand-unkilled")   # `hand` where no kill reaches the step, as one asleep in the kernel
with open(UNKILLED, "w") as fh:
    fh.write("#!%s\nimport runpy, subprocess, sys\nsubprocess.Popen.kill = lambda self: None\nsys.argv = [%r] + sys.argv[1:]\n"
             "runpy.run_path(%r, run_name='__main__')\n" % (sys.executable, HAND, HAND))
for name in ("pbcopy", "secrets", "hand-unkilled"):
    os.chmod(os.path.join(BIN, name), 0o755)

# The session's half: a refusal makes no step, and nothing after --hand reaches the prompt.
for args, word in ((("ap", "K"), "no-file"), (("../vault/app", "K"), "no-file"), (("app", "1K"), "bad-key"), (("app", "K;id"), "bad-key"),
                   (("app.h", "K", "--host"), "no-file"), (("app",), "usage"), ((), "usage"), (("app", "K", "x"), "usage"),
                   (("app", "K", "--dry-run"), "usage"), (("app", "K", "--mark"), "usage")):
    rc, out, err = plain(["paste", "--hand", *args], CLAUDECODE="1")
    check(rc == 2 and not out and "(%s): no step made" % word in err and not os.path.exists(STEPS), "--hand %s: refused, no step" % " ".join(args), (rc, out, err))
for args in (["--hand", "app", "K", "--dry-run"], ["--hand", "app", "K", "x"], ["app", "K", "--hand"], ["app", "K", "--host", "--hand"], ["--hand", "app", "K"]):
    rc, out, left, same = owner(["paste", *args], [], tool=SC)   # in a terminal of the owner's, where paste itself would ask
    check(rc in (0, 2) and PROMPT not in out and ON not in out and same, "paste %s in a terminal: never the prompt" % " ".join(args), (rc, out))

sid, line, script, opts, said = made("app", "K")
check(script == "exec %s paste app K\n" % os.path.join(BIN, "secrets"), "the step's script: the owner's verb, NAME and KEY, no --dry-run", (script, said))
check(opts.get("quiet") is True and opts.get("cwd") == "/" and opts.get("title") == "a vault value", "quiet, made in /, its title naming neither", opts)
check(line == [LINE, sid, hashlib.sha256(json.dumps([script, "/", True]).encode()).hexdigest()[:12]], "the line's digest is the script's, its folder's and --quiet's", line)
rc, out, _ = plain(["status", sid], tool=HAND)
check(rc == 0 and out.splitlines()[0] == "step %s: a vault value (quiet)" % sid and "not run yet" in out, "hand status knows the step", out)
check("writes: app.env in %s (" % VAULT in said, "the file the step writes, its folder with it", said)
check("watch: %s wait %s\n" % (LINE, sid) in said and "`%s status %s`" % (LINE, sid) in said, "the watch and the status command", said)
flat = " ".join(said.split())
check(all(w in flat for w in (" 5 nothing written: no line for KEY.", "lists KEY as waiting for a value,", " 6 nothing written: ", "-9 `hand` killed the run",
                              "The watch ends 0: the value is written", "`not-killed`", "-1, -2, -3 and -15 say the same", "any other negative exit, a crash", "any other: `secrets` did not start")), "it says what each exit asks of the session", said)
lists = next((l.split("`")[1] for l in said.splitlines() if l.endswith(" check`")), "")
told = plain(["paste", "app", "K"], CLAUDECODE="1")[2].partition("`")[2].partition(" paste --hand NAME KEY`")[0]
check(os.path.isabs(told) and os.access(told, os.X_OK) and lists == told + " check", "the tool is named by its path, in the refusal of an agent's paste too", (told, lists))
sid, _, script, _, said = made("app", "K", "--host")
check(script.endswith("/secrets paste app K --host\n") and "lists KEY as empty on this host," in " ".join(said.split()) and "never another host's" in said, "--host: in the script, and its own words for exit 5", (script, said))
sid, _, script, _, said = made("own.h", "K")
check(script.endswith("/secrets paste own.h K\n") and "Name KEY under `# per-host`" in said and "lists KEY as empty on this host," in " ".join(said.split()), "this host's file by its own name: the same words, no --host", (script, said))
sid, _, script, _, said = made(ODD, "K")
words = subprocess.run(["bash", "-c", "exec() { printf '%s\\n' \"$@\"; }\n" + script], capture_output=True, text=True).stdout.splitlines()
check(words == [os.path.join(BIN, "secrets"), "paste", ODD, "K"], "a NAME that needs quoting is one word of the script", (script, said))
check(made("pipe", "K")[0] != "", "the vault file is never opened")
rc, out, err = plain(["paste", "--hand", "app", "K"], CLAUDECODE="1", HAND_DIR=os.path.join(VAULT, "app.env", "x"))
check(rc == 2 and not out and "(no-step)" in err and "could not be written" in err, "`hand new` refused: its words, no line", (rc, out, err))

SH, KEYS = os.path.join(ROOT, "shared"), os.path.join(CFG, "regatta")
os.chmod(ROOT, 0o755)   # a parent every user may write is refused
os.makedirs(KEYS)
os.makedirs(SH)
os.chown(SH, -1, os.getgid())   # the group before the bit: macOS drops a setgid a non-member of the folder's group sets
os.chmod(SH, 0o2770)
for key, value in (("hand-dir", SH), ("hand-tool", "/owner/my core/bin/hand")):
    with open(os.path.join(KEYS, key), "w") as fh:
        fh.write(value + "\n")
rc, out, err = plain(["paste", "--hand", "app", "K"], CLAUDECODE="1", HAND_DIR="", HAND_LINE="")
steps = [n for n in os.listdir(SH) if n.endswith(".sh")]
script = open(os.path.join(SH, steps[0])).read() if steps else ""
check(rc == 0 and script == "exec '/owner/my core/bin/secrets' paste app K\n" and " --in %s\n" % SH in out and "/owner/" not in out.split("watch: ")[1]
      and "writes: app.env in the owner's own regatta/secrets (" in out and VAULT not in out,
      "a shared steps' folder: the secrets beside regatta/hand-tool, the owner's copy", (script, out, err))
rc, out, err = plain(["paste", "--hand", "app", "K"], CLAUDECODE="1", HAND_LINE="")   # a private folder: the key is not asked
step = next((l.split()[-2] for l in out.splitlines() if l.startswith("line: ")), "none")
script = open(os.path.join(STEPS, step + ".sh")).read() if step != "none" else ""
check("/owner/" not in script and script.endswith("/regatta/bin/secrets paste app K\n"), "a private one: the core's own", (script, out, err))


# The owner's half, through `hand`: eight runs at once, each on a file of its own.
def through(name, typed, **extra):
    sid, line, _, _, said = made(name, "K")
    ran = owner(line[1:], typed, **extra)
    waited = plain(["wait", sid, "--timeout", "5"], tool=HAND)
    kept = b"".join(open(os.path.join(STEPS, n), "rb").read() for n in os.listdir(STEPS) if n.startswith(sid + "."))
    ends = [e for e in map(json.loads, open(os.path.join(STEPS, sid + ".jsonl"))) if e.get("event") == "ended"]
    return (*ran, waited, kept, ends[-1] if ends else {}, said)


def stall(name, seconds):
    path = os.path.join(ROOT, name + ".in-write")
    return seen(path), {"STALL": path, "STALL_FOR": str(seconds)}


ASK, YES = PROMPT.decode(), YN.decode()
late, killed, waited, stuck = stall("late", 2), stall("killed", 60), stall("waited", 60), stall("stuck", 60)
with ThreadPoolExecutor(8) as pool:
    runs = {n: pool.submit(through, n, typed, **extra) for n, typed, extra in (
        ("app", [ASK, SET, YES, b"y\n"], {}),
        ("refused", [ASK, b"\x1b[200~two words\x1b[201~\n"], {}),
        ("stopped", [ASK, 0.2, b"\x03"], {}),
        ("quit", [ASK, 0.2, b"\x1c"], {}),
        ("stuck", [ASK, SET, YES, b"y\n", stuck[0], b"\x03", 0.5, b"\x03", 1, b"\x03"], dict(stuck[1], tool=UNKILLED)),
        ("late", [ASK, SET, YES, b"y\n", late[0], b"\x03"], late[1]),
        ("killed", [ASK, SET, YES, b"y\n", killed[0], b"\x03", 0.5, b"\x03"], killed[1]),
        ("waited", [ASK, SET, YES, b"y\n", waited[0], b"\x03", 0.5, SET + b"echo x\n"], waited[1]))}
runs = {n: f.result() for n, f in runs.items()}

rc, out, left, same, wait, kept, end, _ = runs["app"]
check(rc == 0 and body() == b"K=" + NEW + b"\n" and end.get("exit") == 0 and wait[0] == 0, "the owner's run writes the value; its record and the watch say exit 0", runs["app"])
check(b"\xe2\x80\xa6wxyz" in out and NEW not in out and b"wxyz" not in kept and b"wxyz" not in "".join(wait[1:]).encode(), "the last four on the owner's screen alone, no part of the value kept", (out, kept, wait))
rc, out, left, same, wait, kept, end, _ = runs["refused"]
check(rc == 2 and end.get("exit") == 2 and wait[0] == 1 and "exit 2" in wait[1] and b"two w" not in out + kept and body("refused.env") == b"K=old\n", "a refused value: exit 2 in the record", runs["refused"])
rc, out, left, same, wait, kept, end, _ = runs["stopped"]
check(end.get("exit") == 130 and out.rfind(ON) < out.rfind(OFF) and same and left == b"" and body("stopped.env") == b"K=old\n", "Ctrl-C at the prompt: exit 130, bracketed paste off, the terminal as it was", runs["stopped"])
rc, out, left, same, wait, kept, end, _ = runs["quit"]
check((end.get("outcome"), end.get("exit"), wait[0]) == ("quit", 130, 1) and same and left == b"", "Ctrl-\\ at the prompt: a stop like the others, recorded", runs["quit"])
rc, out, left, same, wait, kept, end, _ = runs["stuck"]
check(rc == 1 and end.get("outcome") == "not-killed" and end.get("exit", 0) is None and end["t"] - os.stat(stuck[1]["STALL"]).st_mtime < 30 and wait[0] == 1, "a step no kill reaches: the run ends all the same, and says so", runs["stuck"])
with open(stuck[1]["STALL"] + ".go", "w"):   # the step `hand` was kept from killing ends by itself: its pid may be another's by now
    pass
rc, out, left, same, wait, kept, end, _ = runs["late"]
check((end.get("outcome"), end.get("exit"), wait[0]) == ("interrupted", 0, 0) and body("late.env") == b"K=" + NEW + b"\n", "a Ctrl-C the write outlives: interrupted, exit 0, and written", runs["late"])
for name, what in (("killed", "a second Ctrl-C during the write"), ("waited", "one Ctrl-C, the write past hand's 5 s, a paste meanwhile")):
    rc, out, left, same, wait, kept, end, said = runs[name]
    check(end.get("exit") == -9 and wait[0] == 1 and "exit -9" in wait[1] and "  -9   `hand` killed the run" in said, what + ": a negative exit, which --hand's words cover", runs[name])
    check(same and out.rfind(ON) < out.rfind(OFF) and left == b"" and NEW not in out, "  the killed step's terminal is put back, nothing left for the shell", (out, left, same))

sid, line, _, _, _ = made("app", "K")
owner(line[1:], [ASK, 0.2, b"\x03"])
# Twice: Python's input() sees a Ctrl-C that lands between its prompt and its read only at the next key.
rc, out, left, same = owner(line[1:], ["again? [y/N]", 0.5, b"\x03", 2, b"\x03"])
with open(os.path.join(STEPS, sid + ".jsonl")) as fh:
    said = [json.loads(l).get("event") for l in fh]
check(rc == 0 and said[-1] == "declined" and b"Traceback" not in out, "Ctrl-C at hand's own question: a no, recorded", (rc, out, said))

print("secrets paste --hand: all ok" if not fails else "secrets paste --hand: %d failed" % fails)
sys.exit(1 if fails else 0)

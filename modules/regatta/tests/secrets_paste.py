#!/usr/bin/env python3
"""secrets paste's cases: the owner's read of a value at a hidden prompt, as a dry run, and the write after it.

Run by the core's check.sh: python3 secrets_paste.py <bin/secrets> <scratch dir>. Each case runs the verb under a
pseudo-terminal of its own, types what a terminal sends (a paste between its markers), and judges the exit, the
output and what is left queued; eight run at once. Prints `ok …`/`FAIL …` lines; exit 1 on any failure.
"""
import atexit
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import SimpleNamespace

if len(sys.argv) < 3:   # by itself, as `check --only` runs it
    sys.argv[1:] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "secrets"), tempfile.mkdtemp()]
    atexit.register(shutil.rmtree, sys.argv[2], ignore_errors=True)
SC, ROOT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
VAULT = os.path.join(ROOT, "vault")
MAC = sys.platform == "darwin"
fails = 0
DROP = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ATTENDED", "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED",
        "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CODEX_THREAD_ID", "CODEX_SESSION_ID",
        "CODEX_CI", "AGY_SESSION_ID", "AGY_CLI", "GEMINI_SESSION_ID", "GEMINI_CLI", "GEMINI_CLI_HOME", "SSH_CONNECTION", "SSH_TTY",
        "TMUX", "STY")
S, E, ON, OFF = b"\x1b[200~", b"\x1b[201~", b"\x1b[?2004h", b"\x1b[?2004l"
PROMPT, HINT, AGAIN, YN = b"to stop): ", b"press Return to finish", "value again: ", "? [y/N] "
BIN = os.path.join(ROOT, "bin")   # a pbcopy of the suite's own: no case clears the clipboard of the host it runs on
NEW = b"new-1234567890wxyz"
TAKEN = b"K in app.env: 18 characters, \xe2\x80\xa6wxyz (now 1 character)"
RC = {"interrupted": 130, "changed": 3, "write-failed": 4, "no-key": 5, "by-hand": 6}   # every other refusal exits 2
# The terminal's session leader: it runs the verb in the foreground and outlives it, so what the verb left queued
# can still be read. It ignores the signals the cases send, and so starts the verb as a background job starts.
LEADER = """import fcntl, os, signal, subprocess, sys, termios
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
for s in (signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM):
    signal.signal(s, signal.SIG_IGN)
behind = os.setpgrp if os.environ.pop("BEHIND", "") else None   # a process group of its own, as a shell's `&` gives
os.write(int(sys.argv[1]), b"%d" % subprocess.run(sys.argv[3:], preexec_fn=behind).returncode)
os.read(int(sys.argv[2]), 1)
"""


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def env(**extra):
    e = {k: v for k, v in os.environ.items() if k not in DROP and not k.startswith("DISPATCH_")}
    return dict(e, **dict({"SECRETS_DIR": VAULT, "SECRETS_HOST": "h", "PATH": BIN + ":" + e["PATH"]}, **extra))


def seed():
    os.makedirs(VAULT)
    os.makedirs(BIN)
    with open(os.path.join(BIN, "pbcopy"), "w") as fh:
        fh.write('#!/bin/sh\n[ -z "$CLEARED" ] || : > "$CLEARED"\n'
                 'while [ -n "$HOLD" ] && [ ! -e "$HOLD" ]; do sleep 0.05; done\nexit "${PBCOPY_RC:-0}"\n')
    os.chmod(os.path.join(BIN, "pbcopy"), 0o755)
    with open(os.path.join(BIN, "tmux"), "w") as fh:
        fh.write('#!/bin/sh\n[ "$*" = "show-environment SSH_CONNECTION" ] && printf "%s\\n" "$TMUX_SAYS"\n')
    os.chmod(os.path.join(BIN, "tmux"), 0o755)
    for name, text in (("app.env", "K=1\n"), ("app.h.env", "H=1\n"), ("app.p.env", "H=1\n")):
        with open(os.path.join(VAULT, name), "w") as fh:
            fh.write(text)


def body():
    return {n: open(os.path.join(VAULT, n), "rb").read() for n in sorted(os.listdir(VAULT))}


def look(fd):
    """The terminal's whole settings (PENDIN aside, which the kernel sets by itself), and whether a read of it waits."""
    mode = termios.tcgetattr(fd)
    mode[3] &= ~getattr(termios, "PENDIN", 0)
    return mode, os.get_blocking(fd)


def run(typed, args=("app", "K", "--dry-run"), ahead=b"", blocking=True, odd=None, tool=SC, **extra):
    """(exit, output, left, restored): the verb under a pty. typed, in order: bytes are typed, a number sleeps, a
    string waits for that text in the output, a signal is sent, a function is called. left: what the verb left
    queued; restored: bracketed paste on before the prompt and off after it, and the terminal as it was. odd changes its settings first."""
    master, slave = os.openpty()
    os.set_blocking(slave, blocking)
    if odd:
        mode = termios.tcgetattr(slave)
        odd(mode)
        termios.tcsetattr(slave, termios.TCSANOW, mode)
    was = look(slave)
    if ahead:   # typed before the verb starts
        os.write(master, ahead)
    rc_r, rc_w = os.pipe()
    hold_r, hold_w = os.pipe()
    p = subprocess.Popen([sys.executable, "-c", LEADER, str(rc_w), str(hold_r), tool, "paste", *args], stdin=slave,
                         stdout=slave, stderr=slave, env=env(**extra), cwd="/", pass_fds=(rc_w, hold_r),
                         start_new_session=True)
    out, rc, typed, end = b"", None, list(typed), time.time() + 30
    while time.time() < end and (rc is None or select.select([master], [], [], 0.1)[0]):
        if typed and isinstance(typed[0], str) and typed[0].encode() in out:
            typed.pop(0)
        elif typed and not isinstance(typed[0], str) and rc is None:
            t = typed.pop(0)
            if isinstance(t, bytes):
                os.write(master, t)
            elif isinstance(t, signal.Signals):
                os.killpg(p.pid, t)
            elif callable(t):
                t()
            else:
                time.sleep(t)
            continue
        ready = select.select([master, rc_r] if rc is None else [master], [], [], 0.2)[0]
        if master in ready:
            out += os.read(master, 4096)
        if rc_r in ready:
            rc = int(os.read(rc_r, 16))
    if rc is None:
        os.killpg(p.pid, signal.SIGKILL)
    same, mode = look(slave) == was, termios.tcgetattr(slave)
    os.set_blocking(slave, True)
    mode[3] &= ~termios.ICANON
    mode[6][termios.VMIN], mode[6][termios.VTIME] = 0, 2
    termios.tcsetattr(slave, termios.TCSANOW, mode)
    left = os.read(slave, 4096) if rc is not None else b""
    os.write(hold_w, b"x")
    p.wait(timeout=10)
    for fd in (master, slave, rc_r, rc_w, hold_r, hold_w):
        os.close(fd)
    return rc, out, left, same and 0 <= out.find(ON) < out.find(PROMPT) < out.rfind(OFF)


POOL, cases = ThreadPoolExecutor(8), []


def case(typed, code, what, want=None, prompted=True, secret=NEW, **kw):
    """Queue one run: it ends with that outcome word, or (None) prints want (TAKEN where none is given), with nothing left queued, the terminal
    as it was and secret not shown: a part of what the case types, named wherever that is not NEW."""
    typed = [PROMPT.decode(), *typed] if prompted else typed
    cases.append((what, code, want, prompted, secret, POOL.submit(run, typed, **kw)))


def judge(what, code, want, prompted, secret, ended):
    rc, out, left, restored = ended.result()
    if code is None:
        good = rc == 0 and (want or TAKEN) in out
    else:
        good = (rc == RC.get(code, 2) and b"(%s)" % code.encode() in out and b"would set" not in out
                and b"(written)" not in out and (b"nothing written" in out) == (code != "write-failed") and (want is None or want in out))
    good = good and left == b"" and secret not in out and (PROMPT in out) == prompted and (restored or not prompted)
    check(good, "%s: %s" % (what, code or "taken") + ("" if good else " (rc %s, left %r, restored %s, %r)" % (
        rc, left, restored, out[-300:])))


seed()
before = body()

# A stop at every line of a whole run, one fork each: the driver's trace sends it, and a mark of the driver's own ends the
# read of what the terminal got, so no timing decides. The exit says what the file holds: 0 the value, 130 what it held.
SWEEP = """import importlib.machinery, importlib.util, os, select, signal, sys, termios
sys.dont_write_bytecode = True
load = importlib.machinery.SourceFileLoader("sc", sys.argv[1])
sc = importlib.util.module_from_spec(importlib.util.spec_from_loader("sc", load))
load.exec_module(sc)
RUN = ("cmd_paste", "judged", "paste", "pasted", "ask", "settle", "on_terminal", "drained", "restore", "entered", "queued", "confirm", "read_vault", "write", "unchanged",
       "over_ssh", "clear_clipboard", "drop_queued", "say")
def one(n):
    vault = sc.SECRETS / str(n)
    sc.SECRETS = vault
    vault.mkdir()
    (vault / "app.env").write_text("K=old\\n")
    master, slave = os.openpty()
    os.dup2(slave, 0)
    os.set_blocking(0, False)
    was = termios.tcgetattr(0)
    seen = [1]   # cmd_paste's own first line is before its try
    flush, fed = termios.tcflush, []
    def typed(fd, queue):   # the value arrives once the input was flushed, and never waits
        flush(fd, queue)
        if not sc.stopped and not fed:
            fed.append(os.write(master, b"abcdefghijkl\\nabcdefghijkl\\n"))
    def shown(*args, **kw):   # and the answer once the question shows
        print(*args, **kw)
        if args[0].endswith("[y/N] "):
            os.write(master, b"y\\n")
    sc.print = shown
    sc.termios.tcflush = typed
    def trace(frame, event, arg):
        if frame.f_code.co_name not in RUN:
            return None
        if event == "line":
            seen[0] += 1
            if seen[0] == n + 1:
                os.kill(os.getpid(), signal.SIGINT)
        return trace
    sc.owner_terminal = lambda: None
    sys.settrace(trace)
    try:
        rc = sc.cmd_paste(["app", "K"])
    except BaseException:
        rc = None
    sys.settrace(None)
    held = {0: "K=abcdefghijkl\\n", 130: "K=old\\n"}.get(rc) == (vault / "app.env").read_text()
    same = termios.tcgetattr(0) == was and not os.get_blocking(0)
    os.write(0, b"<END>")
    os.set_blocking(master, True)
    out = b""
    while b"<END>" not in out:   # the alarm bounds it
        out += os.read(master, 4096)
    on, off = out.rfind(sc.PASTE_ON), out.rfind(sc.PASTE_OFF)
    os._exit(3 if seen[0] <= n else 0 if same and on <= off and held else 1)
def early(n):   # a stop at any line of a refusal before the prompt: a refusal or a stop, never a traceback
    seen = [1]   # cmd_paste's own first line is before its try
    master, slave = os.openpty()
    os.dup2(slave, 0)
    os.write(master, b"typed-ahead\\n")
    def trace(frame, event, arg):
        if frame.f_code.co_name not in ("cmd_paste", "judged", "paste", "pasted", "drop_queued", "say"):
            return None
        if event == "line":
            seen[0] += 1
            if seen[0] == n + 1:
                os.kill(os.getpid(), signal.SIGINT)
        return trace
    sc.owner_terminal = lambda: None
    sys.settrace(trace)
    try:
        rc = sc.cmd_paste(["ap", "K", "--dry-run"])
    except BaseException:
        rc = None
    sys.settrace(None)
    left = select.select([0], [], [], 0)[0]   # a whole line still queued reads at once
    os._exit(3 if seen[0] <= n else 0 if rc in (2, 130) and not left else 1)
def sweep(one, first):   # four at a time; n: the first line past the run's last
    bad, n = [], first
    while n < 600:
        pids = {}
        for k in range(n, n + 4):
            pids[k] = os.fork()
            if not pids[k]:
                signal.alarm(20)
                one(k)
        ends = {k: os.waitpid(pid, 0)[1] for k, pid in pids.items()}
        bad += [(k, status) for k, status in ends.items() if status not in (0, 3 << 8)]
        past = [k for k, status in ends.items() if status == 3 << 8]
        if past:
            return bad, past[0]
        n += 4
    return bad, n
(bad, n), (bad2, n2) = sweep(one, 2), sweep(early, 2)
asked = []
def gone(fd):
    asked.append(fd)
    raise termios.error(5, "gone")
first = sc.SECRETS / "2"   # the first run's vault, which holds app.env
sc.SECRETS = first
sc.owner_terminal, sc.termios.tcgetattr = lambda: None, gone
rc = sc.cmd_paste(["app", "K", "--dry-run"])
print("lines", n - 1, "bad", bad, "early lines", n2 - 1, "bad", bad2, "gone", rc)
sys.exit(0 if 80 < n < 600 and 10 < n2 < 600 and not bad and not bad2 and asked and rc == 2 else 1)
"""
SWEPT = os.path.join(ROOT, "sweep")
os.makedirs(SWEPT)   # it runs beside the cases; its last step sets fd 0 blocking: never the caller's
SAID = open(os.path.join(ROOT, "sweep.log"), "w+b")   # a file: a pipe nobody reads yet could fill and hold it
swept = subprocess.Popen([sys.executable, "-c", SWEEP, SC], stdin=subprocess.DEVNULL, stdout=SAID, stderr=SAID, env=env(SECRETS_DIR=SWEPT),
                         start_new_session=True)

# The paste, between the terminal's markers.
case([S + NEW + E, b"\n"], None, "a bracketed single line")
case([S + NEW + b"\n" + E, HINT.decode(), b"\n"], None, "a value copied with its newline, then Return")
case([S + NEW + b"\r\n" + E + b"\r"], None, "  and with a CRLF, Return as a terminal sends it")
case([S + NEW + b"\n" + E, HINT.decode(), 0.5, signal.SIGINT], "interrupted", "the same with no second Return waits at the hint")
case([S + b"line-1\nline-2", 0.005, b"\nline-3" + E, b"\n"], "multiline", "three lines in two chunks 5 ms apart", secret=b"line-")
case([S + b"line-1\nline-2\n", 0.6, b"line-3\necho x\n" + E, b"\n"], "multiline", "three lines, the second chunk late", secret=b"line-")
case([S + b"{\n" + b"a" * 1010 + b"\n", 0.3, b"}\n" + E, b"\n"], "too-long", "a long line inside a paste, its end still to come", secret=b"aaaa")
case([S + b"line-1\x04cd\n", 0.3, b"\x04", 0.3, b"line-3" + E + b"\n"], "multiline", "a paste holding Ctrl-D bytes, read to its end", secret=b"line-")
case([S + b"abcdef\x04ghijkl" + E + b"\n"], "control", "  one line holding one is refused for it", secret=b"def")
case([S + b"abcdef\x04", 0.3, b"\n" + E + b"\n"], "control", "  and one that ends its line with one", secret=b"def")
case([S + b"line-1\n" + b"\x04" * 120, 0.3], "interrupted", "a paste that never ends, reading as empty: bounded", secret=b"line-")
for byte in b"\x7f\x0f\x11\x12\x13\x14\x15\x16\x17\x19\x1a":   # what a terminal acts on: DEL, ^O, ^Q, ^R, ^S, ^T (a Mac), ^U, ^V, ^W, ^Y, ^Z
    case([S + b"abcdefghij%cklmnop" % byte + E + b"\n"], "control", "a paste holding the byte 0x%02x" % byte, secret=b"klmnop")
case([S + b"abcdefghijkl\nsecond\x15" + E + b"\n"], "multiline", "a paste whose second line ends in ^U", secret=b"efghi")
case([b"abc" + S + NEW + E + b"\n"], "typed-and-pasted", "text typed before a paste")
case([S + NEW + E + b"abc\n"], "typed-and-pasted", "text typed after a paste")
case([b"abc" + S + NEW + b"\n", 0.3, b"L2" + E + b"\n"], "typed-and-pasted", "text typed before a paste of two lines")
case([S + NEW + E + S + NEW + E + b"\n"], "typed-and-pasted", "two pastes")

# Typed, or a terminal that brackets nothing.
case([NEW + b"\n", AGAIN, NEW + b"\n"], None, "an unbracketed line, entered twice")
case([NEW + b"\n", AGAIN, S + NEW + E + b"\n"], None, "  and typed once, then pasted")
case([NEW + b"\n", AGAIN, b"\n", "an empty line; ", NEW + b"\n"], None, "  copied with its newline, Return pressed after it")
case([NEW + b"\r\n", "an empty line; ", NEW + b"\r\n"], None, "  and copied with a CRLF")
case([NEW + b"\n", AGAIN, b"\n", "an empty line; ", b"\n"], "no-match", "two empty lines at the second entry")
case([NEW + b"\n", AGAIN, b"new-1234567890wxyZ\n"], "no-match", "two entries that differ", secret=b"new-")
case([NEW + b"\nsecond-line\n"], "no-match", "two lines pasted where the terminal marks none: the second is no second entry", secret=b"second-")
case([b"890wxyz\n", AGAIN, S + NEW + E + b"\n"], "no-match", "the end of a paste begun before the prompt, then the whole value", secret=b"wxyz")
case([b"890wxyz", 0.2, S + NEW + E + b"\n"], "typed-and-pasted", "  and with no Return between", secret=b"wxyz")
case([NEW + b"\n", AGAIN, b"\x04"], "interrupted", "Ctrl-D at the second entry")
case([S + NEW + E + b"\n"], None, "a line typed before the prompt is no part of the value", ahead=b"typed-ahead\n")
case([b"\x04"], "interrupted", "Ctrl-D at the prompt")
case([b"abcdef\x04"], "interrupted", "Ctrl-D after some text", secret=b"def")
for s in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM, signal.SIGQUIT):
    case([s], "interrupted", s.name)
case([b"\x03"], "interrupted", "Ctrl-C typed at the terminal")
case([signal.SIGINT, signal.SIGTERM, signal.SIGHUP], "interrupted", "three stops at once")
case([S + NEW + E + b"\n"], None, "a terminal left non-blocking", blocking=False)


def odd(flag, eol=None, off=0):
    def change(mode):
        mode[0] = (mode[0] | flag) & ~off
        if eol:
            mode[6][termios.VEOL] = eol
    return change


case(["abcdefghijk\u00e9".encode() + b"\n"], "not-ascii", "a terminal left stripping the eighth bit", odd=odd(termios.ISTRIP), secret=b"abcde")
case([S + NEW + E + b"\r"], None, "a terminal left ignoring Return", odd=odd(termios.IGNCR))
case([S + NEW + E + b"\r"], None, "a terminal left not turning Return into a newline", odd=odd(0, off=termios.ICRNL))
case([S + NEW + E + b"\n"], None, "a terminal left turning a newline into a return", odd=odd(termios.INLCR))
case([S + NEW + E + b"\n"], None, "a terminal left with - ending a line", odd=odd(0, b"-"))

# The length: 1,000 bytes or more is refused; past a Mac terminal's 1,024 the line never ends, and Ctrl-C does.
case([b"a" * 1000 + b"\n"], "too-long", "1,000 ASCII bytes", secret=b"aaaa")
case(["é".encode() * 505 + b"\n"], "too-long", "505 characters in 1,010 bytes", secret="é".encode())
case([b"a" * 999 + b"\n", AGAIN, b"a" * 999 + b"\n"], None, "999 bytes", want=b"999 characters, ", secret=b"a" * 9)
long_paste = [S + b"a" * 2500, b"a" * 2500 + E, b"\n"]
if MAC:
    case(long_paste + [0.5, b"\x03"], "interrupted", "a 5,000-byte paste on a Mac: the line stops, Ctrl-C ends it", secret=b"aaaa")
else:
    case(long_paste, "too-long", "a 5,000-byte bracketed paste, then Return, does not hang", secret=b"aaaa")
    case([S + b"a" * 5000 + E, 0.3, b"\x04"], "too-long", "  and one ended by Ctrl-D", secret=b"aaaa")
    case([S + b"x\n" + b"a" * 4094 + b"\n", 0.6, b"L3" + E, b"\n"], "too-long", "the longest whole line, its paste read to the end", secret=b"aaaa")

# The value.
for value, code in ((b"", "empty-value"), (b"secrets paste app K --dry-run", "whitespace"), (b"abc\tdefghij", "whitespace"),
                    (b"abcdefghij ", "whitespace"), ("abc\u00a0defghij".encode(), "whitespace"), (b'ab"cdefghij', "quote"),
                    (b"abcdefghij'", "quote"), (b"ab\\cdefghij", "quote"), (b"abc\x01defghij", "control"), (b"abc\x1fdefghij", "control"),
                    ("abc\u200bdefghij".encode(), "control"), (b"abc\xffdefghij", "control"),
                    ("\u201cabcdefghij\u201d".encode(), "not-ascii"), ("abcdef\ufe0fghij".encode(), "not-ascii"),
                    ("abcdefghij\u00e9".encode(), "not-ascii"), (b"abc$defghij", "not-plain"), (b"abc!defghij", "not-plain"),
                    (b"h://a/b?c=1&d=2", "not-plain"), (b"#abcdefghij", "not-plain"), (b"~abcdefghij", "not-plain"),
                    (b"K=" + NEW, "key-in-value")):
    case([S + value + E + b"\n"], code, "a value of %r" % value, secret=(value or NEW)[-4:])
case([b"K=" + NEW + b"\n"], "key-in-value", "KEY=value typed: refused at the first entry")
case([S + b"KK=/:@%+,_.-=" + E + b"\n"], None, "each sign of the bare set, and another name before =", want=b"13 characters, \xe2\x80\xa6_.-=", secret=b"KK=")
case([S + NEW + E + b"\n"], None, "a terminal with no ellipsis", want=b"18 characters, ?wxyz (now ", PYTHONIOENCODING="latin-1")
case([S + b"abcdefgh" + E + b"\n"], None, "a short value, its length alone", want=b"app.env: 8 characters (now 1 character)\r\n", secret=b"efgh")

# The file rule (docs/secrets-paste-split-2026-12-21.md), judged before the prompt: each value in these files holds qz7,
# which no output may show, a refusal gives a line's number, and the bytes stay as they are.
files = []


def on_vault(what, typed, code, want, was, now=None, args=("app", "K"), name="app.env", beside=(), cleared=False, **kw):
    """Queue one run on a vault of its own holding `was`, and beside's files; now: its bytes after the run, `was` where None
    is given; cleared: the clipboard is, after it."""
    vault = os.path.join(ROOT, "w%d" % len(files))
    os.makedirs(vault)
    held = dict(beside, **{name: was})
    for n, text in held.items():
        with open(os.path.join(vault, n), "wb") as fh:
            fh.truncate(text) if isinstance(text, int) else fh.write(text)
    after = {n: b"\0" * text if isinstance(text, int) else text for n, text in held.items()}
    files.append((what, vault, dict(after, **({} if now is None else {name: now})), vault + "-cleared", cleared))
    case(typed, code, what, want=want, prompted=bool(typed), args=args, SECRETS_DIR=vault, CLEARED=vault + "-cleared", **kw)
    return os.path.join(vault, name)


def holding(what, was, code, want, args=("app", "K"), **kw):
    """Queue one dry run on `was`: bytes, or a number for a file of that size Drive has not fetched."""
    on_vault(what, [] if code else [S + NEW + E + b"\n"], code, want, was, args=(*args, "--dry-run"), secret=b"qz7", **kw)


EMPTY, OLD = b"wxyz (no value yet)", b"wxyz (now 14 characters, \xe2\x80\xa6wxy0)"
for what, was, want in (
        ("a plain line", b"A=qz7\nK=qz7-abcdefwxy0\nB=qz7\n", OLD),
        ("  after export", b"export K=qz7-abcdefwxy0\n", OLD),
        ("  ending in CRLF", b"A=qz7\r\nK=qz7-abcdefwxy0\r\n", OLD),
        ("  the file's last, with no line end", b"A=qz7\nK=qz7-abcdefwxy0", OLD),
        ("  each sign of the bare set in its value", b"K=qz7_./:@%+,=-a\n", b"wxyz (now 14 characters, \xe2\x80\xa6,=-a)"),
        ("an empty line for KEY", b"K=\n", EMPTY),
        ("  the file's last, with no line end", b"A=qz7\nexport K=", EMPTY),
        ("KEY in comments, and inside other names", b"# K=qz7\n \t#K qz7\nKK=qz7\nK_1=qz7\n1K=qz7\nK=\n", EMPTY),
        ("other lines no reader agrees on", b"A='qz7\nB=qz7\\\nC=$(qz7\nqz7\nK=\n", EMPTY),
        # The rule's one named limit: a line inside another key's value that itself reads KEY=<run> is taken for KEY's.
        ("KEY's line inside another key's value", b"A=\"qz7\nK=qz7-abcdefwxy0\nqz7\"\n", OLD)):
    holding("the file: " + what, was, None, want)
for what, was in (("an empty file", b""), ("no line for KEY", b"A=qz7\nKK=qz7\n"), ("KEY in a comment alone", b"A=qz7\n# K=qz7\n")):
    holding("the file: " + what, was, "no-key", b"app.env has no line for K: name it in the repo's .env.example, ")
holding("  in a host's file, named", b"A=qz7\n", "no-key", b"app.h.env has no line for K: ", args=("app.h", "K"), name="app.h.env")
for what, was, line in (
        ("a key held twice", b"K=qz7\nA=qz7\nK=qz7\n", 3),
        ("  the same line, one after export", b"K=qz7\nexport K=qz7\n", 2),
        ("a value in quotes", b"A=qz7\nK=\"qz7\"\n", 2),
        ("  in quotes, empty", b"K=''\n", 1),
        ("an old value that spans lines", b"A=qz7\nK=\"qz7\nLINE==\nqz7\"\n", 2),
        ("a quote never closed", b"K='qz7\nA=qz7\n", 1),
        ("other text after the closing quote", b"K=\"qz7\"; export B=qz7\n", 1),
        ("a comment on the line", b"K=qz7 # rotate qz7\n", 1),
        ("  after no value", b"K= # qz7\n", 1),
        ("a blank at the value's end", b"K=qz7 \n", 1),
        ("  before the value", b"K= qz7\n", 1),
        ("  before KEY", b" K=qz7\n", 1),
        ("  two after export", b"export  K=qz7\n", 1),
        ("KEY on a line that sets another name", b"K=qz7\nA=qz7\nB=$K\n", 3),
        ("  above its own", b"A=qz7${K}\nK=qz7\n", 1),
        ("  and no line of its own", b"A=qz7\nB=qz7-K\n", 2),
        ("KEY in a comment that follows a value", b"K=qz7\nA=qz7 # K\n", 2),
        ("a byte-order mark before KEY", b"\xef\xbb\xbfK=qz7\n", 1),
        ("a second KEY after a bare carriage return, counted as an editor does", b"K=qz7\nA=qz7\n# qz7\rK=qz7\n", 3),
        ("  after U+2028", b"K=qz7\n#\xe2\x80\xa8K=qz7\n", 2),
        ("KEY's line ended by a bare carriage return", b"A=qz7\nK=qz7\r", 2)):
    holding("the file: " + what, was, "by-hand", b"line %d of app.env holds K " % line)
holding("the file: a value outside the bare set", b"A=qz7\nK=h://qz7?a=b\n", "by-hand",
        b"line 2 of app.env holds K and is not a plain `K=value`, the value of letters, digits and _./:@%+,=- with ")
holding("  two plain lines", b"K=qz7\nA=qz7\nK=qz7\n", "by-hand", b"line 3 of app.env holds K too, beside K's own plain line")
holding("a value pasted before the verb starts, the file refused: none of it left for the shell", b"K='qz7'\n", "by-hand", None, ahead=NEW + b"\n")
holding("  no line for KEY", b"A=qz7\n", "no-key", None, ahead=S + NEW + E + b"\n")
holding("a file that is not UTF-8", b"K=qz7\xff\n", "unreadable", b"app.env is not UTF-8 text")
holding("a file Drive has not fetched", 64, "not-downloaded", b"app.env is not downloaded: in Finder")
holding("--host, a file that is not there", b"K=qz7\n", "no-key", b"app.h.env is not there: ", args=("app", "K", "--host"))
holding("  another host's file named", b"K=qz7\n", "no-key", b"app.other.h.env is not there: ", args=("app.other", "K", "--host"), name="app.other.env")

# The write: the whole vault's bytes are judged after it, and what reads the file reads KEY as pasted, the rest as before.
SET, YES = S + NEW + E + b"\n", [S + NEW + E + b"\n", YN, b"y\n"]
WAS, DONE = (b"# the app\nexport K=%s\nL=keep\n" % v for v in (b"old-00000000qz", NEW))
MID = os.path.join(BIN, "secrets-mid")   # the verb with its write to the file (never its writes to the terminal) made to fail
with open(MID, "w") as fh:
    fh.write("""#!%s
import errno, os, runpy, signal, sys
real, how = os.write, os.environ["MID"]
def w(fd, data):
    if os.isatty(fd):
        return real(fd, data)
    if how == "full":
        real(fd, data[:5])
        raise OSError(errno.ENOSPC, "No space left on device")
    if how == "garbled":
        return real(fd, b"x" * len(data))
    if signal.SIGTSTP not in signal.pthread_sigmask(signal.SIG_BLOCK, ()):   # sent here it would prove nothing: no shell to stop it for
        raise OSError(errno.EIO, "Ctrl-Z is not held")
    for s in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM, signal.SIGQUIT):
        os.kill(os.getpid(), s)
    return real(fd, data[:7])
if how == "swapped":   # another Mac's newer file, put in place between the compare and the open
    opened = os.open
    class Swap:   # an object: Python 3.9's pathlib would bind a function as a method, and reads through this too
        def __call__(self, path, flags, *args, **kw):
            if flags & os.O_WRONLY and str(path).endswith("app.env"):
                with open(str(path) + ".new", "wb") as fh:
                    fh.write(%r)
                os.replace(str(path) + ".new", path)
            return opened(path, flags, *args, **kw)
    os.open, w = Swap(), real
os.write = w
sys.argv = [%r] + sys.argv[1:]
runpy.run_path(%r, run_name="__main__")
""" % (sys.executable, WAS + b"M=1\n", SC, SC))
os.chmod(MID, 0o755)
read = []


def wrote(what, was, now, typed=YES, want=b"K in app.env is set and read back: 18 characters, \xe2\x80\xa6wxyz", cleared=True, **kw):
    read.append((what, was, on_vault("the write: " + what, typed, None, want, was, now, cleared=cleared, **kw)))


def unwritten(what, code, typed, was=WAS, now=None, want=None, **kw):
    return on_vault("the write: " + what, typed, code, want, was, now, **kw)


wrote("a rotation, confirmed: its one line's value alone, export and the rest kept", WAS, DONE)
wrote("the y/N shows both values' last four", WAS, DONE, [SET, "set K in app.env (now 14 characters, \u2026" "00qz) to 18 characters, \u2026" "wxyz? [y/N] ", b"YES\n"])
wrote("an empty line filled", b"A=1\nK=\nB=2\n", b"A=1\nK=" + NEW + b"\nB=2\n", [SET, "set K in app.env (no value yet) to 18 characters", b"y\n"])
wrote("the file's last line, no newline after it", b"A=1\nK=old", b"A=1\nK=" + NEW)
wrote("  empty", b"K=", b"K=" + NEW)
wrote("a value shorter than the old one: nothing of it left at the end", b"A=1\nK=old-" + b"0" * 60 + b"\n", b"A=1\nK=" + NEW + b"\n")
wrote("typed twice, then confirmed", WAS, DONE, [NEW + b"\n", AGAIN, NEW + b"\n", YN, b"y\n"])
wrote("  copied with a CRLF, its own blank line no answer", WAS, DONE, [NEW + b"\r\n", "an empty line; the", NEW + b"\r\n", YN, b"y\n"])
RETURNS = [NEW + b"\n", AGAIN, b"\n", "an empty line; the", NEW + b"\n", YN, b"\n", "an empty line; y or n: "]
wrote("  Return pressed after each entry: asked once more", WAS, DONE, [*RETURNS, b"y\n"])
wrote("a CRLF file stays CRLF", b"A=1\r\nK=old\r\nB=2\r\n", b"A=1\r\nK=" + NEW + b"\r\nB=2\r\n")
wrote("a form feed and U+2028 in another value stay", WAS + b"A=a\x0cb\xe2\x80\xa8c\n", DONE + b"A=a\x0cb\xe2\x80\xa8c\n")
wrote("--host, this host's file, the shared one kept", b"K=old\n", b"K=" + NEW + b"\n", args=("app", "K", "--host"), name="app.h.env",
      beside={"app.env": WAS}, want=b"K in app.h.env is set")
wrote("each stop during the write: held, as Ctrl-Z is, the file whole", WAS, DONE, want=b"which stands", tool=MID, MID="stops")
wrote("over ssh the clipboard is left alone", WAS, DONE, want=b"not cleared (run over ssh)", cleared=False, SSH_TTY="/dev/x")
wrote("  where a shell set only the connection", WAS, DONE, want=b"not cleared (run over ssh)", cleared=False, SSH_CONNECTION="x")
wrote("in a tmux pane older than the ssh it is reached by", WAS, DONE, want=b"not cleared (run over ssh)", cleared=False, TMUX="x", TMUX_SAYS="SSH_CONNECTION=x")
wrote("  one opened over an ssh that is gone: tmux knows the client of now", WAS, DONE, want=b"this machine's clipboard cleared", TMUX="x", TMUX_SAYS="-SSH_CONNECTION", SSH_CONNECTION="x")
wrote("  where tmux gives no answer, the pane's own names count", WAS, DONE, want=b"not cleared (run over ssh)", cleared=False, TMUX="x", SSH_CONNECTION="x")
wrote("  a tmux that names no ssh", WAS, DONE, want=b"this machine's clipboard cleared: if you copied", TMUX="x", TMUX_SAYS="-SSH_CONNECTION")
wrote("a clear that fails is said, the write stands", WAS, DONE, want=b"clipboard NOT cleared", PBCOPY_RC="1")
CLEARING = os.path.join(ROOT, "w%d-cleared" % len(files))


def clearing():
    end = time.time() + 10
    while not os.path.exists(CLEARING) and time.time() < end:
        time.sleep(0.02)


wrote("the value pasted again while the clipboard is cleared: it never shows", WAS, DONE,
      [*YES, clearing, SET, lambda: Path(CLEARING + "-go").touch()], HOLD=CLEARING + "-go", want=b"; clipboard cleared (written)")
unwritten("--dry-run: nothing written", None, [SET], want=b"nothing written", args=("app", "K", "--dry-run"))
unwritten("an answer of n", "not-confirmed", [SET, YN, b"n\n"])
unwritten("Return alone at the y/N", "not-confirmed", [SET, YN, b"\n"])
unwritten("  twice, after a value with no marker", "not-confirmed", [*RETURNS, b"\n"])
unwritten("an answer that is neither", "multiline", [SET, YN, b"rm -rf x\n"], secret=b"rm -rf")
unwritten("a paste at the y/N, read to its end", "multiline", [SET, YN, S + b"y\necho x\n", 0.2, b"echo z" + E + b"\n"], secret=b"echo")
unwritten("a one-line paste of y at the y/N", "multiline", [SET, YN, S + b"y" + E + b"\n"])
unwritten("Ctrl-D at the y/N", "interrupted", [SET, YN, b"\x04"])
unwritten("Ctrl-C at the y/N", "interrupted", [SET, YN, b"\x03"])
unwritten("an unmarked paste whose first two lines are equal, then more: the rest is no answer", "multiline", [NEW + b"\n" + NEW + b"\nline-3\n"], secret=b"line-3")
unwritten("  whose third line is a y: no answer", "multiline", [NEW + b"\n" + NEW + b"\ny\n"])
unwritten("  a y with no line end", "multiline", [NEW + b"\n" + NEW + b"\ny"])
unwritten("  a line cut before its last y", "multiline", [NEW + b"\n" + NEW + b"\nline-3 displa"], secret=b"displa")
unwritten("  and after a marked value", "multiline", [SET + b"line-3 displa"], secret=b"displa")
unwritten("a second paste cut across the question: read to its end", "multiline", [SET + S + b"line-3", 0.4, b"\n", 0.4, b"y\necho x\n" + E], secret=b"line-3")
unwritten("  after a value with no marker", "multiline", [NEW + b"\n" + NEW + b"\n" + S + b"line-3", 0.4, b"\ny\necho x\n" + E], secret=b"line-3")
for cut in range(1, len(S)):
    unwritten("  its start marker cut after %d" % cut, "multiline", [SET + S[:cut], 0.4, S[cut:] + b"line-3\ny\necho x\n" + E + b"\n"], secret=b"line-3")
unwritten("  one that never ends, stopped", "interrupted", [SET + S + b"line-3", 0.4, signal.SIGINT], secret=b"line-3")
if not MAC:   # the line mode dropped its end marker: a Mac's limit is not told apart, and Ctrl-C ends the wait there
    unwritten("  one of a single long line, its end marker lost: no wait for it", "multiline", [SET + S + b"a" * 5000 + E + b"\n"], secret=b"aaaa")
LATE = [S + b"line-3", "still arriving", b"\ny\necho x\n" + E + b"\n"]   # a second paste cut by the end of the run: waited for, and read whole
wrote("a paste begun behind the y: none of it left", WAS, DONE, [SET, YN, b"y\n" + LATE[0], *LATE[1:]], secret=b"line-3", want=b"still arriving")
unwritten("  behind an n", "not-confirmed", [SET, YN, b"n\n" + LATE[0], *LATE[1:]], secret=b"line-3", want=b"still arriving")
unwritten("  behind a refused value", "whitespace", [S + b"a b" + E + b"\n" + LATE[0], *LATE[1:]], secret=b"line-3", want=b"still arriving")
unwritten("  behind two entries that differ", "no-match", [NEW + b"\n", AGAIN, b"other\n" + LATE[0], *LATE[1:]], secret=b"line-3", want=b"still arriving")
unwritten("text behind the value, --dry-run: refused as the write would", "multiline", [NEW + b"\n" + NEW + b"\nline-3\n"], args=("app", "K", "--dry-run"), secret=b"line-3")
wrote("a marked value copied with a CRLF, its own blank line no answer", WAS, DONE, [SET + b"\n", YN, b"y\n"])
unwritten("a y queued behind a marked value: no answer", "multiline", [SET + b"y\n"])
unwritten("an unmarked paste with a blank line between, the rest late", "multiline", [NEW + b"\n\n" + NEW + b"\n", YN, b"line-3\n"], secret=b"line-3")
unwritten("no line for KEY", "no-key", [], was=b"A=1\n")
unwritten("KEY's line in quotes", "by-hand", [], was=b"K='1'\n")
late = []   # the file, once it is made: another writer's bytes land in it at the y/N
late.append(unwritten("the file changed while asking: the other write kept", "changed",
                      [SET, YN, lambda: Path(late[0]).write_bytes(WAS + b"M=1\n"), b"y\n"], now=WAS + b"M=1\n"))
unwritten("a newer file put in its place after the compare: kept", "changed", YES, now=WAS + b"M=1\n", tool=MID, MID="swapped")
gone = []
gone.append(on_vault("the write: --host, the file gone by the yes: no key's absence", [SET, YN, lambda: os.unlink(gone[0]), b"y\n"], "unreadable", None,
                     WAS, args=("app", "K", "--host"), name="app.h.env", beside={"app.env": WAS}))
del files[-1][2]["app.h.env"]
if os.getuid():   # root opens any file
    locked = []
    locked.append(unwritten("a file that does not open to write", "unwritable", [SET, YN, lambda: os.chmod(locked[0], 0o400), b"y\n"]))
unwritten("a disk that fills during the write", "write-failed", YES, now=b"# the" + WAS[5:], tool=MID, MID="full")
unwritten("a write that does not read back", "write-failed", YES, now=b"x" * len(DONE), tool=MID, MID="garbled")

os.makedirs(os.path.join(ROOT, "gone-file"))
for name, args in (("app.env", ("app", "K")), ("app.h.env", ("app.h", "K")), ("app.h.env", ("app", "K", "--host"))):
    if not os.path.lexists(os.path.join(ROOT, "gone-file", name)):
        os.symlink(os.path.join(ROOT, "nowhere"), os.path.join(ROOT, "gone-file", name))
    case([], "unreadable", "a dangling link: paste %s" % " ".join(args), want=name.encode() + b" is listed and does not open",
         prompted=False, args=(*args, "--dry-run"), SECRETS_DIR=os.path.join(ROOT, "gone-file"))
case([], "no-file", "a value pasted before the verb starts, NAME refused", prompted=False, args=("ap", "K", "--dry-run"), ahead=b"typed-ahead\n")

# The caller and the arguments: judged before any prompt.
for name in ("CLAUDECODE", "CODEX_THREAD_ID", "GEMINI_CLI"):
    case([], "agent-shell", "a caller with %s, a paste queued" % name, prompted=False, ahead=b"typed-ahead\n", **{name: "1"})
case([], "unattended", "an unattended caller, a paste queued", prompted=False, ahead=b"typed-ahead\n", CLAUDE_UNATTENDED="1")
case([], "no-file", "a refused run started with `&` says so and ends", prompted=False, args=("ap", "K", "--dry-run"), BEHIND="1")
case([], "agent-shell", "  and an agent's", prompted=False, BEHIND="1", CLAUDECODE="1")
for args, code in ((("app",), "usage"), (("app", "K", "--mark", "--dry-run"), "usage"),
                   (("ap", "K", "--dry-run"), "no-file"), (("App", "K", "--dry-run"), "no-file"),
                   (("../vault/app", "K", "--dry-run"), "no-file"), (("app", "1K", "--dry-run"), "bad-key"),
                   (("app", "K\n", "--dry-run"), "bad-key"), (("app.h", "H", "--host", "--dry-run"), "host-twice"),
                   (("app.h.env", "H", "--host", "--dry-run"), "host-twice")):
    case([], code, "paste %r" % " ".join(args), prompted=False, args=args)
case([S + NEW + E + b"\n"], None, "NAME as the file's whole name", args=("app.env", "K", "--dry-run"))
case([S + NEW + E + b"\n"], None, "--host, this host's file", want=b"H in app.h.env: 18", args=("app", "H", "--host", "--dry-run"))
case([S + NEW + E + b"\n"], None, "  a NAME that only ends in the host's letters", want=b"H in app.p.env: 18", args=("app", "H", "--host", "--dry-run"), SECRETS_HOST="p")
case([], "no-folder", "no vault folder", prompted=False, SECRETS_DIR=os.path.join(ROOT, "gone"))
p = subprocess.run([SC, "paste", "app", "K", "--dry-run"], input=b"x\n", capture_output=True, env=env(), timeout=30)
check(p.returncode == 2 and b"(no-terminal)" in p.stderr, "no terminal: refused")
master, slave = os.openpty()
os.write(master, b"typed-ahead\n")
p = subprocess.run([SC, "paste", "app", "K", "--dry-run"], stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   env=env(), timeout=30, start_new_session=True)
check(p.returncode == 2 and b"(no-terminal)" in p.stderr and not select.select([slave], [], [], 0.2)[0],
      "stdout no terminal, a paste queued on stdin's: refused, none of it left")
os.close(master)
os.close(slave)
p = subprocess.run([SC], stdin=subprocess.DEVNULL, capture_output=True, env=env(), timeout=30)
check(all(b"(%s)" % w in p.stderr or b"else %s)" % w in p.stderr for w in (b"no-match", b"key-in-value", b"not-plain", b"host-twice", b"no-key", b"by-hand",
                                                                                      b"changed", b"write-failed", b"interrupted"))
      and all(w in b" ".join(p.stderr.split()) for w in (b"not-downloaded", b"unreadable", b"not-confirmed", b"multiline", b"unwritable", b"it does not check that the rest of the file reads")),
      "the usage text names each refusal the owner can settle")

for shut, code in ((">&-", 2), ("2>&-", 130)):   # a closed stream is None to Python
    m, s = os.openpty()
    p = subprocess.Popen(["/bin/sh", "-c", '"$0" paste app K --dry-run ' + shut, SC], stdin=s, stdout=s, stderr=s, env=env(),
                         start_new_session=True)
    end = time.time() + 20
    while p.poll() is None and time.time() < end:   # one typed before the prompt is flushed: type it again
        try:
            os.write(m, b"\x04")
            time.sleep(0.2)
            while select.select([m], [], [], 0)[0] and os.read(m, 4096):   # a Mac holds an exit until this is read
                pass
        except OSError:   # and takes the terminal away as its session leader ends
            break
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        p.kill()
    os.close(m)   # before the wait: it ends that hold too, so a run past its time fails here, never hangs
    check(p.wait() == code, "started with %s: exit %d" % (shut, code))
    os.close(s)

# Judged here, not last: a run still starting would hold a copy of a terminal the cases below close, and hide its end.
for c in cases:
    judge(*c)
for what, vault, held, clear, cleared in files:
    got = {n: open(os.path.join(vault, n), "rb").read() for n in os.listdir(vault)}
    if got != held or os.path.exists(clear) != cleared:
        check(False, "%s: its vault and the clipboard after it (%r)" % (what, got))
sys.dont_write_bytecode = True
load = SourceFileLoader("sc", SC)
sc = module_from_spec(spec_from_loader("sc", load))
load.exec_module(sc)

master, slave = os.openpty()   # a start marker cut in two, its first half landing just before the line mode comes back
quiet = termios.tcgetattr(slave)
quiet[3] &= ~termios.ECHO
termios.tcsetattr(slave, termios.TCSANOW, quiet)
cut_in = []


def put_back(fd, when, mode):
    if mode[3] & termios.ICANON and not cut_in:
        cut_in.append(os.write(master, S[:5]))
        select.select([fd], [], [], 5)
    termios.tcsetattr(fd, when, mode)


sc.termios = SimpleNamespace(**dict(vars(termios), tcsetattr=put_back))
sc.print = lambda *a, **kw: os.write(master, S[5:] + b"y\necho x\n" + E)   # the rest, once the wait for it is said
got = sc.queued(slave)
sc.termios = termios
del sc.print
if MAC:   # by xnu's source an unfinished line stays queued there, out of select's sight, and begins the next line read
    os.write(master, S[5:] + b"y\n")
    got = got == b"" and sc.read_line(slave) == S + b"y\n" and S + b"y\necho x\n" + E
check(got == S + b"y\necho x\n" + E and not select.select([slave], [], [], 0.2)[0],
      "a start marker cut as the line mode comes back: the paste is read whole" + ("" if got and got.endswith(E) else " (%r)" % got))
os.close(master)
os.close(slave)
SHELL = 'set -a; . "$0"; exec "$1" -c "import os; print(sorted(os.environb.items()))"'


def reads(path):
    """What this repo's line reader and a shell that sources the file make of it: names and values."""
    p = subprocess.run(["bash", "-c", SHELL, path, sys.executable], env={"PATH": os.environ["PATH"]}, capture_output=True, timeout=30)
    return sc.read_keys(Path(path)), dict(eval(p.stdout)) if p.returncode == 0 else p.stderr   # its own print, of bytes alone


odd_reads = []
for n, (what, was, path) in enumerate(read):
    old = os.path.join(ROOT, "was%d" % n)
    Path(old).write_bytes(was)
    (keys, shell), (keys_now, shell_now) = reads(old), reads(path)
    if keys_now != dict(keys, K=NEW.decode()) or shell_now != {**shell, b"K": NEW + b"\r" * (b"\r" in was)}:   # a shell keeps a CR
        odd_reads.append((what, keys_now, shell_now))
check(len(read) > 9 and not odd_reads, "after each write read_keys and a sourcing bash read KEY as pasted, the other keys as before"
      + (" (%r)" % odd_reads[:2] if odd_reads else ""))


def bare(stdin, stdout, master, args=("app", "K", "--dry-run"), stderr=None, **extra):
    """The verb with these ends, once its prompt shows on master (or it ended): (process, the output so far)."""
    p = subprocess.Popen([SC, "paste", *args], stdin=stdin, stdout=stdout, stderr=stderr or stdout, env=env(**extra),
                         start_new_session=True)
    out, end = b"", time.time() + 20
    while PROMPT not in out and time.time() < end and (p.poll() is None or select.select([master], [], [], 0.2)[0]):
        if select.select([master], [], [], 0.2)[0]:
            out += os.read(master, 4096)
    return p, out


m1, s1 = os.openpty()
m2, s2 = os.openpty()
p, out = bare(s1, s2, m2)
os.write(m1, S + NEW + E + b"\n")
p.wait(timeout=20)
seqs = b""
while (OFF not in seqs or TAKEN not in out) and select.select([m1, m2], [], [], 5)[0]:
    for fd in select.select([m1, m2], [], [], 0)[0]:
        seqs, out = (seqs + os.read(fd, 4096), out) if fd == m1 else (seqs, out + os.read(fd, 4096))
check(p.returncode == 0 and seqs.startswith(ON) and seqs.endswith(OFF) and TAKEN in out and b"\x1b[" not in out,
      "stdout on a terminal of its own: the mode sequences go to the one that is read")
APART = os.path.join(ROOT, "apart")
os.makedirs(APART)
Path(APART, "app.env").write_bytes(WAS)
p, out = bare(s1, s2, m2, ("app", "K"), s1, SECRETS_DIR=APART)
os.write(m1, SET)
while YN.encode() not in out and select.select([m2], [], [], 5)[0]:
    out += os.read(m2, 4096)
os.write(m1, b"y\n")
while b"(written)" not in out and select.select([m2], [], [], 5)[0]:
    out += os.read(m2, 4096)
check(p.wait(timeout=20) == 0 and b"(written)" in out and Path(APART, "app.env").read_bytes() == DONE, "a write's last line goes to stdout")
ro = os.open(os.ttyname(s1), os.O_RDONLY | os.O_NOCTTY)
p, out = bare(ro, s2, m2)
check(p.wait(timeout=20) == 2 and b"(no-terminal)" in out, "stdin opened read-only: refused, no traceback")
p, out = bare(s1, s1, m1)
for fd in (ro, s1, m1):
    os.close(fd)
check(PROMPT in out and p.wait(timeout=20) == 130, "a terminal closed at the prompt: exit 130")

m4, s4 = os.openpty()
p, out = bare(s4, s4, m4)
os.write(m4, SET + S + b"line-3")
while b"still arriving" not in out and select.select([m4], [], [], 5)[0]:
    out += os.read(m4, 4096)
for fd in (s4, m4):
    os.close(fd)
check(b"still arriving" in out and p.wait(timeout=20) == 130, "  and while a second paste arrives: exit 130")

m3, s3 = os.openpty()
p, out = bare(s3, s2, m2)
for fd in (s2, m2):
    os.close(fd)
os.write(m3, S + NEW + E + b"\n")
check(PROMPT in out and p.wait(timeout=20) == 2, "stdout's terminal closed before the result: exit 2")

try:
    swept.wait(timeout=240)
except subprocess.TimeoutExpired:   # its log is said below, and its forks end with it
    os.killpg(swept.pid, signal.SIGKILL)
    swept.wait()
SAID.seek(0)
check(swept.returncode == 0, "a stop at any line of a run restores the terminal, and its exit says what the file holds; one at any line of a refusal ends in its own words, nothing left queued; a terminal gone: exit 2"
      + ("" if swept.returncode == 0 else " (%r)" % SAID.read()[-900:]))

check(body() == before, "nothing written by any dry run")
sys.exit(1 if fails else 0)

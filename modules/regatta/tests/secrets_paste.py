#!/usr/bin/env python3
"""secrets paste's cases: the owner's read of a value at a hidden prompt, as a dry run.

Run by the core's check.sh: python3 secrets_paste.py <bin/secrets> <scratch dir>. Each case runs the verb under a
pseudo-terminal of its own, types what a terminal sends (a paste between its markers), and judges the exit, the
output and what is left queued; four run at once. Prints `ok …`/`FAIL …` lines; exit 1 on any failure.
"""
import os
import select
import signal
import subprocess
import sys
import termios
import time
from concurrent.futures import ThreadPoolExecutor

SC, ROOT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
VAULT = os.path.join(ROOT, "vault")
MAC = sys.platform == "darwin"
fails = 0
DROP = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ATTENDED", "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED",
        "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CODEX_THREAD_ID", "CODEX_SESSION_ID",
        "CODEX_CI", "AGY_SESSION_ID", "AGY_CLI", "GEMINI_SESSION_ID", "GEMINI_CLI", "GEMINI_CLI_HOME")
S, E, ON, OFF = b"\x1b[200~", b"\x1b[201~", b"\x1b[?2004h", b"\x1b[?2004l"
PROMPT, HINT, AGAIN = b"to stop): ", b"press Return to finish", "value again: "
NEW = b"new-1234567890wxyz"
TAKEN = b"K in app.env: 18 characters, \xe2\x80\xa6wxyz (now 1 character)"
RC = {"interrupted": 130, "no-key": 5, "by-hand": 6}   # every other refusal exits 2
# The terminal's session leader: it runs the verb in the foreground and outlives it, so what the verb left queued
# can still be read. It ignores the signals the cases send, and so starts the verb as a background job starts.
LEADER = """import fcntl, os, signal, subprocess, sys, termios
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
for s in (signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM):
    signal.signal(s, signal.SIG_IGN)
os.write(int(sys.argv[1]), b"%d" % subprocess.run(sys.argv[3:]).returncode)
os.read(int(sys.argv[2]), 1)
"""


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def env(**extra):
    e = {k: v for k, v in os.environ.items() if k not in DROP and not k.startswith("DISPATCH_")}
    return dict(e, **dict({"SECRETS_DIR": VAULT, "SECRETS_HOST": "h"}, **extra))


def seed():
    os.makedirs(VAULT)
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


def run(typed, args=("app", "K", "--dry-run"), ahead=b"", blocking=True, odd=None, **extra):
    """(exit, output, left, restored): the verb under a pty. typed, in order: bytes are typed, a number sleeps, a
    string waits for that text in the output, a signal is sent. left: what the verb left queued; restored:
    bracketed paste on before the prompt and off after it, and the terminal as it was. odd changes its settings first."""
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
    p = subprocess.Popen([sys.executable, "-c", LEADER, str(rc_w), str(hold_r), SC, "paste", *args], stdin=slave,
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


POOL, cases = ThreadPoolExecutor(4), []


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
                and (want is None or want in out))
    good = good and left == b"" and secret not in out and (PROMPT in out) == prompted and (restored or not prompted)
    check(good, "%s: %s" % (what, code or "taken") + ("" if good else " (rc %s, left %r, restored %s, %r)" % (
        rc, left, restored, out[-300:])))


seed()
before = body()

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


def holding(what, was, code, want, args=("app", "K"), name="app.env", **kw):
    """Queue one run on a vault of its own holding `was`: bytes, or a number for a file of that size Drive has not fetched."""
    vault = os.path.join(ROOT, "w%d" % len(files))
    os.makedirs(vault)
    path = os.path.join(vault, name)
    with open(path, "wb") as fh:
        fh.truncate(was) if isinstance(was, int) else fh.write(was)
    files.append((what, path, b"\0" * was if isinstance(was, int) else was))
    case([] if code else [S + NEW + E + b"\n"], code, what, want=want, prompted=not code, secret=b"qz7",
         args=(*args, "--dry-run"), SECRETS_DIR=vault, **kw)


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

os.makedirs(os.path.join(ROOT, "gone-file"))
for name, args in (("app.env", ("app", "K")), ("app.h.env", ("app.h", "K")), ("app.h.env", ("app", "K", "--host"))):
    if not os.path.lexists(os.path.join(ROOT, "gone-file", name)):
        os.symlink(os.path.join(ROOT, "nowhere"), os.path.join(ROOT, "gone-file", name))
    case([], "unreadable", "a dangling link: paste %s" % " ".join(args), want=name.encode() + b" is listed and does not open",
         prompted=False, args=(*args, "--dry-run"), SECRETS_DIR=os.path.join(ROOT, "gone-file"))
case([], "no-file", "a value pasted before the verb starts, NAME refused", prompted=False, args=("ap", "K", "--dry-run"), ahead=b"typed-ahead\n")

# The caller and the arguments: judged before any prompt.
for name in ("CLAUDECODE", "CODEX_THREAD_ID", "GEMINI_CLI"):
    case([], "agent-shell", "a caller with %s" % name, prompted=False, **{name: "1"})
case([], "unattended", "an unattended caller", prompted=False, CLAUDE_UNATTENDED="1")
for args, code in ((("app", "K"), "not-built"), (("app",), "usage"), (("app", "K", "--mark", "--dry-run"), "usage"),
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
p = subprocess.run([SC], stdin=subprocess.DEVNULL, capture_output=True, env=env(), timeout=30)
check(all(b"(%s)" % w in p.stderr or b"else %s)" % w in p.stderr for w in (b"no-match", b"key-in-value", b"not-plain", b"host-twice", b"no-key", b"by-hand"))
      and all(w in b" ".join(p.stderr.split()) for w in (b"not-downloaded", b"unreadable", b"it does not check that the rest of the file reads")),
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


def bare(stdin, stdout, master):
    """The verb with these ends, once its prompt shows on master (or it ended): (process, the output so far)."""
    p = subprocess.Popen([SC, "paste", "app", "K", "--dry-run"], stdin=stdin, stdout=stdout, stderr=stdout, env=env(),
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
ro = os.open(os.ttyname(s1), os.O_RDONLY | os.O_NOCTTY)
p, out = bare(ro, s2, m2)
check(p.wait(timeout=20) == 2 and b"(no-terminal)" in out, "stdin opened read-only: refused, no traceback")
p, out = bare(s1, s1, m1)
for fd in (ro, s1, m1):
    os.close(fd)
check(PROMPT in out and p.wait(timeout=20) == 130, "a terminal closed at the prompt: exit 130")

m3, s3 = os.openpty()
p, out = bare(s3, s2, m2)
for fd in (s2, m2):
    os.close(fd)
os.write(m3, S + NEW + E + b"\n")
check(PROMPT in out and p.wait(timeout=20) == 2, "stdout's terminal closed before the result: exit 2")

# A stop at every line of hidden(), entered() and restore(), one fork each: the driver's trace sends it, and a mark of the driver's
# own ends the read of what the terminal got, so no timing decides.
SWEEP = """import importlib.machinery, importlib.util, os, signal, sys, termios
sys.dont_write_bytecode = True
load = importlib.machinery.SourceFileLoader("sc", sys.argv[1])
sc = importlib.util.module_from_spec(importlib.util.spec_from_loader("sc", load))
load.exec_module(sc)
def one(n):
    master, slave = os.openpty()
    os.dup2(slave, 0)
    os.set_blocking(0, False)
    was = termios.tcgetattr(0)
    signal.signal(signal.SIGINT, sc.on_stop)
    seen = [0]
    flush = termios.tcflush
    def typed(fd, queue):   # the value arrives once the input was flushed, and never waits
        flush(fd, queue)
        if not sc.stopped:
            os.write(master, b"abcdefghijkl\\nabcdefghijkl\\n")
    sc.termios.tcflush = typed
    def trace(frame, event, arg):
        if frame.f_code.co_name not in ("hidden", "entered", "restore"):
            return None
        if event == "line":
            seen[0] += 1
            if seen[0] == n:
                os.kill(os.getpid(), signal.SIGINT)
        return trace
    sys.settrace(trace)
    try:
        sc.hidden("", "K")
    except KeyboardInterrupt:
        pass
    sys.settrace(None)
    same = termios.tcgetattr(0) == was and not os.get_blocking(0)
    os.write(0, b"<END>")
    os.set_blocking(master, True)
    out = b""
    while b"<END>" not in out:   # the alarm bounds it
        out += os.read(master, 4096)
    on, off = out.rfind(sc.PASTE_ON), out.rfind(sc.PASTE_OFF)
    os._exit(3 if seen[0] < n else 0 if same and on <= off else 1)
def early(n):   # a stop at any line of a refusal before the prompt: a refusal or a stop, never a traceback
    seen = [1]   # cmd_paste's own first line is before its try
    def trace(frame, event, arg):
        if frame.f_code.co_name not in ("cmd_paste", "judged", "say"):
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
    os._exit(3 if seen[0] <= n else 0 if rc in (2, 130) else 1)
def sweep(one, first):
    bad, n = [], first - 1
    while n < 200:
        n += 1
        pid = os.fork()
        if not pid:
            signal.alarm(10)
            one(n)
        status = os.waitpid(pid, 0)[1]
        if status == 3 << 8:
            break
        if status:
            bad.append((n, status))
    return bad, n
(bad, n), (bad2, n2) = sweep(one, 1), sweep(early, 2)
def gone(fd):
    raise termios.error(5, "gone")
sc.owner_terminal, sc.termios.tcgetattr = lambda: None, gone
rc = sc.cmd_paste(["app", "K", "--dry-run"])
print("lines", n - 1, "bad", bad, "early lines", n2 - 1, "bad", bad2, "gone", rc)
sys.exit(0 if 15 < n < 200 and 10 < n2 < 200 and not bad and not bad2 and rc == 2 else 1)
"""
p = subprocess.run([sys.executable, "-c", SWEEP, SC], stdin=subprocess.DEVNULL, capture_output=True, env=env(),
                   timeout=60)   # its last step sets fd 0 blocking: never the caller's
check(p.returncode == 0, "a stop at any line of the read restores the terminal, one at any line of a refusal ends in its own words; a terminal gone: exit 2"
      + ("" if p.returncode == 0 else " (%r %r)" % (p.stdout[-300:], p.stderr[-600:])))

check(body() == before, "nothing written by any case")
for what, path, was in files:
    if os.listdir(os.path.dirname(path)) != [os.path.basename(path)] or open(path, "rb").read() != was:
        check(False, what + ": its vault as it was")
sys.exit(1 if fails else 0)

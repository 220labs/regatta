"""The mark that lets one `gh-owner` command run with the owner's own GitHub login
(docs/vendor-github-parity-redo-2026-12-21.md S5, R12).

checkpoint answers `ask` for a text that is one plain `gh-owner` command and leaves a mark here; wharf's gate/gh-owner
runs nothing without one. A mark is one 0600 file of the login's state folder. It holds for the session's process (the
nearest one a launcher stamped, the core's run_context), for the words checkpoint read, and for one Bash call: its name
is a random word that checkpoint writes into the command the owner is asked about (`gh-owner --mark <word> …`), so
another call, or a program that hides the same words, has none to give. Claude Code writes that command into the
session's transcript, where another program can read it, so the mark holds only for a command whose first process has
the word among its arguments, as the shell of the call asked about does, and started no earlier than the hook that
asked. It is used once, and any other Bash call of the session but a plain `gh-owner` one
takes it away.

Outside it (R5): a process of the login that writes a mark or a session's record itself, or a command that starts after
the hook did, before the mark is used or taken away, reads the word in the transcript, and then replaces itself (exec) by
a shell that holds it: neither its arguments nor its start tell that one from the call asked about.
"""
import calendar
import hashlib
import json
import os
import re
import secrets
import subprocess
import time

FLAG = "--mark"


def folder() -> str:
    import run_context
    return os.path.join(run_context.login_home(), ".local", "state", "regatta", "gh-owner")


def session() -> "tuple | None":
    """(pid, start) of the attended session this process is in; None in a run nobody watches or with no record."""
    import run_context
    return None if run_context.read()["unattended"] else run_context.session()


def _path(pid: int, name: str) -> str:
    return os.path.join(folder(), "%d-%s.json" % (pid, hashlib.sha256(name.encode()).hexdigest()))


def _began(start: str) -> int:
    """run_context's start of a process as a number: Linux's clock ticks, or macOS's whole seconds."""
    return int(start) if start.isdigit() else calendar.timegm(time.strptime(start, "%a %b %d %H:%M:%S %Y"))


def _args(pid: int) -> bytes:
    """The arguments PID runs with. Bytes: another program's may be no text."""
    if os.path.isdir("/proc/self"):
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            return f.read()
    return subprocess.run(["/bin/ps", "-ww", "-o", "args=", "-p", str(pid)], capture_output=True, timeout=10,
                          stdin=subprocess.DEVNULL).stdout


def _asked_about(name: str, above: list) -> bool:
    """Whether the command this process belongs to is the one NAME was written into. Its first process is the last one
    on the way up that is not among ABOVE, the hook's own: the shell of that call, which Claude Code (2.1.358) keeps
    above a lone command too. It holds NAME, and started no earlier than the hook. A shell that replaced itself by
    gh-owner is none: its arguments hold what the text worked out, not the text."""
    import run_context
    first = None
    for p in run_context.chain()[0]:
        if list(p) in above:
            return bool(first) and first[0] != os.getpid() and _began(first[1]) >= _began(above[0][1]) and name.encode() in _args(first[0])
        first = p
    return False


def leave(words: list) -> "str | None":
    """Mark WORDS for one call of the attended session: the mark's name, None where there is no such session."""
    import run_context
    here, above = session(), run_context.chain()[0]
    if not here or not above:
        return None
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    name = secrets.token_hex(8)
    fd = os.open(_path(here[0], name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"start": here[1], "words": words, "above": above}, f)
    return name


def take(name: str, words: list) -> bool:
    """Use up the mark NAME: True where it stood for this attended session, exactly WORDS and the command it was
    written into."""
    here = session()
    if not here or not re.fullmatch(r"[0-9a-f]{16}", name):
        return False
    try:
        with open(_path(here[0], name), encoding="utf-8") as f:
            held = json.load(f)
        os.unlink(_path(here[0], name))   # of two calls that read it, one removes it and the other fails here
        return held["start"] == here[1] and held["words"] == words and _asked_about(name, held["above"])
    except (OSError, ValueError, LookupError, TypeError, AttributeError, subprocess.SubprocessError):
        return False


def _gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except (OSError, OverflowError):
        return False
    return False


def clear() -> None:
    """Take away the marks of this session and of any it runs in, and those of processes that have ended; every mark
    where the processes above could not be read, since one of them may be the session's. One look answers both: a second
    could succeed where the first failed."""
    import run_context
    try:
        names = [n for n in os.listdir(folder()) if re.fullmatch(r"[1-9][0-9]*-[0-9a-f]{64}\.json", n)]
    except OSError:
        return
    above, whole = run_context.chain() if names else ([], True)   # nearly every call: no mark stands, and no look
    for name in names:
        pid = int(name.partition("-")[0])
        if not whole or pid in [p for p, _ in above] or _gone(pid):
            try:
                os.unlink(os.path.join(folder(), name))
            except FileNotFoundError:   # another copy of the hook had it
                pass

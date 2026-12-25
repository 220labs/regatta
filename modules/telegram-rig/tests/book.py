#!/usr/bin/env python3
"""telegram-rig and the comms book: which list each verb runs on, and that a refused verb makes no request.

The tool runs as a process on scratch configs, the stub Bot API of telegram.py and the fake user API; the requests
are counted on both. The books, accounts and registries are synthetic. Runs on macOS and Linux.
  book.py          every group, each in a process of its own with its own stub, at the same time
  book.py GROUP    one of them
"""
import fcntl
import json
import os
import pty
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import telegram as rig
from telegram import check

BOTH = {"send --self": ("send", "--self", "hi"), "ideas": ("ideas",), "ideas --report": ("ideas", "--report")}
ACCOUNT = {"chats": ("chats",), "read": ("read", "--chat", "self"), "send --to": ("send", "--to", "self", "hi"),
           "send --to, dry": ("send", "--to", "self", "hi", "--dry-run")}
BOOK = {"v": 1, "source": "book"}
LEGACY = {"v": 1, "source": "legacy"}
ACCT = {"id": "telegram", "rig": "telegram", "scopes": ["public"]}


class Host:
    """A host of its own: config, state, bot, app, session and inbox; `run` counts what each run requested."""

    def __init__(self, box: Path, base: str, tool: Path = rig.TOOL) -> None:
        self.T, self.tool = box, tool
        (box / "home").mkdir(parents=True)
        self.env = rig.clean_env(box, base)
        for k in ("CLAUDE_REPOS_JSON", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
                  "CLAUDE_CONFIG_DIR"):
            self.env.pop(k, None)
        self.fake = box / "fake.json"
        self.env["TELEGRAM_RIG_USER_FAKE"] = str(self.fake)
        rig.write_bot(box, {"token": rig.TK, "bot_id": rig.BOT_ID, "bot_username": "rig_bot", "owner": rig.OWNER})
        (box / "inbox").mkdir()
        rig.write_config(box, {"ideas": {"inbox": str(box / "inbox"), "host": "alpha"}})
        secrets = {box / "config/telegram-rig/api.json": json.dumps({"api_id": rig.API_ID, "api_hash": rig.API_HASH}),
                   box / "state/telegram-rig/user.session": "a fake session\n"}
        for p, body in secrets.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
            os.chmod(p, 0o600)
        self.comms = box / "config/comms"
        self.comms.mkdir(mode=0o700)
        self.memory = self.comms / "on-book.json"

    def book(self, record: object = None, accounts: tuple = (ACCT,), **top: object) -> None:
        doc = {"v": 1, "accounts": list(accounts), "contacts": [], **top}
        if record is not None:
            doc["switched"] = {"telegram": record}
        (self.comms / "book.json").write_text(json.dumps(doc))

    def remember(self, text: str) -> None:
        self.memory.write_text(text)
        os.chmod(self.memory, 0o600)

    def run(self, *args: str, cwd: object = None, **extra: str) -> tuple:
        """(exit, both streams, requests to the Bot API and the user API)."""
        with rig.STUB.lock:
            rig.STUB.reset()
        self.fake.write_text(json.dumps(rig.fake_doc()))
        r = subprocess.run([sys.executable, str(self.tool), *args], capture_output=True, text=True, cwd=cwd or str(self.T),
                           env={**self.env, **extra}, stdin=subprocess.DEVNULL, timeout=60)
        return r.returncode, r.stdout + r.stderr, len(rig.STUB.calls) + len(
            json.loads(self.fake.read_text()).get("calls", []))

    def exits(self, verbs: dict, **kw: object) -> dict:
        """{verb: (exit, whether it made a request)}."""
        return {v: (got[0], got[2] > 0) for v, got in ((v, self.run(*a, **kw)) for v, a in verbs.items())}

    def book_line(self, *flags: str, **kw: object) -> tuple:
        """`check`'s exit and its words on the book."""
        rc, out, _ = self.run("check", *flags, **kw)
        return rc, [ln for ln in out.splitlines() if "comms book" in ln]


RUNS = {v: (0, v != "ideas --report") for v in {**BOTH, **ACCOUNT}}
REFUSED = {v: (2, False) for v in RUNS}
EVERY = {**BOTH, **ACCOUNT}


def old_cases(h: Host) -> None:
    def words() -> tuple:
        rc, out, _ = h.run("check")
        return rc, re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d|\d+ min ago", "<time>", out)
    h.run("ideas")  # the intake's last run is then known in every check compared below
    before = words()
    check("B1 no book: every verb as before", h.exits(EVERY), RUNS)
    check("B1 no line on the book", h.book_line()[1], [])
    h.book()
    check("B1 an account with no switch record: every verb as before", h.exits(EVERY), RUNS)
    check("B1 the same check, word for word but its times", words(), before)
    h.book(None, switched={"imessage": BOOK})
    check("B1 iMessage's record switches nothing here", h.exits(EVERY), RUNS)
    (h.comms / "book.json").write_text("{torn")
    check("B1 a torn book on a host never switched: every verb as before", h.exits(EVERY), RUNS)
    rc, lines = h.book_line()
    check("B1 check owes the torn book, its exit kept", (rc, len(lines), lines[0].startswith("owed  the comms book: the book file")),
          (before[0], 1, True))
    check("B1 the rest of it as before", "\n".join(ln for ln in words()[1].split("\n") if ln != lines[0]), before[1])
    check("B1 nothing remembered", h.memory.exists(), False)


def book_cases(h: Host, sealed: Path, other: Path, reg: Path) -> None:
    h.book(BOOK)
    want = {**{v: RUNS[v] for v in BOTH}, **{v: (2, False) for v in ACCOUNT}}
    check("B2 on the book: the bot's verbs run, the account's refuse with no request", h.exits(EVERY), want)
    check("B2 unattended at / as the job runs: the same", h.exits(EVERY, cwd="/", CLAUDE_UNATTENDED="1"), want)
    rc, out, _ = h.run("chats")
    check("B2 the refusal says why", "holds no Telegram chats" in out, True)
    check("B2 check says so", h.book_line("--as-job"),
          (0, ["ok    on the comms book: it allows this session send --self and ideas; chats, read and send --to refuse"]))
    check("B2 this host remembers", json.loads(h.memory.read_text())["telegram"], ["public"])
    for name, accounts in (("none", ()), ("another rig's", ({**ACCT, "rig": "whatsapp"},)),
                           ("a closed one", ({**ACCT, "id": "No Such Id"},)), ("one of no public scope", ({**ACCT, "scopes": ["hearth"]},)),
                           ("two", (ACCT, {**ACCT, "id": "telegram-b"}))):
        h.book(BOOK, accounts)
        check("B3 accounts, %s: refused with no request" % name,
              (h.exits(EVERY, CLAUDE_REPOS_JSON=str(reg)), h.book_line("--as-job")[0]), (REFUSED, 1))
    h.book(BOOK, (ACCT, {**ACCT, "id": "No Such Id"}))
    check("B3 one valid beside a closed one runs", h.exits(BOTH), {v: RUNS[v] for v in BOTH})
    h.book(BOOK)
    torn = h.T / "torn.json"
    torn.write_text("{torn")
    for name, kw in (("a confidential scope's session", {"cwd": str(sealed), "CLAUDE_REPOS_JSON": str(reg)}),
                     ("a session two scopes hold", {"cwd": str(other), "CLAUDE_REPOS_JSON": str(reg)}),
                     ("a torn registry", {"CLAUDE_REPOS_JSON": str(torn)})):
        check("B4 %s: refused with no request" % name, h.exits(EVERY, **kw), REFUSED)
        rc, lines = h.book_line("--as-job", **kw)
        check("B4 %s: check fails and names no scope" % name,
              (rc, lines[0].startswith("FAIL  on the comms book"), "qz-" in lines[0]), (1, True, False))
    check("B4 an open session with that registry runs", h.exits(BOTH, CLAUDE_REPOS_JSON=str(reg)), {v: RUNS[v] for v in BOTH})
    hands = {"api set": ("api", "set"), "login": ("login",), "bot set": ("bot", "set")}
    for state in ("on the book", "on a lost book"):
        got = {v: h.run(*a) for v, a in hands.items()}
        check("B5 %s: the owner's verbs keep main's refusal" % state,
              {v: (rc, "terminal only" in out, n) for v, (rc, out, n) in got.items()}, {v: (2, True, 0) for v in hands})
        check("B5 %s: setup asks no book" % state, h.run("setup", "--dry-run")[0], 0)
        (h.comms / "book.json").unlink(missing_ok=True)


def saved_cases(T: Path, base: str, sealed: Path, reg: Path) -> None:
    """ideas on Saved Messages: the one verb the book allows that opens the owner's own account."""
    h = Host(T / "saved", base)
    rig.write_config(h.T, {"ideas": {"inbox": str(h.T / "inbox"), "host": "alpha", "chats": ["self"]}})
    h.book(BOOK)
    ideas = {"ideas": ("ideas",)}
    check("B9 Saved Messages on the book: the job reads them", h.exits(ideas, cwd="/", CLAUDE_UNATTENDED="1"), {"ideas": (0, True)})
    check("B9 from a confidential scope: refused, the account never opened",
          h.exits(ideas, cwd=str(sealed), CLAUDE_REPOS_JSON=str(reg)), {"ideas": (2, False)})
    (h.comms / "book.json").unlink()
    check("B9 the book lost: the same", h.exits(ideas), {"ideas": (2, False)})


def caller_cases(h: Host) -> None:
    """What a launcher hands down: SIGCHLD ignored, or two of the standard streams closed."""
    h.book(BOOK)
    line = shlex.join([sys.executable, str(h.tool), "send", "--self", "hi"])
    for name, script in (("SIGCHLD ignored", "trap '' CHLD; exec " + line), ("stdin and stdout closed", "exec %s <&- >&-" % line),
                         ("stdin and stderr closed", "exec %s <&- 2>&-" % line)):
        rig.STUB.reset()
        r = subprocess.run(["sh", "-c", script], capture_output=True, text=True, env=h.env, cwd=str(h.T), timeout=60)
        check("B10 %s: the book still answers" % name, (r.returncode, [m for m, _ in rig.STUB.calls]), (0, ["sendMessage"]))


def lost_cases(h: Host) -> None:
    """The host has seen the book (book_cases left its memory)."""
    check("B6 the book gone: every verb refuses with no request", h.exits(EVERY), REFUSED)
    rc, lines = h.book_line("--as-job")
    check("B6 check fails on it", (rc, lines[0].startswith("FAIL  the comms book: this list is on the book")), (1, True))
    (h.comms / "book.json").write_text("{torn")
    check("B6 the book torn: the same", h.exits(EVERY), REFUSED)
    h.book({"v": 2, "source": "book"})
    check("B6 a record this comms does not read: the same", h.exits(EVERY), REFUSED)
    h.book(LEGACY)
    check("B6 moved back: every verb as before", h.exits(EVERY), RUNS)
    check("B6 and forgotten", json.loads(h.memory.read_text())["telegram"], [])


SEEN, OTHERS = json.dumps({"v": 1, "telegram": ["public"]}), json.dumps({"v": 1, "imessage": ["public"], "telegram": []})


def tree(box: Path, commslib: "str | None") -> Path:
    """A checkout holding the rig alone, or with the core and a comms of this text."""
    mods = box / "modules"
    shutil.copytree(rig.HERE.parent, mods / "telegram-rig", ignore=shutil.ignore_patterns("__pycache__"))
    if commslib is not None:
        shutil.copytree(rig.HERE.parents[1] / "regatta", mods / "regatta", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        (box / ".claude-plugin").mkdir()
        (box / ".claude-plugin/marketplace.json").write_text("{}")  # what the core knows a checkout by
        (mods / "comms/lib").mkdir(parents=True)
        (mods / "comms/lib/commslib.py").write_text(commslib)
        (mods / "comms/.claude-plugin").mkdir()
        (mods / "comms/.claude-plugin/plugin.json").write_text('{"name": "comms"}')
    return mods / "telegram-rig/bin/telegram-rig"


NO_COMMS = (("no comms", None, 0), ("a comms that does not load", "raise RuntimeError('broken')\n", 1),
            ("a comms older than the switch", "API = 1\n", 1))


def no_comms_cases(box: Path, base: str, kinds: tuple) -> None:
    for name, text, owed in kinds:
        h = Host(box / name.replace(" ", "-"), base, tree(box / name.replace(" ", "-"), text))
        check("B7 %s: every verb as before" % name, h.exits(EVERY), RUNS)
        check("B7 %s: what check owes" % name, (len(h.book_line("--as-job")[1]), h.book_line("--as-job")[0]), (owed, 0))
        h.remember(OTHERS)
        check("B7 %s, a memory of iMessage alone: as before" % name, h.exits(BOTH), {v: RUNS[v] for v in BOTH})
        for memory in (SEEN, "{torn", json.dumps({"v": 2}), json.dumps({"v": 1, "imessage": 5})):
            h.remember(memory)
            check("B7 %s, memory %s: refused with no request" % (name, memory[:24]), h.exits(EVERY), REFUSED)
        h.memory.unlink()
        h.memory.symlink_to(h.T / "gone")
        check("B7 %s, the memory a dangling link: refused" % name, h.exits(BOTH), {v: (2, False) for v in BOTH})
        check("B7 %s: check fails and still runs" % name, h.book_line()[0], 1)
        shutil.rmtree(h.comms)
        h.comms.symlink_to(h.T / "gone")
        check("B7 %s, comms' folder a dangling link: refused" % name, h.exits(BOTH), {v: (2, False) for v in BOTH})
        h.comms.unlink()
        h.comms.mkdir(mode=0o700)
        h.book(BOOK)
        check("B7 %s, a book no one here has read: owed" % name, len(h.book_line()[1]), 1)


HALF = """API, PUBLIC = 1, "public"
class Refused(Exception): pass
class Source: answer, why = "book", None
def rig_source(rig, unit): return Source
def caller_scope(**_):
    %s
"""


def unjudged_cases(box: Path, base: str) -> None:
    """The book answers and the caller cannot be judged: refused, and the book not blamed."""
    for name, body, why, wait in (("stalls", "import time; time.sleep(300)", "could not be judged in 8s", "8"),
                                  ("breaks", "raise OSError('no')", "could not be judged (OSError)", "60")):
        h = Host(box / name, base, tree(box / name, HALF % body))
        h.env["TELEGRAM_RIG_BOOK_WAIT"] = wait  # well past a loaded machine's start
        rc, out, n = h.run("ideas")
        check("B11 judging the caller %s: refused by that cause" % name, (rc, n, why in out, "does not read" in out),
              (2, 0, True, False))


def job_cases(box: Path) -> None:
    """The scheduled job finds comms as its installer did: a plugin's config folder rides along, a session's never."""
    for d in ("known/plugins", "far", ".claude/plugins"):
        (box / d).mkdir(parents=True)
    for d in ("known", ".claude"):
        (box / d / "plugins/installed_plugins.json").write_text("{}")
    (box / "cc").mkdir()
    (box / "cc/plugins").symlink_to(box / "far")
    for name, at, own, want in (("a plugin", "known/plugins/a", "", "known"), ("a plugin, another login's shell", "known/plugins/b", "cc", "known"),
                                ("a plugin behind a linked folder", "far/a", "cc", "cc"),
                                ("the default folder's plugin", ".claude/plugins/a", ".claude", ""), ("a checkout", "src", "cc", "")):
        tool = tree(box / at, None)
        env = {**rig.clean_env(box, ""), "HOME": str(box), "TELEGRAM_RIG_OS": "Linux"}
        if own:
            env["CLAUDE_CONFIG_DIR"] = str(box / own)
        r = subprocess.run(["sh", str(tool.parents[1] / "install.sh"), "--schedule", "--dry-run"], capture_output=True,
                           text=True, env=env, timeout=60)
        check("B12 %s's job names the config folder" % name, (r.returncode, re.findall(r"CLAUDE_CONFIG_DIR=([^\"\n]*)", r.stdout)),
              (0, [str(box / want)] if want else []))


def unfound_case(box: Path, base: str) -> None:
    """comms where this session finds it and the job would not: scheduled as before on the old list, never on the book."""
    h = Host(box / "host", base, tree(box / "alone", None))
    h.env.update(REGATTA_HOME=str(rig.HERE.parents[2]), TELEGRAM_RIG_OS="Darwin")
    planted = box / "planted"
    planted.mkdir()
    (planted / "secrets.py").write_text("raise ImportError('a project of its own')\n")
    tree(box / "older", "API = 1\n")
    old, book = (0, 1, 0, True), (1, 0, 1, False)
    # the old list first: a run on the book leaves this host's memory of it
    for n, (name, record, home, cwd, want) in enumerate((
            ("the old list: scheduled, one line owed", None, None, h.T, old),
            ("the old list, an older comms there: scheduled, one line owed", None, box / "older", h.T, old),
            ("the book: not scheduled", BOOK, None, h.T, book),
            ("the book, from a folder with a secrets.py: not scheduled", BOOK, None, planted, book),
            ("the book, an older comms there: not scheduled", BOOK, box / "older", h.T, book))):
        h.book(record)
        (h.T / "config/home").write_text("%s\n" % (home or ""))
        agents, ctl = box / ("agents-%d" % n), box / ("launchctl-%d" % n)
        ctl.write_text('#!/bin/sh\ncase "$1" in bootstrap) : >"$0.on" ;; print) [ -f "$0.on" ] ;; esac\n')
        ctl.chmod(0o755)
        r = subprocess.run(["sh", str(h.tool.parents[1] / "install.sh"), "--schedule"], capture_output=True, text=True,
                           env={**h.env, "TELEGRAM_RIG_LAUNCHCTL": str(ctl), "TELEGRAM_RIG_LAUNCH_DIR": str(agents)},
                           cwd=str(cwd), stdin=subprocess.DEVNULL, timeout=120)
        said = "the scheduled job would not"
        check("B12 a comms the job would not find, on " + name,
              (r.returncode, r.stdout.count(said), r.stderr.count(said), agents.exists()), want)
        r = subprocess.run(["sh", str(h.tool.parents[1] / "install.sh"), "--check"], capture_output=True, text=True,
                           env={**h.env, "TELEGRAM_RIG_LAUNCHCTL": str(ctl), "TELEGRAM_RIG_LAUNCH_DIR": str(agents)},
                           cwd=str(cwd), stdin=subprocess.DEVNULL, timeout=120)
        check("B12 --check names it too, and fails on the book alone, on " + name,
              (r.returncode, [ln[:4] for ln in r.stdout.splitlines() if said in ln]), (0, ["owed"]) if want is old else (1, ["FAIL"]))


def migrate_cases(T: Path, base: str) -> None:
    """comms' own switch and the way back, as the owner types them, and what each verb does after it."""
    h = Host(T / "migrate", base)
    comms = rig.HERE.parents[1] / "comms/bin/comms"

    def typed(*flags: str) -> str:
        ours, theirs = pty.openpty()
        try:
            r = subprocess.run([sys.executable, str(comms), "migrate", "--rig", "telegram", *flags], capture_output=True,
                               text=True, cwd=str(h.T), stdin=theirs, timeout=60,
                               env={k: v for k, v in h.env.items() if k != "CLAUDE_CODE_SESSION_ATTENDED"})
        finally:
            os.close(ours)
            os.close(theirs)
        return r.stdout + r.stderr

    def own() -> dict:
        return {str(p.relative_to(h.T)): p.read_bytes() for d in ("config/telegram-rig", "state/telegram-rig")
                for p in (h.T / d).iterdir() if p.name in ("bot.json", "config.json", "api.json", "user.session")}
    check("B13 before: every verb runs", h.exits(EVERY), RUNS)
    before = own()
    check("B13 the credentials are there to compare", len(before), 4)
    for flags, want in (((), {**{v: RUNS[v] for v in BOTH}, **{v: (2, False) for v in ACCOUNT}}), (("--rollback",), RUNS), ((), None)):
        plan = re.search(r"^plan  (\w+)$", typed(*flags, "--check"), re.M)
        out = typed(*flags, "--apply", "--plan", plan.group(1) if plan else "none")
        check("B13 applied%s" % (" back" * bool(flags)), out[:16], "ok    telegram: ")
        if want is not None:
            check("B13 what runs after it%s" % (" and back" * bool(flags)), h.exits(EVERY), want)
    check("B13 a refusal names the way back", "comms migrate --rig telegram --rollback --check" in h.run("chats")[1], True)
    (h.comms / "book.json").unlink()
    check("B13 a lost book's names the preview", "comms migrate --rig telegram --check" in h.run("ideas")[1], True)
    check("B13 the credentials stay byte for byte", own(), before)


def stalled(box: Path, base: str, wait: float) -> tuple:
    """A host whose comms never answers, as a book behind a drive that waits for a grant, and the lock its call holds."""
    held = box / "child.lock"
    h = Host(box / "stall", base, tree(box / "stall", "import fcntl, time\nf = open(%r, 'w')\nfcntl.flock(f, fcntl.LOCK_EX)\n"
                                                        "time.sleep(300)\n" % str(held)))
    h.env["TELEGRAM_RIG_BOOK_WAIT"] = "%g" % wait
    return h, held


STARTED = 8.0  # a wait well past a loaded machine's start, for a case that needs the call to be under way


def stopped_case(box: Path, base: str) -> None:
    """The rig stopped while it waits: the process that asks ends by itself."""
    h, held = stalled(box, base, STARTED)
    p = asking(h, held)
    p.terminate()
    check("B8 the rig stopped while it asks", p.wait(timeout=20), -signal.SIGTERM)
    check("B8 the call it left behind ends too", freed(held, 20), True)


def suspended_case(box: Path, base: str) -> None:
    """The rig suspended past its wait, while another call is at comms' switch record: still refused on waking.
    Linux alone tells an asking process that ended meanwhile from one still there: a woken select sees the closed pipe
    there, and on macOS its own timeout first."""
    h, held = stalled(box, base, STARTED)
    with open(h.comms / ".on-book.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        rig.STUB.reset()
        p = asking(h, held)
        p.send_signal(signal.SIGSTOP)
        time.sleep(STARTED + 2.5)  # past the wait, and past the moment the process that asks would end itself
        p.send_signal(signal.SIGCONT)
        check("B8 the rig suspended past its wait: refused with no request", (p.wait(timeout=20), len(rig.STUB.calls)), (2, 0))


def asking(h: Host, held: Path) -> subprocess.Popen:
    """`ideas`, started and waiting for a comms that stalls."""
    held.unlink(missing_ok=True)
    p = subprocess.Popen([sys.executable, str(h.tool), "ideas"], env=h.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 20
    while not (held.exists() and not freed(held, 0)) and time.monotonic() < deadline:
        time.sleep(0.02)
    return p


def freed(held: Path, wait: float) -> bool:
    """Whether the stalled child lets go of its lock (a killed one does, a zombie too) within `wait` seconds."""
    deadline = time.monotonic() + wait
    with open(held, "w") as f:
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)


def stall_cases(box: Path, base: str) -> None:
    """A comms that never answers. The wait is short: no case here needs the call to have started."""
    h, held = stalled(box, base, 1.5)
    began = time.monotonic()
    rc, out, n = h.run("ideas")
    check("B8 a book that never answers, on a host never switched: ideas runs", (rc, n > 0), (0, True))
    check("B8 and in bounded time", time.monotonic() - began < 30, True)
    check("B8 the call it stopped waiting for is ended", freed(held, 20), True)
    rc, lines = h.book_line()
    check("B8 check owes it", lines, ["owed  the comms book: comms gave no answer in 1.5s — the old rules hold here"])
    with open(h.comms / ".on-book.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        check("B8 stalled at the switch record itself: refused", h.exits({"ideas": ("ideas",)}), {"ideas": (2, False)})
    h.remember(SEEN)
    check("B8 on a host that has seen the book: refused", h.exits({"ideas": ("ideas",)}), {"ideas": (2, False)})


SEND = ("send", "--self", "a kestrel over the quay")
ALONE, WATCHED = {"CLAUDE_UNATTENDED": "1"}, {"CLAUDE_CODE_SESSION_ATTENDED": "1"}


def ledger(h: Host) -> "Path | None":
    return next(iter((h.T / "state/comms").glob("*/sends.jsonl")), None)


def rows(h: Host) -> list:
    """(road, exit) of each row of comms' ledger."""
    p = ledger(h)
    return [(r["road"], r["exit"]) for r in map(json.loads, p.read_text().splitlines())] if p else []


def capped(box: Path, base: str, cap: int, tool: Path = rig.TOOL) -> Host:
    h = Host(box, base, tool)
    h.book(BOOK, ({**ACCT, "cap": cap},))
    h.env["TELEGRAM_RIG_TIMEOUT"] = "60"  # a case may hold Telegram's answer back on a loaded machine
    return h


def sending(h: Host, **streams: object) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, str(h.tool), *SEND], env={**h.env, **ALONE}, cwd=str(h.T), stdin=subprocess.DEVNULL,
                            text=True, **{"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, **streams})


def until(what: "callable", wait: float = 30) -> bool:
    deadline = time.monotonic() + wait
    while not what() and time.monotonic() < deadline:
        time.sleep(0.02)
    return bool(what())


def clear_of_midnight() -> None:
    """The cap counts a UTC day: a group that fills it never starts just before the day ends."""
    left = 86400 - time.time() % 86400
    if left < 90:
        time.sleep(left + 1)


def count_cases(T: Path, base: str) -> None:
    clear_of_midnight()
    h = capped(T / "one", base, 4)
    rc, out, n = h.run(*SEND, "--dry-run", **ALONE)
    check("C1 a dry run: no row, no request", (rc, n, ledger(h), "would send to yourself" in out), (0, 0, None, True))
    want = []
    for mode, code in (("ok", 0), ("403", 2), ("429", 2), ("500", 3), ("hang-up", 3), ("other-text", 3)):
        rc, n, told = sent_in(h, mode)
        want.append(("auto", code))
        check("C2 Telegram answers %s: exit %d, one request, one row, a refusal told once" % (mode, code),
              (rc, n, rows(h), told), (code, 1, want, int(code == 2)))
    check("C2 the ledger holds no text, token or owner",
          re.findall(r"kestrel|%s|\b%d\b" % (re.escape(rig.TK), rig.OWNER), ledger(h).read_text()), [])
    before = ledger(h).read_bytes()
    rc, out, n = h.run(*SEND, **ALONE)
    check("C3 the refused two are free again, the unproved three count: the cap of 4 is met, refused with no request or row",
          (rc, n, "today's 4 unattended sends" in out, ledger(h).read_bytes() == before), (2, 0, True, True))
    check("C3 a dry run says so too", h.run(*SEND, "--dry-run", **ALONE)[0], 2)
    check("C3 check --as-job owes it and still passes", owed(h, "--as-job", **ALONE), (0, "owed"))
    check("C3 check fails on it", owed(h, **ALONE), (1, "FAIL"))
    check("C3 a session the owner attends sends, on their word", (h.run(*SEND, **WATCHED)[0], rows(h)[-1]), (0, ("confirm", 0)))
    master, tty = pty.openpty()
    rc = subprocess.run([sys.executable, str(h.tool), *SEND], env={k: v for k, v in h.env.items() if k != "CLAUDE_CODE_SESSION_ATTENDED"},
                        cwd=str(h.T), stdin=tty, capture_output=True, timeout=60).returncode
    os.close(tty)
    os.close(master)
    check("C3 so does the owner at a terminal", (rc, rows(h)[-2:]), (0, [("confirm", 0)] * 2))
    for text in ("{torn", '{"road": "auto", "exit": 0, "ts": "?"}\n'):
        ledger(h).write_text(text)
        got = [h.run(*SEND, **who)[::2] for who in (ALONE, WATCHED)]
        check("C4 a ledger that does not read, %s: refused with no request, left as it is" % text[:5],
              (got, ledger(h).read_text() == text), ([(2, 0)] * 2, True))
    check("C4 ideas runs", h.exits({"ideas": ("ideas",)}, **ALONE), {"ideas": (0, True)})
    h = Host(T / "old", base)
    check("C5 on the old list: sent, and no ledger", (h.run(*SEND, **ALONE)[0], ledger(h)), (0, None))


def owed(h: Host, *flags: str, **kw: str) -> tuple:
    rc, lines = h.book_line(*flags, **kw)
    return rc, lines[0].split()[0] if "ideas runs; send --self refuses" in lines[0] else lines


def sent_in(h: Host, mode: str) -> tuple:
    """(exit, sendMessage requests, refusals told) of one send that the Bot API answers in `mode`."""
    with rig.STUB.lock:
        rig.STUB.reset()
        rig.STUB.send_mode = mode
    p = sending(h, stderr=subprocess.PIPE)
    err = p.communicate(timeout=60)[1]
    return p.returncode, len(rig.STUB.of("sendMessage")), err.count("Telegram")


def race_cases(T: Path, base: str) -> None:
    clear_of_midnight()
    h = capped(T / "race", base, 1)
    rig.STUB.reset()
    with rig.STUB.lock:  # Telegram answers no one until the other has been refused
        two = [sending(h) for _ in range(2)]
        until(lambda: any(p.poll() is not None for p in two))
        check("C6 two sends race for the last place: one is refused while the other is under way, its row at 3",
              (sorted(str(p.poll()) for p in two), rows(h)), (["2", "None"], [("auto", 3)]))
    check("C6 and the other is sent, once", (sorted(p.wait(timeout=60) for p in two), len(rig.STUB.of("sendMessage")), rows(h)),
          ([0, 2], 1, [("auto", 0)]))
    h = capped(T / "cut", base, 1)
    with rig.STUB.lock:
        p = sending(h)
        until(lambda: rows(h))
        p.kill()
        p.wait(timeout=20)
    left, (rc, out, _) = rows(h), h.run(*SEND, **ALONE)  # its request may still reach the stub now, so none is counted here
    check("C7 a send cut short stays at 3, and counts", (left, rc, "today's 1 unattended" in out, rows(h)),
          ([("auto", 3)], 2, True, [("auto", 3)]))


def ledger_faults(T: Path, base: str) -> None:
    sealed, reg = T / "sealed", T / "registry.json"
    subprocess.run(["git", "init", "-q", str(sealed)], check=True)
    (sealed / ".regatta").mkdir(mode=0o700)
    (sealed / ".regatta/comms.json").write_text("{torn")
    reg.write_text(json.dumps({"repos": {}, "scopes": {"qz-sealed": {"confidential": True, "repos": [str(sealed)]}}}))
    h, kw = capped(T / "torn", base, 4), {"CLAUDE_REPOS_JSON": str(reg), **ALONE}
    rc, out, n = h.run(*SEND, **kw)
    check("C8 a confidential scope's book that does not read: no send, no row, no name",
          (rc, n, ledger(h), "scope's book does not read" in out, "qz-" in out), (2, 0, None, True, False))
    check("C8 ideas runs, and check says which", (h.exits({"ideas": ("ideas",)}, **kw), owed(h, "--as-job", **kw)),
          ({"ideas": (0, True)}, (0, "owed")))
    for name, tail, want in (("older than the count", "del reserve_send", (2, 0, [])),
                             ("that cannot settle", "def settle_send(*a, **k): raise OSError(5, 'no')", (0, 1, [("auto", 3)]))):
        box = T / name.replace(" ", "-")
        tool = tree(box, "")
        shutil.copytree(rig.HERE.parents[1] / "comms/lib", box / "modules/comms/lib", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__"))
        with open(box / "modules/comms/lib/commslib.py", "a") as f:
            f.write("\n%s\n" % tail)
        h = capped(box / "host", base, 4, tool)
        rc, out, n = h.run(*SEND, **ALONE)
        check("C9 a comms %s: %s" % (name, "sent, its row left at 3" if n else "refused with no request"), (rc, n, rows(h)), want)
        check("C9 a comms %s: and says so" % name, ("too old to count" in out, "not settled" in out), (rc == 2, rc == 0))
    with open(box / "modules/comms/lib/commslib.py", "a") as f:
        f.write("\ndef settle_send(*a, **k): time.sleep(300)\nimport time\n")
    h.env["TELEGRAM_RIG_BOOK_WAIT"] = "%g" % STARTED
    for mode, stream, said, code in (("ok", "stdout", "sent to yourself: proved", 0),
                                     ("403", "stderr", "telegram-rig: Telegram refused the message", 2)):
        with rig.STUB.lock:
            rig.STUB.reset()
            rig.STUB.send_mode = mode
        p = sending(h, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        line = getattr(p, stream).readline()
        p.stderr.close()  # the warning that follows the wait then has no reader, and must not cost the exit code
        time.sleep(1)  # a line let out only as the rig ends would leave it gone by now
        waiting = p.poll() is None
        try:
            rc = p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
            rc = "never ended (%s)" % p.wait()
        check("C10 a ledger that stalls as it settles, Telegram answers %s: told before the wait, the exit kept" % mode,
              (line.startswith(said), waiting, rc), (True, True, code))
        p.stdout.close()


def no_stderr_case(T: Path, base: str) -> None:
    h = capped(T / "mute", base, 4)
    with rig.STUB.lock:
        rig.STUB.reset()
        rig.STUB.send_mode = "403"
    r, w = os.pipe()
    os.close(r)
    p = subprocess.run(["bash", "-c", 'exec "$@" 2>&-', "bash", sys.executable, str(h.tool), *SEND], env={**h.env, **ALONE},
                       cwd=str(h.T), stdin=subprocess.DEVNULL, stdout=w, timeout=60)
    os.close(w)
    check("C11 no stderr, and no reader of stdout: a refusal keeps its exit and settles its row", (p.returncode, rows(h)), (2, [("auto", 2)]))


def switched_group(T: Path, base: str) -> None:
    sealed, other, hearth = T / "sealed", T / "other", T / "hearth"
    for d in (sealed, other, hearth):
        subprocess.run(["git", "init", "-q", str(d)], check=True)
    reg = T / "registry.json"
    reg.write_text(json.dumps({"repos": {}, "scopes": {
        "qz-sealed": {"confidential": True, "repos": [str(sealed), str(other)]},
        "qz-second": {"confidential": True, "repos": [str(other)]},
        "hearth": {"confidential": False, "repos": [str(hearth)]}}}))
    h = Host(T / "host", base)
    book_cases(h, sealed, other, reg)
    lost_cases(h)
    caller_cases(h)
    saved_cases(T, base, sealed, reg)


GROUPS = {
    "migrate": migrate_cases,
    "count": count_cases,
    "race": race_cases,
    "ledger": ledger_faults,
    "no-stderr": no_stderr_case,
    "old": lambda T, base: old_cases(Host(T / "host", base)),
    "switched": switched_group,
    "no-comms": lambda T, base: no_comms_cases(T, base, NO_COMMS[:1]),
    "broken-comms": lambda T, base: no_comms_cases(T, base, NO_COMMS[1:2]),
    "older-comms": lambda T, base: no_comms_cases(T, base, NO_COMMS[2:]),
    "stall": stall_cases,
    "stopped": stopped_case,
    "suspended": suspended_case,
    "unjudged": lambda T, base: (unjudged_cases(T, base), job_cases(T / "jobs")),
    "unfound": unfound_case,
}


def one_group(name: str) -> int:
    T = Path(tempfile.mkdtemp(prefix="telegram-book-")).resolve()
    server = ThreadingHTTPServer(("127.0.0.1", 0), rig.Handler)
    # a killed send leaves its connection: no traceback for that
    server.handle_error = lambda *who: isinstance(sys.exc_info()[1], ConnectionError) or ThreadingHTTPServer.handle_error(server, *who)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        GROUPS[name](T, "http://127.0.0.1:%d" % server.server_address[1])
    finally:
        server.shutdown()
        shutil.rmtree(T, ignore_errors=True)
    print("%s: %d passed, %d failed" % (name, rig.passed, rig.failed))
    return 1 if rig.failed or not rig.passed else 0


def main(argv: list) -> int:
    if argv:
        return one_group(argv[0])
    runs = [subprocess.Popen([sys.executable, __file__, name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for name in GROUPS]
    bad = 0
    for run in runs:
        sys.stdout.write(run.communicate()[0])
        bad |= run.returncode != 0
    return int(bad)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

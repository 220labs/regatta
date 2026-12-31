#!/usr/bin/env python3
"""imessage-rig's `send`: who may be written to, both roads, and the proof, through the real tool.

`osascript` and the outbox are stand-ins that check the arguments the real ones take. The first plays Messages by
writing the row into the synthetic store. No message is ever sent; no network, no app, no real store."""
from __future__ import annotations

import csv
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import sqlite3

import imessage as suite
import view

CASES = Path(__file__).resolve().parents[3] / "docs" / "imessage-rig-2026-11-25" / "allowlist-cases.csv"
SIGN, NOTE = "\n\n🤖 sent by an agent", "\n\n🤖 imessage-rig"
OWN_CHAT_2, ODD_SERVICE = 66, 67
JANE_2 = suite.JANE_PHONE  # the handle of chat 2, and of nobody else

# The tool with a wait shortened or a switch set, both by name in RIG_SET: nothing a real caller can reach.
RUNNER = '''import importlib.machinery, importlib.util, json, os, signal, sys, time
signal.signal(signal.SIGINT, signal.default_int_handler)  # a suite started by a script's `&` inherits it ignored
loader = importlib.machinery.SourceFileLoader("rig", %r)
rig = importlib.util.module_from_spec(importlib.util.spec_from_loader("rig", loader))
loader.exec_module(rig)
for name, value in json.loads(os.environ.pop("RIG_SET", "{}")).items():
    assert hasattr(rig, name), name
    if name == "load_comms":  # null: comms is not installed; words: why it does not load
        rig.comms_or_why = lambda why=value: (None, why or rig.COMMS_ABSENT)
    setattr(rig, name, (lambda: None) if name == "load_comms" else value)
dies_at, write = os.environ.pop("RIG_DIES_AT", ""), rig.write_atomic
def written(path, *a, **k):
    if path.name == dies_at:
        os.kill(os.getpid(), signal.SIGKILL)
    write(path, *a, **k)
rig.write_atomic = written
how, load = os.environ.pop("RIG_SETTLE", ""), rig.load_comms
def settle(*a, **k):
    if how == "raise":
        raise TypeError("another version")
    if how == "stop":
        os.kill(os.getpid(), signal.SIGINT)
    time.sleep(60)
def loaded():
    lib = load()
    lib.settle_send = settle
    return lib
if how:
    rig.load_comms = loaded
sys.exit(rig.main(sys.argv[1:]))
'''

# Messages, as osascript reaches it: options first, then the script's own arguments.
OSASCRIPT = '''import json, os, re, signal, sqlite3, sys, time
SIGNALS = {"stop": signal.SIGINT, "term": signal.SIGTERM, "hup": signal.SIGHUP}
root, mode = os.environ["FAKE_ROOT"], os.environ.get("FAKE_MODE", "ok")
argv = sys.argv[1:]
with open(root + "/events.jsonl", "a") as f:
    f.write(json.dumps(argv) + "\\n")
if argv[0] != "-e" or len(argv) < 3 or argv[2].startswith("-"):
    sys.exit("osascript: illegal option")
script, given = argv[1], argv[2:]
person = re.search(r"participant \\(item 1 of argv\\) of \\(1st account whose service type = (iMessage|SMS|RCS)\\)", script)
group = "send (item 2 of argv) to chat id (item 1 of argv)" in script
if not script.startswith("on run argv") or len(given) != 2 or bool(person) == group or given[1] in script:
    sys.exit("syntax error: (-2741)")
error = {"denied": -1743, "closed": -600, "slow": -1712}.get(mode)
if error in (-1743, -600):
    sys.exit("execution error: Not authorised to send to %%s. (%%d)" %% (given[0], error))
if mode == "unnumbered":
    sys.exit("execution error: %%s" %% given[0])
if mode == "hang":
    time.sleep(60)
c = sqlite3.connect(root + "/chat.db", timeout=20)
if person:
    found = c.execute("select c.ROWID from chat c join chat_handle_join j on j.chat_id = c.ROWID join handle h on h.ROWID = "
                      "j.handle_id where h.id = ? and c.service_name = ?", (given[0], person.group(1))).fetchone()
else:
    found = c.execute("select ROWID from chat where guid = ?", (given[0],)).fetchone()
if not found:
    sys.exit("execution error: Can't get participant %%s. (-1728)" %% given[0])
chat, text = int(os.environ.get("FAKE_CHAT", found[0])), given[1]
sent, done, failed = {"error": (0, 1, 22), "unsent": (0, 0, 0), "finished": (0, 1, 0), "both": (1, 1, 22), "late": (0, 0, 0)}.get(mode, (1, 1, 0))
at = time.time() - (3600 if mode == "old" else 0)
body, blob = (text + " or so" if mode == "words" else text), None
if mode == "blob":
    raw = text.encode()
    body, blob = None, b"\\x04\\x0bstreamtyped NSString\\x01\\x95\\x84\\x01+" + (bytes([len(raw)]) if len(raw) < 128 else b"\\x81" + len(raw).to_bytes(2, "little")) + raw
if mode != "nothing":
    with c:
        row = c.execute("insert into message (guid, date, is_from_me, text, attributedBody, handle_id, is_sent, is_finished, error, item_type, "
                        "associated_message_type, service, account) values ('new', ?, ?, ?, ?, 0, ?, ?, ?, 0, 0, 'iMessage', '')",
                        (int((at - %d) * 1e9), 0 if mode == "theirs" else 1, body, blob, sent, done, failed)).lastrowid
        c.execute("insert into chat_message_join values (?, ?)", (chat, row))
if mode == "late" and os.fork() == 0:
    for fd in (0, 1, 2):
        os.close(fd)
    time.sleep(0.7)
    with c:
        c.execute("update message set is_sent = 1, is_finished = 1 where ROWID = ?", (row,))
    os._exit(0)
if mode == "drop":  # the store stops reading as the proof looks
    c.close()
    with open(root + "/chat.db", "r+b") as f:
        f.write(b"x" * 4096)
if mode == "busy" and os.fork() == 0:  # the store does not read for longer than one look at it waits
    for fd in (0, 1, 2):
        os.close(fd)
    c = sqlite3.connect(root + "/chat.db")
    c.execute("begin exclusive")
    open(root + "/busy", "w").close()
    time.sleep(7)
    os._exit(0)
while mode == "busy" and not os.path.exists(root + "/busy"):
    time.sleep(0.05)
if mode == "ledger":
    for at, _, files in os.walk(root + "/state/comms"):
        for name in files:
            if name == "sends.jsonl":
                open(os.path.join(at, name), "w").write("{torn")
if mode in SIGNALS:
    os.kill(os.getppid(), SIGNALS[mode])
    time.sleep(60)
if error:
    sys.exit("execution error: Messages got an error for %%s. (%%d)" %% (given[0], error))
''' % suite.EPOCH

# The outbox's `text`: the real one's options, and what it refuses and prints.
OUTBOX = '''import argparse, json, os, signal, sys, time
root, mode = os.environ["FAKE_ROOT"], os.environ.get("FAKE_MODE", "ok")
p = argparse.ArgumentParser()
t = p.add_subparsers(dest="cmd", required=True).add_parser("text")
t.add_argument("text", nargs="?")
who = t.add_mutually_exclusive_group()
who.add_argument("--self", action="store_true")
who.add_argument("--to", metavar="NAME")
t.add_argument("--book")
t.add_argument("--now", action="store_true")
a = p.parse_args()
with open(root + "/outbox.jsonl", "a") as f:
    f.write(json.dumps({"self": a.self, "to": a.to, "text": a.text, "now": a.now}) + "\\n")
if mode == "hang":
    time.sleep(60)
if mode in ("stop", "term"):
    os.kill(os.getppid(), signal.SIGINT if mode == "stop" else signal.SIGTERM)
    time.sleep(60)
if mode in ("empty", "odd"):
    sys.exit(0 if mode == "empty" else 137)
if mode == "killed":
    os.kill(os.getpid(), signal.SIGUSR1)
if not (a.text or "").strip() or len(a.text) > 1000:
    sys.exit("outbox: not queued \\u2014 an empty text, or a long one")
if a.to is not None and (a.to != "Jane Example" or any(ch.isdigit() for ch in a.to)):
    sys.exit("outbox: not queued \\u2014 no contact named that; try %s or %s")
print("queued 1766990000-123456ab12" + (" to Jane Example (friends)" if a.to else ""))
if mode == "crash":
    sys.exit(1)
if mode == "relay":
    print("outbox: the relay did not answer %s; it may be queued there; do not send it again", file=sys.stderr)
    sys.exit(2)
''' % (suite.JANE_PHONE, suite.OWN_MAIL, suite.JANE_PHONE)


class Sends(view.World):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.fakes = root / "fakes"
        self.fakes.mkdir()
        for name, text in (("run.py", RUNNER % str(suite.TOOL)), ("osascript", "#!%s\n%s" % (sys.executable, OSASCRIPT)),
                           ("outbox.py", OUTBOX)):
            (self.fakes / name).write_text(text, encoding="utf-8")
        (self.fakes / "osascript").chmod(0o755)
        self.tool = [sys.executable, str(self.fakes / "run.py")]
        self.outbox = "%s '%s'" % (sys.executable, self.fakes / "outbox.py")
        self.env.update(FAKE_ROOT=str(root), IMESSAGE_RIG_OSASCRIPT=str(self.fakes / "osascript"),
                        RIG_SET=json.dumps({"PROOF_WAIT": 0.2, "EVENT_WAIT": 20.0}))
        with sqlite3.connect(root / "chat.db") as c:
            for rowid, handle, service in ((OWN_CHAT_2, suite.OWN_MAIL, "iMessage"), (ODD_SERVICE, "harbour" + suite.AT + suite.DOMAIN, "Pigeon")):
                c.execute("insert into chat values (?, ?, 45, ?, null, ?)", (rowid, "any;-;%d" % rowid, handle, service))
                c.execute("insert into handle values (?, ?)", (rowid, handle))
                c.execute("insert into chat_handle_join values (?, ?)", (rowid, rowid))
        c.close()
        self.pristine = (root / "chat.db").read_bytes()

    def fresh(self, *on_book: str, account: bool = True) -> None:
        """The lists as `put` makes them, the store as made, and no send counted. acme's book has an account of its own."""
        self.put(*on_book)
        if "acme" in on_book and account:
            book = json.loads(self.book["acme"].read_text())
            book["accounts"] = [{"id": "acme-messages", "rig": "imessage", "scopes": ["acme"]}]
            self.book["acme"].write_text(json.dumps(book))
        (self.root / "chat.db").write_bytes(self.pristine)
        shutil.rmtree(self.root / "state", ignore_errors=True)
        shutil.rmtree(self.repo["acme"] / ".regatta" / "comms-state", ignore_errors=True)
        self.took()

    def took(self) -> list[Any]:
        """What the stand-ins were asked since the last look: each event's arguments, each outbox request."""
        out = []
        for name in ("events.jsonl", "outbox.jsonl"):
            path = self.root / name
            if path.exists():
                out += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
                path.unlink()
        return out

    def ledger(self) -> list[int]:
        places = [self.root / "state" / "comms", self.repo["acme"] / ".regatta" / "comms-state" / "comms"]
        return [json.loads(x)["exit"] for p in places for f in sorted(p.glob("*/sends.jsonl")) for x in f.read_text().splitlines()]

    def counted(self) -> list[tuple[str, int]]:
        path = self.root / "state" / "imessage-rig" / "sends.jsonl"
        return [(r["road"], r["exit"]) for r in map(json.loads, path.read_text().splitlines())] if path.exists() else []


def listed_cases(w: Sends) -> None:
    """Every `send` row of the design's table, on the old lists and on the book."""
    if not CASES.is_file():
        print("skip  the design's table of cases is not in this copy")
        return
    ref = {"public": "#2", "scope X's": "#4", "unlisted named": "Unlisted Friend", "public and scope X's": "Both Listed"}
    with CASES.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.reader(f) if "send" in r[2] and "registry" not in r[2]]
    suite.check("the table's send rows", len(rows), 10)
    for on_book in ((), ("public", "acme")):
        w.fresh(*on_book)
        for who, listing, verb, want, _ in rows:
            caller = "mixed" if who.startswith("mixed") else {"open": "open", "inside X": "acme", "in X and Y": "both"}[who]
            to = ["--self"] if listing == "self" else ["--to", ref[listing]]
            rc, out, err = w.run(caller, "send", *to, "hello")
            label = "%s; %s, %s, %s" % ("on the book" if on_book else "old lists", who, listing, verb)
            suite.check(label, (rc, len(w.took())), (0, 1) if want == "ok" else (2, 0))
            if want not in ("ok", "refused"):
                suite.contains(label + ": its words", err, want)
        missing = w.run("open", "send", "--to", "Nobody Here", "hello")
        hidden = w.run("open", "send", "--to", "Sam Sample", "hello")
        suite.check("another scope's chat reads as a missing one", hidden, (2, "", missing[2].replace("Nobody Here", "Sam Sample")))
    torn = w.root / "torn.json"
    torn.write_text("{")
    got = [w.run("open", "send", *to, "hello", CLAUDE_REPOS_JSON=str(torn), IMESSAGE_RIG_OUTBOX=box)[0]
           for to in (["--self"], ["--to", "#2"]) for box in ("", w.outbox)]
    suite.check("a registry that does not read refuses every send", (got, w.took()), ([2] * 4, []))


def direct_cases(w: Sends) -> None:
    w.fresh()
    odd = '-e "quoted" \\ & (do shell script "true") é\n\nsecond line'
    rc, out, err = w.run("open", "send", "--to", "#2", "--", odd)
    (event,) = w.took()
    suite.check("a 1:1 goes to its participant by the chat's own service, both as arguments", (rc, event[0], event[2:], "= iMessage)" in event[1]),
                (0, "-e", [JANE_2, odd + SIGN], True))
    suite.check("its words", (out, err), ("sent to #2 Jane Example: proved in the store (is_sent 1, is_finished 1, error 0)\n", ""))
    rc, out, _ = w.run("open", "send", "--self", "a note")
    (event,) = w.took()
    suite.check("a note to yourself carries the rig's own sign-off", (rc, event[2:], out[:16]), (0, [suite.OWN_PHONE, "a note" + NOTE], "sent to yourself"))
    w.run("open", "send", "--self", "a note" + NOTE)
    suite.check("and never two", w.took()[0][3], "a note" + NOTE)
    rc = w.run("open", "send", "--self", "in the other", FAKE_CHAT=str(OWN_CHAT_2))[0]
    suite.check("either chat with yourself proves it, and the one last written in is where the next goes", (
        rc, w.took() and w.run("open", "send", "--self", "x")[0], w.took()[0][2]), (0, 0, suite.OWN_MAIL))
    suite.check("a group refuses", (w.run("open", "send", "--to", "Climbing", "x")[0], w.took()), (2, []))
    rc = w.run("open", "send", "--to", "Climbing", "x", RIG_SET='{"GROUPS_PROVED": true}')[0]
    (event,) = w.took()
    suite.check("a group's own script takes its chat id", (rc, event[2:], "chat id (item 1 of argv)" in event[1]), (0, ["any;+;grp_climbing", "x" + SIGN], True))
    w.put_old("public", [*view.OLD["public"], view.old("Unlisted Friend", "public"), view.old("Twin", "public")])
    err = w.run("open", "send", "--to", "Twin", "x")[2]
    suite.check("a name two chats have refuses with each #N", ("#17" in err, "#18" in err, w.took()), (True, True, []))
    err = "".join(w.run("open", "send", "--to", who, "x")[2] for who in (suite.JANE_PHONE, suite.OWN_MAIL))
    suite.check("a number or an address typed as the name is not printed back", (err.count("(number hidden)"), err.count("(address hidden)"), w.took()), (1, 1, []))
    err = w.run("open", "send", "--to", "#1", "x")[2]
    suite.check("the chat with yourself by number names the verb", ("send --self" in err, w.took()), (True, []))
    with sqlite3.connect(w.root / "chat.db") as c:
        c.execute("update chat set service_name = 'Pigeon' where ROWID = 9")
        c.execute("update chat set service_name = 'SMS' where ROWID = 2")
    c.close()
    suite.check("a service Messages has no word for refuses", (w.run("open", "send", "--to", "Unlisted Friend", "x")[0], w.took()), (2, []))
    suite.check("an SMS chat goes by SMS", (w.run("open", "send", "--to", "#2", "x")[0], "= SMS)" in w.took()[0][1]), (0, True))
    for label, args in (("an empty text", ["--self", "  "]), ("bytes that are no UTF-8", ["--self", "\udcff"]), ("no road by that name", ["--self", "--via", "keys", "x"]),
                        ("neither target", ["x"]), ("both targets", ["--self", "--to", "#2", "x"])):
        suite.check("%s refuses" % label, (w.run("open", "send", *args)[0], w.took()), (2, []))
    rc = w.run("open", "send", "--to", "#2", "x", RIG_SET='{"load_comms": null, "PROOF_WAIT": 1}')[0]
    suite.check("without comms a message is signed all the same", (rc, w.took()[0][3]), (0, "x" + SIGN))
    w.tool, tool = [sys.executable, str(suite.TOOL)], w.tool
    suite.check("the tool itself, no wait changed", (w.run("open", "send", "--self", "x")[0], len(w.took())), (0, 1))
    w.tool = tool


def proof_cases(w: Sends) -> None:
    """What each way for a send to go says, on the old lists and as comms counts it."""
    w.fresh("public", "acme")
    flags = "is_sent %d, is_finished %d, error %d"
    for mode, code, words, more in (
            ("ok", 0, flags % (1, 1, 0), {}), ("blob", 0, flags % (1, 1, 0), {}), ("late", 0, flags % (1, 1, 0), {"PROOF_WAIT": 10.0}),
            ("slow", 0, flags % (1, 1, 0), {}),  # an Apple Event that timed out inside Messages, and went
            ("error", 3, flags % (0, 1, 22), {}), ("both", 3, flags % (1, 1, 22), {}), ("unsent", 3, flags % (0, 0, 0), {}),
            ("finished", 3, flags % (0, 1, 0), {}), ("nothing", 3, "no row of it", {}), ("old", 3, "no row of it", {}),
            ("words", 3, "no row of it", {}), ("theirs", 3, "no row of it", {}), ("unnumbered", 3, "no error number", {}),
            ("hang", 3, "no answer", {"EVENT_WAIT": 5.0}), ("drop", 3, "not proved", {}), ("busy", 0, flags % (1, 1, 0), {"PROOF_WAIT": 30.0}),
            ("stop", 3, "stopped", {}), ("term", 3, "stopped", {}), ("hup", 3, "stopped", {}),
            ("denied", 2, "(error -1743): nothing sent", {}), ("closed", 2, "(error -600): nothing sent", {})):
        (w.root / "chat.db").write_bytes(w.pristine)
        shutil.rmtree(w.root / "state" / "comms", ignore_errors=True)  # two rows of one second are equal, and either is settled
        rc, out, err = w.run("open", "send", "--to", "#2", "hello", FAKE_MODE=mode, RIG_SET=json.dumps({"PROOF_WAIT": 0.2, "EVENT_WAIT": 20.0, **more}))
        suite.check("%s: exit %d, one event, and comms' row" % (mode, code), (rc, len(w.took()), w.ledger()), (code, 1, [code]))
        suite.contains("%s: its words" % mode, out if code == 0 else err, words)
        suite.check("%s: `do not send it again` for exit 3 alone" % mode, "do not send it again" in err, code == 3)
    (w.root / "chat.db").write_bytes(w.pristine)
    rc = w.run("open", "send", "--to", "#2", "x", FAKE_CHAT="6")[0]
    suite.check("a row in another chat proves nothing", rc, 3)
    rc, _, err = w.run("open", "send", "--to", "#2", "x", IMESSAGE_RIG_OSASCRIPT=str(w.root / "none"))
    suite.check("no osascript: nothing sent", (rc, "nothing sent" in err), (2, True))
    seen = w.counted()
    suite.check("the rig counts each try", (len(seen), {r for r, _ in seen}, sorted({c for _, c in seen})), (23, {"direct"}, [0, 2, 3]))
    text = (w.root / "state" / "imessage-rig" / "sends.jsonl").read_text()
    suite.check("with no name and no word of it", [x for x in ("Jane", "hello", "#2") if x in text], [])
    suite.contains("and check tells them", w.run("open", "check")[1], "sends (last 30 days): 23 tried, 5 proved, 0 queued, 3 refused, 15 not proved, 0 other")
    w.took()
    w.each([("open", "chats")] * 2)  # the core's bytecode is there, so the two sends below start together
    late = {"FAKE_MODE": "nothing", "RIG_SET": '{"PROOF_WAIT": 3.0}'}
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(w.run, "open", "send", "--self", "same words", **late)
        time.sleep(1)
        second = pool.submit(w.run, "open", "send", "--self", "same words")
    suite.check("two sends of the same words at once: the one that never went is not proved by the other", (
        first.result()[0], second.result()[0], len(w.took())), (3, 0, 2))
    w.fresh()
    with ThreadPoolExecutor(2) as pool:
        held = pool.submit(w.run, "open", "send", "--self", "x", **late)
        time.sleep(1)
        waits = pool.submit(w.run, "open", "send", "--to", "#2", "x")
        time.sleep(1)
        w.put_old("public", [r for r in view.OLD["public"] if r["name"] != "Jane Example"])  # chat 2's, on the old lists
    suite.check("a chat taken off the list while the send waited its turn is not written to", (held.result()[0], waits.result()[0]), (3, 2))
    w.put_old("public", view.OLD["public"])
    w.took()
    env = {**w.env, "PYTHONUNBUFFERED": "1"}
    r, wr = os.pipe()
    os.close(r)
    p = subprocess.run([*w.tool, "send", "--self", "x"], env=env, cwd=w.repo["open"], stdin=subprocess.DEVNULL, stdout=wr, stderr=wr, timeout=60)
    os.close(wr)
    suite.check("a proved send whose reader has gone is still 0", (p.returncode, len(w.took())), (0, 1))


def book_cases(w: Sends) -> None:
    """comms' count: a place before the event, and a refusal before any."""
    w.fresh("public", "acme")
    suite.check("an unattended note to yourself goes and is counted", (
        w.run("open", "send", "--self", "x", CLAUDE_UNATTENDED="1")[0], w.ledger(), len(w.took())), (0, [0], 1))
    book = json.loads(w.book["public"].read_text())
    book["accounts"][0]["cap"] = 1
    w.book["public"].write_text(json.dumps(book))
    rc, _, err = w.run("open", "send", "--self", "x", CLAUDE_UNATTENDED="1")
    suite.check("past the day's cap it refuses, with no event", (rc, "unattended sends" in err, w.took(), w.ledger()), (2, True, [], [0]))
    suite.check("an attended one goes on the owner's word", (w.run("open", "send", "--self", "x")[0], w.ledger(), len(w.took())), (0, [0, 0], 1))
    rc, _, err = w.run("open", "send", "--self", "x", FAKE_MODE="ledger")
    suite.check("a ledger torn as it went costs a warning, not the send", (rc, "not settled" in err, len(w.took())), (0, True, 1))
    suite.check("and refuses the next one", (w.run("open", "send", "--self", "x")[0], w.took()), (2, []))
    w.fresh("public", "acme")
    w.run("open", "send", "--self", "x")
    (lock,) = (w.root / "state" / "comms").glob("*/.sends.lock")
    w.took()
    with lock.open("a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        rc, _, err = w.run("open", "send", "--self", "x", RIG_SET='{"COMMS_WAIT": 0.5}')
    suite.check("a ledger another holds on to refuses before the event", (rc, "nothing sent" in err, w.took()), (2, True, []))
    for how in ("held", "raise", "stop"):
        rc, out, err = w.run("open", "send", "--self", "x", RIG_SETTLE=how, RIG_SET='{"COMMS_WAIT": 0.5}' if how == "held" else "{}")
        suite.check("a proved send whose row does not settle (%s) is still 0, with a warning" % how, (
            rc, out[:16], "not settled" in err, w.counted()[-1], len(w.took())), (0, "sent to yourself", True, ("direct", 0), 1))
    w.fresh("public", "acme")
    w.run("acme", "send", "--to", "#4", "x")
    here = list((w.root / "state").glob("comms/*/sends.jsonl"))
    suite.check("a scope's send is counted in its own checkout", (w.ledger(), here, len(w.took())), ([0], [], 1))
    w.fresh("public", "acme", account=False)
    rc, _, err = w.run("acme", "send", "--to", "#4", "x")
    suite.check("a scope's book with no account of its own refuses and says what it lacks", (rc, "account of its own" in err, w.took()), (2, True, []))
    w.fresh("public", "acme")
    row = dict(view.BOOK["public"][0], name="Jane from the harbour")
    w.put_book("public", [row, *view.BOOK["public"][1:]])
    rc, out, _ = w.run("open", "send", "--to", "Jane from the harbour", "x")
    suite.check("a contact's own name finds its chat", (rc, out[:34], w.took()[0][2]), (0, "sent to #2 Jane from the harbour: ", JANE_2))
    w.put_book("public", [dict(row, name="Jane \u26f5"), *view.BOOK["public"][1:]], (view.ACCOUNT, {"id": "venture-texts", "rig": "imessage", "scopes": ["venture"]}))
    rc, out, _ = w.run("open", "send", "--to", "#2", "x", PYTHONUTF8="0", PYTHONIOENCODING="iso-8859-1")
    suite.check("an open scope's account beside the public one is not in its way, and a terminal without the name's letters still says it went", (
        rc, out[:26], len(w.took())), (0, "sent to #2 Jane \\u26f5: pr", 1))
    w.book["public"].write_text("{")
    suite.check("a book that does not read refuses", ([w.run("open", "send", *to, "x")[0] for to in (["--self"], ["--to", "#2"])], w.took()), ([2, 2], []))


def unattended_cases(w: Sends) -> None:
    w.fresh()
    for mark in ({"CLAUDE_UNATTENDED": "1"}, {"REGATTA_UNATTENDED": "1"}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}, {"CLAUDE_CODE_SESSION_ATTENDED": ""},
                 {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}):
        for via in ("direct", "outbox"):
            rc, _, err = w.run("open", "send", "--to", "#2", "--via", via, "x", IMESSAGE_RIG_OUTBOX=w.outbox, **mark)
            suite.check("unattended, `--to` by %s refuses (%s)" % (via, *mark), (rc, "unattended" in err, w.took()), (2, True, []))
        suite.check("and `--self` goes", (w.run("open", "send", "--self", "x", **mark)[0], len(w.took())), (0, 1))


def outbox_cases(w: Sends) -> None:
    w.fresh()
    env = {"IMESSAGE_RIG_OUTBOX": w.outbox}
    away = {**env, "IMESSAGE_RIG_DB": str(w.root / "none.db"), "IMESSAGE_RIG_BOOKS": str(w.root / "none")}
    rc, out, err = w.run("open", "send", "--self", "--", "-x and more", **away)
    suite.check("a note to yourself is queued, on a machine with no store", (rc, out, err, w.took()), (
        0, "queued 1766990000-123456ab12\n", "", [{"self": True, "to": None, "text": "-x and more", "now": False}]))
    suite.check("there a direct one refuses", ([w.run("open", "send", "--via", "direct", *to, "x", **away)[0] for to in (["--self"], ["--to", "#2"])],
                                               w.run("open", "send", "--to", "#2", "--via", "outbox", "x", **away)[0], w.took()), ([2, 2], 2, []))
    rc, out, _ = w.run("open", "send", "--to", "#2", "--via", "outbox", "hi", **env)
    suite.check("a contact is queued by name, unsigned here", (rc, out, w.took()), (
        0, "queued 1766990000-123456ab12 to Jane Example (friends)\n", [{"self": False, "to": "Jane Example", "text": "hi", "now": False}]))
    suite.check("with the outbox set, `--to` alone still goes direct", (w.run("open", "send", "--to", "#2", "hi", **env)[0], w.took()[0][0]), (0, "-e"))
    rc, out, err = w.run("open", "send", "--to", "Both Listed", "--via", "outbox", "hi", **env)
    suite.check("whom its books do not hold it refuses itself, no number shown", (rc, "not queued" in err, "(number hidden)" in err, len(w.took())), (2, False, False, 0))
    w.put_old("public", [*view.OLD["public"], view.old("Unlisted Friend", "public")])
    rc, out, err = w.run("open", "send", "--to", "Unlisted Friend", "--via", "outbox", "hi", **env)
    suite.check("its own refusal and exit code pass through, the number and the address in them hidden", (
        rc, out, err, len(w.took())), (1, "", "outbox: not queued — no contact named that; try (number hidden) or (address hidden)\n", 1))
    rc, out, err = w.run("open", "send", "--self", "hi", FAKE_MODE="relay", **env)
    suite.check("so does `it may be queued there`", (rc, out[:7], "do not send it again" in err), (2, "queued ", True))
    for mode in ("hang", "killed", "stop", "term", "crash", "empty", "odd"):
        rc, _, err = w.run("open", "send", "--self", "hi", FAKE_MODE=mode, RIG_SET='{"OUTBOX_WAIT": 5.0}', **env)
        suite.check("an outbox that may have queued it, and did not say so well (%s), is exit 3" % mode, (rc, "do not send it again" in err), (3, True))
    w.took()
    for label, more, args in (("a scope's session", {}, ["--self"]), ("a scope's session, a public chat", {}, ["--to", "#2", "--via", "outbox"])):
        rc, _, err = w.run("acme", "send", *args, "x", **{**env, **more})
        suite.check("%s: the rule comes before the outbox" % label, (rc, "read only" in err, w.took()), (2, True, []))
    suite.check("a group is not queued", (w.run("open", "send", "--to", "Climbing", "--via", "outbox", "x", **env)[0], w.took()), (2, []))
    rc, _, err = w.run("open", "send", "--self", "--via", "outbox", "x")
    suite.check("no outbox set: it refuses and says so", (rc, "send.outbox is not set" in err, w.took()), (2, True, []))
    cfg = json.loads(w.old["public"].read_text())
    shutil.copy(w.fakes / "outbox.py", w.env["HOME"])
    for label, send, want in (("set in the config", {"outbox": w.outbox}, 0), ("no object", "x", 2), ("a list", {"outbox": ["x"]}, 2), ("a script under the home folder", {"outbox": sys.executable + " ~" + "/outbox.py"}, 0),
                              ("a command that is not there", {"outbox": str(w.root / "none")}, 2), ("a script that is not there", {"outbox": sys.executable + " /none/outbox.py"}, 2)):
        w.old["public"].write_text(json.dumps({**cfg, "send": send}))
        suite.check("the outbox, %s: `--self` never falls back to a direct send" % label, (w.run("open", "send", "--self", "x")[0], len(w.took())), (want, int(want == 0)))
    w.put_old("public", view.OLD["public"])
    shutil.rmtree(w.root / "state")
    for mode, box in (("ok", w.outbox), ("relay", w.outbox), ("ok", "")):
        w.run("open", "send", "--self", "--via", "outbox", "x", FAKE_MODE=mode, IMESSAGE_RIG_OUTBOX=box)
    suite.contains("check counts the outbox's `may be queued` apart from the rig's own refusal", w.run("open", "check")[1],
                   "3 tried, 0 proved, 1 queued, 1 refused, 0 not proved, 1 other")


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="imessage-send-")).resolve()
    try:
        w = Sends(root)
        for cases in (listed_cases, direct_cases, proof_cases, book_cases, unattended_cases, outbox_cases):
            began = time.monotonic()
            cases(w)
            print("      %s: %.0f s" % (cases.__name__, time.monotonic() - began))
        said = "".join(w.said)
        keys = [str(r["handles"]["imessage"]).rsplit(":", 1)[-1] for rows in view.BOOK.values() for r in rows]
        secrets = [x for x in suite.SECRETS if x != "40404"]  # five digits: a time or a row may hold them
        suite.check("no output holds a number, an address, a chat's id or a key", [x for x in (*secrets, *keys, view.SAM_MAIL) if x in said], [])
        source = suite.TOOL.read_text(encoding="utf-8")
        suite.check("no window and no key press", [source.count(x) for x in ("System Events", "keystroke", "key code")], [0, 0, 0])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    return 1 if suite.failed else 0


if __name__ == "__main__":
    sys.exit(main())

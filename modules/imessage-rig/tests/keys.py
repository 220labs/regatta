#!/usr/bin/env python3
"""imessage-rig's keys: what each chat carries for comms' contact book, and the rig where comms does not load.

Synthetic stores, registry and config under one scratch root; no network, no app, no real store."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import imessage as suite

MODULES = Path(__file__).resolve().parents[2]
JANE_SPACED = "+1 (555) " + "000-0002"
JANE_WORK = "jane.work" + suite.AT + suite.DOMAIN
SHOP_MAIL = "shop" + suite.AT + suite.DOMAIN  # on the card that holds SHORT_CODE
JANE_MAIL = "Jane" + suite.AT + suite.DOMAIN
OTHER_COUNTRY = "+35" + "9123" + "4567"  # ends in the same eight digits as NAT8_HANDLE
LANDLINE = "+1" + "555" + "0000301"  # on Sam's card and on Yara's
NAMELESS_2 = "+1" + "555" + "0000302"  # beside ANON_PHONE on a card with no name
NATIONAL = "555 " + "000-0002"  # Jane's number again, on a second card of hers
SIX = "123" + "456"  # a six-digit national number, on the card that holds JANE_WORK
SIX_FULL = "+376" + SIX
ORPHAN = "+1" + "555" + "0000303"  # a number row whose card is gone

# Prints every chat as the rig holds it in memory, with comms and without.
PROBE = """
import importlib.machinery, importlib.util, json, sys
loader = importlib.machinery.SourceFileLoader("rig", sys.argv[1])
rig = importlib.util.module_from_spec(importlib.util.spec_from_loader("rig", loader))
loader.exec_module(rig)
names, store = rig.Names(rig.books_path()), rig.Store(rig.db_path())
print(json.dumps([{str(c["id"]): [c["kind"], c["key"], sorted(c["cards"]), c["id_digest"], c["name"]]
                   for c in store.chats(names, comms=lib)} for lib in (rig.load_comms(), None)]))
"""


Row = tuple[str, int, str, str, str]  # verb, exit, stdout, stderr, the list it left
READS = (("check",), ("check", "--json"), ("chats",), ("chats", "--json"), ("chats", "--unlisted"),
         ("chats", "--unlisted", "--json"), ("read", "--chat", "#2"), ("read", "--chat", "#3", "--json"),
         ("read", "--chat", "#47"), ("read", "--chat", "#46"), ("read", "--chat", "nobody"))
EDITS = (("allow", "#9"), ("allow", "#7"), ("allow", "#47"), ("allow", "#10"), ("disallow", "#7"))


def person(text: str) -> str:
    return "person:v1:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def add_rows(db: Path, book: Path) -> None:
    with sqlite3.connect(db) as c:
        for rowid, handles in ((41, [JANE_SPACED]), (42, [OTHER_COUNTRY]), (43, [suite.SAM_PHONE]), (44, []),
                               (45, [suite.JANE_PHONE, suite.SAM_PHONE]), (46, ["BANK"]), (47, [LANDLINE]),
                               (48, [JANE_MAIL]), (49, [NAMELESS_2]), (50, [ORPHAN]),
                               (51, [JANE_WORK]), (52, [SHOP_MAIL]), (53, [SIX_FULL]),
                               (54, ["BANK" + suite.SHORT_CODE]), (55, [SIX[-4:]]), (56, ["00" + SIX_FULL[1:]]),
                               (57, [SIX])):
            c.execute("insert into chat values (?, ?, 45, ?, null, 'SMS')", (rowid, "any;-;%d" % rowid, "c%d" % rowid))
            for n, handle in enumerate(handles):
                c.execute("insert into handle values (?, ?)", (rowid * 10 + n, handle))
                c.execute("insert into chat_handle_join values (?, ?)", (rowid, rowid * 10 + n))
    c.close()
    with sqlite3.connect(book) as b:
        b.executemany("insert into ZABCDPHONENUMBER values (?, ?)",
                      [(2, LANDLINE), (3, LANDLINE), (11, NAMELESS_2), (999, ORPHAN), (12, NATIONAL),
                       (12, SIX), (1, SIX[-4:] + "-CALL"), (11, sqlite3.Binary(b"torn"))])
        b.execute("insert into ZABCDRECORD values (12, 'Jane', 'Work', null)")
        b.executemany("insert into ZABCDEMAILADDRESS values (?, ?)",
                      [(1, JANE_MAIL), (12, JANE_WORK), (10, SHOP_MAIL)])
    b.close()


class Rig:
    """The real tool on one scratch home: `tool` is this checkout's, or a copy that stands without comms."""

    def __init__(self, root: Path) -> None:
        self.config = root / "config"
        self.lists = self.config / "imessage-rig" / "config.json"
        self.cwd = root / "home" / "projects" / "open-repo"
        self.cwd.mkdir(parents=True)
        self.lists.parent.mkdir(parents=True)
        inbox, app = root / "inbox", root / "Messages.app"
        inbox.mkdir()
        app.mkdir()
        suite.make_stores(root / "chat.db", root / "books", time.time())
        add_rows(root / "chat.db", root / "books" / "AddressBook-v22.abcddb")
        registry = root / "repos.json"
        registry.write_text(json.dumps({"repos": {"open-repo": {}}, "scopes": {}}))
        self.first = json.dumps({"chats": [
            {"name": "Jane Example", "kind": "person", "scope": "public"},
            {"name": "Climbing", "kind": "group", "id": suite.digest12("grp_climbing"), "scope": "public"},
        ], "ideas": {"inbox": str(inbox)}})
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": str(root / "home"), "TZ": "UTC", "PYTHONUTF8": "1",
                    "PYTHONDONTWRITEBYTECODE": "1", "REGATTA_CONFIG": str(self.config),
                    "REGATTA_STATE": str(root / "state"), "CLAUDE_REPOS_JSON": str(registry),
                    "IMESSAGE_RIG_DB": str(root / "chat.db"), "IMESSAGE_RIG_BOOKS": str(root / "books"),
                    "IMESSAGE_RIG_APP": str(app)}
        self.said = ""

    def python(self, *args: str) -> "subprocess.CompletedProcess[str]":
        return subprocess.run([sys.executable, *args], capture_output=True, encoding="utf-8", env=self.env,
                              cwd=self.cwd, timeout=60, stdin=subprocess.DEVNULL)

    def every_verb(self, tool: Path) -> list[Row]:
        """Each verb once, on the first list: those that only read side by side, the edits one after another."""
        self.lists.write_text(self.first)

        def one(args: tuple[str, ...]) -> Row:
            r = self.python(str(tool), *args)
            return " ".join(args), r.returncode, r.stdout, r.stderr, self.lists.read_text()

        with ThreadPoolExecutor(4) as pool:
            out = list(pool.map(one, READS))
        out += [one(args) for args in EDITS]
        self.said += "".join(row[2] + row[3] for row in out)
        return out


def key_cases(rig: Rig) -> list[str]:
    r = rig.python("-c", PROBE, str(suite.TOOL))
    suite.check("the probe runs", (r.returncode, r.stderr), (0, ""))
    chats, bare = json.loads(r.stdout)
    key = {n: c[1] for n, c in chats.items()}
    suite.check("a group's key holds the digest its old list entry holds", key["3"],
                "group:" + suite.digest12("grp_climbing"))
    suite.check("two groups of one title have two keys", key["3"] == key["16"], False)
    suite.check("two spellings of one number have one key", [key["2"], key["41"]], [person(suite.JANE_PHONE)] * 2)
    suite.check("equal last digits in two countries have two keys", [key["10"], key["42"]],
                [person(suite.NAT8_HANDLE), person(OTHER_COUNTRY)])
    suite.check("an iMessage and an SMS row of one number have one key", [key["4"], key["43"]],
                [person(suite.SAM_PHONE)] * 2)
    suite.check("a mail handle is keyed in lower case", key["48"], person(JANE_MAIL.lower()))
    suite.check("no handle, two handles, a business sender and the chat with yourself have no key",
                [(chats[n][0], key[n]) for n in ("44", "45", "46", "1")],
                [("other", None), ("other", None), ("person", None), ("self", None)])
    cards = {n: {tuple(card) for card in c[2]} for n, c in chats.items()}
    suite.check("one number in two forms, on two cards, meets the address of each",
                (cards["2"] == cards["48"] | cards["51"], len(cards["2"]), cards["48"] & cards["51"], chats["2"][4]),
                (True, 2, set(), "Jane Example"))
    suite.check("a short code meets its card's address, and stays unnamed",
                (cards["13"] == cards["52"] != set(), chats["13"][4], chats["52"][4]), (True, "(number hidden)", "ShortOrg"))
    suite.check("a number on two people's cards is on both, and stays unnamed", (chats["47"][2], chats["47"][4]),
                (sorted(chats["4"][2] + chats["6"][2]), "(number hidden)"))
    suite.check("two numbers of a nameless card share it, and stay unnamed",
                (chats["14"][2] == chats["49"][2] != [], chats["14"][4], chats["49"][4]),
                (True, "(number hidden)", "(number hidden)"))
    suite.check("a six-digit national number meets the handle with its country code, after + or 00, and itself",
                [cards[n] == cards["51"] for n in ("53", "56", "57")], [True] * 3)
    suite.check("a business sender's digits, and a card's vanity number, are no short code", cards["54"] | cards["55"], set())
    suite.check("a number whose card is gone, a group and yourself have no card",
                [chats[n][2] for n in ("50", "3", "1")], [[], [], []])
    suite.check("without comms no chat has a key, and nothing else differs",
                bare, {n: [c[0], None, *c[2:]] for n, c in chats.items()})
    return [k for k in key.values() if k]


def torn_cases(rig: Rig, book: Path) -> None:
    """A row that is no text on a card with a name: the shared landline would read as Sam's alone."""
    for table, column, owner in (("ZABCDPHONENUMBER", "ZFULLNUMBER", 3), ("ZABCDEMAILADDRESS", "ZADDRESS", 5)):
        whole = book.read_bytes()
        with sqlite3.connect(book) as b:
            b.execute("update %s set %s = ? where ZOWNER = ?" % (table, column), (sqlite3.Binary(b"torn"), owner))
        b.close()
        runs = [rig.python(str(suite.TOOL), *args) for args in (("chats",), ("check",))]
        suite.check("a named card's torn %s refuses, and check says so" % table,
                    [(r.returncode, "the Contacts store does not read" in r.stdout + r.stderr, "Traceback" in r.stderr)
                     for r in runs], [(2, True, False), (1, True, False)])
        with sqlite3.connect(book) as b:
            b.execute("update %s set %s = ? where ZOWNER = ?" % (table, column), (sqlite3.Binary(b""), owner))
        b.close()
        suite.check("a named card's empty %s is no row, as it was" % table,
                    [rig.python(str(suite.TOOL), verb).returncode for verb in ("chats", "check")], [0, 0])
        book.write_bytes(whole)


def alone(root: Path) -> Path:
    """The rig and the core in a tree of their own, with no comms beside them."""
    for part in ("imessage-rig/bin", "imessage-rig/lib", "regatta/hooks", "regatta/.claude-plugin"):
        shutil.copytree(MODULES / part, root / "modules" / part, ignore=shutil.ignore_patterns("__pycache__"))
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin" / "marketplace.json").write_text("{}")
    return root / "modules" / "imessage-rig" / "bin" / "imessage-rig"


def refused_all(rig: Rig, tool: Path, why: str = "comms does not load", line: str = "FAIL  the comms book: ") -> tuple[bool, bool]:
    """(every verb but check refuses and leaves the list, check fails and says why)."""
    rows = rig.every_verb(tool)
    return (all(code == 2 and not out and why in err and left == rig.first for _, code, out, err, left in rows[2:]),
            all(code == 1 and line in out and why in out for _, code, out, _, _ in rows[:2]))


def comms_cases(rig: Rig, root: Path, keys: list[str]) -> None:
    here = rig.every_verb(suite.TOOL)
    suite.check("the verbs run with comms loaded", [row[1] for row in here],
                [0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 2, 0, 0, 2, 2, 0])
    owed = "owed  the shared list is not on the book: comms migrate --rig imessage --check"
    suite.check("check names the move, where comms is there to make it", [owed in row[2] for row in here[:2]], [True] * 2)
    here = [(verb, code, out.replace(owed + "\n", "").replace(', "%s"' % owed, ""), *rest) for verb, code, out, *rest in here]
    tool = alone(root / "alone")
    suite.check("no comms and no memory: every verb as it is with comms", rig.every_verb(tool), here)

    memory = rig.config / "comms" / "on-book.json"
    memory.parent.mkdir()
    for label, text in (("no iMessage list", '{"v": 1, "telegram": ["public"]}'),
                        ("an empty one", '{"v": 1, "imessage": []}')):
        memory.write_text(text)
        suite.check("no comms, a memory with %s: as without one" % label, rig.every_verb(tool), here)
    listed = '{"v": 1, "imessage": ["public"]}'
    for label, text in (("that names a list", listed), ("that is torn", '{"v": 1,'), ("of another version", '{"v": 2}'),
                        ("with a list that is none", '{"v": 1, "imessage": "public"}'),
                        ("with a broken Telegram row", '{"v": 1, "telegram": [1]}')):
        memory.write_text(text)
        suite.check("no comms, a memory %s: refused, and check says so" % label,
                    refused_all(rig, tool, line="failing closed (it is not installed here)"), (True, True))
    memory.write_text(listed)
    suite.check("comms loaded, a list seen on the book and the book gone: refused, never the old list",
                refused_all(rig, suite.TOOL, "this list is on the book", "FAIL  the shared list on the comms book: "), (True, True))

    peer = root / "alone" / "modules" / "comms"
    (peer / ".claude-plugin").mkdir(parents=True)
    (peer / ".claude-plugin" / "plugin.json").write_text("{}")
    (peer / "lib").mkdir()
    for label, text, cause in (("that raises", "raise RuntimeError('no')\n", "it raises RuntimeError as it loads"),
                               ("too old to make a key", "API = 1\n", "its version is not one this rig reads")):
        (peer / "lib" / "commslib.py").write_text(text)
        memory.write_text(listed)
        suite.check("a comms %s, with a memory: refused" % label, refused_all(rig, tool, line="(%s)" % cause), (True, True))
        memory.unlink()
        rows = rig.every_verb(tool)
        suite.check("a comms %s, no memory: every verb but check as without one" % label,
                    [r for r in rows if not r[0].startswith("check")], [r for r in here if not r[0].startswith("check")])
        # `ideas` needs its sign-offs, so `check` fails for that alone.
        suite.check("a comms %s, no memory: check fails for the ideas' sign-offs alone" % label,
                    [(r[2].count("FAIL"), "FAIL  the ideas inbox: comms' sign-offs do not read (%s)" % cause in r[2])
                     for r in rows if r[0].startswith("check")], [(1, True)] * 2)
    shutil.rmtree(peer)

    memory.symlink_to(root / "nowhere")
    suite.check("a memory that is a dangling link: refused", refused_all(rig, tool), (True, True))
    memory.unlink()
    memory.parent.rmdir()
    memory.parent.symlink_to(root / "nowhere")
    suite.check("a memory's folder that is a dangling link: refused", refused_all(rig, tool), (True, True))
    memory.parent.unlink()
    memory.parent.write_text("")
    suite.check("a memory's folder that is a file: refused", refused_all(rig, tool), (True, True))
    memory.parent.unlink()
    parts = {p for k in keys for p in (k, k.rsplit(":", 1)[1])}
    suite.check("no output holds a key", [p for p in parts if p in rig.said], [])
    suite.check("no list holds a person's key", "person:v1:" in "".join(row[4] for row in here), False)


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="imessage-keys-")).resolve()
    try:
        rig = Rig(root)
        keys = key_cases(rig)
        torn_cases(rig, root / "books" / "AddressBook-v22.abcddb")
        comms_cases(rig, root, keys)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    return 1 if suite.failed else 0


if __name__ == "__main__":
    sys.exit(main())

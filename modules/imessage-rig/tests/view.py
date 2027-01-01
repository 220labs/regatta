#!/usr/bin/env python3
"""imessage-rig's view: who sees which chat with each list old or on comms' contact book, through the real tool.

The books are written by hand, to hold shapes no verb writes. Synthetic stores, registry and checkouts
under one scratch root; no network, no app, no real store."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterator, Optional

import imessage as suite

SAM_MAIL = "sam" + suite.AT + suite.DOMAIN  # a second address on Sam's card
JANE_MAIL = "jane" + suite.AT + suite.DOMAIN  # and on Jane's
CALLERS = ("open", "acme", "beta", "mixed", "both")
NAMED = (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16, 17, 18, 19, 20, 61, 62, 63, 64, 65)
SAM, SAM_ADDRESS, SAM_SMS, HARBOUR_1, HARBOUR_2 = 4, 61, 63, 64, 65
VERBS = (("chats",), ("chats", "--unlisted"), ("read", "--chat", "#2"), ("read", "--chat", "self"), ("allow", "#9"),
         ("disallow", "#2"))
Row = dict[str, Any]
Seen = Optional[dict[int, str]]


def person_key(handle: str) -> str:
    return "person:v1:" + hashlib.sha256(handle.encode("utf-8")).hexdigest()


def group_key(ident: str) -> str:
    return "group:" + suite.digest12(ident)


def old(name: str, scope: str, ident: str = "") -> Row:
    return {"name": name, "kind": "group" if ident else "person", "scope": scope,
            **({"id": suite.digest12(ident)} if ident else {})}


def contact(name: str, scope: str, handle: object, **more: Any) -> Row:
    kind = "group" if str(handle).startswith("group:") else "person"
    return {"name": name, "kind": kind, "scopes": [scope], "handles": {"imessage": handle}, **more}


OLD = {"public": [old("Jane Example", "public"), old("Climbing", "public", "grp_climbing"), old("Both Listed", "public")],
       "acme": [old("Sam Sample", "acme"), old("Acme launch", "acme", "grp_acme"), old("Both Listed", "acme")],
       "beta": [old("Beta sync", "beta", "grp_beta")]}
BOOK = {"public": [contact("Jane Example", "public", person_key(suite.JANE_PHONE)),
                   contact("Climbing", "public", group_key("grp_climbing")),
                   contact("Both Listed", "public", person_key(suite.BOTH_PHONE))],
        "acme": [contact("Sam Sample", "acme", person_key(suite.SAM_PHONE)),
                 contact("Acme launch", "acme", group_key("grp_acme")),
                 contact("Both Listed", "acme", person_key(suite.BOTH_PHONE))],
        "beta": [contact("Beta sync", "beta", group_key("grp_beta"))]}
ACCOUNT = {"id": "messages", "rig": "imessage", "scopes": ["public"]}


class World:
    """One host: a store, a registry with an open and two confidential scopes, and the lists as last put."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.said: list[str] = []
        self.tool = [sys.executable, str(suite.TOOL)]
        self.config, home = root / "config", root / "user"
        self.repo = {name: home / "projects" / (name + "-repo") for name in ("open", "acme", "beta")}
        gitcfg = root / "gitconfig"
        gitcfg.write_text("[user]\n\tname = Test\n\temail = test%s%s\n" % (suite.AT, suite.DOMAIN))
        for repo in self.repo.values():
            suite.git_init(repo, gitcfg)
            (repo / ".regatta").mkdir(mode=0o700)
        self.registry = root / "repos.json"
        self.registry.write_text(json.dumps({"repos": {r.name: {} for r in self.repo.values()}, "scopes": {
            "venture": {"repos": ["open-repo"]}, "acme": {"repos": ["acme-repo"], "confidential": True},
            "beta": {"repos": ["beta-repo"], "confidential": True}}}))
        (home / ".claude" / "sessions").mkdir(parents=True)
        for sid, name in (("mixed", "acme"), ("both", "beta")):
            (home / ".claude" / "sessions" / (sid + ".json")).write_text(json.dumps(
                {"sessionId": sid, "cwd": str(self.repo[name]), "updatedAt": 100}))
        (root / "Messages.app").mkdir()
        (root / "inbox").mkdir()
        suite.make_stores(root / "chat.db", root / "books", time.time())
        self.add_rows()
        self.memory = self.config / "comms" / "on-book.json"
        self.old = {"public": self.config / "imessage-rig" / "config.json",
                    **{s: self.repo[s] / ".regatta" / "imessage-rig.json" for s in ("acme", "beta")}}
        self.book = {"public": self.config / "comms" / "book.json",
                     **{s: self.repo[s] / ".regatta" / "comms.json" for s in ("acme", "beta")}}
        for path in (self.old["public"], self.book["public"]):
            path.parent.mkdir(parents=True)
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "TZ": "UTC", "PYTHONUTF8": "1", "CLAUDE_CODE_SESSION_ATTENDED": "1",
                    "PYTHONPYCACHEPREFIX": str(root / "pycache"), "REGATTA_CONFIG": str(self.config), "GIT_CONFIG_GLOBAL": str(gitcfg),
                    "REGATTA_STATE": str(root / "state"), "CLAUDE_REPOS_JSON": str(self.registry),
                    "IMESSAGE_RIG_DB": str(root / "chat.db"), "IMESSAGE_RIG_BOOKS": str(root / "books"),
                    "IMESSAGE_RIG_APP": str(root / "Messages.app")}

    def add_rows(self) -> None:
        with sqlite3.connect(self.root / "chat.db") as c:
            for rowid, handle in ((SAM_ADDRESS, SAM_MAIL), (62, JANE_MAIL), (SAM_SMS, suite.SAM_PHONE)):
                c.execute("insert into chat values (?, ?, 45, ?, null, 'SMS')", (rowid, "any;-;%d" % rowid, handle))
                c.execute("insert into handle values (?, ?)", (rowid, handle))
                c.execute("insert into chat_handle_join values (?, ?)", (rowid, rowid))
            for rowid in (HARBOUR_1, HARBOUR_2):
                c.execute("insert into chat values (?, ?, 43, ?, 'Harbour', 'iMessage')",
                          (rowid, "any;+;%d" % rowid, "grp_harbour_%d" % rowid))
        c.close()
        with sqlite3.connect(self.root / "books" / "AddressBook-v22.abcddb") as b:
            b.executemany("insert into ZABCDEMAILADDRESS values (?, ?)", [(2, SAM_MAIL), (1, JANE_MAIL)])
        b.close()

    def put_old(self, unit: str, rows: list[Row]) -> None:
        self.old[unit].write_text(json.dumps(
            {"chats": rows, "ideas": {"inbox": str(self.root / "inbox")}} if unit == "public" else {"scope": unit, "chats": rows}))

    def put_book(self, unit: str, rows: list[Row], accounts: tuple[Row, ...] = (ACCOUNT,)) -> None:
        self.book[unit].write_text(json.dumps({
            "v": 1, "contacts": rows, "accounts": list(accounts) if unit == "public" else [],
            "switched": {"imessage": {"v": 1, "source": "book"}}, **({} if unit == "public" else {"scope": unit})}))
        self.book[unit].chmod(0o600)

    def put(self, *on_book: str) -> None:
        """Every list afresh on a host that never switched: those named on the book, whose old file is then torn."""
        self.memory.unlink(missing_ok=True)
        for unit in OLD:
            self.book[unit].unlink(missing_ok=True)
            self.put_old(unit, OLD[unit])
            if unit in on_book:
                self.put_book(unit, BOOK[unit])
                self.old[unit].write_text('{"chats": "torn"}')

    def run(self, caller: str, *args: str, **more: str) -> tuple[int, str, str]:
        env = {**self.env, **({"CLAUDE_CODE_SESSION_ID": caller} if caller in ("mixed", "both") else {}), **more}
        cwd = self.repo[{"mixed": "open", "both": "acme"}.get(caller, caller)]
        r = subprocess.run([*self.tool, *args], capture_output=True, encoding="utf-8", env=env,
                           cwd=cwd, timeout=60, stdin=subprocess.DEVNULL)
        self.said.append(r.stdout + r.stderr)  # a list: `each` runs this on several threads
        return r.returncode, r.stdout, r.stderr

    def seen(self, caller: str) -> Seen:
        """{#N: tier} of each named chat this caller is shown; None where a verb refuses."""
        listed, unlisted = self.run(caller, "chats", "--json", "--limit", "99"), self.run(caller, "chats", "--unlisted", "--json")
        if listed[0] or unlisted[0]:
            return None
        return {**{c["id"]: c["scope"] for c in json.loads(listed[1]) if c["id"] != 1},
                **{c["id"]: "unlisted" for c in json.loads(unlisted[1])["chats"]}}

    def all_seen(self) -> dict[str, Seen]:
        with ThreadPoolExecutor(4) as pool:
            return dict(zip(CALLERS, pool.map(self.seen, CALLERS)))

    def each(self, asks: list[tuple[str, ...]]) -> list[tuple[int, str, str]]:
        """`run` for each (caller, verb, ...), side by side: for verbs that write no list."""
        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(lambda ask: self.run(*ask), asks))


def expect(public: tuple[int, ...] = (), own: tuple[int, ...] = (), hidden: tuple[int, ...] = ()) -> dict[int, str]:
    return {n: "own" if n in own else "public" if n in public else "unlisted" for n in NAMED if n not in hidden}


def mix_cases(w: World) -> None:
    """Every caller, with public and acme each old or on the book. beta stays old, and lists one group."""
    sams, acmes = (SAM, SAM_SMS), (SAM, SAM_SMS, 5, 8)
    for on_book in ((), ("acme",), ("public",), ("public", "acme")):
        w.put(*on_book)
        public = (2, 3) if "public" in on_book else (2, 62, 3)  # by key a second address is not listed with the first
        own = acmes if "acme" in on_book else (*acmes, SAM_ADDRESS)
        outside = expect(public, hidden=(*acmes, SAM_ADDRESS, 7))
        beta = expect(public, own=(7,), hidden=(*acmes, SAM_ADDRESS))
        if on_book == ("public",):  # acme's old entries of people have no id: nothing is open outside
            outside = beta = {}
        want = {"open": outside, "mixed": outside, "both": outside, "beta": beta, "acme": expect(public, own, hidden=(7,))}
        label = "on the book: %s" % (", ".join(on_book) or "nothing")
        got = w.all_seen()
        for caller in CALLERS:
            suite.check("%s; what %s sees" % (label, caller), got[caller], want[caller])
        for caller in ("open", "beta", "mixed"):
            miss, *asked = w.each([(caller, "read", "--chat", ref) for ref in (
                "#999", "#%d" % SAM, "#%d" % SAM_ADDRESS, "#5", "#8")])
            suite.check("%s; a chat acme lists reads as missing to %s by number" % (label, caller),
                        [(rc, out, re.sub(r"#\d+", "#999", err)) for rc, out, err in asked], [miss] * 4)
            miss, *asked = w.each([(caller, "read", "--chat", name) for name in (
                "Sam Nobody", "Sam Sample", "Acme launch", "sam sample")])
            suite.check("%s; and by name" % label, [(rc, out, re.sub("'.*'", "'Sam Nobody'", err)) for rc, out, err in asked],
                        [miss] * 3)
        suite.check("%s; the chat with yourself stays open to all" % label,
                    [r[0] for r in w.each([(caller, "read", "--chat", "self") for caller in CALLERS])], [0] * 5)
        mine, (rc, _, err), other = w.each([("acme", "read", "--chat", ref) for ref in ("#5", "Sam Sample", "#9")])
        suite.check("%s; acme reads its own chat" % label, mine[0], 0)
        suite.check("%s; one name on an iMessage and an SMS row refuses with both numbers" % label,
                    (rc, all("#%d" % n in err for n in sams)), (2, True))
        suite.check("%s; an unlisted chat is not listed" % label, (other[0], "is not listed" in other[2]), (2, True))


def key_cases(w: World) -> None:
    """What a scope's entries on the book hide, and what a public one there grants."""
    w.put("public", "acme")
    harbour = {n: contact("Harbour", "acme", group_key("grp_harbour_%d" % n)) for n in (HARBOUR_1, HARBOUR_2)}
    w.put_book("acme", [harbour[HARBOUR_1], {**harbour[HARBOUR_2], "name": "Harbour (2)"}])
    suite.check("two groups of one title, both listed: both hidden", set(NAMED) - set(w.seen("open") or ()),
                {7, HARBOUR_1, HARBOUR_2})
    w.put_book("acme", [harbour[HARBOUR_2]])
    suite.check("one entry gone: the other stays hidden", set(NAMED) - set(w.seen("open") or ()), {7, HARBOUR_2})
    w.put_book("acme", [contact("Sam Sample", "acme", person_key(SAM_MAIL))])
    suite.check("a second address listed hides the card's number, and grants itself alone",
                (set(NAMED) - set(w.seen("open") or ()), (w.seen("acme") or {}).get(SAM), (w.seen("acme") or {}).get(SAM_ADDRESS)),
                ({7, SAM, SAM_ADDRESS, SAM_SMS}, "unlisted", "own"))
    w.put_book("acme", [contact("Sam Sample", "acme", person_key("+1" + "5550009999"))])
    suite.check("a listed key with no chat in the store hides no namesake", set(NAMED) - set(w.seen("open") or ()), {7})

    acme_group = contact("Acme launch", "acme", group_key("grp_acme"))
    for label, row in (("a typed name", contact("Sam Sample", "acme", "Sam Sample")),
                       ("a typed number", contact("Sam Sample", "acme", suite.SAM_PHONE)),
                       ("another case of the channel", {**contact("Sam Sample", "acme", ""), "handles": {"iMessage": "Sam"}})):
        w.put_book("acme", [acme_group, row])
        suite.check("a keyless entry of acme's closes iMessage outside, not inside: " + label,
                    (w.seen("open"), w.seen("beta"), w.seen("acme")), ({}, {}, expect((2, 3, 8), (5,), (7,))))
    w.put("public", "acme")
    w.put_book("public", [contact("Jane Example", "public", "Jane Example"), *BOOK["public"][1:]])
    suite.check("a keyless public entry grants nothing, and the rest works", w.seen("open"),
                expect((3,), hidden=(SAM, SAM_SMS, SAM_ADDRESS, 5, 7, 8)))
    w.put_book("public", [*BOOK["public"], contact("Yara Example", "venture", person_key(suite.YARA_PHONE)),
                          {**contact("Nat", "public", person_key(suite.NAT8_HANDLE)), "scopes": ["public", "acme"]},
                          {**contact("Nine", "public", person_key(suite.NAT9_HANDLE)), "scopes": ["acme", "beta"]}])
    got = w.all_seen()
    suite.check("an open scope's shared contact lists the chat for every caller", [(s or {}).get(6) for s in got.values()],
                ["public"] * 5)
    suite.check("a shared contact naming acme hides from everyone else, and grants acme nothing",
                [(s or {}).get(10) for s in got.values()], [None, "unlisted", None, None, None])
    suite.check("a shared contact naming two scopes hides from both", [(s or {}).get(11) for s in got.values()], [None] * 5)
    mail = contact("Jane Example", "public", person_key(suite.JANE_PHONE))
    mail["handles"]["mail"] = JANE_MAIL
    w.put_book("public", [mail, BOOK["public"][1]])
    w.put_book("acme", [{"name": "Jane at work", "kind": "person", "scopes": ["acme"], "handles": {"mail": JANE_MAIL}}])
    suite.check("a shared contact whose mail acme's book lists too is closed: its chat is unlisted",
                (w.seen("open") or {}).get(2), "unlisted")


def old_list_cases(w: World) -> None:
    """A scope still on its old list, with public on the book: by a group's id, or closed outside."""
    w.put("public")
    w.put_old("acme", [OLD["acme"][1], {**old("Harbour", "elsewhere", "grp_harbour_%d" % HARBOUR_1)}])
    suite.check("old groups hide by id alone, a malformed entry of one too", w.seen("open"),
                expect((2, 3, 8), hidden=(5, 7, HARBOUR_1)))
    for label, row in (("a group with no id", {"name": "Harbour", "kind": "group", "scope": "acme"}),
                       ("an id with no kind", {"name": "Harbour", "id": suite.digest12("x"), "scope": "acme"}),
                       ("an entry with no name", {"kind": "person", "scope": "acme"}),
                       ("a number split by a hidden mark", old("555 000\u200b 0003", "acme")), ("no object", "Sam")):
        w.put_old("acme", [OLD["acme"][1], row])  # type: ignore[list-item]
        suite.check("an old entry with no id closes iMessage outside: " + label,
                    (w.seen("open"), (w.seen("acme") or {}).get(5)), ({}, "own"))
    w.put("public")
    shutil.move(str(w.repo["beta"]), str(w.root / "away"))
    w.put_old("acme", [OLD["acme"][1]])
    suite.check("beta's checkout not here: listed public chats are read, an unlisted one is missing, discovery refuses",
                [w.run("open", *args)[0] for args in (("chats",), ("read", "--chat", "#2"), ("chats", "--unlisted"))]
                + ["no such chat" in w.run("open", "read", "--chat", "#9")[2]], [0, 0, 2, True])
    shutil.move(str(w.root / "away"), str(w.repo["beta"]))
    w.put("public")
    kept = w.registry.read_text()
    w.registry.unlink()
    suite.check("no registry: the shared book alone", (w.run("open", "chats")[0], (w.seen("open") or {}).get(4)), (0, "unlisted"))
    w.registry.write_text(kept)


def name_cases(w: World) -> None:
    w.put("public", "acme")
    w.put_book("public", [contact("Climb crew", "public", group_key("grp_climbing")),
                          contact("Locksmith", "public", person_key(suite.ANON_PHONE)),
                          contact("Harbour", "public", person_key(suite.JANE_PHONE))])
    names = {c["id"]: c["name"] for c in json.loads(w.run("open", "chats", "--json")[1])}
    suite.check("a listed chat goes by its contact's name, one with no card too", names,
                {1: "(you)", 3: "Climb crew", 14: "Locksmith", 2: "Harbour"})
    got = [w.run("open", "read", "--chat", ref)[1].split(" (")[0] for ref in ("climb crew", "Locksmith", "Harbour")]
    suite.check("read takes a contact's name before a title", got, ["== #3 Climb crew", "== #14 Locksmith", "== #2 Harbour"])
    rc, _, err = w.run("open", "read", "--chat", "Climbing")
    suite.check("a title two visible chats have refuses with both numbers", (rc, "#3" in err, "#16" in err), (2, True, True))
    w.put_book("public", [contact("Crew", "public", group_key("grp_climbing")), contact("Nat", "public", person_key(suite.NAT8_HANDLE))])
    suite.check("the title of a chat listed under another name reads it",
                w.run("open", "read", "--chat", "NatEight Card")[1].split(" (")[0], "== #10 Nat")


    w.put("public")
    w.put_old("acme", [old("Climbing", "acme", "grp_climbing")])
    w.put_book("public", [contact("Climb crew", "public", group_key("grp_climbing"))])

    def heads(*refs: str) -> list[str]:
        return [r[1].split(" (")[0] for r in w.each([("acme", "read", "--chat", ref) for ref in refs])]

    suite.check("a chat in acme's old list and the shared book goes by its contact, and answers to both",
                heads("#3", "Climbing", "Climb crew"), ["== #3 Climb crew"] * 3)
    w.put_book("acme", [contact("Rope team", "acme", group_key("grp_climbing"))])
    suite.check("with a contact of each, comms closes the shared one: acme's own name alone",
                heads("#3", "Rope team", "Climb crew"), ["== #3 Rope team"] * 2 + [""])
    w.put("public", "acme")
    w.put_book("public", [contact(name, "public", person_key(suite.JANE_PHONE)) for name in ("Jay", "Jane W")])
    suite.check("two contacts with one key: the chat goes by the first, and answers to both",
                [r[1].split(" (")[0] for r in w.each([("open", "read", "--chat", ref) for ref in ("Jay", "Jane W")])], ["== #2 Jay"] * 2)


def sender_cases(w: World) -> None:
    """Who a message in a 1:1 chat is from: the contact for the chat's own handle, and nobody for another's."""
    def sender(handle_id: int, chat: int) -> str:
        with sqlite3.connect(w.root / "chat.db") as c:
            c.execute("update message set handle_id = ?, is_from_me = 0 where ROWID = ?", (handle_id, chat))
        c.close()
        return str(json.loads(w.run("open", "read", "--chat", "#%d" % chat, "--json")[1])["messages"][0]["from"])

    jane, no_card = 2, 11
    w.put()
    suite.check("never switched: a card names the sender, and a handle on none stays hidden, as on main",
                [sender(jane, 2), sender(no_card, 2)], ["Jane Example", "(number hidden)"])
    w.put("public", "acme")
    w.put_book("public", [contact("Jay", "public", person_key(suite.JANE_PHONE)),
                          contact("Locksmith", "public", person_key(suite.ANON_PHONE))])
    suite.check("on the book the contact names the chat's own handle, on a card or on none",
                [sender(jane, 2), sender(0, 2), sender(no_card, 14)], ["Jay", "Jay", "Locksmith"])
    suite.check("and never another handle", [sender(no_card, 2), sender(jane, 14)], ["(number hidden)", "Jane Example"])


def edit_cases(w: World) -> None:
    """The old lists' edits, beside a list on the book: nothing a scope hides shows, and no wrong entry goes."""
    w.put("acme")
    w.put_book("acme", [contact("Twin", "acme", person_key(suite.TWIN_A_PHONE))])
    suite.check("inside, the other twin is a chat like any", [(w.seen("acme") or {}).get(n) for n in (17, 18)], ["own", "unlisted"])
    for caller, unit in (("open", "public"), ("beta", "beta")):
        w.put_old("public", OLD["public"])
        w.put_old(unit, [*OLD[unit], old("Twin", unit)])
        asks = [(verb, ref) for verb in (("allow",), ("disallow",), ("read", "--chat")) for ref in ("#18", "#17")]
        asks += [(verb, "Twin") for verb in (("allow",), ("read", "--chat"))]
        got = [w.run(caller, *verb, ref) for verb, ref in asks]
        suite.check("a hidden person's namesake reads as missing to %s, and tells of no twin" % caller,
                    [(rc, "no such chat" in err) for rc, _, err in got], [(2, True)] * len(got))
        suite.check("and is in no list", {17, 18} & set(w.seen(caller) or ()), set())
    harbours = {s: [old("Harbour", s, "grp_harbour_%d" % n) for n in (HARBOUR_1, HARBOUR_2)] for s in ("beta", "public")}
    w.put("public")
    w.put_old("beta", harbours["beta"])
    with saved(w):
        got = [w.run("beta", "disallow", ref) for ref in ("Harbour", "#%d" % HARBOUR_1)]
        suite.check("closed by an old entry of acme's: beta's disallow takes neither of two groups of one title",
                    [(rc, "closed to this caller" in err, "acme" in err) for rc, _, err in got], [(2, True, False)] * 2)
    w.put("acme")
    w.put_book("acme", [contact("Sam Sample", "acme", "Sam Sample")])
    w.put_old("public", harbours["public"])
    with saved(w):
        got = [w.run("open", verb, "Harbour") for verb in ("allow", "disallow")]
        suite.check("closed by a keyless entry on acme's book: nor the public list's",
                    [(rc, "closed to this caller" in err) for rc, _, err in got], [(2, True)] * 2)
    w.put("acme")
    suite.check("not closed: public's old list is edited as before",
                [w.run("open", *verb)[0] for verb in (("allow", "#9"), ("disallow", "Unlisted Friend"), ("disallow", "Climbing"))],
                [0, 0, 0])


def allow_cases(w: World) -> None:
    """`allow` on the book: the chat meant, by its key, in the caller's own list, under a free name."""
    def said(caller: str, *refs: str, **more: str) -> list[tuple[int, str]]:
        got = [w.run(caller, "allow", ref, **more) for ref in refs]
        return [(rc, (out + err).strip()) for rc, out, err in got]

    def names(caller: str) -> dict[int, str]:
        return {c["id"]: c["name"] for c in json.loads(w.run(caller, "chats", "--json", "--limit", "99")[1])}

    def titled(rowid: int, title: str) -> None:
        with sqlite3.connect(w.root / "chat.db") as c:
            c.execute("update chat set display_name = ? where ROWID = ?", (title, rowid))
        c.close()

    def handle(rowid: int, text: str) -> None:
        with sqlite3.connect(w.root / "chat.db") as c:
            c.execute("update handle set id = ? where ROWID = ?", (text, rowid))
        c.close()

    w.put("public", "acme")
    with saved(w):
        suite.check("by title, by number, then once more", said("open", "Unlisted Friend", "#9", "unlisted friend", "#6", "#%d" % HARBOUR_1),
                    [(0, "allowed Unlisted Friend (person) in public"), *[(0, "already listed in public: Unlisted Friend (person)")] * 2,
                     (0, "allowed Yara Example (person) in public"), (0, "allowed Harbour (group) in public")])
        rows = [{"kind": "person", **r} for r in json.loads(w.book["public"].read_text())["contacts"][3:]]
        suite.check("they are contacts by key, sent to on a yes", rows, [
            contact("Unlisted Friend", "public", person_key(suite.UNLISTED_MAIL), send="confirm"),
            contact("Yara Example", "public", person_key(suite.YARA_PHONE), send="confirm"),
            contact("Harbour", "public", group_key("grp_harbour_%d" % HARBOUR_1), send="confirm")])
        suite.check("and listed for every caller", [{n: (s or {}).get(n) for n in (9, 6, HARBOUR_1, HARBOUR_2)} for s in w.all_seen().values()],
                    [{9: "public", 6: "public", HARBOUR_1: "public", HARBOUR_2: "unlisted"}] * 5)
        suite.check("inside, allow writes acme's book, which hides the chat outside",
                    (said("acme", "#9", "NatEight Card", "#%d" % HARBOUR_2),
                     [[(s or {}).get(n) for n in (9, 10, HARBOUR_2)] for s in (w.seen("acme"), w.seen("open"))]),
                    ([(0, "allowed Unlisted Friend (person) in acme"), (0, "allowed NatEight Card (person) in acme"),
                      (0, "allowed Harbour (group) in acme as Harbour (2)")], [["own"] * 3, [None] * 3]))
        miss, *hidden = said("open", "#999", "#10", "#%d" % HARBOUR_2, "#4")
        suite.check("outside, a chat acme lists reads as missing", [(rc, re.sub(r"#\d+", "#999", t)) for rc, t in hidden], [miss] * 3)

    w.put("public", "acme")
    rc, text = said("open", "Harbour")[0]
    suite.check("a title two unlisted chats have refuses with both numbers", (rc, "#64" in text, "#65" in text), (2, True, True))
    suite.check("each gets its own name, and a third allow is none", said("open", "#%d" % HARBOUR_2, "Harbour", "Harbour", "Harbour (2)"),
                [(0, "allowed Harbour (group) in public"), (0, "allowed Harbour (group) in public as Harbour (2)"),
                 (0, "already listed in public: Harbour (group)"), (0, "already listed in public: Harbour (2) (group)")])
    suite.check("the names tell them apart", (names("open")[HARBOUR_1], names("open")[HARBOUR_2],
                w.run("open", "read", "--chat", "Harbour (2)")[1].split(" (group")[0]), ("Harbour (2)", "Harbour", "== #64 Harbour (2)"))
    suite.check("a title listed once and unlisted once is the unlisted one", said("open", "Climbing"),
                [(0, "allowed Climbing (group) in public as Climbing (2)")])
    suite.check("one twin by its number, and the other stays unlisted", (said("open", "#17"), (w.seen("open") or {}).get(18)),
                ([(0, "allowed Twin (person) in public")], "unlisted"))
    suite.check("a second address by its number", (said("open", "#62"), names("open")[2]),
                ([(0, "allowed Jane Example (person) in public as Jane Example (2)")], "Jane Example"))
    w.put("public", "acme")
    titled(HARBOUR_2, "HARBOUR")
    suite.check("the title as typed goes before another case of it: the second allow opens nothing",
                (said("open", "Harbour", "Harbour"), (w.seen("open") or {}).get(HARBOUR_2)),
                ([(0, "allowed Harbour (group) in public"), (0, "already listed in public: Harbour (group)")], "unlisted"))
    titled(HARBOUR_2, "Harbour @ 7")
    titled(16, "Plumber 555 000 0002")
    suite.check("a title comms refuses as a name gets one it takes; a number in one stays masked",
                (said("open", "Harbour @ 7", "Harbour @ 7", "#16"), names("open")[HARBOUR_2]),
                ([(0, "allowed Harbour @ 7 (group) in public as Group (2)"), (0, "already listed in public: Group (2) (group)"),
                  (0, "allowed Plumber (number hidden) (group) in public")], "Group (2)"))
    for title, name in (("Season 2024-25", "Group (2)"), ("Har\u2028bour", "Har bour (2)")):
        w.put("public", "acme")
        titled(HARBOUR_1, title)
        titled(HARBOUR_2, title)
        second = said("open", "#%d" % HARBOUR_1, "#%d" % HARBOUR_2)[1]
        suite.check("the name allow prints is the one chats shows and read takes, on one line",
                    (second, names("open")[HARBOUR_2].replace("\u2028", " "), w.run("open", "read", "--chat", names("open")[HARBOUR_2])[1][:6]),
                    ((0, "allowed %s (group) in public as %s" % (title.replace("\u2028", " "), name)), name, "== #65"))
    titled(HARBOUR_1, "Harbour")
    titled(HARBOUR_2, "Harbour")
    titled(16, "Climbing")

    w.put("public", "acme")
    mail = contact("Jane Example", "public", person_key(suite.JANE_PHONE))
    mail["handles"]["mail"] = JANE_MAIL
    w.put_book("public", [mail])
    w.put_book("acme", [{"name": "Jane at work", "kind": "person", "scopes": ["acme"], "handles": {"mail": JANE_MAIL}}])
    suite.check("a chat whose contact acme's book closes is not called listed: it gets a contact of its own",
                (said("open", "#2"), (w.seen("open") or {}).get(2)),
                ([(0, "allowed Jane Example (person) in public as Jane Example (2)")], "public"))

    w.put("public", "acme")
    biz = "biz desk" + suite.AT + suite.DOMAIN  # a sender on Yara's card whose handle makes no key
    with sqlite3.connect(w.root / "books" / "AddressBook-v22.abcddb") as b:
        b.execute("insert into ZABCDEMAILADDRESS values (3, ?)", (biz,))
    b.close()
    handle(4, biz)
    kept = {unit: path.read_bytes() for unit, path in w.book.items() if path.exists()}
    refused = [("open", ("#1",), {}), ("open", ("self",), {}), ("open", ("#14",), {}), ("open", ("#15",), {}), ("open", ("#13",), {}), ("open", ("#6",), {}),
               ("open", ("#9", "--scope", "own"), {}), ("acme", ("#9", "--scope", "public"), {}), ("mixed", ("#9",), {}), ("both", ("#9",), {}),
               ("open", ("#9",), {"CLAUDE_UNATTENDED": "1"}), ("open", ("#9",), {"CLAUDE_CODE_SESSION_ATTENDED": "0"})]
    got = [w.run(caller, "allow", *args, **more) for caller, args, more in refused]
    suite.check("a named chat with no key says so", "#6 has no chat identifier" in got[5][2], True)
    suite.check("yourself, an unnamed chat, a chat with no key, another list, a mixed or unattended caller: refused", [r[0] for r in got], [2] * len(refused))
    handle(4, suite.YARA_PHONE)
    suite.check("and no book was written", {unit: path.read_bytes() for unit, path in w.book.items() if path.exists()}, kept)
    w.put_book("acme", [contact("Sam Sample", "acme", "Sam Sample")])
    suite.check("closed by a keyless entry of acme's: outside nothing is listed", [(rc, "closed to this caller" in t) for rc, t in said("open", "#9")],
                [(2, True)])


def disallow_cases(w: World) -> None:
    """`disallow` on the book: one contact's key goes, from the caller's own list, its chat in the store or not."""
    def said(caller: str, *refs: str) -> list[tuple[int, str]]:
        got = [w.run(caller, "disallow", ref) for ref in refs]
        return [(rc, (out + err).strip()) for rc, out, err in got]

    def held(unit: str) -> list[str]:
        return [r["name"] for r in json.loads(w.book[unit].read_text())["contacts"] if "imessage" in r["handles"]]

    def change(sql: str, *values: object) -> None:
        with sqlite3.connect(w.root / "chat.db") as c:
            c.execute(sql, values)
        c.close()

    def gone(rowid: int) -> None:
        for sql in ("chat_message_join where chat_id", "chat_handle_join where chat_id", "chat where ROWID"):
            change("delete from %s = ?" % sql, rowid)

    def missing(caller: str, *refs: str) -> bool:
        """Whether each reads byte for byte as a chat no one has."""
        got = [(rc, text.replace(repr(ref), "REF")) for ref, (rc, text) in zip(refs, said(caller, *refs))]
        return set(got) == {(2, "imessage-rig: no such chat REF — `imessage-rig chats` lists them")}

    harbours = {unit: [contact(name, unit, group_key("grp_harbour_%d" % n)) for name, n in (("Harbour", HARBOUR_1), ("Harbour (2)", HARBOUR_2))]
                for unit in ("public", "acme")}
    w.put("public", "acme")
    with saved(w):
        suite.check("by a contact's name in any case, by number, and one acme lists too", said("open", "jane example", "#3", "both listed", "Nobody"), [
            (0, "disallowed Jane Example (person) from public"), (0, "disallowed Climbing (group) from public"),
            (0, "disallowed Both Listed (person) from public"),
            (2, "imessage-rig: no such chat 'Nobody' — `imessage-rig chats` lists them")])
        suite.check("they are unlisted, and nothing else went", ({n: (w.seen("open") or {}).get(n) for n in (2, 3)}, held("public")),
                    ({2: "unlisted", 3: "unlisted"}, []))
        suite.check("one name on an iMessage and an SMS row is one contact", said("acme", "Sam Sample"), [(0, "disallowed Sam Sample (person) from acme")])
        suite.check("once acme lets go, the chat shows outside again", [(w.seen("open") or {}).get(n) for n in (SAM, SAM_SMS, 5)], ["unlisted", "unlisted", None])

    for away in (False, True):
        state = "its chat %s the store" % ("gone from" if away else "in")
        w.put("public", "acme")
        w.put_book("acme", harbours["acme"])
        store = (w.root / "chat.db").read_bytes()
        if away:
            gone(HARBOUR_1)
            suite.check("the store has one Harbour left", [n for n in (w.seen("acme") or {}) if n in (HARBOUR_1, HARBOUR_2)], [HARBOUR_2])
        suite.check("one of two groups of one title, %s: only the named contact goes" % state, (said("acme", "Harbour"), held("acme")),
                    ([(0, "disallowed Harbour (group) from acme")], ["Harbour (2)"]))
        suite.check("and the other stays hidden outside: " + state,
                    [(w.seen("open") or {}).get(n) for n in (HARBOUR_1, HARBOUR_2)], [None if away else "unlisted", None])
        if away:
            w.put_book("acme", harbours["acme"][1:])
            w.put_book("public", harbours["public"][:1])
            suite.check("a shared contact whose chat is gone goes by its name", (said("open", "Harbour"), held("public")),
                        ([(0, "disallowed Harbour (group) from public")], []))
            (w.root / "chat.db").write_bytes(store)
        else:
            rc, text = said("acme", "Harbour")[0]
            suite.check("a second time, the title two chats have refuses with both numbers",
                        (rc, "#64" in text, "#65" in text, held("acme")), (2, True, True, ["Harbour (2)"]))

    w.put("public", "acme")
    w.put_book("public", harbours["public"])
    w.put_book("acme", harbours["acme"][:1])
    suite.check("a contact whose chat acme lists goes by its name, never the one listed whose chat has that title",
                (said("open", "Harbour"), held("public")), ([(0, "disallowed Harbour (group) from public")], ["Harbour (2)"]))
    w.put_book("public", [contact("Jane Example", "public", "Jane Example"), contact("Jay", "public", person_key(suite.JANE_PHONE))])
    suite.check("nor does one with no key give way to a title", ([(rc, "lists no chat" in t) for rc, t in said("open", "Jane Example")], held("public")),
                ([(2, True)], ["Jane Example", "Jay"]))
    for dead in ("Jane Example", "JANE EXAMPLE"):
        w.put_book("public", [contact(dead, "public", suite.JANE_PHONE), contact("jane example", "public", person_key(suite.JANE_PHONE))])
        suite.check("one that lists a chat goes before a closed one of its name, " + dead, (said("open", "Jane Example"), len(held("public"))),
                    ([(0, "disallowed jane example (person) from public")], 1))
    for label, key, scope in (("a scope's", person_key(suite.JANE_PHONE), "acme"), ("one of a chat a scope hides", person_key(suite.SAM_PHONE), "public"),
                              ("one of a chat not in the store", person_key("+1" + "5550009999"), "public")):
        w.put("public", "acme")
        w.put_book("public", [contact("Jay", "public", key), contact("Secret Deal", scope, key)])
        suite.check("another contact of the key is not named: " + label, said("open", "Jay"), [(0, "disallowed Jay (person) from public")])

    w.put("public", "acme")
    four = [contact("Port", "public", group_key("grp_harbour_64")), contact("Pier", "public", group_key("grp_harbour_65")),
            contact("Season 2024-25 (2)", "public", group_key("grp_climbing")), contact("Season 2024-25 (3)", "public", person_key(suite.JANE_PHONE))]
    w.put_book("public", four)
    for n in (2, 3):
        change("update chat set display_name = ? where ROWID = ?", "Dock 555 000 000%d" % n, 62 + n)
    shown = {c["id"]: c["name"] for c in json.loads(w.run("open", "chats", "--json")[1])}
    kept = w.book["public"].read_bytes()
    got = said("open", "Dock (number hidden)", shown[3])
    suite.check("titles, or contacts' names, alike once masked: the typed one refuses, and nothing goes",
                ([rc for rc, _ in got], "#64, #65" in got[0][1], "name one by its chat's id" in got[1][1], w.book["public"].read_bytes() == kept),
                ([2, 2], True, True, True))
    w.put_book("public", [contact("Dock (number hidden)", "public", group_key("grp_harbour_64")), contact("Season 2024-25 (3)", "public", person_key(suite.JANE_PHONE))])
    kept = w.book["public"].read_bytes()
    suite.check("a typed number is not masked: another number's contact, shown alike, never goes for it",
                (missing("open", "Dock 555 000 0003", "dock 555  000 0003", "Season 2024-25 (2)"), w.book["public"].read_bytes() == kept), (True, True))
    w.put_book("public", four)
    suite.check("each by its number", (said("open", "#65", "#3"), held("public")), (
        [(0, "disallowed Pier (group) from public"), (0, "disallowed %s (group) from public" % shown[3])], ["Port", "Season 2024-25 (3)"]))
    for n, title in ((HARBOUR_1, "Book Club"), (HARBOUR_2, "Book  Club")):
        change("update chat set display_name = ? where ROWID = ?", title, n)
    w.put_book("acme", [contact("Book Club", "acme", group_key("grp_harbour_64")), contact("Book  Club", "acme", group_key("grp_harbour_65"))])
    suite.check("a title that differs in its spaces alone is another chat: a second time, its neighbour stays, and hidden", (
        said("acme", "Book  Club", "Book  Club"), held("acme"), (w.seen("open") or {}).get(HARBOUR_1)), (
        [(0, "disallowed Book  Club (group) from acme"), (2, "imessage-rig: Book  Club (#65) is not listed in acme")], ["Book Club"], None))
    for n in (HARBOUR_1, HARBOUR_2):
        change("update chat set display_name = 'Harbour' where ROWID = ?", n)

    w.put("public", "acme")
    mail = contact("Jane Example", "public", person_key(suite.JANE_PHONE))
    mail["handles"]["mail"] = JANE_MAIL
    w.put_book("public", [mail, contact("Jay", "public", person_key(suite.JANE_PHONE)), contact("Crew", "public", group_key("grp_climbing"))])
    rc, text = said("open", "#2")[0]
    suite.check("a chat two contacts list: by number it names both and takes neither", (rc, "(Jane Example, Jay)" in text, held("public")),
                (2, True, ["Jane Example", "Jay", "Crew"]))
    suite.check("by name one goes, and the line says the chat is listed still; its mail stays",
                (said("open", "Jane Example"), (w.seen("open") or {}).get(2), json.loads(w.book["public"].read_text())["contacts"][0]["handles"]),
                ([(0, "disallowed Jane Example (person) from public; the same chat is still on that list as Jay")], "public", {"mail": JANE_MAIL}))
    suite.check("then its number finds the other", (said("open", "#2"), held("public")), ([(0, "disallowed Jay (person) from public")], ["Crew"]))
    suite.check("a scope lets no shared or unlisted chat go", said("acme", "Crew", "#9"), [
        (2, "imessage-rig: Crew (#3) is not listed in acme"), (2, "imessage-rig: Unlisted Friend (#9) is not listed in acme")])
    mail["handles"] = {"imessage": person_key(suite.JANE_PHONE), "mail": JANE_MAIL}
    w.put_book("public", [mail])
    w.put_book("acme", [{**contact("Pat", "acme", ""), "handles": {"mail": JANE_MAIL}}])
    suite.check("one closed by a scope's book through its mail goes by its chat's number too, which shows as unlisted",
                ((w.seen("open") or {}).get(2), said("open", "#2"), held("public")), ("unlisted", [(0, "disallowed Jane Example (person) from public")], []))

    w.put("public", "acme")
    w.put_book("public", [*BOOK["public"], contact("Samuel", "public", person_key(SAM_MAIL))])
    before = {unit: path.read_bytes() for unit, path in w.book.items() if path.exists()}
    suite.check("another scope's entry answers as a missing name, its number, name and title",
                [missing(caller, "Sam Sample", "Acme launch", "#%d" % SAM, "#5", "#%d" % SAM_ADDRESS) for caller in ("open", "beta")], [True] * 2)
    refused = [w.run(caller, "disallow", *args, **more) for caller, args, more in (
        ("open", ("#1",), {}), ("open", ("self",), {}), ("open", ("#2", "--scope", "own"), {}), ("acme", ("#5", "--scope", "public"), {}),
        ("mixed", ("#2",), {}), ("both", ("#2",), {}), ("open", ("#2",), {"CLAUDE_UNATTENDED": "1"}), ("open", ("#2",), {"CLAUDE_CODE_SESSION_ATTENDED": "0"}))]
    suite.check("yourself, another list, a mixed or an unattended caller: refused", [r[0] for r in refused], [2] * 8)
    suite.check("and no book was written", {unit: path.read_bytes() for unit, path in w.book.items() if path.exists()}, before)
    suite.check("a shared contact whose chat a scope hides goes as one whose chat is gone", said("open", "Samuel"), [(0, "disallowed Samuel (person) from public")])
    w.put_book("acme", [contact("Sam Sample", "acme", "Sam Sample")])
    suite.check("closed by a keyless entry of acme's: a contact's name still goes, and nothing else can be told",
                (said("open", "Jane Example"), [(rc, "closed to this caller" in t) for rc, t in said("open", "#3", "Jane Example")], held("public")),
                ([(0, "disallowed Jane Example (person) from public")], [(2, True)] * 2, ["Climbing", "Both Listed"]))


@contextlib.contextmanager
def saved(w: World) -> Iterator[dict[str, str]]:
    before = {unit: path.read_text() for unit, path in w.old.items()}
    yield before
    suite.check("no old list was written", {unit: path.read_text() for unit, path in w.old.items()}, before)


def refusal_cases(w: World) -> None:
    def refused(label: str, *callers: str) -> None:
        got = w.each([(caller, *verb) for caller in callers for verb in (*VERBS, ("check",))])
        suite.check(label + ": every verb but check refuses, and check fails", [r[0] for r in got],
                    ([2] * len(VERBS) + [1]) * len(callers))

    closed = {**ACCOUNT, "scopes": ["nowhere"]}
    for label, accounts in (("no account", ()), ("a closed account", (closed,)), ("an open scope's account", ({**ACCOUNT, "scopes": ["venture"]},)),
                            ("two accounts", (ACCOUNT, {**ACCOUNT, "id": "second"}))):
        w.put("public", "acme")
        for unit in OLD:
            w.put_old(unit, OLD[unit])  # as they read, `check` fails for the account alone
        w.put_book("public", BOOK["public"], accounts)
        with saved(w):
            refused("public on the book with " + label, "open", "acme")
        suite.check("and check says why: " + label, "FAIL  the shared list on the comms book: the book holds " in
                    w.run("open", "check")[1], True)
    for unit, callers in (("public", ("open", "acme")), ("acme", ("open", "acme", "beta"))):
        for label, text in (("torn", "{"), ("gone", None)):
            w.put(unit)
            w.put_old(unit, OLD[unit])  # its old list reads, and must not come back
            w.run("open", "chats")
            w.book[unit].unlink() if text is None else w.book[unit].write_text(text)
            refused("%s's book %s after the switch" % (unit, label), *callers)
    out = {caller: "".join(w.run(caller, "chats")[1:]) + w.run(caller, "check")[1] for caller in ("open", "acme")}
    suite.check("from outside no word names the scope whose book is lost; from inside it does",
                ("acme" in out["open"], "scope acme" in out["acme"]), (False, True))
    w.put("public")
    w.put_old("acme", [])
    w.book["beta"].write_text("{")
    refused("public on the book, and a scope's book that does not read", "open")

    w.put("public")
    rc, _, err = w.run("acme", "allow", "#9")
    suite.check("an old list beside a public one on the book takes no new entry", (rc, "comms migrate --rig imessage" in err), (2, True))
    suite.check("and still lets one go", (w.run("acme", "disallow", "#5")[0], len(json.loads(w.old["acme"].read_text())["chats"])), (0, 2))


def never_switched_cases(w: World) -> None:
    """A book file that does not read, on a host where no list was ever on the book."""
    def every() -> list[tuple[int, str, str]]:
        return w.each([(caller, *verb) for caller in ("open", "acme") for verb in (*VERBS[:4], ("read", "--chat", "#5"))])

    w.put()
    before, check = every(), {caller: w.run(caller, "check") for caller in ("open", "acme")}
    for unit, line in (("acme", {"open": "owed  confidential scope lists: 1 with a comms book, or this host's memory of it, that does not read",
                                 "acme": "owed  scope acme list on the comms book: the book file does not read"}),
                       ("public", dict.fromkeys(("open", "acme"), "owed  the shared list on the comms book: the book file"))):
        w.put()
        w.book[unit].write_text("{")
        suite.check("%s's book torn, never switched: no verb changes" % unit, every(), before)
        for caller, (rc, out, _) in check.items():
            now = w.run(caller, "check")
            more = [x for x in now[1].splitlines() if x not in out.splitlines()]
            suite.check("and check adds one owed line, its exit kept, to " + caller, (now[0], len(more), more[0].startswith(line[caller])),
                        (rc, 1, True))
        suite.check("and nothing is remembered", w.memory.exists(), False)


def report(w: World, caller: str, **more: str) -> tuple[int, list[str]]:
    """(exit, what `check` says of the lists): the lines after the registry's, without the send counts."""
    rc, out, _ = w.run(caller, "check", **more)
    lines = out.splitlines()
    start = next(i for i, line in enumerate(lines) if " the registry: " in line)
    return rc, [line for line in lines[start + 1:] if not line.startswith("ok    sends ")]


MOVE = "comms migrate --rig imessage --check"
CLOSED = "FAIL  iMessage is closed to this caller, all but the chat with yourself: a list here that hides chats holds an entry with no key"
LACKS = "ok    the old shared list: not in use; %d of its entries name a chat the book lacks, taken off there or never moved from this Mac: `imessage-rig allow` lists one still wanted"
SHARED, ACME, OTHERS = "the shared list on the comms book: ", "scope acme list on the comms book: ", "confidential scope lists on the comms book: "


def check_owed_cases(w: World) -> None:
    """`check` before the switch: one owed line, for the caller's own list, and main's lines and exits."""
    w.put()
    first = "; 2 confidential scope lists here move first, each from inside its scope"
    owed = {"open": "owed  the shared list is not on the book: %s%s" % (MOVE, first), "acme": "owed  scope acme list is not on the book: " + MOVE}
    got = {caller: report(w, caller) for caller in ("open", "acme", "mixed")}
    suite.check("never switched: main's lines, then one owed line for the caller's own list", got, {
        "open": (0, ["ok    the shared list: 3 entries", "ok    confidential scope lists: 2 checked", owed["open"]]),
        "acme": (0, ["ok    the shared list: 3 entries", "ok    scope acme list: 3 entries", "ok    confidential scope lists: 1 checked", owed["acme"]]),
        "mixed": (0, ["ok    the shared list: 3 entries", "ok    confidential scope lists: 2 checked"])})
    for unit in ("acme", "beta"):
        w.put_old(unit, [])
    suite.check("no scope here has an entry: the shared list may go", report(w, "open")[1][-1], owed["open"].replace(first, ""))
    w.old["public"].write_text(json.dumps({"ideas": {"inbox": str(w.root / "inbox")}}))
    suite.check("a config with no list yet is an empty one, as comms has it", report(w, "open"), (0, [
        "ok    the shared list: 0 entries", "ok    confidential scope lists: 2 checked", owed["open"].replace(first, "")]))
    w.old["public"].unlink()
    suite.check("no config: nothing to move", [x for x in report(w, "open")[1] if x.startswith("owed")], [])
    w.old["acme"].unlink()
    suite.check("a scope with no old list has none to move", report(w, "acme")[1][-1], "ok    confidential scope lists: 1 checked")
    for unit, caller, label in (("public", "open", "the shared list"), ("acme", "acme", "scope acme list")):
        w.put()
        w.old[unit].write_text('{"chats": "torn"}')
        rc, lines = report(w, caller)
        suite.check("a broken old list in force is to be repaired: " + unit, (rc, any(line.startswith("FAIL  %s: " % label) for line in lines),
                    [line.split(MOVE)[0] for line in lines if "not on the book" in line]), (1, True, ["owed  %s is not on the book: repair it, then " % label]))
    w.put()
    folder, real = w.memory.parent, w.root / "comms-real"
    folder.rename(real)
    folder.symlink_to(real)
    rc, lines = report(w, "open")
    folder.unlink()
    real.rename(folder)
    suite.check("a comms folder that is a link is named before the move", (rc, len(lines), "comms is a link" in lines[-1]), (0, 3, True))


def check_book_cases(w: World) -> None:
    """`check` with a list on the book: what each holds, by place in the caller's own lists and as counts of another's."""
    w.put("public", "acme", "beta")
    plain = BOOK["public"][:2]  # the third is closed: acme's book lists its chat too
    w.put_book("public", plain)
    suite.check("every list on the book: no old file is judged, and none is called removable", {c: report(w, c) for c in ("open", "acme")}, {
        "open": (0, ["ok    %s2 entries" % SHARED, "ok    %s4 entries" % OTHERS, "ok    the old shared list: not in use"]),
        "acme": (0, ["ok    %s2 entries" % SHARED, "ok    %s3 entries" % ACME, "ok    %s1 entries" % OTHERS,
                     "ok    the old shared list: not in use", "ok    scope acme old list: not in use"])})
    suite.check("and a torn old list hides nothing else of the config", [
        line for line in w.run("open", "check")[1].splitlines() if "config" in line and "does not read" in line], [])

    gone, typed = person_key("+1" + "5550009999"), contact("Sam Sample", "acme", "Sam Sample")
    w.put_book("public", [*BOOK["public"], contact("Old Friend", "public", gone), contact("Typed", "public", "Typed"),
                          contact("Nowhere", "nowhere", person_key(suite.YARA_PHONE)), {**contact("Nat", "public", person_key(suite.NAT8_HANDLE)), "scopes": ["acme"]}])
    w.put_book("acme", [*BOOK["acme"], contact("Gone", "acme", "group:" + "0" * 12)])
    shared = ["ok    %s3 entries; no chat you can see for contact 4" % SHARED, "FAIL  %sno chat is listed by contact 5 (no key)" % SHARED]
    suite.check("keyless, closed and gone: by place in the caller's own, as counts of another's", {c: report(w, c) for c in ("open", "acme")}, {
        "open": (1, [*shared, "FAIL  %sno chat is listed by contacts 3, 6 (closed)" % SHARED,
                     "FAIL  %s1 entries name a confidential scope, and list no chat" % SHARED, "ok    %s5 entries; no chat in the store for 1 entries" % OTHERS,
                     "ok    the old shared list: not in use"]),
        "acme": (1, [*shared, "FAIL  %sno chat is listed by contacts 3, 6, 7 (closed)" % SHARED,
                     "ok    %s4 entries; no chat you can see for contact 4" % ACME, "ok    %s1 entries" % OTHERS,
                     "ok    the old shared list: not in use", "ok    scope acme old list: not in use"])})
    w.put("public", "acme", "beta")
    w.put_book("public", plain)
    w.put_book("acme", [typed])
    suite.check("a scope's entry with no key: closed outside, by place inside", {c: [x for x in report(w, c)[1] if x[:4] == "FAIL"] for c in ("open", "acme", "beta")}, {
        "open": ["FAIL  %sno chat is listed by 1 entries (no key, so iMessage is closed outside its scope)" % OTHERS, CLOSED],
        "acme": ["FAIL  %sno chat is listed by contact 1 (no key, so iMessage is closed outside its scope)" % ACME],
        "beta": ["FAIL  %sno chat is listed by 1 entries (no key, so iMessage is closed outside its scope)" % OTHERS, CLOSED]})
    w.put("public", "acme", "beta")
    w.put_book("public", plain, ({**ACCOUNT, "read": "all"},))
    rc, lines = report(w, "open")
    suite.check("`read: all` on the account is said to be ignored", (rc, [x for x in lines if x.startswith("owed")]),
                (0, ["owed  %s`read: all` on the iMessage account is not in use: only a listed chat is read" % SHARED]))
    for unit in OLD:
        w.put_old(unit, OLD[unit])
    w.put_old("public", [*OLD["public"], old("Gone group", "public", "grp_gone")])
    suite.check("the old shared list whole: the chat acme hides and the group that is gone are not offered, Jane's second address is",
                report(w, "open")[1][-1], LACKS % 1)
    shutil.move(str(w.repo["beta"]), str(w.root / "away"))
    lines = report(w, "open")[1]
    shutil.move(str(w.root / "away"), str(w.repo["beta"]))
    suite.check("a scope's checkout is not here, so `allow` refuses: no count", lines[-1], "ok    the old shared list: not in use")
    w.put_book("public", [*plain, contact("Sam mail", "public", person_key(SAM_MAIL)), contact("Old Friend", "public", gone)])
    suite.check("a contact whose chat acme hides by the card reads as one whose chat is gone", report(w, "open")[1][0],
                "ok    %s4 entries; no chat you can see for contacts 3, 4" % SHARED)
    whole = w.book["acme"].read_text()
    w.book["acme"].write_text("{")
    lines = report(w, "open")[1]
    w.book["acme"].write_text(whole)
    suite.check("a scope's list that does not read: nothing is told of any chat", [x for x in lines if "no chat you can" in x or "the book lacks" in x], [])
    good, second = contact("Sam Sample", "acme", person_key(suite.SAM_PHONE)), contact("Two", "acme", group_key("grp_acme"))
    good["handles"]["signal"], second["handles"]["iMessage"] = "sam", person_key(JANE_MAIL)
    w.put_book("acme", [good, second])
    suite.check("a second handle that lists no chat is not taken for its contact", report(w, "acme")[1][1:4], [
        "ok    %s2 entries" % ACME, "FAIL  %sanother handle lists no chat: contact 1 (no key, so iMessage is closed outside its scope)" % ACME,
        "FAIL  %sanother handle lists no chat: contact 2 (closed)" % ACME])
    w.put("public")
    for unit in ("acme", "beta"):
        w.put_old(unit, [])
    w.put_book("public", [*plain, {**contact("Nat", "public", "Nat"), "scopes": ["acme"]}])
    suite.check("a shared contact that names a scope is the shared book's fault, not a scope list's", report(w, "open"), (1, [
        "ok    confidential scope lists: 2 checked", "ok    %s2 entries" % SHARED,
        "FAIL  %s1 entries name a confidential scope, and list no chat; one has no key, so iMessage is closed outside that scope" % SHARED,
        "ok    the old shared list: not in use", CLOSED]))
    w.put("acme")
    w.put_book("acme", [*BOOK["acme"][:2], contact("Harbour", "acme", group_key("grp_harbour_64")), contact("Gone", "acme", gone)])
    asks = ([], [old("Harbour", "beta", "grp_harbour_64"), old("Sam Sample", "beta")])
    got = []
    for rows in asks:
        w.put_old("beta", rows)
        got += [x for x in report(w, "acme")[1] if x.startswith("ok    " + ACME)]
    suite.check("the shared list still old: what beta's old list hides from acme reads as gone too", got, [
        "ok    %s4 entries; no chat you can see for contact%s" % (ACME, x) for x in (" 4", "s 1, 3, 4")])
    w.old["beta"].write_text("{")
    suite.check("and with beta's list torn nothing is told", [x for x in report(w, "acme")[1] if "no chat you can" in x], [])
    w.put("public", "acme", "beta")
    w.put_book("public", plain)
    rc, lines = report(w, "open", IMESSAGE_RIG_DB=str(w.root / "none.db"))
    suite.check("no store: nothing is said to be gone from it", (rc, lines[0]), (1, "ok    %s2 entries" % SHARED))


def check_missed_cases(w: World) -> None:
    """A host the shared book reached before its scopes moved, and one whose book is lost."""
    w.put("public")
    for unit in OLD:
        w.put_old(unit, OLD[unit])
    w.put_old("public", [*OLD["public"], old("Yara Example", "public"), old("Gone Friend", "public"), old("Harbour", "public", "grp_harbour_64")])
    got = {c: report(w, c) for c in ("open", "acme")}
    closed = CLOSED + ", or has yet to move to the book"
    suite.check("from outside: closed, the scopes still to move, and what the book lacks: Yara, a Harbour, Jane's second address", got["open"], (1, [
        "ok    confidential scope lists: 2 checked", "ok    %s3 entries" % SHARED,
        "owed  confidential scope lists: 2 not on the book: each moves from inside its scope",
        LACKS % 3 + " once iMessage is open here", closed]))
    w.put_old("public", [*OLD["public"], old("Sam Sample", "public"), old("Acme launch", "public", "grp_acme")])
    suite.check("the chats a scope still to move names are not in that count", LACKS % 1 + " once iMessage is open here" in report(w, "open")[1], True)
    w.old["acme"].unlink()
    suite.check("a scope with no old list is owed its move once the shared one is there", [x for x in report(w, "acme")[1] if MOVE in x],
                ["owed  scope acme list is not on the book: %s; the shared list is there, so until this one moves `allow` refuses here" % MOVE])
    suite.check("from inside acme: its own move, and what waits on it", (got["acme"][0], [x[:62] for x in got["acme"][1] if x[:4] == "owed"], closed in got["acme"][1]), (
        0, ["owed  scope acme list is not on the book: " + MOVE[:20], "owed  confidential scope lists: 1 not on the book: each moves "], False))
    for unit, caller in (("public", "open"), ("acme", "acme")):
        w.put(unit)
        w.put_old(unit, OLD[unit])
        w.run(caller, "chats")
        whole = w.book[unit].read_text()
        for label, text, hint in (("gone", None, True), ("torn", "{", False)):
            w.book[unit].unlink() if text is None else w.book[unit].write_text(text)
            rc, lines = report(w, caller)
            suite.check("%s's book %s: it fails, its old list is not called in force, and a preview is named where one runs" % (unit, label), (
                rc, [MOVE in x for x in lines if x.startswith("FAIL") and "this list is on the book" in x],
                [x for x in lines if x.startswith("ok    " + ("the shared list" if unit == "public" else "scope acme"))]), (1, [hint], []))
            w.book[unit].write_text(whole)
            w.book[unit].chmod(0o600)
            w.old["beta"].write_text("{")
            w.book[unit].unlink()
            suite.check("nor with another scope's old list torn: " + unit, [MOVE in x for x in report(w, caller)[1] if "this list is on the book" in x], [False])
            w.book[unit].write_text(whole)
            w.book[unit].chmod(0o600)
            w.put_old("beta", OLD["beta"])
    w.put("public", "acme")
    w.run("open", "chats")
    for unit in ("public", "acme"):
        w.book[unit].unlink()
    suite.check("two books lost: no preview would run, and none is named", [
        [(MOVE in x, x.endswith("; restore that file")) for x in report(w, c)[1] if x.startswith("FAIL  " + label)]
        for c, label in (("open", SHARED), ("acme", ACME))], [[(False, True)]] * 2)


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="imessage-view-")).resolve()
    try:
        w = World(root)
        for cases in (mix_cases, key_cases, old_list_cases, name_cases, sender_cases, edit_cases, allow_cases, disallow_cases, refusal_cases, never_switched_cases,
                      check_owed_cases, check_book_cases, check_missed_cases):
            cases(w)
        said = "".join(w.said)
        found = [x for x in (*(r["handles"]["imessage"] for rows in BOOK.values() for r in rows), SAM_MAIL, suite.SAM_PHONE)
                 if x.rsplit(":", 1)[-1] in said]
        suite.check("no output holds a key or an address", found, [])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    return 1 if suite.failed else 0


if __name__ == "__main__":
    sys.exit(main())

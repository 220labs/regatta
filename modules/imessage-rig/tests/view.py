#!/usr/bin/env python3
"""imessage-rig's view: who sees which chat with each list old or on comms' contact book, through the real tool.

The books are written by hand, since no verb switches a list yet. Synthetic stores, registry and checkouts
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
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "TZ": "UTC", "PYTHONUTF8": "1",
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

    def run(self, caller: str, *args: str) -> tuple[int, str, str]:
        env = {**self.env, **({"CLAUDE_CODE_SESSION_ID": caller} if caller in ("mixed", "both") else {})}
        cwd = self.repo[{"mixed": "open", "both": "acme"}.get(caller, caller)]
        r = subprocess.run([sys.executable, str(suite.TOOL), *args], capture_output=True, encoding="utf-8", env=env,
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

    w.put("public", "acme")
    with saved(w):
        got = [w.run(caller, verb, "#9") for caller in ("open", "acme") for verb in ("allow", "disallow")]
        suite.check("a list on the book is not edited", [(rc, "contact book" in err) for rc, _, err in got], [(2, True)] * 4)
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


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="imessage-view-")).resolve()
    try:
        w = World(root)
        for cases in (mix_cases, key_cases, old_list_cases, name_cases, sender_cases, edit_cases, refusal_cases, never_switched_cases):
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

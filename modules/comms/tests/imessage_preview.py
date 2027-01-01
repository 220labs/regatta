"""`comms migrate --rig imessage --check` on imessage-rig's synthetic host (its tests/view.py), through the real CLI."""
from __future__ import annotations

import json
import multiprocessing
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import Any

import comms as suite

sys.path.insert(0, str(suite.ROOT / "modules/imessage-rig/tests"))
import imessage as rig_suite  # noqa: E402
import view  # noqa: E402

ASK = ("migrate", "--rig", "imessage", "--check")
old, contact, person_key, group_key = view.old, view.contact, view.person_key, view.group_key
results: list[tuple[str, object, object]] = []  # one process's own: `run_tests` judges them all


def check(label: str, got: object, want: object) -> None:
    results.append((label, got, want))


class Host(view.World):
    """The view's host, asked for previews: at a terminal, or as a session."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.heard: list[str] = []

    def ask(self, caller: str = "open", *args: str, terminal: bool = True, attended: bool = False) -> tuple[int, str]:
        """(exit code, output); any file of the host that changed is a failure."""
        env = {**self.env, **({"CLAUDE_CODE_SESSION_ID": caller} if caller == "mixed" else {}),
               **({"CLAUDE_CODE_SESSION_ATTENDED": "1"} if attended else {})}
        cwd = self.repo["open" if caller == "mixed" else caller]
        before = self.files()
        if terminal:
            rc, out, err = suite._run_pty_cli(list(args or ASK), cwd, env, [])
        else:
            r = subprocess.run([sys.executable, str(suite.TOOL), *(args or ASK)], capture_output=True, encoding="utf-8", cwd=cwd,
                               env=env, timeout=60, stdin=subprocess.DEVNULL)
            rc, out, err = r.returncode, r.stdout, r.stderr
        if self.files() != before:
            check("a preview writes nothing (%s, %s)" % (caller, args), "changed", "unchanged")
        self.heard.append(out + err)
        return rc, (out + err).replace("\r\n", "\n")

    def files(self) -> dict[str, bytes]:
        return {str(p): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and "pycache" not in p.parts}

    def rows(self, caller: str = "open") -> list[str]:
        """The entries' lines alone, spaces folded."""
        return [" ".join(x.split()) for x in self.ask(caller)[1].splitlines() if re.match(r" {0,2}\d+  ", x)]

    def token(self, caller: str = "open", *args: str) -> str:
        found = re.findall(r"^plan  ([a-z]+)$", self.ask(caller, *(args and (*ASK, *args)))[1], re.M)
        return str(found[0]) if len(found) == 1 else "none"

    def settle(self, caller: str, *args: str) -> tuple[list[str], str, str]:
        """(the contacts the list would become, what still waits, all that was said) with the owner's answers."""
        out = self.ask(caller, *ASK, *args)[1]
        waits = re.findall(r"^(?:to settle before an apply: )?(.*)$", next((
            x for x in out.splitlines() if x.startswith(("to settle", "nothing to settle"))), "refused"))[0]
        return [" ".join(x.split()[1:]) for x in re.findall(r"^  entry .*$", out, re.M)], waits, out

    def names(self, caller: str, entry: int, chat: int) -> list[str]:
        """The names the contacts would be written under, as they are, with one chat bound."""
        script = ("import json, sys; sys.path.insert(0, sys.argv[1]); import commslib, comms_imessage as m; who = commslib.caller_scope(); "
                  "p = m.plan(commslib.load_book(reg=who.reg), who); a = m.Answers(frozenset({(int(sys.argv[2]), int(sys.argv[3]))})); "
                  "print(json.dumps([x['name'] for x in m.settle(p, a).contacts]))")
        r = subprocess.run([sys.executable, "-c", script, str(suite.MOD / "lib"), str(entry), str(chat)], capture_output=True,
                           encoding="utf-8", cwd=self.repo[caller], env=self.env, timeout=60, stdin=subprocess.DEVNULL)
        return list(json.loads(r.stdout or "[]")) or [r.stderr]

    def sql(self, db: str, *asks: str) -> None:
        c = sqlite3.connect(self.root / db)
        with c:
            for q in asks:
                c.execute(q)
        c.close()


def entry_cases(h: Host) -> None:
    h.put()
    rc, out = h.ask()
    check("public: each entry with what it grants", (rc, h.rows()),
          (1, ["1 Jane Example grants #2, #62", "2 Climbing grants #3", "3 Both Listed reaches no chat you can see"]))
    check("the entry whose chat acme lists is the one to settle, and nothing says why",
          ("to settle before an apply: entries 3\n" in out, "acme" in out.lower()), (True, False))
    check("the other chats to bind are named, no hidden one among them",
          ([n for n in (4, 5, 7, 8, 9, 14, 16) if "  #%-5d " % n in out], "with no name: #15, #14, #13, #12\n" in out),
          ([9, 16], True))
    check("acme's: a card's every chat is granted", h.rows("acme"),
          ["1 Sam Sample grants #4, #61, #63", "2 Acme launch grants #5", "3 Both Listed grants #8"])
    check("a list with nothing open says so", "nothing to settle\n" in h.ask("acme")[1], True)

    h.sql("books/AddressBook-v22.abcddb", "insert into ZABCDRECORD values (30, 'sam', 'sample', null)",
          "insert into ZABCDPHONENUMBER select 30, '%s'" % rig_suite.ANON_PHONE, "delete from ZABCDPHONENUMBER where ZOWNER = 11")
    twin, bad = old("Twin", "acme"), {**old("Climbing", "acme", "grp_x"), "kind": "crowd"}
    h.put_old("acme", [view.OLD["acme"][0], twin, bad, old("Old Friend", "acme"), old("SAM SAMPLE", "acme"), twin,
                       old("Harbour", "acme", "grp_harbour_64"), old("Port", "acme", "grp_harbour_64"), old("Old Friend", "acme"),
                       "Sam", {"name": "call " + rig_suite.SAM_PHONE, "kind": "person", "scope": "acme"}])
    rc, out = h.ask("acme")
    check("names shared, in another case, closed, repeated and gone, each by its place", h.rows("acme"), [
        "1 Sam Sample grants #4, #61, #63 hides #14", "2 Twin hides #17, #18", "3 Climbing closed (invalid kind 'crowd') hides #3, #16",
        "4 Old Friend reaches no chat you can see", "5 SAM SAMPLE repeats 1", "6 Twin repeats 2", "7 Harbour grants #64",
        "8 Port repeats 7", "9 Old Friend repeats 4", "10 (no name) closed (entry is not an object) closes iMessage outside this scope: let go, it opens again",
        "11 call … closed (entry name is not in its listed form (trimmed, numbers masked)) reaches no chat you can see"])
    check("and all that waits for an answer", "to settle before an apply: entries 2, 3, 4, 10, 11; chats #3, #14, #16, #17, #18\n" in out, True)
    rc, out = h.ask("acme", terminal=False)
    check("a session sees counts alone", (rc, out.splitlines()), (1, [
        "owed  imessage: this scope's list, 11 entries, is not on the book",
        "      4 chats granted; 5 chats and 5 entries to settle; 3 entries closed, 4 repeated",
        "      1 entries with no name close iMessage outside this scope", "      each entry is shown at the owner's terminal"]))
    h.put_old("acme", [view.OLD["acme"][1], {k: v for k, v in view.OLD["acme"][1].items() if k != "name"}])
    check("an entry with no name repeats nothing, its group listed or not: outside is closed by it alone",
          (h.run("open", "chats")[0], h.rows("acme")[1], "to settle before an apply: entries 2\n" in h.ask("acme")[1]),
          (2, "2 (no name) closed (entry has no name) closes iMessage outside this scope: let go, it opens again", True))
    listed = [old("Harbour", "acme", "grp_harbour_%d" % n) for n in (view.HARBOUR_1, view.HARBOUR_2)]
    away, other = (old("Harbour", "elsewhere", ident) for ident in ("grp_away", "grp_other_away"))
    h.put_old("acme", [*listed, away, away, {**listed[0], "scope": "elsewhere"}])
    out = h.ask("acme")[1]
    check("a closed entry with the id of a group that is gone repeats none that share its title, only its own copy",
          ([x.split(") ")[-1] for x in h.rows("acme")[2:]], "to settle before an apply: entries 3, 5\n" in out),
          (["reaches no chat you can see", "repeats 3", "reaches no chat you can see"], True))
    h.put_old("acme", [{**old("Sam Sample", "acme"), "name": "Sam Sample "}, old("Sam Sample", "acme"), old("Sam Sample", "acme")])
    check("an entry that lists chats repeats the one that lists them too, not a closed one that shares the name",
          (h.rows("acme")[2], "to settle before an apply: entries 1; chats #14\n" in h.ask("acme")[1]), ("3 Sam Sample repeats 2", True))
    h.put_old("acme", [away, other])
    check("nor does one of two such entries repeat the other", ("repeats" in h.ask("acme")[1], "entries 1, 2; " in h.ask("acme")[1]), (False, True))
    h.put()
    h.put_old("public", [old("Twin", "public")])
    check("a public entry hides nothing: it names", h.rows()[0], "1 Twin names, and does not list, #17, #18")
    h.sql("chat.db", "insert into chat values (72, 'any;+;72', 43, 'grp_unseen', '\u200b\u2060', 'iMessage')")
    check("a group titled by unseen characters alone reads as unnamed", "#72    group   (unnamed)" in h.ask()[1], True)
    h.sql("chat.db", "insert into chat values (71, 'any;+;71', 43, null, 'No Id', 'iMessage')")
    h.put_old("acme", [{"name": "No Id", "kind": "group", "scope": "acme"}])
    check("a chat the book can hold no key for", (h.rows("acme"), "chats #71\n" in h.ask("acme")[1]),
          (["1 No Id closed (group entry has no 12-hex id) #71 cannot be on the book: no key"], True))
    h.put_old("acme", [])
    check("an empty list has a plan too", ("nothing to settle\n" in h.ask("acme")[1], len(h.token("acme"))), (True, 16))


def token_cases(h: Host) -> None:
    from commslib import scrub_pii
    h.put()
    first = h.token()
    check("the token: letters alone, whole after the output's scrub, the same twice",
          (re.fullmatch("[a-z]{16}", first) is not None, scrub_pii("plan  " + first), h.token()), (True, "plan  " + first, first))
    seen = {first, h.token("acme")}

    def moved(label: str, token: str) -> None:
        check("the token moves with " + label, (len(token), token in seen), (16, False))
        seen.add(token)

    h.put_old("public", view.OLD["public"][:2])
    moved("the old list", h.token())
    h.put_book("public", [])
    book = json.loads(h.book["public"].read_text())
    del book["switched"]
    h.book["public"].write_text(json.dumps(book))
    moved("the book", h.token())
    h.sql("chat.db", "update chat set chat_identifier = 'grp_other' where ROWID = 3", "update chat set chat_identifier = 'grp_climbing' where ROWID = 16")
    moved("which chat an entry reaches", h.token())
    h.sql("chat.db", "update handle set id = '%s' where ROWID = 62" % ("jane.new" + rig_suite.AT + rig_suite.DOMAIN))
    h.sql("books/AddressBook-v22.abcddb", "insert into ZABCDEMAILADDRESS values (1, '%s')" % ("jane.new" + rig_suite.AT + rig_suite.DOMAIN))
    check("the same numbers as before", h.rows()[0], "1 Jane Example grants #2, #62")
    moved("the key behind a number", h.token())
    now = h.token()
    h.sql("chat.db", "insert into chat values (80, 'any;+;80', 43, 'grp_new', 'New one', 'iMessage')")
    check("a chat no entry names leaves it", h.token(), now)


def book_cases(h: Host) -> None:
    """What the book holds already, a host that was missed, and a book that was lost."""
    h.put("public", "acme")
    check("a list on the book is not imported again, from inside and outside",
          [(rc, out.split(":")[0]) for rc, out in (h.ask(), h.ask("acme"))], [(0, "ok    imessage")] * 2)
    check("and no preview remembers it", h.memory.exists(), False)
    h.put("public")
    check("a missed host: the public list moved, two scopes still old, each previewed by main's rule", (h.rows("acme"), h.rows("beta")), (
        ["1 Sam Sample grants #4, #61, #63", "2 Acme launch grants #5", "3 Both Listed grants #8"], ["1 Beta sync grants #7"]))
    h.put_old("beta", [old("sam sample", "beta"), old("Climbing", "beta", "grp_climbing")])
    h.put_old("acme", [{k: v for k, v in view.OLD["acme"][1].items() if k != "name"}])
    check("there a group's id hides without a name, as the rig has it", h.rows("acme"), ["1 (no name) closed (entry has no name) hides #5"])
    h.put_old("acme", view.OLD["acme"])
    check("there too a chat another scope hides is not seen", h.rows("acme")[0], "1 Sam Sample reaches no chat you can see")
    h.put_old("beta", [{"kind": "person", "scope": "beta"}])
    rc, out = h.ask("acme")
    check("and an entry of beta's with no name refuses, unnamed", (rc, "beta" in out, "plan" in out), (2, False, False))
    h.put("public")
    h.put_book("public", [*view.BOOK["public"], contact("Shared", "acme", person_key(rig_suite.NAT8_HANDLE))])
    h.put_old("beta", [old("NatEight Card", "beta")])
    check("nor one a shared contact hides", h.rows("beta"), ["1 NatEight Card reaches no chat you can see"])
    h.put("beta")
    h.put_book("beta", [contact("Beta sync", "beta", "Beta sync")])
    check("beta's keyless entry closes every chat to acme's preview", (h.ask("acme")[0], "entry with no key" in h.ask("acme")[1]), (2, True))

    h.put()
    h.put_book("acme", [contact("Sam Sample", "acme", "Sam Sample"), {**contact("Pager", "acme", ""), "handles": {"pager": "x"}},
                        {"name": "Mail", "kind": "person", "scopes": ["acme"], "handles": {"mail": view.SAM_MAIL, "iMessage": "x"}},
                        {**contact("Fax", "acme", ""), "handles": {"imessage": "x", "fax": person_key(rig_suite.SAM_PHONE)}}])
    book = json.loads(h.book["acme"].read_text())
    del book["switched"]
    h.book["acme"].write_text(json.dumps(book))
    out = h.ask("acme")[1]
    check("the old import's name handles are what a plan replaces", "the iMessage handles on the book's contacts 1, 3, 4\n" in out, True)
    check("what would go on hiding after it is named by its place", re.findall(r"FAIL  contact (\d) on the book, (\w+), .* and (\w+)", out),
          [("2", "Pager", "closes"), ("4", "Fax", "hides")])
    check("and counted for a session", "FAIL  2 contacts on the book" in h.ask("acme", terminal=False)[1], True)
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [
        {**contact("Secret Buyer", "acme", ""), "handles": {"pager": "x"}}]}))
    out = h.ask()[1]
    check("a shared contact of a scope's is named by its place alone", ("FAIL  contact 1 on the book names a confidential scope and has a handle that is no chat's key" in out, "Secret" in out), (True, False))
    for label, accounts, fails in (("none", (), False), ("one", (view.ACCOUNT,), False), ("closed", ({**view.ACCOUNT, "scopes": ["venture"]},), True)):
        h.book["public"].write_text(json.dumps({"v": 1, "accounts": list(accounts), "contacts": []}))
        check("the public account: " + label, "FAIL  the book's iMessage account" in h.ask()[1], fails)

    h.put()
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": []}))
    plain, first = h.ask()[1], h.token()
    h.put_book("acme", [])
    book = {**json.loads(h.book["acme"].read_text()), "accounts": [{**view.ACCOUNT, "id": "imessage", "scopes": ["acme"]}]}
    del book["switched"]
    h.book["acme"].write_text(json.dumps(book))
    check("an account a scope's book would close fails, and the token moves with it",
          ("FAIL" in plain, "would be closed by the book" in h.ask()[1], h.token() == first), (False, True, False))

    h.put("public")
    h.put_old("public", view.OLD["public"])
    h.put_old("beta", [old("NatEight Card", "beta")])
    h.put_book("public", [*view.BOOK["public"], contact("Shared", "acme", person_key(rig_suite.NAT8_HANDLE))])
    h.run("open", "chats")
    kept = json.loads(h.book["public"].read_text())
    for label, act in (("without its record", lambda: h.book["public"].write_text(json.dumps({k: v for k, v in kept.items() if k != "switched"}))),
                       ("gone", h.book["public"].unlink)):
        act()
        rc, out = h.ask("beta")
        check("a lost public book, %s: its own preview stands, a scope's refuses, since a shared contact may hide a chat" % label,
              ("holds no record of it now" in h.ask()[1], rc, "its book is lost" in out, "#10" in out), (True, 2, True, False))

    h.put("acme")
    h.put_old("acme", view.OLD["acme"])
    h.run("acme", "chats")  # this host remembers the list on the book
    h.book["acme"].unlink()
    out = h.ask("acme")[1]
    check("a lost book: the old list is previewed, with a warning",
          ("holds no record of it now" in out, "gone too" in out, "1  Sam Sample  grants" in out), (True, False, True))
    check("and nobody else's preview goes past it, or names it", (h.ask()[0], "acme" in h.ask()[1]), (2, False))
    for label, act in (("empty", lambda: h.put_old("acme", [])), ("gone too", h.old["acme"].unlink)):
        act()
        out = h.ask("acme")[1]
        check("with the old list %s, all it hid opens" % label,
              ("the old list is %s: every chat this scope hid opens, and an apply needs --drop all\n" % label in out,
               "to settle before an apply: --drop all\n" in out, "nothing to settle" in out), (True, True, False))


def refusal_cases(h: Host) -> None:
    def refused(label: str, caller: str = "open", *args: str) -> None:
        rc, out = h.ask(caller, *args)
        check(label + ": refused, with no plan", (rc, "plan  " in out), (2, False))

    h.put()
    refused("a session across scopes", "mixed")
    refused("an apply", "open", "migrate", "--rig", "imessage", "--apply")
    for unit in ("public", "acme"):
        h.put()
        h.old[unit].write_text('{"chats": "torn"}')
        for caller in ("open", "acme"):
            refused("%s's list torn, asked by %s" % (unit, caller), caller)
    h.put()
    plain = ("migrate", "--check")
    owed = "owed  imessage:" in h.ask("acme", *plain)[1]
    for label, doc in (("another scope's header", {"scope": "beta", "chats": []}), ("chats that are no list", {"scope": "acme", "chats": "torn"}),
                       ("no chats", {"scope": "acme"})):
        h.old["acme"].write_text(json.dumps(doc))
        refused("a scope's list with " + label, "acme")
        check("the plain migrate fails it too, and only it", (owed, "FAIL  imessage: source header" in h.ask("acme", *plain)[1]), (True, True))
    h.put()
    shutil.move(str(h.repo["beta"]), str(h.root / "away"))
    refused("a scope whose checkout is not here")
    shutil.move(str(h.root / "away"), str(h.repo["beta"]))
    (h.root / "books").rename(h.root / "books.away")
    check("no Contacts store is said, since no person can be found then", "note  no Contacts store was found" in h.ask()[1], True)
    (h.root / "books.away").rename(h.root / "books")
    (h.root / "chat.db").rename(h.root / "chat.away")
    refused("no Messages store")
    (h.root / "chat.away").rename(h.root / "chat.db")


def guard_cases(h: Host) -> None:
    """What keeps a chat, a name or a number from a caller, and an entry from passing for settled."""
    settle = "to settle before an apply: entries 2\n"
    h.put()
    h.sql("chat.db", "delete from chat where ROWID = %d" % view.HARBOUR_2)
    first = old("Harbour", "acme", "grp_harbour_%d" % view.HARBOUR_1)
    for label, bad in (("no id", {"name": "Harbour", "kind": "group", "scope": "acme"}), ("a torn id", {**first, "id": "DEADBEEF0000"}),
                       ("a person's kind", old("Harbour", "elsewhere")), ("its id and another scope", {**first, "scope": "elsewhere"}),
                       ("its id and an unknown kind", {**first, "kind": "crowd"})):
        h.put_old("acme", [first, bad, bad])
        out = h.ask("acme")[1]
        check("a closed entry with %s is no repeat of a listed group by its title, only of its own copy" % label,
              (settle in out, "  repeats 1" in out, "  repeats 2" in out), (True, False, True))

    near, far = rig_suite.SAM_PHONE[-8:-4], rig_suite.SAM_PHONE[-4:]
    for label, gap, pad in (("wide", "    ", ""), ("wide across a long name's cut", "    ", "x" * 47 + " "),
                            ("with unseen characters between", " \u200b" * 4 + " ", "x" * 47 + " "),
                            ("by two dashes", "--", ""), ("by two dashes with unseen characters", "-\u200b-", ""),
                            ("by a slash after a group of its own", "/123", ""), ("by two slashes", "//", ""), ("by two long dashes", "––", ""),
                            ("by a mark no list names", " | ", ""),
                            ("by an at sign", " @ ", ""), ("by an at sign with no space", "@", ""), ("by a long vowel mark", "\u30fc", ""),
                            ("by a Korean letter typed as a dash", "\u3161", "")):
        h.put()
        h.put_old("acme", [old(pad + "call " + near + gap + far, "acme")])
        h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [
            {**contact(pad + "Pager " + near + gap + far, "acme", ""), "handles": {"pager": "x"}}]}))
        out = h.ask("acme")[1]
        check("a number spaced %s is masked, in an entry's name and a contact's" % label,
              ("call …  " in out, "Pager …, has" in out, near in out, far in out), (True, True, False, False))

        h.put_old("acme", [{**old("Odd", "acme"), "kind": near + gap + far}])
        out = h.ask("acme")[1]
        check("and in what is wrong with an entry", ("closed (invalid kind" in out, near in out, far in out), (True, False, False))

    h.put()
    h.sql("chat.db", "insert into chat values (73, 'any;+;73', 43, 'grp_halves', 'call 4712 / 3456789', 'iMessage')")
    check("a title the rig masked in part is masked whole", ("#73    group   call …\n" in h.ask()[1], "4712" in h.ask()[1]), (True, False))
    h.put_old("acme", [old("call 4712 / (number hidden)", "acme", "grp_halves")])
    check("and as a listed entry", h.rows("acme")[0], "1 call … grants #73")

    h.put()
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [
        {**contact("\u200b", "acme", ""), "handles": {"pager": "x"}}]}))
    check("a contact named by unseen characters alone reads as unnamed", "contact 1 on the book, (unnamed), has" in h.ask("acme")[1], True)

    h.put()
    h.put_old("acme", [old("Unlisted Friend", "acm")])
    out = h.ask()[1]
    check("a closed entry of another scope's hides its chat", ("#9 " in out, "Unlisted Friend" in out), (False, False))
    rc, out = h.ask("acme", terminal=False, attended=True)
    check("an attended session with no terminal sees counts alone", (rc, "plan  " in out, "Unlisted" in out), (1, False, False))

    h.put()
    h.put_book("beta", [])
    h.book["beta"].write_text(h.book["beta"].read_text().replace('{"v": 1, "source"', '{"v": 2, "source"'))
    for caller in ("open", "beta"):
        rc, out = h.ask(caller)
        check("a record of beta's this version does not know refuses, asked by " + caller, (rc, "plan  " in out, "Beta sync" in out),
              (2, False, False))
    h.put()
    h.old["public"].write_text("[" * 100000 + "]" * 100000)
    check("a list nested too deep to read refuses", h.ask()[0], 2)


def settle_cases(h: Host) -> None:
    """The owner's answers, and the contacts the list would become."""
    h.put()
    names, waits, _ = h.settle("open")
    check("what an entry grants is bound without a word; the entry that reaches nothing waits", (names, waits),
          (["1: Jane Example #2", "1: Jane Example (2) #62", "2: Climbing #3"], "entries 3"))
    names, waits, out = h.settle("open", "--bind", "3=#9,#16", "--bind", "3=#15")
    check("bound to other chats: named by title, (2) where it is taken, by the entry's where a chat has none", (names[3:], waits),
          (["3: Unlisted Friend #9", "3: Both Listed #15", "3: Climbing (2) #16"], "nothing to settle"))
    check("or let go", (h.settle("open", "--drop", "3")[1], "let go: entries 3\n" in h.settle("open", "--drop", "3")[2]), ("nothing to settle", True))

    h.sql("books/AddressBook-v22.abcddb", "insert into ZABCDRECORD values (30, 'sam', 'sample', null)",
          "insert into ZABCDPHONENUMBER select 30, '%s'" % rig_suite.ANON_PHONE, "delete from ZABCDPHONENUMBER where ZOWNER = 11")
    twin, sam = old("Twin", "acme"), view.OLD["acme"][0]
    h.put_old("acme", [sam, twin, old("SAM SAMPLE", "acme"), twin, old("Old Friend", "acme")])
    sams = ["1: Sam Sample #4, #63", "1: Sam Sample (2) #61"]
    check("two rows of the store with one key are one contact, and a repeated entry waits for nothing", h.settle("acme")[:2],
          (sams, "entries 2, 5; chats #14, #17, #18"))
    names, waits, _ = h.settle("acme", "--bind", "2=#17,#18", "--bind", "1=#14", "--drop", "5")
    check("both people of a shared name", (names, waits), (
        ["1: Sam Sample #4, #63", "1: sam sample (2) #14", "1: Sam Sample (3) #61", "2: Twin #17", "2: Twin (2) #18"], "nothing to settle"))
    check("an answer for its chats alone leaves the entry waiting", h.settle("acme", "--drop", "#17,#18", "--drop", "#14", "--drop", "5")[1], "entries 2")
    check("and one for the entry leaves its other chat", h.settle("acme", "--bind", "2=#17", "--drop", "#14,5")[1], "chats #18")
    names, waits, out = h.settle("acme", "--drop", "2", "--drop", "#14", "--drop", "5")
    check("an entry let go takes its repeats and its chats along, and the preview says what opens", (names, waits, [
        x in out for x in ("let go: entries 2, 4, 5; chats #14, #17, #18\n", "hides #14, #17, #18 no more: it may be seen outside",
                           "a chat that entries 2, 5 name and that is not shown here, for now or because another list closes it to you, may be seen outside\n")]),
          (sams, "nothing to settle", [True] * 3))
    names, waits, out = h.settle("acme", "--drop", "#61,#14,2,5")
    check("a chat an entry grants can be let go; its card hides it still", (names, waits, "#61 stays hidden while a listed chat on its Contacts card is in Messages" in out, "hides #14, #17, #18 no" in out),
          (sams[:1], "nothing to settle", True, True))
    check("one entry let go, its chat bound to another", h.settle("acme", "--drop", "1,2,5", "--bind", "4=#4")[0], ["4: Sam Sample #4, #63"])
    check("a chat an entry let go had listed waits while another entry that names it stands",
          [h.settle("acme", "--drop", x)[1] for x in ("1,2,5", "1,2,5,#4,#14,#61,#63")], ["nothing to settle"] * 2)
    h.put_old("acme", [sam, old("sam sample", "acme"), old("SAM SAMPLE", "acme")])
    check("and a repeat of both stands with the other", [h.settle("acme", *x)[:2] for x in (
        ("--drop", "1"), ("--drop", "1,2"), ("--drop", "1,#61", "--bind", "2=#4"))],
        [(["2: sam sample #14"], "chats #4, #61, #63"), ([], "nothing to settle"), (["2: Sam Sample #4, #63", "2: sam sample (2) #14"], "nothing to settle")])
    h.put_old("acme", [sam, sam])
    check("an entry whose every chat is let go by number waits for its own answer", [h.settle("acme", "--drop", x)[1] for x in (
        "#4,#14,#61,#63", "#4,#14,#61,#63,1")], ["entries 1", "nothing to settle"])
    check("a copy that is bound stands: what it names waits", h.settle("acme", "--drop", "1,#14", "--bind", "2=#4")[1], "chats #61")
    check("the whole list let go", h.settle("acme", "--drop", "all")[:2], ([], "nothing to settle"))


def opening_cases(h: Host) -> None:
    """Chats several entries name, what an answer opens, names comms refuses, and a host that was missed."""
    lookalike = {**old("Climbing", "acme", "grp_x"), "kind": "crowd"}
    h.put()
    h.put_old("acme", [old("Climbing", "acme", "grp_climbing"), {k: v for k, v in lookalike.items() if k != "id"}])
    check("a closed entry's title names the group another entry lists", h.settle("acme", "--drop", "1", "--bind", "2=#16")[1], "chats #3")
    later = "  a chat that entries %s name and that is not shown here, for now or because another list closes it to you, may be seen outside\n"
    h.put_old("acme", [view.OLD["acme"][0], view.OLD["acme"][1], old("Twin", "acme"), {"kind": "person", "scope": "acme"}, old("Gone", "acme", "grp_gone")])
    check("a chat that may come is said of each entry that could name it, listed ones let go too", [later % x in h.settle("acme", "--drop", y)[2] for x, y in (
        ("1, 3, 5", "1,2,3,4,5"), ("3, 5", "2,3,4,5"))], [True, True])
    away, back = ("update chat set style = %d where ROWID = 61" % n for n in (0, 45))
    h.sql("chat.db", away)
    h.put_old("acme", [view.OLD["acme"][0]])
    check("also of one whose chats are let go by number and that is bound to another, not of one that keeps a chat", [
        later % "1" in h.settle("acme", "--drop", *x)[2] for x in (("#4,#63", "--bind", "1=#16"), ("1",), ("#14", "--bind", "1=#16"))], [True, True, False])
    h.sql("chat.db", back)
    h.put_old("acme", [lookalike, {**lookalike, "kind": "herd"}, {"kind": "person", "scope": "acme"}])
    check("a chat two entries name waits for both, or for its own answer", [h.settle("acme", "--drop", x)[1] for x in ("1,3", "1,2,3", "1,3,#3,#16")],
          ["entries 2; chats #3, #16", "nothing to settle", "entries 2"])
    closes = "entries 3 close iMessage outside the scope no more\n"
    check("an entry that closes iMessage opens it, let go or bound", [closes in h.settle("acme", *x)[2] for x in ((), ("--drop", "3"), ("--bind", "3=#9"))],
          [False, True, True])
    h.sql("chat.db", "insert into chat values (74, 'any;+;74', 43, 'grp_seven', 'Harbour @ 7', 'iMessage')",
          "insert into chat values (75, 'any;+;75', 43, 'grp_season', 'Season 2024-25', 'iMessage')",
          "insert into chat values (71, 'any;+;71', 43, null, 'No Id', 'iMessage')")
    h.put_old("acme", [old("Harbour @ 7", "acme", "grp_seven"), {"name": "No Id", "kind": "group", "scope": "acme"}, old("Gone", "acme", "grp_gone")])
    names, waits, _ = h.settle("acme", "--bind", "2=#75", "--drop", "#71", "--drop", "3")
    check("a group whose title comms refuses as a name; a chat with no key is let go; a group that is gone", (names, waits),
          (["1: Group (2) #74", "2: Season 2024-25 #75"], "nothing to settle"))
    joined = "\U0001f469\u200d\U0001f91d\u200d\U0001f469 Folks " + "x" * 60
    h.put_old("acme", [old(joined, "acme")])
    check("an unnamed chat takes its entry's whole name, not the one shown", h.names("acme", 1, 13), [joined])
    h.sql("chat.db", "insert into chat values (72, 'any;+;72', 43, 'grp_unseen', '\u200b\u2060', 'iMessage')")
    check("a contact titled by unseen characters reads as such", h.settle("acme", "--bind", "1=#72")[0], ["1: (unnamed) #72"])
    h.put_old("acme", [{"kind": "person", "scope": "acme"}])
    check("an unnamed entry's unnamed chat", h.settle("acme", "--bind", "1=#13")[:2], (["1: Person (2) #13"], "nothing to settle"))

    h.put("public")
    h.put_book("public", [*view.BOOK["public"], contact("Acme launch", "public", group_key("grp_climbing")), contact("Sam Sample", "public", person_key(view.SAM_MAIL))])
    check("a missed host with two scopes: each settles its own; a shared contact's name is taken, not one this list's key closes",
          (h.settle("acme")[0], h.settle("beta")[0]),
          (["1: Sam Sample #4, #63", "1: Sam Sample (2) #61", "2: Acme launch (2) #5", "3: Both Listed #8"], ["1: Beta sync #7"]))
    h.put()
    both = contact("Both Listed", "public", "Both Listed")
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [{**both, "handles": {**both["handles"], "mail": view.JANE_MAIL}}]}))
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [{**both, "scopes": ["acme"]}]}))
    check("the name of a shared contact that the old import's handle closed is taken: the plan opens it again",
          h.settle("acme")[0][-1], "3: Both Listed (2) #8")
    h.book["public"].unlink()
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [contact("Friend", "acme", person_key(rig_suite.UNLISTED_MAIL))]}))
    check("a chat whose key a scope's book holds, switched or not, is not there to list outside", "no such chat: #9\n" in h.settle("open", "--bind", "3=#9")[2], True)
    count = "chats this list grants now that the book would not list: 1\n"
    before = h.settle("open", "--drop", "3")
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [contact("Friend", "acme", person_key(view.JANE_MAIL))]}))
    after = h.settle("open", "--drop", "3")
    check("one the old list grants is counted, naming neither it nor the scope, until its entry is let go",
          (count in before[2], count in after[2], len(before[0]) - len(after[0]), "acme" in after[2], count in h.settle("open", "--drop", "1,3")[2]),
          (False, True, 1, False, False))
    check("a session is not told of it", "would not list" in h.ask("open", terminal=False)[1], False)


def not_taken(h: Host, label: str, words: str, *args: str, caller: str = "acme", terminal: bool = True) -> None:
    rc, out = h.ask(caller, *ASK, *args, terminal=terminal)
    check(label + ": refused, with no plan", (rc, words in out, "plan  " in out), (2, True, False))


def answer_cases(h: Host) -> None:
    """The answers that are refused."""
    refused = partial(not_taken, h)
    h.put()
    h.sql("chat.db", "insert into chat values (71, 'any;+;71', 43, null, 'No Id', 'iMessage')")
    h.put_old("acme", [*view.OLD["acme"], old("Twin", "acme"), {"name": "No Id", "kind": "group", "scope": "acme"}])
    refused("one chat for two entries", "#17 is bound twice, to entries 3 and 4", "--bind", "4=#17", "--bind", "3=#17")
    refused("a chat an entry grants, for another", "#4 is bound twice, to entries 1 and 4", "--bind", "4=#4")
    refused("the same chat by its other number", "#63 is bound twice, to entries 3 and 4", "--drop", "1", "--bind", "3=#4", "--bind", "4=#63")
    refused("a chat bound and let go", "#17 is let go, and entry 4 lists it", "--bind", "4=#17", "--drop", "#17")
    refused("one of two numbers of a listed chat let go", "#63 is let go, and entry 1 lists it", "--drop", "#63")
    refused("an entry bound and let go", "entry 4 is both", "--bind", "4=#17", "--drop", "4")
    refused("a chat with no key", "#71 cannot be on the book", "--bind", "5=#71")
    refused("a chat no entry names, let go", "no entry names #9:", "--drop", "#9")
    for n in ("0", "6"):
        refused("an unknown place", "has no entry " + n, "--drop", n)
        refused("an unknown place bound", "has no entry " + n, "--bind", n + "=#17")
    for option in ("--bind", "--drop"):
        said = [h.ask("acme", *ASK, option, x + str(n)) for x in ["4=#" if option == "--bind" else "#"] for n in (7, 999, 1)]
        check("a chat beta hides, one that is not there and the one with yourself read alike, " + option,
              [(rc, re.sub(r"#\d+", "#N", out)) for rc, out in said], [(2, "comms: refused: no such chat: #N\n")] * 3)
    refused("a chat acme hides, from outside", "no such chat: #8", "--bind", "3=#8", caller="open")


def unread_answer_cases(h: Host) -> None:
    refused = partial(not_taken, h)
    h.put()
    for bad in (("--bind", "4"), ("--bind", "4=17"), ("--bind", "4=#17,"), ("--bind", "Twin=#17"), ("--drop", ""), ("--drop", "Twin"), ("--drop", "#"),
                ("--drop", "\u0664"), ("--drop", "all,4"), ("--drop", "all", "--bind", "4=#17")):
        refused("an answer that does not read (%s)" % (bad,), "refused: --" + bad[0][2:], *bad)
    refused("a session's answer", "at the owner's terminal", "--drop", "4", terminal=False)
    rc, out = h.ask("acme", "migrate", "--check", "--drop", "4")
    check("an answer without its rig", (rc, "add --rig imessage" in out), (2, True))
    rc, out = h.ask("acme", "migrate", "--rig", "telegram", "--check", "--bind", "4=#17")
    check("an answer to Telegram's switch", (rc, "add --rig imessage" in out), (2, True))


def answered_token_cases(h: Host) -> None:
    """What the token covers once there are answers, no Contacts store, and a book that was lost."""
    refused = partial(not_taken, h)
    h.put()
    h.put_old("acme", [*view.OLD["acme"], old("Twin", "acme"), old("Old Friend", "acme")])
    answers = ("--bind", "4=#17,#18", "--drop", "5")
    first = h.token("acme", *answers)
    check("the token: the same for the same answers in any order, and it repeats what is bound already",
          h.token("acme", "--drop", "5", "--bind", "4=#18", "--bind", "4=#17"), first)
    seen = [first, *(h.token("acme", *x) for x in ((), answers[:2], ("--bind", "4=#17", "--drop", "#18,5"), ("--drop", "4,5"), ("--drop", "all"),
                                                     (*answers, "--bind", "4=#9")))]
    bound = (*answers, "--bind", "4=#9")
    offered = [re.findall(r"^  #9 ", h.settle("acme", *x)[2], re.M) for x in (answers, bound)]
    check("a chat just bound is no longer among those that could be", offered, [["  #9 "], []])
    h.sql("chat.db", "update handle set id = '%s' where ROWID = 6" % ("moved" + rig_suite.AT + rig_suite.DOMAIN))
    h.sql("books/AddressBook-v22.abcddb", "update ZABCDEMAILADDRESS set ZADDRESS = '%s' where ZADDRESS = '%s'" % (
        "moved" + rig_suite.AT + rig_suite.DOMAIN, rig_suite.UNLISTED_MAIL))
    seen.append(h.token("acme", *bound))
    check("and another for each other answer, and for another key behind a bound number", (len(set(seen)), {len(x) for x in seen}), (8, {16}))

    (h.root / "books").rename(h.root / "books.away")
    refused("a bind with no Contacts store", "no Contacts store", "--bind", "4=#9")
    out = h.ask("acme")[1]
    check("which the preview says, and offers none", ("no chat can be bound" in out, "could be bound" in out, "--bind" in out, "let go with --drop" in out),
          (True, False, False, False))
    _, waits, out = h.settle("acme", "--drop", "1,3,4,5")
    check("where an entry can still be let go, and its chats may be here", (waits, "which chats entries 1, 3, 4, 5 name: they may be here" in out),
          ("nothing to settle", True))
    (h.root / "books.away").rename(h.root / "books")

    h.put("acme")
    h.run("acme", "chats")
    h.book["acme"].unlink()
    h.old["acme"].unlink()
    check("a lost book with no old list: only --drop all settles it", [h.settle("acme", *x)[1] for x in ((), ("--drop", "all"))], ["--drop all", "nothing to settle"])
    for unread in (False, True):
        h.put("public")
        h.put_old("public", [*view.OLD["public"], old("NatEight Card", "public")])
        shared = contact("Shared", "acme", "NatEight Card" if unread else person_key(rig_suite.NAT8_HANDLE))
        h.put_book("public", [*view.BOOK["public"], shared])
        h.run("open", "chats")
        h.book["public"].write_text(json.dumps({"v": 1, "accounts": [view.ACCOUNT], "contacts": [shared]}))
        if unread:
            refused("a lost public book whose shared contact of a scope's has no key", "contact 1 in the lost book", caller="open")
            rc, out = h.ask("open", terminal=False)
            check("a session is not told which", (rc, "refused: a contact in the lost book" in out), (2, True))
        else:
            check("a lost public book: what a shared contact hid for a scope is not granted, nor there to bind",
                  (h.rows()[3], "no such chat: #10\n" in h.settle("open", "--bind", "4=#10")[2]), ("4 NatEight Card reaches no chat you can see", True))
    lost = "what it hid for a confidential scope may be lost with it"
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [view.ACCOUNT], "contacts": []}))
    said = [lost in h.ask()[1]]
    h.book["public"].unlink()
    check("and with its contacts or the file gone, the preview says that is not known", [*said, lost in h.ask()[1]], [True, True])
    reg = json.loads(h.registry.read_text())
    h.registry.write_text(json.dumps({**reg, "scopes": {"venture": reg["scopes"]["venture"]}}))
    out = h.ask()[1]
    check("which a host with no confidential scope is not told", ("holds no record of it now" in out, lost in out), (True, False))


CASES = (entry_cases, token_cases, book_cases, refusal_cases, guard_cases, settle_cases, opening_cases,
         answer_cases, unread_answer_cases, answered_token_cases)


def on_a_host(root: Path) -> tuple[list[tuple[str, object, object]], str]:
    """One group of cases, on a host of its own, since they change its store: (what it found, all it was told)."""
    root.mkdir()
    h = Host(root)
    CASES[int(root.name.rsplit("-", 1)[1])](h)
    return results, "".join(h.heard)


def run_tests(root: Path) -> None:
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    sys.path.insert(0, str(suite.MOD / "lib"))
    with multiprocessing.get_context("fork").Pool(len(CASES), maxtasksperchild=1) as pool:
        done = pool.map(on_a_host, [root / ("preview-%d" % n) for n in range(len(CASES))], chunksize=1)
    for found, _ in done:
        for one in found:
            suite.check(*one)
    heard = "".join(h for _, h in done)
    keys = [r["handles"]["imessage"] for rows in view.BOOK.values() for r in rows]
    leaked = [x for x in (*keys, *rig_suite.SECRETS, view.SAM_MAIL, group_key("grp_harbour_64")) if x.rsplit(":", 1)[-1] in heard]
    suite.check("no output holds a key, a number or an address", leaked, [])


def main() -> None:
    if len(sys.argv) > 1:
        return run_tests(Path(sys.argv[1]))
    with tempfile.TemporaryDirectory(prefix="comms-preview-") as made:
        root = Path(made).resolve()
        suite._prepare_standalone_env(root)
        run_tests(root)


if __name__ == "__main__":
    main()
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))

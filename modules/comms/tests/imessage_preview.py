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

    def token(self, caller: str = "open") -> str:
        found = re.findall(r"^plan  ([a-z]+)$", self.ask(caller)[1], re.M)
        return str(found[0]) if len(found) == 1 else "none"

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
    check("a shared contact of a scope's is named by its place alone", ("FAIL  contact 1 on the book has a channel" in out, "Secret" in out), (True, False))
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


CASES = (entry_cases, token_cases, book_cases, refusal_cases, guard_cases)


def on_a_host(root: Path) -> tuple[list[tuple[str, object, object]], str]:
    """One group of cases, on a host of its own, since they change its store: (what it found, all it was told)."""
    root.mkdir()
    h = Host(root)
    CASES[int(root.name[-1])](h)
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

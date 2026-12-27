"""`comms migrate --rig imessage --apply` on imessage-rig's synthetic host, through the real CLIs: what is written, who sees
what before and after, and every refusal."""
from __future__ import annotations

import fcntl
import json
import multiprocessing
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Optional

import comms as suite
import imessage_preview as preview
from imessage_preview import check, contact, group_key, old, person_key, rig_suite, view

GO = ("migrate", "--rig", "imessage", "--apply", "--plan")
SAM, JANE, ANON = rig_suite.SAM_PHONE, rig_suite.JANE_PHONE, rig_suite.ANON_PHONE
OUTSIDE = ("open", "beta", "mixed", "both")
# An apply of its own process: `before` and `after` cut it at the rename, `swap` puts a book with no record in place right after it, and
# a path gets `.asked` once the rig's list lock is asked for and `.in` once it is held.
STEP = """
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import commslib as c, comms_imessage as m
real = os.replace
def replace(a, b):
    if str(b).endswith("comms.json"):
        if sys.argv[2] in ("after", "swap"):
            real(a, b)
        if sys.argv[2] == "swap":
            Path(b).write_text(json.dumps({k: v for k, v in json.loads(Path(b).read_text()).items() if k != "switched"}))
            return
        os._exit(9)
    real(a, b)
rig = m.peer("imessage")
m.peer = lambda name: rig
def marked(real, mark):
    def call(*a):
        Path(sys.argv[2] + mark).touch()
        return real(*a)
    return call
if "/" in sys.argv[2]:
    rig.list_lock, m._apply_locked = marked(rig.list_lock, ".asked"), marked(m._apply_locked, ".in")
else:
    os.replace = replace
who = c.caller_scope()
who.attended = who.terminal = True
try:
    out, code = m.apply(who, m.NO_ANSWERS, sys.argv[3])
except c.Refused as e:
    out, code = [str(e)], 2
print(*out)
sys.exit(code)
"""


class Host(preview.Host):
    def files(self) -> dict[str, bytes]:
        return {path: data for path, data in super().files().items() if not path.endswith(".lock")}

    def move(self, caller: str = "open", *answers: str, token: str = "") -> tuple[int, str]:
        """Apply the plan as it is previewed now, or the one `token` names, at the owner's terminal."""
        token = token or self.token(caller, *answers)
        rc, out, _ = suite._run_pty_cli([*GO, token, *answers], self.repo[caller], self.env, [])
        self.heard.append(out)
        return rc, out.replace("\r\n", "\n")

    def step(self, how: str, token: str) -> "subprocess.Popen[str]":
        return subprocess.Popen([sys.executable, "-c", STEP, str(suite.MOD / "lib"), how, token], cwd=self.repo["acme"], env=self.env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def refuses(self, label: str, words: str, caller: str = "open", *answers: str, token: str = "") -> None:
        token = token or self.token(caller, *answers)
        before = self.files()
        rc, out = self.move(caller, *answers, token=token)
        check(label + ": refused, with nothing written", (rc, words in out or out, self.files() == before), (2, True, True))

    def read(self, unit: str) -> dict[str, Any]:
        return dict(json.loads(self.book[unit].read_text()))

    def rewrite(self, unit: str, **top: Any) -> None:
        self.book[unit].write_text(json.dumps({**self.read(unit), **top}))

    def lose_record(self, unit: str) -> None:
        self.book[unit].write_text(json.dumps({k: v for k, v in self.read(unit).items() if k != "switched"}))

    def applied(self, unit: str) -> Optional[dict[str, int]]:
        record = self.read(unit).get("switched", {}).get("imessage", {}) if self.book[unit].exists() else {}
        return dict(record["applied"]) if record.get("source") == "book" else None

    def ignored(self, name: str) -> bool:
        return subprocess.run(["git", "-C", str(self.repo["acme"]), "check-ignore", "-q", ".regatta/" + name], env=self.env).returncode == 0

    def outside(self) -> dict[str, view.Seen]:
        return {k: v for k, v in self.all_seen().items() if k in OUTSIDE}


def new_to(before: dict[str, view.Seen], after: dict[str, view.Seen]) -> set[int]:
    return {n for who, seen in after.items() for n in set(seen or ()) - set(before[who] or ())}


def order_cases(h: Host) -> None:
    """The whole move, scopes first; then a second host."""
    h.put()
    before, start = h.all_seen(), {unit: path.read_bytes() for unit, path in h.old.items()}
    h.refuses("the public list while scopes here are old", "2 confidential scope lists here move first", "open", "--drop", "3")
    token = h.token("acme")
    for label, args, terminal in (("a session", (*GO, token), False), ("no token", GO[:-1], True), ("a token on a check", (*preview.ASK, "--plan", token), True),
                                  ("a token with no rig", ("migrate", "--apply", "--plan", token), True)):
        rc, out = h.ask("acme", *args, terminal=terminal, attended=True)
        check("apply, %s: refused" % label, (rc, "refused" in out), (2, True))
    h.refuses("another list's token", "not the plan as it stands", "acme", token=h.token("beta"))
    rc, out = h.move("acme")
    check("acme's list moves", (rc, out.startswith("ok    imessage: this scope's list is on the book, 4 contacts; ")), (0, True))
    check("each key stands with its place in the old list", h.applied("acme"), {
        person_key(SAM): 1, person_key(view.SAM_MAIL): 1, group_key("grp_acme"): 2, person_key(rig_suite.BOTH_PHONE): 3})
    check("its book is 0600 and out of git, a write's leftover too", (
        h.book["acme"].stat().st_mode & 0o777, h.ignored("comms.json"), h.ignored(".tmp-abc")), (0o600, True, True))
    check("this host remembers, by a digest", (len(json.loads(h.memory.read_text())["imessage"]), "acme" in h.memory.read_text()), (1, False))
    check("nobody sees more or less", h.all_seen(), before)
    check("beta's moves", (h.move("beta")[0], h.all_seen() == before), (0, True))
    h.refuses("an unsettled plan", "to settle first: --check names them")
    h.refuses("the token of other answers", "with these answers", "open", "--drop", "3", token=h.token())
    rc, out = h.move("open", "--drop", "3")
    check("the public one moves last, and gets its account", (rc, h.read("public")["accounts"], len(h.applied("public") or ())),
          (0, [{"id": "imessage", "rig": "imessage", "scopes": ["public"], "read": "listed"}], 3))
    check("still nobody sees more or less", h.all_seen(), before)
    check("the old lists stay byte for byte", {unit: path.read_bytes() for unit, path in h.old.items()}, start)
    check("and check finds nothing amiss", [x for who in ("open", "acme") for x in h.run(who, "check")[1].splitlines() if x[:4] in ("FAIL", "owed") and "list" in x], [])

    here, h.memory = h.memory, h.root / "config-2/comms/on-book.json"  # a second host: its own config dir and state, the book a link
    shutil.copytree(h.config, h.root / "config-2")
    h.memory.unlink()
    (h.root / "config-2/comms/book.json").unlink()
    (h.root / "config-2/comms/book.json").symlink_to(h.book["public"])
    second = {"REGATTA_CONFIG": str(h.root / "config-2"), "REGATTA_STATE": str(h.root / "state-2")}
    check("a chat taken off on a second host", h.run("open", "disallow", "Climbing", **second)[0], 0)
    h.memory = here
    held = h.files()
    rc, out = h.move("open", token="b" * 16)
    check("stays off when the first applies again: a list on the book is not imported", (rc, "not imported again" in out, h.files() == held, (h.seen("open") or {})[3]),
          (0, True, True, "unlisted"))


def drop_cases(h: Host) -> None:
    """Only a chat that was let go opens; the other channels stay; a list with nothing in it."""
    h.put()
    h.sql("books/AddressBook-v22.abcddb", "insert into ZABCDRECORD values (30, 'sam', 'sample', null)",
          "insert into ZABCDPHONENUMBER select 30, '%s'" % ANON, "delete from ZABCDPHONENUMBER where ZOWNER = 11")
    h.put_old("acme", [view.OLD["acme"][0], old("Twin", "acme"), view.OLD["acme"][1], old("Harbour", "acme", "grp_harbour_64")])
    mail = {"name": "Mail", "kind": "person", "scopes": ["acme"], "handles": {"mail": view.SAM_MAIL}}
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "x-kept": 1, "switched": {"telegram": {"v": 9}}, "contacts": [
        contact("Sam Sample", "acme", "Sam Sample"), {**mail, "handles": {**mail["handles"], "imessage": "Mail"}}]}))
    before = h.outside()
    answers = ("--bind", "1=#14", "--drop", "#18", "--bind", "2=#17", "--drop", "3,#5")
    rc, _ = h.move("acme", *answers)
    now = h.read("acme")
    check("the plan takes the place of the old import's handles alone", (rc, now["contacts"][0], now["x-kept"], now["switched"]["telegram"], len(now["contacts"])),
          (0, mail, 1, {"v": 9}, 6))
    check("outside, only what was let go appears, a namesake of a listed person's not yet", new_to(before, h.outside()), {5})
    check("which it does once the public list has moved", (h.move("beta")[0], h.move("open", "--drop", "3")[0], new_to(before, h.outside())), (0, 0, {5, 18}))
    h.put()
    h.put_old("beta", [])
    check("an empty list moves", (h.move("beta")[0], h.applied("beta"), h.read("beta")["scope"]), (0, {}, "beta"))
    h.old["acme"].unlink()
    check("and so does none at all", (h.move("acme")[0], h.applied("acme")), (0, {}))


def twin_cases(h: Host) -> None:
    """Two people of one name, the other one listed by key in another scope: this list's own chats still need an answer."""
    renamed = "update ZABCDRECORD set ZFIRSTNAME = '%s', ZLASTNAME = '%s' where Z_PK = 30"
    h.sql("books/AddressBook-v22.abcddb", "insert into ZABCDRECORD values (30, 'Pat', 'Doe', null)",
          "insert into ZABCDPHONENUMBER select 30, '%s'" % ANON, "delete from ZABCDPHONENUMBER where ZOWNER = 11")
    h.put()
    h.put_old("beta", [old("Pat Doe", "beta")])
    h.move("beta")
    h.sql("books/AddressBook-v22.abcddb", renamed % ("Sam", "Sample"))
    before = h.outside()
    out = h.ask("acme")[1]
    check("a card renamed since: the chats are named, the other scope's is not", ("#61" in out, "reaches no chat" in out, "#14" in out), (True, False, False))
    h.refuses("and none is let go unsaid", "to settle first", "acme")
    check("bound, they stay hidden", (h.move("acme", "--bind", "1=#4,#61,#63")[0], h.move("open", "--drop", "3")[0], new_to(before, h.outside()) & {4, 61, 63}), (0, 0, set()))
    before = h.outside()
    h.lose_record("acme")
    out = h.ask("acme")[1]
    check("with every list on the book and this one's record lost too", ("#61" in out, "its contacts" in out, "#14" in out), (True, False, False))
    check("and bound again", (h.move("acme", "--bind", "1=#4,#61,#63")[0], h.outside() == before), (0, True))


def shared_name_cases(h: Host) -> None:
    """One name in two scopes' old lists: neither shows the chats, nor says that they are there, and a drop's harm is told."""
    h.put()
    h.put_old("beta", [old("Sam Sample", "beta")])
    out = h.ask("acme", *preview.ASK, "--drop", "1")[1]
    said = "a chat that entries 1 name and that is not shown here, for now or because another list closes it to you, may be seen outside"
    check("what a drop may open is said, with no chat named", (said in " ".join(out.split()), "#4" in out), (True, False))
    h.put_old("beta", [])
    h.put_old("acme", [old("Old Friend", "acme")])
    check("in the words of one that is not here at all", said in " ".join(h.ask("acme", *preview.ASK, "--drop", "1")[1].split()), True)
    exclude = h.repo["acme"] / ".git/info/exclude"
    exclude.write_bytes(b"# caf\xe9\n")
    check("an exclude file that is no UTF-8 is kept, and added to", (h.move("acme", "--drop", "1")[0], exclude.read_bytes().split(b"\n")[0], h.ignored(".tmp-abc")),
          (0, b"# caf\xe9", True))


def cut_cases(h: Host) -> None:
    h.put()
    token, before = h.token("acme"), h.all_seen()

    def cut(when: str) -> int:
        with h.step(when, token) as run:
            run.communicate(timeout=60)
        return run.returncode

    held = h.files()
    code = cut("before")
    left = [Path(p) for p in set(h.files()) - set(held) if "/state/" not in p and "/.git/" not in p]
    check("cut before the rename: the old list stands, and what is left is out of git", (
        code, h.applied("acme"), h.memory.exists(), [(p.stat().st_mode & 0o777, h.ignored(p.name)) for p in left], h.all_seen() == before),
        (9, None, False, [(0o600, True)], True))
    code = cut("after")
    check("cut after it: on the book, which this host remembers at its next call", (
        code, len(h.applied("acme") or ()), h.memory.exists(), h.all_seen() == before, h.memory.exists()), (9, 4, False, True, True))
    h.put()
    h.put_old("acme", [])
    with h.step("swap", h.token("acme")) as run:
        said = run.communicate(timeout=60)[0]
    check("an empty list whose record is gone again at the read-back is no ok", (run.returncode, "does not read back so on this host: it changed again" in said), (1, True))


def lost_cases(h: Host) -> None:
    h.put()
    before = h.outside()
    h.move("acme")
    check("listed on the book since the move", h.run("acme", "allow", "#9")[0], 0)
    listed = h.outside()
    kept = h.book["acme"].read_text()
    h.lose_record("acme")
    out = h.ask("acme")[1]
    check("a lost record: what the book itself hid is named", ("the lost book hid #9, which no entry names" in out, "to settle before an apply: chats #9\n" in out), (True, True))
    h.refuses("and waits for its answer", "to settle first", "acme")
    check("let go, it is what opens", (h.move("acme", "--drop", "#9")[0], new_to(listed, h.outside())), (0, {9}))
    h.book["acme"].write_text(kept)
    h.lose_record("acme")
    check("listed for an entry, it stays hidden", (h.move("acme", "--bind", "1=#9")[0], (h.applied("acme") or {}).get(person_key(rig_suite.UNLISTED_MAIL)),
                                                    9 in (h.seen("open") or {})), (0, 1, False))
    row = contact("Gone", "acme", person_key("+1" + "5550009999"))
    h.rewrite("acme", contacts=[*h.read("acme")["contacts"], row, contact("Typed", "acme", "Typed")])
    h.lose_record("acme")
    out = h.ask("acme")[1]
    check("one that is not here, or has no key, is told by its place", (
        "its contacts 6 have the key of a chat that is not shown here: they stay" in out, "FAIL  contact 7 in the lost book has an iMessage handle that is no chat's key" in out), (True, True))
    check("a session is told how many have none", "FAIL  1 contacts in the lost book have an iMessage handle that is no chat's key" in h.ask("acme", terminal=False)[1], True)
    h.refuses("what a typed handle hid is not known", "contact 7 in the lost book", "acme", "--drop", "#9")
    h.book["acme"].unlink()
    check("the file gone: applied again from the old list", (h.move("acme")[0], len(h.applied("acme") or ()), (h.seen("acme") or {}).get(8)), (0, 4, "own"))
    h.book["acme"].unlink()
    h.old["acme"].unlink()
    h.refuses("both gone", "to settle first", "acme")
    check("only --drop all applies, and all it hid opens", (h.move("acme", "--drop", "all")[0], h.applied("acme"), new_to(before, h.outside())),
          (0, {}, {4, 5, 8, 61, 63}))

    h.put()
    h.move("acme")
    h.run("acme", "allow", "#9")
    row, listed = h.read("acme")["contacts"][-1], h.outside()
    for label, answers, own in (("an apply", (), 4), ("--drop all", ("--drop", "all"), 0)):
        h.lose_record("acme")
        store = (h.root / "chat.db").read_bytes()
        h.sql("chat.db", "delete from chat where ROWID = 9")
        rc, out = h.move("acme", *answers)
        check("a lost book's chat that is not in the store now: %s keeps its contact" % label, (
            rc, "%d contacts and 1 kept from the lost book;" % own in out, row in h.read("acme")["contacts"], len(h.applied("acme") or ())), (0, True, True, own))
        (h.root / "chat.db").write_bytes(store)
        now = h.outside()
        check("and once it is back, it is hidden as before", ([9 in (seen or ()) for seen in now.values()], bool(answers) or now == listed), ([False] * 4, True))

    away, there = person_key(rig_suite.UNLISTED_MAIL), store
    for label, handles, answers, left, own in (
            ("a chat that is here", {"imessage": away, "iMessage": person_key(JANE)}, ("--drop", "#2,#62"), {"imessage": away}, "own"),
            ("a listed chat that is here", {"imessage": person_key(JANE), "iMessage": away}, ("--drop", "#2,#62"), {"iMessage": away}, "unlisted"),
            ("one, with a mail address", {"imessage": person_key(JANE), "iMessage": away, "mail": view.JANE_MAIL}, ("--drop", "#2,#62"),
             {"mail": view.JANE_MAIL, "iMessage": away}, "unlisted"),
            ("a typed name", {"imessage": "typed", "iMessage": away}, (), {"iMessage": away}, "unlisted")):
        h.put()
        h.move("acme")
        h.rewrite("acme", contacts=[*h.read("acme")["contacts"], {**contact("Two", "acme", ""), "handles": handles, "send": "auto"}])
        was = (h.seen("acme") or {}).get(9)
        h.lose_record("acme")
        h.sql("chat.db", "delete from chat where ROWID = 9")
        if "typed" in handles.values():
            h.refuses(label + " in the lost book", "contact 5 in the lost book", "acme")
            check("which the verb takes off", suite._run_pty_cli(["contact", "remove", "Two", "--channel", "imessage"], h.repo["acme"], h.env, [])[0], 0)
        out = h.ask("acme")[1]
        rc, _ = h.move("acme", *answers)
        check("a key that is away beside %s, in another spelling: the one stays, the other goes" % label, (
            "its contacts 5 have the key" in out, rc, [x["handles"] for x in h.read("acme")["contacts"] if x["name"] == "Two"]), (True, 0, [left]))
        (h.root / "chat.db").write_bytes(there)
        check("and its chat stays hidden, and is listed inside only if it was", (
            [9 in (seen or ()) for seen in h.outside().values()], was, (h.seen("acme") or {}).get(9)), ([False] * 4, own, own))

    h.put()
    h.move("acme")
    h.lose_record("acme")
    h.sql("chat.db", "delete from chat where ROWID = 5")
    out = h.ask("acme", *preview.ASK, "--drop", "2")[1]
    check("a group away that its contact goes on hiding is not said to open", ("they stay" in out, "a chat that entries 2 name" in out), (True, False))
    rc, _ = h.move("acme", "--drop", "2")
    (h.root / "chat.db").write_bytes(there)
    check("nor does it", (rc, [5 in (seen or ()) for seen in h.outside().values()]), (0, [False] * 4))

    h.put()
    h.put_old("acme", [])
    h.move("acme")
    h.run("acme", "allow", "#9")
    h.lose_record("acme")
    out = h.ask("acme")[1]
    check("a lost record beside an empty list: no answer is offered that would be refused", (
        "the lost book hid #9, which no entry names: with no entry to list it for, --drop all opens it" in out, "list each" in out), (True, False))

    h.put()
    h.move("acme")
    h.run("acme", "allow", "#9")
    h.lose_record("acme")
    cards = (h.root / "books/AddressBook-v22.abcddb").read_bytes()
    h.sql("books/AddressBook-v22.abcddb", "insert into ZABCDPHONENUMBER select 5, '%s'" % ANON, "delete from ZABCDPHONENUMBER where ZOWNER = 11")
    check("a chat the lost book hid by a card alone needs its own answer", "to settle before an apply: chats #14\n" in h.ask("acme", *preview.ASK, "--drop", "#9")[1], True)
    h.sql("chat.db", "delete from chat where ROWID = 14")
    out = " ".join(h.ask("acme", *preview.ASK, "--drop", "#9")[1].split())
    check("and where it is not in the store, the drop says it may open", (
        "another chat of the person in #9 that is not shown here" in out, "nothing to settle" in out, "#14" in out), (True, True, False))
    (h.root / "chat.db").write_bytes(there)
    (h.root / "books/AddressBook-v22.abcddb").write_bytes(cards)

    shared = contact("Shared", "acme", person_key(rig_suite.NAT8_HANDLE))
    h.put("public", "acme", "beta")
    h.put_book("public", [*view.BOOK["public"], shared])
    before = h.outside()
    h.lose_record("public")
    h.put_old("public", [*view.OLD["public"][:2], old("NatEight Card", "public")])
    out = h.ask()[1]
    check("a lost public book: a shared contact of a scope's stays, by its place, and the chat it hides is counted", (
        "note  contact 4 on the book names a confidential scope: it stays" in out, "would not list: 1\n" in out, "Shared" in out), (True, True, False))
    check("a session's count calls it no fault", "FAIL" in h.ask(terminal=False)[1], False)
    rc, out = h.move("open", "--drop", "3")
    check("and hides it after the apply too", (rc, shared in h.read("public")["contacts"], new_to(before, h.outside())), (0, True, set()))


def stop_cases(h: Host) -> None:
    """What the plan's file would do to others, and what this host could not keep."""
    h.put("public", "beta")
    both = {**view.BOOK["public"][2], "handles": {**view.BOOK["public"][2]["handles"], "whatsapp": "Both Listed"}}
    h.put_book("public", [*view.BOOK["public"][:2], both])
    check("a shared contact with a key of the plan's is named", "FAIL  the book would then close Both Listed, for every channel" in h.ask("acme")[1], True)
    h.refuses("a live contact the book would close", "would then close Both Listed", "acme")
    check("its chat let go, the list moves", (h.move("acme", "--drop", "3")[0], (h.seen("acme") or {})[8]), (0, "public"))
    h.put()
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [
        {"name": "Pat", "kind": "person", "scopes": ["acme"], "handles": {"mail": view.JANE_MAIL}},
        {"name": "Pat", "kind": "person", "scopes": ["acme"], "handles": {"whatsapp": "Pat", "imessage": SAM}}]}))
    h.refuses("a closed contact whose iMessage handle goes, back beside one of its name", "close Pat, for every channel (a name two contacts share): mend", "acme")
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [{**contact("Pager", "acme", ""), "handles": {"pager": "x"}}]}))
    h.refuses("a contact that would close iMessage outside", "contact 1 on the book, Pager, has a channel", "acme")
    h.put("acme", "beta")
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [{**view.ACCOUNT, "scopes": ["venture"]}], "contacts": []}))
    h.refuses("a public account that is no good", "iMessage account is closed", "open", "--drop", "3")
    h.put("acme", "beta")
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [contact("Pat Shared", "acme", "Pat Shared")]}))
    h.refuses("a shared contact of a scope's with a typed name", "contact 1 on the book names a confidential scope and has a handle that is no chat's key", "open", "--drop", "3")
    mixed = {**contact("Pat Shared", "acme", ""), "handles": {"imessage": person_key(ANON), "pager": "x"}}
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [mixed]}))
    out = h.ask()[1]
    check("one with a key and an unknown channel is told once, as a stop", ("FAIL  contact 1 on the book names" in out, "note  contact 1" in out), (True, False))

    h.put()
    (h.root / "books").rename(h.root / "books.away")
    h.refuses("no Contacts store, all let go", "no Contacts store", "acme", "--drop", "1,3")
    out = h.ask("acme")[1]
    check("which the preview says too, and offers no answer", ("FAIL  no Contacts store" in out, "--drop" in out), (True, False))
    h.put_book("acme", [contact("Jo", "acme", person_key(rig_suite.UNLISTED_MAIL))])
    h.seen("acme")  # this host remembers it
    h.lose_record("acme")
    out = h.ask("acme")[1]
    check("nor for what a lost book hid", ("which no entry names: each waits for a Contacts store" in out, "list each" in out), (True, False))
    (h.root / "books.away").rename(h.root / "books")
    h.put_book("acme", [{**contact("Fax", "acme", ""), "handles": {"fax": person_key("+1" + "5550009999")}}])
    h.seen("acme")  # this host remembers it
    h.lose_record("acme")
    out = h.ask("acme")[1]
    check("a lost book's key on an unknown channel is told once, as a stop", ("FAIL  contact 1 on the book, Fax, has a chat's key" in out, "its contacts 1" in out), (True, False))
    h.put()
    comms = h.config / "comms"
    comms.rename(h.root / "far")
    comms.symlink_to(h.root / "far")
    h.refuses("a comms folder that is a link", "its folder is a link", "acme")
    comms.unlink()
    if os.geteuid():  # root may write there all the same
        h.config.chmod(0o500)
        h.refuses("a config folder that can take no comms folder", "its folder cannot be made", "acme")
        h.config.chmod(0o700)
    (h.root / "far").rename(comms)
    h.put_book("acme", [])
    h.lose_record("acme")
    git = ["git", "-C", str(h.repo["acme"])]
    subprocess.run([*git, "add", "-f", ".regatta/comms.json"], env=h.env, check=True)
    h.refuses("a book file that git holds", "git tracks this scope's book file", "acme")
    h.book["acme"].unlink()
    h.refuses("one that git holds and the folder does not", "git tracks this scope's book file", "acme")
    subprocess.run([*git, "rm", "-q", "--cached", ".regatta/comms.json"], env=h.env, check=True)
    (h.repo["acme"] / ".git").rename(h.root / "git.away")
    check("a scope's folder in no checkout is no fault", "FAIL" in h.ask("acme")[1], False)
    (h.root / "git.away").rename(h.repo["acme"] / ".git")

    h.put("acme", "beta")
    work = {"name": "Sam Work", "kind": "person", "scopes": ["public"], "handles": {"imessage": person_key(SAM), "mail": view.JANE_MAIL}}
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [
        contact("Jane Example", "public", person_key(JANE)), work]}))
    said = "note  contact %d on the %s, closed %s"
    seen = said % (2, "book", "now, is live again after this") in h.ask()[1]
    rc, out = h.move("open", "--drop", "3")
    check("a contact that a scope's key had closed, back without its own: said", (
        seen, rc, said % (1, "book", "until now, is live again,") in out, h.read("public")["contacts"][0]["name"]), (True, 0, True, "Sam Work"))
    h.put()
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [{**work, "handles": {**work["handles"], "imessage": "Sam Sample"}}]}))
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [contact("Sam Sample", "acme", "Sam Sample")]}))
    check("in the preview of a scope's list too", (
        said % (1, "shared book", "now, is live again after this") in h.ask("acme")[1], said % (1, "shared book", "until now, is live again,") in h.move("acme")[1]), (True, True))


def shown_cases(h: Host) -> None:
    """A .gitignore of the scope's own that puts the book back in git's sight."""
    h.put()
    ignore = h.repo["acme"] / ".gitignore"
    for text in ("!/.regatta/comms.json\n", "!/.regatta/\n!/.regatta/**\n", "*\n!*/\n!*.json\n!*.md\n", "!.tmp-????????\n"):
        ignore.write_text(text)
        h.refuses("a .gitignore with %s" % text.split()[-1], "puts comms' files back in git's sight", "acme")
    rc, out, _ = suite._run_pty_cli(["contact", "add", "Pat", "--channel", "whatsapp"], h.repo["acme"], h.env, [])
    check("nor does a contact go there", (rc, "back in git's sight" in out or out, h.book["acme"].exists()), (2, True, False))
    reg = json.loads(h.registry.read_text())
    reg["scopes"]["acme"]["berths"] = [subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import commslib; "
                                                       "print(commslib.common.host_name())", str(suite.MOD / "lib")], env=h.env, capture_output=True, text=True).stdout.strip()]
    h.registry.write_text(json.dumps(reg))
    ignore.write_text("*\n!*/\n!*.md\n")
    check("a repo that lets in folders and its own kind of file: comms' state is written there each time", [
        subprocess.run([sys.executable, str(suite.TOOL), "contact", "propose", name, "--channel", "whatsapp"], cwd=h.repo["acme"], env=h.env,
                       stdin=subprocess.DEVNULL, capture_output=True).returncode for name in ("Pat One", "Pat Two", "Pat Three")], [0, 0, 0])
    ignore.unlink()
    exclude = h.repo["acme"] / ".git/info/exclude"
    lines = "/.regatta/comms.json\n/.regatta/.tmp-*\n"
    exclude.write_text(lines + "!*.json\n")
    check("a line of info/exclude after comms' own is named by the preview", "FAIL  a line of this scope's repo" in h.ask("acme")[1], True)
    h.refuses("a line of info/exclude after comms' own", "puts comms' files back in git's sight", "acme")
    exclude.write_text("!*.json\n")
    wide = h.root / "login/.gitignore"
    wide.parent.mkdir()
    wide.write_text("!.tmp-*\n")
    subprocess.run(["git", "-C", str(h.repo["acme"]), "config", "core.excludesFile", str(wide)], env=h.env, check=True)
    ignore.write_text("!/.regatta/\n")
    fake = h.root / "bin-git"
    fake.mkdir()
    (fake / "git").write_text("#!/bin/sh\ncase \"$*\" in *--no-index*) exit 128 ;; esac\nexec '%s' \"$@\"\n" % shutil.which("git"))
    (fake / "git").chmod(0o755)
    path, h.env["PATH"] = h.env["PATH"], "%s:%s" % (fake, h.env["PATH"])
    h.refuses("a git that does not answer", "git does not say whether it would see", "acme")
    h.env["PATH"] = path
    check("a line comms' own outranks, the login's file and one for the folder alone are no fault", (
        h.move("acme")[0], h.ignored("comms.json"), h.ignored(".tmp-abc")), (0, True, True))


def nested_cases(h: Host) -> None:
    """A scope whose first folder is no checkout's top: comms' git exclude does not reach its book there."""
    h.put()
    inner = h.repo["acme"] / "work"
    shutil.copytree(h.repo["acme"] / ".regatta", inner / ".regatta")
    reg = json.loads(h.registry.read_text())
    reg["scopes"]["acme"]["repos"].insert(0, str(inner))
    h.registry.write_text(json.dumps(reg))
    h.repo["acme"], h.old["acme"], h.book["acme"] = inner, inner / ".regatta/imessage-rig.json", inner / ".regatta/comms.json"
    h.refuses("a scope's folder inside another checkout", "lies inside another checkout", "acme")


def anchor_cases(h: Host) -> None:
    """A scope's first folder that is another scope's too, that no git holds, or whose git has its exclude file under an accented name."""
    sys.path.insert(0, str(suite.MOD / "lib"))
    from commslib import comms_state as state
    first, start = h.repo["acme"], h.registry.read_text()

    def anchor(folder: Path, **repos: list[str]) -> None:
        reg = json.loads(start)
        for scope, held in repos.items():
            reg["scopes"][scope]["repos"] = held
        h.registry.write_text(json.dumps(reg))
        h.old["acme"], h.book["acme"] = folder / ".regatta/imessage-rig.json", folder / state.SCOPE_BOOK_REL

    h.put()
    h.old["acme"].unlink()
    h.repo["acme"] = h.root / "acme-two"
    rig_suite.git_init(h.repo["acme"], h.root / "gitconfig")
    anchor(first, acme=[str(first), str(h.repo["acme"])], beta=[str(first), str(h.repo["beta"])])
    check("a folder two scopes keep a book in: the preview says so", "FAIL  the scope's anchor checkout is another confidential scope's too" in h.ask("acme")[1], True)
    h.refuses("and the apply refuses", "is another confidential scope's too", "acme")

    h.registry.write_text(start)
    h.put()
    h.repo["acme"] = h.root / "plain/acme"
    shutil.copytree(first / ".regatta", h.repo["acme"] / ".regatta")
    anchor(h.repo["acme"], acme=[str(h.repo["acme"]), str(first)])
    path, h.env["PATH"] = h.env["PATH"], str(h.root / "no-git")
    check("a folder in no checkout moves on a host with no git", (h.move("acme")[0], bool(h.applied("acme"))), (0, True))
    h.env["PATH"] = path

    for name in ("plain", "caf\u00e9"):
        top, tree = h.root / ("main-" + name), h.root / ("tree-" + name)
        rig_suite.git_init(top, h.root / "gitconfig")
        subprocess.run(["git", "-C", str(top), "worktree", "add", "-q", str(tree), "-b", "side"], env=h.env, check=True, timeout=15)
        (top / ".git/info").mkdir(exist_ok=True)
        (top / ".git/info/exclude").write_text("".join(line + "\n" for line in (*state.BOOK_KEPT_OUT, "!*.json")))
        check("a worktree of %s, whose exclude file lets the book back in: said before a write" % ascii(name),
              "back in git's sight" in (state.book_in_sight(tree, written=False) or ""), True)


def moved_cases(h: Host) -> None:
    """Whatever the plan read has moved since."""
    h.put()
    token = h.token("acme")
    h.put_old("acme", view.OLD["acme"][:2])
    h.refuses("the old list", "not the plan as it stands", "acme", token=token)
    h.put()
    h.sql("chat.db", "update chat set chat_identifier = 'grp_other' where ROWID = 5", "update chat set chat_identifier = 'grp_acme' where ROWID = 16")
    h.refuses("the chat an entry lists", "not the plan as it stands", "acme", token=token)
    h.put()
    h.sql("chat.db", "update chat set chat_identifier = 'grp_acme' where ROWID = 5", "update chat set chat_identifier = 'grp_climb_2' where ROWID = 16")
    h.put_book("acme", [])
    h.lose_record("acme")
    h.refuses("the book", "not the plan as it stands", "acme", token=token)
    h.put()
    h.book["acme"].write_text(json.dumps({"v": 1, "scope": "acme", "accounts": [], "contacts": [contact("Sam Sample", "acme", "Sam Sample")]}))
    before = h.token("acme")
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [
        {"name": "Sam Work", "kind": "person", "scopes": ["public"], "send": "auto", "handles": {"imessage": "Sam Sample", "mail": view.JANE_MAIL}}]}))
    h.refuses("the shared book, whose contact the move would bring back", "not the plan as it stands", "acme", token=before)
    h.put("acme", "beta")
    both = {"name": "Sam Work", "kind": "person", "scopes": ["public"], "send": "auto", "handles": {"imessage": person_key(SAM), "mail": view.JANE_MAIL}}
    h.book["public"].write_text(json.dumps({"v": 1, "accounts": [], "contacts": [both]}))
    rows = h.read("acme")["contacts"]
    h.rewrite("acme", contacts=[*rows, {"name": "Mail", "kind": "person", "scopes": ["acme"], "handles": {"mail": view.JANE_MAIL}}])
    before = h.token("open", "--drop", "3")
    h.rewrite("acme", contacts=rows)
    h.refuses("a scope's book, which alone still closed that contact", "not the plan as it stands", "open", "--drop", "3", token=before)
    h.put()
    state = h.root / "state/imessage-rig"
    state.mkdir(parents=True, exist_ok=True)
    mark = h.root / "step"
    asked, held = Path(str(mark) + ".asked"), Path(str(mark) + ".in")
    with open(state / "lists.lock", "a") as lock:  # the rig's `allow` on the old list, halfway
        fcntl.flock(lock, fcntl.LOCK_EX)
        run = h.step(str(mark), token)
        while not asked.exists() and run.poll() is None:
            time.sleep(0.05)
        time.sleep(0.5)  # with nothing in its way it is past the lock at once
        waits = asked.exists() and not held.exists()
        h.put_old("acme", [*view.OLD["acme"], old("Harbour", "acme", "grp_harbour_64")])
    said = run.communicate(timeout=60)[0]
    check("an edit of the old list under way is waited for, and then the plan has moved", (waits, held.exists(), run.returncode, "not the plan" in said, h.applied("acme")),
          (True, True, 2, True, None))


CASES = (order_cases, drop_cases, twin_cases, shared_name_cases, cut_cases, lost_cases, stop_cases, shown_cases, nested_cases, anchor_cases, moved_cases)


def on_a_host(root: Path, case: Callable[[Host], None]) -> tuple[list[tuple[str, object, object]], str]:
    root.mkdir()
    h = Host(root)
    case(h)
    return preview.results, "".join(h.heard + h.said)


def run_tests(root: Path, names: list[str], cases: tuple[Callable[[Host], None], ...] = CASES, word: str = "apply") -> None:
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    chosen = [(root / ("%s-%d" % (word, n)), f) for n, f in enumerate(cases) if not names or f.__name__ in names]
    with multiprocessing.get_context("fork").Pool(len(chosen), maxtasksperchild=1) as pool:
        done = pool.starmap(on_a_host, chosen, chunksize=1)
    for found, _ in done:
        for one in found:
            suite.check(*one)
    heard = "".join(x for _, x in done)
    keys = [r["handles"]["imessage"] for rows in view.BOOK.values() for r in rows]
    suite.check("no output holds a key, a number or an address",
                [x for x in (*keys, *rig_suite.SECRETS, view.SAM_MAIL) if x.rsplit(":", 1)[-1] in heard], [])


def main(cases: tuple[Callable[[Host], None], ...] = CASES, word: str = "apply") -> None:
    if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
        return run_tests(Path(sys.argv[1]), sys.argv[2:], cases, word)
    with tempfile.TemporaryDirectory(prefix="comms-apply-") as made:
        root = Path(made).resolve()
        suite._prepare_standalone_env(root)
        run_tests(root, sys.argv[1:], cases, word)


if __name__ == "__main__":
    main()
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))

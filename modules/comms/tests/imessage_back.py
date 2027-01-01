"""`comms migrate --rig imessage --rollback` on imessage-rig's synthetic host, through the real CLIs: after each way back, what every
caller sees is held against what the preview named."""
from __future__ import annotations

import json
import re
import shutil
import sys
from typing import Any, cast

import comms as suite
import imessage_apply as going
from imessage_apply import ANON, SAM, Host, new_to
from imessage_preview import check, contact, old, person_key, rig_suite, view

ASK = ("migrate", "--rig", "imessage", "--rollback", "--check")
GO = ("migrate", "--rig", "imessage", "--rollback", "--apply", "--plan")
CARDS = "books/AddressBook-v22.abcddb"


def words(*accept: str) -> list[str]:
    return [x for word in accept for x in ("--accept", word)]


def ask(h: Host, caller: str = "open", *accept: str, **how: bool) -> str:
    return h.ask(caller, *ASK, *words(*accept), **how)[1]


def waits(h: Host, caller: str = "open") -> list[str]:
    """The word each change is accepted by, in the order shown. A refusal or a traceback, which has no plan line, is never "none"."""
    out = ask(h, caller)
    return [x.strip("'") for x in re.findall(r"  --accept[ =](.*)$", out, re.M)] if re.search(r"^plan  [a-z]+$", out, re.M) else ["no plan"]


def arrives(h: Host, n: int, address: str, owner: int) -> None:
    """A chat `#n` with a new address of that card's."""
    h.sql(CARDS, "insert into ZABCDEMAILADDRESS values (%d, '%s')" % (owner, address))
    h.sql("chat.db", "insert into chat values (%d, 'any;-;%d', 45, '%s', null, 'iMessage')" % (n, n, address), "insert into handle values (%d, '%s')" % (n, address),
          "insert into chat_handle_join values (%d, %d)" % (n, n))


def stale(h: Host, label: str, caller: str, arrival: tuple[int, str, int]) -> None:
    """A token from before that chat arrived is refused, with every word accepted that the preview asked for."""
    words = waits(h, caller)
    token = re.findall(r"plan  (\w+)", ask(h, caller, *words))[0]
    arrives(h, *arrival)
    check(label + ": no item tells of it", waits(h, caller), words)
    refuses(h, label, "not the way back as it stands", caller, *words, token=token)


def go(h: Host, caller: str = "open", *accept: str, token: str = "") -> tuple[int, str]:
    token = token or (re.findall(r"^plan  ([a-z]+)$", ask(h, caller, *accept), re.M) or ["none"])[0]
    rc, out, _ = suite._run_pty_cli([*GO, token, *words(*accept)], h.repo[caller], h.env, [])
    h.heard.append(out)
    return rc, out.replace("\r\n", "\n")


def refuses(h: Host, label: str, said: str, caller: str = "open", *accept: str, token: str = "") -> None:
    before = h.files()
    rc, out = go(h, caller, *accept, token=token)
    check(label + ": refused, with nothing written", (rc, said in out or out, h.files() == before), (2, True, True))


def back(h: Host, label: str, caller: str, *accept: str) -> dict[str, view.Seen]:
    """Go back. Each chat that a caller sees or reads since must stand in the preview."""
    before, said = h.all_seen(), ask(h, caller, *accept)
    rc, out = go(h, caller, *accept)
    after = h.all_seen()
    named = {int(n) for x in said.splitlines() if x.endswith("  accepted") for n in re.findall(r"#(\d+)", x)}
    opened = {n for who, seen in after.items() for n, tier in (seen or {}).items()
              if (before[who] or {}).get(n, "") in ("", "unlisted") and tier != (before[who] or {}).get(n)}
    check(label + ": it goes back, and what opens was named", (rc, opened - named), (0, set()))
    record = h.read({"open": "public"}.get(caller, caller))["switched"]["imessage"]
    check(label + ": the record alone says so", record, {"v": 1, "source": "legacy"})
    return after


def moved(h: Host) -> dict[str, view.Seen]:
    h.put()
    before = h.all_seen()
    for caller, answers in (("acme", ()), ("beta", ()), ("open", ("--drop", "3"))):
        h.move(caller, *answers)
    return before


def unedited_cases(h: Host) -> None:
    before, start = moved(h), {unit: path.read_bytes() for unit, path in h.old.items()}
    held = {unit: h.read(unit) for unit in h.book}
    refuses(h, "a scope's list while the public one is on the book", "it goes back first", "acme")
    check("only the entry that was let go waits", waits(h), ["3"])
    check("a session is told how many, with no token", ask(h, terminal=False).splitlines()[1:], [
        "note  every host that shares this book reads its own old list again: ask --rollback --check on each of them first",
        "      0 chats, 1 old entries and 0 contacts to accept", "      each is shown at the owner's terminal"])
    refuses(h, "a change not accepted", "changes to accept first")
    refuses(h, "a word that stands for none", "nothing here waits for --accept 2", "open", "2")
    refuses(h, "the token of other words", "with these words accepted", "open", "3", token=re.findall(r"plan  (\w+)", ask(h))[0])
    refuses(h, "a move's own token", "not the way back as it stands", "open", "3", token="b" * 16)
    for label, args, terminal in (("a session", (*GO, "b" * 16), False), ("a session's word", (*ASK, "--accept", "3"), False), ("no token", GO[:-1], True),
                                  ("a move's answers", (*ASK, "--drop", "3"), True), ("no rig", ("migrate", "--rollback", "--check"), True),
                                  ("a word on a move", (*going.preview.ASK, "--accept", "3"), True)):
        rc, out = h.ask("open", *args, terminal=terminal, attended=True)
        check("%s: refused" % label, (rc, "refused" in out), (2, True))
    check("the public list back: the same access as before", back(h, "public", "open", "3") == before, True)
    for unit in ("acme", "beta"):
        check("%s has nothing to accept" % unit, "nothing to accept\n" in ask(h, unit), True)
        check("%s's list back: the same access as before" % unit, back(h, unit, unit) == before, True)
    check("nothing else in a book has changed", {unit: {**h.read(unit), "switched": 0} for unit in h.book}, {unit: {**x, "switched": 0} for unit, x in held.items()})
    check("nor an old list", {unit: path.read_bytes() for unit, path in h.old.items()}, start)
    check("this host remembers no list on the book", json.loads(h.memory.read_text())["imessage"], [])
    rc, out = h.ask("acme", *ASK)
    check("a second way back has nowhere to go", (rc, out), (0, "ok    imessage: this list is on its old list\n"))
    check("and check owes the move, as for one never moved", "is not on the book: comms migrate" in h.run("acme", "check")[1], True)


def edited_cases(h: Host) -> None:
    """A scope's list, edited on the book: added, taken off, and each again with its chat gone from the store."""
    moved(h)
    back(h, "public", "open", "3")
    for ref in ("#9", "#6"):
        h.run("acme", "allow", ref)
    for name in ("Acme launch", "Both Listed"):
        check("taken off on the book: " + name, h.run("acme", "disallow", name)[0], 0)
    there = (h.root / "chat.db").read_bytes()
    h.sql("chat.db", "delete from chat where ROWID in (5, 6)")
    out = ask(h, "acme")
    names = {n: c["name"] for n in (6, 9) for c in h.read("acme")["contacts"] if c["handles"]["imessage"] == person_key(
        {6: rig_suite.YARA_PHONE, 9: rig_suite.UNLISTED_MAIL}[n])}
    check("each is named, its chat here or not", waits(h, "acme"), ["2", "3", names[9], names[6]])
    check("with what it does", ("entry 2, Acme launch, is not on the book, or not all it stands for: it may list a chat that is not shown here now" in out,
                                "entry 3, Both Listed, is not on the book, or not all it stands for: it would list #8" in out,
                                "%s did not come from the old list; #9 would be listed no more; #9 would be seen outside this scope" % names[9] in out,
                                "%s did not come from the old list; no chat of it is here to compare: it may be seen outside" % names[6] in out), (True,) * 4)
    refuses(h, "all but one accepted", "changes to accept first", "acme", "2,3", names[9])
    token = re.findall(r"plan  (\w+)", ask(h, "acme", "2", "3", names[9], names[6]))[0]
    h.run("acme", "allow", "#10")
    refuses(h, "a book edited since the preview", "not the way back as it stands", "acme", "2", "3", names[9], names[6], token=token)
    h.run("acme", "disallow", "NatEight Card")
    back(h, "acme, edited", "acme", "2", "3", names[9], names[6])
    (h.root / "chat.db").write_bytes(there)
    seen = h.all_seen()
    check("the old list is what is read, once the chats are back too", ([(seen["acme"] or {})[n] for n in (5, 6, 8, 9)], {5, 8} & set(seen["open"] or ()), {6, 9} - set(seen["open"] or ())),
          (["own", "unlisted", "own", "unlisted"], set(), set()))

    h.put_old("acme", [*view.OLD["acme"][:2], old("Harbour", "acme", "grp_harbour_64")])
    before = h.all_seen()
    check("the old list edited, and moved again: a fresh plan of it", (h.move("acme")[0], sorted((h.applied("acme") or {}).values()), h.all_seen() == before), (0, [1, 1, 2, 3], True))
    check("and back again, with nothing to accept", (waits(h, "acme"), back(h, "acme, again", "acme") == before), ([], True))


def left_cases(h: Host) -> None:
    """One of a person's two addresses, taken off and then gone from the store: the record alone still tells of it."""
    there = (h.root / "chat.db").read_bytes()
    moved(h)
    back(h, "public", "open", "3")
    check("Sam's number is taken off", h.run("acme", "disallow", "#4")[0], 0)
    h.sql("chat.db", "delete from chat where ROWID in (4, 63)")
    check("the entry it came from waits", waits(h, "acme"), ["1"])
    h.put_old("acme", [*view.OLD["acme"], old("Harbour", "acme", "grp_harbour_64")])
    check("an old list changed since: its places are not the record's, and what is here is compared", waits(h, "acme"), ["4"])

    (h.root / "chat.db").write_bytes(there)
    h.put()
    check("acme moves again", h.move("acme", "--drop", "#61")[0], 0)
    check("a chat let go by itself at the move: the record holds its entry's place alone", h.read("acme")["switched"]["imessage"]["let_go"], [1])
    check("and the entry waits", (waits(h, "acme"), "it would list #61" in ask(h, "acme")), (["1"], True))
    h.sql("chat.db", "delete from chat where ROWID = 61")
    check("its chat here or not", waits(h, "acme"), ["1"])
    (h.root / "chat.db").write_bytes(there)


def beyond_cases(h: Host) -> None:
    """What the public way back opens inside a scope, and past the caller who asks: told of, and never by a number."""
    work = "jane.work" + rig_suite.AT + rig_suite.DOMAIN
    arrives(h, 70, work, 1)
    there = (h.root / "chat.db").read_bytes()
    h.sql("chat.db", "delete from chat where ROWID in (62, 70)")
    moved(h)
    (h.root / "chat.db").write_bytes(there)
    check("acme lists a third address of Jane's", h.run("acme", "allow", "#70")[0], 0)
    h.put_old("public", [old("jane example", "public"), *view.OLD["public"]])
    check("an entry that says here what the one before it does waits too, where it lists more there", waits(h), ["1", "2", "4"])
    h.put_old("public", view.OLD["public"])
    stale(h, "a new chat an entry would list in acme", "open", (73, "jane.more" + rig_suite.AT + rig_suite.DOMAIN, 1))
    (h.root / "chat.db").write_bytes(there)
    before, out = h.all_seen(), ask(h)
    check("so her second is hidden here, and the entry that would list it in acme waits", (waits(h), "#62" in out, "#70" in out), (["1", "3"], False, False))
    check("which it does", (go(h, "open", "1", "3")[0], (before["acme"] or {}).get(62), (h.seen("acme") or {}).get(62)), (0, "unlisted", "public"))

    nat = person_key(rig_suite.NAT8_HANDLE)
    for lister, scopes, waiting in (("beta", ["acme"], True), ("acme", ["acme", "beta"], True), ("beta", ["beta"], False)):
        for unit in h.book:
            h.book[unit].unlink(missing_ok=True)
        moved(h)
        check("%s lists #10" % lister, h.run(lister, "allow", "#10")[0], 0)
        h.rewrite("public", contacts=[*h.read("public")["contacts"], {**contact("Secret Buyer", "acme", nat), "scopes": scopes}])
        before = h.all_seen()
        check("a shared contact naming %s beside it" % " and ".join(scopes), (waits(h), "#10" in ask(h)), (["3", *["contact 5"] * waiting], False))
        rc, _ = go(h, "open", "3", *["contact 5"] * waiting)
        check("and only then does it open in %s" % lister, (rc, (before[lister] or {}).get(10) != (h.seen(lister) or {}).get(10)), (0, waiting))
    moved(h)
    h.rewrite("public", contacts=[*h.read("public")["contacts"], contact("Secret Buyer", "beta", nat)])
    h.rewrite("beta", contacts=[*h.read("beta")["contacts"], contact("Nat", "beta", nat)])
    h.sql("chat.db", "delete from chat where ROWID = 10")
    check("with the chat gone too, the scope's own key speaks for it", waits(h), ["3"])
    h.rewrite("public", contacts=[*h.read("public")["contacts"][:-1], contact("Secret Buyer", "acme", nat)])
    check("and another scope's does not", waits(h), ["3", "contact 5"])
    (h.root / "chat.db").write_bytes(there)


def quiet_cases(h: Host) -> None:
    """What an entry, a contact or a token could pass over in silence."""
    sam, nat = person_key(rig_suite.SAM_PHONE), person_key(rig_suite.NAT8_HANDLE)
    there = (h.root / "chat.db").read_bytes()
    moved(h)
    start = h.read("public")["contacts"]
    for label, more in (("no key", {"pager": "x"}), ("another chat's key", {"iMessage": nat})):
        h.rewrite("public", contacts=[*start, {**contact("Secret Buyer", "acme", sam), "handles": {"imessage": sam, **more}}])
        check("a shared contact with a key that stays hidden, and %s" % label, waits(h), ["3", "contact 4"])
        refuses(h, label + " not accepted", "changes to accept first", "open", "3")

    h.put("public")
    h.put_old("public", view.OLD["public"])
    h.rewrite("public", contacts=[*view.BOOK["public"], contact("Secret Buyer", "acme", view.group_key("grp_acme"))])
    check("a scope that never moved names the group in its old list", "contact 4" in waits(h), False)
    h.sql("chat.db", "delete from chat where ROWID = 5")
    check("and hides it, its chat here or not", "contact 4" in waits(h), False)
    all_of = waits(h)
    token = re.findall(r"plan  (\w+)", ask(h, "open", *all_of))[0]
    h.sql("chat.db", "delete from chat where ROWID = 9")
    h.sql("chat.db", "insert into chat values (70, 'any;-;70', 45, '%s', null, 'iMessage')" % ("new.one" + rig_suite.AT + rig_suite.DOMAIN),
          "insert into handle values (70, '%s')" % ("new.one" + rig_suite.AT + rig_suite.DOMAIN), "insert into chat_handle_join values (70, 70)")
    refuses(h, "as many chats, and not the same ones", "not the way back as it stands", "open", *all_of, token=token)
    (h.root / "chat.db").write_bytes(there)

    h.put()
    h.put_old("public", [*view.OLD["public"][:2], old("Twin", "public")])
    h.move("acme"), h.move("beta")
    check("a twin bound for all", h.move("open", "--bind", "3=#18", "--drop", "#17")[0], 0)
    check("its chat is what the old list lists no more", "the book lists #18, and the old list does not" in ask(h), True)
    h.run("acme", "allow", "#17")
    check("and once a scope lists the other, one that is shown no more", ("the book lists #18, which would not be shown here" in ask(h), waits(h)), (True, ["3"]))
    back(h, "a twin hidden by name again", "open", "3")
    check("which it is not", 18 in (h.seen("open") or {}), False)

    h.put()
    h.put_old("public", [*view.OLD["public"][:2], old("Twin", "public")])
    h.move("acme"), h.move("beta")
    check("an entry bound to a chat it never named", h.move("open", "--bind", "3=#9", "--drop", "#17,#18")[0], 0)
    check("that key is in the record", h.read("public")["switched"]["imessage"]["bound"], [person_key(rig_suite.UNLISTED_MAIL)])
    h.sql("chat.db", "delete from chat where ROWID = 9")
    out = ask(h)
    check("and it is told of, its chat here or not", ("with no chat here to compare, and the old list may not" in out, waits(h)), (True, ["3"]))
    (h.root / "chat.db").write_bytes(there)

    moved(h)
    h.put_old("public", [*view.OLD["public"][:2], old("both listed", "public"), old("Both Listed", "public")])
    h.put_old("acme", view.OLD["acme"][:2])
    h.sql("chat.db", "delete from chat where ROWID = 8")
    check("one name in two spellings, its chat gone: each waits", waits(h), ["3", "4"])
    bare: Any = {"kind": "person", "scope": "public"}
    h.put_old("public", [*view.OLD["public"][:2], {"name": "Old Row", "scope": "public"}, cast(Any, "Sam"), bare, bare])
    check("entries the rig does not take, in a list edited since, are passed over", (h.ask("open", *ASK)[0], waits(h)), (1, []))
    (h.root / "chat.db").write_bytes(there)


def repeat_cases(h: Host) -> None:
    """An entry that repeats another is passed over only where the other lists what it would. And what a token holds of the
    chats behind an item that names none."""
    there = (h.root / "chat.db").read_bytes()

    def goes(rows: list[Any], *answers: str) -> None:
        (h.root / "chat.db").write_bytes(there)
        h.put()
        h.put_old("public", rows)
        h.put_old("acme", view.OLD["acme"][:2])
        h.move("acme"), h.move("beta")
        check("the public list moves", h.move("open", *answers)[0], 0)

    two = view.OLD["public"][:2]
    goes([*two, old("both listed", "public"), old("Both Listed", "public")], "--drop", "3,4,#8")
    h.sql("chat.db", "delete from chat where ROWID = 8")
    check("two spellings let go at the move, the chat gone: each waits", waits(h), ["3", "4"])
    goes([*two, old("jane example", "public")])
    check("unedited, a second spelling waits for nothing", waits(h), [])
    goes([*two, {"name": "Twin", "kind": "crowd", "scope": "public"}, old("Twin", "public")], "--drop", "3,4,#17,#18")
    check("one beside a closed entry of its name waits", waits(h), ["4"])
    goes([*two, old("Both Listed", "public")], "--bind", "1=#9")
    h.sql("chat.db", "delete from chat where ROWID in (2, 62)")
    check("a chat an entry lists itself is not told of as bound", "with no chat here to compare" in ask(h), False)

    new = "new.one" + rig_suite.AT + rig_suite.DOMAIN
    for label, handles in (("no key", {"pager": "x"}), ("a key", {"imessage": person_key(rig_suite.NAT8_HANDLE)})):
        (h.root / "chat.db").write_bytes(there)
        moved(h)
        h.rewrite("public", contacts=[*h.read("public")["contacts"], {**contact("Secret Buyer", "acme", "x"), "handles": handles}])
        stale(h, "a new chat behind a shared contact with %s" % label, "open", (70, new, 6))  # that key's own card
    (h.root / "chat.db").write_bytes(there)
    moved(h)
    back(h, "public", "open", "3")
    h.rewrite("acme", contacts=[*h.read("acme")["contacts"], contact("Typed", "acme", "Typed")])
    stale(h, "a new chat behind a scope's contact with no key", "acme", (70, new, 6))

    (h.root / "chat.db").write_bytes(there)
    h.put()
    h.put_old("acme", [*view.OLD["acme"], view.OLD["acme"][2]])
    before = h.all_seen()
    check("a scope's list with one entry twice moves", h.move("acme")[0], 0)
    check("unedited, the second waits for nothing", (waits(h, "acme"), back(h, "one entry twice", "acme") == before), ([], True))


def card_cases(h: Host) -> None:
    """Cards that changed since the move, chats bound past the old list, and a contact that only hides."""
    moved(h)
    back(h, "public", "open", "3")
    kept = (h.root / CARDS).read_bytes()
    h.sql(CARDS, "update ZABCDRECORD set ZFIRSTNAME = 'Samuel' where Z_PK = 2", "insert into ZABCDRECORD values (30, 'Sam', 'Sample', null)",
          "insert into ZABCDPHONENUMBER select 30, '%s'" % ANON, "delete from ZABCDPHONENUMBER where ZOWNER = 11")
    out = ask(h, "acme")
    check("a card renamed, its name on another's: the chats that open, and the one the old entry reaches now", (
        waits(h, "acme"), "chat #14 would be listed by the old list" in out, "chat #4 would be seen outside" in out), (["#4", "#14", "#61", "#63"], True, True))
    back(h, "a card renamed", "acme", "#4,#14", "#61,#63")

    (h.root / CARDS).write_bytes(kept)
    h.put()
    h.move("acme", "--bind", "1=#9")
    check("a chat bound to an entry that never reached it", waits(h, "acme"), ["#9"])
    there = (h.root / "chat.db").read_bytes()
    h.sql("chat.db", "delete from chat where ROWID in (4, 9, 63)")
    names = [c["name"] for c in h.read("acme")["contacts"] if c["handles"]["imessage"] in (person_key(SAM), person_key(rig_suite.UNLISTED_MAIL))]
    check("a person's chat that is gone: whether the old list still hides it is not known", sorted(waits(h, "acme")), sorted(names))
    (h.root / "chat.db").write_bytes(there)

    h.put()
    h.move("acme")
    row = {**contact("Aside", "acme", ""), "handles": {"iMessage": person_key(rig_suite.UNLISTED_MAIL)}}
    h.rewrite("acme", contacts=[*h.read("acme")["contacts"], row, contact("Typed, by hand", "acme", "Typed")])
    out = ask(h, "acme")
    check("a contact that only hides, and one with no key", (waits(h, "acme"), "Aside did not come from the old list; #9 would be seen outside" in out,
                                                            "Typed, by hand has no chat's key and closes iMessage outside this scope, which would open" in out),
          (["Aside", "Typed, by hand"], True, True))
    rc, _ = go(h, "acme", "aside", "Typed, by hand")
    check("accepted by name, a comma in it too, and never turned into an entry", (rc, (h.seen("acme") or {}).get(9), h.old["acme"].read_text().count("name")), (0, "unlisted", 3))

    h.sql(CARDS, "insert into ZABCDRECORD values (31, 'Twin', '', null)")
    h.put()
    h.put_old("acme", [old("Twin", "acme")])
    before = h.all_seen()
    h.move("acme", "--bind", "1=#17,#18")
    out = ask(h, "acme")
    check("a twin bound: hidden by the old list, and listed by it no more", ("note  the book lists #17, #18, and the old list does not" in out, "nothing to accept\n" in out), (True, True))
    check("and unedited it is as before the move", back(h, "a twin", "acme") == before, True)
    h.put_old("acme", [view.OLD["acme"][1], {"kind": "person", "scope": "acme"}])
    h.put_book("acme", [view.BOOK["acme"][1], contact("Typed", "acme", "Typed")])
    out = ask(h, "acme")
    check("where an old entry with no name closes iMessage again, a contact with no key opens nothing", (waits(h, "acme"), "entries 2 have no name" in out), ([], True))
    h.put_book("acme", view.BOOK["acme"][1:2])
    h.sql("chat.db", "update chat set display_name = '-Harbour' where ROWID = 64")
    h.run("acme", "allow", "#64")
    out = ask(h, "acme")
    check("a name that starts with a dash is shown as it can be typed", ("  --accept=-Harbour\n" in out, "nothing to accept any more" in h.ask(
        "acme", *ASK, "--accept=-Harbour")[1]), (True, True))
    (h.root / "books").rename(h.root / "books.away")
    h.put_old("acme", view.OLD["acme"][1:2])
    h.put_book("acme", [view.BOOK["acme"][0]])
    refuses(h, "no Contacts store, and a person listed on the book alone", "which other chats the people this scope lists on the book hide", "acme", *waits(h, "acme"))
    h.put_old("acme", view.OLD["acme"])
    h.put_book("acme", view.BOOK["acme"])
    refuses(h, "no Contacts store", "no Contacts store was found", "acme", *waits(h, "acme"))


def second_cases(h: Host) -> None:
    """A second host with an old list of its own, on the shared book of the first."""
    moved(h)
    here = h.config, h.memory
    h.config, h.memory = h.root / "config-2", h.root / "config-2/comms/on-book.json"
    shutil.copytree(here[0], h.config)
    (h.config / "comms/book.json").unlink()
    (h.config / "comms/book.json").symlink_to(h.book["public"])
    h.env.update(REGATTA_CONFIG=str(h.config), REGATTA_STATE=str(h.root / "state-2"))
    first, h.old["public"] = h.old["public"], h.config / "imessage-rig/config.json"
    rows = [old("Climbing", "public", "grp_climbing"), old("Yara Example", "public"), old("Jane Example", "public")]
    h.put_old("public", rows)
    check("its own list, whose places are not the ones applied: what the book lacks", waits(h), ["2"])
    h.run("open", "disallow", "Climbing")
    out = ask(h)
    check("a chat taken off the book is named where the list still has it", (waits(h), "entry 1, Climbing, is not on the book, or not all it stands for: it would list #3" in out),
          (["1", "2"], True))
    there = (h.root / "chat.db").read_bytes()
    h.sql("chat.db", "delete from chat where ROWID in (2, 3, 62)")
    check("a group's by its id where its chat is gone, and a person's where nothing tells", waits(h), ["1", "2", "3"])
    (h.root / "chat.db").write_bytes(there)
    h.run("open", "allow", "#9")
    added = h.read("public")["contacts"][-1]["name"]
    check("and a contact the book has since", waits(h), ["1", "2", added])
    h.put_old("public", rows[1:])
    there = (h.root / "chat.db").read_bytes()
    h.run("open", "allow", "#3")
    h.sql("chat.db", "delete from chat where ROWID = 3")
    check("one that came with the first host's list, its chat gone: noted", ("note  the book lists Climbing, with no chat here to compare" in ask(h), "Climbing" in waits(h)), (True, False))
    (h.root / "chat.db").write_bytes(there)
    h.run("open", "disallow", "Climbing")
    h.old["public"].write_text(json.dumps({"ideas": {"inbox": str(h.root / "inbox")}}))
    check("with no old list there, that is said", ("note  there is no old list on this host: nothing stays listed" in ask(h), waits(h)), (True, [added]))
    h.put_old("public", rows)
    after = back(h, "the second host", "open", "1", "2", added)
    check("each host reads its own again: the second", {n for n, tier in (after["open"] or {}).items() if tier == "public"}, {2, 3, 6, 62})
    h.env.update(REGATTA_CONFIG=str(here[0]), REGATTA_STATE=str(h.root / "state"))
    h.old["public"] = first
    check("and the first", {n for n, tier in (h.seen("open") or {}).items() if tier == "public"}, {2, 3, 62})


def held_up_cases(h: Host) -> None:
    """The way back where the book is not in force, and beside lists that hide."""
    before = moved(h)
    h.memory.write_text("{")
    check("a memory that does not read refuses the list", h.run("open", "chats")[0], 2)
    rc, out = go(h, "open", "3")
    check("and leaves the way back open, by the record", (rc, "ok    imessage" in out, "note  comms/on-book.json" in out), (0, True, True))
    h.memory.unlink()
    check("with the same access", h.all_seen() == before, True)
    h.memory.write_text("{")
    h.book["public"].unlink()
    out = h.ask("open", *ASK)[1]
    check("with no book there, the memory is what is to mend", ("on-book.json does not read" in out, "restore the book file" in out), (True, False))
    h.memory.unlink()
    moved(h)
    h.rewrite("public", accounts=[])
    check("so does a book with no account left", (h.run("open", "chats")[0], go(h, "open", "3")[0], h.all_seen() == before), (2, 0, True))

    moved(h)
    shared, blank = contact("Secret Buyer", "acme", person_key(rig_suite.NAT8_HANDLE)), contact("Secret Two", "acme", "typed")
    h.rewrite("public", contacts=[*h.read("public")["contacts"], shared])
    seen, out = h.outside(), ask(h)
    check("a shared contact that hides for a scope: by its place alone", (waits(h), "Secret" in out, "#10" in out), (["3", "contact 4"], False, False))
    h.put_old("public", [*view.OLD["public"], old("NatEight Card", "public")])
    out = ask(h)
    check("nor is its chat named where an old entry lists it", ("entry 4, NatEight Card" in out, "may list a chat that is not shown here now" in out, "#10" in out), (True, True, False))
    h.put_old("public", view.OLD["public"])
    check("accepted, its chat is what opens", (go(h, "open", "3", "contact 4")[0], new_to(seen, h.outside())), (0, {10}))
    h.rewrite("public", contacts=[*h.read("public")["contacts"][:-1], blank], switched={"imessage": {"v": 1, "source": "book"}})
    check("one with no key", "contact 4 on the book names a confidential scope: it has no chat's key and closes" in ask(h), True)
    h.rewrite("public", contacts=[*h.read("public")["contacts"][:-1], shared])
    h.run("acme", "allow", "#10")
    check("none where the scope's own list hides that chat", "contact 4" in ask(h), False)

    h.put("public")
    h.put_old("public", view.OLD["public"])
    now = h.seen("open")
    out = ask(h)
    check("a host whose scopes never moved: the end of the closing waits, with how many chats it opens", (
        now, waits(h)[-1], re.findall(r"it hides by name again, so (\d+) chats would be seen here", out)), ({}, "opens", ["18"]))
    check("and a session is told", "closes iMessage no more" in ask(h, terminal=False), True)
    check("accepted, it goes back", go(h, "open", *waits(h))[0], 0)
    check("and those are seen, the ones with no name in the rig's count", len(h.seen("open") or ()) + json.loads(
        h.run("open", "chats", "--unlisted", "--json")[1])["unnamed"], 18)
    h.put("acme")
    refuses(h, "an old list that is torn", "does not read", "acme", token="b" * 16)
    h.put_old("acme", view.OLD["acme"])
    h.seen("acme")
    h.lose_record("acme")
    rc, out = h.ask("acme", *ASK)
    check("a lost record: no way back, and where to look", (rc, "restore the book file, or see comms migrate --rig imessage --check" in out), (1, True))
    h.put()
    h.move("acme")
    h.move("beta")
    h.lose_record("beta")
    refuses(h, "another list whose book is lost", "its book is lost", "acme", token="b" * 16)


CASES = (unedited_cases, edited_cases, left_cases, beyond_cases, quiet_cases, repeat_cases, card_cases, second_cases, held_up_cases)

if __name__ == "__main__":
    going.main(CASES, "back")
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))

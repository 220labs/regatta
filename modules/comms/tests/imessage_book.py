"""The iMessage key and a book file's iMessage entries, on synthetic books. No store, no live config."""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest.mock import patch

import comms as suite

REG: dict[str, Any] = {"repos": {}, "scopes": {
    "venture": {"repos": []}, "acme": {"repos": [], "confidential": True},
    "beta": {"repos": [], "confidential": True}}}
MAIL_A = suite.em("sam", "ex.example")
HARBOUR = "chat100000000000000001"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def person(text: str) -> str:
    return "person:v1:" + sha(text)


def contact(name: object, handles: object, scopes: object = ("public",), **more: Any) -> dict[str, Any]:
    return {"name": name, "scopes": list(scopes) if isinstance(scopes, tuple) else scopes, "handles": handles, **more}


def book(rows: list[Any], unit: str = "public") -> dict[str, Any]:
    return {"v": 1, "accounts": [], "contacts": rows, **({} if unit == "public" else {"scope": unit})}


def key_cases(c: Any) -> None:
    digits = "+1" + "5550000003"
    k = c.imessage_key
    suite.check("K1 a group's key is main's 12-hex digest of its id", k("group", HARBOUR), "group:" + sha(HARBOUR)[:12])
    suite.check("K1 a group's id is taken as stored", k("group", HARBOUR + " ") == k("group", HARBOUR), False)
    spellings = [suite.PH, digits, "+1 (555) 000-0003", "+1.555.000.0003", "+1 [555] 000\u20110003",
                 "+1\u00a0555\u2212000\u20130003", "\u202a" + digits + "\u202c", "+1 555\u200b0000003"]
    suite.check("K2 every spelling of one number is one key", {k("person", s) for s in spellings}, {person(digits)})
    suite.check("K2 the + and every digit are kept",
                len({k("person", s) for s in (digits, digits[1:], digits[2:], "+6" + digits[2:], "0" + digits[2:])}), 5)
    suite.check("K3 mail is read in lower case", [k("person", s) for s in (MAIL_A, " " + MAIL_A.upper() + " ")],
                [person(MAIL_A)] * 2)
    suite.check("K4 what is neither mail nor a number has no key",
                [k("person", s) for s in ("", "  ", "BANK", "urn:biz:1", digits + " x12", "1+1", "+", "\u0665" * 7,
                                          "s am" + MAIL_A, MAIL_A + "\u200b", "\ud800" + MAIL_A, None, 5550000003)],
                [None] * 13)
    suite.check("K4 a group with no id, or another kind, has no key",
                [k("group", ""), k("group", None), k("group", "\ud800"), k("self", digits), k("other", HARBOUR)], [None] * 5)
    suite.check("K5 the two kinds never share a key", k("group", digits) == k("person", digits), False)


def shape_cases(c: Any) -> None:
    info = {"confidential": {"acme"}, "open": {"venture"}}

    def closed(handles: dict[str, Any], scope: str | None = None, **more: Any) -> str | None:
        return c.contact_problems(contact("Sam Sample", handles, (scope or "public",), **more), scope, info)[0]

    keys = [person("+1555%07d" % n) for n in range(60)]
    dense = [x for x in keys if c._bad_label_text(x)]
    suite.check("H1 the phone check alone would refuse some keys", bool(dense) and len(dense) < len(keys), True)
    suite.check("H1 every person key is an accepted iMessage handle", {closed({"imessage": x}) for x in keys}, {None})
    suite.check("H1 and in a scope's book", {closed({"imessage": x}, "acme") for x in keys}, {None})
    plain = "a messenger handle shaped like an address or a number"
    suite.check("H2 a near miss of the key's form is judged as before",
                [closed({"imessage": x}) for x in (dense[0].upper(), dense[0] + "0", dense[0] + "\n")], [plain] * 3)
    suite.check("H2 a group takes no person key", closed({"imessage": keys[0]}, kind="group"),
                "a group whose handle is no `group:` id")
    suite.check("H3 other channels judge the same text as before",
                [closed({ch: dense[0]}) for ch in ("whatsapp", "telegram", "discord", "mail")],
                [plain] * 3 + ["a mail handle that is no address"])
    suite.check("H3 a number is still no iMessage handle", closed({"imessage": suite.PH}), plain)


def entry_cases(c: Any) -> None:
    k1, k2, g1, g2 = person("+15550000001"), person(MAIL_A), "group:" + "ab12" * 3, "group:" + "0" * 12

    def got(rows: list[Any], unit: str = "public", reg: dict[str, Any] | None = REG) -> list[tuple[Any, ...]]:
        return [tuple(e)[:5] for e in c.imessage_entries(book(rows, unit), unit, reg)]

    acme = ("acme",)
    good = [contact("Sam Sample", {"imessage": k1}), contact("Pat Mail", {"mail": MAIL_A}),
            contact("Harbour", {"imessage": g1}, kind="group"),
            contact("Harbour (2)", {"imessage": g2}, ("venture",), kind="group")]
    suite.check("E1 public entries grant by key, at their place in the file", got(good), [
        (k1, 1, "Sam Sample", ("public",), ()), (g1, 3, "Harbour", ("public",), ()),
        (g2, 4, "Harbour (2)", ("venture",), ())])
    suite.check("E1 no registry on the host: public still grants, an unknown scope does not",
                [(e[1], e[3]) for e in got(good, reg=None)], [(1, ("public",)), (3, ("public",)), (4, ())])
    scoped = [contact("Sam Sample", {"imessage": k1}, acme), contact("Harbour", {"imessage": g1}, acme, kind="group")]
    suite.check("E2 a scope's entries grant inside and hide outside", got(scoped, "acme"), [
        (k1, 1, "Sam Sample", acme, acme), (g1, 2, "Harbour", acme, acme)])

    # Each is closed by the book, or its handle dropped: the key still hides and nothing is granted.
    for label, row in (
            ("another case of the channel, alone", contact("Sam Sample", {"iMessage": k1}, acme)),
            ("another case beside a live mail handle", contact("Sam Sample", {"mail": MAIL_A, "iMessage": k1}, acme)),
            ("the channel with a hidden mark", contact("Sam Sample", {"mail": MAIL_A, " imess\u200bage": k1}, acme)),
            ("an unknown channel", contact("Sam Sample", {"mail": MAIL_A, "messages": k1}, acme)),
            ("a person's key on a group", contact("Sam Sample", {"imessage": k1}, acme, kind="group")),
            ("an unknown kind", contact("Sam Sample", {"imessage": k1}, acme, kind="chat")),
            ("another scope's entry", contact("Sam Sample", {"imessage": k1}, ("beta",))),
            ("no scopes", contact("Sam Sample", {"imessage": k1}, None))):
        suite.check("E3 closed, its key hides: " + label, got([row], "acme"), [(k1, 1, "Sam Sample", (), acme)])
    suite.check("E3 a `group:` handle with no kind", got([contact("Harbour", {"imessage": g1}, acme)], "acme"),
                [(g1, 1, "Harbour", (), acme)])
    suite.check("E3 two contacts of one name", got([scoped[0], contact("sam sample", {"imessage": k2}, acme)], "acme"),
                [(k1, 1, "Sam Sample", (), acme), (k2, 2, "sam sample", (), acme)])

    for label, row in (
            ("a number", contact("Sam Sample", {"imessage": suite.PH}, acme)),
            ("a JSON number", contact("Sam Sample", {"imessage": 5550000003}, acme)),
            ("a name, as the old import wrote it", contact("Sam Sample", {"imessage": "Sam Sample"}, acme)),
            ("another case, a number, beside a live mail handle",
             contact("Sam Sample", {"mail": MAIL_A, "iMessage": suite.PH}, acme)),
            ("an unknown channel", contact("Sam Sample", {"mail": MAIL_A, "sms": suite.PH}, acme)),
            ("a key in another case", contact("Sam Sample", {"imessage": k1.upper()}, acme)),
            ("an empty handle", contact("Sam Sample", {"imessage": ""}, acme)),
            ("a null handle", contact("Sam Sample", {"imessage": None}, acme)),
            ("no handles", contact("Sam Sample", {}, acme)),
            ("handles that are a list", contact("Sam Sample", [k1], acme))):
        suite.check("E4 keyless, grants nothing and hides: " + label, got([row], "acme"),
                    [(None, 1, "Sam Sample", (), acme)])
    suite.check("E4 keyless: a contact that is no object", got([suite.PH], "acme"), [(None, 1, "(unnamed)", (), acme)])
    suite.check("E5 another known channel is no iMessage entry, in any case",
                got([contact("Sam Sample", {"mail": MAIL_A, "WhatsApp": "Sam", "telegram": "Sam"}, acme)], "acme"), [])
    suite.check("E5 one contact, two iMessage spellings: each is an entry",
                got([contact("Sam Sample", {"imessage": k1, "iMessage": g1}, acme)], "acme"),
                [(k1, 1, "Sam Sample", acme, acme), (g1, 1, "Sam Sample", (), acme)])

    for label, scopes, hides in (
            ("alone", ["acme"], acme), ("beside public", ["public", "acme"], acme),
            ("in another case", ["public", "Acme "], acme),
            ("with a hidden mark", ["public", "ac\u200bme"], acme), ("as a bare word", "acme", acme),
            ("and a second", ["beta", "acme"], ("acme", "beta"))):
        suite.check("E6 a shared contact naming a confidential scope hides and never grants: " + label,
                    got([contact("Sam Sample", {"imessage": k1}, scopes), contact("Pat", {"sms": suite.PH}, scopes)]),
                    [(k1, 1, "Sam Sample", (), hides), (None, 2, "Pat", (), hides)])
    mixed = {"repos": {}, "scopes": {"Acme": {"repos": [], "confidential": True}}}
    suite.check("E6 the registry's own spelling is what an entry hides by",
                [e[3:] for e in got([contact("Sam Sample", {"imessage": k1}, ["public", "acme"])], reg=mixed)],
                [((), ("Acme",))])
    suite.check("E7 a closed public entry hides from nobody", got([
        contact("Sam Sample", {"imessage": suite.PH}), contact("Harbour", {"imessage": g1}),
        contact("Pat", {"sms": suite.PH}), contact("Kim", {"iMessage": k1}), "x",
        contact("Lee", {"imess\u200bage": k2})]),
        [(None, 1, "Sam Sample", (), ()), (g1, 2, "Harbour", (), ()), (k1, 4, "Kim", (), ()),
         (k2, 6, "Lee", (), ())])
    names = [e[2] for e in got([contact(n, {"imessage": k1}, acme) for n in (suite.PH, MAIL_A, None, 7)], "acme")]
    suite.check("E8 a closed contact's name is masked", names, ["…", "…", "(unnamed)", "(unnamed)"])

    raw = book(scoped + [contact("Sam Two", {"iMessage": k2}, acme)], "acme")
    before = copy.deepcopy(raw)
    c.imessage_entries(raw, "acme", REG)
    suite.check("E9 the raw book is left as it was", raw, before)
    suite.check("E9 a book with no contacts has no entries", c.imessage_entries({"v": 1}, "public", REG), [])


def refusal_cases(c: Any) -> None:
    for label, raw, unit in (
            ("no object", [], "public"), ("nothing", None, "public"), ("another version", {"v": 2}, "public"),
            ("contacts no list", {"v": 1, "contacts": None}, "public"),
            ("a scope's file as the shared one", book([], "acme"), "public"),
            ("the shared file as a scope's", book([]), "acme"), ("another scope's file", book([], "beta"), "acme")):
        try:
            answer = str(c.imessage_entries(raw, unit, REG))
        except c.Refused as e:
            answer = "refused" if str(e).startswith("refused: the comms book ") else str(e)
        suite.check("R1 a file that is no book of the unit refuses: " + label, answer, "refused")


def loader_cases(c: Any) -> None:
    """The book's own contacts agree with the entries, and mail beside a key still decides as before."""
    key = next(person("+1555%07d" % n) for n in range(60) if c._bad_label_text(person("+1555%07d" % n)))
    raw = book([contact("Sam Sample", {"mail": MAIL_A, "imessage": key}, send="auto")])
    raw["accounts"] = [{"id": "me", "rig": "gmail", "address": suite.em("me", "ex.example"), "scopes": ["public"]}]
    loaded = c.compile_book(REG, raw, ())
    suite.check("L1 a contact holding a person key loads live",
                [(x["name"], x["handles"]["imessage"]) for x in loaded["contacts"]], [("Sam Sample", key)])
    suite.check("L1 and grants", [e.grants for e in c.imessage_entries(raw, "public", REG)], [("public",)])
    clash = c.compile_book(REG, raw, (("acme", book([contact("Kim", {"imessage": key}, ("acme",))], "acme")),))
    suite.check("L2 a key a scope's book also lists closes the shared contact", [x["name"] for x in clash["contacts"]], ["Kim"])
    # One file cannot see a closure another file causes: the view must ask the loaded book (README).
    other = c.compile_book(REG, raw, (("acme", book([contact("Kim", {"mail": MAIL_A}, ("acme",))], "acme")),))
    suite.check("L2 a mail handle a scope's book lists closes the contact in the book, and not in its one file",
                ([x["name"] for x in other["contacts"]], [e.grants for e in c.imessage_entries(raw, "public", REG)]),
                (["Kim"], [("public",)]))
    entry = c.imessage_entries(raw, "public", REG)[0]
    suite.check("L3 an entry printed shows no key", (repr(entry), str(entry)), ("ImessageEntry(position=1, keyed=True)",) * 2)
    text = json.dumps([[r[1], r[2]] for r in loaded["finding_rows"]])
    suite.check("L3 no finding shows the key", key in text, False)


def unit_cases(c: Any, root: Path) -> None:
    """Every list at once, as imessage-rig asks: one read of each file, and a list on the book in force or refused."""
    cfg, anchors = root / "units" / "config", {s: root / "units" / s for s in ("acme", "beta")}
    reg = {"repos": {}, "scopes": {s: {"repos": [str(a)], "confidential": True} for s, a in anchors.items()}}
    files = {"public": cfg / c.BOOK_REL, **{s: a / c.SCOPE_BOOK_REL for s, a in anchors.items()}}
    for path in files.values():
        path.parent.mkdir(parents=True)
    account = {"id": "messages", "rig": "imessage", "scopes": ["public"]}

    def put(unit: str, rows: list[Any], on: bool = True, accounts: tuple[Any, ...] = (account,)) -> None:
        raw = {**book(rows, unit), "accounts": list(accounts) if unit == "public" else []}
        files[unit].write_text(json.dumps({**raw, **({"switched": {"imessage": {"v": 1, "source": "book"}}} if on else {})}))
        files[unit].chmod(0o600)

    def ask() -> dict[str, Any]:
        return {u: (x.answer, [(e.position, e.grants) for e in x.entries], x.why)
                for u, x in c.imessage_units(reg, config_dir=cfg).items()}

    none: tuple[Any, ...] = ("old", [], None)
    suite.check("U1 nothing on the book: every list old", ask(), dict.fromkeys(files, none))
    suite.check("U1 a host with no registry has the public list alone", list(c.imessage_units(None, config_dir=cfg)), ["public"])
    sam = contact("Sam Sample", {"mail": MAIL_A, "imessage": person("+1" + "5550000003")})
    kim = contact("Kim", {"imessage": person(MAIL_A)})
    put("public", [sam, kim])
    put("acme", [contact("Sam", {"mail": MAIL_A}, ("acme",))], on=False)
    suite.check("U2 a shared contact another file closes grants nothing, its neighbour does", ask(),
                {"public": ("book", [(1, ()), (2, ("public",))], None), "acme": none, "beta": none})
    put("acme", [contact("Sam", {"imessage": person(MAIL_A)}, ("acme",))])
    suite.check("U2 and a scope's own entries come with it", ask()["acme"], ("book", [(1, ("acme",))], None))
    for label, accounts, word in (("no", (), "no"), ("two", (account, {**account, "id": "second"}), "more than one"),
                                  ("a closed", ({**account, "scopes": ["gone"]},), "no")):
        put("public", [kim], accounts=accounts)
        got = ask()
        suite.check("U3 %s account: the public list refuses, a scope's stands" % label, (got["public"], got["acme"][0]),
                    (("refuse", [], "the book holds %s valid public iMessage account" % word), "book"))
    notes = {}
    for read in ("listed", "all"):  # a second account, of an open scope, is not the public list's
        put("public", [kim], accounts=({**account, "read": read}, {**account, "id": "second", "scopes": ["venture"], "read": "all"}))
        with_open = {**reg, "scopes": {**reg["scopes"], "venture": {"repos": []}}}
        notes[read] = [(u, len(x.notes)) for u, x in c.imessage_units(with_open, config_dir=cfg).items()]
    suite.check("U7 `read: all` on the account is noted on the public list alone, and closes nothing", (notes, ask()["public"][0]),
                ({"listed": [(u, 0) for u in files], "all": [("public", 1), ("acme", 0), ("beta", 0)]}, "book"))
    put("public", [kim])
    files["beta"].write_text("{")
    suite.check("U4 a scope's book that does not read refuses the public list, not another scope's",
                [(a, bool(w)) for a, _, w in ask().values()], [("refuse", True), ("book", False), ("old", True)])
    files["beta"].unlink()
    with patch.object(c, "rig_source", lambda *a, **k: c.comms_switch.Source("book")):
        put("acme", [], on=False)
        suite.check("U5 a record gone between the two reads refuses", ask()["acme"],
                    ("refuse", [], "the book changed while it was read: try again"))
    put("acme", [])
    shared = {**reg, "scopes": {s: {"repos": [str(anchors["acme"])], "confidential": True} for s in anchors}}
    suite.check("U6 a checkout two scopes share is not in force, whatever its record says",
                c.imessage_units(shared, config_dir=root / "units" / "other")["acme"].answer, "refuse")


class Lists:
    """Two lists to edit, `public` and acme's, each on the book unless put otherwise."""

    def __init__(self, c: Any, root: Path) -> None:
        self.cfg, self.state, self.anchor = root / "config", root / "state", root / "acme"
        suite.init_repo(self.anchor)
        self.reg = {"repos": {}, "scopes": {"acme": {"repos": [str(self.anchor)], "confidential": True}}}
        self.files = {"public": self.cfg / c.BOOK_REL, "acme": self.anchor / c.SCOPE_BOOK_REL}
        for path in self.files.values():
            path.parent.mkdir(parents=True)

    def put(self, unit: str, rows: list[Any], source: str = "book") -> None:
        self.files[unit].write_text(json.dumps({**book(rows, unit), "switched": {"imessage": {"v": 1, "source": source}}, **(
            {"accounts": [{"id": "messages", "rig": "imessage", "scopes": ["public"]}]} if unit == "public" else {})}))
        self.files[unit].chmod(0o600)

    def rows(self, unit: str = "public") -> list[Any]:
        return list(json.loads(self.files[unit].read_text())["contacts"])


K1, K2, G1, G2 = person("+1" + "5550000003"), person(MAIL_A), "group:" + "ab12" * 3, "group:" + "0" * 12


def allow_cases(c: Any, root: Path) -> None:
    """`allow_imessage`: one contact by its key, in the caller's own list, under a name of its own."""
    w = Lists(c, root / "allow")
    cfg, state, anchor, reg, files, put, rows = w.cfg, w.state, w.anchor, w.reg, w.files, w.put, w.rows
    me, inside = (c.Caller(word, attended=True, reg=reg) for word in ("open:", "conf:acme"))
    k1, k2, g1, g2 = K1, K2, G1, G2

    def ask(key: object, title: str = "Harbour", caller: Any = me, unit: str = "public") -> tuple[Any, ...]:
        try:
            return tuple(c.allow_imessage(caller, unit, key=key, title=title, config_dir=cfg, state_dir=state))
        except c.Refused as e:
            return (str(e),)

    jane = contact("Jane Example", {"mail": MAIL_A})
    put("public", [jane])
    put("acme", [])
    top = {k: v for k, v in json.loads(files["public"].read_text()).items() if k != "contacts"}
    suite.check("A1 a group and a person are added", [ask(g1), ask(k1, " Sam Sample ")], [("Harbour", True), ("Sam Sample", True)])
    new = [contact("Harbour", {"imessage": g1}, send="confirm", kind="group"), contact("Sam Sample", {"imessage": k1}, send="confirm")]
    suite.check("A1 as confirm contacts, by key, the rest of the file as it was",
                (rows(), {k: v for k, v in json.loads(files["public"].read_text()).items() if k != "contacts"}), ([jane, *new], top))
    kept = files["public"].read_bytes()
    suite.check("A2 a second allow says it is listed, whatever the title, and writes nothing",
                (ask(g1), ask(k1, "Someone Else"), files["public"].read_bytes() == kept), (("Harbour", False), ("Sam Sample", False), True))
    suite.check("A3 a taken name is numbered, in any case, and joins no contact", [ask(g2, "HARBOUR"), ask(k2, "Jane Example")],
                [("HARBOUR (2)", True), ("Jane Example (2)", True)])
    suite.check("A3 the contact of that name keeps its one handle", rows()[0], jane)

    closed = [contact("Harbour", {"imessage": "Harbour"}, ("nowhere",)), contact("harbour (2)", {}), "no object"]
    put("public", closed)
    suite.check("A4 a closed contact's name is taken too", ask(g1), ("Harbour (3)", True))
    put("public", [])
    titles = ["Harbour @ 7", "Bo\u202eat", suite.PH, "Two\nlines", "", "Unit 555 000"]
    suite.check("A5 a title comms refuses as a name gets one it takes",
                [ask("group:%012x" % n, t) for n, t in enumerate(titles)] + [ask(k1, "Sam @ work")],
                [("Group (%d)" % n, True) for n in range(2, 7)] + [("Unit 555 000", True), ("Person (2)", True)])
    suite.check("A5 and so does one whose number would make it a phone number", ask(g1, "Unit 555 000"), ("Group (7)", True))
    suite.check("A5 or one the rig would mask", [ask("group:%012x" % n, t) for n, t in (
        (20, "Season 2024-25"), (21, "Season 2024-25"), (22, "Unit 12345"), (23, "Unit 12345"))],
        [("Season 2024-25", True), ("Group (8)", True), ("Unit 12345", True), ("Unit 12345 (2)", True)])
    keys = [person("+1555%07d" % n) for n in range(8)]
    put("public", [])
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(ask, keys))
    suite.check("A6 eight at once: every one is kept, each under its own name",
                (sorted(got), sorted(r["handles"]["imessage"] for r in rows())),
                (sorted([("Harbour", True)] + [("Harbour (%d)" % n, True) for n in range(2, 9)]), sorted(keys)))

    put("public", [contact("Sam Sample", {"imessage": k1})])
    suite.check("A7 a scope lists a chat in its own book", (ask(k1, "Sam Sample", inside, "acme"), rows("acme"), len(rows())),
                (("Sam Sample", True), [contact("Sam Sample", {"imessage": k1}, ("acme",), send="confirm")], 1))
    suite.check("A7 kept 0600 and out of git", (files["acme"].stat().st_mode & 0o777,
                "/.regatta/comms.json" in (anchor / ".git" / "info" / "exclude").read_text()), (0o600, True))
    moved = "refused: the chat lists changed since they were read; run it again"
    suite.check("A8 a chat a scope lists by now is not listed outside, nor is its scope told", ask(k1), (moved,))
    put("acme", [contact("Sam", {"imessage": "Sam"}, ("acme",))])
    suite.check("A8 nor any, beside a scope's entry with no key", (ask(g1), ask(g1, "Harbour", inside, "acme")), ((moved,), ("Harbour", True)))
    for source in ("legacy", None):
        put("acme", [contact("Harbour", {"imessage": g1}, ("acme",), kind="group")], source or "book")
        if source is None:
            files["acme"].write_text(json.dumps({k: v for k, v in json.loads(files["acme"].read_text()).items() if k != "switched"}))
        kept = files["public"].read_bytes()
        suite.check("A8 nor one a scope's book holds while its list is off the book (%s), and nothing is written" % (source or "no record"),
                    (ask(g1), ask(g1), files["public"].read_bytes() == kept), ((moved,), (moved,), True))
    put("public", [contact("Jane Example", {"mail": MAIL_A, "imessage": k2})])
    put("acme", [contact("Jane", {"mail": MAIL_A}, ("acme",))])
    suite.check("A9 a contact another book closes lists nothing: the chat gets one of its own", ask(k2, "Jane Example"), ("Jane Example (2)", True))

    put("public", [jane, contact("Sam Sample", {"imessage": k1, "mail": suite.em("sam", "two.example")})])
    put("acme", [])
    suite.check("A9 in a scope a shared contact's name is taken, its own chat's aside",
                (ask(k2, "Jane Example", inside, "acme"), ask(k1, "Sam Sample", inside, "acme")), (("Jane Example (2)", True), ("Sam Sample", True)))

    put("acme", [])
    kept = files["public"].read_bytes() + files["acme"].read_bytes()
    no = "refused: this caller cannot edit that chat list"
    away, off = (c.Caller(w, attended=False, reg=reg) for w in ("open:", "conf:acme"))
    mixed, torn = (c.Caller(w, attended=True, reg=reg) for w in ("mixed:", "torn:"))
    suite.check("A10 only an attended caller, and only its own list",
                [ask(g1, "X", who, unit)[0] for who, unit in ((mixed, "public"), (torn, "public"), (me, "acme"), (inside, "public"),
                                                             (inside, "beta"), (away, "public"), (off, "acme"))],
                [no] * 5 + ["refused: unattended: a chat list is edited on the owner's word"] * 2)
    suite.check("A11 only a key is written", {ask(x)[0] for x in (None, 7, "", "Sam Sample", suite.PH, MAIL_A, g1.upper(), k1 + "0", k1 + "\n")},
                {"refused: the chat has no key to list it by"})
    suite.check("A11 and no refusal wrote a file", files["public"].read_bytes() + files["acme"].read_bytes() == kept, True)
    word = "refused: that chat list is not on the book, or a list does not read"
    put("acme", [], "legacy")
    suite.check("A12 a list moved back is not edited", ask(g1, "Harbour", inside, "acme"), (word,))
    files["acme"].write_text("{")
    suite.check("A12 nor one beside a scope's book that does not read", ask(g1), (word,))
    put("acme", [])
    put("public", [], "gone")
    kept = files["acme"].read_bytes()
    suite.check("A12 nor a scope's own beside a public list that refuses", (ask(g1, "Harbour", inside, "acme"),
                files["acme"].read_bytes() == kept), ((word,), True))
    put("public", [])
    with patch.object(c.comms_state, "_load_raw_book_for_edit", lambda *a: {**book([]), "switched": {}}):
        suite.check("A12 nor one switched back as it was opened", ask(g1), (moved,))
    with patch.object(c.comms_state, "_save_raw_book", lambda *a, **k: None):
        suite.check("A13 a write that does not read back refuses", "reads back" in ask(g1)[0], True)


def disallow_cases(c: Any, root: Path) -> None:
    """`disallow_imessage`, and `contact remove` of one channel: the one contact's handle, as it was read."""
    w = Lists(c, root / "disallow")
    files, put, rows = w.files, w.put, w.rows
    me, inside = (c.Caller(word, attended=True, reg=w.reg) for word in ("open:", "conf:acme"))
    moved = "refused: the chat lists changed since they were read; run it again"

    def ask(name: str, key: str, caller: Any = me, unit: str = "public") -> object:
        try:
            return c.disallow_imessage(caller, unit, name=name, key=key, config_dir=w.cfg, state_dir=w.state)
        except c.Refused as e:
            return str(e)

    def loaded() -> Any:
        return c.load_book(reg=w.reg, config_dir=w.cfg, state_dir=w.state)

    def remove(name: str, channel: str | None = "imessage", caller: Any = me, at: Any = None) -> object:
        try:
            return c.remove_contact(at or loaded(), caller, name=name, channel=channel)["removed_all"]
        except c.Refused as e:
            return str(e)

    both = contact("Jane Example", {"mail": MAIL_A, "imessage": K1, "whatsapp": "Jane"}, send="auto")
    harbour, second = (contact(n, {"imessage": g}, kind="group") for n, g in (("Harbour", G1), ("Harbour (2)", G2)))
    put("acme", [])
    put("public", [harbour, both, second])
    top = {k: v for k, v in json.loads(files["public"].read_text()).items() if k != "contacts"}
    suite.check("D1 the one contact goes, a neighbour of its title stays", (ask("Harbour", G1), rows()), ((), [both, second]))
    suite.check("D1 a contact with another channel stays, without the key", (ask("Jane Example", K1), rows()),
                ((), [{**both, "handles": {"mail": MAIL_A, "whatsapp": "Jane"}}, second]))
    suite.check("D1 and the rest of the file is as it was",
                {k: v for k, v in json.loads(files["public"].read_text()).items() if k != "contacts"}, top)
    kept = files["public"].read_bytes()
    suite.check("D2 an entry that is not there as it was read refuses", [ask(*x) for x in (
        ("Harbour", G1), ("Harbour (2)", G1), ("Harbour", G2), ("Jane Example", K1), ("Nobody", K2))], [moved] * 5)
    put("acme", [contact("Sam", {"imessage": K2}, ("acme",))])
    suite.check("D2 another scope's entry answers as a missing one", ask("Sam", K2), ask("Nobody", K2))
    suite.check("D2 and nothing was written", (files["public"].read_bytes() == kept, len(rows("acme"))), (True, 1))
    suite.check("D3 a scope takes one from its own book, kept 0600", (
        ask("Sam", K2, inside, "acme"), rows("acme"), files["acme"].stat().st_mode & 0o777), ((), [], 0o600))
    put("public", [contact("Jay", {"imessage": K1}), contact("Jane W", {"imessage": K1}), contact("Kim", {"iMessage": K1}),
                   contact("Secret Deal", {"imessage": K1}, ("acme",)), contact("Falcon", {"imessage": K1, "mail": MAIL_A})])
    put("acme", [contact("Sam", {"mail": MAIL_A}, ("acme",))])
    others = ["Jane W", "Kim", "Secret Deal", "Falcon"]
    suite.check("D4 other contacts with the same key stay, and only one that lists the chat still is named",
                (ask("Jay", K1), [r["name"] for r in rows()]), (("Jane W",), others))
    suite.check("D4 one a scope's book closes goes like any other of the caller's own; one that names the scope does not",
                (ask("Falcon", K1), ask("Secret Deal", K1), [r["name"] for r in rows() if "imessage" in r["handles"]]),
                (("Jane W",), moved, ["Jane W", "Secret Deal"]))
    put("acme", [])
    put("public", [contact("Sam", {"imessage": K1, "pager": "7"})])
    suite.check("D4 a handle comms does not know is kept", (ask("Sam", K1), rows()), ((), [contact("Sam", {"pager": "7"})]))

    put("public", [harbour])
    kept = files["public"].read_bytes() + files["acme"].read_bytes()
    no, word = "refused: this caller cannot edit that chat list", "refused: that chat list is not on the book, or a list does not read"
    away, off = (c.Caller(x, attended=False, reg=w.reg) for x in ("open:", "conf:acme"))
    mixed, torn = (c.Caller(x, attended=True, reg=w.reg) for x in ("mixed:", "torn:"))
    suite.check("D5 only an attended caller, and only its own list", [ask("Harbour", G1, who, unit) for who, unit in (
        (mixed, "public"), (torn, "public"), (me, "acme"), (inside, "public"), (away, "public"), (off, "acme"))],
        [no] * 4 + ["refused: unattended: a chat list is edited on the owner's word"] * 2)
    suite.check("D5 and none of them wrote", files["public"].read_bytes() + files["acme"].read_bytes() == kept, True)
    with patch.object(c.comms_state, "_save_raw_book", lambda *a, **k: None):
        suite.check("D6 a write that does not read back refuses", "read back" in str(ask("Harbour", G1)), True)
    put("public", [harbour], "legacy")
    suite.check("D6 a list moved back is not edited", (ask("Harbour", G1), len(rows())), (word, 1))
    suite.check("D6 but `contact remove` takes the handle off all the same", (remove("Harbour"), rows()), (True, []))

    changed = "refused: the book changed since it was read; run it again"
    for channel, key, other in (("imessage", K1, K2), ("whatsapp", "Jane", "Jane B")):
        put("public", [contact("Jane", {"mail": MAIL_A, channel: key})])
        before = loaded()
        put("public", [contact("Jane", {"mail": MAIL_A, channel: other})])
        suite.check("D7 `contact remove` refuses a %s handle changed since it was read" % channel,
                    (remove("Jane", channel, at=before), rows()[0]["handles"][channel]), (changed, other))
        suite.check("D7 and takes the one it reads, the contact kept", (remove("Jane", channel), rows()[0]["handles"]), (False, {"mail": MAIL_A}))
    put("public", [contact("Sam Sample", {"imessage": "Sam Sample"}), harbour])
    suite.check("D8 `contact remove` takes a typed name of the old import too", (remove("Sam Sample"), rows()), (True, [harbour]))
    put("acme", [contact("Sam", {"imessage": K2}, ("acme",))])
    suite.check("D8 and knows another scope's contact no more than a missing one", (remove("Sam"), remove("Nobody")), ("no such contact",) * 2)
    suite.check("D8 a scope takes no shared one", (remove("Harbour", caller=inside), len(rows())), ("read only", 1))


def run_tests(root: Path) -> None:
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    sys.path.insert(0, str(suite.MOD / "lib"))
    import commslib as c
    for cases in (key_cases, shape_cases, entry_cases, refusal_cases, loader_cases):
        cases(c)
    unit_cases(c, root)
    allow_cases(c, root)
    disallow_cases(c, root)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_tests(Path(sys.argv[1]))
    else:  # alone: a scratch root of its own
        with tempfile.TemporaryDirectory(prefix="comms-test-") as made:
            alone = Path(made).resolve()
            suite._prepare_standalone_env(alone)
            run_tests(alone)
    print("%d passed, %d failed" % (suite.passed, suite.failed))
    sys.exit(bool(suite.failed))

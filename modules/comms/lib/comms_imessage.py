"""comms_imessage — what moving an old iMessage list to the book would do: `comms migrate --rig imessage --check`.

imessage-rig itself judges the old list, by the rules it reads it with: `entry_matches_chat` says what an entry
grants, `entry_hides_chat` and `closed_hides_chat` what it names besides. Nothing is written, the host's memory
included. The owner's terminal sees the caller's own list; any other caller sees counts.

`settle` takes the owner's answers for what the list leaves open (`--bind 2=#24,#17`, `--drop #24`, `--drop 2`,
`--drop all`) and gives the contacts the list becomes: one for each key, never matched by a name. Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from typing import Any, Iterable, Mapping, NamedTuple, Sequence

import commslib as c
from comms_migrate import peer
from comms_state import PUBLIC

ACCOUNT = {"id": "imessage", "rig": "imessage", "scopes": [PUBLIC], "read": "listed"}  # what a public list needs in the book
LETTERS = "bcdfghjkmnpqrstv"  # sixteen, no vowels and no digit: a token spells nothing, and no scrub reads a number in it

# Seven digits with no letter between, whatever marks stand there, and the whole words they are in: the long vowel marks,
# letters to Python, are typed as a dash.
NUMBER = re.compile(r"(?<!\S)\S*?\d(?:[\W_\u30fc\uff70\u3161]*\d){6,}\S*")
NO_NAME = "(no name)"
RIG_MASK = "(number hidden)"  # imessage-rig's HIDDEN: a title comes from it masked by its own rule, maybe in part


class Row(NamedTuple):
    """One entry of the old list, by its place from 1. A chat stands under one of the three only."""

    position: int
    name: str
    why: str | None  # what is wrong with an entry the rig does not take
    grants: tuple[int, ...]  # listed by it; by the first of two entries that list one chat
    hides: tuple[int, ...]  # named by it and listed by no entry: a shared name, another spelling
    keyless: tuple[int, ...]  # granted or hidden, but the book can hold no key for it
    repeats: tuple[int, ...]  # the entries that already say all it does: it needs no answer of its own
    closes: bool  # a scope's entry with no name: while it stands, every caller outside the scope is refused
    names: tuple[int, ...]  # every chat it names, one that stands under another entry too
    later: bool  # it may name more than those one day: a person or a closed entry by its name, a group that is not here
    title: str  # its name as written

    @property
    def open(self) -> bool:
        return not self.grants and not self.repeats


class Plan(NamedTuple):
    unit: str
    lost: bool  # it was on the book here, and the book holds no record of it
    gone: bool  # there is no old list
    rows: tuple[Row, ...]
    others: tuple[dict[str, Any], ...]  # the chats no entry names, newest first
    replaced: tuple[int, ...]  # the contacts whose iMessage handle the plan takes the place of
    left: tuple[c.ImessageEntry, ...]  # what would still hide after that, by the contact's place in the file
    account: str | None  # why the public account is no good; None for a scope's list
    cards: bool  # a Contacts store was found: without one no person's entry reaches a chat
    token: str  # before any answer; `Settled.token` is the one to show
    chats: Mapping[int, dict[str, Any]]  # every chat this caller can see but the ones with yourself, by its `#N`
    kept: tuple[Any, ...]  # the book file's contacts the plan leaves, as `without_imessage` has them
    shared: tuple[Mapping[str, Any], ...]  # for a scope's list, the live shared contacts: their names are taken too
    ends: tuple[tuple[int, ...], ...]  # for the public list, each chat it grants that the book would not list: the entries that do

    @property
    def loose(self) -> tuple[int, ...]:
        """The chats an entry only hides, or that can have no key: each needs an answer."""
        return tuple(sorted({n for r in self.rows for n in (*r.hides, *r.keyless)}))


class Answers(NamedTuple):
    """What the owner typed for a plan."""

    binds: frozenset[tuple[int, int]] = frozenset()  # (entry, chat)
    entries: frozenset[int] = frozenset()  # let go, with each chat no other entry names
    chats: frozenset[int] = frozenset()  # let go, whichever entries name them
    everything: bool = False


NO_ANSWERS = Answers()


class Settled(NamedTuple):
    """A plan with its answers. An apply writes `contacts`, and only where nothing is `waiting`."""

    contacts: tuple[dict[str, Any], ...]
    applied: dict[str, int]  # each contact's key, in the same order: the entry it comes from
    rows: tuple[tuple[int, ...], ...]  # and the store's chats with that key, all of them listed by it
    entries: tuple[int, ...]  # let go
    chats: tuple[int, ...]  # named by an entry, and on the list no more
    held: tuple[int, ...]  # those of them that a listed chat on the same Contacts card keeps hidden outside
    waiting: tuple[str, ...]  # what has no answer yet
    token: str


def without_imessage(raw: Mapping[str, Any]) -> tuple[list[tuple[int, Any]], tuple[int, ...]]:
    """The contacts of a book file once every iMessage handle is out, each with its place, and the places that had one.
    A contact with no other handle goes with it."""
    kept, had = [], []
    for n, row in enumerate(raw.get("contacts", []), 1):
        handles = row.get("handles") if isinstance(row, dict) else None
        rest = ({ch: h for ch, h in handles.items() if c._messenger_handle_key(ch) != c.IMESSAGE}
                if isinstance(handles, dict) else None)
        if rest is None or len(rest) == len(handles):
            kept.append((n, row))
            continue
        had.append(n)
        if rest:
            kept.append((n, dict(row, handles=rest)))
    return kept, tuple(had)


def _old_list(lists: dict[str, Any], unit: str) -> tuple[list[Any], bool]:
    """(the entries as written, whether there is no old list at all)."""
    if unit == PUBLIC:
        return lists["cfg"].get("chats", []), "chats" not in lists["cfg"]
    info = lists["scopes"][unit]
    return info["raw_doc"]["chats"], not os.path.lexists(info["path"])


def _seen_chats(rig: Any, lists: dict[str, Any], own: str | None, chats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The chats no other scope's list hides from this one: an old list by main's rule, also beside a public list
    that is on the book, where the rig itself closes iMessage instead; a list on the book by key."""
    scopes = lists["scopes"]
    by_book = rig.hidden_by_book(chats, dict(lists, scopes={own: scopes[own]} if own else {}), own)
    if by_book is None:
        raise c.Refused("refused: every chat is closed to this caller: a list that must hide a chat has an entry with no key")
    others = [info for name, info in scopes.items() if name != own]
    return [chat for chat in chats if chat["kind"] != "self" and chat["id"] not in by_book and not any(
        any(rig.entry_hides_chat(e, chat) for e in info["good"])
        or any(rig.closed_hides_chat(e, chat) for e, _ in info["bad"]) for info in others)]


def _lost_hides(rig: Any, raw: Mapping[str, Any], caller: c.Caller, chats: list[dict[str, Any]]) -> set[int]:
    """The chats that a lost public list's own file still hides for a confidential scope, by a shared contact: this
    caller saw none of them while the list was on the book, whatever the old list says."""
    entries = c.imessage_entries(raw, PUBLIC, caller.reg) if raw else []
    hidden = rig.hidden_by_book(chats, {"book": {"lost": entries}, "scopes": {}}, None)
    if hidden is None:
        first = next(e.position for e in entries if e.hides and e.key is None)
        raise c.Refused("refused: %s in the lost book names a confidential scope and has no key: what it hides is not known "
                        "until it is mended" % ("contact %d" % first if caller.terminal else "a contact"))
    return set(hidden)


def _closes(rig: Any, item: Any, unit: str, strict: bool) -> bool:
    """Whether an entry the rig does not take closes iMessage outside its scope. In the `strict` reading, beside a
    public list on the book, a group's id is enough to hide by."""
    if unit == PUBLIC or rig.closed_name(item) is not None:
        return False
    eid = item.get("id") if strict and isinstance(item, dict) and item.get("kind") == "group" else None
    return not (isinstance(eid, str) and rig.GROUP_ID_RE.fullmatch(eid))


def _group_id(rig: Any, item: Any, why: str | None) -> str | None:
    """The group an entry names by its id, in the store or not: a closed entry does so whatever its kind."""
    eid = item.get("id") if isinstance(item, dict) and (why or item.get("kind") == "group") else None
    return eid if isinstance(eid, str) and rig.GROUP_ID_RE.fullmatch(eid) else None


def _reason(rig: Any, item: Any, unit: str, why: str | None) -> str | None:
    """`why` to print. The rig quotes a wrong kind or scope with its unseen characters spelled out and a number in it masked
    in part, so a value that holds a number is masked before it is quoted."""
    if not why or not isinstance(item, dict):
        return why
    values = {k: _masked(item[k]) for k in ("kind", "scope") if isinstance(item.get(k), str) and item[k] != unit}
    return rig.entry_problem({**item, **{k: v for k, v in values.items() if "…" in v}}, unit) or why


def _judge(rig: Any, raw: list[Any], unit: str, chats: list[dict[str, Any]], strict: bool) -> tuple[Row, ...]:
    whys = [rig.entry_problem(item, unit) for item in raw]
    grants = [set() if why else {x["id"] for x in chats if rig.entry_matches_chat(item, x)} for item, why in zip(raw, whys)]
    named = [{x["id"] for x in chats if (rig.closed_hides_chat if why else rig.entry_hides_chat)(item, x)}
             for item, why in zip(raw, whys)]
    says = [None if why else (item["kind"], rig.norm_name(item["name"]), item.get("id")) for item, why in zip(raw, whys)]
    held = [_group_id(rig, item, why) for item, why in zip(raw, whys)]
    keyed = {x["id"] for x in chats if x["key"] is not None}
    first: dict[int, int] = {}  # each listed chat, by the first entry that lists it
    for i, ids in enumerate(grants):
        for n in ids:
            first.setdefault(n, i)
    here = {x["id_digest"] for x in chats if x["kind"] == "group"}
    rows = []
    for i, item in enumerate(raw):
        mine = {n for n in grants[i] if first[n] == i}
        rest = named[i] - set(first)
        repeats: Iterable[int] = ()
        closes = _closes(rig, item, unit, strict)
        if not mine and not closes:
            if named[i] and not rest:
                repeats = {first[n] for n in named[i]}
            if held[i] and held[i] not in [held[j] for j in repeats]:
                repeats = ()  # its title is theirs, its id is another group's: that group may come back to the store
            if not repeats:
                repeats = [j for j in range(i) if held[i] in (None, held[j]) and (
                    named[i] <= named[j] and grants[i] <= grants[j] if named[i] else says[i] and says[i] == says[j])][:1]
            if whys[i]:  # it hides by its title too, also a group that is not in the store yet: only a copy says as much
                repeats = [j for j in range(i) if raw[j] == item][:1]
        if repeats:
            rest = set()
        name = item.get("name") if isinstance(item, dict) else None
        title = name if isinstance(name, str) else ""
        by_name = rig.closed_name(item) is not None if whys[i] else item["kind"] == "person"
        rows.append(Row(i + 1, _word(title) or NO_NAME, _reason(rig, item, unit, whys[i]),
                        tuple(sorted(mine & keyed)), tuple(sorted(rest & keyed)), tuple(sorted((mine | rest) - keyed)),
                        tuple(sorted(j + 1 for j in repeats)), closes, tuple(sorted(grants[i] | named[i])),
                        by_name or (held[i] is not None and held[i] not in here), title))
    return tuple(rows)


def _account_fault(book: Mapping[str, Any], raw: Mapping[str, Any]) -> str | None:
    """Why the shared book could not hold the public list: `imessage_units` wants one valid public account, and an
    apply can add one only where the file holds none."""
    live = [a for a in book["accounts"] if a["_file"] is None and a["rig"] == "imessage" and PUBLIC in a["scopes"]]
    held = [a for a in raw.get("accounts", []) if isinstance(a, dict) and "imessage" in (a.get("rig"), a.get("id"))]
    if len(live) == 1:
        return None
    if held:
        return "the book's iMessage account is closed, not public or not the only one"
    scoped = [(name, data) for name, data in book["_raw"].items() if name != PUBLIC]
    added = c.compile_book(book.get("raw_reg"), {"accounts": [*raw.get("accounts", []), ACCOUNT]}, scoped)["accounts"]
    return None if any(a["_file"] is None and a["rig"] == "imessage" for a in added) else (
        "the public iMessage account the list needs would be closed by the book")


def _token(*parts: object) -> str:
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True).encode("ascii")).digest()[:8]
    return "".join(LETTERS[b >> 4] + LETTERS[b & 15] for b in digest)


def plan(book: Mapping[str, Any], caller: c.Caller) -> Plan | None:
    """The plan for the caller's own list, or None where it is on the book. Refused where it cannot be judged."""
    if caller.kind not in ("open", "conf"):
        raise c.Refused("refused: this session spans scopes: preview a list from inside its scope, the public one from outside all")
    hm, cfg, _st, pj = c.comms_state.resolve_roots(book=book)
    own = caller.scope if caller.confidential else None
    unit = own or PUBLIC
    units = c.imessage_units(caller.reg, config_dir=cfg, projects_dir=pj, home=hm, peek=True)
    mine = units.get(unit)
    if mine is not None and mine.answer == "book":
        return None
    if mine is None or mine.answer == "refuse":
        raise c.Refused("refused: this list does not read (%s)" % (mine.why if mine else "its scope is not in the registry"))
    others = {u.answer for name, u in units.items() if name != unit}
    if "refuse" in others:
        raise c.Refused("refused: another iMessage list is on the book and does not read there")
    if "lost" in others:  # the public one too: a shared contact that names a confidential scope hides its chat
        raise c.Refused("refused: another iMessage list was on the book, and its book is lost: what it hides is not known "
                        "until that file is restored")
    raw = book["_raw"].get(unit) or {}
    rig = peer("imessage")
    if not callable(getattr(rig, "hidden_by_book", None)):
        raise c.Refused("refused: the imessage-rig module is too old")
    try:
        lists = rig.load_lists(caller.reg, units)
        # With no list taken for one on the book, main's own rule for an entry of another scope with no name: refuse.
        rig.require_lists_ready(dict(lists, book={}), "own" if own else "open", own, need_all_scopes=True)
        addresses = rig.config_self_addresses(lists["cfg"])
        store = rig.Store(rig.db_path())
        try:
            names = rig.Names(rig.books_path())
            chats = store.chats(names, addresses, c)
        finally:
            store.close()
        lost = _lost_hides(rig, raw, caller, chats) if mine.answer == "lost" and not own else set()
        # The book closes a shared contact of a key a scope's book holds, whatever that one's switch record says.
        closed = {c._messenger_handle_key(h) for _scope, ch, h in book["scope_handles"] if ch == c.IMESSAGE and not own}
        chats = [x for x in _seen_chats(rig, lists, own, chats) if x["id"] not in lost]
        shut = [x for x in chats if x["key"] and c._messenger_handle_key(x["key"]) in closed]
        chats = [x for x in chats if x not in shut]
        old, gone = _old_list(lists, unit)
        live = [(i + 1, item) for i, item in enumerate(old) if not rig.entry_problem(item, unit)]
        ends = tuple(who for x in shut if (who := tuple(i for i, item in live if rig.entry_matches_chat(item, x))))
        rows = _judge(rig, old, unit, chats, strict=PUBLIC in lists["book"])
    except rig.Refused as e:
        raise c.Refused("refused: %s" % e)
    except RecursionError:
        raise c.Refused("refused: an iMessage list does not read (nested too deep)")
    kept, replaced = without_imessage(raw)
    left: tuple[c.ImessageEntry, ...] = ()
    if raw:
        after = c.imessage_entries(dict(raw, contacts=[row for _, row in kept]), unit, caller.reg)
        left = tuple(e._replace(position=kept[e.position - 1][0], name=_as_written(kept[e.position - 1][1], e.name)) for e in after)
    named = {n for r in rows for n in (*r.grants, *r.hides, *r.keyless)}
    keys = {x["id"]: x["key"] for x in chats}
    account = None if own else _account_fault(book, raw)
    token = _token("imessage", unit, mine.answer, gone, old, raw, left, account, ends,
                   [[r[3:], [keys[n] for ids in r[3:6] for n in ids]] for r in rows])
    return Plan(unit, mine.answer == "lost", gone, rows, tuple(
        x for x in chats if x["id"] not in named and x["key"] is not None), replaced, left,
        account, names.stores_found > 0, token, {x["id"]: x for x in chats}, tuple(row for _, row in kept),
        _live_shared(book, own, kept) if own else (), ends)


def _live_shared(book: Mapping[str, Any], own: str, kept: list[tuple[int, Any]]) -> tuple[Mapping[str, Any], ...]:
    """The shared contacts that are live once this scope's book holds what the plan leaves: one that only an iMessage
    handle there had closed is back."""
    scoped = [(name, dict(data, contacts=[row for _, row in kept]) if name == own else data)
              for name, data in book["_raw"].items() if name != PUBLIC]
    return tuple(x for x in c.compile_book(book.get("raw_reg"), book["_raw"].get(PUBLIC), scoped)["contacts"] if x["_file"] is None)


def read_answers(bind: Sequence[str], drop: Sequence[str]) -> Answers:
    """`--bind ENTRY=#N[,#N...]` and `--drop ENTRY|#N|all`, each as often as wanted."""
    binds: set[tuple[int, int]] = set()
    for text in bind:
        m = re.fullmatch(r"([0-9]{1,9})=(#[0-9]{1,18}(?:,#[0-9]{1,18})*)", text)
        if m is None:
            raise c.Refused("refused: --bind takes an entry's place and its chats: --bind '2=#24,#17'")
        binds |= {(int(m[1]), int(n[1:])) for n in m[2].split(",")}
    words = [word for text in drop for word in text.split(",")]
    if not all(re.fullmatch(r"all|[0-9]{1,9}|#[0-9]{1,18}", word) for word in words):
        raise c.Refused("refused: --drop takes a chat, an entry's place or all: --drop '#24', --drop 2")
    out = Answers(frozenset(binds), frozenset(int(w) for w in words if w.isdigit()),
                  frozenset(int(w[1:]) for w in words if w[0] == "#"), "all" in words)
    if out.everything and (binds or out.entries or out.chats):
        raise c.Refused("refused: --drop all lets go of the whole list: it goes with no other answer")
    return out


def _bound(p: Plan, a: Answers, dropped: set[int]) -> dict[str, int]:
    """{key: the entry it is bound to}: what the entries that stay grant, then the owner's binds."""
    applied: dict[str, int] = {}
    for row in p.rows:
        for n in row.grants if row.position not in dropped else ():
            if n not in a.chats:
                applied.setdefault(p.chats[n]["key"], row.position)
    for entry, n in sorted(a.binds):
        key = p.chats[n]["key"]
        if key is None:
            raise c.Refused("refused: #%d cannot be on the book: it has no key" % n)
        if applied.setdefault(key, entry) != entry:
            raise c.Refused("refused: #%d is bound twice, to entries %d and %d" % (n, applied[key], entry))
    for n in sorted(a.chats):  # two rows of the store may be one chat to the book, which lists both or neither
        if p.chats[n]["key"] in applied:
            raise c.Refused("refused: #%d is let go, and entry %d lists it, by that number or by another with the same key" % (
                n, applied[p.chats[n]["key"]]))
    return applied


def _contacts(p: Plan, applied: Mapping[str, int], rows: Mapping[str, tuple[int, ...]]) -> tuple[dict[str, Any], ...]:
    """The contacts to write, each under a free name: its chat's title as `imessage-rig allow` has it, or for a chat
    with none the name its entry gave it. One shared contact's name is free: the one this list's key closes."""
    taken: list[Any] = [*p.kept, *(x for x in p.shared if x["handles"].get(c.IMESSAGE) not in applied)]
    out = []
    for key, entry in applied.items():
        kind = "group" if c.GROUP.fullmatch(key) else "person"
        titles = [p.chats[n]["name"] for n in rows[key] if p.chats[n]["has_name"]]
        name = c._free_name(titles[0] if titles else p.rows[entry - 1].title, kind, taken)
        out.append({"name": name, **({"kind": kind} if kind == "group" else {}), "scopes": [p.unit], "send": "confirm",
                    "handles": {c.IMESSAGE: key}})
        taken.append(out[-1])
    return tuple(out)


def settle(p: Plan, a: Answers) -> Settled:
    """The plan with the owner's answers. An entry that lists nothing, or nothing any more, needs one of its own. A chat
    that is not listed needs one too, or each entry that names it let go. A chat this caller cannot see is refused as a
    missing one."""
    places = {row.position for row in p.rows}
    to = {entry for entry, _ in a.binds}
    dropped = places if a.everything else set(a.entries)
    dropped |= {row.position for row in p.rows if row.repeats and set(row.repeats) <= dropped and row.position not in to}
    for entry in sorted(to | dropped):
        if entry not in places:
            raise c.Refused("refused: this list has no entry %d" % entry)
        if entry in to and entry in dropped:
            raise c.Refused("refused: entry %d is both bound and let go" % entry)
    for n in sorted({n for _, n in a.binds} | a.chats):
        if n not in p.chats:
            raise c.Refused("refused: no such chat: #%d" % n)
    if a.binds and not p.cards:
        raise c.Refused("refused: no Contacts store was found, so a chat another list hides would not be known: bind none")
    named: dict[int, set[int]] = {}
    for row in p.rows:
        for n in row.names:
            named.setdefault(n, set()).add(row.position)
    for n in sorted(a.chats - set(named)):
        raise c.Refused("refused: no entry names #%d: there is nothing to let go" % n)

    bound = _bound(p, a, dropped)
    rows = {key: tuple(sorted(n for n, x in p.chats.items() if x["key"] == key)) for key in bound}
    applied = dict(sorted(bound.items(), key=lambda item: (item[1], rows[item[0]])))
    contacts = _contacts(p, applied, rows)
    open_rows = [row.position for row in p.rows if not row.repeats and row.position not in dropped | set(applied.values())]
    off = [n for n in sorted(named) if p.chats[n]["key"] not in applied]
    open_chats = [n for n in off if n not in a.chats and not named[n] <= dropped]
    waiting = ["entries " + ", ".join(map(str, open_rows))] * bool(open_rows) + ["chats " + _ids(open_chats)] * bool(open_chats)
    if p.lost and not p.rows and not a.everything:
        waiting = ["--drop all"]
    gone = tuple(n for n in off if n not in open_chats)
    cards = {card for key in rows for n in rows[key] for card in p.chats[n]["cards"]}
    held = tuple(n for n in gone if cards & p.chats[n]["cards"])
    token = _token("settled", p.token, contacts, sorted(a.binds), sorted(dropped), [(n, p.chats[n]["key"]) for n in gone],
                   held, a.everything)
    return Settled(contacts, applied, tuple(rows[key] for key in applied), tuple(sorted(dropped)), gone, held, tuple(waiting), token)


def _ids(ids: Iterable[int]) -> str:
    return ", ".join("#%d" % n for n in ids)


def _as_written(row: Any, name: str) -> str:
    """A contact's whole name, for `_word` to mask: the book's own reading has cut it, maybe inside a number."""
    raw = row.get("name") if isinstance(row, dict) else None
    return raw if isinstance(raw, str) and raw.strip() else name


def _masked(text: str) -> str:
    # Comms' mask and the rig's each name the marks they know, and one after the other they leave part of a number that mixes
    # them: NUMBER names none. It comes before comms' scrub, which takes a word with an `@` alone and would split a number there.
    folded = " ".join("".join(x for x in text.replace(RIG_MASK, "0" * 7) if not unicodedata.category(x).startswith("C")).split())
    return c.scrub_pii(c.comms_state.sub_folded(NUMBER, "…", folded))


def _word(text: str) -> str:
    return c._safe_word(_masked(text))  # masked before the cut, which could leave part of a number


def _entry_line(row: Row, scoped: bool) -> str:
    parts = ["%3d  %s" % (row.position, row.name)]
    if row.why:
        parts.append("closed (%s)" % _masked(row.why))
    if row.grants:
        parts.append("grants " + _ids(row.grants))
    if row.hides:
        parts.append(("hides " if scoped else "names, and does not list, ") + _ids(row.hides))
    if row.keyless:
        parts.append("%s cannot be on the book: no key" % _ids(row.keyless))
    if row.repeats:
        parts.append("repeats %s" % ", ".join(map(str, row.repeats)))
    if row.closes:
        parts.append("closes iMessage outside this scope: let go, it opens again")
    if len(parts) == 1 or (row.why and len(parts) == 2):
        parts.append("reaches no chat you can see")
    return "  ".join(parts)


def _outcome(p: Plan, s: Settled) -> list[str]:
    """What the list becomes, what is let go and what that opens, and what still waits."""
    out = ["on the book it would be %d contacts%s" % (len(s.contacts), ":" if s.contacts else "")]
    out += ["  entry %d: %s  %s" % (entry, _word(row["name"]) or "(unnamed)", _ids(ids))
            for row, entry, ids in zip(s.contacts, s.applied.values(), s.rows)]
    let_go = ["entries " + ", ".join(map(str, s.entries))] * bool(s.entries) + ["chats " + _ids(s.chats)] * bool(s.chats)
    if let_go:
        out.append("let go: " + "; ".join(let_go))
    unlisted = sum(not set(who) <= set(s.entries) for who in p.ends)
    if unlisted:
        out.append("  chats this list grants now that the book would not list: %d" % unlisted)
    if p.unit != PUBLIC:
        done = {*s.entries, *s.applied.values()}
        if len(s.held) < len(s.chats):
            out.append("  this list hides %s no more: it may be seen outside the scope" % _ids(n for n in s.chats if n not in s.held))
        if s.held:
            out.append("  %s stays hidden while a listed chat on its Contacts card is in Messages" % _ids(s.held))
        ends = [row.position for row in p.rows if row.closes and row.position in done]
        if ends:
            out.append("  entries %s close iMessage outside the scope no more" % ", ".join(map(str, ends)))
        # An entry that still lists a chat it granted is not among them: on the book that one's card hides the person's others.
        listed = {n for ids in s.rows for n in ids}
        ends = [row.position for row in p.rows if row.later and not row.repeats
                and row.position in (s.entries if listed & set(row.grants) else done)]
        if ends:
            out.append("  a chat that entries %s name and that is not here now is seen outside once it is" % ", ".join(map(str, ends))
                       if p.cards else "  with no Contacts store it is not known which chats entries %s name: they may be here now, "
                       "and would be seen outside" % ", ".join(map(str, ends)))
    out.append("to settle before an apply: %s" % "; ".join(s.waiting) if s.waiting else "nothing to settle")
    if s.waiting and p.rows:
        out.append("  %slet go with --drop '#24' or --drop 2" % ("list chats for an entry with --bind '2=#24,#17'; " if p.cards else ""))
        if p.unit != PUBLIC and not s.chats:
            out.append("  a chat let go is hidden by this list no more: it may be seen outside the scope")
    return [*out, "plan  %s" % s.token]


def _shown(p: Plan, s: Settled) -> list[str]:
    """The owner's own list, entry by entry, and the chats beside it."""
    scoped = p.unit != PUBLIC
    out = [_entry_line(row, scoped) for row in p.rows]
    bound = {n for ids in s.rows for n in ids}
    others = [x for x in p.others if p.cards and x["id"] not in bound]
    if others:
        out.append("other chats that could be bound, newest first:")
        out += ["  #%-5d %-7s %s" % (x["id"], x["kind"], _word(x["name"]) or "(unnamed)") for x in others if x["has_name"]]
        unnamed = [x["id"] for x in others if not x["has_name"]]
        if unnamed:
            more = " and %d more" % (len(unnamed) - 20) if len(unnamed) > 20 else ""
            out.append("  with no name: %s%s" % (_ids(unnamed[:20]), more))
    if p.replaced:
        out.append("the plan takes the place of the iMessage handles on the book's contacts %s" % ", ".join(map(str, p.replaced)))
    # A shared contact that names a confidential scope is that scope's entry too: by its place alone.
    out += ["FAIL  contact %d on the book%s has %s: it stays, and %s" % (
        e.position, "" if not scoped and e.hides else ", %s," % (_word(e.name) or "(unnamed)"), "a channel or handles comms does not read" if e.key is None else "a chat's key on an unknown channel",
        "closes iMessage outside its scope" if e.key is None else "hides that chat outside its scope") for e in p.left]
    return [*out, *_outcome(p, s)]


def _counted(p: Plan) -> list[str]:
    """The same for a session: no name, no number of a chat, no token."""
    closed, repeats = sum(bool(r.why) for r in p.rows), sum(bool(r.repeats) for r in p.rows)
    out = ["      %d chats granted; %d chats and %d entries to settle; %d entries closed, %d repeated" % (
        sum(len(r.grants) for r in p.rows), len(p.loose), sum(r.open for r in p.rows), closed, repeats)]
    if any(r.closes for r in p.rows):
        out.append("      %d entries with no name close iMessage outside this scope" % sum(r.closes for r in p.rows))
    if p.left:
        out.append("FAIL  %d contacts on the book would still hide chats outside their scope" % len({e.position for e in p.left}))
    return [*out, "      each entry is shown at the owner's terminal"]


def preview(book: Mapping[str, Any], caller: c.Caller, answers: Answers = NO_ANSWERS) -> tuple[list[str], int]:
    """(lines to print as they are, exit code): 0 where the list is on the book, else 1."""
    if answers != NO_ANSWERS and not caller.terminal:
        raise c.Refused("refused: a list is settled at the owner's terminal")
    p = plan(book, caller)
    if p is None:
        return ["ok    imessage: this list is on the book, and is not imported again"], 0
    out = ["owed  imessage: %s list, %d entries, is not on the book" % ("the public" if p.unit == PUBLIC else "this scope's", len(p.rows))]
    if p.lost:
        out.append("note  it was on the book, and the book holds no record of it now: what was edited there since is not below")
        if p.unit == PUBLIC and c.common.confidential_scopes(reg=caller.reg or {}):
            out.append("note  what it hid for a confidential scope may be lost with it: look at each chat before you list it")
        if not p.rows:
            out.append("note  the old list is %s: %s, and an apply needs --drop all" % (
                "gone too" if p.gone else "empty", "no chat stays listed" if p.unit == PUBLIC else "every chat this scope hid opens"))
    if not p.cards:
        out.append("note  no Contacts store was found: people have no names here, so no person's entry reaches a chat, nor hides one, and no chat can be bound")
    if p.account:
        out.append("FAIL  %s" % p.account)
    return [*out, *(_shown(p, settle(p, answers)) if caller.terminal else _counted(p))], 1

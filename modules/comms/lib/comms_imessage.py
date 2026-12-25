"""comms_imessage — what moving an old iMessage list to the book would do: `comms migrate --rig imessage --check`.

imessage-rig itself judges the old list, by the rules it reads it with: `entry_matches_chat` says what an entry
grants, `entry_hides_chat` and `closed_hides_chat` what it names besides. Nothing is written, the host's memory
included. The owner's terminal sees the caller's own list; any other caller sees counts. Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from typing import Any, Iterable, Mapping, NamedTuple

import commslib as c
from comms_migrate import peer
from comms_state import PUBLIC

ACCOUNT = {"id": "imessage", "rig": "imessage", "scopes": [PUBLIC], "read": "listed"}  # what a public list needs in the book
LETTERS = "bcdfghjkmnpqrstv"  # sixteen, no vowels and no digit: a token spells nothing, and no scrub reads a number in it

# Seven digits with no letter between, whatever marks stand there, and the whole words they are in: the long vowel marks,
# letters to Python, are typed as a dash.
NUMBER = re.compile(r"(?<!\S)\S*?\d(?:[\W_\u30fc\uff70\u3161]*\d){6,}\S*")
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
    token: str

    @property
    def loose(self) -> tuple[int, ...]:
        """The chats an entry only hides, or that can have no key: each needs an answer."""
        return tuple(sorted({n for r in self.rows for n in (*r.hides, *r.keyless)}))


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
        rows.append(Row(i + 1, (_word(name) if isinstance(name, str) else "") or "(no name)", _reason(rig, item, unit, whys[i]),
                        tuple(sorted(mine & keyed)), tuple(sorted(rest & keyed)), tuple(sorted((mine | rest) - keyed)),
                        tuple(sorted(j + 1 for j in repeats)), closes))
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
        chats = _seen_chats(rig, lists, own, chats)
        old, gone = _old_list(lists, unit)
        rows = _judge(rig, old, unit, chats, strict=PUBLIC in lists["book"])
    except rig.Refused as e:
        raise c.Refused("refused: %s" % e)
    except RecursionError:
        raise c.Refused("refused: an iMessage list does not read (nested too deep)")
    raw = book["_raw"].get(unit) or {}
    kept, replaced = without_imessage(raw)
    left: tuple[c.ImessageEntry, ...] = ()
    if raw:
        after = c.imessage_entries(dict(raw, contacts=[row for _, row in kept]), unit, caller.reg)
        left = tuple(e._replace(position=kept[e.position - 1][0], name=_as_written(kept[e.position - 1][1], e.name)) for e in after)
    named = {n for r in rows for n in (*r.grants, *r.hides, *r.keyless)}
    keys = {x["id"]: x["key"] for x in chats}
    account = None if own else _account_fault(book, raw)
    token = _token("imessage", unit, mine.answer, gone, old, raw, left, account,
                   [[r[3:], [keys[n] for ids in r[3:6] for n in ids]] for r in rows])
    return Plan(unit, mine.answer == "lost", gone, rows, tuple(
        x for x in chats if x["id"] not in named and x["key"] is not None), replaced, left,
        account, names.stores_found > 0, token)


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


def _shown(p: Plan) -> list[str]:
    """The owner's own list, entry by entry, and the chats beside it."""
    scoped = p.unit != PUBLIC
    out = [_entry_line(row, scoped) for row in p.rows]
    if p.others:
        out.append("other chats that could be bound, newest first:")
        out += ["  #%-5d %-7s %s" % (x["id"], x["kind"], _word(x["name"]) or "(unnamed)") for x in p.others if x["has_name"]]
        unnamed = [x["id"] for x in p.others if not x["has_name"]]
        if unnamed:
            more = " and %d more" % (len(unnamed) - 20) if len(unnamed) > 20 else ""
            out.append("  with no name: %s%s" % (_ids(unnamed[:20]), more))
    if p.replaced:
        out.append("the plan takes the place of the iMessage handles on the book's contacts %s" % ", ".join(map(str, p.replaced)))
    # A shared contact that names a confidential scope is that scope's entry too: by its place alone.
    out += ["FAIL  contact %d on the book%s has %s: it stays, and %s" % (
        e.position, "" if not scoped and e.hides else ", %s," % (_word(e.name) or "(unnamed)"), "a channel or handles comms does not read" if e.key is None else "a chat's key on an unknown channel",
        "closes iMessage outside its scope" if e.key is None else "hides that chat outside its scope") for e in p.left]
    waiting = [str(row.position) for row in p.rows if row.open]
    owed = ["entries " + ", ".join(waiting)] * bool(waiting) + ["chats " + _ids(p.loose)] * bool(p.loose)
    if p.lost and not p.rows:
        owed = ["--drop all"]
    out.append("to settle before an apply: %s" % "; ".join(owed) if owed else "nothing to settle")
    if owed and scoped:
        out.append("  a chat let go is hidden by this list no more: it may be seen outside the scope")
    return [*out, "plan  %s" % p.token]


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


def preview(book: Mapping[str, Any], caller: c.Caller) -> tuple[list[str], int]:
    """(lines to print as they are, exit code): 0 where the list is on the book, else 1."""
    p = plan(book, caller)
    if p is None:
        return ["ok    imessage: this list is on the book, and is not imported again"], 0
    out = ["owed  imessage: %s list, %d entries, is not on the book" % ("the public" if p.unit == PUBLIC else "this scope's", len(p.rows))]
    if p.lost:
        out.append("note  it was on the book, and the book holds no record of it now: what was edited there since is not below")
        if not p.rows:
            out.append("note  the old list is %s: %s, and an apply needs --drop all" % (
                "gone too" if p.gone else "empty", "no chat stays listed" if p.unit == PUBLIC else "every chat this scope hid opens"))
    if not p.cards:
        out.append("note  no Contacts store was found: people have no names here, so no person's entry reaches a chat, nor hides one")
    if p.account:
        out.append("FAIL  %s" % p.account)
    return [*out, *(_shown(p) if caller.terminal else _counted(p))], 1

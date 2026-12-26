"""comms_imessage — moving an old iMessage list to the book: `comms migrate --rig imessage --check`, then `--apply`.

imessage-rig itself judges the old list, by the rules it reads it with: `entry_matches_chat` says what an entry
grants, `entry_hides_chat` and `closed_hides_chat` what it names besides. A preview writes nothing, the host's memory
included. The owner's terminal sees the caller's own list; any other caller sees counts.

`settle` takes the owner's answers for what the list leaves open (`--bind 2=#24,#17`, `--drop #24`, `--drop 2`,
`--drop all`) and gives the contacts the list becomes: one for each key, never matched by a name. `apply` makes the plan
again under both locks, and writes the one it was shown, whole, in one file. Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, NamedTuple, Sequence

import commslib as c
from comms_migrate import peer
from comms_state import PUBLIC

ACCOUNT = {"id": "imessage", "rig": "imessage", "scopes": [PUBLIC], "read": "listed"}  # what a public list needs in the book
RECORD = {"v": 1, "source": "book"}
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
    token: str  # before any answer; the token of `_answered` is the one to show
    chats: Mapping[int, dict[str, Any]]  # every chat this caller can see but the ones with yourself, by its `#N`
    kept: tuple[tuple[int, Any], ...]  # the book file's contacts the plan leaves, as `without_imessage` has them
    shared: tuple[Mapping[str, Any], ...]  # for a scope's list, the live shared contacts: their names are taken too
    ends: tuple[tuple[int, ...], ...]  # for the public list, each chat it grants that the book would not list: the entries that do
    once: tuple[int, ...]  # for a scope's lost list, the chats its own book file hid and no entry names
    stays: tuple[int, ...]  # the contacts there with the key of a chat this caller cannot see here: they stay, and hide it
    keyless: tuple[int, ...]  # and those whose iMessage handle is no chat's key: what it hides is not known, so no apply
    behind: int  # for the public list, the scopes here whose old lists still hold entries
    fault: str | None  # why this host or this file could not take the move
    digest: str  # of the old list, for the record: the way back asks whether it is still the one that moved

    @property
    def loose(self) -> tuple[int, ...]:
        """The chats an entry only hides, or that can have no key: each needs an answer."""
        return tuple(sorted({*self.once, *(n for r in self.rows for n in (*r.hides, *r.keyless))}))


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


def without_imessage(raw: Mapping[str, Any], sealed: Iterable[int] = (), held: Iterable[str] = ()) -> tuple[list[tuple[int, Any]], tuple[int, ...]]:
    """The contacts of a book file once every iMessage handle is out, each with its place, and the places that had one.
    A contact with no other handle goes with it. Those at the places in `sealed` stay as they stand, and so does a handle
    that is a key in `held`, in its own spelling: one that only hid its chat lists it no more than before."""
    kept, had = [], []
    for n, row in enumerate(raw.get("contacts", []), 1):
        handles = row.get("handles") if isinstance(row, dict) else None
        rest = ({ch: h for ch, h in handles.items() if c._messenger_handle_key(ch) != c.IMESSAGE}
                if isinstance(handles, dict) else None)
        away = {ch: h for ch, h in (handles or {}).items() if ch not in rest and isinstance(h, str) and h in held} if rest is not None else {}
        if rest is None or len(rest) + len(away) == len(handles) or n in sealed:
            kept.append((n, row))
            continue
        had.append(n)
        rest.update(away)
        if rest:
            kept.append((n, dict(row, handles=rest)))
    return kept, tuple(had)


def _old_list(lists: dict[str, Any], unit: str) -> tuple[list[Any], bool]:
    """(the entries as written, whether there is no old list at all)."""
    if unit == PUBLIC:
        return lists["cfg"].get("chats", []), "chats" not in lists["cfg"]
    info = lists["scopes"][unit]
    return info["raw_doc"]["chats"], not os.path.lexists(info["path"])


def list_digest(old: list[Any]) -> str:
    return _token("list", old)


def stored_chats(rig: Any, cfg: Mapping[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    """(every chat of the store with its key, whether a Contacts store was found)."""
    addresses = rig.config_self_addresses(cfg)
    store = rig.Store(rig.db_path())
    try:
        names = rig.Names(rig.books_path())
        return store.chats(names, addresses, c), names.stores_found > 0
    finally:
        store.close()


def _seen_chats(rig: Any, lists: dict[str, Any], own: str | None, chats: list[dict[str, Any]], hid: set[int]) -> list[dict[str, Any]]:
    """The chats no other scope's list hides from this one: an old list by main's rule, also beside a public list
    that is on the book, where the rig itself closes iMessage instead; a list on the book by key. A chat that only
    shares a name with one hidden by key stays where this scope's own list names it, or its lost book `hid` it: the move
    would open it, so it needs an answer."""
    scopes = lists["scopes"]
    by_book = rig.hidden_by_book(chats, dict(lists, scopes={own: scopes[own]} if own else {}), own)
    if by_book is None:
        raise c.Refused("refused: every chat is closed to this caller: a list that must hide a chat has an entry with no key")
    if own:  # as the rig has it with no old list to go by a name
        by_key = rig.hidden_by_book(chats, {"book": {PUBLIC: [], **lists["book"]}, "scopes": {}}, own)
        by_book -= {x["id"] for x in chats if x["id"] not in by_key and (x["id"] in hid or _names(rig, scopes[own], x))}
    others = [info for name, info in scopes.items() if name != own]
    return [chat for chat in chats if chat["kind"] != "self" and chat["id"] not in by_book and not any(_names(rig, info, chat) for info in others)]


def _names(rig: Any, info: Mapping[str, Any], chat: dict[str, Any]) -> bool:
    """Whether an old list hides the chat from every other caller."""
    return any(rig.entry_hides_chat(e, chat) for e in info["good"]) or any(rig.closed_hides_chat(e, chat) for e, _ in info["bad"])


def _shared_hides(rig: Any, entries: Sequence[c.ImessageEntry], caller: c.Caller, chats: list[dict[str, Any]], lost: bool) -> set[int]:
    """The chats that a shared contact hides for a confidential scope it names, once the public list is on the book: that
    contact is the scope's, and stays. A list that was on the book hid them there, whatever the old list says."""
    keyless = [e.position for e in entries if e.hides and e.key is None]
    if lost and keyless:
        raise c.Refused("refused: %s in the lost book names a confidential scope and has no key: what it hides is not known "
                        "until it is mended" % ("contact %d" % keyless[0] if caller.terminal else "a contact"))
    return _hidden_by(rig, entries, chats, public_on_book=True)


def _hidden_by(rig: Any, entries: Sequence[c.ImessageEntry], chats: list[dict[str, Any]], *, public_on_book: bool) -> set[int]:
    """The chats that entries with a key hide from a caller outside, as the rig has it."""
    book = {"list": [e for e in entries if e.key is not None], **({"public": []} if public_on_book else {})}
    return set(rig.hidden_by_book(chats, {"book": book, "scopes": {}}, None))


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


def _fault(book: Mapping[str, Any], cfg: Any, projects: Any, unit: str) -> str | None:
    """Why a move could not be kept: git holds the scope's file, or this host's memory of the move cannot be written."""
    state = c.comms_state
    anchor = None if unit == PUBLIC else state.anchor_checkout(unit, book.get("raw_reg"), projects_dir=projects, config_dir=cfg)
    if anchor is not None:
        try:
            state.refuse_shared_anchor(unit, anchor, book.get("raw_reg"), projects_dir=projects, config_dir=cfg)
        except c.Refused as e:
            return str(e).replace("refused: ", "", 1)
    checkout = anchor is not None and os.path.lexists(anchor / ".git")
    if anchor is not None and not checkout and any(os.path.lexists(p / ".git") for p in Path(os.path.realpath(anchor)).parents):
        return "this scope's folder lies inside another checkout, whose git would see the book file: comms keeps it out of git only at a checkout's top"
    if anchor is not None and checkout:  # git is asked itself: it may hold a file that is gone from the folder, and no exclude covers that
        said = state.run_git(anchor, "ls-files", "--error-unmatch", "--", str(state.SCOPE_BOOK_REL))
        if said is not None and said.returncode == 0:
            return "git tracks this scope's book file: take it out of git first"
        if said is None or said.returncode != 1:
            return "git does not say whether it tracks this scope's book file"
        shown = state.book_in_sight(anchor, written=False)
        if shown:
            return str(shown)
    then = c.comms_switch.look(cfg, "imessage", unit, lambda: ({"switched": {"imessage": RECORD}}, None))
    return None if then.answer == c.comms_switch.BOOK else "this host could not keep the move: %s" % then.why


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
        chats, cards = stored_chats(rig, lists["cfg"])
        was_on = mine.answer == "lost"
        entries = c.imessage_entries(raw, unit, caller.reg) if raw else []
        kept_shut = _shared_hides(rig, entries, caller, chats, was_on) if not own else set()
        # The book closes a shared contact of a key a scope's book holds, whatever that one's switch record says.
        closed = {c._messenger_handle_key(h) for _scope, ch, h in book["scope_handles"] if ch == c.IMESSAGE and not own}
        hid = _hidden_by(rig, entries, chats, public_on_book=PUBLIC in lists["book"]) if own and was_on else set()
        chats = _seen_chats(rig, lists, own, chats, hid)
        shut = [x for x in chats if x["id"] in kept_shut or (x["key"] and c._messenger_handle_key(x["key"]) in closed)]
        chats = [x for x in chats if x not in shut]
        old, gone = _old_list(lists, unit)
        live = [(i + 1, item) for i, item in enumerate(old) if not rig.entry_problem(item, unit)]
        ends = tuple(who for x in shut if (who := tuple(i for i, item in live if rig.entry_matches_chat(item, x))))
        rows = _judge(rig, old, unit, chats, strict=PUBLIC in lists["book"])
        behind = 0 if own else sum(bool(info["good"] or info["bad"]) for info in lists["scopes"].values())
    except rig.Refused as e:
        raise c.Refused("refused: %s" % e)
    except RecursionError:
        raise c.Refused("refused: an iMessage list does not read (nested too deep)")
    kept, replaced = without_imessage(raw, {e.position for e in entries if e.hides} if not own else ())
    left: tuple[c.ImessageEntry, ...] = ()
    if raw:
        after = c.imessage_entries(dict(raw, contacts=[row for _, row in kept]), unit, caller.reg)
        left = tuple(e._replace(position=kept[e.position - 1][0], name=_as_written(kept[e.position - 1][1], e.name)) for e in after)
    named = {n for r in rows for n in (*r.grants, *r.hides, *r.keyless)}
    keys = {x["id"]: x["key"] for x in chats}
    once = tuple(sorted((hid & {*keys}) - {n for r in rows for n in r.names}))
    here = {*keys.values()} - {None}
    away = [e for e in entries if own and was_on and e.key not in here and e.position not in {x.position for x in left}]
    keyless = tuple(sorted({e.position for e in away if e.key is None}))
    # No answer can name such a chat, and with its key gone it would open once it is back: the contact stays, with that key.
    stays = tuple(sorted({e.position for e in away if e.key is not None}))
    if stays:
        held = {e.key for e in away if e.key is not None}
        kept, replaced = without_imessage(raw, held=held)
        # Such a contact goes on hiding the group its entry names by id.
        rows = tuple(r._replace(later=False) if not r.why and old[r.position - 1]["kind"] == "group"
                     and "group:" + old[r.position - 1]["id"] in held else r for r in rows)
    account = None if own else _account_fault(book, raw)
    token = _token("imessage", unit, mine.answer, gone, old, raw, left, account, ends, [keys[n] for n in once], stays, keyless,
                   book["_raw"].get(PUBLIC) if own else None,  # which of its contacts the move closes or brings back
                   [[r[3:], [keys[n] for ids in r[3:6] for n in ids]] for r in rows])
    return Plan(unit, mine.answer == "lost", gone, rows, tuple(
        x for x in chats if x["id"] not in named and x["key"] is not None), replaced, left,
        account, cards, token, {x["id"]: x for x in chats}, tuple(kept),
        _live_shared(book, own, kept) if own else (), ends, once, stays, keyless, behind, _fault(book, cfg, pj, unit), list_digest(old))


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
    taken: list[Any] = [*(row for _, row in p.kept), *(x for x in p.shared if x["handles"].get(c.IMESSAGE) not in applied)]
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
    for n in p.once:
        named[n] = set()
    for n in sorted(a.chats - set(named)):
        raise c.Refused("refused: no entry names #%d: there is nothing to let go" % n)

    bound = _bound(p, a, dropped)
    rows = {key: tuple(sorted(n for n, x in p.chats.items() if x["key"] == key)) for key in bound}
    applied = dict(sorted(bound.items(), key=lambda item: (item[1], rows[item[0]])))
    contacts = _contacts(p, applied, rows)
    open_rows = [row.position for row in p.rows if not row.repeats and row.position not in dropped | set(applied.values())]
    off = [n for n in sorted(named) if p.chats[n]["key"] not in applied]
    cards = {card for key in rows for n in rows[key] for card in p.chats[n]["cards"]}
    # One that only the lost book hid has no entry to go with, and stays hidden by a listed chat's card.
    open_chats = [n for n in off if n not in a.chats and not a.everything and (
        not named[n] <= dropped if named[n] else not cards & p.chats[n]["cards"])]
    waiting = ["entries " + ", ".join(map(str, open_rows))] * bool(open_rows) + ["chats " + _ids(open_chats)] * bool(open_chats)
    if p.lost and not p.rows and not a.everything:
        waiting = ["--drop all"]
    gone = tuple(n for n in off if n not in open_chats)
    held = tuple(n for n in gone if cards & p.chats[n]["cards"])
    token = _token("settled", p.token, contacts, sorted(a.binds), sorted(dropped), [(n, p.chats[n]["key"]) for n in gone],
                   held, a.everything)
    return Settled(contacts, applied, tuple(rows[key] for key in applied), tuple(sorted(dropped)), gone, held, tuple(waiting), token)


def _answered(book: Mapping[str, Any], p: Plan, a: Answers) -> Settled:
    """`settle`, with a token that covers what the written file would do to other contacts too, which every book here has a say in."""
    s = settle(p, a)
    return s._replace(token=_token("turned", s.token, _turned(book, p, _written(book, p, s))))


def _written(book: Mapping[str, Any], p: Plan, s: Settled) -> dict[str, Any]:
    """The list's book file as an apply writes it. Its other contacts, accounts and switch records stay."""
    raw = book["_raw"].get(p.unit)
    new = dict(raw) if raw else {"v": 1, **({} if p.unit == PUBLIC else {"scope": p.unit}), "accounts": []}
    if p.unit == PUBLIC and not any(a["_file"] is None and a["rig"] == "imessage" for a in book["accounts"]):
        new["accounts"] = [*new.get("accounts", []), ACCOUNT]
    new["contacts"] = [*(row for _, row in p.kept), *s.contacts]
    new["switched"] = {**new.get("switched", {}), "imessage": {**RECORD, "applied": s.applied, "list": p.digest, **_let_go(p, s)}}
    return new


def _let_go(p: Plan, s: Settled) -> dict[str, list[Any]]:
    """For the record, the places alone of the entries that stay without a chat they name, and the keys an entry was bound
    to that it would not list: the way back tells of both."""
    short = [row.position for row in p.rows if row.position not in s.entries and set(row.names) & set(s.chats)]
    # A chat stands under the first of the entries that list it, so one of the same name lists what that one does.
    lists = {row.position: {*row.grants, *(n for j in row.repeats if p.rows[j - 1].title == row.title for n in p.rows[j - 1].grants)} for row in p.rows}
    bound = sorted(key for (key, place), ids in zip(s.applied.items(), s.rows) if not set(ids) <= lists[place])
    return {**({"let_go": short} if short else {}), **({"bound": bound} if bound else {})}


def _turned(book: Mapping[str, Any], p: Plan, new: Mapping[str, Any]) -> tuple[list[tuple[str, str]], list[tuple[bool, int, int]]]:
    """What the written file does to contacts besides the list: those it would close, live now and staying, or put there by
    the plan, each as (its name, why); and those it brings back, closed now, each as (in this list's own file, its place there now, and in the written one)."""
    mine = None if p.unit == PUBLIC else p.unit

    def judged(data: Mapping[str, Any]) -> tuple[dict[tuple[str | None, int], str], dict[tuple[str | None, int], str]]:
        files = {**book["_raw"], p.unit: data}
        scoped = [(name, raw) for name, raw in files.items() if name != PUBLIC]
        got = c.compile_book(book.get("raw_reg"), files.get(PUBLIC), scoped)
        return ({(x["_file"], x["_index"]): x["name"] for x in got["contacts"]},
                {(x["_file"], x["_index"]): x["_closed_by"] for x in got["closed_contacts"]})

    before, (after, why) = judged(book["_raw"].get(p.unit) or {})[0], judged(new)
    now = {(mine, place - 1): (mine, i) for i, (place, _) in enumerate(p.kept)}  # each contact's place in the file, then and now
    # One that `stays` for a key in another spelling alone lists nothing any more, as if it had gone: it only hides.
    hiding = {(mine, place - 1) for place, row in p.kept if place in p.stays and c.IMESSAGE not in row["handles"]
              and all(c._messenger_handle_key(ch) == c.IMESSAGE for ch in row["handles"])}
    closed = [(name, now.get(at, at)) for at, name in before.items()
              if (at[0] != mine or at in now) and at not in hiding and now.get(at, at) not in after]
    closed += [(row["name"], (mine, i)) for i, row in enumerate(new["contacts"]) if i >= len(p.kept) and (mine, i) not in after]
    was = {at: then for then, at in now.items()}
    back = [(was.get(at) if at[0] == mine else at, at) for at in after if at[0] in (None, mine)]  # None: the plan's own contact
    return [(name, why.get(at, "")) for name, at in closed], [(at[0] == mine, then[1] + 1, at[1] + 1) for then, at in back if then is not None and then not in before]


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


def _unlisted(p: Plan, s: Settled) -> list[str]:
    n = sum(not set(who) <= set(s.entries) for who in p.ends)
    return ["  chats this list grants now that the book would not list: %d" % n] * bool(n)


def _and_kept(p: Plan) -> str:
    return " and %d kept from the lost book" % len(p.stays) if p.stays else ""


def _outcome(p: Plan, s: Settled) -> list[str]:
    """What the list becomes, what is let go and what that opens, and what still waits."""
    out = ["on the book it would be %d contacts%s%s" % (len(s.contacts), _and_kept(p), ":" if s.contacts else "")]
    out += ["  entry %d: %s  %s" % (entry, _word(row["name"]) or "(unnamed)", _ids(ids))
            for row, entry, ids in zip(s.contacts, s.applied.values(), s.rows)]
    let_go = ["entries " + ", ".join(map(str, s.entries))] * bool(s.entries) + ["chats " + _ids(s.chats)] * bool(s.chats)
    if let_go:
        out.append("let go: " + "; ".join(let_go))
    out += _unlisted(p, s)
    if p.unit != PUBLIC:
        done = {*s.entries, *s.applied.values()}
        if len(s.held) < len(s.chats):
            out.append("  this list hides %s no more: it may be seen outside the scope" % _ids(n for n in s.chats if n not in s.held))
        if s.held:
            out.append("  %s stays hidden while a listed chat on its Contacts card is in Messages" % _ids(s.held))
        # The lost book hid the person's others by the card alone: one that is not in the store now is in no plan.
        mates = [n for n in s.chats if n in p.once and n not in s.held and p.chats[n]["kind"] == "person" and (p.chats[n]["cards"] or not p.cards)]
        if mates:
            out.append("  another chat of the person in %s that is not shown here, for now or because another list closes it to you, "
                       "may be seen outside" % _ids(mates))
        ends = [row.position for row in p.rows if row.closes and row.position in done]
        if ends:
            out.append("  entries %s close iMessage outside the scope no more" % ", ".join(map(str, ends)))
        # An entry that still lists a chat it granted is not among them: on the book that one's card hides the person's others.
        listed = {n for ids in s.rows for n in ids}
        ends = [row.position for row in p.rows if row.later and not row.repeats
                and row.position in (s.entries if listed & set(row.grants) else done)]
        if ends:
            # One that another scope's old list hides by the same name is not told from one that is not here: that is its entry.
            out.append("  a chat that entries %s name and that is not shown here, for now or because another list closes it to you, "
                       "may be seen outside" % ", ".join(map(str, ends))
                       if p.cards else "  with no Contacts store it is not known which chats entries %s name: they may be here now, "
                       "and would be seen outside" % ", ".join(map(str, ends)))
    out.append("to settle before an apply: %s" % "; ".join(s.waiting) if s.waiting else "nothing to settle")
    if s.waiting and p.rows and p.cards:
        out.append("  list chats for an entry with --bind '2=#24,#17'; let go with --drop '#24' or --drop 2")
        if p.unit != PUBLIC and not s.chats:
            out.append("  a chat let go is hidden by this list no more: it may be seen outside the scope")
    return [*out, "plan  %s" % s.token]


def _in_the_way(p: Plan) -> list[str]:
    """What keeps any answer from being applied, for every caller to read: it names no chat and no scope."""
    out = ["FAIL  %s" % why for why in (p.account, p.fault) if why]
    if p.rows and not p.cards:
        out.append("FAIL  no Contacts store was found: which people the old list names is not known, so it cannot move from this host")
    if p.behind:
        out.append("owed  %d confidential scope lists here move first, each from inside its scope" % p.behind)
    return out


def _is_the_scopes(p: Plan, e: c.ImessageEntry) -> bool:
    """A shared contact that names a confidential scope and has a key: meant to stay, and to hide its chat."""
    return p.unit == PUBLIC and bool(e.hides) and e.key is not None


def _still_hiding(p: Plan) -> list[str]:
    """What would go on hiding beside the plan. A shared contact that names a confidential scope is that scope's entry
    too: by its place alone, and with a key it is meant to."""
    out = []
    shut = {e.position for e in p.left if not _is_the_scopes(p, e)}
    for e in p.left:
        if _is_the_scopes(p, e):
            if e.position not in shut:
                out.append("note  contact %d on the book names a confidential scope: it stays, and hides its chat outside that scope" % e.position)
            continue
        if p.unit == PUBLIC and e.hides:
            out.append("FAIL  contact %d on the book names a confidential scope and has a handle that is no chat's key, or none, so it would "
                       "close iMessage outside that scope: no verb takes it off, mend the book file by hand" % e.position)
            continue
        out.append("FAIL  contact %d on the book, %s, has %s: it stays, and %s" % (
            e.position, _word(e.name) or "(unnamed)",
            "a channel or handles comms does not read" if e.key is None else "a chat's key on an unknown channel",
            "closes iMessage outside its scope" if e.key is None else "hides that chat outside its scope"))
    return out + ["FAIL  contact %d in the lost book has an iMessage handle that is no chat's key: what it hides is not known, and would open. "
                  "Take it off (comms contact remove NAME --channel imessage), or mend the book file by hand" % n for n in p.keyless]


def _closings(book: Mapping[str, Any], p: Plan, s: Settled, *, applied: bool = False) -> list[str]:
    closed, back = _turned(book, p, _written(book, p, s))
    says = "closed until now, is live again" if applied else "closed now, is live again after this"
    out = ["note  contact %d on the %s, %s, for every handle it keeps" % (now if applied else then, "book" if own else "shared book", says)
           for own, then, now in back]
    names = [_word(name) or "(unnamed)" for name, why in closed if "confidential scope's book" in why]
    if names:
        out.append("FAIL  the book would then close %s, for every channel: a chat may stand in one book alone. Let it go here, or first, from "
                   "outside this scope, take it off there: comms contact remove NAME --channel imessage" % ", ".join(names))
    return out + ["FAIL  the book would then close %s, for every channel (%s): mend that in the book file first" % (_word(name) or "(unnamed)", _masked(why))
                  for name, why in closed if "confidential scope's book" not in why]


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
    if p.once:
        out.append("the lost book hid %s, which no entry names: %s" % (
            _ids(p.once), "with no entry to list it for, --drop all opens it, and the book's switch record put back keeps it" if not p.rows
            else "list each for an entry, or let it go" if p.cards else "each waits for a Contacts store"))
    if p.stays:
        out.append("  its contacts %s have the key of a chat that is not shown here: they stay, after --drop all too, and hide it"
                   % ", ".join(map(str, p.stays)))
    out += _still_hiding(p)
    return [*out, *_outcome(p, s)]


def _counted(p: Plan) -> list[str]:
    """The same for a session: no name, no number of a chat, no token."""
    closed, repeats = sum(bool(r.why) for r in p.rows), sum(bool(r.repeats) for r in p.rows)
    out = ["      %d chats granted; %d chats and %d entries to settle; %d entries closed, %d repeated" % (
        sum(len(r.grants) for r in p.rows), len(p.loose), sum(r.open for r in p.rows), closed, repeats)]
    if any(r.closes for r in p.rows):
        out.append("      %d entries with no name close iMessage outside this scope" % sum(r.closes for r in p.rows))
    left = {e.position for e in p.left if not _is_the_scopes(p, e)}
    if left:
        out.append("FAIL  %d contacts on the book would still hide chats outside their scope" % len(left))
    if p.keyless:
        out.append("FAIL  %d contacts in the lost book have an iMessage handle that is no chat's key" % len(p.keyless))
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
                "gone too" if p.gone else "empty", "no chat stays listed" if p.unit == PUBLIC else
                "every chat this scope hid opens" + ", bar one that is not shown here" * bool(p.stays)))
    if not p.cards:
        out.append("note  no Contacts store was found: people have no names here, so no person's entry reaches a chat, nor hides one, and no chat can be bound")
    if p.unit == PUBLIC:
        out.append("note  %s" % ("every host that shares this book reads the list from it once it moves: move the scopes' lists on each of them first"
                                 if book["_raw"].get(PUBLIC) is not None else
                                 "no shared book on this host: an apply makes one here; if other hosts have one, link it first"))
    out += _in_the_way(p)
    if not caller.terminal:
        return [*out, *_counted(p)], 1
    s = _answered(book, p, answers)
    return [*out, *_closings(book, p, s), *_shown(p, s)], 1


def apply(caller: c.Caller, answers: Answers, token: str) -> tuple[list[str], int]:
    """Write the plan `token` names, with the same answers, at the owner's terminal: one file, in one rename. The old list
    stays as it is. A cut before the rename leaves everything as it was; after it, the list is on the book."""
    return at_terminal(caller, lambda: _apply_locked(caller, answers, token))


def at_terminal(caller: c.Caller, write: Callable[[], tuple[list[str], int]]) -> tuple[list[str], int]:
    """`write` under both locks, for the owner's terminal alone."""
    said = c._hand_decision({}, caller, "migrate-apply", None, set(), {})
    if said != "runs at the terminal":
        raise c.Refused(str(said))
    _hm, _cfg, st, _pj = c.comms_state.resolve_roots()
    rig = peer("imessage")
    try:
        # The rig's own lock first, as its `allow` takes them: an edit of the old list waits, or is in the plan.
        with rig.list_lock(), c.comms_state.file_lock(st / "comms" / ".book.lock"):
            return write()
    except rig.Refused as e:
        raise c.Refused("refused: %s" % e)


def _apply_locked(caller: c.Caller, answers: Answers, token: str) -> tuple[list[str], int]:
    book = c.load_book(reg=caller.reg, include_state=False)
    if book["shared_error"] or book["scope_errors"]:
        raise c.Refused("refused: a comms book does not read")
    p = plan(book, caller)
    if p is None:
        return ["ok    imessage: this list is on the book, and is not imported again"], 0
    s = _answered(book, p, answers)
    if token != s.token:
        raise c.Refused("refused: that is not the plan as it stands now, with these answers: read --check again")
    if s.waiting:
        raise c.Refused("refused: this plan has entries or chats to settle first: --check names them")  # a row of places would be masked here
    turned = _closings(book, p, s, applied=True)
    stops = [x for x in (*_in_the_way(p), *_still_hiding(p), *turned) if not x.startswith("note")]
    if stops:
        raise c.Refused("refused: %s" % "; ".join(x[6:] for x in stops))
    scope = None if p.unit == PUBLIC else p.unit
    path, anchor = c.comms_state._book_target_path(book, scope)
    new = _written(book, p, s)
    c.comms_state._save_raw_book(path, new, scope, anchor, book)
    try:  # this host's memory follows the record here, not at the rig's next call
        now = c.imessage_units(caller.reg)[p.unit]
        listed = [str(e.key) for e in c.imessage_entries(new, p.unit, caller.reg) if e.grants]  # the plan's, and what `stays` has
        same = now.answer == c.comms_switch.BOOK and sorted(str(e.key) for e in now.entries if e.grants) == sorted(listed)
        why = now.why or (None if same else "it changed again")
    except (c.Refused, OSError) as e:  # never "refused": the book is written
        why = str(e).replace("refused: ", "", 1)
    if why:
        return ["FAIL  imessage: the book was written, and does not read back so on this host: %s" % why], 1
    out = ["ok    imessage: %s list is on the book, %d contacts%s; the old one stays as it is, and is not read" % (
        "the public" if scope is None else "this scope's", len(s.contacts), _and_kept(p))]
    return [*out, *turned, *("note  " + x.strip() for x in _unlisted(p, s))], 0

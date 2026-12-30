"""comms_imessage_back — an iMessage list back from the book to its old list: `comms migrate --rig imessage --rollback`.

The switch record becomes `legacy`, and each host reads its own old list again. Nothing else is written: the contacts stay
in the book file, where no rig reads them, and a later move takes their place. The preview compares this host's old list
with the book as imessage-rig itself reads both, and names each chat, old entry and contact that would not be as it is
now; an apply waits until each is accepted (`--accept '#4'`, `--accept 3`, `--accept 'Sam Sample'`).

The record says which place of the old list each key came from. That counts only while the old list is the one that moved;
any other is compared through this host's store. Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import shlex
from typing import Any, Iterable, Mapping, NamedTuple, Sequence

import comms_imessage as m
import commslib as c
from comms_state import PUBLIC

BOOK, OLD, LOST, REFUSE = c.comms_switch.BOOK, c.comms_switch.OLD, c.comms_switch.LOST, c.comms_switch.REFUSE
HERE = "comms migrate --rig imessage"


class Item(NamedTuple):
    """One thing that changes and that the owner accepts, by any of `words`; the first is the one shown."""

    kind: str  # entry, chat, contact, or the end of a closing
    words: tuple[str, ...]
    says: str
    chats: tuple[int, ...] = ()  # what it tells of, by `#N`


class Way(NamedTuple):
    """The way back as it stands."""

    unit: str
    entries: int  # how many the old list has
    items: tuple[Item, ...]
    notes: tuple[str, ...]  # for every caller to read
    shown: tuple[str, ...]  # for the owner's terminal
    stops: tuple[str, ...]
    write: dict[str, Any]
    moved: str  # changes with anything this was made from


class _Seen(NamedTuple):
    """What the comparison reads: the caller's list on the book and its old one, and the chats this caller may be told of."""

    rig: Any
    own: str | None
    entries: tuple[c.ImessageEntry, ...]
    old: list[Any]
    rows: tuple[m.Row, ...]
    chats: Mapping[int, dict[str, Any]]
    listed_by: Mapping[int, frozenset[int]]  # each chat's entries of the old list that would list it
    hides: frozenset[int]  # for a scope: the chats its old list hides outside
    opens: frozenset[int]  # and those its book hides there and the old list does not
    applied: Mapping[str, int]
    same: bool  # the old list is the one that moved, so the places in `applied` are its own
    short: frozenset[int]  # the entries of that one that stayed without a chat they name, by the owner's word at the move
    bound: frozenset[str]  # and the keys an entry of it was bound to at the move that it would not list
    beyond: frozenset[int]  # the entries that would list, inside a confidential scope, a chat this caller is not shown
    going: Mapping[int, str]  # the chats the book lists here now that would not be shown at all, each with its key
    behind: tuple[tuple[int, str | None], ...]  # what may open behind an item that names no chat, for the token alone

    def by_key(self, key: str | None) -> frozenset[int]:
        return frozenset(n for n, x in self.chats.items() if key is not None and x["key"] == key)

    @property
    def held(self) -> frozenset[str]:
        """The keys the book lists a chat by."""
        return frozenset(e.key for e in self.entries if e.grants and e.key)

    @property
    def groups(self) -> tuple[frozenset[str], frozenset[str]]:
        """The keys of the groups the old list lists, and of those it names at all, in the store or not."""
        ids = [(r, m._group_id(self.rig, item, r.why)) for r, item in zip(self.rows, self.old)]
        return frozenset("group:" + g for r, g in ids if g and not r.why), frozenset("group:" + g for _, g in ids if g)


def _by_record(book: Mapping[str, Any], units: Mapping[str, c.ImessageUnit], reg: dict[str, Any] | None) -> dict[str, c.ImessageUnit]:
    """The lists by their switch records alone. One that is on the book may refuse, for want of an account or because this
    host's memory does not read: that does not close the way back. A list with no record beside such a memory still refuses."""
    live = {x["_index"] for x in book["contacts"] if x["_file"] is None}
    out = dict(units)
    for unit in units:
        raw = book["_raw"].get(unit)
        if c.comms_switch.on_book(raw, "imessage"):
            entries = c.imessage_entries(raw, unit, reg)
            out[unit] = c.ImessageUnit(BOOK, None, tuple(
                e if unit != PUBLIC or e.position - 1 in live else e._replace(grants=()) for e in entries))
    return out


def _others_ready(units: Mapping[str, c.ImessageUnit], own: str | None) -> None:
    """Refuse out of order, and where another list cannot be judged: what it hides must not be named here."""
    if own and units[PUBLIC].answer == BOOK:
        raise c.Refused("refused: the public list is on the book: it goes back first, from outside every confidential scope")
    for name, u in units.items():
        if name == (own or PUBLIC):
            continue
        if u.answer == LOST:
            raise c.Refused("refused: another iMessage list was on the book, and its book is lost: what it hides is not known "
                            "until that file is restored")
        if u.answer == REFUSE:
            raise c.Refused("refused: another iMessage list does not read (%s): mend that first" % u.why)


def _entry_items(s: _Seen) -> list[Item]:
    """The old entries that would list more than the book does. A group's is judged by its id. A person's by the keys that
    came of it, where this is the list that moved, else by the chats it reaches here."""
    out = []
    for r, item in zip(s.rows, s.old):
        if r.why:
            continue
        came = {key for key, place in s.applied.items() if place == r.position} if s.same else set()
        # A name in another spelling, or a closed entry's, says nothing for this one, bar where the move bound that entry's chats.
        alike = item["kind"] == "group" or any(s.same and place in s.applied.values() or not s.rows[place - 1].why
                                               and s.old[place - 1]["name"] == item["name"] for place in r.repeats)
        if r.repeats and alike and not came and r.position not in s.beyond:
            continue
        reaches = [n for n, places in s.listed_by.items() if r.position in places]
        if item["kind"] == "group":
            whole = "group:" + item["id"] in s.held
        else:
            keys = came or ({s.chats[n]["key"] for n in reaches} if not s.same else set())
            whole = bool(keys) and keys <= s.held and r.position not in s.short
        if not whole or r.position in s.beyond:
            more = tuple(sorted(n for n in reaches if s.chats[n]["key"] not in s.held))
            says = ["it would list %s" % m._ids(more)] * bool(more) + ["it may list a chat that is not shown here now"] * (not more or r.position in s.beyond)
            out.append(Item("entry", (str(r.position),), "entry %d, %s, is not on the book, or not all it stands for: %s" % (
                r.position, r.name, ", and ".join(says)), more))
    return out


def _shared_items(s: _Seen, still_hidden: Iterable[tuple[int, str]]) -> list[Item]:
    """The shared contacts that name a confidential scope, by their place alone: no old list knows what they hide."""
    return [Item("contact", ("contact %d" % e.position,), "contact %d on the book names a confidential scope: %s" % (
        e.position, "it has no chat's key and closes iMessage outside that scope, which would open" if e.key is None else
        "the chat it hides outside that scope would open")) for e in s.entries if e.hides and (e.position, e.key) not in still_hidden]


def _still_hidden(s: _Seen, chats: list[dict[str, Any]], views: Mapping[str | None, Mapping[int, str]], units: Mapping[str, c.ImessageUnit],
                  scopes: Mapping[str, Any]) -> set[tuple[int, str]]:
    """The shared contacts of a scope's, by place and key, whose chat stays hidden from every caller they hide it from: by what
    each of them would see, or, with the chat not here, because a scope that is not the caller's own lists the key on its book
    or names the group in its old list. A contact with two handles is judged by each."""
    out = set()
    named = {name: {"group:%s" % m._group_id(s.rig, item, why) for item, why in [*((x, None) for x in info["good"]), *info["bad"]]}
             for name, info in scopes.items()}
    for e in s.entries:
        if not e.hides or e.key is None:
            continue
        outside = [who for who in views if any(scope != who for scope in e.hides)]
        if any(x["key"] == e.key for x in chats):
            # A scope still on its old list hides by name too, a namesake of that chat with it.
            still = not any(m._hidden_by(s.rig, [e], chats, public_on_book=who is None or units[who].answer == BOOK) & set(views[who]) for who in outside)
        else:
            holders = {name for name, u in units.items() if name != PUBLIC and (
                e.key in named.get(name, ()) or any(x.key == e.key for x in u.entries))}
            still = all(holders - {who} for who in outside)
        if still:
            out.add((e.position, e.key))
    return out


def _contact_items(s: _Seen, raw: Mapping[str, Any]) -> list[Item]:
    """The contacts the old list does not stand in for: one added since that it does not list, and in a scope one that it
    does not hide, or that may be such a one, its chat not being here."""
    out = []
    lists, names = s.groups
    closes = any(r.closes for r in s.rows)
    for e in s.entries:
        if e.key is None and closes:
            continue  # an old entry closes iMessage outside again, which is said
        new, ids = e.key not in s.applied, s.by_key(e.key)
        if not s.own and (e.hides or not e.grants or not new):
            continue
        hidden = closes or e.key in names or bool(ids and ids <= s.hides)
        listed = e.key in lists or bool(ids and all(s.listed_by[n] for n in ids))
        if e.key is not None and (listed if new and e.grants else hidden or (ids and not new)):
            continue
        name = m._as_written(raw["contacts"][e.position - 1], e.name)
        shown = m._word(name) or "(unnamed)"
        if e.key is None:
            says = ["has no chat's key and closes iMessage outside this scope, which would open"]
        else:
            says = ["did not come from the old list" if new else "came from the old list, which may name its chat no more"]
            seen, off = ids & s.opens, sorted(n for n in ids if e.grants and not s.listed_by[n])
            says += ["%s would be listed no more" % m._ids(off)] * bool(off) + ["%s would be seen outside this scope" % m._ids(sorted(seen))] * bool(seen)
            going = sorted(n for n, key in s.going.items() if key == e.key)
            says += ["%s would not be shown here" % m._ids(going)] * bool(going)
            if not ids and not going:
                says.append("no chat of it is here to compare" + ": it may be seen outside this scope once it is" * bool(s.own))
        out.append(Item("contact", (shown, name), "contact %s %s" % (shown, "; ".join(says)), tuple(sorted(ids))))
    return out


def _chat_items(s: _Seen, told: set[int]) -> list[Item]:
    more = {n for n, places in s.listed_by.items() if places and s.chats[n]["key"] not in s.held}
    return [Item("chat", ("#%d" % n,), "chat #%d would be %s" % (n, "listed by the old list" if n in more else "seen outside this scope"), (n,))
            for n in sorted((more | s.opens) - told)]


def _look(book: Mapping[str, Any], caller: c.Caller, units: dict[str, c.ImessageUnit], raw: Mapping[str, Any]) -> tuple[_Seen, list[Item], list[str], list[str], bool]:
    """(what is compared, the items of the shared contacts and of a closing that ends, notes for all, stops, whether there is no old list)."""
    own = caller.scope if caller.confidential else None
    unit = own or PUBLIC
    rig, entries = m.peer("imessage"), units[unit].entries
    if not callable(getattr(rig, "hidden_by_book", None)):
        raise c.Refused("refused: the imessage-rig module is too old")
    record = raw["switched"]["imessage"]
    try:
        lists = rig.load_lists(caller.reg, {**units, unit: c.ImessageUnit(OLD, None)})
        rig.require_lists_ready(lists, "own" if own else "open", own, need_all_scopes=True)
        chats, cards = m.stored_chats(rig, lists["cfg"])
        if rig.hidden_by_book(chats, lists, own) is None:
            raise c.Refused("refused: every chat is closed to this caller: a list that must hide a chat has an entry with no key")
        callers = [own] if own else [None, *lists["scopes"]]  # what each would see: None is the caller outside every scope
        views = {who: {x["id"]: x["tier"] for x in rig.visible_view(chats, lists, "own" if who else "open", who)[0] if x["kind"] != "self"}
                 for who in callers}
        naming = [] if own else [e for e in entries if e.hides]
        shut = m._hidden_by(rig, naming, chats, public_on_book=True)
        seen = {x["id"]: x for x in chats if x["id"] in views[own] and x["id"] not in shut}
        old, gone = m._old_list(lists, unit)
        rows = m._judge(rig, old, unit, list(seen.values()), strict=False)
        good = [(r.position, item) for r, item in zip(rows, old) if not r.why]
        listed_by = {n: frozenset(p for p, item in good if rig.entry_matches_chat(item, x)) for n, x in seen.items()}
        held = {e.key for e in entries if e.grants}
        inside = [x for x in chats if x["id"] not in seen and x["key"] not in held and any(
            view.get(x["id"]) == PUBLIC for who, view in views.items() if who) and any(rig.entry_matches_chat(item, x) for _, item in good)]
        beyond = frozenset(p for p, item in good if any(rig.entry_matches_chat(item, x) for x in inside))
        now = rig.visible_view(chats, rig.load_lists(caller.reg, units), "own" if own else "open", own)[0]
        going = {x["id"]: x["key"] for x in now if x["kind"] != "self" and x["key"] in held and x["id"] not in seen}
        hides: set[int] = set()
        opens: set[int] = set()
        if own:
            hides = set(seen) if any(r.closes for r in rows) else {n for n, x in seen.items() if m._names(rig, lists["scopes"][own], x)}
            opens = (m._hidden_by(rig, entries, chats, public_on_book=False) & set(seen)) - hides
        closed = not own and rig.hidden_by_book(chats, dict(lists, book={PUBLIC: [], **lists["book"]}), None) is None
    except rig.Refused as e:
        raise c.Refused("refused: %s" % e)
    except RecursionError:
        raise c.Refused("refused: an iMessage list does not read (nested too deep)")
    same = record.get("list") == m.list_digest(old)
    let_go, bound = (record[k] if same and isinstance(record.get(k), list) else [] for k in ("let_go", "bound"))
    quiet = {x["id"] for x in inside}
    if closed or naming or own and any(e.key is None for e in entries):  # each may open every chat here
        quiet |= set(seen) | shut
    behind = tuple(sorted(((x["id"], x["key"]) for x in chats if x["id"] in quiet), key=lambda pair: pair[0]))
    s = _Seen(rig, own, entries, old, rows, seen, listed_by, frozenset(hides), frozenset(opens), record.get("applied", {}), same,
              frozenset(r.position for r in rows if r.position in let_go), frozenset(k for k in bound if isinstance(k, str)), beyond, going, behind)
    notes = ["every host that shares this book reads its own old list again: ask --rollback --check on each of them first"] * (not own)
    ends = [Item("end", ("opens",), "a scope's list here that has not moved closes iMessage outside its scope while this one is on the book: that "
                 "ends, and it hides by name again, so %d chats would be seen here" % len(seen))] * closed
    stops = ["no Contacts store was found: which people the old list names is not known, so it cannot be compared here"] * (
        not cards and any(item["kind"] == "person" for _, item in good))
    # A person on the book hides every chat on that one's Contacts card.
    stops += ["no Contacts store was found: which other chats the people this scope lists on the book hide is not known"] * (
        not cards and bool(own) and any(str(e.key).startswith("person:") for e in entries))
    return s, [*ends, *_shared_items(s, _still_hidden(s, chats, views, units, lists["scopes"]))] if not own else [], notes, stops, gone


def plan(book: Mapping[str, Any], caller: c.Caller) -> Way | tuple[list[str], int]:
    """The way back for the caller's own list, or what to print where there is none to go."""
    if caller.kind not in ("open", "conf"):
        raise c.Refused("refused: this session spans scopes: a list goes back from inside its scope, the public one from outside all")
    hm, cfg, _st, pj = c.comms_state.resolve_roots(book=book)
    own = caller.scope if caller.confidential else None
    unit = own or PUBLIC
    units = c.imessage_units(caller.reg, config_dir=cfg, projects_dir=pj, home=hm, peek=True)
    raw = book["_raw"].get(unit)
    # By the record alone, not by what this host remembers.
    if unit not in units or raw is None or not c.comms_switch.on_book(raw, "imessage"):
        now = units.get(unit, c.ImessageUnit(REFUSE, "its scope is not in the registry"))
        if now.answer == OLD:
            return ["ok    imessage: this list is on its old list"], 0
        return ["FAIL  imessage: %s%s" % (now.why or "the book changed while it was read",
                                          ": restore the book file, or see %s --check" % HERE * (now.answer == LOST))], 1
    units = _by_record(book, units, caller.reg)
    _others_ready(units, own)
    s, shared, notes, stops, gone = _look(book, caller, units, raw)
    entries, contacts = _entry_items(s), _contact_items(s, raw)
    items = [*entries, *_chat_items(s, {n for x in (*entries, *contacts) for n in x.chats}), *contacts, *shared]
    shown = ["there is no old list on this host: nothing stays listed"] * gone
    told = {n for x in items for n in x.chats}
    off = sorted(n for n, x in s.chats.items() if x["key"] in s.held and not s.listed_by[n] and n not in told)
    shown += ["the book lists %s, and the old list does not" % m._ids(off)] * bool(off)
    shown += ["the book lists %s, which would not be shown here" % m._ids(sorted(s.going))] * bool(s.going)
    lists = s.groups[0]
    away = [m._word(m._as_written(raw["contacts"][e.position - 1], e.name)) or "(unnamed)" for e in s.entries if not own and e.grants and e.key in s.applied
            and (not s.same or e.key in s.bound) and e.key not in lists and not s.by_key(e.key) and e.key not in s.going.values()]
    shown += ["the book lists %s, with no chat here to compare, and the old list may not" % ", ".join(away)] * bool(away)
    ends = [r.position for r in s.rows if r.closes]
    shown += ["entries %s have no name and close iMessage outside this scope again" % ", ".join(map(str, ends))] * bool(own and ends)
    shown += ["an old entry for a person lists every chat of that name, one that is not in the store now too"] * any(
        not r.why and item["kind"] == "person" for r, item in zip(s.rows, s.old))
    write = {**raw, "switched": {**raw["switched"], "imessage": {"v": 1, "source": "legacy"}}}
    moved = m._token("back", unit, raw, s.old, s.same, notes, shown, stops, s.behind, [s.chats[n]["key"] for n in off], sorted(s.going.items()), [(x.says, [s.chats[n]["key"] for n in x.chats]) for x in items])
    return Way(unit, len(s.old), tuple(items), tuple(notes), tuple(shown), tuple(stops), write, moved)


def _accepted(way: Way, accept: Sequence[str]) -> tuple[int, ...]:
    """The items the owner's words accept, by place. One word may stand for several, each of which was shown with it; one
    that stands for none is refused."""
    words = [{c._name_key(w) for w in x.words} for x in way.items]
    out: set[int] = set()
    for text in accept:
        whole = c._name_key(text)
        for word in [whole] if any(whole in x for x in words) else [c._name_key(w) for w in text.split(",")]:
            hits = {i for i, x in enumerate(words) if word in x}
            if not hits:
                raise c.Refused("refused: nothing here waits for --accept %s" % (m._word(text) or "with no word"))
            out |= hits
    return tuple(sorted(out))


def _token(way: Way, taken: tuple[int, ...]) -> str:
    return m._token("back, accepted", way.moved, taken)


def _typed(word: str) -> str:
    """The flag as the owner types it: a word that starts with a dash would read as a flag of its own."""
    return "--accept" + ("=" if word.startswith("-") else " ") + shlex.quote(word)


def _head(way: Way) -> list[str]:
    return ["owed  imessage: %s list is on the book, and can go back to its old list, %d entries" % (
        "the public" if way.unit == PUBLIC else "this scope's", way.entries),
            *("note  " + x for x in way.notes), *("FAIL  " + x for x in way.stops)]


def preview(book: Mapping[str, Any], caller: c.Caller, accept: Sequence[str] = ()) -> tuple[list[str], int]:
    """(lines to print as they are, exit code): 0 where the list is on its old list, else 1."""
    if accept and not caller.terminal:
        raise c.Refused("refused: a way back is accepted at the owner's terminal")
    way = plan(book, caller)
    if not isinstance(way, Way):
        return way
    if not caller.terminal:
        count = {kind: sum(x.kind == kind for x in way.items) for kind in ("chat", "entry", "contact")}
        return [*_head(way), "      %d chats, %d old entries and %d contacts to accept%s" % (
            count["chat"], count["entry"], count["contact"], ", and that a scope's old list here closes iMessage no more" * any(x.kind == "end" for x in way.items)),
                "      each is shown at the owner's terminal"], 1
    taken = _accepted(way, accept)
    out = [*_head(way), *("note  " + x for x in way.shown)]
    out += ["  %s  %s" % (x.says, "accepted" if i in taken else _typed(x.words[0])) for i, x in enumerate(way.items)]
    waits = len(way.items) - len(taken)
    out.append("to accept before an apply: %d of these" % waits if waits else "nothing to accept" + " any more" * bool(way.items))
    return [*out, "plan  %s" % _token(way, taken)], 1


def apply(caller: c.Caller, accept: Sequence[str], token: str) -> tuple[list[str], int]:
    """Write the way back that `token` names, with the same words accepted, at the owner's terminal."""
    return m.at_terminal(caller, lambda: _apply_locked(caller, accept, token))


def _apply_locked(caller: c.Caller, accept: Sequence[str], token: str) -> tuple[list[str], int]:
    book = c.load_book(reg=caller.reg, include_state=False)
    if book["shared_error"] or book["scope_errors"]:
        raise c.Refused("refused: a comms book does not read")
    way = plan(book, caller)
    if not isinstance(way, Way):
        return way
    taken = _accepted(way, accept)
    if token != _token(way, taken):
        raise c.Refused("refused: that is not the way back as it stands now, with these words accepted: read --rollback --check again")
    if way.stops:
        raise c.Refused("refused: %s" % "; ".join(way.stops))
    if len(taken) < len(way.items):
        raise c.Refused("refused: this way back has changes to accept first: --rollback --check names them")
    scope = None if way.unit == PUBLIC else way.unit
    path, anchor = c.comms_state._book_target_path(book, scope)
    c.comms_state._save_raw_book(path, way.write, scope, anchor, book)
    try:  # this host's memory follows the record here, not at the rig's next call
        now = c.imessage_units(caller.reg)[way.unit]
        answer, why = now.answer, now.why
    except (c.Refused, OSError) as e:  # never "refused": the book is written
        answer, why = "", str(e).replace("refused: ", "", 1)
    if answer != OLD:
        return ["FAIL  imessage: the book was written, and does not read back so on this host: %s" % (why or "it changed again")], 1
    return ["ok    imessage: %s list is back on its old list, %d entries; the contacts stay in the book file, and this list is not read from it" % (
        "the public" if scope is None else "this scope's", way.entries), *["note  %s" % why] * bool(why)], 0

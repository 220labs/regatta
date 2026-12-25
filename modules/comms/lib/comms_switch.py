"""comms_switch — which list a rig reads: the switch record in a unit's book file, and this host's memory of it.

`commslib.rig_source` is the one caller of `source`: it finds the unit's book file and hands `source` a reader of it, or
`look`, its form for a preview. `comms_telegram` and `comms_imessage` hand `look` the record they would write too.
A unit is one list: the public one, or one confidential scope's. The memory keeps a lost book from bringing
an outdated old list back; it names a scope by a digest alone. A memory whose folder does not read may hold any
list, so it refuses them all, on a host that never switched one too. Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable, Mapping, NamedTuple

import comms_state
from comms_state import PUBLIC, Refused

RIGS = ("imessage", "telegram")
MEMORY_REL = Path("comms") / "on-book.json"
# A rig's calls wait for each other while one reads a book, which may stall (a link into a drive); never for another
# rig's. telegram-rig looks at its own by name. The memory they share has a lock held for its own write alone.
LOCK_REL = {"imessage": Path("comms") / ".on-book-imessage.lock", "telegram": Path("comms") / ".on-book.lock"}
MEMORY_LOCK_REL = Path("comms") / ".on-book-memory.lock"
OLD, BOOK, REFUSE = "old", "book", "refuse"
LOST = "lost"  # `look` alone answers it
_NONE, _UNREAD, _LEGACY, _BOOK, _OTHER = "none", "unread", "legacy", "book", "other"

# A unit's book file as `(object, None)`, `(None, the reason in full)` or, with no file, `(None, None)`.
Reader = Callable[[], "tuple[Mapping[str, Any] | None, str | None]"]


class Source(NamedTuple):
    """`answer` is `old`, `book` or `refuse`; `why` says what is wrong. It names no scope or chat,
    and no path but the memory's own."""

    answer: str
    why: str | None = None


def memory_key(unit: str) -> str:
    if unit == PUBLIC:
        return PUBLIC
    return hashlib.sha256(unit.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _valid_record(rec: object) -> bool:
    if not isinstance(rec, dict) or type(rec.get("v")) is not int or rec["v"] != 1:
        return False
    applied = rec.get("applied", {})
    return rec.get("source") in (_BOOK, _LEGACY) and isinstance(applied, dict) and all(
        type(n) is int and n > 0 for n in applied.values())


def _record(read: Reader, rig: str) -> tuple[str, str | None]:
    data, err = read()
    if err is not None:
        return _UNREAD, err
    if data is None or "switched" not in data:
        return _NONE, None
    switched = data["switched"]
    if isinstance(switched, dict) and rig not in switched:
        return _NONE, None
    rec = switched[rig] if isinstance(switched, dict) else None
    if not _valid_record(rec):
        return _OTHER, "the book's switch record is not one this comms reads"
    return str(rec["source"]), None


def on_book(data: Mapping[str, Any] | None, rig: str) -> bool:
    """Whether a unit's book file, as already read, records the rig's list on the book."""
    return _record(lambda: (data, None), rig)[0] == _BOOK


def _read_memory(cfg: Path) -> dict[str, Any]:
    """The memory, empty when there is none; Refused when it is there and does not read."""
    path = cfg / MEMORY_REL
    try:
        os.lstat(path)
    except FileNotFoundError:
        if comms_state.anchor_unreadable(path.parent):
            raise Refused("comms/on-book.json cannot be accessed (its folder does not read)")
        return {"v": 1}
    except OSError as e:
        raise Refused("comms/on-book.json cannot be accessed (%s)" % (e.strerror or type(e).__name__))
    ok, err = comms_state.is_plain_0600(path)
    if not ok and not (err or "").startswith("mode "):  # a loose mode still reads; the next write mends it
        raise Refused("comms/on-book.json %s" % (err or "went away"))
    try:
        mem = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        raise Refused("comms/on-book.json does not read")
    if not isinstance(mem, dict) or type(mem.get("v")) is not int or mem["v"] != 1 or not all(
            isinstance(mem.get(r, []), list) and all(isinstance(k, str) for k in mem.get(r, [])) for r in RIGS):
        raise Refused("comms/on-book.json does not read")
    return mem


def _unremembered(state: str, why: str | None, fault: str) -> Source:
    """The answer when the memory cannot be read or written: `legacy` opens the old list whatever the memory
    holds; for any other record, a memory that does not read may hold this unit."""
    return Source(OLD if state == _LEGACY else REFUSE, "; ".join(w for w in (why, fault) if w))


def _unwritten(state: str, why: str | None, e: Exception) -> Source:
    fault = str(e).replace("refused: ", "", 1) if isinstance(e, Refused) else (
        getattr(e, "strerror", None) or type(e).__name__)
    return _unremembered(state, why, "comms/on-book.json cannot be written (%s)" % fault)


def _answer(state: str, why: str | None, seen: bool) -> Source:
    if state == _OTHER:
        return Source(REFUSE, why)
    if state == _BOOK:
        return Source(BOOK)
    if state == _LEGACY:
        return Source(OLD)
    if seen:
        return Source(REFUSE, "this list is on the book, and %s" % (why or "the book holds no record of it"))
    return Source(OLD, why)


def _remember(cfg: Path, rig: str, key: str, seen: bool) -> None:
    with comms_state.file_lock(cfg / MEMORY_LOCK_REL):
        mem = _read_memory(cfg)  # again: the other rig may have written its own rows
        mem[rig] = sorted({*mem.get(rig, []), key} if seen else {*mem.get(rig, [])} - {key})
        comms_state.write_atomic_0600(cfg / MEMORY_REL, json.dumps(mem, indent=2) + "\n")


def _settle(cfg: Path, rig: str, key: str, read: Reader, first: str) -> Source:
    """Bring the memory in line with the record, judged again under the lock, and answer by that later reading.

    `first` is what the caller read before it waited: a `book` that is gone or torn by now was seen all the same."""
    with comms_state.file_lock(cfg / LOCK_REL[rig]):
        state, why = _record(read, rig)
        try:
            seen = key in _read_memory(cfg).get(rig, [])
        except Refused as e:
            return _unremembered(state, why, str(e))
        try:
            if state == _LEGACY and seen:
                _remember(cfg, rig, key, False)
                # A call that met the list on the book again may have trusted the row just cleared.
                state, why = _record(read, rig)
                if state != _LEGACY:
                    _remember(cfg, rig, key, True)
            elif not seen and state != _LEGACY and _BOOK in (state, first):
                _remember(cfg, rig, key, True)
                seen = True
        except (Refused, OSError) as e:
            return _unwritten(state, why, e)
        return _answer(state, why, seen)


def source(cfg: Path, rig: str, unit: str, read: Reader) -> Source:
    """The switch table. The memory is written before `book` is answered; a list never switched writes nothing."""
    key = memory_key(unit)
    state, why = _record(read, rig)
    try:
        seen = key in _read_memory(cfg).get(rig, [])
    except Refused as e:
        return _unremembered(state, why, str(e))
    if seen and state in (_NONE, _UNREAD):  # read before another call's switch, the memory after it: look again
        state, why = _record(read, rig)
    if (state == _BOOK and not seen) or (state == _LEGACY and seen):
        try:
            return _settle(cfg, rig, key, read, state)
        except (Refused, OSError) as e:  # the lock itself
            return _unwritten(state, why, e)
    return _answer(state, why, seen)


def _unwritable(cfg: Path, rig: str) -> str | None:
    """Why `source` could not write the memory here, as far as can be told without a write."""
    folder = (cfg / MEMORY_REL).parent
    if os.path.islink(folder):
        return "its folder is a link"
    if os.path.isdir(folder) and os.stat(folder).st_uid != os.geteuid():
        return "its folder is another user's"
    if not os.path.lexists(folder):
        above = next((p for p in folder.parents if os.path.lexists(p)), None)
        if above is None or not os.access(above, os.W_OK | os.X_OK):
            return "its folder cannot be made"
    if any(os.path.lexists(lock) and not (os.path.isfile(lock) and os.access(lock, os.R_OK | os.W_OK))
           for lock in (cfg / LOCK_REL[rig], cfg / MEMORY_LOCK_REL)):
        return "its lock is no file this user can open"
    return None


def look(cfg: Path, rig: str, unit: str, read: Reader) -> Source:
    """The switch table for a preview: nothing is written, so a list first met on the book is not remembered. A list
    this host has seen on the book, whose book file is gone or holds no record of it, is `lost`: `source` refuses there, as it
    does for a list on the book that it could not remember."""
    state, why = _record(read, rig)
    try:
        seen = memory_key(unit) in _read_memory(cfg).get(rig, [])
    except Refused as e:
        return _unremembered(state, why, str(e))
    if seen and state in (_NONE, _UNREAD):  # as `source`: another call's switch may fall between the two reads
        state, why = _record(read, rig)
    fault = _unwritable(cfg, rig) if state == _BOOK and not seen else None
    if fault is not None:
        return _unremembered(state, why, "comms/on-book.json cannot be written (%s)" % fault)
    answer = _answer(state, why, seen)
    return Source(LOST, answer.why) if seen and state == _NONE else answer

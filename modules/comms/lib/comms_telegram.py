"""comms_telegram — `comms migrate --rig telegram`: the one Telegram list, the public one, onto the shared book and back.

A plan is the shared book's file as it would be written, with what that changes for the owner. The preview writes nothing;
an apply takes the token of the plan it was shown, at the owner's terminal, and refuses once the book or anything the
preview said has moved. Only Telegram's account and switch record change. No iMessage list and no rig's own file is read,
and a confidential scope's book that does not read holds nothing here: it is only said.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any, NamedTuple

import comms_switch
import commslib as c
from comms_state import PUBLIC

RIG = "telegram"
LETTERS = "bcdfghjkmnpqrstv"  # sixteen, for a digest's half bytes: comms' scrub masks digits, and no word comes of these
VERB = "comms migrate --rig telegram"
STOPS = "chats, read and send --to"
HOME_LIST = "owed  telegram: on its old list, where it may stay"


class Plan(NamedTuple):
    lines: list[str]
    write: dict[str, Any] | None  # the book file to write; None: nothing to write, or nothing that may be
    token: str
    code: int


def _token(*parts: object) -> str:
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True).encode("ascii")).digest()[:8]
    return "".join(LETTERS[b >> 4] + LETTERS[b & 15] for b in digest)


def _plan(lines: list[str], write: dict[str, Any], raw: object) -> Plan:
    return Plan(lines, write, _token(RIG, raw, write, lines), 1)


def _failed(why: str) -> Plan:
    return Plan(["FAIL  telegram: %s" % why], None, "", 1)


def _refusing(now: comms_switch.Source) -> Plan:
    """The rig refuses here, and no plan mends it: what does."""
    why = str(now.why)
    return _failed("%s: %s" % (why, "mend that in this host's config dir" if "on-book.json" in why
                               else "update comms here, or restore the book file"))


def _in_drive(book: dict[str, Any]) -> bool:
    return bool(c.common.drive_backed(book["_paths"]["config"] / c.BOOK_REL))


def _accounts(book: dict[str, Any], caller: c.Caller, shared: dict[str, Any]) -> list[dict[str, Any]]:
    """The valid public Telegram accounts of the shared file `shared`, as telegram-rig counts them."""
    scoped = [(name, data) for name, data in book["_raw"].items() if name != PUBLIC]
    paths = book["_paths"]
    compiled = c.compile_book(book["raw_reg"], shared, scoped, home=paths["home"], projects=paths["projects"])
    ids = {a["id"] for a in c.visible_accounts(compiled, caller, RIG) if a["tier"] == PUBLIC}
    return [a for a in compiled["accounts"] if a["_file"] is None and a["id"] in ids]


def _names_rig(row: object) -> bool:
    return isinstance(row, dict) and str(row.get("rig")).strip().casefold() == RIG


def _onto_book(book: dict[str, Any], caller: c.Caller, raw: dict[str, Any] | None, now: comms_switch.Source) -> Plan:
    if now.answer == comms_switch.REFUSE:
        return _refusing(now)
    new = copy.deepcopy(raw) if raw is not None else {"v": 1, "accounts": [], "contacts": []}
    held = _accounts(book, caller, new)
    if not held:
        rows = new.setdefault("accounts", [])
        if any(_names_rig(row) for row in rows):
            return _failed("the book's account for it is closed or not public: mend it there first (comms check)")
        if any(isinstance(row, dict) and c._name_key(row.get("id")) == RIG for row in rows):  # a closed one too: it may be mended
            return _failed("another account on the book has the id `telegram`: add a public Telegram account to it under another id")
        rows.append({"id": RIG, "rig": RIG, "scopes": [PUBLIC], "read": "listed"})
        added = _accounts(book, caller, new)
        if [a["id"] for a in added] != [RIG]:
            return _failed("the account `telegram` it needs would be closed by the book: add a public Telegram account to it under another id")
    elif len(held) > 1:
        return _failed("the book holds %d valid public accounts for it, and it takes exactly one" % len(held))
    account = (held or added)[0]
    on_book = now.answer == comms_switch.BOOK
    if on_book and held:
        return Plan(["ok    telegram: on the book"], None, "", 0)
    if not on_book:
        new.setdefault("switched", {})[RIG] = {"v": 1, "source": "book"}
    then = comms_switch.look(book["_paths"]["config"], RIG, PUBLIC, lambda: (new, None))
    if then.answer != comms_switch.BOOK:  # a memory that does not read or cannot be written: the rig would refuse here
        return _refusing(then)
    lines = [HOME_LIST]
    if on_book:
        lines = ["owed  telegram: on the book, which holds no account for it: every verb that sends or reads refuses"]
    elif now.answer == comms_switch.LOST:
        lines = ["owed  telegram: it was on the book, which holds no record of it now: every verb that sends or reads refuses",
                 "note  restoring the book file is the other way out"]
    lines += [
        "      stops: %s, on every host that shares this book, which holds no Telegram chats yet" % STOPS,
        "      goes on: send --self and ideas, and only for a session outside every confidential scope",
        "      cap: %d unattended send --self a day (UTC) on each host, a try with no answer counted; one you ask for goes past it"
        % account["cap"],
        "      account: %s" % ("`%s` stands" % account["id"] if held else "adds `telegram`, public"),
        "      first, on the host that runs the ideas job: telegram-rig's install.sh --check says if the job would not find comms",
    ]
    if raw is None:
        lines.append("note  no shared book on this host: apply makes one here, with this account alone; if other hosts have one, link it first")
    if book["scope_errors"]:
        lines.append("note  %d confidential scope book(s) do not read: until they do, send --self refuses too" % len(book["scope_errors"]))
    if _in_drive(book):
        lines.append("note  the shared book is a link into a cloud drive: a scheduled ideas job that may not open it stops filing "
                     "once this host remembers the switch, while check in a session is well; read the job's log after its next run")
    return _plan([*lines, "      back: %s --rollback --check" % VERB], new, raw)


def _back(book: dict[str, Any], raw: dict[str, Any] | None, now: comms_switch.Source) -> Plan:
    # By the record alone: `legacy` opens the old list whatever the memory holds, one that does not read too.
    if raw is None or not comms_switch.on_book(raw, RIG):
        if now.answer == comms_switch.OLD:
            return Plan(["ok    telegram: on its old list"], None, "", 0)
        return _refusing(now) if now.answer == comms_switch.REFUSE else _failed(
            "%s: restore the book file, or see %s --check" % (now.why, VERB))
    new = copy.deepcopy(raw)
    new["switched"][RIG] = {"v": 1, "source": "legacy"}
    lines = [
        "owed  telegram: on the book, and can go back to its old list",
        "      opens: %s, on every host that shares this book" % STOPS,
        "      ends: the daily cap; send --self and ideas run for every session, one inside a confidential scope too",
        "      stays: the account on the book, and today's sends in comms' ledger, which count again after a switch the same day",
    ]
    if _in_drive(book):
        lines.append("note  the shared book is a link into a cloud drive: a host whose job may not open it goes on refusing until "
                     "telegram-rig check runs there in a session")
    return _plan(lines, new, raw)


def _stands(caller: c.Caller) -> tuple[dict[str, Any], dict[str, Any] | None, comms_switch.Source]:
    """The books, the shared one's file as parsed, and where Telegram's list is by it. Refused where it cannot be judged."""
    if caller.kind == "torn":
        raise c.Refused("refused: the registry does not read")
    if caller.kind != "open":
        raise c.Refused("refused: Telegram has one list, the public one: run this outside every confidential scope")
    for _ in range(2):  # a switch between the book's read and the memory's looks lost: read both again
        book = c.load_book(reg=caller.reg, include_state=False)
        folder = (book["_paths"]["config"] / c.BOOK_REL).parent
        if book["shared_error"]:
            raise c.Refused("refused: comms/book.json does not read: restore the book file")
        if c.comms_state.anchor_unreadable(folder):
            raise c.Refused("refused: the config dir's comms folder does not read")
        raw = book["_raw"][PUBLIC]
        now = comms_switch.look(book["_paths"]["config"], RIG, PUBLIC, lambda: (raw, None))
        if now.answer != comms_switch.LOST:
            break
    return book, raw, now


def plan(caller: c.Caller, *, rollback: bool = False) -> tuple[Plan, dict[str, Any]]:
    """The plan as the shared book stands, and the book it was made from."""
    book, raw, now = _stands(caller)
    return (_back(book, raw, now) if rollback else _onto_book(book, caller, raw, now)), book


def _set_up(cfg: Path) -> bool:
    """Whether this host holds a file of telegram-rig's; one that cannot be asked for is no "none"."""
    for name in ("config.json", "bot.json", "api.json"):
        try:
            os.lstat(cfg / "telegram-rig" / name)
            return True
        except FileNotFoundError:
            continue
        except OSError:
            raise c.Refused("telegram-rig's own files cannot be accessed")
    return False


def line(caller: c.Caller, cfg: Path) -> str:
    """Where the list is, for a plain migrate, which never moves it."""
    if caller.kind != "open":
        return "skip  telegram: judged from outside confidential scopes"
    try:
        book, raw, now = _stands(caller)
        if not _set_up(cfg):  # not held up by a list it does not use, wherever that is
            return "ok    telegram: nothing to move"
        p = _onto_book(book, caller, raw, now)
        if p.write is None and p.code and now.answer == comms_switch.OLD:  # the list is well; the fault waits for a switch
            return "%s; a switch would first need: %s" % (HOME_LIST, p.lines[0].replace("FAIL  telegram: ", "", 1))
    except c.Refused as e:
        return "FAIL  telegram: %s" % str(e).replace("refused: ", "", 1)
    return p.lines[0] if p.write is None else "%s: %s --check" % (p.lines[0], VERB)


def preview(caller: c.Caller, *, rollback: bool = False) -> tuple[list[str], int]:
    """(lines, exit code): 1 with something to apply or to mend, 0 with nothing."""
    p, _book = plan(caller, rollback=rollback)
    if p.write is None:
        return p.lines, p.code
    return [*p.lines, "plan  %s" % p.token if caller.terminal else "      the plan token is shown at the owner's terminal"], p.code


def apply(caller: c.Caller, token: str, *, rollback: bool = False) -> tuple[list[str], int]:
    """Write the plan `token` names, at the owner's terminal, and read it back."""
    _hm, _cfg, st, _pj = c.comms_state.resolve_roots()
    # Not through `decide`, which waits on every scope's book.
    said = c._hand_decision({}, caller, "migrate-apply", None, set(), {})
    if said != "runs at the terminal":
        raise c.Refused(str(said))
    with c.comms_state.file_lock(st / "comms" / ".book.lock"):
        p, book = plan(caller, rollback=rollback)
        if p.write is None:
            return p.lines, p.code
        if token != p.token:
            raise c.Refused("refused: that is not the plan as it stands now: read --check again")
        path, _anchor = c.comms_state._book_target_path(book, None)
        c.comms_state._save_raw_book(path, p.write, None, None, book)
        # This host's memory follows the record here, not at the next call of the rig.
        try:
            now = c.rig_source(RIG, PUBLIC)
            after, _book = plan(caller, rollback=rollback)
            stands, why = after.write is None and not after.code, now.why
        except (c.Refused, OSError) as e:  # never "refused": the book is written
            stands, why = False, str(e).replace("refused: ", "", 1)
    if not stands or now.answer != (comms_switch.OLD if rollback else comms_switch.BOOK):
        return ["FAIL  telegram: the book was written, and does not read back so on this host: %s" % (why or "it changed again")], 1
    return ["ok    telegram: %s; every host that shares the book follows at its next call that can read it" % (
        "back on its old list" if rollback else "on the book, where %s refuse" % STOPS)], 0

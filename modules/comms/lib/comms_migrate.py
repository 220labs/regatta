"""Read-only migration plans; the owner's terminal applies them under the book lock."""
from __future__ import annotations

import copy
import os
import sqlite3
from pathlib import Path

import commslib as c
import comms_telegram


def peer(rig):
    mod = c.common.module_path(rig + "-rig")
    path = Path(mod) / "bin" / (rig + "-rig") if mod else None
    if path is None or not path.is_file():
        raise c.Refused("the %s-rig module is missing" % rig)
    return c.common.load_source("comms_migrate_" + rig, str(path))


def present(path):
    try:
        os.lstat(path)
        return True
    except FileNotFoundError:
        return False
    except OSError:
        raise c.Refused("source path cannot be accessed")


def read_json(path):
    data, exists, error = c._read_book_json(path, allow_symlink=True)
    if not exists:
        return None
    if error:
        raise c.Refused("source config does not read")
    if not isinstance(data, dict):
        raise c.Refused("source config is not an object")
    return data


def ensure_account(raw, rig, book):
    rows = [a for a in raw["accounts"] if isinstance(a, dict) and a.get("rig") == rig]
    if rows:
        if len(rows) != 1 or not any(a.get("_file") is None and a["rig"] == rig for a in book["accounts"]):
            raise c.Refused("the rig's book account is closed or ambiguous")
        return 0
    if any(isinstance(a, dict) and a.get("id") == rig for a in raw["accounts"]):
        raise c.Refused("the account id is already used")
    raw["accounts"].append({"id": rig, "rig": rig, "scopes": ["public"], "read": "listed"})
    return 1


def imessage_line(book, caller):
    """Where the caller's own iMessage list is. A plain migrate never moves it: `--rig imessage` does, one list at a time."""
    hm, cfg, _st, pj = c.comms_state.resolve_roots(book=book)
    scope = caller.scope if caller.confidential else None
    source = c.imessage_units(caller.reg, config_dir=cfg, projects_dir=pj, home=hm, peek=True).get(scope or c.PUBLIC)
    if source is None:
        return "FAIL  imessage: its scope is not in the registry"
    # The preview refuses a session that spans scopes, so it is not named to one.
    how = ("comms migrate --rig imessage --check" if caller.kind in ("open", "conf")
           else "preview it from outside every confidential scope")
    if source.answer == "book":
        return "ok    imessage: this list is on the book"
    if source.answer != "old":
        way = "; its old list: " + how if source.answer == "lost" else ""
        return "FAIL  imessage: %s%s" % (source.why, way)
    path = cfg / "imessage-rig/config.json"
    if scope:
        path = c.comms_state._book_target_path(book, scope)[1] / ".regatta/imessage-rig.json"
    try:
        old = read_json(path)
    except c.Refused as e:
        return "FAIL  imessage: %s" % e
    if old is not None and (not isinstance(old.get("chats", None if scope else []), list) or (scope and old.get("scope") != scope)):
        return "FAIL  imessage: source header or chats list is invalid"
    return "ok    imessage: nothing to move" if old is None else "owed  imessage: not on the book: " + how


def plan(book, caller):
    _hm, cfg, _st, _pj = c.comms_state.resolve_roots(book=book)
    scope = caller.scope if caller.confidential else None
    path, anchor = c.comms_state._book_target_path(book, scope)
    # Unlike the editing helper, this read must neither add an exclude nor create a directory.
    raw = read_json(path) or {"v": 1, "accounts": [], "contacts": []}
    raw.setdefault("accounts", [])
    raw.setdefault("contacts", [])
    original = copy.deepcopy(raw)
    lines, failed = [], False
    for rig in ("whatsapp",):
        before = copy.deepcopy(raw)
        if scope:
            # the shared book's accounts are judged outside every confidential scope, never "ok" here
            lines.append("skip  %s: judged from outside confidential scopes" % rig)
            continue
        try:
            active = read_json(cfg / (rig + "-rig") / "config.json") is not None
            detail = "nothing to move"
            if rig == "whatsapp":
                if not c.common.module_path("whatsapp-rig") and not active:
                    lines.append("ok    whatsapp: no rig or config on this host")
                    continue
                wa = peer(rig)
                store_path = wa.container() / "ChatStorage.sqlite"
                active = active or present(store_path)
                chats, listing = None, []
                acct = next((a for a in book["accounts"] if a["rig"] == rig and c.sees(caller, a)), None)
                if present(store_path):
                    try:
                        store = wa.Store(wa.container())
                        try:
                            # the rig's own listing: twins, placeholders and other scopes' handles
                            listing = wa.book_listing(store, (c, caller, book, acct or {"read": "listed"}))
                            chats = [chat for chat, _state, _r in listing]
                        finally:
                            store.c.close()
                    except (wa.Refused, sqlite3.Error):
                        raise c.Refused("the WhatsApp store does not read")
                read_all = bool(acct and acct["read"] == "all")
                after = sum(1 for _chat, state, _r in listing
                            if state in ("self", "listed") or (state == "unlisted" and read_all))
                # a book that names the rig without a visible account already refuses every verb
                marked = "whatsapp" in book["configured_rigs"]
                today = after if acct else (0 if marked else len(chats or []))
                detail = ("no store on this host" if chats is None else
                          "read reaches %d chats today; %d after" % (today, after))
                if not marked:
                    lines.append("      whatsapp: list people with comms contact add NAME --channel whatsapp; "
                                 'or keep read reach with "read": "all" (sends still listed)')
            if active:
                added = ensure_account(raw, rig, book)
                if added and detail == "nothing to move":
                    detail = "add the public %s account; rig config kept" % rig
            changed = raw != before
            lines.append("%s  %s: %s" % ("owed" if changed else "ok  ", rig, detail))
        except c.Refused as e:
            raw = before
            lines.append("FAIL  %s: %s" % (rig, e))
            failed = True
    if not scope:
        scoped, _errors, _custody, _present, _anchors = c._load_scope_books(book.get("raw_reg"), _pj, cfg)
        live = {r["id"] for r in c.compile_book(book.get("raw_reg"), raw, scoped)["accounts"] if r.get("_file") is None}
        if any(entry not in original["accounts"] and entry.get("id") not in live for entry in raw["accounts"]):
            lines.append("FAIL  a migrated account would be closed by the book")
            failed = True
    return path, anchor, scope, raw, raw != original, failed, lines


def migrate(book, caller, *, apply=False):
    """(lines, exit code) for the other rigs. Telegram's and iMessage's own lists are only reported on: `--rig` is for them."""
    cfg = c.comms_state.resolve_roots(book=book)[1]
    if apply:
        decision = c.decide(book, caller, "migrate-apply")
        if decision != "runs at the terminal":
            raise c.Refused(str(decision))
        _hm, _cfg, st, _pj = c.comms_state.resolve_roots(book=book)
        with c.comms_state.file_lock(st / "comms/.book.lock"):
            # Re-read under the same lock as the contact writers; never overwrite a newer edit.
            fresh = c.load_book(reg=caller.reg)
            if fresh["torn_registry"] or fresh["shared_error"] or fresh["scope_errors"]:
                raise c.Refused("a book file does not read")
            path, anchor, scope, raw, changed, failed, lines = plan(fresh, caller)
            if changed and not failed:
                c.comms_state._save_raw_book(path, raw, scope, anchor, fresh)
                lines = [line.replace("owed  ", "ok    ", 1) for line in lines]
            own = [comms_telegram.line(caller, cfg), imessage_line(fresh, caller)]
            return lines + own, 1 if failed or any(line.startswith("FAIL") for line in own) else 0
    _path, _anchor, _scope, _raw, changed, failed, lines = plan(book, caller)
    own = [comms_telegram.line(caller, cfg), imessage_line(book, caller)]
    return lines + own, 1 if changed or failed or any(line.startswith(("owed", "FAIL")) for line in own) else 0

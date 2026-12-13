"""Read-only migration plans; the owner's terminal applies them under the book lock."""
from __future__ import annotations

import copy
import os
import sqlite3
from pathlib import Path

import commslib as c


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


def merge_entries(raw, entries, scope, im):
    """Idempotent merges by name; a name with other scopes, kind or handle is the owner's decision."""
    count = 0
    seen = set()
    for n, entry in enumerate(entries, 1):
        if im.entry_problem(entry, scope):
            raise c.Refused("chats entry %d is invalid" % n)
        key = c.comms_state.name_key(entry["name"])
        if key in seen:
            raise c.Refused("chats entry %d repeats a name" % n)
        seen.add(key)
        handle = "group:" + entry["id"] if entry["kind"] == "group" else entry["name"]
        matches = [r for r in raw["contacts"] if isinstance(r, dict)
                   and c.comms_state.name_key(r.get("name")) == key]
        if len(matches) > 1:
            raise c.Refused("chats entry %d has an ambiguous book name" % n)
        if matches:
            row = matches[0]
            if row.get("scopes") != [scope] or row.get("kind", "person") != entry["kind"]:
                raise c.Refused("chats entry %d already exists with other scopes or kind" % n)
            handles = row.get("handles")
            if not isinstance(handles, dict) or ("imessage" in handles and not (
                    isinstance(handles["imessage"], str) and c._same_handle("imessage", handles["imessage"], handle))):
                raise c.Refused("chats entry %d has a conflicting handle" % n)
            if "imessage" not in handles:
                handles["imessage"] = handle
                count += 1
        else:
            raw["contacts"].append({"name": entry["name"], "kind": entry["kind"], "scopes": [scope],
                                    "send": "confirm", "handles": {"imessage": handle}})
            count += 1
    return count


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


def plan(book, caller):
    _hm, cfg, _st, _pj = c.comms_state.resolve_roots(book=book)
    scope = caller.scope if caller.confidential else None
    path, anchor = c.comms_state._book_target_path(book, scope)
    # Unlike the editing helper, this read must neither add an exclude nor create a directory.
    raw = read_json(path) or {"v": 1, "accounts": [], "contacts": []}
    if scope:
        raw.setdefault("scope", scope)
    raw.setdefault("accounts", [])
    raw.setdefault("contacts", [])
    original = copy.deepcopy(raw)
    lines, failed = [], False
    for rig in ("whatsapp", "imessage", "telegram"):
        before = copy.deepcopy(raw)
        if scope and rig != "imessage":
            # the shared book's accounts are judged outside every confidential scope, never "ok" here
            lines.append("skip  %s: judged from outside confidential scopes" % rig)
            continue
        try:
            source = cfg / (rig + "-rig") / "config.json"
            if scope and rig == "imessage":
                source = anchor / ".regatta/imessage-rig.json"
            data = read_json(source) if not scope or rig == "imessage" else None
            active = data is not None
            detail = "nothing to move"
            if rig == "whatsapp" and not scope:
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
            elif rig == "imessage" and data is not None:
                entries = data.get("chats", [])
                if not isinstance(entries, list) or (scope and data.get("scope") != scope):
                    raise c.Refused("source header or chats list is invalid")
                merge_entries(raw, entries, scope or "public", peer(rig))
                detail = "0 chats stop reading; old chats lists kept"
            elif rig == "telegram" and not scope:
                active = active or present(cfg / "telegram-rig/bot.json")
            if not scope and active:
                added = ensure_account(raw, rig, book)
                if added and detail == "nothing to move":
                    detail = "add the public %s account; rig config kept" % rig
            changed = raw != before
            lines.append("%s  %s: %s" % ("owed" if changed else "ok  ", rig, detail))
        except c.Refused as e:
            raw = before
            lines.append("FAIL  %s: %s" % (rig, e))
            failed = True
    # A valid legacy entry must survive the new book's stricter shapes and confidential overrides,
    # and must close nothing already live: a scope's handle closes a shared contact that lists it.
    scoped, _errors, _custody, _present, _anchors = c._load_scope_books(book.get("raw_reg"), _pj, cfg)
    shared_raw = read_json(cfg / c.BOOK_REL) if scope else None

    def compile_with(mine):
        files = [(s_, d) for s_, d in scoped if s_ != scope] + [(scope, mine)] if scope else scoped
        return c.compile_book(book.get("raw_reg"), shared_raw if scope else mine, files)

    compiled = compile_with(raw)
    live_before = {(r["_file"], r["_index"]) for r in compile_with(original)["contacts"]}
    live_after = {(r["_file"], r["_index"]) for r in compiled["contacts"]}
    if live_before - live_after:
        lines.append("FAIL  imessage: a migrated entry would close a contact the book holds")
        failed = True
    for i, entry in enumerate(raw["contacts"]):
        if (i >= len(original["contacts"]) or entry != original["contacts"][i]) and (scope, i) not in live_after:
            lines.append("FAIL  imessage: a migrated entry would be closed by the book")
            failed = True
    for entry in raw["accounts"]:
        if entry not in original["accounts"] and not any(
                r["id"] == entry.get("id") and r.get("_file") == scope for r in compiled["accounts"]):
            lines.append("FAIL  a migrated account would be closed by the book")
            failed = True
    return path, anchor, scope, raw, raw != original, failed, lines


def migrate(book, caller, *, apply=False):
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
            return lines, 1 if failed else 0
    _path, _anchor, _scope, _raw, changed, failed, lines = plan(book, caller)
    return lines, 1 if changed or failed else 0

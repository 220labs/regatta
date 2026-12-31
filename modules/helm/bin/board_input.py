"""Board envelope input: checked signed append, bounded log snapshots and one classifier for signed and room input
(idea-start S21). board_drain.py connects it to helm_render's drain; board_room calls classify/take_classified for the room."""
import base64
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import posixpath
import re
import stat

import backlog_road
import board_inbox as inbox
import durable

BACKLOG_DOC = "docs/backlog/backlog.md"
EVENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
ACTION_KEY_RE = re.compile(r"^([A-Za-z0-9._-]+)@(claude/[A-Za-z0-9._/-]+):([^#\n\0]+)#(D\d+)$")
FEEDBACK_KEY_RE = re.compile(r"^([A-Za-z0-9._-]+)@(claude/[A-Za-z0-9._/-]+):([^#\n\0]+)$")
ITEM_ID_RE = re.compile(r"^D\d+$")
LATER_KINDS = frozenset(("snooze", "done", "bringback", "unsnooze"))
CARD_KINDS = LATER_KINDS | frozenset(("hail", "open"))
NEVER_BACKLOG = CARD_KINDS | frozenset(("idea",))   # unrelated whatever its key or doc names; any other kind only while neither names the backlog
BACKLOG_RE = re.compile(r"(?<![\w.-])" + re.escape(BACKLOG_DOC) + r"(?![\w-]|\.\w)")
STRIP_CLAIMS = ("road", "signed", "token", "drained_at", "kept_at", "kept_from", "received_at", "viewer")
RAW_CAP = 8192
NAME_CAP, NAMES_CAP = 300, 100
_LINE_BREAKS = {"\u2028": "\\u2028", "\u2029": "\\u2029", "\x85": "\\u0085"}   # str.splitlines() breaks at them, json leaves them raw
_ISO_FRAC_RE = re.compile(r"\.(\d+)")
_KEEL = []


def log_initialized(log):
    """Marker beside the persistent action log: its presence makes a missing log a loss, never a first run."""
    return Path(log).with_suffix(".initialized")


def same_path(a, b):
    """Whether A and B alias the same file (equal path, symlink or hard link), without failing on missing files."""
    pa, pb = Path(a), Path(b)
    try:
        if os.path.samefile(pa, pb):
            return True
    except OSError:
        pass
    try:
        if os.path.normpath(os.path.abspath(str(pa))) == os.path.normpath(os.path.abspath(str(pb))):
            return True
        return pa.name == pb.name and os.path.samefile(pa.parent, pb.parent)
    except (OSError, ValueError):
        return False


def _append_file(path, data, sync=False, marker=None):
    """Append all bytes of DATA to PATH under an exclusive lock; roll back short/failed writes, refuse to glue onto an
    unterminated trailing line or follow a symlink, and sync when asked. Whenever MARKER stands (or the sibling inbox
    already tracks the log), also refuse to recreate or append onto an empty log. A first MARKER is confirmed under the
    same lock and rollback, its folder synced before it stands, so an OSError always means the line was taken back."""
    p, had_marker = Path(path), False
    if marker is not None:
        try:
            had_marker = durable.stands(marker)
        except durable.Unread as e:
            raise OSError("action log folder unread") from e
        if not had_marker:
            try:
                if inbox.load(p)["positions"].get("log", 0) > 0:
                    had_marker = True
            except inbox.Unread as e:
                raise OSError("board inbox unreadable") from e
    if not had_marker:
        p.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_RDWR | os.O_APPEND | (os.O_NOFOLLOW if hasattr(os, "O_NOFOLLOW") else 0)
    if not had_marker:
        flags |= os.O_CREAT
    fd = os.open(str(p), flags, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OSError("action log is not a regular file")
        if had_marker and st.st_size <= 0:
            raise OSError("initialized action log truncated")
        if st.st_size > 0 and os.pread(fd, 1, st.st_size - 1) != b"\n":
            raise OSError("action log ends with an incomplete line")
        pos, view, written, marked = st.st_size, memoryview(data), 0, False
        try:
            while written < len(view):
                n = os.write(fd, view[written:])
                if n <= 0:
                    raise OSError("short write to action log")
                written += n
            if sync:
                os.fsync(fd)
            if sync and marker is not None and not had_marker and not os.path.lexists(marker):
                durable.sync(p.parent)
                marked = True
                durable.confirm(p, marker)
        except OSError:
            if marked:
                try:
                    marker.unlink()
                except OSError:
                    pass
            if written:
                try:
                    os.ftruncate(fd, pos)
                    if sync:
                        os.fsync(fd)
                except OSError:
                    pass
            raise
    finally:
        os.close(fd)


def read_lines(path):
    """PATH's lines, read under the lock an append holds until its line is synced or taken back; OSError when unread."""
    with open(path, "rb") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_SH)
        return f.read().decode("utf-8", "replace").split("\n")


def append_action(env, state_log, cache_log=None, strict=False):
    """Append ENV to persistent STATE_LOG (fsynced, marker-confirmed) and distinct disposable CACHE_LOG. Returns whether
    either took the whole line."""
    text = json.dumps(env, ensure_ascii=False, sort_keys=True)
    for ch, esc in _LINE_BREAKS.items():
        text = text.replace(ch, esc)
    line = (text + "\n").encode("utf-8", "replace")
    kept = False
    try:
        _append_file(state_log, line, sync=True, marker=log_initialized(state_log))
        kept = True
    except OSError:
        if strict:
            raise
    if cache_log is not None and not same_path(state_log, cache_log):
        try:
            _append_file(cache_log, line, sync=False)
            kept = True
        except OSError:
            pass
    return kept


def _clean(v):
    return v.encode("utf-8", "replace").decode("utf-8")


def _depth_ok(val, limit=inbox.DEPTH):
    level = [val]
    for _ in range(limit):
        level = [c for x in level for c in (x.values() if isinstance(x, dict) else x) if isinstance(c, (dict, list, tuple))]
        if not level:
            return True
    return False


def _json_safe(val):
    if not _depth_ok(val):
        return False
    try:
        json.dumps(val, sort_keys=True, allow_nan=False)
        return True
    except (TypeError, ValueError, RecursionError):
        return False


def _norm_at(v):
    if isinstance(v, bool) or v is None:
        return 0.0
    if isinstance(v, (int, float)):
        try:
            f = float(v)
        except OverflowError:
            return 0.0
        return (f / 1000.0 if f > 1e11 else f) if math.isfinite(f) and f > 0 else 0.0
    if isinstance(v, str) and v.strip():
        s = v.strip()
        try:
            f = float(s)
            if math.isfinite(f) and f > 0:
                return f / 1000.0 if f > 1e11 else f
        except (ValueError, OverflowError):
            pass
        try:
            iso = re.sub(r"[Zz]$", "+00:00", s)
            iso = _ISO_FRAC_RE.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), iso, count=1)
            f = dt.datetime.fromisoformat(iso).timestamp()
            return f if math.isfinite(f) and f > 0 else 0.0
        except (ValueError, OverflowError):
            pass
    return 0.0


def is_course(rel, branch):
    """Whether REL on BRANCH is the backlog's Course doc. A file at that path on any other branch is a doc like the rest."""
    return posixpath.normpath(rel) == BACKLOG_DOC and bool(backlog_road.BRANCH.fullmatch(branch))


def _mentions_backlog(val):
    """Whether VAL names the backlog's doc or may mean to: only a whole key of another branch's file is known not to."""
    if val is None or val == "":
        return False
    whole = _parse_doc_key(val.split("#", 1)[0]) if isinstance(val, str) else None
    if whole and posixpath.normpath(whole[2]) == BACKLOG_DOC:
        return is_course(whole[2], whole[1])
    s = val if isinstance(val, str) else str(val)
    if BACKLOG_RE.search(s.lower()):
        return True
    part = (s.split(":", 1)[1] if ":" in s else s).split("#", 1)[0].strip()
    if part:
        norm = posixpath.normpath(part.replace("\\", "/")).lstrip("/").lower()
        return norm == BACKLOG_DOC or norm.endswith("/" + BACKLOG_DOC)
    return False


def _parse_doc_key(raw):
    if not isinstance(raw, str):
        return None
    m = FEEDBACK_KEY_RE.fullmatch(raw.strip())
    if not m or ".." in m.group(3).split("/") or m.group(3).startswith("/"):
        return None
    r, b, rel = m.groups()
    return r, b, rel, "%s@%s:%s" % (r, b, rel)


def _strip(env, road):
    return env if road == "signed" else {k: v for k, v in env.items() if k not in STRIP_CLAIMS}


def _safe_raw(val, raw_text=None):
    if raw_text is not None:
        return _clean(raw_text)
    try:
        return _clean(json.dumps(val, ensure_ascii=False, sort_keys=True))
    except (TypeError, ValueError, RecursionError):
        return _clean(repr(val))


def _raw_fields(raw, source):
    """RAW as an unresolved record keeps it. One past RAW_CAP is marked `cut`, with its whole length and, bounded, the
    names it carries (key, doc, item and a Save's items), since the cut may hide which question it names.
    One from the room is never cut: no log line holds it whole once the room drops the event."""
    if len(raw) <= RAW_CAP or source.startswith("room:"):
        return {"raw": raw}
    out = {"raw": raw[:RAW_CAP], "cut": True, "raw_len": len(raw)}
    try:
        val = json.loads(raw)
    except (ValueError, RecursionError):
        return out
    if not isinstance(val, dict):
        return out

    def name(v):
        try:
            return _clean(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, sort_keys=True))[:NAME_CAP]
        except (TypeError, ValueError, RecursionError):
            return "?"
    names = {k: name(val[k]) for k in ("key", "doc", "item") if val.get(k) not in (None, "")}
    items = val.get("items")
    if isinstance(items, (dict, list)) and items:
        names["items"] = [name(i) for i in (sorted(items) if isinstance(items, dict) else items)[:NAMES_CAP]]
        names["items_total"] = len(items)
    if names:
        out["names"] = names
    return out


def _keel():
    if not _KEEL:
        import helmlib
        p = helmlib.peer("keel")
        try:
            k = helmlib._common().load_source("keel_board_input", str(p)) if p else None
        except (OSError, ImportError, AttributeError, ValueError, RuntimeError):
            k = None
        if k is None:
            return None   # never kept: the next call asks again
        _KEEL.append(k)
    return _KEEL[0]


def default_owner_seen(viewer):
    """Owner match for unsigned/room envelopes: owner, display name, and configured keel/owner-viewers.
    None where keel or a list that stands does not read: whether VIEWER is the owner is then unknown, never a no."""
    v = _clean(viewer).strip() if isinstance(viewer, str) else ""
    if not v:
        return False
    import asklib
    import helmlib
    own = asklib.owner()
    if v.casefold() in {own.casefold(), helmlib.display(own).casefold()}:
        return True
    k = _keel()
    if not k:
        return None
    try:
        lines = k._config_lines(k.OWNER_VIEWERS_KEY)
        if lines is None:   # absent and unreadable alike
            cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config" / "regatta").expanduser()
            return None if durable.stands(cfg / k.OWNER_VIEWERS_KEY) else False
        return k.viewer_name(v).casefold() in {k.viewer_name(n).casefold() for n in lines if n.strip()}
    except (OSError, AttributeError, ValueError, durable.Unread):
        return None


def _owner_display():
    try:
        import asklib
        import helmlib
        return _clean(helmlib.display(asklib.owner()))
    except (ImportError, OSError, AttributeError, ValueError):
        return ""


def _pos_id(source, at, slot):
    return "pos:%s:%d:%d" % (source, at, slot)


def _unresolved(source, at, slot, reason, road, raw_eid, raw_str, pos_extra=None):
    eid_s = _clean(raw_eid).strip()[:128] if isinstance(raw_eid, str) else ""
    data = {"type": "unresolved", "reason": reason, "road": road, "source": source,
            "pos": dict(pos_extra or {}, at=at, slot=slot), "event_id": eid_s, **_raw_fields(_clean(raw_str), source)}
    return {"category": "unresolved", "id": _pos_id(source, at, slot), "event_id": eid_s, "at": at, "slot": slot,
            "reason": reason, "data": data, "road": road, "signed": road == "signed", "viewer": ""}


def _backlog(eid, kind, road, doc_key, repo, branch, rel, item, text, hash_val, at_val, recv_at, at, slot, viewer):
    data = {"type": "backlog", "id": eid, "kind": kind, "road": road, "signed": road == "signed",
            "doc": doc_key, "key": "%s#%s" % (doc_key, item), "repo": repo, "branch": branch,
            "rel": rel, "item": item, "text": _clean(text), "hash": _clean(hash_val), "at": at_val}
    rec = {"category": "backlog", "id": "ev:" + eid, "event_id": eid, "at": at, "slot": slot,
           "reason": "", "data": data, "road": road, "signed": road == "signed", "viewer": viewer}
    if recv_at is not None and recv_at > 0:
        rec["received_at"] = recv_at
    return rec


def _other(category, eid, at, slot, road, viewer, env_data, reason=""):
    return {"category": category, "id": eid or None, "event_id": eid, "at": at, "slot": slot,
            "reason": reason, "data": env_data, "road": road, "signed": road == "signed", "viewer": viewer}


def _classify_save_child(env, doc_parts, base_id, base_id_ok, it_raw, val,
                         road, source, at, slot, viewer, recv_at, header_ok, pos_extra):
    repo, branch, rel, doc_key = doc_parts
    raw_child = _safe_raw({"doc": doc_key, "item": it_raw, "val": val})
    cid_hint = val.get("id") if isinstance(val, dict) else env.get("id")
    def bad(why, hint=cid_hint):
        return _unresolved(source, at, slot, why, road, hint, raw_child, pos_extra)
    if not isinstance(it_raw, str) or not ITEM_ID_RE.fullmatch(it_raw):
        return bad("invalid_item")
    row = {"text": val} if isinstance(val, str) else val if isinstance(val, dict) else None
    if row is None:
        return bad("invalid_child")
    if not header_ok or not _json_safe(row):
        return bad("unserializable")
    if row.get("doc") not in (None, "") and (not isinstance(row["doc"], str) or row["doc"].strip() != doc_key):
        return bad("target_mismatch")
    if row.get("key") not in (None, "") and (not isinstance(row["key"], str) or row["key"].strip() != "%s#%s" % (doc_key, it_raw)):
        return bad("target_mismatch")
    if row.get("kind") is not None and (not isinstance(row["kind"], str) or row["kind"].strip() not in ("answer", "take")):
        return bad("unsupported_kind")
    if row.get("id") is not None:
        if not isinstance(row["id"], str) or not EVENT_ID_RE.fullmatch(row["id"].strip()):
            return bad("invalid_id", row["id"])
        cid = _clean(row["id"]).strip()
    else:
        cid = "%s-%s" % (base_id, it_raw) if base_id_ok else ""
        if not cid or not EVENT_ID_RE.fullmatch(cid):
            return bad("invalid_id", env.get("id"))
    raw_txt = row.get("text")
    if raw_txt is not None and not isinstance(raw_txt, str):
        return bad("invalid_text", cid)
    txt = _clean(raw_txt).strip() if isinstance(raw_txt, str) else ""
    ckind = "take" if (isinstance(row.get("kind"), str) and row["kind"].strip() == "take") or txt == "= recommended" else "answer"
    if ckind == "take":
        txt = txt or "= recommended"
    elif "text" not in row:
        return bad("invalid_text", cid)
    ch, eh = row.get("hash"), env.get("hash")
    if (ch is not None and not isinstance(ch, str)) or (eh is not None and not isinstance(eh, str)):
        return bad("invalid_field", cid)
    hval = ((ch if ch else eh) or "").strip()
    at_val = _norm_at(env.get("at"))
    return _backlog(cid, ckind, road, doc_key, repo, branch, rel, it_raw, txt,
                    hval, at_val, recv_at, at, slot, viewer)


def _expand_save_child_env(doc_str, base_id, it_raw, cval, env):
    row = cval if isinstance(cval, dict) else {"text": str(cval)}
    raw_cid = row.get("id")
    cid = (_clean(raw_cid).strip() if isinstance(raw_cid, str) and raw_cid.strip()
           else ("%s-%s" % (base_id, it_raw) if base_id else ""))
    txt = _clean(str(row.get("text") or ""))
    rk = row.get("kind").strip() if isinstance(row.get("kind"), str) else ""
    sub = {"v": 1, "id": cid, "kind": "take" if rk == "take" or txt.strip() == "= recommended" else "answer",
           "key": "%s#%s" % (doc_str, it_raw) if doc_str else str(it_raw),
           "hash": row.get("hash") or env.get("hash"), "text": txt,
           "keys": row.get("keys", env.get("keys")), "took_ms": row.get("took_ms", env.get("took_ms")),
           "at": env.get("at")}
    return cid, sub


def _classify_save(env, road, source, at, viewer, room_at, raw_text, pos_extra):
    raw_id = env.get("id")
    base_id = _clean(raw_id).strip() if isinstance(raw_id, str) else ""
    base_ok = bool(EVENT_ID_RE.fullmatch(base_id))
    raw_doc, raw_key, items_val = env.get("doc"), env.get("key"), env.get("items")
    doc_parts = _parse_doc_key(raw_doc)

    def child_bl(v):
        return isinstance(v, dict) and (_mentions_backlog(v.get("key")) or _mentions_backlog(v.get("doc")))

    def items_bl(v):
        if isinstance(v, dict):
            return any(_mentions_backlog(k) or child_bl(val) for k, val in v.items())
        if isinstance(v, (list, tuple)):
            return any(child_bl(el) or _mentions_backlog(el) for el in v)
        return _mentions_backlog(v)

    is_bl = _mentions_backlog(raw_doc) or _mentions_backlog(raw_key) or items_bl(items_val)

    def fail(why):
        return [_unresolved(source, at, 0, why, road, raw_id, _safe_raw(env, raw_text), pos_extra)]

    def skip():
        return [_other("unrelated", base_id if base_ok else "", at, 0, road, viewer, env)]
    if doc_parts is None:
        return fail("invalid_save_doc") if is_bl else skip()
    doc_is_bl = doc_parts[2] == BACKLOG_DOC and is_course(doc_parts[2], doc_parts[1])
    if raw_key not in (None, "") and (not isinstance(raw_key, str) or raw_key.strip() != doc_parts[3]):
        return fail("target_mismatch") if (is_bl or doc_is_bl) else skip()
    if not doc_is_bl and _mentions_backlog(raw_doc):
        return fail("invalid_save_doc")
    if "items" in env and not isinstance(items_val, dict):
        return fail("invalid_save_items") if (doc_is_bl or is_bl) else skip()
    items = items_val if isinstance(items_val, dict) else {}
    header_ok = _json_safe({k: v for k, v in env.items() if k != "items"})
    raw_recv = _norm_at(room_at) if road == "room" else (_norm_at(env.get("received_at")) if road == "signed" else 0.0)
    recv_at = raw_recv if raw_recv > 0 else None
    out, slot = [], 0
    for it_raw, val in sorted(items.items(), key=lambda kv: str(kv[0])):
        cval = _strip(val, road) if isinstance(val, dict) else val
        if not doc_is_bl:
            if _mentions_backlog(it_raw) or child_bl(cval):
                out.append(_unresolved(source, at, slot, "target_mismatch", road,
                                       cval.get("id") if isinstance(cval, dict) else raw_id,
                                       _safe_raw({"doc": raw_doc, "item": it_raw, "val": cval}), pos_extra))
            else:
                cid, sub = _expand_save_child_env(doc_parts[3], base_id, it_raw, cval, env)
                out.append(_other("unrelated", cid if EVENT_ID_RE.fullmatch(cid) else "", at, slot, road, viewer, sub))
        else:
            out.append(_classify_save_child(env, doc_parts, base_id, base_ok, it_raw, cval,
                                            road, source, at, slot, viewer, recv_at, header_ok, pos_extra))
        slot += 1
    if env.get("feedback") is not None:
        fb = env["feedback"]
        if not isinstance(fb, str):
            if doc_is_bl or is_bl:
                out.append(_unresolved(source, at, slot, "invalid_feedback", road, raw_id,
                                       _safe_raw({"doc": doc_parts[3], "feedback": fb}), pos_extra))
                slot += 1
        elif fb.strip():
            fb_id = (base_id + "-feedback") if base_ok and EVENT_ID_RE.fullmatch(base_id + "-feedback") else ""
            if (doc_is_bl or is_bl) and not fb_id:
                out.append(_unresolved(source, at, slot, "invalid_id", road, raw_id,
                                       _safe_raw({"doc": doc_parts[3], "feedback": fb}), pos_extra))
            else:
                out.append(_other("unrelated", fb_id, at, slot, road, viewer,
                                  {"v": 1, "id": fb_id, "kind": "feedback", "key": doc_parts[3], "text": _clean(fb), "at": _norm_at(env.get("at"))}))
            slot += 1
    if (doc_is_bl or is_bl) and (not out or (env.get("text") not in (None, "") and not items)):
        out.append(_unresolved(source, at, slot, "invalid_save_items", road, raw_id, _safe_raw(env, raw_text), pos_extra))
    return out or skip()


def classify(env, road, source, at, *, viewer="", room_at=None, owner_seen=None,
             raw_text=None, strict_json=True, pos_extra=None):
    """Classify one raw envelope (signed log or room) into accounted records: backlog, unresolved, unrelated, or
    viewer_refused. Strips room/unsigned claims, trims ids once, checks key and doc before filtering, and accounts for
    every Save child. OWNER_SEEN answers None where it cannot tell: an envelope the backlog may need is then unresolved."""
    if not isinstance(env, dict):
        return [_unresolved(source, at, 0, "non_object", road, "", _safe_raw(env, raw_text), pos_extra)]
    signed, clean_env = road == "signed", _strip(env, road)
    v_str = "" if signed else _clean(viewer).strip()
    kind = clean_env["kind"].strip() if isinstance(clean_env.get("kind"), str) else ""
    seen = True if signed else (owner_seen or default_owner_seen)(v_str)
    if seen is None:
        recs = classify(env, road, source, at, viewer=viewer, room_at=room_at, owner_seen=lambda _: True,
                        raw_text=raw_text, strict_json=strict_json, pos_extra=pos_extra)
        if any(r["category"] in ("backlog", "unresolved") for r in recs):
            whole = _safe_raw(clean_env, raw_text)
            rec = _unresolved(source, at, 0, "viewer_unread", road, clean_env.get("id"), whole, pos_extra)
            # never cut, and with who pressed: it is judged again once the viewer is known, and a room event has no other copy
            rec["data"] = {k: v for k, v in rec["data"].items() if k not in ("cut", "raw_len", "names")}
            rec["data"].update(raw=whole, viewer=v_str[:NAME_CAP])
            return [rec]
    if not seen:
        why_not = "viewer_not_owner" if seen is not None else "viewer_unread"
        if kind == "save":
            base_id = _clean(clean_env["id"]).strip() if isinstance(clean_env.get("id"), str) else ""
            doc_str = _clean(clean_env["doc"]).strip() if isinstance(clean_env.get("doc"), str) else ""
            items_v = clean_env.get("items")
            res, slot = [], 0
            if isinstance(items_v, dict):
                for it_k, it_v in sorted(items_v.items(), key=lambda kv: str(kv[0])):
                    cval = _strip(it_v, road) if isinstance(it_v, dict) else it_v
                    cid, sub = _expand_save_child_env(doc_str, base_id, it_k, cval, clean_env)
                    res.append(_other("viewer_refused", cid, at, slot, road, v_str, sub, why_not))
                    slot += 1
            fb = clean_env.get("feedback")
            if isinstance(fb, str) and fb.strip():
                fb_id = (base_id + "-feedback") if base_id else ""
                fb_env = {"v": 1, "id": fb_id, "kind": "feedback", "key": doc_str, "text": _clean(fb), "at": _norm_at(clean_env.get("at"))}
                res.append(_other("viewer_refused", fb_id, at, slot, road, v_str, fb_env, why_not))
            if res:
                return res
        eid0 = _clean(clean_env["id"]).strip() if isinstance(clean_env.get("id"), str) else ""
        return [_other("viewer_refused", eid0, at, 0, road, v_str, clean_env, why_not)]
    if kind == "save":
        return _classify_save(clean_env, road, source, at, v_str, room_at, raw_text, pos_extra)
    raw_id, raw_key, raw_doc = clean_env.get("id"), clean_env.get("key"), clean_env.get("doc")
    eid = _clean(raw_id).strip() if isinstance(raw_id, str) else ""
    eid_ok = bool(EVENT_ID_RE.fullmatch(eid))
    is_bl = _mentions_backlog(raw_key) or _mentions_backlog(raw_doc)
    def fail(why):
        return [_unresolved(source, at, 0, why, road, raw_id, _safe_raw(clean_env, raw_text), pos_extra)]

    def skip():
        return [_other("unrelated", eid if eid_ok else "", at, 0, road, v_str, clean_env)]
    if kind in NEVER_BACKLOG or not is_bl:
        return skip()
    if kind == "feedback":
        parsed = _parse_doc_key(raw_key)
        if not eid_ok:
            return fail("invalid_id")
        if not parsed:
            return fail("invalid_key")
        if (raw_doc not in (None, "") and (not isinstance(raw_doc, str) or raw_doc.strip() != parsed[3])) or parsed[2] != BACKLOG_DOC:
            return fail("target_mismatch")
        if clean_env.get("text") is not None and not isinstance(clean_env.get("text"), str):
            return fail("invalid_text")
        return skip()
    if kind not in ("answer", "take"):
        return fail("unsupported_kind")
    if not strict_json or not _json_safe(clean_env):
        return fail("unserializable")
    if not eid_ok:
        return fail("invalid_id")
    m = ACTION_KEY_RE.fullmatch(raw_key.strip()) if isinstance(raw_key, str) else None
    if not m or ".." in m.group(3).split("/") or m.group(3).startswith("/"):
        return fail("invalid_key")
    repo, branch, rel, item_id = m.groups()
    doc_key = "%s@%s:%s" % (repo, branch, rel)
    if raw_doc not in (None, "") and (not isinstance(raw_doc, str) or raw_doc.strip() != doc_key):
        return fail("target_mismatch")
    if rel != BACKLOG_DOC:
        return fail("target_mismatch" if raw_doc and _mentions_backlog(raw_doc) and not _mentions_backlog(raw_key) else "invalid_key")
    raw_txt, raw_hash = clean_env.get("text"), clean_env.get("hash")
    if raw_txt is not None and not isinstance(raw_txt, str):
        return fail("invalid_text")
    if raw_hash is not None and not isinstance(raw_hash, str):
        return fail("invalid_field")
    txt = (_clean(raw_txt).strip() if isinstance(raw_txt, str) else "")
    if kind == "take":
        txt = txt or "= recommended"
    raw_recv = _norm_at(room_at) if road == "room" else (_norm_at(clean_env.get("received_at")) if signed else 0.0)
    recv_at = raw_recv if raw_recv > 0 else None
    return [_backlog(eid, kind, road, doc_key, repo, branch, rel, item_id, txt,
                     (raw_hash or "").strip(), _norm_at(clean_env.get("at")), recv_at, at, 0, v_str)]


def cache_source_base(cache_log):
    try:
        key = os.path.realpath(str(cache_log))
    except (OSError, ValueError):
        key = os.path.abspath(str(cache_log))
    return "cache:" + hashlib.sha256(key.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def _active_cache_source(positions, base):
    best_ep, best_name, prefix = 1, base, base + "#"
    for k in positions:
        suf = k[len(prefix):] if k.startswith(prefix) else ""
        if suf.isascii() and suf.isdigit() and not suf.startswith("0") and int(suf) > best_ep:
            best_ep, best_name = int(suf), k
    return best_name, best_ep


def snapshot_log(path, source, start=0, prefix_digest=None, *, persistent=True, owner_seen=None):
    """Read PATH up to its fstat size from START through the last complete '\\n' boundary, verifying initialization
    (for persistent logs) and prefix digest against truncation or rewrite."""
    p = Path(path)
    base = {"ok": False, "reason": "", "source": source, "persistent": persistent, "absent": False,
            "truncated": False, "trailing_incomplete": False, "corrupt_lines": 0,
            "start": start, "end": start, "digest": prefix_digest, "records": []}
    try:
        had_marker = durable.stands(log_initialized(p)) if persistent else False
        present = durable.stands(p)
    except durable.Unread:
        return dict(base, reason="action log unreadable")
    if not present:
        return dict(base, reason="missing initialized action log") if persistent and (had_marker or start > 0) else dict(base, ok=True, absent=True)
    try:
        fd = os.open(str(p), os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                return dict(base, reason="action log unreadable")
            size, chunks = st.st_size, []
            left = size
            while left > 0:
                chunk = os.read(fd, min(left, 65536))
                if not chunk:
                    break
                chunks.append(chunk)
                left -= len(chunk)
        finally:
            os.close(fd)
    except OSError:
        return dict(base, reason="action log unreadable")
    raw = b"".join(chunks)
    if len(raw) < size or len(raw) < start or (persistent and had_marker and size == 0):
        return dict(base, truncated=True, reason="action log truncated")
    if start > 0 and ((prefix_digest is not None and hashlib.sha256(raw[:start]).hexdigest() != prefix_digest)
                      or (prefix_digest is None and raw[start - 1:start] != b"\n")):
        return dict(base, truncated=True, reason="action log truncated")
    tail = raw[start:]
    cut = tail.rfind(b"\n")
    end = start + cut + 1 if cut >= 0 else start
    trailing_incomplete = bool(tail[cut + 1:] if cut >= 0 else tail)
    records, corrupt, own_disp, complete, rel_pos = [], 0, _owner_display(), raw[start:end], 0
    while rel_pos < len(complete):
        nl = complete.find(b"\n", rel_pos)
        raw_line, line_start, line_end = complete[rel_pos:nl + 1], start + rel_pos, start + nl + 1
        rel_pos = nl + 1
        if not raw_line.strip(b" \t\r\n"):
            continue
        pos_extra = {"start": line_start, "end": line_end}
        try:
            text = raw_line.decode("utf-8")
        except UnicodeDecodeError:
            corrupt += 1
            records.append(_unresolved(source, line_end, 0, "invalid_utf8", "unknown", "",
                                       "b64:" + base64.b64encode(raw_line).decode("ascii"), pos_extra))
            continue
        try:
            val = durable.parse(text, finite=False)
        except durable.Unread as e:
            corrupt += 1
            why = "duplicate_key" if isinstance(e.__cause__, ValueError) and "stands twice" in str(e.__cause__) else "corrupt_line"
            records.append(_unresolved(source, line_end, 0, why, "unknown", "", text, pos_extra))
            continue
        if not isinstance(val, dict):
            corrupt += 1
            records.append(_unresolved(source, line_end, 0, "non_object", "unknown", "", text, pos_extra))
            continue
        try:
            durable.parse(text, finite=True)
            strict_ok = _depth_ok(val)
        except durable.Unread:
            strict_ok = False
        raw_road = val.get("road")
        road, viewer = ("signed", "") if raw_road == "board (signed)" else ("room", own_disp) if raw_road == "room" else ("local", own_disp)
        records.extend(classify(val, road, source, line_end, viewer=viewer, owner_seen=owner_seen,
                                room_at=val.get("kept_at") if road == "room" else None,   # when it was kept, never "now"
                                raw_text=text, strict_json=strict_ok, pos_extra=pos_extra))
    return {"ok": not trailing_incomplete, "reason": "incomplete trailing line" if trailing_incomplete else "",
            "source": source, "persistent": persistent, "absent": False, "truncated": False,
            "trailing_incomplete": trailing_incomplete, "corrupt_lines": corrupt, "start": start, "end": end,
            "digest": hashlib.sha256(raw[:end]).hexdigest(), "records": records}


def take_classified(s, source, start, end, records, *, prefix_digest=None):
    """Apply classified RECORDS for SOURCE (start, end] to inbox state S. Exact replays add nothing; conflicting id
    reuse becomes a durable unresolved record keyed by source position. Returns (new_ids, conflict_ids)."""
    items, batch, conflicts = [], {}, []
    for r in records:
        if r["category"] not in ("backlog", "unresolved"):
            continue
        ident, at, data = r["id"], r["at"], r["data"]
        try:
            d = inbox.digest(data)
        except inbox.Refused:
            ident = _pos_id(source, at, r["slot"])
            data = {"type": "unresolved", "reason": "unserializable", "road": r["road"], "source": source,
                    "pos": {"at": at, "slot": r["slot"]}, "event_id": r["event_id"], **_raw_fields(_safe_raw(data), source)}
            d = inbox.digest(data)
        row = s["work"].get(ident) or s["done"].get(ident)
        known_d = batch.get(ident) or (row["digest"] if row is not None else None)
        rv = r.get("received_at")
        if known_d is None:
            batch[ident] = d
            entry = {"id": ident, "at": at, "data": data}
            if rv is not None:
                entry["received_at"] = rv
            items.append(entry)
        elif known_d == d:
            if rv is not None:
                items.append({"id": ident, "at": at, "data": data, "received_at": rv})
        else:
            cid, n = _pos_id(source, at, r["slot"]), 0
            while cid in batch or cid in s["work"] or cid in s["done"]:
                n += 1
                cid = "%s:c%d" % (_pos_id(source, at, r["slot"]), n)
            cdata = {"type": "unresolved", "reason": "id_conflict", "road": r["road"], "source": source,
                     "pos": {"at": at, "slot": r["slot"]}, "event_id": r["event_id"], "conflict_key": ident,
                     **_raw_fields(_safe_raw(data), source)}
            batch[cid] = inbox.digest(cdata)
            items.append({"id": cid, "at": at, "data": cdata})
            conflicts.append(cid)
    return inbox.take(s, source, start, end, items, prefix_digest=prefix_digest), conflicts


def ingest(log, source, start, end, records, *, prefix_digest=None):
    """Persist classified RECORDS for one source atomically into board_inbox."""
    taken, conflicts = [], []

    def change(s):
        taken.clear()
        conflicts.clear()
        t, c = take_classified(s, source, start, end, records, prefix_digest=prefix_digest)
        taken.extend(t)
        conflicts.extend(c)
    state = inbox.replace(log, change)
    return {"inbox": state, "taken": taken, "conflicts": conflicts}


def _logs_fail(reason):
    return {"ok": False, "blocked": [reason], "sources": {}, "records": [],
            "taken": [], "conflicts": [], "unresolved": [], "inbox": None}


def take_logs(state_log, cache_log=None, *, owner_seen=None):
    """Snapshot persistent STATE_LOG and distinct disposable CACHE_LOG, classify every line and Save child, and commit
    work and positions atomically in board_inbox. Recovers once from Uncertain by confirming disk state."""
    state_p = Path(state_log)
    cache_p = Path(cache_log) if cache_log is not None and not same_path(state_log, cache_log) else None
    cache_base = cache_source_base(cache_p) if cache_p is not None else None
    for attempt in range(3):
        try:
            cur = inbox.load(state_p)
        except inbox.Unread:
            return _logs_fail("inbox unread")
        snaps = [snapshot_log(state_p, "log", cur["positions"].get("log", 0), (cur.get("digests") or {}).get("log"),
                              persistent=True, owner_seen=owner_seen)]
        if cache_p is not None:
            c_src, c_ep = _active_cache_source(cur["positions"], cache_base)
            cs = snapshot_log(cache_p, c_src, cur["positions"].get(c_src, 0), (cur.get("digests") or {}).get(c_src),
                              persistent=False, owner_seen=owner_seen)
            if cs["truncated"]:   # disposable cache purged & recreated: read whole on next epoch, keep prior work
                cs = snapshot_log(cache_p, "%s#%d" % (cache_base, c_ep + 1), 0, None, persistent=False, owner_seen=owner_seen)
            snaps.append(cs)
        to_commit = [sn for sn in snaps if not sn["absent"] and not sn["truncated"]
                     and (sn["end"] > sn["start"] or any(r["category"] in ("backlog", "unresolved") for r in sn["records"]))]
        taken, conflicts = [], []
        if to_commit:
            def change(s):
                taken.clear()
                conflicts.clear()
                for sn in to_commit:
                    t, c = take_classified(s, sn["source"], sn["start"], sn["end"], sn["records"], prefix_digest=sn["digest"])
                    taken.extend(t)
                    conflicts.extend(c)
                    inbox.mark_taken(s, t)
            try:
                cur = inbox.replace(state_p, change)
            except inbox.Uncertain:
                if attempt >= 2:
                    return _logs_fail("inbox write uncertain")
                try:
                    confirmed = inbox.replace(state_p, lambda s: None)
                except inbox.InboxError:
                    return _logs_fail("inbox write uncertain")
                c_digs = confirmed.get("digests") or {}
                if all(confirmed["positions"].get(sn["source"]) == sn["end"]
                       and c_digs.get(sn["source"]) == sn["digest"] for sn in to_commit):
                    cur = confirmed
                else:
                    continue
            except inbox.Refused:
                if attempt < 2:
                    continue
                return _logs_fail("inbox update refused")
            except inbox.Unread:
                return _logs_fail("inbox unread")
            if any(sn["source"] == "log" and sn["end"] > 0 for sn in to_commit):
                try:
                    m = log_initialized(state_p)
                    if not durable.stands(m):
                        durable.confirm(state_p, m)
                except (OSError, durable.Unread):
                    pass
        blocked, sources, all_records = [], {}, []
        for sn in snaps:
            all_records.extend(sn["records"])
            sources[sn["source"]] = {k: sn[k] for k in ("ok", "reason", "absent", "truncated", "trailing_incomplete",
                                                        "corrupt_lines", "start", "end", "persistent")}
            if not sn["ok"] and sn["reason"] and sn["reason"] not in blocked:
                blocked.append(sn["reason"])
        unresolved = sorted(k for k, v in cur["work"].items() if v["data"].get("type") == "unresolved")
        return {"ok": not blocked, "blocked": blocked, "sources": sources, "records": all_records,
                "taken": taken, "conflicts": conflicts, "unresolved": unresolved, "inbox": cur}
    return _logs_fail("inbox update refused")

"""`helm inbox`: what the board's inbox owes that no drain can recover, and a person's word that closes one record of it
(idea-start S28). Run it on the host whose inbox it is.

It lists a lost range of the room, input that could not be read, and an answer whose number names nothing at the backlog's
writer. A list writes nothing and shows no word of an input. A settlement stops, grants and releases nothing: where the
record may name an idea, a stop must stand on each one it names, read at the writer just before. An
answer that reads goes by its number alone. In any other input, and where an id was used twice, each note key and each number
written `D4` or `#4` in its words counts, beside the questions it names; a bare number there (`D4 and 5`) does not. Such an input
is read as the few forms `_read` knows, whole: where it is torn or holds anything else, every idea counts."""
import getpass
import hashlib
import json
import os
import re
import sys
import time
from urllib.parse import unquote

import backlog_board
import board_inbox as inbox
import board_input
import board_room
import durable

BY_HAND = "by hand"
REFUSED, UNREAD = 3, 4   # exit codes: this may not be settled; could not tell, or not known to be saved
NUMBER = re.compile(r"(?:(?<![^\W_])d[\W_]{0,12}|#\s*)0*(\d{1,12})(?!\d)", re.I)   # D4, D: 4, or #4 as a page's link ends
NOTE = re.compile(r"note-[0-9a-f]{12}", re.I)
PLACE = re.compile(r"\s*(?:(?:d[\s_.#-]*)?0*(\d{1,12})|(note-[0-9a-f]{12}))\s*", re.I)   # a place that names one question
WORDS = ("text", "feedback", "val")   # an input's own words: a number in them counts, a page's name does not
# what else an envelope holds, by the board, keel's page and the logs: none of it names a question
INERT = frozenset(("v", "id", "kind", "hash", "keys", "took_ms", "corrections", "at", "asked", "until", "start", "run", "session",
                   "road", "signed", "token", "drained_at", "kept_at", "kept_from", "received_at", "viewer", "capture_proof"))
PAGE = re.compile(r"[\w./-]+\.md", re.A)   # a page's path as it is plainly written: one that is not may hide a question
EVENT = frozenset(("seq", "at", "age_ms", "name", "from", "data"))   # an event of the room, kept whole where its name did not read
EVERY = ["", None]   # the question that asks of every idea
NEXT = {"unassigned": "can be settled", "other": "can be settled; it names an item that is no idea",
        "gap": "can be settled if the room does not show it again", "open": "needs a stop first", "": "the backlog host gave no answer"}


class Stop(Exception):
    """Fixed words, safe to print, and the exit code they end on."""
    def __init__(self, code, words):
        super().__init__(words)
        self.code = code


def _plain(text):
    """TEXT, then TEXT with its JSON and link escapes undone, once and again: `\\u0044\\u0031` names D1 as well, in JSON inside JSON too,
    and a key behind a backslash is lost by a later turn alone. None where eight turns leave some."""
    def one(m):
        return chr(int(m[1][1:], 16)) if len(m[1]) == 5 else " " if m[1] in "bfnrt" else m[1]
    turns = [text]
    while len(turns) < 9:
        new = unquote(re.sub(r"\\(u[0-9a-fA-F]{4}|.)", one, turns[-1], flags=re.S))
        if new == turns[-1]:
            return "\n".join(turns).replace("\0", "")
        turns.append(new)
    return None


def _canon(item):
    """The number of the question ITEM, D and its digits, as the page writes it. It may be too long for int()."""
    return "D" + ("".join(str(int(c)) for c in item[1:]).lstrip("0") or "0")


def _flat(v):
    return v is None or isinstance(v, (str, int, float))


def _place(v):
    """The question a place of an input names, as a list of one: its number or an idea's own key. None where it does not read."""
    m = PLACE.fullmatch(str(v))
    return m and [["", m[2].lower() if m[2] else "D%d" % int(m[1])]]


def _address(v):
    """What a `key` or a `doc` asks: nothing where it is a page alone, else the question after its one `#`. None: it does not read."""
    page, mark, item = str(v).partition("#")
    if not mark and PLACE.fullmatch(page):
        return _place(page)
    parsed = board_input._parse_doc_key(page)
    if not parsed or not PAGE.fullmatch(parsed[2]) or board_input._mentions_backlog(page) and not page.strip().lower().endswith(board_input.BACKLOG_DOC):
        return None
    return _place(item) if mark else []


def _items(v):
    """What a Save's `items` ask: each names a question, by its name or, in a list, by itself. None: one of them does not."""
    out, named = [], isinstance(v, dict)
    for name, x in v.items() if named else [(x, x) for x in (v if isinstance(v, list) else [v])]:
        own = _read(x) if isinstance(x, dict) else [] if _flat(x) else None
        asks = own if isinstance(name, dict) else _place(name)
        if own is None or not asks:
            return None
        out += asks + own
    return out


def _read(v):
    """The questions the envelope V names at its places. None where it holds a field or a value that is not one of its known ones,
    or names two pages."""
    if not set(v) <= INERT | {"key", "doc", "item", "items", *WORDS}:   # an unknown name may be the answer, with nothing beside it
        return None
    given, out = {k: x for k, x in v.items() if x is not None and x != ""}, []
    for k, x in given.items():
        if k == "items":
            got = _items(x) if x != {} and x != [] else []
        elif k == "val" and isinstance(x, dict):
            got = _read(x)
        elif not _flat(x):
            got = None
        elif k in ("key", "doc"):
            got = _address(x)
        elif k == "item":
            got = _place(x)
        else:
            got = None if k in INERT and board_input._mentions_backlog(x) else []
        if got is None:
            return None
        out += got
    if "val" in given and "item" not in given or "text" in given and ("items" in given or _kind(v) == "save"):
        return None   # words that stand beside no question of their own
    if not re.fullmatch(r"[^\W\d_]*", str(given.get("kind", "")).strip()):
        return None
    pages = {str(given[k]).partition("#")[0].strip() for k in ("key", "doc") if k in given and not PLACE.fullmatch(str(given[k]))}
    return out if len(pages) < 2 else None


def _kind(v):
    return str(v.get("kind")).strip()


def _named(text):
    """The questions an input's whole TEXT may name: [EVERY] unless all of it reads."""
    try:
        val = durable.parse(text, finite=False)   # a name given twice does not read either
    except durable.Unread:
        return [EVERY]
    name = None
    if isinstance(val, dict) and {"name", "from", "data"} & set(val) and set(val) <= EVENT and board_input._depth_ok(val):
        who, data, name = val.get("from"), val.get("data"), val.get("name")
        val = data if all(map(_flat, [*(x for k, x in val.items() if k not in ("from", "data")),
                                      *(who.values() if isinstance(who, dict) else [who])])) else None
    plain = _plain(text)
    out = _read(val) if isinstance(val, dict) and board_input._depth_ok(val) and plain is not None else None
    if out is None or not out and board_input.BACKLOG_RE.search(plain.lower()) and not (
            _kind(val) in ("feedback", "save") or set(val) == {"doc", "feedback"}):   # those answer no question, on any page
        return [EVERY]
    return out + [q for w in [str(name), *_words(val)] for q in _said(w)]


def _words(v):
    """The words of V, an envelope that reads: all it holds but the places `_read` took whole, and ids, hashes and clocks, where
    a D4 is chance."""
    if isinstance(v, dict):
        return [w for k, x in v.items() if k not in INERT and k not in ("key", "doc", "item") for w in _words(x)]
    return [w for x in v for w in _words(x)] if isinstance(v, list) else [str(v)]


def _said(words):
    """Each number and note key found in WORDS; EVERY where their escapes have no end."""
    plain = _plain(words)
    if plain is None:
        return [EVERY]
    return [["", "D%d" % n] for n in _numbers(plain)] + [["", k.lower()] for k in sorted(set(NOTE.findall(plain)))]


def _numbers(text):
    return sorted({int(n) for n in NUMBER.findall(text)})


def _line(state, row, logs):
    """The whole log line ROW was read from, where its log still holds what the inbox read; else None."""
    source = row["source"]
    try:
        raw = logs[source].read_bytes()[:state["positions"][source]]
    except (KeyError, OSError):
        return None
    if hashlib.sha256(raw).hexdigest() != (state.get("digests") or {}).get(source):
        return None
    return raw[raw.rfind(b"\n", 0, row["at"] - 1) + 1:row["at"]].decode("utf-8")


def questions(state, row, logs):
    """Each question ROW may name, as [the page it was asked on or "", its number]; [EVERY] where nothing left says, or what
    is left does not read, bytes that are no text included."""
    try:
        return _questions(state, row, logs)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return [EVERY]


def _questions(state, row, logs):
    data = row["data"]
    if data["type"] == "backlog":
        return [[data["doc"], _canon(data["item"])]]
    if data["reason"] == "room_gap":
        return []
    if data["reason"] == "viewer_unread" and data.get("viewer") and board_input.default_owner_seen(data["viewer"]) is False:
        return []   # it reads by now, and it was somebody else's
    first = state["work"].get(data.get("conflict_key"))   # both inputs under one id are in question while the first is owed
    out, text = _both(state, first, logs) if first else [], data["raw"]   # bytes that are no text stand there as no JSON
    if data.get("cut"):
        text = _line(state, row, logs)
        if text is None:
            return [EVERY]
    elif data["reason"] == "id_conflict":
        out += _both(state, dict(row, data=json.loads(text)), logs)
        return [EVERY] if EVERY in out else out
    out += _named(text)
    return [EVERY] if EVERY in out else out


def _both(state, row, logs):
    """What ROW, one of two inputs under one id, may name: its words count too, for no writer ever read the pair."""
    return questions(state, row, logs) + (_said(row["data"]["text"]) if row["data"]["type"] == "backlog" else [])


def _logs(state, log, root):
    """{source: its file} for the logs of this host whose lines may still be read."""
    cache = root / "actions.jsonl"
    return {"log": log, board_input._active_cache_source(state["positions"], board_input.cache_source_base(cache))[0]: cache}


def _verdict(row, words):
    """What STANDS' words say of ROW: "unassigned", "other" or "gap" where it may be settled, "open" where a stop is missing, "" where the
    writer did not answer, None where the next drain delivers it."""
    if words is None:
        return ""
    data = row["data"]
    if data["type"] == "backlog" and data["item"] == _canon(data["item"]):   # as D04 the writer never knows it
        return "unassigned" if words == ["unassigned"] else None
    return "open" if "open" in words else "gap" if data.get("reason") == "room_gap" else "other" if "other" in words else "unassigned"


def listing(log, root):
    """(every record a person may have to close, by source and position, no word of an input in it; how many answers wait
    for the next drain; whether the writer answered)."""
    state = inbox.load(log)
    logs, out, waits = _logs(state, log, root), [], 0
    work = sorted(state["work"].items(), key=lambda kv: (kv[1]["source"], kv[1]["at"], kv[0]))
    asks = [questions(state, row, logs) for _, row in work]
    words, at = backlog_board.stands([q for qs in asks for q in qs])[0] if work else [], 0
    for (key, row), qs in zip(work, asks):
        got, at = words if words is None else words[at:at + len(qs)], at + len(qs)
        data, verdict = row["data"], _verdict(row, got)
        if verdict is None:
            waits += 1
            continue
        pos = {k: v for k, v in data.get("pos", {}).items() if k in ("first", "last", "start", "end", "slot")}
        out.append({"key": key, "source": row["source"], "at": row["at"], "pos": pos, "road": data["road"],
                    "reason": data.get("reason") or (verdict or "not checked"), "next": NEXT[verdict]})
    return out, waits, words is not None


def _reshown(state, row, root, client):
    """Refuse a gap of the room this host reads now where the room shows an event of it again: settled, no drain takes it."""
    pos, source = row["data"]["pos"], row["source"]
    space, known = board_room.binding(root)
    if not known or space is None:   # this host read a room, so no name for one is a lost pin (take_room's `binding lost`)
        raise Stop(UNREAD, "the board's room binding is lost or does not read: put the pin or helm/board-space back")
    held, at = board_room._place(state, space)
    if held != source:
        return   # a room this host does not read
    try:
        mcp = client()
    except Exception:   # cq: broad-except keel's client speaks to the server as it is made
        mcp = None
    read = board_room.read(mcp.call, space, deadline=time.time() + 60) if mcp else None
    if not read or read["why"]:
        raise Stop(UNREAD, "the board's room does not read whole, and it may show this range again")
    if any(n is not None and pos["first"] <= n <= (pos["last"] or n) for n, _ in read["seen"]):
        raise Stop(REFUSED, "the room shows an event of this range again: let the next drain read it first")
    if read["end"] < at:   # an empty answer, or a reset no drain has read yet
        raise Stop(UNREAD, "the board's room ends before the place read here, which proves nothing about this range; run this after its next event")


def settle(log, root, key, why, client):
    """Close the record KEY by a person's word WHY: True, or False where it was closed before. Anything else raises Stop."""
    state = inbox.load(log)
    if key in state["done"]:
        inbox.replace(log, lambda s: None)   # the write that closed it may have failed after its rename
        return False
    row = state["work"].get(key)
    if row is None:
        raise Stop(REFUSED, "no such record is outstanding; `helm inbox` lists them")
    data, asks = row["data"], questions(state, row, _logs(state, log, root))
    words, lacks = backlog_board.stands(asks)   # asked for a gap too, which names no idea: the writer's state must read
    if words is None:
        raise Stop(UNREAD, "the backlog host gave no whole answer about its Course state")
    verdict = _verdict(row, words)
    if verdict is None:
        raise Stop(REFUSED, "this answer names a question the backlog knows: the next drain delivers it")
    if verdict == "open":
        raise Stop(REFUSED, "no stop stands on each idea it may name%s. On the backlog host first hold or kill: %s" % (
            " (it does not read whole, so that is every idea)" if EVERY in asks else "", ", ".join("`helm backlog hold %s`" % k for k in lacks)))
    if data.get("reason") == "room_gap":
        _reshown(state, row, root, client)
    pos = data["pos"] if data.get("reason") == "room_gap" else {
        "first": data.get("pos", {}).get("start", row["at"] - 1) + 1, "last": row["at"]}   # a log line's bytes
    who = "%s, session %s" % (getpass.getuser(), os.environ.get("CLAUDE_CODE_SESSION_ID") or "none")
    hand = {"by": who, "why": why, "range": [pos["first"], pos["last"]]}
    closed = []

    def change(s):
        now = s["work"].get(key)
        if now and now["digest"] != row["digest"]:
            raise inbox.Refused("board inbox: this record changed meanwhile; nothing written")
        closed.append(inbox.settle(s, key, BY_HAND, time.time(), hand))
    inbox.replace(log, change)
    return closed[-1]


def _no_person():
    """What says no person is at this command, a skipper's session included, or None."""
    import charterlib
    import issues_timer
    return charterlib.unattended() or issues_timer.no_person() or os.environ.get("SKIPPER_SCOPE")


def _run(a, log, root, client):
    if a.settle is None:
        out, waits, read = listing(log, root)
        if a.json:
            print(json.dumps({"records": out, "waiting": waits, "writer": read}))
            return 0
        for r in out:
            span = "%s to %s" % (r["pos"]["first"], r["pos"]["last"] or "no known end") if "first" in r["pos"] else str(r["at"])
            print("%s · %s · %s · position %s · %s" % (r["key"], r["reason"], r["road"], span, r["next"]))
        print("%d to settle by hand, %d for the next drain" % (len(out), waits) if read else
              "%d outstanding, not checked: the backlog host gave no answer" % len(out))
        return 0
    if _no_person():
        raise Stop(REFUSED, "a settlement needs an attended session; unattended caller refused")
    why = (a.why or "").strip()
    if not inbox._name(why):
        raise Stop(REFUSED, '--settle needs --why "<one line, 300 characters at most>"')
    print("settled; `helm inbox` lists what is left" if settle(log, root, a.settle, why, client) else "settled before; nothing changed")
    return 0


def command(a):
    """`helm inbox [--json]`, or `helm inbox --settle KEY --why TEXT`."""
    import helm_render
    try:
        return _run(a, helm_render.state_actions_file(), helm_render.cache_root(), lambda: helm_render._mcp(time.time() + 60))
    except Stop as e:
        code, words = e.code, str(e)
    except inbox.Refused as e:
        code, words = REFUSED, str(e)
    except inbox.InboxError as e:
        code, words = UNREAD, str(e)
    except (Exception, SystemExit):   # cq: broad-except a registry or a config error may quote a private path
        code, words = UNREAD, "a required input is unreadable; nothing settled"
    print("helm inbox: " + words, file=sys.stderr)
    return code

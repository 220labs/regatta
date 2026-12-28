"""The board's room read once a pass, as evidence (idea-start S22): the unbroken run of events that starts straight after
the saved position, saved by board_inbox with everything it owes in one replacement. Not connected to helm_render's drain
yet (S25 connects it).

live_events answers {"events": [{seq, at, name, data, from, age_ms}], "next_after"}, up to 200 a page from the oldest it
keeps. An empty page hands back the caller's own `after` (probed 2026-12-26), so an end proves nothing about the
positions before it: each read starts at zero, begins each later page with the event the last one ended on, and counts
every position whatever its event's name. The run stops at the first thing it cannot place: a hole, a first event past
the next position, an entry with no readable `seq`, another event at the saved position, an end below or past what was
read, a page out of order or cut short. What stands past it is not taken, and the pass says so; the next one meets the same
place. Whether events are lost for good is not decided here (S31)."""
import hashlib
import itertools
import json
from pathlib import Path
import re
import time

import board_inbox as inbox
import board_input
import durable

ACTION_EVENT = "helm-action"
SPACE_RE = re.compile(r"[A-Za-z0-9-]{8,64}")
PAGES = 50
UNREAD, STOPPED = "board room unread", "board room does not follow on"
BREAK = (None, None)   # among a read's entries: what comes after does not follow on from what came before


def binding(root):
    """(space, True), (None, True) where this host is proved to have no room, or (None, False) for a pin or a config that
    stands and does not name one. The deploy's pin in the cache ROOT goes first, then `helm/board-space`."""
    root = Path(root)
    pin = root / "overview-space.txt"
    try:
        if durable.stands(pin):
            words = pin.read_text(encoding="utf-8")
        else:
            import helmlib
            core = helmlib._common()
            cfg = Path(core.CONFIG)
            lines, why = core.config_read("helm/board-space")
            if why or not cfg.is_dir() or any(durable.stands(p) and not p.is_dir() for p in (root, cfg / "helm")):
                return None, False
            if lines is None:   # a link to nowhere reads as no file: only an empty place is absence
                return None, not durable.stands(cfg / "helm/board-space")
            words = " ".join(lines)
    except (OSError, ValueError, ImportError, AttributeError, RuntimeError, durable.Unread):
        return None, False
    space = words.strip()
    return (space, True) if SPACE_RE.fullmatch(space) else (None, False)


def _ask(call, space, after, deadline):
    """One page as ([(seq, event)], next_after), or None where the room did not answer in the known shape. An entry with no
    readable `seq` is (None, entry)."""
    if deadline is not None and time.time() >= deadline:
        return None
    try:
        res = call("live_events", {"uuid": space, "after": after, "wait_seconds": 0})
    except Exception:   # cq: broad-except keel's Stop, or whatever its transport raises: unread, whichever it is
        return None
    evs, end = (res.get("events"), res.get("next_after")) if isinstance(res, dict) else (None, None)
    if not isinstance(evs, list) or not (end is None or type(end) is int and end >= 0):
        return None
    return [(e["seq"] if isinstance(e, dict) and type(e.get("seq")) is int and e["seq"] > 0 else None, e) for e in evs], end


def read(call, space, *, deadline=None, pages=PAGES):
    """One walk of the room from zero, nothing judged or written: {"seen", "end", "why"}. `seen` is every entry met, oldest
    first, as (seq, event), with BREAK where a page does not follow on: the walk goes on past it, for `retained` alone. `end`
    is the highest end the room named, or None where the walk did not come to it whole, and `why` says so."""
    seen, last, named, past, why = [], 0, 0, False, ""   # PAST: LAST was asked past, and only an empty page there is the end
    for _ in range(pages):
        res = _ask(call, space, last if past else max(last - 1, 0), deadline)
        if res is None:
            break
        page, end = res
        if not page and (past or not last):
            if end is None and not last:
                break
            why = why or (STOPPED if end is not None and end < last else "")
            return {"seen": seen, "end": None if why else max(named, last, end or 0), "why": why}
        front, fresh, follows = [], page, not past   # past it more stands, and no page shows that beside it
        if last and not past:   # the same room only while it still shows the event the last page ended on
            front = list(itertools.takewhile(lambda x: x[0] is None, page))
            at = max(i for i, x in enumerate(seen) if x[0] == last)
            shown, fresh = page[len(front):][:1], page[len(front) + 1:]
            follows = bool(shown) and shown[0][0] == last and _tail(shown[0][1]) == _tail(seen[at][1])
        seqs = [n for n, _ in fresh if n is not None]
        if follows and all(a < b for a, b in zip([last] + seqs, seqs)):
            if front:   # one that shows here first stands before that event
                seen[at:at] = front
            seen += fresh
            past = not seqs   # a page cut short by its size looks the same as the end: only an empty page past it tells
        else:
            why, past = why or STOPPED, False
            seen += [BREAK] + page
            seqs = [n for n, _ in page if n is not None and n > last]
            if not seqs:
                break
        last, named = max([last] + seqs), max(named, end or 0)
        if end is not None and end < last:
            why = why or STOPPED
            seen.append(BREAK)
    return {"seen": seen, "end": None, "why": why or UNREAD}


def _tail(e):
    """What binds a position to its event: not `age_ms`, which moves with every read, nor the viewer's display name."""
    row = [v if board_input._depth_ok([v]) else None for v in (e["seq"], e.get("at"), e.get("name"), e.get("data"))]
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()


def _stripped(data):
    """DATA without what only this host may claim, in a Save's items too (`capture_proof` as `_room_actions` drops it)."""
    own = lambda v: {k: x for k, x in board_input._strip(v, "room").items() if k != "capture_proof"} if isinstance(v, dict) else v
    data = own(data)
    items = data.get("items")
    if isinstance(items, (dict, list)):
        data["items"] = {k: own(v) for k, v in items.items()} if isinstance(items, dict) else [own(v) for v in items]
    return data


def _viewer(e):
    """Who sent E: "" for an event with no name, None for a sender that stands and does not read."""
    who = e.get("from")
    who = who.get("name") if isinstance(who, dict) else who
    return who.strip() if isinstance(who, str) else "" if who is None else None


def _foreign(e, owner_seen):
    """E's sender has a name and is surely not the owner. No name, or one that cannot be judged, is never surely another's."""
    who = _viewer(e)
    return bool(who) and (owner_seen or board_input.default_owner_seen)(who) is False


def _run(r, begin, saved):
    """(the events of the read R past BEGIN, as far as they follow on; why the run stopped, "" where it came to the end
    the room named). SAVED binds the event at BEGIN. A run that starts below BEGIN is held to the same rule on its way."""
    new, at = [], None
    for n, e in r["seen"]:
        if n is None or n != (min(n, begin + 1) if at is None else at + 1) or n == begin and _tail(e) != saved:
            return new, STOPPED
        at = n
        if n > begin:
            new.append((n, e))
    if r["why"]:
        return new, r["why"]
    return new, "" if r["end"] == (begin if at is None else at) >= begin else STOPPED


def _records(new, source, owner_seen):
    """What the events NEW owe, the room's claims stripped: each one's own records, or one that keeps it whole."""
    out = []
    for n, e in new:
        who = _viewer(e)
        seen_by = owner_seen if who is not None else lambda _: None   # one that does not read is never a no
        data = _stripped(e["data"]) if isinstance(e.get("data"), dict) else e.get("data")
        named = isinstance(e.get("name"), str)
        if (not named or e["name"] == ACTION_EVENT and not isinstance(data, dict)) and _foreign(e, owner_seen):
            recs = [board_input._other("viewer_refused", "", n, 0, "room", board_input._clean(who), data, "viewer_not_owner")]
        elif not named:
            recs = [board_input._unresolved(source, n, 0, "malformed_event", "room", "", board_input._safe_raw(dict(_stripped(e), data=data)))]
        elif e["name"] == ACTION_EVENT:
            recs = board_input.classify(data, "room", source, n, viewer=who or "", room_at=e.get("at"), owner_seen=seen_by)
        else:
            continue
        for x in recs:
            if x["category"] == "unresolved":   # `raw` may hold the data alone: when, and from whom
                x["data"].setdefault("viewer", board_input._clean(who or "")[:board_input.NAME_CAP])
                if board_input._norm_at(e.get("at")) > 0:
                    x["received_at"] = board_input._norm_at(e.get("at"))
        out += recs
    return out


def _retained(seen, owner_seen):
    """(every board action the room still keeps, claims stripped, in the shape the general drain reads; whether no
    entry that may be the owner's was left out)."""
    out, whole, met = [], True, set()
    for n, e in seen:
        if n is not None and (_tail(e) in met or met.add(_tail(e))):   # a page that did not follow on shows some again
            continue
        if n is None or not isinstance(e.get("name"), str) and isinstance(e.get("data"), dict):
            whole = whole and n is not None and _foreign(e, owner_seen)
        elif e.get("name") == ACTION_EVENT and isinstance(e.get("data"), dict):
            if not board_input._depth_ok(e["data"]):
                whole = whole and _foreign(e, owner_seen)
                continue
            row = json.dumps([_viewer(e) or "", _stripped(e["data"])], ensure_ascii=False)
            viewer, data = json.loads(row.encode("utf-8", "replace"))   # half an emoji is JSON, but no UTF-8
            out.append({"seq": n, "at": e.get("at"), "from": viewer, "data": data})
    return out, whole


def bound(s, space):
    """In the inbox S, SPACE is this host's room: known from before the first read, so a pin lost later is no absence."""
    if "room:" + space not in s["positions"]:
        board_input.take_classified(s, "room:" + space, 0, 0, [])


def take(s, space, r, *, owner_seen=None):
    """In the inbox S, what the read R proves past the position saved there, with everything it owes. Judged here, against
    the inbox as it is replaced, so a pass that saved meanwhile is no harm: a read it overtook stops as an end below. `why`
    is one fixed reason, or "" where R came to the room's end with nothing odd on the way. `whole` is True where an action
    that `retained` lacks is gone from the room: never where the run stopped, since one bad answer can leave an event out. An
    action whose data is no object has no id: it is unresolved work, not in `retained`, and does not make this False."""
    source = "room:" + space
    begin = s["positions"].get(source, 0)
    new, why = _run(r, begin, (s.get("digests") or {}).get(source))
    end, records, taken, conflicts = new[-1][0] if new else begin, _records(new, source, owner_seen), [], []
    if new:
        taken, conflicts = board_input.take_classified(s, source, begin, end, records, prefix_digest=_tail(new[-1][1]))
    retained, whole = _retained(r["seen"], owner_seen)
    return {"source": source, "start": begin, "end": end, "records": records, "retained": retained, "taken": taken,
            "conflicts": conflicts, "whole": whole and not why, "why": why}


def take_room(log, root, client, *, owner_seen=None, deadline=None, pages=PAGES):
    """Read once the room this host is bound to and save what it proves in the inbox beside LOG. CLIENT() is an MCP client,
    or None where there is none. `ok` is True only where the read came to the room's end with nothing odd on the way, or
    where the host is proved to have no room (`absent`); else `blocked` holds one fixed reason. `read_to_end` is `take`'s
    `whole`. After a retried write `records`, `taken` and `conflicts` may be empty for what `inbox` holds: a handler of
    its own state reads `retained`."""
    out = {"ok": False, "blocked": [], "absent": False, "read_to_end": False, "source": None, "start": 0, "end": 0,
           "records": [], "retained": [], "taken": [], "conflicts": [], "unresolved": [], "inbox": None}

    def fail(why):
        return dict(out, blocked=[why])

    def replaced(change):
        for left in (2, 1, 0):   # a write that failed part-way is settled by the next one, over the same read
            try:
                return inbox.replace(log, change)
            except inbox.Uncertain:
                if not left:
                    raise

    def owed(state):
        return sorted(k for k, w in state["work"].items() if w["data"].get("type") == "unresolved")
    space, known = binding(root)
    if not known:
        return fail("board room binding unread")
    try:
        if space is None:
            state = inbox.load(log)
            if any(k.startswith("room:") for k in state["positions"]):
                return fail("board room binding lost")
            return dict(out, ok=True, absent=True, read_to_end=True, unresolved=owed(state), inbox=state)
        replaced(lambda s: bound(s, space))
        try:
            mcp = client()
        except Exception:   # cq: broad-except keel's client speaks to the server as it is made
            mcp = None
        if mcp is None:
            return fail("board room client missing")
        r, got = read(mcp.call, space, deadline=deadline, pages=pages), {}
        state = replaced(lambda s: got.update(take(s, space, r, owner_seen=owner_seen)))
    except RecursionError:   # an event nested past what this Python can write: raised in the change, before any write
        return fail(UNREAD)
    except inbox.Uncertain:
        return fail("inbox write uncertain")
    except inbox.Refused:
        return fail("inbox update refused")
    except inbox.Unread:
        return fail("inbox unread")
    why, whole = got.pop("why"), got.pop("whole")
    return dict(out, ok=not why, blocked=[why] if why else [], read_to_end=whole, unresolved=owed(state), inbox=state, **got)

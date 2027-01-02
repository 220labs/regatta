"""The board's room read once a pass, as evidence (idea-start S22), and a second time where the first read came to the room's
end and does not follow on from the saved position (S31). What the reads prove is saved by board_inbox with everything it
owes in one replacement. board_drain.py connects it to helm_render's drain (S25).

live_events answers {"events": [{seq, at, name, data, from, age_ms}], "next_after"}, up to 200 a page from the oldest it
keeps. An empty page hands back the caller's own `after` (probed 2026-12-26), so an end proves nothing about the
positions before it: each read starts at zero, begins each later page with the event the last one ended on, and counts
every position whatever its event's name. The first read's unbroken run past the saved position is always taken. It stops at
the first thing it cannot place: a hole, a first event past the next position, an entry with no readable `seq`,
another event at the saved position, an end below or past what was read, a page out of order or cut short.

A loss is recorded only from two reads that both came to the room's end, made after the inbox was loaded:
- They agree on a position as lost where neither shows an event there. A gap that grew between them is thus the same gap: an
  event that one shows and the other let age out is taken. Older events in the other read make it a disagreement.
- A second read that failed or ends sooner proves nothing, and nothing is saved past the place two reads disagree about.
- A reset is another event at the saved position, that event gone while older ones stand, or an end below it. Both reads show
  it, or one shows another event there and the other let the position age out: what one read alone lacks proves nothing.
  Where the second alone lacks it and the first found the room empty, or let that position age out, the pass stops.
  The old source keeps the first read's unbroken run of it and closes on a gap with no known end, a new one starts at zero.
- An event that shows again inside an outstanding gap reads as a reset too, so the room is read anew and nothing it shows is lost.
- An emptied room is neither a loss nor a reset: it names 0 as its end on every read, whichever happened. It blocks and records
  nothing until its next event tells: one that follows on, one past a gap, or one that shows a reset. At position 0 it reads as idle.
A gap once recorded stops no later read. It is unresolved work that keeps `ok` False until a person settles it (S28)."""
import copy
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import time

import board_inbox as inbox
import board_input
import durable

ACTION_EVENT = "helm-action"
SPACE_RE = re.compile(r"[A-Za-z0-9-]{8,64}")
PAGES = 50
UNREAD, STOPPED, GAP = "board room unread", "board room does not follow on", "board room gap"
LOST = hashlib.sha256(b"no event was seen here").hexdigest()   # a position's digest where a gap ends
BREAK = (None, None)   # among a read's entries: what comes after does not follow on from what came before


def binding(root):
    """(space, True), (None, True) where this host is proved to have no room, or (None, False) for a pin or a config that
    stands and does not name one. The deploy's pin in the cache ROOT goes first, then `helm/board-space`; a shared
    board's configured pin goes before both, as helm_render's board_space reads it, and one that does not read is no
    reason to take this host's own older pin for the board's room: a drain would close the live room over it."""
    root = Path(root)
    try:
        import board_publish
        shared = board_publish.shared_space()
    except (ImportError, AttributeError, OSError, RuntimeError, ValueError):   # judged below, where a torn key is no absence
        shared = None
        try:
            import helmlib
            if durable.stands(Path(helmlib._common().CONFIG) / "helm/board-space"):
                return None, False
        except (ImportError, AttributeError, OSError, RuntimeError, ValueError, durable.Unread):
            return None, False
    if shared:
        return shared, True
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


def _place(s, space):
    """(the source SPACE is read under in the inbox S, a new one after each reset; the position saved there)."""
    source = board_input._active_cache_source(s["positions"], "room:" + space)[0]
    return source, s["positions"].get(source, 0)


def _odd_id(s, source, e, owner_seen):
    """The id that keeps E, an entry with no readable `seq`: by its words, as it has no place of its own. None where the
    inbox S had it from SOURCE already, settled or not, and for one surely not the owner's."""
    if isinstance(e, dict) and _foreign(e, owner_seen):
        return None
    words = {k: v for k, v in e.items() if k != "from"} if isinstance(e, dict) else e   # a new display name is the same entry
    ident = "odd:%s:%s" % (source, hashlib.sha256(_odd_raw(words).encode()).hexdigest()[:32])
    return None if ident in s["work"] or ident in s["done"] else ident


def _odd_raw(e):
    """E's text, the room's claims stripped, the same on every read: `age_ms` moves."""
    if isinstance(e, dict):
        e = {k: _stripped(v) if k == "data" and isinstance(v, dict) else v for k, v in _stripped(e).items() if k != "age_ms"}
    return board_input._safe_raw(e)


def _known(s, source, first, last):
    """FIRST to LAST of SOURCE is one gap the inbox S has, or several that touch, outstanding or settled: each by its
    digest, which is all a settled one keeps."""
    rows = {w["at"]: w["digest"] for part in (s["work"], s["done"]) for k, w in part.items()
            if w["source"] == source and first <= w["at"] <= last and k == board_input._pos_id(source, w["at"], 0)}
    for at in sorted(rows):
        if rows[at] != inbox.digest(_gap(source, first, at)["data"]):
            return False
        first = at + 1
    return first == last + 1


def _lost(s, source):
    """Whether position N lies in a gap of SOURCE that is outstanding in the inbox S, as a function."""
    gaps = [w["data"]["pos"] for w in s["work"].values() if w["source"] == source and w["data"].get("reason") == "room_gap"]
    return lambda n: any(g["first"] <= n <= (g["last"] or n) for g in gaps)


def _run(s, source, r, owner_seen):
    """(the events of the read R past the position the inbox S holds for SOURCE, as far as they follow on; why the run
    stopped, "" where it came to the end the room named). A run that starts below that position is held to the same rule,
    but for a hole that is a gap already recorded; an event inside an outstanding one stops it."""
    begin, saved, new, at = s["positions"].get(source, 0), (s.get("digests") or {}).get(source), [], None
    lost = _lost(s, source)
    for x in r["seen"]:
        n, e = x
        if n is None and x is not BREAK and _odd_id(s, source, e, owner_seen) is None:
            continue
        if n is None or lost(n) or n == begin and _tail(e) != saved:
            return new, STOPPED
        if n != (min(n, begin + 1) if at is None else at + 1) and (at is None or n > begin + 1 or not _known(s, source, at + 1, n - 1)):
            return new, STOPPED
        at = n
        if n > begin:
            new.append((n, e))
    if r["why"]:
        return new, r["why"]
    at = begin if at is None or at < begin and _known(s, source, at + 1, begin) else at
    return new, "" if r["end"] == at >= begin else STOPPED


def _shown(r):
    """(the events the whole read R shows, by position; LACKS(n), true where it should show one at N and does not: older
    ones stand, so it did not age out)."""
    events = {n: e for n, e in r["seen"] if n is not None}
    low = min(events, default=r["end"])
    return events, lambda n: low < n <= r["end"] and n not in events


def _reset(s, source, reads):
    """Those of READS, two whole ones or none, that show another room than the one read up to the position the inbox S holds
    for SOURCE, or that room from a new start; [] where the two do not show it. The second is among them wherever one is."""
    begin, saved = s["positions"].get(source, 0), (s.get("digests") or {}).get(source)
    if not reads or not begin:
        return []
    shown, lost, said, other = [_shown(r) for r in reads], _lost(s, source), [], False
    again = {n for events, _ in shown for n in events if lost(n)}
    for r, (events, lacks) in zip(reads, shown):
        if begin in events:
            said.append(_tail(events[begin]) != saved)
            other = other or said[-1]
        elif 0 < r["end"] < begin:   # an emptied room's 0 says nothing, for one or against it
            said.append(True)
        else:
            said.append(saved != LOST if lacks(begin) else None)
    if False not in said and (other or None not in said):   # judged first: a room that restarted shows a gap's places again too
        return reads if said[0] else reads[1:]
    split = other or any(lacks(n) for _, lacks in shown for n in again)   # the two disagree about it
    return reads if again and not split else []


def _beyond(one, two, at):
    """(what the whole reads ONE and TWO hold past AT, why it stops short of TWO's end or ""): each event as (n, event) and
    each gap that both show as (its last position, (its first, its last))."""
    (a, a_lacks), (b, b_lacks), out = _shown(one), _shown(two), []
    if two["end"] < at:
        return out, STOPPED
    for n in sorted({*a, *b}) + [two["end"] + 1]:
        if a_lacks(n) or b_lacks(n) or n in a and n in b and _tail(a[n]) != _tail(b[n]):   # the two disagree, below AT too
            return out, STOPPED
        if n <= at:
            continue
        last = min(n - 1, one["end"])
        if last > at:
            out.append((last, (at + 1, last)))
            at = last
        if at < n - 1:   # past ONE's end, where TWO alone shows the rest of the gap
            return out, STOPPED
        if n <= two["end"]:
            out.append((n, b.get(n) or a[n]))
            at = n
    return out, ""


def _odds(s, source, reads, begin, end, owner_seen):
    """(records of the entries with no readable `seq` that READS show and the inbox S lacks, each kept with the first event
    taken after the place it stood; whether one has no such event through END yet)."""
    found = {}
    for r in reads:
        after = None
        for x in reversed(r["seen"]):
            if x[0] is not None:
                after = x[0]
            elif x is not BREAK:
                ident, at = _odd_id(s, source, x[1], owner_seen), end + 1 if after is None else max(after, begin + 1)
                if ident and at <= found.get(ident, (at,))[0]:
                    found[ident] = (at, x[1])
    out = []
    for ident, (at, e) in found.items():
        if at <= end:
            out.append(dict(board_input._unresolved(source, at, -1, "malformed_event", "room", "", _odd_raw(e)), id=ident))
            _dated(out[-1], e if isinstance(e, dict) else {})
    return out, len(out) < len(found)


def _gap(source, first, last):
    """The record of the events FIRST to LAST of SOURCE as lost, or of all from FIRST on where LAST is None."""
    return board_input._unresolved(source, last or first, 0, "room_gap", "room", "", "", {"first": first, "last": last})


def _dated(x, e):
    """The unresolved record X says when its event E came, and from whom: its `raw` may hold the data alone."""
    x["data"].setdefault("viewer", board_input._clean(_viewer(e) or "")[:board_input.NAME_CAP])
    if board_input._norm_at(e.get("at")) > 0:
        x["received_at"] = board_input._norm_at(e.get("at"))


def _records(new, source, owner_seen):
    """What NEW owes, the room's claims stripped: a gap's record, each event's own, or one that keeps it whole."""
    out = []
    for n, e in new:
        if isinstance(e, tuple):
            out.append(_gap(source, *e))
            continue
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
            if x["category"] == "unresolved":
                _dated(x, e)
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
            whole = whole and isinstance(e, dict) and _foreign(e, owner_seen)
        elif e.get("name") == ACTION_EVENT and isinstance(e.get("data"), dict):
            if not board_input._depth_ok(e["data"]):
                whole = whole and _foreign(e, owner_seen)
                continue
            who = _viewer(e)
            row = json.dumps([who or "", _stripped(e["data"])], ensure_ascii=False)
            viewer, data = json.loads(row.encode("utf-8", "replace"))   # half an emoji is JSON, but no UTF-8
            item = {"seq": n, "at": e.get("at"), "from": viewer, "data": data}
            if who is None:
                item["viewer_unread"] = True
            out.append(item)
    return out, whole


def _closed(s, source, at):
    row = s["work"].get(board_input._pos_id(source, at, 0)) or s["done"].get(board_input._pos_id(source, at, 0))
    return row is not None and row["digest"] == inbox.digest(_gap(source, at, None)["data"])


STOOD = 86400   # minimum record age; two earlier drain days must also be recorded, so idle days alone close nothing


def rooms_file(log):
    return Path(log).with_suffix(".rooms.json")


def _rooms(log):
    """What this host knows of its rooms beside its inbox: {"since": when the record began, "days": up to two UTC days with drains,
    "roots": the cache roots that drain into it, "ends": {a room's
    source: [the last event read there before the board moved, its digest]}}. Apart from the inbox, whose strict shape an
    older helm still running here reads too. Unread where it is torn or lost."""
    p = rooms_file(log)
    d = durable.read(p)
    if d is None:
        if durable.stands(p.with_suffix(".initialized")):
            raise durable.Unread("its rooms are gone")
        return {"version": 1, "since": time.time(), "days": [], "roots": [], "ends": {}}
    if not (isinstance(d, dict) and set(d) in ({"version", "since", "roots", "ends"}, {"version", "since", "days", "roots", "ends"})
            and type(d["since"]) in (int, float) and type(d["version"]) is int and d["version"] == 1
            and ("days" not in d or isinstance(d["days"], list) and len(d["days"]) <= 2 and all(type(n) is int and n >= 0 for n in d["days"])
                 and d["days"] == sorted(set(d["days"])))
            and isinstance(d["roots"], list) and all(isinstance(r, str) and r for r in d["roots"]) and isinstance(d["ends"], dict)
            and all(isinstance(e, list) and len(e) == 2 and type(e[0]) is int and e[0] > 0 and inbox._hex64(e[1]) for e in d["ends"].values())):
        raise durable.Unread("its rooms do not read")
    return d if "days" in d else dict(d, since=time.time(), days=[])   # older records prove no drain days; warm up afresh


def _rebind(log, root, s, space):
    """`bound` for the cache ROOT, under the inbox's lock: a room another cache root here is still bound to stays open, and
    a closed one's last event is kept. Where the record or another root's binding does not read or names no room, or the record is younger than STOOD or lacks
    two earlier drain days and may not name every root yet, no room is closed."""
    try:
        known = _rooms(log)
        me, kept = str(Path(root).resolve()), json.dumps(known, sort_keys=True)
        roots = {me}
        for r in known["roots"]:
            try:
                os.stat(r)   # is_dir() hides lookup failures such as ELOOP; only proven absence drops a root
            except (FileNotFoundError, NotADirectoryError):
                continue
            roots.add(r)   # any other lookup error takes the keep-rooms-open fallback below
        roots = sorted(roots)
        held = [binding(r) for r in roots if r != me]
        now = time.time()
        known["since"] = min(known["since"], now)   # a clock set back holds nothing for longer
        # a recorded root had a room: one that stands and names none lost its pin, and which room it holds is not known
        whole = all(ok and room for room, ok in held) and now - known["since"] >= STOOD and (STOOD == 0 or len(known["days"]) >= 2)
        moved = copy.deepcopy(s)   # S itself only once the record is on disk: a room closed without its end is lost to _resume
        bound(moved, space, named={b for b, _ in held} if whole else None, ends=known["ends"])
        known["roots"] = roots
        known["days"] = sorted(set(known["days"]) | {int(now // 86400)})[-2:]   # count today only after judging this pass
        text = json.dumps(known, sort_keys=True)
        if text != kept:   # before the inbox: an end no room was closed at is never read
            durable.write(rooms_file(log), text, rooms_file(log).with_suffix(".initialized"))
        s.clear()
        s.update(moved)
    except (OSError, RuntimeError, durable.Unread):
        bound(s, space, named=None)


def _resume(s, space, r, ends):
    """A room this host comes back to starts a new epoch. Where the read R still shows the last event of the epoch before
    it, unchanged, the new one goes on from there: what was read then is not lost, though it has aged out since."""
    source, at = _place(s, space)
    epoch = board_input._active_cache_source(s["positions"], "room:" + space)[1]
    if at or epoch < 2 or not ends:
        return
    old = "room:" + space if epoch == 2 else "room:%s#%d" % (space, epoch - 1)
    end, digest = ends.get(old) or (0, "")
    if end and s["positions"].get(old) == end + 1 and _closed(s, old, end + 1) \
            and any(n == end and _tail(e) == digest for n, e in r["seen"] if n is not None):
        board_input.take_classified(s, source, 0, end, [], prefix_digest=digest)


def _ends(log):
    try:
        return _rooms(log)["ends"]
    except (OSError, durable.Unread):
        return {}


def _open(s, space):
    """A closed cursor and its settlements are immutable, even when this room is assigned here again."""
    source, at = _place(s, space)
    if _closed(s, source, at):
        source = "room:%s#%d" % (space, board_input._active_cache_source(s["positions"], "room:" + space)[1] + 1)
    if source not in s["positions"]:
        board_input.take_classified(s, source, 0, 0, [])


def bound(s, space, *, named=frozenset(), ends=None):
    """In the inbox S, SPACE is this host's room: known from before the first read, so a pin lost later is no absence. NAMED
    are the rooms other cache roots here are bound to, which stay open, or None where that is not known: then all do. ENDS,
    a dict when given, gets each closed room's last event."""
    _open(s, space)
    # Moving a board leaves an unread tail on its old room. Make that tail an S28 record, never an empty success.
    # Rebinding cannot erase it; a person must check the writer and settle its exact open-ended range.
    for source, at in list(s["positions"].items()) if named is not None else ():
        if not source.startswith("room:") or source.split("#")[0][len("room:"):] in {space, *named}:
            continue
        if source != board_input._active_cache_source(s["positions"], source.split("#")[0])[0]:
            continue
        if _closed(s, source, at):
            continue
        last = (s.get("digests") or {}).get(source)
        if ends is not None and at and last and last != LOST:
            ends[source] = [at, last]
        gap = _gap(source, at + 1, None)
        board_input.take_classified(s, source, at, at + 1, [gap], prefix_digest=LOST)


def look(call, space, s, *, owner_seen=None, deadline=None, pages=PAGES, ends=None):
    """The room read for `take`, nothing written: `read`'s answer with `again`, a second read made only where the first came
    to the end and does not follow on from the inbox S, and `since`, the place S held before both. S is loaded before this call."""
    r = read(call, space, deadline=deadline, pages=pages)
    if ends:
        s = copy.deepcopy(s)
        _resume(s, space, r, ends)
    since = _place(s, space)
    more = not r["why"] and _run(s, since[0], r, owner_seen)[1]
    return dict(r, since=since, again=read(call, space, deadline=deadline, pages=pages) if more else None)


def take(s, space, r, *, owner_seen=None, ends=None):
    """In the inbox S, what R (from `look`) proves past the position saved there, with everything it owes. Judged here,
    against the inbox as it is replaced: a pass that saved meanwhile leaves the first read's own run alone, since two reads
    made before that save prove no loss past it, and one that found a reset leaves nothing of them. `why` is one fixed reason, or "" where the read came to the room's end and
    all on the way is taken or recorded as lost. `whole` is True where an action that `retained` lacks is gone from the room:
    never where the run stopped, since one bad answer can leave an event out. An action whose data is no object has no id:
    it is unresolved work, not in `retained`, and does not make this False."""
    _open(s, space)   # a concurrent binding change may have closed the source after `look`
    _resume(s, space, r, ends)
    source, begin = _place(s, space)
    two, closed, taken, conflicts = r["again"], [], [], []
    both = [r, two] if two and r["since"] == (source, begin) and not two["why"] and two["end"] >= r["end"] else []
    old, reads = r["since"][0] != source, both   # another pass found a reset: R may show the room before it
    room = _reset(s, source, both)
    if room:
        kept = _run(s, source, r, owner_seen)[0]
        last = (kept[-1][0] if kept else begin) + 1
        closed = _records(kept, source, owner_seen) + [_gap(source, last, None)]
        if len(room) == 1:   # the first read knew the old room alone: no later pass shows its entries again
            seen = [x for x in r["seen"] if x[0] is None or x[0] < last] + [(last, None)]
            closed += _odds(s, source, [{"seen": seen}], begin, last, owner_seen)[0]
        taken, conflicts = board_input.take_classified(s, source, begin, last, closed, prefix_digest=LOST)
        source, begin, reads = "room:%s#%d" % (space, board_input._active_cache_source(s["positions"], "room:" + space)[1] + 1), 0, room
        board_input.take_classified(s, source, 0, 0, [])
    elif both and begin not in _shown(r)[0] and (s.get("digests") or {}).get(source) != LOST and _shown(two)[1](begin):
        reads = []   # the second alone shows a reset, and the first no longer had that position: the next pass tells
    new, why = ([], STOPPED) if old else _run(s, source, reads[0] if reads else r, owner_seen)
    if len(reads) == 2:
        more, why = _beyond(*reads, new[-1][0] if new else begin)
        new += more
    end, records = new[-1][0] if new else begin, _records(new, source, owner_seen)
    odd, left = _odds(s, source, reads, begin, end, owner_seen)
    records += odd
    if new:
        digest = LOST if isinstance(new[-1][1], tuple) else _tail(new[-1][1])
        fresh, twice = board_input.take_classified(s, source, begin, end, records, prefix_digest=digest)
        taken, conflicts = taken + fresh, conflicts + twice
    retained, whole = _retained(r["seen"] + (two["seen"] if two else []), owner_seen)
    if two:
        retained.sort(key=lambda x: x["seq"])
    why = why or (STOPPED if left else "")
    return {"source": source, "start": begin, "end": end, "records": closed + records, "retained": retained, "taken": taken,
            "conflicts": conflicts, "whole": whole and not why, "why": why}


def take_room(log, root, client, *, owner_seen=None, deadline=None, pages=PAGES):
    """Read the room this host is bound to, twice where the first read does not follow on, and save what that proves in the
    inbox beside LOG. CLIENT() is an MCP client, or None where there is none. `ok` is True only where the pass came to the
    room's end and no gap of this room is outstanding, or where the host is proved to have no room (`absent`); else
    `blocked` holds fixed reasons, GAP last. `read_to_end` is `take`'s `whole`, a gap outstanding or not. After a retried
    write `records`, `taken` and `conflicts` may be empty for what `inbox` holds, and `blocked` may say STOPPED with
    `read_to_end` False over a loss just saved: a handler of its own state reads `retained`."""
    out = {"ok": False, "blocked": [], "absent": False, "read_to_end": False, "reached_end": False, "source": None,
           "start": 0, "end": 0, "records": [], "retained": [], "taken": [], "conflicts": [], "unresolved": [], "inbox": None}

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
            return dict(out, ok=True, absent=True, read_to_end=True, reached_end=True, unresolved=owed(state), inbox=state)
        state = replaced(lambda s: _rebind(log, root, s, space))
        ends = _ends(log)
        try:
            mcp = client()
        except Exception:   # cq: broad-except keel's client speaks to the server as it is made
            mcp = None
        if mcp is None:
            return fail("board room client missing")
        r, got = look(mcp.call, space, state, owner_seen=owner_seen, deadline=deadline, pages=pages, ends=ends), {}

        def apply_room(s):
            got.update(take(s, space, r, owner_seen=owner_seen, ends=ends))
            inbox.mark_taken(s, got.get("taken") or ())
        state = replaced(apply_room)
    except RecursionError:   # an event nested past what this Python can write: raised in the change, before any write
        return fail(UNREAD)
    except inbox.Uncertain:
        return fail("inbox write uncertain")
    except inbox.Refused:
        return fail("inbox update refused")
    except inbox.Unread:
        return fail("inbox unread")
    why, whole = got.pop("why"), got.pop("whole")
    blocked = [why] if why else []
    if any(w["data"].get("reason") == "room_gap" and w["source"].split("#")[0] == "room:" + space for w in state["work"].values()):
        blocked.append(GAP)
    return dict(out, ok=not blocked, blocked=blocked, read_to_end=whole, reached_end=not why, unresolved=owed(state), inbox=state, **got)

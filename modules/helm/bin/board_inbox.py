"""The board's durable inbox (idea-start S3): the input a drain took in and still owes, and how far each source was read,
replaced together in one file beside the persistent action log. board_drain.py feeds it from helm_render's drain (S25).

    {"version": 1, "revision": n, "positions": {source: n},
     "work": {id: {"source", "at", "digest", "data"}}, "done": {id: {"source", "at", "digest", "outcome", "ended"}}}

`cutover`, beside them, holds the ids drained before this host had an inbox and when each was drained (0: not known), frozen
by the first write. A row in `work` may say `narrowed`, the writer's word for it, and `cutover`, that its id is one of those.

A row a person settled (S28, board_settle.py) also says `by` whom, `why`, and the `range` it covers: [first, last], the
last None where a gap has no known end.

A position never passes input that is not in `work` or `done` of the same replacement. Work stays until it is settled,
however old. Settled, it loses its words and keeps its id and digest for good, so a replay is known. A file that does
not read stops every caller and is left as it stands."""
import contextlib
import copy
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re

import durable

VERSION = 1
HAND = ("by", "why", "range")   # what a row settled by a person holds besides, all three or none
DEPTH = 20   # levels of nesting an input may have: copying a row must work from any caller, however deep it stands


class InboxError(Exception):
    """Fixed words, safe to print: no path, id or word of the input."""


class Unread(InboxError):
    """The inbox is torn, lost or cannot be locked."""


class Refused(InboxError):
    """This change does not fit the inbox; nothing was written."""


class Uncertain(InboxError):
    """The write failed part-way: the old inbox stands or the new one. `replace(log, lambda s: None)` confirms which."""


def actions_log():
    """The persistent action log on this host, which the inbox stands beside."""
    if os.environ.get("HELM_ACTIONS_FILE"):
        return Path(os.environ["HELM_ACTIONS_FILE"])
    base = Path(os.environ.get("HELM_STATE_DIR") or (Path(os.environ.get("HOME") or Path.home()) / ".local/state/helm"))
    return base / "actions.jsonl"


def path(log):
    return Path(log).with_suffix(".inbox.json")


def initialized(log):
    return Path(log).with_suffix(".inbox.initialized")


def digest(data):
    """What binds an id to its input: the canonical JSON's hash. Data JSON cannot hold (a NaN, a set) or nested past DEPTH
    is Refused. A backlog answer's `at` is left out: the page sends every waiting answer again with its next Save, under
    that Save's time, and the same words under the same id are the same answer."""
    if isinstance(data, dict) and data.get("type") == "backlog":
        data = {k: v for k, v in data.items() if k != "at"}
    try:
        text = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError) as e:
        raise Refused("board inbox: this input is no JSON object; nothing written") from e
    level = [data]
    for _ in range(DEPTH):   # each round: the lists and objects one level further in
        level = [c for v in level for c in (v.values() if isinstance(v, dict) else v) if isinstance(c, (dict, list, tuple))]
    if level:
        raise Refused("board inbox: this input is nested too deep; nothing written")
    return hashlib.sha256(text.encode()).hexdigest()


def _name(v):
    return isinstance(v, str) and 0 < len(v) <= 300 and v.isprintable()


def _place(v):
    return type(v) is int and v >= 0


def _hex64(v):
    return isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) is not None


def _recv_ok(v):
    return type(v) in (int, float) and math.isfinite(v) and v > 0


def _row(row, positions, own, opt=()):
    keys = set(row)
    req = {"source", "at", "digest"} | own
    return (req <= keys <= req | set(opt) and row["source"] in positions
            and _place(row["at"]) and 0 < row["at"] <= positions[row["source"]]
            and _hex64(row["digest"])
            and ("received_at" not in row or _recv_ok(row["received_at"]))
            and ("narrowed" not in row or _name(row["narrowed"]))
            and ("cutover" not in row or row["cutover"] is True))


def _hand(d):
    """Whether D says whole who settled it, why and for which positions, its own being the last of them; or none of it."""
    if not set(HAND) & set(d):
        return True
    first, last = d["range"] if isinstance(d["range"], list) and len(d["range"]) == 2 else (0, 0)
    return (_name(d["by"]) and _name(d["why"]) and _place(first) and first > 0
            and (d["at"] == first if last is None else _place(last) and first <= last == d["at"]))


def check(s):
    """The whole inbox, judged alike as it is read and before it is written: one bad row stops every caller."""
    try:
        digests = s.get("digests")
        digests_ok = (digests is None if "digests" not in s else isinstance(digests, dict)
                      and all(k in s["positions"] and _hex64(v) for k, v in digests.items()))
        cut = s.get("cutover")
        cut_ok = (cut is None if "cutover" not in s else isinstance(cut, dict)
                  and all(_name(x) and (at == 0 or _recv_ok(at)) for x, at in cut.items()))
        ok = ({"version", "revision", "positions", "work", "done"} <= set(s) <= {"version", "revision", "positions", "work", "done", "digests", "cutover"}
              and type(s["version"]) is int and s["version"] == VERSION and _place(s["revision"]) and s["revision"] > 0
              and all(isinstance(s[k], dict) and all(map(_name, s[k])) for k in ("positions", "work", "done"))
              and all(map(_place, s["positions"].values())) and digests_ok and cut_ok and not set(s["work"]) & set(s["done"])
              and all(_row(w, s["positions"], {"data"}, ("received_at", "narrowed", "cutover")) and isinstance(w["data"], dict) and w["digest"] == digest(w["data"])
                      for w in s["work"].values())
              and all(_row(d, s["positions"], {"outcome", "ended"}, HAND) and _name(d["outcome"]) and _hand(d)
                      and type(d["ended"]) in (int, float) and d["ended"] >= 0 for d in s["done"].values()))
    except (TypeError, KeyError, AttributeError, Refused):   # a field of another shape
        ok = False
    if not ok:
        raise Unread("board inbox: a field is unreadable; the file is left as it is")
    return s


def load(log):
    """The inbox as it stands, whole; an empty one on a host that never had one. Needs no lock to read."""
    try:
        had = durable.stands(initialized(log))   # before the file: a first save may land between the two looks
        s = durable.read(path(log))
    except durable.Unread as e:
        raise Unread("board inbox: the file is torn; it is left as it is") from e
    if s is None:
        if had:
            raise Unread("board inbox: gone from a host that had one; restore it")
        return {"version": VERSION, "revision": 0, "positions": {}, "work": {}, "done": {}}
    return check(s)


@contextlib.contextmanager
def locked(log):
    """One writer at a time over every cache root: the lock stands beside the log they share, and is never removed."""
    p = Path(log).with_suffix(".inbox.lock")
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        f = p.open("a")
    except OSError as e:
        raise Unread("board inbox: its lock does not open") from e
    with f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX)
        except OSError as e:
            raise Unread("board inbox: its lock was not taken") from e
        yield


def _kept(old, new):
    """Whether NEW holds all OLD must keep: each position at least as far, each id under its digest, each settled row."""
    ids = dict(new["work"], **new["done"])
    old_d, new_d = old.get("digests") or {}, new.get("digests") or {}
    return (all(new["positions"].get(k, -1) >= v for k, v in old["positions"].items())
            and all(k in new_d and (new["positions"][k] > old["positions"][k] or new_d[k] == v) for k, v in old_d.items())
            and (old["revision"] == 0 or new.get("cutover") == old.get("cutover"))
            and all(new["done"].get(k) == v for k, v in old["done"].items())
            and all(k in ids and all(ids[k][f] == w[f] for f in ("source", "at", "digest"))
                    and (w.get("narrowed") is None or k in new["done"] or new["work"][k].get("narrowed") == w["narrowed"])
                    and (not w.get("cutover") or k in new["done"] or new["work"][k].get("cutover") is True)
                    for k, w in old["work"].items()))


@contextlib.contextmanager
def _unsure():
    try:
        yield
    except OSError as e:
        raise Uncertain("board inbox: not known to be saved; read it again before a retry") from e


def replace(log, change):
    """Hand CHANGE a copy of the inbox to edit (take, settle), under the lock, and put the result back whole. Returns what
    then stands on disk. A CHANGE that raises, or that would lose work or go back, writes nothing."""
    with locked(log):
        old = load(log)
        if old["revision"]:   # the last write may have failed after its rename: settled before anything rests on it
            with _unsure():
                durable.confirm(path(log), initialized(log))
        new = copy.deepcopy(old)
        change(new)
        if new == old:
            return old
        new["revision"] = old["revision"] + 1
        try:
            text = json.dumps(new, sort_keys=True, allow_nan=False) + "\n"
            new = check(durable.parse(text))   # as a reader will meet it
            fits = _kept(old, new)
        except (TypeError, ValueError, KeyError, RecursionError, durable.Unread, Unread):
            fits = False
        if not fits:
            raise Refused("board inbox: this change loses work or does not read back; nothing written")
        with _unsure():
            for left in path(log).parent.glob(".%s.*" % path(log).name):   # a killed write's, with words in it
                left.unlink()
            durable.write(path(log), text, initialized(log))
        return new


def take(s, source, start, end, items, prefix_digest=None):
    """In S, SOURCE read on from START through END, with ITEMS ({"id", "at", "data"}) the work found there. All or none:
    START must be where the last read ended, 0 for a source not read before. Returns the ids that are new. An id known
    under the same data is a replay, and the first one's stands; under other data it is Refused, and the caller keys that input by its place.
    Optional PREFIX_DIGEST binds the bytes read through END against silent truncation or rewrite."""
    if not _name(source) or not _place(start) or not _place(end) or end < start or s["positions"].get(source, 0) != start:
        raise Refused("board inbox: this read does not follow on from the last one; nothing written")
    digests = s.get("digests") or {}
    if prefix_digest is not None:
        if not _hex64(prefix_digest):
            raise Refused("board inbox: this prefix digest is invalid; nothing written")
        if end == start and source in digests and digests[source] != prefix_digest:
            raise Refused("board inbox: this prefix digest disagrees with the saved one; nothing written")
    elif source in digests and end > start:
        raise Refused("board inbox: advancing a digested source requires its new prefix digest; nothing written")
    new, earlier = {}, {}
    for i in items:
        ident, at, data = (i.get(k) for k in ("id", "at", "data"))
        if not _name(ident) or not isinstance(data, dict) or not _place(at) or not start < at <= end:
            raise Refused("board inbox: an input lies outside this read or lacks an id or data; nothing written")
        rv = i.get("received_at")
        if rv is not None and not _recv_ok(rv):
            raise Refused("board inbox: an input has an invalid arrival time; nothing written")
        row = {"source": source, "at": at, "digest": digest(data), "data": data}
        if rv is not None:
            row["received_at"] = rv
        known = new.get(ident) or s["work"].get(ident) or s["done"].get(ident)
        if known is None:
            new[ident] = row
        elif known["digest"] != row["digest"]:
            raise Refused("board inbox: an id stands with other input; nothing written")
        elif rv is not None and (ident in new or ident in s["work"]):
            if ident in new:
                cur_rv = new[ident].get("received_at")
                if cur_rv is None or rv < cur_rv:
                    new[ident]["received_at"] = rv
            else:
                cur_rv = earlier.get(ident, s["work"][ident].get("received_at"))
                if cur_rv is None or rv < cur_rv:
                    earlier[ident] = rv
    s["work"].update(copy.deepcopy(new))
    for ident, rv in earlier.items():
        s["work"][ident]["received_at"] = rv
    s["positions"][source] = end
    if prefix_digest is not None:
        s.setdefault("digests", {})[source] = prefix_digest
    return list(new)


def set_cutover(s, ids):
    """In S (at revision 0 only), record IDS, {id: when it was drained before the upgrade}, once: backlog work taken in later
    under one of them is marked cutover=True. Immutable once revision > 0."""
    if s["revision"] != 0:
        raise Refused("board inbox: cutover may only be set at revision 0; nothing written")
    clean = {str(x): at if _recv_ok(at) else 0 for x, at in ids.items() if _name(str(x))}
    if clean:
        s["cutover"] = clean
    return bool(clean)


def mark_taken(s, idents):
    """In S, mark each backlog row of IDENTS whose event is in the frozen list. Whichever read brought it in: a first read
    cut short leaves the rest of the old events to a later one."""
    cut = s.get("cutover") or {}
    for ident in idents if cut else ():
        w = s["work"].get(ident)
        if w and w["data"].get("type") == "backlog" and w["data"]["id"] in cut:
            mark_cutover(s, ident)


def mark_cutover(s, ident):
    """In S, mark pre-upgrade work IDENT as already drained before the inbox existed; dropped on settle."""
    if ident in s["done"]:
        return False
    if ident not in s["work"]:
        raise Refused("board inbox: no such work is outstanding; nothing written")
    if s["work"][ident].get("cutover") is True:
        return False
    s["work"][ident]["cutover"] = True
    return True


def narrow(s, ident, outcome):
    """In S, the work IDENT had its narrowing acknowledged by the writer as OUTCOME; document handling may still be owed.
    False on a replay or settled work; another narrowing outcome for work already narrowed is Refused."""
    if not _name(outcome):
        raise Refused("board inbox: this narrowing outcome is invalid; nothing written")
    if ident in s["done"]:
        return False
    if ident not in s["work"]:
        raise Refused("board inbox: no such work is outstanding; nothing written")
    cur = s["work"][ident].get("narrowed")
    if cur is not None:
        if cur == outcome:
            return False
        raise Refused("board inbox: work is already narrowed with another outcome; nothing written")
    s["work"][ident]["narrowed"] = outcome
    return True


def settle(s, ident, outcome, now, hand=None):
    """In S, the work IDENT ended in OUTCOME, a short fixed word: its data goes, its id and digest stay. HAND holds the
    three fields of a row settled by a person. False on a replay, which keeps what the first one said; another outcome for
    settled work is Refused."""
    if ident in s["done"] and s["done"][ident]["outcome"] == outcome:
        return False
    if ident not in s["work"]:
        raise Refused("board inbox: no such work is outstanding; nothing written")
    row = s["work"].pop(ident)
    row.pop("data")
    row.pop("received_at", None)
    row.pop("narrowed", None)
    row.pop("cutover", None)
    s["done"][ident] = dict(row, outcome=outcome, ended=now, **(hand or {}))
    return True

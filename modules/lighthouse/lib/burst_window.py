"""burst_window — what each billing account's CI VMs cost since a time, and the time nothing proves
(docs/spend-guard-s2-redo-2026-12-22.md, S2). Pure: the ledger's rows, the state's pending ones and the VMs' describes
go in, no file is read or written. burst_decode checks a saved track with it; no command folds yet. A VM is
its `where` (project/zone/instance), never its name: a rename keeps its history, a replacement starts its own. Times are epoch seconds.

fold() answers the next track, for the caller to save each tick: {at, ledger, vms}.
  ledger   {rows, usd, last}: how far the ledger reached. One that no longer begins with those rows has lost some
  vms      {where: {from, to, seen, open, rate, listed}}. `from` to `to` is settled: every moment is proved down, in a
           ledger row, or in `open`, the stretches it ran or may have run that no ledger row holds yet. A pending row
           takes nothing off `open`, so one that never lands comes back as uncovered. `from`, `to` and `seen` (up, off
           or absent at `to`) are null until a describe reads. STOPPING, SUSPENDED or no reading settles nothing, but
           after `to` the first two prove a run, so `seen` turns up. `rate` is the highest reviewed hourly rate given,
           `listed` false once the burst config lets go a VM just read
A describe proves the latest run at most, so a new VM's time before it is unproved, back to whatever a window asks.
One allowance: up to rule.GAP is taken as down between two ABSENT reads, and from a VM's last read, down, to its leaving
the config.

window() answers {"why", "accounts": {X: ...}}:
  usd            the rows' share of X's window, committed and pending, a row in both once
  uncovered      [[where, since, until]] that no row holds, and uncovered_usd, that time at `rate`: never in `usd`
  settled        until when X's VMs are all settled, None where one was never read: a credit basis rolls no further
  why            (code, private detail). With any, here or shared, both amounts are None: unknown, never a zero"""
import math

import burst as rule
import burst_policy

SLIVER = 0.1   # s: a row's `seconds` is rounded to a tenth and its `usd` is not, so a gap this short holds no money


def _join(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + SLIVER:
            out[-1][1] = max(out[-1][1], b)
        elif b > a:
            out.append([a, b])
    return out


def _less(spans, paid):
    """SPANS joined, without what PAID (joined) covers."""
    out = []
    for a, b in _join(spans):
        for lo, hi in paid:
            if hi > a and lo < b:
                out.append([a, lo])
                a = hi
        out.append([a, b])
    return [[a, b] for a, b in out if b - a > SLIVER]


def _place(r):
    return r["where"] if burst_policy._where(r.get("where")) else None


def _timed(r):
    return rule.number(r.get("from")) and rule.number(r.get("seconds")) and r["seconds"] > 0


def _paid(rows, places=None):
    by = {}
    for r, w in zip(rows, places if places is not None else (_place(x) for x in rows)):
        if w and _timed(r):
            by.setdefault(w, []).append((r["from"], r["from"] + r["seconds"]))
    return {w: _join(spans) for w, spans in by.items()}


def _sound(rows, need=("at", "usd")):
    return isinstance(rows, list) and all(
        isinstance(r, dict) and all(rule.number(r.get(k)) and r[k] >= 0 for k in need) for r in rows)


def _extent(rows):
    return {"rows": len(rows), "usd": math.fsum(r["usd"] for r in rows), "last": rows[-1] if rows else None}


def _extends(ledger, rows):
    return len(rows) >= ledger["rows"] and _extent(rows[:ledger["rows"]]) == ledger


def readable(track):
    """Whether TRACK is one fold() wrote."""
    def pair(s):
        return isinstance(s, list) and len(s) == 2 and all(map(rule.number, s)) and s[0] <= s[1]

    ext, vms = (track.get("ledger"), track.get("vms")) if isinstance(track, dict) else (None, None)
    return (isinstance(ext, dict) and set(ext) == {"rows", "usd", "last"} and rule.whole(ext["rows"])
            and ext["rows"] >= 0 and rule.number(track.get("at")) and isinstance(vms, dict) and all(
                burst_policy._where(w) and isinstance(e, dict)
                and set(e) == {"from", "to", "seen", "open", "rate", "listed"} and isinstance(e["listed"], bool)
                and (e["rate"] is None or rule.number(e["rate"]) and e["rate"] > 0)
                and isinstance(e["open"], list) and all(map(pair, e["open"]))
                and (e["from"] is e["to"] is e["seen"] is None
                     or e["seen"] in ("up", "off", "absent") and pair([e["from"], e["to"]])) for w, e in vms.items()))


def _read(e, st, now):
    """(from, seen, [the span it ran or may have run in]) up to NOW, or None where the describe ST settles nothing."""
    status = st.get("status") if isinstance(st, dict) else None
    seen = ("up" if status in rule.UP + rule.WAKING else "off" if status in rule.SLEEP
            else "absent" if status == rule.ABSENT else None)
    if seen is None:
        return None
    start, stop = (min(st[k], now) if rule.number(st.get(k)) else None for k in ("last_start", "last_stop"))
    ended = seen == "off" and stop is not None and (start is None or start <= stop)
    since = e["to"]
    if since is None:   # the first describe that reads: its latest run is all it proves
        if start is None:
            return stop if ended else now, seen, []
        return start, seen, [[start, stop if ended else now]]
    fresh = start is not None and start > since
    # Its one run since: down at `since`, no stop after it. With no stop at all this is another instance in its place.
    begin = start if fresh and e["seen"] == "off" and stop is not None and stop <= since else since
    if ended and stop > since:
        return e["from"], seen, [[begin, stop]]
    ran = fresh or "up" in (seen, e["seen"]) or seen == "absent" and (e["seen"] == "off" or now - since > rule.GAP)
    return e["from"], seen, [[begin, now]] if ran else []


def fold(track, vms, statuses, rows, now, rates):
    """The track after this tick. VMS is the burst config's list, ROWS the ledger's as read before this tick's own are
    appended (each None where it does not read), RATES {where: reviewed usd_per_hour}. TRACK is None at adoption alone,
    which waits for a config that reads. One that does not read, or that the clock is behind, comes back as it was, and
    window() says why."""
    if track is None and vms is None or track is not None and not (readable(track) and now >= track["at"]):
        return track
    old, rows = track or {"ledger": _extent([]), "vms": {}}, rows if _sound(rows) else []
    paid, statuses = _paid(rows), rule.canonical(statuses) or {}
    listed = {rule.where(vm): statuses.get(vm["name"]) for vm in vms or ()}
    out = {w: {"from": None, "to": None, "seen": None, "open": [], "rate": None} for w in listed}
    for w, e in {**out, **old["vms"]}.items():
        got = _read(e, listed.get(w), now)
        since, seen, ran = got or (e["from"], e["seen"], [])
        if not got and e["to"] is not None and (listed.get(w) or {}).get("status"):
            seen = "up"   # STOPPING or SUSPENDED: it ran since, so let go now it is not down
        # Let go is done only for a VM read within GAP: hours nobody read, or no tick ran, stay reserved. A lower rate
        # frees none of them.
        out[w] = {"from": since, "to": now if got else e["to"], "seen": seen,
                  "open": _less(e["open"] + ran, paid.get(w, [])),
                  "rate": max(rates.get(w) or 0, e["rate"] or 0) or None,
                  "listed": w in listed or e["listed"] and (
                      vms is None or e["to"] is None or now - e["to"] > rule.GAP)}
    return {"at": now, "ledger": _extent(rows) if _extends(old["ledger"], rows) else old["ledger"], "vms": out}


def forget(track, where):
    """TRACK without the machine WHERE, for the attended reconciliation alone and only once the burst config no longer
    lists it: a mistyped entry, which no describe answers for, or a retired machine whose unproved time the provider's
    bill has settled. One still listed comes back at the next fold as new, all before its latest run unproved."""
    return dict(track, vms={w: e for w, e in track["vms"].items() if w != where})


def _share(r, lo, hi):
    """The part of R inside the window, 0 to 1. A row with no interval is whole where it was written."""
    if _timed(r):
        return max(0.0, min(hi, r["from"] + r["seconds"]) - max(lo, r["from"])) / r["seconds"]
    return float(lo <= r["at"] <= hi)


def _waiting(rows, pending):
    """The portions of the pending rows that no ledger row holds, matched by `where` (by name for a row without one)."""
    first = min((r["from"] for r in pending), default=0)
    near = [r for r in rows if pending and _timed(r) and r["from"] + r["seconds"] > first]
    return rule.uncommitted(*([dict(r, vm=_place(r) or r.get("vm")) for r in some] for some in (pending, near)))


def _account(alias, lo, hi, rows, places, paid, track, projects, skip):
    why, usd, held, uncovered, settled = set(), [], [], [], [track["at"]]
    for r, w in zip(rows, places):
        share = _share(r, lo, min(hi, skip.get(w, hi)))
        owner = projects.get(w.split("/")[0]) if share and w else None
        if share and owner is None:   # refused, never dropped: it may be this account's
            why.add(("row-unmapped", "a row of %s: no account has its project" % w) if w else
                    ("row-nameless", "a row of %s names no project/zone/instance" % r.get("vm")))
        elif share and owner == alias:
            usd.append(r["usd"] * share)
    for w, e in sorted(track["vms"].items()):
        owner = projects.get(w.split("/")[0])
        if owner not in (alias, None):
            continue
        live = e["listed"] or e["seen"] == "up"   # let go while up, it bills on unseen; let go down, it is done
        end = min(hi, skip.get(w, hi))
        spans = [[lo, hi]] if e["to"] is None else e["open"] + [[lo, e["from"]]] + ([[e["to"], end]] if live else [])
        spans = _less([[max(a, lo), min(b, end)] for a, b in spans if b > lo and a < end], paid.get(w, []))
        if spans and owner is None:
            why.add(("vm-unmapped", "%s: no account has its project" % w))
        elif spans and e["rate"] is None:
            why.add(("rate-missing", "%s: unproved time and no reviewed rate" % w))
        if owner:
            settled += [e["to"]] if live and w not in skip else []   # counted elsewhere, no describe settles it
            uncovered += [[w, a, b] for a, b in spans]
            held += [(b - a) / 3600.0 * (e["rate"] or 0) for a, b in spans]
    return {"why": sorted(why), "usd": None if why else math.fsum(usd), "uncovered": uncovered,
            "uncovered_usd": None if why else math.fsum(held), "settled": None if None in settled else min(settled)}


def window(track, rows, pending, projects, windows, now, skip=None):
    """What each account of WINDOWS, {X: (since, until)} with None for now, spent there. ROWS is the ledger (None where
    it does not read), PENDING the state's `uncommitted`, PROJECTS the `projects` of burst_policy.read(), SKIP
    {where: since when its cost is counted elsewhere}: the recorded yard's."""
    why, skip = [], skip or {}
    if not readable(track):
        why.append(("track-unread", "no track is kept, or it does not read"))
    elif now < track["at"]:
        why.append(("clock-back", "the clock is behind the last tick"))
    if not _sound(rows) or not _sound(pending, ("at", "usd", "from", "seconds")):
        why.append(("ledger-unread", "the ledger or the pending rows do not read"))
    elif not why and not _extends(track["ledger"], rows):
        why.append(("ledger-short", "the ledger no longer begins with the %d rows it held" % track["ledger"]["rows"]))
    rows = [] if why else rows + _waiting(rows, pending)
    places = [_place(r) for r in rows]
    paid, out = _paid(rows, places), {}
    for alias, (lo, hi) in windows.items():
        hi = now if hi is None else hi
        bad = not (rule.number(lo) and rule.number(hi) and lo <= hi <= now)
        out[alias] = _account(alias, lo, hi, rows, places, paid, track, projects, skip) if not (why or bad) else {
            "why": [("window-unread", "no credit reading to count from, or a time past now")] if bad else [],
            "usd": None, "uncovered": [], "uncovered_usd": None, "settled": None}
    return {"why": why, "accounts": out}

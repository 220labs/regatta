"""burst_bill — a guarded tick's bill and its track, once for each machine
(docs/spend-guard-s2-redo-2026-12-22.md, S15). Pure: nothing is read or written, and no command calls it yet, but for
check(), by which burst_guard.load() judges a state.

Under the spend guard the bill knows a VM by its `where` (project/zone/instance), so a rename or a swap moves no money
and a machine that takes over a name starts its own. The tick calls, in this order:

    away = detached(bill, track, cfg, last_cfg, pending)    # what burst.json let go of and nothing has settled
    ...                                                     # describe cfg's VMs and these, each with its own login
    charge(state, track, cfg, away, statuses, ledger, asked_at, now, prices, rates(policy), pending=pending)

and saves the three parts it answers in one write, before the append. The saved bill is burst's own, but for its keys:
  running, first, off, unbilled, owed, sizes   by `where`
  where    {name: where} from before the guard, never changed under it: whose a ledger row with no `where` is
  away     {where: vm} of the detached machines, their config entry kept until they are proved down, nothing owed
  up       the machines whose last answer was not down, by `where`: what the track missed while burst.json did not read
  rearmed  the time of a re-arm with no tick after it yet
A row says both: `where` whose the time is, `vm` the name it goes by now. A row once written is never relabelled."""
import copy

import burst as rule
import burst_policy
import burst_window

KEYS = ("running", "first", "off", "unbilled", "owed", "sizes", "up")
LISTS = ("running", "first", "up")
OPEN = ("running", "unbilled", "owed")   # the time of a machine in one of these is still to be billed


def _rekey(bill, to, places, why):
    out = copy.deepcopy(bill)
    for key in KEYS:
        if key not in out:
            continue
        stray = [x for x in out[key] if x not in to]
        if stray:
            raise ValueError("the bill's %s holds %s, which %s" % (key, ", ".join(sorted(stray)), why))
        out[key] = [to[x] for x in out[key]] if isinstance(out[key], list) else {to[x]: v for x, v in out[key].items()}
    return dict(out, where=dict(places))


def by_where(bill, places, earlier=None):
    """BILL, kept by name, by `where`: for the attended adoption. PLACES is its own `where`, {name: where}. EARLIER, alike,
    is of names that stand in old ledger rows and no longer in it, as a person proved them."""
    return _rekey(bill, places, dict(earlier or {}, **places), "no tick has billed") if bill else bill


def by_name(bill, places, journal):
    """BILL, kept by `where`, under the names of PLACES, {name: where}: for the attended way back from the guard. ValueError
    while a machine with no name there still has time to bill, a row waits in JOURNAL, the state's `uncommitted`, a time
    waits for its price, no tick has billed a machine yet or followed a re-arm, or one has time open from before the last
    tick, unread or stopping at it and not billed as running up to it: by name alone the rows of a machine that had or took
    over that name would cancel it. An answer is no proof that all are down."""
    if journal:
        raise ValueError("%d rows are not in the ledger yet" % len(journal))
    if not bill:
        return bill
    if bill.get("owed"):
        raise ValueError("%s: time with no price yet" % ", ".join(sorted(bill["owed"])))
    if "rearmed" in bill:
        raise ValueError("no tick since the re-arm, which alone knows who was up then: let one run first")
    names = {w: n for n, w in places.items()}
    new = sorted(n for n, w in places.items() if not any(w in bill.get(key, ()) for key in ("running", "off", "unbilled")))
    if new:
        raise ValueError("%s: no tick has billed it yet: let one run, or take the yard's out of the config" % ", ".join(new))
    late = sorted(w for w, t in bill.get("off", {}).items() if w in names and t < bill["at"])
    if late:
        raise ValueError("%s: not read down at the last tick, so time from before it is still to bill" % ", ".join(late))
    out = {k: v for k, v in bill.items() if k not in ("away", "up")}
    for key in ("first", "off", "sizes"):   # of a machine that is settled and gone these say nothing more
        if key in out:
            out[key] = ([w for w in out[key] if w in names] if isinstance(out[key], list)
                        else {w: v for w, v in out[key].items() if w in names})
    if bill.get("away"):
        raise ValueError("%s: not settled, and no longer in the config" % ", ".join(sorted(bill["away"])))
    return _rekey(out, names, places, "has time to bill and no name in the config")


def check(bill):
    """ValueError where BILL is not one charge() can go on from: money would be lost in silence."""
    if not isinstance(bill, dict):
        raise ValueError("the bill is no object")
    if not rule.number(bill.get("at")):
        raise ValueError("the bill has no time of its last tick")
    if not isinstance(bill.get("where"), dict) or not all(burst_policy._where(w) for w in bill["where"].values()):
        raise ValueError("the bill's where does not read")
    for key in KEYS:
        held = bill.get(key, [])
        if not isinstance(held, list if key in LISTS else dict) and key in bill:
            raise ValueError("the bill's %s does not read" % key)
        if not all(burst_policy._where(w) for w in held):
            raise ValueError("the bill's %s is not kept by where" % key)
    for w, span in bill.get("owed", {}).items():
        if not (isinstance(span, list) and len(span) == 2 and all(map(rule.number, span)) and span[0] < span[1]):
            raise ValueError("the bill's owed does not read: %s" % w)
    away = bill.get("away", {})
    if not isinstance(away, dict) or not all(isinstance(vm, dict) and isinstance(vm.get("name"), str)
                                             and burst_policy._where(w) and rule.where(vm) == w for w, vm in away.items()):
        raise ValueError("the bill's away does not read")


def forget(bill, where):
    """BILL without the machine WHERE, beside burst_window.forget() and for the same attended reconciliation alone: one no
    describe will ever answer for, whose time and debt the provider's bill has settled."""
    out = copy.deepcopy(bill)
    for key in KEYS + ("away",):
        if where in out.get(key, ()):
            out[key].remove(where) if isinstance(out[key], list) else out[key].pop(where)
    return out


def rearm(bill, now):
    """BILL as a re-arm at NOW goes on from it. The stretch since the last tick is not one uncertain gap: a machine then up
    is billed whole since that tick once a describe proves the run, as main's rearm_bill does, and one then down or stopping
    for a proved run alone. One gone with no stop time, or let go of and unanswered, is billed from NOW on, but where it
    waits for a price: the gap would join what it owes. The rest the track reserves, outside the monthly
    ledger, even where a later describe proves some of it. A re-arm before the next tick only moves NOW; one after a tick
    that did not read a machine, nor billed it as running, bills its latest run alone, as main's does."""
    out = copy.deepcopy(bill)
    if not rule.number(out.get("at")):
        return out
    off, unbilled, first = out.setdefault("off", {}), out.setdefault("unbilled", {}), out.get("first", [])
    if "rearmed" not in out:
        up = out.get("running", [])
        first = first + [w for w in off if w not in up and w not in first]
        off.update(dict.fromkeys(up, out["at"]))
        unbilled.update(dict.fromkeys(up, now))
        for w in out.get("owed", ()):
            unbilled.pop(w, None)
    unbilled.update(dict.fromkeys(unbilled, now))
    return dict(out, running=[], first=first, rearmed=now)


def rates(policy):
    """{where: reviewed usd_per_hour} over both accounts, for fold()."""
    return {w: e["usd_per_hour"] for a in policy.get("accounts", {}).values() for w, e in a["roster"].items()
            if e["usd_per_hour"] is not None}


def _reserving(track):
    """The machines TRACK still reserves time for: not let go of, or last read not down. None where it does not read."""
    return ({w for w, e in track["vms"].items() if e["listed"] or e["seen"] == "up"} if burst_window.readable(track) else None)


def detached(bill, track, cfg, last_cfg=None, pending=None):
    """{where: vm} of the machines CFG does not list whose time is still open, to be described by themselves and handed to
    charge(): time to bill, or to reserve in TRACK, last read not down, or a start on its way (PENDING, {where: vm}). Each
    vm is as LAST_CFG, the bill or its start last had it; one that none has is made up from its place, so its debt stays."""
    bill, old = bill or {}, {rule.where(vm): vm for vm in (last_cfg or {}).get("vms", ())}
    kept, sent = bill.get("away", {}), pending or {}
    open_ = {w for key in (*OPEN, "up") for w in bill.get(key, ())} | set(kept) | set(sent) | (_reserving(track) or set())
    out = {}
    for w in sorted(open_ - {rule.where(vm) for vm in cfg["vms"]}):
        project, zone, instance = w.split("/")
        out[w] = copy.deepcopy(old.get(w) or kept.get(w) or sent.get(w) or {
            "name": instance, "project": project, "zone": zone, "instance": instance})
    return out


def uncommitted(rows, ledger, bound):
    """The portions of ROWS that no LEDGER row, and none before them in ROWS, holds for the same machine, but for the
    slivers a row's rounding leaves. BOUND is the bill's `where`: a row with no `where` is of the machine its name was
    then, never of the one that has it now."""
    def owner(r):
        return burst_window._place(r) or bound.get(r["vm"]) or (r["vm"],)

    paid, out = {owner(r): [] for r in rows}, []
    for r in ledger or () if rows else ():
        w = owner(r) if burst_window._timed(r) else None
        if w in paid:
            paid[w].append(dict(r, vm=w))
    for r in rows:
        w = owner(r)
        left = rule.uncommitted([dict(r, vm=w)], paid[w])
        paid[w] += left
        out += [dict(x, vm=r["vm"]) for x in left
                if x["seconds"] > min(burst_window.SLIVER, 0.9 * r["seconds"])]   # a short run no row holds is no sliver
    return out


def _unanswered(prev, w, cfg, now, prices):
    """A detached machine last read STOPPING that no describe answers for: billed since that run's start as one still up."""
    since = max(prev["unbilled"][w], prev.get("off", {}).get(w, 0))
    one = dict({k: {w: prev[k][w]} for k in ("owed", "sizes") if w in prev.get(k, {})}, at=since, running=[w])
    return rule.bill(one, {}, dict(cfg, vms=[vm for vm in cfg["vms"] if vm["name"] == w]), now, prices=prices)


def charge(state, track, cfg, away, statuses, ledger, asked_at, now, prices, reviewed, listed=True, pending=()):
    """{bill, uncommitted, track} after this tick, for one write before the append. STATE holds the first two as saved.

    CFG is the burst config, or the last good one with LISTED false where burst.json does not read: nothing is let go then.
    AWAY is detached()'s answer. An open machine in neither is dropped here: the caller leaves out the yard's alone.
    STATUSES is {where: describe}, None or missing where it did not answer. LEDGER is every row as read before the append,
    None where it does not read. ASKED_AT is the time just before the describes, NOW that of the bill and of the windows
    after it: a run that began between the two is still ahead of the track. REVIEWED is rates(). PENDING is detached()'s: a
    machine with a start on its way is followed and reserved for, whatever a read from before its boot said."""
    here, pending = {rule.where(vm) for vm in cfg["vms"]}, pending or ()
    away = {w: vm for w, vm in away.items() if w not in here}
    names = {rule.where(vm): vm["name"] for vm in [*cfg["vms"], *away.values()]}
    cfg = dict(cfg, vms=[dict(vm, name=rule.where(vm)) for vm in [*cfg["vms"], *away.values()]])
    statuses = rule.canonical(statuses) or {}
    saved = state.get("bill") or {}
    if rule.number(saved.get("at")):
        check(saved)
    if track is not None and not rule.number(saved.get("at")):
        raise ValueError("a track is kept and no bill that reads: one of them is lost")
    prev = copy.deepcopy(saved) if rule.number(saved.get("at")) else rule.first_bill(cfg, now)
    prev.pop("where", None)
    rule.added_bill(prev, cfg, now)
    silent = [w for w in away if statuses.get(w) is None and w not in prev.get("running", ()) and w in prev.get("unbilled", {})]
    rows, bill = rule.bill(prev, statuses, dict(cfg, vms=[vm for vm in cfg["vms"] if vm["name"] not in silent]), now, prices=prices)
    for w in silent:
        more, one = _unanswered(prev, w, cfg, now, prices)
        rows += more
        bill["running"] += one["running"]
        for key in ("owed", "sizes"):
            if key in one:
                bill.setdefault(key, {}).update(one[key])
    rows = [dict(r, vm=names[r["vm"]], where=r["vm"]) for r in rows]
    bill["where"] = saved.get("where", {})
    was_up = {*saved.get("up", ()), *saved.get("running", ())}
    bill["up"] = [w for w in names if (statuses[w].get("status") not in rule.DOWN if statuses.get(w) else w in was_up)]
    # A detached machine that did not answer is no more listed for the track than for burst.json, so fold()'s own allowance
    # lets go of one it read down a moment ago, unless a start is on its way or it answered otherwise since, while burst.json
    # did not read. One read down now is let go of at once, however late the next tick comes.
    known = track["vms"] if burst_window.readable(track) else {}
    told = [vm for vm in cfg["vms"] if vm["name"] in here or vm["name"] not in known or vm["name"] in pending
            or statuses.get(vm["name"]) or vm["name"] in was_up]
    track = burst_window.fold(track, told if listed else None, statuses, ledger, asked_at, reviewed)
    down = {w for w in away if (statuses.get(w) or {}).get("status") in rule.DOWN and w not in pending}
    if listed and burst_window.readable(track) and track["at"] == asked_at:
        track = dict(track, vms={w: dict(e, listed=e["listed"] and w not in down) for w, e in track["vms"].items()})
    held = _reserving(track)
    bill["away"] = {w: vm for w, vm in away.items() if w in pending or any(w in bill.get(key, ()) for key in (*OPEN, "up"))
                    or (w not in down if held is None else w in held)}
    return {"bill": bill, "uncommitted": uncommitted(state.get("uncommitted", []) + rows, ledger, bill["where"]), "track": track}

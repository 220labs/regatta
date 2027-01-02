"""burst_guard — the live state as the spend guard keeps it: every VM by its `where` (project/zone/instance), never by
its name (docs/spend-guard-s2-redo-2026-12-22.md, S12). Pure: states go in and come out as new ones, no file is read or
written. burst_decode reads each marked state through load(). With no guard, burst goes on keeping its state by name, as it stands.

The rule and the ssh helpers know a VM by its name in burst.json. So a guarded tick turns the saved state into a view by
name once, with load(), and every save of that tick goes back through the same Binding, with save():

    view, binding = load(saved, cfg["vms"])
    ...                                       # the tick reads and changes VIEW by name
    keep(path, save(view, binding))           # each time, the same binding

A renamed VM so keeps its requests, drains and holds, and one that takes over its name starts with none. What belongs to a
machine the config no longer lists stays in `binding.away`, outside the view, and is back in every save: a request sent
to it stays open until someone settles it. A machine listed again, under any name, finds its own entries.

The saved state names its form: `where` at the top level, {name: where} as of that save. A state without it is by name.
`bill`, `uncommitted` and `guard_stops` pass through as they are. The bill is by `where` in the view too, since it holds
machines that have no name now: burst_bill takes it from there, and load() refuses one still kept by name.

A machine rebuilt at the same project, zone and instance cannot be told from the one before it. Before that path is used
again a person settles what the old one left, with forget(), and its ssh pin is verified anew."""
import collections
import copy
import types

import burst as rule
import burst_bill
import burst_policy

# Every field that holds a VM, in the state and in its `rule`. burst_guard_test.py fails on a field of theirs in neither
# list nor its own list of the others: one missed here would be saved by name.
FIELDS = {
    "state": ("requests", "addresses", "address_since", "last_online", "keepalive_attempt", "keeping", "dead", "units",
              "units_unread_since", "drain_unreach_since", "stop_refused", "held_restarts", "drain_refused",
              "drain_failing", "drain_tried", "calloff_waits"),
    "rule": ("power", "started", "draining", "failed_until", "stop_at", "boot_at", "minup_at", "cool_until", "hot_since",
             "calm_since", "unpriced_since", "calloff_failed", "let_down", "expected_stops", "pending_preemptions",
             "held", "retired"),
}
LISTS = frozenset({"keeping", "expected_stops", "pending_preemptions", "held", "retired"})
# What was last read of a VM, no intent and no order: adopt() may drop one that no machine is proved to own.
READINGS = frozenset({"addresses", "address_since", "last_online", "keepalive_attempt", "units", "units_unread_since"})
ALARMS = ("alarms", "alarm_ops", "alarms_due")

# places: {name: where}, read-only. away: {"state": {field: entries}, "rule": {...}} by `where`, the machines not listed.
Binding = collections.namedtuple("Binding", "places away")


def _places(pairs, what):
    """{name: where} of the PAIRS, one machine to a name and one name to a machine, or ValueError."""
    out = {}
    for n, w in pairs:
        if not isinstance(n, str) or not burst_policy._where(w):
            raise ValueError("%s: %r is bound to %r, which is no project/zone/instance" % (what, n, w))
        if n in out or w in out.values():
            raise ValueError("%s: %s or %s is given twice" % (what, n, w))
        out[n] = w
    return out


def _fields(state):
    """(part, its dict, field) of each field there is in STATE that holds VMs."""
    for part, keys in FIELDS.items():
        holder = state if part == "state" else state.get(part, {})
        if not isinstance(holder, dict):
            raise ValueError("the state's %s is no object" % part)
        for key in keys:
            if key not in holder:
                continue
            if not isinstance(holder[key], list if key in LISTS else dict) or not all(isinstance(x, str) for x in holder[key]):
                raise ValueError("the state's %s does not read" % key)
            yield part, holder, key


def _rekey(entries, to):
    """(ENTRIES with each VM that TO knows under its new key, the others as they are)."""
    if isinstance(entries, list):
        return [to[x] for x in entries if x in to], [x for x in entries if x not in to]
    return {to[x]: v for x, v in entries.items() if x in to}, {x: v for x, v in entries.items() if x not in to}


def _settle(state, over):
    """Drop from STATE the alarms ("<trouble>: <name>") of each name that OVER() says so of: the next machine under it sends
    its own."""
    for field in ALARMS:
        if not isinstance(state.get(field, {}), dict):
            raise ValueError("the state's %s does not read" % field)
        for key in [k for k in state.get(field, ()) if over(k.partition(": ")[2])]:
            del state[field][key]


def load(saved, vms):
    """(view, Binding): SAVED, a state by `where`, under the names VMS give now. Where burst.json does not read, VMS are the
    last good config's. ValueError on a state that is by name, holds a VM by name, or on VMS that name a machine twice."""
    if not isinstance(saved, dict) or not isinstance(saved.get("where"), dict):
        raise ValueError("the state is not kept by where")
    if saved.get("bill"):
        burst_bill.check(saved["bill"])
    was = _places(saved["where"].items(), "the state's where")
    now = _places([(vm["name"], rule.where(vm)) for vm in vms], "the config")
    names = {w: n for n, w in now.items()}
    view, away = copy.deepcopy(saved), {part: {} for part in FIELDS}
    del view["where"]
    for part, holder, key in _fields(view):
        holder[key], rest = _rekey(holder[key], names)
        stray = [x for x in rest if not burst_policy._where(x)]
        if stray:
            raise ValueError("the state's %s holds %s by name" % (key, ", ".join(sorted(stray))))
        if rest:
            away[part][key] = rest
    _settle(view, lambda n: was.get(n) != now.get(n))
    return view, Binding(types.MappingProxyType(now), away)


def save(view, binding):
    """VIEW as a state by `where`, the machines away put back. ValueError on a VM that BINDING does not know: saved by name
    it would be the next machine's, and dropped its request or drain would be lost."""
    out = copy.deepcopy(view)
    for _, holder, key in _fields(out):
        holder[key], stray = _rekey(holder[key], binding.places)
        if stray:
            raise ValueError("%s: no machine is bound to %s" % (key, ", ".join(sorted(stray))))
    for part, fields in copy.deepcopy(binding.away).items():
        for key, rest in fields.items():   # the tick may have built its rule state anew, or dropped an empty field
            holder = out if part == "state" else out.setdefault(part, {})
            if key in LISTS:
                holder[key] = holder.get(key, []) + rest
            else:
                holder[key] = dict(rest, **holder.get(key, {}))
    out["where"] = dict(binding.places)
    return out


def adopt(state, inventory, earlier=None):
    """STATE, kept by name under no guard, as its first save by `where`: for the attended adoption alone. INVENTORY is
    {name: where} of the machines the person verified. A name's machine is the one the last tick billed (`bill.where`).
    EARLIER is {name: where} of names this month's ledger rows hold and that tick did not: left out, such a machine listed
    again would have its last run billed twice.

    ValueError where that history proves nothing: the state is guarded already, a binding is given twice, a billed machine
    is not in the inventory, a name is another machine's there, or a VM with no binding still has more than READINGS. A
    machine renamed since the last tick is proved by its `where`. After a removal, one tick without the guard comes first. After
    a replacement or a swap that tick would bill the name's new machine and leave the old one's entries under it, which
    cannot be told apart here: adopt under the old config, before any such tick, and change the names under the guard."""
    if not isinstance(state, dict) or any(k in state for k in ("where", "guard", "guard_stops")):
        raise ValueError("only a state that no guard has kept can be adopted")
    bill = state.get("bill")
    billed = bill.get("where") if isinstance(bill, dict) else None
    bound = _places((billed if isinstance(billed, dict) else {}).items(), "bill.where")
    known = _places(inventory.items(), "the inventory")
    faults = ["the earlier %s: a name billed at the last tick, or no project/zone/instance" % n
              for n, w in sorted((earlier or {}).items()) if n in bound or not burst_policy._where(w)]
    faults += ["%s was %s at the last tick, which the inventory does not list" % (n, w)
              for n, w in sorted(bound.items()) if w not in known.values()]
    faults += ["%s was %s at the last tick and is %s in the inventory" % (n, w, known[n])
               for n, w in sorted(bound.items()) if w in known.values() and known.get(n, w) != w]
    if earlier and not bill:
        faults.append("no bill to keep the earlier names in: let one tick run, then adopt")
    clean = copy.deepcopy(state)
    for _, holder, key in _fields(clean):
        stray = [x for x in holder[key] if x not in bound]
        if stray and key in READINGS:
            holder[key] = {n: v for n, v in holder[key].items() if n in bound}
        elif stray:
            faults.append("%s holds %s, which no tick has billed" % (key, ", ".join(sorted(stray))))
    if faults:
        raise ValueError("; ".join(faults))
    if bill:
        clean["bill"] = burst_bill.by_where(bill, bound, earlier)
    return save(clean, Binding(bound, {}))


def forget(saved, place):
    """SAVED, a state by `where`, without what it holds of the machine PLACE: for the attended settlement alone, once the
    machine is confirmed down for good. Its alarms go too, so one rebuilt there sends its own. Its spending is not here: the
    bill (burst_bill) and the track (burst_window) have a forget() of their own, both owed. ValueError on a state by name or a PLACE that is none."""
    if not isinstance(saved, dict) or not isinstance(saved.get("where"), dict) or not burst_policy._where(place):
        raise ValueError("forget() takes a state kept by where, and a project/zone/instance")
    out = copy.deepcopy(saved)
    _settle(out, lambda n: place in (n, out["where"].get(n)))
    for _, holder, key in _fields(out):
        entries = holder[key]
        holder[key] = ([x for x in entries if x != place] if key in LISTS
                       else {w: v for w, v in entries.items() if w != place})
    if isinstance(out.get("guard_stops"), dict):
        out["guard_stops"].pop(place, None)
    return out

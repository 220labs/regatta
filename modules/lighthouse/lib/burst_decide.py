"""burst_decide — the spend guard's one verdict, for the live tick, `plan`, a dry tick and `status` alike
(docs/spend-guard-s2-redo-2026-12-22.md, S17). Pure: what burst_decode read (SNAP) and burst_evidence.gather() found (EV) go
in, and what to save, to say and to move comes out as proposals. Nothing is read, saved, told or sent here, and neither
input changes, so the same two give the same answer again. No command calls it yet (S20 to S22).

decide() answers:
  mode, faults     SNAP's mode, and the trouble of the snapshot, the policy as a whole and this pass, as (code, private text).
                   The describes', the queue's and the ledger's are told apart: describe-unread, queue-unread, ledger-unread.
                   An account's own is in its `reasons` and `why` in limits alone
  state, journal   the tick's view by name, and the same as burst_guard.save() has it, or None where nothing may be saved
  binding          what every later save of the tick goes through, burst_guard.save(state, binding): never EV's own
  limits, guard    burst_limits.evaluate()'s answer and the Guard over it
  verdict, moves   burst.judge()'s, and its moves in the order a tick sends them, [(verb, name)]. No journal, no move
  said, dead       what live.tell() takes of the open starts, and the VMs marked dead
  reading, ssh     the queue as read, None where it did not, and whether a drain may be stepped over ssh. An unread VM or
                   ledger closes neither; `whole` says too that the queue was read to its end, without which nothing stops
  summary          what the desk may show, codes and figures alone

It starts nothing by itself: a caller journals first, and asks evaluate_once() again right before each admission."""
import copy
import math

import burst as rule
import burst_bill
import burst_decode
import burst_evidence
import burst_guard
import burst_limits
import burst_live as live
import burst_notices
import burst_policy
import burst_window

PUBLIC = ("state", "hold", "reasons", "tripped", "credit_observed_at", "earliest_expiry", "net_observed_at",
          "running_vcpus", "allowed_vcpus", "reviewed_credit_usd", "effective_credit_usd", "runtime_since_usd",
          "allowances_since_usd", "unresolved_usd", "remaining_usd", "usable_usd", "peak_burn_usd_per_hour",
          "continuing_usd", "drain_usd", "stop_usd")


def summary(mode, faults, now, limits=None):
    """The allowlisted figures of LIMITS, and of what does not read its codes alone: no private text, VM or saved entry."""
    out = {"as_of": now, "mode": mode, "faults": sorted({code for code, _ in faults}),
           "region_vcpu_cap": burst_policy.REGION_CAP, "adoption_allowed": burst_decode.ADOPTION_ALLOWED}
    if limits is None:
        return dict(out, state=None, accounts={})
    out.update({k: copy.deepcopy(limits[k]) for k in ("vm_observed_at", "cutover", "freeze_starts", "state", "reasons",
                                                      "net_configured", "month", "legacy_bridge")})
    return dict(out, accounts={x: {k: copy.deepcopy(a[k]) for k in (*PUBLIC, "legacy_warning") if k in a}
                               for x, a in limits["accounts"].items()})


def evaluate_once(policy, cfg, state, ledger, requested, prices, now, net=None, pace=None):
    """(limits, Guard) at NOW of what STATE, decide()'s view, holds: its track, saved entries, observations, waiting rows,
    detached machines and unconfirmed stops. A recheck and the tick's last pass ask it again with the POLICY, LEDGER,
    PRICES (dated) and REQUESTED wheres of then: it bills nothing and moves no rule history on. CFG is the config judged,
    evidence's `bill_cfg` of the same read: with no machine of the yard's, and the last good one where burst.json does not
    read, whose VMs then count while none is a target."""
    g = state["guard"]
    if net is None and "notices" in g:
        notices = g["notices"]
        net = {x: {"at": (a["reading"] or {}).get("published_at"), "usd": (a["reading"] or {}).get("net_usd"),
                   "tripped": a["trip"] is not None, "rejected": bool({x, "*"} & set(notices["faults"]))}
               for x, a in notices["accounts"].items()} if burst_notices._reads(notices) else {}
    limits = burst_limits.evaluate(policy, g["track"], ledger, state.get("uncommitted") or [], g["observations"], requested,
                                   prices, g["saved"], now, net=net, pace=pace, judged=cfg,
                                   away=(state.get("bill") or {}).get("away"))
    return limits, burst_limits.Guard(policy, limits, cfg, stops=state.get("guard_stops") or ())


def requested_wheres(ev):
    """The wheres that hold capacity whatever a describe says: an open request, or a start on its way."""
    return set(ev["requested"]) | set(ev["pending_vms"])


def _faults(snap, ev):
    """SNAP's faults, its policy's and those of this pass. A fault snapshot's policy may hold no more than `why`."""
    out = [*snap["faults"], *(f for f in snap["policy"].get("why") or () if f not in snap["faults"])]
    out += [("describe-unread", why) for why in ev["desc_whys"]]
    return out + ([("queue-unread", ev["queue_why"])] if ev["queue_why"] else [])


def _answer(snap, faults, now, limits=None, **more):
    return dict({"mode": snap["mode"], "faults": faults, "state": None, "journal": None, "limits": limits, "guard": None,
                 "binding": None, "verdict": None, "moves": [], "said": [], "dead": [], "reading": None, "ssh": False, "whole": False,
                 "summary": summary(snap["mode"], faults, now, limits)}, **more)


def _preview(snap, ev, now, faults, net, pace):
    """First use shown before any adoption: frozen, on the ledger as it stands. The legacy bill is another tick's, by name,
    so nothing is billed, and no state or map is proposed."""
    cfg, policy = ev["bill_cfg"], snap["policy"]
    named = [dict(vm, name=rule.where(vm)) for vm in cfg["vms"]]
    track = burst_window.fold(None, named, ev["statuses_by_where"], snap["rows"], ev["asked_at"], burst_bill.rates(policy))
    state = {"uncommitted": copy.deepcopy(snap["state"].get("uncommitted") or []),
             "guard": {"track": track, "saved": None, "observations": ev["observations"]}}
    asked = {rule.where(vm) for vm in cfg["vms"] if vm["name"] in (snap["state"].get("requests") or {})}   # by name still
    limits, guard = evaluate_once(policy, cfg, state, snap["rows"], requested_wheres(ev) | asked, ev["dated_prices"], now, net, pace)
    return _answer(snap, faults, now, limits, guard=guard)


def _charged(snap, ev, now, faults):
    """(this tick's view billed once and every guard field renewed), or ValueError where a bill is lost."""
    state, bills = copy.deepcopy(ev["view"]), snap["view"]["guard"]
    rows, owed = burst_evidence.settle_joining_yard(state.get("bill"), ev["yard"], snap["cfg"], bills["last_cfg"],
                                                    bills["pending_vms"], now, prices=ev["prices"])
    aside = ev["yard"] - _yards(snap["policy"])
    faults += [("yard-owed", "%s joined the yard, and no price reads for its time from %d to %d: bill it by hand" % (w, *owed[w]))
               for w in sorted(set(owed) - aside)]   # said once, beside the journal whose bill has it no more: see _unowed()
    got = burst_bill.charge(state, snap["track"], ev["bill_cfg"], ev["away"], ev["statuses_by_where"], snap["rows"],
                            ev["asked_at"], now, ev["prices"], burst_bill.rates(snap["policy"]), ev["listed"],
                            set(ev["pending_vms"]) | set(ev["away_requests"]))
    # the yard's rows too: a bill read STOPPING opens again at its run's start, whose time the ledger may hold
    state.update(bill=got["bill"], uncommitted=burst_bill.uncommitted(got["uncommitted"] + rows, snap["rows"], got["bill"]["where"]))
    back = {w: span for w, span in owed.items() if w in aside}   # a misfiled list's: the guard's own to price later
    if back:
        state["bill"]["owed"] = dict(state["bill"].get("owed") or {}, **back)
    state["guard"].update(track=got["track"], saved=snap["saved"], last_cfg=ev["bill_cfg"], observations=ev["observations"],
                          pending_vms=ev["pending_vms"])
    state.setdefault("requests", {})
    state.setdefault("rule", {})
    return copy.deepcopy(state)   # no part of it is SNAP's or EV's


def _unowed(faults):
    """FAULTS where nothing is saved: a debt of the yard's then stays in the bill, and is not yet a person's to bill."""
    return [f for f in faults if f[0] != "yard-owed"]


def _yards(policy):
    """The wheres that `gcp.yard` or the recorded map names: the yard's for good, where a list misfiled elsewhere is not."""
    return {*(policy.get("recorded_yard") or ()), *((policy.get("map") or {}).get("yard") or ())}


def _keep_aside(state, snap, ev):
    """The binding every save of this tick goes through: what the tick's view knew of each machine that was not judged for a
    misfiled yard list alone is put away in it, by where, as a detached machine's is. Its open start, dead mark, drain and
    cooldown outlive the tick so, and no road of the tick meets them. Its price clocks are the limits' own."""
    judged, yards = {rule.where(vm) for vm in ev["bill_cfg"]["vms"]}, _yards(snap["policy"])
    vms = (snap["cfg"] or snap["view"]["guard"]["last_cfg"])["vms"]
    aside = {vm["name"]: rule.where(vm) for vm in vms if rule.where(vm) not in judged | yards}
    gone = ev["yard"] - yards - {rule.where(vm) for vm in vms}   # let go of, and a start of it may be on its way
    away = copy.deepcopy(ev["binding"].away)
    for part, keys in burst_guard.FIELDS.items() if aside else ():
        was, now = (ev["view"], state) if part == "state" else (ev["view"].get(part) or {}, state[part])
        for key in keys:
            if any(n in aside for n in now.get(key) or ()):   # moved, never copied: a road that finds no such VM drops its mark
                now[key] = [n for n in now[key] if n not in aside] if key in burst_guard.LISTS else {
                    n: v for n, v in now[key].items() if n not in aside}
            left = [n for n in was.get(key) or () if n in aside]
            if left and key in burst_guard.LISTS:
                away[part][key] = [*(away[part].get(key) or ()), *(aside[n] for n in left)]
            elif left:
                away[part][key] = dict(away[part].get(key) or {}, **{aside[n]: copy.deepcopy(was[key][n]) for n in left})
    asked = {w: at for w, at in (snap["binding"].away["state"].get("requests") or {}).items() if w in gone}
    if asked:
        away["state"]["requests"] = dict(away["state"].get("requests") or {}, **asked)
    g, bill = snap["view"]["guard"], snap["view"].get("bill") or {}
    for was, holder, key in ((g["pending_vms"], state["guard"], "pending_vms"), (bill.get("away"), state["bill"], "away")):
        left = {w: copy.deepcopy(vm) for w, vm in (was or {}).items() if w in gone}
        if left:
            holder[key] = dict(holder.get(key) or {}, **left)
    return burst_guard.Binding(ev["binding"].places, away)


def _reading(cfg, state, ev, now, guard):
    """(reading, why not) with the runners of the VMs that may not serve left out of both label counts. One already
    draining serves no more either, unless it could be called back."""
    if ev["raw_parts"] is None:
        return None, ev["queue_why"]
    up = {n for n, st in ev["statuses"].items() if (st or {}).get("status") == "RUNNING"}
    got = live._finish_nonadmin_reading(cfg, state, ev["raw_parts"], now, readonly=True,
                                        barred=guard.barred(up - set(state["rule"].get("draining") or ())))
    state["units"] = copy.deepcopy(state["units"])
    return got


def _moves(verdict):
    """[(verb, name)] as a tick sends them. A preempted VM is down already: its stop is a note, no move."""
    stops = [n for n in verdict.stops if n not in verdict.preemptions]
    return [(verb, n) for verb, names in (("drain", verdict.drains), ("undrain", verdict.undrains), ("stop", stops),
                                          ("start", verdict.starts)) for n in names]


def decide(snap, ev, now, net=None, pace=None):
    """The one verdict of SNAP and EV at NOW, sampled after the last slow read. NET and PACE are evaluate()'s."""
    faults = _faults(snap, ev)
    preview = snap["first_use"] and snap["track"] is None
    if snap["mode"] in ("fault", "legacy") or ev["bill_cfg"] is None or snap["view"] is None and not preview:
        return _answer(snap, faults, now)   # before any policy field: a fault snapshot may have none
    if preview:
        return _preview(snap, ev, now, faults, net, pace)
    cfg, policy, sts = ev["bill_cfg"], snap["policy"], ev["statuses"]
    try:
        state = _charged(snap, ev, now, faults)
    except ValueError as e:
        return _answer(snap, [*_unowed(faults), ("bill-lost", str(e))], now)
    if state.get("guard_stops"):   # nothing describes a yard machine, so no reading would take its stop off the record
        state["guard_stops"] = {w: at for w, at in state["guard_stops"].items() if w not in _yards(policy)}
    spend = math.inf if snap["rows"] is None else rule.month_spend(snap["rows"] + state["uncommitted"], now)
    guard = live._guard_now(cfg, sts, state, now, lambda *_: evaluate_once(
        policy, cfg, state, snap["rows"], requested_wheres(ev), ev["dated_prices"], now, net, pace)[1], ev["statuses_by_where"])
    limits = guard.limits
    rd, why = _reading(cfg, state, ev, now, guard)
    if why and ("queue-unread", why) not in faults:
        faults.append(("queue-unread", why))
    _, said = live.overdue_state(cfg, sts, rd, state, now, guard, ev["skip_units"])
    verdict = rule.judge(rd, sts, cfg, spend, state["rule"], now, prices=ev["prices"], requested=state["requests"],
                         dead=state.get("dead") or {}, gh_remaining=ev["gh_remaining"], guard=guard)
    verdict.gh_remaining, verdict.suite_names = ev["gh_remaining"], (rd or {}).get("suite_names") or {}
    ssh = rd is not None
    whole = ssh and not rd.get("partial")
    dead = live._drain_dead(sts, state, verdict, now, whole, live._aside(cfg, verdict))
    state["rule"] = verdict.state   # one object: what the tick's roads record in the verdict is saved with the state
    state["guard"].update(saved=limits["saved"], evaluation=summary(snap["mode"], faults, now, limits))
    journal, binding = None, _keep_aside(state, snap, ev)
    if snap["writable"]:
        try:
            journal = burst_guard.save(state, binding)
        except ValueError as e:
            faults.append(("state-unsaved", str(e)))
    if journal is None:
        faults = _unowed(faults)
    return _answer(snap, faults, now, limits, guard=guard, verdict=verdict, said=said, dead=dead, reading=rd, ssh=ssh, whole=whole,
                   state=state if journal else None, journal=journal, binding=binding if journal else None, moves=_moves(verdict) if journal else [])

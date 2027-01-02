"""S18's guarded writer, called under burst.lock with S14's snapshot. No command connects it until S20.

run() gathers once, decides once and journals before append or moves. Its default move adapter does nothing.
A later adapter takes (decision, evidence, writer); writer.keep() is the only state save, writer.ok is sticky,
and writer.state/binding are the decision's named view and physical binding. Never acknowledge or admit after
writer.ok becomes false. An adapter updates that view and journals each intent and observation itself: burst_admit's (S19)
sends the starts and call-offs, which the journals before it leave out.
The tail rereads saved state through decode/load, rejects unexpected changes, and evaluates without billing again.
The guard's own alarms mention and repeat hourly, a machine's fault files silent and once, and a ceiling warning keeps
the legacy tick's rule (see _road()); no raw named view reaches live.keep/late_alarm.
"""
import re
import sys
import time

import burst as rule
import burst_admit as admit
import burst_decide as decide
import burst_decode as decode
import burst_evidence as evidence
import burst_guard as physical
import burst_live as live
import burst_nodes as nodes

FAULT = "spend guard: "
UNLISTED = "guard unlisted: "
ACCOUNT = "guard account: "
NEVER_READ = "guard never read: "
YARD_OWED = "guard yard-owed: "   # + the machine's where: each debt is queued once, by the journal that drops it
MANAGED = (FAULT, UNLISTED, ACCOUNT, NEVER_READ)   # queued anew while they last, settled by the tail when they end
CEILING = re.compile(r"\d{4}-\d{2} budget (80|100)%")
# Each read's own clock in the state: with one for both, a read long down would let each passing miss of the other page.
# The queue's is the legacy tick's, so a return to that tick finds none that is stale.
UNREAD = {"describe-unread": "describe_unread_since", "queue-unread": "unread_since"}
UNREAD_S = 900   # s: one missed read is often a passing error; the legacy tick waits as long


def _waits(state, code, now):
    """Whether CODE is a read that has not yet been down for UNREAD_S by its own clock."""
    since = state.get(UNREAD.get(code), now)
    return code in UNREAD and not (rule.number(since) and now - since >= UNREAD_S)


def _clocks(state, codes, now):
    """Start the clock of each read that CODES names and end the others'."""
    for code, key in UNREAD.items():
        if code not in codes:
            state.pop(key, None)
        elif not rule.number(state.get(key)):
            state[key] = now


def _up(statuses):
    return sorted(w for w, st in statuses.items() if (st or {}).get("status") not in rule.DOWN)


def _left(statuses):
    return " Left up or unread, with no unsafe stop authorized: %s." % (", ".join(_up(statuses)) or "none")


def _side(b, key, body):
    """One of the writer's side alarms, only with room before ops' kill: a kill in mid-send loses its operation id, and the
    next tick would file the same issue again. False past the bar, where it waits for the next tick."""
    if live.TICK_T0 is not None and live.time.time() - live.TICK_T0 >= live.ALARMS_BY:
        print("burst: past the tick's %d s, %s waits for the next tick" % (live.ALARMS_BY, key), file=sys.stderr)
        return False
    live.side_alarm(b, key, body, budget=True)
    return True


def fault_notes(faults, evaluated=None, state=None):
    """Private alarm bodies, including detached machines even when a stale policy still calls them listed."""
    out = {}
    for code, text in faults:
        # a debt's text starts with its machine's where (burst_decide._charged); its key ends on it, as forget() settles
        key = YARD_OWED + text.partition(" ")[0] if code == "yard-owed" else FAULT + code
        out[key] = out.get(key, "") + text + "\n"
    # Neither holds an account for trouble of its own: the owner's freeze_starts (no policy fault beside it), and a missed
    # describe, which the limits turn into a drain, and so an alarm, once it has lasted 15 minutes.
    quiet = {"vm-unread"} | (set() if (evaluated or {}).get("reasons") else {"freeze"})
    for x, a in (evaluated or {}).get("accounts", {}).items():
        if a["state"] != "run" or a["hold"] and {code for code, _ in a["why"]} - quiet:
            # the level is in the key: a hold's hourly stamp never keeps back the drain or stop it becomes
            out["%s%s %s" % (ACCOUNT, x, a["state"] if a["state"] != "run" else "hold")] = "%s: %s%s; %s" % (
                x, a["state"], ", admission held" if a["hold"] else "", "; ".join(text for _, text in a["why"]))
    for w in ((state or {}).get("bill") or {}).get("away") or ():
        out[UNLISTED + w] = ("%s is no longer in the CI config and still reserves credit or capacity. It remains billed "
                             "or reserved until confirmed settled; repair its describe or settle it attended." % w)
    if evaluated:
        for w, vm in evaluated["vms"].items():
            if vm["at"] is None:
                out[NEVER_READ + w] = "%s has never answered a describe; its exposure remains reserved." % w
    return out


def _queue(state, faults, evaluated, statuses, ledger_ok, now):
    """LEDGER_OK is None before append, then its confirmed result; an untried replay settles nothing. Only the tail's pass,
    which has that result, settles the guard's own alarms: a fault it alone sees would page anew on every tick."""
    faults = [f for f in faults if not _waits(state, f[0], now)]
    notes = fault_notes(faults, evaluated, state)
    suffix = _left(statuses)
    for key in notes:
        notes[key] += suffix
    if ledger_ok is True:
        live.settled(state, live.LEDGER_UNWRITTEN)
    elif ledger_ok is False:
        notes[live.LEDGER_UNWRITTEN] = "The ledger did not take its rows; pending coverage stays in the journal. No admission."
    month = (evaluated or {}).get("month") or {}
    if month.get("enforced") is False:
        for field in physical.ALARMS:
            for key in list(state.get(field) or {}):
                if CEILING.fullmatch(key):
                    live.settled(state, key)   # deferred warnings from an earlier month too
    for bar in (80, 100):
        key = "%s budget %d%%" % (rule.month_of(now), bar)
        if month.get("enforced") and month.get("month_spent_usd") is not None and month.get("ceiling_usd") is not None:
            if month["month_spent_usd"] >= month["ceiling_usd"] * bar / 100:
                notes[key] = "%.2f of %.2f USD spent this month.%s" % (month["month_spent_usd"], month["ceiling_usd"], suffix)
        elif month.get("enforced") is False:
            live.settled(state, key)   # verified cutover mutes only these, never ledger trouble
    for field in physical.ALARMS if ledger_ok is not None else ():
        for key in list(state.get(field) or {}):
            if key.startswith(MANAGED) and key not in notes:
                live.settled(state, key)
    for key, body in notes.items():
        unsent = (state.get("alarms_due") or {}).get(key)
        if key.startswith(YARD_OWED) and unsent:
            body = unsent if body in unsent else unsent + "\n" + body   # the bill holds neither debt any more: no later tick says the first again
        live.queue_alarm(state, key, body)
    return notes


class Writer:
    """One tick's physical writer; a failed conversion or write permanently closes admissions and acknowledgements."""
    def __init__(self, b, decision):
        self.b, self.path = b, b.state_file(False)
        self.state, self.binding = decision["state"], decision["binding"]
        self.up = {w for w, vm in decision["limits"]["vms"].items() if vm["up"]}   # and each start the move adapter sent
        self.ok, self.written = True, None

    def keep(self):
        if not self.ok:
            return False
        try:
            journal = physical.save(self.state, self.binding)
            self.ok = live.keep(self.path, journal)
        except ValueError as exc:
            print("burst: guarded state not written (%s)" % exc, file=sys.stderr)
            self.ok = False
        if self.ok:
            self.written = journal
        else:
            _side(self.b, FAULT + "state-unsaved", "Guarded persistence failed; no admission or acknowledgement. " +
                  "Left up or reserved: " + (", ".join(sorted(self.up)) or "none"))
        return self.ok


def _tail(b, a, writer, ev, ledger_ok, clock, queue_faults):
    """Fresh policy/arm/ledger/requests, saved notices and dated prices; no charge() or judge() here."""
    contents, errors, rows = b.inputs(a, True)
    raw = decode._file(contents["config"], errors.get("config"))
    cfg, _ = decode._guard_config(raw["obj"]) if raw["error"] is None else (None, None)
    price_cfg = cfg or writer.state["guard"]["last_cfg"]
    prices = nodes.load_dated_prices(b.prices_path(price_cfg, a))
    now = clock()   # after every slow read, never renew a describe's source time
    snap = decode.decode(contents, now, valid_state=live.valid_state, errors=errors, rows=rows)
    if not snap["writable"] or snap["state"] != writer.written or dict(snap["binding"].places) != dict(writer.binding.places):
        _side(b, FAULT + "tail-unread", "Final inputs or journal changed; preserved every saved mark. " +
              "; ".join(text for _, text in snap["faults"]) + _left(ev["statuses_by_where"]))
        return False
    cfg = evidence.bill_cfg_of(snap["policy"], snap["cfg"] or writer.state["guard"]["last_cfg"], budgets=snap["budgets"])
    requested = evidence.requested_wheres(cfg, writer.state.get("requests"),
                                          writer.binding.away["state"].get("requests"))
    requested |= set(writer.state["guard"]["pending_vms"])
    evaluated, _ = decide.evaluate_once(snap["policy"], cfg, writer.state, snap["rows"], requested, prices, now)
    faults = [*snap["faults"], *snap["policy"].get("why", ())]
    # These are this tick's evidence faults; changing a policy cannot make a failed describe or queue read succeed.
    faults += [("describe-unread", text) for text in ev["desc_whys"]]
    faults += queue_faults   # includes validation failures derived by decide._reading(), not just IO errors
    writer.state["guard"].update(saved=evaluated["saved"], last_cfg=cfg,
                                  evaluation=public_summary(snap, faults, evaluated, now))
    _queue(writer.state, faults, evaluated, ev["statuses_by_where"], ledger_ok, now)
    return writer.keep()


def public_summary(snap, faults, evaluated, now):
    """The same allowlisted projection as S17, with the latest arm bit explicitly recorded."""
    return dict(decide.summary(snap["mode"], faults, now, evaluated), armed=live.switched_on(snap))


def _road(key, up):
    """(budget, repeat) of the alarm KEY: whether it mentions the owner, and whether it goes out again each hour."""
    ceiling = CEILING.fullmatch(key)
    if ceiling:
        return True, ceiling[1] == "100" and up   # as live.budget_alarms()
    own = key.startswith((*MANAGED, YARD_OWED)) or key == live.LEDGER_UNWRITTEN
    return own, own   # the rest are a machine's faults (live.tell()): bugs, silent, once until settled


def _send_alarms(b, writer, up, clock):
    for key, body in list((writer.state.get("alarms_due") or {}).items()):
        now, (budget, repeat) = clock(), _road(key, up)
        if live.TICK_T0 is not None and now - live.TICK_T0 >= live.ALARMS_BY:
            break
        stamp = (writer.state.get("alarms") or {}).get(key)
        if stamp is not None and repeat and now - stamp < 3600 and key.startswith(YARD_OWED):
            continue   # another debt of that machine: nothing queues it again, so it waits its hour out here
        live.alarm(b, writer.state, key, body, budget=budget, now=now, repeat=repeat)
        sent = (writer.state.get("alarms") or {}).get(key)
        if sent is not None and (sent == now or not repeat or now - sent < 3600):   # an older stamp: the repeat failed
            writer.state["alarms_due"].pop(key, None)
        if not writer.keep():
            break


def _settle_side(b, active):
    """A repaired state fault ends its side-file operation too; recurrence must be able to send immediately."""
    path = b.state_dir() / "burst-alarms.json"
    side, _ = b.read_json(path, "alarms") if path.exists() else (None, None)
    if isinstance(side, dict):
        keys = {key for field in physical.ALARMS for key in side.get(field) or ()}
        for key in keys:
            if key.startswith(FAULT) and key not in active:
                live.side_settled(b, key)


def run(b, a, snap, *, ev=None, move=None, clock=time.time):
    """Under the caller's lock and authority checks only. Default adapter is empty; no pulls/acks are performed here.
    Returns 0 on durable completion, 3 on faults. A provided adapter is never called after failed persistence/append."""
    try:
        return _run(b, a, snap, ev=ev, move=move, clock=clock)
    except Exception as exc:  # cq: broad-except the guarded writer must alarm rather than lose an exceptional tick silently
        left = _left(ev["statuses_by_where"]) if ev else " Configured VMs left unverified: " + ", ".join(
            rule.where(vm) for vm in (snap.get("cfg") or {}).get("vms", ()))
        _side(b, FAULT + "exception", "%s: %s; no further admissions or acknowledgements" % (type(exc).__name__, exc) + left)
        return 3


def _recover_ledger(b, snap):
    """Under the caller's lock, end the ledger's last line before anything is appended to it, and recover an interrupted
    append backed by validated durable pending rows. A readable final object may still lack its newline, journal or not (a
    hand repair), or its durable sync: require both before subtracting coverage or replay. A fragment no pending row starts
    with is evidence the journal cannot replace: it stays, unread. Clear only the read fault, after a strict reread."""
    pending = snap["state"].get("uncommitted") if snap["writable"] else None
    if snap["writable"]:
        whole = live.heal_ledger(b.ledger_file(), sync=bool(pending), rows=pending or [])
        if whole and not pending:
            return snap   # a whole row that only lacked its newline read already
        rows, why = None, dict(snap["faults"]).get("ledger-unread") or "the ledger's tail could not be normalized and synced"
        if whole:
            rows, why = b.ledger_rows()
        faults = [f for f in snap["faults"] if f[0] != "ledger-unread"]
        if why is not None or rows is None:
            rows = None
            faults.append(("ledger-unread", why or "the repaired ledger could not be read"))
        return dict(snap, rows=rows, faults=faults)
    return snap


def _run(b, a, snap, *, ev, move, clock):
    snap = _recover_ledger(b, snap)
    ev = evidence.gather(b, snap, a, clock=clock, readonly=not snap["writable"]) if ev is None else ev
    now = clock()
    decision = decide.decide(snap, ev, now)
    if decision["journal"] is None:
        # a missed read beside the fault that closed this road says nothing of its own, and no state can hold its clock
        faults = [f for f in decision["faults"] if f[0] not in UNREAD] or decision["faults"]
        for key, body in fault_notes(faults).items():
            if not _side(b, key, body + " No move or rewrite is authorized." + _left(ev["statuses_by_where"])):
                break
        return 3
    admit.defer(decision, ev)   # each start and call-off goes on record with its own intent, in the move adapter
    writer = Writer(b, decision)
    _clocks(writer.state, {code for code, _ in decision["faults"]}, now)
    writer.state["guard"]["evaluation"] = public_summary(snap, decision["faults"], decision["limits"], now)
    _queue(writer.state, decision["faults"], decision["limits"], ev["statuses_by_where"], None, now)   # append not tried yet
    if not writer.keep():   # bill, waiting rows, track AND yard-owed alarm, before any append
        return 3
    live.tell(writer.state, decision["said"], True)
    if not writer.keep():
        return 3
    ledger_ok = snap["rows"] is not None
    if ledger_ok:
        try:
            for row in writer.state["uncommitted"]:
                live.append(b.ledger_file(), row)
        except OSError as exc:
            ledger_ok = False   # retain the whole journal; next charge subtracts only what actually landed
            print("burst: ledger append failed (%s); pending rows retained" % exc, file=sys.stderr)
        else:
            writer.state["uncommitted"] = []
            if not writer.keep():
                return 3
    if move is not None and ledger_ok:
        move(decision, ev, writer)
    if not writer.ok:
        return 3
    queue_faults = [f for f in decision["faults"] if f[0] == "queue-unread"]
    if not _tail(b, a, writer, ev, ledger_ok, clock, queue_faults):
        return 3
    _settle_side(b, {FAULT + code for code in writer.state["guard"]["evaluation"]["faults"]})
    _send_alarms(b, writer, bool(_up(ev["statuses_by_where"])), clock)
    return 0 if writer.ok and ledger_ok and not writer.state["guard"]["evaluation"]["faults"] else 3

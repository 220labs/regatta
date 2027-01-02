"""burst_admit — S19's move adapter for burst_tick.run(): the spend guard's starts and SSH call-offs, each judged again and
journaled right before it goes (docs/spend-guard-s2-redo-2026-12-22.md). No command calls it until S20.

    burst_tick.run(b, a, snap, move=burst_admit.adapter(b, a, snap))

Each admission rereads the arm, config, policy, budgets, prices, ledger and saved state, samples the time last, and asks a
new Guard. SNAP fixed the road and the authority: a reread that differs in the arm record, the config, the yard, the
binding or the journal ends the tick's admissions (`over`), one the Guard refuses ends that move alone. Neither picks
another road. Every save is the Writer's: one that fails ends the admissions too, the tail's included.

defer() takes the admissions that decide() proposes back out of the first journal: on record an admission is what its own
save says, so a tick cut before it leaves the drain standing and no boot. S20 sends the drains and stops between calloffs()
and starts(); `rc` is what they came to, as live.apply_moves() has it."""
import re
import sys
import time

import burst as rule
import burst_decide as decide
import burst_decode as decode
import burst_evidence as evidence
import burst_live as live
import burst_nodes as nodes

CLOCKS = ("boot_at", "minup_at", "cool_until")
REFUSED_S = 900   # s: before a start that GCE refused is tried again, as on the legacy tick
# gcloud's words for a request that GCE answered with a refusal: "HTTPError <code>", or the status word GCE gave. Not a 5xx, a lost
# reply or a crash (408 and 499 are such): that start may have gone. Nor an answer about the VM's state (409, 412, a failed precondition,
# "not ready"): another start of it may be on its way. Words not listed here hold the room, and the request ends by itself.
REFUSAL = re.compile(r"ERROR: \(gcloud\.[\w.-]+\) (?!.*not ready)(?:HTTPError 4(?!08|09|12|99)\d\d|INVALID_ARGUMENT|OUT_OF_RANGE|"
                     r"UNAUTHENTICATED|PERMISSION_DENIED|NOT_FOUND|RESOURCE_EXHAUSTED)(?::|\s|$)")


def _stands(state, before, n):
    """N's drain and clocks are again as BEFORE, the rule state this tick began with, has them: a stop that did not take
    stands as a drain, as the rule retries it, and one of an earlier boot does not."""
    since = (before.get("draining") or {}).get(n)
    if since is None and n in (before.get("expected_stops") or ()):
        since = (before.get("stop_at") or {}).get(n)
    if since is not None and since >= state["started"].get(n, since):
        state["draining"][n] = since
    else:
        state["draining"].pop(n, None)
    _clocks_stand(state, before, n)


def _clocks_stand(state, before, n):
    for key in CLOCKS:
        was = (before.get(key) or {}).get(n)
        if was is None:
            (state.get(key) or {}).pop(n, None)
        else:
            state.setdefault(key, {})[n] = was


def defer(decision, ev):
    """Before the first save: no start or call-off of DECISION is on record until its own intent is."""
    verdict, state = decision["verdict"], decision["state"]["rule"]
    for n in verdict.undrains:
        _stands(state, ev["view"].get("rule") or {}, n)
    for n in verdict.starts:
        state["boot_at"].pop(n, None)


def _yard(snap):
    return evidence.yard_wheres(snap["policy"], snap["cfg"]["vms"], budgets=snap["budgets"])


class Admissions:
    def __init__(self, b, a, snap, decision, ev, writer, clock):
        self.b, self.a, self.snap, self.ev, self.writer, self.clock = b, a, snap, ev, writer, clock
        self.verdict, self.state, self.rule = decision["verdict"], writer.state, writer.state["rule"]
        self.by = {vm["name"]: vm for vm in (ev["target_cfg"] or {"vms": ()})["vms"]}
        self.over, self.rc = None, 0

    def _late(self, spare):
        """Why the tick has no time left for a move that needs SPARE s, or None. Only the deadline itself ends the rest: a
        call-off past its own bar waits for the next tick as no failure, and the starts still go."""
        past = 0 if live.TICK_T0 is None else self.clock() - live.TICK_T0
        if past > live.DEADLINE:
            self.over = "past the tick's %d s" % live.DEADLINE
        return self.over or ("past the tick's %d s" % (live.DEADLINE - spare) if past > live.DEADLINE - spare else None)

    def _changed(self, fresh):
        """What of the authority this tick began with no longer stands in FRESH, or None. A ledger that does not read is none
        of it: it bars an admission alone, never a drain or a stop."""
        if fresh["mode"] != "guarded" or not fresh["writable"]:
            return "; ".join(text for _, text in fresh["faults"]) or "the guard's record no longer reads"
        if fresh["arm"] != self.snap["arm"] or not live.switched_on(fresh):
            return "the arm record changed"
        if fresh["cfg"] is None or fresh["cfg"] != self.snap["cfg"] or _yard(fresh) != _yard(self.snap):
            return "the config or the yard changed"
        if fresh["state"] != self.writer.written or dict(fresh["binding"].places) != dict(self.writer.binding.places):
            return "the saved state changed"
        return None

    def _recheck(self, n):
        """(the time N may go at, None), or (None, why not). What was judged joins the state, for the move's own save."""
        contents, errors, rows = self.b.inputs(self.a, True)
        prices = nodes.load_dated_prices(self.b.prices_path(self.snap["cfg"], self.a))
        now = self.clock()   # after every slow read
        fresh = decode.decode(contents, now, valid_state=live.valid_state, errors=errors, rows=rows)
        self.over = self._changed(fresh) or ("the ledger does not read" if fresh["rows"] is None else None)
        if self.over:
            return None, self.over
        cfg = evidence.bill_cfg_of(fresh["policy"], fresh["cfg"], budgets=fresh["budgets"], extra_yard=self.ev["yard"])
        guard = self.state["guard"]
        asked = evidence.requested_wheres(cfg, self.state["requests"], self.writer.binding.away["state"].get("requests"))
        limits, judge = decide.evaluate_once(fresh["policy"], cfg, self.state, fresh["rows"], asked | set(guard["pending_vms"]),
                                             prices, now)
        guard["saved"] = limits["saved"]
        unread = [x for x, st in self.ev["statuses"].items() if st is None]
        no = judge.refusal(n, (), unread) if n in self.by else ("unmapped", "%s is no target" % n)
        return (None, "%s: %s" % no) if no else (now, None)

    def _held(self, names, n, why):
        """N was not sent: its drain, or its being down, stands as the first journal has it."""
        names.remove(n)
        if self.over or not self.writer.ok:
            self.rc = self.rc or 3
        self.verdict.skips.append((n, why))
        print("burst: %s held: %s" % (n, why), file=sys.stderr)

    def _sendable(self, names, n, spare, pin=None):
        """The time N may be sent at, or None, with N out of NAMES. PIN goes before the reread: it is slow."""
        if not self.writer.ok:
            self.over = self.over or "the state is not written"
        why = self.over or self._late(spare)
        if why:
            return self._held(names, n, why)
        if pin and not pin(n):
            return None
        now, why = self._recheck(n)
        why = why or self._late(spare)
        return self._held(names, n, why) if why else now

    def _journal(self, verb, n):
        if self.writer.keep():
            live.record(self.b, "intent " + verb, n, self.verdict.why)
            return True
        return False

    def _close(self):
        """Save what a move that went came to. Where that fails, no more may go."""
        if not self.writer.keep():
            self.over, self.rc = self.over or "the state is not written", self.rc or 3
        return self.writer.ok

    def calloffs(self):
        """Each call-off the verdict asks for. Those left in `undrains` took; returns the names whose pin failed, whose
        drain is not to be stepped this tick."""
        unpinned, names = set(), self.verdict.undrains

        def pin(n):
            ok, ip, msg, _ = nodes.pin_node(self.by[n], self.b.gcloud) if n in self.by else (True, None, "", False)
            if ok and ip:
                self.state.setdefault("addresses", {})[n] = ip
            elif not ok:
                unpinned.add(n)
                _stands(self.rule, self.ev["view"].get("rule") or {}, n)   # nothing was sent: the drain goes on
                self._calloff_failed(n, self.clock(), msg)
            return ok
        for n in list(names):
            now = self._sendable(names, n, 15, pin)
            if now is None:
                continue
            self._undrained(n, now)
            if not self._journal("awake", n):
                _stands(self.rule, self.ev["view"].get("rule") or {}, n)
                self._held(names, n, "the state is not written")
                continue
            size = next((x["size"] for x in self.verdict.nodes if x["name"] == n), 8)
            ok, why = nodes.calloff_node(self.by[n], size, self.verdict.suite_names.get(n) or ())
            live.record(self.b, "awake", n, self.verdict.why, ok, why)
            if ok:
                for key in ("held_restarts", "units", "drain_unreach_since"):
                    (self.state.get(key) or {}).pop(n, None)
                self.rule["let_down"].pop(n, None)
                live.settled(self.state, live.HELD_CALLOFF + n)
                live._drain_over(self.state, n)
            else:   # its units may be on with no drop-in: the drain stays off, or the next tick stops N on it
                _clocks_stand(self.rule, self.ev["view"].get("rule") or {}, n)
                self._calloff_failed(n, now, why)
            self._close()
        live._held_calloff_settled(self.ev["bill_cfg"], self.state, self.verdict)   # once over, the next one that fails is said again
        return unpinned

    def _undrained(self, n, now):
        """N's drain, or its stop that did not take, goes off the record before the call-off takes its drop-ins off: cut
        there, nothing on record stops N on units that nothing holds. let_down keeps the call-off owed, of a VM that had one."""
        was = [(self.rule.get(key) or {}).pop(n, None) for key in ("draining", "stop_at")]
        if was != [None, None] or n in self.rule["expected_stops"]:
            self.rule["let_down"].setdefault(n, next((at for at in was if at is not None), now))
        (self.rule.get("cool_until") or {}).pop(n, None)
        self.rule["expected_stops"] = [x for x in self.rule["expected_stops"] if x != n]
        self.rule["boot_at"][n] = self.rule["minup_at"][n] = now

    def _calloff_failed(self, n, now, why):
        self._held(self.verdict.undrains, n, "its call-off failed (%s)" % why)
        wait = rule.vm_bars(self.ev["bill_cfg"], self.by[n])["cool_min"]
        self.rule["calloff_failed"][n] = now + wait * 60
        key = live.HELD_CALLOFF + n
        if n in live._aside(self.ev["bill_cfg"], self.verdict) and key not in (self.state.get("alarms") or {}):
            live.queue_alarm(self.state, key, "%s is held, and its drain's call-off failed (%s): it stays up with only the "
                             "runner units its drain had not stopped. Tried again every %d min." % (n, why, wait))

    def starts(self):
        """Each start the verdict asks for. Those left in `starts` were taken, or may have been: a refusal is GCE's own (REFUSAL)
        on a VM that reads down too, or a gcloud that never ran."""
        names = self.verdict.starts
        for n in list(names):
            now = self._sendable(names, n, 0)
            if now is None:
                continue
            vm, pending = self.by[n], self.state["guard"]["pending_vms"]
            w, boot_s = rule.where(vm), rule.vm_bars(self.ev["bill_cfg"], vm)["boot_s"]
            was, entry = pending.get(w), evidence._valid_pending_vm(w, vm, now, boot_s)
            if entry is None:
                self._held(names, n, "its config entry does not validate")
                continue
            pending[w], self.state["requests"][n] = entry, now
            self.rule["boot_at"][n], self.rule["failed_until"][n] = now, now + boot_s
            if not self._journal("start", n):
                self._held(names, n, "its request could not be journaled")
                continue
            self.writer.up.add(w)   # reserved on disk from here on
            code, said = self.b.gcloud(vm, ("compute", "instances", "start"))
            tally = self.verdict.tally
            live.record(self.b, "start", n, self.verdict.why, code == 0, said,
                        {"queued": tally.get("queued"), "busy": (tally.get("busy") or {}).get(n)})
            st = None if code is None else self._observe(n, w, vm)
            # a down read alone proves nothing: a start on its way reads down at first
            refused = code is None or (code not in (0, self.b.TIMED_OUT) and REFUSAL.search(said) is not None
                                       and st is not None and st["status"] in rule.DOWN)
            if not refused:
                self.rc = self.rc or (0 if code == 0 else 3)
                if code != 0:
                    print("burst: start %s gave no clear answer (%s); its request stands" % (n, said), file=sys.stderr)
                (self.state.get("units") or {}).pop(n, None)
                self.rule["last_start_at"] = now
            else:
                self._start_refused(n, w, was, now, said)
            if self._close() and refused and was is None:
                self.writer.up.discard(w)

    def _start_refused(self, n, w, was, now, said):
        self._held(self.verdict.starts, n, said)
        self.rc = 1
        pending = self.state["guard"]["pending_vms"]
        pending.pop(w)
        if was is not None:   # an earlier start of it, not settled yet
            pending[w] = was
        self.state["requests"].pop(n)
        self.rule["boot_at"].pop(n)
        self.rule["failed_until"][n] = now + REFUSED_S
        live.wake_failed(self.state, n)
        live.queue_alarm(self.state, "start failed: " + n, said)

    def _observe(self, n, w, vm):
        """What a describe says right after the start, or that it says nothing: the next recheck judges N's account by it."""
        asked_at = self.clock()
        st, why = self.b.describe(vm)
        st = rule.canonical({w: st})[w]
        evidence.update_one_observation(self.state["guard"]["observations"], w, st, asked_at)
        self.ev["statuses"][n] = self.ev["statuses_by_where"][w] = st
        if st is None:
            self.ev["desc_whys"].append("%s: %s" % (n, why or "no state reads"))
        return st


def adapter(b, a, snap, clock=time.time):
    """The MOVE of burst_tick.run() for SNAP, the snapshot that run() is given: the call-offs, then the starts."""
    def move(decision, ev, writer):
        got = Admissions(b, a, snap, decision, ev, writer, clock)
        got.calloffs()
        got.starts()
        return got
    return move

"""step_timeline's cases (queue-root-cause S22), on rows as step_capture hands them over; run by step-report.sh."""
import collections
import copy
import sys
import unittest

sys.path.insert(0, sys.argv[1])
import step_capture as sc  # noqa: E402
import step_timeline as st  # noqa: E402
from step_report import Row  # noqa: E402

T0 = 1798156800 + 86400 - 5   # five seconds before a UTC midnight
A, B = "a" * 40, "b" * 40
BRANCH = "claude/x/2026-12-25-t"


class Log:
    """The rows of one key, written as the queue and attempts.py write them."""

    def __init__(self, entry="e1", branch=BRANCH, scope=None, store="fleet", repo="alpha", job="j1"):
        self.entry, self.branch, self.scope, self.store, self.repo = entry, branch, scope, store, repo
        self.job = job
        self.rows, self.n, self.uid, self.state = {k: [] for k in sc.KINDS}, 0, 0, None

    def add(self, source, at, key="alpha--t", /, **line):
        t = {"t": at} if source == "attempts" else {"at": at}
        self.rows[source].append(Row(self.scope, self.store, self.repo, key, {**t, **line}))
        return self

    def move(self, at, move, state, actor="session", op_id=None, **kw):
        self.uid += 1
        kw = {"was": self.state, **kw} if move == "word" else kw
        kw = {k: v for k, v in {"id": self.entry, "job_id": self.job, **kw}.items() if v is not None}
        self.state = state if move not in ("held", "depart") else self.state
        return self.add("moves", at, uid="u%d" % self.uid, op_id=op_id or "o%d" % self.uid, move=move, state=state, actor=actor, **kw)

    def put(self, at, actor, entry="e1", tip=None, op="put", **kw):
        one = {"op_id": "put-%s" % entry, "op": op}
        if self.state is not None:
            self.move(at, "depart", self.state, actor, action="replaced", next_id=entry, branch=self.branch, **one)
        self.entry = entry
        return self.move(at, "put", "queued", actor, branch=self.branch, repo=self.repo, **({"tip": tip} if tip else {}), **one, **kw)

    def claim(self, at):
        self.n += 1
        return self.move(at, "claim", "claimed", "sweep", n=self.n)

    def receipt(self, at, event, n=None, **kw):
        lease = self.n if n is None else n
        return self.add("attempts", at, "", **{"event": event, "attempt": "t%d" % lease, "job_id": self.job, "lease_n": lease,
                                               "branch": self.branch, "kind": "build", **kw})

    def start(self, at, actor, tip, confirmed=True):
        self.claim(at).receipt(at + 1, "attempt", actor=actor)
        if confirmed:
            self.receipt(at + 2, "confirmed", actor=actor, tip=tip)
        return self.move(at + 3, "start", "running", lease=self.n)

    def park(self, at, tip=None, **kw):
        kw = {"op": "settle", "word": "settle", "park_code": "cap-review", "entry_kind": "build", **kw}
        return self.move(at, "word", "parked", lease=self.n, **({"tip": tip} if tip else {}), **kw)

    def direct(self, at, event, **kw):
        """A receipt of a run no queue took."""
        self.rows["attempts"].append(Row(None, "direct", "alpha", "", {
            "t": at, "event": event, "attempt": "d", "branch": BRANCH, "kind": "finish", "actor": "person", "store": "direct", **kw}))
        return self

    def refused(self, at, state="parked", **kw):
        self.receipt(at, "failed", outcome="refused", gate="no-branch")
        return self.move(at, "word", state, lease=self.n, op="settle", word="settle", **kw)


def steps(*logs, cutoff=T0 + 10 * 86400):
    rows = {k: sorted((r for g in logs for r in g.rows[k]), key=lambda r: sc.stamp(r.line)) for k in sc.KINDS}
    return st.build(sc.Read(rows, [], {}, [], []), cutoff)


def ran(at=T0 - 7200):
    """A build put by a session, which ran and parked at A at T0."""
    return Log().put(at, "session", tip=A).start(at + 60, "session", A).receipt(T0, "ended", outcome="failed", gate="cap-review", end_tip=A).park(T0, A)


class Timeline(unittest.TestCase):
    def one(self, *logs, **kw):
        got = steps(*logs, **kw)
        self.assertEqual(len(got), 1)
        return got[0]

    def ends(self, step):
        return [(s.at - T0, s.end and (s.end.how, s.end.actor, s.end.at - T0), s.unchanged()) for s in step.stops]

    def test_a_refused_retry_then_a_person_s_start_is_one_stop_the_person_s(self):
        for back in ("parked", "queued"):
            with self.subTest(back=back):
                log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).receipt(T0 + 361, "attempt", actor="tick")
                log.refused(T0 + 370, back, **({"tip": A} if back == "parked" else {}))
                log.put(T0 + 6 * 3600, "person", "e3", B).start(T0 + 6 * 3600 + 60, "person", B)
                step = self.one(log)
                self.assertEqual(self.ends(step), [(0, ("wake", "person", 6 * 3600), False)])
                self.assertEqual(collections.Counter(t.actor for t in step.runs), {"session": 1, "person": 1})
                self.assertEqual([t.gate for t in step.tries if t.failed], ["no-branch"])
                self.assertTrue(step.stops[0].qualifies(T0 + 86400))
                self.assertEqual(step.unseen, [])

    def test_a_wake_stands_until_it_is_shown_to_come_to_nothing(self):
        def woken(state, receipt=True, **kw):
            log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360)
            return log.refused(T0 + 370, state) if receipt else log.move(T0 + 370, "word", state, op="settle", lease=2)
        self.assertEqual(self.ends(self.one(woken("parked"))), [(0, None, None)])
        tick, person = ("wake", "tick", 300), ("wake", "person", 900)
        unstart = ran().put(T0 + 300, "tick", "e2", A).start(T0 + 360, "tick", A, confirmed=False)
        unstart.receipt(T0 + 370, "failed", outcome="unstart").move(T0 + 371, "word", "queued", op="requeue", lease=2, job_id=None)   # it names no job
        waiting = ran().put(T0 + 300, "tick", "e2", A)
        direct = ran().put(T0 + 300, "tick", "e2", A)
        direct.rows["attempts"].append(Row(None, "direct", "alpha", "", {"t": T0 + 400, "event": "failed", "attempt": "d", "branch": BRANCH}))
        for name, log, want in (("refused", woken("queued"), person), ("no receipt", woken("queued", False), person), ("unstart", unstart, person),
                                ("waiting", waiting, tick), ("a direct one failed", direct, tick)):
            with self.subTest(name=name):
                log.put(T0 + 900, "person", "e3", B).start(T0 + 960, "person", B)
                self.assertEqual(self.ends(self.one(log))[0][1], want)

    def test_a_finish_result_its_event_card_and_park_are_one_stop_over_midnight(self):
        log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A)
        log.receipt(T0, "ended", kind="finish", outcome="stopped", gate="G1r", end_tip=B)
        log.move(T0, "depart", "running", action="tombstoned", branch=BRANCH, tip=B).move(T0 + 1, "word", "ended", op="settle", word="settle")
        log.add("queue", T0 + 4, event="finished", key="fleet:alpha--t", gate="G1r", tip=B)
        log.park(T0 + 6, B, op="finish-result", word="finish-result", gate="G1r", park_code="stopped", entry_kind="finish")
        log.add("queue", T0 + 9, event="card", card="queue-parked", key="fleet:alpha--t", tip=B)
        log.move(T0 + 60, "set", "parked", op="set", tip=B).move(T0 + 90, "set", "parked", op="finish-result", word="finish-result")
        stop, = self.one(log).stops
        self.assertEqual((stop.at, stop.tip, stop.gate, stop.kind, stop.end), (T0 + 6, B, "G1r", "finish", None))

    def test_attempts_a_second_apart_stay_two(self):
        log = ran().put(T0 + 1, "tick", "e2", A).start(T0 + 1, "tick", A).park(T0 + 5, A)
        log.receipt(T0 + 4, "attempt", attempt="other").receipt(T0 + 4, "confirmed", attempt="other", actor="tick")
        step = self.one(log)
        self.assertEqual(len(step.runs), 3)
        self.assertEqual(self.ends(step), [(0, ("wake", "tick", 1), True), (5, None, None)])

    def test_what_moves_nothing_ends_no_stop(self):
        log = ran().move(T0 + 60, "held", "parked", "person", id="e9", held="next", live_id="e1")
        log.move(T0 + 90, "set", "parked", "person", op="raise")
        self.assertEqual(self.ends(self.one(log)), [(0, None, None)])

    def test_how_a_stop_ends(self):
        def ended(**kw):
            return lambda g: g.move(T0 + 60, "word", "done", "person", **kw)
        for want, do in {
                ("cancelled", "person", None): ended(op="cancel", road="cancelled"),
                ("landed", "person", None): ended(op="prove", road="landed"),
                ("wake", "sweep", True): lambda g: g.move(T0 + 60, "word", "queued", "sweep", op="unpark", tip=A),
                ("wake", "sweep", None): lambda g: g.move(T0 + 60, "word", "queued", "person", op="settle", word="evidence-unpark"),
                ("wake", "person", None): lambda g: g.put(T0 + 60, "person", "e2", op="resume"),
                ("cancelled", "session", None): lambda g: g.move(T0 + 60, "depart", "parked", action="removed", op="remove")}.items():
            with self.subTest(want=want):
                step = self.one(do(ran()))
                self.assertEqual(self.ends(step), [(0, (want[0], want[1], 60), want[2])])
                self.assertEqual(step.stops[0].qualifies(T0 + 86400), want[:2] == ("wake", "person"))

    def test_a_cancel_after_a_wake_ends_the_stop_only_where_the_wake_was_tried_in_vain(self):
        for tried, want in ((False, ("wake", "tick", 60)), (True, ("cancelled", "person", 900))):
            log = ran().put(T0 + 60, "tick", "e2", A)
            if tried:
                log.claim(T0 + 90).refused(T0 + 100, "queued")
            log.move(T0 + 900, "word", "done", "person", op="cancel", road="cancelled")
            self.assertEqual(self.ends(self.one(log))[0][1], want)

    def test_a_run_no_queue_took_ends_a_stop_and_makes_one(self):
        log = ran().direct(T0 + 60, "attempt").direct(T0 + 61, "confirmed", tip=B).direct(T0 + 900, "ended", outcome="stopped", gate="G11", end_tip=B)
        step = self.one(log)
        self.assertEqual(self.ends(step), [(0, ("restart", "person", 61), False), (900, None, None)])
        self.assertEqual((step.stops[1].gate, step.stops[1].tip), ("G11", B))
        log.rows["attempts"][-1].line.update(outcome="cap", gate="cap")
        self.assertEqual(self.one(log).stops[1].gate, "cap")
        log.rows["attempts"][-1].line.update(outcome="relayed", gate=None)
        self.assertEqual([s.gate for s in self.one(log).stops], ["cap-review", "ask"])
        log.rows["attempts"][-1].line.update(outcome="failed")   # at no gate
        self.assertEqual(len(self.one(log).stops), 1)
        log.rows["attempts"][-1].line["outcome"] = "lease-lost"   # another host carries it on
        self.assertEqual(len(self.one(log).stops), 1)
        log.move(T0 + 900, "set", "parked", op="finish-result", word="finish-result", tip=B)   # the queue heard of it: a parked entry's set
        self.assertEqual([s.at - T0 for s in self.one(log).stops], [0, 900])

    def test_an_old_entry_s_departure_or_re_mark_leaves_a_later_run_s_stop_alone(self):
        def later(log):
            return log.direct(T0 + 7201, "confirmed", tip=B).direct(T0 + 9000, "ended", outcome="stopped", gate="G11", end_tip=B)
        done = later(ran().move(T0 + 60, "word", "done", "person", op="cancel"))
        done.move(T0 + 9600, "depart", "done", "person", action="replaced", next_id="e2", op="put", proof={"road": "cancelled"})
        self.assertEqual(self.ends(self.one(done))[1:], [(9000, None, None)])
        log = Log(job="j0").put(T0 - 900, "session", tip=A, kind="finish").direct(T0 - 60, "confirmed", tip=B)
        log.direct(T0, "ended", outcome="stopped", gate="G11", end_tip=B).claim(T0 + 60).refused(T0 + 70, "ended")   # a queued landing it ran beside
        log.move(T0 + 7000, "word", "parked", "sweep", op="set", park_code="finish-pending", tip=A)
        self.assertEqual([(s.at - T0, s.gate, s.tip, s.end) for s in self.one(log).stops], [(0, "G11", B, None)])
        done.entry = "e2"
        self.assertEqual(self.ends(self.one(done.move(T0 + 9600, "put", "queued", "person", branch=BRANCH, tip=B)))[1:], [(9000, ("wake", "person", 9600), True)])
        log = later(ran()).move(T0 + 9100, "set", "parked", "sweep", op="set", park_code="launch-declined")
        self.assertEqual([s.gate for s in self.one(log).stops], ["cap-review", "G11"])
        for state in ("parked", "ended"):   # and so does its removal
            log = later(ran() if state == "parked" else Log().put(T0 - 900, "session").move(T0, "word", "ended", op="settle"))
            log.move(T0 + 86400, "depart", state, "sweep", action="removed", op="remove")
            self.assertEqual(self.ends(self.one(log))[-1], (9000, None, None))

    def test_a_stop_goes_with_the_entry_that_takes_its_key(self):
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).refused(T0 + 370, "queued")
        log.move(T0 + 900, "depart", "done", "person", action="removed", op="expire", proof={"road": "cancelled"})   # the word that said so is lost
        self.assertEqual(self.ends(self.one(log)), [(0, ("cancelled", "person", 900), None)])
        log = ran().move(T0 + 300, "depart", "parked", "tick", action="replaced", next_id="e2", op="put", branch=BRANCH)   # as is e2's put
        log.entry = "e2"
        log.move(T0 + 900, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"})
        self.assertEqual(self.ends(self.one(log)), [(0, ("landed", "sweep", 900), None)])
        log = Log().direct(T0 - 60, "confirmed", tip=A).direct(T0, "ended", outcome="stopped", gate="G11", end_tip=A)   # no entry's stop, until a put
        log.put(T0 + 300, "tick", "e2", A).claim(T0 + 360).refused(T0 + 370, "queued")
        log.move(T0 + 900, "depart", "done", "person", action="removed", op="expire", proof={"road": "cancelled"})
        self.assertEqual(self.ends(self.one(log)), [(0, ("cancelled", "person", 900), None)])

    def test_a_person_s_own_run_after_a_refused_wake_is_the_restart(self):
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).refused(T0 + 370, "queued").direct(T0 + 21601, "confirmed", tip=B)
        self.assertEqual(self.ends(self.one(log)), [(0, ("restart", "person", 21601), False)])
        log = ran().put(T0 + 300, "tick", "e2", A).direct(T0 + 21601, "confirmed", tip=B)   # nothing refused it
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "tick", 300), True)])
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).refused(T0 + 370, "queued").start(T0 + 400, "sweep", A)
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "tick", 300), True)])   # the put's own second try

    def test_a_claim_that_ran_nothing_is_vain_whatever_state_it_leaves(self):
        def tried():
            return ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).receipt(T0 + 369, "failed", outcome="refused", gate="no-branch")
        log = tried().move(T0 + 370, "word", "ended", op="settle", lease=2).put(T0 + 430, "person", "e3", B).start(T0 + 500, "person", B)
        self.assertEqual(self.ends(self.one(log))[0], (0, ("wake", "person", 430), False))
        for op, more, how in (("settle", {"road": "landed"}, "landed"), ("cancel", {}, "cancelled")):
            log = tried().move(T0 + 370, "word", "done", "person", op=op, lease=2, **more)
            self.assertEqual(self.ends(self.one(log)), [(0, (how, "person", 370), None)])
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).move(T0 + 370, "word", "landing", op="settle", lease=2)   # it launched
        self.assertEqual(self.ends(self.one(log.move(T0 + 900, "word", "done", "person", op="cancel"))), [(0, ("wake", "tick", 300), True)])

    def test_an_answer_held_behind_a_claimed_retry_is_the_wake_once_it_takes_over(self):
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360)
        log.move(T0 + 365, "set", "claimed", "person", op="resume", fields=["replace"], tip=B)
        log.receipt(T0 + 369, "failed", outcome="refused", gate="no-branch")
        log.move(T0 + 370, "depart", "claimed", action="replaced", next_id="e3", op="settle", proof={"road": "superseded"})
        log.entry = "e3"
        log.move(T0 + 370, "word", "queued", was="claimed", op="settle", lease=2, job_id="j3", ended_job="j1")
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "person", 370), False)])

    def test_a_landing_that_stopped_is_a_stop_from_its_end_whatever_comes_next(self):
        def ended(told=26, **kw):   # its receipt is written some seconds after the ledger's line
            log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A).move(T0, "word", "ended", op="settle", lease=1)
            return log.receipt(T0 + told, "ended", **{"kind": "finish", "outcome": "stopped", "gate": "G1r", "end_tip": B, **kw})
        for at in (10, 3700):
            step = self.one(ended().put(T0 + at, "person", "e2", A))
            self.assertEqual(self.ends(step), [(0, ("wake", "person", at), False)])
            self.assertEqual((step.stops[0].gate, step.stops[0].kind, step.unseen), ("G1r", "finish", []))
        self.assertEqual(self.one(ended(outcome="launched", gate="").put(T0 + 3700, "person", "e2", A)).stops, [])
        self.assertEqual(self.ends(self.one(ended().move(T0 + 60, "word", "done", "person", op="cancel"))), [(0, ("cancelled", "person", 60), None)])
        log = ended().direct(T0 + 60, "confirmed", tip=B)
        self.assertEqual(self.ends(self.one(log.put(T0 + 7300, "tick", "e2", B))), [(0, ("restart", "person", 60), True)])
        log = ended().move(T0 + 40, "word", "parked", op="finish-result", word="finish-result", gate="G1r", tip=B)
        self.assertEqual(self.ends(self.one(log)), [(40, None, None)])   # timed from its park, once there is one
        log = ended().put(T0 + 60, "tick", "e2", B).claim(T0 + 70).refused(T0 + 80)
        self.assertEqual(self.ends(self.one(log)), [(0, None, None)])   # which another entry's park is not

    def test_a_landing_s_stop_reads_the_same_with_its_receipt_and_without(self):
        def landing(receipt, code=None, result=None, kind="finish"):
            log = Log().put(T0 - 900, "person", tip=A, kind="finish").start(T0 - 800, "person", A).move(T0, "word", "ended", op="settle", lease=1)
            if receipt:
                log.receipt(T0 + 26, "ended", kind=kind, actor="person", outcome="stopped", gate="G11", end_tip=B)
            if code:
                log.move(T0 + 600, "word", "parked", "sweep", op="set", park_code=code)
            if result:
                log.move(T0 + result, *(("set", "parked") if code else ("word", "parked")), op="finish-result", word="finish-result", gate="G11", tip=B)
            return self.one(log.put(T0 + 7000, "tick", "e2", B))
        for kw in ({"code": "finish-pending", "result": 5400}, {"code": "died", "result": 5400}, {"result": 30}, {"result": 30, "kind": "yard"}):
            with self.subTest(**kw):
                (got,), (want,) = landing(True, **kw).stops, landing(False, **kw).stops
                self.assertEqual((got.at, got.actor, got.kind, got.gate, got.tip), (want.at, want.actor, "finish", "G11", B))
                self.assertEqual((got.at - T0, want.kind), (600 if "code" in kw else 30, "finish"))
        for code in ("finish-pending", "died"):   # the result never came: the receipt's gate is all there is
            self.assertEqual([(s.at - T0, s.gate, s.tip) for s in landing(True, code).stops], [(600, "G11", B)])
        self.assertEqual([(s.at - T0, s.actor, s.kind) for s in landing(True, kind="yard").stops], [(0, "session", "finish")])   # put again unparked

    def test_a_landing_s_own_late_result_wakes_nothing(self):
        def parked(code):
            log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A).move(T0 - 600, "word", "ended", op="settle", lease=1)
            return log.move(T0, "word", "parked", "sweep", op="set", park_code=code)
        for code in ("finish-pending", "died"):
            for state in ("landing", "queued", "done"):
                step = self.one(parked(code).move(T0 + 7300, "word", state, op="finish-result", road="landed"))
                self.assertEqual((step.stops, step.unseen), ([], []))
        log = Log().put(T0 - 900, "person", tip=A, kind="finish").start(T0 - 800, "person", A).move(T0, "word", "ended", op="settle", lease=1)
        log.receipt(T0 + 26, "ended", kind="finish", outcome="stopped", gate="G11", end_tip=A)   # by a fault of its host: another takes it
        log.move(T0 + 30, "word", "queued", op="finish-result", word="finish-result").start(T0 + 900, "person", A)
        self.assertEqual(self.one(log).stops, [])
        log = ran().put(T0 + 60, "tick", "e2", A).claim(T0 + 70).move(T0 + 80, "word", "parked", "sweep", op="set", park_code="died")
        self.assertEqual(self.ends(self.one(log.move(T0 + 90, "word", "landing", op="finish-result"))), [(0, ("restart", "unknown", 90), None)])

    def test_an_old_landing_s_result_is_not_a_newer_run_s_stop(self):
        def result(at):
            log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A).move(T0 - 600, "word", "ended", op="settle", lease=1)
            log.move(T0, "word", "parked", "sweep", op="set", park_code="finish-pending").direct(T0 + 100, "confirmed", tip=B)
            log.direct(T0 + 900, "ended", outcome="stopped", gate="G11", end_tip=B)
            return [(s.at - T0, s.gate) for s in self.one(log.move(T0 + at, "set", "parked", op="finish-result", word="finish-result", gate="G1r", tip=A)).stops]
        self.assertEqual((result(500), result(1000)), ([(0, "finish-pending"), (900, "G11")],) * 2)

        def after(outcome, *late, state="ended", receipt=False):
            """A direct run of 100 to 900 that ends so, over a landing that stood ended or parked, then LATE's word of that one."""
            log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A).move(T0, "word", "ended", op="settle", lease=1)
            log = log.receipt(T0, "ended", kind="finish", outcome="stopped", gate="G1r", end_tip=A) if receipt else log
            log = log.move(T0 + 50, "word", "parked", "sweep", op="set", park_code="finish-pending") if state == "parked" else log
            log.direct(T0 + 100, "confirmed", tip=B).direct(T0 + 900, "ended", **outcome, end_tip=B)
            at, move = late
            log.move(T0 + at, move, "parked", "sweep", op="finish-result", word="finish-result", gate="G1r", tip=A)
            step = self.one(log.move(T0 + 9000, "depart", "parked", "sweep", action="removed", op="remove"))
            self.assertEqual(step.unseen, [])
            return [(s.at - T0, s.gate, s.tip, bool(s.end)) for s in step.stops]
        stopped, launched = {"outcome": "stopped", "gate": "G11"}, {"outcome": "launched"}
        self.assertEqual(after(stopped, 960, "word"), [(900, "G11", B, False)])
        self.assertEqual(after(launched, 1000, "set", state="parked"), [(50, "finish-pending", None, True)])
        self.assertEqual(after(launched, 120, "word", receipt=True), [(0, "G1r", A, True)])
        self.assertEqual(after({"outcome": "lease-lost"}, 1000, "word"), [(1000, "G1r", A, True)])   # that one ended nothing
        log = ran().direct(T0 + 100, "confirmed", tip=B).direct(T0 + 900, "ended", outcome="stopped", gate="G11", end_tip=B)
        self.assertEqual(self.ends(self.one(log.move(T0 + 950, "word", "landing", op="finish-result")))[1:], [(900, None, None)])
        log = ran().direct(T0 + 100, "confirmed", tip=B).put(T0 + 200, "session", "e1", B).start(T0 + 300, "session", B)   # e1 again, after that run
        log.move(T0 + 1000, "word", "parked", "sweep", op="set", park_code="finish-pending")
        log.move(T0 + 1010, "set", "parked", op="finish-result", word="finish-result", gate="G1r", tip=B)
        self.assertEqual([(s.at - T0, s.gate) for s in self.one(log).stops], [(0, "cap-review"), (1000, "G1r")])

    def test_each_start_of_one_claim_is_judged_by_its_own_try(self):
        def twice(first, *second):
            log = ran().put(T0 + 60, "tick", "e2", A).claim(T0 + 70)
            log.receipt(T0 + 71, "attempt").receipt(T0 + 72, first).move(T0 + 73, "start", "running", lease=2).move(T0 + 80, "set", "claimed", op="unstart", lease=2)
            for i, event in enumerate(second):
                log.receipt(T0 + 81 + i, event, attempt="t2b")
            return self.one(log.move(T0 + 90, "start", "running", lease=2)).unread
        self.assertEqual(twice("confirmed", "attempt"), [T0 + 90])
        self.assertEqual(twice("failed", "attempt"), [T0 + 90])
        self.assertEqual(twice("failed", "attempt", "confirmed"), [])
        log = ran().put(T0 + 60, "tick", "e2", A).claim(T0 + 70).move(T0 + 80, "start", "running", lease=2).receipt(T0 + 95, "confirmed")
        self.assertEqual(self.one(log).unread, [])   # its first receipt is lost

    def test_a_run_whose_start_line_is_lost_still_parts_two_stops(self):
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).move(T0 + 9000, "word", "parked", was="running", op="settle", lease=2, tip=B, park_code="ask")
        step = self.one(log)
        self.assertEqual((self.ends(step), step.unread), ([(0, ("wake", "tick", 300), True), (9000, None, None)], [T0 + 9000]))
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).move(T0 + 8000, "held", "running", "session", id="e3", held="next", live_id="e2", tip=B)
        log.move(T0 + 9000, "depart", "running", action="replaced", next_id="e3", op="settle", proof={"road": "superseded"})   # it hands its key on
        step = self.one(log)
        self.assertEqual((self.ends(step), step.unread), ([(0, ("wake", "tick", 300), True)], [T0 + 9000]))
        log = ran().put(T0 + 300, "tick", "e2", A).start(T0 + 360, "tick", A, confirmed=False).claim(T0 + 5000)   # and the first run's end
        self.assertEqual(self.one(log.move(T0 + 9000, "word", "parked", was="running", op="settle", lease=3)).unread, [T0 + 363, T0 + 9000])

    def test_a_word_that_names_no_lease_is_read_with_its_claim_s_tries(self):
        def lost():   # the start line, of a claim that has its receipts
            return ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360)
        step = self.one(lost().receipt(T0 + 362, "confirmed", actor="tick", tip=A).move(T0 + 5000, "word", "waiting", was="running"))
        self.assertEqual((len(step.runs), step.unread), (2, []))
        log = lost().receipt(T0 + 370, "failed", outcome="unstart").move(T0 + 371, "word", "waiting", was="running")
        log.move(T0 + 400, "word", "queued", op="settle", lease=2).put(T0 + 9000, "person", "e3", B)
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "person", 9000), False)])

    def test_a_landing_that_took_a_key_over_is_judged_by_its_own_parks(self):
        log = ran().put(T0 + 60, "tick", "e2", A).claim(T0 + 70).move(T0 + 370, "depart", "claimed", action="replaced", next_id="e3", op="settle")
        log.entry = "e3"
        log.move(T0 + 370, "word", "queued", "person", was="claimed", op="settle", lease=2, ended_job="j1", job_id="j3")
        log.move(T0 + 5000, "word", "parked", "sweep", op="set", park_code="unclaimed").move(T0 + 6000, "word", "queued", "person", op="unpark", tip=A)
        log.start(T0 + 6060, "person", A).move(T0 + 10000, "word", "ended", op="settle", lease=2)
        log.move(T0 + 10600, "word", "parked", "sweep", op="set", park_code="finish-pending").move(T0 + 11000, "word", "landing", op="finish-result")
        step = self.one(log)
        self.assertEqual((self.ends(step), step.unseen), ([(0, ("wake", "person", 6000), True)], []))

    def test_a_direct_run_beside_the_queue_keeps_its_own_word(self):
        log = Log().direct(T0, "confirmed", tip=A).put(T0 + 200, "tick", "e2", A).claim(T0 + 210).refused(T0 + 220, park_code="refused-for-good")
        log.direct(T0 + 7200, "ended", outcome="stopped", gate="G11", end_tip=B).put(T0 + 9000, "person", "e3", B)
        step = self.one(log)
        self.assertEqual((self.ends(step), step.stops[0].gate), ([(220, ("wake", "person", 9000), True)], "G11"))
        for code, road, end in (("tip-held", "superseded", None), ("cap-review", "superseded", ("superseded", "sweep", 2000)),
                                ("tip-held", "landed", ("landed", "sweep", 2000))):   # a tip that moved; a pull request closed, or merged
            log = Log().put(T0 - 900, "session", tip=A).start(T0 - 800, "session", A).park(T0, A, park_code=code)
            log.direct(T0 + 100, "confirmed", tip=B).direct(T0 + 900, "ended", outcome="stopped", gate="G11", end_tip=B)
            self.assertEqual(self.ends(self.one(log.move(T0 + 2000, "word", "done", "sweep", op="prove", road=road)))[1:], [(900, end, None)])

    def test_a_direct_run_with_an_end_alone_ran(self):
        log = ran().direct(T0 + 900, "ended", kind="remedy", outcome="remedied", end_tip=B)
        self.assertEqual(self.ends(self.one(log)), [(0, ("restart", "person", 900), None)])
        log = Log().direct(T0 - 60, "confirmed", tip=A).direct(T0, "ended", outcome="stopped", gate="G11", end_tip=B)
        log.direct(T0 + 6000, "ended", attempt="d2", kind="vendor", outcome="held", gate="merge", end_tip=A)
        self.assertEqual([(s.at - T0, s.gate, s.tip) for s in self.one(log).stops], [(0, "G11", B), (6000, "merge", A)])
        log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A).move(T0, "word", "ended", op="settle", lease=1)
        log.receipt(T0, "ended", kind="finish", outcome="stopped", gate="G1r", end_tip=A).direct(T0 + 900, "ended", kind="vendor", outcome="clean")
        log.move(T0 + 960, "word", "parked", op="finish-result", word="finish-result", gate="G1r", tip=A)   # the landing's late result
        self.assertEqual(self.ends(self.one(log)), [(0, ("restart", "person", 900), None)])

    def test_a_landing_that_ended_while_a_launcher_s_own_work_ran_keeps_its_late_result(self):
        for began, want in ((-60, [(960, "G1r", A)]), (60, [])):   # before the landing ended, and after it
            log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A).move(T0, "word", "ended", op="settle", lease=1)
            log.direct(T0 + began, "attempt", kind="vendor").direct(T0 + 900, "ended", kind="vendor", outcome="clean")
            log.move(T0 + 960, "word", "parked", op="finish-result", word="finish-result", gate="G1r", tip=A)
            self.assertEqual([(s.at - T0, s.gate, s.tip) for s in self.one(log).stops], want)

    def test_a_run_whose_claim_and_start_are_lost_is_not_judged_by_the_claim_before_it(self):
        def ended(**lease):
            log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).receipt(T0 + 370, "failed", outcome="refused", gate="no-branch")
            step = self.one(log.move(T0 + 9000, "word", "parked", was="running", op="settle", tip=B, park_code="ask", **lease))
            return self.ends(step), step.unread
        self.assertEqual(ended(lease=3), ([(0, ("wake", "tick", 300), True), (9000, None, None)], [T0 + 9000]))
        self.assertEqual(ended(), ([(0, None, None)], []))   # it names none: the claim that was refused is all there is

    def test_a_run_no_receipt_tells_of_is_unknown(self):
        log = ran().put(T0 + 60, "tick", "e2").claim(T0 + 70).move(T0 + 80, "start", "running", lease=2).park(T0 + 900)
        step = self.one(log)
        self.assertEqual((step.unread, len(step.runs)), ([T0 + 80], 1))
        self.assertEqual(self.ends(step), [(0, ("wake", "tick", 60), None), (900, None, None)])
        log = ran().put(T0 + 60, "tick", "e2").start(T0 + 70, "tick", A, confirmed=False)   # it has an attempt, and no word since
        self.assertEqual(self.one(log).unread, [T0 + 73])

    def test_the_cutoff_hides_what_came_later(self):
        log = ran().put(T0 + 7200, "person", "e2", B).start(T0 + 7300, "person", B)
        step = self.one(log, cutoff=T0 + 7200)
        self.assertEqual((self.ends(step), len(step.runs), step.stops[0].wait(T0 + 7200)), ([(0, None, None)], 1, 7200))
        for at, over in ((T0 + 3600, False), (T0 + 3601, True)):
            self.assertEqual(self.one(ran(), cutoff=at).stops[0].qualifies(at), over)

    def test_a_vendor_launcher_s_own_work_is_no_start_and_no_failure(self):
        log = ran().put(T0 + 60, "tick", "e2", A).claim(T0 + 70).receipt(T0 + 80, "ended", outcome="failed", gate="merge", end_tip=B)
        step = self.one(log.park(T0 + 90, park_code="merge"))
        self.assertEqual(self.ends(step), [(0, ("wake", "tick", 60), True), (90, None, None)])
        self.assertEqual((step.stops[1].tip, len(step.runs), [t for t in step.tries if t.failed]), (B, 1, []))
        log.move(T0 + 95, "set", "parked", op="finish-result", word="finish-result", lease=2)
        self.assertEqual(len(self.one(log).stops), 2)
        log = ran().put(T0 + 60, "tick", "e2", A).claim(T0 + 70).receipt(T0 + 71, "attempt", kind="vendor")
        for was in ("claimed", "running"):   # its start is on a line, or lost
            woken = copy.deepcopy(log)
            if was == "running":
                woken.move(T0 + 72, "start", "running", lease=2)
            woken.receipt(T0 + 80, "ended", outcome="remedied").move(T0 + 90, "word", "queued", op="settle", lease=2).put(T0 + 900, "person", "e3", B)
            step = self.one(woken)
            self.assertEqual((self.ends(step)[0][1], step.unread), (("wake", "tick", 60), []))
            woken.claim(T0 + 960).refused(T0 + 970)   # a new stop: the merge was made
            self.assertEqual(self.ends(self.one(woken)), [(0, ("wake", "tick", 60), True), (970, None, None)])

    def test_a_start_whose_receipt_lost_its_confirmed_is_unread(self):
        log = Log().put(T0, "session").start(T0 + 60, "session", A, confirmed=False).receipt(T0 + 900, "ended", outcome="failed", gate="cap")
        step = self.one(log.park(T0 + 900, A))
        self.assertEqual((step.runs, step.unread, len(step.stops)), ([], [T0 + 63], 1))

    def test_a_run_that_parks_in_the_second_it_is_confirmed_ran(self):
        log = ran().put(T0 + 300, "tick", "e2", A).start(T0 + 361, "tick", A, confirmed=False).receipt(T0 + 370, "confirmed", actor="tick", tip=A)
        over = copy.deepcopy(log).park(T0 + 370, A)
        self.assertEqual(self.ends(self.one(over)), [(0, ("wake", "tick", 300), True), (370, None, None)])
        log.put(T0 + 370, "person", "e3", B)   # taken over then: its departure names no lease
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "tick", 300), True)])

    def test_a_stop_s_job_is_the_one_that_took_over(self):
        for claimed in (False, True):
            log = ran().put(T0 + 60, "tick", "e2", A).start(T0 + 70, "tick", A)
            log.move(T0 + 900, "depart", "running", action="replaced", next_id="e3", op="settle", proof={"road": "superseded"})
            log.entry = "e3"
            log.move(T0 + 900, "word", "queued", was="running", op="settle", lease=2, job_id="j3", ended_job="j1")
            log.job = "j3"
            log = log.claim(T0 + 910) if claimed else log
            log.move(T0 + 9000, "word", "parked", "sweep", op="set", park_code="unclaimed", job_id=None)
            self.assertEqual([s.job for s in self.one(log).stops], ["j1", "j3"])

    def test_a_yard_that_goes_back_to_finish_is_no_stop_of_its_own(self):
        log = Log().put(T0, "tick", tip=A, kind="finish").claim(T0 + 1).receipt(T0 + 4, "attempt", kind="finish")   # stamped late
        log.receipt(T0 + 3, "confirmed", kind="yard").move(T0 + 3, "start", "running", lease=1)
        log.receipt(T0 + 9, "ended", kind=None, outcome="handed-back", gate="yard-declined")
        log.receipt(T0 + 10, "attempt", attempt="f", kind="finish").receipt(T0 + 11, "confirmed", attempt="f", kind="finish")
        step = self.one(log.park(T0 + 90, A, gate="G4", entry_kind="finish"))
        self.assertEqual(([t.kind for t in step.runs], [s.gate for s in step.stops]), (["yard", "finish"], ["G4"]))

    def test_a_step_is_joined_by_its_branch_its_job_and_its_links_alone(self):
        other = Log("e5", "claude/x/2026-12-26-t", job="j5").put(T0 + 60, "person", "e5", B)   # the same key, an hour's topic: no link
        self.assertEqual(len(steps(ran(), other)), 2)
        redo = ran()
        redo.branch = "claude/x/2026-12-26-t"
        redo.put(T0 + 60, "person", "e2", B)
        step = self.one(redo)
        self.assertEqual(self.ends(step), [(0, ("wake", "person", 60), False)])
        done = ran().move(T0 + 30, "word", "done", "person", op="cancel", road="cancelled")
        done.put(T0 + 60, "person", "e2", B)
        done.rows["moves"][-1].line["job_id"] = "j2"
        done.rows["moves"][-1].line["branch"] = "claude/x/2026-12-26-t"   # over a finished entry: other work under its key
        self.assertEqual(len(steps(done)), 2)
        for change in ({"scope": "vault"}, {"repo": "beta"}):
            twin = Log("e5", job="j5", **change).put(T0 + 60, "person", "e5", B)
            self.assertEqual([len(s.stops) for s in steps(ran(), twin)], [1, 0])
        log = ran()   # receipts of a worktree that is gone, whose repo reads as nothing the ledger knows
        log.rows["attempts"] = [r._replace(repo="gone-wt") for r in log.rows["attempts"]]
        self.assertEqual(len(self.one(log).runs), 1)

    def test_a_job_whose_lines_are_lost_stays_one_step_and_says_what_is_unknown(self):
        log = ran()   # its next put is on no line, and no receipt tells of the start
        log.entry = "e2"
        log.claim(T0 + 60).move(T0 + 7200, "start", "running", lease=2).park(T0 + 9000)
        step = self.one(log)
        self.assertEqual(self.ends(step), [(0, ("restart", "unknown", 7200), None), (9000, None, None)])
        self.assertEqual((step.unread, step.unseen), ([T0 + 7200], []))
        log.put(T0 + 9100, "tick", "e3").start(T0 + 9200, "tick", A)
        log.state = "parked"   # and its park is on none
        step = self.one(log.move(T0 + 9900, "word", "done", "person", op="cancel"))
        self.assertEqual((len(step.stops), step.unseen), (2, [T0 + 9900]))
        log = ran().move(T0 + 60, "word", "queued", "tick", op="unpark").start(T0 + 70, "tick", A)
        log.state = "parked"   # the same entry's second park
        self.assertEqual(self.one(log.move(T0 + 9900, "word", "done", "person", op="cancel")).unseen, [T0 + 9900])
        log = ran().put(T0 + 60, "tick", "e2").claim(T0 + 70).receipt(T0 + 75, "failed", lease_n=None).move(T0 + 80, "start", "running")
        self.assertEqual(self.one(log).unread, [T0 + 80])   # neither says which claim it is of
        for action, road in (("removed", "landed"), ("replaced", "cancelled")):
            step = self.one(ran().move(T0 + 60, "depart", "done", "sweep", action=action, op="expire", proof={"road": road}))
            self.assertEqual(self.ends(step), [(0, (road, "sweep", 60), None)])

    def test_a_replacement_held_behind_a_retry_is_the_wake_once_it_takes_over(self):
        for back in ("claimed", "waiting"):
            log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360)
            log.move(T0 + 365, "held", "claimed", "person", id="e3", held="replace", live_id="e2", tip=B, job_id="j3")
            log.receipt(T0 + 371, "failed", outcome="refused", gate="no-branch")
            log.move(T0 + 370, "depart", back, action="replaced", next_id="e3", op="settle", proof={"road": "superseded"})
            log.entry = "e3"
            log.move(T0 + 370, "word", "queued", was=back, op="settle", lease=2, job_id="j3", ended_job="j1")
            log.put(T0 + 900, "tick", "e4", B).start(T0 + 21600, "tick", B)   # the refusal was the other's
            stop, = self.one(log).stops
            self.assertEqual((stop.end.how, stop.end.actor, stop.end.at, stop.unchanged()), ("wake", "person", T0 + 370, False))

    def test_a_held_put_or_an_answer_is_credited_once(self):
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360)
        log.move(T0 + 365, "held", "claimed", "person", id="e3", held="replace", live_id="e2", tip=B, job_id="j3")
        log.receipt(T0 + 369, "failed", outcome="refused").move(T0 + 370, "depart", "claimed", action="replaced", next_id="e3", op="settle")
        log.entry = "e3"
        log.move(T0 + 370, "word", "queued", was="claimed", op="settle", lease=2, job_id="j3", ended_job="j1").claim(T0 + 400)
        log.put(T0 + 1700, "tick", "e4", A).start(T0 + 1760, "tick", A)
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "tick", 1700), True)])
        log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).move(T0 + 365, "set", "claimed", "person", op="resume", fields=["replace"], tip=B)
        log.refused(T0 + 370, "queued").claim(T0 + 400).put(T0 + 1700, "tick", "e4", A).start(T0 + 1760, "tick", A)
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "tick", 1700), True)])

    def test_a_receipt_written_late_judges_its_own_wake_alone(self):
        for was in ("claimed", "running"):
            with self.subTest(was=was):
                log = ran().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).receipt(T0 + 361, "attempt")
                log.move(T0 + 370, "word", "queued", was=was, op="settle", lease=2).put(T0 + 380, "person", "e3", B)
                log.receipt(T0 + 415, "failed", outcome="detach", gate="screen", n=2).put(T0 + 900, "tick", "e4", B).start(T0 + 960, "person", B)
                self.assertEqual(self.ends(self.one(log))[0][1], ("wake", "person", 380))

    def test_a_question_relayed_is_a_stop_from_its_asking(self):
        def asked():
            log = Log().put(T0 - 900, "session", tip=A).start(T0 - 800, "session", A)
            return log.move(T0, "word", "relayed", op="settle", code="ask", lease=1, tip=A)
        log = asked().put(T0 + 6 * 3600, "person", "e2", A, op="resume")
        self.assertEqual(self.ends(self.one(log)), [(0, ("wake", "person", 6 * 3600), True)])
        log = asked().move(T0 + 86400, "word", "parked", "sweep", op="set", park_code="relayed").move(T0 + 86460, "word", "done", "person", op="cancel")
        step = self.one(log)
        self.assertEqual((self.ends(step), step.stops[0].gate, step.unseen), ([(0, ("cancelled", "person", 86460), None)], "ask", []))

    def test_a_stop_told_again_takes_the_better_reason_and_the_entry_s_kind(self):
        log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A)
        log.move(T0, "word", "parked", op="set", park_code="finish-pending")
        log.move(T0 + 9, "set", "parked", op="finish-result", word="finish-result", gate="G1r", tip=B)
        stop, = self.one(log).stops
        self.assertEqual((stop.at, stop.gate, stop.tip, stop.kind), (T0, "G1r", B, "finish"))
        for code in ("ask", "launch-declined", "no-handover"):
            log = ran().move(T0 + 51, "set", "parked", op="set", park_code=code)
            self.assertEqual([(s.gate, s.tip) for s in self.one(log).stops], [(code, A)])
        log = ran().move(T0 + 86400, "set", "parked", "sweep", op="branch-gone", word="branch-gone", park_code="branch-gone")
        self.assertEqual(self.one(log).stops[0].gate, "cap-review")
        log = ran().put(T0 + 60, "tick", "e2").claim(T0 + 61).refused(T0 + 70).move(T0 + 80, "set", "parked", op="set", park_code="launch-declined")
        self.assertEqual(self.one(log).stops[0].gate, "launch-declined")   # e2 holds the stop now
        for op in ("settle", "land"):   # a build that built is its own landing from there, parked by a line that names no kind
            log = Log().put(T0 - 900, "session", tip=A, kind="build").start(T0 - 800, "session", A)
            log.move(T0 - 60, "word", "queued", op=op, entry_kind="build", lease=1, **({"outcome": "built"} if op == "settle" else {}))
            self.assertEqual(self.one(log.move(T0, "word", "parked", "sweep", op="set", park_code="land")).stops[0].kind, "finish")
        log = ran().put(T0 + 60, "tick", "e2").claim(T0 + 61).refused(T0 + 70, park_code="refused-for-good")
        self.assertEqual(self.one(log).stops[0].gate, "cap-review")   # a refusal has no gate of its own

    def test_a_vendor_s_build_is_a_build(self):
        log = Log().put(T0, "session", tip=A).claim(T0 + 1).receipt(T0 + 2, "confirmed", kind="vendor")
        self.assertEqual([t.kind for t in self.one(log).runs], ["build"])

    def test_an_entry_carried_to_another_store_is_no_wake(self):
        there = Log("e1", store="scope=ab", scope="vault")
        there.uid, there.state = 50, "parked"
        here = ran()
        here.rows = {k: [r._replace(scope="vault") for r in rows] for k, rows in here.rows.items()}
        there.move(T0 + 60, "put", "queued", "sweep", branch=BRANCH, repo="alpha")
        self.assertEqual(self.ends(self.one(here, there)), [(0, None, None)])
        log = ran().move(T0 + 60, "depart", "parked", "sweep", action="removed", op="remove", proof={"road": "transferred"})
        self.assertEqual(self.ends(self.one(log)), [(0, None, None)])

    def test_a_landed_step_whose_waiting_next_took_the_key_was_not_woken(self):
        for proof in (None, {"road": "superseded"}):   # of the same job, and of another
            log = ran().move(T0 + 60, "depart", "parked", "person", action="replaced", next_id="e2", op="prove", proof=proof)
            log.entry = "e2"
            step = self.one(log.move(T0 + 60, "word", "queued", "person", op="prove"))
            self.assertEqual((self.ends(step), step.unseen), ([(0, ("landed", "person", 60), None)], []))

    def test_a_park_older_than_the_log_is_said(self):
        log = Log()
        log.state = "parked"
        step = self.one(log.put(T0, "person", "e2", B))
        self.assertEqual((step.stops, step.unseen), ([], [T0]))
        log = Log()
        log.state = "relayed"   # and the sweep's park of it says the same one again
        step = self.one(log.move(T0, "word", "parked", "sweep", op="set", park_code="relayed").put(T0 + 60, "person", "e2", B))
        self.assertEqual((step.stops, step.unseen), ([], [T0 + 60]))

    def test_an_operation_is_counted_once_and_not_for_what_it_did_aside(self):
        log = ran().put(T0 + 60, "person", "e2", B)
        log.move(T0 + 70, "word", "queued", "person", "put-e2", word="evidence-unpark", was="parked", id="e7")
        ops = st.operations(log.rows["moves"])
        self.assertEqual([(o.id, o.actor, len(o.rows)) for o in ops if o.actor == "person"], [("put-e2", "person", 2)])
        old = Row(None, "fleet", "alpha", "alpha--t", {"at": T0, "uid": "u"})
        self.assertEqual([(o.id, o.actor) for o in st.operations([old])], [("u", "unknown")])

    def test_a_budget_park_is_aside_only_when_a_settle_wrote_it(self):
        for op, mover, count in (("settle", "sweep", 0), ("requeue", "session", 1)):   # the second hands its own claim back
            line = {"at": T0, "uid": "u", "op": op, "word": "budget-park", "actor": "session", "state": "parked"}
            row = Row(None, "fleet", "alpha", "alpha--t", line)
            self.assertEqual((st.mover(row), len(st.operations([row]))), (mover, count))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])

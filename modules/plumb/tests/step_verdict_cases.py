"""step_verdict's cases (queue-root-cause S23), on step_timeline_cases' rows; run by step-report.sh."""
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import find_core  # noqa: E402
import step_capture as sc  # noqa: E402
import step_verdict as sv  # noqa: E402
import step_timeline_cases as cases  # noqa: E402
from step_timeline_cases import A, B, T0, ran, steps  # noqa: E402

HOUR, DAY = 3600, 86400
SINCE, UNTIL = T0 - DAY, T0 + 13 * DAY
WHOLE = {"complete": True}


class Log(cases.Log):
    """One of many: its tries' ids are its own."""

    def receipt(self, at, event, n=None, **kw):
        return super().receipt(at, event, n, **{"attempt": "%s-t%d" % (self.job, self.n if n is None else n), **kw})


def one(i=0, tip=A, code="cap-review"):
    """Step I: a build a session put, which ran and parked at TIP at T0."""
    log = Log("e%d" % i, "claude/x/2026-12-25-t%d" % i, job="j%d" % i).put(T0 - 7200, "session", "e%d" % i, tip=tip)
    return log.start(T0 - 7100, "session", tip).receipt(T0 - 5, "ended", outcome="failed", end_tip=tip).park(T0, tip, park_code=code)


def moved(i, actor, after, tip=A, code="cap-review", **kw):
    return one(i, code=code).put(T0 + after, actor, "e%d-2" % i, tip, **kw)


def landed(i, told, **said):
    """Step I's stop, whose work the queue saw landed at TOLD."""
    return one(i).move(T0 + told, "word", "done", "sweep", **{"op": "prove", "road": "landed", **said})


def capture(at=T0, host="one", kind="moves", **counts):
    none = dict.fromkeys(("kept", "outside", "unowned", "ambiguous", "conflict", "torn"), 0)
    return sc.Capture(host, "*", at, SINCE, "read", "clean", {}, {**dict.fromkeys(sc.KINDS), kind: {**none, **counts}}, {}, {}, "", at)


def report(*logs, since=SINCE, until=UNTIL, cutoff=None, whole=True, captures=(), here=("moves", "attempts"),
           named=False, cohort=None, queue=None, queue_unread=False):
    cutoff = until if cutoff is None else cutoff
    read = sc.Read({k: [r for g in logs for r in g.rows[k]] for k in sc.KINDS}, list(captures),
                   {k: [{}] if k in here else [None] for k in sc.KINDS}, [], [])
    return sv.report(read, steps(*logs, cutoff=cutoff), since, until, cutoff, {"complete": whole}, named,
                     cohort=cohort, queue=queue, queue_unread=queue_unread)


class Verdict(unittest.TestCase):
    def said(self, *logs, **kw):
        got = report(*logs, **kw)["verdict"]
        return got["result"], got["why"], got["numerator"], got["denominator"]

    def mix(self, person, session, start=0):
        return [moved(start + i, "person" if i < person else "session", 60) for i in range(person + session)]

    def test_more_than_half_of_twenty_or_more_judged_stops_passes(self):
        for person, session, want in ((11, 9, ("pass", [])), (10, 10, ("fail", [])), (0, 20, ("fail", [])),
                                      (19, 0, ("unread", ["few"])), (20, 0, ("pass", [])), (0, 0, ("unread", ["few"]))):
            with self.subTest(person=person, session=session):
                self.assertEqual(self.said(*self.mix(person, session)), (*want, person, person + session))

    def test_a_stop_counts_once_whichever_way_it_qualifies(self):
        got = self.said(moved(0, "person", 7200), moved(1, "session", 7200), moved(2, "person", 60), moved(3, "session", 60))
        self.assertEqual(got[2:], (3, 4))

    def test_one_hour_is_not_over_an_hour(self):
        self.assertEqual(self.said(moved(0, "session", HOUR), moved(1, "session", HOUR + 1))[2:], (1, 2))
        for age, want in ((HOUR, (0, 0)), (HOUR + 1, (1, 1))):
            got = report(one(), until=T0 + age)["verdict"]
            self.assertEqual(((got["numerator"], got["denominator"]), got["left_out"]["censored"]), (want, int(want == (0, 0))))

    def test_what_came_after_the_cutoff_is_not_known(self):
        log = moved(0, "person", 1800)
        self.assertEqual(self.said(log, until=T0 + 1800)[2:], (0, 0))
        self.assertEqual(self.said(log, until=T0 + 1801)[2:], (1, 1))
        self.assertEqual(self.said(log, cutoff=T0 + 1800)[2:], (0, 0))   # as an observation before the window closed
        self.assertEqual(self.said(moved(0, "session", 7200), until=T0 + 7000)[2:], (1, 1))   # over an hour then already

    def test_a_stop_from_before_the_window_is_not_its_own(self):
        self.assertEqual([self.said(moved(0, "person", 60), since=T0 + n)[3] for n in (0, 1)], [1, 0])

    def test_a_cancelled_or_landed_stop_counts_only_past_the_hour(self):
        def ended(i, at, **kw):
            return one(i).move(T0 + at, "word", "done", "person", **kw)
        got = report(ended(0, 60, op="cancel", road="cancelled"), ended(1, 7200, op="cancel", road="cancelled"),
                     ended(2, 60, op="prove", road="landed"), ended(3, 7200, op="prove", road="landed", landed={"at": T0 + 7200}), one(4), until=T0 + 7201)
        self.assertEqual((got["verdict"]["numerator"], got["verdict"]["denominator"]), (3, 3))
        self.assertEqual(got["verdict"]["left_out"], {"censored": 0, "cancelled": 1, "ended": 1, "untimed": 0})
        self.assertEqual((got["stops"]["cancelled"], got["stops"]["ended"]), ({"n": 2, "over_1h": 1, "put_again": 0}, 2))
        self.assertEqual((got["stops"]["moved"], got["stops"]["open"]), ({}, {"n": 1, "over_1h": 1}))

    def test_incomplete_evidence_gives_no_verdict(self):
        logs = self.mix(20, 0)
        self.assertEqual(self.said(*logs, whole=False)[:2], ("unread", ["coverage"]))
        for kept, want in ((98, "pass"), (97, "unread")):
            got = report(*logs, captures=[capture(kept=kept, unowned=1, ambiguous=1, outside=500)])["verdict"]
            self.assertEqual(got["result"], want)
        self.assertEqual((got["why"], got["unplaced"]), (["unplaced"], {"moves": 0.0202, "attempts": None}))
        for unowned, want in ((2000, "pass"), (2003, "unread")):   # 2 %, and a hair over it
            self.assertEqual(self.said(*logs, captures=[capture(kept=100000 - unowned, unowned=unowned)])[0], want)
        self.assertEqual(self.said(*logs, captures=[capture(at=SINCE, kept=1, torn=9)])[0], "pass")   # of another time

    def test_a_named_open_scope_s_lost_lines_are_weighed_against_its_own(self):
        logs = self.mix(20, 0)
        own = {k: sum(len(g.rows[k]) for g in logs) for k in ("moves", "attempts")}
        fleet = [capture(at=T0 + i, host=h, kept=99000, ambiguous=n) for i, (h, n) in enumerate((("one", 2), ("one", 4), ("two", 3)))]
        self.assertEqual(report(*logs, captures=fleet)["verdict"]["result"], "pass")
        got = report(*logs, captures=fleet, named=True)["verdict"]
        self.assertEqual((got["result"], got["why"], got["unplaced"]["moves"]), ("unread", ["unplaced"], round(3 / (3 + own["moves"]), 4)))   # one log, copied thrice: what one placed is not missing
        got = report(*logs, captures=[c._replace(counts={**c.counts, "moves": None, "attempts": c.counts["moves"]}) for c in fleet], named=True)["verdict"]
        self.assertEqual(got["unplaced"], {"moves": None, "attempts": round(7 / (7 + own["attempts"]), 4)})   # each host's are its own
        got = report(*logs, captures=[capture(kept=99000, outside=500)], named=True)["verdict"]
        self.assertEqual((got["result"], got["unplaced"]["moves"]), ("pass", 0.0))   # nothing lost
        # cohort=True counts unplaced cohort.repo without double-counting kept lines and leaves S23's verdict share unchanged
        read = sc.Read({"moves": [], "queue": [], "attempts": []}, [capture(kept=50, unowned=0, cohort=10)], {}, [], [])
        self.assertEqual((sv.unplaced(read, SINCE, UNTIL, False)["moves"], sv.unplaced(read, SINCE, UNTIL, False, cohort=True)["moves"]), (0.0, 0.2))
        read_mix = sc.Read({"moves": [], "queue": [], "attempts": []}, [capture(kept=49, unowned=1, cohort=1)], {}, [], [])
        self.assertEqual((sv.unplaced(read_mix, SINCE, UNTIL, False)["moves"], sv.unplaced(read_mix, SINCE, UNTIL, False, cohort=True)["moves"]), (0.02, 0.04))
        own_rows = [cases.Row(None, "fleet", "alpha", "alpha--t", {"at": T0, "cohort_out": i < 10}) for i in range(50)]
        read_named = sc.Read({"moves": own_rows, "queue": [], "attempts": []}, [capture(at=UNTIL, kept=50, unowned=0, cohort=10)], {}, [], [])
        self.assertEqual((sv.unplaced(read_named, SINCE, UNTIL, True)["moves"], sv.unplaced(read_named, SINCE, UNTIL, True, cohort=True)["moves"]), (0.0, 0.2))

    def test_a_named_scope_s_loss_is_the_least_that_its_captures_leave(self):
        logs = self.mix(20, 0)
        own = sum(len(g.rows["moves"]) for g in logs)
        def share(*caps, days=14):   # each: the day it was taken, how many it lost, its host
            taken = [capture(at=SINCE + int(d * DAY), host=h, kept=99000, ambiguous=n)._replace(start=SINCE + int((d - 12) * DAY)) for d, n, h in caps]
            return report(*logs, captures=taken, until=SINCE + days * DAY, named=True)["verdict"]["unplaced"]["moves"]
        self.assertEqual(share((4, 2, "one"), (11, 2, "one"), (14, 2, "one")), round(4 / (4 + own), 4))   # lost at both ends of a fortnight
        self.assertEqual(share((12, 2, "one"), (24, 2, "one"), (36, 2, "one"), days=28), round(6 / (6 + own), 4))
        self.assertEqual(share((4, 12, "one"), (8, 0, "one"), (14, 0, "one")), 0.0)   # before the window
        self.assertEqual(share((5, 0, "one"), (5, 30, "two"), (14, 0, "one"), (14, 30, "two")), 0.0)   # one host placed them all

    def test_a_mover_nobody_knows_decides_nothing(self):
        def unknown(n, start):
            return [moved(start + i, None, 60) for i in range(n)]
        self.assertEqual(self.said(*self.mix(10, 9), *unknown(1, 50)), ("unread", ["actors"], 10, 20))
        self.assertEqual(self.said(*self.mix(9, 10), *unknown(1, 50)), ("fail", [], 9, 20))   # half at most either way
        self.assertEqual(self.said(*self.mix(12, 0), *unknown(9, 50))[0], "pass")
        self.assertEqual(report(*unknown(2, 0))["verdict"]["unknown"], 2)

    def test_a_machine_that_carries_an_answer_did_not_give_it(self):
        def said(actor="tick", code="ask", op="resume", **kw):
            got = report(*(moved(i, actor, 60, code=code, op=op, **kw) for i in range(20)))
            return got["verdict"]["result"], got["verdict"]["why"], got["verdict"]["numerator"], [(k, v["n"]) for k, v in got["stops"]["moved"].items()]
        carried = ("unread", ["actors"], 0, [("unknown", 20)])
        for code in ("ask", "relayed", "vendor-cap-ask"):
            self.assertEqual((code, said(code=code)), (code, carried))
        self.assertEqual([said(op="put"), said("session"), said(code="cap-review")], [carried] * 3)   # out of an ask, or an answer
        self.assertEqual([said(answered="person"), said("person")], [("pass", [], 20, [("person", 20)])] * 2)
        self.assertEqual(said(answered="session"), ("fail", [], 0, [("session", 20)]))
        self.assertEqual(said(code="cap-review", op="put"), ("fail", [], 0, [("tick", 20)]))   # no answer: its own move
        run = one(code="ask").direct(T0 + 60, "confirmed", actor="session", branch="claude/x/2026-12-25-t0")
        self.assertEqual(list(report(run)["stops"]["moved"]), ["unknown"])   # begun over an ask, with no wake

    def test_a_stop_ends_when_its_work_merged_not_when_the_queue_said_so(self):
        def said(person, session, n, unknown=0, **kw):
            logs = [*self.mix(person, session), *(moved(500 + i, None, 60) for i in range(unknown)), *(landed(100 + i, 7200, **kw) for i in range(n))]
            got = report(*logs)
            self.assertEqual(got["verdict"]["denominator"] + sum(got["verdict"]["left_out"].values()), got["stops"]["n"])
            self.assertEqual(got["stops"]["ended"], n)
            return (*self.said(*logs), got["verdict"]["left_out"]["ended"], got["verdict"]["left_out"].get("untimed"))
        self.assertEqual(said(0, 20, 21, landed={"at": T0 + 600}), ("fail", [], 0, 20, 21, 0))
        self.assertEqual(said(0, 20, 21), ("unread", ["untimed"], 0, 20, 0, 21))
        self.assertEqual(said(0, 20, 21, road=None), ("unread", ["untimed"], 0, 20, 0, 21))   # a host from before S13
        self.assertEqual(said(0, 20, 20), ("fail", [], 0, 20, 0, 20))   # half at most, however long they waited
        self.assertEqual(said(10, 10, 1), ("unread", ["untimed"], 10, 20, 0, 1))   # they carry no pass
        self.assertEqual(said(11, 9, 50), ("pass", [], 11, 20, 0, 50))
        self.assertEqual(said(8, 11, 3, unknown=1), ("unread", ["actors", "untimed"], 8, 20, 0, 3))   # neither alone would
        self.assertEqual(said(10, 9, 1, unknown=1), ("unread", ["actors", "untimed"], 10, 20, 0, 1))   # either alone would
        self.assertEqual(said(19, 0, 5), ("unread", ["few"], 19, 19, 0, 5))
        for told, kw, at in ((7200, {"landed": {"at": T0 - 600}}, 0), (3600, {}, 3600), (7200, {"landed": {"at": T0 + 5400, "base": "?"}}, 5400), (7200, {}, None)):
            stop = steps(landed(0, told, **kw))[0].stops[0]
            self.assertEqual((stop.end.at - T0, stop.untimed, stop.qualifies(UNTIL)), (7200, True, False) if at is None else (at, False, at > HOUR))
        gone = one().move(T0 + 7 * DAY, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"}, proved={"at": T0 + 600})
        self.assertEqual(report(gone)["verdict"]["left_out"]["ended"], 1)   # the word is lost

    def test_it_shows_its_gates_and_prints_no_word_it_does_not_know(self):
        got = report(moved(0, "person", 60), one(1, code="acme"), one(2, code=None), moved(3, "session", 60))
        self.assertEqual(got["verdict"]["gates"], {"cap-review": {"judged": 2, "qualified": 1}, "none": {"judged": 1, "qualified": 1},
                                                   "other": {"judged": 1, "qualified": 1}})
        self.assertEqual(got["stops"]["gates"], {"cap-review": 2, "none": 1, "other": 1})
        self.assertNotIn("acme", str(report(moved(0, "acme", 60).move(T0 + 90, "set", "queued", "person", op="acme"))))

    def test_a_try_with_no_end_is_said_beside_it(self):
        log = one().put(T0 + 60, "tick", "e2", A).start(T0 + 70, "tick", A)
        def said(log, **kw):
            got = report(log, **kw)["verdict"]
            return got["unended"], got["unended_before"]
        self.assertEqual([said(one()), said(log), said(log, since=T0 + 80)], [(0, 0), (1, 0), (0, 1)])   # the last: its log may be lost


class Movers(unittest.TestCase):
    def test_who_moved_each_stop_when_and_from_which_tip(self):
        got = report(moved(0, "person", 7200, B), moved(1, "person", 3600), moved(2, "tick", 60, None), one(3))["stops"]
        self.assertEqual(got["moved"], {"person": {"n": 2, "median_h": 1.5, "over_1h": 1}, "tick": {"n": 1, "median_h": 0.02, "over_1h": 0}})
        self.assertEqual(got["tips"], {"changed": 1, "cleared_no_change": 1, "unknown": 1})
        self.assertEqual((got["n"], got["open"]), (4, {"n": 1, "over_1h": 1}))

    def test_a_refused_retry_moves_nothing_and_starts_nothing(self):
        log = one().put(T0 + 300, "tick", "e2", A).claim(T0 + 360).receipt(T0 + 361, "attempt", actor="tick").refused(T0 + 370, tip=A)
        got = report(log.put(T0 + 6 * HOUR, "person", "e3", B).start(T0 + 6 * HOUR + 60, "person", B))
        self.assertEqual(got["starts"], {"person": 1, "session": 1, "tick": 0, "sweep": 0, "unknown": 0, "lander_at_most": 0})
        self.assertEqual((got["stops"]["moved"], got["stops"]["tips"]["cleared_no_change"]), ({"person": {"n": 1, "median_h": 6.0, "over_1h": 1}}, 0))
        self.assertEqual((got["verdict"]["numerator"], got["verdict"]["denominator"]), (1, 1))

    def test_a_cancel_with_a_put_within_a_minute_is_shown(self):
        for after, want in ((60, 1), (61, 0)):
            log = one().move(T0 + 30, "word", "done", "person", op="cancel", road="cancelled").put(T0 + 30 + after, "person", "e2", A)
            self.assertEqual(report(log)["stops"]["cancelled"], {"n": 1, "over_1h": 0, "put_again": want})

    def test_a_person_s_moves_are_counted_by_week_without_the_first_put(self):
        log = Log().put(T0, "person").move(T0 + 60, "set", "queued", "person", op="set").start(T0 + 90, "person", A).park(T0 + 99, A)
        log.put(SINCE + 7 * DAY - 1, "person", "e2", B).move(SINCE + 7 * DAY, "word", "done", "person", op="cancel")   # its put is two lines
        got = report(log, until=SINCE + 14 * DAY)["person"]
        self.assertEqual(got, {"n": 3, "weeks": [2, 1], "unknown": [0, 0], "words": {"cancel": 1, "put": 1, "set": 1}})
        self.assertEqual(report(log, until=SINCE + 7 * DAY + 1)["person"]["weeks"], [2, 1])
        self.assertEqual(report(log, until=SINCE + 7 * DAY)["person"]["weeks"], [2])
        old = Log(job="j9")   # its first put is older than the log
        old.state = "parked"
        self.assertEqual(report(old.put(T0, "person", "e2"))["person"]["n"], 1)

    def test_a_move_told_late_counts_when_it_was_made(self):
        log = one().put(SINCE + 7 * DAY + 3600, "person", "e2", B, deferred_at=SINCE + 7 * DAY - 3600)
        self.assertEqual(report(log, until=SINCE + 14 * DAY)["person"]["weeks"], [1, 0])
        edge = SINCE + 7 * DAY
        self.assertEqual([report(log, since=a, until=a + 7 * DAY)["person"]["n"] for a in (SINCE, edge)], [0, 1])   # one of two adjoining windows has it
        near = one().put(edge - 3570, "person", "e2", B).put(edge + 3600, "session", "e3", B, deferred_at=edge - 3600)
        self.assertEqual([report(near, since=a, until=a + 7 * DAY)["doubles"]["candidates"] for a in (SINCE, edge)], [0, 1])

    def test_a_week_whose_lines_do_not_say_who_is_not_a_quiet_one(self):
        log = one().put(T0 + 60, None, "e2", A).move(T0 + 70, "word", "done", None, op="cancel").move(T0 + 80, "depart", "done", None, op="expire")
        for i, r in enumerate(log.rows["moves"]):
            r.line["op_id"] = None   # as lines were then: each its own operation
        got = report(log.put(SINCE + 8 * DAY, "person", "e3", B), until=SINCE + 14 * DAY)["person"]
        self.assertEqual((got["weeks"], got["unknown"]), ([0, 1], [2, 0]))   # the put is one, and an expiry nobody's

    def test_two_actors_at_one_job_within_a_minute_are_a_candidate_double(self):
        def second(actor, after, first="tick", **kw):
            log = one().put(T0 + 300, first, "e2", A)
            return report(log.put(T0 + 300 + after, actor, "e3", A, **kw))["doubles"]
        self.assertEqual(second("person", 60), {"candidates": 1, "unknown": 0})
        self.assertEqual(second("person", 61), {"candidates": 0, "unknown": 0})
        self.assertEqual(second("tick", 5), {"candidates": 0, "unknown": 0})
        self.assertEqual(second(None, 5), {"candidates": 0, "unknown": 1})
        self.assertEqual(second("person", 60, op="unpark"), {"candidates": 1, "unknown": 0})   # another word for the same move
        self.assertEqual(second("person", 600, deferred_at=T0 + 310), {"candidates": 1, "unknown": 0})   # made then, told late
        log = one().put(T0 + 300, "tick", "e2", A).move(T0 + 310, "word", "done", "person", op="cancel")
        self.assertEqual(report(log)["doubles"]["candidates"], 0)   # not the same move
        log = one().put(T0 + 300, "tick", "e2", A, job_id="j7").claim(T0 + 305)
        log.move(T0 + 310, "held", "claimed", "person", op="put", id="e3", job_id="j8", live_id="e2", live_job="j7")
        self.assertEqual(report(log)["doubles"]["candidates"], 1)   # it waits behind the job the tick's put made
        for held in (True, False):   # an answer to a live job is a line that names its entry alone
            log = one().put(T0 + 300, "session", "e2", A).start(T0 + 310, "session", A).move(T0 + 900, "set", "running", "session", op="resume", job_id=None)
            if held:
                log.move(T0 + 910, "held", "running", "person", op="put", id="e3", job_id="j8", live_id="e2", live_job="j0")
            else:
                log.move(T0 + 910, "set", "running", "person", op="resume", job_id=None)
            self.assertEqual(report(log)["doubles"], {"candidates": 1, "unknown": 0})
        for word, n in (("next", 0), ("replace", 1)):   # a run that queues the step after it moves nothing here
            log = one().put(T0 + 300, "tick", "e2", A).start(T0 + 302, "tick", A)
            log.move(T0 + 340, "held", "running", "session", op="put", held=word, id="e3", job_id="j8", live_id="e2", live_job="j0")
            self.assertEqual((word, report(log)["doubles"]), (word, {"candidates": n, "unknown": 0}))

    def test_the_queue_s_own_wake_of_a_park_is_a_move_and_its_other_words_are_not(self):
        for move, state, act, n in (("word", "queued", "wake", 1), ("word", "done", "expire", 0), ("set", "parked", "send", 0), ("set", "parked", "card", 0), ("set", "parked", "start", 0)):
            log = one().move(T0 + 300, move, state, "sweep", op="redrive", word="redrive", act=act)
            self.assertEqual((act, report(log.put(T0 + 330, "person", "e2", A))["doubles"]), (act, {"candidates": n, "unknown": 0}))

    def test_the_tick_s_landings_bound_the_lander_s_starts(self):
        log = Log().direct(T0, "confirmed", actor="tick").direct(T0 + 9, "ended", attempt="b", kind="build", actor="tick")
        log.direct(T0 + 1, "confirmed", attempt="b", kind="build", actor="tick").direct(T0 + 2, "confirmed", attempt="c", actor=None)
        self.assertEqual(report(log)["starts"], {"person": 0, "session": 0, "tick": 2, "sweep": 0, "unknown": 1, "lander_at_most": 1})


class Boundary(unittest.TestCase):
    def runs(self, *spans, log=None):
        """Runs no queue took: (start, end or None, more of its end), by the actor `who`."""
        log = log or Log()
        for i, (start, end, kw) in enumerate(spans):
            kw = dict(kw)
            name = {"attempt": "d%d" % i, "actor": kw.pop("who", "session"), **({"kind": kw["kind"]} if "kind" in kw else {})}
            log.direct(T0 + start, "confirmed", tip=A, **name)
            if end is not None:
                log.direct(T0 + end, "ended", **{"outcome": "stopped", "gate": "G11", **name, **kw})
        return log

    def got(self, *logs, **kw):
        out = report(*logs, **kw)["boundary"]
        return {k: out[k]["n"] for k in ("machine", "person", "unknown") if out[k]["n"]}, {k: n for k, n in out["ends"].items() if n}

    def test_a_boundary_is_a_run_s_end_to_the_next_start_by_who_started_it(self):
        log = self.runs((0, 100, {}), (100 + 1800, 4000, {"who": "tick"}), (4000 + 7200, 20000, {"who": "person"}), (20060, 20100, {"who": None}))
        got = report(log)
        self.assertEqual(got["boundary"]["machine"], {"n": 1, "median_h": 0.5, "p90_h": 0.5, "gt_1h_pct": 0.0})
        self.assertEqual(got["boundary"]["person"], {"n": 1, "median_h": 2.0, "p90_h": 2.0, "gt_1h_pct": 100.0})
        self.assertEqual((got["boundary"]["unknown"]["n"], got["boundary"]["ends"]["unfollowed"]), (1, 1))
        self.assertEqual(got["goals"]["G2_boundary_median_h"], {"machine": 0.5, "person": 2.0})
        ten = [self.runs((0, 100, {}), (100 + 3600 * i, None, {}), log=Log(branch="x")) for i in range(1, 11)]
        for i, x in enumerate(ten):
            x.rows["attempts"] = [r._replace(line={**r.line, "branch": "b%d" % i, "attempt": "%d-%s" % (i, r.line["attempt"])}) for r in x.rows["attempts"]]
        self.assertEqual(report(*ten)["boundary"]["machine"], {"n": 10, "median_h": 5.5, "p90_h": 9.0, "gt_1h_pct": 90.0})

    def test_an_end_no_run_followed_is_told_by_what_became_of_it(self):
        end = {"outcome": "built", "gate": "built"}
        self.assertEqual(self.got(self.runs((0, 100, end)), until=T0 + 100 + 2 * DAY), ({}, {"unfollowed": 1}))
        self.assertEqual(self.got(self.runs((0, 100, end)), until=T0 + 99 + 2 * DAY), ({}, {"open": 1}))
        self.assertEqual(self.got(self.runs((0, 100, {"outcome": "launched", "gate": None}))), ({}, {"launched": 1}))
        for kw, want in (({"op": "prove", "road": "landed", "landed": {"at": T0 + 900}}, "merged"), ({"op": "cancel", "road": "cancelled"}, "closed"),
                         ({"op": "prove", "road": "landed", "landed": {"at": T0 + 900, "base": "dev"}}, "closed")):
            done = one().move(T0 + 900, "word", "done", "sweep", **kw)
            self.assertEqual(self.got(done), ({}, {want: 1}))
            again = self.got(done.put(T0 + 990, "person", "e2", B).start(T0 + 1000, "person", B))
            self.assertEqual(again, ({"person": 1}, {}) if kw["op"] == "cancel" else ({}, {want: 1}))   # what runs once it landed is other work
        waits = one().move(T0 + 900, "word", "done", "person", op="cancel").put(T0 + 990, "person", "e2", B)
        self.assertEqual(self.got(waits), ({}, {"unfollowed": 1}))   # put again, and never run

    def test_a_landing_that_came_back_is_not_over(self):
        def launched():
            log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A)
            return log.receipt(T0, "ended", kind="finish", outcome="launched", end_tip=A).move(T0, "word", "landing", op="settle", lease=1)
        self.assertEqual(self.got(launched()), ({}, {"launched": 1}))
        self.assertEqual(self.got(launched().move(T0 + 900, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 800})), ({}, {"merged": 1}))
        self.assertEqual(self.got(launched().move(T0 + 900, "word", "done", "person", op="cancel", road="cancelled")), ({}, {"closed": 1}))
        back = launched().move(T0 + 7200, "word", "parked", "sweep", op="prove", park_code="pr-dirty")
        self.assertEqual(self.got(back), ({}, {"unfollowed": 1}))
        self.assertEqual(self.got(back.put(T0 + 10800, "person", "e2", A).start(T0 + 10860, "person", A)), ({"person": 1}, {}))

    def test_an_old_entry_s_departure_lands_no_later_run(self):
        log = ran().move(T0 + 900, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 800})
        self.runs((DAY, DAY + 600, {}), log=log).move(T0 + 7 * DAY, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"})
        self.assertEqual((len(steps(log)), self.got(log)), (1, ({}, {"merged": 1, "unfollowed": 1})))
        gone = one().move(T0 + 7 * DAY, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"}, proved={"at": T0 + 800})
        self.assertEqual(self.got(gone), ({}, {"merged": 1}))   # the word that said so is lost

    def test_a_landing_is_placed_when_it_merged_not_when_the_queue_said_so(self):
        def launched():
            log = ran().put(T0 + 60, "session", "e2", A, kind="finish").start(T0 + 100, "session", A)
            return log.receipt(T0 + 1000, "ended", kind="finish", outcome="launched", end_tip=A).move(T0 + 1000, "word", "landing", op="settle", lease=2)
        first = {"machine": 1}   # the build's end to the landing's start
        late = self.runs((2800, 3000, {"who": "person"}), log=launched())
        late.move(T0 + 3400, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1300})
        self.assertEqual(self.got(late), (first, {"merged": 1, "unfollowed": 1}))
        gone = self.runs((DAY, DAY + 60, {"who": "person"}), log=launched())   # the word is lost
        gone.move(T0 + 7 * DAY, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"}, proved={"at": T0 + 1300})
        self.assertEqual(self.got(gone), (first, {"merged": 1, "unfollowed": 1}))

    def test_a_landing_beside_a_run_is_not_that_run_s(self):
        def beside(*spans, at=1300):   # a /finish ends launched at T0+1000
            log = ran().put(T0 + 60, "session", "e2", A, kind="finish").start(T0 + 100, "session", A)
            log.receipt(T0 + 1000, "ended", kind="finish", outcome="launched", end_tip=A).move(T0 + 1000, "word", "landing", op="settle", lease=2)
            return self.runs(*spans, log=log).move(T0 + 3400, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + at})
        first, stopped, later = {"machine": 1}, (1100, 2000, {}), (2000 + 6 * HOUR, 30000, {"who": "person"})
        self.assertEqual(self.got(beside(stopped, later)), ({"machine": 2, "person": 1}, {"unfollowed": 1}))
        self.assertEqual(self.got(beside(stopped, later, at=1080)), ({**first, "person": 1}, {"merged": 1, "unfollowed": 1}))
        self.assertEqual(self.got(beside(stopped)), ({"machine": 2}, {"unfollowed": 1}))
        lands = self.runs((100, 900, {"who": "person", "outcome": "launched", "gate": None}), log=ran())   # it lands what an entry left parked
        self.assertEqual(self.got(lands.move(T0 + 950, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 800})), ({"person": 1}, {"merged": 1}))

    def test_a_direct_run_s_landing_beside_another_direct_run_is_not_that_one_s(self):
        def two(at, first="launched", told=6500):
            log = self.runs((1000, 2000, {"outcome": first, "gate": None}), (4000, 6000, {"who": "person"}), (DAY, DAY + 60, {"who": "person"}), log=ran())
            return self.got(log.move(T0 + told, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + at} if at else {}))
        self.assertEqual(two(5000), ({"machine": 1, "person": 2}, {"unfollowed": 1}))
        self.assertEqual(two(5000, first="stopped"), ({"machine": 1, "person": 1}, {"merged": 1, "unfollowed": 1}))   # it said it landed nothing
        self.assertEqual(two(3000), ({"machine": 1, "person": 1}, {"merged": 1, "unfollowed": 1}))   # before the second began: the first's own
        self.assertEqual(two(None, told=5000), ({"machine": 1}, {"unread": 1, "merged": 1, "unfollowed": 1}))   # nobody knows whose

    def test_a_landing_nobody_timed_leaves_no_wait_before_a_run_begun_meanwhile(self):
        log = ran().put(T0 + 60, "session", "e2", A, kind="finish").start(T0 + 100, "session", A)
        log.receipt(T0 + 1000, "ended", kind="finish", outcome="launched", end_tip=A).move(T0 + 1000, "word", "landing", op="settle", lease=2)
        self.runs((2800, 3000, {"who": "person"}), log=log).move(T0 + 3400, "word", "done", "sweep", op="prove", road="landed", landed={"sha": "c" * 40})
        self.assertEqual(self.got(log), ({"machine": 1}, {"unread": 1, "merged": 1}))

    def test_a_direct_try_that_may_have_run_makes_the_wait_unknown(self):
        def tried(*lines):
            log = self.runs((0, 100, {}), (20000, 20100, {}))
            for at, event, kw in lines:
                log.direct(T0 + at, event, attempt="z", actor="session", **kw)
            return self.got(log)
        self.assertEqual(tried((200, "attempt", {})), ({}, {"unread": 1, "unfollowed": 1}))
        self.assertEqual(tried((200, "attempt", {}), (9000, "ended", {"outcome": "stopped", "gate": "G4"})), ({}, {"unread": 1, "unfollowed": 1}))
        self.assertEqual(tried((200, "attempt", {}), (210, "failed", {"outcome": "refused"})), ({"machine": 1}, {"unfollowed": 1}))

    def test_a_landing_that_came_back_untimed_leaves_its_wait(self):
        def back():
            log = ran().put(T0 + 60, "session", "e2", A, kind="finish").start(T0 + 100, "session", A)
            log.receipt(T0 + 1000, "ended", kind="finish", outcome="launched", end_tip=A).move(T0 + 1000, "word", "landing", op="settle", lease=2)
            return log.move(T0 + 7200, "word", "parked", "sweep", op="unland", code="pr-dirty")
        untimed = {"op": "prove", "road": "landed", "landed": {"sha": "c" * 40}}
        direct = self.runs((10800, 12000, {"who": "person", "outcome": "launched", "gate": None}), log=back())
        again = back().move(T0 + 10800, "word", "queued", "person", op="unpark").start(T0 + 10860, "person", A)
        again.receipt(T0 + 12000, "ended", kind="finish", outcome="launched").move(T0 + 12000, "word", "landing", op="settle", lease=3)
        for log, wait in ((direct, 2.72), (again, 2.74)):
            self.assertEqual(self.got(log.move(T0 + 12300, "word", "done", "sweep", **untimed)), ({"machine": 1, "person": 1}, {"merged": 1}))
            self.assertEqual(report(log)["boundary"]["person"]["median_h"], wait)
        rerun = self.runs((2800, 3000, {"who": "person"}), log=back()).move(T0 + 10800, "word", "queued", "session", op="unpark").start(T0 + 10860, "session", A)
        rerun.receipt(T0 + 12000, "ended", kind="finish", outcome="launched").move(T0 + 12000, "word", "landing", op="settle", lease=3)
        self.assertEqual(self.got(rerun.move(T0 + 12300, "word", "done", "sweep", **untimed)), ({"machine": 2, "person": 1}, {"merged": 1}))   # its own later run says as much

    def test_a_landing_nobody_timed_that_did_not_come_back_leaves_no_wait(self):
        def launched():
            log = Log().put(T0 + 60, "session", tip=A, kind="finish").start(T0 + 100, "session", A)
            return log.receipt(T0 + 1000, "ended", kind="finish", outcome="launched", end_tip=A).move(T0 + 1000, "word", "landing", op="settle", lease=1)
        def told(log, at, start):
            self.runs((start, start + 100, {"who": "person"}), log=log)
            return self.got(log.move(T0 + at, "word", "done", "sweep", op="prove", road="landed", landed={"sha": "c" * 40}))
        for at, want in ((3399, {"merged": 1, "unfollowed": 1}), (3400, {"unread": 1, "unfollowed": 1}), (3401, {"unread": 1, "unfollowed": 1})):
            self.assertEqual((at, told(launched(), at, 3400)), (at, ({}, want)))   # in the next run's very second it may have been before it
        moved_head = launched().move(T0 + 7200, "word", "parked", "sweep", op="prove", park_code="head-moved")   # it merged, at another head
        self.assertEqual(told(moved_head, 12300, 10800), ({}, {"unread": 1, "merged": 1}))

    def test_a_direct_run_s_own_landing_ends_its_work_whatever_its_last_word(self):
        def lands(at, *more, outcome="stopped", gate=None, landed=1800):
            log = self.runs((1000, 2000, {"outcome": outcome, "gate": gate}), *more, log=ran())
            return log.move(T0 + at, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + landed} if landed else {"sha": "c" * 40})
        later = (DAY, DAY + 60, {"who": "person"})
        self.assertEqual(self.got(lands(1900, later)), ({"machine": 1}, {"merged": 1, "unfollowed": 1}))
        for outcome, gate in (("stopped", "no-landing"), ("pending", None)):   # nothing else was landing, though the queue said so once it was over
            for more, want in (((), {"merged": 1}), ((later,), {"merged": 1, "unfollowed": 1})):
                self.assertEqual(self.got(lands(2300, *more, outcome=outcome, gate=gate)), ({"machine": 1}, want))
        def landing(back, came=1000):   # the entry was landing itself, and no more when the run merged it, or not yet
            log = ran().move(T0 + came, "word", "landing", op="land")
            if back:
                log.move(T0 + back, "word", "parked", "sweep", op="unland", code="pr-dirty")
            return self.runs((1100, 2000, {"gate": "no-landing"}), log=log).move(T0 + 2300, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1800})
        for back, came in ((1050, 1000), (1500, 1000), (None, 2100)):
            self.assertEqual((back, self.got(landing(back, came))), (back, ({"machine": 1}, {"merged": 1})))
        self.assertEqual([self.got(landing(back)) for back in (None, 1900)], [({"machine": 1}, {"unfollowed": 1})] * 2)   # it was beside the run
        for start, want in ((3400, {"unread": 1, "merged": 1}), (3401, {"merged": 1, "unfollowed": 1})):   # told at 3400, by nobody timed
            got = self.got(lands(3400, (start, 3500, {"who": "person"}), outcome="launched", landed=None))
            self.assertEqual(got, ({"machine": 1}, want))

    def test_a_landing_beside_a_run_that_names_no_road_does_not_close_it(self):
        log = ran().put(T0 + 60, "session", "e2", A, kind="finish").start(T0 + 100, "session", A)
        log.receipt(T0 + 1000, "ended", kind="finish", outcome="launched", end_tip=A).move(T0 + 1000, "word", "landing", op="settle", lease=2)
        self.runs((1100, 2000, {}), log=log).move(T0 + 1600, "word", "done", None, op="prove")
        self.assertEqual(self.got(log), ({"machine": 2}, {"unfollowed": 1}))

    def test_a_try_that_may_have_run_over_the_wait_makes_it_unknown(self):
        log = self.runs((0, 100, {}), (20000, 20100, {}), (30000, 30100, {}))
        log.direct(T0 + 50, "attempt", attempt="z").direct(T0 + 9000, "ended", attempt="z", outcome="stopped", gate="G4")
        self.assertEqual(self.got(log), ({"machine": 1}, {"unread": 1, "unfollowed": 1}))
        queued = one().put(T0 + 60, "tick", "e2", A).claim(T0 + 70).receipt(T0 + 71, "attempt", actor="tick")
        queued.move(T0 + 2000, "word", "queued", "sweep", op="settle", lease=2).start(T0 + 20000, "tick", A)
        self.assertEqual(self.got(queued), ({}, {"unread": 1}))

    def test_a_run_whose_work_had_landed_before_it_began_is_no_wait(self):
        log = ran().put(T0 + 60, "session", "e2", A, kind="finish").start(T0 + 100, "session", A)
        log.receipt(T0 + 200, "ended", kind="finish", outcome="stopped", gate="nothing-to-land").park(T0 + 201, A, park_code="nothing-to-land")
        log.move(T0 + 900, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 80})
        self.assertEqual(self.got(log), ({}, {"merged": 2}))
        again = ran().move(T0 + 900, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 800})   # an older entry's, of the same job
        again.put(T0 + 1000, "person", "e2", B).start(T0 + 1100, "person", B).receipt(T0 + 1200, "ended", outcome="failed", gate="G4").park(T0 + 1201, B)
        self.assertEqual(self.got(again), ({}, {"merged": 1, "unfollowed": 1}))

    def test_an_expired_entry_proved_superseded_ends_no_step(self):
        for state, code in (("ended", None), ("parked", "tip-held"), ("parked", "review-held")):
            log = Log().put(T0 - 900, "session", tip=A, kind="finish").start(T0 - 800, "session", A)
            log.receipt(T0, "ended", kind="finish", outcome="stopped", gate="G4", end_tip=A).move(T0, "word", state, op="settle", lease=1, park_code=code)
            log.move(T0 + 8 * DAY, "word", "done", "sweep", op="prove", road="superseded")
            self.assertEqual(self.got(log), ({}, {"closed" if code == "review-held" else "unfollowed": 1}))

    def test_a_done_word_that_names_no_road_waits_for_its_departure(self):
        def proved(log):   # as a host from before S13 writes it
            return log.move(T0 + 900, "word", "done", None, op="prove")
        def departed(log, at=7 * DAY):
            return log.move(T0 + at, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"}, proved={"base": None})
        self.assertEqual([self.got(x) for x in (proved(one()), departed(proved(one())))], [({}, {"closed": 1}), ({}, {"merged": 1})])
        launched = ran()
        launched.rows["attempts"][-1].line.update(outcome="launched")
        self.assertEqual(self.got(proved(launched)), ({}, {"launched": 1}))
        later = departed(proved(ran()), 5 * DAY).put(T0 + 5 * DAY, "person", "e2", B).start(T0 + 5 * DAY + 60, "person", B)
        self.assertEqual(self.got(later), ({}, {"merged": 1}))   # it was over at the word
        between = departed(self.runs((3 * DAY, 3 * DAY + 60, {"who": "person"}), log=proved(ran())), 5 * DAY)
        self.assertEqual(self.got(between), ({}, {"merged": 1, "unfollowed": 1}))

    def test_a_line_that_repeats_a_park_brings_no_landing_back(self):
        for at in (500, 950):
            log = self.runs((100, 900, {"outcome": "launched", "gate": None}), log=ran())
            self.assertEqual(self.got(log.move(T0 + at, "set", "parked", "sweep", op="set")), ({"machine": 1}, {"launched": 1}))
        first = self.runs((100, 900, {"outcome": "launched", "gate": None})).move(T0 + 500, "set", "parked", "sweep", op="set", branch=cases.BRANCH, repo="alpha")
        self.assertEqual((len(steps(first)), self.got(first)), (1, ({}, {"launched": 1})))   # the park itself is older than the log

    def test_a_run_beside_another_leaves_no_boundary(self):
        self.assertEqual(self.got(self.runs((0, 500, {}), (100, 200, {}), (900, 1000, {}))), ({"machine": 1}, {"overlap": 1, "unfollowed": 1}))
        self.assertEqual(self.got(self.runs((0, 500, {}), (100, 500, {}))), ({}, {"overlap": 1, "unfollowed": 1}))
        self.assertEqual(self.got(self.runs((0, None, {}), (100, 200, {}), (300, None, {}))), ({"machine": 1}, {}))   # the first one's end is lost

    def test_a_start_no_receipt_tells_of_leaves_the_boundary_unknown(self):
        log = one().put(T0 + 60, "tick", "e2", A).start(T0 + 70, "tick", A, confirmed=False).park(T0 + 900, A)
        self.assertEqual(self.got(log), ({}, {"unread": 1}))
        self.assertEqual(self.got(log.put(T0 + 7200, "person", "e3", B).start(T0 + 7300, "person", B)), ({}, {"unread": 1}))

    def test_a_yard_that_goes_back_to_finish_is_one_run_with_it(self):
        log = Log().put(T0, "tick", tip=A, kind="finish").claim(T0 + 1).receipt(T0 + 3, "confirmed", kind="yard").move(T0 + 3, "start", "running", lease=1)
        log.receipt(T0 + 9, "ended", kind="yard", outcome="handed-back", gate="yard-declined").receipt(T0 + 11, "confirmed", attempt="f", kind="finish")
        log.receipt(T0 + 80, "ended", attempt="f", kind="finish", outcome="stopped", gate="G4").park(T0 + 90, A)
        self.assertEqual(self.got(log), ({}, {"unfollowed": 1}))
        back = {"kind": "yard", "outcome": "handed-back", "gate": "yard-declined"}
        self.assertEqual(self.got(self.runs((0, 60, back), (90, 900, {}))), ({}, {"unfollowed": 1}))   # with no claim either
        self.assertEqual(self.got(self.runs((0, 60, back), (90, 900, {}), (1000, 1100, {}))), ({"machine": 1}, {"unfollowed": 1}))
        self.assertEqual(self.got(self.runs((0, 60, back), (90, 900, {"who": "person"}))), ({"person": 1}, {"unfollowed": 1}))   # not its /finish
        for kind in ("yard", "build"):   # its /finish was refused and left no receipt: the next hand-over is another run
            self.assertEqual(self.got(self.runs((0, 60, back), (60 + DAY, 90 + DAY, {"kind": kind}))), ({"machine": 1}, {"unfollowed": 1}))
        failed = self.runs((0, 60, back), (DAY, DAY + 60, {})).direct(T0 + 70, "attempt", attempt="f").direct(T0 + 71, "failed", attempt="f")
        self.assertEqual(self.got(failed), ({"machine": 1}, {"unfollowed": 1}))
        queued = self.runs((0, 60, back), (9000, 9100, {})).put(T0 + 70, "session", tip=A, kind="finish").start(T0 + 80, "session", A)
        queued.receipt(T0 + 900, "ended", kind="finish", outcome="stopped", gate="G4").park(T0 + 901, A)
        self.assertEqual(self.got(queued), ({"machine": 2}, {"unfollowed": 1}))   # its /finish waited in the queue

    def test_an_end_before_the_window_is_context(self):
        log = self.runs((0, 100, {}), (400, 500, {}), (900, None, {}))
        self.assertEqual([self.got(log, since=T0 + n) for n in (100, 101, 501)], [({"machine": 2}, {}), ({"machine": 1}, {}), ({}, {})])


class Measures(unittest.TestCase):
    """G3, G4, G5, G6 and S12 deletion counts (queue-root-cause S27)."""

    def step_log(self, i, runs, merge_at=None, landed=None, cohort=True, depart=False):
        """Step I with confirmed RUNS [(start, end_or_None, kind), ...] and an optional merge at MERGE_AT."""
        log = Log("e%d" % i, "claude/x/2026-12-25-m%d" % i, job="jm%d" % i).put(T0 - 7200, "session", "e%d" % i, tip=A)
        for k, (a, b, kind) in enumerate(runs, 1):
            log.claim(T0 + a - 2).receipt(T0 + a - 1, "attempt", n=k, kind=kind, actor="session")
            log.receipt(T0 + a, "confirmed", n=k, kind=kind, actor="session", tip=A)
            if b is not None:
                log.receipt(T0 + b, "ended", n=k, kind=kind, outcome="built" if kind == "build" else "launched", end_tip=A)
        if merge_at is not None:
            said = {"at": T0 + merge_at} if landed is None else landed
            extra = {"cohort": {"step": "S%d" % i, "doc": "docs/d.md", "id": "c%d" % i, "at": T0 - 7200}} if cohort else {}
            if depart:
                log.move(T0 + merge_at + 60, "depart", "landing", "sweep", action="replaced", next_id="e%d-n" % i,
                         op="prove", landed=said, **extra)
            else:
                log.move(T0 + merge_at + 60, "word", "done", "sweep", op="prove", road="landed", landed=said, **extra)
        return log

    def test_g3_mean_vs_median_landing_only_and_merge_shapes(self):
        # 5 landed build steps: run counts [2, 2, 2, 2, 12] -> median 2.0, mean 4.0
        four = [self.step_log(i, [(0, 600, "build"), (700, 900, "finish")], 1000) for i in range(4)]
        heavy = self.step_log(4, [(k * 100, k * 100 + 80, "build") for k in range(10)]
                              + [(1100, 1150, "yard"), (1160, 1200, "finish")], 1300)   # yard + /finish = 2 runs
        heavy.claim(T0 + 1210).receipt(T0 + 1211, "failed", outcome="refused", gate="no-branch")   # failed try not in G3
        # landing-only, no-runs, non-main, unknown-base, no-cohort, depart(--next) and before-since context
        land_only = self.step_log(5, [(100, 300, "finish")], 400)
        no_runs = self.step_log(6, [], 400)
        non_main = self.step_log(7, [(0, 600, "build"), (700, 800, "finish")], 900, landed={"at": T0 + 900, "base": "dev"})
        unk_base = self.step_log(8, [(0, 600, "build"), (700, 800, "finish")], 900, landed={"at": T0 + 900, "base": "?"})
        no_coh = self.step_log(9, [(0, 600, "build"), (650, 700, "remedy"), (750, 850, "finish")], 900, cohort=False, depart=True)
        # expiry departure 7 days later on same entry must not double-count
        four[0].move(T0 + 7 * DAY, "depart", "done", "sweep", action="removed", op="expire",
                     proof={"road": "landed"}, proved={"at": T0 + 1000})
        # context merge before `since` does not count in this window
        old = self.step_log(10, [(-2 * DAY, -2 * DAY + 600, "build"), (-2 * DAY + 700, -2 * DAY + 800, "finish")], -2 * DAY + 900)
        got = report(*four, heavy)
        self.assertEqual((got["goals"]["G3_median_runs_per_step"], got["goals"]["G3_mean_runs_per_step"]), (2.0, 4.0))
        got2 = report(*four, heavy, land_only, no_runs, non_main, unk_base, no_coh, old)
        # run counts: 2, 2, 2, 2, 12, 3 (no_coh has build+remedy+finish=3) -> median 2.0, mean 23/6 = 3.833..., rounded up to 3.84
        self.assertEqual(got2["runs_per_step"], {"n": 6, "median": 2.0, "mean": 3.84, "landing_only": 1,
                                                 "no_runs": 1, "unknown_base": 1, "cut_off": 0, "unread": 0, "no_cohort": 1, "untimed": 0})
        # landing-only alone leaves G3 and G5 null
        only = report(land_only)
        self.assertEqual((only["goals"]["G3_median_runs_per_step"], only["goals"]["G5_median_wall_overhead_pct"],
                          only["runs_per_step"]["landing_only"]), (None, None, 1))

    def test_g5_overlapping_builds_six_min_floor_and_boundaries(self):
        # Overlapping builds [0, 600] U [300, 900] = 900 s (15 min), wall 1800 s -> 100.0 % (within 500%)
        overlap = self.step_log(0, [(0, 600, "build"), (300, 900, "build"), (1000, 1200, "finish")], 1800)
        # Exactly 6 min (360 s) build and exactly 500% overhead: wall = 6 * 360 = 2160 s -> 500.0%, within 500%
        at_500 = self.step_log(1, [(0, 360, "build"), (400, 500, "finish")], 2160)
        # Over 500% by 1 s: build 360 s, wall 2161 s -> 500.3%, NOT within 500%
        over_500 = self.step_log(2, [(0, 360, "build"), (400, 500, "finish")], 2161)
        # Under 6 min (359 s): excluded and counted in under_6m
        short = self.step_log(3, [(0, 359, "build"), (400, 500, "finish")], 600)
        # Unended build: excluded from G5 (unended_build=1), still counted in G3
        unended = self.step_log(4, [(0, None, "build"), (400, 500, "finish")], 900)
        # Untimed merge (landed: {}): excluded from G5 (untimed=1), still counted in G3
        untimed = self.step_log(5, [(0, 600, "build"), (700, 800, "finish")], 900, landed={})
        # Remedy is overhead, not build time: build [0, 600] + remedy [600, 1200] + merge 1800 -> (1800-600)/600 = 200.0%
        rem = self.step_log(6, [(0, 600, "build"), (600, 1200, "remedy"), (1300, 1400, "finish")], 1800)
        got = report(overlap, at_500, over_500, short, unended, untimed, rem)
        # overheads: 100.0, 200.0, 500.0, 500.28 -> median 350.0, within_500 = 3/4 = 75.0%
        self.assertEqual((got["goals"]["G5_median_wall_overhead_pct"], got["goals"]["G5_within_500_pct"]), (350.0, 75.0))
        self.assertEqual(got["overhead"], {"n": 4, "median_pct": 350.0, "within_500_pct": 75.0, "within_500": 3,
                                           "under_6m": 1, "untimed": 1, "unended_build": 1, "landing_only": 0, "unknown_base": 0, "cut_off": 0, "unread": 0})
        self.assertEqual(got["runs_per_step"]["n"], 7)   # all 7 landed build steps counted in G3

    def test_g6_zero_starts_actual_refusal_and_pre_claim_capacity_wait(self):
        # Zero confirmed starts -> G6 null
        refused_only = Log("e0", "claude/x/2026-12-25-z0", job="jz0").put(T0, "session").claim(T0 + 10)
        refused_only.receipt(T0 + 11, "attempt", actor="session").refused(T0 + 12, "queued")
        got0 = report(refused_only)
        self.assertEqual((got0["goals"]["G6_refused_per_started"], got0["pending"]["G6_refused_per_started"]),
                         (None, "no confirmed runs in the window"))
        self.assertEqual(got0["attempts"], {"refused": 1, "started": 0, "ratio": None, "unknown": 0, "unread": 0})
        # Actual refusal + pre-claim capacity-wait (queue.jsonl only, writes no try) + yard failed beside /finish confirmed
        log = Log("e1", "claude/x/2026-12-25-z1", job="jz1").put(T0, "session")
        log.add("queue", T0 + 5, event="capacity-wait", cause="login-room")   # pre-claim wait: no try!
        log.claim(T0 + 10).receipt(T0 + 11, "attempt", actor="session").refused(T0 + 12, "queued")   # 1 actual refusal
        log.claim(T0 + 20).receipt(T0 + 21, "attempt", attempt="y1", kind="yard", actor="tick")
        log.receipt(T0 + 22, "failed", attempt="y1", kind="yard", outcome="refused")   # yard made no pr call: 2nd failure
        log.receipt(T0 + 23, "attempt", attempt="f1", kind="finish", actor="tick")
        log.receipt(T0 + 24, "confirmed", attempt="f1", kind="finish", actor="tick")   # 1 confirmed run
        log.receipt(T0 + 30, "attempt", attempt="u1", actor="session")   # neither confirmed nor failed: unknown
        log.receipt(T0 + 35, "attempt", attempt="v1", kind="vendor", actor="session")
        log.receipt(T0 + 36, "ended", attempt="v1", kind="vendor", outcome="built")   # whole launcher work: not unknown
        log.claim(T0 + 40).move(T0 + 43, "start", "running", lease=log.n)   # ledger start with no receipt at all: unread
        got = report(log, here=("moves", "queue", "attempts"))
        self.assertEqual(got["goals"]["G6_refused_per_started"], 2.0)
        self.assertEqual(got["attempts"], {"refused": 2, "started": 1, "ratio": 2.0, "unknown": 1, "unread": 1})
        # Attempts without moves still reports G6 with unread=None
        no_moves = report(log, here=("attempts",))
        self.assertEqual((no_moves["goals"]["G6_refused_per_started"], no_moves["attempts"]["unread"]), (2.0, None))

    def test_retire_counts_roads_parks_cards_and_ci_waits_with_zeros(self):
        log = Log("e1", "claude/x/2026-12-25-r1", job="jr1").put(T0, "session", tip=A)
        log.move(T0 + 10, "word", "parked", "sweep", op="settle", park_code="vendor-ci-pending")
        log.move(T0 + 20, "word", "parked", "sweep", op="finish-result", park_code="stopped", gate="G1r")
        log.move(T0 + 30, "word", "relayed", "session", op="settle")
        log.move(T0 + 40, "word", "parked", "sweep", op="settle", park_code="acme-custom")   # maps to other
        log.move(T0 + 50, "depart", "parked", "sweep", action="removed", op="expire", park_code="land")   # depart ignored
        log.move(T0 + 60, "put", "queued", "tick", op="put", road="refinish", op_id="op-ref")
        log.move(T0 + 60, "depart", "parked", "tick", action="replaced", next_id="e2", op="put", road="refinish", op_id="op-ref")   # same op: once
        log.move(T0 + 65, "held", "running", "tick", op="put", road="main-red", op_id="op-mr")
        log.move(T0 + 70, "word", "done", "sweep", op="prove", road="landed")   # proof road, not in RETIRE_ROADS
        log.add("queue", T0 + 80, event="enqueued", road="main-red")   # queue.jsonl never double-counts moves
        log.add("queue", T0 + 85, event="logbook", road="login", card="queue-no-room")   # logbook ignored
        log.add("queue", T0 + 90, event="card", card="queue-no-room")
        log.direct(T0 + 100, "confirmed", attempt="p1", kind="build", actor="session")
        log.direct(T0 + 110, "ended", attempt="p1", kind="build", outcome="pending", gate="pending", actor="session")
        got = report(log, here=("moves", "queue", "attempts"))["retire"]
        self.assertEqual(set(got["roads"]), set(sv.RETIRE_ROADS))
        self.assertEqual({k: v for k, v in got["roads"].items() if v}, {"main-red": 1, "refinish": 1})
        self.assertEqual(got["roads"]["login"], 0)
        self.assertEqual(set(got["parks"]), set(sv.RETIRE_PARKS))
        self.assertEqual({k: v for k, v in got["parks"].items() if v},
                         {"G1r": 1, "other": 1, "relayed": 1, "stopped": 1, "vendor-ci-pending": 1})
        self.assertEqual((got["parks"]["land"], got["parks"]["vendor-held"], got["parks"]["finish-pending"]), (0, 0, 0))
        self.assertEqual((got["cards"], got["ci_waits_unanswered"]), ({"queue-no-room": 1}, 1))
        self.assertNotIn("acme-custom", str(got))
        # Missing logs give None, never zeros
        bare = report(log, here=())["retire"]
        self.assertEqual(bare, {"roads": None, "tick_unsaid": None, "parks": None, "cards": None, "ci_waits_unanswered": None})

    def test_g3_g5_next_and_unknown_base_do_not_leak_prior_runs_and_adjoining_windows_partition(self):
        # Finding 1: --next replacement departure after non-main or unknown-base landing must not leak e1's runs into e2
        for base in ("dev", "?"):
            log = Log("e1", "claude/x/2026-12-25-next-" + base, job="jn1").put(T0 - 7200, "session", "e1", tip=A)
            log.claim(T0 - 2).receipt(T0 - 1, "attempt", n=1, kind="build", actor="session")
            log.receipt(T0, "confirmed", n=1, kind="build", actor="session", tip=A)
            log.receipt(T0 + 600, "ended", n=1, kind="build", outcome="built", end_tip=A)
            log.claim(T0 + 698).receipt(T0 + 699, "attempt", n=2, kind="finish", actor="session")
            log.receipt(T0 + 700, "confirmed", n=2, kind="finish", actor="session", tip=A)
            log.receipt(T0 + 800, "ended", n=2, kind="finish", outcome="launched", end_tip=A)
            log.move(T0 + 960, "depart", "landing", "sweep", action="replaced", next_id="e2", op="prove",
                     landed={"at": T0 + 900, "base": base})
            log.entry = "e2"
            log.claim(T0 + 1998).receipt(T0 + 1999, "attempt", n=3, kind="build", actor="session")
            log.receipt(T0 + 2000, "confirmed", n=3, kind="build", actor="session", tip=A)
            log.receipt(T0 + 2600, "ended", n=3, kind="build", outcome="built", end_tip=A)
            log.claim(T0 + 2698).receipt(T0 + 2699, "attempt", n=4, kind="finish", actor="session")
            log.receipt(T0 + 2700, "confirmed", n=4, kind="finish", actor="session", tip=A)
            log.receipt(T0 + 2800, "ended", n=4, kind="finish", outcome="launched", end_tip=A)
            log.move(T0 + 2960, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 2900})
            got = report(log)
            self.assertEqual((base, got["runs_per_step"]["median"], got["runs_per_step"]["mean"],
                              got["runs_per_step"]["unknown_base"], got["overhead"]["median_pct"]),
                             (base, 2.0, 2.0, 1 if base == "?" else 0, 50.0))
        # Finding 3: same-branch unknown-base landing (regular word line) advances prev_at
        same = Log("e1", "claude/x/2026-12-25-unkb", job="jub1").put(T0 - 7200, "session", "e1", tip=A)
        for k, (a, b, kind) in enumerate(((0, 100, "build"), (200, 300, "build"), (400, 500, "finish"), (600, 700, "finish")), 1):
            same.claim(T0 + a - 2).receipt(T0 + a - 1, "attempt", n=k, kind=kind, actor="session")
            same.receipt(T0 + a, "confirmed", n=k, kind=kind, actor="session", tip=A)
            same.receipt(T0 + b, "ended", n=k, kind=kind, outcome="built" if kind == "build" else "launched", end_tip=A)
        same.move(T0 + 3060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 3000, "base": "?"})
        same.put(T0 + 9900, "session", "e2", tip=B, job_id="jub2")
        same.job = "jub2"
        same.claim(T0 + 9998).receipt(T0 + 9999, "attempt", n=5, kind="build", actor="session")
        same.receipt(T0 + 10000, "confirmed", n=5, kind="build", actor="session", tip=B)
        same.receipt(T0 + 10600, "ended", n=5, kind="build", outcome="built", end_tip=B)
        same.claim(T0 + 10698).receipt(T0 + 10699, "attempt", n=6, kind="finish", actor="session")
        same.receipt(T0 + 10700, "confirmed", n=6, kind="finish", actor="session", tip=B)
        same.receipt(T0 + 10800, "ended", n=6, kind="finish", outcome="launched", end_tip=B)
        same.move(T0 + 11060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 11000})
        got_same = report(same)
        self.assertEqual((got_same["runs_per_step"]["median"], got_same["runs_per_step"]["mean"],
                          got_same["runs_per_step"]["unknown_base"], got_same["overhead"]["median_pct"],
                          got_same["overhead"]["within_500_pct"]), (2.0, 2.0, 1, 66.7, 100.0))
        # Finding 4: landing with merge_at < U <= proof stamp is counted in Window 2, never dropped from both
        edge = T0 + 2000
        straddle = Log("es", "claude/x/2026-12-25-straddle", job="js1").put(T0, "session", "es", tip=A)
        straddle.claim(T0 + 98).receipt(T0 + 99, "attempt", n=1, kind="build", actor="session")
        straddle.receipt(T0 + 100, "confirmed", n=1, kind="build", actor="session", tip=A)
        straddle.receipt(T0 + 700, "ended", n=1, kind="build", outcome="built", end_tip=A)
        straddle.claim(T0 + 798).receipt(T0 + 799, "attempt", n=2, kind="finish", actor="session")
        straddle.receipt(T0 + 800, "confirmed", n=2, kind="finish", actor="session", tip=A)
        straddle.receipt(T0 + 900, "ended", n=2, kind="finish", outcome="launched", end_tip=A)
        straddle.move(edge + 300, "word", "done", "sweep", op="prove", road="landed", landed={"at": edge - 60})
        w1 = report(straddle, since=T0, until=edge)
        w2 = report(straddle, since=edge, until=edge + 14 * DAY)
        self.assertEqual(((w1["runs_per_step"]["n"], w1["overhead"]["n"]), (w2["runs_per_step"]["n"], w2["overhead"]["n"])),
                         ((0, 0), (1, 1)))
        # Finding 6, 7, 8: moves-only roads (no queue double-count or refused count), non-short-circuiting park code, gate="ci"
        ret = Log("er", "claude/x/2026-12-25-ret2", job="jret2").put(T0, "session", tip=A)
        ret.move(T0 + 10, "put", "queued", "tick", op="put", road="refinish", op_id="op-r1")
        ret.move(T0 + 15, "held", "running", "tick", op="put", road="stand", op_id="op-r2")
        ret.add("queue", T0 + 10, event="enqueued", road="refinish")
        ret.add("queue", T0 + 12, event="enqueued", road="stand", result="refused")
        ret.move(T0 + 20, "word", "parked", "sweep", op="settle", park_code="land", code="vendor-clean")
        ret.move(T0 + 25, "word", "parked", "sweep", op="settle", park_code="land", code="built")
        ret.move(T0 + 30, "word", "parked", "sweep", op="settle", park_code="cap-review", code="cap-review")
        ret.receipt(T0 + 40, "attempt", attempt="vc1", kind="vendor", actor="session")
        ret.receipt(T0 + 45, "failed", attempt="vc1", kind="vendor", outcome="refused", gate="ci", actor="session")
        got_ret = report(ret, here=("moves", "queue", "attempts"))["retire"]
        self.assertEqual({k: v for k, v in got_ret["roads"].items() if v}, {"refinish": 1, "stand": 1})
        self.assertEqual({k: v for k, v in got_ret["parks"].items() if v}, {"built": 1, "cap-review": 1, "land": 2, "vendor-clean": 1})
        self.assertEqual(got_ret["ci_waits_unanswered"], 1)
        self.assertIsNone(report(ret, here=("queue",))["retire"]["roads"])

    def ran(self, log, *runs, tip=A):
        """RUNS, each (start, end, kind), on LOG's entry as it stands."""
        for a, b, kind in runs:
            log.claim(T0 + a - 2).receipt(T0 + a, "confirmed", kind=kind, actor="session", tip=tip)
            log.receipt(T0 + b, "ended", kind=kind, outcome="built" if kind == "build" else "launched", end_tip=tip)
        return log

    def two(self, second, first=None, put=2000, runs=()):
        """Entry e1 lands at T0+1000 after a build and a finish; e2, put at PUT, has RUNS and lands as SECOND says."""
        log = self.ran(Log("e1", "claude/x/2026-12-25-two", job="jt1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"), (700, 800, "finish"))
        log.put(T0 + put, "session", "e2", tip=B, job_id="jt2") if put > 1000 else log.move(T0 + put, "put", "queued", op="put", id="e2", job_id="jt2", branch=log.branch, repo=log.repo)
        log.move(T0 + 1060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1000} if first is None else first, id="e1", job_id="jt1")
        log.entry, log.job = "e2", "jt2"
        self.ran(log, *runs, tip=B)
        return log.move(T0 + 9060, "word", "done", "sweep", op="prove", road="landed", landed=second)

    def test_a_second_landing_is_counted_once_and_a_repeat_of_the_first_never(self):
        said = lambda log: {k: v for k, v in report(log)["runs_per_step"].items() if v and k in ("n", "no_runs", "unknown_base", "landing_only")}
        self.assertEqual(said(self.two({"at": T0 + 9000})), {"n": 1, "no_runs": 1})   # its receipts are lost: seen, not dropped
        self.assertEqual(said(self.two({})), {"n": 1, "no_runs": 1})   # put again since, so a bound is another merge
        self.assertEqual(said(self.two({"at": T0 + 1000})), {"n": 1})
        self.assertEqual(said(self.two({}, put=500)), {"n": 1})   # both entries proved by the one merge
        self.assertEqual(said(self.two({"at": T0 + 1000, "base": "?"}, {"at": T0 + 1000, "base": "?"}, put=500)), {"unknown_base": 1})
        self.assertEqual(said(self.two({"at": T0 + 9000, "base": "?"}, {"at": T0 + 1000, "base": "?"})), {"unknown_base": 2})
        self.assertEqual(said(self.two({"at": T0 + 9000}, {}, put=500)), {"n": 1, "no_runs": 1})   # told by T0+1060, so not the merge at T0+9000
        for first, want in (({}, {"n": 1, "no_runs": 1}), ({"base": "?"}, {"no_runs": 1, "unknown_base": 1})):   # a hand-over known by a bound
            bound = self.ran(Log("e1", "claude/x/2026-12-25-bound", job="jb1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"))
            bound.move(T0 + 1060, "depart", "landing", "sweep", action="replaced", next_id="e2", op="prove", landed=first)
            bound.entry, bound.job = "e2", "jb2"
            self.assertEqual(said(bound.move(T0 + 9060, "word", "done", "sweep", op="prove", road="landed", landed={})), want)
        handed = self.ran(Log("e1", "claude/x/2026-12-25-hand", job="jh1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"))
        handed.move(T0 + 1060, "depart", "landing", "sweep", action="replaced", next_id="e2", op="prove", landed={"at": T0 + 1000})
        handed.entry, handed.job = "e2", "jh2"
        handed.move(T0 + 9060, "word", "done", "sweep", op="prove", road="landed", landed={})
        self.assertEqual(said(handed), {"n": 1, "no_runs": 1})   # a waiting --next was put when it took the key

    def test_a_run_begun_after_its_own_entry_landed_is_no_part_of_the_next_landing(self):
        log = self.ran(Log("e1", "claude/x/2026-12-25-late", job="jl1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"), (1010, 1040, "finish"))
        log.move(T0 + 1060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1000})
        log.put(T0 + 2000, "session", "e2", tip=B, job_id="jl2").job = "jl2"
        self.ran(log, (2100, 2700, "build"), (2800, 2900, "finish"), tip=B)
        log.move(T0 + 3060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 3000})
        got = report(log)["runs_per_step"]
        self.assertEqual((got["n"], got["median"], got["mean"], got["landing_only"]), (2, 1.5, 1.5, 0))

    def test_a_run_goes_to_its_own_entrys_landing_when_the_one_before_was_seen_late(self):
        log = self.ran(Log("e1", "claude/x/2026-12-25-seen", job="js1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"))
        log.put(T0 + 2000, "session", "e2", tip=B, job_id="js2").job = "js2"
        self.ran(log, (2100, 2700, "build"), tip=B)
        log.move(T0 + 5000, "word", "done", "sweep", op="prove", road="landed", landed={}, id="e1", job_id="js1")
        self.ran(log, (8000, 8100, "finish"), tip=B)
        log.move(T0 + 9060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 9000})
        got = report(log)["runs_per_step"]
        self.assertEqual((got["n"], got["median"], got["landing_only"]), (2, 1.5, 0))

    def test_a_run_goes_to_the_landing_of_the_entry_that_replaced_its_own(self):
        log = self.ran(Log("e1", "claude/x/2026-12-25-again", job="jg1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"))
        log.move(T0 + 2000, "put", "queued", op="put", id="e2", job_id="jg2", branch=log.branch, repo=log.repo)
        log.entry, log.job = "e2", "jg2"
        self.ran(log, (2100, 2700, "build"), tip=B).put(T0 + 4000, "session", "e3", tip=B, job_id="jg3").job = "jg3"
        log.move(T0 + 5000, "word", "done", "sweep", op="prove", road="landed", landed={}, id="e1", job_id="jg1")
        self.ran(log, (8000, 8100, "finish"), tip=B)
        log.move(T0 + 9060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 9000})
        got = report(log)["runs_per_step"]
        self.assertEqual((got["n"], got["median"], got["landing_only"]), (2, 1.5, 0))

    def test_an_older_entrys_untimed_removal_takes_no_landing_away(self):
        for said in ({}, {"base": "?"}):
            log = self.ran(Log("e2", "claude/x/2026-12-25-old", job="jr2").put(T0 - 7200, "session", "e2", tip=A), (0, 600, "build"), (700, 800, "finish"))
            log.move(T0 + 1060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1000})
            log.move(T0 + 5 * DAY, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"}, proved=said, id="e1", job_id="jr1",
                     branch=log.branch)
            got = report(log)["runs_per_step"]
            self.assertEqual((got["n"], got["median"], got["unknown_base"]), (1, 2, 0))

    def test_a_main_landing_is_not_lost_in_one_on_another_branch_or_of_no_known_base(self):
        dev = self.two({}, put=500, runs=())
        dev.rows["moves"] = [r for r in dev.rows["moves"] if r.line.get("id") != "e1" or r.line.get("move") != "word"]
        dev.move(T0 + 1060, "depart", "landing", "sweep", action="replaced", next_id="e9", op="prove", landed={"at": T0 + 1000, "base": "dev"}, id="e1", job_id="jt1")
        self.assertEqual(report(dev)["runs_per_step"]["no_runs"], 1)
        got = report(self.two({}, {"base": "?"}, put=500))["runs_per_step"]
        self.assertEqual((got["n"], got["unknown_base"]), (1, 0))

    def test_one_merge_of_two_entries_counts_in_one_window(self):
        log = self.ran(Log("e1", "claude/x/2026-12-25-once", job="jo1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"))
        log.move(T0 + 500, "put", "queued", op="put", id="e2", job_id="jo2", branch=log.branch, repo=log.repo)
        log.move(T0 + 1060, "word", "done", None, op="prove", id="e1", job_id="jo1")   # names no road
        log.move(T0 + 1090, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1000}, id="e2", job_id="jo2")
        log.move(T0 + 8 * DAY, "depart", "done", "sweep", action="removed", op="expire", proof={"road": "landed"}, proved={"at": T0 + 1000},
                 id="e1", job_id="jo1", cohort={"step": "S1", "doc": "docs/d.md", "id": "c1", "at": T0})
        ns = [report(log, since=a, until=b)["runs_per_step"]["n"] for a, b in ((T0 - DAY, T0 + 7 * DAY), (T0 + 7 * DAY, T0 + 14 * DAY), (T0 - DAY, T0 + 14 * DAY))]
        self.assertEqual(ns, [1, 0, 1])

    def test_a_plain_put_over_a_landed_entry_hands_nothing_on(self):
        for word in (True, False):   # the same history, with that line in the log and before it
            log = self.ran(Log("e1", "claude/x/2026-12-25-plain", job="jp1").put(T0 - 7200, "session", "e1", tip=A), (0, 600, "build"), (700, 800, "finish"))
            dev = {"at": T0 + 1000, "base": "dev"}
            log.move(T0 + 1060, "word", "done", "sweep", op="prove", road="landed", landed=dev) if word else None
            log.move(T0 + DAY, "depart", "done", "session", action="replaced", next_id="e2", op="put", proof={"road": "landed"}, proved=dev)
            log.entry, log.job = "e2", "jp2"
            log.move(T0 + DAY, "put", "queued", op="put", branch=log.branch, repo=log.repo)
            self.ran(log, (DAY + 100, DAY + 700, "build"), (DAY + 800, DAY + 900, "finish"), tip=B)
            log.move(T0 + DAY + 1060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + DAY + 1000})
            self.assertEqual((word, report(log)["runs_per_step"]["median"]), (word, 4))

    def test_a_step_whose_start_the_log_does_not_hold_is_counted_apart(self):
        log = self.ran(Log("e1", "claude/x/2026-12-25-cut", job="jc1"), (0, 600, "build"), (700, 800, "finish"))   # its put is older
        log.move(T0 + 1060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1000})
        got = report(log)
        self.assertEqual([(got[k]["n"], got[k]["cut_off"]) for k in ("runs_per_step", "overhead")], [(0, 1), (0, 1)])
        for first, want in ((T0 - 9 * DAY, (0, 1)), (T0 - 7200, (1, 0))):   # it opens on a put of a step first put long before, and on that one
            log = Log("e1", "claude/x/2026-12-25-later", job="jc2").put(T0 - 7200, "session", "e1", tip=A, cohort={"step": "S1", "doc": "docs/d.md", "id": "c", "at": first})
            self.ran(log, (0, 600, "build")).move(T0 + 1060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 1000})
            got = report(log)["runs_per_step"]
            self.assertEqual((got["n"], got["cut_off"]), want)

    def test_a_goal_missed_by_a_hair_does_not_print_as_its_target(self):
        log = Log("e1", "claude/x/2026-12-25-hair", job="jh1").put(T0 - 7200, "session", "e1", tip=A)
        for i in range(125):
            log.receipt(T0 + i, "confirmed", attempt="c%d" % i, actor="session")
        for i in range(63):
            log.receipt(T0 + i, "failed", attempt="f%d" % i, outcome="refused")
        self.assertEqual(report(log)["goals"]["G6_refused_per_started"], 0.51)   # 0.504
        logs = []
        for i in range(209):   # 188 within 500 % is 89.95 %, and 419 runs over 209 landings are 2.005 each
            log = self.ran(Log("e%d" % i, "claude/x/2026-12-25-h%d" % i, job="jh%d" % i).put(T0 - 7200, "session", "e%d" % i, tip=A), (0, 600, "build"), (700, 710, "finish"))
            log = self.ran(log, (720, 730, "finish")) if not i else log
            at = T0 + (1000 if i < 188 else 9000)
            logs.append(log.move(at + 60, "word", "done", "sweep", op="prove", road="landed", landed={"at": at}))
        got = report(*logs)["goals"]
        self.assertEqual((got["G5_within_500_pct"], got["G3_mean_runs_per_step"]), (89.9, 2.01))

    def test_a_landing_with_a_start_no_receipt_tells_of_is_counted_apart(self):
        def two(at=None, entry="e1", direct=None, late=False):
            """A build and a finish that land, beside a start AT of ENTRY, or a DIRECT try, whose receipts are not here."""
            log = Log("e1", "claude/x/2026-12-25-lost", job="jl1").put(T0 - 7200, "session", "e1", tip=A)
            log.claim(T0 + at).move(T0 + at + 1, "start", "running", lease=log.n, id=entry) if at is not None and not late else None
            log.rows["attempts"] += [cases.Row(None, "direct", "alpha", "", {"t": T0 + 10, "event": e, "attempt": "d", "branch": log.branch, "kind": "build",
                                                                       "actor": "person", "store": "direct"}) for e in direct or ()]
            self.ran(log, (1000, 1600, "build"), (1700, 1800, "finish"))
            log.move(T0 + 2060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 2000})
            log.claim(T0 + at).move(T0 + at + 1, "start", "running", lease=log.n, id=entry) if late else None
            got = report(log)
            return [(got[k]["n"], got[k]["unread"]) for k in ("runs_per_step", "overhead")]
        self.assertEqual(two(), [(1, 0), (1, 0)])
        self.assertEqual(two(0), [(0, 1), (0, 1)])
        self.assertEqual(two(3000, late=True), [(1, 0), (1, 0)])   # begun after its own entry landed
        self.assertEqual(two(direct=("attempt",)), [(0, 1), (0, 1)])   # one no queue took has no start line
        self.assertEqual(two(direct=("attempt", "failed")), [(1, 0), (1, 0)])
        log = Log("e1", "claude/x/2026-12-25-none", job="jl2").put(T0 - 7200, "session", "e1", tip=A).claim(T0).move(T0 + 1, "start", "running", lease=1)
        got = report(log.move(T0 + 2060, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 2000}))
        self.assertEqual([got["runs_per_step"][k] for k in ("unread", "no_runs", "landing_only")], [1, 0, 0])   # it may have been a build
        self.assertEqual(got["pending"]["G3_median_runs_per_step"], "no landed step in the window was read whole")

    def test_a_start_with_no_receipt_goes_to_its_own_entry_s_landing(self):
        log = self.two({"at": T0 + 9000}, runs=((8000, 8600, "build"),))
        log.move(T0 + 7000, "claim", "claimed", "sweep", n=9).move(T0 + 7001, "start", "running", lease=9)   # e2's, after e1 landed
        got = report(log)["runs_per_step"]
        self.assertEqual((got["n"], got["median"], got["unread"]), (1, 2, 1))

    def test_retire_tells_the_ticks_roadless_puts_and_counts_a_card_once(self):
        log = Log("e1", "claude/x/2026-12-25-tick", job="jt1").put(T0, "tick", kind="build").put(T0 + 10, "tick", "e2", kind="finish")
        log.put(T0 + 20, "tick", "e3", kind="finish", road="red").put(T0 + 30, "session", "e4", kind="build")
        for at in (40, 50, 60):   # a card the logbook refused is written again
            log.add("queue", T0 + at, event="card", card="queue-no-room", host="one")
        got = report(log, here=("moves", "queue", "attempts"))["retire"]
        self.assertEqual((got["tick_unsaid"], got["roads"]["red"], got["cards"]), (1, 1, {"queue-no-room": 1}))

    def test_retire_counts_a_park_with_no_code_and_a_branch_gone_with_no_earlier_park(self):
        log = Log("e1", "claude/x/2026-12-25-bare", job="jb1").move(T0 + 10, "word", "parked", "sweep", op="settle", word="poison-park")
        log.move(T0 + 20, "set", "parked", "sweep", op="branch-gone", park_code="branch-gone", id="e2")
        log.move(T0 + 30, "set", "parked", "sweep", op="set", park_code="unproved", id="e3")   # says again what stood before the log
        log.move(T0 + 40, "word", "parked", "sweep", op="settle", park_code="after-merge", id="e4")
        log.move(T0 + 50, "set", "parked", "sweep", op="branch-gone", word="branch-gone", id="e5")   # an older host's names no code
        log.move(T0 + 60, "word", "parked", "sweep", op="settle", park_code="vendor-lifetime-cap", id="e6")
        self.assertEqual({k: v for k, v in report(log)["retire"]["parks"].items() if v},
                         {"after-merge": 1, "branch-gone": 2, "none": 1, "vendor-lifetime-cap": 1})

    def test_done_expiry_departures_do_not_count_pre_window_landings_in_later_windows(self):
        # Window [T0 + 15d, T0 + 29d): Day 2 merge whose original word line fell outside the moves window
        # and whose done entry expires on Day 16 must not count in G3/G5, while still advancing prev_at.
        win_since, win_until = T0 + 15 * DAY, T0 + 29 * DAY
        lost_word = Log("e1", "claude/x/2026-12-25-exp1", job="je1")
        lost_word.receipt(T0 + 2 * DAY, "confirmed", n=1, kind="build", actor="session", tip=A)
        lost_word.receipt(T0 + 2 * DAY + 600, "ended", n=1, kind="build", outcome="built", end_tip=A)
        lost_word.receipt(T0 + 2 * DAY + 700, "confirmed", n=2, kind="finish", actor="session", tip=A)
        lost_word.receipt(T0 + 2 * DAY + 800, "ended", n=2, kind="finish", outcome="launched", end_tip=A)
        lost_word.move(T0 + 16 * DAY, "depart", "done", "sweep", action="removed", op="expire",
                       proof={"road": "landed"}, proved={"at": T0 + 2 * DAY + 900})
        # Pre-S13 word line (state="done", no road) on Day 10: its departure on Day 17 is the first proof, so it counts there
        pre_s13 = Log("e2", "claude/x/2026-12-25-exp2", job="je2").put(T0 + 10 * DAY - 1000, "session", "e2", tip=A)
        pre_s13.claim(T0 + 10 * DAY - 900).receipt(T0 + 10 * DAY - 890, "confirmed", n=1, kind="build", actor="session", tip=A)
        pre_s13.receipt(T0 + 10 * DAY - 290, "ended", n=1, kind="build", outcome="built", end_tip=A)
        pre_s13.claim(T0 + 10 * DAY - 200).receipt(T0 + 10 * DAY - 190, "confirmed", n=2, kind="finish", actor="session", tip=A)
        pre_s13.receipt(T0 + 10 * DAY - 90, "ended", n=2, kind="finish", outcome="launched", end_tip=A)
        pre_s13.move(T0 + 10 * DAY, "word", "done", None, op="prove")
        pre_s13.move(T0 + 17 * DAY, "depart", "done", "sweep", action="removed", op="expire",
                     proof={"road": "landed"}, proved={"at": T0 + 10 * DAY - 50})
        # Untimed done expiry departure (no over[i], no proved.at) on Day 18 must not count in later window either
        untimed = Log("e3", "claude/x/2026-12-25-exp3", job="je3")
        untimed.receipt(T0 + 3 * DAY, "confirmed", n=1, kind="build", actor="session", tip=A)
        untimed.receipt(T0 + 3 * DAY + 600, "ended", n=1, kind="build", outcome="built", end_tip=A)
        untimed.move(T0 + 18 * DAY, "depart", "done", "sweep", action="removed", op="expire",
                     proof={"road": "landed"}, proved={})
        got = report(lost_word, untimed, since=win_since, until=win_until)
        self.assertEqual((got["runs_per_step"]["n"], got["runs_per_step"]["unknown_base"], got["overhead"]["n"]), (0, 0, 0))
        early, late = (report(pre_s13, since=a, until=b)["runs_per_step"]["n"] for a, b in ((T0 + DAY, win_since), (win_since, win_until)))
        self.assertEqual((early, late), (0, 1))
        # Later main merge on the same branch as lost_word must not absorb Day 2's runs
        lost_word.put(T0 + 17 * DAY, "session", "e1-b", tip=B, job_id="je1b")
        lost_word.job = "je1b"
        lost_word.claim(T0 + 17 * DAY + 10).receipt(T0 + 17 * DAY + 20, "confirmed", n=3, kind="build", actor="session", tip=B)
        lost_word.receipt(T0 + 17 * DAY + 620, "ended", n=3, kind="build", outcome="built", end_tip=B)
        lost_word.claim(T0 + 17 * DAY + 700).receipt(T0 + 17 * DAY + 710, "confirmed", n=4, kind="finish", actor="session", tip=B)
        lost_word.receipt(T0 + 17 * DAY + 810, "ended", n=4, kind="finish", outcome="launched", end_tip=B)
        lost_word.move(T0 + 17 * DAY + 960, "word", "done", "sweep", op="prove", road="landed",
                       landed={"at": T0 + 17 * DAY + 920})
        got2 = report(lost_word, since=win_since, until=win_until)
        self.assertEqual((got2["runs_per_step"]["n"], got2["runs_per_step"]["median"], got2["runs_per_step"]["mean"],
                          got2["overhead"]["median_pct"]), (1, 2.0, 2.0, 50.0))

    def test_retire_parks_ignores_redrive_and_bookkeeping_sets_and_counts_reclass(self):
        find_core.require()
        import common
        dq_path = common.tool("dispatch-queue")
        if not dq_path:
            self.skipTest("no wharf-runs in this copy")
        q = common.load_source("verdict_retire_dq", str(dq_path))
        rd = common.load_source("verdict_retire_rd", str(Path(dq_path).parent / "redrive.py"))
        base = {"repo": "alpha", "topic": "ret", "state": "parked", "step": 1, "step_since": 0,
                "history": [{"n": 1, "outcome": "built"}], "lease_n": 1, "needs": [], "args": [], "env": {},
                "queued_at": T0 - 20 * DAY, "put_at": T0 - 20 * DAY, "by": "sess", "from": "one", "session": "s1", "tip": A}
        entries, raw = {}, []
        store_stub = types.SimpleNamespace(name="fleet")
        # 1) redrive send + close on vendor-held parked 20 days before window
        k1 = "alpha--rv1"
        entries[k1] = {**base, "id": "ev1", "key": k1, "job_id": "jv1", "kind": "build", "branch": "claude/x/2026-12-25-rv1",
                       "park": {"cls": "unfinished", "code": "vendor-held", "wake": None, "at": T0 - 20 * DAY,
                                "reason": "held", "tip": A}}
        op_send = rd.operation(q, store_stub, k1, entries[k1], "send", "sent", at=T0 + 100)
        q.apply_changes(entries, [op_send], raw)
        op_close = rd.operation(q, store_stub, k1, entries[k1], "close", "closed", rid=op_send["rid"], result="sent", at=T0 + 200)
        q.apply_changes(entries, [op_close], raw)
        # 2) land_put_step decline on land park parked 20 days before window
        k2 = "alpha--rv2"
        entries[k2] = {**base, "id": "ev2", "key": k2, "job_id": "jv2", "kind": "build", "branch": "claude/x/2026-12-25-rv2",
                       "ran_on": "one", "park": {"cls": "unfinished", "code": "land", "wake": "lander-put",
                                                 "at": T0 - 20 * DAY, "reason": "built"}}
        said = {"n": 1, "at": T0 + 300, "host": "one", "rc": 1, "why": "declined"}
        q.apply_changes(entries, [{"op": "set", "key": k2, "at": T0 + 300,
                                   "fields": {"land_put": said, "park": q.land_park(dict(entries[k2], land_put=said))},
                                   "cond": {"id": "ev2"}}], raw)
        # 3) handback_live_word + park_free_op on worktree park parked 20 days before window
        k3 = "alpha--rv3"
        entries[k3] = {**base, "id": "ev3", "key": k3, "job_id": "jv3", "kind": "build", "branch": "claude/x/2026-12-25-rv3",
                       "park": {"cls": q.HANDBACK_CLS, "code": "worktree", "wake": "handback", "at": T0 - 20 * DAY, "reason": "wt"}}
        q.apply_changes(entries, [{"op": "set", "key": k3, "at": T0 + 400,
                                   "fields": {"park": dict(entries[k3]["park"], live_on="one", live_at=T0 + 400)},
                                   "cond": {"id": "ev3", "state": q.PARKED}}], raw)
        q.apply_changes(entries, [{"op": "set", "key": k3, "at": T0 + 500,
                                   "fields": {"park": q.park_unlive(entries[k3])}, "mover": True,
                                   "cond": {"id": "ev3", "state": q.PARKED}}], raw)
        # 4) genuine launch_declined_op reclass from land -> launch-declined
        k4 = "alpha--rv4"
        entries[k4] = {**base, "id": "ev4", "key": k4, "job_id": "jv4", "kind": "build", "branch": "claude/x/2026-12-25-rv4",
                       "land_end_session": "s4", "session": "s4",
                       "park": {"cls": "person", "code": "land", "wake": "landed", "at": T0 - 10, "by": "one", "reason": "built"}}
        op_dec = q.launch_declined_op(k4, entries[k4], "s4", "mode ask", "launch-declined", at=T0 + 600)
        op_dec["at"] = T0 + 600
        q.apply_changes(entries, [op_dec], raw)
        self.assertEqual(len(raw), 6)   # 2 redrive + 1 land_put + 2 handback + 1 launch_declined
        rows = [cases.Row(None, "fleet", "alpha", m["key"], {**m, "at": T0 + 100 + i * 10, "uid": "uv%d" % i, "op_id": "opv%d" % i})
                for i, m in enumerate(raw)]
        read = sc.Read({"moves": rows, "queue": [], "attempts": []}, [], {"moves": [{}], "queue": [None], "attempts": [None]}, [], [])
        got = sv.report(read, [], T0, T0 + 7 * DAY, T0 + 7 * DAY, {"complete": True})["retire"]["parks"]
        self.assertEqual({k: v for k, v in got.items() if v}, {"launch-declined": 1})
        self.assertEqual((got["vendor-held"], got["land"], got["worktree"]), (0, 0, 0))
        # finish-result set reclass counts once; a later same-code set after a pre-window park does not
        extra = Log("ef", "claude/x/2026-12-25-fr", job="jfr")
        extra.move(T0 - 60, "word", "parked", "sweep", op="settle", park_code="ask")
        extra.move(T0 + 50, "set", "parked", "sweep", op="set", park_code="ask")
        extra.move(T0 + 60, "set", "parked", "sweep", op="finish-result", word="finish-result", park_code="stopped", gate="G4")
        got2 = report(extra, since=T0, until=T0 + 7 * DAY)["retire"]["parks"]
        self.assertEqual({k: v for k, v in got2.items() if v}, {"G4": 1, "stopped": 1})


class Keys(unittest.TestCase):
    GOALS = {"G1_clean_48h_pct", "G1_inconclusive", "G2_boundary_median_h", "G2_boundary_p90_h", "G2_boundary_gt_1h_pct",
             "G3_median_runs_per_step", "G3_mean_runs_per_step", "G4_parks_no_wake", "G5_median_wall_overhead_pct", "G5_within_500_pct",
             "G6_refused_per_started"}

    def test_every_goal_has_its_key_and_a_null_one_its_reason(self):
        for logs in ((), (one(),), (moved(0, "tick", 60).start(T0 + 70, "tick", A),)):
            got = report(*logs)
            self.assertEqual(set(got["goals"]), self.GOALS)
            self.assertEqual({k for k, x in got["goals"].items() if x is None}, set(got["pending"]))
        self.assertEqual(self.GOALS - set(got["pending"]), {"G1_inconclusive", "G6_refused_per_started",
                                                            *(k for k in self.GOALS if k.startswith("G2_"))})
        # All 11 goals populated at once -> pending is empty
        done = Log("e0", "claude/x/2026-12-25-all", job="ja0").put(T0, "session", tip=A)
        done.claim(T0 + 10).receipt(T0 + 11, "attempt", n=1, kind="build", actor="session")
        done.receipt(T0 + 12, "confirmed", n=1, kind="build", actor="session", tip=A)
        done.receipt(T0 + 612, "ended", n=1, kind="build", outcome="built", end_tip=A)
        done.claim(T0 + 700).receipt(T0 + 701, "attempt", n=2, kind="finish", actor="tick")
        done.receipt(T0 + 702, "confirmed", n=2, kind="finish", actor="tick", tip=A)
        done.receipt(T0 + 800, "ended", n=2, kind="finish", outcome="launched", end_tip=A)
        done.move(T0 + 960, "word", "done", "sweep", op="prove", road="landed", landed={"at": T0 + 900})
        got = report(done, cohort={"pct": 85.0, "inconclusive": False, "denominator": 20},
                     queue={"parked": 0, "no_wake": 0, "person": 0, "person_no_wake": 0, "by_code": {}, "unplaced": 0, "counts": {}})
        self.assertEqual(got["pending"], {})
        self.assertEqual((got["goals"]["G1_clean_48h_pct"], got["goals"]["G3_mean_runs_per_step"], got["goals"]["G4_parks_no_wake"],
                          got["goals"]["G5_median_wall_overhead_pct"], got["goals"]["G6_refused_per_started"]), (85.0, 2.0, 0, 48.0, 0.0))

    def test_a_wait_until_a_run_nobody_is_known_to_have_started_has_its_reason(self):
        log = Log().direct(T0, "confirmed", actor="tick").direct(T0 + 9, "ended", actor="tick").direct(T0 + 7200, "confirmed", attempt="b", actor=None)
        self.assertEqual([report(x)["pending"]["G2_boundary_median_h"] for x in (log, one())],
                         ["nobody knows who started the runs that followed", "no run in the window was followed by another"])

    def test_a_log_not_here_is_no_zero(self):
        got = report(one(), here=("attempts",))
        self.assertEqual((got["cohort"], got["stops"], got["person"], got["doubles"], got["boundary"], got["runs_per_step"],
                          got["overhead"], got["starts"]["session"], got["goals"]["G6_refused_per_started"]),
                         (None, None, None, None, None, None, None, 1, 0.0))
        self.assertEqual(got["pending"]["G1_clean_48h_pct"], "no moves log is here")
        self.assertEqual(got["pending"]["G1_inconclusive"], "no moves log is here")
        self.assertEqual(got["pending"]["G2_boundary_p90_h"], "no moves log is here")   # which alone tells a merge or a cancel
        self.assertEqual(got["pending"]["G3_mean_runs_per_step"], "no moves log is here")
        self.assertEqual(got["pending"]["G5_within_500_pct"], "no moves log is here")
        self.assertEqual(got["pending"]["G4_parks_no_wake"], "no queue snapshot is here")
        got = report(one(), here=("moves",), queue_unread=True)
        self.assertEqual((got["starts"], got["boundary"], got["runs_per_step"], got["overhead"], got["attempts"],
                          got["stops"]["n"], got["goals"]["G1_inconclusive"]), (None, None, None, None, None, 1, True))
        self.assertEqual(got["pending"]["G1_clean_48h_pct"], "no doc steps were first put in the window")
        self.assertEqual(got["pending"]["G2_boundary_p90_h"], "no attempt receipts are here")
        self.assertEqual(got["pending"]["G3_median_runs_per_step"], "no attempt receipts are here")
        self.assertEqual(got["pending"]["G4_parks_no_wake"], "the queue snapshot is unread")
        self.assertEqual(got["pending"]["G6_refused_per_started"], "no attempt receipts are here")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])

"""step_verdict's cases (queue-root-cause S23), on step_timeline_cases' rows; run by step-report.sh."""
import sys
import unittest

sys.path.insert(0, sys.argv[1])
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


def report(*logs, since=SINCE, until=UNTIL, cutoff=None, whole=True, captures=(), here=("moves", "attempts"), named=False, cohort=None):
    cutoff = until if cutoff is None else cutoff
    read = sc.Read({k: [r for g in logs for r in g.rows[k]] for k in sc.KINDS}, list(captures), {k: [{}] if k in here else [None] for k in sc.KINDS}, [], [])
    return sv.report(read, steps(*logs, cutoff=cutoff), since, until, cutoff, {"complete": whole}, named, cohort=cohort)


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


class Keys(unittest.TestCase):
    GOALS = {"G1_clean_48h_pct", "G1_inconclusive", "G2_boundary_median_h", "G2_boundary_p90_h", "G2_boundary_gt_1h_pct",
             "G3_median_runs_per_step", "G3_mean_runs_per_step", "G4_parks_no_wake", "G5_median_wall_overhead_pct", "G5_within_500_pct",
             "G6_refused_per_started"}

    def test_every_goal_has_its_key_and_a_null_one_its_reason(self):
        for logs in ((), (one(),), (moved(0, "tick", 60).start(T0 + 70, "tick", A),)):
            got = report(*logs)
            self.assertEqual(set(got["goals"]), self.GOALS)
            self.assertEqual({k for k, x in got["goals"].items() if x is None}, set(got["pending"]))
        self.assertEqual(self.GOALS - set(got["pending"]), {"G1_inconclusive", *(k for k in self.GOALS if k.startswith("G2_"))})
        got = report(moved(0, "tick", 60).start(T0 + 70, "tick", A),
                     cohort={"pct": 10.3, "inconclusive": False, "denominator": 39})
        self.assertEqual(self.GOALS - set(got["pending"]), {k for k in self.GOALS if k.startswith(("G1_", "G2_"))})
        self.assertEqual((got["goals"]["G1_clean_48h_pct"], got["goals"]["G1_inconclusive"]), (10.3, False))

    def test_a_wait_until_a_run_nobody_is_known_to_have_started_has_its_reason(self):
        log = Log().direct(T0, "confirmed", actor="tick").direct(T0 + 9, "ended", actor="tick").direct(T0 + 7200, "confirmed", attempt="b", actor=None)
        self.assertEqual([report(x)["pending"]["G2_boundary_median_h"] for x in (log, one())],
                         ["nobody knows who started the runs that followed", "no run in the window was followed by another"])

    def test_a_log_not_here_is_no_zero(self):
        got = report(one(), here=("attempts",))
        self.assertEqual((got["cohort"], got["stops"], got["person"], got["doubles"], got["boundary"], got["starts"]["session"]), (None, None, None, None, None, 1))
        self.assertEqual(got["pending"]["G1_clean_48h_pct"], "no moves log is here")
        self.assertEqual(got["pending"]["G1_inconclusive"], "no moves log is here")
        self.assertEqual(got["pending"]["G2_boundary_p90_h"], "no moves log is here")   # which alone tells a merge or a cancel
        got = report(one(), here=("moves",))
        self.assertEqual((got["starts"], got["boundary"], got["stops"]["n"], got["goals"]["G1_inconclusive"]), (None, None, 1, True))
        self.assertEqual(got["pending"]["G1_clean_48h_pct"], "no doc steps were first put in the window")
        self.assertEqual(got["pending"]["G2_boundary_p90_h"], "no attempt receipts are here")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])

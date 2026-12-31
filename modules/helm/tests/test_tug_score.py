"""The dry week's score (bin/tug_score.py, S28 of docs/queue-root-cause-2026-12-15.md): rows in, a verdict out. The
ledger lines are the shapes dispatch-queue's op_moves writes; nothing here reads a queue, a clock or a file."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import tug_score as tug  # noqa: E402

T0 = 1800000000 - 1800000000 % 86400   # a UTC midnight
H, DAY = 3600, 86400
END = T0 + 7 * DAY


def said(job, at, move="claim", lease=1, wait=H, **kw):
    return dict({"scope": "shop", "job": job, "id": "e-" + job, "lease": lease, "move": move, "actor": "tick", "at": at,
                 "deadline": at + wait}, **kw)


def line(job, at, move, **kw):
    return dict({"key": "fleet:shop--" + job, "id": "e-" + job, "job_id": job, "at": at, "move": move, "op": move,
                 "op_id": "%s-%d" % (job, at), "actor": "sweep"}, **kw)


def claim(job, at, n=2, **kw):
    return line(job, at, "claim", n=n, state="claimed", **kw)


def passes(every=1800, skip=(0, 0), slow=(0, 0), took=1500, start=T0, end=END):
    """A pass each EVERY seconds on a 20-minute period, none in the hours SKIP; those in the hours SLOW took TOOK."""
    def within(at, hours):
        return hours[0] * H <= at - T0 < hours[1] * H
    return [{"scope": "shop", "at": at, "took_s": took if within(at, slow) else 60, "period_s": 1200}
            for at in range(start, end, every) if not within(at, skip)]


def score(predictions, moves, runs=None, read=(T0 - DAY, END + H)):
    return tug.score("shop", T0, predictions, moves, passes() if runs is None else runs, read)


def week(matched, of):
    """OF decisions, an hour's bound each: MATCHED claimed in time, the rest never moved."""
    said_rows = [said("j%d" % i, T0 + H) for i in range(of)]
    known = [line("j%d" % i, T0, "put", kind="build", state="queued") for i in range(of)]
    return score(said_rows, known + [claim("j%d" % i, T0 + 2 * H) for i in range(matched)])


class Verdict(unittest.TestCase):
    def test_the_bands(self):
        for matched, of, want in ((7, 10, "pass"), (699, 1000, "repeat"), (4, 10, "repeat"), (399, 1000, "fail"),
                                  (0, 3, "fail"), (3, 3, "pass")):
            got = week(matched, of)
            self.assertEqual((got["verdict"], got["scored"], got["matched"]), (want, of, matched), (matched, of))
        self.assertEqual(week(6999, 10000)["pct"], 69.9)   # never rounded up to the bar

    def test_an_empty_week_scores_nothing(self):
        got = score([], [])
        self.assertEqual((got["verdict"], got["pct"], got["why"]), ("unread", None, ["nothing was scored"]))
        self.assertEqual(score([], [], runs=[])["verdict"], "unread")

    def test_an_incomplete_week_never_qualifies_or_fails(self):
        good, moves = [said("a", T0 + H)], [claim("a", T0 + H + 60)]
        self.assertEqual(score(good, moves)["verdict"], "pass")
        bad = [said("b", T0 + H)]
        for name, kw in (("a day short", {"read": (T0, END - DAY)}),
                         ("read from its second day", {"read": (T0 + DAY, END)}),
                         ("nothing vouched for", {"read": None}),
                         ("a three-hour hole", {"runs": passes(skip=(50, 53))}),
                         ("a hole over an hour", {"runs": passes(skip=(50, 51))}),
                         ("a hole over midnight", {"runs": passes(skip=(23, 25))}),
                         ("the last hours lost", {"runs": passes(skip=(166, 168))}), ("no passes", {"runs": []})):
            for rows in (good, bad):
                self.assertEqual(score(rows, moves, **kw)["verdict"], "unread", name)
        hung = passes(skip=(50, 60))
        # a pass that hung for ten hours read the queue once, at its start
        next(p for p in hung if p["at"] == T0 + 50 * H - 1800)["took_s"] = 10 * H
        self.assertEqual(score(good, moves, runs=hung)["passes"]["holes"], [[T0 + 50 * H - 1800, T0 + 60 * H]])

    def test_a_log_that_names_no_predicted_job_is_unread(self):
        rows = [said("a", T0 + H), said("b", T0 + H)]
        self.assertEqual(score(rows, [claim("z", T0 + H + 60)])["verdict"], "unread")   # another store's, or none
        self.assertEqual(score(rows, [line("a", T0, "start", state="running")])["verdict"], "fail")

    def test_a_row_that_does_not_read_is_evidence_lost(self):
        moves = [claim("a", T0 + H + 60)]
        for bad in (said("a", T0 + H, move="rebase"), said("a", T0 + H, lease=None), said("a", T0 + H, deadline=None),
                    said("a", T0 + H, actor=""), said("a", T0 + H, id=None), {"job": "a"}, "torn"):
            got = score([said("a", T0 + H), bad], moves)
            self.assertEqual((got["verdict"], got["unusable"]), ("unread", 1), bad)
        got = score([said("a", T0 + H), said("z", T0 + H, scope="other", move="rebase")], moves)
        self.assertEqual((got["verdict"], got["unusable"], got["scored"]), ("pass", 0, 1))   # another scope's row
        for at in (T0 - 30 * DAY, END + DAY):   # another week's
            self.assertEqual(score([said("a", T0 + H), said("a", at, move="rebase")], moves)["verdict"], "pass")

    def test_a_day_of_overruns_fails(self):
        good, moves = [said("a", T0 + H)], [claim("a", T0 + H + 60)]

        def over(**kw):
            got = score(good, moves, **kw)
            return got["verdict"], got["passes"]["over"]
        verdict, (lo, hi) = over(runs=passes(slow=(72, 96)))
        self.assertEqual((verdict, hi - lo), ("fail", DAY))
        self.assertTrue(T0 + 60 * H < lo < T0 + 84 * H)
        self.assertEqual(over(runs=passes(slow=(84, 108)))[0], "fail")   # noon to noon: no one calendar day
        # a long pass is one row: 13 hours of 50-minute ones are few of a day's passes and over half its time
        long = passes(skip=(72, 85)) + passes(3000, slow=(72, 85), took=3000, start=T0 + 72 * H, end=T0 + 85 * H)
        self.assertEqual(over(runs=long)[0], "fail")
        self.assertEqual(over(runs=passes(slow=(72, 86), took=1500))[0], "pass")    # 11 h 40 min of 24
        self.assertEqual(over(runs=passes(slow=(72, 84), took=1800)), ("pass", None))   # exactly half
        self.assertEqual(over(runs=passes(slow=(72, 84), took=1801))[0], "fail")
        # the days not read yet change nothing
        self.assertEqual(over(runs=passes(slow=(72, 96)), read=(T0, T0 + 4 * DAY))[0], "fail")
        # never once on time, and idle between: under half the time, and every pass of the day
        self.assertEqual(over(runs=passes(2460, slow=(0, 168), took=1210))[0], "fail")
        self.assertEqual(over(runs=passes(2460, slow=(0, 23), took=1210)), ("pass", None))
        self.assertEqual(over(runs=passes(2460, slow=(0, 30), took=1210, skip=(12, 14))), ("unread", None))

        def every_25(slow):   # a ten-minute period and a pass each 25 minutes, late by ten seconds where SLOW says
            return [{"scope": "shop", "at": at, "took_s": 610 if slow(at - T0) else 60, "period_s": 600}
                    for at in range(T0, END, 1500)]
        late = every_25(lambda s: s < 30 * H and s != 43500)   # late for 30 hours, bar one pass at hour 12
        self.assertEqual(over(runs=late), ("pass", None))
        lost = [dict(p, took_s=None) if p["at"] == T0 + 43500 else p for p in late]
        self.assertEqual(over(runs=lost), ("unread", None))   # its row torn: it may have been on time
        # 24 hours and 10 minutes between two passes on time, though 23:45 from the first late one
        self.assertEqual(over(runs=every_25(lambda s: 10500 < s < 97500))[0], "fail")
        late = [p for p in every_25(lambda s: s < 30 * H) if p["at"] >= T0 + 12 * H]   # the first 12 hours are a hole
        self.assertEqual(over(runs=late), ("unread", None))
        # a pass that hung past the hole after it: the stretch ends where the next pass starts
        hung = passes(3500, slow=(48, 68), took=1210, start=T0 + 48 * H, end=T0 + 67 * H + 1800)
        hung += [{"scope": "shop", "at": T0 + 68 * H, "took_s": 4 * H, "period_s": 1200}]
        hung += passes(end=T0 + 48 * H) + passes(start=T0 + 70 * H)
        self.assertEqual(over(runs=hung), ("unread", None))
        torn = passes(slow=(72, 84), took=1800)
        torn[-1] = dict(torn[-1], took_s=None)   # a lost row adds no slow time
        self.assertEqual(over(runs=torn), ("unread", None))


class Decisions(unittest.TestCase):
    def one(self, predictions, moves, **kw):
        got = score(predictions, moves, **kw)
        return [d["result"] for d in got["decisions"]], got

    def test_repeats_are_one_decision_and_the_first_stands(self):
        rows = [said("a", T0 + H + i * 600) for i in range(12)]   # said each pass, its deadline pushed on each time
        res, got = self.one(rows, [claim("a", T0 + H + 6900)])
        self.assertEqual((res, got["repeated"], got["revised"]), (["missed"], 11, 0))
        rows = [said("a", T0 + H + i * 600, deadline=T0 + 2 * H) for i in range(12)]   # one deadline, soon past
        res, got = self.one(rows, [claim("a", T0 + H + 6900)])
        self.assertEqual((res, got["repeated"], got["unusable"], got["verdict"]), (["missed"], 11, 0, "fail"))
        self.assertEqual(self.one([said("a", T0 + H, wait=-60)], [claim("a", T0 + H + 60)])[0], ["missed"])
        rows = [said("a", T0 + H, move="build"), said("a", T0 + H + 600)]
        res, got = self.one(rows, [claim("a", T0 + H + 900)])
        self.assertEqual((res, got["repeated"], got["revised"]), (["other"], 1, 1))
        res, _ = self.one([rows[1], rows[1], rows[0]], [claim("a", T0 + H + 900)])   # out of order, and copied
        self.assertEqual(res, ["other"])
        rows = [said("a", T0 + H, move="build")] + [said("a", T0 + H + 600 * i) for i in range(1, 6)]
        self.assertEqual(self.one(rows, [])[1]["revised"], 1)   # one change of mind, said five times

    def test_the_next_action_opens_the_next_decision(self):
        moves = [line("a", T0 + 2 * H, "word", op="unpark", was="parked", state="queued"), claim("a", T0 + 3 * H),
                 claim("a", T0 + 9 * H, n=3)]
        rows = [said("a", T0 + H, move="resume"), said("a", T0 + 2 * H), said("a", T0 + 8 * H, lease=2)]
        res, got = self.one(rows, moves)
        self.assertEqual(res, ["matched"] * 3)   # an action of a prediction's own second is the one it already saw
        self.assertEqual(got["by_move"], {"resume": {"scored": 1, "matched": 1}, "claim": {"scored": 2, "matched": 2}})

    def test_bounds(self):
        self.assertEqual(self.one([said("a", T0 + H)], [claim("a", T0 + 2 * H)])[0], ["matched"])
        self.assertEqual(self.one([said("a", T0 + H)], [claim("a", T0 + 2 * H + 1)])[0], ["missed"])
        self.assertEqual(self.one([said("a", T0 + H, lease=0)], [claim("a", T0 + H + 9)])[0], ["stale"])
        rows = [said("a", T0 + H), said("a", T0 + H + 60)]   # a claim in a read's own second, of the lease it read
        self.assertEqual(self.one(rows[:1], [claim("a", T0 + H)])[0], ["matched"])
        self.assertEqual(self.one(rows, [claim("a", T0 + H + 60)])[0], ["matched"])
        # stamped just before the read, pushed after it
        self.assertEqual(self.one(rows, [claim("a", T0 + H + 58)])[0], ["matched"])
        self.assertEqual(self.one(rows[:1], [claim("a", T0 + H - 2)])[0], ["matched"])
        # the wake it said, said again before that wake's push was seen
        rows = [said("a", T0 + H, move="resume"), said("a", T0 + H + 603, move="resume")]
        moves = [line("a", T0 + H + 600, "word", op="unpark", was="parked", state="queued"), claim("a", T0 + H + 1800)]
        res, got = self.one(rows, moves)
        self.assertEqual((res, got["repeated"]), (["matched"], 1))
        # a wrong call, said again before the push of the move that came instead: one mismatch, not two
        cancel = line("a", T0 + H + 600, "word", op="cancel", was="parked", state="done")
        res, got = self.one(rows, [cancel])
        self.assertEqual((res, got["repeated"]), (["other"], 1))
        # a read an hour old, logged as new: the job went on to lease 3, and the wake names none
        moves = [claim("a", T0 + 60), claim("a", T0 + 120, n=3),
                 line("a", T0 + H + 9, "word", op="unpark", was="parked", state="queued")]
        self.assertEqual(self.one([said("a", T0 + H, move="resume")], moves)[0], ["stale"])

    def test_an_open_deadline_is_counted_and_never_scored(self):
        late = [said("a", END - 1800), said("b", END - 1800)]
        moves = [claim("a", END - 900), claim("c", T0 + H + 9)]
        res, got = self.one(late + [said("c", T0 + H)], moves)
        self.assertEqual((res, got["open"], got["scored"], got["verdict"]), (["matched", "open", "open"], 2, 1, "pass"))
        res, got = self.one([said("a", END - H)], [claim("a", END)])   # past the week: censored
        self.assertEqual((res, got["verdict"]), (["open"], "unread"))

    def test_an_episode_of_the_week_before_is_not_this_weeks(self):
        rows = [said("a", T0 - H, wait=3 * H), said("a", T0 + 600), said("a", T0 + 2 * H, lease=2)]
        res, got = self.one(rows, [claim("a", T0 + H), claim("a", T0 + 2 * H + 9, n=3)])
        self.assertEqual((res, got["repeated"], got["decisions"][0]["lease"]), (["matched"], 0, 2))

    def test_the_actor_is_reported_not_scored(self):
        res, got = self.one([said("a", T0 + H)], [claim("a", T0 + H + 9, actor="person")])
        self.assertEqual((res, got["movers"]), (["matched"], {"tick>person": 1}))


class Ledger(unittest.TestCase):
    def test_each_lines_word(self):
        for kw, want in (
                (dict(move="put", op="put", kind="build"), "build"),
                (dict(move="put", op="put", kind="finish"), "land"),
                (dict(move="word", op="land", word="land", was="parked", state="queued"), "land"),
                (dict(move="word", op="redrive", word="redrive", act="land", was="parked", state="queued"), "land"),
                (dict(move="word", op="redrive", word="redrive", act="wake", was="parked", state="queued"), "resume"),
                (dict(move="put", op="resume", kind="build"), "resume"),
                (dict(move="word", op="resume", was="parked", state="queued"), "resume"),
                (dict(move="word", op="settle", word="evidence-unpark", was="parked", state="queued"), "resume"),
                (dict(move="word", op="requeue", was="running", state="queued"), "requeue"),
                (dict(move="word", op="prove", was="landing", state="done"), "prove"),
                (dict(move="word", op="prove", was="landing", state="parked"), "park"),
                (dict(move="word", op="set", was="queued", state="parked"), "park"),
                (dict(move="word", op="cancel", was="parked", state="done"), "cancel"),
                (dict(move="word", op="cancel", was="parked", state="queued"), "cancel"),
                (dict(move="start", op="start", was="claimed", state="running"), None),
                (dict(move="word", op="settle", word="settle", was="running", state="queued"), None),
                (dict(move="word", op="settle", word="poison-park", was="queued", state="parked"), "park"),
                (dict(move="word", op="settle", word="budget-park", was="queued", state="parked"), "park"),
                (dict(move="word", op="set", was="relayed", state="parked"), "park"),
                (dict(move="set", op="prove", word="prove", state="queued"), "prove"),
                (dict(move="word", op="set", was="transferring", state="queued"), None),
                (dict(move="word", op="settle", word="settle", code="died", was="running", state="queued"), "requeue"),
                (dict(move="word", op="settle", word="settle", code="died", was="running", state="parked"), "park"),
                (dict(move="word", op="settle", word="settle", code="died", was="running", state="ended"), None),
                (dict(move="word", op="settle", word="settle", code="yard-died", was="claimed", state="queued"),
                 "requeue"),
                (dict(move="word", op="settle", word="settle", code="start-held", was="claimed", state="queued"),
                 "requeue"),
                (dict(move="word", op="settle", word="settle", code="ended-unstarted", was="waiting", state="queued"),
                 "requeue"),
                (dict(move="word", op="settle", word="settle", code="end-unproved", was="running", state="queued"),
                 "requeue"),
                (dict(move="word", op="expire-reservation", was="claimed", state="parked"), "park"),
                (dict(move="word", op="finish-result", was="ended", state="parked"), None),
                (dict(move="held", op="put", state="running"), None),
                (dict(move="set", op="set", state="queued"), None)):
            self.assertEqual(tug.action(kw), want, kw)

    def test_a_put_over_another_job_is_that_jobs_next_action(self):
        moves = [line("a", T0 + H + 9, "depart", op="put", action="replaced", state="parked", op_id="x"),
                 dict(line("b", T0 + H + 9, "put", kind="build", state="queued", op_id="x"), key="fleet:shop--a")]
        got = score([said("a", T0 + H, move="build")], moves)
        self.assertEqual(got["matched"], 1)

    def put_again(self, kind, state, at=T0 + H + 9):
        """A put of job a over its own entry, which stood in STATE."""
        return [line("a", at, "depart", op="put", action="replaced", kind=kind, state=state, op_id="x"),
                dict(line("a", at, "put", kind=kind, state="queued", op_id="x"), id="e2")]

    def test_a_put_over_the_jobs_own_park_is_a_wake_or_a_round(self):
        for state in ("parked", "relayed"):
            for move, want in (("resume", 1), ("build", 1), ("cancel", 0)):
                got = score([said("a", T0 + H, move=move)], self.put_again("build", state))
                self.assertEqual(got["matched"], want, (state, move))
        self.assertEqual(score([said("a", T0 + H, move="resume")], self.put_again("finish", "parked"))["matched"], 0)

    def test_a_put_over_its_own_queued_entry_moves_nothing(self):
        for kind in ("build", "finish"):
            rows = [said("a", T0 + H), said("a", T0 + H + 1200)]
            got = score(rows, self.put_again(kind, "queued") + [claim("a", T0 + H + 1300)])
            self.assertEqual((got["scored"], got["matched"], got["repeated"]), (1, 1, 1), kind)

    def test_a_line_with_no_job_joins_by_its_entry(self):
        lost = line("a", T0 + H + 9, "word", op="requeue", was="running", state="queued", lease=1)
        del lost["job_id"]
        self.assertEqual(score([said("a", T0 + H, move="requeue")], [lost])["matched"], 1)   # the prediction's own id
        put = dict(line("a", T0 + H + 5, "put", kind="build", state="queued"), id="e2")
        rows = [said("a", T0 + H, move="build"), said("a", T0 + H + 6, move="requeue")]
        self.assertEqual(score(rows, [put, dict(lost, id="e2")])["matched"], 2)   # the id a later line gave its entry

    def test_a_key_handed_to_a_waiting_replacement_moves_the_job_that_left(self):
        for op, kw in (("cancel", dict(job_id="b", ended_job="a")), ("requeue", {})):
            rows = [line("a", T0 + H + 9, "depart", op=op, action="replaced", state="running", op_id="x"),
                    dict({"key": "fleet:shop--a", "id": "e-b", "at": T0 + H + 9, "move": "word", "op": op,
                          "was": "running", "state": "queued", "actor": "sweep", "op_id": "x", "lease": 1}, **kw)]
            self.assertEqual(score([said("a", T0 + H, move=op)], rows)["matched"], 1, op)

    def test_a_line_another_hand_wrote_stops_nothing(self):
        for f in ("id", "job_id", "op_id", "ended_job"):
            odd = dict(claim("a", T0 + H + 5), **{f: ["x"]})
            self.assertEqual(score([said("a", T0 + H)], [odd, claim("a", T0 + H + 9)])["matched"], 1, f)

    def test_a_cancels_lease_is_not_read(self):
        # the line says the last settled attempt's, which a refused claim since then left behind
        row = line("a", T0 + H + 9, "word", op="cancel", was="queued", state="done", lease=3)
        self.assertEqual(score([said("a", T0 + H, move="cancel", lease=4)], [row])["matched"], 1)

    def test_a_poison_park_ends_the_parked_jobs_decision(self):
        park = line("a", T0 + 2 * H, "word", op="settle", word="poison-park", was="queued", state="parked")
        wake = line("a", T0 + 4 * H, "word", op="settle", word="evidence-unpark", was="parked", state="queued")
        got = score([said("a", T0 + H), said("a", T0 + 3 * H, move="resume")], [park, wake])
        self.assertEqual([d["result"] for d in got["decisions"]], ["other", "matched"])

    def test_a_peer_landing_transfer_matches_land_prediction(self):
        xfer = line("a", T0 + H + 9, "word", op="redrive", word="redrive", act="land", was="parked", state="queued")
        got = score([said("a", T0 + H, move="land")], [xfer])
        self.assertEqual((got["verdict"], got["matched"], [d["result"] for d in got["decisions"]]),
                         ("pass", 1, ["matched"]))



if __name__ == "__main__":
    unittest.main(verbosity=0)

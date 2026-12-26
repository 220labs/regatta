"""The idea rows' transitions (idea-start S1), registered by test_backlog_course's runner. Synthetic rows alone: no
note, queue or clock."""
import copy
import unittest

import backlog_rows as rows

DAY = rows.DAY
A, B = "a" * 64, "b" * 64
OPTIONS = ["go", "way:design", "hold", "kill"]


def rev(n=1, binding="1" * 64, **kw):
    return dict(key="note-%012x" % n, binding=binding, options=OPTIONS, start=None, **kw)


def state():
    return {"version": 2, "numbers": {}, "next_id": 7, "words": {}, "asked": {}, "cards": [], "ideas": {}}


class Rows(unittest.TestCase):
    def setUp(self):
        self.s, self.ids = state(), 0
        self.on("propose", 1000, revision=rev())

    def on(self, event, at, identity=A, **kw):
        if event in ("choose", "word", "stop", "again", "release"):
            self.ids += 1
            kw.setdefault("id", "e%d" % self.ids)
        changed = rows.transition(self.s, identity, dict(kw, event=event, at=at))
        rows.check(self.s)
        return changed

    def no(self, event, at, says="", **kw):
        before = copy.deepcopy(self.s)
        with self.assertRaisesRegex(rows.Refused, says):
            self.on(event, at, **kw)
        self.assertEqual(self.s, before, "a refused event changes nothing")

    @property
    def r(self):
        return self.s["ideas"][A]

    def go(self, at=1001, choice="go", by="course", **kw):
        return self.on("choose", at, offer=self.r["offer"], choice=choice, by=by, **kw)

    def run_(self, attempt="t1", at=1002, usd=20.0):
        self.on("start", at, attempt=attempt, usd=usd)

    def test_a_go_starts_one_attempt_and_ends_with_its_charge(self):
        self.assertEqual((self.r["state"], self.r["offer"], self.s["next_id"]), ("waiting", "D7", 8))
        self.go(choice="way:design")
        self.run_()
        self.assertEqual((self.r["state"], self.r["attempts"][0]["grant"]["choice"]), ("starting", "way:design"))
        self.no("start", 1003, attempt="t2", usd=20.0)
        self.assertTrue(self.on("admitted", 1004, attempt="t1", job="j1"))
        self.assertFalse(self.on("admitted", 1005, attempt="t1", job="j1"), "one admission, however often it is read")
        self.assertEqual((self.r["state"], self.r["offer"], self.r["spent"]), ("started", None, ["D7"]))
        self.no("sealed", 1006, "admitted", attempt="t1", why="no admission")
        self.on("ended", 1007, attempt="t1", outcome="landed")
        self.assertFalse(self.on("admitted", 1008, attempt="t1", job="j1"), "an old read never reopens a run")
        self.assertEqual((self.r["state"], len(self.r["attempts"]), self.r["attempts"][0]["usd"]), ("ended", 1, 20.0))
        self.no("reoffer", 1009, clean=True)

    def test_a_stale_offer_a_forged_choice_or_a_replay_grants_nothing(self):
        self.no("choose", 1001, "current offer", offer="D6", choice="go", by="course")
        for bad in (dict(choice="way:forged", by="course"), dict(choice="kill", by="course"), dict(choice="go", by="room")):
            self.no("choose", 1001, "nothing the offer holds", offer="D7", **bad)
        self.go(id="save-1")
        self.go(1002)   # the full page sent again
        self.no("choose", 1002, "already stands", offer="D7", choice="way:design", by="course")
        self.on("stop", 1003, kind="hold")
        self.assertFalse(self.on("choose", 1004, id="save-1", offer="D7", choice="go", by="course"))
        self.no("choose", 1004, offer="D7", choice="go", by="course")
        self.on("release", 1005, by="course")
        self.assertEqual((self.r["state"], self.r["offer"], self.r["spent"]), ("waiting", "D8", ["D7"]))
        self.assertNotIn("grant", self.r)
        self.no("choose", 1006, "current offer", offer="D7", choice="go", by="course")

    def test_an_edit_drops_permission_keeps_stops_and_mints_no_second_word(self):
        self.on("word", 1001, usd=9, due=None)
        self.assertEqual((self.r["state"], self.r["reserve"]["usd"]), ("waiting", 9))
        self.on("propose", 1002, revision=rev(2))
        self.assertEqual((self.r["offer"], "reserve" in self.r, "grant" in self.r), ("D8", False, False))
        self.on("word", 1003, usd=9, due=1003)
        self.assertEqual(self.r["state"], "waiting", "the edited note's word was spent with the first")
        self.go(1004)
        self.on("propose", 1005, revision=rev(2, binding="2" * 64))
        self.assertEqual((self.r["state"], self.r["offer"]), ("waiting", "D9"))
        self.assertFalse(self.on("propose", 1006, revision=rev(2, binding="2" * 64)))
        self.on("stop", 1007, kind="kill")
        self.on("propose", 1008, revision=rev(3))
        self.assertEqual((self.r["state"], self.r["revision"]["key"]), ("held", rev(3)["key"]))

    def test_a_kill_lasts_its_cooldown_and_a_hold_its_release(self):
        self.on("stop", 1001, kind="kill")
        self.no("release", 1003, "cooldown", by="course")
        self.on("release", 1001 + rows.KILL)
        self.on("stop", 2000 + rows.KILL, kind="ambiguous")
        self.no("release", 2001 + rows.KILL, "owner's release")
        self.on("stop", 2002 + rows.KILL, kind="kill")
        self.no("release", 2003 + rows.KILL, by="board")

    def test_stops_read_in_any_order_keep_the_newest_and_the_longest_cooldown(self):
        self.on("stop", 5000, kind="kill")
        self.on("stop", 10, kind="kill")
        self.assertEqual((self.r["stop"]["at"], self.r["stop"]["killed"]), (5000, 5000))
        self.on("stop", 5001, kind="hold")
        self.no("release", 5002, "cooldown", by="course")
        self.no("release", 5000 + rows.KILL, "owner's release")   # the hold outlives the kill it was laid on
        self.on("release", 5000 + rows.KILL, by="course")
        self.on("stop", 6000 + rows.KILL, kind="hold")
        self.on("stop", 6020 + rows.KILL, kind="hold")
        for at in (6010, 6020):   # written before the newer hold, or in its second
            self.no("release", at + rows.KILL, "no older", by="course")
        self.on("release", 6021 + rows.KILL, by="course")

    def test_only_a_published_unanswered_offer_times_out(self):
        self.no("stop", 1000 + 30 * DAY, "seven days", kind="unanswered")
        self.on("published", 2000, offer="D7")
        self.assertFalse(self.on("published", 3000, offer="D7"))
        self.no("stop", 1999 + 7 * DAY, "seven days", kind="unanswered")
        self.go(2001)
        self.no("stop", 2000 + 7 * DAY, "seven days", kind="unanswered")
        self.on("fail", 2002, why="no room", keep=True)
        self.no("stop", 2000 + 7 * DAY, "seven days", kind="unanswered")
        self.on("retry", 2003)
        self.on("fail", 2004, why="its checkout is gone")   # not kept: the answer was used, so it is asked afresh
        self.on("published", 2005, offer="D8")
        self.on("stop", 2005 + 7 * DAY, kind="unanswered")
        self.assertEqual(self.r["state"], "held")

    def test_a_fixed_instant_survives_refusals_and_a_later_go_and_never_fires_early(self):
        self.on("word", 1001, usd=9, due=5000, fixed=True)
        self.no("due", 4999, "not due")
        self.go(1002)
        self.assertEqual((self.r["state"], self.r["due"], "reserve" in self.r), ("waiting", 5000, False))
        self.on("fail", 1003, why="no room", keep=True)
        self.on("retry", 1004)
        self.assertEqual(self.r["state"], "waiting")
        self.on("due", 5000)
        self.no("defer", 5001, "timed once", due=9000)
        self.on("fail", 5002, why="no room", keep=True)
        self.on("retry", 6000)
        self.assertEqual((self.r["state"], self.r["due"]), ("go", 5000), "a passed instant stays passed")

    def test_go_on_a_spoken_wait_is_start_now_and_a_failed_word_asks(self):
        self.on("word", 1001, usd=9, due=1601)
        self.go(1002)
        self.assertEqual((self.r["state"], self.r["due"], "reserve" in self.r), ("go", None, False))
        self.on("propose", 1000, identity=B, revision=rev(9))
        self.on("word", 1001, identity=B, usd=9, due=1001)
        self.assertEqual(self.s["ideas"][B]["state"], "go")
        self.on("fail", 1002, identity=B, why="over the cap", keep=True)
        failed = self.s["ideas"][B]
        self.assertEqual((failed["state"], "grant" in failed, failed["offer"]), ("refused", False, "D9"))
        with self.assertRaises(rows.Refused):
            self.on("retry", 1003, identity=B)

    def test_a_timed_words_wait_is_no_unanswered_offer(self):
        self.on("published", 1000, offer="D7")
        self.on("word", 1001, usd=9, due=9 * DAY, fixed=True)
        self.on("due", 9 * DAY)
        self.on("fail", 9 * DAY, why="no room")
        self.no("stop", 9 * DAY + 1, "seven days", kind="unanswered")
        self.on("published", 9 * DAY + 2, offer="D8")
        self.no("stop", 16 * DAY, "seven days", kind="unanswered")
        self.go(10 * DAY)
        self.assertEqual((self.r["state"], self.r["due"]), ("go", 9 * DAY))

    def test_an_edit_during_a_words_start_retires_the_old_offer(self):
        self.on("published", 1000, offer="D7")
        self.on("word", 1001, usd=9, due=1001)
        self.run_()
        self.on("propose", 1003, revision=rev(2, binding="2" * 64))
        self.on("sealed", 1004, attempt="t1", why="closed")
        self.assertEqual((self.r["offer"], self.r["published"], self.r["spent"]), ("D8", None, ["D7"]))
        self.no("choose", 1005, "current offer", offer="D7", choice="go", by="course")

    def test_a_sealed_attempt_keeps_a_tapped_choice_twice(self):
        self.go()
        for n in (1, 2, 3):
            self.run_("t%d" % n)
            self.on("sealed", 1003, attempt="t%d" % n, why="the seed was never dispatched")
            self.assertEqual("grant" in self.r, n < 3)
            if n < 3:
                self.on("retry", 1004)
        self.assertEqual((self.r["state"], self.r["offer"], self.r["spent"]), ("refused", "D8", ["D7"]))

    def test_an_edit_or_a_stop_during_a_start_drops_the_choice(self):
        self.go()
        self.run_()
        self.on("propose", 1003, revision=rev(2))
        self.assertEqual(self.r["state"], "starting")
        self.on("sealed", 1004, attempt="t1", why="closed")
        self.assertEqual((self.r["state"], "grant" in self.r, self.r["offer"]), ("refused", False, "D8"))
        self.go(1005)
        self.run_("t2")
        self.on("stop", 1006, kind="hold")
        self.assertEqual(self.r["state"], "starting", "the queue decides which won")
        self.on("sealed", 1007, attempt="t2", why="closed")
        self.assertEqual((self.r["state"], self.r["stop"]["kind"]), ("held", "hold"))
        self.on("admitted", 1008, attempt="t2", job="j2")   # taken up by hand all the same
        self.assertEqual((self.r["state"], self.r["stop"]["kind"]), ("started", "hold"))

    def test_a_dead_run_is_offered_again_once_and_an_old_proof_ends_nothing(self):
        self.go()
        self.run_()
        self.on("ended", 1003, attempt="t1", outcome="died")   # admitted and over between two polls
        self.no("reoffer", 1004, "not known to be over")
        self.on("reoffer", 1005, clean=True)
        self.assertEqual((self.r["state"], self.r["generation"]), ("waiting", 2))
        self.assertFalse(self.on("ended", 1006, attempt="t1", outcome="died"))
        self.go(1007)
        self.run_("t2")
        self.on("ended", 1008, attempt="t2", outcome="died")
        self.no("reoffer", 1009, "once", clean=True)
        self.no("again", 1010, "attended", clean=True, choice="go", by="course")
        self.on("again", 1011, clean=True, choice="go", by="session")
        self.assertEqual((self.r["state"], self.r["generation"], len(self.r["attempts"])), ("go", 3, 2))

    def test_a_run_that_landed_or_was_cancelled_beside_a_dead_one_is_not_offered_again(self):
        self.go()
        self.run_()
        self.on("sealed", 1003, attempt="t1", why="closed")
        self.on("retry", 1004)
        self.run_("t2")
        self.on("admitted", 1005, attempt="t1", job="j1")   # the sealed seed, taken up by hand
        self.on("admitted", 1006, attempt="t2", job="j2")
        two = copy.deepcopy(self.s)
        for first, second in (("t1", "t2"), ("t2", "t1")):
            for outcome in ("landed", "cancelled"):
                with self.subTest(died=first, other=outcome):
                    self.s = copy.deepcopy(two)
                    self.on("ended", 1007, attempt=first, outcome="died")
                    self.on("ended", 1008, attempt=second, outcome=outcome)
                    self.no("reoffer", 1009, "once", clean=True)
                    self.on("again", 1010, clean=True, choice="go", by="session")
                    self.assertEqual((self.r["state"], self.r["generation"]), ("go", 2))
        self.s = two
        self.on("ended", 1007, attempt="t1", outcome="died")
        self.on("ended", 1008, attempt="t2", outcome="died")
        self.on("reoffer", 1009, clean=True)
        self.assertEqual(self.r["generation"], 2)

    def test_a_stop_during_a_run_forbids_a_new_offer(self):
        self.go()
        self.run_()
        self.on("admitted", 1003, attempt="t1", job="j1")
        self.on("stop", 1004, kind="kill")
        self.on("ended", 1005, attempt="t1", outcome="died")
        self.no("reoffer", 1006, clean=True)
        self.no("again", 1007, "cooldown", clean=True, choice="go", by="session")

    def test_a_malformed_event_or_an_unknown_idea_changes_nothing(self):
        self.no("due", 1001, "no row", identity=B)
        self.no("nonsense", 1001)
        for at in (float("nan"), float("inf"), 10 ** 400, -1, None):
            self.no("stop", at, kind="hold")
        self.no("stop", 1001, "lacks a field")
        self.no("choose", 1001, "lacks a field")
        self.no("choose", 1001, id=None, offer="D7", choice="go", by="course")
        self.go()
        for usd in (0, -1, float("inf"), True, "20"):
            self.no("start", 1002, "unreadable", attempt="t1", usd=usd)
        self.no("propose", 1002, "unreadable", identity=B, revision=rev())   # one key, two notes

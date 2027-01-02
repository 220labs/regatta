#!/usr/bin/env python3
"""lighthouse's lib/burst_bill.py, billed and folded over ticks as the guarded tick will: whose money a rename, a swap, a
replacement or a removal leaves, and what a lost append, a re-arm or a short ledger does. Made-up accounts and VMs.
    python3 modules/lighthouse/tests/burst_bill_test.py"""
import copy
import datetime as dt
import json
import os
import sys
import unittest

LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib")
sys.path.insert(0, LIB)
import burst as rule  # noqa: E402
import burst_bill as billing  # noqa: E402
import burst_guard as guard  # noqa: E402
import burst_live as live  # noqa: E402
import burst_window as window  # noqa: E402

H = 3600
MONTH = dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc).timestamp()
A1, A2, B1 = "example-pa/us-east5-a/fast-1", "example-pa/us-east5-a/fast-2", "example-pb/us-east5-b/fast-1"
PROJECTS = {"example-pa": "A", "example-pb": "B"}


def st(status, start=None, stop=None):
    return {"status": status, "last_start": start, "last_stop": stop}


def json_copy(x):
    return json.loads(json.dumps(x))


class Bill(unittest.TestCase):
    """Each VM costs 1 USD an hour, and unproved time 2, so an amount says which of the two it is."""
    def setUp(self):
        self.now = self.since = MONTH + 240 * H
        self.down = st("TERMINATED", self.since - 9 * H, self.since - 8 * H)
        self.state, self.track, self.rows, self.last, self.price, self.rate = {}, None, [], None, 1.0, 2.0
        self.tick(0, {"a": A1, "b": A2}, {A1: self.down, A2: self.down})
        self.rows, self.since = [], self.now   # the runs before the credit reading are of no case here
        self.track["ledger"] = window._extent([])

    def cfg(self, places):
        return {"vms": [dict(zip(("project", "zone", "instance"), w.split("/")), name=n, usd_per_hour=self.price)
                        for n, w in places.items()], "bars": {"ip_usd_per_hour": 0}}

    def tick(self, hours, places, statuses, land=None, listed=True, ledger=True, asked=0, pending=None):
        """One tick HOURS on, saved through JSON, that appends the first LAND rows (None: all). Returns its new journal."""
        self.now += hours * H
        cfg = self.last if not listed else self.cfg(places)
        self.away = billing.detached(self.state.get("bill"), self.track, cfg, self.last, pending)
        before = copy.deepcopy((self.state, self.track, self.rows))
        got = billing.charge(self.state, self.track, cfg, self.away, statuses, self.rows if ledger else None, self.now - asked,
                             self.now, None, {w: self.rate for w in places.values()}, listed, pending)
        self.assertEqual((self.state, self.track, self.rows), before)   # nothing given is changed
        billing.check(got["bill"])
        got = json_copy(got)
        self.track, self.last = got.pop("track"), cfg
        journal = got["uncommitted"]
        self.state = dict(got, uncommitted=[] if land is None else journal)
        self.rows = self.rows + journal[:land]
        return journal

    def spent(self, since=None):
        """{account: (usd, unproved usd)} since the credit reading, or why it has no amount."""
        got = window.window(self.track, self.rows, self.state["uncommitted"], PROJECTS,
                            dict.fromkeys("AB", (self.since if since is None else since, None)), self.now)
        why = {c for c, _ in got["why"]}.union(*({c for c, _ in a["why"]} for a in got["accounts"].values()))
        return why or {x: (round(a["usd"], 3), round(a["uncovered_usd"], 3)) for x, a in got["accounts"].items()}

    def billed(self, journal):
        return [(r["vm"], r["where"], round((r["from"] - self.since) / H, 3), round(r["seconds"] / H, 3)) for r in journal]

    def test_a_rename_and_a_swap_bill_each_machine_once_under_its_name_of_now(self):
        run = st("RUNNING", self.now)
        self.tick(1, {"a": A1, "b": A2}, {A1: run, A2: self.down})
        got = self.tick(1, {"b": A1, "a": A2}, {A1: run, A2: self.down})
        self.assertEqual(self.billed(got), [("b", A1, 1, 1)])
        self.assertEqual(self.billed(self.tick(1, {"z": A1, "a": A2}, {A1: run, A2: self.down})), [("z", A1, 2, 1)])
        self.assertEqual([r["vm"] for r in self.rows], ["a", "b", "z"])   # a row once written keeps its name
        self.assertEqual((self.spent(), self.away), ({"A": (3, 0), "B": (0, 0)}, {}))

    def test_a_replacement_in_another_account_pays_for_itself_alone(self):
        places, new = {"a": B1, "b": A2}, {B1: st("RUNNING", self.now + H / 2), A2: self.down}
        self.assertEqual(self.billed(self.tick(1, places, new)), [("a", B1, 0.5, 0.5)])   # the old one was down
        self.assertEqual((self.spent(), list(self.away)), ({"A": (0, 2), "B": (0.5, 1)}, [A1]))   # an hour unread as it left
        self.tick(1, places, dict(new, **{A1: self.down}))
        self.assertEqual((self.spent()["A"], self.state["bill"]["away"]), ((0, 0), {}))   # and proved down after all
        self.setUp()
        self.tick(1 / 60, {"a": A1, "b": A2}, {A1: st("RUNNING", self.now), A2: self.down})
        got = self.tick(1, places, new)
        self.assertEqual(sorted(self.billed(got)), [("a", A1, 0.017, 1), ("a", B1, 0.5, 0.517)])
        self.assertEqual(self.away[A1]["name"], "a")   # described by its old entry, not by the name's new machine
        got = self.tick(1, places, dict(new, **{A1: st("TERMINATED", self.since, self.now + H / 2)}))
        self.assertEqual(sorted(self.billed(got)), [("a", A1, 1.017, 0.5), ("a", B1, 1.017, 1)])
        self.assertEqual(self.state["bill"]["away"], {})
        self.tick(1 / 60, places, new)
        self.assertEqual((self.away, self.spent()["A"]), ({}, (1.517, 0)))
        self.assertEqual(self.spent()["B"], (1.533, 1))   # its half hour before the run, never proved

    def test_a_machine_let_go_while_stopping_is_billed_with_and_without_a_reply(self):
        """The held build's figures: 210 s where its describe answers, 180 s where none does."""
        def go(reply):
            self.setUp()
            t = self.now
            self.tick(0, {"a": A1}, {A1: st("TERMINATED")})
            self.state["bill"].update(running=[], off={A1: t - 200}, unbilled={A1: t - 120})
            self.last = self.cfg({"a": A1})
            return t, self.tick(60 / H, {"a": B1}, {B1: st("ABSENT"), **reply})

        t, got = go({A1: st("TERMINATED", self.since - 120, self.since + 10)})
        self.assertEqual([(r["where"], r["from"] - t, r["seconds"]) for r in got], [(A1, -200, 210)])
        self.assertEqual(self.state["bill"]["away"], {})
        t, got = go({})
        self.assertEqual([(r["where"], r["from"] - t, r["seconds"], r["unread"]) for r in got], [(A1, -120, 180, True)])
        got = self.tick(60 / H, {"a": B1}, {B1: st("ABSENT")})
        self.assertEqual([(r["where"], r["from"] - t, r["seconds"]) for r in got], [(A1, 60, 60)])   # and on, until one answers
        self.tick(60 / H, {"a": B1}, {B1: st("ABSENT"), A1: st("ABSENT")})
        self.tick(60 / H, {"a": B1}, {B1: st("ABSENT")})
        self.assertEqual((self.away, self.state["bill"]["away"]), ({}, {}))

    def test_a_machine_that_is_not_down_is_followed_whatever_the_bill_says(self):
        run = st("STOPPING", self.now)
        self.tick(1 / 60, {"a": A1, "b": A2}, {A1: run, A2: self.down})
        for status in ("STOPPING", "SUSPENDED", None):
            self.tick(1 / 60, {"b": A2}, {A1: status and st(status, self.since), A2: self.down})
            self.assertEqual(list(self.state["bill"]["away"]), [A1], status)
        stop = self.now
        self.tick(1 / 60, {"b": A2}, {A1: st("TERMINATED", self.since, stop), A2: self.down})
        self.tick(1 / 60, {"b": A2}, {A2: self.down})
        self.assertEqual((self.away, self.spent()["A"][1]), ({}, 0))
        self.tick(1 / 60, {"b": A2}, {A2: self.down}, pending={B1: self.cfg({"c": B1})["vms"][0]})   # a start on its way
        self.assertEqual((self.away[B1]["name"], self.state["bill"]["away"][B1]["name"]), ("c", "c"))

    def test_unpriced_time_stays_owed_past_a_rename_and_a_removal(self):
        self.price = None
        run = st("RUNNING", self.now)
        self.assertEqual(self.tick(1, {"a": A1, "b": A2}, {A1: run, A2: self.down}), [])
        self.tick(1, {"z": A1, "b": A2}, {A1: run, A2: self.down})
        off = st("TERMINATED", self.since, self.now + 30)
        for _ in range(2):   # down, and still owing
            self.tick(1 / 60, {"b": A2}, {A1: off, A2: self.down})
            self.assertEqual(self.state["bill"]["owed"][A1][0], self.since)
        self.assertEqual((self.away[A1]["name"], self.spent()["A"]), ("z", (0, 4.017)))
        self.price = 1.0
        self.state["bill"]["away"][A1]["usd_per_hour"] = 1.0
        got = self.tick(1 / 60, {"b": A2}, {A1: off, A2: self.down})
        self.assertEqual((self.billed(got)[0][:3], self.spent()["A"][1]), (("z", A1, 0), 0))
        self.assertNotIn(A1, self.state["bill"]["away"])
        del self.state["bill"]["at"]   # nothing knows its config entry: its size and its debt still do
        lost = {"owed": {B1: [1, 2]}, "sizes": {B1: [8, "c4a"]}}
        self.assertEqual(billing.detached(lost, None, self.cfg({"a": A1})),
                         {B1: {"name": "fast-1", "project": "example-pb", "zone": "us-east5-b", "instance": "fast-1"}})

    def test_a_lost_or_partial_append_across_the_month_lands_once(self):
        self.now = self.since = dt.datetime(2027, 2, 1, tzinfo=dt.timezone.utc).timestamp() - 2 * H
        self.state, self.track = {}, None
        self.tick(0, {"a": A1, "b": A2}, {A1: self.down, A2: self.down})
        self.rows, self.state["uncommitted"], self.track["ledger"] = [], [], window._extent([])
        run, places = {A1: st("RUNNING", self.now), A2: st("RUNNING", self.now)}, {"a": A1, "b": A2}
        self.assertEqual(len(self.tick(1, places, run, land=1)), 2)                      # lost in part
        self.assertEqual(len(self.tick(2, places, run, land=0, ledger=False)), 4)   # the ledger unread
        self.assertEqual(self.spent()["A"], (6, 0))
        self.assertEqual(len(self.tick(1, {"b": A1, "a": A2}, run)), 5)      # the four, less the one that landed, and two
        self.assertEqual((len(self.rows), self.spent()["A"]), (6, (8, 0)))
        self.assertAlmostEqual(rule.month_spend(self.rows, self.now), 4)     # this month's part alone
        self.assertEqual([r["vm"] for r in self.rows], ["a", "b", "a", "b", "b", "a"])

    def test_old_rows_cover_the_machine_their_name_was_and_no_other(self):
        row = {"at": self.now, "vm": "a", "from": self.now, "seconds": H, "usd": 1.0, "unread": False}
        bound = {"a": A1, "b": A2}

        def left(rows, ledger):
            return [(r["vm"], r.get("where"), r["seconds"] / H) for r in billing.uncommitted(rows, ledger, bound)]

        half = dict(row, seconds=H / 2)
        self.assertEqual(left([dict(row, vm="z", where=A1)], [half]), [("z", A1, 0.5)])        # renamed since
        self.assertEqual(left([dict(row, where=B1)], [half, row]), [("a", B1, 1)])             # took the name over
        self.assertEqual(left([dict(row, vm="z", where=A1)], [dict(half, where=A1)]), [("z", A1, 0.5)])
        self.assertEqual(left([dict(row, where=A2)], [dict(row, where=A1)]), [("a", A2, 1)])
        self.assertEqual(left([row], [half]), [("a", None, 0.5)])                              # journaled before the guard
        self.assertEqual(left([row], [dict(row, where=B1)]), [("a", None, 1)])
        self.assertEqual(left([half, dict(row, vm="z", where=A1)], None), [("a", None, 0.5), ("z", A1, 0.5)])
        self.assertEqual(left([dict(row, vm="old")], [dict(half, vm="old")]), [("old", None, 0.5)])
        self.assertEqual(billing.uncommitted([row], [{"at": 1, "usd": 1}], bound), [row])

    def test_an_adopted_bill_goes_on_and_comes_back_by_name(self):
        cfg = self.cfg({"a": A1, "b": A2})
        run = {"a": st("RUNNING", self.now), "b": self.down}
        _, legacy = rule.bill(rule.first_bill(cfg, self.now), run, cfg, self.now)
        rows, legacy = rule.bill(legacy, run, cfg, self.now + H)             # as main bills it, by name
        saved = guard.adopt({"bill": legacy, "uncommitted": rows}, {"a": A1, "b": A2})
        self.assertEqual((saved["bill"]["running"], sorted(saved["bill"]["off"])), ([A1], [A2]))
        view, _ = guard.load(saved, self.cfg({"z": A1, "b": A2})["vms"])
        self.state, self.now, self.last = view, self.now + H, cfg
        got = self.tick(1, {"z": A1, "a": B1}, {A1: st("RUNNING", self.since), A2: self.down, B1: st("ABSENT")}, land=0)
        self.assertEqual([(r["vm"], r.get("where")) for r in got], [("a", None), ("z", A1)])   # the old row as it was
        self.assertEqual(self.state["bill"]["where"], {"a": A1, "b": A2})
        with self.assertRaisesRegex(ValueError, "running holds %s" % A1):
            billing.by_name(self.state["bill"], {"b": A2}, [])
        with self.assertRaisesRegex(ValueError, "2 rows are not in the ledger yet"):   # by name B1's would cancel A1's
            billing.by_name(self.state["bill"], {"z": A1, "a": B1}, self.state["uncommitted"])
        with self.assertRaisesRegex(ValueError, "%s: time with no price yet" % B1):   # nor what is still to be a row
            billing.by_name(dict(self.state["bill"], owed={B1: [1, 2]}), {"z": A1, "a": B1}, [])
        back = billing.by_name(self.state["bill"], {"z": A1, "a": B1}, [])
        self.assertEqual((back["running"], sorted(back["off"]), back["where"]), (["z"], ["a"], {"z": A1, "a": B1}))
        with self.assertRaisesRegex(ValueError, "first holds a, b, which no tick has billed"):
            guard.adopt({"bill": rule.first_bill(cfg, self.now)}, {"a": A1, "b": A2})
        self.assertEqual((billing.by_where({}, {}), billing.by_name(None, {}, [])), ({}, None))

    def test_a_machine_gone_before_adoption_and_listed_again_is_billed_once(self):
        """Its old rows go by a name the last tick no longer knew: the adoption is told whose it was."""
        old = {"at": self.now, "vm": "c", "from": self.now - 50 * H, "seconds": 5 * H, "usd": 5.0}
        _, legacy = rule.bill(rule.first_bill(self.cfg({"a": A1}), self.now), {"a": self.down}, self.cfg({"a": A1}), self.now)
        for bad in ({"a": B1}, {"c": "fast-1"}):
            with self.assertRaisesRegex(ValueError, "the earlier .: a name billed at the last tick, or no project"):
                guard.adopt({"bill": legacy}, {"a": A1}, bad)
        for lost in ({}, {"bill": {}}):
            with self.assertRaisesRegex(ValueError, "no bill to keep the earlier names in"):
                guard.adopt(lost, {"a": A1}, {"c": B1})
        for earlier, rows in (({"c": B1}, 0), (None, 1)):   # untold it errs to the over-count, never to another machine's credit
            self.state, self.track, self.rows = guard.adopt({"bill": legacy}, {"a": A1}, earlier), None, [old]
            got = self.tick(1 / 60, {"a": A1, "c": B1}, {A1: self.down, B1: st("TERMINATED", self.since - 50 * H, self.since - 45 * H)})
            self.assertEqual(len([r for r in got if r["where"] == B1]), rows)
            self.now = self.since

    def test_a_bill_that_would_lose_money_in_silence_is_refused(self):
        good = self.state["bill"]
        vm = self.cfg({"a": A1})["vms"][0]
        for bad, words in (([], "no object"), ({k: v for k, v in good.items() if k != "at"}, "no time of its last tick"),
                           ({k: v for k, v in good.items() if k != "where"}, "where does not read"),
                           (dict(good, where={"a": "fast-1"}), "where does not read"), (dict(good, running=["a"]), "running is not kept by where"),
                           (dict(good, off={"a": 1}), "off is not kept"), (dict(good, unbilled=[A1]), "unbilled does not read"),
                           (dict(good, owed={A1: [2, 1]}), "owed does not read"), (dict(good, owed={A1: 5}), "owed does not"),
                           (dict(good, away={A2: vm}), "away does not read"), (dict(good, away=[A1]), "away does not read")):
            with self.assertRaisesRegex(ValueError, words):
                billing.check(bad)
        with self.assertRaisesRegex(ValueError, "running is not kept by where"):
            guard.load({"where": {"a": A1}, "bill": {"at": 1, "where": {}, "running": ["a"]}}, [vm])
        with self.assertRaisesRegex(ValueError, "a track is kept and no bill"):
            billing.charge({}, self.track, self.cfg({"a": A1}), {}, {}, [], self.now, self.now, None, {})
        with self.assertRaisesRegex(ValueError, "running is not kept by where"):   # one kept by name
            billing.charge({"bill": {"at": 1, "where": {}, "running": ["a"]}}, None, self.cfg({"a": A1}), {}, {}, [], 2, 2, None, {})

    def test_a_re_arm_bills_a_run_whole_and_a_down_machine_for_what_is_proved(self):
        run, places = {A1: st("RUNNING", self.now), A2: self.down}, {"a": A1, "b": A2}
        self.tick(1, places, run)
        self.state["bill"], t = billing.rearm(self.state["bill"], self.now), self.now
        self.assertEqual(self.state["bill"]["where"], {})
        hand = {A1: st("TERMINATED", t + 3 * H, t + 4 * H), A2: st("TERMINATED", t + 5 * H, t + 6 * H)}
        got = self.tick(9, {"z": A1, "b": A2}, hand)                          # off for nine hours, and renamed
        self.assertEqual(self.billed(got), [("z", A1, 1, 4), ("b", A2, 6, 1)])
        self.assertEqual(self.spent()["A"], (6, 10))                         # its hours before that run: no ledger row
        self.assertEqual(billing.rearm({}, 1), {})
        self.state, self.track, self.rows = {}, None, []                     # cold: the latest run, the rest reserved
        got = self.tick(0, places, {A1: hand[A1], A2: None})
        self.assertEqual([(r["where"], r["seconds"] / H) for r in got], [(A1, 1)])
        self.assertEqual(self.spent()["A"], (1, 2 * (4 + 10)))

    def test_a_re_arm_while_stopping_keeps_the_run_of_a_machine_let_go(self):
        self.tick(1 / 60, {"a": A1, "b": A2}, {A1: st("STOPPING", self.now), A2: self.down})
        self.tick(1 / 60, {"b": A2}, {A2: self.down})
        self.state["bill"] = billing.rearm(self.state["bill"], self.now)
        self.tick(5, {"b": A2}, {A1: st("TERMINATED", self.since, self.since + H), A2: self.down})
        self.assertEqual((self.away[A1]["name"], self.state["bill"]["away"]), ("a", {}))
        self.assertEqual(round(sum(r["seconds"] for r in self.rows if r["where"] == A1) / H, 2), 1)

    def test_what_is_reserved_a_lower_rate_a_late_removal_or_a_short_ledger_frees(self):
        self.tick(1, {"a": A1, "b": A2}, {A1: None, A2: self.down})
        self.assertEqual(self.spent()["A"], (0, 2))                           # unread: reserved, in no row
        self.rate = 1.0
        self.tick(1, {"b": A2}, {A2: self.down})                             # let go hours after its last read
        self.assertEqual((list(self.away), self.spent()["A"]), ([A1], (0, 4)))
        run = {A2: st("RUNNING", self.now)}
        self.tick(1, {"b": A2}, run)
        self.tick(1, {"b": A2}, run)
        extent, self.rows = self.track["ledger"], []
        for _ in range(2):                                                   # the old extent stands, so it stays refused
            self.tick(1, {"b": A2}, run)
            self.assertEqual((extent["rows"], self.track["ledger"], self.spent()), (1, extent, {"ledger-short"}))
            self.rows = []

    def test_a_machine_let_go_stops_reserving_once_it_reads_down_however_late(self):
        here, left, run = {"a": A1, "b": A2}, {"b": A2}, {A1: st("RUNNING", self.now), A2: self.down}
        off = {A1: self.down, A2: self.down}

        def ends(hours, journal):
            self.tick(10, left, {A2: self.down})
            self.assertEqual((self.away, self.track["vms"][A1]["listed"], self.spent()["A"]), ({}, False, (hours, 0)))
            self.assertEqual(self.state["bill"]["away"], {})
            self.setUp()

        for _ in range(4):                                                   # unread, then removed
            self.tick(1, here, {A1: None, A2: self.down})
        ends(0, self.tick(1, left, off))
        ends(0, self.tick(5, left, off))                                      # removed while no tick ran
        self.tick(1, here, run)                                              # running as it left, and the next tick late
        ends(1.5, self.tick(1, left, dict(off, **{A1: st("TERMINATED", self.since, self.since + 1.5 * H)})))
        self.tick(1 / 60, left, {A2: self.down})                             # read down a minute before: no describe needed
        ends(0, None)

    def test_a_re_arm_loses_no_machine_that_was_up(self):
        left = {"b": A2}
        self.tick(1, {}, {A1: st("RUNNING", self.now), A2: self.down}, listed=False)   # up, and the track has not seen it
        self.state["bill"] = billing.rearm(billing.rearm(self.state["bill"], self.now), self.now)   # twice is as once
        for _ in range(2):                                                   # let go, and nothing answers for it
            self.assertEqual([r["where"] for r in self.tick(1, left, {A2: self.down})], [A1])
        self.tick(1, left, {A1: st("RUNNING", self.since), A2: self.down})
        self.tick(1, left, {A1: st("ABSENT"), A2: self.down})
        self.assertEqual((self.spent()["A"], self.state["bill"]["away"]), ((5, 0), {}))

    def test_time_burst_was_off_is_billed_only_where_a_describe_proves_it(self):
        """200 hours off, for a machine up or stopping at the last tick, armed again once or twice before the next."""
        for last in ("RUNNING", "STOPPING"):
            for arms in (1, 2):
                for places in ({"a": A1, "b": A2}, {"b": A2}):
                    for gone in (st("ABSENT"), st("TERMINATED"), None):
                        self.setUp()
                        self.tick(1, {"a": A1, "b": A2}, {A1: st(last, self.now), A2: self.down})
                        bill, month = self.state["bill"], sum(r["usd"] for r in self.rows)
                        for _ in range(arms):
                            self.now += 200 * H / arms
                            bill = billing.rearm(bill, self.now)
                        self.state["bill"] = bill
                        self.tick(1 / 60, places, {A1: gone, A2: self.down})
                        usd, unproved = self.spent()["A"]
                        self.assertLess(sum(r["usd"] for r in self.rows) - month, 0.02, (last, arms, places, gone))
                        self.assertGreater(usd + unproved, 399, (last, arms, places, gone))

    def off_200_hours(self, arms):
        for _ in range(arms):
            self.now += 200 * H / arms
            self.state["bill"] = json_copy(billing.rearm(self.state["bill"], self.now))

    def test_a_machine_stopping_at_the_last_tick_and_run_by_hand_while_off_bills_that_run_alone(self):
        places, t = {"a": A1, "b": A2}, self.now
        for arms in (1, 2):
            for last, run, hours, unproved in (("STOPPING", st("RUNNING", t + 200 * H, t + H + 30), 1.017, 400),
                                               ("STOPPING", st("TERMINATED", t + 101 * H, t + 102 * H), 1, 202),
                                               ("RUNNING", st("RUNNING", t + 200 * H, t + 150 * H), 200.017, 0)):   # up: whole
                self.setUp()
                self.tick(1, places, {A1: st(last, t), A2: self.down})
                before = len(self.rows)
                self.off_200_hours(arms)
                self.tick(1 / 60, places, {A1: run, A2: self.down})
                self.assertEqual(round(sum(r["usd"] for r in self.rows[before:]), 3), hours, (arms, run))
                self.assertAlmostEqual(self.spent()["A"][1], unproved, delta=1, msg=(arms, run))

    def test_time_burst_was_off_never_joins_what_a_machine_still_owes(self):
        for arms in (1, 2):
            for places in ({"a": A1, "b": A2}, {"b": A2}):
                for then, hours in ((st("ABSENT"), 1), (st("TERMINATED"), 1), (None, 1), (st("RUNNING", self.since), 201.017)):
                    self.setUp()
                    self.price = None
                    self.tick(1, {"a": A1, "b": A2}, {A1: st("RUNNING", self.now), A2: self.down})
                    self.off_200_hours(arms)
                    self.tick(1 / 60, places, {A1: then, A2: self.down})
                    owed = self.state["bill"]["owed"][A1]                    # a run it proves is owed whole, even so
                    self.assertEqual(round((owed[1] - owed[0]) / H, 3), hours, (arms, places, then))
                    self.assertGreater(self.spent()["A"][1], 401, (arms, places, then))

    def test_the_way_back_waits_for_a_machine_with_time_open_from_before_the_last_tick(self):
        run = {A1: st("RUNNING", self.now), A2: self.down}
        self.tick(1, {"a": A1, "b": A2}, run)
        for reads in ((None,), (st("STOPPING", self.now + 90),), (st("TERMINATED"), None)):
            state, track, rows, now, last = json_copy(self.state), self.track, self.rows, self.now, self.last
            for b1 in reads:
                self.tick(1, {"a": B1, "b": A2}, {**run, B1: b1})
            self.tick(1 / 60, {"a": B1, "b": A2}, {A1: self.down, A2: self.down, B1: reads[-1]})
            with self.assertRaisesRegex(ValueError, "%s: not read down at the last tick" % B1):
                billing.by_name(self.state["bill"], {"a": B1, "b": A2}, [])
            self.tick(1 / 60, {"a": B1, "b": A2}, {A2: self.down, B1: st("TERMINATED", self.now - 60, self.now)})
            self.assertEqual(sorted(billing.by_name(self.state["bill"], {"a": B1, "b": A2}, [])["off"]), ["a", "b"])
            self.state, self.track, self.rows, self.now, self.last = state, track, rows, now, last
        for places in ({"a": B1, "b": A2}, {"z": A1, "a": B1}):               # and for the first tick of a new one
            with self.assertRaisesRegex(ValueError, "^a: no tick has billed it yet"):
                billing.by_name(self.state["bill"], places, [])
        back = billing.by_name(self.state["bill"], {"b": A1, "a": A2}, [])
        self.assertEqual((back["running"], "up" in back), (["b"], False))
        with self.assertRaisesRegex(ValueError, "no tick since the re-arm"):
            billing.by_name(billing.rearm(self.state["bill"], self.now), {"a": A1, "b": A2}, [])

    def test_a_machine_last_read_not_down_keeps_its_entry_where_the_track_never_had_it(self):
        here, new = {"a": A1, "b": A2}, self.cfg({"c": B1})["vms"][0]
        off = {A1: self.down, A2: self.down}
        for status, sent in (("TERMINATED", {B1: new}), ("RUNNING", {}), ("SUSPENDED", {}), (None, {})):   # no burst.json reads
            self.tick(1 / 60, here, dict(off, **{B1: status and st(status, self.since)}), listed=False, pending=sent)
            self.assertEqual(self.state["bill"]["away"], {B1: new}, status)
        bill = self.state["bill"]
        self.assertEqual((bill["up"], billing.forget(bill, B1)["up"]), ([B1], []))
        self.assertEqual(list(billing.detached({"up": [A1]}, None, self.cfg({}))), [A1])
        for bad, words in ((["a"], "up is not kept by where"), ({A1: 1}, "up does not read")):
            with self.assertRaisesRegex(ValueError, words):
                billing.check(dict(bill, up=bad))
        got = billing.charge({"bill": dict(bill, up=[], running=[A1])}, None, self.cfg(here), {}, {}, [], self.now, self.now, None, {})
        self.assertEqual(got["bill"]["up"], [A1])                             # adopted while up, and not read since

    def test_a_long_run_listed_again_adds_no_rows_for_the_gaps_its_rounding_left(self):
        run = {A1: st("RUNNING", self.now), A2: self.down}
        for n in range(60):
            self.tick((60 + n * 0.017) / H, {"a": A1, "b": A2}, run)
        off = {A1: st("TERMINATED", self.since, self.now), A2: self.down}
        self.tick(1 / 60, {"b": A2}, off)
        self.tick(1 / 60, {"b": A2}, {A2: self.down})                        # so the bill knows it no more
        self.assertEqual((self.away, self.tick(1 / 60, {"a": A1, "b": A2}, off)), ({}, []))
        short = {"at": 1, "vm": "a", "where": A1, "from": self.now, "seconds": 0.1, "usd": 0.0}
        self.assertEqual(len(billing.uncommitted([short], [], {})), 1)       # a run of its own, however short

    def test_a_run_the_track_never_read_is_reserved_for_once_its_machine_is_let_go(self):
        here, left = {"a": A1, "b": A2}, {"b": A2}
        for seen, price in ((("RUNNING",), 1.0), (("STOPPING",), 1.0), (("RUNNING", "STOPPING"), 1.0), (("SUSPENDED",), 1.0),
                            (("RUNNING",), None), (("SUSPENDED", None), 1.0)):   # while burst.json does not read
            self.setUp()
            self.price, self.last = price, dict(self.last, vms=[dict(vm, usd_per_hour=price) for vm in self.last["vms"]])
            for status in seen:
                self.tick(1 / 100, here, {A1: status and st(status, self.since + 30), A2: self.down}, listed=False)
            self.tick(1 / 60, left, {A2: self.down})
            self.off_200_hours(1)
            self.tick(1 / 60, left, {A2: self.down})
            self.assertEqual((list(self.state["bill"]["away"]), A1 in self.state["bill"].get("owed", {})), ([A1], price is None), seen)
            self.assertAlmostEqual(self.spent()["A"][1], 400, delta=1, msg=seen)
            self.tick(1 / 60, left, {A1: st("TERMINATED", self.since + 30, self.now), A2: self.down})
            self.assertEqual((self.state["bill"]["up"], self.track["vms"][A1]["listed"]), ([], False), seen)

    def test_a_machine_let_go_with_a_start_on_its_way_is_followed_and_reserved_for(self):
        here, left = {"a": A1, "b": A2}, {"b": A2}
        sent = {A1: self.cfg(here)["vms"][0]}
        for first in (None, self.down):                                      # unread, or read once more before its boot
            self.tick(1 / 60, left, {A1: first, A2: self.down}, pending=sent)
            self.assertTrue(self.track["vms"][A1]["listed"])               # from this very tick
            self.tick(1, left, {A2: self.down}, pending=sent)
            self.assertEqual(list(self.state["bill"]["away"]), [A1])
            self.assertGreaterEqual(self.spent()["A"][1], 2)
            self.tick(1, left, {A1: st("RUNNING", self.since + H), A2: self.down})   # it did boot: billed once it answers
            self.tick(1, left, {A1: st("TERMINATED", self.since + H, self.now), A2: self.down})
            self.assertEqual((self.state["bill"]["away"], self.track["vms"][A1]["listed"]), ({}, False))
            self.setUp()
        new = {B1: self.cfg({"a": B1})["vms"][0]}                            # burst.json unread, and new to the track
        self.tick(1 / 60, here, {A1: self.down, A2: self.down}, listed=False, pending=new)
        self.assertEqual(list(self.state["bill"]["away"]), [B1])
        self.price, new = 5.0, self.cfg({"z": A1})                            # renamed and repriced since its start went out
        self.assertEqual(billing.detached({}, None, self.cfg(left), new, sent), {A1: new["vms"][0]})

    def test_the_track_is_read_before_the_describes_and_the_windows_after(self):
        start = self.now + H - 20                                            # began while the tick read GitHub
        self.tick(1, {"a": A1, "b": A2}, {A1: self.down, A2: self.down}, asked=60)
        self.tick(1, {"a": A1, "b": A2}, {A1: st("RUNNING", start, self.down["last_stop"]), A2: self.down}, asked=60)
        self.assertEqual(self.track["vms"][A1]["to"], self.now - 60)
        self.assertEqual(self.spent()["A"], (1, round(2 * (20 + 60) / H, 3)))   # the bill lost its 20 s; a2's last minute is unread

    def test_no_config_lets_nothing_go_and_the_yard_is_the_callers_to_leave_out(self):
        self.tick(1 / 60, {"a": A1, "b": A2}, {A1: st("RUNNING", self.now), A2: self.down})
        self.tick(1, {}, {}, listed=False)
        self.assertEqual([e["listed"] for e in self.track["vms"].values()], [True, True])
        self.assertEqual((self.state["bill"]["running"], self.state["bill"]["away"], self.spent()["A"]), ([A1], {}, (1.017, 2)))
        got = billing.charge(self.state, self.track, self.cfg({"b": A2}), {}, {A2: self.down}, self.rows, self.now, self.now, None, {})
        self.assertEqual((got["bill"]["running"], got["bill"]["away"]), ([], {}))
        policy = {"accounts": {"A": {"roster": {A1: {"usd_per_hour": 2.0}, A2: {"usd_per_hour": None}}}, "B": {"roster": {}}}}
        self.assertEqual((billing.rates(policy), billing.rates({})), ({A1: 2.0}, {}))
        gone = billing.forget(self.state["bill"], A1)
        self.assertEqual((gone["running"], list(gone["off"]), self.state["bill"]["running"]), ([], [A2], [A1]))

    def test_burst_still_bills_by_name(self):
        """No marker, today's arm record: no caller reads this, and a legacy row says no `where`."""
        for f in ("lib/burst.py", "lib/burst_live.py", "lib/burst_nodes.py", "bin/burst"):
            with open(os.path.join(LIB, "..", f), encoding="utf-8") as src:
                self.assertNotIn("burst_bill", src.read(), f)
        cfg = self.cfg({"a": A1})
        rows, bill = rule.bill({"at": self.now, "running": ["a"]}, {"a": st("RUNNING")}, cfg, self.now + 60)
        self.assertEqual((rows[0]["vm"], "where" in rows[0], bill["running"], bill["where"]), ("a", False, ["a"], {"a": A1}))
        self.assertTrue(live.valid_state({"bill": self.state["bill"], "uncommitted": []}))


if __name__ == "__main__":
    unittest.main(verbosity=2)

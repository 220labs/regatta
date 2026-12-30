#!/usr/bin/env python3
"""lighthouse's lib/burst_notices.py: budget notices folded into readings, trips and faults, the deliveries to
acknowledge beside them, and the attended re-arm. Made-up accounts and notices, no network.
    python3 modules/lighthouse/tests/burst_notices_test.py"""
import copy
import itertools
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "lib"), HERE]
import burst  # noqa: E402
import burst_notices as notices  # noqa: E402
import burst_policy  # noqa: E402
from budget_notice import ACCT_A, ACCT_B, BUDGET_ID, make_event  # noqa: E402

KNOWN = {"A": (ACCT_A, "budget-a-net"), "B": (ACCT_B, BUDGET_ID)}
NOW = burst.stamp("2026-12-16T13:00:00Z")
HOUR = 3600
JAN = "2027-01-01T08:00:00Z"   # when January starts in Pacific time


def item(alias="B", mid="m1", cost=0, **kw):
    account, budget = KNOWN[alias]
    kw = dict({"account": account, "budget_id": budget}, **kw)
    return {"ackId": "ack-%s-%s" % (alias, mid), "message": make_event(message_id=mid, cost=cost, **kw)["data"]["message"]}


class Notices(unittest.TestCase):
    def fold(self, items, saved=None, now=NOW, known=None):
        saved = notices.empty() if saved is None else saved
        before = copy.deepcopy(saved)
        got = notices.fold(items, KNOWN if known is None else known, saved, now)
        self.assertEqual(saved, before)   # proposed, never applied
        self.assertEqual(got["ack"], [i["ackId"] for i in items])
        self.assertEqual(json.loads(json.dumps(got["state"])), got["state"])
        return got

    def limits(self, state, now=NOW):
        return {a: (s["limit"], s["reasons"]) for a, s in notices.standing(state, now).items()}

    def covered(self):
        return self.fold([item("A"), item("B")])["state"]

    def test_a_zero_covers_24_hours_and_silence_covers_nothing(self):
        dry = ("drain", ["net-uncovered"])
        self.assertEqual(self.limits(notices.empty()), {"A": dry, "B": dry})
        state = self.covered()
        at = NOW - HOUR
        self.assertEqual(self.limits(state, at + 24 * HOUR), {"A": ("run", []), "B": ("run", [])})
        self.assertEqual(self.limits(state, at + 24 * HOUR + 1), {"A": dry, "B": dry})
        self.assertEqual(self.fold([], state, NOW + 30 * HOUR)["state"], state)   # an empty pull renews nothing
        self.assertEqual(notices.standing(state, NOW)["B"], {"limit": "run", "reasons": [], "net_usd": 0.0,
                                                             "net_observed_at": at, "covered_until": at + 24 * HOUR})

    def test_a_reading_ahead_of_a_clock_that_stepped_back_covers_nothing(self):
        state, at = self.covered(), NOW - HOUR
        for now, limit in ((at - 300, "run"), (at - 301, "drain"), (at - 72 * HOUR, "drain")):
            self.assertEqual({v[0] for v in self.limits(state, now).values()}, {limit}, now)
        self.assertEqual(self.limits(state, at - 301)["B"][1], ["net-uncovered"])

    def test_one_id_under_two_accounts_is_two_notices(self):
        got = self.fold([item("A", "42"), item("B", "42", 3)])["state"]
        self.assertEqual(self.limits(got), {"A": ("run", []), "B": ("stop", ["net-positive"])})
        got = self.fold([item("B", "42", 3)], self.fold([item("B", "42", 0)])["state"])["state"]
        self.assertEqual(self.limits(got)["B"][0], "stop")   # a charge counts under an id already seen

    def test_a_trip_outlives_a_later_zero_a_repeat_and_a_new_month(self):
        trip = item("B", "m2", 4.2)
        state = self.fold([trip], self.covered())["state"]
        self.assertEqual(state["accounts"]["B"]["trip"]["at"], NOW)
        zero = item("B", "m3", 0, publish_time="2027-01-02T12:00:00Z", interval_start=JAN)
        later = NOW + 17 * 24 * HOUR
        state = self.fold([zero, trip], state, later)["state"]
        self.assertEqual(notices.standing(state, later)["B"]["reasons"], ["net-positive"])
        self.assertEqual(notices.standing(state, later)["B"]["net_usd"], 0)
        kept = state["accounts"]["B"]["trip"]
        self.assertEqual((kept["at"], kept["net_usd"]), (NOW, 4.2))
        state = self.fold([item("B", "m4", 9)], state, later)["state"]
        self.assertEqual((state["accounts"]["B"]["trip"]["at"], state["accounts"]["B"]["trip"]["net_usd"]), (NOW, 9))

    def test_a_late_positive_trips_and_an_older_or_old_month_zero_covers_nothing(self):
        late = dict(publish_time="2026-12-02T09:00:00Z", interval_start="2026-11-01T07:00:00Z")
        got = self.fold([item("B", "m2", 0.01, **late)], self.covered())
        self.assertEqual((self.limits(got["state"])["B"][0], got["ignored"]), ("stop", [("B", "other-month")]))
        self.assertEqual(got["state"]["accounts"]["B"]["reading"]["net_usd"], 0)
        late["publish_time"] = "2026-12-16T12:30:00Z"
        for zero in (item("B", "m2", 0, **late), item("B", "m2", 0, interval_start="2026-10-01T07:00:00Z"),
                     item("B", "m2", 0, interval_start="2026-12-10T08:00:00Z")):
            got = self.fold([zero])
            self.assertEqual((got["ignored"], got["refused"]), ([("B", "other-month")], []))
            self.assertEqual(self.limits(got["state"])["B"], ("drain", ["net-uncovered"]))
        old = self.fold([item("B", "m0", -1, publish_time="2026-12-16T11:00:00Z")], self.covered())["state"]
        self.assertEqual(old["accounts"]["B"]["reading"]["published_at"], NOW - HOUR)

    def test_december_covers_24_hours_into_a_pacific_january(self):
        self.assertEqual(notices._day(burst.stamp(JAN) - 1), (2026, 12, 31))
        last = "2027-01-01T07:59:59Z"
        state = self.fold([item("B", "m1", publish_time=last)], now=burst.stamp(JAN))["state"]
        end = burst.stamp(last) + 24 * HOUR
        # December's own notice, published once January began: a zero of the old month
        state = self.fold([item("B", "m2", publish_time="2027-01-01T20:00:00Z")], state, end)["state"]
        self.assertEqual((self.limits(state, end)["B"][0], self.limits(state, end + 1)["B"][0]), ("run", "drain"))
        state = self.fold([item("B", "m3", publish_time="2027-01-02T07:00:00Z", interval_start=JAN)], state, end)["state"]
        self.assertEqual(self.limits(state, end + 1)["B"], ("run", []))

    def test_a_forecast_alone_covers_nothing_and_a_charge_beside_one_trips(self):
        got = self.fold([item("B", include_cost=False, forecast=1.0)])
        self.assertEqual((got["ignored"], got["refused"]), ([("B", "forecast")], []))
        self.assertEqual(self.limits(got["state"])["B"], ("drain", ["net-uncovered"]))
        self.assertEqual(self.limits(self.fold([item("B", cost=1, forecast=1.0)])["state"])["B"][0], "stop")

    def test_what_does_not_read_is_refused_acknowledged_and_drains_its_account(self):
        nested = "W1tb" * 10000   # base64 of 30,000 open brackets
        for code, kw in (("identity", {"budget_id": "budget-x"}), ("schema", {"schema": "1.1"}), ("currency", {"currency": "EUR"}),
                         ("data", {"raw_data": "%%"}), ("data", {"raw_data": nested}), ("data", {"raw_data": "W10="}),
                         ("cost", {"include_cost": False}), ("cost", {"cost": "0"}), ("cost", {"cost": True}),
                         ("cost", {"cost": float("nan")}), ("cost", {"cost": 10 ** 400}), ("cost", {"cost": float("inf")}),
                         ("interval", {"interval_start": "2026-12-01"}), ("interval", {"interval_start": "0001-01-01T00:00:00Z"}),
                         ("interval", {"interval_start": "2026-12-16T12:59:01Z"}), ("message-id", {"mid": ""}),
                         ("publish-time", {"publish_time": "2026-12-16T13:05:01Z"}), ("publish-time", {"publish_time": "soon"})):
            got = self.fold([item("B", **dict({"mid": "m2", "publish_time": "2026-12-16T12:59:00Z"}, **kw))], self.covered())
            self.assertEqual(got["refused"], [("B", code)], kw)
            self.assertEqual(self.limits(got["state"]), {"A": ("run", []), "B": ("drain", ["notice-refused"])}, kw)
        got = notices.fold([None, {"message": 7}, {"ackId": "x", "message": {"attributes": []}}], KNOWN, self.covered(), NOW)
        self.assertEqual((got["ack"], got["refused"]), (["x"], [("*", "publish-time")] * 3))

    def test_a_repeat_never_moves_a_faults_clock_nor_brings_it_back(self):
        for when in ("2026-12-16T12:30:00.123456789Z", "soon"):
            bad = item("B", "m2", currency="EUR", publish_time=when)
            state = self.fold([bad], self.covered())["state"]
            fault = dict(state["faults"]["B"])
            self.assertAlmostEqual(fault["at"], NOW if when == "soon" else NOW - HOUR / 2 + 0.123456, places=3)
            again = self.fold([bad], state, NOW + HOUR)
            self.assertEqual((again["state"], again["refused"]), (state, []))
            good = item("B", "m3", publish_time="2026-12-16T13:30:00Z")
            state = self.fold([good], state, NOW + HOUR)["state"]
            self.assertEqual(state["faults"], {})
            self.assertEqual(self.fold([bad], state, NOW + 2 * HOUR)["state"], state)
        state = self.covered()
        for mid, when in (("m3", "12:30"), ("m2", "12:50"), ("m5", "12:40")):   # the newest refusal keeps the clock
            state = self.fold([item("B", mid, currency="EUR", publish_time="2026-12-16T%s:00Z" % when)], state)["state"]
        state = self.fold([item("B", "m4", publish_time="2026-12-16T12:50:00Z")], state)["state"]
        self.assertEqual(self.limits(state)["B"], ("drain", ["notice-refused"]))
        state = self.fold([item("B", "m2", publish_time="2026-12-16T12:55:00Z")], state)["state"]
        self.assertEqual(self.limits(state)["B"], ("run", []))   # refused once, then it reads: it counts

    def test_a_host_clock_five_minutes_slow_still_reads_and_the_ids_kept_are_the_last(self):
        ahead = self.fold([item("B", publish_time="2026-12-16T13:05:00Z")])
        self.assertEqual((ahead["refused"], self.limits(ahead["state"])["B"][0]), ([], "run"))
        ids = [s[1] for s in self.fold([item("B", "n%d" % i) for i in range(notices.SEEN + 5)])["state"]["seen"]]
        self.assertEqual((len(ids), ids[-1]), (notices.SEEN, "n%d" % (notices.SEEN + 4)))

    def test_a_charge_further_ahead_of_a_slow_clock_is_cleared_by_no_older_zero(self):
        batch = [item("B", "m2", 0, publish_time="2026-12-16T13:03:00Z"), item("B", "m3", 5, publish_time="2026-12-16T13:06:00Z")]
        for order in (batch, batch[::-1]):
            got = self.fold(order, self.covered())
            self.assertEqual((got["refused"], self.limits(got["state"])["B"]), ([("B", "publish-time")], ("drain", ["notice-refused"])))
            newer = self.fold([item("B", "m4", 0, publish_time="2026-12-16T13:07:00Z")], got["state"], NOW + HOUR)["state"]
            self.assertEqual(self.limits(newer, NOW + HOUR)["B"], ("run", []))

    def test_a_body_in_gclouds_url_safe_base64_reads(self):
        told = item("B", "m2", 7, display_name="xxnet > 0?xnet > 0?net > 0?")
        plain = told["message"]["data"]
        told["message"]["data"] = plain.replace("+", "-").replace("/", "_")
        self.assertNotEqual(told["message"]["data"], plain)
        self.assertEqual(self.limits(self.fold([told])["state"])["B"][0], "stop")
        told["message"]["data"] = 7   # no text at all
        self.assertEqual(self.fold([told])["refused"], [("B", "data")])

    def test_a_notice_of_no_known_account_holds_both_until_both_are_covered_anew(self):
        stray = item("B", "m2", 5, account="000000-999999-999999", publish_time="2026-12-16T12:30:00Z")
        state = self.fold([stray], self.covered())["state"]
        self.assertEqual(self.limits(state), {a: ("drain", ["notice-refused"]) for a in "AB"})
        for alias, left in (("A", {"*"}), ("B", set())):
            state = self.fold([item(alias, "m3", publish_time="2026-12-16T12:45:00Z")], state)["state"]
            self.assertEqual(set(state["faults"]), left)

    def test_the_order_of_a_batch_and_its_split_change_nothing(self):
        batch = [item("B", "m2", 2, publish_time="2026-12-16T12:10:00Z"), item("B", "m3", 0, publish_time="2026-12-16T12:40:00Z"),
                 item("B", "m5", 2, publish_time="2026-12-16T12:15:00Z"),
                 item("B", "m4", 1, currency="EUR", publish_time="2026-12-16T12:45:00Z"),
                 item("B", "m6", 1, schema="2", publish_time="2026-12-16T12:45:00Z")]
        seen = set()
        for order in itertools.permutations(batch):
            state = notices.empty()
            for part in (order[:2], order[2:]):
                state = self.fold(list(part), state)["state"]
            seen |= {json.dumps(dict(s, seen=0), sort_keys=True) for s in (state, self.fold(list(order))["state"])}
        self.assertEqual(len(seen), 1)

    def test_a_re_arm_needs_a_newer_zero_and_forgets_only_what_was_reconciled(self):
        old = item("B", "m2", 4.2)
        state = notices.rearm(self.fold([old], self.covered())["state"], ["B"], NOW, NOW)
        self.assertEqual(self.limits(state), {"A": ("run", []), "B": ("drain", ["net-uncovered"])})
        late = dict(publish_time="2026-12-16T13:10:00Z", interval_start="2026-11-01T07:00:00Z")
        for told in (old, item("B", "m3", 0), item("B", "m4", 3, publish_time="2026-12-16T13:00:00Z"), item("B", "m5", 3, **late)):
            got = self.fold([told], state, NOW + HOUR)
            self.assertEqual(got["ignored"], [] if told is old else [("B", "before-recovery")])
            self.assertEqual(self.limits(got["state"])["B"], ("drain", ["net-uncovered"]))
        after = "2026-12-16T13:00:01Z"
        self.assertEqual(self.limits(self.fold([item("B", "m6", -2, publish_time=after)], state, NOW + 1)["state"])["B"], ("run", []))
        self.assertEqual(self.limits(self.fold([item("B", "m6", 2, publish_time=after)], state, NOW + 1)["state"])["B"][0], "stop")
        self.assertEqual(notices.rearm(state, ["B"], NOW - HOUR, NOW)["accounts"]["B"]["after"], NOW)   # never back

    def test_a_re_arm_keeps_a_charge_past_its_boundary_in_either_order(self):
        def at(text):
            return burst.stamp("2027-01-02T%s:00Z" % text)
        def charge(mid, cost, when, **kw):
            return item("B", mid, cost, **dict({"publish_time": "2027-01-02T%s:00Z" % when, "interval_start": JAN}, **kw))
        dec = {"interval_start": "2026-12-01T08:00:00Z"}
        for batch, kept in (([charge("m2", 9, "12:10"), charge("m3", 3, "12:50")], 3),
                            ([charge("m2", 9, "12:30")], None),                       # published at the boundary itself
                            ([charge("m2", 5, "12:50", **dec)], None),                # of a month it closed
                            ([charge("m2", 4, "12:40"), charge("m3", 5, "12:50", **dec)], 4)):   # and it hides no later one
            folded = notices.rearm(self.fold(batch, now=at("13:00"))["state"], ["B"], at("12:30"), at("13:00"))
            fresh = notices.rearm(notices.empty(), ["B"], at("12:30"), at("13:00"))
            for state in (folded, self.fold(batch, fresh, at("13:00"))["state"]):
                state = self.fold([charge("m9", 0, "12:55")], state, at("13:00"))["state"]
                trip = state["accounts"]["B"]["trip"]
                self.assertEqual((trip and trip["net_usd"], self.limits(state, at("13:00"))["B"][0]), (kept, "stop" if kept else "run"))

    def test_a_re_arm_drops_every_reading_and_no_fault_and_takes_no_time_ahead(self):
        state = notices.rearm(self.covered(), ["B"], NOW - 2 * HOUR, NOW)   # a zero past it may be another budget's
        self.assertEqual(self.limits(state)["B"], ("drain", ["net-uncovered"]))
        state = self.fold([item("B", "m4", currency="EUR")], self.covered())["state"]
        state["faults"] = fault = {"B": {"at": NOW, "code": "currency"}}
        self.assertEqual(notices.rearm(state, ["B"], NOW, NOW)["faults"], fault)
        for bad in (NOW + 1, NOW * 1000, "2026-12-16T13:00:00Z", float("nan"), None, 0):
            self.assertRaises(ValueError, notices.rearm, state, ["B"], bad, NOW)

    def test_a_record_that_does_not_read_is_never_an_empty_one(self):
        whole = self.fold([item("B", cost=1), item("B", "m2", currency="EUR")])["state"]
        broken = [None, {}, [], dict(whole, accounts={"A": whole["accounts"]["A"]}), dict(whole, faults={"B": {}}), dict(whole, seen=[7])]
        broken += [dict(whole, accounts=dict(whole["accounts"], B=dict(whole["accounts"]["B"], **b)))
                   for b in ({"trip": {}}, {"trip": False}, {"reading": 7}, {"after": "x"})]
        reading = self.covered()["accounts"]["B"]["reading"]
        broken += [dict(whole, accounts=dict(whole["accounts"], B=dict(whole["accounts"]["B"], **b)))
                   for b in ({"reading": dict(reading, published_at=NOW * 1000)}, {"reading": dict(reading, interval_start=1e18)},
                             {"reading": dict(reading, interval_start=-1)}, {"after": NOW * 1000})]
        broken += [dict(whole, faults={"B": {"at": NOW, "code": c}}) for c in (7, None)]
        far = self.fold([item("B", publish_time="9999-12-31T23:59:59Z")])["state"]   # what fold() saves still reads
        self.assertIsNotNone(notices.standing(far, NOW))
        for saved in broken:
            self.assertEqual(notices.fold([item()], KNOWN, saved, NOW), {"state": None, "ack": [], "refused": [], "ignored": []})
            self.assertIsNone(notices.standing(saved, NOW))
            self.assertIsNone(notices.rearm(saved, ["B"], NOW, NOW))

    def test_only_the_recorded_pair_names_an_account(self):
        def policy(why=(), **ids):
            ids = {a: ids.get(a, KNOWN[a][0]) for a in "AB"}
            return {"mode": "fault", "why": [(c, "") for c in why], "accounts": {a: {"billing_account_id": i, "budget_id": "typo"} for a, i in ids.items()}}
        arm = {"guard": {"map": {"accounts": {a: list(p) for a, p in KNOWN.items()}}}}
        self.assertEqual(notices.pairs(policy(["map-changed"]), arm), KNOWN)
        self.assertEqual(notices.pairs(policy(["account-moved"], A=None), arm), {"B": KNOWN["B"]})
        for code in ("map-unread", "map-unverified"):
            self.assertEqual(notices.pairs(policy([code]), {"armed": True}), {})
        self.assertEqual({c for c, _ in burst_policy.read({"spend_guard": True}, None, NOW)["why"]} & {"map-unverified"}, {"map-unverified"})
        today = {"armed": True, "at": NOW}   # no guard marker anywhere: burst's own path, and no notice is anyone's
        self.assertEqual(notices.pairs(burst_policy.read({}, None, NOW, arm=today, state={"draining": {}}), today), {})
        got = self.fold([item("B")], self.covered(), known={"A": KNOWN["A"]})
        self.assertEqual(got["refused"], [("*", "identity")])


if __name__ == "__main__":
    unittest.main(verbosity=2)

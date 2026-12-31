#!/usr/bin/env python3
"""lighthouse's lib/burst_limits.py on burst_policy's and burst_window's own results: the credit floors, the reading
rolled forward, missing evidence, the monthly ceiling and what a start is refused for. Made-up accounts, projects and VMs.
    python3 modules/lighthouse/tests/burst_limits_test.py"""
import datetime as dt
import json
import math
import os
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import burst as rule  # noqa: E402
import burst_limits as limits  # noqa: E402
import burst_nodes as nodes  # noqa: E402
import burst_policy as policy  # noqa: E402
import burst_window as window  # noqa: E402

H, DAY = 3600, 86400
T0 = dt.datetime(2027, 1, 12, tzinfo=dt.timezone.utc).timestamp()
YARD = "example-pa/us-east5-a/yard"
A1, B1, B2 = "example-pa/us-east5-a/fast-1", "example-pb/us-east5-b/fast-2", "example-pc/us-east5-b/fast-3"
MT = "c4a-standard-8"
FAR = "example-pa/us-central1-a/fast-1"


def vm(where, **kw):
    project, zone, instance = where.split("/")
    return dict({"name": instance, "alias": instance, "project": project, "zone": zone, "instance": instance,
                 "runner_prefix": instance, "machine_type": MT, "disk_gb": 50}, **kw)


class Limits(unittest.TestCase):
    """B is the design's: 1.64 at peak, 20.16 continuing, so it drains at 98.88 and stops at 59.52."""
    def setUp(self):
        self.now, self.rows, self.pending, self.track, self.saved = T0, [], [], None, None
        self.prices, self.asked, self.net, self.up = {}, (), None, {}
        self.odd = {}                                    # {where: a status that reads and settles nothing}
        self.burst = {"repo": "regatta", "github_repo": "acme/widgets", "month_ceiling_usd": 350, "spend_guard": True,
                      "gcloud_configuration": "burst", "runner_labels": "labels.json", "vms": [vm(w) for w in (A1, B1, B2)]}
        self.a, self.b = ({
            "billing_account_id": "000000-111111-22222%d" % n, "budget_id": "budget-%d" % n, "projects": p, "credit_usd": 900,
            "observed_at": T0, "expires_at": T0 + 90 * DAY, "unresolved_usd": 0, "postings": [], "yard_usd_per_hour": y,
            "other_usd_per_hour": 0.2, "idle_usd_per_hour": 0.12, "vcpu_cap": 24}
            for n, p, y in ((1, ["example-pa"], 0.16), (2, ["example-pb", "example-pc"], 0)))
        self.gcp = {"accounts": {"A": self.a, "B": self.b}, "yard": [YARD],
                    "roster": {w: {"machine_type": MT, "usd_per_hour": 0.72} for w in (A1, B1, B2)},
                    "rates": {"observed_at": T0 - DAY, "review_by": T0 + 60 * DAY}}
        self.guard = {}
        self.guard = {"map": json.loads(json.dumps(self.policy()["map"]))}
        self.seen = {}

    def policy(self):
        return policy.read(self.burst, {"gcp": self.gcp}, self.now, arm={"guard": self.guard} if self.guard else None)

    def tick(self, hours=0, keep=True, read=True, **kw):
        """HOURS on: each VM read as UP says (the epoch s it started), else down since long ago, folded and judged."""
        self.now += hours * H
        pol, sts = self.policy(), {}
        for v in self.burst["vms"]:
            w = rule.where(v)
            sts[v["name"]] = {"status": self.odd.get(w) or ("RUNNING" if w in self.up else "TERMINATED"), "last_start": self.up.get(w, T0 - 99 * DAY),
                              "last_stop": T0 - 98 * DAY, "machine_type": v["machine_type"]}
            if read:
                self.seen[w] = dict(sts[v["name"]], at=self.now - 30, failed=False)
        rates = {w: e["usd_per_hour"] for a in pol["accounts"].values() for w, e in a["roster"].items()}
        self.track = window.fold(self.track, pol["cfg"] and pol["cfg"]["vms"], sts if read else {}, self.rows, self.now, rates)
        got = limits.evaluate(pol, self.track, kw.get("rows", self.rows), self.pending, self.seen, self.asked,
                              self.prices, self.saved, self.now, net=self.net, pace=kw.get("pace"))
        if keep:
            self.saved = json.loads(json.dumps(got["saved"]))
            self.assertTrue(all(map(limits.readable, self.saved.values())))
        return got

    def expect(self, got, x, state, reasons=(), hold=None):
        a = got["accounts"][x]
        self.assertEqual((a["state"], a["hold"], a["reasons"]), (state, bool(reasons), sorted(reasons)), a["why"])
        self.assertTrue(a["usable_usd"] > 0 or a["hold"])

    def row(self, w, start, hours, usd):
        return {"at": start + hours * H, "vm": w.split("/")[2], "where": w, "from": start, "seconds": hours * H, "usd": usd}

    def test_each_floor_is_inclusive_and_the_peer_goes_on(self):
        got = self.tick(keep=False)
        self.expect(got, "B", "run")
        b = got["accounts"]["B"]
        for key, want in (("peak_burn_usd_per_hour", 1.64), ("continuing_usd", 20.16), ("drain_usd", 98.88), ("stop_usd", 59.52),
                          ("remaining_usd", 900), ("usable_usd", 801.12)):
            self.assertAlmostEqual(b[key], want, 9)
        self.assertAlmostEqual(got["accounts"]["A"]["continuing_usd"], 168 * 0.12 + 672 * 0.16, 9)
        d, t = b["drain_usd"], b["stop_usd"]
        edge = d + b["peak_burn_usd_per_hour"] / 60
        for credit, state, why in ((98.89, "run", "floor-margin"), (edge, "run", "floor-margin"), (math.nextafter(d, 999), "run", "floor-margin"),
                                   (d, "drain", "drain-floor"), (math.nextafter(t, 999), "drain", "drain-floor"), (t, "stop", "stop-floor"),
                                   (0, "stop", "stop-floor")):
            self.b["credit_usd"] = credit
            got = self.tick(keep=False)
            self.expect(got, "B", state, [why])
            self.expect(got, "A", "run")
            self.assertEqual(got["state"], state)
            self.assertEqual(limits.refusal(got, B1)[0], "account")
            self.assertIsNone(limits.refusal(got, A1))
        self.b["credit_usd"] = math.nextafter(edge, 999)
        self.expect(self.tick(), "B", "run")

    def test_a_machine_the_config_let_go_of_counts_until_it_is_down(self):
        self.up, self.prices = {B1: T0}, {("c4a", "us-east5"): (0.08, T0)}     # 0.64 an hour and its address, live
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["peak_burn_usd_per_hour"], 1.64)
        gone, seen, was = self.burst["vms"].pop(1), dict(self.seen), dict(self.gcp["roster"])

        def judge(away, judged=None, pol=None):
            return limits.evaluate(pol or self.policy(), self.track, [], [], seen, (), self.prices, self.saved, self.now,
                                   away=away, judged=judged)
        del self.gcp["roster"][B1]
        got = judge({B1: gone, B2: self.burst["vms"][1]})       # B2 is listed: once is enough
        live = got["vms"][B1]["usd_per_hour"]
        self.assertAlmostEqual(got["accounts"]["B"]["peak_burn_usd_per_hour"], 1.64 - 0.72 + live)
        self.assertEqual((got["accounts"]["B"]["running_vcpus"], got["accounts"]["B"]["hold"]), (8, True))   # the map changed
        self.assertAlmostEqual(got["month"]["month_spent_usd"], rule.disk_month(self.policy()["cfg"]))       # no disk of it
        self.assertNotIn("reviewed " + B1, got["saved"]["B"]["since"])
        nameless = {k: gone[k] for k in ("name", "project", "zone", "instance")}
        seen[B1] = dict(seen[B1], machine_type=None)
        self.assertIn("burn-unbounded", judge({B1: nameless})["accounts"]["A"]["reasons"])
        seen[B1] = dict(seen[B1], status="TERMINATED", machine_type=MT)
        self.assertNotIn("burn-unbounded", judge({B1: nameless})["accounts"]["A"]["reasons"])
        # known by its place alone, but reviewed: priced as reviewed, never as the size a missing type is taken for
        self.gcp["roster"][B1] = {"machine_type": "c4a-standard-2", "usd_per_hour": 0.2}
        seen[B1] = None
        got = judge({B1: nameless})
        self.assertEqual((got["accounts"]["B"]["state"], got["vms"][B1]["type"]), ("run", "c4a-standard-2"))
        self.assertFalse([k for k in got["saved"]["B"]["since"] if k.startswith("price-drift")])
        seen[B1] = dict(self.seen[B1], machine_type=MT)         # what a describe names stands over the review
        self.assertIn("shape-drift", judge({B1: nameless})["accounts"]["B"]["reasons"])
        # burst.json does not read: the last good config's machines count, and a clock whose evidence reads is over
        self.gcp["roster"], seen[B1], last = was, dict(self.seen[B1]), self.policy()["cfg"]
        self.saved["A"]["since"]["vm-unread " + A1] = T0 - 5000
        lost = dict(self.policy(), cfg=None, vms={}, drain={}, freeze=True)
        self.assertEqual(judge(None, None, lost)["saved"]["A"]["since"]["vm-unread " + A1], T0 - 5000)
        got = judge({B1: gone}, last, lost)
        self.assertEqual([a["running_vcpus"] for a in got["accounts"].values()], [0, 8])
        self.assertNotIn("vm-unread " + A1, got["saved"]["A"]["since"])

    def test_a_missing_credit_is_no_zero_and_the_last_good_basis_stands(self):
        self.tick()
        self.b["credit_usd"] = None
        got = self.tick(1)
        self.expect(got, "B", "drain", ["amount", "floors-kept"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 900 - 0.2)
        self.saved = None
        self.expect(self.tick(), "B", "drain", ["amount", "balance-unread", "floors-kept", "floors-unread"])

    def test_what_was_spent_since_the_reading_comes_off_once(self):
        self.b["unresolved_usd"] = 5
        self.tick()
        self.up = {B1: T0}
        self.pending = [self.row(B1, T0, 2, 1.5)]
        b = self.tick(3)["accounts"]["B"]      # an hour no row holds yet, at the reviewed rate
        self.assertAlmostEqual(b["runtime_since_usd"], 1.5 + 0.72)
        self.assertAlmostEqual(b["allowances_since_usd"], 0.6)   # `other` alone: the disks and `idle` are in it
        self.assertAlmostEqual(b["remaining_usd"], 900 - 5 - 1.5 - 0.72 - 0.6)
        self.rows = list(self.pending)
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], b["remaining_usd"])
        self.b["other_usd_per_hour"] = 0.3
        higher = self.tick()["accounts"]["B"]["remaining_usd"]
        self.assertAlmostEqual(higher, b["remaining_usd"] - 0.3)
        self.b["other_usd_per_hour"] = 0.2
        self.assertAlmostEqual(self.tick(keep=False)["accounts"]["B"]["remaining_usd"], higher)
        self.saved["B"]["basis"]["usd_per_hour"] = 0.2
        self.b["unresolved_usd"], self.b["credit_usd"] = 0, 950   # nothing under the same reading gives money back
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], b["remaining_usd"])
        self.saved["B"]["basis"] = limits.first(self.policy()["accounts"]["B"])   # but a person's reconciliation
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], b["remaining_usd"] + 55)

    def test_a_newer_reading_takes_the_lesser_and_each_posting_once(self):
        self.b["postings"] = [{"id": "g0", "at": T0 - 5, "usd": 400}]
        self.tick()
        self.b.update(observed_at=T0 + 10 * H, credit_usd=1300, unresolved_usd=3)
        self.b["postings"] += [{"id": "g1", "at": T0 + 5 * H, "usd": 50}, {"id": "g2", "at": T0 + 11 * H, "usd": 70},
                               {"id": "late", "at": T0 - 1, "usd": 20}]   # listed late: the first reading held it
        b = self.tick(20)["accounts"]["B"]
        # g0 was in the first reading, g2 is after the second. Of the 3 unresolved the guard charged 2.
        self.assertAlmostEqual(b["remaining_usd"], 900 - 3 + 50 - 10 * 0.2)
        self.assertAlmostEqual(b["effective_credit_usd"] - b["unresolved_usd"], 947)
        self.b["postings"][1]["at"] = T0 + 12 * H        # replayed under a new date
        self.b.update(observed_at=T0 + 20 * H, unresolved_usd=0)
        b = self.tick(1)["accounts"]["B"]
        self.assertAlmostEqual(b["effective_credit_usd"], 950 - 10 * 0.2 + 70)
        self.assertEqual(b["unresolved_usd"], 3)         # an input that shrank releases nothing
        self.b.update(observed_at=T0 + 21 * H, credit_usd=300)
        self.assertAlmostEqual(self.tick(1)["accounts"]["B"]["effective_credit_usd"], 300)
        self.b.update(observed_at=T0 + 20 * H, credit_usd=900)
        got = self.tick()
        self.expect(got, "B", "drain", ["credit-regressed"])
        self.assertEqual(self.saved["B"]["basis"]["observed_at"], T0 + 21 * H)

    def test_a_cost_not_posted_yet_comes_off_once(self):
        self.tick()
        self.rows = [self.row(B1, T0, 10, 98)]
        self.up = {B1: T0}
        self.b.update(observed_at=T0 + 10 * H, credit_usd=840, unresolved_usd=40)   # 60 of the 100 posted
        self.assertAlmostEqual(self.tick(10)["accounts"]["B"]["remaining_usd"], 800)
        self.b.update(observed_at=T0 + 20 * H, credit_usd=900, other_usd_per_hour=0.15)   # the ten hours cost the old rate
        self.assertAlmostEqual(self.tick(10)["accounts"]["B"]["remaining_usd"], 800 - 10 * (0.2 + 0.72))

    def test_a_posting_listed_after_its_reading_still_counts_once(self):
        self.b["credit_usd"] = 110
        self.tick()
        self.b.update(observed_at=T0 + 5 * H, credit_usd=509)
        self.assertAlmostEqual(self.tick(5)["accounts"]["B"]["effective_credit_usd"], 109)
        self.b["postings"] = [{"id": "g1", "at": T0 + 2 * H, "usd": 400}]
        for _ in range(2):
            self.assertAlmostEqual(self.tick()["accounts"]["B"]["effective_credit_usd"], 509)

    def test_a_reading_that_waits_is_kept_with_its_lowest_word(self):
        self.tick()
        down = {w: dict(o) for w, o in self.seen.items()}
        self.b.update(observed_at=T0 + 2 * H, credit_usd=200, unresolved_usd=30, other_usd_per_hour=0.6)

        def wait(hours):                                 # described, and nothing settles past T0
            self.now += hours * H
            self.seen = {w: dict(o, at=self.now) for w, o in down.items()}
            got = limits.evaluate(self.policy(), self.track, self.rows, [], self.seen, (), {}, self.saved, self.now)
            self.saved = json.loads(json.dumps(got["saved"]))
            return got["accounts"]["B"]
        track = json.loads(json.dumps(self.track))
        b = wait(3)
        self.assertTrue(b["credit_deferred"])
        self.assertAlmostEqual(b["remaining_usd"], 170 - 0.6 - 2 * 0.72)
        self.b.update(credit_usd=900, unresolved_usd=0)
        self.assertAlmostEqual(wait(0)["remaining_usd"], b["remaining_usd"])
        self.b.update(observed_at=T0 + 3 * H)            # nor does a third reading forget the second
        self.assertAlmostEqual(wait(0)["remaining_usd"], b["remaining_usd"])
        self.assertEqual((self.saved["B"]["basis"]["observed_at"], [e["observed_at"] for e in self.saved["B"]["late"]]),
                         (T0, [T0 + 2 * H, T0 + 3 * H]))
        saved, self.rows = self.saved, None              # nor does it wait unseen while the ledger does not read
        self.b.update(observed_at=T0 + 4 * H, credit_usd=0)
        self.assertEqual(wait(1)["state"], "stop")
        self.assertEqual((self.saved["B"]["late"][:2], len(self.saved["B"]["late"])), (saved["B"]["late"], 3))
        self.b.update(observed_at=T0 + 3 * H, credit_usd=900)
        self.saved, self.rows, self.track = saved, [], track
        self.assertFalse(self.tick()["accounts"]["B"]["credit_deferred"])
        self.assertEqual(self.saved["B"]["late"], [])
        self.assertLess(self.saved["B"]["basis"]["credit_usd"], 200)
        self.setUp()                                     # the old estimate goes on at the higher of the two hourly rates
        self.tick()
        self.b.update(observed_at=T0 + 10 * H, credit_usd=890, other_usd_per_hour=5)
        down = {w: dict(o) for w, o in self.seen.items()}
        self.assertAlmostEqual(wait(10)["remaining_usd"], 900 - 10 * 5 - 20 * 0.72)
        self.setUp()
        self.b["unresolved_usd"] = 30
        self.tick()
        self.b.update(observed_at=T0 + 2 * H, credit_usd=200, unresolved_usd=0)   # what was owed is owed on
        down = {w: dict(o) for w, o in self.seen.items()}
        self.assertAlmostEqual(wait(2)["remaining_usd"], 170)

    def read_at(self, hours, credit, **kw):
        self.b.update(observed_at=T0 + hours * H, credit_usd=credit, **kw)

    def test_an_unpaid_cost_the_guard_never_charged_stays_owed(self):
        self.b["credit_usd"] = 590
        self.tick()
        self.read_at(10, 2000, unresolved_usd=500)       # 2 charged since, so 498 of it is news; no posting is listed
        got = self.tick(10)
        self.expect(got, "B", "drain", ["drain-floor"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 590 - 500)

    def test_an_unpaid_cost_is_owed_while_its_reading_waits(self):
        paid = [{"id": "g1", "at": T0 + 5 * H, "usd": 1500}]
        for postings, state, why, left in (([], "drain", ["drain-floor"], 590 - 500), (paid, "run", [], 590 - 10 * (0.2 + 0.72))):
            self.setUp()
            self.b["credit_usd"] = 590
            self.tick()
            self.odd = {B1: "SUSPENDED"}
            self.tick(1)
            self.read_at(10, 2000, unresolved_usd=500, postings=postings)
            got = self.tick(9)
            self.expect(got, "B", state, why)
            b = got["accounts"]["B"]
            self.assertTrue(b["credit_deferred"])
            self.assertAlmostEqual(b["remaining_usd"], left)
            self.assertAlmostEqual(b["remaining_usd"], b["effective_credit_usd"] - b["unresolved_usd"] - b["runtime_since_usd"]
                                   - b["allowances_since_usd"])
        self.setUp()                                     # two that wait: the lower second owes what the third adds
        self.tick()
        self.odd = {B1: "SUSPENDED"}
        self.read_at(2, 200)
        self.tick(2)
        self.read_at(3, 900, unresolved_usd=500)
        got = self.tick(1)
        self.expect(got, "B", "stop", ["stop-floor"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 200 - 500)

    def waiting(self, **kw):
        """B at 590 with B1 unsettled since T0+1h, and a reading at 10 h that waits, its top-up listed."""
        self.b["credit_usd"] = 590
        self.tick()
        self.odd = {B1: "SUSPENDED"}
        self.tick(1)
        self.read_at(10, 2000, postings=[{"id": "g1", "at": T0 + 5 * H, "usd": 1500}], **kw)
        return self.tick(9)

    def test_a_top_up_covers_the_unpaid_cost_of_a_later_reading_that_waits(self):
        self.waiting()
        self.read_at(20, 1990, unresolved_usd=500)
        got = self.tick(10)
        self.expect(got, "B", "run")
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 590 - 20 * (0.2 + 0.72))

    def test_a_posting_listed_while_a_reading_waits_leaves_the_callers_saved_state_alone(self):
        self.waiting()
        was = json.dumps(self.saved)
        self.b["postings"].append({"id": "g2", "at": T0 + 6 * H, "usd": 50})
        got = self.tick(keep=False)
        self.assertEqual(got["saved"]["B"]["late"][0]["posted_usd"], 1550)
        self.assertEqual(json.dumps(self.saved), was)

    def test_a_policy_that_does_not_read_forgets_no_posting_of_a_reading_that_waits(self):
        for unpaid in (500, 540):
            self.setUp()
            left = self.waiting(unresolved_usd=unpaid)["accounts"]["B"]["remaining_usd"]
            self.assertAlmostEqual(left, 590 - 10 * (0.2 + 0.72))
            kept, self.guard["map"] = self.guard["map"], None
            got = self.tick()
            self.assertEqual((got["accounts"]["B"]["state"], got["accounts"]["B"]["hold"]), ("run", True))
            self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], left)
            self.guard["map"] = kept
            self.expect(self.tick(), "B", "run")

    def test_a_posting_forgotten_at_one_reading_is_listed_before_the_next(self):
        top_up = [{"id": "g1", "at": T0 + 2 * H, "usd": 400}]
        for first in (True, False):
            self.setUp()
            self.b["credit_usd"] = 110
            self.tick()
            self.read_at(5, 509)
            self.tick(5)
            if first:
                self.b["postings"] = top_up
                self.tick()
            self.read_at(29, 504.2, postings=top_up)
            self.assertAlmostEqual(self.tick(24)["accounts"]["B"]["remaining_usd"], 504.2 if first else 104.2)
        self.saved["B"].update(basis=limits.first(self.policy()["accounts"]["B"]), late=[], last=None)   # a person's word
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 504.2)

    def test_a_low_reading_the_ledger_missed_is_not_forgotten(self):
        for later in (1.1, 1.2):                         # raised under its own date, or by a fourth reading
            self.setUp()
            self.tick()
            self.read_at(1, 890)
            self.tick(1, rows=None)
            self.read_at(1.1, 40)
            self.assertEqual(self.tick(0.1, rows=None)["accounts"]["B"]["state"], "stop")
            self.read_at(later, 880)
            got = self.tick(0.1)
            self.expect(got, "B", "stop", ["stop-floor"])
            self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 40 - 0.1 * 0.2)

    def test_what_was_only_reserved_between_two_readings_comes_back(self):
        self.b["credit_usd"] = 140
        self.tick()
        self.read_at(2, 139.6)
        self.tick(2, read=False)
        self.read_at(26, 134.8)
        self.tick(24, read=False)
        self.assertEqual(len(self.saved["B"]["late"]), 2)
        self.assertAlmostEqual(self.tick(1)["accounts"]["B"]["remaining_usd"], 134.8 - 0.2)   # down all along
        self.read_at(50, 132)
        got = self.tick(23.5)
        self.expect(got, "B", "run")
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 134.8 - 24.5 * 0.2)

    def test_a_posting_the_second_reading_held_is_not_added_after_the_third(self):
        self.tick()
        self.read_at(2, 500)
        self.tick(2, read=False)
        self.read_at(3, 900)
        self.tick(1, read=False)
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 500 - 0.2)
        self.assertEqual(self.saved["B"]["basis"]["since"], T0 + 2 * H)
        self.b["postings"] = [{"id": "g1", "at": T0 + H, "usd": 200}]
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 500 - 0.2)

    def test_a_posting_listed_while_two_readings_wait_counts_once(self):
        self.b["credit_usd"] = 200
        self.tick()
        self.read_at(2, 900)
        self.tick(2.5, rows=None)                        # settled past the second reading, and kept by the ledger alone
        self.read_at(3, 900, postings=[{"id": "g1", "at": T0 + H, "usd": 300}])
        self.tick(0.5, read=False)
        self.assertEqual((self.saved["B"]["basis"]["observed_at"], len(self.saved["B"]["late"])), (T0 + 2 * H, 1))
        self.b["postings"][0]["at"] = T0 + 2.5 * H       # replayed under a date the third reading's stretch holds
        for _ in range(2):
            self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 200 + 300 - 3 * 0.2)

    def test_a_dearer_hour_reaches_every_reading_that_waits(self):
        self.tick()
        self.read_at(2, 200)
        self.tick(2, read=False)
        self.read_at(3, 900, other_usd_per_hour=5)
        got = self.tick(1, read=False)["accounts"]["B"]
        self.assertAlmostEqual(got["remaining_usd"], 200 - 5 - 2 * 0.72)
        self.assertEqual(got["allowance_usd_per_hour"], 5)
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 200 - 5)

    def test_an_unsettled_stretch_defers_the_roll_and_the_lower_figure_counts(self):
        self.tick()
        self.b.update(observed_at=T0 + 2 * H, credit_usd=200)
        got = self.tick(3, read=False)                   # no describe answers: nothing is settled past T0
        self.assertEqual(got["saved"]["B"]["basis"]["observed_at"], T0)
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 200 - 0.2 - 2 * 0.72)
        self.tick()
        self.assertEqual(self.saved["B"]["basis"]["observed_at"], T0 + 2 * H)
        self.setUp()                                     # time no row holds is taken off as the reading rolls past it
        self.tick()
        self.up = {B1: T0}
        self.b.update(observed_at=T0 + 2 * H)
        self.assertAlmostEqual(self.tick(2)["accounts"]["B"]["effective_credit_usd"], 900 - 2 * (0.72 + 0.2))

    def test_the_dates_of_a_reading_that_waits_count_where_the_policy_s_do_not(self):
        for ends, state in ((90 * DAY, "run"), (6 * DAY + 12 * H, "drain")):
            self.setUp()
            self.tick()
            self.odd = {B1: "SUSPENDED"}
            self.read_at(24 * 6, 890, expires_at=T0 + ends)
            self.tick(24 * 6)
            self.b["billing_account_id"] = "000000-111111-333333"
            got = self.tick(25)
            self.assertEqual(got["accounts"]["B"]["credit_observed_at"], T0 + 6 * DAY)
            self.assertEqual("credit-expired" in got["accounts"]["B"]["reasons"], state == "drain")
            self.assertNotIn("credit-overdue", got["accounts"]["B"]["reasons"])
            self.assertEqual(got["accounts"]["B"]["state"], state)

    def test_a_reading_s_dates(self):
        self.tick()
        self.expect(self.tick(24 * 6), "B", "run")
        self.expect(self.tick(24 * 1 + 1), "B", "drain", ["credit-overdue"])
        self.setUp()
        self.b["credit_usd"] = 300                       # inside seven days of peak burn: a day old at most
        self.expect(self.tick(24), "B", "run")
        self.expect(self.tick(1, keep=False), "B", "drain", ["credit-overdue"])
        self.expect(self.tick(pace={"B": 0.3}), "B", "run")
        self.setUp()
        for credit, days, why in ((900, 9, []), (900, 8.9, ["credit-expiring"]), (300, 3, []), (300, 2.9, ["credit-expiring"])):
            self.b.update(credit_usd=credit, expires_at=T0 + days * DAY)
            self.expect(self.tick(keep=False), "B", "drain" if why else "run", why)
        self.b["expires_at"] = T0
        self.expect(self.tick(keep=False), "B", "drain", ["balance-unread", "credit-expired"])

    def test_a_describe_90_seconds_old_stands_and_15_minutes_without_one_drain(self):
        self.tick()
        for age, failed, state, why in ((90, False, "run", []), (91, False, "run", ["vm-unread"]), (1, True, "run", ["vm-unread"]),
                                        (899, False, "run", ["vm-unread"]), (900, True, "drain", ["vm-unread"])):
            self.seen[B1].update(at=self.now - age, failed=failed)
            got = self.tick(read=False, keep=False)
            self.expect(got, "B", state, why)
            self.expect(got, "A", "run")
            self.assertEqual(got["accounts"]["B"]["running_vcpus"], None if why else 0)   # unknown is no number
            self.assertEqual(got["vms"][B1]["up"], bool(why))   # but what is not proved down holds its room
        del self.seen[B1]                                # never described: counted from the first tick that missed it
        for minutes, state in ((0, "run"), (14, "run"), (1, "drain")):
            for w in (A1, B2):
                self.seen[w]["at"] = self.now + minutes * 60
            self.expect(self.tick(minutes / 60, read=False), "B", state, ["vm-unread"])
        got = self.tick(1 / 60)                          # read again, all well: back to normal
        self.expect(got, "B", "run")

    def test_drift_drains_its_account_alone(self):
        for change, why in (({"machine_type": "c4a-standard-16"}, "shape-drift"), ({"spot": False}, "not-spot")):
            self.tick(keep=False)
            self.seen[B1].update(change)
            got = self.tick(read=False, keep=False)
            self.expect(got, "B", "drain", [why])
            self.expect(got, "A", "run")
        self.tick()
        self.prices = {("c4a", "us-east5"): (0.0896, self.now - 3 * H)}   # 0.7168 of compute and 0.0025 of address
        self.expect(self.tick(keep=False), "B", "run")
        self.prices = {("c4a", "us-east5"): (0.0898, self.now)}           # over 0.72 with the address alone
        got = self.tick(keep=False)
        self.expect(got, "B", "drain", ["price-drift"])
        self.assertAlmostEqual(got["accounts"]["B"]["peak_burn_usd_per_hour"], 0.2 + 2 * (8 * 0.0898 + 0.0025))

    def test_a_machine_no_reviewed_rate_covers_has_no_bound(self):
        self.up = {B1: T0}
        for change, own in (({"machine_type": "c4a-highmem-64"}, "c4a-highcpu-8"), ({"spot": False}, "c4a-highcpu-8"), ({"spot": False}, MT)):
            self.setUp()
            self.up = {B1: T0}
            if own != MT:
                self.burst["vms"][1].update(machine_type=own, spot=True, usd_per_hour=0.36)
                self.gcp["roster"][B1] = {"machine_type": own, "usd_per_hour": 0.4}
                guard, self.guard = self.guard, {}
                self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
            got = self.tick()
            self.expect(got, "B", "run")
            self.assertIsNone(limits.refusal(got, A1))
            self.seen[B1].update(change)
            got = self.tick(read=False)
            self.assertIsNone(got["vms"][B1]["usd_per_hour"])
            self.expect(got, "A", "run", ["burn-unbounded"])
            self.assertEqual(got["accounts"]["B"]["state"], "drain")

    def test_a_machine_with_no_bound_still_counts_for_what_it_costs_at_least(self):
        self.tick()
        self.up = {B1: T0}
        self.seen[B1].update(status="RUNNING", machine_type="c4a-standard-32")
        spot = self.tick(read=False, keep=False)["accounts"]["B"]
        self.seen[B1]["spot"] = False
        got = self.tick(read=False, keep=False)["accounts"]["B"]
        self.assertAlmostEqual(got["peak_burn_usd_per_hour"], 0.2 + 5 * 0.72)
        self.assertEqual([got[k] for k in ("drain_usd", "stop_usd")], [spot[k] for k in ("drain_usd", "stop_usd")])
        self.assertIn("burn-unbounded", got["reasons"])
        self.burst["month_ceiling_usd"] = self.tick(read=False, keep=False)["month"]["month_spent_usd"] + 0.05
        self.assertIn("month-ceiling", self.tick(read=False, keep=False)["accounts"]["A"]["reasons"])

    def test_a_vm_configured_on_demand_at_its_own_price_holds_no_peer(self):
        self.burst["vms"][1].update(spot=False, usd_per_hour=0.7)
        self.up = {B1: T0}
        self.tick()
        self.seen[B1]["spot"] = False
        got = self.tick(read=False)
        self.assertEqual(got["vms"][B1]["usd_per_hour"], 0.72)
        self.expect(got, "A", "run")
        self.assertEqual(got["accounts"]["B"]["state"], "drain")

    def test_a_dear_price_stands_until_a_newer_one_reads(self):
        self.tick()
        self.prices = {("c4a", "us-east5"): (0.0898, self.now)}
        self.expect(self.tick(), "B", "drain", ["price-drift"])
        self.expect(self.tick(3.02), "B", "drain", ["price-drift"])   # the row is stale, the price no lower
        dear, self.prices = self.prices, {}
        for _ in range(2):
            self.expect(self.tick(0.1), "B", "drain", ["price-drift"])   # a file that does not read says nothing
        self.prices = dict(dear)
        self.prices["c4a", "us-east5"] = 0.05, self.now
        self.expect(self.tick(), "B", "run")
        self.prices = {}
        self.expect(self.tick(), "B", "run")
        self.prices = dear
        self.expect(self.tick(), "B", "drain", ["price-drift"])
        self.burst["not_offered"] = ["us-east5"]         # no price will ever read there
        self.expect(self.tick(), "B", "run")

    def test_a_dear_price_is_over_once_the_reviewed_rate_covers_it(self):
        for rate, state in ((0.7208, "drain"), (0.7209, "run")):
            self.setUp()
            self.tick()
            self.prices = {("c4a", "us-east5"): (0.0898, self.now)}      # 0.7209 with the address
            self.expect(self.tick(), "B", "drain", ["price-drift"])
            self.prices = {}
            for w in (B1, B2):
                self.gcp["roster"][w]["usd_per_hour"] = rate
            self.expect(self.tick(), "B", state, ["price-drift"] if state == "drain" else [])

    def test_a_rate_reviewed_for_another_size_covers_no_dear_price(self):
        self.tick()
        self.prices = {("c4a", "us-east5"): (0.1122, self.now)}          # 0.90 for eight, 1.80 for sixteen
        self.tick()
        self.prices = {}
        self.burst["vms"][1]["machine_type"] = self.gcp["roster"][B1]["machine_type"] = "c4a-standard-16"
        self.guard["map"]["vms"][B1] = "c4a-standard-16"
        for w, rate in ((B1, 1.5), (B2, 0.95)):
            self.gcp["roster"][w]["usd_per_hour"] = rate
        self.expect(self.tick(), "B", "drain", ["price-drift"])
        self.prices = {("c4a", "us-east5"): (0.05, self.now)}
        self.expect(self.tick(), "B", "run")

    def test_a_review_that_does_not_read_for_a_tick_forgets_no_dear_price(self):
        for lose in (self.gcp, self.gcp["roster"]):
            self.setUp()
            self.tick()
            self.prices = {("c4a", "us-east5"): (0.0898, self.now)}
            self.tick()
            kept = self.gcp
            self.gcp = dict(kept, roster={}) if "accounts" not in lose else None
            self.assertEqual(self.tick()["accounts"]["B"]["state"], "drain")
            self.gcp, self.prices = kept, {}
            self.expect(self.tick(), "B", "drain", ["price-drift"])

    def test_what_reads_while_a_vm_has_no_account_ends_what_was_kept(self):
        self.tick()
        for what in ("describe", "price"):
            if what == "describe":
                self.seen[B1]["at"] = self.now - 91
                self.expect(self.tick(read=False), "B", "run", ["vm-unread"])
            else:
                self.prices = {("c4a", "us-east5"): (0.0898, self.now)}
                self.expect(self.tick(), "B", "drain", ["price-drift"])
                self.prices = {("c4a", "us-east5"): (0.05, self.now)}
            kept, projects = self.guard["map"], self.b["projects"]
            self.guard["map"] = self.b["projects"] = None
            self.tick()
            self.tick(0.5)
            self.guard["map"], self.b["projects"], self.prices = kept, projects, {}
            if what == "describe":
                self.seen[B1]["at"] = self.now - 91
            self.saved["B"]["state"] = "run"             # the kept state is another matter
            for w in (A1, B2):
                self.seen[w]["at"] = self.now
            self.expect(self.tick(read=False), "B", "run", ["vm-unread"] if what == "describe" else [])
            self.tick()

    def test_a_config_that_does_not_read_for_a_tick_forgets_no_vm(self):
        self.tick()
        self.prices = {("c4a", "us-east5"): (0.0898, self.now)}
        self.tick()
        self.prices, repo = {}, self.burst["repo"]
        for lose in ("repo", "map"):                     # no VM is listed, or B's have no account
            kept, projects = self.guard["map"], self.b["projects"]
            if lose == "repo":
                self.burst["repo"] = None
            else:
                self.guard["map"] = self.b["projects"] = None
            got = self.tick()
            self.assertEqual(got["accounts"]["B"]["state"], "drain")
            self.assertIsNone(got["vms"].get(B1, {}).get("account"))
            self.burst["repo"], self.guard["map"], self.b["projects"] = repo, kept, projects
            self.expect(self.tick(), "B", "drain", ["price-drift"])
        self.setUp()
        self.tick()
        del self.seen[B1]
        for minutes, broken, state in ((0, False, "run"), (14, False, "run"), (0.5, True, "run"), (1, False, "drain")):
            self.burst["repo"] = None if broken else repo
            for w in (A1, B2):
                self.seen[w]["at"] = self.now + minutes * 60
            self.assertEqual(self.tick(minutes / 60, read=False)["accounts"]["B"]["state"], state)

    def test_a_vm_that_joins_the_yard_keeps_what_it_cost_before(self):
        self.tick()
        self.rows = [self.row(B1, T0, 10, 300)]
        self.up = {B1: T0}
        self.tick(10)
        self.up = {}
        before = self.tick()["accounts"]["B"]["remaining_usd"]
        self.assertAlmostEqual(before, 900 - 300 - 10 * 0.2)
        del self.gcp["roster"][B1]
        self.gcp["yard"].append(B1)
        self.burst["vms"] = [v for v in self.burst["vms"] if rule.where(v) != B1]
        self.b["yard_usd_per_hour"], guard = 0.16, self.guard
        self.guard = {}
        self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
        got = self.tick()["accounts"]["B"]
        self.assertAlmostEqual(got["remaining_usd"], before - 10 * 0.16)
        self.rows = self.rows + [self.row(B1, T0 + 11 * H, 1, 7)]   # its time as the yard's is the hourly rate alone
        self.assertAlmostEqual(self.tick(5)["accounts"]["B"]["runtime_since_usd"], 300)
        self.assertGreaterEqual(limits._yard(self.policy(), self.saved["B"], self.now)[B1], T0 + 10 * H)
        kept, self.guard["map"] = self.guard["map"], None           # one tick without the map forgets no date
        self.tick()
        self.guard["map"] = kept
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["runtime_since_usd"], 300)

    def test_a_vm_in_the_yard_by_adoption_keeps_what_it_cost_since_the_reading(self):
        self.rows = [self.row(B1, T0, 10, 300)]
        del self.gcp["roster"][B1]
        self.gcp["yard"].append(B1)
        self.burst["vms"] = [v for v in self.burst["vms"] if rule.where(v) != B1]
        self.b["yard_usd_per_hour"], guard = 0.16, self.guard
        self.guard = {}
        self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
        got = self.tick(10)
        self.expect(got, "B", "run")
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 900 - 300 - 10 * 0.36)

    def test_a_vm_that_joins_the_yard_unsettled_holds_no_reading_back(self):
        self.tick()
        self.odd = {B1: "SUSPENDED"}
        self.tick(1)
        del self.gcp["roster"][B1]
        self.gcp["yard"].append(B1)
        self.burst["vms"] = [v for v in self.burst["vms"] if rule.where(v) != B1]
        self.b["yard_usd_per_hour"], guard = 0.16, self.guard
        self.guard = {}
        self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
        self.tick()
        self.read_at(3, 890)
        got = self.tick(3)["accounts"]["B"]
        self.assertFalse(got["credit_deferred"])
        self.assertAlmostEqual(got["effective_credit_usd"], 890)

    def test_a_vm_s_own_undated_price_is_no_live_one(self):
        self.burst["vms"][1].update(spot=True, usd_per_hour=0.9)
        self.expect(self.tick(), "B", "run")
        self.burst["vms"][1]["machine_type"] = self.gcp["roster"][B1]["machine_type"] = "c4a-highcpu-8"   # no table holds it
        self.guard["map"]["vms"][B1] = "c4a-highcpu-8"
        self.seen = {}
        got = self.tick(keep=False)
        self.assertIn("price-drift", got["accounts"]["B"]["reasons"])

    def test_a_bigger_machine_is_bounded_at_its_own_size(self):
        self.rows = [dict(self.row(B1, T0 - 9 * DAY, 10, 334), at=T0)]
        self.tick()
        for shape, usd, why in (("c4a-standard-32", 4 * 0.72, "month-ceiling"), ("c4a-standard-4", 0.72, None),
                                ("c4a-highmem-8", None, "account")):
            self.seen[B1].update(status="RUNNING", machine_type=shape)
            got = self.tick(read=False, keep=False)
            self.assertEqual(got["vms"][B1]["usd_per_hour"], usd)
            refused = limits.refusal(got, A1)
            self.assertEqual(refused and refused[0], why, shape)

    def test_a_rate_past_its_review_needs_a_fresh_live_one(self):
        self.gcp["rates"]["review_by"] = T0 + H
        self.burst["fallback_prices"] = {"us-east5": 0.2}                 # undated: proves nothing, dear or cheap
        self.tick()
        self.expect(self.tick(1, keep=False), "B", "run")
        self.expect(self.tick(0.1, keep=False), "B", "run", ["rate-stale"])
        self.expect(self.tick(0.15, keep=False), "B", "drain", ["rate-stale"])
        self.prices = {("c4a", "us-east5"): (0.05, self.now)}
        self.expect(self.tick(3), "B", "run")
        self.expect(self.tick(0.1), "B", "run", ["rate-stale"])
        self.expect(self.tick(0.15), "B", "drain", ["rate-stale"])
        self.prices = {("c4a", "us-east5"): (0.05, self.now)}
        self.expect(self.tick(), "B", "run")
        for self.prices in ({}, {("c4a", "us-east5"): (0.05, self.now + H)}):   # lost for a tick, hours past the review
            self.expect(self.tick(0.01), "B", "run", ["rate-stale"])

    def test_a_reviewed_zero_stops_though_the_ledger_does_not_read(self):
        self.tick()
        for change in ({"observed_at": T0 + 60}, {}):
            self.b.update(credit_usd=0, **change)
            self.expect(self.tick(0.02, rows=None, keep=False), "B", "stop", ["balance-unread", "month-unread", "stop-floor"])
        self.b.update(credit_usd=900, observed_at=T0)
        self.expect(self.tick(3, rows=None), "B", "drain", ["balance-unread", "month-unread"])   # since the last whole one

    def test_a_reading_is_charged_for_the_vms_while_the_ledger_does_not_read(self):
        self.tick()
        self.up = {B1: T0, B2: T0}
        self.read_at(1, 90)
        got = self.tick(24, rows=None)                   # nothing is known of its hours: every VM at peak
        self.expect(got, "B", "stop", ["balance-unread", "month-unread", "stop-floor"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 90 - 23 * 1.64)
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 90 - 23 * 1.64)
        self.setUp()
        self.tick()
        self.up = {B1: T0}
        self.tick(10)                                    # ten hours of one VM are proved, then more is found owed
        self.b["unresolved_usd"] = 300
        self.assertAlmostEqual(self.tick(1, rows=None)["accounts"]["B"]["remaining_usd"], 900 - 300 - 10 * 0.92 - 1.64)
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 900 - 300 - 11 * 0.92)

    def test_runtime_two_readings_share_is_charged_once_while_the_ledger_does_not_read(self):
        self.b["credit_usd"] = 160
        self.tick()
        self.up = {B1: T0, B2: T0}
        self.tick(23.9)
        self.read_at(24, 160, unresolved_usd=24 * 1.64)  # a daily reading, nothing of the day posted yet
        got = self.tick(0.1, rows=None)
        self.assertEqual(got["accounts"]["B"]["state"], "run")
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 160 - 24 * 1.64 - 0.1 * 1.44)   # six minutes nobody read
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 160 - 24 * 1.64)

    def test_a_reading_entered_while_the_ledger_does_not_read_knows_what_the_older_one_did(self):
        self.tick()
        self.tick(24)                                    # every VM down, and settled
        self.read_at(4, 130)
        got = self.tick(0.01, rows=None)
        self.assertEqual(got["accounts"]["B"]["state"], "run")
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 130 - 20 * 0.2 - 0.01 * 1.64)

    def test_a_reading_one_bad_row_rolls_at_once_knows_what_the_older_one_did(self):
        self.tick()
        self.tick(24)                                    # every VM down, and settled
        self.read_at(4, 130)
        bad = [{"at": T0 + 23 * H, "vm": "gone", "from": T0 + 22.9 * H, "seconds": 60, "usd": 0.01}]
        got = self.tick(0.01, rows=bad)["accounts"]["B"]
        self.assertEqual((got["state"], self.saved["B"]["late"]), ("run", []))
        self.assertAlmostEqual(got["remaining_usd"], 130 - 20 * 0.2 - 0.01 * 1.64)
        self.setUp()                                     # but not what ran before its own date
        self.b["credit_usd"], self.up = 400, {B1: T0, B2: T0}
        self.tick()
        self.tick(144)
        self.read_at(143, 400 - 143 * 1.64)
        got = self.tick(0.01, rows=[dict(bad[0], at=T0 + 143.9 * H, **{"from": T0 + 143.8 * H})])["accounts"]["B"]
        self.assertAlmostEqual(got["remaining_usd"], 400 - 144.01 * 1.64)

    def test_two_readings_entered_in_one_outage_know_what_the_older_one_did(self):
        self.tick()
        self.tick(24)
        self.read_at(4, 130)
        self.tick(0.01, rows=None)
        self.read_at(20, 126.8)
        self.assertAlmostEqual(self.tick(0.01, rows=None)["accounts"]["B"]["remaining_usd"], 126 - 0.02 * 1.64)

    def test_a_reading_that_waits_leaves_the_first_unread_tick_as_it_was(self):
        self.b["credit_usd"] = 140
        self.tick()
        self.tick(23.9)
        self.odd, self.up = {B1: "SUSPENDED"}, {B2: self.now}
        self.read_at(24, 135.2)
        self.tick(0.2)
        left = self.tick(20)["accounts"]["B"]
        self.assertTrue(left["credit_deferred"])
        got = self.tick(0.01, rows=None)["accounts"]["B"]
        self.assertEqual(got["state"], "run")
        self.assertAlmostEqual(got["remaining_usd"], left["remaining_usd"] - 0.01 * 1.64)

    def test_runtime_already_read_counts_though_the_roster_has_shrunk(self):
        self.b["credit_usd"] = 163
        self.tick()
        self.up = {B1: T0, B2: T0}
        self.tick(24)
        self.up, self.odd = {}, {B1: "SUSPENDED"}
        self.rows = [self.row(w, T0, 24, 17.28) for w in (B1, B2)]
        self.tick(0.1)
        self.read_at(24.1, 163)
        self.tick(0.1)
        self.burst["vms"].pop()
        del self.gcp["roster"][B2]
        guard, self.guard = self.guard, {}
        self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
        self.tick(0.1)
        self.read_at(24.35, 163, unresolved_usd=60)
        read = self.tick(0.1, keep=False)["accounts"]["B"]["remaining_usd"]
        got = self.tick(rows=None)["accounts"]["B"]
        self.assertEqual(got["state"], "drain")
        self.assertLessEqual(got["remaining_usd"], read + 1e-9)

    def test_a_machine_of_another_kind_still_counts_for_what_it_costs_at_least(self):
        self.tick()
        self.up = {B1: T0}
        self.seen[B1].update(status="RUNNING", machine_type="c4a-highmem-64")
        got = self.tick(read=False, keep=False)
        self.assertIsNone(got["vms"][B1]["usd_per_hour"])
        self.assertAlmostEqual(got["accounts"]["B"]["peak_burn_usd_per_hour"], 0.2 + 9 * 0.72)
        self.burst["month_ceiling_usd"] = got["month"]["month_spent_usd"] + 0.05
        self.assertIn("month-ceiling", self.tick(read=False, keep=False)["accounts"]["A"]["reasons"])

    def test_a_dear_price_no_file_holds_now_still_sets_the_floors_and_the_month(self):
        self.burst["vms"][0] = vm(FAR)
        self.gcp["roster"][FAR] = self.gcp["roster"].pop(A1)
        self.rows = [dict(self.row(B1, T0 - 9 * DAY, 10, 333.8), at=T0)]
        guard, self.guard = self.guard, {}
        self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
        self.b["credit_usd"], self.up = 110, {B1: T0, B2: T0}
        self.tick()
        self.prices = {("c4a", "us-east5"): (0.2, self.now)}
        read = self.tick()
        self.prices = {}
        lost = self.tick()
        for got in (read, lost):
            self.assertAlmostEqual(got["accounts"]["B"]["stop_usd"], 20.16 + 24 * (0.2 + 2 * 1.6025))
            self.assertEqual(limits.refusal(got, FAR)[0], "month-ceiling")
        rate = self.gcp["roster"].pop(B1)                # the review lost too: no upper bound, but the least it costs
        got = self.tick()
        self.gcp["roster"][B1] = rate
        self.assertIsNone(got["vms"][B1]["usd_per_hour"])
        self.assertAlmostEqual(got["vms"][B1]["least_usd_per_hour"], 1.6025)

    def test_one_bad_row_takes_no_runtime_of_the_other_stretch_away(self):
        self.tick()
        self.up = {B1: T0}
        self.read_at(4, 890)
        self.tick(4)
        self.odd = {B2: "SUSPENDED"}
        self.read_at(8, 885)
        good = self.tick(4, keep=False)["accounts"]["B"]["remaining_usd"]
        bad = [{"at": T0 + 7 * H, "vm": "gone", "from": T0 + 6 * H, "seconds": H, "usd": 0.1}]
        got = self.tick(rows=bad)["accounts"]["B"]
        self.assertIn("balance-unread", got["reasons"])
        self.assertLessEqual(got["remaining_usd"], good + 1e-9)

    def test_a_ledger_that_does_not_read_holds_both_then_drains(self):
        self.tick()
        got = self.tick(0.2, rows=None)
        for x in "AB":
            self.expect(got, x, "run", ["balance-unread", "month-unread"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 900 - 0.2 * 1.64)   # the last one, less peak burn
        got = self.tick(0.25, rows=None)
        self.expect(got, "B", "drain", ["balance-unread", "month-unread"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 900 - 0.45 * 1.64)
        self.b["credit_usd"] = 100
        self.expect(self.tick(0.01, rows=None), "B", "drain", ["balance-unread", "month-unread"])

    def test_a_drain_stands_until_nothing_is_wrong(self):
        self.b["credit_usd"] = 50
        self.tick()
        self.b.update(credit_usd=900, observed_at=T0 + H, postings=[{"id": "g1", "at": T0 + 1, "usd": 850}])
        self.gcp["freeze_starts"] = True
        self.expect(self.tick(1), "B", "stop", ["freeze", "state-kept"])
        self.gcp["freeze_starts"] = False
        self.expect(self.tick(), "B", "run")

    def test_figures_that_may_be_the_other_account_s_replace_nothing(self):
        self.tick()
        before = json.loads(json.dumps(self.saved))
        ids = self.a["billing_account_id"], self.b["billing_account_id"]
        self.b["billing_account_id"], self.a["billing_account_id"] = ids
        self.b.update(credit_usd=1, other_usd_per_hour=9)
        got = self.tick(24 * 7)
        self.expect(got, "B", "run", ["floors-kept", "freeze"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 900 - 24 * 7 * 0.2)
        self.assertIsNone(got["accounts"]["B"]["reviewed_credit_usd"])
        ran = {k: self.saved["B"]["basis"][k] for k in ("run_usd", "run_at")}   # the time alone goes on
        before["B"]["basis"].update(ran)
        self.assertEqual({k: self.saved["B"][k] for k in ("basis", "floors")}, {k: before["B"][k] for k in ("basis", "floors")})
        self.expect(self.tick(1), "B", "drain", ["credit-overdue", "floors-kept", "freeze"])   # on its own basis's date
        self.b["billing_account_id"], self.a["billing_account_id"] = reversed(ids)
        self.saved, self.guard["map"] = before, None
        self.b["observed_at"] = self.now
        self.assertEqual(self.tick()["accounts"]["B"]["credit_observed_at"], T0)

    def test_a_vm_with_no_reviewed_rate_never_lowers_the_floors(self):
        self.tick()
        rate = self.gcp["roster"].pop(B2)
        got = self.tick(keep=False)
        self.expect(got, "B", "run", ["floors-kept", "freeze"])
        self.assertAlmostEqual(got["accounts"]["B"]["drain_usd"], 98.88)
        self.gcp["roster"][B2] = dict(rate, usd_per_hour=0)
        self.assertAlmostEqual(self.tick(keep=False)["accounts"]["B"]["drain_usd"], 98.88)
        self.gcp["roster"][B2] = rate
        self.burst["repo"] = None                        # a burst.json that does not read may list one the roster lacks
        got = self.tick(keep=False)
        self.expect(got, "B", "run", ["floors-kept", "freeze", "month-unread"])
        self.assertIsNone(got["accounts"]["B"]["running_vcpus"])
        self.burst["repo"] = "regatta"
        self.burst["vms"].append(vm(YARD))               # but the recorded yard's cost is its own rate
        got = self.tick(keep=False)
        self.expect(got, "A", "run", ["freeze"])
        self.assertNotIn(YARD, got["vms"])
        self.burst["vms"].pop()
        self.a["yard_usd_per_hour"] = 0                  # its project bills to A, and nothing would count it
        got = self.tick(keep=False)
        self.expect(got, "A", "run", ["yard-unpaid"])
        self.expect(got, "B", "run")
        self.gcp["yard"] = ["example-yy/us-east5-a/yard"]   # a project neither account lists: one of them pays
        self.guard["map"]["yard"] = list(self.gcp["yard"])
        for x in "AB":
            self.expect(self.tick(keep=False), x, "run", ["yard-unpaid"])
        self.b["yard_usd_per_hour"] = 0.16
        self.expect(self.tick(keep=False), "A", "run")

    def test_the_recorded_yard_in_the_burst_config_only_holds(self):
        self.tick()
        self.burst["vms"].append(vm(YARD))
        self.up = {YARD: T0}
        self.rows = [self.row(YARD, T0, 1, 0.5)]
        for hours in (1, 1):
            got = self.tick(hours)
            self.expect(got, "A", "run", ["freeze"])
        self.assertAlmostEqual(got["accounts"]["A"]["remaining_usd"], 900 - 2 * 0.36)   # its hourly rate alone
        self.saved = self.track = None                   # at adoption too, whatever it ran before
        got = self.tick()
        self.expect(got, "A", "run", ["freeze"])
        self.assertAlmostEqual(got["accounts"]["A"]["remaining_usd"], 900 - 2 * 0.36)

    def test_the_monthly_ceiling_before_and_after_the_cutover(self):
        self.rows = [dict(self.row(B1, T0 - 9 * DAY, 10, 334.7), at=T0)]
        self.tick()
        for spent, state, why in ((334.7, "run", []), (334.99, "drain", ["month-ceiling"]), (335.0, "drain", ["month-ceiling"])):
            self.rows[0]["usd"], self.up = spent, {B1: T0}
            self.saved = self.track = None
            got = self.tick(keep=False)                  # 15 of disks, and 0.12 to drain the one that is up
            for x in "AB":
                self.expect(got, x, state, why)
            self.assertAlmostEqual(got["month"]["month_spent_usd"], spent + 15)
            self.assertEqual((got["month"]["enforced"], got["month"]["exceeded"]), (True, spent == 335.0))
        self.gcp["cutover"] = self.guard["cutover"] = True
        got = self.tick(keep=False)
        self.expect(got, "B", "run")
        self.assertEqual((got["month"]["enforced"], got["month"]["exceeded"]), (False, True))
        self.assertIsNone(limits.refusal(got, B2))

    def test_a_start_counts_those_on_their_way(self):
        self.rows = [dict(self.row(B1, T0 - 9 * DAY, 10, 334.7), at=T0)]
        got = self.tick()                                # 0.30 left: one VM's 20 minutes cost 0.24
        self.assertIsNone(limits.refusal(got, B1))
        self.assertEqual(limits.refusal(got, A1, [B1])[0], "month-ceiling")
        self.asked = {B1}                                # asked for and still read down
        got = self.tick()
        self.assertEqual(limits.refusal(got, A1)[0], "month-ceiling")
        self.assertIsNone(limits.refusal(got, B1))       # it is counted already
        self.assertEqual(got["accounts"]["B"]["running_vcpus"], 8)
        self.assertIsInstance(got["accounts"]["B"]["running_vcpus"], int)
        self.rows, self.track, self.asked = [], None, ()
        self.b["vcpu_cap"] = 16
        got = self.tick()
        self.assertIsNone(limits.refusal(got, B1, [B2]))
        got["accounts"]["B"]["allowed_vcpus"] = 15
        self.assertEqual(limits.refusal(got, B1, [B2])[0], "capacity")
        got["accounts"]["B"]["allowed_vcpus"] = None     # a cap that does not read is no room without end
        self.assertEqual(limits.refusal(got, B1)[0], "capacity")
        got["accounts"]["B"]["allowed_vcpus"] = 96
        got["vms"][B1]["vcpus"] = 25                     # the region has its own cap
        self.assertEqual(limits.refusal(got, B1)[0], "capacity")
        got["accounts"]["A"]["usable_usd"] = (0.72 + 0.36) / 3 - 0.001
        self.assertEqual(limits.refusal(got, A1)[0], "usable")
        self.assertEqual(limits.refusal(got, YARD)[0], "unmapped")

    def test_a_vm_nothing_bounds_holds_both(self):
        self.tick()
        stray = "example-pz/us-east5-a/fast-9"
        self.burst["vms"].append(vm(stray))
        self.up = {stray: T0}
        got = self.tick()
        for x in "AB":
            self.assertTrue({"burn-unbounded", "freeze"} <= set(got["accounts"][x]["reasons"]))
        self.assertEqual(limits.refusal(got, stray)[0], "unmapped")
        self.up[B1] = T0                                 # nor does it hide what the known ones cost to drain
        self.rows = [dict(self.row(B1, T0 - 9 * DAY, 10, 329.95), at=T0)]   # 20 of disks now
        self.track = None
        got = self.tick(keep=False)
        for x in "AB":
            self.assertIn("month-ceiling", got["accounts"][x]["reasons"])

    def test_net_notices_are_optional(self):
        self.assertFalse(self.tick()["net_configured"])
        ok = {"at": self.now, "usd": 0, "tripped": False, "rejected": False, "pull_failed": False}
        for change, state, why in (({}, "run", []), ({"pull_failed": True}, "run", ["net-pull"]), ({"rejected": True}, "drain", ["net-rejected"]),
                                   ({"at": self.now - DAY + 1}, "run", []), ({"at": self.now - DAY}, "drain", ["net-uncovered"]),
                                   ({"at": self.now + 300}, "run", []), ({"at": self.now + 301}, "drain", ["net-uncovered"]), ({"usd": None}, "drain", ["net-uncovered"]),
                                   ({"tripped": True}, "stop", ["net-trip"]), ({"usd": 0.01}, "stop", ["net-trip"])):
            self.net = {"A": ok, "B": dict(ok, **change)}
            got = self.tick(keep=False)
            self.expect(got, "B", state, why)
            self.expect(got, "A", "run")
        for self.net in ({"A": ok}, {}, "torn"):
            self.expect(self.tick(keep=False), "B", "drain", ["net-uncovered"])

    def test_a_saved_entry_that_does_not_read_drains_and_is_kept_as_it_was(self):
        self.tick()
        good = self.saved
        for torn in ({}, None, dict(good["B"], state="ok"), dict(good["B"], basis={}), dict(good["B"], last={"at": 1}),
                     dict(good["B"], late=None), dict(good["B"], late=[7]), dict(good["B"], basis=dict(good["B"]["basis"], postings=[1, "a"])),
                     dict(good["B"], basis=dict(good["B"]["basis"], postings=[["x"]]))):
            self.saved = dict(good, B=torn)
            got = self.tick(keep=False)
            self.expect(got, "B", "drain", ["saved-unread"])
            self.expect(got, "A", "run")
            self.assertEqual(got["saved"]["B"], torn or {})
        del self.saved["B"]
        self.expect(self.tick(keep=False), "B", "drain", ["saved-unread"])
        self.saved = "torn"
        got = self.tick(keep=False)
        self.assertEqual((got["saved"], got["accounts"]["A"]["state"]), ("torn", "drain"))

    def test_the_two_older_amounts_only_warn(self):
        self.rows = [dict(self.row(B1, T0 - 9 * DAY, 10, 170), at=T0)]
        self.gcp["warn_month_usd"], self.b["warn_month_usd"] = 100, 180
        got = self.tick()
        self.expect(got, "B", "run")
        self.assertEqual(got["legacy_bridge"], {"month_spent_usd": 185, "ceiling_usd": 100, "enforced": False, "exceeded": True})
        self.assertEqual(got["accounts"]["B"]["legacy_warning"], {"month_spent_usd": 180, "ceiling_usd": 180, "enforced": False, "exceeded": True})
        self.assertNotIn("legacy_warning", got["accounts"]["A"])
        self.b["warn_month_usd"] = 0
        self.expect(self.tick(keep=False), "B", "drain", ["warn-amount"])
        self.b["warn_month_usd"], self.gcp["warn_month_usd"] = 180, "100"
        self.assertEqual(self.tick(keep=False)["reasons"], ["policy-flag"])

    def test_the_dated_prices_keep_their_time_and_drop_what_has_none(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "prices.tsv")
            line = "c4a\t%s\t0.01\t0.002\t%s\t%s\n"
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("".join(line % x for x in (("r-1", "0.018", "2027-01-12T00:00:00Z"), ("r-2", "nan", "2027-01-12T00:00:00Z"),
                                                    ("r-3", "0", "2027-01-12T00:00:00Z"), ("r-4", "0.018", "soon")))
                         + "c4a\tr-5\t0.01\t0.002\t0.018\n")
            self.assertEqual(nodes.load_dated_prices(path), {("c4a", "r-1"): (0.018, T0)})
            self.assertEqual(nodes.load_prices(path)[("c4a", "r-5")], 0.018)
            self.assertEqual(nodes.load_dated_prices(path + ".none"), {})

    def test_a_vm_that_joins_while_the_ledger_does_not_read_is_reserved_back_to_each_reading(self):
        bad = [{"at": T0 + 13 * H + 60, "vm": "gone", "from": T0 + 13 * H, "seconds": 60, "usd": 0.01}]
        for newer in (True, False):
            left = []
            for rows in ([], bad, None):
                self.setUp()
                late, rate, guard = self.burst["vms"].pop(), self.gcp["roster"].pop(B2), self.guard
                self.guard = {}
                self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
                self.b["credit_usd"] = 138
                self.tick()
                self.up = {B1: T0}
                self.tick(24)
                self.burst["vms"].append(late)
                self.gcp["roster"][B2], self.guard = rate, {}
                self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))
                self.up[B2] = self.now
                if newer:
                    self.read_at(12, 126)
                left.append(self.tick(0.05, rows=rows)["accounts"]["B"]["remaining_usd"])
                if rows is not None:
                    continue
                self.assertAlmostEqual(self.tick(0.05, rows=None)["accounts"]["B"]["remaining_usd"], left[-1] - 0.05 * 1.64)   # once
            for unread in left[1:]:
                self.assertAlmostEqual(unread, left[0])

    def test_a_vm_counts_as_reviewed_once_it_has_a_rate(self):
        self.gcp["roster"][B1]["usd_per_hour"] = 0
        self.tick()
        self.assertNotIn("reviewed " + B1, self.saved["B"]["since"])
        self.gcp["roster"][B1]["usd_per_hour"] = 0.72
        self.tick(0.1)
        self.assertIn("reviewed " + B1, self.saved["B"]["since"])

    def test_a_reading_entered_beside_one_bad_row_is_split_by_what_reads_after_it(self):
        self.b["credit_usd"] = 130
        self.tick()
        self.up = {B1: T0, B2: T0}
        self.tick(12)
        self.up, self.rows = {}, [self.row(w, T0, 12, 8.64) for w in (B1, B2)]
        self.tick(0.01)
        self.tick(11.99)
        self.read_at(12.1, 130, unresolved_usd=12.1 * 0.2 + 17.28)
        bad = [{"at": T0 + 6 * H + 60, "vm": "gone", "from": T0 + 6 * H, "seconds": 60, "usd": 0.01}]
        read = self.tick(0.02, keep=False)["accounts"]["B"]["remaining_usd"]
        got = self.tick(rows=self.rows + bad)["accounts"]["B"]
        self.assertEqual((got["state"], got["reasons"]), ("run", ["balance-unread"]))
        self.assertTrue(read - 0.05 < got["remaining_usd"] <= read + 1e-9)

    def test_a_top_up_still_covers_an_unpaid_cost_once_the_reading_that_held_it_is_rolled(self):
        self.b["credit_usd"] = 200
        self.tick()
        self.tick(0.5)
        self.odd = {B1: "SUSPENDED"}
        self.tick(1.8)
        self.odd[B2] = "SUSPENDED"
        self.read_at(2, 900, unresolved_usd=150)
        self.tick(0.2)
        self.read_at(3, 1600, unresolved_usd=150, postings=[{"id": "g1", "at": T0 + 2.5 * H, "usd": 700}])
        self.expect(self.tick(0.5), "B", "run")
        del self.odd[B1]                                 # settled past the second reading, not past the third
        got = self.tick(0.1)
        self.expect(got, "B", "run")
        self.assertEqual((self.saved["B"]["basis"]["observed_at"], len(self.saved["B"]["late"])), (T0 + 2 * H, 1))
        self.assertGreater(got["accounts"]["B"]["remaining_usd"], 190)
        self.odd = {}
        self.assertGreater(self.tick()["accounts"]["B"]["remaining_usd"], 740)

    def test_with_no_floors_ever_good_an_unread_balance_is_no_amount(self):
        self.gcp["roster"][B1]["usd_per_hour"] = 0
        self.tick()
        got = self.tick(5, rows=None)["accounts"]["B"]
        self.assertEqual(got["state"], "drain")
        self.assertIsNone(got["remaining_usd"])

    def test_a_positive_net_alone_reads_as_tripped(self):
        ok = {"at": self.now, "usd": 0, "tripped": False, "rejected": False, "pull_failed": False}
        for change, tripped in (({}, False), ({"usd": 5}, True), ({"usd": None, "tripped": True}, True)):
            self.net = {"A": ok, "B": dict(ok, **change)}
            self.assertIs(self.tick(keep=False)["accounts"]["B"]["tripped"], tripped)

    def test_a_kept_dear_price_goes_by_the_size_the_vm_runs_as(self):
        self.tick()
        for read, now, usd in ((MT, "c4a-standard-32", 6.4025), ("c4a-standard-32", MT, 1.6025)):
            self.setUp()
            self.tick()
            self.prices = {("c4a", "us-east5"): (0.2, self.now)}
            self.seen[B1]["machine_type"] = read
            self.tick(read=False)
            self.seen[B1]["machine_type"], self.prices = now, {}
            self.assertAlmostEqual(self.tick(read=False)["vms"][B1]["least_usd_per_hour"], usd)

    def test_a_lowered_hourly_rate_counts_from_when_it_is_first_read(self):
        self.gcp["yard"], self.guard = [], {}
        self.guard = {"map": json.loads(json.dumps(self.policy()["map"]))}
        self.b.update(yard_usd_per_hour=0.44, credit_usd=900)
        self.tick()
        self.b.update(observed_at=T0 + H, credit_usd=880, yard_usd_per_hour=0.16)
        self.assertAlmostEqual(self.tick(25)["accounts"]["B"]["remaining_usd"], 880 - 24 * 0.64)   # 0.64 an hour until now
        self.assertAlmostEqual(self.tick(2)["accounts"]["B"]["remaining_usd"], 880 - 24 * 0.64 - 2 * 0.36)
        self.b.update(observed_at=T0 + 10 * H, credit_usd=870)   # taken before the change too, and entered after it
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 870 - 15 * 0.64 - 2 * 0.36)
        self.b.update(observed_at=T0 + 26 * H, credit_usd=850)   # one taken after it owes nothing of the old rate
        self.assertAlmostEqual(self.tick()["accounts"]["B"]["remaining_usd"], 850 - 0.36)
        self.assertAlmostEqual(self.tick(1)["accounts"]["B"]["remaining_usd"], 850 - 2 * 0.36)

    def test_what_no_account_owns_holds_both_and_drains_neither(self):
        self.tick()
        stray = "example-pz/us-east5-a/fast-9"
        self.burst["vms"].append(vm(stray))
        self.up = {stray: T0}
        for hours in (0.1, 0.4, 5):
            got = self.tick(hours)
            for x in "AB":
                self.assertEqual((got["accounts"][x]["state"], got["accounts"][x]["hold"]), ("run", True))
                self.assertIn("balance-unread", got["accounts"][x]["reasons"])
        self.burst["vms"].pop()
        self.rows, self.up = [self.row(stray, T0, 5, 3.6)], {}
        got = self.tick(1)                               # its row stays, and names no account either
        self.expect(got, "B", "run", ["balance-unread"])
        self.assertAlmostEqual(got["accounts"]["B"]["remaining_usd"], 900 - 6.5 * 1.64)   # and F goes on falling at peak
        self.saved["B"]["last"]["usd"] = 98
        self.expect(self.tick(0.1), "B", "drain", ["balance-unread", "drain-floor"])
        self.setUp()
        self.tick()
        self.tick(0.1, rows=None)                        # a ledger that does not read still drains
        self.assertEqual(self.tick(0.3, rows=None)["accounts"]["B"]["state"], "drain")

    def test_a_vm_listed_after_its_review_is_reserved_back_while_the_ledger_does_not_read(self):
        for again in (False, True):                      # listed for the first time, or let go and listed again
            left = []
            for rows in ([], None):
                self.setUp()
                self.b["credit_usd"] = 200
                if again:
                    self.tick()
                late = self.burst["vms"].pop()
                self.tick(0.02 if again else 0)
                self.tick(23)
                self.burst["vms"].append(late)
                self.up = {B2: T0 + 90}
                left.append(self.tick(0.05, rows=rows)["accounts"]["B"]["remaining_usd"])
            self.assertLessEqual(left[1], left[0] + 1e-9)
            self.assertAlmostEqual(self.tick(0.05, rows=None)["accounts"]["B"]["remaining_usd"], left[1] - 0.05 * 1.64)   # once

    def test_a_vm_that_is_gone_is_no_on_demand_one(self):
        self.tick()
        self.seen[B1].update(status="ABSENT", spot=False)
        self.expect(self.tick(read=False), "B", "run")

    def test_nothing_left_stops_with_no_floors_ever_good(self):
        self.gcp["roster"][B1]["usd_per_hour"] = 0
        for credit, state in ((0, "stop"), (0.01, "drain")):
            self.b["credit_usd"], self.saved = credit, None
            b = self.tick()["accounts"]["B"]
            self.assertEqual((b["state"], "stop-floor" in b["reasons"]), (state, state == "stop"))

    def test_an_unread_ledger_is_named_once_for_every_reading_that_waits(self):
        self.tick()
        for hours in (1, 2):
            self.b.update(observed_at=self.now + H - 60, credit_usd=890)
            got = self.tick(1, rows=None)
        text = dict(got["accounts"]["B"]["why"])["balance-unread"]
        self.assertEqual((len(self.saved["B"]["late"]), text.count("ledger-unread")), (2, 1))

    def stray(self):
        """A machine that ran for a minute and that no account owns: its row stays in the window."""
        self.rows = [self.row("example-pz/us-east5-a/fast-9", T0, 1 / 60, 0.01)]

    def test_a_tick_without_evidence_beside_what_no_account_owns_only_holds(self):
        for past in (False, True):                       # the ledger, or the prices once the rates are past their date
            self.setUp()
            if past:
                self.gcp["rates"]["review_by"] = T0
            self.stray()
            for hours in (0.1, 5):
                self.prices = {("c4a", "us-east5"): (0.05, self.now + hours * H)}
                self.expect(self.tick(hours), "B", "run", ["balance-unread"])
            fresh, self.prices = self.prices, {} if past else self.prices
            self.expect(self.tick(0.01, **({} if past else {"rows": None})), "B", "run", ["balance-unread", "rate-stale" if past else "month-unread"])
            self.prices = fresh
            self.expect(self.tick(0.01), "B", "run", ["balance-unread"])
            if past:
                self.prices = {}
            for hours in (0.01, 0.3):                    # and it drains where the evidence stays away
                got = self.tick(hours, **({} if past else {"rows": None}))
            self.assertEqual(got["accounts"]["B"]["state"], "drain")

    def test_other_missing_evidence_beside_what_no_account_owns_drains(self):
        self.tick()
        self.stray()
        self.up = {B2: T0 + 60}
        self.track["vms"][B2]["rate"] = self.gcp["roster"][B2]["usd_per_hour"] = None
        with unittest.mock.patch.object(limits, "_floors", lambda *a: self.saved["B"]["floors"]):
            for hours in (0.1, 0.4):
                got = self.tick(hours)["accounts"]["B"]
        self.assertIn("rate-missing", dict(got["why"])["balance-unread"])
        self.assertIn("balance", self.saved["B"]["since"])

    def test_what_left_while_no_amount_reads_is_charged_until_then(self):
        def fewer():
            self.burst["vms"].pop()
            del self.gcp["roster"][B2], self.up[B2]
            guard, self.guard = self.guard, {}
            self.guard = dict(guard, map=json.loads(json.dumps(self.policy()["map"])))

        def cheaper():
            for w in (B1, B2):
                self.gcp["roster"][w]["usd_per_hour"] = 0.5
        for change in (fewer, cheaper):
            for held in (True, False):                   # a tick that read nothing before the change, or none
                self.setUp()
                self.b["credit_usd"] = 300
                self.tick()
                self.up = {B1: T0, B2: T0}
                if held:
                    self.assertAlmostEqual(self.tick(50, rows=None)["accounts"]["B"]["remaining_usd"], 300 - 50 * 1.64)
                change()
                b = self.tick(50 if held else 100, rows=None)["accounts"]["B"]
                self.assertAlmostEqual(b["remaining_usd"], 300 - 100 * 1.64)
                self.assertLess(b["peak_burn_usd_per_hour"], 1.64)   # the floors fall at once
                self.assertGreater(self.tick(0.01)["accounts"]["B"]["remaining_usd"], 300 - 101 * 1.64)
                self.assertLess(self.saved["B"]["peak"]["hourly"], 1.64)   # and so does the burn, once an amount reads

    def test_a_roll_charges_the_old_hourly_rate_up_to_the_change(self):
        self.tick()
        self.b.update(observed_at=T0 + H, credit_usd=880, other_usd_per_hour=0.15)
        self.tick(25)
        self.b.update(observed_at=T0 + 30 * H, credit_usd=900)   # over the estimate, which counts
        self.assertAlmostEqual(self.tick(6)["accounts"]["B"]["remaining_usd"], 880 - 24 * 0.2 - 6 * 0.15)

    def test_nothing_left_stops_though_no_floors_and_no_ledger_ever_read(self):
        self.gcp["roster"][B1]["usd_per_hour"] = 0
        for credit, state, left in ((0, "stop", 0), (0.01, "drain", None)):
            self.b["credit_usd"], self.saved = credit, None
            b = self.tick(rows=None)["accounts"]["B"]
            self.assertEqual((b["state"], b["remaining_usd"]), (state, left))


if __name__ == "__main__":
    unittest.main(verbosity=2)

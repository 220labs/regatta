#!/usr/bin/env python3
"""lighthouse's lib/burst_policy.py: legacy, guarded and fault results, the account map against the recorded one, the
yard's exclusion, capacity, and one account's bad figure beside a healthy peer. Made-up accounts, projects and VMs.
    python3 modules/lighthouse/tests/burst_policy_test.py"""
import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import burst  # noqa: E402
import burst_policy as policy  # noqa: E402

NOW = 1_800_000_000.0
DAY = 86400
YARD = "example-pa/us-east5-a/yard"
TWICE = policy.load('{"k": 1, "k": 2}')["k"]
A1, B1, B2 = "example-pa/us-east5-a/fast-1", "example-pb/us-east5-b/fast-2", "example-pc/us-east5-b/fast-3"


def vm(name, where, **kw):
    project, zone, instance = where.split("/")
    return dict({"name": name, "alias": name, "project": project, "zone": zone, "instance": instance,
                 "runner_prefix": name, "machine_type": "c4a-standard-8", "disk_gb": 50}, **kw)


def account(n, projects, **kw):
    return dict({"billing_account_id": "000000-111111-22222%d" % n, "budget_id": "budget-%d" % n, "projects": projects,
                 "credit_usd": 100, "observed_at": NOW - DAY, "expires_at": NOW + 90 * DAY, "unresolved_usd": 0,
                 "postings": [], "yard_usd_per_hour": 0, "other_usd_per_hour": 0.2, "idle_usd_per_hour": 0.12,
                 "vcpu_cap": 96}, **kw)


def twice(first, last):
    return policy.load('{"k": %s, "k": %s}' % (json.dumps(first), json.dumps(last)))["k"]


class Policy(unittest.TestCase):
    def setUp(self):
        self.burst = {"repo": "regatta", "github_repo": "acme/widgets", "month_ceiling_usd": 350, "spend_guard": True,
                      "gcloud_configuration": "burst", "runner_labels": "labels.json",
                      "vms": [vm("a1", A1), vm("b1", B1), vm("b2", B2)]}
        rate = {"machine_type": "c4a-standard-8", "usd_per_hour": 0.12}
        self.gcp = {"accounts": {"A": account(1, ["example-pa"], yard_usd_per_hour=0.16, vcpu_cap=24),
                                 "B": account(2, ["example-pb", "example-pc"])},
                    "yard": [YARD], "roster": {w: dict(rate) for w in (A1, B1, B2)},
                    "rates": {"observed_at": NOW - DAY, "review_by": NOW + 7 * DAY}}
        self.arm = {"armed": True, "at": NOW - DAY, "guard": {"map": json.loads(json.dumps(self.read(arm=None)["map"]))}}

    def read(self, **kw):
        arm = kw.pop("arm") if "arm" in kw else self.arm
        return policy.read(self.burst, {"accounts": {}, "gcp": self.gcp}, NOW, arm=arm, **kw)

    def codes(self, got):
        return {c for c, _ in got["why"]}, {a: {c for c, _ in got["accounts"][a]["faults"]} for a in "AB"}

    def expect(self, got, why=(), a=(), b=()):
        self.assertEqual(self.codes(got), (set(why), {"A": set(a), "B": set(b)}))
        self.assertEqual((got["mode"], got["freeze"]), ("fault", True) if why else ("guarded", False))

    def test_no_marker_is_legacy_and_touches_nothing(self):
        del self.burst["spend_guard"]
        before = copy.deepcopy((self.burst, self.gcp))
        today = {"armed": True, "at": NOW - DAY}
        for budgets in (None, {"accounts": {}}, {"gcp": self.gcp}, {"gcp": "torn"}):
            self.assertEqual(policy.read(self.burst, budgets, NOW, arm=today, state={"draining": {}}), {"mode": "legacy"})
        self.assertEqual((self.burst, self.gcp), before)
        self.assertIsNone(burst.config(self.burst)[1])

    def test_any_marker_left_behind_is_a_fault_never_legacy(self):
        del self.burst["spend_guard"]
        self.expect(self.read(), ["key-missing"])
        got = self.read(arm={"armed": True}, state={"guard": None})
        self.expect(got, ["key-missing", "map-unread"])   # it was adopted: a lost record is no first adoption
        self.burst["spend_guard"] = True
        self.expect(self.read(arm={"armed": True}), ["map-unverified"])
        for arm, state in (({"guard": None}, None), ({"guard": []}, None), ({}, {"guard": {}})):
            self.expect(self.read(arm=arm, state=state), ["map-unread"])
        self.burst["spend_guard"] = "yes"
        self.expect(self.read(), ["key-missing"])

    def test_whole_policy(self):
        got = self.read()
        self.expect(got)
        self.assertEqual((got["vms"], got["drain"], got["unnamed"], got["yard"]), ({"a1": "A", "b1": "B", "b2": "B"}, {}, [], []))
        self.assertEqual((got["accounts"]["B"]["vcpus"], got["accounts"]["A"]["yard_usd_per_hour"]), (16, 0.16))
        self.assertEqual(got["accounts"]["A"]["roster"], {A1: {"machine_type": "c4a-standard-8", "vcpus": 8, "usd_per_hour": 0.12}})
        self.gcp["accounts"]["A"]["postings"] = [{"id": "g1", "at": NOW - 5, "usd": 10}]
        self.expect(self.read())
        self.assertEqual(self.read()["accounts"]["A"]["postings"], [{"id": "g1", "at": NOW - 5, "usd": 10.0}])
        self.gcp["accounts"]["A"].update(credit_usd=0, expires_at=None)   # a verified zero is a figure
        self.expect(self.read())
        self.gcp["freeze_starts"] = True
        self.assertEqual((self.read()["mode"], self.read()["freeze"]), ("guarded", True))

    def test_absent_policy_drains_what_the_record_names(self):
        got = policy.read(self.burst, None, NOW, arm=self.arm)
        self.assertIn("policy-absent", self.codes(got)[0])
        self.assertEqual((got["vms"], got["drain"]), ({}, {"a1": "A", "b1": "B", "b2": "B"}))
        text = json.dumps({"gcp": self.gcp})   # there and unread is not absent: the yard it listed is lost
        for torn in (policy.load(text[:-1] + ", " + text[1:]), {"gcp": "torn"}, {"gcp": None}, [], text[:-1]):
            got = policy.read(self.burst, torn, NOW, arm=self.arm)
            self.assertIn("policy-absent", self.codes(got)[0])
            self.assertEqual((got["vms"], got["drain"], got["unnamed"]), ({}, {}, ["a1", "b1", "b2"]), torn)
        got = policy.read(self.burst, None, NOW, arm={"armed": True})
        self.assertEqual((got["vms"], got["drain"], got["unnamed"]), ({}, {}, ["a1", "b1", "b2"]))

    def test_a_key_given_twice_is_no_reading(self):
        text = json.dumps({"gcp": self.gcp}).replace('"credit_usd": 100', '"credit_usd": 100, "credit_usd": 900', 1)
        self.expect(policy.read(self.burst, policy.load(text), NOW, arm=self.arm), a=["amount"])
        text = json.dumps({"gcp": self.gcp}).replace('"accounts": {', '"accounts": {"B": {}, ', 1)
        self.assertIn("account-identity", self.codes(policy.read(self.burst, policy.load(text), NOW, arm=self.arm))[0])
        self.burst["vms"][0]["project"] = TWICE
        self.assertIn("a key given twice", dict(self.read()["why"])["burst-config"])

    def test_ambiguous_identity_freezes_both_and_drains_the_unmapped_alone(self):
        self.gcp["accounts"]["A"]["projects"].append("example-pb")
        got = self.read()
        self.assertTrue({"project-twice", "vm-unmapped"} <= self.codes(got)[0] and got["freeze"])
        self.assertEqual((got["vms"], got["drain"]), ({"a1": "A", "b2": "B"}, {"b1": "B"}))
        self.gcp["accounts"]["A"].update(projects=["example-pa"], billing_account_id="000000-111111-222222")
        self.assertEqual(self.read()["vms"], {})   # one billing account under both: neither identity stands
        self.gcp["accounts"]["A"].update(billing_account_id="torn", projects=["example-pa", "example-pc"])
        self.assertEqual((self.read()["vms"], self.read()["drain"]), ({"b1": "B"}, {"a1": "A", "b2": "B"}))
        self.expect(self.read(), ["account-identity", "project-twice", "vm-unmapped", "roster-unmapped"])

    def test_a_project_under_the_wrong_account_charges_neither(self):
        for w in (B1, B2):
            self.gcp["roster"][w]["machine_type"] = "c4a-standard-16"
        self.burst["vms"][2].update(spot=False, usd_per_hour=0.4)
        self.gcp["accounts"]["A"]["projects"] += self.gcp["accounts"]["B"].pop("projects")
        self.gcp["accounts"]["B"]["projects"] = []
        got = self.read()
        self.expect(got, ["project-moved", "map-changed"])
        self.assertEqual(got["projects"]["example-pb"], "B")   # the record's word, for what it spent
        self.assertEqual((got["vms"], got["drain"]), ({"a1": "A"}, {"b1": "B", "b2": "B"}))

    def test_a_billing_account_cannot_change_under_its_name(self):
        a, b = self.gcp["accounts"]["A"], self.gcp["accounts"]["B"]
        a["billing_account_id"], b["billing_account_id"] = b["billing_account_id"], a["billing_account_id"]
        got = self.read()
        self.expect(got, ["account-moved", "map-changed"])
        self.assertEqual([got["accounts"][x][k] for x in "AB" for k in ("billing_account_id", "budget_id")], [None] * 4)
        for x in (a, b):
            x.update(credit_usd=None if x is a else 100)   # nor may one drain on the other's figures
        self.burst["vms"][0].update(spot=False, usd_per_hour=0.4)   # its own VM is still its own
        self.expect(self.read(), ["account-moved", "map-changed", "amount"], a=["not-spot"])
        self.setUp()
        b = self.gcp["accounts"].pop("B")
        self.gcp["accounts"]["b"] = b   # nor is a mistyped name
        self.assertEqual(self.codes(self.read())[0], {"account-identity", "vm-unmapped", "roster-unmapped"})
        self.setUp()
        self.gcp["accounts"]["A"]["budget_id"] = "budget-3"
        self.expect(self.read(), ["map-changed"])
        self.gcp["accounts"]["A"]["billing_account_id"] = "torn"   # a typo is no move
        self.expect(self.read(), ["account-identity", "vm-unmapped", "roster-unmapped"])

    def test_a_changed_roster_waits_for_a_new_record(self):
        new = "example-pb/us-east5-b/fast-4"
        self.burst["vms"].append(vm("b3", new))
        got = self.read()
        self.expect(got, ["vm-unmapped"])   # not on the reviewed list
        self.gcp["roster"][new] = {"machine_type": "c4a-standard-8", "usd_per_hour": 0.12}
        got = self.read()
        self.expect(got, ["map-changed"])
        self.assertEqual((got["unnamed"], sorted(got["vms"])), (["b3"], ["a1", "b1", "b2"]))
        self.burst["vms"] = [vm("renamed", A1), vm("b1", B1), vm("b2", B2)]   # a logical rename is no new VM
        self.expect(self.read())
        whole = self.arm["guard"]["map"]
        for key, torn in (("vms", "torn"), ("vms", {A1: 5}), ("accounts", {"A": None, "B": 7}), ("yard", ["yard"])):
            self.arm["guard"]["map"] = dict(whole, **{key: torn})
            self.expect(self.read(), ["map-unread"])

    def test_a_project_cannot_leave_its_account(self):
        self.gcp["accounts"]["B"]["projects"].remove("example-pc")
        got = self.read()
        self.assertIn("project-moved", self.codes(got)[0])
        self.assertEqual((got["projects"]["example-pc"], got["drain"]), ("B", {"b2": "B"}))
        self.gcp["accounts"]["B"]["retired_projects"] = ["example-pc"]
        del self.gcp["roster"][B2], self.burst["vms"][2]
        self.expect(self.read(), ["map-changed"])

    def test_the_yard_is_never_a_target(self):
        self.burst["vms"][0] = vm("fast-9", YARD)   # under a new name
        self.gcp["roster"][YARD] = self.gcp["roster"].pop(A1)
        self.gcp["yard"] = ["example-pa/us-east5-a/other"]   # and forgotten by the policy: the record still holds it
        got = self.read()
        self.assertIn("yard-overlap", self.codes(got)[0])
        self.assertEqual((got["yard"], got["vms"], got["drain"]), (["fast-9"], {"b1": "B", "b2": "B"}, {}))
        self.setUp()
        self.gcp["roster"][YARD] = dict(self.gcp["roster"][A1])   # on the reviewed list alone
        self.expect(self.read(), ["yard-overlap"])
        self.setUp()
        self.burst["vms"][0], self.gcp["roster"][YARD] = vm("fast-9", YARD), self.gcp["roster"].pop(A1)
        for torn in (None, [], [YARD, "yard"], [YARD, YARD]):
            self.gcp["yard"] = torn
            self.assertTrue({"yard-unread", "yard-overlap"} <= self.codes(self.read())[0], torn)
        for torn in (A1 + " ", "projects/example-pa/zones/us-east5-a/instances/fast-1", "fast-1"):
            self.setUp()   # a recorded CI VM made the yard, in an entry that does not read
            self.gcp["yard"].append(torn)
            got = self.read()
            self.assertEqual((got["yard"], got["vms"], got["drain"]), (["a1"], {"b1": "B", "b2": "B"}, {}), torn)
        for torn in (A1, {"0": A1}, [YARD, [A1]], [YARD, {"where": A1}], [YARD, {A1: 1}]):
            self.gcp["yard"] = torn   # nor in a shape that does not
            self.assertEqual((self.read()["yard"], self.read()["vms"]), (["a1"], {"b1": "B", "b2": "B"}), torn)
        self.setUp()   # a torn name is no other VM's
        self.burst["vms"][0] = vm("a1", "example-pa/us-east5-a/fast")
        for torn in ("fast_2", "fast.2", "fast 2"):
            self.gcp["yard"] = [YARD, "example-pb/us-east5-b/" + torn]
            self.assertEqual((self.read()["yard"], self.read()["vms"], self.read()["drain"]), ([], {}, {}), torn)
        self.setUp()
        self.gcp["yard"] = [YARD, "fast-1/fast-2"]   # two names, both read
        self.assertEqual((self.read()["yard"], self.read()["vms"]), (["a1", "b1"], {"b2": "B"}))
        # What it names is lost: any VM may be the yard's.
        self.gcp["yards"] = [YARD, A1]   # a mistyped key loses the list too
        del self.gcp["yard"]
        got = self.read()
        self.expect(got, ["policy-key", "yard-unread"])
        self.assertEqual((got["vms"], got["drain"], got["unnamed"]), ({}, {}, ["a1", "b1", "b2"]))
        del self.gcp["yards"]
        for torn in (TWICE, None, 7, "", {}, [], [YARD, 7], [YARD, ""], [YARD, {"where": []}], {YARD: 1, "x": 7},
                     [YARD, "-"], [YARD, "TODO"], "see the runbook", [YARD, "example-pa/us-east5-a/"],
                     [YARD, "example-pa/us-east5-a/fast_1"], [YARD, "example-pa/us-east5-a/fast-1-"],
                     [YARD, A1 + "," + B1], [YARD, A1 + " " + B1], {YARD: A1 + ","}, {YARD: "fast-1, fast-2"},
                     [YARD, {"was": YARD, "where": A1 + " (resized)"}], [YARD, {"was": YARD, "is": A1 + "," + B1}],
                     [YARD, {"was": YARD, "is": "fast_1"}], [YARD, {"was": YARD, "is": "the old fast 1"}],
                     [YARD, {"was": YARD, "is": "fats-1"}], {YARD: "a1"}, {YARD: 1, "a1": YARD}, [YARD, "fast2/fast-1"],
                     {YARD: "example-pb/us-east5-b/f_2"}, [YARD, {"was": YARD, "is": TWICE}], {YARD: TWICE},
                     [[YARD, "fast_1"]], {"hosts": [YARD, "fast_1"]}):
            self.gcp["yard"] = torn
            got = self.read()
            self.assertEqual((got["vms"], got["drain"], got["unnamed"]), ({}, {}, ["a1", "b1", "b2"]), torn)
        self.gcp["yard"] = [YARD, {A1: "x"}]   # what it names is the yard's, and what stands beside it is lost
        got = self.read()
        self.assertEqual((got["yard"], got["vms"], got["drain"], got["unnamed"]), (["a1"], {}, {}, ["b1", "b2"]))
        for whole in ({YARD: 1}, {YARD: None}, {YARD: {"machine_type": "c4a-standard-8", "usd_per_hour": 0.16}},
                      [{"where": YARD, "n": 1}], [YARD, YARD]):   # a wrong shape, and nothing lost: a drain can go on
            self.gcp["yard"] = whole
            self.expect(self.read(), ["yard-unread"])
            self.assertEqual(len(self.read()["vms"]), 3, whole)
        del self.gcp["yard"]
        self.expect(self.read(), ["yard-unread"])
        self.assertEqual(len(self.read()["vms"]), 3)

    def test_torn_yard_paths_respect_known_project_and_zone(self):
        places = ("example-pa/us-east5-a/shared", "example-pa/us-east5-b/shared", "example-pb/us-east5-a/shared")
        vms = [vm("node-%d" % i, w) for i, w in enumerate(places)]
        for entry, expected in (
            ("shared", set(places)),
            ("example-pa/shared", set(places[:2])),
            ("us-east5-a/shared", {places[0], places[2]}),
            ("projects/example-pb/instances/shared", {places[2]}),
            ("zones/us-east5-b/instances/shared", {places[1]}),
            ("example-pb/us-east5-b/instances/shared", set()),
            ("projects/example-pa/zones/us-east5-a/instances/shared", {places[0]}),
            (places[0], {places[0]}),
        ):
            with self.subTest(entry=entry):
                self.assertEqual(policy._torn([entry], vms), (expected, not expected))
        # A known scope with no matching instance loses the entry, including beside an intact identity.
        self.gcp["yard"] = [YARD, "example-pa/fast-2"]
        got = self.read()
        self.assertTrue(got["freeze"])
        self.assertEqual((got["yard"], got["unnamed"]), ([], ["a1", "b1", "b2"]))
        self.assertEqual((got["vms"], got["drain"]), ({}, {}))

    def test_a_yard_list_in_the_wrong_place_is_lost(self):
        del self.gcp["yard"], self.gcp["roster"][A1]   # a1 made the yard's in the same edit
        there, a = [YARD, A1], self.gcp["accounts"]["A"]
        for budgets in ({"gpc": dict(self.gcp, yard=there)}, {"gcp": self.gcp, "yard": there},
                        {"gcp": dict(self.gcp, accounts=dict(self.gcp["accounts"], yard=there))},
                        {"gcp": dict(self.gcp, accounts=dict(self.gcp["accounts"], A=dict(a, yard=there)))},
                        {"gcp": dict(self.gcp, rates=dict(self.gcp["rates"], yard=there))},
                        {"gcp": dict(self.gcp, roster=dict(self.gcp["roster"], yard=there))},
                        {"gcp": dict(self.gcp, roster=dict(self.gcp["roster"], **{B1: {"yard": there}}))},
                        {"gcp": self.gcp, "accounts": {"hosted": {}, "yard": there}},
                        {"accounts": {"hosted": {}, "gcp": dict(self.gcp, yard=there)}},
                        {"gcp": dict(self.gcp, rates=dict(self.gcp["rates"], yards=there))},
                        {"gcp": dict(self.gcp, accounts=twice(dict(self.gcp["accounts"], yard=there), self.gcp["accounts"]))},
                        {"gcp": dict(self.gcp, rates=twice({"yard": there}, self.gcp["rates"]))},
                        {"gcp": self.gcp, "accounts": twice({"yard": there}, {})},
                        {"gcp": dict(self.gcp, accounts=twice({"yrad": there}, self.gcp["accounts"]))},
                        {"gcp": dict(self.gcp, accounts=dict(self.gcp["accounts"], A=twice({"yrad": there}, a)))}):
            got = policy.read(self.burst, dict({"accounts": {}, "reserve": 0.2}, **budgets), NOW, arm=self.arm)
            self.assertEqual((got["vms"], got["drain"], got["unnamed"]), ({}, {}, ["a1", "b1", "b2"]), budgets)
        for note in ({}, {"_": "a note"}):   # no policy at all, the file's own comment or not
            got = policy.read(self.burst, dict(note, accounts={}, reserve=0.2), NOW, arm=self.arm)
            self.assertEqual(got["drain"], {"a1": "A", "b1": "B", "b2": "B"}, note)
        self.setUp()   # beside a list that reads: what the other one names is the yard's too
        g, a = self.gcp, self.gcp["accounts"]["A"]
        for budgets in ({"yard": there}, {"yard": [{"where": A1}]}, {"gpc": dict(g, yard=there)}, {"gcp": dict(g, yards=there)}, {"accounts": {"yard": A1}},
                        {"gcp": dict(g, rates=dict(g["rates"], yard=there))}, {"gcp": dict(g, roster=dict(g["roster"], yard=there))},
                        {"gcp": dict(g, accounts=dict(g["accounts"], A=dict(a, yard=[A1])))},
                        {"gcp": dict(g, rates=twice({"yard": there}, g["rates"]))}):
            got = policy.read(self.burst, dict({"accounts": {}, "gcp": g}, **budgets), NOW, arm=self.arm)
            self.assertTrue("yard-unread" in self.codes(got)[0] and got["freeze"], budgets)
            self.assertEqual((got["yard"], got["vms"], got["drain"]), (["a1"], {"b1": "B", "b2": "B"}, {}), budgets)
        for budgets, why, left in (({"yard": "see the runbook"}, ["yard-unread"], 0), ({"yard": []}, ["yard-unread"], 3),
                                   ({"yard": {YARD: 1, "fast_one": 1}}, ["yard-unread"], 0),
                                   ({"yard": {YARD: 1}}, ["yard-unread"], 3), ({"_": {"yard": "a note"}}, [], 3),
                                   ({"accounts": {"x": {"_": {"yard": "a note"}}}}, [], 3),
                                   ({"accounts": {"yard": {"provider": "github", "month_minutes": 3000}}}, [], 3)):
            got = policy.read(self.burst, dict({"accounts": {}, "gcp": g}, **budgets), NOW, arm=self.arm)
            self.expect(got, why)
            self.assertEqual(len(got["vms"]), left, budgets)
        for slip in (0.16, twice(0.16, 0.2)):   # a figure under a mistyped key is its account's fault alone
            a["yard"] = slip
            self.expect(self.read(), a=["account-key"])
            self.assertEqual(len(self.read()["vms"]), 3)
        self.setUp()   # an alias in the form of a machine type is still that VM's name
        self.burst["vms"][0]["alias"] = "ci-standard-1"
        self.gcp["yard"] = [YARD, {"was": YARD, "is": "ci-standard-1"}]
        self.assertEqual(self.read()["unnamed"], ["a1", "b1", "b2"])

    def test_a_project_name_that_does_not_read_unmaps_its_own_vms_alone(self):
        b = self.gcp["accounts"]["B"]
        b["projects"] = ["example-pb", "example-pc "]
        got = self.read()
        self.assertIn("account-identity", self.codes(got)[0])
        self.assertEqual((got["vms"], got["drain"], got["freeze"]), ({"a1": "A", "b1": "B"}, {"b2": "B"}, True))
        b["projects"] = ["example-pb", "example-pc"]
        for torn in (["Old_Project"], None, 7, "example-pb", TWICE, [7]):
            b["retired_projects"] = torn   # no VM is in it
            self.expect(self.read(), ["account-identity"])
            self.assertEqual(len(self.read()["vms"]), 3, torn)
        del b["retired_projects"]
        b["projects"] = None
        self.assertEqual((self.read()["vms"], self.read()["accounts"]["B"]["budget_id"]), ({"a1": "A"}, None))

    def test_a_bad_figure_is_its_account_s_alone(self):
        for key, bad, code in (("credit_usd", None, "amount"), ("credit_usd", True, "amount"), ("credit_usd", -1, "amount"),
                               ("credit_usd", 10 ** 400, "amount"), ("observed_at", 10 ** 400, "credit-unread"),
                               ("idle_usd_per_hour", 0.3, "amount"), ("observed_at", NOW + 1, "credit-unread"),
                               ("observed_at", NOW - 8 * DAY, "credit-overdue"), ("expires_at", NOW, "credit-expired"),
                               ("expires_at", None, "expiry-unread"),
                               ("expires_at", (NOW - DAY) * 1000, "expiry-unread"), ("credits", 5, "account-key"), ("postings", None, "postings"),
                               ("postings", {}, "postings"), ("postings", "torn", "postings"), ("postings", TWICE, "postings"),
                               ("postings", [{"id": "x", "at": NOW, "usd": 1}] * 2, "postings"),
                               ("postings", [{"id": "", "at": NOW, "usd": 1}], "postings"),
                               ("postings", [{"id": "x", "at": NOW + 1, "usd": 1}], "postings")):
            self.gcp["accounts"]["A"] = account(1, ["example-pa"], **{key: bad})
            got = self.read()
            self.expect(got, a=[code])
            self.assertTrue(key != "postings" or got["accounts"]["A"]["postings"] is None, bad)   # never "none posted"
            self.assertTrue(code != "expiry-unread" or got["accounts"]["A"]["expires_at"] is None, bad)
            self.assertEqual(got["vms"], {"a1": "A", "b1": "B", "b2": "B"})

    def test_a_policy_not_understood_freezes_and_drains_the_unmapped_alone(self):
        shared = account(1, ["example-pa"], budget_id="budget-2")
        for path, value, code in ((("note",), 1, "policy-key"), (("rates", "note"), 1, "policy-key"),
                                  (("freeze_starts",), "yes", "policy-flag"), (("cutover",), 1, "policy-flag")):
            self.setUp()
            at = self.gcp
            for k in path[:-1]:
                at = at[k]
            at[path[-1]] = value
            got = self.read()
            self.expect(got, [code])
            self.assertEqual((len(got["vms"]), got["drain"]), (3, {}))
        self.setUp()
        del self.burst["runner_labels"]
        self.expect(self.read(), ["burst-config"])
        self.setUp()
        self.gcp["roster"] = {}
        self.expect(self.read(), ["roster-unread", "vm-unmapped"])
        self.assertEqual(self.read()["drain"], {"a1": "A", "b1": "B", "b2": "B"})
        self.setUp()
        self.gcp["accounts"]["A"] = shared
        self.assertEqual((self.read()["vms"], "account-identity" in self.codes(self.read())[0]), ({}, True))
        self.setUp()   # a retired project's VM is not eligible, whatever the roster says
        self.gcp["accounts"]["B"].update(projects=["example-pb"], retired_projects=["example-pc"])
        self.expect(self.read(), ["roster-unmapped", "vm-unmapped", "map-changed"])
        self.assertEqual(self.read()["drain"], {"b2": "B"})

    def test_shape_spot_and_capacity(self):
        self.burst["vms"][0].update(spot=False, usd_per_hour=0.4)
        self.burst["vms"][1]["machine_type"] = "c4a-standard-16"
        self.expect(self.read(), a=["not-spot"], b=["shape"])
        self.setUp()
        self.gcp["roster"]["example-pa/us-east5-a/fast-5"] = {"machine_type": "c4a-standard-16", "usd_per_hour": 0.24}
        self.expect(self.read())   # 24 on A, a sleeping VM counted
        self.gcp["roster"]["example-pa/us-east5-c/fast-6"] = {"machine_type": "c4a-standard-1", "usd_per_hour": 0.02}
        self.expect(self.read(), a=["capacity"])
        self.setUp()
        self.gcp["roster"]["example-pb/us-east5-c/fast-7"] = {"machine_type": "c4a-standard-24", "usd_per_hour": 0.36}
        self.expect(self.read(), b=["capacity"])   # 40 of B's 96, but 32 in one project's region, no VM over 24 by itself
        for bad in ({"machine_type": "c4a-standard-8", "usd_per_hour": 0}, {"machine_type": "c4a-standard-" + "9" * 5000}, None,
                    {"machine_type": "c4a-standard8", "usd_per_hour": 0.12}):
            self.setUp()
            self.gcp["roster"][B1] = bad
            self.expect(self.read(), b=["roster-entry"])   # B's alone: A may start
        self.setUp()
        for zone in "abcd":   # 24 in each region is allowed, 112 on B is not
            self.gcp["roster"]["example-pb/us-east%d-a/fast-8" % (ord(zone) - 90)] = {
                "machine_type": "c4a-standard-24", "usd_per_hour": 0.36}
        self.expect(self.read(), b=["capacity"])
        for rates in ({"observed_at": NOW - DAY}, {"observed_at": NOW + 1, "review_by": NOW + DAY},
                      {"observed_at": NOW - 1, "review_by": NOW - 2},
                      {"observed_at": NOW - DAY, "review_by": NOW * 1000}):
            self.setUp()
            self.gcp["rates"] = rates
            self.expect(self.read(), a=["rates-undated"], b=["rates-undated"])

    def test_an_account_s_cap_comes_from_config(self):
        a, b = self.gcp["accounts"]["A"], self.gcp["accounts"]["B"]
        self.arm["guard"]["cutover"] = self.gcp["cutover"] = True
        for bad in (None, "96", True, 96.0, -1, 10 ** 400, TWICE):
            b["vcpu_cap"] = bad
            got = self.read()
            self.expect(got, b=["vcpu-cap"])   # B's alone, never a default
            self.assertEqual((got["accounts"]["B"]["vcpu_cap"], got["accounts"]["A"]["vcpu_cap"]), (None, 24), bad)
        del b["vcpu_cap"]
        self.expect(self.read(), b=["vcpu-cap"])
        for cap, faults in ((16, []), (15, ["capacity"]), (0, ["capacity"]), (144, [])):   # changed between two reads
            b["vcpu_cap"] = cap
            got = self.read()
            self.expect(got, b=faults)
            # Too low, it drains and stops nothing, and asks for no new record.
            self.assertEqual((got["vms"], got["drain"]), ({"a1": "A", "b1": "B", "b2": "B"}, {}))
            self.assertEqual((got["map"], got["cutover"], got["accounts"]["B"]["vcpu_cap"]),
                             (self.arm["guard"]["map"], True, cap))
        a["billing_account_id"], b["vcpu_cap"] = "000000-111111-333333", 15   # B stands, and its cap is its own
        a["vcpu_cap"] = 7   # A moved: this cap may be another account's, and drains no one
        got = self.read()
        self.expect(got, ["account-moved", "map-changed", "capacity"], b=["capacity"])

    def test_an_account_with_no_project_holds_nothing(self):
        a, b = self.gcp["accounts"]["A"], self.gcp["accounts"]["B"]
        b["projects"], a["projects"], a["vcpu_cap"] = ["example-pa"] + b["projects"], [], 0
        self.arm["guard"]["map"] = json.loads(json.dumps(self.read(arm=None)["map"]))   # verified after the move
        got = self.read()
        self.expect(got)
        self.assertEqual([(got["accounts"][x]["vcpus"], len(got["accounts"][x]["roster"])) for x in "AB"], [(0, 0), (24, 3)])
        self.assertEqual(got["vms"], {"a1": "B", "b1": "B", "b2": "B"})
        del a["vcpu_cap"]   # an empty account's cap is still asked for
        self.expect(self.read(), a=["vcpu-cap"])

    def test_cutover_needs_the_arm_record_s_word(self):
        self.gcp["cutover"] = True
        got = self.read()
        self.expect(got, ["cutover-unauthorized"])
        self.assertFalse(got["cutover"])
        self.arm["guard"]["cutover"] = True
        self.assertTrue(self.read()["cutover"])
        self.expect(self.read())
        for change in ({"budget_id": "budget-3"}, {"billing_account_id": "000000-111111-333333"}, {"projects": ["example-pz"]}):
            before = dict(self.gcp["accounts"]["A"])
            self.gcp["accounts"]["A"].update(change)   # the word was given with another map
            self.assertFalse(self.read()["cutover"])
            self.gcp["accounts"]["A"] = before
        for at, key, value in ((self.gcp["accounts"], "C", {}), (self.gcp, "yard", [YARD, "fast-7"]), (self.gcp, "yard", [YARD, YARD]),
                               (self.gcp["accounts"]["B"], "projects", ["example-pb", "example-pb", "example-pc"])):
            before = dict(at)
            at[key] = value   # nor does it hold for a map that does not read whole
            self.assertFalse(self.read()["cutover"], (key, value))
            at.clear()
            at.update(before)
        for where in ("example-pb/us-east5-b/fast-4", "example-pz/us-east5-b/fast-4", YARD):
            self.burst["vms"].append(vm("b3", where))   # nor beside a configured VM the map does not hold
            self.assertFalse(self.read()["cutover"], where)
            self.burst["vms"].pop()
        self.assertTrue(self.read()["cutover"])
        self.gcp["accounts"]["A"]["credit_usd"] = None   # a figure is outside the map
        self.assertTrue(self.read()["cutover"])
        self.gcp["accounts"]["A"]["credit_usd"] = 100
        self.arm["guard"]["map"] = whole = dict(self.arm["guard"]["map"])
        for change in ({"map": None}, {"map": dict(whole, vms=7)}):
            self.assertFalse(self.read(arm={"guard": dict(self.arm["guard"], **change)})["cutover"])
        self.burst["spend_guard"] = False   # the rollback's first step puts the ceiling back
        self.assertEqual((self.read()["mode"], self.read()["cutover"]), ("fault", False))
        self.burst["spend_guard"] = True
        self.gcp["cutover"] = False
        self.expect(self.read(), ["cutover-unauthorized"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

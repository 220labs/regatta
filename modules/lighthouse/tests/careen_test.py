#!/usr/bin/env python3
"""lighthouse's lib/careen.py, lib/careen_live.py and `careen`: the window, the age order, the capacity rule, the empty
test, each phase of a roll, every refusal, the two demand signals, the live readers on stand-ins and the desk's log, on
made-up nodes. The clock is a number a case sets.
    python3 modules/lighthouse/tests/careen_test.py"""
import copy
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
import zoneinfo
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import careen  # noqa: E402
import careen_live as live  # noqa: E402

TZ = zoneinfo.ZoneInfo("America/Los_Angeles")
MARK = "careen: draining for its roll"
MIN, HOUR, DAY = 60, 3600, 86400


def at(day, hour, minute=0):
    return int(dt.datetime(2027, 1, day, hour, minute, tzinfo=TZ).timestamp())


NOW = at(20, 3, 30)
CFG = {"nodes": [{"name": n, "builders": [n + "-gpt", n + "-agy"], "ssh": n, "project": "example-pa", "zone": "us-east5-a",
                  "group": n, "instance": n + "-agent", "logins": 4} for n in ("n1", "n2", "n3")]}


def row(when, **kw):
    return dict({"at": when, "runs": [], "fence": {"confined": 0, "listed": 0, "unreadable": False},
                 "slots": {"busy": 0, "cap": 5, "reserved": 0}, "load": {"per_core_5m": 0.4}, "limits": {"cap": 5, "load_max": 1.5}}, **kw)


class Rule(unittest.TestCase):
    def setUp(self):
        self.now, self.retired = NOW, {}
        self.cfg, why = careen.config(CFG)
        self.assertIsNone(why)
        names = [r for n in self.cfg["nodes"] for r in n["rows"]]
        self.rows = {r: row(NOW - 2 * MIN) for r in names}
        self.sw = {"home": True, "offline": None, "unreadable": None, "bad": [], "switches": {},
                   "hosts": {r: {"builds": "on", "finishes": "on"} for r in names}}
        self.groups = {n["name"]: {"stable": True, "status": "RUNNING", "target": "RUNNING", "started": NOW - 9 * DAY} for n in self.cfg["nodes"]}
        self.probes = {n["name"]: {"at": NOW - 5, "boot": NOW - 9 * DAY, "clis": 0, "logins": 4, "stray": 0.0, "bloat": 2.0,
                                   "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}} for n in self.cfg["nodes"]}
        self.ledger = [self.ev("rolled", "n%d" % i, NOW - d * DAY, boot=NOW - 9 * DAY) for i, d in ((1, 3), (2, 7), (3, 2))]

    def ev(self, event, node, when, **kw):
        return dict({"at": when, "node": node, "event": event}, **kw)

    def off(self, name, why, until=None, lanes=careen.LANES, marked=None):
        """NAME's LANES off, as dispatch records it: `marked` on a program's off, which careen's are unless a case says."""
        rec = self.sw["switches"].setdefault(name, {"off": [], "lanes": {}})
        for lane in lanes:
            rec["lanes"][lane] = dict({"why": why, "at": NOW}, **({"marked": True} if (why == MARK if marked is None else marked) else {}), **({} if until is None else {"until": until}))
            self.sw["hosts"][name][lane] = "off"

    def plan(self):
        return careen.plan(self.cfg, {"switches": self.sw, "hosts": {"rows": self.rows, "retired": self.retired, "unreadable": None},
                                      "groups": self.groups, "probes": self.probes}, self.ledger, self.now)

    def moves(self, p=None):
        return [(m["move"], m["node"]) for m in (p or self.plan())["moves"] if m["move"] != "proved"]

    def phase(self, name):
        return next(v["phase"] for v in self.plan()["nodes"] if v["node"] == name)

    def nothing(self, word):
        """No move at all, and a refusal that says WORD."""
        p = self.plan()
        self.assertEqual([], self.moves(p))
        self.assertIn(word, "\n".join(p["refused"]))

    def drain(self, name="n2", began=20 * MIN, *events):
        """NAME under a lease since BEGAN ago, both its lanes off with an end to come, every row and ssh read empty now."""
        self.ledger += [self.ev("lease", name, self.now - began)] + [self.ev(e, name, self.now - t) for e, t in events]
        self.off(name, MARK, self.now + 25 * MIN)

    def sampled(self, name, ago, why=""):
        node = next(n for n in self.cfg["nodes"] if n["name"] == name)
        self.ledger.append(self.ev("sample", name, self.now - ago, rows={r: [self.now - ago, why] for r in node["rows"]},
                                   cli=[self.now - ago, ""]))


class Begin(Rule):
    def test_the_longest_past_its_clean_goes(self):
        self.assertEqual([("lease", "n2")], self.moves())
        self.ledger[0]["at"] = NOW - 8 * DAY          # two due: the older one, and one alone
        self.assertEqual([("lease", "n1")], self.moves())
        self.ledger.pop(1)                            # one never cleaned is due before any
        self.assertEqual([("lease", "n2")], self.moves())

    def test_an_age_is_the_cleans_never_the_boots(self):
        self.probes["n2"]["boot"] = self.groups["n2"]["started"] = NOW - 2 * HOUR   # preempted two hours ago
        self.assertEqual([("lease", "n2")], self.moves())
        self.ledger[1]["at"] = NOW - 5.9 * DAY
        self.nothing("no node is due")

    def test_a_hot_node_at_its_floor_goes_first(self):
        self.ledger[0]["at"] = NOW - 8 * DAY
        self.rows["n2"].update(load={"per_core_5m": 5.8}, limits={"cap": 2, "load_max": 1.5})
        self.assertEqual([("lease", "n1")], self.moves())       # hot, its floor unknown
        self.probes["n2"]["floor"] = 2
        self.assertEqual([("lease", "n2")], self.moves())
        self.rows["n2"]["load"]["per_core_5m"] = 1.5            # at its floor, and under its load line
        self.assertEqual([("lease", "n1")], self.moves())

    def test_the_first_armed_night_with_two_nodes_on_ended_runs_shells(self):
        self.ledger = []
        for n, load in (("n2", 1.4), ("n3", 5.8)):
            self.probes[n]["stray"] = 2.7
            self.rows[n]["load"] = {"per_core_5m": load}
        p = self.plan()
        self.assertEqual([("lease", "n3")], self.moves(p))      # stray CPU is read and logged, never judged
        self.assertEqual([0.0, 2.7, 2.7], [m["stray"] for m in p["moves"] if m["move"] == "proved"])

    def test_the_window(self):
        for when, opened in ((at(20, 2, 59), None), (at(20, 3), at(20, 3)), (at(20, 4, 59), at(20, 3)), (at(20, 5), None)):
            self.assertEqual(opened, careen.window(self.cfg, when))
        self.now = at(20, 5)
        self.nothing("outside the quiet window")

    def test_a_window_on_the_night_the_clocks_go_forward(self):
        def spring(day, hour, minute):
            return int(dt.datetime(2027, 3, day, hour, minute, tzinfo=TZ).timestamp())
        three = spring(14, 3, 0)                                # 02:00 to 03:00 is no time of this night
        for start, end, first, minutes in (("02:30", "03:15", three, 15), ("02:30", "04:30", three, 90), ("01:00", "02:30", spring(14, 1, 0), 60),
                                           ("02:00", "03:00", None, 0), ("03:00", "05:00", three, 120)):
            with self.subTest(start + "-" + end):
                cfg = careen.config(dict(CFG, window={"from": start, "to": end}))[0]
                seen = [careen.window(cfg, t) for t in range(spring(14, 0, 0), spring(14, 7, 0), 60)]
                self.assertEqual((minutes, {first} - {None}), (len([x for x in seen if x is not None]), {x for x in seen if x is not None}))

    def test_midnight_across_the_window(self):
        self.cfg = careen.config(dict(CFG, window={"from": "23:00", "to": "01:30"}))[0]
        for when, opened in ((at(20, 22, 59), None), (at(20, 23, 30), at(20, 23)), (at(21, 1, 29), at(20, 23)), (at(21, 1, 30), None)):
            self.assertEqual(opened, careen.window(self.cfg, when))
        self.now = NOW = at(21, 0, 30)
        for r in list(self.rows.values()) + list(self.probes.values()):
            r["at"] = NOW - MIN
        self.ledger.append(self.ev("lease", "n3", at(20, 23, 10)))
        self.ledger.append(self.ev("called-off", "n3", at(20, 23, 40), miss=False))
        self.nothing("began this night")                        # before midnight is this same night
        self.ledger[-2]["at"] = at(20, 1)                       # the night before is not
        self.assertEqual([("lease", "n2")], self.moves())

    def test_a_peer_that_is_not_up_proved_and_claiming_keeps_every_node(self):
        def silent():
            self.rows["n1-gpt"]["at"] = NOW - 40 * MIN
        def laid_up():
            self.groups["n1"].update(status="TERMINATED", target="STOPPED")
            self.probes["n1"] = None
        def preempted():
            self.groups["n1"].update(status="STAGING", stable=False)
            self.probes["n1"] = None
        def ahead():
            self.rows["n1-agy"]["at"] = NOW + DAY
        def back_unsampled():
            self.probes["n1"]["boot"] = NOW - MIN
        def no_ssh():
            self.probes["n1"] = None
        def undated():
            self.probes["n1"]["at"] = None
        def kept():
            self.probes["n1"]["at"] = NOW - 31 * MIN
        def early():
            self.probes["n1"]["at"] = NOW + 5 * MIN
        def signed_out():
            self.probes["n1"]["logins"] = 3
        def owner():
            self.off("n1", "the owner parks it")
        def one_lane():
            self.off("n1", "the owner parks it", lanes=("finishes",))
        def paused():
            self.rows["n1"]["slots"]["cap"] = 0
        def unread():
            self.groups["n1"] = None
        def orphan():
            self.off("n1", MARK, NOW + 9 * MIN)
        def failed():
            self.off("n1", MARK)
            self.probes["n1"]["logins"] = 3
        for broken, word in ((silent, "silent for 40 min"), (laid_up, "laid-up"), (preempted, "down"), (ahead, "dated ahead"), (back_unsampled, "no sample since the boot"),
                             (no_ssh, "ssh did not answer"), (undated, "ssh did not answer"), (kept, "ssh did not answer"), (early, "ssh did not answer"), (signed_out, "3 of 4 logins"), (owner, "held: a lane is off"), (one_lane, "a lane is off"),
                             (paused, "run cap reads 0"), (unread, "its group did not read"), (orphan, "leased"), (failed, "failed")):
            with self.subTest(broken.__name__):
                self.setUp()
                broken()
                p = self.plan()
                self.assertNotIn("lease", [m["move"] for m in p["moves"]])
                self.assertIn("n2 is due, and n1 is ", p["refused"][0])
                self.assertIn(word, p["refused"][0])

    def test_an_owners_off(self):
        self.off("n2", "the owner parks it")
        self.nothing("n2 is due, and held")
        self.setUp()                                            # one builder row parked for weeks: its node waits,
        self.off("n2-gpt", "the owner parks this row")
        self.nothing("n2 is due, and its row n2-gpt is switched off")
        for lost in ({}, ["on"]):
            keep, self.sw["hosts"]["n2-gpt"] = self.sw["hosts"]["n2-gpt"], lost
            self.nothing("n2 is due, and its row n2-gpt is not in the lane switches")
            self.sw["hosts"]["n2-gpt"] = keep
        self.ledger[0]["at"] = NOW - 6.5 * DAY                  # and the next one due goes
        p = self.plan()
        self.assertEqual([("lease", "n1")], self.moves(p))
        self.assertEqual(1, len(p["refused"]))

    def test_a_builder_row_the_config_does_not_list_keeps_its_node(self):
        for put in (lambda: self.rows.update({"n2-cc": row(NOW - MIN)}), lambda: self.sw["hosts"].update({"n2-cc": {"builds": "off", "finishes": "off"}})):
            self.setUp()
            put()
            self.nothing("n2 is due, and held: its row n2-cc is not in careen's config")
        self.setUp()
        for name in ("n2-west", "n22-cc"):                      # hosts of their own
            self.rows[name] = row(NOW - MIN)
        self.assertEqual([("lease", "n2")], self.moves())
        self.sw["hosts"]["n1-codex"] = {"builds": "off", "finishes": "off"}     # retired while it was switched off
        self.nothing("its row n1-codex is not in careen's config")
        self.retired = {"n1-codex": {"at": 1}}
        self.assertEqual([("lease", "n2")], self.moves())
        self.rows["n1-codex"] = row(NOW - MIN)                  # and a row that reports is no retired one
        self.nothing("its row n1-codex is not in careen's config")
        del self.rows["n1-codex"]
        self.retired = ["n1-codex"]
        self.nothing("its row n1-codex is not in careen's config")

    def test_a_persons_off_in_careens_own_words_is_theirs(self):
        self.off("n1", MARK, marked=False)
        self.nothing("n1 is held: a lane is off")

    def test_a_lease_of_a_node_since_taken_out_uses_the_night(self):
        self.ledger.append(self.ev("lease", "n9", NOW - 10 * MIN))
        self.nothing("began this night")

    def test_an_ended_lease_and_a_builder_row_under_its_hosts(self):
        self.sw["switches"]["n2"] = {"lanes": {lane: {"why": MARK, "at": 1, "until": NOW - MIN} for lane in careen.LANES}}
        self.assertEqual([("lease", "n2")], self.moves())       # the verdict is on, whatever the record still holds
        self.drain()
        self.sw["hosts"]["n2-gpt"] = {"builds": "off:n2", "finishes": "off:n2"}
        self.assertEqual("draining", self.phase("n2"))

    def test_a_reading_that_did_not_answer_moves_nothing(self):
        self.drain()
        for k, v, word in (("offline", "timed out", "timed out"), ("unreadable", "torn", "torn"), ("home", False, "no queue home"),
                           ("bad", ["n3-agy"], "n3-agy")):
            with self.subTest(k):
                keep, self.sw[k] = self.sw[k], v
                self.nothing(word)
                self.sw[k] = keep
        self.groups["n1"], self.probes["n1"], self.probes["n3"] = "timed out", "timed out", ["?"]
        self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())     # no object did not read; the roll goes on
        self.assertEqual(["n2's roll is under way: draining"], self.plan()["refused"])
        keep, self.sw = self.sw, None
        self.nothing("switches did not read")
        self.sw = dict(keep, bad=7)
        self.nothing("switches did not read")
        self.sw = dict(keep, bad=[["n2"]])                      # no name of a row
        self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())
        self.sw = keep
        p = careen.plan(self.cfg, {"switches": self.sw, "hosts": {"rows": self.rows, "unreadable": "torn"}, "groups": self.groups, "probes": self.probes}, self.ledger, NOW)
        self.assertEqual(([], ["the hosts' rows did not read"]), (p["moves"], p["refused"]))
        for bad in (None, {"at": 1}, self.ev("cleaning", "n1", 1), self.ev("sample", "n2", 1, rows={"n2": [None, ""]}, cli=[1, ""])):
            self.ledger.append(bad)
            self.nothing("ledger row 5")
            self.ledger.pop()

    def test_a_nested_value_of_the_wrong_type_costs_its_own_node_alone(self):
        self.drain()
        self.probes["n1"]["floor"] = 5
        for bad in ([1], "x", 7):
            with self.subTest(bad):
                self.rows["n1"].update(load=bad, limits=bad)
                self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())
                self.assertEqual("up", self.phase("n1"))
                keep, self.sw["hosts"]["n1"] = self.sw["hosts"]["n1"], bad
                self.assertEqual("unread", self.phase("n1"))
                self.sw["hosts"]["n1"] = keep
                for torn in (bad, {"lanes": bad}, {"lanes": {"builds": bad}}):
                    self.sw["switches"]["n1"] = torn
                    self.assertEqual("up", self.phase("n1"))
                    self.assertEqual("draining", self.phase("n2"))


class Outside(Rule):
    def test_a_boot_careen_did_not_cause_is_proved_once_and_alarmed_once(self):
        self.ledger[0]["boot"] = NOW - 30 * DAY                 # n1 proved at an older boot than this one
        self.probes["n1"].update(stray=1.2, bloat=9.0)
        p = self.plan()
        self.assertEqual([("n1", 1.2, 9.0)], [(m["node"], m["stray"], m["bloat"]) for m in p["moves"] if m["move"] == "proved"])
        self.probes["n1"]["logins"] = 2
        self.assertEqual([("alarm", "n1")], self.moves())       # and no lane is written
        self.ledger.append(self.ev("unproved", "n1", NOW, boot=self.probes["n1"]["boot"] + 9))
        self.assertEqual([], self.moves())
        self.probes["n1"]["boot"] = NOW - 10 * MIN              # a fresh boot gets its time first
        self.assertEqual([], self.moves())

    def test_a_group_that_never_turns_stable_is_alarmed_and_a_stopped_node_is_not(self):
        self.ledger[0]["boot"] = NOW - 30 * DAY
        self.groups["n1"]["stable"] = False
        self.assertEqual([("alarm", "n1")], self.moves())
        self.groups["n1"]["status"] = "STAGING"
        self.assertEqual([], self.moves())

    def test_one_missed_ssh_read_after_a_reboot_from_inside_alarms_nothing(self):
        self.ledger[0]["boot"] = NOW - 2 * HOUR                 # later than the cloud's start, and proved
        self.probes["n1"] = None
        self.nothing("ssh did not answer")
        self.ledger[0]["boot"] = NOW - 30 * DAY                 # the proof is of a boot before this start
        self.assertEqual([("alarm", "n1")], self.moves())

    def test_a_proved_boot_that_later_fails_blocks_and_alarms_nothing(self):
        self.probes["n1"]["logins"] = 2
        self.nothing("n1 is unproved")


class Empty(Rule):
    def setUp(self):
        super().setUp()
        self.drain()
        self.sampled("n2", 10 * MIN)

    def why(self):
        return next(v["why"] for v in self.plan()["nodes"] if v["node"] == "n2")

    def test_two_empty_readings_since_the_lease(self):
        p = self.plan()
        self.assertEqual([("renew", "n2"), ("clean", "n2")], self.moves(p))
        self.assertEqual([NOW - 2 * MIN, ""], p["moves"][1]["sample"]["rows"]["n2-agy"])

    def test_one_sample_read_twice_is_one(self):
        self.rows["n2-agy"]["at"] = NOW - 10 * MIN
        self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())
        self.assertEqual("n2-agy: 1 of 2 empty readings since the lease", self.why())

    def test_a_reading_from_before_the_lease_counts_for_nothing(self):
        self.ledger[-1]["rows"]["n2"][0] = NOW - 20 * MIN + 30  # inside the clocks' slack
        self.assertEqual("n2: 1 of 2 empty readings since the lease", self.why())

    def test_what_holds_a_node(self):
        fence = {"confined": 0, "listed": 0, "unreadable": False}
        for kw, word in (({"runs": [{"state": "waiting"}]}, "1 run(s): waiting"), ({"runs": [{"state": "warm"}]}, "1 run(s): warm"),
                         ({"runs": None}, "its runs did not read"), ({"fence": dict(fence, runs_unread=True)}, "its runs did not read"),
                         ({"fence": dict(fence, unreadable=True)}, "its runs did not read"), ({"fence": dict(fence, confined=1)}, "1 confined run"), ({"fence": dict(fence, confined=None)}, "its runs did not read"),
                         ({"slots": {"busy": 1, "cap": 5, "reserved": 1}}, "1 reservation"), ({"slots": {"reserved": None}}, "its reservations did not read"),
                         ({"at": NOW + 5 * MIN}, "its row is dated ahead of this clock")):
            with self.subTest(word):
                keep = copy.deepcopy(self.rows["n2-gpt"])
                self.rows["n2-gpt"].update(kw)
                self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())
                self.assertIn("n2-gpt: " + word, self.why())
                self.rows["n2-gpt"] = keep
        del self.rows["n2-gpt"]
        self.assertIn("n2-gpt: no row", self.why())

    def test_a_sample_kept_of_a_missed_read_still_reads(self):
        kept = careen.sample(self.cfg["nodes"][1], {}, None, NOW - 15 * MIN)
        self.ledger.insert(-1, self.ev("sample", "n2", NOW - 15 * MIN, **kept))
        self.assertEqual([("renew", "n2"), ("clean", "n2")], self.moves())

    def test_a_run_in_a_row_the_config_does_not_list(self):
        self.rows["n2-cc"] = row(NOW - 2 * MIN, runs=[{"state": "waiting"}])
        self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())
        self.assertEqual("its row n2-cc is not in careen's config", self.why())

    def test_a_session_only_ssh_sees(self):
        self.probes["n2"]["clis"] = 1
        self.assertEqual("ssh: 1 agent CLI(s) alive", self.why())
        for unread in (None, {"at": NOW, "clis": None}, {"at": None, "clis": 0}, {"at": NOW + 5 * MIN, "clis": 0}):
            self.probes["n2"] = unread
            self.assertIn("ssh did not say", self.why())

    def test_a_busy_reading_between_two_empty_ones_starts_the_count_again(self):
        self.sampled("n2", 6 * MIN, "1 run(s): busy")
        self.assertIn("n2: 1 of 2", self.why())

    def test_the_newest_reading_must_be_fresh(self):
        self.ledger[-2]["at"] = NOW - 3 * HOUR
        self.sampled("n2", 90 * MIN)
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = NOW - 50 * MIN
        self.ledger.pop(-2)
        self.assertIn("n2: its last reading is 50 min old", self.why())


class Roll(Rule):
    def test_called_off_at_the_drains_end_and_the_third_alarms(self):
        self.drain(began=6 * HOUR)
        self.assertEqual([("call-off", "n2")], self.moves())
        self.ledger[3:3] = [r for _ in range(2) for r in (self.ev("lease", "n2", 1), self.ev("called-off", "n2", 2, miss=True))]
        p = self.plan()
        self.assertEqual([("call-off", "n2"), ("alarm", "n2")], self.moves(p))
        self.assertTrue(p["moves"][0]["miss"])
        self.ledger[3:3] = [self.ev("rolled", "n2", 3)]         # before the misses: they still stand
        self.assertIn(("alarm", "n2"), self.moves())
        self.ledger.insert(8, self.ev("rolled", "n2", 3))       # after them: a roll ends the count
        self.assertEqual([("call-off", "n2")], self.moves())

    def test_a_node_that_emptied_in_between_has_no_third_miss_in_a_row(self):
        self.drain(began=6 * HOUR)
        miss = [self.ev("lease", "n2", 1), self.ev("called-off", "n2", 2, miss=True)]
        for end in ([self.ev("recreate", "n2", 5), self.ev("failed", "n2", 6), self.ev("lifted", "n2", 7)], [self.ev("called-off", "n2", 5, miss=False)]):
            keep = list(self.ledger)
            self.ledger[3:3] = miss * 2 + [self.ev("lease", "n2", 3), self.ev("cleaning", "n2", 4)] + end
            self.assertEqual([("call-off", "n2")], self.moves())
            self.ledger = keep

    def test_a_node_that_reads_empty_at_the_drains_end_is_cleaned(self):
        self.drain(began=7 * HOUR)
        self.sampled("n2", 10 * MIN)
        self.assertEqual([("renew", "n2"), ("clean", "n2")], self.moves())

    def test_a_lease_that_is_gone_calls_the_drain_off(self):
        self.drain("n2", 20 * MIN)
        self.sw["hosts"]["n2"]["builds"] = "on"                 # a person's on, or its end
        p = self.plan()
        self.assertEqual([("call-off", "n2")], self.moves(p))
        self.assertFalse(p["moves"][0]["miss"])
        self.off("n2", "the owner parks it")
        self.assertEqual([("call-off", "n2")], self.moves())

    def test_a_crash_between_the_call_off_and_its_row_keeps_the_miss(self):
        self.drain(began=6 * HOUR)
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.ledger[3:3] = [r for _ in range(2) for r in (self.ev("lease", "n2", 1), self.ev("called-off", "n2", 2, miss=True))]
        p = self.plan()
        self.assertEqual([("call-off", "n2"), ("alarm", "n2")], self.moves(p))
        self.assertTrue(p["moves"][0]["miss"])

    def test_a_cleaning_that_never_ends_is_called_off_and_alarmed(self):
        self.drain("n2", 7 * HOUR, ("cleaning", 119 * MIN), ("cleaning", 5 * MIN))
        self.sampled("n2", 10 * MIN)
        self.assertEqual([("renew", "n2"), ("clean", "n2")], self.moves())      # begun late, and still in its own time
        self.ledger[-3]["at"] = NOW - 2 * HOUR                  # a cleaning done again starts no new time
        for lanes in ("off", "on"):                             # on: a crash between the switch and the row
            self.sw["hosts"]["n2"] = {"builds": lanes, "finishes": lanes}
            p = self.plan()
            self.assertEqual([("call-off", "n2"), ("alarm", "n2")], self.moves(p))
            self.assertEqual((False, "cleaning"), (p["moves"][0]["miss"], p["moves"][1]["key"]))

    def test_a_busy_node_in_its_cleaning_outlives_the_drains_end(self):
        self.drain("n2", 7 * HOUR, ("cleaning", 60 * MIN))      # past drain_max_h, and its cleaning in its own time
        self.sampled("n2", 10 * MIN, "1 run(s): busy")
        self.assertEqual("cleaning", self.phase("n2"))
        self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())
        del self.ledger[-2]                                     # the same node with no cleaning begun: called off
        self.assertEqual([("call-off", "n2")], self.moves())

    def test_no_reading_of_the_boot_is_not_no_new_boot(self):
        self.drain("n2", 90 * MIN, ("cleaning", 50 * MIN), ("recreate", 22 * MIN))
        self.groups["n2"] = self.probes["n2"] = None
        self.assertEqual([("renew", "n2")], self.moves())
        self.ledger[-1]["at"] = NOW - 45 * MIN
        self.assertEqual([("hold", "n2"), ("alarm", "n2")], self.moves())
        self.assertIn("its boot does not read 45 min", self.plan()["moves"][0]["why"])

    def test_a_node_that_keeps_rebooting_fails_its_proof(self):
        self.drain("n2", 90 * MIN, ("cleaning", 60 * MIN), ("recreate", 44 * MIN))
        self.probes["n2"].update(boot=NOW - 3 * MIN, logins=3)
        self.assertEqual([("renew", "n2")], self.moves())
        self.ledger[-1]["at"] = NOW - 45 * MIN
        self.assertEqual([("hold", "n2"), ("alarm", "n2")], self.moves())

    def test_a_failed_roll_a_person_takes_over_is_alarmed_once(self):
        self.drain("n2", 90 * MIN, ("cleaning", 50 * MIN), ("recreate", 40 * MIN))
        self.probes["n2"].update(boot=NOW - 38 * MIN, logins=3)
        self.assertEqual(NOW - 38 * MIN, next(m["boot"] for m in self.plan()["moves"] if m["move"] == "hold"))
        self.ledger.append(self.ev("failed", "n2", NOW - MIN, boot=NOW - 38 * MIN))
        self.off("n2", "the owner looks at it")
        self.assertEqual([("close", "n2")], self.moves())

    def test_a_crash_between_the_hold_and_its_row_holds_again(self):
        self.drain("n2", 90 * MIN, ("cleaning", 50 * MIN), ("recreate", 40 * MIN))
        self.probes["n2"]["logins"] = 3
        self.off("n2", MARK)
        self.assertEqual([("hold", "n2"), ("alarm", "n2")], self.moves())

    def test_a_crash_between_a_mended_rolls_lift_and_its_row_lifts_again(self):
        self.drain("n2", 25 * MIN, ("cleaning", 20 * MIN), ("recreate", 15 * MIN), ("failed", 5 * MIN))
        self.probes["n2"]["boot"] = NOW - 15 * MIN - 20         # and a node's clock may stand behind the desk's
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        p = self.plan()
        self.assertEqual([("lift", "n2")], self.moves(p))
        self.assertTrue(next(m for m in p["moves"] if m["move"] == "lift")["rolled"])

    def test_a_crash_in_the_cleaning_cleans_again_only_while_empty(self):
        self.drain("n2", 40 * MIN, ("cleaning", 15 * MIN))
        self.sampled("n2", 16 * MIN)
        self.assertEqual("cleaning", self.phase("n2"))
        self.assertEqual([("renew", "n2"), ("clean", "n2")], self.moves())
        self.probes["n2"]["clis"] = 1
        self.assertEqual([("renew", "n2"), ("sample", "n2")], self.moves())

    def test_from_the_recreation_to_the_lift(self):
        self.drain("n2", 60 * MIN, ("cleaning", 30 * MIN), ("recreate", 12 * MIN))
        self.assertEqual("booting", self.phase("n2"))           # the old boot still answers
        self.groups["n2"], self.probes["n2"] = None, None
        self.assertEqual([("renew", "n2")], self.moves())
        self.groups["n2"] = {"stable": True, "status": "RUNNING", "target": "RUNNING", "started": NOW - 11 * MIN}
        self.assertEqual("proving", self.phase("n2"))
        self.assertEqual([("renew", "n2")], self.moves())       # ssh is not up yet
        self.probes["n2"] = {"at": NOW, "boot": NOW - 11 * MIN, "clis": 0, "logins": 4, "stray": 0.0,
                             "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}
        self.rows["n2-agy"]["at"] = NOW - 15 * MIN              # nor is a row's sample since the boot
        self.assertEqual([("renew", "n2")], self.moves())
        self.rows["n2-agy"]["at"] = NOW - MIN
        p = self.plan()
        self.assertEqual([("lift", "n2")], self.moves(p))
        self.assertTrue(p["moves"][-1]["rolled"])

    def test_a_failed_proof_holds_the_node_and_stops_the_roll(self):
        self.drain("n2", 90 * MIN, ("cleaning", 50 * MIN), ("recreate", 40 * MIN))
        self.assertEqual([("hold", "n2"), ("alarm", "n2")], self.moves())      # it never booted again
        self.assertIn("no new boot 40 min", self.plan()["moves"][0]["why"])
        self.probes["n2"].update(boot=NOW - 38 * MIN, logins=3)
        self.assertEqual([("hold", "n2"), ("alarm", "n2")], self.moves())
        self.ledger += [self.ev("failed", "n2", NOW - MIN, why="3 of 4 logins signed in")]
        self.off("n2", MARK)
        self.sw["switches"]["n2"]["lanes"]["builds"].pop("until", None)
        self.ledger[0]["at"] = NOW - 9 * DAY
        self.assertEqual([("alarm", "n2")], self.moves())       # n1 is due too, and waits
        self.probes["n2"]["logins"] = 4
        self.assertEqual(True, next(m for m in self.plan()["moves"] if m["move"] == "lift")["rolled"])

    def test_a_hold_with_no_recreation_lifts_and_keeps_its_age(self):
        self.drain("n2", 90 * MIN, ("cleaning", 50 * MIN), ("failed", 40 * MIN))
        self.off("n2", MARK)
        self.assertEqual([False], [m["rolled"] for m in self.plan()["moves"] if m["move"] == "lift"])

    def test_a_persons_word_over_a_failed_roll_closes_it(self):
        self.drain("n2", 25 * MIN, ("cleaning", 20 * MIN), ("recreate", 15 * MIN), ("failed", 10 * MIN))
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.assertEqual("up", self.phase("n2"))
        self.assertEqual([("close", "n2")], self.moves())
        self.off("n2", "the owner looks at it")
        self.assertEqual("held", self.phase("n2"))
        self.assertEqual([("close", "n2")], self.moves())

    def test_no_renewal_over_a_persons_on(self):
        self.drain("n2", 60 * MIN, ("cleaning", 30 * MIN), ("recreate", 5 * MIN))
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.assertEqual("booting", self.phase("n2"))
        self.assertEqual([], self.moves())
        self.ledger[-1]["at"] = NOW - 21 * MIN                  # a failed proof's hold does go over it
        self.assertEqual([("hold", "n2"), ("alarm", "n2")], self.moves())


class Config(unittest.TestCase):
    def test_what_refuses_the_file(self):
        def nodes(**kw):
            return dict(CFG, nodes=[dict(CFG["nodes"][0], **kw)] + CFG["nodes"][1:])
        for bad, word in ((dict(CFG, max_away=2), "unknown key max_away"), (dict(CFG, nodes=CFG["nodes"][:1]), "two or more"),
                          (dict(CFG, tz="Nowhere/Here"), "tz"), (dict(CFG, window={"from": "03:00", "to": "03:00"}), "window"),
                          (dict(CFG, window={"from": "3:00", "to": "05:00"}), "window"), (dict(CFG, marker=" x"), "marker"),
                          (dict(CFG, bars={"recycle_days": 0}), "recycle_days"), (dict(CFG, bars={"days": 1}), "bars"),
                          (nodes(name="n2"), "builders"), (nodes(name="N1"), "nodes[0].name"), (nodes(ssh="n2"), "ssh n2 is named twice"), (nodes(instance="n2-agent"), "named twice"), (nodes(logins=0), "logins"),
                          (nodes(name="n1-gpt", builders=[]), "nodes[0].name: a builder's row"), (nodes(builders=["n1-gemini"]), "builders"), (nodes(builders=["n1-west-gpt"]), "builders"),
                          (nodes(zone="here"), "zone"), (nodes(extra=1), "exactly"), ([], "not a JSON object")):
            with self.subTest(word):
                cfg, why = careen.config(bad)
                self.assertIsNone(cfg)
                self.assertIn(word, why)


class Tool(Rule):
    def run_tool(self, *args, env=None):
        """The tool as a person's shell runs it, bar ENV: none of the marks this run's own session carries."""
        base = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX", "GEMINI", "REGATTA_UN", "AUTOFINISH", "DISPATCH"))}
        return subprocess.run([sys.executable, os.path.join(HERE, "..", "bin", "careen")] + list(args), capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=60, env=dict(base, **(env or {})))

    def fixture(self, d):
        for name, what in (("careen", CFG), ("switches", self.sw), ("hosts", {"rows": self.rows}), ("groups", self.groups), ("probes", self.probes)):
            Path(d, name + ".json").write_text(json.dumps(what), encoding="utf-8")
        Path(d, "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in self.ledger), encoding="utf-8")

    def test_plan_on_a_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            self.fixture(d)
            before = sorted(os.listdir(d))
            r = self.run_tool("plan", "--fixture", d, "--now", str(NOW), "--json")
            self.assertEqual(dict(self.plan(), unread=[], kept_here=None), json.loads(r.stdout), r.stderr)
            self.assertIn("-> lease n2: 7.0 days since its clean", self.run_tool("plan", "--fixture", d, "--now", str(NOW)).stdout)
            self.assertEqual(before, sorted(os.listdir(d)))     # and it wrote nothing
            self.off("n2-gpt", "the owner parks this row")
            self.ledger[0]["at"] = NOW - 6.5 * DAY
            for name, what in (("switches.json", json.dumps(self.sw)), ("ledger.jsonl", "\n".join(map(json.dumps, self.ledger)))):
                with open(os.path.join(d, name), "w") as f:
                    f.write(what)
            out = self.run_tool("plan", "--fixture", d, "--now", str(NOW)).stdout
            self.assertIn("-> lease n1", out)
            self.assertIn("passed over: n2 is due", out)
            self.assertNotIn("no drain", out)
            out = self.run_tool("status", "--fixture", d, "--now", str(NOW)).stdout
            self.assertIn("-> lease n1", out)
            self.assertIn("passed over: n2 is due", out)
            os.remove(os.path.join(d, "switches.json"))
            r = self.run_tool("plan", "--fixture", d, "--now", str(NOW))
            self.assertEqual((0, "no drain: the lane switches did not read\n"), (r.returncode, r.stdout))
            for when in ("nan", "inf", "1e30"):
                r = self.run_tool("plan", "--fixture", d, "--now", when)
                self.assertEqual((2, ""), (r.returncode, r.stdout), r.stderr)
                self.assertIn("--now", r.stderr)
                self.assertNotIn("Traceback", r.stderr)
            os.rename(os.path.join(d, "ledger.jsonl"), os.path.join(d, "kept"))
            self.assertEqual(0, self.run_tool("plan", "--fixture", d, "--now", str(NOW)).returncode)
            os.symlink(os.path.join(d, "gone"), os.path.join(d, "ledger.jsonl"))
            r = self.run_tool("plan", "--fixture", d, "--now", str(NOW))
            self.assertEqual((2, ""), (r.returncode, r.stdout))
            self.assertIn("unreadable", r.stderr)
            r = self.run_tool("plan", "--fixture", os.path.join(d, "none"), "--config", os.path.join(d, "careen.json"))
            self.assertEqual((2, ""), (r.returncode, r.stdout))
            self.assertIn("no such folder", r.stderr)
            os.remove(os.path.join(d, "careen.json"))
            self.assertEqual(2, self.run_tool("plan", "--fixture", d).returncode)

    def load_tool(self):
        loader = SourceFileLoader("careen_tool", os.path.join(HERE, "..", "bin", "careen"))
        tool = module_from_spec(spec_from_loader("careen_tool", loader))
        with mock.patch.object(sys, "dont_write_bytecode", True):
            loader.exec_module(tool)
        return tool

    def test_json_nested_past_the_decoder_is_a_reading_that_did_not_answer(self):
        tool = self.load_tool()
        with tempfile.TemporaryDirectory() as d:   # the depth that raises differs by Python: raise it at the decoder
            for name in ("careen.json", "probes.json", "ledger.jsonl"):
                Path(d, name).write_text("[]\n", encoding="utf-8")
            with mock.patch.object(tool.json, "loads", side_effect=RecursionError("too deep")), mock.patch.object(tool.sys, "stderr"):
                self.assertIsNone(tool.read_json(Path(d, "probes.json")))
                self.assertEqual([None], tool.read_ledger(Path(d, "ledger.jsonl")))
                self.assertEqual(2, tool.main(["plan", "--fixture", d]))

    def test_no_config_is_nothing_to_do(self):
        r = self.run_tool("plan")
        self.assertEqual((0, True), (r.returncode, "no config" in r.stdout))
        self.assertEqual(2, self.run_tool("plan", "--now", "1").returncode)

    def test_a_session_is_refused_the_live_tick_and_keeps_no_dry_one(self):
        with tempfile.TemporaryDirectory() as d:
            self.fixture(d)
            for env, word in (({"CLAUDECODE": "1"}, "a session never"), ({"CLAUDE_UNATTENDED": "1"}, "a session never"),
                              ({}, "for plan and tick --dry-run only")):
                r = self.run_tool("tick", "--fixture", d, env=env)
                self.assertEqual((2, ""), (r.returncode, r.stdout))
                self.assertIn(word, r.stderr)
            r = self.run_tool("tick", "--dry-run", "--fixture", d, "--now", str(NOW), env={"CLAUDECODE": "1"})
            self.assertEqual(0, r.returncode, r.stderr)
            self.assertIn("-> lease n2", r.stdout)
            self.assertIn("waits for n1: n1 unsaid (0 of 5)", r.stdout)
            self.assertIn("not logged: a fixture", r.stdout)
            self.assertFalse(Path(d, "ticks.jsonl").exists())

    def test_a_tick_on_a_config_of_its_own_is_not_the_desks(self):
        with tempfile.TemporaryDirectory() as d:
            self.fixture(d)
            tool = self.load_tool()
            got = {"switches": self.sw, "hosts": {"rows": self.rows}, "queue": None, "groups": self.groups, "probes": self.probes}
            Path(d, "home", "lighthouse").mkdir(parents=True)
            Path(d, "careen.json").replace(Path(d, "home", tool.KEY))
            with mock.patch.object(tool.live, "read", return_value=(got, [])), mock.patch.object(tool.live, "not_desk", return_value=None), \
                    mock.patch.object(tool.live, "state_dir", return_value=Path(d, "state")), mock.patch.object(tool.common, "CONFIG", Path(d, "home")), \
                    mock.patch("builtins.print"):
                self.assertEqual(0, tool.main(["tick", "--dry-run", "--config", os.path.join(d, "home", tool.KEY)]))
                self.assertFalse(Path(d, "state").exists())
                self.assertEqual(0, tool.main(["tick", "--dry-run"]))
                self.assertEqual(["careen-ticks.jsonl", "careen.lock"], sorted(os.listdir(Path(d, "state"))))   # never the ledger

    def test_status_names_a_node_down_and_since_when(self):
        self.groups["n3"]["status"] = "TERMINATED"
        self.probes["n3"] = None
        with tempfile.TemporaryDirectory() as d:
            self.fixture(d)
            phase = self.phase("n3")
            ticks = [{"at": NOW - 3 * HOUR, "nodes": [{"node": "n3", "phase": "up", "boot": 1}]}] + [
                {"at": NOW - h * HOUR, "nodes": [{"node": "n3", "phase": phase, "boot": NOW - h * HOUR}]} for h in (2, 1)]
            Path(d, "ticks.jsonl").write_text("".join(json.dumps(x) + "\n" for x in ticks) + '{"at": 1, "no', encoding="utf-8")
            r = self.run_tool("status", "--fixture", d, "--now", str(NOW))
            self.assertIn("n3: %s since %s" % (phase, live.clock(NOW - 2 * HOUR)), r.stdout, r.stderr)
            self.assertIn("2 boots in its last day", r.stdout)   # the one it began the day on is not of that day
            os.remove(os.path.join(d, "switches.json"))
            self.assertIn("n3: not judged", self.run_tool("status", "--fixture", d, "--now", str(NOW)).stdout)

    def test_log_reads_back_what_the_desk_kept(self):
        with tempfile.TemporaryDirectory() as d:
            kept = Path(d, ".local", "state", "regatta")
            live.write_row(kept / "careen-ledger.jsonl", self.ev("lease", "n2", NOW - 60))
            plan = self.plan()
            live.log_tick(kept / "careen-ticks.jsonl", live.tick_row(plan, {"n1": {"rows_say": True, "queue_says": False, "agree": False}}, [], True))
            self.assertEqual(2, self.run_tool("log", "-n", "0", env={"HOME": d}).returncode)
            r = self.run_tool("log", env={"HOME": d})
            self.assertEqual(0, r.returncode, r.stderr)
            self.assertIn("ledger  n2 lease", r.stdout)
            self.assertIn("dry  n1 up", r.stdout)
            self.assertIn("this host's own: not the desk's host", r.stdout)
            self.assertIn("n1: work waited in 1 ticks; the two signals agreed in 0, stood apart in 1", r.stdout)


class Demand(Rule):
    """The rows' `waits` beside the queue's entries, each saying yes, no or that it cannot tell."""
    def setUp(self):
        super().setUp()
        self.queue = {"bad_stores": [], "unreadable": None, "entries": []}
        for r in self.rows:
            cli = "codex" if r.endswith("-gpt") else "antigravity" if r.endswith("-agy") else "claude"
            self.rows[r]["takes"] = {cli: "low"}

    def entry(self, **kw):
        self.queue["entries"].append(dict({"qid": "fleet:q", "state": "queued", "host": None}, **kw))

    def said(self, name="n1"):
        d = careen.demand(self.cfg, {"rows": self.rows}, self.queue, self.sw, NOW)[name]
        return d["rows_say"], d["queue_says"], d["agree"]

    def count(self, name="n1"):
        return careen.demand(self.cfg, {"rows": self.rows}, self.queue, self.sw, NOW)[name]["queue"]

    def test_the_signals_agree_and_disagree(self):
        self.assertEqual((False, False, True), self.said())
        self.entry()
        self.assertEqual((False, True, False), self.said())
        self.rows["n1"]["waits"] = "high"
        self.assertEqual((True, True, True), self.said())
        self.assertEqual((False, True, False), self.said("n2"))
        self.queue["entries"] = []
        self.assertEqual((True, False, False), self.said())

    def test_a_row_older_than_its_period_says_nothing(self):
        for change, word in (({"at": NOW - 31 * MIN, "waits": "high"}, "silent"), ({"at": NOW + HOUR}, "silent"), ({"takes": None}, "unsaid")):
            with self.subTest(word):
                self.rows["n1"] = dict(self.rows["n2"], **change)
                d = careen.demand(self.cfg, {"rows": self.rows}, self.queue, self.sw, NOW)["n1"]
                self.assertEqual((word, None, None), (d["rows"]["n1"]["waits"], d["rows_say"], d["agree"]))
        self.rows["n1-gpt"]["waits"] = "low"             # another row that can tell still says yes
        self.assertTrue(self.said()[0])
        self.queue["unreadable"] = "the ref"
        self.assertEqual((True, None, None), self.said())

    def test_an_entry_pinned_to_a_laid_up_node(self):
        for r in ("n1", "n1-gpt", "n1-agy"):
            self.rows[r]["at"] = NOW - 9 * HOUR
        self.entry(host="N1")
        self.assertEqual((None, True, None), self.said())
        self.assertEqual({"eligible": 1, "shut": 0, "pinned": 1, "held": 0}, self.count())
        self.assertEqual({"eligible": 0, "shut": 0, "pinned": 0, "held": 0}, self.count("n2"))
        self.queue["entries"][0]["after"] = ["other"]     # pinned still, but nothing a start would help
        self.assertEqual({"eligible": 0, "shut": 0, "pinned": 1, "held": 0}, self.count())

    def test_what_no_node_could_start_now_is_no_demand(self):
        for kw in ({"after": ["b"]}, {"wip_hold": "held"}, {"finish_hold": "held"}, {"not_before": NOW + 9}, {"running_on": "elsewhere"},
                   {"redraw_owed": "codex"}, {"inelig_n1": 5, "inelig_n1-gpt": 5}, {"refused_by": {"n1": NOW - MIN}},
                   {"refused_by": {"n1": NOW - 9 * HOUR}, "refused_until": {"n1": NOW + 9}}, {"state": "parked"}, {"state": "done", "claimed_by": "n1"},
                   {"state": "ended", "claimed_by": "n1"}, {"qid": "local=_spawn:q"}, {"migrate_parked": "x"},
                   {"pinned_why": "diverged work: a and b"}):
            with self.subTest(str(kw)):
                self.queue["entries"] = []
                self.entry(**kw)
                self.assertEqual({"eligible": 0, "shut": 0, "pinned": 0, "held": 0}, self.count())
        self.queue["entries"] = []
        self.entry(after=["b"], after_clear_at=NOW - 5, not_before=NOW - 5, refused_by={"n1": NOW - 2 * HOUR})
        self.entry(state="running", running_on="n1-gpt", claimed_by="n1-gpt")
        self.entry(arm_need="codex")
        self.rows["n1-gpt"]["takes"] = {}                 # no login of it has room
        self.assertEqual({"eligible": 1, "shut": 1, "pinned": 0, "held": 1}, self.count())

    def test_a_rows_word_shuts_only_what_it_speaks_of(self):
        def one(slots, takes, off=None, **kw):
            self.rows["n1"].update(slots=dict(zip(("busy", "cap"), slots)), takes=takes)
            self.sw["hosts"]["n1"] = dict({"builds": "on", "finishes": "on"}, **(off or {}))
            self.queue["entries"] = []
            self.entry(**kw)
            c = self.count()
            return "eligible" if c["eligible"] else "shut" if c["shut"] else ""
        low = {"claude": "high"}
        for want, args, kw in (("eligible", ((6, 5), {}), {}),              # past its cap: no room, which is no famine
                               ("eligible", ((4, 5), low), {}),             # one slot, kept for high work
                               ("shut", ((0, 0), {}), {}), ("shut", ((1, 5), {}), {}),
                               ("shut", ((1, 5), low), {"priority": "low"}), ("eligible", ((1, 5), low), {"priority": "force"}),
                               ("shut", ((4, 5), {}), {}), ("shut", ((5, 5), {}), {}), ("shut", ((0, 1), {}), {}),   # not yet for want of room
                               ("shut", ((0, 1), low), {"priority": "low"}), ("eligible", ((1, 1), low), {"priority": "low"}),
                               ("eligible", ((1, 5), {}, {"builds": "off"}), {"kind": "finish"}), ("shut", ((1, 5), {}, {"finishes": "off"}), {"kind": "finish"}),
                               ("shut", ((0, 0), {}), {"kind": "finish"}), ("shut", ((0, 0), {}), {"host": "n1"}),
                               ("eligible", ((1, 5), {}), {"host": "n1"}), ("shut", ((1, 5), {}, {"builds": "off"}), {"host": "n1"}),
                               ("shut", ((1, 5), low, {"builds": "off:n0"}), {"host": "n1"}), ("shut", ((1, 5), low, {"builds": "held"}), {}),
                               ("eligible", ((1, 5), {}), {"host": "n1", "qid": "scope=x:q"})):
            with self.subTest(str((args, kw))):
                self.assertEqual(want, one(*args, **kw))

    def test_work_the_row_says_no_login_can_take_is_shut(self):
        self.rows["n1"]["login_holds"] = {"fleet:q": "no login has room"}
        self.entry(host="n1")
        self.assertEqual({"eligible": 0, "shut": 1, "pinned": 1, "held": 0}, self.count())

    def test_a_typed_harness_names_the_cli(self):
        for kw in ({"args": ["--harness", "codex"]}, {"args": ["--harness=codex"]}, {"harness": "codex"}, {"arm_need": "codex"},
                   {"env": {"DISPATCH_ARM": "x"}, "needs": ["keep", "codex"]}):
            self.queue["entries"] = []
            self.entry(inelig_n1=5, **kw)
            self.assertEqual(1, self.count()["eligible"], kw)

    def test_agreement_counts_only_ticks_that_heard_work(self):
        ticks = [{"at": 1, "demand": {"n1": {"rows_say": r, "queue_says": q, "agree": a}}}
                 for r, q, a in ((False, False, True), (True, True, True), (True, False, False), (None, True, None))]
        self.assertEqual({"n1": {"work": 3, "agreed": 1, "apart": 1, "unsaid": 1}}, careen.agreement(ticks))


class Live(Rule):
    """The live readers on stand-in programs, and the files they keep."""
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        path = mock.patch.dict(os.environ, {"PATH": "%s:%s" % (self.d, os.environ["PATH"])})
        path.start()
        self.addCleanup(path.stop)
        self.node = self.cfg["nodes"][0]

    def stub(self, name, body):
        p = self.d / name
        p.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        p.chmod(0o755)
        return p

    def cloud(self, target="RUNNING", status="RUNNING", instance="n1-agent", stable="true", sizes=None):
        held = [{"instance": "https://x/zones/z/instances/" + instance, "instanceStatus": status, "targetStatus": target}]
        if sizes is None:
            sizes = {"targetSize": 0 if target in ("STOPPED", "SUSPENDED") else 1,
                     "targetStoppedSize": int(target == "STOPPED"), "targetSuspendedSize": int(target == "SUSPENDED")}
        head = dict(sizes, status={"isStable": json.loads(stable)})
        self.stub("gcloud", """printf '%%s\\n' "$*" >> "%s/calls"
case "$*" in *--async*) echo "unrecognized arguments: --async" >&2; exit 2;; esac
case "$*" in *--project=example-pa*--zone=us-east5-a*--format=json*) ;; *) exit 9;; esac
case "$*" in *--instances=*) printf '%%s' '[{"instanceName": "n1-agent", "status": "SUCCESS"}]';;
*list-instances*) printf '%%s' '%s';; *managed*) printf '%%s' '%s';;
*) printf '%%s' '{"lastStartTimestamp": "2026-12-26T22:22:49.259-08:00"}';; esac""" % (self.d, json.dumps(held), json.dumps(head)))

    def test_group_size_counts_every_target_and_refuses_incomplete_or_invalid_counts(self):
        for sizes in ({}, {"targetSize": None}, {"targetSize": True}, {"targetSize": -1, "targetStoppedSize": 2},
                      {"targetSize": 0}, {"targetSize": 1, "targetStoppedSize": 1},
                      {"targetSize": 1, "targetSuspendedSize": 1},
                      {"targetSize": 0, "targetStoppedSize": 1, "targetSuspendedSize": 1},
                      {"targetSize": 1, "targetStoppedSize": "0"}, {"targetSize": 1, "targetSuspendedSize": None}):
            with self.subTest(sizes):
                self.cloud(sizes=sizes)
                self.assertIn("alone", live.group(self.cfg, self.node)[1])
        self.cloud(sizes={"targetSize": 1})  # optional zero counts may be omitted by the provider
        self.assertIsNone(live.group(self.cfg, self.node)[1])

    def test_a_group_says_what_it_was_asked_for(self):
        self.cloud()
        g, why = live.group(self.cfg, self.node)
        self.assertEqual((None, True, "RUNNING", "RUNNING", 1798352569), (why, g["stable"], g["status"], g["target"], int(g["started"])))
        self.assertNotRegex((self.d / "calls").read_text(), "delete|stop|start|recreate|update|resize")
        self.cloud(target="STOPPED", status="TERMINATED")
        self.assertEqual("STOPPED", live.group(self.cfg, self.node)[0]["target"])
        for kw, word in (({"instance": "other"}, "alone"), ({"target": ""}, "asked for"), ({"stable": "null"}, "asked for")):
            self.cloud(**kw)
            self.assertIn(word, live.group(self.cfg, self.node)[1])
        crash = "ERROR: gcloud crashed (OperationalError): database is locked\\n\\nTo check gcloud for common problems, run:\\n  gcloud info --run-diagnostics"
        self.stub("gcloud", 'echo x >> "%s/tries"; printf "%s" >&2; exit 1' % (self.d, crash))
        self.assertIn("database is locked", live.group(self.cfg, self.node)[1])
        self.assertEqual(2, len((self.d / "tries").read_text().split()))
        self.stub("gcloud", "echo denied >&2; exit 1")
        self.assertEqual((None, "its group: exit 1: denied"), live.group(self.cfg, self.node))

    def test_ssh_is_asked_twice_and_a_node_that_is_off_never(self):
        ok = "host n1-agent.c\nat 100\nboot 50\nclis 2\nlogins 4\nfloor 1\n"
        self.stub("ssh", 'echo x >> "%s/asked"; [ "$(wc -l < "%s/asked")" -ge 2 ] || exit 255\nprintf "%s"; echo %s'
                  % (self.d, self.d, ok.replace("\n", "\\n"), live.burst_nodes.SENTINEL))
        self.assertEqual(({"at": 100, "boot": 50, "clis": 2, "logins": 4, "floor": 1}, None), live.probe(self.node))
        self.assertIsNone(live.read_probe(self.node, ok.replace("n1-agent", "n2-agent").splitlines()))
        self.assertIsNone(live.read_probe(self.node, ok.replace("clis 2", "clis").splitlines()))
        self.stub("ssh", 'echo x >> "%s/more"; exit 255' % self.d)
        self.assertEqual((None, "ssh did not answer"), live.probe(self.node))
        self.cloud(target="STOPPED", status="TERMINATED")
        (g, p), whys = live.one_node(self.cfg, self.node)
        self.assertEqual(("STOPPED", None, []), (g["target"], p, whys))
        self.assertEqual(2, len((self.d / "more").read_text().split()))

    @unittest.skipUnless(sys.platform.startswith("linux"), "the nodes run Linux: the probe reads /proc")
    def test_the_probe_itself(self):
        self.stub("hostname", "echo n1-agent")
        procs = (("claude", "claude --resume"), ("codex", "/x/@openai/codex/bin/codex"), ("2.1.358", "/h/claude/versions/2.1.358 -p"),
                 ("node", "/usr/bin/node --no-warnings /usr/bin/gemini"), ("node", "node /x/@google/gemini-cli/dist/index.js"),   # five, then none
                 ("rg", "/x/@openai/codex/vendor/rg -n x"), ("node", "node /x/orca/daemon.js"), ("bash", "bash /x/claude"), ("claudette", "claudette"),
                 ("vim", "vim gemini"), ("sh", "sh -c claude|codex"))
        for name, i in (("comm", 0), ("args", 1)):
            (self.d / name).write_text("".join("%7d %s\n" % (n + 10, p[i]) for n, p in enumerate(procs)), encoding="utf-8")
        self.stub("ps", 'case "$*" in *"-p 1"*) echo systemd;; *args*) cat "%s/args";; *) cat "%s/comm";; esac' % (self.d, self.d))
        self.stub("ssh", 'for last; do :; done; exec sh -c "$last"')
        node_up, reef = self.d / "modules/wharf-runs/node/node-up.py", self.d / "modules/lighthouse/bin/reef"
        for f, text in ((node_up, "print('[{}, {}, {}]')"), (reef, "#!/bin/sh\necho mode=on,run=2-8"), (self.d / "home", str(self.d))):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        reef.chmod(0o755)
        with mock.patch.dict(os.environ, {"REGATTA_CONFIG": str(self.d)}):
            p, why = live.probe(self.node)
            self.assertEqual((None, 5, 3, 2), (why, p["clis"], p["logins"], p["floor"]))
            self.assertLess(abs(time.time() - p["at"]), 60)
            node_up.unlink()
            self.assertNotIn("logins", live.probe(self.node)[0])
            self.stub("ps", "exit 1")                      # a /proc that hides others' processes is no empty node
            self.assertIsNone(live.probe(self.node)[0])

    def test_the_fleet_is_read_whole_or_said_unread(self):
        good = json.dumps(self.sw)
        self.stub("dispatch", 'echo x >> "%s/d"; [ "$(wc -l < "%s/d")" -ge 2 ] && printf "%%s" \'%s\' || printf "%%s" \'%s\''
                  % (self.d, self.d, good, json.dumps(dict(self.sw, offline="a busy clone"))))
        self.stub("dispatch-queue", 'case "$*" in "hosts get") echo "{}";; "list --all --json") echo torn;; esac')
        got, whys = live.fleet(types.SimpleNamespace(tool=lambda n: self.d / n), self.cfg)
        self.assertEqual((self.sw, {}, None), (got["switches"], got["hosts"], got["queue"]))
        self.assertEqual(["the queue: it printed no JSON"], whys)
        self.stub("dispatch", "echo '%s'" % json.dumps(dict(self.sw, offline="home unreachable")))
        self.stub("dispatch-queue", """case "$1" in hosts) echo '{"rows": {}, "unreadable": "torn"}';; *) echo '{"entries": [], "unreadable": true, "why": ["fleet: old"]}';; esac""")
        whys = live.fleet(types.SimpleNamespace(tool=lambda n: self.d / n), self.cfg)[1]
        self.assertEqual(3, len(whys))                     # each printed JSON and exited 0, and said it did not read
        for word, why in zip(("home unreachable", "the hosts' rows: torn", "fleet: old"), whys):
            self.assertIn(word, why)

    def test_a_read_past_its_time_leaves_nothing_running(self):
        slow = self.stub("slow", 'sleep 60 & echo $! > "%s/pid"; wait' % self.d)
        began = time.time()
        self.assertEqual((None, "no answer in 1 s"), live.ask_json([slow], 1))
        self.assertLess(time.time() - began, 30)
        pid, state = (self.d / "pid").read_text().strip(), "S"
        while state[:1] not in ("", "Z") and time.time() - began < 30:   # gone, or dead and not reaped yet
            time.sleep(0.05)
            state = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
        self.assertIn(state[:1], ("", "Z"))

    def test_a_ctrl_c_ends_what_was_asked(self):
        slow = self.stub("slow", "sleep 60")
        began, node = time.time(), self.cfg["nodes"][0]
        def cut(common, cfg):
            while not live.LIVE and time.time() - began < 30:
                time.sleep(0.01)
            raise KeyboardInterrupt
        self.addCleanup(live.STOP.clear)
        with mock.patch.object(live, "fleet", cut), mock.patch.object(live, "one_node", lambda cfg, n: ((None, None), [live.ask_json([slow], 50)[1]])):
            with self.assertRaises(KeyboardInterrupt):
                live.read(None, dict(self.cfg, nodes=[node]))
        self.assertLess(time.time() - began, 40)
        self.assertEqual((None, "called off"), live.ask_json([slow], 50))

    def test_a_ctrl_c_asks_no_second_ssh(self):
        self.addCleanup(live.STOP.clear)
        with mock.patch.object(live, "ssh_try", side_effect=lambda *a, **kw: (live.STOP.set(), ("fail", []))[1]) as ssh:
            self.assertEqual((None, "called off"), live.probe(self.node))
        self.assertEqual(1, ssh.call_count)

    def test_a_torn_row_is_healed_before_the_next(self):
        path = self.d / "state" / "careen-ledger.jsonl"
        live.write_row(path, {"at": 1})
        with path.open("a") as f:
            f.write('{"at": 2, "eve')
        live.write_row(path, {"at": 3})
        with path.open("a") as f:
            f.write('{"at": 4}')                           # whole but for its newline
        live.write_row(path, {"at": 5})
        self.assertEqual([1, 3, 4, 5], [json.loads(x)["at"] for x in path.read_text().splitlines()])
        with path.open("a") as f:
            f.write("{" * 70000)                           # longer than any row: not mended, so not added to
        with self.assertRaises(OSError):
            live.write_row(path, {"at": 6})

    def test_the_log_drops_its_older_half_past_its_bound(self):
        path = self.d / "careen-ticks.jsonl"
        with mock.patch.object(live, "LOG_MAX", 40):
            for i in range(8):
                live.log_tick(path, {"at": i})
        kept = [json.loads(x)["at"] for x in path.read_text().splitlines()]
        self.assertEqual((7, True), (kept[-1], len(kept) < 8))

    def test_only_the_desk_itself_keeps_a_tick(self):
        for host, home, label, want in (("desk1", "desk1", None, None), ("desk1", "desk1", "X=1", "a session"), ("desk2", "desk1", None, "not the desk's host"),
                                        ("n1-gpt", "n1-gpt", None, "a node of careen's own"), ("desk1", None, None, "not the desk's host")):
            c = types.SimpleNamespace(host_name=lambda: host, role_home=lambda *a: (home, "", ""), unattended_caller=lambda: label)
            with mock.patch.dict(os.environ):
                for k in ("CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "GEMINI_CLI"):
                    os.environ.pop(k, None)
                self.assertEqual(want, live.not_desk(c, self.cfg))


if __name__ == "__main__":
    unittest.main()

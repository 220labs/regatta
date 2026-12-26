#!/usr/bin/env python3
"""lighthouse's lib/burst_window.py on burst's own bill() and uncommitted rows: what a window charges, what it reserves
as unproved, and what it refuses. Made-up accounts, projects and VMs.
    python3 modules/lighthouse/tests/burst_window_test.py"""
import datetime as dt
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import burst as rule  # noqa: E402
import burst_live as live  # noqa: E402
import burst_window as window  # noqa: E402

H = 3600
MONTH = dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc).timestamp()
A1, B1, B2 = "example-pa/us-east5-a/fast-1", "example-pb/us-east5-b/fast-2", "example-pb/us-east5-b/fast-3"
PROJECTS = {"example-pa": "A", "example-pb": "B"}


def vm(name, where, usd=1.0):
    return dict(zip(("project", "zone", "instance"), where.split("/")), name=name, alias=name, usd_per_hour=usd)


def st(status, start=None, stop=None):
    return {"status": status, "last_start": start, "last_stop": stop}


class Window(unittest.TestCase):
    """Each VM costs 1 USD an hour, and unproved time 2, so an amount says which of the two it is."""
    def setUp(self):
        self.vms, self.track, self.bill, self.rows, self.pending = [vm("a", A1)], None, None, [], []
        self.now = self.since = MONTH + 240 * H

    def tick(self, hours, land=None, rows=True, **sts):
        """One tick HOURS on, as burst's: read, bill, fold, then append the first LAND pending rows (None: all)."""
        self.now += hours * H
        cfg = {"vms": self.vms, "bars": {"ip_usd_per_hour": 0}}
        self.bill = self.bill or rule.first_bill(cfg, self.now)
        rule.added_bill(self.bill, cfg, self.now)
        new, self.bill = rule.bill(self.bill, sts, cfg, self.now)
        new = [dict(r, where=self.bill["where"][r["vm"]]) for r in new]
        rates = {rule.where(v): 2.0 for v in self.vms}
        got = window.fold(self.track, self.vms, sts, self.rows if rows else None, self.now, rates)
        self.track = json.loads(json.dumps(got))
        self.assertTrue(window.readable(self.track))
        self.pending = rule.uncommitted(self.pending + new, self.rows)
        got = self.read()
        self.rows = self.rows + self.pending[:land]
        self.pending = [] if land is None else self.pending
        return got

    def read(self, alias="A", since=None, until=None, **kw):
        got = window.window(kw.get("track", self.track), kw.get("rows", self.rows), self.pending,
                            kw.get("projects", PROJECTS), {alias: (self.since if since is None else since, until)},
                            kw.get("now", self.now))
        return dict(got["accounts"][alias], why={c for c, _ in got["why"] + got["accounts"][alias]["why"]})

    def expect(self, got, usd, uncovered, why=()):
        self.assertEqual(got["why"], set(why))
        for k, want in (("usd", usd), ("uncovered_usd", uncovered)):
            self.assertIsNone(got[k]) if want is None else self.assertAlmostEqual(got[k], want, 3)

    def settle(self):
        """A VM down since before the window: proved, so it reserves nothing."""
        self.expect(self.tick(1, a=st("TERMINATED", self.since - 9 * H, self.since - 8 * H)), 0, 0)

    def test_a_run_is_charged_once_and_split_at_the_window_and_the_month(self):
        self.since = MONTH - 5 * H
        self.now = MONTH - 4 * H
        self.settle()
        self.tick(1, a=st("RUNNING", self.now, self.since - 8 * H))
        self.expect(self.tick(4, a=st("RUNNING", MONTH - 3 * H)), 5, 0)
        self.assertAlmostEqual(rule.month_spend(self.rows, self.now), 2)   # the month's view holds its own part alone
        self.expect(self.read(since=MONTH - H, until=MONTH + H), 2, 0)
        self.assertEqual(self.read()["settled"], self.now)
        self.expect(self.read(now=self.now + H), 5, 2)   # not looked at since the tick: up, so it may still run

    def test_a_partial_append_counts_each_moment_once_and_a_lost_row_comes_back(self):
        self.settle()
        run = st("RUNNING", self.now, self.since - 8 * H)
        self.tick(1, land=0, a=run)
        self.expect(self.tick(1, land=1, a=run), 2, 0)
        self.expect(self.tick(1, rows=False, a=run), 3, 0)
        self.expect(self.read(), 3, 0)
        self.rows.pop()                       # the last tick's append never landed: no count held it yet
        self.expect(self.read(), 2, 2)
        self.expect(self.tick(1, a=run), 3, 2)
        self.expect(self.read(rows=self.rows[1:]), None, None, ["ledger-short"])
        self.expect(self.read(rows=[]), None, None, ["ledger-short"])
        self.expect(self.read(rows=[dict(self.rows[0], usd=0)] + self.rows[1:]), None, None, ["ledger-short"])
        self.rows = []
        self.expect(self.tick(1, a=run), None, None, ["ledger-short"])   # nor does a tick forget

    def test_what_does_not_read_is_no_amount(self):
        self.settle()
        self.expect(self.read(rows=None), None, None, ["ledger-unread"])
        self.expect(self.read(track=None), None, None, ["track-unread"])
        self.expect(self.read(track=dict(self.track, vms={A1: {}})), None, None, ["track-unread"])
        self.expect(self.read(now=self.now - 1), None, None, ["clock-back"])
        self.expect(self.read(since=self.now + 1), None, None, ["window-unread"])
        self.assertEqual(window.fold(self.track, [], {}, [], self.now - 1, {}), self.track)
        self.assertIsNone(window.fold(None, None, {}, [], self.now, {}))   # no config read yet: no adoption

    def test_a_row_no_account_owns_is_refused_while_the_window_holds_it(self):
        self.settle()
        row = {"at": self.now, "vm": "a", "from": self.now - H, "seconds": H, "usd": 1}
        for more, code in (({}, "row-nameless"), ({"where": "a"}, "row-nameless"),
                           ({"where": "example-pz/us-east5-a/x"}, "row-unmapped")):
            self.expect(self.read(rows=self.rows + [dict(row, **more)]), None, None, [code])
        self.expect(self.read(rows=self.rows + [row], since=self.now), 0, 0)   # older than the credit reading
        self.expect(self.read(projects={}, now=self.now + H), None, None, ["vm-unmapped"])

    def test_a_retired_project_keeps_what_it_spent_and_a_vm_let_go_up_bills_on(self):
        self.vms.append(vm("b", B1))
        down = st("TERMINATED", self.since - 9 * H, self.since - 8 * H)
        self.tick(1, a=down, b=st("RUNNING", self.since))
        self.vms.pop()
        self.tick(1, a=down)
        self.expect(self.read("B"), 1, 2)
        self.vms.append(vm("b", B1))
        self.tick(1, a=down, b=st("TERMINATED", self.since, self.now))
        self.vms.pop()
        read, before = self.now, self.track
        self.tick(5, a=down)                  # let go in a gap no tick saw: it may have run in it
        self.expect(self.read("B"), 2, 10)
        self.assertEqual(self.read("B")["settled"], read)
        self.now, self.track = read, before
        self.tick(1 / 60, a=down)
        self.tick(5, a=down)
        self.expect(self.read("B"), 2, 0)     # let go just read down: nothing runs on
        self.assertEqual(self.read("B")["settled"], self.track["at"])

    def test_a_vm_let_go_a_minute_after_it_ran_stays_reserved(self):
        down, start = (self.since - 9 * H, self.since - 8 * H), self.since + H + 5
        for ran, usd in ((st("RUNNING", start, down[1]), 55 / H), (st("STOPPING", start, down[1]), 0),
                         (st("SUSPENDED", start, down[1]), 0)):
            with self.subTest(ran["status"]):
                self.setUp()
                self.settle()
                settled = self.now
                self.tick(1 / 60, a=ran)
                self.vms = []
                self.tick(1 / 60)
                self.expect(self.tick(5), usd, 2 * (5 + 2 / 60) - (2 / 60 if usd else 0))
                self.assertEqual(self.read()["settled"], settled + (60 if usd else 0))
        self.setUp()
        self.settle()
        self.tick(1 / 60, a=None)             # a describe that failed proves no run: down within GAP, it is done
        self.vms = []
        self.tick(1 / 60)
        self.expect(self.tick(5), 0, 0)

    def test_unproved_time_without_a_reviewed_rate_is_no_amount(self):
        track = window.fold(None, self.vms, {"a": st("RUNNING", self.now)}, [], self.now, {})
        self.expect(self.read(track=track, now=self.now + H), None, None, ["rate-missing"])

    def test_a_vm_let_go_unread_stays_reserved_until_a_person_settles_it(self):
        self.settle()
        settled, a, wrong = self.now, self.vms, [vm("a", "example-pq/us-east5-a/fast-1")]
        self.tick(4, a=None)
        self.vms = wrong                      # a mistyped project, which no describe answers for, for one tick
        self.tick(1, a=None)
        self.vms = []
        self.expect(self.tick(1), None, None, ["vm-unmapped"])
        self.track = window.forget(self.track, rule.where(wrong[0]))
        self.expect(self.read(), 0, 12)
        self.assertEqual(self.read()["settled"], settled)
        self.vms = a
        self.expect(self.tick(1, a=st("TERMINATED", self.since - 9 * H, self.since - 8 * H)), 0, 0)

    def test_another_instance_in_its_place_proves_nothing_of_the_one_before(self):
        self.settle()
        self.now += 6 * H                     # no tick: it may have run, been deleted and made again
        self.expect(self.tick(1, a=st("RUNNING", self.now)), 1, 2 * 6)
        self.tick(1, a=st("ABSENT"))
        self.expect(self.tick(1 / 60, a=st("ABSENT")), 2, 12)
        self.expect(self.tick(5, a=st("ABSENT")), 2, 12 + 10)

    def test_a_rename_keeps_its_history_and_a_replacement_starts_its_own(self):
        self.vms = [vm("b", B1)]
        self.tick(1, b=st("RUNNING", self.since))
        self.vms = [vm("c", B1)]
        self.tick(1, c=st("RUNNING", self.since))
        self.expect(self.read("B"), 2, 0)
        self.vms = [vm("c", B2)]              # another machine under the name: its hours before its run are unproved
        self.bill = None
        self.tick(1, c=st("RUNNING", self.now))
        self.expect(self.read("B"), 3, 2 * (2 + 1))
        self.assertEqual([w for w, _, _ in self.read("B")["uncovered"]], [B1, B2])

    def test_cold_adoption_and_an_added_vm_reserve_what_describe_cannot_prove(self):
        self.now += 10 * H
        self.expect(self.tick(0, a=None), 0, 20)          # never read: all of it
        self.assertIsNone(self.read()["settled"])
        self.expect(self.tick(1, a=st("TERMINATED", self.since + 4 * H, self.since + 6 * H)), 2, 8)
        self.vms.append(vm("a2", A1 + "0"))
        down = st("TERMINATED", self.since + 4 * H, self.since + 6 * H)
        self.expect(self.tick(1, a=down, a2=st("ABSENT")), 2, 8 + 24)
        lower = window.fold(self.track, self.vms, {"a": down, "a2": st("ABSENT")}, self.rows, self.now, {A1: 1.0})
        self.expect(self.read(track=lower), 2, 8 + 24)    # a lower rate since frees none of it
        self.tick(1 / 60, a=down, a2=st("ABSENT"))
        self.expect(self.read(since=self.now - 60), 0, 0)  # a later credit reading leaves the unproved time behind
        self.expect(self.read(since=self.since - H), 2, 8 + 24 + 4)   # an earlier one, repaired, reaches further back

    def test_a_re_arm_while_stopping_loses_nothing(self):
        self.settle()
        start = self.now
        self.tick(1, a=st("STOPPING", start, self.since - 8 * H))
        self.expect(self.read(), 0, 2)
        self.assertEqual(self.read()["settled"], start)
        self.bill = live.rearm_bill(self.bill, {"vms": self.vms}, self.now)
        self.expect(self.tick(1, a=st("STOPPING", start, self.since - 8 * H)), 0, 4)
        self.expect(self.tick(1, a=st("TERMINATED", start, start + 2.5 * H)), 2.5, 0)

    def test_a_stretch_bill_owes_or_never_charges_stays_reserved(self):
        self.settle()
        self.vms = [dict(vm("a", A1), usd_per_hour=None)]
        run = st("RUNNING", self.now, self.since - 8 * H)
        self.expect(self.tick(1, a=run), 0, 2)            # no price yet: owed
        self.vms = [vm("a", A1)]
        self.expect(self.tick(1, a=run), 2, 0)
        self.tick(1, a=st("TERMINATED", run["last_start"], self.now))
        stopped = self.now - H                             # as the last describe gave it
        self.expect(self.tick(1, a=st("TERMINATED", self.now + H / 2, stopped)), 3, 1)   # a start, and no stop since


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""S17's one verdict over S13's snapshot and S16's evidence (docs/spend-guard-s2-redo-2026-12-22.md): what it proposes,
what holds or drains whom, and that it does nothing by itself. Synthetic VMs and accounts, no network. Called by burst.sh:
    python3 burst_decide_test.py <bin/burst> <scratch dir>"""
import copy
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import burst_evidence_test as base   # its fixture, and the scratch config dir it insists on
import burst_decide as decider  # noqa: E402  (base puts lib/ on the path)

live, rule, nodes, b = base.live, base.rule, base.nodes, base.b
A1, B1, B2, MT, NOW, W_REP = base.A1, base.B1, base.B2, base.MT, base.NOW, base.W_REP
JOB = {"labels": ["self-hosted", "Linux", "linux-share", "linux-heavy"], "age_s": 900}
WORDS = {A1: "fast-1", B1: "fast-2", B2: "fast-3"}


class Decide(base.Evidence):
    def setUp(self):
        super().setUp()
        self.units = {}
        self.d.state["bill"] = {"at": NOW - 60, "where": dict(self.d.state["where"]), "running": [], "unbilled": {},
                                "off": dict.fromkeys(WORDS, NOW - 60)}
        self.d.state["requests"] = {}

    def up(self, w, since=NOW - 7200, units=("r1",), **kw):
        self.by_where[w] = dict({"status": "RUNNING", "machine_type": MT, "spot": True, "last_start": since}, **kw)
        self.units[w] = None if units is None else {"%s-%s" % (WORDS.get(w, w.split("/")[2]), u) for u in units}

    def gather(self, snap, jobs=0, readonly=True, **kw):
        def read_units(vm):
            got = self.units.get(rule.where(vm))
            return got is not None, got or set()
        with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe), \
                patch.object(nodes, "read_units", read_units), \
                patch.object(live, "time", SimpleNamespace(time=lambda: self.clock[0])):     # it stamps the units it read
            return base.evidence.gather(b, snap, self.args, readonly=readonly, clock=lambda: self.clock[0],
                                        actions=self.fake_actions(jobs=[dict(JOB) for _ in range(jobs)], **kw))

    def decide(self, snap=None, now=None, jobs=0, ev=None, **kw):
        """decide() asked twice: the same answer, and neither input touched."""
        snap = snap or self.snap()
        ev = ev or self.gather(snap, jobs, **kw)
        now, was = self.clock[0] if now is None else now, (repr(snap), repr(ev))
        got, again = decider.decide(snap, ev, now), decider.decide(snap, ev, now)
        self.assertEqual((repr(snap), repr(ev)), was)
        for key in ("moves", "journal", "faults", "said", "summary"):
            self.assertEqual(got[key], again[key], key)
        if got["journal"] is not None:   # a later save of the tick goes through the answer's own binding
            self.assertEqual(base.bguard.save(got["state"], got["binding"]), got["journal"])
        return got

    def levels(self, got):
        return {x: a["state"] if a["state"] != "run" else "hold" if a["hold"] else "run"
                for x, a in got["limits"]["accounts"].items()}

    def codes(self, got):
        return {c for c, _ in got["faults"]}

    def starts(self, got):
        return [n for verb, n in got["moves"] if verb == "start"]

    def test_a_healthy_queue_starts_and_the_journal_reads_back(self):
        got = self.decide(jobs=30)
        self.assertEqual((got["faults"], self.levels(got)), ([], {"A": "run", "B": "run"}))
        self.assertTrue(self.starts(got))
        back = self.snap(state=got["journal"])
        self.assertEqual((back["mode"], back["faults"], back["writable"]), ("guarded", [], True))
        self.assertEqual(got["journal"]["guard"]["evaluation"], got["summary"])
        self.assertNotIn("example-p", json.dumps(got["summary"]))
        # a recheck with this start counted: the same figures, nothing billed and no rule history moved on
        n, was = self.starts(got)[0], copy.deepcopy(got["state"])
        limits, guard = decider.evaluate_once(self.snap()["policy"], self.snap()["cfg"], got["state"], [],
                                              {rule.where({"project": w.split("/")[0], "zone": w.split("/")[1], "instance": w.split("/")[2]})
                                               for w in WORDS if WORDS[w] == n}, {}, NOW + 5)
        self.assertEqual(got["state"], was)
        self.assertTrue(limits["vms"][guard.where[n]]["up"])

    def test_a_row_waiting_in_the_journal_is_spent_and_an_unread_map_saves_nothing(self):
        self.d.state["uncommitted"] = [{"at": NOW - 60, "usd": 7.0, "vm": "fast-1", "where": A1, "from": NOW - 120, "seconds": 60.0}]
        got = self.decide()
        self.assertAlmostEqual(got["limits"]["month"]["month_spent_usd"], 7.0 + rule.disk_month(self.snap()["cfg"]))
        self.assertEqual(got["journal"]["uncommitted"], self.d.state["uncommitted"])
        self.d.arm["guard"]["map"] = None
        got = self.decide(jobs=30)
        self.assertEqual((got["mode"], got["state"], got["journal"], got["moves"]), ("guarded", None, None, []))
        self.assertIn("map-unread", self.codes(got))

    def test_an_overdue_start_is_marked_dead_and_its_alarm_only_proposed(self):
        self.up(B1, units=())
        self.d.state["requests"] = {B1: NOW - 7200}
        got = self.decide()
        self.assertEqual((got["dead"], got["state"]["requests"], [k for k, body in got["said"] if body]), (["fast-2"], {}, ["start failed: fast-2"]))
        self.assertNotIn("alarms_due", got["state"])
        self.assertIn(("drain", "fast-2"), got["moves"])

    def test_review_r5_transient_policy_loss_preserves_dead_marks(self):
        self.up(A1)
        self.by_where[B1] = {"status": "STAGING", "machine_type": MT, "spot": True, "last_start": NOW - 1000}
        self.d.state["requests"] = {B1: NOW - 1000}         # its graces end on the tick where the policy does not read
        self.d.state["rule"] = {"need_hist": [[NOW - m * 60, 0] for m in range(40, 0, -1)], "started": {A1: NOW - 7200},
                                "power": {A1: "RUNNING"}}
        for lost in ({"budgets": "{corrupt"}, {"config": "{corrupt"}):
            self.clock[0] = NOW
            got = self.decide(snap=self.snap(**lost))
            self.assertEqual((got["moves"], got["journal"]["dead"], got["journal"]["requests"]), ([], {B1: NOW}, {}), lost)
            self.clock[0] = NOW + 60
            got = self.decide(snap=self.snap(state=got["journal"]))
            self.assertEqual((got["moves"], got["dead"]), ([("drain", "fast-1")], ["fast-2"]), lost)

    def test_a_machine_that_joins_the_yard_is_billed_once_or_named_once(self):
        self.d.f.gcp["yard"] = [base.YARD, B1]
        self.d.state["bill"]["owed"] = {B1: [NOW - 9000, NOW - 5000]}
        got = self.decide()
        self.assertEqual([(r["where"], r["seconds"]) for r in got["journal"]["uncommitted"]], [(B1, 4000)])
        self.assertNotIn("yard-owed", self.codes(got))
        self.prices_file.unlink()
        got = self.decide()
        said = dict(got["faults"])["yard-owed"]
        self.assertTrue(B1 in said and "from %d to %d" % (NOW - 9000, NOW - 5000) in said, said)
        self.assertEqual((got["journal"]["uncommitted"], got["journal"]["bill"].get("owed") or {}), ([], {}))

    def test_a_machine_that_joins_the_yard_while_stopping_is_not_billed_for_what_the_ledger_holds(self):
        self.up(B1, since=NOW - 3600)
        self.d.state["bill"].update(at=NOW, running=[B1])
        del self.d.state["bill"]["off"][B1]
        rows, state = [{"at": NOW, "vm": "fast-2", "where": B1, "from": NOW - 3600, "seconds": 3600.0, "usd": 0.09}], None
        for at, stray in ((60, True), (120, False), (180, True)):     # let go of, back while it stops, let go of again
            self.clock[0] = NOW + at
            if at > 60:
                self.by_where[B1]["status"] = "STOPPING"
            snap = self.snap(rows=rows, **({"budgets": {"gcp": self.d.f.gcp, "yards": [B1]}} if stray else {}),
                             **({"state": state} if state else {}))
            state = self.decide(snap=snap)["journal"]
            rows = rows + state["uncommitted"]
        self.assertEqual([(r["from"] - NOW, r["seconds"]) for r in rows if r["where"] == B1], [(-3600, 3600), (0, 60), (60, 120)])

    def test_a_yard_named_by_a_torn_file_alone_is_no_unread_ci_machine(self):
        budgets = {"gcp": {k: v for k, v in self.d.f.gcp.items() if k != "yard"}, "yards": [B2]}
        self.assertNotIn(B2, self.decide(snap=self.snap(budgets=budgets))["limits"]["vms"])

    def test_a_yard_list_misfiled_for_one_tick_loses_no_start_dead_mark_drain_or_cooldown(self):
        self.up(B1, units=())
        self.d.state["requests"] = {B2: NOW - 60}
        self.d.state["dead"] = {B1: NOW - 60}
        self.d.state["rule"] = {"draining": {B1: NOW - 60}, "failed_until": {B2: NOW + 800}, "let_down": {B1: NOW - 60}, "retired": [B1]}
        stray = {"gcp": self.d.f.gcp, "yards": [B1, B2]}
        got = self.decide(snap=self.snap(budgets=stray), jobs=60)
        self.assertNotIn(B2, got["limits"]["vms"])
        self.assertEqual(got["verdict"].state["draining"], {})      # the live drain step knows no VM set aside
        for part, key in ((got["journal"], "requests"), (got["journal"], "dead"), (got["journal"]["rule"], "draining"),
                          (got["journal"]["rule"], "failed_until"), (got["journal"]["rule"], "retired")):
            was = self.d.state if key in self.d.state else self.d.state["rule"]
            self.assertEqual(part[key], was[key], key)
        # a start refused later in this tick is written into the verdict's own rule state, and saved beside the one set aside
        got["verdict"].state.setdefault("failed_until", {})["fast-1"] = NOW + 500
        self.assertEqual(base.bguard.save(got["state"], got["binding"])["rule"]["failed_until"], {A1: NOW + 500, B2: NOW + 800})
        self.clock[0] = NOW + 60
        after = self.decide(snap=self.snap(state=got["journal"]), jobs=60)
        self.assertNotIn("fast-3", self.starts(after))          # asked for already, and inside its cooldown
        self.assertTrue(after["limits"]["vms"][B2]["up"])
        # one the yard's own list names is the yard's, and leaves nothing behind, a stop of the guard's included
        self.d.f.gcp["yard"] = [base.YARD, B1, B2]
        self.d.state["guard_stops"] = {B1: NOW - 60}
        got = self.decide()
        self.assertEqual((got["journal"]["requests"], got["journal"]["dead"], got["journal"]["guard_stops"]), ({}, {}, {}))
        self.assertNotIn(B1, got["journal"]["rule"].get("draining") or {})

    def test_a_machine_set_aside_keeps_what_the_ticks_roads_would_drop(self):
        self.up(B1)
        marks = {"held_restarts": {B1: NOW - 60}, "drain_unreach_since": {B1: NOW - 50}, "drain_tried": {B1: NOW - 40}}
        self.d.state.update(copy.deepcopy(marks))
        state = None
        for tick in range(3):
            self.clock[0] = NOW + 60 * tick
            snap = self.snap(**({"budgets": {"gcp": self.d.f.gcp, "yards": [B1]}} if tick == 0 else {}),
                             **({"state": state} if state else {}))
            ev = self.gather(snap)
            got = self.decide(snap=snap, ev=ev)
            if tick == 0:
                self.assertEqual({k: got["state"].get(k) or {} for k in marks}, dict.fromkeys(marks, {}))
                self.assertEqual({k: got["journal"][k] for k in marks}, marks)
            due = live._releases_due(ev["bill_cfg"], ev["statuses"], got["state"], got["verdict"])
            state = base.bguard.save(got["state"], got["binding"])     # the save after that road
            self.assertEqual((due, state["held_restarts"]), (["fast-2"] if tick else [], marks["held_restarts"]), tick)

    def test_a_start_of_a_machine_let_go_of_outlives_a_misfiled_yard_list(self):
        self.d.state["requests"] = {B1: NOW - 60}
        cfg = dict(self.d.config, vms=[vm for vm in self.d.config["vms"] if rule.where(vm) != B1])
        state = None
        for tick in range(5):
            self.clock[0] = NOW + 60 * tick
            if tick == 3:
                self.up(B1, since=NOW + 170)
            more = {"budgets": {"gcp": self.d.f.gcp, "yards": [B1]}} if tick == 1 else {}
            got = self.decide(snap=self.snap(config=cfg, **more, **({"state": state} if state else {})))
            state = got["journal"]
            self.assertEqual(list(state["bill"]["away"]), [B1], tick)
            if tick < 3:
                self.assertEqual((state["requests"], list(state["guard"]["pending_vms"])), ({B1: NOW - 60}, [B1]), tick)
            if tick != 1:
                self.assertEqual(got["limits"]["accounts"]["B"]["running_vcpus"], 8, tick)
        self.assertTrue([r for r in state["uncommitted"] if r["where"] == B1])

    def test_a_debt_of_a_machine_only_a_misfiled_list_names_stays_the_guards(self):
        self.d.state["bill"]["owed"] = {B1: [NOW - 20000, NOW - 15000]}
        self.prices_file.unlink()
        got = self.decide(snap=self.snap(budgets={"gcp": self.d.f.gcp, "yards": [B1]}))
        self.assertNotIn("yard-owed", self.codes(got))
        self.assertEqual(got["journal"]["bill"]["owed"], {B1: [NOW - 20000, NOW - 15000]})
        base.write_prices(self.prices_file, [("c4a", "us-east5", 0.01)], NOW - 60)
        self.clock[0] = NOW + 60
        rows = self.decide(snap=self.snap(state=got["journal"]))["journal"]["uncommitted"]
        self.assertEqual([(r["where"], r["from"], r["seconds"]) for r in rows], [(B1, NOW - 20000, 5000)])

    def test_a_yard_debt_is_a_persons_only_once_the_bill_lets_go_of_it(self):
        self.d.f.gcp["yard"] = [base.YARD, B1]
        self.d.state["bill"]["owed"] = {B1: [NOW - 9000, NOW - 5000]}
        self.prices_file.unlink()
        self.assertIn("yard-owed", self.codes(self.decide()))
        with patch.object(decider.burst_guard, "save", side_effect=ValueError("no")):
            self.assertEqual(self.codes(self.decide()) & {"yard-owed", "state-unsaved"}, {"state-unsaved"})
        self.d.arm["guard"]["map"] = None
        self.assertNotIn("yard-owed", self.codes(self.decide()))

    def test_a_kept_config_whose_bars_do_not_read_still_gives_a_verdict(self):
        self.up(B1)
        self.d.state["bill"]["running"] = [B1]
        del self.d.state["bill"]["off"][B1]
        cfg = dict(self.d.config, vms=[vm for vm in self.d.config["vms"] if rule.where(vm) != B1])
        for bars in (None, {"min_up_min": "5m"}):
            for vm in self.d.state["guard"]["last_cfg"]["vms"]:
                vm["bars"] = bars
            got = self.decide(snap=self.snap(config=cfg))
            self.assertIn("last-cfg-unread", self.codes(got))
            self.assertTrue(got["limits"]["vms"][B1]["up"])
            self.assertEqual({rule.where(vm) for vm in got["journal"]["guard"]["last_cfg"]["vms"]}, {A1, B2})

    def test_a_net_trip_stops_its_account_here_and_at_a_recheck(self):
        ok = {"at": NOW, "usd": 0, "tripped": False, "rejected": False, "pull_failed": False}
        net, snap = {"A": ok, "B": dict(ok, tripped=True)}, self.snap()
        got = decider.decide(snap, self.gather(snap), NOW, net=net)
        self.assertEqual(self.levels(got), {"A": "run", "B": "stop"})
        limits, _ = decider.evaluate_once(snap["policy"], snap["cfg"], got["state"], [], set(), {}, NOW, net=net)
        self.assertEqual(limits["accounts"]["B"]["state"], "stop")

    def test_a_preempted_machine_is_a_note_and_no_move(self):
        self.by_where[A1] = {"status": "TERMINATED", "machine_type": MT, "spot": True, "last_start": NOW - 7200, "last_stop": NOW - 30}
        self.d.state["rule"] = {"power": {A1: "RUNNING"}, "started": {A1: NOW - 7200}, "pending_preemptions": [A1]}
        got = self.decide()
        self.assertIn("fast-1", got["verdict"].preemptions)
        self.assertNotIn(("stop", "fast-1"), got["moves"])

    def test_a_fleet_that_is_all_the_yards_is_an_empty_one(self):
        self.d.f.gcp["yard"] = [base.YARD, A1, B1, B2]
        got = self.decide(jobs=30)
        self.assertEqual((got["moves"], got["limits"]["vms"], got["journal"]["guard"]["last_cfg"]["vms"]), ([], {}, []))

    def test_slow_reads_90_valid_91_hold_and_15min_drain(self):
        ev = self.gather(self.snap(), 30)
        for late, level, moved in ((90, "run", True), (91, "hold", False), (899, "hold", False), (900, "drain", False)):
            ev["raw_parts"]["at"] = NOW + late     # the queue was read last, the describes LATE seconds ago
            got = self.decide(ev=ev, now=NOW + late)
            self.assertEqual((self.levels(got), bool(self.starts(got))), ({"A": level, "B": level}, moved), late)

    def test_failed_describe_on_a_does_not_block_b_and_keeps_unread_units(self):
        self.by_where[A1] = None
        self.d.state["units"] = {A1: {"at": NOW - 60, "runners": ["fast-1-r1"]}}
        got = self.decide(jobs=30)
        self.assertEqual(self.levels(got), {"A": "hold", "B": "run"})
        self.assertTrue(self.starts(got) and "fast-1" not in self.starts(got))
        self.assertIn("fast-1", got["state"]["units"])
        self.assertEqual((got["ssh"], got["whole"]), (True, True))      # an unread describe closes no other VM's drain
        self.assertEqual(self.codes(got), {"describe-unread"})

    def test_queue_ledger_and_partial_reads_are_judged_apart(self):
        self.up(A1)
        self.up(B1, since=NOW - 7200, units=())
        self.d.state["dead"] = {B1: NOW - 60}
        got = self.decide(jobs=30, err="rate limited")
        self.assertEqual((got["moves"], got["ssh"], self.codes(got)), ([], False, {"queue-unread"}))
        self.assertEqual(self.levels(got), {"A": "run", "B": "run"})
        got = self.decide(jobs=30, partial=True)
        self.assertEqual((got["ssh"], got["whole"]), (True, False))
        self.assertFalse([m for m in got["moves"] if m[0] in ("drain", "stop")])     # demand read in part still starts
        self.assertTrue(self.starts(got))
        got = self.decide()
        self.assertIn(("drain", "fast-2"), got["moves"])       # the dead boot drains once the queue is whole
        with patch.object(decider.rule, "judge", wraps=rule.judge) as judge:
            got = self.decide(snap=self.snap(rows=[{"at": "torn"}]), jobs=30, busy=["fast-1-r1"])
        self.assertEqual(judge.call_args[0][3], float("inf"))
        self.assertEqual((self.levels(got), got["ssh"]), ({"A": "hold", "B": "hold"}, True))
        self.assertFalse([m for m in got["moves"] if m[0] in ("start", "stop")])       # an unread ledger stops no busy VM

    def test_policy_loss_corrupt_budgets_and_corrupt_config_fail_closed(self):
        self.up(A1)
        self.up(B1)
        self.up(B2, units=())
        self.d.state["rule"] = {"draining": {A1: NOW - 60}}
        self.d.state["dead"] = {B2: NOW - 60}
        for kw in ({"budgets": "{corrupt"}, {"config": "{corrupt"}):
            got = self.decide(snap=self.snap(**kw), jobs=30)
            self.assertEqual((got["moves"], got["state"]["rule"]["draining"]), ([], {"fast-1": NOW - 60}), kw)
            self.assertEqual(got["journal"]["dead"], {B2: NOW - 60}, kw)
            self.assertEqual({w for w, v in got["limits"]["vms"].items() if v["up"]}, {A1, B1, B2}, kw)
            self.assertEqual([a["running_vcpus"] for a in got["limits"]["accounts"].values()], [8, 16], kw)
            self.assertTrue(all(a["hold"] for a in got["limits"]["accounts"].values()), kw)
            self.assertEqual(got["journal"]["guard"]["last_cfg"], self.snap()["cfg"], kw)
        self.assertIn(("drain", "fast-3"), self.decide(snap=self.snap(state=got["journal"]))["moves"])   # it reads again
        for state in ('{"guard": "corrupt"}', "{", json.dumps(dict(self.d.state, guard_stops=[]))):
            got = self.decide(snap=self.snap(state=state), jobs=30)
            self.assertEqual((got["mode"], got["moves"], got["state"], got["journal"], got["limits"]), ("fault", [], None, None, None))
        del self.d.state["bill"]                               # a track with no bill: one of the two is lost
        got = self.decide(jobs=30)
        self.assertEqual((got["moves"], got["journal"], "bill-lost" in self.codes(got)), ([], None, True))

    def test_first_use_previews_frozen_and_proposes_nothing_to_save(self):
        contents = {"config": json.dumps(self.d.config), "arm": json.dumps({"armed": True, "at": NOW}), "state": json.dumps({"uncommitted": [
            {"at": NOW - 30, "usd": 2.0, "vm": "fast-1", "from": NOW - 60, "seconds": 30.0}]}),
                    "budgets": json.dumps({"gcp": self.d.f.gcp})}
        rows = [{"at": NOW - 60, "usd": 4.0, "vm": "fast-1", "from": NOW - 120, "seconds": 60.0}]
        snap = base.decoder.decode(contents, NOW, valid_state=live.valid_state, rows=rows, preview=True)
        got = self.decide(snap=snap, jobs=30)
        self.assertEqual((got["mode"], got["moves"], got["state"], got["journal"]), ("unadopted", [], None, None))
        self.assertTrue(got["summary"]["freeze_starts"] and "map-unverified" in got["summary"]["reasons"])
        self.assertAlmostEqual(got["summary"]["month"]["month_spent_usd"], 4.0 + 2.0 + rule.disk_month(snap["cfg"]))
        contents["state"] = json.dumps({"requests": {"fast-2": NOW - 30}})
        snap = base.decoder.decode(contents, NOW, valid_state=live.valid_state, rows=rows, preview=True)
        self.assertEqual(self.decide(snap=snap)["limits"]["accounts"]["B"]["running_vcpus"], 8)    # on its way, so up
        live_snap = base.decoder.decode(contents, NOW, valid_state=live.valid_state, rows=rows)
        self.assertIsNone(self.decide(snap=live_snap)["limits"])        # no preview asked for

    def test_removed_and_pending_machines_hold_room_once_and_are_no_target(self):
        self.up(B1)
        self.d.state["bill"]["running"] = [B1]
        del self.d.state["bill"]["off"][B1]
        cfg = copy.deepcopy(self.d.config)
        cfg["vms"] = [vm for vm in cfg["vms"] if rule.where(vm) != B1]
        got = self.decide(snap=self.snap(config=cfg), jobs=30)
        self.assertEqual((got["limits"]["accounts"]["B"]["running_vcpus"], got["limits"]["vms"][B1]["listed"]), (8, False))
        self.assertNotIn("fast-2", got["guard"].where)
        self.assertEqual(list(got["journal"]["bill"]["away"]), [B1])
        self.d.f.b["vcpu_cap"] = 8        # B's own reviewed roster is over it, so B drains; what is up still counts once
        self.assertEqual(self.levels(self.decide(snap=self.snap(config=cfg)))["B"], "drain")
        self.d.f.b["vcpu_cap"] = 24
        self.d.f.gcp["roster"].pop(B1)     # and no shape or rate of it reads: nothing bounds the fleet
        self.by_where[B1] = {"status": "RUNNING", "last_start": NOW - 7200}
        self.d.state["guard"]["last_cfg"]["vms"] = [v for v in self.d.state["guard"]["last_cfg"]["vms"] if rule.where(v) != B1]
        got = self.decide(snap=self.snap(config=cfg), jobs=30)
        self.assertEqual((self.levels(got)["A"], self.starts(got)), ("hold", []))
        self.assertIn("burn-unbounded", got["limits"]["accounts"]["A"]["reasons"])

    def test_a_start_on_its_way_holds_room_while_it_reads_down(self):
        self.d.state["requests"] = {B1: NOW - 60}
        self.d.f.b["vcpu_cap"] = 16
        got = self.decide(jobs=60)
        self.assertEqual(got["limits"]["accounts"]["B"]["running_vcpus"], 8)
        self.assertEqual(got["state"]["requests"], {"fast-2": NOW - 60})
        self.assertNotIn("fast-2", self.starts(got))

    def test_review_r4_replacement_inherits_no_authority_and_keeps_old_request(self):
        self.d.state["requests"] = {A1: NOW - 60}
        cfg = copy.deepcopy(self.d.config)
        cfg["vms"][0] = base.examples.vm(W_REP, name="fast-1", alias="fast-1", runner_prefix="fast-1")
        got = self.decide(snap=self.snap(config=cfg), jobs=30)
        self.assertEqual((got["state"]["requests"], got["journal"]["requests"]), ({}, {A1: NOW - 60}))
        self.assertTrue(got["limits"]["vms"][A1]["up"])        # down, but inside its boot graces
        self.assertNotIn("fast-1", self.starts(got))
        self.clock[0] = NOW + 3600
        again = self.decide(snap=self.snap(config=cfg, state=got["journal"]))
        self.assertNotIn(A1, again["journal"]["requests"])
        self.assertFalse(again["limits"]["vms"].get(A1, {}).get("up"))

    def test_a_cap_change_drains_and_clears_without_a_stop_or_a_new_arm(self):
        self.up(B1)
        self.d.arm["guard"]["cutover"] = self.d.f.gcp["cutover"] = True
        self.d.f.b["vcpu_cap"] = 8
        low = self.decide(busy=["fast-2-r1"])
        self.assertEqual((self.levels(low), low["limits"]["cutover"]), ({"A": "run", "B": "drain"}, True))
        self.assertEqual([m for m in low["moves"] if m[0] == "stop"], [])
        self.d.f.b["vcpu_cap"] = 24
        self.assertEqual(self.levels(self.decide(snap=self.snap(state=low["journal"])))["B"], "run")

    def test_stops_are_pruned_before_judging_and_barred_vms_leave_the_counts(self):
        self.d.state["guard_stops"] = {A1: NOW - 60, B1: NOW - 60, B2: NOW - 60}
        self.up(B1, since=NOW - 30)         # up again since its stop
        self.up(B2)                         # its stop not taken yet
        got = self.decide()
        self.assertEqual((got["state"]["guard_stops"], got["guard"].stopping), ({B2: NOW - 60}, {"fast-3"}))
        cfg = dict(self.d.config, vms=[vm for vm in self.d.config["vms"] if rule.where(vm) != B2])
        self.by_where[B2] = {"status": "TERMINATED", "machine_type": MT, "spot": True}
        self.d.state["bill"]["up"] = [B2]       # let go of while up, and down now
        self.assertEqual(self.decide(snap=self.snap(config=cfg))["state"]["guard_stops"], {})
        self.up(B2)
        self.d.state["guard_stops"] = {}
        self.d.state["rule"] = {"draining": {B1: NOW - 60, B2: NOW - 60}}
        self.d.f.gcp["freeze_starts"] = True        # no start and no call-off: the queue has no VM to count on
        with patch.object(live, "_finish_nonadmin_reading", wraps=live._finish_nonadmin_reading) as finish:
            got = self.decide(jobs=30)
        self.assertEqual(finish.call_args[1]["barred"], {"fast-1", "fast-2", "fast-3"})   # what drains is not called back
        self.assertEqual([m for m in got["moves"] if m[0] in ("start", "undrain")], [])


for name in [n for n in dir(base.Evidence) if n.startswith("test_") and n not in vars(Decide)]:
    setattr(Decide, name, None)     # S16's own cases run in their own file

if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)

"""S19's admissions through S18's writer, on real scratch state, ledger and input files: what each start and call-off rereads,
what is on disk when it goes, and what ends or holds the next. Cloud, ssh and alarms are stand-ins. Called by burst.sh with
<bin/burst> <scratch dir>, or alone."""
import copy
import json
import sys
import unittest
from unittest.mock import patch

import burst_tick_test as base   # its fixture, and the scratch home it makes when run alone
import burst_admit as admit  # noqa: E402

b, live, rule, tick, nodes = base.b, base.live, base.rule, base.tick, base.tick.nodes
A1, B1, B2, NOW = base.A1, base.B1, base.B2, base.NOW
REFUSED = "gcloud exit 1: ERROR: (gcloud.compute.instances.start) %s"


class Admit(base.Tick):
    def setUp(self):
        super().setUp()
        self.calls, self.disk, self.log, self.answer = [], [], [], {}
        self.after = lambda what, w: None   # run as a start, a pin or an ssh call ends
        self.ssh, self.pinned = (True, "8 suite units up"), True
        self.said = REFUSED % "HTTPError 403: Quota 'CPUS' exceeded."

    def gcloud(self, vm, verb, extra=()):
        w = rule.where(vm)
        self.calls.append((verb[-1], w))
        self.disk.append(self.saved())
        code = self.answer.get(w, 0)
        if code == 0:
            self.by_where[w] = {"status": "STAGING", "machine_type": base.base.MT, "spot": True}
        self.after("start", w)
        return code, self.said

    def pin(self, vm, gcloud):
        self.after("pin", rule.where(vm))
        return self.pinned, "192.0.2.1" if self.pinned else None, "pinned" if self.pinned else "no key", False

    def calloff(self, vm, size, suite=()):
        self.calls.append(("calloff", rule.where(vm)))
        self.disk.append(self.saved())
        self.after("calloff", rule.where(vm))
        return self.ssh

    def admit(self, jobs=30):
        snap = live.snapshot(b, self.args, True)
        ev, got = self.gather(snap, jobs=jobs), []
        adapter = admit.adapter(b, self.args, snap, clock=lambda: self.clock[0])
        with patch.object(b, "gcloud", self.gcloud), patch.object(b, "describe", self.fake_describe), \
                patch.object(live, "record", lambda b, verb, *x: self.log.append((verb, x[4] if len(x) > 4 else None))), \
                patch.object(nodes, "pin_node", self.pin), patch.object(nodes, "calloff_node", self.calloff):
            self.code = tick.run(b, self.args, snap, ev=ev, move=lambda *x: got.append(adapter(*x)), clock=lambda: self.clock[0])
        broke = [body for key, body, _ in self.sent if key == tick.FAULT + "exception"]
        self.assertEqual(broke, [])
        return got[0]

    def budgets(self, **kw):
        gcp = copy.deepcopy(self.d.f.gcp)
        for key, value in kw.items():
            (gcp["accounts"][key] if key in "AB" else gcp).update(value if key in "AB" else {key: value})
        (self.cfgd / "ci-budgets.json").write_text(json.dumps({"gcp": gcp}))

    def went(self, verb="start"):
        return [w for v, w in self.calls if v == verb]

    def on_b(self):
        """A1 is up, so the two starts of the tick, fast-2's and fast-3's, are both on account B."""
        self.up(A1)
        self.seed()

    def draining(self):
        """A1 and B1 drain, half their units down, and a queue wants both back."""
        for w in (A1, B1):
            self.up(w)
        since = {A1: NOW - 600, B1: NOW - 500}
        self.d.state["rule"] = {"draining": dict(since), "let_down": {A1: since[A1]}}
        self.d.state["held_restarts"] = dict(since)
        self.seed()
        return since

    def test_each_start_is_on_record_before_it_goes_and_observed_before_the_next(self):
        self.seed()
        def after(*_):
            self.clock[0] += 20
            self.budgets(B={"credit_usd": 500})   # a lower reading, which the next recheck takes into the saved entry
        self.after = after
        got = self.admit()
        self.assertEqual((self.code, got.rc, self.went()), (0, 0, [A1, B1]))
        self.assertEqual(self.log, [("intent start", None), ("start", {"queued": 30, "busy": 0})] * 2)
        for disk, w, at in zip(self.disk, (A1, B1), (NOW, NOW + 20)):
            pending = disk["guard"]["pending_vms"][w]
            self.assertEqual((disk["requests"][w], disk["rule"]["boot_at"][w], pending["started_at"]), (at, at, at))
            self.assertNotIn("request_at", pending)
        self.assertNotIn(B1, self.disk[0]["requests"])
        self.assertNotIn(B1, self.disk[0]["rule"]["boot_at"])   # a proposal is no record
        self.assertNotEqual(self.disk[1]["guard"]["saved"]["B"], self.disk[0]["guard"]["saved"]["B"])
        self.assertEqual(self.saved()["rule"]["last_start_at"], NOW + 20)
        seen = self.saved()["guard"]["observations"]
        self.assertEqual([(seen[w]["status"], seen[w]["at"]) for w in (A1, B1, B2)],
                         [("STAGING", NOW + 20), ("STAGING", NOW + 40), ("TERMINATED", NOW)])
        self.assertEqual(self.disk[1]["guard"]["observations"][A1], seen[A1])
        self.assertTrue(self.snap(state=self.saved())["writable"])

    def test_what_changes_between_two_starts_ends_or_holds_the_second(self):
        prices = lambda: base.base.base.write_prices(self.prices_file, [("c4a", "us-east5", 2.0)], self.clock[0])
        arm, cfg = self.cfgd / "burst-arm.json", b.config_path(self.args)
        def put(path, obj, **kw):
            path.write_text(obj if isinstance(obj, str) else json.dumps(dict(obj, **kw)))
        for what, change, over in (
                ("freeze", lambda: self.budgets(freeze_starts=True), False),
                ("no credit left", lambda: self.budgets(B={"credit_usd": 1}), False),
                ("evidence past 90 s", lambda: self.clock.__setitem__(0, NOW + 91), False),
                ("a dearer price", prices, False),
                ("roster loss", lambda: self.budgets(roster={A1: self.d.f.gcp["roster"][A1]}), False),
                ("lost budgets", lambda: put(self.cfgd / "ci-budgets.json", "{bad"), False),
                ("disarm", lambda: put(arm, self.d.arm, armed=False), True),
                ("map loss", lambda: put(arm, self.d.arm, guard={"cutover": False}), True),
                ("another arm", lambda: put(arm, self.d.arm, at=NOW + 1), True),
                ("config", lambda: put(cfg, self.d.config, month_ceiling_usd=349), True),
                ("key removal", lambda: put(cfg, {k: v for k, v in self.d.config.items() if k != "spend_guard"}), False),
                ("config loss", lambda: put(cfg, "{bad"), True),
                ("a yard claim", lambda: self.budgets(yard=[base.base.base.YARD, B1]), True),
                ("ledger loss", lambda: b.ledger_file().write_text("{torn"), True)):
            with self.subTest(what=what):
                self.calls, self.clock[0] = [], NOW
                base.base.base.write_prices(self.prices_file, [("c4a", "us-east5", 0.01)], NOW - 60)
                self.by_where = {w: {"status": "TERMINATED", "machine_type": base.base.MT, "spot": True} for w in (A1, B1, B2)}
                self.seed()
                self.after = lambda *_: change()
                got = self.admit()
                self.assertEqual((self.went(), got.over is not None), ([A1], over))
                self.assertEqual(got.rc, 3 if over else 0)
                self.assertNotIn(B1, self.saved()["requests"])
                self.assertNotIn(B1, self.saved()["rule"]["boot_at"])

    def test_a_failed_save_sends_nothing_and_one_after_a_start_ends_the_admissions(self):
        keep = live.keep
        for boundary, sent, on_disk in ((4, [], False), (5, [A1], True)):   # three saves of the tick's own come first
            with self.subTest(boundary=boundary):
                self.calls, count = [], [0]
                self.by_where[A1] = {"status": "TERMINATED", "machine_type": base.base.MT, "spot": True}
                self.seed()
                def failing(path, obj):
                    count[0] += path == b.state_file(False)
                    return False if path == b.state_file(False) and count[0] == boundary else keep(path, obj)
                with patch.object(live, "keep", failing):
                    got = self.admit()
                self.assertEqual((self.code, got.rc, self.went(), A1 in self.saved()["requests"]), (3, 3, sent, on_disk))
                said = [body for key, body, _ in self.sent if key == tick.FAULT + "state-unsaved"][-1]
                self.assertTrue(said.endswith("reserved: " + (A1 if sent else "none")), said)
                self.sent.clear()
                for side in b.state_dir().glob("burst-alarms*"):   # or the same alarm is not sent again
                    side.unlink()
        self.clock[0] += 60
        self.calls = []
        self.admit()   # the disk takes saves again: admissions go on, and the start on record is not sent twice
        self.assertEqual((self.went(), self.code), ([B1, B2], 0))
        self.assertEqual(set(self.saved()["guard"]["pending_vms"]), {A1, B1, B2})

    def test_a_refused_start_is_named_as_reserved_until_the_save_that_takes_it_off(self):
        keep = live.keep
        for fails in (True, False):
            with self.subTest(fails=fails):
                self.calls, self.answer, self.clock[0] = [], {A1: 1}, NOW
                self.seed()
                def failing(path, obj):
                    return keep(path, obj) if path != b.state_file(False) or not (fails and self.calls) else False
                with patch.object(live, "keep", failing):
                    got = self.admit()
                self.assertEqual((A1 in self.saved()["requests"], A1 in got.writer.up, got.over is not None), (fails,) * 3)
                said = [body for key, body, _ in self.sent if key == tick.FAULT + "state-unsaved"]
                self.assertEqual([x.endswith("reserved: " + A1) for x in said], [True] if fails else [])
                self.sent.clear()

    def test_a_tick_cut_after_the_intent_keeps_its_reservation(self):
        class Cut(BaseException):
            pass
        self.seed()
        def cut(*_):
            self.by_where[A1] = {"status": "TERMINATED", "machine_type": base.base.MT, "spot": True}   # asked, and not up yet
            raise Cut()
        self.after = cut
        with self.assertRaises(Cut):
            self.admit()
        self.after, self.calls = lambda *_: None, []
        self.clock[0] += 60
        self.budgets(A={"vcpu_cap": 8})
        got = self.admit()
        self.assertNotIn(A1, self.went())
        self.assertEqual(self.saved()["requests"][A1], NOW)
        self.assertEqual(self.saved()["guard"]["evaluation"]["accounts"]["A"]["running_vcpus"], 8)
        self.assertTrue(got.writer.ok)

    def test_a_start_s_own_describe_judges_the_next_of_its_account(self):
        for what, st, second in (("unread", None, False), ("larger", dict(machine_type="c4a-standard-16"), False),
                                 ("still down", dict(status="TERMINATED"), True), ("unknown state", dict(status="ODD"), False)):
            with self.subTest(what=what):
                self.calls = []
                self.by_where = {w: {"status": "TERMINATED", "machine_type": base.base.MT, "spot": True} for w in (A1, B1, B2)}
                self.on_b()
                def after(_, w):
                    self.by_where[w] = None if st is None else dict(self.by_where[w], **st)
                self.after = after
                self.admit()
                self.assertEqual(self.went(), [B1, B2] if second else [B1])
                saved = self.saved()
                seen = saved["guard"]["observations"]
                self.assertEqual((seen[B1]["failed"], seen[A1]["at"]), (what in ("unread", "unknown state"), NOW))
                self.assertIn(B1, saved["requests"])   # reserved, whatever the describe says
                self.assertEqual("describe-unread" in saved["guard"]["evaluation"]["faults"], seen[B1]["failed"])

    def test_a_timeout_holds_its_room_on_a_down_read_and_a_refusal_gives_it_back(self):
        """Once the first start of two went, its account's credit, or the fleet's month, has room for one of them alone."""
        bars = rule.vm_bars(self.snap()["cfg"], self.d.config["vms"][0])
        run_h = (bars["min_up_min"] + bars["drain_tail_min"]) / 60
        def month():
            usd = 350 - rule.disk_month(self.snap()["cfg"]) - 1.5 * 0.72 * run_h
            b.ledger_file().write_text(json.dumps({"at": NOW - 9000, "from": NOW - 9060, "seconds": 60, "usd": usd,
                                                   "vm": "fast-3", "where": B2}) + "\n")
        for room, pair, why in ((lambda: self.budgets(B={"credit_usd": 98.88 + (1.5 * 0.72 + 0.2) * run_h}), (B1, B2), "usable"),
                                (month, (A1, B1), "month-ceiling")):
            for answer, second in ((b.TIMED_OUT, False), (1, True), (None, True)):
                with self.subTest(why=why, answer=answer):
                    self.calls, self.answer, first = [], {pair[0]: answer}, pair[0]
                    self.by_where = {w: {"status": "TERMINATED", "machine_type": base.base.MT, "spot": True} for w in (A1, B1, B2)}
                    (self.on_b if first == B1 else self.seed)()
                    self.after = lambda _, w: room() if w == first else None
                    got = self.admit()
                    saved, name = self.saved(), base.base.WORDS[first]
                    self.assertEqual(self.went(), list(pair) if second else [first])
                    self.assertEqual([x for _, x in got.verdict.skips if x.startswith(why)] != [], not second)
                    for held in (saved["requests"], saved["guard"]["pending_vms"], saved["rule"]["boot_at"]):
                        self.assertEqual(first in held, not second)
                    self.assertEqual(saved["rule"]["failed_until"][first], NOW + (900 if second else bars["boot_s"]))
                    self.assertEqual((got.rc, "start failed: " + name in {k for k, _, _ in self.sent}), (1 if second else 3, second))
                    self.sent.clear()

    def test_a_calloff_goes_with_its_drain_off_the_record_and_let_down_on_it(self):
        since = self.draining()
        got = self.admit()
        self.assertEqual((got.rc, self.calls[:3]), (0, [("calloff", A1), ("calloff", B1), ("start", B2)]))
        self.assertEqual(self.disk[0]["rule"]["draining"], {B1: since[B1]})   # its own alone, B1's stands until its turn
        self.assertEqual((self.disk[0]["rule"]["let_down"], self.disk[1]["rule"]["draining"]), ({A1: since[A1]}, {}))
        self.assertEqual(self.disk[1]["rule"]["let_down"], {B1: since[B1]})
        rules = self.saved()["rule"]
        self.assertEqual((rules["draining"], rules["let_down"], self.saved()["held_restarts"]), ({}, {}, {}))
        self.assertEqual((rules["minup_at"][A1], self.saved()["addresses"][A1]), (NOW, "192.0.2.1"))

    def test_a_calloff_that_did_not_go_keeps_its_drain_and_one_that_failed_leaves_none_to_stop_on(self):
        keep, since, cool = live.keep, {A1: NOW - 600}, rule.vm_bars(self.snap()["cfg"], self.d.config["vms"][0])["cool_min"]
        self.up(A1)
        self.d.state["rule"] = {"draining": dict(since), "let_down": dict(since)}
        arm, stops = json.dumps(dict(self.d.arm, armed=False)), {B1: NOW}
        def unsaved(path, obj):
            return keep(path, obj) if path != b.state_file(False) or obj["rule"]["draining"] else False
        for what, pinned in (("veto", lambda: self.budgets(freeze_starts=True)), ("unsaved", lambda: None), ("ssh", lambda: None),
                             ("no pin", lambda: None), ("disarm", lambda: (self.cfgd / "burst-arm.json").write_text(arm)),
                             ("another writer", lambda: b.state_file(False).write_text(json.dumps(dict(self.saved(), guard_stops=stops))))):
            with self.subTest(what=what):
                self.calls, self.ssh, self.pinned = [], (False, "ssh failed"), what != "no pin"
                for w in (B1, B2):
                    self.by_where[w] = {"status": "TERMINATED", "machine_type": base.base.MT, "spot": True}
                self.seed()
                self.after = lambda verb, _: pinned() if verb == "pin" else None
                with patch.object(live, "keep", unsaved if what == "unsaved" else keep):
                    got = self.admit()
                rules = self.saved()["rule"]
                self.assertEqual((self.went("calloff"), got.verdict.undrains), ([A1] if what == "ssh" else [], []))
                self.assertEqual(self.went() != [], what in ("ssh", "no pin"))   # the others held or ended the starts too
                left = {} if what == "ssh" else since   # the script's first act takes the drop-ins off
                self.assertEqual((rules["draining"], rules["let_down"], A1 in rules["boot_at"]), (left, since, False))
                self.assertEqual(rules["calloff_failed"], {A1: NOW + cool * 60} if what in ("ssh", "no pin") else {})
                if what == "ssh":
                    snap = live.snapshot(b, self.args, True)
                    self.assertNotIn(("stop", "fast-1"), tick.decide.decide(snap, self.gather(snap, jobs=30), NOW + 60)["moves"])
                self.assertEqual(list(got.rule["draining"].values()), list(left.values()))   # by name in memory
                self.assertEqual(self.saved()["guard_stops"], stops if what == "another writer" else {})

    def test_let_down_marks_only_a_vm_that_had_a_drain_or_a_stop(self):
        self.ssh = (False, "ssh failed")
        for what, rules, want in (("thin", {}, {}), ("a stop that did not take", {"expected_stops": [A1], "stop_at": {A1: NOW - 300}},
                                                     {A1: NOW - 300})):
            with self.subTest(what=what):
                self.calls, self.disk = [], []
                self.up(A1)
                self.d.state["rule"] = rules
                self.seed()
                self.admit()
                saved = self.saved()["rule"]
                self.assertEqual((self.went("calloff"), saved["let_down"], self.disk[0]["rule"]["let_down"]), ([A1], want, want))
                self.assertEqual((saved["draining"], saved["expected_stops"], saved["stop_at"]), ({}, [], {}))

    def test_a_failed_start_gives_its_room_back_only_on_a_refusal_of_gce_s_own_and_a_down_read(self):
        sure, up, down = "HTTPError 403: no quota", {"status": "STAGING"}, {"status": "TERMINATED"}
        bars = rule.vm_bars(self.snap()["cfg"], self.d.config["vms"][0])
        run_h = (bars["min_up_min"] + bars["drain_tail_min"]) / 60
        for said, st, second in ((sure, up, False), (sure, None, False), (sure, down, True), ("PERMISSION_DENIED: no", down, True),
                                 ("HTTPError 503: HTTPError 403: try again", down, False), ("HTTPError 409: busy", down, False),
                                 ("HTTPError 400: The resource 'x' is not ready", down, False), ("FAILED_PRECONDITION: no", down, False),
                                 ("UNAVAILABLE: try again", down, False), ("gcloud crashed (ConnectionError): reset", down, False)):
            with self.subTest(said=said, st=st):
                self.calls, self.answer, self.said, self.clock[0] = [], {B1: 1}, REFUSED % said, NOW
                self.by_where = {w: {"status": "TERMINATED", "machine_type": base.base.MT, "spot": True} for w in (A1, B1, B2)}
                self.on_b()
                def after(_, w):
                    if w == B1:
                        self.by_where[w] = st and dict(self.by_where[w], **st)
                        self.budgets(B={"credit_usd": 98.88 + (1.5 * 0.72 + 0.2) * run_h})   # room for one
                self.after = after
                got = self.admit()
                saved = self.saved()
                self.assertEqual(self.went(), [B1, B2] if second else [B1])
                self.assertEqual((B1 in saved["requests"], B1 in saved["guard"]["pending_vms"]), (not second, not second))
                self.assertEqual((got.verdict.starts[:1] == ["fast-2"], got.rc), (not second, 1 if second else 3))
                self.assertEqual("start failed: fast-2" in {k for k, _, _ in self.sent}, second)
                self.sent.clear()

    def test_a_held_calloff_alarm_is_over_with_its_hold_and_a_torn_ledger_is_no_lost_authority(self):
        self.up(A1)
        key = live.HELD_CALLOFF + "fast-1"
        self.d.state["alarms"] = {key: NOW - 900}
        for let_down, stands in (({A1: NOW - 900}, True), ({}, False)):
            with self.subTest(stands=stands):
                self.d.state["rule"] = {"let_down": let_down, "calloff_failed": {A1: NOW + 900}}
                self.d.config = dict(self.d.config, vms=[dict(v, held=v["name"] == "fast-1") for v in self.d.config["vms"]])
                self.seed()
                got = self.admit(jobs=0)
                self.assertEqual(key in got.state.get("alarms", {}), stands)
        b.ledger_file().write_text("{torn")
        fresh = live.snapshot(b, self.args, True)
        self.assertEqual((fresh["rows"], got._changed(fresh)), (None, None))

    def test_a_calloff_past_its_own_bar_waits_and_the_starts_still_go(self):
        since = self.draining()
        with patch.object(live, "TICK_T0", NOW - live.DEADLINE + 14):
            got = self.admit()
        self.assertEqual((got.rc, got.over, self.calls), (0, None, [("start", B2)]))
        self.assertEqual(self.saved()["rule"]["draining"], since)

    def test_with_no_adapter_or_no_time_left_the_proposals_leave_no_mark(self):
        since = self.draining()
        for late in (False, True):
            if late:
                with patch.object(live, "TICK_T0", NOW - live.DEADLINE - 1):
                    self.assertEqual(self.admit().rc, 3)
            else:
                snap = live.snapshot(b, self.args, True)
                tick.run(b, self.args, snap, ev=self.gather(snap, jobs=30), clock=lambda: NOW)
            rules = self.saved()["rule"]
            self.assertEqual((rules["draining"], rules["boot_at"], self.calls), (since, {}, []))

    def test_a_stop_that_did_not_take_stands_as_a_drain_and_an_earlier_boot_s_drain_does_not(self):
        for before, want in (({"expected_stops": ["x"], "stop_at": {"x": 50}}, {"x": 50}), ({"draining": {"x": 50}}, {"x": 50}),
                             ({"draining": {"x": 30}}, {})):
            state = {"draining": {"x": 99}, "started": {"x": 40}, "boot_at": {"x": 99}}
            admit._stands(state, dict(before, cool_until={"x": 120}), "x")
            self.assertEqual(state, {"draining": want, "started": {"x": 40}, "boot_at": {}, "cool_until": {"x": 120}})


for name in [n for n in dir(base.Tick) if n.startswith("test_") and n not in vars(Admit)]:
    setattr(Admit, name, None)
del base.Tick   # unittest would run its cases here again

if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)

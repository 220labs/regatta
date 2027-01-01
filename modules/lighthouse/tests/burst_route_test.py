"""Which road the live tick, the arm and the disarm take (spend-guard-s2-redo S14), on real files under a scratch config
dir and home: the config, the arm record, the state, the lock and the ledger. Cloud, ssh, GitHub and the logbook are
stand-ins. Called by burst.sh:  python3 burst_route_test.py <bin/burst> <scratch dir>"""
import contextlib
import copy
import io
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "burst.sh")
sys.path[:0] = [str(B.parent.parent / "lib"), str(Path(__file__).resolve().parent)]
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402
import burst_decode_test as decode_test  # noqa: E402
b = common.load_source("burst_cli_route", B)
live, rule, nodes = b.live, b.rule, b.nodes
A1, NOW = decode_test.A1, decode_test.T0
FLOCK = live.fcntl.flock


class Route(unittest.TestCase):
    def setUp(self):
        self.root = T / self._testMethodName
        self.cfgd, self.home = self.root / "cfg/lighthouse", self.root / "hm/.local/state/regatta"
        self.cfgd.mkdir(parents=True)
        self.home.mkdir(parents=True)
        d = decode_test.Decode()
        d.setUp()
        self.raw = dict({k: v for k, v in d.config.items() if k != "spend_guard"}, bars={
            "min_up_min": 0, "max_start": 1, "first_small": 0, "start_wait_s": 0, "start_gap_s": 0, "fit_pct": 0, "calloff": True})
        for vm in self.raw["vms"]:
            vm.update(usd_per_hour=0.72, spot=False)
        self.guarded_arm, self.guarded_state, self.gcp = d.arm, d.state, d.f.gcp
        self.names = [v["name"] for v in self.raw["vms"]]
        (self.cfgd.parent / "labels.json").write_text(json.dumps(
            {"%s-%d" % (v["runner_prefix"], i): ["self-hosted", "linux-share", "linux-heavy"] for v in self.raw["vms"] for i in (1, 2)}))
        self.clock, self.sts = NOW + 600, {n: {"status": "TERMINATED"} for n in self.names}
        self.moves, self.alarms, self.released, self.queue, self.described = [], [], [], 0, 0
        self.units, self.asked = set(), []
        for obj, attr, value in (
                (common, "CONFIG", self.cfgd.parent), (b, "state_dir", lambda: self.home), (b, "statuses_of", self.statuses),
                (b, "gcloud", self.cloud), (b, "describe", lambda vm: (self.sts[vm["name"]], None)),
                (b, "refresh_prices", lambda c: (True, "")), (b, "prices_of", lambda c, a=None: {}), (b, "shed", lambda: None),
                (live, "aliases", lambda vm, ip: None), (live, "session", lambda c: False), (live, "host_refusal", lambda c: None),
                (live, "alarm", self.alarm), (live.time, "time", lambda: self.clock), (live.time, "sleep", lambda s: None),
                (common, "unattended_caller", lambda: None),
                (nodes, "read_github_queue", lambda r, auth=None, cap=None: ([
                    {"id": i, "status": "queued", "age_s": 900, "labels": ["self-hosted", "linux-share", "linux-heavy"]}
                    for i in range(self.queue)], set(), None, False)),
                (nodes, "read_gh_rate_limit", lambda r, auth=None: 4000),
                (nodes, "read_units", lambda vm: (True, set(self.units))),
                (nodes, "pin_node", lambda vm, gc, **kw: (True, "198.51.100.7", "ok", False)),
                (nodes, "hold_restarts", lambda vm: (True, "")), (nodes, "prune_images", lambda vm, timeout=0: (True, "")),
                (nodes, "drain_step", lambda vm, *a, **kw: {"ok": True, "drained": False, "reason": "busy"}),
                (nodes, "calloff_node", lambda vm, *a: (self.moves.append(("calloff", vm["name"])), (True, ""))[1]),
                (nodes, "release_restarts", lambda vm: self.released.append(vm["name"]) or True)):
            p = patch.object(obj, attr, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.dict(os.environ, {"HOME": str(self.root / "hm")})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(setattr, live, "TICK_T0", live.TICK_T0)
        self.put(config=self.raw, arm={"armed": True, "at": NOW}, state={"bill": {"at": self.clock - 60, "running": []}})

    def path(self, key):
        return self.home / "burst.json" if key == "state" else self.cfgd / {
            "config": "burst.json", "arm": "burst-arm.json", "budgets": "ci-budgets.json"}[key]

    def put(self, **files):
        for key, x in files.items():
            self.path(key).unlink() if x is None else self.path(key).write_text(x if isinstance(x, str) else json.dumps(x))

    def adopt(self, **over):
        self.put(**dict(dict(config=dict(self.raw, spend_guard=True), arm=self.guarded_arm, state=self.guarded_state,
                             budgets={"gcp": self.gcp}), **over))

    def statuses(self, cfg, a):
        self.described += 1
        self.asked = cfg["vms"]
        by = {rule.where(v): v["name"] for v in self.raw["vms"]}
        return {v["name"]: copy.deepcopy(self.sts.get(by.get(rule.where(v), v["name"]))) for v in cfg["vms"]}, []

    def cloud(self, vm, verb, extra=()):
        self.moves.append((verb[-1], vm["name"]))
        return 0, "{}"

    def alarm(self, b_, state, key, body, budget=False, now=None, repeat=False):
        sent = state.setdefault("alarms", {})
        if key not in sent or repeat and self.clock - sent[key] >= 3600:
            sent[key] = self.clock
            self.alarms.append((key, body, budget))

    def up(self, name, **state):
        self.sts[name] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "198.51.100.7", "machine_type": "c4a-standard-8"}
        self.put(state=dict({"bill": {"at": self.clock - 60, "running": [name]}, "addresses": {name: "198.51.100.7"}}, **state))

    def tick(self, then=None):
        """One live tick; THEN edits the files just after the lock is taken, as a person's save would."""
        os.environ["LIGHTHOUSE_DESK"] = "1"
        locked = []

        def flock(fd, op):
            FLOCK(fd, op)
            if then and not locked:
                then()
            locked.append(op)
        self.moves.clear()
        out = io.StringIO()
        with patch.object(live.fcntl, "flock", flock), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
        self.said, self.locked = out.getvalue(), bool(locked)
        self.clock += 60
        return rc

    def arm(self, **flags):
        os.environ.pop("LIGHTHOUSE_DESK", None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = live.cmd_arm(b, SimpleNamespace(**dict({"off": False, "check": False, "vms_stay_up": False}, **flags)))
        self.said = out.getvalue()
        return rc

    def keys(self):
        return {k for k, _, _ in self.alarms}

    def rows(self):
        return b.ledger_file().read_text() if b.ledger_file().exists() else ""

    def state(self):
        return json.loads(self.path("state").read_text())

    def closed(self, then=None, rc=2):
        """A tick that bills, moves and rewrites nothing."""
        files = {k: self.path(k) for k in ("config", "arm", "state", "budgets")}
        if then:
            then()
        was, rows, asked = {k: p.read_bytes() if p.exists() else None for k, p in files.items()}, self.rows(), self.described
        self.assertEqual(self.tick(), rc, self.said)
        self.assertEqual(({k: p.read_bytes() if p.exists() else None for k, p in files.items()}, self.rows(), self.moves,
                          self.described), (was, rows, [], asked))

    # -- no mark anywhere: main's roads

    def test_without_a_mark_the_early_exits_take_no_lock(self):
        self.queue = 8
        for files, rc, said in (({"config": None}, 0, "no config: nothing to do"),
                                ({"config": "{"}, 2, "burst: unreadable: "),
                                ({"config": dict(self.raw, repo=7)}, 2, "burst: "),
                                ({"config": dict(self.raw, spend_guard=False), "arm": {"armed": False}}, 0, "burst: off"),
                                ({"arm": None}, 0, "burst: off")):
            self.put(**dict({"config": self.raw, "arm": {"armed": True, "at": NOW}}, **{
                k: v for k, v in files.items() if v is not None}))
            for k in files:
                if files[k] is None:
                    self.path(k).unlink()
            self.assertEqual(self.tick(), rc, files)
            self.assertIn(said, self.said)
            self.assertEqual((self.locked, (self.home / "burst.lock").exists(), self.moves), (False, False, []))

    def test_without_a_mark_the_tick_is_mains_a_false_key_too(self):
        self.queue = 8
        for raw in (self.raw, dict(self.raw, spend_guard=False)):
            self.put(config=raw, state={"bill": {"at": self.clock - 60, "running": []}})
            self.assertEqual((self.tick(), len(self.moves)), (0, 1), self.said)
            self.assertEqual((self.moves[0][0], self.alarms), ("start", []))
            self.assertFalse({"guard", "guard_stops", "where"} & set(self.state()))
        self.assertTrue(all("where" not in json.loads(x) for x in self.rows().splitlines()))

    def test_an_unusable_state_without_a_mark_keeps_the_stateless_road(self):
        self.sts["fast-1"] = {"status": "RUNNING", "last_start": NOW}
        for text in ("{", "null", '{"rule": []}'):
            self.put(state=text)
            self.assertEqual((self.tick(), self.moves, self.path("state").read_text()), (3, [("stop", "fast-1")], text))
        self.path("state").unlink()   # main read a dangling link as absent; its target may have held the only mark
        self.path("state").symlink_to(self.root / "gone")
        self.assertEqual((self.tick(), self.moves), (3, [("stop", "fast-1")]))
        self.assertTrue(self.path("state").is_symlink())

    # -- the key alone, before adoption

    def test_a_key_before_adoption_bills_and_stops_at_the_ceiling_and_admits_nothing(self):
        self.up("fast-1")
        self.queue = 40
        self.put(config=dict(self.raw, spend_guard=True))
        self.assertEqual(self.tick(), 0, self.said)
        self.assertEqual((self.moves, [k for k, _, _ in self.alarms]), ([], [live.GUARD_UNADOPTED]))
        self.assertEqual((self.state()["requests"], self.state()["rule"]["boot_at"]), ({}, {}))
        rows = [json.loads(x) for x in self.rows().splitlines()]
        self.assertEqual([(r["vm"], "where" in r) for r in rows], [("fast-1", False)])
        self.tick()
        self.assertEqual(len(self.alarms), 1, "said once")
        live.append(b.ledger_file(), {"at": self.clock, "usd": 5000})
        self.tick()
        self.assertEqual(self.moves, [("stop", "fast-1")], "main's ceiling, the key in the config or not")
        self.sts["fast-1"], self.alarms[:] = {"status": "TERMINATED"}, []
        b.ledger_file().unlink()
        self.put(config=self.raw)
        self.assertEqual((self.tick(), self.moves[0][0]), (0, "start"), self.said)
        self.assertNotIn(live.GUARD_UNADOPTED, self.state()["alarms"])

    def test_a_key_before_adoption_calls_no_drain_off_and_stops_a_finished_one(self):
        busy = {"online": 2, "busy": 2, "all_online": 2, "all_busy": 2, "listed": 2, "units_read": True, "units_up": 2, "unread": False}
        rd = {"at": NOW, "hosted": False, "usual_online": 1, "usual_idle": 0, "off_heavy_on": 1, "off_heavy_busy": 1,
              "off_light_on": 0, "off_light_busy": 0, "off_tiny_on": 0, "qh": 40, "ql": 0, "qt": 0, "queued": 40,
              "oldest_wait_s": 3600, "gh_remaining": None}
        plain = {k: v for k, v in self.raw.items() if k != "runner_labels"}
        for raw in (self.raw, plain):
            for since, up, moves, draining in ((NOW, True, [], ["fast-1"]), (NOW, False, [("stop", "fast-1")], []),
                                               (NOW - 86400, True, [], [])):
                with self.subTest(labels=raw is self.raw, since=since, up=up):
                    self.alarms.clear()
                    self.queue = 40
                    self.up("fast-1", rule={"draining": {"fast-1": since}})
                    self.units = {"fast-1-1.service", "fast-1-2.service"} if up else set()
                    none = dict.fromkeys(busy, 0) | {"units_read": True, "unread": False, "listed": 2}
                    rd["at"] = self.clock
                    rd["vm_runners"] = dict({n: none for n in self.names}, **({"fast-1": busy} if up else {}))
                    self.put(config=dict(raw, spend_guard=True))
                    with patch.object(b, "reading_of", lambda cfg, a: (copy.deepcopy(rd), None)):
                        self.assertEqual(self.tick(), 0, self.said)
                    self.assertEqual((self.moves, list(self.state()["rule"]["draining"])), (moves, draining), self.said)
                    if since < NOW and raw is plain:
                        self.assertIn("drain stuck: fast-1", self.keys())
        self.units = {"fast-1-1.service", "fast-1-2.service"}
        holds = dict(self.raw, vms=[dict(vm, held=vm["name"] == "fast-1") for vm in self.raw["vms"]])
        for raw, held in ((self.raw, []), (holds, []), (self.raw, ["fast-1"])):   # a person's hold ends a drain too
            for key, moves in ((True, []), (False, [("calloff", "fast-1")])):
                self.up("fast-1", rule={"draining": {"fast-1": NOW}, "held": held})
                self.put(config=dict(raw, spend_guard=key))
                self.tick()
                self.assertEqual([m for m in self.moves if m[1] == "fast-1"], moves, (held, key, self.said))
                self.assertEqual("fast-1" in self.state()["rule"]["draining"], key)

    def test_a_key_before_adoption_wakes_nothing_to_keep_it_alive(self):
        old = {"last_online": {n: self.clock - 30 * 86400 for n in self.names}}
        for raw, woken in ((dict(self.raw, spend_guard=True), []), (self.raw, ["start"])):
            self.put(config=raw, state=dict(old, bill={"at": self.clock - 60, "running": []}))
            self.assertEqual((self.tick(), [v for v, _ in self.moves]), (0, woken), self.said)

    def test_a_key_set_again_after_a_rollback_is_the_same_road(self):
        live.append(b.ledger_file(), {"at": NOW, "usd": 1, "vm": "fast-1", "from": NOW - 60, "seconds": 60, "where": A1})
        self.queue = 8
        self.put(config=dict(self.raw, spend_guard=True))
        self.assertEqual((self.tick(), self.moves, self.keys()), (0, [], {live.GUARD_UNADOPTED}))
        self.assertFalse({"guard", "guard_stops", "where"} & set(self.state()))

    def test_a_malformed_key_gets_no_exception(self):
        self.up("fast-1")
        live.append(b.ledger_file(), {"at": NOW, "usd": 5000})
        for text in (json.dumps(dict(self.raw, spend_guard="yes")), json.dumps(dict(self.raw, spend_guard=None)),
                     '{"spend_guard": true, "spend_guard": true, ' + json.dumps(self.raw)[1:]):
            self.alarms.clear()
            (self.home / "burst-alarms.json").unlink(missing_ok=True)
            self.closed(lambda: self.put(config=text))
            self.assertEqual(self.keys(), {live.GUARD_FAULT})

    # -- marks, faults and the closed road

    def test_every_durable_mark_closes_the_tick_with_the_key_in_or_out(self):
        self.up("fast-1")
        legacy = self.state()
        for raw in (dict(self.raw, spend_guard=True), self.raw):
            for arm, state in ((self.guarded_arm, self.guarded_state), (self.guarded_arm, legacy),
                               ({"armed": True, "at": NOW}, self.guarded_state), ({"armed": True, "at": NOW}, dict(legacy, guard_stops={})),
                               (self.guarded_arm, "{"), ({"armed": True, "at": NOW}, '{"guard": 7}')):
                self.alarms.clear()
                (self.home / "burst-alarms.json").unlink(missing_ok=True)
                (self.home / "burst-roster.json").write_text("{}")
                self.closed(lambda: self.adopt(config=raw, arm=arm, state=state))
                self.assertEqual([(k, x) for k, _, x in self.alarms], [(live.GUARD_FAULT, True)])
                self.assertFalse((self.home / "burst-roster.json").exists())
        for _ in range(60):
            self.tick()
        self.assertEqual(len(self.alarms), 2, "hourly")

    def test_an_arm_record_that_does_not_read_is_a_fault_before_billing(self):
        self.up("fast-1")
        for text in ("{", "null", '{"armed": 1}', '{"armed": true, "gaurd": {}}', '{"armed": true, "guard": 7}'):
            self.alarms.clear()
            (self.home / "burst-alarms.json").unlink(missing_ok=True)
            self.closed(lambda: self.put(arm=text))
            self.assertEqual(self.keys(), {live.GUARD_FAULT}, text)
        self.adopt(arm="{")
        self.path("arm").unlink()   # an off keeps its record, so none beside a marked state was lost
        self.closed()
        self.assertIn("no arm record", self.said)

    def test_clean_off_is_0_and_an_unread_config_is_clocked_even_then(self):
        off = dict(self.guarded_arm, armed=False)
        for files in ({}, {"state": "{"}, {"config": self.raw}):
            self.adopt(**dict({"arm": off}, **files))
            self.closed(rc=0)
            self.assertEqual(self.alarms, [])
        self.adopt(arm=off, config="{")
        for minute in range(20):
            self.closed()
            self.assertEqual(self.keys(), {live.CONFIG_UNREAD} if minute >= 15 else set(), minute)
        self.assertIn("burst is not armed", self.alarms[0][1])

    def test_a_config_gone_or_torn_on_an_adopted_armed_host_is_said(self):
        self.adopt(config="{")
        for _ in range(16):
            self.closed()
        self.assertEqual(self.keys(), {live.GUARD_FAULT, live.CONFIG_UNREAD})
        self.path("config").unlink()
        ops, legacy = SimpleNamespace(common=common), {"armed": True, "at": NOW}
        with patch.object(live, "ops_tick", lambda o, a: 7):
            for arm, state, rc in ((self.guarded_arm, None, 7), (self.guarded_arm, self.guarded_state, 7), (legacy, self.guarded_state, 7),
                                   ("{", {}, 7), ("null", None, 7), (None, self.guarded_state, 7), (legacy, {}, 0), (None, "{", 0),
                                   (None, None, 0)):
                for k, x in (("arm", arm), ("state", state)):
                    self.path(k).unlink(missing_ok=True)
                    if x is not None:
                        self.put(**{k: x})
                self.assertEqual(live.after_overflow(ops, None, 0), rc, (arm, state))

    def test_a_repair_ends_the_fault_s_alarm_on_every_road(self):
        good = {"armed": True, "at": NOW}
        for repair in ({"arm": good}, {"arm": {"armed": False}}, {"arm": good, "config": "{"}, {"arm": good, "config": None},
                       {"arm": dict(self.guarded_arm, armed=False)}):
            with self.subTest(repair):
                self.alarms.clear()
                (self.home / "burst-alarms.json").unlink(missing_ok=True)
                self.put(config=self.raw, state={"bill": {"at": self.clock - 60, "running": []}})
                for files in ({"arm": "{"}, repair, {"arm": "{"}):
                    self.put(**files)
                    self.tick()
                self.assertEqual([k for k, _, _ in self.alarms].count(live.GUARD_FAULT), 2)

    def test_a_guarded_host_s_clocks_of_the_desk_and_the_config_start_again(self):
        side = self.home / "burst-alarms.json"
        self.adopt()
        side.write_text(json.dumps({"desk_since": NOW - 86400, "config_since": NOW - 86400}))
        self.closed()
        self.assertFalse({"desk_since", "config_since"} & set(json.loads(side.read_text())))

    # -- what changed by the time the lock was taken

    def test_the_reading_under_the_lock_alone_picks_the_road(self):
        self.queue = 8
        key, bad = dict(self.raw, spend_guard=True), '{"guard": 7}'
        clean = {"bill": {"at": self.clock - 60, "running": []}}
        fresh = dict(config=self.raw, arm={"armed": True, "at": NOW}, state=clean)
        for name, before, after, rc, moved, keys in (
                ("the key goes", {"config": key}, {"config": self.raw}, 0, 1, set()),
                ("the key comes", {}, {"config": key}, 0, 0, {live.GUARD_UNADOPTED}),
                ("a marked state is cleared", {"config": key, "state": bad}, {"state": clean}, 0, 0, {live.GUARD_UNADOPTED}),
                ("and the config repaired", {"config": "{", "state": bad}, {"config": key, "state": clean}, 0, 0, {live.GUARD_UNADOPTED}),
                ("repaired without a key", {"config": "{", "state": bad}, {"config": self.raw, "state": clean}, 0, 1, set()),
                ("a mark appears", {}, {"arm": self.guarded_arm}, 2, 0, {live.GUARD_FAULT}),
                ("a marked state appears", {}, {"state": self.guarded_state}, 2, 0, {live.GUARD_FAULT}),
                ("switched off", {}, {"arm": {"armed": False}}, 0, 0, set()),
                ("an adopted host switched off", {"config": key, "arm": self.guarded_arm, "state": self.guarded_state},
                 {"arm": dict(self.guarded_arm, armed=False)}, 0, 0, set()),
                ("the arm torn", {"config": key}, {"arm": "{"}, 2, 0, {live.GUARD_FAULT}),
                ("the config torn", {}, {"config": "{"}, 2, 0, set())):
            with self.subTest(name):
                self.alarms.clear()
                (self.home / "burst-alarms.json").unlink(missing_ok=True)
                b.ledger_file().unlink(missing_ok=True)
                self.put(**dict(fresh, **before))
                self.assertEqual(self.tick(lambda: self.put(**after)), rc, self.said)
                self.assertEqual((len(self.moves), self.keys()), (moved, keys))
                if rc or "off" in name:
                    self.assertEqual(self.rows(), "", "nothing is billed")

    def test_a_mark_that_appears_later_vetoes_the_moves_and_picks_no_road(self):
        self.queue = 8
        for after, stops in (({"config": dict(self.raw, spend_guard=True)}, True), ({"arm": self.guarded_arm}, False),
                             ({"arm": "{"}, False)):
            def slow(cfg, a):
                self.put(**after)
                return self.statuses(cfg, a)
            self.put(config=self.raw, arm={"armed": True, "at": NOW}, state={"bill": {"at": self.clock - 60, "running": []}})
            with patch.object(b, "statuses_of", slow):
                self.assertEqual((self.tick(), self.moves), (3, []), self.said)
            cfg = b.rule.config(self.raw)[0]
            self.assertEqual((live.moved_on(b, SimpleNamespace(config=None), cfg, "stop"),
                              live.moved_on(b, SimpleNamespace(config=None), cfg, "start")), (not stops, True))

    # -- arm, check and disarm

    def test_arm_and_check_refuse_a_mark_and_a_torn_record(self):
        for files in ({"config": dict(self.raw, spend_guard=True)}, {"arm": self.guarded_arm}, {"state": self.guarded_state}, {"arm": "{"}):
            self.put(**dict(dict(config=self.raw, arm={"armed": True, "at": NOW}, state={}), **files))
            was = {k: self.path(k).read_text() for k in ("config", "arm", "state")}
            self.assertEqual((self.arm(), self.arm(check=True)), (2, 2), files)
            self.assertEqual({k: self.path(k).read_text() for k in was}, was)
            self.assertIn("refused", self.said)

    def test_a_false_key_arms_and_checks_as_no_key(self):
        for raw in (self.raw, dict(self.raw, spend_guard=False)):
            self.put(config=raw, arm={"armed": False}, state={"bill": {"at": NOW, "running": []}})
            with self.job():
                self.assertEqual((self.arm(), self.arm(check=True)), (0, 0), self.said)
            self.assertTrue(json.loads(self.path("arm").read_text())["armed"])

    @contextlib.contextmanager
    def job(self):
        with patch.object(live.sys, "platform", "linux"), patch.object(live, "timer_job", lambda: ("/bin", None)), \
                patch.object(live.shutil, "which", lambda name, path=None: "/bin/gcloud"):
            yield

    def test_a_mark_that_comes_while_arming_leaves_the_switch_and_the_state(self):
        for mark in ({"config": dict(self.raw, spend_guard=True)}, {"state": {"bill": {"at": NOW - 86400, "running": ["fast-1"]}, "guard_stops": {}}},
                     {"arm": self.guarded_arm | {"armed": False}}):
            self.put(config=self.raw, arm={"armed": False}, state={"bill": {"at": NOW - 7200, "running": ["fast-1"]}})
            was = {k: json.loads(json.dumps(mark[k])) if k in mark else json.loads(self.path(k).read_text())
                   for k in ("config", "arm", "state")}

            def slow(cfg, a):
                self.put(**mark)
                return self.statuses(cfg, a)
            with self.job(), patch.object(b, "statuses_of", slow):
                self.assertEqual(self.arm(), 2, self.said)
            self.assertEqual({k: json.loads(self.path(k).read_text()) for k in was}, was)

    def test_a_guarded_off_waits_for_every_machine_and_keeps_the_map_and_the_holds(self):
        self.guarded_state["held_restarts"] = {A1: NOW}
        self.adopt()
        self.sts.update({"fast-1": {"status": "RUNNING"}, "fast-2": None})
        was = self.path("arm").read_text()
        self.assertEqual(self.arm(off=True), 2)
        self.assertEqual(self.path("arm").read_text(), was)
        for said in ("fast-1 (%s) reads RUNNING" % A1, "reads unread", "--vms-stay-up"):
            self.assertIn(said, self.said)
        self.assertNotIn("fast-3 (", self.said)
        self.assertEqual({vm["gcloud_configuration"] for vm in self.asked}, {"burst"})
        with patch.object(common, "unattended_caller", lambda: "dispatch"):
            self.assertEqual((self.arm(off=True, vms_stay_up=True), self.path("arm").read_text()), (2, was), "a person's word")
        self.guarded_arm["guard"]["cutover"] = True
        self.adopt()
        state = self.path("state").read_text()
        self.assertEqual(self.arm(off=True, vms_stay_up=True), 0)
        record = json.loads(self.path("arm").read_text())
        self.assertEqual((record["armed"], record["guard"]["map"], record["guard"]["cutover"]),
                         (False, self.guarded_arm["guard"]["map"], False))
        self.assertEqual((self.path("state").read_text(), self.released), (state, []))
        self.closed(rc=0)
        self.assertEqual(self.arm(off=True), 0, "already off: nothing to refuse")
        self.assertIn("fast-1 (%s) reads RUNNING" % A1, self.said)

    def test_a_guarded_off_waits_for_the_tick_and_takes_the_roster(self):
        self.adopt()
        roster, was = self.home / "burst-roster.json", self.path("arm").read_text()
        roster.write_text("{}")
        with (self.home / "burst.lock").open("a") as held:
            FLOCK(held, live.fcntl.LOCK_EX)
            self.assertEqual((self.arm(off=True), self.path("arm").read_text(), roster.exists()), (2, was, True))
        self.assertEqual((self.arm(off=True), roster.exists()), (0, False))

        def torn(lock):
            self.put(arm="{")
            return True
        self.adopt()
        with patch.object(live, "lock_waited", torn):
            self.assertEqual((self.arm(off=True), self.path("arm").read_text()), (2, "{"))

    def test_an_off_beside_a_lost_arm_record_says_so_and_ends_no_alarm(self):
        self.adopt()
        self.path("arm").unlink()
        self.assertEqual((self.arm(off=True), self.arm(off=True, vms_stay_up=True), self.path("arm").exists()), (2, 2, False))
        self.assertIn("there is no arm record", self.said)
        self.closed()
        self.assertEqual(self.keys(), {live.GUARD_FAULT})

    def test_a_guarded_off_names_a_machine_no_config_lists_any_more(self):
        gone, last = self.raw["vms"][0], self.guarded_state["guard"]["last_cfg"]
        last["vms"] = [vm for vm in last["vms"] if vm["name"] != gone["name"]]
        self.adopt(config=dict(self.raw, spend_guard=True, vms=self.raw["vms"][1:]))
        self.sts[gone["name"]] = {"status": "STOPPING"}
        self.assertEqual(self.arm(off=True), 2)
        self.assertIn("(%s) reads STOPPING" % A1, self.said)
        self.assertEqual({vm.get("gcloud_configuration") for vm in self.asked}, {"burst"})   # the map's own takes a listed VM's
        self.adopt(config="{", state="{")   # the recorded map alone still names it, and what else there is nobody knows
        self.assertEqual(self.arm(off=True), 2)
        self.assertIn("(%s) reads STOPPING" % A1, self.said)
        self.sts[gone["name"]] = {"status": "TERMINATED"}
        self.assertEqual(self.arm(off=True), 2)
        self.assertIn("a machine that only it names is not listed", self.said)
        self.adopt()
        self.assertEqual(self.arm(off=True), 0, "all down")

    def test_a_guarded_off_waits_for_a_config_or_a_map_that_does_not_read(self):
        torn_map = copy.deepcopy(self.guarded_arm)
        torn_map["guard"]["map"]["vms"] = []
        for files, what in (({"config": "{"}, "config is absent or"), ({"config": None}, "config is absent or"),
                            ({"arm": torn_map}, "recorded map"), ({"state": "{"}, "saved state")):
            self.adopt(**files)
            was = self.path("arm").read_text()
            self.assertEqual((self.arm(off=True), self.path("arm").read_text()), (2, was), what)
            self.assertRegex(self.said, "the %s does not read.*: a machine that only it names is not listed" % what)
            self.assertNotIn("stop these first", self.said)
            self.assertEqual(self.arm(off=True, vms_stay_up=True), 0, what)
            self.assertFalse(json.loads(self.path("arm").read_text())["armed"])

    def test_a_guarded_off_names_a_machine_that_one_field_of_the_state_still_keeps(self):
        guards = live.decoder.burst_guard
        gone, was = "example-pa/us-east5-a/gone-9", self.guarded_state
        self.adopt()
        self.sts[gone] = {"status": "RUNNING"}
        for part, fields in guards.FIELDS.items():
            for field in fields:
                state = copy.deepcopy(was)
                value = {"power": "RUNNING", "addresses": "198.51.100.9", "units": {"at": NOW, "runners": []}, "let_down": []}.get(field, NOW)
                holder = state if part == "state" else state.setdefault(part, {})
                holder[field] = [gone] if field in guards.LISTS else {gone: value}
                self.adopt(state=state)
                self.assertEqual(self.arm(off=True), 2, (part, field, self.said))
                self.assertIn("(%s) reads RUNNING" % gone, self.said)

    def test_a_guarded_off_takes_a_stopped_machine_as_down(self):
        self.adopt()
        self.sts["fast-1"] = {"status": "STOPPED"}
        self.assertEqual(self.arm(off=True), 0, self.said)

    def test_an_off_host_s_repaired_config_starts_its_clock_again(self):
        for arm in ({"armed": False}, dict(self.guarded_arm, armed=False)):
            self.alarms.clear()
            self.adopt(arm=arm, config="{", **({} if "guard" in arm else {"state": {}}))
            self.tick()
            self.put(config=self.raw)
            self.assertEqual(self.tick(), 0, self.said)
            self.clock += 86400
            self.put(config="{")
            self.assertEqual((self.tick(), self.alarms), (2, []))

    def test_a_guarded_off_reads_again_after_its_describes(self):
        self.adopt()

        def slow(cfg, a):
            self.put(arm=dict(self.guarded_arm, at=NOW + 5))
            return self.statuses(cfg, a)
        with patch.object(b, "statuses_of", slow):
            self.assertEqual(self.arm(off=True), 2)
        self.assertTrue(json.loads(self.path("arm").read_text())["armed"])

    def test_an_off_without_a_mark_is_mains_and_never_lets_go_a_hold_adopted_meanwhile(self):
        self.up("fast-1", held_restarts={"fast-1": NOW})
        self.put(config=dict(self.raw, spend_guard=True))   # the key alone is no adoption: its VM is named all the same
        self.assertEqual((self.arm(off=True), json.loads(self.path("arm").read_text())), (0, {"armed": False}))
        self.assertIn("fast-1 reads RUNNING: nothing bills", self.said)
        self.assertEqual(self.released, ["fast-1"])
        self.put(arm={"armed": True, "at": NOW})

        def slow(cfg, a):
            self.put(arm=self.guarded_arm)
            return self.statuses(cfg, a)
        with patch.object(b, "statuses_of", slow):
            self.assertEqual((self.arm(off=True), self.released), (0, ["fast-1"]))
        self.put(arm="{")
        self.assertEqual((self.arm(off=True), self.path("arm").read_text()), (2, "{"), "it may be the adoption's one record")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=1)

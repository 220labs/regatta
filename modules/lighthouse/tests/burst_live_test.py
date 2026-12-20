"""Live burst cases, called by burst.sh with its scratch HOME/config. No cloud, network or standing job."""
import contextlib
import copy
import fcntl
import io
import json
import os
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "burst.sh")
sys.path.insert(0, str(B.parent.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402
b = common.load_source("burst_cli_live", B)
ops = common.load_source("ops_cli_burst", B.with_name("ops"))
live, rule = b.live, b.rule
REAL_ALIASES, REAL_GCLOUD, REAL_DESCRIBE = live.aliases, b.gcloud, b.describe
REAL_STATUSES = b.statuses_of

NOW = 1800000000.0


class BurstLive(unittest.TestCase):
    def setUp(self):
        self.root = T / self._testMethodName
        self.root.mkdir()
        self.cfg, why = rule.config({"repo": "sample", "month_ceiling_usd": 40, "usual_jobs_per_runner_hour": 10,
            # one start a round, as the cases before the owner's ramp (2026-12-14) were written; R6's case widens it
            "bars": {"sustain_s": 0, "min_run_min": 0, "calm_for_min": 0, "calm_min": 0, "starts_max": 1},
            "vms": [{"name": n, "instance": n, "alias": n + "-ci", "runner_prefix": n + "-runner",
                     "gcloud_configuration": "sample", "project": "example-project", "zone": "us-central1-a",
                     "usd_per_hour": price, "jobs_per_hour": rate, "disk_gb": 0, "spot": n.startswith("spot")}
                    for n, price, rate in (("large", 1.18, 216), ("t2d", .34, 80),
                                            ("spot-c", .2, 60), ("spot-b", .2, 60), ("spot-a", .2, 60))]})
        assert self.cfg, why
        self.clock = NOW
        self.sts = {v["name"]: {"status": "TERMINATED"} for v in self.cfg["vms"]}
        self.rd = {"at": NOW, "usual_online": 1, "usual_idle": 0, "queued": 1000, "oldest_wait_s": 3600,
                   "vm_runners": {v["name"]: {"online": 0, "busy": 0, "serving": 0, "listed": 12, "units_read": True,
                                              "units_up": 0} for v in self.cfg["vms"]}}
        self.moves, self.alarms, self.issues = [], [], []
        self.bad = self.stalled = self.unread = False
        for obj, attr, value in ((b, "state_dir", lambda: self.root),
                (b, "load_config", lambda a: (self.cfg, Path("cfg"), None)),
                (b, "statuses_of", lambda cfg, a: (copy.deepcopy(self.sts), ["cloud unread"] if self.unread else [])),
                (b, "reading_of", lambda cfg, a: (copy.deepcopy(self.rd), None)),
                (b, "gcloud", self.cloud), (b, "describe", lambda vm: (copy.deepcopy(self.sts[vm["name"]]), None)),
                (live, "session", lambda c: False), (live, "host_refusal", lambda c: None),
                (live, "armed", lambda c: True), (live.time, "time", lambda: self.clock),
                (live, "aliases", lambda vm, ip: None), (b.common, "LOG_DIR", self.root / "logs"),
                (b.common, "tool", lambda name: Path("ask")), (b.common, "load_source", lambda *args: SimpleNamespace(issue_open=self.issue))):
            p = patch.object(obj, attr, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"})
        p.start()
        self.addCleanup(p.stop)

    def issue(self, title, body, **kw):
        self.alarms.append((title, kw))
        self.issues.append((title, body))
        return 1, None

    def cloud(self, vm, verb):
        n = vm["name"]
        self.moves.append((verb[-1], n))
        if self.bad:
            return 1, "capacity unavailable"
        if verb[-1] == "start" and not self.stalled:
            self.sts[n] = {"status": "RUNNING", "last_start": self.clock, "ip": "192.0.2.8"}
            self.rd["vm_runners"][n].update(online=12, serving=12)
        elif verb[-1] == "stop":
            self.sts[n] = {"status": "TERMINATED", "last_stop": self.clock}
        return 0, "{}"

    def state(self):
        return json.loads(b.state_file(False).read_text())

    def titles(self, word):
        return [t for t, _ in self.alarms if word in t]

    def tick(self):
        os.environ["LIGHTHOUSE_DESK"] = "1"   # the job's, dropped by each tick before its children
        self.rd["at"] = self.clock
        code = live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
        self.clock += 60
        return code

    def test_start_and_stop_order(self):
        for _ in range(5):
            self.assertEqual(self.tick(), 0)
        self.assertEqual(self.moves, [("start", n) for n in ("spot-a", "spot-b", "spot-c", "t2d", "large")])
        self.rd["queued"] = 0
        # none busy: the dearest drains first, then the oldest of a price (R1), one at a time (R3)
        for n in ("large", "t2d", "spot-a", "spot-b", "spot-c"):
            self.assertEqual(self.tick(), 0)  # drain
            self.rd["vm_runners"][n].update(online=0, serving=0)
            self.assertEqual(self.tick(), 0)  # stop
        self.assertEqual([n for verb, n in self.moves if verb == "stop"], ["large", "t2d", "spot-a", "spot-b", "spot-c"])
        self.assertTrue(all(v in {"start", "stop"} for v, n in self.moves))

    def test_a_start_round_follows_the_queue(self):
        # R6: ceil(20 / 8) = 3 nodes in one round, the spot tier first
        self.cfg["bars"].update(starts_max=4, node_runners=8)
        self.rd["queued"] = 20
        self.tick()
        self.assertEqual(self.moves, [("start", n) for n in ("spot-a", "spot-b", "spot-c")])
        self.assertEqual(sorted(self.state()["requests"]), ["spot-a", "spot-b", "spot-c"])

    def test_each_start_and_stop_is_one_line_with_its_counts(self):
        # R5: the move log's start and stop rows carry the VM, why, the queue and the VM's busy runners
        self.tick()
        self.rd["queued"] = 0
        self.tick()   # spot-a drains
        self.rd["vm_runners"]["spot-a"].update(online=0, serving=0)
        self.tick()   # and stops
        rows = [json.loads(l) for l in (self.root / "burst-log.jsonl").read_text().splitlines()]
        moves = [(r["verb"], r["word"], r["queued"], r["busy"]) for r in rows if r["verb"] in ("start", "stop")]
        self.assertEqual(moves, [("start", "spot-a", 1000, 0), ("stop", "spot-a", 0, 0)])
        self.assertTrue(all(r["why"] for r in rows))

    def test_a_drain_stops_its_vm_only_once_its_units_read_none_running(self):
        # R2: GitHub reads every runner offline, the VM a unit still running (a job's): no stop until it ends
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        self.rd["vm_runners"]["large"].update(units_up=1)
        self.tick()
        self.rd["vm_runners"]["large"].update(units_up=0, units_read=False)   # the overflow tick's ssh unread
        self.tick()
        self.assertEqual(self.moves, [])
        self.assertIn("large", self.state()["rule"]["draining"])
        self.rd["vm_runners"]["large"].update(units_read=True)
        self.tick()
        self.assertEqual(self.moves, [("stop", "large")])

    def test_a_queue_calls_a_drain_off(self):
        # R7: a VM mid-drain, its idle units already stopped, is kept awake when a queue appears, never stopped
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        self.rd["queued"] = 3
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        live.save(self.root / "burst-roster.json", {})
        self.tick()
        self.assertNotIn(("stop", "large"), self.moves)
        self.assertNotIn("large", self.state()["rule"]["draining"])
        roster = json.loads((self.root / "burst-roster.json").read_text())
        self.assertEqual(roster["hosts"]["large-ci"]["state"], "awake")

    def test_failed_spot_falls_through(self):
        self.stalled = True
        self.tick()
        for _ in range(4):
            self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])
        self.tick()  # boot grace elapsed; skip the failed Spot for 15 minutes
        self.assertEqual(self.moves[-1], ("start", "spot-b"))
        self.assertTrue(any("start failed" in title for title, _ in self.alarms))

    def test_all_spots_unavailable_reaches_on_demand(self):
        self.bad = True
        for _ in range(4):
            self.tick()
        self.assertEqual([n for _, n in self.moves], ["spot-a", "spot-b", "spot-c", "t2d"])

    def test_ceiling_stops_busy_and_unread_configured_vms(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
        self.sts["spot-a"] = None
        self.rd["vm_runners"]["large"]["busy"] = 12
        live.append(b.ledger_file(), {"at": self.clock, "usd": 40})
        self.tick()
        self.assertEqual(set(self.moves), {("stop", "large"), ("stop", "spot-a")})
        self.assertTrue(all(kw["mention"] and kw["labels"] == ("budget",) for _, kw in self.alarms))

    def test_unread_never_moves_before_ceiling(self):
        self.unread = True
        self.assertEqual(self.tick(), 3)
        self.assertEqual(self.moves, [])

    def test_no_move_under_lock(self):
        with (self.root / "burst.lock").open("a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(self.tick(), 0)
        self.assertEqual(self.moves, [])

    def test_busy_reread_cancels_stop(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 900}
        state = {"bill": {"at": self.clock}, "rule": {"draining": {"large": self.clock - 60}}}
        live.save(b.state_file(False), state)
        original = b.reading_of
        count = [0]
        def reread(cfg, a):
            rd, why = original(cfg, a)
            count[0] += 1
            if count[0] > 1:
                rd["vm_runners"]["large"]["busy"] = 1
            return rd, why
        with patch.object(b, "reading_of", reread):
            self.tick()
        self.assertNotIn(("stop", "large"), self.moves)

    def test_torn_ledger_stops_and_does_not_append(self):
        torn = '{"at": 1\n{"at": 2, "usd": 1}\n'   # torn inside: no tick tore it, so no tick cuts it
        b.ledger_file().write_text(torn)
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
        self.tick()
        self.assertIn(("stop", "large"), self.moves)
        self.assertEqual(b.ledger_file().read_text(), torn)

    def test_unattended_arm_is_refused_before_cloud(self):
        with patch.object(b.common, "unattended_caller", lambda: "unattended"), patch.object(b, "statuses_of") as read:
            self.assertEqual(live.cmd_arm(b, SimpleNamespace(off=False, check=False)), 2)
            read.assert_not_called()

    def test_session_tick_refused(self):
        with patch.object(live, "session", lambda c: True), patch.object(b, "statuses_of") as read:
            self.assertEqual(self.tick(), 2)
            read.assert_not_called()

    def test_gcloud_verbs_and_async(self):
        with patch.object(b.shutil, "which", lambda _: "/bin/gcloud"), patch.object(b.subprocess, "run") as run:
            run.return_value = SimpleNamespace(returncode=0, stdout="{}")
            for verb in b.GCLOUD_VERBS:
                REAL_GCLOUD(self.cfg["vms"][0], verb)
                args = run.call_args.args[0]
                self.assertIn("--project=example-project", args)
                self.assertIn("--zone=us-central1-a", args)
                self.assertIn("--configuration=sample", args)
                self.assertEqual("--async" in args, verb[-1] != "describe")
            with self.assertRaises(ValueError):
                REAL_GCLOUD(self.cfg["vms"][0], ("compute", "instances", "delete"))

    def test_aliases_keep_keys_and_mode(self):
        path = self.root / "ssh"
        path.write_text("Host large-ci\n HostName 192.0.2.1\n User ci\n HostKeyAlias pinned-ci\n"
                        "Host large-ops\n HostName 192.0.2.1\n User ops\n HostKeyAlias pinned-ops\n"
                        "Host other\n HostName 192.0.2.1\n")
        path.chmod(0o640)
        REAL_ALIASES(self.cfg["vms"][0], "192.0.2.8", path)
        self.assertEqual(path.read_text().count("HostName 192.0.2.8"), 2)
        self.assertIn("HostKeyAlias pinned-ci", path.read_text())
        self.assertIn("Host other\n HostName 192.0.2.1", path.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_replay_interrupted_ledger_append_once(self):
        row = {"at": self.clock, "from": self.clock - 60, "seconds": 60, "vm": "large", "usd": 1}
        live.save(b.state_file(False), {"bill": {"at": self.clock}, "uncommitted": [row]})
        live.append(b.ledger_file(), row)  # killed after append, before clearing journal
        self.tick()
        rows, why = b.ledger_rows()
        self.assertIsNone(why)
        self.assertEqual(sum(r["usd"] for r in rows), 1)

    def test_corrupt_state_is_retained_and_starts_stay_held(self):
        b.state_file(False).write_text('{"bill": []}')
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
        self.assertEqual(self.tick(), 3)
        self.assertIn(("stop", "large"), self.moves)
        self.assertEqual(b.state_file(False).read_text(), '{"bill": []}')
        for _ in range(4):
            self.tick()
        self.assertFalse(any(verb == "start" for verb, _ in self.moves))
        self.assertEqual(len(self.titles("unread burst state")), 1)   # five ticks, one page
        self.clock += 3600
        self.tick()
        self.assertEqual(len(self.titles("unread burst state")), 2)   # an hour on, again

    def test_arm_change_after_reads_holds_start(self):
        checks = [True, False]
        with patch.object(live, "armed", lambda c: checks.pop(0) if len(checks) > 1 else checks[0]):
            self.assertEqual(self.tick(), 3)
        self.assertEqual(self.moves, [])

    def test_keepalive_observes_online_then_drains(self):
        self.rd["queued"] = 0
        state = {"bill": {"at": self.clock}, "last_online": {n: self.clock - 8 * 86400 for n in self.sts}}
        live.save(b.state_file(False), state)
        self.assertEqual(self.tick(), 0)
        self.assertEqual(self.moves, [("start", "large")])
        self.tick()
        self.assertIn("large", json.loads(b.state_file(False).read_text())["rule"]["draining"])

    def test_stop_retry_while_still_provisioning(self):
        sts = {n: {"status": "TERMINATED"} for n in self.sts}
        sts["large"] = {"status": "PROVISIONING"}
        self.rd["queued"] = 0   # a queue would call the drain off (R7)
        state = {"expected_stops": ["large"], "stop_at": {"large": self.clock - 180}}
        v = rule.judge(self.rd, sts, self.cfg, 0, state, self.clock)
        self.assertIn("large", v.stops)

    def test_ops_keeps_power_tick_after_unit_read_failure(self):
        config = self.root / "cfg/lighthouse"
        config.mkdir(parents=True)
        (config / "burst.json").write_text("{}")
        with patch.object(common, "CONFIG", config.parent), patch.object(ops, "cmd_overflow", lambda a: 3), \
                patch.object(live, "ops_tick", return_value=0) as tick:
            self.assertEqual(ops.main(["overflow"]), 3)
            tick.assert_called_once()

    def test_config_change_during_busy_read_holds_stop(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 900}
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock}, "rule": {"draining": {"large": self.clock - 60}}})
        current, count = [self.cfg], [0]
        original = b.reading_of
        def reread(cfg, a):
            count[0] += 1
            if count[0] == 2:
                current[0] = dict(self.cfg, vms=[])
            return original(cfg, a)
        with patch.object(b, "reading_of", reread), patch.object(b, "load_config", lambda a: (current[0], Path("cfg"), None)):
            self.assertEqual(self.tick(), 3)
        self.assertNotIn(("stop", "large"), self.moves)


    def test_installation_bills_only_the_runs_describe_proves(self):
        for n in self.sts:
            self.sts[n] = {"status": "TERMINATED", "last_start": self.clock - 90000, "last_stop": self.clock - 86400}
        self.sts["t2d"] = {"status": "RUNNING", "last_start": self.clock - 3600, "last_stop": self.clock - 7200}
        self.rd["vm_runners"]["t2d"].update(online=12, busy=12, serving=12)
        self.rd["queued"] = 0
        self.tick()
        rows = {r["vm"]: r["seconds"] for r in b.ledger_rows()[0]}
        self.assertEqual(rows, {"large": 3600, "spot-a": 3600, "spot-b": 3600, "spot-c": 3600, "t2d": 3600})
        self.assertEqual((self.moves, self.alarms), ([], []))
        self.assertNotIn("first", self.state()["bill"])
        self.tick()
        self.assertEqual(sum(r["seconds"] for r in b.ledger_rows()[0] if r["vm"] == "large"), 3600)

    def test_installation_unread_vm_is_billed_once_it_reads(self):
        start = self.clock - 5 * 86400
        self.rd["queued"] = 0
        self.sts["t2d"], self.unread = None, True
        self.tick()
        self.assertEqual(b.ledger_rows()[0], [])
        self.sts["t2d"], self.unread = {"status": "RUNNING", "last_start": start}, False
        self.rd["vm_runners"]["t2d"].update(online=12, serving=12)
        self.tick()
        self.assertEqual([r["seconds"] for r in b.ledger_rows()[0]], [self.clock - 60 - max(start, rule.first_bill(self.cfg, NOW)["at"])])

    def test_second_outage_and_second_failed_start_alarm_again(self):
        self.rd["queued"] = 0
        for _ in range(2):
            self.unread = True
            for _ in range(20):
                self.tick()
            self.unread = False
            self.tick()
        self.assertEqual(len(self.titles("cloud or queue unread")), 2)
        self.rd["queued"], self.bad = 1000, True
        self.tick()
        self.assertEqual(self.titles("start failed"), ["CI burst: start failed: spot-a"])
        self.bad = False
        self.clock += 900
        self.tick()
        self.tick()
        self.assertNotIn("start failed: spot-a", self.state()["alarms"])

    def test_unread_ledger_pages_no_percentage(self):
        b.ledger_file().write_text('{"at": 1\n{"at": 2, "usd": 1}\n')
        self.tick()
        self.assertEqual(self.titles("budget"), [])
        self.assertEqual(len(self.titles("spend unread")), 1)

    def test_unread_config_alarms_after_fifteen_minutes(self):
        self.sts["t2d"] = {"status": "RUNNING", "last_start": self.clock - 60}
        with patch.object(b, "load_config", lambda a: (None, Path("cfg"), "unknown key x")):
            for _ in range(15):
                self.assertEqual(self.tick(), 2)
            self.assertEqual(self.alarms, [])
            for _ in range(5):
                self.tick()
            self.assertEqual(len(self.titles("unread burst config")), 1)
        self.rd["queued"] = 0
        self.tick()
        side = json.loads((self.root / "burst-alarms.json").read_text())
        self.assertEqual((side["alarms"], side.get("alarm_ops", {})), ({}, {}))
        self.assertEqual(self.moves, [])

    def test_dangling_config_link_still_reaches_the_tick(self):
        config = self.root / "cfg/lighthouse"
        config.mkdir(parents=True)
        (config / "burst.json").symlink_to(self.root / "gone.json")
        with patch.object(common, "CONFIG", config.parent), patch.object(ops, "cmd_overflow", lambda a: 0), \
                patch.object(live, "ops_tick", return_value=1) as tick:
            self.assertEqual(ops.main(["overflow"]), 1)
            tick.assert_called_once()

    def test_running_without_runners_stops_and_the_next_tier_starts(self):
        self.rd["queued"] = 1000
        original = self.cloud
        def dumb(vm, verb):   # the VM boots, its runners never connect
            code = original(vm, verb)
            if vm["name"] == "spot-a":
                self.rd["vm_runners"]["spot-a"].update(online=0, serving=0)
            return code
        with patch.object(b, "gcloud", dumb):
            for _ in range(7):
                self.tick()
        self.assertEqual(self.moves[:3], [("start", "spot-a"), ("stop", "spot-a"), ("start", "spot-b")])
        self.assertEqual(len(self.titles("start failed: spot-a")), 1)

    def test_unread_or_waking_vm_at_the_grace_keeps_its_request(self):
        self.rd["queued"] = 1000
        self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])
        for status in ("STAGING", None):
            self.sts["spot-a"] = {"status": status} if status else None
            self.rd["vm_runners"]["spot-a"].update(online=0, serving=0)
            self.clock += 600   # past the boot grace
            self.tick()
            self.assertIn("spot-a", self.state()["requests"], status)
        self.assertEqual(self.titles("start failed"), [])
        self.sts["spot-a"] = {"status": "RUNNING", "last_start": self.clock - 900, "ip": "192.0.2.8"}
        self.tick()   # up at last with no runner: the dead check still applies
        self.assertIn(("stop", "spot-a"), self.moves)

    def test_a_vm_waking_past_three_graces_stops_and_the_next_tier_starts(self):
        self.stalled = True
        self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])
        self.sts["spot-a"] = {"status": "REPAIRING"}   # GCE holds it on its way up
        for _ in range(10):
            self.tick()
        self.assertIn("spot-a", self.state()["requests"])   # past one boot grace, under three: it still waits
        self.assertEqual(self.titles("start failed"), [])
        for _ in range(6):
            self.tick()
        self.assertEqual(self.moves[1:3], [("stop", "spot-a"), ("start", "spot-b")])
        self.assertEqual(self.titles("start failed"), ["CI burst: start failed: spot-a"])

    def test_rearm_bills_a_hand_run_while_off_as_installation_does(self):
        self.sts["large"] = {"status": "TERMINATED", "last_start": self.clock - 7200, "last_stop": self.clock - 3600}
        self.rd["queued"] = 0
        self.tick()
        before = sum(r["seconds"] for r in b.ledger_rows()[0] if r["vm"] == "large")
        self.clock += 14 * 86400   # disarmed two weeks; large run by hand for one hour two days ago
        self.sts["large"] = {"status": "TERMINATED", "last_start": self.clock - 2 * 86400,
                             "last_stop": self.clock - 2 * 86400 + 3600}
        job = {"ProgramArguments": ["python3", "ops", "overflow"], "EnvironmentVariables": {"LIGHTHOUSE_DESK": "1", "PATH": "/job/bin"}}
        with patch.object(live, "armed", lambda c: False):
            self.assertEqual(self.arm(job, gcloud="/job/bin")[0], 0)
        self.tick()
        after = sum(r["seconds"] for r in b.ledger_rows()[0] if r["vm"] == "large")
        self.assertEqual(after - before, 3600)
        self.assertEqual(self.titles("budget"), [])

    def test_rearm_bills_a_vm_seen_running_from_the_last_tick(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        self.rd["vm_runners"]["large"].update(online=12, busy=12, serving=12)
        self.rd["queued"] = 0
        self.tick()
        before = sum(r["seconds"] for r in b.ledger_rows()[0] if r["vm"] == "large")
        disarm = self.state()["bill"]["at"]
        # disarmed; stopped by hand two days later, restarted a day after, re-armed an hour into that run
        self.clock = disarm + 3 * 86400 + 3600
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "last_stop": disarm + 2 * 86400,
                             "ip": "192.0.2.8"}
        job = {"ProgramArguments": ["python3", "ops", "overflow"], "EnvironmentVariables": {"LIGHTHOUSE_DESK": "1", "PATH": "/job/bin"}}
        with patch.object(live, "armed", lambda c: False):
            self.assertEqual(self.arm(job, gcloud="/job/bin")[0], 0)
        self.tick()
        after = sum(r["seconds"] for r in b.ledger_rows()[0] if r["vm"] == "large")
        self.assertGreaterEqual(after - before, 49 * 3600)   # the true run: 48 h before the hand stop, 1 h after

    def test_a_timed_out_start_keeps_its_request(self):
        original = self.cloud
        def slow(vm, verb):
            original(vm, verb)
            self.rd["vm_runners"][vm["name"]].update(online=0, serving=0)   # up, runners never connect
            return (b.TIMED_OUT, "gcloud: timed out") if verb[-1] == "start" else (0, "{}")
        with patch.object(b, "gcloud", slow):
            self.assertEqual(self.tick(), 3)
            self.assertIn("spot-a", self.state()["requests"])
            self.assertEqual(self.titles("start failed"), [])
            for _ in range(6):   # past the boot grace: the dead check stops it and the next tier starts
                self.tick()
        self.assertEqual(self.moves[:3], [("start", "spot-a"), ("stop", "spot-a"), ("start", "spot-b")])

    def test_past_the_deadline_normal_moves_wait_and_ceiling_stops_do_not(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        with patch.object(live, "DEADLINE", -1):
            self.assertEqual(self.tick(), 3)
            self.assertEqual(self.moves, [])
            live.append(b.ledger_file(), {"at": self.clock, "usd": 40})
            self.tick()
        self.assertEqual(self.moves, [("stop", "large")])

    def test_budget_alarms_follow_the_saved_state_and_wait_past_their_bar(self):
        self.rd["queued"] = 0
        live.append(b.ledger_file(), {"at": self.clock, "usd": 33})   # the 80% bar crossed
        with patch.object(live, "ALARMS_BY", -1):
            self.tick()
        self.assertEqual(self.titles("budget"), [])
        self.assertNotIn("alarm_ops", self.state())
        seen = []
        def filed(title, body, **kw):   # the tick's roster and state are on disk before any budget alarm goes out
            seen.append((self.state()["rule"]["last_tick"], (self.root / "burst-roster.json").exists()))
            return self.issue(title, body, **kw)
        with patch.object(b.common, "load_source", lambda *args: SimpleNamespace(issue_open=filed)):
            self.tick()
            self.tick()
        self.assertEqual(len(self.titles("budget 80%")), 1)
        self.assertEqual(seen, [(self.clock - 120, True)])

    def test_a_keepalive_start_held_at_the_deadline_wakes_next_tick(self):
        with patch.object(live, "DEADLINE", -1):
            self.wake()
        self.assertEqual(self.moves, [])
        state = self.state()
        self.assertNotIn("large", state.get("keepalive_attempt", {}))
        self.assertNotIn("large", state.get("keeping", []))
        self.assertNotIn("large", state["rule"].get("hot_since", {}))   # no hot clock it never had
        self.tick()
        self.assertEqual(self.moves, [("start", "large")])

    def test_a_start_held_at_the_deadline_keeps_its_hot_clock(self):
        with patch.object(live, "DEADLINE", -1):
            self.assertEqual(self.tick(), 3)
        self.assertEqual(self.moves, [])
        self.assertEqual(self.state()["rule"]["hot_since"].get("spot-a"), self.clock - 60)

    def test_two_budget_bars_file_one_by_one_inside_the_kill(self):
        self.rd["queued"] = 0
        live.append(b.ledger_file(), {"at": self.clock, "usd": 41})   # 80% and 100% both first crossed
        def slow(title, body, **kw):   # each issue_open takes most of the tail's room
            self.clock += 200
            return self.issue(title, body, **kw)
        with patch.object(b.common, "load_source", lambda *args: SimpleNamespace(issue_open=slow)):
            self.tick()
            self.assertEqual(len(self.titles("budget")), 1)
            self.assertEqual(len(self.state()["alarms"]), 1)   # kept before the second could be killed
            self.tick()
        self.assertEqual([t.rsplit(" ", 1)[1] for t in self.titles("budget")], ["80%", "100%"])

    def test_an_unwritten_ledger_holds_starts_and_alarms(self):
        original = live.append
        def ledger_full(path, row):
            if path == b.ledger_file():
                raise OSError("no space left")
            return original(path, row)
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 600, "ip": "192.0.2.8"}
        self.rd["vm_runners"]["large"].update(online=12, busy=12, serving=12)
        with patch.object(live, "append", ledger_full):
            self.assertEqual(self.tick(), 3)
        self.assertNotIn(("start", "spot-a"), self.moves)
        self.assertEqual(self.titles("ledger"), ["CI burst: " + live.LEDGER_UNWRITTEN])
        self.assertTrue(self.state()["uncommitted"])
        self.assertIn("spot-a", self.state()["rule"]["hot_since"])   # the judge's hot clock comes back
        self.tick()
        self.assertIn(("start", "spot-a"), self.moves)
        self.assertNotIn(live.LEDGER_UNWRITTEN, self.state()["alarms"])

    def test_a_ledger_row_torn_by_its_own_append_is_cut_and_written_again(self):
        original = live.append
        def torn(path, row):
            if path == b.ledger_file():
                with path.open("a") as fh:
                    fh.write('{"at": 18')
                raise OSError("no space left")
            return original(path, row)
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 600, "ip": "192.0.2.8"}
        self.rd["vm_runners"]["large"].update(online=12, busy=12, serving=12)
        self.rd["queued"] = 0
        with patch.object(live, "append", torn):
            self.tick()
        self.assertIsNone(b.ledger_rows()[1])   # status and plan read it whole between ticks
        self.tick()
        rows, why = b.ledger_rows()
        self.assertIsNone(why)
        self.assertEqual(sum(r["seconds"] for r in rows if r.get("vm") == "large"), 660)
        self.assertNotIn(("stop", "large"), self.moves)
        self.assertEqual(self.titles("spend unread"), [])

    def test_a_whole_last_row_missing_its_newline_still_counts(self):
        b.ledger_file().write_text('{"at": %s, "usd": 5}' % self.clock)   # a hand repair, no newline
        self.rd["queued"] = 0
        self.tick()
        rows, why = b.ledger_rows()
        self.assertIsNone(why)
        self.assertEqual(sum(r["usd"] for r in rows if "vm" not in r), 5)

    def test_an_invalid_last_row_missing_its_newline_is_kept_and_fails_closed(self):
        row = '{"at": %s, "usd": "5"}' % self.clock   # parses, but no ledger row: never cut as torn
        b.ledger_file().write_text('{"at": %s, "usd": 36}\n%s' % (self.clock, row))
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
        self.rd["vm_runners"]["large"].update(online=12, busy=12)
        self.tick()
        self.assertTrue(b.ledger_file().read_text().endswith(row + "\n"))
        self.assertIsNotNone(b.ledger_rows()[1])
        self.assertIn(("stop", "large"), self.moves)   # unknown spend stops as the ceiling does
        self.assertEqual(len(self.titles("spend unread")), 1)

    def test_no_alarm_goes_out_before_the_ceiling_stops(self):
        # A slow logbook (60 s an issue) and three failed starts with the reads unread 15 minutes: every alarm waits
        # for the moves, the ones past ALARMS_BY in the state for the next tick, so no ceiling stop is starved.
        def slow(title, body, **kw):
            self.clock += 60
            return self.issue(title, body, **kw)
        live.append(b.ledger_file(), {"at": self.clock, "usd": 40})
        for n in ("large", "t2d"):
            self.sts[n] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        b.state_file(False).write_text(json.dumps({"requests": {n: self.clock - 3600 for n in ("spot-a", "spot-b", "spot-c")},
                                                   "unread_since": self.clock - 1000}))
        self.unread = True
        filed = []
        def seen(title, body, **kw):
            filed.append((title, {n for v, n in self.moves if v == "stop"}))
            return slow(title, body, **kw)
        with patch.object(b.common, "load_source", lambda *args: SimpleNamespace(issue_open=seen)):
            self.tick()
            self.assertEqual({n for v, n in self.moves if v == "stop"}, {"large", "t2d"})
            self.assertTrue(filed and all(stops == {"large", "t2d"} for _, stops in filed), filed)
            state = self.state()
            self.assertEqual(state["requests"], {})
            self.assertTrue(state["alarms_due"])   # past the bar: they wait, kept in the state
            for _ in range(3):
                self.tick()
        self.assertEqual(self.state().get("alarms_due"), {})
        self.assertEqual(sorted(self.titles("start failed")),
                         ["CI burst: start failed: " + n for n in ("spot-a", "spot-b", "spot-c")])
        self.assertEqual(len(self.titles(live.READS_UNREAD)), 1)

    def test_a_held_start_keeps_its_hot_clock_though_keeping_is_stale(self):
        verdict = SimpleNamespace(state={})
        live.unsent({"keeping": ["t2d"]}, verdict, {"hot_since": {"t2d": 5.0}}, "t2d", 10.0)
        self.assertEqual(verdict.state["hot_since"], {"t2d": 5.0})   # the judge's own start, not the keep-alive's
        verdict = SimpleNamespace(state={}, keepalive="t2d")
        live.unsent({"keeping": ["t2d"]}, verdict, {"hot_since": {"t2d": 5.0}}, "t2d", 10.0)
        self.assertEqual(verdict.state, {})

    def test_a_start_whose_request_is_not_journaled_is_tried_next_tick(self):
        original, failed = live.keep, []
        def once(path, obj):
            if path == b.state_file(False) and "spot-a" in obj.get("requests", {}) and not failed:
                failed.append(1)
                return False
            return original(path, obj)
        with patch.object(live, "keep", once):
            self.assertEqual(self.tick(), 3)
        self.assertEqual(self.moves, [])
        self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])

    def test_a_repaired_state_drops_an_unfiled_alarms_op(self):
        down = lambda title, body, **kw: (None, "logbook down")
        b.state_file(False).write_text("{torn")
        with patch.object(b.common, "load_source", lambda *args: SimpleNamespace(issue_open=down)):
            self.tick()
        side = self.root / "burst-alarms.json"
        first = json.loads(side.read_text())["alarm_ops"][live.STATE_UNREAD]
        b.state_file(False).unlink()
        self.tick()
        self.assertEqual(json.loads(side.read_text()).get("alarm_ops"), {})
        self.clock += 30 * 86400
        b.state_file(False).write_text("{torn")
        ops = []
        def filed(title, body, **kw):
            ops.append((kw["op"], kw["since"]))
            return 1, None
        with patch.object(b.common, "load_source", lambda *args: SimpleNamespace(issue_open=filed)):
            self.tick()
        self.assertEqual(len(ops), 1)
        self.assertNotEqual(ops[0][0], first)
        self.assertEqual(ops[0][1], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock - 120)))

    def test_one_reread_serves_every_stop_of_a_tick(self):
        for n in ("large", "t2d", "spot-c"):
            self.sts[n] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large", "t2d", "spot-c"]},
                  "rule": {"draining": {n: self.clock - 7200 for n in ("large", "t2d", "spot-c")}},
                  "addresses": {n: "192.0.2.8" for n in ("large", "t2d", "spot-c")}})
        original, count = b.reading_of, [0]
        def counted(cfg, a):
            count[0] += 1
            return original(cfg, a)
        with patch.object(b, "reading_of", counted), patch.object(b, "reading_now", lambda cfg, a: (copy.deepcopy(self.rd), None)):
            self.tick()
        self.assertEqual(sorted(n for v, n in self.moves if v == "stop"), ["large", "spot-c", "t2d"])
        self.assertEqual(count[0], 1)

    def test_an_unread_state_drops_the_roster(self):
        self.tick()
        self.assertTrue((self.root / "burst-roster.json").exists())
        b.state_file(False).write_text("{torn")
        self.tick()
        self.assertFalse((self.root / "burst-roster.json").exists())

    def test_a_state_the_tick_would_crash_on_takes_the_stateless_road(self):
        for bad in ({"uncommitted": [{"at": self.clock, "usd": 1}]}, {"unread_since": "yesterday"}):
            self.setUp_again()
            live.append(b.ledger_file(), {"at": self.clock, "usd": 50})
            self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
            b.state_file(False).write_text(json.dumps(bad))
            self.unread = "unread_since" in bad
            self.assertEqual(self.tick(), 3, bad)
            self.assertIn(("stop", "large"), self.moves, bad)
            self.assertEqual(len(self.titles(live.STATE_UNREAD)), 1, bad)

    def setUp_again(self):
        (self.root / "burst-alarms.json").unlink(missing_ok=True)
        self.moves[:], self.alarms[:] = [], []

    def test_an_unread_state_s_alarm_past_its_bar_waits_for_the_next_tick(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
        b.state_file(False).write_text("{torn")
        with patch.object(live, "ALARMS_BY", -1):
            self.tick()
        self.assertIn(("stop", "large"), self.moves)
        self.assertEqual(self.titles(live.STATE_UNREAD), [])
        self.tick()
        self.tick()
        self.assertEqual(len(self.titles(live.STATE_UNREAD)), 1)

    def test_a_vm_added_to_the_config_running_is_billed_from_its_start_this_month(self):
        self.tick()
        vm = dict(self.cfg["vms"][0], name="added", instance="added", alias="added-ci", runner_prefix="added-runner")
        self.cfg["vms"].append(vm)
        self.rd["vm_runners"]["added"] = {"online": 12, "busy": 12, "serving": 12, "listed": 12}
        self.sts["added"] = {"status": "RUNNING", "last_start": self.clock - 86400, "ip": "192.0.2.9"}
        self.tick()
        rows, why = b.ledger_rows()
        self.assertIsNone(why)
        billed = sum(r["seconds"] for r in rows if r.get("vm") == "added")
        self.assertGreaterEqual(billed, 86400)   # a day of its run, never the 60 s since the last tick

    def test_a_renamed_vm_is_not_billed_twice(self):
        live.append(b.ledger_file(), {"at": self.clock, "usd": 20})
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 86400, "ip": "192.0.2.8"}
        self.rd["vm_runners"]["large"].update(online=12, busy=12, serving=12)
        self.cfg["month_ceiling_usd"] = 60   # one day of large (28 USD) and the 20 fits, two would not
        self.tick()
        self.cfg["vms"][0] = dict(self.cfg["vms"][0], name="large-x86")
        self.sts["large-x86"] = self.sts.pop("large")
        self.rd["vm_runners"]["large-x86"] = self.rd["vm_runners"].pop("large")
        self.tick()
        rows, why = b.ledger_rows()
        self.assertIsNone(why)
        self.assertLess(sum(r["seconds"] for r in rows if r.get("vm") in ("large", "large-x86")), 86400 + 600)
        self.assertNotIn(("stop", "large-x86"), self.moves)

    def test_the_plan_bills_an_added_vm_as_the_tick_does(self):
        self.tick()
        vm = dict(self.cfg["vms"][0], name="added", instance="added", alias="added-ci", runner_prefix="added-runner")
        self.cfg["vms"].append(vm)
        self.sts["added"] = {"status": "RUNNING", "last_start": self.clock - 86400, "ip": "192.0.2.9"}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(b.cmd_plan(SimpleNamespace(json=True, config=None, status=None, reading=None)), 0)
        rows = json.loads(out.getvalue().strip().splitlines()[-1])["would_bill"]
        self.assertGreaterEqual(sum(r["seconds"] for r in rows if r["vm"] == "added"), 86400)

    def test_a_booting_vm_the_ceiling_stops_files_no_failed_start(self):
        self.stalled = True
        self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])
        self.sts["spot-a"] = {"status": "STAGING", "last_start": self.clock}
        live.append(b.ledger_file(), {"at": self.clock, "usd": 50})
        self.tick()
        self.assertIn(("stop", "spot-a"), self.moves)
        self.assertNotIn("spot-a", self.state()["requests"])
        for _ in range(6):
            self.tick()
        self.assertEqual(self.titles("start failed"), [])

    def test_a_refused_start_s_alarm_waits_for_the_tail(self):
        self.bad = True
        with patch.object(live, "ALARMS_BY", -1):
            self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])
        self.assertEqual(self.titles("start failed"), [])
        self.assertIn("start failed: spot-a", self.state()["alarms_due"])
        self.bad = False
        self.tick()
        self.assertEqual(self.titles("start failed"), ["CI burst: start failed: spot-a"])

    def test_a_settled_alarm_that_recurs_is_a_new_operation(self):
        calls, state = [], {}
        def ok(title, body, **kw):
            calls.append(kw["op"])
            return 1, None
        with patch.object(b.common, "load_source", lambda *a: SimpleNamespace(issue_open=ok)):
            live.alarm(b, state, "start failed: spot-a", "x", now=self.clock)
            live.settled(state, "start failed: spot-a")
            live.alarm(b, state, "start failed: spot-a", "x", now=self.clock + 60)
        self.assertEqual(len(set(calls)), 2)
        self.assertTrue(live.valid_state(state))

    def test_a_lost_alarm_reply_retries_under_the_same_op(self):
        calls = []
        def lost(title, body, **kw):
            calls.append(kw)
            return (None, "reply lost") if len(calls) == 1 else (7, None)
        state = {}
        with patch.object(b.common, "load_source", lambda *a: SimpleNamespace(issue_open=lost)):
            live.alarm(b, state, "start failed: spot-a", "x", now=self.clock)
            live.alarm(b, state, "start failed: spot-a", "x", now=self.clock + 60)
        self.assertEqual(calls[0]["op"], calls[1]["op"])
        self.assertRegex(calls[0]["op"], r"^[a-z0-9][a-z0-9-]{3,63}$")
        self.assertLessEqual(calls[0]["since"], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock - 60)))

    def test_the_token_is_shed_before_the_host_check(self):
        seen = []
        def refusal(c):
            seen.append(os.environ.get("WHARF_READ_TOKEN"))
            return None
        with patch.dict(os.environ, {"WHARF_READ_TOKEN": "tok"}), patch.object(b, "READ_TOKEN", None), \
                patch.object(live, "host_refusal", refusal):
            self.assertEqual(self.tick(), 0)
        self.assertEqual(seen, [None])
        self.assertEqual(self.moves, [("start", "spot-a")])   # the desk's marker was read before it left

    def test_a_retried_stop_drains_from_its_first_stop(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        stop_at = self.clock - 200
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"expected_stops": ["large"], "stop_at": {"large": stop_at}, "draining": {},
                           "last_tick": self.clock - 60}, "addresses": {"large": "192.0.2.8"}})
        original, count = b.reading_of, [0]
        def reread(cfg, a):   # the judge's reading shows none online, the reread before the stop one idle
            rd, why = original(cfg, a)
            count[0] += 1
            if count[0] > 1:
                rd["vm_runners"]["large"].update(online=1, busy=0)
            return rd, why
        with patch.object(b, "reading_of", reread):
            self.tick()
        self.assertEqual(self.state()["rule"]["draining"].get("large"), stop_at)

    def test_a_tick_that_reads_the_switch_off_writes_no_roster(self):
        roster = self.root / "burst-roster.json"
        self.tick()
        self.assertTrue(roster.exists())
        with patch.object(live, "armed", lambda c: False):
            live.roster(b, self.cfg, self.sts, self.state(), self.clock)
        self.assertFalse(roster.exists())

    def test_unwritable_log_never_holds_the_ceiling_stop(self):
        for name in ("burst-log.jsonl", "limits.jsonl"):
            (self.root / name).mkdir()   # a folder where each log's file goes
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
        live.append(b.ledger_file(), {"at": self.clock, "usd": 40})
        self.tick()
        self.assertEqual(self.moves, [("stop", "large")])

    def test_moves_go_to_the_fleets_limits_file(self):
        self.tick()
        rows = [json.loads(l) for l in (self.root / "limits.jsonl").read_text().splitlines()]
        self.assertEqual([(r["key"], r["verb"], r["word"]) for r in rows],
                         [("lighthouse/burst", "intent start", "spot-a"), ("lighthouse/burst", "start", "spot-a")])
        self.assertFalse((self.root / "logs/limits.jsonl").exists())

    def test_unwritable_state_stops_but_never_starts(self):
        def full(path, obj):
            raise OSError("no space left")
        with patch.object(live, "save", full):
            self.assertEqual(self.tick(), 3)
            self.assertEqual((self.moves, self.alarms), ([], []))
            self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 60}
            live.append(b.ledger_file(), {"at": self.clock, "usd": 40})
            self.assertEqual(self.tick(), 3)
        self.assertEqual(self.moves, [("stop", "large")])

    def wake(self):
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock}, "last_online": {"large": self.clock - 8 * 86400}})
        self.tick()

    def test_keepalive_waits_for_every_runner(self):
        self.cfg["bars"]["min_run_min"] = 60   # the calm rule's own drain kept out of it
        self.wake()
        self.assertEqual(self.moves, [("start", "large")])
        self.rd["vm_runners"]["large"].update(online=1, serving=1)
        self.tick()
        self.assertNotIn("large", self.state()["rule"]["draining"])
        self.clock += 300
        self.tick()   # past the boot grace with one of twelve: said, and drained
        self.assertIn("large", self.state()["rule"]["draining"])
        self.assertEqual(len(self.titles("keep-alive incomplete: large")), 1)

    def test_keepalive_incomplete_waits_for_the_tail(self):
        self.cfg["bars"]["min_run_min"] = 60
        self.wake()
        self.rd["vm_runners"]["large"].update(online=1, serving=1)
        self.tick()
        self.clock += 300
        with patch.object(live, "ALARMS_BY", -1):
            self.tick()
        self.assertEqual(self.titles("keep-alive incomplete"), [])
        self.assertIn("keep-alive incomplete: large", self.state()["alarms_due"])
        self.tick()
        self.assertEqual(len(self.titles("keep-alive incomplete: large")), 1)

    def test_a_keepalive_start_the_ceiling_cuts_short_wakes_again(self):
        self.stalled = True
        self.wake()
        self.assertEqual(self.moves, [("start", "large")])
        self.sts["large"] = {"status": "STAGING", "last_start": self.clock}
        live.append(b.ledger_file(), {"at": self.clock, "usd": 50})
        self.tick()
        self.assertIn(("stop", "large"), self.moves)
        self.cfg["month_ceiling_usd"] = 1000
        for _ in range(20):
            self.tick()
        self.assertEqual([m for m in self.moves if m == ("start", "large")], [("start", "large")] * 2)

    def test_keepalive_wakes_one_vm_at_a_time(self):
        self.cfg["bars"]["min_run_min"] = 60
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock},
                                        "last_online": {n: self.clock - 8 * 86400 for n in self.sts}})
        original = self.cloud
        def slow(vm, verb):   # up, its runners not connected yet
            code = original(vm, verb)
            self.rd["vm_runners"][vm["name"]].update(online=0, serving=0)
            return code
        with patch.object(b, "gcloud", slow):
            for _ in range(4):
                self.tick()
        self.assertEqual(self.moves, [("start", "large")])

    def test_refused_keepalive_is_tried_again_the_same_day(self):
        self.bad = True
        self.wake()
        self.clock += 900
        self.tick()
        self.assertEqual(self.moves, [("start", "large")] * 2)

    def test_open_request_is_booting_not_announced(self):
        self.cfg["bars"]["sustain_s"] = 120
        for v in self.cfg["vms"]:
            v.pop("spot")
        st = {n: {"status": "TERMINATED"} for n in self.sts}
        v = rule.judge(self.rd, st, self.cfg, 0, {"last_tick": NOW - 60, "hot_since": {n: NOW - 300 for n in st}}, NOW,
                       requested=["t2d"])
        self.assertEqual(v.starts, [])
        self.assertIn("t2d still boots", v.why)
        self.assertEqual(v.state["hot_since"]["large"], NOW - 300)

    def test_token_and_marker_reach_no_cloud_child(self):
        with patch.dict(os.environ, {"WHARF_READ_TOKEN": "tok", "LIGHTHOUSE_DESK": "1"}), patch.object(b, "READ_TOKEN", None):
            b.shed()
            self.assertNotIn("WHARF_READ_TOKEN", os.environ)
            self.assertNotIn("LIGHTHOUSE_DESK", os.environ)
            self.assertEqual(b.READ_TOKEN, "tok")

    def arm(self, plist=None, gcloud="", loaded=True, **flags):
        """cmd_arm on a stubbed Mac: launchctl's calls returned, PLIST what stands, GCLOUD the one PATH that holds it."""
        path, calls = self.root / "job.plist", []
        if plist is not None:
            path.write_bytes(live.plistlib.dumps(plist))
        main = self.root / "main"
        (main / "modules/lighthouse/bin").mkdir(parents=True, exist_ok=True)
        (main / "modules/lighthouse/bin/ops").write_text("burst")
        def run(cmd, **kw):
            calls.append(cmd[:2])
            return SimpleNamespace(returncode=0 if cmd[0] == "git" or cmd[1] != "print" or loaded else 1,
                                   stdout=str(main / ".git"))
        (self.root / "cfg/lighthouse").mkdir(parents=True, exist_ok=True)
        with patch.object(common, "CONFIG", self.root / "cfg"), patch.object(live, "agent_path", lambda: path), \
                patch.object(live.subprocess, "run", run), patch.object(live.sys, "platform", "darwin"), \
                patch.object(b.common, "unattended_caller", lambda: None), \
                patch.object(live.shutil, "which", lambda n, path=None: "/x/gcloud" if path and gcloud in path else None), \
                patch.dict(os.environ):
            os.environ.pop("LIGHTHOUSE_DESK", None)
            code = live.cmd_arm(b, SimpleNamespace(**dict({"off": False, "check": False}, **flags)))
        return code, calls, path, (self.root / "cfg/lighthouse/burst-arm.json")

    def test_arm_leaves_a_standing_job_alone(self):
        job = {"ProgramArguments": ["python3", "ops", "overflow"], "RunAtLoad": True,
               "EnvironmentVariables": {"LIGHTHOUSE_DESK": "1", "PATH": "/job/bin"}}
        code, calls, path, switch = self.arm(job, gcloud="/job/bin")
        self.assertEqual((code, json.loads(switch.read_text())["armed"]), (0, True))
        self.assertEqual(live.plistlib.loads(path.read_bytes()), job)
        self.assertNotIn(["launchctl", "bootstrap"], calls)

    def test_arm_judges_gcloud_by_the_jobs_path(self):
        job = {"ProgramArguments": ["python3", "ops", "overflow"], "EnvironmentVariables": {"LIGHTHOUSE_DESK": "1", "PATH": "/job/bin"}}
        for check in (False, True):
            code, _, _, switch = self.arm(job, gcloud="/shell/bin", check=check)
            self.assertEqual((code, switch.exists()), (3, False))

    def test_arm_writes_the_desks_own_job_where_none_stands(self):
        code, calls, path, switch = self.arm(None, gcloud="/opt/homebrew/bin", loaded=False)
        job = live.plistlib.loads(path.read_bytes())
        self.assertEqual((code, job["RunAtLoad"], job["StartInterval"], job["ProgramArguments"][-1]), (0, True, 60, "overflow"))
        self.assertEqual(job["EnvironmentVariables"]["PATH"], live.desk_job.job_path())
        self.assertIn(["launchctl", "bootstrap"], calls)
        self.assertTrue(switch.exists())

    def test_linux_arm_needs_the_active_timer(self):
        ops = self.root / "r/bin/ops"
        ops.parent.mkdir(parents=True)
        ops.write_text("burst_live.after_overflow")
        said = {"list-units": "desk-ovf.timer loaded active waiting x\n",
                "show": "ExecStart={ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 %s overflow ; }\n"
                        "Environment=LIGHTHOUSE_DESK=1 PATH=/job/bin\n" % ops}
        with patch.object(live, "systemd", lambda *w: next((v for k, v in said.items() if k in w), "")):
            self.assertEqual(live.timer_job(), ("/job/bin", None))
            # the landing review's third round (2026-12-15): a timer on a checkout whose ops predates the tick
            ops.write_text("no tick here")
            self.assertIn("has no burst tick yet", live.timer_job()[1])
            said["list-units"] = ""
            self.assertIn("no active timer", live.timer_job()[1])

    def test_arm_finds_the_overflow_job_under_another_label(self):
        # the landing review's third round (2026-12-15): a desk scheduled with LIGHTHOUSE_LABEL got a second job
        la = self.root / "la"
        la.mkdir()
        job = {"Label": "dev.example.lighthouse.ops.overflow", "ProgramArguments": ["python3", "ops", "overflow"],
               "EnvironmentVariables": {"LIGHTHOUSE_DESK": "1", "PATH": "/job/bin"}}
        found = la / "dev.example.lighthouse.ops.overflow.plist"
        found.write_bytes(live.plistlib.dumps(job))
        (la / "dev.example.lighthouse.ops.plist").write_bytes(live.plistlib.dumps(
            dict(job, Label="dev.example.lighthouse.ops", ProgramArguments=["python3", "ops", "sample"])))
        (la / "a-torn.plist").write_bytes(b"<?xml")
        seen = []
        with patch.dict(os.environ, {"LIGHTHOUSE_LAUNCH_DIR": str(la)}), patch.object(
                live.subprocess, "run", lambda cmd, **kw: (seen.append(cmd), SimpleNamespace(returncode=0))[1]):
            os.environ.pop("LIGHTHOUSE_LABEL", None)
            self.assertEqual((live.agent_path(), live.agent_job()), (found, ("/job/bin", None)))
            self.assertTrue(live.agent_loaded())
            self.assertEqual(seen[-1][-1], "gui/%d/dev.example.lighthouse.ops.overflow" % os.getuid())
            # install.sh's own name under the overrides wins where it stands
            os.environ["LIGHTHOUSE_LABEL"] = "dev.example.lighthouse.ops"
            self.assertEqual(live.agent_path(), found)
        empty = self.root / "empty"
        empty.mkdir()
        with patch.dict(os.environ, {"LIGHTHOUSE_LAUNCH_DIR": str(empty), "LIGHTHOUSE_LABEL": "dev.example.ops"}):
            # none stands: the name install.sh would write, where install_agent writes it
            self.assertEqual((live.agent_path(), live.agent_job()), (empty / "dev.example.ops.overflow.plist", (None, None)))
            self.assertEqual(live.overflow_label(), "dev.example.ops.overflow")

    def test_off_drops_the_roster_and_names_what_is_up(self):
        (self.root / "cfg/lighthouse").mkdir(parents=True)
        (self.root / "burst-roster.json").write_text("{}")
        self.sts["large"] = {"status": "RUNNING"}
        out = io.StringIO()
        with patch.object(common, "CONFIG", self.root / "cfg"), contextlib.redirect_stdout(out):
            self.assertEqual(live.cmd_arm(b, SimpleNamespace(off=True, check=False)), 0)
        self.assertFalse((self.root / "burst-roster.json").exists())
        self.assertIn("large reads RUNNING: nothing bills, drains or stops it", out.getvalue())
        self.assertNotIn("t2d reads", out.getvalue())

    def shared(self, age=0, repo="sample", **over):
        # `repo` the publishing tick's folder key (burst_roster.publish), `repository` its GitHub slug
        raw = {"at": self.clock - age, "repo": repo, "repository": "o/sample", "share": ["linux"],
               "runners": [{"name": "large-runner-1", "status": "online", "busy": True, "labels": ["linux", "x64"]},
                           {"name": "usual-1", "status": "online", "busy": False, "labels": ["linux", "x64"]}],
               "jobs": [{"id": 1, "created_at": "2027-01-15T07:50:00Z", "labels": ["linux"]}]}
        raw.update(over)
        (self.root / "ci-overflow-reading.json").write_text(json.dumps(raw))

    def live_reads(self):
        calls = []
        original = b.reading_of
        def counted(cfg, a):
            calls.append(1)
            return original(cfg, a)
        p = patch.object(b, "reading_of", counted)
        p.start()
        self.addCleanup(p.stop)
        return calls

    def test_fresh_shared_reading_saves_the_github_read(self):
        # the overflow tick has just published this repo's reading on this host
        calls, a = self.live_reads(), SimpleNamespace(reading=None)
        self.shared(age=30)
        rd, why = b.reading_now(self.cfg, a)
        self.assertIsNone(why)
        self.assertEqual(calls, [])
        self.assertEqual((rd["queued"], rd["usual_online"], rd["usual_idle"]), (1, 1, 1))
        self.assertEqual(rd["vm_runners"]["large"], {"online": 1, "busy": 1, "listed": 1, "serving": 1, "units_read": False,
                                                     "units_up": 0})   # no burst_units: no word of the VM's own
        self.assertEqual(rd["oldest_wait_s"], 570)   # aged to the sample 30 s ago, never to this tick

    def test_stale_foreign_or_unread_shared_reading_reads_github(self):
        calls, a = self.live_reads(), SimpleNamespace(reading=None)
        for case in ({"age": b.SHARED_FRESH + 1}, {"repo": "other"}, {"repo": "o/sample"}, {"repo": None},
                     {"age": -5}, {"share": 7}, {"at": "soon"}):
            self.shared(**case)
            rd, why = b.reading_now(self.cfg, a)
            self.assertEqual((rd, why), (self.rd, None), case)
        (self.root / "ci-overflow-reading.json").write_text("{torn")
        b.reading_now(self.cfg, a)
        (self.root / "ci-overflow-reading.json").unlink()
        b.reading_now(self.cfg, a)
        self.assertEqual(len(calls), 9)

    def test_the_shared_reading_is_matched_by_the_folder_key_not_the_slug(self):
        # the landing review (2026-12-15): burst.json names the registry key; the GitHub slug's name may differ
        calls, a = self.live_reads(), SimpleNamespace(reading=None)
        self.shared(repository="o/Sample-On-GitHub")
        rd, why = b.reading_now(self.cfg, a)
        self.assertEqual((why, calls), (None, []))

    def test_saved_reading_flag_wins_over_the_shared_file(self):
        calls = self.live_reads()
        self.shared()
        b.reading_now(self.cfg, SimpleNamespace(reading="saved.json"))
        self.assertEqual(calls, [1])

    def test_tick_judges_by_the_shared_reading_and_rereads_live_before_a_stop(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 900, "ip": "192.0.2.8"}
        live.save(b.state_file(False), {"bill": {"at": self.clock}, "rule": {"draining": {"large": self.clock - 60}}})
        self.rd["queued"] = 0
        calls = self.live_reads()
        self.shared(jobs=[], runners=[], burst_units={"large-ci": {"large-runner-1": "inactive"}})
        os.environ["LIGHTHOUSE_DESK"] = "1"
        self.assertEqual(live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None)), 0)
        self.assertIn(("stop", "large"), self.moves)
        self.assertEqual(calls, [1])   # the stop's reread alone went to GitHub


    def test_units_held_up_past_drain_max_min_stop_the_vm_and_file_drain_stuck(self):
        # a unit in systemd's restart loop keeps units_up at 1 for good: past drain_max_min GitHub's word alone (none
        # busy) stops the VM, and a bug alarm names what its units read; another VM's drain is no longer held
        self.cfg["bars"]["drain_max_min"] = 50
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(units_up=1)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        for _ in range(47):
            self.tick()
        self.assertEqual(self.moves, [])
        for _ in range(3):
            self.tick()
        self.assertEqual(self.moves, [("stop", "large")])
        self.assertEqual(self.titles("drain stuck"), ["CI burst: drain stuck: large"])
        self.assertEqual([kw["labels"] for t, kw in self.alarms if "drain stuck" in t], [("bug",)])
        rows = [json.loads(l) for l in (self.root / "burst-log.jsonl").read_text().splitlines()]
        self.assertEqual([(r["verb"], r["queued"], r["busy"]) for r in rows if r["verb"] == "stop"], [("stop", 0, 0)])

    def test_online_idle_past_the_bar_keeps_the_vm_and_files_drain_stuck(self):
        # the coordinator's word (2026-12-15): "stop killing jobs" outranks a VM billing on; an online runner the
        # roster could not stop keeps the VM, the alarm says so, and the next VM's drain is not held by it
        self.cfg["bars"]["drain_max_min"] = 50
        for n in ("large", "t2d"):
            self.sts[n] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(online=4, serving=4, units_up=4)
        self.rd["vm_runners"]["t2d"].update(online=8, serving=8, units_up=8)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large", "t2d"]},
                  "rule": {"draining": {"large": self.clock - 3600}, "last_tick": self.clock - 60,
                           "calm_since": {"t2d": self.clock - 600}},
                  "addresses": {"large": "192.0.2.8", "t2d": "192.0.2.8"}})
        self.tick()
        self.assertEqual(self.moves, [])
        self.assertEqual(sorted(self.state()["rule"]["draining"]), ["large", "t2d"])
        self.assertEqual(self.titles("drain stuck"), ["CI burst: drain stuck: large"])
        self.assertIn("kept up", self.issues[-1][1])

    def test_units_unread_for_an_hour_end_the_drain_at_the_bar(self):
        # no road published the units (an ssh read that fails each minute): the plain GitHub read, past the bar
        self.cfg["bars"]["drain_max_min"] = 50
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(units_read=False, units_up=0)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        for _ in range(60):
            self.tick()
        self.assertEqual(self.moves, [("stop", "large")])
        self.assertIn("units_read False", self.issues[-1][1])

    def test_a_busy_reread_holds_even_a_stuck_drain(self):
        self.cfg["bars"]["drain_max_min"] = 50
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(units_up=1)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 3600}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        original = b.reading_of
        def reread(cfg, a):
            rd, why = original(cfg, a)
            rd["vm_runners"]["large"]["busy"] = 1   # a job came between the tick's read and the stop
            return rd, why
        with patch.object(b, "reading_of", reread):
            self.tick()
        self.assertEqual(self.moves, [])
        self.assertIn("large", self.state()["rule"]["draining"])

    def test_a_stateless_stop_carries_the_counts(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 600, "ip": "192.0.2.8"}
        self.rd.update(queued=7)
        self.rd["vm_runners"]["large"].update(busy=3, online=12)
        b.state_file(False).write_text("{torn")
        self.tick()
        rows = [json.loads(l) for l in (self.root / "burst-log.jsonl").read_text().splitlines()]
        self.assertEqual([(r["word"], r["queued"], r["busy"]) for r in rows if r["verb"] == "stop"], [("large", 7, 3)])

    def test_a_vm_renamed_while_disarmed_is_not_billed_twice(self):
        # the landing review (2026-12-15): a day's run billed again under the new name at the re-arm
        t0 = rule.first_bill(self.cfg, NOW)["at"] + 3600
        cfg = copy.deepcopy(self.cfg)
        sts = {v["name"]: {"status": "TERMINATED"} for v in cfg["vms"]}
        sts["large"] = {"status": "RUNNING", "last_start": t0}
        now = t0 + 86400
        prev, ledger = rule.first_bill(cfg, now), []
        for _ in range(3):
            rows, prev = rule.bill(prev, sts, cfg, now)
            ledger += rule.uncommitted(rows, ledger)
            now += 60
        cfg["vms"][0] = dict(cfg["vms"][0], name="large-x86")
        sts["large-x86"] = sts.pop("large")
        rows, _ = rule.bill(live.rearm_bill(prev, cfg, now), sts, cfg, now)
        billed = sum(r["seconds"] for r in ledger + rule.uncommitted(rows, ledger))
        self.assertAlmostEqual(billed / 3600, (now - t0) / 3600, places=2)
        # off at the last tick, a run before it is its old name's: never billed again
        sts2 = dict(sts, **{"large-x86": {"status": "TERMINATED", "last_start": t0, "last_stop": t0 + 600}})
        prev2 = dict(prev, running=[], off=dict(prev["off"], large=now - 60))
        rows, _ = rule.bill(live.rearm_bill(prev2, cfg, now), sts2, cfg, now)
        self.assertEqual([r for r in rows if r["vm"] == "large-x86"], [])

    def test_a_torn_xml_plist_is_no_traceback(self):
        path = self.root / "torn.plist"
        path.write_bytes(b"<?xml version=\"1.0\"?><plist version=\"1.0\"><dict><key>Label</key>")
        with patch.object(live, "agent_path", lambda: path):
            got, why = live.agent_job()
        self.assertIsNone(got)
        self.assertIn("does not read as the overflow job", why)

    def test_describe_waits_longer_than_a_power_write(self):
        seen = []
        def run(cmd, **kw):
            seen.append((cmd[3], kw["timeout"]))
            return SimpleNamespace(returncode=0, stdout="{}")
        with patch.object(b.shutil, "which", lambda _: "/bin/gcloud"), patch.object(b.subprocess, "run", run):
            for verb in b.GCLOUD_VERBS:
                REAL_GCLOUD(self.cfg["vms"][0], verb)
        self.assertEqual(seen, [("describe", b.DESCRIBE_TIMEOUT), ("start", b.GCLOUD_TIMEOUT), ("stop", b.GCLOUD_TIMEOUT)])
        self.assertGreater(b.DESCRIBE_TIMEOUT, b.GCLOUD_TIMEOUT)
        # a start sent at the deadline, then its describe (apply_moves), still leaves the tail its alarms' room
        self.assertLess(live.DEADLINE + b.GCLOUD_TIMEOUT + b.DESCRIBE_TIMEOUT, live.ALARMS_BY)

    def test_status_and_plan_leave_an_append_in_flight_out(self):
        live.append(b.ledger_file(), {"at": self.clock, "vm": "large", "from": self.clock - 60, "seconds": 60, "usd": 1})
        with b.ledger_file().open("a") as fh:
            fh.write('{"at": %d, "vm": "lar' % self.clock)
        self.assertEqual(len(b.ledger_rows(strict=False)[0]), 1)
        self.assertIn("torn line 2", b.ledger_rows()[1])

    def test_plan_takes_the_shared_reading_and_its_units(self):
        # the landing review's third round (2026-12-15): plan read GitHub alone, with no units word, so a drain that
        # the live tick stops on its units showed held
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 900, "ip": "192.0.2.8"}
        live.save(b.state_file(False), {"bill": {"at": self.clock}, "rule": {"draining": {"large": self.clock - 60}}})
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(units_read=False)   # a plain GitHub read: no units
        def plan():
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                b.cmd_plan(SimpleNamespace(json=True, config=None, status=None, reading=None))
            return json.loads(out.getvalue().strip().splitlines()[-1])["stops"]
        self.assertEqual(plan(), [])
        self.shared(age=75, jobs=[], runners=[], burst_units={"large-ci": {"large-runner-1": "inactive"}})
        self.assertEqual(plan(), ["large"])

    def test_a_shared_reading_from_a_busy_minute_is_still_taken(self):
        # stamped at the overflow tick's GitHub read, before its moves and the later repos' ticks: 75 s is this minute's
        calls = self.live_reads()
        self.shared(age=75)
        self.assertEqual((b.reading_now(self.cfg, SimpleNamespace(reading=None))[1], calls), (None, []))

    def test_a_describe_refused_by_the_token_cache_is_asked_again_once(self):
        said = []
        def cloud(vm, verb):
            said.append(verb[-1])
            if len(said) == 1:
                return 1, "gcloud exit 1: ERROR: gcloud crashed (OperationalError): database is locked"
            return 0, json.dumps({"status": "RUNNING"})
        with patch.object(b, "gcloud", cloud):
            self.assertEqual(REAL_DESCRIBE(self.cfg["vms"][0])[0]["status"], "RUNNING")
            self.assertEqual(said, ["describe", "describe"])
            said[:] = ["x"]   # any other failure is no retry
            with patch.object(b, "gcloud", lambda vm, verb: (said.append(1), (1, "gcloud exit 1: not found"))[1]):
                self.assertIsNone(REAL_DESCRIBE(self.cfg["vms"][0])[0])
            self.assertEqual(len(said), 2)
        # gcloud's own ERROR line, never the feedback advice a crash ends on
        crash = "ERROR: gcloud crashed (OperationalError): database is locked\n\nIf you would like to report this " \
                "issue, please run the following command:\n  gcloud feedback\n"
        with patch.object(b.shutil, "which", lambda _: "/bin/gcloud"), patch.object(
                b.subprocess, "run", lambda cmd, **kw: SimpleNamespace(returncode=1, stdout="", stderr=crash)):
            self.assertIn("database is locked", REAL_GCLOUD(self.cfg["vms"][0], b.GCLOUD_VERBS[0])[1])

    def test_the_describes_run_in_one_wave(self):
        seen = []
        class Pool(b.ThreadPoolExecutor):
            def __init__(self, max_workers):
                seen.append(max_workers)
                super().__init__(max_workers=max_workers)
        cfg = {"vms": [dict(self.cfg["vms"][0], name="n%d" % i) for i in range(14)]}
        with patch.object(b, "ThreadPoolExecutor", Pool), patch.object(b.shutil, "which", lambda _: "/bin/gcloud"), \
                patch.object(b, "describe", lambda vm: ({"status": "TERMINATED"}, None)):
            self.assertEqual(REAL_STATUSES(cfg, SimpleNamespace(status=None))[1], [])
        self.assertEqual(seen, [14])

    def test_a_dead_vm_whose_stop_did_not_take_is_stopped_again_never_kept_awake(self):
        # the landing review's third round (2026-12-15): back as a drain past GAP, a queue undrained it, and it billed
        # serving nothing with no check left to stop it
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        self.rd["queued"] = 1
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "requests": {"large": self.clock - 3600}, "rule": {"last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        self.bad = True   # every gcloud call fails: the dead VM's stop does not take
        for _ in range(5):
            self.tick()
        self.assertGreaterEqual(self.moves.count(("stop", "large")), 2)
        rows = [json.loads(l) for l in (self.root / "burst-log.jsonl").read_text().splitlines()]
        self.assertEqual([r for r in rows if r["verb"] == "awake" and r["word"] == "large"], [])
        self.assertIn("large", self.state()["dead"])
        self.bad = False
        for _ in range(5):   # the stop is issued again once its last one is past GAP, takes, and reads asleep
            self.tick()
        self.assertEqual(self.sts["large"]["status"], "TERMINATED")
        self.assertNotIn("large", self.state().get("dead", {}))

    def test_a_pending_ssh_address_is_said_after_fifteen_minutes(self):
        # the landing review's third round (2026-12-15): the roster reads such a VM asleep, its drain included, so no
        # unit of it is read; only rc 3 said so
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(online=4, serving=4, units_up=4)   # its drain holds: the VM stays up
        def refused(vm, ip):
            raise ValueError("ssh alias has no pinned HostKeyAlias")
        with patch.object(live, "aliases", refused):
            for _ in range(15):
                self.assertEqual(self.tick(), 3)
            self.assertEqual(self.titles("ssh address pending"), [])
            for _ in range(3):
                self.tick()
        self.assertEqual(self.titles("ssh address pending"), ["CI burst: ssh address pending: large"])
        self.assertIn("pinned HostKeyAlias", self.issues[-1][1])
        self.tick()
        self.assertNotIn("ssh address pending: large", self.state()["alarms"])
        self.assertNotIn("large", self.state().get("address_since", {}))

    def test_a_stuck_drain_alarms_again_after_the_vm_slept(self):
        # the landing review's third round (2026-12-15): a stop on GitHub's word alone left its key sent for good,
        # and every later stuck drain of the VM was dropped unfiled
        self.cfg["bars"]["drain_max_min"] = 50
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(units_up=1)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 3600}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        self.tick()
        self.assertEqual(self.moves, [("stop", "large")])
        self.assertIn("drain stuck: large", self.state()["alarms"])
        self.tick()   # it reads asleep: the trouble is over
        self.assertNotIn("drain stuck: large", self.state()["alarms"])
        # days later: a drain held past the bar by an online idle runner files again
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["vm_runners"]["large"].update(online=4, serving=4, units_up=4)
        state = self.state()
        state["rule"].update(draining={"large": self.clock - 3600}, last_tick=self.clock - 60)
        state["rule"]["expected_stops"], state["rule"]["stop_at"] = [], {}
        live.save(b.state_file(False), state)
        self.tick()
        self.assertEqual(self.titles("drain stuck"), ["CI burst: drain stuck: large"] * 2)
        self.assertIn("kept up", self.issues[-1][1])
        self.tick()   # held, still up: the key stays, no second issue for the same drain
        self.assertEqual(len(self.titles("drain stuck")), 2)

    def test_a_failed_move_outranks_the_deadline_hold(self):
        # the landing review's third round (2026-12-15): rc 1 then a hold returned 3, which ops reads as a clean pass
        for n in ("large", "t2d"):
            self.sts[n] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large", "t2d"]},
                  "rule": {"draining": {"large": self.clock - 120, "t2d": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8", "t2d": "192.0.2.8"}})
        def slow_failure(vm, verb):
            self.moves.append((verb[-1], vm["name"]))
            self.clock += live.DEADLINE + 1
            return 1, "gcloud exit 1: ERROR: backend error"
        with patch.object(b, "gcloud", slow_failure):
            self.assertEqual(self.tick(), 1)
        self.assertEqual(self.moves, [("stop", "large")])

    def test_unread_config_alarms_while_disarmed_too(self):
        # the landing review's third round (2026-12-15): wharf reads the burst hosts from the file for every repo
        with patch.object(b, "load_config", lambda a: (None, Path("cfg"), "unread: Expecting value")), \
                patch.object(live, "armed", lambda c: False):
            for _ in range(20):
                self.assertEqual(self.tick(), 2)
        self.assertEqual(len(self.titles("unread burst config")), 1)
        self.assertIn("burst is not armed", self.issues[-1][1])

    def test_plan_screens_a_state_whose_bill_is_no_object(self):
        live.save(b.state_file(False), {"bill": [1]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = b.cmd_plan(SimpleNamespace(json=True, config=None, status=None, reading=None))
        self.assertEqual(code, 3)
        self.assertTrue(any("does not read" in w for w in json.loads(out.getvalue().strip().splitlines()[-1])["unread"]))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)

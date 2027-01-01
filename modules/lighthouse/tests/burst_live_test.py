"""Live burst cases, called by burst.sh with its scratch HOME/config. No cloud, network or standing job."""
import contextlib
import copy
import fcntl
import io
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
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
import runner_claim  # noqa: E402
b = common.load_source("burst_cli_live", B)
ops = common.load_source("ops_cli_burst", B.with_name("ops"))
live, rule, nodes = b.live, b.rule, b.nodes
import burst_limits  # noqa: E402
HOST_REFUSAL, REAL_ARMED = live.host_refusal, live.armed   # setUp patches them
REAL_ALIASES, REAL_GCLOUD, REAL_DESCRIBE = live.aliases, b.gcloud, b.describe
REAL_STATUSES = b.statuses_of
REAL_INPUTS, REAL_LOAD = b.inputs, b.load_config
REAL_HOLD, REAL_PRUNE, REAL_RELEASE = nodes.hold_restarts, nodes.prune_images, nodes.release_restarts

NOW = 1800000000.0


def stubbed_inputs(a, ledger=False):
    """The files the tick's one snapshot reads, as they would stand for a case's stubs of load_config and armed."""
    contents, errors, rows = REAL_INPUTS(a, ledger)
    if b.load_config is not REAL_LOAD:
        cfg, _, why = b.load_config(a)
        errors["config"] = why
        contents["config"] = None if cfg is None else json.dumps({
            k: v for k, v in cfg.items() if v is not None or k not in ("runner_labels", "prices_file", "exclude_labels")})
    if live.armed is not REAL_ARMED:
        contents["arm"], errors["arm"] = json.dumps({"armed": live.armed(common), "at": NOW - 60}), None
    return contents, errors, rows


b.inputs = stubbed_inputs


def fresh_tick_clock(case):
    """A patched cmd_tick leaves live.TICK_T0 at the fixed NOW; a later case calling apply_moves or _drain_steps
    directly would read it against the real clock and age out once that passes NOW (traps-suites)."""
    case.addCleanup(setattr, live, "TICK_T0", live.TICK_T0)
    live.TICK_T0 = None


class BurstLive(unittest.TestCase):
    def setUp(self):
        fresh_tick_clock(self)
        self.root = T / self._testMethodName
        self.root.mkdir()
        self.cfg, why = rule.config({"repo": "sample", "month_ceiling_usd": 40, "usual_jobs_per_runner_hour": 10,
            # one start a tick with no wait, gap or fit: these cases judge the moves' machinery, not the sizing
            "bars": {"min_up_min": 0, "boot_s": 300, "max_start": 1, "first_small": 0, "turn": 0, "calloff": True,
                     "window_min": 30, "window_mean": False, "start_wait_s": 0, "start_gap_s": 0, "fit_pct": 0},
            "vms": [{"name": n, "instance": n, "alias": n + "-ci", "runner_prefix": n + "-runner",
                     "gcloud_configuration": "sample", "project": "example-project", "zone": "us-central1-a",
                     "usd_per_hour": price, "runners": 8, "disk_gb": 0, "spot": n.startswith("spot")}
                    for n, price in (("large", 1.18), ("t2d", .34), ("spot-c", .2), ("spot-b", .2), ("spot-a", .2))]})
        assert self.cfg, why
        self.clock = NOW
        self.sts = {v["name"]: {"status": "TERMINATED"} for v in self.cfg["vms"]}
        self.rd = {"at": NOW, "hosted": False, "usual_online": 1, "usual_idle": 0,
                   "off_heavy_on": 1, "off_heavy_busy": 1, "off_light_on": 0, "off_light_busy": 0, "off_tiny_on": 0,
                   "qh": 1000, "ql": 0, "qt": 0, "queued": 1000, "oldest_wait_s": 3600, "gh_remaining": None,
                   "vm_runners": {v["name"]: {"online": 0, "busy": 0, "all_online": 0, "all_busy": 0, "listed": 12,
                                              "units_read": True, "units_up": 0, "unread": False}
                                  for v in self.cfg["vms"]}}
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
            self.rd["vm_runners"][n].update(online=8, all_online=8)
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
        self.rd["qh"] = self.rd["queued"]
        for row in self.rd["vm_runners"].values():
            row["all_online"] = row["online"]
            row["all_busy"] = row["busy"]
        code = live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
        self.clock += 60
        return code

    def test_start_and_stop_order(self):
        for _ in range(5):
            self.tick()
            self.clock += 360
        self.assertEqual(self.moves, [("start", n) for n in ("spot-a", "spot-b", "spot-c", "t2d", "large")])
        self.rd["queued"] = 0
        self.rd["off_heavy_busy"] = 0
        state = self.state()
        state["rule"]["need_hist"] = [[self.clock - m * 60, 0] for m in range(45, 0, -1)]
        live.save(b.state_file(False), state)
        # dearest $/runner-h drains first, ties longest up (oldest)
        for n in ("large", "t2d", "spot-a", "spot-b", "spot-c"):
            self.assertEqual(self.tick(), 0)  # drain
            self.rd["vm_runners"][n].update(online=0, units_up=0)
            self.assertEqual(self.tick(), 0)  # stop
        self.assertEqual([n for verb, n in self.moves if verb == "stop"], ["large", "t2d", "spot-a", "spot-b", "spot-c"])
        self.assertTrue(all(v in {"start", "stop"} for v, n in self.moves))

    def test_a_start_round_follows_the_queue(self):
        self.cfg["bars"].update(max_start=4)
        self.rd["queued"] = 20
        self.tick()
        self.assertEqual(self.moves, [("start", n) for n in ("spot-a", "spot-b", "spot-c")])
        self.assertEqual(sorted(self.state()["requests"]), ["spot-a", "spot-b", "spot-c"])

    def test_each_start_and_stop_is_one_line_with_its_counts(self):
        self.tick()
        self.clock += 360
        self.rd["queued"] = 0
        self.rd["off_heavy_busy"] = 0
        state = self.state()
        state["rule"]["need_hist"] = [[self.clock - 1800, 0], [self.clock - 60, 0]]
        live.save(b.state_file(False), state)
        self.tick()   # spot-a drains
        self.rd["vm_runners"]["spot-a"].update(online=0, units_up=0)
        self.tick()   # and stops
        rows = [json.loads(l) for l in (self.root / "burst-log.jsonl").read_text().splitlines()]
        moves = [(r["verb"], r["word"], r["queued"], r["busy"]) for r in rows if r["verb"] in ("start", "stop")]
        self.assertEqual(moves, [("start", "spot-a", 1000, 0), ("stop", "spot-a", 0, 0)])
        self.assertTrue(all(r["why"] for r in rows))

    def test_a_stop_gce_keeps_refusing_is_alarmed_once_and_settles_when_taken(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 3600, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        self.bad = True
        self.tick()
        self.assertEqual((self.moves, self.titles("stop refused")), ([("stop", "large")], []))
        for _ in range(20):
            self.tick()
        self.assertEqual(self.titles("stop refused"), ["CI burst: stop refused: large"])
        self.assertIn("still up and billed", self.issues[-1][1])
        self.bad = False
        for _ in range(8):
            self.tick()
        self.assertEqual(self.sts["large"]["status"], "TERMINATED")
        self.assertEqual((self.state()["stop_refused"], [k for k in self.state()["alarms"] if "stop refused" in k]), ({}, []))

    def test_a_refused_stop_no_longer_wanted_starts_its_clock_afresh(self):
        state = {"stop_refused": {"large": NOW - 9000, "t2d": NOW - 60, "spot-a": NOW - 60}, "alarms": {live.STOP_REFUSED + "large": NOW}}
        v = rule.Verdict()
        v.state = {"draining": {"t2d": NOW}, "expected_stops": ["spot-a"]}
        up = {n: {"status": "RUNNING"} for n in ("large", "t2d", "spot-a")}
        live.apply_moves(b, self.cfg, None, up, state, v, 0.0, {}, NOW)
        self.assertEqual((sorted(state["stop_refused"]), state["alarms"]), (["spot-a", "t2d"], {}))

    def test_a_held_vm_s_drain_is_never_stepped_while_its_call_off_waits(self):
        cfg = self._held_cfg()
        for budget, want in ((False, []), (True, ["large"])):
            v = rule.Verdict()
            v.state = {"draining": {"large": NOW}, "held": []}
            steps = []
            with patch.object(nodes, "drain_step", lambda vm, *a, **kw: steps.append(vm["name"]) or {
                    "ok": True, "drained": False, "reason": ""}):
                live._drain_steps(cfg, {}, v, set(), True, NOW, budget=budget)
            self.assertEqual(steps, want)

    def _held_cfg(self):
        cfg = copy.deepcopy(self.cfg)
        next(vm for vm in cfg["vms"] if vm["name"] == "large")["held"] = True
        return cfg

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
        self.rd["queued"] = 8
        self.stalled = True
        self.tick()
        for _ in range(4):
            self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])
        self.tick()  # boot_s elapsed; skip the failed Spot for 15 minutes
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
        self.rd["queued"] = 0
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
                self.assertEqual("--async" in args, verb[-1] in ("start", "stop"))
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
        checks = [True, True, False]   # the look before the lock, the reading under it, the recheck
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

    def test_the_desk_s_role_beats_the_ops_host_key(self):
        key = self.root / "cfg/lighthouse"
        key.mkdir(parents=True)
        reg = self.root / "roles.json"
        here = common.host_name()
        # These local registries are fresh, even when the suite's temp root is inside a launcher's Git checkout.
        with patch.object(common, "CONFIG", key.parent), patch.object(common, "_role_stale", return_value=None), \
                patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg)}):
            for hosts, named, runs in (([here], "host-b", True), (["host-b"], here, False),
                                       (["host-b", here], here, False), ([], here, False)):
                reg.write_text(json.dumps({"repos": {}, "roles": {"desk": hosts}}))
                (key / "ops-host").write_text(named + "\n")
                self.assertEqual(HOST_REFUSAL(common) is None, runs, (hosts, named))
            reg.write_text(json.dumps({"repos": {}}))
            self.assertIsNone(HOST_REFUSAL(common))

    def test_an_armed_host_whose_desk_is_closed_says_so_and_moves_nothing(self):
        key = self.root / "cfg/lighthouse"
        key.mkdir(parents=True)
        reg = self.root / "roles.json"
        (key / "ops-host").write_text(common.host_name() + "\n")
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 900}
        a = SimpleNamespace(dry_run=False)
        clean = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_UNATTENDED", "CLAUDECODE")}
        with patch.object(common, "CONFIG", key.parent), patch.dict(os.environ, dict(clean, CLAUDE_REPOS_JSON=str(reg)), clear=True), \
                patch.object(common, "_role_stale", return_value=None), \
                patch.object(live, "host_refusal", HOST_REFUSAL), patch.object(ops, "tokens", lambda: ({}, None)), \
                patch.object(live.subprocess, "run", return_value=SimpleNamespace(returncode=2)) as run:
            reg.write_text("not json")
            for _ in range(15):
                self.assertEqual(self.tick(), 2)
            self.assertEqual(self.alarms, [])
            self.tick()
            self.tick()
            self.assertEqual((len(self.titles(live.DESK_CLOSED)), self.moves), (1, []))
            os.environ["LIGHTHOUSE_DESK"] = "1"
            self.assertEqual((live.ops_tick(ops, a), run.call_count), (2, 1), "ops starts the tick that says it")
            with patch.object(live, "armed", lambda c: False):
                self.assertEqual((live.ops_tick(ops, a), run.call_count), (2, 1), "disarmed: nothing to say")
            os.environ["CLAUDE_UNATTENDED"] = "1"
            self.assertEqual((live.ops_tick(ops, a), run.call_count), (2, 1), "a session starts no tick")
            del os.environ["CLAUDE_UNATTENDED"]
            reg.write_text(json.dumps({"repos": {}, "roles": {"desk": ["host-b"]}}))
            self.assertEqual((live.ops_tick(ops, a), run.call_count, self.tick()), (0, 1, 2), "moved, not closed: it stands down")
            self.assertEqual(len(self.alarms), 1)
            reg.write_text(json.dumps({"repos": {}}))
            self.tick()
            self.assertNotIn("desk_since", json.loads((self.root / "burst-alarms.json").read_text()))

    def test_an_armed_host_turns_itself_off_once_the_desk_left_it(self):
        key = self.root / "cfg/lighthouse"
        key.mkdir(parents=True)
        reg, switch = self.root / "roles.json", key / "burst-arm.json"
        (key / "ops-host").write_text(common.host_name() + "\n")
        off = SimpleNamespace(off=True, check=False)
        with patch.object(common, "CONFIG", key.parent), patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg)}), \
                patch.object(live, "host_refusal", HOST_REFUSAL), patch.object(live, "armed", REAL_ARMED), \
                patch.object(live, "disarm", lambda b: switch.write_text('{"armed": false}') and 0):
            for torn in ("not json", json.dumps({"repos": {}, "roles": {"desk": ["host-b"]}})):
                reg.write_text(torn)
                switch.write_text('{"armed": true}')
                self.assertIsNotNone(HOST_REFUSAL(common))
                self.assertEqual(live.cmd_arm(b, SimpleNamespace(off=False, check=True)), 2, torn)
                self.assertTrue(REAL_ARMED(common))
                self.assertEqual(live.cmd_arm(b, off), 0, torn)
                self.assertFalse(REAL_ARMED(common))
                self.assertEqual(live.cmd_arm(b, off), 2, "off already: another host's switch is not this one's")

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
        self.rd["queued"] = 8
        original = self.cloud
        def dumb(vm, verb):   # the VM boots, its runners never connect
            code = original(vm, verb)
            if vm["name"] == "spot-a":
                self.rd["vm_runners"]["spot-a"].update(online=0, all_online=0)
            return code
        with patch.object(b, "gcloud", dumb):
            for _ in range(12):
                self.tick()
        self.assertEqual(self.moves[:3], [("start", "spot-a"), ("stop", "spot-a"), ("start", "spot-b")])
        self.assertEqual(len(self.titles("start failed: spot-a")), 1)

    def test_unread_or_waking_vm_at_the_grace_keeps_its_request(self):
        self.rd["queued"] = 8
        self.tick()
        self.assertEqual(self.moves, [("start", "spot-a")])
        for status in ("STAGING", None):
            self.sts["spot-a"] = {"status": status} if status else None
            self.rd["vm_runners"]["spot-a"].update(online=0, all_online=0)
            self.clock += 400   # past boot_s, under 3*boot_s
            self.tick()
            self.assertIn("spot-a", self.state()["requests"], status)
        self.assertEqual(self.titles("start failed"), [])
        self.sts["spot-a"] = {"status": "RUNNING", "last_start": self.clock - 900, "ip": "192.0.2.8"}
        self.tick()   # up at last with no runner past 2*boot_s: the dead check still applies
        self.assertIn(("stop", "spot-a"), self.moves)

    def test_a_vm_waking_past_three_graces_stops_and_the_next_tier_starts(self):
        self.rd["queued"] = 8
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
        self.rd["queued"] = 8
        original = self.cloud
        def slow(vm, verb):
            original(vm, verb)
            self.rd["vm_runners"][vm["name"]].update(online=0, all_online=0)   # up, runners never connect
            return (b.TIMED_OUT, "gcloud: timed out") if verb[-1] == "start" else (0, "{}")
        with patch.object(b, "gcloud", slow):
            self.assertEqual(self.tick(), 3)
            self.assertIn("spot-a", self.state()["requests"])
            self.assertEqual(self.titles("start failed"), [])
            for _ in range(11):   # past 2*boot_s: the dead check stops it and the next tier starts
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

    def test_a_start_held_at_the_deadline_clears_boot_clock(self):
        with patch.object(live, "DEADLINE", -1):
            self.assertEqual(self.tick(), 3)
        self.assertEqual(self.moves, [])
        self.assertNotIn("spot-a", self.state()["rule"].get("boot_at", {}))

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
        self.assertNotIn("spot-a", self.state()["rule"].get("boot_at", {}))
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

    def test_a_held_start_clears_boot_clock_and_keepalive_flag(self):
        verdict = SimpleNamespace(state={"boot_at": {"t2d": 10.0}})
        state = {"keeping": ["t2d"], "keepalive_attempt": {"t2d": 9.0}}
        live.unsent(state, verdict, {}, "t2d", 10.0)
        self.assertEqual(verdict.state["boot_at"], {})
        self.assertEqual(state["keeping"], [])
        self.assertEqual(state["keepalive_attempt"], {})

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
        vm = dict(self.cfg["vms"][0], name="added", instance="added", alias="added-ci", ops_alias="added-ops", runner_prefix="added-runner")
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
        self.cfg["bars"]["min_up_min"] = 60
        self.wake()
        self.assertEqual(self.moves, [("start", "large")])
        self.rd["vm_runners"]["large"].update(online=1, all_online=1)
        self.tick()
        self.assertNotIn("large", self.state()["rule"]["draining"])
        self.clock += 300
        self.tick()   # past boot_s with one of eight: said, and drained
        self.assertIn("large", self.state()["rule"]["draining"])
        self.assertEqual(len(self.titles("keep-alive incomplete: large")), 1)

    def test_keepalive_incomplete_waits_for_the_tail(self):
        self.cfg["bars"]["min_up_min"] = 60
        self.wake()
        self.rd["vm_runners"]["large"].update(online=1, all_online=1)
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
        self.cfg["bars"]["min_up_min"] = 60
        self.rd["queued"] = 0
        live.save(b.state_file(False), {"bill": {"at": self.clock},
                                        "last_online": {n: self.clock - 8 * 86400 for n in self.sts}})
        original = self.cloud
        def slow(vm, verb):   # up, its runners not connected yet
            code = original(vm, verb)
            self.rd["vm_runners"][vm["name"]].update(online=0, all_online=0)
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

    def test_open_request_counts_as_booting_slots(self):
        self.rd["queued"] = 6
        self.rd["qh"] = 6
        st = {n: {"status": "TERMINATED"} for n in self.sts}
        v = rule.judge(self.rd, st, self.cfg, 0, {}, NOW, requested=["t2d"])
        self.assertEqual(v.starts, [])
        self.assertIn("1 booting (8 runners)", v.why)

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
        self.assertEqual(rd["vm_runners"]["large"], {"online": 1, "busy": 1, "all_online": 1, "all_busy": 1,
                                                     "listed": 1, "units_read": False, "units_up": 0, "unread": False})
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


    def test_units_held_up_past_drain_max_min_fail_cool_and_file_drain_stuck(self):
        # a drain never kills a job: past drain_max_min with units still up, the drain fails, cools cool_min, and alarms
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
        self.assertEqual(self.moves, [])
        self.assertNotIn("large", self.state()["rule"]["draining"])
        self.assertIn("large", self.state()["rule"]["cool_until"])
        self.assertEqual(self.titles("drain stuck"), ["CI burst: drain stuck: large"])
        self.assertEqual([kw["labels"] for t, kw in self.alarms if "drain stuck" in t], [("bug",)])

    def test_online_idle_past_the_bar_cools_and_lets_next_vm_drain(self):
        self.cfg["bars"]["drain_max_min"] = 50
        for n in ("large", "t2d"):
            self.sts[n] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["off_heavy_busy"] = 0
        self.rd["vm_runners"]["large"].update(online=4, units_up=4)
        self.rd["vm_runners"]["t2d"].update(online=8, units_up=8)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large", "t2d"]},
                  "rule": {"draining": {"large": self.clock - 3600}, "last_tick": self.clock - 60,
                           "need_hist": [[self.clock - 1800, 0], [self.clock - 60, 0]]},
                  "addresses": {"large": "192.0.2.8", "t2d": "192.0.2.8"}})
        self.tick()
        self.assertEqual(self.moves, [])
        self.assertIn("large", self.state()["rule"]["cool_until"])
        self.assertEqual(list(self.state()["rule"]["draining"]), ["t2d"])
        self.assertEqual(self.titles("drain stuck"), ["CI burst: drain stuck: large"])
        self.assertIn("cooled", self.issues[-1][1])

    def test_units_unread_for_an_hour_end_the_drain_at_the_bar(self):
        # the road without runner_labels: nothing else ever stops such a VM, so GitHub's word alone does, past the bar
        self.cfg["bars"]["drain_max_min"] = 50
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(units_read=False, units_up=0)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        for _ in range(47):
            self.tick()
        self.assertEqual(self.moves, [])
        for _ in range(8):
            self.tick()
        self.assertEqual(self.moves, [("stop", "large")])
        self.assertIn("units_read False", self.issues[-1][1])
        self.assertIn("it is stopped", self.issues[-1][1])

    def test_units_unread_with_a_runner_online_or_busy_never_stop(self):
        for row in ({"online": 1, "all_online": 1}, {"busy": 1, "all_busy": 1}, {"listed": 0}):   # none listed: no word
            cfg = dict(self.cfg, bars=dict(self.cfg["bars"], drain_max_min=50))
            vmr = {"large": dict({"listed": 8}, units_read=False, **row) if "listed" not in row else dict(row, units_read=False)}
            got = rule.drained({"large": NOW - 3600}, {"large": "RUNNING"}, vmr, cfg, NOW)
            self.assertEqual(got, ([], ["large"]), row)
        nonadmin = dict(cfg, runner_labels="labels.json")
        self.assertEqual(rule.drained({"large": NOW - 3600}, {"large": "RUNNING"}, {"large": {"units_read": False, "listed": 8}},
                                      nonadmin, NOW), ([], ["large"]), "that road has its own clock")

    def test_a_busy_reread_holds_a_draining_stop(self):
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["off_heavy_busy"] = 0
        self.rd["vm_runners"]["large"].update(online=0, units_up=0, units_read=True)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 120}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        original, count = b.reading_of, [0]
        def reread(cfg, a):
            rd, why = original(cfg, a)
            count[0] += 1
            if count[0] > 1:
                rd["vm_runners"]["large"].update(busy=1, all_busy=1)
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
        self.assertEqual(seen, [("describe", b.DESCRIBE_TIMEOUT), ("get-guest-attributes", b.DESCRIBE_TIMEOUT),
                                ("start", b.GCLOUD_TIMEOUT), ("stop", b.GCLOUD_TIMEOUT)])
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
        self.cfg["bars"]["drain_max_min"] = 50
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["queued"] = 0
        self.rd["vm_runners"]["large"].update(units_up=1)
        live.save(b.state_file(False), {"bill": {"at": self.clock - 60, "running": ["large"]},
                  "rule": {"draining": {"large": self.clock - 3600}, "last_tick": self.clock - 60},
                  "addresses": {"large": "192.0.2.8"}})
        self.tick()
        self.assertEqual(self.moves, [])
        self.assertIn("drain stuck: large", self.state()["alarms"])
        self.sts["large"] = {"status": "TERMINATED", "last_stop": self.clock}
        self.tick()   # it reads asleep: the trouble is over
        self.assertNotIn("drain stuck: large", self.state()["alarms"])
        self.sts["large"] = {"status": "RUNNING", "last_start": self.clock - 7200, "ip": "192.0.2.8"}
        self.rd["vm_runners"]["large"].update(online=4, units_up=4)
        state = self.state()
        state["rule"].update(draining={"large": self.clock - 3600}, last_tick=self.clock - 60)
        state["rule"]["expected_stops"], state["rule"]["stop_at"], state["rule"]["cool_until"] = [], {}, {}
        live.save(b.state_file(False), state)
        self.tick()
        self.assertEqual(self.titles("drain stuck"), ["CI burst: drain stuck: large"] * 2)
        self.assertIn("cooled", self.issues[-1][1])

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


def as_try(fake):
    """An ssh_run stand-in (ok, lines) as ssh_try's (word, lines)."""
    def run(host, script, **kw):
        ok, lines = fake(host, script, **kw)
        return ("ok" if ok else "fail"), lines
    return run


class BurstNodes(unittest.TestCase):
    def setUp(self):
        fresh_tick_clock(self)
        self.root = T / ("nodes_" + self._testMethodName)
        self.root.mkdir()
        self.vm = {"name": "node-7", "instance": "node-7", "alias": "node-7-ci", "ops_alias": "node-7-ops",
                   "runner_prefix": "node-7-runner", "project": "example-p1", "zone": "us-east5-a",
                   "gcloud_configuration": "burst", "disk_gb": 0, "spot": True}
        # no case reaches a real ssh through a tick: the ones about these two call REAL_HOLD and REAL_PRUNE
        for name, value in (("hold_restarts", lambda vm, **kw: (True, "held")), ("release_restarts", lambda vm, **kw: True),
                            ("prune_images", lambda vm, **kw: (True, "stub df"))):
            p = patch.object(nodes, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_pin_node_updates_ssh_config_and_known_hosts(self):
        cfg = self.root / "ssh_config"
        kh = self.root / "known_hosts"
        cfg.write_text("Host node-7-ci\n  HostName 198.51.100.1\n  User ci\n"
                       "Host node-7-ops\n  HostName 198.51.100.1\n  User ops\n"
                       "Host other\n  HostName 198.51.100.9\n")
        cfg.chmod(0o640)
        key = "AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForNodeSevenFixture1234567890"
        def fake_gc(vm, verb, extra=()):
            if verb[-1] == "describe":
                return 0, json.dumps({"status": "RUNNING", "networkInterfaces": [{"accessConfigs": [{"natIP": "198.51.100.7"}]}]})
            if verb[-1] == "get-guest-attributes":
                return 0, key + "\n"
            return 1, "unexpected"
        # --check reports due without writing
        ok, ip, msg, due = nodes.pin_node(self.vm, fake_gc, ssh_config=cfg, known_hosts=kh, check=True)
        self.assertTrue((ok and due and ip == "198.51.100.7"), (ok, ip, msg, due))
        self.assertIn("198.51.100.1", cfg.read_text())
        self.assertFalse(kh.exists())
        # live pin writes both blocks and pins key
        ok, ip, msg, due = nodes.pin_node(self.vm, fake_gc, ssh_config=cfg, known_hosts=kh, check=False)
        self.assertTrue(ok and not due, msg)
        self.assertEqual(cfg.read_text().count("HostName 198.51.100.7"), 2)
        self.assertIn("Host other\n  HostName 198.51.100.9", cfg.read_text())
        self.assertEqual(cfg.stat().st_mode & 0o777, 0o640)
        self.assertIn("198.51.100.7 ssh-ed25519 " + key, kh.read_text())
        # second check reports unchanged & already
        ok, _, msg, due = nodes.pin_node(self.vm, fake_gc, ssh_config=cfg, known_hosts=kh, check=True)
        self.assertTrue(ok and not due, msg)
        # bad guest key refused
        def bad_key(vm, verb, extra=()):
            return (0, "not-an-ed25519-key") if verb[-1] == "get-guest-attributes" else fake_gc(vm, verb, extra)
        ok, _, msg, _ = nodes.pin_node(self.vm, bad_key, ssh_config=cfg, known_hosts=kh)
        self.assertFalse(ok)
        self.assertIn("no ed25519", msg)

    def test_drain_step_never_kills_busy_and_checks_hostname(self):
        # wrong host refuses immediately
        with patch.object(nodes, "ssh_try", lambda host, script, **kw: ("ok", ["node-77.internal"])):
            res = nodes.drain_step(self.vm, set(), True)
            self.assertFalse(res["ok"] or res["drained"])
            self.assertIn("node-77", res["reason"])
        # unreachable SSH never reads drained
        with patch.object(nodes, "ssh_try", lambda host, script, **kw: ("fail", [])):
            res = nodes.drain_step(self.vm, set(), True)
            self.assertFalse(res["ok"] or res["drained"])
        # mixed units: runner-2 busy in GitHub (skipped), runner-3 busy in podman (skipped), runner-4 idle (stopped!)
        units_state = ["ci-runner-node-7-runner-2.service", "ci-runner-node-7-runner-3.service", "ci-runner-node-7-runner-4.service"]
        def fake_ssh(host, script, **kw):
            if script == "hostname":
                return True, ["node-7.us-east5-a.c.example-p1.internal"]
            if "rebuild" in script and "stop" in script:
                return True, []
            if script == nodes.HOLD_RESTARTS:
                return True, ["held"]
            if "list-units" in script:
                return True, list(units_state)
            if "podman exec" in script:   # the check and the stop, one command
                u = script.split("systemctl --user stop ")[1].split()[0]
                if "node-7-runner-3" in script:
                    return True, ["busy"]
                units_state.remove(u)
                return True, ["stopped"]
            return False, []
        with patch.object(nodes, "ssh_try", as_try(fake_ssh)):
            res = nodes.drain_step(self.vm, {"node-7-runner-2"}, True)
            self.assertTrue(res["ok"])
            self.assertFalse(res["drained"])
            self.assertEqual(res["stopped"], ["node-7-runner-4"])
            self.assertEqual(res["units_up"], 2)
            # once both busy jobs finish and units stop, drained=True
            units_state.clear()
            res2 = nodes.drain_step(self.vm, set(), True)
            self.assertTrue(res2["ok"] and res2["drained"])
            # if GitHub busy is stale (busy_fresh=False), NEVER drained even with 0 units
            res3 = nodes.drain_step(self.vm, set(), False)
            self.assertFalse(res3["drained"])

    def test_build_runners_table_without_admin_rights(self):
        labels = {
            "node-7-runner": ["linux-tiny"],
            "node-7-runner-2": ["linux-share", "linux-heavy"],
            "node-8-runner-2": ["linux-share", "linux-heavy"],
            "offgcp-1": ["linux-share", "linux-heavy"],
            "offgcp-2": ["linux-share", "linux-light"],
        }
        vms = [self.vm, dict(self.vm, name="node-8", instance="node-8", alias="node-8-ci", runner_prefix="node-8-runner")]
        units = {"node-7": {"at": NOW - 30, "runners": ["node-7-runner-2"]}}   # node-8 has no fresh unit read
        seen = {"offgcp-1": NOW - 60, "offgcp-2": NOW - 3600}   # offgcp-2 expired (>1800 s)
        runners, unread, next_seen = nodes.build_runners_table(labels, {"node-7-runner-2"}, units, vms, seen, NOW)
        by_name = {r["name"]: r for r in runners}
        self.assertEqual(unread, ["node-8"])
        self.assertNotIn("node-8-runner-2", by_name)   # unread node omitted
        self.assertEqual((by_name["node-7-runner-2"]["status"], by_name["node-7-runner-2"]["busy"]), ("online", True))
        self.assertEqual(by_name["node-7-runner"]["status"], "offline")
        self.assertEqual(by_name["offgcp-1"]["status"], "online")
        self.assertEqual(by_name["offgcp-2"]["status"], "offline")
        self.assertIn("node-7-runner-2", next_seen)

    def test_spot_prices_table_prefers_single_region_sku(self):
        skus = [
            {"description": "Spot Preemptible C4A Arm Instance Core running in Americas",
             "category": {"usageType": "Preemptible"}, "serviceRegions": ["us-east5", "us-central1"],
             "pricingInfo": [{"pricingExpression": {"tieredRates": [{"unitPrice": {"units": "0", "nanos": 9000000}}]}}]},
            {"description": "Spot Preemptible C4A Arm Instance Core running in us-east5",
             "category": {"usageType": "Preemptible"}, "serviceRegions": ["us-east5"],
             "pricingInfo": [{"pricingExpression": {"tieredRates": [{"unitPrice": {"units": "0", "nanos": 6000000}}]}}]},
            {"description": "Spot Preemptible C4A Arm Instance Ram running in us-east5",
             "category": {"usageType": "Preemptible"}, "serviceRegions": ["us-east5"],
             "pricingInfo": [{"pricingExpression": {"tieredRates": [{"unitPrice": {"units": "0", "nanos": 1000000}}]}}]},
        ]
        rows = nodes.spot_prices_table(skus)
        self.assertEqual(len(rows), 1)
        fam, reg, cpu, ram, tot = rows[0]
        self.assertEqual((fam, reg), ("c4a", "us-east5"))
        self.assertAlmostEqual(tot, 0.006 + 4 * 0.001, places=6)

    def test_nonadmin_live_tick_failed_pin_cools_and_unreachable_drain_cools(self):
        labels_file = self.root / "labels.json"
        labels_file.write_text(json.dumps({"node-7-runner-2": ["linux-share", "linux-heavy"]}))
        cfg, why = rule.config({
            "repo": "sample", "github_repo": "o/sample", "month_ceiling_usd": 100,
            "gcloud_configuration": "burst", "runner_labels": str(labels_file),
            "bars": {"min_up_min": 0, "unreach_max_min": 5, "cool_min": 30, "window_min": 30},
            "vms": [dict(self.vm, usd_per_hour=0.1, runners=8)],
        })
        assert cfg, why
        clock = [NOW]
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"}}
        live.save(self.root / "burst.json", {
            "bill": {"at": NOW - 60, "running": ["node-7"]},
            "rule": {"need_hist": [[NOW - 1800, 0], [NOW - 60, 0]]},
            "addresses": {"node-7": "198.51.100.7"},
        })
        moves = []
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "refresh_prices", lambda c: (True, "skip")), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(b, "gcloud", lambda vm, verb, extra=(): (moves.append(verb[-1]), (0, "{}"))[1]), \
                patch.object(live, "session", lambda c: False), patch.object(live, "host_refusal", lambda c: None), \
                patch.object(live, "armed", lambda c: True), patch.object(live.time, "time", lambda: clock[0]), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, False)), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 4000), \
                patch.object(nodes, "read_units", lambda vm: (True, {"node-7-runner-2"})), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (False, None, "no key", False)), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            rc = live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            self.assertEqual(rc, 0)
            st = json.loads((self.root / "burst.json").read_text())
            self.assertNotIn("node-7", st["rule"]["draining"])
            self.assertIn("node-7", st["rule"]["cool_until"])   # failed pin cooled the node!
            self.assertEqual(moves, [])

    SUITE_7 = ["node-7-runner-%d" % i for i in range(1, 9)]

    def _nonadmin_cfg(self, bars=None, ceiling=100, extra_vm=None):
        labels_file = self.root / "labels.json"
        labels_file.write_text(json.dumps(dict({n: ["linux-share", "linux-heavy"] for n in self.SUITE_7},
                                               **{"node-7-runner": ["linux-tiny"]})))
        vm = dict(self.vm, usd_per_hour=0.1, runners=8, **(extra_vm or {}))
        cfg, why = rule.config({
            "repo": "sample", "github_repo": "o/sample", "month_ceiling_usd": ceiling,
            "gcloud_configuration": "burst", "runner_labels": str(labels_file),
            "bars": bars or {"min_up_min": 0, "unreach_max_min": 5, "cool_min": 30},
            "vms": [vm],
        })
        assert cfg, why
        return cfg

    def test_aliases_honors_ops_alias(self):
        ssh_cfg = self.root / "ssh_config"
        ssh_cfg.write_text(
            "Host node-7-ci\n  HostName 198.51.100.1\n  HostKeyAlias node-7-ci\n"
            "Host custom-ops\n  HostName 198.51.100.1\n  HostKeyAlias custom-ops\n")
        vm = dict(self.vm, ops_alias="custom-ops")
        live.aliases(vm, "198.51.100.7", path=ssh_cfg)
        self.assertEqual(ssh_cfg.read_text().count("HostName 198.51.100.7"), 2)

    def test_refresh_prices_vm_gcloud_fallback_and_fetch_spot_prices_safety(self):
        acct = "bot" + "@" + "example.invalid"
        cfg, why = rule.config({
            "repo": "sample", "month_ceiling_usd": 100, "prices_file": str(self.root / "prices.tsv"),
            "vms": [dict(self.vm, gcloud_configuration="vm-cfg", gcloud_account=acct, usd_per_hour=0.1)],
        })
        assert cfg, why
        seen = {}
        def fake_fetch(out_path, gcloud_configuration=None, gcloud_account=None, **kw):
            seen["args"] = (gcloud_configuration, gcloud_account)
            return True, "ok"
        with patch.object(nodes, "fetch_spot_prices", fake_fetch):
            ok, _ = b.refresh_prices(cfg)
            self.assertTrue(ok)
            self.assertEqual(seen["args"], ("vm-cfg", acct))
        urls = []
        class _Resp:
            def __init__(self, body):
                self._b = body
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self):
                return self._b
        pages = [json.dumps({"skus": [], "nextPageToken": "a+b/c="}).encode(), b"[]"]
        def fake_open(req, timeout=30):
            urls.append(req.full_url)
            return _Resp(pages.pop(0))
        tok = lambda *a, **kw: SimpleNamespace(returncode=0, stdout="tok\n", stderr="")
        # A CI runner has no gcloud: the stubbed token call must be reached past the install check.
        which = lambda n: "/usr/bin/" + n
        with patch.object(nodes.shutil, "which", which), patch.object(nodes.subprocess, "run", tok), \
                patch.object(nodes.urllib.request, "urlopen", fake_open):
            ok, why = nodes.fetch_spot_prices(self.root / "p2.tsv", gcloud_configuration="vm-cfg", gcloud_account=acct)
            self.assertFalse(ok)
            self.assertIn("non-object JSON", why)
            self.assertIn("pageToken=a%2Bb%2Fc%3D", urls[1])
        # A truncated catalog page (http.client's IncompleteRead is neither OSError nor ValueError) is a failed
        # fetch, never a traceback out of the tick.
        class _Torn(_Resp):
            def read(self, *a):
                raise http.client.IncompleteRead(b"skus", 5000)
        with patch.object(nodes.shutil, "which", which), patch.object(nodes.subprocess, "run", tok), \
                patch.object(nodes.urllib.request, "urlopen", lambda req, timeout=30: _Torn(b"")):
            ok, why = nodes.fetch_spot_prices(self.root / "p3.tsv")
            self.assertFalse(ok)
            self.assertIn("IncompleteRead", why)

    def test_plan_nonadmin_readonly_and_fixture_ignores_live_ledger(self):
        cfg = self._nonadmin_cfg(ceiling=50)
        pin_checks = []
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"}}
        live.save(self.root / "burst.json", {"rule": {"need_hist": [[NOW - 1800, 0]]}, "units": {}})
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, False)), \
                patch.object(nodes, "read_units", lambda vm: (False, [])), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (pin_checks.append(kw.get("check")), (False, None, "unpinned", True))[1]), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 1200):
            args = SimpleNamespace(config=None, status=None, reading=None, fixture=None, prices=None, json=True)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = b.cmd_plan(args, dry_tick=False)
            self.assertEqual(rc, 0)
            self.assertEqual(pin_checks, [True])
            self.assertEqual(json.loads(buf.getvalue())["reading"]["gh_remaining"], 1200)
        # Fixture ignores both over-ceiling live ledger and torn live ledger
        fx = self.root / "fx"
        fx.mkdir()
        (fx / "vms.tsv").write_text("node-7\tTERMINATED\t0\t8\tc4a\n")
        (fx / "queue.tsv").write_text("600\tself-hosted,Linux,linux-share,linux-heavy\n")
        (fx / "runners.tsv").write_text("")
        (fx / "prices.tsv").write_text("c4a\tus-east5\t0.005\t0.001\t0.009\n")
        (self.root / "burst-ledger.jsonl").write_text(json.dumps({"at": NOW, "usd": 100.0}) + "\n")
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)):
            args = SimpleNamespace(config=None, status=None, reading=None, fixture=str(fx), prices=None, json=True)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = b.cmd_plan(args, dry_tick=True)
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(buf.getvalue())["starts"], ["node-7"])
            (self.root / "burst-ledger.jsonl").write_text("{torn\n")
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = b.cmd_plan(args, dry_tick=True)
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(buf2.getvalue())["starts"], ["node-7"])

    def test_pin_node_requires_both_aliases_and_safe_known_hosts(self):
        ssh_cfg = self.root / "ssh_cfg"
        orig = "Host node-7-ci\n  HostName 198.51.100.1\nhost unrelated\n  HostName 198.51.100.9\n"
        ssh_cfg.write_text(orig)
        ok, ch, msg = nodes._rewrite_ssh_config(ssh_cfg, {"node-7-ci", "node-7-ops"}, "198.51.100.7", check=False)
        self.assertFalse(ok)
        self.assertEqual(ch, 0)
        self.assertIn("missing", msg)
        self.assertEqual(ssh_cfg.read_text(), orig)
        # known_hosts without trailing newline gets separated cleanly; ssh-keygen -R failure fails closed
        kh = self.root / "known_hosts"
        kh.write_text("198.51.100.1 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAOLD")
        with patch.object(nodes.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1, stdout="", stderr="err")):
            ok_kh, _, _ = nodes._pin_known_host(kh, "198.51.100.7", "AAAAC3NzaC1lZDI1NTE5AAAANEW", check=False)
            self.assertFalse(ok_kh)
        with patch.object(nodes.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout="", stderr="")):
            ok_kh, changed, _ = nodes._pin_known_host(kh, "198.51.100.7", "AAAAC3NzaC1lZDI1NTE5AAAANEW", check=False)
            self.assertTrue(ok_kh and changed)
            lines = kh.read_text().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(lines[1].startswith("198.51.100.7 ssh-ed25519 "))

    def test_ssh_run_fail_closed_and_drain_step_aborts_on_ssh_fail(self):
        # Non-zero exit or missing sentinel returns (False, [])
        with patch.object(nodes.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1, stdout="__drain_ok\n", stderr="sudo failed")):
            self.assertEqual(nodes.ssh_run("node-7-ops", "id"), (False, []))
        # drain_step aborts immediately on first SSH probe failure (1 call, not 3)
        probe_calls = []
        units_3 = ["ci-runner-node-7-runner-2.service", "ci-runner-node-7-runner-3.service", "ci-runner-node-7-runner-4.service"]
        def fake_ssh(host, script, **kw):
            if script == "hostname":
                return True, ["node-7.internal"]
            if "rebuild" in script and "stop" in script:
                return True, []
            if script == nodes.HOLD_RESTARTS:
                return True, ["held"]
            if "list-units" in script:
                return True, list(units_3)
            if "podman exec" in script:
                probe_calls.append(script)
                return False, []
            return False, []
        with patch.object(nodes, "ssh_try", as_try(fake_ssh)):
            res = nodes.drain_step(self.vm, set(), True)
            self.assertFalse(res["ok"])
            self.assertEqual(len(probe_calls), 1)
            # An expired deadline stops before probing: partial progress, not unreachable, and no proof of reach
            res_dl = nodes.drain_step(self.vm, set(), True, deadline=time.monotonic() - 1)
            self.assertTrue(res_dl["ok"])
            self.assertFalse(res_dl["drained"])
            self.assertFalse(res_dl["reached"])
            self.assertIn("deadline", res_dl["reason"])

    def test_read_github_queue_timeout_bad_json_and_dedup(self):
        def raise_to(*a, **kw):
            raise subprocess.TimeoutExpired("gh", 60)
        # A CI runner has no gh: the stubbed runs below must be reached past the install check.
        with patch.object(nodes.shutil, "which", lambda n: "/usr/bin/" + n), \
                patch.object(nodes.subprocess, "run", raise_to):
            jobs, busy, err = nodes.read_github_queue("o/sample")[:3]
            self.assertIsNone(jobs)
            self.assertIn("timed out", err)
        with patch.object(nodes.shutil, "which", lambda n: "/usr/bin/" + n), \
                patch.object(nodes.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout="[]", stderr="")):
            jobs, busy, err = nodes.read_github_queue("o/sample")[:3]
            self.assertIsNone(jobs)
            self.assertIn("unexpected JSON shape", err)
        # Same run transitioning queued -> in_progress is deduplicated
        def fake_gh(cmd, **kw):
            ep = next((x for x in cmd if "repos/" in x), "")
            if "runs?status=" in ep:
                return SimpleNamespace(returncode=0, stdout=json.dumps({"workflow_runs": [{"id": 42}]}), stderr="")
            if "runs/42/jobs" in ep:
                return SimpleNamespace(returncode=0, stdout=json.dumps({"jobs": [
                    {"id": 101, "status": "queued", "created_at": "2026-12-16T00:00:00Z", "labels": ["linux-share"]}
                ]}), stderr="")
            return SimpleNamespace(returncode=1, stdout="", stderr="bad")
        with patch.object(nodes.shutil, "which", lambda n: "/usr/bin/" + n), \
                patch.object(nodes.subprocess, "run", fake_gh):
            jobs, busy, err = nodes.read_github_queue("o/sample")[:3]
            self.assertIsNone(err)
            self.assertEqual(len(jobs), 1)

    def test_calloff_guard_matches_a_gce_fqdn(self):
        seen = {}
        def cap(host, script, **kw):
            seen["s"] = script
            return False, []
        with patch.object(nodes, "ssh_run", cap):
            nodes.calloff_node(self.vm, 8)
        guard = seen["s"].split("systemctl", 1)[0]
        self.assertIn('"${h%%.*}" = node-7 ]', guard)
        scratch = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, scratch)
        for hn, want in (("node-7.us-east5-a.c.example-p1.internal", "match"), ("node-8.us-east5-a.c.x.internal", "host")):
            r = subprocess.run(["sh", "-c", "hostname() { echo %s; }; %s echo match" % (hn, guard)],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10,
                               env=dict(os.environ, XDG_RUNTIME_DIR=scratch))   # the prefix holds a real rm
            self.assertIn(want, r.stdout, (hn, r.stdout, r.stderr))

    def test_stop_reread_unread_keeps_a_dead_vm_draining(self):
        cfg = self._nonadmin_cfg()
        by = {vm["name"]: vm for vm in cfg["vms"]}
        for dead in ([], ["node-7"]):
            v = rule.Verdict()
            v.state = {"draining": {}, "expected_stops": ["node-7"], "stop_at": {"node-7": NOW}}
            state = {"dead": {"node-7": NOW - 60}} if dead else {}
            _, ok = live._stop_reread(b, cfg, None, "node-7", by, v, state, {}, dead, NOW,
                                      [(None, "gh api runs: timeout")])
            self.assertFalse(ok)
            self.assertIn("node-7", v.state["draining"], "dead=%s" % dead)
            self.assertEqual(v.state["expected_stops"], [])

    def test_repin_of_failed_ssh_reads_stops_past_its_budget(self):
        cfg = self._nonadmin_cfg()
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"}}
        pins = []
        old = live.TICK_T0
        live.TICK_T0 = time.time() - live.REPIN_BY - 1
        try:
            with patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, False)), \
                    patch.object(nodes, "read_units", lambda vm: (False, [])), \
                    patch.object(nodes, "pin_node", lambda vm, gc, **kw: (pins.append(vm["name"]), (True, "198.51.100.7", "ok", False))[1]), \
                    patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 5000), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                live._read_nonadmin(b, cfg, sts, {})
        finally:
            live.TICK_T0 = old
        self.assertEqual(pins, [])
        self.assertIn("re-pin budget", err.getvalue())

    def test_dry_tick_keeps_the_runners_seen_memory(self):
        cfg = self._nonadmin_cfg()
        (self.root / "labels.json").write_text(json.dumps({
            "node-7-runner-2": ["linux-share", "linux-heavy"], "off-1": ["linux-share", "linux-heavy"]}))
        sts = {"node-7": {"status": "TERMINATED"}}
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], {"off-1"}, None, False)), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 5000):
            args = SimpleNamespace(config=None, status=None, reading=None, fixture=None, prices=None, json=True)
            with contextlib.redirect_stdout(io.StringIO()):
                b.cmd_plan(args, dry_tick=True)
        dry = json.loads((self.root / "burst-dry.json").read_text())
        self.assertIn("off-1", dry.get("seen") or {})

    def test_prices_not_utf8_read_as_none(self):
        p = self.root / "prices.tsv"
        p.write_bytes(b"c4a\tus-east5\t0.005\t0.001\t0.009\n\xff\xfe\n")
        self.assertEqual(nodes.load_prices(p), {})

    def test_fixture_old_drain_pid_mtime_keeps_draining(self):
        fx = self.root / "fx_old"
        (fx / "state").mkdir(parents=True)
        pid_file = fx / "state/drain-node-7.pid"
        pid_file.write_text("99999\nfixture\n")
        os.utime(pid_file, (NOW - 6000, NOW - 6000))
        cfg = self._nonadmin_cfg()
        seed, _, _ = nodes._load_fixture_state(fx / "state", cfg, NOW)
        self.assertEqual(seed["draining"]["node-7"], NOW)

    def test_nonadmin_stale_units_and_unread_overdue(self):
        cfg = self._nonadmin_cfg()
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"}}
        # (1) Draining VM with cached empty units + failing SSH must NOT stop
        live.save(self.root / "burst.json", {
            "bill": {"at": NOW - 60, "running": ["node-7"]},
            "rule": {"draining": {"node-7": NOW - 120}, "need_hist": [[NOW - 1800, 0], [NOW - 60, 0]]},
            "units": {"node-7": {"at": NOW - 300, "runners": []}},
            "addresses": {"node-7": "198.51.100.7"},
        })
        moves = []
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "refresh_prices", lambda c: (True, "skip")), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(b, "gcloud", lambda vm, verb, extra=(): (moves.append(verb[-1]), (0, "{}"))[1]), \
                patch.object(live, "session", lambda c: False), patch.object(live, "host_refusal", lambda c: None), \
                patch.object(live, "armed", lambda c: True), patch.object(live.time, "time", lambda: NOW), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, False)), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 4000), \
                patch.object(nodes, "read_units", lambda vm: (False, [])), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (False, None, "unreachable", False)), \
                patch.object(nodes, "drain_step", lambda vm, bs, bf, **kw: {"ok": False, "drained": False, "reason": "unreachable"}), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            self.assertEqual(moves, [])
            # (2) Restarted VM with pre-request cached units + failing SSH keeps requests; unread VM is not marked dead
            live.save(self.root / "burst.json", {
                "bill": {"at": NOW - 60, "running": ["node-7"]},
                "rule": {}, "requests": {"node-7": NOW - 700},
                "units": {"node-7": {"at": NOW - 800, "runners": ["node-7-runner-2"]}},
                "addresses": {"node-7": "198.51.100.7"},
            })
            os.environ["LIGHTHOUSE_DESK"] = "1"
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            st = json.loads((self.root / "burst.json").read_text())
            self.assertIn("node-7", st["requests"])
            self.assertEqual(moves, [])

    def test_nonadmin_drain_complete_reread_rollback_and_stop(self):
        cfg = self._nonadmin_cfg()
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"}}
        live.save(self.root / "burst.json", {
            "bill": {"at": NOW - 60, "running": ["node-7"]},
            "rule": {"draining": {"node-7": NOW - 120}, "need_hist": [[NOW - 1800, 0], [NOW - 60, 0]]},
            "drain_unreach_since": {"node-7": NOW - 60, "stale-vm": NOW - 3600},
            "addresses": {"node-7": "198.51.100.7"},
        })
        moves, q_calls = [], [0]
        def fake_queue(r, auth=None, cap=None):
            q_calls[0] += 1
            # First call (tick 1 read): idle; second call (tick 1 stop reread): busy -> rollback!
            # Third & fourth calls (tick 2 read & stop reread): idle -> stop!
            return ([], {"node-7-runner-2"} if q_calls[0] == 2 else set(), None, False)
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "refresh_prices", lambda c: (True, "skip")), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(b, "gcloud", lambda vm, verb, extra=(): (moves.append(verb[-1]), (0, "{}"))[1]), \
                patch.object(live, "session", lambda c: False), patch.object(live, "host_refusal", lambda c: None), \
                patch.object(live, "armed", lambda c: True), patch.object(live.time, "time", lambda: NOW), \
                patch.object(nodes, "read_github_queue", fake_queue), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 4000), \
                patch.object(nodes, "read_units", lambda vm: (True, {"node-7-runner-2"})), \
                patch.object(nodes, "drain_step", lambda vm, bs, bf, **kw: {"ok": True, "drained": True, "stopped": ["node-7-runner-2"], "units_up": 0, "reason": "drained"}), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            st1 = json.loads((self.root / "burst.json").read_text())
            self.assertEqual(moves, [])
            self.assertEqual(st1["rule"]["expected_stops"], [])
            self.assertEqual(st1["rule"]["draining"].get("node-7"), NOW - 120)
            self.assertEqual(st1["drain_unreach_since"], {})
            os.environ["LIGHTHOUSE_DESK"] = "1"
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            st2 = json.loads((self.root / "burst.json").read_text())
            self.assertEqual(moves, ["stop"])
            self.assertNotIn("node-7", st2.get("units", {}))

    def test_nonadmin_unreachable_drain_cools_and_budget_drain_runs_ssh(self):
        cfg = self._nonadmin_cfg(ceiling=40, bars={"min_up_min": 0, "unreach_max_min": 5, "cool_min": 30, "drain_tail_min": 60})
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"}}
        # (1) Normal drain unreachable > unreach_max_min -> cools & prunes drain_unreach_since
        live.save(self.root / "burst.json", {
            "bill": {"at": NOW - 60, "running": ["node-7"]},
            "rule": {"draining": {"node-7": NOW - 600}, "need_hist": [[NOW - 1800, 0], [NOW - 60, 0]]},
            "drain_unreach_since": {"node-7": NOW - 400},
            "addresses": {"node-7": "198.51.100.7"},
        })
        step_calls = []
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "refresh_prices", lambda c: (True, "skip")), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(live, "session", lambda c: False), patch.object(live, "host_refusal", lambda c: None), \
                patch.object(live, "armed", lambda c: True), patch.object(live.time, "time", lambda: NOW), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, False)), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 4000), \
                patch.object(nodes, "read_units", lambda vm: (True, {"node-7-runner-2"})), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (True, "198.51.100.7", "ok", False)), \
                patch.object(nodes, "drain_step", lambda vm, bs, bf, **kw: (step_calls.append(vm["name"]), {"ok": False, "drained": False, "reason": "ssh timeout"})[1]), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            st1 = json.loads((self.root / "burst.json").read_text())
            self.assertIn("node-7", st1["rule"]["cool_until"])
            self.assertNotIn("node-7", st1["rule"]["draining"])
            self.assertEqual(st1["drain_unreach_since"], {})
            # (2) Budget drain runs drain_step and NEVER cools on transient SSH failure
            (self.root / "burst-ledger.jsonl").write_text(json.dumps({"at": NOW - 60, "usd": 39.95}) + "\n")
            live.save(self.root / "burst.json", {
                "bill": {"at": NOW - 60, "running": ["node-7"]},
                "rule": {}, "addresses": {"node-7": "198.51.100.7"},
            })
            step_calls.clear()
            os.environ["LIGHTHOUSE_DESK"] = "1"
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            st2 = json.loads((self.root / "burst.json").read_text())
            self.assertEqual(step_calls, ["node-7"])
            self.assertIn("node-7", st2["rule"]["draining"])
            self.assertNotIn("node-7", st2["rule"].get("cool_until", {}))

    def test_nonadmin_failed_calloff_and_refresh_prices_order_and_keepalive(self):
        cfg = self._nonadmin_cfg(bars={"min_up_min": 0, "calloff": True, "unreach_max_min": 5, "cool_min": 30})
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"}}
        # Failed pin on calloff restores prior draining timestamp, clears boot_at/minup_at, skips drain_step
        live.save(self.root / "burst.json", {
            "bill": {"at": NOW - 60, "running": ["node-7"]},
            "rule": {"draining": {"node-7": NOW - 500}},
            "drain_unreach_since": {"node-7": NOW - 3600},
            "addresses": {"node-7": "198.51.100.7"},
        })
        events, clock = [], [NOW]
        q_job = [{"id": 1, "status": "queued", "created_at": "2020-01-01T00:00:00Z", "labels": ["self-hosted", "Linux", "linux-share", "linux-heavy"]}]
        def slow_refresh(c):
            events.append("refresh_prices")
            clock[0] += 95
            return True, "ok"
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "refresh_prices", slow_refresh), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(live, "session", lambda c: False), patch.object(live, "host_refusal", lambda c: None), \
                patch.object(live, "armed", lambda c: True), patch.object(live.time, "time", lambda: clock[0]), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (events.append("queue") or q_job, set(), None, False)), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 4000), \
                patch.object(nodes, "read_units", lambda vm: (True, {"node-7-runner-2"})), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (False, None, "no key", False)), \
                patch.object(nodes, "drain_step", lambda *a, **kw: events.append("drain_step") or {"ok": False, "drained": False, "reason": "x"}), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            rc = live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            self.assertEqual(rc, 0)
            st = json.loads((self.root / "burst.json").read_text())
            self.assertEqual(st["rule"]["draining"].get("node-7"), NOW - 500)
            self.assertNotIn("node-7", st["rule"].get("boot_at", {}))
            self.assertNotIn("node-7", st["rule"].get("minup_at", {}))
            self.assertNotIn("drain_step", events)
            self.assertEqual(events, ["queue", "refresh_prices"])
        # keepalive skips held, retired and over-quota VMs
        ka_cfg, _ = rule.config({
            "repo": "sample", "month_ceiling_usd": 100, "gcloud_configuration": "burst",
            "quotas": {"region_vcpu": 8},
            "vms": [
                dict(self.vm, name="held-vm", instance="held-vm", alias="held-ci", ops_alias="held-ops", runner_prefix="held-r", usd_per_hour=0.1, runners=8, held=True),
                dict(self.vm, name="ret-vm", instance="ret-vm", alias="ret-ci", ops_alias="ret-ops", runner_prefix="ret-r", usd_per_hour=0.1, runners=8, retired=True),
                dict(self.vm, name="big-vm", instance="big-vm", alias="big-ci", ops_alias="big-ops", runner_prefix="big-r", usd_per_hour=0.1, runners=16),
            ],
        })
        ka_sts = {v["name"]: {"status": "TERMINATED"} for v in ka_cfg["vms"]}
        ka_rd = {"queued": 0, "vm_runners": {v["name"]: {"listed": 8, "online": 0, "all_online": 0} for v in ka_cfg["vms"]}}
        ka_state = {"last_online": {v["name"]: NOW - 8 * 86400 for v in ka_cfg["vms"]}, "requests": {}}
        v = rule.Verdict()
        v.state = {"failed_until": {}, "draining": {}, "held": [], "retired": []}
        live.keepalive(b, ka_cfg, ka_sts, ka_rd, ka_state, v, 0.0, NOW)
        self.assertEqual(v.starts, [])


    def test_runner_labels_of_a_wrong_shape_read_unread(self):
        cfg = self._nonadmin_cfg()
        sts = {"node-7": {"status": "TERMINATED"}}
        for bad in (None, 5, "linux-share", [""], [3]):
            Path(cfg["runner_labels"]).write_text(json.dumps({"node-7-runner-2": bad}))
            with patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, False)):
                got = live._read_nonadmin_io(b, cfg, sts, {})
            self.assertIsNone(got[0], bad)
            self.assertIn("list of label strings", got[3], bad)

    def test_pin_node_reads_a_looped_ssh_config_as_unpinned(self):
        (self.root / "a").symlink_to(self.root / "b")
        (self.root / "b").symlink_to(self.root / "a")
        key = "AAAAC3NzaC1lZDI1NTE5AAAAITestKeyForNodeSevenFixture1234567890"

        def gc(vm, verb, extra=()):
            if verb[-1] == "describe":
                return 0, json.dumps({"status": "RUNNING", "networkInterfaces": [{"accessConfigs": [{"natIP": "198.51.100.7"}]}]})
            return 0, key + "\n"
        ok, _, msg, _ = nodes.pin_node(self.vm, gc, ssh_config=self.root / "a", known_hosts=self.root / "kh")
        self.assertFalse(ok)
        self.assertIn("ssh config unreadable", msg)

    def test_drain_step_deadline_cut_is_partial_progress(self):
        calls = []

        def slow(host, script, **kw):
            calls.append(kw.get("timeout"))
            return "timeout", []
        with patch.object(nodes, "ssh_try", slow):
            res = nodes.drain_step(self.vm, set(), True, timeout=25, deadline=time.monotonic() + 10)
            self.assertEqual((res["ok"], res["drained"], calls[0] <= 10, res["reached"]), (True, False, True, False),
                             res)
            self.assertIn("deadline", res["reason"])
            calls.clear()
            res = nodes.drain_step(self.vm, set(), True, timeout=25, deadline=time.monotonic() + 1)
            self.assertEqual((res["ok"], calls), (True, []), "no ssh call starts under DRAIN_CALL_MIN_S")
            res = nodes.drain_step(self.vm, set(), True, timeout=25, deadline=time.monotonic() + 600)
            self.assertFalse(res["ok"], "a call that ran its whole timeout is an unreachable node")

    def test_drain_step_a_failed_unit_stop_is_no_ssh_failure(self):
        units = ["ci-runner-node-7-runner-4.service"]

        def fake(host, script, **kw):
            if script == "hostname":
                return "ok", ["node-7.internal"]
            if script == nodes.HOLD_RESTARTS:
                return "ok", ["held"]
            if "list-units" in script:
                return "ok", list(units)
            if "podman exec" in script:
                self.assertTrue(script.endswith("; true"), script)
                return "ok", []   # idle, and its stop exited non-zero: nothing said
            return "ok", []
        with patch.object(nodes, "ssh_try", fake):
            res = nodes.drain_step(self.vm, set(), True)
        self.assertEqual((res["ok"], res["units_up"], res["stopped"]), (True, 1, []), res)

    def test_nonadmin_starts_go_out_before_the_drain_steps(self):
        labels_file = self.root / "labels.json"
        labels_file.write_text(json.dumps({"node-7-runner-2": ["linux-share", "linux-heavy"],
                                           "node-8-runner-2": ["linux-share", "linux-heavy"]}))
        vm7 = dict(self.vm, usd_per_hour=0.1, runners=8)
        vm8 = dict(self.vm, name="node-8", instance="node-8", alias="node-8-ci", ops_alias="node-8-ops",
                   runner_prefix="node-8-runner", usd_per_hour=0.1, runners=8)
        cfg, why = rule.config({
            "repo": "sample", "github_repo": "o/sample", "month_ceiling_usd": 100,
            "gcloud_configuration": "burst", "runner_labels": str(labels_file),
            "bars": {"min_up_min": 0, "unreach_max_min": 5, "cool_min": 30, "calloff": False}, "vms": [vm7, vm8],
        })
        assert cfg, why
        sts = {"node-7": {"status": "RUNNING", "last_start": NOW - 3600, "ip": "198.51.100.7"},
               "node-8": {"status": "TERMINATED"}}
        live.save(self.root / "burst.json", {
            "bill": {"at": NOW - 60, "running": ["node-7"]},
            "rule": {"draining": {"node-7": NOW - 300}},
            "addresses": {"node-7": "198.51.100.7"},
        })
        events = []
        q_job = [{"id": i, "status": "queued", "created_at": "2020-01-01T00:00:00Z",
                  "labels": ["self-hosted", "Linux", "linux-share", "linux-heavy"]} for i in range(4)]

        def gcloud(vm, verb, extra=()):
            events.append(verb[-1] + " " + vm["name"])
            return 0, ""
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "refresh_prices", lambda c: (True, "skip")), \
                patch.object(b, "prices_of", lambda c, a=None: {}), \
                patch.object(b, "gcloud", gcloud), \
                patch.object(b, "describe", lambda vm: ({"status": "PROVISIONING"}, None)), \
                patch.object(live, "session", lambda c: False), patch.object(live, "host_refusal", lambda c: None), \
                patch.object(live, "armed", lambda c: True), patch.object(live.time, "time", lambda: NOW), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (q_job, set(), None, False)), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 4000), \
                patch.object(nodes, "read_units", lambda vm: (True, {"node-7-runner-2"} if vm["name"] == "node-7" else set())), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (True, "198.51.100.7", "ok", False)), \
                patch.object(nodes, "drain_step", lambda vm, *a, **kw: events.append("drain_step " + vm["name"]) or
                             {"ok": True, "drained": False, "stopped": [], "units_up": 2, "reason": "2 units up"}), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
        self.assertIn("start node-8", events)
        self.assertIn("drain_step node-7", events)
        self.assertLess(events.index("start node-8"), events.index("drain_step node-7"), events)

    def _step_verdict(self, draining):
        v = rule.Verdict()
        v.state = {"draining": dict(draining), "expected_stops": [], "stop_at": {}}
        return v

    def test_drain_step_cut_before_any_answer_keeps_the_unreach_clock(self):
        cfg = self._nonadmin_cfg(bars={"min_up_min": 0, "unreach_max_min": 5, "cool_min": 30})

        def answered_after_hostname(host, script, **kw):
            return ("ok", ["node-7.internal"]) if script == "hostname" else ("timeout", [])
        for step, kept in (({"ok": True, "drained": False, "stopped": [], "units_up": None,
                             "reason": "drain step deadline reached", "reached": False}, True),
                           ({"ok": True, "drained": False, "stopped": [], "units_up": None,
                             "reason": "drain step deadline reached", "reached": True}, False)):
            state = {"drain_unreach_since": {"node-7": NOW - 400}}
            v = self._step_verdict({"node-7": NOW - 600})
            with patch.object(nodes, "drain_step", lambda vm, *a, **kw: dict(step)):
                live._drain_steps(cfg, state, v, set(), True, NOW)
            self.assertEqual(("node-7" in state["drain_unreach_since"], "node-7" in v.state["draining"]),
                             (kept, True), step)
        # drain_step's own side: a cut call after hostname answered reads reached
        with patch.object(nodes, "ssh_try", answered_after_hostname):
            res = nodes.drain_step(self.vm, set(), True, timeout=25, deadline=time.monotonic() + 10)
        self.assertEqual((res["ok"], res["reached"]), (True, True), res)

    def test_drain_steps_order_a_node_with_a_running_unreach_clock_first(self):
        labels_file = self.root / "labels.json"
        labels_file.write_text(json.dumps({"node-7-runner-2": ["linux-share", "linux-heavy"]}))
        vm8 = dict(self.vm, name="node-8", instance="node-8", alias="node-8-ci", ops_alias="node-8-ops",
                   runner_prefix="node-8-runner", usd_per_hour=0.1, runners=8)
        cfg, why = rule.config({
            "repo": "sample", "github_repo": "o/sample", "month_ceiling_usd": 100,
            "gcloud_configuration": "burst", "runner_labels": str(labels_file),
            "vms": [dict(self.vm, usd_per_hour=0.1, runners=8), vm8],
        })
        assert cfg, why
        names = ["node-7", "node-8"]
        seen = []
        state = {"drain_unreach_since": {names[1]: NOW - 60}}
        v = self._step_verdict({names[0]: NOW - 600, names[1]: NOW - 600})
        with patch.object(nodes, "drain_step", lambda vm, *a, **kw: seen.append(vm["name"]) or
                          {"ok": True, "drained": False, "stopped": [], "units_up": 1, "reason": "1 units up"}):
            live._drain_steps(cfg, state, v, set(), True, NOW)
        self.assertEqual(seen, [names[1], names[0]])

    def test_a_vetoed_stop_stays_draining_through_the_tail(self):
        cfg = self._nonadmin_cfg()
        v = self._step_verdict({})
        v.stops = ["node-7"]
        state = {"requests": {}}
        b_stub = SimpleNamespace(state_file=lambda x: self.root / "burst.json", READ_TOKEN=None)
        with patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (None, None, "gh unreachable", False)), \
                patch.object(live, "record", lambda *a, **kw: None):
            live.apply_moves(b_stub, cfg, None, {}, state, v, 0.0, {"draining": {"node-7": NOW - 600}}, NOW)
        self.assertEqual((v.vetoed, "node-7" in v.state["draining"]), ({"node-7"}, True))
        with patch.object(nodes, "drain_step", lambda vm, *a, **kw: self.fail("a vetoed stop takes no drain step")):
            live._drain_steps(cfg, {}, v, set(), True, NOW)
        self.assertIn("node-7", v.state["draining"])

    def test_unpriced_alarm_is_per_vm_and_waits_until_filed(self):
        state = {}
        v = rule.Verdict()
        v.unpriced, v.unpriced_held = ["u1"], ["h1"]
        v.state = {"unpriced_since": {"u1": NOW - 1000, "h1": NOW - 1000}}
        live._unpriced_alarm(state, v, True)
        self.assertIn("its drain did not start", state["alarms_due"][live.UNPRICED_DRAIN + ": u1"])
        v.state["draining"] = {"u1": NOW}
        live._unpriced_alarm(state, v, True)
        due = state["alarms_due"]
        self.assertIn("the ceiling: drained", due[live.UNPRICED_DRAIN + ": u1"])
        self.assertEqual(sorted(due), [live.UNPRICED_DRAIN + ": h1", live.UNPRICED_DRAIN + ": u1"])
        self.assertIn("held, so not drained", due[live.UNPRICED_DRAIN + ": h1"])
        # u1 stopped before its alarm was filed: the alarm still waits
        v2 = rule.Verdict()
        v2.state = {"unpriced_since": {"h1": NOW - 1000}}
        live._unpriced_alarm(state, v2, True)
        self.assertIn(live.UNPRICED_DRAIN + ": u1", state["alarms_due"])
        # once filed, u1's settles while h1's (sent, still unpriced) stands; a second VM files its own
        state["alarms"] = {live.UNPRICED_DRAIN + ": u1": NOW, live.UNPRICED_DRAIN + ": h1": NOW}
        state["alarms_due"] = {}
        v3 = rule.Verdict()
        v3.unpriced = ["u2"]
        v3.state = {"unpriced_since": {"h1": NOW - 1000, "u2": NOW - 1000}}
        live._unpriced_alarm(state, v3, True)
        self.assertEqual((sorted(state["alarms"]), list(state["alarms_due"])),
                         ([live.UNPRICED_DRAIN + ": h1"], [live.UNPRICED_DRAIN + ": u2"]))

    def _two_vm_cfg(self, **top):
        labels_file = self.root / "labels.json"
        labels_file.write_text(json.dumps({"node-7-runner-2": ["linux-share", "linux-heavy"]}))
        vm8 = dict(self.vm, name="node-8", instance="node-8", alias="node-8-ci", ops_alias="node-8-ops",
                   runner_prefix="node-8-runner", usd_per_hour=0.1, runners=8)
        cfg, why = rule.config(dict({
            "repo": "sample", "github_repo": "o/sample", "month_ceiling_usd": 100,
            "gcloud_configuration": "burst", "runner_labels": str(labels_file),
            "vms": [dict(self.vm, usd_per_hour=0.1, runners=8), vm8]}, **top))
        assert cfg, why
        return cfg

    def test_a_tail_stop_never_brings_back_a_vetoed_one(self):
        cfg = self._two_vm_cfg()
        v = self._step_verdict({"node-8": NOW - 600})
        v.stops, v.vetoed = ["node-7"], {"node-7"}
        v.state["draining"]["node-7"] = NOW - 4000
        with patch.object(nodes, "drain_step", lambda vm, *a, **kw: {
                "ok": True, "drained": vm["name"] == "node-8", "stopped": [], "units_up": 0, "reason": "drained"}):
            live._drain_steps(cfg, {}, v, set(), True, NOW)
        self.assertEqual((v.state["expected_stops"], sorted(v.state["stop_at"]), v.state["draining"]),
                         (["node-8"], ["node-8"], {"node-7": NOW - 4000}))

    def test_a_start_whose_units_stay_unread_fails_after_three_boot_graces(self):
        cfg = self._nonadmin_cfg(bars={"min_up_min": 0, "boot_s": 300})
        rd = {"vm_runners": {"node-7": {"online": 0, "all_online": 0, "unread": True}}}
        sts = {"node-7": {"status": "RUNNING"}}
        for age, dead in ((700, []), (900, ["node-7"])):
            state = {"requests": {"node-7": NOW - age}, "rule": {}}
            got = live.overdue(b, cfg, sts, rd, state, NOW, True)
            self.assertEqual(got, dead, age)
            if dead:
                self.assertIn("never read over ssh", state["alarms_due"]["start failed: node-7"])
                self.assertEqual(state["requests"], {})

    def test_the_spot_table_is_fetched_for_a_vm_without_usd_per_hour(self):
        bare = dict(self.vm, machine_type="c4a-standard-8")
        cfg, why = rule.config({"repo": "sample", "month_ceiling_usd": 100, "vms": [bare]})
        assert cfg, why
        self.assertTrue(live._needs_price_table(cfg))
        cfg2, why = rule.config({"repo": "sample", "month_ceiling_usd": 100, "vms": [dict(bare, usd_per_hour=0.2)]})
        assert cfg2, why
        self.assertFalse(live._needs_price_table(cfg2))

    def test_a_vm_whose_units_stay_unread_is_stopped_or_alarmed_on_every_tick(self):
        cfg = self._nonadmin_cfg(bars={"min_up_min": 0, "boot_s": 300})
        unread = {"vm_runners": {"node-7": {"online": 0, "all_online": 0, "unread": True}}}
        sts = {"node-7": {"status": "RUNNING"}}
        state = {"requests": {}, "rule": {}}
        self.assertEqual(live.overdue(b, cfg, sts, unread, state, NOW, True), [])
        self.assertEqual(state["units_unread_since"], {"node-7": NOW})
        got = live.overdue(b, cfg, sts, unread, state, NOW + 900, True)
        key = live.UNITS_UNREAD + "node-7"
        self.assertEqual((got, key in state["alarms_due"]), (["node-7"], True))
        # a busy runner vetoed the stop: the reread drops the dead mark and settles only "start failed"
        state["dead"].pop("node-7")
        live.settled(state, "start failed: node-7")
        state["alarms"], state["alarms_due"] = {key: NOW + 900}, {}
        self.assertEqual(live.overdue(b, cfg, sts, unread, state, NOW + 4500, True), ["node-7"])
        self.assertIn(key, state["alarms"])
        # its units read again: the clock ends and the alarm settles
        read = {"vm_runners": {"node-7": {"online": 8, "all_online": 8, "unread": False}}}
        self.assertEqual(live.overdue(b, cfg, sts, read, state, NOW + 4560, True), [])
        self.assertEqual((state["units_unread_since"], key in state["alarms"]), ({}, False))

    def test_a_held_vm_whose_units_stay_unread_is_alarmed_never_stopped(self):
        cfg = self._nonadmin_cfg(bars={"min_up_min": 0, "boot_s": 300})
        unread = {"vm_runners": {"node-7": {"online": 0, "all_online": 0, "unread": True}}}
        sts = {"node-7": {"status": "RUNNING"}}
        key = live.UNITS_UNREAD + "node-7"
        for held_cfg in (True, False):
            c = dict(cfg, vms=[dict(cfg["vms"][0], held=held_cfg)])
            state = {"requests": {}, "rule": {"held": [] if held_cfg else ["node-7"]}}
            live.overdue(b, c, sts, unread, state, NOW, True)
            got = live.overdue(b, c, sts, unread, state, NOW + 900, True)
            self.assertEqual((got, "node-7" in state.get("dead", {})), ([], False), held_cfg)
            self.assertIn("held, so it is not stopped", state["alarms_due"][key])

    def test_a_held_vm_with_an_open_request_is_alarmed_never_stopped(self):
        cfg = self._nonadmin_cfg(bars={"min_up_min": 0, "boot_s": 300})
        sts = {"node-7": {"status": "RUNNING"}}
        cases = (("unread", {"online": 0, "all_online": 0, "unread": True}, 900),
                 ("read, none online", {"online": 0, "all_online": 0, "unread": False}, 600))
        for label, runners, at in cases:
            state = {"requests": {"node-7": NOW}, "rule": {"held": ["node-7"]}, "dead": {"node-7": NOW - 60}}
            got = live.overdue(b, cfg, sts, {"vm_runners": {"node-7": runners}}, state, NOW + at, True)
            self.assertEqual((got, state["dead"], state["requests"]), ([], {}, {}), label)
            self.assertIn("held, so it is not stopped", state["alarms_due"]["start failed: node-7"], label)

    def test_a_keepalive_on_runner_labels_waits_a_boot_grace_for_github(self):
        cfg = self._nonadmin_cfg(bars={"boot_s": 300})
        n = cfg["vms"][0]["name"]
        sts = {n: {"status": "RUNNING"}}
        rd = {"queued": 0, "vm_runners": {n: {"listed": 8, "online": 8, "all_online": 8}}}
        state = {"requests": {}, "keeping": [n], "keepalive_attempt": {n: NOW}, "last_online": {}}

        def tick(at):
            v = rule.Verdict()
            v.state = {"failed_until": {}, "draining": {}, "held": [], "retired": []}
            live.keepalive(b, cfg, sts, rd, state, v, 0.0, at)
            return v.drains
        self.assertEqual((tick(NOW + 60), state["keeping"]), ([], [n]))
        self.assertEqual((tick(NOW + 300), state["keeping"]), ([n], []))

    def _shell(self, restart="always", worker="1", container=True):
        """A fake node under self.root/node: `ssh` runs its last word through sh with stub hostname, sudo, systemctl and
        podman, so a remote script is executed, quoting included. Files hold the state: up/<unit>, restart/<unit>, calls.
        `podman exec` runs its words in ct/<container>, whose _diag holds the listener's log (written ten minutes ago) and
        whose `listener` its pid: a real process, for the script freezes and ends it. pgrep answers from these files
        alone, never from the machine's processes: a CI host runs a real listener of its own."""
        node = self.root / "node"
        for d in ("up", "restart", "run/systemd/user", "bin"):
            (node / d).mkdir(parents=True, exist_ok=True)
        units = ["ci-runner-node-7-runner.service"] + ["ci-runner-node-7-runner-%d.service" % i for i in (1, 2)]
        for u in units:
            (node / "up" / u).write_text("")
            (node / "restart" / u).write_text(restart)
        (node / "up/ci-runner-node-7-rebuild.service").write_text("")
        (node / "restart/ci-runner-node-7-rebuild.service").write_text("always")
        (node / "worker").write_text(worker)
        for u in units:
            ct = node / "ct" / u[:-len(".service")]
            (ct / "_diag").mkdir(parents=True, exist_ok=True)
            self._log(ct, 600)
            p = subprocess.Popen(["sleep", "600"])
            threading.Thread(target=p.wait, daemon=True).start()   # reaped at once, as the container's PID 1 does
            self.addCleanup(p.kill)
            (ct / "listener").write_text("%d\n" % p.pid)
        if container:
            (node / "container").write_text("")
        stubs = {
            "ssh": 'for last; do :; done\n'
                   'exec sh -c "$(printf "%s" "$last" | sed "s#/run/user/\\$(id -u)#$NODE/run#g")"\n',
            "sudo": 'while [ "$1" != sh ]; do shift; done\nexec "$@"\n',
            "hostname": 'cat "$NODE/hostname" 2>/dev/null || echo node-7.zone.c.example-p1.internal\n',
            "podman": 'echo "podman $*" >> "$NODE/calls"\ncase "$1 $2" in\n'
                      '"container exists") [ -e "$NODE/container" ];;\n'
                      '"image prune") [ ! -e "$NODE/no-prune" ];;\n'
                      '"exec "*) [ "$(cat "$NODE/worker")" != 125 ] || exit 125\n'
                      '  cd "$NODE/ct/$2" && shift 2 && exec "$@";;\nesac\n',
            "pgrep": 'case "$*" in *Listene*) cat listener;; *) [ -e worker ] || exit "$(cat "$NODE/worker")";; esac\n',
            "systemctl": 'echo "systemctl $*" >> "$NODE/calls"\nshift\ncase "$1" in\n'
                         'list-units) all=; case "$*" in *--all*) all=1;; esac\n'
                         '  for f in "$NODE"/restart/ci-runner-*.service; do u=${f##*/}\n'
                         '    [ -n "$all" ] || [ -e "$NODE/up/$u" ] || continue; echo "$u loaded active running x"; done;;\n'
                         'list-unit-files) for f in "$NODE"/restart/ci-runner-*.service; do echo "${f##*/} enabled"; done;;\n'
                         'show) u=$5; if [ -s "$NODE/seen/$u" ]; then echo no; else cat "$NODE/restart/$u"; fi;;\n'
                         'daemon-reload) [ ! -e "$NODE/no-reload" ] || exit 1; rm -rf "$NODE/seen"; mkdir "$NODE/seen"\n'
                         '  for d in "$NODE"/run/systemd/user/*.d; do [ -s "$d/drain.conf" ] || continue\n'
                         '    grep -q "^Restart=no$" "$d/drain.conf" && b=${d##*/} && echo no > "$NODE/seen/${b%.d}"; done; true;;\n'
                         'stop) shift; for u; do rm -f "$NODE/up/$u"; done;;\n'
                         'start) shift; for u; do : > "$NODE/up/$u"; done;;\nesac\n'}
        for name, body in stubs.items():
            f = node / "bin" / name
            f.write_text("#!/bin/sh\n" + body)
            f.chmod(0o755)
        p = patch.dict(os.environ, {"NODE": str(node), "PATH": "%s:%s" % (node / "bin", os.environ["PATH"])})
        p.start()
        self.addCleanup(p.stop)
        return node

    @staticmethod
    def _log(ct, age_s):
        """The listener's log in container folder CT, its last line AGE_S old."""
        f = ct / "_diag/Runner_20261225-115500-utc.log"
        f.write_text("Listening for Jobs\n")
        at = time.time() - age_s
        os.utime(f, (at, at))

    @staticmethod
    def _runs(ct):
        """True where CT's listener lives and is not left frozen."""
        r = subprocess.run(["ps", "-o", "stat=", "-p", (ct / "listener").read_text().strip()], capture_output=True, text=True)
        return bool(r.stdout.strip()) and r.stdout.strip()[0] not in "TZ"

    @staticmethod
    def _held_units(node):
        return sorted(x.parent.name[:-len(".service.d")] for x in node.glob("run/systemd/user/*/drain.conf"))

    ALL_UNITS = ["ci-runner-node-7-runner", "ci-runner-node-7-runner-1", "ci-runner-node-7-runner-2"]

    def test_a_drain_holds_every_runner_unit_from_restarting_and_a_calloff_lets_go(self):
        # a real shell runs the remote lines: every runner unit, the tiny one too, never the rebuild's
        node = self._shell(worker="0")
        self.assertEqual(REAL_HOLD(self.vm), (True, "held"))
        self.assertEqual(self._held_units(node), self.ALL_UNITS)
        self.assertEqual((node / "run/systemd/user/ci-runner-node-7-runner-1.service.d/drain.conf").read_text(),
                         "[Service]\nRestart=no\n")
        calls = (node / "calls").read_text()
        self.assertEqual(calls.count("daemon-reload"), 1)
        self.assertEqual(REAL_HOLD(self.vm), (True, "held"))   # held already: nothing written, nothing reloaded
        self.assertEqual((node / "calls").read_text().count("daemon-reload"), 1)
        (node / "up/ci-runner-node-7-runner-1.service").unlink()
        ok, why = nodes.calloff_node(self.vm, 2)
        self.assertTrue(ok, why)
        self.assertEqual(self._held_units(node), [], "a call-off removes the drop-ins")
        calls = (node / "calls").read_text().splitlines()
        self.assertLess(max(i for i, c in enumerate(calls) if "daemon-reload" in c),
                        next(i for i, c in enumerate(calls) if "--user start" in c), "…and reloads before any start")

    def test_a_hold_that_does_not_take_is_undone_and_said(self):
        node = self._shell()
        (node / "no-reload").write_text("")
        ok, why = REAL_HOLD(self.vm)
        self.assertEqual((ok, self._held_units(node)), (False, []), why)
        (node / "no-reload").unlink()
        shutil.rmtree(node / "run/systemd/user")
        (node / "run/systemd/user").write_text("not a directory")
        self.assertFalse(REAL_HOLD(self.vm)[0])
        (node / "hostname").write_text("node-70.zone.internal\n")
        self.assertFalse(REAL_HOLD(self.vm)[0], "another host is never held")

    def test_drain_step_checks_and_stops_in_one_remote_command(self):
        # pgrep 0 busy; 1 (its log quiet), or no container to hold a job: stopped; anything else: left alone
        for worker, container, stopped in (("0", True, []), ("1", True, ["node-7-runner", "node-7-runner-1", "node-7-runner-2"]),
                                           ("125", True, []), ("125", False, ["node-7-runner", "node-7-runner-1", "node-7-runner-2"])):
            node = self._shell(worker=worker, container=container)
            if not container:
                (node / "container").unlink(missing_ok=True)
            seen = []
            real = nodes.ssh_try

            def spy(host, script, **kw):
                seen.append(script)
                return real(host, script, **kw)
            with patch.object(nodes, "ssh_try", spy):
                res = nodes.drain_step(self.vm, set(), True)
            self.assertEqual((res["ok"], sorted(res["stopped"]), res["drained"]), (True, stopped, bool(stopped)),
                             (worker, container, res))
            for script in seen:
                if "systemctl --user stop ci-runner-node-7-runner" in script:
                    self.assertIn("podman exec", script, "a stop never travels without its own check")
        self.assertEqual(self._held_units(node), self.ALL_UNITS, "every pass holds the units first")

    def test_a_drain_leaves_a_job_taken_since_the_busy_read(self):
        # 2026-12-25, twice: GitHub had just handed the runner a job, its Worker not up yet, and the drain stopped it
        node = self._shell(worker="1")
        ct = node / "ct/ci-runner-node-7-runner-1"
        self._log(ct, 0)   # the listener has the message: it writes its log before it acquires the job
        res = nodes.drain_step(self.vm, set(), True)
        self.assertEqual((res["ok"], res["drained"], sorted(res["stopped"])),
                         (True, False, ["node-7-runner", "node-7-runner-2"]), res)
        self.assertTrue(self._runs(ct), "its listener goes on")
        self.assertFalse(self._runs(node / "ct/ci-runner-node-7-runner-2"), "an idle one is ended")
        self._log(ct, 600)
        (ct / "worker").write_text("")   # the job runs, its listener's log quiet
        self.assertEqual(nodes.drain_step(self.vm, set(), True)["stopped"], [])
        self.assertTrue(self._runs(ct))
        (ct / "worker").unlink()
        res = nodes.drain_step(self.vm, set(), True)
        self.assertEqual((res["drained"], res["stopped"]), (True, ["node-7-runner-1"]), "idle again, it is stopped")

    def test_a_drain_looks_again_with_the_listener_frozen(self):
        # a job taken between the first look and the freeze: the pass's first read of the log's age lets it in
        node = self._shell(worker="1")
        f = node / "bin/find"
        f.write_text('#!/bin/sh\n%s "$@"; r=$?\n'
                     'case "$*" in *newermt*) [ -e taken ] || { : > taken; touch _diag/Runner_*.log; };; esac\nexit $r\n'
                     % shutil.which("find"))
        f.chmod(0o755)
        res = nodes.drain_step(self.vm, set(), True)
        self.assertEqual((res["ok"], res["stopped"], res["units_up"]), (True, [], 3), res)
        for u in self.ALL_UNITS:
            self.assertTrue((node / "ct" / u / "taken").exists())
            self.assertTrue(self._runs(node / "ct" / u), "left running, not frozen")

    def test_a_drain_leaves_a_listener_it_cannot_read(self):
        node = self._shell(worker="1")
        a, b_, c = (node / "ct" / u for u in self.ALL_UNITS)
        next((a / "_diag").iterdir()).unlink()           # no log
        (b_ / "listener").write_text("")                 # no listener: it starts, or its entry ends
        (c / "listener").write_text("%s%s" % ((c / "listener").read_text(), (a / "listener").read_text()))   # two
        res = nodes.drain_step(self.vm, set(), True)
        self.assertEqual((res["ok"], res["stopped"], res["units_up"]), (True, [], 3), res)
        self.assertTrue(self._runs(a))
        shutil.rmtree(a / "_diag")                       # nor its folder
        self.assertEqual(nodes.drain_step(self.vm, set(), True)["stopped"], [])
        self.assertTrue(self._runs(a))

    def test_a_drain_frees_a_listener_a_killed_pass_left_frozen(self):
        node = self._shell(worker="0")
        ct = node / "ct/ci-runner-node-7-runner-1"
        os.kill(int((ct / "listener").read_text()), signal.SIGSTOP)
        for _ in range(100):
            if not self._runs(ct):
                break
            time.sleep(0.05)
        self.assertFalse(self._runs(ct))
        self.assertEqual(nodes.drain_step(self.vm, set(), True)["stopped"], [])
        self.assertTrue(self._runs(ct), "its job goes on")

    def test_the_drain_script_never_finds_itself(self):
        # its text is in the container's process table, where a plain name would match it on every pass
        for pattern in ("Runner.Worke[r]", "Runner.Listene[r]"):
            self.assertIn(pattern, runner_claim.CLAIM_IDLE)
            self.assertIsNone(re.search(pattern, runner_claim.CLAIM_IDLE))

    def test_drain_step_stops_no_unit_it_could_not_hold(self):
        node = self._shell(worker="1")
        (node / "no-reload").write_text("")
        res = nodes.drain_step(self.vm, set(), True)
        self.assertEqual((res["ok"], res["drained"], res["stopped"]), (False, False, []), res)
        self.assertIn("Restart=no", res["reason"])
        self.assertEqual(len(list((node / "up").iterdir())), 4)

    def test_prune_images_runs_untagged_only_and_reports_the_disk(self):
        node = self._shell()
        ok, said = REAL_PRUNE(self.vm, timeout=10)
        self.assertEqual((ok, bool(said)), (True, True))
        self.assertEqual([c for c in (node / "calls").read_text().splitlines() if "prune" in c], ["podman image prune -f"])
        (node / "no-prune").write_text("")
        self.assertEqual(REAL_PRUNE(self.vm, timeout=10), (False, "failed"))
        with patch.object(nodes, "ssh_try", lambda *a, **kw: ("timeout", [])):
            self.assertEqual(REAL_PRUNE(self.vm, timeout=10), (False, "timed out"))

    @contextlib.contextmanager
    def _world(self, cfg, sts, state, queue=(), up=(), clock=None):
        """A live tick's surroundings on the runner_labels road; yields (moves, tick)."""
        live.save(self.root / "burst.json", state)
        moves, clock = [], clock or [NOW]
        jobs = [{"id": i, "status": "queued", "age_s": age, "labels": ["self-hosted", "Linux", "linux-share", "linux-heavy"]}
                for i, age in enumerate(queue)]

        def gcloud(vm, verb, extra=()):
            moves.append(verb[-1] + " " + vm["name"])
            return 0, "{}"

        def tick():
            os.environ["LIGHTHOUSE_DESK"] = "1"
            live.cmd_tick(b, SimpleNamespace(config=None, status=None, reading=None))
            return json.loads((self.root / "burst.json").read_text())
        with patch.object(b, "state_dir", lambda: self.root), \
                patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(sts), [])), \
                patch.object(b, "refresh_prices", lambda c: (True, "skip")), \
                patch.object(b, "prices_of", lambda c, a=None: {}), patch.object(b, "gcloud", gcloud), \
                patch.object(b, "describe", lambda vm: ({"status": "PROVISIONING"}, None)), \
                patch.object(live, "session", lambda c: False), patch.object(live, "host_refusal", lambda c: None), \
                patch.object(live, "armed", lambda c: True), patch.object(live.time, "time", lambda: clock[0]), \
                patch.object(live, "alarm", lambda b_, st, key, body, **kw: st.setdefault("alarms", {}).update({key: NOW})), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (jobs, set(), None, False)), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 4000), \
                patch.object(nodes, "read_units", lambda vm: (True, set(up))), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (True, "198.51.100.7", "ok", False)), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            yield moves, tick

    RUNNING_7 = {"node-7": {"status": "RUNNING", "last_start": NOW - 7200, "ip": "198.51.100.7"}}

    def test_a_drain_never_starts_where_its_units_could_not_be_held(self):
        cfg = self._nonadmin_cfg()
        up = ["node-7-runner-%d" % i for i in range(1, 9)]
        state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                 "rule": {"need_hist": [[NOW - 900, 0], [NOW - 60, 0]]}}
        steps = []
        for ok, drains in ((False, False), (True, True)):
            with self._world(cfg, self.RUNNING_7, copy.deepcopy(state), up=up) as (moves, tick), \
                    patch.object(nodes, "hold_restarts", lambda vm, **kw: (ok, "drop-in not written")), \
                    patch.object(nodes, "drain_step", lambda vm, *a, **kw: steps.append(vm["name"]) or {
                        "ok": True, "drained": False, "stopped": [], "units_up": 8, "reason": "x"}):
                st = tick()
            self.assertEqual(("node-7" in st["rule"]["draining"], "node-7" in st["rule"]["cool_until"], bool(steps), moves),
                             (drains, not drains, drains, []))

    def test_a_thin_node_comes_back_and_a_failed_calloff_leaves_it_thin(self):
        cfg = self._nonadmin_cfg()
        cool = NOW + 900
        state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                 "rule": {"cool_until": {"node-7": cool}}}
        for ok in (True, False):
            asked = []
            with self._world(cfg, self.RUNNING_7, copy.deepcopy(state), queue=[5, 5, 5], up=["node-7-runner-2", "node-7-runner"]) as (
                    moves, tick), patch.object(nodes, "calloff_node", lambda vm, size, suite: (
                        asked.append((vm["name"], size, suite)), (ok, "read 1 suite units, want >= 8"))[1]):
                r = tick()["rule"]
            self.assertEqual((asked, moves, r["draining"]), ([("node-7", 8, self.SUITE_7)], [], {}))
            self.assertEqual((r["cool_until"].get("node-7"), "node-7" in r["calloff_failed"], "node-7" in r["minup_at"]),
                             (None, False, True) if ok else (cool, True, False))

    def test_calloffs_past_the_ticks_bar_wait_a_tick_unbarred(self):
        cfg = self._two_vm_cfg()
        v = rule.Verdict()
        v.undrains = ["node-7", "node-8"]
        v.nodes = [{"name": n, "cls": "drain", "busy": 0, "size": 8} for n in v.undrains]
        v.state = {"draining": {}, "boot_at": {}, "minup_at": {}, "cool_until": {}}
        clock = [NOW]

        def slow(vm, size, suite):
            clock[0] += 100
            return True, "up"
        with patch.object(live.time, "time", lambda: clock[0]), patch.object(nodes, "calloff_node", slow), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (True, "198.51.100.7", "ok", False)):
            live.TICK_T0 = NOW
            live._run_ssh_drains(b, cfg, {}, v, {"draining": {"node-8": NOW - 300}}, set(), True, NOW)
        self.assertEqual((v.undrains, v.state["draining"], v.state.get("calloff_failed")), (["node-7"], {"node-8": NOW - 300}, None))

    def test_the_gap_counts_from_a_start_that_went(self):
        cfg = self._nonadmin_cfg(bars={"boot_s": 300})
        sts = {"node-7": {"status": "TERMINATED"}}
        with self._world(cfg, sts, {"bill": {"at": NOW - 60, "running": []}}, queue=[600]) as (moves, tick):
            st = tick()
            self.assertEqual((moves, st["rule"]["last_start_at"]), (["start node-7"], NOW))
        for code, went in ((1, False), (b.TIMED_OUT, True)):
            with self._world(cfg, sts, {"bill": {"at": NOW - 60, "running": []}}, queue=[600]) as (moves, tick), \
                    patch.object(b, "gcloud", lambda vm, verb, extra=(): (code, "no capacity")):
                self.assertEqual("last_start_at" in tick()["rule"], went, code)

    def test_a_vm_not_listed_is_alarmed_once_and_settles_when_it_is_back(self):
        cfg = self._two_vm_cfg()
        sts = {"node-7": {"status": rule.ABSENT}, "node-8": {"status": "TERMINATED"}}
        key = live.VM_ABSENT + "node-7"
        with self._world(cfg, sts, {"bill": {"at": NOW - 60, "running": []}}) as (moves, tick):
            sent = []
            with patch.object(live, "alarm", lambda b_, st, k, body, **kw: (sent.append(k), st.setdefault("alarms", {}).update({k: NOW}))):
                tick()
                tick()
                self.assertEqual((sent, moves), ([key], []))
                sts["node-7"] = None   # unread says nothing either way
                self.assertIn(key, tick()["alarms"])
                sts["node-7"] = {"status": "TERMINATED"}
                self.assertNotIn(key, tick()["alarms"])
        state = {}
        live._absent_alarm(dict(cfg, vms=[dict(cfg["vms"][0], retired=True)]), {"node-7": {"status": rule.ABSENT}}, state, True)
        self.assertEqual(state, {}, "a retired VM's deletion is expected")

    def test_describe_reads_absent_only_from_gces_404_on_this_instance(self):
        gone = "ERROR: (gcloud.compute.instances.describe) Could not fetch resource:\n - The resource '%s' was not found\n"
        mine = "projects/example-p1/zones/us-east5-a/instances/node-7"
        for err, status in ((gone % mine, rule.ABSENT), (gone % (mine + "0"), None), (gone % "projects/example-p1", None),
                            ("ERROR: (gcloud.compute.instances.describe) There was a problem refreshing your tokens\n", None)):
            with patch.object(b.shutil, "which", lambda n: "/usr/bin/" + n), patch.object(
                    b.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1, stdout="", stderr=err)):
                st, why = REAL_DESCRIBE(self.vm)
            self.assertEqual(((st or {}).get("status"), bool(why)), (status, status is None), err)

    def test_a_drained_vm_is_pruned_before_its_stop_which_never_waits_on_it(self):
        cfg = self._nonadmin_cfg()
        base = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                "rule": {"draining": {"node-7": NOW - 600}}}
        for answer in ((True, "df line"), (False, "timed out")):
            with self._world(cfg, self.RUNNING_7, copy.deepcopy(base)) as (moves, tick), \
                    patch.object(nodes, "prune_images", lambda vm, timeout=None: (moves.append("prune %d" % timeout), answer)[1]):
                tick()
            self.assertEqual(moves, ["prune 45", "stop node-7"], answer)
        v = rule.Verdict()
        v.stops = ["node-7"]
        pruned = []
        with patch.object(nodes, "prune_images", lambda vm, timeout=None: pruned.append(timeout) or (True, "")), \
                patch.object(live.time, "time", lambda: NOW):
            for t0, starts, spend, dead, want in ((NOW, [], 0.0, (), [45]), (NOW - 60, [], 0.0, (), [20]), (NOW - 78, [], 0.0, (), []),
                                                  (NOW, ["x"], 0.0, (), []), (NOW, [], 100.0, (), []), (NOW, [], 0.0, ("node-7",), [])):
                live.TICK_T0, v.starts = t0, starts
                pruned.clear()
                live._prune_images(cfg, self.RUNNING_7, v, spend, dead)
                self.assertEqual(pruned, want, (NOW - t0, starts, spend, dead))
            live.TICK_T0, v.starts = None, []
            live._prune_images(dict(cfg, runner_labels=None), self.RUNNING_7, v, 0.0, ())
        self.assertEqual(pruned, [], "the admin road has no ssh to the node here")

    def test_a_region_not_offered_leaves_the_table_before_its_rows_are_counted(self):
        rows = [("c4a", "region%d" % i, 0.01, 0.001, 0.014) for i in range(9)] + [("c4a", "ghost-east1", 0.001, 0.0001, 0.0014)]

        class _Resp(io.BytesIO):
            def __exit__(self, *a):
                return False
        with patch.object(nodes.shutil, "which", lambda n: "/usr/bin/" + n), \
                patch.object(nodes.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout="tok\n", stderr="")), \
                patch.object(nodes.urllib.request, "urlopen", lambda req, timeout=30: _Resp(b'{"skus": []}')), \
                patch.object(nodes, "spot_prices_table", lambda skus: list(rows)):
            self.assertEqual(nodes.fetch_spot_prices(self.root / "p.tsv", not_offered={"ghost-east1": ""}), (False, "only 9 regions read"))
            rows.append(("c4a", "region9", 0.01, 0.001, 0.014))
            self.assertTrue(nodes.fetch_spot_prices(self.root / "p.tsv", not_offered={"ghost-east1": ""})[0])
        self.assertNotIn("ghost-east1", (self.root / "p.tsv").read_text())
        self.assertEqual(len(nodes.load_prices(self.root / "p.tsv")), 10)

    @contextlib.contextmanager
    def _gh(self, answer):
        """`gh api` answered by ANSWER(endpoint, args) -> an object, or an exception to raise."""
        def run(cmd, **kw):
            got = answer(next(x for x in cmd if x.startswith("repos/")), cmd)
            if isinstance(got, Exception):
                raise got
            return SimpleNamespace(returncode=0, stdout=json.dumps(got), stderr="")
        with patch.object(nodes.shutil, "which", lambda n: "/usr/bin/" + n), patch.object(nodes.subprocess, "run", run):
            yield

    def test_the_queue_read_asks_eight_runs_at_once_under_one_deadline(self):
        lock, now_in, most = threading.Lock(), [0], [0]

        def answer(ep, cmd):
            if "runs?status=" in ep:
                n = 40 if "=queued" in ep else 0
                return {"total_count": n, "workflow_runs": [{"id": i} for i in range(n)]}
            with lock:
                now_in[0] += 1
                most[0] = max(most[0], now_in[0])
            time.sleep(0.05)
            with lock:
                now_in[0] -= 1
            return {"jobs": [{"id": int(ep.split("/")[-2]), "status": "queued", "labels": ["linux-share"], "created_at": "x"}]}
        with self._gh(answer):
            jobs, busy, err = nodes.read_github_queue("o/sample", timeout=1.5)[:3]   # one after another: 2 s
        self.assertEqual((err, len(jobs), busy), (None, 40, set()))
        self.assertTrue(2 <= most[0] <= 8, most[0])
        asked = []

        def slow(ep, cmd):
            if "runs?status=" in ep:
                return answer(ep, cmd)
            asked.append(ep)
            return subprocess.TimeoutExpired("gh", 1)
        with self._gh(slow):
            jobs, busy, err = nodes.read_github_queue("o/sample")[:3]
        self.assertIn("timed out", err)
        self.assertLessEqual(len(asked), 16, "a failed call ends the read: the rest are not asked")

    def test_the_queue_read_takes_every_page_and_a_short_busy_list_is_a_partial_read(self):
        listed, slept = [], []

        def world(drop):
            def answer(ep, cmd):
                if "runs?status=" in ep:
                    if "=queued" in ep:
                        return [{"total_count": 0, "workflow_runs": []}]
                    listed.append(1)
                    ids = [i for i in range(130) if not drop(i, len(listed))]
                    pages = [ids[:100], ids[100:]] if "--paginate" in cmd else [ids[:100]]
                    got = [{"total_count": 130, "workflow_runs": [{"id": i} for i in p]} for p in pages]
                    return got if "--slurp" in cmd else got[0]
                rid = int(ep.split("/")[-2])
                return [{"jobs": [{"id": rid, "status": "in_progress", "runner_name": "r-%d" % rid}]}]
            return answer
        with self._gh(world(lambda i, n: False)):
            _, busy, err = nodes.read_github_queue("o/sample")[:3]
        self.assertEqual((err, len(busy), len(listed)), (None, 130, 1))
        # a run that ended between two pages moved another one off both: the next listing, a pause later, has it
        listed.clear()
        with self._gh(world(lambda i, n: i == 100 and n == 1)), patch.object(nodes.time, "sleep", slept.append):
            _, busy, err, partial = nodes.read_github_queue("o/sample")
        self.assertEqual((err, len(busy), len(listed), partial, slept), (None, 130, 2, False, [nodes.RUNS_PAUSE_S]))
        # GitHub counts one it never lists: what is listed is ground for a start, never for a drain or a stop
        listed.clear()
        slept.clear()
        with self._gh(world(lambda i, n: i == 100)), patch.object(nodes.time, "sleep", slept.append):
            _, busy, err, partial = nodes.read_github_queue("o/sample")
        self.assertEqual((err, len(busy), len(listed), partial, len(slept)), (None, 129, nodes.RUNS_PASSES, True, nodes.RUNS_PASSES - 1))
        # a later listing that fails, or that a third of the read's time gone rules out, does not cost the one in hand
        base = world(lambda i, n: i == 100)
        for name, took, calls in (("fails", 0, 2), ("late", 21, 1)):
            clock, asked = [1000.0], []

            def answer(ep, cmd):
                if "=in_progress" in ep:
                    asked.append(ep)
                    clock[0] += took
                    if len(asked) == 2:
                        return subprocess.TimeoutExpired("gh", 1)
                return base(ep, cmd)
            listed.clear()
            with self.subTest(name), self._gh(answer), patch.object(nodes.time, "sleep", lambda s: None), \
                    patch.object(nodes.time, "monotonic", lambda: clock[0]):
                _, busy, err, partial = nodes.read_github_queue("o/sample")
                self.assertEqual((err, len(busy), len(asked), partial), (None, 129, calls, True))

    def test_the_jobs_come_from_the_cores_conditional_get_and_gh_where_it_has_none(self):
        asked, by_gh, held = [], [], threading.Event()
        full = [{"id": 1000 + i, "status": "completed"} for i in range(100)]
        whole = {1: (200, {"total_count": 101, "jobs": full}),
                 2: (200, {"total_count": 101, "jobs": [{"id": 1, "status": "in_progress", "runner_name": "kept"}]})}
        roads = {"whole": whole, "refused": {1: (403, {"message": "rate limit"})}, "no shape": {1: (200, ["no jobs"])},
                 "short": {1: whole[2], 2: (200, {"total_count": 101, "jobs": []})}, "stalls": {}}
        road = []

        def api(method, path, tok=None, timeout=0):
            asked.append(tok)
            if road[-1] == "stalls":
                held.wait(20)
            return roads[road[-1]].get(int(path.rsplit("=", 1)[1]), (0, None))

        def answer(ep, cmd):
            if "runs?status=" in ep:
                ids = [] if "=queued" in ep else [7, 8]
                return [{"total_count": len(ids), "workflow_runs": [{"id": i} for i in ids]}]
            rid = int(ep.split("/")[-2])
            by_gh.append(rid)
            return [{"jobs": [{"id": rid, "status": "in_progress", "runner_name": "gh-%d" % rid}]}]

        def read(name, repo="o/sample", auth=None):
            road.append(name)
            asked.clear()
            by_gh.clear()
            jobs, busy, err, partial = nodes.read_github_queue(repo, auth)
            self.assertEqual((jobs, err, partial), ([], None, False), name)
            return busy, list(asked), sorted(by_gh)
        by_hand = {"gh-7", "gh-8"}
        with self._gh(answer), patch.object(common, "api", api), patch.object(common, "token", lambda: "t"), \
                patch.object(common, "_etag_open", lambda path: path == "/repos/o/sample/"), \
                patch.object(nodes, "JOBS_AT_ONCE", 1), patch.object(nodes, "KEPT_S", 0.3):
            try:
                self.assertEqual(read("whole"), ({"kept"}, ["t"] * 4, []))
                self.assertEqual(read("whole", auth="its own")[1], ["its own"] * 4)
                self.assertEqual(read("whole", repo="o/sealed"), (by_hand, [], [7, 8]))
                for name, calls in (("refused", 1), ("no shape", 1), ("short", 2), ("stalls", 1)):
                    self.assertEqual(read(name), (by_hand, ["t"] * calls, [7, 8]), name)
            finally:
                held.set()

    def test_a_run_that_slides_past_a_page_is_missed_only_once(self):
        # 150 runs; run 50 ends between the pages: run 100 slides onto the first one, unseen, and the count falls with it
        listed = []

        def answer(ep, cmd):
            if "runs?status=" not in ep:
                rid = int(ep.split("/")[-2])
                return [{"jobs": [{"id": rid, "status": "in_progress", "runner_name": "r-%d" % rid}]}]
            if "=queued" in ep:
                return [{"total_count": 0, "workflow_runs": []}]
            listed.append(1)
            now_up = [i for i in range(150) if i != 50]
            pages = [(150, list(range(100))), (149, now_up[100:])] if len(listed) == 1 else [(149, now_up[:100]), (149, now_up[100:])]
            return [{"total_count": n, "workflow_runs": [{"id": i} for i in ids]} for n, ids in pages]
        with self._gh(answer), patch.object(nodes.time, "sleep", lambda s: None):
            _, busy, err = nodes.read_github_queue("o/sample")[:3]
        self.assertEqual((err, "r-100" in busy, len(listed)), (None, True, 2))

    def test_the_tick_caps_jobs_by_the_actions_header_with_its_read_token(self):
        cfg, output = self._nonadmin_cfg(), io.StringIO()
        asked = []

        def run(cmd, **kw):
            asked.append((cmd, kw["timeout"], kw["env"]["GH_TOKEN"]))
            reply = "4900\n" if "rate_limit" in cmd else (
                "HTTP/2.0 200 OK\r\nX-Ratelimit-Remaining: 80\r\n\r\n{}")
            return subprocess.CompletedProcess(cmd, 0, reply, "desk123")

        with patch.object(b, "READ_TOKEN", "desk123"), patch.dict(os.environ, {"GH_TOKEN": "other"}), \
                patch.object(nodes.shutil, "which", return_value="gh"), patch.object(nodes.subprocess, "run", run), \
                patch.object(nodes, "read_github_queue", return_value=([], set(), None, False)) as queue, \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            _, _, remaining, err = live._read_nonadmin(b, cfg, {}, {})
        self.assertEqual((err, remaining), (None, 80))
        self.assertEqual(asked, [(["gh", "api", "--include", "repos/o/sample/actions/runs?per_page=1"], 15, "desk123")])
        queue.assert_called_once_with("o/sample", "desk123", cap=5)
        self.assertNotIn("desk123", output.getvalue())

    def test_no_desk_token_uses_the_jobs_login_through_the_stop_reread(self):
        cfg = self._nonadmin_cfg()
        state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                 "rule": {"draining": {"node-7": NOW - 60}}}
        probe, queue = nodes.read_gh_rate_limit, nodes.read_github_queue
        logins, jobs, sizes = [], [], iter((1, 20))
        clean = {k: v for k, v in os.environ.items() if k not in ("WHARF_READ_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")}

        def run(cmd, **kw):
            if cmd[:2] != ["gh", "api"]:
                return subprocess.CompletedProcess(cmd, 1, "", "")
            login = (kw.get("env") or {}).get("GH_TOKEN", "cli")
            logins.append(login)
            if "--include" in cmd:
                left = 80 if login == "stored" else 4900
                reply = "HTTP/2 200 OK\nX-RateLimit-Remaining: %d\n\n{}" % left
            else:
                n = next(sizes) if "status=queued" in cmd[-1] else 0
                reply = json.dumps({"total_count": n, "workflow_runs": [{"id": i} for i in range(n)]})
            return subprocess.CompletedProcess(cmd, 0, reply, "")

        def api(method, path, tok, timeout):
            jobs.append(tok)
            return 200, {"total_count": 0, "jobs": []}

        with patch.dict(os.environ, clean, clear=True), patch.object(b, "READ_TOKEN", None), \
                self._world(cfg, self.RUNNING_7, state) as (moves, tick), \
                patch.object(nodes, "read_gh_rate_limit", probe), patch.object(nodes, "read_github_queue", queue), \
                patch.object(common, "_etag_open", return_value=True), patch.object(common, "api", api), \
                patch.object(common, "token", return_value="stored") as resolve, \
                patch.object(nodes.shutil, "which", return_value="gh"), patch.object(nodes.subprocess, "run", run):
            saved = tick()
        resolve.assert_called_once_with()
        self.assertEqual(logins, ["stored"] * 5)  # probe and two listings per read
        self.assertEqual(jobs, ["stored"] * 6)    # one initially, then five of twenty, so the stop waits
        self.assertEqual(moves, [])
        self.assertNotIn("stored", json.dumps(saved))

    def test_a_refused_stored_login_moves_the_whole_tick_to_ghs(self):
        ok = "HTTP/2 200 OK\nX-RateLimit-Remaining: 4000\n\n{}"
        for stored, auth, want in (
                ("HTTP/2 401 Unauthorized\n\n{}", None, (4000, "")),
                ("HTTP/2 403 Forbidden\nX-RateLimit-Remaining: 4900\n\n{}", None, (4000, "")),
                ("HTTP/2 404 Not Found\nX-RateLimit-Remaining: 4900\n\n{}", None, (4000, "")),
                ("HTTP/2 403 Forbidden\nX-RateLimit-Remaining: 0\n\n{}", None, (0, "stored")),
                ("HTTP/2 403 Forbidden\nRetry-After: 60\nX-RateLimit-Remaining: 4900\n\n{}", None, (0, "stored")),
                ("", None, (0, "stored")),
                ("HTTP/2 401 Unauthorized\n\n{}", "stored", (0, "stored"))):
            def run(cmd, **kw):
                login = (kw.get("env") or {}).get("GH_TOKEN")
                return subprocess.CompletedProcess(cmd, 1, stored, "") if login == "stored" else \
                    subprocess.CompletedProcess(cmd, 0, ok, "")

            clean = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
            with self.subTest(stored=stored, auth=auth), patch.dict(os.environ, clean, clear=True), \
                    patch.object(common, "_etag_open", return_value=True), patch.object(common, "token", return_value="stored"), \
                    patch.object(nodes.shutil, "which", return_value="gh"), patch.object(nodes.subprocess, "run", run), \
                    patch.object(nodes, "read_github_queue", return_value=([], set(), None, False)) as queue:
                actions = nodes.Actions({"repo": "o/sample"}, auth)
                left = actions.remaining()
                actions.queue(left)
            self.assertEqual((left, queue.call_args.args[1]), want)

    def test_actions_budget_is_zero_on_refusal_or_an_unreadable_header(self):
        output = io.StringIO()
        with patch.object(nodes.shutil, "which", return_value="gh"), patch.object(nodes.subprocess, "run") as run, \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            for rc, status, value in ((1, 200, "800"), (1, 403, "800"), (0, 429, "800"), (0, 200, None), (0, 200, "unknown"),
                                      (0, 200, "-1"), (0, 200, "8.5"), (0, 200, "8_0")):
                run.reset_mock()
                header = "" if value is None else "\nx-ratelimit-remaining: " + value
                reply = "HTTP/2 %d%s\n\nX-RateLimit-Remaining: 4900\n" % (status, header)
                run.return_value = subprocess.CompletedProcess([], rc, reply, "desk123")
                self.assertEqual(nodes.read_gh_rate_limit("o/sample", "desk123"), 0, (rc, status, value))
                run.assert_called_once()
            run.side_effect = subprocess.TimeoutExpired("gh", 2)
            self.assertEqual(nodes.read_gh_rate_limit("o/sample", "desk123", timeout=2), 0)
            self.assertEqual(run.call_args.kwargs["timeout"], 2)
        self.assertNotIn("desk123", output.getvalue())

    def test_the_api_budget_caps_the_read_and_a_capped_one_is_partial(self):
        self.assertEqual([nodes.calls_cap(n) for n in (5000, 400, 0)], [125, 10, 5])
        asked = []

        def answer(ep, cmd):
            if "runs?status=" in ep:
                ids = [3, 2, 1] if "=queued" in ep else [13, 12, 11]   # the newest first, as GitHub lists them
                return [{"total_count": 3, "workflow_runs": [{"id": i} for i in ids]}]
            asked.append(int(ep.split("/")[-2]))
            return [{"jobs": [{"id": asked[-1], "status": "queued", "labels": ["linux-share"], "created_at": "x"}]}]
        for cap, want, partial in ((4, [1, 2, 3, 11], True), (6, [1, 2, 3, 11, 12, 13], False), (None, [1, 2, 3, 11, 12, 13], False)):
            asked.clear()
            with self._gh(answer):
                jobs, _, err, got = nodes.read_github_queue("o/sample", cap=cap)
            self.assertEqual((sorted(asked), len(jobs), err, got), (want, len(want), None, partial))

    def test_a_capped_read_takes_the_oldest_and_the_newest_queued_runs(self):
        def answer(ep, cmd):
            if "runs?status=" in ep:
                ids = {"queued": queued, "in_progress": running}["queued" if "=queued" in ep else "in_progress"]
                return [{"total_count": len(ids), "workflow_runs": [{"id": i} for i in reversed(ids)]}]
            asked.append(int(ep.split("/")[-2]))
            return [{"jobs": []}]
        up = list(range(101, 110))
        for queued, running, cap, want in ((list(range(1, 31)), up, 7, [1, 2, 3, 4, 28, 29, 30]),
                                           (list(range(1, 8)), up, 7, list(range(1, 8))), ([], up, 5, up[:5])):
            asked = []
            with self._gh(answer):
                got = nodes.read_github_queue("o/sample", cap=cap)
            self.assertEqual((sorted(asked), got[2:]), (want, (None, True)))

    def test_a_tick_that_read_the_queue_in_part_starts_and_never_drains_or_stops(self):
        cfg = self._nonadmin_cfg()
        state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                 "rule": {"draining": {"node-7": NOW - 60}}}
        for partial in (True, False):
            fresh, caps = [], []
            with self._world(cfg, self.RUNNING_7, copy.deepcopy(state)) as (moves, tick), \
                    patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 800), \
                    patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (
                        caps.append(cap), ([], set(), None, partial))[1]), \
                    patch.object(nodes, "drain_step", lambda vm, busy, ok, **kw: fresh.append(ok) or {
                        "ok": True, "drained": False, "stopped": [], "units_up": 1, "reason": "x"}):
                st = tick()
            self.assertEqual((moves, "node-7" in st["rule"]["draining"], fresh, set(caps)),
                             ([], True, [False], {20}) if partial else (["stop node-7"], False, [], {20}))
        v = rule.Verdict()
        v.state = {"draining": {}, "expected_stops": ["node-7"], "stop_at": {}}
        with patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, True)):
            _, ok = live._stop_reread(b, cfg, None, "node-7", {"node-7": cfg["vms"][0]}, v, {}, {}, ["node-7"], NOW, [None])
        self.assertEqual((ok, "node-7" in v.state["draining"]), (False, True), "no stop on a reread cut short, a dead VM's neither")

    def test_a_drain_given_up_takes_its_drop_ins_off_until_ssh_answers(self):
        cfg, asked, answer = self._nonadmin_cfg(bars={"min_up_min": 0, "calloff": False}), [], [False]
        up = {"node-7": {"status": "RUNNING"}}
        state = {"held_restarts": {"node-7": NOW - 60, "gone": NOW}}
        v = rule.Verdict()
        v.state = {"draining": {"node-7": NOW}, "held": []}
        with patch.object(nodes, "release_restarts", lambda vm: asked.append(vm["name"]) or answer[0]), \
                contextlib.redirect_stderr(io.StringIO()):
            live._release_restarts(cfg, up, state, v)
            self.assertEqual((asked, state["held_restarts"]), ([], {"node-7": NOW - 60}), "it still drains")
            v.state["draining"] = {}
            live._release_restarts(cfg, up, state, v, skip={"node-7"})
            self.assertEqual(asked, [], "a hold that failed this tick may still be writing")
            live._release_restarts(cfg, up, state, v)
            self.assertEqual((asked, list(state["held_restarts"])), (["node-7"], ["node-7"]))
            answer[0] = True
            live._release_restarts(cfg, up, state, v)
            self.assertEqual((asked, state["held_restarts"]), (["node-7"] * 2, {}))
            state["held_restarts"] = {"node-7": NOW}
            live._release_restarts(cfg, {"node-7": {"status": "TERMINATED"}}, state, v)
            self.assertEqual((len(asked), state["held_restarts"]), (2, {}), "a stop cleared them")

    def test_every_road_that_gives_a_drain_up_releases_its_units(self):
        up = self.SUITE_7
        base = {"bill": {"at": NOW - 7200, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"}}
        unreachable = {"ok": False, "drained": False, "stopped": [], "units_up": None, "reason": "ssh"}
        for label, rstate, extra, step, hold in (
                ("past drain_max_min", {"draining": {"node-7": NOW - 6000}}, {"held_restarts": {"node-7": NOW - 6000}}, None, True),
                ("unreachable", {"draining": {"node-7": NOW - 600}}, {"drain_unreach_since": {"node-7": NOW - 400}}, unreachable, True),
                ("a hold that timed out", {"need_hist": [[NOW - 900, 0], [NOW - 60, 0]]}, {}, None, False)):
            asked, cfg = [], self._nonadmin_cfg(bars={"min_up_min": 0, "calloff": False, "cool_min": 30})
            clock = [NOW]
            with self._world(cfg, self.RUNNING_7, dict(copy.deepcopy(base), rule=rstate, **extra), up=up, clock=clock) as (moves, tick), \
                    patch.object(nodes, "hold_restarts", lambda vm, **kw: (hold, "timeout")), \
                    patch.object(nodes, "drain_step", lambda vm, *a, **kw: step), \
                    patch.object(nodes, "release_restarts", lambda vm: asked.append(vm["name"]) or True):
                tick()
                clock[0] += 60
                st = tick()
            self.assertEqual((asked, st["held_restarts"], moves), (["node-7"], {}, []), label)

    def test_a_vm_let_down_by_a_silent_drain_is_called_back_when_jobs_come(self):
        # the hold took, ssh fell silent, the drain was given up, the units ran down; the jobs come 40 min later
        cfg, clock, up, asked = self._nonadmin_cfg(), [NOW], set(self.SUITE_7), []
        state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                 "rule": {"need_hist": [[NOW - 900, 0], [NOW - 60, 0]]}}
        jobs = []

        def back(vm, size, suite):
            asked.append(clock[0])
            return len(asked) > 1, "ssh failed"
        with self._world(cfg, self.RUNNING_7, state, clock=clock) as (moves, tick), \
                patch.object(nodes, "read_units", lambda vm: (True, set(up))), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (jobs, set(), None, False)), \
                patch.object(nodes, "release_restarts", lambda vm: False), patch.object(nodes, "calloff_node", back), \
                patch.object(nodes, "drain_step", lambda vm, *a, **kw: {
                    "ok": False, "drained": False, "stopped": [], "units_up": None, "reason": "ssh"}):
            tick()
            clock[0] += 420
            st = tick()
            self.assertEqual((st["rule"]["draining"], list(st["rule"]["let_down"])), ({}, ["node-7"]))
            up.clear()
            jobs[:] = [{"labels": ["self-hosted", "Linux", "linux-heavy"], "created_at": NOW}] * 8
            clock[0] = NOW + 2400
            st = tick()
            self.assertEqual((len(asked), st["rule"]["draining"], list(st["rule"]["let_down"])), (1, {}, ["node-7"]),
                             "a call-off that failed leaves it as it was, to be tried again")
            clock[0] += 1860
            st = tick()
        self.assertEqual((len(asked), st["rule"]["let_down"], moves), (2, {}, []))

    def test_a_drain_that_never_starts_is_alarmed_after_an_hour_and_settles(self):
        cfg, state, answer = self._nonadmin_cfg(), {}, [False]
        with patch.object(nodes, "pin_node", lambda vm, gc, **kw: (True, "198.51.100.7", "ok", False)), \
                patch.object(nodes, "hold_restarts", lambda vm, **kw: (answer[0], "drop-in not written")), \
                contextlib.redirect_stderr(io.StringIO()):
            for at, ok, power, due in ((0, False, "RUNNING", False), (1860, False, "RUNNING", False), (3720, False, "RUNNING", True),
                                       (5580, True, "RUNNING", False), (7000, False, "RUNNING", False), (10700, False, "RUNNING", True),
                                       (10760, None, "TERMINATED", False)):
                answer[0] = ok
                v = rule.Verdict()
                v.drains, v.state = ["node-7"] if ok is not None else [], {"draining": {"node-7": NOW}, "power": {"node-7": power}}
                live._run_ssh_drains(b, cfg, state, v, {}, set(), True, NOW + at)
                self.assertEqual(live.DRAIN_REFUSED + "node-7" in state.get("alarms_due", {}), due, at)
        self.assertEqual(state["drain_refused"], {})

    def test_a_refused_drain_of_a_vm_back_at_work_starts_its_clock_afresh(self):
        cfg = self._nonadmin_cfg()
        for what, node, want, rule_state, over in (
                ("idle still", {}, 0, {}, False), ("busy, and still to spare", {"busy": 2}, 0, {}, False),
                ("back at work", {"busy": 2}, 3, {}, True), ("held", {"cls": "held"}, 0, {}, True),
                ("sick", {"cls": "sick"}, 8, {}, False),
                ("unpriced", {"busy": 2}, 3, {"unpriced_since": {"node-7": NOW - 1000}}, False)):
            v, state = rule.Verdict(), {"drain_refused": {"node-7": NOW - 9000}, "alarms": {live.DRAIN_REFUSED + "node-7": "x"}}
            v.nodes = [dict({"name": "node-7", "cls": "ready", "slots": 8, "busy": 0}, **node)]
            v.summary, v.state = {"live_slots": 8, "want": want}, dict({"draining": {}, "power": {"node-7": "RUNNING"}}, **rule_state)
            live._run_ssh_drains(b, cfg, state, v, {}, set(), True, NOW)
            self.assertEqual((state["drain_refused"], bool(state["alarms"])), ({}, False) if over else ({"node-7": NOW - 9000}, True), what)

    def test_release_restarts_takes_the_drop_ins_off_and_starts_nothing(self):
        node = self._shell()
        self.assertEqual(REAL_HOLD(self.vm), (True, "held"))
        (node / "up/ci-runner-node-7-runner-1.service").unlink()
        self.assertTrue(REAL_RELEASE(self.vm))
        self.assertEqual((self._held_units(node), (node / "up/ci-runner-node-7-runner-1.service").exists()), ([], False))
        (node / "hostname").write_text("node-8.zone.c.example-p1.internal\n")
        self.assertFalse(REAL_RELEASE(self.vm), "another VM answered: nothing touched")

    def test_the_switch_off_releases_a_drain_s_units(self):
        cfg, asked = self._nonadmin_cfg(), []
        live.save(self.root / "burst.json", {"held_restarts": {"node-7": NOW}})
        with patch.object(b, "state_dir", lambda: self.root), patch.object(b, "load_config", lambda a: (cfg, Path("cfg"), None)), \
                patch.object(b, "statuses_of", lambda c, a: (copy.deepcopy(self.RUNNING_7), [])), \
                patch.object(live, "save", lambda *a: None), contextlib.redirect_stderr(io.StringIO()) as err, \
                patch.object(nodes, "release_restarts", lambda vm: asked.append(vm["name"])):
            self.assertEqual(live.disarm(b), 0)
        self.assertEqual(asked, ["node-7"])
        self.assertIn("Restart=no", err.getvalue())

    def test_suite_units_are_told_by_the_labels_file_whatever_the_names(self):
        cfg = self._nonadmin_cfg(extra_vm={"runner_prefix": "box"})
        names = ["box"] + ["box-%d" % i for i in range(2, 9)]
        (self.root / "labels.json").write_text(json.dumps(dict({n: ["linux-share"] for n in names}, **{"box-tiny": ["linux-tiny"]})))
        with patch.object(live.time, "time", lambda: NOW), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, False)), \
                patch.object(nodes, "read_units", lambda vm: (True, set(names + ["box-tiny"]))), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 5000):
            rd, _, _, why = live._read_nonadmin(b, cfg, self.RUNNING_7, {})
        self.assertEqual((why, rd["vm_runners"]["node-7"]["suite_up"], rd["suite_names"]), (None, 8, {"node-7": sorted(names)}))

    def test_a_calloff_is_done_once_every_suite_unit_is_up_the_busy_ones_among_them(self):
        for up, suite, want in ((8, (), True), (7, (), False), (4, (), False), (8, self.SUITE_7, True), (7, self.SUITE_7, False)):
            lines = ["ci-runner-node-7-runner.service"] + ["ci-runner-%s.service" % n for n in self.SUITE_7[:up]]
            with patch.object(nodes, "ssh_run", lambda host, script, **kw: (True, lines)):
                self.assertEqual(nodes.calloff_node(self.vm, 8, suite)[0], want, (up, bool(suite)))

    def test_a_lost_host_s_runners_stop_counting_as_idle_while_a_job_they_could_take_waits(self):
        labels = {"off-1": ["linux-share", "linux-heavy", "ARM64"], "off-2": ["linux-tiny"], "off-3": ["linux-share", "linux-heavy"],
                  "node-7-runner-1": ["linux-share", "linux-heavy"]}
        seen = {"off-1": NOW - 1740, "off-2": NOW - 1740, "off-3": NOW - 60}
        heavy = ["self-hosted", "Linux", "ARM64", "linux-heavy"]
        for age, labs, want in ((900, heavy, ["off-2", "off-3"]), (120, heavy, ["off-1", "off-2", "off-3"]),
                                (900, heavy + ["gpu"], ["off-1", "off-2", "off-3"])):
            jobs = [{"labels": labs, "created_at": NOW - age}]
            table, _, kept = nodes.build_runners_table(labels, set(), {}, [self.vm], seen, NOW, jobs=jobs)
            self.assertEqual((sorted(kept), [r["name"] for r in table if r["status"] == "online"]), (want, want), (age, labs))
        # nothing said of a runner: a job of an architecture its labels do not name, or of a pool the config rules out
        seen, x64 = {"off-1": NOW - 1740, "off-4": NOW - 1740}, ["self-hosted", "Linux", "X64", "linux-heavy"]
        for labs, excluded, want in ((x64, ("X64", "macOS"), ["off-1", "off-4"]), (x64, (), ["off-1", "off-4"]),
                                     (heavy, (), ["off-4"]), (["linux-heavy"], (), [])):
            _, _, kept = nodes.build_runners_table(dict(labels, **{"off-4": ["linux-heavy"]}), set(), {}, [self.vm], seen, NOW,
                                                   jobs=[{"labels": labs, "created_at": NOW - 900}], excluded=excluded)
            self.assertEqual(sorted(kept), want, (labs, excluded))
        _, _, kept = nodes.build_runners_table(labels, {"off-1"}, {}, [self.vm], {}, NOW, jobs=[{"labels": heavy, "created_at": NOW - 900}])
        self.assertEqual(kept, {"off-1": NOW}, "a job brings it back")

    def test_pin_node_writes_the_key_under_the_name_ssh_looks_up(self):
        cfgf, kh = self.root / "ssh_cfg", self.root / "known_hosts"
        key = "AAAAC3NzaC1lZDI1NTE5AAAANEW"

        def gcloud(vm, verb, extra=()):
            return 0, key if verb[-1] == "get-guest-attributes" else json.dumps(
                {"status": "RUNNING", "networkInterfaces": [{"accessConfigs": [{"natIP": "198.51.100.7"}]}]})
        for one, two, want in (("  HostKeyAlias pin-a\n", "  hostkeyalias=pin-b\n", ["pin-a", "pin-b"]),
                               ("  HostKeyAlias pin-a\n", "", ["198.51.100.7", "pin-a"]), ("", "", ["198.51.100.7"])):
            cfgf.write_text("Host node-7-ci\n  HostName 198.51.100.1\n%sHost node-7-ops\n%s  HostName 198.51.100.1\n" % (one, two))
            kh.write_text("")
            with patch.object(nodes.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout="", stderr="")):
                ok, ip, said, _ = nodes.pin_node(self.vm, gcloud, ssh_config=cfgf, known_hosts=kh)
            self.assertEqual((ok, ip, "key pinned" in said), (True, "198.51.100.7", True), said)
            self.assertEqual(sorted(x.split()[0] for x in kh.read_text().splitlines()), want)
        cfgf.write_text("Host node-7-ci\n  HostName 198.51.100.1\n  HostKeyAlias *\nHost node-7-ops\n  HostName 198.51.100.1\n")
        self.assertIn("no plain name", nodes.pin_node(self.vm, gcloud, ssh_config=cfgf, known_hosts=kh)[2])

    def test_a_unit_between_two_jobs_reads_up(self):
        node = self._shell()
        for u in node.glob("up/*"):
            u.unlink()
        # systemctl's own filter: a unit is listed when its active or its sub state is one of --state's
        stub = node / "bin/systemctl"
        stub.write_text('#!/bin/sh\nfor a; do case "$a" in --state=*) want=",${a#--state=},";; esac; done\n'
                        'read -r act sub < "$NODE/state"\ncase "$want" in *",$act,"*|*",$sub,"*) '
                        'echo "ci-runner-node-7-runner-1.service loaded $act $sub x";; esac\n')
        for state, up in (("active running", True), ("deactivating stop-sigterm", True), ("inactive auto-restart", True),
                          ("activating auto-restart", True), ("inactive dead", False), ("failed failed", False)):
            (node / "state").write_text(state + "\n")
            self.assertEqual(nodes.read_units(self.vm), (True, {"node-7-runner-1"} if up else set()), state)
            self.assertEqual(nodes._list_active_units("node-7-ops", False, 10), (True, ["node-7-runner-1"] if up else []), state)

    def test_a_budget_unread_for_a_quarter_hour_is_alarmed_and_settles(self):
        state = {}
        for at, rem, due in ((NOW, 0, False), (NOW + 60, None, False), (NOW + 840, 0, False), (NOW + 900, 0, True)):
            live._gh_budget_alarm(state, rem, at, True)
            self.assertEqual(live.GH_BUDGET in state.get("alarms_due", {}), due, at)
        self.assertTrue(live.valid_state(state))
        alarm = state["alarms_due"][live.GH_BUDGET]
        self.assertIn("X-RateLimit-Remaining", alarm)
        self.assertIn("actions/runs?per_page=1", alarm)
        self.assertNotIn("gh api rate_limit", alarm)
        live._gh_budget_alarm(state, 4000, NOW + 960, True)
        self.assertEqual(state, {"alarms_due": {}})

    def test_a_queue_read_in_part_for_an_hour_is_alarmed_once_and_settles(self):
        clock, answer = [NOW], [None]
        with self._world(self._nonadmin_cfg(), {"node-7": {"status": "TERMINATED"}}, {}, clock=clock) as (moves, tick), \
                patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: answer[0]):
            part, whole, unread = ([], set(), None, True), ([], set(), None, False), (None, None, "api down", False)
            for at, got, since, due in ((0, part, NOW, False), (1800, unread, NOW, False), (3540, part, NOW, False),
                                        (3600, part, NOW, True), (3660, part, NOW, True), (3720, whole, None, False),
                                        (3780, part, NOW + 3780, False)):
                clock[0], answer[0] = NOW + at, got
                st = tick()
                self.assertEqual((st.get("queue_partial_since"), live.QUEUE_PARTIAL in st.get("alarms", {})), (since, due), at)
        self.assertFalse(live.valid_state({"queue_partial_since": "x"}))

    def test_a_tick_reads_who_could_take_a_job_from_the_labels_file(self):
        # node-7 sleeps, so the table lists no runner of it; off-1's host went away 25 min ago
        cfg = self._nonadmin_cfg()
        (self.root / "labels.json").write_text(json.dumps({n: ["linux-share", "linux-heavy"] for n in ("node-7-runner-1", "off-1")}))
        for extra, want in (([], (1, 0)), (["gpu"], (0, 1))):
            jobs = [{"labels": ["self-hosted", "Linux", "linux-heavy"] + extra, "created_at": NOW - 600}]
            with patch.object(live.time, "time", lambda: NOW), \
                    patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (jobs, set(), None, False)), \
                    patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 5000):
                rd, _, _, why = live._read_nonadmin(b, cfg, {"node-7": {"status": "TERMINATED"}}, {"seen": {"off-1": NOW - 1500}})
            self.assertIsNone(why)
            self.assertEqual((rd["qh"], rd["off_heavy_on"]), want, extra)

    def test_a_tick_alarms_a_budget_that_does_not_read(self):
        clock = [NOW]
        with self._world(self._nonadmin_cfg(), {"node-7": {"status": "TERMINATED"}}, {}, clock=clock) as (moves, tick), \
                patch.object(nodes, "read_gh_rate_limit", lambda r, auth=None: 0):
            for at, want in ((NOW, False), (NOW + 900, True)):
                clock[0] = at
                self.assertEqual(live.GH_BUDGET in tick().get("alarms", {}), want)

    def test_drain_pins_past_the_ticks_bar_wait_a_tick_uncooled(self):
        cfg, clock = self._two_vm_cfg(), [NOW]
        for budget, want in ((False, (["node-7"], ["node-7"], set())), (True, (["node-7", "node-8"], ["node-7", "node-8"], {"node-8"}))):
            v = rule.Verdict()
            v.drains, v.state, clock[0] = ["node-7", "node-8"], {"draining": {"node-7": NOW, "node-8": NOW}}, NOW

            def slow(vm, gc, **kw):
                clock[0] += 100
                return True, "198.51.100.7", "ok", False
            with patch.object(live.time, "time", lambda: clock[0]), patch.object(nodes, "pin_node", slow), \
                    patch.object(live, "TICK_T0", NOW), contextlib.redirect_stderr(io.StringIO()):
                failed = live._run_ssh_drains(b, cfg, {}, v, {}, set(), True, NOW, budget=budget)
            self.assertEqual((v.drains, sorted(v.state["draining"]), failed), want)
            self.assertEqual(v.state.get("cool_until", {}), {}, "no failure: nothing cools")

    def test_a_held_vm_whose_calloff_fails_is_alarmed_until_it_goes_through(self):
        cfg, state, answer = self._nonadmin_cfg(extra_vm={"held": True}), {}, [False]
        with patch.object(nodes, "calloff_node", lambda vm, size, suite: (answer[0], "read 1 suite units, want >= 8")), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (True, "198.51.100.7", "ok", False)), \
                contextlib.redirect_stderr(io.StringIO()):
            for ok in (False, True):
                answer[0] = ok
                v = rule.Verdict()
                v.undrains, v.state = ["node-7"], {"draining": {}, "boot_at": {}, "minup_at": {}, "cool_until": {}}
                live._run_ssh_drains(b, cfg, state, v, {}, set(), True, NOW)
                live._held_calloff_settled(cfg, state, v)
                self.assertEqual(live.HELD_CALLOFF + "node-7" in state.get("alarms_due", {}), not ok)
        self.assertEqual(state["alarms_due"], {})

    def test_a_drain_given_up_again_and_again_is_alarmed_after_an_hour_and_settles(self):
        # pin and hold pass each time and every step fails (a podman exec that hangs), on an empty queue
        key, failed = live.DRAIN_FAILING + "node-7", {"ok": False, "drained": False, "stopped": [], "units_up": None, "reason": "hung"}
        for end in ("drained", "called off", "down", "back at work"):
            clock, step, jobs, sts, asked = [NOW], [failed], [], copy.deepcopy(self.RUNNING_7), []
            state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                     "rule": {"need_hist": [[NOW - 900, 0], [NOW - 60, 0]]}}
            with self._world(self._nonadmin_cfg(), sts, state, up=self.SUITE_7, clock=clock) as (moves, tick), \
                    patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (jobs, set(), None, False)), \
                    patch.object(nodes, "release_restarts", lambda vm: True), \
                    patch.object(nodes, "calloff_node", lambda vm, size, suite: (asked.append(vm["name"]) or True, "up")), \
                    patch.object(nodes, "drain_step", lambda vm, *a, **kw: step[0]):
                def until(done):
                    for _ in range(90):
                        st = tick()
                        if done(st):
                            return st, (clock[0] - NOW) // 60
                        clock[0] += 60
                    self.fail("90 minutes went by: " + end)
                st, at = until(lambda st: key in st.get("alarms", {}))
                self.assertTrue(60 <= at <= 80, at)
                self.assertTrue(live.valid_state(st))
                if end in ("drained", "called off"):
                    until(lambda st: "node-7" in st["rule"]["draining"])
                if end == "drained":
                    step[0] = {"ok": True, "drained": True, "stopped": [], "units_up": 0, "reason": "drained"}
                elif end == "down":
                    sts["node-7"] = {"status": "TERMINATED"}
                else:
                    jobs[:] = [{"labels": ["self-hosted", "Linux", "linux-heavy"], "created_at": clock[0]}] * 8
                clock[0] += 60
                st = tick()
            self.assertEqual((st["drain_failing"], key in st["alarms"], moves, asked),
                             ({}, False, ["stop node-7"] if end == "drained" else [], ["node-7"] if end == "called off" else []), end)
        self.assertFalse(live.valid_state({"drain_failing": {"node-7": "x"}}))

    def test_a_held_vm_only_let_down_is_not_put_to_drain_by_a_failed_calloff(self):
        key = live.HELD_CALLOFF + "node-7"
        for was in ({}, {"node-7": NOW - 300}):
            clock = [NOW]
            state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                     "rule": {"let_down": {"node-7": NOW - 300}, "draining": was}}
            with self._world(self._nonadmin_cfg(extra_vm={"held": True}), self.RUNNING_7, state, up=self.SUITE_7[:4], clock=clock) as (
                    moves, tick), patch.object(nodes, "release_restarts", lambda vm: True), \
                    patch.object(nodes, "calloff_node", lambda vm, size, suite: (False, "ssh failed")):
                for _ in range(2):   # the alarm stands while a call-off is owed, whichever mark says so
                    st = tick()
                    self.assertEqual((st["rule"]["draining"], list(st["rule"]["let_down"]), key in st["alarms"], moves),
                                     (was, ["node-7"], True, []))
                    clock[0] += 60

    def test_a_hold_s_marks_are_on_disk_before_its_ssh(self):
        class Killed(BaseException):
            pass

        def hold(vm, **kw):
            raise Killed
        state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"},
                 "rule": {"need_hist": [[NOW - 900, 0], [NOW - 60, 0]]}}
        clock, asked = [NOW], []
        jobs = [{"labels": ["self-hosted", "Linux", "linux-heavy"], "created_at": NOW}] * 8
        with self._world(self._nonadmin_cfg(), self.RUNNING_7, state, up=self.SUITE_7, clock=clock) as (moves, tick), \
                patch.object(nodes, "release_restarts", lambda vm: asked.append(vm["name"]) or True):
            with patch.object(nodes, "hold_restarts", hold), self.assertRaises(Killed):
                tick()
            st = json.loads((self.root / "burst.json").read_text())
            self.assertEqual((st["held_restarts"], st["rule"]["let_down"], st["rule"].get("draining", {})),
                             ({"node-7": NOW}, {"node-7": NOW}, {}))
            clock[0] += 60
            with patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: (jobs, set(), None, False)):
                st = tick()   # work came: no drain, so the drop-ins the killed tick may have written come off
        self.assertEqual((asked, st["held_restarts"], st["rule"]["draining"], moves), (["node-7"], {}, {}, []))

    def test_the_keepalive_begins_no_drain_on_a_queue_read_in_part(self):
        state = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"}, "keeping": ["node-7"],
                 "keepalive_attempt": {"node-7": NOW - 3600}}
        for partial in (True, False):
            with self._world(self._nonadmin_cfg(), self.RUNNING_7, copy.deepcopy(state), up=self.SUITE_7 + ["node-7-runner"]) as (moves, tick), \
                    patch.object(nodes, "read_github_queue", lambda r, auth=None, cap=None: ([], set(), None, partial)), \
                    patch.object(nodes, "drain_step", lambda vm, *a, **kw: {
                        "ok": True, "drained": False, "stopped": [], "units_up": 9, "reason": "x"}):
                st = tick()
            self.assertEqual((list(st["rule"]["draining"]), st["keeping"], moves), ([], ["node-7"], []) if partial else (["node-7"], [], []))

    @contextlib.contextmanager
    def _guarded(self, word="drain", up=None, state=None, queue=(), ceiling=100, more=()):
        """Ticks under the spend guard: node-7 is account A's, which reads w.word (run, hold, drain or stop), node-8, asleep,
        B's, which reads w.other; with WORD None no guard is passed. MORE are idle VMs of A's. w.up holds node-7's units, w.workers those with
        a job; a hold on one of w.hang takes 40 s and fails, a step of one of w.silent 25 s. w.calls lists each hold, unit stop, release, call-off and power
        move in the order sent."""
        cfg = self._two_vm_cfg(month_ceiling_usd=ceiling, bars={"boot_s": 300, "start_wait_s": 0, "cool_min": 30})
        old = {"status": "RUNNING", "last_start": NOW - 7200, "ip": "198.51.100.7"}
        cfg["vms"] += [dict(cfg["vms"][0], name=n, instance=n, alias=n + "-ci", ops_alias=n + "-ops", runner_prefix=n + "-runner")
                       for n in more]
        w = SimpleNamespace(cfg=cfg, word=word, up=set(self.TWO if up is None else up), workers=set(), calls=[], clock=[NOW], ssh=True,
                            account=dict({n: "A" for n in more}, **{"node-7": "A", "node-8": "B"}), hang=set(), silent=set(), unguarded=False, other="run",
                            sts=dict({n: dict(old) for n in more}, **{"node-7": old, "node-8": {"status": "TERMINATED"}}), reads=[], code=(0, "{}"), alarms={})
        real = live.tick_locked

        def guard_of(cfg, sts, state, now):
            if w.unguarded:
                return None
            accounts = {x: {"state": "run" if at == "hold" else at, "hold": at != "run", "reasons": [], "allowed_vcpus": 96,
                            "usable_usd": 900, "allowance_usd_per_hour": 0} for x, at in (("A", w.word), ("B", w.other))}
            vms = {rule.where(vm): {"account": w.account.get(vm["name"]), "up": (sts[vm["name"]] or {}).get("status") != "TERMINATED",
                                    "vcpus": 8, "region": "us-east4" if vm["name"] == "node-8" else "us-east5",
                                    "usd_per_hour": .1, "run_h": .5} for vm in cfg["vms"]}
            return burst_limits.Guard({"vms": w.account, "drain": {}}, {"accounts": accounts, "vms": vms, "month": {"enforced": False}},
                                      cfg, state.get("guard_stops") or {})

        def ssh(host, script, **kw):
            n = host.replace("-ops", "")
            if not w.ssh:
                return "fail", []
            if script == "hostname":
                w.calls.append("step " + n) if w.steps else None
                if n in w.silent:
                    w.clock[0] += 25
                    return "timeout", []
                return "ok", [n]
            if "drain.conf && systemctl" in script:
                w.calls.append("release " + n)
                return "ok", ["released"]
            if script.endswith(nodes.HOLD_RESTARTS):
                w.calls.append("hold " + n)
                if n in w.hang:
                    w.clock[0] += 40
                    return "fail", []
                return "ok", ["held"]
            unit = script.partition("podman exec ci-runner-")[2].partition(" ")[0]
            if unit in w.workers:
                return "ok", ["busy"]
            if unit:
                w.calls.append("unit-stop " + unit)
                w.up.discard(unit)
                return "ok", ["stopped"]
            return "ok", ["ci-runner-%s.service" % u for u in sorted(w.up) if n == "node-7"] if script == nodes.LIST_UNITS else []

        def gcloud(vm, verb, extra=()):
            # the guard's promise, asked of every case here: each stop has its units held in its own tick, and not let go since
            last = [c for c in w.calls if c in [x + " " + vm["name"] for x in ("hold", "release", "calloff")]][-1:]
            bad = verb[-1] == "stop" and w.word and not w.unguarded and last != ["hold " + vm["name"]]
            w.calls.append(("unheld " if bad else "") + verb[-1] + " " + vm["name"])
            return w.code

        def github(repo, auth=None, cap=None):   # w.reads: (busy, error, partial) of the next reads, else all quiet and whole
            busy, err, partial = w.reads.pop(0) if w.reads else (set(), None, False)
            return [{"id": i, "status": "queued", "age_s": 60, "labels": ["linux-share", "linux-heavy"]} for i in w.queue], busy, err, partial

        w.queue, w.steps = queue, False
        start = {"bill": {"at": NOW - 60, "running": ["node-7"]}, "addresses": {"node-7": "198.51.100.7"}}
        def unmarked(a, ledger=False):   # the closed road stands before a marked state; these cases are of the tick behind it
            contents, errors, rows = stubbed_inputs(a, ledger)
            return dict(contents, state=None), errors, rows
        with self._world(cfg, w.sts, dict(start, **(state or {})), clock=w.clock) as (_, tick), \
                patch.object(live, "tick_locked", lambda b_, c, a, snap: real(b_, c, a, *([guard_of] if word else [None, snap]))), \
                patch.object(b, "inputs", unmarked if word else stubbed_inputs), \
                patch.object(live, "alarm", lambda b_, st, key, body, **kw: (
                    w.alarms.update({key: body}), st.setdefault("alarms", {}).update({key: NOW}))), \
                patch.object(nodes, "read_units", lambda vm: (w.ssh and vm["name"] not in w.silent, set(w.up) if vm["name"] == "node-7" else set())), \
                patch.object(nodes, "ssh_try", ssh), patch.object(nodes, "hold_restarts", REAL_HOLD), \
                patch.object(nodes, "release_restarts", REAL_RELEASE), patch.object(b, "gcloud", gcloud), \
                patch.object(nodes, "calloff_node", lambda vm, *a: (w.calls.append("calloff " + vm["name"]), (True, ""))[1]), \
                patch.object(nodes, "read_github_queue", github), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            def step(seconds=60):
                w.calls.clear()
                began = w.clock[0]
                w.state = tick()
                w.took = w.clock[0] - began
                w.clock[0] += seconds
                return list(w.calls)
            w.tick = step
            yield w

    TWO = ["node-7-runner-1", "node-7-runner-2"]
    HOLD = ["hold node-7"]
    STOP = ["hold node-7", "stop node-7"]   # the rule's own: held and read empty again in its own tick

    def test_guard_a_drain_waits_for_each_job_and_both_passes_stop_only_an_empty_vm(self):
        for word in ("drain", "stop"):
            with self._guarded(word) as w:
                w.workers = {self.TWO[1]}   # GitHub lists no busy runner; its Worker says otherwise
                self.assertEqual(w.tick(), self.HOLD * 2 + ["unit-stop " + self.TWO[0]])
                for _ in range(100):   # past drain_max_min
                    self.assertEqual(w.tick(), self.HOLD)
                self.assertEqual((list(w.state["rule"]["draining"]), w.state["rule"]["cool_until"]), (["node-7"], {}))
                self.assertIn("goes on draining under the spend guard", w.alarms[live.DRAIN_STUCK + "node-7"])
                w.workers, w.queue = set(), [1] * 8   # the tail pass, or before the other account's start for a stop
                steps, starts, stop = self.HOLD + ["unit-stop " + self.TWO[1]], ["start node-8"], ["stop node-7"]
                self.assertEqual(w.tick(), steps + stop + starts if word == "stop" else starts + steps + stop)
        with self._guarded(up=[], state={"rule": {"draining": {"node-7": NOW - 60}}}) as w:
            self.assertEqual(w.tick(), self.STOP, "the rule's own pass: its units read empty")
        with self._guarded(up=[]) as w:
            self.assertEqual(w.tick(), self.HOLD * 2 + ["stop node-7"], "one found empty is held before it stops")

    def test_guard_no_ceiling_or_lost_ledger_stops_a_busy_vm(self):
        for rows in ('{"at": %d, "usd": 500}\n' % NOW, '{"at": 1}\n{}\n'):
            with self._guarded("stop", ceiling=1) as w:
                w.workers = set(self.TWO)
                b.ledger_file().write_text(rows)
                for _ in range(4):
                    self.assertNotIn("stop node-7", w.tick())
                self.assertEqual(w.up, set(self.TWO))
                if "500" not in rows:
                    self.assertIn("no VM starts until it reads", w.alarms["spend unread"])
                b.ledger_file().unlink()
        with self._guarded("stop", up=[], ceiling=1, state={"rule": {"draining": {"node-7": NOW - 60}}}) as w:
            live.append(b.ledger_file(), {"at": NOW, "usd": 500})
            w.reads = [(set(), None, False), ({self.TWO[0]}, None, False)]
            self.assertEqual((w.tick(), w.tick()), (self.HOLD, self.STOP), "past the ceiling too a busy reread holds the stop")

    def test_guard_a_lost_or_short_queue_read_keeps_the_drain_and_alarms_the_wait(self):
        whole, lost, short, busy = (set(), None, False), (None, "gh failed", False), (set(), None, True), ({self.TWO[0]}, None, False)
        on = {"rule": {"draining": {"node-7": NOW - 60}}}
        for reads, sent in (([lost], []), ([short], self.HOLD), ([whole, lost], self.HOLD), ([whole, short], self.HOLD), ([whole, busy], self.HOLD)):
            with self._guarded(up=[], state=copy.deepcopy(on)) as w:
                w.reads = list(reads)
                self.assertEqual((w.tick(), w.state["rule"]["draining"]), (sent, {"node-7": NOW - 60}), reads)
                self.assertEqual((w.state["rule"]["expected_stops"], w.tick()), ([], self.STOP), reads)
        with self._guarded("stop") as w:
            w.reads = [short]
            self.assertEqual((w.tick(), w.up), (self.HOLD * 2, set(self.TWO)), "a short read stops no unit before the starts either")
        with self._guarded(up=[], state=copy.deepcopy(on)) as w:
            for _ in range(95):
                w.reads = [short]
                self.assertEqual(w.tick(), self.HOLD)
            self.assertIn("did not read whole", w.alarms[live.DRAIN_STUCK + "node-7"])
            self.assertEqual(w.state["rule"]["draining"], {"node-7": NOW - 60})

    def test_guard_hung_vms_keep_neither_their_account_s_nor_the_other_s_waiting(self):
        for word in ("drain", "stop"):
            with self._guarded(word, up=[], more=("node-4", "node-5", "node-6", "node-9"), queue=[1] * 8) as w:
                w.hang = {"node-4", "node-5", "node-6"}
                seen = [w.tick()]
                for _ in range(5):
                    seen.append(w.tick())
                    self.assertLess(w.took, live.DEADLINE)
                for want in ("stop node-7", "stop node-9", "start node-8"):
                    self.assertIn(want, sum(seen[:3], []), word)
                for n in w.hang:
                    self.assertTrue(any("hold " + n in calls for calls in seen[3:]), "each is still tried in its turn")
                    self.assertNotIn("stop " + n, sum(seen, []))
                w.hang = set()
                self.assertIn("stop node-5", sum((w.tick() for _ in range(3)), []))
        with self._guarded(up=[], more=("node-9",)) as w:   # never reached inside the tick: said after an hour
            read = nodes.read_github_queue
            with patch.object(nodes, "read_github_queue", lambda *a, **kw: (w.clock.__setitem__(0, w.clock[0] + 100), read(*a, **kw))[1]):
                for _ in range(30):
                    self.assertNotIn("stop node-9", w.tick())
            self.assertIn("node-9 stays up and billed", w.alarms[live.DRAIN_REFUSED + "node-9"])

    @contextlib.contextmanager
    def _slow_read(self, w, seconds):
        read = nodes.read_github_queue
        with patch.object(nodes, "read_github_queue", lambda *a, **kw: (w.clock.__setitem__(0, w.clock[0] + seconds), read(*a, **kw))[1]):
            yield

    @contextlib.contextmanager
    def _slow_ssh(self, w, call, hangs=(), busy=None):
        """Each ssh call takes CALL s of its limit; HANGS never answer; BUSY's units, {name: [unit]}, all hold a job."""
        ssh = nodes.ssh_try

        def slow(host, script, timeout=25, **kw):
            n = host.replace("-ops", "")
            out = n in hangs or call > timeout
            w.clock[0] += timeout if out else call
            if out:
                return "timeout", []
            if n in (busy or {}) and script == nodes.LIST_UNITS:
                return "ok", ["ci-runner-%s.service" % u for u in busy[n]]
            return ("ok", ["busy"]) if n in (busy or {}) and "podman exec" in script else ssh(host, script, **kw)
        with patch.object(nodes, "ssh_try", slow), patch.object(time, "monotonic", lambda: w.clock[0]):
            yield

    def test_guard_a_tick_killed_in_a_retry_s_hold_leaves_no_drain(self):
        with self._guarded(up=[]) as w:
            w.hang = {"node-7"}
            self.assertEqual(w.tick(), self.HOLD)
            with patch.object(nodes, "hold_restarts", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                w.tick()
            self.assertEqual(json.loads(b.state_file(False).read_text())["rule"]["draining"], {})
            w.hang = set()
            self.assertEqual((w.tick(), list(w.state["rule"]["draining"])), (self.HOLD, ["node-7"]), "held before it may stop")
            self.assertEqual(w.tick(), self.STOP)

    def test_guard_a_stop_cut_from_its_tick_was_never_sent(self):
        on = {"rule": {"draining": {"node-7": NOW - 60}}}
        for word, sent in (("drain", self.STOP), ("run", ["calloff node-7"])):
            with self._guarded(up=[], state=copy.deepcopy(on)) as w:
                with self._slow_read(w, live.DEADLINE + 1):
                    self.assertEqual(w.tick(), [])
                self.assertEqual((w.state["rule"]["expected_stops"], w.state["rule"]["stop_at"], w.state["rule"]["draining"]),
                                 ([], {}, {"node-7": NOW - 60}))
                w.word, w.queue = word, [1] * 8 if word == "run" else []
                self.assertEqual((w.tick(), list(w.state["guard_stops"])), (
                    sent, [rule.where(w.cfg["vms"][0])] if word == "drain" else []), word)
        with self._guarded(up=[], state=copy.deepcopy(on)) as w:   # nor stepped again in the tick that let it go
            loads = iter([(w.cfg, Path("cfg"), None)] * 2)
            with patch.object(b, "load_config", lambda a: next(loads, ({}, Path("cfg"), None))):
                self.assertEqual((w.tick(), w.state["rule"]["draining"]), (self.HOLD, {"node-7": NOW - 60}))

    def test_guard_a_vm_read_down_is_not_marked_as_stopping(self):
        for mins in (1, 80, 180):
            at = NOW - mins * 60
            with self._guarded(up=[], state={"rule": {"expected_stops": ["node-7"], "stop_at": {"node-7": at}}}) as w:
                w.sts["node-7"] = {"status": "TERMINATED"}
                self.assertEqual((w.tick(), w.state["guard_stops"], w.alarms), ([], {}, {}), mins)

    def test_guard_no_vm_stops_in_its_boot_s_grace_or_on_a_hold_of_an_earlier_boot(self):
        sent = {"rule": {"expected_stops": ["node-7"], "stop_at": {"node-7": NOW - 700}}}
        drain = {"rule": {"draining": {"node-7": NOW - 700}}}
        for word in ("drain", "stop"):
            for state in ({}, drain, sent, dict(sent, guard_stops={"example-p1/us-east5-a/node-7": NOW - 700})):
                with self._guarded(word, up=[], state=copy.deepcopy(state)) as w:   # booting: no unit up is yet to start
                    w.sts["node-7"]["last_start"] = NOW - 20
                    self.assertEqual((w.tick(), w.state["guard_stops"]), (self.HOLD * 2, {}))
                    for _ in range(3):
                        self.assertEqual(w.tick(), self.HOLD)
                    self.assertIn("stop node-7", w.tick() + w.tick())
                with self._guarded(word, up=[], state=copy.deepcopy(state)) as w:   # up for longer: held anew, then stopped
                    w.sts["node-7"]["last_start"] = NOW - 400
                    self.assertEqual(w.tick(), self.HOLD * 2 + ["stop node-7"])
        for state in ({"rule": {"draining": {"node-7": NOW - 60}}}, sent):   # on its way up: held, and never stopped there
            for status in ("STAGING", "PROVISIONING", "REPAIRING"):
                with self._guarded("stop", up=[], state=copy.deepcopy(state)) as w:
                    w.sts["node-7"] = {"status": status}
                    self.assertNotIn("stop node-7", w.tick() + w.tick(), status)
                    w.sts["node-7"] = {"status": "RUNNING", "last_start": NOW + 100, "ip": "198.51.100.7"}
                    self.assertEqual(w.tick(), self.HOLD * 2, "a new boot: held anew")
        with self._guarded("run", up=[], state=copy.deepcopy(sent)) as w:   # started by hand on a healthy account
            w.sts["node-7"]["last_start"] = NOW - 20
            self.assertEqual((w.tick(), w.state["rule"]["draining"], w.state["rule"]["expected_stops"]), ([], {}, []))
        with self._guarded("run", up=[], state={"requests": {"node-7": NOW - 1000}}) as w:   # up late: its grace starts there
            w.sts["node-7"] = {"status": "STAGING"}
            w.tick()
            self.assertEqual(list(w.state["dead"]), ["node-7"])
            w.sts["node-7"] = {"status": "RUNNING", "last_start": w.clock[0] - 10, "ip": "198.51.100.7"}
            for _ in range(4):
                self.assertEqual(w.tick(), [])
            self.assertIn("stop node-7", w.tick() + w.tick())

    def test_guard_silent_vms_keep_no_step_and_no_first_hold_waiting(self):
        quiet = ["node-3", "node-4", "node-5", "node-6"]
        rec = {"rule": {"draining": {n: NOW - 60 for n in quiet + ["node-7"]}},
               "drain_unreach_since": {n: NOW - 60 for n in quiet + ["node-7"]},
               "drain_refused": {"node-9": NOW - 60}, "drain_tried": {"node-9": NOW - 60}}
        for word in ("drain", "stop"):
            for read_s in (0, 20, 50):
                with self._guarded(word, state=copy.deepcopy(rec), more=quiet + ["node-9"]) as w, self._slow_read(w, read_s):
                    w.silent, w.steps, seen = set(quiet), True, []   # node-7 answers again, node-9 its hold
                    for _ in range(8):
                        seen += w.tick()
                        self.assertLess(w.took, live.ALARMS_BY)
                    for want in ["stop node-7", "stop node-9"] + ["step " + n for n in quiet]:
                        self.assertIn(want, seen, (word, read_s))

    def test_guard_steps_that_do_not_all_fit_in_a_tick_take_turns(self):
        more = ["node-%d" % i for i in range(20, 32)]
        on = {"rule": {"draining": {n: NOW - 60 for n in more + ["node-7"]}}}
        for word in ("drain", "stop"):
            with self._guarded(word, more=more, state=copy.deepcopy(on)) as w:
                steps = []
                with patch.object(nodes, "drain_step", lambda vm, *a, **kw: steps.append(vm["name"]) or w.clock.__setitem__(
                        0, w.clock[0] + 9) or {"ok": True, "drained": False, "stopped": [], "units_up": 1, "reason": "x"}), \
                        patch.object(nodes, "read_units", lambda vm: (True, {vm["name"] + "-runner-1"})):
                    w.tick(), w.tick()
                self.assertEqual(set(steps), set(on["rule"]["draining"]), word)
            for read_s in (68.4, 72.6, 80.3):   # the step of one that hangs is cut just short of the bar, never at it
                with self._guarded(word, more=["node-5"], state={"rule": {"draining": {"node-5": NOW - 60, "node-7": NOW - 60}}}) as w, \
                        self._slow_read(w, read_s):
                    ssh, seen = nodes.ssh_try, []
                    with patch.object(nodes, "read_units", lambda vm: (True, set(w.up) if vm["name"] == "node-7" else {"node-5-runner-1"})), \
                            patch.object(time, "monotonic", lambda: w.clock[0]), \
                            patch.object(nodes, "ssh_try", lambda host, script, timeout=25, **kw: ssh(host, script, **kw) if host != "node-5-ops" else (
                                w.clock.__setitem__(0, w.clock[0] + timeout + .02), ("timeout", []))[1]):
                        for _ in range(6):
                            seen += w.tick()
                    self.assertIn("stop node-7", seen, (word, read_s))

    def test_guard_a_stopping_account_s_steps_leave_turns_to_a_draining_one(self):
        more = ["node-%d" % i for i in range(20, 34)]
        with self._guarded("stop", more=more, state={"rule": {"draining": {n: NOW - 60 for n in more + ["node-7"]}}}) as w:
            w.other, steps = "drain", []
            w.account.update({"node-32": "B", "node-33": "B"})
            with patch.object(nodes, "drain_step", lambda vm, *a, **kw: steps.append(vm["name"]) or w.clock.__setitem__(
                    0, w.clock[0] + 9) or {"ok": True, "drained": False, "stopped": [], "units_up": 1, "reason": "x"}), \
                    patch.object(nodes, "read_units", lambda vm: (True, {vm["name"] + "-runner-1"})):
                w.tick()
                self.assertFalse({"node-32", "node-33"} & set(steps[:6]), "the stopping account's go before the starts")
                w.tick(), w.tick()
            self.assertEqual(set(steps), {*more, "node-7"})

    @contextlib.contextmanager
    def _busy_steps(self, w, busy, call):
        """The real drain steps on the tick's clock, CALL seconds an ssh call: each of BUSY keeps one unit with a job up."""
        ssh = nodes.ssh_try

        def slow(host, script, **kw):
            n = host.replace("-ops", "")
            w.clock[0] += call
            if n in busy and script == nodes.LIST_UNITS:
                return "ok", ["ci-runner-%s-runner-1.service" % n]
            return ("ok", ["busy"]) if n in busy and "podman exec" in script else ssh(host, script, **kw)
        with patch.object(nodes, "ssh_try", slow), patch.object(time, "monotonic", lambda: w.clock[0]), \
                patch.object(nodes, "read_units", lambda vm: (True, {vm["name"] + "-runner-1"} if vm["name"] in busy else set(
                    w.up) if vm["name"] == "node-7" else set())):
            yield

    def test_guard_busy_steps_that_fill_each_tick_leave_a_turn_to_every_other(self):
        busy = ["node-%d" % i for i in range(20, 32)]
        for word in ("drain", "stop"):   # node-7 gave no answer once, node-5's first hold failed: both answer now
            was = {n: NOW - 60 for n in busy + ["node-7"]}
            with self._guarded(word, more=busy + ["node-5"], state={
                    "rule": {"draining": dict(was)}, "held_restarts": dict(was), "drain_unreach_since": {"node-7": NOW - 60},
                    "drain_refused": {"node-5": NOW - 60}, "drain_tried": {"node-5": NOW - 60}}) as w, \
                    self._busy_steps(w, busy, 1.3), self._slow_read(w, 25.4):
                seen = sum((w.tick() for _ in range(8)), [])
                self.assertLessEqual({"stop node-7", "hold node-5"}, set(seen), word)
            with self._guarded(word, more=busy, state={"rule": {"draining": dict(was)}, "held_restarts": dict(was)}) as w, \
                    self._busy_steps(w, busy, 1.3), self._slow_read(w, 25.4):
                w.account["node-7"] = "B"   # the healthy account's ordinary drain
                self.assertIn("stop node-7", sum((w.tick() for _ in range(8)), []), word)

    def test_guard_a_vm_set_aside_is_held_anew_once_it_is_withdrawn(self):
        for cut in (False, True):   # its call-off fails, so its drop-ins come off, or may have when that ssh is cut
            with self._guarded("run", up=[], state={"rule": {"draining": {"node-7": NOW - 60}}, "held_restarts": {"node-7": NOW - 60}}) as w, \
                    patch.object(nodes, "calloff_node", lambda vm, *a: (False, "read 0 suite units")):
                w.cfg["vms"][0]["held"] = True
                with patch.object(nodes, "release_restarts", side_effect=KeyboardInterrupt) if cut else contextlib.nullcontext():
                    try:
                        w.tick()
                    except KeyboardInterrupt:
                        pass
                saved = json.loads(b.state_file(False).read_text())["rule"]
                self.assertEqual((saved["draining"], list(saved["let_down"])), ({}, ["node-7"]))
                w.word = "drain"
                seen = w.tick() + w.tick()
                self.assertEqual((seen[0], seen[-1]), ("hold node-7", "stop node-7"))

    def test_guard_a_call_off_that_fails_leaves_no_drain_to_stop_on(self):
        on = {"rule": {"draining": {"node-7": NOW - 60}}, "held_restarts": {"node-7": NOW - 60}}
        for held, killed, read_s in ((True, True, 0), (False, True, 0), (False, False, 70), (False, False, 90)):
            with self._guarded("run", up=[], state=copy.deepcopy(on), queue=[1] * 24) as w:
                if held:
                    w.cfg["vms"][0]["held"] = True

                def calloff(vm, *a):   # its script takes the drop-ins off first
                    w.calls.append("calloff node-7")
                    w.clock[0] += 30
                    if killed:
                        raise KeyboardInterrupt
                    return False, "ssh failed"
                with patch.object(nodes, "calloff_node", calloff), self._slow_read(w, read_s):
                    with self.assertRaises(KeyboardInterrupt) if killed else contextlib.nullcontext():
                        w.tick()
                self.assertIn("calloff node-7", w.calls) if killed else None
                saved = json.loads(b.state_file(False).read_text())["rule"]
                self.assertEqual((saved["draining"], list(saved["let_down"])), ({}, ["node-7"]), (held, killed, read_s))
                w.word, w.queue = "drain", []
                seen = w.tick() + w.tick()
                self.assertEqual((seen[0], seen[-1]), ("hold node-7", "stop node-7"), (held, killed, read_s))

    def test_guard_no_call_off_goes_out_on_a_tick_that_did_not_save(self):
        on = {"rule": {"draining": {"node-7": NOW - 60}}, "held_restarts": {"node-7": NOW - 60}}
        with self._guarded("run", up=[], state=on, queue=[1] * 24) as w, patch.object(
                nodes, "calloff_node", lambda vm, *a: w.calls.append("calloff " + vm["name"]) or (False, "ssh failed")):
            with patch.object(live, "save", side_effect=OSError("disk full")):
                self.assertEqual(w.tick(), [], "its drop-ins stay on, as the disk still has its drain")
            self.assertEqual(w.tick()[0], "calloff node-7", "tried again on the next tick, not cooled")
            w.word, w.queue = "drain", []
            self.assertEqual(w.tick()[0], "hold node-7")

    def test_guard_a_call_off_after_a_stop_that_did_not_take_leaves_no_stop_on_record(self):
        for killed in (True, False):
            with self._guarded("run", up=[], state={"rule": {"draining": {"node-7": NOW - 60}}}) as w:
                w.code = (1, "denied")
                self.assertEqual([w.tick(), w.tick(), w.tick()][0], self.STOP)
                w.queue = [1] * 24
                with patch.object(nodes, "calloff_node", side_effect=KeyboardInterrupt if killed else None,
                                  return_value=(False, "ssh failed")) as calloff:
                    with self.assertRaises(KeyboardInterrupt) if killed else contextlib.nullcontext():
                        w.tick()
                self.assertEqual(calloff.call_count, 1)
                saved = json.loads(b.state_file(False).read_text())["rule"]
                self.assertEqual((saved["draining"], saved["expected_stops"], saved["stop_at"], list(saved["let_down"])),
                                 ({}, [], {}, ["node-7"]), killed)
                w.word, w.queue, w.code = "drain", [], (0, "{}")
                seen = w.tick() + w.tick()
                self.assertEqual((seen[0], seen[-1]), ("hold node-7", "stop node-7"), killed)

    def test_guard_whatever_took_the_drop_ins_off_a_stop_holds_the_units_first(self):
        on = {"rule": {"draining": {"node-7": NOW - 60}, "let_down": {"node-7": NOW - 60}}, "held_restarts": {"node-7": NOW - 60}}
        with self._guarded("hold", up=[], state=copy.deepcopy(on)) as w:   # a release on a tick that did not save
            w.cfg["vms"][0]["held"] = True
            with patch.object(live, "save", side_effect=OSError("disk full")):
                self.assertEqual(w.tick(), ["release node-7"])
            w.cfg["vms"][0]["held"], w.word = False, "drain"
            self.assertEqual(w.tick(), self.STOP)
        with self._guarded("run", up=[], state=copy.deepcopy(on)) as w:   # the owner's hold beside a stop just sent
            self.assertEqual(w.tick(), self.STOP)
            w.cfg["vms"][0]["held"] = True
            self.assertEqual(w.tick(), [], "that stop would outlive a call-off")
            w.word = "drain"
            self.assertEqual([w.tick(), w.tick()][-1], self.STOP)
        with self._guarded(up=[], state=copy.deepcopy(on)) as w:   # a unit came up since the tick read them: its job goes on
            read, unit = nodes.drain_step, self.TWO[0]
            with patch.object(nodes, "drain_step", lambda *a, **kw: (w.up.add(unit), w.workers.add(unit), read(*a, **kw))[2]):
                self.assertNotIn("stop node-7", w.tick())
            self.assertEqual((w.state["rule"]["draining"], w.state["rule"]["expected_stops"]), ({"node-7": NOW - 60}, []))

    def test_guard_a_step_the_others_left_no_time_is_no_turn(self):
        quiet = ["node-%d" % i for i in range(20, 29)]
        was = {n: NOW - 600 + i for i, n in enumerate(quiet + ["node-7"])}
        with self._guarded("stop", more=quiet, state={"rule": {"draining": dict(was)}, "held_restarts": dict(was)}) as w:
            with self._slow_ssh(w, 2, hangs=quiet), self._slow_read(w, 55), patch.object(
                    nodes, "read_units", lambda vm: (True, set(w.up)) if vm["name"] == "node-7" else (False, set())):
                self.assertIn("stop node-7", sum((w.tick() for _ in range(15)), []))

    def test_guard_a_stop_whose_step_is_slow_or_late_still_goes(self):
        for call, read_s in ((8, 0), (2, 91), (.5, 91)):   # four calls of 8 s do not fit the stop's own step: the tail's has 45 s
            with self._guarded("run", up=[], state={"rule": {"draining": {"node-7": NOW - 60}}}) as w, self._slow_ssh(w, call), \
                    self._slow_read(w, read_s):
                self.assertEqual(w.tick()[-1:], ["stop node-7"], (call, read_s))

    def test_guard_a_stop_whose_hold_fails_is_given_up_and_alarmed(self):
        with self._guarded("run", up=[], state={"rule": {"draining": {"node-7": NOW - 60}}}) as w:
            w.hang = {"node-7"}
            seen = sum((w.tick() for _ in range(8)), [])
            self.assertIn("node-7", w.state["rule"]["cool_until"], "an ordinary drain no ssh ends is given up")
            seen += sum((w.tick() for _ in range(90)), [])
            self.assertNotIn("stop node-7", seen)
            self.assertIn("up and billed", w.alarms[live.DRAIN_REFUSED + "node-7"])

    def test_guard_a_stop_s_step_that_answers_ends_an_old_unreach_clock(self):
        with self._guarded("run", up=[], state={
                "rule": {"draining": {"node-7": NOW - 600}}, "drain_unreach_since": {"node-7": NOW - 280}}) as w:
            step, unit = nodes.drain_step, self.TWO[0]
            with patch.object(nodes, "drain_step", lambda *a, **kw: (w.up.add(unit), w.workers.add(unit), step(*a, **kw))[2]):
                w.tick()
            self.assertEqual(w.state["drain_unreach_since"], {})
            w.ssh = False
            w.tick()
            self.assertEqual(w.state["rule"]["cool_until"], {}, "one failure is no five minutes of them")

    def test_guard_a_busy_vm_keeps_no_idle_one_waiting_where_a_refused_stop_takes_the_tail_s_time(self):
        busy, was = ["node-20-runner-%d" % i for i in range(1, 17)], {"node-20": NOW - 600, "node-7": NOW - 500}
        with self._guarded("stop", more=["node-20", "node-9"], state={
                "rule": {"draining": dict(was, **{"node-9": NOW - 60})}, "held_restarts": dict(was)}) as w:
            w.account["node-9"], w.code = "B", (1, "denied")
            units = {"node-20": set(busy), "node-7": w.up}
            with self._slow_ssh(w, 1, busy={"node-20": busy}), self._slow_read(w, 40), patch.object(
                    nodes, "read_units", lambda vm: (True, set(units.get(vm["name"], ())))):
                self.assertIn("stop node-7", sum((w.tick() for _ in range(8)), []))

    def test_guard_a_failed_start_is_said_though_one_unread_tick_withdrew_it(self):
        with self._guarded("run", up=[], queue=[1] * 8, state={"requests": {"node-7": NOW}, "bill": {"at": NOW, "running": []}}) as w:
            w.other, w.sts["node-7"] = "hold", {"status": "RUNNING", "last_start": NOW + 30, "ip": "198.51.100.7"}
            seen = []
            while w.clock[0] < NOW + 1000:
                unread = w.clock[0] == NOW + 420
                w.word, w.reads = "drain" if unread else "run", [(None, "gh failed", False)] if unread else []
                seen += w.tick()
            self.assertIn("start failed: node-7", w.alarms)
            self.assertEqual(seen[-1], "stop node-7")

    def test_guard_a_vm_withdrawn_as_it_boots_is_no_failed_start(self):
        with self._guarded("run", up=[], state={"requests": {"node-7": NOW}, "bill": {"at": NOW, "running": []}}) as w:
            w.sts["node-7"] = {"status": "STAGING"}
            while w.clock[0] < NOW + 830:
                if w.clock[0] >= NOW + 280:
                    w.word, w.sts["node-7"] = "drain", {"status": "RUNNING", "last_start": NOW + 280, "ip": "198.51.100.7"}
                w.tick()
            self.assertEqual((w.alarms, w.state["rule"]["failed_until"], w.state["requests"]), ({}, {}, {}))

    def test_guard_the_first_guarded_tick_keeps_an_ordinary_refusal_s_clock(self):
        with self._guarded("run", state={"drain_refused": {"node-7": NOW - 3000}, "rule": {"cool_until": {"node-7": NOW + 600}}}) as w:
            w.tick()
            self.assertEqual(w.state["drain_refused"], {"node-7": NOW - 3000})

    def test_guard_an_unpriced_vm_of_no_account_is_not_called_held(self):
        with self._guarded("run") as w:
            w.cfg["vms"][0].pop("usd_per_hour", None)
            w.account.pop("node-7")
            w.workers = set(self.TWO)
            for _ in range(20):
                w.tick()
            self.assertIn("no reviewed account names it, so not drained", w.alarms[live.UNPRICED_DRAIN + ": node-7"])

    def test_guard_a_step_with_no_time_to_begin_is_no_turn(self):
        for read_s in (70, 93):
            with self._guarded(up=[], more=["node-9"], state={
                    "rule": {"draining": {"node-9": NOW - 600}}, "held_restarts": {"node-9": NOW - 600},
                    "drain_unreach_since": {"node-9": NOW - 600}, "drain_refused": {"node-7": NOW - 60},
                    "drain_tried": {"node-7": NOW - 60}}) as w, self._slow_read(w, read_s):
                w.silent = {"node-9"}
                self.assertIn("hold node-7", w.tick() + w.tick(), read_s)

    def test_guard_a_silent_vm_gets_an_ordinary_drain_s_limit_once_its_account_is_healthy(self):
        with self._guarded(up=self.TWO) as w:
            w.workers = set(self.TWO)
            w.tick()
            w.silent = {"node-7"}
            for _ in range(45):
                w.tick()
            w.word = "run"
            w.tick()
            self.assertEqual((list(w.state["rule"]["draining"]), w.state["rule"]["cool_until"]), (["node-7"], {}))
            for _ in range(5):
                w.tick()
            self.assertEqual((w.state["rule"]["draining"], list(w.state["rule"]["cool_until"])), ({}, ["node-7"]))
            self.assertNotIn(live.DRAIN_FAILING + "node-7", w.alarms)

    def test_guard_a_drain_that_ends_as_it_turns_late_is_no_alarm(self):
        with self._guarded(up=[], state={"rule": {"draining": {"node-7": NOW - 90 * 60}}}) as w:
            self.assertEqual((w.tick(), w.alarms), (self.STOP, {}))

    def test_guard_a_held_vm_s_wait_counts_from_its_first_refusal(self):
        old = NOW - 181 * 60
        with self._guarded("hold", up=self.TWO[:1], state={
                "rule": {"draining": {"node-7": old}, "let_down": {"node-7": old}}, "held_restarts": {"node-7": NOW - 60}}) as w:
            w.cfg["vms"][0]["held"], key = True, live.HELD_CALLOFF + "node-7"
            began = w.clock[0]
            while key not in w.alarms and w.clock[0] < began + 3 * 3600:
                w.tick()
            self.assertIn("has waited 90 min", w.alarms[key])
            self.assertTrue(live.valid_state(w.state))
            w.word = "run"
            w.tick()
            self.assertNotIn("calloff_waits", w.state)

    def test_guard_a_held_vm_whose_call_off_its_account_refuses_is_alarmed(self):
        with self._guarded("hold", up=self.TWO[:1], state={"rule": {"draining": {"node-7": NOW - 60}}, "held_restarts": {"node-7": NOW - 60}}) as w:
            w.cfg["vms"][0]["held"] = True
            for _ in range(80):
                w.tick()
            self.assertNotIn(live.HELD_CALLOFF + "node-7", w.alarms)
            for _ in range(15):
                w.tick()
            self.assertIn("for its account", w.alarms[live.HELD_CALLOFF + "node-7"])

    def test_guard_a_clock_of_unread_ticks_ends_with_the_withdrawal(self):
        with self._guarded() as w:
            w.reads = [(None, "gh failed", False)]
            w.tick()
            self.assertEqual(list(w.state["drain_refused"]), ["node-7"])
            w.word, w.reads = "run", []
            w.tick()
            self.assertEqual(w.state["drain_refused"], {})

    def test_guard_a_late_retry_leaves_the_release_its_turn(self):
        hang = ["node-20", "node-21", "node-22"]
        with self._guarded(up=[], more=hang + ["node-9"], state={
                "held_restarts": {"node-9": NOW - 60}, "drain_refused": {n: NOW - 300 for n in hang},
                "drain_tried": {n: NOW - 200 for n in hang}}) as w, self._slow_read(w, 45):
            w.account["node-9"], w.sts["node-7"], w.hang = "B", {"status": "TERMINATED"}, set(hang)
            self.assertIn("release node-9", w.tick())

    def test_guard_an_unread_queue_names_each_vm_whose_drain_cannot_begin(self):
        with self._guarded("stop", up=[]) as w:
            for _ in range(65):
                w.reads = [(None, "gh failed", False)] * 2
                self.assertEqual(w.tick(), [])
            self.assertIn("node-7 stays up and billed", w.alarms[live.DRAIN_REFUSED + "node-7"])
            self.assertIn("gh failed", w.alarms[live.DRAIN_REFUSED + "node-7"])
            w.reads = []
            self.assertEqual((w.tick()[0], w.state["drain_refused"]), ("hold node-7", {}), "read again, it begins")

    def test_guard_the_last_online_stamps_go_on_without_a_wake(self):
        old = NOW - 8 * 86400
        with self._guarded("run", state={"last_online": {"node-7": old, "node-8": old}}) as w:
            w.reads = [(set(self.TWO), None, False)] * 2
            self.assertEqual(w.tick(), [])
            self.assertEqual(w.state["last_online"], {"node-7": NOW, "node-8": old})

    def test_guard_a_refused_drain_s_alarm_names_what_failed(self):
        more = ["node-%d" % i for i in range(1, 6)]
        with self._guarded(up=[], more=more) as w:
            w.hang = {*more, "node-7"}
            for _ in range(75):
                w.tick()
            said = [w.alarms[live.DRAIN_REFUSED + n] for n in w.hang]
            self.assertEqual([s for s in said if "drop-in was not written" not in s], [])
        with self._guarded(up=[]) as w:
            w.hang = {"node-7"}
            w.tick(), w.tick()
            with self._slow_read(w, live.DEADLINE):
                for _ in range(30):
                    w.tick()
            self.assertIn("no tick since had time left", w.alarms[live.DRAIN_REFUSED + "node-7"])

    def test_guard_a_stop_vetoed_or_cut_on_every_tick_is_alarmed(self):
        for read_s, since in ((0, 60), (live.DEADLINE + 1, 60), (0, 700)):   # 700: from before the present boot
            with self._guarded(up=[], state={"rule": {"draining": {"node-7": NOW - since}}}) as w, self._slow_read(w, read_s):
                w.sts["node-7"]["last_start"] = NOW - 400
                for i in range(95):
                    w.reads = [(set(), None, False), (set(), None, True)]
                    self.assertEqual(w.tick(), [] if read_s else self.HOLD * 2 if since == 700 and not i else self.HOLD)
                self.assertIn("did not read whole in time", w.alarms[live.DRAIN_STUCK + "node-7"], read_s)

    def test_guard_a_retry_that_hangs_keeps_no_release_waiting(self):
        for read_s in (50, 60, 78, 85, 94):
            with self._guarded(up=[], more=("node-9",), state={"held_restarts": {"node-9": NOW - 60}}) as w:
                w.account["node-9"], w.hang = "B", {"node-7"}
                w.queue, seen = [1] * 8, []
                with self._slow_read(w, read_s):
                    for _ in range(4):
                        seen += w.tick()
                self.assertGreater(seen.count("hold node-7"), 2, read_s)
                self.assertIn("release node-9", seen, read_s)

    def test_guard_a_step_cut_short_is_taken_up_after_the_starts(self):
        with self._guarded("stop", up=[], state={"rule": {"draining": {"node-7": NOW - 60}}}) as w:
            w.up, steps = {self.TWO[0]}, []
            with patch.object(nodes, "drain_step", lambda vm, *a, deadline=None: w.calls.append("step") or steps.append(1) or {
                    "ok": True, "drained": False, "stopped": [], "units_up": 1, "reason": nodes.STEP_CUT if len(steps) == 1 else "x"}):
                w.tick()
                self.assertEqual(len(steps), 2)
                w.tick()
                self.assertEqual(len(steps), 3, "one whole step a tick")
                read = nodes.read_github_queue
                with patch.object(nodes, "read_github_queue", lambda *a, **kw: (
                        w.clock.__setitem__(0, w.clock[0] + live.URGENT_BY + 1), read(*a, **kw))[1]):
                    w.queue = [1] * 8
                    w.tick()
                self.assertEqual((len(steps), w.calls), (4, ["start node-8", "step"]), "past the bound the starts go first")

    def test_guard_the_roster_says_asleep_before_a_unit_stops(self):
        with self._guarded("stop") as w:
            word, step = [], nodes.drain_step
            live.save(self.root / "burst-roster.json", {"at": NOW, "hosts": {"node-7-ci": {"state": "awake"}}})
            with patch.object(nodes, "drain_step", lambda *a, **kw: word.append(json.loads(
                    (self.root / "burst-roster.json").read_text())["hosts"]["node-7-ci"]["state"]) or step(*a, **kw)):
                w.tick()
            self.assertEqual(word, ["asleep"])

    def test_guard_answering_none_moves_nothing(self):
        with self._guarded("stop", ceiling=1) as w:
            live.append(b.ledger_file(), {"at": NOW, "usd": 500})
            w.unguarded = True
            with self.assertRaises(TypeError):
                w.tick()
            self.assertEqual(w.calls, [])
            b.ledger_file().unlink()

    def test_guard_only_a_withdrawn_vm_s_stop_is_marked(self):
        on = {"rule": {"draining": {"node-7": NOW - 60}}}
        with self._guarded("run", up=[], state=copy.deepcopy(on)) as w:   # an ordinary stop: no mark, until the guard
            self.assertEqual((w.tick(), w.state["guard_stops"]), (self.STOP, {}))   # withdraws the VM it was sent for
            w.word = "drain"
            w.tick()
            self.assertEqual(w.state["guard_stops"], {rule.where(w.cfg["vms"][0]): NOW})
            w.word, w.queue = "run", [1] * 24
            self.assertNotIn("calloff node-7", w.tick() + w.tick())
            w.sts["node-7"] = {"status": rule.ABSENT}
            w.tick()
            self.assertEqual(w.state["guard_stops"], {}, "gone: a machine made in its place inherits nothing")
        for bad in ([], {"x": "y"}):
            self.assertFalse(live.valid_state({"guard_stops": bad}) or live.valid_state({"drain_tried": bad}))

    def test_guard_nothing_lifts_a_withdrawal_but_a_healthy_account(self):
        aside = {"rule": {"held": ["node-7"], "cool_until": {"node-7": NOW + 9000}}, "held_restarts": {"node-7": NOW - 60}}
        with self._guarded(state=aside, queue=[1] * 8) as w:
            w.workers = set(self.TWO)
            self.assertEqual(w.tick(), self.HOLD + ["start node-8"] + self.HOLD, "held and cooling, with jobs queued")
            w.queue, w.ssh = [], False
            for _ in range(12):   # past unreach_max_min
                self.assertEqual(w.tick(), [])
            self.assertEqual((list(w.state["rule"]["draining"]), list(w.state["held_restarts"])), (["node-7"], ["node-7"]))
        with self._guarded(state={"held_restarts": {"node-7": NOW - 60}}) as w:
            with patch.object(nodes, "pin_node", lambda *a, **kw: (False, None, "no key", False)):
                self.assertEqual((w.tick(), w.state["rule"]["draining"], w.state["rule"]["cool_until"]), ([], {}, {}))
            self.assertEqual(w.tick()[:1], self.HOLD, "tried again on the next tick")
        v, asked = self._step_verdict({}), []   # no drain on record, and its units stay held all the same
        for v.guard in (SimpleNamespace(levels=lv, account={"node-7": "A"}, aside=set) for lv in ({"node-7": "drain"}, {})):
            with patch.object(nodes, "release_restarts", lambda vm: asked.append(len(v.guard.levels)) or True):
                live._release_restarts(self._nonadmin_cfg(), self.RUNNING_7, {"held_restarts": {"node-7": NOW}}, v)
        self.assertEqual(asked, [0])
        with self._guarded(state={"rule": {"draining": {"node-7": NOW - 60}}, "held_restarts": {"node-7": NOW - 60}}, queue=[1] * 8) as w:
            w.word, w.workers = "hold", set(self.TWO)
            self.assertNotIn("calloff node-7", w.tick())
            w.word, w.queue = "run", [1] * 24
            self.assertIn("calloff node-7", w.tick(), "a healthy account's drain is an ordinary one again")

    def test_guard_a_stop_refused_or_unanswered_is_retried_until_the_vm_reads_down(self):
        for code in ((1, "denied"), (b.TIMED_OUT, "no answer"), (0, "{}")):
            with self._guarded(up=[], state={"rule": {"draining": {"node-7": NOW - 60}}}) as w:
                w.code = code
                self.assertEqual(w.tick(), self.STOP)
                w.word, w.queue, sent = "run", [1] * 8, []   # healthy again, with jobs waiting: the stop stands
                w.code = (0, "{}")
                w.sts["node-8"] = dict(w.sts["node-7"])
                for _ in range(100):
                    sent += w.tick()
                self.assertEqual(set(sent), set(self.STOP), code)
                self.assertIn("its stop was sent and is not confirmed", w.alarms[live.DRAIN_STUCK + "node-7"])
                self.assertEqual(list(w.state["guard_stops"]), [rule.where(w.cfg["vms"][0])])
                self.assertTrue(live.valid_state(w.state))
                w.sts["node-7"] = {"status": "TERMINATED"}
                self.assertEqual((w.tick(), w.state["guard_stops"]), (["start node-7"], {}), "down: startable again")

    def test_guard_an_unusable_state_moves_nothing_and_names_what_is_up(self):
        with self._guarded("stop") as w:
            b.state_file(False).write_text('{"rule": []}')
            (self.root / "burst-roster.json").write_text("{}")
            self.assertEqual((w.tick(), b.state_file(False).read_text()), ([], '{"rule": []}'))
            self.assertIn("Left as they are: node-7.", w.alarms[live.STATE_UNREAD])
            self.assertFalse((self.root / "burst-roster.json").exists())

    def test_guard_an_overdue_boot_stops_only_through_a_drain(self):
        booted = {"rule": {}, "requests": {"node-7": NOW - 700}}
        for busy in (True, False):
            with self._guarded("run", up=[], state=copy.deepcopy(booted)) as w:
                w.sts["node-7"] = dict(w.sts["node-7"], last_start=NOW - 700)
                w.reads = [({self.TWO[0]}, None, False)] * 2 if busy else []
                self.assertEqual(w.tick(), self.HOLD * 2 + ([] if busy else ["stop node-7"]))
                self.assertIn("stopped only once its units read empty", w.alarms["start failed: node-7"])
        with self._guarded(up=[], state=dict(copy.deepcopy(booted), rule={"draining": {"node-7": NOW - 60}})) as w:
            w.sts["node-7"] = dict(w.sts["node-7"], last_start=NOW - 700)
            w.reads = [(set(), None, False), ({self.TWO[0]}, None, False)]
            self.assertEqual((w.tick(), list(w.state["rule"]["draining"]), w.state.get("dead", {})), (self.HOLD, ["node-7"], {}),
                             "alive after all, and its account still withdraws it")
        with self._guarded("run", up=[], state=copy.deepcopy(booted)) as w:
            w.sts["node-7"], w.reads = dict(w.sts["node-7"], last_start=NOW - 700), [(set(), None, True)]
            self.assertEqual((w.tick(), w.state["rule"]["draining"]), ([], {}), "no drain begins on a read in part")
        with self._guarded("run", up=[], state={"requests": {"node-7": NOW - 1000}}, more=("node-9",)) as w:
            w.sts["node-7"] = {"status": "STAGING"}   # its units cannot read: never stopped, and in nobody's way
            seen = sum((w.tick() for _ in range(20)), [])
            self.assertIn("it needs a hand", w.alarms["start failed: node-7"])
            self.assertEqual(("stop node-7" in seen, "stop node-9" in seen), (False, True))
        with self._guarded("run", state=copy.deepcopy(booted)) as w:   # its units never read: no proof, so no stop
            w.ssh, w.clock[0] = False, NOW + 900
            for _ in range(60):
                self.assertEqual(w.tick(), [])
            self.assertIn("stopped only once they read empty", w.alarms[live.UNITS_UNREAD + "node-7"])

    def test_guard_absent_the_tick_is_as_it_was(self):
        arm = b.common.CONFIG / "lighthouse/burst-arm.json"
        live.save(arm, {"armed": True, "at": NOW - 60})
        self.addCleanup(arm.unlink)
        with self._guarded(None, ceiling=1) as w, patch.object(live, "armed", REAL_ARMED):
            live.append(b.ledger_file(), {"at": NOW, "usd": 500})
            w.workers = set(self.TWO)
            self.assertEqual(w.tick(), ["stop node-7"], "at the ceiling, busy or not")
            hosts = json.loads((self.root / "burst-roster.json").read_text())["hosts"]
            self.assertEqual((hosts["node-7-ci"]["state"], [k for k in w.state if "guard" in k]), ("draining", []))
            b.state_file(False).write_text('{"rule": []}')
            self.assertEqual(w.tick(), ["stop node-7"])
            b.ledger_file().unlink()

    def test_guard_every_alias_is_published_asleep(self):
        for word in ("run", "drain"):
            with self._guarded(word) as w:
                w.workers = set(self.TWO)
                with patch.object(live, "keepalive", lambda *a, **kw: self.fail("the guard starts nothing to keep it alive")):
                    w.tick()
                hosts = json.loads((self.root / "burst-roster.json").read_text())["hosts"]
                self.assertEqual({a: h["state"] for a, h in hosts.items()}, {"node-7-ci": "asleep", "node-8-ci": "asleep"})

    def test_guard_without_runner_labels_nothing_moves(self):
        with self._guarded("stop", up=[], state={"rule": {"draining": {"node-7": NOW - 60}}}) as w:
            w.cfg.pop("runner_labels")
            with patch.object(b, "reading_now", lambda c, a: self.fail("no other road is read")):
                self.assertEqual((w.tick(), list(w.state["rule"]["draining"])), ([], ["node-7"]))

    def test_guard_a_vm_of_no_account_is_left_alone(self):
        on = {"rule": {"draining": {"node-7": NOW - 60}}, "held_restarts": {"node-7": NOW - 60}, "dead": {"node-7": NOW - 60}}
        for state in (on, dict(on, rule={})):
            with self._guarded(up=[], state=copy.deepcopy(state)) as w:
                w.account.pop("node-7")
                self.assertEqual((w.tick(), list(w.state["held_restarts"])), ([], ["node-7"]))
        with self._guarded(up=[], state={"requests": {"node-7": NOW - 1000}}) as w:   # and its alarms say why, not that it is held
            w.account.pop("node-7")
            w.ssh = False
            for _ in range(20):
                w.tick()
            for key in ("start failed: ", live.UNITS_UNREAD):
                self.assertIn("no reviewed account names it, so it is not stopped", w.alarms[key + "node-7"])

    def test_guard_the_steps_go_a_stopping_account_first_and_an_unreachable_vm_last(self):
        names = ["ordinary", "silent", "second", "first"]
        cfg = dict(self._two_vm_cfg(), vms=[dict(self.vm, name=n) for n in names])
        v, steps = self._step_verdict({n: NOW - 60 for n in names}), []
        v.intents = [{"name": n, "state": "stop"} for n in ("silent", "first", "second")]
        v.keeps = lambda n: n != "ordinary"
        with patch.object(nodes, "drain_step", lambda vm, *a, **kw: steps.append(vm["name"]) or {
                "ok": False, "drained": False, "reason": "ssh"}):
            live._drain_steps(cfg, {"drain_unreach_since": {"silent": NOW}}, v, set(), True, NOW)
        self.assertEqual(steps, ["first", "second", "ordinary"], "one that gave no answer waits for the tick's end")
        v, steps[:] = self._step_verdict({n: NOW - 60 for n in ("silent", "ordinary")}), []   # on an account that only holds
        v.keeps = lambda n: n == "silent"
        with patch.object(nodes, "drain_step", lambda vm, *a, **kw: steps.append(vm["name"]) or {
                "ok": False, "drained": False, "reason": "ssh"}):
            live._drain_steps(cfg, {"drain_unreach_since": {"silent": NOW}}, v, set(), True, NOW)
        self.assertEqual(steps, ["ordinary"])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)

"""Burst/overflow integration on synthetic runners and ssh, delegated by test_overflow.sh."""
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

M, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(M.parent / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_overflow.sh")
sys.path.insert(0, str(M / "lib"))
import core_path  # noqa: E402
core_path.require()
import common  # noqa: E402
import burst_roster  # noqa: E402
import overflow  # noqa: E402
cp = common.load_source("ci_provider_burst_test", M / "bin/ci-provider")


class Roster(unittest.TestCase):
    def setUp(self):
        self.root = T / self._testMethodName
        self.config = self.root / "config"
        (self.config / "lighthouse").mkdir(parents=True)
        self.home = self.root / "hm"
        self.home.mkdir()
        self.repo = self.root / "sample"
        self.roster = self.home / ".local/state/regatta/burst-roster.json"
        self.cfg = {"repo": "sample", "vms": [{"name": "vm", "alias": "vm-ci", "runner_prefix": "vm-runner"}]}
        (self.config / "lighthouse/burst.json").write_text(json.dumps(self.cfg))
        self.runners = [{"name": "vm-runner-1", "status": "online", "busy": False,
                         "labels": [{"name": "linux"}]},
                        {"name": "ovf-1", "status": "offline", "busy": False, "labels": [{"name": "linux"}]}]
        self.calls = []
        for obj, name, value in ((common, "CONFIG", self.config), (Path, "home", lambda: self.home),
                (burst_roster.time, "time", lambda: 1800000000.), (cp, "overflow_hosts", lambda: ["ovf-ci", "vm-ci"]),
                (cp, "overflow_share", lambda s: (["linux"], None)), (cp, "linux_slots", lambda h: 12),
                (cp, "overflow_units", self.units), (cp, "overflow_runners", lambda s: (self.runners, None)),
                (cp, "overflow_jobs", lambda s: ([], None))):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    def units(self, host):
        self.calls.append(host)
        if host == "vm-ci":
            return None, None, "ssh unread"
        return {"ovf-1": "inactive"}, {"ovf-1": "o/sample"}, None

    def put(self, word, age=0):
        self.roster.parent.mkdir(parents=True, exist_ok=True)
        self.roster.write_text(json.dumps({"at": 1800000000. - age, "repo": "sample",
             "hosts": {"vm-ci": {"name": "vm", "prefix": "vm-runner", "state": word}}}))

    def test_sleep_does_not_ssh_or_become_primary(self):
        self.put("asleep")
        got, why = cp.overflow_read(str(self.repo), "o/sample", persist=True)
        self.assertIsNone(why)
        self.assertEqual(self.calls, ["ovf-ci"])
        excluded = burst_roster.excluded(got["burst"], self.runners)
        self.assertEqual(excluded, {"vm-runner-1"})
        result = overflow.judge(self.runners, [], got["units"], got["slots"], {}, 1800000000., ["linux"],
                                got["owned"], excluded=excluded)
        self.assertIn("0 primaries", result.why)
        reading = json.loads((self.roster.parent / "ci-overflow-reading.json").read_text())
        self.assertEqual(len(reading["runners"]), 2)
        # `--overflow reading`'s own line, which burst takes in place of its own GitHub read
        self.assertEqual((reading["repository"], reading["share"], reading["jobs"]), ("o/sample", ["linux"], []))
        self.assertEqual(reading["runners"][0], {"name": "vm-runner-1", "status": "online", "busy": False,
                                                 "labels": ["linux"]})
        self.assertIsInstance(reading["at"], float)

    def test_the_published_reading_carries_the_burst_hosts_units(self):
        # a drain's stop needs the VM's own word (lighthouse's burst rule R2): a burst host read this minute has its
        # units in the shared reading; an asleep or unread one none, so the burst tick holds its stop
        self.put("draining")
        with patch.object(cp, "overflow_units", lambda h: ({"vm-runner-1": "active"}, {"vm-runner-1": "o/sample"}, None)
                          if h == "vm-ci" else ({"ovf-1": "inactive"}, {"ovf-1": "o/sample"}, None)):
            got, why = cp.overflow_read(str(self.repo), "o/sample", persist=True)
        self.assertIsNone(why)
        reading = json.loads((self.roster.parent / "ci-overflow-reading.json").read_text())
        self.assertEqual(reading["burst_units"], {"vm-ci": {"vm-runner-1": "active"}})
        self.put("asleep")
        cp.overflow_read(str(self.repo), "o/sample", persist=True)
        reading = json.loads((self.roster.parent / "ci-overflow-reading.json").read_text())
        self.assertEqual(reading["burst_units"], {})

    def test_another_repos_tick_never_sshs_a_sleeping_burst_host(self):
        self.put("asleep")
        got, why = cp.overflow_read(str(self.root / "other"), "o/other")
        self.assertIsNone(why)
        self.assertEqual(self.calls, ["ovf-ci"])
        self.assertEqual(got["burst"]["vm-ci"]["state"], "asleep")

    def test_another_repo_never_takes_an_unlisted_burst_host(self):
        self.put("awake")
        with patch.object(cp, "overflow_hosts", lambda: ["ovf-ci"]):
            got, why = cp.overflow_read(str(self.root / "other"), "o/other")
        self.assertIsNone(why)
        self.assertEqual(self.calls, ["ovf-ci"])

    def test_burst_s_own_repo_takes_an_unlisted_burst_host(self):
        self.put("awake")
        with patch.object(cp, "overflow_hosts", lambda: ["ovf-ci"]):
            got, why = cp.overflow_read(str(self.repo), "o/sample")
        self.assertIsNone(why)
        self.assertEqual(self.calls, ["ovf-ci", "vm-ci"])

    def test_a_burst_config_with_no_repo_holds_the_tick(self):
        self.put("asleep")
        (self.config / "lighthouse/burst.json").write_text(json.dumps({"vms": self.cfg["vms"]}))
        got, why = cp.overflow_read(str(self.repo), "o/sample")
        self.assertIsNone(got)
        self.assertIn("burst roster unread", why)

    def test_unread_burst_ssh_does_not_freeze_live_host(self):
        self.put("awake")
        got, why = cp.overflow_read(str(self.repo), "o/sample", persist=True)
        self.assertIsNone(why)
        self.assertEqual(set(self.calls), {"ovf-ci", "vm-ci"})
        self.assertEqual(set(got["units"]), {"ovf-ci"})
        self.assertTrue((self.roster.parent / "ci-overflow-reading.json").exists())

    def state(self):
        return burst_roster.read(common, self.repo)["vm-ci"]["state"]

    def test_stale_sleep_stays_asleep_and_stale_awake_is_a_plain_host(self):
        self.put("asleep", 7 * 86400)
        got, why = cp.overflow_read(str(self.repo), "o/sample")
        self.assertIsNone(why)
        self.assertEqual(self.calls, ["ovf-ci"])
        self.assertEqual(burst_roster.excluded(got["burst"], self.runners), {"vm-runner-1"})
        self.put("awake", 7 * 86400)
        self.assertEqual(self.state(), "awake")

    def test_absent_roster_keeps_identity_and_waits_on_no_ssh(self):
        hosts = burst_roster.read(common, self.repo)
        self.assertEqual(hosts["vm-ci"]["state"], "asleep")
        self.assertEqual(burst_roster.excluded(hosts, self.runners), {"vm-runner-1"})
        (self.config / "lighthouse/burst.json").unlink()
        self.assertEqual(burst_roster.read(common, self.repo), {})

    def test_drain_expires(self):
        self.put("draining", 5400)
        self.assertEqual(self.state(), "draining")
        self.put("draining", 6001)
        self.assertEqual(self.state(), "awake")
        self.cfg["bars"] = {"drain_max_min": 5}
        (self.config / "lighthouse/burst.json").write_text(json.dumps(self.cfg))
        self.put("draining", 901)
        self.assertEqual(self.state(), "awake")

    def test_edited_config_never_holds_the_other_hosts(self):
        self.put("awake")
        self.cfg["vms"].append({"name": "six", "alias": "six-ci", "runner_prefix": "six-runner"})
        self.cfg["vms"][0]["runner_prefix"] = "vm-again"
        (self.config / "lighthouse/burst.json").write_text(json.dumps(self.cfg))
        got, why = cp.overflow_read(str(self.repo), "o/sample")
        self.assertIsNone(why)
        self.assertEqual({h: b["state"] for h, b in got["burst"].items()}, {"vm-ci": "asleep", "six-ci": "asleep"})
        self.assertEqual(self.calls, ["ovf-ci"])

    def test_draining_host_takes_no_start_from_another(self):
        lab = [{"name": "linux"}]
        names = ["burst-1", "burst-2", "ovf-1", "ovf-2"]
        runners = [{"name": "main", "status": "online", "busy": True, "labels": lab}] + [
            {"name": n, "status": "offline", "busy": False, "labels": lab} for n in names]
        units = {"vm": {"burst-1": "inactive", "burst-2": "inactive"}, "ovf": {"ovf-1": "inactive", "ovf-2": "inactive"}}
        jobs = [{"labels": ["linux"], "created_at": "2020-01-01T00:00:00Z"}] * 5
        for drain, want in ((("vm",), [("ovf", "ovf-1"), ("ovf", "ovf-2")]), ((), [("vm", "burst-1"), ("vm", "burst-2")])):
            t = overflow.judge(runners, jobs, units, {"vm": 4, "ovf": 4}, {}, 1800000000., ["linux"], draining=drain)
            self.assertEqual(t.starts, want)

    def test_registration_dropped_in_sleep_is_seen_on_waking(self):
        lab = [{"name": "linux"}]
        def run(names, units, state, away=()):
            rs = [{"name": n, "status": "offline", "busy": False, "labels": lab} for n in names]
            return overflow.judge(rs, [], units, {}, state, 1800000000., ["linux"], away=away)
        up = {"vm": {"vm-runner-1": "inactive", "vm-runner-2": "inactive"}, "ovf": {"ovf-1": "inactive"}}
        t = run(["vm-runner-1", "vm-runner-2", "ovf-1"], up, {})
        t = run(["vm-runner-1", "ovf-1"], {"ovf": up["ovf"]}, t.state, away=["vm-runner"])
        self.assertEqual(t.dropped, [])
        self.assertIn("vm-runner-2", t.state["last_up"])
        self.assertEqual(run(["vm-runner-1", "ovf-1"], up, t.state).dropped, ["vm-runner-2"])

    def test_drain_stops_all_idle_units_and_keeps_busy(self):
        names = ["vm-runner-%d" % n for n in range(12)]
        runners = [{"name": n, "status": "online", "busy": i == 0} for i, n in enumerate(names)]
        t = overflow.Tick()
        t.starts, t.stops = [("vm-ci", names[0]), ("ovf-ci", "other")], []
        burst_roster.draining(t, {"vm-ci": {"state": "draining"}}, runners,
                              {"vm-ci": {n: "active" for n in names}}, {"vm-ci": names})
        self.assertEqual(t.starts, [("ovf-ci", "other")])
        self.assertEqual(len(t.stops), 11)
        self.assertNotIn(("vm-ci", names[0]), t.stops)

    def drain_units(self, units, runners, owned=None, owners=None):
        t = overflow.Tick()
        hosts = {"vm-ci": {"name": "vm", "prefix": "vm-runner", "state": "draining", "mine": True}}
        burst_roster.draining(t, hosts, runners, {"vm-ci": units}, {"vm-ci": set(owned if owned is not None else units)})
        return sorted(n for h, n in t.stops)

    def test_a_draining_host_stops_every_unit_up_but_a_busy_one(self):
        # the landing review (2026-12-15): a unit GitHub reads offline or not at all held units_up at 1, and the VM's
        # drain never ended; no job can be on it, so it stops too
        lab = [{"name": "linux"}]
        runners = [{"name": "vm-runner-1", "status": "offline", "busy": False, "labels": lab},
                   {"name": "vm-runner-2", "status": "offline", "busy": False, "labels": lab},
                   {"name": "vm-runner-4", "status": "online", "busy": True, "labels": lab},
                   {"name": "vm-runner-5", "status": "online", "busy": False, "labels": lab}]
        units = {"vm-runner-1": "activating", "vm-runner-2": "active", "vm-runner-3": "active",
                 "vm-runner-4": "active", "vm-runner-5": "active", "vm-runner-6": "inactive",
                 "vm-runner-7": "failed", "vm-runner-8": "failed-other", "vm-runner-9": "deactivating"}
        self.assertEqual(self.drain_units(units, runners),
                         ["vm-runner-1", "vm-runner-2", "vm-runner-3", "vm-runner-5", "vm-runner-9"])
        # another repo's unit, or one with no registration: proposed, its busy read by the caller in its own repo
        self.assertEqual(self.drain_units({"vm-runner-4": "active", "x-1": "active"}, runners, owned=set()),
                         ["vm-runner-4", "x-1"])

    def tick(self, switch="on", hosts=("ovf-ci",), share=(["linux"], None), runners=None, idle=None):
        """overflow_tick, live, with every outside call stubbed: the moves and the GitHub rereads it sent."""
        moves, reads = [], []
        def gh_read(path, timeout=None):
            reads.append(path)
            if path.endswith("?per_page=100"):
                return True, {"runners": [{"name": "x-1", "busy": path.startswith("repos/o/busy/")}]}
            return True, {"status": "offline", "busy": False}
        stubs = ((cp, "overflow_switch", lambda r, s: (switch, "test")), (cp, "overflow_hosts", lambda: list(hosts)),
                 (cp, "overflow_share", lambda s: share), (cp, "ops_host_refusal", lambda: None),
                 (cp, "overflow_lock", lambda: object()), (cp, "slug", lambda r: "o/sample"),
                 (cp, "overflow_move", lambda h, verb, n: (moves.append((verb, h, n)), (True, "inactive"))[1]),
                 (cp, "gh_read", gh_read), (cp, "overflow_log", lambda row: None),
                 (common, "unattended_caller", lambda *a: None), (common, "host_name", lambda: "desk"))
        with contextlib.ExitStack() as stack:
            for obj, name, value in stubs:
                stack.enter_context(patch.object(obj, name, value))
            stack.enter_context(patch.dict(os.environ, {}))
            for k in ("CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "CODEX_SESSION_ID"):
                os.environ.pop(k, None)
            if runners is not None:
                stack.enter_context(patch.object(cp, "overflow_runners", lambda s: (runners, None)))
            rc = cp.overflow_tick(str(self.repo), False)
        return rc, moves, reads

    def burst_units(self, h):
        self.calls.append(h)
        if h == "vm-ci":
            return ({"vm-runner-1": "activating", "vm-runner-2": "active", "x-1": "active"},
                    {"vm-runner-1": "o/sample", "vm-runner-2": "o/sample", "x-1": "o/busy"}, None)
        return {"ovf-1": "inactive"}, {"ovf-1": "o/sample"}, None

    def published(self):
        return json.loads((self.roster.parent / "ci-overflow-reading.json").read_text())

    def test_the_hosted_and_off_roads_publish_units_and_drain(self):
        # the landing review (2026-12-15): on these roads the tick returned before reading the burst hosts, so no
        # unit reached burst and no drained VM ever stopped
        runners = self.runners + [{"name": "vm-runner-2", "id": 2, "status": "online", "busy": False,
                                   "labels": [{"name": "linux"}]}]
        for road in ({"share": (None, None)}, {"switch": "off"}, {"hosts": ()}):
            self.put("draining")
            self.calls = []
            with patch.object(cp, "overflow_units", self.burst_units):
                rc, moves, reads = self.tick(runners=runners, **road)
            self.assertEqual(rc, 0, road)
            self.assertEqual(self.calls, ["vm-ci"], road)   # the burst host alone: nothing overflows
            self.assertEqual(self.published()["burst_units"]["vm-ci"]["vm-runner-1"], "activating", road)
            self.assertEqual(self.published()["share"], None if "share" in road else ["linux"], road)
            # the offline unit in its restart loop and the online idle one stop; another repo's, busy there, stays
            self.assertEqual(sorted(n for verb, h, n in moves if verb == "stop"), ["vm-runner-1", "vm-runner-2"], road)
            self.assertIn("repos/o/busy/actions/runners?per_page=100", reads, road)

    def test_the_off_road_says_the_burst_moves_follow(self):
        # the landing review's second round (2026-12-15): "off, nothing moved" then a unit stopped below it
        self.put("draining")
        runners = self.runners + [{"name": "vm-runner-2", "id": 2, "status": "online", "busy": False,
                                   "labels": [{"name": "linux"}]}]
        out = io.StringIO()
        with patch.object(cp, "overflow_units", self.burst_units), contextlib.redirect_stdout(out):
            rc, moves, _ = self.tick(switch="off", runners=runners)
        self.assertTrue(moves)
        self.assertNotIn("nothing moved", out.getvalue())
        self.assertIn("off (test): no overflow judged; the burst hosts below", out.getvalue())
        out = io.StringIO()
        with patch.object(burst_roster, "mine", lambda c, r: False), contextlib.redirect_stdout(out):
            self.assertEqual(self.tick(switch="off")[:2], (0, []))
        self.assertIn("off (test), nothing moved", out.getvalue())

    def test_the_off_road_starts_the_units_of_a_drain_called_off(self):
        # the landing review's second round (2026-12-15): a queue called the drain off (lighthouse's roster reads
        # awake again), but with the switch off no judge starts the units the drain stopped, and the VM billed idle
        self.put("awake")
        units = lambda h: ({"vm-runner-1": "inactive", "vm-runner-2": "failed", "vm-runner-3": "active",
                            "x-1": "inactive"},
                           {"vm-runner-1": "o/sample", "vm-runner-2": "o/sample", "vm-runner-3": "o/sample",
                            "x-1": "o/other"}, None)
        with patch.object(cp, "overflow_units", units):
            rc, moves, _ = self.tick(switch="off")
            self.assertEqual((rc, moves), (0, [("start", "vm-ci", "vm-runner-1")]))
            # a hosted share has no queue for the burst hosts: nothing is started there
            self.assertEqual(self.tick(share=(None, None))[:2], (0, []))
            # a host still draining: its units stop, none starts
            self.put("draining")
            self.assertNotIn("start", [verb for verb, h, n in self.tick(switch="off")[1]])

    def test_a_guarded_vm_that_runs_is_left_to_burst_alone(self):
        # under the spend guard lighthouse publishes every alias asleep, running or not: whatever the roster's age, or with
        # none at all, no unit there is read, started or stopped
        self.runners[0].update(status="online", busy=False)
        for age in (0, 7 * 86400, None):
            self.put("asleep", age or 0)
            if age is None:
                self.roster.unlink()
            for switch in ("on", "off"):
                self.calls.clear()
                _, moves, _ = self.tick(switch=switch)
                self.assertEqual(([m for m in moves if m[1] == "vm-ci"], "vm-ci" in self.calls), ([], False), (age, switch))

    def test_two_repos_in_pick_repos_keep_burst_s_reading(self):
        # the landing review (2026-12-15): each repo's tick replaced the file, and burst's own was lost to the last
        self.put("awake")
        with patch.object(cp, "overflow_units", self.burst_units):
            cp.overflow_read(str(self.repo), "o/Sample-On-GitHub", persist=True)
            cp.overflow_read(str(self.root / "other"), "o/other", persist=True)
        got = self.published()
        self.assertEqual((got["repo"], got["repository"]), ("sample", "o/Sample-On-GitHub"))
        self.assertIn("vm-ci", got["burst_units"])

    def test_another_repo_with_no_overflow_host_still_does_nothing(self):
        # burst's hosts are its own repo's: another repo with no overflow host makes no GitHub call, as before
        with patch.object(cp, "overflow_hosts", lambda: []), patch.object(cp, "slug", lambda r: "o/other"), \
                patch.object(cp, "ops_host_refusal", lambda: None), patch.object(cp, "overflow_switch") as switch:
            self.assertEqual(cp.overflow_tick(str(self.root / "other"), True), 0)
            switch.assert_not_called()

    def test_malformed_roster_holds_tick(self):
        self.put("asleep")
        self.roster.write_text("{")
        got, why = cp.overflow_read(str(self.repo), "o/sample")
        self.assertIsNone(got)
        self.assertIn("roster unread", why)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)

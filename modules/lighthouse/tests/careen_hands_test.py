#!/usr/bin/env python3
"""careen S5: real subprocess adapters on stand-ins, lease ownership, lock exclusion and alarm crash recovery.
Run through careen.sh, which owns HOME and REGATTA_CONFIG. No network or live queue/cloud writes."""
import copy
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import careen_test as cases
import careen_hands as hands

live, MARK = cases.live, cases.MARK


class Hands(cases.Rule):
    stub = cases.Live.stub
    cloud = cases.Live.cloud

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        patch = mock.patch.dict(os.environ, {"PATH": "%s:%s" % (self.d, os.environ["PATH"])})
        patch.start()
        self.addCleanup(patch.stop)
        self.root = self.d / "state"
        self.common = types.SimpleNamespace(tool=lambda n: self.d / n)
        self.hands = hands.Hands(self.common, self.cfg, self.root)
        self.node = self.cfg["nodes"][0]
        self.saved()
        queue = self.d / "queue.py"
        queue.write_text('''import json, sys, time
from pathlib import Path
p = Path(__file__).parent
args = sys.argv[1:]
sw = json.loads((p / "switches.json").read_text())
if args == ["host", "--json"]:
    for builder in ("n1-gpt", "n1-agy"):
        for lane in ("builds", "finishes"):
            if sw["hosts"][builder][lane] in ("on", "off:n1"):
                sw["hosts"][builder][lane] = "off:n1" if sw["hosts"]["n1"][lane] == "off" else "on"
    print(json.dumps(sw))
    sys.exit(0)
with (p / "switch-calls").open("a") as f: f.write(json.dumps(args) + "\\n")
assert args[:1] == ["switch"] and args[1] in ("on", "off") and args[2] == "n1", args
verb, n = args[1:3]
only = ("builds", "finishes")
if args[-2] == "--lane": only, args = (args[-1],), args[:-2]
assert args[3:] in (["--for", "30m", "--why", "careen: draining for its roll"], ["--only-why", "careen: draining for its roll"]), args
if (p / "race").exists():
    sw["switches"][n]["lanes"]["builds"] = {"why": "a person", "marked": True}
    (p / "switches.json").write_text(json.dumps(sw))
if (p / "exit").exists(): sys.exit(int((p / "exit").read_text()))
records = sw["switches"].setdefault(n, {"lanes": {}})["lanes"]
if verb == "off" and any(r.get("why") != "careen: draining for its roll" for x, r in records.items() if x in only): sys.exit(2)
for lane in only:
    old = records.get(lane, {})
    if verb == "on":
        if old.get("why") != "careen: draining for its roll" or not old.get("marked"): continue
        records.pop(lane)
    else:
        records[lane] = {"why": "careen: draining for its roll", "marked": True}
        if "--for" in args: records[lane]["until"] = int(time.time()) + 1800
    sw["hosts"][n][lane] = verb
(p / "switches.json").write_text(json.dumps(sw))
''', encoding="utf-8")
        for name in ("dispatch", "dispatch-queue"):
            self.stub(name, "exec %s %s \"$@\"" % (shlex.quote(sys.executable), shlex.quote(str(queue))))

    def saved(self):
        (self.d / "switches.json").write_text(json.dumps(self.sw), encoding="utf-8")

    def test_lease_renew_hold_and_lift_use_the_exact_marker(self):
        for move in ("lease", "renew", "hold", "lift"):
            with self.subTest(move), hands.locked(self.root):
                ok, why, sw = self.hands.switch("n1", move)
                self.assertTrue(ok, why)
                self.sw = sw
        calls = [json.loads(x) for x in (self.d / "switch-calls").read_text().splitlines()]
        self.assertEqual(["--for", "--for", "--only-why", "--only-why", "--only-why"], [c[3] for c in calls])
        self.assertEqual([["--lane", "builds"], ["--lane", "finishes"]], [c[5:] for c in calls[2:4]])
        self.assertEqual(MARK, calls[-1][-1])
        self.assertNotIn("builds", self.sw["switches"]["n1"]["lanes"])

    def test_renewal_extends_the_parent_lease_with_inherited_builder_switches(self):
        end = int(time.time()) + 100
        self.off("n1", MARK, end)
        self.saved()
        with hands.locked(self.root):
            before, why = self.hands.switches()
            self.assertIsNone(why)
            for builder in self.node["builders"]:
                self.assertEqual(dict.fromkeys(live.rule.LANES, "off:n1"), before["hosts"][builder])
                self.assertEqual({"other"}, set(live.rule.lane_words(builder, before, MARK, time.time()).values()))
            ok, why, after = self.hands.switch("n1", "renew")
        self.assertTrue(ok, why)
        for lane in live.rule.LANES:
            self.assertGreater(after["switches"]["n1"]["lanes"][lane]["until"], end)
        self.assertEqual(1, len((self.d / "switch-calls").read_text().splitlines()))
        for builder in self.node["builders"]:
            self.assertEqual(before["hosts"][builder], after["hosts"][builder])
            self.assertNotIn(builder, after["switches"])

    def test_a_first_lease_refuses_a_builders_own_off(self):
        self.off("n1-gpt", "a person")
        self.saved()
        with hands.locked(self.root):
            ok, why, _ = self.hands.switch("n1", "lease")
        self.assertFalse(ok)
        self.assertEqual("n1-gpt: a lane is held or unread", why)
        self.assertFalse((self.d / "switch-calls").exists())

    def test_a_persons_off_or_on_calls_off_renewal_without_writing(self):
        for how in ("on", "off", "same words", "expired", "one lane"):
            self.sw["hosts"]["n1"] = dict.fromkeys(live.rule.LANES, "on")
            self.sw["switches"] = {}
            if how != "on":
                self.off("n1", "a person" if how == "off" else MARK,
                         int(time.time()) + (-1 if how == "expired" else 100), marked=how != "same words")
            if how == "one lane":
                self.sw["hosts"]["n1"]["builds"] = "on"
            self.saved()
            with self.subTest(how), hands.locked(self.root):
                self.assertIn("lease lost", self.hands.switch("n1", "renew")[1])
            self.assertFalse((self.d / "switch-calls").exists())

    def test_a_persons_off_between_the_read_and_cas_survives(self):
        self.off("n1", MARK, int(time.time()) + 100)
        self.saved()
        (self.d / "race").touch()
        with hands.locked(self.root):
            ok, why, sw = self.hands.switch("n1", "renew")
        self.assertFalse(ok)
        self.assertIn("exit 2", why)
        self.assertEqual("a person", sw["switches"]["n1"]["lanes"]["builds"]["why"])

    def test_a_hold_takes_the_lane_a_person_left_it(self):
        self.off("n1", MARK, int(time.time()) + 100)
        for lanes, want in ((("builds",), ["other", "hold"]), (("builds", "finishes"), ["other", "other"])):
            self.off("n1", "a person", lanes=lanes)
            self.saved()
            with self.subTest(lanes), hands.locked(self.root):
                ok, _, sw = self.hands.switch("n1", "hold")
            self.assertEqual("hold" in want, ok)
            self.assertEqual(want, list(live.rule.lane_words("n1", sw, MARK, time.time() + 3600).values()))

    def test_a_hold_beside_a_persons_timed_off_is_not_ok(self):
        end = int(time.time()) + 100
        self.off("n1", MARK, end)
        self.off("n1", "a person", end, lanes=("builds",))
        self.saved()
        with hands.locked(self.root):
            ok, why, sw = self.hands.switch("n1", "hold")
        self.assertFalse(ok)
        self.assertIn("builds until", why)
        self.assertEqual(["other", "hold"], list(live.rule.lane_words("n1", sw, MARK, time.time()).values()))

    def test_a_hold_that_leaves_a_lease_fails(self):
        self.off("n1", MARK, int(time.time()) + 100)
        self.saved()
        (self.d / "exit").write_text("6")
        with hands.locked(self.root):
            ok, why, _ = self.hands.switch("n1", "hold")
        self.assertFalse(ok)
        self.assertIn("exit 6", why)

    def test_a_lift_reads_back_lanes_still_held_by_a_person(self):
        self.off("n1", MARK, int(time.time()) + 100)
        self.off("n1", "a person", lanes=("builds",))
        self.saved()
        with hands.locked(self.root):
            ok, why, sw = self.hands.switch("n1", "lift")
        self.assertEqual((False, "still held"), (ok, why))
        self.assertEqual({"builds": "off", "finishes": "on"}, sw["hosts"]["n1"])

    def test_stale_unreadable_and_missing_switches_never_write(self):
        for extra in ({"offline": "busy"}, {"unreadable": "torn"}, {"home": False}, {"bad": ["n1"]}, {"offline": False}):
            (self.d / "switches.json").write_text(json.dumps(dict(self.sw, **extra)))
            with self.subTest(extra), hands.locked(self.root):
                self.assertFalse(self.hands.switch("n1", "lease")[0])
        self.assertFalse((self.d / "switch-calls").exists())
        for rc in (2, 4, 6):
            self.saved()
            (self.d / "exit").write_text(str(rc))
            with hands.locked(self.root):
                self.assertIn("exit %s" % rc, self.hands.switch("n1", "lease")[1])

    def test_group_writes_are_scoped_and_refuse_a_partial_list(self):
        self.cloud()
        self.cfg.update(gcloud_account="careen-acct", gcloud_configuration="work")
        for move in hands.GROUP_WRITES:
            with hands.locked(self.root):
                self.assertEqual(([{"instanceName": "n1-agent", "status": "SUCCESS"}], None), self.hands.group("n1", move))
        calls = (self.d / "calls").read_text().splitlines()
        for verb in hands.GROUP_WRITES.values():
            self.assertTrue(any("managed " + verb in c and "--instances=n1-agent" in c for c in calls))
        self.assertTrue(all("--project=example-pa" in c and "--zone=us-east5-a" in c
                            and "--account=careen-acct" in c and "--configuration=work" in c for c in calls))
        for bad in ("delete", "resize", "update", "instances stop"):
            with self.assertRaises(ValueError):
                self.hands.group("n1", bad)
        self.cloud(instance="other")
        self.assertIn("alone", self.hands.group("n1", "recreate")[1])
        self.cloud()
        cloud = self.d / "gcloud"
        cloud.write_text(cloud.read_text().replace("*list-instances*)", '*list-instances*) echo "WARNING: Some requests did not succeed" >&2;'))
        self.assertIn("partial list", self.hands.group("n1", "recreate")[1])

    def test_the_managed_stop_counts_allow_the_singleton_to_start_again(self):
        cloud = self.d / "cloud.py"
        cloud.write_text(r'''import json, sys
from pathlib import Path
p = Path(__file__).parent
args = sys.argv[1:]
assert args[0] == "compute", args
if "--async" in args: sys.exit("unrecognized arguments: --async")
assert "--project=example-pa" in args and "--zone=us-east5-a" in args, args
assert "--format=json" in args and "--quiet" in args, args
state = p / "target"
target = state.read_text() if state.exists() else "RUNNING"
with (p / "calls").open("a") as f: f.write(" ".join(args) + "\n")
if args[1:3] == ["instance-groups", "managed"]:
    assert args[4] == "n1", args
    verb = args[3]
    if verb == "describe":
        print(json.dumps({"status": {"isStable": True}, "targetSize": int(target == "RUNNING"),
                          "targetStoppedSize": int(target == "STOPPED"), "targetSuspendedSize": 0}))
    elif verb == "list-instances":
        print(json.dumps([{"instance": "https://x/zones/z/instances/n1-agent", "targetStatus": target,
                           "instanceStatus": "RUNNING" if target == "RUNNING" else "TERMINATED"}]))
    else:
        assert "--instances=n1-agent" in args, args
        assert (verb, target) in (("stop-instances", "RUNNING"), ("start-instances", "STOPPED")), args
        state.write_text("STOPPED" if verb == "stop-instances" else "RUNNING")
        print('[{"instanceName": "n1-agent", "status": "SUCCESS"}]')
else:
    assert args[1:4] == ["instances", "describe", "n1-agent"], args
    print('{"lastStartTimestamp": "2026-12-26T22:22:49.259-08:00"}')
''', encoding="utf-8")
        self.stub("gcloud", "exec %s %s \"$@\"" % (shlex.quote(sys.executable), shlex.quote(str(cloud))))
        for target, status, move in (("RUNNING", "RUNNING", "stop"), ("STOPPED", "TERMINATED", "start")):
            with self.subTest(move), hands.locked(self.root):
                got, why = live.group(self.cfg, self.node)
                self.assertIsNone(why)
                self.assertEqual((target, status), (got["target"], got["status"]))
                self.assertIsNone(self.hands.group("n1", move)[1])
        self.assertEqual("RUNNING", live.group(self.cfg, self.node)[0]["target"])
        calls = (self.d / "calls").read_text().splitlines()
        self.assertEqual(1, sum("managed stop-instances" in c for c in calls))
        self.assertEqual(1, sum("managed start-instances" in c for c in calls))

    def test_cloud_timeout_and_hung_ssh_are_bounded(self):
        self.stub("gcloud", "sleep 60")
        with mock.patch.object(live, "CLOUD_S", 1):
            self.assertIn("no answer in 1 s", self.hands.group("n1", "recreate")[1])
        self.stub("ssh", "sleep 60 & wait")
        began = time.monotonic()
        self.assertEqual((False, []), self.hands.ssh("n1", "sync", timeout=1))
        self.assertLess(time.monotonic() - began, 15)
        self.stub("ssh", 'for last; do :; done; exec sh -c "$last"')
        self.stub("hostname", "echo n1-agent")
        self.assertEqual((True, ["it's quoted"]), self.hands.ssh("n1", "printf '%s\\n' \"it's quoted\""))
        self.stub("hostname", "echo other")
        self.assertEqual((False, []), self.hands.ssh("n1", 'touch "%s/wrong-host"' % self.d))
        self.assertFalse((self.d / "wrong-host").exists())
        self.assertEqual((None, "another machine answered"), live.probe(self.node))

    def test_two_ticks_cannot_read_or_log_under_one_lock(self):
        tool = cases.Tool.load_tool(self)
        args = types.SimpleNamespace(dry_run=True, fixture=None, config=None, now=None)
        cfg = copy.deepcopy(self.cfg)
        with mock.patch.object(tool, "load", return_value=(cfg, [], None)) as load, \
                mock.patch.object(tool.live, "state_dir", return_value=self.root), \
                mock.patch.object(tool.live, "not_desk", return_value=None), mock.patch.object(tool, "judge") as judge:
            with hands.locked(self.root), mock.patch("builtins.print"):
                self.assertEqual(2, tool.cmd_tick(args))
            self.assertEqual(1, load.call_count)  # config only, never ledger or fleet
            judge.assert_not_called()
        with hands.locked(self.root):
            inode = (self.root / "careen.lock").stat().st_ino
            code = "import sys; from pathlib import Path; import careen_hands as h\nwith h.locked(Path(sys.argv[1])): pass"
            r = subprocess.run([sys.executable, "-c", code, str(self.root)], capture_output=True, text=True, timeout=20,
                               env=dict(os.environ, PYTHONPATH=str(Path(hands.__file__).parent)))
            self.assertNotEqual(0, r.returncode)
            self.assertIn("another tick", r.stderr)
        with hands.locked(self.root):
            self.assertEqual(inode, (self.root / "careen.lock").stat().st_ino)
        self.assertFalse((self.root / "careen-ticks.jsonl").exists())

    def test_torn_ledger_is_healed_before_the_rule_reads_it(self):
        self.root.mkdir()
        path = self.root / "careen-ledger.jsonl"
        path.write_bytes(b'{"at":1,"node":"n1","event":"lease"}\n{"at":2,')
        with hands.locked(self.root, heal_ledger=False):
            self.assertTrue(path.read_bytes().endswith(b'{"at":2,'))  # a dry tick may mend its log alone
        with hands.locked(self.root):
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            self.assertIsNone(live.rule.fold(self.cfg, rows)[2])
            self.hands.row("n1", "called-off", miss=False)
        self.assertEqual(["lease", "called-off"], [json.loads(x)["event"] for x in path.read_text().splitlines()])

    def test_alarm_is_durable_before_call_off_and_adopts_a_lost_receipt(self):
        issues = {}
        def create(title, body, **kw):
            issues[kw["op"]] = 7
            return None, "receipt lost"
        ask = types.SimpleNamespace(logbook=lambda: ("example/logbook", None),
                                    issue_by_op=lambda repo, op, since: (issues.get(op), None), issue_open=mock.Mock(side_effect=create))
        self.common.load_source = lambda *a: ask
        with hands.locked(self.root):
            op = self.hands.queue_alarm("n1", "missed", 100, "third miss")
            self.hands.row("n1", "called-off", miss=True)
            self.assertTrue(self.hands.flush_alarms())
            self.assertFalse(self.hands.alarms()[op]["sent"])
            restarted = hands.Hands(self.common, self.cfg, self.root)
            self.assertEqual(op, restarted.queue_alarm("n1", "missed", 100.0, "third miss"))
            self.assertEqual([], restarted.flush_alarms())
            self.assertEqual([], restarted.flush_alarms())
            self.assertEqual(1, ask.issue_open.call_count)
            self.assertTrue(restarted.alarms()[op]["sent"])
            self.assertNotEqual(op, restarted.queue_alarm("n1", "missed", 100 + 86400, "another roll"))
            self.assertEqual(op, restarted.queue_alarm("n1", "missed", 115, "the kernel's word for the same boot"))
            (self.root / "careen-alarms.json").write_text("{")
            with self.assertRaises(ValueError):
                restarted.queue_alarm("n1", "missed", 300, "do not overwrite torn state")


if __name__ == "__main__":
    unittest.main()

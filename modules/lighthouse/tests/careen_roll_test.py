#!/usr/bin/env python3
"""careen S12: the live roll from lease to lift, full proof (cpu.stat + df), last re-read, heartbeat renewal & deadman
ping, disarm rules, crash recovery in every phase, and session tracking. Run through careen.sh. No live cloud/ssh/queue."""
import contextlib
import datetime as dt
import io
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import careen_test as cases
import careen_hands as hands
import careen_roll as roll

careen, live, MARK = cases.careen, cases.live, cases.MARK
MIN, HOUR, DAY = cases.MIN, cases.HOUR, cases.DAY


def _window_around(now):
    """A 2-hour quiet window around NOW in Los Angeles time so live ticks run inside the window at any wall clock."""
    tz = cases.TZ
    t0 = dt.datetime.fromtimestamp(now - 1800, tz)
    t1 = dt.datetime.fromtimestamp(now + 5400, tz)
    return {"from": t0.strftime("%H:%M"), "to": t1.strftime("%H:%M")}


class RollLive(unittest.TestCase):
    stub = cases.Live.stub

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        clean_env = {k: v for k, v in os.environ.items()
                     if not k.startswith(("CLAUDE", "CODEX", "GEMINI", "REGATTA_UN", "AUTOFINISH", "DISPATCH"))}
        clean_env["PATH"] = "%s:%s" % (self.d, os.environ["PATH"])
        patch = mock.patch.dict(os.environ, clean_env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(live.STOP.clear)
        self.now = time.time()
        raw_cfg = dict(cases.CFG, window=_window_around(self.now))
        self.cfg, why = careen.config(raw_cfg)
        self.assertIsNone(why)
        self.root = self.d / "state"
        self.cfg_dir = self.d / "cfg"
        (self.cfg_dir / "lighthouse").mkdir(parents=True)
        (self.cfg_dir / "lighthouse/careen.json").write_text(json.dumps(raw_cfg), encoding="utf-8")
        self.arm({"mode": "live"})
        names = [r for n in self.cfg["nodes"] for r in n["rows"]]
        self.rows = {r: cases.row(self.now - 2 * MIN) for r in names}
        self.sw = {"home": True, "offline": None, "unreadable": None, "bad": [], "switches": {},
                   "hosts": {r: {"builds": "on", "finishes": "on"} for r in names}}
        self.queue = {"bad_stores": [], "unreadable": None, "entries": []}
        self.groups = {n["name"]: {"stable": True, "status": "RUNNING", "target": "RUNNING", "started": self.now - 9 * DAY}
                       for n in self.cfg["nodes"]}
        self.probes = {n["name"]: {"at": self.now - 5, "boot": self.now - 9 * DAY, "clis": 0, "logins": 4, "stray": 0.0,
                                   "bloat": 2.0, "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}
                       for n in self.cfg["nodes"]}
        self.ledger = [self.ev("rolled", "n%d" % i, self.now - d * DAY, boot=self.now - 9 * DAY) for i, d in ((1, 3), (2, 7), (3, 2))]
        self.issues = {}
        self.issue_calls = []

        def issue_open(title, body, **kw):
            self.issue_calls.append((title, body, kw))
            n = len(self.issues) + 1
            self.issues[kw["op"]] = n
            return n, None

        self.ask = types.SimpleNamespace(
            logbook=lambda: ("example/logbook", None),
            issue_by_op=lambda repo, op, since: (self.issues.get(op), None),
            issue_open=issue_open,
        )
        self.common = types.SimpleNamespace(
            CONFIG=self.cfg_dir,
            tool=lambda n: self.d / n,
            load_source=lambda *a: self.ask,
            host_name=lambda: "desk",
            role_home=lambda role, key: ("desk", None),
            unattended_caller=lambda: False,
        )
        self._install_stubs()
        self.sync_state()

    def ev(self, event, node, when, **kw):
        return dict({"at": when, "node": node, "event": event}, **kw)

    def arm(self, obj):
        p = self.cfg_dir / roll.ARM_KEY
        if obj is None:
            p.unlink(missing_ok=True)
        else:
            p.write_text(json.dumps(obj), encoding="utf-8")

    def sync_state(self):
        (self.d / "switches.json").write_text(json.dumps(self.sw), encoding="utf-8")
        (self.d / "hosts.json").write_text(json.dumps({"rows": self.rows, "retired": {}, "offline": None, "unreadable": None}), encoding="utf-8")
        (self.d / "queue.json").write_text(json.dumps(self.queue), encoding="utf-8")
        (self.d / "probes.json").write_text(json.dumps(self.probes), encoding="utf-8")
        (self.d / "groups.json").write_text(json.dumps(self.groups), encoding="utf-8")

    def save_ledger(self, rows=None):
        self.root.mkdir(parents=True, exist_ok=True)
        data = self.ledger if rows is None else rows
        (self.root / "careen-ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in data), encoding="utf-8")

    def read_ledger(self):
        p = self.root / "careen-ledger.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def off(self, name, why, until=None, lanes=careen.LANES, marked=None):
        rec = self.sw["switches"].setdefault(name, {"off": [], "lanes": {}})
        for lane in lanes:
            rec["lanes"][lane] = dict(
                {"why": why, "at": int(self.now)},
                **({"marked": True} if (why == MARK if marked is None else marked) else {}),
                **({} if until is None else {"until": int(until)}),
            )
            self.sw["hosts"][name][lane] = "off"

    def _install_stubs(self):
        qpy = self.d / "queue.py"
        qpy.write_text(r'''import json, sys, time
from pathlib import Path
p = Path(__file__).parent
args = sys.argv[1:]
if args == ["host", "--json"]:
    sw = json.loads((p / "switches.json").read_text())
    for n in ("n1", "n2", "n3"):
        for b in (n + "-gpt", n + "-agy"):
            for lane in ("builds", "finishes"):
                if b in sw["hosts"] and sw["hosts"][b][lane] in ("on", "off:" + n):
                    sw["hosts"][b][lane] = "off:" + n if sw["hosts"][n][lane] == "off" else "on"
    print(json.dumps(sw))
    sys.exit(0)
if args == ["hosts", "get"]:
    print((p / "hosts.json").read_text())
    sys.exit(0)
if args == ["list", "--all", "--json"]:
    print((p / "queue.json").read_text())
    sys.exit(0)
with (p / "switch-calls").open("a") as f:
    f.write(json.dumps(args) + "\n")
if (p / "switch-exit").exists():
    sys.exit(int((p / "switch-exit").read_text()))
sw = json.loads((p / "switches.json").read_text())
verb, n = args[1], args[2]
only = ("builds", "finishes")
if len(args) >= 2 and args[-2] == "--lane":
    only, args = (args[-1],), args[:-2]
records = sw["switches"].setdefault(n, {"lanes": {}})["lanes"]
if verb == "off" and any(r.get("why") != "careen: draining for its roll" for x, r in records.items() if x in only):
    sys.exit(2)
for lane in only:
    old = records.get(lane, {})
    if verb == "on":
        if old.get("why") != "careen: draining for its roll" or not old.get("marked"):
            continue
        records.pop(lane)
    else:
        records[lane] = {"why": "careen: draining for its roll", "marked": True}
        if "--for" in args:
            records[lane]["until"] = int(time.time()) + 1800
    sw["hosts"][n][lane] = verb
(p / "switches.json").write_text(json.dumps(sw))
''', encoding="utf-8")
        for name in ("dispatch", "dispatch-queue"):
            self.stub(name, "exec %s %s \"$@\"" % (shlex.quote(sys.executable), shlex.quote(str(qpy))))

        gpy = self.d / "gcloud.py"
        gpy.write_text(r'''import datetime as dt, json, sys
from pathlib import Path
p = Path(__file__).parent
args = sys.argv[1:]
with (p / "gcloud-calls").open("a") as f:
    f.write(" ".join(args) + "\n")
groups = json.loads((p / "groups.json").read_text())
node = next(n for n in ("n1", "n2", "n3") if n in args or (n + "-agent") in args or ("--instances=" + n + "-agent") in args)
g = groups.get(node)
if g is None:
    sys.exit(1)
if args[1:3] == ["instance-groups", "managed"]:
    verb = args[3]
    if verb == "describe":
        print(json.dumps({"status": {"isStable": g["stable"]}, "targetSize": int(g["target"] == "RUNNING"),
                          "targetStoppedSize": int(g["target"] == "STOPPED"), "targetSuspendedSize": 0}))
    elif verb == "list-instances":
        print(json.dumps([{"instance": "https://x/zones/z/instances/%s-agent" % node,
                           "instanceStatus": g["status"], "targetStatus": g["target"]}]))
    elif verb == "recreate-instances":
        st = (p / "recreate-status").read_text().strip() if (p / "recreate-status").exists() else "SUCCESS"
        print(json.dumps([{"instanceName": "%s-agent" % node, "status": st}]))
else:
    ts = dt.datetime.fromtimestamp(g["started"], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(json.dumps({"lastStartTimestamp": ts}))
''', encoding="utf-8")
        self.stub("gcloud", "exec %s %s \"$@\"" % (shlex.quote(sys.executable), shlex.quote(str(gpy))))

        spy = self.d / "ssh.py"
        spy.write_text(r'''import json, sys
from pathlib import Path
p = Path(__file__).parent
host, cmd = sys.argv[-2], sys.argv[-1]
with (p / "ssh-calls").open("a") as f:
    f.write(json.dumps([host, cmd]) + "\n")
if "sync" in cmd and "btime" not in cmd:
    if (p / "sync-fail").exists():
        sys.exit(1)
    with (p / "sync-calls").open("a") as f:
        f.write(host + "\n")
    print("__drain_ok")
    sys.exit(0)
pr = json.loads((p / "probes.json").read_text()).get(host)
if not pr:
    sys.exit(255)
lines = ["host %s-agent" % host, "at %d" % int(pr["at"]), "boot %d" % int(pr["boot"]), "clis %d" % int(pr["clis"])]
if "logins" in pr and pr["logins"] is not None:
    lines.append("logins %d" % int(pr["logins"]))
if "floor" in pr and pr["floor"] is not None:
    lines.append("floor %d" % int(pr["floor"]))
if "stray" in pr and pr["stray"] is not None:
    lines.append("stray %s" % pr["stray"])
if isinstance(pr.get("df"), dict):
    df = pr["df"]
    lines.append("df %s %s %s" % (df["total_gb"], df["used_gb"], df["free_gb"]))
lines.append("__drain_ok")
print("\n".join(lines))
''', encoding="utf-8")
        self.stub("ssh", "exec %s %s \"$@\"" % (shlex.quote(sys.executable), shlex.quote(str(spy))))

        self.stub("deadman", 'printf "%%s %%s\\n" "$DEADMAN_HOST" "$*" >> "%s/deadman-calls"\nprintf "pinged for %%s\\n" "$DEADMAN_HOST"' % self.d)

    def tick(self, clean_fn=None, heartbeat_s=None):
        self.sync_state()
        with hands.locked(self.root):
            ledger = self.read_ledger()
            rc, row, p, dem, whys = roll.live_tick(self.common, self.cfg, ledger, self.root,
                                                   clean_fn=clean_fn, heartbeat_s=heartbeat_s)
        self.sw = json.loads((self.d / "switches.json").read_text())
        return rc, row, p

    def test_full_roll_from_lease_to_lift_and_sessions_audit(self):
        self.rows["n2"]["runs"] = [{"session": "sess0001", "started": int(self.now - 600), "state": "busy"}]
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("lease n2", row["acted"])
        self.assertTrue(row["ping"])
        self.assertIn("careen ping", (self.d / "deadman-calls").read_text())
        self.assertEqual("off", self.sw["hosts"]["n2"]["builds"])
        led = self.read_ledger()
        self.assertEqual("lease", led[-1]["event"])
        self.assertEqual("sess0001", led[-1]["sessions"][0]["session"])

        # Backdate lease so subsequent samples are after lease + SKEW
        led[-1]["at"] = self.now - 20 * MIN
        self.save_ledger(led)
        self.rows["n2"]["runs"] = []
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - 10 * MIN
        self.probes["n2"]["at"] = self.now - 10 * MIN
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual(["renew n2", "sample n2"], row["acted"])

        # Second distinct empty sample -> clean, last re-read, sync, recreate
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - 2 * MIN
        self.probes["n2"]["at"] = self.now - 2 * MIN
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("cleaning n2", row["acted"])
        self.assertIn("recreate n2", row["acted"])
        self.assertEqual(["n2"], (self.d / "sync-calls").read_text().splitlines())
        self.assertTrue(any("recreate-instances" in c for c in (self.d / "gcloud-calls").read_text().splitlines()))

        # Booting (old boot) -> renews, does not lift
        rc, row, p = self.tick()
        self.assertEqual("booting", next(v["phase"] for v in p["nodes"] if v["node"] == "n2"))
        self.assertEqual(["renew n2"], row["acted"])

        # New boot, rows not yet sampled since boot -> proving, renews
        new_boot = self.now + 30
        self.groups["n2"]["started"] = new_boot
        self.probes["n2"].update(boot=new_boot, at=self.now + 35)
        rc, row, p = self.tick()
        self.assertEqual("proving", next(v["phase"] for v in p["nodes"] if v["node"] == "n2"))
        self.assertEqual(["renew n2"], row["acted"])

        # All rows sampled since new boot, stray 0.0, df ok -> lift + rolled row with sessions & metrics
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = new_boot + 10
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("rolled n2", row["acted"])
        self.assertEqual({"builds": "on", "finishes": "on"}, self.sw["hosts"]["n2"])
        led = self.read_ledger()
        self.assertEqual("rolled", led[-1]["event"])
        self.assertEqual(0.0, led[-1]["stray"])
        self.assertEqual(60.0, led[-1]["df"]["free_gb"])
        self.assertEqual(["sess0001"], [s["session"] for s in led[-1]["sessions"]])

    def test_run_starting_between_samples_and_last_reread_stops_recreate(self):
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger.append(self.ev("lease", "n2", self.now - 20 * MIN))
        self.ledger.append(self.ev("sample", "n2", self.now - 10 * MIN,
                                   rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                   cli=[self.now - 10 * MIN, ""]))
        # A run starts between sample 1 and sample 2 -> does NOT clean or recreate
        self.rows["n2-gpt"]["runs"] = [{"session": "midrun99", "started": int(self.now - 3 * MIN), "state": "busy"}]
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertEqual(["renew n2", "sample n2"], row["acted"])
        self.assertFalse((self.d / "sync-calls").exists())
        self.assertEqual("midrun99", self.read_ledger()[-1]["sessions"][0]["session"])

        # Now prove empty in 2 samples, but a run starts DURING clean -> caught by last re-read!
        self.rows["n2-gpt"]["runs"] = []
        self.ledger = self.read_ledger()
        self.ledger.append(self.ev("sample", "n2", self.now - 5 * MIN,
                                   rows={r: [self.now - 5 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                   cli=[self.now - 5 * MIN, ""]))
        self.save_ledger()

        def late_run(node, h, cancel):
            self.rows["n2"]["runs"] = [{"session": "late0001", "started": int(self.now), "state": "waiting"}]
            (self.d / "hosts.json").write_text(json.dumps({"rows": self.rows, "retired": {}, "offline": None, "unreadable": None}))
            return True, None

        rc, row, _ = self.tick(clean_fn=late_run)
        self.assertEqual(3, rc)
        self.assertTrue(any("last re-read stopped recreate" in e for e in row["errors"]))
        self.assertFalse((self.d / "sync-calls").exists())
        self.assertNotIn("recreate", [r["event"] for r in self.read_ledger()])
        self.assertEqual("late0001", self.read_ledger()[-1]["sessions"][0]["session"])

    def test_typed_session_only_ssh_sees_and_unlisted_row_stop_recreate(self):
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger.append(self.ev("lease", "n2", self.now - 20 * MIN))
        self.ledger.append(self.ev("sample", "n2", self.now - 10 * MIN,
                                   rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                   cli=[self.now - 10 * MIN, ""]))
        self.probes["n2"]["clis"] = 1
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertEqual(["renew n2", "sample n2"], row["acted"])
        self.assertFalse((self.d / "sync-calls").exists())

        # Empty on tick read, then typed CLI appears before last re-read
        self.probes["n2"]["clis"] = 0
        self.save_ledger()

        def spawn_cli(node, h, cancel):
            self.probes["n2"]["clis"] = 1
            (self.d / "probes.json").write_text(json.dumps(self.probes))
            return True, None

        rc, row, _ = self.tick(clean_fn=spawn_cli)
        self.assertTrue(any("1 agent CLI" in e for e in row["errors"]))
        self.assertFalse((self.d / "sync-calls").exists())

        # Unlisted builder row appears before last re-read
        self.probes["n2"]["clis"] = 0
        self.save_ledger()

        def add_unlisted(node, h, cancel):
            self.rows["n2-cc"] = cases.row(self.now - MIN)
            (self.d / "hosts.json").write_text(json.dumps({"rows": self.rows, "retired": {}, "offline": None, "unreadable": None}))
            return True, None

        rc, row, _ = self.tick(clean_fn=add_unlisted)
        self.assertTrue(any("n2-cc is not in careen's config" in e for e in row["errors"]))
        self.assertFalse((self.d / "sync-calls").exists())

    def test_session_with_no_ended_row(self):
        # Run seen at lease and sample 1 never gets an `ended` row in queue.json; once live rows & ssh read empty, roll completes
        self.queue["entries"] = []  # no ended entry ever recorded
        self.rows["n2"]["runs"] = [{"session": "noend777", "started": int(self.now - 1000), "state": "busy"}]
        self.save_ledger()
        self.tick()
        led = self.read_ledger()
        led[-1]["at"] = self.now - 25 * MIN
        self.save_ledger(led)

        # Still alive with no ended row -> keeps waiting
        self.tick()
        self.assertFalse((self.d / "sync-calls").exists())

        # Disappears from runs (and no CLI alive), still no ended row in queue -> two empty samples -> recreates & logs session
        self.rows["n2"]["runs"] = []
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - 10 * MIN
        self.probes["n2"]["at"] = self.now - 10 * MIN
        self.tick()
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - 2 * MIN
        self.probes["n2"]["at"] = self.now - 2 * MIN
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("recreate n2", row["acted"])
        rec = [r for r in self.read_ledger() if r["event"] == "recreate"][-1]
        self.assertEqual(["noend777"], [s["session"] for s in rec["sessions"]])

    def test_failed_proof_on_stray_df_and_then_silence(self):
        recreated = self.now - 40 * MIN
        boot = self.now - 38 * MIN
        self.off("n2", MARK, self.now + 20 * MIN)
        self.ledger += [self.ev("lease", "n2", self.now - 90 * MIN),
                        self.ev("cleaning", "n2", self.now - 50 * MIN),
                        self.ev("recreate", "n2", recreated)]
        self.groups["n2"]["started"] = boot
        self.probes["n2"].update(boot=boot, at=self.now - 5, stray=0.45)
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - MIN
        self.save_ledger()

        # Proof fails on stray CPU alone (first 4 reads pass!) -> hold + 1 alarm + failed row
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("hold n2", row["acted"])
        self.assertEqual(1, len(self.issue_calls))
        self.assertIn("0.45 cores", self.issue_calls[0][1])
        self.assertEqual("failed", self.read_ledger()[-1]["event"])
        self.assertNotIn("until", self.sw["switches"]["n2"]["lanes"]["builds"])

        # Next tick still burning stray CPU -> stays held, does NOT lift, does NOT open a 2nd alarm
        self.ledger[0]["at"] = self.now - 9 * DAY  # n1 is due too and must wait
        rc, row, p = self.tick()
        self.assertEqual("failed", next(v["phase"] for v in p["nodes"] if v["node"] == "n2"))
        self.assertEqual([], row["acted"])
        self.assertEqual(1, len(self.issue_calls))

        # Then silence: ssh stops answering, rows go stale -> stays held, no 2nd alarm, n1 still waits
        self.probes["n2"] = None
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - 50 * MIN
        rc, row, p = self.tick()
        self.assertEqual("failed", next(v["phase"] for v in p["nodes"] if v["node"] == "n2"))
        self.assertEqual([], row["acted"])
        self.assertEqual(1, len(self.issue_calls))

        # Node comes back with stray 0 but low df (10 GB < 20 GB) -> STILL stays held
        self.probes["n2"] = {"at": self.now - 5, "boot": boot, "clis": 0, "logins": 4, "stray": 0.0,
                             "df": {"total_gb": 100.0, "used_gb": 90.0, "free_gb": 10.0}}
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - MIN
        rc, row, p = self.tick()
        self.assertEqual("failed", next(v["phase"] for v in p["nodes"] if v["node"] == "n2"))
        self.assertIn("10.0 GB free", next(v["why"] for v in p["nodes"] if v["node"] == "n2"))
        self.assertEqual(["hold n2"], row["acted"])   # its reason is no longer the CPU: written once more

        # Disk freed to 45 GB -> full proof passes -> lifts with rolled=True
        self.probes["n2"]["df"] = {"total_gb": 100.0, "used_gb": 55.0, "free_gb": 45.0}
        rc, row, _ = self.tick()
        self.assertIn("rolled n2", row["acted"])
        self.assertEqual("rolled", self.read_ledger()[-1]["event"])

    def test_clean_that_outlasts_the_lease_renews_and_pings(self):
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger += [self.ev("lease", "n2", self.now - 20 * MIN),
                        self.ev("sample", "n2", self.now - 10 * MIN,
                                rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                cli=[self.now - 10 * MIN, ""])]
        self.save_ledger()

        def slow_clean(node, h, cancel):
            for _ in range(12):
                if cancel.is_set():
                    return False, "cancelled"
                time.sleep(0.05)
            return True, None

        rc, row, _ = self.tick(clean_fn=slow_clean, heartbeat_s=0.12)
        self.assertEqual(0, rc, row)
        self.assertIn("recreate n2", row["acted"])
        calls = [json.loads(x) for x in (self.d / "switch-calls").read_text().splitlines()]
        renews = [c for c in calls if c[:4] == ["switch", "off", "n2", "--for"]]
        self.assertGreaterEqual(len(renews), 3)  # initial renew + heartbeat(s) + pre-sync renew
        pings = (self.d / "deadman-calls").read_text().splitlines()
        self.assertGreaterEqual(len(pings), 2)

        # If lease is lost during clean, heartbeat aborts clean and does NOT recreate
        (self.d / "sync-calls").unlink(missing_ok=True)
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 20 * MIN),
                       self.ev("sample", "n2", self.now - 10 * MIN,
                               rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                               cli=[self.now - 10 * MIN, ""])]
        self.save_ledger()
        aborted = threading.Event()

        def interrupted_clean(node, h, cancel):
            time.sleep(0.05)
            self.off("n2", "a person")
            (self.d / "switches.json").write_text(json.dumps(self.sw))
            if cancel.wait(timeout=3.0):
                aborted.set()
            return False, "aborted"

        rc, row, _ = self.tick(clean_fn=interrupted_clean, heartbeat_s=0.1)
        self.assertTrue(aborted.is_set())
        self.assertTrue(any("lease lost" in e for e in row["errors"]))
        self.assertFalse((self.d / "sync-calls").exists())

    def test_disarm_during_drain_vs_between_clean_and_proof(self):
        # 1. Disarm during drain (before clean): leaves lease to expire, writes no hold or call-off
        self.off("n2", MARK, self.now + 20 * MIN)
        self.ledger.append(self.ev("lease", "n2", self.now - 10 * MIN))
        self.save_ledger()
        self.sync_state()
        self.arm({"mode": "off"})
        with hands.locked(self.root):
            acted, errs = roll.disarm_holds(self.common, self.cfg, self.read_ledger(), self.root)
        self.assertEqual(([], []), (acted, errs))
        self.assertFalse((self.d / "switch-calls").exists())
        self.assertEqual("lease", careen.lane_words("n2", json.loads((self.d / "switches.json").read_text()), MARK, self.now)["builds"])

        # 2. Disarm between clean and proof (between ticks): holds with off --only-why and writes failed(disarmed=True)
        self.ledger.append(self.ev("cleaning", "n2", self.now - 5 * MIN))
        self.save_ledger()
        with hands.locked(self.root):
            acted, errs = roll.disarm_holds(self.common, self.cfg, self.read_ledger(), self.root)
        self.assertEqual((["hold n2 (disarmed)"], []), (acted, errs))
        sw = json.loads((self.d / "switches.json").read_text())
        self.assertEqual({"hold"}, set(careen.lane_words("n2", sw, MARK, self.now + 3600).values()))
        led = self.read_ledger()
        self.assertEqual("failed", led[-1]["event"])
        self.assertTrue(led[-1].get("disarmed"))
        self.assertEqual(0, len(self.issue_calls))  # disarm does not page a failure alarm

        # Re-arming later lifts the un-recreated node with rolled=False (age kept)
        self.arm({"mode": "live"})
        self.sw = sw
        rc, row, _ = self.tick()
        self.assertIn("lifted n2", row["acted"])
        self.assertEqual("lifted", self.read_ledger()[-1]["event"])

        # 3. Disarm mid-clean (during heartbeat): cancels clean, holds with off --only-why, no sync/recreate
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 20 * MIN),
                       self.ev("sample", "n2", self.now - 10 * MIN,
                               rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                               cli=[self.now - 10 * MIN, ""])]
        self.save_ledger()

        def disarm_mid_clean(node, h, cancel):
            time.sleep(0.05)
            self.arm({"mode": "off"})
            cancel.wait(timeout=3.0)
            return False, "disarmed"

        (self.d / "deadman-calls").unlink(missing_ok=True)
        rc, row, _ = self.tick(clean_fn=disarm_mid_clean, heartbeat_s=0.1)
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())
        self.assertFalse((self.d / "sync-calls").exists())
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))

    def test_called_off_drain_third_miss_and_persons_off_on_hold(self):
        # Two prior misses + current drain past drain_max_h -> queues missed alarm, calls off, writes called-off(miss=True)
        for i in range(2):
            self.ledger += [self.ev("lease", "n2", self.now - (3 - i) * DAY),
                            self.ev("called-off", "n2", self.now - (3 - i) * DAY + 6 * HOUR, miss=True)]
        self.off("n2", MARK, self.now + 20 * MIN)
        self.ledger.append(self.ev("lease", "n2", self.now - 6 * HOUR - 60))
        self.rows["n2"]["runs"] = [{"session": "longrun1", "started": int(self.now - 5 * HOUR), "state": "busy"}]
        self.save_ledger()

        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("call-off n2", row["acted"])
        self.assertEqual(1, len(self.issue_calls))
        self.assertIn("missed", self.issue_calls[0][0])
        led = self.read_ledger()
        self.assertEqual(("called-off", True), (led[-1]["event"], led[-1]["miss"]))
        self.assertEqual({"builds": "on", "finishes": "on"}, self.sw["hosts"]["n2"])

        # Person took both lanes during a failed proof -> hold still writes failed (no careen lease left), next tick closes
        self.off("n2", "the owner holds both")
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 90 * MIN),
                       self.ev("cleaning", "n2", self.now - 50 * MIN),
                       self.ev("recreate", "n2", self.now - 40 * MIN)]
        self.probes["n2"].update(boot=self.now - 38 * MIN, logins=3)
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertIn("hold n2", row["acted"])
        self.assertEqual("failed", self.read_ledger()[-1]["event"])
        rc, row, _ = self.tick()
        self.assertIn("close n2", row["acted"])
        self.assertEqual("lifted", self.read_ledger()[-1]["event"])

    def test_a_persons_timed_off_gets_no_failed_row_and_the_hold_takes_the_lane_once_open(self):
        for lanes in (("builds",), ("builds", "finishes")):
            with self.subTest(lanes):
                self.off("n2", MARK, self.now + 20 * MIN)
                for lane in lanes:
                    self.sw["switches"]["n2"]["lanes"][lane] = {"at": self.now, "why": "a person", "until": int(self.now + HOUR)}
                self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                               self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                               self.ev("lease", "n2", self.now - 90 * MIN),
                               self.ev("cleaning", "n2", self.now - 50 * MIN),
                               self.ev("recreate", "n2", self.now - 40 * MIN)]
                self.probes["n2"].update(boot=self.now - 38 * MIN, logins=3)
                self.save_ledger()
                rc, row, _ = self.tick()
                self.assertEqual(3, rc, row)
                self.assertTrue(any("ends by itself: builds until" in e for e in row["errors"]), row)
                self.assertNotIn("failed", [r["event"] for r in self.read_ledger()])

                for lane in lanes:   # the person's off ended: both lanes must end under careen's own hold
                    self.sw["switches"]["n2"]["lanes"].pop(lane)
                    self.sw["hosts"]["n2"][lane] = "on"
                rc, row, _ = self.tick()
                self.assertIn("hold n2", row["acted"])
                self.assertEqual("failed", self.read_ledger()[-1]["event"])
                words = careen.lane_words("n2", self.sw, MARK, time.time())
                self.assertEqual({"hold"}, set(words.values()))

    def rolling(self, *events, boot=None, lanes="on", **probe):
        """n2 with EVENTS ((name, minutes ago, fields)…) in its ledger, its lanes on or on careen's lease."""
        self.ledger = [self.ev("rolled", n, self.now - 3 * DAY, boot=self.now - 9 * DAY) for n in ("n1", "n3")]
        self.ledger += [self.ev(e, "n2", self.now - ago * MIN, **kw) for e, ago, kw in events]
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.sw["switches"].pop("n2", None)
        if lanes == "lease":
            self.off("n2", MARK, self.now + 20 * MIN)
        if boot is not None:
            probe["boot"] = self.now - boot * MIN
        self.probes["n2"].update(probe)
        self.save_ledger()

    def words(self):
        return list(careen.lane_words("n2", self.sw, MARK, time.time()).values())

    def test_a_disarm_never_holds_over_a_lease_that_is_gone_on_the_old_boot(self):
        for mode in ("off", "advise"):
            self.rolling(("lease", 90, {}), ("cleaning", 60, {}))
            self.arm({"mode": mode})
            with self.subTest(mode):
                rc, row, _ = self.tick()
                self.assertEqual((0, ["call-off n2 (disarmed)"]), (rc, row["acted"]), row)
                self.assertEqual(["on", "on"], self.words())
                self.assertEqual(("called-off", False), (self.read_ledger()[-1]["event"], self.read_ledger()[-1]["miss"]))

    def test_a_disarm_during_the_clean_leaves_a_persons_on(self):
        self.rolling(("lease", 20, {}), ("sample", 10, {"rows": {r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                                       "cli": [self.now - 10 * MIN, ""]}), lanes="lease")

        def taken(node, h, cancel):
            self.arm({"mode": "off"})
            sw = json.loads((self.d / "switches.json").read_text())
            sw["switches"].pop("n2")
            sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
            (self.d / "switches.json").write_text(json.dumps(sw))
            return False, "stopped"

        _, row, _ = self.tick(clean_fn=taken)
        self.assertIn("call-off n2 (disarmed)", row["acted"])
        self.assertEqual(["on", "on"], self.words())

    def test_a_disarm_ends_a_proved_open_node_as_rolled_and_holds_an_unproved_one(self):
        for logins, act, words in ((4, "rolled n2", "on"), (3, "hold n2 (disarmed)", "hold")):
            self.rolling(("lease", 90, {}), ("cleaning", 50, {}), ("recreate", 40, {}), boot=38, logins=logins)
            self.arm({"mode": "off"})
            with self.subTest(act):
                _, row, _ = self.tick()
                self.assertEqual([act], row["acted"], row)
                self.assertEqual([words] * 2, self.words())

    def test_an_arm_record_with_a_non_boolean_armed_is_unread(self):
        for armed in ("no", None, 0, 1):
            self.arm({"mode": "live", "armed": armed})
            with self.subTest(armed):
                self.assertEqual("unread", roll.arm_state(self.common)[0])

    def test_a_rearmed_tick_leaves_the_lane_a_person_opened_after_the_hold(self):
        for ago in (5, 40):
            self.rolling(("lease", 90, {}), ("cleaning", ago + 5, {}), ("recreate", ago, {}), ("failed", ago - 1, {"boot": None, "disarmed": True}),
                         boot=ago - 2, logins=3)
            self.off("n2", MARK, lanes=("finishes",))
            with self.subTest(ago):
                self.tick()
                self.assertEqual(["on", "hold"], self.words())

    def test_a_lift_whose_row_was_lost_still_ends_as_rolled(self):
        self.rolling(("lease", 90, {}), ("cleaning", 50, {}), ("recreate", 40, {}), boot=38, lanes="lease", logins=4, stray=0)
        real = hands.Hands.switch

        def no_readback(h, name, move):
            got = real(h, name, move)
            return (False, "the lane switches did not answer now", None) if move == "lift" else got

        with mock.patch.object(hands.Hands, "switch", no_readback):
            self.tick()
        self.assertEqual("passed", self.read_ledger()[-1]["event"])
        self.assertEqual(["on", "on"], self.words())
        self.probes["n2"]["stray"] = 0.02   # work it took since the lift
        _, row, _ = self.tick()
        self.assertEqual(["rolled n2"], row["acted"], row)
        self.assertEqual(("rolled", 0), (self.read_ledger()[-1]["event"], self.read_ledger()[-1]["stray"]))
        self.assertEqual([], self.issue_calls)

    def test_an_unread_arm_record_holds_an_unproved_node_with_no_row(self):
        self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, lanes="lease", logins=3)
        (self.cfg_dir / roll.ARM_KEY).write_text("{torn")
        for acted in (["hold n2 (arm record unread)"], []):
            rc, row, _ = self.tick()
            self.assertEqual((2, acted), (rc, row["acted"]), row)
            self.assertEqual(["hold", "hold"], self.words())
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])
        self.arm({"mode": "live"})
        self.probes["n2"]["logins"] = 4
        _, row, _ = self.tick()
        self.assertEqual(["rolled n2"], row["acted"], row)

    def test_a_renewal_with_no_answer_is_asked_again_while_the_lease_has_time(self):
        self.rolling(("lease", 20, {}), lanes="lease")
        self.sync_state()
        h, real = hands.Hands(self.common, self.cfg, self.root), hands.Hands.switch
        for margin, misses, want in ((300, 2, "ok"), (roll.LEASE_S + 1, 99, "lease-lost")):
            asked = []

            def switch(h, name, move, asked=asked, misses=misses):
                asked.append(move)
                return (False, "did not answer", None) if len(asked) <= misses else real(h, name, move)

            def work(cancel, asked=asked, misses=misses):
                end = time.monotonic() + 10
                while len(asked) <= misses and not cancel.is_set() and time.monotonic() < end:
                    time.sleep(0.02)
                return True, None

            with self.subTest(want), hands.locked(self.root), mock.patch.object(roll, "LEASE_MARGIN_S", margin), \
                    mock.patch.object(hands.Hands, "switch", switch):
                self.assertEqual(want, roll._run_with_heartbeat(self.common, h, "n2", time.time(), work, heartbeat_s=0.05)[0])

    def test_a_pending_alarm_is_filed_on_a_disarmed_tick_and_on_one_that_judges_no_node(self):
        for why in ("off", "rows"):
            self.rolling()
            self.issue_calls.clear()
            with hands.locked(self.root):
                hands.Hands(self.common, self.cfg, self.root).queue_alarm("n2", "failed", self.now - (HOUR if why == "off" else DAY), "its proof")
            if why == "off":
                self.arm({"mode": "off"})
            else:
                self.arm({"mode": "live"})
            real = live.read
            unread = mock.patch.object(live, "read", lambda c, cfg: (dict(real(c, cfg)[0], hosts=None), ["hosts"]))
            with self.subTest(why), unread if why == "rows" else contextlib.nullcontext():
                _, row, _ = self.tick()
                self.assertEqual((1, []), (len(self.issue_calls), row["alarms_pending"]), row)

    def test_one_ssh_read_outlasts_its_inner_limits(self):
        inner = [int(x) for x in re.findall(r"timeout (\d+) ", live.PROBE)]
        self.assertEqual(3, len(inner))
        self.assertGreaterEqual(live.SSH_S, sum(inner) + 15)

    def ready(self):
        self.rolling(("lease", 20, {}), ("sample", 10, {"rows": {r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                                       "cli": [self.now - 10 * MIN, ""]}), lanes="lease")
        (self.d / "gcloud-calls").write_text("")

    def recreates(self):
        return (self.d / "gcloud-calls").read_text().count("recreate-instances")

    def test_a_session_or_a_persons_on_during_sync_stops_the_recreate(self):
        real = live.ssh_try

        def typed():
            probes = json.loads((self.d / "probes.json").read_text())
            probes["n2"]["clis"] = 1
            (self.d / "probes.json").write_text(json.dumps(probes))

        def opened():
            sw = json.loads((self.d / "switches.json").read_text())
            sw["switches"].pop("n2")
            sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
            (self.d / "switches.json").write_text(json.dumps(sw))

        def busy():
            self.rows["n2-gpt"]["runs"] = [{"session": "insync01", "started": int(self.now), "state": "busy"}]
            (self.d / "hosts.json").write_text(json.dumps({"rows": self.rows, "retired": {}, "offline": None, "unreadable": None}))

        for change, said in ((typed, "1 agent CLI(s) alive"), (opened, "lease no longer stands"), (busy, "1 run(s): busy")):
            self.ready()

            def during(node, script, timeout=live.SSH_S, cancel=None, change=change):
                if script == "sync":
                    change()
                return real(node, script, timeout=timeout, cancel=cancel)

            with self.subTest(said), mock.patch.object(live, "ssh_try", during):
                rc, row, _ = self.tick()
                self.assertEqual(3, rc, row)
                self.assertTrue(any(said in e for e in row["errors"]), row)
                self.assertEqual(0, self.recreates())
                self.assertNotIn("recreate", [r["event"] for r in self.read_ledger()])

    def test_a_clean_at_its_limit_is_stopped(self):
        self.ready()
        stopped = []

        def slow(node, h, cancel):
            h.cfg["bars"]["clean_max_h"] = 0   # the limit comes while it runs
            stopped.append(cancel.wait(timeout=20))
            return True, None

        with mock.patch.dict(self.cfg["bars"]):
            rc, row, _ = self.tick(clean_fn=slow, heartbeat_s=0.2)
        self.assertEqual((3, [True]), (rc, stopped), row)
        self.assertIn("n2 clean: cleaning exceeded clean_max_h", row["errors"])
        self.assertFalse((self.d / "sync-calls").exists())

    def test_a_group_that_does_not_read_leaves_no_recreate_row(self):
        self.ready()
        real, missed = live.group, []

        def group(cfg, node):
            if (self.d / "sync-calls").exists() and not missed:
                missed.append(1)
                return None, "its group: miss"
            return real(cfg, node)

        with mock.patch.object(live, "group", group):
            rc, row, _ = self.tick()
        self.assertEqual((3, ["n2 recreate: its group: miss"], 0), (rc, row["errors"], self.recreates()))
        self.assertEqual("cleaning", self.read_ledger()[-1]["event"])
        _, row, _ = self.tick()   # nothing was sent, so the clean is simply planned again
        self.assertIn("recreate n2", row["acted"], row)
        self.assertEqual(1, self.recreates())

    def test_a_term_stops_the_child_before_the_lock_is_let_go(self):
        slow = self.stub("slow-work", 'echo $$ > "%s/pid.tmp" && mv "%s/pid.tmp" "%s/pid"; sleep 60' % (self.d, self.d, self.d))

        def term():
            end = time.monotonic() + 20
            while not ((self.d / "pid").exists() and live.LIVE) and time.monotonic() < end:
                time.sleep(0.02)
            os.kill(os.getpid(), signal.SIGTERM)

        before = signal.getsignal(signal.SIGTERM)
        killer = threading.Thread(target=term, daemon=True)
        with self.assertRaises(SystemExit) as got, roll.term_raises():
            killer.start()
            roll._run_with_heartbeat(self.common, hands.Hands(self.common, self.cfg, self.root), "n2", self.now,
                                     lambda c: live.run([slow], 60, cancel=c), heartbeat_s=30.0)
        killer.join(timeout=5)
        self.assertEqual((143, before), (got.exception.code, signal.getsignal(signal.SIGTERM)))
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.d / "pid").read_text()), 0)

    def test_a_disarm_calls_off_a_recreation_the_cloud_never_made(self):
        rolled = (("lease", 90, {}), ("cleaning", 50, {}))
        self.arm({"mode": "off"})
        for ago, held, last in ((5, False, "failed"), (40, False, "called-off"), (40, True, "called-off")):
            self.rolling(*rolled, ("recreate", ago, {}), *([("failed", ago - 1, {"boot": None, "disarmed": True})] if held else []), boot=9 * 24 * 60)
            if held:
                self.off("n2", MARK)
            with self.subTest(ago=ago, held=held):
                self.tick()
                self.assertEqual(last, self.read_ledger()[-1]["event"])
                self.assertEqual(["hold" if last == "failed" else "on"] * 2, self.words())

    def test_a_disarm_keeps_the_hold_while_the_group_is_unstable_or_the_node_is_silent(self):
        self.arm({"mode": "off"})
        group, probe = dict(self.groups["n2"]), dict(self.probes["n2"])
        for what, why in (("unstable", "n2: its group is not stable and running"), ("unread", "n2: its group: "), ("silent", "n2: ssh did not answer")):
            for held in (False, True):
                self.groups["n2"], self.probes["n2"] = dict(group), dict(probe)
                self.rolling(("lease", 90, {}), ("cleaning", 50, {}), ("recreate", 40, {}),
                             *([("failed", 39, {"boot": None, "disarmed": True})] if held else []), boot=9 * 24 * 60, lanes="lease")
                if held:
                    self.off("n2", MARK)
                if what == "unstable":
                    self.groups["n2"]["stable"] = False
                elif what == "unread":
                    self.groups["n2"] = None
                else:
                    self.probes["n2"] = None
                with self.subTest(what=what, held=held):
                    rc, row, _ = self.tick()
                    self.assertEqual((3, ["hold", "hold"]), (rc, self.words()))
                    self.assertEqual("failed", self.read_ledger()[-1]["event"])
                    self.assertTrue(any(e.startswith(why) for e in row["errors"]), row)

    def test_an_opened_nodes_new_work_fails_no_proof(self):
        for stray, held, arm in ((0.7, False, "live"), (0.7, False, "off"), (None, False, "live"), (0.7, True, "live")):
            self.arm({"mode": arm})
            self.rolling(("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 48, {}), boot=46, logins=4, stray=stray,
                         lanes="lease" if held else "on")
            with self.subTest(stray=stray, held=held, arm=arm):
                _, row, _ = self.tick()
                self.assertEqual("failed" if held else "rolled", self.read_ledger()[-1]["event"], row)
                self.assertEqual(["hold" if held else "on"] * 2, self.words())

    def test_a_person_who_opens_a_failed_roll_ends_it_as_lifted_only_where_it_failed_on_cpu(self):
        cpu = {"why": "ended runs' units burn 0.7 cores"}
        for stray, why, last in ((0.7, {}, "lifted"), (0.7, cpu, "lifted"), (None, {"why": "ended runs' CPU did not read"}, "lifted"),
                                 (0, cpu, "rolled"), (0.7, {"why": "3 of 4 logins signed in"}, "rolled")):
            self.rolling(("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 48, {}), ("failed", 20, dict(why, boot=self.now - 46 * MIN)),
                         boot=46, logins=4, stray=stray)
            with self.subTest(stray=stray, why=why):
                _, row, _ = self.tick()
                events = [r["event"] for r in self.read_ledger()[2:] if r["event"] in ("lifted", "rolled")]
                self.assertEqual([last], events, row)

    def test_a_person_who_opens_an_old_boot_mid_tick_keeps_it_past_a_torn_outbox(self):
        for recreated in (False, True):
            self.rolling(("lease", 60, {}), ("cleaning", 30, {}), *([("recreate", 20, {})] if recreated else []),
                         boot=18 if recreated else 9 * 24 * 60, lanes="lease", logins=3)
            (self.root / "careen-alarms.json").write_text("{torn")
            real = hands.Hands.switch

            def switch(h, name, move):
                if move == "renew":   # the person's `dispatch host on` lands between the tick's read and its renewal
                    sw = json.loads((self.d / "switches.json").read_text())
                    sw["switches"].pop("n2", None)
                    sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
                    (self.d / "switches.json").write_text(json.dumps(sw))
                return real(h, name, move)

            with self.subTest(recreated=recreated), mock.patch.object(hands.Hands, "switch", switch):
                rc, row, _ = self.tick()
                self.assertEqual((2, ["hold" if recreated else "on"] * 2), (rc, self.words()), row)

    def test_a_ledger_that_does_not_read_lets_no_leased_node_reopen(self):
        tool = cases.Tool.load_tool(self)
        a = types.SimpleNamespace(dry_run=False, fixture=None, config=None, now=None, json=False, n=1, days=None)
        for mode, want in (("live", "lease"), ("off", "hold"), ("advise", "hold")):
            self.arm({"mode": mode})
            self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, lanes="lease", logins=3)
            self.save_ledger(self.ledger + [{"at": 1}])
            self.sync_state()
            before = self.sw["switches"]["n2"]["lanes"]["builds"]["until"]
            with self.subTest(mode), mock.patch.object(tool, "common", self.common), \
                    mock.patch.object(tool.live, "state_dir", return_value=self.root), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(2, tool.cmd_tick(a))
                self.sw = json.loads((self.d / "switches.json").read_text())
                self.assertEqual([want] * 2, self.words())
                self.assertEqual(self.ledger + [{"at": 1}], self.read_ledger())
                if mode == "live":
                    self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], before)

    def test_a_drain_held_over_an_unread_ledger_is_called_off_once_it_reads(self):
        for mode, last in (("off", "called-off"), ("live", "lifted")):
            self.arm({"mode": mode})
            self.rolling(("lease", 60, {}))
            self.off("n2", MARK)
            with self.subTest(mode):
                _, row, _ = self.tick()
                self.assertEqual(["on", "on"], self.words(), row)
                self.assertIn(last, [r["event"] for r in self.read_ledger()])

    def test_a_mended_drain_that_booted_since_or_does_not_answer_stays_held(self):
        self.arm({"mode": "off"})
        probe = dict(self.probes["n2"])
        for boot, why, lanes in ((18, "n2: it booted after its drain began", careen.LANES), (18, "n2: it booted after its drain began", ("finishes",)),
                                 (None, "n2: ssh did not answer", careen.LANES)):
            self.probes["n2"] = dict(probe)
            self.rolling(("lease", 60, {}), boot=boot, logins=1)
            self.off("n2", MARK, lanes=lanes)
            if boot is None:
                self.probes["n2"] = None
            with self.subTest(why=why, lanes=lanes):
                for _ in range(2):   # said and asked again each tick
                    rc, row, _ = self.tick()
                    self.assertEqual((3, ["hold", "hold"], "lease"), (rc, self.words(), self.read_ledger()[-1]["event"]), row)
                    self.assertIn(why, row["errors"])
        self.probes["n2"] = probe   # it answers, on its old boot
        _, row, _ = self.tick()
        self.assertEqual((["call-off n2 (never recreated)"], ["on", "on"]), (row["acted"], self.words()), row)

    def test_an_unread_ledger_takes_the_lane_a_persons_timed_off_gives_back(self):
        for mode in ("off", "live"):
            self.arm({"mode": mode})
            self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, lanes="lease", logins=3)
            self.save_ledger(self.ledger + [{"at": 1}])
            self.sw["switches"]["n2"]["lanes"]["builds"] = {"at": self.now, "why": "a person", "until": int(self.now + HOUR)}
            with self.subTest(mode):
                for _ in range(2):   # the error stays while the person's off stands
                    rc, row, _ = self.tick()
                    self.assertEqual((2, ["other", "hold"]), (rc, self.words()), row)
                    self.assertTrue(any("ends by itself: builds until" in e for e in row["errors"]), row)
                self.sw["switches"]["n2"]["lanes"].pop("builds")
                self.sw["hosts"]["n2"]["builds"] = "on"
                _, row, _ = self.tick()
                self.assertEqual((["hold n2 (ledger unread)"], ["hold", "hold"]), (row["acted"], self.words()), row)
                _, row, _ = self.tick()
                self.assertEqual(([], ["hold", "hold"]), (row["acted"], self.words()), row)

    def test_a_held_proof_that_comes_to_fail_on_cpu_is_written_and_ends_as_lifted(self):
        for first in ("no new boot 20 min after its recreation", "3 of 4 logins signed in"):
            for stray in (0.7, None):
                self.issues.clear()
                self.rolling(("lease", 130, {}), ("cleaning", 100, {}), ("recreate", 90, {}), ("failed", 69, {"boot": None, "why": first}),
                             boot=65, logins=4, stray=stray)
                self.off("n2", MARK)
                with self.subTest(first=first, stray=stray):
                    for _ in range(2):   # one row more, and one only
                        _, row, _ = self.tick()
                        self.assertEqual(2, [r["event"] for r in self.read_ledger()].count("failed"), row)
                    self.assertEqual(["hold", "hold"], self.words())
                    self.sw["switches"].pop("n2")
                    self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
                    _, row, _ = self.tick()
                    events = [r["event"] for r in self.read_ledger()[2:]]
                    self.assertEqual((True, False), ("lifted" in events, "rolled" in events), row)

    def test_an_unarmed_tick_ends_a_held_roll_a_person_opened_as_rolled_once_it_passes(self):
        cpu = {"why": "ended runs' units burn 0.7 cores"}
        self.arm({"mode": "off"})
        for fields, probe, last in (({"disarmed": True}, {}, "rolled"), ({"why": "3 of 4 logins signed in"}, {"stray": 0.7}, "rolled"),
                                    ({"disarmed": True}, {"logins": 3}, "failed"), (cpu, {"stray": 0.7}, "failed")):
            self.rolling(("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 48, {}), ("failed", 45, dict(fields, boot=None)),
                         boot=46, **dict({"logins": 4, "stray": 0}, **probe))
            with self.subTest(fields=fields, probe=probe):
                _, row, _ = self.tick()
                self.assertEqual((last, ["rolled n2"] if last == "rolled" else []), (self.read_ledger()[-1]["event"], row["acted"]), row)
                self.assertEqual(["on", "on"], self.words())

    def test_an_unarmed_tick_leaves_a_failed_proofs_hold_on_an_old_boot(self):
        self.arm({"mode": "off"})
        self.rolling(("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 48, {}), ("failed", 20, {"boot": None, "why": "no new boot"}), boot=9 * 24 * 60)
        self.off("n2", MARK)
        _, row, _ = self.tick()
        self.assertEqual(([], ["hold", "hold"], "failed"), (row["acted"], self.words(), self.read_ledger()[-1]["event"]), row)

    def test_a_stale_switch_answer_still_renews_under_an_unread_ledger(self):
        self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, lanes="lease", logins=3)
        self.save_ledger(self.ledger + [{"at": 1}])
        until, real = self.sw["switches"]["n2"]["lanes"]["builds"]["until"], live.read
        with mock.patch.object(live, "read", lambda c, cfg: (dict(real(c, cfg)[0], switches=dict(self.sw, offline="busy")), ["switches"])):
            rc, row, _ = self.tick()
        self.assertEqual((2, ["renew n2"]), (rc, row["acted"]), row)
        self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], until)

    def test_a_ledger_or_log_that_does_not_open_or_mend_keeps_the_leases(self):
        tool = cases.Tool.load_tool(self)
        a = types.SimpleNamespace(dry_run=False, fixture=None, config=None, now=None, json=False, n=1, days=None)
        for name, torn in (("ledger", b"\xff\n"), ("ticks", b"x" * 70000)):
            for mode, want in (("live", "lease"), ("off", "hold")):
                self.arm({"mode": mode})
                self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, lanes="lease", logins=3)
                (self.root / "careen-ticks.jsonl").write_bytes(b"")
                with (self.root / ("careen-%s.jsonl" % name)).open("ab") as f:
                    f.write(torn)
                self.sync_state()
                before, err = self.sw["switches"]["n2"]["lanes"]["builds"]["until"], io.StringIO()
                with self.subTest(name=name, mode=mode), mock.patch.object(tool, "common", self.common), \
                        mock.patch.object(tool.live, "state_dir", return_value=self.root), \
                        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    self.assertEqual(2, tool.cmd_tick(a))
                    self.sw = json.loads((self.d / "switches.json").read_text())
                    self.assertEqual([want] * 2, self.words(), err.getvalue())
                    self.assertIn("acted: %s n2" % ("renew" if mode == "live" else "hold"), err.getvalue())
                    if mode == "live":
                        self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], before)

    def unwritable(self):
        """Every ledger row fails from now on, as on a full disk."""
        real = live.write_row

        def write(path, row):
            if "ledger" in path.name:
                raise OSError(28, "No space left on device")
            return real(path, row)

        return mock.patch.object(live, "write_row", write)

    def test_a_ledger_that_cannot_be_written_lets_no_unproved_node_reopen(self):
        passed = ("passed", 15, {"boot": self.now - 18 * MIN, "stray": 0.0})
        for ago, more, torn in ((20, (), False), (20, (passed,), False), (60, (passed,), False), (60, (passed,), True)):
            self.rolling(("lease", 90, {}), ("cleaning", 70, {}), ("recreate", ago, {}), *more, boot=ago - 2, lanes="lease", logins=3)
            self.ledger[0]["boot"] = self.now - 20 * DAY   # n1, first in the order, owes a `proved` row
            self.save_ledger()
            (self.root / "careen-alarms.json").write_text("{torn" if torn else "{}")
            (self.d / "deadman-calls").write_text("")
            with self.subTest(ago=ago, passed=bool(more), torn=torn), self.unwritable():
                rc, row, _ = self.tick()
                want = "hold" if more else "lease"   # with no `passed` word to take back its lease is renewed
                self.assertEqual((2, [want] * 2), (rc, self.words()), row)
                if not more:
                    self.assertIn("renew n2", row["acted"])
                self.assertTrue(any(e.startswith("ledger not written: ") for e in row["errors"]), row)
                self.assertEqual("", (self.d / "deadman-calls").read_text())

    def test_an_unarmed_tick_whose_first_row_fails_still_holds_the_next_node(self):
        self.arm({"mode": "off"})
        self.rolling(("lease", 90, {}), ("cleaning", 50, {}), ("recreate", 40, {}), boot=38, lanes="lease", logins=3)
        self.save_ledger(self.ledger + [self.ev("lease", "n1", self.now - 60 * MIN)])   # n1 owes a `called-off` row
        with self.unwritable():
            rc, row, _ = self.tick()
        self.assertEqual((2, ["hold", "hold"]), (rc, self.words()), row)
        self.assertTrue(any(e.startswith("ledger not written: n1: ") for e in row["errors"]), row)

    def test_a_half_hold_is_completed_while_the_hosts_rows_do_not_read(self):
        real = live.read
        for other in ("lease", "on"):
            self.rolling(("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 50, {}), boot=48, lanes=other, logins=3)
            self.off("n2", MARK, lanes=("builds",))
            with self.subTest(other), mock.patch.object(live, "read", lambda c, cfg: (dict(real(c, cfg)[0], hosts=None), ["hosts"])):
                for acted in (["hold n2 (complete partial hold)"], []):
                    rc, row, _ = self.tick()
                    self.assertEqual((3, acted, ["hold", "hold"]), (rc, row["acted"], self.words()), row)

    def test_a_persons_on_during_the_last_reread_stops_the_recreate(self):
        for where in ("hosts", "probe"):
            self.ready()
            calls, hosts, probe = [], hands.Hands.hosts, live.probe

            def opened():
                calls.append(1)
                if len(calls) == (2 if where == "hosts" else 3):   # the look after `sync`, its lanes read already
                    sw = json.loads((self.d / "switches.json").read_text())
                    sw["switches"].pop("n2", None)
                    sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
                    (self.d / "switches.json").write_text(json.dumps(sw))

            def read_hosts(h):
                opened()
                return hosts(h)

            def read_probe(node, *a, **kw):
                if node["name"] == "n2":
                    opened()
                return probe(node, *a, **kw)

            patch = mock.patch.object(hands.Hands, "hosts", read_hosts) if where == "hosts" else mock.patch.object(live, "probe", read_probe)
            with self.subTest(where), patch:
                rc, row, _ = self.tick()
                self.assertEqual((3, 0), (rc, self.recreates()), row)
                self.assertTrue(any("lease no longer stands" in e for e in row["errors"]), row)
                self.assertNotIn("recreate", [r["event"] for r in self.read_ledger()])
                self.assertEqual(2 if where == "hosts" else 3, len(calls))

    def test_the_lease_margin_outlasts_the_worst_renewal_round(self):
        worst = roll.PING_S + roll.RENEW_AGAIN_S + 5 * live.FLEET_S + 15   # two asks, the write, two asks, then the worker's end
        self.assertGreater(roll.LEASE_MARGIN_S, worst)
        self.assertGreater(roll.LEASE_S - roll.HEARTBEAT_S, roll.LEASE_MARGIN_S)

    def test_a_held_proof_whose_cpu_has_since_read_0_is_written_and_ends_as_rolled(self):
        for why in ("3 of 4 logins signed in; ended runs' CPU did not read", "3 of 4 logins signed in; ended runs' units burn 0.3 cores"):
            self.rolling(("lease", 130, {}), ("cleaning", 100, {}), ("recreate", 90, {}), ("failed", 69, {"boot": None, "why": why}),
                         boot=65, logins=3, stray=0.0)
            self.off("n2", MARK)
            with self.subTest(why):
                probe = self.probes["n2"]
                self.probes["n2"] = None   # a silent node says nothing of its CPU
                self.tick()
                self.assertEqual(1, [r["event"] for r in self.read_ledger()].count("failed"))
                self.probes["n2"] = probe
                for _ in range(2):
                    _, row, _ = self.tick()
                    self.assertEqual(2, [r["event"] for r in self.read_ledger()].count("failed"), row)
                self.sw["switches"].pop("n2")
                self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
                self.probes["n2"].update(logins=4, stray=0.7)
                _, row, _ = self.tick()
                self.assertEqual("rolled", self.read_ledger()[-1]["event"], row)

    def test_an_unarmed_tick_completes_a_mended_drains_half_hold(self):
        self.arm({"mode": "off"})
        self.rolling(("lease", 25, {}), boot=18, lanes="lease", logins=3)
        self.off("n2", MARK, lanes=("builds",))
        rc, row, _ = self.tick()
        self.assertEqual((3, ["hold n2 (not proved)"], ["hold", "hold"]), (rc, row["acted"], self.words()), row)

    def test_an_unread_arm_record_claims_no_hold_where_a_person_holds_both_lanes(self):
        self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, logins=3)
        self.off("n2", "a person")
        (self.cfg_dir / roll.ARM_KEY).write_text("{torn")
        rc, row, _ = self.tick()
        self.assertEqual((2, [], ["other", "other"]), (rc, row["acted"], self.words()), row)
        self.assertFalse((self.d / "switch-calls").exists())

    def test_a_row_that_fails_after_the_recreation_leaves_what_was_done_in_the_log(self):
        self.ready()
        real, write = hands.Hands.group, live.write_row

        def group(h, name, verb, **kw):
            self.arm({"mode": "off"})
            return real(h, name, verb, **kw)

        def row_fails(path, row):
            if row.get("event") == "failed":
                raise OSError(28, "No space left on device")
            return write(path, row)

        with mock.patch.object(hands.Hands, "group", group), mock.patch.object(live, "write_row", row_fails):
            rc, row, _ = self.tick()
        self.assertEqual((2, ["hold", "hold"]), (rc, self.words()), row)
        self.assertIn("recreate n2", row["acted"])
        self.assertTrue(any(e.startswith("ledger not written: n2: its `failed` row: ") for e in row["errors"]), row)

    def live_cli(self, *patches):
        """(exit code, all it printed) of `careen tick` on this state."""
        tool, said = cases.Tool.load_tool(self), io.StringIO()
        a = types.SimpleNamespace(dry_run=False, fixture=None, config=None, now=None, json=False, n=1, days=None)
        self.sync_state()
        with contextlib.ExitStack() as st:
            for p in (mock.patch.object(tool, "common", self.common), mock.patch.object(tool.live, "state_dir", return_value=self.root)) + patches:
                st.enter_context(p)
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                rc = tool.cmd_tick(a)
        self.sw = json.loads((self.d / "switches.json").read_text())
        return rc, said.getvalue()

    def test_a_tick_that_cannot_write_at_all_still_says_what_it_did(self):
        for mode in ("live", "off", "advise"):
            self.arm({"mode": mode})
            self.rolling(("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 50, {}), boot=48, lanes="lease", logins=3)
            (self.root / "careen-alarms.json").write_text("{}")
            with self.subTest(mode):
                rc, said = self.live_cli(mock.patch.object(live, "write_row", side_effect=OSError(28, "No space left on device")))
                self.assertEqual((2, ["hold", "hold"]), (rc, self.words()), said)
                self.assertIn("ledger not written: n2: its `failed` row: ", said)
                self.assertIn("the tick is not logged: ", said)

    def test_an_unread_arm_record_between_rolls_is_in_the_log(self):
        self.rolling()
        (self.cfg_dir / roll.ARM_KEY).write_text("{torn")
        rc, said = self.live_cli()
        self.assertEqual(2, rc, said)
        kept = json.loads((self.root / "careen-ticks.jsonl").read_text().splitlines()[-1])
        self.assertEqual(([], False), (kept["acted"], kept["dry"]))
        self.assertTrue(kept["refused"])

    def test_the_log_says_a_passed_word_was_taken_back(self):
        tool = cases.Tool.load_tool(self)
        for boot, end in ((self.now, "n2 passed"), (None, "n2 passed: taken back")):
            self.assertTrue(tool.log_words(self.ev("passed", "n2", self.now, boot=boot)).endswith(end))

    def test_a_failed_proof_inside_its_grace_takes_the_passed_word_back(self):
        for torn in (False, True):
            self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 10, {}), boot=8, lanes="lease", logins=1)
            self.ledger.append(self.ev("passed", "n2", self.now - 5 * MIN, boot=self.now - 8 * MIN, stray=0.0))
            self.save_ledger()
            if torn:
                (self.root / "careen-alarms.json").write_text("{torn")
            with self.subTest(outbox_torn=torn):
                _, row, _ = self.tick()
                self.assertEqual(["renew n2"], row["acted"])
                self.assertEqual(("passed", None), (self.read_ledger()[-1]["event"], self.read_ledger()[-1]["boot"]))

    def open_lane(self, lane):
        """A person's `on` over careen's word on one LANE of n2."""
        self.sw["switches"]["n2"]["lanes"].pop(lane)
        self.sw["hosts"]["n2"][lane] = "on"

    def test_a_failed_proof_takes_the_passed_word_back_whatever_the_lanes(self):
        for lanes in ("other and lease", "hold"):
            for torn in (False, True):
                self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 10, {}),
                             ("passed", 5, {"boot": self.now - 8 * MIN, "stray": 0.0}), boot=8, lanes="lease", logins=3)
                if lanes == "hold":
                    self.off("n2", MARK)
                else:
                    self.off("n2", "a person", lanes=("builds",))
                outbox = self.root / "careen-alarms.json"
                if torn:
                    outbox.write_text("{torn")
                with self.subTest(lanes=lanes, outbox_torn=torn):
                    self.tick()
                    self.assertIn(("passed", None), [(r["event"], r.get("boot")) for r in self.read_ledger()])
                    outbox.unlink(missing_ok=True)
                    self.open_lane("finishes")
                    if lanes == "hold":
                        self.open_lane("builds")
                    _, row, _ = self.tick()
                    self.assertNotIn("rolled", [r["event"] for r in self.read_ledger() if r["node"] == "n2"], row)

    def test_one_lane_a_person_opened_during_the_proof_is_not_judged_on_cpu(self):
        for on_cpu in (False, True):   # one that failed on that CPU while shut still stands
            failed = [("failed", 30, {"boot": self.now - 46 * MIN, "why": "ended runs' units burn 0.5 cores"})] if on_cpu else []
            self.rolling(("lease", 90, {}), ("cleaning", 50, {}), ("recreate", 48, {}), *failed, boot=46, lanes="lease", stray=0.5)
            self.open_lane("builds")
            if on_cpu:
                self.off("n2", MARK, lanes=("finishes",))
            with self.subTest(on_cpu=on_cpu):
                _, row, _ = self.tick()
                if on_cpu:
                    self.assertNotIn("rolled n2", row["acted"])
                else:
                    self.assertEqual((["rolled n2"], [], ["on", "on"]), (row["acted"], self.issue_calls, self.words()), row)

    def test_half_a_hold_is_no_persons_lane_and_a_passed_word_needs_both_lanes(self):
        half = [("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 50, {})]
        self.rolling(*half, boot=48, lanes="lease", stray=0.5)
        self.off("n2", MARK, lanes=("finishes",))
        self.open_lane("builds")   # its lease ran out beside the hold
        _, row, _ = self.tick()
        self.assertEqual(["hold n2"], row["acted"], row)
        self.rolling(*half, ("passed", 40, {"boot": self.now - 48 * MIN, "stray": 0.0}), boot=48, lanes="lease", logins=3)
        self.open_lane("builds")
        self.tick()
        rows = [(r["event"], r.get("boot")) for r in self.read_ledger() if r["node"] == "n2"]
        self.assertIn(("passed", None), rows)
        self.assertNotIn("rolled", [e for e, _ in rows])

    def test_a_disarm_during_the_last_look_stops_the_recreation(self):
        real = roll._last_look
        for arm in ('{"mode": "off"}', "{torn"):
            self.arm({"mode": "live"})
            self.ready()

            def look(h, node, arm=arm):
                got = real(h, node)
                (self.cfg_dir / roll.ARM_KEY).write_text(arm)
                return got

            with self.subTest(arm), mock.patch.object(roll, "_last_look", look):
                self.tick()
                self.assertEqual(0, self.recreates())
                self.assertNotIn("recreate", [r["event"] for r in self.read_ledger()])

    def test_an_armed_tick_leaves_the_lane_a_person_opened_before_the_recreation(self):
        full = self.probes["n2"]
        for silent, boot, acted in ((False, 9 * 24 * 60, ["call-off n2"]), (True, None, ["call-off n2"]), (False, 20, ["hold n2"])):
            self.probes["n2"] = dict(full)
            self.rolling(("lease", 60, {}), ("cleaning", 30, {}), boot=boot, lanes="lease", logins=3)
            self.off("n2", MARK)
            self.open_lane("builds")
            if silent:
                self.probes["n2"] = None
            with self.subTest(silent=silent, boot=boot):   # one that booted since its lease was recreated: its row is lost
                _, row, _ = self.tick()
                self.assertEqual(acted, row["acted"], row)
                self.assertEqual((["on", "on"], 0) if acted == ["call-off n2"] else (["hold", "hold"], 1), (self.words(), len(self.issue_calls)))

    def test_a_node_that_passed_and_was_lifted_is_not_held_over_a_silent_tick(self):
        probe, group = self.probes["n2"], self.groups["n2"]
        for word in (True, False):
            for road in ("live", "off", "outbox"):
                self.probes["n2"], self.groups["n2"] = dict(probe), group
                self.rolling(("lease", 90, {}), ("cleaning", 60, {}), ("recreate", 50, {}),
                             *([("passed", 20, {"boot": self.now - 48 * MIN, "stray": 0.0})] if word else []), boot=48)
                self.probes["n2"] = self.groups["n2"] = None
                self.arm({"mode": "off" if road == "off" else "live"})
                outbox = self.root / "careen-alarms.json"
                if road == "outbox":
                    outbox.write_text("{torn")
                self.issue_calls.clear()
                with self.subTest(word=word, road=road):
                    _, row, _ = self.tick()
                    self.assertEqual(["on", "on"] if word else ["hold", "hold"], self.words(), row)
                    self.assertEqual(0 if word or road != "live" else 1, len(self.issue_calls))
                outbox.unlink(missing_ok=True)

    def test_an_unproved_open_node_past_its_grace_is_held_while_the_hosts_rows_do_not_read(self):
        real = live.read
        for ago, word, acted in ((120, False, ["hold n2 (not proved)"]), (15, False, []), (120, True, [])):
            self.rolling(("lease", 200, {}), ("cleaning", ago + 10, {}), ("recreate", ago, {}),
                         *([("passed", 5, {"boot": self.now - (ago - 2) * MIN, "stray": 0.0})] if word else []), boot=ago - 2, logins=3)
            with self.subTest(ago=ago, word=word), mock.patch.object(live, "read", lambda c, cfg: (dict(real(c, cfg)[0], hosts=None), ["hosts"])):
                _, row, _ = self.tick()
                self.assertEqual((acted, ["hold"] * 2 if acted else ["on"] * 2), (row["acted"], self.words()), row)

    def test_an_unarmed_tick_leaves_the_lane_a_person_opened_before_the_recreation(self):
        for mode, acted, words in (("off", ["call-off n2 (disarmed)"], ["on", "on"]), ("advise", ["call-off n2 (disarmed)"], ["on", "on"]),
                                   ("torn", [], ["on", "hold"])):
            self.rolling(("lease", 60, {}), ("cleaning", 30, {}), lanes="lease")
            self.off("n2", MARK)
            self.open_lane("builds")
            self.arm({"mode": mode})
            with self.subTest(mode):
                _, row, _ = self.tick()
                self.assertEqual((acted, words), (row["acted"], self.words()), row)
                self.assertEqual("called-off" if acted else "cleaning", self.read_ledger()[-1]["event"])

    def test_an_arm_record_torn_mid_tick_then_off_holds_the_node(self):
        for mode in ("off", "advise"):
            self.arm({"mode": "live"})
            self.ready()
            real = hands.Hands.group

            def group(h, name, verb, **kw):
                (self.cfg_dir / roll.ARM_KEY).write_text("{torn")
                return real(h, name, verb, **kw)

            states, arm = [], roll.arm_state

            def state(common):
                got = arm(common)
                states.append(got[0])
                if states[-1] == "unread" and states[-2] == "live":   # read torn once, then mended to MODE
                    self.arm({"mode": mode})
                return got

            with self.subTest(mode), mock.patch.object(hands.Hands, "group", group), mock.patch.object(roll, "arm_state", state):
                rc, row, _ = self.tick()
                self.assertEqual((2, "hold n2 (disarmed)"), (rc, row["acted"][-1]), row)
                self.assertEqual(["hold", "hold"], self.words())

    def test_a_disarm_ends_a_drain_whose_lease_is_over_as_no_miss(self):
        for lanes, want in (("lease", "lease"), ("on", "called-off")):
            self.arm({"mode": "off"})
            self.rolling(("lease", 7 * 60, {}), lanes=lanes)
            with self.subTest(lanes):
                _, row, _ = self.tick()
                last = self.read_ledger()[-1]
                self.assertEqual((want, [] if lanes == "lease" else ["call-off n2 (disarmed)"]), (last["event"], row["acted"]), row)
                self.assertFalse(last.get("miss"))
                self.assertEqual([lanes] * 2, self.words())
        self.rolling(("lease", 7 * 60, {}))
        self.off("n2", MARK, self.now + 20 * MIN, lanes=("builds",))   # one lane still on the lease: it runs out by itself
        self.tick()
        self.assertEqual(("lease", ["lease", "on"]), (self.read_ledger()[-1]["event"], self.words()))

    def test_a_session_typed_during_the_last_probe_stops_the_recreate(self):
        for clis, why in ((1, "1 agent CLI(s) alive"), (None, "ssh did not answer")):
            self.ready()
            (self.d / "sync-calls").unlink(missing_ok=True)
            real = live.probe

            def probe(node):
                got = real(node)
                if (self.d / "sync-calls").exists():   # the full read counted none, and then a person logs in
                    self.probes["n2"] = dict(full, clis=clis) if clis else None
                    (self.d / "probes.json").write_text(json.dumps(self.probes))
                return got

            full = dict(self.probes["n2"])
            with self.subTest(why), mock.patch.object(live, "probe", probe):
                rc, row, _ = self.tick()
                self.assertEqual((3, ["n2 last re-read stopped recreate: ssh: " + why], 0), (rc, row["errors"], self.recreates()))
                self.assertEqual("sample", self.read_ledger()[-1]["event"])
            self.probes["n2"] = full

    def test_the_recreate_row_keeps_the_drains_last_cpu_and_disk(self):
        self.ready()
        self.probes["n2"]["stray"] = 2.68
        self.tick()
        row = next(r for r in self.read_ledger() if r["event"] == "recreate")
        self.assertEqual((2.68, 60.0), (row["stray"], row["df"]["free_gb"]))

    def test_the_log_says_what_a_live_tick_did_and_what_failed(self):
        tool = cases.Tool.load_tool(self)
        row = {"at": self.now, "dry": False, "nodes": [{"node": "n2", "phase": "proving"}], "moves": [{"move": "lift", "node": "n2"}],
               "refused": [], "acted": [], "errors": ["n2 lift: switch lift: exit 6"]}
        self.assertTrue(tool.log_words(row).endswith("| error: n2 lift: switch lift: exit 6"), tool.log_words(row))
        self.assertTrue(tool.log_words(dict(row, acted=["renew n2"])).endswith("| renew n2; error: n2 lift: switch lift: exit 6"))
        self.assertTrue(tool.log_words(dict(row, dry=True, errors=[])).endswith("| lift n2"))
        self.assertTrue(tool.log_words(dict(row, dry=True, acted=["hold n2"], errors=[])).endswith("| lift n2; did hold n2"))
        self.assertTrue(tool.log_words(dict(row, moves=[], errors=[], refused=["n1: young"])).endswith("| n1: young"))
        owed = dict(row, moves=[], errors=[], refused=["no node is due"], alarms_pending=["careen-abc: logbook down"], ping_why="deadman ping: refused")
        self.assertTrue(tool.log_words(owed).endswith("| alarm pending: careen-abc: logbook down; deadman ping: refused"), tool.log_words(owed))

    def test_a_unit_that_ends_between_its_open_and_its_read_is_passed_over(self):
        proc, cg = self.d / "proc", self.d / "cgroup"
        proc.mkdir()
        for u in "ab":
            unit = cg / ("user.slice/user-1000.slice/app.slice/run.dispatch.%s.scope" % u)
            unit.mkdir(parents=True)
            (unit / "cpu.stat").write_text("usage_usec 1000\n")
            (unit / "cgroup.procs").write_text("")
        (cg / "cgroup.controllers").write_text("cpu\n")
        for code, want in (("ENODEV", ["stray 0.0000"]), ("EIO", [])):
            gone = ("import builtins, errno, io\nreal, seen = builtins.open, []\nclass Gone(io.StringIO):\n"
                    " def read(self, *a): raise OSError(errno.%s, 'gone')\n"
                    "def opened(p, *a, **k):\n if str(p).endswith('dispatch.b.scope/cpu.stat'):\n  seen.append(p)\n"
                    "  if len(seen) == 2: return Gone()\n return real(p, *a, **k)\nbuiltins.open = opened\n" % code)
            r = subprocess.run([sys.executable, "-I", "-c", gone + live.PROBE_METRICS, str(proc), str(cg), "0.05", str(self.d)],
                               capture_output=True, text=True, timeout=15)
            with self.subTest(code):
                self.assertEqual((0, want), (r.returncode, [x for x in r.stdout.splitlines() if x.startswith("stray")]), r.stderr)

    def test_a_stop_during_a_childs_start_still_ends_the_child(self):
        real, pids = subprocess.Popen._execute_child, []
        for which, want in ((signal.SIGTERM, SystemExit), (signal.SIGINT, KeyboardInterrupt)):
            def start(p, *a, **kw):
                real(p, *a, **kw)
                pids.append(p.pid)
                os.kill(os.getpid(), which)

            live.STOP.clear()
            old = signal.signal(signal.SIGINT, signal.default_int_handler)   # a suite started with & has it ignored
            try:
                with self.subTest(which), mock.patch.object(subprocess.Popen, "_execute_child", start):
                    with self.assertRaises(want), roll.term_raises():
                        live.run(["sleep", "60"], 60)
                    self.assertEqual((set(), set()), (live.LIVE, live.BUSY))
                    with self.assertRaises(ProcessLookupError):
                        os.kill(pids[-1], 0)
            finally:
                signal.signal(signal.SIGINT, old)

    def test_a_second_term_never_cuts_the_first_ones_cleanup(self):
        real, sent = live.end_group, []

        def end(p):   # the second one lands right before the child is ended
            sent.append(p)
            os.kill(os.getpid(), signal.SIGTERM)
            real(p)

        killer = threading.Thread(target=self.term_once_live, daemon=True)
        with mock.patch.object(live, "end_group", end), self.assertRaises(SystemExit), roll.term_raises():
            killer.start()
            live.run(["sleep", "60"], 60)
        killer.join(timeout=5)
        self.assertIsNotNone(sent[0].returncode)

    def term_once_live(self):
        end = time.monotonic() + 20
        while not live.LIVE and time.monotonic() < end:
            time.sleep(0.02)
        os.kill(os.getpid(), signal.SIGTERM)

    def test_a_term_during_the_reads_ends_the_tick_at_once(self):
        slow = self.stub("slow-read", "sleep 60")
        killer, began = threading.Thread(target=self.term_once_live, daemon=True), time.monotonic()
        with mock.patch.object(live, "fleet", lambda *a: ({}, [live.ask_json([slow], 50)[1]])), \
                mock.patch.object(live, "one_node", lambda cfg, n: ((None, None), [live.ask_json([slow], 50)[1]])):
            with self.assertRaises(SystemExit) as got, roll.term_raises():
                killer.start()
                live.read(self.common, self.cfg)
        killer.join(timeout=5)
        self.assertEqual(143, got.exception.code)
        self.assertLess(time.monotonic() - began, 30)
        self.assertEqual((set(), True), (live.LIVE, live.STOP.is_set()))

    def test_a_passed_proof_is_lifted_past_an_alarm_outbox_that_does_not_read(self):
        self.rolling(("lease", 60, {}), ("cleaning", 40, {}), ("recreate", 30, {}), boot=28, lanes="lease", logins=4)
        (self.root / "careen-alarms.json").write_text("{torn")
        rc, row, _ = self.tick()
        self.assertEqual((2, ["rolled n2"], False), (rc, row["acted"], row["ping"]), row)
        self.assertEqual(["passed", "rolled"], [r["event"] for r in self.read_ledger()][-2:])

    def test_a_rolling_nodes_lease_is_renewed_while_the_hosts_rows_do_not_read(self):
        self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, lanes="lease", logins=3)
        until = self.sw["switches"]["n2"]["lanes"]["builds"]["until"]
        real = live.read
        with mock.patch.object(live, "read", lambda c, cfg: (dict(real(c, cfg)[0], hosts=None), ["hosts"])):
            rc, row, _ = self.tick()
        self.assertEqual((3, ["renew n2"]), (rc, row["acted"]), row)
        self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], until)

    def test_a_persons_off_whose_end_does_not_read_holds_for_good(self):
        self.rolling()
        self.off("n2", "a person")
        for until, want in (("tomorrow", 0), (None, 0), (int(self.now + HOUR), 2)):
            for lane in careen.LANES:
                self.sw["switches"]["n2"]["lanes"][lane]["until"] = until
            with self.subTest(until):
                self.assertEqual(want, len(careen.ending("n2", self.sw, MARK, self.now)))

    def test_a_later_failed_proof_takes_the_passed_word_back(self):
        self.rolling(("lease", 90, {}), ("cleaning", 50, {}), ("recreate", 40, {}), ("passed", 5, {"boot": self.now - 38 * MIN}),
                     boot=38, lanes="lease", logins=3)
        (self.d / "switch-exit").write_text("6")
        self.tick()
        (self.d / "switch-exit").unlink()
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}   # the lease ended before any hold was written
        self.sw["switches"].pop("n2")
        _, row, _ = self.tick()
        self.assertEqual(["hold n2"], row["acted"], row)

    def test_a_hold_with_no_drain_is_one_alarm_whatever_its_boot_reads(self):
        self.rolling(boot=300, logins=3)
        self.off("n2", MARK)
        got = {"switches": self.sw}
        self.assertEqual({int(self.now)}, {roll._alarm_since(got, self.cfg, "n2", None, b) for b in (None, self.now - HOUR, self.now)})

    def test_an_unarmed_tick_that_held_a_node_is_in_the_log(self):
        tool = cases.Tool.load_tool(self)
        self.rolling(("lease", 60, {}), ("cleaning", 30, {}), ("recreate", 20, {}), boot=18, lanes="lease", logins=3)
        self.sync_state()
        (self.cfg_dir / roll.ARM_KEY).write_text("{torn")
        a = types.SimpleNamespace(dry_run=False, fixture=None, config=None, now=None, json=False, n=1, days=None)
        out = io.StringIO()
        with mock.patch.object(tool, "common", self.common), mock.patch.object(tool.live, "state_dir", return_value=self.root), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(2, tool.cmd_tick(a))
            self.assertEqual(0, tool.cmd_log(a))
        self.assertIn("hold n2 (arm record unread)", out.getvalue())

    def test_crash_in_each_phase(self):
        # 1. Crash after lease row, before switch("lease") -> next tick sees lost, writes called-off(miss=False)
        self.ledger.append(self.ev("lease", "n2", self.now - 10 * MIN))
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertIn("call-off n2", row["acted"])
        self.assertEqual(("called-off", False), (self.read_ledger()[-1]["event"], self.read_ledger()[-1]["miss"]))

        # 2. Crash after cleaning row, before recreate -> next tick cleans again while empty and recreates
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 25 * MIN),
                       self.ev("sample", "n2", self.now - 15 * MIN,
                               rows={r: [self.now - 15 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                               cli=[self.now - 15 * MIN, ""]),
                       self.ev("cleaning", "n2", self.now - 10 * MIN)]
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertIn("recreate n2", row["acted"])

        # 3. Crash after recreate row, before gcloud ran -> old boot waits past boot_max_min -> hold -> lifts rolled=False
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 90 * MIN),
                       self.ev("cleaning", "n2", self.now - 50 * MIN),
                       self.ev("recreate", "n2", self.now - 25 * MIN)]
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertIn("hold n2", row["acted"])
        self.assertEqual("failed", self.read_ledger()[-1]["event"])
        rc, row, _ = self.tick()
        self.assertIn("lifted n2", row["acted"])
        self.assertEqual("lifted", self.read_ledger()[-1]["event"])  # age kept (not rolled)

        # 4. Crash after switch("hold"), before failed row -> next tick writes hold + failed, no duplicate alarm
        self.off("n2", MARK)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 90 * MIN),
                       self.ev("cleaning", "n2", self.now - 50 * MIN),
                       self.ev("recreate", "n2", self.now - 40 * MIN)]
        self.probes["n2"].update(boot=self.now - 38 * MIN, logins=3)
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertIn("hold n2", row["acted"])
        self.assertEqual("failed", self.read_ledger()[-1]["event"])

        # 5. Crash after switch("lift"), before rolled row -> next tick lifts again and writes rolled
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.sw["switches"].pop("n2", None)
        self.probes["n2"]["logins"] = 4
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - MIN
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertIn("rolled n2", row["acted"])
        self.assertEqual("rolled", self.read_ledger()[-1]["event"])

        # 6. Crash after switch("call-off"), before called-off row -> next tick writes called-off keeping miss=True
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 6 * HOUR - 60)]
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertIn("call-off n2", row["acted"])
        self.assertEqual(("called-off", True), (self.read_ledger()[-1]["event"], self.read_ledger()[-1]["miss"]))

    def test_cpu_stat_probe_counts_short_lived_children_and_df(self):
        proc = self.d / "proc"
        cg = self.d / "cgroup"
        (cg / "cgroup.controllers").parent.mkdir(parents=True)
        (cg / "cgroup.controllers").write_text("cpu memory\n")
        svc = "user" + "@" + "1000.service"   # split: helloworld reads the literal systemd unit name as an e-mail
        live_u = cg / ("user.slice/user-1000.slice/%s/app.slice/run.dispatch.live.scope" % svc)
        ended_u = cg / ("user.slice/user-1000.slice/%s/app.slice/run.dispatch.ended.scope" % svc)
        for u in (live_u, ended_u):
            u.mkdir(parents=True)
        # Live unit has an active claude CLI (pid 101); ended unit has no CLI (and no surviving process at t1!)
        (proc / "101").mkdir(parents=True)
        (proc / "101/comm").write_text("claude\n")
        (proc / "101/cmdline").write_bytes(b"claude\0-p\0")
        (proc / "101/cgroup").write_text("0::/user.slice/user-1000.slice/%s/app.slice/run.dispatch.live.scope\n" % svc)
        (live_u / "cgroup.procs").write_text("101\n")
        (live_u / "cpu.stat").write_text("usage_usec 1000000\n")
        (ended_u / "cgroup.procs").write_text("")
        (ended_u / "cpu.stat").write_text("usage_usec 500000\n")

        # Steadily advance cpu.stat across the subprocess's whole run (immune to slow Python startup on loaded runners):
        # live grows 5x faster (ignored), ended grows ~0.5 cores from children that came and went (counted).
        stop = threading.Event()

        def bump():
            lv, ev = 1000000, 500000
            while not stop.wait(0.05):
                lv += 250000
                ev += 25000
                (live_u / "cpu.stat").write_text("usage_usec %d\n" % lv)
                (ended_u / "cpu.stat").write_text("usage_usec %d\n" % ev)

        t = threading.Thread(target=bump, daemon=True)
        t.start()
        try:
            r = subprocess.run([sys.executable, "-I", "-c", live.PROBE_METRICS, str(proc), str(cg), "0.3", str(self.d)],
                               capture_output=True, text=True, timeout=15)
        finally:
            stop.set()
            t.join(timeout=5)
        self.assertEqual(0, r.returncode, r.stderr)
        lines = ["host n1-agent", "at 100", "boot 50", "clis 0"] + r.stdout.splitlines()
        parsed = live.read_probe(self.cfg["nodes"][0], lines)
        self.assertIsNotNone(parsed)
        self.assertIn("df", parsed)
        self.assertGreater(parsed["df"]["total_gb"], 0)
        self.assertGreater(parsed["stray"], 0.1)  # ~0.5 cores counted from ended unit, not ~5.0 from live unit
        self.assertLess(parsed["stray"], 2.0)

        # Unreadable cpu.stat omits stray (never falsely reports 0.0)
        (ended_u / "cpu.stat").chmod(0o000)
        try:
            ru = subprocess.run([sys.executable, "-I", "-c", live.PROBE_METRICS, str(proc), str(cg), "0.05", str(self.d)],
                                capture_output=True, text=True, timeout=15)
            parsedu = live.read_probe(self.cfg["nodes"][0], ["host n1-agent", "at 100", "boot 50", "clis 0"] + ru.stdout.splitlines())
            if os.geteuid() != 0:
                self.assertNotIn("stray", parsedu)
        finally:
            (ended_u / "cpu.stat").chmod(0o644)

        # Remove ended unit -> stray is 0.0
        (ended_u / "cpu.stat").unlink()
        (ended_u / "cgroup.procs").unlink()
        ended_u.rmdir()
        r2 = subprocess.run([sys.executable, "-I", "-c", live.PROBE_METRICS, str(proc), str(cg), "0.05", str(self.d)],
                            capture_output=True, text=True, timeout=15)
        parsed2 = live.read_probe(self.cfg["nodes"][0], ["host n1-agent", "at 100", "boot 50", "clis 0"] + r2.stdout.splitlines())
        self.assertEqual(0.0, parsed2["stray"])

    def test_live_tick_cli_gates_and_arm_modes(self):
        tool = cases.Tool.load_tool(self)

        def args(**kw):
            return types.SimpleNamespace(**dict({"dry_run": False, "fixture": None, "config": None, "now": None, "json": False}, **kw))

        def run_gate(**kw):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = tool.cmd_tick(args(**kw))
            return rc, out.getvalue(), err.getvalue()

        with mock.patch.object(tool, "common", self.common), mock.patch.object(tool.live, "state_dir", return_value=self.root):
            # Session marker refused first even on desk host
            with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
                rc, _, err = run_gate()
                self.assertEqual(2, rc)
                self.assertIn("a session never", err)
            # Roster node refused
            self.common.host_name = lambda: "n1"
            rc, _, err = run_gate()
            self.assertEqual(2, rc)
            self.assertIn("a node of careen's own", err)
            # Non-desk host refused
            self.common.host_name = lambda: "other-host"
            rc, _, err = run_gate()
            self.assertEqual(2, rc)
            self.assertIn("not the desk's host", err)
            self.common.host_name = lambda: "desk"
            # Unreadable arm record refused
            (self.cfg_dir / roll.ARM_KEY).write_text("{bad")
            rc, _, err = run_gate()
            self.assertEqual(2, rc)
            self.assertIn("arm record does not read", err)
            # Dangling symlink arm record refused
            (self.cfg_dir / roll.ARM_KEY).unlink()
            (self.cfg_dir / roll.ARM_KEY).symlink_to(self.d / "missing-arm")
            rc, _, err = run_gate()
            self.assertEqual(2, rc)
            self.assertIn("dangling link", err)
            (self.cfg_dir / roll.ARM_KEY).unlink()
            # Absent arm record -> off (exit 0, writes nothing)
            rc, out, _ = run_gate()
            self.assertEqual(0, rc)
            self.assertIn("not armed", out)
            self.assertFalse((self.root / "careen-ledger.jsonl").exists())
            # Advise mode -> logs dry tick, writes no switch or ledger
            self.arm({"mode": "advise"})
            rc, _, _ = run_gate()
            self.assertEqual(0, rc)
            self.assertFalse((self.d / "switch-calls").exists())
            ticks = [json.loads(x) for x in (self.root / "careen-ticks.jsonl").read_text().splitlines()]
            self.assertEqual(True, ticks[-1]["dry"])

            # Advise mode surfaces disarm_holds errors and actions in text, JSON and ticks log
            self.off("n2", MARK, self.now + 20 * MIN)
            self.ledger += [self.ev("lease", "n2", self.now - 10 * MIN), self.ev("cleaning", "n2", self.now - 5 * MIN)]
            self.save_ledger()
            self.sync_state()
            (self.d / "switch-exit").write_text("6")
            rc, out, _ = run_gate(json=True)
            self.assertEqual(3, rc)
            payload = json.loads(out)
            self.assertTrue(payload.get("errors"))
            ticks = [json.loads(x) for x in (self.root / "careen-ticks.jsonl").read_text().splitlines()]
            self.assertTrue(ticks[-1].get("errors"))
            (self.d / "switch-exit").unlink()
            rc, out, _ = run_gate(json=True)
            self.assertEqual(0, rc)
            self.assertIn("hold n2 (disarmed)", json.loads(out).get("acted", []))

    def test_cpu_stat_non_utf8_and_unreadable_slice_fail_closed(self):
        proc = self.d / "proc2"
        cg = self.d / "cg2"
        svc = "user" + "@" + "1000.service"
        app = cg / ("user.slice/user-1000.slice/%s/app.slice" % svc)
        ended = app / "run.dispatch.ended.scope"
        ended.mkdir(parents=True)
        (cg / "cgroup.controllers").write_text("cpu memory\n")
        (ended / "cgroup.procs").write_text("201\n")
        (ended / "cpu.stat").write_text("usage_usec 500000\n")
        (proc / "201").mkdir(parents=True)
        (proc / "201/comm").write_bytes(b"bad\xffname\n")
        (proc / "201/cmdline").write_bytes(b"bad\xffarg\0")
        (proc / "201/cgroup").write_bytes(b"0::/user.slice/\xff/app.slice/run.dispatch.x.scope\n")
        r = subprocess.run([sys.executable, "-I", "-c", live.PROBE_METRICS, str(proc), str(cg), "0.05", str(self.d)],
                           capture_output=True, text=True, timeout=15)
        self.assertEqual(0, r.returncode, r.stderr)
        parsed = live.read_probe(self.cfg["nodes"][0], ["host n1-agent", "at 100", "boot 50", "clis 0"] + r.stdout.splitlines())
        self.assertEqual(0.0, parsed["stray"])

        # Unreadable app.slice must omit stray rather than printing stray 0.0
        if os.geteuid() != 0:
            app.chmod(0o000)
            try:
                r2 = subprocess.run([sys.executable, "-I", "-c", live.PROBE_METRICS, str(proc), str(cg), "0.05", str(self.d)],
                                    capture_output=True, text=True, timeout=15)
                parsed2 = live.read_probe(self.cfg["nodes"][0], ["host n1-agent", "at 100", "boot 50", "clis 0"] + r2.stdout.splitlines())
                self.assertNotIn("stray", parsed2)
            finally:
                app.chmod(0o755)

    def _enable_sigint(self):
        import signal
        # Backgrounded suites (lighthouse/tests/check.sh's `run_one &`) inherit SIGINT as SIG_IGN,
        # which Python preserves at startup so os.kill(pid, SIGINT) would never raise KeyboardInterrupt.
        old = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, old)
        if hasattr(signal, "pthread_sigmask"):
            old_mask = signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT})
            self.addCleanup(signal.pthread_sigmask, signal.SIG_SETMASK, old_mask)
        return signal

    def test_heartbeat_interrupt_cancels_and_stops_child_before_unlock(self):
        signal = self._enable_sigint()
        slow = self.stub(
            "slow-work",
            'echo $$ > "%s/child.pid.tmp" && mv "%s/child.pid.tmp" "%s/child.pid"; sleep 60' % (self.d, self.d, self.d),
        )
        seen_cancel = []
        ready = threading.Event()

        def work(cancel):
            res = live.run([slow], 60, cancel=cancel)
            seen_cancel.append(cancel.is_set())
            return res

        def send_sigint():
            began = time.monotonic()
            while (not (self.d / "child.pid").exists() or not live.LIVE) and time.monotonic() - began < 20:
                time.sleep(0.02)
            if (self.d / "child.pid").exists() and live.LIVE:
                ready.set()
                os.kill(os.getpid(), signal.SIGINT)

        h = hands.Hands(self.common, self.cfg, self.root)
        killer = threading.Thread(target=send_sigint, daemon=True)
        killer.start()
        started = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            roll._run_with_heartbeat(self.common, h, "n2", self.now, work, heartbeat_s=30.0)
        elapsed = time.monotonic() - started
        killer.join(timeout=5)
        self.assertTrue(ready.is_set())
        self.assertLess(elapsed, 15.0)
        self.assertEqual([True], seen_cancel)
        self.assertEqual(set(), live.LIVE)
        self.assertTrue(live.STOP.is_set())
        pid = int((self.d / "child.pid").read_text().strip())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_heartbeat_interrupt_on_worker_thread_wakes_promptly(self):
        signal = self._enable_sigint()
        if not hasattr(signal, "pthread_kill"):
            self.skipTest("no signal.pthread_kill on this platform")
        slow = self.stub(
            "slow-worker-sig",
            'echo $$ > "%s/worker.pid.tmp" && mv "%s/worker.pid.tmp" "%s/worker.pid"; sleep 60' % (self.d, self.d, self.d),
        )
        seen_cancel = []
        ready = threading.Event()

        def work(cancel):
            res = live.run([slow], 60, cancel=cancel)
            seen_cancel.append(cancel.is_set())
            return res

        def send_to_worker():
            began = time.monotonic()
            while (not (self.d / "worker.pid").exists() or not live.LIVE) and time.monotonic() - began < 20:
                time.sleep(0.02)
            if (self.d / "worker.pid").exists() and live.LIVE:
                ready.set()
                signal.pthread_kill(threading.get_ident(), signal.SIGINT)

        h = hands.Hands(self.common, self.cfg, self.root)
        killer = threading.Thread(target=send_to_worker, daemon=True)
        killer.start()
        started = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            roll._run_with_heartbeat(self.common, h, "n2", self.now, work, heartbeat_s=30.0)
        elapsed = time.monotonic() - started
        killer.join(timeout=5)
        self.assertTrue(ready.is_set())
        self.assertLess(elapsed, 15.0)
        self.assertEqual([True], seen_cancel)
        self.assertEqual(set(), live.LIVE)
        self.assertTrue(live.STOP.is_set())
        pid = int((self.d / "worker.pid").read_text().strip())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_heartbeat_interrupt_right_after_thread_start_stops_child(self):
        slow = self.stub(
            "slow-start",
            'echo $$ > "%s/start.pid.tmp" && mv "%s/start.pid.tmp" "%s/start.pid"; sleep 60' % (self.d, self.d, self.d),
        )
        seen_cancel = []

        def work(cancel):
            res = live.run([slow], 60, cancel=cancel)
            seen_cancel.append(cancel.is_set())
            return res

        real_start = threading.Thread.start

        def start_then_interrupt(thread_self):
            real_start(thread_self)
            began = time.monotonic()
            while (not (self.d / "start.pid").exists() or not live.LIVE) and time.monotonic() - began < 20:
                time.sleep(0.02)
            raise KeyboardInterrupt

        h = hands.Hands(self.common, self.cfg, self.root)
        with mock.patch.object(threading.Thread, "start", start_then_interrupt):
            with self.assertRaises(KeyboardInterrupt):
                roll._run_with_heartbeat(self.common, h, "n2", self.now, work, heartbeat_s=30.0)
        self.assertEqual([True], seen_cancel)
        self.assertEqual(set(), live.LIVE)
        self.assertTrue(live.STOP.is_set())
        pid = int((self.d / "start.pid").read_text().strip())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_orphan_hold_alarm_deduplicates_across_ticks_without_boot(self):
        self.off("n2", MARK)
        self.groups["n2"] = None
        self.probes["n2"] = None
        self.save_ledger()
        self.sync_state()
        for step in range(3):
            with hands.locked(self.root):
                roll.live_tick(self.common, self.cfg, self.read_ledger(), self.root, now=self.now + step * 300)
        self.assertEqual(1, len(self.issue_calls))

    def test_fold_refuses_malformed_sessions_without_crashing(self):
        for bad in (123, "bad", [{"row": ["n1"], "session": "s1", "started": 1}], [{"row": "n1", "session": ["x"]}]):
            rows = [self.ev("lease", "n2", self.now, sessions=bad)]
            mem, last, why = careen.fold(self.cfg, rows)
            self.assertIsNone(mem)
            self.assertIn("sessions do not read", why)

    def test_recreate_status_fail_and_disarm_during_live_read(self):
        # 1. gcloud recreate-instances exits 0 with status FAIL -> rc=3 with error recorded
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger += [self.ev("lease", "n2", self.now - 20 * MIN),
                        self.ev("sample", "n2", self.now - 10 * MIN,
                                rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                cli=[self.now - 10 * MIN, ""])]
        self.save_ledger()
        (self.d / "recreate-status").write_text("FAIL\n")
        rc, row, _ = self.tick()
        self.assertEqual(3, rc)
        self.assertTrue(any("instance status FAIL" in e for e in row["errors"]))
        (self.d / "recreate-status").unlink()

        # 2. Disarm during live.read() -> no lease written, no switch written, no deadman ping
        (self.d / "switch-calls").unlink(missing_ok=True)
        (self.d / "deadman-calls").unlink(missing_ok=True)
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.sw["switches"].pop("n2", None)
        self.ledger = [self.ev("rolled", "n%d" % i, self.now - d * DAY, boot=self.now - 9 * DAY) for i, d in ((1, 3), (2, 7), (3, 2))]
        self.save_ledger()
        self.sync_state()
        real_read = live.read

        def read_and_disarm(common, cfg):
            res = real_read(common, cfg)
            self.arm({"mode": "off"})
            return res

        with mock.patch.object(live, "read", side_effect=read_and_disarm), hands.locked(self.root):
            rc, row, _, _, _ = roll.live_tick(self.common, self.cfg, self.read_ledger(), self.root)
        self.assertEqual(0, rc)
        self.assertEqual([], row["acted"])
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "switch-calls").exists())
        self.assertFalse((self.d / "deadman-calls").exists())
        self.assertNotIn("lease", [r["event"] for r in self.read_ledger()])

    def test_rearm_after_disarm_post_recreate_waits_out_boot_and_proof_grace(self):
        recreated = self.now - 60
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger += [self.ev("lease", "n2", self.now - 30 * MIN),
                        self.ev("cleaning", "n2", self.now - 5 * MIN),
                        self.ev("recreate", "n2", recreated)]
        self.save_ledger()
        self.sync_state()
        self.arm({"mode": "off"})
        with hands.locked(self.root):
            acted, errs = roll.disarm_holds(self.common, self.cfg, self.read_ledger(), self.root)
        self.assertEqual((["hold n2 (disarmed)"], []), (acted, errs))
        self.sw = json.loads((self.d / "switches.json").read_text())

        # Re-arm 60 s after recreate while old boot still answers healthy: MUST stay held, no lift, no alarm
        self.arm({"mode": "live"})
        rc, row, p = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([], row["acted"])
        self.assertEqual([], self.issue_calls)
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))

        # 2 min after recreate while STAGING and ssh down (inside boot_max_min): stays held, no alarm
        self.groups["n2"].update(stable=False, status="STAGING")
        self.probes["n2"] = None
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([], row["acted"])
        self.assertEqual([], self.issue_calls)

        # New boot arrives, rows not yet sampled since boot (inside proof_grace_min): stays held, no alarm
        new_boot = self.now - 30
        self.groups["n2"].update(stable=True, status="RUNNING", started=new_boot)
        self.probes["n2"] = {"at": self.now - 5, "boot": new_boot, "clis": 0, "logins": 4, "stray": 0.0,
                             "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([], row["acted"])
        self.assertEqual([], self.issue_calls)

        # Once all rows sample since new boot and roll_proof passes: immediately lifts rolled=True
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = new_boot + 10
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("rolled n2", row["acted"])
        self.assertEqual({"builds": "on", "finishes": "on"}, self.sw["hosts"]["n2"])
        self.assertEqual("rolled", self.read_ledger()[-1]["event"])

        # Pure plan checks for grace expiry after disarmed recreate:
        # (a) past boot_max_min with healthy old boot -> lift rolled=False; (b) past boot_max_min with dead VM -> failed alarm
        led_dis = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                   self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                   self.ev("lease", "n2", self.now - 40 * MIN),
                   self.ev("cleaning", "n2", self.now - 30 * MIN),
                   self.ev("recreate", "n2", self.now - 25 * MIN),
                   self.ev("failed", "n2", self.now - 24 * MIN, disarmed=True, why="disarmed during roll")]
        self.off("n2", MARK)
        old_boot = self.now - 9 * DAY
        got_old_ok = {
            "switches": self.sw,
            "hosts": {"rows": self.rows, "retired": {}, "unreadable": None},
            "groups": {n["name"]: {"stable": True, "status": "RUNNING", "target": "RUNNING", "started": old_boot}
                       for n in self.cfg["nodes"]},
            "probes": {n["name"]: {"at": self.now - 5, "boot": old_boot, "clis": 0, "logins": 4, "stray": 0.0,
                                   "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}
                       for n in self.cfg["nodes"]},
        }
        p_lift = careen.plan(self.cfg, got_old_ok, led_dis, self.now)
        self.assertEqual([("lift", False)], [(m["move"], m["rolled"]) for m in p_lift["moves"] if m["node"] == "n2"])

        got_dead = dict(got_old_ok, groups=dict(got_old_ok["groups"], n2={"stable": False, "status": "STAGING", "target": "RUNNING", "started": old_boot}),
                        probes=dict(got_old_ok["probes"], n2=None))
        p_alarm = careen.plan(self.cfg, got_dead, led_dis, self.now)
        self.assertEqual([("hold", None), ("alarm", "failed")], [(m["move"], m.get("key")) for m in p_alarm["moves"] if m["node"] == "n2"])

        # (c) past proof_grace_min on new boot with failing roll_proof -> hold (recording real failed boot) + failed alarm
        led_p = list(led_dis[:-2]) + [self.ev("recreate", "n2", self.now - 35 * MIN),
                                      self.ev("failed", "n2", self.now - 34 * MIN, disarmed=True, why="disarmed during roll")]
        got_bad_proof = dict(
            got_old_ok,
            groups=dict(got_old_ok["groups"], n2={"stable": True, "status": "RUNNING", "target": "RUNNING", "started": self.now - 30 * MIN}),
            probes=dict(got_old_ok["probes"], n2={"at": self.now - 5, "boot": self.now - 30 * MIN, "clis": 0, "logins": 4, "stray": 0.5,
                                                  "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}),
        )
        p_fail = careen.plan(self.cfg, got_bad_proof, led_p, self.now)
        self.assertEqual([("hold", None), ("alarm", "failed")], [(m["move"], m.get("key")) for m in p_fail["moves"] if m["node"] == "n2"])

    def test_rearmed_proof_failure_after_disarm_hold_updates_failed_boot_and_avoids_duplicate_alarm(self):
        recreated = self.now - 40 * MIN
        new_boot = int(self.now - 35 * MIN)
        self.off("n2", MARK)
        self.ledger += [self.ev("lease", "n2", self.now - 90 * MIN),
                        self.ev("cleaning", "n2", self.now - 50 * MIN),
                        self.ev("recreate", "n2", recreated),
                        self.ev("failed", "n2", self.now - 39 * MIN, boot=None, disarmed=True, why="disarmed during roll")]
        self.groups["n2"].update(stable=True, status="RUNNING", started=new_boot)
        self.probes["n2"].update(boot=new_boot, at=self.now - 5, logins=3)
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = new_boot + 10
        self.save_ledger()

        # Tick 1 (re-armed, past proof_grace_min): writes real non-disarmed failed row with boot=new_boot and opens 1 alarm
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("hold n2", row["acted"])
        self.assertEqual(1, len(self.issue_calls))
        self.assertEqual("Careen: n2: failed", self.issue_calls[0][0])
        tail = self.read_ledger()[-1]
        self.assertEqual(("failed", new_boot, False), (tail["event"], tail["boot"], bool(tail.get("disarmed"))))

        # Tick 2 (still failing): stays held, writes no second failed row and no second alarm
        count_before = len(self.read_ledger())
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([], row["acted"])
        self.assertEqual(count_before, len(self.read_ledger()))
        self.assertEqual(1, len(self.issue_calls))

        # Tick 3 (owner replaces careen's hold with their own off): closes roll without firing a duplicate unproved alarm
        self.off("n2", "owner took over")
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual(["close n2"], row["acted"])
        self.assertEqual("lifted", self.read_ledger()[-1]["event"])
        self.assertEqual(1, len(self.issue_calls))

    def test_ping_switch_requires_deadman_confirmation(self):
        # Success lines matching real deadman ping output
        for line in ("pinged for careen", "pinged for careen; closed issue #7", "pinged for careen; ended the mailed alarm"):
            self.stub("deadman", 'printf "%%s\\n" %s' % shlex.quote(line))
            self.assertEqual((True, None), roll.ping_switch(self.common))

        # Exit-0 non-confirmations (including real deadman's "nothing pinged" messages) must fail closed
        for line, want in (
            ("deadman: no config on this Mac — it is no yard; nothing pinged", "nothing pinged"),
            ("deadman: careen is no yard (the config's yards: yard-a); nothing pinged", "nothing pinged"),
            ("", "no ping confirmation"),
            ("pinged for careen (braked)", "(braked)"),
            ("pinged for other", "pinged for other"),
        ):
            self.stub("deadman", 'printf "%%s\\n" %s' % shlex.quote(line) if line else "exit 0")
            ok, why = roll.ping_switch(self.common)
            self.assertFalse(ok, line)
            self.assertIn(want, why)

        # live_tick surfaces ping=False and ping_why when deadman exits 0 with "nothing pinged"
        self.stub("deadman", 'printf "deadman: careen is no yard (the config\x27s yards: yard-a); nothing pinged\\n"')
        self.ledger = [self.ev("rolled", "n%d" % i, self.now - DAY, boot=self.now - 9 * DAY) for i in (1, 2, 3)]
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertFalse(row["ping"])
        self.assertIn("nothing pinged", row.get("ping_why", ""))

        # Exercise the real deadman tool when present (private repo; held off the public twin's allowlist)
        real_dm = Path(__file__).resolve().parent.parent / "bin" / "deadman"  # public-deps: optional — deadman is held off the allowlist; skipped on the public twin
        if real_dm.is_file():
            self.assertIn('print(f"pinged for {host}"', real_dm.read_text(encoding="utf-8"))
            real_common = types.SimpleNamespace(tool=lambda n: real_dm if n == "deadman" else self.d / n)
            with tempfile.TemporaryDirectory() as dm_cfg:
                with mock.patch.dict(os.environ, {"REGATTA_CONFIG": dm_cfg}):
                    ok, why = roll.ping_switch(real_common)
                    self.assertFalse(ok)
                    self.assertIn("nothing pinged", why)
                    (Path(dm_cfg) / "lighthouse").mkdir(parents=True)
                    (Path(dm_cfg) / "lighthouse/deadman.json").write_text(
                        json.dumps({"name": "dm-test", "yards": ["yard-a"], "inbox_repo": "example/logbook", "mention": "@owner"}),
                        encoding="utf-8",
                    )
                    ok2, why2 = roll.ping_switch(real_common)
                    self.assertFalse(ok2)
                    self.assertIn("nothing pinged", why2)

    def test_unreadable_arm_record_mid_roll_fails_closed_without_disarmed_row(self):
        # 1. Arm record becomes corrupt during clean_fn: cancels clean, records error, rc=2, no disarmed=True row, no ping
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger += [self.ev("lease", "n2", self.now - 20 * MIN),
                        self.ev("sample", "n2", self.now - 10 * MIN,
                                rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                cli=[self.now - 10 * MIN, ""])]
        self.save_ledger()
        (self.d / "deadman-calls").unlink(missing_ok=True)

        def corrupt_arm(node, h, cancel):
            (self.cfg_dir / roll.ARM_KEY).write_text("{bad")
            cancel.wait(timeout=3.0)
            return False, "cancelled"

        rc, row, _ = self.tick(clean_fn=corrupt_arm, heartbeat_s=0.1)
        self.assertEqual(2, rc, row)
        self.assertTrue(any("arm record does not read:" in e for e in row["errors"]), row)
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())
        self.assertFalse((self.d / "sync-calls").exists())
        self.assertFalse(any(r.get("disarmed") for r in self.read_ledger()))

        # 2. Arm record becomes unreadable before lease in _apply_node_moves: rc=2, error recorded, no lease written
        self.arm({"mode": "live"})
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.sw["switches"].pop("n2", None)
        self.ledger = [self.ev("rolled", "n%d" % i, self.now - d * DAY, boot=self.now - 9 * DAY) for i, d in ((1, 3), (2, 7), (3, 2))]
        self.save_ledger()
        self.sync_state()
        calls = [0]

        def arm_flips(common):
            calls[0] += 1
            return ("live", None) if calls[0] == 1 else ("unread", "torn json")

        with mock.patch.object(roll, "arm_state", side_effect=arm_flips), hands.locked(self.root):
            rc, row, _, _, _ = roll.live_tick(self.common, self.cfg, self.read_ledger(), self.root)
        self.assertEqual(2, rc, row)
        self.assertTrue(any("arm record does not read: torn json" in e for e in row["errors"]), row)
        self.assertEqual([], row["acted"])
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())
        self.assertNotIn("lease", [r["event"] for r in self.read_ledger()])

    def test_disarm_during_failing_clean_sync_or_recreate_holds_node(self):
        def seed_ready():
            self.arm({"mode": "live"})
            self.off("n2", MARK, self.now + 25 * MIN)
            self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                           self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                           self.ev("lease", "n2", self.now - 20 * MIN),
                           self.ev("sample", "n2", self.now - 10 * MIN,
                                   rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                                   cli=[self.now - 10 * MIN, ""])]
            self.save_ledger()
            for f in ("sync-fail", "deadman-calls", "sync-calls"):
                (self.d / f).unlink(missing_ok=True)

        # (a) Disarm during clean_fn returning (False, why) -> node held with disarmed=True, not left on lease
        seed_ready()

        def failing_clean(node, h, cancel):
            self.arm({"mode": "off"})
            return False, "run appeared mid-clean"

        rc, row, _ = self.tick(clean_fn=failing_clean, heartbeat_s=600)
        self.assertEqual(3, rc, row)
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual(("failed", True), (self.read_ledger()[-1]["event"], self.read_ledger()[-1].get("disarmed")))
        self.assertFalse(row["ping"])

        # (b) Disarm during failing sync (heartbeat_s=600 > SYNC_S) -> node held with disarmed=True
        seed_ready()
        real_ssh_try = live.ssh_try

        def disarming_sync(node, script, timeout=live.SSH_S, cancel=None):
            if script == "sync":
                self.arm({"mode": "off"})
                return "fail", []
            return real_ssh_try(node, script, timeout=timeout, cancel=cancel)

        with mock.patch.object(live, "ssh_try", side_effect=disarming_sync):
            rc, row, _ = self.tick(heartbeat_s=600)
        self.assertEqual(3, rc, row)
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual(("failed", True), (self.read_ledger()[-1]["event"], self.read_ledger()[-1].get("disarmed")))
        self.assertFalse(row["ping"])

        # (c) Disarm during recreate -> recreate recorded AND node held with disarmed=True, no deadman ping
        seed_ready()
        real_group = hands.Hands.group

        def disarming_group(h_self, name, move, read=True):
            self.arm({"mode": "off"})
            return real_group(h_self, name, move)

        with mock.patch.object(hands.Hands, "group", disarming_group):
            rc, row, _ = self.tick(heartbeat_s=600)
        self.assertEqual(0, rc, row)
        self.assertIn("recreate n2", row["acted"])
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        led = self.read_ledger()
        self.assertEqual(["recreate", "failed"], [r["event"] for r in led[-2:]])
        self.assertTrue(led[-1].get("disarmed"))
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

    def test_unfoldable_ledger_fails_live_tick_without_deadman_ping(self):
        self.save_ledger()
        with (self.root / "careen-ledger.jsonl").open("a", encoding="utf-8") as f:
            f.write("{bad json\n")
        (self.d / "deadman-calls").unlink(missing_ok=True)
        self.sync_state()
        tool = cases.Tool.load_tool(self)
        with hands.locked(self.root):
            ledger = tool.read_ledger(self.root / "careen-ledger.jsonl")
            rc, row, p, _, _ = roll.live_tick(self.common, self.cfg, ledger, self.root)
        self.assertEqual(2, rc, row)
        self.assertEqual([], p["nodes"])
        self.assertTrue(any("does not read" in e for e in row["errors"]), row)
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

        # Also when plan judges no nodes due to unreadable switches with empty whys: rc=3, no deadman ping
        self.save_ledger()
        got = {
            "switches": dict(self.sw, offline="busy"),
            "hosts": {"rows": self.rows, "retired": {}, "offline": None, "unreadable": None},
            "queue": self.queue,
            "groups": self.groups,
            "probes": self.probes,
        }
        with hands.locked(self.root):
            rc, row, p, _, _ = roll.live_tick(self.common, self.cfg, self.read_ledger(), self.root, got=got, whys=[])
        self.assertEqual(3, rc, row)
        self.assertEqual([], p["nodes"])
        self.assertTrue(row["errors"])
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

    def test_mid_tick_disarm_or_unread_stops_later_nodes_and_holds_failed_lift(self):
        # (a) Disarm during n2's clean stops n3's pending `proved` move in the same tick
        self.off("n2", MARK, self.now + 25 * MIN)
        new_n3_boot = self.now - 10 * MIN
        self.groups["n3"]["started"] = new_n3_boot
        self.probes["n3"].update(boot=new_n3_boot, at=self.now - 5)
        for r in self.cfg["nodes"][2]["rows"]:
            self.rows[r]["at"] = new_n3_boot + 10
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 20 * MIN),
                       self.ev("sample", "n2", self.now - 10 * MIN,
                               rows={r: [self.now - 10 * MIN, ""] for r in self.cfg["nodes"][1]["rows"]},
                               cli=[self.now - 10 * MIN, ""])]
        self.save_ledger()
        (self.d / "deadman-calls").unlink(missing_ok=True)

        def disarm_in_clean(node, h, cancel):
            self.arm({"mode": "off"})
            return True, None

        rc, row, _ = self.tick(clean_fn=disarm_in_clean, heartbeat_s=600)
        self.assertEqual(0, rc, row)
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertNotIn("proved n3", row["acted"])
        self.assertFalse(any(r["node"] == "n3" and r["event"] == "proved" for r in self.read_ledger()))
        self.assertFalse(row["ping"])

        # (b) Unreadable arm record during n2's clean stops n3's pending `proved` move and exits 2
        self.arm({"mode": "live"})
        self.off("n2", MARK, self.now + 25 * MIN)
        self.save_ledger()

        def corrupt_in_clean(node, h, cancel):
            (self.cfg_dir / roll.ARM_KEY).write_text("{bad")
            return True, None

        rc, row, _ = self.tick(clean_fn=corrupt_in_clean, heartbeat_s=600)
        self.assertEqual(2, rc, row)
        self.assertTrue(any("arm record does not read:" in e for e in row["errors"]), row)
        self.assertNotIn("proved n3", row["acted"])
        self.assertFalse(any(r["node"] == "n3" and r["event"] == "proved" for r in self.read_ledger()))
        self.assertFalse(row["ping"])

        # (c) Disarm during a failing lift places the recreating node on indefinite hold instead of leaving its lease
        self.arm({"mode": "live"})
        new_boot = self.now - 5 * MIN
        self.off("n2", MARK, self.now + 25 * MIN)
        self.groups["n2"]["started"] = new_boot
        self.probes["n2"].update(boot=new_boot, at=self.now - 5, stray=0.0,
                                 df={"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0})
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = new_boot + 10
        self.groups["n3"]["started"] = self.now - 9 * DAY
        self.probes["n3"]["boot"] = self.now - 9 * DAY
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 30 * MIN),
                       self.ev("cleaning", "n2", self.now - 15 * MIN),
                       self.ev("recreate", "n2", self.now - 10 * MIN)]
        self.save_ledger()
        real_switch = hands.Hands.switch

        def fail_lift_and_disarm(h_self, name, move):
            if move == "lift":
                self.arm({"mode": "off"})
                return False, "switch lift: exit 6", self.sw
            return real_switch(h_self, name, move)

        with mock.patch.object(hands.Hands, "switch", fail_lift_and_disarm):
            rc, row, _ = self.tick()
        self.assertEqual(3, rc, row)
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual(("failed", True), (self.read_ledger()[-1]["event"], self.read_ledger()[-1].get("disarmed")))
        self.assertFalse(row["ping"])

    def test_unreadable_alarm_outbox_blocks_mutations_but_still_holds_failed_proof(self):
        # (a) Corrupt careen-alarms.json before a due node's lease: no ledger row, no switch, tick logged, ping=False, rc=2
        self.save_ledger()
        (self.root / "careen-alarms.json").write_text("{bad", encoding="utf-8")
        (self.d / "switch-calls").unlink(missing_ok=True)
        (self.d / "deadman-calls").unlink(missing_ok=True)
        rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertEqual([], row["acted"])
        self.assertTrue(any("alarm outbox does not read:" in e for e in row["errors"]), row)
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "switch-calls").exists())
        self.assertFalse((self.d / "deadman-calls").exists())
        self.assertNotIn("lease", [r["event"] for r in self.read_ledger()])
        ticks = [json.loads(x) for x in (self.root / "careen-ticks.jsonl").read_text().splitlines()]
        self.assertEqual(1, len(ticks))
        self.assertFalse(ticks[-1]["ping"])

        # (b) Corrupt careen-alarms.json on a recreated node failing proof past proof_grace_min:
        # still places indefinite hold switch (R5), writes NO terminal `failed` row so the alarm is not dropped, logs tick, rc=2
        recreated = self.now - 40 * MIN
        new_boot = self.now - 35 * MIN
        self.off("n2", MARK, self.now + 20 * MIN)
        self.groups["n2"].update(stable=True, status="RUNNING", started=new_boot)
        self.probes["n2"].update(boot=new_boot, at=self.now - 5, logins=3)
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = new_boot + 10
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 90 * MIN),
                       self.ev("cleaning", "n2", self.now - 50 * MIN),
                       self.ev("recreate", "n2", recreated)]
        self.save_ledger()
        (self.root / "careen-alarms.json").write_text("{bad", encoding="utf-8")
        (self.d / "deadman-calls").unlink(missing_ok=True)
        rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertIn("hold n2 (outbox unread)", row["acted"])
        self.assertTrue(any("alarm outbox does not read:" in e for e in row["errors"]), row)
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

        # Once the outbox is repaired, the next tick queues & sends the alarm and writes the `failed` ledger row
        (self.root / "careen-alarms.json").unlink()
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("hold n2", row["acted"])
        self.assertEqual("failed", self.read_ledger()[-1]["event"])
        self.assertEqual(1, len(self.issue_calls))

        # (c) Mid-tick outbox corruption before queue_alarm on a `hold` move still holds switch, logs tick, rc=2
        self.issue_calls.clear()
        self.issues.clear()
        self.off("n2", MARK, self.now + 20 * MIN)
        self.save_ledger()
        real_queue = hands.Hands.queue_alarm

        def corrupt_on_queue(h_self, *a, **kw):
            (self.root / "careen-alarms.json").write_text("{bad", encoding="utf-8")
            return real_queue(h_self, *a, **kw)

        with mock.patch.object(hands.Hands, "queue_alarm", corrupt_on_queue):
            rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertIn("hold n2 (outbox unread)", row["acted"])
        self.assertTrue(any("alarm outbox error:" in e for e in row["errors"]), row)
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])
        self.assertFalse(row["ping"])

        # (d) Mid-tick outbox corruption before flush_alarms logs tick, skips ping, rc=2
        (self.root / "careen-alarms.json").unlink()
        self.ledger = [self.ev("rolled", "n%d" % i, self.now - DAY, boot=self.now - 9 * DAY) for i in (1, 2, 3)]
        self.groups["n2"]["started"] = self.now - 9 * DAY
        self.probes["n2"].update(boot=self.now - 9 * DAY, logins=4)
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.sw["switches"].pop("n2", None)
        self.save_ledger()
        real_flush = hands.Hands.flush_alarms

        def corrupt_on_flush(h_self):
            (self.root / "careen-alarms.json").write_text("{bad", encoding="utf-8")
            return real_flush(h_self)

        (self.d / "deadman-calls").unlink(missing_ok=True)
        with mock.patch.object(hands.Hands, "flush_alarms", corrupt_on_flush):
            rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertTrue(any("alarm outbox does not read:" in e for e in row["errors"]), row)
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

    def test_disarm_after_rolling_node_move_holds_node_before_unlock(self):
        # (a) Disarm landing during flush_alarms after n2's booting `renew` places n2 on indefinite hold
        self.off("n2", MARK, self.now + 25 * MIN)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 30 * MIN),
                       self.ev("cleaning", "n2", self.now - 10 * MIN),
                       self.ev("recreate", "n2", self.now - 2 * MIN)]
        self.save_ledger()
        (self.d / "deadman-calls").unlink(missing_ok=True)
        h_seed = hands.Hands(self.common, self.cfg, self.root)
        h_seed.queue_alarm("n1", "unproved", self.now - 5 * DAY, "prior pending alarm")
        real_open = self.ask.issue_open

        def open_and_disarm(title, body, **kw):
            self.arm({"mode": "off"})
            return real_open(title, body, **kw)

        self.ask.issue_open = open_and_disarm
        try:
            rc, row, _ = self.tick()
        finally:
            self.ask.issue_open = real_open
        self.assertEqual(0, rc, row)
        self.assertIn("renew n2", row["acted"])
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        led = self.read_ledger()
        self.assertEqual(("failed", True), (led[-1]["event"], led[-1].get("disarmed")))
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

        # (b) Disarm landing during a later node's move (n3 `proved` after n2 `renew`) also holds n2 before unlock
        self.arm({"mode": "live"})
        self.off("n2", MARK, self.now + 25 * MIN)
        new_n3_boot = self.now - 10 * MIN
        self.groups["n3"]["started"] = new_n3_boot
        self.probes["n3"].update(boot=new_n3_boot, at=self.now - 5)
        for r in self.cfg["nodes"][2]["rows"]:
            self.rows[r]["at"] = new_n3_boot + 10
        self.save_ledger()
        (self.d / "deadman-calls").unlink(missing_ok=True)
        real_row = hands.Hands.row

        def row_and_disarm(h_self, name, event, **fields):
            real_row(h_self, name, event, **fields)
            if name == "n3" and event == "proved":
                self.arm({"mode": "advise"})

        with mock.patch.object(hands.Hands, "row", row_and_disarm):
            rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertIn("renew n2", row["acted"])
        self.assertIn("proved n3", row["acted"])
        self.assertIn("hold n2 (disarmed)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        led = self.read_ledger()
        self.assertEqual(("failed", True), (led[-1]["event"], led[-1].get("disarmed")))
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

    def test_unreadable_alarm_outbox_renews_or_holds_cleaning_booting_and_proving_nodes(self):
        # (a) proving with corrupt outbox: renews lease so unproved node does not reopen before proof_grace_min
        old_until = int(self.now + 5 * MIN)
        self.off("n2", MARK, old_until)
        new_boot = self.now - 10 * MIN
        self.groups["n2"].update(stable=True, status="RUNNING", started=new_boot)
        self.probes["n2"].update(boot=new_boot, at=self.now - 5, logins=3)
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = new_boot + 10
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 30 * MIN),
                       self.ev("cleaning", "n2", self.now - 26 * MIN),
                       self.ev("recreate", "n2", self.now - 25 * MIN)]
        self.save_ledger()
        (self.root / "careen-alarms.json").write_text("{bad", encoding="utf-8")
        (self.d / "deadman-calls").unlink(missing_ok=True)
        rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertEqual(["renew n2"], row["acted"])
        self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], old_until + 600)
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])
        self.assertFalse(row["ping"])
        self.assertFalse((self.d / "deadman-calls").exists())

        # (b) booting (boot unread, waiting up to proof_max) with corrupt outbox: renews lease
        self.off("n2", MARK, old_until)
        self.groups["n2"] = None
        self.probes["n2"] = None
        rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertEqual(["renew n2"], row["acted"])
        self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], old_until + 600)
        self.assertFalse(row["ping"])

        # (c) cleaning (`moves=[renew, sample]`) with corrupt outbox: renews lease, skips sample/clean/recreate
        self.off("n2", MARK, old_until)
        self.groups["n2"] = {"stable": True, "status": "RUNNING", "target": "RUNNING", "started": self.now - 9 * DAY}
        self.probes["n2"] = {"at": self.now - 5, "boot": self.now - 9 * DAY, "clis": 0, "logins": 4, "stray": 0.0,
                             "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}
        self.rows["n2"]["runs"] = [{"session": "busy1", "started": int(self.now - 60), "state": "busy"}]
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 20 * MIN),
                       self.ev("cleaning", "n2", self.now - 5 * MIN)]
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertEqual(["renew n2"], row["acted"])
        self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], old_until + 600)
        self.assertEqual("cleaning", self.read_ledger()[-1]["event"])
        self.assertFalse(row["ping"])

        # (d) renew failure while outbox_bad falls back to indefinite hold switch without writing `failed`
        self.rows["n2"]["runs"] = []
        self.off("n2", MARK, old_until)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 30 * MIN),
                       self.ev("cleaning", "n2", self.now - 26 * MIN),
                       self.ev("recreate", "n2", self.now - 25 * MIN)]
        self.groups["n2"].update(stable=True, status="RUNNING", started=new_boot)
        self.probes["n2"].update(boot=new_boot, at=self.now - 5, logins=3)
        self.save_ledger()
        real_switch = hands.Hands.switch

        def fail_renew_only(h_self, name, move):
            if move == "renew":
                return False, "lease lost", self.sw
            return real_switch(h_self, name, move)

        with mock.patch.object(hands.Hands, "switch", fail_renew_only):
            rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertIn("hold n2 (outbox unread)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])

        # (e) lapsed lease on a recreated node (`moves=[]`, absent from grouped) while outbox_bad -> places hold switch
        self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
        self.sw["switches"].pop("n2", None)
        self.save_ledger()
        rc, row, p = self.tick()
        self.assertEqual(2, rc, row)
        self.assertEqual([], [m for m in p["moves"] if m["node"] == "n2"])
        self.assertIn("hold n2 (outbox unread)", row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])

        # (f) mid-tick outbox failure on earlier node (n1 `unproved`) still renews n2's proving lease
        (self.root / "careen-alarms.json").unlink()
        self.off("n2", MARK, old_until)
        self.groups["n1"]["started"] = self.now - 40 * MIN
        self.probes["n1"] = None  # n1 fails outside proof past proof_grace_min -> queues `unproved` alarm first
        self.save_ledger()
        real_queue = hands.Hands.queue_alarm

        def corrupt_on_n1_alarm(h_self, name, key, since, body):
            (self.root / "careen-alarms.json").write_text("{bad", encoding="utf-8")
            return real_queue(h_self, name, key, since, body)

        with mock.patch.object(hands.Hands, "queue_alarm", corrupt_on_n1_alarm):
            rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertIn("renew n2", row["acted"])
        self.assertGreater(self.sw["switches"]["n2"]["lanes"]["builds"]["until"], old_until + 600)
        self.assertFalse(any(r["node"] == "n1" and r["event"] == "unproved" for r in self.read_ledger()))
        self.assertFalse(row["ping"])

    def test_crash_after_partial_owner_held_lift_recovers_as_rolled(self):
        recreated = self.now - 40 * MIN
        new_boot = int(self.now - 35 * MIN)
        self.off("n2", MARK, lanes=("builds",))
        self.off("n2", "owner holds finishes", lanes=("finishes",))
        self.groups["n2"].update(stable=True, status="RUNNING", started=new_boot)
        self.probes["n2"].update(boot=new_boot, at=self.now - 5, logins=4, stray=0.0,
                                 df={"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0})
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - MIN
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n2", self.now - 7 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 90 * MIN),
                       self.ev("cleaning", "n2", self.now - 50 * MIN),
                       self.ev("recreate", "n2", recreated),
                       self.ev("failed", "n2", self.now - 10 * MIN, boot=new_boot, why="earlier proof failure")]
        self.save_ledger()
        self.sync_state()

        # Simulate crash right after h.switch("n2", "lift") cleared careen's builds lane while owner still holds finishes
        h = hands.Hands(self.common, self.cfg, self.root)
        ok, why, sw = h.switch("n2", "lift")
        self.assertFalse(ok)
        self.assertEqual("still held", why)
        self.assertEqual({"builds": "on", "finishes": "other"}, careen.lane_words("n2", sw, MARK, self.now))
        self.sw = sw

        # Next tick must recover as `lift(rolled=True)` -> append `rolled` and update cleaned_at (not `close`/`lifted`)
        rc, row, p = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([("lift", True)], [(m["move"], m["rolled"]) for m in p["moves"] if m["node"] == "n2"])
        self.assertEqual(["rolled n2"], row["acted"])
        led = self.read_ledger()
        self.assertEqual("rolled", led[-1]["event"])
        mem, _, fold_why = careen.fold(self.cfg, led)
        self.assertIsNone(fold_why)
        self.assertGreater(mem["n2"]["cleaned_at"], self.now - 60)
        self.assertEqual({"builds": "on", "finishes": "other"}, careen.lane_words("n2", self.sw, MARK, self.now))

        # Owner holding BOTH lanes after `failed` still closes the roll as `lifted` without updating cleaned_at
        self.off("n2", "owner holds both")
        self.ledger = led[:-1]  # back to `failed` tail
        self.save_ledger()
        rc, row, p = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual(["close", "proved"], [m["move"] for m in p["moves"] if m["node"] == "n2"])
        self.assertEqual(["close n2", "proved n2"], row["acted"])
        led2 = self.read_ledger()
        self.assertEqual(["lifted", "proved"], [r["event"] for r in led2[-2:]])
        mem2, _, _ = careen.fold(self.cfg, led2)
        self.assertAlmostEqual(self.now - 7 * DAY, mem2["n2"]["cleaned_at"], delta=5)

    def test_unlogged_hold_after_recreate_respects_boot_and_proof_grace_and_completes_partial_hold(self):
        # (a) Unlogged hold (e.g. from _hold_switch_only while outbox was bad) 2 min after recreate with healthy old boot:
        # MUST NOT lift rolled=False mid-recreate or file a failed alarm
        recreated = self.now - 2 * MIN
        self.off("n2", MARK)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 30 * MIN),
                       self.ev("cleaning", "n2", self.now - 5 * MIN),
                       self.ev("recreate", "n2", recreated)]
        self.save_ledger()
        rc, row, p = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([], [m for m in p["moves"] if m["node"] == "n2"])
        self.assertEqual([], row["acted"])
        self.assertEqual([], self.issue_calls)
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])

        # (b) Partial hold (builds=hold, finishes=lease OR finishes=on after expired lease, no `failed` row)
        # 2 min after recreate with healthy old boot: closes open/leased lane without lifting, writing `failed`, or alarming
        for finishes_mode in ("lease", "on"):
            self.sw["switches"].pop("n2", None)
            self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
            self.off("n2", MARK, lanes=("builds",))
            if finishes_mode == "lease":
                self.off("n2", MARK, until=self.now + 10 * MIN, lanes=("finishes",))
            else:
                self.off("n2", MARK, until=self.now - 60, lanes=("finishes",))
            rc, row, p = self.tick()
            self.assertEqual(0, rc, (finishes_mode, row))
            self.assertEqual([("hold", True)], [(m["move"], m.get("switch_only")) for m in p["moves"] if m["node"] == "n2"])
            self.assertEqual(["hold n2 (complete partial hold)"], row["acted"])
            self.assertEqual([], self.issue_calls)
            self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
            self.assertEqual("recreate", self.read_ledger()[-1]["event"])

        # (c) Unlogged hold 2 min after recreate while STAGING and ssh down (inside boot_max_min): stays held, no alarm
        self.groups["n2"].update(stable=False, status="STAGING")
        self.probes["n2"] = None
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([], row["acted"])
        self.assertEqual([], self.issue_calls)
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])

        # (d) Unlogged hold 10 min after new boot with logins=3 inside proof_grace_min (outbox-repaired state):
        # waits out proof_grace_min without writing `failed` or filing an alarm; partial hold closes leased or open lane
        new_boot = int(self.now - 10 * MIN)
        self.ledger[-1]["at"] = self.now - 25 * MIN
        self.save_ledger()
        self.groups["n2"].update(stable=True, status="RUNNING", started=new_boot)
        self.probes["n2"] = {"at": self.now - 5, "boot": new_boot, "clis": 0, "logins": 3, "stray": 0.0,
                             "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = new_boot + 10
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([], row["acted"])
        self.assertEqual([], self.issue_calls)
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])

        for finishes_mode in ("lease", "on"):
            self.sw["switches"].pop("n2", None)
            self.sw["hosts"]["n2"] = {"builds": "on", "finishes": "on"}
            self.off("n2", MARK, lanes=("builds",))
            if finishes_mode == "lease":
                self.off("n2", MARK, until=self.now + 10 * MIN, lanes=("finishes",))
            else:
                self.off("n2", MARK, until=self.now - 60, lanes=("finishes",))
            rc, row, _ = self.tick()
            self.assertEqual(0, rc, (finishes_mode, row))
            self.assertEqual(["hold n2 (complete partial hold)"], row["acted"])
            self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
            self.assertEqual([], self.issue_calls)
            self.assertEqual("recreate", self.read_ledger()[-1]["event"])

        # (e) Once roll_proof passes inside grace on the new boot: immediately lifts rolled=True
        self.probes["n2"]["logins"] = 4
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual(["rolled n2"], row["acted"])
        self.assertEqual("rolled", self.read_ledger()[-1]["event"])

        # (f) Past proof_grace_min with failing proof and unlogged hold: writes `failed` and opens 1 alarm
        self.off("n2", MARK)
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=self.now - 9 * DAY),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=self.now - 9 * DAY),
                       self.ev("lease", "n2", self.now - 90 * MIN),
                       self.ev("cleaning", "n2", self.now - 50 * MIN),
                       self.ev("recreate", "n2", self.now - 40 * MIN)]
        old_new_boot = int(self.now - 35 * MIN)
        self.groups["n2"].update(stable=True, status="RUNNING", started=old_new_boot)
        self.probes["n2"].update(boot=old_new_boot, logins=3)
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - MIN
        self.save_ledger()
        rc, row, _ = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual(["hold n2"], row["acted"])
        self.assertEqual("failed", self.read_ledger()[-1]["event"])
        self.assertEqual(1, len(self.issue_calls))

    def test_unlogged_hold_past_boot_max_min_on_healthy_old_boot_alarms_before_lifting(self):
        # Past boot_max_min on healthy old boot with corrupt outbox:
        # Tick 1 holds switch only (preserving unsent alarm); Tick 2 (outbox repaired) records `failed` + 1 alarm;
        # Tick 3 lifts rolled=False without a duplicate alarm.
        old_boot = int(self.now - 9 * DAY)
        self.off("n2", MARK, self.now + 20 * MIN)
        self.groups["n2"].update(stable=True, status="RUNNING", started=old_boot)
        self.probes["n2"] = {"at": self.now - 5, "boot": old_boot, "clis": 0, "logins": 4, "stray": 0.0,
                             "df": {"total_gb": 100.0, "used_gb": 40.0, "free_gb": 60.0}}
        for r in self.cfg["nodes"][1]["rows"]:
            self.rows[r]["at"] = self.now - MIN
        self.ledger = [self.ev("rolled", "n1", self.now - 3 * DAY, boot=old_boot),
                       self.ev("rolled", "n3", self.now - 2 * DAY, boot=old_boot),
                       self.ev("lease", "n2", self.now - 60 * MIN),
                       self.ev("cleaning", "n2", self.now - 35 * MIN),
                       self.ev("recreate", "n2", self.now - 25 * MIN)]
        self.save_ledger()
        (self.root / "careen-alarms.json").write_text("{bad", encoding="utf-8")

        # Tick 1: corrupt outbox -> places hold switch, leaves ledger at `recreate`, rc=2, no issue yet
        rc, row, _ = self.tick()
        self.assertEqual(2, rc, row)
        self.assertEqual(["hold n2 (outbox unread)"], row["acted"])
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))
        self.assertEqual("recreate", self.read_ledger()[-1]["event"])
        self.assertEqual([], self.issue_calls)

        # Tick 2: outbox repaired -> emits failed alarm + writes `failed` ledger row (NOT silent lift)
        (self.root / "careen-alarms.json").unlink()
        rc, row, p = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([("hold", None), ("alarm", "failed")], [(m["move"], m.get("key")) for m in p["moves"] if m["node"] == "n2"])
        self.assertEqual(["hold n2"], row["acted"])
        self.assertEqual(1, len(self.issue_calls))
        self.assertEqual("Careen: n2: failed", self.issue_calls[0][0])
        self.assertIn("no new boot", self.issue_calls[0][1])
        tail = self.read_ledger()[-1]
        self.assertEqual(("failed", False), (tail["event"], bool(tail.get("disarmed"))))
        self.assertEqual({"hold"}, set(careen.lane_words("n2", self.sw, MARK, self.now + 3600).values()))

        # Tick 3: healthy old boot now lifts rolled=False (age kept) with no second alarm
        rc, row, p = self.tick()
        self.assertEqual(0, rc, row)
        self.assertEqual([("lift", False)], [(m["move"], m["rolled"]) for m in p["moves"] if m["node"] == "n2"])
        self.assertEqual(["lifted n2"], row["acted"])
        self.assertEqual("lifted", self.read_ledger()[-1]["event"])
        self.assertEqual({"builds": "on", "finishes": "on"}, self.sw["hosts"]["n2"])
        self.assertEqual(1, len(self.issue_calls))


if __name__ == "__main__":
    unittest.main()

"""Parallel council supervision (council-pass-redo S6, lib/scope_council.py + scope_arm.py + scope_supervisor.py),
run by scope-council.sh. Real scope_owner claims, real scope_arm.Arm workers, real process groups, real
scope_supervisor.serve pipes, and file barriers (no sleep races). Runs on both Linux and macOS."""
import fcntl
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

MODULE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"), str(MODULE.parent / "regatta" / "tests")]
import own_config  # noqa: E402

if not os.environ.get("SCOPE_COUNCIL_T"):
    sys.exit("scope_supervision_cases: run it through scope-council.sh, which makes its scratch home and config")
T = Path(os.environ["SCOPE_COUNCIL_T"]).resolve()
own_config.own(str(T), "scope-council.sh")

import common  # noqa: E402
import scope_arm as sa  # noqa: E402
import scope_council as sc  # noqa: E402
import scope_owner as so  # noqa: E402
import scope_packet as sp  # noqa: E402

COUNCIL = common.load_source("council", str(common.tool("council")))
READ_BIRTH = so.read_birth   # before any case patches it
PAPER = "".join("## %s\n\nnone\n\n" % h for h in sa.HEADINGS)
MODEL = {"agy": "gemini-4-neon-xhigh", "codex": "gpt-6-codex"}

# Barrier-driven arm worker speaking scope_arm's exact line protocol (ready -> go -> group -> ack -> result.json).
# Behavior per slot comes from JSON config in $S6_CFG (a path), keyed by str(slot).
WORKER = r"""
import hashlib, json, os, signal, subprocess, sys, time

job = json.load(open(sys.argv[1], encoding="utf-8"))
slot = str(job["entry"]["slot"])
cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "slots.json"), encoding="utf-8")).get(slot, {})
bdir = cfg["bdir"]

def publish_file(path, text):
    part = "%s.part" % path
    with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as fh:
        os.fchmod(fh.fileno(), 0o600)
        fh.write(text.encode("utf-8"))
        fh.flush()
        os.fsync(fh.fileno())
    os.rename(part, path)

def mark(name):
    p = os.path.join(bdir, "s%s-%s" % (slot, name))
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("%s %.6f\n" % (os.getpid(), time.time()))
    os.replace(p + ".tmp", p)

def wait_for(name, limit=30.0):
    target = os.path.join(bdir, name)
    end = time.monotonic() + limit
    while not os.path.exists(target) and time.monotonic() < end:
        time.sleep(0.02)
    return os.path.exists(target)

got_term = []
def on_term(_sig, _frame):
    got_term.append(time.monotonic())
    mark("sigterm")
    if cfg.get("late_on_term"):
        publish_file(os.path.join(job["dir"], "paper.md"), __PAPER__)
        sha = hashlib.sha256(__PAPER__.encode("utf-8")).hexdigest()
        publish_file(os.path.join(job["dir"], "result.json"), json.dumps(
            {"slot": int(slot), "run": job["run"], "state": "ok", "why": None, "sha": sha, "record": {}}))
        sys.exit(0)
    if not cfg.get("ignore_term"):
        if cfg.get("term_wait"):
            wait_for(cfg["term_wait"])
        sys.exit(143)

signal.signal(signal.SIGTERM, on_term)
rd, wr = os.dup(0), os.dup(1)
null = os.open(os.devnull, os.O_RDONLY)
os.dup2(null, 0)
os.dup2(2, 1)
os.close(null)

def send(obj):
    os.write(wr, (json.dumps(obj) + "\n").encode())

def recv():
    buf = b""
    while b"\n" not in buf:
        chunk = os.read(rd, 4096)
        if not chunk:
            return None
        buf += chunk
    return json.loads(buf.split(b"\n", 1)[0])

mark("booted")
if cfg.get("hang_setup"):
    while True:
        time.sleep(0.2)

if cfg.get("ready_file"):
    wait_for(cfg["ready_file"])
send({"ready": True})
mark("ready")
go = recv()
if not go or "go" not in go:
    mark("no-go")
    sys.exit(1)
mark("go")

child = None
if cfg.get("spawn_child"):
    c_cmd = cfg.get("child_cmd", "exec sleep 60")
    if cfg.get("child_ignore_term"):
        c_cmd = "trap '' TERM; " + c_cmd
    child = subprocess.Popen(["/bin/sh", "-c", c_cmd], start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(os.path.join(bdir, "s%s-child.pid" % slot), "w", encoding="utf-8") as fh:
        fh.write(str(child.pid))
    send({"group": child.pid})
    ack = recv()
    if not ack or ack.get("ack") != child.pid:
        mark("no-ack")
        if not cfg.get("keep_child_on_exit"):
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except OSError:
                pass
            child.wait(timeout=5)
        sys.exit(1)
    mark("acked")

if cfg.get("wait_file"):
    wait_for(cfg["wait_file"])

if cfg.get("ignore_term"):
    while True:
        time.sleep(0.2)

if child is not None and not cfg.get("keep_child_on_exit"):
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except OSError:
        pass
    child.wait(timeout=5)

state = cfg.get("state", "ok")
sha = None
if state == "ok":
    publish_file(os.path.join(job["dir"], "paper.md"), __PAPER__)
    sha = hashlib.sha256(__PAPER__.encode("utf-8")).hexdigest()
publish_file(os.path.join(job["dir"], "result.json"), json.dumps(
    {"slot": int(slot), "run": job["run"], "state": state, "why": cfg.get("why"), "sha": sha, "record": {"slot": int(slot)}}))
mark("done")
sys.exit(0)
""".replace("__PAPER__", repr(PAPER))

PREP_STUB = r"""
import json, os, signal, sys, time

job = json.load(open(sys.argv[1], encoding="utf-8"))
cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prep.json"), encoding="utf-8"))
bdir = cfg["bdir"]

def mark(name):
    p = os.path.join(bdir, "prep-" + name)
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("%s\n" % os.getpid())
    os.replace(p + ".tmp", p)

def on_term(_sig, _frame):
    mark("sigterm")
    if not cfg.get("ignore_term"):
        sys.exit(143)

signal.signal(signal.SIGTERM, on_term)
if not json.loads(sys.stdin.readline() or "null"):
    sys.exit(143)
mark("started")
if cfg.get("wait_file"):
    target = os.path.join(bdir, cfg["wait_file"])
    end = time.monotonic() + 30.0
    while not os.path.exists(target) and time.monotonic() < end:
        time.sleep(0.02)
if cfg.get("hang"):
    while True:
        time.sleep(0.2)
part = "%s.part" % job["out"]
with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as fh:
    os.fchmod(fh.fileno(), 0o600)
    fh.write(json.dumps({"ok": True, "packet": cfg["packet"]}).encode("utf-8"))
    fh.flush()
    os.fsync(fh.fileno())
os.rename(part, job["out"])
mark("done")
"""


def wait_file(path, timeout=20.0):
    end = time.monotonic() + timeout
    while not path.exists() and time.monotonic() < end:
        time.sleep(0.02)
    return path.exists()


def touch(path):
    path.write_text("1\n", encoding="utf-8")


class SupervisionCases(unittest.TestCase):
    def setUp(self):
        self.top = Path(tempfile.mkdtemp(prefix="sup-", dir=str(T)))
        self.bdir = self.top / "barriers"
        self.bdir.mkdir()
        self.anchor = self.top / "anchor"
        self.anchor.mkdir()
        scratch = os.environ.get("TEST_SCOPE_OWNER_TMPDIR") or (
            "/private/tmp" if os.path.isdir("/private/tmp") else "/tmp")
        runs = os.path.realpath(tempfile.mkdtemp(prefix="aurora-s6-", dir=scratch))
        self.addCleanup(shutil.rmtree, runs, ignore_errors=True)
        council_tmp = mock.patch.dict(os.environ, {"COUNCIL_TMP": runs})
        council_tmp.start()
        self.addCleanup(council_tmp.stop)
        self.state = self.top / "state"
        self.claim = so.claim("alpha", self.anchor, "2026-12-23", state=self.state, scratch_parent=runs)
        self.addCleanup(self.claim.close)
        self.root = Path(sa.open_root(COUNCIL, self.claim))
        opening = b'{"scope": "alpha"}\n'
        sp.write(str(self.top / "packet"), {"index.json": opening})
        self.worker_script = self.top / "worker.py"
        self.worker_script.write_text(WORKER, encoding="utf-8")
        self.prep_script = self.top / "prep.py"
        self.prep_script.write_text(PREP_STUB, encoding="utf-8")
        self.cfg_path = self.top / "slots.json"
        self.prep_cfg_path = self.top / "prep.json"
        self.extra_pids = []
        self.addCleanup(self._kill_extras)

    def _kill_extras(self):
        for pid, born in self.extra_pids:   # by its birth: a number may be another job's by now
            if born and READ_BIRTH(pid) == born:
                try:
                    os.killpg(pid, signal.SIGKILL)
                except OSError:
                    pass

    def _extra(self, pid):
        self.extra_pids.append((pid, READ_BIRTH(pid)))

    def packet(self, harnesses=("agy", "agy", "codex")):
        entries = []
        for slot, h in enumerate(harnesses, 1):
            row = {"provider": sc.PROVIDER[h], "model": MODEL[h], "effort": None}
            entries.append({"slot": slot, "harness": h, "row": row, "user": None, "wall": None,
                            "arm": {"effective": {"model": MODEL[h], "effort": None, "account": "acct-one"}}})
        return {"dir": str(self.top / "packet"), "files": {"index.json": sp.sha(b'{"scope": "alpha"}\n')},
                "commit": "a" * 40, "roster": {"anchor": str(self.anchor), "sources": [str(self.anchor)], "entries": entries}}

    def write_cfg(self, slots):
        data = {str(k): dict(v, bdir=str(self.bdir)) for k, v in slots.items()}
        self.cfg_path.write_text(json.dumps(data), encoding="utf-8")
        return mock.patch.dict(os.environ, {"S6_CFG": str(self.cfg_path)})

    def write_prep_cfg(self, cfg):
        data = dict(cfg, bdir=str(self.bdir))
        self.prep_cfg_path.write_text(json.dumps(data), encoding="utf-8")
        return mock.patch.dict(os.environ, {"S6_PREP_CFG": str(self.prep_cfg_path)})

    def arm_argv(self):
        return [sys.executable, str(self.worker_script)]

    def prep_argv(self):
        return [sys.executable, str(self.prep_script)]

    def test_parallel_three_arms_and_budget_accounting(self):
        pkt = self.packet(("agy", "agy", "agy"))
        # Prep waits for a barrier so its elapsed time demonstrably deducts from arm_left; all 3 arms overlap on a barrier.
        with self.write_prep_cfg({"wait_file": "go-prep", "packet": pkt}), self.write_cfg({
                1: {"spawn_child": True, "wait_file": "go-arms", "state": "ok"},
                2: {"spawn_child": True, "wait_file": "go-arms", "state": "failed", "why": "model error"},
                3: {"spawn_child": True, "wait_file": "go-arms", "state": "ok"}}):
            import threading
            t_start = time.monotonic()

            def release():
                self.assertTrue(wait_file(self.bdir / "prep-started"))
                time.sleep(0.25)
                touch(self.bdir / "go-prep")
                for s in (1, 2, 3):
                    self.assertTrue(wait_file(self.bdir / ("s%d-acked" % s)))
                touch(self.bdir / "go-arms")

            th = threading.Thread(target=release, daemon=True)
            th.start()
            out = sc.run_council(COUNCIL, self.claim, "alpha", {}, {}, cap=40.0,
                                 prep_argv=self.prep_argv(), arm_argv=self.arm_argv(),
                                 grace=0.5, prep_grace=0.4, shutdown_budget=2.0)
            th.join(timeout=10)
        self.assertEqual((out["state"], out["cancelled"], out["uncertain"]), ("done", False, False))
        self.assertAlmostEqual(out["arm_deadline"] - out["started"], 20.0, delta=0.05)
        self.assertLess(out["remaining"], 40.0 - 0.2)
        self.assertGreater(out["started"], t_start - 1.0)
        self.assertEqual([r["state"] for r in out["results"]], ["ok", "failed", "ok"])
        self.assertIsNotNone(out["results"][0]["paper"])
        self.assertIsNone(out["results"][1]["paper"])
        self.assertIsNotNone(out["results"][2]["paper"])
        rec = self.claim.record
        self.assertEqual(rec["writers"]["prepare"]["state"], "done")
        self.assertEqual({k: rec["workers"][k]["state"] for k in ("1", "2", "3")}, {"1": "done", "2": "failed", "3": "done"})

    def test_hung_preparation_bounded_externally(self):
        # Case A: prep ignores SIGTERM and hangs; external bound kills it cleanly, records failed, starts no arms.
        with self.write_prep_cfg({"hang": True, "ignore_term": True, "packet": self.packet()}):
            began = time.monotonic()
            out = sc.run_council(COUNCIL, self.claim, "alpha", {}, {}, cap=2.4,
                                 prep_argv=self.prep_argv(), arm_argv=self.arm_argv(),
                                 prep_grace=0.3, shutdown_budget=1.5)
            elapsed = time.monotonic() - began
        self.assertEqual((out["state"], out["uncertain"], out["results"]), ("failed", False, []))
        self.assertTrue((self.bdir / "prep-sigterm").exists())
        self.assertLess(elapsed, 10.0)
        rec = self.claim.record
        self.assertEqual(rec["writers"]["prepare"]["state"], "failed")
        self.assertEqual(rec["workers"], {})
        self.assertFalse(sc.group_alive(rec["writers"]["prepare"]["pid"]))

        # Case B: unread birth on live hung prep leaves writer uncertain and forbids starts.
        self.claim.close()
        self.claim = so.claim("beta", self.anchor, "2026-12-23", state=self.state,
                              scratch_parent=os.path.dirname(str(self.root)))
        sa.open_root(COUNCIL, self.claim)
        real_birth = so.read_birth
        with self.write_prep_cfg({"hang": True, "ignore_term": True, "packet": self.packet()}), \
                mock.patch.object(so, "read_birth", lambda pid: None if pid != os.getpid() else real_birth(pid)), \
                mock.patch.object(sc, "_pid_ours", lambda p, b: None):
            out2 = sc.run_council(COUNCIL, self.claim, "beta", {}, {}, cap=2.0,
                                  prep_argv=self.prep_argv(), arm_argv=self.arm_argv(),
                                  prep_grace=0.2, shutdown_budget=0.6)
        pid = self.claim.record["writers"]["prepare"]["pid"]
        self._extra(pid)
        self.assertEqual((out2["state"], out2["uncertain"], out2["results"]), ("uncertain", True, []))
        self.assertEqual(self.claim.record["writers"]["prepare"]["state"], "uncertain")
        with self.assertRaises(so.OwnerError):
            self.claim.record_worker_intent(self.claim.token, 1)

    def test_hung_arm_setup_does_not_starve_other_arms(self):
        pkt = self.packet(("agy", "agy", "agy"))
        with self.write_cfg({
                1: {"spawn_child": True, "wait_file": "go-12", "state": "ok"},
                2: {"spawn_child": True, "wait_file": "go-12", "state": "ok"},
                3: {"hang_setup": True, "ignore_term": True}}), \
                mock.patch.object(sa, "READY", 2.0):
            import threading

            def release():
                # Both running arms MUST receive child ack while slot 3 is still hung before ready.
                self.assertTrue(wait_file(self.bdir / "s3-booted"))
                self.assertTrue(wait_file(self.bdir / "s1-acked"))
                self.assertTrue(wait_file(self.bdir / "s2-acked"))
                self.assertFalse((self.bdir / "s3-ready").exists())
                touch(self.bdir / "go-12")

            th = threading.Thread(target=release, daemon=True)
            th.start()
            out = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 25.0, cap_end=time.monotonic() + 40.0,
                              argv=self.arm_argv(), grace=0.3, shutdown_budget=1.5)
            th.join(timeout=10)
        self.assertEqual((out["state"], out["uncertain"]), ("done", False))
        self.assertEqual([r["state"] for r in out["results"]], ["ok", "ok", "failed"])
        self.assertIn("did not start", out["results"][2]["why"])
        rec = self.claim.record
        self.assertEqual({k: rec["workers"][k]["state"] for k in ("1", "2", "3")}, {"1": "done", "2": "done", "3": "failed"})
        self.assertIsNone(rec["workers"]["3"]["pid"])
        s3_pid = int((self.bdir / "s3-booted").read_text().split()[0])
        self.assertFalse(sc.group_alive(s3_pid))

    def test_two_slow_stops_parallel_and_second_stop_success(self):
        pkt = self.packet(("agy", "agy", "agy"))
        # Slot 1 exits on first stop (SIGTERM); slots 2 & 3 ignore SIGTERM (two slow stops) and die on SIGKILL (second stop).
        with self.write_cfg({
                1: {"spawn_child": True, "wait_file": "never"},
                2: {"spawn_child": True, "ignore_term": True, "child_ignore_term": True, "wait_file": "never"},
                3: {"spawn_child": True, "ignore_term": True, "child_ignore_term": True, "wait_file": "never"}}):
            import threading
            sup = sc.ArmSupervisor(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                                   argv=self.arm_argv(), grace=2.0, shutdown_budget=6.0)
            stop_at = []

            def trigger_halfway():
                for s in (1, 2, 3):
                    self.assertTrue(wait_file(self.bdir / ("s%d-acked" % s)))
                stop_at.append(time.monotonic())
                sup.deadline = time.monotonic() - 0.01

            th = threading.Thread(target=trigger_halfway, daemon=True)
            th.start()
            out = sup.run()
            th.join(timeout=10)
        elapsed = time.monotonic() - stop_at[0]
        self.assertEqual((out["state"], out["uncertain"], out["cancelled"]), ("done", False, False))
        self.assertEqual([r["state"] for r in out["results"]], ["stopped", "stopped", "stopped"])
        term_at = {}
        for s in (1, 2, 3):
            p = self.bdir / ("s%d-sigterm" % s)
            self.assertTrue(p.exists())
            term_at[s] = float(p.read_text().split()[1])
            w = self.claim.record["workers"][str(s)]
            self.assertEqual(w["state"], "stopped")
            self.assertFalse(sc.group_alive(w["pid"]))
            for g in w["detached_groups"]:
                self.assertFalse(sc.group_alive(g))
        # Parallel stop: both slow stops receive SIGTERM together (not 2.0s apart sequentially) and finish well below cap.
        self.assertLess(abs(term_at[2] - term_at[3]), 1.2)
        self.assertLess(elapsed, 20.0)
        self.assertEqual(self.claim.record["debts"], [])

    def test_late_answer_never_admitted(self):
        pkt = self.packet(("agy", "agy"))
        with self.write_cfg({
                1: {"state": "ok"},
                2: {"late_on_term": True, "wait_file": "never"}}):
            import threading
            sup = sc.ArmSupervisor(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                                   argv=self.arm_argv(), grace=2.0, shutdown_budget=5.0)

            def trigger():
                self.assertTrue(wait_file(self.bdir / "s1-done"))
                self.assertTrue(wait_file(self.bdir / "s2-go"))
                # Wait until slot 1 is settled on disk, then hit halfway deadline while slot 2 writes a late answer on TERM.
                end = time.monotonic() + 10.0
                while self.claim.record["workers"].get("1", {}).get("state") != "done" and time.monotonic() < end:
                    time.sleep(0.02)
                sup.deadline = time.monotonic() - 0.01

            th = threading.Thread(target=trigger, daemon=True)
            th.start()
            out = sup.run()
            th.join(timeout=10)
        self.assertEqual((out["state"], out["uncertain"]), ("done", False))
        self.assertEqual(out["results"][0]["state"], "ok")
        self.assertIsNotNone(out["results"][0]["paper"])
        self.assertEqual((out["results"][1]["state"], out["results"][1]["paper"], out["results"][1]["sha"]),
                         ("stopped", None, None))
        # Even though slot 2 wrote paper.md + result.json("ok") after TERM, owner record never admits its sha.
        self.assertTrue((self.root / "arms/2/paper.md").exists())
        self.assertEqual(self.claim.record["workers"]["2"]["state"], "stopped")
        self.assertIsNone(self.claim.record["workers"]["2"]["outcome"]["sha"])

    def test_unread_status_persists_uncertain_and_forbids_starts(self):
        # Case A: live detached child whose birth is unreadable is never killed, persists uncertain, retains box debt.
        pkt = self.packet(("agy", "agy"))
        with self.write_cfg({
                1: {"state": "ok"},
                2: {"spawn_child": True, "child_ignore_term": True, "keep_child_on_exit": True, "wait_file": "never"}}):
            import threading
            sup = sc.ArmSupervisor(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                                   argv=self.arm_argv(), grace=0.25, shutdown_budget=0.7)
            child_pid = []
            real_birth = so.read_birth

            def fake_birth(pid):
                if child_pid and pid == child_pid[0]:
                    return None
                return real_birth(pid)

            def trigger():
                self.assertTrue(wait_file(self.bdir / "s1-done"))
                self.assertTrue(wait_file(self.bdir / "s2-acked"))
                child_pid.append(int((self.bdir / "s2-child.pid").read_text().strip()))
                self._extra(child_pid[0])
                sup.deadline = time.monotonic() - 0.01

            th = threading.Thread(target=trigger, daemon=True)
            th.start()
            with mock.patch.object(so, "read_birth", side_effect=fake_birth):
                out = sup.run()
            th.join(timeout=10)
        self.assertEqual((out["state"], out["uncertain"]), ("uncertain", True))
        self.assertEqual(out["results"][1]["state"], "uncertain")
        # Child with unreadable birth was NOT killed!
        self.assertTrue(COUNCIL.group_left(child_pid[0]))
        w2 = self.claim.record["workers"]["2"]
        self.assertEqual(w2["state"], "uncertain")
        self.assertIn(child_pid[0], w2["detached_groups"])
        self.assertTrue((self.root / "arms/2/box").exists())
        self.assertTrue(any(d["path"].endswith("/arms/2/box") for d in self.claim.record["debts"]))
        with self.assertRaises(so.OwnerError):
            self.claim.record_pen_intent(self.claim.token, "pen-1")

        # Case B: Codex arm whose harness record cannot be read persists uncertain.
        self.claim.close()
        self.claim = so.claim("gamma", self.anchor, "2026-12-23", state=self.state,
                              scratch_parent=os.path.dirname(str(self.root)))
        sa.open_root(COUNCIL, self.claim)
        for p in self.bdir.iterdir():
            p.unlink()
        pkt_c = self.packet(("codex",))
        with self.write_cfg({1: {"wait_file": "never"}}), \
                mock.patch.object(sa, "codex_groups", side_effect=OSError("unreadable")):
            sup2 = sc.ArmSupervisor(COUNCIL, self.claim, pkt_c, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                                    argv=self.arm_argv(), grace=0.2, shutdown_budget=0.6)
            import threading

            def trig2():
                self.assertTrue(wait_file(self.bdir / "s1-go"))
                sup2.deadline = time.monotonic() - 0.01

            th2 = threading.Thread(target=trig2, daemon=True)
            th2.start()
            out2 = sup2.run()
            th2.join(timeout=10)
        self.assertEqual((out2["state"], out2["uncertain"]), ("uncertain", True))
        self.assertEqual(self.claim.record["workers"]["1"]["state"], "uncertain")
        self.assertRegex(out2["results"][0]["why"], "does not read")

    def test_signal_during_third_start(self):
        # Subcase A: cancel latched right as slot 3 is about to launch -> slot 3 never launches, slots 1 & 2 stop concurrently.
        pkt = self.packet(("agy", "agy", "agy"))
        flag = []
        real_launch = sa.Arm.launch

        def hooked_launch(arm_self):
            if arm_self.slot == 3:
                flag.append(True)
            return real_launch(arm_self)

        with self.write_cfg({1: {"wait_file": "never"}, 2: {"wait_file": "never"}, 3: {"wait_file": "never"}}), \
                mock.patch.object(sa.Arm, "launch", hooked_launch):
            out = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                              cancelled=lambda: bool(flag), argv=self.arm_argv(), grace=0.4, shutdown_budget=2.0)
        self.assertEqual((out["state"], out["cancelled"], out["uncertain"]), ("stopped", True, False))
        self.assertEqual(set(self.claim.record["workers"]), {"1", "2"})
        self.assertEqual([r["state"] for r in out["results"]], ["stopped", "stopped", "stopped"])
        self.assertFalse((self.root / "arms/3").exists())

        # Subcase B: cancel latched while slot 3 is spawned and waiting before ready -> slot 3 never gets go, all 3 stop.
        self.claim.close()
        self.claim = so.claim("delta", self.anchor, "2026-12-23", state=self.state,
                              scratch_parent=os.path.dirname(str(self.root)))
        sa.open_root(COUNCIL, self.claim)
        for p in self.bdir.iterdir():
            p.unlink()
        flag2 = []
        with self.write_cfg({1: {"wait_file": "never"}, 2: {"wait_file": "never"}, 3: {"hang_setup": True}}):
            import threading

            def fire():
                self.assertTrue(wait_file(self.bdir / "s1-go"))
                self.assertTrue(wait_file(self.bdir / "s2-go"))
                self.assertTrue(wait_file(self.bdir / "s3-booted"))
                flag2.append(True)

            th = threading.Thread(target=fire, daemon=True)
            th.start()
            out2 = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                               cancelled=lambda: bool(flag2), argv=self.arm_argv(), grace=0.4, shutdown_budget=2.0)
            th.join(timeout=10)
        self.assertEqual((out2["state"], out2["cancelled"], out2["uncertain"]), ("stopped", True, False))
        self.assertFalse((self.bdir / "s3-go").exists())
        for s in (1, 2, 3):
            w = self.claim.record["workers"][str(s)]
            self.assertEqual(w["state"], "stopped")
            if w["pid"]:
                self.assertFalse(sc.group_alive(w["pid"]))
        s3_pid = int((self.bdir / "s3-booted").read_text().split()[0])
        self.assertFalse(sc.group_alive(s3_pid))

    def test_signal_during_registration(self):
        # Subcase A: cancel arrives during initial register_worker of slot 2 -> go never sent, both arms stop.
        pkt = self.packet(("agy", "agy"))
        flag = []
        real_reg = self.claim.register_worker

        def reg_initial(tok, slot, pid, **kw):
            res = real_reg(tok, slot, pid, **kw)
            if str(slot) == "2" and not kw.get("detached_groups"):
                flag.append(True)
            return res

        with self.write_cfg({1: {"wait_file": "never"}, 2: {"wait_file": "never"}}), \
                mock.patch.object(self.claim, "register_worker", side_effect=reg_initial):
            out = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                              cancelled=lambda: bool(flag), argv=self.arm_argv(), grace=0.4, shutdown_budget=2.0)
        self.assertEqual((out["state"], out["cancelled"], out["uncertain"]), ("stopped", True, False))
        self.assertFalse((self.bdir / "s2-go").exists())
        self.assertIsNotNone(self.claim.record["workers"]["2"]["pid"])

        # Subcase B: cancel arrives during child group registration -> group persisted, ack never sent, child killed.
        self.claim.close()
        self.claim = so.claim("epsilon", self.anchor, "2026-12-23", state=self.state,
                              scratch_parent=os.path.dirname(str(self.root)))
        sa.open_root(COUNCIL, self.claim)
        for p in self.bdir.iterdir():
            p.unlink()
        flag2 = []
        real_reg2 = self.claim.register_worker

        def reg_group(tok, slot, pid, **kw):
            res = real_reg2(tok, slot, pid, **kw)
            if kw.get("detached_groups"):
                flag2.append(True)
            return res

        with self.write_cfg({1: {"spawn_child": True, "wait_file": "never"}, 2: {"wait_file": "never"}}), \
                mock.patch.object(self.claim, "register_worker", side_effect=reg_group):
            out2 = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                               cancelled=lambda: bool(flag2), argv=self.arm_argv(), grace=0.4, shutdown_budget=2.0)
        self.assertEqual((out2["state"], out2["cancelled"], out2["uncertain"]), ("stopped", True, False))
        self.assertFalse((self.bdir / "s1-acked").exists())
        w1 = self.claim.record["workers"]["1"]
        self.assertEqual(len(w1["detached_groups"]), 1)
        self.assertFalse(sc.group_alive(w1["detached_groups"][0]))

    def test_signal_during_another_stop(self):
        # Subcase A: slot 3 hung in setup and is already in stopping (ignoring TERM); signal lands -> slots 1 & 2 stop too,
        # and slot 3's stop deadline is not stretched.
        pkt = self.packet(("agy", "agy", "agy"))
        flag = []
        with self.write_cfg({
                1: {"spawn_child": True, "wait_file": "never"},
                2: {"spawn_child": True, "wait_file": "never"},
                3: {"hang_setup": True, "ignore_term": True}}), \
                mock.patch.object(sa, "READY", 1.0):
            import threading
            sig_at = []

            def fire_during_stop():
                self.assertTrue(wait_file(self.bdir / "s1-acked"))
                self.assertTrue(wait_file(self.bdir / "s2-acked"))
                # Wait until slot 3 actually received SIGTERM from its setup timeout stop!
                self.assertTrue(wait_file(self.bdir / "s3-sigterm"))
                sig_at.append(time.monotonic())
                flag.append(True)

            th = threading.Thread(target=fire_during_stop, daemon=True)
            th.start()
            out = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                              cancelled=lambda: bool(flag), argv=self.arm_argv(), grace=0.6, shutdown_budget=2.0)
            th.join(timeout=10)
        self.assertEqual((out["state"], out["cancelled"], out["uncertain"]), ("stopped", True, False))
        self.assertLess(time.monotonic() - sig_at[0], 6.0)
        for s in (1, 2, 3):
            w = self.claim.record["workers"][str(s)]
            self.assertEqual(w["state"], "stopped")
            if w["pid"]:
                self.assertFalse(sc.group_alive(w["pid"]))
        s3_pid = int((self.bdir / "s3-booted").read_text().split()[0])
        self.assertFalse(sc.group_alive(s3_pid))

        # Subcase B: halfway timeout stop is already underway on two slow-stopping arms when a signal lands mid-grace.
        self.claim.close()
        self.claim = so.claim("zeta", self.anchor, "2026-12-23", state=self.state,
                              scratch_parent=os.path.dirname(str(self.root)))
        sa.open_root(COUNCIL, self.claim)
        for p in self.bdir.iterdir():
            p.unlink()
        flag2, halfway_at, deadline_before = [], [], []
        with self.write_cfg({1: {"ignore_term": True}, 2: {"ignore_term": True}}):
            sup = sc.ArmSupervisor(COUNCIL, self.claim, self.packet(("agy", "agy")),
                                   time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                                   cancelled=lambda: bool(flag2), argv=self.arm_argv(), grace=0.8, shutdown_budget=2.0)
            import threading

            def fire_mid_halfway():
                self.assertTrue(wait_file(self.bdir / "s1-go"))
                self.assertTrue(wait_file(self.bdir / "s2-go"))
                halfway_at.append(time.monotonic())
                sup.deadline = time.monotonic() - 0.01
                self.assertTrue(wait_file(self.bdir / "s1-sigterm"))
                self.assertTrue(wait_file(self.bdir / "s2-sigterm"))
                deadline_before.append(sup.stop_deadline)
                flag2.append(True)

            th2 = threading.Thread(target=fire_mid_halfway, daemon=True)
            th2.start()
            out2 = sup.run()
            th2.join(timeout=10)
        self.assertEqual((out2["state"], out2["cancelled"], out2["uncertain"]), ("stopped", True, False))
        # Deadline was NOT stretched past the original halfway stop bound.
        self.assertIsNotNone(deadline_before[0])
        self.assertLessEqual(sup.stop_deadline, deadline_before[0])
        self.assertLess(time.monotonic() - halfway_at[0], 6.0)

    def _start_supervisor(self, scope_name, pkt, slot_cfg, *, fail_on_reg=False):
        self.cfg_path.write_text(json.dumps({str(k): dict(v, bdir=str(self.bdir)) for k, v in slot_cfg.items()}), encoding="utf-8")
        pkt_path = self.top / ("pkt-%s.json" % scope_name)
        pkt_path.write_text(json.dumps(pkt), encoding="utf-8")
        runner = """
import json, os, signal, sys, time
sys.path[:0] = [%r, %r]
import common, scope_arm as sa, scope_council as sc, scope_owner as so, scope_supervisor as sup
signal.signal(signal.SIGHUP, signal.SIG_DFL)
council = common.load_source("council", str(common.tool("council")))
pkt = json.load(open(%r, encoding="utf-8"))
def run_arms_lc(ctx, out_path):
    if %r:
        real = ctx["claim"].register_worker
        def boom(tok, slot, pid, **kw):
            if kw.get("detached_groups"):
                raise so.PersistError("disk full")
            return real(tok, slot, pid, **kw)
        ctx["claim"].register_worker = boom
    s = sc.ArmSupervisor(council, ctx["claim"], pkt, min(ctx["deadline"], time.monotonic() + 30.0),
                         cap_end=ctx["deadline"], cancelled=ctx["cancelled"], watch_fd=ctx["watch_fd"],
                         argv=[sys.executable, %r], grace=0.5, shutdown_budget=2.0)
    ctx["shutdowns"].append(s.shutdown)
    try:
        got = s.run()
    finally:
        if s.shutdown in ctx["shutdowns"]:
            ctx["shutdowns"].remove(s.shutdown)
    if got["cancelled"] or ctx["cancelled"]():
        raise EOFError("cancelled during arms")
    sa.publish(out_path, json.dumps(got))
sys.exit(sup.serve(%r, %r, "2026-12-23", os.getpid(), 60.0, lifecycle={"run_arms": run_arms_lc}, shutdown_budget=2.0))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"), str(pkt_path), fail_on_reg,
       str(self.worker_script), scope_name, str(self.anchor))
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=os.path.dirname(str(self.root)),
                   S6_CFG=str(self.cfg_path))
        p = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.addCleanup(self._reap, p)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        tok, seq, op, receipt = p.stdout.readline().decode().split()
        self.assertEqual((seq, op), ("0", "claim"))
        return p, tok, receipt

    def _reap(self, p):
        if p.poll() is None:
            p.kill()
        p.wait(timeout=10)
        for f in (p.stdin, p.stdout, p.stderr):
            if f:
                f.close()

    def test_signal_during_polling_and_supervisor_concurrent_shutdown(self):
        # Exercises real scope_supervisor.serve with real TERM/INT/HUP during polling, shell EOF, and OwnerError.
        pkt = self.packet(("agy", "agy", "agy"))
        for name, sig in (("term", signal.SIGTERM), ("int", signal.SIGINT), ("hup", signal.SIGHUP), ("eof", None)):
            with self.subTest(case=name):
                for f in self.bdir.iterdir():
                    f.unlink()
                scope_name = "poll-" + name
                slots = {1: {"spawn_child": True, "ignore_term": True, "wait_file": "never"},
                         2: {"spawn_child": True, "ignore_term": True, "wait_file": "never"},
                         3: {"spawn_child": True, "wait_file": "never"}}
                p, tok, receipt = self._start_supervisor(scope_name, pkt, slots)
                out_file = str(self.top / ("out-%s.json" % name))
                p.stdin.write((json.dumps([tok, 1, "run_arms", [out_file], receipt]) + "\n").encode())
                p.stdin.flush()
                for s in (1, 2, 3):
                    self.assertTrue(wait_file(self.bdir / ("s%d-acked" % s)))
                began = time.monotonic()
                if sig is None:
                    p.stdin.close()
                else:
                    os.kill(p.pid, sig)
                self.assertEqual(p.wait(timeout=15), 143, p.stderr.read().decode("utf-8", "replace"))
                self.assertLess(time.monotonic() - began, 10.0)
                self.assertEqual(p.stdout.read(), b"")   # never acknowledged cancelled run
                rec = so.read_record(scope_name, self.state)
                self.assertEqual(rec["phase"], "recovering")
                for s in ("1", "2", "3"):
                    self.assertEqual(rec["workers"][s]["state"], "stopped")
                    self.assertFalse(sc.group_alive(rec["workers"][s]["pid"]))
                    for g in rec["workers"][s]["detached_groups"]:
                        self.assertFalse(sc.group_alive(g))
                with so.open_lock(scope_name, self.state):
                    pass  # flock released cleanly

        # OwnerError during run_arms kills all live arms concurrently without hanging, retains mark, exits 143.
        for f in self.bdir.iterdir():
            f.unlink()
        p, tok, receipt = self._start_supervisor("poll-ownererr", self.packet(("agy", "agy")),
                                                 {1: {"spawn_child": True, "wait_file": "never"},
                                                  2: {"wait_file": "never"}}, fail_on_reg=True)
        p.stdin.write((json.dumps([tok, 1, "run_arms", [str(self.top / "out-err.json")], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertEqual(p.wait(timeout=15), 143, p.stderr.read().decode("utf-8", "replace"))
        rec = so.read_record("poll-ownererr", self.state)
        self.assertIsNotNone(rec)
        self.assertEqual(rec["phase"], "recovering")
        for w in rec["workers"].values():
            if w["pid"]:
                self.assertFalse(sc.group_alive(w["pid"]))
        cpid_file = self.bdir / "s1-child.pid"
        if cpid_file.exists():
            self.assertFalse(sc.group_alive(int(cpid_file.read_text().strip())))

    def test_signal_latch_preserves_ignored_hup_and_latches_term(self):
        script = """
import os, signal, sys
sys.path.insert(0, %r)
import scope_council as sc
signal.signal(signal.SIGHUP, signal.SIG_IGN)
with sc.signal_latch() as cancelled:
    os.kill(os.getpid(), signal.SIGHUP)
    assert not cancelled(), "ignored HUP must stay ignored"
    os.kill(os.getpid(), signal.SIGTERM)
    assert cancelled(), "SIGTERM must latch"
print("ok")
""" % str(MODULE / "lib")
        r = subprocess.run([sys.executable, "-c", script], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "ok"), r.stderr)

    def test_builtin_supervisor_prepare_and_run_arms_requests(self):
        pkt = self.packet(("agy", "agy"))
        self.cfg_path.write_text(json.dumps({
            "1": {"state": "ok", "bdir": str(self.bdir)},
            "2": {"state": "ok", "bdir": str(self.bdir)},
        }), encoding="utf-8")
        self.prep_cfg_path.write_text(json.dumps({"packet": pkt, "bdir": str(self.bdir)}), encoding="utf-8")
        runner = """
import os, sys
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_supervisor as sup
orig_prep = sc.prepare_bounded
sc.prepare_bounded = lambda *a, **k: orig_prep(*a, argv=[sys.executable, %r], **k)
orig_sup = sc.ArmSupervisor
class PatchedSup(orig_sup):
    def __init__(self, *a, **k):
        k["argv"] = [sys.executable, %r]
        super().__init__(*a, **k)
sc.ArmSupervisor = PatchedSup
sys.exit(sup.serve("builtin-lc", %r, "2026-12-23", os.getpid(), 60.0))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"),
       str(self.prep_script), str(self.worker_script), str(self.anchor))
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=os.path.dirname(str(self.root)))
        p = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.addCleanup(self._reap, p)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        tok, seq, op, receipt = p.stdout.readline().decode().split()
        self.assertEqual((seq, op), ("0", "claim"))

        def send_req(n, method, args):
            p.stdin.write((json.dumps([tok, n, method, args, receipt]) + "\n").encode())
            p.stdin.flush()
            if not select.select([p.stdout], [], [], 25)[0]:
                p.kill()
                self.fail("no reply for %s: %s" % (method, p.stderr.read().decode("utf-8", "replace")))
            rtok, rseq, rmethod, rrec = p.stdout.readline().decode().split()
            self.assertEqual((rtok, int(rseq), rmethod), (tok, n, method))
            return rrec

        rec = so.read_record("builtin-lc", self.state)
        root = Path(sa.open_root(COUNCIL, mock.Mock(scratch_root=rec["scratch"]["root"], token=tok, register_scratch=lambda t: None)))
        receipt = send_req(1, "register_scratch", [])
        prep_job = root / "in-prep.json"
        prep_out = root / "out-prep.json"
        sa.publish(str(prep_job), json.dumps({"scope": "builtin-lc", "req": {}, "opening": {}, "seconds": 20.0}))
        receipt = send_req(2, "prepare", [str(prep_job), str(prep_out)])
        prep_res = json.loads(sa.held(str(prep_out)))
        self.assertEqual(prep_res["state"], "ok")

        arms_job = root / "in-arms.json"
        arms_out = root / "out-arms.json"
        sa.publish(str(arms_job), json.dumps({"packet": prep_res["packet"], "seconds": 20.0}))
        receipt = send_req(3, "run_arms", [str(arms_job), str(arms_out)])
        arms_res = json.loads(sa.held(str(arms_out)))
        self.assertEqual((arms_res["state"], [r["state"] for r in arms_res["results"]]), ("done", ["ok", "ok"]))
        p.stdin.close()
        self.assertEqual(p.wait(timeout=15), 143)

    def test_prepare_cli_entry_catches_scope_packet_refused(self):
        # Running scope_council.py --prepare executes as __main__; scope_packet.Refused must still be caught cleanly.
        got = sc.prepare_bounded(self.claim, "no-such-scope-s6", {}, {}, str(self.root), time.monotonic() + 20.0,
                                 grace=0.3, shutdown_budget=1.5)
        self.assertEqual(got["state"], "refused", got)
        self.assertIsNone(got["packet"])
        self.assertTrue(got["why"])
        self.assertEqual(self.claim.record["writers"]["prepare"]["state"], "failed")

    def test_prepare_release_follows_durable_registration_and_survives_owner_death(self):
        for mode in ("release", "kill", "cancel", "expiry"):
            with self.subTest(mode=mode):
                folder = self.top / ("gate-" + mode)
                folder.mkdir()
                child = folder / "child.py"
                child.write_text('''import json, os, sys
from pathlib import Path
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_packet as sp, scope_owner as so
at = Path(%r)
def prepare(*args, **kw):
    writer = so.read_record(args[2])["writers"]["prepare"]
    (at / "prepared").write_text(json.dumps(writer))
    assert writer["pid"] == writer["pgid"] == os.getpid() and writer["state"] == "running"
    return {}
sp.prepare = prepare
(at / "entered").touch()
sys.exit(sc._prepare_main(sys.argv[1]))
''' % (str(MODULE / "lib"), str(MODULE.parent / "regatta/hooks"), str(folder)), encoding="utf-8")
                name = "prep-gate-" + mode
                driver = '''import json, os, sys, time
from pathlib import Path
sys.path[:0] = [%r, %r]
import common, scope_arm as sa, scope_council as sc, scope_owner as so
at = Path(%r)
claim = so.claim(%r, %r, "2026-12-23", scratch_parent=%r)
sa.open_root(common.load_source("council", str(common.tool("council"))), claim)
register = claim.register_writer
def held(*args, **kw):
    sa.publish(str(at / "pid"), str(args[2]))
    end = time.monotonic() + 20
    while not (at / "release").exists() and time.monotonic() < end:
        time.sleep(.02)
    assert (at / "release").exists(), "registration barrier never released"
    return register(*args, **kw)
claim.register_writer = held
seconds = 2 if %r == "expiry" else 30
sa.publish(str(at / "deadline"), str(time.time() + seconds))
try:
    out = sc.prepare_bounded(claim, %r, {}, {}, claim.scratch_root, time.monotonic() + seconds,
                             cancelled=(at / "cancel").exists, argv=[sys.executable, %r], grace=.1, shutdown_budget=1.5)
    (at / "out").write_text(json.dumps(out))
finally:
    claim.close()
''' % (str(MODULE / "lib"), str(MODULE.parent / "regatta/hooks"), str(folder), name, str(self.anchor),
       os.path.dirname(str(self.root)), mode, name, str(child))
                p = subprocess.Popen([sys.executable, "-c", driver], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=dict(os.environ, AURORA_OWNER_STATE=str(self.state)))
                self.addCleanup(self._reap, p)
                self.assertTrue(wait_file(folder / "pid"))
                self.assertTrue(wait_file(folder / "entered"))
                pid = int((folder / "pid").read_text())
                record = so.read_record(name, self.state)
                self.assertEqual(record["writers"]["prepare"]["state"], "intent")
                self.assertIsNone(record["writers"]["prepare"]["pid"])
                self.assertFalse((folder / "prepared").exists())
                if mode == "kill":
                    p.kill()
                    p.wait(timeout=10)
                    until = time.monotonic() + 10
                    while sc.group_alive(pid) and time.monotonic() < until:
                        time.sleep(.02)
                    self.assertFalse(sc.group_alive(pid))
                else:
                    if mode == "cancel":
                        (folder / "cancel").touch()
                    elif mode == "expiry":
                        until = float((folder / "deadline").read_text()) + .1
                        while time.time() < until:
                            time.sleep(.02)
                    (folder / "release").touch()
                    self.assertEqual(p.wait(timeout=10), 0, p.stderr.read().decode())
                    out = json.loads((folder / "out").read_text())
                    self.assertEqual(out["state"], "ok" if mode == "release" else "stopped" if mode == "cancel" else "failed")
                self.assertEqual((folder / "prepared").exists(), mode == "release")

    def test_prepare_without_a_valid_release_never_collects(self):
        job, out, started = self.top / "gated-job.json", self.top / "gated-out.json", self.bdir / "collected"
        sa.publish(str(job), json.dumps({"scope": "alpha", "req": {}, "opening": {}, "run_dir": str(self.root),
                                        "left": 30, "out": str(out)}))
        driver = '''import sys
from pathlib import Path
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_packet as sp
def prepare(*a, **k):
    Path(%r).touch()
    return {}
sp.prepare = prepare
sys.exit(sc._prepare_main(%r))
''' % (str(MODULE / "lib"), str(MODULE.parent / "regatta/hooks"), str(started), str(job))
        for release in (b"", b"{}\n", b'{"go":0}\n', b'{"go":true}\n', b'broken\n'):
            with self.subTest(release=release):
                run = subprocess.run([sys.executable, "-c", driver], input=release, capture_output=True, timeout=15)
                self.assertEqual(run.returncode, 143, run.stderr.decode())
                self.assertFalse(started.exists() or out.exists())

    def test_group_alive_recheck_clears_exit_race_and_keeps_synthetic_base(self):
        # A group that vanishes between base() and killpg() must not read alive when base() now says False.
        calls = []

        def racing_base(_g):
            calls.append(1)
            return len(calls) == 1

        self.assertFalse(sc.group_alive(2 ** 22 + 99, base=racing_base))
        self.assertEqual(len(calls), 2)
        # A synthetic test predicate that stays True is still trusted.
        self.assertTrue(sc.group_alive(2 ** 22 + 99, base=lambda _g: True))

    def test_zombie_leader_with_unreadable_descendant_retains_the_group(self):
        import errno
        import io
        from types import SimpleNamespace
        group = 100
        packet = self.packet(("agy",))
        arm = sa.Arm(COUNCIL, self.claim, packet, packet["roster"]["entries"][0], time.monotonic() + 10)
        arm.groups[group] = None
        for descendant, expected in ((b"101 (child) S 1 100", True), (OSError(errno.EIO, "unread"), True),
                                     (FileNotFoundError(), False), (b"101 (child) Z 1 100", False),
                                     (b"torn stat", True)):
            with self.subTest(descendant=descendant):
                def read(path, *_a, **_k):
                    if path == "/proc/100/stat":
                        return io.BytesIO(b"100 (leader) Z 1 100")
                    self.assertEqual(path, "/proc/101/stat")
                    if isinstance(descendant, Exception):
                        raise descendant
                    return io.BytesIO(descendant)
                with mock.patch.object(sc.os.path, "isdir", return_value=True), \
                        mock.patch.object(sc.os, "scandir") as scan, \
                        mock.patch.object(sc.os, "killpg"), mock.patch.object(sa, "alive", return_value=True), \
                        mock.patch("builtins.open", side_effect=read):
                    scan.return_value.__enter__.return_value = [SimpleNamespace(name="100"), SimpleNamespace(name="101")]
                    self.assertEqual(sc.group_alive(group), expected)
                    self.assertEqual(arm.left(), [group] if expected else [])
                    if isinstance(descendant, OSError) and not isinstance(descendant, FileNotFoundError):
                        # A separate ESRCH still proves the group ended during inspection.
                        with mock.patch.object(sc.os, "killpg", side_effect=[None, ProcessLookupError()]):
                            self.assertFalse(sc.group_alive(group))

    def test_malformed_lifecycle_job_marks_recovering(self):
        for name, method, payload in (
                ("bad-prep", "prepare", {"seconds": 5.0}),
                ("bad-arms-empty", "run_arms", {"seconds": 5.0, "packet": {}}),
                ("bad-arms-entry", "run_arms", {"seconds": 5.0, "packet": {"roster": {"entries": [{}]}}}),
                ("bad-arms-non-dict", "run_arms", {"seconds": 5.0, "packet": {
                    "dir": "/tmp", "files": {}, "commit": "a" * 40,
                    "roster": {"anchor": "/tmp", "sources": ["/tmp"], "entries": ["not-a-dict"]}}})):
            with self.subTest(case=name):
                env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=os.path.dirname(str(self.root)))
                p = subprocess.Popen([sys.executable, str(MODULE / "lib" / "scope_supervisor.py"),
                                      name, str(self.anchor), "2026-12-23", str(os.getpid()), "30"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
                self.addCleanup(self._reap, p)
                self.assertTrue(select.select([p.stdout], [], [], 15)[0])
                tok, seq, op, receipt = p.stdout.readline().decode().split()
                self.assertEqual((seq, op), ("0", "claim"))
                bad_in = self.top / ("%s-in.json" % name)
                sa.publish(str(bad_in), json.dumps(payload))
                p.stdin.write((json.dumps([tok, 1, method, [str(bad_in), str(self.top / ("%s-out.json" % name))], receipt]) + "\n").encode())
                p.stdin.flush()
                self.assertEqual(p.wait(timeout=15), 143)
                self.assertEqual(so.read_record(name, self.state)["phase"], "recovering")

    def test_prerelease_uncertain_worker_persists_pid_pgid_birth(self):
        # Findings 1 & 6: a hung pre-ready worker settling as uncertain must persist pid/pgid/birth on disk for S7.
        for name, blank_birth in (("with-birth", False), ("no-birth", True)):
            with self.subTest(case=name):
                self.claim.close()
                self.claim = so.claim("pre-" + name, self.anchor, "2026-12-23", state=self.state,
                                      scratch_parent=os.path.dirname(str(self.root)))
                sa.open_root(COUNCIL, self.claim)
                for p in self.bdir.iterdir():
                    p.unlink()
                pkt = self.packet(("agy",))
                real_birth = so.read_birth
                birth_calls = []

                def maybe_blank(pid):
                    birth_calls.append(pid)
                    return None if blank_birth else real_birth(pid)

                with self.write_cfg({1: {"hang_setup": True, "ignore_term": True}}), \
                        mock.patch.object(sa, "READY", 0.3), \
                        mock.patch.object(so, "read_birth", side_effect=maybe_blank), \
                        mock.patch.object(sc, "group_alive", return_value=True):
                    out = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 20.0, cap_end=time.monotonic() + 30.0,
                                      argv=self.arm_argv(), grace=0.2, shutdown_budget=0.6)
                s1_pid = int((self.bdir / "s1-booted").read_text().split()[0])
                self._extra(s1_pid)
                self.assertEqual((out["state"], out["uncertain"]), ("uncertain", True))
                w = self.claim.record["workers"]["1"]
                self.assertEqual((w["state"], w["pid"], w["pgid"]), ("uncertain", s1_pid, s1_pid))
                if blank_birth:
                    self.assertIsNone(w["birth"])
                else:
                    self.assertTrue(w["birth"])

    def test_finishing_slot_past_deadline_does_not_busyspin(self):
        # Finding 2: a pre-deadline exited arm kept in "finishing" past self.deadline must not return 0.0 wait.
        pkt = self.packet(("agy",))
        now = time.monotonic()
        sup = sc.ArmSupervisor(COUNCIL, self.claim, pkt, deadline=now - 1.0, cap_end=now + 10.0)
        st = sc._Slot(mock.Mock(slot=1))
        st.phase = "finishing"
        st.finish_until = now + 2.0
        sup.slots[1] = st
        wait = sup._next_wait(now)
        self.assertGreater(wait, 0.0)
        self.assertAlmostEqual(wait, sc.POLL_STEP, delta=1e-6)

    def test_run_council_cancelled_after_prepare_returns_per_slot_results(self):
        # Finding 3: stopping right after prepare_bounded returns ok must still emit per-slot results matching S8.
        pkt = self.packet(("agy", "codex"))
        flag = []
        real_prep = sc.prepare_bounded

        def prep_then_cancel(*a, **k):
            res = real_prep(*a, **k)
            flag.append(True)
            return res

        with self.write_prep_cfg({"packet": pkt}), mock.patch.object(sc, "prepare_bounded", side_effect=prep_then_cancel):
            out = sc.run_council(COUNCIL, self.claim, "alpha", {}, {}, cap=30.0, cancelled=lambda: bool(flag),
                                 prep_argv=self.prep_argv(), arm_argv=self.arm_argv(), prep_grace=0.3, shutdown_budget=1.5)
        self.assertEqual((out["state"], out["cancelled"], out["uncertain"]), ("stopped", True, False))
        self.assertEqual([(r["slot"], r["state"], r["paper"]) for r in out["results"]],
                         [(1, "stopped", None), (2, "stopped", None)])
        self.assertEqual(self.claim.record["workers"], {})

    def test_clamped_run_arms_deadline_keeps_shutdown_budget(self):
        # Findings 4 & 7: when run_arms seconds >= remaining supervisor cap, shutdown still gets grace + reap window.
        pkt = self.packet(("agy",))
        self.cfg_path.write_text(json.dumps({
            "1": {"spawn_child": True, "wait_file": "never", "bdir": str(self.bdir)},
        }), encoding="utf-8")
        runner = """
import os, sys, threading, time
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_supervisor as sup
orig_sup = sc.ArmSupervisor
class PatchedSup(orig_sup):
    def __init__(self, *a, **k):
        k["argv"] = [sys.executable, %r]
        super().__init__(*a, **k)
        assert self.deadline <= self.cap_end - self.shutdown_budget, (self.deadline, self.cap_end)
        def fire():
            end = time.monotonic() + 25.0
            while not os.path.exists(%r) and time.monotonic() < end:
                time.sleep(0.02)
            now = time.monotonic() - 0.01
            self.deadline = now
        threading.Thread(target=fire, daemon=True).start()
sc.ArmSupervisor = PatchedSup
sys.exit(sup.serve("clamped-cap", %r, "2026-12-23", os.getpid(), 30.0, shutdown_budget=2.5))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"),
       str(self.worker_script), str(self.bdir / "s1-acked"), str(self.anchor))
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=os.path.dirname(str(self.root)))
        p = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.addCleanup(self._reap, p)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        tok, seq, op, receipt = p.stdout.readline().decode().split()
        self.assertEqual((seq, op), ("0", "claim"))
        rec = so.read_record("clamped-cap", self.state)
        root = Path(sa.open_root(COUNCIL, mock.Mock(scratch_root=rec["scratch"]["root"], token=tok, register_scratch=lambda t: None)))
        p.stdin.write((json.dumps([tok, 1, "register_scratch", [], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        _, _, _, receipt = p.stdout.readline().decode().split()
        arms_job = root / "in-arms.json"
        arms_out = root / "out-arms.json"
        sa.publish(str(arms_job), json.dumps({"packet": pkt, "seconds": 60.0, "grace": 1.0}))
        p.stdin.write((json.dumps([tok, 2, "run_arms", [str(arms_job), str(arms_out)], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertTrue(wait_file(self.bdir / "s1-acked"))
        if not select.select([p.stdout], [], [], 20)[0]:
            p.kill()
            self.fail("no reply for run_arms: %s" % p.stderr.read().decode("utf-8", "replace"))
        rtok, rseq, rmethod, _ = p.stdout.readline().decode().split()
        self.assertEqual((rtok, int(rseq), rmethod), (tok, 2, "run_arms"))
        p.stdin.close()
        self.assertEqual(p.wait(timeout=15), 143, p.stderr.read().decode("utf-8", "replace"))
        self.assertTrue((self.bdir / "s1-sigterm").exists())
        final = so.read_record("clamped-cap", self.state)
        self.assertEqual(final["phase"], "recovering")
        self.assertEqual(final["workers"]["1"]["state"], "stopped")
        self.assertEqual(final["debts"], [])
        self.assertFalse(sc.group_alive(final["workers"]["1"]["pid"]))

    def test_non_owner_error_during_run_arms_stops_active_arms(self):
        # Findings 5 & 10: a non-OwnerError exception inside sup.run must shut down live arms before serve() exits.
        pkt = self.packet(("agy", "agy"))
        self.cfg_path.write_text(json.dumps({
            "1": {"spawn_child": True, "wait_file": "never", "bdir": str(self.bdir)},
            "2": {"wait_file": "never", "bdir": str(self.bdir)},
        }), encoding="utf-8")
        runner = """
import os, sys, time
sys.path[:0] = [%r, %r]
import scope_arm as sa, scope_council as sc, scope_supervisor as sup
orig_launch = sa.Arm.launch
def boom_second(arm_self):
    if arm_self.slot == 2:
        end = time.monotonic() + 15.0
        while not os.path.exists(%r) and time.monotonic() < end:
            time.sleep(0.02)
        raise OSError("boom on slot 2")
    return orig_launch(arm_self)
sa.Arm.launch = boom_second
orig_sup = sc.ArmSupervisor
class PatchedSup(orig_sup):
    def __init__(self, *a, **k):
        k["argv"] = [sys.executable, %r]
        super().__init__(*a, **k)
sc.ArmSupervisor = PatchedSup
sys.exit(sup.serve("boom-lc", %r, "2026-12-23", os.getpid(), 30.0, shutdown_budget=2.0))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"),
       str(self.bdir / "s1-booted"), str(self.worker_script), str(self.anchor))
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=os.path.dirname(str(self.root)))
        p = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.addCleanup(self._reap, p)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        tok, seq, op, receipt = p.stdout.readline().decode().split()
        self.assertEqual((seq, op), ("0", "claim"))
        rec = so.read_record("boom-lc", self.state)
        root = Path(sa.open_root(COUNCIL, mock.Mock(scratch_root=rec["scratch"]["root"], token=tok, register_scratch=lambda t: None)))
        p.stdin.write((json.dumps([tok, 1, "register_scratch", [], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        _, _, _, receipt = p.stdout.readline().decode().split()
        arms_job = root / "in-arms.json"
        arms_out = root / "out-arms.json"
        sa.publish(str(arms_job), json.dumps({"packet": pkt, "seconds": 20.0, "grace": 0.4}))
        p.stdin.write((json.dumps([tok, 2, "run_arms", [str(arms_job), str(arms_out)], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertEqual(p.wait(timeout=15), 143, p.stderr.read().decode("utf-8", "replace"))
        final = so.read_record("boom-lc", self.state)
        self.assertEqual(final["phase"], "recovering")
        self.assertEqual(final["workers"]["1"]["state"], "stopped")
        s1_pid = int((self.bdir / "s1-booted").read_text().split()[0])
        self.assertFalse(sc.group_alive(s1_pid))

    def test_prepare_cancel_into_uncertain_reports_cancelled_and_sends_no_reply(self):
        # Findings 8 & 9: cancel/EOF interrupting prepare into uncertain must set cancelled=True and send no reply.
        flag = []
        with self.write_prep_cfg({"hang": True, "ignore_term": True, "packet": self.packet()}), \
                mock.patch.object(sc, "_pid_ours", lambda p, b: None):
            import threading

            def fire():
                self.assertTrue(wait_file(self.bdir / "prep-started"))
                flag.append(True)

            th = threading.Thread(target=fire, daemon=True)
            th.start()
            out = sc.run_council(COUNCIL, self.claim, "alpha", {}, {}, cap=20.0, cancelled=lambda: bool(flag),
                                 prep_argv=self.prep_argv(), arm_argv=self.arm_argv(),
                                 prep_grace=0.2, shutdown_budget=0.5)
            th.join(timeout=10)
        pid = self.claim.record["writers"]["prepare"]["pid"]
        self._extra(pid)
        self.assertEqual((out["state"], out["cancelled"], out["uncertain"]), ("uncertain", True, True))

        # Subcase B: request-pipe EOF during hung prepare into uncertain must neither write out_path nor send reply.
        for p in self.bdir.iterdir():
            p.unlink()
        self.prep_cfg_path.write_text(json.dumps({"hang": True, "ignore_term": True, "packet": self.packet(), "bdir": str(self.bdir)}), encoding="utf-8")
        runner = """
import os, sys
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_supervisor as sup
orig_prep = sc.prepare_bounded
sc.prepare_bounded = lambda *a, **k: orig_prep(*a, argv=[sys.executable, %r], **k)
sc._pid_ours = lambda p, b: None
sys.exit(sup.serve("prep-eof-unc", %r, "2026-12-23", os.getpid(), 30.0, shutdown_budget=0.5))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"), str(self.prep_script), str(self.anchor))
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=os.path.dirname(str(self.root)))
        p = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.addCleanup(self._reap, p)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        tok, seq, op, receipt = p.stdout.readline().decode().split()
        self.assertEqual((seq, op), ("0", "claim"))
        rec = so.read_record("prep-eof-unc", self.state)
        root = Path(sa.open_root(COUNCIL, mock.Mock(scratch_root=rec["scratch"]["root"], token=tok, register_scratch=lambda t: None)))
        p.stdin.write((json.dumps([tok, 1, "register_scratch", [], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        _, _, _, receipt = p.stdout.readline().decode().split()
        prep_job = root / "in-prep.json"
        prep_out = root / "out-prep.json"
        sa.publish(str(prep_job), json.dumps({"scope": "prep-eof-unc", "req": {}, "opening": {}, "seconds": 20.0, "grace": 0.2}))
        p.stdin.write((json.dumps([tok, 2, "prepare", [str(prep_job), str(prep_out)], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertTrue(wait_file(self.bdir / "prep-started"))
        p.stdin.close()
        self.assertEqual(p.wait(timeout=15), 143, p.stderr.read().decode("utf-8", "replace"))
        self.assertEqual(p.stdout.read(), b"")
        self.assertFalse(prep_out.exists())
        final = so.read_record("prep-eof-unc", self.state)
        self._extra(final["writers"]["prepare"]["pid"])
        self.assertEqual(final["phase"], "recovering")
        self.assertEqual(final["writers"]["prepare"]["state"], "uncertain")

    def test_uncertain_arm_forbids_releasing_starting_arm(self):
        # Slot 1 hits uncertain (unreadable live child birth) while slot 2 is still starting (before ready).
        # Once slot 1 is uncertain, slot 2 must NOT be released (no `go` sent).
        pkt = self.packet(("agy", "agy"))
        with self.write_cfg({
                1: {"spawn_child": True, "child_ignore_term": True, "keep_child_on_exit": True, "wait_file": "go-1"},
                2: {"hang_setup": True}}):
            import threading
            sup = sc.ArmSupervisor(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                                   argv=self.arm_argv(), grace=0.25, shutdown_budget=0.8)
            child_pid = []
            real_birth = so.read_birth

            def fake_birth(pid):
                if child_pid and pid == child_pid[0]:
                    return None
                return real_birth(pid)

            def trigger():
                self.assertTrue(wait_file(self.bdir / "s1-acked"))
                self.assertTrue(wait_file(self.bdir / "s2-booted"))
                child_pid.append(int((self.bdir / "s1-child.pid").read_text().strip()))
                self._extra(child_pid[0])
                touch(self.bdir / "go-1")

            th = threading.Thread(target=trigger, daemon=True)
            th.start()
            with mock.patch.object(so, "read_birth", side_effect=fake_birth), mock.patch.object(sa, "ENDED", 0.5):
                out = sup.run()
            th.join(timeout=10)
        self.assertEqual((out["state"], out["uncertain"]), ("uncertain", True))
        self.assertEqual(out["results"][0]["state"], "uncertain")
        self.assertEqual(out["results"][1]["state"], "failed")
        self.assertIn("uncertain arm", out["results"][1]["why"])
        self.assertFalse((self.bdir / "s2-go").exists())

    def test_prepare_main_sigterm_runs_finally_and_skips_bogus_refused_result(self):
        # _PrepStopped is a BaseException, so scope_packet.prepare's except (Exception, SystemExit) does not swallow it;
        # its finally block kills a reader in its own process group and _prepare_main exits 143 without writing out_path.
        out_path = self.top / "prep-term-out.json"
        job_path = self.top / "prep-term-job.json"
        pid_file = self.bdir / "reader-pgid"
        sa.publish(str(job_path), json.dumps({"scope": "alpha", "req": {}, "opening": {}, "run_dir": str(self.root),
                                              "left": 30.0, "out": str(out_path)}))
        driver = """
import os, signal, subprocess, sys, time
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_packet as sp
def fake_gather(*_a, **_k):
    p = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(%r + ".tmp", "w") as fh:
        fh.write(str(p.pid))
    os.replace(%r + ".tmp", %r)
    try:
        while True:
            time.sleep(0.05)
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
sp.gather = fake_gather
sys.exit(sc._prepare_main(%r))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"),
       str(pid_file), str(pid_file), str(pid_file), str(job_path))
        p = subprocess.Popen([sys.executable, "-c", driver], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self._reap, p)
        p.stdin.write(b'{"go":30}\n')
        p.stdin.flush()
        self.assertTrue(wait_file(pid_file))
        reader_pgid = int(pid_file.read_text().strip())
        self._extra(reader_pgid)
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=15), 143, p.stderr.read().decode("utf-8", "replace"))
        self.assertFalse(sc.group_alive(reader_pgid))
        self.assertFalse(out_path.exists())

    def test_prepare_non_owner_error_stops_prep_child(self):
        # Findings 1 & 4: non-OwnerError inside _wait_prepare must stop prep child and mark writer failed before unwinding.
        self.prep_cfg_path.write_text(json.dumps({"hang": True, "packet": self.packet(), "bdir": str(self.bdir)}), encoding="utf-8")
        runner = """
import os, sys, time
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_supervisor as sup
orig_prep = sc.prepare_bounded
sc.prepare_bounded = lambda *a, **k: orig_prep(*a, argv=[sys.executable, %r], **k)
orig_wait = sc._wait_prepare
def boom_wait(*a, **k):
    end = time.monotonic() + 15.0
    while not os.path.exists(%r) and time.monotonic() < end:
        time.sleep(0.02)
    raise OSError(5, "injected EIO on prep stdout")
sc._wait_prepare = boom_wait
sys.exit(sup.serve("prep-eio", %r, "2026-12-23", os.getpid(), 30.0, shutdown_budget=2.0))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"),
       str(self.prep_script), str(self.bdir / "prep-started"), str(self.anchor))
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=os.path.dirname(str(self.root)))
        p = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.addCleanup(self._reap, p)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        tok, seq, op, receipt = p.stdout.readline().decode().split()
        self.assertEqual((seq, op), ("0", "claim"))
        rec = so.read_record("prep-eio", self.state)
        root = Path(sa.open_root(COUNCIL, mock.Mock(scratch_root=rec["scratch"]["root"], token=tok, register_scratch=lambda t: None)))
        p.stdin.write((json.dumps([tok, 1, "register_scratch", [], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        _, _, _, receipt = p.stdout.readline().decode().split()
        prep_job = root / "in-prep.json"
        prep_out = root / "out-prep.json"
        sa.publish(str(prep_job), json.dumps({"scope": "prep-eio", "req": {}, "opening": {}, "seconds": 20.0, "grace": 0.4}))
        p.stdin.write((json.dumps([tok, 2, "prepare", [str(prep_job), str(prep_out)], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertEqual(p.wait(timeout=15), 143, p.stderr.read().decode("utf-8", "replace"))
        final = so.read_record("prep-eio", self.state)
        self.assertEqual(final["phase"], "recovering")
        self.assertEqual(final["writers"]["prepare"]["state"], "failed")
        self.assertFalse(sc.group_alive(final["writers"]["prepare"]["pid"]))
        with so.open_lock("prep-eio", self.state):
            pass

        # Subcase B: KeyboardInterrupt inside _wait_prepare stops prep child and marks writer failed.
        for f in self.bdir.iterdir():
            f.unlink()
        def kbd_wait(*_a, **_k):
            self.assertTrue(wait_file(self.bdir / "prep-started"))
            raise KeyboardInterrupt()

        with self.write_prep_cfg({"hang": True, "packet": self.packet()}), \
                mock.patch.object(sc, "_wait_prepare", side_effect=kbd_wait):
            with self.assertRaises(KeyboardInterrupt):
                sc.prepare_bounded(self.claim, "alpha", {}, {}, str(self.root), time.monotonic() + 20.0,
                                   argv=self.prep_argv(), grace=0.3, shutdown_budget=1.5)
        w = self.claim.record["writers"]["prepare"]
        self.assertEqual(w["state"], "failed")
        self.assertFalse(sc.group_alive(w["pid"]))

    def test_malformed_ready_line_refuses_release_and_stops_promptly(self):
        # Findings 2 & 5: malformed line or invalid group alongside/after ready must never release or stall to deadline.
        bad_ready = self.top / "bad_ready.py"
        bad_ready.write_text(
            "import os, signal, sys, time\n"
            "signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))\n"
            "os.write(1, sys.argv[1].encode())\n"
            "while True: time.sleep(0.1)\n", encoding="utf-8")
        pkt = self.packet(("agy",))
        began = time.monotonic()
        out = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 20.0, cap_end=time.monotonic() + 30.0,
                          argv=[sys.executable, str(bad_ready), '{"ready": true, "group": 0}\n'], grace=0.5, shutdown_budget=2.0)
        elapsed = time.monotonic() - began
        self.assertLess(elapsed, 6.0)
        self.assertEqual((out["state"], out["results"][0]["state"]), ("done", "failed"))
        self.assertIn("malformed", out["results"][0]["why"])
        self.assertIsNone(self.claim.record["workers"]["1"]["pid"])

        # Subcase B: Arm.start() raises Refused on ready + trailing non-JSON instead of returning released=True.
        self.claim.close()
        self.claim = so.claim("bad-start", self.anchor, "2026-12-23", state=self.state,
                              scratch_parent=os.path.dirname(str(self.root)))
        sa.open_root(COUNCIL, self.claim)
        arm = sa.Arm(COUNCIL, self.claim, pkt, pkt["roster"]["entries"][0], time.monotonic() + 20.0,
                     argv=[sys.executable, str(bad_ready), '{"ready": true}\nnot-json\n'])
        with self.assertRaises(sc.Refused) as ctx:
            arm.start()
        self.assertIn("malformed", str(ctx.exception))
        self.assertFalse(arm.released)
        self.assertIsNone(self.claim.record["workers"]["1"]["pid"])

        # Subcase C: running arm emitting malformed JSON transitions to stopping promptly instead of stalling.
        bad_running = self.top / "bad_running.py"
        bad_running.write_text(
            "import os, signal, sys, time\n"
            "signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))\n"
            "os.write(1, b'{\"ready\": true}\\n')\n"
            "os.read(0, 4096)\n"
            "os.write(1, b'not-json\\n')\n"
            "while True: time.sleep(0.1)\n", encoding="utf-8")
        self.claim.close()
        self.claim = so.claim("bad-running", self.anchor, "2026-12-23", state=self.state,
                              scratch_parent=os.path.dirname(str(self.root)))
        sa.open_root(COUNCIL, self.claim)
        began = time.monotonic()
        out2 = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 20.0, cap_end=time.monotonic() + 30.0,
                           argv=[sys.executable, str(bad_running)], grace=0.5, shutdown_budget=2.0)
        self.assertLess(time.monotonic() - began, 6.0)
        self.assertEqual((out2["state"], out2["results"][0]["state"]), ("done", "failed"))
        self.assertIn("malformed", out2["results"][0]["why"])

    def test_same_tick_cancel_and_running_eof_reports_signal_reason(self):
        # Findings 3 & 6: cancellation coinciding with a running worker's stdout EOF reports signal, not halfway.
        pkt = self.packet(("agy",))
        flag = []
        real_consume = sa.Arm.consume

        def cancel_on_eof(arm_self):
            res = real_consume(arm_self)
            if arm_self.released and not arm_self.said:
                flag.append(True)
            return res

        with self.write_cfg({1: {"state": "ok"}}), mock.patch.object(sa.Arm, "consume", cancel_on_eof):
            out = sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 300.0, cap_end=time.monotonic() + 600.0,
                              cancelled=lambda: bool(flag), argv=self.arm_argv(), grace=0.5, shutdown_budget=2.0)
        self.assertEqual((out["state"], out["cancelled"]), ("stopped", True))
        self.assertEqual(out["results"][0]["state"], "stopped")
        self.assertEqual(out["results"][0]["why"], "stopped by signal")

    def test_codex_late_group_at_finish_until_and_kill_end_persists_uncertain(self):
        # Finding 7: apart() must run before left() at both finish_until and kill_end so newly published Codex groups
        # settle uncertain and preserve box/ instead of deleting box/ while the Codex process stays alive.
        for mode in ("finish_until", "kill_end"):
            with self.subTest(mode=mode):
                self.claim.close()
                self.claim = so.claim("codex-" + mode, self.anchor, "2026-12-23", state=self.state,
                                      scratch_parent=os.path.dirname(str(self.root)))
                root = Path(sa.open_root(COUNCIL, self.claim))
                for f in self.bdir.iterdir():
                    f.unlink()
                sleeper = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._extra(sleeper.pid)
                self.addCleanup(self._reap_simple, sleeper)
                pkt = self.packet(("codex",))
                reveal = [False]
                final_tick = [False]

                def fake_codex(_cid):
                    return ({sleeper.pid}, False) if reveal[0] else (set(), True)

                real_slay = sa.Arm.slay
                sup = sc.ArmSupervisor(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                                       argv=self.arm_argv(), grace=0.15, shutdown_budget=0.4)
                advance = sup._advance_slot

                def advance_at_boundary(st, now):
                    final_tick[0] = st.phase == "finishing" and now >= st.finish_until
                    return advance(st, now)

                def hooked_slay(arm_self):
                    real_slay(arm_self)
                    st = sup.slots.get(1)
                    now = time.monotonic()
                    if st is not None:
                        if mode == "finish_until" and final_tick[0]:
                            reveal[0] = True
                        elif mode == "kill_end" and st.phase == "killing" and st.kill_end is not None and now >= st.kill_end:
                            reveal[0] = True

                slot_cfg = {1: {"state": "failed", "why": "model failed"}} if mode == "finish_until" else {1: {"wait_file": "never"}}
                with self.write_cfg(slot_cfg), \
                        mock.patch.object(sa, "codex_groups", side_effect=fake_codex), \
                        mock.patch.object(sa.Arm, "slay", hooked_slay), \
                        mock.patch.object(sup, "_advance_slot", side_effect=advance_at_boundary), \
                        mock.patch.object(sa, "ENDED", 0.35):
                    if mode == "kill_end":
                        import threading

                        def trigger():
                            self.assertTrue(wait_file(self.bdir / "s1-go"))
                            sup.deadline = time.monotonic() - 0.01

                        th = threading.Thread(target=trigger, daemon=True)
                        th.start()
                        out = sup.run()
                        th.join(timeout=10)
                    else:
                        out = sup.run()
                self.assertTrue(reveal[0])
                self.assertEqual((out["state"], out["uncertain"]), ("uncertain", True), out)
                self.assertEqual(out["results"][0]["state"], "uncertain")
                w = self.claim.record["workers"]["1"]
                self.assertEqual(w["state"], "uncertain")
                if mode == "finish_until":
                    self.assertIn(sleeper.pid, w["detached_groups"])
                else:
                    # No late status read after kill_end: retain the Codex attempt's unknown-start mark.
                    self.assertIn("Codex", out["results"][0]["why"])
                self.assertTrue((root / "arms/1/box").exists())
                self.assertTrue(sc.group_alive(sleeper.pid))

    def _reap_simple(self, p):
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            p.wait(timeout=5)
        except subprocess.SubprocessError:
            pass

    def test_cleanup_child_does_not_delay_another_arms_cancellation(self):
        import threading
        flag, called = [], self.bdir / "cleanup-started"
        sup = sc.ArmSupervisor(COUNCIL, self.claim, self.packet(("agy", "agy")), time.monotonic() + 20,
                               cap_end=time.monotonic() + 25, cancelled=lambda: bool(flag), argv=self.arm_argv(),
                               grace=.2, shutdown_budget=1.5)

        def hang_cleanup(*_a, **_kw):
            touch(called)
            while not (self.bdir / "release-cleanup").exists():
                time.sleep(.02)

        def cancel():
            self.assertTrue(wait_file(called))
            flag.append(time.time())
            # Old synchronous cleanup cannot stop arm 2 until this fallback releases it.
            wait_file(self.bdir / "s2-sigterm", timeout=5)
            touch(self.bdir / "release-cleanup")

        with self.write_cfg({1: {}, 2: {"wait_file": "never"}}), \
                mock.patch.object(COUNCIL.fence, "drop_box", side_effect=hang_cleanup):
            thread = threading.Thread(target=cancel, daemon=True)
            thread.start()
            out = sup.run()
            thread.join(timeout=7)
        self.assertTrue(flag)
        stopped_at = float((self.bdir / "s2-sigterm").read_text().split()[1])
        self.assertLess(stopped_at - flag[0], 1.0)
        self.assertTrue(out["cancelled"])
        self.assertTrue(self.claim.record["debts"])
        self.assertIn(self.claim.record["writers"]["cleanup-1"]["state"], ("failed", "uncertain"))
        self.assertFalse(sc.group_alive(self.claim.record["workers"]["2"]["pid"]))

    def test_shutdown_reservation_refuses_a_cap_too_short_for_stops(self):
        now = time.monotonic()
        sup = sc.ArmSupervisor(COUNCIL, self.claim, self.packet(("agy",)), now + 2, cap_end=now + .5,
                               shutdown_budget=1, argv=self.arm_argv())
        self.assertLessEqual(sup.deadline, now)
        grace, kill = sup._stop_bounds(now)
        self.assertLessEqual(grace, kill)
        self.assertLessEqual(kill, sup.cap_end)
        out = sup.run()
        self.assertEqual(out["results"][0]["state"], "refused")
        self.assertEqual(self.claim.record["workers"], {})

    def test_reserved_root_held_ledger_bounds_both_callers_on_cap_term_and_eof(self):
        for entry in ("arms", "council"):
            for mode in ("cap", "term", "eof"):
                with self.subTest(entry=entry, mode=mode):
                    self._held_root(entry, mode)

    def _held_root(self, entry, mode):
        import threading
        claim = so.claim("root-%s-%s" % (entry, mode), self.anchor, "2026-12-23", state=self.state,
                         scratch_parent=os.path.dirname(str(self.root)))
        self.addCleanup(claim.close)
        self.assertEqual(claim.record["scratch"]["state"], "reserved")
        marker = self.bdir / ("root-%s-%s" % (entry, mode))
        ledger = Path(os.environ["COUNCIL_TMP"]) / (".council-runs-%d" % os.getuid())
        real_root = COUNCIL.fence_root
        done, unlocked, fired = threading.Event(), [], []
        rd, wr = os.pipe()
        def creating(*a, **kw):
            touch(marker)
            return real_root(*a, **kw)
        with ledger.open("r+b") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX)
            def trigger():
                if wait_file(marker, timeout=5):
                    fired.append(time.monotonic())
                    if mode == "term":
                        os.kill(os.getpid(), signal.SIGTERM)
                    elif mode == "eof":
                        os.close(wr)
                    # A broken implementation still exits the test; only this fallback releases its lock.
                    if not done.wait(4):
                        unlocked.append(True)
                        fcntl.flock(holder, fcntl.LOCK_UN)
            with sc.signal_latch() as cancelled, mock.patch.object(COUNCIL, "fence_root", side_effect=creating), \
                    mock.patch.object(sc, "prepare_bounded") as prep:
                th = threading.Thread(target=trigger, daemon=True)
                th.start()
                start = time.monotonic()
                try:
                    with self.assertRaises(sc.Refused):
                        if entry == "arms":
                            sc.run_arms(COUNCIL, claim, self.packet(()), start + 2, cap_end=start + 3,
                                        cancelled=cancelled, watch_fd=rd, shutdown_budget=.5)
                        else:
                            sc.run_council(COUNCIL, claim, "alpha", {}, {}, cap=4, cancelled=cancelled,
                                           watch_fd=rd, shutdown_budget=.5)
                    ended = time.monotonic()
                finally:
                    done.set()
                    th.join(timeout=6)
                    os.close(rd)
                    if mode != "eof" or not fired:
                        os.close(wr)
                prep.assert_not_called()
                self.assertFalse(th.is_alive())
                self.assertTrue(fired)
                self.assertFalse(unlocked, "initialization waited for the ledger holder to release")
                self.assertLess(ended - start, 3)
                if mode != "cap":
                    self.assertLess(ended - fired[0], 1)
                record = claim.record
                self.assertEqual(record["scratch"]["state"], "reserved")
                self.assertEqual(record["workers"], {})
                writer = record["writers"]["root"]
                self.assertIn(writer["state"], ("failed", "uncertain"))
                self.assertTrue(writer["pid"] and writer["pgid"])
                self.assertFalse(sc.group_alive(writer["pgid"]))
                self.assertFalse(Path(claim.scratch_root).exists())

    def test_reserved_root_success_confirms_identity_and_used_path_still_refuses(self):
        for entry in ("arms", "council"):
            for used in (False, True):
                with self.subTest(entry=entry, used=used):
                    claim = so.claim("root-%s-%s" % (entry, used), self.anchor, "2026-12-23", state=self.state,
                                     scratch_parent=os.path.dirname(str(self.root)))
                    self.addCleanup(claim.close)
                    if used:
                        ledger = Path(os.environ["COUNCIL_TMP"]) / (".council-runs-%d" % os.getuid())
                        with ledger.open("ab") as out:
                            out.write((claim.scratch_root + "\0").encode())
                    def run():
                        if entry == "arms":
                            return sc.run_arms(COUNCIL, claim, self.packet(()), time.monotonic() + 10,
                                               shutdown_budget=1)
                        return sc.run_council(COUNCIL, claim, "alpha", {}, {}, cap=20, shutdown_budget=1)
                    with mock.patch.object(sc, "prepare_bounded", return_value={
                            "state": "failed", "why": "fixture ends after root", "cancelled": False}):
                        if used:
                            with self.assertRaisesRegex(sc.Refused, "earlier council run"):
                                run()
                            self.assertFalse(Path(claim.scratch_root).exists())
                            self.assertEqual(claim.record["scratch"]["state"], "reserved")
                            self.assertEqual(claim.record["writers"]["root"]["state"], "failed")
                        else:
                            run()
                            info = os.lstat(claim.scratch_root)
                            scratch = claim.record["scratch"]
                            self.assertEqual((scratch["state"], scratch["dev"], scratch["ino"]),
                                             ("created", info.st_dev, info.st_ino))
                            self.assertEqual(claim.record["writers"]["root"]["state"], "done")

    def test_reserved_root_term_and_eof_through_the_real_supervisor(self):
        for mode in ("term", "eof"):
            with self.subTest(mode=mode):
                name = "root-serve-" + mode
                marker, out = self.bdir / name, self.top / (name + ".out")
                runner = """
import os, sys
sys.path[:0] = [%r, %r]
import common, scope_supervisor as sup
council = common.load_source("council", str(common.tool("council")))
original = council.fence_root
def root(*a, **k):
    open(%r, 'w').close()
    return original(*a, **k)
council.fence_root = root
sup._load_council_peer = lambda: council
sys.exit(sup.serve(%r, %r, "2026-12-23", os.getpid(), 30, shutdown_budget=.5))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta/hooks"), str(marker), name, str(self.anchor))
                env = dict(os.environ, AURORA_OWNER_STATE=str(self.state))
                p = subprocess.Popen([sys.executable, "-c", runner], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=env)
                self.addCleanup(self._reap, p)
                self.assertTrue(select.select([p.stdout], [], [], 15)[0])
                token, seq, op, receipt = p.stdout.readline().decode().split()
                self.assertEqual((seq, op), ("0", "claim"))
                self.assertEqual(so.read_record(name, self.state)["scratch"]["state"], "reserved")
                job = self.top / (name + ".json")
                sa.publish(str(job), json.dumps({"packet": self.packet(()), "seconds": 20}))
                ledger = Path(os.environ["COUNCIL_TMP"]) / (".council-runs-%d" % os.getuid())
                with ledger.open("r+b") as holder:
                    fcntl.flock(holder, fcntl.LOCK_EX)
                    p.stdin.write((json.dumps([token, 1, "run_arms", [str(job), str(out)], receipt]) + "\n").encode())
                    p.stdin.flush()
                    self.assertTrue(wait_file(marker))
                    started = time.monotonic()
                    if mode == "term":
                        p.send_signal(signal.SIGTERM)
                    else:
                        p.stdin.close()
                    self.assertEqual(p.wait(timeout=3), 143, p.stderr.read().decode())
                    self.assertLess(time.monotonic() - started, 2)
                    self.assertEqual(p.stdout.read(), b"")
                    self.assertFalse(out.exists())
                    record = so.read_record(name, self.state)
                    self.assertEqual(record["phase"], "recovering")
                    self.assertEqual(record["scratch"]["state"], "reserved")
                    self.assertEqual(record["workers"], {})
                    self.assertIn(record["writers"]["root"]["state"], ("failed", "uncertain"))
                    self.assertFalse(sc.group_alive(record["writers"]["root"]["pgid"]))
                    with so.open_lock(name, self.state):
                        pass

    def test_interrupted_root_creation_retains_the_reserved_path_and_writer(self):
        claim = so.claim("root-partial", self.anchor, "2026-12-23", state=self.state,
                         scratch_parent=os.path.dirname(str(self.root)))
        self.addCleanup(claim.close)
        marker, real_root = self.bdir / "root-partial", COUNCIL.fence_root
        def partially_made(*a, **kw):
            real_root(*a, **kw)
            touch(marker)
            time.sleep(30)
        with mock.patch.object(COUNCIL, "fence_root", side_effect=partially_made):
            with self.assertRaisesRegex(sc.Refused, "stopped during"):
                sc.run_arms(COUNCIL, claim, self.packet(()), time.monotonic() + 10, shutdown_budget=1,
                            cancelled=marker.exists)
        self.assertTrue(Path(claim.scratch_root).exists())
        record = claim.record
        self.assertEqual(record["scratch"]["state"], "reserved")
        self.assertTrue(record["writers"]["root"]["pid"])
        self.assertIn(record["writers"]["root"]["state"], ("failed", "uncertain"))
        with self.assertRaises(so.OwnerError):
            claim.retire(claim.token)

    def test_expired_cleanup_window_retains_its_box_debt(self):
        called = self.bdir / "cleanup-expiry"
        def blocked(*_a, **_k):
            touch(called)
            time.sleep(30)
        with self.write_cfg({1: {}}), mock.patch.object(COUNCIL.fence, "drop_box", side_effect=blocked):
            start = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("agy",)), start + 10, cap_end=start + 15,
                              argv=self.arm_argv(), grace=.1, shutdown_budget=.7)
        self.assertTrue(called.exists())
        self.assertLess(time.monotonic() - start, 4)
        self.assertEqual(out["results"][0]["state"], "ok")
        writer = self.claim.record["writers"]["cleanup-1"]
        self.assertIn(writer["state"], ("failed", "uncertain"))
        self.assertTrue(writer["pid"] and writer["pgid"])
        self.assertTrue(self.claim.record["debts"])
        self.assertTrue((self.root / "arms/1/box").exists())
        with self.assertRaises(so.OwnerError):
            self.claim.retire(self.claim.token)

    def test_cleanup_inspection_errors_retain_original_and_closed_debt(self):
        import errno
        scan = os.scandir
        for problem in (None, errno.EACCES, errno.EIO):
            for renamed in (False, True):
                with self.subTest(problem=problem, renamed=renamed):
                    claim = so.claim("cleanup-%s-%s" % (problem, renamed), self.anchor, "2026-12-23", state=self.state,
                                     scratch_parent=os.path.dirname(str(self.root)))
                    self.addCleanup(claim.close)
                    sa.open_root(COUNCIL, claim)
                    arm_dir = os.path.join(claim.scratch_root, "arms", "1")
                    box, marker = os.path.join(arm_dir, "box"), self.bdir / ("removed-%s-%s" % (problem, renamed))
                    def drop(path, **_kw):
                        if renamed:
                            os.rename(path, path + ".closed-test")
                        else:
                            os.rmdir(path)
                        marker.touch()
                    def inspect(path):
                        if problem is not None and os.fspath(path) == arm_dir and marker.exists():
                            raise OSError(problem, "unreadable cleanup directory")
                        return scan(path)
                    with self.write_cfg({1: {}}), mock.patch.object(COUNCIL.fence, "drop_box", side_effect=drop), \
                            mock.patch.object(sc.os, "scandir", side_effect=inspect):
                        out = sc.run_arms(COUNCIL, claim, self.packet(("agy",)), time.monotonic() + 20,
                                          argv=self.arm_argv(), grace=.1, shutdown_budget=2)
                    self.assertEqual(out["results"][0]["state"], "ok")
                    self.assertTrue(marker.exists())
                    debts = claim.record["debts"]
                    writer = claim.record["writers"]["cleanup-1"]
                    self.assertEqual(writer["state"], "done" if problem is None and not renamed else "failed")
                    if problem is not None or renamed:
                        self.assertIn(box, [d["path"] for d in debts])
                    else:
                        self.assertEqual(debts, [])
                    if problem is None and renamed:
                        self.assertIn(box + ".closed-test", [d["path"] for d in debts])
                    if problem is not None:
                        self.assertEqual(writer["detail"], box)  # recovery still has the original cleanup path

    def test_stalled_birth_probes_exhaust_one_shared_shutdown_window(self):
        import threading
        mark = self.bdir / "stall-status"
        births = so.read_birth
        child_pid = []
        sup = sc.ArmSupervisor(COUNCIL, self.claim, self.packet(("agy",)), time.monotonic() + 20,
                               cap_end=time.monotonic() + 25, argv=self.arm_argv(), grace=.2, shutdown_budget=.8)

        def stalled(pid):
            if mark.exists() and child_pid and pid == child_pid[0]:
                time.sleep(30)
            return births(pid)

        def trigger():
            self.assertTrue(wait_file(self.bdir / "s1-acked"))
            child_pid.append(int((self.bdir / "s1-child.pid").read_text()))
            self._extra(child_pid[0])
            touch(mark)
            sup.deadline = time.monotonic() - .01

        with self.write_cfg({1: {"spawn_child": True, "child_ignore_term": True, "keep_child_on_exit": True,
                                 "wait_file": "never"}}), mock.patch.object(so, "read_birth", side_effect=stalled):
            thread = threading.Thread(target=trigger, daemon=True)
            thread.start()
            out = sup.run()
            finished = time.monotonic()
            thread.join(timeout=5)
        self.assertLess(finished - sup.deadline, 2.0)
        self.assertTrue(out["uncertain"])
        worker = self.claim.record["workers"]["1"]
        self.assertEqual(worker["state"], "uncertain")
        self.assertIn(child_pid[0], worker["detached_groups"])
        self.assertTrue(self.claim.record["debts"])

    def test_prepare_journals_reader_before_release_and_retains_an_unread_end(self):
        import threading
        ready, waited = self.bdir / "reader-ready", self.bdir / "reader-waited"
        reader = self.top / "reader.py"
        reader.write_text("#!%s\nimport os,time\nopen(%r,'w').write(str(os.getpid()))\ntime.sleep(60)\n" % (
            sys.executable, str(ready)), encoding="utf-8")
        reader.chmod(0o700)
        runner = self.top / "reader-prep.py"
        runner.write_text("""
import sys, types
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_packet as sp
wait = sp.subprocess.Popen.wait
def waited(p, *a, **k):
    open(%r, 'w').write(str(p.pid))
    return wait(p, *a, **k)
sp.subprocess.Popen.wait = waited
sp.gather = lambda *_a, **_k: sp.read(types.SimpleNamespace(peer=lambda _t: %r), 'alpha', 'reader', [], (0,), %r,
                                     lambda _n: 30)
sys.exit(sc._prepare_main(sys.argv[1]))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta/hooks"), str(waited), str(reader), str(self.root)), encoding="utf-8")
        flag, identities = [], []
        real_group_alive = sc.group_alive

        def unread(pid, *a):
            return True if identities and pid == identities[0] else real_group_alive(pid, *a)

        def trigger():
            self.assertTrue(wait_file(ready))
            pid = int(ready.read_text())
            identities.append(pid)
            self._extra(pid)
            recorded = [w for k, w in self.claim.record["writers"].items() if k.startswith("prepare-reader-")]
            self.assertEqual([(w["pid"], w["pgid"]) for w in recorded], [(pid, pid)])
            flag.append(True)

        with mock.patch.object(sc, "group_alive", side_effect=unread):
            thread = threading.Thread(target=trigger, daemon=True)
            thread.start()
            out = sc.prepare_bounded(self.claim, "alpha", {}, {}, str(self.root), time.monotonic() + 20,
                                     cancelled=lambda: bool(flag), argv=[sys.executable, str(runner)],
                                     grace=.3, shutdown_budget=1)
            thread.join(timeout=5)
        self.assertTrue(waited.exists())
        self.assertEqual((out["state"], out["cancelled"]), ("uncertain", True))
        writers = self.claim.record["writers"]
        self.assertEqual(writers["prepare"]["state"], "uncertain")
        self.assertEqual(writers["prepare-reader-0"]["state"], "uncertain")
        self.assertEqual(writers["prepare-reader-0"]["pid"], identities[0])
        with self.assertRaises(so.OwnerError):
            self.claim.record_worker_intent(self.claim.token, 1)

    def test_emergency_kill_all_waits_for_starting_codex_and_kills_it(self):
        # Finding 8: _emergency_kill_all must keep polling while apart() reports more=True and kill the Codex group once published.
        sleeper = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._extra(sleeper.pid)
        self.addCleanup(self._reap_simple, sleeper)
        pkt = self.packet(("codex", "agy"))
        err_at = []

        def fake_codex(_cid):
            if err_at and time.monotonic() - err_at[0] >= 0.25:
                return ({sleeper.pid}, False)
            return (set(), True)

        real_reg = self.claim.register_worker

        def boom_on_slot2(tok, slot, pid, **kw):
            if str(slot) == "2":
                self.assertTrue(wait_file(self.bdir / "s1-go"))
                err_at.append(time.monotonic())
                raise so.PersistError("disk full")
            return real_reg(tok, slot, pid, **kw)

        # Slot 2 is ready only once slot 1 has gone: its failing registration holds the loop that would let slot 1 go.
        with self.write_cfg({1: {"wait_file": "never"}, 2: {"ready_file": "s1-go", "wait_file": "never"}}), \
                mock.patch.object(sa, "codex_groups", side_effect=fake_codex), \
                mock.patch.object(self.claim, "register_worker", side_effect=boom_on_slot2):
            with self.assertRaises(so.PersistError):
                sc.run_arms(COUNCIL, self.claim, pkt, time.monotonic() + 30.0, cap_end=time.monotonic() + 45.0,
                            argv=self.arm_argv(), grace=0.5, shutdown_budget=2.0)
        self.assertTrue(err_at)
        self.assertFalse(sc.group_alive(sleeper.pid))

    def _recorded_codex(self):
        """A stand-in Codex and its wrapper, live and named in harness's own record, that the worker never told of."""
        wrapper = subprocess.Popen([sys.executable, "-c", "import subprocess\nc = subprocess.Popen(['/bin/sleep', '60'], "
                                    "start_new_session=True)\nprint(c.pid, flush=True)\nc.wait()"],
                                   stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(self._reap, wrapper)
        pid = int(wrapper.stdout.readline())
        self._extra(pid)
        import threading
        threading.Thread(target=wrapper.wait, daemon=True).start()   # reaped as init would: a zombie wrapper reads as a live one
        adapter = sa.codex_adapter()
        runs = Path(adapter._runs_dir())
        self.assertIn(T, runs.resolve().parents)
        runs.mkdir(parents=True, exist_ok=True)
        rec = runs / ("codex-s6-%d.json" % pid)
        rec.write_text(json.dumps({"mode": "research", "council": "%s:arms" % self.root.name, "pid": pid,
                                   "wrapper": wrapper.pid, "proc_start": adapter._pstart(pid)}), encoding="utf-8")
        self.addCleanup(lambda: rec.exists() and rec.unlink())
        return pid, wrapper

    def test_a_live_codex_in_harness_record_is_named_and_ended(self):
        # The real codex_groups and a record on disk: its read takes longer than PROBE_SLICE.
        pid, wrapper = self._recorded_codex()
        with self.write_cfg({1: {"wait_file": "never"}}):
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("codex",)), now + 3, cap_end=now + 17, argv=self.arm_argv(),
                              grace=1.5)
        self.assertEqual((out["state"], out["results"][0]["state"]), ("done", "stopped"), out)
        self.assertEqual(set(self.claim.record["workers"]["1"]["detached_groups"]), {pid, wrapper.pid})
        self.assertFalse(sc.group_alive(pid))

    def test_a_failed_codex_arm_costs_itself_alone(self):
        with self.write_cfg({1: {}, 2: {"state": "failed", "why": "model failed"}}):
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("agy", "codex")), now + 30, cap_end=now + 60, argv=self.arm_argv())
        self.assertEqual((out["state"], out["uncertain"]), ("done", False), out)
        self.assertEqual([(r["state"], r["why"]) for r in out["results"]], [("ok", None), ("failed", "model failed")])

    def test_a_blank_and_a_slow_birth_cost_no_healthy_arm(self):
        asked, named = self.bdir / "asked", self.bdir / "s1-child.pid"

        def birth(pid):   # a loaded Mac's ps, for the worker's group alone: blank once, then slower than PROBE_SLICE
            if named.exists() and named.read_text() == str(pid):
                if not asked.exists():
                    touch(asked)
                    return None
                time.sleep(sc.PROBE_SLICE * 4)
            return READ_BIRTH(pid)

        with self.write_cfg({1: {"spawn_child": True}, 2: {}}), mock.patch.object(so, "read_birth", side_effect=birth):
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("agy", "agy")), now + 30, cap_end=now + 60, argv=self.arm_argv())
        self.assertTrue(asked.exists())
        self.assertTrue((self.bdir / "s1-acked").exists())
        self.assertEqual([r["state"] for r in out["results"]], ["ok", "ok"], out)

    def test_a_refused_cleanup_fork_keeps_its_debt_and_the_other_arms(self):
        real = sc._Call

        def refuse(fn):
            if "drop_box" in fn.__code__.co_names:
                raise BlockingIOError(11, "Resource temporarily unavailable")
            return real(fn)
        refuse.orphans = real.orphans

        with self.write_cfg({1: {}, 2: {"wait_file": "s1-done"}}), mock.patch.object(sc, "_Call", refuse):
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("agy", "agy")), now + 30, cap_end=now + 60, argv=self.arm_argv())
        self.assertEqual([r["state"] for r in out["results"]], ["ok", "ok"], out)
        self.assertEqual({self.claim.record["writers"]["cleanup-%d" % n]["state"] for n in (1, 2)}, {"failed"})
        self.assertEqual({d["parent"] for d in self.claim.record["debts"]}, {str(self.root / "arms" / n) for n in "12"})

    def test_a_reader_whose_gate_is_gone_is_its_own_gap(self):
        def gone(p):
            p.kill()
            sp.ended(p, 5)   # not reaped, but its end of the pipe is closed

        ev = mock.Mock(peer=lambda _tool: "/bin/echo")
        with mock.patch.object(sp, "READER_WATCH", gone):
            self.assertEqual(sp.read(ev, "alpha", "echo", [], (0,), str(self.top), lambda n: 10), (None, "echo did not start"))
        with mock.patch.object(sp, "READER_WATCH", lambda p: None):
            self.assertEqual(sp.read(ev, "alpha", "echo", ["hi"], (0,), str(self.top), lambda n: 10), ("hi --scope alpha\n", None))

    def test_a_prepare_request_on_a_fresh_claim_makes_the_root(self):
        import scope_supervisor as sup
        self.claim.close()
        self.claim = so.claim("fresh", self.anchor, "2026-12-23", state=self.state, scratch_parent=os.environ["COUNCIL_TMP"])
        job, out = self.top / "prep-in.json", self.top / "prep-out.json"
        sa.publish(str(job), json.dumps({"scope": "fresh", "req": {}, "opening": {}, "seconds": 20}))
        seen = []

        def prepared(claim, *_a, **_kw):
            seen.append((claim.record["scratch"]["state"], os.path.isdir(claim.scratch_root)))
            return {"state": "failed", "cancelled": False, "why": "stand-in", "packet": None}

        ctx = {"claim": self.claim, "deadline": time.monotonic() + 60, "cancelled": lambda: False, "watch_fd": None,
               "shutdowns": [], "shutdown_budget": 2.0}
        self.assertEqual(self.claim.record["scratch"]["state"], "reserved")
        with mock.patch.object(sc, "prepare_bounded", prepared), mock.patch.object(sup, "_load_council_peer", lambda: COUNCIL):
            sup._dispatch_lifecycle("prepare", [str(job), str(out)], ctx, None)
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0][1])
        self.assertNotEqual(seen[0][0], "reserved")
        self.assertEqual(self.claim.record["writers"]["root"]["state"], "done")

    def _slow(self, real, secs=.25):
        """REAL as a loaded Mac's ps gives it: right, and slower than PROBE_SLICE."""
        def slow(*a):
            time.sleep(secs)
            return real(*a)
        return slow

    def test_slow_status_reads_still_end_a_live_codex(self):
        pid, wrapper = self._recorded_codex()
        with self.write_cfg({1: {"wait_file": "never"}}), mock.patch.object(so, "read_birth", self._slow(READ_BIRTH)):
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("codex",)), now + 3, cap_end=now + 17, argv=self.arm_argv(),
                              grace=1.5)
        self.assertEqual((out["state"], out["results"][0]["state"]), ("done", "stopped"), out)
        self.assertEqual(set(self.claim.record["workers"]["1"]["detached_groups"]), {pid, wrapper.pid})
        self.assertFalse(sc.group_alive(pid))

    def test_slow_status_reads_cost_neither_the_root_nor_a_cleanup(self):
        self.claim.close()
        self.claim = so.claim("slow", self.anchor, "2026-12-23", state=self.state, scratch_parent=os.environ["COUNCIL_TMP"])
        with self.write_cfg({1: {}}), mock.patch.object(sc, "group_alive", self._slow(sc.group_alive)), \
                mock.patch.object(so, "read_birth", self._slow(READ_BIRTH)):
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("agy",)), now + 30, cap_end=now + 60, argv=self.arm_argv())
        self.assertEqual((out["state"], out["results"][0]["state"]), ("done", "ok"), out)
        writers = self.claim.record["writers"]
        self.assertEqual((writers["root"]["state"], writers["cleanup-1"]["state"]), ("done", "done"))
        self.assertIsNotNone(writers["root"]["birth"])
        self.assertEqual(self.claim.record["debts"], [])

    def test_a_workers_blank_birth_is_asked_again_and_recorded(self):
        asked = self.bdir / "asked"

        def birth(pid):
            if not asked.exists():   # the first ask is the worker's own, at its launch
                touch(asked)
                return None
            return READ_BIRTH(pid)

        with self.write_cfg({1: {"wait_file": "go-end"}}), mock.patch.object(so, "read_birth", birth):
            import threading
            seen = []

            def look():
                end = time.monotonic() + 15
                while time.monotonic() < end and not seen:
                    w = self.claim.record["workers"].get("1") or {}
                    if w.get("birth"):
                        seen.append(w["birth"] == READ_BIRTH(w["pid"]))
                    time.sleep(.02)
                touch(self.bdir / "go-end")

            th = threading.Thread(target=look, daemon=True)
            th.start()
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("agy",)), now + 30, cap_end=now + 60, argv=self.arm_argv())
            th.join(timeout=20)
        self.assertEqual((seen, out["results"][0]["state"]), ([True], "ok"), out)

    def test_a_status_child_closes_what_is_open_never_a_whole_range(self):
        with mock.patch.object(os, "closerange", side_effect=AssertionError("one close a number")):
            self.assertEqual(sc.Reads()("k", lambda: sorted(int(n) for n in os.listdir("/dev/fd"))[:4], time.monotonic() + 5, None),
                             [0, 1, 2, 3])

    def test_a_cleanup_child_dead_before_its_gate_costs_its_own_step(self):
        real = sc.register_observed

        def killing(claim, method, *args, **kw):
            real(claim, method, *args, **kw)
            if str(args[0]).startswith("cleanup-"):
                os.kill(args[1], signal.SIGKILL)
                sp.ended(mock.Mock(pid=args[1]), 5)

        with self.write_cfg({1: {}, 2: {"wait_file": "s1-done"}}), mock.patch.object(sc, "register_observed", killing):
            now = time.monotonic()
            out = sc.run_arms(COUNCIL, self.claim, self.packet(("agy", "agy")), now + 30, cap_end=now + 60, argv=self.arm_argv())
        self.assertEqual([r["state"] for r in out["results"]], ["ok", "ok"], out)
        self.assertEqual(self.claim.record["writers"]["cleanup-1"]["state"], "failed")

    def test_a_peers_print_and_leftover_child_do_not_hold_up_preparation(self):
        runner, left = self.top / "noisy-prep.py", self.bdir / "left.pid"
        runner.write_text("""
import subprocess, sys
sys.path[:0] = [%r, %r]
import scope_council as sc, scope_packet as sp
def prepare(*_a, **_k):
    print("x" * 9000, end="", flush=True)
    p = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True)
    open(%r, "w").write(str(p.pid))
    return {"stub": 1}
sp.prepare = prepare
sys.exit(sc._prepare_main(sys.argv[1], sc._own_pipes()))
""" % (str(MODULE / "lib"), str(MODULE.parent / "regatta/hooks"), str(left)), encoding="utf-8")
        now = time.monotonic()
        out = sc.prepare_bounded(self.claim, "alpha", {}, {}, str(self.root), now + 20, argv=[sys.executable, str(runner)])
        self._extra(int(left.read_text()))
        self.assertEqual((out["state"], out["packet"]), ("ok", {"stub": 1}), out)
        self.assertLess(time.monotonic() - now, 15)


if __name__ == "__main__":
    unittest.main(verbosity=2, warnings="ignore")

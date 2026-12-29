#!/usr/bin/env python3
"""Row-first bounded hosts sampling and no-stacking sweep locks (node-sweep-starved):
1. `_sweep()` runs `sample_soon(refresh=True, wait=...)` first (after retirement check, before store fetches,
   canaries, claims, or audit), on both claiming and writes-only hosts — so a slow or failing sweep still
   leaves a fresh hosts row.
2. Retired hosts, torn retirement registers, and DarkWake skip the row-first sample.
3. Post-claim `sample_soon(ignore_gap=True)` fires only when `_sweep()` actually claimed work.
4. `sample_soon(refresh=True, wait=N)` bounds the foreground sampler and kills its whole process group
   (including grandchildren ignoring SIGTERM) on timeout, logging `hosts-sample-timeout`.
5. `cmd_sweep` takes a non-blocking flock (`sweep.lock`) so an overlapping sweep skips immediately without
   running `_sweep` or detached upkeep, and `close_fds=True` ensures detached children never pin `sweep.lock`.
6. `rotation put --no-wait` and `drain copy --no-wait` skip immediately when their locks are held.

Run by test_queue.sh. Scratch dirs and stand-ins only; no network, no real launchd/systemd."""
import argparse
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
DQ = HERE.parent / "bin" / "dispatch-queue"
DROP = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
        "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
        "CODEX_SESSION_ID", "CODEX_THREAD_ID", "CODEX_CI",
        "AGY_SESSION_ID", "AGY_CLI", "GEMINI_SESSION_ID", "GEMINI_CLI",
        "WEEKLY_RUN", "XPC_SERVICE_NAME", "DISPATCH_QUEUE_SAMPLE_WAIT")


def _pid_ended(pid):
    """True when PID is gone or a zombie (reparented orphans in a PID namespace stay Z until container exit)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    proc_stat = Path("/proc/%d/stat" % pid)
    if proc_stat.is_file():
        try:
            text = proc_stat.read_text()
            rp = text.rfind(")")
            if rp > 0 and text[rp + 2:rp + 3] == "Z":
                return True
        except OSError:
            return True
    try:
        r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=5)
        return r.returncode != 0 or not r.stdout.strip() or r.stdout.strip().startswith("Z")
    except (OSError, subprocess.SubprocessError):
        return False


def load_dq(name):
    for modname in ("common", "find_core", "core_path"):
        sys.modules.pop(modname, None)
    ld = importlib.machinery.SourceFileLoader(name, str(DQ))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(mod)
    return mod


class SweepStarvedTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.userdir = self.root / "userdir"
        self.cfg = self.root / "config"
        self.userdir.mkdir()
        (self.cfg / "wharf-runs").mkdir(parents=True)
        (self.cfg / "regatta").mkdir(parents=True)
        self.queue_git = self.root / "queue.git"
        git_env = dict(os.environ, GIT_CONFIG_GLOBAL=str(self.root / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (self.root / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        subprocess.run(["git", "init", "-q", "--bare", str(self.queue_git)], env=git_env, check=True)
        (self.cfg / "wharf-runs" / "queue-repo").write_text(str(self.queue_git) + "\n")
        (self.cfg / "wharf-runs" / "host").write_text("node1\n")
        self._env_saved = dict(os.environ)
        for k in list(os.environ):
            if k in DROP or k.startswith("DISPATCH_"):
                os.environ.pop(k, None)
        os.environ.update({
            "HOME": str(self.userdir),
            "REGATTA_CONFIG": str(self.cfg),
            "DISPATCH_HOST": "node1",
            "GIT_CONFIG_GLOBAL": str(self.root / "gitconfig"),
            "GIT_CONFIG_NOSYSTEM": "1",
        })
        self.q = load_dq("dq_sweep_starved_%d" % id(self))
        self.ctx = argparse.Namespace(host="node1", cap=3, launchctl="/bin/true",
                                      prefix="org.example.claude", jobbin="/bin/true", rch="", event_at=None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env_saved)
        self._tmp.cleanup()

    def _base_patches(self, order, claim_out=(), writes_only=False, dark=False, retired=None, retire_err=None):
        """Build a contextlib.ExitStack mocking heavy sweep helpers while recording call order."""
        q = self.q
        stack = contextlib.ExitStack()
        stack.enter_context(patch.object(q, "rc_mod", return_value=argparse.Namespace(
            refresh_soon=lambda: None, builder_refresh=lambda: None)))
        if retire_err is not None:
            stack.enter_context(patch.object(q, "retirement_view", side_effect=retire_err))
        else:
            stack.enter_context(patch.object(q, "retirement_view", return_value=retired or {}))
        stack.enter_context(patch.object(q, "reconcile_retired_scopes", lambda r: None))
        stack.enter_context(patch.object(q, "sweep_stop_retired_runs", lambda h: None))
        stack.enter_context(patch.object(q, "dark_wake", lambda: dark))
        stack.enter_context(patch.object(q, "claims_here", lambda: not writes_only))
        stack.enter_context(patch.object(q, "kick_hold", lambda ctx, h: None))
        stack.enter_context(patch.object(q, "drain_land", lambda *a: []))
        stack.enter_context(patch.object(q, "migrate_local", lambda *a: []))
        stack.enter_context(patch.object(q, "close_cards", lambda ctx, h: order.append("close_cards")))
        stack.enter_context(patch.object(q, "sweep_canaries", lambda ctx, h: order.append("sweep_canaries")))
        stack.enter_context(patch.object(q, "answers_sweep", lambda h, t: order.append("answers_sweep")))
        stack.enter_context(patch.object(q, "kicks_mid_pass", lambda ctx, h: False))
        stack.enter_context(patch.object(q, "audit_pass", lambda h, t: False))
        stack.enter_context(patch.object(q, "poll_tend", lambda ctx, **k: order.append("poll_tend")))

        def rec_sample(refresh=False, wait=0, ignore_gap=False):
            order.append(("sample", refresh, wait > 0, ignore_gap))
            return None

        def rec_claim(ctx):
            order.append("claim")
            return list(claim_out)

        stack.enter_context(patch.object(q, "sample_soon", rec_sample))
        stack.enter_context(patch.object(q, "claim", rec_claim))
        return stack

    def test_row_first_before_stores_and_no_second_sample_when_idle(self):
        order = []
        with self._base_patches(order) as stack:
            def rec_stores(reg=None):
                order.append("stores")
                return []
            stack.enter_context(patch.object(self.q, "stores", rec_stores))
            with contextlib.redirect_stdout(io.StringIO()):
                rc = self.q._sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(rc, 0)
        sample_calls = [x for x in order if isinstance(x, tuple) and x[0] == "sample"]
        self.assertEqual(sample_calls, [("sample", True, True, False)])
        self.assertLess(order.index(("sample", True, True, False)), order.index("stores"))
        self.assertLess(order.index(("sample", True, True, False)), order.index("claim"))

    def test_the_memory_alarm_is_asked_each_sweep_and_never_stops_one(self):
        order = []
        with self._base_patches(order) as stack:
            stack.enter_context(patch.object(self.q, "stores", lambda reg=None: []))

            def boom(h, t):
                order.append(("memory", h))
                raise RuntimeError("the alarm broke")
            stack.enter_context(patch.object(self.q, "memory_alarm", boom))
            with contextlib.redirect_stdout(io.StringIO()):
                rc = self.q._sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(rc, 0)
        self.assertLess(order.index(("memory", "node1")), order.index("claim"))

    def test_row_first_runs_even_if_stores_fails(self):
        order = []
        with self._base_patches(order) as stack:
            def boom(reg=None):
                order.append("stores-boom")
                raise RuntimeError("slow store crashed")
            stack.enter_context(patch.object(self.q, "stores", boom))
            with self.assertRaises(RuntimeError):
                self.q._sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(order, [("sample", True, True, False), "sweep_canaries", "stores-boom"])

    def test_row_first_on_writes_only_host(self):
        order = []
        with self._base_patches(order, writes_only=True) as stack:
            def rec_stores(reg=None):
                order.append("stores")
                return []
            stack.enter_context(patch.object(self.q, "stores", rec_stores))
            rc = self.q._sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(rc, 0)
        self.assertEqual(order[0], ("sample", True, True, False))
        self.assertEqual([x for x in order if isinstance(x, tuple) and x[0] == "sample"],
                         [("sample", True, True, False)])

    def test_post_claim_sample_fires_when_work_claimed(self):
        order = []
        with self._base_patches(order, claim_out=[("fleet:r--t", "lbl", "/tmp/l")]) as stack:
            stack.enter_context(patch.object(self.q, "stores", lambda reg=None: []))
            with contextlib.redirect_stdout(io.StringIO()):
                rc = self.q._sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(rc, 0)
        sample_calls = [x for x in order if isinstance(x, tuple) and x[0] == "sample"]
        self.assertEqual(sample_calls, [("sample", True, True, False), ("sample", False, False, True)])
        self.assertLess(order.index("claim"), order.index(("sample", False, False, True)))

    def test_retired_and_dark_wake_skip_row_first_sample(self):
        for label, kw in (
            ("retired", {"retired": {"node1": {"retired": True, "why": "gone"}}}),
            ("dark_wake", {"dark": True}),
        ):
            order = []
            with self._base_patches(order, **kw) as stack:
                stack.enter_context(patch.object(self.q, "stores", lambda reg=None: []))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.q._sweep(argparse.Namespace(), self.ctx)
            sample_calls = [x for x in order if isinstance(x, tuple) and x[0] == "sample"]
            self.assertEqual(sample_calls, [], label)

    def test_torn_retirement_register_still_samples_row_first(self):
        # the register is on the fleet ref, the row on the hosts ref: a torn register never stops the row
        order = []
        with self._base_patches(order, retire_err=self.q.Torn("bad register")) as stack:
            stack.enter_context(patch.object(self.q, "stores", lambda reg=None: []))
            with contextlib.redirect_stdout(io.StringIO()):
                self.q._sweep(argparse.Namespace(), self.ctx)
        sample_calls = [x for x in order if isinstance(x, tuple) and x[0] == "sample"]
        self.assertTrue(sample_calls, "a torn retirement register still writes the row first")

    def test_sample_soon_wait_kills_overrun_process_group(self):
        # Stand-in hosts script that ignores SIGTERM, spawns a grandchild that also ignores SIGTERM,
        # writes the grandchild PID, and sleeps far past our 1s bound.
        child_file = self.root / "grandchild.pid"
        stub = self.root / "stub-hosts"
        stub.write_text(
            "import signal, subprocess, sys, time\n"
            "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "p = subprocess.Popen([sys.executable, '-c', "
            "\"import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)\"])\n"
            "with open(%r, 'w') as fh:\n"
            "    fh.write(str(p.pid))\n"
            "    fh.flush()\n"
            "time.sleep(60)\n" % str(child_file)
        )
        t0 = time.monotonic()
        with patch.object(self.q, "HERE", self.root / "fake" / "bin"), \
             patch.object(self.q.common, "tool", return_value=str(stub)):
            res = self.q.sample_soon(refresh=True, wait=10)   # room for a loaded runner's python start
        elapsed = time.monotonic() - t0
        self.assertIsNone(res)
        self.assertLess(elapsed, 30.0, "bounded wait must finish well before the stub's 60 s")
        self.assertTrue(child_file.is_file(), "stub sampler should have started its grandchild")
        gpid = int(child_file.read_text().strip())
        # Give the kernel a moment to terminate after SIGKILL (reaped or zombie in a PID namespace).
        dead = False
        for _ in range(30):
            if _pid_ended(gpid):
                dead = True
                break
            time.sleep(0.1)
        self.assertTrue(dead, "grandchild pid %d survived sample_soon timeout killpg" % gpid)
        qlog = self.q.logdir() / "queue.jsonl"
        events = [json.loads(ln) for ln in qlog.read_text().splitlines() if ln.strip()]
        self.assertTrue(any(e.get("event") == "hosts-sample-timeout" for e in events), events)

    def test_cmd_sweep_lock_prevents_stacking_and_detached_child_does_not_hold_lock(self):
        lock_path = self.q.qdir() / "sweep.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        ran = []
        upkeep = []

        # Hold sweep.lock from a separate process (same-process flock is per-open-file-description on Unix).
        ready = self.root / "lock.ready"
        release = self.root / "lock.release"
        holder = subprocess.Popen([
            sys.executable, "-c",
            "import fcntl, os, sys, time\n"
            "f = open(sys.argv[1], 'a'); fcntl.flock(f, fcntl.LOCK_EX)\n"
            "open(sys.argv[2], 'w').close()\n"
            "end = time.monotonic() + 30\n"
            "while not os.path.exists(sys.argv[3]) and time.monotonic() < end: time.sleep(0.05)\n",
            str(lock_path), str(ready), str(release),
        ], stdin=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if ready.exists():
                    break
                time.sleep(0.05)
            self.assertTrue(ready.exists(), "lock holder did not acquire sweep.lock")
            buf = io.StringIO()
            with patch.object(self.q, "_sweep", lambda a, c, **k: ran.append(1) or 0), \
                 patch.object(self.q, "primary_ff_soon", lambda: upkeep.append("ff")), \
                 patch.object(self.q, "words_tend", lambda: upkeep.append("words")), \
                 patch.object(self.q, "rotation_tend", lambda: upkeep.append("rot")), \
                 patch.object(self.q, "unpushed_tend", lambda: upkeep.append("unpushed")), \
                 patch.object(self.q, "drain_tend", lambda: upkeep.append("drain")), \
                 patch.object(self.q, "scratch_tend", lambda: upkeep.append("scratch")), \
                 contextlib.redirect_stdout(buf):
                rc = self.q.cmd_sweep(argparse.Namespace(), self.ctx)
            self.assertEqual(rc, 0)
            self.assertIn("another sweep is still running; skipped", buf.getvalue())
            self.assertEqual(ran, [])
            self.assertEqual(upkeep, [])
        finally:
            release.write_text("")
            holder.wait(timeout=10)

        # Once released, cmd_sweep runs, spawns a detached child via primary_ff_soon, and immediately frees sweep.lock.
        sleeper = self.root / "sleeper.sh"
        sleeper.write_text("#!/bin/sh\nsleep 30\n")
        sleeper.chmod(0o755)
        child_pids = []
        real_popen = self.q.subprocess.Popen

        def spy_popen(*a, **kw):
            p = real_popen(*a, **kw)
            child_pids.append(p)
            return p

        try:
            with patch.object(self.q, "drop_leaks", lambda ctx: None), \
                 patch.object(self.q, "vendor_tend", lambda: set()), \
                 patch.object(self.q, "_sweep", lambda a, c, **k: ran.append(2) or 0), \
                 patch.object(self.q, "primary_ff_in_session", lambda: False), \
                 patch.object(self.q.common, "config_lines", return_value=[]), \
                 patch.object(self.q.common, "tool", return_value=str(sleeper)), \
                 patch.object(self.q.subprocess, "Popen", side_effect=spy_popen), \
                 patch.object(self.q, "words_tend", lambda: None), \
                 patch.object(self.q, "rotation_tend", lambda: None), \
                 patch.object(self.q, "unpushed_tend", lambda: None), \
                 patch.object(self.q, "drain_tend", lambda: None), \
                 patch.object(self.q, "scratch_tend", lambda: None):   # a node's own login would start its pass here
                rc = self.q.cmd_sweep(argparse.Namespace(), self.ctx)
            self.assertEqual(rc, 0)
            self.assertEqual(ran, [2])
            self.assertEqual(len(child_pids), 1, "primary_ff_soon should have started a detached sleeper")
            # Even while the detached child is alive, a new sweep_lock() must succeed (close_fds=True).
            lk = self.q.sweep_lock()
            self.assertIsNotNone(lk, "detached primary_ff_soon child must not inherit sweep.lock")
            lk.close()
        finally:
            for p in child_pids:
                if p.poll() is None:
                    try:
                        os.killpg(p.pid, 9)
                    except OSError:
                        pass
                p.wait(timeout=5)

    def test_cmd_sweep_runs_primary_ff_after_sweep(self):
        order = []
        with patch.object(self.q, "_sweep", lambda a, c, **k: order.append("sweep") or 0), \
             patch.object(self.q, "primary_ff_soon", lambda: order.append("primary_ff")), \
             patch.object(self.q, "words_tend", lambda: order.append("words")), \
             patch.object(self.q, "rotation_tend", lambda: order.append("rotation")), \
             patch.object(self.q, "unpushed_tend", lambda: None), \
             patch.object(self.q, "drain_tend", lambda: order.append("drain")), \
             patch.object(self.q, "scratch_tend", lambda: order.append("scratch")):
            rc = self.q.cmd_sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(rc, 0)
        self.assertLess(order.index("sweep"), order.index("primary_ff"))
        self.assertLess(order.index("sweep"), order.index("scratch"))

    def test_a_sweep_that_breaks_still_starts_the_scratch_pass(self):
        started = []

        def broken(a, c, **k):
            raise RuntimeError("torn")
        with patch.object(self.q, "_sweep", broken), \
             patch.object(self.q, "scratch_tend", lambda: started.append(1)), \
             contextlib.ExitStack() as stack:
            for name in ("primary_ff_soon", "words_tend", "rotation_tend", "unpushed_tend", "drain_tend", "watch_tend"):
                stack.enter_context(patch.object(self.q, name, lambda: None))
            with self.assertRaises(RuntimeError):
                self.q.cmd_sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(started, [1])

    def _words_pass(self, body):
        """One cmd_sweep whose _sweep is BODY(clock, pushes, offered), under the real words_tend: a fake clock, a stand-in
        Popen that records the clock at each push, and the stamp 10 min old, as the last pass's end left it."""
        clock, pushes, offered = [1_800_000_000], [], threading.Semaphore(0)
        self.q.qdir().mkdir(parents=True, exist_ok=True)
        (self.q.qdir() / "words-at").write_text(str(clock[0] - 600))
        real = self.q.words_tend
        bin_dir = self.root / "bin"   # the public twin has no yard-node, and words_tend starts nothing without one
        bin_dir.mkdir()
        (bin_dir / "yard-node").touch()

        def tend():
            real()
            offered.release()

        def popen(argv, **k):
            self.assertEqual(argv[-2:], ["words", "--all"])
            pushes.append(clock[0])
        with contextlib.ExitStack() as st:
            for name, stand_in in (("HERE", bin_dir), ("now", lambda: clock[0]), ("WORDS_TICK", 0.005), ("words_tend", tend),
                                   ("under_claude", lambda: False), ("session_unattended", lambda: False),
                                   ("ag_tend", contextlib.nullcontext), ("drop_leaks", lambda c: None),
                                   ("vendor_tend", set), ("primary_ff_soon", lambda: None),
                                   ("rotation_tend", lambda: None), ("unpushed_tend", lambda: None), ("drain_tend", lambda: None),
                                   ("watch_tend", lambda: None), ("scratch_tend", lambda: None),
                                   ("_sweep", lambda a, c, **k: body(clock, pushes, offered) or 0)):
                st.enter_context(patch.object(self.q, name, stand_in))
            st.enter_context(patch.object(self.q.subprocess, "Popen", popen))
            self.assertEqual(self.q.cmd_sweep(argparse.Namespace(), self.ctx), 0)
        return pushes

    def test_a_long_pass_pushes_the_words_each_hour(self):
        start = 1_800_000_000

        def five_hours(clock, pushes, offered):
            for _ in range(300):
                clock[0] += 60
                while offered.acquire(blocking=False):
                    pass
                for _ in range(2):   # the first may have read the clock before the step
                    self.assertTrue(offered.acquire(timeout=10), "a running pass keeps offering the push")
        pushes = self._words_pass(five_hours)
        self.assertEqual([(p - start) // 60 for p in pushes], [50, 110, 170, 230, 290])

    def test_a_late_tick_and_the_end_call_push_once(self):
        def held(clock, pushes, offered):
            self.assertTrue(self.q._WORDS_LOCK.acquire(timeout=10))   # a tick still inside words_tend
            clock[0] += 7200   # due only once held, so no earlier tick can push
        try:
            self.assertEqual(self._words_pass(held), [], "the end call leaves the push to the tick that holds it")
        finally:
            self.q._WORDS_LOCK.release()


    def test_rotation_and_drain_no_wait_skip_when_locked(self):
        qdir = self.q.qdir()
        qdir.mkdir(parents=True, exist_ok=True)
        for lock_name, args, key, want in (
            ("rotation-put.lock", ["rotation", "put", "--no-wait"], "result", "skipped"),
            ("drain-copy.lock", ["drain", "copy", "--no-wait"], "copied", False),
        ):
            lp = qdir / lock_name
            ready = self.root / (lock_name + ".ready")
            release = self.root / (lock_name + ".release")
            holder = subprocess.Popen([
                sys.executable, "-c",
                "import fcntl, os, sys, time\n"
                "f = open(sys.argv[1], 'a'); fcntl.flock(f, fcntl.LOCK_EX)\n"
                "open(sys.argv[2], 'w').close()\n"
                "end = time.monotonic() + 30\n"
                "while not os.path.exists(sys.argv[3]) and time.monotonic() < end: time.sleep(0.05)\n",
                str(lp), str(ready), str(release),
            ], stdin=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if ready.exists():
                        break
                    time.sleep(0.05)
                self.assertTrue(ready.exists(), lock_name)
                r = subprocess.run([sys.executable, str(DQ)] + args, stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=15)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                data = json.loads(r.stdout)
                self.assertEqual(data.get(key), want, data)
            finally:
                release.write_text("")
                holder.wait(timeout=10)


class HostsPutContendedTests(unittest.TestCase):
    """hosts-row-contended: Hosts.put leases refs/regatta/hosts alone (never racing refs/regatta/queue),
    retries hosts-ref bursts within HOSTS_PUT_TRIES / HOSTS_PUT_BUDGET, and keeps the retirement guard airtight."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.userdir = self.root / "userdir"
        self.cfg = self.root / "config"
        self.userdir.mkdir()
        (self.cfg / "wharf-runs").mkdir(parents=True)
        (self.cfg / "regatta").mkdir(parents=True)
        self.queue_git = self.root / "queue.git"
        self.git_env = dict(os.environ, GIT_CONFIG_GLOBAL=str(self.root / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        (self.root / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        subprocess.run(["git", "init", "-q", "--bare", str(self.queue_git)], env=self.git_env, check=True)
        (self.cfg / "wharf-runs" / "queue-repo").write_text(str(self.queue_git) + "\n")
        (self.cfg / "wharf-runs" / "host").write_text("node1\n")
        (self.cfg / "wharf-runs" / "hosts-sample").write_text("off\n")
        self._env_saved = dict(os.environ)
        for k in list(os.environ):
            if k in DROP or k.startswith("DISPATCH_"):
                os.environ.pop(k, None)
        os.environ.update({
            "HOME": str(self.userdir),
            "REGATTA_CONFIG": str(self.cfg),
            "DISPATCH_HOST": "node1",
            "GIT_CONFIG_GLOBAL": str(self.root / "gitconfig"),
            "GIT_CONFIG_NOSYSTEM": "1",
        })
        self.q = load_dq("dq_hosts_contended_%d" % id(self))
        self.url = str(self.queue_git)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env_saved)
        self._tmp.cleanup()

    def _row(self, host, at):
        return {
            "host": host, "at": at, "load": {"per_core_5m": 0.2}, "mem": {"avail": 8.0},
            "limits": {"cap": 3, "load_max": 1.5}, "headroom": {"room": True, "reason": "ok", "near": []},
            "slots": {"busy": 1, "cap": 3, "reserved": 0}, "runs": [],
        }

    def _advance_queue(self, label):
        """Stand-in peer advancing refs/regatta/queue directly in the bare home repo."""
        g = ["git", "--git-dir=" + self.url]
        body = json.dumps({"id": label, "state": "queued", "repo": "open",
                           "branch": "claude/peer/2026-12-19-" + label, "priority": "normal"}) + "\n"
        blob = subprocess.run(g + ["hash-object", "-w", "--stdin"], input=body, text=True,
                              capture_output=True, env=self.git_env, check=True).stdout.strip()
        sub = subprocess.run(g + ["mktree"], input="100644 blob %s\t%s.json\n" % (blob, label), text=True,
                             capture_output=True, env=self.git_env, check=True).stdout.strip()
        rblob = subprocess.run(g + ["hash-object", "-w", "--stdin"], input="{}\n", text=True,
                               capture_output=True, env=self.git_env, check=True).stdout.strip()
        root = subprocess.run(g + ["mktree"], input="040000 tree %s\tqueue\n100644 blob %s\tretired.json\n" % (sub, rblob),
                              text=True, capture_output=True, env=self.git_env, check=True).stdout.strip()
        commit = subprocess.run(g + ["commit-tree", root, "-m", "peer queue write " + label],
                                text=True, capture_output=True, env=self.git_env, check=True).stdout.strip()
        subprocess.run(g + ["update-ref", self.q.REF, commit], env=self.git_env, check=True)
        return commit

    def _advance_hosts_peer(self, peer, at):
        """Stand-in peer advancing refs/regatta/hosts directly in the bare home repo."""
        g = ["git", "--git-dir=" + self.url]
        cur = subprocess.run(g + ["rev-parse", "-q", "--verify", self.q.HOSTS_REF],
                             text=True, capture_output=True, env=self.git_env).stdout.strip()
        have = {}
        if cur:
            ls = subprocess.run(g + ["ls-tree", "-z", cur, "--", "hosts/"],
                                capture_output=True, env=self.git_env, check=True).stdout
            for rec in ls.decode("utf-8", "surrogateescape").split("\0"):
                meta, _, path = rec.partition("\t")
                bits = meta.split()
                if len(bits) == 3 and path.startswith("hosts/"):
                    have[path[len("hosts/"):]] = tuple(bits)
        body = json.dumps(self._row(peer, at), sort_keys=True) + "\n"
        blob = subprocess.run(g + ["hash-object", "-w", "--stdin"], input=body, text=True,
                              capture_output=True, env=self.git_env, check=True).stdout.strip()
        have[peer + ".json"] = ("100644", "blob", blob)
        lines = ["%s %s %s\t%s" % (m, t, b, k) for k, (m, t, b) in sorted(have.items())]
        sub = subprocess.run(g + ["mktree", "-z"], input=("\0".join(lines) + "\0").encode("utf-8"),
                             capture_output=True, env=self.git_env, check=True).stdout.decode().strip()
        top = []
        if cur:
            rls = subprocess.run(g + ["ls-tree", "-z", cur], capture_output=True, env=self.git_env, check=True).stdout
            top = [e for e in rls.split(b"\0") if e and e.split(b"\t", 1)[-1] != b"hosts"]
        top.append(b"040000 tree %s\thosts" % sub.encode("ascii"))
        root = subprocess.run(g + ["mktree", "-z"],
                              input=b"\0".join(sorted(top, key=lambda e: e.split(b"\t", 1)[-1])) + b"\0",
                              capture_output=True, env=self.git_env, check=True).stdout.decode().strip()
        commit = subprocess.run(g + ["commit-tree", root, "-m", "peer hosts write %s %d" % (peer, at)],
                                text=True, capture_output=True, env=self.git_env, check=True).stdout.strip()
        subprocess.run(g + ["update-ref", self.q.HOSTS_REF, commit], env=self.git_env, check=True)
        return commit

    def test_refresh_put_lands_while_queue_advances_every_try(self):
        q = self.q
        self._advance_queue("seed")
        hs = q.Hosts(self.url)
        t = q.now()
        self._advance_hosts_peer("node1", t - 300)   # a live builder: its row is one sweep old
        real_push = q.Hosts.push
        queue_tips = []

        def advance_queue_before_push(store, commit, base, guard=None):
            if store.ref == q.HOSTS_REF:
                queue_tips.append(self._advance_queue("race-%d" % len(queue_tips)))
            return real_push(store, commit, base, guard=guard)

        t0 = time.monotonic()
        with patch.object(q.Hosts, "push", new=advance_queue_before_push):
            st, why = hs.put("node1", self._row("node1", t), refresh=True)
        elapsed = time.monotonic() - t0
        self.assertEqual((st, why), ("pushed", ""))
        self.assertEqual(len(queue_tips), 1, "should land on try 1 despite refs/regatta/queue moving before push")
        self.assertLess(elapsed, q.SAMPLE_SWEEP_WAIT)
        self.assertEqual(hs.rows(hs.fetch())["node1"]["at"], t)
        # Queue ref stayed at the stand-in writer's tip (Hosts.put did not touch refs/regatta/queue).
        qtip = subprocess.run(["git", "--git-dir=" + self.url, "rev-parse", q.REF],
                              text=True, capture_output=True, env=self.git_env, check=True).stdout.strip()
        self.assertEqual(qtip, queue_tips[-1])

    def test_refresh_put_survives_hosts_ref_burst_past_tries_and_respects_budget(self):
        q = self.q
        hs = q.Hosts(self.url)
        t = q.now()
        self.assertEqual(hs.put("node1", self._row("node1", t - 600), refresh=True)[0], "pushed")
        real_push = q.Hosts.push
        # Four peer hosts-ref pushes before ours (strictly past TRIES=3) must still land within HOSTS_PUT_TRIES.
        burst = q.TRIES + 1
        seen = []

        def peer_burst(store, commit, base, guard=None):
            if store.ref == q.HOSTS_REF and len(seen) < burst:
                seen.append(self._advance_hosts_peer("peer%d" % len(seen), t + len(seen)))
            return real_push(store, commit, base, guard=guard)

        real_sleep = time.sleep

        def skip_retry_sleep(secs):
            if secs < 0.15:   # keep stdlib subprocess's 0.05 s poll untouched (Python 3.14)
                real_sleep(secs)

        with patch.object(q.Hosts, "push", new=peer_burst), patch.object(q.time, "sleep", side_effect=skip_retry_sleep):
            st, why = hs.put("node1", self._row("node1", t + 100), refresh=True)
        self.assertEqual((st, why), ("pushed", ""))
        self.assertEqual(len(seen), burst)
        rows = hs.rows(hs.fetch())
        self.assertEqual(rows["node1"]["at"], t + 100)
        for idx in range(burst):
            self.assertIn("peer%d" % idx, rows)

        # Budget bound: when wall time reaches HOSTS_PUT_BUDGET, stop retrying instead of exhausting HOSTS_PUT_TRIES.
        attempts = []
        retry_sleeps = []

        def spy_sleep(secs):
            if secs >= 0.15:   # Hosts.put retry sleeps are >= 0.2 s; keep stdlib subprocess's 0.05 s poll untouched
                retry_sleeps.append(secs)
            real_sleep(secs)

        def always_lost(store, commit, base, guard=None):
            attempts.append(True)
            self._advance_hosts_peer("storm", t + 200 + len(attempts))
            return real_push(store, commit, base, guard=guard)

        with patch.object(q, "HOSTS_PUT_BUDGET", 0), \
             patch.object(q.Hosts, "push", new=always_lost), \
             patch.object(q.time, "sleep", side_effect=spy_sleep):
            st, _ = hs.put("node1", self._row("node1", t + 300), refresh=True)
        self.assertEqual(st, "contended")
        self.assertEqual(len(attempts), 1, "must stop once HOSTS_PUT_BUDGET is reached")
        self.assertEqual(retry_sleeps, [], "must not sleep for a retry once budget is spent")

    def test_retirement_guard_holds_both_directions_and_without_hosts_register(self):
        q = self.q
        store, hs = q.Fleet(self.url), q.Hosts(self.url)
        t = q.now()
        old = t - q.RETIRE_FLOOR - 600
        reg = {"at": t, "who": "acct-owner", "why": "reclaimed", "from": "desk"}
        real_sleep = time.sleep

        def skip_retry_sleep(secs):
            if secs < 0.15:
                real_sleep(secs)

        # Seed queue ref and an old hosts row directly (no retired.json on refs/regatta/hosts yet).
        store.do([{"op": "put", "key": "work", "entry": {
            "id": "work", "state": "running", "repo": "open", "running_on": "node1",
            "branch": "claude/node1/2026-12-19-work", "priority": "normal", "seen_at": old, "claimed_at": old,
        }}], "seed work", defer=False)
        self._advance_hosts_peer("node1", old)
        self.assertFalse(hs.register_state(hs.fetch())[1], "fixture starts without retired.json on hosts ref")

        # Direction 1: fresh Hosts.put lands between retire's age check (retirement_sample) and retire's push.
        real_write = q.Fleet.write
        published = []

        def sample_after_age_check(s_self, entries, why):
            commit = real_write(s_self, entries, why)
            if s_self.ref == q.REF and why.startswith("retire ") and not published:
                published.append(q.Hosts(self.url).put("node1", self._row("node1", t), refresh=True)[0])
            return commit

        with patch.object(q.Fleet, "write", new=sample_after_age_check), \
             patch.object(q.time, "sleep", side_effect=skip_retry_sleep):
            with self.assertRaises(q.Refused):
                store.do([{"op": "retire", "host": "node1", "record": reg}], "retire node1", defer=False)
        self.assertEqual(published, ["pushed"])
        self.assertNotIn("node1", q.retirement_view())
        self.assertEqual(store.entries()["work"]["state"], "running")

        # Direction 2: retirement lands between Hosts.put's retirement check and its push (starting without retired.json).
        subprocess.run(["git", "--git-dir=" + self.url, "update-ref", "-d", q.HOSTS_REF],
                       env=self.git_env, check=True)
        self._advance_hosts_peer("node1", old)
        self.assertFalse(hs.register_state(hs.fetch())[1], "fixture without retired.json before direction 2")
        real_push = q.Hosts.push
        retired_mid_put = []

        def retire_before_sample_push(s_self, commit, base, guard=None):
            if s_self.ref == q.HOSTS_REF and not retired_mid_put:
                retired_mid_put.append(store.do([{"op": "retire", "host": "node1", "record": reg}],
                                                "retire mid put", defer=False))
            return real_push(s_self, commit, base, guard=guard)

        with patch.object(q.Hosts, "push", new=retire_before_sample_push), \
             patch.object(q.time, "sleep", side_effect=skip_retry_sleep):
            st, why = hs.put("node1", self._row("node1", t), refresh=True)
        self.assertEqual(retired_mid_put, [["retired"]])
        self.assertEqual(st, "refused")
        self.assertIn("retired", why)
        self.assertTrue(hs.retired_refusal)
        self.assertEqual(hs.rows(hs.fetch())["node1"]["at"], old, "retired host's new row must not land")

        # CLI hosts put refuses a retired host with exit 2.
        rf = self.root / "retired-row.json"
        rf.write_text(json.dumps(self._row("node1", t)))
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = q.main(["hosts", "put", "--refresh", "--file", str(rf)])
        self.assertEqual(rc, 2)
        self.assertIn("is retired", err.getvalue())

        # Direction 3: pre-existing retirement on refs/regatta/queue still refuses even if refs/regatta/hosts lacks retired.json.
        subprocess.run(["git", "--git-dir=" + self.url, "update-ref", "-d", q.HOSTS_REF],
                       env=self.git_env, check=True)
        st2, why2 = hs.put("node1", self._row("node1", t), refresh=True)
        self.assertEqual(st2, "refused")
        self.assertIn("retired", why2)
        self.assertTrue(hs.retired_refusal)
        self.assertEqual(hs.fetch(), "", "retired host must not recreate refs/regatta/hosts")

    def test_cached_hosts_get_succeeds_after_hosts_put_without_local_queue_ref(self):
        q = self.q
        t = q.now()

        # Trigger 1: fresh queue home before any queue write (refs/regatta/queue does not exist remotely or locally),
        # a live host's row on the hosts ref already (a quiet host's put would make the queue ref: the next case).
        self._advance_hosts_peer("node1", t - 300)
        rf = self.root / "fresh-row.json"
        rf.write_text(json.dumps(self._row("node1", t)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = q.main(["hosts", "put", "--refresh", "--file", str(rf)])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["result"], "pushed")
        self.assertEqual(q.Fleet(self.url).cached(), "", "fresh home still has no refs/regatta/queue")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = q.main(["hosts", "get", "--cached"])
        self.assertEqual(rc, 0)
        got = json.loads(buf.getvalue())
        self.assertIsNone(got["unreadable"])
        self.assertIsNone(got["offline"])
        self.assertEqual(got["retired"], {})
        self.assertEqual(sorted(got["rows"]), ["node1"])

        # Trigger 2: established fleet with retired.json on refs/regatta/hosts, fresh host clone running hosts put
        # before any queue fetch (refs/regatta/queue absent from local clone).
        hs_seed = q.Hosts(self.url)
        old = t - q.RETIRE_FLOOR - 600
        self.assertEqual(hs_seed.put("gone", self._row("gone", old), refresh=True)[0], "pushed")
        self.assertEqual(hs_seed.put("peer", self._row("peer", t), refresh=True)[0], "pushed")
        rec = {"at": t, "who": "acct-owner", "why": "reclaimed", "from": "desk"}
        self.assertEqual(q.Fleet(self.url).do([{"op": "retire", "host": "gone", "record": rec}],
                                              "retire gone", defer=False), ["retired"])

        fresh_user = self.root / "fresh-host-user"
        fresh_user.mkdir()
        self._advance_hosts_peer("node2", t - 300)
        with patch.dict(os.environ, {"HOME": str(fresh_user), "DISPATCH_HOST": "node2"}):
            rf2 = self.root / "node2-row.json"
            rf2.write_text(json.dumps(self._row("node2", t)))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = q.main(["hosts", "put", "--refresh", "--file", str(rf2)])
            self.assertEqual(rc, 0)
            self.assertEqual(q.Fleet(self.url).cached(), "", "hosts put with retired.json on hosts ref did not fetch queue")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = q.main(["hosts", "get", "--cached"])
            self.assertEqual(rc, 0)
            got2 = json.loads(buf.getvalue())
            self.assertIsNone(got2["unreadable"])
            self.assertIsNone(got2["offline"])
            self.assertIn("gone", got2["retired"])
            self.assertEqual(sorted(got2["rows"]), ["node1", "node2", "peer"])

        # Fail-closed control: when neither refs/regatta/queue nor refs/regatta/hosts carries a cached retired.json,
        # hosts get --cached still reports unreadable with empty rows and retired=None.
        bare_user = self.root / "bare-host-user"
        bare_user.mkdir()
        subprocess.run(["git", "--git-dir=" + self.url, "update-ref", "-d", q.HOSTS_REF],
                       env=self.git_env, check=True)
        self._advance_hosts_peer("peer", t)
        with patch.dict(os.environ, {"HOME": str(bare_user), "DISPATCH_HOST": "node3"}):
            q.Hosts(self.url).fetch()
            self.assertEqual(q.Fleet(self.url).cached(), "")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = q.main(["hosts", "get", "--cached"])
            self.assertEqual(rc, 0)
            got3 = json.loads(buf.getvalue())
            self.assertIsNone(got3["retired"])
            self.assertEqual(got3["rows"], {})
            self.assertTrue(got3["unreadable"])

    def test_quiet_hosts_put_moves_the_queue_ref_and_fences_an_older_retirer(self):
        """A retirer on older code fetches the hosts ref only after its age check, fenced by the queue lease alone:
        a quiet host's returning put still moves the queue ref, so that retirer judges again (round 1)."""
        q = self.q
        store, hs = q.Fleet(self.url), q.Hosts(self.url)
        t = q.now()
        old = t - q.RETIRE_FLOOR - 600
        reg = {"at": t, "who": "acct-owner", "why": "reclaimed", "from": "desk"}
        store.do([{"op": "put", "key": "work", "entry": {
            "id": "work", "state": "running", "repo": "open", "running_on": "node1",
            "branch": "claude/node1/2026-12-19-work", "priority": "normal", "seen_at": old, "claimed_at": old,
        }}], "seed work", defer=False)
        qtip = lambda: subprocess.run(["git", "--git-dir=" + self.url, "rev-parse", q.REF], text=True,
                                      capture_output=True, env=self.git_env, check=True).stdout.strip()
        # a live row's put leaves the queue ref alone; a quiet one's moves it
        self._advance_hosts_peer("live", t - 300)
        before = qtip()
        self.assertEqual(hs.put("live", self._row("live", t), refresh=True)[0], "pushed")
        self.assertEqual(qtip(), before)
        self._advance_hosts_peer("node1", old)
        self.assertEqual(hs.put("idle", self._row("idle", t), refresh=True)[0], "pushed")
        self.assertNotEqual(qtip(), before, "a first row (none on the ref) moves the queue ref")

        real_sample, real_write = q.retirement_sample, q.Fleet.write

        def older_retirer_sample(url, h):
            # older code: the age check fills no slot, so Fleet.do fetches the hosts ref after it
            slot, q._RETIRE_HBASE[0] = q._RETIRE_HBASE[0], None
            try:
                return real_sample(url, h)
            finally:
                q._RETIRE_HBASE[0] = slot

        real_limit = q.queue_limit

        def run(guard_s, older=True, floor=None):
            published = []

            def sample_after_age_check(s_self, entries, why):
                commit = real_write(s_self, entries, why)
                if s_self.ref == q.REF and why.startswith("retire ") and not published:
                    with patch.object(q, "queue_limit", new=real_limit):   # the putter keeps its own floor
                        published.append(q.Hosts(self.url).put("node1", self._row("node1", q.now()), refresh=True)[0])
                return commit

            def retirer_limit(key):
                return floor if (floor and key == "wharf-runs/retire-floor") else real_limit(key)

            with patch.object(q, "retirement_sample", new=older_retirer_sample if older else real_sample), \
                 patch.object(q, "RETIRE_GUARD_S", guard_s), \
                 patch.object(q, "queue_limit", new=retirer_limit), \
                 patch.object(q.Fleet, "write", new=sample_after_age_check):
                before = qtip()
                try:
                    out = store.do([{"op": "retire", "host": "node1", "record": reg}], "retire node1", defer=False)
                except q.Refused as x:
                    out = "refused: %s" % x
            return published, out, before

        # an older retirer keeping a 1 h floor (the lowest this code takes; older code takes 600 s, which no host
        # configures) against a row 2 h old, which this host's own 6 h floor calls live: the put still moves the
        # queue ref, so that retirer judges again (round 2)
        self._advance_hosts_peer("node1", t - 7200)
        published, out, _ = run(q.RETIRE_GUARD_S, floor=3600)
        self.assertEqual(published, ["pushed"])
        self.assertTrue(str(out).startswith("refused"), out)
        self.assertNotIn("node1", q.retirement_view())
        # this code's retirer, the put leasing the hosts ref alone: the hosts tip its age check judged refuses it
        self._advance_hosts_peer("node1", old)
        published, out, before = run(10 ** 9, older=False)
        self.assertEqual(published, ["pushed"])
        self.assertTrue(str(out).startswith("refused"), out)
        self.assertEqual(qtip(), before, "the live put left the queue ref alone: the hosts lease refused it")
        self.assertNotIn("node1", q.retirement_view())
        # the control: were a quiet host's put to lease the hosts ref alone, an older retirer would retire a live host
        self._advance_hosts_peer("node1", old)
        published, out, _ = run(10 ** 9)
        self.assertEqual((published, out), (["pushed"], ["retired"]))

    def test_torn_hosts_register_copy_is_rewritten_from_the_queue_register(self):
        q = self.q
        hs = q.Hosts(self.url)
        t = q.now()
        q.Fleet(self.url).do([{"op": "put", "key": "w", "entry": {
            "id": "w", "state": "queued", "repo": "open", "branch": "claude/node1/2026-12-19-w",
            "priority": "normal"}}], "seed", defer=False)
        self._advance_hosts_peer("node1", t - 300)
        g = ["git", "--git-dir=" + self.url]

        def tear(torn_bytes=b"{not json"):
            cur = subprocess.run(g + ["rev-parse", q.HOSTS_REF], text=True, capture_output=True,
                                 env=self.git_env, check=True).stdout.strip()
            blob = subprocess.run(g + ["hash-object", "-w", "--stdin"], input=torn_bytes,
                                  capture_output=True, env=self.git_env, check=True).stdout.decode().strip()
            ls = subprocess.run(g + ["ls-tree", cur], text=True, capture_output=True, env=self.git_env,
                                check=True).stdout.splitlines()
            top = [e for e in ls if not e.endswith("\tretired.json")] + ["100644 blob %s\tretired.json" % blob]
            root = subprocess.run(g + ["mktree"], input="\n".join(top) + "\n", text=True, capture_output=True,
                                  env=self.git_env, check=True).stdout.strip()
            c = subprocess.run(g + ["commit-tree", root, "-m", "torn"], text=True, capture_output=True,
                               env=self.git_env, check=True).stdout.strip()
            subprocess.run(g + ["update-ref", q.HOSTS_REF, c], env=self.git_env, check=True)

        for torn_bytes in (b"{not json", b"\xff{}"):   # a copy that does not parse, and one that is no UTF-8
            tear(torn_bytes)
            self.assertEqual(hs.put("node1", self._row("node1", t), refresh=True), ("pushed", ""), torn_bytes)
            reg, present = hs.register_state(hs.fetch())
            self.assertEqual((reg, present), ({}, True), "the torn copy is rewritten from the queue's register")
        # a queue ref without a register of its own (an older writer's) reads the copy, and no queue ref has
        # none: both unreadable, nothing lands
        for queue_state in ("no register", "no ref"):
            tear()
            torn = hs.fetch()
            if queue_state == "no register":
                qc = self._advance_queue("older")
                tree = subprocess.run(g + ["ls-tree", qc], text=True, capture_output=True, env=self.git_env,
                                      check=True).stdout.splitlines()
                root = subprocess.run(g + ["mktree"], input="\n".join(e for e in tree if not e.endswith("\tretired.json")) + "\n",
                                      text=True, capture_output=True, env=self.git_env, check=True).stdout.strip()
                c = subprocess.run(g + ["commit-tree", root, "-m", "older writer"], text=True, capture_output=True,
                                   env=self.git_env, check=True).stdout.strip()
                subprocess.run(g + ["update-ref", q.REF, c], env=self.git_env, check=True)
            else:
                subprocess.run(g + ["update-ref", "-d", q.REF], env=self.git_env, check=True)
            with self.assertRaises(q.Torn, msg=queue_state):
                hs.put("node1", self._row("node1", t + 60), refresh=True)
            self.assertEqual(hs.fetch(), torn, queue_state)

    def test_hosts_copy_the_queue_register_contradicts_is_rewritten(self):
        # a queue ref deleted and made again reads an empty register while the hosts ref's copy keeps a retirement:
        # claims and `unretire` read the queue's, so the copy alone never refuses the row (fix round 1)
        q = self.q
        g = ["git", "--git-dir=" + self.url]
        t = q.now()
        store = q.Fleet(self.url)
        store.do([{"op": "put", "key": "seed", "entry": {"id": "seed", "state": "queued", "repo": "open",
                   "branch": "claude/x/2026-12-19-seed", "priority": "normal"}}], "seed", defer=False)
        self._advance_hosts_peer("node2", t - q.RETIRE_FLOOR - 600)
        reg = {"at": t, "who": "acct-owner", "why": "reclaimed", "from": "desk"}
        self.assertEqual(store.do([{"op": "retire", "host": "node2", "record": reg}], "retire node2", defer=False),
                         ["retired"])
        hs = q.Hosts(self.url)
        # both registers agree: the row is refused, and nothing lands
        before = hs.fetch()
        self.assertEqual(hs.put("node2", self._row("node2", q.now()), refresh=True)[0], "refused")
        self.assertTrue(hs.retired_refusal)
        self.assertEqual(hs.fetch(), before)
        # the queue ref deleted and written again: its register reads {}, the copy still names node2
        subprocess.run(g + ["update-ref", "-d", q.REF], env=self.git_env, check=True)
        q.Fleet(self.url).do([{"op": "put", "key": "after", "entry": {"id": "after", "state": "queued", "repo": "open",
                               "branch": "claude/x/2026-12-19-after", "priority": "normal"}}], "after", defer=False)
        self.assertNotIn("node2", q.retirement_view())
        self.assertIn("node2", q.active_retirements(hs.register_at(hs.fetch())))
        self.assertEqual(hs.put("node2", self._row("node2", q.now()), refresh=True), ("pushed", ""))
        self.assertFalse(hs.retired_refusal)
        rows, present = hs.register_state(hs.fetch())
        self.assertTrue(present)
        self.assertNotIn("node2", q.active_retirements(rows), "the copy is rewritten from the queue's register")
        self.assertIn("node2", hs.rows(hs.fetch()))
        # no queue ref at all: claims and `unretire` read an empty register, so put does too and rewrites the copy,
        # never a refusal unretire cannot lift (the landing review)
        self._advance_hosts_peer("node2", t - q.RETIRE_FLOOR - 600)
        q.Fleet(self.url).do([{"op": "retire", "host": "node2", "record": reg}], "retire node2 again", defer=False)
        subprocess.run(g + ["update-ref", "-d", q.REF], env=self.git_env, check=True)
        self.assertIn("node2", q.active_retirements(hs.register_at(hs.fetch())))
        self.assertEqual(hs.put("node2", self._row("node2", q.now()), refresh=True), ("pushed", ""))
        self.assertFalse(hs.retired_refusal)
        rows, present = hs.register_state(hs.fetch())
        self.assertNotIn("node2", q.active_retirements(rows), "the copy is rewritten from the absent queue's {}")

    def test_register_is_read_again_on_every_try(self):
        # a retirement, then the hosts ref wiped and made again by a peer without a copy, between two tries of one
        # put: the next try reads the queue's register again and refuses, never the earlier try's (fix round 1)
        q = self.q
        store, hs = q.Fleet(self.url), q.Hosts(self.url)
        t = q.now()
        reg = {"at": t, "who": "acct-owner", "why": "reclaimed", "from": "desk"}
        store.do([{"op": "put", "key": "seed", "entry": {"id": "seed", "state": "queued", "repo": "open",
                   "branch": "claude/x/2026-12-19-seed", "priority": "normal"}}], "seed", defer=False)
        self._advance_hosts_peer("node1", t - q.RETIRE_FLOOR - 600)
        self.assertEqual(hs.register_state(hs.fetch()), ({}, False), "no copy on the hosts ref yet")
        real_push = q.Hosts.push
        calls = []

        def race(s_self, commit, base, guard=None):
            if s_self.ref == q.HOSTS_REF and not calls:
                calls.append(store.do([{"op": "retire", "host": "node1", "record": reg}], "retire mid put", defer=False))
                subprocess.run(["git", "--git-dir=" + self.url, "update-ref", "-d", q.HOSTS_REF],
                               env=self.git_env, check=True)
                self._advance_hosts_peer("peer", t)
            elif s_self.ref == q.HOSTS_REF:
                calls.append("push")
            return real_push(s_self, commit, base, guard=guard)

        with patch.object(q.Hosts, "push", new=race), patch.object(q.random, "uniform", lambda a, b: 0.0):
            st, _ = hs.put("node1", self._row("node1", t), refresh=True)
        self.assertEqual(calls, [["retired"]], "the first try lost its lease; the second refused before any push")
        self.assertEqual(st, "refused")
        self.assertTrue(hs.retired_refusal)
        self.assertNotIn("node1", hs.rows(hs.fetch()))

    def test_retire_guard_is_half_the_lowest_retire_floor(self):
        # an older retirer judges by its own host's floor: a put younger than RETIRE_GUARD_S leases the hosts ref alone,
        # so no floor the limit takes may be under twice the guard (fix round 1: the floor's bound was 600 s)
        q = self.q
        qb = q.queue_blame()
        low = qb.LIMIT_SPECS["wharf-runs/retire-floor"][2]
        self.assertLessEqual(2 * q.RETIRE_GUARD_S, low)
        self.assertIsNone(qb.parse_limit("wharf-runs/retire-floor", [str(low)], None)[1])
        self.assertIsNotNone(qb.parse_limit("wharf-runs/retire-floor", [str(low - 1)], None)[1])
        limits = (HERE.parents[0] / "limits").read_text().splitlines()
        i = next(n for n, line in enumerate(limits) if line.startswith("wharf-runs/retire-floor "))
        self.assertEqual(limits[i - 1].split()[-1].split("-")[0], str(low), "the limits file's bounds line")

    def test_put_timeout_exceeds_hosts_put_worst_case(self):
        q = self.q
        hosts_bin = HERE.parents[1] / "lighthouse" / "bin" / "hosts"
        ld = importlib.machinery.SourceFileLoader("lh_hosts_bound", str(hosts_bin))
        lh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
        ld.exec_module(lh)
        # One fetch: a 45 s clone lock (Fleet.fetch's timeout + 15) and a 30 s fetch; a push 60 s. The slowest try is
        # a quiet host's that reads the queue's register: the hosts ref, the queue ref, the register's copy on the
        # hosts ref, then the push (285 s); the loop starts no sleep past HOSTS_PUT_BUDGET, so one such try follows it.
        fetch, push = (30 + 15) + 30, 60
        worst_total = q.HOSTS_PUT_BUDGET + 3 * fetch + push
        self.assertGreater(q.HOSTS_PUT_TRIES, q.TRIES)
        self.assertLess(q.HOSTS_PUT_BUDGET, q.SAMPLE_SWEEP_WAIT)
        self.assertGreater(lh.PUT_TIMEOUT, worst_total)


if __name__ == "__main__":
    unittest.main(verbosity=2)

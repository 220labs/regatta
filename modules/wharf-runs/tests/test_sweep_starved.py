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

    def test_row_first_runs_even_if_stores_fails(self):
        order = []
        with self._base_patches(order) as stack:
            def boom(reg=None):
                order.append("stores-boom")
                raise RuntimeError("slow store crashed")
            stack.enter_context(patch.object(self.q, "stores", boom))
            with self.assertRaises(RuntimeError):
                self.q._sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(order, [("sample", True, True, False), "stores-boom"])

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
                 patch.object(self.q, "drain_tend", lambda: upkeep.append("drain")), \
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
                 patch.object(self.q, "drain_tend", lambda: None):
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
             patch.object(self.q, "drain_tend", lambda: order.append("drain")):
            rc = self.q.cmd_sweep(argparse.Namespace(), self.ctx)
        self.assertEqual(rc, 0)
        self.assertEqual(order[0], "sweep")
        self.assertIn("primary_ff", order[1:])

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


if __name__ == "__main__":
    unittest.main(verbosity=2)

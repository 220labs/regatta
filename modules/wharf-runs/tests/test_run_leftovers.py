#!/usr/bin/env python3
"""Tests for lib/run_leftovers.py and its dispatch / dispatch-queue sweep wiring.

Run via `bash modules/wharf-runs/tests/test_run_leftovers.sh`. Every test uses an isolated
temp HOME, config dir, scratch cgroup v2 tree, stub systemctl, and real detached child
processes (cleaned up in tearDown); nothing touches real /sys/fs/cgroup, real systemd, or
any live queue. Every name is synthetic.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
MOD = TESTS.parent
BIN = MOD / "bin"
LIB = MOD / "lib"

sys.path.insert(0, str(LIB))
import run_leftovers as rl  # noqa: E402

PREFIX = "org.example.claude"
HOST = "node1"


def _pid_alive(pid, procs=None):
    if procs and pid in procs:
        return procs[pid].poll() is None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    if sys.platform == "linux":
        try:
            txt = Path("/proc/%d/stat" % pid).read_text(encoding="utf-8", errors="replace")
            rpar = txt.rfind(")")
            if rpar > 0 and txt[rpar + 2:rpar + 3] == "Z":
                return False
        except (FileNotFoundError, ProcessLookupError):
            return False
        except OSError:
            pass
    return True


def _wait_dead(pid, timeout=3.0, procs=None):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not _pid_alive(pid, procs=procs):
            return True
        time.sleep(0.05)
    return not _pid_alive(pid, procs=procs)


class BaseCase(unittest.TestCase):
    """Isolated scratch HOME, config, cgroup v2 fixture, stub systemctl, and detached process helper."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rl-test-"))
        self.home = self.tmp / "u"
        self.cfg = self.tmp / "cfg"
        self.cg = self.tmp / "cgroup"
        self.user_cg = self.cg / ("user.slice/user-%d.slice/user@%d.service" % (os.getuid(), os.getuid()))
        self.app_slice = self.user_cg / "app.slice"
        self.app_slice.mkdir(parents=True)
        (self.home / "Library" / "Logs" / "claude-weekly" / "run-seed-runs").mkdir(parents=True)
        (self.home / "Library" / "Caches" / "run-seed" / "queue" / "claims").mkdir(parents=True)
        (self.cfg / "wharf-runs").mkdir(parents=True)
        (self.cfg / "wharf-runs" / "label-prefix").write_text(PREFIX + "\n", encoding="utf-8")
        (self.cfg / "wharf-runs" / "hosts-sample").write_text("off\n", encoding="utf-8")
        (self.cfg / "wharf-runs" / "high-slot-below").write_text("*:0\n", encoding="utf-8")
        (self.cfg / "lighthouse").mkdir(parents=True)
        (self.cfg / "lighthouse" / "ff-sweep").write_text("off\n", encoding="utf-8")
        (self.cfg / "regatta").mkdir(parents=True)
        (self.cfg / "home").write_text(str(MOD.parent.parent) + "\n", encoding="utf-8")
        (self.cfg / "regatta" / "projects").write_text(str(self.tmp / "proj") + "\n", encoding="utf-8")
        (self.tmp / "proj").mkdir(parents=True)

        self.gitconfig = self.tmp / "gitconfig"
        self.gitconfig.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n", encoding="utf-8")

        self.unit_states = self.tmp / "unit-states.json"
        self.unit_states.write_text("{}\n", encoding="utf-8")
        self.systemctl = self._make_systemctl()
        self.self_cg = self.tmp / "self.cgroup"
        self.self_cg.write_text(
            "0::/user.slice/user-%d.slice/user@%d.service/app.slice/%s.queue-sweep.service\n"
            % (os.getuid(), os.getuid(), PREFIX),
            encoding="utf-8",
        )
        # On macOS (no /proc), populate a fixture proc root automatically for spawned children.
        self.use_proc_fixture = sys.platform != "linux"
        self.proc_dir = self.tmp / "proc"
        if self.use_proc_fixture:
            self.proc_dir.mkdir(parents=True)

        self.spawned = []
        self.procs = {}
        self.chmod_restore = []

    def tearDown(self):
        for p, mode in reversed(self.chmod_restore):
            try:
                os.chmod(p, mode)
            except OSError:
                pass
        for pid in self.spawned:
            proc = self.procs.get(pid)
            if proc is not None:
                if proc.poll() is None:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        pass
            elif self.is_alive(pid):
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_systemctl(self):
        stub = self.tmp / "systemctl"
        stub.write_text(
            "#!%s\n"
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "if os.environ.get('STUB_SYSTEMCTL_FAIL') == '1':\n"
            "    print('Failed to connect to bus', file=sys.stderr)\n"
            "    sys.exit(1)\n"
            "a = [x for x in sys.argv[1:] if x != '--user']\n"
            "states = json.loads(Path(%r).read_text())\n"
            "if a and a[0] == 'show':\n"
            "    if '--value' in a and 'ControlGroup' in a:\n"
            "        units = [x for x in a[1:] if x.endswith('.service')]\n"
            "        if units:\n"
            "            u = units[0]\n"
            "            print(states.get(u, {}).get('ControlGroup', %r + '/' + u))\n"
            "        else:\n"
            "            print(%r)\n"
            "        sys.exit(0)\n"
            "    unit = next((x for x in a[1:] if x.endswith('.service')), '')\n"
            "    st = states.get(unit, {'ActiveState': 'inactive', 'LoadState': 'loaded', 'MainPID': '0'})\n"
            "    print('ActiveState=' + str(st.get('ActiveState', 'inactive')))\n"
            "    print('LoadState=' + str(st.get('LoadState', 'loaded')))\n"
            "    print('MainPID=' + str(st.get('MainPID', '0')))\n"
            "    sys.exit(0)\n"
            "if a and a[0] == 'is-system-running':\n"
            "    print('running')\n"
            "    sys.exit(0)\n"
            "sys.exit(0)\n"
            % (
                sys.executable,
                str(self.unit_states),
                "/user.slice/user-%d.slice/user@%d.service/app.slice" % (os.getuid(), os.getuid()),
                "/user.slice/user-%d.slice/user@%d.service" % (os.getuid(), os.getuid()),
            ),
            encoding="utf-8",
        )
        os.chmod(stub, 0o755)
        return stub

    def set_unit_state(self, label, active="inactive", load="loaded", main_pid=0):
        data = json.loads(self.unit_states.read_text(encoding="utf-8"))
        data["%s.service" % label] = {
            "ActiveState": active,
            "LoadState": load,
            "MainPID": str(main_pid),
        }
        self.unit_states.write_text(json.dumps(data), encoding="utf-8")

    def make_unit_cgroup(self, unit_name, pids):
        d = self.app_slice / unit_name
        d.mkdir(parents=True, exist_ok=True)
        (d / "cgroup.procs").write_text("\n".join(str(p) for p in pids) + ("\n" if pids else ""), encoding="utf-8")
        return d

    def write_proc(self, pid, comm, argv, state="S", ppid=1, utime=0, stime=0, starttime=12345, cgroup=None):
        self.proc_dir.mkdir(parents=True, exist_ok=True)
        pdir = self.proc_dir / str(pid)
        pdir.mkdir(parents=True, exist_ok=True)
        # Fields 3..22 after `(comm) `: state, ppid, pgrp, session, tty, tpgid, flags,
        # minflt, cminflt, majflt, cmajflt, utime, stime, cutime, cstime, prio, nice,
        # num_threads, itrealvalue, starttime
        fields = [state, str(ppid)] + ["0"] * 9 + [str(utime), str(stime)] + ["0"] * 6 + [str(starttime)]
        (pdir / "stat").write_text("%d (%s) %s\n" % (pid, comm, " ".join(fields)), encoding="utf-8")
        (pdir / "comm").write_text(comm + "\n", encoding="utf-8")
        (pdir / "cmdline").write_bytes(b"\0".join(a.encode("utf-8") for a in argv) + (b"\0" if argv else b""))
        if cgroup is not None:
            (pdir / "cgroup").write_text("0::%s\n" % cgroup, encoding="utf-8")
        return pdir

    def write_proc_exe(self, pdir, target):
        exe = pdir / "exe"
        if exe.is_symlink() or exe.exists():
            exe.unlink()
        exe.symlink_to(target)

    def spawn_detached(self, code=None, script_path=None, script_args=(), comm="python3"):
        """Spawn a child process in its own session (reaped via self.procs in tearDown) and
        return its PID."""
        if script_path is not None:
            cmd = [sys.executable, str(script_path), *script_args]
        else:
            body = code or "import time\nwhile True:\n    time.sleep(60)\n"
            cmd = [sys.executable, "-c", body]
        p = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        pid = p.pid
        self.spawned.append(pid)
        self.procs[pid] = p
        if self.use_proc_fixture:
            self.write_proc(pid, comm, cmd, starttime=1000 + len(self.spawned))
        return pid

    def is_alive(self, pid):
        return _pid_alive(pid, procs=self.procs)

    def wait_dead(self, pid, timeout=3.0):
        return _wait_dead(pid, timeout=timeout, procs=self.procs)

    def write_run_record(self, sid, label, repo, branch, topic, queue_id=None, ended=None, wt=None, pid=None):
        rec = {
            "session": sid,
            "repo": str(repo),
            "branch": branch,
            "topic": topic,
            "started": int(time.time()) - 120,
        }
        if queue_id:
            rec["queue"] = queue_id
            rec["queue_job"] = label
        else:
            rec["label"] = label
        if ended is not None:
            rec["ended"] = ended
            rec["end_reason"] = "done"
        if wt:
            rec["wt"] = str(wt)
        if pid is not None:
            rec["pid"] = pid
        path = self.run_record_path(sid, repo, topic)
        path.write_text(json.dumps(rec), encoding="utf-8")
        return path

    def run_record_path(self, sid, repo, topic):
        """Where `bin/dispatch` keeps SID's record: `<stamp>-<repo>.<topic>.<first 8 of the session>.json`. Its readers
        look a session up by that suffix (`autofinish-run` run_records), so a record under another name is no record."""
        return self.home / "Library" / "Logs" / "claude-weekly" / "run-seed-runs" / (
            "20261226-120000-%s.%s.%s.json" % (Path(repo).name, topic, sid[:8]))

    def base_env(self, proc_override=False):
        env = {
            k: v for k, v in os.environ.items()
            if not k.startswith((
                "DISPATCH_", "CLAUDE_", "REGATTA_", "RUN_LEFTOVERS_", "SYSTEMD_LAUNCHCTL_",
                "HEADROOM_", "CHECK_FALLBACK_",
            ))
        }
        env.update(
            HOME=str(self.home),
            REGATTA_CONFIG=str(self.cfg),
            GIT_CONFIG_GLOBAL=str(self.gitconfig),
            DISPATCH_HOST=HOST,
            HEADROOM_SAMPLE="60 0 0",
            CHECK_LOADAVG="0.5 4",
            RUN_LEFTOVERS_CGROUP=str(self.cg),
            RUN_LEFTOVERS_SELF_CGROUP=str(self.self_cg),
            RUN_LEFTOVERS_SYSTEMCTL=str(self.systemctl),
            RUN_LEFTOVERS_TERM_WAIT="0.4",
            RUN_LEFTOVERS_KILL_WAIT="0.4",
            RUN_LEFTOVERS_HOLD_WAIT="0.4",
            RUN_LEFTOVERS_CLK_TCK="100",
        )
        if proc_override or self.use_proc_fixture:
            env["RUN_LEFTOVERS_PROC"] = str(self.proc_dir)
        return env

    def run_cli(self, *args, proc_override=False, extra_env=None):
        env = self.base_env(proc_override=proc_override)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, "-B", str(LIB / "run_leftovers.py"), *args],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, env=env,
        )

    def init_queue_home(self):
        """Create a bare git repo configured as wharf-runs/queue-repo and a scratch project repo."""
        qbare = self.tmp / "queue-origin.git"
        subprocess.run(["git", "init", "--bare", "-q", str(qbare)], check=True, env=self.base_env())
        (self.cfg / "wharf-runs" / "queue-repo").write_text(str(qbare) + "\n", encoding="utf-8")
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=self.base_env())
        (repo / "f.txt").write_text("hi\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "f.txt"], check=True, env=self.base_env())
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, env=self.base_env())
        return qbare, repo

    def run_dq(self, *args, proc_override=False, extra_env=None):
        env = self.base_env(proc_override=proc_override)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, "-B", str(BIN / "dispatch-queue"), *args],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=env,
        )

    def read_queue_events(self):
        qlog = self.home / "Library" / "Logs" / "claude-weekly" / "queue.jsonl"
        if not qlog.is_file():
            return []
        return [json.loads(ln) for ln in qlog.read_text(encoding="utf-8").splitlines() if ln.strip()]

    def observe_crash(self, launchctl, label):
        """The first sweep records gone_since. Advance the next sweep past the launcher's settlement grace."""
        now = int(time.time())
        first = self.run_dq("sweep", "--launchctl", str(launchctl), "--prefix", PREFIX,
                            extra_env={"DISPATCH_QUEUE_NOW": str(now)})
        self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
        self.assertFalse(any(ev.get("event") == "run-died" and ev.get("job") == label for ev in self.read_queue_events()))
        return {"DISPATCH_QUEUE_NOW": str(now + 300)}


class EndedRunStopped(BaseCase):
    def test_standin_run_child_stopped_on_dispatch_queue_sweep(self):
        """A stand-in run starts a child that never ends (plus one ignoring SIGTERM), ends in the
        queue, and dispatch-queue sweep stops both children and logs run, count, and CPU time."""
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-fuzz-leak" % HOST
        label = "%s.dispatch.demo.fuzz-leak.q202612261500001234561" % PREFIX
        sid = "sid-fuzz-1"

        # Seed a real fleet queue entry, claim it with `label`, mark started, then settle ended.
        r = self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        # Write a stub launchctl that accepts bootstrap/bootout/print without touching launchd/systemd.
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        r = self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)

        # Read the actual claimed label and qid from queue.jsonl.
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        self.assertTrue(claimed, "expected a claimed event in queue.jsonl")
        label = claimed[-1]["label"]
        qid = claimed[-1]["key"]

        # Remove the local claim reservation and settle the run as ended in the queue.
        r = self.run_dq("started", qid, "--label", label, "--session", sid)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        r = self.run_dq("ended", "--repo", str(repo), "--branch", branch, "--session", sid,
                        "--outcome", "failed", "--cls", "job", "--code", "done", "--why", "ended")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.write_run_record(sid, label, repo, branch, "fuzz-leak", queue_id=qid, ended=int(time.time()))

        # Spawn two real never-ending children: one plain sleeper, one that ignores SIGTERM.
        plain_pid = self.spawn_detached()
        stubborn_pid = self.spawn_detached(
            code="import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\nwhile True:\n    time.sleep(60)\n"
        )
        self.assertTrue(self.is_alive(plain_pid))
        self.assertTrue(self.is_alive(stubborn_pid))
        self.set_unit_state(label, active="inactive", load="loaded")
        self.make_unit_cgroup("%s.service" % label, [plain_pid, stubborn_pid])

        # Run real `dispatch-queue sweep`!
        sw = self.run_dq("sweep", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(sw.returncode, 0, sw.stderr + sw.stdout)
        self.assertTrue(self.wait_dead(plain_pid), "plain runaway child should be stopped")
        self.assertTrue(self.wait_dead(stubborn_pid), "SIGTERM-ignoring child should be SIGKILLed")

        # Verify log output names the run, count, and CPU time.
        self.assertIn("stopped 2 leftover process(es) of demo/fuzz-leak", sw.stdout)
        self.assertIn("CPU)", sw.stdout)

        # Verify structured queue.jsonl event.
        evts = [ev for ev in self.read_queue_events() if ev.get("event") == "run-leftovers-stopped"]
        self.assertEqual(len(evts), 1, evts)
        self.assertEqual(evts[0]["run"], "demo/fuzz-leak")
        self.assertEqual(evts[0]["label"], label)
        self.assertEqual(evts[0]["procs"], 2)
        self.assertEqual(evts[0]["stopped"], 2)
        self.assertEqual(evts[0]["survivors"], 0)
        self.assertIsInstance(evts[0]["cpu_s"], (int, float))

    def test_clean_at_run_end_stops_child_and_keeps_caller(self):
        """`run_leftovers.py clean --self-pid` (called from dispatch cleanup) stops the runaway
        child immediately while leaving the exiting caller process alive."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.end-clean.202612261500" % PREFIX
        self.write_run_record("sid-end", label, repo, "claude/%s/2026-12-26-end-clean" % HOST,
                              "end-clean", ended=int(time.time()))

        caller_pid = self.spawn_detached()
        runaway_pid = self.spawn_detached()
        self.set_unit_state(label, active="active", main_pid=caller_pid)
        self.make_unit_cgroup("%s.service" % label, [caller_pid, runaway_pid])
        self.self_cg.write_text(
            "0::/user.slice/user-%d.slice/user@%d.service/app.slice/%s.service\n"
            % (os.getuid(), os.getuid(), label),
            encoding="utf-8",
        )

        r = self.run_cli("clean", label, "--self-pid", str(caller_pid))
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.wait_dead(runaway_pid), "runaway child must be stopped")
        self.assertTrue(self.is_alive(caller_pid), "exiting dispatch caller must survive")
        self.assertIn("stopped 1 leftover process(es) of demo/end-clean", r.stdout)
        self.assertIn("CPU)", r.stdout)

    def test_cpu_time_logged_accurately(self):
        """Total CPU time summed from leftover processes' stat ticks is formatted and logged."""
        repo = self.tmp / "proj" / "regatta"
        repo.mkdir(parents=True)
        label = "%s.dispatch.regatta.hook-guard.202612261553" % PREFIX
        self.write_run_record("sid-cpu", label, repo, "claude/%s/2026-12-26-hook-guard" % HOST,
                              "hook-guard", ended=int(time.time()))

        p1 = self.spawn_detached()
        p2 = self.spawn_detached()
        # 5,000,000 + 832,000 ticks at CLK_TCK=100 = 58,320.0s = 16.2h CPU
        self.write_proc(p1, "bash", ["bash", "-c", "while :; do :; done"], utime=3000000, stime=500000, starttime=501)
        self.write_proc(p2, "zsh", ["zsh", "-c", "while :; do :; done"], utime=2000000, stime=332000, starttime=502)
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [p1, p2])

        r = self.run_cli("sweep", proc_override=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.wait_dead(p1))
        self.assertTrue(self.wait_dead(p2))
        self.assertIn("stopped 2 leftover process(es) of regatta/hook-guard", r.stdout)
        self.assertIn("16.2h CPU", r.stdout)
        evts = [ev for ev in self.read_queue_events() if ev.get("event") == "run-leftovers-stopped"]
        self.assertEqual(len(evts), 1)
        self.assertEqual(evts[0]["cpu_s"], 58320.0)

    def test_ended_before_run_record_proved_via_queue_and_claimed_event(self):
        """A claimed run that failed before writing run-seed-runs is still proved ended via
        queue.jsonl's claimed event + settled queue entry."""
        label = "%s.dispatch.demo.prestart.q202612261600001234561" % PREFIX
        qid = "fleet:demo--prestart"
        qlog = self.home / "Library" / "Logs" / "claude-weekly" / "queue.jsonl"
        qlog.write_text(json.dumps({"at": int(time.time()) - 60, "event": "claimed", "key": qid, "label": label}) + "\n")

        runaway = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [runaway])

        entries = {qid: {
            "state": "parked",
            "job": None,
            "repo": "demo",
            "branch": "claude/node1/2026-12-26-prestart",
            "park": {"at": int(time.time()) - 30, "reason": "failed"},
        }}
        with mock.patch.dict(os.environ, self.base_env(), clear=True):
            out = rl.sweep(entries=entries, stores_unreadable=False, recs=[], prefixes=(PREFIX,), host=HOST)
        self.assertTrue(self.wait_dead(runaway))
        self.assertTrue(any("stopped 1 leftover process(es) of demo/prestart" in ln for ln in out["lines"]))

    def test_dotted_topic_unit_and_exact_history_topic_matching(self):
        """Topics containing dots parse cleanly and Path 2 history fallback requires exact
        `<repo>.<topic>` match (never suffix-matching `foo-bar` against `bar`)."""
        now_t = int(time.time())
        stamp = "q" + time.strftime("%Y%m%d%H%M%S", time.localtime(now_t)) + "0000011"
        label_dot = "%s.dispatch.regatta.py3.13-fix.%s" % (PREFIX, stamp)
        uinfo = rl.run_unit_info("%s.service" % label_dot, (PREFIX,))
        self.assertIsNotNone(uinfo)
        self.assertEqual(uinfo["body"], "regatta.py3.13-fix")
        self.assertEqual(uinfo["repo"], "regatta")
        self.assertEqual(uinfo["topic"], "py3.13-fix")
        self.assertEqual(uinfo["run"], "regatta/py3.13-fix")

        entries_dot = {
            "fleet:regatta--py3.13-fix": {
                "state": "parked",
                "job": None,
                "repo": "/p/regatta",
                "branch": "claude/%s/2026-12-26-py3.13-fix" % HOST,
                "history": [{"host": HOST, "at": now_t, "end": now_t + 5}],
            }
        }
        ended, unread, _why, desc, _ = rl.prove_run_ended(
            label_dot, uinfo, entries_dot, False, [], [], [], HOST,
        )
        self.assertTrue(ended)
        self.assertFalse(unread)
        self.assertEqual(desc, "regatta/py3.13-fix")

        # Suffix collision: ended `foo-bar` must NOT prove `bar` ended.
        label_bar = "%s.dispatch.demo.bar.%s" % (PREFIX, stamp)
        uinfo_bar = rl.run_unit_info("%s.service" % label_bar, (PREFIX,))
        entries_foobar = {
            "fleet:demo--foo-bar": {
                "state": "parked",
                "job": None,
                "repo": "/p/demo",
                "branch": "claude/%s/2026-12-26-foo-bar" % HOST,
                "history": [{"host": HOST, "at": now_t, "end": now_t + 5}],
            }
        }
        ended_bar, unread_bar, _why, _desc, _ = rl.prove_run_ended(
            label_bar, uinfo_bar, entries_foobar, False, [], [], [], HOST,
        )
        self.assertFalse(ended_bar)
        self.assertFalse(unread_bar)

    def test_empty_confidential_scope_store_does_not_block_cleanup(self):
        """An empty fetched confidential Scope store (no remote ref yet) must not mark all stores
        unreadable and block run-end/CLI cleanup for other runs."""
        _qbare, repo = self.init_queue_home()
        # Fetch the open fleet clone once so open fleet has a cached ref.
        branch = "claude/%s/2026-12-26-scope-ok" % HOST
        r = self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        r = self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        label, qid = claimed[-1]["label"], claimed[-1]["key"]
        sid = "sid-scope-ok"
        self.assertEqual(self.run_dq("started", qid, "--label", label, "--session", sid).returncode, 0)
        self.assertEqual(
            self.run_dq("ended", "--repo", str(repo), "--branch", branch, "--session", sid,
                        "--outcome", "failed", "--cls", "job", "--code", "done", "--why", "ended").returncode,
            0,
        )
        self.write_run_record(sid, label, repo, branch, "scope-ok", queue_id=qid, ended=int(time.time()))

        # Add a confidential scope whose queue_repo is cloned with an empty bare origin (no queue ref).
        sc_origin = self.tmp / "sc-origin.git"
        sc_repo = self.tmp / "proj" / "secret-repo"
        sc_repo.mkdir(parents=True)
        env = self.base_env()
        subprocess.run(["git", "init", "--bare", "-q", str(sc_origin)], check=True, env=env)
        subprocess.run(["git", "init", "-q", str(sc_repo)], check=True, env=env)
        subprocess.run(["git", "-C", str(sc_repo), "remote", "add", "origin", str(sc_origin)], check=True, env=env)
        (self.cfg / "wharf").mkdir(parents=True, exist_ok=True)
        (self.cfg / "wharf" / "repos.json").write_text(json.dumps({
            "repos": {"secret-repo": {}},
            "scopes": {
                "qz-sealed": {
                    "confidential": True,
                    "repos": ["secret-repo"],
                    "queue_repo": "secret-repo",
                    "berths": [HOST],
                }
            },
        }), encoding="utf-8")

        runaway = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [runaway])

        res = self.run_cli("sweep")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertTrue(self.wait_dead(runaway), "empty scope store must not block open-fleet cleanup")
        self.assertIn("stopped 1 leftover process(es) of demo/scope-ok", res.stdout)

    def test_sweep_removing_sole_local_entry_stops_leftover_child(self):
        """When `_sweep` removes the sole entry in a store (`s.view()` returns `({}, None)`),
        `cur_entries` must stay `{}` instead of reverting to stale pre-op `entries`."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        env = self.base_env()
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env)
        (repo / "f.txt").write_text("hi\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "f.txt"], check=True, env=env)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, env=env)

        label = "%s.dispatch.demo.sole-end.q202612261515001234561" % PREFIX
        sid = "sid-sole"
        branch = "claude/%s/2026-12-26-sole-end" % HOST
        qid = "local=qz-sole:demo--sole-end"
        # Seed a single running non-ledger entry in a Local store whose run record is already ended
        # past SWEEP seconds ago, so `_sweep` emits a `remove` op that leaves the store empty ({}).
        ldir = self.home / "Library" / "Caches" / "run-seed" / "queue-local" / "qz-sole"
        ldir.mkdir(parents=True)
        old_end = int(time.time()) - 3600
        (ldir / "demo--sole-end.json").write_text(json.dumps({
            "id": "1",
            "state": "running",
            "repo": str(repo),
            "branch": branch,
            "running_on": HOST,
            "claimed_by": HOST,
            "claimed_at": old_end - 120,
            "job": label,
            "session": sid,
        }), encoding="utf-8")
        self.write_run_record(sid, label, repo, branch, "sole-end", queue_id=qid, ended=old_end)

        runaway = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [runaway])
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)

        sw = self.run_dq("sweep", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(sw.returncode, 0, sw.stderr + sw.stdout)
        self.assertTrue(self.wait_dead(runaway), "leftover child must be stopped once sole entry is removed")
        self.assertIn("stopped 1 leftover process(es) of demo/sole-end", sw.stdout)

    def test_sweep_without_prefix_flag_uses_configured_label_prefix(self):
        """Direct `dispatch-queue sweep` without `--prefix` merges `wharf-runs/label-prefix`
        so units using a configured non-default prefix are still reaped."""
        custom_prefix = "dev.example.claude"
        (self.cfg / "wharf-runs" / "label-prefix").write_text(custom_prefix + "\n", encoding="utf-8")
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-cfg-pref" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST).returncode, 0)
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", custom_prefix).returncode, 0)
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        label, qid = claimed[-1]["label"], claimed[-1]["key"]
        self.assertTrue(label.startswith(custom_prefix + ".dispatch."), label)
        sid = "sid-cfg-pref"
        self.assertEqual(self.run_dq("started", qid, "--label", label, "--session", sid).returncode, 0)
        self.assertEqual(
            self.run_dq("ended", "--repo", str(repo), "--branch", branch, "--session", sid,
                        "--outcome", "failed", "--cls", "job", "--code", "done", "--why", "ended").returncode,
            0,
        )
        self.write_run_record(sid, label, repo, branch, "cfg-pref", queue_id=qid, ended=int(time.time()))

        runaway = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [runaway])

        # Invoke `dispatch-queue sweep` with NO `--prefix` flag.
        sw = self.run_dq("sweep", "--launchctl", str(stub_lc))
        self.assertEqual(sw.returncode, 0, sw.stderr + sw.stdout)
        self.assertTrue(self.wait_dead(runaway), "ended run under configured prefix must be stopped without --prefix")
        self.assertIn("stopped 1 leftover process(es) of demo/cfg-pref", sw.stdout)

    def test_crashed_oom_run_without_ended_record_stopped_after_sweep_settles_died(self):
        """When a run crashes or is OOM-killed leaving an unended run-seed-runs record with a dead
        PID, `dispatch-queue sweep` settles it `died`, emits `run-died`, leaves the run record
        unstamped (for helm stalls and autofinish-run bury), and stops its runaway child."""
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-oom-die" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST).returncode, 0)
        stub_lc_ok = self.tmp / "stub-lc-ok"
        stub_lc_ok.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc_ok, 0o755)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc_ok), "--prefix", PREFIX).returncode, 0)
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        label, qid = claimed[-1]["label"], claimed[-1]["key"]
        sid = "sid-oom-die"
        self.assertEqual(self.run_dq("started", qid, "--label", label, "--session", sid).returncode, 0)

        # Spawn a short-lived process to get a guaranteed-dead PID, then write an UNENDED record.
        short = subprocess.Popen([sys.executable, "-c", "pass"])
        short.wait(timeout=5)
        rec_path = self.write_run_record(sid, label, repo, branch, "oom-die", queue_id=qid, ended=None, pid=short.pid)

        runaway = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [runaway])

        stub_lc_dead = self.tmp / "stub-lc-dead"
        stub_lc_dead.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc_dead, 0o755)
        later = self.observe_crash(stub_lc_dead, label)
        self.assertTrue(self.is_alive(runaway), "the child must survive until the queue settles the crash")
        sw = self.run_dq("sweep", "--launchctl", str(stub_lc_dead), "--prefix", PREFIX, extra_env=later)
        self.assertEqual(sw.returncode, 0, sw.stderr + sw.stdout)
        self.assertTrue(self.wait_dead(runaway), "runaway child of crashed/OOM-killed run must be stopped")
        self.assertIn("stopped 1 leftover process(es) of demo/oom-die", sw.stdout)
        rec_after = json.loads(rec_path.read_text(encoding="utf-8"))
        self.assertIsNone(rec_after.get("ended"), "sweep must not stamp ended on dead run-seed-runs record")
        died_evts = [ev for ev in self.read_queue_events() if ev.get("event") == "run-died" and ev.get("job") == label]
        self.assertEqual(len(died_evts), 1, died_evts)

    def test_dead_vendor_record_not_stamped_ended_and_live_turn_pid_protected(self):
        """Unended dead vendor records are proved ended via `run-died` when all recorded processes
        are dead, while any live `turn_pid` keeps the run protected."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True, exist_ok=True)
        now_t = int(time.time())
        stamp = "q" + time.strftime("%Y%m%d%H%M%S", time.localtime(now_t - 30)) + "1234561"
        label = "%s.dispatch.demo.vend-die.%s" % (PREFIX, stamp)
        qid = "fleet:demo--vend-die"
        branch = "claude/%s/2026-12-26-vend-die" % HOST

        short = subprocess.Popen([sys.executable, "-c", "pass"])
        short.wait(timeout=5)
        live_turn = self.spawn_detached()

        rec_v = self.write_run_record("sid-vdead", label, repo, branch, "vend-die", queue_id=qid, ended=None, pid=short.pid)
        data_v = json.loads(rec_v.read_text(encoding="utf-8"))
        data_v["mode"] = "vendor"
        data_v["turn_pid"] = short.pid
        rec_v.write_text(json.dumps(data_v), encoding="utf-8")

        rec_t = self.write_run_record("sid-tlive", label, repo, branch, "vend-die", queue_id=qid, ended=None, pid=short.pid)
        data_t = json.loads(rec_t.read_text(encoding="utf-8"))
        data_t["turn_pid"] = live_turn
        rec_t.write_text(json.dumps(data_t), encoding="utf-8")

        # `prove_run_ended` protects a record with a live `turn_pid`, and proves end when all are dead.
        uinfo = rl.run_unit_info("%s.service" % label, (PREFIX,))
        evs = [
            {"at": now_t - 30, "event": "claimed", "key": qid, "label": label, "host": HOST},
            {"at": now_t - 5, "event": "run-died", "key": qid, "job": label, "result": "queued", "host": HOST},
        ]
        with mock.patch.dict(os.environ, self.base_env(), clear=True):
            ended_live, unread_live, _w1, _d1, _m1 = rl.prove_run_ended(
                label, uinfo, {}, False, [data_t], [], evs, HOST,
            )
            ended_dead, unread_dead, _w2, _d2, _m2 = rl.prove_run_ended(
                label, uinfo, {}, False, [data_v], [], evs, HOST,
            )
        self.assertFalse(ended_live, "live turn_pid must prevent prove_run_ended from marking run ended")
        self.assertFalse(unread_live)
        self.assertTrue(ended_dead, "unended dead vendor record with settled run-died must still prove end")
        self.assertFalse(unread_dead)

    def test_crashed_claude_build_after_sweep_preserves_helm_stalls_classification(self):
        """After `dispatch-queue sweep` settles a crashed Claude build `died`, `helm/bin/stalls.py`
        still classifies both guarded and unguarded builds as `S1 retry` (never silently dropped
        or downgraded to `unsure`)."""
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-crash-stalls" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST).returncode, 0)
        stub_lc_ok = self.tmp / "stub-lc-ok"
        stub_lc_ok.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc_ok, 0o755)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc_ok), "--prefix", PREFIX).returncode, 0)
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        label, qid = claimed[-1]["label"], claimed[-1]["key"]
        sid = "sid-crash-stalls"
        self.assertEqual(self.run_dq("started", qid, "--label", label, "--session", sid).returncode, 0)

        short = subprocess.Popen([sys.executable, "-c", "pass"])
        short.wait(timeout=5)
        rec_path = self.write_run_record(sid, label, repo, branch, "crash-stalls", queue_id=qid, ended=None, pid=short.pid)

        stub_lc_dead = self.tmp / "stub-lc-dead"
        stub_lc_dead.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc_dead, 0o755)
        later = self.observe_crash(stub_lc_dead, label)
        sw = self.run_dq("sweep", "--launchctl", str(stub_lc_dead), "--prefix", PREFIX, extra_env=later)
        self.assertEqual(sw.returncode, 0, sw.stderr + sw.stdout)

        rec_after = json.loads(rec_path.read_text(encoding="utf-8"))
        self.assertIsNone(rec_after.get("ended"))

        helm_bin = MOD.parent / "helm" / "bin"
        driver = (
            "import json, sys, time\n"
            "from unittest import mock\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import stalls\n"
            "rec = json.loads(open(sys.argv[2], encoding='utf-8').read())\n"
            "host = sys.argv[3]\n"
            "now_t = time.time()\n"
            "out = {}\n"
            "for tag, guarded in (('guarded', True), ('unguarded', False)):\n"
            "    sid = rec['session']\n"
            "    view = {\n"
            "        'raw': {sid: rec},\n"
            "        'records': {sid: {'branch': True, 'alive': False, 'watcher': False, 'status': {'state': 'idle', 'last_message': ''}}},\n"
            "    }\n"
            "    with mock.patch.object(stalls.helmlib, 'guard_unread_safe', return_value=False), \\\n"
            "         mock.patch.object(stalls.helmlib, 'guarded', return_value=guarded), \\\n"
            "         mock.patch.object(stalls.helmlib, 'stall_branch_landed', return_value=''):\n"
            "        st_list, un_list = stalls.judge_runs(host, view, [(host, sid, rec)], set(), set(), now_t)\n"
            "    out[tag] = {\n"
            "        'stalls': [(x.get('class'), x.get('action'), x.get('rule')) for x in st_list],\n"
            "        'unsure': [(x.get('class'), x.get('action'), x.get('rule')) for x in un_list],\n"
            "    }\n"
            "print('STALLS_OUT ' + json.dumps(out, sort_keys=True))\n"
        )
        res = subprocess.run(
            [sys.executable, "-B", "-c", driver, str(helm_bin), str(rec_path), HOST],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, env=self.base_env(),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        lines = [ln for ln in res.stdout.splitlines() if ln.startswith("STALLS_OUT ")]
        self.assertEqual(len(lines), 1, res.stdout)
        parsed = json.loads(lines[0][len("STALLS_OUT "):])
        self.assertEqual(parsed["guarded"]["stalls"], [["S1", "retry", "gone, guarded — not read"]])
        self.assertEqual(parsed["guarded"]["unsure"], [])
        self.assertEqual(parsed["unguarded"]["stalls"], [["S1", "retry", "gone without an end"]])
        self.assertEqual(parsed["unguarded"]["unsure"], [])

    def test_crashed_queued_finish_after_sweep_preserves_autofinish_bury_and_retry(self):
        """After `dispatch-queue sweep` settles a crashed queued finish `died`, `autofinish-run`
        `dead()`/`bury()`/`refusal()` still immediately recognizes death, records `outcome='died'`
        with `gate=None`, and allows a same-tip retry for both partial-reply and no-reply crashes."""
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-fin-die" % HOST
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", branch], check=True, env=self.base_env())
        (repo / "work.txt").write_text("work\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "work.txt"], check=True, env=self.base_env())
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "work"], check=True, env=self.base_env())
        tip = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, env=self.base_env()
        ).stdout.strip()
        (repo / ".git" / "claude").mkdir(parents=True, exist_ok=True)

        # Seed a running queued finish directly in a Local store and settle it via `_sweep`.
        qlocal = self.home / "Library" / "Caches" / "run-seed" / "queue-local" / "qz-fin"
        qlocal.mkdir(parents=True, exist_ok=True)
        label = "%s.dispatch.demo.fin-die.q202612261800001234561" % PREFIX
        qid = "local=qz-fin:demo--fin-die"
        sid = "sid-fin-die"
        t0 = int(time.time()) - 120
        (qlocal / "demo--fin-die.json").write_text(json.dumps({
            "id": "fin-1",
            "kind": "finish",
            "state": "running",
            "repo": str(repo),
            "branch": branch,
            "tip": tip,
            "running_on": HOST,
            "claimed_by": HOST,
            "claimed_at": t0,
            "job": label,
            "session": sid,
        }), encoding="utf-8")

        short = subprocess.Popen([sys.executable, "-c", "pass"])
        short.wait(timeout=5)
        rec_path = self.write_run_record(sid, label, repo, branch, "fin-die", queue_id=qid, ended=None, pid=short.pid, wt=repo)
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        rec["watcher"] = short.pid
        rec_path.write_text(json.dumps(rec), encoding="utf-8")

        stub_lc_dead = self.tmp / "stub-lc-dead"
        stub_lc_dead.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc_dead, 0o755)
        later = self.observe_crash(stub_lc_dead, label)
        sw = self.run_dq("sweep", "--launchctl", str(stub_lc_dead), "--prefix", PREFIX, extra_env=later)
        self.assertEqual(sw.returncode, 0, sw.stderr + sw.stdout)
        self.assertIsNone(json.loads(rec_path.read_text(encoding="utf-8")).get("ended"))

        driver = (
            "import datetime, importlib.machinery, importlib.util, json, sys, types\n"
            "from pathlib import Path\n"
            "from unittest import mock\n"
            "loader = importlib.machinery.SourceFileLoader('af_run', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('af_run', loader)\n"
            "af = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(af)\n"
            "repo, branch, tip, sid, host = Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]\n"
            "state_dir = repo / '.git' / 'claude'\n"
            "started_dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=60)\n"
            "started_iso = started_dt.isoformat(timespec='seconds')\n"
            "now_60 = started_dt.timestamp() + 60\n"
            "out = {}\n"
            "for tag, reply in (('partial', 'working on finish...'), ('empty', '')):\n"
            "    t = types.SimpleNamespace(\n"
            "        path=str(repo), wt=repo, top=repo, git_dir=repo / '.git', common=str(repo / '.git'), state_dir=state_dir,\n"
            "        repo='demo', branch=branch, topic='fin-die', tip=tip, key='demo--fin-die',\n"
            "    )\n"
            "    st = {'session': sid, 'started': started_iso, 'tip': tip, 'host': host, 'by': 'sweep'}\n"
            "    af.write_state(t, st)\n"
            "    why = af.dead(t, st, now=now_60, state_dir=state_dir, apply=False)\n"
            "    with mock.patch.object(af, 'comment', return_value=(None, 'no comment')), \\\n"
            "         mock.patch.object(af, 'tail_lines', return_value=([reply] if reply else [])), \\\n"
            "         mock.patch.object(af, 'checked_lander_entry', return_value=(None, None)):\n"
            "        af.bury(t, why)\n"
            "        after = af.read_state(t)\n"
            "        ref = af.refusal(t, after, by='sweep')\n"
            "    out[tag] = {\n"
            "        'dead_60': why,\n"
            "        'outcome': after.get('outcome'),\n"
            "        'gate': after.get('gate'),\n"
            "        'refusal': None if ref is None else str(ref),\n"
            "    }\n"
            "print('AF_OUT ' + json.dumps(out, sort_keys=True))\n"
        )
        res = subprocess.run(
            [sys.executable, "-B", "-c", driver, str(BIN / "autofinish-run"), str(repo), branch, tip, sid, HOST],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            env=dict(self.base_env(), AUTOFINISH_HOST=HOST),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        lines = [ln for ln in res.stdout.splitlines() if ln.startswith("AF_OUT ")]
        self.assertEqual(len(lines), 1, res.stdout)
        parsed = json.loads(lines[0][len("AF_OUT "):])
        for tag in ("partial", "empty"):
            # the word of the run record itself: "no dispatch record" would mean dead() never found it
            self.assertIn("dispatch wrote no end", parsed[tag]["dead_60"] or "", "%s: dead() must detect crash at 60s" % tag)
            self.assertEqual(parsed[tag]["outcome"], "died", "%s: bury() must record outcome=died" % tag)
            self.assertIsNone(parsed[tag]["gate"], "%s: bury() must leave gate=None" % tag)
            self.assertIsNone(parsed[tag]["refusal"], "%s: refusal() must allow same-tip retry" % tag)

    def test_stale_reused_pids_in_ended_record_and_waiter_do_not_block_cleanup(self):
        """A runaway bash process reusing a PID from an ended run record (mismatched proc_start)
        or a stale autofinish-waiter.json (mismatched start or superseded/ended autofinish.json)
        must not silently block cleanup."""
        wt = self.tmp / "proj" / "demo-reuse"
        (wt / ".git" / "claude").mkdir(parents=True)
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True, exist_ok=True)
        label = "%s.dispatch.demo.pid-reuse.202612261900" % PREFIX

        runaway = self.spawn_detached()
        self.write_proc(runaway, "bash", ["bash", "-c", "sleep 60"], starttime=9001)
        rec_path = self.write_run_record(
            "sid-reuse", label, repo, "claude/%s/2026-12-26-pid-reuse" % HOST, "pid-reuse",
            ended=int(time.time()) - 60, wt=wt, pid=runaway,
        )
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        rec["proc_start"] = "Mon Jan 01 00:00:00 2001"
        rec["watcher"] = runaway
        rec["watcher_start"] = "Mon Jan 01 00:00:00 2001"
        rec_path.write_text(json.dumps(rec), encoding="utf-8")

        # Stale autofinish-waiter.json whose session was superseded by a newer ended autofinish.json
        (wt / ".git" / "claude" / "autofinish-waiter.json").write_text(
            json.dumps({"pid": runaway, "session": "sid-old-fin", "start": "Mon Jan 01 00:00:00 2001"}),
            encoding="utf-8",
        )
        (wt / ".git" / "claude" / "autofinish.json").write_text(
            json.dumps({"session": "sid-new-fin", "ended": "2026-12-26T19:05:00Z"}),
            encoding="utf-8",
        )
        # Stale unended harness-runs record whose recorded PID was reused by the runaway child
        hdir = self.home / "Library" / "Logs" / "claude-weekly" / "harness-runs"
        hdir.mkdir(parents=True, exist_ok=True)
        (hdir / "codex-stale.json").write_text(
            json.dumps({"pid": runaway, "proc_start": "Mon Jan 01 00:00:00 2001",
                        "wrapper": runaway, "wrapper_start": "Mon Jan 01 00:00:00 2001"}),
            encoding="utf-8",
        )

        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [runaway])

        r = self.run_cli("sweep", proc_override=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.wait_dead(runaway), "reused PID from ended record/stale waiter must be stopped")
        self.assertIn("stopped 1 leftover process(es) of demo/pid-reuse", r.stdout)

    def test_probe_topic_and_queued_probe_suffix_do_not_drop_or_collide(self):
        """`run_unit_info` strips `.probe` only on one-shot `<12-digit>` labels with a real topic
        before `.probe`, keeping topic `probe` runs and preventing queued `foo.probe` collisions."""
        now_t = int(time.time())
        qstamp = "q" + time.strftime("%Y%m%d%H%M%S", time.localtime(now_t)) + "0000011"

        u_qprobe = rl.run_unit_info("%s.dispatch.regatta.probe.%s.service" % (PREFIX, qstamp), (PREFIX,))
        self.assertIsNotNone(u_qprobe)
        self.assertEqual((u_qprobe["repo"], u_qprobe["topic"], u_qprobe["body"]), ("regatta", "probe", "regatta.probe"))

        u_12probe = rl.run_unit_info("%s.dispatch.regatta.probe.202612261200.service" % PREFIX, (PREFIX,))
        self.assertIsNotNone(u_12probe)
        self.assertEqual((u_12probe["repo"], u_12probe["topic"], u_12probe["body"]), ("regatta", "probe", "regatta.probe"))

        u_12sub = rl.run_unit_info("%s.dispatch.regatta.foo.probe.202612261200.service" % PREFIX, (PREFIX,))
        self.assertIsNotNone(u_12sub)
        self.assertEqual((u_12sub["repo"], u_12sub["topic"], u_12sub["body"]), ("regatta", "foo", "regatta.foo"))

        label_qsub = "%s.dispatch.regatta.foo.probe.%s" % (PREFIX, qstamp)
        u_qsub = rl.run_unit_info("%s.service" % label_qsub, (PREFIX,))
        self.assertIsNotNone(u_qsub)
        self.assertEqual((u_qsub["repo"], u_qsub["topic"], u_qsub["body"]), ("regatta", "foo.probe", "regatta.foo.probe"))

        # Unrelated ended `regatta/foo` history must NOT prove queued `regatta/foo.probe` ended.
        entries_foo = {
            "fleet:regatta--foo": {
                "state": "parked",
                "job": None,
                "repo": "/p/regatta",
                "branch": "claude/%s/2026-12-26-foo" % HOST,
                "history": [{"host": HOST, "at": now_t, "end": now_t + 5}],
            }
        }
        ended, unread, _why, _desc, _ = rl.prove_run_ended(
            label_qsub, u_qsub, entries_foo, False, [], [], [], HOST,
        )
        self.assertFalse(ended, "ended regatta/foo must not collide with queued regatta/foo.probe")
        self.assertFalse(unread)

    def test_delayed_claim_and_fire_end_events_prove_run_ended(self):
        """Real queue transitions with a >= 2s claim delay (`claimed_ev.at = t0 + 3`), plus
        non-ledger `failed`, `host_fail_capped` `refused`, `vendor-fallback`, `arm-redraw`,
        `vendor-ask-park`, and `reservation-expired` events, all positively prove the claim ended,
        while stale pre-claim snapshots and offline/rejected events still do not."""
        t0 = int(time.time()) - 20
        stamp = "q" + time.strftime("%Y%m%d%H%M%S", time.localtime(t0)) + "1234561"
        label = "%s.dispatch.demo.delayed.%s" % (PREFIX, stamp)
        uinfo = rl.run_unit_info("%s.service" % label, (PREFIX,))
        qid = "fleet:demo--delayed"

        # 1. With claimed_ev logged 3s after t0 (both with `claimed_at=t0` and without it for older logs):
        #    history attempt started at t0 and ended at t0 + 4 (or t0 + 2) proves end!
        for tag, cev in (
            ("with claimed_at", {"at": t0 + 3, "claimed_at": t0, "event": "claimed", "key": qid, "label": label, "host": HOST}),
            ("legacy without claimed_at", {"at": t0 + 3, "event": "claimed", "key": qid, "label": label, "host": HOST}),
        ):
            for case, ent in (
                ("ledger failed wait", {"state": "queued", "job": None, "history": [{"host": HOST, "at": t0, "end": t0 + 4, "cls": "wait"}]}),
                ("ledger failed arm", {"state": "queued", "job": None, "history": [{"host": HOST, "at": t0, "end": t0 + 4, "cls": "arm"}]}),
                ("pinned failed host", {"state": "queued", "job": None, "host": HOST, "history": [{"host": HOST, "at": t0, "end": t0 + 4, "cls": "host"}]}),
                ("pinned expire-reservation", {"state": "queued", "job": None, "host": HOST, "history": [{"host": HOST, "at": t0, "end": t0 + 2, "cls": "lost"}]}),
                ("queued fallback_at", {"state": "queued", "job": None, "fallback_at": t0 + 2}),
                ("queued redrawn_at", {"state": "queued", "job": None, "redrawn_at": t0 + 2}),
                ("queued redraw_owed_at", {"state": "queued", "job": None, "redraw_owed_at": t0 + 2}),
                ("queued handed_back_at", {"state": "queued", "job": None, "handed_back_at": {HOST: t0 + 2}}),
                ("queued requeued_at", {"state": "queued", "job": None, "requeued_at": t0 + 2}),
            ):
                e_full = dict(ent, repo="demo", branch="claude/%s/2026-12-26-delayed" % HOST)
                ended, unread, _w, _d, _ = rl.prove_run_ended(label, uinfo, {qid: e_full}, False, [], [], [cev], HOST)
                self.assertTrue(ended, "%s (%s) must prove delayed claim ended" % (case, tag))
                self.assertFalse(unread)

            # Negative controls: stale pre-claim attempt (t0-40..t0-35 or t0-4..t0) and future not_before still rejected.
            stale = {qid: {
                "state": "queued", "job": None, "not_before": t0 + 600,
                "fallback_at": t0 - 10, "handed_back_at": {HOST: t0},
                "history": [{"host": HOST, "at": t0 - 40, "end": t0 - 35}, {"host": HOST, "at": t0 - 4, "end": t0}],
                "repo": "demo", "branch": "claude/%s/2026-12-26-delayed" % HOST,
            }}
            ended_s, unread_s, _w, _d, _ = rl.prove_run_ended(label, uinfo, stale, False, [], [], [cev], HOST)
            self.assertFalse(ended_s, "stale pre-claim snapshot must stay rejected (%s)" % tag)
            self.assertFalse(unread_s)

        # 2. Real `dispatch-queue` emitters for `end_claim` (failed), `cmd_fire` (host_fail_capped
        #    refused, vendor-fallback, --arm-dead, --park-ask), and `_claim` (`claimed_at`) + `_sweep`
        #    (`reservation-expired`): verify queue.jsonl carries `job`/`result`/`offline` and proves end.
        _qbare, repo = self.init_queue_home()
        stub_lc = self.tmp / "stub-lc-em"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)

        driver = (
            "import importlib.machinery, importlib.util, json, sys, types\n"
            "loader = importlib.machinery.SourceFileLoader('dq_em', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('dq_em', loader)\n"
            "dq = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(dq)\n"
            "sys.path.insert(0, sys.argv[2])\n"
            "import run_leftovers as rl\n"
            "repo, host, prefix = sys.argv[3], sys.argv[4], sys.argv[5]\n"
            "s = dq.Local('emtest')\n"
            "t0 = dq.now() - 10\n"
            "results = {}\n"
            "def run_case(name, entry, fire_args, expect_rc=0):\n"
            "    k = 'demo--' + name\n"
            "    qid = s.name + ':' + k\n"
            "    lbl = '%s.dispatch.demo.%s.q%s0000011' % (prefix, name, dq.time.strftime('%Y%m%d%H%M%S', dq.time.localtime(t0)))\n"
            "    e = dict(entry, id='id-' + name, state='claimed', claimed_by=host, running_on=host, claimed_at=t0, job=lbl,\n"
            "             repo=repo, branch='claude/%s/2026-12-26-%s' % (host, name))\n"
            "    s.do([{'op': 'put', 'key': k, 'entry': e}], 'seed')\n"
            "    qlog = dq.logdir() / 'queue.jsonl'\n"
            "    qlog.parent.mkdir(parents=True, exist_ok=True)\n"
            "    with open(qlog, 'a', encoding='utf-8') as f:\n"
            "        f.write(json.dumps({'at': t0 + 3, 'claimed_at': t0, 'event': 'claimed', 'key': qid, 'label': lbl, 'host': host}) + '\\n')\n"
            "    rc = dq.main(fire_args + [qid, '--label', lbl, '--host', host, '--prefix', prefix])\n"
            "    evs = [json.loads(ln) for ln in qlog.read_text(encoding='utf-8').splitlines() if ln.strip()]\n"
            "    ents = {'%s:%s' % (s.name, ek): ev for ek, ev in s.entries().items()}\n"
            "    uinfo = rl.run_unit_info(lbl + '.service', (prefix,))\n"
            "    ended, unread, why, _desc, _m = rl.prove_run_ended(lbl, uinfo, ents, False, [], [], evs, host)\n"
            "    ev_hit = rl._post_claim_end_event(evs[-1:], qid, lbl)\n"
            "    results[name] = [rc == expect_rc, ended, unread, why, ev_hit is not None, ents.get(qid, {}).get('state') != 'claimed']\n"
            "run_case('nl-fail', {}, ['failed', '--why', 'bad brief'])\n"
            "run_case('nl-hcap', {'host_fails': dq.HOST_FAIL_CAP - 1}, ['refused', '--host-failure', '--why', 'broken'], expect_rc=3)\n"
            "run_case('nl-vfb', {'env': {'DISPATCH_ARM': 'gpt-big:5:2026-12-26:1'}}, ['vendor-fallback', '--why', 'fallback'])\n"
            "run_case('nl-armdead', {'env': {'DISPATCH_ARM': 'gpt-big:5:2026-12-26:1'}}, ['vendor-fallback', '--arm-dead', 'gpt-big:5:2026-12-26:1', '--why', 'dead'])\n"
            "run_case('nl-askpark', {'env': {'DISPATCH_ARM': 'gpt-big:5:2026-12-26:1'}}, ['vendor-fallback', '--park-ask', '--why', 'open for the owner: docs/x.md D1'])\n"
            "print('EM_RESULTS ' + json.dumps(results, sort_keys=True))\n"
        )
        res = subprocess.run(
            [sys.executable, "-B", "-c", driver, str(BIN / "dispatch-queue"), str(LIB), str(repo), HOST, PREFIX],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=self.base_env(),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        em_lines = [ln for ln in res.stdout.splitlines() if ln.startswith("EM_RESULTS ")]
        self.assertEqual(len(em_lines), 1, res.stdout)
        em = json.loads(em_lines[0][len("EM_RESULTS "):])
        for name, (rc_ok, ended, unread, why, ev_ok, moved) in em.items():
            self.assertTrue(rc_ok, "%s unexpected exit code: %s" % (name, em[name]))
            self.assertTrue(moved, "%s entry should no longer be claimed: %s" % (name, em[name]))
            self.assertTrue(ev_ok, "%s must emit matching settled queue.jsonl event: %s" % (name, em[name]))
            self.assertTrue(ended, "%s must prove run ended: %s" % (name, why))
            self.assertFalse(unread, "%s must not be unread: %s" % (name, why))

        # Verify real `dispatch-queue claim` records `claimed_at` on its `claimed` event.
        br = "claude/%s/2026-12-26-claim-ts" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", br, "--host", HOST).returncode, 0)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX).returncode, 0)
        c_evs = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed" and ev.get("key", "").endswith("--claim-ts")]
        self.assertTrue(c_evs and isinstance(c_evs[-1].get("claimed_at"), int) and c_evs[-1]["claimed_at"] > 0, c_evs)

        # Verify `reservation-expired` event matching label proves end, while rejected/offline does not.
        cev_exp = {"at": t0 + 3, "claimed_at": t0, "event": "claimed", "key": qid, "label": label, "host": HOST}
        ev_exp_ok = {"at": t0 + 10, "event": "reservation-expired", "key": qid, "job": label, "result": "queued", "host": HOST}
        ev_exp_bad = {"at": t0 + 10, "event": "reservation-expired", "key": qid, "job": label, "result": "not expired", "host": HOST}
        ev_vfb_off = {"at": t0 + 10, "event": "vendor-fallback", "key": qid, "job": label, "result": "set", "offline": True, "host": HOST}
        self.assertTrue(rl.prove_run_ended(label, uinfo, {}, False, [], [], [cev_exp, ev_exp_ok], HOST)[0])
        self.assertFalse(rl.prove_run_ended(label, uinfo, {}, False, [], [], [cev_exp, ev_exp_bad], HOST)[0])
        self.assertFalse(rl.prove_run_ended(label, uinfo, {}, False, [], [], [cev_exp, ev_vfb_off], HOST)[0])


class InactiveUnitLiveSessionKept(BaseCase):
    def test_inactive_unit_with_live_queue_and_session_loses_nothing(self):
        """A run whose unit is inactive while its session is live loses neither session nor child."""
        repo = self.tmp / "proj" / "regatta"
        repo.mkdir(parents=True)
        label = "%s.dispatch.regatta.jev-gates.q202612261600001111111" % PREFIX
        qid = "fleet:regatta--jev-gates"
        self.write_run_record("sid-live", label, repo, "claude/%s/2026-12-26-jev-gates" % HOST,
                              "jev-gates", queue_id=qid, ended=None)

        sess_pid = self.spawn_detached()
        child_pid = self.spawn_detached()
        self.write_proc(sess_pid, "claude", ["/usr/local/bin/claude", "-p", "work"], starttime=601)
        self.write_proc(child_pid, "bash", ["bash", "-c", "sleep 60"], starttime=602)
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [sess_pid, child_pid])

        entries = {qid: {"state": "running", "job": label, "running_on": HOST, "session": "sid-live"}}
        recs = [json.loads(self.run_record_path("sid-live", repo, "jev-gates").read_text())]
        with mock.patch.dict(os.environ, self.base_env(proc_override=True), clear=True):
            out = rl.sweep(entries=entries, stores_unreadable=False, recs=recs, prefixes=(PREFIX,), host=HOST)
        self.assertTrue(self.is_alive(sess_pid), "live claude session must survive")
        self.assertTrue(self.is_alive(child_pid), "live session's child must survive")
        self.assertFalse(any(r.get("action") == "stopped" for r in out["results"]))

    def test_inactive_unit_keeps_all_session_kinds_even_if_queue_ended(self):
        """Even if the queue says ended, any live claude, codex, agy, gemini, or screen/SCREEN
        process (including Linux native versioned paths, packaged npm paths, and /proc/pid/exe)
        protects the whole cgroup, while a shell `-c` mentioning those strings is still stopped."""
        cases = [
            ("claude", "claude", ["/usr/local/bin/claude"], None),
            ("claude-ver-arg", "2.1.357", ["/opt/u/.local/share/claude/versions/2.1.357", "-p", "hi"], None),
            ("claude-ver-exe", "2.1.357", ["2.1.357", "-p", "hi"], "/opt/u/.local/share/claude/versions/2.1.357"),
            ("claude-code", "claude-code", ["claude-code"], None),
            ("codex", "codex", ["/usr/local/bin/codex", "exec"], None),
            ("codex-cli", "codex-cli", ["codex-cli"], None),
            ("codex-npm", "node", ["node", "/usr/lib/node_modules/@openai/codex/cli.js"], None),
            ("agy", "exe", ["/opt/bin/agy", "--mode", "auto"], None),
            ("agy-cli-pkg", "node", ["node", "/opt/antigravity-cli/cli.js"], None),
            ("gemini", "gemini", ["gemini"], None),
            ("gemini-pkg", "node", ["node", "/usr/lib/@google/gemini-cli/cli.js"], None),
            ("screen", "SCREEN", ["SCREEN", "-U", "-dmS", "run-demo-t"], None),
            ("tmux", "tmux: server", ["tmux", "new-session", "-d"], None),
        ]
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        for idx, (tag, comm, argv, exe_target) in enumerate(cases):
            label = "%s.dispatch.demo.live-%s.2026122616%02d" % (PREFIX, tag, idx)
            self.write_run_record("sid-%s" % tag, label, repo, "claude/%s/2026-12-26-live-%s" % (HOST, tag),
                                  "live-%s" % tag, ended=int(time.time()))
            spid = self.spawn_detached()
            cpid = self.spawn_detached()
            pdir = self.write_proc(spid, comm, argv, starttime=700 + idx * 2)
            if exe_target is not None:
                self.write_proc_exe(pdir, exe_target)
            self.write_proc(cpid, "bash", ["bash", "-c", "sleep 60"], starttime=701 + idx * 2)
            self.set_unit_state(label, active="inactive")
            self.make_unit_cgroup("%s.service" % label, [spid, cpid])

            r = self.run_cli("sweep", proc_override=True)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertTrue(self.is_alive(spid), "%s session process must survive" % tag)
            self.assertTrue(self.is_alive(cpid), "%s sibling process must survive" % tag)
            self.assertIn("its run ended, but session pid %d is still in the group" % spid, r.stdout)
            self.assertNotIn("stopped ", r.stdout)
            shutil.rmtree(self.app_slice / ("%s.service" % label))

        # Control: a bash -c snippet mentioning `/claude/versions/` is NOT a session and is stopped.
        label_ctrl = "%s.dispatch.demo.not-sess.202612261699" % PREFIX
        self.write_run_record("sid-ctrl", label_ctrl, repo, "claude/%s/2026-12-26-not-sess" % HOST,
                              "not-sess", ended=int(time.time()))
        ctrl_pid = self.spawn_detached()
        self.write_proc(ctrl_pid, "bash", ["bash", "-c", "echo /claude/versions/2.1.357; sleep 60"], starttime=799)
        self.set_unit_state(label_ctrl, active="inactive")
        self.make_unit_cgroup("%s.service" % label_ctrl, [ctrl_pid])
        rc = self.run_cli("sweep", proc_override=True)
        self.assertEqual(rc.returncode, 0, rc.stderr + rc.stdout)
        self.assertTrue(self.wait_dead(ctrl_pid))
        self.assertIn("stopped 1 leftover process(es) of demo/not-sess", rc.stdout)

    def test_same_second_pre_claim_end_event_does_not_prove_new_claim_ended(self):
        """A `refused` event at second T before a `claimed` event at the same second T must not
        prove the newer claim ended."""
        label = "%s.dispatch.demo.reuse.q202612261620001234561" % PREFIX
        uinfo = rl.run_unit_info("%s.service" % label, (PREFIX,))
        qid = "fleet:demo--reuse"
        t = 1766766000
        events = [
            {"at": t, "event": "refused", "key": qid, "host": HOST},
            {"at": t, "event": "claimed", "key": qid, "label": label, "host": HOST},
        ]
        ended, unread, _why, _desc, _ = rl.prove_run_ended(
            label, uinfo, {}, False, [], [], events, HOST,
        )
        self.assertFalse(ended, "pre-claim end event in the same second must not prove end")
        self.assertFalse(unread)

    def test_stale_pre_claim_snapshot_does_not_prove_fresh_claim_ended(self):
        """Path 2 must not prove a freshly claimed run ended against stale pre-claim queued,
        older-running, prior-done, prior-attempt history (within 120s), or foreign/unlabeled/rejected
        queue.jsonl events, while still proving genuinely post-claim transitions."""
        now_t = int(time.time())
        stamp_new = "q" + time.strftime("%Y%m%d%H%M%S", time.localtime(now_t)) + "1234562"
        stamp_old = "q" + time.strftime("%Y%m%d%H%M%S", time.localtime(now_t - 40)) + "1234561"
        stamp_newer = "q" + time.strftime("%Y%m%d%H%M%S", time.localtime(now_t + 30)) + "1234563"
        label = "%s.dispatch.demo.feat.%s" % (PREFIX, stamp_new)
        uinfo = rl.run_unit_info("%s.service" % label, (PREFIX,))
        qid = "fleet:demo--feat"
        claimed_ev = [{"at": now_t, "event": "claimed", "key": qid, "label": label, "host": HOST}]

        # Stale pre-claim queued snapshot (including a future `not_before` retry deadline from prior backoff)
        stale_queued = {qid: {
            "state": "queued", "queued_at": now_t - 60, "not_before": now_t + 570,
            "repo": "demo", "branch": "claude/n/2026-12-26-feat",
        }}
        ended, unread, _w, _d, _ = rl.prove_run_ended(label, uinfo, stale_queued, False, [], [], claimed_ev, HOST)
        self.assertFalse(ended, "stale pre-claim queued entry (even with future not_before) must not prove fresh claim ended")
        self.assertFalse(unread)

        # Stale older running job
        older_job = "%s.dispatch.demo.feat.%s" % (PREFIX, stamp_old)
        stale_running = {qid: {
            "state": "running", "job": older_job, "claimed_at": now_t - 40,
            "repo": "demo", "branch": "claude/n/2026-12-26-feat",
        }}
        ended, unread, _w, _d, _ = rl.prove_run_ended(label, uinfo, stale_running, False, [], [], claimed_ev, HOST)
        self.assertFalse(ended, "older running job must not prove newer claim ended")
        self.assertFalse(unread)

        # Stale prior done entry with Attempt 1 at T-40..T-35 (within 120s of T!) and T-4..T —
        # must fail BOTH with claimed_ev present AND with claimed_ev absent.
        stale_done = {qid: {
            "state": "done", "ended_at": now_t, "done_at": now_t,
            "history": [
                {"host": HOST, "at": now_t - 40, "end": now_t - 35},
                {"host": HOST, "at": now_t - 4, "end": now_t},
                {"host": HOST, "at": "bad-ts", "end": True},
                {"host": HOST, "at": float("inf"), "end": float("inf")},
            ],
            "repo": "demo", "branch": "claude/n/2026-12-26-feat",
        }}
        for evs, tag in ((claimed_ev, "with claimed_ev"), ([], "without claimed_ev")):
            ended, unread, _w, _d, _ = rl.prove_run_ended(label, uinfo, stale_done, False, [], [], evs, HOST)
            self.assertFalse(ended, "prior/same-second attempt must not prove claim at T ended (%s)" % tag)
            self.assertFalse(unread)

        # Same-second stale queued snapshot (freed_at / refused_by == claim_t) and non-numeric/bool/inf fields
        for bad_ent, tag in (
            ({"state": "queued", "freed_at": now_t, "refused_by": {HOST: now_t}}, "same-second queued"),
            ({"state": "parked", "park": {"at": True}, "ended_at": "bad", "done_at": float("inf")}, "non-numeric/bool/inf"),
            ({"state": "running", "job": "%s.dispatch.demo.feat.%s" % (PREFIX, stamp_newer),
              "claimed_at": now_t, "claimed_by": "other-tz-host"}, "cross-host same-second live"),
        ):
            e_full = dict(bad_ent, repo="demo", branch="claude/n/2026-12-26-feat")
            ended, unread, _w, _d, _ = rl.prove_run_ended(label, uinfo, {qid: e_full}, False, [], [], claimed_ev, HOST)
            self.assertFalse(ended, "%s must not prove fresh claim ended" % tag)
            self.assertFalse(unread)

        # Foreign job event, rejected CAS result, offline/outbox event, and unlabeled event must NOT prove newer claim ended.
        for bad_ev, tag in (
            ({"at": now_t + 1, "event": "obsolete-claim-stopped", "key": qid, "job": older_job}, "foreign job"),
            ({"at": now_t + 1, "event": "ended", "key": qid, "job": label, "result": "moved"}, "rejected CAS"),
            ({"at": now_t + 1, "event": "ended", "key": qid, "job": label, "result": "removed", "offline": True}, "offline outbox"),
            ({"at": now_t + 1, "event": "refused", "key": qid}, "unlabeled refused"),
        ):
            ended, unread, _w, _d, _ = rl.prove_run_ended(
                label, uinfo, stale_queued, False, [], [], claimed_ev + [bad_ev], HOST,
            )
            self.assertFalse(ended, "%s must not prove fresh claim ended" % tag)
            self.assertFalse(unread)

        # Positive controls: genuinely post-claim transitions and matching settled events DO prove end.
        newer_job = "%s.dispatch.demo.feat.%s" % (PREFIX, stamp_newer)
        for desc, ent in (
            ("newer live job", {"state": "running", "job": newer_job, "claimed_at": now_t + 30}),
            ("post-claim park", {"state": "parked", "job": None, "park": {"at": now_t + 5, "reason": "failed"}}),
            ("post-claim refuse", {"state": "queued", "job": None, "refused_by": {HOST: now_t + 5}}),
            ("post-claim done", {"state": "done", "job": None, "done_at": now_t + 10}),
        ):
            e_full = dict(ent, repo="demo", branch="claude/n/2026-12-26-feat")
            ok_end, ok_unr, _w, _d, _ = rl.prove_run_ended(label, uinfo, {qid: e_full}, False, [], [], claimed_ev, HOST)
            self.assertTrue(ok_end, "%s must prove claim ended" % desc)
            self.assertFalse(ok_unr)

        for good_ev, tag in (
            ({"at": now_t + 2, "event": "ended", "key": qid, "job": label, "result": "removed"}, "ended"),
            ({"at": now_t + 2, "event": "run-died", "key": qid, "job": label, "result": "removed", "by": "sweep"}, "run-died"),
        ):
            ok_end, ok_unr, _w, _d, _ = rl.prove_run_ended(label, uinfo, {}, False, [], [], claimed_ev + [good_ev], HOST)
            self.assertTrue(ok_end, "settled post-claim %s event matching label must prove claim ended" % tag)
            self.assertFalse(ok_unr)

    def test_active_unit_and_unproven_unit_and_reservation_lose_nothing(self):
        """Active units, unproven units (no queue end proof), and held claim reservations are kept."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)

        # 1. Active unit even with ended record
        l_act = "%s.dispatch.demo.active-u.202612261610" % PREFIX
        self.write_run_record("sid-act", l_act, repo, "claude/%s/2026-12-26-active-u" % HOST,
                              "active-u", ended=int(time.time()))
        p_act = self.spawn_detached()
        self.set_unit_state(l_act, active="active", main_pid=p_act)
        self.make_unit_cgroup("%s.service" % l_act, [p_act])

        # 2. Inactive unit with NO record and NO queue proof
        l_unk = "%s.dispatch.demo.unproven.q202612261610001111111" % PREFIX
        p_unk = self.spawn_detached()
        self.set_unit_state(l_unk, active="inactive")
        self.make_unit_cgroup("%s.service" % l_unk, [p_unk])

        # 3. Inactive unit with ended record BUT a live claim reservation still present
        l_res = "%s.dispatch.demo.reserved.q202612261610002222222" % PREFIX
        self.write_run_record("sid-res", l_res, repo, "claude/%s/2026-12-26-reserved" % HOST,
                              "reserved", queue_id="fleet:demo--reserved", ended=int(time.time()))
        (self.home / "Library/Caches/run-seed/queue/claims/c1.json").write_text(
            json.dumps({"qid": "fleet:demo--reserved", "label": l_res, "at": int(time.time())}),
            encoding="utf-8",
        )
        p_res = self.spawn_detached()
        self.set_unit_state(l_res, active="inactive")
        self.make_unit_cgroup("%s.service" % l_res, [p_res])

        with mock.patch.dict(os.environ, self.base_env(), clear=True):
            recs = [json.loads(p.read_text()) for p in sorted((self.home / "Library/Logs/claude-weekly/run-seed-runs").glob("*.json"))]
            out = rl.sweep(entries={}, stores_unreadable=False, recs=recs, prefixes=(PREFIX,), host=HOST)
        self.assertTrue(self.is_alive(p_act), "active unit process must survive")
        self.assertTrue(self.is_alive(p_unk), "unproven unit process must survive")
        self.assertTrue(self.is_alive(p_res), "reserved unit process must survive")
        self.assertFalse(any(r.get("action") == "stopped" for r in out["results"]))


class DetachedHelpersSurvive(BaseCase):
    def test_finish_waiter_in_ended_build_cgroup_survives(self):
        """A purposefully detached /finish waiter (`autofinish-run waiter`) in an ended build's
        cgroup survives both `clean` and `sweep`."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.with-waiter.202612261700" % PREFIX
        self.write_run_record("sid-bw", label, repo, "claude/%s/2026-12-26-with-waiter" % HOST,
                              "with-waiter", ended=int(time.time()))

        waiter_script = self.tmp / "autofinish-run"
        waiter_script.write_text("import time\nwhile True:\n    time.sleep(60)\n", encoding="utf-8")
        waiter_pid = self.spawn_detached(script_path=waiter_script, script_args=("waiter",), comm="python3")
        caller_pid = self.spawn_detached()
        self.set_unit_state(label, active="active", main_pid=caller_pid)
        self.make_unit_cgroup("%s.service" % label, [caller_pid, waiter_pid])
        self.self_cg.write_text(
            "0::/user.slice/user-%d.slice/user@%d.service/app.slice/%s.service\n"
            % (os.getuid(), os.getuid(), label),
            encoding="utf-8",
        )

        # 1. Run-end clean (during dispatch cleanup) leaves /finish waiter alive.
        r1 = self.run_cli("clean", label, "--self-pid", str(caller_pid))
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        self.assertTrue(self.is_alive(waiter_pid), "/finish waiter must survive run-end clean")

        # 2. After dispatch exits (unit inactive), sweep ALSO leaves /finish waiter alive.
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [waiter_pid])
        r2 = self.run_cli("sweep")
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        self.assertTrue(self.is_alive(waiter_pid), "/finish waiter must survive sweep")
        self.assertNotIn("stopped ", r2.stdout)

    def test_finish_waiter_recorded_in_autofinish_waiter_json_survives(self):
        """A waiter recorded in the worktree's `autofinish-waiter.json` survives even under a
        generic process name."""
        wt = self.tmp / "proj" / "demo-wt"
        (wt / ".git" / "claude").mkdir(parents=True)
        label = "%s.dispatch.demo.wt-waiter.202612261705" % PREFIX
        self.write_run_record("sid-wtw", label, self.tmp / "proj" / "demo",
                              "claude/%s/2026-12-26-wt-waiter" % HOST, "wt-waiter",
                              ended=int(time.time()), wt=wt)
        waiter_pid = self.spawn_detached()
        (wt / ".git" / "claude" / "autofinish-waiter.json").write_text(
            json.dumps({"pid": waiter_pid, "session": "sid-fin-1"}), encoding="utf-8"
        )
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [waiter_pid])

        r = self.run_cli("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.is_alive(waiter_pid), "recorded waiter pid must survive")
        self.assertNotIn("stopped ", r.stdout)

    def test_queued_finish_waiter_survives_then_leftover_stopped_after_exit(self):
        """A queued finish unit (inactive while waiter runs) keeps waiter+child alive; once the
        waiter exits and the queue settles `done`, the leftover child is stopped."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.qfin.q202612261710001234561" % PREFIX
        qid = "fleet:demo--qfin"
        waiter_script = self.tmp / "autofinish-run"
        waiter_script.write_text("import time\nwhile True:\n    time.sleep(60)\n", encoding="utf-8")
        waiter_pid = self.spawn_detached(script_path=waiter_script, script_args=("waiter",), comm="python3")
        leftover_pid = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [waiter_pid, leftover_pid])

        # Phase 1: finish is still running in queue & waiter is live -> nothing stopped.
        self.write_run_record("sid-qfin", label, repo, "claude/%s/2026-12-26-qfin" % HOST,
                              "qfin", queue_id=qid, ended=None)
        recs = [json.loads(self.run_record_path("sid-qfin", repo, "qfin").read_text())]
        entries_live = {qid: {"state": "running", "kind": "finish", "job": label, "running_on": HOST}}
        with mock.patch.dict(os.environ, self.base_env(), clear=True):
            rl.sweep(entries=entries_live, stores_unreadable=False, recs=recs, prefixes=(PREFIX,), host=HOST)
        self.assertTrue(self.is_alive(waiter_pid))
        self.assertTrue(self.is_alive(leftover_pid))

        # Phase 2: waiter finishes and exits, queue settles done -> leftover child is stopped!
        os.kill(waiter_pid, signal.SIGKILL)
        self.assertTrue(self.wait_dead(waiter_pid))
        self.make_unit_cgroup("%s.service" % label, [leftover_pid])
        self.write_run_record("sid-qfin", label, repo, "claude/%s/2026-12-26-qfin" % HOST,
                              "qfin", queue_id=qid, ended=int(time.time()))
        recs = [json.loads(self.run_record_path("sid-qfin", repo, "qfin").read_text())]
        entries_done = {qid: {"state": "done", "kind": "finish", "job": None}}
        with mock.patch.dict(os.environ, self.base_env(), clear=True):
            out = rl.sweep(entries=entries_done, stores_unreadable=False, recs=recs, prefixes=(PREFIX,), host=HOST)
        self.assertTrue(self.wait_dead(leftover_pid), "leftover child after finish ended must be stopped")
        self.assertTrue(any("stopped 1 leftover process(es) of demo/qfin" in ln for ln in out["lines"]))

    def test_standing_jobs_never_touched(self):
        """Standing job units (queue-sweep, lookout-watch) are non-run groups and never stopped."""
        p_lookout = self.spawn_detached()
        self.make_unit_cgroup("org.example.keel.lookout-watch.service", [p_lookout])
        r = self.run_cli("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.is_alive(p_lookout), "standing job process must survive")
        self.assertNotIn("stopped ", r.stdout)

    def test_detached_checkpoint_push_and_autofinish_helpers_survive(self):
        """Purposefully detached `bin/autofinish` (direct or via `/usr/bin/env python3`) and
        `checkpoint.py push` hook helpers survive both `clean` and `sweep`."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True, exist_ok=True)
        cases = [
            ("af-py", "python3", ["/usr/bin/python3", "/opt/regatta/modules/wharf-runs/bin/autofinish", "--worktree", "/wt", "--after", "60", "--log"]),
            ("af-env", "python3", ["/usr/bin/env", "python3", "/opt/regatta/modules/wharf-runs/bin/autofinish", "--worktree", "/wt"]),
            ("cp-push", "python3", ["/usr/bin/python3", "/opt/regatta/modules/wharf/hooks/checkpoint.py", "push", "/wt", "--session", "s1"]),
            ("sync-hlp", "python3", ["/usr/bin/python3", "/opt/regatta/modules/wharf/hooks/sync.py", "--scope-files-run", "/wt"]),
            ("attn-hlp", "python3", ["/usr/bin/python3", "/opt/regatta/modules/plumb/hooks/attention.py"]),
            ("sheep-gate", "python3", ["/usr/bin/python3", "/opt/regatta/modules/keel/hooks/sheep_gate.py", "sessionpipe-hook", "SessionEnd"]),
            ("sp-hook", "sessionpipe-hoo", ["/usr/local/bin/sessionpipe-hook", "SessionEnd"]),
            ("sp-bin", "sessionpipe", ["/usr/local/bin/sessionpipe", "hook", "SessionEnd"]),
            ("sd-oom", "python3", ["/usr/bin/python3", "/opt/regatta/modules/wharf-runs/bin/systemd-launchctl", "oom-note"]),
        ]
        for idx, (tag, comm, argv) in enumerate(cases):
            label = "%s.dispatch.demo.hlp-%s.2026122617%02d" % (PREFIX, tag, idx + 20)
            self.write_run_record("sid-hlp-%s" % tag, label, repo, "claude/%s/2026-12-26-hlp-%s" % (HOST, tag),
                                  "hlp-%s" % tag, ended=int(time.time()))
            hpid = self.spawn_detached()
            self.write_proc(hpid, comm, argv, starttime=850 + idx)
            self.set_unit_state(label, active="inactive")
            self.make_unit_cgroup("%s.service" % label, [hpid])

            r = self.run_cli("sweep", proc_override=True)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertTrue(self.is_alive(hpid), "%s detached hook helper must survive" % tag)
            self.assertNotIn("stopped ", r.stdout)
            shutil.rmtree(self.app_slice / ("%s.service" % label))

    def test_detached_keel_form_ask_log_child_and_board_survive(self):
        """The children keel, ask, orca-claude and helm's board detach on purpose survive a sweep;
        a snippet that only names one of them does not."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True, exist_ok=True)
        m = "/opt/regatta/modules/"
        cases = [
            ("keel-form", ["/usr/bin/python3", m + "keel/bin/keel", "serve", "/wt/docs/a.md", "--by-line"]),
            ("keel-look", ["/usr/bin/python3", m + "keel/bin/keel", "lookout", "--start", "/st/w.json"]),
            ("ask-log", ["python3", m + "helm/bin/ask", "answer", "docs/a.md", "D1"]),
            ("overdraw", ["/usr/bin/python3", m + "lighthouse/bin/account", "overdraw-log"]),
            ("board-srv", ["/usr/bin/python3", m + "helm/bin/helm_render.py", "serve", "/st/board", "8123"]),
            ("board-lsn", ["/usr/bin/python3", m + "helm/bin/helm_render.py", "listen", "/st/board"]),
        ]
        for idx, (tag, argv) in enumerate(cases):
            with self.subTest(tag):
                self.assertTrue((MOD.parent / argv[1][len(m):]).is_file(), "%s was moved or renamed" % argv[1])
                label = "%s.dispatch.demo.%s.2026122616%02d" % (PREFIX, tag, idx + 20)
                self.write_run_record("sid-%s" % tag, label, repo, "claude/%s/2026-12-26-%s" % (HOST, tag),
                                      tag, ended=int(time.time()))
                hpid = self.spawn_detached()
                self.write_proc(hpid, "python3", argv, starttime=700 + idx)
                self.set_unit_state(label, active="inactive")
                self.make_unit_cgroup("%s.service" % label, [hpid])
                r = self.run_cli("sweep", proc_override=True)
                self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
                self.assertTrue(self.is_alive(hpid), "%s must survive" % tag)
                self.assertNotIn("stopped ", r.stdout)
                shutil.rmtree(self.app_slice / ("%s.service" % label))
        for bad_argv in (
            ["bash", "-c", "while :; do keel serve; ask answer; done"],
            ["python3", "-c", "import time; time.sleep(60)", m + "helm/bin/ask"],
            ["python3", "/tmp/t/ask.py"],
        ):
            self.assertFalse(rl.is_detached_helper({"pid": 997, "comm": bad_argv[0], "state": "S", "argv": bad_argv}), bad_argv)

    @unittest.skipUnless(sys.platform == "linux", "reads the real /proc")
    def test_a_real_fork_of_ask_reads_as_a_helper(self):
        """ask's log child is a bare fork: the kernel's own record of one started through its shebang still names ask."""
        d = self.tmp / "forked"
        d.mkdir()
        tool = d / "ask"
        tool.write_text("#!/usr/bin/env python3\nimport os, time\npid = os.fork()\nif not pid:\n    os.setsid()\n"
                        "    null = os.open(os.devnull, os.O_RDWR)\n    for fd in (0, 1, 2):\n        os.dup2(null, fd)\n"
                        "    time.sleep(30)\n    os._exit(0)\nprint(pid)\n", encoding="utf-8")
        tool.chmod(0o755)
        r = subprocess.run([str(tool), "answer"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        child = int(r.stdout)
        try:
            info, err = rl.read_proc(child, proc_root="/proc")
            self.assertIsNone(err)
            self.assertTrue(rl.is_detached_helper(info), info)
        finally:
            os.kill(child, signal.SIGKILL)

    def test_detached_inline_usage_report_writers_survive(self):
        """Detached inline `python3 -c` usage-report writers spawned by `checkpoint.py`
        (`record_branch_session` -> `branch-sessions.jsonl`) and `sync.py` (`record_account` ->
        `accounts.jsonl`) are recognized by `is_detached_helper` and survive cleanup, while
        unrelated inline `python3 -c` snippets are not."""
        cp_text = (MOD.parent / "wharf" / "hooks" / "checkpoint.py").read_text(encoding="utf-8")
        sy_text = (MOD.parent / "wharf" / "hooks" / "sync.py").read_text(encoding="utf-8")
        self.assertIn("SourceFileLoader('usage_report', sys.argv[1])", cp_text)
        self.assertIn("branch-sessions.jsonl", cp_text)
        self.assertIn("SourceFileLoader('usage_report', sys.argv[1])", sy_text)
        self.assertIn("accounts.jsonl", sy_text)

        cp_script = (
            "import importlib.machinery, importlib.util, sys\n"
            "spec = importlib.util.spec_from_loader('usage_report', importlib.machinery.SourceFileLoader('usage_report', sys.argv[1]))\n"
            "f = ur.data_dir() / ur.this_host() / 'branch-sessions.jsonl'\n"
        )
        sy_script = (
            "import importlib.machinery, importlib.util, json, sys, time\n"
            "ld = importlib.machinery.SourceFileLoader('usage_report', sys.argv[1])\n"
            "f = ur.data_dir() / ur.this_host() / 'accounts.jsonl'\n"
        )
        ur_path = "/opt/regatta/modules/plumb/bin/usage-report"
        cases = [
            ("cp-br", [sys.executable, "-B", "-c", cp_script, ur_path, "sid-1", "demo", "claude/n/2026-12-26-x", "2026-12-26T12:00:00Z", "/tmp/m", "k", "write"]),
            ("sy-acc", [sys.executable, "-c", sy_script, ur_path, "sid-1", "acct-a"]),
            ("sy-env", ["/usr/bin/env", "python3", "-B", "-c", sy_script, ur_path, "sid-1", "acct-a"]),
        ]
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True, exist_ok=True)
        for idx, (tag, argv) in enumerate(cases):
            info = {"pid": 100 + idx, "comm": "python3", "state": "S", "argv": argv}
            self.assertTrue(rl.is_detached_helper(info), "%s must be recognized as a detached helper" % tag)
            label = "%s.dispatch.demo.ur-%s.2026122617%02d" % (PREFIX, tag, idx + 40)
            self.write_run_record("sid-ur-%s" % tag, label, repo, "claude/%s/2026-12-26-ur-%s" % (HOST, tag),
                                  "ur-%s" % tag, ended=int(time.time()))
            hpid = self.spawn_detached()
            self.write_proc(hpid, "python3", argv, starttime=880 + idx)
            self.set_unit_state(label, active="inactive")
            self.make_unit_cgroup("%s.service" % label, [hpid])

            r = self.run_cli("sweep", proc_override=True)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertTrue(self.is_alive(hpid), "%s detached usage-report writer must survive" % tag)
            self.assertNotIn("stopped ", r.stdout)
            shutil.rmtree(self.app_slice / ("%s.service" % label))

        # Negative controls: arbitrary python -c mentioning the filename or lacking usage-report arg is NOT protected.
        for bad_argv in (
            [sys.executable, "-c", "import time; print('branch-sessions.jsonl'); time.sleep(60)"],
            [sys.executable, "-c", cp_script, "/tmp/not-usage-report", "sid-1", "acct-a"],
            ["bash", "-c", "echo SourceFileLoader usage-report branch-sessions.jsonl; sleep 60"],
        ):
            self.assertFalse(rl.is_detached_helper({"pid": 999, "comm": "python3", "state": "S", "argv": bad_argv}), bad_argv)

    def test_detached_sessionpipe_node_worker_and_hook_survive(self):
        """Purposefully detached Node sessionpipe `worker.js` and `hook.js` processes survive
        cleanup, while unrelated Node/shell/Python processes or `..` paths do not."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True, exist_ok=True)
        good_cases = [
            ("sp-local-w", ["node", "/opt/u/.local/share/sessionpipe/worker.js"]),
            ("sp-nm-w", ["/usr/bin/node", "/usr/local/lib/node_modules/sessionpipe/dist/worker.js"]),
            ("sp-nm-h", ["node", "/usr/local/lib/node_modules/sessionpipe/dist/hook.js", "claude-code", "SessionEnd"]),
            ("sp-env-ver", ["/usr/bin/env", "node", "/opt/sessionpipe@0.22.1/dist/worker.js"]),
            ("sp-flags", ["node", "--enable-source-maps", "-r", "/opt/pre.js", "/usr/local/lib/node_modules/sessionpipe/dist/worker.js"]),
        ]
        for idx, (tag, argv) in enumerate(good_cases):
            self.assertTrue(rl.is_detached_helper({"pid": 200 + idx, "comm": "node", "state": "S", "argv": argv}), tag)
            label = "%s.dispatch.demo.spn-%s.2026122617%02d" % (PREFIX, tag, idx + 50)
            self.write_run_record("sid-spn-%s" % tag, label, repo, "claude/%s/2026-12-26-spn-%s" % (HOST, tag),
                                  "spn-%s" % tag, ended=int(time.time()))
            hpid = self.spawn_detached()
            self.write_proc(hpid, "node", argv, starttime=900 + idx)
            self.set_unit_state(label, active="inactive")
            self.make_unit_cgroup("%s.service" % label, [hpid])

            r = self.run_cli("sweep", proc_override=True)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertTrue(self.is_alive(hpid), "%s sessionpipe Node helper must survive" % tag)
            self.assertNotIn("stopped ", r.stdout)
            shutil.rmtree(self.app_slice / ("%s.service" % label))

        bad_cases = [
            ["node", "/tmp/worker.js"],
            ["node", "/tmp/sessionpipe/../evil/worker.js"],
            ["node", "/tmp/my-sessionpipe/worker.js"],
            ["node", "/usr/local/lib/node_modules/sessionpipe/dist/other.js"],
            ["node", "-e", "console.log('/sessionpipe/worker.js')"],
            ["bash", "-c", "echo /sessionpipe/worker.js; sleep 60"],
            ["python3", "/opt/sessionpipe/worker.js"],
        ]
        for bad_argv in bad_cases:
            self.assertFalse(rl.is_detached_helper({"pid": 998, "comm": "node", "state": "S", "argv": bad_argv}), bad_argv)

        # End-to-end negative control: non-sessionpipe Node worker IS stopped.
        label_bad = "%s.dispatch.demo.spn-bad.202612261799" % PREFIX
        self.write_run_record("sid-spn-bad", label_bad, repo, "claude/%s/2026-12-26-spn-bad" % HOST,
                              "spn-bad", ended=int(time.time()))
        bpid = self.spawn_detached()
        self.write_proc(bpid, "node", ["node", "/tmp/worker.js"], starttime=999)
        self.set_unit_state(label_bad, active="inactive")
        self.make_unit_cgroup("%s.service" % label_bad, [bpid])
        r_bad = self.run_cli("sweep", proc_override=True)
        self.assertEqual(r_bad.returncode, 0, r_bad.stderr + r_bad.stdout)
        self.assertTrue(self.wait_dead(bpid), "unrelated node worker.js must be stopped")
        self.assertIn("stopped 1 leftover process(es) of demo/spn-bad", r_bad.stdout)


    def test_git_auto_upkeep_keeps_its_group(self):
        """git's detached `--auto` upkeep works on the store every worktree shares; another git command is a leftover."""
        def helper(argv):
            return rl.is_detached_helper({"pid": 996, "comm": "git", "state": "S", "argv": argv})
        for argv in (["git", "gc", "--auto", "--quiet"], ["/usr/bin/git", "maintenance", "run", "--auto", "--quiet"],
                     ["git", "-C", "/r", "maintenance", "run", "--auto", "--detach"]):
            self.assertTrue(helper(argv), argv)
        for argv in (["git", "log"], ["git", "gc"], ["git", "fetch", "--auto-gc"], ["bash", "-c", "git gc --auto"]):
            self.assertFalse(helper(argv), argv)

    def test_git_tree_move_past_its_wait_keeps_its_group(self):
        """The git `stalecopy.tree_move` leaves running (its callers' two forms) is a helper; another reset or merge
        is a leftover, and so is a git whose ref or folder merely spells the words."""
        def helper(argv):
            return rl.is_detached_helper({"pid": 995, "comm": "git", "state": "S", "argv": argv})
        for argv in (["git", "-C", "/w", "reset", "--keep", "-q", "abc"], ["git", "-C", "/w", "merge", "-q", "--ff-only", "abc"]):
            self.assertTrue(helper(argv), argv)
        for argv in (["git", "-C", "/w", "reset", "--hard", "abc"], ["git", "merge", "abc"], ["git", "log", "reset", "--keep"],
                     ["git", "-C", "merge", "log", "--ff-only"], ["bash", "-c", "git reset --keep abc"]):
            self.assertFalse(helper(argv), argv)

    def test_a_bundled_search_tool_is_no_session(self):
        """Claude Code's `rg` (its own binary under argv[0] `rg`) and Codex's `rg` and `bwrap` left waiting are stopped
        with the rest of an ended run's group, never read as its live session."""
        rows = [("2.1.358", ["rg", "needle"], "/opt/u/.local/share/claude/versions/2.1.358"),
                ("rg", ["/n/@openai/codex/codex-path/rg", "x"], "/n/@openai/codex/codex-path/rg"),
                ("bwrap", ["/n/@openai/codex/codex-resources/bwrap", "sh"], "/n/@openai/codex/codex-resources/bwrap")]
        label = "%s.dispatch.demo.toolrg.202612261642" % PREFIX
        self.write_run_record("sid-toolrg", label, self.tmp / "proj" / "demo", "claude/%s/2026-12-26-toolrg" % HOST,
                              "toolrg", ended=int(time.time()))
        pids = [self.spawn_detached() for _ in rows]
        for i, (pid, (comm, argv, exe)) in enumerate(zip(pids, rows)):
            self.write_proc_exe(self.write_proc(pid, comm, argv, starttime=770 + i), exe)
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, pids)
        r = self.run_cli("sweep", proc_override=True)
        self.assertIn("stopped 3 leftover process(es) of demo/toolrg", r.stdout, r.stderr)
        for pid in pids:
            self.assertTrue(self.wait_dead(pid))

    def test_helper_beside_a_leftover_is_said_and_both_live(self):
        """A helper that outlasts the exit's wait keeps the group, with one line and one event naming it."""
        label = "%s.dispatch.demo.heldby.202612261641" % PREFIX
        self.write_run_record("sid-heldby", label, self.tmp / "proj" / "demo", "claude/%s/2026-12-26-heldby" % HOST,
                              "heldby", ended=int(time.time()))
        hpid, child = self.spawn_detached(), self.spawn_detached()
        self.write_proc(hpid, "python3", ["python3", "/m/keel/bin/keel", "serve", "a.md"], starttime=760)
        self.write_proc(child, "bash", ["bash", "-c", "while :; do :; done"], starttime=761)
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [hpid, child])
        r = self.run_cli("clean", label, "--self-pid", str(os.getpid()), proc_override=True)
        self.assertIn("kept 1 process(es) of demo/heldby", r.stdout, r.stderr)
        self.assertIn("helper pid %d" % hpid, r.stdout)
        self.assertTrue(self.is_alive(hpid) and self.is_alive(child))
        held = [e for e in self.read_queue_events() if e.get("event") == "run-leftovers-held"]
        self.assertEqual([(e["label"], e["procs"], e["pid"]) for e in held], [(label, 1, hpid)])


class RealNodeStopRoad(BaseCase):
    """The steps only a real node takes (check_cgroup), on a fixture tree and processes this case starts."""
    REL = "/app.slice/x.service"

    def stop(self, pids, cgroups, self_pid=None, exclude=()):
        d = self.app_slice / "x.service"
        self.make_unit_cgroup("x.service", pids)
        env = {"RUN_LEFTOVERS_PROC": str(self.proc_dir), "RUN_LEFTOVERS_SYSTEMCTL": str(self.systemctl),
               "RUN_LEFTOVERS_TERM_WAIT": "0.2", "RUN_LEFTOVERS_KILL_WAIT": "0.2"}
        victims = {}
        for i, (pid, cg) in enumerate(zip(pids, cgroups)):
            self.write_proc(pid, "bash", ["bash", "-c", "x"], starttime=500 + i, cgroup=cg)
        with mock.patch.dict(os.environ, env):
            for pid in pids:
                if pid not in exclude:
                    victims[pid] = rl.read_proc(pid)[0]
            with mock.patch.object(rl, "_ctl") as ctl:
                rl._stop_victims(d, "x", victims, set(exclude), (), (), self.REL, self_pid, self.proc_dir, 100, True)
        return d, ctl

    def test_a_pid_now_in_another_group_gets_no_signal(self):
        moved, own = self.spawn_detached(), self.spawn_detached()
        self.stop([moved, own], ["/app.slice/other.service", self.REL], self_pid=os.getpid())
        self.assertTrue(self.wait_dead(own))
        self.assertTrue(self.is_alive(moved), "a process whose own cgroup is another unit must get no signal")

    def test_survivor_is_ended_through_cgroup_kill(self):
        pid = self.spawn_detached()
        d = self.app_slice / "x.service"
        with mock.patch.object(rl.os, "kill"):   # no signal lands: the group's own kill file is the last step
            _, ctl = self.stop([pid], [self.REL])
        self.assertEqual((d / "cgroup.kill").read_text(), "1\n")
        ctl.assert_not_called()

    def test_unwritable_cgroup_kill_falls_back_to_the_unit(self):
        pid = self.spawn_detached()
        self.make_unit_cgroup("x.service", [pid])
        (self.app_slice / "x.service" / "cgroup.kill").mkdir()   # a write to it fails
        with mock.patch.object(rl.os, "kill"):
            _, ctl = self.stop([pid], [self.REL])
        self.assertEqual(ctl.call_args[0], ("kill", "--signal=KILL", "x.service"))

    def test_an_exiting_dispatch_never_kills_its_whole_group(self):
        pid, me = self.spawn_detached(), self.spawn_detached()
        with mock.patch.object(rl.os, "kill"):
            d, ctl = self.stop([pid, me], [self.REL, self.REL], self_pid=me, exclude=(me,))
        self.assertFalse((d / "cgroup.kill").exists())
        ctl.assert_not_called()


class HeadlessExit(BaseCase):
    def test_dispatch_headless_standin_stops_runaway_child_at_exit(self):
        """End-to-end through `bin/dispatch --headless`: a stand-in claude spawns a child that
        never ends and exits; dispatch's cleanup stops the child and logs run, count, and CPU."""
        self.headless_exit()

    def test_dispatch_exit_waits_out_the_sampler_its_own_claim_started(self):
        """The run's end claim starts `hosts sample --put` in the run's own group. The exit waits for that helper to
        leave, never stops it, and then stops the child; it does not leave the child to a later sweep."""
        self.headless_exit(sampler_s=4)

    def headless_exit(self, sampler_s=0):
        if sys.platform != "linux":
            self.skipTest("real /proc self-pid cgroup wiring tested on Linux")
        repo = self.tmp / "proj" / "demo"
        origin = self.tmp / "demo-origin.git"
        repo.mkdir(parents=True)
        env = self.base_env()
        subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True, env=env)
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env)
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(origin)], check=True, env=env)
        (repo / "README.md").write_text("demo\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True, env=env)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True, env=env)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "main"], check=True, env=env)

        branch = "claude/%s/2026-12-26-hl-leak" % HOST
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", branch], check=True, env=env)
        (repo / "docs" / "handoff").mkdir(parents=True)
        (repo / "docs" / "handoff" / "2026-12-26-hl-leak.md").write_text(
            "# hl-leak\nTask: stand-in\n", encoding="utf-8"
        )
        subprocess.run(["git", "-C", str(repo), "add", "docs/handoff/2026-12-26-hl-leak.md"], check=True, env=env)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "seed"], check=True, env=env)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", branch], check=True, env=env)
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True, env=env)

        label = "%s.dispatch.demo.hl-leak.202612261830" % PREFIX
        unit_dir = self.make_unit_cgroup("%s.service" % label, [])
        self.set_unit_state(label, active="active", main_pid=0)
        self.self_cg.write_text(
            "0::/user.slice/user-%d.slice/user@%d.service/app.slice/%s.service\n"
            % (os.getuid(), os.getuid(), label),
            encoding="utf-8",
        )

        child_pidfile = self.tmp / "hl-child.pid"
        fake_claude = self.tmp / "fake-claude"
        sampler, sampled = self.tmp / "hosts", self.tmp / "sampled"
        sampler.write_text("import pathlib, time\ntime.sleep(%d)\npathlib.Path(%r).write_text('whole')\n"
                           % (sampler_s, str(sampled)), encoding="utf-8")
        fake_claude.write_text(
            "#!%s\n"
            "import os, subprocess, sys\n"
            "from pathlib import Path\n"
            "p = subprocess.Popen([sys.executable, '-c', 'import time\\nwhile True: time.sleep(60)'],\n"
            "    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,\n"
            "    start_new_session=True)\n"
            "Path(%r).write_text(str(p.pid))\n"
            "pids = [os.getppid(), p.pid]\n"
            "if %r:\n"
            "    q = subprocess.Popen([sys.executable, %r, 'sample', '--put'], stdin=subprocess.DEVNULL,\n"
            "        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)\n"
            "    pids.append(q.pid)\n"
            "Path(%r).write_text(''.join('%%d\\n' %% x for x in pids))\n"
            "print('done')\n"
            % (sys.executable, str(child_pidfile), sampler_s, str(sampler), str(unit_dir / "cgroup.procs")),
            encoding="utf-8",
        )
        os.chmod(fake_claude, 0o755)
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        run_log = self.tmp / "hl-run.log"

        env.update(
            DISPATCH_LABEL=label,
            DISPATCH_LOG=str(run_log),
            DISPATCH_CLAUDE=str(fake_claude),
            DISPATCH_LAUNCHCTL=str(stub_lc),
            DISPATCH_ACCOUNT=str(self.tmp / "no-account"),
            DISPATCH_CHECKPOINT="",
            DISPATCH_DEFAULT_ON="",
            RUN_LEFTOVERS_HOLD_WAIT="30",
        )
        r = subprocess.run(
            ["bash", str(BIN / "dispatch"), branch, "--repo", str(repo), "--headless"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=env,
        )
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout + (run_log.read_text() if run_log.is_file() else ""))
        self.assertTrue(child_pidfile.is_file(), "stand-in claude should have spawned a child")
        cpid = int(child_pidfile.read_text(encoding="utf-8").strip())
        self.spawned.append(cpid)
        self.assertTrue(self.wait_dead(cpid), "dispatch cleanup must stop the runaway child")
        log_text = run_log.read_text(encoding="utf-8", errors="replace")
        self.assertIn("stopped 1 leftover process(es) of demo/hl-leak", log_text)
        self.assertIn("CPU)", log_text)
        if sampler_s:
            self.assertTrue(sampled.is_file(), "the sampler must run to its own end")


class TornRunRecord(BaseCase):
    def test_torn_run_record_holds_only_runs_it_could_be(self):
        """A record that does not read, last written well before the run judged began, holds nothing back; a later one
        may be that run's own, so it does, and is named. Both roads: the library's CLI and the queue's sweep."""
        _, repo = self.init_queue_home()
        stamp = time.strftime("%Y%m%d%H%M", time.localtime(time.time() - 3600))
        for road in ("queue", "cli"):
            if road == "cli":   # an empty queue reads as never fetched there, which would hold every run
                (self.cfg / "wharf-runs" / "queue-repo").unlink()
            for age, held in ((30 * 86400, False), (60, True)):
                with self.subTest(road=road, age=age):
                    topic = "torn-%s-%d" % (road, age)
                    label = "%s.dispatch.demo.%s.%s" % (PREFIX, topic, stamp)
                    rec = self.write_run_record("s%s%d" % (road, age), label, repo, "claude/%s/2026-12-26-%s" % (HOST, topic),
                                                topic, ended=int(time.time()))
                    torn = rec.with_name("20260101-000000-demo.old.torn0000.json")
                    torn.write_text('{"session": ', encoding="utf-8")
                    os.utime(torn, (time.time() - age,) * 2)
                    child = self.spawn_detached()
                    self.set_unit_state(label, active="inactive")
                    self.make_unit_cgroup("%s.service" % label, [child])
                    r = self.run_cli("sweep") if road == "cli" else self.run_dq("sweep", "--host", HOST)
                    if held:
                        self.assertTrue(self.is_alive(child), r.stdout + r.stderr)
                        self.assertIn(torn.name, r.stdout)
                    else:
                        self.assertTrue(self.wait_dead(child), r.stdout + r.stderr)
                    shutil.rmtree(self.app_slice / ("%s.service" % label))
                    torn.unlink()


class NonRunAndUnreadableGroups(BaseCase):
    def test_process_in_no_run_group_left_alone_and_said_in_one_line(self):
        """A process in a non-run cgroup is left alone and reported in one line."""
        other_pid = self.spawn_detached()
        self.make_unit_cgroup("other-daemon.service", [other_pid])

        r = self.run_cli("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.is_alive(other_pid), "process in non-run group must survive")
        lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("non-run group", lines[0])
        self.assertIn("left 1 process(es)", lines[0])

    def test_clean_in_no_run_group_left_alone_and_said_in_one_line(self):
        """`clean` for a non-run label or a process outside any run group says so in one line."""
        r1 = self.run_cli("clean", "%s.queue-sweep" % PREFIX)
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        lines1 = [ln for ln in r1.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines1), 1, lines1)
        self.assertIn("no dispatched run's group", lines1[0])

        # Valid run label, but no cgroup for it and self is in session-1.scope.
        self.self_cg.write_text("0::/user.slice/user-1000.slice/session-1.scope\n", encoding="utf-8")
        r2 = self.run_cli("clean", "%s.dispatch.demo.gone.202612261800" % PREFIX)
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        lines2 = [ln for ln in r2.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines2), 1, lines2)
        self.assertIn("no dispatched run's group", lines2[0])

    def test_unreadable_cgroup_procs_left_alone_and_said_in_one_line(self):
        """An unreadable cgroup.procs leaves processes alone and reports one line."""
        if os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000")
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.unread.202612261805" % PREFIX
        self.write_run_record("sid-unr", label, repo, "claude/%s/2026-12-26-unread" % HOST,
                              "unread", ended=int(time.time()))
        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        d = self.make_unit_cgroup("%s.service" % label, [p])
        pf = d / "cgroup.procs"
        os.chmod(pf, 0o000)
        self.chmod_restore.append((pf, 0o644))

        r = self.run_cli("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.is_alive(p))
        lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("did not read", lines[0])

    def test_foreign_namespace_pid_zero_left_alone_and_said_in_one_line(self):
        """pid 0 in cgroup.procs (foreign PID namespace) fails closed and says so in one line."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.pidzero.202612261810" % PREFIX
        self.write_run_record("sid-z", label, repo, "claude/%s/2026-12-26-pidzero" % HOST,
                              "pidzero", ended=int(time.time()))
        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [0, p])

        r = self.run_cli("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.is_alive(p))
        lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("did not read", lines[0])

    def test_symlink_in_cgroup_left_alone_and_said_in_one_line(self):
        """A symlink inside a run cgroup fails closed and says so in one line."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.symlinked.202612261815" % PREFIX
        self.write_run_record("sid-sym", label, repo, "claude/%s/2026-12-26-symlinked" % HOST,
                              "symlinked", ended=int(time.time()))
        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        d = self.make_unit_cgroup("%s.service" % label, [p])
        (d / "sneaky").symlink_to(self.tmp)

        r = self.run_cli("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.is_alive(p))
        lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("did not read", lines[0])

    def test_unreadable_proc_entry_left_alone_and_said_in_one_line(self):
        """An unreadable /proc/<pid>/cmdline fails closed for the whole cgroup, in one line."""
        if os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000")
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.badproc.202612261820" % PREFIX
        self.write_run_record("sid-bp", label, repo, "claude/%s/2026-12-26-badproc" % HOST,
                              "badproc", ended=int(time.time()))
        p = self.spawn_detached()
        pdir = self.write_proc(p, "bash", ["bash", "-c", "sleep 60"], starttime=801)
        os.chmod(pdir / "cmdline", 0o000)
        self.chmod_restore.append((pdir / "cmdline", 0o644))
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [p])

        r = self.run_cli("sweep", proc_override=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertTrue(self.is_alive(p))
        lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("did not read", lines[0])

    def test_systemctl_failure_and_missing_cgroup_root_and_unread_queue(self):
        """Unreachable systemctl, missing cgroup root, and unreadable queue store each fail closed
        and report one line."""
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.sderr.202612261825" % PREFIX
        self.write_run_record("sid-sd", label, repo, "claude/%s/2026-12-26-sderr" % HOST,
                              "sderr", ended=int(time.time()))
        p = self.spawn_detached()
        self.make_unit_cgroup("%s.service" % label, [p])

        # 1. systemctl fails
        r1 = self.run_cli("sweep", extra_env={"STUB_SYSTEMCTL_FAIL": "1"})
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        self.assertTrue(self.is_alive(p))
        l1 = [ln for ln in r1.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(l1), 1, l1)
        self.assertIn("did not read", l1[0])

        # 2. Missing cgroup root
        r2 = self.run_cli("sweep", extra_env={"RUN_LEFTOVERS_CGROUP": str(self.tmp / "no-such-cgroup")})
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        l2 = [ln for ln in r2.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(l2), 1, l2)
        self.assertIn("cgroup root did not read", l2[0])

        # 3. Unexpected/empty ActiveState fails closed as unread
        self.set_unit_state(label, active="mystery-state")
        r3 = self.run_cli("sweep")
        self.assertEqual(r3.returncode, 0, r3.stderr + r3.stdout)
        self.assertTrue(self.is_alive(p))
        l3 = [ln for ln in r3.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(l3), 1, l3)
        self.assertIn("did not read", l3[0])
        self.set_unit_state(label, active="inactive")

        # 4. Queue store unreadable
        with mock.patch.dict(os.environ, self.base_env(), clear=True):
            recs = [json.loads(self.run_record_path("sid-sd", repo, "sderr").read_text())]
            out = rl.sweep(entries={}, stores_unreadable=True, recs=recs, prefixes=(PREFIX,), host=HOST)
        self.assertTrue(self.is_alive(p))
        self.assertEqual(len(out["lines"]), 1, out["lines"])
        self.assertIn("did not read", out["lines"][0])

    def test_torn_repos_json_fails_closed_in_cli_and_sweep(self):
        """A corrupt wharf/repos.json fails closed in both run_leftovers CLI and dispatch-queue sweep."""
        repo = self.tmp / "proj" / "secret"
        repo.mkdir(parents=True)
        label = "%s.dispatch.secret.work.q202612261830001234561" % PREFIX
        self.write_run_record("sid-torn", label, repo, "claude/%s/2026-12-26-work" % HOST,
                              "work", queue_id="scope=deadbeef:secret--work", ended=int(time.time()))
        (self.cfg / "wharf").mkdir(parents=True, exist_ok=True)
        (self.cfg / "wharf" / "repos.json").write_text("{corrupt json", encoding="utf-8")

        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [p])

        r1 = self.run_cli("sweep")
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        self.assertTrue(self.is_alive(p), "torn repos.json must fail closed in CLI sweep")
        self.assertIn("did not read", r1.stdout)

        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        r2 = self.run_dq("sweep", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        self.assertTrue(self.is_alive(p), "torn repos.json must fail closed in dispatch-queue sweep")
        self.assertIn("did not read", r2.stdout)

    def test_sweep_uses_single_registry_snapshot_for_stores(self):
        """`_sweep` passes its single `read_registry()` snapshot into `stores()` so a tear on a
        second registry read cannot silently drop confidential scope stores while leaving
        `sweep_stores_unread` False."""
        sc_origin = self.tmp / "sc-snap.git"
        sc_repo = self.tmp / "proj" / "sec"
        sc_repo.mkdir(parents=True)
        env = self.base_env()
        subprocess.run(["git", "init", "--bare", "-q", str(sc_origin)], check=True, env=env)
        subprocess.run(["git", "init", "-q", str(sc_repo)], check=True, env=env)
        subprocess.run(["git", "-C", str(sc_repo), "remote", "add", "origin", str(sc_origin)], check=True, env=env)
        (self.cfg / "wharf").mkdir(parents=True, exist_ok=True)
        reg_data = {
            "repos": {"sec": {}},
            "scopes": {
                "qz-snap": {
                    "confidential": True,
                    "repos": ["sec"],
                    "queue_repo": "sec",
                    "berths": [HOST],
                }
            },
        }
        (self.cfg / "wharf" / "repos.json").write_text(json.dumps(reg_data), encoding="utf-8")

        stub_lc = self.tmp / "stub-lc-snap"
        stub_lc.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        driver = (
            "import importlib.machinery, importlib.util, sys\n"
            "from unittest import mock\n"
            "loader = importlib.machinery.SourceFileLoader('dq_snap', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('dq_snap', loader)\n"
            "dq = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(dq)\n"
            "orig_stores = dq.stores\n"
            "stores_args = []\n"
            "def tear_inside_stores(reg=None):\n"
            "    stores_args.append(reg is not None)\n"
            "    with mock.patch.object(dq.common, 'read_registry', return_value=({}, True)):\n"
            "        return orig_stores(reg)\n"
            "seen_stores = []\n"
            "seen_unread = []\n"
            "seen_args = []\n"
            "orig_sl = dq.sweep_leftovers\n"
            "def cap_sl(ctx, sw_stores, unread, h):\n"
            "    seen_stores.extend(s.name for s in (sw_stores or ()))\n"
            "    seen_unread.append(bool(unread))\n"
            "    seen_args.extend(stores_args)\n"
            "    return orig_sl(ctx, sw_stores, unread, h)\n"
            "with mock.patch.object(dq, 'stores', tear_inside_stores), \\\n"
            "     mock.patch.object(dq, 'sweep_leftovers', cap_sl):\n"
            "    rc = dq.main(['sweep', '--launchctl', sys.argv[2], '--prefix', sys.argv[3]])\n"
            "print('RESULT', rc, int(bool(seen_args and seen_args[-1])), int(bool(seen_unread and seen_unread[-1])), ','.join(seen_stores) or 'NONE')\n"
        )
        res = subprocess.run(
            [sys.executable, "-B", "-c", driver, str(BIN / "dispatch-queue"), str(stub_lc), PREFIX],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=env,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        result_lines = [ln for ln in res.stdout.splitlines() if ln.startswith("RESULT ")]
        self.assertEqual(len(result_lines), 1, res.stdout)
        parts = result_lines[0].split()
        self.assertEqual(parts[1], "0", res.stdout)
        self.assertEqual(parts[2], "1", "stores() must receive the pre-read registry snapshot: %s" % res.stdout)
        self.assertEqual(parts[3], "0", "untorn initial read should stay readable: %s" % res.stdout)
        self.assertTrue(any(s.startswith("scope=") for s in parts[4].split(",")),
                        "scope store must remain present using the single registry snapshot: %s" % res.stdout)

    def test_sweep_offline_post_op_view_fails_closed(self):
        """When `s.view()` returns an offline error string after `ops` in `_sweep`,
        `sweep_stores_unread` must be set True so leftover processes are left alone."""
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-off-view" % HOST
        r = self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        r = self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        label, qid = claimed[-1]["label"], claimed[-1]["key"]
        sid = "sid-offv"
        self.assertEqual(self.run_dq("started", qid, "--label", label, "--session", sid).returncode, 0)
        # End the run record locally past SWEEP seconds so `_sweep` generates a `done` / `ops` write,
        # while the bare remote is gone after `entries()` reads it so post-op `do`/`view` goes offline.
        self.write_run_record(sid, label, repo, branch, "off-view", queue_id=qid, ended=int(time.time()) - 3600)

        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [p])

        stub_lc_dead = self.tmp / "stub-lc-dead"
        stub_lc_dead.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc_dead, 0o755)

        # Run mocked dispatch-queue sweep in a fresh child with self.base_env() so common.CONFIG
        # and common.PROJECTS bind cleanly to self.cfg instead of the caller's outer environment.
        driver = (
            "import importlib.machinery, importlib.util, sys\n"
            "from unittest import mock\n"
            "loader = importlib.machinery.SourceFileLoader('dq_child', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('dq_child', loader)\n"
            "dq = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(dq)\n"
            "orig_view = dq.Fleet.view\n"
            "def offline_view(self_fl, timeout=30):\n"
            "    data, _ = orig_view(self_fl, timeout=timeout)\n"
            "    return data, 'simulated offline fleet view'\n"
            "with mock.patch.object(dq.Fleet, 'view', offline_view):\n"
            "    sys.exit(dq.main(['sweep', '--launchctl', sys.argv[2], '--prefix', sys.argv[3]]))\n"
        )
        res = subprocess.run(
            [sys.executable, "-B", "-c", driver, str(BIN / "dispatch-queue"), str(stub_lc_dead), PREFIX],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=self.base_env(),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertTrue(self.is_alive(p), "offline Fleet.view() must mark stores unreadable and leave child alive")
        self.assertIn("did not read", res.stdout)

    def test_sweep_judges_leftovers_after_the_landers_steps(self):
        """The lander's steps (`_land_pass`) still write to the stores after their own pass: a store one of them left
        offline proves no end, and the next sweep, its stores read, stops the ended run's child."""
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-after-land" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST).returncode, 0)
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX).returncode, 0)
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        label, qid = claimed[-1]["label"], claimed[-1]["key"]
        sid = "sid-after-land"
        self.assertEqual(self.run_dq("started", qid, "--label", label, "--session", sid).returncode, 0)
        self.assertEqual(
            self.run_dq("ended", "--repo", str(repo), "--branch", branch, "--session", sid,
                        "--outcome", "failed", "--cls", "job", "--code", "done", "--why", "ended").returncode,
            0,
        )
        self.write_run_record(sid, label, repo, branch, "after-land", queue_id=qid, ended=int(time.time()))
        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [p])

        driver = (
            "import importlib.machinery, importlib.util, sys\n"
            "from unittest import mock\n"
            "loader = importlib.machinery.SourceFileLoader('dq_land', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('dq_land', loader)\n"
            "dq = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(dq)\n"
            "orig_stores, orig_land, orig_sl = dq.stores, dq._land_pass, dq.sweep_leftovers\n"
            "made, order = [], []\n"
            "def keep_stores(reg=None):\n"
            "    got = orig_stores(reg)\n"
            "    made.extend(got)\n"
            "    return got\n"
            "def land_offline(h, ctx, land):\n"
            "    order.append('land')\n"
            "    orig_land(h, ctx, land)\n"
            "    for s in made:\n"
            "        s.offline = 'the lease lost to other hosts'\n"
            "def cap_sl(*a):\n"
            "    order.append('leftovers')\n"
            "    return orig_sl(*a)\n"
            "with mock.patch.object(dq, 'stores', keep_stores), mock.patch.object(dq, '_land_pass', land_offline), \\\n"
            "     mock.patch.object(dq, 'sweep_leftovers', cap_sl):\n"
            "    rc = dq.main(['sweep', '--launchctl', sys.argv[2], '--prefix', sys.argv[3]])\n"
            "print('ORDER ' + ' '.join(order))\n"
            "sys.exit(rc)\n"
        )
        res = subprocess.run(
            [sys.executable, "-B", "-c", driver, str(BIN / "dispatch-queue"), str(stub_lc), PREFIX],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=self.base_env(),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("ORDER land leftovers\n", res.stdout)
        self.assertTrue(self.is_alive(p), "a store the lander's steps left offline must prove no end")
        self.assertIn("did not read", res.stdout)

        sw = self.run_dq("sweep", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(sw.returncode, 0, sw.stderr + sw.stdout)
        self.assertTrue(self.wait_dead(p), "the next sweep must stop it")
        self.assertIn("stopped 1 leftover process(es) of demo/after-land", sw.stdout)

    def test_unreadable_queue_repo_fails_closed_in_cli_and_sweep(self):
        """An unreadable `wharf-runs/queue-repo` config file fails closed instead of silently
        omitting the open fleet store and stopping a live run's child."""
        if os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000")
        _qbare, repo = self.init_queue_home()
        branch = "claude/%s/2026-12-26-liveq" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", branch, "--host", HOST).returncode, 0)
        stub_lc = self.tmp / "stub-lc"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX).returncode, 0)
        claimed = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed"]
        label, qid = claimed[-1]["label"], claimed[-1]["key"]
        sid = "sid-liveq"
        self.assertEqual(self.run_dq("started", qid, "--label", label, "--session", sid).returncode, 0)
        # Local record ended, while the fleet entry is still running.
        self.write_run_record(sid, label, repo, branch, "liveq", queue_id=qid, ended=int(time.time()))

        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [p])

        qfile = self.cfg / "wharf-runs" / "queue-repo"
        os.chmod(qfile, 0o000)
        self.chmod_restore.append((qfile, 0o644))

        r1 = self.run_cli("sweep")
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        self.assertTrue(self.is_alive(p), "unreadable queue-repo must fail closed in CLI sweep")
        self.assertIn("did not read", r1.stdout)

        r2 = self.run_dq("sweep", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        self.assertTrue(self.is_alive(p), "unreadable queue-repo must fail closed in dispatch-queue sweep")
        self.assertIn("did not read", r2.stdout)

    def test_unreadable_claims_dir_and_parent_fail_closed(self):
        """`_read_claims` fails closed on mode-000 claims/, non-directory claims, and mode-000 parent."""
        if os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000")
        cdir = self.home / "Library" / "Caches" / "run-seed" / "queue" / "claims"
        (cdir / "c1.json").write_text(json.dumps({"label": "x"}), encoding="utf-8")

        with mock.patch.dict(os.environ, self.base_env(), clear=True):
            os.chmod(cdir, 0o000)
            self.chmod_restore.append((cdir, 0o755))
            claims, err = rl._read_claims()
            os.chmod(cdir, 0o755)
            self.assertIsNone(claims)
            self.assertIsNotNone(err)

            qdir = cdir.parent
            os.chmod(qdir, 0o000)
            self.chmod_restore.append((qdir, 0o755))
            claims_p, err_p = rl._read_claims()
            os.chmod(qdir, 0o755)
            self.assertIsNone(claims_p)
            self.assertIsNotNone(err_p)

            shutil.rmtree(cdir)
            cdir.write_text("not a dir\n", encoding="utf-8")
            claims_f, err_f = rl._read_claims()
            self.assertIsNone(claims_f)
            self.assertIsNotNone(err_f)

    def test_unreadable_non_run_cgroup_procs_and_symlinks_reported(self):
        """Unreadable or symlinked cgroup.procs and symlinked entries in non-run cgroups are
        reported in one line instead of silently dropped."""
        if os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000")
        other = self.make_unit_cgroup("other.service", [])
        pf = other / "cgroup.procs"
        os.chmod(pf, 0o000)
        self.chmod_restore.append((pf, 0o644))

        r1 = self.run_cli("sweep")
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        l1 = [ln for ln in r1.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(l1), 1, l1)
        self.assertIn("other.service", l1[0])
        self.assertIn("did not read", l1[0])

        os.chmod(pf, 0o644)
        pf.unlink()
        pf.symlink_to(self.tmp)
        r2 = self.run_cli("sweep")
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        l2 = [ln for ln in r2.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(l2), 1, l2)
        self.assertIn("other.service", l2[0])
        self.assertIn("did not read", l2[0])

        shutil.rmtree(other)
        (self.app_slice / "linked-other.service").symlink_to(self.tmp)
        r3 = self.run_cli("sweep")
        self.assertEqual(r3.returncode, 0, r3.stderr + r3.stdout)
        l3 = [ln for ln in r3.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(l3), 1, l3)
        self.assertIn("linked-other.service", l3[0])
        self.assertIn("did not read", l3[0])

    def test_linked_queue_local_store_still_reads(self):
        """A `queue-local/<scope>` that links to a folder elsewhere is read through the link, as `local_stores()` lists it."""
        there = self.tmp / "other-disk"
        there.mkdir()
        (there / "demo--linked.json").write_text(json.dumps({
            "id": "1", "state": "queued", "repo": str(self.tmp / "proj" / "demo"),
            "branch": "claude/%s/2026-12-26-linked" % HOST, "at": int(time.time())}), encoding="utf-8")
        qlocal = self.home / "Library" / "Caches" / "run-seed" / "queue-local"
        qlocal.mkdir(parents=True)
        (qlocal / "myscope").symlink_to(there)
        driver = (
            "import importlib.machinery, importlib.util, sys\n"
            "loader = importlib.machinery.SourceFileLoader('dq_link', sys.argv[1])\n"
            "dq = importlib.util.module_from_spec(importlib.util.spec_from_loader('dq_link', loader))\n"
            "sys.modules['dq_link'] = dq\n"
            "loader.exec_module(dq)\n"
            "print([(st.name, sorted(st.entries())) for st in dq.local_stores()])\n"
        )
        r = subprocess.run([sys.executable, "-B", "-c", driver, str(BIN / "dispatch-queue")], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60, env=self.base_env())
        self.assertIn("('local=myscope', ['demo--linked'])", r.stdout, r.stderr)

    def test_unreadable_queue_local_dir_fails_closed_in_cli_and_sweep(self):
        """A mode-000 `queue-local/<scope>/` (or `queue-local/`) directory raises `Torn` in
        `Local._read()` and fails closed in both `run_leftovers` CLI and `dispatch-queue sweep`,
        never treating a live local-scope run as ended."""
        if os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000")
        repo = self.tmp / "proj" / "demo"
        repo.mkdir(parents=True)
        label = "%s.dispatch.demo.locperm.q202612261835001234561" % PREFIX
        sid = "sid-locperm"
        branch = "claude/%s/2026-12-26-locperm" % HOST
        qid = "local=myscope:demo--locperm"
        qlocal = self.home / "Library" / "Caches" / "run-seed" / "queue-local"
        sdir = qlocal / "myscope"
        sdir.mkdir(parents=True)
        (sdir / "demo--locperm.json").write_text(json.dumps({
            "id": "1",
            "state": "running",
            "repo": str(repo),
            "branch": branch,
            "running_on": HOST,
            "claimed_by": HOST,
            "claimed_at": int(time.time()) - 60,
            "job": label,
            "session": sid,
        }), encoding="utf-8")
        # Local run record ended while the local queue entry is still `running`.
        self.write_run_record(sid, label, repo, branch, "locperm", queue_id=qid, ended=int(time.time()))

        p = self.spawn_detached()
        self.set_unit_state(label, active="inactive")
        self.make_unit_cgroup("%s.service" % label, [p])

        stub_lc = self.tmp / "stub-lc-loc"
        stub_lc.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)

        os.chmod(sdir, 0o000)
        self.chmod_restore.append((sdir, 0o755))

        # 1. CLI sweep fails closed and leaves process alive.
        r1 = self.run_cli("sweep")
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        self.assertTrue(self.is_alive(p), "mode-000 queue-local/<scope> must fail closed in CLI sweep")
        self.assertIn("did not read", r1.stdout)

        # 2. `dispatch-queue sweep` also fails closed and leaves process alive.
        r2 = self.run_dq("sweep", "--launchctl", str(stub_lc), "--prefix", PREFIX)
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        self.assertTrue(self.is_alive(p), "mode-000 queue-local/<scope> must fail closed in dispatch-queue sweep")
        self.assertIn("did not read", r2.stdout)

        # 3. `queue-local/` itself mode-000 also fails closed.
        os.chmod(sdir, 0o755)
        os.chmod(qlocal, 0o000)
        self.chmod_restore.append((qlocal, 0o755))
        r3 = self.run_cli("sweep")
        self.assertEqual(r3.returncode, 0, r3.stderr + r3.stdout)
        self.assertTrue(self.is_alive(p), "mode-000 queue-local/ must fail closed in CLI sweep")
        self.assertIn("did not read", r3.stdout)

    def test_busy_clone_lock_outbox_deferral_sets_offline_and_fails_closed(self):
        """When `Fleet.locked` raises `Unreachable` (busy clone.lock) during `Fleet.do()`, `s.offline`
        must be set on outbox deferral so `cmd_fire('refused')` marks its event `offline=True`,
        `_read_cached_queue_state()` ignores unpushed outbox ops, and `_sweep` marks
        `stores_unreadable=True`, skips `run-died`, and leaves processes alive."""
        _qbare, repo = self.init_queue_home()
        stub_lc = self.tmp / "stub-lc-lock"
        stub_lc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(stub_lc, 0o755)

        # Case 1: cmd_fire("refused") hitting busy clone.lock inside Fleet.do()
        br1 = "claude/%s/2026-12-26-lock-fire" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", br1, "--host", HOST).returncode, 0)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX).returncode, 0)
        claimed1 = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed" and ev.get("key", "").endswith("--lock-fire")]
        label1, qid1 = claimed1[-1]["label"], claimed1[-1]["key"]
        self.assertEqual(self.run_dq("started", qid1, "--label", label1, "--session", "sid-lf1").returncode, 0)

        driver1 = (
            "import importlib.machinery, importlib.util, json, sys\n"
            "from unittest import mock\n"
            "loader = importlib.machinery.SourceFileLoader('dq_l1', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('dq_l1', loader)\n"
            "dq = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(dq)\n"
            "sys.path.insert(0, sys.argv[2])\n"
            "import run_leftovers as rl\n"
            "qid, label, host, prefix = sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6]\n"
            "orig_do = dq.Fleet.do\n"
            "seen_off = []\n"
            "def locked_do(self_f, *a, **kw):\n"
            "    with mock.patch.object(self_f, 'locked', side_effect=dq.Unreachable('busy clone.lock')):\n"
            "        res = orig_do(self_f, *a, **kw)\n"
            "    seen_off.append(self_f.offline)\n"
            "    return res\n"
            "with mock.patch.object(dq.Fleet, 'do', locked_do):\n"
            "    rc = dq.main(['refused', qid, '--label', label, '--why', 'tmp', '--host', host, '--prefix', prefix])\n"
            "s = dq.Fleet(dq.home())\n"
            "ob_n = len(s.ob_ops())\n"
            "rem_state = s.read(s.fetch()).get(qid.partition(':')[2], {}).get('state')\n"
            "ents, unr, recs, _err = rl._read_cached_queue_state()\n"
            "evs = rl._read_queue_events()\n"
            "uinfo = rl.run_unit_info(label + '.service', (prefix,))\n"
            "ended, q_unr, why, _desc, _m = rl.prove_run_ended(label, uinfo, ents, unr, [], [], evs, host)\n"
            "ref_ev = [e for e in evs if e.get('event') == 'refused' and e.get('job') == label][-1]\n"
            "print('L1 ' + json.dumps({'rc': rc, 'off': bool(seen_off and seen_off[-1]), 'ob': ob_n,\n"
            "      'rem': rem_state, 'ev_off': bool(ref_ev.get('offline')), 'ended': ended, 'q_unr': q_unr, 'why': why}))\n"
        )
        r1 = subprocess.run(
            [sys.executable, "-B", "-c", driver1, str(BIN / "dispatch-queue"), str(LIB), qid1, label1, HOST, PREFIX],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=self.base_env(),
        )
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        l1 = [ln for ln in r1.stdout.splitlines() if ln.startswith("L1 ")]
        self.assertEqual(len(l1), 1, r1.stdout)
        d1 = json.loads(l1[0][3:])
        self.assertEqual(d1["rc"], 0, d1)
        self.assertTrue(d1["off"], "Fleet.offline must be set on busy-lock deferral: %s" % d1)
        self.assertEqual(d1["ob"], 1, d1)
        self.assertEqual(d1["rem"], "running", d1)
        self.assertTrue(d1["ev_off"], "refused event must carry offline=True on busy-lock deferral: %s" % d1)
        self.assertFalse(d1["ended"], "outbox-deferred refused must not prove run ended: %s" % d1)

        # Clear outbox before Case 2 so Case 2 starts clean.
        for p_ob in (self.home / "Library" / "Caches" / "run-seed" / "queue" / "outbox").glob("*.json"):
            p_ob.unlink()

        # Case 2: _sweep with died_op hitting busy clone.lock inside Fleet.do()
        br2 = "claude/%s/2026-12-26-lock-sweep" % HOST
        self.assertEqual(self.run_dq("enqueue", "--repo", str(repo), "--branch", br2, "--host", HOST).returncode, 0)
        self.assertEqual(self.run_dq("claim", "--launchctl", str(stub_lc), "--prefix", PREFIX).returncode, 0)
        claimed2 = [ev for ev in self.read_queue_events() if ev.get("event") == "claimed" and ev.get("key", "").endswith("--lock-sweep")]
        label2, qid2 = claimed2[-1]["label"], claimed2[-1]["key"]
        sid2 = "sid-ls2"
        self.assertEqual(self.run_dq("started", qid2, "--label", label2, "--session", sid2).returncode, 0)
        short = subprocess.Popen([sys.executable, "-c", "pass"])
        short.wait(timeout=5)
        rec_path2 = self.write_run_record(sid2, label2, repo, br2, "lock-sweep", queue_id=qid2, ended=None, pid=short.pid)

        runaway = self.spawn_detached()
        self.set_unit_state(label2, active="inactive")
        self.make_unit_cgroup("%s.service" % label2, [runaway])
        stub_lc_dead = self.tmp / "stub-lc-dead2"
        stub_lc_dead.write_text("#!/bin/sh\nexit 113\n", encoding="utf-8")
        os.chmod(stub_lc_dead, 0o755)

        driver2 = (
            "import importlib.machinery, importlib.util, json, sys\n"
            "from unittest import mock\n"
            "loader = importlib.machinery.SourceFileLoader('dq_l2', sys.argv[1])\n"
            "spec = importlib.util.spec_from_loader('dq_l2', loader)\n"
            "dq = importlib.util.module_from_spec(spec)\n"
            "loader.exec_module(dq)\n"
            "orig_do = dq.Fleet.do\n"
            "orig_sl = dq.sweep_leftovers\n"
            "sl_seen = []\n"
            "def locked_do(self_f, ops, why, *a, **kw):\n"
            "    if any(o.get('op') in ('remove', 'settle') for o in ops):\n"
            "        with mock.patch.object(self_f, 'locked', side_effect=dq.Unreachable('busy clone.lock')):\n"
            "            return orig_do(self_f, ops, why, *a, **kw)\n"
            "    return orig_do(self_f, ops, why, *a, **kw)\n"
            "def cap_sl(ctx, sw_stores, unread, h):\n"
            "    sl_seen.append((bool(unread), [bool(getattr(s, 'offline', None)) for s in (sw_stores or ())]))\n"
            "    return orig_sl(ctx, sw_stores, unread, h)\n"
            "with mock.patch.object(dq.Fleet, 'do', locked_do), \\\n"
            "     mock.patch.object(dq, 'sweep_leftovers', cap_sl):\n"
            "    rc = dq.main(['sweep', '--launchctl', sys.argv[2], '--prefix', sys.argv[3]])\n"
            "s = dq.Fleet(dq.home())\n"
            "ob_n = len(s.ob_ops())\n"
            "print('L2 ' + json.dumps({'rc': rc, 'sl': sl_seen, 'ob': ob_n}))\n"
        )
        later = self.observe_crash(stub_lc_dead, label2)
        r2 = subprocess.run(
            [sys.executable, "-B", "-c", driver2, str(BIN / "dispatch-queue"), str(stub_lc_dead), PREFIX],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env=dict(self.base_env(), **later),
        )
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        l2 = [ln for ln in r2.stdout.splitlines() if ln.startswith("L2 ")]
        self.assertEqual(len(l2), 1, r2.stdout)
        d2 = json.loads(l2[0][3:])
        self.assertEqual(d2["rc"], 0, d2)
        self.assertEqual(d2["ob"], 1, d2)
        self.assertTrue(d2["sl"] and d2["sl"][-1][0], "sweep_leftovers must see stores_unreadable=True: %s" % d2)
        self.assertTrue(any(d2["sl"][-1][1]), "Fleet.offline must stay set for sweep_leftovers: %s" % d2)
        self.assertTrue(self.is_alive(runaway), "busy-lock deferred died_op must leave runaway child alive")
        self.assertIsNone(json.loads(rec_path2.read_text(encoding="utf-8")).get("ended"))
        died2 = [ev for ev in self.read_queue_events() if ev.get("event") == "run-died" and ev.get("job") == label2]
        self.assertEqual(died2, [], "run-died must not be emitted when died_op was deferred to outbox")


class PlatformAndSafetyGuards(BaseCase):
    def test_inactive_on_macos_without_override(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("RUN_LEFTOVERS_CGROUP", "SYSTEMD_LAUNCHCTL_CGROUP")}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "platform", "darwin"):
            self.assertFalse(rl.active_here())

    def test_inactive_for_stub_launchctl_and_temp_home_without_override(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("RUN_LEFTOVERS_CGROUP", "SYSTEMD_LAUNCHCTL_CGROUP")}
        env["HOME"] = str(self.home)
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "platform", "linux"):
            self.assertFalse(rl.active_here(launchctl="/tmp/fake-launchctl"))
            self.assertFalse(rl.active_here(launchctl=str(BIN / "systemd-launchctl")))
        env_ci = dict(env, HOME="/runner/actions-runner/_work/_temp/rl-ci/u")
        with mock.patch.dict(os.environ, env_ci, clear=True), mock.patch.object(sys, "platform", "linux"):
            self.assertFalse(rl.active_here(launchctl=str(BIN / "systemd-launchctl")))


if __name__ == "__main__":
    loader = unittest.TestLoader()
    if len(sys.argv) > 1:
        suite = unittest.TestSuite()
        for name in sys.argv[1:]:
            suite.addTests(loader.loadTestsFromName(name, sys.modules[__name__]))
    else:
        suite = loader.loadTestsFromModule(sys.modules[__name__])
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)

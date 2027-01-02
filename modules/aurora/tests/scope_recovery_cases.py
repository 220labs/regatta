"""Recovery of a dead owner's scope (council-pass-redo S7, lib/scope_recovery.py), run by scope-council.sh: real claims, real
process groups, wharf's real council and fence, scratch folders. No vendor, model, login or network; any OS.

    scope_recovery_cases.py --mark <scope> <anchor>    leaves a dead owner's mark and scratch, for scope-pass.sh's replay
"""
import contextlib
import errno
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

MODULE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(MODULE / "lib"), str(MODULE.parent / "regatta" / "hooks"), str(MODULE.parent / "regatta" / "tests")]
import scope_owner as so  # noqa: E402

TMP = os.environ.get("TEST_SCOPE_OWNER_TMPDIR") or ("/private/tmp" if os.path.isdir("/private/tmp") else "/tmp")
GONE = {"shell_pid": 2 ** 22 + 7, "shell_birth": "an ended shell", "supervisor_pid": 2 ** 22 + 8, "supervisor_birth": "an ended supervisor"}
READ_BIRTH, READ_BOOT = so.read_birth, so.read_boot
OTHER = "proc:1" if str(READ_BIRTH(os.getpid())).startswith("proc:") else "Thu Jan  1 00:00:00 1970"   # another process's birth, in this host's words


def leave(scope, anchor, parent, state=None, slots=(1,)):
    """The claim of an owner that died with finished arms, a box and a paper in each: closed, its scratch and record on disk."""
    claim = so.claim(scope, anchor, "2026-12-23", state=state, scratch_parent=parent, **GONE)
    root = Path(claim.scratch_root)
    root.mkdir(mode=0o700)
    claim.register_scratch(claim.token)
    for n in slots:
        box = root / "arms" / str(n) / "box"
        claim.record_worker_intent(claim.token, n, harness="agy", model="m", box=box)
        (box / "copy").mkdir(parents=True)
        (box / "copy" / "a.md").write_text("a copy\n")
        (box / "copy" / "anchor").symlink_to(anchor)   # a link back to the real files: never followed
        (box.parent / "paper.md").write_text("a paper\n")
        st = os.lstat(box)
        claim.register_worker(claim.token, n, GONE["shell_pid"], pgid=GONE["shell_pid"], birth="an ended worker", box=box)
        claim.finish_worker(claim.token, n, state="done")
        claim.record_debt(claim.token, "arm-%d-0" % n, "box", box, dev=st.st_dev, ino=st.st_ino, parent=box.parent)
    claim.close()
    return claim


if __name__ == "__main__" and sys.argv[1:2] == ["--mark"]:
    print(leave(sys.argv[2], sys.argv[3], os.path.realpath(tempfile.mkdtemp(prefix="aurora-s7-", dir=TMP))).scratch_root)
    sys.exit(0)

import own_config  # noqa: E402

if not os.environ.get("SCOPE_COUNCIL_T"):
    sys.exit("scope_recovery_cases: run it through scope-council.sh, which makes its scratch home and config")
T = Path(os.environ["SCOPE_COUNCIL_T"]).resolve()
own_config.own(str(T), "scope-council.sh")

import common  # noqa: E402
import scope_arm as sa  # noqa: E402
import scope_council as sc  # noqa: E402
import scope_recovery as sr  # noqa: E402

COUNCIL = common.load_source("council", str(common.tool("council")))
# an owner that starts a worker, a detached group and, where asked, a writer of a real record, then waits to be killed
OWNER = r"""
import os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import scope_owner as so
state, anchor, parent, deaf = sys.argv[2:6]
claim = so.claim("alpha", anchor, "2026-12-23", state=state, scratch_parent=parent)
os.mkdir(claim.scratch_root, 0o700)
claim.register_scratch(claim.token)
box = os.path.join(claim.scratch_root, "arms", "1", "box")
claim.record_worker_intent(claim.token, 1, harness="agy", model="m", box=box)
os.makedirs(os.path.join(box, "copy"))
def start():
    p = subprocess.Popen(["/bin/sh", "-c", ("trap '' TERM; " if deaf == "deaf" else "") + "echo up; while :; do sleep .2; done"],
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    p.stdout.readline()
    return p.pid
worker, group = start(), start()
claim.register_worker(claim.token, 1, worker, pgid=worker, box=box, detached_groups=[group],
                      detached_births={group: so.read_birth(group)})
claim.set_phase(claim.token, "arms")
print(worker, group, flush=True)
time.sleep(120)
"""


class RecoveryCases(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="rec-", dir=str(T))).resolve()
        self.state, self.anchor = self.base / "state", self.base / "anchor"
        self.anchor.mkdir()
        (self.anchor / "real.md").write_text("the real file\n")
        self.parent = Path(tempfile.mkdtemp(prefix="aurora-s7-", dir=TMP)).resolve()
        self.addCleanup(shutil.rmtree, str(self.parent), True)
        self.born = []
        self.addCleanup(self._reap)

    def _reap(self):
        for p in self.born:
            if p.returncode is not None:
                continue
            with p._waitpid_lock:   # do not let a background wait reap the leader before its group is signalled
                if p.returncode is None:
                    with contextlib.suppress(OSError):
                        os.killpg(p.pid, signal.SIGKILL)
            p.wait(timeout=10)

    def live(self):
        """A process of this test's own, leading its group."""
        p = subprocess.Popen(["/bin/sleep", "120"], start_new_session=True, stdin=subprocess.DEVNULL)
        self.born.append(p)
        return p

    def reap_soon(self, p):
        """Reap like init without holding Popen's wait lock while the child is still running."""
        ready = threading.Event()

        def reap():
            while p.poll() is None:
                ready.set()
                time.sleep(.01)
            ready.set()
        threading.Thread(target=reap, daemon=True).start()
        self.assertTrue(ready.wait(10))

    def stop_group(self, pid, birth):
        """A detached fixture is independent of its owner; signal only its still-matching group leader."""
        if not birth or READ_BIRTH(pid) != birth:
            return
        with contextlib.suppress(ProcessLookupError):
            if os.getpgid(pid) != pid:
                return
            try:
                os.killpg(pid, signal.SIGKILL)
            except PermissionError:
                # macOS refuses a kill of an unreaped zombie-only group. EPERM alone proves nothing.
                if sc.group_alive(pid):
                    raise
                return
        end = time.monotonic() + 5
        while sc.group_alive(pid) and time.monotonic() < end:
            time.sleep(.02)
        self.assertFalse(sc.group_alive(pid), "detached fixture group %d survived cleanup" % pid)

    def start_owner(self, deaf=""):
        p = subprocess.Popen([sys.executable, "-c", OWNER, str(MODULE / "lib"), str(self.state), str(self.anchor),
                              str(self.parent), deaf], stdout=subprocess.PIPE, start_new_session=True)
        self.born.append(p)
        self.addCleanup(p.stdout.close)
        groups = [int(n) for n in p.stdout.readline().split()]
        for g in groups:
            self.addCleanup(self.stop_group, g, READ_BIRTH(g))
        self.root = Path(self.record()["scratch"]["root"])
        return p, groups

    def leave(self, **kw):
        claim = leave("alpha", self.anchor, str(self.parent), self.state, **kw)
        self.root = Path(claim.scratch_root)
        return claim

    def open(self):
        """The dead owner's claim, open again for a case to write what that owner had."""
        return contextlib.closing(so.adopt("alpha", state=self.state))

    def recover(self, **kw):
        kw.setdefault("stop_s", 3.0)   # now includes boot, owner checks and construction; tight bounds opt in below
        kw.setdefault("council", lambda: COUNCIL)
        return sr.recover("alpha", state=self.state, **kw)

    def record(self):
        return so.read_record("alpha", state=self.state)

    def settled(self, **kw):
        self.assertEqual(self.recover(**kw), {"state": "settled", "why": []})
        self.assertIsNone(self.record())
        self.assertFalse(os.path.lexists(self.root))
        self.assertEqual((self.anchor / "real.md").read_text(), "the real file\n")

    def held(self, word, state="held", **kw):
        got = self.recover(**kw)
        self.assertEqual(got["state"], state, got)
        self.assertIn(word, " ".join(got["why"]))
        self.assertIsNotNone(self.record())
        return self.record()

    # ---- whose processes these are

    def test_no_mark_makes_nothing(self):
        self.assertEqual(self.recover(), {"state": "clear", "why": []})
        self.assertFalse(self.state.exists())

    def test_cleanup_never_signals_a_reaped_child(self):
        p = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)   # macOS has no /bin/true
        self.born.append(p)
        p.wait(timeout=10)
        with mock.patch.object(os, "killpg") as sent:
            self._reap()
        sent.assert_not_called()

    def test_assertion_failure_teardown_kills_before_waiting(self):
        # A finite lifetime also bounds the regression: an old blocking reaper lets it end naturally, with no kill.
        p = subprocess.Popen(["/bin/sleep", "10"], start_new_session=True)
        self.born.append(p)
        self.reap_soon(p)

        class Failing(unittest.TestCase):
            def runTest(inner):
                inner.addCleanup(self._reap)
                inner.fail("injected recovery assertion failure")
        result, begun = unittest.TestResult(), time.monotonic()
        with mock.patch.object(os, "killpg", wraps=os.killpg) as sent:
            Failing().run(result)
        self.assertEqual((len(result.failures), len(result.errors)), (1, 0))
        self.assertIn("injected recovery assertion failure", result.failures[0][1])
        sent.assert_called_once_with(p.pid, signal.SIGKILL)
        self.assertEqual(p.returncode, -signal.SIGKILL)
        self.assertLess(time.monotonic() - begun, 5)

    def test_boot_probe_obeys_deadline_and_cancellation(self):
        up = self.base / "boot-up"
        for cancel in (False, True):
            self.leave()

            def stalled():
                up.touch()
                time.sleep(60)
            begun = time.monotonic()
            with mock.patch.object(so, "read_boot", stalled):
                self.held("stopped" if cancel else "deadline", stop_s=30 if cancel else .4, cancelled=lambda: cancel and up.exists())
            self.assertLess(time.monotonic() - begun, 20)   # the probe itself sleeps 60
            up.unlink(missing_ok=True)   # a loaded host may not have started it within the short deadline
            self.settled()

    def test_one_boot_probe_keeps_a_current_boot_writer_alive(self):
        self.leave()
        p, count = self.live(), self.base / "boot-count"
        with self.open() as c:
            c._mutate(c.token, lambda d: d.update(boot="boot:earlier"))
            c.record_writer_intent(c.token, "backstops")
            c.register_writer(c.token, "backstops", p.pid, pgid=p.pid, boot=READ_BOOT())

        def observed():
            with count.open("a") as f:
                f.write("x")
            return READ_BOOT()
        with mock.patch.object(so, "read_boot", observed):
            self.held("writer backstops", "busy")
            self.assertIsNone(p.poll())
            self.assertEqual(count.read_text(), "x")
            p.kill()
            p.wait(timeout=10)
            self.settled(stop_s=3.0)
        self.assertEqual(count.read_text(), "xx")

    def test_a_killed_owner_is_stopped_erased_and_retired(self):
        for deaf in ("", "deaf"):
            with self.subTest(deaf=deaf):
                p, groups = self.start_owner(deaf)
                self.assertEqual(self.recover()["state"], "busy")   # its lock is held
                p.kill()
                p.wait(timeout=10)
                p.stdout.close()
                self.assertTrue(all(sc.group_alive(g) for g in groups))
                lock = so.paths("alpha", state=self.state)[1]
                inode = os.lstat(lock).st_ino
                self.settled(stop_s=3.0)
                self.assertFalse(any(sc.group_alive(g) for g in groups))
                self.assertEqual(os.lstat(lock).st_ino, inode)
                so.claim("alpha", self.anchor, "2026-12-30", state=self.state, scratch_parent=str(self.parent)).close()
                so.paths("alpha", state=self.state)[2].unlink()

    def test_failed_recovery_cleans_both_detached_fixture_groups(self):
        groups = []

        class Failing(unittest.TestCase):
            def runTest(inner):
                inner.addCleanup(self.doCleanups)
                p, started = self.start_owner("deaf")
                groups.extend(started)
                p.kill()
                p.wait(timeout=10)
                with mock.patch.object(self, "recover", return_value={"state": "held", "why": ["injected failure"]}):
                    self.settled()
        result = unittest.TestResult()
        Failing().run(result)
        self.assertEqual((len(result.failures), len(result.errors)), (1, 0))
        self.assertEqual(len(groups), 2)
        self.assertFalse(any(sc.group_alive(g) for g in groups))

    def test_an_unreaped_owner_allows_recovery(self):
        p, groups = self.start_owner()
        birth = self.record()["shell"]["birth"]
        p.kill()
        end = time.monotonic() + 10
        while sc.group_alive(p.pid) and time.monotonic() < end:
            time.sleep(.02)
        self.assertFalse(sc.group_alive(p.pid))
        self.assertIsNone(p.returncode)   # the owner's zombie still holds its recorded number and birth
        self.assertEqual(READ_BIRTH(p.pid), birth)
        self.settled()
        self.assertFalse(any(sc.group_alive(g) for g in groups))

    def test_unread_individual_status_keeps_a_matching_owner_uncertain(self):
        p = self.live()
        birth = READ_BIRTH(p.pid)
        for reply in (subprocess.CompletedProcess([], 0, "", ""), subprocess.CompletedProcess([], 1, "Z\n", ""),
                      PermissionError(errno.EPERM, "unread status")):
            with self.subTest(reply=reply):
                options = {"side_effect": reply} if isinstance(reply, Exception) else {"return_value": reply}
                with mock.patch.object(so, "read_birth", return_value=birth), mock.patch.object(subprocess, "run", **options):
                    self.assertEqual(sr.look(p.pid, None, birth), "unread")
        self.assertIsNone(p.poll())

    def test_detached_cleanup_never_signals_a_recycled_identity(self):
        p = self.live()
        birth = READ_BIRTH(p.pid)
        with mock.patch(__name__ + ".READ_BIRTH", return_value=OTHER), mock.patch.object(os, "killpg") as sent:
            self.stop_group(p.pid, birth)
        sent.assert_not_called()
        self.assertIsNone(p.poll())

    def test_detached_cleanup_accepts_eperm_for_a_zombie_only_group(self):
        p = self.live()
        birth = READ_BIRTH(p.pid)
        p.kill()   # leave the leader unreaped, as a killed owner's detached child can be
        end = time.monotonic() + 5
        while sc.group_alive(p.pid) and time.monotonic() < end:
            time.sleep(.02)
        self.assertFalse(sc.group_alive(p.pid))
        self.assertEqual(READ_BIRTH(p.pid), birth)
        self.assertEqual(os.getpgid(p.pid), p.pid)
        send = os.killpg

        def denied(pgid, sig):
            if sig == signal.SIGKILL:
                raise PermissionError(errno.EPERM, "zombie-only group")
            return send(pgid, sig)
        with mock.patch.object(os, "killpg", side_effect=denied) as sent:
            self.stop_group(p.pid, birth)
        sent.assert_any_call(p.pid, signal.SIGKILL)
        p.wait(timeout=10)

    def test_detached_cleanup_keeps_eperm_for_live_or_unread_groups(self):
        p = self.live()
        birth = READ_BIRTH(p.pid)
        for unread in (False, True):
            with self.subTest(unread=unread):
                probe = mock.patch.object(sc, "group_alive", return_value=True) if unread else contextlib.nullcontext()
                with probe, mock.patch.object(os, "killpg", side_effect=PermissionError(errno.EPERM, "refused")):
                    with self.assertRaises(PermissionError):
                        self.stop_group(p.pid, birth)
                self.assertIsNone(p.poll())

    def test_a_living_owner_or_record_writer_is_left_alone(self):
        p = self.live()
        self.leave()
        before = self.record()
        for who in ("shell", "supervisor"):
            with self.subTest(who=who), self.open() as c:
                c._mutate(c.token, lambda d, who=who: d.__setitem__(who, {"pid": p.pid, "birth": READ_BIRTH(p.pid)}))
            with self.subTest(who=who):
                self.assertEqual(self.held("process %d, still runs" % p.pid, "busy")["phase"], "claimed")
            with self.open() as c:
                c._mutate(c.token, lambda d, who=who: d.__setitem__(who, dict(before[who])))
        with self.open() as c:
            c.record_writer_intent(c.token, "backstops")
        self.assertEqual(self.held("never recorded")["phase"], "claimed")
        with self.open() as c:
            c.register_writer(c.token, "backstops", p.pid, pgid=p.pid)
        self.held("writer backstops", "busy")
        self.assertIsNone(p.poll())
        self.assertTrue(self.root.exists())
        p.kill()
        p.wait(timeout=10)
        self.settled()

    def test_a_recycled_number_is_another_process(self):
        p = self.live()
        claim = self.leave()
        with self.open() as c:   # each number is this test's own process by now, with a birth of its own
            c._mutate(c.token, lambda d: d.update(shell={"pid": p.pid, "birth": OTHER}))
            c.record_worker_intent(c.token, 2, harness="agy")
            c.register_worker(c.token, 2, p.pid, pgid=p.pid, birth=OTHER, detached_groups=[p.pid],
                              detached_births={p.pid: OTHER})
        self.settled()
        self.assertIsNone(p.poll())
        self.assertNotEqual(claim.token, "")

    def test_what_cannot_be_told_apart_is_kept_and_never_signalled(self):
        p = self.live()
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2, harness="agy")
            c.register_worker(c.token, 2, GONE["shell_pid"], birth="ended", detached_groups=[p.pid])   # no birth was read of it
        for _ in range(2):   # again: the same answer, and nothing more is lost
            doc = self.held("process %d cannot be told" % p.pid)
            self.assertEqual((doc["workers"]["2"]["state"], doc["phase"], len(doc["debts"])), ("uncertain", "recovering", 1))
        self.assertIsNone(p.poll())
        self.assertTrue((self.root / "arms" / "1" / "box" / "copy" / "a.md").exists())
        with mock.patch.object(so, "read_birth", return_value=None):   # nor one whose birth does not read now
            self.held("cannot be told")
        p.kill()
        p.wait(timeout=10)
        self.settled()

    def test_a_group_whose_leader_is_gone_is_kept(self):
        p = subprocess.Popen(["/bin/sh", "-c", "sleep 120 & echo $!"], start_new_session=True, stdout=subprocess.PIPE)
        self.born.append(p)
        member = int(p.stdout.readline())
        p.stdout.close()
        birth = READ_BIRTH(p.pid) or "read before"
        p.wait(timeout=10)
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2)
            c.register_worker(c.token, 2, p.pid, pgid=p.pid, birth=birth)
        self.held("process %d cannot be told" % p.pid)
        os.kill(member, 0)
        os.kill(member, signal.SIGKILL)
        self.settled(stop_s=3.0)

    def test_a_member_that_outlives_its_leader_s_end_is_ended_too(self):
        p = subprocess.Popen(["/bin/sh", "-c", "(trap '' TERM; echo up; while :; do sleep .2; done) & wait"], start_new_session=True,
                             stdout=subprocess.PIPE)
        self.born.append(p)
        p.stdout.readline()
        self.reap_soon(p)   # reaped at once, as init would
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2, harness="agy")
            c.register_worker(c.token, 2, GONE["shell_pid"], birth="ended", detached_groups=[p.pid],
                              detached_births={p.pid: READ_BIRTH(p.pid)})
        self.settled(stop_s=6.0)
        self.assertFalse(sc.group_alive(p.pid))
        p.stdout.close()

    def test_a_signal_needs_a_look_of_its_own(self):
        p, sent, real, kill = self.live(), [], sr.look, os.killpg   # reads end their own children by it too
        birth, reads = READ_BIRTH(p.pid), sc.Reads()
        self.addCleanup(reads.close)

        def slow(*a):
            time.sleep(.4)   # past what one ask waits for, so that the last answer is given again
            return real(*a)
        handle = sr.Process(reads, p.pid, p.pid, birth)
        with mock.patch.object(sr, "look", slow), mock.patch.object(os, "killpg", lambda pid, sig: sent.append(sig) if pid == p.pid else kill(pid, sig)):
            asks, end = 0, time.monotonic() + 2.0
            while time.monotonic() < end:
                asks += 1
                self.assertFalse(handle.step(time.monotonic() + 1, signal.SIGKILL)[0])
        self.assertTrue(sent)
        self.assertLessEqual(len(sent), 5)   # one to a look, not one to an ask
        self.assertGreater(asks, 2 * len(sent))
        self.assertEqual(set(sent) - {0}, {signal.SIGKILL})

    def test_two_words_for_a_birth_are_no_other_process(self):
        p = self.live()
        self.leave()
        birth = READ_BIRTH(p.pid)
        with self.open() as c:
            c.record_worker_intent(c.token, 2, harness="agy")
            c.register_worker(c.token, 2, p.pid, pgid=p.pid, birth=birth)
        with mock.patch.object(so, "read_birth", return_value="Thu Dec 31 07:24:32 2026" if birth.startswith("proc:") else "proc:7"):
            self.held("process %d cannot be told" % p.pid)
        self.assertIsNone(p.poll())
        self.reap_soon(p)
        self.settled(stop_s=3.0)

    def test_discovery_uses_validated_records_without_lossy_rereads(self):
        self.leave()
        code = ("import subprocess,time; p=subprocess.Popen(['/bin/sleep','120'],start_new_session=True); "
                "print(p.pid,flush=True); time.sleep(120)")
        wrapper = subprocess.Popen([sys.executable, "-c", code], start_new_session=True, stdout=subprocess.PIPE)
        self.born.append(wrapper)
        self.addCleanup(wrapper.stdout.close)
        child = int(wrapper.stdout.readline())
        self.addCleanup(self.stop_group, child, READ_BIRTH(child))
        adapter, runs = sa.codex_adapter(), self.base / "runs"
        runs.mkdir()
        (runs / "codex-1.json").write_text(json.dumps({
            "mode": "research", "council": "%s:arms" % self.root.name, "pid": child, "wrapper": wrapper.pid,
            "proc_start": adapter._pstart(child)}))
        with self.open() as c:
            c.record_worker_intent(c.token, 2, harness="codex", runs=str(runs))
            c.register_worker(c.token, 2, GONE["shell_pid"], birth="ended")
        doc, recent = self.record(), adapter._recent

        def read(_key, fn, _until, default):
            try:
                return fn()
            except OSError:
                return default   # as the bounded Reads child does for a failed probe
        for what in ("ok", "listing", "stat", "load"):
            with self.subTest(what=what), mock.patch.dict(os.environ, {}):
                saved = {}
                worker = sr.Worker(read, doc, doc["workers"]["2"], saved.update)

                def failure():
                    obj, attr = {"listing": (os, "listdir"), "stat": (os.path, "getmtime"), "load": (adapter, "_load")}[what]
                    fault = {"return_value": None} if what == "load" else {"side_effect": OSError("reread failed")}
                    return mock.patch.object(obj, attr, **fault)

                def reread(horizon):
                    if what == "ok":
                        return recent(horizon)
                    with failure():
                        return recent(horizon)   # the real permissive reader suppresses all three failures
                with mock.patch.object(adapter, "_recent", side_effect=reread) as delegated:
                    for _ in range(2):   # the second look formerly proved an ended worker settled, losing both groups
                        self.assertFalse(worker.step(time.monotonic() + 10)[0])
                    delegated.assert_not_called()
                self.assertEqual(set(worker.parts) - {GONE["shell_pid"]}, {wrapper.pid, child})
                self.assertEqual(set(saved), {wrapper.pid, child})
                self.assertTrue(all(saved.values()))
                self.assertTrue(self.root.exists())
                if what != "ok":   # failure in the first read itself must retain uncertainty too
                    saved.clear()
                    worker = sr.Worker(read, doc, doc["workers"]["2"], saved.update)
                    with failure():
                        for _ in range(2):
                            ended, why = worker.step(time.monotonic() + 10)
                            self.assertFalse(ended)
                            self.assertIn("does not read", why)
                    self.assertFalse(saved)

    def test_a_codex_record_that_does_not_read_holds(self):
        adapter, runs = sa.codex_adapter(), self.base / "runs"
        for what in ("missing", "torn", "elsewhere"):
            with self.subTest(what=what), mock.patch.dict(os.environ, {"HARNESS_RUNS_DIR": str(self.base / "another")}):
                p = self.live()
                self.leave()
                runs.mkdir()
                rec, text = runs / "codex-1.json", json.dumps({
                    "mode": "research", "council": "%s:arms" % self.root.name, "pid": p.pid, "wrapper": GONE["shell_pid"],
                    "proc_start": adapter._pstart(p.pid)})
                rec.write_text(text)
                with self.open() as c:
                    c.record_worker_intent(c.token, 2, harness="codex", runs=str(runs))
                    c.register_worker(c.token, 2, GONE["shell_pid"], birth="ended")
                if what == "missing":
                    runs.rename(self.base / "aside")
                elif what == "torn":
                    rec.write_text(text[:40])
                if what != "elsewhere":
                    self.held("does not read")
                    self.assertIsNone(p.poll())
                if what == "missing":
                    (self.base / "aside").rename(runs)
                rec.write_text(text)
                self.reap_soon(p)
                self.settled(stop_s=6.0)
                self.assertFalse(sc.group_alive(p.pid))
                shutil.rmtree(runs)

    def test_codex_groups_are_ended_by_harness_record(self):
        p = self.live()
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2, harness="codex")
            c.register_worker(c.token, 2, GONE["shell_pid"], birth="ended", detached_groups=[p.pid])
        adapter = mock.patch.object(sa, "codex_adapter", return_value=mock.Mock(_runs_dir=lambda: str(self.anchor)))
        with adapter, mock.patch.object(sa, "codex_groups", side_effect=OSError):
            self.held("does not read")
        with adapter, mock.patch.object(sa, "codex_groups", return_value=(set(), True)):
            self.held("may still start")
        self.assertIsNone(p.poll())
        asked = []

        def named(council, horizon, *, records=None):
            asked.append((council, horizon))
            self.assertEqual(council, "%s:arms" % self.root.name)
            self.assertGreaterEqual(horizon, sr.CODEX_SLACK)
            # This reader runs in a fork: it cannot reap the test parent's child through its copied Popen handle.
            return ({p.pid} if sa.alive(p.pid) else set()), False
        self.reap_soon(p)   # reaped at once, as init would
        with adapter, mock.patch.object(sa, "codex_groups", named):
            self.settled(stop_s=6.0)
        self.assertFalse(sc.group_alive(p.pid))

    def test_an_orphan_of_a_codex_group_nobody_recorded_is_kept(self):
        runs = self.base / "runs"
        runs.mkdir()
        code = ("import subprocess; p=subprocess.Popen(['/bin/sleep','120'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL); "
                "print(p.pid,flush=True)")
        leader = subprocess.Popen([sys.executable, "-c", code], start_new_session=True, stdout=subprocess.PIPE)
        with leader.stdout:
            member = int(leader.stdout.readline())
        born = READ_BIRTH(member)

        def end():
            if born and READ_BIRTH(member) == born:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(member, signal.SIGKILL)
        self.addCleanup(end)
        leader.wait(timeout=10)
        self.assertTrue(sc.group_alive(leader.pid))
        self.leave()
        (runs / "codex-1.json").write_text(json.dumps({
            "mode": "research", "council": "%s:arms" % self.root.name, "pid": leader.pid, "wrapper": GONE["shell_pid"],
            "proc_start": "its leader ended"}))
        with self.open() as c:
            c.record_worker_intent(c.token, 2, harness="codex", runs=str(runs))
            c.register_worker(c.token, 2, GONE["shell_pid"], birth="ended")
        self.held("may still start or go on")
        self.assertEqual(READ_BIRTH(member), born)   # never signalled: nothing says whose it is
        self.assertTrue(self.root.exists())
        end()
        late = time.monotonic() + 10
        while sc.group_alive(leader.pid) and time.monotonic() < late:
            time.sleep(.02)
        self.settled()

    def test_an_unread_owner_is_named(self):
        self.leave()
        with mock.patch.object(sr, "look", lambda *_a: "unread"):
            self.held("its shell, process %d, cannot be told" % GONE["shell_pid"], stop_s=.6)
        self.settled()

    def test_discovery_write_failure_keeps_one_worker_and_stops_the_other(self):
        for replaced in (False, True):
            with self.subTest(replaced=replaced):
                self.leave()
                wrapper, discovered, other = self.live(), self.live(), self.live()
                for p in (wrapper, discovered, other):
                    self.reap_soon(p)
                with self.open() as c:
                    c.record_worker_intent(c.token, 2, harness="codex")
                    c.register_worker(c.token, 2, wrapper.pid, pgid=wrapper.pid)
                    c.record_worker_intent(c.token, 3, harness="agy")
                    c.register_worker(c.token, 3, other.pid, pgid=other.pid)
                debts, failed, write = self.record()["debts"], [], so._write_record_bytes

                def refuses_discovery(state_dir, path, payload):
                    doc = json.loads(payload)
                    if discovered.pid in doc["workers"]["2"]["detached_groups"] and not failed:
                        failed.append(True)
                        if replaced:
                            write(state_dir, path, payload)
                        raise so.PersistError("discovery write failed", replaced=replaced)
                    return write(state_dir, path, payload)
                with mock.patch.object(sr, "codex_record", return_value=({discovered.pid}, False)):
                    with mock.patch.object(so, "_write_record_bytes", refuses_discovery), \
                            mock.patch.object(os, "killpg", wraps=os.killpg) as sent:
                        doc = self.held("discovery write failed")
                    self.assertEqual(failed, [True])
                    sent.assert_any_call(other.pid, signal.SIGTERM)
                    self.assertFalse(any(call.args[0] in (wrapper.pid, discovered.pid) for call in sent.call_args_list))
                    self.assertIsNone(wrapper.poll())
                    self.assertIsNone(discovered.poll())
                    self.assertFalse(sc.group_alive(other.pid))
                    self.assertEqual((doc["workers"]["2"]["state"], doc["workers"]["3"]["state"]), ("uncertain", "stopped"))
                    self.assertEqual(doc["debts"], debts)
                    self.assertTrue(self.root.exists())
                    self.settled(stop_s=6.0)   # the next invocation retries under the same lock

    def test_discovered_groups_survive_interrupted_recovery(self):
        class Interrupted(BaseException):
            pass
        for uncertain in (False, True):
            self.leave()
            code = ("import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c',"
                    "'import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); print(1,flush=True); time.sleep(120)'],"
                    "stdout=subprocess.PIPE); p.stdout.readline(); print(p.pid,flush=True); time.sleep(120)")
            leader = subprocess.Popen([sys.executable, "-c", code], start_new_session=True, stdout=subprocess.PIPE)
            self.born.append(leader)
            member = int(leader.stdout.readline())
            leader.stdout.close()
            born, member_birth = READ_BIRTH(leader.pid), READ_BIRTH(member)

            def drop(member=member, birth=member_birth):
                if birth and READ_BIRTH(member) == birth:
                    with contextlib.suppress(OSError):
                        os.kill(member, signal.SIGKILL)
            self.addCleanup(drop)
            with self.open() as c:
                c.record_worker_intent(c.token, 2, harness="codex")
                c.register_worker(c.token, 2, GONE["shell_pid"], birth="ended")
                if uncertain:
                    c.finish_worker(c.token, 2, state="uncertain")
            step = sr.Process.step

            def interrupted(part, until, sig=None):
                if part.pid == leader.pid and sig:
                    saved = self.record()["workers"]["2"]
                    self.assertIn(leader.pid, saved["detached_groups"])
                    self.assertEqual(saved["detached_births"][str(leader.pid)], born)
                got = step(part, until, signal.SIGTERM if part.pid == leader.pid else sig)
                if part.pid == leader.pid and part.sent:
                    leader.wait(timeout=10)
                    raise Interrupted()
                return got
            with mock.patch.object(sr, "codex_record", return_value=({leader.pid}, False)), \
                    mock.patch.object(sr.Process, "step", interrupted), self.assertRaises(Interrupted):
                self.recover(stop_s=3.0)
            with mock.patch.object(sr, "codex_record", return_value=(set(), False)):
                self.held("process %d cannot be told" % leader.pid)
                os.kill(member, 0)
                self.assertTrue((self.root / "arms/1/box/copy/a.md").exists())
                drop()
                self.settled(stop_s=3.0)

    def test_the_pen_is_followed_by_the_handle_given(self):
        self.leave()
        with self.open() as c:
            c.record_pen_intent(c.token, "attempt-1", harness="codex")
            c.register_pen(c.token, session_id="s-1")
        self.assertEqual(self.held("nothing here reads the pen")["pen"]["state"], "uncertain")
        told = []

        class Pen:
            def __init__(self, _reads, entry):
                self.entry = entry

            def step(self, _until, sig=None):
                told.append((self.entry["session_id"], sig))
                return len(told) > 2, "its session still runs"
        self.settled(pen=Pen)
        self.assertEqual(told[0], ("s-1", signal.SIGTERM))

    # ---- a restart

    def test_a_restart_ends_every_process_and_an_emptied_root_settles(self):
        p = self.live()
        self.leave()
        with self.open() as c:
            c._mutate(c.token, lambda d: d.update(boot="boot:earlier", shell={"pid": p.pid, "birth": READ_BIRTH(p.pid)}))
            c.record_worker_intent(c.token, 2, harness="codex")
            c.register_worker(c.token, 2, p.pid, pgid=p.pid)
            c.record_pen_intent(c.token, "attempt-1")
            c._mutate(c.token, lambda d: d["scratch"].update(parent_dev=d["scratch"]["parent_dev"] + 1))   # disks numbered anew
        shutil.rmtree(self.root)
        self.settled(council=lambda: self.fail("no scratch is left to ask council about"))
        self.assertIsNone(p.poll())

    def test_a_restart_proves_no_volume_by_its_root_s_inode(self):
        def renumbered(d):
            d.update(boot="boot:earlier")
            d["scratch"].update(parent_dev=d["scratch"]["parent_dev"] + 1)
        self.leave()
        with self.open() as c:
            c._mutate(c.token, renumbered)
        shutil.rmtree(self.root)
        is_mount = os.path.ismount
        with mock.patch.object(os.path, "ismount", lambda p: str(p) == str(self.parent) or is_mount(p)):
            with mock.patch.object(so, "_memory_mount", lambda _p: False):
                self.assertEqual(len(self.held("another volume")["debts"]), 1)
            with mock.patch.object(so, "_memory_mount", lambda _p: True):   # its restart emptied it
                self.settled()

    def test_a_memory_mount_is_told_by_the_mount_table(self):
        table = self.base / "mountinfo"
        table.write_text("21 1 8:1 / / rw - ext4 /dev/a rw\n22 21 0:5 / /a\\040b rw shared:1 - tmpfs tmpfs rw\n"
                         "23 21 0:6 / /under rw - tmpfs tmpfs rw\n24 23 8:2 / /under rw - ext4 /dev/b rw\n")
        got = {p: so._memory_mount(p, table) for p in ("/", "/a b", "/under", "/none")}
        self.assertEqual(got, {"/": False, "/a b": True, "/under": False, "/none": False})
        self.assertFalse(so._memory_mount("/a b", self.base / "absent"))

    def test_an_unknown_boot_proves_nothing(self):
        p = self.live()
        self.leave()
        with self.open() as c:
            c._mutate(c.token, lambda d: d.update(boot="boot:earlier", shell={"pid": p.pid, "birth": READ_BIRTH(p.pid)}))
        with mock.patch.object(so, "read_boot", return_value=None):
            self.held("still runs", "busy")
        self.assertEqual(READ_BOOT(), READ_BOOT())
        self.assertTrue(READ_BOOT())

    def test_a_missing_or_other_parent_holds(self):
        for boot in (None, "boot:earlier"):
            for remade in (False, True):
                with self.subTest(boot=boot, remade=remade):
                    self.leave()
                    if boot:
                        with self.open() as c:
                            c._mutate(c.token, lambda d, boot=boot: d.update(boot=boot))
                    aside = self.parent.with_name(self.parent.name + "-aside")
                    self.parent.rename(aside)
                    if remade:
                        self.parent.mkdir()
                    doc = self.held("scratch parent")
                    self.assertEqual(len(doc["debts"]), 1)
                    if remade:
                        self.parent.rmdir()
                    aside.rename(self.parent)
                    self.assertTrue(self.root.exists())
                    if boot:   # a scratch that outlived the boot goes too
                        self.assertTrue(so.rebooted(doc))
                    self.settled()

    # ---- finding 1: what was not removed is never said to be

    def test_a_failed_close_deletion_or_removal_is_owed_and_retried(self):
        rmtree, fence = shutil.rmtree, COUNCIL.fence

        def spares_boxes(path, ignore_errors=False, **kw):
            if not ignore_errors:
                rmtree(path, **kw)

        def refuses_root(path, ignore_errors=False, **kw):
            if not ignore_errors:
                raise PermissionError(1, "not permitted", str(path))
            rmtree(path, ignore_errors=True)
        for name, patch in (("close", mock.patch.object(fence.os, "rename", side_effect=OSError(1, "uchg"))),
                            ("deletion", mock.patch.object(shutil, "rmtree", spares_boxes)),
                            ("root", mock.patch.object(shutil, "rmtree", refuses_root))):
            with self.subTest(name=name):
                self.leave(slots=(1, 2))
                (self.root / "arms" / "1" / "paper.md.part").write_text("an answer whose rename failed\n")
                want = {(d["id"], d["dev"], d["ino"]) for d in self.record()["debts"]}
                for _ in range(2):
                    with patch:
                        doc = self.held("not permitted" if name == "root" else "not removed")
                    self.assertLessEqual(want, {(d["id"], d["dev"], d["ino"]) for d in doc["debts"]})
                    self.assertEqual((doc["scratch"]["state"], doc["writers"][sr.CLEANUP]["state"]), ("created", "failed"))
                    self.assertTrue((self.root / "arms" / "1" / "paper.md.part").exists())
                self.settled()

    def test_a_box_no_debt_names_yet_is_owed_once_it_stays(self):
        self.leave()
        with self.open() as c:
            c.clear_debt(c.token, "arm-1-0")   # its owner died before it wrote one
        with mock.patch.object(shutil, "rmtree", lambda *_a, **_k: None):
            debt, = self.held("not removed")["debts"]
        self.assertIn("box.closed-", debt["path"])
        self.assertEqual((debt["dev"], debt["ino"]), (os.lstat(debt["path"]).st_dev, os.lstat(debt["path"]).st_ino))
        self.settled()

    def test_a_recovery_killed_in_its_cleanup_is_taken_up(self):
        self.killed_in_cleanup()

    def test_a_cleanup_of_this_boot_is_not_taken_for_an_earlier_one_s(self):
        self.killed_in_cleanup("boot:earlier")

    def killed_in_cleanup(self, boot=None):
        self.leave(slots=(1, 2))
        if boot:
            with self.open() as c:
                c._mutate(c.token, lambda d: d.update(boot=boot))
        up, real = self.base / "up", COUNCIL.drop_boxes

        def slow(root):
            COUNCIL.fence.drop_box(os.path.join(root, "arms", "1", "box"), shared=True)
            up.touch()
            time.sleep(60)
        pid = os.fork()
        if pid == 0:
            try:
                COUNCIL.drop_boxes = slow
                self.recover()
            finally:
                os._exit(0)
        end = time.monotonic() + 20
        while not up.exists() and time.monotonic() < end:
            time.sleep(.02)
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
        w = self.record()["writers"][sr.CLEANUP]
        self.assertEqual(w["state"], "running")
        self.assertTrue(sc.group_alive(w["pid"]))   # it outlived the recovery that started it
        self.assertFalse((self.root / "arms" / "1" / "box").exists())
        self.assertIs(COUNCIL.drop_boxes, real)
        self.assertIn(("writer %s" % sr.CLEANUP, w["pid"], "ours"), sr.verdicts(self.record()))
        self.settled(stop_s=3.0)
        self.assertFalse(sc.group_alive(w["pid"]))

    def test_a_cleanup_that_hangs_or_is_cancelled_holds(self):
        self.leave()
        with mock.patch.object(COUNCIL, "drop_boxes", lambda _root: time.sleep(60)):
            self.assertEqual(self.held("did not end in time", clean_s=.5)["writers"][sr.CLEANUP]["state"], "failed")
        begun = time.monotonic()
        with mock.patch.object(sr, "boxes", lambda root: time.sleep(60)), mock.patch.object(sr, "JUDGE", 1.0):
            self.held("did not end in time", clean_s=.5)   # nor is the disk asked by recovery itself
        with mock.patch.object(sr, "is_root", lambda *_a: time.sleep(60)):
            self.held("does not answer", clean_s=.5)
        self.assertLess(time.monotonic() - begun, 30)
        self.assertEqual(self.held("stopped before", cancelled=lambda: True)["phase"], "recovering")
        self.settled()

    def test_cancellation_at_cleanup_acknowledgement_keeps_debts(self):
        self.leave()
        stopped, finish = [False], so.OwnerClaim.finish_writer

        def finished(claim, *args, **kw):
            got = finish(claim, *args, **kw)
            stopped[0] = True
            return got
        with mock.patch.object(so.OwnerClaim, "finish_writer", finished):
            doc = self.held("stopped", cancelled=lambda: stopped[0])
        self.assertEqual(doc["scratch"]["state"], "created")
        self.assertTrue(doc["debts"])
        self.assertFalse(self.root.exists())
        self.settled()

    def test_cleanup_stays_gated_when_registration_is_cancelled_or_late(self):
        for when, unread in (("birth", False), ("register", False), ("deadline", False), ("birth", True)):
            with self.subTest(when=when, unread=unread):
                self.leave()
                debts = self.record()["debts"]
                stopped, offset = [False], [0]
                born, register, clock = sc.Reads.born, so.OwnerClaim.register_writer, time.monotonic
                marker, erase = self.base / ("erased-%s-%s" % (when, unread)), sr.erase
                start, gates = sc._Call, []

                def aborted():
                    if when == "deadline":
                        offset[0] = 1000
                    else:
                        stopped[0] = True

                def observed(reads, *args):
                    got = born(reads, *args)
                    if when == "birth":
                        aborted()
                    return got

                def registered(claim, *args, **kw):
                    got = register(claim, *args, **kw)
                    if when != "birth":
                        aborted()
                    return got

                def eraser(*args):
                    marker.touch()
                    return erase(*args)

                def started(fn):
                    call = start(fn)
                    if fn.__name__ == "run":   # clean's eraser, not its read-only status probes
                        call.release = mock.Mock(wraps=call.release)
                        gates.append(call.release)
                    return call
                alive = mock.patch.object(sc, "group_alive", return_value=True) if unread else contextlib.nullcontext()
                try:
                    with alive, mock.patch.object(sc.Reads, "born", observed), mock.patch.object(sc, "_Call", started), \
                            mock.patch.object(so.OwnerClaim, "register_writer", registered), mock.patch.object(sr, "erase", eraser), \
                            mock.patch.object(time, "monotonic", lambda: clock() + offset[0]):
                        got = self.recover(cancelled=lambda: stopped[0])
                    self.assertEqual(len(gates), 1)
                    gates[0].assert_not_called()
                    self.assertFalse(marker.exists(), "a cancelled or late registration released the eraser")
                    self.assertEqual(got["state"], "held")
                    self.assertIn("deadline" if when == "deadline" else "stopped", " ".join(got["why"]))
                    doc = self.record()
                    self.assertEqual(doc["debts"], debts)
                    self.assertEqual(doc["scratch"]["state"], "created")
                    self.assertEqual(doc["writers"][sr.CLEANUP]["state"], "uncertain" if unread else "failed")
                    self.assertTrue((self.root / "arms/1/box/copy/a.md").exists())
                finally:
                    self.settled()

    def test_cancellation_after_cleanup_keeps_the_mark(self):
        self.leave()
        stopped, clean = [False], sr.clean

        def cleaned(*args, **kw):
            clean(*args, **kw)
            stopped[0] = True
        with mock.patch.object(sr, "clean", cleaned):
            doc = self.held("stopped before retirement", cancelled=lambda: stopped[0])
        self.assertEqual(doc["scratch"]["state"], "removed")
        self.assertFalse(doc["debts"])
        self.settled()

    # ---- whose scratch this is

    def test_a_box_cannot_move_to_another_recorded_parent(self):
        self.leave(slots=(1, 2))
        box = self.root / "arms/1/box"
        moved = self.root / "arms/2/box.closed-moved"
        box.rename(moved)
        for _ in range(2):
            self.held("parent")
            self.assertTrue((moved / "copy/a.md").exists())
            self.assertTrue((self.root / "arms/2/box/copy/a.md").exists())
        moved.rename(box)
        self.settled()

    def test_an_empty_replacement_is_not_an_unstarted_box(self):
        self.leave()
        box, saved = self.root / "arms/1/box", self.parent / "saved"
        box.rename(saved)
        box.mkdir()
        for _ in range(2):
            self.held("changed identity")
            self.assertTrue(box.is_dir())
            self.assertTrue((saved / "copy/a.md").exists())
        box.rmdir()
        saved.rename(box)
        self.settled()

    def test_cleanup_checks_every_saved_debt_identity(self):
        self.leave()
        before = self.record()["debts"][0]
        for change in ({"uid": os.getuid() + 1}, {"parent": str(self.root)}, {"ino": before["ino"] + 1}):
            with self.subTest(change=change):
                with self.open() as c:
                    c._mutate(c.token, lambda d: d["debts"][0].update(change))
                self.held("cleanup debt")
                self.assertTrue((self.root / "arms/1/box/copy/a.md").exists())
                with self.open() as c:
                    c._mutate(c.token, lambda d: d["debts"].__setitem__(0, dict(before)))
        self.settled()

    def test_final_cleanup_refuses_an_active_handle(self):
        self.leave()
        reads = sc.Reads()
        self.addCleanup(reads.close)
        with self.open() as c:
            c.record_pen_intent(c.token, "attempt-1")
            with self.assertRaisesRegex(sr.Kept, "active"):
                sr.clean(c, lambda: COUNCIL, reads, 1)
        self.assertTrue((self.root / "arms/1/box/copy/a.md").exists())
        self.assertNotIn(sr.CLEANUP, self.record()["writers"])

    def test_slow_handles_share_one_stop_deadline(self):
        reads = sc.Reads()
        self.addCleanup(reads.close)
        parts = {n: sr.Process(reads, GONE["shell_pid"] + n, None, None) for n in range(10)}
        with mock.patch.object(sr, "look", lambda *_a: time.sleep(60)):
            begun = time.monotonic()
            left = sr.stop(parts, .12)
        self.assertEqual(set(left), set(parts))
        self.assertLess(time.monotonic() - begun, .8)

    def test_a_late_stop_still_asks_before_it_kills(self):
        sent = []

        class Deaf:
            def step(self, _until, sig=None):
                sent.append(sig)
                return False, "deaf"
        sr.stop({"it": Deaf()}, 14.0, until=time.monotonic() + .6)   # the owner checks used the rest
        self.assertEqual((sent[0], sent[-1]), (signal.SIGTERM, signal.SIGKILL))
        self.assertEqual(sent, sorted(sent, key=lambda s: s == signal.SIGKILL))

    def test_a_cancel_before_the_first_look_leaves_a_never_started_entry_settled(self):
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2)
            c.record_writer_intent(c.token, sr.CLEANUP)
        told, real = [], sr.handles

        def handles(*args, **kw):
            out = real(*args, **kw)
            told.append(True)
            return out
        with mock.patch.object(sr, "handles", handles):
            doc = self.held("stopped", cancelled=lambda: bool(told))
        self.assertEqual((doc["workers"]["2"]["state"], doc["writers"][sr.CLEANUP]["state"]), ("stopped", "failed"))
        self.settled()

    def test_a_process_seen_ended_is_not_asked_about_again(self):
        reads = sc.Reads()
        self.addCleanup(reads.close)
        p = sr.Process(reads, GONE["shell_pid"], GONE["shell_pid"], "an ended worker")
        end = time.monotonic() + 10
        while not p.step(end)[0] and time.monotonic() < end:
            time.sleep(.02)
        self.assertEqual(p.step(time.monotonic() - 1), (True, None))

    def test_a_scratch_that_is_not_the_recorded_one_is_not_touched(self):
        elsewhere = self.parent / "elsewhere"

        def link(p):
            p.rename(elsewhere)
            p.symlink_to(elsewhere)

        def swap(p):
            p.rename(elsewhere)
            shutil.copytree(elsewhere, p, symlinks=True)
        for name, break_, at, word in (
                ("linked root", link, ".", "no folder of this user's own"), ("another root", swap, ".", "changed identity"),
                ("linked phase", link, "arms", "is a link"), ("linked slot", link, "arms/1", "is a link"),
                ("linked box", link, "arms/1/box", "no folder"), ("another box", swap, "arms/1/box", "changed identity")):
            with self.subTest(name=name):
                self.leave()
                p = Path(os.path.normpath(self.root / at))
                break_(p)
                files = sorted(str(f) for f in self.parent.rglob("*"))
                doc = self.held(word)
                self.assertEqual(len(doc["debts"]), 1)
                self.assertEqual(sorted(str(f) for f in self.parent.rglob("*")), files)
                p.unlink() if p.is_symlink() else shutil.rmtree(p)
                elsewhere.rename(p)
                self.settled()

    def test_a_root_that_was_never_confirmed(self):
        for extra in ((), ("someone.txt",)):
            with self.subTest(extra=extra), mock.patch.dict(os.environ, {"COUNCIL_TMP": str(self.parent)}):
                claim = so.claim("alpha", self.anchor, "2026-12-23", state=self.state, **GONE)
                claim.record_writer_intent(claim.token, "root")
                claim.register_writer(claim.token, "root", GONE["shell_pid"], birth="ended")
                self.root = Path(COUNCIL.fence_root(claim.scratch_root))
                claim.close()
                self.assertTrue(list(self.root.iterdir()))
                for name in extra:
                    (self.root / name).write_text("not council's\n")
                    there, names = sorted(os.listdir(self.root)), os.listdir
                    with mock.patch.object(os, "listdir", lambda p=".": sorted(names(p))):   # council's own mark is met first
                        self.held("never confirmed")
                    self.assertEqual(sorted(os.listdir(self.root)), there)
                    (self.root / name).unlink()
                self.settled()

    def test_a_worker_never_let_go_leaves_an_empty_box(self):
        self.leave()
        box = self.root / "arms" / "2" / "box"
        with self.open() as c:
            c.record_worker_intent(c.token, 2, harness="agy", box=box)
        box.mkdir(parents=True)
        (box / "x").write_text("x")
        self.held("changed identity")
        self.assertEqual(self.record()["workers"]["2"]["state"], "stopped")
        (box / "x").unlink()
        self.settled()

    def test_a_debt_outside_the_scratch_or_a_box_of_another_user_holds(self):
        self.leave()
        other = self.parent / "other"
        other.mkdir()
        with self.open() as c:
            c.record_debt(c.token, "far", "box", other)
        self.held("outside the scratch")
        self.assertTrue(other.exists())
        with self.open() as c:
            c.clear_debt(c.token, "far")
        shared = self.root / "arms" / "1" / COUNCIL.fence.BOX_USER
        shared.write_text("someone\n")
        self.held("another user")
        shared.unlink()
        self.settled()

    def test_a_switched_configuration_changes_nothing(self):
        self.leave()
        (self.base / "tmp").mkdir()
        cfg = self.base / "cfg"
        (cfg / "aurora").mkdir(parents=True)
        (cfg / "aurora" / "scope-pass-harness").write_text("claude\n")
        with mock.patch.dict(os.environ, {"COUNCIL_TMP": str(self.base / "tmp"), "REGATTA_CONFIG": str(cfg)}):
            self.settled()

    # ---- the record's own rules

    def test_only_a_recovery_reconciles(self):
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2)
            with self.assertRaises(so.OwnerError):
                c.reconcile(c.token, "workers", "2", "stopped", "x")
            c.set_phase(c.token, "recovering")
            for kind, key, state in (("workers", "2", "done"), ("workers", "1", "stopped"), ("workers", "9", "stopped"),
                                     ("pen", None, "stopped"), ("debts", "1", "stopped")):
                with self.assertRaises(so.OwnerError):
                    c.reconcile(c.token, kind, key, state, "x")
            with self.assertRaises(so.StaleToken):
                c.reconcile("0" * 32, "workers", "2", "stopped", "x")
            for bad in ({"boot": ""}, {"boot": 3}):
                with self.assertRaises(so.CorruptRecord):
                    c._mutate(c.token, lambda d, bad=bad: d.update(bad))
            for bad in ({"7": "born"}, {"7": 1}, []):
                with self.assertRaises(so.CorruptRecord):
                    c._mutate(c.token, lambda d, bad=bad: d["workers"]["2"].update(detached_births=bad))
        self.assertEqual(self.record()["workers"]["2"]["state"], "intent")
        import scope_supervisor
        self.assertNotIn("reconcile", scope_supervisor.METHODS)

    def test_a_group_s_birth_reaches_the_record_and_stands(self):
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2)
            c.register_worker(c.token, 2, 77, birth="b", detached_groups=[78], detached_births={78: None, 79: "of no group here"})
            self.assertEqual(c.record["workers"]["2"]["detached_births"], {})
            c.register_worker(c.token, 2, 77, detached_groups=[78], detached_births={78: "first"})
            c.finish_worker(c.token, 2, detached_groups=[78, 79], detached_births={78: "second", 79: "third"})
            self.assertEqual(c.record["workers"]["2"]["detached_births"], {"78": "first", "79": "third"})

    # ---- the owner's command

    def cli(self, *args, tty=True, **env):
        out, err = io.StringIO(), io.StringIO()
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "REGATTA_UN", "AUTOFINISH"))}
        clean["AURORA_OWNER_STATE"] = str(self.state)
        with mock.patch.dict(os.environ, dict(clean, **env), clear=True), mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: tty)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return sr.main(list(args)), out.getvalue(), err.getvalue()

    def mark(self):
        return sr.mark_of(so.paths("alpha", state=self.state)[2])

    def test_a_mark_is_shown_and_released_by_its_owner_alone(self):
        self.leave()
        before = so.paths("alpha", state=self.state)[2].read_bytes()
        for env in ({"tty": False}, {"CLAUDE_UNATTENDED": "x"}, {"CLAUDE_UNATTENDED": "x", "CLAUDE_CODE_SESSION_ATTENDED": "1"},
                    {"AUTOFINISH_CALLER_UNATTENDED": "x"}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"},
                    {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "CLAUDE_CODE_SESSION_ATTENDED": "1"}):
            for args in (("show", "alpha"), ("release", "alpha", "--mark", self.mark(), "--why", "stuck")):
                with self.subTest(env=env, args=args[0]):
                    rc, out, err = self.cli(*args, **env)
                    self.assertEqual((rc, out), (2, ""))
                    self.assertIn("refused", err)
        self.assertEqual(so.paths("alpha", state=self.state)[2].read_bytes(), before)
        rc, out, _ = self.cli("show", "alpha", tty=False, CLAUDE_CODE_SESSION_ATTENDED="1")
        self.assertEqual(rc, 0)
        for word in (self.mark(), str(self.root), "shell: process %d, it ended" % GONE["shell_pid"], "owed: box"):
            self.assertIn(word, out)
        for args, word in ((("--mark", "0" * 12, "--why", "stuck"), "show it again"), (("--mark", self.mark(), "--why", " "), "says nothing")):
            rc, _, err = self.cli("release", "alpha", *args)
            self.assertEqual(rc, 1)
            self.assertIn(word, err)
        with so.open_lock("alpha", state=self.state):
            self.assertEqual(self.cli("release", "alpha", "--mark", self.mark(), "--why", "stuck")[0], 1)
        rc, out, _ = self.cli("release", "alpha", "--mark", self.mark(), "--why", "stuck")
        self.assertEqual(rc, 0)
        self.assertIn("left for you to remove: %s" % self.root, out)
        self.assertIsNone(self.record())
        self.assertTrue((self.root / "arms" / "1" / "box" / "copy" / "a.md").exists())   # it erases nothing
        self.assertEqual(self.cli("show", "alpha")[1], "alpha has no mark\n")
        self.assertEqual(self.cli("release", "alpha", "--mark", "0" * 12, "--why", "stuck")[0], 1)
        self.assertEqual(self.cli("recover", "alpha", CLAUDE_UNATTENDED="x")[:2], (0, "clear\n"))

    def test_a_mark_of_a_running_process_or_a_torn_one(self):
        p = self.live()
        self.leave()
        with self.open() as c:
            c.record_worker_intent(c.token, 2)
            c.register_worker(c.token, 2, p.pid, pgid=p.pid)
        rc, _, err = self.cli("release", "alpha", "--mark", self.mark(), "--why", "stuck")
        self.assertEqual((rc, "worker 2, process %d" % p.pid in err), (1, True))
        path = so.paths("alpha", state=self.state)[2]
        for torn in ("bytes", "link"):
            with self.subTest(torn=torn):
                path.unlink(missing_ok=True)
                path.write_text('{"version": 1') if torn == "bytes" else path.symlink_to(self.anchor / "real.md")
                self.assertEqual(self.cli("recover", "alpha")[:2], (1, "held\n"))
                self.assertIn("does not read", self.cli("show", "alpha")[1])
                self.assertEqual(self.cli("release", "alpha", "--mark", self.mark(), "--why", "torn")[0], 0)
                self.assertFalse(os.path.lexists(path))
        self.assertEqual((self.anchor / "real.md").read_text(), "the real file\n")

    def test_a_released_mark_that_does_not_validate_is_printed(self):
        self.leave()
        path = so.paths("alpha", state=self.state)[2]
        path.write_text(json.dumps(dict(json.loads(path.read_text()), version=2)))
        rc, out, _ = self.cli("release", "alpha", "--mark", self.mark(), "--why", "another version")
        self.assertEqual(rc, 0)
        self.assertIn("did not validate", out)
        self.assertIn(str(self.root), out)
        self.assertFalse(path.exists())

    def test_unreaped_shell_and_supervisor_allow_owner_release(self):
        p = self.live()
        birth = READ_BIRTH(p.pid)
        p.kill()
        end = time.monotonic() + 10
        while sc.group_alive(p.pid) and time.monotonic() < end:
            time.sleep(.02)
        self.assertFalse(sc.group_alive(p.pid))
        self.assertIsNone(p.returncode)
        self.assertEqual(READ_BIRTH(p.pid), birth)
        self.leave()
        with self.open() as c:
            c._mutate(c.token, lambda d: d.update(shell={"pid": p.pid, "birth": birth}, supervisor={"pid": p.pid, "birth": birth}))
        out = self.cli("show", "alpha")[1]
        for who in ("shell", "supervisor"):
            self.assertIn("%s: process %d, it ended" % (who, p.pid), out)
        rc, out, err = self.cli("release", "alpha", "--mark", self.mark(), "--why", "ended owner")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("left for you to remove", out)
        self.assertIsNone(self.record())
        self.assertTrue((self.root / "arms/1/box/copy/a.md").exists())

    def test_the_verb_says_what_it_found(self):
        self.leave()
        self.assertEqual(self.cli("recover", "alpha", CLAUDE_UNATTENDED="x")[:2], (0, "settled\n"))
        self.leave()
        with so.open_lock("alpha", state=self.state):
            self.assertEqual(self.cli("recover", "alpha")[:2], (3, "busy\n"))
        for args in (("recover",), ("show",), ("release", "--mark", "0" * 12, "--why", "x")):
            self.assertEqual(self.cli(args[0], "bad/name", *args[1:])[:2], (2, ""))

    def test_a_deletion_whose_sync_failed_once_is_settled(self):
        self.leave()
        path, sync, failed = so.paths("alpha", state=self.state)[2], so._sync_dir, []

        def fails_once(folder):
            if not path.exists() and not failed:
                failed.append(folder)
                raise OSError(errno.EIO, "injected")
            return sync(folder)
        with mock.patch.object(so, "_sync_dir", fails_once):
            self.settled()
        self.assertEqual(len(failed), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

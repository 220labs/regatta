"""S11 private pipes: real processes, ready replies, no vendors; run through scope-council.sh."""
import json
import os
import select
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

import scope_owner_cases as fixture

so = fixture.so

LIB = Path(__file__).resolve().parents[1] / "lib"


class SupervisorCases(unittest.TestCase):
    setUp = fixture.OwnerCases.setUp

    def start(self, script=None, cap="60", stderr=subprocess.PIPE):
        self.env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=str(self.scratch_parent),
                        PYTHONPATH=str(LIB))
        args = [str(LIB / "scope_supervisor.py"), "alpha", str(self.anchor), "2026-12-23", str(os.getpid()), cap]
        command = [sys.executable] + args if script is None else [sys.executable, "-c", script] + args[1:]
        p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
                             env=self.env)
        self.addCleanup(self.reap, p)
        # Bound ready reads independently of a failed supervisor's lifetime.
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        tok, seq, op, receipt = p.stdout.readline().decode().split()
        self.assertEqual((seq, op), ("0", "claim"))
        return p, tok, receipt

    def reap(self, p):
        if p.poll() is None:
            p.kill()
        p.wait(timeout=10)
        for f in filter(None, (p.stdin, p.stdout, p.stderr)):
            f.close()

    def request(self, p, tok, receipt, method="set_phase", args=None):
        p.stdin.write((json.dumps([tok, 1, method, args or ["opening"], receipt]) + "\n").encode())
        p.stdin.flush()

    def retained(self, p):
        self.assertEqual(p.wait(timeout=10), 143)
        self.assertEqual(so.read_record("alpha", self.state)["phase"], "recovering")
        with so.open_lock("alpha", self.state):
            pass  # released flock, retained mark

    def test_lost_reply_never_grants_next_phase(self):
        p, tok, receipt = self.start()
        p.stdout.close()
        self.request(p, tok, receipt)
        self.retained(p)
        self.assertEqual(so.read_record("alpha", self.state)["workers"], {})

    def test_a_start_already_over_claims_nothing(self):
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=str(self.scratch_parent))
        r = subprocess.run(["bash", "-c", 'exec python3 "$@" 2>&-', "test", str(LIB / "scope_supervisor.py"), "alpha",
                            str(self.anchor), "2026-12-23", str(os.getpid()), "20"], env=env,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (143, b""))  # the closed stderr's words stay off the reply pipe
        self.assertIsNone(so.read_record("alpha", self.state))

    def test_the_pipes_folder_goes_before_the_supervisor_answers(self):
        tmp, stub = self.base / "tmp", self.base / "stub"
        tmp.mkdir()
        stub.mkdir()
        (stub / "python3").write_text("#!/bin/sh\necho up >&2\nexec sleep 60\n")
        (stub / "python3").chmod(0o755)
        p = self.shell('export TMPDIR="%s" PATH="%s:$PATH"\nscope_supervisor_start "$1" alpha "$2" 2026-12-23 50'
                       % (tmp, stub))
        self.assertTrue(select.select([p.stderr], [], [], 30)[0])
        self.assertEqual(p.stderr.readline(), b"up\n")
        self.assertEqual(list(tmp.iterdir()), [])

    def test_the_cap_ends_an_idle_supervisor(self):
        p, _, _ = self.start(cap="4")
        self.retained(p)

    def test_a_hangup_ignored_at_entry_stays_ignored(self):
        p, tok, receipt = self.start("""import scope_supervisor as s, signal, sys
signal.signal(signal.SIGHUP, signal.SIG_IGN)
sys.exit(s.serve(*sys.argv[1:4], int(sys.argv[4]), float(sys.argv[5])))
""")
        os.kill(p.pid, signal.SIGHUP)
        self.request(p, tok, receipt)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        self.assertIn(b"1 set_phase", p.stdout.readline())

    def test_stalled_stderr_reader_never_holds_the_lock(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        os.set_blocking(w, False)
        for size in (4096, 1):  # to the last byte
            try:
                while True:
                    os.write(w, b"x" * size)
            except BlockingIOError:
                pass
        os.set_blocking(w, True)
        p, _, _ = self.start(stderr=w)
        os.close(w)
        p.stdin.close()
        began = time.monotonic()
        while True:
            try:
                with so.open_lock("alpha", self.state):
                    break
            except so.ScopeBusy:
                self.assertLess(time.monotonic() - began, 15)
                time.sleep(.05)
        self.assertEqual(so.read_record("alpha", self.state)["phase"], "recovering")
        self.assertIsNone(p.poll())  # still at its words: the lock went first
        while os.read(r, 65536):
            pass
        self.assertEqual(p.wait(timeout=10), 143)

    def test_unread_stderr_still_marks_recovering(self):
        p, _, _ = self.start()
        p.stderr.close()
        p.stdin.close()
        self.retained(p)

    def test_unacknowledged_retirement_says_no_mark_remains(self):
        p, tok, receipt = self.start()
        p.stdout.close()
        p.stdin.write((json.dumps([tok, 1, "retire", [], receipt]) + "\n").encode())
        p.stdin.flush()
        self.assertEqual(p.wait(timeout=10), 143)
        self.assertIsNone(so.read_record("alpha", self.state))
        said = p.stderr.read()
        self.assertIn(b"no mark remains", said)
        self.assertNotIn(b"retained mark", said)

    def test_stale_token_or_receipt_and_partial_eof(self):
        for field in ("token", "receipt", "partial"):
            with self.subTest(field=field):
                self.state = self.base / field
                p, tok, receipt = self.start()
                if field == "partial":
                    p.stdin.write(b"["); p.stdin.close()
                else:
                    self.request(p, "0" * 32 if field == "token" else tok,
                                 "0" * 32 if field == "receipt" else receipt)
                self.retained(p)

    def test_supervisor_death_keeps_mark_and_releases_lock(self):
        p, tok, _ = self.start()
        p.kill(); p.wait(timeout=10)
        self.assertEqual(so.read_record("alpha", self.state)["token"], tok)
        with so.open_lock("alpha", self.state):
            pass  # ScopeBusy below would say the same of a lock still held
        with self.assertRaises(so.ScopeBusy):
            so.claim("alpha", self.anchor, "2026-12-24", state=self.state, scratch_parent=self.scratch_parent)

    def test_signals_interrupt_wait(self):
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            self.state = self.base / str(int(sig))
            # HUP at its default: a suite under nohup hands its child an ignored one, which rightly stays ignored
            p, _, _ = self.start("""import scope_supervisor as s, signal, sys
signal.signal(signal.SIGHUP, signal.SIG_DFL)
sys.exit(s.serve(*sys.argv[1:4], int(sys.argv[4]), float(sys.argv[5])))
""")
            os.kill(p.pid, sig)
            self.retained(p)

    def test_fork_and_exec_children_lose_pipes_and_lock(self):
        script = '''import scope_supervisor as s, os, subprocess, sys
original = s.owner.OwnerClaim.set_phase
def checked(self, tok, phase):
    fds = [str(fd) for fd in (0, 1, self.lock_fd)]
    probe = "import os,sys\\nfor fd in map(int,sys.argv[1:]):\\n try: os.fstat(fd)\\n except OSError: continue\\n sys.exit(9)\\nsys.exit(0)"
    pid = os.fork()
    if pid == 0:
        sys.argv = ["probe"] + fds
        try: exec(probe)
        except SystemExit as e: os._exit(e.code)
    assert os.waitpid(pid, 0)[1] == 0
    pid = os.fork()
    if pid == 0:  # a fork below a child must leave alone the files that took the freed numbers
        reused = [os.open(os.devnull, os.O_RDONLY) for _ in range(3)]
        below = os.fork()
        if below == 0:
            try: [os.fstat(fd) for fd in reused]
            except OSError: os._exit(9)
            os._exit(0)
        os._exit(1 if os.waitpid(below, 0)[1] else 0)
    assert os.waitpid(pid, 0)[1] == 0
    assert subprocess.run([sys.executable, "-c", probe] + fds, close_fds=False).returncode == 0
    return original(self, tok, phase)
s.owner.OwnerClaim.set_phase = checked
sys.exit(s.serve(*sys.argv[1:4], int(sys.argv[4]), float(sys.argv[5])))
'''
        p, tok, receipt = self.start(script)
        self.request(p, tok, receipt)
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        self.assertIn(b"1 set_phase", p.stdout.readline())
        p.stdin.close()
        self.retained(p)

    def test_probe_through_supervisor_with_reply_on_fd_three(self):
        p, tok, receipt = self.start('''import os, sys, time
import scope_council as c, scope_supervisor as s
os.dup2(1, 3)
c.PROBE_SLICE = 5  # judge descriptor mapping independently of the production status-read timeout
def run(ctx, _phase):
    assert c.Reads()("k", lambda: 42, time.monotonic() + 5, None) == 42
sys.exit(s.serve(*sys.argv[1:4], int(sys.argv[4]), float(sys.argv[5]), reply=3, lifecycle={"probe": run}))
''')
        self.request(p, tok, receipt, method="probe")
        self.assertTrue(select.select([p.stdout], [], [], 15)[0])
        answer = p.stdout.readline().decode().split()[:3]
        if not answer:
            p.wait(timeout=10)
        self.assertEqual(answer, [tok, "1", "probe"], p.stderr.read().decode() if not answer else "")
        p.stdin.close()
        self.retained(p)

    def shell(self, body, **kw):
        """BODY in a group of its own, after the source; $1 the lib folder, $2 the anchor, $3 a scratch file."""
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=str(self.scratch_parent))
        p = subprocess.Popen(["bash", "-c", 'set -uo pipefail\nsource "$1/scope_supervisor.sh"\n' + body, "test",
                              str(LIB), str(self.anchor), str(self.base / "scratch")], env=env, start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
        self.addCleanup(self.reap_group, p)
        return p

    def reap_group(self, p):
        try:
            os.killpg(p.pid, signal.SIGKILL)  # before the wait: the unreaped leader keeps the group's number ours
        except OSError:
            pass
        p.wait(timeout=10)
        p.stdout.close()
        p.stderr.close()

    def test_killed_shell_is_end_of_input_whatever_child_runs(self):
        for name, child in (("idle", "echo up; read -r -t 60 _ <&8"),
                            ("foreground", "scope_supervisor_child sh -c 'echo up; exec sleep 60'"),
                            ("substitution", "x=$(scope_supervisor_exec sh -c 'echo up >&2; exec sleep 60')"),
                            ("background", "scope_supervisor_exec sh -c 'echo up; exec sleep 60' & wait $!")):
            with self.subTest(child=name):
                self.state = self.base / name
                p = self.shell('scope_supervisor_start "$1" alpha "$2" 2026-12-23 50 || exit 11\n' + child)
                ready = p.stderr if name == "substitution" else p.stdout
                self.assertTrue(select.select([ready], [], [], 30)[0])
                self.assertEqual(ready.readline(), b"up\n")
                os.kill(p.pid, signal.SIGKILL)
                began = time.monotonic()  # far below the 50 s cap and the child's 60 s
                while so.read_record("alpha", self.state)["phase"] != "recovering":
                    self.assertLess(time.monotonic() - began, 20)
                    time.sleep(.05)

    def test_closed_channel_ends_the_supervisor_and_wait_reaps_it(self):
        p = self.shell("""scope_supervisor_start "$1" alpha "$2" 2026-12-23 50 || exit 11
scope_supervisor_exec python3 -c 'import os
for fd in (7,8,9):
 try: os.fstat(fd)
 except OSError: continue
 raise SystemExit(12)
print(os.getpid())' >"$3" & job=$!
wait "$job" || exit 12
[ "$(scope_supervisor_exec cat "$3")" = "$job" ] || exit 13
scope_supervisor_close
SECONDS=0
wait "$SCOPE_SUPERVISOR_PID"; rc=$?
[ "$SECONDS" -lt 20 ] || exit 14
exit "$rc"
""")
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 143, err)
        self.assertEqual(so.read_record("alpha", self.state)["phase"], "recovering")

    def test_unusable_seconds_and_descriptors_start_nothing(self):
        for name, body in (("cap", """for cap in '' 0 1.5 -1 x; do
scope_supervisor_start "$1" alpha "$2" 2026-12-23 "$cap" && exit 10
[ -z "${SCOPE_SUPERVISOR_PID:-}" ] || exit 11
done; exit 0"""), ("descriptors", """ulimit -n 7
scope_supervisor_start "$1" alpha "$2" 2026-12-23 20 2>/dev/null && exit 10
exit 0""")):
            with self.subTest(case=name):
                p = self.shell(body)
                _, err = p.communicate(timeout=30)  # a process left on a pipe would hold this read
                self.assertEqual(p.returncode, 0, err)
                self.assertIsNone(so.read_record("alpha", self.state))

    def test_unusable_wait_closes_the_channel(self):
        p = self.shell("""scope_supervisor_start "$1" alpha "$2" 2026-12-23 50 || exit 11
SCOPE_SUPERVISOR_WAIT=0
scope_supervisor_request retire '[]' && exit 12
[ -z "$SCOPE_SUPERVISOR_LIVE" ] || exit 13
wait "$SCOPE_SUPERVISOR_PID"
""")
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 143, err)
        self.assertEqual(so.read_record("alpha", self.state)["phase"], "recovering")  # never sent, so never retired

    def test_a_trap_that_returns_leaves_the_reply_whole(self):
        slow = self.base / "slow"
        slow.mkdir()
        (slow / "scope_supervisor.py").write_text("""import sys, time
sys.path.insert(0, %r)
import scope_supervisor as s
original = s.owner.OwnerClaim.set_phase
def late(self, *a):
    time.sleep(3)
    return original(self, *a)
s.owner.OwnerClaim.set_phase = late
sys.exit(s.serve(*sys.argv[1:4], int(sys.argv[4]), float(sys.argv[5])))
""" % str(LIB))
        p = self.shell("""flag=; trap 'flag=1' TERM
scope_supervisor_start "%s" alpha "$2" 2026-12-23 50 || exit 11
scope_supervisor_exec sh -c 'sleep 1; kill -TERM "$0"' "$$" &
scope_supervisor_request set_phase '["preparing"]' || exit 12
[ "$flag" = 1 ] || exit 13
scope_supervisor_request retire '[]' || exit 14
""" % slow)
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0, err)

    def test_shell_children_and_successful_retirement(self):
        env = dict(os.environ, AURORA_OWNER_STATE=str(self.state), COUNCIL_TMP=str(self.scratch_parent))
        stale = self.base / "old-reply"
        stale.write_text("%s 1 set_phase %s\n" % ("0" * 32, "a" * 32))
        script = '''source "$1/scope_supervisor.sh"
SCOPE_SUPERVISOR_TOKEN=new SCOPE_SUPERVISOR_WAIT=1 SCOPE_SUPERVISOR_LIVE=1
exec 7>/dev/null 8<"$3"
scope_supervisor_reply 1 set_phase && exit 10
scope_supervisor_request set_phase '["arms"]' && exit 10
scope_supervisor_start "$1" alpha "$2" 2026-12-23 15 || exit 11
scope_supervisor_child python3 -c 'import os
for fd in (7,8):
 try: os.fstat(fd)
 except OSError: continue
 raise SystemExit(12)' || exit 12
scope_supervisor_request set_phase '["preparing"]' || exit 13
scope_supervisor_request retire '[]' || exit 14
wait "$SCOPE_SUPERVISOR_PID"
'''
        result = subprocess.run(["bash", "-c", script, "test", str(LIB), str(self.anchor), str(stale)], env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(so.read_record("alpha", self.state))


if __name__ == "__main__":
    unittest.main(verbosity=2)

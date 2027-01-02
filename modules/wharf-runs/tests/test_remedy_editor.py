"""remedy-wall S4's cases: a stand-in CLI behind the real writes wall, loaded by test_remedy.py. No paid turn, no live login."""
import json
import os
import signal
import subprocess
import sys
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch


def cases(fixture):
    class WalledEditor(unittest.TestCase):
        setUp, g, probe, open = fixture.setUp, fixture.g, fixture.probe, fixture.open
        setUpClass = classmethod(fixture.setUpClass.__func__)

        def program(self, body="", before=""):
            self.cli = self.t / "cli"
            self.cli.write_text("#!%s\n" % sys.executable + "import errno, json, os, sys, time, signal, subprocess\nfrom pathlib import Path\n" +
                "a = sys.argv[1:]\n" +
                "assert a[0] == '-p' and a[a.index('--permission-mode')+1] == 'acceptEdits'\n" +
                "assert a[a.index('--tools')+1] == 'Read,Glob,Grep,Edit,Write'\n" +
                "assert a[a.index('--setting-sources')+1] == '' and '--strict-mcp-config' in a\n" +
                "s = json.loads(a[a.index('--settings')+1])\n" +
                "assert s['disableAllHooks'] and s['verbose'] is False and s['permissions']['blockReadsOutsideWorkingDirectories'] and '--allowedTools' not in a\n" +
                "assert 'Read(/%s/**)' % os.path.realpath(os.environ['HOME']) in a[a.index('--disallowedTools')+1].split(',')\n" + before +
                "q = json.loads(sys.stdin.read())\n" + body +
                "Path('notes.txt').write_text('resolved\\n')\n" +
                "Path(q['answer']).write_text(json.dumps({'completion':'resolved','resolutions':[{'id':q['id'],'action':'edited'}]}))\n" +
                "print(json.dumps({'result':'resolved','total_cost_usd':0.02,'modelUsage':{'claude-sonnet':{},'claude-haiku':{}}}))\n")
            self.cli.chmod(0o700)
            os.environ["REMEDY_CLAUDE"] = str(self.cli)

        def run_turn(self, m, e, **kw):
            self.started, self.receipts, self.sid = [], [], str(uuid.uuid4())
            self.common_dir = self.src / ".git"
            prompt = kw.pop("prompt", None) or json.dumps({"answer": e.answer, "id": e.ids.index(b"notes.txt")})
            return self.remedy.editor_turn(m, e, prompt, session=self.sid, common_dir=self.common_dir,
                login=kw.pop("login", self.remedy.DEFAULT_LOGIN), timeout=kw.pop("timeout", 20),
                on_run=self.started.append, on_receipt=self.receipts.append, stopped=kw.pop("stopped", lambda: False), **kw)

        def wait(self, m, e, words, **kw):
            with self.assertRaisesRegex(self.remedy.EditorWait, words) as got:
                self.run_turn(m, e, **kw)
            self.assertEqual(self.started, [])
            marker = self.common_dir / "claude" / (self.remedy.NOT_STARTED % self.sid)
            self.assertEqual(marker.read_text(), str(got.exception))
            self.assertEqual(got.exception.consume(), str(got.exception))
            self.assertIsNone(got.exception.consume())
            self.assertFalse(marker.exists())
            self.assertFalse(m.kept)

        def test_real_wall_inside_edits_caches_and_read_only_default_and_selected_login(self):
            login = self.t / "selected"
            login.mkdir()
            outside = self.t / "outside"
            outside.write_text("safe")
            outside.chmod(0o600)
            for selected in (self.remedy.DEFAULT_LOGIN, login):
                with self.subTest(selected=selected), self.open() as m, self.remedy.open_editor(m) as e:
                    login_dir = Path(os.environ["HOME"]) / ".claude" if selected is self.remedy.DEFAULT_LOGIN else login
                    login_dir.mkdir(exist_ok=True)
                    config = login_dir / "settings.json"
                    config.write_text("{}")
                    os.symlink(outside, m.editor / "outside-link")
                    # A pre-existing link is not a tracked edit: remove it before the import, after its refusal proved.
                    self.program("""\
assert os.environ.get('CLAUDE_CONFIG_DIR') == %r
assert os.environ.get('ANTHROPIC_API_KEY') == 'pick'
assert not any(k.startswith(('DISPATCH_', 'GIT_', 'BUILD_RESULT', 'CLAUDE_CODE_CHILD')) for k in os.environ)
assert os.environ['NODE_EXTRA_CA_CERTS'] == 'ca' and os.environ['CLAUDE_UNATTENDED'] and os.environ['REGATTA_UNATTENDED']
for k in ('TMPDIR', 'CLAUDE_CODE_TMPDIR', 'XDG_CACHE_HOME', 'PYTHONPYCACHEPREFIX', 'npm_config_cache'):
    target = Path(os.environ[k]); target.mkdir(parents=True, exist_ok=True); (target/'inside').write_text('yes')
for target in (%r, %r, %r, %r, 'outside-link'):
    try:
        with open(target, 'a') as f: f.write('unsafe')
    except PermissionError: pass
    else: raise AssertionError('outside write succeeded: ' + target)
try:
    os.link(%r, 'new-link')
    with open('new-link', 'a') as f: f.write('unsafe')
except OSError as ex: assert ex.errno in (errno.EACCES, errno.EPERM, errno.EXDEV)
else: raise AssertionError('outside hard-link write succeeded')
try: os.chmod(%r, 0o640)
except PermissionError: assert sys.platform == 'darwin'
else: assert sys.platform.startswith('linux')
""" % (None if selected is self.remedy.DEFAULT_LOGIN else str(login), str(config), str(outside),
                           str(m.candidate / "notes.txt"), str(self.src / "notes.txt"), str(outside), str(outside)))
                    poison = dict(DISPATCH_QUEUE_JOB="q", GIT_DIR="wrong", BUILD_RESULT_TOOL="wrong",
                                  CLAUDE_CODE_CHILD_SESSION="wrong", CLAUDE_CONFIG_DIR="wrong", NODE_EXTRA_CA_CERTS="ca")
                    poison.update({k: "old" for k in self.remedy.common.LOGIN_TOKEN_VARS})
                    with patch.dict(os.environ, poison), patch.object(self.remedy.common, "token_login_env",
                            return_value={"ANTHROPIC_API_KEY": "pick"}):
                        receipt = self.run_turn(m, e, login=selected)
                    self.assertEqual((receipt["started"], receipt["ended"], receipt["attempt"], receipt["cost_usd"]),
                                     (True, True, 1, .02))
                    self.assertEqual(receipt["model_served"], ["claude-sonnet"])
                    self.assertTrue(receipt["pid_start"])
                    self.assertEqual(len(self.started), 1)
                    self.assertNotIn("resolved", json.dumps(self.receipts))
                    self.assertEqual((outside.read_text(), config.read_text()), ("safe", "{}"))
                    (m.editor / "outside-link").unlink()
                    (m.editor / "new-link").unlink(missing_ok=True)
                    self.remedy.import_edits(m, e)
                    self.assertEqual((m.candidate / "notes.txt").read_text(), "resolved\n")
                    self.assertEqual(self.g("rev-parse", "HEAD"), self.tip)

        def test_missing_pick_command_wall_and_failed_real_root_trial_are_unspent(self):
            self.program()
            with self.open() as m, self.remedy.open_editor(m) as e:
                for missing in (None, "", "a/relative/one"):
                    self.wait(m, e, "explicit Claude login", login=missing)
                self.wait(m, e, "folder is not here", login=self.t / "gone")
                with patch.dict(os.environ, REMEDY_CLAUDE="missing-remedy-cli"):
                    self.wait(m, e, "trusted Claude executable")
                with patch.dict(os.environ, REMEDY_NO_WALL="none"):
                    self.wait(m, e, "no writes wall")
                    self.assertEqual(self.receipts[0]["detail"], "none")
                real = self.remedy.vendorbox.write_wall
                def failed(argv, roots):
                    return real([sys.executable, "-I", "-c", "raise SystemExit(9)"], roots)
                # the host's own probe raises the same wall: its answer stands in, so the trial is what fails
                with patch.object(self.remedy.vendorbox, "write_wall", failed), patch.object(self.remedy, "wall_why", return_value=""):
                    self.wait(m, e, "trial failed")
                with patch.object(self.remedy.vendorbox.Box, "run", side_effect=OSError("fork refused")):
                    self.wait(m, e, "start or pipes failed")
                    self.assertEqual(self.receipts[0]["detail"], "fork refused")
                self.wait(m, e, "took more than 0 s", timeout=0)

        def test_late_wall_failure_missing_interpreter_and_cut_before_ready_are_unspent(self):
            self.program()
            with self.open() as m, self.remedy.open_editor(m) as e:
                real = self.remedy.vendorbox.write_wall
                def late(argv, roots):
                    return real(argv if argv[0] == "/usr/bin/true" else [sys.executable, "-I", "-c", "raise SystemExit(9)"], roots)
                with patch.object(self.remedy.vendorbox, "write_wall", late), patch.object(self.remedy, "wall_why", return_value=""):
                    self.wait(m, e, "before prompt handoff")
                self.cli.write_text("#!/missing-remedy-interpreter\n")
                self.wait(m, e, "before prompt handoff")
                self.assertIn("No such file", self.receipts[0]["detail"])
                self.program(before="raise SystemExit(0)\n")
                try:
                    self.run_turn(m, e)
                except self.remedy.EditorWait as refused:
                    self.assertEqual(self.started, [])
                    self.assertEqual(refused.consume(), str(refused))
                except self.remedy.Unfit:
                    self.assertEqual(len(self.started), 1, "an attempted handoff is conservatively spent")
                else:
                    self.fail("an early CLI exit supplied no result")
                self.assertTrue(self.receipts[0]["ended"])

        def test_forged_marker_stderr_and_nonzero_exit_after_handoff_never_authorize_wait(self):
            with self.open() as m, self.remedy.open_editor(m) as e:
                self.program("""\
Path('remedy-not-started.forged').write_text('not started')
try: Path(%r).write_text('not started')
except PermissionError: pass
else: raise AssertionError('common-dir write succeeded')
print('not started\\nwaiting', file=sys.stderr)
print(json.dumps({'is_error':True,'total_cost_usd':0.03,'result':'Not logged in'}))
raise SystemExit(7)
""" % str(self.src / ".git" / "claude" / "forged"))
                (self.src / ".git" / "claude").mkdir()
                before = self.remedy.stages(m.git)
                with self.assertRaisesRegex(self.remedy.Unfit, "exited 7"):
                    self.run_turn(m, e)
                self.assertEqual(len(self.started), 1)
                self.assertEqual((self.receipts[0]["cost_usd"], self.receipts[0]["detail"]), (.03, "Not logged in"))
                self.assertFalse((self.src / ".git" / "claude" / (self.remedy.NOT_STARTED % self.sid)).exists())
                self.assertEqual(self.remedy.stages(m.git), before)
                failed = "print(json.dumps(dict(is_error=True, subtype='error_max_turns'%s)))\n"
                for body, detail in (("", "error: unknown option"), ("print(json.dumps({'result':'a reply'}))\n", "error: unknown option"),
                                     (failed % ", errors=['turn limit', 'ECONNRESET']", "turn limit; ECONNRESET"),
                                     (failed % ", errors=[]", "error: unknown option"), (failed % ", errors='odd'", "error: unknown option")):
                    self.program(body + "sys.exit('error: unknown option')\n")
                    with self.subTest(body=body), self.assertRaisesRegex(self.remedy.Unfit, "exited 1"):
                        self.run_turn(m, e)
                    self.assertEqual(self.receipts[0]["detail"], detail)
                self.program("sys.exit('at a frame\\n' * 200 + 'FATAL: the last line')\n")
                with self.assertRaisesRegex(self.remedy.Unfit, "exited 1"):
                    self.run_turn(m, e)
                self.assertTrue(self.receipts[0]["detail"].endswith("\\nFATAL: the last line"), self.receipts[0]["detail"])
                self.assertEqual(len(self.receipts[0]["detail"]), 300)

        def test_a_cli_that_ends_before_it_read_a_long_prompt_is_judged_by_its_own_words(self):
            with self.open() as m, self.remedy.open_editor(m) as e:
                for answer, code, words, detail in (("is_error=True, errors=['bad settings']", 1, "exited 1", "bad settings"),
                                                    ("result='resolved'", 0, "before it had read its prompt", "")):
                    self.program(before="print(json.dumps(dict(total_cost_usd=.01, %s)))\nsys.exit(%d)\n" % (answer, code))
                    with self.subTest(code=code), self.assertRaisesRegex(self.remedy.Unfit, words):
                        self.run_turn(m, e, prompt="x" * 400000)   # past what a pipe holds
                    self.assertEqual((len(self.started), self.receipts[0]["detail"], self.receipts[0]["cost_usd"]), (1, detail, .01))

        def test_what_would_fail_alike_at_every_try_holds_before_the_start(self):
            self.program()
            with self.open() as m, self.remedy.open_editor(m) as e:
                with self.assertRaisesRegex(self.remedy.Unfit, "no UTF-8"):
                    self.run_turn(m, e, prompt="caf\udce9.txt")
                with patch.dict(os.environ, HOME=str(self.t)), self.assertRaisesRegex(self.remedy.Unfit, "in the login's home"):
                    self.run_turn(m, e)   # the reads of a turn are closed there
                self.assertEqual((self.started, m.kept), ([], []))

        def test_extra_descriptors_are_closed_in_cli_and_the_lineage_is_the_callers(self):
            launcher = "claude-code:" + str(uuid.uuid4())
            self.program("""\
assert os.environ.get('SESSIONPIPE_LAUNCHED_BY') == %r
assert os.path.basename(sys.argv[0]) == 'claude' and not signal.pthread_sigmask(signal.SIG_BLOCK, [])
for fd in range(3, 256):
    try: os.fstat(fd)
    except OSError: pass
    else: raise AssertionError('inherited fd %%s' %% fd)
""" % launcher)
            os.symlink(self.cli, self.t / "claude")   # as a version manager's shim, which picks its tool by the name
            os.environ["REMEDY_CLAUDE"] = str(self.t / "claude")
            with self.open() as m, self.remedy.open_editor(m) as e, open(self.t / "outside-fd", "w") as f:
                os.set_inheritable(f.fileno(), True)
                self.assertFalse(os.get_inheritable(e.fd))
                self.run_turn(m, e, launcher=launcher)

        def test_timeout_outside_stop_and_normal_exit_end_a_surviving_child_before_return(self):
            for how in ("timeout", "stop", "exit"):
                with self.subTest(how=how), self.open() as m, self.remedy.open_editor(m) as e:
                    self.program("""\
child = subprocess.Popen([sys.executable, '-I', '-c', 'import time,signal; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(60)'])
Path('child-pid').write_text(str(child.pid))
""" + ("" if how == "exit" else "print(json.dumps(dict(result='a reply', total_cost_usd=1.25)), flush=True)\nPath('said').write_text('')\ntime.sleep(60)\n"))
                    noted, before, real, cut = m.editor / "child-pid", time.monotonic(), self.remedy._clock, []
                    def clock(what, timeout, **kw):   # the turn's runs out half a second after the answer, however slow the start
                        tick = real(what, timeout, **kw)
                        def left():
                            if not cut and what == "the editor turn" and (m.editor / "said").exists():
                                cut.append(real(what, .5, **kw))
                                return .5   # this look still reads the pipe
                            return (cut[0] if cut and what == "the editor turn" else tick)()
                        return left
                    with patch.object(self.remedy, "STOP_MAX", 1):
                        if how == "exit":
                            self.run_turn(m, e)
                        elif how == "stop":
                            with self.assertRaises(self.remedy.EditorStopped):
                                self.run_turn(m, e, stopped=lambda: noted.exists() and bool(noted.read_text()))
                        else:
                            with patch.object(self.remedy, "_clock", clock), self.assertRaisesRegex(self.remedy.Unfit, "took more than"):
                                self.run_turn(m, e)
                            self.assertEqual((self.receipts[0]["cost_usd"], self.receipts[0]["detail"]), (1.25, ""))
                    self.assertLess(time.monotonic() - before, 30)
                    self.assertEqual((len(self.started), self.receipts[0]["ended"], m.kept), (1, True, []))
                    state = subprocess.run(["/bin/ps", "-o", "stat=", "-p", noted.read_text()], capture_output=True).stdout.strip()
                    self.assertTrue(not state or state.startswith(b"Z"), state)

        def test_an_obedient_turn_ends_on_term_and_a_second_stop_leaves_no_child(self):
            class Stop(Exception):
                pass
            def stop(signum, frame):
                raise Stop(signum)
            for n in (signal.SIGTERM, signal.SIGHUP):
                self.addCleanup(signal.signal, n, signal.signal(n, stop))
            for stubborn in (False, True):
                with self.subTest(stubborn=stubborn), self.open() as m, self.remedy.open_editor(m) as e:
                    self.program(("signal.signal(signal.SIGTERM, signal.SIG_IGN)\n" if stubborn else "") +
                                 "Path('up').write_text('up')\ntime.sleep(60)\n")
                    real, end, sent, again = os.killpg, self.remedy._editor_ended, [], []
                    def killpg(pid, sig):
                        sent.extend([sig] if sig else [])
                        real(pid, sig)
                    def ended(p):
                        if self.started and not again:   # inside the shutdown the first stop began
                            again.append(p.pid)
                            os.kill(os.getpid(), signal.SIGHUP)
                        return end(p)
                    def first():
                        if (m.editor / "up").exists() and not again:
                            os.kill(os.getpid(), signal.SIGTERM)
                        return False
                    with patch.object(self.remedy.os, "killpg", killpg), patch.object(self.remedy, "_editor_ended", ended), \
                         self.assertRaises(Stop):
                        self.run_turn(m, e, stopped=first)
                    self.assertEqual(sent, [signal.SIGTERM, signal.SIGKILL][:1 + stubborn])
                    self.assertEqual((self.receipts[0]["ended"], m.kept), (True, []))
                    self.assertIn("cut short: Stop(", self.receipts[0]["error"])
                    with self.assertRaises(ProcessLookupError):
                        real(again[0], 0)
                    self.assertIs(signal.getsignal(signal.SIGTERM), stop)
            signal.signal(signal.SIGTERM, lambda *a: signal.signal(signal.SIGTERM, signal.SIG_IGN))
            with self.remedy._editor_stops():   # a stop that takes itself off stays off
                signal.raise_signal(signal.SIGTERM)
            self.assertIs(signal.getsignal(signal.SIGTERM), signal.SIG_IGN)

        def test_a_stop_on_the_way_into_the_shutdown_leaves_no_child(self):
            class Stop(Exception):
                pass
            def stop(signum, frame):
                raise Stop(signum)
            for n in (signal.SIGTERM, signal.SIGHUP):
                self.addCleanup(signal.signal, n, signal.signal(n, stop))
            for first in ("stop", "timeout"):
                with self.subTest(first=first), self.open() as m, self.remedy.open_editor(m) as e:
                    self.program("Path('up.new').write_text(str(os.getpid()))\nos.rename('up.new', 'up')\ntime.sleep(60)\n")
                    up, seen = m.editor / "up", []
                    def look():
                        if up.exists() and not seen:
                            seen.append("raised")
                            if first == "timeout":
                                raise self.remedy.Held("out of time")
                            os.kill(os.getpid(), signal.SIGTERM)
                        return False
                    def trace(frame, event, arg):   # HUP at the turn's first line after the one that raised
                        if frame.f_code is not self.remedy._editor_run.__code__:
                            return None
                        if event == "exception" and seen == ["raised"]:
                            seen.append("next")
                        elif event == "line" and seen[-1:] == ["next"]:
                            seen.append("sent")
                            os.kill(os.getpid(), signal.SIGHUP)
                        return trace
                    self.addCleanup(sys.settrace, sys.gettrace())
                    sys.settrace(trace)
                    try:
                        with self.assertRaises(Stop):
                            self.run_turn(m, e, stopped=look)
                    finally:
                        sys.settrace(None)
                    self.assertEqual((seen[-1], self.receipts[0]["ended"], m.kept), ("sent", True, []))
                    state = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(self.receipts[0]["pid"])], capture_output=True).stdout.strip()
                    self.assertTrue(not state or state.startswith(b"Z"), state)

        def test_an_answer_printed_as_every_message_is_read_by_its_result(self):
            self.program("keep = print\ndef print(x): keep(json.dumps([{'type': 'system'}, dict(json.loads(x), type='result'), 7]))\n")
            with self.open() as m, self.remedy.open_editor(m) as e:
                self.assertEqual(self.run_turn(m, e)["cost_usd"], .02)

        def test_a_stop_while_prepared_raises_at_once_and_mints_no_refusal(self):
            class Stop(Exception):
                pass
            def stop(*_):
                raise Stop("prepared")
            self.addCleanup(signal.signal, signal.SIGTERM, signal.signal(signal.SIGTERM, stop))
            reached = []
            def wall():
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(3)
                reached.append(True)
                return ""
            self.program()
            with self.open() as m, self.remedy.open_editor(m) as e, patch.object(self.remedy, "wall_why", wall):
                with self.assertRaisesRegex(Stop, "prepared"):
                    self.run_turn(m, e)
                self.assertEqual((reached, self.started), ([], []))
                self.assertIn("cut short", self.receipts[0]["error"])
                self.assertFalse((self.common_dir / "claude" / (self.remedy.NOT_STARTED % self.sid)).exists())

        def test_a_signal_after_the_last_pipe_read_preserves_stop_on_success_and_failure(self):
            for failing in (False, True):
                with self.subTest(failing=failing), self.open() as m, self.remedy.open_editor(m) as e:
                    flagged = []
                    def stop(*_):
                        flagged.append(True)
                    old = signal.signal(signal.SIGTERM, stop)
                    self.program("sys.exit(7)\n" if failing else "")
                    real = self.remedy._editor_stop if failing else self.remedy._editor_bill
                    sent = []
                    def late(*args):
                        value = real(*args)
                        if self.started and not sent:
                            sent.append(True)
                            os.kill(os.getpid(), signal.SIGTERM)
                        return value
                    try:
                        with patch.object(self.remedy, "_editor_stop" if failing else "_editor_bill", late), \
                             self.assertRaises(self.remedy.EditorStopped):
                            self.run_turn(m, e, stopped=lambda: bool(flagged))
                    finally:
                        signal.signal(signal.SIGTERM, old)
                    self.assertEqual((len(self.started), len(self.receipts), flagged), (1, 1, [True]))

        def test_the_last_words_before_an_exit_are_read(self):
            self.program()
            real = self.remedy._editor_poll
            def late(p):   # a launcher off the CPU between its last look and its poll
                time.sleep(.6 if self.started else 0)
                return real(p)
            with self.open() as m, self.remedy.open_editor(m) as e, patch.object(self.remedy, "_editor_poll", late):
                self.assertEqual(self.run_turn(m, e)["cost_usd"], .02)

        def test_unknown_end_preserves_all_roots_and_refuses_reopen(self):
            self.program()
            with self.open() as m, self.remedy.open_editor(m) as e:
                real = self.remedy._editor_stop
                def unknown(p):
                    gone = real(p)
                    return gone and not self.started
                with patch.object(self.remedy, "_editor_stop", unknown):
                    with self.assertRaisesRegex(self.remedy.Unfit, "end is unknown"):
                        self.run_turn(m, e)
                root = m.root
                self.assertTrue(m.kept)
                self.assertFalse(self.receipts[0]["ended"])
                with self.assertRaisesRegex(self.remedy.Unfit, "never reopened"):
                    self.run_turn(m, e)
            self.assertTrue(root.exists())
            self.remedy._drop_editor(root)

        def test_outside_stop_after_exit_keeps_stop_and_claude_conflict_holds_before_launch(self):
            self.program()
            with self.open() as m, self.remedy.open_editor(m) as e:
                with self.assertRaises(self.remedy.EditorStopped):
                    self.run_turn(m, e, stopped=lambda: bool(self.receipts))
                with patch.dict(m.markers, {b".claude/rules/conflict.md": [7]}):
                    with self.assertRaisesRegex(self.remedy.Unfit, "under .claude"):
                        self.run_turn(m, e)
                    self.assertEqual(self.started, [])

        def test_refusal_is_one_line_and_memory_survives_persistence_failure(self):
            with patch.object(self.remedy.os, "replace", side_effect=OSError("full")):
                wait = self.remedy.EditorWait(self.src / ".git", str(uuid.uuid4()), "line\nnew\udcff")
            self.assertNotIn("\n", str(wait))
            self.assertEqual(wait.consume(), str(wait))
            self.assertIsNone(wait.consume())

        def test_a_failed_cleanup_never_replaces_an_ended_turns_outcome(self):
            self.program()
            with self.open() as m, self.remedy.open_editor(m) as e:
                with patch.object(self.remedy.vendorbox, "_rmtree", side_effect=RecursionError), \
                     patch.object(self.remedy.sys, "stderr") as err:
                    self.assertTrue(self.run_turn(m, e)["ended"])
                self.assertTrue(err.write.called)
                self.remedy.import_edits(m, e)

        def test_shutdown_is_bounded_and_a_silent_ps_proves_no_end(self):
            p = subprocess.Popen([sys.executable, "-I", "-c", "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)"],
                                 start_new_session=True)
            self.addCleanup(p.wait)
            self.addCleanup(p.kill)
            import check_owner
            self.assertEqual(self.remedy._editor_start(p, lambda: 9), " ".join(check_owner.read("lstart", p.pid).split()))   # the readers' own form
            for raised, silent in ((self.remedy._Silent("slow"), True), (self.remedy.Held("signalled"), False)):
                with patch.object(self.remedy, "_editor_exchange", side_effect=raised):
                    if silent:
                        self.assertEqual(self.remedy._editor_ps(["-p", "1"], 1), b"")
                    else:   # a stop of the launcher's own is no silent ps
                        self.assertRaises(self.remedy.Held, self.remedy._editor_ps, ["-p", "1"], 1)
            at = time.monotonic()
            with patch.object(self.remedy.os, "killpg"), patch.object(self.remedy, "STOP_MAX", .1):
                self.assertFalse(self.remedy._editor_stop(p))   # no signal lands: bounded, and no end claimed
            self.assertLess(time.monotonic() - at, 5)
            p.kill()
            p.wait()
            for refused in (PermissionError, None):   # macOS refuses a group of zombies alone, where Linux takes the signal
                with patch.object(self.remedy.os, "killpg", side_effect=refused):
                    for rows, ended in ((b"", False), (b"%d Z+\n" % p.pid, True), (b"%d S\n" % p.pid, False), (b"1 S\n", True)):
                        with patch.object(self.remedy, "_editor_ps", return_value=rows):
                            self.assertIs(self.remedy._editor_ended(p), ended, (refused, rows))

        def test_a_ps_that_times_out_twice_does_not_refuse_the_start(self):
            self.program(before="import select\nif not select.select([0], [], [], 3)[0]: sys.exit('no stdin in 3 s')\n")   # as the real CLI
            real, asked = self.remedy._editor_ps, []
            def slow(args, timeout):
                asked.append(args)
                if len(asked) < 3:
                    time.sleep(1.8)
                    return b""
                return real(args, timeout)
            with self.open() as m, self.remedy.open_editor(m) as e, patch.object(self.remedy, "_editor_ps", slow):
                self.assertTrue(self.run_turn(m, e)["pid_start"])

    return WalledEditor


if __name__ == "__main__":
    import test_remedy
    WalledEditor = cases(test_remedy.PrivateMerge)
    unittest.main(verbosity=2)

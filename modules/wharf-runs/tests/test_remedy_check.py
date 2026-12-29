"""remedy-wall S5's cases: a private candidate proved, checked in its walled copy, committed and judged, with a stand-in
`check` and judge behind the real writes wall. Loaded by test_remedy.py. No live ref moves in any of them."""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

BIN = Path(__file__).resolve().parent.parent / "bin"
DONE = "print('10:00 rc=0 1s suite'); print('DONE 1/1')\n"


def cases(fixture, imports):
    class CheckedCandidate(unittest.TestCase):
        g, probe, open, commit, live, snapshot = (getattr(fixture, n) for n in ("g", "probe", "open", "commit", "live", "snapshot"))
        fork, answer, take = imports.fork, imports.answer, imports.take
        setUpClass = classmethod(fixture.setUpClass.__func__)

        def setUp(self):
            fixture.setUp(self)
            for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
                os.environ.pop(k, None)   # a dispatched run's own; the fixture's patch puts them back
            self.rv = self.remedy.common.load_source("remedy_check_rv", str(BIN / "run-vendor"))
            self.asked, self.row = [], {}
            self.checker(DONE)

        def checker(self, body):
            """The installed `check`: BODY, with its worktree, its arguments and its log folder at hand."""
            exe = self.t / "check"
            exe.write_text("#!%s\nimport os, signal, subprocess, sys, time\nfrom pathlib import Path\nwt, out = sys.argv[1], sys.argv[-1]\n%s"
                           % (sys.executable, body))
            exe.chmod(0o755)
            os.environ["VENDOR_CHECK"] = str(exe)

        def ask(self, verdicts=()):
            """A judge in this process: it keeps each prompt, and answers VERDICTS in turn, then pass. None: no result."""
            left = list(verdicts)

            def ask(cli, model):
                def judge(prompt, _seconds, _scratch):
                    self.asked.append(prompt)
                    said = left.pop(0) if left else "pass"
                    if said is None:
                        return "", {"error": "it went away"}, True
                    side = "kept" if said == "pass" else "unsure" if said == "unsure" else "lost"
                    return json.dumps({"main" if "=== MAIN ===" in prompt else "work": side, "branch": side, "verdict": said,
                                       "why": "read"}), {"error": ""}, False
                return judge
            return ask

        def judged(self, m, done, *, ci=False, ask=None, refs=None, **kw):
            """What S7's road asks of an imported candidate: its proof, then its check, its commit and its judge."""
            rv, files = self.rv, self.rv.candidate_files(m)
            why = rv.candidate_proof(m, done)
            if why:
                return why, None
            site = rv.candidate_site(m, done, **dict(dict(wt=self.src, cli="claude", msg="Merge it", ci=ci, refs=refs or {}), **kw))
            return rv.judge_merge(site, files=files, before=m.head, tip=m.second, question=m.question, ladder=[("claude", "opus")],
                                  later=lambda: [], ask=ask or self.ask(), deadline=time.time() + 900, least=300,
                                  scratch=self.scratch, row=self.row, held="held", hold=rv.MergeHeld)

        def road(self, text="base line\nbranch line\nmain line\n", *, answers=None, edits=None, **kw):
            """One conflict resolved to TEXT and taken through the road; the live checkout is as it was."""
            before = self.live()
            with self.open(kw.pop("second", None), **kw.pop("opened", {})) as m, self.remedy.open_editor(m) as e:
                for name, body in (edits or {"notes.txt": text}).items():
                    (m.editor / name).write_text(body)
                done = self.take(m, e, answers or {n: "edited" for n in edits or ["notes.txt"]})
                try:
                    why, made = self.judged(m, done, **kw)
                    self.assertEqual(m.git("for-each-ref"), "", "the commit is on no ref")
                    self.assertEqual(m.git("rev-parse", "HEAD"), m.head)
                    if made:
                        self.assertEqual(m.git("rev-list", "--parents", "-n", "1", made).split(), [made, m.head, m.second])
                        self.assertEqual((m.git("rev-parse", made + "^{tree}"), self.row["tree"]), (done.tree, done.tree))
                        self.log = m.git("log", "-1", "--format=%an <%ae>|%cn <%ce>|%B", made)
                finally:
                    self.assertEqual(self.live(), before)
                    self.assertEqual(m.kept, [])
                root = m.root
            self.assertFalse(root.exists())
            return why, made

        def test_a_hostile_check_reaches_neither_the_candidate_nor_the_live_checkout(self):
            self.g("update-ref", "refs/remotes/origin/main", self.main)
            ran = self.t / "ran"
            self.checker("""\
git = lambda *a: subprocess.run(['git', '-C', wt, *a], capture_output=True, text=True).stdout.strip()
assert sys.argv[2:4] == ['--local-why', "merge check: the launcher's staged merge"], sys.argv
assert git('rev-parse', 'origin/main') == %r and git('rev-parse', 'MERGE_HEAD') == %r
assert 'main line' in Path(wt, 'notes.txt').read_text()
assert not [k for k in os.environ if k.startswith(('DISPATCH_', 'BUILD_RESULT', 'GIT_DIR')) or k in %r], sorted(os.environ)
assert os.environ['CLAUDE_UNATTENDED'] and os.environ['CHECK_PASS_TTL'] == '0'
for k in ('TMPDIR', 'CHECK_LOGS', 'XDG_CACHE_HOME'):
    os.makedirs(os.environ[k], exist_ok=True); Path(os.environ[k], 'in').write_text('x')
os.makedirs(out)
root = Path(wt).parent
for p in (root / 'candidate/notes.txt', root / 'candidate/.git/config', root / 'candidate/.git/index', root / 'editor/notes.txt',
          root / 'new', Path(%r, 'notes.txt'), Path(%r, '.git/config')):
    try: open(p, 'a').write('unsafe')
    except OSError: pass
    else: sys.exit('wrote ' + str(p))
hook = Path(out, 'hook'); hook.write_text('#!/bin/sh\\ntouch %s\\n'); hook.chmod(0o755)
for k in ('core.fsmonitor', 'core.hooksPath', 'diff.external', 'core.sshCommand'): git('config', k, str(hook))
git('update-ref', 'refs/heads/main', 'HEAD')
Path(wt, '.git/MERGE_HEAD').unlink(); os.symlink(root / 'candidate/.git/config', Path(out, 'summary'))
""" % (self.main, self.main, sorted(self.remedy.common.LOGIN_TOKEN_VARS), str(self.src), str(self.src), ran) + DONE)
            poison = dict({k: "old" for k in self.remedy.common.LOGIN_TOKEN_VARS}, DISPATCH_QUEUE_JOB="q", BUILD_RESULT_TOOL="x")
            refs = self.remedy.check_refs(str(self.src), self.tip)
            self.assertEqual(refs, {"refs/remotes/origin/main": self.main, "refs/heads/main": self.main})
            with patch.dict(os.environ, poison):
                why, made = self.road(refs=refs)
            self.assertEqual((why, self.row["check"], self.row["judge"]["verdict"]), (None, "passed", "pass"))
            self.assertEqual(self.log, "seed <seed@example.invalid>|seed <seed@example.invalid>|Merge it\n\n" + self.rv.MERGE_TRAILER)
            self.assertIn("+main line", self.asked[0].partition("=== MERGE ===")[2])
            self.assertFalse(ran.exists())

        def test_a_check_is_told_no_vendors_commit_name(self):
            self.checker("assert not [k for k in os.environ if k.startswith(('GIT_AUTHOR', 'GIT_COMMITTER'))], sorted(os.environ)\n" + DONE)
            with patch.dict(os.environ, self.rv.vendor_names("codex")):
                self.assertEqual(self.road(cli="codex")[0], None)

        def test_a_check_behind_the_gh_gate_stays_behind_it(self):
            """The core took the gate's folder out of this process's PATH; the merge's own tests get it back, and no token."""
            gate = self.t / "gate"
            self.checker("assert (os.environ['PATH'].split(':')[0], os.environ.get('GH_TOKEN')) == (%r, None), os.environ['PATH']\n" % str(gate) + DONE)
            with patch.object(self.rv.v.common, "gated_env", lambda: dict(os.environ, PATH="%s:%s" % (gate, os.environ["PATH"]), GH_TOKEN="gh-gate")):
                self.assertEqual(self.road()[0], None)

        def test_a_check_that_fails_holds_and_one_that_did_not_run_is_lost(self):
            for body, why in (("print('10:00 rc=1 1s suite'); print('DONE 0/1'); sys.exit(1)", r"did not pass \(exit 1: DONE 0/1"),
                              ("print('UNRUN suite'); print('DONE 0/0'); sys.exit(3)", r"did not pass \(exit 3: DONE 0/0"),
                              ("print('UNRUN suite')", "no verdict of its own"),
                              ("print('10:00 rc=0 1s suite'); sys.exit(3)", "no verdict of its own"),
                              ("sys.stderr.write('Traceback'); sys.exit(1)", r"did not pass \(exit 1: Traceback")):
                self.checker(body + "\n")
                with self.subTest(body):
                    self.assertRegex(self.road()[0], why)
            self.checker("print('INTERRUPTED 0/0 by no room'); sys.exit(75)\n")
            lost = self.rv.MergeJudgeLost
            with self.assertRaisesRegex(lost, "no verdict here: INTERRUPTED"):
                self.road()
            for body, why in (("print('INTERRUPTED 0/1 by SIGTERM'); sys.stderr.write('Terminated'); sys.exit(143)", "here: INTERRUPTED 0/1"),
                              ("os.kill(os.getpid(), 9)", "here: exit -9"), ("sys.exit(127)", "here: exit 127")):
                self.checker(body + "\n")
                with self.subTest(body), self.assertRaisesRegex(lost, why):
                    self.road()
            for name, broken in (("wall_why", lambda: "no landlock"), ("_check_env", self.full)):
                with self.subTest(name), patch.object(self.remedy, name, broken), self.assertRaisesRegex(lost, "no landlock|No space"):
                    self.road()
            with self.assertRaisesRegex(lost, "road did not read"):
                self.road(ci=None)
            os.environ["VENDOR_CHECK"] = str(self.t / "none")
            with self.assertRaisesRegex(lost, "no installed check"):
                self.road()
            self.assertEqual(self.asked, [], "no judge reads a merge its check did not pass")

        @staticmethod
        def full(*_a):
            raise OSError(28, "No space left on device")

        def test_a_check_that_changes_its_copy_passes_nothing(self):
            self.checker("Path(wt, 'notes.txt').write_text('good\\n')\n" + DONE)
            self.assertEqual(self.road()[0], "the launcher's check changed the staged merge")
            self.checker("Path(wt, 'notes.txt').write_text('good\\n'); subprocess.run(['git', '-C', wt, 'add', '-A'])\n" + DONE)
            self.assertEqual(self.road()[0], "the launcher's check changed the staged merge")
            # the first module's suite mends what the second's then passes on
            suite = {"modules/%s/tests/check.sh" % n: "exit 0\n" for n in "ab"}
            self.fork(dict({"modules/a/x": "base\n", "modules/b/x": "base\n"}, **suite),
                      *({"modules/%s/x" % n: side for n in "ab"} for side in ("topic\n", "main\n")), anew=True)
            self.checker("""\
b = Path(wt, 'modules/b/x')
if 'modules/a/' in sys.argv[3]: b.write_text('good')
elif b.read_text() != 'good': sys.exit('b is broken')
""" + DONE)
            why, made = self.road(edits={"modules/a/x": "both\n", "modules/b/x": "broken\n"})
            self.assertEqual((why, made, self.asked), ("the launcher's check changed the staged merge", None, []))

        def test_a_compare_that_fails_is_the_hosts(self):
            real, lost, held = self.remedy._check_run, "did not read back", "changed the staged merge"
            for line, words in (("echo 'fatal: out of memory' >&2; exit 128", lost + r" \(exit 128: fatal: out of memory"),
                                ("kill -9 $$", lost + r" \(exit -9"),
                                ("echo 'warning: slow' >&2; exit 1", held)):
                def failing(m, b, env, argv, *a, line=line):
                    return real(m, b, env, ["/bin/sh", "-c", line] if "--quiet" in argv else argv, *a)
                with self.subTest(line), patch.object(self.remedy, "_check_run", failing):
                    if words == held:
                        self.assertRegex(self.road()[0], held)
                        continue
                    with self.assertRaisesRegex(self.rv.MergeJudgeLost, words):
                        self.road()
            self.assertEqual(self.asked, [])

        def test_a_wall_that_fails_as_a_program_starts_is_the_hosts(self):
            real, box = self.remedy.vendorbox.write_wall, self.remedy.vendorbox
            for which in ("--quiet", str(self.t / "check")):   # the compare, and the check itself: the trial before them passed
                for dies in ("raise MemoryError", "import sys; sys.exit('writes wall: landlock call 446: no memory')"):
                    def wall(argv, *a, dies=dies, which=which, **k):
                        return [sys.executable, "-c", dies] if which in argv else real(argv, *a, **k)
                    with self.subTest(which + ": " + dies), patch.object(box, "write_wall", wall), \
                            self.assertRaisesRegex(self.rv.MergeJudgeLost, r"wall did not start it \(exit 1: (MemoryError|writes wall)"):
                        self.road()
            self.assertEqual(self.asked, [])

        def test_a_check_that_moves_a_submodule_passes_nothing(self):
            lib = self.t / "lib"
            run = lambda *a: subprocess.run(["git", "-C", *map(str, a)], check=True, capture_output=True, env=self.env)
            subprocess.run(["git", "init", "-q", str(lib)], check=True, env=self.env)
            for text in ("one\n", "two\n"):
                (lib / "f").write_text(text)
                run(lib, "add", "f"); run(lib, "commit", "-q", "-m", text)
            run(self.t, "clone", "-q", lib, self.src / "lib"); run(self.src / "lib", "checkout", "-q", "HEAD~1")
            self.commit("topic", {".gitmodules": '[submodule "lib"]\n\tpath = lib\n\turl = %s\n' % lib})
            held = "the launcher's check changed the staged merge"
            for then, why in (("", None), ("Path(wt, 'lib/built').write_text('x')", None), ("sub('checkout', '-q', 'origin/HEAD')", held),
                              ("sub('checkout', '-q', 'origin/HEAD'); git('add', 'lib')", held),
                              ("Path(wt, 'lib/f').write_text('mended')", held)):
                self.checker("""\
git = lambda *a: subprocess.run(['git', '-C', wt, '-c', 'protocol.file.allow=always', *a], check=True)
sub = lambda *a: git('-C', 'lib', *a)
git('submodule', '--quiet', 'update', '--init')
assert Path(wt, 'lib/f').read_text() == 'one\\n'
""" + then + "\n" + DONE)
                with self.subTest(then):
                    self.assertEqual(self.road()[0], why)

        def test_a_partial_clone_gives_the_copy_its_fork_point_too(self):
            for key in ("uploadpack.allowFilter", "uploadpack.allowAnySHA1InWant"):
                self.g("config", key, "true")
            snap = self.snapshot({"new.txt": "work\n"})
            origin, self.src = self.src, self.t / "partial"
            subprocess.run(["git", "clone", "-q", "--filter=blob:none", "-b", "topic", "file://%s" % origin, str(self.src)],
                           check=True, env=self.env)
            self.g("fetch", "-q", "origin", "+refs/wip/topic:refs/remotes/vendor-wip/topic")
            self.checker("""\
r = subprocess.run('git show $(git merge-base origin/main HEAD):notes.txt', shell=True, cwd=wt, capture_output=True, text=True)
if r.stdout != 'base line\\n': sys.exit(r.stderr or 'read ' + r.stdout)
""" + DONE)
            refs = self.remedy.check_refs(str(self.src), self.tip)
            self.assertEqual(self.road(second=snap, opened={"question": "sandbox"}, edits={"new.txt": "mended\n"}, refs=refs)[0], None)

        def test_a_check_past_its_time_is_lost_with_all_it_started(self):
            self.checker("""\
kid = subprocess.Popen([sys.executable, '-c', 'import signal, time; signal.signal(15, signal.SIG_IGN); time.sleep(300)'], process_group=0) \\
    if sys.version_info >= (3, 11) else subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'], preexec_fn=os.setpgrp)
print('kid', kid.pid, flush=True); time.sleep(300)
""")
            real, seen = self.remedy._check_run, []

            def short(m, b, env, argv, seconds, stopped):
                if argv[0] == "/usr/bin/true":
                    return real(m, b, env, argv, seconds, stopped)
                exchange = self.remedy._editor_exchange

                def kept(p, ready, prompt, tick, asked, handoff, said, *who):
                    def late():   # its time is over once it has named its child, however slow the host
                        if b"kid " in said["out"] and said["out"].endswith(b"\n"):
                            raise self.remedy.CheckLate("over")
                        return tick()
                    if who:
                        seen.append(said)
                    return exchange(p, ready, prompt, late if who else tick, asked, handoff, said, *who)
                with patch.object(self.remedy, "_editor_exchange", kept):
                    return real(m, b, env, argv, seconds, stopped)
            with patch.object(self.remedy, "_check_run", short), patch.object(self.remedy, "CHECK_STOP", 5):
                with self.assertRaisesRegex(self.rv.MergeJudgeLost, "did not end within"):
                    self.road()
            kid = seen[0]["out"].split(b"kid ")[1].decode().strip()
            stat = subprocess.run(["ps", "-o", "stat=", "-p", kid], capture_output=True, text=True).stdout.strip()
            self.assertTrue(not stat or stat.startswith("Z"), stat)

        def test_a_check_that_outlives_term_is_killed_though_ps_is_silent(self):
            p = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(15, signal.SIG_IGN); print('up', flush=True); time.sleep(300)"],
                                 start_new_session=True, stdout=subprocess.PIPE)
            self.addCleanup(p.stdout.close)
            self.assertEqual(p.stdout.readline(), b"up\n")
            with patch.object(self.remedy, "_editor_ps", lambda *_a: b""), patch.object(self.remedy, "CHECK_STOP", 1):
                self.assertFalse(self.remedy._check_stop(p), "an end ps does not show is unproved")
            self.assertEqual(p.poll(), -9)

        def test_an_unproved_end_keeps_the_folder_and_a_stop_is_no_word_on_the_merge(self):
            with self.open() as m, self.remedy.open_editor(m) as e:
                (m.editor / "notes.txt").write_text("both\n")
                done = self.take(m, e, {"notes.txt": "edited"})
                real = self.remedy._check_stop
                with patch.object(self.remedy, "_check_stop", lambda p: real(p) and False):
                    self.assertRegex(self.judged(m, done)[0], "end of the launcher's check is unproved")
                self.assertEqual(m.kept, ["the check's copy"])
                self.assertRegex(self.judged(m, done)[0], "checked once")
                m.kept.clear()
            self.checker("time.sleep(300)\n")
            with patch.object(self.remedy, "CHECK_STOP", 5), self.assertRaises(self.remedy.EditorStopped):
                self.road(stopped=lambda: True)

        def test_ci_is_the_road_only_on_the_word_read_before_the_turn(self):
            self.checker("sys.exit('ran')\n")
            why, made = self.road(ci=True)
            self.assertEqual((why, self.row["check"], bool(made)), (None, "left to the PR's CI", True))
            for body, road in (("print('ci')", True), ("print('local — no CI')", False), ("pass", None), ("print('ci'); sys.exit(254)", None),
                               ("os.kill(os.getpid(), 9)", None), ("sys.exit(2)", None),
                               ("sys.stderr.write('check: no `- check:` command line'); sys.exit(2)", False),
                               ("sys.stderr.write('check: share.sh printed no line: mend it, then run check again'); sys.exit(2)", None)):
                self.checker(body + "\n")
                with self.subTest(body):
                    self.assertIs(self.rv.v.ci_road(self.src), road)

        def test_a_candidate_altered_while_its_check_ran_is_held(self):
            def put(m):
                (m.candidate / "notes.txt").write_text("other\n")

            def stage(m):
                put(m)
                m.git("add", "notes.txt")
            for alter, words in ((put, "did not stage"), (stage, "does not hold the tree"),
                                 (lambda m: (m.candidate / "loose").write_text("x"), "untracked"),
                                 (lambda m: (m.candidate / ".git/MERGE_HEAD").unlink(), "no open merge")):
                with self.open() as m, self.remedy.open_editor(m) as e:
                    (m.editor / "notes.txt").write_text("both\n")
                    done = self.take(m, e, {"notes.txt": "edited"})
                    check = self.rv.merge_check

                    def checked(*a, **k):
                        alter(m)
                        return check(*a, **k)
                    with self.subTest(words), patch.object(self.rv, "merge_check", checked):
                        self.assertRegex(self.judged(m, done, ci=True)[0], "after the launcher's check: .*" + words)
            self.assertEqual(self.asked, [])

        def test_a_git_that_fails_in_the_candidate_is_the_hosts(self):
            run = subprocess.run
            for broken in ("--diff-filter=U", "--others", "check-attr", ":notes.txt", "--quiet"):
                def failing(argv, *a, **k):
                    if broken in argv and "candidate" in " ".join(argv):
                        return subprocess.CompletedProcess(argv, 128, b"", b"fatal: out of memory")
                    return run(argv, *a, **k)
                with self.open() as m, self.remedy.open_editor(m) as e:
                    (m.editor / "notes.txt").write_text("both\n")
                    done = self.take(m, e, {"notes.txt": "edited"})
                    with self.subTest(broken), patch.object(self.rv, "candidate_proof", lambda *a, real=self.rv.candidate_proof, n=[]:
                            n.append(1) or (None if len(n) == 1 else real(*a))), patch.object(self.rv.subprocess, "run", failing), \
                            self.assertRaisesRegex(self.rv.MergeJudgeLost, "did not read back .*out of memory"):
                        self.judged(m, done, ci=True)
            with self.open() as m, self.remedy.open_editor(m) as e:   # a path settled by its deletion is no failure
                (m.editor / "notes.txt").unlink()
                done = self.take(m, e, {"notes.txt": "delete"})
                self.assertIsNone(self.rv.candidate_proof(m, done))

        def test_a_git_that_cannot_start_and_a_live_git_that_fails_are_the_hosts(self):
            run = subprocess.run
            for broken, how in (("write-tree", OSError), ("--others", OSError), ("commit-tree", OSError), ("var", OSError), ("var", None)):
                def failing(argv, *a, **k):
                    if broken not in argv:
                        return run(argv, *a, **k)
                    if how:
                        raise how(12, "out of memory")
                    return subprocess.CompletedProcess(argv, 128, "", "fatal: out of memory")
                with self.open() as m, self.remedy.open_editor(m) as e:
                    (m.editor / "notes.txt").write_text("both\n")
                    done = self.take(m, e, {"notes.txt": "edited"})
                    proof, asked = self.rv.candidate_proof, []
                    with self.subTest(broken + str(how)), patch.object(self.rv, "candidate_proof", lambda *a:
                            asked.append(1) or (None if len(asked) == 1 else proof(*a))), \
                            patch.object(self.rv.subprocess, "run", failing), \
                            self.assertRaisesRegex(self.rv.MergeJudgeLost, "did not read .*out of memory"):
                        self.judged(m, done, ci=True)

        def test_a_stop_in_a_candidates_git_stays_a_stop(self):
            run, stop = subprocess.run, self.rv.v.Refused("launcher stopped by signal 15")
            for at in ("write-tree", "--others", "commit-tree", "var"):
                def stopping(argv, *a, **k):
                    if at in argv:
                        raise stop
                    return run(argv, *a, **k)
                with self.open() as m, self.remedy.open_editor(m) as e:
                    (m.editor / "notes.txt").write_text("both\n")
                    done = self.take(m, e, {"notes.txt": "edited"})
                    with self.subTest(at), patch.object(self.rv.subprocess, "run", stopping), \
                            self.assertRaises(self.rv.v.Refused) as got:
                        self.judged(m, done, ci=True)
                    self.assertIs(got.exception, stop)

        def test_a_submodule_a_snapshot_removed_is_one_of_its_files(self):
            self.g("update-index", "--add", "--cacheinfo", "160000,%s,sub" % self.main)
            self.g("commit", "-q", "-m", "a submodule")
            self.tip = self.g("rev-parse", "HEAD")
            self.g("rm", "-q", "--cached", "sub")
            snap = self.snapshot({"new.txt": "work\n"})
            with self.open(second=snap, question="sandbox") as m:
                self.assertEqual(self.rv.candidate_files(m), ["new.txt", "sub"])

        def test_a_snapshots_files_read_by_a_git_that_cannot_start_are_the_hosts(self):
            with self.open(second=self.snapshot({"new.txt": "work\n"}), question="sandbox") as m, \
                    patch.object(self.rv.subprocess, "run", side_effect=OSError(12, "no memory")), \
                    self.assertRaisesRegex(self.remedy.Held, "did not start: .*no memory"):
                self.rv.candidate_files(m)

        def test_markers_hold_at_every_width_and_in_a_file_the_merge_had_settled(self):
            self.commit("topic", {".gitattributes": "notes.txt conflict-marker-size=12\n", "own.txt": "a\n"})
            for text in ("<<<<<<< a\nx\n", "x\n>>>>>>> b\n", ">" * 12 + " b\n"):
                with self.subTest(text):
                    self.assertRegex(self.road(text)[0], "conflict markers in notes.txt")
            self.assertRegex(self.road(edits={"notes.txt": "both\n", "own.txt": "<<<<<<< a\n"})[0], "markers in own.txt")
            # git's own stages hold the markers of a file renamed apart, one wider: `ours` and `theirs` bring them back
            text = "".join("line %d\n" % i for i in range(9))
            self.fork({"pkg.x": text}, {"pkg.x": None, "a.x": text + "topic\n"}, {"pkg.x": None, "b.x": text + "main\n"}, anew=True)
            with self.open() as m, self.remedy.open_editor(m) as e:
                self.assertIn([8], list(m.markers.values()))
                done = self.take(m, e, {"pkg.x": "delete", "a.x": "ours", "b.x": "theirs"})
                self.assertRegex(self.judged(m, done, ci=True)[0], "conflict markers in a.x, b.x")

        def test_a_snapshot_keeps_its_marker_fixtures_and_is_asked_its_own_question(self):
            self.commit("topic", {"fixture.txt": "<<<<<<< old\n"})
            snap = self.snapshot({"new.txt": "work\n", "case.txt": "<<<<<<< a fixture\n"})
            opened = {"question": "sandbox"}
            why, made = self.road(second=snap, opened=opened, edits={"new.txt": "work, mended\n"})
            self.assertEqual((why, bool(made)), (None, True))
            self.assertTrue(self.asked[0].startswith("You judge one repaired build."))
            self.assertEqual(self.row["judge"]["main"], "kept")
            for edits in ({"new.txt": "work\n<<<<<<< mine\n"}, {"fixture.txt": "<<<<<<< old\n>>>>>>> mine\n"}):
                with self.subTest(edits):
                    self.assertRegex(self.road(second=snap, opened=opened, edits=edits)[0], "conflict markers in " + list(edits)[0])

        def test_a_judge_that_fails_holds_and_one_that_is_lost_does_not(self):
            for said in ("fail", "unsure"):
                why, made = self.road(ask=self.ask([said]))
                self.assertRegex(why, r"the judge \(claude, opus\) did not pass the merge \(%s\)" % said)
                self.assertIsNone(made)
                self.assertNotIn("tree", self.row)
            with self.assertRaisesRegex(self.rv.MergeJudgeLost, "gave no result"):
                self.road(ask=self.ask([None]))
            # read in pieces: the last one's word holds the whole
            ours, theirs = ("".join("%s line %d\n" % (x, i) for i in range(120)) for x in ("topic", "main"))
            self.fork({n: "end\n" for n in ("a.txt", "b.txt")}, {n: ours + "end\n" for n in ("a.txt", "b.txt")},
                      {n: theirs + "end\n" for n in ("a.txt", "b.txt")}, anew=True)
            both = {n: ours + theirs + "end\n" for n in ("a.txt", "b.txt")}
            for said, words in ((["pass", "fail"], r"did not pass the merge \(fail\)"), (["pass", "pass"], None)):
                self.asked.clear()
                with patch.object(self.rv, "merge_cap", lambda cli: self.remedy.chars_cap(13000)):
                    why, made = self.road(edits=both, ask=self.ask(said), ci=True)
                self.assertEqual((len(self.asked), len(self.row["judge"].get("pieces", []))), (2, 2), [len(x) for x in self.asked])
                self.assertRegex(why, words) if words else self.assertTrue(made)

        def test_the_installed_check_itself_runs_behind_the_wall(self):
            """bin/check on its local road: its line is the base's, its logs and what its script writes stay in the box."""
            self.fork({"AGENTS.md": "- check: `sh ok.sh`\n", "ok.sh": "grep -q 'main line' notes.txt && echo x > made\n", "notes.txt": "base line\n"},
                      {"notes.txt": "base line\nbranch line\n"}, {"notes.txt": "base line\nmain line\n"}, anew=True)
            self.g("update-ref", "refs/remotes/origin/main", self.main)
            os.environ["VENDOR_CHECK"] = str(BIN / "check")
            tools = self.t / "tools"   # this Python by name: behind a Mac's wall Apple's own python3 is a shim that cannot start
            tools.mkdir()
            (tools / "python3").write_text("#!/bin/sh\nexec '%s' \"$@\"\n" % sys.executable)
            (tools / "python3").chmod(0o755)
            os.environ["PATH"] = "%s%s%s" % (tools, os.pathsep, os.environ["PATH"])
            refs = self.remedy.check_refs(str(self.src), self.tip)
            self.assertEqual(refs, {"refs/remotes/origin/main": self.main})   # a local main `check` would not read stays out
            self.assertEqual((self.road(refs=refs)[0], self.row["check"]), (None, "passed"))
            self.assertRegex(self.road("neither\n", refs=refs)[0], r"did not pass \(exit 1: DONE 0/1")
            # an origin with no AGENTS.md yet: `check` reads the local main's, so the copy has that ref too
            self.g("update-ref", "refs/remotes/origin/main", self.g("rev-list", "--max-parents=0", "main"))
            refs = self.remedy.check_refs(str(self.src), self.tip)
            self.assertEqual((self.road(refs=refs)[0], self.row["check"]), (None, "passed"))
            self.assertEqual(os.listdir(os.environ["HOME"]), [])
    return CheckedCandidate

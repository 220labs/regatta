"""S15: the dormant folder relay and client-supplied files on a stand-in gh. No GitHub or model call."""
import base64
import contextlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

MODULES = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(MODULES / "wharf/tests"), str(MODULES / "wharf-runs/bin")]
import test_gh_gate as gate  # noqa: E402
import ghrelay  # noqa: E402


def setUpModule():
    gate.setUpModule()
    standin = gate.BIN / "gh"
    standin.write_text(standin.read_text().replace('"--body-file" in args else None',
                                                 '"--body-file" in args or args[:2] == ["variable", "set"] or '
                                                 '(args[:2] == ["workflow", "run"] and "--json" in args) else None'))
    core = gate.T / "modules/regatta/hooks/run_context.py"
    core.write_text(core.read_text() + "\nOVERRIDE = real.OVERRIDE\nstamp = real.stamp\n"
                    "strictest = real.strictest\nDAMAGED = real.DAMAGED\n_found = real._found\n"
                    "def folder(reading=False):\n    return %r\n" % str(gate.RECORDS))


def tearDownModule():
    gate.tearDownModule()


class Relay(gate.Gate):
    def setUp(self):
        super().setUp()
        self.session("vendor-build", "r", remote_only=True, own=["o/r", gate.BRANCH])
        self.github(pulls={"o/r": [gate.pull(7, gate.BRANCH), gate.pull(8, "claude/y/other")]})
        self.temp = tempfile.TemporaryDirectory(prefix="ghgate-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.queue = self.root / "queue"
        self.queue.mkdir()
        stage = self.root / "wharf"
        for part in ("gate", "hooks", ".claude-plugin"):
            (stage / part).mkdir(parents=True)
        shutil.copy2(gate.GATE / "gh", stage / "gate/gh")
        shutil.copy2(ghrelay.__file__, stage / "gate/gh.py")
        for name in ("gh_policy.py", "run_gh.py", "gh_reference.tsv"):
            shutil.copy2(gate.GATE.parent / "hooks" / name, stage / "hooks" / name)
        (stage / ".claude-plugin/plugin.json").write_text('{"name":"wharf"}')
        self.env = gate.clean_env(PATH=os.pathsep.join([str(stage / "gate"), str(gate.BIN), os.environ["PATH"]]),
                                  REGATTA_GH_RELAY_DIR=str(self.queue))
        self.record = gate.rc.read(root=str(gate.RECORDS))

    @contextlib.contextmanager
    def broker(self, record=None):
        with mock.patch.dict(os.environ, gate.clean_env(), clear=True):
            with ghrelay.broker(str(self.queue), self.record if record is None else record, str(gate.GATE)) as b:
                yield b

    def bash(self, text, cwd="r", stdin="", **env):
        with self.broker():
            return subprocess.run(["bash", "--norc", "-c", text], cwd=gate.REPOS / cwd,
                                  env={**self.env, **env}, input=stdin, capture_output=True, text=True, timeout=30)

    def raw(self, request, record=None):
        rid = "0123456789abcdef"
        for p in self.queue.iterdir():
            p.unlink()
        with self.broker(record):
            beat = self.queue / (rid + ".beat")
            beat.write_bytes(b"")
            (self.queue / (rid + ".part")).write_text(json.dumps(request))
            beat.touch()
            (self.queue / (rid + ".part")).rename(self.queue / (rid + ".req"))   # whole, as the client sends it
            end = time.monotonic() + 60
            while not (self.queue / (rid + ".res")).exists() and time.monotonic() < end:
                beat.touch()
                time.sleep(0.02)
            got = json.loads((self.queue / (rid + ".res")).read_bytes())
        return got["rc"], base64.b64decode(got["stdout"]), base64.b64decode(got["stderr"])

    def gh_is(self, body):
        """The stand-in gh is BODY until the case ends; it logs each start first."""
        standin = gate.BIN / "gh"
        self.addCleanup(standin.write_text, standin.read_text())
        standin.write_text("#!%s -I\nimport os, sys, time\nopen(%r, 'a').write('started\\n')\n%s\n"
                           % (sys.executable, str(gate.LOG), body))
        gate.LOG.unlink(missing_ok=True)

    def started(self):
        return len(gate.LOG.read_text().splitlines()) if gate.LOG.exists() else 0

    def popen(self, *words, **kw):
        return subprocess.Popen(["gh", *words], cwd=gate.REPOS / "r", env=self.env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)

    def until(self, what, most=30):
        end = time.monotonic() + most
        while not what() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(what())

    def request(self, words):
        return dict(argv=words, files=[], stdin="", repo="")

    def test_read_write_and_identity(self):
        lodged = gate.HOME / ".local/state/regatta/gh-remote"
        before = set(lodged.iterdir()) if lodged.exists() else set()   # a killed call's, which the gate's sweep takes in a day
        read = self.runs("gh pr view 8")
        self.assertNotIn("GH_TOKEN", read["env"])
        write = self.runs("GH_TOKEN=forged GH_CONFIG_DIR=/forged gh issue create -t a -b b")
        self.assertEqual(write["env"]["GH_TOKEN"], gate.MACHINE)
        self.assertEqual((write["seen"], Path(write["cwd"]).name), ([], "at"))
        self.assertEqual(write["env"]["PATH"].split(os.pathsep)[0], str(gate.GATE / "no-git"))
        self.assertEqual(write["env"]["GH_REPO"], "o/r")
        self.assertEqual(set(lodged.iterdir()) - before, set())

    def test_only_the_broker_decides_attendance(self):
        self.record = {**self.record, "unattended": None}
        got = self.runs("gh repo delete o/r --yes")
        self.assertEqual(got["env"]["GH_TOKEN"], gate.MACHINE)
        self.record = {**self.record, "unattended": "vendor-build"}
        self.refuses("gh repo delete o/r --yes", "unattended")

    def test_trusted_root_spellings_are_canonical_and_frozen(self):
        root = gate.REPOS / "r"
        path = root / "body-under-alias.md"
        path.write_text("body under a trusted alias")
        self.addCleanup(path.unlink)
        link = self.root / "checkout"
        link.symlink_to(root, target_is_directory=True)
        self.addCleanup(link.unlink)
        key = self.record["roots"][str(root)]
        for spelling in (str(root), "/" + str(root), str(root) + "/.", str(link)):
            self.assertTrue(os.path.samefile(root, spelling))
            self.record = {**self.record, "roots": {spelling: key}}
            self.assertEqual(self.runs("gh issue create -t a --body-file body-under-alias.md")["files"],
                             ["body under a trusted alias"])
        with self.broker():
            link.unlink()
            link.symlink_to(gate.REPOS / "other", target_is_directory=True)
            got = subprocess.run(["gh", "issue", "create", "-t", "a", "--body-file", path.name], cwd=root,
                                 env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual((got.returncode, got.stderr), (0, ""))

    def test_retained_pipe_writers_do_not_hold_a_broker_slot(self):
        pipes = [os.pipe(), os.pipe()]
        streams = [os.fdopen(rd, "rb") for rd, _ in pipes]
        client, acquired = None, 0
        with self.broker() as b:
            real_spawn = b._spawn

            def spawn(_cmd, **kw):
                kw.update(stdout=pipes[0][1], stderr=pipes[1][1])
                worker = real_spawn([sys.executable, "-I", "-c", "import sys; sys.stdin.buffer.read()"], **kw)
                worker.stdout, worker.stderr = streams
                return worker

            try:
                with mock.patch.object(b, "_spawn", side_effect=spawn):
                    client = subprocess.Popen(["gh", "issue", "list"], cwd=gate.REPOS / "r", env=self.env,
                                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    out, err = client.communicate(timeout=30)
                self.assertEqual((client.returncode, out, err), (0, b"", b""))
                for _ in range(3):
                    self.assertTrue(b.slots.acquire(blocking=False), "the completed request did not release its slot")
                    acquired += 1
            finally:
                for _, wr in pipes:
                    os.close(wr)   # the test owns the writers outside the worker's process group
                for _ in range(acquired):
                    b.slots.release()
                if client is not None:
                    if client.poll() is None:
                        client.kill()
                    client.communicate(timeout=10)
                for stream in streams:
                    stream.close()

    def test_broker_judges_forged_requests_and_context(self):
        for words in (["pr", "merge", "8"], ["pr", "ready", "8"], ["pr", "checkout", "8"],
                      ["pr", "edit", "7", "-t", "x"], ["api", "graphql", "-f", "query=mutation { x }"]):
            rc, out, err = self.raw(self.request(words))
            self.assertEqual((rc, out), (1, b""), (words, err))
            self.assertIn(b"refused", err)
        for key in ("unattended", "owner", "start", "key", "own", "roots", "remote_only"):
            rc, out, err = self.raw(dict(self.request(["issue", "list"]), **{key: False}))
            self.assertEqual((rc, out), (1, b""), (key, err))
        for name in ("worker", "serve", "launch"):
            self.refuses("gh " + name, "not a verb")

    def test_stdin_and_copied_files(self):
        body = "hello\n" + "x" * 200000
        self.assertEqual(self.runs("gh workflow run ci.yml --json", stdin='{"input":"value"}')["stdin"],
                         '{"input":"value"}')
        self.assertEqual(self.runs("gh issue create -t a --body-file -", stdin=body)["stdin"], body)
        self.assertEqual(json.loads(self.runs("gh api repos/o/r/issues --input -", stdin='{"title":"a"}')["stdin"]), {"title": "a"})
        self.assertEqual(json.loads(self.runs("gh api repos/o/r/issues -F body=@-", stdin=body)["stdin"]), {"body": body})
        late = ("python3 -c 'import os,time; os.write(1,b\"first \" ); time.sleep(.2); os.write(1,b\"last\")' | "
                "{ python3 -c 'import os; os.set_blocking(0,False)'; gh issue create -t a --body-file -; }")
        self.assertEqual(self.runs(late)["stdin"], "first last")
        path = gate.REPOS / "r/body.md"
        path.write_text(body)
        self.addCleanup(path.unlink, missing_ok=True)
        got = self.runs("gh issue create -t a --body-file body.md")
        self.assertEqual(got["files"], [body[:99]])
        self.assertNotIn(str(path), got["words"])
        inner = gate.REPOS / "r/inner.md"
        inner.symlink_to(path)
        self.addCleanup(inner.unlink)
        got = self.runs("gh issue create -t a --body-file inner.md")   # as the gate: a link inside the roots is its file
        self.assertEqual((got["files"], os.path.basename(got["words"][-1])), ([body[:99]], "inner.md"))
        link = gate.REPOS / "r/link.md"
        link.symlink_to(gate.HOME / ".git-credentials")
        self.addCleanup(link.unlink)
        self.refuses("gh issue create -t a --body-file link.md")
        hard = gate.REPOS / "r/hard.md"
        os.link(path, hard)
        self.addCleanup(hard.unlink)
        self.refuses("gh issue create -t a --body-file hard.md")
        self.refuses("gh issue create -t a --body-file " + str(gate.HOME / ".git-credentials"))

    def test_implicit_variable_stdin_and_its_size_bound(self):
        self.assertEqual(self.runs("gh variable set EXAMPLE", stdin="piped value")["stdin"], "piped value")
        got = self.bash("gh variable set EXAMPLE", stdin="x" * ((16 << 20) + 1))
        self.assertEqual(got.returncode, 1)
        self.assertIn("over 16 MB", got.stderr)

    def test_literal_hyphens_do_not_wait_for_stdin_eof(self):
        for words in (["issue", "create", "-t", "-", "-b", "body"],
                      ["issue", "create", "-t", "title", "-b", "-"],
                      ["issue", "create", "-t", "title", "-b", "literal=-"],
                      ["issue", "list", "--template", "-"],
                      ["api", "repos/o/r/issues", "-f", "body=@-"]):
            rd, wr = os.pipe()
            try:
                with os.fdopen(rd, "rb") as stream, self.broker():
                    got = subprocess.run(["gh", *words], cwd=gate.REPOS / "r", env=self.env, stdin=stream,
                                         capture_output=True, text=True, timeout=30)
                self.assertEqual((got.returncode, got.stderr), (0, ""), words)
            finally:
                os.close(wr)

    def test_cleanup_failures_keep_completed_write_and_read_status(self):
        code = """import json, sys, tempfile
sys.path.insert(0, %r)
import ghrelay
def stuck(self):
    raise OSError(39, 'Directory not empty')
tempfile.TemporaryDirectory.cleanup = stuck
record, req = json.load(sys.stdin)
sys.exit(ghrelay.execute(record, req, %r))
""" % (str(MODULES / "wharf-runs/bin"), str(gate.GATE))
        for words, want in ((["issue", "create", "-t", "a", "-b", "b"], 0), (["issue", "list", "-S", "seven"], 7)):
            gate.LOG.unlink(missing_ok=True)
            got = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", code], cwd=gate.REPOS / "r",
                                 env=gate.clean_env(), input=json.dumps([self.record, self.request(words)]),
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual((got.returncode, got.stderr), (want, ""), words)
            self.assertEqual(len(gate.LOG.read_text().splitlines()), 1)

    def test_both_permitted_output_streams_fit_the_reply(self):
        standin = gate.BIN / "gh"
        original = standin.read_text()
        self.addCleanup(standin.write_text, original)
        standin.write_text("#!%s -I\nimport sys\nsys.stdout.buffer.write(b'o' * (10 << 20))\n"
                           "sys.stderr.buffer.write(b'e' * (10 << 20))\nsys.exit(7)\n" % sys.executable)
        got = self.bash("gh issue list")
        self.assertEqual(got.returncode, 7)
        self.assertEqual((len(got.stdout), set(got.stdout)), (10 << 20, {"o"}))
        self.assertEqual((len(got.stderr), set(got.stderr)), (10 << 20, {"e"}))

    def test_broker_never_reads_a_requested_path(self):
        inside = gate.REPOS / "r/not-sent.md"
        inside.write_text("not supplied by the client")
        self.addCleanup(inside.unlink, missing_ok=True)
        for path in (gate.HOME / ".git-credentials", inside):
            for legacy in (False, True):
                req = self.request(["issue", "create", "-t", "a", "--body-file", str(path)])
                if legacy:
                    req.pop("files")
                    req["cwd"] = str(inside.parent)
                rc, out, err = self.raw(req)
                self.assertEqual((rc, out), (1, b""), err)
                self.assertIn(b"refused", err)
                self.assertFalse(gate.LOG.exists())
        req = self.request(["issue", "create", "-t", "a", "--body-file", "relay-file-0"])
        req["files"] = [[str(inside), base64.b64encode(b"supplied bytes").decode()]]
        inside.unlink()
        rc, out, err = self.raw(req)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(gate.LOG.read_text())["files"], ["supplied bytes"])

    def test_every_file_word_is_sent_by_the_client(self):
        path = gate.REPOS / "r/relay-data.json"
        path.write_text('{"body":"hello"}')
        self.addCleanup(path.unlink, missing_ok=True)
        for text in ("issue create -t a --body-file=relay-data.json", "release create v1 --notes-file relay-data.json",
                     "release create v1 relay-data.json#label", "workflow run ci.yml -F body=@relay-data.json",
                     "api repos/o/r/issues -F body=@relay-data.json", "api repos/o/r/issues --input=relay-data.json",
                     "issue create -t a -b b --attach relay-data.json#label", "pr create -t a -T relay-data.json",
                     "variable set --env-file relay-data.json"):
            got = self.runs("gh " + text)
            self.assertNotIn("relay-data.json", got["words"], text)
            self.assertTrue(got["files"] or got["stdin"], text)
        self.refuses("gh secret set --env-file relay-data.json", "remote-only")

    def test_missing_malformed_and_oversize_file_payloads_refuse(self):
        words = ["issue", "create", "-t", "a", "--body-file", "relay-file-0"]
        path = str(gate.REPOS / "r/body.md")
        for payload in ([], [[path, "!"]], [[path, 1]], [[path]], [[path, ""], [path, ""]],
                        [["../body.md", ""]], [[str(gate.HOME / ".git-credentials"), ""]]):
            rc, out, err = self.raw(dict(self.request(words), files=payload))
            self.assertEqual((rc, out), (1, b""), (payload, err))
            self.assertFalse(gate.LOG.exists())
        req = self.request(words)
        req.update(files=[[path, base64.b64encode(b"x" * (16 << 20)).decode()]], stdin="eA==")
        self.assertIn(b"over 16 MB", self.raw(req)[2])
        large = gate.REPOS / "r/large.md"
        large.write_bytes(b"x" * ((16 << 20) + 1))
        self.addCleanup(large.unlink)
        self.refuses("gh issue create -t a --body-file large.md", "over 16 MB")

    def test_links_and_special_files_in_the_queue(self):
        fd = os.open(self.queue, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for kind in ("link", "hard", "fifo"):
                target = self.queue / kind
                if kind == "link":
                    target.symlink_to(gate.HOME / ".git-credentials")
                elif kind == "hard":
                    os.link(gate.HOME / ".git-credentials", target)
                else:
                    os.mkfifo(target)
                with self.assertRaises((OSError, ValueError)):
                    ghrelay.plain(fd, kind)
        finally:
            os.close(fd)
        rid = "fedcba9876543210"
        before = (gate.HOME / ".git-credentials").read_bytes()
        with self.broker():
            (self.queue / (rid + ".beat")).write_bytes(b"")
            (self.queue / (rid + ".req")).symlink_to(gate.HOME / ".git-credentials")
            end = time.monotonic() + 10
            while not (self.queue / (rid + ".res")).exists() and time.monotonic() < end:
                time.sleep(0.02)
            res = json.loads((self.queue / (rid + ".res")).read_bytes())
        self.assertEqual(res["rc"], 1)
        self.assertNotIn(before, base64.b64decode(res["stderr"]))
        self.assertEqual((gate.HOME / ".git-credentials").read_bytes(), before)

    def test_the_record_not_the_folder_supplies_branch_and_fence(self):
        original = self.record
        for key in ("unattended", "own", "keys", "fence_all", "roots"):
            self.assertIn(key, original)
        self.assertEqual(self.runs("gh pr create -t a -b b")["words"][:5], ["pr", "create", "--draft", "--head", gate.BRANCH])
        gate.registry(gate.SCOPED)
        self.refuses("gh pr view 8 -R " + gate.SEALED, "confidential")
        self.refuses("GH_REPO=" + gate.SEALED + " gh issue list", "confidential")
        self.refuses("GH_REPO=" + gate.SEALED + " gh repo view", "confidential")
        self.record = {**original, "keys": ["sealed"], "fence_all": False}
        self.assertEqual(self.runs("gh issue list -R " + gate.SEALED)["env"]["GH_REPO"], gate.SEALED)

    def test_dead_broker_and_exit_status(self):
        self.assertEqual(self.bash("gh issue list -S seven").returncode, 7)
        (self.queue / "broker.alive").unlink()
        got = subprocess.run(["bash", "--norc", "-c", "gh issue list"], cwd=gate.REPOS / "r", env=self.env,
                             capture_output=True, text=True, timeout=10)
        self.assertEqual(got.returncode, 1)
        self.assertIn("refused", got.stderr)
        self.assertEqual([p.name for p in self.queue.iterdir()], [])

    def test_the_turn_never_reads_the_launchers_environment(self):
        real = gate.clean_env
        with mock.patch.object(gate, "clean_env", lambda **kw: real(QZ_LAUNCHER_ONLY="marker", **kw)):
            for text in ("gh issue list", "gh issue create -t a -b b"):
                self.assertNotIn("QZ_LAUNCHER_ONLY", self.runs(text)["env"], text)
        for text in ("gh issue list --json number --jq env", "gh api repos/o/r --jq '$ENV'",
                     "gh api -X GET repos/o/r/issues -f state=open -f per_page=5 --jq '$ENV'",
                     "gh api repos/o/r/issues -H 'Accept: a/b' -H 'X-GitHub-Api-Version: 2022-11-28' --jq env.HTTPS_PROXY"):
            self.assertEqual(self.refuses(text, "gh's environment").count("refused"), 1, text)
        self.runs("gh issue list --json number --jq .env")
        self.assertEqual(self.runs("gh version")["env"]["HOME"], str(gate.HOME))

    def test_a_stopped_write_says_it_may_have_run(self):
        self.gh_is("time.sleep(30)")
        with self.broker() as b:
            self.assertEqual((b.timeout, b.env()), (ghrelay.RUN_LIMIT, {ghrelay.RELAY: str(self.queue)}))
            b.timeout = 3
            p = self.popen("issue", "create", "-t", "a", "-b", "b")
            out, err = p.communicate(timeout=30)
        self.assertEqual((p.returncode, out, self.started()), (137, b"", 1))
        self.assertIn(b"it ran past 3 s; this call may have run", err)
        self.assertNotIn(b"refused", err)

    def test_a_reader_that_left_or_is_slow_keeps_the_status(self):
        self.gh_is("sys.stdout.write('o' * 400000); sys.stdout.flush(); sys.exit(7)")
        got = self.bash("gh issue create -t a -b b | true; echo ${PIPESTATUS[0]}")
        self.assertEqual((got.stdout, got.stderr, self.started()), ("7\n", "", 1))
        rd, wr = os.pipe()
        os.set_blocking(wr, False)
        with os.fdopen(rd, "rb") as reader, self.broker():
            p = subprocess.Popen(["gh", "issue", "list"], cwd=gate.REPOS / "r", env=self.env, stdin=subprocess.DEVNULL,
                                 stdout=wr, stderr=subprocess.PIPE)
            os.close(wr)
            self.until(lambda: list(self.queue.glob("*.res")) or p.poll() is not None)
            time.sleep(0.5)
            self.assertEqual(len(reader.read()), 400000)
            self.assertEqual((p.communicate(timeout=30)[1], p.returncode), (b"", 7))

    def test_output_a_full_disk_cuts_is_no_success(self):
        for code, want in ((0, 1), (7, 7)):
            self.gh_is("sys.stdout.write('o' * 400000); sys.stdout.flush(); sys.exit(%d)" % code)
            out = self.root / "out"
            got = self.bash("ulimit -f 100; gh run view 5 --log > '%s'" % out)
            self.assertEqual(got.returncode, want, got.stderr)
            self.assertLess(out.stat().st_size, 400000)
            self.assertRegex(got.stderr, r"^gh: its output was cut \(.+\); the call itself ended with %d\n$" % code)

    def test_output_over_the_bound_is_cut_and_says_so(self):
        self.gh_is("sys.stdout.write('o' * (17 << 20)); sys.stdout.flush(); time.sleep(30)")
        got = self.bash("gh run view 5 --log")
        self.assertEqual(len(got.stdout), 16 << 20)
        self.assertIn("its output passed 16 MB; this call may have run", got.stderr)
        self.assertNotIn("refused", got.stderr)

    def test_a_failed_heartbeat_is_tried_again(self):
        with self.broker() as b:
            alive = self.queue / "broker.alive"
            alive.unlink()
            alive.symlink_to(self.root / "nowhere")
            time.sleep(2.5)   # one beat at least meets the link
            alive.unlink()
            self.until(alive.exists)
            self.assertTrue(b.thread.is_alive())
            p = self.popen("issue", "list")
            self.assertEqual((p.communicate(timeout=30)[1], p.returncode), (b"", 0))
        shutil.rmtree(self.queue)
        self.queue.mkdir()
        (self.queue / "broker.alive").symlink_to(self.root / "nowhere")
        with self.assertRaises(OSError):
            self.broker().__enter__()

    def test_a_paused_or_killed_caller(self):
        gate.LOG.unlink(missing_ok=True)
        with self.broker() as b:
            held = [b.slots.acquire(blocking=False) for _ in range(3)]
            p = self.popen("issue", "create", "-t", "a", "-b", "b")
            self.until(lambda: list(self.queue.glob("*.req")))
            p.send_signal(signal.SIGSTOP)
            old = time.time() - 30
            os.utime(next(self.queue.glob("*.beat")), (old, old))
            for _ in held:
                b.slots.release()
            self.until(lambda: list(self.queue.glob("*.res")))
            p.send_signal(signal.SIGCONT)
            err = p.communicate(timeout=30)[1]
            self.assertEqual((p.returncode, self.started()), (1, 0))
            self.assertIn(b"refused by GitHub broker: its caller was paused before it started", err)
            self.gh_is("sys.stdout.write('o' * 100000); sys.stdout.flush(); time.sleep(30)")
            p = self.popen("run", "view", "5", "--log")
            self.until(self.started)
            p.kill()
            p.communicate(timeout=30)
            self.until(lambda: [x.name for x in self.queue.iterdir()] == ["broker.alive"])

    def test_an_offline_look_at_the_runs_own_pull_request_names_the_network(self):
        self.github(pulls={}, fails="error connecting to api.github.com")
        self.refuses("gh pr comment 8 -b x", "the GitHub broker could not connect")

    def test_a_waiting_request_whose_client_left_is_not_run(self):
        rid = "abcd0123abcd0123"
        with self.broker():
            beat = self.queue / (rid + ".beat")
            beat.write_bytes(b"")
            os.utime(beat, (time.time() - 30, time.time() - 30))
            request = self.queue / (rid + ".req")
            request.write_text(json.dumps(self.request(["issue", "create", "-t", "a", "-b", "b"])))
            end = time.monotonic() + 5
            while request.exists() and time.monotonic() < end:
                time.sleep(0.02)
            self.assertFalse(request.exists())
        self.assertFalse(gate.LOG.exists())


if __name__ == "__main__":
    unittest.main()

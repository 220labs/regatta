"""S15: the dormant folder relay and client-supplied files on a stand-in gh. No GitHub or model call."""
import base64
import contextlib
import io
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
from types import SimpleNamespace

MODULES = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(MODULES / "wharf/tests"), str(MODULES / "wharf-runs/bin"), str(MODULES / "wharf-runs/lib")]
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
            if getattr(self, "terminal", False):
                args = [str(self.queue), self.record if record is None else record, str(gate.GATE)]
                with subprocess.Popen([sys.executable, "-I", ghrelay.__file__, "serve", json.dumps(args), "null",
                                       json.dumps(ghrelay.host_env())],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
                    self.assertEqual(p.stdout.readline(), b"ready\n")
                    try:
                        yield p
                    finally:
                        p.stdin.close()
                        p.stdin = None
                        _, err = p.communicate(timeout=15)
                        self.assertEqual((p.returncode, err), (0, b""))
                return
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

    def test_help_is_remote_only_and_an_unreadable_registry_refuses_it(self):
        for words in (["help"], ["version"], ["help", "pr"]):
            rc, _, err = self.raw(self.request(words))
            self.assertEqual((rc, err), (0, b""))
            got = json.loads(gate.LOG.read_text().splitlines()[-1])
            self.assertEqual((got["seen"], Path(got["cwd"]).name), ([], "at"))
            self.assertEqual(got["env"]["PATH"].split(os.pathsep)[0], str(gate.GATE / "no-git"))
        gate.LOG.unlink()
        (gate.HOME / ".config/regatta/wharf/repos.json").write_text("{")
        self.assertIn(b"scope registry does not read", self.raw(self.request(["help"]))[2])
        self.assertFalse(gate.LOG.exists())

    def test_stage_keeps_ancestor_restrictions_and_the_turns_own_pair(self):
        import ghgate
        import run_context
        ancestor = dict(session=True, unattended="parent", folders=[str(gate.REPOS / "sealed")],
                        keys={str(gate.REPOS / "sealed"): "sealed"}, own=[[gate.SEALED, "parent"]],
                        own_unknown=True, fence_all=True, remote_only=False)
        tool = SimpleNamespace(gate_dir=lambda: str(gate.GATE), resolved_unattended=lambda *a: None,
                               _run_gh=lambda _: SimpleNamespace(git_cred_env=lambda _: []))
        with contextlib.ExitStack() as stack, mock.patch.dict(os.environ, gate.clean_env(), clear=True), \
                mock.patch.object(ghgate, "_tool_path", return_value=tool), \
                mock.patch.object(run_context, "chain", return_value=([(1, "start")], True)), \
                mock.patch.object(run_context, "_found", return_value=ancestor):
            box = SimpleNamespace(temp=str(self.root), _stack=stack)
            facts = {"key": "r", "own": ["o/r", gate.BRANCH]}
            _, (_, record, _) = ghgate.stage(box, gate.clean_env(), str(gate.REPOS / "r"), facts)
        self.assertEqual((record["unattended"], record["own_unknown"], record["fence_all"]), ("parent", True, True))
        self.assertEqual(record["own"], [facts["own"], ancestor["own"][0]])
        self.assertEqual(record["turn_own"], [facts["own"]])
        self.assertEqual(set(record["roots"]), {str(gate.REPOS / "r"), str(self.root)})

    def test_orca_launch_stamps_trusted_roots_and_unknown_own_before_exec(self):
        record = {**self.record, "own_unknown": True, "fence_all": True,
                  "roots": {str(gate.REPOS / "r"): "r", str(self.root): "scratch"}}
        forged = self.root / "forged-records"
        argv = [sys.executable, "-I", ghrelay.__file__, "launch", json.dumps(record), str(gate.GATE),
                sys.executable, "-I", "-c", "import os; print(os.getpid())"]
        got = subprocess.run(argv, env={**gate.clean_env(), "REGATTA_RUN_RECORDS": str(forged)},
                             capture_output=True, text=True, timeout=30)
        self.assertEqual((got.returncode, got.stderr), (0, ""))
        stamped = json.loads((gate.RECORDS / (got.stdout.strip() + ".json")).read_text())
        self.assertFalse(forged.exists())
        self.assertEqual(stamped["keys"], record["roots"])
        self.assertEqual(stamped["own"], record["own"])
        self.assertEqual((stamped["own_unknown"], stamped["fence_all"], stamped["remote_only"]), (True, True, True))

    def client(self):
        """The relay client's folder of a turn whose scratch is self.root, off a Mac under the fixture's home."""
        with mock.patch.dict(os.environ, {"HOME": str(gate.HOME)}):
            return ghrelay.client_home(self.root)

    def staged(self, env=None, folder=None, **kw):
        """(environment, broker arguments, Codex's shell flags) of a turn in FOLDER, its scratch self.root."""
        import ghgate
        tool = SimpleNamespace(gate_dir=lambda: str(gate.GATE), resolved_unattended=lambda *a: None,
                               _run_gh=lambda _: SimpleNamespace(git_cred_env=lambda _: []))
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        with mock.patch.dict(os.environ, gate.clean_env(), clear=True), mock.patch.object(ghgate, "_tool_path", return_value=tool):
            box = SimpleNamespace(temp=str(self.root), _stack=stack)
            env, args = ghgate.stage(box, env or gate.clean_env(), str(folder or gate.REPOS / "r"),
                                     {"key": "r", "own": ["o/r", gate.BRANCH]}, **kw)
            with mock.patch.dict(os.environ, {"HOME": str(gate.HOME)}):
                return env, args, ghgate.shell_args(env)

    def shell(self, flags):
        return json.loads(next(f for f in flags if f.startswith("shell_environment_policy.set=")).split("=", 1)[1].replace('"="', '":"'))

    def test_the_clis_own_path_holds_no_folder_the_turn_writes(self):
        """Codex starts the programs of its hooks, outside its sandbox, from its own PATH (S7's review, seen live)."""
        wt = gate.REPOS / "r"
        planted = [str(self.root / "bin"), str(wt / "bin"), "bin", ""]
        env, args, flags = self.staged({**gate.clean_env(), "PATH": os.pathsep.join([*planted, str(gate.BIN), os.environ["PATH"]])})
        entries = env["PATH"].split(os.pathsep)
        self.assertEqual(entries[0], str(gate.GATE))
        for top in (self.root, wt):
            self.assertFalse([p for p in entries if not os.path.isabs(p) or
                              (os.path.realpath(p) + "/").startswith(os.path.realpath(top) + "/")], entries)
        shell = self.shell(flags)
        client = self.client() + "/gate"
        self.assertEqual(shell["PATH"], client + os.pathsep + env["PATH"])
        self.assertEqual(shutil.which("gh", path=shell["PATH"]), client + "/gh")
        self.assertEqual(shell["ZDOTDIR"], str(gate.GATE / "no-git"))   # no startup file of the login's may put its gh first
        self.assertIn("allow_login_shell=false", flags)

    def test_the_client_stands_where_the_turn_cannot_write(self):
        """Codex runs an approved command outside its sandbox with the tool shell's PATH, whose first folder is the client's:
        no folder the turn writes may hold it, nor one the renderer's broker, outside the sandbox too, writes for the turn."""
        import ghgate
        import renderrelay
        cx = ghgate.common.load_source("client_codex", str(MODULES / "wharf-runs/bin/harness_adapters/codex.py"))
        repo, held = str(gate.REPOS / "r"), list(ghgate._HELD)
        self.addCleanup(ghgate._HELD.__setitem__, slice(None), held)
        tool = SimpleNamespace(gate_dir=lambda: str(gate.GATE))
        for platform in ("darwin", "linux"):
            scratch = self.root / ("codex-run-" + platform)
            scratch.mkdir()
            with contextlib.ExitStack() as stack, mock.patch.object(ghgate, "_tool_path", return_value=tool), \
                    mock.patch.object(sys, "platform", platform), mock.patch.dict(os.environ, {"HOME": str(gate.HOME)}):
                client = ghrelay.client_home(scratch)
                self.assertTrue(client.startswith(os.path.realpath(self.root if platform == "darwin" else gate.HOME) + "/"), client)
                def rows():
                    table = next(a for a in cx.fence_profile(repo, str(scratch), str(gate.HOME)) if "filesystem" in a).replace(" ", "")
                    return ['"%s"="%s"' % (k, v) in table for k, v in ((os.path.realpath(scratch), "write"), (client, "read"))]
                box = lambda tree=repo: SimpleNamespace(temp=str(scratch), _stack=stack, spec=SimpleNamespace(tree=tree))
                self.assertEqual(rows(), [True, False])
                for value in (client + "/gate/gh.py", scratch / "x/../../" / os.path.relpath(client, self.root) / "gate/git"):
                    with self.assertRaises(renderrelay.Refused):
                        renderrelay._dest(str(value), repo, [os.path.realpath(r) for r in renderrelay.turn_roots(repo, str(scratch))])
                with self.assertRaisesRegex(ValueError, "in the checkout"):
                    ghgate._client(box(os.path.dirname(client)), str(scratch))
                if platform == "linux":
                    with self.assertRaisesRegex(ValueError, "outside the home"):
                        ghgate._client(box(str(self.root)), str(scratch))
                late = box()
                with mock.patch.object(ghgate.shutil, "copy2", side_effect=OSError("disk")):   # one that fails stops no launch
                    ghgate.prepare(late)
                # half made, or made after the fence was drawn, it is no client: the turn goes offline, and says so
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    env, args = ghgate.stage(late, gate.clean_env(), repo, {})
                self.assertEqual((args, "REGATTA_GH_RELAY_DIR" in env, len(err.getvalue().splitlines())), (None, False, 1))
                shutil.rmtree(client)
                ghgate._HELD[:] = []
                ghgate.prepare(box(), detaches=False)
                self.assertEqual((rows(), ghgate._HELD), ([True, True], []))
                self.assertTrue(os.path.exists(client + "/gate/gh"))
                leftover = Path(client).with_name("codex-run-killed.gh")
                if platform == "linux":   # a killed run's goes with a later start
                    leftover.mkdir()
                    with mock.patch.object(cx.time, "time", return_value=cx.time.time() + cx.SCRATCH_STALE_S + 60):
                        os.utime(client, (cx.time.time(),) * 2)
                        self.assertIsNone(cx.scratch_parent(repo))
                self.assertFalse(leftover.exists())
            self.assertFalse(os.path.exists(client))

    def test_the_real_sandbox_reads_the_client_and_never_writes_it(self):
        """The rows the fence draws for it, the scratch in a temp root denied whole: a Linux run's place, and a Mac's fallback."""
        binary = shutil.which("codex")
        if not binary:
            self.skipTest("Codex is absent on this host")
        env, args, flags = self.staged()
        (self.root / "codex").mkdir()
        client, repo = self.client(), os.path.realpath(gate.REPOS / "r")
        table = {os.path.dirname(os.path.realpath(self.root)): "deny", os.path.realpath(self.root): "write", client: "read", repo: "read"}
        rows = ["-c", 'default_permissions="client"', "-c", 'permissions.client={extends=":workspace", filesystem={' +
                ", ".join(json.dumps(k) + "=" + json.dumps(v) for k, v in table.items()) + "}}"]
        run = lambda *words: subprocess.run(
            [binary, "sandbox", *rows, "--", *words], cwd=repo, capture_output=True, text=True, timeout=30,
            env={**self.shell(flags), "HOME": str(gate.HOME), "CODEX_HOME": str(self.root / "codex")})
        first = run("true")
        if first.returncode and any(w in first.stderr for w in ("Operation not permitted", "Permission denied")):
            self.skipTest("this outer sandbox refuses Codex's sandbox: " + first.stderr[:120])
        code = """C=$1; command -v gh; gh issue list >/dev/null && echo answered; touch "$2/ours" && echo ours
for w in "touch $C/gate/git" "cp /bin/ls $C/gate/gh" "chmod 777 $C" "mv $C $C-2" "mv $C/gate $C-gate" "ln -s /bin/ls $C/gate/python3"
do $w 2>/dev/null && echo "wrote: $w"; done; echo end"""
        with mock.patch.dict(os.environ, gate.clean_env(), clear=True), ghrelay.broker(*args):
            got = run("bash", "--norc", "-c", code, "-", client, str(self.root))
        self.assertEqual((got.returncode, got.stdout.splitlines()), (0, [client + "/gate/gh", "answered", "ours", "end"]), got.stderr)

    def test_a_record_names_no_folder_of_its_callers(self):
        """Orca's stands on the terminal's command line."""
        import ghgate
        over = dict(session=True, unattended=None, folders=["/srv/closed/work"], keys={"/srv/closed/work": "/srv/closed/work"},
                    own=[["o/closed", "b"]], own_unknown=False, fence_all=False, remote_only=False)
        tool = SimpleNamespace(resolved_unattended=lambda *a: None)
        with mock.patch.object(ghgate, "_tool_path", return_value=tool):
            got = ghgate._record({}, ["/r"], {"key": "r", "own": ["o/r", "b"]}, [over])
            named = ghgate._record({}, ["/r"], {"key": "r", "own": ["o/r", "b"]}, [{**over, "keys": {"/srv/closed/work": "closed"}}])
        self.assertNotIn("/srv/closed", json.dumps([got, named]))
        self.assertEqual((got["fence_all"], got["keys"], named["fence_all"], named["keys"]), (True, ["r"], False, ["r", "closed"]))

    def test_the_tool_shell_keeps_who_commits_and_what_our_tools_read(self):
        kept = {"GIT_AUTHOR_NAME": "a", "GIT_COMMITTER_EMAIL": "c", "REGATTA_CONFIG": "/c", "CLAUDE_REPOS_JSON": "/r",
                "REGATTA_HOME": "/h", "SESSIONPIPE_LAUNCHED_BY": "l", "DEVELOPER_DIR": "/d", "CODEX_HOME": "/x", "LC_ALL": "C"}
        _, _, flags = self.staged({**gate.clean_env(), **kept, "OTHER": "no"})
        shell = self.shell(flags)
        self.assertEqual({k: shell.get(k) for k in kept}, kept)
        self.assertNotIn("OTHER", shell)

    def test_the_broker_runs_no_gh_the_turn_could_write(self):
        """The turn may replace the staged client or plant a gh; a broker whose PATH names its folder passes it over."""
        ran = self.root / "planted-ran"
        for folder in (self.root / "gate", self.root / "bin", gate.REPOS / "r/planted-bin"):
            folder.mkdir(exist_ok=True)
            planted = folder / "gh"
            had = planted.read_bytes() if planted.exists() else None
            gate.script(planted, "#!/bin/sh\necho planted >> '%s'\n" % ran)
            self.addCleanup(planted.write_bytes, had) if had else self.addCleanup(shutil.rmtree, folder)
        roots = {str(gate.REPOS / "r"): "r", str(self.root): "r"}
        path = os.pathsep.join([str(self.root / "gate"), str(self.root / "bin"), str(gate.REPOS / "r/planted-bin"), "bin"])
        clean = gate.clean_env()
        with mock.patch.object(gate, "clean_env", lambda: {**clean, "PATH": path + os.pathsep + clean["PATH"]}):
            rc, _, err = self.raw(self.request(["issue", "list"]), {**self.record, "roots": roots})
        self.assertEqual((rc, err), (0, b""))
        self.assertFalse(ran.exists(), "a gh from a folder of the turn's ran outside its sandbox")
        self.assertEqual(json.loads(gate.LOG.read_text().splitlines()[-1])["words"], ["issue", "list"])

    def serve(self, args, render, worker):
        """What `ghrelay serve` in WORKER's environment prints and says, and one gh call while it runs."""
        with mock.patch.dict(os.environ, gate.clean_env(), clear=True):
            host = json.dumps(ghrelay.host_env())
        with subprocess.Popen([sys.executable, "-I", ghrelay.__file__, "serve", json.dumps(args), json.dumps(render), host],
                              env=worker, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            line = p.stdout.readline()
            got = subprocess.run(["gh", "issue", "list"], cwd=gate.REPOS / "r", env=self.env, stdin=subprocess.DEVNULL,
                                 capture_output=True, text=True, timeout=30)
            p.stdin.close()
            p.stdin = None
            _, err = p.communicate(timeout=30)
        return line, got, err.decode()

    def test_orcas_broker_takes_its_launchers_environment_and_outlives_the_renderer(self):
        args = [str(self.queue), self.record, str(gate.GATE)]
        planted = self.root / "bin"
        planted.mkdir()
        gate.script(planted / "gh", "#!/bin/sh\necho planted >&2\nexit 9\n")
        worker = {"HOME": str(gate.HOME), "PATH": str(planted) + ":/usr/bin:/bin", "HTTPS_PROXY": "http://worker.invalid"}
        for render in ([sys.executable, "-c", "raise SystemExit(3)"], [str(self.root / "no-such-program")]):
            line, got, err = self.serve(args, render, worker)
            self.assertEqual((line, got.returncode, got.stderr), (b"ready\n", 0, ""), err)
            self.assertIn("the render broker did not start", err)
        seen = self.root / "render-env"
        client = Path(self.client())
        for d in (*([] if sys.platform == "darwin" else (client.parents[1], client.parent)), client):
            d.mkdir(mode=0o700, exist_ok=True)   # the launcher's box gave it up with the scratch, and the terminal's supervisor knows the scratch alone
        ready = [sys.executable, "-c", "import os, sys; open(%r, 'w').write(os.environ['HTTPS_PROXY']); print('ready', flush=True); sys.stdin.read()" % str(seen)]
        line, got, err = self.serve(args, ready, worker)
        self.assertEqual((line, got.returncode, err, seen.read_text()), (b"ready\n", 0, "", "http://worker.invalid"))
        self.assertFalse(client.exists())
        line, got, err = self.serve([str(self.root / "no-queue"), self.record, str(gate.GATE)], ready, worker)
        self.assertEqual((line, got.returncode), (b"ready\n", 1))   # the renderer still serves
        self.assertIn("the GitHub broker did not start", err)

    def test_a_proxy_that_holds_a_login_stays_off_the_command_line(self):
        env = {"PATH": "/opt/node@22/bin:/bin", "HTTPS_PROXY": "http://u:p%sproxy.invalid" % "@", "HTTP_PROXY": "http://proxy.invalid", "MY_KEY": "k"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(ghrelay.host_env(), {"PATH": "/opt/node@22/bin:/bin", "HTTP_PROXY": "http://proxy.invalid"})

    def test_a_road_that_does_not_load_or_start_leaves_the_turn_offline(self):
        import ghgate
        env = {**gate.clean_env(), "REGATTA_GH_RELAY_DIR": "/stale"}
        for name in ("_relay", "_tool_path", "enter"):   # an older peer lacks a name
            with mock.patch.object(ghgate, name, side_effect=AttributeError("older")), contextlib.redirect_stderr(io.StringIO()) as err, \
                    mock.patch.dict(os.environ, {"HOME": str(gate.HOME)}):
                got, args = ghgate.stage(SimpleNamespace(temp=str(self.root)), env, str(gate.REPOS / "r"), {})
            self.assertEqual((args, got["GH_TOKEN"], "REGATTA_GH_RELAY_DIR" in got), (None, "gh-gate", False), name)
            self.assertEqual(len(err.getvalue().splitlines()), 1)
            self.assertFalse(os.path.exists(self.client()), name)
        with contextlib.ExitStack() as stack, mock.patch.object(ghrelay, "broker", side_effect=RuntimeError("no thread")), \
                mock.patch.object(ghgate, "stage", return_value=({**env, "PATH": "/x"}, ("q", {}, "g"))), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            got = ghgate.relay(SimpleNamespace(temp=str(self.root), _stack=stack), env, str(gate.REPOS / "r"), {})
        self.assertEqual((got["PATH"], "REGATTA_GH_RELAY_DIR" in got), (env["PATH"], False))
        self.assertIn("off for this turn", err.getvalue())

    def test_a_detached_turn_keeps_its_callers_fence(self):
        """`harness run --harness codex` hands its turn to a process that hangs from pid 1: the caller's records, read
        before that, still judge its gh and its hooks."""
        out, sealed = self.root / "detached.json", str(gate.REPOS / "sealed")
        code = """
import json, os, sys, time
from pathlib import Path
sys.path[:0] = %r
import common, ghgate, run_context
cx = common.load_source("detach_codex", %r)
run_context.folder = lambda env=None, reading=False: os.environ["REGATTA_RUN_RECORDS"]   # a read takes no override
run_context.stamp(os.getpid(), dict(unattended="parent", folder=%r, key="sealed", own=["o/sealed", "b"], session=True))
ghgate.prepare(None)   # the client needs a box; the records it keeps do not
def turn():
    os.setsid()
    while os.getppid() != 1 and time.time() < end:
        time.sleep(0.02)
    raw = ghgate._record({}, [%r], {"key": "r", "own": ["o/r", "b"]}, ghgate.above())
    ghgate.stamp(os.getpid(), %r, {"key": "r", "own": ["o/r", "b"]}, {}, above=ghgate.above())
    ghgate._HELD.clear()
    alone = ghgate._record({}, [%r], {"key": "r", "own": ["o/r", "b"]}, ghgate.above())
    Path(%r + ".part").write_text(json.dumps([os.getppid(), raw, alone, run_context.read()]))
    os.rename(%r + ".part", %r)
end = time.time() + 20
cx._detach(turn)
""" % ([str(MODULES / "wharf-runs/lib"), str(MODULES / "wharf-runs/bin"), str(MODULES / "regatta/hooks")],
       str(MODULES / "wharf-runs/bin/harness_adapters/codex.py"), sealed, *[str(gate.REPOS / "r")] * 3, *[str(out)] * 3)
        got = subprocess.run([sys.executable, "-c", code], env={**gate.clean_env(), "REGATTA_RUN_RECORDS": str(gate.RECORDS)},
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.until(out.exists)
        _, record, alone, read = json.loads(out.read_text())
        self.assertEqual(record["keys"], ["r", "sealed"])
        self.assertEqual(alone["keys"], ["r"], "the case detached nothing")
        for r in (record, read):
            self.assertEqual((r["unattended"], ["o/sealed", "b"] in r["own"]), ("parent", True))
        self.assertTrue(read["fence_all"])   # another repository above: every scope is fenced on the CLI's own record
        self.assertEqual(list(read["roots"]), [str(gate.REPOS / "r")])   # and the turn reads no more for it

    def test_orcas_worker_starts_fenced_whatever_its_record_lacks(self):
        def launched(record, wharf=gate.GATE):
            got = subprocess.run([sys.executable, "-I", ghrelay.__file__, "launch", json.dumps(record), str(wharf),
                                  sys.executable, "-I", "-c", "import os; print(os.getpid(), os.environ['KEPT'])"],
                                 env={**gate.clean_env(), "KEPT": "yes"}, capture_output=True, text=True, timeout=30)
            self.assertEqual((got.returncode, got.stdout.split()[1:]), (0, ["yes"]), got.stderr)
            return gate.RECORDS / (got.stdout.split()[0] + ".json"), got.stderr
        roots = {str(gate.REPOS / "r"): "r"}
        path, err = launched({**self.record, "roots": roots, "keys": ["r", "sealed"], "fence_all": False})
        self.assertEqual((json.loads(path.read_text())["fence_all"], json.loads(path.read_text())["keys"], err), (True, roots, ""))
        path, err = launched({**self.record, "roots": roots, "keys": ["r"], "fence_all": False})
        self.assertFalse(json.loads(path.read_text())["fence_all"])
        path, err = launched(self.record, self.root / "no-gate")
        self.assertFalse(path.exists())
        self.assertIn("no whole run record", err)
        self.assertEqual(len(err.splitlines()), 1)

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

    def codex_review(self, missing="", writing=False):
        env = {**gate.clean_env(), "REGATTA_CONFIG": str(gate.HOME / ".config/regatta"),
               "REGATTA_RUN_RECORDS": str(gate.RECORDS), "REGATTA_UNATTENDED": "vendor-build",
               "BUILD_RESULT": str(self.root / "result.json"), "BUILD_RESULT_TOOL": "/must-not-run",
               "BUILD_RESULT_WORKTREE": str(gate.REPOS / "r")}
        with mock.patch.dict(os.environ, env, clear=True):
            import vendorlib as v
            stub = self.root / "review-cli"
            gate.script(stub, "#!" + sys.executable + "\nimport json, os, subprocess, sys\nsys.stdin.read()\n"
                        "a = sys.argv[1:]; end = a.index('-')\n"
                        "assert a[end:] == ['-'], a\n"
                        "assert %r or any('.gh\"=\"read\"' in x.replace(' ', '') for x in a), a\n" % bool(missing) +
                        "sets = [x.split('=', 1)[1] for x in a[:end] if x.startswith('shell_environment_policy.set=')]\n"
                        "shell = {k: os.environ[k] for k in ('HOME', 'PATH') if k in os.environ}\n"
                        "shell.update(json.loads(sets[-1].replace('\\\"=', '\\\":')))\n"
                        "if shell.get('REGATTA_GH_RELAY_DIR'):\n"
                        "    subprocess.run(['bash', '--norc', '-c', 'gh issue list'], env=shell, check=True, capture_output=True)\n"
                        "keys = ('BUILD_RESULT', 'BUILD_RESULT_TOOL', 'BUILD_RESULT_WORKTREE', 'KEEL_CHROME', 'CHROME', 'REGATTA_RENDER_DIR', 'REGATTA_RENDER_WAIT')\n"
                        "if %r:\n" % writing +
                        "    assert all(shell.get(k) for k in keys), shell\n"
                        "    r = subprocess.run(['bash', '--norc', '-ec', 'python3 \"$BUILD_RESULT_TOOL\" done; \"$KEEL_CHROME\" --headless=new --screenshot=relay-shot.png relay-page.html'], env=shell, capture_output=True, text=True)\n"
                        "    assert r.returncode == 0, (r.stdout, r.stderr)\n"
                        "else:\n"
                        "    assert not any(k in shell for k in keys), shell\n"
                        "print(json.dumps({'type':'thread.started','thread_id':'review-thread'}))\n"
                        "print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'read answered'}}))\n"
                        "print(json.dumps({'type':'turn.completed','usage':{}}))\n")
            tool = SimpleNamespace(gate_dir=lambda: None if missing == "gate" else str(gate.GATE),
                                   resolved_unattended=lambda core, e: e.get("REGATTA_UNATTENDED"),
                                   _run_gh=lambda _: SimpleNamespace(git_cred_env=lambda _: []))
            wt = gate.REPOS / "r"
            facts = {"key": "r", "own": ["o/r", gate.BRANCH]}
            with mock.patch.object(v, "fence"), mock.patch.object(v, "codex_guards", return_value=None), \
                    mock.patch.object(v.codex, "scratch_parent", return_value=str(self.root)), \
                    mock.patch.object(v.codex, "fence_bounded", side_effect=lambda wt, scratch: [   # its real rows, drawn when it is
                        *v.codex.fence_profile(wt, scratch, str(gate.HOME)), "-c", 'shell_environment_policy.set={"CHECK_PASS_TTL"="0"}']), \
                    mock.patch.object(v.codex, "_bin", return_value=str(stub)), \
                    mock.patch.object(v.renderrelay, "broker_chrome", return_value=str(self.root / "chrome")), \
                    mock.patch.object(v.renderrelay, "walled", side_effect=lambda b, a, *x: [b, *a]), \
                    mock.patch.object(v.ghgate, "_tool_path", return_value=tool,
                                      side_effect=FileNotFoundError if missing == "lighthouse" else None), \
                    mock.patch.dict(v.agybuild.GH_START, {} if missing else {str(wt): facts}, clear=True):
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    got = v.turn("codex", wt, "read", model="stub", review=not writing)
        self.assertEqual(got["last_answer"], "read answered")
        return err.getvalue()

    def test_a_codex_review_turn_receives_the_broker(self):
        self.codex_review()
        self.assertEqual(json.loads(gate.LOG.read_text().splitlines()[-1])["words"], ["issue", "list"])

    def test_tool_shell_can_complete_and_render_but_review_gets_neither(self):
        wt = gate.REPOS / "r"
        gate.git(wt, "-c", "user.name=Fixture", "-c", "user.email=fixture", "commit", "-qm", "seed", "--allow-empty")
        page, shot = wt / "relay-page.html", wt / "relay-shot.png"
        page.write_text("<p>relay</p>")
        self.addCleanup(page.unlink)
        self.addCleanup(shot.unlink, missing_ok=True)
        gate.script(self.root / "chrome", "#!%s -I\nimport sys\nfrom pathlib import Path\n"
                    "Path(next(a.split('=',1)[1] for a in sys.argv if a.startswith('--screenshot='))).write_bytes(b'\\x89PNG\\r\\n\\x1a\\nrendered')\n" % sys.executable)
        self.codex_review(writing=True)
        self.assertEqual(json.loads((self.root / "result.json").read_text())["outcome"], "done")
        self.assertEqual(shot.read_bytes(), b"\x89PNG\r\n\x1a\nrendered")
        (self.root / "result.json").unlink()
        self.codex_review()
        self.assertFalse((self.root / "result.json").exists())

    def test_codex_without_gate_or_lighthouse_still_runs_offline(self):
        for missing in ("gate", "lighthouse"):
            diagnostic = self.codex_review(missing)
            self.assertEqual(len(diagnostic.splitlines()), 1, diagnostic)
            self.assertIn("off for this turn, which gets no gh", diagnostic)
            self.assertFalse(gate.LOG.exists())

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

    def test_git_helper_pairs_are_rebuilt_after_the_credential_filter(self):
        import ghgate
        config = self.root / "gitconfig"
        config.write_text('[credential "https://github.com"]\nhelper = !gh auth git-credential\n')
        parent = {**gate.clean_env(), "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1",
                  "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "credential.https://github.com.helper", "GIT_CONFIG_VALUE_0": "",
                  "GIT_CONFIG_KEY_1": "credential.https://github.com.helper", "GIT_CONFIG_VALUE_1": "!" + str(gate.GATE / "git-credential")}
        tool = SimpleNamespace(gate_dir=lambda: str(gate.GATE),
                               resolved_unattended=lambda core, e: "vendor-build",
                               _run_gh=lambda _: SimpleNamespace(git_cred_env=lambda _: []))
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        box = SimpleNamespace(temp=str(self.root), _stack=stack)
        facts = {"key": "r", "own": ["o/r", gate.BRANCH]}
        with mock.patch.dict(os.environ, parent, clear=True), mock.patch.object(ghgate, "_tool_path", return_value=tool):
            env, _ = ghgate.stage(box, gate.clean_env(), str(gate.REPOS / "r"), facts)
        self.assertGreater(int(env["GIT_CONFIG_COUNT"]), 0)
        got = subprocess.run(["git", "credential", "fill"], env=env, cwd=self.root,
                             input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, timeout=10)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("password=" + "the-host-login", got.stdout)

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

    def test_same_words_as_the_other_roads(self):
        notes = gate.REPOS / "r/notes"
        notes.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, notes, True)
        (notes / "b.md").write_text("the body")
        (notes / "i.json").write_text('{"title":"a"}')
        with (notes / "app.zip").open("wb") as f:
            f.truncate(17 << 20)
        for road in ("codex", "orca"):
            self.terminal = road == "orca"
            for text, passes, residue in gate.ROADS:
                with self.subTest(road=road, text=text):
                    got = self.bash(text)
                    if residue == "local":
                        self.assertIn("remote-only", got.stderr)
                    elif residue == gate.TAG:
                        self.assertIn(gate.TAG, got.stderr)
                    elif text == "gh release create v1 -n x notes/app.zip":
                        self.assertEqual(got.returncode, 1)
                        self.assertIn("stdin and files are over 16 MB", got.stderr)   # S7's recorded R17 cut
                    else:
                        self.assertEqual(got.returncode == 0, passes, (text, got.stderr))

    def test_inside_codex_sandbox(self):
        binary = shutil.which("codex")
        if not binary:
            self.skipTest("Codex is absent on this host")
        rows = {str(self.root): "write", str(gate.REPOS / "r"): "read", str(gate.HOME / ".config/gh"): "deny"}
        flags = ["-c", 'default_permissions="relay-proof"', "-c", 'permissions.relay-proof.extends=":read-only"',
                 "-c", 'permissions.relay-proof.network={enabled=false}', "-c", 'permissions.relay-proof.filesystem={' +
                 ",".join(json.dumps(k) + "=" + json.dumps(v) for k, v in rows.items()) + "}"]
        env = {**self.env, "CODEX_HOME": str(self.root / "codex")}
        (self.root / "codex").mkdir()   # Codex refuses a home that is not there
        probe = subprocess.run([binary, "sandbox", *flags, "--", "true"], cwd=gate.REPOS / "r", env=env,
                               capture_output=True, text=True, timeout=20)
        if probe.returncode and any(w in probe.stderr for w in ("Operation not permitted", "Permission denied")):
            self.skipTest("this outer sandbox refuses Codex's sandbox: " + probe.stderr[:120])
        self.assertEqual(probe.returncode, 0, probe.stderr)
        with self.broker():
            got = subprocess.run([binary, "sandbox", *flags, "--", "bash", "--norc", "-c", "gh issue list"],
                                 cwd=gate.REPOS / "r", env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr)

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

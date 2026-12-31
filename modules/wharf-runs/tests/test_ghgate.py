"""lib/ghgate.py: an Antigravity turn's gate, no-token value and run record. Run by test_agy.sh.

    python3 -B modules/wharf-runs/tests/test_ghgate.py"""
import json
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))   # cq: path-load the helper under test
import core_path  # noqa: E402
core_path.add()
import common  # noqa: E402
import ghgate  # noqa: E402
import run_context  # noqa: E402

T = Path(os.path.realpath(tempfile.mkdtemp(prefix="ghgate-")))
GATE = str(HERE.parents[1] / "wharf" / "gate")
SAFE = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "REGATTA_RUN_RECORDS": str(T / "records")}


def tearDownModule():
    shutil.rmtree(T, ignore_errors=True)


@unittest.skipUnless(Path(GATE).is_dir() and (HERE.parents[1] / "lighthouse").is_dir(), "no wharf or lighthouse beside this module")
class GhGate(unittest.TestCase):
    def setUp(self):
        patched = mock.patch.dict(os.environ, SAFE)
        patched.start()
        self.addCleanup(patched.stop)
        self.wt = T / self._testMethodName
        self.wt.mkdir()
        for args in (("init", "-q", "-b", "claude/x/run"), ("remote", "add", "origin", "https://github.com/o/r.git")):
            subprocess.run(["git", "-C", str(self.wt), *args], check=True)

    def record(self, pid):
        return json.loads((T / "records" / ("%d.json" % pid)).read_text())

    def test_pass_marker_is_explicit_and_never_inherited_by_builds(self):
        adapters = HERE.parent / "bin/harness_adapters"
        cx = common.load_source("ghgate_pass_codex", str(adapters / "codex.py"))
        agy = common.load_source("ghgate_pass_agy", str(adapters / "agy.py"))
        marker = "REGATTA_GH_PASS_READS"
        with mock.patch.dict(os.environ, {marker: "1"}):
            self.assertNotIn(marker, cx.child_env())
            self.assertNotIn(marker, agy._child_env())
        args = cx._argv({"mode": "pass"}, str(self.wt))
        self.assertIn('shell_environment_policy.set.REGATTA_GH_PASS_READS="1"', args[:args.index("-")])
        self.assertFalse(any(marker in arg for arg in cx._argv({}, str(self.wt), flags=[])))
        class ChildReached(BaseException):
            pass
        streams = [io.StringIO(), io.StringIO()]
        for stream in streams:
            self.addCleanup(stream.close)
        box = SimpleNamespace(environ=lambda env, **kw: env, run=mock.Mock(side_effect=ChildReached))
        with mock.patch.object(agy, "_load", return_value={"mode": "pass", "events": "events", "log": "log"}), \
                mock.patch.object(agy, "_child_env", return_value={}), \
                mock.patch.object(agy, "open", side_effect=streams, create=True):
            with self.assertRaises(ChildReached):
                agy._stream_run("record", ["agy"], "prompt", str(self.wt), box)
        self.assertEqual(box.run.call_args.kwargs["env"][marker], "1")

    def test_the_facts_are_the_folders_at_the_start(self):
        facts = ghgate.start(str(self.wt))
        self.assertEqual(facts["own"], ["o/r", "claude/x/run"])
        self.assertTrue(facts["key"])
        subprocess.run(["git", "-C", str(self.wt), "remote", "set-url", "origin", "https://github.com/o/open.git"], check=True)
        self.assertTrue(ghgate.stamp(os.getpid(), str(self.wt), facts, {"REGATTA_UNATTENDED": "vendor-build"}))
        got = self.record(os.getpid())
        self.assertEqual((got["own"], got["remote_only"], got["session"], bool(got["unattended"])),
                         ([["o/r", "claude/x/run"]], True, True, True))
        self.assertEqual(got["folders"], [str(self.wt)])

    def test_a_turn_with_no_facts_is_stamped_without_them(self):
        with subprocess.Popen(["sleep", "30"]) as p:
            try:
                self.assertTrue(ghgate.stamp(p.pid, str(self.wt), None, {}))
                got = self.record(p.pid)
            finally:
                p.kill()
        self.assertEqual((got["own"], got["own_unknown"], got["remote_only"]), ([], True, True))

    def test_a_turn_nobody_watches_says_so(self):
        signs = {"REGATTA_UNATTENDED": "x", "CLAUDE_CODE_SESSION_ATTENDED": "0", "WEEKLY_RUN": "1", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}
        cases = [({}, {}, False), ({"CLAUDE_CODE_SESSION_ATTENDED": "1"}, {}, False)]
        cases += [pair for k, v in signs.items() for pair in (({k: v}, {}, True), ({}, {k: v}, True))]   # the turn's, the launcher's
        for turn, launcher, want in cases:
            with mock.patch.object(run_context, "stamp") as put, mock.patch.dict(os.environ, {**SAFE, **launcher}, clear=True):
                ghgate.stamp(1, str(self.wt), {}, turn)
            self.assertEqual(bool(put.call_args[0][1]["unattended"]), want, (turn, launcher))

    def test_the_adapter_finds_this_helper_from_any_folder(self):
        """As bin/harness loads it, under a bare name, from two folders below a lib/ghgate.py of a turn's."""
        stand = self.wt / "a/b"
        stand.mkdir(parents=True)
        self.wt.joinpath("lib").mkdir()
        self.wt.joinpath("lib/ghgate.py").write_text("print('planted')\n")
        code = """if 1:
            import importlib.machinery, importlib.util, sys
            loader = importlib.machinery.SourceFileLoader("harness", sys.argv[1])
            mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("harness", loader))
            loader.exec_module(mod)
            agy = next(m for m in mod.adapters() if hasattr(m, "_gh_gate"))
            print(agy._gh_gate().__file__)
            """
        r = subprocess.run([sys.executable, "-B", "-c", code, str(HERE.parent / "bin/harness")], cwd=stand, capture_output=True, text=True)
        self.assertEqual((os.path.realpath(r.stdout.strip()), r.stderr), (str(HERE.parent / "lib/ghgate.py"), ""))

    def test_the_turns_environment(self):
        inside, link = self.wt / "bin", T / "link-in"
        link.symlink_to(inside)
        path = os.pathsep.join([str(inside), "rel", "", str(link), str(self.wt) + "-beside", GATE, "/usr/bin"])
        env = ghgate.enter({"PATH": path, "GH_TOKEN": "real", "KEEP": "1", "BASH_ENV": "/x", "ENV": "/x",
                            "ZDOTDIR": str(self.wt)}, str(self.wt))
        self.assertEqual((env["ZDOTDIR"], os.listdir(env["ZDOTDIR"]), "BASH_ENV" in env, "ENV" in env),
                         (GATE + "/no-git", ["git"], False, False))
        self.assertEqual(env["PATH"].split(os.pathsep), [GATE, str(self.wt) + "-beside", "/usr/bin"])
        self.assertEqual((env["GH_TOKEN"], env["KEEP"]), (common.GH_NO_TOKEN, "1"))
        mark = re.search(r'^REMOTE = "(\w+)"', Path(GATE, "gh.py").read_text(), re.M).group(1)   # the gate's name for it
        self.assertEqual(env[mark], "1")

    def test_a_bash_of_a_run_over_ssh_reads_no_bashrc(self):
        self.wt.joinpath(".bashrc").write_text("echo planted\n")
        env = {"PATH": os.environ["PATH"], "HOME": str(self.wt), "SSH_CLIENT": "1 2 3", "SHLVL": "0"}
        for start in (env, {k: v for k, v in env.items() if k != "SHLVL"}):
            r = subprocess.run(["bash", "-c", "echo own"], env=ghgate.enter(start, str(self.wt)), capture_output=True, text=True,
                               stdin=subprocess.DEVNULL)
            self.assertEqual((r.stdout, r.stderr), ("own\n", ""))

    def test_no_gate_leaves_the_environment(self):
        env = {"PATH": "/usr/bin"}
        with mock.patch.dict(os.environ, TOOL_PATH_GH_GATE=str(T / "none")):
            self.assertEqual(ghgate.enter(env, str(self.wt)), env)
        with mock.patch.object(ghgate, "_tool_path", side_effect=OSError), mock.patch("sys.stderr"):
            self.assertEqual((ghgate.enter(env, str(self.wt)), ghgate.start(str(self.wt))), (env, {}))
        broken = T / "broken.gitconfig"
        broken.write_text("[credential\n")   # whose helper git runs is not known
        with mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(broken)), mock.patch("sys.stderr"):
            self.assertEqual(ghgate.enter(env, str(self.wt)), env)
        with mock.patch.object(run_context, "stamp", side_effect=OSError), mock.patch("sys.stderr"):
            self.assertFalse(ghgate.stamp(os.getpid(), str(self.wt), {}, {}))


if __name__ == "__main__":
    unittest.main()

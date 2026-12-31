#!/usr/bin/env python3
"""A stopped vendor run's salvage pushes nothing from a worktree whose hooks or git config are not as the run recorded
them (salvage-vendor-trust): dispatch-rc's salvage_run over a scratch clone and a bare origin, loaded once (a start of
either module costs a second on a busy host), and the real `salvage` and `stop-lost` verbs where an exit is the case.
Run by test_queue.sh. No launchd or network: a scratch HOME and config dir. Every name is synthetic."""
import contextlib
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

DROP = ("CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "GIT_")
ROOT = Path(__file__).resolve().parents[3]
BIN = ROOT / "modules/wharf-runs/bin"
BRANCH = "claude/laptop/2026-12-24-salvage-trust"


class SalvageTrust(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        top = tempfile.TemporaryDirectory()
        cls.addClassCleanup(top.cleanup)
        cls.top = t = Path(top.name).resolve()
        (t / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        (t / "repos.json").write_text('{"repos": {}}\n')
        (t / "launchctl").write_text("#!/bin/sh\nexit 0\n")
        (t / "launchctl").chmod(0o755)
        cfg = t / "config"
        cfg.mkdir()
        (cfg / "home").write_text("%s\n" % ROOT)
        (cfg / "projects").write_text("%s\n" % t)
        env = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
        env.update(HOME=str(t), REGATTA_CONFIG=str(cfg), GIT_CONFIG_GLOBAL=str(t / "gitconfig"),
                   CLAUDE_REPOS_JSON=str(t / "repos.json"), ACCOUNTS_FILE=str(t / "no-accounts.json"),
                   DISPATCH_LAUNCHCTL=str(t / "launchctl"), DISPATCH_YABAI=str(t / "launchctl"),
                   DISPATCH_HOST="laptop", DISPATCH_RC_STOP_WAIT="0.5")
        p = patch.dict(os.environ, env, clear=True)   # before the load: both modules read HOME and the config dir then
        p.start()
        cls.addClassCleanup(p.stop)
        loader = importlib.machinery.SourceFileLoader("salvage_rc", str(BIN / "dispatch-rc"))
        cls.rc = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.rc)
        sys.path.insert(0, str(BIN))
        import vendorcheckpoint
        cls.cp = vendorcheckpoint

    def setUp(self):
        self.t = t = Path(tempfile.mkdtemp(dir=self.top))
        self.wt, self.origin, self.ran = t / "wt", t / "origin.git", t / "ran"
        self.git("init", "-q", "--bare", str(self.origin), cwd=t)
        self.git("init", "-q", str(self.wt), cwd=t)
        self.git("remote", "add", "origin", str(self.origin))
        self.git("checkout", "-q", "-b", BRANCH)
        (self.wt / "a.txt").write_text("unpushed work\n")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "unpushed work")
        self.sha = self.git("rev-parse", "HEAD")
        self.ref = "refs/wip/%s--salvage-0-%s" % (BRANCH, self.sha[:8])

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", "-C", str(cwd or self.wt), *args], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=30)
        self.assertEqual(r.returncode, 0, "git %s: %s" % (args, r.stderr))
        return r.stdout.strip()

    def trust(self, legacy=False):
        """The digest the run's launcher would have recorded now, by the reader that records it."""
        return self.cp.code_trust(self.wt, legacy=legacy)

    def script(self, name, then="exit 0"):
        """An executable that leaves its name in RAN, so a case reads what git ran."""
        p = self.t / name
        p.write_text("#!/bin/sh\necho %s >> '%s'\n%s\n" % (name, self.ran, then))
        p.chmod(0o755)
        return p

    def plant_pre_push(self):
        hook = self.wt / ".git" / "hooks" / "pre-push"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(self.script("pre-push").read_text())
        hook.chmod(0o755)

    def salvage(self, verb="", **rec):
        """Salvage a run recorded as REC: by VERB in a process of its own, else salvage_run here, exiting as the verb."""
        self.rec = self.t / "run.json"
        self.rec.write_text(json.dumps(dict({"repo": str(self.wt), "topic": "salvage-trust", "branch": BRANCH,
                                             "wt": str(self.wt), "session": "s-trust", "started": 10010}, **rec)))
        if verb:
            r = subprocess.run([sys.executable, str(BIN / "dispatch-rc"), verb, str(self.rec)], capture_output=True,
                               text=True, stdin=subprocess.DEVNULL, timeout=60)
            self.assertNotIn("Traceback", r.stderr)
            return r
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ref = self.rc.salvage_run(self.rc.load(str(self.rec)), path=str(self.rec))
        return types.SimpleNamespace(returncode=0 if ref else 3, stdout=out.getvalue(), stderr="")

    def saved(self):
        return self.git("for-each-ref", "--format=%(refname) %(objectname)", cwd=self.origin)

    def held(self, r, why, code=3):
        """Nothing pushed, nothing the worktree configures ran, and one line says why and where the commits are."""
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertEqual(self.saved(), "")
        self.assertFalse(self.ran.exists(), self.ran.exists() and self.ran.read_text())
        said = [x for x in r.stdout.splitlines() if "not salvaging" in x]
        self.assertEqual(len(said), 1, r.stdout)
        self.assertIn(why, said[0])
        self.assertIn("its commits stay in %s" % self.wt, said[0])
        self.assertNotIn("salvage_ref", json.loads(self.rec.read_text()))

    def test_planted_pre_push_never_runs(self):
        trust = self.trust()
        self.plant_pre_push()
        self.held(self.salvage("salvage", mode="vendor", checkpoint_trust=trust), "changed since the run's last check")

    def test_changed_config_row_never_runs(self):
        trust = self.trust()
        # receivepack is what a push to this origin runs; fsmonitor and the clean filter are what a careless check would
        self.git("config", "remote.origin.receivepack", "%s" % self.script("receivepack", 'exec git-receive-pack "$@"'))
        self.git("config", "core.fsmonitor", str(self.script("fsmonitor")))
        self.git("config", "filter.f.clean", str(self.script("clean", "cat")))
        (self.wt / ".gitattributes").write_text("* filter=f\n")
        self.held(self.salvage(mode="vendor", checkpoint_trust=trust), "changed since the run's last check")

    def test_unchanged_vendor_worktree_is_salvaged(self):
        for legacy in (False, True):   # a digest from before TRUST_V2 is judged by its own reading
            with self.subTest(legacy=legacy):
                r = self.salvage(mode="vendor", checkpoint_trust=self.trust(legacy))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.saved(), "%s %s" % (self.ref, self.sha))
                self.assertEqual(json.loads(self.rec.read_text())["salvage_ref"], self.ref)
                self.git("update-ref", "-d", self.ref, cwd=self.origin)

    def test_missing_trust_record_is_unreadable(self):
        self.plant_pre_push()
        for rec in ({}, {"checkpoint_trust": None}, {"checkpoint_trust": 7}):
            with self.subTest(rec=rec):
                self.held(self.salvage(mode="vendor", **rec), "recorded no git trust digest")

    def test_unreadable_git_dir_is_refused(self):
        trust = self.trust()
        with open(self.wt / ".git" / "config", "a") as f:
            f.write("[torn\n")
        self.held(self.salvage(mode="vendor", checkpoint_trust=trust), "do not read")

    def test_check_that_does_not_answer_is_refused(self):
        rec = {"mode": "vendor", "checkpoint_trust": self.trust()}
        with patch.object(self.rc, "HERE", str(self.t)):   # no judge there to start
            self.held(self.salvage(**rec), "check did not run")
        with patch.object(self.rc, "TRUST_WAIT", 0.01):   # sooner than any interpreter starts: a hooks tree too big to hash
            self.held(self.salvage(**rec), "check took over")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):   # the record gone by the time it is read again
            self.assertIsNone(self.rc.salvage_run(dict(rec, wt=str(self.wt), branch=BRANCH), path=str(self.t / "gone.json")))
        self.assertIn("check did not run", out.getvalue())
        self.assertEqual(self.saved(), "")

    def test_stuck_check_is_stopped_with_its_children(self):
        # the stand-in and its child both hold a lock, which only their end frees (a zombie holds none)
        (self.t / "vendorcheckpoint.py").write_text(
            "import fcntl, os, subprocess, sys, time\n"
            "f = open(%r, 'w')\nfcntl.flock(f, fcntl.LOCK_EX)\n"
            "subprocess.Popen(['sleep', '60'], pass_fds=[f.fileno()])\n"
            "open(%r, 'w').write(sys.argv[2])\nos.rename(%r, %r)\ntime.sleep(60)\n"
            % tuple(str(self.t / n) for n in ("lock", "started.new", "started.new", "started")))
        started = self.t / "started"

        class Judge(subprocess.Popen):
            def communicate(self, input=None, timeout=None):   # the wait runs out once the stand-in is up, not on a clock
                until = time.monotonic() + 50
                while not started.exists() and time.monotonic() < until:
                    time.sleep(0.05)
                raise subprocess.TimeoutExpired(self.args, timeout)

        with patch.object(self.rc, "HERE", str(self.t)), patch.object(self.rc.subprocess, "Popen", Judge):
            r = self.salvage(mode="vendor", checkpoint_trust="v2")
        self.held(r, "check took over")
        self.assertGreater(float(started.read_text()), self.rc.TRUST_WAIT)   # the child's own limit is the later one
        with open(self.t / "lock") as f:
            until = time.monotonic() + 20
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    self.assertLess(time.monotonic(), until, "the stuck check or its child outlived the refusal")
                    time.sleep(0.05)

    def test_check_whose_caller_died_ends_itself(self):
        # its stdin stays open and empty, as a check that never gets to answer
        with subprocess.Popen([sys.executable, "-B", str(BIN / "vendorcheckpoint.py"), "salvage", "0.2"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True) as p:
            try:
                self.assertEqual(p.wait(timeout=50), -signal.SIGALRM)
            finally:
                p.kill()

    def test_unsafe_mark_and_live_turn_are_refused(self):
        trust = self.trust()
        self.held(self.salvage(mode="vendor", checkpoint_trust=trust, checkpoint_unsafe=True), "marked its worktree unsafe")
        # this process stands in for a turn that outlived its launcher: it could still write the git dir
        self.held(self.salvage(mode="vendor", checkpoint_trust=trust, turn_pid=os.getpid()), "has not ended yet")

    def test_claude_run_is_salvaged_as_before(self):
        self.plant_pre_push()   # the hook does run on a push here: what the vendor cases prove absent is real
        for rec in ({"mode": "rc"}, {"mode": "headless"}, {}):
            with self.subTest(rec=rec):
                self.ran.unlink(missing_ok=True)
                r = self.salvage(**rec)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.saved(), "%s %s" % (self.ref, self.sha))
                self.assertEqual(self.ran.read_text(), "pre-push\n")
                self.git("update-ref", "-d", self.ref, cwd=self.origin)

    def test_lost_lease_end_still_finishes(self):
        trust = self.trust()
        self.plant_pre_push()
        self.held(self.salvage("stop-lost", mode="vendor", checkpoint_trust=trust), "changed since the run's last check",
                  code=0)
        rec = json.loads(self.rec.read_text())
        self.assertTrue(rec.get("ended") and rec.get("lease_lost"), rec)


if __name__ == "__main__":
    unittest.main()

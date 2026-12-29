#!/usr/bin/env python3
"""A predecessor's recorded tip this clone never fetched (landed.py's fetch_tips): its branch was rewritten, merged and
deleted, so no ref holds the commit a waiting entry recorded as `seen`, while origin still serves it by its sha. The
judge fetches it and decides on it; what origin does not give leaves the verdict `unknown`, as before. One origin, a
fresh clone of it per case, GitHub's pull requests by the LANDED_PRS stand-in. Run by test_after.sh. No launchd or network: a
scratch HOME and config dir. Every name is synthetic."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

DROP = ("CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "GIT_", "LANDED_")
BR = "claude/laptop/2026-12-26-pred"
OTHER = "claude/laptop/2026-12-26-other"
BUILT, MERGED, LATER = 1_700_000_000, 1_700_001_000, 1_700_002_000   # when the build, the merge and later work were made


class Seen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        top = tempfile.TemporaryDirectory()
        cls.addClassCleanup(top.cleanup)
        cls.t = t = Path(top.name).resolve()
        root = Path(__file__).resolve().parents[3]
        (t / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n[gc]\n\tauto = 0\n")
        (t / "launchctl").write_text("#!/bin/sh\nexit 0\n")
        (t / "launchctl").chmod(0o755)
        cfg = t / "home/config"
        (cfg / "wharf-runs").mkdir(parents=True)
        (t / "home/projects").mkdir()
        for key, text in (("home", root), ("projects", t / "home/projects"), ("wharf-runs/queue-repo", t / "queue.git")):
            (cfg / key).write_text("%s\n" % text)
        env = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
        env.update(HOME=str(t / "home"), REGATTA_CONFIG=str(cfg), GIT_CONFIG_GLOBAL=str(t / "gitconfig"),
                   ACCOUNTS_FILE=str(t / "no-accounts.json"), DISPATCH_HOST="laptop", DISPATCH_DEFAULT_ON="",
                   DISPATCH_LAUNCHCTL=str(t / "launchctl"), LANDED_PRS=str(t / "prs.json"))
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        cls.addClassCleanup(p.stop)
        loader = importlib.machinery.SourceFileLoader("landed_tips_queue", str(root / "modules/wharf-runs/bin/dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)
        cls.lm = cls.q.landed_mod()
        cls.wt, cls.origin = t / "builder", t / "origin.git"
        cls.fixture()

    @classmethod
    def git(cls, *args, at=BUILT):
        stamp = "@%d +0000" % at
        r = subprocess.run(["git", "-C", str(cls.wt), *args], capture_output=True, text=True,
                           env=dict(os.environ, GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp))
        if r.returncode:
            raise AssertionError("git %s: %s" % (args, r.stderr))
        return r.stdout.strip()

    @classmethod
    def commit(cls, name, text, at=BUILT, push=True):
        """A commit of file NAME in the builder's checkout, detached; PUSH gives origin the object, by a ref soon gone."""
        (cls.wt / name).write_text(text + "\n")
        cls.git("add", name)
        cls.git("commit", "-qm", "%s: %s" % (name, text), at=at)
        sha = cls.git("rev-parse", "HEAD")
        if push:
            cls.git("push", "-q", "origin", "%s:refs/heads/%s" % (sha, BR))
            cls.git("push", "-q", "origin", ":refs/heads/%s" % BR)
        return sha

    @classmethod
    def fixture(cls):
        """BR, built at SEEN, rewritten to HEAD by its landing, merged as main's own commits, its ref deleted."""
        subprocess.run(["git", "init", "-q", "--bare", str(cls.origin)], check=True)
        subprocess.run(["git", "-C", str(cls.origin), "config", "uploadpack.allowAnySHA1InWant", "true"], check=True)
        subprocess.run(["git", "clone", "-q", str(cls.origin), str(cls.wt)], check=True, stderr=subprocess.DEVNULL)
        (cls.wt / "f").write_text("base\n")
        cls.git("add", "f")
        cls.git("commit", "-qm", "base")
        cls.git("push", "-q", "origin", "main")
        cls.base = cls.git("rev-parse", "HEAD")
        cls.git("checkout", "-q", "--detach")
        cls.seen = cls.commit("work", "as built")
        cls.git("checkout", "-q", "--detach", cls.base)
        cls.head = cls.commit("work", "as landed")
        cls.git("push", "-q", "origin", "%s:refs/pull/7/head" % cls.head)
        cls.git("checkout", "-q", "main")
        cls.git("commit", "-q", "--allow-empty", "-m", "another landing")
        cls.git("cherry-pick", cls.head, at=MERGED)
        cls.git("push", "-q", "origin", "main")

    def setUp(self):
        self.lm.reset()
        self.git("checkout", "-q", "--detach", self.base)
        self.repo = self.t / self._testMethodName   # cloned by URL: it copies only what origin's refs hold
        subprocess.run(["git", "clone", "-q", self.origin.as_uri(), str(self.repo)], check=True)
        self.prs({BR: [{"number": 7, "state": "closed", "base": {"ref": "main"}, "head": {"ref": BR, "sha": self.head},
                        "merged_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(MERGED))}]})
        self.assertFalse(self.here(self.seen), "the clone starts without it")

    def prs(self, d):
        (self.t / "prs.json").write_text(json.dumps(d))

    def here(self, sha):
        return subprocess.run(["git", "-C", str(self.repo), "cat-file", "-e", sha + "^{commit}"],
                              stderr=subprocess.DEVNULL).returncode == 0

    def judge(self, seen=None, branch=BR, sights=(), answer=None, **kw):
        """(verdict, why) and the shas each fetch asked origin for; ANSWER stands in for those fetches' exit code."""
        kw = dict(dict(github="cached", recheck=3000, stamp="gh_sweep_checked"), **kw)
        real, asked = self.lm._git, []

        def git(repo, *args, **k):
            want = [x for x in args if self.lm.SHA_FULL.fullmatch(x)] if args[0] == "fetch" else []
            if want:
                asked.append(want)
                if answer is not None:
                    return subprocess.CompletedProcess(args, answer, "", "")
            return real(repo, *args, **k)
        with patch.object(self.lm, "_git", git):
            v, why, _ = self.lm.judge(str(self.repo), branch, sights, self.seen if seen is None else seen, **kw)
        return v, why, asked

    def held(self, got, asked, sha=None):
        """GOT is the hold a tip that is not here gives (or GitHub's own recheck, first in line), after fetches of ASKED."""
        self.assertEqual((got[0], got[2]), ("unknown", asked), got)
        self.assertTrue("is not here" in got[1] or got[1].startswith(self.lm.GH_DEFERRED), got)
        self.assertFalse(self.here(sha or self.seen))

    def test_git_runs_without_the_gh_gate_before_the_core_loads(self):
        ships = self.q.common.load_source("ships_env", str(Path(self.lm.__file__).with_name("shipqueue.py")))
        gate = self.t / "gate"
        gate.mkdir()
        self.addCleanup(gate.rmdir)
        (gate / "git-credential").write_text("")
        self.addCleanup((gate / "git-credential").unlink)
        kept = os.pathsep.join(("/usr/bin", "/opt/other/gate"))
        seen = []

        def run(cmd, **k):
            seen.append(k["env"])
            return subprocess.CompletedProcess(cmd, 0, "", "")
        for token, want in (("gh-gate", None), ("acct-a", "acct-a")):
            del seen[:]
            with patch.dict(os.environ, {"GH_TOKEN": token, "PATH": "%s:%s" % (gate, kept), "GIT_CONFIG_COUNT": "1"}), \
                    patch.object(subprocess, "run", run):
                self.lm._git(str(self.repo), "fetch", "origin")
                ships.git(str(self.repo), "fetch", "origin")
                ships._git_in(str(self.repo), "", "fetch", "origin", extra={"GIT_AUTHOR_NAME": "t"})
            self.assertEqual([(e.get("GH_TOKEN"), e["PATH"], e.get("GIT_CONFIG_COUNT")) for e in seen],
                             [(want, kept, None)] * 3)
            self.assertEqual(seen[2]["GIT_AUTHOR_NAME"], "t")

    # ---- origin serves it ----
    def test_a_merged_predecessors_unfetched_tip_is_fetched_and_proved(self):
        refs = lambda: subprocess.run(["git", "-C", str(self.repo), "for-each-ref"], capture_output=True, text=True).stdout  # noqa: E731
        before = refs()
        got = self.judge()
        self.assertEqual((got[0], got[2]), ("landed", [[self.seen]]), got)
        self.assertIn("PR #7 merged", got[1])
        self.assertEqual(refs(), before, "no ref made or moved")
        self.lm.reset()
        self.assertEqual(self.judge()[::2], ("landed", []), "the next pass reads it here")

    def test_the_queues_after_test_clears_the_entry(self):
        e = {"id": "put-1", "repo": str(self.repo), "branch": OTHER, "queued_at": int(time.time()),
             "after": [{"branch": BR, "seen": self.seen, "work": True, "fork": self.base}]}
        self.assertIsNone(self.q.after_holds("clone--other", e))

    def test_a_sighting_is_fetched_for_the_content_proof(self):
        self.prs({})
        same = self.commit("work", "as landed", at=BUILT + 5)   # another commit of what main holds
        got = self.judge(seen=same, sights=[{"sha": same, "fork": self.base}])
        self.assertEqual((got[0], got[2]), ("landed", [[same]]), got)
        self.assertIn("every file it changed", got[1])

    def test_a_fetched_tip_with_work_main_lacks_still_holds(self):
        self.git("checkout", "-q", "--detach", self.head)
        past = self.commit("more", "built on the landed head")
        self.git("checkout", "-q", "--detach", self.base)
        late = self.commit("late", "built after the merge", at=LATER)
        for sha in (past, late):
            self.lm.reset()
            v, why, asked = self.judge(seen=sha)
            self.assertTrue(self.here(sha))
            self.assertEqual((v, asked), ("gone", [[sha]]), why)

    # ---- it does not, or may not be asked ----
    def test_a_tip_origin_refuses_holds_and_waits_its_recheck(self):
        lost = self.commit("work", "never pushed", push=False)
        self.held(self.judge(seen=lost), [[lost]], lost)
        self.held(self.judge(seen=lost), [], lost)
        self.lm.reset()   # the next pass
        self.held(self.judge(seen=lost), [], lost)
        f = self.lm.proofs_file(str(self.repo))
        d = json.loads(f.read_text())
        d[BR]["tips_asked"][lost] -= 3000
        f.write_text(json.dumps(d))
        self.held(self.judge(seen=lost), [[lost]], lost)
        self.lm.reset()
        self.held(self.judge(seen=lost, github=True), [[lost]], lost)

    def test_a_probe_and_a_reader_that_fetches_nothing_ask_origin_for_no_tip(self):
        subprocess.run(["git", "-C", str(self.repo), "fetch", "-q", "origin", "refs/pull/7/head"], check=True)
        self.held(self.judge(fetch=False), [])
        self.lm.reset()
        self.held(self.judge(probe=True, github=True), [])

    def test_a_word_that_is_no_full_sha_is_never_fetched(self):
        for word in (self.seen[:12], "refs/pull/7/head", "--upload-pack=x", self.seen.upper()):
            self.lm.reset()
            self.held(self.judge(seen=word), [])

    def test_an_origin_that_hangs_is_asked_once_a_pass(self):
        self.held(self.judge(answer=124), [[self.seen]])
        self.assertEqual(self.judge(seen=self.head[::-1], branch=OTHER)[2], [], "another branch's tip, the same pass")

    def test_missing_tips_go_in_one_fetch_and_a_refused_one_spoils_no_other(self):
        self.git("checkout", "-q", "--detach", self.seen)
        second = self.commit("work", "built again")
        got = self.judge(sights=[{"sha": second, "fork": self.base}])
        self.assertEqual((got[0], got[2]), ("landed", [[second, self.seen]]), got)
        third = self.commit("work", "and again")
        lost = self.commit("work", "never pushed", push=False)
        self.lm.reset()
        got = self.judge(seen=lost, sights=[{"sha": third, "fork": self.base}])
        self.held(got, [[third, lost], [third], [lost]], lost)
        self.assertTrue(self.here(third))


if __name__ == "__main__":
    unittest.main()

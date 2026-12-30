#!/usr/bin/env python3
"""The commit a put or a wake found its branch at (queue-root-cause S16, R16), and a stop left it at (S17: its line, its
event, its park, its card): one resolver (branch_tip) outside the reducer, its answer frozen on the op and said as `tip`
by the move's line in the log and by its queue.jsonl event. Two hosts, each its own clone of one origin, over one queue home. Run by test_queue.sh. No launchd or network: a scratch HOME
and config dir per host, bare repos as origins. Every name is synthetic."""
import argparse
import ast
import collections
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from sweep_directory import SweepDirectory

A, B = "laptop", "buildbox"
DROP = ("CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "GIT_")
HELD = "commits origin lacks in its worktree here (abc)"
DIVERGED = "diverged work: local a, origin b; 1 local-only commit to reconcile"


class Tips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        top = SweepDirectory()
        cls.addClassCleanup(top.cleanup)
        cls.t = t = Path(top.name).resolve()
        root = Path(__file__).resolve().parents[3]
        cls.qb = str(root / "modules/wharf-runs/bin/dispatch-queue")
        (t / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        for name in ("launchctl", "systemctl"):
            (t / name).write_text("#!/bin/sh\nexit 0\n")
            (t / name).chmod(0o755)
        (t / "repos.json").write_text('{"repos": {}}\n')
        base = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
        base.update(GIT_CONFIG_GLOBAL=str(t / "gitconfig"), CLAUDE_REPOS_JSON=str(t / "repos.json"),
                    ACCOUNTS_FILE=str(t / "no-accounts.json"), DISPATCH_LAUNCHCTL=str(t / "launchctl"),
                    SYSTEMD_LAUNCHCTL_SYSTEMCTL=str(t / "systemctl"), DISPATCH_DEFAULT_ON="", DISPATCH_QUEUE_PUT_PAUSE="0",
                    BUILDERCOIN_PUBLISH="off")
        cls.env = {}
        for h in (A, B):
            cfg = t / h / "config"
            for d in ("wharf-runs", "lighthouse"):
                (cfg / d).mkdir(parents=True)
            (t / h / "projects").mkdir()
            for key, text in (("home", root), ("projects", t / h / "projects"), ("wharf-runs/queue-repo", t / "queue.git"),
                              ("wharf-runs/features", "%s: x\n%s: x" % (A, B)),
                              ("wharf-runs/hosts-sample", "off"), ("lighthouse/ff-sweep", "off")):
                (cfg / key).write_text("%s\n" % text)
            cls.env[h] = dict(base, HOME=str(t / h), REGATTA_CONFIG=str(cfg), DISPATCH_HOST=h)
        p = patch.dict(os.environ, cls.env[A], clear=True)
        p.start()
        cls.addClassCleanup(p.stop)
        loader = importlib.machinery.SourceFileLoader("tips_queue", cls.qb)
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)

    def git(self, wt, *args):
        r = subprocess.run(["git", "-C", str(wt)] + list(args), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "git %s: %s" % (args, r.stderr))
        return r.stdout.strip()

    def commit(self, wt, name):
        (Path(wt) / name).write_text(name + "\n")
        self.git(wt, "add", name)
        self.git(wt, "commit", "-qm", name)
        return self.git(wt, "rev-parse", "HEAD")

    def setUp(self):
        """One origin; each host's clone; laptop's worktree of the branch at W, which origin holds."""
        self.q._ORIGIN_SEEN.clear()
        self.q._LANDED.clear()
        self.q._FRESH.clear()
        self.q._DOWN.clear()
        self.name = "tide" + self._testMethodName[-24:].replace("_", "")
        self.br = "claude/laptop/2026-12-23-" + self.name
        t = self.t
        subprocess.run(["rm", "-rf", str(t / "queue.git")], check=True)
        subprocess.run(["git", "init", "-q", "--bare", str(t / "queue.git")], check=True)
        self.origin = t / (self.name + ".git")
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        self.repo, self.far = (t / h / "projects" / self.name for h in (A, B))
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        self.commit(self.repo, "base")
        self.git(self.repo, "remote", "add", "origin", str(self.origin))
        self.git(self.repo, "push", "-q", "origin", "main")
        self.wt = t / A / ("wt-" + self.name)
        self.git(self.repo, "worktree", "add", "-q", "-b", self.br, str(self.wt), "main")
        self.w = self.commit(self.wt, "w")
        self.git(self.wt, "push", "-q", "origin", self.br)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.far)], check=True)

    def ahead_on_origin(self, fetch=True):
        """Origin past W by buildbox's commit; laptop's tracking ref with it where FETCH. Its sha, X."""
        self.git(self.far, "checkout", "-q", self.br)
        x = self.commit(self.far, "x")
        self.git(self.far, "push", "-q", "origin", self.br)
        self.git(self.far, "checkout", "-q", "main")
        if fetch:
            self.git(self.repo, "fetch", "-q", "origin")
        return x

    def track(self, sha, at):
        """laptop's tracking ref moved to SHA, AT seconds from now by its reflog."""
        self.git(self.repo, "update-ref", "-d", "refs/remotes/origin/" + self.br)   # its reflog with it
        r = subprocess.run(["git", "-C", str(self.repo), "update-ref", "--create-reflog", "refs/remotes/origin/" + self.br, sha],
                           env=dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (time.time() + at)), check=False)
        self.assertEqual(r.returncode, 0)

    def tip(self, *a, **kw):
        """branch_tip on laptop's clone, failing on any git call that would ask the network."""
        real = self.q.git_in

        def git_in(wt, *args, **k):
            self.assertNotIn(args[0], ("ls-remote", "fetch", "push", "pull"))
            return real(wt, *args, **k)
        with patch.object(self.q, "git_in", git_in):
            return self.q.branch_tip(str(self.repo), self.br, *a, **kw)

    # ---- the resolver ----
    def test_a_checkout_behind_reads_origin(self):
        x = self.ahead_on_origin()
        self.assertEqual(self.tip(), x)
        self.assertEqual(self.tip(held="answers wait in its worktree here (pending-answers)"), x)
        self.assertEqual(self.tip(held=self.q.UNCOMMITTED_HERE), self.w, "no clean worktree: a proved holder says its own")

    def test_a_checkout_ahead_reads_its_own_and_the_far_run_origins(self):
        mine = self.commit(self.wt, "mine")
        self.assertEqual(self.tip(), mine)
        self.assertEqual(self.tip(here=False), self.w)
        self.assertEqual(self.tip(here=False, held=HELD), self.w)

    def test_diverged_is_unknown_with_no_proved_holder(self):
        self.ahead_on_origin()
        mine = self.commit(self.wt, "mine")
        self.assertIsNone(self.tip())
        self.assertEqual(self.tip(held=DIVERGED), mine)
        for unread in (self.q.UNREAD_PREFIX + ", so", HELD + "; " + self.q.UNREAD_MARK, "its worktree here could not be judged"):
            self.assertIsNone(self.tip(held=unread), unread)

    def test_a_head_no_worktree_holds_is_a_stray(self):
        self.commit(self.wt, "mine")
        mine = self.git(self.wt, "rev-parse", "HEAD")
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.assertEqual(self.tip(), self.w)
        self.assertEqual(self.tip(held=HELD), mine)
        self.git(self.repo, "update-ref", "-d", "refs/remotes/origin/" + self.br)
        self.assertIsNone(self.tip())

    def test_a_local_only_checkout_and_a_repo_with_no_origin(self):
        self.git(self.repo, "update-ref", "-d", "refs/remotes/origin/" + self.br)
        self.assertEqual(self.tip(), self.w)
        self.assertIsNone(self.tip(here=False))
        self.git(self.repo, "remote", "remove", "origin")
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.assertEqual(self.tip(), self.w)

    def test_an_origin_check_already_made_beats_the_tracking_ref(self):
        x = self.ahead_on_origin(fetch=False)
        self.assertEqual(self.tip(here=False), self.w)
        self.assertEqual(self.q.origin_tip(str(self.wt), self.br), x)
        self.assertEqual(self.tip(here=False), x)
        self.assertIsNone(self.tip(), "X's object is not here: no ancestry, no answer")
        self.git(self.repo, "fetch", "-q", "--refmap=", "origin", "refs/heads/" + self.br)
        self.assertEqual(self.tip(), x)
        self.q._ORIGIN_SEEN.clear()
        self.assertEqual(self.tip(here=False), self.w)
        self.q.landed_mod().remote_heads(str(self.repo))
        self.assertEqual(self.tip(here=False), x, "landed.py's snapshot of this pass")
        self.track(self.w, -900)
        self.assertEqual(self.tip(here=False), x, "whatever its age: nothing here is newer")

    def test_the_later_of_the_check_and_the_tracking_ref_is_the_word(self):
        x = self.ahead_on_origin()
        other = self.git(self.repo, "rev-parse", "main")
        for seen, track in ((self.w, x), (x, self.w), (x, other), ("", x)):   # on, a rollback, a rewrite, a first push
            for at, want in ((60, track), (-60, seen or None)):
                with self.subTest(seen=seen, track=track, at=at):
                    self.track(track, at)
                    self.q._ORIGIN_SEEN[str(self.repo), self.br] = (seen, time.time())
                    self.assertEqual(self.tip(here=False), want)

    def test_origin_that_said_no_branch_is_no_tracking_ref(self):
        self.git(self.origin, "update-ref", "-d", "refs/heads/" + self.br)
        self.assertEqual(self.q.origin_tip(str(self.repo), self.br), "")
        self.assertIsNone(self.tip(here=False))
        self.assertEqual(self.tip(), self.w)

    def test_at_tip_never_reads_a_park_and_never_raises(self):
        e = {"key": "k", "kind": "build", "repo": self.name, "branch": "claude/laptop/2026-12-23-none", "ran_on": A,
             "tip": "a" * 40, "park": {"tip": "b" * 40}}
        self.assertEqual(self.q.at_tip(e), {})
        self.assertEqual(self.q.at_tip(dict(e, kind="finish")), {self.q.AT_TIP: "a" * 40})
        self.assertEqual(self.q.at_tip(dict(e, kind="finish", ran_tip="b" * 40)), {self.q.AT_TIP: "b" * 40})
        self.assertEqual(self.q.at_tip(dict(e, kind="finish", tip="abc")), {})
        with patch.object(self.q, "branch_tip", side_effect=OSError("gone")):
            self.assertEqual(self.q.at_tip(e), {})
        mine, real = dict(e, branch=self.br), self.q.git_in
        self.assertEqual(self.q.at_tip(mine), {self.q.AT_TIP: self.w})
        for verb in ("worktree", "rev-parse"):   # a git that times out is no absent ref and no missing checkout
            with patch.object(self.q, "git_in", lambda wt, *a, _v=verb, **k: (124, "") if a[0] == _v else real(wt, *a, **k)):
                self.assertEqual(self.q.at_tip(mine), {}, verb)

    # ---- both outputs, through the verbs ----
    def cli(self, *args, host=A, rc=0, env=None):
        r = subprocess.run([sys.executable, self.qb, *args, "--cap", "3", "--launchctl", str(self.t / "launchctl"),
                            "--prefix", "org.example.claude", "--jobbin", str(Path(self.qb).parent / "dispatch")],
                           capture_output=True, text=True, env=dict(self.env[host], **(env or {})))
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r.stdout

    def put(self, *more, host=A, rc=0, env=None):
        repo = self.repo if host == A else self.far
        return self.cli("enqueue", "--repo", str(repo), "--branch", self.br, *more, host=host, rc=rc, env=env)

    def said(self, host=A, kinds=("enqueued",)):
        """The newest queue.jsonl event of KINDS on HOST."""
        p = next((self.t / host).rglob("queue.jsonl"))
        return [x for x in map(json.loads, p.read_text().splitlines()) if x["event"] in kinds
                and self.name in str(x.get("key"))][-1]

    def logged(self, *moves):
        """The moves log's lines of MOVES, oldest first, whichever host wrote them."""
        g = ["git", "--git-dir", str(self.t / "queue.git")]
        names = subprocess.run(g + ["ls-tree", "-r", "--name-only", self.q.REF, "log/"], capture_output=True, text=True).stdout
        out = []
        for n in names.splitlines():
            out += map(json.loads, subprocess.run(g + ["show", "%s:%s" % (self.q.REF, n)], capture_output=True,
                                                  text=True).stdout.splitlines())
        return [x for x in out if x["move"] in moves]

    def both(self, want, host=A, move="put", kinds=("enqueued",)):
        self.assertEqual(self.said(host, kinds).get("tip"), want)
        self.assertEqual(self.logged(move)[-1].get("tip"), want)

    def key(self):
        return self.q.key_of(str(self.repo), self.br)

    def store(self):
        self.q._FRESH.clear()
        return self.q.Fleet(str(self.t / "queue.git"))

    def clear(self):
        """The key empty again, whatever state its job was in."""
        eid = self.store().entries()[self.key()]["id"]
        self.assertEqual(self.store().do([{"op": "remove", "key": self.key(), "transferred": True, "migration": eid}], "clear"), ["removed"])

    def write(self, **fields):
        """The entry as a run or a park leaves it."""
        e = dict(self.store().entries()[self.key()], **fields)
        self.clear()
        put = {"op": "put", "key": self.key(), "entry": e}
        self.assertEqual(self.store().do([put], "seed")[0], "queued")
        self.store().do([{"op": "set", "key": self.key(), "fields": fields}], "seed")
        return self.store().entries()[self.key()]

    def test_a_put_from_a_behind_worktree_says_origins_tip(self):
        x = self.ahead_on_origin()
        for more in ((), ("--prefer", A), ("--prefer", B), ("--replace",), ("--person",), ("--refused", "cap")):
            with self.subTest(more):
                self.put(*more)
                self.both(x)
        self.assertNotIn("tip", self.store().entries()[self.key()], "an observation is no field of the entry")
        self.assertNotIn(self.w, [l.get("tip") for l in self.logged("put", "depart", "set", "word")])

    def test_the_put_reads_the_origin_check_it_made(self):
        x = self.ahead_on_origin(fetch=False)
        self.put("--prefer", A)
        self.both(x)

    def test_a_put_that_holds_the_work_says_its_own_commit(self):
        mine = self.commit(self.wt, "mine")
        self.put("--prefer", A)
        self.both(mine)
        self.assertEqual(self.store().entries()[self.key()]["host"], A)

    def test_two_hosts_say_the_same_tip(self):
        x = self.ahead_on_origin()
        self.git(self.far, "branch", "-f", self.br, self.w)   # a stray head on the host no run of it ever used
        self.put(host=B)
        self.both(x, host=B)

    def test_a_finish_says_the_head_it_was_given(self):
        self.ahead_on_origin()
        rights = json.dumps({"by": "handed", "rule": "B", "from": A})
        self.put("--kind", "finish", "--tip", self.w, "--finish", rights)
        self.both(self.w)

    def test_a_held_next_says_it_too(self):
        self.put()
        self.write(state="running", session="s1", running_on=A, claimed_by=A, by="s1", seen_at=self.q.now(), job_id="J1",
                   step=1, step_since=0, history=[], lease_n=1)
        mine = self.commit(self.wt, "mine")
        self.put("--by", "s1")
        self.both(mine, move="held")

    def test_a_put_the_queue_keeps_on_another_host_says_origins_tip(self):
        mine = self.commit(self.wt, "mine")   # laptop's own, unpushed: no run on buildbox starts from it
        job, t = dict(job_id="J1", step=1, step_since=0, history=[], lease_n=1), self.q.now()
        run = dict(job, session="s1", running_on=B, claimed_by=B, seen_at=t)
        for name, state, more, want in (
                ("a held pin", dict(host=B, pinned_why=HELD), ("--person",), self.w),
                ("a live run", dict(run, state="running"), ("--replace",), self.w),
                ("a cancelled job's run", dict(run, state="done", outcome="cancelled"), (), self.w),
                ("a hand-back park's run", dict(job, state="parked", park={"at": t, "cls": "handback", "code": "tip-held", "by": A,
                                                "wake": "tip-moved", "live_on": B, "live_at": t}), ("--person",), self.w),
                ("the session's own typed pin", dict(host=B, pin_kind="typed", by="s1"), ("--by", "s1"), self.w),
                ("a run live here", dict(run, state="running", running_on=A, claimed_by=A), ("--replace",), mine),
                ("a queued step held nowhere", {}, ("--person",), mine)):
            with self.subTest(name):
                self.put()
                self.write(**state)
                self.put(*more)
                e = self.store().entries()[self.key()]
                self.assertEqual((e.get("running_on") or e.get("host") or A) == B, want == self.w, e)
                self.assertEqual(self.said().get("tip"), want)
                self.assertEqual(self.logged("put", "held")[-1].get("tip"), want)
                self.clear()

    def test_a_put_the_home_did_not_take_says_its_tip_once_it_lands(self):
        self.put()
        self.write(host=B, pinned_why=HELD)
        self.commit(self.wt, "mine")
        home = self.t / "queue.git"
        home.rename(self.t / "away.git")
        self.put("--person")
        self.assertNotIn("tip", self.said(), "where the run stands is the home's to say")
        (self.t / "away.git").rename(home)
        self.cli("sweep")
        self.assertEqual(self.logged("put")[-1].get("tip"), self.w)

    def parked(self, host=A, **settle):
        """The entry a run on HOST leaves parked, through the real words: put, claim, start, settle."""
        q, k, t = self.q, self.key(), self.q.now()
        self.put()
        e = self.write(job_id="J1", step=1, step_since=0, history=[], lease_n=0)
        self.assertEqual(self.store().do([{"op": "claim", "key": k, "host": host, "at": t, "job": "j"}], "claim")[0], "claimed")
        self.store().do([{"op": "set", "key": k, "fields": {"state": "running", "session": "s1"}, "cond": {"id": e["id"]}}], "start")
        e = self.store().entries()[k]
        self.store().do([q.settle_op(k, e, {"id": e["id"]}, "failed", "job", "pr-held", "it failed", t, **settle)], "settle")
        e = self.store().entries()[k]
        self.assertEqual([e["state"], e.get("ran_on"), e["park"]["by"]], ["parked", None, host])
        return e

    def test_a_put_over_a_park_never_takes_the_parks_tip(self):
        x = self.ahead_on_origin()
        self.parked(B, proof={"tip": "b" * 40})
        self.put("--person")
        self.assertEqual(self.store().entries()[self.key()]["state"], "queued")
        self.both(x)

    def unpark(self, e):
        self.cli("unpark", "fleet:" + self.key(), "--job", e["job_id"], "--park-at", str(e["park"]["at"]), "--lease-n", str(e["lease_n"]))
        line = self.logged("word")[-1]
        self.assertEqual(line["op"], "unpark")
        return line.get("tip")

    def test_a_persons_unpark_where_the_run_was_reads_its_checkout(self):
        e = self.parked()
        self.assertEqual(self.unpark(e), self.git(self.wt, "rev-parse", "HEAD"))
        self.clear()
        e, mine = self.parked(), self.commit(self.wt, "mine")
        self.assertEqual(self.unpark(e), mine)

    def test_a_persons_unpark_away_from_the_run_reads_origin(self):
        self.commit(self.wt, "mine")
        self.assertEqual(self.unpark(self.parked(B)), self.w)

    def test_an_unclaimed_parks_sweeper_is_no_host_it_ran_on(self):
        e = self.parked(B)
        e = self.write(park=dict(e["park"], code="unclaimed", by=A))
        self.commit(self.wt, "mine")
        self.assertEqual(self.unpark(e), self.w)

    def test_a_parks_old_pin_proves_nothing(self):
        x = self.ahead_on_origin()
        e = self.write(**dict(self.parked(), host=A, pinned_why=self.q.UNCOMMITTED_HERE))
        self.assertEqual(self.q.at_tip(e), {self.q.AT_TIP: x})
        self.commit(self.wt, "mine")
        self.assertEqual(self.q.at_tip(dict(e, pinned_why=HELD)), {})
        self.assertNotEqual(self.q.at_tip(dict(e, pinned_why=HELD, state="queued")), {})

    def test_a_parked_builds_resume_where_it_ran_reads_its_checkout(self):
        self.parked()
        mine = self.commit(self.wt, "mine")
        self.put("--resume")
        self.both(mine, kinds=("resumed",))

    def wake(self, e, **more):
        """E's park given wake `ci`, and the sweep's op for it."""
        e = dict(e, park=dict(e["park"], wake="ci", **more))
        self.store().do([{"op": "set", "key": self.key(), "fields": {"park": e["park"]}}], "wake it")
        return e, self.q.wake_op(self.key(), e, "ci", "green", self.q.now(), verdict="green")

    def test_a_sweeps_wake_never_reads_a_stray_head_nor_the_park(self):
        x = self.ahead_on_origin()
        self.commit(self.wt, "stray")
        e, op = self.wake(self.parked(B), tip="b" * 40)
        self.assertEqual(op[self.q.AT_TIP], x)
        self.assertEqual(self.store().do([op], "wake")[0], "queued")
        self.assertEqual(self.logged("word")[-1].get("tip"), x)
        self.assertNotIn(self.q.AT_TIP, self.q.wake_op(self.key(), dict(e, branch="claude/laptop/2026-12-23-none"), "ci", "", 5))

    def test_an_outboxed_wakes_event_says_its_lines_tip(self):
        for word, more in (("parked-woke", {}), ("handback-woken", {"handback_woke": ["c", "ci"]})):
            with self.subTest(word):
                _, op = self.wake(self.parked())
                self.q.outbox_add(dict(op, **more))
                self.q.flush(self.store())
                self.both(op[self.q.AT_TIP], move="word", kinds=(word,))
                self.clear()

    def test_a_dead_entrys_reput_reads_origin(self):
        x = self.ahead_on_origin()
        self.put()
        e = self.store().entries()[self.key()]
        self.clear()
        qid, t = "fleet:" + self.key(), self.q.now()
        dead = {qid: {"id": e["id"], "at": t - self.q.REPUT_AFTER - 1, "entry": e}}
        self.q._jupdate(self.q.DEAD_FILE, lambda d: (d.clear(), d.update(dead)))
        s = self.store()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.q.reput_dead(s, s.entries()), [(qid, "queued")])
        self.both(x, kinds=("reput",))

    def test_every_resume_says_it(self):
        x = self.ahead_on_origin()
        resume = ("resumed",)
        self.put("--resume")   # no entry of the branch: the fallback's put
        self.both(x, kinds=resume)
        mine = self.commit(self.wt, "mine")   # and now diverged
        self.write(state="relayed", ran_on=B, relayed_at=self.q.now(), job_id="J1", step=1, history=[], lease_n=1)
        self.put("--resume")
        self.both(x, kinds=resume)
        self.git(self.wt, "reset", "-q", "--hard", x)
        mine = self.commit(self.wt, "mine2")
        self.write(state="relayed", ran_on=A, relayed_at=self.q.now(), job_id="J2", step=1, history=[], lease_n=1)
        self.put("--resume", "--on-here")
        self.both(mine, kinds=resume)

    def test_a_parked_finishs_resume_says_the_tip_it_wakes_at(self):
        rights = json.dumps({"by": "handed", "rule": "B", "from": A})
        self.put("--kind", "finish", "--tip", self.w, "--finish", rights)
        self.write(state="parked", job_id="J1", step=1, step_since=0, history=[], lease_n=1, ran_on=A,
                   park={"at": 5, "by": A, "cls": "person", "code": "ask", "reason": "r", "wake": "answer"})
        x = self.ahead_on_origin(fetch=False)
        self.put("--resume")
        self.both(x, kinds=("resumed",))

    def test_an_outboxed_put_replays_the_tip_it_froze(self):
        home = self.t / "queue.git"
        self.put()
        home.rename(self.t / "away.git")
        self.put("--replace")
        self.assertEqual(self.said()["tip"], self.w)
        (self.t / "away.git").rename(home)
        x = self.ahead_on_origin()
        self.assertNotEqual(x, self.w)
        self.cli("sweep")
        self.assertEqual(self.logged("put")[-1]["tip"], self.w)

    def test_every_op_that_puts_or_wakes_names_its_tip(self):
        """Each function that builds such an op, and how many: a new one asks at_tip (or put_tip) for it, then is counted
        here. migrate_local only moves an entry between two stores, which its own put said already."""
        built = collections.Counter()
        for f in ast.parse(Path(self.qb).read_text(encoding="utf-8")).body:
            if isinstance(f, ast.FunctionDef):
                asks = {x.id for x in ast.walk(f) if isinstance(x, ast.Name)} & {"at_tip", "put_tip"}
                for d in (x for x in ast.walk(f) if isinstance(x, ast.Dict)):
                    ops = [getattr(v, "value", None) for k, v in zip(d.keys, d.values) if getattr(k, "value", None) == "op"]
                    if ops and ops[0] in ("put", "resume", "unpark"):
                        built[f.name if asks or f.name == "cmd_requeue" else f.name + ": no tip"] += 1
        self.assertEqual(dict(built), {"wake_op": 1, "cmd_enqueue": 1, "cmd_resume": 2, "reput_dead": 1, "_sweep": 1,
                                       "cmd_requeue": 1, "drain_land": 1, "migrate_local: no tip": 3})

    def test_every_event_of_such_an_op_says_its_tip(self):
        said = collections.Counter()
        for c in ast.walk(ast.parse(Path(self.qb).read_text(encoding="utf-8"))):
            if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "event" and isinstance(c.args[0], ast.Constant):
                said[c.args[0].value, any(k.arg is None and "tip_said" in ast.dump(k.value) for k in c.keywords)] += 1
        for word, n in (("parked-woke", 2), ("handback-woken", 2), ("reput", 1), ("resumed", 1), ("enqueued", 2)):
            self.assertEqual((said[word, True], said[word, False]), (n, 0), word)

    # ---- a stop's commit (S17): its line, its event, its park, its card ----
    END = "e" * 40   # what a run's own record says it ended on: never where the branch stands here

    def run_of(self, **more):
        """A ledger job of the branch running on laptop (lease 1)."""
        t = self.q.now()
        return dict({"id": "I1", "key": self.key(), "kind": "build", "repo": str(self.repo), "branch": self.br, "topic": self.name,
                     "state": "running", "priority": "normal", "queued_at": t - 90, "put_at": t - 90, "from": A, "attempts": 0,
                     "session": "s1", "args": [], "env": {}, "needs": ["keep"], "job_id": "J1", "step": 1, "step_since": 0,
                     "history": [], "lease_n": 1, "claimed_by": A, "running_on": A, "claimed_at": t - 60, "started": t - 50}, **more)

    def finish_of(self, **more):
        return self.run_of(**dict({"kind": "finish", "tip": self.w, "finish": {"by": "handed", "rule": "B"}}, **more))

    def stop(self, e, op):
        """OP over E through the reducer: the entry after it, and its own line in the moves log."""
        entries, moves = {self.key(): copy.deepcopy(e)}, []
        res, _ = self.q.apply_changes(entries, [op], moves)
        self.assertTrue(res[0][0], res)
        return entries.get(self.key()), [m for m in moves if m.get("subject", m.get("key")) == self.key()][-1]

    def vendor(self, e, outcome, reason="boom", **more):
        rec = dict({"mode": "vendor", "outcome": outcome, "turns": 3, "session": "s1", "end_reason": reason, "tip": self.END,
                    "ended": self.q.now(), "model": "m", "effort": "high"}, **more)
        with patch.object(self.q, "coin_mod", side_effect=RuntimeError):
            return self.q.record_tip(self.q.vendor_end_op(self.key(), e, rec, str(self.repo), A, "fleet:" + self.key()), rec)

    def ended(self, e, **a):
        word = argparse.Namespace(**dict({"park": False, "why": "it ended"}, **a))
        return self.q.build_ended_op(self.key(), e, {"id": "I1"}, word, str(self.repo), A, "fleet:" + self.key(), self.q.now())

    def test_every_stop_says_the_commit_it_ended_at(self):
        """The run's own end or its proof first, else its branch; on the line, on a new park, never on a build's entry."""
        q, k, t = self.q, self.key(), self.q.now()
        w = self.commit(self.wt, "past")   # the worktree is past origin's W: where a branch fallback on this host stands
        run, fin = self.run_of(), self.finish_of()
        claimed = self.run_of(state="claimed", session="", started=None)
        spent = self.run_of(step=1, lease_n=9, history=[{"i": i, "n": i, "host": A, "outcome": "failed", "cls": "unknown", "code": "x",
                                                         "step": 1, "at": t, "end": t} for i in range(1, 9)])
        rem = self.run_of(remedy={"code": "merge", "main": "", "arm": {"args": [], "env": {}}})
        relayed = self.run_of(state="relayed", running_on=None, claimed_by=None, ran_on=A, relayed_at=t,
                              history=[{"n": 1, "host": A, "end": t, "tip": self.END}])
        cond = {"id": "I1"}
        rows = (
            ("built", run, self.ended(run, outcome="built", tip=self.END, tip_on_origin=True), "parked", self.END),
            ("unproved", run, self.ended(run, outcome="failed", cls="unknown", code="end-unproved"), "queued", w),
            ("vendor retry", run, self.vendor(run, "failed"), "queued", self.END),
            ("vendor pending", run, self.vendor(run, "pending", "PENDING CI"), "queued", self.END),
            ("vendor pending cap", run, self.vendor(dict(run, vendor_pending_retries=9), "pending", "PENDING CI"), "parked", self.END),
            ("vendor held", run, self.vendor(run, "held", "held: x"), "parked", self.END),
            ("vendor held, its tip unread", run, self.vendor(run, "held", "held: x", tip="abc1234"), "parked", w),
            ("remedied", rem, self.vendor(rem, "remedied", remedy="merge"), None, self.END),
            ("remedy held", rem, self.vendor(rem, "held", remedy="merge"), "parked", self.END),
            ("relayed", run, q.end_op(k, run, cond, closing=q.RELAYED), "relayed", w),
            ("relayed too long", relayed, dict({"op": "set", "key": k, "fields": {"state": "parked", "park": {"at": t}}},
                                               **q.stop_tip(relayed, q.last_end_tip(relayed))), "parked", self.END),
            ("budget", spent, q.settle_op(k, spent, cond, "failed", "unknown", "x", "no end"), "parked", w),
            ("refused before its start", claimed, q.settle_op(k, claimed, cond, "failed", "job", "refused for good", "no"), "parked", w),
            ("reservation", claimed, dict({"op": "expire-reservation", "key": k, "by": B, "at": t, "ttl": 1, "cond": cond},
                                          **q.stop_tip(claimed)), "queued", w),
            ("died, by its sweep", run, q.end_op(k, run, cond, outcome="died", why="gone"), "queued", w),
            ("died, retired elsewhere", dict(run, running_on=B, claimed_by=B),
             q.end_op(k, dict(run, running_on=B, claimed_by=B), cond, outcome="died"), "queued", self.w),
            ("a finish's tombstone", fin, q.end_op(k, fin, cond), None, w),
        )
        for name, e, op, state, want in rows:
            with self.subTest(name):
                after, line = self.stop(e, op)
                if state:
                    self.assertEqual(after["state"], state, after)
                self.assertEqual(line.get("tip"), want, line)
                self.assertEqual((after.get("park") or {}).get("tip"), want if after["state"] == "parked" else None, after)
                if state == "queued":
                    self.assertNotIn("tip", after)

    def test_an_unknown_end_is_absent_and_a_later_set_keeps_the_parks(self):
        q, k = self.q, self.key()
        gone = self.run_of(branch="claude/laptop/2026-12-23-none", park={"tip": "b" * 40})
        after, line = self.stop(gone, q.settle_op(k, gone, {"id": "I1"}, "failed", "job", "x", "it failed"))
        self.assertEqual((after["state"], "tip" in line, "tip" in after["park"]), ("parked", False, False))
        after, _ = self.stop(after, {"op": "set", "key": k, "fields": {"wake_carded": "1"}, q.AT_TIP: self.END})
        self.assertNotIn("tip", after["park"])   # a later op's commit is no word for a park it leaves alone
        e, _ = self.stop(self.run_of(), q.settle_op(k, self.run_of(), {"id": "I1"}, "failed", "job", "x", "it failed", tip=self.END))
        park = copy.deepcopy(e["park"])
        self.commit(self.wt, "later")
        after, line = self.stop(e, {"op": "set", "key": k, "fields": {"wake_carded": "1"}, "cond": {"id": "I1", "park": park}})
        self.assertEqual((after["park"], line.get("tip")), (park, None))
        op = q.settle_op(k, self.run_of(), {"id": "I1"}, "asked", "wait", "ask", "asks", park={
            "reason": "asks", "why": "asks", "cls": "person", "code": "ask", "wake": "answer"}, tip=self.END)
        asked, _ = self.stop(self.run_of(), op)
        self.assertEqual([asked["park"].get(f) for f in ("reason", "code", "wake", "tip")], ["asks", "ask", "answer", self.END])

    def test_a_declined_launch_keeps_its_ends_tip(self):
        q, k = self.q, self.key()
        run = self.run_of()
        e, _ = self.stop(run, self.ended(run, outcome="built", tip=self.w, tip_on_origin=True))
        e.setdefault("land_end_session", "s1")
        self.commit(self.wt, "later")
        op = q.launch_declined_op(k, e, "s1", "its review is held", "declined")
        after, line = self.stop(e, op)
        self.assertEqual((after["park"]["code"], after["park"].get("tip"), line.get("tip")), ("declined", self.w, self.w))
        # the home down: the entry still reads live, and the set replays after the settle it was written behind
        after, line = self.stop(e, q.launch_declined_op(k, run, "s1", "its review is held", "declined"))
        self.assertEqual((after["park"]["code"], after["park"].get("tip"), line.get("tip")), ("declined", self.w, self.w))

    def test_a_poison_park_says_its_own_last_attempts_tip(self):
        entry = {"state": "queued", "lease_n": 2, "history": [{"n": 1, "tip": "b" * 40}, {"n": 2, "tip": self.END}]}
        for n, want in ((2, self.END), (3, None)):
            e = dict(copy.deepcopy(entry), lease_n=n)
            self.q.queue_blame()._apply_park(e, 5, "the same failure", "job", "x", A)
            self.assertEqual((e["park"].get("tip"), e["park"]["poison"]), (want, True))

    def landing(self, **st):
        """autofinish.json of session s1's landing in the branch's worktree."""
        p = Path(self.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        p.mkdir(exist_ok=True)
        (p / "autofinish.json").write_text(json.dumps(dict({"session": "s1", "tip": self.w, "ended": "2026-12-23T00:00:00Z"}, **st)))

    def finished(self, *more, gate="G4", outcome="stopped", **entry):
        """A landing's end word through the verb: the entry, its moves log line and its event."""
        if self.key() in self.store().entries():
            self.clear()
        put = {"op": "put", "key": self.key(), "entry": self.finish_of(**entry)}
        self.assertEqual(self.store().do([put], "seed")[0], "queued")
        self.store().do([{"op": "set", "key": self.key(), "fields": self.finish_of(**entry)}], "seed")
        self.cli("finished", "fleet:" + self.key(), "--session", "s1", "--outcome", outcome, "--gate", gate, *more)
        return self.store().entries()[self.key()], self.logged("word", "settled", "parked")[-1], self.said(kinds=("finished",))

    def test_a_gate_stop_says_its_gate_and_the_head_it_ended_on(self):
        """Its end, not the tip it was given; a later session's record is no word for it; nothing ran: the given tip."""
        past = self.commit(self.wt, "review-fix")
        for name, st, want in (("its end", {"end_tip": self.END}, self.END), ("its push", {"pushed": self.END}, self.END),
                               ("another session's record", {"end_tip": self.END, "session": "s2"}, None),
                               ("a closed record that names no end", {}, None),   # HEAD may be a later writer's
                               ("a record still open", {"end_tip": self.END, "ended": None}, past)):
            with self.subTest(name):
                self.landing(**st)
                e, line, event = self.finished()
                self.assertEqual((e["state"], e["gate"], e["tip"]), ("parked", "G4", self.w))
                self.assertEqual([x.get("tip") for x in (e["park"], line, event)], [want] * 3)
                self.assertEqual((line.get("gate"), event["gate"]), ("G4", "G4"))
        self.landing()
        e, line, event = self.finished("--end-tip", self.w)   # it ended where it started: only its word says so
        self.assertEqual([x.get("tip") for x in (e["park"], line, event)], [self.w] * 3)
        self.landing(end_tip=self.END)
        e, line, event = self.finished(gate="refused", outcome="never-started")
        self.assertEqual((e["state"], line.get("tip"), event.get("tip"), line.get("gate")), ("queued", self.w, self.w, None))

    def test_a_finishs_later_words_keep_the_end_already_known(self):
        """Its result with no commit, its branch gone: its run's end, never its start. A proof by hand: the commit it judged."""
        q, k, fin, t = self.q, self.key(), self.finish_of(), self.q.now()
        tomb, _ = self.stop(fin, q.settle_op(k, fin, {"id": "I1"}, "ended", None, "ended", "x", t, {
            "state": "ended", "ran_on": A, "ended_at": t}, tip=self.END))
        result = {"op": "finish-result", "key": k, "job_id": "J1", "n": 1, "session": "s1", "outcome": "stopped", "gate": "G4",
                  "at": t, "cond": {"id": "I1"}}
        parked, line = self.stop(tomb, dict(result))
        self.assertEqual((parked["state"], parked["park"].get("tip"), line.get("tip")), ("parked", self.END, self.END))
        with patch.object(q, "queued_branch_deletable", return_value=True), \
                patch.object(q, "park_spent", return_value=(None, q.BRANCH_GONE_WHYS[0])), \
                patch.object(q, "_sweep_landed_judge", return_value=("unknown", "", None)):
            gone, line = self.stop(parked, q.landing_sweep_op(k, parked, t, A, fresh=True))
        self.assertEqual((gone["park"]["code"], gone["park"].get("tip"), line.get("tip")), ("branch-gone", self.END, self.END))
        self.assertEqual(q.last_end_tip(dict(gone, put_at=t + 5)), "")   # put again since: that end is not this put's
        with patch.object(q, "_sweep_landed_judge", return_value=("landed", "by hand", None)), \
                patch.object(q, "landed_commits", return_value={"sha": self.END}):
            self.assertEqual(q.landing_sweep_op(k, parked, t, A, fresh=True).get(q.AT_TIP), parked["tip"])

    def test_a_landing_that_ran_to_no_known_end_never_says_its_start_later(self):
        """Its branch gone, or no host for it after a host fault; one that never started, or put again, stands at its tip."""
        q, k, fin, t = self.q, self.key(), self.finish_of(), self.q.now()
        parked, line = self.stop(fin, dict(q.settle_op(k, fin, {"id": "I1"}, "stopped", "unfinished", "G4", "x", t, tip=""), park={}))
        self.assertEqual((parked["state"], parked["park"].get("tip"), line.get("tip")), ("parked", None, None))
        with patch.object(q, "queued_branch_deletable", return_value=True), \
                patch.object(q, "park_spent", return_value=(None, q.BRANCH_GONE_WHYS[0])), \
                patch.object(q, "_sweep_landed_judge", return_value=("unknown", "", None)):
            gone, line = self.stop(parked, q.landing_sweep_op(k, parked, t, A, fresh=True))
        self.assertEqual((gone["park"]["code"], gone["park"].get("tip"), line.get("tip")), ("branch-gone", None, None))
        for name, code, more, want in (("host fault", "workflow-scope", {}, {}),
                                       ("never started", "never-started", {}, {q.AT_TIP: self.w}),
                                       ("put again", "workflow-scope", {"put_at": t + 5}, {q.AT_TIP: self.w})):
            with self.subTest(name):
                after, _ = self.stop(fin, q.settle_op(k, fin, {"id": "I1"}, "failed", "host", code, "x", t, tip=""))
                self.assertEqual(q.stop_tip(dict(after, started=None, **more), ""), want)

    def test_a_run_cut_mid_rebase_ends_at_its_branchs_own_head(self):
        """git lists its worktree as detached; a landing's record there is still its own; with no worktree, the branch."""
        q, k, run, fin = self.q, self.key(), self.run_of(), self.finish_of()
        self.ahead_on_origin()
        (self.wt / "x").write_text("mine\n")
        self.git(self.wt, "add", "x")
        self.git(self.wt, "commit", "-qm", "own x")
        head = self.git(self.wt, "rev-parse", "HEAD")
        subprocess.run(["git", "-C", str(self.wt), "rebase", "-q", "origin/" + self.br], capture_output=True, check=False)
        self.assertIsNone(q.worktree_read(str(self.repo), self.br)[1])
        ends = lambda e: self.stop(e, q.end_op(k, e, {"id": "I1"}, outcome="died"))[1].get("tip")   # noqa: E731
        self.assertEqual((ends(run), ends(fin)), (head, head))
        self.landing(end_tip=self.END)
        self.assertEqual(q.ran_tip(fin, "s1"), self.END)
        self.landing()
        self.assertEqual(q.ran_tip(fin, "s1"), "")
        self.git(self.wt, "rebase", "--abort")
        self.git(self.wt, "reset", "-q", "--hard", self.w)
        ahead = self.commit(self.wt, "ahead")
        self.git(self.repo, "update-ref", "refs/remotes/origin/" + self.br, self.w)
        self.git(self.repo, "worktree", "remove", "--force", str(self.wt))
        self.assertEqual(ends(run), ahead)

    def test_a_landing_its_sweep_settles_says_its_records_end(self):
        """Its end word lost and another writer on the branch: its closed record's end, or none, never HEAD."""
        q, k, fin = self.q, self.key(), self.finish_of()
        later = self.commit(self.wt, "another writer")
        for st, want in (({"end_tip": self.END}, self.END), ({}, None), ({"ended": None}, later)):
            with self.subTest(st):
                self.landing(**st)
                op = q.relayed_end(k, fin, {"id": "I1", "session": "s1"}, None, str(self.repo), A, "fleet:" + k)
                self.assertEqual(self.stop(fin, op)[1].get("tip"), want)
        self.assertEqual(q.ran_tip(dict(fin, state="claimed", started=None), "s1"), later)   # its started word lost
        (Path(self.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude/autofinish.json").write_text('{"session":')
        self.assertEqual((q.finish_state(fin), q.ran_tip(fin, "s1")), (None, ""))   # torn: unknown, never "no record"
        with patch.object(q, "worktree_read", return_value=(124, None)):
            self.assertEqual((q.finish_state(fin), q.finish_main_proof(fin, A)), (None, None))

    def test_a_yard_that_readied_its_pull_request_says_only_a_head_it_read_back(self):
        self.landing()
        for outcome in ("stopped", "died"):
            e, line, event = self.finished("--head", self.w, outcome=outcome, gate="held")
            self.assertEqual([x.get("tip") for x in (e["park"], line, event)], [None] * 3)
        fin, st = self.finish_of(), {"session": "s1", "tip": self.w, "ready_head": self.w, "outcome": "died"}
        self.landing(ended=None)
        for more, want in (({}, None), ({"ready_heads": [self.w]}, self.w), ({"end_tip": self.END}, self.END),
                           ({"ready_head": None}, self.w)):
            with self.subTest(more):
                op = self.q.yard_ended_op(self.key(), fin, dict(st, **more), self.q.now())
                self.assertEqual(op.get(self.q.AT_TIP), want)

    def test_a_records_own_end_asks_git_nothing(self):
        run = self.run_of()
        with patch.object(self.q, "branch_tip", side_effect=AssertionError("asked")), patch.object(self.q, "event") as said:
            for op in (self.vendor(run, "failed"), self.vendor(run, "limit"), self.vendor(run, "pending", "PENDING CI"),
                       self.q.relayed_end(self.key(), run, {"id": "I1"}, self.q.RELAYED, str(self.repo), A, "q", tip=self.END)):
                self.assertEqual(op.get(self.q.AT_TIP), self.END)
        self.assertNotIn("tip-unread", [c.args[0] for c in said.call_args_list])

    def test_a_worktree_this_login_may_not_reach_stops_no_sweep(self):
        e = self.finish_of(state="ended", ran_on=A, running_on=None, claimed_by=None, outcome="stopped", gate="G4")
        with patch.object(self.q, "tree_git_dir", side_effect=PermissionError("shut")):
            self.assertIsNone(self.q.finish_state(e))
            self.assertEqual(self.q.legacy_finish_op(self.key(), e, self.q.now(), A)["fields"]["state"], "parked")

    def test_a_run_ends_where_its_own_checkout_stands(self):
        """Behind origin, dirty or not, and diverged: its own commit, on each road and with no held work named."""
        q, k, run = self.q, self.key(), self.run_of()
        self.ahead_on_origin()
        relay = lambda: q.relayed_end(k, run, {"id": "I1"}, q.RELAYED, str(self.repo), A, "fleet:" + k)   # noqa: E731
        died = lambda: q.end_op(k, run, {"id": "I1"}, outcome="died")   # noqa: E731
        for name, change in (("behind", lambda: None), ("dirty", lambda: (self.wt / "w").write_text("more\n")),
                             ("diverged", lambda: self.commit(self.wt, "own"))):
            change()
            head = self.git(self.wt, "rev-parse", "HEAD")
            for road in (relay, died):
                with self.subTest(name, road=road):
                    self.assertEqual(self.stop(run, road())[1].get("tip"), head)

    def test_a_tainted_end_reads_nothing_of_its_repo(self):
        """A turn that may have planted git config: its record names no commit, and no git runs there for one."""
        run = self.run_of(id="I-tainted")
        with patch.object(self.q, "branch_tip", side_effect=AssertionError("read")), \
                patch.object(self.q, "event") as said:
            op = self.vendor(run, "held", "held: x", tip=None, checkpoint_unsafe=True)
        self.assertNotIn(self.q.AT_TIP, op)
        self.put()   # one that relayed its question first, through its own end word
        self.write(**{f: v for f, v in self.run_of().items() if f not in ("id", "key", "repo")})
        rec = self.t / (self.name + ".json")
        rec.write_text(json.dumps({"mode": "vendor", "outcome": "held", "relay": {"relayed": True}, "session": "s1", "tip": None,
                                   "checkpoint_unsafe": True, "ended": self.q.now(), "repo": str(self.repo), "wt": str(self.wt), "branch": self.br,
                                   "model": "m", "effort": "high"}))
        self.cli("ended", "--repo", str(self.repo), "--branch", self.br, "--session", "s1", "--vendor-record", str(rec))
        self.assertEqual((self.store().entries()[self.key()]["state"], self.said(kinds=("ended",)).get("tip")), ("relayed", None))
        self.assertNotIn("tip-unread", [c.args[0] for c in said.call_args_list])

    def test_a_build_proved_landed_says_the_proofs_commit(self):
        self.put()
        self.write(**{f: v for f, v in self.run_of(state="claimed", session="").items() if f not in ("id", "key", "repo")})
        self.commit(self.wt, "later")
        a = argparse.Namespace(verb="landed", tip=self.w, why="landed", qid="fleet:" + self.key())
        with patch.object(self.q, "landed_mod") as mod:
            mod().judge.return_value = ("landed",)
            self.q.end_claim(a, self.store(), self.key(), {}, A)
        self.assertEqual(self.said(kinds=("finished",)).get("tip"), self.w)

    def test_a_finishs_old_tombstone_parks_with_its_gate_and_end(self):
        self.landing(end_tip=self.END)
        e = self.finish_of(state="ended", ran_on=A, running_on=None, claimed_by=None, outcome="stopped", gate="G4", end_why="a gate")
        after, line = self.stop(e, self.q.legacy_finish_op(self.key(), e, self.q.now(), A))
        self.assertEqual((after["state"], after["park"]["tip"], line.get("tip"), line.get("gate")), ("parked", self.END, self.END, "G4"))

    def test_a_landings_later_stops_say_the_pull_requests_head(self):
        q, k = self.q, self.key()
        e = self.finish_of(state="landing", pr=7, head=self.w, launched_at=q.now(), running_on=None, claimed_by=None)
        head = {"ref": self.br, "sha": self.END}
        shut, conflict = {"state": "closed", "head": head}, {"state": "open", "mergeable_state": "dirty", "head": head}
        for code, more, pr, want in (("pr-closed", {}, shut, self.END), ("pr-dirty", {"dirty_since": 1}, conflict, self.END),
                                     ("landing-timeout", {"launched_at": 1}, {}, self.w)):
            with self.subTest(code), patch.object(q, "landing_pr", return_value=(200, pr)), \
                    patch.object(q.common, "repo_slug", return_value="o/r"):
                at = dict(e, **more)
                op = q.landing_sweep_op(k, at, q.now(), A, fresh=True)
                after, line = self.stop(at, op)
                self.assertEqual((op["op"], after["park"]["code"], after["park"].get("tip"), line.get("tip")), ("unland", code, want, want))

    def test_a_parks_card_event_says_the_parks_tip(self):
        e = self.parked()
        self.q.park_card(self.store(), self.key(), e, A, "it failed", e["park"]["at"], code="pr-held")
        card = self.said(kinds=("card",))
        self.assertEqual((card["card"], card.get("tip"), e["park"]["tip"]), ("queue-parked", self.w, self.w))

    def test_an_ended_word_says_its_lines_tip(self):
        self.put()
        self.write(**{f: v for f, v in self.run_of().items() if f not in ("id", "key", "repo")})
        self.cli("ended", "--repo", str(self.repo), "--branch", self.br,
                 "--session", "s1", "--outcome", "failed", "--cls", "job", "--code", "x", "--why", "no")
        e = self.store().entries()[self.key()]
        self.assertEqual([e["state"], e["park"]["tip"], self.said(kinds=("ended",)).get("tip"),
                          self.logged("word", "settled", "parked")[-1].get("tip")], ["parked"] + [self.w] * 3)

    def test_a_stop_replayed_from_the_outbox_keeps_its_first_tip(self):
        q, k = self.q, self.key()
        self.put()
        e = self.write(**{f: v for f, v in self.run_of().items() if f not in ("id", "key", "repo")})
        q.outbox_add(q.settle_op(k, e, {"id": e["id"]}, "failed", "job", "x", "it failed"))
        self.commit(self.wt, "later")
        q.flush(self.store())
        self.assertEqual(self.store().entries()[k]["park"].get("tip"), self.w)

    def test_a_retirements_stop_says_the_tip_read_before_its_write(self):
        q, k = self.q, self.key()
        e, record = self.run_of(running_on=B, claimed_by=B), {"at": self.q.now(), "why": "gone", "retired": True}
        with patch.object(q, "stop_tip", side_effect=AssertionError("asked inside the reducer")):
            ops, _ = q.retirement_ops({k: e}, B, record, {"I1": self.END})
            self.assertEqual([o.get(q.AT_TIP) for o in ops], [self.END])
            self.assertNotIn(q.AT_TIP, q.retirement_ops({k: e}, B, record, {})[0][0])

    def test_every_word_of_an_end_says_its_tip(self):
        said = collections.Counter()
        for c in ast.walk(ast.parse(Path(self.qb).read_text(encoding="utf-8"))):
            if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "event" and isinstance(c.args[0], ast.Constant):
                said[c.args[0].value, any(k.arg is None and "tip_said" in ast.dump(k.value) for k in c.keywords)] += 1
        self.assertEqual([(said[w, True], said[w, False]) for w in ("ended", "finished")], [(3, 0), (2, 0)])


if __name__ == "__main__":
    unittest.main()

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

    def missing_process(self, finish=False):
        """An old claim whose process has just disappeared. The record still has no end."""
        self.put()
        self.clock = self.q.now()
        run = (self.finish_of if finish else self.run_of)(session=self.name, job="j", claimed_at=self.clock - 14400,
                                                           started=self.clock - 14390, seen_at=self.clock - 600)
        e = self.write(**{f: v for f, v in run.items() if f not in ("id", "key", "repo")})
        self.record = self.q.logdir() / "run-seed-runs" / (self.name + ".json")
        self.record.parent.mkdir(parents=True, exist_ok=True)
        self.addCleanup(self.record.unlink)
        self.record.write_text(json.dumps(dict(session=self.name, repo=str(self.repo), branch=self.br,
                                               queue="fleet:" + self.key(), started=e["started"], pid=99999999)))
        self.spec = self.t / (self.name + ".spec")
        self.spec.write_text(json.dumps(dict(tip=self.w, origin_has_tip=True,
                                             finish=dict(by="yolo", rule="M", origin_has_tip=True, hold=False, merge=False))))
        return e

    def sweep_missing(self, age, up=False):
        job = self.t / "launchctl"
        original = job.read_text()
        if up:
            job.write_text("#!/bin/sh\n[ \"$1\" = print ] && [ \"${2##*/}\" = j ] && printf '\\tstate = running\\n'\n")
        try:
            self.cli("sweep", env={"DISPATCH_QUEUE_NOW": str(self.clock + age)})
        finally:
            job.write_text(original)
        return self.store().entries()[self.key()]

    def settle_missing(self, *more):
        return self.cli("ended", "--repo", str(self.repo), "--branch", self.br, "--session", self.name,
                        "--job-id", "J1", "--lease-n", "1", "--outcome", "built", "--finish-spec", str(self.spec), *more)

    def assert_landing(self):
        e = self.store().entries()[self.key()]
        self.assertEqual((e["state"], e["kind"], e["tip"], e["step"]), ("queued", "finish", self.w, 1))
        self.assertEqual([(a["session"], a["n"], a["outcome"]) for a in e["history"]], [(self.name, 1, "built")])
        self.assertFalse(e.get("not_before") or e.get("refused_until") or e.get("gone_since"))

    def test_launcher_still_settling_after_process_exit(self):
        self.missing_process()
        for age in (0, self.q.SETTLE_GRACE + 1):
            e = self.sweep_missing(age, up=True)
            self.assertEqual((e["state"], e["history"]), ("running", []))
        self.assertIn("settled: finish-queued", self.settle_missing())
        self.assert_landing()
        landed = self.store().entries()[self.key()]
        self.settle_missing()
        self.assertEqual(self.store().entries()[self.key()], landed)

    def test_sweep_first_then_same_lease_settles(self):
        run = self.missing_process()
        for age in (0, self.q.SETTLE_GRACE - 1):
            self.assertEqual(self.sweep_missing(age)["state"], "running")
        dead = self.sweep_missing(self.q.SETTLE_GRACE)
        self.assertEqual((dead["state"], dead["history"][-1]["outcome"]), ("queued", "died"))
        self.assertTrue(dead.get("not_before") or dead.get("refused_until"))
        # The launcher's actual decision precedes writing the finish spec. Its own swept
        # attempt isn't a queued next step, but a different session or lease still waits.
        loader = importlib.machinery.SourceFileLoader("tips_af", str(Path(self.qb).with_name("autofinish")))
        af = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(af)
        qid = "fleet:" + self.key()
        with patch.dict(os.environ, AUTOFINISH_DISPATCH_QUEUE=self.qb, DISPATCH_QUEUE_JOB=qid + " J1",
                        DISPATCH_QUEUE_LEASE=qid + " 1"):
            def held(sid):
                return af._scheduled_step(self.repo, self.br, session=sid, state_file=self.record)
            self.assertIsNone(held(self.name))
            self.assertEqual(held("other")[0], "queued")
            with patch.dict(os.environ, DISPATCH_QUEUE_LEASE=qid + " 2"):
                self.assertEqual(held(self.name)[0], "queued")
            with patch.object(self.q._holds_reader().Holds, "read",
                              return_value=([dict(dead, qid=qid, next={"id": "later"})], [], None)):
                self.assertEqual(held(self.name)[0], "queued")
            with patch.object(self.q._holds_reader().Holds, "read",
                              return_value=([dict(dead, qid=qid), dict(dead, qid="other:" + self.key())], [], None)):
                self.assertEqual(held(self.name)[0], "queued")
        # A settle constructed before the sweep must also survive a lost compare-and-swap.
        op = self.q.build_ended_op(self.key(), run, {"session": self.name}, argparse.Namespace(
            outcome="built", finish_spec=str(self.spec)), str(self.repo), A, "fleet:" + self.key(), self.clock)
        for bad, reason in ((dict(op, proof={}), "no proof"), (dict(op, n=0), "moved"),
                            (dict(op, host=B), "moved"), (dict(op, job_id="wrong"), "moved"),
                            (dict(op, cond=dict(op["cond"], session="wrong")), "moved")):
            before = copy.deepcopy(dead)
            self.assertEqual(self.q.apply_op({self.key(): dead}, bad), (False, reason))
            self.assertEqual(dead, before)
        # A re-put can keep the very same job, lease and history. Even an op made
        # against its new id cannot claim the previous entry's death.
        replaced = dict(dead, id="replacement")
        fresh = dict(op, cond=dict(op["cond"], id=replaced["id"]))
        self.assertEqual(self.q.apply_op({self.key(): replaced}, fresh), (False, "moved"))
        legacy = dict(dead["history"][-1], why=self.q.SWEEP_DIED)
        legacy.pop("swept_id")
        replaced.update(history=[legacy], put_at=legacy["end"], args=["--note", "new work"])
        before = copy.deepcopy(replaced)
        self.assertIs(self.q.swept_build(replaced, self.name, A, "J1", 1), replaced)
        self.assertEqual(self.q.apply_op({self.key(): replaced}, fresh), (False, "moved"))
        self.assertEqual(replaced, before)
        after, _ = self.stop(dead, op)
        self.assertEqual((after["kind"], [a["outcome"] for a in after["history"]]), ("finish", ["built"]))
        retry = self.q.selected_claim(self.key(), dead, B, self.clock + 86400, "retry", self.clock)
        spent = self.q.spent_op(self.key(), dead, "closed unmerged", self.clock, "queued")
        self.assertIn("settled: finish-queued", self.settle_missing())
        self.assert_landing()
        self.assertEqual(self.store().do([spent], "proof selected before correction"), ["moved"])
        self.assertEqual(self.store().do([retry], "claim selected before correction"), ["kind changed"])
        self.assert_landing()
        landing = self.store().entries()[self.key()]
        claim = self.q.selected_claim(self.key(), landing, B, self.clock + 86400, "landing", self.clock)
        self.assertEqual(self.store().do([claim], "claim selected after correction"), ["claimed"])

    def settle_round(self, entries, lines, op, at, result="queued", eligible=(A, B)):
        q, store, moves = self.q, self.store(), []
        with patch.object(q, "cached_ref_moves", return_value=lines), patch.object(q, "now", return_value=at), \
                patch.object(q, "fleet_hosts", return_value=[A, B]), patch.object(q, "eligible_for_entry", return_value=eligible):
            rb = q._round_blame_open(store, "base", entries, [op])
            try:
                results, _, _ = q.fleet_changes(entries, [op], {}, moves=moves)
            finally:
                q._ROUND_BLAME[0] = None
            self.assertEqual(results, [(True, result)])
            lines.extend(q.move_lines(moves, "settle", store.name, {}, {}, entries)[0])
        return rb["state"]

    def fail_round(self, entries, lines, key, at, result="queued", history=(), host=A):
        with patch.object(self.q, "now", return_value=at):
            e = entries[key] = self.run_of(key=key, id=key, job_id=key, history=list(history), lease_n=len(history)+1,
                                          running_on=host, claimed_by=host)
        op = self.q.settle_op(key, e, {"session": e["session"]}, "failed", "host", "failed", "failed", at)
        self.settle_round(entries, lines, op, at, result)

    def test_automatic_release_keeps_the_original_swept_build_eligible(self):
        q, k, t = self.q, self.key(), self.q.now()
        prior = [dict(i=i, n=i, host=A, step=1, kind="build:claude", cls="host", outcome="failed",
                      code="failed", end=t-10) for i in (1, 2)]
        e = self.run_of(history=prior, lease_n=3, host=A)
        entries, lines = {k: e}, []
        built = q.settle_op(k, e, {"session": e["session"]}, "built", at=t+3,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        self.settle_round(entries, lines, q.end_op(k, e, q.claim_condition(e), "died", q.SWEEP_DIED, at=t),
                          t, "parked", (A,))
        manual = dict(e, state="queued")
        manual.pop("park")
        self.assertEqual(q.apply_op({k: manual}, built), (False, "moved"))
        self.fail_round(entries, lines, "other", t+1)
        self.fail_round(entries, lines, "third", t+2)
        self.assertEqual(e["state"], "queued")
        for changed in (dict(park_gen=e["park_gen"] + 1), dict(put_at=t), dict(lease_n=4), dict(id="replacement")):
            self.assertEqual(q.apply_op({k: dict(e, **changed)}, built), (False, "moved"))
        self.settle_round(entries, lines, built, t+3)
        self.assertEqual((e["kind"], e["history"][-1]["outcome"]), ("finish", "built"))

    def test_later_success_parks_the_swept_attempt_until_its_proof_arrives(self):
        q, k, t = self.q, self.key(), self.q.now()
        prior = [dict(i=i, n=i, host=B, step=1, kind="build:claude", cls="host", outcome="died",
                      code="died", end=t-10) for i in (1, 2)]
        e = self.run_of(history=prior, lease_n=3)
        eligible = (A, B, "third")
        entries, lines = {k: e}, [dict(move="word", word="settle", key="earlier", job_id="earlier", lease=1,
                                       at=t-2, entry_kind="build", holder=B, arm="claude", outcome="built")]
        def built(key, entry, at):
            return q.settle_op(key, entry, {"session": entry["session"]}, "built", at=at,
                               proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        proof = built(k, e, t+2)
        self.settle_round(entries, lines, q.end_op(k, e, q.claim_condition(e), "died", q.SWEEP_DIED, at=t),
                          t, eligible=eligible)
        other = entries["other"] = self.run_of(key="other", id="other", job_id="other")
        self.settle_round(entries, lines, built("other", other, t+1), t+1, eligible=eligible)
        self.assertEqual((e["state"], e["park"]["cls"], lines[-1]["word"]), ("parked", "job", "poison-park"))
        for change in (dict(park_gen=e["park_gen"]+1), dict(park=dict(e["park"], reason="changed")),
                       dict(lease_n=4), dict(put_at=t+1), dict(id="replacement")):
            self.assertEqual(q.apply_op({k: dict(e, **change)}, proof), (False, "moved"))
        state = self.settle_round(entries, lines, proof, t+2, eligible=eligible)
        self.assertEqual((e["kind"], e["history"][-1]["outcome"]), ("finish", "built"))
        self.assertNotIn(k, state["job_parks"])
        self.assertNotIn("poison-park", [m.get("word") for m in q.queue_blame().coalesce_moves(lines)])
        self.assertEqual(state, q.queue_blame().fold_moves(lines, entries, lim=q.queue_limits()))

    def test_sweep_correction_takes_only_its_own_evidence_park(self):
        q, k, t = self.q, self.key(), self.q.now()
        for eligible, failed, cls in (((A,), (A, A), "host"), ((A, B), (B,), "job")):
            with self.subTest(cls=cls):
                prior = [dict(i=i, n=i, host=h, step=1, kind="build:claude", cls="host", outcome="failed",
                              code="failed", end=t-10) for i, h in enumerate(failed, 1)]
                e = self.run_of(history=prior, lease_n=len(prior) + 1, host=A if cls == "host" else "")
                entries, lines = {k: e}, []
                built = q.settle_op(k, e, {"session": e["session"]}, "built", at=t+1,
                                    proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
                self.settle_round(entries, lines, q.end_op(k, e, q.claim_condition(e), "died", q.SWEEP_DIED, at=t),
                                  t, "parked", eligible)
                self.assertEqual((e["park"]["cls"], e["park"]["poison"]), (cls, True))
                for changed in (dict(park_gen=e["park_gen"] + 1), dict(park=dict(e["park"], reason="later")),
                                dict(lease_n=e["lease_n"] + 1), dict(id="replacement")):
                    self.assertEqual(q.apply_op({k: dict(e, **changed)}, built), (False, "moved"))
                self.settle_round(entries, lines, built, t+1, eligible=eligible)
                self.assertEqual((e["state"], e["kind"], e["history"][-1]["outcome"]), ("queued", "finish", "built"))
                self.assertNotIn("park", e)

    def build_raise(self, k, e):
        q, store = self.q, self.store()
        args = argparse.Namespace(branch=self.br, priority="high", dry_run=False, actor="machine")
        with patch.object(q, "raise_lacks", return_value=[]), patch.object(q, "raise_refusal", return_value=None), \
                patch.object(store, "do", return_value=["moved"]) as send, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(q.raise_build(args, store, k, e, k, str(self.repo)), 0)
        return send.call_args[0][0][0]

    def test_stale_build_operations_cannot_change_a_corrected_finish(self):
        q, k, t = self.q, self.key(), self.q.now()
        run = self.run_of()
        entries, lines = {k: run}, []
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+1,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
        raise_op = self.build_raise(k, entries[k])
        with patch.object(q, "queued_branch_deletable", return_value=True), \
                patch.object(q, "park_spent", return_value=("gone", q.BRANCH_GONE_WHYS[0])):
            gone = q.landing_sweep_op(k, entries[k], t, A)
        self.assertEqual(gone["op"], "branch-gone")
        self.assertEqual(q.apply_op({k: dict(entries[k], tip=self.w)}, gone), (False, "moved"))
        store = self.store()
        args = argparse.Namespace(qid="fleet:" + k, target=B, why="", dry_run=False)
        with patch.object(q, "caller_unattended", return_value=False), patch.object(q, "fleet_hosts", return_value=[B]), \
                patch.object(q, "entry_by_qid", return_value=(store, k, entries[k])), patch.object(q, "eligibility", return_value=None), \
                patch.object(store, "do", return_value=["moved"]) as send, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(q.cmd_repin(args, args), 3)
        repin = send.call_args[0][0][0]
        self.assertEqual(repin["fields"]["host"], B)
        for pending in (gone, repin):
            self.assertTrue(q.apply_op(copy.deepcopy(entries), pending)[0])
        self.settle_round(entries, lines, built, t+1)
        before = copy.deepcopy(entries)
        for pending in (raise_op, gone, repin):
            self.assertEqual(q.apply_op(entries, pending), (False, "moved"))
        self.assertEqual(entries, before)
        self.assertEqual(entries[k]["kind"], "finish")
        self.assertFalse(q.finish_bad(entries[k]))

    def test_vendor_correction_keeps_the_lease_arm_after_fallback(self):
        q, k, t = self.q, self.key(), self.q.now()
        arm = "gpt-big:3:2099-01-01:0"
        run = self.run_of(args=["--harness", "codex"], needs=["keep", "codex"], env={"DISPATCH_ARM": arm})
        entries, lines = {k: run}, []
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+2,
                            proof=dict(tip=self.w, tip_on_origin=True))
        direct, prior = copy.deepcopy(entries), []
        expected = self.settle_round(direct, prior, built, t+2, "parked")
        self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
        coin = argparse.Namespace(builder_row=lambda: False, need_of=lambda word: "codex", fallback_word=lambda *args: None)
        with patch.object(q, "sweep_line", return_value=""), patch.object(q, "sweep_seat", return_value="owner"), \
                patch.object(q, "builder_repo_hosts", return_value=[]), patch.object(q, "coin_mod", return_value=coin):
            fallback = q.vendor_no_row_op(k, entries[k], t+1)
        self.settle_round(entries, lines, fallback, t+1, "set")
        self.assertEqual(q.entry_provider(entries[k]), "claude")
        state = self.settle_round(entries, lines, built, t+2, "parked")
        e = entries[k]
        self.assertEqual((q.last_attempt(e)["kind"], q.last_attempt(e)["arm"]), ("build:codex", arm))
        self.assertFalse(q.lander_takes(e))
        self.assertEqual(e["park"]["wake"], "landed")
        self.assertEqual(lines[-1]["arm"], "codex")
        self.assertIn(A + "|build:codex", state["health"])
        self.assertEqual(state, expected)
        self.assertEqual(e["park"], direct[k]["park"])
        self.assertEqual(q.queue_blame().fold_moves(lines, entries, lim=q.queue_limits()),
                         q.queue_blame().fold_moves(prior, direct, lim=q.queue_limits()))

    def test_sweep_correction_honours_a_queued_resume(self):
        q, k, t = self.q, self.key(), self.q.now()
        run = self.run_of()
        answer = dict(op="resume", key=k, repo=run["repo"], branch=self.br, copy_id="answer", at=t+1,
                      held=dict(host=B, why=HELD), judged_needs=run["needs"], **{"from": B})
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+2,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        for swept in (False, True):
            with self.subTest(swept=swept):
                entries, lines = {k: copy.deepcopy(run)}, []
                if swept:
                    self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
                self.settle_round(entries, lines, answer, t+1, "kept" if swept else "queued")
                entries = json.loads(json.dumps(entries))
                if swept:
                    qid = "fleet:" + k
                    with patch.dict(os.environ, DISPATCH_QUEUE_JOB=qid + " J1", DISPATCH_QUEUE_LEASE=qid + " 1"):
                        self.assertFalse(q._holds_reader()._own_sweep(dict(entries[k], qid=qid), run["session"], A))
                    retry = copy.deepcopy(entries)
                    claim = q.selected_claim(k, retry[k], B, t+86400, "retry", t+86400)
                    self.assertEqual(q.apply_op(retry, claim), (True, "claimed"))
                    self.assertNotIn("replace", retry[k])
                    self.assertEqual(q.apply_op(retry, built), (False, "moved"))
                self.settle_round(entries, lines, built, t+2, "replaced")
                e = entries[k]
                self.assertEqual((e["state"], e.get("kind", "build"), e["id"], e["job_id"]), ("queued", "build", "answer", "J1"))
                self.assertEqual((e["host"], e["pinned_why"], e["args"]), (B, HELD, ["--resumed"]))
                self.assertEqual([a["outcome"] for a in e["history"]], ["built"])
                self.assertEqual(q.apply_op(entries, built), (False, "moved"))

    def test_sweep_correction_restores_breaker_and_trial(self):
        q, k = self.q, self.key()
        qb, lim, t = q.queue_blame(), q.queue_limits(), q.now()
        kind = "build:claude"

        for trial, handoff in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(trial=trial, handoff=handoff):
                run = self.run_of()
                if handoff:
                    run["next"] = dict(id="next-id", args=["--note", "next"], repo=run["repo"], branch=self.br)
                entries = {k: run}
                # Two other failed jobs put this death at the trip threshold. For a trial,
                # trip it first, then admit this lease after a successful canary.
                lines = [dict(move="word", word="settle", key="other%d" % i, job_id="job%d" % i, lease=1,
                              at=t - lim["cool"] - 10 + i, entry_kind="build", holder=A, arm="claude",
                              outcome="failed", cls="host", code="failed") for i in range(3 if trial else 2)]
                if trial:
                    lines.append(dict(move="canary", breaker_host=A, breaker_kind=kind, ok=True, at=t - 2))
                lines.append(dict(move="claim", key=k, claimed_by=A, n=1, kind="build", arm="claude", at=t - 1))
                built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t + 1,
                                    proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
                prior = list(lines)
                dead = self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
                self.assertEqual(qb.breaker(dead, A, kind, t), "open")
                death = lines[-1]
                if trial and not handoff:
                    self.settle_round(entries, lines, self.build_raise(k, run), t, "set")
                    self.assertEqual(lines[-1]["move"], "set")
                    retired = dict(move="word", op="set", key=k, was="running", state="queued", lease=1, at=t)
                    self.assertIsNone(qb.fold_moves(prior + [retired], lim=lim)["health"][A + "|" + kind]["trial"])
                live = self.settle_round(entries, lines, built, t + 1)
                if handoff:
                    self.assertEqual((entries[k]["id"], lines[-1]["id"], lines[-1]["swept_id"]), ("next-id", "next-id", "I1"))
                else:
                    self.assertEqual(entries[k]["kind"], "finish")
                self.assertTrue(lines[-1]["corrects_sweep"])
                self.assertEqual([m["outcome"] for m in qb.coalesce_moves([death, lines[-1]])], ["built"])
                for change in (dict(id="other"), dict(job_id="other"), dict(lease=2), dict(key="other")):
                    self.assertEqual(len(qb.coalesce_moves([dict(death, **change), lines[-1]])), 2)
                direct = qb.fold_moves(prior + [lines[-1]], entries, lim=lim)
                replay = qb.fold_moves(lines, entries, lim=lim)
                for state in (live, replay):
                    self.assertEqual(state, direct)
                    self.assertIsNone(qb.claim_hold(state, A, "build", "claude", t + 1))
                    self.assertEqual(state["health"][A + "|" + kind]["trips"], 0)

    def test_corrected_trip_restores_other_jobs_without_reverting_later_changes(self):
        q, k, t = self.q, self.key(), self.q.now()
        run = self.run_of()
        entries, lines = {k: run}, []
        for key in ("waiting", "parked", "changed", "claimed"):
            failed = dict(i=1, n=1, host=A, kind="build:claude", outcome="failed", cls="host", code="failed", end=t-10)
            e = dict(id=key, job_id=key, state="queued", kind="build", lease_n=1, history=[failed],
                     refused_by={A: t-10}, refused_until={A: t+3600}, skip={A: t+3600}, actor="person")
            if key in ("parked", "claimed"):
                e.update(state="parked", park_gen=2, park=dict(cls="budget", code="failed", by_evidence=True, at=t-9),
                         redrive_card="old card", queued_since=t-12)
            entries[key] = e
        for key in ("waiting", "parked"):
            lines.append(dict(move="word", word="settle", key=key, job_id=key, lease=1, at=t-10,
                              entry_kind="build", holder=A, arm="claude", outcome="failed", cls="host", code="failed"))
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+1,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        direct = copy.deepcopy(entries)
        self.settle_round(direct, list(lines), built, t+1)
        self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
        entries = json.loads(json.dumps(entries))
        self.assertFalse(q.step_counted(entries["waiting"]))
        self.assertEqual(entries["waiting"]["refused_until"], {})
        self.assertEqual(entries["parked"]["state"], "queued")
        clocks = dict(nohost_since=t, arm_busy_since=t, arm_shut_since=t)
        self.assertTrue(q.apply_op(entries, dict(op="set", key="waiting", fields=clocks, cond=dict(state="queued")))[0])
        direct["waiting"].update(clocks)
        entries["changed"]["refused_until"].update({A: t+7200, B: t+300})
        entries["claimed"].update(state="claimed", claimed_by=B, lease_n=2)
        self.settle_round(entries, lines, built, t+1)
        for key in ("waiting", "parked"):
            self.assertEqual(entries[key], direct[key])
        self.assertTrue(q.refusal_active(entries["waiting"], A, t+1))
        self.assertEqual(entries["changed"]["refused_until"], {A: t+7200, B: t+300})
        self.assertEqual(entries["claimed"]["state"], "claimed")
        self.assertNotIn("park", entries["claimed"])
        self.assertFalse(entries["claimed"]["refused_until"])

    def released_budget(self, t):
        """The sweep trips a breaker and releases a job parked at its fifth failure."""
        q, k = self.q, self.key()
        run = self.run_of()
        entries, lines = {k: run}, []
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+3,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        history = [dict(i=i, n=i, host=B, kind="build:claude", step=1, cls="unknown", outcome="failed",
                        code="other", end=t-10+i) for i in range(1, 5)]
        self.fail_round(entries, lines, "first", t-2, "parked", history=history)
        self.assertTrue(entries["first"]["park"]["by_evidence"])
        self.fail_round(entries, lines, "second", t-1)
        self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
        self.assertEqual((entries["first"]["state"], len(q.step_counted(entries["first"]))), ("queued", 4))
        return entries, lines, built

    def test_a_park_put_back_by_a_correction_is_logged(self):
        t = self.q.now()
        entries, lines, built = self.released_budget(t)
        self.assertEqual([m["word"] for m in lines if m.get("key", "").endswith("first")][-1], "evidence-unpark")
        state = self.settle_round(entries, lines, built, t+3)
        first = entries["first"]
        self.assertEqual((first["state"], first["park"]["cls"]), ("parked", "budget"))
        last = [m for m in lines if m.get("key", "").endswith("first")][-1]
        self.assertEqual([last.get(f) for f in ("word", "was", "state", "park_cls")], ["budget-park", "queued", "parked", "budget"])
        self.assertNotIn("restored", last)
        folded = self.q.queue_blame().fold_moves(lines, entries, lim=self.q.queue_limits(), now=t+3)
        self.assertEqual((folded["job_parks"], folded["health"]), (state["job_parks"], state["health"]))

    def test_a_claim_ends_the_park_whose_release_a_correction_dropped(self):
        qb, t = self.q.queue_blame(), self.q.now()
        source = ["swept", "swept", "swept", 1]
        lines = [dict(move="put", key="j", id="j", job_id="j", kind="build", at=t),
                 dict(move="word", word="poison-park", key="j", state="parked", park_cls="job", at=t+1),
                 dict(move="word", word="evidence-unpark", key="j", state="queued", sweep_effect=source, at=t+2)]
        claim = dict(move="claim", key="j", claimed_by=B, n=2, kind="build", arm="claude", at=t+3)
        for more, parks in (([], {"j": "job"}), ([claim], {})):
            self.assertEqual(qb.fold_moves(lines + more, lim=self.q.queue_limits(), now=t+4, correcting=tuple(source))["job_parks"], parks)

    def test_a_correction_with_an_unread_log_takes_no_strike_back(self):
        q, t = self.q, self.q.now()
        entries, lines, built = self.released_budget(t)
        store, struck = self.store(), copy.deepcopy(entries["first"])
        with patch.object(q, "cached_ref_moves", side_effect=q.Torn("no log")), patch.object(q, "now", return_value=t+3):
            rb = q._round_blame_open(store, "base", entries, [built])
            try:
                self.assertTrue(rb["unread"])
                self.assertEqual(q.fleet_changes(entries, [built], {}, moves=[])[0], [(True, "queued")])
            finally:
                q._ROUND_BLAME[0] = None
        self.assertEqual(entries["first"], struck)
        self.assertEqual((entries[self.key()]["kind"], entries[self.key()]["state"]), ("finish", "queued"))

    def test_reput_keeps_the_strike_from_a_surviving_trip(self):
        q, t = self.q, self.q.now()
        entries, lines, built = self.released_budget(t)
        self.fail_round(entries, lines, "fourth", t+1)
        for key in ("first", "fourth"):
            new = dict(key=key, id=key+"-again", job_id="fresh", kind="build", state="queued", args=[], env={},
                       repo=str(self.repo), branch=self.br, queued_at=t+2, put_at=t+2, unattended=True,
                       refused_by={A: t+2}, refused_until={A: t+7200})
            self.settle_round(entries, lines, dict(op="put", key=key, entry=new), t+2, "replaced")
            self.assertEqual((entries[key]["id"], entries[key]["job_id"]), (new["id"], key))
        state = self.settle_round(entries, lines, built, t+3)
        self.assertEqual(q.queue_blame().breaker(state, A, "build:claude", t+3), "open")
        for key, count in (("first", 4), ("fourth", 0)):
            e = entries[key]
            self.assertEqual((e["state"], len(q.step_counted(e))), ("queued", count))
            self.assertTrue(e["history"][-1]["struck"])
            self.assertEqual(e["refused_until"], {A: t+7200})

    def test_refused_claim_cannot_spend_a_restored_budget_again(self):
        q, t = self.q, self.q.now()
        entries, lines, built = self.released_budget(t)
        claim = dict(op="claim", key="first", host=B, at=t+1, job="retry")
        self.settle_round(entries, lines, claim, t+1, "claimed")
        self.settle_round(entries, lines, built, t+3)
        entries = json.loads(json.dumps(entries))
        e = entries["first"]
        self.assertEqual((e["state"], e["claimed_by"], e["lease_n"], len(q.step_counted(e))), ("claimed", B, 6, 5))
        start = dict(op="start", key="first", job_id=e["job_id"], n=6, host=B, session="retry", at=t+4)
        live = copy.deepcopy(entries)
        self.assertEqual(q.apply_op(live, start), (True, "running"))
        self.assertNotIn("restored_budget_lease", live["first"])
        refuse = dict(op="refuse", key="first", host=B, at=t+4, why="start failed",
                      cond=dict(claimed_by=B, claimed_at=t+1))
        # The returned claim must use current evidence if another breaker has since struck a failure.
        relieved = copy.deepcopy(entries)
        relieved["first"]["history"][0]["struck"] = True
        self.assertEqual(q.apply_op(relieved, refuse), (True, "queued"))
        self.assertNotIn("restored_budget_lease", relieved["first"])
        state = self.settle_round(entries, lines, refuse, t+4, "parked")
        self.assertEqual((e["park"]["cls"], len(e["history"])), ("budget", 5))
        self.assertEqual(q.claimable(e, B, t+86400), "it is parked")
        self.assertEqual(q.apply_op(entries, dict(claim, at=t+86400)), (False, "taken"))
        self.assertEqual(e["lease_n"], 6)
        self.assertEqual(q.queue_blame().fold_moves(lines)["job_parks"], state["job_parks"])

    def test_restored_failure_exhausts_the_budget_after_a_retry(self):
        q, k, t = self.q, self.key(), self.q.now()
        limit = q.queue_limit
        with patch.object(q, "queue_limit", side_effect=lambda name: 2 if name == "wharf-runs/step-attempts" else limit(name)):
            run = self.run_of()
            entries, lines = {k: run}, []
            built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+2,
                                proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
            self.fail_round(entries, lines, "first", t-2)
            self.fail_round(entries, lines, "second", t-1)
            self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
            self.assertFalse(q.step_counted(entries["first"]))
            self.fail_round(entries, lines, "first", t+1, history=entries["first"]["history"], host=B)
            self.assertEqual(len(q.step_counted(entries["first"])), 1)
            claim = dict(op="claim", key="first", host="third", at=t+2, job="retry")
            live = copy.deepcopy(entries)
            self.assertTrue(q.apply_op(live, claim)[0])
            self.settle_round(live, list(lines), built, t+2)
            self.assertEqual((live["first"]["state"], live["first"]["claimed_by"]), ("claimed", "third"))
            state = self.settle_round(entries, lines, built, t+2)
            e = entries["first"]
            self.assertEqual(len(q.step_counted(e)), 2)
            self.assertEqual((e["state"], e["park"]["cls"], e["park"]["by"]), ("parked", "budget", B))
            self.assertTrue(e["park"]["by_evidence"])
            self.assertEqual((lines[-1]["key"], lines[-1]["word"]), ("fleet:first", "budget-park"))
            self.assertFalse(q.apply_op(entries, claim)[0])
            self.assertEqual(q.queue_blame().fold_moves(lines, lim=q.queue_limits())["job_parks"]["first"], "budget")
            self.assertEqual(q.queue_blame().fold_moves(lines, entries, lim=q.queue_limits()), state)

    def test_genuine_trip_depending_on_an_earlier_sweep_is_reversed(self):
        q, k, t = self.q, self.key(), self.q.now()
        limit = q.queue_limit
        for attempts, fail_state in ((5, "queued"), (1, "parked")):
            with self.subTest(attempts=attempts), patch.object(
                    q, "queue_limit", side_effect=lambda name: attempts if name == "wharf-runs/step-attempts" else limit(name)):
                run = self.run_of()
                entries, lines = {k: run}, []
                built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+2,
                                    proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
                self.fail_round(entries, lines, "first", t-1, fail_state)
                direct, prior = copy.deepcopy(entries), list(lines)
                self.fail_round(direct, prior, "third", t+1, fail_state)
                self.settle_round(direct, prior, built, t+2)
                self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t),
                                  t, fail_state)
                self.fail_round(entries, lines, "third", t+1)
                self.assertFalse(q.step_counted(entries["first"]))
                self.assertFalse(q.step_counted(entries["third"]))
                entries = json.loads(json.dumps(entries))
                later = copy.deepcopy(entries)
                later["first"].update(state="claimed", claimed_by=B, lease_n=2)
                later["third"].update(put_at=t+2, refused_by={A: t+2}, refused_until={A: t+9000})
                self.settle_round(later, list(lines), built, t+2)
                self.assertEqual(later["first"]["state"], "claimed")
                self.assertEqual(later["third"]["refused_until"], {A: t+9000})
                state = self.settle_round(entries, lines, built, t+2)
                self.assertEqual(q.queue_blame().breaker(state, A, "build:claude", t+2), "closed")
                for key in ("first", "third"):
                    self.assertEqual(entries[key], direct[key])
                    self.assertEqual(len(q.step_counted(entries[key])), 1)
                self.assertNotIn("evidence-unpark", [m.get("word") for m in q.queue_blame().coalesce_moves(lines)])

    def test_overlapping_sweep_corrections_restore_retry_accounting(self):
        q, t = self.q, self.q.now()
        limit = q.queue_limit
        # With two genuine failures, either sweep can trip the breaker. With one,
        # the second sweep releases its own park. A later failure can join a replayed trip.
        for failures in (("first",), ("first", "second"), ("first", "later")):
            for attempts, used in ((1, 0), (5, 0), (5, 4)):
                with self.subTest(failures=failures, attempts=attempts, used=used), patch.object(
                        q, "queue_limit", side_effect=lambda name: attempts if name == "wharf-runs/step-attempts" else limit(name)):
                    history = [dict(i=i, n=i+1, cls="unknown", host="-", step=1, outcome="failed", end=t-100+i)
                               for i in range(used)]
                    entries, lines, proofs = {}, [], {}
                    for key in ("early", "late"):
                        e = entries[key] = self.run_of(key=key, id=key, job_id=key, session=key,
                                                       history=list(history), lease_n=used+1)
                        proofs[key] = q.settle_op(key, e, {"session": key}, "built",
                                                  proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
                    waiting = "parked" if used + 1 == attempts else "queued"
                    initial = [key for key in failures if key != "later"]
                    for i, key in enumerate(initial):
                        self.fail_round(entries, lines, key, t-2+i, waiting, history)
                        entries[key]["actor"] = "person"
                    expected, prior = copy.deepcopy(entries), list(lines)
                    for i, key in enumerate(proofs):
                        e = entries[key]
                        death = q.end_op(key, e, q.claim_condition(e), "died", q.SWEEP_DIED, at=t+i)
                        self.settle_round(entries, lines, death, t+i, "queued" if len(initial) + i == 2 else waiting)
                    self.assertEqual(len(q.step_counted(entries["first"])), used)
                    if "later" in failures:
                        self.fail_round(entries, lines, "later", t+2, waiting, history)
                        self.fail_round(expected, prior, "later", t+2, waiting, history)
                    for order in (("early", "late"), ("late", "early")):
                        with self.subTest(order=order):
                            jobs, log = copy.deepcopy(entries), list(lines)
                            for i, key in enumerate(order):
                                jobs = json.loads(json.dumps(jobs))
                                state = self.settle_round(jobs, log, dict(proofs[key], at=t+3+i), t+3+i)
                                self.assertEqual((jobs[key]["kind"], jobs[key]["history"][-1]["outcome"]), ("finish", "built"))
                            for key in failures:
                                self.assertEqual(jobs[key], expected[key])
                                self.assertEqual(len(q.step_counted(jobs[key])), used + 1)
                                if waiting == "parked":
                                    claim = dict(op="claim", key=key, host=B, at=t+86400, job="retry")
                                    self.assertFalse(q.apply_op(jobs, claim)[0])
                            self.assertEqual(q.queue_blame().fold_moves(log, jobs, lim=q.queue_limits()), state)
                            self.assertFalse(any(m.get("word") == "evidence-unpark" for m in q.queue_blame().coalesce_moves(log)))

    def test_independent_trip_keeps_the_evidence_park_released(self):
        q, k, t = self.q, self.key(), self.q.now()
        run = self.run_of()
        entries, lines = {k: run}, []
        history = [dict(i=i, n=i+1, cls="unknown", host="-", step=1, outcome="failed", end=t-100+i)
                   for i in range(3)]
        history.append(dict(i=3, n=4, cls="host", host=B, kind="build:claude", step=1, outcome="failed", end=t-10))
        self.fail_round(entries, lines, "waiting", t-2, "parked", history)
        self.fail_round(entries, lines, "other", t-1)
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+4,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        direct, prior = copy.deepcopy(entries), list(lines)
        self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
        self.assertEqual(len(q.step_counted(entries["waiting"])), 4)
        for jobs, log in ((direct, prior), (entries, lines)):
            for i in range(3):
                self.fail_round(jobs, log, "peer%d" % i, t+1+i, host=B)
            self.assertEqual(len(q.step_counted(jobs["waiting"])), 3 if jobs is entries else 4)
            state = self.settle_round(jobs, log, built, t+4)
            self.assertEqual(jobs["waiting"]["state"], "queued")
            self.assertEqual(len(q.step_counted(jobs["waiting"])), 4)
            self.assertNotIn("waiting", state["job_parks"])
            self.assertNotIn("waiting", q.queue_blame().fold_moves(log, jobs, lim=q.queue_limits())["job_parks"])
        self.assertEqual(entries["waiting"]["history"], direct["waiting"]["history"])

    def test_provisional_trips_across_a_successful_trial(self):
        q, t = self.q, self.q.now()
        qb, lim, kind = q.queue_blame(), q.queue_limits(), "build:claude"
        entries, lines, proofs, expected = {}, [], {}, {}
        for key, at in (("early", t), ("trial", t+lim["cool"]+3), ("late", t+lim["cool"]+6)):
            with patch.object(q, "now", return_value=at):
                e = entries[key] = self.run_of(key=key, id=key, job_id=key, session=key)
            built = q.settle_op(key, e, {"session": key}, "built", at=at,
                                proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
            if key == "trial":
                lines.append(dict(move="canary", breaker_host=A, breaker_kind=kind, ok=True, at=at-2))
                lines.append(dict(move="claim", key=key, claimed_by=A, n=1, kind="build", arm="claude", at=at-1))
                state = self.settle_round(entries, lines, built, at)
                self.assertEqual(qb.breaker(state, A, kind, at), "closed")
                continue
            for i in range(2):
                failed = key + str(i)
                self.fail_round(entries, lines, failed, at-2+i)
                expected[failed] = copy.deepcopy(entries[failed])
            proofs[key] = built
            state = self.settle_round(entries, lines, q.end_op(key, e, q.claim_condition(e), "died", q.SWEEP_DIED, at=at), at)
            self.assertEqual(qb.breaker(state, A, kind, at), "open")
        for order in (("early", "late"), ("late", "early")):
            with self.subTest(order=order):
                jobs, log = copy.deepcopy(entries), list(lines)
                for i, key in enumerate(order, 1):
                    state = self.settle_round(jobs, log, dict(proofs[key], at=at+i), at+i)
                self.assertEqual(state["health"][A + "|" + kind]["trips"], 0)
                self.assertEqual(qb.fold_moves(log, jobs, lim=lim), state)
                for failed, original in expected.items():
                    self.assertEqual(jobs[failed], original)

    def test_replayed_trip_releases_the_intervening_budget_park(self):
        q, k, t = self.q, self.key(), self.q.now()
        limit = q.queue_limit
        run = self.run_of()
        entries, lines = {k: run}, []
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+2,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        with patch.object(q, "queue_limit", side_effect=lambda name: 1 if name == "wharf-runs/step-attempts" else limit(name)):
            self.fail_round(entries, lines, "first", t-2, "parked")
            self.fail_round(entries, lines, "second", t-1, "parked")
            self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
            self.fail_round(entries, lines, "fourth", t+1, "parked")
            for update in (dict(park_gen=3), dict(park=dict(entries["fourth"]["park"], reason="changed"))):
                changed = copy.deepcopy(entries)
                changed["fourth"].update(update)
                self.settle_round(changed, list(lines), built, t+2)
                self.assertEqual(changed["fourth"]["state"], "parked")
            state = self.settle_round(entries, lines, built, t+2)
            qb = q.queue_blame()
            released = {qb.bare_key(m["key"]) for m in qb.coalesce_moves(lines) if m.get("word") == "evidence-unpark"}
            self.assertEqual(released, {"first", "second", "fourth"})
            for key in released:
                self.assertFalse(q.step_counted(entries[key]))
                self.assertEqual(entries[key]["state"], "queued")
                self.assertNotIn(key, state["job_parks"])
            self.assertFalse(qb.fold_moves(lines, entries, lim=q.queue_limits())["job_parks"])

    def test_intervening_failure_opens_the_breaker_without_the_swept_death(self):
        q, k, t = self.q, self.key(), self.q.now()
        run = self.run_of()
        entries, lines = {k: run}, []
        self.fail_round(entries, lines, "first", t-2)
        self.fail_round(entries, lines, "second", t-1)
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+2,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        direct, prior = copy.deepcopy(entries), list(lines)
        self.fail_round(direct, prior, "fourth", t+1)
        expected = self.settle_round(direct, prior, built, t+2)
        self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
        self.fail_round(entries, lines, "fourth", t+1)
        self.assertTrue(q.step_counted(entries["fourth"]))
        later = copy.deepcopy(entries)
        later["first"].update(lease_n=2, state="claimed", claimed_by=B, refused_until={A: t+7200})
        later["fourth"]["refused_until"][A] = t+7200
        self.settle_round(later, list(lines), built, t+2)
        for key in ("first", "fourth"):
            self.assertEqual(later[key]["refused_until"], {A: t+7200})
        actual = self.settle_round(entries, lines, built, t+2)
        self.assertEqual(actual, expected)
        for key in ("first", "second", "fourth"):
            self.assertEqual(entries[key], direct[key])
            self.assertFalse(q.step_counted(entries[key]))
            self.assertFalse(entries[key]["refused_until"])

    def test_wait_clock_does_not_undo_an_exhausted_budget_park(self):
        q, k, t = self.q, self.key(), self.q.now()
        limit = q.queue_limit
        run = self.run_of()
        entries, lines = {k: run}, []
        built = q.settle_op(k, run, {"session": run["session"]}, "built", at=t+2,
                            proof=dict(tip=self.w, tip_on_origin=True), finish=dict(by="yolo", rule="M"))
        with patch.object(q, "queue_limit", side_effect=lambda name: 1 if name == "wharf-runs/step-attempts" else limit(name)):
            self.fail_round(entries, lines, "first", t-2, "parked")
            self.fail_round(entries, lines, "second", t-1, "parked")
            original = copy.deepcopy(entries["first"])
            self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t)
            wait = dict(op="set", key="first", fields=dict(nohost_since=t+1),
                        cond=dict(id="first", state="queued", nohost_since=None))
            self.assertTrue(q.apply_op(entries, wait)[0])
            self.settle_round(entries, lines, built, t+2)
            self.assertEqual(entries["first"], original)
            self.assertEqual(len(q.step_counted(entries["first"])), 1)
            self.assertFalse(q.apply_op(entries, dict(op="claim", key="first", host=B, at=t+86400, job="retry"))[0])

    def test_launcher_salvages_only_rejected_settles(self):
        text = Path(self.qb).with_name("dispatch").read_text()
        start = text.index("_stale_salvage() {")
        script = text[start:text.index("\n}", start) + 2] + """
here=/fixture
DISPATCH_QUEUE_JOB=fixture
state=$1
python3() { printf '%s' "$2"; }
_stale_salvage "$2"
"""
        op = dict(job_id="J1", n=1)
        held = self.q._moved_word(self.run_of(next=dict(id="next")), op)
        lost = self.q._moved_word(self.run_of(lease_n=2), op)
        self.assertEqual((held, lost), ("moved", "moved (lease lost)"))
        rejected = (lost, "stale", "stale\nsettled: " + lost)
        for answer in rejected + (held, "stale\nsettled: moved", "outbox", lost + "\nsettled: finish-queued",
                                  lost + "\nsettled: outbox", lost + "\nsettled: next-taken", "moved elsewhere"):
            got = subprocess.run(["bash", "-eu", "-c", script, "launcher", self.qb, "settled: " + answer],
                                 capture_output=True, text=True, check=True)
            self.assertEqual(got.stdout, "salvage" if answer in rejected else "", answer)

    def test_crash_retried_elsewhere_fences_old_settle(self):
        self.missing_process()
        self.sweep_missing(0)
        e = self.sweep_missing(self.q.SETTLE_GRACE)
        self.assertEqual((e["state"], e["history"][-1]["cls"], e["history"][-1]["outcome"]), ("queued", "host", "died"))
        claim = dict(op="claim", key=self.key(), host=B, at=self.clock + 86400, job="retry")
        self.assertEqual(self.store().do([claim], "claim"), ["claimed"])
        claimed = self.store().entries()[self.key()]
        self.assertEqual((claimed["lease_n"], claimed["claimed_by"]), (2, B))
        self.assertIn("settled: moved (lease lost)", self.settle_missing())
        self.assertEqual(self.store().entries()[self.key()], claimed)

    def test_finish_waiter_replaces_the_sweeps_death(self):
        self.missing_process(finish=True)
        self.assertEqual(self.sweep_missing(0)["state"], "running")
        self.assertEqual(self.sweep_missing(self.q.SETTLE_GRACE)["died_n"], 1)
        self.cli("finished", "fleet:" + self.key(), "--session", self.name, "--job-id", "J1", "--lease-n", "1",
                 "--outcome", "launched", "--pr", "7", "--head", self.w)
        e = self.store().entries()[self.key()]
        self.assertEqual((e["state"], [a["outcome"] for a in e["history"]]), ("landing", ["launched"]))
        self.assertFalse(e.get("died_n") or e.get("end_why"))

    def test_legacy_finish_waiter_read_before_the_sweep(self):
        q, k = self.q, self.key()
        run = self.finish_of(job_id=None, died_n=1)
        waiter = q.end_op(k, run, {"session": run["session"]}, "launched")
        dead, _ = self.stop(run, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED))
        self.assertEqual(dead["died_n"], 2)
        corrected, _ = self.stop(dead, waiter)
        self.assertEqual((corrected["outcome"], corrected["died_n"], corrected.get("end_why")), ("launched", 1, None))

    def test_finish_correction_reverses_only_the_sweeps_breaker_trip(self):
        q, k, t = self.q, self.key(), self.q.now()
        run = self.finish_of(died_n=1)
        # The sweep would count a third failure and lift another job's evidence park.
        lines = [dict(move="word", word="settle", key=key, job_id=key, lease=1, at=t-10,
                      entry_kind="finish", holder=A, arm="claude", outcome="failed", cls="host", code="failed")
                 for key in ("first", "second")]
        other = dict(id="first", job_id="first", state="parked", kind="finish", lease_n=1,
                     park=dict(cls="budget", by_evidence=True, at=t-9), refused_until={A: t+3600},
                     history=[dict(i=1, n=1, host=A, kind="finish:claude", cls="host", outcome="failed", end=t-10)])
        entries = {k: run, "first": other}
        result = dict(op="finish-result", key=k, job_id="J1", n=1, session="s1", at=t+1,
                      outcome="launched", pr="7", head=self.w, **q.said_tip(self.w))
        direct = copy.deepcopy(entries)
        expected = self.settle_round(direct, list(lines), dict(result), t+1, "landing")
        self.settle_round(entries, lines, q.end_op(k, run, q.claim_condition(run), "died", q.SWEEP_DIED, at=t), t, "set")
        self.assertEqual((run["died_n"], other["state"]), (2, "queued"))
        actual = self.settle_round(entries, lines, result, t+1, "landing")
        self.assertEqual((run["died_n"], run["history"], other), (1, direct[k]["history"], direct["first"]))
        self.assertEqual(actual, expected)
        self.assertEqual(q.queue_blame().fold_moves(lines, entries, lim=q.queue_limits()), expected)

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

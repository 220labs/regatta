#!/usr/bin/env python3
"""`dispatch-queue claimable` (reef-run-demand, 2026-11-17): the queued entries this host could claim now, which
lighthouse's reef counts as run demand. claimable() decides each (a need the host lacks, the start floor and a refusal
here drop an entry), a live run's own --next counts none, an --after counts only once the after test's last word here,
said since the entry's put, names no hold, and a host that claims nothing or a store that did not read counts none.
Run by test_queue.sh. No launchd, ps, network or the caller's live
config: a scratch config dir and HOME per case. Every name is synthetic."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HOST = "laptop"


class Store:
    """A store as claimable_here reads one: its name (no Fleet, so the fleet fence is not judged)."""
    def __init__(self, name="local=open"):
        self.name = name


class ClaimableHere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        loader = importlib.machinery.SourceFileLoader("claimable_here_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)

    @classmethod
    def tearDownClass(cls):
        cls.top.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.config = Path(self.scratch.name) / "config"
        self.config.mkdir()
        (self.config / "home").write_text(str(self.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=self.scratch.name, DISPATCH_HOST=HOST)
        self.q.common.CONFIG = self.config
        self.now = self.q.now()

    def entry(self, topic="tide", **extra):
        # an entry this host could claim: queued, a claude/* branch, a clone here
        clone = Path(self.scratch.name) / "tide"
        (clone / ".git").mkdir(parents=True, exist_ok=True)
        e = dict(state="queued", priority="normal", branch="claude/laptop/2026-11-17-%s" % topic, repo=str(clone),
                 topic=topic)
        e.update(extra)
        return e

    def count(self, *entries, said=None):
        rs = [(Store(), e["topic"], e) for e in entries]
        return self.q.claimable_here(rs, said={} if said is None else said)

    def test_a_plain_entry_counts_and_a_claimed_one_does_not(self):
        self.assertEqual(self.count(self.entry("a"), self.entry("b")), ["local=open:a", "local=open:b"])
        self.assertEqual(self.count(self.entry("a", state="claimed"), self.entry("b", state="ended")), [])

    def test_a_need_the_host_lacks_is_no_demand(self):
        self.assertEqual(self.count(self.entry("a", needs=["agy"])), [])

    def test_the_start_floor_holds_an_entry_out(self):
        floor = self.config / self.q.START_FLOOR_KEY
        floor.parent.mkdir(parents=True, exist_ok=True)
        floor.write_text("claude:high\n")
        self.assertEqual(self.count(self.entry("a"), self.entry("b", priority="high")), ["local=open:b"])

    def test_a_refusal_here_counts_none_even_at_the_cap(self):
        # a bigger cap would not take it: claimable() keeps it off this host for the hour, whatever the cap (one waiting
        # entry would otherwise grow the cap a step each cooldown: round 1's verified finding)
        cap = self.entry("a", refused_by={HOST: self.now - 60},
                         last_refusal="the run cap (4 of 4 busy on %s)" % HOST)
        other = self.entry("b", refused_by={HOST: self.now - 60}, last_refusal="memory: no room: 30 MB/s swapping")
        self.assertEqual(self.count(cap, other, self.entry("c")), ["local=open:c"])

    def test_a_hold_for_login_room_counts_none(self):
        # queue-root-cause S4: the claim left it, no login here having room, so a bigger cap would start nothing (round 1's
        # verified finding); it counts again once its cause's live pick is due, or another walk is asked
        e = self.entry("a")
        hold = {"ask": self.q.admission_ask(e), "cause": "build: acct-a week", "until": self.now + 600}
        with mock.patch.dict(self.q._ADMIT_KEYS, {"local=open:a": hold}, clear=True):
            self.q.admission_keep(self.now)
        self.assertEqual(self.count(e, self.entry("c")), ["local=open:c"])
        self.assertEqual(self.count(dict(e, priority="high")), ["local=open:a"])
        hold["until"] = self.now
        (self.q.cache() / self.q.ADMIT_HELD_FILE).write_text(json.dumps({"local=open:a": hold}))
        self.assertEqual(self.count(e), ["local=open:a"])

    def test_a_live_runs_own_next_counts_none(self):
        # busy holds the run, and the claim gives its --next that run's slot
        self.assertEqual(self.count(self.entry("a", running_on=HOST)), [])

    def test_retry_times_name_the_zone_on_both_hold_roads(self):
        # One fleet retry read on a UTC node and a Pacific Mac, including the repeated autumn hour.
        cases = ((1793521800, "08:30 UTC", "01:30 PDT"), (1793525400, "09:30 UTC", "01:30 PST"))
        try:
            for zone, column in (("UTC", 1), ("America/Los_Angeles", 2)):
                with mock.patch.dict(os.environ, TZ=zone):
                    time.tzset()
                    for case in cases:
                        stamp, expected = case[0], case[column]
                        with self.subTest(zone=zone, stamp=stamp):
                            entry = self.entry(not_before=stamp)
                            why = "not before its retry time (%s)" % expected
                            self.assertEqual(self.q.entry_hold(entry, stamp - 60), why)
                            self.assertEqual(self.q.claimable(entry, "buildbox", t=stamp - 60), why)
        finally:
            time.tzset()

    def test_an_entry_that_does_not_read_is_skipped_not_the_count(self):
        self.assertEqual(self.count(self.entry("a", running_on=1, branch=7), self.entry("b")), ["local=open:b"])

    def test_a_host_that_claims_nothing_counts_none(self):
        mode = self.config / "wharf-runs" / "queue-mode"
        mode.parent.mkdir(parents=True, exist_ok=True)
        mode.write_text("%s:writes\n" % HOST)
        self.assertFalse(self.q.claims_here())
        r = self.cli("--json")
        self.assertEqual(json.loads(r.stdout)["count"], 0, r.stderr)

    def test_a_store_that_did_not_read_counts_none(self):
        q, entries = self.q, {"c": self.entry("c"), "d": self.entry("d")}

        class Offline(q.Fleet):
            def __init__(self):
                self.name, self.retirements = "fleet", {}

            def view(self, timeout=30, cached=False):
                return entries, "unreachable (the stand-in)"

        class Retired(Offline):
            def view(self, timeout=30, cached=False):
                return entries, None

        old = q.stores
        self.addCleanup(setattr, q, "stores", old)
        out = []
        q.stores = lambda *a, **k: [Offline()]
        self.assertEqual(len(q.rows()[0]), 2, "rows() shows the last fetch")
        for store in (Offline(), Retired()):
            q.stores = (lambda st: lambda *a, **k: [st])(store)
            if isinstance(store, Retired):
                store.retirements = {HOST: {"retired": True, "why": "the stand-in"}}
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                q.cmd_claimable(type("A", (), {"json": True})(), None)
            out.append(json.loads(buf.getvalue())["count"])
        self.assertEqual(out, [0, 0], "an unreachable home's last fetch, and a retired host: none")
        q.stores = lambda *a, **k: [Retired()]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            q.cmd_claimable(type("A", (), {"json": True})(), None)
        self.assertEqual(json.loads(buf.getvalue())["count"], 2, "the same store, read and not retired: both")

    def test_an_after_counts_once_its_last_word_here_names_no_hold(self):
        after = [{"branch": "claude/laptop/2026-11-16-ebb"}]
        e = self.entry("a", after=after)
        self.assertEqual(self.count(e), [], "never judged here: waits")
        self.assertEqual(self.count(e, said={"local=open:a": ["after claude/laptop/2026-11-16-ebb: waiting", 5]}), [])
        self.assertEqual(self.count(e, said={"local=open:a": [None, 5]}), ["local=open:a"])
        put = dict(e, put_at=self.now - 60)
        self.assertEqual(self.count(put, said={"local=open:a": [None, self.now - 86400]}), [],
                         "a word said before this entry's put (an earlier entry under the key): waits")
        self.assertEqual(self.count(put, said={"local=open:a": [None, self.now - 30]}), ["local=open:a"])
        self.assertEqual(self.count(e, said={"local=open:a": "torn"}), [], "a word that does not read: waits")
        self.assertEqual(self.count(e, said={"local=open:a": [None]}), [], "a short row: waits")

    def cli(self, *args):
        env = dict(os.environ, REGATTA_CONFIG=str(self.config), HOME=self.scratch.name, DISPATCH_HOST=HOST)
        return subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "claimable"] + list(args), env=env,
                              capture_output=True, text=True, timeout=120)

    def test_the_verb_prints_a_count(self):
        r = self.cli()
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "0"), r.stderr)
        self.assertEqual(json.loads(self.cli("--json").stdout)["count"], 0)

    def test_a_claude_turn_takes_the_fallback_reason_not_the_vendor_arms(self):
        e = self.entry(args=["--harness", "codex", "--model", "gpt-x", "--model-why", "needs codex"], model_why="needs codex")
        self.q.claude_turn(e)
        self.assertIn("--model-why", e["args"])
        self.assertEqual(e["model_why"], self.q.vendor_fallback_fields(dict(e, args=["--harness", "codex"]))["model_why"])
        self.assertNotEqual(e["model_why"], "needs codex")

    def test_a_put_over_a_typed_pin_keeps_its_diverged_hold(self):
        # a typed pin wins over the held put it meets, but a diverged copy's hold stays beside it (the landing review)
        k = "repo:claude/x/2026-11-25-b"
        cur = {"id": "1", "key": k, "repo": "repo", "branch": "claude/x/2026-11-25-b", "topic": "b", "state": "queued",
               "host": HOST, "pin_kind": "typed", "pin_why": "only it reaches the device", "by": "S1", "prefer": "",
               "args": [], "env": {}, "needs": [], "queued_at": 100, "priority": "normal"}
        why = "diverged work: local aaa, origin bbb; 2 local-only commits to reconcile"
        new = dict(cur, id="2", pin_kind="", pinned_why=why, queued_at=200)
        new.pop("pin_why")
        entries = {k: dict(cur)}
        self.q.apply_op(entries, {"op": "put", "key": k, "entry": new})
        e = entries[k]
        self.assertEqual((e.get("host"), e.get("pin_kind"), e.get("pinned_why")), (HOST, "typed", why))
        self.assertEqual(self.q.claim_refusal(e), (why, False))
        # any other held reason still gives way to the typed pin, as before
        entries = {k: dict(cur)}
        self.q.apply_op(entries, {"op": "put", "key": k, "entry": dict(new, pinned_why="uncommitted work in its worktree here")})
        self.assertIsNone(entries[k].get("pinned_why"))

    def test_diverged_work_names_the_commits_and_blocks_a_start(self):
        repo = Path(self.scratch.name) / "repo"
        remote = Path(self.scratch.name) / "origin.git"
        branch = "claude/laptop/2026-11-25-tide"

        def git(*args):
            return subprocess.check_output(["git", "-C", str(repo), *args], text=True, stderr=subprocess.DEVNULL).strip()

        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        git("config", "user.name", "test")
        git("config", "user.email", "t@t")
        git("commit", "-q", "--allow-empty", "-m", "base")
        base = git("rev-parse", "HEAD")
        git("checkout", "-qb", branch)
        git("commit", "-q", "--allow-empty", "-m", "keep the round three fix")
        local = git("rev-parse", "HEAD")
        # This stale tracking ref used to make held_here return early, hiding a remote rewrite.
        git("update-ref", "refs/remotes/origin/" + branch, local)
        git("checkout", "-q", "main")
        git("commit", "-q", "--allow-empty", "-m", "rewritten remote build")
        up = git("rev-parse", "HEAD")
        subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(remote)], check=True)
        subprocess.run(["git", "--git-dir=" + str(remote), "update-ref", "refs/heads/" + branch, up], check=True)
        git("remote", "add", "origin", str(remote))
        git("checkout", "-q", branch)
        with mock.patch.object(self.q, "card") as card:
            why = self.q.held_here(str(repo), branch)
            self.assertTrue(why.startswith("diverged work:"), why)
            self.assertIn(local, why)
            self.assertIn(up, why)
            self.assertIn("1 local-only commit to reconcile", why)
            # the why rides the shared fleet entry (pinned_why): the commit subjects stay in this host's card event
            self.assertNotIn("keep the round three fix", why)
            self.assertEqual(card.call_args.args[0], "queue-diverged")
            self.assertIn(local + " keep the round three fix", card.call_args.args[3])
            self.assertIn(local, card.call_args.kwargs["mark"])
            entry = self.entry("a", repo=str(repo), branch=branch, host=HOST, pinned_why=why)
            self.assertEqual(self.count(entry), [], "a held copy must not start automatically")
            self.assertEqual(self.q.claim_refusal(entry), (why, False))
        self.assertEqual(git("rev-parse", "HEAD"), local, "no local work is discarded")
        # Neither edits nor pending answers should hide the divergence behind an ordinary local-state pin.
        (repo / "edit.txt").write_text("keep this edit\n")
        git("add", "edit.txt")
        pending = Path(git("rev-parse", "--absolute-git-dir")) / "claude" / "pending-answers.jsonl"
        pending.parent.mkdir(exist_ok=True)
        with mock.patch.object(self.q, "card") as card:
            self.assertTrue(self.q.held_here(str(repo), branch).startswith("diverged work:"))
            pending.write_text('{}\n')
            self.assertTrue(self.q.held_here(str(repo), branch).startswith("diverged work:"))
            self.assertEqual(card.call_count, 2)
        self.assertEqual((repo / "edit.txt").read_text(), "keep this edit\n")
        git("restore", "--staged", "edit.txt")
        pending.unlink()
        real_git = self.q.git_in

        def unread_ancestry(wt, *args, **kwargs):
            return (128, "fixture ancestry failure") if args[0] == "merge-base" else real_git(wt, *args, **kwargs)

        # A failed ancestry read is no containment proof: the step stays held here, as main pinned it, never "no pin"
        with mock.patch.object(self.q, "git_in", side_effect=unread_ancestry), mock.patch.object(self.q, "card") as card:
            why = self.q.held_here(str(repo), branch)
            self.assertTrue(why.startswith("commits origin lacks in its worktree here (%s)" % local[:10]), why)
            self.assertIn("ancestry could not be read", why)
            self.assertEqual(card.call_count, 0)

        def unread_fetch(wt, *args, **kwargs):   # origin's tip absent here, and the fetch for it fails
            if args[0] == "cat-file":
                return (1, "")
            if args[0] == "fetch":
                return (128, "fixture fetch failure")
            return real_git(wt, *args, **kwargs)

        # Local work found before a failed origin read still holds the step: its callers read a raise as no pin.
        (repo / "edit.txt").write_text("keep this edit\n")
        git("add", "edit.txt")
        for unread in (unread_ancestry, unread_fetch):
            with mock.patch.object(self.q, "git_in", side_effect=unread), mock.patch.object(self.q, "card") as card:
                self.assertEqual(self.q.held_here(str(repo), branch),
                                 "uncommitted work in its worktree here; origin's ancestry unread")
                self.assertEqual(card.call_count, 0)
        git("restore", "--staged", "edit.txt")
        # A genuine unpushed descendant still needs this host; a remote descendant lifts the hold.
        subprocess.run(["git", "--git-dir=" + str(remote), "update-ref", "refs/heads/" + branch, base], check=True)
        self.assertIn("commits origin lacks", self.q.held_here(str(repo), branch))
        subprocess.run(["git", "--git-dir=" + str(remote), "update-ref", "refs/heads/" + branch, local], check=True)
        self.assertIsNone(self.q.held_here(str(repo), branch))
        # Origin without the branch (a landed branch GitHub deleted) proves no rewrite away: said, so a diverged hold
        # this verdict meets is kept (keep_diverged; the fifth landing's review)
        subprocess.run(["git", "--git-dir=" + str(remote), "update-ref", "-d", "refs/heads/" + branch], check=True)
        gone = self.q.held_here(str(repo), branch)
        self.assertTrue(gone.startswith("commits origin lacks in its worktree here"), gone)
        self.assertIn(self.q.GONE_MARK, gone)
        subprocess.run(["git", "--git-dir=" + str(remote), "update-ref", "refs/heads/" + branch, local], check=True)
        # Pending answers found first keep their hold when the landing receipt's read fails: a raise there would read
        # as no pin to its callers, freeing the step to a host without the answers (the landing review)
        pending.write_text('{}\n')

        def unread_receipt(*args, **kwargs):
            raise RuntimeError("fixture ls-tree failure")

        with mock.patch.object(self.q, "prepared_here", side_effect=unread_receipt):
            self.assertEqual(self.q.held_here(str(repo), branch), "answers wait in its worktree here (pending-answers)")
            pending.unlink()
            with self.assertRaises(RuntimeError):   # nothing held before it: still no verdict, never "nothing held"
                self.q.held_here(str(repo), branch)

    def test_a_paused_host_claims_nothing(self):
        # zero-limits-split S1: at a run cap of 0 no entry counts as claimable, a pinned and a forced one alike
        entries = [self.entry("a"), self.entry("b", host=HOST), self.entry("c", priority="force")]
        rs = [(Store(), e["topic"], e) for e in entries]
        args = types.SimpleNamespace(json=True)
        (self.config / "wharf-runs").mkdir()
        cap = self.config / "wharf-runs/run-cap"

        def counted(**env):
            out = io.StringIO()
            with mock.patch.object(self.q, "rows", return_value=(rs, [])), mock.patch.object(self.q, "dark_wake", return_value=False), \
                    mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out):
                self.q.cmd_claimable(args, args)
            return json.loads(out.getvalue())["count"]
        self.assertEqual(counted(), 3, "no line: the default cap, no pause")
        cap.write_text("%s:0\n" % HOST)
        self.assertEqual(counted(), 0)
        self.assertEqual([self.q.cap_for(self.q.rc_mod().run_cap(HOST), p) for p in self.q.RANKS], [0] * len(self.q.RANKS))
        self.assertEqual(counted(DISPATCH_MAX_RUNS="2"), 3, "the variable over the file")
        cap.write_text("%s:2\n" % HOST)
        self.assertEqual(counted(), 3)
        self.assertEqual(counted(DISPATCH_MAX_RUNS="0"), 0)
        self.assertEqual([self.q.cap_for(2, p) for p in ("normal", "force")], [2, 3], "force's slot over a positive cap stands")

    def test_a_diverged_hold_waits_for_an_answered_read_on_every_road(self):
        # a silent origin, or one without the branch, proves nothing: no road that rewrites a held pin turns a diverged
        # hold into a claimable one (the sweep, a run's end, a guarded resume, a scope's migration; the fifth landing's review)
        div = "diverged work: local aaa, origin bbb; 1 local-only commit to reconcile, listed in laptop's queue log"
        silent = self.q.UNREAD_PREFIX + ", so this host's commits are not proved there"
        dirty = "uncommitted work in its worktree here; " + self.q.UNREAD_MARK
        gone = "commits origin lacks in its worktree here (aaa); " + self.q.GONE_MARK
        for need in (silent, dirty, gone):
            self.assertEqual(self.q.keep_diverged(div, need), div)
        self.assertEqual(self.q.keep_diverged(div, "commits origin lacks in its worktree here (aaa)"),
                         "commits origin lacks in its worktree here (aaa)", "an answered read replaces it")
        self.assertIsNone(self.q.keep_diverged(div, None), "an answered read that holds nothing releases it")
        self.assertEqual(self.q.keep_diverged("uncommitted work in its worktree here", silent), silent)
        e = self.entry("d", host=HOST, pinned_why=div, running_on=HOST)
        for need in (silent, gone):
            with mock.patch.object(self.q, "held_here", return_value=need):
                f = self.q.free_fields(dict(e), e["repo"], HOST, self.now, "q")
            self.assertEqual((f.get("host"), f.get("pinned_why")), (HOST, div), "a run's end")
            self.assertEqual(self.q.claim_refusal({**e, **f}), (div, False))
        for need in (silent, gone):
            new = dict(self.entry("d", host=HOST, pinned_why=div), args=[], needs=[])
            self.assertIsNone(self.q.resume_shape(new, {"held": {"host": HOST, "why": need}}, False))
            self.assertEqual(new["pinned_why"], div, "a guarded resume")


if __name__ == "__main__":
    unittest.main(verbosity=1)

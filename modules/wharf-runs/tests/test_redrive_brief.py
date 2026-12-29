#!/usr/bin/env python3
"""park-wakes-redo S11: a build parked for want of a brief. The real pass, reducer and store on a scratch queue home, a
real origin and clone, and the real `build-review restorable`: what wakes it, what ends it at 14 days, and what keeps it.
Run by test_queue.sh, or alone. Every name is synthetic; nothing is sent."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_redrive_ask as shared  # noqa: E402

DAY, BRANCH, TOPIC = 86400, "claude/laptop/2026-12-24-sail", "docs/handoff/2026-12-24-sail"
BRIEF = TOPIC + ".md"


class Brief(shared.QueuePass):
    def setUp(self):
        super().setUp()
        self.w = Path(tempfile.mkdtemp(dir=self.t))
        (self.w / "gitconfig").write_text("[user]\nname = t\nemail = t@t\n[init]\ndefaultBranch = main\n[maintenance]\nauto = false\n[gc]\nauto = 0\n")
        self.origin, self.repo, self.author = self.w / "origin.git", self.w / "shop", self.w / "author"
        self.log = self.w / "build-review.jsonl"
        self.cards = []
        for p in (patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(self.w / "gitconfig"), BUILD_REVIEW_LOG=str(self.log), SPACESHEEP_KEY=""),
                  patch.object(self.q, "logbook_card", lambda kind, qid, e, why, skip=None: self.cards.append((kind, qid)) or True)):
            p.start()
            self.addCleanup(p.stop)
        (self.q.qdir() / "cards.json").unlink(missing_ok=True)
        self.git("init", "-q", "--bare", str(self.origin))
        self.git("clone", "-q", str(self.origin), str(self.author))
        self.base = self.write({"a.py": "1\n"}, push=False)
        self.on("push", "-q", "origin", "HEAD:main")
        self.on("checkout", "-q", "-b", BRANCH)
        self.raw = self.write({BRIEF: "Build it.\n", "a.py": "2\n"})
        self.git("clone", "-q", str(self.origin), str(self.repo))
        self.git("-C", str(self.repo), "fetch", "-q", "origin", BRANCH)
        self.on("reset", "-q", "--hard", self.base)
        self.tip = self.write({"a.py": "2\n"})   # as a preparation leaves it: curated on main, the brief on neither
        self.lr = self.q.common.load_source("ready_s11", str(shared.ROOT / "modules/wharf-runs/bin/landingready.py"))

    def on(self, *a):
        return self.git("-C", str(self.author), *a)

    def write(self, files, push=True):
        """FILES (None: removed) committed on the author's branch, and pushed: the new tip."""
        for name, text in files.items():
            f = self.author / name
            if text is None:
                f.unlink()
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(text[3:], f) if text.startswith("-> ") else f.write_text(text)
        self.on("add", "-A")
        self.on("commit", "-qm", "step")
        if push:
            self.on("push", "-q", "--force", "origin", "HEAD")
        return self.on("rev-parse", "HEAD")

    def park(self, age, **kw):
        e = self.job(park=dict({"code": "no-brief", "at": self.clock - age}, **kw.pop("park", {})), **kw)
        self.put(dict(e, repo=str(self.repo), branch=BRANCH, tip=self.tip))

    def due(self):
        """Parked 14 days ago, its card out and its notice given in time."""
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go(), len(self.cards)), ([], ["noticed"], 1))
        self.clock += 2 * DAY

    def kept(self, words):
        """The pass leaves the entry as it was and says WORDS."""
        was = self.at()
        self.assertEqual(self.go(), [])
        self.assertEqual(self.at(), was)
        self.assertIn(words, self.stays()["stays"])

    def held(self, words):
        """As `kept`, of a notice that stands: this host puts its word on it first. The notice is then set back as it was."""
        was = self.at()
        self.assertEqual(self.go(), ["kept"])
        said = self.at()["redrive_end"]["kept"][self.q.host_name()]
        self.assertIn(words, said)
        self.assertIn("keeps it: " + said, self.stays()["stays"])
        self.assertEqual((self.go(), self.at()["state"]), ([], "parked"))
        self.put(was)

    def receipt(self, **kw):
        return dict({"branch": BRANCH, "tip": self.tip, "raw": self.raw, "brief_tip": self.raw, "brief_path": BRIEF, "intent": "Build it.\n",
                     "older": [], "older_tip": None, "base": "origin/main", "base_tip": self.base}, **kw)

    def refs(self):
        return self.git("-C", str(self.repo), "for-each-ref")

    def test_a_brief_that_comes_late_wakes_the_build_once(self):
        self.park(3600)
        self.kept("still holds no brief")
        was = self.refs()
        tip = self.write({"docs/handoff/2026-12-23-sail.md": "", BRIEF: "Build it now.\n"})   # an older date is not read
        self.assertIn("wake: origin's branch holds " + BRIEF, self.stays()["proposal"])
        self.assertEqual(self.go(), ["queued"])
        e = self.at()
        self.assertEqual((e["state"], e["redrive"]["tries"][tip + " no-brief"]["n"], e["actor"]), ("queued", 1, "sweep"))
        self.assertEqual((self.go(3600), self.refs()), ([], was), "once, and no ref of the clone moved")

    def test_what_is_no_brief_of_the_branch_wakes_nothing(self):
        self.park(3600)
        self.write({"docs/handoff/2026-12-24-main-sail.md": "x\n", "docs/handoff/2026-12-24-sail-2.md": "x\n", "docs/handoff/old/2026-12-24-sail.md": "x\n",
                    "docs/handoff/sail.md": "x\n"})
        self.kept("still holds no brief")
        self.git("-C", str(self.repo), "worktree", "add", "-q", "-b", BRANCH, str(self.w / "wt"), self.base)
        (self.w / "wt" / BRIEF).parent.mkdir(parents=True)
        (self.w / "wt" / BRIEF).write_text("only here\n")
        self.kept("still holds no brief")
        self.write({"docs/handoff/2026-12-23-sail.md": "older\n", BRIEF: "-> 2026-12-23-sail.md"})
        self.kept("is no plain file")
        self.write({BRIEF: None})
        self.write({BRIEF: "\n"})
        self.kept("is empty")
        self.on("rm", "-rq", "docs")
        self.write({"docs": "-> elsewhere"})
        self.kept("docs is no folder")
        self.write({"docs": None})
        self.kept("still holds no brief")
        self.on("push", "-q", "origin", ":" + BRANCH)
        self.kept("origin holds no such branch")
        self.origin.rename(self.w / "away")
        self.kept("origin did not answer")
        self.park(3600, park={"at": None})
        self.kept("carries no time")

    def test_one_card_and_one_end_across_both_deadlines(self):
        self.park(48 * 3600)
        self.assertEqual((self.go(), [c["result"] for c in self.last["cards"]]), ([], ["carded"]))
        card = self.at()["redrive_card"]["rid"]
        self.assertEqual((self.go(10 * DAY - 1), self.go(1), self.go(DAY)), ([], ["noticed"], []), "days 12 and 13")
        self.assertIn("still holds no brief", self.stays()["stays"])
        self.assertEqual(self.go(DAY - 1), [], "a second early")
        self.assertEqual(self.go(1), ["done"])
        e = self.at()
        self.assertEqual((e["state"], e["done_at"], [f for f in ("park", "redrive_card", "redrive_end") if f in e]), ("done", self.clock, []))
        self.assertEqual({f: e["proof"][f] for f in ("road", "code", "tip", "card")},
                         {"road": "superseded", "code": "no-brief", "tip": self.tip, "card": card})
        self.assertEqual((self.go(3600), self.cards), ([], [("queue-parked", "fleet:j0")]))
        it = {"title": "Queue: fleet:j0 parked (queue-parked)", "created_at": "2026-12-24T00:00:00Z", "body": "x (%s) ended on y" % BRANCH}
        self.assertEqual(self.q.card_proof(it, self.store.entries(), [])[0],
                         "its job is done (superseded: 14 days passed and no brief came to its branch)", "the closer says the end on that card")

    def test_no_end_before_its_card_is_out(self):
        self.park(20 * DAY)
        with patch.object(self.q, "logbook_card", lambda *a, **kw: False):
            self.assertEqual((self.go(), [c["result"] for c in self.last["cards"]]), ([], ["failed"]))
        self.assertEqual((self.go(), [c["result"] for c in self.last["cards"]], self.at()["state"]), ([], ["carded"], "parked"))
        self.assertEqual((self.go(), self.go(2 * DAY - 1), self.at()["state"]), (["noticed"], [], "parked"), "a late first look gives notice too")
        self.assertEqual((self.go(1), len(self.cards), self.at()["state"]), (["done"], 1, "done"))

    def peer(self):
        """A second host's clone, its worktree of the branch and that worktree's record folder; and what makes a pass its."""
        peer, wt, here = self.w / "peer", self.w / "peer-wt", self.q.repo_path
        self.git("clone", "-q", str(self.origin), str(peer))
        self.git("-C", str(peer), "worktree", "add", "-q", "-b", BRANCH, str(wt), "origin/" + BRANCH)
        gd = Path(self.git("-C", str(wt), "rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir()

        @contextlib.contextmanager
        def there():
            with patch.object(self.q, "host_name", lambda: "peer"), patch.object(self.q, "repo_path", lambda r: peer if str(r) == str(self.repo) else here(r)):
                yield
        return gd, there

    def test_one_host_s_word_stops_every_host_s_end(self):
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        noticed, (gd, there) = self.at(), self.peer()
        for text, words in (("{", "could not be told"), (json.dumps(self.receipt(intent="Edited.\n")), "could not be told"),
                            (json.dumps(self.receipt()), "a dispatch on this host can restore its brief from a receipt on this host")):
            self.put(noticed)
            (gd / "landing-ready.json").write_text(text)
            with self.subTest(words=words), there():
                self.assertEqual((self.go(), self.go()), (["kept"], []), "once")
                self.assertIn(words, self.at()["redrive_end"]["kept"]["peer"])
        self.clock += 2 * DAY
        self.kept("peer keeps it: a dispatch on this host can restore")
        for _ in range(3):
            self.assertEqual(self.go(9 * DAY), [], "a host asleep for weeks keeps its word")
        self.write({"b.py": "1\n"})   # its receipt is of the commit before: the word stands until that host looks
        self.kept("peer keeps it")
        self.on("push", "-q", "--force", "origin", self.tip + ":" + BRANCH)
        spoken = self.at()
        (gd / "landing-ready.json").unlink()
        self.kept("peer keeps it")
        with there():
            self.assertEqual(self.go(), ["clear"])
        self.assertEqual((self.at()["redrive_end"]["kept"], self.go()), ({"peer": ""}, ["done"]), "that host alone took it back, and no notice began anew")
        self.put(spoken)
        with patch.object(self.q, "retirement_view", lambda cached=False: {"peer": {"retired": True}}):
            self.assertEqual(self.go(), ["done"], "a retired host restores nothing")

    def test_each_host_takes_back_only_its_own_word(self):
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        gd, there = self.peer()
        (gd / "landing-ready.json").write_text(json.dumps(self.receipt()))
        self.log.write_text('{"branch": "%s", ' % BRANCH)   # torn, and read by both hosts here: neither can tell
        self.assertEqual(self.go(), ["kept"])
        with there():
            self.assertEqual(self.go(), ["kept"], "a word given already keeps no other host from its own")
        self.log.unlink()
        self.assertEqual((self.go(2 * DAY), self.go()), (["clear"], []))
        self.assertIn("peer keeps it", self.stays()["stays"])
        self.tip = self.write({"b.py": "1\n"})
        (gd / "landing-ready.json").write_text(json.dumps(self.receipt()))
        with there():
            self.assertEqual(self.go(), [])
        (gd / "landing-ready.json").unlink()
        with there():
            self.assertEqual((self.go(), self.go()), (["clear"], ["noticed"]), "its branch moved on: a notice of the new commit")
        self.assertEqual((self.go(2 * DAY - 1), self.go(1)), ([], ["done"]))

    def test_a_host_that_cannot_tell_says_so_whatever_failed(self):
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        noticed, (gd, there), real = self.at(), self.peer(), self.q.git_in

        def unread(word):
            return patch.object(self.q, "git_in", lambda wt, *a, **kw: (124, "") if word in a else real(wt, *a, **kw))

        def broken(*a):
            raise OSError("no room")
        for name, how, words in (("origin", unread("ls-remote"), "origin did not answer"), ("tree", unread("ls-tree"), "git did not read its branch's tree"),
                                 ("probe", patch.object(self.r, "_restorable", broken), "did not read (OSError)"),
                                 ("clone", patch.object(self.r, "origin_brief", broken), "did not read (OSError)"),
                                 ("copy", patch.object(self.r, "_apart", lambda *a: "another store or key holds this job too"), "a receipt")):
            self.put(noticed)
            (gd / "landing-ready.json").write_text(json.dumps(self.receipt()))
            with self.subTest(name), there(), how:
                self.assertEqual((self.go(), self.go()), (["kept"], []))
                self.assertIn(words, self.at()["redrive_end"]["kept"]["peer"])
            self.assertEqual(self.go(), [])
        (gd / "landing-ready.json").unlink()
        self.clock += 2 * DAY
        self.kept("peer keeps it")
        with there():
            self.assertEqual((self.go(), self.go()), (["clear"], ["done"]), "it can tell again")
        self.put(noticed)
        with patch.object(self.q, "host_name", lambda: "bare"), patch.object(self.q, "repo_path", lambda r: self.w / "none"):
            self.assertEqual(self.go(), [], "a host with no clone has nothing to say")
        with there(), unread("ls-remote"):
            self.assertEqual(self.go(), ["kept"])
        self.assertEqual(self.go(), [])
        with there(), patch.object(self.q, "repo_path", lambda r: self.w / "none"):
            self.assertEqual((self.go(), self.go()), (["clear"], []), "one whose clone is gone since takes its word back")
        self.assertEqual(self.go(), ["done"])

    @unittest.skipIf(os.geteuid() == 0, "root may search any folder")
    def test_a_clone_this_login_may_not_search_is_no_missing_one(self):
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        _, there = self.peer()
        (self.w / "peer").chmod(0)
        self.addCleanup((self.w / "peer").chmod, 0o700)
        with there(), patch.object(Path, "exists", lambda p, **kw: os.path.exists(p)):   # Python 3.14's own
            self.assertEqual(self.go(), ["kept"])
        self.assertIn("did not read (PermissionError)", self.at()["redrive_end"]["kept"]["peer"])

    def test_a_host_that_ran_the_job_must_say_it_holds_nothing(self):
        gd, there = self.peer()
        for ran in ({"ran_on": "Peer"}, {"from": "peer"}, {"history": [{"i": 1, "host": "peer", "cls": "wait"}, {"i": 2, "host": "-", "cls": "wait"}]}):
            self.park(12 * DAY, **ran)
            self.assertEqual((self.go(), self.go(), self.go(9 * DAY)), ([], ["noticed"], []))
            self.kept("it was put or ran on peer, not heard from since the notice of its end")
            asleep = self.at()
            with patch.object(self.q, "retirement_view", lambda cached=False: {"peer": {"retired": True}}):
                self.assertEqual(self.go(), ["done"], "a retired host is not waited for")
            self.put(asleep)
            with there():
                self.switch("dry")
                self.go()
                self.switch("on")
            self.assertEqual(self.go(), [], "a dry pass's look is no word")
            (gd / "landing-ready.json").write_text(json.dumps(self.receipt()))
            with there():
                self.assertEqual((self.go(), self.go()), (["kept"], []))
            self.kept("peer keeps it")
            (gd / "landing-ready.json").unlink()
            with there():
                self.assertEqual((self.go(), self.go()), (["clear"], ["done"]))

    def test_what_the_entry_keeps_names_every_host_that_ran_it(self):
        e = self.job()
        for host in ["peer"] + ["yard%d" % (n % 3) for n in range(self.q.HISTORY_KEEP + 9)]:
            self.q._attempt(dict(e, running_on=host), {}, "failed", "wait", "busy", self.clock)
            e["running_on"] = host
            self.q._attempt(e, {}, "failed", "wait", "busy", self.clock)
        self.assertEqual((len(e["history"]), self.r.named_hosts(self.q, e)[0]), (self.q.HISTORY_KEEP, {"peer", "yard0", "yard1", "yard2"}))
        self.assertEqual([a["i"] for a in e["history"]][1:], list(range(e["history"][-1]["i"] - self.q.HISTORY_KEEP + 2, e["history"][-1]["i"] + 1)))
        self.assertEqual(self.r.named_hosts(self.q, {"from": "dock-codex"}), (set(), set()), "a builder's put holds nothing up")

    def test_a_host_s_word_says_what_holds_now(self):
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        gd, there = self.peer()
        for text, words in (("{", "does not read"), (json.dumps(self.receipt()), "restore its brief from a receipt on this host")):
            (gd / "landing-ready.json").write_text(text)
            with there():
                self.assertEqual((self.go(), self.go()), (["kept"], []))
            self.kept(words)

    def test_a_record_in_another_branch_s_worktree_restores_nothing(self):
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        gd, there = self.peer()
        for name, got in (("landing-ready.json", self.receipt()), ("build-review.json", {"branch": BRANCH, "preparation": self.receipt()})):
            (gd / name).write_text(json.dumps(got))
            with there():
                self.assertEqual(self.go(), ["kept"])
                self.git("-C", str(self.w / "peer-wt"), "checkout", "-q", "-b", "claude/laptop/2026-12-24-other")
                self.assertEqual(self.go(), ["clear"], "restore-brief reads the branch's own worktree alone")
                self.git("-C", str(self.w / "peer-wt"), "checkout", "-q", BRANCH)
                self.git("-C", str(self.w / "peer-wt"), "branch", "-q", "-D", "claude/laptop/2026-12-24-other")
                self.assertEqual(self.go(), ["kept"])
            (gd / name).unlink()
            with there():
                self.assertEqual(self.go(), ["clear"])

    def test_a_clone_with_no_origin_says_what_it_holds_itself(self):
        self.park(12 * DAY, ran_on="peer")
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        gd, there = self.peer()
        wt = str(self.w / "peer-wt")
        self.git("-C", wt, "remote", "remove", "origin")
        with there():
            (gd / "landing-ready.json").write_text(json.dumps(self.receipt()))
            self.assertEqual(self.go(), ["kept"])
            self.assertIn("a receipt on this host", self.at()["redrive_end"]["kept"]["peer"])
            (gd / "landing-ready.json").unlink()
            self.assertEqual(self.go(), ["clear"])
            (self.w / "peer-wt" / BRIEF).parent.mkdir(parents=True, exist_ok=True)
            (self.w / "peer-wt" / BRIEF).write_text("Only here.\n")
            self.git("-C", wt, "add", "-A")
            self.git("-C", wt, "commit", "-qm", "a brief")
            self.assertEqual(self.go(), ["kept"])
            self.assertIn("this host's copy of its branch", self.at()["redrive_end"]["kept"]["peer"])
            self.git("-C", wt, "checkout", "-q", "--detach")
            self.git("-C", wt, "branch", "-q", "-D", BRANCH)
            self.assertEqual((self.go(), self.go()), (["clear"], []), "no copy at all; and it ends nothing itself")
        self.assertEqual(self.go(2 * DAY), ["done"])

    def test_a_dry_pass_says_a_notice_is_one(self):
        self.park(12 * DAY)
        self.assertEqual(self.go(), [])
        self.switch("dry")
        for _ in range(2):
            self.assertEqual((self.go(600), self.last["moves"][0]["why"][:33]), (["dry"], "notice, two days before its end: "))
        self.assertIn("expire: notice, two days before its end: no brief came", self.stays()["proposal"])
        self.switch("on")
        self.assertEqual(self.go(), ["noticed"])
        self.clock += 2 * DAY
        self.switch("dry")
        self.assertEqual((self.go(), self.last["moves"][0]["why"][:19]), (["dry"], "no brief came to it"))

    def test_a_used_cap_keeps_no_host_from_its_word(self):
        self.park(12 * DAY)
        self.assertEqual((self.go(), self.go()), ([], ["noticed"]))
        gd, there = self.peer()
        (gd / "landing-ready.json").write_text(json.dumps(self.receipt()))
        with there(), patch.object(self.q, "queue_limit", lambda n, real=self.q.queue_limit: 0 if n == self.r.PER_PASS else real(n)):
            self.assertEqual((self.go(), self.go()), (["kept"], []))
            self.assertEqual(self.last["left"], 1)

    def test_a_job_that_ran_on_a_builder_is_not_ended(self):
        self.due()
        was = self.at()
        for more in ({"ran_on": "dock-codex"}, {"history": [{"i": 1, "host": "dock-codex", "cls": "wait"}]}):
            self.put(dict(was, **more))
            self.kept("it ran on dock-codex, whose own clone no pass reads")
        self.put(dict(was, ran_on="dock-codex", park=dict(was["park"], by="dock-codex"), redrive_card=dict(
            was["redrive_card"], park=dict(was["redrive_card"]["park"])), redrive_end=was["redrive_end"]))
        self.assertEqual(self.go(), ["done"], "the builder that parked it looked itself")

    def test_a_brief_on_origin_leaves_the_wake_s_own_reason(self):
        self.due()
        self.write({BRIEF: "Build it.\n"})
        self.put(dict(self.at(), woke_n=self.q.hold_mod().WAKE_MAX))
        self.kept("its wakes are spent")

    def test_this_host_s_copy_of_the_branch_is_judged_as_a_dispatch_takes_it(self):
        def copy(at):
            self.git("-C", str(self.repo), "update-ref", "refs/heads/" + BRANCH, at)
        self.due()
        with_brief = self.write({BRIEF: "Build it.\n"})
        self.git("-C", str(self.repo), "fetch", "-q", "origin", BRANCH)
        self.on("reset", "-q", "--hard", self.tip)
        self.on("push", "-q", "--force", "origin", "HEAD")
        copy(with_brief)
        self.held("from this host's copy of its branch")
        ahead = self.write({"b.py": "1\n"}, push=False)
        self.git("-C", str(self.repo), "fetch", "-q", str(self.author), "HEAD")
        copy(ahead)
        self.log.write_text(json.dumps({"project": "shop", "branch": BRANCH, "ended": 5, "preparation": self.receipt(tip=ahead)}) + "\n")
        self.held("from the log's newest build")   # a preparation of a commit origin lacks
        self.log.unlink()
        copy(self.raw)
        self.held("went its own way")
        self.on("reset", "-q", "--hard", self.base)
        self.write({"a.py": "3\n"})   # curated over WITH_BRIEF, which this host saw origin hold: a dispatch resets such a copy
        copy(with_brief)
        self.assertEqual(self.go(), ["noticed"])
        self.on("reset", "-q", "--hard", with_brief)
        self.tip = self.write({BRIEF: None, "c.py": "1\n"})   # origin went on past WITH_BRIEF and dropped it
        copy(self.base)
        self.assertEqual((self.go(), self.go(2 * DAY), self.go(2 * DAY)), ([], ["noticed"], ["done"]), "a copy behind origin holds nothing of its own")

    def test_what_could_restore_the_brief_keeps_the_park(self):
        self.due()
        sha, wt = self.tip, self.w / "wt"
        self.lr.publish_intent(self.author, self.receipt())
        was = self.refs()
        self.held("can restore its brief from the intent origin holds")
        self.assertEqual((self.git("-C", str(self.origin), "rev-parse", BRANCH), self.refs()), (sha, was), "the branch stood, and nothing was adopted")
        self.on("push", "-q", "origin", ":refs/build-intent/" + BRANCH)
        self.git("-C", str(self.repo), "worktree", "add", "-q", "-b", BRANCH, str(wt), self.base)
        gd = Path(self.git("-C", str(wt), "rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir()
        for path, text, words in (
                (gd / "landing-ready.json", self.receipt(), "from a receipt on this host"),
                (gd / "build-review.json", {"branch": BRANCH, "preparation": self.receipt()}, "from a loop's record on this host"),
                (self.log, {"project": "shop", "branch": BRANCH, "ended": 5, "preparation": self.receipt()}, "from the log's newest build"),
                (gd / "landing-ready.json", self.receipt(intent="Edited.\n"), "could not be told"),
                (gd / "landing-ready.json", "{", "could not be told"), (self.log, '{"branch": "%s", ' % BRANCH, "could not be told"),
                (self.log, '{"branch": "%s' % BRANCH[:-2], "could not be told"), (self.log, None, "could not be told")):   # a log whose folder is away
            path.symlink_to(self.w / "away" / "log") if text is None else path.write_text(text if isinstance(text, str) else json.dumps(text) + "\n")
            with self.subTest(words=words, path=path.name):
                self.held(words)
            path.unlink()
        # a stopped rebase detaches the worktree's HEAD, and hides neither what it holds nor what does not read
        self.git("-C", str(wt), "checkout", "-q", "--detach")
        (gd / "build-review.json").write_text(json.dumps({"branch": BRANCH, "preparation": self.receipt()}))
        self.held("from a loop's record on this host")
        (gd / "build-review.json").unlink()
        (gd / "landing-ready.json").write_text("{")
        (gd.parent / "rebase-merge").mkdir()
        (gd.parent / "rebase-merge" / "head-name").write_text("refs/heads/%s\n" % BRANCH)
        self.held("could not be told")
        (gd.parent.parent / ".DS_Store").write_text("")   # no worktree
        self.log.write_text('{"branch": "%s-2", "end' % BRANCH)   # torn, of a branch whose name starts as this one's
        # an older loop's, whose tip the branch no longer holds, restores nothing: a stale receipt hides no live intent
        (gd / "landing-ready.json").write_text(json.dumps(self.receipt(tip="f" * 40)))
        self.lr.publish_intent(self.author, self.receipt())
        self.held("from the intent origin holds")
        self.on("push", "-q", "origin", ":refs/build-intent/" + BRANCH)
        self.assertEqual(self.go(), ["done"], "none of them left")

    def test_a_valid_review_keeps_it_and_an_unclear_one_too(self):
        good = {"sha256": hashlib.sha256(b"Build it.\n").hexdigest()}
        review = TOPIC + ".review"
        self.due()   # what follows moves its branch on: a word stands against the end at any commit
        self.write({BRIEF: "Build it.\n", review: json.dumps(good)})
        self.write({BRIEF: None})
        self.held("from its review on the branch")
        self.write({review: "{"})
        self.held("its review does not read")
        self.write({review: json.dumps(good), "docs/handoff/2026-12-22-sail.review": json.dumps(good)})
        self.held("two reviews")
        self.write({review: json.dumps({"sha256": "0" * 64}), "docs/handoff/2026-12-22-sail.review": None})
        self.assertEqual((self.go(), self.go(2 * DAY)), (["noticed"], ["done"]), "a review of other bytes restores nothing")

    def test_an_intent_nobody_can_read_keeps_it(self):
        self.due()
        self.on("push", "-q", "origin", "%s:refs/build-intent/%s" % (self.tip, BRANCH))   # a commit that is no intent
        self.held("published intent does not read")
        self.on("push", "-q", "origin", ":refs/build-intent/" + BRANCH)
        with patch.object(self.r, "_restorable", lambda *a: (None, "its time ran out")):
            self.held("could not be told (its time ran out)")
        popen, held, was = subprocess.Popen, [], self.at()

        def slow(cmd, **kw):
            if "restorable" not in cmd:
                return popen(cmd, **kw)
            held.append(popen(["sh", "-c", "sleep 600 & wait"], **kw))
            return held[-1]
        with patch.object(self.r, "SOURCE_S", 0), patch.object(subprocess, "Popen", slow):
            self.assertEqual(self.go(), ["kept"])
        self.assertIn("its time ran out", self.at()["redrive_end"]["kept"][self.q.host_name()])
        self.put(was)
        self.assertTrue(held and held[0].poll() is not None and self.at()["state"] == "parked", "one that never ends is ended, with what it started")
        self.git("-C", str(self.repo), "fetch", "-q", "--depth=1", "origin", BRANCH)
        self.held("history is cut")

    def test_what_comes_between_the_proof_and_the_write_keeps_it(self):
        self.due()
        real, was, late = self.r.brief_gone, self.at(), []

        def then(do):
            """The pass's first proof, then DO, before its second look."""
            def prove(*a):
                got = real(*a)
                if not late:
                    late.append(do())
                return got
            late.clear()
            return patch.dict(self.r.HANDLERS, {"no-brief": (self.r.Handler(self.r.END, prove),)})
        with then(lambda: self.lr.publish_intent(self.author, self.receipt())):
            self.assertEqual(self.go(), ["held: a dispatch can restore its brief from the intent origin holds"])
        self.on("push", "-q", "origin", ":refs/build-intent/" + BRANCH)
        with then(lambda: self.write({"b.py": "1\n"})):
            self.assertEqual(self.go(), ["held: its branch moved"])
        with then(lambda: self.switch("off")):
            self.fresh()
            self.assertEqual(self.r.run(self.ns())["held"], "wharf-runs/redrive changed")
        self.assertEqual(self.at(), was)
        self.switch("on")
        real_commit = self.r.commit

        def raced(q, s, op, dry=False):
            self.put(dict(was, state="queued", park=None, put_at=self.clock))
            return real_commit(q, s, op, dry)
        with patch.object(self.r, "commit", raced):
            self.assertEqual(self.go(), ["moved"])
        self.assertEqual(self.at()["state"], "queued", "a put of the same moment wins")

    def test_held_work_and_a_switched_off_pass_end_nothing(self):
        self.due()
        was = self.at()
        for more, words in (({"running_on": "buildbox"}, "may still be live"), ({"vendor_snapshot": {"ref": "refs/wip/x", "sha": "b" * 40}}, "holds work"),
                            ({"host": "buildbox", "pinned_why": "held work"}, "holds work"), ({"next": {"id": "n"}}, "another put")):
            with self.subTest(words=words):
                self.put(dict(was, **more))
                self.kept(words)
        self.put(was)
        self.switch("dry")
        self.assertEqual((self.go(), self.at()), (["dry"], was))
        self.switch("off")
        self.assertIn("is off", self.r.run(self.ns())["held"])
        self.assertEqual(self.at(), was)


if __name__ == "__main__":
    unittest.main()

"""One idea's attempt, cut and raced at each outside write (idea-start S8), registered by test_backlog_start's runner. Real git
with an origin of its own, the real row, brief and grant rules; pickup, dispatch, the queue and GitHub are stand-ins, and one
case asks the real pickup for its seed."""
import json
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch

PICKUP = Path(__file__).resolve().parents[2] / "wharf-runs/bin/pickup"


class Cut(BaseException):
    """The starter dies here: nothing after this call ran."""


def cases(base):
    import backlog_attempt as at
    import backlog_course as c
    import backlog_rows as rows
    import test_backlog as fixtures
    b, st = fixtures.b, at.st
    SLUG = at.gh_prs.origin_slug

    class Attempts(unittest.TestCase):
        setUpClass = classmethod(base.setUpClass.__func__)
        tearDownClass = classmethod(base.tearDownClass.__func__)
        idea = base.idea

        def setUp(self):
            base.setUp(self)
            (self.repo / ".git").rmdir()
            (self.root / "gitconfig").write_text("[user]\nname = T\nemail = t\n[init]\ndefaultBranch = main\n")
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "DISPATCH_", "CLAUDE", "PLAN_NO_GH"))}
            env.update(GIT_CONFIG_GLOBAL=str(self.root / "gitconfig"), GIT_CONFIG_SYSTEM=os.devnull, CLAUDE_REPOS_JSON=os.environ["CLAUDE_REPOS_JSON"])
            self.i, self.act = self.idea()
            self.i["way_usd"] = {"build": 20.0}
            self.receipts, self.pulls, self.calls, self.cut, self.reply, self.down = {}, [], [], None, None, False
            self.blips = 0
            for p in (patch.dict(os.environ, env, clear=True), patch.object(b, "peer_read", side_effect=lambda *a, **kw: [self.act]),
                      patch.object(st, "run_tool", self.tool), patch.object(at.gh_prs, "origin_slug", return_value="x/demo"),
                      patch.object(at.gh_prs, "listed", side_effect=lambda *a, **kw: self.pulls)):
                p.start()
                self.addCleanup(p.stop)
            self.origin = self.root / "origin.git"
            self.git("init", "-q")
            self.git("add", "-A")
            self.git("commit", "-qm", "i")
            subprocess.run(["git", "clone", "-q", "--bare", str(self.repo), str(self.origin)], check=True)
            self.git("remote", "add", "origin", str(self.origin))
            self.n = self.i["identity"]
            c.save({"version": 2, "numbers": {}, "next_id": 1, "words": {}, "asked": {}, "cards": [], "ideas": {}})
            self.on("propose", revision=rows.revision(self.i))
            self.go()

        def git(self, *args, at=None, text=None):
            return subprocess.run(["git", "-C", str(at or self.repo), *args], check=True, capture_output=True, text=True, input=text).stdout.strip()

        def on(self, event, **kw):
            state = c.load()
            rows.transition(state, self.n, dict(dict(at=time.time()), event=event, **kw))
            c.save(state)

        def go(self, by="course", ident="go-1"):
            self.on("choose", id=ident, by=by, choice="go", offer=self.row["offer"])

        @property
        def row(self):
            return c.load()["ideas"][self.n]

        # ---- the stand-ins: each does its work, or dies before or after it, or loses its reply

        def tool(self, name, args, env, cwd=None):
            verb = args[1] if name == "dispatch-queue" else name
            self.calls.append((verb, st.checked([name, *args])))
            self.assertEqual(cwd, str(self.repo), "asked from the home's checkout, outside any scope it is not in")
            self.assertEqual(env["REGATTA_UNATTENDED"], "1")
            with c.locked(wait=False):   # no call runs under the Course lock
                pass
            if self.cut == ("before", verb):
                raise Cut
            out = getattr(self, "do_" + verb)(args)
            if self.cut == ("after", verb):
                raise Cut
            return (124, "") if self.reply == ("lost", verb) else out

        def do_pickup(self, args):
            topic, text = args[1], Path(args[3]).read_text()
            self.seen_at_seed = self.row
            if self.reply == ("none", "pickup"):
                return 2, ""
            branch = "claude/testhost/2027-01-01-" + topic
            blob = self.git("hash-object", "-w", "--stdin", text='Work: {"v":1}\n' + text)
            self.git("read-tree", "HEAD")
            if self.reply == ("extra", "pickup"):
                self.git("update-index", "--add", "--cacheinfo", "100644,%s,docs/other.md" % blob)
            for place in ("handoff", "blueprints"):
                self.git("update-index", "--add", "--cacheinfo", "100644,%s,docs/%s/2027-01-01-%s.md" % (blob, place, topic))
            tip = self.git("commit-tree", self.git("write-tree"), "-p", "HEAD", "-m", "Seed: " + topic)
            self.git("read-tree", "HEAD")
            self.git("update-ref", "refs/heads/" + branch, tip)
            if self.reply != ("local", "pickup"):
                self.git("push", "-q", "origin", branch)
            return 0, "seeded %s in demo\n" % branch

        def put(self, attempt, branch, tip, authority="grant", grant_id="0" * 32):
            self.receipts[attempt] = dict(version=1, destination="demo", attempt=attempt, idea_key=self.i["key"], state="admitted", branch=branch,
                                          seed_tip=tip, job_id="j%d" % len(self.receipts), entry_id="e", authority=authority,
                                          grant_id=grant_id if authority == "grant" else None, admitted_at=1, admitted_by="testhost")

        def do_dispatch(self, args):
            a = self.row["attempts"][-1]
            self.assertEqual(args[:4], [a["branch"], "--repo", str(self.repo), "--queue-only"])
            grant = json.loads(args[args.index("--idea-grant") + 1])
            self.assertEqual((grant, args[-2:]), (a["queue_grant"], ["--seed-tip", a["tip"]]), "on disk before the put")
            rules = b.load_peer("idea_receipts.py")
            self.assertEqual(rules.grant_refusal(self.c.CONFIG, grant, destination="demo", attempt=a["id"], branch=a["branch"],
                                                 seed_tip=a["tip"], at=int(time.time())), "")
            if self.reply == ("none", "dispatch") or a["id"] in self.receipts:
                return 2, ""
            self.put(a["id"], a["branch"], a["tip"], grant_id=grant["grant_id"])
            return 0, "queued\n"

        def do_read(self, args):
            attempt = args[args.index("--attempt") + 1]
            got = self.receipts.get(attempt)
            if self.blips:
                self.blips -= 1
                return 4, "{}"
            return (4, "{}") if self.down else (0, json.dumps(dict(state=got["state"] if got else "absent", destination="demo", attempt=attempt, idea_receipt=got)))

        def do_close(self, args):
            attempt = args[args.index("--attempt") + 1]
            a = self.row["attempts"][-1]
            self.assertEqual(args[args.index("--attempt") + 2:], ["--branch", a["branch"], "--seed-tip", a["tip"]] if a["branch"] else [])
            if self.reply == ("taken", "close"):   # a person takes the seed up just before the seal
                self.take_up()
            if not self.down:
                self.receipts.setdefault(attempt, dict(attempt=attempt, state="sealed", job_id=None, why="unused"))
            return self.do_read(args)

        # ---- the road, as S10's pass will take it

        def begin(self):
            got, why = at.begin(self.i)
            self.assertIsNone(why)
            return got

        def seeded(self):
            got = self.begin()
            branch, why = at.seed(self.n, got["attempt"], got["text"])
            self.assertIsNone(why)
            return got["attempt"], branch

        def whole(self):
            got = self.begin()
            if at.seed(self.n, got["attempt"], got["text"])[0]:
                return at.send(self.n, got["attempt"], time.time() + 3600)
            return at.settle(self.n)

        def count(self, verb):
            return sum(v == verb for v, _ in self.calls)

        def take_up(self, name="taken"):
            branch = self.git("for-each-ref", "--format=%(refname:short)", "refs/heads/claude/")
            self.git("worktree", "add", "-q", str(self.root / name), branch)

        def kept(self, tries=1):
            """The attempt is closed for good, its charge is back, and the tapped Go stands for another one."""
            row = self.row
            self.assertEqual((row["state"], row["grant"]["choice"], [a["state"] for a in row["attempts"]]), ("refused", "go", ["sealed"] * tries))

        def test_each_write_finds_its_facts_on_disk(self):
            self.assertEqual(self.whole(), ("started", None))
            a, before = self.row["attempts"][0], self.seen_at_seed["attempts"][0]
            self.assertEqual((self.seen_at_seed["state"], before["state"], before["branch"], before["queue_grant"]), ("starting", "open", None, None))
            self.assertEqual([before[k] for k in ("id", "usd", "lines", "home")], [a["id"], 20.0, 200, "demo"])
            self.assertRegex(a["id"], r"^bl-idea-v1-%s-[0-9a-f]{12}$" % self.i["key"][5:])
            self.assertEqual((before["grant"]["choice"], a["branch"], a["job"]), ("go", "claude/testhost/2027-01-01-" + a["id"], "j0"))
            self.assertEqual(a["tip"], self.git("rev-parse", "refs/heads/" + a["branch"], at=self.origin))
            self.assertEqual([v for v, _ in self.calls], ["pickup", "read", "dispatch", "read"])
            self.assertNotIn("canary", json.dumps(c.load()) + str(self.calls), "no word of the note is kept or put on a command line")
            self.assertFalse(st.state("backlog-started.json").exists(), "the bugs' record and their retry road hold no idea")

        def test_a_cut_at_any_call_starts_one_job_or_keeps_the_go(self):
            for cut, seeds, puts in ((("before", "pickup"), 0, 0), (("after", "pickup"), 1, 0), (("before", "dispatch"), 1, 0), (("after", "dispatch"), 1, 1)):
                with self.subTest(cut=cut):
                    self.setUp()
                    self.cut = cut
                    with self.assertRaises(Cut):
                        self.whole()
                    self.assertEqual(self.row["state"], "starting", "its charge stands until the queue answers")
                    self.cut, self.down = None, True
                    self.assertEqual(at.settle(self.n), ("starting", at.UNREAD))
                    self.down = False
                    refs = self.git("for-each-ref", "refs/heads/claude/", at=self.origin)
                    self.assertEqual(at.settle(self.n), ("started" if puts else "refused", None))
                    self.assertEqual((self.git("for-each-ref", "refs/heads/claude/", at=self.origin), bool(refs)), (refs, bool(seeds)), "the seed stays as it is")
                    self.assertEqual(at.settle(self.n)[1], None, "settled once")
                    if puts:
                        continue
                    self.kept()
                    self.on("retry")
                    self.assertEqual(self.whole(), ("started", None))
                    first, second = self.row["attempts"]
                    self.assertNotEqual(first["id"], second["id"])
                    self.assertEqual([r["state"] for r in self.receipts.values()], ["sealed", "admitted"])

        def test_a_lost_reply_is_read_back_and_never_sent_again(self):
            for reply, state, calls in ((("lost", "pickup"), "started", (1, 1)), (("lost", "dispatch"), "started", (1, 1)),
                                        (("none", "dispatch"), "refused", (1, 1)), (("none", "pickup"), "refused", (1, 0))):
                with self.subTest(reply=reply):
                    self.setUp()
                    self.reply = reply
                    self.assertEqual(self.whole(), (state, None))
                    self.assertEqual((self.count("pickup"), self.count("dispatch")), calls)

        def test_an_unread_queue_keeps_the_charge_until_it_reads(self):
            attempt, _ = self.seeded()
            self.down = True
            self.assertEqual(at.send(self.n, attempt, time.time() + 60), ("starting", at.UNREAD))
            self.assertEqual((self.count("dispatch"), self.count("close"), self.row["attempts"][0]["queue_grant"]), (0, 0, None))
            self.down = False
            for bad in ("", "[]", '{"state": "absent"}', json.dumps(dict(state="sealed", attempt=attempt, idea_receipt=None)),
                        json.dumps(dict(state="admitted", attempt=attempt, idea_receipt=dict(attempt=attempt, state="admitted")))):
                with self.subTest(answer=bad), patch.object(self, "do_read", return_value=(0, bad)):
                    self.assertEqual(at.settle(self.n), ("starting", at.UNREAD))
            self.assertEqual(at.settle(self.n), ("refused", None))

        def test_one_unread_answer_closes_no_good_seed(self):
            attempt, _ = self.seeded()
            self.blips = 1
            self.assertEqual(at.send(self.n, attempt, time.time() + 60), ("starting", at.UNREAD))
            self.assertEqual((self.count("dispatch"), self.count("close")), (0, 0))
            self.assertEqual(at.send(self.n, attempt, time.time() + 60), ("started", None))

        def test_a_second_send_uses_the_kept_grant(self):
            attempt, _ = self.seeded()
            self.cut = ("before", "dispatch")
            with self.assertRaises(Cut):
                at.send(self.n, attempt, time.time() + 3600)
            kept, self.cut = self.row["attempts"][0]["queue_grant"], None
            self.assertEqual(at.send(self.n, attempt, time.time() + 9999), ("started", None))
            self.assertEqual(self.row["attempts"][0]["queue_grant"], kept)

        def test_a_tapped_way_is_charged_and_briefed_as_itself(self):
            self.i, self.act = self.idea(size="l")
            self.i["way_usd"] = {"build": 90.0, "first-step": 17.5}
            self.n = self.i["identity"]
            state = c.load()
            state["ideas"] = {}
            c.save(state)
            self.on("propose", revision=rows.revision(self.i))
            self.on("choose", id="way-1", by="course", choice="way:first-step", offer=self.row["offer"])
            got = self.begin()
            a = self.row["attempts"][0]
            self.assertEqual((a["usd"], a["lines"], a["brief"]), (17.5, 299, at.digest(got["text"])))
            self.assertTrue(got["text"].startswith("Task: %s idea " % at.ib.WAYS["first-step"][0]))

        def test_a_local_only_seed_is_never_sent(self):
            self.reply = ("local", "pickup")
            got = self.begin()
            self.assertEqual(at.seed(self.n, got["attempt"], got["text"]), (None, "its seed did not reach origin"))
            self.assertEqual(at.send(self.n, got["attempt"], time.time() + 60), (None, "this attempt has no seed to send"))
            self.assertEqual((self.count("dispatch"), at.settle(self.n)), (0, ("refused", None)))
            self.kept()

        def moved(self, where):
            """A second commit on the seed, in this clone, on origin or on both."""
            name = self.git("for-each-ref", "--format=%(refname)", "refs/heads/claude/")
            tip = self.git("commit-tree", name + "^{tree}", "-p", name, "-m", "work")
            if where != "here":
                self.git("push", "-q", "origin", tip + ":" + name)
            if where == "origin":
                self.git("update-ref", name.replace("refs/heads/", "refs/remotes/origin/"), name)
            if where != "origin":
                self.git("update-ref", name, tip)

        def on_top(self, *how):
            """One commit on the seed in a worktree, under a name that is not the seed's."""
            tree = self.root / "mine"
            self.git("worktree", "add", "-q", *how, str(tree), self.git("for-each-ref", "--format=%(objectname)", "refs/heads/claude/"))
            self.git("commit", "-q", "--allow-empty", "-m", "work", at=tree)

        def rebased(self, *how):
            """That work, rebased onto a main that moved: no commit of it descends from the seed's tip."""
            self.on_top(*how)
            self.git("commit", "-q", "--allow-empty", "-m", "main moved")
            self.git("rebase", "-q", "main", at=self.root / "mine")

        def rewritten(self, squash):
            """The seed's own commit reworded, or squashed with the work, its brief kept: no commit has its message."""
            self.on_top("-b", "claude/testhost/2027-01-02-mine")
            self.git("reset", "-q", "--soft", "HEAD~2" if squash else "HEAD~1", at=self.root / "mine")
            self.git("commit", "-q", *([] if squash else ["--amend"]), "-m", "a chart", at=self.root / "mine")

        def unread(self, head):
            """Work on the seed in a detached worktree whose HEAD git no longer reads, or under a folder of refs that does not open."""
            self.on_top("--detach")
            if head:
                (self.repo / ".git/worktrees/mine/HEAD").write_text("")
                return
            self.git("update-ref", "refs/heads/shut/mine", self.git("rev-parse", "HEAD", at=self.root / "mine"))
            self.git("worktree", "remove", "--force", str(self.root / "mine"))
            shut = self.repo / ".git/refs/heads/shut"
            shut.chmod(0)
            self.addCleanup(shut.chmod, 0o755)

        def rebased_alone(self):
            """The seed lost everywhere but under another name, rebased, with no worktree."""
            self.rebased("-b", "claude/testhost/2027-01-02-mine")
            self.git("worktree", "remove", str(self.root / "mine"))
            self.gone(True)

        def gone(self, whole):
            name = self.git("for-each-ref", "--format=%(refname)", "refs/heads/claude/*/*bl-idea*")
            self.assertNotIn("\n", name or "\n")
            self.git("update-ref", "-d", name, at=self.origin)
            if whole:
                self.git("update-ref", "-d", name)
                self.git("update-ref", "-d", name.replace("refs/heads/", "refs/remotes/origin/"))

        def pull(self, **kw):
            self.pulls = [dict(number=1, headRefName=self.git("for-each-ref", "--format=%(refname:short)", "refs/heads/claude/"),
                               createdAt="2027-01-01T00:00:00Z", **kw)]

        def archived(self):
            self.git("update-ref", "refs/archive/" + self.git("for-each-ref", "--format=%(refname:short)", "refs/heads/claude/"), "HEAD")

        def test_a_seed_someone_took_is_neither_sent_nor_closed(self):
            taken = {"a worktree": self.take_up, "a pull request": self.pull, "another copy": self.archived, "left origin": lambda: self.gone(False)}
            taken.update({"a commit " + w: lambda w=w: self.moved(w) for w in ("here", "origin", "both")})
            taken.update({"a branch on top": lambda: self.on_top("-b", "claude/testhost/2027-01-02-mine"), "a detached commit on top": lambda: self.on_top("--detach"),
                          "another branch at its tip": lambda: self.git("branch", "mine", self.git("for-each-ref", "--format=%(objectname)", "refs/heads/claude/"))})
            taken.update({"a rebased branch": lambda: self.rebased("-b", "claude/testhost/2027-01-02-mine"), "a rebased detached commit": lambda: self.rebased("--detach"),
                          "a rebased branch alone": self.rebased_alone, "a reworded seed": lambda: self.rewritten(False), "a squashed seed": lambda: self.rewritten(True),
                          "a worktree that does not read": lambda: self.unread(True)})
            if os.geteuid():
                taken["refs that do not read"] = lambda: self.unread(False)
            taken["a worktree on its commit"] = lambda: self.git("worktree", "add", "-q", "--detach", str(self.root / "loose"),
                                                                 self.git("for-each-ref", "--format=%(objectname)", "refs/heads/claude/"))
            for bound in (True, False):   # with its branch on the row, and with the reply of its seed still lost
                for name, take in [*taken.items(), *([("gone everywhere", lambda: self.gone(True))] if bound else [])]:
                    with self.subTest(taken=name, bound=bound):
                        self.setUp()
                        if bound:
                            attempt, _ = self.seeded()
                        else:
                            self.cut = ("after", "pickup")
                            with self.assertRaises(Cut):
                                self.whole()
                            self.cut = None
                        take()
                        refs = self.git("for-each-ref")
                        for _ in range(2):
                            state, why = at.send(self.n, attempt, time.time() + 60) if bound else at.settle(self.n)
                            self.assertEqual(state, "starting")
                            self.assertNotIn("bl-idea", why)
                        self.assertEqual((self.count("dispatch"), self.count("close"), self.receipts, self.git("for-each-ref")), (0, 0, {}, refs))

        def test_a_seed_taken_as_it_is_sealed_stays_unsettled(self):
            self.seeded()
            self.reply = ("taken", "close")
            self.assertEqual(at.settle(self.n), ("starting", "a worktree holds its seed"))
            self.assertEqual([r["state"] for r in self.receipts.values()], ["sealed"])
            self.git("worktree", "remove", str(self.root / "taken"))
            self.assertEqual((at.settle(self.n), self.count("close")), (("refused", None), 1))
            self.kept()

        def test_a_manual_claim_is_the_one_job(self):
            attempt, branch = self.seeded()
            self.put(attempt, branch, self.row["attempts"][0]["tip"], authority="manual")
            self.take_up()
            self.assertEqual(at.send(self.n, attempt, time.time() + 60), ("started", None))
            self.assertEqual((self.count("dispatch"), self.row["attempts"][0]["job"]), (0, "j0"))
            self.setUp()   # queued by hand before its branch was bound: the receipt binds it
            self.cut = ("after", "pickup")
            with self.assertRaises(Cut):
                self.whole()
            branch, tip = self.git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads/claude/").split()
            self.put(self.row["attempt"], branch, tip, authority="manual")
            self.assertEqual(at.settle(self.n), ("started", None))
            a = self.row["attempts"][0]
            self.assertEqual((a["branch"], a["tip"], a["job"], a["queue_grant"]), (branch, tip, "j0", None))
            self.setUp()   # taken by hand, run and over before this pass looked: admitted, and its end is not lost
            attempt, branch = self.seeded()
            self.put(attempt, branch, self.row["attempts"][0]["tip"], authority="manual")
            self.receipts[attempt]["state"] = "terminal"
            self.assertEqual((at.settle(self.n), self.row["attempts"][0]["state"]), (("started", None), "admitted"))

        def test_a_stop_during_the_seed_sends_nothing(self):
            attempt, _ = self.seeded()
            self.on("stop", kind="hold", id="stop-1")
            self.assertEqual((at.send(self.n, attempt, time.time() + 60), self.count("dispatch")), (("held", None), 0))
            self.assertIsNone(self.row.get("grant"))

        def test_an_edit_during_the_seed_sends_nothing_and_asks_again(self):
            attempt, _ = self.seeded()
            self.on("propose", revision=dict(rows.revision(self.i), binding="2" * 64))
            self.assertEqual((at.send(self.n, attempt, time.time() + 60), self.count("dispatch")), (("refused", None), 0))
            self.assertIsNone(self.row.get("grant"))

        def test_a_third_sealed_attempt_asks_again(self):
            self.reply = ("none", "dispatch")
            for n in range(1, 4):
                self.assertEqual(self.whole(), ("refused", None))
                self.assertEqual("grant" in self.row, n < 3)
                if n < 3:
                    self.kept(n)
                    self.on("retry")
            self.assertEqual(at.begin(self.i), (None, "no Go stands on it"))

        def test_what_may_not_begin_leaves_the_row_alone(self):
            go, before = self.i, c.load()
            for i, says in ((dict(go, way_usd={}), "estimate"), (dict(go, way_usd={"build": 0}), "estimate"), (dict(go, size="m", proposal=dict(go["proposal"], size="m")), "changed"),
                            (dict(go, identity="f" * 64), "no Go")):
                with self.subTest(says=says):
                    got, why = at.begin(i)
                    self.assertIn(says, why)
                    self.assertIsNone(got)
            with patch.dict(self.reg["repos"], demo=dict(published=True)):
                self.assertIn("public", at.begin(go)[1])
            self.assertEqual(c.load(), before)
            self.git("remote", "set-url", "origin", "git@work-alias:x/demo.git")
            with patch.object(at.gh_prs, "origin_slug", SLUG):
                self.assertIn("not read as a GitHub repo", at.begin(go)[1])
            for name, text in (("no-workflow", ""), ("workflow.json", "{}"), ("workflow.json", '\ufeff{"checkpoint": true}')):   # pickup takes no BOM
                flag = self.repo / ".claude" / name
                was = flag.read_text() if flag.exists() else None
                flag.write_text(text)
                self.assertIn("worktree workflow", at.begin(go)[1])
                flag.unlink() if was is None else flag.write_text(was)
            real = at.ib.prepare
            def another(*a):   # released and answered again while the brief was made: another Go
                self.on("stop", kind="hold", id="off-1")
                self.on("release", by="course", id="on-1", at=time.time() + 1)
                self.on("choose", id="go-2", by="course", choice="go", offer=self.row["offer"], at=time.time() + 2)
                return real(*a)
            with patch.object(at.ib, "prepare", side_effect=another):
                self.assertEqual(at.begin(go), (None, "its Go changed meanwhile"))
            def stopped(*a):
                self.on("stop", kind="hold", id="late", at=time.time() + 3)
                return real(*a)
            with patch.object(at.ib, "prepare", side_effect=stopped):
                self.assertEqual(at.begin(go), (None, "no Go stands on it"))
            self.assertEqual((self.row["attempts"], self.calls), ([], []))

        def test_a_start_word_begins_nothing(self):
            self.on("stop", kind="hold", id="off")
            self.on("release", by="course", id="on", at=time.time() + 1)
            self.on("word", id="word-1", usd=40.0, at=time.time() + 2, due=time.time() + 1, fixed=True)
            self.assertEqual((self.row["state"], self.row["grant"]["by"]), ("go", "word"))
            self.assertEqual(at.begin(self.i), (None, "a start word alone starts nothing yet"))

        def test_pull_requests_that_do_not_read_close_nothing(self):
            self.seeded()
            new = dict(number=2, headRefName="claude/x", createdAt="2100-01-01T00:00:00Z")
            with patch.object(at, "PULLS", 2):
                for pulls in ([new, new], [new, dict(new, createdAt=None)]):   # a full page that does not reach back, and a torn row
                    self.pulls = pulls
                    self.assertEqual(at.settle(self.n), ("starting", "its home's pull requests do not read"))
                self.pulls = [new, dict(new, createdAt="2020-01-01T00:00:00Z")]
                with patch.object(at.gh_prs, "listed", side_effect=RuntimeError("canary")):
                    self.assertEqual(at.settle(self.n), ("starting", "its home's pull requests do not read"))
                with patch.object(at.gh_prs, "origin_slug", return_value=None):
                    self.assertEqual(at.settle(self.n), ("starting", "its home's pull requests do not read"))
                self.git("remote", "set-url", "origin", str(self.root / "nowhere"))
                self.assertEqual(at.settle(self.n), ("starting", "its home's git or origin does not answer"))
                self.git("remote", "set-url", "origin", str(self.origin))
                self.assertEqual(at.settle(self.n), ("refused", None))

        def test_only_this_attempts_own_seed_is_recovered(self):
            got = self.begin()
            self.assertEqual(at.seed(self.n, got["attempt"], got["text"] + "x"), (None, "this attempt waits for no seed"))
            self.assertEqual(self.count("pickup"), 0)
            for name, change in (("another brief", lambda t: t + "more\n"), ("another file", None)):
                with self.subTest(change=name):
                    self.setUp()
                    got = self.begin()
                    real, self.reply = self.do_pickup, None if change else ("extra", "pickup")
                    def other(args):
                        Path(args[3]).write_text((change or str)(got["text"]))
                        return real(args)
                    with patch.object(self, "do_pickup", other):
                        self.assertEqual(at.seed(self.n, got["attempt"], got["text"]), (None, "its seed is not as it was made"))
                    self.assertIsNone(self.row["attempts"][0]["branch"])

        def test_each_way_is_charged_at_its_own_size(self):
            for fields, way, lines in ((dict(size="l"), "first-step", 299), (dict(kind="question", size=None), "research", 0), (dict(size="m"), "build", 500)):
                i, _ = self.idea(**fields)
                i["est"] = b.estimate(i, b.PRIORS, .02, {})
                with self.subTest(way=way):
                    self.assertEqual(at.ib.way_lines(i, way), lines)
                    usd = b.way_usd(i, b.PRIORS, .02, {})
                    self.assertEqual(usd[way], i["est"]["cost_list"] if way == "build" else b.estimate(dict(i, size=None, lines=lines), b.PRIORS, .02, {})["cost_list"])
                    self.assertFalse(any(w in usd for w in ("design", "sound")), "no price for a way that has no brief")

        @unittest.skipUnless(PICKUP.is_file(), "wharf-runs' pickup is not beside helm")
        def test_the_real_pickups_seed_is_known(self):
            def real(args):
                p = subprocess.run([str(PICKUP), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120,
                                   env=dict(st.start_env(), PICKUP_KEEL="", PLAN_NO_GH="1"))
                self.assertEqual(p.returncode, 0, p.stderr[-600:])
                return 0, ""   # its reply is lost
            with patch.object(self, "do_pickup", real):
                attempt, branch = self.seeded()
            self.assertTrue(branch.endswith("-" + attempt))
            self.assertEqual(at.send(self.n, attempt, time.time() + 60), ("started", None))

    return Attempts

"""`shipqueue.py waits`, the launch guard, judges the steps a branch builds as one (ship-steps S7).

Real git throughout: a repo and its bare origin per fixture, the picks store written by its own writer, and a runner's
single-branch clone where a sibling's refs were never fetched. Everything lives in a scratch folder.
"""
import functools
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
BIN = Path(__file__).resolve().parents[1] / "bin"
REL = "docs/picks-2026-12-01.md"
GONE = "claude/h/2026-12-01-merged-gone"
NOT = ("—", "not started")


def g(repo, *args, text=None):
    r = subprocess.run(["git", "-C", str(repo), *args], input=text, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()


def doc(rows):
    """The course: S1.. from ROWS of (after, status) or (after, status, who)."""
    return "# Picks\n## Action plan\n" + "".join(
        "- **S%d — step** — a · session `worker` | %s · after: %s · lines: 400 · status: %s\n"
        % (i, (more or ["project `shop` | —"])[0], after, status) for i, (after, status, *more) in enumerate(rows, 1))


class LaunchGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name).resolve()
        (cls.root / "config").mkdir()
        (cls.root / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        drop = ("GIT_", "REGATTA_", "DISPATCH_", "CLAUDE", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "LANDED_", "SHIP_")
        env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
        env.update(HOME=str(cls.root), REGATTA_CONFIG=str(cls.root / "config"), LANDED_NO_GH="1",
                   GIT_CONFIG_GLOBAL=str(cls.root / "gitconfig"), GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
        scoped = patch.dict(os.environ, env, clear=True)
        scoped.start()
        cls.addClassCleanup(scoped.stop)
        sys.path.insert(0, str(BIN))
        cls.addClassCleanup(sys.path.remove, str(BIN))
        import shipqueue
        cls.q = shipqueue
        kept = patch.object(shipqueue, "keel_parse", functools.lru_cache(None)(shipqueue.keel_parse))   # keel's own, once a text
        kept.start()
        cls.addClassCleanup(kept.stop)

    def setUp(self):
        self.box = Path(tempfile.mkdtemp(dir=self.root))
        self.far, self.r = self.box / "far.git", self.box / "shop"
        g(self.box, "init", "-q", "--bare", str(self.far))
        g(self.box, "clone", "-q", str(self.far), str(self.r))
        (self.r / "docs/handoff").mkdir(parents=True)
        (self.r / REL).write_text(doc([NOT] * 4))
        self.commit(self.r, "doc")
        g(self.r, "push", "-q", "origin", "main")

    @staticmethod
    def commit(repo, msg):
        g(repo, "add", ".")
        g(repo, "commit", "-qm", msg)

    def branch(self, topic, steps="", *msgs, day="2026-12-01"):
        """A pushed branch off main: its brief naming STEPS ("" for none), then a commit per message."""
        name = "claude/h/%s-%s" % (day, topic)
        g(self.r, "checkout", "-q", "-b", name, "main")
        if steps:
            (self.r / "docs/handoff").mkdir(exist_ok=True)
            (self.r / ("docs/handoff/%s-%s.md" % (day, topic))).write_text("# %s\nSteps: %s of %s\n" % (topic, steps, REL))
            self.commit(self.r, "Seed: " + topic)
        for i, msg in enumerate(msgs):
            (self.r / ("%s-%d.txt" % (topic, i))).write_text(msg)
            self.commit(self.r, msg)
        g(self.r, "push", "-q", "origin", name)
        g(self.r, "checkout", "-q", "main")
        return name

    def drop(self, name):
        """Every ref of branch NAME off origin, its copies and intent included, and its branch here."""
        kept = [x.split()[1] for x in g(self.r, "ls-remote", "origin").splitlines()]
        g(self.r, "push", "-q", "origin", "--delete", *(x for x in kept if x.endswith(("/" + name, "/%s-raw" % name))))
        g(self.r, "branch", "-qD", name)

    def prepare(self, name, topic, steps, via):
        """Curate branch NAME as a preparation does: the brief off its tip, kept on `-raw` or in its build intent."""
        if via == "raw":
            g(self.r, "push", "-q", "origin", "%s:refs/heads/%s-raw" % (name, name))
        else:
            intent = {"receipt": {"branch": name, "brief_path": "docs/handoff/2026-12-01-%s.md" % topic,
                                  "intent": "# %s\nSteps: %s of %s\n" % (topic, steps, REL)}}
            blob = g(self.r, "hash-object", "-w", "--stdin", text=json.dumps(intent))
            tree = g(self.r, "mktree", text="100644 blob %s\tintent.json\n" % blob)
            g(self.r, "push", "-q", "origin", "%s:refs/build-intent/%s" % (g(self.r, "commit-tree", tree, text="i"), name))
        g(self.r, "checkout", "-q", "-B", name, "main")
        (self.r / (topic + "-curated.txt")).write_text("curated")
        self.commit(self.r, "curated work")
        g(self.r, "push", "-q", "--force", "origin", name)
        g(self.r, "checkout", "-q", "main")

    def runner(self, name):
        """A host that cloned only NAME and main: no other branch, no intent and no picks fetched."""
        wt = Path(tempfile.mkdtemp(dir=self.box)) / "shop"
        g(self.box, "clone", "-q", "--single-branch", "--branch", name, str(self.far), str(wt))
        g(wt, "fetch", "-q", "--no-tags", "origin", "+refs/heads/main:refs/remotes/origin/main")
        return wt

    def keep(self, **step):
        self.q.fetch_ship_refs(self.r, "main")
        _, tip, remote = self.q.read_picks(self.r, REL, clear=True)
        self.q.write_picks(self.r, REL, dict(self.q.empty_picks(), step=step), tip, remote)

    def waits(self, wt, rows, ship="S2", steps=None, ref=None):
        """(exit, stdout) of the guard in checkout WT, whose doc holds ROWS; with REF, the doc is that commit's."""
        brief = self.box / "brief.md"
        brief.write_text("# Fired\nShip: %s %s\nSteps: %s of %s\n" % (REL, ship, steps or ship, REL))
        (wt / REL).write_text(doc(rows))
        with redirect_stdout(io.StringIO()) as out:
            rc = self.q.main(["waits", str(wt), str(brief), *(["--ref", ref] if ref else [])])
        return rc, out.getvalue().strip()

    def outside(self, wt, status, **kw):
        """S3, of STATUS, is another branch's: S2's wait on it refuses, and what S3 itself waits on does not."""
        self.assertEqual(self.waits(wt, [NOT, ("S3", "not started"), ("—", status), NOT], **kw), (6, "S3 (wip)"), status)
        self.assertEqual(self.waits(wt, [NOT, NOT, ("S4", status), ("—", "wip")], **kw), (0, ""), status)

    def inside(self, wt, status, **kw):
        """S3, of STATUS, is this branch's: S2's wait on it is none, and what S3 waits on counts."""
        self.assertEqual(self.waits(wt, [NOT, ("S3", "not started"), ("S2", status), NOT], **kw), (0, ""), status)
        self.assertEqual(self.waits(wt, [NOT, NOT, ("S4", status), ("—", "wip")], **kw), (6, "S4 (wip, for S3)"), status)

    def test_waits_inside_the_branch_are_dropped_and_its_steps_own_count(self):
        here = self.runner(self.branch("together", "S2, S3"))
        for ship in ("S2", "S3"):   # each of the two waits on the other
            self.assertEqual(self.waits(here, [NOT, ("S3", "wip"), ("S2", "wip"), NOT], ship, "S2, S3"), (0, ""))
        self.assertEqual(self.waits(here, [("—", "blocked"), ("S1, S3", "wip"), ("S1", "wip"), NOT]), (6, "S1 (blocked)"))
        self.assertEqual(self.waits(here, [NOT, ("S2", "wip"), ("S3", "wip"), NOT]), (6, "S2 (wip), S3 (wip, for S3)"))
        for finished in ("done", "superseded"):   # a finished sibling's old wait gates nothing, whichever came first
            for ship, rows in (("S3", [NOT, ("S4", finished), NOT, ("—", "wip")]), ("S2", [NOT, NOT, ("S4", finished), ("—", "wip")])):
                self.assertEqual(self.waits(here, rows, ship, "S2, S3"), (0, ""), (ship, finished))
        self.inside(here, "wip")
        self.inside(here, "blocked")

    def test_a_step_the_brief_omits_is_the_branchs_where_plan_finds_it_there(self):
        name = self.branch("multi", "S2", "Build S3 of " + REL)   # its brief moved on, the status line still says it
        self.inside(self.runner(name), "wip " + name)
        self.drop(name)
        for topic, own, msgs in (("picks-s3", "S2", ["work (picks S3)"]), ("claims", "S2, S3", [])):
            name = self.branch(topic, own, *msgs)
            self.inside(self.runner(name), "wip")
            self.drop(name)
        for via in ("raw", "intent"):   # HEAD's own preparation
            topic = "head-by-%s-kept" % via   # no topic ends in -raw: that is a backup's name
            name = self.branch(topic, "S2, S3")
            self.prepare(name, topic, "S2, S3", via)
            self.inside(self.runner(name), "wip")
            self.drop(name)

    def test_a_sibling_on_another_branch_stays_outside(self):
        here = self.runner(self.branch("together", "S2, S3"))
        self.inside(here, "wip", steps="S2, S3")
        for via in ("raw", "intent"):
            for topic, stamp in (("curated-%s-kept" % via, True), ("picks-s3", False)):
                name = self.branch(topic, "S3")
                self.prepare(name, topic, "S3", via)
                self.assertNotIn(name, self.q.branch_refs(here))
                self.outside(here, "wip " + name if stamp else "wip", steps="S2, S3")
                self.drop(name)
        # a hand topic, by its brief or its commits alone: two branches name S3, so it is nobody's, as plan() holds it
        for more in (("S3",), ("", "Build S3 of " + REL)):
            name = self.branch("by-hand", *more)
            self.outside(here, "wip", steps="S2, S3")
            self.drop(name)
        self.inside(here, "wip", steps="S2, S3")   # and gone from origin, it is pruned here

    def test_a_tracking_ref_older_than_origins_branch_is_read_again(self):
        here = self.runner(self.branch("together", "S2, S3"))
        name = self.branch("late", "", "work")
        g(here, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (name, name))
        self.inside(here, "wip", steps="S2, S3")
        g(self.r, "checkout", "-q", name)
        (self.r / "docs/handoff").mkdir(exist_ok=True)
        (self.r / "docs/handoff/2026-12-01-late.md").write_text("Steps: S3 of %s\n" % REL)
        self.commit(self.r, "Brief: late")
        g(self.r, "push", "-q", "origin", name)
        self.outside(here, "wip " + name, steps="S2, S3")

    def test_a_part_landed_on_a_branch_since_deleted_stays_outside(self):
        here = self.runner(self.branch("together", "S2, S3"))
        for status in ("wip " + GONE, "wip 2026-12-01 " + GONE, "part done 2026-12-01 %s — the rest is open" % GONE, "wip — %s." % GONE):
            self.outside(here, status, steps="S2, S3")
        self.assertEqual(self.waits(here, [NOT, ("S3", "not started"), ("—", "in progress — " + GONE), NOT], steps="S2, S3"),
                         (6, "S3 (in progress)"))
        for more in ("; the rest waits after %s lands" % GONE, " — the rest after %s-s9 lands" % GONE):
            self.outside(here, "part done " + GONE + more, steps="S2, S3")
        self.inside(here, "wip — half of .claude/rules/traps-ci.md is written", steps="S2, S3")   # a path, no branch
        self.inside(here, "wip — after %s lands" % GONE, steps="S2, S3")   # it waits for that branch, and is not on it

    def test_a_pin_decides_and_a_stale_fork_changes_nothing(self):
        together, other = self.branch("together", "S2, S3"), self.branch("other", "", "work")
        here = self.runner(together)
        self.keep(S3=other)
        self.outside(here, "wip", steps="S2, S3")
        self.outside(here, "wip " + together, steps="S2, S3")
        alone = self.branch("alone", "S2")
        self.keep(S3=alone)
        self.branch("fork", "S3")
        self.inside(self.runner(alone), "wip")
        self.keep()
        self.inside(here, "wip " + together, steps="S2, S3")   # named by the status line, whoever else's brief says S3

    def test_a_step_plan_gives_no_branch_is_no_branchs(self):
        here = self.runner(self.branch("together", "S2, S3"))
        for who in ("project `shop` | human (signs)", "project `lab` | —"):   # a person's, and one built in another project
            rows = [NOT, ("S3", "not started"), ("—", "wip", who), NOT]
            self.assertEqual(self.waits(here, rows, steps="S2, S3"), (6, "S3 (wip)"), who)

    def test_a_branch_read_that_fails_is_no_answer(self):
        here = self.runner(self.branch("together", "S2, S3"))
        self.branch("by-hand", "S3")   # a second branch names S3, so it is nobody's
        rows, real = [NOT, ("S3", "not started"), ("—", "wip"), NOT], self.q.git
        self.assertEqual(self.waits(here, rows, steps="S2, S3"), (6, "S3 (wip)"))
        for nth, hit in ((1, "for-each-ref"), (2, "for-each-ref"), (1, "show")):
            seen = []

            def torn(repo, *args, **kw):
                if args[0] == hit and (hit == "show" and "by-hand" in args[1] or "refs/remotes/origin/claude" in args):
                    seen.append(args)
                    if len(seen) == nth:
                        return subprocess.CompletedProcess(args, 124, "", "timed out")
                return real(repo, *args, **kw)
            with patch.object(self.q, "git", torn):
                self.assertEqual(self.waits(here, rows, steps="S2, S3"),
                                 (6, "S3 (wip) [from the doc alone: its branches did not read]"), (nth, hit))
            self.assertGreaterEqual(len(seen), nth)

    def test_a_git_that_never_answers_is_no_none(self):
        here = self.runner(self.branch("together", "S2, S3"))
        self.prepare(self.branch("by-hand", "S3"), "by-hand", "S3", "intent")   # S3's second claim lives in an intent ref alone
        rows, real = [NOT, ("S3", "not started"), ("—", "wip"), NOT], self.q.landed._git
        self.assertEqual(self.waits(here, rows, steps="S2, S3"), (6, "S3 (wip)"))
        for hit, of in (("for-each-ref", "refs/build-intent/claude"), ("ls-tree", "by-hand"), ("rev-parse", "refs/remotes/origin/main")):
            for code in (124, 125):
                seen = []

                def torn(repo, *args, **kw):
                    if args[0] == hit and of in args[-1]:
                        seen.append(args)
                        return subprocess.CompletedProcess(args, code, "", "no answer")
                    return real(repo, *args, **kw)
                with patch.object(self.q.landed, "_git", torn):
                    rc, said = self.waits(here, rows, steps="S2, S3")
                self.assertEqual((rc, said[:29]), (6, "S3 (wip) [from the doc alone:"), (hit, code))
                self.assertTrue(seen, hit)
        self.assertEqual(self.waits(here, rows, steps="S2, S3"), (6, "S3 (wip)"))   # strict for that one call alone

    def test_a_checkout_of_no_branch_stands_for_the_steps_own(self):
        name = self.branch("together", "S2, S3")
        here = self.runner(name)
        g(here, "checkout", "-q", "--detach")
        self.inside(here, "wip")
        rows = [NOT, ("S4", "done 2026-12-02 " + name), ("S4", "wip"), ("—", "wip")]
        self.assertEqual(self.waits(here, rows), (6, "S4 (wip)"))   # stamped done here, its own after: still counts
        g(here, "checkout", "-qf", "-B", "main", "origin/main")
        self.inside(here, "wip")
        # --ref: that commit's doc, whatever the worktree's older copy says
        (here / REL).write_text(doc([NOT, ("S3", "not started"), ("S4", "wip"), ("—", "blocked")]))
        self.commit(here, "main's newer doc")
        g(here, "tag", "newer")
        g(here, "checkout", "-qf", name)
        self.assertEqual(self.waits(here, [NOT] * 4, ref="newer"), (6, "S4 (blocked, for S3)"))

    def test_an_unresolved_group_answers_from_the_doc_alone(self):
        here = self.runner(self.branch("together", "S2, S3"))
        store = "refs/ship-picks/"
        blob = g(self.r, "hash-object", "-w", "--stdin", text="{}")
        tree = g(self.r, "mktree", text="100644 blob %s\tpicks.json\n" % blob)
        bad = g(self.r, "commit-tree", tree, text="picks")
        def fails(cause):
            said = "[from the doc alone: %s]" % cause
            single = [("—", "wip"), ("S1", "not started"), NOT, NOT]
            self.assertEqual(self.waits(here, single), (6, "S1 (wip) " + said))
            self.assertEqual(self.waits(here, [NOT] * 4), (8, said))
            inner = [NOT, ("S3", "not started"), ("S4", "wip"), ("—", "wip")]
            self.assertEqual(self.waits(here, inner, steps="S2, S3"), (6, "S3 (wip) " + said))
        for name in (self.q.picks_name(REL), self.q.legacy_picks_name(REL)):   # one that does not read, then a legacy one alone
            g(self.r, "push", "-q", "origin", "%s:%s" % (bad, store + name))
            fails("picks store unreadable, --clear-picks")
            g(self.r, "push", "-q", "origin", ":" + store + name)
        self.assertEqual(self.waits(here, [NOT] * 4), (0, ""))
        for broken in ("fetch_own", "fetch_ship_refs"):
            with patch.object(self.q, broken, side_effect=self.q.Stop("no")):
                self.assertEqual(self.waits(here, [NOT] * 4, steps="S2, S3"), (8, "[from the doc alone: fetch failed]"))
        with patch.object(self.q, "briefs_naming", side_effect=RuntimeError("no")):
            self.assertEqual(self.waits(here, [NOT] * 4, steps="S2, S3"), (8, "[from the doc alone: its branches did not read]"))
        self.far.rename(self.box / "away.git")
        fails("fetch failed")

    def test_a_branch_of_one_step_answers_as_the_doc_alone_and_fetches_no_other_branch(self):
        here = self.runner(self.branch("picks-s2", "S2"))   # its origin holds no picks, no backup and no intent
        other = self.branch("other", "S3")
        cases = [([NOT, ("S1, S3", "not started"), ("S4", "wip"), ("—", "wip")], (6, "S3 (wip)")),
                 ([("—", "done"), ("S1", "wip"), ("S4", "wip " + other), ("—", "wip")], (0, "")),
                 ([("—", "blocked"), ("S1, D1, other S3", "not started"), NOT, NOT], (6, "S1 (blocked)"))]
        with patch.object(self.q, "fetch_ship_refs", side_effect=AssertionError("fetched")):
            for rows, want in cases:
                self.assertEqual(self.waits(here, rows), want)
        self.assertNotIn(other, self.q.branch_refs(here))
        g(here, "remote", "remove", "origin")
        for rows, want in cases:
            self.assertEqual(self.waits(here, rows), want)


if __name__ == "__main__":
    unittest.main()

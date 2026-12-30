"""work-sizing S11: the build a landing is of, frozen as its finish starts and carried to its reviews, its rows, its
settlement and the fix round it leaves, and never by a branch's or a topic's name.

Called by test_build_review.sh in its fixture:
    python3 work_sizing_s11.py BIN T
With no arguments it makes a scratch root of its own. Every name is synthetic; writes only under T."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
if len(sys.argv) < 3:
    BOX = tempfile.TemporaryDirectory(prefix="s11.")
    os.environ.update(HOME=BOX.name + "/own", REGATTA_CONFIG=BOX.name + "/config")
    for made in (os.environ["HOME"], os.environ["REGATTA_CONFIG"]):
        os.mkdir(made)
    sys.argv[1:] = [str(HERE.parent / "bin"), BOX.name]
sys.path.insert(0, str(HERE))
import work_sizing_s4 as s4  # noqa: E402 — its fixture: a repo, an origin, a config of its own

afr, br, ur = s4.afr, s4.br, s4.load_mod("usage_report_s11", s4.B.parents[1] / "plumb/bin/usage-report")
dq = s4.load_mod("dispatch_queue_s11", s4.B / "dispatch-queue")
rw, lr = s4.load_mod("runwhy_s11", s4.B / "runwhy.py"), s4.load_mod("landingready_s11", s4.B / "landingready.py")
sys.path.insert(0, str(s4.B.parents[1] / "plumb/lib"))
try:
    import trimlib as tl  # noqa: E402
except ImportError:   # a tree published without it (docs/allowlist-holds.md)
    tl = None

A, C, FAR = "a" * 24, "c" * 24, "f" * 40
FIX = "\n## Fix round 2026-12-25\n\nFix src/a.py:1.\n"
SIZES = {"size_pair", "first_review_pair", "planned_pair", "band", "split_band", "landing_road", "split_landing_road"}


def work(oid):
    return {"version": 1, "original_id": oid, "bundle_id": oid, "kind": "step", "members": ["docs/plan.md#S1"]}


def args(**kw):
    return SimpleNamespace(**dict({"queue_entry": None, "queue_entry_tip": None}, **kw))


class WorkSizingS11(unittest.TestCase):
    _restore_env, _git, _write, _reg, _wt, _br = (
        getattr(s4.WorkSizingS4, n) for n in ("_restore_env", "_git", "_write", "_reg", "_wt", "_br"))

    def setUp(self):
        s4.WorkSizingS4.setUp(self)
        os.environ["HOME"] = str(self.root / "own")
        os.environ.pop("DISPATCH_WORK", None)

    def _tree(self, topic, brief="Task: x\n"):
        wt, branch = self._wt(topic, {"src/a.py": "x\n" * 20}, brief=brief)
        state = Path(self._git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
        state.mkdir(exist_ok=True)
        return SimpleNamespace(path=str(wt), primary=str(self.repo), repo="shop", branch=branch, topic=topic, state_dir=str(state),
                               common=str(self.repo / ".git"), tip=self._git(wt, "rev-parse", "HEAD"), held=None)

    def _commit(self, t, rel, text):
        self._write(Path(t.path), rel, text)
        self._git(t.path, "add", "-A")
        self._git(t.path, "commit", "-qm", "more")
        return self._git(t.path, "rev-parse", "HEAD")

    def _receipt(self, t, oid=A, **kw):
        (Path(t.state_dir) / "build-review.json").write_text(json.dumps(
            dict({"branch": t.branch, "build_tip": t.tip, "original_id": oid, "outcome": "clean"}, **kw)))

    def _links(self):
        f = self.logs / "build-review.jsonl"
        return [x for x in map(json.loads, f.read_text().splitlines() if f.exists() else ()) if x.get("kind") == "fix-link"]

    def test_the_claimed_entry_names_the_build(self):
        t = self._tree("entry")
        self.assertEqual(afr.frozen_source(t, None, args(queue_entry={"work": work(A)})), {"build_tip": t.tip, "original_id": A})
        # answers committed since the hand-over moved the branch: the entry's own tip is the build's
        self.assertEqual(afr.frozen_source(t, None, args(queue_entry={"work": work(A)}, queue_entry_tip=FAR))["build_tip"], FAR)
        for torn in (None, {}, {"version": 9}, "x", dict(work(A), original_id="b")):
            self.assertEqual(afr.frozen_source(t, None, args(queue_entry={"id": "q", "work": torn})), {"build_tip": t.tip}, torn)
        # with no queue dispatch hands it, for this start alone: the finish session plans its own
        os.environ["DISPATCH_WORK"] = json.dumps(work(A))
        self.assertEqual(afr.frozen_source(t, None, args())["original_id"], A)
        self.assertNotIn("original_id", afr.frozen_source(t, None, args(queue_entry={"id": "q"})), "a claim's own words stand")
        t.runlog = "x"
        self.assertNotIn("DISPATCH_WORK", afr.start_env(t))
        os.environ["DISPATCH_WORK"] = "{"
        self.assertEqual(afr.frozen_source(t, None, args()), {"build_tip": t.tip})
        with patch.object(afr, "load_bin", side_effect=SystemExit(2)):
            self.assertEqual(afr.frozen_source(t, None, args()), {"build_tip": t.tip, "unread": True}, "nothing it meets costs the start")

    def test_the_local_receipt_names_it_for_this_code_alone(self):
        t = self._tree("receipt")
        built = t.tip
        self.assertEqual(afr.frozen_source(t, None, args()), {"build_tip": built}, "no receipt")
        self._receipt(t)
        self.assertEqual(afr.frozen_source(t, None, args())["original_id"], A)
        t.tip = self._commit(t, "docs/plan.md", "S1 done\n")
        self.assertEqual(afr.frozen_source(t, None, args()), {"build_tip": t.tip, "original_id": A}, "the step's stamp, after it")
        self.assertEqual(afr.frozen_source(t, None, args(queue_entry={"work": work(C)}))["original_id"], C, "the entry's, for this commit")
        self._receipt(t)
        self.assertIsNone(afr.frozen_source(t, None, args(queue_entry={"work": work(C)}))["original_id"], "two owners of one commit")
        self._receipt(t, build_tip=built)
        for other in ({"branch": "claude/x/2026-12-19-receipt"}, {"build_tip": FAR}, {"build_tip": None}):
            self._receipt(t, **other)
            self.assertNotIn("original_id", afr.frozen_source(t, None, args()), other)
        self._receipt(t, build_tip=built)
        t.tip = self._commit(t, "src/a.py", "reworked\n")
        self.assertNotIn("original_id", afr.frozen_source(t, None, args()), "other code since")

    def test_a_curated_build_is_still_the_receipts(self):
        t = self._tree("curated")
        built = t.tip
        self._receipt(t)
        self._commit(t, "docs/plan.md", "S1 done\n")
        self._git(t.path, "reset", "-q", "--soft", self._git(t.path, "merge-base", "main", "HEAD"))
        self._git(t.path, "commit", "-qm", "curated")   # /finish's step 8, before its review loop opens
        t.tip = self._git(t.path, "rev-parse", "HEAD")
        self.assertEqual(br.source_here(t.path, t.branch, t.tip, None), {"build_tip": built, "original_id": A})
        self.assertEqual(br.fresh_record(t.path, t.branch, str(self.repo), "s-typed", "finish")["original_id"], A)
        self._git(t.path, "reset", "-q", "--hard", "main")
        self.assertEqual(br.source_here(t.path, t.branch, self._commit(t, "docs/other.md", "x\n"), None), {}, "no code is no match")

    def test_a_landed_builds_receipt_names_no_later_work(self):
        # the landing's start and a typed finish's loop ask one rule
        t = self._tree("landed")
        self._receipt(t)
        built = t.tip
        ran = {"session": "s0", "tip": built, "ended": "x", "outcome": "launched", "build_source": {"build_tip": built, "original_id": A}}

        def said(run):
            afr.write_state(t, run)
            d = br.fresh_record(t.path, t.branch, str(self.repo), "s-typed", "finish")
            got = afr.frozen_source(t, afr.read_state(t), args()).get("original_id")
            self.assertEqual(d.get("original_id"), got)
            return got
        self.assertEqual(said(ran), A, "its own commit, run again")
        t.tip = self._commit(t, "docs/more.md", "second work\n")
        self.assertIsNone(said(ran), "it landed: prose on a reused branch is another build's")
        self.assertIsNone(said({k: v for k, v in ran.items() if k != "build_source"}), "from before S11")
        self.assertEqual(said(dict(ran, build_source={"build_tip": FAR, "original_id": C}, tip=FAR)), A, "another build landed")
        unknown = dict(ran, build_source={"build_tip": built, "original_id": None})
        self.assertIsNone(said(unknown), "it may have been this build that landed")

        def contested(tip):
            for how in ("launched", "stopped", "died"):
                afr.write_state(t, dict(unknown, outcome=how))
                for kw in ({}, {"queue_entry": {"work": work(C)}}):
                    self.assertEqual(afr.frozen_source(t, afr.read_state(t), args(**kw)), {"build_tip": tip, "original_id": None}, (how, kw))
                self.assertIsNone(br.fresh_record(t.path, t.branch, str(self.repo), "s-typed", "finish")["original_id"], how)
        contested(t.tip)
        self._git(t.path, "reset", "-q", "--hard", "main")
        self._commit(t, "docs/first.md", "x\n")
        self._git(t.path, "cherry-pick", built)   # its pull request conflicted: the same code on new commits
        t.tip = self._git(t.path, "rev-parse", "HEAD")
        self.assertEqual(said(ran), A, "rebased after its launch")
        self.assertIsNone(said(unknown))
        contested(t.tip)
        self._receipt(t)
        self.assertEqual((said(ran), said(unknown)), (A, A), "the loop that ended on this very commit")

    def _roads(self, t, run, oid):
        """What a start with no entry, one with OID's entry and a typed finish's loop each say after RUN."""
        afr.write_state(t, run)
        said = [afr.frozen_source(t, afr.read_state(t), args(**kw)) for kw in ({}, {"queue_entry": {"work": work(oid)}})]
        said.append(br.fresh_record(t.path, t.branch, str(self.repo), "s-typed", "finish"))
        return [x.get("original_id", "no key") for x in said]

    def test_a_contested_landing_stays_unknown_past_what_its_review_changed(self):
        for topic, receipt, fixed in (("fixed", True, True), ("far", False, False), ("far-fixed", False, True)):
            t = self._tree(topic)
            built = t.tip
            if receipt:
                self._receipt(t)
            end = self._commit(t, "src/a.py", "what its review changed\n") if fixed else built
            for how in ("stopped", "launched"):
                run = {"session": "s0", "tip": built, "end_tip": end, "ended": "x", "outcome": how,
                       "build_source": {"build_tip": built, "original_id": None}}
                self._git(t.path, "reset", "-q", "--hard", end)
                t.tip = self._commit(t, "docs/answer.md", "yes\n")
                self.assertEqual(self._roads(t, run, C), [None] * 3, (topic, how))
                self._git(t.path, "reset", "-q", "--soft", self._git(t.path, "merge-base", "main", "HEAD"))
                self._git(t.path, "commit", "-qm", "curated")
                t.tip = self._git(t.path, "rev-parse", "HEAD")
                self.assertEqual(self._roads(t, run, C), [None] * 3, (topic, how, "curated"))
                t.tip = self._commit(t, "src/b.py", "new work\n")
                self.assertEqual(self._roads(t, run, C), ["no key", C, "no key"], (topic, how, "other code"))

    def _curate(self, t, *drop):
        self._git(t.path, "reset", "-q", "--soft", self._git(t.path, "merge-base", "main", "HEAD"))
        if drop:
            self._git(t.path, "rm", "-qrf", "--ignore-unmatch", *drop)
        self._git(t.path, "commit", "-qm", "curated")
        return self._git(t.path, "rev-parse", "HEAD")

    def test_prose_on_a_curated_landing_is_no_word_of_the_loop(self):
        t = self._tree("curated-landed")
        built = t.tip
        self._receipt(t)
        end = self._curate(t)
        run = {"session": "s0", "tip": built, "end_tip": end, "pushed": end, "ended": "x", "build_source": {"build_tip": built, "original_id": A}}
        t.tip = end
        self.assertEqual(self._roads(t, dict(run, outcome="stopped"), A), [A] * 3, "the curated end itself")
        t.tip = later = self._commit(t, "docs/more.md", "second work\n")
        self.assertEqual(self._roads(t, dict(run, outcome="launched"), C), ["no key", C, "no key"])
        self.assertEqual(self._roads(t, dict(run, outcome="stopped"), C), [A, C, A])
        # the second work's own finish took the landed one's place in the record: what it froze, or did not, stands
        for how in ("stopped", "died", "never-started"):
            second = {"session": "s1", "tip": later, "ended": "y", "outcome": how, "build_source": {"build_tip": later}}
            t.tip = later
            self.assertEqual(self._roads(t, second, C), ["no key", C, "no key"], how)
        t.tip = self._commit(t, "docs/more.md", "third\n")
        self.assertEqual(self._roads(t, second, C), ["no key", C, "no key"], "and under a later commit")
        second["build_source"]["original_id"] = C
        self.assertEqual(self._roads(t, second, C), ["no key", C, "no key"])
        # that finish curated the branch and stopped: started again at its own end, and once that end is rebased
        self._git(t.path, "reset", "-q", "--hard", later)
        t.tip = second["end_tip"] = self._curate(t)
        for how in ("stopped", "died"):
            self.assertEqual(self._roads(t, dict(second, outcome=how), C), [C] * 3, how)
        self._git(t.path, "reset", "-q", "--hard", "main")
        self._commit(t, "docs/first.md", "x\n")
        self._git(t.path, "cherry-pick", second["end_tip"])
        t.tip = self._git(t.path, "rev-parse", "HEAD")
        self.assertEqual(self._roads(t, second, C), ["no key", C, "no key"], "rebased since")

    def test_a_contested_docs_landing_stays_unknown_curated_or_rebased(self):
        t = self._tree("prose")
        self._git(t.path, "rm", "-q", "src/a.py")
        self._commit(t, "docs/only.md", "x\n")
        built = self._curate(t)
        self.assertTrue(self._git(t.path, "ls-files", "docs/handoff"), "with its brief")
        self._receipt(t, build_tip=built)
        run = {"session": "s0", "tip": built, "ended": "x", "outcome": "stopped"}
        for oid, want in ((None, [None] * 3), (A, [A, None, A])):
            self._git(t.path, "reset", "-q", "--hard", built)
            for t.tip in (self._curate(t, "docs/handoff"), built):
                self._git(t.path, "reset", "-q", "--hard", t.tip)
                self.assertEqual(self._roads(t, dict(run, build_source={"build_tip": built, "original_id": oid}), C), want, (oid, t.tip == built))

    def test_a_finish_before_the_loop_says_nothing_of_its_build(self):
        t = self._tree("later")
        first, was = t.tip, "2026-12-25T01:00:00+00:00"
        opened = afr._when(was).timestamp() + 60
        ran = {"session": "s0", "tip": first, "ended": was, "outcome": "launched"}
        t.tip = self._commit(t, "src/a.py", "the later build\n")
        self._receipt(t, C, started=opened)
        stamped = self._commit(t, "docs/plan.md", "S2 done\n")
        for src in ({"build_tip": first, "original_id": None}, {"build_tip": first, "original_id": A}, {"build_tip": first}, None):
            for how in ("launched", "stopped"):
                for t.tip in (self._git(t.path, "rev-parse", "HEAD~1"), stamped):
                    self._git(t.path, "reset", "-q", "--hard", t.tip)
                    self.assertEqual(self._roads(t, dict(ran, outcome=how, build_source=src), C), [C] * 3, (src, how))
                    self._git(t.path, "reset", "-q", "--hard", stamped)
        # a fix round that found nothing to change ends where the stop left its brief
        t.tip = self._commit(t, "docs/handoff/2026-12-25-later.md", "Task: x\n" + FIX)
        self._receipt(t, C, started=opened)
        stop = dict(ran, outcome="stopped", end_tip=t.tip, build_source={"build_tip": first, "original_id": A})
        self.assertEqual(self._roads(t, stop, C), [C] * 3)
        self._receipt(t, C, started=opened - 120)
        self.assertEqual(self._roads(t, stop, C), [None] * 3, "one the finish came after: two owners")

    def _put(self, oid, when):
        """OID's work, first put at ISO time WHEN."""
        return dict(work(oid), first_put_at=int(afr._when(when).timestamp()), planned={"code": None, "tests": None})

    def test_a_fix_round_built_elsewhere_lands_as_its_own(self):
        # A's landing stopped here and left a round, built on another host with no code to change
        t = self._tree("round-far")
        ended, built = "2026-12-25T01:00:00+00:00", t.tip
        self._receipt(t, ended=afr._when(ended).timestamp() - 600)
        left = self._commit(t, "docs/handoff/2026-12-25-round-far.md", "Task: x\n" + FIX)
        stop = {"session": "s0", "tip": built, "end_tip": left, "ended": ended, "outcome": "stopped", "build_source": {"build_tip": built, "original_id": A}}
        curated = self._curate(t, "docs/handoff")
        for t.tip in (left, curated):
            self._git(t.path, "reset", "-q", "--hard", t.tip)
            for w, want in ((self._put(C, "2026-12-25T02:00:00+00:00"), C), (self._put(C, "2026-12-24T00:00:00+00:00"), None), (work(C), None),
                            (self._put(A, "2026-12-24T00:00:00+00:00"), A)):
                got = afr.frozen_source(t, stop, args(queue_entry={"work": w}))
                self.assertEqual(got["original_id"], want, (w, t.tip == left))

    def _far_end(self, t, how, w=None, ended="2026-12-25T03:00:00+00:00", **kw):
        """T's finish, put here with work W, has ended HOW on another host: what its record here then says."""
        with patch.object(dq, "repo_path", return_value=self.repo), patch.object(dq, "worktree_of", return_value=t.path):
            dq.tomb_state(dict({"repo": "shop", "branch": t.branch, "tip": t.tip, "session": "far", "outcome": how, "ran_on": "peer",
                                "finish": {"by": "handed"}}, **dict({"work": w} if w else {}, **kw)), "%s %s" % (ended, how), "host")
        got = afr.read_state(t)
        self.assertEqual((got["session"], got["outcome"]), ("far", how))
        return got

    def test_a_finish_that_ended_elsewhere_leaves_its_build_here(self):
        t = self._tree("far")
        built, was = t.tip, "2026-12-25T01:00:00+00:00"
        self._receipt(t)
        ran = {"session": "s0", "tip": built, "ended": was, "outcome": "launched", "build_source": {"build_tip": built, "original_id": A}}
        t.tip = later = self._commit(t, "docs/more.md", "second work\n")
        for how in ("stopped", "died", "launched"):
            afr.write_state(t, ran)
            t.tip = later
            self._git(t.path, "reset", "-q", "--hard", later)
            far = self._far_end(t, how, work(C))
            self.assertEqual(far["build_source"], {"build_tip": later, "original_id": C})
            self.assertEqual(self._roads(t, far, C), [C] * 3, how)
            t.tip = self._commit(t, "docs/more.md", "third\n")
            self.assertEqual(self._roads(t, far, C), ["no key", C, "no key"], how)
        # contested here, run again elsewhere: unknown still, a stamp on top or not
        t.tip = built
        self._git(t.path, "reset", "-q", "--hard", built)
        for w in (None, work(A), work(C)):
            afr.write_state(t, dict(ran, outcome="stopped", build_source={"build_tip": built, "original_id": None}))
            far, t.tip = self._far_end(t, "stopped", w), built
            self.assertEqual(self._roads(t, far, C), [None] * 3, w)
            t.tip = self._commit(t, "docs/plan.md", "S1 done\n")
            self.assertEqual(self._roads(t, far, C), [None] * 3, w)
            t.tip = built
            self._git(t.path, "reset", "-q", "--hard", built)
        # a fix round's landing: its work was put after the stop, whose word it is not
        afr.write_state(t, dict(ran, outcome="stopped"))
        self.assertEqual(self._far_end(t, "stopped", self._put(C, "2026-12-25T02:00:00+00:00"))["build_source"]["original_id"], C)
        # one build throughout; nothing to say, or work taken by the branch's name, writes nothing
        for w in (None, work(A)):
            afr.write_state(t, dict(ran, outcome="stopped"))
            self.assertEqual(self._far_end(t, "stopped", w)["build_source"], ran["build_source"])
        for kw in ({}, {"w": work(C), "work_tips": [FAR]}, {"w": {"version": 9}}):
            afr.write_state(t, {k: v for k, v in ran.items() if k != "build_source"})
            self.assertNotIn("build_source", self._far_end(t, "stopped", **kw), kw)

    def test_a_far_end_past_the_run_here_keeps_what_that_run_froze(self):
        t = self._tree("past")
        built, was = t.tip, "2026-12-25T01:00:00+00:00"
        self._receipt(t)
        top = self._commit(t, "docs/more.md", "x\n")
        left = {"session": "s0", "tip": built, "ended": was, "outcome": "stopped"}
        null = dict(left, build_source={"build_tip": built, "original_id": None})
        second = dict(left, tip=top, build_source={"build_tip": top, "original_id": C})
        landed = dict(left, outcome="launched", build_source={"build_tip": built, "original_id": A})
        taken = {"w": work(C), "work_tips": [built]}   # the ledger's, for a finish put past a parked stop

        def ends(run, base, *hows, **kw):
            """RUN's word at a docs commit on BASE before the far ends HOWS there, after them, and one more commit on."""
            self._git(t.path, "reset", "-q", "--hard", base)
            t.tip = here = self._commit(t, "docs/again.md", "y\n")
            before = self._roads(t, run, C)
            for n, how in enumerate(hows):
                far = self._far_end(t, how, ended="2026-12-25T0%d:00:00+00:00" % (3 + n), **kw)
            got = [self._roads(t, far, C)]
            refused = {"session": "s2", "tip": here, "ended": "2026-12-25T09:00:00+00:00", "outcome": "never-started", "gate": afr.REFUSED,
                       "prev_stop": {k: far[k] for k in afr.STOP_KEYS if far.get(k) is not None}}
            got.append(self._roads(t, refused, C))
            t.tip = self._commit(t, "docs/again.md", "z\n")
            return before, got + [self._roads(t, far, C)]
        for kw, ways in (({}, (("stopped",),)), (taken, (("stopped",), ("launched",), ("stopped", "stopped")))):
            for run, base, want in ((null, built, [None] * 3), (second, top, ["no key", C, "no key"]), (landed, built, ["no key", C, "no key"])):
                for hows in ways:
                    with self.subTest(kw=kw, want=want, hows=hows):
                        self.assertEqual(ends(run, base, *hows, **kw), (want, [want] * 3))
        for w, want in ((work(C), None), (work(A), None), (self._put(C, "2026-12-24T00:00:00+00:00"), None), (self._put(C, "2026-12-25T02:00:00+00:00"), C)):
            self.assertEqual(ends(null, built, "stopped", w=w)[1][0], [want] * 3, w)
        # other code since is another build's to name
        self._git(t.path, "reset", "-q", "--hard", built)
        t.tip = self._commit(t, "src/a.py", "reworked\n")
        afr.write_state(t, null)
        self.assertEqual(self._roads(t, self._far_end(t, "stopped", **taken), C), ["no key", C, "no key"])

    def test_a_landing_that_ran_elsewhere_is_remembered_past_the_next(self):
        was = "2026-12-25T01:00:00+00:00"
        never = ["no key", C, "no key"]

        def on(t, run):
            """RUN's word one docs commit past it, at which the next finish is put."""
            t.tip = self._commit(t, "docs/again.md", "y\n")
            self.assertEqual(self._roads(t, run, C), never)
        # A launched on another host, its entry with no work or with a parked job's, or here before a finish named its build
        for n, (kw, how) in enumerate((k, h) for k in ({}, {"w": work(A), "work_tips": [FAR]}, None) for h in ("stopped", "died")):
            t = self._tree("landed-far-%s" % n)
            self._receipt(t)
            landed = {"session": "s0", "tip": t.tip, "ended": was, "outcome": "launched"} if kw is None else \
                self._far_end(t, "launched", ended=was, **kw)
            self.assertNotIn("build_source", landed)
            on(t, landed)
            far = self._far_end(t, how)
            self.assertEqual(self._roads(t, far, C), never, (kw, how))
            t.tip = self._commit(t, "docs/again.md", "z\n")
            self.assertEqual(self._roads(t, far, C), never, (kw, how))

    def test_each_finish_a_far_end_replaced_keeps_its_word(self):
        was = "2026-12-25T01:00:00+00:00"
        for n, (w, kw) in enumerate((w, kw) for w in (work(C), self._put(C, "2026-12-24T00:00:00+00:00")) for kw in (False, True)):
            t = self._tree("two-far-%s" % n)
            self._receipt(t)
            built = t.tip
            stop = {"session": "s0", "tip": built, "ended": was, "outcome": "stopped", "build_source": {"build_tip": built, "original_id": A}}
            t.tip = second = self._commit(t, "docs/again.md", "y\n")
            afr.write_state(t, stop)
            self.assertEqual(self._roads(t, self._far_end(t, "stopped", w), C), [C] * 3)
            t.tip = self._commit(t, "docs/again.md", "z\n")
            far = self._far_end(t, "stopped", ended="2026-12-25T05:00:00+00:00", **({"w": work(C), "work_tips": [second]} if kw else {}))
            self.assertEqual([r["build_source"]["original_id"] for r in far["source_was"]], [A, C])
            self.assertEqual(self._roads(t, far, C), ["no key", C, "no key"], (n, kw))
        # what a refused start froze is told by no stop behind it
        t = self._tree("refused-far")
        self._receipt(t)
        built = t.tip
        stop = {"session": "s0", "tip": built, "ended": was, "outcome": "stopped", "build_source": {"build_tip": built, "original_id": A}}
        afr.write_state(t, stop)
        src = afr.frozen_source(t, afr.read_state(t), args(queue_entry={"work": work(C)}))
        self.assertEqual(src, {"build_tip": built, "original_id": None})
        t.tip = self._commit(t, "docs/again.md", "y\n")
        refused = {"session": "s1", "tip": built, "ended": "2026-12-25T02:00:00+00:00", "outcome": "never-started", "gate": afr.REFUSED,
                   "build_source": src, "prev_stop": stop}
        self.assertEqual(self._roads(t, refused, C), [None] * 3)
        self.assertEqual(self._roads(t, self._far_end(t, "stopped", work(C), work_tips=[built]), C), [None] * 3)

    def test_a_runs_landing_is_of_the_work_that_run_planned(self):
        """A changed brief's answer and a put that could not plan leave another build's work on the entry until the run plans."""
        t = self._tree("planned")
        t.tip = self._commit(t, "src/a.py", "the second build\n")
        entry = {"repo": "shop", "branch": t.branch, "tip": t.tip, "work": work(A), "state": "claimed", "claimed_by": "host",
                 "running_on": "host", "job": "label"}

        class Store:
            def __init__(self, e):
                self.e, self.ops = e, []

            def view(self):
                return {"k": self.e}, ""

            def do(self, ops, *a, **kw):
                self.ops += ops
                return [dq.ledger_start_op(self.e, dict(ops[0], cond=None))[1]]
        fire = SimpleNamespace(session="s-build", label="label", qid="k", ran_tip="")
        for held in ({}, {"work_tips": [FAR]}):
            for handed, want in ((work(C), work(C)), (None, work(A)), ("{", work(A))):
                s = Store(dict(entry, **held))
                with patch.dict(os.environ, DISPATCH_WORK=handed if isinstance(handed, str) else json.dumps(handed)):
                    self.assertEqual(dq.fire_started(s, "k", {}, fire, "host"), "running")
                self.assertEqual((s.e["work"], s.e.get("work_tips")), (want, held.get("work_tips") if want != work(C) else None))
                if want == work(C):
                    dq.ledger_to_finish(s.e, {"by": "handed"}, t.tip)
                    for loop in (C, None):   # on the build's host, then on another
                        (self._receipt if loop else lambda *a: (Path(t.state_dir) / "build-review.json").unlink())(t, loop)
                        self.assertEqual(afr.frozen_source(t, None, args(queue_entry=s.e))["original_id"], C)
        # dispatch hands its plan to each word that starts a claimed build
        words = [x for x in (s4.B / "dispatch").read_text().splitlines() if '"$Q" started "$f' in x]
        self.assertEqual([x.count('DISPATCH_WORK="${work_json:-}" python3 "$Q" started') for x in words], [1, 1])
        # a finish's own task is no build: its entry keeps the build's work
        s = Store(dict(entry, kind=dq.FINISH))
        with patch.dict(os.environ, DISPATCH_WORK=json.dumps(work(C))):
            self.assertEqual(dq.fire_started(s, "k", {}, fire, "host"), "running")
        self.assertEqual((s.e["work"], "work" in s.ops[0]), (work(A), False))

    def test_a_start_that_could_not_ask_leaves_the_next_to(self):
        late = patch.object(br, "code_patch", side_effect=br.subprocess.TimeoutExpired("git", 1))
        t = self._tree("late")
        self._receipt(t)
        built, top = t.tip, self._commit(t, "docs/plan.md", "S1 done\n")
        t.tip = top
        with late:
            src = br.source_here(t.path, t.branch, top, None, at=top)
            self.assertNotIn("unread", br.finish_links(t.path, t.branch, "s-typed"))
        self.assertEqual(src, {"build_tip": top, "unread": True})
        run = {"session": "s0", "tip": top, "ended": "2026-12-25T01:00:00+00:00", "outcome": "stopped", "build_source": src}
        for how in ("stopped", "died"):
            self.assertEqual(self._roads(t, dict(run, outcome=how), C), [A, C, A], how)
        self.assertEqual(afr.source_links(run, "acme/shop", 7), {"build_tip": top, "pr_ref": "acme/shop#7"})
        afr.write_state(t, run)   # nor does its end on another host take it as asked
        self.assertEqual(self._roads(t, self._far_end(t, "stopped"), C), [A, C, A])
        # after a finish that has a word, a slow start keeps none open: that word goes with its record
        landed = dict(run, tip=built, outcome="launched", build_source={"build_tip": built, "original_id": A})
        with late:
            src = br.source_here(t.path, t.branch, top, landed, at=top)
        self.assertEqual(src, {"build_tip": top})
        self.assertEqual(self._roads(t, dict(run, build_source=src), C)[::2], ["no key"] * 2)

    def test_a_far_ends_record_outlives_a_stamp_that_fails(self):
        t = self._tree("torn")
        afr.write_state(t, {"session": "s0", "tip": t.tip, "ended": "2026-12-25T01:00:00+00:00", "outcome": "stopped"})
        with patch.object(dq, "work_reads", side_effect=OSError("gone")), patch.object(dq, "event") as said:
            self.assertNotIn("build_source", self._far_end(t, "stopped", work(C)))
        self.assertEqual(said.call_args.args, ("tomb-source-error",))

    def test_a_slow_git_costs_a_start_ten_seconds_at_most(self):
        t = self._tree("slow")
        self._receipt(t)
        built, now, asked = t.tip, [0.0], []
        t.tip = self._commit(t, "docs/plan.md", "S1 done\n")
        run = {"session": "s0", "tip": built, "ended": "x", "outcome": "stopped", "build_source": {"build_tip": built, "original_id": None}}

        def slow(*a, timeout=None, **kw):
            asked.append(timeout)
            now[0] += timeout * 2   # its two diffs, each cut at its bound
            raise br.subprocess.TimeoutExpired("git", timeout)
        for prev, want in ((None, {"unread": True}), (run, {"build_tip": built, "original_id": None})):
            now[0], start = 0.0, len(asked)
            with patch.object(br, "code_patch", side_effect=slow), patch.object(br, "time", SimpleNamespace(monotonic=lambda: now[0])):
                self.assertEqual(br.source_here(t.path, t.branch, t.tip, prev), want)
            self.assertGreater(len(asked), start)
            self.assertLessEqual(now[0], br.SOURCE_S + 0.1)

    def test_a_vendor_review_round_is_tied_before_its_brief_moves_the_branch(self):
        t = self._tree("vendor")
        built = t.tip
        end = self._commit(t, "src/a.py", "what its review changed\n")
        afr.write_state(t, {"session": "s0", "tip": built, "end_tip": end, "ended": "x", "outcome": "stopped",
                            "build_source": {"build_tip": built, "original_id": A}})
        gate, seen = self.root / "gate", []
        gate.write_text("#!/bin/sh\nprintf '{}\\n'\n")
        gate.chmod(0o755)
        said = {"landing_reviewer": "codex", "review_gate": gate, "review_lane": {"build_loop": True}, "landing_floor": None,
                "landing_vendor_refusal": None, "covers": (False, "x"), "landing_standing": None, "landing_read": (None, None),
                "landing_owed": (None, None)}
        with patch.multiple(br, log_fix_link=lambda d, wt, rel: seen.append(d), **{
                k: (lambda v: lambda *a, **kw: v)(v) for k, v in said.items()}):
            rc, line = br.landing_review(t.path, "main", write=True, intent="x")
        self.assertEqual((rc, [d.get("original_id") for d in seen]), (0, [A]), line)

    def test_a_typed_finish_goes_on_from_the_stop_before_it(self):
        t = self._tree("typed")
        t.tip = self._commit(t, "src/a.py", "what its review changed\n")
        src = {"build_tip": FAR, "original_id": A}
        afr.write_state(t, {"session": "s1", "tip": FAR, "ended": "x", "outcome": "stopped", "end_tip": t.tip, "build_source": src})
        d = br.fresh_record(t.path, t.branch, str(self.repo), "s-typed", "finish")
        self.assertEqual({k: d.get(k) for k in src}, src)
        self.assertEqual(afr.frozen_source(t, afr.read_state(t), args()), src)

    def test_a_start_never_fetches_what_its_clone_lacks(self):
        t = self._tree("partial")
        self._git(self.repo, "push", "-q", "origin", t.branch)
        origin, part, trace = self._git(self.repo, "remote", "get-url", "origin"), self.root / "partial-clone", self.root / "trace"
        self._git(origin, "config", "uploadpack.allowFilter", "true")
        self._git(self.root, "clone", "-q", "--filter=blob:none", "-b", t.branch, "file://" + origin, str(part))
        t.path = str(part)
        with patch.dict(os.environ, GIT_TRACE=str(trace)):
            got = afr.frozen_source(t, None, args(queue_entry={"work": work(A), "work_tips": ["1" * 40, t.tip]}))
        self.assertEqual(got["original_id"], A)
        self.assertIn("merge-base", trace.read_text())
        self.assertNotIn("fetch", trace.read_text())
        self.assertNotIn("GIT_ALLOW_PROTOCOL", os.environ)

    def test_work_taken_by_the_branchs_name_counts_on_top_of_its_job_alone(self):
        t = self._tree("parked")
        stopped, t.tip = t.tip, self._commit(t, "src/a.py", "reworked\n")

        def said(*tips):
            return afr.frozen_source(t, None, args(queue_entry={"work": work(A), "work_tips": list(tips)})).get("original_id")
        self.assertEqual(said(stopped), A, "stopped, then reworked")
        self.assertEqual(said(FAR, stopped), A)
        for tips in ((), (FAR,), (None,)):
            self.assertIsNone(said(*tips), "a branch reset to other work: %s" % (tips,))

    def test_a_finish_the_yard_gave_way_to_keeps_the_hand_over(self):
        t = self._tree("yard")
        t.build_source, handed = {"build_tip": t.tip, "original_id": A}, t.tip
        t.tip = self._commit(t, "src/a.py", "restacked\n")
        self.assertEqual(afr.frozen_source(t, None, args()), {"build_tip": handed, "original_id": A})

    def test_a_relaunch_keeps_what_the_first_run_froze(self):
        t = self._tree("again")
        for oid in ({"original_id": A}, {"original_id": None}, {}):
            src = dict({"build_tip": FAR}, **oid)
            afr.write_state(t, {"session": "s1", "tip": FAR, "ended": "x", "outcome": "stopped", "gate": "no-landing",
                                "end_tip": t.tip, "build_source": src})
            prev = afr.read_state(t)
            self.assertEqual(prev["build_source"], src, "a null survives the file")
            self.assertEqual(afr.frozen_source(t, prev, args()), src, "the first hand-over's tip, not the reworked one")
            refused = {"session": "s2", "tip": t.tip, "ended": "y", "outcome": "never-started", "gate": afr.REFUSED,
                       "prev_stop": {k: prev[k] for k in afr.STOP_KEYS if prev.get(k) is not None}}
            self.assertEqual(afr.frozen_source(t, refused, args()), src, "a refused start between them hides nothing")
        prev["build_source"] = {"build_tip": FAR, "original_id": A}
        self.assertIsNone(afr.frozen_source(t, prev, args(queue_entry={"work": work(C)}))["original_id"])
        t.tip = self._commit(t, "src/b.py", "x\n")
        self.assertEqual(afr.frozen_source(t, prev, args()), {"build_tip": t.tip}, "a commit that run never left")

    def test_a_finishs_review_names_the_build_never_its_own_task(self):
        t = self._tree("review")
        runs = self.root / "own/Library/Logs/claude-weekly/run-seed-runs"
        self._write(runs, "20261225-000000-shop.x.s-finish.json", json.dumps(
            {"session": "s-finish", "repo": str(self.repo), "work": work(C)}))

        def links(session):
            d = br.fresh_record(t.path, t.branch, str(self.repo), session, "finish")
            return {k: d[k] for k in ("original_id", "build_tip") if k in d}
        self.assertEqual(links("s-finish"), {})
        self._receipt(t)
        self.assertEqual(links("s-typed"), {"build_tip": t.tip, "original_id": A}, "typed in a tab: the build loop's own record")
        for src in ({"build_tip": FAR, "original_id": A}, {"build_tip": FAR, "original_id": None}, {"build_tip": FAR}):
            afr.write_state(t, {"session": "s-finish", "tip": t.tip, "build_source": src})
            self.assertEqual(links("s-finish"), src, "what the landing froze, unknown too, over any weaker source")

    def test_a_reopened_finish_loop_keeps_the_build_it_lands(self):
        t = self._tree("woken")
        src, run = {"build_tip": FAR, "original_id": A}, {"session": "s-woken", "tip": FAR}
        afr.write_state(t, dict(run, build_source=src))
        rec = Path(t.state_dir) / "build-review-finish.json"
        for ended, args_ in ((None, ("end", "--outcome", "held", "--why", "x")),
                             ("x", ("round", "--found", "0", "--fixed", "0", "--check", "green"))):   # the answer woke it, its run over
            afr.write_state(t, dict(run, build_source=src, ended=ended, outcome=ended and "stopped"))
            r = self._br(t.path, "s-woken", *args_, "--phase", "finish")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual({k: json.loads(rec.read_text()).get(k) for k in src}, src)

    def _row(self, t, st, outcome="stopped", gate="no-landing", pr=7, yard=False):
        st = dict({"session": "s-fin", "started": "2026-12-25T00:00:00+00:00", "tip": t.tip}, **st)
        with patch.multiple(afr, LOGS=str(self.logs), rotation_gate=lambda p: (None, {}), transcript_cost=lambda s: {},
                            run_record=lambda s: (None, None), slug=lambda t: "o/shop", main_red_of=lambda *a: None,
                            landing_dials=lambda p: {}):
            if yard:
                afr.yard_stamp_row(t, dict(st, outcome="launched", ended="2026-12-25T01:00:00+00:00", pr=pr))
            else:
                self.assertIsNone(afr.rotation_row(t, st, outcome, gate, pr))
        return json.loads((self.logs / afr.ROTATION_LOG).read_text().splitlines()[-1])

    def _exported(self, row):
        """ROW as the export writes it, once the push and trim's own read are seen to say the same of it."""
        f, out, reg = self.root / "one.jsonl", self.root / "pushed", ({"repos": {}, "scopes": {}}, None)
        f.write_text(json.dumps(row) + "\n")
        out.mkdir(exist_ok=True)
        got = json.loads(ur.export_jsonl(f, (lambda r: True, lambda *a: True))[0][0])
        ur.fence_records({"one.jsonl": f}, out, reg, ur.snapshot_fence(reg), lambda x: False, set(), {row["session"]})
        self.assertEqual(json.loads((out / "one.jsonl").read_text()), got, "the push")
        if tl:
            self.assertEqual(list(tl.stamped([str(f)])), [got], "trim's read")
        return got

    def test_a_row_links_its_build_wherever_it_is_written(self):
        t = self._tree("rows")
        src = {"build_tip": t.tip, "original_id": A}
        want = dict(src, pr_ref="o/shop#7")
        gone = SimpleNamespace(**dict(vars(t), path=str(self.root / "gone")))
        for tree, yard in ((t, False), (t, True), (gone, False)):   # another session's and host's end, its worktree removed
            row = self._row(tree, {"build_source": src}, yard=yard)
            self.assertEqual({k: row.get(k) for k in want}, want)
            self.assertNotIn("landed_head", row, "no merge is proved yet")
            self.assertEqual(self._exported(row), row, "a real row leaves this host whole")
        self.assertIsNone(self._exported(self._row(t, {"build_source": {"build_tip": t.tip, "original_id": None}}))["original_id"])
        self.assertFalse({"original_id", "build_tip", "pr_ref"} & set(self._row(t, {}, pr=None)))

    def test_an_unread_size_is_no_missing_stamp(self):
        t = self._tree("sizes")
        read = self._row(t, {})
        self.assertEqual((read["size_pair"]["code"], read["split_band"]), (21, "lt100"))
        with patch.object(afr, "_lander", return_value=SimpleNamespace(diff_size_stamp=lambda *a, **kw: None,
                                                                               planned_pair_of=lambda *a: None)):
            row = self._row(t, {})
        self.assertEqual((SIZES - set(row), row["size_pair"], row["band"]), (set(), None, None), "asked, and it did not read")
        with patch.object(afr, "_lander", return_value=None):
            row = self._row(t, {})
            self.assertFalse((SIZES | {"band_version"}) & set(row), "nothing could ask")
        gone = SimpleNamespace(**dict(vars(t), path=str(self.root / "gone"), primary=str(self.root / "gone-too")))
        pair = read["size_pair"]
        kept = self._row(gone, {"pre_size": {"stamps": {"planned_pair": pair, "band": None}}})
        self.assertEqual((kept.get("planned_pair"), SIZES & set(kept)), (pair, {"planned_pair"}), "what its start saved")
        self.assertEqual(self._exported(row), row)
        row = self._row(t, {"band_version": 1, "size_pair": None, "band": None})
        self.assertEqual((row["size_pair"], "split_band" in row), (None, False), "what the run stamped, never filled in here")

    def test_a_proved_merge_names_the_head_that_landed(self):
        t = self._tree("settle")
        row = dict(self._row(t, {"build_source": {"build_tip": t.tip, "original_id": A}}), base="main", base_tip="b" * 40, pushed=FAR)
        links = {"original_id": A, "build_tip": t.tip, "pr_ref": "o/shop#7", "landed_head": FAR}
        pr = {"state": "closed", "merged_at": "2026-12-25T02:00:00Z", "merged_by": {"login": "x"}, "merge_commit_sha": "e" * 40,
              "additions": 3, "deletions": 0, "base": {"ref": "main"}, "head": {"sha": FAR}}
        with patch.object(afr.common, "api", return_value=(200, pr)):
            row.update(afr.settle_landing(row, [row]))
        self.assertEqual({k: row.get(k) for k in links}, links, "stopped, then settled, at the tip the finish curated")
        self.assertEqual(self._exported(row), row)
        odd = dict(row, landing=None, pushed="d" * 40)
        with patch.object(afr.common, "api", return_value=(200, pr)):
            self.assertNotIn("landed_head", afr.settle_landing(odd, [odd]), "a merge of another head proves nothing of this one")
        with patch.object(afr, "LOGS", str(self.logs)):
            self.assertTrue(afr._verdict_settle_rotation(t, {"session": "s-fin", "pr": 7, "head": FAR}, "2026-12-25T02:00:00Z"))
        last = json.loads((self.logs / afr.ROTATION_LOG).read_text().splitlines()[-1])
        self.assertEqual({k: last.get(k) for k in links}, links)
        # a launched row learns it as its two days end
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3 * 86400))
        api = [(200, dict(pr, merged_at=at)), (200, []), (200, [])]
        row = {"slug": "o/shop", "pr": 7, "primary": str(self.repo)}
        with patch.object(afr.common, "api", side_effect=api), patch.object(afr, "git", return_value=str(int(time.time()))):
            self.assertTrue(afr.settle_row(row, time.time()))
        self.assertEqual((row["pr_ref"], row["landed_head"]), ("o/shop#7", FAR))

    def test_a_stopped_landings_fix_round_is_tied_to_its_build(self):
        for by in ("typed", "handed", "yolo", "dnd"):   # default, yolo and dnd alike, the landing switch never asked
            t = self._tree("fix-" + by)
            st = {"session": "s-" + by, "started": "2026-12-25T00:00:00+00:00", "tip": t.tip, "by": by, "outcome": "stopped",
                  "gate": "G3", "build_source": {"build_tip": t.tip, "original_id": A}}
            rel = "docs/handoff/2026-12-25-fix-%s.md" % by
            end = self._commit(t, rel, "Task: fix the findings\n" + FIX)
            with patch.object(afr.common, "autofinish_landings", side_effect=AssertionError("asked")):
                afr.link_fix_round(t, st, end)
            row = self._links()[-1]
            self.assertEqual({k: row[k] for k in ("session", "branch", "original_id", "relation", "fix_kind", "fix_blob")},
                             {"session": "s-" + by, "branch": t.branch, "original_id": A, "relation": "retry", "fix_kind": "landing",
                              "fix_blob": self._git(t.path, "rev-parse", "HEAD:" + rel)})
            self.assertEqual({k: row[k] for k in ("fix_kind", "fix_blob")}, rw.fix_links(t.path, rel), "the run that takes it says the same")
            self.assertEqual(self._exported(row), row)
        n = len(self._links())
        for why, end_, over in (("launched", end, {"outcome": "launched"}), ("a later commit", FAR, {}), ("started on it", end, {"tip": end}),
                                ("a build not known", end, {"build_source": {"build_tip": t.tip}}), ("no source", end, {"build_source": None}),
                                ("two owners", end, {"build_source": {"build_tip": t.tip, "original_id": None}})):
            afr.link_fix_round(t, dict(st, **over), end_)
            self.assertEqual(len(self._links()), n, why)
        self._commit(t, rel, "Task: fix the findings\n" + FIX.replace("## Fix", "## Build fix"))
        afr.link_fix_round(t, st)
        self.assertEqual(len(self._links()), n, "a park's own round is build-review's to link")

    def test_the_round_a_finish_was_handed_prepared_is_no_new_one(self):
        t = self._tree("handed")
        rel, mail = "docs/handoff/2026-12-19-handed.md", "test" + "@" + "example.invalid"
        brief = "Task: x\n" + FIX
        self._commit(t, rel, brief)
        lr.prepare(Path(t.path), "origin/main", "x: prepared\n\nBody.\n\nCo-Authored-By: Test <%s>\n" % mail, brief=Path(t.path) / rel,
                   identity=("Test", mail))
        t.tip = self._git(t.path, "rev-parse", "HEAD")
        self.assertFalse((Path(t.path) / rel).exists(), "its brief is off the prepared tip")
        st = {"session": "s-handed", "started": "2026-12-25T00:00:00+00:00", "tip": t.tip, "outcome": "stopped",
              "build_source": {"build_tip": t.tip, "original_id": C}}
        for rebased in (False, True):   # stopped with that brief put back, on the prepared tip and past /finish's own rebase
            if rebased:
                self._git(t.path, "reset", "-q", "--hard", "main")
                self._commit(t, "docs/main.md", "main moved\n")
                self._git(t.path, "cherry-pick", t.tip)
            self._commit(t, rel, brief)
            afr.link_fix_round(t, st)
            self.assertEqual(self._links(), [], "rebased: %s" % rebased)
        self._commit(t, rel, brief.replace("src/a.py:1", "src/a.py:2"))
        afr.link_fix_round(t, st)
        self.assertEqual([x["original_id"] for x in self._links()], [C], "a round of its own is")

    def test_a_live_runs_end_links_its_fix_round(self):
        t = self._tree("live")
        st = {"session": "s-live", "started": "2026-12-25T00:00:00+00:00", "tip": t.tip, "by": "handed", "rule": "C", "window": None,
              "account": None, "build_source": {"build_tip": t.tip, "original_id": A}}
        end = self._commit(t, "docs/handoff/2026-12-25-live.md", "Task: x\n" + FIX)
        said = {"read_outcome": ("stopped", None, "G3", ["x"]), "comment": (None, ""), "landing_fields": {}, "automerge_at_end": None,
                "landing_size_stamps": {}, "host_fault": None, "rotation_row": None, "finished_word": None, "try_end": None,
                "write_state": None, "stop_doc_line": ""}
        with patch.multiple(afr, LOGS=str(self.logs), **{k: (lambda v: lambda *a, **kw: v)(v) for k, v in said.items()}):
            afr.record(t, st, 0, 0, None, [], end_tip=end)
        self.assertEqual([(x["session"], x["original_id"]) for x in self._links()], [("s-live", A)])

    def test_a_dead_runs_fix_round_is_linked_once_its_lock_is_free(self):
        t = self._tree("dead")
        afr.write_state(t, {"session": "s-dead", "started": "2026-12-25T00:00:00+00:00", "tip": t.tip, "by": "handed",
                            "build_source": {"build_tip": t.tip, "original_id": A}})
        self._commit(t, "docs/handoff/2026-12-25-dead.md", "Task: x\n" + FIX)
        seen, real = [], afr.link_fix_round
        free = {"release": [], "comment": (None, ""), "finished_word": None, "try_end": None, "rotation_row": None}
        with patch.multiple(afr, LOGS=str(self.logs), runlog_of=lambda *a: "none", **{
                k: (lambda v: lambda *a, **kw: v)(v) for k, v in free.items()}), \
                patch.object(afr, "drop_start_lock", side_effect=lambda h, drop=afr.drop_start_lock: (seen.append("free"), drop(h))), \
                patch.object(afr, "link_fix_round", side_effect=lambda *a: seen.append("later" if a[3:] and a[3] else "link") or real(*a)):
            self.assertIn(" died ", afr.bury(t, "its waiter died"))
        self.assertEqual((seen, [x["session"] for x in self._links()]), (["later", "free", "link"], ["s-dead"]))
        self.assertIsNone(t.fix_link)

    def test_a_dead_run_keeps_the_commit_its_review_left(self):
        for oid in (None, A):
            t = self._tree("dead-%s" % bool(oid))
            afr.write_state(t, {"session": "s-dead", "started": "2026-12-25T00:00:00+00:00", "tip": t.tip, "by": "handed",
                                "build_source": {"build_tip": t.tip, "original_id": oid}})
            t.tip = self._commit(t, "src/a.py", "what its review changed\n")
            free = {"release": [], "comment": (None, ""), "finished_word": None, "try_end": None, "rotation_row": None, "runlog_of": "none"}
            with patch.multiple(afr, LOGS=str(self.logs), **{k: (lambda v: lambda *a, **kw: v)(v) for k, v in free.items()}), \
                    patch.object(afr.common, "read_owner_head", lambda *a: t.tip, create=True):
                self.assertIn(" died ", afr.bury(t, "its waiter died"))
            self.assertEqual(self._roads(t, afr.read_state(t), C), [oid, None, oid])
            # a stamp's word alone: the lander's restart road still refuses a commit past the dead run's start
            self.assertIn("is past the stop's tip", str(afr.moved_since_stop(t, afr.read_state(t), "restart")))

    def test_no_start_reads_what_was_frozen(self):
        # one state with and without its source: every refusal and stop tip reads alike
        t = self._tree("alike")
        base = {"session": "s1", "tip": t.tip, "ended": "2026-12-25T00:00:00+00:00", "outcome": "stopped", "gate": "no-landing"}
        with_it = dict(base, build_source={"build_tip": FAR, "original_id": A})
        self.assertEqual(afr.stop_tips(base), afr.stop_tips(with_it))
        self.assertEqual(afr.chain_refusal(t, base), afr.chain_refusal(t, with_it))


if __name__ == "__main__":
    unittest.main(verbosity=1)

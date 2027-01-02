"""A vendor build's early redesign (early-redesign S2), taken by run-vendor from a verified round to its patch, its split or
its promotion. test_vendor.py mixes these cases into VendorTests, on test_split_road.py's fixture: the launcher runs in this
process, build-review, git and the copies are real, and the turns, the reviewers, the judge and CI are stand-ins."""
import contextlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

import buildend
import planmerge
import vendorlib as v
import vendorreview
from test_split_handover import B
from test_split_resume import SplitResumeCases
from test_split_road import BRANCH, BRIEF, DOC, PLAN, REF, git

WANT = BRIEF + "Done means: the list is sorted; the check is green.\n"
PILOT = {"shop.py": "b = 2\n" * 40, "tests/test_shop.py": "def test_a(): pass\n" * 8}
CASE = "def test_the_export_is_sorted(): pass\n"
REBUILT = "Rebuilt.\nREGRESSION: `tests/test_shop.py` — `test_the_export_is_sorted`\n"
RULING = """REDESIGN_RULING
VERDICT: %s
WIDENS: none
ROOT_CAUSE: sorting is left to each caller (F1, F3)
THROW_AWAY: the sort in every caller
NEW_APPROACH: one sorted list from its maker
KEEP_FROM_PILOT: the export and its tests
DONE_MEANS_CHECK: %%s
END_RULING
"""
PROPOSAL = """PROPOSE_REDESIGN
FINDINGS: F1, F2, F3
ASSUMPTION: each caller sorts by one key
COUNTEREXAMPLE: F1: two callers sort by two keys, and the export mixes them
WHY_PATCHING_LEAKS: the next caller sorts for itself again
SMALLER_ALTERNATIVE: one sorted list from its maker
END_PROPOSAL
"""
HANDED = v.common.PENDING_PREFIX + "dispatch's launch (autofinish-run)"
# build-review with a judge that answers from `ruling`: what the round ref on origin ended in when it was asked goes to `judged`
SHIM = """import contextlib, json, os, signal, sys, time
sys.path.insert(0, %r)
import vendorhandover, vendorlib as v, vendorredesign as r
top = os.path.dirname(os.path.abspath(__file__))
m = vendorhandover.review_tool()
m.review_lane = lambda wt, head=None, full=False, base=None: {'name': 'full', 'build_loop': True, 'round_cap': None}
def seat(*a, **k):
    if os.path.exists(top + '/no-seat'):
        raise v.Held('held: no vendor is free')
    return {'site': r.ROLE, 'provider': 'codex', 'model': 'm', 'effort': 'high', 'fallback': 'same'}
def judge(wt, builder, base, head, report, held, brief, proposed=None, **k):
    with open(top + '/judged', 'a') as f:
        f.write(json.dumps([v.git(wt, 'ls-remote', 'origin', %r).split()[0], bool(proposed)]) + '\\n')
    while os.path.exists(top + '/slow'):
        time.sleep(0.1)
    said = open(top + '/ruling').read()
    if '%%s' in said:
        said %%= '\\n'.join('%%s: kept — its maker sorts it' %% c for c in held)
    if os.path.exists(top + '/writes'):
        raise v.Tainted('the judge wrote into the worktree')
    return dict(r.ruling(said, held, r.severe(report)), role=None, cost={'codex': {'output_tokens': 50}})
r.seat, r.judge = seat, judge
net = r._br().net
def cut(wt, *a, **k):   # origin goes as the promotion's push leaves
    if '--atomic' in a and os.path.exists(top + '/cut'):
        v.git(wt, 'remote', 'set-url', 'origin', top + '/gone.git')
    got = net(wt, *a, **k)
    if '--atomic' in a and os.path.exists(top + '/term'):   # the launcher's stop meets the promotion before it is settled
        os.kill(os.getpid(), signal.SIGTERM)
    return got
r._br().net = cut
if '--found' in sys.argv and os.path.exists(top + '/held'):   # what each ask to promote is answered, while a line is left
    first, _, rest = open(top + '/held').read().partition('\\n')
    open(top + '/held', 'w').write(rest)
    if first:
        sys.exit(print(first, file=sys.stderr) or 4)
sys.exit(m.main(sys.argv[1:]))
""" % (str(B), REF)
# `check` for the branch and for a replacement's copy: `ci` says how a copy's ends, one line for each ask, the last one again
CI = """import os, subprocess, sys
top, at = os.path.dirname(os.path.abspath(__file__)), sys.argv[1]
if "--road" in sys.argv:
    sys.exit(print(open(top + "/road").read()))
git = lambda *a: subprocess.run(["git", "-C", at, *a], capture_output=True, text=True, check=True).stdout.strip()
copy = os.path.realpath(at) != os.path.realpath(top + "/WT")
open(top + "/checks", "a").write("%s %s\\n" % ("copy" if copy else "branch", git("rev-parse", "HEAD")))
code, said = 0, "DONE 2/2"
if copy:
    ends = open(top + "/ci").read().splitlines()
    if len(ends) > 1:
        open(top + "/ci", "w").write("\\n".join(ends[1:]))
    code, said = ends[0].split(" ", 1)
elif subprocess.run(["git", "-C", at, "merge-tree", "--write-tree", git("ls-remote", "origin", "refs/heads/main").split()[0], "HEAD"],
                    capture_output=True).returncode == 1:   # as GitHub reads a conflict with main: it runs no CI there
    code, said = 1, "FAILED main moved; PR #9 reads DIRTY"
if "--out" in sys.argv:
    out = sys.argv[sys.argv.index("--out") + 1]
    os.makedirs(out, exist_ok=True)
    if not copy and os.path.exists(top + "/red-first"):   # the branch's first check alone
        os.remove(top + "/red-first")
        code, said = 1, "10:00 rc=1 3s pilot-case\\nFAILED 1/2"
    open(out + "/summary", "w").write(said + "\\n")
sys.exit(int(code))
"""


class EarlyRoadCases(SplitResumeCases):
    nudged = ""   # what a turn sent back for its typed result says

    def early(self, counts=(8, 0), verdict="REDESIGN_IN_PLACE", mode="arm", rebuilt=None, limits=(), ruling=None, answers=(),
              ci="0 DONE 2/2", road="ci", brief=WANT, **more):
        """road() with COUNTS findings, the replacement's own review among them, a judge that says VERDICT (or RULING whole), and
        REBUILT(folder), what the fresh turn does in its copy. ANSWERS are the fix turns' own, in turn; a None is the builder's
        ordinary commit, a function what it does in the worktree. CI and ROAD are what the check of a copy, and `check --road`, say."""
        top, answers = self.root, iter(answers)
        for name, text in {"early.py": SHIM, "ruling": ruling or RULING % verdict, "ci": ci, "road": road,
                           "early-check": "#!%s\n%s" % (sys.executable, CI.replace("/WT", "/" + os.path.relpath(self.wt, top)))}.items():
            (top / name).write_text(text)
        (top / "early-check").chmod(0o755)
        (self.wt / "tests").mkdir(exist_ok=True)
        if not (self.repo / DOC).exists():   # the plan is main's: a step is judged by the tree its branch left
            (self.repo / DOC).parent.mkdir(exist_ok=True)
            (self.repo / DOC).write_text(PLAN)
            git(self.repo, "add", DOC)
            git(self.repo, "commit", "-qm", "plan")
            git(self.repo, "push", "-q", "origin", "main")
            git(self.wt, "merge", "-q", "--no-edit", "main")
        self.asks, self.fixes, real = [], [], subprocess.Popen

        def started(argv, *a, **k):
            if isinstance(argv, list) and len(argv) > 2 and Path(str(argv[1])).name == "build-review" and argv[2] in ("approach", "rebuild"):
                self.asks.append([str(x) for x in argv[2:]])
                self.verbs.append(self.asks[-1])
                argv = [argv[0], str(top / "early.py"), *argv[2:]]
            return real(argv, *a, **k)

        def turns(wt, prompt):
            if wt != self.wt:
                (rebuilt or self.smaller)(wt)
                return {"last_answer": REBUILT, "cost": {}, "conversation": "other"}
            if "Fix only the confirmed" in prompt:
                self.fixes.append(prompt)
                said = next(answers, None)
                if said and not callable(said):
                    self.s2_done(wt)
                return said(wt) if callable(said) else said
            if self.nudged and "typed result" in prompt and prompt.startswith(buildend.NUDGE[:40]):
                self.s2_done(wt)
                return self.nudged
            if more.get("again"):   # the retry's own work, unlike the first run's
                (wt / "f.py").write_text("built again\n")
                git(wt, "commit", "-qam", "again")
                self.s2_done(wt)
                return "Built."
            return None
        s = self.road(counts=counts, brief=brief, also=PILOT, turns=turns,
                      extra=(patch.object(subprocess, "Popen", side_effect=started), patch.object(v.common, "CONFIG", self.config_copy())),
                      limits=dict({"diverge-early-mode": mode}, **dict(limits)), VENDOR_CHECK=str(top / "early-check"),
                      **{"VENDOR_EARLY_WAIT_S": "0", **more})
        self.assertFalse([x for x in self.wt.parent.iterdir() if "redesign" in x.name], "no copy is left")
        return s

    def anew(self):
        """The fixture as a case starts with it, for the next of its variants."""
        self.doCleanups()
        shutil.rmtree(self.root, ignore_errors=True)
        Path(os.environ["BUILD_REVIEW_LOG"]).unlink(missing_ok=True)
        self.setUp()

    def smaller(self, at):
        (at / "shop.py").write_text("c = 3\n" * 20)
        (at / "tests/test_shop.py").write_text("def test_a(): pass\n" * 7 + CASE)

    def judged(self):
        path = self.root / "judged"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def rows(self, kind="early-redesign"):
        path = Path(os.environ["BUILD_REVIEW_LOG"])
        rows = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
        return [x for x in rows if x.get("kind") == kind and x.get("branch") == BRANCH]

    def patched(self, s, fixes=1, outcome="clean"):
        """The ordinary road: every fix is the builder's own, on the code that was reviewed, and nothing was replaced."""
        self.assertEqual((s["outcome"], len(self.fixes)), (outcome, fixes), s["end_reason"] + self.said)
        self.assertNotIn("redesign-auto", git(self.wt, "log", "--format=%B", "origin/main..HEAD") + "".join(self.trailers()))
        self.assertEqual((self.wt / "shop.py").read_text(), PILOT["shop.py"])
        self.assertNotIn("no longer holds the approach", "".join(self.fixes))

    def test_early_a_replacement_is_reviewed_whole_in_its_copy_then_promoted_as_one_commit(self):
        s = self.early(counts=(8, 2, 0))
        self.assertEqual(s["outcome"], "clean", s["end_reason"] + self.said)
        self.assertEqual([a[2:3] for a in self.asks if a[0] == "rebuild"], [["--made"], ["--finish"], ["--finish"]], s["end_reason"] + self.said)
        new = s["early"][-1]["promoted"]
        old = git(self.wt, "rev-parse", new + "^")
        self.assertEqual(git(self.wt, "rev-list", "--count", old + ".." + new), "1", "one forward commit")
        self.assertEqual((git(self.wt, "show", new + ":shop.py") + "\n", git(self.wt, "show", old + ":shop.py") + "\n"),
                         ("c = 3\n" * 20, PILOT["shop.py"]))
        # its review's findings are the round's own: fixed on the new code, by a builder told whose it is
        self.assertEqual(len(self.fixes), 1)
        self.assertIn("no longer holds the approach you wrote", self.fixes[0])
        self.assertIn(new, self.fixes[0])
        self.assertEqual(self.fixes[0].count("verdict: WRONG"), 2)
        order = [x[0] if x[0] != "rebuild" else x[2] for x in self.verbs if x[0] in ("review", "approach", "rebuild", "round")]
        self.assertEqual(order[:7], ["review", "approach", "--made", "--finish", "review", "--finish", "round"])
        self.assertEqual([x["outcome"] for x in self.rows()], ["replaced"])
        self.assertTrue([t for t in self.trailers() if t.startswith("redesign-auto ") and "pre=" + old in t], self.trailers())
        self.assertEqual(self.origin_tip(), git(self.wt, "rev-parse", "HEAD"))
        self.assertIn("branch " + new, (self.root / "checks").read_text(), "the promoted commit's own check")

    def test_early_the_reservation_is_on_origin_before_the_judge(self):
        s = self.early(counts=(8, 0), verdict="PATCH")
        self.patched(s)
        (tip, proposed), = self.judged()
        self.assertFalse(proposed)
        self.assertIn("Build-review: approach ", git(self.root / "origin.git", "show", "-s", "--format=%B", tip))
        self.assertEqual(len([t for t in self.trailers() if t.startswith("approach ")]), 1)
        self.assertEqual(s["overhead_cost"]["review_reviewers"]["codex"]["output_tokens"], 50, "the judge's turn is the review's cost")

    def test_early_a_reply_that_does_not_read_patches(self):
        for n, ruling in enumerate(("I would replace it.", "", RULING % "REDESIGN_IN_PLACE" % "nothing")):
            with self.subTest(ruling=ruling[:20]):
                if n:
                    self.anew()
                self.patched(self.early(ruling=ruling or "\n"))
                self.assertEqual((len(self.judged()), self.asks[1:]), (1, []))

    def test_early_a_proposal_that_does_not_stand_patches_and_asks_no_judge(self):
        s = self.early(counts=(4, 0), answers=(PROPOSAL.replace("FINDINGS: F1, F2, F3", "FINDINGS: F9"), None))
        self.patched(s, fixes=2)
        self.assertEqual(self.judged(), [])
        self.assertIn("PROPOSE_REDESIGN", self.fixes[0])
        self.assertNotIn("PROPOSE_REDESIGN", self.fixes[1])

    def test_early_a_standing_proposal_asks_the_judge_and_may_be_promoted(self):
        s = self.early(counts=(4, 0, 0), answers=(PROPOSAL,))
        self.assertEqual((s["outcome"], [p for _, p in self.judged()]), ("clean", [True]), s["end_reason"] + self.said)
        self.assertIn("promoted", s["early"][-1], self.said)
        self.assertEqual(len(self.fixes), 1)

    def test_early_a_proposal_with_a_claim_line_or_no_typed_result_is_still_judged(self):
        self.assertEqual(v.common.ending(HANDED)[0], "handed")
        claimed = PROPOSAL + "\nLeft: issue [sort-key] \u2014 the redesign ends it\n"

        def touched(wt):   # an edit staged and taken back: dirty, and nothing to commit
            was = (wt / "shop.py").read_text()
            (wt / "shop.py").write_text("x = 1\n")
            git(wt, "add", "shop.py")
            (wt / "shop.py").write_text(was)
            self.s2_done(wt)
            return claimed
        for name, said, nudged in (("a claim line", claimed, ""), ("a file touched and put back", touched, ""),
                                   ("no typed result", lambda wt: PROPOSAL, "Recorded.\n\n" + HANDED)):
            with self.subTest(name):
                self.anew()
                self.nudged = nudged
                s = self.early(counts=(4, 0, 0), answers=(said,))
                self.assertEqual((s["outcome"], [p for _, p in self.judged()]), ("clean", [True]), s["end_reason"] + self.said)
                self.assertIn("promoted", s["early"][-1], self.said)
                self.assertNotIn("PROPOSE_REDESIGN", s["last_answer"], "the build's own last word stands for the end to read")
                self.assertEqual(s["builder_trees"], [git(self.wt, "rev-parse", s["early"][-1]["promoted"] + "^{tree}")])
        self.nudged = ""

    def test_early_an_answer_that_only_names_the_word_keeps_its_claim_lines(self):
        for mode, counts in (("off", (4, 0)), ("arm", (4, 0))):
            with self.subTest(mode):
                self.anew()
                said = "I will not use PROPOSE_REDESIGN here.\n\nLeft: issue [sort-key] \u2014 not reached\n"
                s = self.early(mode=mode, counts=counts, answers=(said, None))
                self.assertIn("Left: issue [sort-key]", git(self.wt, "log", "--format=%B", "origin/main..HEAD"), s["end_reason"] + self.said)

    def test_early_an_offered_turn_that_does_neither_is_asked_for_the_fix(self):
        self.patched(self.early(counts=(4, 0), answers=("I would rather think about it.", None)), fixes=2)
        self.assertNotIn("PROPOSE_REDESIGN", self.fixes[1])

    def test_early_no_proposal_is_offered_where_no_judge_could_rule_on_it(self):
        self.patched(self.early(counts=(4, 0), brief=WANT + "Live: the queue\n"))
        self.assertNotIn("PROPOSE_REDESIGN", self.fixes[0])

    def red(self, **how):
        """early() on a round whose own check is red; the prompts the replacement's maker got."""
        (self.root / "red-first").write_text("")
        self.made, real = [], v.turn

        def heard(cli, wt, prompt, *a, **k):
            if wt != self.wt and "Rebuild this branch's change" in prompt:
                self.made.append(prompt)
            return real(cli, wt, prompt, *a, **k)
        with patch.object(v, "turn", heard):
            return self.early(**how)

    def test_early_a_red_round_is_offered_a_proposal_with_what_failed(self):
        self.patched(self.red(counts=(4, 0)))
        for words in ("PROPOSE_REDESIGN", "The check failed", "rc=1 3s pilot-case"):
            self.assertIn(words, self.fixes[0])

    def test_early_a_red_rounds_patch_still_carries_what_failed(self):
        self.patched(self.red(verdict="PATCH"))
        self.assertEqual(len(self.judged()), 1)
        self.assertIn("rc=1 3s pilot-case", self.fixes[0])

    def test_early_a_red_rounds_replacement_is_logged_red(self):
        s = self.red(counts=(8, 0, 0))
        self.assertEqual(s["outcome"], "clean", s["end_reason"] + self.said)
        self.assertIn("promoted", s["early"][-1], self.said)
        self.assertEqual([x.get("reviewed_red") for x in self.rows()], [True])

    def test_early_an_offered_turn_that_fixes_is_the_rounds_fix(self):
        self.patched(self.early(counts=(4, 0)))
        self.assertIn("PROPOSE_REDESIGN", self.fixes[0])
        self.assertEqual((self.judged(), len(self.asks)), ([], 1))

    def test_early_evidence_no_judge_may_have_asks_none(self):
        for name, kw in (("too few findings", {"counts": (2, 0)}), ("no chance left", {"limits": {"early-redesign-max": "0"}}),
                         ("a live system", {"brief": WANT + "Live: the queue\n"}), ("no seat", {"files": ("no-seat",), "asks": 3}), ("no CI", {"road": "local — no CI declared"})):
            with self.subTest(name):
                self.anew()
                for x in kw.pop("files", ()):
                    (self.root / x).write_text("")
                asks = kw.pop("asks", 1)
                self.patched(self.early(**kw))
                self.assertEqual((self.judged(), self.rows(), [a[0] for a in self.asks]), ([], [], ["approach"] * asks), self.said)
                self.assertFalse([t for t in self.trailers() if t.startswith("approach ")])

    def test_early_a_candidate_that_fails_leaves_the_repair_on_the_reviewed_head(self):
        def grown(at):
            self.smaller(at)
            (at / "shop.py").write_text("c = 3\n" * 60)

        def bare(at):
            (at / "shop.py").write_text("c = 3\n" * 20)
        for name, kw, asks in (("red", {"ci": "1 FAILED 1/2"}, 2), ("oversized", {"rebuilt": grown}, 1), ("no regression case", {"rebuilt": bare}, 1)):
            with self.subTest(name):
                self.anew()
                self.patched(self.early(**kw))
                self.assertEqual((len(self.judged()), len([a for a in self.asks if a[0] == "rebuild"])), (1, asks), self.said)
                self.assertEqual([x["outcome"] for x in self.rows()], ["discarded"])
                self.assertEqual(self.fixes[0].count("verdict: WRONG"), 8)

    def test_early_a_replacement_with_as_many_findings_is_promoted(self):
        s = self.early(counts=(8, 8, 0))
        self.assertEqual((s["outcome"], [x["outcome"] for x in self.rows()], len(self.fixes)), ("clean", ["replaced"], 1), s["end_reason"] + self.said)
        self.assertIn("no longer holds the approach you wrote", self.fixes[0])
        self.assertIn("no worse", self.fixes[0])
        self.assertEqual(self.fixes[0].count("verdict: WRONG"), 8)

    def test_early_a_replacement_whose_review_is_worse_is_not_promoted(self):
        s = self.early(counts=(8, 9, 0))
        self.patched(s)
        self.assertEqual([x["outcome"] for x in self.rows()], ["discarded"])

    def test_early_a_replacement_whose_review_did_not_end_is_dropped(self):
        self.assertEqual([self.words(SystemExit(x)) for x in (143, "config incomplete")], ["the launcher stopped it", "config incomplete"])
        for said in (v.Refused("the reviewer said nothing"), v.Held("held: vendor review coverage incomplete"), OSError("no such file"),
                     subprocess.TimeoutExpired(["codex", "a", "long", "line"], 9)):
            with self.subTest(said=type(said).__name__):
                self.anew()
                self.patched(self.early(counts=(8, said, 0)))
                row, = self.rows()
                self.assertEqual((row["outcome"], "its review did not end" in row["why"], "codex" in row["why"]), ("discarded", True, False))

    def words(self, err):
        return v.common.load_source("early_build_review", str(B / "build-review"))._err_words(err)

    def test_early_a_hold_of_the_replacement_turn_alone_drops_it(self):
        def held(at):
            raise v.Held("held: vendor verdict holds a credential shape")
        self.patched(self.early(rebuilt=held, counts=(8, 0)))
        row, = self.rows()
        self.assertEqual((row["outcome"], "its turn did not end: held: vendor verdict" in row["why"]), ("discarded", True), row["why"])

    def test_early_a_stop_while_a_promotion_settles_leaves_it_whole(self):
        (self.root / "term").write_text("")
        s = self.early(counts=(8, 0))
        self.assertEqual((s["outcome"], [x["outcome"] for x in self.rows()]), ("clean", ["replaced"]), s["end_reason"] + self.said)
        self.assertEqual((git(self.wt, "status", "--porcelain"), "c = 3" in (self.wt / "shop.py").read_text()), ("", True))

    def test_early_a_confirmed_s1_is_ruled_on_and_owes_a_case(self):
        """S35, a vendor's road: the replacement holds the case the note names, or it is dropped before its check."""
        cased = (RULING % "REDESIGN_IN_PLACE").replace("END_RULING", "S1_CASES: F1: `NAME` — an export of a mixed list comes out sorted\nEND_RULING")
        for name, want in (("test_the_export_is_sorted", "replaced"), ("test_the_second_key", "discarded")):
            with self.subTest(name):
                self.anew()
                self.worded = lambda text: text.replace("[S2]", "[S1]", 1)
                s = self.early(counts=(8, 0), ruling=cased.replace("NAME", name))
                row, = self.rows()
                self.assertEqual((s["outcome"], row["outcome"], row["confirmed_s1"]), ("clean", want, True), s["end_reason"] + self.said)
                if want == "discarded":
                    self.patched(s)
                    self.assertIn("finding F1 has no case of its own in it (test_the_second_key)", row["why"])
                    self.assertNotIn("copy ", (self.root / "checks").read_text())

    def test_early_a_confirmed_s1_beside_a_choice_that_cannot_be_undone_asks_no_judge(self):
        self.worded = lambda text: text.replace("[S2]", "[S1]", 1).rstrip() + "\nReversible: no\n" if text else text
        s = self.early(counts=(8, 0))
        self.assertEqual((self.judged(), self.rows()), ([], []), s["end_reason"])
        self.assertIn("Reversible: no choice", s["early"][0]["why"])

    def test_early_an_unsettled_s1_asks_nothing(self):
        self.worded = lambda text: text.replace("[S2]", "[S1]", 1)   # beside a confirmed one
        self.open_s1 = 1
        try:
            s = self.early(counts=(8,))
        finally:
            self.open_s1 = 0
        self.assertEqual((s["outcome"], self.asks), ("held", []), s["end_reason"])

    def test_early_a_free_builds_replacement_that_changes_a_plan_counted_as_code_is_dropped(self):
        real = v.common.load_source

        def coded(name, path):   # build-review as run-vendor asks it: no folder of prose
            mod = real(name, path)
            if name == "run_vendor_build_review":
                mod.PROSE_RE = re.compile("^TODO")
            return mod

        def back(at):
            self.smaller(at)
            (at / DOC).write_text(PLAN)
        with patch.object(v.common, "load_source", coded):
            self.patched(self.early(rebuilt=back, shape="free", counts=(8, 0)))
        self.assertIn("changes the plan", self.rows()[0]["why"])

    def test_early_a_limit_in_the_replacement_turn_ends_the_run_and_says_so_on_its_line(self):
        def spent(at):
            raise v.LimitStop("usage limit (fixture)")
        s = self.early(counts=(8,), rebuilt=spent)
        self.assertEqual((s["outcome"], self.fixes), ("limit", []), s["end_reason"])
        self.assertIn("usage limit (fixture)", self.rows()[0]["why"])

    def test_early_a_replacement_leaves_the_fix_its_time(self):
        late, real = [0], time.monotonic

        def slow(at):
            self.smaller(at)
            late[0] = 65
        with patch.object(time, "monotonic", lambda: real() + late[0]):
            self.patched(self.early(rebuilt=slow, VENDOR_EARLY_WAIT_S="10"))
        self.assertEqual([a[2] for a in self.asks if a[0] == "rebuild"], ["--made", "--made"], "no check and no review of it")
        self.assertIn("too little time", self.rows()[0]["why"])

    def test_early_a_check_with_no_answer_yet_is_asked_again(self):
        s = self.early(counts=(8, 0, 0), ci="75 PENDING CI\n75 PENDING CI\n0 DONE 2/2")
        self.assertIn("promoted", s["early"][-1], s["end_reason"] + self.said)
        self.assertEqual(len([a for a in self.asks if a[2] == "--finish"]), 4)

    def test_early_shadow_and_triage_replace_nothing(self):
        for mode, judged in (("off", 0), ("shadow", 0), ("triage", 1)):
            with self.subTest(mode):
                self.anew()
                self.patched(self.early(mode=mode))
                self.assertEqual((len(self.judged()), len(self.asks)), (judged, judged), self.said)

    def test_early_a_gated_path_is_replaced_only_where_the_gated_dial_says_so(self):
        (self.repo / ".claude/workflow.json").write_text(json.dumps({"autofinish": "all", "autofinish_exclude": ["shop.py"]}))
        git(self.repo, "add", "-f", ".claude/workflow.json")
        git(self.repo, "commit", "-qm", "gated")   # early() brings main's plan and this into the branch
        self.patched(self.early())
        self.assertEqual([a for a in self.asks if a[0] == "rebuild"], [])
        self.assertEqual(len(self.judged()), 1, "its judge is asked, and only logged")
        self.assertIn("the ruling is on record and acts on nothing here", self.said)

    def test_early_a_landing_round_is_advice_alone(self):
        brief = "# build\n\n## Fix round 2026-12-26\n\nReview: landing codex %s\n\nReview the whole diff.\n" % git(self.wt, "rev-parse", "HEAD")
        self.patched(self.early(brief=brief))
        self.assertEqual((self.asks, self.judged()), ([], []))

    def test_early_at_a_cap_of_one_the_promoted_code_keeps_its_review(self):
        s = self.early(counts=(8, 2, 0), limits={"build-review-rounds": "1"})
        self.assertIn("promoted", s["early"][-1], s["end_reason"] + self.said)
        self.assertEqual((s["outcome"], self.did("review")), ("clean", ["review"] * 3), s["end_reason"] + self.said)
        self.assertIn("a narrow round over the fix", s["end_reason"])

    def test_early_a_replacement_main_moved_under_is_reviewed_again_with_main_in(self):
        def moved(at):
            self.smaller(at)
            (self.repo / "shop.py").write_text("main = 1\n")
            git(self.repo, "add", "shop.py")
            git(self.repo, "commit", "-qm", "main moved")
            git(self.repo, "push", "-q", "origin", "main")

        def settle(wt, common):   # the merge run's work
            (wt / "shop.py").write_text("main = 1\n" + "c = 3\n" * 20)
            git(wt, "add", "shop.py")
            return True
        for rounds, reviews in (("3", 3), ("1", 2)):   # the loop's last round takes the move, as its clean end does
            with self.subTest(rounds=rounds), patch.object(planmerge, "settle", side_effect=settle):
                s = self.early(counts=(8, 0, 0), rebuilt=moved, ci="1 FAILED main moved; PR #9 reads DIRTY",
                               limits={"build-review-rounds": rounds})
                self.assertIn("promoted", s["early"][-1], s["end_reason"] + self.said)
                self.assertEqual((s["outcome"], self.did("review"), self.fixes), ("clean", ["review"] * reviews, []), s["end_reason"] + self.said)
                self.assertIn("main = 1", (self.wt / "shop.py").read_text())
                self.assertIn("FAILED main moved", self.rows()[0]["candidate"]["unchecked"])
            self.anew()

    def test_early_a_promotion_origin_never_answered_holds_the_build(self):
        (self.root / "cut").write_text("")
        s = self.early(counts=(8, 0))
        self.assertEqual((s["outcome"], self.fixes), ("held", []), s["end_reason"] + self.said)
        self.assertIn("promotion is not settled", s["end_reason"])
        self.assertEqual(len([a for a in self.asks if "--found" in a]), 6)
        self.assertEqual(len([a for a in self.asks if "--made" in a]), 1, "what was sent is never handed in as dropped")

    def test_early_a_promotion_that_was_never_sent_is_dropped_and_a_persons_hold_asked_once_more(self):
        import vendorredesign   # noqa: PLC0415
        stuck = vendorredesign.PERSONS + "abc, but a lock stands"
        for name, held, asks in (("origin does not read", ["origin did not read"] * 9, 6),
                                 ("late, a person's", ["origin did not read"] * 2 + [stuck] * 9, 4), ("at once", [stuck] * 9, 2)):
            with self.subTest(name):
                self.anew()
                (self.root / "held").write_text("\n".join(held))
                self.patched(self.early(counts=(8, 0, 0)))
                self.assertEqual(len([a for a in self.asks if "--found" in a]), asks)
                self.assertEqual([x["outcome"] for x in self.rows()], ["discarded"])

    def test_early_a_free_builds_step_is_stamped_again_on_a_promotion(self):
        def back(at):
            self.smaller(at)
            (at / DOC).write_text(PLAN)
        s = self.early(rebuilt=back, shape="free")
        self.assertIn("promoted", s["early"][-1], s["end_reason"] + self.said)
        self.assertEqual(s["outcome"], "clean", s["end_reason"])
        self.assertRegex(git(self.wt, "show", "HEAD:" + DOC), r"S1 \u2014 build it.*status: done")

    def test_early_a_copys_review_is_planned_logged_and_signed_in_as_the_builds_own(self):
        (self.wt / "f.py").write_text("x = 2\n" * 160)
        git(self.wt, "commit", "-qam", "change")
        copy, calls, homes, turns, real = self.root / "copy", [], [], [], subprocess.run
        git(self.wt, "clone", "-q", str(self.wt), str(copy))

        def run(argv, *a, **k):
            calls.extend([[str(x) for x in argv]] if isinstance(argv, list) and "review-gate" in str(argv[1:2]) else [])
            return real(argv, *a, **k)

        def turn(cli, wt, prompt, **k):
            turns.append((Path(wt), k["_identity"]))
            said = "f.py:1 \u2014 [S2] a defect\nverdict: WRONG\nclass: A\nevidence: x=1 gives 2\nfix: mend it\n"
            said = "[]" if "Role: code_review." in prompt else said
            return {"last_answer": said, "cost": {}, "conversation": "c", "effort": "high"}

        def home(cli, wt):
            homes.append(Path(wt))
            return contextlib.nullcontext({})
        role = {"site": "vendor.review", "provider": "codex", "model": "m", "effort": "high", "fallback": "other"}
        with patch.object(subprocess, "run", side_effect=run), patch.object(v, "turn", side_effect=turn), patch.object(v, "vendor_home", side_effect=home), \
                patch.object(v, "limits_gate", side_effect=lambda cli, wt, *a: str(wt)), patch.object(vendorreview, "ready", side_effect=lambda *a: homes.append(Path(a[3]))):
            got = vendorreview.review(copy, "codex", self.root / "out", base="HEAD~1", role=role, intent="Build it.", owner=self.wt)
        self.assertEqual((got["found"], got["items"]), (1, 1))
        self.assertEqual([c[2:3] + c[c.index("--as"):][:2] for c in calls], [["plan", "--as", str(self.wt)], ["merge", "--as", str(self.wt)]])
        self.assertEqual((set(homes), set(turns)), ({self.wt}, {(copy, str(self.wt))}), "the build's login, the copy's code")

    def test_early_a_split_verdict_goes_down_the_split_road(self):
        s = self.early(counts=(8,), verdict="SPLIT_AND_REDO")
        self.assertEqual((self.did("split", "redesign"), len(self.passes)), (["split"], 1), s["end_reason"] + self.said)
        self.assertEqual((s["outcome"], s["split"]["step"], self.fixes), ("clean", "S2", []))
        self.assertTrue([t for t in self.trailers() if "armed=J" in t and "road=split" in t and " work=" in t], self.trailers())

    def test_early_a_split_at_round_2_is_the_last_round_the_run_names(self):
        s = self.early(counts=(5, 4), verdict="SPLIT_AND_REDO")
        self.assertEqual(self.did("split"), ["split"], s["end_reason"] + self.said)
        self.assertIn("round 2 found=4", s["last_round"])

    def test_early_a_newly_armed_stop_wins(self):
        def grown(wt):
            (wt / "shop.py").write_text("b = 2\n" * 540)
            git(wt, "commit", "-qam", "a fix that grows")
            self.s2_done(wt)
            return "Fixed."
        s = self.early(counts=(5, 4), answers=(grown,), limits={"diverge-road": "ask"})
        self.assertEqual((s["outcome"], self.judged(), self.did("redesign", "relay")), ("held", [], ["redesign", "relay"]), s["end_reason"] + self.said)
        self.assertIn("arms a stop of its own", self.said)

    def test_early_a_patch_leaves_the_rules_their_later_trips(self):
        s = self.early(counts=(9, 8, 7, 7, 6, 6), verdict="PATCH")
        self.assertEqual((s["outcome"], self.did("split")), ("clean", ["split"]), s["end_reason"] + self.said)
        self.assertEqual(len(self.judged()), 2, "round 2 is crowded on the fixed code: the second look, and no third")

    def test_early_a_judge_that_wrote_holds_with_no_more_git(self):
        (self.root / "writes").write_text("")
        s = self.early(counts=(8,))
        self.assertEqual((s["outcome"], self.fixes, self.did("round")), ("held", [], []), s["end_reason"])
        self.assertIn("wrote", s["end_reason"])

    def test_early_a_stop_reaches_the_judge_and_a_retry_spends_no_second_chance(self):
        (self.root / "slow").write_text("")
        real, left = subprocess.Popen.communicate, [1]

        def communicate(p, *a, **k):
            if left and "early.py" in str(p.args) and not a and not k:
                left.clear()
                until = time.time() + 60
                while not self.judged() and time.time() < until:
                    time.sleep(0.05)
                raise v.Refused("launcher stopped by signal 15")
            return real(p, *a, **k)
        with patch.object(subprocess.Popen, "communicate", communicate):
            s = self.early(counts=(8,))
        self.assertIn("launcher stopped by signal", s["end_reason"])
        self.assertEqual((len(self.judged()), [x["outcome"] for x in self.rows()]), (1, ["lost"]), "its one chance is logged as lost")
        self.assertIn("the launcher stopped it", str(self.rows()))
        (self.root / "slow").unlink()
        self.patched(self.early(counts=(8, 0), again=self.fresh))
        self.assertEqual((len(self.judged()), len([t for t in self.trailers() if t.startswith("approach ")])), (1, 1), self.said)

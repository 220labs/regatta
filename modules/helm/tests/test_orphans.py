"""The held orphans' read rule and `helm orphans` (bin/orphanlib.py, bin/orphan_reads.py; held-orphans-steps S1, S3, S6–S8):
every input against every fault on a fake, the classes on built snapshots, the readers over their tools' raw output, and
the verb. A stub queue, a stub GitHub answer, scratch checkouts and mirrors; nothing leaves the machine."""
import ast
import contextlib
import dataclasses
import functools
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="orphans-")
T = Path(SANDBOX.name).resolve()
ENV = patch.dict(os.environ, {
    "HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT),
    "CLAUDE_REPOS_JSON": str(T / "repos.json"), "PLANS_DIR": str(T / "plans"), "PLAN_HOST": "testhost",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "HELM_DISPATCH_QUEUE": str(T / "queue"),
})
ENV.start()
for k in ("STALLS_DEADLINE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "ASK_CACHE_DIR", "GIT_NO_LAZY_FETCH",
          "GIT_OBJECT_DIRECTORY", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS"):
    os.environ.pop(k, None)
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_orphans.py")
PROJECTS = T / "projects"
for d in ("config/regatta", "user", "projects"):
    (T / d).mkdir(parents=True)
(T / "config/regatta/guarded").write_text("transcripts\n")
(T / "config/regatta/projects").write_text("%s\n" % PROJECTS)
HOME_KEY = T / "config/wharf-runs/queue-repo"
HOME_KEY.parent.mkdir()
HOME_KEY.write_text("example/queue\n")
REPOS = ("demo", "other", "sealed", "transcripts")
REGISTRY = {"repos": {n: {"github": "example/" + n} for n in REPOS + ("absent",)},
            "scopes": {"qz-sealed": {"confidential": True, "repos": ["sealed"]}}}
for n in REPOS:
    subprocess.run(["git", "init", "-q", str(PROJECTS / n)], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(PROJECTS / n), "config", "remote.origin.url",
                    "https://github.com/example/%s.git" % n], check=True, stdin=subprocess.DEVNULL)
# the stub queue: the listing in `queue.json` and the exit code in `queue.rc`, one line a call in `queue.calls`
(T / "queue").write_text('#!/bin/sh\nd=$(dirname "$0")\nprintf \'%s\\n\' "$*" >> "$d/queue.calls"\n'
                         'cat "$d/queue.json"\nexit "$(cat "$d/queue.rc")"\n')
(T / "queue").chmod(0o755)
sys.path.insert(0, str(MODULE / "bin"))
import adoptlib  # noqa: E402
import helmlib  # noqa: E402
import orphan_reads as reads  # noqa: E402
import orphanlib as lib  # noqa: E402

COMMON = helmlib._common()
KEEL = COMMON.load_source("keel_for_test_orphans", str(ROOT / "modules/keel/bin/keel"))
REVIEW = COMMON.load_source("build_review_for_test_orphans", str(ROOT / "modules/wharf-runs/bin/build-review"))
B = "claude/box/2026-12-01-one"
BRIEF = "docs/" + "handoff/2026-12-01-one.md"
STOP_DOC = "docs/" + "handoff/2026-12-01-one-ask.md"
DAY = 86400
AT = 1_700_000_000   # when a branch's first commit in a mirror was made
PLAN = "docs/plan.md"
LOAD, LOADED = reads.Readers._keel, functools.lru_cache(None)(reads.Readers._keel)
OURS = "x\n\nCo-Authored-By: Claude <x>"   # a session's commit; any other is the owner's to keel
NOPICK = "  > **Reopened.** no listed option picked: answer again\n"


def put(repo, branch, *versions):
    """BRANCH of REPO's mirror afresh from main, one commit for each of VERSIONS, a minute apart: {path: text, None for a
    removal}, or (that, message). Its head's sha."""
    out = []
    for n, v in enumerate(versions):
        files, said = v if isinstance(v, tuple) else (v, "x")
        out.append("commit refs/heads/%s\nauthor A <a> %d +0000\ncommitter A <a> %d +0000\ndata %d\n%s\n" % (
            branch, AT - 9 * DAY, AT + 60 * n, len(os.fsencode(said)), said))   # written days before, as a rebased commit is
        if not n and branch != "main":
            out.append("from refs/heads/main^0\n")
        out += ["D %s\n" % path if text is None else "M 100644 inline %s\ndata %d\n%s\n" % (path, len(text.encode()), text)
                for path, text in files.items()]
    git(repo, "fast-import", "--quiet", "--force", input=os.fsencode("".join(out)))
    return git(repo, "rev-parse", "refs/heads/" + branch).decode().strip()


def ask(answer="", under="", n=1, title="Which road"):
    """A doc with one D-item: its box holds ANSWER, and the replies UNDER follow it."""
    return ("# x\n\n- **D%d — %s**\n  - A — one\n  - B — two\n\n  Reversible: no\n\n  ➤ Recommended: A\n\n"
            "  ➤ Answer: %s\n%s" % (n, title, answer, "\n" + under if under else ""))


def git(repo, *args, **kw):
    kw = kw if "input" in kw else dict(kw, stdin=subprocess.DEVNULL)
    return subprocess.run(["git", "-C", str(helmlib.ask_mirror(PROJECTS / repo)), "--git-dir", "."] + list(args), check=True,
                          stdout=subprocess.PIPE, **kw).stdout


for n in REPOS:
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(helmlib.ask_mirror(PROJECTS / n))], check=True,
                   stdin=subprocess.DEVNULL)
    BASE = put(n, "main", {"README.md": "one"})
    SHA = put(n, B, {"tool.py": "pass"})   # the same in each: a commit's name is its content's
FAULTS = {   # R1's closed list: what a reader that meets each one does
    "exception": RuntimeError("/srv/%s" % B),
    "timeout": subprocess.TimeoutExpired(["git", B], 5),
    "non-zero exit": subprocess.CalledProcessError(3, ["git", B]),
    "wrong type": None,
    "cut page": adoptlib.Unread("the list is cut"),
    "dropped row": adoptlib.Unread("a row came with no branch"),
    "stale copy": adoptlib.Unread("the last fetch, not the store"),
}


def soon():
    return time.time() + 120


def good():
    return {"guard": lib.Guard(None), "queue": (lib.Entry(B, "done", "cancelled", 5.0),),
            "prs": (lib.PR(7, B, SHA, ("hold",)),), "mirror": lib.Mirror(BASE), "head": lib.Head(time.time() - 3 * DAY),
            "docs": lib.Docs((), False)}


def fake(**faults):
    """The suite's fake: a stub for each input, answering good()'s value or meeting the fault given for it."""
    def stub(name, value):
        def run(repo, deadline, *of):
            got = faults.get(name, value)
            if isinstance(got, Exception):
                raise got
            return got
        return run
    return {name: stub(name, value) for name, value in good().items()}


def pull(n=7, branch=B, labels=("hold",), **more):
    return dict({"number": n, "head": {"ref": branch, "sha": SHA}, "labels": [{"name": x} for x in labels],
                 "draft": True, "body": "What it does.\n\n" + COMMON.CI_HOLD_NOTE}, **more)


def entry(branch=B, repo="demo", state="done", **more):
    return dict({"repo": repo, "branch": branch, "state": state, "put_at": 5}, **more)


class Rule(unittest.TestCase):
    def test_every_input_against_every_fault(self):
        other = lib.gather("other", fake(), soon())
        for name in lib.INPUTS:
            for fault, f in FAULTS.items():
                with self.subTest(input=name, fault=fault):
                    got = lib.gather("demo", fake(**{name: f}), soon())
                    if name in lib.OF_BRANCH:   # its row alone, named by the input
                        row, = lib.report([got])["rows"]
                        self.assertEqual((row["pr"], row["class"], row["input"], row["open"], row["age_s"] is None), (
                            7, "unread", name, None, name == "head"))   # its docs unread, it keeps the head's age
                        self.assertTrue(row["because"])
                        self.assertNotIn(B, row["because"])
                        continue
                    self.assertIsInstance(got, lib.Unread)
                    self.assertEqual((got.repo, got.input), ("demo", name))
                    self.assertNotIn(B, got.why)
                    rep = lib.report([got, other])
                    self.assertEqual([r["repo"] for r in rep["rows"]], ["other"])
                    self.assertEqual([u["input"] for u in rep["unread"]], [name])

    def test_one_branch_unread_leaves_the_others(self):
        for name in lib.OF_BRANCH:
            for fault, f in FAULTS.items():
                with self.subTest(input=name, fault=fault):
                    some = fake(prs=tuple(lib.PR(n, "claude/x/%d" % n, SHA, ("hold",)) for n in (1, 2, 3)))
                    whole, torn = some[name], fake(**{name: f})[name]
                    some[name] = lambda repo, deadline, pr, mirror: (torn if pr.number == 2 else whole)(repo, deadline)
                    rows = lib.classify(lib.gather("demo", some, soon()))
                    self.assertEqual([(r.kind, r.input, r.age is None) for r in rows], [
                        ("unowned", None, False), ("unread", name, name == "head"), ("unowned", None, False)])

    def test_the_docs_of_an_unread_head_are_not_asked_for(self):
        some, asked = fake(head=FAULTS["timeout"]), []
        some["docs"] = lambda *of: asked.append(of)
        self.assertEqual(lib.classify(lib.gather("demo", some, soon()))[0].input, "head")
        self.assertEqual(asked, [])

    def test_a_branch_waits_for_any_open_item(self):
        def item(n, waits):
            return lib.Item(PLAN, n, "Which", True, waits, False, "A")
        some, docs = fake(prs=tuple(lib.PR(n, "claude/x/%d" % n, SHA, ("hold",)) for n in (1, 2, 3))), {
            1: (item(1, False), item(2, True), item(3, True)), 2: (item(1, False),), 3: ()}
        some["docs"] = lambda repo, deadline, pr, mirror: lib.Docs(docs[pr.number], False)
        rep = lib.report([lib.gather("demo", some, soon())])
        self.assertEqual([(r["class"], r["open"], r["because"]) for r in rep["rows"]], [
            ("waits-on-owner", 2, "2 item(s) open in the docs it changed"),
            ("unowned", 0, "no item of its own and no fix round"),
            ("unowned", 0, "no item of its own and no fix round")])
        self.assertIn("demo #1 claude/x/1: waits-on-owner — 2 item(s) open in the docs it changed; head 3 d old, "
                      "no queue entry; overlap not read", rep["lines"])
        self.assertIn("orphans: 1 waits-on-owner, 2 unowned", rep["lines"])

    def test_the_table_is_closed(self):
        fields = {f.name for f in dataclasses.fields(lib.Snapshot)} - {"repo", "at"}
        for names in (fields, set(fake()), set(reads.Readers().inputs())):
            self.assertEqual(names, set(lib.INPUTS))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            lib.gather("demo", fake(), soon()).at = 1

    def test_the_library_does_no_io(self):
        tree = ast.parse((MODULE / "bin/orphanlib.py").read_text())
        walk = list(ast.walk(tree))
        names = {n.id for n in walk if isinstance(n, ast.Name)} | {n.attr for n in walk if isinstance(n, ast.Attribute)}
        self.assertFalse(names & {"open", "subprocess", "urllib", "Path", "os", "__import__"})
        mods = {a.name for n in walk if isinstance(n, ast.Import) for a in n.names} | \
               {n.module for n in walk if isinstance(n, ast.ImportFrom)}
        self.assertEqual(mods, {"re", "time", "dataclasses", "typing", "adoptlib"})
        self.assertNotIn("at", lib.Item._fields)
        # no clock but snapshot.at
        for f in tree.body:
            if isinstance(f, ast.FunctionDef) and f.name not in ("read", "gather"):
                self.assertNotIn("time", {n.id for n in ast.walk(f) if isinstance(n, ast.Name)}, f.name)

    def test_a_missing_reader_and_a_wrong_member(self):
        some = fake()
        some.pop("prs")
        self.assertEqual(lib.gather("demo", some, soon()).input, "prs")
        self.assertEqual(lib.gather("demo", fake(queue=({"branch": B},)), soon()).input, "queue")

    def test_one_deadline(self):
        got = lib.gather("demo", fake(), time.time() - 1)
        self.assertEqual((got.input, got.guard), ("guard", None))
        clock, slow, prs = [100.0], fake(), good()["prs"]

        def late(repo, deadline):
            clock[0] = 200.0
            return prs
        slow["prs"] = late
        with patch.object(lib.time, "time", lambda: clock[0]):
            got = lib.gather("demo", slow, 150.0)
        self.assertEqual((got.input, got.why), ("prs", "it answered past the deadline"))
        # the first branch answers past it, and the second is not asked for
        clock[0], some = 100.0, fake(prs=tuple(lib.PR(n, "claude/x/%d" % n, SHA, ("hold",)) for n in (1, 2)))

        def first(repo, deadline, pr, mirror):
            clock.append(pr.number)   # the clock then reads 200
            return lib.Head(40.0)
        some["head"] = first
        with patch.object(lib.time, "time", lambda: 200.0 if len(clock) > 1 else clock[0]):
            rows = lib.classify(lib.gather("demo", some, 150.0))
        self.assertEqual([(r.kind, r.because) for r in rows], [
            ("unread", "it answered past the deadline"), ("unread", "no time left to read it")])
        self.assertEqual(clock[1:], [1])


def shot(prs, queue=(), docs=None, heads=None, at=400.0):
    """A Snapshot at 1000 of PRS, whose candidates' heads are at AT and hold no doc bar what DOCS and HEADS give."""
    ask_prs = lib.candidates(queue, prs)
    return lib.Snapshot("demo", 1000.0, lib.Guard(None), tuple(queue), tuple(prs), lib.Mirror(BASE),
                        tuple((p.number, (heads or {}).get(p.number, lib.Head(at))) for p in ask_prs),
                        tuple((p.number, (docs or {}).get(p.number, lib.Docs((), False))) for p in ask_prs))


def item(title, pick="", waits=False, n=1, doc=PLAN, said=True, retired=False):
    return lib.Item(doc, n, title, said, waits, retired, pick)


def cap(pick="", topic="one", **kw):
    return item("Cap park: %s's build review stopped at its cap with 2 real finding(s) left" % topic, pick,
                **dict({"doc": BRIEF}, **kw))


def redesign(pick="", dated="2026-12-01-one", **kw):
    return item("Redesign? %s at 0a1b2c3d4: the build's review loop is not converging" % dated, pick, **kw)


class Candidates(unittest.TestCase):
    def rows(self, prs, queue=()):
        return lib.classify(shot(prs, queue, at=self.at))

    def setUp(self):
        self.at = 400.0

    def pr(self, n=7, branch=B, labels=("hold",)):
        return lib.PR(n, branch, SHA, labels)

    def test_who_is_one(self):
        self.assertEqual([r.number for r in self.rows([
            self.pr(9), self.pr(2, "claude/no-date"), self.pr(3, labels=()), self.pr(4, labels=("lander-hold",)),
            self.pr(5, "someone/2026-12-01-one")])], [2, 9])

    def test_a_live_entry_beside_a_finished_one(self):
        self.assertEqual(self.rows([self.pr()], [lib.Entry(B, "parked", "", 1), lib.Entry(B, "done", "", 9)]), ())

    def test_the_last_entry_is_the_newest(self):
        row, = self.rows([self.pr()], [lib.Entry(B, "done", "cancelled", 9), lib.Entry(B, "ended", "launched", 3)])
        self.assertEqual((row.entry, row.why, row.age), ("done", "its last entry is done (cancelled)", 600))
        row, = self.rows([self.pr()])
        self.assertEqual((row.entry, row.why), (None, "no queue entry"))

    def test_the_age_is_never_below_zero(self):
        self.at = 1300.0   # a committer's clock ahead of this host's
        self.assertEqual([r.age for r in self.rows([self.pr()])], [0])


class Classes(unittest.TestCase):
    """R8's classes and R10's agreement rule, on built snapshots."""

    def one(self, *items, fix=False, branch=B, head=None):
        row, = lib.classify(shot([lib.PR(7, branch, SHA, ("hold",))], docs={7: lib.Docs(items, fix)},
                                 heads={7: head} if head else None))
        return row.kind, row.because, row.answer

    def test_each_class_in_its_order(self):
        torn = lib.Unread("head", "torn")
        self.assertEqual(self.one(cap(waits=True), head=torn), ("unread", "torn", ""))
        # an open item of anybody's, in a doc the branch changed, goes before its own answer
        self.assertEqual(self.one(cap("B"), item("Which road", waits=True)), (
            "waits-on-owner", "1 item(s) open in the docs it changed", "cap-park B"))
        self.assertEqual(self.one(cap("B"), fix=True), ("retired", "the answer stops the branch", "cap-park B"))
        self.assertEqual(self.one(cap("A")), ("run-owed", "the answer asks for a run", "cap-park A"))
        self.assertEqual(self.one(item("Which road", "B", doc=BRIEF), fix=True), (
            "answered", "an answer that neither stops it nor asks for a run", "other B"))
        # a voided answer or a generated blank closed by reply alone does not count; an ordinary reply-only closure does
        self.assertEqual(self.one(cap("B", retired=True), fix=True), ("run-owed", "its brief holds park's fix round", ""))
        self.assertEqual(self.one(cap("", said=False), fix=True), ("run-owed", "its brief holds park's fix round", ""))
        self.assertEqual(self.one(item("Which road", "", doc=BRIEF, said=False), fix=True), (
            "answered", "an answer that neither stops it nor asks for a run", "other ?"))
        self.assertEqual(self.one(), ("unowned", "no item of its own and no fix round", ""))
        self.assertEqual({k for k, _ in lib.STOPS | lib.RUNS}, {"cap-park", "redesign"})

    def test_an_answer_beside_an_open_item_is_labelled(self):
        def line(*items):
            return lib.report([shot([lib.PR(7, B, SHA, ("hold",))], docs={7: lib.Docs(items, False)})])["lines"][0]
        self.assertIn("— 1 item(s) open in the docs it changed (standing answer: cap-park A); ",
                      line(cap("A"), redesign(waits=True, n=2)))
        self.assertIn("— the answer asks for a run (cap-park A); ", line(cap("A")))

    def test_a_letter_keel_cannot_read(self):
        for one, want in ((cap(), "cap-park ?"), (redesign(), "redesign ?"), (cap("D"), "cap-park D"),
                          (item("Which", "recommended", doc=BRIEF), "other recommended"),
                          (item("Which", "set A + B", doc=BRIEF), "other set A + B")):
            with self.subTest(want=want):
                self.assertEqual(self.one(one, fix=True)[:1] + self.one(one, fix=True)[2:], ("answered", want))

    def test_another_branchs_item_is_not_its_own(self):
        for one in (redesign("A", "2026-12-01-one-s2"), redesign("A", "2026-12-02-one"),
                    redesign("A", "2026-12-01-two", doc=BRIEF), cap("B", "one-s2"), item("Which road", "A")):
            with self.subTest(one=one):
                self.assertEqual(self.one(one)[0], "unowned")
        sibling = redesign("A", "2026-12-01-two", n=9)   # in the same step doc, answered and higher
        self.assertEqual(self.one(redesign("B", n=2), sibling), ("run-owed", "the answer asks for a run", "redesign B"))

    def test_the_branchs_stop_doc(self):
        self.assertEqual(self.one(item("Which road", "A", doc=STOP_DOC)), (
            "answered", "an answer that neither stops it nor asks for a run", "other A"))
        self.assertFalse(lib.is_brief(B, STOP_DOC))   # it holds no fix round
        self.assertEqual(self.one(item("Which road", "A", doc=STOP_DOC), cap("B")), (
            "answered", "answers disagree, check before acting",
            "%s#D1 other A, %s#D1 cap-park B" % (STOP_DOC, BRIEF)))

    def test_equal_and_conflicting_classes(self):
        # equal classes agree, and still list every source in path and numeric order
        for items, cls, why, ans in (
                ((cap("C", n=10), cap("B", n=2)), "retired", "the answers stop the branch",
                 "%s#D2 cap-park B, %s#D10 cap-park C" % (BRIEF, BRIEF)),
                ((redesign("A", n=2), cap("B", n=1)), "retired", "the answers stop the branch",
                 "%s#D1 cap-park B, %s#D2 redesign A" % (BRIEF, PLAN)),
                ((redesign("B", n=1), cap("A", n=2)), "run-owed", "the answers ask for a run",
                 "%s#D2 cap-park A, %s#D1 redesign B" % (BRIEF, PLAN)),
                ((item("One", "A", doc=BRIEF, n=1), item("Two", "B", doc=STOP_DOC, n=2)), "answered",
                 "answers that neither stop it nor ask for a run", "%s#D2 other B, %s#D1 other A" % (STOP_DOC, BRIEF))):
            for order in (items, items[::-1]):
                with self.subTest(cls=cls, order=len(order)):
                    self.assertEqual(self.one(*order), (cls, why, ans))
        # conflicting classes give answered with the warning and no winner, in either order
        for items, ans in (
                ((cap("A", n=1), cap("B", n=2)), "%s#D1 cap-park A, %s#D2 cap-park B" % (BRIEF, BRIEF)),
                ((cap("B", n=1), cap("A", n=2)), "%s#D1 cap-park B, %s#D2 cap-park A" % (BRIEF, BRIEF)),
                ((cap("C", n=1), cap("A", n=2)), "%s#D1 cap-park C, %s#D2 cap-park A" % (BRIEF, BRIEF)),
                ((cap("A", n=1), cap("C", n=2)), "%s#D1 cap-park A, %s#D2 cap-park C" % (BRIEF, BRIEF)),
                ((redesign("A", n=2, doc=BRIEF), cap("A", n=1)), "%s#D1 cap-park A, %s#D2 redesign A" % (BRIEF, BRIEF)),
                ((redesign("A", n=1), cap("A", n=1)), "%s#D1 cap-park A, %s#D1 redesign A" % (BRIEF, PLAN)),
                ((cap("A", n=1), item("Which", "B", doc=BRIEF, n=2)), "%s#D1 cap-park A, %s#D2 other B" % (BRIEF, BRIEF))):
            for order in (items, items[::-1]):
                with self.subTest(ans=ans):
                    self.assertEqual(self.one(*order), ("answered", "answers disagree, check before acting", ans))

    def test_a_branch_with_no_date(self):
        branch = "claude/box/tuning"
        brief = "docs/" + "handoff/2026-12-05-tuning.md"
        for one in (redesign("A", "tuning"), cap("B", "tuning", doc=brief)):
            self.assertEqual(self.one(one, branch=branch)[0], "retired")
        self.assertEqual(self.one(item("x", "A", doc=brief.replace(".md", "-ask.md")), branch=branch)[0], "answered")
        for wrong in (item("x", "A", doc="docs/" + "handoff/2026-12-05-fine-tuning.md"), redesign("A", "2026-12-05-tuning")):
            self.assertEqual(self.one(wrong, branch=branch)[0], "unowned")

    def test_the_backlog_of_2026_12_24(self):
        """The shapes behind docs/held-orphans-steps-2026-12-24/classify.out, by its counts."""
        shapes = [((cap("B"),), False)] * 8 + [((redesign("A"),), False)] * 4 + [((cap("A"),), False)] * 2 \
            + [((), True)] * 2 + [((cap(waits=True),), False), ((item("Which", waits=True, doc=BRIEF),), False)] \
            + [((item("Which", doc=BRIEF),), False)] + [((), False)] * 4
        prs = [lib.PR(n, B, SHA, ("hold",)) for n in range(len(shapes))]
        rep = lib.report([shot(prs, docs={n: lib.Docs(*s) for n, s in enumerate(shapes)})])
        self.assertEqual(rep["lines"][-2:], [
            "orphans: 23 hold PR(s) with no live queue entry in 1 repo(s) read; 0 repo(s) unread",
            "orphans: 2 waits-on-owner, 12 retired, 4 run-owed, 1 answered, 4 unowned"])

    def test_the_lists_are_build_reviews(self):
        means = {"cap-park": {k: kind for k, (kind, _) in REVIEW.CAP_ANSWERS.items()}, "redesign": REVIEW.REDESIGN_LETTERS}
        got = {(k, x): word for k, letters in means.items() for x, word in letters.items()}
        self.assertEqual({k for k, word in got.items() if (k[0], word) in (
            ("cap-park", "split"), ("cap-park", "stop"), ("redesign", "split"))}, lib.STOPS)
        self.assertEqual(set(got) - lib.STOPS, lib.RUNS)
        self.assertEqual({w for (k, _), w in got.items()}, {"fix", "split", "stop", "continue", "land"})
        for mark in (REVIEW.PARK_HEAD, "#" + REVIEW.PARK_HEAD):   # park_mark's two
            self.assertTrue(lib.PARK_RE.search("a\n" + REVIEW.park_section({}, {}, 0, None, "s", head_mark=mark)))
        self.assertFalse(lib.PARK_RE.search("# Build fix round\n#### Build fix round\n## Build fix rounds\n"))
        it, = KEEL.parse(REVIEW.park_item(4, "one", 2, "why"))[1]
        self.assertEqual((lib.about(B, BRIEF, it["title"]), [x for x, _ in it["options"]]), ("cap-park", ["A", "B", "C"]))
        for branch in (B, "claude/box/tuning"):
            self.assertEqual(lib.about(branch, PLAN, REVIEW.hit_title(branch, "0a1b2c3d4e") + ": x"), "redesign")


class Read(unittest.TestCase):
    """The readers over raw output (the queue's listing, GitHub's pages, the registry), and the verb over them."""

    def setUp(self):
        self.pages, self.asked = [[pull()]], []
        self.queue(entry())
        self.registry(REGISTRY)
        (T / "queue.calls").write_text("")
        # keel is loaded once for the suite: a load is most of a pass's time here
        for p in (patch.object(COMMON, "api", self.api), patch.object(reads.Readers, "_keel", staticmethod(LOADED))):
            p.start()
            self.addCleanup(p.stop)

    def api(self, method, path, **kw):
        self.assertEqual(method, "GET")
        self.asked.append(path)
        got = self.pages[int(path.rsplit("page=", 1)[1]) - 1]
        return got if isinstance(got, tuple) else (200, got)

    def queue(self, *rows, rc=0, raw=None, **more):
        listing = dict({"entries": list(rows), "unreadable": False, "why": [], "bad_stores": []}, **more)
        (T / "queue.json").write_text(json.dumps(listing) if raw is None else raw)
        (T / "queue.rc").write_text(str(rc))

    def registry(self, d):
        (T / "repos.json").write_text(d if isinstance(d, str) else json.dumps(d))

    def got(self, repo="demo"):
        return lib.gather(repo, reads.Readers().inputs(), soon())

    def unread(self, name, words):
        got = self.got()
        self.assertIsInstance(got, lib.Unread)
        self.assertEqual(got.input, name)
        self.assertIn(words, got.why)
        return got.why

    def verb(self, *args):
        """(exit, stdout) of `helm orphans`, in this process."""
        out = io.StringIO()
        helm = COMMON.load_source("helm_cli", str(MODULE / "libexec/helm"))
        with contextlib.redirect_stdout(out):
            rc = helm.main(["orphans"] + list(args))
        return rc, out.getvalue()

    # ---- queue

    def test_a_same_named_branch_live_in_another_repo(self):
        self.queue(entry(repo="other", state="running"), entry(proof={"road": "cancelled"}))
        self.assertEqual([r.why for r in lib.classify(self.got())], ["its last entry is done (cancelled)"])
        self.assertEqual(lib.classify(self.got("other")), ())

    def test_each_open_state_from_the_listing(self):
        for state in adoptlib.OPEN_STATES:
            for repo in ("demo", str(PROJECTS / "demo")):   # an entry names its repo by its key or its path
                with self.subTest(state=state, repo=repo):
                    self.queue(entry(repo=repo, state=state))
                    self.assertEqual(lib.classify(self.got()), ())

    def test_the_queue_does_not_read(self):
        for words, kw in (
                ("names no branch", {"entries": [entry(), entry(branch=None)]}),
                ("names no branch", {"entries": [entry(branch="")]}),
                ("names no repo", {"entries": [{"branch": B, "state": "running"}]}),
                ("names no repo", {"entries": ["torn"]}),
                ("has no state", {"entries": [entry(state=None)]}),
                ("does not read whole", {"entries": None}),
                ("does not read whole", {"unreadable": None}),
                ("does not read whole", {"raw": "[]"}),
                ("JSONDecodeError", {"raw": "no such verb"}),
                ("exit 3", {"rc": 3})):
            with self.subTest(words=words, kw=kw):
                self.queue(**kw)
                self.unread("queue", words)

    def test_an_unreadable_store(self):
        # the live entry of another store is listed beside it: a home that does not answer lists its last fetch
        self.queue(entry(), unreadable=True, why=["scope=qz-sealed: unreachable, the last fetch shown"])
        self.assertNotIn("qz-sealed", self.unread("queue", "does not read whole (1 store"))

    def test_a_host_with_no_queue_home(self):
        # the real listing is then empty with `unreadable` false: every live build would read as an orphan
        self.addCleanup(HOME_KEY.write_text, "example/queue\n")
        for text in ("off\n", "", None):
            with self.subTest(text=text):
                HOME_KEY.unlink() if text is None else HOME_KEY.write_text(text)
                self.unread("queue", "reads no fleet queue")
        with patch.object(COMMON, "config_read", return_value=(None, "does not read")):
            self.unread("queue", "reads no fleet queue")
        self.assertEqual((T / "queue.calls").read_text(), "")

    def test_a_scope_whose_shared_queue_is_not_here(self):
        there = {"queue_repo": "sealed", "berths": ["box"]}
        for scope, whole in ((there, True), ({}, True), (dict(there, queue_repo="absent"), False),
                             (dict(there, berths=None), False), (dict(there, berths="box"), False),
                             (dict(there, berths=[""]), False), (dict(there, queue_repo="demo"), False)):
            with self.subTest(scope=scope):   # dispatch-queue's own rule says which store there is
                self.registry(dict(REGISTRY, scopes={"qz-sealed": dict(REGISTRY["scopes"]["qz-sealed"], **scope)}))
                got = self.got("sealed")
                self.assertEqual(isinstance(got, lib.Snapshot), whole, got)
                self.assertIsInstance(self.got(), lib.Snapshot)
                rc, out = self.verb("--json")
                self.assertEqual((rc, json.loads(out)["unreached"]), (0, 0) if whole else (3, 1))
        self.assertIn("1 confidential scope(s) queue where this host does not read", self.verb()[1])

    def test_a_failed_listing_is_read_once_a_pass(self):
        self.queue(raw="torn")
        results = reads.sweep(soon())[0]
        self.assertEqual([(r.input, r.why) for r in results], [("queue", "JSONDecodeError")] * 4)
        self.assertEqual((T / "queue.calls").read_text(), "list --all --json\n")

    def test_the_queue_times_out(self):
        with patch.object(adoptlib.subprocess, "run", side_effect=subprocess.TimeoutExpired(["q", B], 9)):
            self.unread("queue", "TimeoutExpired")

    # ---- prs

    def test_every_page(self):
        many = [pull(n, "claude/box/2026-12-01-%d" % n) for n in range(1, 151)]
        self.pages = [many[:100], many[100:]]
        self.assertEqual(len(self.got().prs), 150)
        self.assertEqual(len(self.asked), 4)   # both pages once more: no PR closed between them

    def test_a_list_that_moves_between_its_pages(self):
        for n in (150, 101):   # 101: the close leaves the second page empty, and the list one full page
            with self.subTest(n=n):
                many = [pull(i, "claude/box/2026-12-01-%d" % i) for i in range(1, n + 1)]
                # the first PR closed once page 1 was read: the 101st is on neither page
                answers = [many[:100], many[101:], many[1:101], many[101:]]
                with patch.object(COMMON, "api", lambda method, path, **kw: (200, answers.pop(0))):
                    self.unread("prs", "changed while its pages were read")

    def test_a_full_hundredth_page(self):
        self.pages = [[pull()]] * 100
        with patch.object(reads, "PAGE", 1):
            self.unread("prs", "cut at page 100")
        self.assertEqual(len(self.asked), 100)

    def test_the_prs_do_not_read(self):
        for words, page in (
                ("HTTP none", (0, None)), ("HTTP 502", (502, {"message": "x"})), ("HTTP 200", (200, {})),
                ("no head", [pull(), pull(head=None)]), ("no head", [pull(head={"ref": B})]), ("no head", [None]),
                ("no labels", [dict(pull(), labels=None)]), ("no labels", [dict(pull(), labels=[{}])]),
                ("no number", [pull(n=None)]), ("no body", [pull(body=7)]),
                ("no body", [{k: v for k, v in pull().items() if k != "body"}])):
            with self.subTest(words=words, page=page):
                self.pages = [page]
                self.unread("prs", words)

    def test_an_origin_with_no_address(self):
        conf = PROJECTS / "demo/.git/config"
        kept = conf.read_text()
        self.addCleanup(conf.write_text, kept)
        line = "\turl = https://github.com/example/demo.git\n"
        self.assertIn(line, kept)
        for url in ("", "\turl = https://forge.invalid/x\n"):
            with self.subTest(url=url):
                conf.write_text(kept.replace(line, url))
                self.unread("prs", "address does not read")
        self.assertEqual(self.asked, [])

    def test_an_origin_the_registry_does_not_name(self):
        self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], demo={"github": "example/sealed"})))
        self.unread("prs", "not the repository the registry names")
        self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], demo={"github": "Example/Demo"})))
        self.assertIsInstance(self.got(), lib.Snapshot)

    def test_a_callers_git_dir_names_no_origin(self):
        with patch.dict(os.environ, GIT_DIR=str(PROJECTS / "other/.git"), GIT_CONFIG=str(PROJECTS / "other/.git/config")):
            self.assertIsInstance(self.got(), lib.Snapshot)

    def test_a_ready_pr(self):
        self.pages = [[pull(1, draft=False), pull(2, "claude/box/2026-12-01-two", labels=(), draft=False)]]
        self.assertEqual([r.number for r in lib.classify(self.got())], [1])

    def test_whose_hold_it_is(self):
        self.registry({"repos": {"demo": {"github": "example/demo"}}, "scopes": {}})
        for body, labels, held in (
                (COMMON.HOLD_NOTE, ("hold",), ""), ("x\n\n" + COMMON.CI_HOLD_NOTE, ("hold",), ""), (None, ("hold",), "hold"),
                ("Hold this one, please.", ("hold",), "hold"), (COMMON.CI_HOLD_NOTE, ("hold", "lander-hold"), "lander-hold"),
                (None, ("lander-hold", "hold"), "lander-hold")):
            with self.subTest(body=body, labels=labels):
                self.pages = [[pull(labels=labels, body=body)]]
                (rc, out), row = self.verb(), json.loads(self.verb("--json")[1])["rows"][0]
                self.assertEqual((rc, row["class"], row["owner_hold"]), (0, "unowned", held))
                self.assertEqual("owner-hold (%s)" % held in out if held else "owner-hold" not in out, True, out)

    # ---- guard

    def test_a_torn_registry(self):
        self.registry('{"repos": {"demo"')
        self.unread("guard", "registry does not read")

    def test_the_guard_unread_judges_no_repo(self):
        for case in ("the registry", "the guarded list"):
            self.registry("{" if case == "the registry" else REGISTRY)
            with self.subTest(case=case), patch.object(helmlib, "guard_unread", return_value=True), \
                    patch.object(reads, "repos", side_effect=AssertionError("listed before the guard")):
                rc, out = self.verb("--json")
                d = json.loads(out)
                self.assertEqual((rc, d["rows"], d["read"], self.asked), (3, [], 0, []))
                u, = d["unread"]
                self.assertEqual((u["input"], u["fence"]), ("guard", "unknown"))
                self.assertTrue(u["why"].startswith(case + " does not read"), u)

    # ---- mirror

    def test_no_whole_mirror_leaves_the_repo_unread_once(self):
        top = helmlib.ask_mirror(PROJECTS / "demo")

        def config(key, value):
            return lambda d: subprocess.run(["git", "-C", str(d), "config", key, value], check=True)
        for words, harm in (
                ("holds no mirror", shutil.rmtree), ("exit 128", lambda d: shutil.rmtree(d / "objects")),
                ("no bare clone", config("core.bare", "false")), ("partial", config("remote.origin.promisor", "true")),
                ("partial", config("remote.origin.partialclonefilter", "blob:none")),
                ("partial", lambda d: (d / "objects/pack/pack-1.promisor").write_text("")),
                ("shallow", lambda d: (d / "shallow").write_text(BASE + "\n")),
                ("exit 128", lambda d: (d / "config").write_text("[torn")),
                ("FileNotFoundError", lambda d: shutil.rmtree(d / "objects/pack")),
                ("holds no main", lambda d: git("demo", "update-ref", "-d", "refs/heads/main"))):
            for prs in ([pull(1), pull(2, "claude/box/2026-12-01-two")], []):   # with no candidate it is unread too
                with self.subTest(words=words, prs=len(prs)):
                    self.pages = [prs]
                    shutil.copytree(top, T / "kept.git")
                    try:
                        harm(top)
                        self.unread("mirror", words)
                        rc, out = self.verb("--json")
                        rep = json.loads(out)
                        self.assertEqual((rc, [u["repo"] for u in rep["unread"]]), (3, ["demo"]))
                        self.assertNotIn("demo", [r.get("repo") for r in rep["rows"]])
                    finally:
                        shutil.rmtree(top, ignore_errors=True)
                        (T / "kept.git").rename(top)

    def test_a_mirror_of_master_and_a_linked_one(self):
        top = helmlib.ask_mirror(PROJECTS / "demo")
        git("demo", "branch", "-m", "main", "master")
        self.addCleanup(git, "demo", "branch", "-m", "master", "main")
        self.assertEqual(self.got().mirror, lib.Mirror(BASE))
        top.rename(T / "elsewhere.git")
        self.addCleanup((T / "elsewhere.git").rename, top)
        top.symlink_to(T / "elsewhere.git")
        self.addCleanup(top.unlink)
        self.unread("mirror", "holds no mirror")

    def test_a_main_that_does_not_read_is_not_the_master_beside_it(self):
        top, main = helmlib.ask_mirror(PROJECTS / "demo"), "refs/heads/main"
        kept = git("demo", "rev-parse", main).decode()
        git("demo", "update-ref", "refs/heads/master", SHA)
        self.addCleanup(git, "demo", "update-ref", "-d", "refs/heads/master")
        self.addCleanup((top / main).write_text, kept)
        for text in ("b" * 40 + "\n", "", "torn\n"):   # a lost commit, a file a full disk left empty, a garbled one
            with self.subTest(text=text):
                (top / main).write_text(text)
                self.unread("mirror", "git rev-parse")
        (top / main).write_text(kept)
        self.assertEqual(self.got().mirror, lib.Mirror(BASE))

    # ---- head

    def test_a_head_that_is_not_the_one_github_names(self):
        two, below = "claude/box/2026-12-01-two", "claude/box/2026-12-01"
        ref = "refs/heads/%s/deep" % below
        git("demo", "update-ref", ref, SHA)   # BELOW is a folder of names there, and no branch
        self.addCleanup(git, "demo", "update-ref", "-d", ref)
        lost = "refs/heads/claude/box/lost"   # a ref whose commit is gone
        (helmlib.ask_mirror(PROJECTS / "demo") / lost).write_text("b" * 40 + "\n")
        self.addCleanup(git, "demo", "update-ref", "--no-deref", "-d", lost)
        for words, branch, sha in (("another head", B, BASE), ("does not hold", two, SHA), ("does not hold", below, SHA),
                                   ("exit 128", lost[len("refs/heads/"):], "b" * 40)):
            with self.subTest(words=words, branch=branch):
                self.pages = [[pull(1), pull(7, branch, head={"ref": branch, "sha": sha}), pull(8)]]
                one, bad, other = lib.classify(self.got())
                self.assertEqual((one.kind, bad.kind, bad.input, bad.age, other.kind), ("unowned", "unread", "head", None, "unowned"))
                self.assertIn(words, bad.because)
                self.assertNotIn(branch, bad.because)
                rc, out = self.verb()
                self.assertEqual(rc, 3)
                self.assertIn("demo #7 %s: unread — head: %s; head's age not read, %s; " % (
                    branch, bad.because, "its last entry is done" if branch == B else "no queue entry"), out)
                self.assertIn("in 4 repo(s) read; 0 repo(s) unread\norphans: ", out)
                rep = json.loads(self.verb("--json")[1])
                row, = (r for r in rep["rows"] if r["class"] == "unread" and "fence" not in r and r["repo"] == "demo")
                self.assertEqual((row["pr"], row["input"], row["because"], row["age_s"]), (7, "head", bad.because, None))
                fenced = [r for r in rep["rows"] if "fence" in r]
                self.assertEqual({k for r in fenced for k in r}, {"fence", "class", "age_s", "entry"})

    def test_the_age_is_the_heads(self):
        sha = put("demo", B, {"a": "a"}, {"a": "b"})
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})
        self.pages = [[pull(head={"ref": B, "sha": sha})]]
        row, = lib.classify(self.got())
        self.assertAlmostEqual(row.age, time.time() - AT - 60, delta=30)

    def test_a_callers_git_does_not_reach_the_mirror(self):
        caller = {"GIT_DIR": str(PROJECTS / "other/.git"), "GIT_COMMON_DIR": str(PROJECTS / "other/.git"),
                  "GIT_OBJECT_DIRECTORY": str(PROJECTS / "other/.git/objects"), "GIT_CONFIG": os.devnull,
                  "GIT_CONFIG_PARAMETERS": "'safe.bareRepository'='explicit' 'core.bare'='false'", "GIT_CONFIG_COUNT": "1",
                  "GIT_CONFIG_KEY_0": "core.quotePath", "GIT_CONFIG_VALUE_0": "true"}
        seen, real = [], subprocess.run

        def run(cmd, *a, **kw):
            if str(helmlib.ask_mirror(PROJECTS / "demo")) in cmd:
                n = int(os.environ["GIT_CONFIG_COUNT"])
                seen.append(({k: os.environ.get(k) for k in reads.CALLER_VARS + tuple(reads.READ_VARS)}, dict(
                    (os.environ["GIT_CONFIG_KEY_%d" % k], os.environ["GIT_CONFIG_VALUE_%d" % k]) for k in range(n))))
                self.assertLessEqual(kw["timeout"], reads.GIT_S)
            return real(cmd, *a, **kw)
        with patch.dict(os.environ, caller):
            before = dict(os.environ)
            with patch.object(reads.subprocess, "run", run):
                self.assertEqual([r.kind for r in lib.classify(self.got())], ["unowned"])
            self.assertEqual(dict(os.environ), before)
        self.assertTrue(seen)
        for env, config in seen:
            self.assertEqual(env, dict(dict.fromkeys(("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                                                      "GIT_CONFIG", "GIT_CONFIG_PARAMETERS")), GIT_NO_LAZY_FETCH="1",
                                       GIT_LITERAL_PATHSPECS="1", GIT_NO_REPLACE_OBJECTS="1"))
            self.assertEqual(config, reads.PINS)   # over the caller's own core.quotePath, counted before them

    # ---- docs

    def row(self, *versions):
        """The row of demo's PR 7, whose branch holds VERSIONS, beside PR 8's, whose docs read whole."""
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})
        eight = "claude/box/2026-12-01-eight"
        self.pages = [[pull(n, b, head={"ref": b, "sha": put("demo", b, *v)}) for n, b, v in (
            (7, B, versions), (8, eight, ({PLAN: ask("A")},)))]]
        self.shot = self.got()
        one, other = lib.classify(self.shot)
        self.assertEqual((other.kind, other.waits), ("unowned", 0))
        return one

    def says(self, want, *versions):
        """That demo's PR 7 waits for the owner (WANT) with VERSIONS on its branch; the one item's Item."""
        row = self.row(*versions)
        self.assertEqual((row.kind, row.waits), ("waits-on-owner", 1) if want else ("unowned", 0), row)
        items = dict(self.shot.docs)[7].items
        return items[0] if items else None

    def test_an_item_is_open_by_its_text(self):
        reopened, applied = "  > **Reopened.** the base moved\n", "  > **Applied.** done\n"
        for answer, under, waits in (("", "", True), ("A", "", False), ("", applied, False), ("A", reopened, True),
                                     ("A", reopened + applied, False), ("A", applied + reopened, True)):
            with self.subTest(answer=answer, under=under):
                got = self.says(waits, ({PLAN: ask(answer, under)}, OURS))
                self.assertEqual(got, lib.Item(PLAN, 1, "Which road", bool(answer), waits, False, answer))

    def test_every_doc_the_head_changed(self):
        for name, waits in (("docs/a b/\u00e9.md", True), (":a.md", True), ("docs/plan.txt", False), ("docs/TEMPLATE.md", False),
                            ("x/tests/a.md", False), ("docs/backlog/a.md", False)):
            with self.subTest(name=name):
                self.says(waits, {name: ask()})
        self.says(False, {PLAN: ask()}, {PLAN: None})
        self.says(False, {PLAN: "# x\n\n- **D1 — a note**\n"})   # no Answer box: no ask, as the poll has it
        # the plan is main's already, and the branch adds a question to it
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})   # after main is back
        self.addCleanup(put, "demo", "main", {"README.md": "one"})
        put("demo", "main", {"README.md": "one", PLAN: ask("A")})
        self.assertEqual(self.row({PLAN: ask("A") + ask(n=2)[4:]}).waits, 1)
        put("demo", "main", {"README.md": "one", PLAN: ask()})
        self.assertEqual(self.row({PLAN: None}).kind, "unowned")   # main's own question, in a doc the branch removed
        put("demo", "main", {"README.md": "one"})
        # a sibling's question in the plan, and one in an older brief, beside the branch's own answered one
        row = self.row({PLAN: ask("A") + ask(n=2)[4:], "docs/" + "handoff/2026-11-01-old.md": ask(), "a.md": ask("B")})
        self.assertEqual((row.kind, row.waits), ("waits-on-owner", 2))
        self.assertEqual([(i.doc[-6:], i.n, i.waits) for i in dict(self.shot.docs)[7].items], [
            ("a.md", 1, False), ("old.md", 1, True), ("lan.md", 1, False), ("lan.md", 2, True)])

    def test_a_doc_only_main_changed(self):
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})   # after main is back
        self.addCleanup(put, "demo", "main", {"README.md": "one"})
        put("demo", "main", {"README.md": "one"}, {PLAN: ask()})   # open at the fork, and asked again on main since
        sha = put("demo", B, {"tool.py": "7"})
        put("demo", "main", {"README.md": "one"}, {PLAN: ask()}, {PLAN: ask("A") + ask(n=2)[4:]})
        self.pages = [[pull(head={"ref": B, "sha": sha})]]
        self.assertEqual([(r.kind, r.waits) for r in lib.classify(self.got())], [("unowned", 0)])

    def test_a_no_pick_answer_holds_until_it_is_released(self):
        words, took = {PLAN: ask("none of these")}, KEEL.YOLO_ANSWER % ("2026-12-02", "B")
        back, picked = ({PLAN: ask("none of these", NOPICK)}, OURS), "  > **Picked.** B, taken in\n"
        self.assertTrue(KEEL.taken_answer(took))
        for case, waits, versions in (
                ("the owner's words", True, (words,)),
                ("a session's own words", False, ((words, OURS),)),
                ("a session's edit of the box", True, (words, ({PLAN: ask("A")}, OURS))),
                ("a reply alone", True, (words, ({PLAN: ask("", "  > **Applied.** done\n")}, OURS))),
                ("an unattended take", True, (words, back, ({PLAN: ask(took, NOPICK + picked)}, OURS))),
                ("the owner's letter", False, (words, {PLAN: ask("B")})),
                ("the owner's letter, taken in", False, (words, back, ({PLAN: ask("B", NOPICK + picked)}, OURS))),
                ("a design pass by its line", False, (words, back, (
                    {PLAN: ask("none of these", NOPICK + "  > **Design pass.** redrawn\n")}, OURS))),
                # the trailer ends the hold in git, and the text still reads reopened
                ("a design pass by its trailer alone", True, (words, back, (
                    {PLAN: ask("none of these", NOPICK) + "\nmore\n"}, "x\n\nDesign-pass: %s D1" % PLAN)))):
            with self.subTest(case):
                self.says(waits, *versions)

    def test_a_void_and_a_new_answer(self):
        void = "  > **Void.** another road was taken\n"
        for versions, want in ((({PLAN: ask("A")}, {PLAN: ask("A", void)}), (True, True, "A")),
                               (({PLAN: ask("A", void)}, {PLAN: ask("B", void)}), (True, False, "B")),
                               (({PLAN: ask()}, {PLAN: ask("", void)}), (False, True, ""))):
            with self.subTest(want=want):
                got = self.says(False, *versions)
                self.assertEqual((got.said, got.retired, got.pick), want)
        # keel's history lets no Void end a no-pick's hold, and the poll says open too
        got = self.says(True, {PLAN: ask("none of these")}, ({PLAN: ask("none of these", void)}, OURS))
        self.assertEqual((got.waits, got.retired), (True, True))

    def test_what_keel_reads_in_an_answer(self):
        said = "B - once the base has landed"
        it, = KEEL.parse(ask(said))[1]
        grant = KEEL._conditions().candidate(KEEL, it["answer"], it["options"])[2]
        for judged, waits, pick in ((grant, False, "B"), ("0" * 16, True, "")):
            with self.subTest(judged=judged):
                got = self.says(waits, {PLAN: ask(said, "  > **Picked.** B, taken in (judged %s)\n" % judged)})
                self.assertEqual(got.pick, pick)
        self.assertEqual(self.says(False, {PLAN: ask("as recommended")}).pick, "recommended")
        both = ask("A + B").replace("  Reversible", "  Pick: any\n\n  Reversible")
        self.assertEqual(self.says(False, {PLAN: both}).pick, "set A + B")

    def test_a_moved_doc_keeps_its_hold(self):
        many = {"docs/n%d.txt" % n: "%d\n" % n * 9 for n in range(4)}
        many[os.fsdecode(b"docs/\xe9.txt")] = "e\n" * 9   # no UTF-8, and moved in the same commit
        for old, new in ((PLAN, "docs/plan2.md"), (":a.md", "docs/\u00e9 b.md"), ('docs/a"b.md', "docs/a\rc.md")):
            fast = ['"%s"' % x.replace('"', '\\"').replace("\r", "\\r") for x in (old, new)]   # as fast-import reads a name
            moved = ({fast[0]: ask("none of these")}, dict(many), (dict(
                {k: None for k in many}, **{"docs/m%d.txt" % n: "%d\n" % n * 9 + "z" for n in range(4)}, **{
                    os.fsdecode(b"docs/\xe8.txt"): "e\n" * 9 + "z",
                    fast[0]: None, fast[1]: ask("A") + "\nmore\n"}), OURS))
            for config in ({}, {"diff.renameLimit": "1", "diff.renames": "false", "safe.bareRepository": "explicit"}):
                with self.subTest(new=new, config=config), patch.dict(os.environ, dict(
                        {"GIT_CONFIG_%s_%d" % (w, k): x for k, kv in enumerate(config.items()) for w, x in zip(("KEY", "VALUE"), kv)},
                        GIT_CONFIG_COUNT=str(len(config)))):
                    self.assertEqual(self.says(True, *moved).doc, new)

    def test_a_hold_that_began_after_the_doc_moved(self):
        new = "docs/plan2.md"
        with patch.dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="log.follow", GIT_CONFIG_VALUE_0="true"):
            self.says(True, {PLAN: ask("B")}, ({PLAN: None, new: ask("B")}, OURS), {new: ask("none of these")}, (
                {new: ask("A")}, OURS))

    def test_a_message_that_is_not_utf8(self):
        for said, encoding in ((os.fsdecode(b"caf\xe9"), "UTF-8"), ("caf\u00e9", "UTF-16")):
            with self.subTest(encoding=encoding), patch.dict(
                    os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="i18n.logOutputEncoding", GIT_CONFIG_VALUE_0=encoding):
                self.says(True, ({PLAN: ask("none of these")}, said))

    def test_a_doc_removed_and_put_back(self):
        for name in (PLAN, "-x.md"):   # git would read the second as an option
            with self.subTest(name=name):
                self.says(True, {name: ask("A")}, {name: None}, {name: ask()})

    def test_a_signed_commit_under_a_login_that_checks_signatures(self):
        (T / "gpg").write_text("#!/bin/sh\necho 'gpg: no key' >&2\nexit 1\n")
        (T / "gpg").chmod(0o755)
        put("demo", B, {PLAN: ask("none of these")}, ({PLAN: ask("A")}, OURS))
        plain = git("demo", "cat-file", "commit", B)
        signed = plain.replace(b"\n\n", b"\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\n", 1)
        sha = git("demo", "hash-object", "-t", "commit", "-w", "--stdin", input=signed).decode().strip()
        git("demo", "update-ref", "refs/heads/" + B, sha)
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})
        self.pages = [[pull(head={"ref": B, "sha": sha})]]
        with patch.dict(os.environ, GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="log.showSignature", GIT_CONFIG_VALUE_0="true",
                        GIT_CONFIG_KEY_1="gpg.program", GIT_CONFIG_VALUE_1=str(T / "gpg")):
            self.assertEqual([(r.kind, r.waits) for r in lib.classify(self.got())], [("waits-on-owner", 1)])

    def test_a_read_that_fails_leaves_that_branch_unread(self):
        text, real = ask("none of these"), subprocess.run
        moved = ({PLAN: text}, ({PLAN: None, "docs/plan2.md": text}, OURS))
        self.assertEqual(self.says(True, *moved).doc, "docs/plan2.md")
        sha = put("demo", B, *moved)

        def harm(verb, fault):
            def run(cmd, *a, **kw):
                words = b" ".join(str(w).encode() for w in cmd) + (kw.get("input") or b"")
                if verb in cmd and sha.encode() in words:
                    if fault == "timeout":
                        raise subprocess.TimeoutExpired(cmd, 1)
                    cmd = ["false"]
                return real(cmd, *a, **kw)
            return patch.object(subprocess, "run", run)
        for verb, fault, why in (
                ("--no-renames", "exit", "git diff in the ask poll's mirror: exit 1"), ("--no-renames", "timeout", "TimeoutExpired"),
                ("blob", "exit", "git cat-file in the ask poll's mirror: exit 1"), ("blob", "timeout", "TimeoutExpired"),
                ("log", "exit", "history of an answer (Stop)"), ("log", "timeout", "history of an answer (TimeoutExpired)"),
                ("--batch", "exit", "history of an answer (Stop)"), ("--batch", "timeout", "history of an answer (Stop)"),
                ("-M", "exit", "git diff in the ask poll's mirror: exit 1"), ("-M", "timeout", "history of an answer (TimeoutExpired)")):
            with self.subTest(verb=verb, fault=fault), harm(verb, fault):
                self.unread_docs(self.row(*moved), why)
                self.assertEqual(self.verb()[0], 3)
        self.unread_docs(self.row({PLAN: ask() + ask()[4:]}), "keel cannot parse a doc it changed")   # D1 twice
        with patch.object(reads.Readers, "_keel", staticmethod(LOAD)), patch.object(
                helmlib, "peer", lambda name: None if name == "keel" else str(T / "queue")):
            shot = self.got()
        self.assertEqual([(r.kind, r.because) for r in lib.classify(shot)], [("unread", "keel is not installed here")] * 2)
        self.assertEqual([u.shared for _, u in shot.docs], [True] * 2)   # the host's fault, not a branch's: one card (S5)

    def unread_docs(self, row, why):
        self.assertEqual((row.kind, row.input, row.waits), ("unread", "docs", None))
        self.assertIn(why, row.because)
        self.assertNotIn("plan", row.because)
        self.assertGreater(row.age, 0)

    def test_a_lost_version_is_not_a_removed_doc(self):
        top = helmlib.ask_mirror(PROJECTS / "demo")
        shutil.copytree(top, T / "whole.git")
        self.addCleanup((T / "whole.git").rename, top)
        self.addCleanup(shutil.rmtree, top)
        versions = {PLAN: ask("none of these")}, ({PLAN: ask("A")}, OURS)
        sha = put("demo", B, *versions)
        self.pages = [[pull(head={"ref": B, "sha": sha})]]
        for at, why in ((sha + "^", "lacks an older version of a doc"), (sha, "git cat-file")):
            lost = git("demo", "rev-parse", "%s:%s" % (at, PLAN)).decode().strip()
            (top / "objects" / lost[:2] / lost[2:]).unlink()   # fast-import leaves so few objects loose
            self.unread_docs(lib.classify(self.got())[0], why)

    def test_keels_gits_share_the_deadline_and_the_mirrors_environment(self):
        sha, seen, real = put("demo", B, {PLAN: ask("none of these")}), [], subprocess.run
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})
        self.pages = [[pull(head={"ref": B, "sha": sha})]]

        def run(cmd, *a, **kw):
            if str(helmlib.ask_mirror(PROJECTS / "demo")) in cmd and "--git-dir" not in cmd:   # keel's own
                seen.append((cmd[3], kw["timeout"], {k: os.environ.get(k) for k in reads.CALLER_VARS + tuple(reads.READ_VARS)}))
            return real(cmd, *a, **kw)
        with patch.dict(os.environ, GIT_DIR=str(PROJECTS / "other/.git"), GIT_CONFIG_PARAMETERS="'log.follow'='true'"), \
                patch.object(subprocess, "run", run):
            shot = lib.gather("demo", reads.Readers().inputs(), time.time() + 100)
        self.assertIsInstance(shot, lib.Snapshot, shot)
        row, = lib.classify(shot)
        self.assertEqual(row.kind, "waits-on-owner")
        self.assertEqual([x[0] for x in seen], ["log", "cat-file", "diff"])
        for verb, bound, env in seen:
            self.assertLess(bound, 100, verb)   # keel's own is 120 s for the batch, and none for the others
            self.assertEqual(env, dict(dict.fromkeys(reads.CALLER_VARS), **reads.READ_VARS))

    def park(self, n=1, answer="", topic="one", under=""):
        text = REVIEW.park_item(n, topic, 2, "why")
        return text.replace("➤ Answer:\n", "➤ Answer: %s\n%s" % (answer, under))

    def hit(self, n=1, answer="", dated="2026-12-01-one", under=""):
        return ("- **D%d — Redesign? %s at 0a1b2c3d4: the loop is not converging** (x)\n  - A — split and redo\n"
                "  - B — continue\n  - C — land as is\n\n  Reversible: no\n\n  ➤ Answer: %s\n%s" % (n, dated, answer, under))

    def test_fix_round_heading_depths_and_fences(self):
        for mark in ("##", "###"):
            row = self.row({BRIEF: "# x\n\n%s Build fix round 2026-12-02\n\nfix it\n" % mark})
            self.assertEqual((row.kind, row.because, row.answer), ("run-owed", "its brief holds park's fix round", ""))
        for fence in ("```", "~~~"):
            row = self.row({BRIEF: "# x\n\n%s\n## Build fix round 2026-12-02\n%s\n" % (fence, fence)})
            self.assertEqual(row.kind, "unowned")
        for doc in ("docs/" + "handoff/2026-12-01-two.md", STOP_DOC):
            self.assertEqual(self.row({doc: "# x\n\n## Build fix round 2026-12-02\n"}).kind, "unowned")

    def test_standing_answers_and_reply_closures_through_keel(self):
        void, applied = "  > **Void.** another road was taken\n", "  > **Applied.** done\n"
        fix = "## Build fix round 2026-12-02\n\nfix it\n\n"
        blank, a, b = self.park(), self.park(answer="A"), self.park(answer="B")
        for versions, want in (
                ((b,), ("retired", "cap-park B")), ((a,), ("run-owed", "cap-park A")),
                ((blank,), ("waits-on-owner", "")), ((a + "  > **Reopened.** the base moved\n",), ("waits-on-owner", "")),
                ((self.park(under=applied),), ("unowned", "")), ((fix + self.park(under=applied),), ("run-owed", "")),
                ((a, a + self.hit(2, under=void)), ("run-owed", "cap-park A")), ((blank, fix + blank + void), ("run-owed", "")),
                ((b, b + void), ("unowned", "")), ((blank + void, b + void), ("retired", "cap-park B")),
                ((ask("", applied)[4:],), ("answered", "other ?")),
                ((ask("as recommended")[4:],), ("answered", "other recommended")),
                ((ask("A + B").replace("  Reversible", "  Pick: any\n\n  Reversible")[4:],), ("answered", "other set A + B"))):
            with self.subTest(want=want):
                row = self.row(*({BRIEF: "# x\n\n" + v} for v in versions))
                self.assertEqual((row.kind, row.answer), want)
        # a session's non-pick words hold nothing: answered with unknown pick
        row = self.row(({BRIEF: "# x\n\n" + self.park(answer="none of these")}, OURS))
        self.assertEqual((row.kind, row.answer), ("answered", "cap-park ?"))
        # judged condition on a generated item resolves to its letter
        cond = "# x\n\n" + self.park(answer="B - once the base has landed")
        it, = KEEL.parse(cond)[1]
        grant = KEEL._conditions().candidate(KEEL, it["answer"], it["options"])[2]
        for judged, want in ((grant, ("retired", "cap-park B")), ("0" * 16, ("waits-on-owner", ""))):
            row = self.row({BRIEF: cond + "  > **Picked.** B, taken in (judged %s)\n" % judged})
            self.assertEqual((row.kind, row.answer), want)

    def test_two_docs_437_and_no_dating_git_calls(self):
        seen, real = [], subprocess.run

        def spy(cmd, *a, **kw):
            if cmd[0] == "git" and str(helmlib.ask_mirror(PROJECTS / "demo")) in cmd:
                seen.append(cmd)
            return real(cmd, *a, **kw)
        blank = {BRIEF: "# b\n\n" + self.park(), PLAN: "# p\n\n" + self.hit()}
        park_a, red_a = {BRIEF: "# b\n\n" + self.park(answer="A")}, {PLAN: "# p\n\n" + self.hit(answer="A")}
        want_two = ("answered", "answers disagree, check before acting", "%s#D1 cap-park A, %s#D1 redesign A" % (BRIEF, PLAN))
        with patch.object(subprocess, "run", spy):
            for order in ((blank, park_a, red_a), (blank, red_a, park_a)):
                row = self.row(*order)
                self.assertEqual((row.kind, row.because, row.answer), want_two)
            # #437 replay: Cap park D1 A, then Redesign? D2 blank, then Redesign? D2 A
            c1 = {BRIEF: "# b\n\n" + self.park(1, "A")}
            c2 = {BRIEF: "# b\n\n" + self.park(1, "A") + "\n" + self.hit(2)}
            c3 = {BRIEF: "# b\n\n" + self.park(1, "A") + "\n" + self.hit(2, "A")}
            self.assertEqual((self.row(c1).kind, self.row(c1).answer), ("run-owed", "cap-park A"))
            self.assertEqual((self.row(c1, c2).kind, self.row(c1, c2).answer), ("waits-on-owner", "cap-park A"))
            row = self.row(c1, c2, c3)
            want_437 = "%s#D1 cap-park A, %s#D2 redesign A" % (BRIEF, BRIEF)
            self.assertEqual((row.kind, row.because, row.answer), ("answered", "answers disagree, check before acting", want_437))
            self.registry({"repos": {"demo": {"github": "example/demo"}}, "scopes": {}})
            rc, out = self.verb()
            self.assertEqual(rc, 0)
            self.assertIn("demo #7 %s: answered — answers disagree, check before acting (%s);" % (B, want_437), out)
            jrow = next(r for r in json.loads(self.verb("--json")[1])["rows"] if r.get("repo") == "demo" and r["pr"] == 7)
            self.assertEqual((jrow["class"], jrow["because"], jrow["answer"], jrow["open"]), (
                "answered", "answers disagree, check before acting", want_437, 0))
            self.registry(REGISTRY)
            # permute order in file, renumber repeated titles, reuse a number, restore a brief
            permuted = self.row({BRIEF: "# b\n\n" + self.hit(2, "A") + "\n" + self.park(1, "A")})
            self.assertEqual((permuted.kind, permuted.answer), ("answered", want_437))
            renumbered = self.row({BRIEF: "# b\n\n" + self.park(1, "A") + "\n" + self.park(2, "B")},
                                  {BRIEF: "# b\n\n" + self.park(2, "A") + "\n" + self.park(3, "B")})
            self.assertEqual((renumbered.kind, renumbered.because, renumbered.answer), (
                "answered", "answers disagree, check before acting", "%s#D2 cap-park A, %s#D3 cap-park B" % (BRIEF, BRIEF)))
            reused = self.row(c1, {BRIEF: "# b\n\n" + ask("B")[4:]})
            self.assertEqual((reused.kind, reused.answer), ("answered", "other B"))
            restored = self.row(park_a, {BRIEF: None}, dict(park_a, **red_a))
            self.assertEqual((restored.kind, restored.because, restored.answer), want_two)
        self.assertTrue(seen)
        for cmd in seen:
            self.assertNotIn("rev-list", cmd)
            self.assertNotIn("--raw", cmd)
            self.assertFalse(any(str(w).endswith("^@") for w in cmd), cmd)

    # ---- the verb

    def test_the_verb_reads_whole_and_writes_nothing(self):
        def tree():
            return sorted((str(p), p.stat().st_size) for p in T.rglob("*") if p.name != "queue.calls")
        before = tree()
        rc, out = self.verb()
        self.assertEqual(tree(), before)
        self.assertEqual((T / "queue.calls").read_text(), "list --all --json\n")   # once a pass, and the one verb asked
        lines = out.splitlines()
        self.assertEqual(rc, 0)
        self.assertRegex(lines[0], r"^demo #7 %s: unowned — no item of its own and no fix round; head \d+ d old, its last entry is done; "
                                   r"0 of the 1 lines it adds are on main$" % B)
        self.assertEqual(lines[-2:], [
            "orphans: 4 hold PR(s) with no live queue entry in 4 repo(s) read; 0 repo(s) unread",
            "orphans: 4 unowned"])

    def test_a_fenced_repos_row_names_nothing(self):
        rc, out = self.verb("--json")
        fenced = [r for r in json.loads(out)["rows"] if "fence" in r]
        self.assertEqual(sorted(r["fence"] for r in fenced), ["confidential", "guarded"])
        self.assertEqual({k for r in fenced for k in r}, {"fence", "class", "age_s", "entry"})
        said = [out, self.verb()[1]]
        self.pages = [(502, None)]
        said += [self.verb()[1], self.verb("--json")[1]]
        self.pages = [[pull(head={"ref": B, "sha": BASE})]]   # each row unread: a fenced one says so, and not why
        said += [self.verb()[1], self.verb("--json")[1]]
        self.assertIn("a confidential repo's PR: unread; head's age not read, no queue entry\n", said[-2])
        self.addCleanup(put, "sealed", B, {"tool.py": "pass"})
        self.pages = [[pull(head={"ref": B, "sha": put("sealed", B, {PLAN: ask()})})]]
        said += [self.verb()[1], self.verb("--json")[1]]
        self.assertRegex(said[-2], r"(?m)^a confidential repo's PR: waits-on-owner; head \d+ d old, no queue entry$")
        # conflicting standing answers in a fenced repo show only class, age and entry
        self.pages = [[pull(head={"ref": B, "sha": put("sealed", B, {BRIEF: "# b\n\n" + self.park(1, "A") + "\n" + self.hit(2, "A")})})]]
        said += [self.verb()[1], self.verb("--json")[1]]
        self.assertRegex(said[-2], r"(?m)^a confidential repo's PR: answered; head \d+ d old, no queue entry$")
        self.assertEqual([sorted(r) for r in json.loads(said[-1])["rows"] if "fence" in r],
                         [["age_s", "class", "entry", "fence"]] * 2)
        for text in said[-2:]:
            for secret in ("sealed", "transcripts", BRIEF, "cap-park", "redesign", "disagree"):
                self.assertNotIn(secret, text)
        self.pages = [[pull(labels=("hold", "lander-hold"))]]
        with patch.object(reads, "overlap", side_effect=AssertionError) as hint:
            self.registry(dict(REGISTRY, repos={n: REGISTRY["repos"][n] for n in ("sealed", "transcripts")}))
            said += [self.verb()[1], self.verb("--json")[1]]
        hint.assert_not_called()
        for text in said:
            for line in (x for x in text.splitlines() if x.startswith("a ")):
                self.assertNotRegex(line, "owner-hold|overlap|lines it")
            for name in ("sealed", "transcripts"):
                self.assertNotIn(name, text)

    def test_a_hint_that_does_not_read_changes_nothing_else(self):
        later = "claude/box/2026-12-01-later"
        self.pages = [[pull(), pull(9, later, head={"ref": later, "sha": "0" * 40}, labels=())]]
        self.registry({"repos": {"demo": {"github": "example/demo"}}, "scopes": {}})
        rc, out = self.verb()
        self.assertEqual((rc, out.count("; 0 of the 1 lines it adds are on main, overlap not read on 1 later PR(s)\n")), (0, 1), out)
        some, seen = {"where": "main", "lines": 0, "of": 1, "standing": 0, "unread": []}, []
        with patch.object(reads, "_tree", side_effect=OSError):
            rc, out = self.verb()
            self.assertEqual((rc, out.count("; overlap not read\n")), (0, 1), out)
            seen.append((None, json.loads(self.verb("--json")[1])))
        seen.append((dict(some, unread=[9]), json.loads(self.verb("--json")[1])))
        self.pages[0].pop()
        seen.append((some, json.loads(self.verb("--json")[1])))
        for want, d in seen:
            self.assertEqual(d["rows"][0].pop("overlap"), want)
            d["rows"][0].pop("age_s"), d.pop("lines")
        self.assertEqual(seen[0][1], seen[1][1])
        self.assertEqual(seen[1][1], seen[2][1])

    def test_a_second_key_opens_no_closed_repo(self):
        for name, mark in (("sealed", "confidential"), ("transcripts", "guarded")):
            with self.subTest(name=name):
                self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], other={"github": "Example/" + name})))
                self.assertEqual(reads.Readers().guard("other", soon()), lib.Guard(mark))

    def test_one_repo_unread_leaves_the_others(self):
        def api(method, path, **kw):
            return (502, None) if "/demo/" in path else self.api(method, path, **kw)
        with patch.object(COMMON, "api", api):
            rc, out = self.verb("--json")
        d = json.loads(out)
        self.assertEqual((rc, d["read"]), (3, 3))
        self.assertEqual(d["unread"], [{"repo": "demo", "input": "prs", "why": "the open PRs do not read (HTTP 502)"}])
        self.assertEqual([r["repo"] for r in d["rows"] if "repo" in r], ["other"])

    def test_a_spent_deadline_still_names_an_open_repo(self):
        late = patch.object(lib, "time")   # orphanlib's clock alone: the first PR list answers past the deadline
        with late as clock:
            clock.time.side_effect = lambda: soon() + 60 if self.asked else time.time()
            results = reads.sweep(soon())[0]
        unread = lib.report(results)["unread"]
        self.assertEqual([(u.get("repo"), u.get("fence")) for u in unread], [
            ("demo", None), ("other", None), (None, "confidential"), (None, "guarded")])
        self.assertEqual([u["input"] for u in unread], ["prs", "queue", "queue", "queue"])

    def test_a_sweep_reads_the_named_repos_in_their_order(self):
        for names in (["other", "demo", "gone"], ["demo", "other"]):
            self.assertEqual([r.repo for r in reads.sweep(soon(), names=names)[0]], names[:2])

    def test_a_repo_with_no_github_address_is_counted(self):
        self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], other={"forge": "none"})))
        rc, out = self.verb()
        self.assertEqual(rc, 0)
        self.assertEqual(out.splitlines()[-2:], [
            "orphans: 3 hold PR(s) with no live queue entry in 3 repo(s) read; 0 repo(s) unread; 1 not on GitHub",
            "orphans: 3 unowned"])
        for row in ({"github": ["example/other"]}, "torn"):   # a torn row says nothing of where the repo is
            with self.subTest(row=row):
                self.registry(dict(REGISTRY, repos=dict(REGISTRY["repos"], other=row)))
                rc, out = self.verb("--json")
                d = json.loads(out)
                self.assertEqual((rc, d["skipped"], [u["repo"] for u in d["unread"]]), (3, 0, ["other"]))


class Hint(unittest.TestCase):
    """R17's overlap on a finished row, over a real mirror."""
    START = {"a.py": "first line\nold line\n", "gone.py": "dead one\ndead two\n"}
    MINE = {"a.py": "first line\nnew one\nnew two\n}\n"}   # adds two lines worth a count, removes one

    def shot(self, mine, main=None, others=()):
        """demo's PR 7 with MINE on it, OTHERS ((number, files, labels)) beside it, and main gone on to MAIN since."""
        self.addCleanup(put, "demo", B, {"tool.py": "pass"})
        self.addCleanup(put, "demo", "main", {"README.md": "one"})
        put("demo", "main", self.START)
        prs = [lib.PR(7, B, put("demo", B, mine), ("hold",))]
        for n, files, labels in others:
            branch = "claude/box/2026-12-01-n%d" % n
            prs.append(lib.PR(n, branch, put("demo", branch, files), labels))
        tip = put("demo", "main", self.START, *[main] if main else [])
        return dataclasses.replace(shot(prs), mirror=lib.Mirror(tip))

    def hint(self, snapshot, deadline=None):
        row, = (r for r in lib.classify(snapshot) if r.number == 7)
        return reads.overlap(row, snapshot, deadline or soon(), {})

    def test_where_most_of_it_stands(self):
        half, whole = {"a.py": "first line\nold line\nnew one\n"}, {"a.py": "new two\r\nnew one\n"}
        for name, main, others, want in (
                ("main", half, (), ("main", 1, 2, 1)), ("nowhere", None, (), ("main", 0, 2, 1)),
                ("a later hold PR", half, [(8, half, ("hold",)), (9, whole, ("hold",))], (9, 2, 2, 0)),
                ("a later ready PR", None, [(9, whole, ())], (9, 2, 2, 0)),
                ("an earlier PR", half, [(3, whole, ("hold",))], ("main", 1, 2, 1)),
                ("main before a PR that ties", whole, [(9, whole, ())], ("main", 2, 2, 0)),
                ("the first of two", None, [(9, half, ()), (8, half, ())], (8, 1, 2, 1)),
                ("another path", {"b.py": whole["a.py"]}, (), ("main", 0, 2, 1))):
            with self.subTest(name):
                self.assertEqual(self.hint(self.shot(self.MINE, main, others)), lib.Overlap(*want))

    def forked(self, mine, landed, nine, *after):
        """The hint of PR 7 with MINE, where main took LANDED, PR 9 left it there with NINE, and main went on to AFTER."""
        self.shot(mine)
        put("demo", "main", self.START, landed)
        nine = lib.PR(9, "claude/box/2026-12-01-n9", put("demo", "claude/box/2026-12-01-n9", nine), ())
        tip = put("demo", "main", self.START, landed, *after)
        seven = lib.PR(7, B, git("demo", "rev-parse", "refs/heads/" + B).decode().strip(), ("hold",))
        return self.hint(dataclasses.replace(shot([seven, nine]), mirror=lib.Mirror(tip)))

    def test_a_later_pr_is_named_for_what_it_adds_itself(self):
        got = self.forked(self.MINE, {"a.py": "first line\nnew one\nnew two\n"}, {"z.py": "its own\n"},
                          {"a.py": "first line\nnew one\nnew two, edited\n"})
        self.assertEqual(got, lib.Overlap("main", 1, 2, 0))   # 9 holds both, and wrote neither
        lines = ["line %d\n" % n for n in range(5)]
        for landed, want in ((2, (9, 5, 5, 2)), (3, ("main", 3, 5, 2))):   # 9 adds the rest, and holds all five
            with self.subTest(landed=landed):
                got = self.forked({"a.py": "".join(lines)}, {"a.py": self.START["a.py"] + "".join(lines[:landed])},
                                  {"a.py": self.START["a.py"] + "".join(lines)})
                self.assertEqual(got, lib.Overlap(*want))

    def test_what_is_left_out(self):
        text = "a line of its own\n"
        lists = ("TODO.md", ".helloworld/allowlist.txt", "CHANGELOG.md", "modules/x/CHANGELOG.md", "docs/" + "handoff/a.md")
        self.assertEqual(self.hint(self.shot(dict.fromkeys(lists, text), dict.fromkeys(lists, text))), lib.Overlap("main", 0, 0, 0))
        near = ("docs/TODO.md", "x/.helloworld/allowlist.txt", "MYCHANGELOG.md", "docs/a.md")
        self.assertEqual(self.hint(self.shot(dict.fromkeys(near, text), dict.fromkeys(near, text))), lib.Overlap("main", 4, 4, 0))
        binary = {"b.bin": "\0one line\n", "a.py": "\0first line\n"}   # one new, one that was text
        self.assertEqual(self.hint(self.shot(binary, binary)), lib.Overlap("main", 0, 0, 0))
        self.assertEqual(self.hint(self.shot(self.MINE, {"a.py": "\0\nnew one\n"})), lib.Overlap("main", 0, 2, 0))

    def test_a_removal_that_stands(self):
        gone = {"gone.py": None}
        got = self.hint(self.shot(gone))
        self.assertEqual(got, lib.Overlap("main", 0, 0, 2))
        self.assertEqual(lib.overlap_said(got), "it adds no line to look for, 2 it removes still on main")
        self.assertEqual(self.hint(self.shot(gone, gone)), lib.Overlap("main", 0, 0, 0))
        self.assertEqual(lib.overlap_said(lib.Overlap(9, 2, 3, 1)), "2 of the 3 lines it adds are on #9, 1 it removes still on #9")

    def test_a_read_that_fails(self):
        snapshot, real = self.shot(self.MINE, others=[(9, self.START, ())]), subprocess.run
        self.assertEqual(self.hint(snapshot).of, 2)
        self.assertIsNone(self.hint(snapshot, time.time() + 0.5))
        # a head the mirror lacks, though the branch's ref stands there at another commit
        seven, nine = snapshot.prs
        self.assertIsNone(self.hint(dataclasses.replace(snapshot, prs=(seven._replace(sha="0" * 40), nine))))
        carrier = lib.PR(8, B, seven.sha, ())
        got = self.hint(dataclasses.replace(snapshot, prs=(seven, carrier, nine._replace(sha="0" * 40))))
        self.assertEqual(got, lib.Overlap(8, 2, 2, 0, (9,)))
        self.assertEqual(lib.overlap_said(got), "2 of the 2 lines it adds are on #8, overlap not read on 1 later PR(s)")

        def harm(verb, fault):
            def run(cmd, *a, **kw):
                if verb in cmd and fault == "timeout":
                    raise subprocess.TimeoutExpired(cmd, 1)
                r = real(cmd, *a, **kw)
                if verb in cmd:
                    r.returncode = 1 if fault == "exit" else r.returncode
                    r.stdout = r.stdout[:-9] if fault == "cut" else r.stdout
                return r
            return patch.object(subprocess, "run", run)
        for verb, fault in [(v, f) for v in ("merge-base", "ls-tree", "--batch") for f in ("exit", "timeout")] + [("--batch", "cut")]:
            with self.subTest(verb=verb, fault=fault), harm(verb, fault):
                self.assertIsNone(self.hint(snapshot))
        lost = git("demo", "rev-parse", snapshot.prs[0].sha + ":a.py").decode().strip()
        blob = helmlib.ask_mirror(PROJECTS / "demo") / "objects" / lost[:2] / lost[2:]
        kept = blob.read_bytes()
        self.addCleanup(blob.write_bytes, kept)
        blob.unlink()
        self.assertIsNone(self.hint(snapshot))

    def test_the_pass_lists_a_commit_once(self):
        snapshot, seen, real = self.shot(self.MINE, others=[(8, self.MINE, ("hold",)), (9, self.START, ())]), [], subprocess.run

        def run(cmd, *a, **kw):
            seen.append(cmd[5])
            return real(cmd, *a, **kw)
        trees = {}
        with patch.object(subprocess, "run", run):
            for row in lib.classify(snapshot):
                self.assertIsNotNone(reads.overlap(row, snapshot, soon(), trees))
        self.assertEqual({v: seen.count(v) for v in seen}, {"merge-base": 2, "ls-tree": 3, "cat-file": 2})
        # 7 and 8 hold one commit here, as main and their base do


if __name__ == "__main__":
    unittest.main()

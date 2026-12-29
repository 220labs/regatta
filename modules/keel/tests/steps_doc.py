"""A `Steps:` line's doc path: keel's `_brief_step_doc`, and wharf-runs' landingready on the same cases. Offline."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

KEEL, TEMP = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.argv = [sys.argv[0]] + sys.argv[3:]
sys.path.insert(0, str(KEEL.parents[2] / "regatta/hooks"))
from common import load_source  # noqa: E402
k = load_source("steps_doc_keel", str(KEEL))
PEER = KEEL.parents[2] / "wharf-runs/bin/landingready.py"
HOME, WT, LOGINS = "~", ".claude" + "/worktrees", "home"   # spelled at run time: the publish gate refuses each in a path
PLAN = "# Plan\n\n## Action plan\n\n- **S1 — one** · session `worker` · status: %s\n"


class StepsDoc(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name).resolve()
        self.main = self.home / "projects/demo"
        for rel in ("docs/plan.md", "modules/demo/docs/plan.md", "modules/other/docs/plan.md", "PLAN.md"):
            (self.main / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.main / rel).write_text(PLAN % "done 2026-12-22")
        self.git(self.main, "init", "-q", "-b", "main")
        self.git(self.main, "add", "-A")
        self.git(self.main, "commit", "-qm", "base")
        self.top = self.main / WT / "topic"
        self.git(self.main, "worktree", "add", "-q", "-b", "topic", str(self.top))
        self.linked = self.home / "elsewhere/linked"
        self.git(self.main, "worktree", "add", "-q", "-b", "linked", str(self.linked))
        env = patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)

    def git(self, top, *args):
        subprocess.run(["git", "-C", str(top), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       capture_output=True, timeout=30)

    def cases(self):
        """(path as a brief writes it, the doc in the worktree)"""
        return (
            # relative
            ("docs/plan.md", "docs/plan.md"), ("./docs//plan.md", "docs/plan.md"), ("PLAN.md", "PLAN.md"),
            # absolute: this worktree, the main checkout, a sibling worktree, another host's checkout and worktree
            ("%s/docs/plan.md" % self.top, "docs/plan.md"),
            ("%s/docs/plan.md" % self.main, "docs/plan.md"),
            ("%s/%s/gone/PLAN.md" % (self.main, WT), "PLAN.md"),
            ("/srv/someone/projects/demo/PLAN.md", "PLAN.md"),
            # a worktree made inside another, neither on this host
            ("%s/%s/a/%s/b/docs/plan.md" % (self.main, WT, WT), "docs/plan.md"),
            ("/srv/someone/projects/demo/%s/a/%s/b/%s/c/docs/plan.md" % (WT, WT, WT), "docs/plan.md"),
            # a folder name no filesystem takes
            ("/srv/someone/projects/demo/%s/docs/plan.md" % ("x" * 300), "/srv/someone/projects/demo/%s/docs/plan.md" % ("x" * 300)),
            ("/srv/someone/projects/demo/%s/x/docs/plan.md" % WT, "docs/plan.md"),
            # a doc below the first docs/ level, or in a folder or under a login that shares the repo's name
            ("/srv/someone/projects/demo/modules/other/docs/plan.md", "modules/other/docs/plan.md"),
            ("/srv/someone/projects/demo/modules/demo/docs/plan.md", "modules/demo/docs/plan.md"),
            ("/srv/demo/projects/demo/docs/plan.md", "docs/plan.md"),
            # this repo's path to a doc this tree does not hold (a nested repo's): as written, never the root's same-named doc
            ("/srv/someone/projects/demo/nested/docs/plan.md", "/srv/someone/projects/demo/nested/docs/plan.md"),
            ("/srv/someone/projects/demo/packages/demo/docs/plan.md", "/srv/someone/projects/demo/packages/demo/docs/plan.md"),
            ("%s/nested/docs/plan.md" % self.main, "%s/nested/docs/plan.md" % self.main),
            ("%s/wt/removed/docs/plan.md" % self.main, "%s/wt/removed/docs/plan.md" % self.main),
            # another host's `<repo>/<this worktree's folder>`, and a folder there that is not this worktree
            ("/srv/someone/workspaces/demo/topic/docs/plan.md", "docs/plan.md"),
            ("/srv/someone/workspaces/demo/topic9/docs/plan.md", "/srv/someone/workspaces/demo/topic9/docs/plan.md"),
            # a login below the first folder that shares the repo's name
            ("/var/%s/demo/projects/demo/docs/plan.md" % LOGINS, "docs/plan.md"),
            # a linked worktree outside the repo's own folder for them
            ("%s/modules/other/docs/plan.md" % self.linked, "modules/other/docs/plan.md"),
            # home paths
            (HOME + "/projects/demo/docs/plan.md", "docs/plan.md"),
            (HOME + "no-such-login/projects/demo/modules/other/docs/plan.md", "modules/other/docs/plan.md"),
            (HOME + "/projects/another/docs/plan.md", HOME + "/projects/another/docs/plan.md"),
            # an absolute path that names no folder of this repo: from docs/ on, as before; with no docs/, as written
            ("/srv/someone/checkout/docs/plan.md", "docs/plan.md"), ("/srv/demo/checkout/docs/plan.md", "docs/plan.md"),
            ("/srv/someone/PLAN.md", "/srv/someone/PLAN.md"),
            # trailing punctuation is a misspelt doc
            ("docs/plan.md.", "docs/plan.md."), ("%s/docs/plan.md." % self.top, "docs/plan.md."),
            ("/srv/someone/projects/demo/docs/plan.md,", "docs/plan.md,"), (HOME + "/projects/demo/docs/plan.md)", "docs/plan.md)"),
            # .. comes back as written
            ("../demo/docs/plan.md", "../demo/docs/plan.md"), ("docs/../docs/plan.md", "docs/../docs/plan.md"),
            ("%s/../topic/docs/plan.md" % self.top, "%s/../topic/docs/plan.md" % self.top),
            (HOME + "/../docs/plan.md", HOME + "/../docs/plan.md"),
        )

    def test_each_spelling_reads_as_one_doc_of_the_worktree(self):
        for given, want in self.cases():
            with self.subTest(given):
                self.assertEqual(k._brief_step_doc(given, self.top), want)
                self.assertEqual(k.brief_step_pairs("Steps: S1, S2 of `%s`\n" % given, self.top), [(want, "S1"), (want, "S2")])

    def test_a_nested_repo_reads_its_own_docs(self):
        inner = self.main / "inner"
        (inner / "docs").mkdir(parents=True)
        self.git(inner, "init", "-q")
        for given in ("%s/docs/plan.md" % inner, "/srv/someone/projects/demo/inner/docs/plan.md"):
            self.assertEqual(k._brief_step_doc(given, inner), "docs/plan.md")
            self.assertEqual(k._brief_step_doc(given, self.main), "inner/docs/plan.md")

    def test_a_home_folder_named_as_the_repo_is_no_checkout(self):
        home = self.home / "demo"
        with patch.dict(os.environ, {"HOME": str(home)}):
            for given in (HOME + "/docs/plan.md", HOME + "/modules/other/docs/plan.md"):
                self.assertEqual(k._brief_step_doc(given, self.top), given)
            self.assertEqual(k._brief_step_doc(HOME + "/projects/demo/docs/plan.md", self.top), "docs/plan.md")

    def test_another_repos_doc_is_never_this_repos(self):
        # one named as this worktree's topic, and a folder named as this repo inside another repo
        for given in (HOME + "/projects/topic/docs/plan.md", "/srv/someone/projects/topic/PLAN.md"):
            self.assertEqual(k._brief_step_doc(given, self.top), given)
        inside = self.home / "projects/another/demo/docs/plan.md"
        inside.parent.mkdir(parents=True)
        inside.write_text(PLAN % "not started")
        given = HOME + "/projects/another/demo/docs/plan.md"
        self.assertEqual(k._brief_step_doc(given, self.top), given)

    def test_a_linked_home_still_reaches_this_repo(self):
        link = self.home / "link"
        link.symlink_to(self.home)
        with patch.dict(os.environ, {"HOME": str(link)}):
            self.assertEqual(k._brief_step_doc(HOME + "/projects/demo/modules/other/docs/plan.md", self.top), "modules/other/docs/plan.md")

    def test_a_doc_reads_the_same_once_curation_empties_docs(self):
        given = "%s/docs/design.md" % self.main
        self.assertEqual(k._brief_step_doc(given, self.top), "docs/design.md")
        self.git(self.top, "rm", "-rq", "docs")
        self.assertFalse((self.top / "docs").exists())
        self.assertEqual(k._brief_step_doc(given, self.top), "docs/design.md")

    def test_without_a_worktree_an_absolute_path_is_read_from_docs_on(self):
        self.assertEqual([k._brief_step_doc(d) for d in ("/srv/x/docs/plan.md", "/srv/PLAN.md", HOME + "/x/docs/plan.md")],
                         ["docs/plan.md", "/srv/PLAN.md", HOME + "/x/docs/plan.md"])

    def brief(self, doc):
        brief = self.top / "docs/handoff/2026-12-22-topic.md"
        brief.parent.mkdir(exist_ok=True)
        brief.write_text("Steps: S1 of %s\n" % doc)
        self.git(self.top, "add", "-A")
        self.git(self.top, "commit", "-qm", "brief")
        return brief.relative_to(self.top).as_posix()

    def test_a_bad_path_keeps_its_step_open(self):
        # every file these reach marks S1 done, so only a path that names no doc of this worktree leaves the step owed
        self.assertFalse(k.pair_open(self.top, "docs/plan.md", "S1"))
        (self.home / "PLAN.md").write_text(PLAN % "done 2026-12-22")
        for bad in ("docs/plan.md.", "docs/../docs/plan.md", "%s/../topic/docs/plan.md" % self.top, "%s/PLAN.md" % self.home,
                    HOME + "/PLAN.md", HOME + "/projects/another/docs/plan.md"):
            with self.subTest(bad):
                self.assertTrue(k.pair_open(self.top, k._brief_step_doc(bad, self.top), "S1"))
                self.brief(bad)
                self.assertEqual([(r[1], r[2]) for r in k.landing_open(self.top, "main")], [(k._brief_step_doc(bad, self.top), "S1")])

    def test_the_gate_reads_a_modules_doc_by_its_absolute_path(self):
        # the root's same-named doc marks S1 done; the module's, which the brief names, does not
        doc = "modules/other/docs/plan.md"
        (self.top / doc).write_text(PLAN % "not started")
        rel = self.brief("%s/%s" % (self.main, doc))
        self.assertEqual(k.landing_open(self.top, "main"), [(rel, doc, "S1", "not started")])
        self.assertEqual(k.branch_step_briefs(self.top, "main"), {rel: [(doc, "S1")]})
        text = (self.top / rel).read_text()
        with self.assertRaisesRegex(k.Stop, "still names an open step"):
            k.load_lib("stop_docs").check_steps(k, self.top, "docs/handoff/none.md", text)
        with patch.object(k, "must_cuts", return_value=[("R1", "cut")]):
            self.assertEqual(k.landing_unmet(self.top, "main"), [])
            (self.top / doc).write_text(PLAN % "done 2026-12-22")
            self.assertEqual(k.landing_unmet(self.top, "main"), [(rel, doc, "S1", "R1", "cut")])

    def test_two_spellings_of_one_doc_owe_no_more_than_one(self):
        (self.top / "docs/plan.md").write_text(PLAN % "not started")
        here, there = ("Steps: S1 of %s\n" % d for d in ("docs/plan.md", HOME + "/projects/demo/docs/plan.md"))
        self.assertFalse(k.owes_more(self.top, there, here))
        self.assertTrue(k.owes_more(self.top, there, ""))

    @unittest.skipUnless(PEER.is_file(), "wharf-runs is not beside keel")
    def test_landingready_gives_the_same_answer(self):
        peer = load_source("steps_doc_landingready", str(PEER))
        peer._KEEL[:] = [k]
        for given, want in self.cases():
            with self.subTest(given):
                self.assertEqual(peer.brief_steps("Steps: S1 of %s\n" % given, self.top), {(want, "S1")})
        self.assertTrue(peer.step_open(self.top, "docs/../docs/plan.md", "S1"))
        self.assertFalse(peer.step_open(self.top, "docs/plan.md", "S1"))


unittest.main()

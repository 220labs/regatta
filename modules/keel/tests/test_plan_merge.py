"""Plan header merges: real git drivers and keel's own step/stamp reader, offline."""
import contextlib
import importlib.machinery
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

KEEL, TEMP = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.argv = [sys.argv[0]] + sys.argv[3:]
k = importlib.machinery.SourceFileLoader("plan_merge_keel", str(KEEL)).load_module()
LM = KEEL.parents[2] / "wharf/bin/list-merge"

PLAN = """# Test plan
Status: answered — 0 of 0 decisions answered · action plan: 0 of 3 steps done · handed over 2026-01-01
Routed: 2026-01-01T00:00:00Z · page base · claude/test/base

## Action plan

- **S1 — First** · session `worker` · after: — · status: not started

First step's description.

- **S2 — Second** · session `worker` · after: — · status: not started

Second step's description.

- **S3 — Third** · session `worker` · after: — · status: not started

## Notes

Shared prose.
"""


# A real plan's steps sit on consecutive lines (docs/framework-overhead-2026-11-12.md): git reads two
# adjacent stamps as one hunk, which a merge by step id settles (round 3's review).
ADJACENT = PLAN.replace("\n\nFirst step's description.\n\n", "\n").replace("\n\nSecond step's description.\n\n", "\n")

DUPLICATE_D = "\n- **D7 — Pick.**\n  - A — First\n  - B — Second\n  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer:\n"


class PlanMerge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.path = self.repo / "docs/plan.md"
        self.path.parent.mkdir()
        self.path.write_text(PLAN)
        self.g("init", "-q", "-b", "main")
        # Exercise the repository's real attribute, including its recursive Markdown glob.
        # The repository's real attribute where it exists; the public twin publishes no root .gitattributes,
        # so its line stands in there (round 4's review: every case errored in setUp on the twin)
        root = KEEL.parents[3] / ".gitattributes"
        self.attrs = root.read_text() if root.is_file() else "docs/**/*.md merge=keel\n"
        (self.repo / ".gitattributes").write_text(self.attrs)
        self.g("add", "."); self.g("commit", "-qm", "base")
        self.base = self.g("rev-parse", "HEAD").stdout.strip()
        self.ours, self.theirs = self.side("work", "S1"), self.side("main", "S2")
        self.g("checkout", "-q", "work")

    def g(self, *args, ok=True):
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def side(self, branch, sid):
        self.g("checkout", "-q", "-B", branch, self.base)
        with contextlib.redirect_stdout(io.StringIO()):
            k.keel_step(self.path, sid, "done", date="2026-01-02", branch="claude/test/" + branch, stamp_after=True)
        text = self.path.read_text().replace("page base · claude/test/base", "page " + branch + " · claude/test/" + branch)
        self.path.write_text(text)
        self.g("commit", "-qam", branch)
        return text

    def assert_merged(self, text):
        self.assertIn("action plan: 2 of 3 steps done", text)
        self.assertIn("page work · claude/test/work", text)
        self.assertNotIn("<<<<<<<", text)
        self.assertEqual(k.keel_disagrees(k.keel_derive(text)), [])

    def test_two_stamped_steps_through_installed_driver(self):
        r = subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.g("merge", "--no-edit", "main")
        self.assert_merged(self.path.read_text())
        self.assertEqual(self.g("diff", "--name-only", "--diff-filter=U").stdout, "")

    def test_rebase_keeps_replayed_branch_routing(self):
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("rebase", "main")
        self.assert_merged(self.path.read_text())
        self.assertEqual(self.g("status", "--porcelain").stdout, "")

    def test_rebase_keeps_branch_routing_when_upstream_has_none(self):
        self.g("checkout", "-q", "main")
        self.path.write_text(k.without_routed(self.theirs))
        self.g("commit", "-qam", "upstream without a page")
        self.g("checkout", "-q", "work")
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("rebase", "main")
        self.assert_merged(self.path.read_text())

    def test_rebase_preserves_absent_branch_routing(self):
        self.path.write_text(k.without_routed(self.ours))
        self.g("commit", "-qam", "branch without a page")
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("rebase", "main")
        self.assertNotIn("Routed:", self.path.read_text())
        self.assertIn("2 of 3 steps done", self.path.read_text())

    def test_rebase_index_resolution_keeps_branch_routing(self):
        self.assertNotEqual(self.g("rebase", "main", ok=False).returncode, 0)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_merged(self.path.read_text())

    def make_set(self, identical=False, dependency=False):
        self.g("checkout", "-q", "-B", "set-base", self.base)
        self.path = self.repo / "docs/deck-2026-01-01.md"
        self.component = self.repo / "docs/deck-alpha-2026-01-01.md"
        entry = "".join(line for line in PLAN.splitlines(keepends=True) if "**S3" not in line)
        entry = entry.replace("0 of 3", "0 of 2") + "\n[Alpha](deck-alpha-2026-01-01.md)\n"
        if dependency:
            entry = entry.replace("after: —", "after: alpha D1", 1)
        self.path.write_text(entry)
        self.component.write_text("# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1, S2 (0 of 2 done)\n"
                                  "Routed: 2026-01-01T00:00:00Z · page base · claude/test/base\n\nComponent prose.\n")
        if dependency:
            self.component.write_text(self.component.read_text() + "\n- **D1 — Choice.**\n  - A — First\n  - B — Second\n"
                                      "  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer: A\n\n> **Applied.** chosen\n")
        self.g("add", "docs"); self.g("commit", "-qm", "set base")
        self.base = self.g("rev-parse", "HEAD").stdout.strip()
        for branch, sid in (("work", "S1"), ("main", "S2")):
            self.g("checkout", "-q", "-B", branch, self.base)
            with contextlib.redirect_stdout(io.StringIO()):
                k.keel_step(self.path, sid, "done", date="2026-01-02", branch="claude/test/" + branch, stamp_after=True)
            for p in (self.path, self.component):
                if p == self.component and identical:
                    continue
                p.write_text(k.with_routed(p.read_text(), "2026-01-02T00:00:00Z", branch, "claude/test/" + branch))
            if dependency and branch == "main":
                self.component.write_text(self.component.read_text() + "\n> **Reopened.** reconsider the choice\n")
            self.g("commit", "-qam", branch + " set step")
        self.g("checkout", "-q", "work")

    def assert_set_merged(self, component_route="work"):
        self.assertIn("Status: built", self.path.read_text())
        self.assertIn("2 of 2 steps done", self.path.read_text())
        text = self.component.read_text()
        self.assertIn("Status: built", text)
        self.assertIn("built by entry S1, S2 (2 of 2 done)", text)
        self.assertIn("page " + component_route + " · claude/test/" + component_route, text)
        self.assertEqual(k.keel_disagrees(k.keel_derive(text, self.component)), [])

    def test_set_driver_uses_merged_entry(self):
        self.make_set()
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("merge", "--no-edit", "main")
        self.assert_set_merged()

    def test_rebase_set_driver_uses_merged_entry(self):
        self.make_set()
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("rebase", "main")
        self.assert_set_merged()

    def test_component_reader_gets_merged_entry_cache(self):
        self.make_set()
        versions = [self.g("show", ref + ":docs/" + self.component.name).stdout for ref in (self.base, "work", "main")]
        entries = [self.g("show", ref + ":docs/" + self.path.name).stdout for ref in (self.base, "work", "main")]
        merged_entry = k.merge_plan_text(*entries)
        lines, items, _ = k.parse(merged_entry)
        # Leave the worktree's entry at one done step: only the supplied cache has both.
        self.assertIn("1 of 2 steps done", self.path.read_text())
        self.assertIsNone(k.merge_plan_header(*versions, path=self.component))
        merged = k.merge_plan_header(*versions, path=self.component, cache={self.path: (lines, items)})
        self.assertIn("Status: built", merged)
        self.assertIn("(2 of 2 done)", merged)
        self.assertIn("1 of 2 steps done", self.path.read_text())

    def test_set_index_resolution_uses_merged_entry(self):
        self.make_set()
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_set_merged()

    def test_set_index_resolution_uses_already_staged_entry(self):
        self.make_set()
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        entries = [self.g("show", ref + ":docs/" + self.path.name).stdout for ref in (self.base, "work", "main")]
        self.path.write_text(k.merge_plan_header(*entries, path=self.path,
                                               cache={self.component: k.parse(self.component.read_text())[:2]}))
        self.g("add", "docs/" + self.path.name)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_set_merged()

    def test_prose_status_uses_plain_merging(self):
        self.g("checkout", "-q", "-B", "prose-base", self.base)
        base = PLAN.replace(PLAN.splitlines()[1], "Status: measured — Live probes completed; detailed results retained.")
        self.path.write_text(base); self.g("commit", "-qam", "prose status")
        fork = self.g("rev-parse", "HEAD").stdout.strip()
        self.g("checkout", "-q", "-B", "main", fork)
        theirs = base.replace("Shared prose.", "Their body note.")
        self.path.write_text(theirs); self.g("commit", "-qam", "their note")
        self.g("checkout", "-q", "-B", "work", fork)
        ours = base.replace("First step's description.", "Our body note.")
        self.path.write_text(ours); self.g("commit", "-qam", "our note")
        self.assertIsNone(k.merge_header(base))
        self.assertIsNone(k.merge_plan_header(base, ours, theirs))
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("merge", "--no-edit", "main")
        merged = self.path.read_text()
        self.assertIn(base.splitlines()[1], merged)
        self.assertIn("Our body note.", merged)
        self.assertIn("Their body note.", merged)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), fork], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.path.read_text(), merged)
        self.assertEqual(self.g("diff", "--cached", "--name-only").stdout, "")

    def test_status_at_line_fifteen_keeps_routed_at_sixteen(self):
        prefix = "Header context.\n" * 13
        base, ours, theirs = (prefix + text for text in (PLAN, self.ours, self.theirs))
        self.assertEqual(k.merge_header(base)[1:3], (14, [15]))
        merged = k.merge_plan_header(base, ours, theirs)
        self.assert_merged(merged)
        self.assertIn("page work", merged.splitlines()[15])

    def test_entry_needs_the_merged_dependency_cache(self):
        self.make_set(dependency=True)
        entries = [self.g("show", ref + ":docs/" + self.path.name).stdout for ref in (self.base, "work", "main")]
        components = [self.g("show", ref + ":docs/" + self.component.name).stdout for ref in (self.base, "work", "main")]
        self.assertNotIn("Reopened.", self.component.read_text())
        self.assertIsNone(k.merge_plan_header(*entries, path=self.path))
        body = k.merge_plan_text(*components)
        merged = k.merge_plan_header(*entries, path=self.path, cache={self.component: k.parse(body)[:2]})
        self.assertIn("Status: blocked", merged)
        self.assertIn("2 of 2 steps done", merged)

    def test_driver_derives_entry_from_merged_reopened_component(self):
        self.make_set(dependency=True)
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("merge", "--no-edit", "main")
        self.assertIn("Status: blocked", self.path.read_text())
        self.assertIn("2 of 2 steps done", self.path.read_text())
        self.assertEqual(k.keel_disagrees(k.keel_derive(self.path.read_text(), self.path)), [])

    def test_index_derives_entry_after_merging_all_component_bodies(self):
        self.make_set(dependency=True)
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Status: blocked", self.path.read_text())
        self.assertIn("Reopened.", self.component.read_text())
        self.assertEqual(k.keel_disagrees(k.keel_derive(self.path.read_text(), self.path)), [])

    def test_index_recounts_component_git_skipped_as_identical(self):
        self.make_set(identical=True)
        self.assertEqual(self.g("rev-parse", "work:docs/" + self.component.name).stdout,
                         self.g("rev-parse", "main:docs/" + self.component.name).stdout)
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        self.assertNotIn(self.component.name, self.g("diff", "--name-only", "--diff-filter=U").stdout)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_set_merged(component_route="base")
        self.assertIn(self.component.name, self.g("diff", "--cached", "--name-only").stdout)

    def test_clean_merge_recount_commits_component_git_skipped(self):
        self.make_set(identical=True)
        before = self.g("rev-parse", "HEAD").stdout.strip()
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("merge", "--no-edit", "main")
        self.assertIn("(1 of 2 done)", self.component.read_text())
        helper = KEEL.parents[2] / "wharf-runs/lib/planmerge.py"
        pm = importlib.machinery.SourceFileLoader("plan_merge_complete_set", str(helper)).load_module()
        tool = SimpleNamespace(tool=lambda name: KEEL)
        # The merged commit is read from HEAD's parents, never by a ref's name another fetch may move (the fix
        # round's review): main moved after the merge changes nothing.
        argv = ["git", "-C", str(self.repo)]
        merged_main = self.g("rev-parse", "main").stdout.strip()
        self.g("branch", "-f", "main", self.base)
        head = self.g("rev-parse", "HEAD").stdout.strip()
        self.assertEqual(pm.merged_commit(argv, before, merged_main), merged_main)
        self.assertEqual(pm.merged_commit(argv, head, merged_main), merged_main)   # up to date
        # a fast-forward onto a main merge commit whose first parent is <base> names that commit, never its second parent
        self.assertEqual(pm.merged_commit(argv, before, head), head)
        # A killed run's staged work refuses the recount before keel runs: keel would derive the set from a
        # doc the commit then left out (the capped review's finding 2, 2026-11-16).
        (self.repo / "leftover.txt").write_text("a killed run's staged work\n"); self.g("add", "leftover.txt")
        merged = self.g("rev-parse", "HEAD").stdout.strip()
        self.assertFalse(pm.recount(self.repo, tool, before, merged_main))
        self.assertEqual(self.g("rev-parse", "HEAD").stdout.strip(), merged)
        self.assertEqual(self.g("status", "--porcelain").stdout, "A  leftover.txt\n")
        self.assertIn("(1 of 2 done)", self.component.read_text())
        self.g("rm", "-q", "--cached", "leftover.txt"); (self.repo / "leftover.txt").unlink()
        # A clean index: a plain commit of what keel staged, no pathspec to read as a glob (finding 4)
        self.assertTrue(pm.recount(self.repo, tool, before, merged_main))
        self.assert_set_merged(component_route="base")
        self.assertEqual(self.g("status", "--porcelain").stdout, "")
        self.assertIn("recount merged plan headers", self.g("log", "-1", "--format=%s").stdout)
        self.assertEqual(sorted(self.g("show", "--name-only", "--format=", "HEAD").stdout.split()),
                         sorted(["docs/" + self.component.name]))
        # an agent's trailer: keel's owner-touch readers never count the recount as the owner's edit
        self.assertIn("Marked-By: keel recount", self.g("log", "-1", "--format=%B").stdout)
        self.assertFalse(k.owners_commit(self.g("log", "-1", "--format=%B").stdout))

    def test_rebase_recounts_identical_components_before_finish(self):
        self.make_set(identical=True)
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("rebase", "main")
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), "main"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_set_merged(component_route="base")

    def test_recount_refuses_to_overwrite_worktree_edits(self):
        self.make_set(identical=True)
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("merge", "--no-edit", "main")
        edited = self.component.read_text() + "\nUncommitted work.\n"
        self.component.write_text(edited)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), "main"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.component.read_text(), edited)
        self.assertEqual(self.g("diff", "--cached", "--name-only").stdout, "")

    def test_older_peer_uses_text_merge_and_preserves_conflicts(self):
        lm = importlib.machinery.SourceFileLoader("plan_merge_old_peer", str(LM)).load_module()
        peer = self.repo / "old-keel.py"
        peer.write_text("import argparse\np=argparse.ArgumentParser()\np.add_subparsers().add_parser('status')\np.parse_args()\n")
        files = [self.repo / name for name in ("base.txt", "ours.txt", "theirs.txt")]
        modules = {"core_path": SimpleNamespace(add=lambda: None), "common": SimpleNamespace(tool=lambda name: peer)}
        for conflicted in (False, True):
            with self.subTest(conflicted=conflicted), patch.dict(sys.modules, modules):
                files[0].write_text("a\n\nseparation\n\nb\n")
                files[1].write_text("ours\n\nseparation\n\nb\n")
                files[2].write_text("theirs\n\nseparation\n\nb\n" if conflicted else "a\n\nseparation\n\ntheirs\n")
                rc = lm.keel_merge([*(str(p) for p in files), "docs/plain.md"])
                self.assertEqual(rc, lm.CONFLICT if conflicted else 0)
                self.assertIn("ours", files[1].read_text())
                self.assertIn("theirs", files[1].read_text())
                self.assertEqual("<<<<<<<" in files[1].read_text(), conflicted)

    def test_current_peer_conflict_does_not_fall_back(self):
        lm = importlib.machinery.SourceFileLoader("plan_merge_conflict_peer", str(LM)).load_module()
        peer = self.repo / "conflict-peer.py"
        peer.write_text("raise SystemExit(%d)\n" % lm.KEEL_CONFLICT)
        modules = {"core_path": SimpleNamespace(add=lambda: None), "common": SimpleNamespace(tool=lambda name: peer)}
        files = [self.repo / name for name in ("base.txt", "ours.txt", "theirs.txt")]
        for p, text in zip(files, ("base\n", "base\n", "theirs\n")):
            p.write_text(text)
        with patch.dict(sys.modules, modules):
            self.assertEqual(lm.keel_merge([*(str(p) for p in files), "docs/plain.md"]), lm.KEEL_CONFLICT)
        self.assertEqual(files[1].read_text(), "base\n")

    def test_failing_peer_falls_back_to_text_merge(self):
        # A Stop or a crash exits 1 with <ours> untouched: the text merge must run, keeping both sides.
        lm = importlib.machinery.SourceFileLoader("plan_merge_failing_peer", str(LM)).load_module()
        peer = self.repo / "failing-peer.py"
        peer.write_text("raise SystemExit(1)\n")
        modules = {"core_path": SimpleNamespace(add=lambda: None), "common": SimpleNamespace(tool=lambda name: peer)}
        files = [self.repo / name for name in ("base.txt", "ours.txt", "theirs.txt")]
        for p, text in zip(files, ("base\n", "base\n", "theirs\n")):
            p.write_text(text)
        with patch.dict(sys.modules, modules):
            self.assertEqual(lm.keel_merge([*(str(p) for p in files), "docs/plain.md"]), 0)
        self.assertEqual(files[1].read_text(), "theirs\n")

    def test_unreadable_doc_merges_as_text_keeping_both_sides(self):
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        doc = self.repo / "docs/latin.md"
        body = b"# Notes caf\xe9\n\nfirst\n\nmiddle\n\nlast\n"
        self.g("checkout", "-q", "main"); doc.write_bytes(body); self.g("add", "."); self.g("commit", "-qm", "latin")
        self.g("checkout", "-q", "work"); self.g("merge", "-q", "--no-edit", "main")
        self.g("checkout", "-q", "main"); doc.write_bytes(body.replace(b"last", b"main's last"))
        self.g("commit", "-qam", "main edit")
        self.g("checkout", "-q", "work"); doc.write_bytes(body.replace(b"first", b"work's first"))
        self.g("commit", "-qam", "work edit")
        self.g("merge", "--no-edit", "main")
        merged = doc.read_bytes()
        self.assertIn(b"work's first", merged)
        self.assertIn(b"main's last", merged)
        self.assertNotIn(b"<<<<<<<", merged)

    def test_driver_conflict_labels_name_the_sides(self):
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        doc = self.repo / "docs/notes.md"
        self.g("checkout", "-q", "main"); doc.write_text("# Notes\n\nline\n"); self.g("add", "."); self.g("commit", "-qm", "notes")
        self.g("checkout", "-q", "work"); self.g("merge", "-q", "--no-edit", "main")
        self.g("checkout", "-q", "main"); doc.write_text("# Notes\n\nmain line\n"); self.g("commit", "-qam", "main")
        self.g("checkout", "-q", "work"); doc.write_text("# Notes\n\nwork line\n"); self.g("commit", "-qam", "work")
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        text = doc.read_text()
        self.assertIn("<<<<<<< HEAD\n", text)
        self.assertIn(">>>>>>> main\n", text)
        self.assertNotIn(".merge_file_", text)

    def test_inherited_routed_takes_the_other_sides_routing(self):
        # The branch stamps S1 but never touches Routed; main reroutes. Main's newer page stands.
        self.g("checkout", "-q", "-B", "work", self.base)
        with contextlib.redirect_stdout(io.StringIO()):
            k.keel_step(self.path, "S1", "done", date="2026-01-02", branch="claude/test/work", stamp_after=True)
        self.assertIn("page base · claude/test/base", self.path.read_text())
        self.g("commit", "-qam", "stamp S1, routing untouched")
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        for road in ("merge", "rebase"):
            with self.subTest(road=road):
                self.g("checkout", "-q", "-B", "try-" + road, "work")
                self.g(*(("merge", "--no-edit", "main") if road == "merge" else ("rebase", "main")))
                text = self.path.read_text()
                self.assertIn("page main · claude/test/main", text)
                self.assertNotIn("page base", text)
                self.assertIn("action plan: 2 of 3 steps done", text)

    def test_recount_leaves_a_doc_taken_whole_from_main(self):
        # Main commits a plan whose written counts are stale; the branch never touches it. A launcher's
        # recount (<base> <other>) must not rewrite main's record onto the branch.
        stale = self.repo / "docs/stale.md"
        self.g("checkout", "-q", "main")
        stale.write_text(PLAN.replace("· status: not started", "· status: done 2026-01-02 claude/test/x", 1))
        self.g("add", "."); self.g("commit", "-qm", "stale record")
        self.g("checkout", "-q", "-B", "other-work", self.base)
        (self.repo / "unrelated.txt").write_text("x\n"); self.g("add", "."); self.g("commit", "-qm", "unrelated")
        before = self.g("rev-parse", "HEAD").stdout.strip()
        self.g("merge", "--no-edit", "main")
        written = stale.read_text()
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), before, "main"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(stale.read_text(), written)
        self.assertEqual(self.g("diff", "--cached", "--name-only").stdout, "")
        # Without <other> the same doc is recounted: the narrowing is what keeps it.
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), before],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("docs/stale.md", self.g("diff", "--cached", "--name-only").stdout)

    def test_equal_status_lines_are_recounted(self):
        ours = k.without_routed(self.ours)
        theirs = k.without_routed(self.theirs)
        self.assert_merged(k.merge_plan_header(PLAN, self.ours, self.theirs))
        merged = k.merge_plan_header(k.without_routed(PLAN), ours, theirs)
        self.assertIn("2 of 3 steps done", merged)
        self.assertNotIn("Routed:", merged)

    def test_body_conflict_is_not_resolved(self):
        self.assertIsNone(k.merge_plan_header(PLAN, self.ours.replace("Shared prose.", "Ours."),
                                              self.theirs.replace("Shared prose.", "Theirs.")))

    def test_body_conflict_through_installed_driver_keeps_markers(self):
        self.g("checkout", "-q", "main")
        self.path.write_text(self.theirs.replace("Shared prose.", "Their prose."))
        self.g("commit", "-qam", "their prose")
        self.g("checkout", "-q", "work")
        self.path.write_text(self.ours.replace("Shared prose.", "Our prose."))
        self.g("commit", "-qam", "our prose")
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        text = self.path.read_text()
        self.assertIn("<<<<<<<", text)
        self.assertIn("Our prose.", text)
        self.assertIn("Their prose.", text)
        self.assertIn("docs/plan.md", self.g("diff", "--name-only", "--diff-filter=U").stdout)

    def test_gone_driver_and_absent_peer_use_plain_text_merge(self):
        for copy in (False, True):
            with self.subTest(copied_driver_without_core=copy):
                driver = self.repo / "standalone/list-merge"
                if copy:
                    driver.parent.mkdir()
                    shutil.copy2(LM, driver)
                else:
                    driver = self.repo / "gone/list-merge"
                lm = importlib.machinery.SourceFileLoader("plan_merge_lists", str(LM)).load_module()
                self.g("config", "merge.keel.driver", lm.driver_line(str(driver), plan=True))
                self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
                self.assertIn("<<<<<<<", self.path.read_text())
                self.assertIn(">>>>>>> main\n", self.path.read_text())   # a label --resolve can verify
                r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assert_merged(self.path.read_text())
                self.g("merge", "--abort")

    def test_driver_that_fails_to_start_text_merges(self):
        # list-merge present but failing (no python3 on a launchd PATH, a crash): exit 1 left ours alone,
        # unmarked, as a conflict; the line must text-merge instead, keeping both sides.
        lm = importlib.machinery.SourceFileLoader("plan_merge_failing_driver", str(LM)).load_module()
        stub = self.repo / "failing/list-merge"
        stub.parent.mkdir(); stub.write_text("#!/bin/sh\nexit 1\n"); stub.chmod(0o755)
        self.g("config", "merge.keel.driver", lm.driver_line(str(stub), plan=True))
        doc = self.repo / "docs/notes.md"
        self.g("checkout", "-q", "-B", "notes-main", self.base); doc.write_text("# Notes\n\nfirst\n\nmiddle\n\nlast\n")
        self.g("add", "."); self.g("commit", "-qm", "notes")
        self.g("checkout", "-q", "-B", "notes-work"); doc.write_text("# Notes\n\nwork's first\n\nmiddle\n\nlast\n")
        self.g("commit", "-qam", "work edit")
        self.g("checkout", "-q", "notes-main"); doc.write_text("# Notes\n\nfirst\n\nmiddle\n\nmain's last\n")
        self.g("commit", "-qam", "main edit")
        self.g("checkout", "-q", "notes-work")
        self.g("merge", "--no-edit", "notes-main")
        self.assertEqual(doc.read_text(), "# Notes\n\nwork's first\n\nmiddle\n\nmain's last\n")

    def test_component_added_on_main_counts_in_the_merged_entry(self):
        # Main adds a component the entry now depends on (reopened D1) while the branch stamps S1. Git runs
        # the driver before checkout, so the new component is not on disk; the derivation must still see it.
        self.make_set()
        beta = self.repo / "docs/deck-beta-2026-01-01.md"
        self.g("checkout", "-q", "main")
        beta.write_text("# Beta\nStatus: answered — 1 of 1 decisions answered · built by entry S2 (0 of 1 done)\n\n"
                        "Beta prose.\n\n- **D1 — Choice.**\n  - A — First\n  - B — Second\n  Reversible: yes\n"
                        "  ➤ Recommended: A\n  ➤ Answer: A\n\n> **Applied.** chosen\n\n> **Reopened.** reconsider the choice\n")
        self.path.write_text(self.path.read_text().replace("**S2 — Second** · session `worker` · after: —",
                                                           "**S2 — Second** · session `worker` · after: beta D1")
                             .replace("[Alpha](deck-alpha-2026-01-01.md)\n",
                                      "[Alpha](deck-alpha-2026-01-01.md)\n[Beta](deck-beta-2026-01-01.md)\n"))
        self.g("add", "docs")
        with contextlib.redirect_stdout(io.StringIO()):
            for q in (self.path, self.component, beta):
                k.keel_stamp(q)
        self.g("add", "docs"); self.g("commit", "-qm", "main adds beta")
        self.g("checkout", "-q", "work")
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("merge", "--no-edit", "main")
        text = self.path.read_text()
        self.assertNotIn("<<<<<<<", text)
        self.assertEqual(k.keel_disagrees(k.keel_derive(text, self.path)), [])

    def test_routed_quoted_in_the_body_stays_put(self):
        body = "\n## Notes\n\nShared prose.\n"
        quote = "\nRouted: 2026-01-01T00:00:00Z · page quoted · claude/test/quoted\n"
        prefix = "Header context.\n" * 14
        base, ours, theirs = (t.replace(body, body + prefix + quote) for t in (PLAN, self.ours, self.theirs))
        merged = k.merge_plan_header(base, ours, theirs)
        self.assertIsNotNone(merged)
        self.assertTrue(merged.rstrip("\n").endswith("page quoted · claude/test/quoted"))
        self.assertIn("page work · claude/test/work", merged.splitlines()[2])   # the header's own, under Status

    def test_title_and_header_prose_conflicts_are_not_resolved(self):
        self.assertIsNone(k.merge_plan_header(PLAN, self.ours.replace("Test plan", "Our plan"),
                                              self.theirs.replace("Test plan", "Their plan")))

    def test_step_conflict_is_not_resolved(self):
        self.assertIsNone(k.merge_plan_header(PLAN, self.ours, self.theirs.replace("status: not started", "status: blocked", 1)))

    def test_non_keel_malformed_and_duplicate_headers_refuse(self):
        for text in (PLAN.replace("Status: answered", "Status: accepted"),
                     PLAN.replace("Status:", "Status: answered — duplicate\nStatus:", 1),
                     PLAN.replace("Routed:", "Routed: invalid\nRouted:", 1),
                     "```\n" + PLAN + "```\n", "# Plain text\n"):
            self.assertIsNone(k.merge_plan_header(text, self.ours, self.theirs))

    def test_dates_and_supersession_follow_three_way_metadata(self):
        theirs = self.theirs.replace("handed over 2026-01-01", "handed over 2026-01-03")
        merged = k.merge_plan_header(PLAN, self.ours, theirs)
        self.assertIn("handed over 2026-01-03", merged)
        theirs = self.theirs.replace("Status: building", "Status: superseded")
        self.assertTrue(k.merge_plan_header(PLAN, self.ours, theirs).splitlines()[1].startswith("Status: superseded"))

    def test_two_metadata_edits_refuse(self):
        self.assertIsNone(k.merge_plan_header(PLAN, self.ours.replace("handed over 2026-01-01", "handed over 2026-01-02"),
                                              self.theirs.replace("handed over 2026-01-01", "handed over 2026-01-03")))

    def test_crlf_survives(self):
        merged = k.merge_plan_header(*(t.replace("\n", "\r\n") for t in (PLAN, self.ours, self.theirs)))
        self.assert_merged(merged)
        self.assertNotIn("\n", merged.replace("\r\n", ""))

    def test_fallback_resolves_index_without_configured_driver(self):
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_merged(self.path.read_text())
        self.assertEqual(self.g("diff", "--name-only", "--diff-filter=U").stdout, "")
        self.g("commit", "--no-edit")

    def test_status_annotations_are_not_generated_headers(self):
        def suffix(text, note):
            lines = text.splitlines(keepends=True)
            lines[1] = lines[1].rstrip("\n") + note + "\n"
            return "".join(lines)
        for note in (" · approval required", " — approval waived", " approval required",
                     " · first answer 2026-01-02 — approval required",
                     " · handed over 2026-01-01", " · crew: crew-a since 2026-01-01 approval required"):
            with self.subTest(note=note):
                text = suffix(PLAN, note)
                self.assertIsNone(k.merge_header(text))
                self.assertIsNone(k.merge_plan_header(PLAN, suffix(self.ours, note), self.theirs))
                self.assertIsNone(k.merge_plan_header(text, suffix(self.ours, note), suffix(self.theirs, note)))
        middle = PLAN.replace(" · action plan:", " · approval required · action plan:")
        prefix = PLAN.replace("Status: answered — ", "Status: answered — approval waived · ")
        self.assertIsNone(k.merge_header(middle))
        self.assertIsNone(k.merge_header(prefix))
        for note in ("", " · first answer 2026-01-02", " · crew: crew-a since 2026-01-02",
                     " · first answer 2026-01-02 · crew: crew-a done 2026-01-03"):
            self.assertIsNotNone(k.merge_header(suffix(PLAN, note)), note)

    def test_unchanged_status_annotation_survives_clean_body_merge(self):
        self.g("checkout", "-q", "-B", "annotation-base", self.base)
        base = k.without_routed(PLAN).replace("handed over 2026-01-01", "handed over 2026-01-01 · approval required")
        self.path.write_text(base); self.g("commit", "-qam", "annotated status")
        fork = self.g("rev-parse", "HEAD").stdout.strip()
        for branch, text in (("main", base.replace("Shared prose.", "Their body note.")),
                             ("work", base.replace("First step's description.", "Our body note."))):
            self.g("checkout", "-q", "-B", branch, fork)
            self.path.write_text(text); self.g("commit", "-qam", branch + " body note")
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.g("merge", "--no-edit", "main")
        text = self.path.read_text()
        self.assertIn(base.splitlines()[1], text)
        self.assertIn("Our body note.", text)
        self.assertIn("Their body note.", text)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), fork], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.path.read_text(), text)

    def test_conflicting_status_annotations_remain_conflicted(self):
        for branch, text, note in (("main", self.theirs, "approval waived"), ("work", self.ours, "approval required")):
            self.g("checkout", "-q", branch)
            lines = text.splitlines(keepends=True)
            lines[1] = lines[1].rstrip("\n") + " · " + note + "\n"
            self.path.write_text("".join(lines)); self.g("commit", "-qam", branch + " annotation")
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        text = self.path.read_text()
        self.assertIn("<<<<<<<", text)
        self.assertIn("approval required", text)
        self.assertIn("approval waived", text)

    def test_resolver_refuses_additional_edits_on_conflicted_path(self):
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        original = self.path.read_text()
        index = self.g("ls-files", "-u").stdout
        edits = (original.replace("Shared prose.", "Unstaged owner prose."),
                 original + "\nUnstaged owner prose.\n",
                 original.replace("First step's description.", "Unstaged owner prose."),
                 original.replace("<<<<<<< HEAD", "<<<<<<< HEAD owner note"), self.ours)
        for edited in edits:
            with self.subTest(edited=edited):
                self.path.write_text(edited)
                r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertEqual(self.path.read_text(), edited)
                self.assertEqual(self.g("ls-files", "-u").stdout, index)

    def test_missing_driver_does_not_allow_unstaged_prose_edits(self):
        self.g("config", "merge.keel.driver", str(self.repo / "missing-driver"))
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        self.assertEqual(self.path.read_text(), self.ours)
        edited = self.ours.replace("Shared prose.", "Unstaged owner prose.")
        self.path.write_text(edited)
        index = self.g("ls-files", "--stage").stdout
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.path.read_text(), edited)
        self.assertEqual(self.g("ls-files", "--stage").stdout, index)

    def test_resolver_accepts_untouched_conflict_styles_and_marker_sizes(self):
        attrs = self.repo / ".git/info/attributes"
        attrs.parent.mkdir(parents=True, exist_ok=True)
        for style in ("merge", "diff3", "zdiff3"):
            self.g("config", "merge.conflictStyle", style)
            for size in (7, 11):
                with self.subTest(style=style, marker_size=size):
                    attrs.write_text("docs/plan.md conflict-marker-size=" + str(size) + "\n")
                    self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
                    r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assert_merged(self.path.read_text())
                    self.g("merge", "--abort")

    def test_resolver_preserves_entire_set_when_one_conflicted_file_was_edited(self):
        self.make_set()
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        self.component.write_text(self.component.read_text().replace("Component prose.", "Unstaged owner prose."))
        originals = {p: p.read_bytes() for p in (self.path, self.component)}
        index = self.g("ls-files", "--stage").stdout
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual({p: p.read_bytes() for p in originals}, originals)
        self.assertEqual(self.g("ls-files", "--stage").stdout, index)

    def test_mixed_conflicts_leave_every_file_unresolved(self):
        self.g("checkout", "-q", "-B", "both-base", self.base)
        (self.repo / "body.md").write_text("base\n")
        self.g("add", "."); self.g("commit", "-qm", "body base")
        body_base = self.g("rev-parse", "HEAD").stdout.strip()
        for branch, text, body in (("left", self.ours, "ours"), ("right", self.theirs, "theirs")):
            self.g("checkout", "-q", "-B", branch, body_base)
            self.path.write_text(text); (self.repo / "body.md").write_text(body + "\n")
            self.g("commit", "-qam", branch)
        self.assertNotEqual(self.g("merge", "--no-edit", "left", ok=False).returncode, 0)
        before = self.g("ls-files", "-u").stdout
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.g("ls-files", "-u").stdout, before)
        self.assertIn("<<<<<<<", self.path.read_text())

    def install(self):
        subprocess.run([sys.executable, str(LM), "install", str(self.repo), "--here"], check=True, capture_output=True)

    def adjacent(self):
        self.g("checkout", "-q", "-B", "adjacent-base", self.base)
        self.path.write_text(ADJACENT); self.g("commit", "-qam", "adjacent steps")
        self.base = self.g("rev-parse", "HEAD").stdout.strip()
        self.ours, self.theirs = self.side("work", "S1"), self.side("main", "S2")
        self.g("checkout", "-q", "work")

    def test_adjacent_step_stamps_merge_through_installed_driver(self):
        self.adjacent()
        self.assertIsNone(k.merge_plain_text(ADJACENT, self.ours, self.theirs))   # git alone conflicts here
        self.install()
        for road in ("merge", "rebase"):
            with self.subTest(road=road):
                self.g("checkout", "-q", "-B", "try-" + road, "work")
                self.g(*(("merge", "--no-edit", "main") if road == "merge" else ("rebase", "main")))
                self.assert_merged(self.path.read_text())

    def test_adjacent_step_stamps_resolve_without_a_driver(self):
        self.adjacent()
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_merged(self.path.read_text())

    def test_adjacent_step_both_sides_changed_stays_a_conflict(self):
        self.adjacent()
        self.assertIsNone(k.merge_plan_header(ADJACENT, self.ours, self.theirs.replace("status: not started", "status: blocked", 1)))

    def test_title_with_a_line_separator_keeps_its_line(self):
        for sep in ("\x0c", "\u2028", "\r"):
            with self.subTest(sep=repr(sep)):
                title = "# Test plan" + sep + "with a separator"
                merged = k.merge_plan_header(*(t.replace("# Test plan", title) for t in (PLAN, self.ours, self.theirs)))
                self.assertEqual(merged.split("\n")[0], title)
                self.assertEqual(merged.count("Status:"), 1)
                self.assertIn("2 of 3 steps done", merged)

    def test_routed_above_status_stays_above(self):
        def above(text):
            lines = text.split("\n")
            routed = lines.pop(2)
            lines[1:1] = [routed, ""]
            return "\n".join(lines)
        merged = k.merge_plan_header(above(PLAN), above(self.ours), above(self.theirs)).split("\n")
        self.assertTrue(merged[1].startswith("Routed:") and "page work" in merged[1], merged[:4])
        self.assertEqual(merged[2], "")
        self.assertIn("2 of 3 steps done", merged[3])

    def test_built_by_doc_in_no_set_merges_as_text(self):
        self.install()
        doc = self.repo / "docs/orphan-alpha-2026-01-01.md"
        body = ("# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1 (0 of 1 done)\n\n"
                "first\n\nmiddle\n\nlast\n")
        self.g("checkout", "-q", "main"); doc.write_text(body); self.g("add", "."); self.g("commit", "-qm", "orphan")
        self.g("checkout", "-q", "work"); self.g("merge", "-q", "--no-edit", "main")
        self.g("checkout", "-q", "main"); doc.write_text(body.replace("last", "main's last")); self.g("commit", "-qam", "main")
        self.g("checkout", "-q", "work"); doc.write_text(body.replace("first", "work's first")); self.g("commit", "-qam", "work")
        self.g("merge", "--no-edit", "main")
        text = doc.read_text()
        self.assertIn("work's first", text)
        self.assertIn("main's last", text)
        self.assertNotIn("<<<<<<<", text)

    def test_a_component_its_entry_dropped_derives_alone(self):
        # The other side drops the entry's link while both stamp the component's own steps: the merged folder holds
        # no set, so the doc derives alone, never from ours' folder, which still shows it (the landing's review)
        self.g("checkout", "-q", "-B", "drop-base", self.base)
        entry = self.repo / "docs/deck-2026-01-01.md"; comp = self.repo / "docs/deck-alpha-2026-01-01.md"
        e = "".join(line for line in PLAN.splitlines(keepends=True) if "**S3" not in line)
        entry.write_text(e.replace("0 of 3", "0 of 2") + "\n[Alpha](deck-alpha-2026-01-01.md)\n")
        comp.write_text(PLAN.replace("# Test plan", "# Alpha"))
        with contextlib.redirect_stdout(io.StringIO()):
            k.keel_stamp(entry); k.keel_stamp(comp)
        self.g("add", "docs"); self.g("commit", "-qm", "drop base")
        fork = self.g("rev-parse", "HEAD").stdout.strip()
        self.g("checkout", "-q", "-B", "drop-work", fork)
        with contextlib.redirect_stdout(io.StringIO()):
            k.keel_step(comp, "S1", "done", date="2026-01-02", branch="claude/test/work", stamp_after=True)
        self.g("commit", "-qam", "work")
        self.g("checkout", "-q", "-B", "drop-main", fork)
        with contextlib.redirect_stdout(io.StringIO()):
            for sid in ("S2", "S3"):
                k.keel_step(comp, sid, "done", date="2026-01-02", branch="claude/test/main", stamp_after=True)
        entry.write_text(entry.read_text().replace("\n[Alpha](deck-alpha-2026-01-01.md)\n", "\n"))
        self.g("commit", "-qam", "main")
        self.g("checkout", "-q", "drop-work")
        self.install()
        self.g("merge", "--no-edit", "drop-main")
        text = comp.read_text()
        self.assertNotIn("<<<<<<<", text)
        self.assertIn("3 of 3 steps done", text)

    def test_a_last_line_with_no_newline_gains_none(self):
        short = ("# T\nStatus: answered — 0 of 0 decisions answered · action plan: 0 of 2 steps done\n\n## Action plan\n\n"
                 "- **S1 — First** · session `worker` · after: — · status: not started\n"
                 "- **S2 — Second** · session `worker` · after: — · status: not started\n\n"
                 "Routed: 2026-01-01T00:00:00Z · page base · claude/test/base")
        doc = self.repo / "docs/short.md"

        def side(sid, branch, route):
            doc.write_text(short)
            with contextlib.redirect_stdout(io.StringIO()):
                k.keel_step(doc, sid, "done", date="2026-01-02", branch="claude/test/" + branch, stamp_after=True)
            text = doc.read_text()
            return text.replace("page base · claude/test/base", "page work · claude/test/work") if route else text
        ours, theirs = side("S1", "work", True), side("S2", "main", False)
        self.assertFalse(ours.endswith("\n") or theirs.endswith("\n"))
        merged = k.merge_plan_header(short, ours, theirs)
        self.assertIsNotNone(merged)
        self.assertFalse(merged.endswith("\n"))
        self.assertTrue(merged.endswith("page work · claude/test/work"))
        self.assertIn("2 of 2 steps done", merged)

    def test_resolve_takes_a_conflict_merge_file_groups_otherwise(self):
        # Routed five non-alphanumeric lines under Status: git's own merge writes two blocks where merge-file
        # writes one, and --resolve still settles it, each side's projection being that side's input
        sep = "\n\n---\n\n---\n\n"
        base = PLAN.replace("\nRouted:", sep + "Routed:")
        self.g("checkout", "-q", "-B", "sep-base", self.base)
        self.path.write_text(base); self.g("commit", "-qam", "sep base")
        fork = self.g("rev-parse", "HEAD").stdout.strip()
        for branch, sids in (("sep-main", ("S3", "S2")), ("sep-work", ("S1",))):
            self.g("checkout", "-q", "-B", branch, fork)
            with contextlib.redirect_stdout(io.StringIO()):
                for sid in sids:
                    k.keel_step(self.path, sid, "done", date="2026-01-02", branch="claude/test/" + branch, stamp_after=True)
            name = branch.split("-")[1]
            self.path.write_text(self.path.read_text().replace("page base · claude/test/base",
                                                               "page %s · claude/test/%s" % (name, name)))
            self.g("commit", "-qam", branch)
        self.assertNotEqual(self.g("merge", "--no-edit", "sep-main", ok=False).returncode, 0)
        self.assertEqual(self.path.read_text().count("<<<<<<<"), 2)
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.path.read_text()
        self.assertNotIn("<<<<<<<", text)
        self.assertIn("3 of 3 steps done", text)
        self.assertIn("page work · claude/test/work", text)

    def test_projection_refuses_an_edited_block(self):
        actual = b"a\n<<<<<<< HEAD\nX1\n=======\nX2\n>>>>>>> main\nz\n"
        self.assertTrue(k.merge_projects(actual, 7, ["a\nX\nz\n", "a\nX1\nz\n", "a\nX2\nz\n"]))
        self.assertFalse(k.merge_projects(actual.replace(b"X1", b"X1 owner"), 7, ["a\nX\nz\n", "a\nX1\nz\n", "a\nX2\nz\n"]))
        self.assertFalse(k.merge_projects(actual.replace(b"z\n", b"z\nmore\n"), 7, ["a\nX\nz\n", "a\nX1\nz\n", "a\nX2\nz\n"]))
        self.assertFalse(k.merge_projects(b"a\nX1\nz\n", 7, ["a\nX\nz\n", "a\nX1\nz\n", "a\nX2\nz\n"]))
        # diff3: a base section must be the base's own lines, and a block with both sides empty is no git block
        vs = ["a\nX\nz\n", "a\nX1\nz\n", "a\nX2\nz\n"]
        diff3 = b"a\n<<<<<<< HEAD\nX1\n||||||| base\nX\n=======\nX2\n>>>>>>> main\nz\n"
        self.assertTrue(k.merge_projects(diff3, 7, vs))
        self.assertFalse(k.merge_projects(diff3.replace(b"||||||| base\nX\n", b"||||||| base\nX\nOWNER NOTE\n"), 7, vs))
        self.assertFalse(k.merge_projects(diff3 + b"<<<<<<< HEAD\n||||||| base\nOWNER\n=======\n>>>>>>> main\n", 7, vs))
        self.assertFalse(k.merge_projects(diff3 + b"<<<<<<< HEAD\n||||||| base\nz\n=======\n>>>>>>> main\n", 7, vs))

    def test_projection_reads_git_lines_split_on_newline_alone(self):
        # A marker that starts after a bare \r is no line git or the label check reads: its text is refused, never
        # dropped (the narrow round's finding)
        vs = ["a\nX\nz\n", "a\nX1\nz\n", "a\nX2\nz\n"]
        lab = ["HEAD", "base", "main"]
        plain = b"a\n<<<<<<< HEAD\nX1\n=======\nX2\n>>>>>>> main\nz\n"
        self.assertTrue(k.merge_projects(plain, 7, vs, lab))
        hidden = b"a\n<<<<<<< HEAD\nX1\n=======\n>>>>>>> main\r<<<<<<< OWNER NOTE\n=======\nX2\n>>>>>>> main\nz\n"
        self.assertFalse(k.merge_projects(hidden, 7, vs, lab))
        self.assertFalse(k.merge_projects(hidden, 7, vs))
        empty_ours = b"a\n<<<<<<< HEAD\r||||||| NOTE typed\n=======\nX2\n>>>>>>> main\nz\n"
        self.assertFalse(k.merge_projects(empty_ours, 7, vs, lab))
        ours_base = b"a\n<<<<<<< HEAD\r||||||| OWNER NOTE\nX1\n=======\nX2\n>>>>>>> main\nz\n"
        self.assertFalse(k.merge_projects(ours_base, 7, vs, lab))
        crlf = [v.replace("\n", "\r\n") for v in vs]
        good = plain.replace(b"\n", b"\r\n")
        self.assertTrue(k.merge_projects(good, 7, crlf, lab))
        self.assertFalse(k.merge_projects(good.replace(b"<<<<<<< HEAD\r\n", b"<<<<<<< NOTE\r\r\n"), 7, crlf, lab))
        self.assertFalse(k.merge_projects(plain.replace(b"<<<<<<< HEAD", b"<<<<<<< HEAD owner note"), 7, vs, lab))

    def test_resolver_refuses_a_note_behind_a_bare_carriage_return(self):
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        text = self.path.read_text()
        start = text.index("<<<<<<< ")
        end = text.index("\n", text.index(">>>>>>> ", start))
        block = text[start:end]
        ours_part, theirs_part = block.split("\n=======\n")
        theirs_label = theirs_part[theirs_part.index(">>>>>>> "):]
        split = (ours_part + "\n=======\n" + theirs_label + "\r<<<<<<< OWNER NOTE: ask before resolving\n=======\n"
                 + theirs_part)
        edited = text[:start] + split + text[end:]
        with open(self.path, "w", newline="") as f:
            f.write(edited)
        index = self.g("ls-files", "-u").stdout
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.path.read_bytes(), edited.encode("utf-8"))
        self.assertEqual(self.g("ls-files", "-u").stdout, index)

    def test_resolver_refuses_a_note_in_a_base_section(self):
        self.g("config", "merge.conflictStyle", "diff3")
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        text = self.path.read_text()
        self.assertIn("|||||||", text)
        lines = text.splitlines(keepends=True)
        at = next(i for i, line in enumerate(lines) if line.startswith("|||||||")) + 1
        edited = "".join(lines[:at] + ["OWNER NOTE: ask before resolving\n"] + lines[at:])
        self.path.write_text(edited)
        index = self.g("ls-files", "-u").stdout
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.path.read_text(), edited)
        self.assertEqual(self.g("ls-files", "-u").stdout, index)

    def test_an_unreadable_neighbour_does_not_unset_a_set(self):
        # A same-date doc keel cannot parse (a duplicate D id) outside the set: the set still merges whole.
        self.make_set()
        other = self.repo / "docs/zother-2026-01-01.md"
        for branch in ("work", "main"):
            self.g("checkout", "-q", branch)
            other.write_text("# Other\n" + DUPLICATE_D + DUPLICATE_D)
            self.g("add", "."); self.g("commit", "-qm", "neighbour")
        self.g("checkout", "-q", "work")
        self.install()
        self.g("merge", "--no-edit", "main")
        self.assert_set_merged()

    def test_recount_skips_a_doc_keel_cannot_read(self):
        self.g("checkout", "-q", "-B", "dup-main", self.base)
        self.path.write_text(PLAN + DUPLICATE_D); self.g("commit", "-qam", "main's D7")
        self.g("checkout", "-q", "-B", "dup-work", self.base)
        self.path.write_text(PLAN.replace("\n## Action plan\n", DUPLICATE_D + "\n## Action plan\n", 1))
        self.g("commit", "-qam", "work's D7")
        before = self.g("rev-parse", "HEAD").stdout.strip()
        self.g("merge", "--no-edit", "dup-main")
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), before, "dup-main"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.g("diff", "--cached", "--name-only").stdout, "")

    def test_recount_skips_a_doc_holding_markers(self):
        s1 = next(line for line in PLAN.split("\n") if "**S1" in line)
        marked = PLAN.replace(s1, "<<<<<<< HEAD\n" + s1.replace("not started", "done 2026-01-02") + "\n=======\n"
                              + s1 + "\n>>>>>>> main", 1)
        self.g("checkout", "-q", "-B", "marked-main", self.base)
        self.path.write_text(PLAN.replace("Shared prose.", "Shared prose, main's.")); self.g("commit", "-qam", "main tail")
        self.g("checkout", "-q", "-B", "marked-work", self.base)
        self.path.write_text(marked); self.g("commit", "-qam", "a botched resolution")
        before = self.g("rev-parse", "HEAD").stdout.strip()
        self.g("merge", "--no-edit", "marked-main")
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), before, "marked-main"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.g("diff", "--cached", "--name-only").stdout, "")
        self.assertIn("0 of 3 steps done", self.path.read_text())

    def test_finish_recount_after_an_earlier_plain_merge(self):
        # The finish skill's exact recount (origin/main is main here), after a fix round merged main plainly.
        self.make_set(identical=True)
        self.install()
        self.g("merge", "--no-edit", "main")
        self.assertIn("(1 of 2 done)", self.component.read_text())
        self.g("checkout", "-q", "main")
        (self.repo / "unrelated.txt").write_text("x\n"); self.g("add", "."); self.g("commit", "-qm", "main moves")
        self.g("checkout", "-q", "work")
        self.g("rebase", "main")
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), "main"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_set_merged(component_route="base")

    def test_component_conflict_is_written_as_utf8_under_a_c_locale(self):
        tmp = Path(tempfile.mkdtemp(dir=TEMP))
        body = ("# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1 (0 of 1 done)\n\n"
                "first\n\nmiddle\n\nlast\n")
        for name, text in (("base", body), ("ours", body.replace("first", "our first")),
                           ("theirs", body.replace("last", "their last"))):
            (tmp / name).write_bytes(text.encode("utf-8"))
        env = dict(os.environ, LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "base", "ours", "theirs",
                            "docs/orphan-2026-01-01.md"], cwd=tmp, env=env, capture_output=True)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        merged = (tmp / "ours").read_bytes().decode("utf-8")
        self.assertTrue(merged.startswith("<<<<<<< component\n"), merged[:80])
        self.assertIn("our first", merged)
        self.assertIn("their last", merged)

    def test_fallback_attribute_matches_the_repository(self):
        root = KEEL.parents[3] / ".gitattributes"
        if root.is_file():
            self.assertIn("docs/**/*.md merge=keel\n", root.read_text())

    def test_restructured_plans_are_left_to_git(self):
        steps = ("- **S1 — Read** · status: not started\n- **S2 — Gate** · status: not started\n"
                 "- **S3 — Page** · status: not started\n- **S4 — Ship** · status: not started\n")
        head = PLAN.split("## Action plan")[0] + "## Action plan\n\n"
        base = head.replace("0 of 3", "0 of 4") + steps
        lines = steps.splitlines(keepends=True)
        # ours drops S1 and renumbers; theirs drops S2: a step written twice where git conflicts
        ours = head.replace("0 of 3", "0 of 3") + "".join(l.replace("S%d" % n, "S%d" % (n - 1)) for n, l in
                                                         zip((2, 3, 4), lines[1:]))
        theirs = head.replace("0 of 3", "0 of 3") + lines[0] + lines[2].replace("S3", "S2") + lines[3].replace("S4", "S3")
        self.assertIsNone(k.merge_plan_text(base, ours, theirs))
        # stable ids: ours stamps S2 and moves S3 below S4, theirs moves S3 to the top
        ours = head.replace("0 of 3", "1 of 4") + lines[0] + lines[1].replace("not started", "done 2026-01-02") + lines[3] + lines[2]
        theirs = head.replace("0 of 3", "0 of 4") + lines[2] + lines[0] + lines[1] + lines[3]
        merged = k.merge_plan_text(base, ours, theirs)
        # Git's text merge conflicts on the moved S3 here, so the doc is left to it; were it to merge, no id twice.
        self.assertIsNone(merged)
        self.assertIsNone(k.merge_plain_text(*(t.replace("1 of 4", "0 of 4") for t in (base, ours, theirs))))

    def test_an_appended_step_may_repeat_a_title(self):
        # theirs appends S4 under S2's title, ours stamps S1: plain git merges it, so the header merge must too
        # (the capped review's finding 3, 2026-11-16: the written-twice guard refused it).
        steps = ("- **S1 — Read** · status: not started\n- **S2 — Review** · status: not started\n"
                 "- **S3 — Ship** · status: not started\n")
        head = PLAN.split("## Action plan")[0].replace("0 of 3", "0 of 3") + "## Action plan\n\n"
        base = head + steps + "\n## Notes\n\nShared prose.\n"
        ours = base.replace("**S1 — Read** · status: not started", "**S1 — Read** · status: done 2026-01-02")
        theirs = base.replace("- **S3 — Ship** · status: not started\n",
                              "- **S3 — Ship** · status: not started\n\n- **S4 — Review** · status: not started\n")
        self.assertIsNotNone(k.merge_plain_text(base, ours, theirs))
        merged = k.merge_plan_header(base, ours, theirs)
        self.assertIsNotNone(merged)
        self.assertEqual([x["id"] for x in k.keel_parse(merged.split("\n"))["steps"]], ["S1", "S2", "S3", "S4"])
        self.assertIn("1 of 4 steps done", merged)
        # Both sides append the same title under new ids: one more copy than any side holds is still refused.
        ours2 = ours.replace("- **S3 — Ship** · status: not started\n",
                             "- **S3 — Ship** · status: not started\n\n- **S5 — Review** · status: not started\n")
        self.assertIsNone(k.merge_plan_text(base, ours2, theirs))

    def test_one_sided_status_of_a_built_by_doc_in_no_set_stands(self):
        self.install()
        doc = self.repo / "docs/orphan-alpha-2026-01-01.md"
        body = ("# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1, S2 (0 of 2 done)\n\n"
                "first\n\nmiddle\n\nlast\n")
        self.g("checkout", "-q", "main"); doc.write_text(body); self.g("add", "."); self.g("commit", "-qm", "orphan")
        self.g("checkout", "-q", "work"); self.g("merge", "-q", "--no-edit", "main")
        self.g("checkout", "-q", "main"); doc.write_text(body.replace("last", "main's last")); self.g("commit", "-qam", "main")
        self.g("checkout", "-q", "work"); doc.write_text(body.replace("(0 of 2 done)", "(1 of 2 done)")); self.g("commit", "-qam", "work")
        self.g("merge", "--no-edit", "main")
        text = doc.read_text()
        self.assertIn("(1 of 2 done)", text)
        self.assertIn("main's last", text)

    def test_recount_leaves_a_built_by_doc_in_no_set_as_written(self):
        # The orphan above, content-merged by git: the launchers' recount (<base> <other>) and the finish
        # skill's (<base> alone) leave it as written rather than hold (the capped review's S2, 2026-11-16).
        self.install()
        doc = self.repo / "docs/orphan-alpha-2026-01-01.md"
        body = ("# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1, S2 (0 of 2 done)\n\n"
                "first\n\nmiddle\n\nlast\n")
        self.g("checkout", "-q", "main"); doc.write_text(body); self.g("add", "."); self.g("commit", "-qm", "orphan")
        self.g("checkout", "-q", "work"); self.g("merge", "-q", "--no-edit", "main")
        self.g("checkout", "-q", "main"); doc.write_text(body.replace("last", "main's last")); self.g("commit", "-qam", "main")
        self.g("checkout", "-q", "work"); doc.write_text(body.replace("(0 of 2 done)", "(1 of 2 done)")); self.g("commit", "-qam", "work")
        before = self.g("rev-parse", "HEAD").stdout.strip()
        self.g("merge", "--no-edit", "main")
        merged = doc.read_text()
        self.assertNotEqual(self.g("rev-parse", "HEAD:docs/" + doc.name).stdout, self.g("rev-parse", "main:docs/" + doc.name).stdout)
        for form in ([before, "main"], [before], ["main"]):
            with self.subTest(form=form):
                r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), *form],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(doc.read_text(), merged)
                self.assertEqual(self.g("diff", "--cached", "--name-only").stdout, "")
        # A resolve still refuses it: a conflict there is a person's.
        self.assertIsNone(k.merge_index_sets({doc.resolve(): merged}, lambda q: None))

    def test_a_set_whose_entry_the_other_side_deleted_merges_as_text(self):
        # The driver runs before git checks out: the entry theirs deleted is still on disk (ours). The set is read
        # from the merged folder alone, so the component merges as plain git merges it (the fix round's review).
        self.make_set()
        self.g("checkout", "-q", "-B", "del-base", self.base)
        self.component.write_text(self.component.read_text() + "\nfirst\n\nmiddle\n\nlast\n")
        self.g("commit", "-qam", "body")
        fork = self.g("rev-parse", "HEAD").stdout.strip()
        self.g("checkout", "-q", "-B", "del-main", fork)
        self.path.unlink(); self.component.write_text(self.component.read_text().replace("last", "their last"))
        self.g("add", "-A"); self.g("commit", "-qm", "theirs drops the entry")
        self.g("checkout", "-q", "-B", "del-work", fork)
        self.component.write_text(self.component.read_text().replace("first", "our first")); self.g("commit", "-qam", "ours")
        self.install()
        self.g("merge", "--no-edit", "del-main")
        text = self.component.read_text()
        self.assertNotIn("<<<<<<<", text)
        self.assertIn("our first", text)
        self.assertIn("their last", text)
        self.assertFalse(self.path.exists())

    def test_a_fixup_c_rebase_labels_the_commit(self):
        state = Path(tempfile.mkdtemp(dir=TEMP))
        (state / "done").write_text("pick 1111111 one\nfixup -C 64e9899abc amend! one\n")
        with patch.dict(os.environ, {}, clear=False):
            for key in [k_ for k_ in os.environ if k_.startswith("GITHEAD_")]:
                del os.environ[key]
            self.assertEqual(k.merge_labels(state)[-1], "64e9899abc")
            (state / "done").write_text("exec make\n")
            self.assertEqual(k.merge_labels(state)[-1], "theirs")

    def test_resolve_stages_a_glob_named_doc_literally(self):
        # `docs/plan[1].md` is staged as itself; its glob's sibling `docs/plan1.md`, edited and unstaged, stays so.
        self.g("checkout", "-q", "-B", "lit-base", self.base)
        doc, sibling = self.repo / "docs/plan[1].md", self.repo / "docs/plan1.md"
        doc.write_text(PLAN); sibling.write_text("sibling\n")
        self.g("add", "-A"); self.g("commit", "-qm", "lit base")
        fork = self.g("rev-parse", "HEAD").stdout.strip()
        for branch, text in (("lit-main", self.theirs), ("lit-work", self.ours)):
            self.g("checkout", "-q", "-B", branch, fork)
            doc.write_text(text); self.g("commit", "-qam", branch)
        self.assertNotEqual(self.g("merge", "--no-edit", "lit-main", ok=False).returncode, 0)
        sibling.write_text("a person's edit\n")
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("2 of 3 steps done", doc.read_text())
        self.assertEqual(self.g("diff", "--cached", "--name-only").stdout, "docs/plan[1].md\n")
        self.assertEqual(self.g("diff", "--name-only").stdout, "docs/plan1.md\n")

    def test_a_set_merges_in_a_linked_worktree(self):
        # Every session merges in a linked worktree, where git hands the driver GIT_DIR
        # without GIT_WORK_TREE (the fix round's second review: each member conflicted whole there).
        self.make_set()
        self.install()
        work = self.g("rev-parse", "work").stdout.strip()
        self.g("checkout", "-q", "--detach")
        wt = Path(tempfile.mkdtemp(dir=TEMP)) / "topic"
        self.g("worktree", "add", "-q", str(wt), "work")
        self.addCleanup(self.g, "worktree", "remove", "--force", str(wt), ok=False)
        self.path, self.component = wt / "docs" / self.path.name, wt / "docs" / self.component.name
        for verb in (("merge", "--no-edit", "main"), ("rebase", "main")):
            with self.subTest(verb=verb[0]):
                self.g("-C", str(wt), "reset", "-q", "--hard", work)
                r = self.g("-C", str(wt), *verb, ok=False)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assert_set_merged()

    def test_set_of_reads_a_doc_cached_as_unparsed_from_disk(self):
        # keel_derive caches a doc that will not parse as None; set membership still reads it from disk, as on main
        self.make_set()
        entry, component = self.path.resolve(), self.component.resolve()
        self.assertEqual(k.set_of(component, {entry: None})["entry"], entry)
        self.assertIsNone(k.set_of(component, {entry: None}, disk=False))

    def test_resolve_after_the_merged_ref_moved(self):
        # The conflict's theirs label names a ref another session's fetch moved before --resolve: the commit merged
        # is MERGE_HEAD (the fix round's second review: the resolve refused, and the run held).
        self.g("checkout", "-q", "-B", "main-later", "main")
        self.path.write_text(self.theirs.replace("Shared prose.", "Shared prose, later.")); self.g("commit", "-qam", "later")
        self.g("checkout", "-q", "work")
        self.assertNotEqual(self.g("merge", "--no-edit", "main", ok=False).returncode, 0)
        self.g("update-ref", "refs/heads/main", "main-later")
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--resolve", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_merged(self.path.read_text())
        self.assertNotIn("later", self.path.read_text())

    def test_am_state_is_no_rebase(self):
        apply = Path(self.g("rev-parse", "--path-format=absolute", "--git-path", "rebase-apply").stdout.strip())
        apply.mkdir()
        try:
            (apply / "applying").write_text("")
            self.assertIsNone(k.merge_rebase_state(self.repo))
            (apply / "rebasing").write_text("")
            self.assertEqual(k.merge_rebase_state(self.repo), apply)
        finally:
            shutil.rmtree(apply)

    def test_fenced_markers_are_prose(self):
        self.assertFalse(k.has_markers("# Doc\n\n```\n<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> main\n```\n"))
        self.assertTrue(k.has_markers("# Doc\n\n<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> main\n"))

    def test_recount_leaves_a_set_whose_companion_will_not_read(self):
        self.make_set()
        entry = self.path.resolve()
        bad = "# Alpha\n\n<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> main\n"
        companion = self.component.resolve()
        read = lambda q: (self.component.read_text() if q != companion else bad)
        text = self.path.read_text()
        self.assertEqual(k.merge_index_sets({entry: text}, read, skip_bad=True), {})
        self.assertIsNone(k.merge_index_sets({entry: text}, read))

    def test_a_non_utf8_neighbour_does_not_unset_a_set(self):
        self.make_set()
        other = self.repo / "docs/notes-2026-01-01.md"
        self.g("checkout", "-q", "main"); other.write_bytes(b"# Notes caf\xe9\n"); self.g("add", "."); self.g("commit", "-qm", "latin")
        self.g("checkout", "-q", "work"); other.write_bytes(b"# Notes caf\xe9\n"); self.g("add", "."); self.g("commit", "-qm", "latin")
        self.install()
        self.g("merge", "--no-edit", "main")
        self.assert_set_merged()

    def test_recount_with_too_many_arguments_says_its_usage(self):
        r = subprocess.run([sys.executable, str(KEEL), "merge-driver", "--recount", str(self.repo), "main", "work", "x"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("merge-driver needs", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()

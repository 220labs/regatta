"""Offline primary-checkout and alarm regression cases (run by health_ff.sh)."""
import contextlib
import importlib.util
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
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import health_ff as ff


def cmd(*args):
    return subprocess.check_output(["git", *map(str, args)], stderr=subprocess.DEVNULL, text=True).strip()


class Checkout(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.up, self.repo = self.root / "up", self.root / "project"
        self.remote = self.root / "origin.git"
        cmd("init", "-q", "--bare", self.remote)
        cmd("init", "-q", "-b", "main", self.up)
        cmd("-C", self.up, "config", "user.name", "Test")
        cmd("-C", self.up, "config", "user.email", "t@t")
        (self.up / "file").write_text("one\n")
        cmd("-C", self.up, "add", "file")
        cmd("-C", self.up, "commit", "-qm", "one")
        cmd("-C", self.up, "remote", "add", "origin", self.remote)
        cmd("-C", self.up, "push", "-q", "origin", "main")
        cmd("clone", "-q", "--branch", "main", self.remote, self.repo)
        cmd("-C", self.repo, "config", "user.name", "Test")
        cmd("-C", self.repo, "config", "user.email", "t@t")
        (self.up / "file").write_text("two\n")
        cmd("-C", self.up, "commit", "-qam", "two")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        self.before = cmd("-C", self.repo, "rev-parse", "HEAD")
        self.now = 100000
        idle = patch.object(ff, "git_idle", return_value=True)
        self.idle = idle.start()
        self.addCleanup(idle.stop)

    def inspect(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return ff.inspect(self.repo, self.now)

    def lock(self, name, age):
        p = self.repo / ".git" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
        os.utime(p, (self.now - age, self.now - age))
        return p

    def unchanged(self):
        self.assertEqual(cmd("-C", self.repo, "rev-parse", "HEAD"), self.before)

    def test_clean_main_moves_without_merge_commit(self):
        self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertEqual(cmd("-C", self.repo, "rev-parse", "HEAD"), cmd("-C", self.up, "rev-parse", "HEAD"))
        self.assertEqual(self.inspect()[2], "current")

    def test_tracked_and_untracked_dirt_left_with_distance(self):
        for name in ("file", "untracked"):
            with self.subTest(name=name):
                p = self.repo / name
                p.write_text("dirt\n")
                self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
                self.unchanged()
                if name == "file":
                    p.write_text("one\n")
                else:
                    p.unlink()

    def worktree_checkout(self, name, tracked=False):
        """A clone one commit behind whose session worktree folder holds an uncommitted draft; tracked: the repo
        tracks another file in `.claude`, so status names the folder itself and not its parent."""
        if tracked and not (self.up / ".claude").exists():
            (self.up / ".claude").mkdir()
            (self.up / ".claude" / "settings.json").write_text("{}\n")
            cmd("-C", self.up, "add", "-A")
            cmd("-C", self.up, "commit", "-qm", "settings")
            cmd("-C", self.up, "push", "-q", "origin", "main")
        repo = self.root / name
        cmd("clone", "-q", "--branch", "main", self.remote, repo)
        leaf = repo / ".claude" / "worktrees" / "x" / "draft"
        leaf.parent.mkdir(parents=True)
        leaf.write_text("work in progress\n")
        (repo / ".git" / "info" / "exclude").write_bytes(b"# caf\xe9\n/local-only")
        return repo, leaf

    def advance(self, text):
        (self.up / "file").write_text(text)
        cmd("-C", self.up, "commit", "-qam", text.strip())
        cmd("-C", self.up, "push", "-q", "origin", "main")

    def on(self, repo, sync):
        """The pass over this clone, with wharf's sync.py loaded or without it."""
        ff._SYNC.clear()
        lent = contextlib.nullcontext() if sync else patch.object(ff.common, "tool", return_value=None)
        with patch.object(self, "repo", repo), lent:
            return self.inspect()

    def test_worktree_folder_allows_fast_forward_and_writes_no_rule(self):
        for tracked in (False, True):
            for sync in (False, True):
                with self.subTest(tracked=tracked, sync=sync):
                    repo, leaf = self.worktree_checkout("moves-%s-%s" % (tracked, sync), tracked)
                    rules = (repo / ".git" / "info" / "exclude").read_bytes()
                    self.advance("moves %s %s\n" % (tracked, sync))
                    self.assertIn("?? .claude/", cmd("-C", repo, "status", "--porcelain"))
                    self.assertEqual(self.on(repo, sync)[:2], (None, 0))
                    self.assertEqual(cmd("-C", repo, "rev-parse", "HEAD"), cmd("-C", self.up, "rev-parse", "HEAD"))
                    self.assertEqual(leaf.read_text(), "work in progress\n")
                    self.assertEqual((repo / ".git" / "info" / "exclude").read_bytes(), rules)
                    self.assertFalse((repo / ".gitignore").exists())

    def test_worktree_folder_keeps_other_dirt_blocking(self):
        for tracked in (False, True):
            repo, leaf = self.worktree_checkout("dirt-%s" % tracked, tracked)
            self.advance("dirt %s\n" % tracked)
            head = cmd("-C", repo, "rev-parse", "HEAD")
            for sync in (False, True):
                for name in ("untracked", ".claude/notes", ".claude/worktrees2/a", "file", ".gitignore"):
                    with self.subTest(tracked=tracked, sync=sync, name=name):
                        other = repo / name
                        before = other.read_text() if other.exists() else None
                        other.parent.mkdir(exist_ok=True)
                        other.write_text("dirt\n")
                        self.assertEqual(self.on(repo, sync)[:2], ("uncommitted changes", 1))
                        self.assertEqual(cmd("-C", repo, "rev-parse", "HEAD"), head)
                        self.assertEqual(other.read_text(), "dirt\n")
                        if before is None:
                            other.unlink()
                        else:
                            other.write_text(before)
            # A change git tracks inside the folder is dirt like any other.
            cmd("-C", repo, "add", "-f", str(leaf))
            for sync in (False, True):
                with self.subTest(tracked=tracked, sync=sync, name="staged in the folder"):
                    self.assertEqual(self.on(repo, sync)[:2], ("uncommitted changes", 1))

    def test_worktree_folder_that_is_a_file_or_a_link_still_blocks(self):
        for tracked in (False, True):
            for kind in ("file", "link"):
                with self.subTest(tracked=tracked, kind=kind):
                    repo, leaf = self.worktree_checkout("kind-%s-%s" % (tracked, kind), tracked)
                    self.advance("kind %s %s\n" % (tracked, kind))
                    folder = leaf.parent.parent
                    folder.rename(self.root / ("aside-%s-%s" % (tracked, kind)))
                    folder.write_text("x\n") if kind == "file" else folder.symlink_to(self.root)
                    self.assertEqual(self.on(repo, True)[:2], ("uncommitted changes", 1))

    def test_worktree_folder_survives_a_tip_that_adds_something_there(self):
        """git refuses to merge over untracked files, and an ignore rule would take that refusal away."""
        clones = [(sync, linked) + self.worktree_checkout("tip-%s-%s" % (sync, linked))
                  for sync in (False, True) for linked in (False, True)]
        for sync, linked, repo, leaf in clones:
            if linked:   # a real session worktree, not a plain folder
                leaf.unlink()
                leaf.parent.rmdir()
                cmd("-C", repo, "worktree", "add", "-q", "--detach", leaf.parent)
                leaf.write_text("work in progress\n")
        base = cmd("-C", self.up, "rev-parse", "HEAD").strip()

        def link(at):
            at.parent.mkdir(exist_ok=True)
            at.symlink_to("elsewhere")

        def text(at):
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_text("origin's\n")

        folder = Path(".claude") / "worktrees"
        for label, put, at in (("parent link", link, folder.parent), ("folder link", link, folder),
                               ("folder file", text, folder), ("same file", text, folder / "x" / "draft")):
            cmd("-C", self.up, "reset", "-q", "--hard", base)
            put(self.up / at)
            cmd("-C", self.up, "add", "-A", "-f")
            cmd("-C", self.up, "commit", "-qm", label)
            cmd("-C", self.up, "push", "-q", "-f", "origin", "main")
            for sync, linked, repo, leaf in clones:
                with self.subTest(tip=label, sync=sync, linked=linked):
                    head = cmd("-C", repo, "rev-parse", "HEAD")
                    self.assertEqual(self.on(repo, sync)[:2], ("fast-forward failed", 1))
                    self.assertEqual(cmd("-C", repo, "rev-parse", "HEAD"), head)
                    self.assertFalse((repo / ".claude").is_symlink())
                    self.assertEqual(leaf.read_text(), "work in progress\n")

    def test_unreadable_worktree_listing_reads_as_a_failed_status(self):
        repo, _ = self.worktree_checkout("unread")
        self.advance("unread\n")
        real = ff.git
        failed = subprocess.CompletedProcess([], 128, "", "fatal")
        with patch.object(ff, "git", side_effect=lambda r, *a, **k: failed if a[0] == "ls-files" else real(r, *a, **k)):
            self.assertEqual(self.on(repo, True)[:2], ("status failed", 1))

    def test_merge_leftover_allows_fast_forward_and_stays_on_disk(self):
        # git's dead-merge temp files at the checkout root never hold main, with or without sync.py,
        # and the pass never deletes them.
        names = (".merge_file_aB12cD", ".merge_file_09ZyXw")
        for i, sync in enumerate((True, False)):
            with self.subTest(sync=sync):
                if i:
                    (self.up / "file").write_text("three\n")
                    cmd("-C", self.up, "commit", "-qam", "three")
                    cmd("-C", self.up, "push", "-q", "origin", "main")
                for n in names:
                    (self.repo / n).write_text("temp-%s\n" % n)
                ff._SYNC.clear()
                with (contextlib.nullcontext() if sync else patch.object(ff.common, "tool", return_value=None)):
                    self.assertEqual(self.inspect()[:2], (None, 0))
                self.assertEqual(cmd("-C", self.repo, "rev-parse", "HEAD"), cmd("-C", self.up, "rev-parse", "HEAD"))
                for n in names:
                    self.assertTrue((self.repo / n).exists())
                    self.assertEqual((self.repo / n).read_text(), "temp-%s\n" % n)

    def test_merge_leftover_with_other_dirt_or_nested_or_tracked_still_stops_pass(self):
        leftover = self.repo / ".merge_file_Ab12Cd"
        leftover.write_text("temp\n")
        other = self.repo / "untracked"
        other.write_text("dirt\n")
        for sync in (True, False):
            with self.subTest(case="beside-untracked", sync=sync):
                ff._SYNC.clear()
                with (contextlib.nullcontext() if sync else patch.object(ff.common, "tool", return_value=None)):
                    self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
                self.unchanged()
                self.assertTrue(leftover.exists())
        other.unlink()

        # A leftover in a tracked subfolder (git emits `?? sub/.merge_file_XXXXXX`) still stops the pass.
        (self.up / "sub").mkdir()
        (self.up / "sub" / "keep").write_text("k\n")
        cmd("-C", self.up, "add", "sub/keep")
        cmd("-C", self.up, "commit", "-qm", "sub")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        (self.up / "file").write_text("three\n")
        cmd("-C", self.up, "commit", "-qam", "three")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        self.before = cmd("-C", self.repo, "rev-parse", "HEAD")
        nested = self.repo / "sub" / ".merge_file_Ef34Gh"
        nested.write_text("nested\n")
        for sync in (True, False):
            with self.subTest(case="subfolder", sync=sync):
                ff._SYNC.clear()
                with (contextlib.nullcontext() if sync else patch.object(ff.common, "tool", return_value=None)):
                    self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
                self.unchanged()
        nested.unlink()

        # Near-miss root names and an untracked directory of that name still stop the pass.
        for bad in (".merge_file_short", ".merge_file_1234567", ".merge_file_ab_123"):
            with self.subTest(case="near-miss", name=bad):
                p = self.repo / bad
                p.write_text("x\n")
                self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
                self.unchanged()
                p.unlink()
        dir_hit = self.repo / ".merge_file_Dir123"
        dir_hit.mkdir()
        (dir_hit / "inside").write_text("x\n")
        with self.subTest(case="directory"):
            self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
            self.unchanged()
        shutil.rmtree(dir_hit)

        # A tracked file of that name (staged or modified) still stops the pass.
        cmd("-C", self.repo, "add", leftover.name)
        for sync in (True, False):
            with self.subTest(case="staged", sync=sync):
                ff._SYNC.clear()
                with (contextlib.nullcontext() if sync else patch.object(ff.common, "tool", return_value=None)):
                    self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
                self.unchanged()
        cmd("-C", self.repo, "reset", "-q", "--", leftover.name)
        leftover.unlink()

        (self.up / ".merge_file_Tr12Kd").write_text("v1\n")
        cmd("-C", self.up, "add", ".merge_file_Tr12Kd")
        cmd("-C", self.up, "commit", "-qm", "track-name")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        (self.up / "file").write_text("four\n")
        cmd("-C", self.up, "commit", "-qam", "four")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        self.before = cmd("-C", self.repo, "rev-parse", "HEAD")
        (self.repo / ".merge_file_Tr12Kd").write_text("modified\n")
        for sync in (True, False):
            with self.subTest(case="tracked-modified", sync=sync):
                ff._SYNC.clear()
                with (contextlib.nullcontext() if sync else patch.object(ff.common, "tool", return_value=None)):
                    self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
                self.unchanged()

        # A rename's source field is kept intact even if it starts with `?? .merge_file_...`.
        raw = "R  renamed\0?? .merge_file_Ab12Cd\0?? .merge_file_123456\0"
        self.assertEqual(ff._drop_merge_leftovers(raw), "R  renamed\0?? .merge_file_Ab12Cd\0")

    def test_an_ignored_in_place_draft_is_never_overwritten_by_the_landed_copy(self):
        # a scope's knowledge home: dreams/ in place and git-ignored, its same-day draft here while origin's main gained
        # the landed dream (scope-pass lands it past the ignore line): the pass refuses and names it, never overwrites
        # (evolve-in-place-followups, 2026-11-29); with wharf's sync.py and without it.
        (self.up / ".gitignore").write_text("dreams/\n")
        (self.up / ".claude").mkdir()
        (self.up / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["dreams/"]}')
        cmd("-C", self.up, "add", ".gitignore", ".claude/workflow.json")
        cmd("-C", self.up, "commit", "-qm", "home")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        self.before = cmd("-C", self.repo, "rev-parse", "HEAD")
        (self.up / "dreams").mkdir()
        (self.up / "dreams" / "d.md").write_text("landed\n")
        cmd("-C", self.up, "add", "-f", "dreams/d.md")
        cmd("-C", self.up, "commit", "-qm", "dream")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        (self.repo / "dreams").mkdir()
        (self.repo / "dreams" / "d.md").write_text("draft\n")
        for sync in (True, False):
            with self.subTest(sync=sync):
                ff._SYNC.clear()
                with (contextlib.nullcontext() if sync else patch.object(ff.common, "tool", return_value=None)):
                    cause, behind, detail = self.inspect()
                self.assertEqual((cause, behind), ("fast-forward failed", 1))
                self.assertIn("dreams/d.md", detail)
                self.assertEqual((self.repo / "dreams" / "d.md").read_text(), "draft\n")
                self.unchanged()

    def test_a_tracked_in_place_record_rewritten_to_origins_bytes_never_holds_main(self):
        # a scope pass's same-day re-record rewrites its tracked receipt in place and lands that copy through its records
        # PR: the primary holds origin's very bytes as local dirt, which git's ff refuses over (evolve-in-place's landing
        # review, 2026-12-03); other bytes still hold main, and the file keeps them
        (self.up / ".gitignore").write_text("/dreams/\n")
        (self.up / ".claude").mkdir()
        (self.up / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["dreams/"]}')
        (self.up / "dreams").mkdir()
        (self.up / "dreams" / "d-receipt.json").write_text('{"at": 1}\n')
        cmd("-C", self.up, "add", ".gitignore", ".claude/workflow.json")
        cmd("-C", self.up, "add", "-f", "dreams/d-receipt.json")
        cmd("-C", self.up, "commit", "-qm", "home")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        for mine, moves in (('{"at": 2}\n', True), ('{"at": 9}\n', False)):
            with self.subTest(moves=moves):
                landed = '{"at": %d}\n' % (2 if moves else 3)
                (self.up / "dreams" / "d-receipt.json").write_text(landed)
                cmd("-C", self.up, "commit", "-qam", "again")
                cmd("-C", self.up, "push", "-q", "origin", "main")
                (self.repo / "dreams" / "d-receipt.json").write_text(mine)
                self.before = cmd("-C", self.repo, "rev-parse", "HEAD")
                ff._SYNC.clear()
                cause, behind, _ = self.inspect()
                if moves:
                    self.assertEqual((cause, behind), (None, 0))
                    self.assertEqual(cmd("-C", self.repo, "status", "--porcelain"), "")
                else:
                    self.assertEqual(cause, "fast-forward failed")
                    self.unchanged()
                self.assertEqual((self.repo / "dreams" / "d-receipt.json").read_text(), mine)

    def test_a_merge_refused_after_the_settle_gives_its_staging_back(self):
        # the landing review's third round: a record staged at origin's bytes beside another that holds the merge goes
        # back to HEAD's entry, so a later pass judges it afresh rather than holding main over its own staging
        (self.up / ".gitignore").write_text("/dreams/\n")
        (self.up / ".claude").mkdir()
        (self.up / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["dreams/"]}')
        (self.up / "dreams").mkdir()
        for f in ("r.json", "s.md"):
            (self.up / "dreams" / f).write_text("1\n")
        cmd("-C", self.up, "add", ".gitignore", ".claude/workflow.json")
        cmd("-C", self.up, "add", "-f", "dreams/r.json", "dreams/s.md")
        cmd("-C", self.up, "commit", "-qm", "home")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        for f in ("r.json", "s.md"):
            (self.up / "dreams" / f).write_text("2\n")
        cmd("-C", self.up, "commit", "-qam", "two")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        (self.repo / "dreams" / "r.json").write_text("2\n")
        (self.repo / "dreams" / "s.md").write_text("mine\n")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[0], "fast-forward failed")
        self.assertEqual(cmd("-C", self.repo, "show", ":dreams/r.json"), "1")
        (self.repo / "dreams" / "s.md").write_text("2\n")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertEqual(cmd("-C", self.repo, "status", "--porcelain"), "")

    def test_a_fetch_between_the_settle_and_the_merge_moves_main_to_the_tip_it_judged(self):
        # the landing review's fourth round: a fetch elsewhere moves origin/<main> after the settle staged its blob;
        # the merge and any give-back use the one tip the pass read, so main moves to it and nothing stays staged
        (self.up / ".gitignore").write_text("/dreams/\n")
        (self.up / ".claude").mkdir()
        (self.up / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["dreams/"]}')
        (self.up / "dreams").mkdir()
        (self.up / "dreams" / "r.json").write_text("1\n")
        cmd("-C", self.up, "add", ".gitignore", ".claude/workflow.json")
        cmd("-C", self.up, "add", "-f", "dreams/r.json")
        cmd("-C", self.up, "commit", "-qm", "home")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        (self.up / "dreams" / "r.json").write_text("2\n")
        cmd("-C", self.up, "commit", "-qam", "two")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        judged = cmd("-C", self.up, "rev-parse", "HEAD")
        (self.repo / "dreams" / "r.json").write_text("2\n")
        real = ff.settle_in_place

        def settle_then_fetch(repo, ref):
            took = real(repo, ref)
            (self.up / "dreams" / "r.json").write_text("3\n")
            cmd("-C", self.up, "commit", "-qam", "three")
            cmd("-C", self.up, "push", "-q", "origin", "main")
            cmd("-C", self.repo, "fetch", "-q")
            return took
        ff._SYNC.clear()
        with patch.object(ff, "settle_in_place", settle_then_fetch):
            cause, _, _ = self.inspect()
        self.assertIsNone(cause)
        self.assertEqual(cmd("-C", self.repo, "rev-parse", "HEAD"), judged)
        self.assertEqual(cmd("-C", self.repo, "diff", "--cached", "--name-only"), "")

    def test_an_ignored_file_outside_in_place_or_the_same_bytes_never_holds_main(self):
        # the landing review's pick A: only an in_place path origin adds with other bytes holds main; an ignored file
        # outside in_place (an info/exclude'd overlay origin starts tracking) and a byte-identical draft go by git's
        # default; without sync.py a repo naming no in_place takes git's default too
        (self.up / ".gitignore").write_text("dreams/\n")
        (self.up / ".claude").mkdir()
        (self.up / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["dreams/"]}')
        cmd("-C", self.up, "add", ".gitignore", ".claude/workflow.json")
        cmd("-C", self.up, "commit", "-qm", "home")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        (self.up / "dreams").mkdir()
        (self.up / "dreams" / "d.md").write_text("same\n")
        (self.up / ".vscode").mkdir()
        (self.up / ".vscode" / "settings.json").write_text("{}\n")
        cmd("-C", self.up, "add", "-f", "dreams/d.md", ".vscode/settings.json")
        cmd("-C", self.up, "commit", "-qm", "dream")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        (self.repo / "dreams").mkdir()
        (self.repo / "dreams" / "d.md").write_text("same\n")
        (self.repo / ".vscode").mkdir()
        (self.repo / ".vscode" / "settings.json").write_text('{"mine": 1}\n')
        with (self.repo / ".git" / "info" / "exclude").open("a") as f:
            f.write(".vscode/\n")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertEqual(cmd("-C", self.repo, "rev-parse", "HEAD"), cmd("-C", self.up, "rev-parse", "HEAD"))
        self.assertEqual(ff.in_place_blockers(self.repo, "origin/main"), [])
        with patch.object(ff, "_SYNC", {}):
            self.assertIsNone(ff.in_place_blockers(self.repo, "origin/main"))   # in_place named, no sync: keep all

    def test_an_ignored_file_where_origin_adds_a_folder_holds_main(self):
        # this landing's review: dreams/sub a draft file here while origin adds dreams/sub/f.md
        (self.up / ".gitignore").write_text("dreams/\n")
        (self.up / ".claude").mkdir()
        (self.up / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["dreams/"]}')
        cmd("-C", self.up, "add", ".gitignore", ".claude/workflow.json")
        cmd("-C", self.up, "commit", "-qm", "home")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        (self.up / "dreams" / "sub").mkdir(parents=True)
        (self.up / "dreams" / "sub" / "f.md").write_text("landed\n")
        cmd("-C", self.up, "add", "-f", "dreams/sub/f.md")
        cmd("-C", self.up, "commit", "-qm", "dream")
        cmd("-C", self.up, "push", "-q", "origin", "main")
        (self.repo / "dreams").mkdir()
        (self.repo / "dreams" / "sub").write_text("draft\n")
        ff._SYNC.clear()
        cause, behind, detail = self.inspect()
        self.assertEqual((cause, behind), ("fast-forward failed", 1))
        self.assertIn("dreams/sub", detail)
        self.assertEqual((self.repo / "dreams" / "sub").read_text(), "draft\n")

    def test_only_the_untracked_files_refusal_names_files(self):
        mine = ("error: The following untracked working tree files would be overwritten by merge:\n\tdreams/d.md\n"
                "Please move or remove them before you merge.\nAborting\n")
        local = ("error: Your local changes to the following files would be overwritten by merge:\n\tmemory/m.md\n"
                 "Please commit your changes or stash them before you merge.\nAborting\n")
        self.assertEqual((ff.in_the_way(mine), ff.in_the_way(local)), (["dreams/d.md"], []))

    def test_in_place_record_dirt_rides_along_as_sync_rules(self):
        # sync.py's gated_dirt (the owner's D3): dirt under in_place does not stop the fast-forward;
        # without wharf's sync.py any dirt still does.
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["memory/"]}')
        with (self.repo / ".git" / "info" / "exclude").open("a") as f:
            f.write(".claude/\n")
        (self.repo / "memory").mkdir()
        (self.repo / "memory" / "note.md").write_text("a record\n")
        with patch.object(ff.common, "tool", return_value=None):
            self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
        self.unchanged()
        ff._SYNC.clear()
        self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertEqual(cmd("-C", self.repo, "rev-parse", "HEAD"), cmd("-C", self.up, "rev-parse", "HEAD"))
        self.assertTrue((self.repo / "memory" / "note.md").exists())
        (self.repo / "untracked").write_text("dirt\n")
        self.assertEqual(self.inspect()[0], "uncommitted changes")

    def test_dirt_check_takes_no_index_lock_and_a_failed_status_is_unknown(self):
        index = self.repo / ".git" / "index"
        (self.repo / "file").touch()   # stat-dirty, same content: a locking status rewrites the index
        os.utime(index, (1, 1))
        self.assertEqual(ff.gated_dirt(self.repo), [])
        self.assertEqual(index.stat().st_mtime, 1)
        failed = subprocess.CompletedProcess([], 128, "", "fatal")
        with patch.object(ff, "git", return_value=failed):
            self.assertIsNone(ff.gated_dirt(self.repo))

    def test_a_non_utf8_path_reads_as_dirt_never_raises(self):
        try:
            (Path(os.fsdecode(bytes(self.repo) + b"/caf\xe9"))).write_text("dirt\n")
        except OSError:
            self.skipTest("this filesystem refuses a non-UTF-8 name")
        self.assertEqual(self.inspect()[:2], ("uncommitted changes", 1))
        self.unchanged()

    def test_off_main_left(self):
        cmd("-C", self.repo, "checkout", "-qb", "topic")
        self.assertEqual(self.inspect()[:2], ("not on main", 1))
        self.unchanged()

    def test_divergence_left(self):
        cmd("-C", self.repo, "commit", "-q", "--allow-empty", "-m", "local")
        self.before = cmd("-C", self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.inspect()[:2], ("diverged", 1))
        self.unchanged()

    def test_old_index_head_and_ref_locks_removed_and_logged(self):
        paths = [self.lock(n, 7200) for n in ("index.lock", "HEAD.lock", "refs/heads/main.lock", "refs/remotes/origin/main.lock")]
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            self.assertEqual(ff.inspect(self.repo, self.now)[:2], (None, 0))
        self.assertTrue(all(not p.exists() for p in paths))
        self.assertEqual(log.getvalue().count("removed stale git lock"), 4)

    def test_fresh_locks_left(self):
        for age in (0, 3599, 3600, -10):
            with self.subTest(age=age):
                p = self.lock("index.lock", age)
                self.assertEqual(self.inspect()[0], "git lock")
                self.assertTrue(p.exists())
                self.unchanged()

    def test_live_or_unknown_git_leaves_old_lock(self):
        self.idle.return_value = False
        p = self.lock("index.lock", 7200)
        self.assertEqual(self.inspect()[0], "git lock")
        self.assertTrue(p.exists())
        self.unchanged()

    def test_old_store_locks_removed_so_gits_own_upkeep_runs_again(self):
        def upkeep():
            cmd("-C", self.repo, "-c", "maintenance.commit-graph.auto=-1", "maintenance", "run", "--auto", "--task=commit-graph")
            return (self.repo / ".git/objects/info/commit-graphs/commit-graph-chain").exists()
        paths = [self.lock(n, 7200) for n in ff.STORE_LOCKS]
        self.assertFalse(upkeep(), "git's upkeep does nothing beside a leftover lock, and exits 0")
        log = io.StringIO()
        with contextlib.redirect_stdout(log), patch.object(ff, "upkeep_idle", return_value=True):
            self.assertEqual(ff.inspect(self.repo, self.now)[:2], (None, 0))
        self.assertTrue(all(not p.exists() for p in paths))
        for n in ff.STORE_LOCKS:
            self.assertIn("removed stale git lock %s\n" % n, log.getvalue())
        self.assertTrue(upkeep())

    def test_a_store_lock_that_may_be_live_stays_and_holds_nothing_back(self):
        for age, idle in ((0, True), (3600, True), (-10, True), (7200, False)):
            with self.subTest(age=age, idle=idle), patch.object(ff, "upkeep_idle", return_value=idle):
                p = self.lock("objects/maintenance.lock", age)
                self.assertEqual(self.inspect()[:2], (None, 0))
                self.assertTrue(p.exists())

    def test_a_store_lock_a_local_clone_hard_linked_is_freed_here_alone(self):
        p = self.lock("objects/maintenance.lock", 7200)
        twin = self.root / "local-clone"
        cmd("clone", "-q", self.repo, twin)
        other = twin / ".git/objects/maintenance.lock"
        self.assertEqual(p.stat().st_ino, other.stat().st_ino, "git clone of a local path links the lock too")
        with patch.object(ff, "upkeep_idle", return_value=False):
            self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertTrue(p.exists())
        with patch.object(ff, "upkeep_idle", return_value=True):
            self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertFalse(p.exists())
        self.assertTrue(other.exists())

    def test_a_store_lock_behind_a_link_is_left(self):
        real = self.root / "shared-store"
        (self.repo / ".git" / "objects").rename(real)
        (self.repo / ".git" / "objects").symlink_to(real)
        p = self.lock("objects/maintenance.lock", 7200)
        with patch.object(ff, "upkeep_idle", return_value=True):
            self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertTrue(p.exists())

    def test_upkeep_census(self):
        # any age counts: a detached `maintenance run` forks after it took the lock, so its holder is the younger
        app = "/Applications/Some App.app/Contents/git-core/git"
        for comms, rc, args, want in (
                ("", None, None, False),
                ("  7 python3\n  8 /opt/x/claude\n", None, None, True),   # no git: its arguments are never asked for
                ("  7 git\n", 0, "/usr/bin/git fetch -q origin\n", True),
                ("  7 git\n", 1, "", False),
                ("  7 git\n", 0, "", False),
                ("  7 git\n 12 git\n", 0, "git status\n/x/git-core/git maintenance run --auto --detach\n", False),
                ("  7 git\n", 0, "git -C /other -c gc.auto=1 gc --quiet\n", False),
                ("  7 git-pack-object\n", 0, "/x/git-core/git-pack-objects --all\n", False),
                ("  7 %s\n" % app, 0, app + " maintenance run --auto\n", False),
                ("  7 %s\n" % app, 0, app + " status\n", True)):
            replies = [subprocess.CompletedProcess([], 0, comms, "")]
            if rc is not None:
                replies.append(subprocess.CompletedProcess([], rc, args, ""))
            with self.subTest(comms=comms, rc=rc, args=args), patch.object(ff, "run", side_effect=replies) as run:
                self.assertEqual(ff.upkeep_idle(0), want)
                self.assertEqual(run.call_count, len(replies))
        with patch.object(ff, "run", return_value=subprocess.CompletedProcess([], 1, "  7 python3\n", "")):
            self.assertFalse(ff.upkeep_idle(), "a refused census is no permission")

    def test_upkeep_census_sees_a_live_one_past_an_exported_width(self):
        far = self.root / ("d" * 100)
        far.mkdir()
        cmd("init", "-q", str(far))
        with patch.dict(os.environ, {"COLUMNS": "79"}), \
                subprocess.Popen(["git", "-C", str(far), "pack-objects", "--stdout", "-q"], stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as live:   # waits on its stdin
            try:
                self.assertFalse(ff.upkeep_idle())
                self.assertIsNone(live.poll())
            finally:
                live.stdin.close()
                live.wait(timeout=10)

    def test_git_operation_left(self):
        (self.repo / ".git" / "rebase-merge").mkdir()
        self.assertEqual(self.inspect()[0], "git busy")
        self.unchanged()

    def test_linked_worktree_and_gitdir_link_never_written(self):
        wt = self.root / "linked"
        cmd("-C", self.repo, "worktree", "add", "-qb", "topic", wt)
        self.assertEqual(ff.inspect(wt, self.now)[0], "not a primary repo")
        primary = self.root / "alias"
        primary.mkdir()
        (primary / ".git").symlink_to(self.repo / ".git")
        self.assertEqual(ff.inspect(primary, self.now)[0], "not a primary repo")
        self.unchanged()

    def test_fetch_failure_and_distance_unknown(self):
        cmd("-C", self.repo, "remote", "set-url", "origin", self.root / "missing")
        self.assertEqual(self.inspect()[0], "fetch failed")
        self.unchanged()

    def test_primary_branch_from_workflow_or_origin_head(self):
        for ref in ("trunk",):
            cmd("-C", self.up, "checkout", "-qb", ref)
            (self.up / "file").write_text("three\n")
            cmd("-C", self.up, "commit", "-qam", "three")
            cmd("-C", self.up, "push", "-q", "origin", ref)
        cmd("-C", self.repo, "fetch", "-q", "origin", "trunk:refs/remotes/origin/trunk")
        cmd("-C", self.repo, "checkout", "-q", "-b", "trunk", "origin/main")
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude" / "workflow.json").write_text('{"main": "trunk"}')
        cmd("-C", self.repo, "update-index", "--add", "--cacheinfo", "100644,%s,.claude/workflow.json" % cmd(
            "-C", self.repo, "hash-object", "-w", self.repo / ".claude" / "workflow.json"))
        cmd("-C", self.repo, "-c", "user.name=T", "-c", "user.email=t@t", "commit", "-qm", "wf")
        # the local commit diverges from origin's trunk: judged against trunk, not main, and never "fetch failed"
        self.assertEqual(self.inspect()[0], "diverged")
        (self.repo / ".claude" / "workflow.json").unlink()
        cmd("-C", self.repo, "reset", "-q", "--hard", "origin/trunk")
        cmd("-C", self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        cmd("-C", self.up, "commit", "-q", "--allow-empty", "-m", "four")
        cmd("-C", self.up, "push", "-q", "origin", "trunk")
        self.assertEqual(self.inspect()[:2], (None, 0))
        self.assertEqual(cmd("-C", self.repo, "rev-parse", "HEAD"), cmd("-C", self.up, "rev-parse", "HEAD"))

    def test_no_origin_or_no_primary_on_origin_is_quiet(self):
        cmd("-C", self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master")
        self.assertEqual(self.inspect()[:2], ("no primary on origin", None))
        cmd("-C", self.repo, "remote", "remove", "origin")
        self.assertEqual(self.inspect()[:2], ("no primary on origin", None))
        self.unchanged()

    def test_environment_cannot_redirect_git_into_another_checkout(self):
        with patch.dict(os.environ, {"GIT_DIR": str(self.up / ".git"), "GIT_WORK_TREE": str(self.up)}):
            self.assertEqual(ff.git(self.repo, "rev-parse", "HEAD").stdout.strip(), self.before)


class Alarm(unittest.TestCase):
    def setUp(self):
        self.repo = Path("/projects/example")
        self.ask = Mock()
        self.ask.logbook.return_value = ("example/logbook", None)
        self.ask.gh_api.return_value = (200, [], None)
        # Detail reads reconcile a known close receipt; list reads find alarms.
        self.ask.gh_api.side_effect = lambda method, path: (
            (200, {"state": "open"}, None) if "/issues/" in path else self.ask.gh_api.return_value)
        self.ask.issue_open.return_value = (7, None)
        self.ask.issue_state.return_value = (True, None)
        self.factory = lambda: self.ask
        self.guard = patch.object(ff, "guarded", return_value=False)
        self.guarded = self.guard.start()
        self.addCleanup(self.guard.stop)
        self.output = contextlib.redirect_stdout(io.StringIO())
        self.output.__enter__()
        self.addCleanup(self.output.__exit__, None, None, None)

    def track(self, st, when, cause="uncommitted changes", behind=3):
        return ff.track(self.repo, (cause, behind, "left"), st, when, "buildbox", self.factory)

    def test_two_hours_once_per_cause_and_recovery(self):
        st = self.track({}, 10)
        st = self.track(st, 7210)
        self.ask.issue_open.assert_not_called()
        st = self.track(st, 7211)
        st = self.track(st, 8000)
        self.ask.issue_open.assert_called_once()
        title, body = self.ask.issue_open.call_args.args
        self.assertIn("buildbox", title)
        self.assertIn(str(self.repo), body)
        self.assertIn("3 commits behind", body)
        st = self.track(st, 9000, "diverged")
        st = self.track(st, 16201, "diverged")
        self.assertEqual(self.ask.issue_open.call_count, 2)
        self.assertEqual(self.track(st, 17000, None, 0), {})
        self.assertEqual(self.ask.issue_state.call_count, 2)

    def test_guarded_repo_alarm_names_host_and_cause_alone(self):
        # helm's K6: a guarded repo (or a guarded list that does not read) never leaves the host by name.
        self.guarded.return_value = True
        detail = "refs/heads/claude/buildbox/2026-01-01-secret-topic.lock"
        st = ff.track(self.repo, ("git lock", None, detail), {}, 10, "buildbox", self.factory)
        st = ff.track(self.repo, ("git lock", None, detail), st, 7211, "buildbox", self.factory)
        title, body = self.ask.issue_open.call_args.args
        self.assertEqual(title, ff.alarm_title(self.repo, "buildbox", "git lock", True))
        self.assertIn("in a guarded repo", title)
        for text in (title, body):
            self.assertNotIn(self.repo.name, text)
            self.assertNotIn(detail, text)
        self.assertEqual(self.track(st, 8000, None, 0), {})
        self.assertNotIn(self.repo.name, self.ask.issue_state.call_args.args[2])

    def test_guard_that_cannot_judge_reads_as_guarded(self):
        self.guard.stop()
        try:
            with patch.object(ff.common, "tool", return_value=None), patch.dict(ff._HELMLIB, clear=True):
                self.assertTrue(ff.guarded(self.repo))
        finally:
            self.guarded = self.guard.start()

    def test_failed_filing_retries_and_adopts_after_lost_receipt(self):
        self.ask.issue_open.return_value = (None, "offline")
        st = self.track({}, 10)
        st = self.track(st, 7211)
        self.assertEqual(st["issues"], {})
        title = self.ask.issue_open.call_args.args[0]
        self.ask.gh_api.return_value = (200, [{"number": 9, "title": title}], None)
        st = self.track(st, 8000)
        self.assertEqual(st["issues"], {"uncommitted changes": 9})
        self.ask.issue_open.assert_called_once()

    def test_failed_close_is_retained_and_retried(self):
        st = self.track(self.track({}, 10), 7211)
        self.ask.issue_state.return_value = (False, "offline")
        st = self.track(st, 8000, None, 0)
        self.assertEqual(st, {"issues": {}, "closing": {"uncommitted changes": 7}})
        self.ask.issue_state.return_value = (True, None)
        self.assertEqual(self.track(st, 9000, None, 0), {})

    def test_lost_close_response_does_not_suppress_a_recurring_failure(self):
        title = ff.alarm_title(self.repo, "buildbox", "uncommitted changes")
        remote = {}
        def api(method, path):
            if "/issues/" in path:
                return 200, {"state": remote[int(path.rsplit("/", 1)[1])]}, None
            return 200, [{"number": n, "title": title} for n, state in remote.items() if state == "open"], None
        def close(number, state, comment):
            remote[number] = state
            return False, "response lost"
        def opened(title, body, labels):
            number = 7 + len(remote)
            remote[number] = "open"
            return number, None
        self.ask.gh_api.side_effect = api
        self.ask.issue_state.side_effect = close
        self.ask.issue_open.side_effect = opened
        st = self.track(self.track({}, 10), 7211)
        st = self.track(st, 8000, None, 0)
        self.assertEqual(remote, {7: "closed"})
        # The receipt survives a restart, but GitHub's closed state retires it.
        st = self.track(json.loads(json.dumps(st)), 8100)
        self.assertNotIn("closing", st)
        st = self.track(st, 15300)
        self.ask.issue_open.assert_called_once()
        st = self.track(st, 15301)
        self.assertEqual(st["issues"], {"uncommitted changes": 8})
        st = self.track(st, 1000000)
        self.assertEqual(self.ask.issue_open.call_count, 2)
        self.ask.issue_state.assert_called_once()

    def test_failed_close_can_readopt_an_alarm_confirmed_still_open(self):
        st = self.track(self.track({}, 10), 7211)
        self.ask.issue_state.return_value = (False, "offline")
        st = self.track(st, 8000, None, 0)
        st = self.track(st, 8100)
        self.assertNotIn("closing", st)
        self.assertEqual(st["issues"], {"uncommitted changes": 7})
        self.track(st, 1000000)
        self.ask.issue_open.assert_called_once()
        self.ask.issue_state.assert_called_once()

    def test_legacy_close_receipt_and_unknown_state_are_reconciled(self):
        st = {"issues": {"uncommitted changes": 7}}
        self.ask.gh_api.side_effect = lambda *args: (0, None, "offline")
        st = self.track(st, 8100)
        self.assertEqual(st["issues"], {})
        self.assertEqual(st["closing"], {"uncommitted changes": 7})
        st = self.track(st, 1000000)
        self.ask.issue_open.assert_not_called()
        self.ask.gh_api.side_effect = lambda method, path: (
            (200, {"state": "closed"}, None) if "/issues/" in path else (200, [], None))
        self.ask.issue_open.return_value = (8, None)
        st = self.track(st, 1000001)
        self.assertNotIn("closing", st)
        self.assertEqual(st["issues"], {"uncommitted changes": 8})
        self.ask.issue_open.assert_called_once()

    def test_recovery_closes_alarm_after_creation_response_was_lost(self):
        self.ask.issue_open.return_value = (None, "response lost")
        st = self.track(self.track({}, 10), 7211)
        title = self.ask.issue_open.call_args.args[0]
        self.ask.gh_api.return_value = (200, [{"number": 17, "title": title}], None)
        self.assertEqual(self.track(st, 8000, None, 0), {})
        self.ask.issue_state.assert_called_once_with(17, "closed", unittest.mock.ANY)
        self.ask.issue_open.assert_called_once()

    def test_recovery_closes_alarm_after_local_receipt_was_lost(self):
        st = self.track({}, 10)
        saved = json.loads(json.dumps(st))
        self.track(st, 7211)
        title = self.ask.issue_open.call_args.args[0]
        self.ask.gh_api.return_value = (200, [{"number": 17, "title": title}], None)
        self.assertEqual(self.track(saved, 8000, None, 0), {})
        self.ask.issue_state.assert_called_once_with(17, "closed", unittest.mock.ANY)

    def test_recovery_lookup_and_close_failures_keep_retry_state(self):
        st = self.track({}, 10)
        self.ask.gh_api.return_value = (0, None, "offline")
        st = self.track(st, 8000, None, 0)
        self.assertEqual(st, {"issues": {}, "pending": ["uncommitted changes"]})
        self.ask.issue_state.assert_not_called()
        title = ff.alarm_title(self.repo, "buildbox", "uncommitted changes")
        self.ask.gh_api.return_value = (200, [{"number": 17, "title": title}], None)
        self.ask.issue_state.return_value = (False, "close refused")
        st = self.track(st, 9000, None, 0)
        self.assertEqual(st, {"issues": {}, "closing": {"uncommitted changes": 17}})
        self.ask.issue_state.return_value = (True, None)
        self.assertEqual(self.track(st, 10000, None, 0), {})

    def test_recovery_finds_no_alarm_without_opening_one(self):
        self.assertEqual(self.track(self.track({}, 10), 8000, None, 0), {})
        self.ask.gh_api.assert_called_once()
        self.ask.issue_open.assert_not_called()
        self.ask.issue_state.assert_not_called()

    def test_unrecorded_alarm_survives_a_change_of_blocking_cause(self):
        saved = self.track({}, 10)
        self.track(saved, 7211)
        title = self.ask.issue_open.call_args.args[0]
        st = self.track(saved, 8000, "diverged")
        self.assertIn("uncommitted changes", st["pending"])
        self.ask.gh_api.return_value = (200, [{"number": 17, "title": title}], None)
        self.assertEqual(self.track(st, 8100, None, 0), {})
        self.ask.issue_state.assert_called_once_with(17, "closed", unittest.mock.ANY)

    def test_quiet_cause_never_alarms(self):
        st = self.track({}, 10, "no primary on origin", None)
        self.track(st, 90000, "no primary on origin", None)
        self.ask.issue_open.assert_not_called()

    def test_recovery_with_no_logbook_drops_the_pending_receipt(self):
        st = self.track({}, 10)
        self.ask.issue_open.return_value = (None, "offline")
        st = self.track(st, 7211)
        self.assertIn("uncommitted changes", st.get("pending", []))
        self.ask.logbook.return_value = (None, "no helm/logbook-repo")
        self.assertEqual(self.track(st, 8000, None, 0), {})

    def test_no_alarm_when_not_behind_but_fetch_failure_still_alarms(self):
        st = self.track({}, 10, behind=0)
        st = self.track(st, 7211, behind=0)
        self.ask.issue_open.assert_not_called()
        st = self.track(st, 8000, "fetch failed", 0)
        self.track(st, 15201, "fetch failed", 0)
        self.ask.issue_open.assert_called_once()

    def test_current_dirt_does_not_spend_the_two_hour_behind_window(self):
        st = self.track({}, 10, behind=0)
        st = self.track(st, 90000, behind=1)
        self.ask.issue_open.assert_not_called()
        self.track(st, 97201, behind=1)
        self.ask.issue_open.assert_called_once()

    def test_alarm_mention_follows_class_table_and_fails_open(self):
        self.ask.quiet = lambda s: str(s).replace("@", "@\u200b")
        # Unclassed Checkout stale title mentions (no mention=False passed); machine-class title passes mention=False.
        ff.raise_alarm(self.ask, "Checkout stale: demo on h1: diverged [abc]", "body")
        self.assertEqual(self.ask.issue_open.call_args.kwargs, {"labels": ("stall",)})
        self.ask.issue_open.reset_mock()
        ff.raise_alarm(self.ask, "stall on h1: demo · S1 gone", "body")
        self.assertEqual(self.ask.issue_open.call_args.kwargs, {"labels": ("stall",), "mention": False})
        # find_alarm matches an open issue whose title ask.quiet() neutralized.
        self.ask.gh_api.return_value = (200, [{"number": 23, "title": "stall on @\u200bh1: demo · S1 gone"}], None)
        self.assertEqual(ff.find_alarm(self.ask, "stall on @h1: demo · S1 gone"), (23, None))

    def test_unreadable_class_module_path_keeps_alarm_mention(self):
        for method, error in (("resolve", RuntimeError("link loop")),
                              ("is_file", PermissionError("class module unread"))):
            with self.subTest(method=method), patch.dict(ff._ISSUE_CLASSES, clear=True), \
                    patch.object(ff.Path, method, side_effect=error):
                self.assertTrue(ff._alarm_mentions("stall on h1: demo · S1 gone"))
        with patch.dict(ff._ISSUE_CLASSES, clear=True), \
                patch.object(ff.common, "load_source", side_effect=AttributeError("an older core")):
            self.assertTrue(ff._alarm_mentions("stall on h1: demo · S1 gone"))


class Discovery(unittest.TestCase):
    def test_manifest_only_confidential_clone_fences_aliases_before_it(self):
        projects = Path("/example/projects")
        closed, target = projects / "closed-one", Path("/example/storage/checkout")
        reg = {"repos": {}, "scopes": {"closed": {"confidential": True, "repos": ["closed-*"]}}}
        def realpath(value, **kw):
            value = str(value)
            return str(target) + value[len(str(closed)):] if (
                value == str(closed) or value.startswith(str(closed) + os.sep)) else value
        def lines(key):
            return {"lighthouse/ff": [str(target), str(target / "nested")],
                    "wharf-runs/node/clones": ["closed-one example/repo"]}.get(key, [])
        with patch.object(ff.common, "read_registry", return_value=(reg, False)), \
                patch.object(ff.common, "PROJECTS", projects), patch.object(ff.common, "config_lines", side_effect=lines), \
                patch.object(ff.common, "regatta_root", return_value=target), \
                patch.object(ff.common, "overlay_root", return_value=target / "nested"), \
                patch.object(ff.os.path, "realpath", side_effect=realpath), \
                patch.object(ff.common, "scope_match", side_effect=AssertionError("must not enumerate confidential worktrees")), \
                patch.object(ff, "git", side_effect=AssertionError("must not open confidential git")), \
                contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(ff.candidates(), [])
            self.assertEqual(log.getvalue(), "")

    def test_confidential_glob_fences_resolved_alias_and_descendants(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            projects, storage = root / "projects", root / "storage"
            projects.mkdir()
            storage.mkdir()
            (storage / "checkout" / "nested").mkdir(parents=True)
            (projects / "closed-one").symlink_to(storage / "checkout")
            reg = {"repos": {"closed-one": {}}, "scopes": {
                "closed": {"confidential": True, "repos": ["closed-*"]}}}
            def lines(k):
                return {"lighthouse/ff": [str(storage / "checkout"), str(storage / "checkout" / "nested")],
                        "wharf-runs/node/clones": [str(storage / "checkout") + " example/repo"]}.get(k, [])
            with patch.object(ff.common, "read_registry", return_value=(reg, False)), \
                    patch.object(ff.common, "PROJECTS", projects), patch.object(ff.common, "config_lines", side_effect=lines), \
                    patch.object(ff.common, "regatta_root", return_value=storage / "checkout"), \
                    patch.object(ff.common, "overlay_root", return_value=storage / "checkout" / "nested"), \
                    patch.object(ff, "git", side_effect=AssertionError("must not open confidential git")), \
                    contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(ff.candidates(), [])
                self.assertEqual(log.getvalue(), "")

    def test_timeout_stops_helpers_that_inherit_the_output_pipe(self):
        start = time.monotonic()
        program = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(5)']); time.sleep(5)"
        result = ff.run([sys.executable, "-c", program], timeout=0.2)
        self.assertEqual(result.returncode, 124)
        self.assertLess(time.monotonic() - start, 3)

    def test_registry_manifest_overlay_dedup_and_confidential_fence(self):
        projects = Path("/projects")
        reg = {"repos": {"open": {}, "privy": {}, "hidden-one": {}}, "scopes": {
            "umbrella": {"repos": ["*"]}, "closed": {"confidential": True, "repos": ["privy", "hidden-*"]}}}
        def lines(k):
            return {"lighthouse/ff": ["/projects/open", "/projects/hidden-other"],
                    "wharf-runs/node/clones": ["payload example/payload"]}.get(k, [])
        with patch.object(ff.common, "read_registry", return_value=(reg, False)), \
                patch.object(ff.common, "scope_match", side_effect=AssertionError("must not enumerate confidential worktrees")), \
                patch.object(ff.common, "PROJECTS", projects), patch.object(ff.common, "config_lines", side_effect=lines), \
                patch.object(ff.common, "regatta_root", return_value=projects / "core"), \
                patch.object(ff.common, "overlay_root", return_value=projects / "overlay"):
            self.assertEqual(ff.candidates(), [projects / x for x in ("core", "open", "payload", "overlay")])

    def test_flipped_overlay_and_split_layer_both_discovered_and_deduped(self):
        projects = Path("/projects")
        reg = {"repos": {}, "scopes": {"closed": {"confidential": True, "repos": ["secret-layer"]}}}
        def lines(k):
            return {"lighthouse/ff": ["/projects/vault", "/projects/regatta-overlay"],
                    "atlas/layer": ["_layer", "/projects/layer", "LAYER_ENV"]}.get(k, [])
        with patch.object(ff.common, "read_registry", return_value=(reg, False)), \
                patch.object(ff.common, "PROJECTS", projects), patch.object(ff.common, "config_lines", side_effect=lines), \
                patch.object(ff.common, "regatta_root", return_value=projects / "core"), \
                patch.object(ff.common, "overlay_root", return_value=projects / "regatta-overlay"):
            self.assertEqual(ff.candidates(), [projects / x for x in ("core", "vault", "regatta-overlay", "layer")])
        # A confidential layer path is still excluded before opening git; a relative one is left.
        with patch.object(ff.common, "read_registry", return_value=(reg, False)), \
                patch.object(ff.common, "PROJECTS", projects), \
                patch.object(ff.common, "config_lines", side_effect=lambda k: {"atlas/layer": ["s", "/projects/secret-layer", "E"]}.get(k, [])), \
                patch.object(ff.common, "regatta_root", return_value=projects / "core"), \
                patch.object(ff.common, "overlay_root", return_value=projects / "regatta-overlay"), \
                contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(ff.candidates(), [projects / x for x in ("core", "regatta-overlay")])
            self.assertEqual(log.getvalue(), "")

    def test_scope_node_without_registry_leaves_its_manifest_unopened(self):
        projects = Path("/projects")
        def lines(k):
            return {"lighthouse/ff": ["/projects/listed"], "wharf-runs/node/clones": ["closed-one example/closed"]}.get(k, [])
        for scope, want in (((["closed"], None), [projects / x for x in ("core", "listed")]),
                            ((None, "unreadable"), [projects / x for x in ("core", "listed")]),
                            ((None, None), [projects / x for x in ("core", "listed", "closed-one")])):
            with self.subTest(scope=scope), patch.object(ff.common, "read_registry", return_value=(None, False)), \
                    patch.object(ff.common, "_node_key", return_value=scope), \
                    patch.object(ff.common, "PROJECTS", projects), patch.object(ff.common, "config_lines", side_effect=lines), \
                    patch.object(ff.common, "regatta_root", return_value=projects / "core"), \
                    patch.object(ff.common, "overlay_root", return_value=None), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ff.candidates(), want)

    def test_torn_registry_opens_nothing(self):
        with patch.object(ff.common, "read_registry", return_value=(None, True)), \
                patch.object(ff.common, "config_lines", side_effect=AssertionError("must not enumerate")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ff.candidates(), [])

    def test_process_census_unknown_is_not_idle(self):
        for rc, output, want in ((1, "", False), (0, "  01:00 /usr/bin/git\n", False),
                                  (0, "  01:00 git-remote-https\n", False), (0, "  01:00 python3\n", True)):
            with self.subTest(rc=rc, output=output), patch.object(ff, "run", return_value=subprocess.CompletedProcess([], rc, output, "")):
                self.assertEqual(ff.git_idle(Path("/projects/open")), want)

    def test_a_git_younger_than_the_lock_cannot_hold_it(self):
        # An owner Mac always runs some git; only one started before the lock may own it.
        wall = 1_000_000.0
        since = wall - 7200   # a lock written two hours ago
        for output, want in (("  10:00 /usr/bin/git\n 1-00:00:00 python3\n", True),
                             ("  01:59:00 git\n", True),
                             ("  02:00:03 git\n", False),
                             ("  03:00:00 git-remote-https\n  05:00 git\n", False),
                             ("  bogus git\n", False)):
            with self.subTest(output=output), patch.object(ff.time, "time", return_value=wall), \
                    patch.object(ff, "run", return_value=subprocess.CompletedProcess([], 0, output, "")):
                self.assertEqual(ff.git_idle(Path("/projects/open"), since), want)
        self.assertEqual(ff.etime_seconds("2-03:04:05"), 2 * 86400 + 3 * 3600 + 4 * 60 + 5)
        self.assertIsNone(ff.etime_seconds("12"))

    def test_scheduled_pass_is_bounded_and_previous_pass_excluded(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"HEALTH_LOG_DIR": temp}), \
                patch.object(ff, "candidates", return_value=[Path("/projects/open")]), \
                patch.object(ff, "inspect", return_value=(None, 0, "current")) as inspect, \
                patch.object(ff.common, "host_name", return_value="buildbox"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ff.main(scheduled=True), 0)
            self.assertEqual(ff.main(scheduled=True), 0)
            inspect.assert_called_once()
            with (Path(temp) / "health-ff.lock").open("a") as lock:
                ff.fcntl.flock(lock, ff.fcntl.LOCK_EX | ff.fcntl.LOCK_NB)
                self.assertEqual(ff.main(), 0)
            inspect.assert_called_once()

    def test_one_repo_raising_leaves_the_rest_checked(self):
        def inspect(repo, now):
            if repo.name == "bad":
                raise ValueError("undecodable")
            return (None, 0, "current")
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"HEALTH_LOG_DIR": temp}), \
                patch.object(ff, "candidates", return_value=[Path("/projects/bad"), Path("/projects/open")]), \
                patch.object(ff, "inspect", side_effect=inspect) as called, \
                patch.object(ff.common, "host_name", return_value="buildbox"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            (Path(temp) / "health-ff.json").write_text('{"/projects/bad": null}\n')
            self.assertEqual(ff.main(), 0)
            self.assertEqual(called.call_count, 2)
            self.assertIn("ff bad: ValueError: undecodable — left", out.getvalue())
            state = json.loads((Path(temp) / "health-ff.json").read_text())
            self.assertIn("at", state)
            self.assertEqual(state["/projects/bad"]["cause"], "checkout unreadable")

    def test_pass_budget_env_parsing_and_default_per_call_timeout(self):
        self.assertEqual(ff.PASS_BUDGET, 120)
        self.assertEqual(ff.run.__defaults__[0], 60)
        for val, want in ((None, 120.0), ("", 120.0), ("0", 120.0), ("-1", 120.0),
                          ("nan", 120.0), ("5e8", 120.0), ("bogus", 120.0), ("1.5", 1.5), ("45", 45.0)):
            env = {} if val is None else {"HEALTH_FF_BUDGET": val}
            with self.subTest(val=val), patch.dict(os.environ, env, clear=False):
                if val is None:
                    os.environ.pop("HEALTH_FF_BUDGET", None)
                self.assertEqual(ff.pass_budget(), want)

    def test_overrun_between_repos_stops_starting_new_repos_and_tracks_the_skipped(self):
        ticks = [100.0, 100.5, 102.5]   # the deadline's start, before repo 1, before repo 2
        def clock():
            return ticks.pop(0) if len(ticks) > 1 else ticks[0]
        seen = []
        def inspect(repo, now):
            seen.append(repo.name)
            return (None, 0, "current")
        with tempfile.TemporaryDirectory() as temp, \
                patch.dict(os.environ, {"HEALTH_LOG_DIR": temp, "HEALTH_FF_BUDGET": "2"}), \
                patch.object(ff, "_now", side_effect=clock), \
                patch.object(ff, "candidates", return_value=[Path("/projects/core"), Path("/projects/one"), Path("/projects/two")]), \
                patch.object(ff, "inspect", side_effect=inspect), \
                patch.object(ff.common, "host_name", return_value="buildbox"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            prior = {"cause": "uncommitted changes", "since": 500}
            (Path(temp) / "health-ff.json").write_text(json.dumps({"/projects/two": prior}) + "\n")
            self.assertEqual(ff.main(), 0)
            state = json.loads((Path(temp) / "health-ff.json").read_text())
        self.assertEqual(seen, ["core", "one"])
        lines = [ln for ln in out.getvalue().splitlines() if "skipped" in ln]
        self.assertEqual(len(lines), 1)
        self.assertIn("two", lines[0])
        self.assertNotIn("core", lines[0])
        self.assertNotIn("one", lines[0])
        self.assertIn("at", state)
        # The skipped repo keeps the cause it was stuck on, and that cause's clock.
        self.assertEqual(state["/projects/two"]["cause"], "uncommitted changes")
        self.assertEqual(state["/projects/two"]["since"], 500)

    def _skip_pass(self, state, at):
        """One main() pass at `at` in which /projects/two is cut by the budget; returns its kept state."""
        ticks = [100.0, 102.5]
        real_track = ff.track
        def track(*args, **kw):
            return real_track(*args, ask_factory=lambda: None, guard=lambda repo: False, **kw)
        with tempfile.TemporaryDirectory() as temp, \
                patch.dict(os.environ, {"HEALTH_LOG_DIR": temp, "HEALTH_FF_BUDGET": "2"}), \
                patch.object(ff.time, "time", return_value=at), \
                patch.object(ff, "_now", side_effect=lambda: ticks.pop(0) if len(ticks) > 1 else ticks[0]), \
                patch.object(ff, "candidates", return_value=[Path("/projects/core"), Path("/projects/two")]), \
                patch.object(ff, "inspect", return_value=(None, 0, "current")), \
                patch.object(ff, "track", side_effect=track), \
                patch.object(ff.common, "host_name", return_value="buildbox"), \
                contextlib.redirect_stdout(io.StringIO()):
            (Path(temp) / "health-ff.json").write_text(json.dumps({"/projects/two": state}) + "\n")
            self.assertEqual(ff.main(), 0)
            return json.loads((Path(temp) / "health-ff.json").read_text()).get("/projects/two")

    def test_repo_reached_and_skipped_in_turn_still_alarms_under_its_cause(self):
        filed = []
        def raise_alarm(ask, title, body):
            filed.append(title)
            return 7, None
        state, start = {}, 1000
        with patch.object(ff, "raise_alarm", side_effect=raise_alarm), contextlib.redirect_stdout(io.StringIO()):
            for n in range(int(ff.ALARM_AGE / 600) + 2):
                at = start + 600 * n
                if n % 2:
                    state = self._skip_pass(state, at)
                else:
                    state = ff.track(Path("/projects/two"), ("uncommitted changes", 3, "dirt"), state, at, "buildbox",
                                     ask_factory=lambda: None, guard=lambda repo: False)
        self.assertEqual(state["since"], start)
        self.assertEqual(len(filed), 1)
        self.assertIn("uncommitted changes", filed[0])

    def test_quiet_repo_skipped_stays_quiet(self):
        prior = {"cause": "not a primary repo", "since": 1000}
        with patch.object(ff, "raise_alarm", side_effect=AssertionError("no alarm for a quiet repo")):
            kept = self._skip_pass(dict(prior), 1000 + ff.ALARM_AGE + 600)
        self.assertEqual(kept, prior)

    def test_repo_skipped_every_pass_alarms_after_alarm_age(self):
        filed = []
        class Ask:
            def logbook(self):
                return "o/logbook", None
        def raise_alarm(ask, title, body):
            filed.append(title)
            return 7, None
        old = {"cause": ff.BUDGET_CAUSE, "since": 1000}
        with patch.object(ff, "raise_alarm", side_effect=raise_alarm), contextlib.redirect_stdout(io.StringIO()):
            got = ff.track(Path("/projects/two"), (ff.BUDGET_CAUSE, None, "budget"), old, 1000 + ff.ALARM_AGE + 1,
                           "buildbox", ask_factory=Ask, guard=lambda repo: False)
        self.assertEqual(len(filed), 1)
        self.assertIn(ff.BUDGET_CAUSE, filed[0])
        self.assertEqual(got["issues"], {ff.BUDGET_CAUSE: 7})

    def test_stuck_repo_skipped_on_later_passes_alarms_under_its_cause(self):
        filed = []
        def raise_alarm(ask, title, body):
            filed.append(title)
            return 7, None
        prior = {"cause": "fetch failed", "since": 1000}
        with patch.object(ff, "raise_alarm", side_effect=raise_alarm):
            got = self._skip_pass(prior, 1000 + ff.ALARM_AGE + 1)
        self.assertEqual(len(filed), 1)
        self.assertIn("fetch failed", filed[0])
        self.assertEqual(got["issues"], {"fetch failed": 7})

    def test_first_candidate_runs_uncapped_and_the_rest_under_the_deadline(self):
        deadlines = []
        def inspect(repo, now):
            deadlines.append(ff._DEADLINE)
            return (None, 0, "current")
        with tempfile.TemporaryDirectory() as temp, \
                patch.dict(os.environ, {"HEALTH_LOG_DIR": temp, "HEALTH_FF_BUDGET": "50"}), \
                patch.object(ff, "candidates", return_value=[Path("/projects/core"), Path("/projects/two")]), \
                patch.object(ff, "inspect", side_effect=inspect), \
                patch.object(ff.common, "host_name", return_value="buildbox"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ff.main(), 0)
        self.assertIsNone(deadlines[0])
        self.assertIsNotNone(deadlines[1])
        self.assertIsNone(ff._DEADLINE)

    def _behind_with_in_place(self, root):
        up, repo, remote = root / "up", root / "project", root / "origin.git"
        cmd("init", "-q", "--bare", remote)
        cmd("init", "-q", "-b", "main", up)
        cmd("-C", up, "config", "user.name", "Test")
        cmd("-C", up, "config", "user.email", "t@t")
        (up / ".gitignore").write_text("/dreams/\n")
        (up / ".claude").mkdir()
        (up / ".claude" / "workflow.json").write_text('{"checkpoint": true, "in_place": ["dreams/"]}')
        (up / "dreams").mkdir()
        (up / "dreams" / "r.json").write_text("1\n")
        cmd("-C", up, "add", ".gitignore", ".claude/workflow.json")
        cmd("-C", up, "add", "-f", "dreams/r.json")
        cmd("-C", up, "commit", "-qm", "one")
        cmd("-C", up, "remote", "add", "origin", remote)
        cmd("-C", up, "push", "-q", "origin", "main")
        cmd("clone", "-q", "--branch", "main", remote, repo)
        cmd("-C", repo, "config", "user.name", "Test")
        cmd("-C", repo, "config", "user.email", "t@t")
        (up / "dreams" / "r.json").write_text("2\n")
        cmd("-C", up, "commit", "-qam", "two")
        cmd("-C", up, "push", "-q", "origin", "main")
        (repo / "dreams" / "r.json").write_text("2\n")
        ff._SYNC.clear()
        return up, repo

    def test_budget_below_one_call_skips_the_repo_before_its_tree_is_touched(self):
        with tempfile.TemporaryDirectory() as temp:
            up, repo = self._behind_with_in_place(Path(temp))
            before = cmd("-C", repo, "rev-parse", "HEAD")
            saved = ff._DEADLINE
            ff._DEADLINE = ff._now() + 5.0   # under CALL_TIMEOUT: no settle, no merge may start
            try:
                with patch.object(ff, "git_idle", return_value=True), contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(ff._BudgetExceeded):
                        ff.inspect(repo, 100000)
            finally:
                ff._DEADLINE = saved
            self.assertEqual(cmd("-C", repo, "rev-parse", "HEAD"), before)
            self.assertEqual(cmd("-C", repo, "show", ":dreams/r.json"), "1")
            self.assertFalse((repo / ".git" / "index.lock").exists())
            self.assertFalse((repo / ".git" / "claude" / "ff-settled.json").exists())

    def test_budget_below_one_call_starts_no_fetch(self):
        with tempfile.TemporaryDirectory() as temp:
            up, repo = self._behind_with_in_place(Path(temp))
            calls = []
            real_run = ff.run

            def spy(args, *a, **kw):
                calls.append(list(args))
                return real_run(args, *a, **kw)
            saved = ff._DEADLINE
            ff._DEADLINE = ff._now() + 5.0   # under CALL_TIMEOUT: a fetch could be killed partway
            try:
                with patch.object(ff, "run", side_effect=spy), patch.object(ff, "git_idle", return_value=True), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(ff._BudgetExceeded):
                        ff.inspect(repo, 100000)
            finally:
                ff._DEADLINE = saved
            self.assertFalse([c for c in calls if "fetch" in c], calls)
            self.assertEqual(cmd("-C", repo, "rev-parse", "origin/main"), cmd("-C", repo, "rev-parse", "HEAD"))

    def test_merge_and_its_cleanup_are_never_cut_by_the_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            up, repo = self._behind_with_in_place(Path(temp))
            real_run, real_now = ff.run, ff._now
            expired = []
            def run(args, timeout=60, **kw):
                if "merge" in args:
                    expired.append(True)   # the budget runs out as the merge starts
                return real_run(args, timeout=timeout, **kw)
            def clock():
                return real_now() + (10000.0 if expired else 0.0)
            saved = ff._DEADLINE
            ff._DEADLINE = real_now() + ff.CALL_TIMEOUT + 30.0
            mine = ff._DEADLINE
            try:
                with patch.object(ff, "git_idle", return_value=True), patch.object(ff, "run", side_effect=run), \
                        patch.object(ff, "_now", side_effect=clock), contextlib.redirect_stdout(io.StringIO()):
                    result = ff.inspect(repo, 100000)
                self.assertEqual(ff._DEADLINE, mine)
            finally:
                ff._DEADLINE = saved
            self.assertTrue(expired)
            self.assertEqual(result[:2], (None, 0))
            self.assertEqual(cmd("-C", repo, "rev-parse", "HEAD"), cmd("-C", up, "rev-parse", "HEAD"))
            self.assertFalse((repo / ".git" / "claude" / "ff-settled.json").exists())

    def test_stub_git_sleeping_bounds_pass_and_fast_forwards_sweep_checkout_first(self):
        real_git = shutil.which("git")
        self.assertIsNotNone(real_git)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            origin, clone, slow, later, user, config = (
                root / n for n in ("origin", "clone", "slow", "later", "user", "config"))
            modules = Path(__file__).resolve().parents[2]
            shutil.copytree(modules / "regatta" / "hooks", origin / "modules" / "regatta" / "hooks",
                            ignore=shutil.ignore_patterns("__pycache__"))
            for rel in ("modules/lighthouse/bin/health",
                        "modules/lighthouse/lib/health_ff.py",
                        "modules/lighthouse/lib/find_core.py"):
                dst = origin / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(modules.parent / rel, dst)
                dst.chmod(0o755)
            (origin / ".claude-plugin").mkdir()
            (origin / ".claude-plugin" / "marketplace.json").write_text("{}\n")
            gcfg = root / "gitconfig"
            base_env = dict(os.environ, HOME=str(user), REGATTA_CONFIG=str(config),
                            CLAUDE_CONFIG_DIR=str(user / ".claude"),
                            GIT_CONFIG_GLOBAL=str(gcfg), GIT_CONFIG_NOSYSTEM="1",
                            PYTHONDONTWRITEBYTECODE="1")
            for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
                base_env.pop(name, None)
            def rgit(*args):
                return subprocess.check_output([real_git, "-c", "user.name=Test", "-c", "user.email=t@t", *map(str, args)],
                                               env=base_env, stderr=subprocess.DEVNULL, text=True).strip()
            rgit("init", "-q", "-b", "main", origin)
            rgit("-C", origin, "add", "-A")
            rgit("-C", origin, "commit", "-qm", "one")
            rgit("clone", "-q", origin, clone)
            rgit("-C", origin, "commit", "-q", "--allow-empty", "-m", "two")
            for repo in (slow, later):
                rgit("init", "-q", "-b", "main", repo)
            (config / "wharf-runs").mkdir(parents=True)
            (config / "wharf-runs" / "host").write_text("buildbox\n")
            (config / "lighthouse").mkdir(parents=True)
            # List slow and later before clone so only prioritizing the sweep's checkout puts clone first.
            (config / "lighthouse" / "ff").write_text(f"{slow}\n{later}\n{clone}\n")
            # bin/health resets PATH with the user's .local/bin first; place the stub git there.
            local_bin = user / ".local" / "bin"
            local_bin.mkdir(parents=True)
            stub = local_bin / "git"
            stub.write_text(
                '#!/bin/sh\n'
                'prev=""\n'
                'for a in "$@"; do\n'
                '  if [ "$prev" = "-C" ]; then\n'
                '    if [ "$a" = "$SLOW_REPO" ]; then exec sleep 30; fi\n'
                '    if [ "$a" = "$LATER_REPO" ]; then printf "hit\\n" >> "$LATER_MARK"; exec sleep 30; fi\n'
                '  fi\n'
                '  prev="$a"\n'
                'done\n'
                'exec "$REAL_GIT" "$@"\n'
            )
            stub.chmod(0o755)
            later_mark = root / "later.hit"
            run_env = dict(base_env,
                           REGATTA_HOME=str(clone),
                           CLAUDE_REPOS_JSON=str(root / "absent-registry"),
                           HEALTH_LOG_DIR=str(root / "logs"),
                           HEALTH_FF_BUDGET="10",
                           REAL_GIT=real_git,
                           SLOW_REPO=str(slow),
                           LATER_REPO=str(later),
                           LATER_MARK=str(later_mark))
            start = time.monotonic()
            proc = subprocess.run(["bash", str(clone / "modules" / "lighthouse" / "bin" / "health"), "--ff-only"],
                                  cwd=str(clone), env=run_env, capture_output=True, text=True)
            elapsed = time.monotonic() - start
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertLess(elapsed, 20.0)
            self.assertEqual(rgit("-C", clone, "rev-parse", "HEAD"), rgit("-C", origin, "rev-parse", "HEAD"))
            self.assertFalse(later_mark.exists())
            skipped = [ln for ln in proc.stdout.splitlines() if "skipped" in ln]
            self.assertEqual(len(skipped), 1, proc.stdout)
            self.assertIn("slow, later", skipped[0])
            self.assertNotIn(clone.name, skipped[0])


if __name__ == "__main__":
    unittest.main()

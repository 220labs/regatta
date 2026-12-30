"""remedy-wall S6's cases: the commit the judge passed, put into the live checkout by run-vendor's install_merge, refused, raced
and cut after each of its steps. Loaded by test_remedy.py. The cut trees go to the guards that must leave them alone."""
import contextlib
import functools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE = Path(__file__).resolve().parent.parent
BRANCH, SID = "claude/host/2026-01-02-topic", "s-remedy"
MERGED = "base line\nbranch line\nmain line\n"


def cases(fixture, imports):
    class InstalledMerge(unittest.TestCase):
        g, probe, open, commit = (getattr(fixture, n) for n in ("g", "probe", "open", "commit"))
        fork = imports.fork
        setUpClass = classmethod(fixture.setUpClass.__func__)

        def setUp(self):
            fixture.setUp(self)
            self.rv = self.remedy.common.load_source("remedy_install_rv", str(MODULE / "bin/run-vendor"))
            self.gd, self.record, self.rows = self.src / ".git/claude", self.t / "record.json", []
            for k in ("maintenance.auto", "gc.auto"):   # the store is compared
                self.g("config", k, "0")

        def ready(self, base=None, topic=None, main=None):
            """One conflict in notes.txt beside the given files, on a claude/* branch with a bare origin that holds both sides."""
            self.fork(dict({"notes.txt": "base line\n", ".gitignore": "*.log\n", ".claude/workflow.json": '{"checkpoint": true}\n'}, **base or {}),
                      dict({"notes.txt": "base line\nbranch line\n"}, **topic or {}), dict({"notes.txt": "base line\nmain line\n"}, **main or {}))
            self.g("checkout", "-q", "-b", BRANCH)
            subprocess.run(["git", "init", "-q", "--bare", str(self.t / "origin.git")], check=True, env=self.env)
            self.g("remote", "add", "origin", str(self.t / "origin.git"))
            self.g("push", "-q", "origin", "main", BRANCH)
            self.own()

        def own(self, sid=SID):
            self.gd.mkdir(exist_ok=True)
            self.rv.v.common.write_owner(self.gd, sid, BRANCH)

        @contextlib.contextmanager
        def anew(self):
            """The live checkout put back afterwards, git dir and all: the candidate borrows its objects by path."""
            kept = self.t / "kept"
            shutil.copytree(self.src, kept, symlinks=True)
            try:
                yield
            finally:
                shutil.rmtree(self.src)
                kept.rename(self.src)
                self.rows.clear()

        def made(self, m, files=None, parents=None):
            """The candidate's merge with notes.txt settled and FILES put in, committed as candidate_site commits it: (commit, tree)."""
            for name, body in dict({"notes.txt": MERGED}, **files or {}).items():
                (m.candidate / name).parent.mkdir(parents=True, exist_ok=True)
                (m.candidate / name).write_text(body)
            m.git("add", "-A", "-f")
            return self.committed(m, parents=parents)

        def committed(self, m, tree=None, parents=None):
            """The candidate's index, or TREE, as that commit: (commit, tree)."""
            tree = tree or m.git("write-tree")
            said = [x for p in parents or (m.head, m.second) for x in ("-p", p)]
            who = {"GIT_%s_%s" % (a, b): "t@t" for a in ("AUTHOR", "COMMITTER") for b in ("NAME", "EMAIL")}
            return m.git("commit-tree", tree, *said, "-m", "Merge it", env=dict(m.env, **who)), tree

        def install(self, m, commit, tree, settled=None):
            return self.rv.install_merge(m, commit, tree, wt=self.src, gd=self.gd, sid=SID, branch=BRANCH, main="main", record=self.record,
                                         settled=settled or self.rows.append)

        def at(self, when, act):
            """live_git with ACT run once, just before or after its git command: WHEN, ("before", "read-tree")."""
            step, word = when
            real, done = self.remedy.live_git, []

            def git(cwd, *a, **k):
                hit = word in a and "-n" not in a and not done
                if hit:
                    done.append(1)
                if hit and step != "after":
                    act()
                out = self.remedy.git(cwd, *a, **k)
                if hit and step == "after":
                    act()
                return out

            def live(repo):
                p = real(repo)
                return functools.partial(git, *p.args, **p.keywords)
            return patch.object(self.remedy, "live_git", live)

        def state(self):
            """What a refusal must leave as it was: the tip, the index, every file and the operation's marks."""
            files = {str(f.relative_to(self.src)): os.readlink(f) if f.is_symlink() else f.read_bytes() for f in sorted(self.src.rglob("*"))
                     if ".git" not in f.parts and (f.is_symlink() or f.is_file())}
            marks = [n for n in (*self.rv.UNSETTLED, "index.lock") if (self.src / ".git" / n).exists()]
            return self.g("for-each-ref"), self.g("symbolic-ref", "HEAD"), self.g("ls-files", "-s"), files, marks

        def clean(self, commit, tree):
            self.assertEqual((self.g("rev-parse", BRANCH), self.g("symbolic-ref", "--short", "HEAD")), (commit, BRANCH))
            self.assertEqual((self.g("write-tree"), self.g("status", "--porcelain")), (tree, ""))
            self.assertFalse((self.src / ".git/MERGE_HEAD").exists())

        def test_the_judged_object_alone_is_installed_and_reaches_origin(self):
            self.ready({"gone/x.txt": "x\n", "swap": "a file\n", "run.sh": "#!/bin/sh\n"}, main={"gone/x.txt": None, "swap": None, "new/deep.txt": "n\n"})
            self.commit("main", {"swap/in.txt": "a folder\n"})
            self.g("checkout", "-q", BRANCH)
            (self.src / "mine.log").write_text("ignored\n")
            with self.open() as m:
                (m.candidate / "run.sh").chmod(0o755)
                commit, tree = self.made(m)
                stray = m.git("hash-object", "-w", "--stdin", strip=False, data=b"never judged\n").strip()
                m.git("update-ref", "refs/heads/stray", self.main)
                (m.candidate / "notes.txt").write_text("written after the judge\n")
                seen = []

                def settled(head):
                    seen.append((head, self.g("rev-parse", BRANCH), (self.src / ".git/MERGE_HEAD").read_text().strip()))
                self.assertIsNone(self.install(m, commit, tree, settled))
            self.assertEqual(seen, [(commit, commit, self.main)], "the row is written once the merge stands, its mark still there")
            self.clean(commit, tree)
            self.assertEqual(((self.src / "notes.txt").read_text(), (self.src / "swap/in.txt").read_text()), (MERGED, "a folder\n"))
            self.assertTrue(os.access(self.src / "run.sh", os.X_OK))
            self.assertEqual(((self.src / "gone").exists(), (self.src / "mine.log").read_text()), (False, "ignored\n"))
            self.assertEqual(self.g("rev-list", "--parents", "-n", "1", "HEAD").split(), [commit, self.tip, self.main])
            self.assertNotEqual(subprocess.run(["git", "-C", str(self.src), "cat-file", "-e", stray], capture_output=True).returncode, 0)
            self.assertNotIn("stray", self.g("for-each-ref"))
            self.g("fsck", "--strict", "--connectivity-only")
            self.rv.remedy_publish(self.src, commit, "refs/heads/" + BRANCH, delays=())
            self.assertEqual(self.g("ls-remote", "origin", BRANCH).split()[0], commit)

        def test_what_the_checkout_holds_or_would_run_refuses_before_anything_moves(self):
            src, git = self.src, self.src / ".git"

            def wrote(name, text="mine\n"):
                (src / name).parent.mkdir(parents=True, exist_ok=True)
                (src / name).write_text(text)

            def hook():
                wrote("tools/post-checkout", "#!/bin/sh\n")
                self.g("config", "core.hooksPath", "tools")

            def flagged(flag):
                self.g("update-index", flag, "notes.txt")
                wrote("notes.txt")
            asks = {
                "other changes": lambda: wrote("notes.txt"),
                "holds another tree": lambda: (wrote("staged.txt"), self.g("add", "staged.txt")),
                "told not to look at notes.txt": lambda: flagged("--assume-unchanged"),
                "not to look at notes": lambda: flagged("--skip-worktree"),
                r"in its way \(new.log\)": lambda: wrote("new.log"),
                r"in its way \(dir\)": lambda: wrote("dir/mine.log"),
                r"in its way \(deep\)": lambda: wrote("deep"),
                "another session": lambda: self.own("s-other"),
                "a merge is already open": lambda: (git / "MERGE_HEAD").write_text(self.main + "\n"),
                "CHERRY_PICK_HEAD stands": lambda: (git / "CHERRY_PICK_HEAD").write_text(self.main + "\n"),
                "not where the merge began": lambda: self.g("commit", "-q", "--allow-empty", "-m", "another's"),
                "where the merge began": lambda: self.g("checkout", "-q", "topic"),
                "of its own content": hook,
                "filter of the checkout runs on dir": lambda: (self.g("config", "filter.f.smudge", "touch '%s'; cat" % (self.t / "ran")),
                                                              (git / "info").mkdir(exist_ok=True), (git / "info/attributes").write_text("dir filter=f\n")),
                "filter of the checkout runs on new.log": lambda: self.g("config", "filter.brought.clean", "cat"),
                "converts deep/crlf.txt": lambda: ((git / "info").mkdir(exist_ok=True), (git / "info/attributes").write_text("crlf.txt text\n")),
                "converts .gitattributes, dir, new.log and 1 more": lambda: self.g("config", "core.autocrlf", "true"),
            }
            self.ready({"dir/a.txt": "a\n"}, main={"dir/a.txt": None})
            with self.open() as m:
                commit, tree = self.made(m, {"new.log": "n\n", "dir": "a file now\n", "deep/crlf.txt": "one\r\ntwo\r\n",
                                             ".gitattributes": "new.log filter=brought\n"})
                for why, ask in asks.items():
                    with self.subTest(why), self.anew():
                        ask()
                        before = self.state()
                        self.assertRegex(self.install(m, commit, tree) or "installed", why)
                        self.assertEqual((self.state(), self.rows), (before, []))
                        self.assertFalse((self.t / "ran").exists())
                self.assertIsNone(self.install(m, commit, tree), "with none of them it goes in")

        def test_a_linked_worktree_takes_it_with_marks_of_its_own(self):
            self.ready(main={"new.txt": "n\n"})
            self.g("checkout", "-q", "topic")
            tree_at = self.t / "linked"
            self.g("worktree", "add", "-q", str(tree_at), BRANCH)
            with self.open() as m:
                commit, tree = self.made(m)
                self.gd = Path(self.remedy.git(tree_at, "rev-parse", "--absolute-git-dir")) / "claude"
                self.own()
                (self.src / ".git/MERGE_HEAD").write_text(self.main + "\n")   # the primary's own open merge is none of its business
                there = []
                self.assertIsNone(self.rv.install_merge(m, commit, tree, wt=tree_at, gd=self.gd, sid=SID, branch=BRANCH, main="main",
                                                        record=self.record, settled=lambda _: there.extend(os.listdir(self.gd.parent))))
            self.assertIn("MERGE_HEAD", there)
            self.assertFalse((self.gd.parent / "MERGE_HEAD").exists())
            self.assertEqual((self.remedy.git(tree_at, "rev-parse", "HEAD"), self.remedy.git(tree_at, "status", "--porcelain")), (commit, ""))
            self.assertEqual((self.g("rev-parse", "HEAD"), (self.src / "new.txt").exists()), (self.tip, False))

        def test_another_object_a_protected_path_and_an_end_are_refused(self):
            self.ready()
            with self.open() as m:
                commit, tree = self.made(m)
                before = self.state()
                for c, t in ((commit, self.g("rev-parse", "main^{tree}")), self.made(m, parents=(m.second, m.head)), self.made(m, parents=(m.head,))):
                    self.assertIn("not the merge the judge passed", self.install(m, c, t))
                self.assertIn("not seen to end", self.install(m._replace(kept=["a group"]), commit, tree))
                self.assertRegex(self.install(m, *self.made(m, {".codex/config.toml": "x\n"})), r"protected path \(.codex/config.toml\)")
                self.record.write_text(json.dumps({"ending": "a person ended it"}))
                with self.assertRaisesRegex(self.rv.v.Refused, "^launcher stopped by signal 0: a person ended it") as got:
                    self.install(m, commit, tree)
                self.assertTrue(self.rv.stopped_by_signal(got.exception))
                self.assertEqual((self.state(), self.rows), (before, []))

        def test_a_failed_transfer_and_anothers_lock_are_this_hosts_and_change_nothing(self):
            self.ready()
            held = self.assertRaisesRegex
            with self.open() as m:
                commit, tree = self.made(m)
                before = self.state()

                def torn(*a, **k):
                    out = m.git(*a, **k)
                    if a[0] == "pack-objects":
                        pack = Path("%s-%s.pack" % (a[-1], out.strip()))
                        pack.chmod(0o600)
                        pack.write_bytes(pack.read_bytes()[:-30])
                    return out
                with held(self.remedy.Held, "index-pack") as got:
                    self.install(m._replace(git=torn), commit, tree)
                self.assertNotIsInstance(got.exception, self.remedy.Unfit)
                for f in m.root.glob("approved-*"):   # git renames no pack over one with other bytes
                    f.unlink()
                lock = self.src / ".git/index.lock"
                lock.write_text("another's")
                with patch.object(self.rv.time, "sleep"), held(self.remedy.Held, "index.lock|git process"):
                    self.install(m, commit, tree)
                self.assertEqual(lock.read_text(), "another's")
                lock.unlink()
                # taken between the last look and the checkout: git refuses before its first file, so the mark goes again
                with self.at(("before", "read-tree"), lambda: lock.write_text("another's")), held(self.remedy.Held, "is as it was"):
                    self.install(m, commit, tree)
                self.assertEqual(lock.read_text(), "another's")
                lock.unlink()
                self.assertEqual((self.state(), self.rows), (before, []))
                self.assertIsNone(self.install(m, commit, tree))
            self.clean(commit, tree)

        def test_another_writer_meanwhile_keeps_its_tip_and_its_edits(self):
            def ahead():
                other = self.g("commit-tree", self.tip + "^{tree}", "-p", self.tip, "-m", "another's")
                self.g("update-ref", "refs/heads/" + BRANCH, other)

            def edit():
                (self.src / "notes.txt").write_text("a person's edit\n")
            self.ready()
            with self.open() as m:
                commit, tree = self.made(m)
                for when, act, why, tip in ((("before", "read-tree"), edit, "not uptodate", "more on topic"),
                                            (("after", "read-tree"), ahead, "not where the merge began", "another's"),
                                            (("before", "update-ref"), ahead, "update-ref", "another's"),
                                            (("after", "update-ref"), ahead, "branch moved again", "another's"),
                                            (("after", "read-tree"), edit, "other changes", "more on topic"),
                                            (("after", "update-ref"), edit, "other changes", "Merge it"),
                                            (("after", "read-tree"), lambda: self.own("s-other"), "another session", "more on topic")):
                    with self.subTest((when, why)), self.anew():
                        with self.at(when, act):
                            said = self.install(m, commit, tree)
                        self.assertRegex(said, "^a merge is already open in this worktree, never abort or commit it: .*not installed whole: .*%s" % why)
                        self.assertRegex(said[:200], "whole: .{20}", "the queue keeps the start of the cause too")
                        park = {"code": "other", "why": self.rv.holdcode.park_why("held: " + said, "other")}
                        row = self.rv.holdcode._row_of({"on": "build"}, park)
                        self.assertEqual(row, "merge-left", "by what the queue keeps of it")
                        self.assertEqual((self.g("log", "-1", "--format=%s", BRANCH), self.rows), (tip, []))
                        self.assertEqual((self.src / ".git/MERGE_HEAD").read_text().strip(), self.main)
                        self.assertEqual((self.src / "notes.txt").read_text(), "a person's edit\n" if act is edit else MERGED)
                        self.settle(said)
                        self.assertEqual((self.g("log", "-1", "--format=%s", BRANCH), self.g("status", "--porcelain")), (tip, ""))
                        self.assertFalse((self.src / ".git/MERGE_HEAD").exists())

        def submodule(self, path):
            """A checked-out submodule at PATH on both sides, with work no commit holds."""
            inner = self.t / "inner"
            subprocess.run(["git", "init", "-q", str(inner)], check=True, env=self.env)
            (inner / "in.c").write_text("in\n")
            for a in (("add", "."), ("commit", "-q", "-m", "inner")):
                subprocess.run(["git", "-C", str(inner), *a], check=True, env=self.env)
            for branch in ("main", BRANCH):
                self.g("checkout", "-q", branch)
                self.g("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", "--force", str(inner), path)
                self.g("commit", "-q", "-m", "a submodule")
            (self.src / path / "note.txt").write_text("only here\n")

        def test_a_submodules_own_work_is_never_the_merges_to_take_away(self):
            for path, brought in (("vendor", "vendor"), ("vendor/lib", "vendor"), ("vendor", "vendor/in.txt")):
                with self.subTest((path, brought)):
                    self.doCleanups()
                    self.setUp()
                    self.ready()
                    self.submodule(path)
                    self.main, self.tip = self.g("rev-parse", "main"), self.g("rev-parse", BRANCH)
                    with self.open() as m:
                        m.git("rm", "-q", "--cached", path)
                        shutil.rmtree(m.candidate / path)
                        if brought == "vendor" and path != brought:
                            (m.candidate / brought).rmdir()
                        commit, tree = self.made(m, {brought: "a file\n"})
                        before = self.state()
                        self.assertIn("a submodule it takes away still has its files (%s)" % path, self.install(m, commit, tree) or "")
                        self.assertEqual((self.state(), (self.src / path / "note.txt").read_text()), (before, "only here\n"))

        def test_a_submodule_brought_where_an_ignored_file_stands_is_seen_though_git_hides_it(self):
            self.ready()
            self.g("config", "diff.ignoreSubmodules", "all")
            (self.src / "own.log").write_text("ignored\n")
            with self.open() as m:
                m.git("update-index", "--add", "--cacheinfo", "160000,%s,own.log" % self.main)
                (m.candidate / "own.log").mkdir()
                self.assertIn("in its way (own.log)", self.install(m, *self.made(m)) or "")
            self.assertEqual((self.src / "own.log").read_text(), "ignored\n")

        def test_a_rename_in_case_alone_goes_in(self):
            self.ready({"Readme.md": "r\n", "Lib/x.py": "x\n"})
            with self.open() as m:
                for old, new in (("Readme.md", "README.md"), ("Lib/x.py", "lib/x.py")):
                    blob = m.git("rev-parse", ":" + old)
                    m.git("update-index", "--force-remove", old)
                    m.git("-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, new))
                (m.candidate / "notes.txt").write_text(MERGED)
                m.git("add", "notes.txt")
                commit, tree = self.committed(m)
                self.assertIsNone(self.install(m, commit, tree))
            self.clean(commit, tree)
            self.assertEqual((self.src / "README.md").read_text(), "r\n")

        def test_a_file_for_a_folder_named_alike_in_other_case_never_takes_an_ignored_file(self):
            self.ready({"Lib/x.py": "x\n"}, main={"Lib/x.py": None})
            (self.src / "Lib/own.log").write_text("ignored\n")
            folds = (self.src / "lib").is_dir()
            with self.open() as m:
                commit, tree = self.made(m, {"lib": "a file now\n"})
                before, said = self.state(), self.install(m, commit, tree)
            if folds:
                self.assertIn("a local file stands in its way (lib)", said or "installed")
                self.assertEqual(self.state(), before)
            else:
                self.assertIsNone(said, "two names on this disk")
            self.assertEqual((self.src / "Lib/own.log").read_text(), "ignored\n")

        def linked(self, m, old, new, body=None):
            """The merge with the link OLD moved to NEW, or a file of BODY there."""
            blob = m.git("hash-object", "-w", "--stdin", strip=False, data=body.encode()).strip() if body else m.git("rev-parse", ":" + old)
            m.git("update-index", "--force-remove", old)
            m.git("-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", "%s,%s,%s" % ("100644" if body else "120000", blob, new))
            (m.candidate / "notes.txt").write_text(MERGED)
            m.git("add", "notes.txt")
            return self.committed(m)

        def track_link(self, name, to):
            self.ready()
            for branch in ("main", BRANCH):
                self.g("checkout", "-q", branch)
                (self.src / name).unlink(missing_ok=True)
                (self.src / name).symlink_to(to)
                self.g("add", name)
                self.g("commit", "-q", "-m", "a link")
            self.main, self.tip = self.g("rev-parse", "main"), self.g("rev-parse", BRANCH)

        def test_a_dangling_link_renamed_in_case_alone_goes_in(self):
            self.track_link("Link", "nowhere")
            with self.open() as m:
                commit, tree = self.linked(m, "Link", "link")
                self.assertIsNone(self.install(m, commit, tree))
            self.clean(commit, tree)
            self.assertEqual(os.readlink(self.src / "link"), "nowhere")

        def test_a_link_to_a_local_file_of_its_name_in_other_case_is_no_rename_of_it(self):
            self.track_link("Readme.md", "README.md")
            if os.path.lexists(self.src / "README.md"):
                self.skipTest("this disk ignores case: the two names are one file")
            (self.src / ".git/info").mkdir(exist_ok=True)
            (self.src / ".git/info/exclude").write_text("README.md\n")
            (self.src / "README.md").write_text("only here\n")
            with self.open() as m:
                self.assertIn("in its way (README.md)", self.install(m, *self.linked(m, "Readme.md", "README.md", "the merge's\n")) or "")
            self.assertEqual((self.src / "README.md").read_text(), "only here\n")

        def test_a_git_that_does_not_answer_is_this_hosts(self):
            self.ready()
            slow = patch.object(self.rv, "_remedy_moves", side_effect=subprocess.TimeoutExpired("git diff", 120))
            held = functools.partial(self.assertRaises, self.remedy.Held)
            with self.open() as m:
                commit, tree = self.made(m)
                before = self.state()
                with slow, held():
                    self.install(m, commit, tree)
                with patch.object(self.rv, "remedy_protected", side_effect=subprocess.TimeoutExpired("git diff", 120)), held():
                    self.install(m, commit, tree)
                self.assertEqual(self.state(), before)
                lock = self.src / ".git/index.lock"
                with self.at(("before", "read-tree"), lambda: (lock.write_text(""), slow.start())):
                    said = self.install(m, commit, tree)
                slow.stop()
                self.assertRegex(said, "^a merge is already open in this worktree")

        def test_a_checkout_that_failed_partway_is_settled_by_its_own_words(self):
            self.ready({"shut/a.txt": "a\n"}, main={"shut/a.txt": "b\n", "brought.txt": "n\n", "x.log": "ignored\n"})
            shut = self.src / "shut"
            self.addCleanup(shut.chmod, 0o755)
            if not os.geteuid():
                self.skipTest("root writes in a closed folder")

            def stop(n, _frame):
                raise self.rv.v.Refused("launcher stopped by signal %d" % n)
            old = signal.signal(signal.SIGTERM, stop)
            self.addCleanup(signal.signal, signal.SIGTERM, old)
            with self.open() as m:
                commit, tree = self.made(m)
                before = self.state()
                shut.chmod(0o555)
                said = self.install(m, commit, tree)
                self.assertTrue((self.src / "brought.txt").exists(), "git had begun to write")
                self.settle(said)
                self.assertEqual((self.state(), self.rows), (before, []))
                shut.chmod(0o555)
                with self.at(("before", "read-tree"), lambda: os.kill(os.getpid(), signal.SIGTERM)), \
                        self.assertRaisesRegex(self.rv.v.Refused, "^launcher stopped by signal 15; a merge is already open") as got:
                    self.install(m, commit, tree)
                self.settle(str(got.exception))
                self.assertEqual((self.state(), self.rows), (before, []))
                self.assertIsNone(self.install(m, commit, tree))
            self.clean(commit, tree)

        def settle(self, said):
            """What the hold SAID to do, done to the letter."""
            (self.src / "shut").is_dir() and (self.src / "shut").chmod(0o755)
            subprocess.run(["sh", "-ec", re.search("`(.*)`", said)[1]], cwd=self.src, env=self.env, check=True, capture_output=True)

        def test_a_mark_a_person_took_away_meanwhile_is_no_open_merge(self):
            self.ready()
            with self.open() as m:
                commit, tree = self.made(m)
                self.assertIsNone(self.install(m, commit, tree, lambda _: self.g("merge", "--quit")))
            self.clean(commit, tree)

        def test_the_pack_is_checked_whole_and_no_replace_ref_stands_in(self):
            self.ready(main={"new.txt": "n\n"})
            with self.open() as m:
                commit, tree = self.made(m)
                self.g("replace", self.g("rev-parse", "main:new.txt"), self.g("rev-parse", "HEAD:.gitignore"))
                self.assertIsNone(self.install(m, commit, tree))
                self.assertEqual((self.src / "new.txt").read_text(), "n\n")
                self.g("reset", "-q", "--hard", self.tip)
                bad = m.git("mktree", strip=False, data=("040000 tree %s\t.git\n" % tree).encode()).strip()
                commit = self.committed(m, bad)[0]
                self.assertRegex(self.install(m, commit, bad), "strict check refuses an object of it: git index-pack")

        def test_a_replace_ref_hides_no_path_the_merge_brings(self):
            self.ready()
            (self.src / "sub").mkdir()
            (self.src / "sub/x.log").write_text("only here\n")
            with self.open() as m:
                for name, why in (("sub/x.log", r"in its way \(sub/x.log\)"), (".codex/config.toml", "protected path")):
                    commit, tree = self.made(m, {name: "the merge's\n"})
                    m.git("rm", "-q", "--cached", name)
                    (m.candidate / name).unlink()
                    pack = m.git("pack-objects", "-q", "--revs", "--stdout", strip=False, errors="surrogateescape", data=commit.encode())
                    self.remedy.git(self.src, "unpack-objects", "-q", strip=False, data=os.fsencode(pack))
                    self.g("replace", "-f", tree, self.tip + "^{tree}")
                    with self.subTest(name):
                        self.assertRegex(self.install(m, commit, tree) or "installed", why)
            self.assertEqual((self.src / "sub/x.log").read_text(), "only here\n")

        def test_a_stop_before_anything_moved_ends_it_there(self):
            self.ready()

            def stop(n, _frame):
                raise self.rv.v.Refused("launcher stopped by signal %d" % n)
            old = signal.signal(signal.SIGTERM, stop)
            self.addCleanup(signal.signal, signal.SIGTERM, old)
            lock = self.src / ".git/index.lock"
            with self.open() as m:
                commit, tree = self.made(m)
                before = self.state()
                for word, act in (("signal 15", lambda: os.kill(os.getpid(), signal.SIGTERM)),
                                  ("signal 0: a person", lambda: self.record.write_text(json.dumps({"ending": "a person"})))):
                    lock.write_text("another's")

                    def wait(seconds, act=act):
                        if seconds in (1, 3) and lock.exists():   # a subprocess's own wait sleeps shorter
                            lock.unlink()
                            act()
                    with patch.object(self.rv.time, "sleep", wait), self.assertRaisesRegex(self.rv.v.Refused, "stopped by " + word):
                        self.install(m, commit, tree)
                    self.assertEqual((self.state(), self.rows), (before, []))

        def test_a_stop_inside_a_look_leaves_no_lock_of_its_git(self):
            self.ready()

            def stop(n, _frame):
                raise self.rv.v.Refused("launcher stopped by signal %d" % n)
            old = signal.signal(signal.SIGTERM, stop)
            self.addCleanup(signal.signal, signal.SIGTERM, old)
            real, ended = self.rv.LiveCheckout.unready, []

            def look(at, commit):
                os.kill(os.getpid(), signal.SIGTERM)
                ended.append(real(at, commit))
            with self.open() as m:
                commit, tree = self.made(m)
                before = self.state()
                with patch.object(self.rv.LiveCheckout, "unready", look), self.assertRaisesRegex(self.rv.v.Refused, "stopped by signal 15"):
                    self.install(m, commit, tree)
            self.assertEqual((ended, self.state(), self.rows), ([None], before, []), "the look ran to its end, and nothing after it")

        def test_a_stop_waits_for_the_installation_it_met(self):
            self.ready()

            def stop(n, _frame):
                raise self.rv.v.Refused("launcher stopped by signal %d" % n)
            old = signal.signal(signal.SIGTERM, stop)
            self.addCleanup(signal.signal, signal.SIGTERM, old)
            with self.open() as m:
                commit, tree = self.made(m)
                with self.at(("after", "read-tree"), lambda: os.kill(os.getpid(), signal.SIGTERM)), \
                        self.assertRaisesRegex(self.rv.v.Refused, "stopped by signal 15"):
                    self.install(m, commit, tree)
            self.assertEqual(self.rows, [commit], "whole, and recorded")
            self.clean(commit, tree)

        def killed(self, m, commit, tree, when, act=lambda: None):
            """The launcher dies at WHEN, its live mark standing, as a SIGKILL leaves it."""
            pid = os.fork()
            if not pid:
                with contextlib.suppress(BaseException), self.at(when, lambda: (act(), os._exit(7))), \
                        self.rv._merge_live_mark(self.src, self.gd, BRANCH, self.main):
                    self.install(m, commit, tree, settled=lambda head: when[1] == "settled" and os._exit(7))
                os._exit(1)
            self.assertEqual(os.WEXITSTATUS(os.waitpid(pid, 0)[1]), 7)

        def stop_hook(self):
            """A session's Stop in this checkout, by the real checkpoint hook."""
            env = dict(self.env, CLAUDE_HOOK_NO_GITHUB="1", CLAUDE_HOOK_NO_SHEEP="1", CLAUDE_HOOK_NO_AUTOFINISH="1",
                       CLAUDE_HOOK_NO_MIDTURN_PUSH="1", CLAUDE_HOOK_NO_BRANCH_LOG="1", CLAUDE_CONFIG_DIR=str(self.t / "cfg"),
                       USAGE_DATA=str(self.t / "udata"), REGATTA_CONFIG_ON_MOVE="off", REGATTA_CLONE_DRIVERS_SWEEP="off")
            for event in ("UserPromptSubmit", "Stop"):
                said = {"hook_event_name": event, "prompt": "go on", "session_id": SID, "cwd": str(self.src),
                        "last_assistant_message": "done", "nonce": str(time.time())}
                subprocess.run([sys.executable, str(MODULE.parent / "wharf/hooks/checkpoint.py")], input=json.dumps(said), text=True,
                               capture_output=True, env=env, cwd=self.src, check=True)

        def left_alive(self):
            """dispatch's own merge_run_left on this checkout: (its exit code, its words)."""
            r = subprocess.run(["bash", "-c", """
eval "$(sed -n '/^merge_run_left() {/,/^}/p; /^lock_live() {/,/^}/p' "$here/bin/dispatch")"
set_fail_class() { echo "CLASS $1:$2"; }; host_fail() { echo "HOST $1"; }; queue_refused() { return 1; }
merge_run_left"""], capture_output=True, text=True, env=dict(self.env, here=str(MODULE), wt=str(self.src), self_host="h",
                                                               core=str(MODULE.parent / "regatta/hooks")))
            return r.returncode, r.stdout + r.stderr

        def test_a_cut_after_each_step_leaves_a_tree_no_guard_commits_and_a_retry_takes(self):
            index = self.src / ".git/index"

            def half():
                """What git killed inside the checkout leaves: files written, the old index, its lock."""
                old = index.read_bytes()
                self.g("read-tree", "-m", "-u", self.tip, commit)
                (self.src / "other.txt").unlink()
                index.write_bytes(old)
                (self.src / ".git/index.lock").write_bytes(b"")
            cuts = ((("before", "index-pack"), None, False), (("after", "index-pack"), None, False), (("before", "read-tree"), None, True),
                    (("before", "read-tree"), half, True), (("after", "read-tree"), None, True), (("after", "update-ref"), None, True),
                    (("in", "settled"), None, True))
            self.ready(main={"new.txt": "n\n", "other.txt": "o\n"})
            home = self.rv.merge_home(self.src)
            row = {"branch": BRANCH, "main": self.main, "remedy": "merge-conflict", "outcome": "started", "tip": self.tip}
            with self.open() as m:
                commit, tree = self.made(m)
                for when, act, marked in cuts:
                    with self.subTest((when, bool(act))):
                        self.own()
                        self.rv.merge_note(home, row)
                        self.killed(m, commit, tree, when, act or (lambda: None))
                        moved = when[1] in ("update-ref", "settled")
                        tip = commit if moved else self.tip
                        self.assertEqual((self.src / ".git/MERGE_HEAD").exists(), marked)
                        (self.gd / "owner.json").unlink()   # the dead run's, read alone: the mark must do without it
                        before = self.state()
                        self.stop_hook()
                        self.assertEqual((self.g("rev-parse", "HEAD"), self.state()), (tip, before), "no checkpoint commits a cut tree")
                        (self.gd / "owner.json").unlink(missing_ok=True)
                        code, words = self.left_alive()
                        self.assertEqual((code, "CLASS job:merge-left" in words), (1, True) if marked else (0, False), words)
                        with self.assertRaisesRegex(self.rv.v.Held, "left alive") if marked else contextlib.nullcontext():
                            self.rv._remedy_preflight(self.src)
                        (self.gd / "merge-run-left").unlink(missing_ok=True)
                        with self.assertRaisesRegex(self.rv.v.Held, "already open") if marked else contextlib.nullcontext():
                            self.rv._remedy_preflight(self.src)
                        with self.assertRaisesRegex(self.rv.v.Held, "unproven merge") if moved else contextlib.nullcontext():
                            self.rv._check_remedy_ancestor(self.src, BRANCH, "main", self.main, "merge-conflict", self.rv.v.Held)
                        if act:   # the control: with the mark gone, that Stop would have committed the half tree with one parent
                            (self.src / ".git/index.lock").unlink()
                            (self.src / ".git/MERGE_HEAD").unlink()
                            self.stop_hook()
                            self.assertNotEqual(self.g("rev-parse", "HEAD"), tip)
                        # a person settles it, and the retry installs the same object
                        self.g("reset", "-q", "--hard", self.tip)
                        self.g("clean", "-fdq")
                        self.own()
                        self.assertIsNone(self.install(m, commit, tree, lambda head: self.rv.merge_note(home, dict(row, outcome="merged", head=head))))
                        self.clean(commit, tree)
                        self.rv._check_remedy_ancestor(self.src, BRANCH, "main", self.main, "merge-conflict", self.rv.v.Held)
                        self.g("reset", "-q", "--hard", self.tip)
                self.own()
                self.assertIsNone(self.install(m, commit, tree))
            self.rv.remedy_publish(self.src, commit, "refs/heads/" + BRANCH, delays=())
            self.assertEqual(self.g("ls-remote", "origin", BRANCH).split()[0], commit)

    return InstalledMerge

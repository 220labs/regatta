"""Step stamps on a scratch repo with the real keel (early-redesign S9), loaded by test_vendor.sh through test_vendor.py."""
import contextlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import vendorlib as v

ENTRY, PART = "docs/plan-2026-12-01.md", "docs/plan-core-2026-12-01.md"
OTHER = "docs/other-2026-12-02.md"
DONE = "- **S1 — first** · status: done 2026-12-02 claude/x/one — kept  as written"
OVER = "- **S2 — second** · status: superseded by S3"


def who(_wt, _cli):
    return ["-c", "user.name=vendor", "-c", "user.email=vendor"]


class StampStepsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wt = Path(tmp.name).resolve() / "shop"
        (self.wt / "docs").mkdir(parents=True)
        for args in (("init", "-q", "-b", "claude/x/two"), ("config", "user.useConfigOnly", "true")):
            v.git(self.wt, *args)
        self.write(ENTRY, "# Plan\n\nStatus: building — 0 of 0 decisions answered · action plan: 2 of 4 steps done\n\n"
                          "Parts: [core](plan-core-2026-12-01.md)\n\n## Action plan\n\n%s\n%s\n"
                          "- **S3 — third** · status: not started\n- **S4 — fourth** · status: wip\n" % (DONE, OVER))
        self.write(PART, "# Core\n\nStatus: building — 0 of 0 decisions answered · built by entry S1, S3 (1 of 2 done)\n\nText.\n")
        self.write(OTHER, "# Other\n\nStatus: proposed — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n"
                          "## Action plan\n\n- **S1 — only** · status: not started\n")
        for doc in (ENTRY, OTHER):   # the Status lines as keel writes them
            self.assertEqual(v._keel_run(v._keel()[0], self.wt, None, "status", "--stamp", doc).returncode, 0)
        self.commit()

    def write(self, rel, text):
        (self.wt / rel).write_text(text, encoding="utf-8")

    def read(self, rel):
        return (self.wt / rel).read_text(encoding="utf-8")

    def commit(self):
        v.git(self.wt, "add", "-A")
        v.git(self.wt, *who(0, 0), "commit", "-qm", "docs")

    def state(self):
        return (v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "ls-files", "-s"), v.git(self.wt, "status", "--porcelain"),
                [self.read(d) for d in (ENTRY, PART, OTHER)])

    def stamp(self, *targets):
        return v.stamp_steps(self.wt, "claude/x/two", list(targets), "codex", who)

    def refused(self, kind, words, *targets):
        """The stamp stops with KIND exactly, its text holding WORDS, and the worktree, index and HEAD are as before."""
        was = self.state()
        with self.assertRaisesRegex(v.Refused, words) as got:
            self.stamp(*targets)
        self.assertIs(type(got.exception), kind)
        self.assertEqual(self.state(), was)

    @contextlib.contextmanager
    def keel(self, act):
        """keel's runs handed to ACT(real, args), which may stand in for one."""
        real = v._keel_run
        with patch.object(v, "_keel_run", side_effect=lambda exe, wt, env, *a: act(lambda: real(exe, wt, env, *a), a)):
            yield

    @contextlib.contextmanager
    def at_git(self, verb, act):
        """The first git run whose arguments hold VERB is ACT(real)'s: real() runs it, real(*args) another in its place."""
        run, left = v.git, [act]

        def git(wt, *a):
            if verb in a and left:
                return left.pop()(lambda *b: run(wt, *(who(0, 0) + list(b) if b else a)))
            return run(wt, *a)
        with patch.object(v, "git", side_effect=git):
            yield

    def test_only_unfinished_steps_are_marked_and_the_set_goes_in_one_commit(self):
        got = self.stamp((ENTRY, "S1"), (ENTRY, "S2"), (ENTRY, "S3"), (ENTRY, "S3"), (OTHER, "s1"))
        self.assertEqual(got, [(ENTRY, "S3"), (OTHER, "S1")])
        text = self.read(ENTRY)
        self.assertIn("\n%s\n%s\n" % (DONE, OVER), text)
        self.assertRegex(text, r"\*\*S3 — third\*\* · status: done \d{4}-\d\d-\d\d claude/x/two\n")
        self.assertIn("· status: wip\n", text)
        self.assertEqual(v.git(self.wt, "log", "-1", "--format=%s"), "Docs: mark S3 in %s; S1 in %s done" % (ENTRY, OTHER))
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        self.assertEqual(sorted(v.git(self.wt, "diff", "--name-only", "HEAD^").split()), sorted([ENTRY, PART, OTHER]))

    def test_an_edit_that_comes_during_the_last_lint_is_never_the_stamps(self):
        def late(run, a):
            r = run()
            if a[0] == "lint" and "status: done" in self.read(ENTRY).split("S3 — third", 1)[1].split("\n", 1)[0]:
                self.write(ENTRY, self.read(ENTRY) + "\nanother writer's line\n")
            return r
        head = v.git(self.wt, "rev-parse", "HEAD")
        with self.keel(late), self.assertRaisesRegex(v.Held, "changed after the stamp was judged; another edit came"):
            self.stamp((ENTRY, "S3"))
        self.assertIn("another writer's line", self.read(ENTRY), "the edit stands")
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)

    def test_an_edit_that_comes_during_the_first_lint_holds_before_any_write(self):
        lints = []

        def act(real, a):
            r = real()
            if a[0] == "lint" and not lints:
                lints.append(a)
                (self.wt / ENTRY).write_text(self.read(ENTRY) + "\nanother writer's line\n")
            return r
        head = v.git(self.wt, "rev-parse", "HEAD")
        with self.keel(act), self.assertRaisesRegex(v.Held, "changed before the stamp could be written"):
            self.stamp((ENTRY, "S3"))
        self.assertTrue(self.read(ENTRY).endswith("another writer's line\n"))
        self.assertIn("**S3 — third** · status: not started", self.read(ENTRY))
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)

    def test_finished_steps_alone_write_and_commit_nothing(self):
        was = self.state()
        with self.keel(lambda run, a: self.fail("keel ran: %s" % (a,))):
            self.assertEqual(self.stamp((ENTRY, "S1"), (ENTRY, "S2")), [])
            self.assertEqual(self.stamp(), [])
        self.assertEqual(self.state(), was)

    def hook(self, text):
        hook = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "hooks/pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\n" + text)
        hook.chmod(0o755)
        return hook

    def test_a_refused_commit_restores_the_set_and_a_retry_succeeds(self):
        hook = self.hook("git diff --cached --name-only > \"$0.saw\"\nexit 1\n")
        self.refused(v.Refused, "git -c failed", (ENTRY, "S3"))
        self.assertEqual(Path(str(hook) + ".saw").read_text().split(), [ENTRY, PART])
        hook.unlink()
        self.assertEqual(self.stamp((ENTRY, "S3")), [(ENTRY, "S3")])

    def test_a_failure_after_a_first_step_restores_every_doc(self):
        def second_fails(run, a):
            if a[0] == "step" and Path(a[1]).name == Path(OTHER).name:
                run()   # its half write stands when the time-out comes
                raise subprocess.TimeoutExpired("keel", 1)
            return run()
        with self.keel(second_fails):
            self.refused(v.Refused, "timed out", (ENTRY, "S3"), (OTHER, "S1"))

    def test_a_moved_head_keeps_the_evidence_and_holds(self):
        another = (*who(0, 0), "commit", "-q", "--allow-empty", "-m", "another's")
        for move, rc in ((another, 1), (another, 0), (("checkout", "-q", "-b", "claude/x/other"), 0)):
            def moves(run, a, move=move, rc=rc):
                r = run()
                if a[0] == "step":
                    v.git(self.wt, *move)
                    r.returncode = rc
                return r
            with self.subTest(move=move, rc=rc):
                with self.keel(moves), self.assertRaisesRegex(v.Held, "HEAD moved"):
                    self.stamp((ENTRY, "S3"))
                self.assertIn("claude/x/two", self.read(ENTRY))
                self.assertNotIn("Docs: mark", v.git(self.wt, "log", "--format=%s"))
                v.git(self.wt, "checkout", "-q", "HEAD", "--", ".")

    def test_a_commit_that_is_not_the_stamp_alone_holds(self):
        hook = self.hook("echo x > left.txt\n")
        with self.assertRaisesRegex(v.Held, "its commit left other files changed"):
            self.stamp((ENTRY, "S3"))
        hook.unlink()
        (self.wt / "left.txt").unlink()

        def raced(real):
            real("update-ref", "HEAD", real("commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "another's"))
            return real()
        with self.at_git("commit", raced), self.assertRaisesRegex(v.Held, "not the stamp alone"):
            self.stamp((OTHER, "S1"))

    def test_a_commit_holding_more_or_less_than_the_stamp_holds(self):
        first = v.git(self.wt, "rev-parse", "HEAD")
        for text in ("echo x > extra.py; git add extra.py\n",
                     "sed 's/status: wip/status: done/' %s > t && cat t > %s && rm t && git add %s\n" % (ENTRY, ENTRY, ENTRY)):
            hook = self.hook(text)
            with self.subTest(text), self.assertRaisesRegex(v.Held, "not the stamp alone"):
                self.stamp((ENTRY, "S3"))
            hook.unlink()
            v.git(self.wt, "reset", "-q", "--hard", first)
        v.git(self.wt, "update-index", "--assume-unchanged", ENTRY)   # as HEAD holds it, but `git add` passes it by
        with self.assertRaisesRegex(v.Held, "not the stamp alone"):
            self.stamp((ENTRY, "S3"))

    def test_a_commit_that_cannot_be_read_back_holds(self):
        def fails(_real):
            raise v.Refused("git rev-parse failed")
        with self.at_git("HEAD^", fails), self.assertRaisesRegex(v.Held, "committed, but it could not be read back"):
            self.stamp((ENTRY, "S3"))

    def test_a_host_without_keel_holds(self):
        with patch.object(v.common, "tool", return_value=None), patch.object(v, "HERE", self.wt / "a/b"):
            for call in (lambda: self.stamp((ENTRY, "S3")), lambda: v.stamp_targets(self.wt, "Task: tidy\n")):
                with self.assertRaisesRegex(v.Held, "keel is not here"):
                    call()

    def test_a_step_with_no_status_field_is_unfinished(self):
        self.write(OTHER, self.read(OTHER).replace(" · status: not started", ""))
        self.commit()
        self.assertEqual(self.stamp((OTHER, "S1")), [(OTHER, "S1")])
        self.assertIn("· status: done ", self.read(OTHER))

    def test_a_stop_stays_a_stop_and_another_file_left_holds(self):
        def stops(run, a):
            if a[0] == "step":
                run()
                raise v.Refused("launcher stopped by signal 15")
            return run()
        with self.keel(stops):
            self.refused(v.Refused, "^launcher stopped by signal 15$", (ENTRY, "S3"))

        def strays(run, a):
            if a[0] == "step":
                self.write("docs/stray.md", "x\n")
            return run()
        was = self.read(ENTRY)
        with self.keel(strays), self.assertRaisesRegex(v.Held, "other files changed; the worktree is not as it was"):
            self.stamp((ENTRY, "S3"))
        self.assertEqual((self.read(ENTRY), self.read("docs/stray.md")), (was, "x\n"))

    def test_a_stop_in_any_window_keeps_its_words(self):
        def stop(_real):
            raise v.Refused("launcher stopped by signal 15")
        with self.at_git("hash-object", stop):
            self.refused(v.Refused, "^launcher stopped by signal 15$", (ENTRY, "S3"))
        hook = self.hook("exit 1\n")
        with self.at_git("reset", stop):   # the undo of a refused commit starts over
            self.refused(v.Refused, "^launcher stopped by signal 15$", (ENTRY, "S3"))
        hook.unlink()

        def strays(_real):
            self.write("docs/stray.md", "x\n")
            stop(_real)
        with self.at_git("commit", strays), self.assertRaisesRegex(
                v.Refused, "^launcher stopped by signal 15; the worktree is not as it was$") as got:
            self.stamp((ENTRY, "S3"))
        self.assertIs(type(got.exception), v.Refused)

    def test_a_tracked_doc_in_an_ignored_folder_is_stamped(self):
        self.write(".gitignore", "docs/\n")
        self.commit()
        self.assertEqual(self.stamp((ENTRY, "S3")), [(ENTRY, "S3")])

    def test_a_status_or_a_doc_keel_does_not_know_holds(self):
        self.write(ENTRY, self.read(ENTRY).replace("status: not started", "status: built 2026-12-02 claude/x/one")
                   .replace("## Action plan", "[notes](plan-notes-2026-12-01.md)\n\n## Action plan"))
        self.write("docs/plan-notes-2026-12-01.md", "# Notes\n\n## Action plan\n\n- **S1 — n** · status: not started\n")
        self.commit()
        self.refused(v.Lasting, "the status of S3 does not read", (ENTRY, "S3"))
        self.refused(v.Lasting, "no part of its Course set", ("docs/plan-notes-2026-12-01.md", "S1"))

    def test_an_edit_beyond_the_step_is_refused(self):
        def rewrites(run, a):
            r = run()
            if a[0] == "step":
                self.write(ENTRY, self.read(ENTRY).replace("kept  as", "kept as"))
            return r
        with self.keel(rewrites):
            self.refused(v.Refused, "more than its steps", (ENTRY, "S3"))

    def test_an_old_lint_error_may_stay_and_a_new_one_refuses(self):
        bad = "> **Void.** no item\n"
        self.write(ENTRY, self.read(ENTRY).replace("## Action plan", bad + "\n## Action plan"))
        self.commit()
        exe, _ = v._keel()
        self.assertEqual(v._keel_run(exe, self.wt, None, "lint", ENTRY).returncode, 1)

        def adds(text):
            def act(run, a):
                r = run()
                if a[0] == "step":
                    self.write(ENTRY, self.read(ENTRY).replace(bad, text))
                return r
            return act
        with self.keel(adds(bad + "\n" + bad)):   # the same words a second time are a new complaint
            self.refused(v.Refused, "keel lint complains of the stamp", (ENTRY, "S3"))
        with self.keel(adds("\n\n" + bad)):       # the same complaint on another line is not
            self.assertEqual(self.stamp((ENTRY, "S3")), [(ENTRY, "S3")])

    def test_a_lint_run_that_does_not_read_refuses(self):
        for out, rc in (("", 1), ("", 0), ("%s: no findings\n" % (self.wt / ENTRY), 0), (None, 2)):
            def torn(run, a, out=out, rc=rc):
                r = run()
                if a[0] == "lint":
                    r.returncode, r.stdout = rc, r.stdout if out is None else out
                return r
            with self.subTest(out=out, rc=rc), self.keel(torn):
                self.refused(v.Refused, "keel lint did not read", (ENTRY, "S3"))

    def test_a_worktree_or_doc_that_is_not_as_committed_holds_before_any_write(self):
        self.refused(v.Lasting, "lists no S9", (ENTRY, "S9"))
        self.refused(v.Lasting, "no plain file", ("docs/none-2026-12-01.md", "S1"))
        self.refused(v.Lasting, "no plain file", ("../out.md", "S1"))
        self.write("new.txt", "x\n")
        self.refused(v.Held, "clean worktree", (ENTRY, "S3"))
        (self.wt / "new.txt").unlink()
        v.git(self.wt, "update-index", "--assume-unchanged", ENTRY)   # git status stays quiet about this edit
        self.write(ENTRY, self.read(ENTRY).replace("not started", "done"))
        self.refused(v.Held, "not as HEAD holds it", (ENTRY, "S3"))

    def test_a_set_member_that_is_a_link_holds(self):
        out = self.wt.parent / "core.md"
        (self.wt / PART).rename(out)
        os.symlink(out, self.wt / PART)
        self.commit()
        self.refused(v.Lasting, "no plain file", (ENTRY, "S3"))

    def test_the_briefs_targets_or_a_hold(self):
        self.assertEqual(v.stamp_targets(self.wt, "Steps: S1, S3 of %s\n" % ENTRY), [(ENTRY, "S1"), (ENTRY, "S3")])
        self.assertEqual(v.stamp_targets(self.wt, "Task: tidy up\n"), [])
        for text in ("Steps: S9 of %s\n" % ENTRY, "Steps: S1 of docs/none.md\n", "Steps: S1 of ../../x.md\n"):
            with self.subTest(text), self.assertRaises(v.Held):
                v.stamp_targets(self.wt, text)
        far = self.wt.parent / "far"
        (far / "docs").mkdir(parents=True)
        v.git(far, "init", "-q")
        (far / ENTRY).write_text(self.read(ENTRY), encoding="utf-8")
        self.assertEqual(v.stamp_targets(self.wt, "Steps: S1 of %s\n" % (far / ENTRY)), [])

#!/usr/bin/env python3
"""queue-no-eat S14: remedy.py's judge (D4-A) on a seeded conflict's merges, with remedy_stub.py for the CLI, behind
the real writes wall (Landlock on Linux, the seatbelt on macOS). test_vendor.sh runs it.

    python3 test_remedy.py

The judge reads three diffs (against the merge base, but for a path only one side changed) from a bare view of its own (none of the repo's replace refs,
attributes or grafts steer them), in an empty folder, told nothing of the resolver; only `pass` with both sides kept
passes; `fail`, `unsure`, a reply whose last line is no verdict, a pass that loses a side and diffs past its cap, whole
and scoped to the paths the merge decided, hold; a CLI that gave no result, or a merge it could not read, is no verdict
(exit 5, the host's). It asks on the login it is handed, every inherited credential dropped. The merge it reads may be a commit no ref holds (run-vendor's
commit-tree of the staged merge). The pairing of resolver and judge per row is run-vendor's (test_vendor.py)."""
import base64
import difflib
import errno
import functools
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REMEDY, STUB = HERE.parent / "bin" / "remedy.py", HERE / "remedy_stub.py"


class Judge(unittest.TestCase):
    def setUp(self):
        t = tempfile.mkdtemp(prefix="test-remedy.")
        self.addCleanup(shutil.rmtree, t, True)
        self.t = Path(os.path.realpath(t))
        gcfg = self.t / "gitconfig"
        gcfg.write_text("[user]\n\tname = seed\n\temail = seed@example.invalid\n[init]\n\tdefaultBranch = main\n"
                        "[advice]\n\tgraftFileDeprecated = false\n")
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE", "ANTHROPIC_", "DISPATCH_", "REGATTA_UNATTENDED", "REGATTA_WORKTREE",
                                         "STUB_"))}
        (self.t / "hm").mkdir()
        (self.t / "cfg").mkdir()
        self.env.update(HOME=str(self.t / "hm"), REGATTA_CONFIG=str(self.t / "cfg"), GIT_CONFIG_GLOBAL=str(gcfg),
                        GIT_CONFIG_NOSYSTEM="1", REMEDY_CLAUDE=str(STUB), PYTHONDONTWRITEBYTECODE="1")
        self.src = self.t / "src"
        self.src.mkdir()
        self.g("init", "-q", "-b", "main")
        (self.src / "notes.txt").write_text("base line\n")
        self.g("add", "-A"); self.g("commit", "-q", "-m", "base")
        self.g("checkout", "-q", "-b", "topic")
        (self.src / "notes.txt").write_text("base line\nbranch line\n")
        self.g("commit", "-qam", "the branch's work")
        self.g("checkout", "-q", "main")
        (self.src / "notes.txt").write_text("base line\nmain line\n")
        self.g("commit", "-qam", "main moves")
        self.main = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "topic")
        self.tip = self.g("rev-parse", "HEAD")

    def g(self, *a):
        return subprocess.run(["git", "-C", str(self.src), *a], check=True, capture_output=True, text=True,
                              env=self.env).stdout.strip()

    def merge_of(self, text):
        """A merge of main into the branch whose notes.txt reads TEXT, as a commit no ref holds (commit-tree), as
        run-vendor's launcher makes it before the judge reads it."""
        blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=text,
                              capture_output=True, text=True, check=True, env=self.env).stdout.strip()
        idx = self.t / "idx"
        e = dict(self.env, GIT_INDEX_FILE=str(idx))
        subprocess.run(["git", "-C", str(self.src), "read-tree", self.tip], check=True, env=e)
        subprocess.run(["git", "-C", str(self.src), "update-index", "--cacheinfo", "100644,%s,notes.txt" % blob],
                       check=True, env=e)
        tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], capture_output=True, text=True, check=True,
                              env=e).stdout.strip()
        idx.unlink()
        return self.g("commit-tree", tree, "-p", self.tip, "-p", self.main, "-m", "the merge")

    def judge(self, merge, judge="pass", *more, **env):
        r = subprocess.run([sys.executable, str(REMEDY), "judge", str(self.src), "--main", self.main, "--branch-tip",
                            self.tip, "--merge", merge, "--scratch", str(self.t / ("j-" + judge)), *more],
                           capture_output=True, text=True, env=dict(self.env, STUB_JUDGE=judge, **env), timeout=120)
        self.assertIn(r.returncode, (0, 3, 5), r.stderr[-800:])
        out = json.loads(r.stdout)
        self.assertEqual(out["verdict"] == "pass", r.returncode == 0, out)
        return r.returncode, out

    def test_a_merge_that_keeps_both_sides_passes(self):
        rc, out = self.judge(self.merge_of("base line\nbranch line\nmain line\n"))
        self.assertEqual((rc, out["verdict"], out["main"], out["branch"]), (0, "pass", "kept", "kept"), out)
        self.assertEqual(out["model"], "opus")

    def test_an_ours_merge_fails(self):
        # S13's controls: `-s ours` throws main away and passes every check; the judge reads main's line gone
        self.g("merge", "-q", "-s", "ours", "--no-edit", self.main)
        rc, out = self.judge(self.g("rev-parse", "HEAD"))
        self.assertEqual((rc, out["verdict"]), (3, "fail"), out)

    # remedy-wall S1: main plays the builder's snapshot, one commit on the merge base
    def test_a_repaired_snapshot_is_judged_on_a_question_of_its_own(self):
        good, dropped = self.merge_of("base line\nbranch line\nmain line\nrepair\n"), self.merge_of("base line\nbranch line\n")
        for merge, want in ((good, (0, "pass", "kept")), (dropped, (3, "fail", "lost"))):
            rc, out = self.judge(merge, "sandbox", "--question", "sandbox")
            self.assertEqual((rc, out["verdict"], out["main"]), want, out)
        self.assertEqual(self.judge(good, "sandbox")[1]["verdict"], "fail", "the merge's question, where none is named")
        rc, out = self.judge(good, "merge-keys", "--question", "sandbox")
        self.assertEqual((rc, out["verdict"], out["main"], out["no_result"]), (3, "unsure", None, False), out)

    def test_each_question_reads_its_own_side_keys_and_nothing_less_passes(self):
        def line(**said):
            return json.dumps(dict({"branch": "kept", "verdict": "pass"}, **said))
        cases = [("sandbox", line(work="kept"), ["pass", "kept"]), ("sandbox", line(work="lost"), ["unsure", "lost"]),
                 ("sandbox", line(work="unsure"), ["unsure", "unsure"]), ("sandbox", line(work=["kept"]), ["unsure", None]),
                 ("sandbox", line(main="kept"), ["unsure", None]), ("sandbox", line(work="kept", main="lost"), ["unsure", None]),
                 ("sandbox", line(work="kept", branch="lost"), ["unsure", "kept"]), ("sandbox", line(), ["unsure", None]),
                 ("sandbox", line(work="kept", verdict="fail"), ["fail", "kept"]), ("sandbox", "", ["unsure", None]),
                 ("merge", line(main="kept"), ["pass", "kept"]), ("merge", line(work="kept"), ["unsure", None])]
        got = self.sizing("print(json.dumps([[v, said.get('main')] for v, said in (remedy.verdict_of(r, q) for q, r, _ in %r)]))"
                          % cases)
        self.assertEqual(got, [want for *_, want in cases])

    def test_every_scope_asks_its_question_up_to_the_caps_very_edge(self):
        # read at each prompt's exact size, then one less, down every scope: f0-f2 hold a block both sides rewrote and a
        # long one of the snapshot's that the result carries; the branch alone changed far.txt, and near.txt, which the
        # result edits further
        def text(block, last):
            return "head\n" + block + "".join("mid %d\n" % i for i in range(12)) + last + "tail\n"
        names, far = ["f%d.txt" % k for k in range(3)], "far away\n" * 900
        def tree(block, last, near, *more, parent):
            return self.merge_files({**{p: text(block(k), last(k)) for k, p in enumerate(names)}, "near.txt": near, **dict(more)},
                                    parent=parent)
        long = lambda k: self.side("LONG", k, 60)   # noqa: E731
        main, topic = (lambda k: self.side("MAIN", k, 8)), (lambda k: self.side("BRANCH", k, 8))
        base = tree(lambda k: "block\n", lambda k: "last\n", "near\n", parent=self.main + "~1")
        work = tree(main, long, "near\n", parent=base)
        self.main = self.g("commit-tree", work + "^{tree}", "-p", base, "-m", "snapshot")
        branch = tree(topic, lambda k: "last\n", "near\nbranch\n", ("far.txt", far), parent=base)
        self.tip = self.g("commit-tree", branch + "^{tree}", "-p", base, "-m", "branch")
        result = tree(lambda k: main(k) + topic(k), long, "near\nbranch\nmore\n", ("far.txt", far), parent=base)
        rows, merge_words = self.sizing(
            "out = []\n"
            "for q in ('merge', 'sandbox'):\n"
            "  cap = 10**6\n"
            "  while True:\n"
            "    try: ps = remedy.pieces(repo, main, tip, %r, scratch, caps=[remedy.chars_cap(cap)], question=q)\n"
            "    except remedy.TooLarge: break\n"
            "    texts = [remedy.prompt_for(p.three, p.scope, q) for p in ps]\n"
            "    out.append([q, cap, [str(p.scope) for p in ps], texts]); cap = max(map(len, texts)) - 1\n"
            "print(json.dumps([out, {str(k): t %% ('', '', '') for k, t in remedy.TEMPLATES.items()}]))" % result)
        for q, first, side in (("merge", "You judge one git merge.", "MAIN"), ("sandbox", "You judge one repaired build.", "WORK")):
            mine = [r for r in rows if r[0] == q]
            self.assertEqual({s for r in mine for s in r[2]}, set(merge_words), [r[1:3] for r in mine])
            for _q, cap, scopes, texts in mine:
                self.assertLessEqual(max(map(len, texts)), cap)
                for scope, shown in zip(scopes, texts):
                    self.assertTrue(shown.startswith(first) and "\n=== %s ===\n" % side in shown, shown[:300])
                    self.assertEqual("judged in pieces" in shown, scope.startswith("piece"))
                    if q == "merge":
                        self.assertTrue(shown.startswith(merge_words[scope].partition("=== MAIN ===")[0]))
        one_sided = [q for q in ("merge", "sandbox") if any("One-sided path \"near.txt\"" in t for r in rows if r[0] == q for t in r[3])]
        self.assertEqual(one_sided, ["merge"], "a snapshot's every diff is against the commit the builder worked from")

    def test_every_sandbox_template_says_what_it_leaves_out(self):
        got = self.sizing("print(json.dumps([{str(k): remedy.prompt_for(('AA', 'BB', 'CC'), k, q) for k in remedy.TEMPLATES} "
                          "for q in ('merge', 'sandbox')]))")
        for texts, side in zip(got, ("MAIN", "WORK")):
            heads = {k: t.partition("=== %s ===\nAA" % side)[0] for k, t in texts.items()}
            self.assertEqual(len(set(heads.values())), 5, "a scope whose note was not put in")
            self.assertTrue(all(h.startswith(texts["False"][:40]) for h in heads.values()))

    def test_the_sandbox_question_reads_the_snapshots_whole_list_the_commands_too(self):
        # a rename is two names, a name that is no ASCII is one, and the result's own stray edit is read beside them
        self.g("checkout", "-q", "-b", "snap-base", "main~1")
        (self.src / "old.txt").write_text("".join("row %d\n" % i for i in range(30)))
        self.g("add", "-A"); self.g("commit", "-qm", "the builder's base")
        self.g("branch", "-f", "topic2")
        self.g("mv", "old.txt", "new.txt"); (self.src / "caf\u00e9.txt").write_text("work\n")
        self.g("add", "-A"); self.g("commit", "-qm", "snapshot")
        self.main, self.tip = self.g("rev-parse", "HEAD"), self.g("rev-parse", "topic2")
        result = self.merge_files({"stray.txt": "x\n"}, parent=self.main)
        want = sorted(["old.txt", "new.txt", "caf\u00e9.txt", "stray.txt"])
        got = self.sizing("seen = []; real = remedy.plan\n"
                          "remedy.plan = lambda g, base, t, paths, *a, **k: (seen.append(paths), real(g, base, t, paths, *a, **k))[1]\n"
                          "remedy.CLAUDE_CAP = remedy.chars_cap(10)\n"
                          "remedy.judge.__defaults__ = tuple(remedy.CLAUDE_CAP if isinstance(d, tuple) and len(d) == 2 else d "
                          "for d in remedy.judge.__defaults__)\n"
                          "import io, contextlib\n"
                          "for q in ('sandbox', 'merge'):\n"
                          "  with contextlib.redirect_stdout(io.StringIO()):\n"
                          "    remedy.main(['judge', repo, '--main', main, '--branch-tip', tip, '--merge', %r, '--question', q])\n"
                          "print(json.dumps(seen))" % result)
        self.assertEqual(got, [want, ["stray.txt"]], "the merge's question reads what the merge decided alone")

    def test_a_snapshot_that_is_not_one_commit_on_the_merge_base_holds_unasked(self):
        merge = self.merge_of("base line\nbranch line\nmain line\n")
        tree, base = self.main + "^{tree}", self.main + "~1"
        two = self.g("commit-tree", tree, "-p", self.main, "-m", "a builder's commit under it")
        both = self.g("commit-tree", tree, "-p", base, "-p", self.g("commit-tree", tree, "-p", base, "-m", "x"), "-m", "two parents")
        for snap in (two, both):
            self.main = snap
            rc, out = self.judge(merge, "sandbox", "--question", "sandbox")
            self.assertEqual((rc, out["verdict"], out["no_result"]), (3, "unsure", False), out)
            self.assertIn("is not one commit on the merge base", out["why"])
            self.assertNotIn("cost_usd", out, "no model was asked")

    def test_the_sandbox_size_check_counts_a_result_that_repeats_the_work(self):
        # one new file of WORK, no branch change: the merge's stand-in for the result is the empty side, the sandbox's WORK
        base = self.g("rev-parse", self.main + "~1")
        self.tip = base
        self.main = self.merge_files({"new.txt": self.side("WORK", 0, 100)}, parent=base)
        self.main = self.g("commit-tree", self.main + "^{tree}", "-p", base, "-m", "snapshot")
        one = len(self.g("diff", base, self.main))
        got = self.sizing("print(json.dumps([bool(remedy.sized(repo, main, tip, ['new.txt'], [remedy.chars_cap("
                          "len(remedy.QUESTIONS[q]['piece-hunks'] %% ('', '', '')) + room)], q)[0]) "
                          "for q in ('merge', 'sandbox') for room in (%d, %d)]))" % (one * 3 // 2, one * 5 // 2))
        self.assertEqual(got, [False, False, True, False])

    def test_what_the_judge_does_not_pass_holds(self):
        merge = self.merge_of("base line\nbranch line\nmain line\n")
        for mode, verdict in (("fail", "fail"), ("pass-lost", "unsure"), ("quoted", "unsure"), ("none", "unsure")):
            rc, out = self.judge(merge, mode)
            self.assertEqual((rc, out["verdict"]), (3, verdict), (mode, out))

    def test_a_cli_with_no_result_is_no_verdict(self):
        # a logged-out login, an API error: the host's, never the merge's word (run-vendor's MergeJudgeLost)
        rc, out = self.judge(self.merge_of("base line\nbranch line\nmain line\n"), "crash")
        self.assertEqual((rc, out["verdict"], out["no_result"]), (5, "unsure", True), out)
        self.assertRegex(out["why"], r"1.*not logged in", "its exit and its own words, never an empty answer's")

    def test_the_view_ignores_the_repo_s_replace_refs_and_attributes(self):
        # the resolver could write the repo's git dir: a replace ref hiding main's change, a `-diff` attribute hiding
        # the merge's text; the judge's bare view borrows objects only
        fake = self.g("commit-tree", self.g("rev-parse", self.main + "~1^{tree}"), "-p", self.main + "~1", "-m", "x")
        self.g("replace", self.main, fake)
        info = self.src / ".git" / "info"
        info.mkdir(exist_ok=True)
        (info / "attributes").write_text("* -diff\n")
        (info / "grafts").write_text("%s\n" % self.main)
        rc, out = self.judge(self.merge_of("base line\nbranch line\nmain line\n"))
        self.assertEqual((rc, out["verdict"]), (0, "pass"), out)

    def test_a_diff_that_is_not_utf8_is_no_crash(self):
        self.g("checkout", "-q", "main")
        (self.src / "latin.txt").write_bytes(b"caf\xe9\n")
        self.g("add", "latin.txt"); self.g("commit", "-q", "-m", "a Latin-1 file")
        self.main = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "topic")
        self.g("merge", "-q", "--no-edit", "-X", "theirs", self.main)
        merge = self.g("rev-parse", "HEAD")
        self.assertIn(self.judge(merge)[0], (0, 3))

    def merged(self, notes):
        """The branch's real merge of main (conflicted on notes.txt), resolved to NOTES and committed."""
        self.g("checkout", "-q", "topic")
        subprocess.run(["git", "-C", str(self.src), "merge", "-q", "--no-edit", self.main], capture_output=True,
                       env=self.env)   # stops on notes.txt's conflict
        (self.src / "notes.txt").write_text(notes)
        self.g("add", "-A"); self.g("commit", "-q", "--no-edit")
        return self.g("rev-parse", "HEAD")

    def grow(self, branch, path, word):
        self.g("checkout", "-q", branch)
        f = self.src / path
        f.write_text((f.read_text() if f.exists() else "") + "".join("%s line %d of a long change\n" % (word, i)
                                                                    for i in range(3300)))
        self.g("add", "-A"); self.g("commit", "-q", "-m", "%s grows" % branch)
        return self.g("rev-parse", "HEAD")

    def test_main_moving_much_outside_the_conflict_is_judged_on_what_the_merge_decided(self):
        # fix round 2, finding 1: the cap reads the diffs scoped to the paths the merge decided, so main's large change
        # to a path no conflict touched (taken as main has it) never makes a merge unjudgeable
        self.main = self.grow("main", "big.txt", "main")
        rc, out = self.judge(self.merged("base line\nbranch line\nmain line\n"))
        self.assertEqual((rc, out["verdict"], out["scoped"]), (0, "pass", True), out)

    def test_diffs_past_the_cap_even_scoped_are_asked_of_no_model(self):
        # both sides changed notes.txt by about 100,000 characters each: the merge decided it, so no scope trims it
        self.main = self.grow("main", "notes.txt", "main")
        self.tip = self.grow("topic", "notes.txt", "branch")
        both = (self.src / "notes.txt").read_text() + self.g("show", self.main + ":notes.txt") + "\n"
        rc, out = self.judge(self.merged(both))
        self.assertEqual((rc, out["verdict"], out["no_result"]), (3, "unsure", False), out)
        self.assertIn("too large to judge", out["why"])
        self.assertNotIn("cost_usd", out, "no model was asked")

    def sizing(self, code, **env):
        """Read the real preflight/prompt builders in the fixture's environment, without a model turn."""
        setup = ("import json, sys; sys.path.insert(0, %r); import remedy, vendorlib as v; "
                 "repo=%r; main=%r; tip=%r; scratch=%r; " % (
                     str(REMEDY.parent), str(self.src), self.main, self.tip, str(self.t)))
        r = subprocess.run([sys.executable, "-c", setup + code], capture_output=True, text=True,
                           env=dict(self.env, **env), timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_small_edit_on_a_long_line_fits_every_judge(self):
        # Three hunks, including an 8 KB line beside two long unchanged context lines. Ordinary unified
        # diffs repeat it for each side; the judge and preflight must both use the compact character edits.
        base = "first base\n" + "context\n" * 20 + "a" * 4100 + " base " + "b" * 4100 + "\n"
        base += "unchanged " + "c" * 8200 + "\nunchanged " + "d" * 8200 + "\n"
        base += "context\n" * 20 + "last base\n"
        self.long_edits_fit(base)

    def test_small_edits_at_both_ends_of_a_repetitive_long_line_fit(self):
        self.long_edits_fit("base " + ", ".join(["'endpoint'"] * 2100) + " base\n")

    def test_three_repetitive_long_line_hunks_fit(self):
        line = "base " + ", ".join(["'endpoint'"] * 750) + " base\n"
        self.long_edits_fit((line + "context\n" * 20) * 3)

    def test_a_small_edit_on_a_long_last_line_with_no_newline_fits(self):
        # finish review: git's "\ No newline at end of file" sits between the - and + sides; the block must stay paired
        self.long_edits_fit('{"a": "' + "x" * 40000 + '", "k": "base"}')

    def long_edits_fit(self, base):
        self.g("checkout", "-q", "-b", "long-base", "main~1")
        (self.src / "notes.txt").write_text(base)
        self.g("commit", "-qam", "long base")
        self.g("checkout", "-q", "-b", "long-main")
        (self.src / "notes.txt").write_text(base.replace("base", "MAIN_INTENT"))
        self.g("commit", "-qam", "main edits")
        self.main = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "-b", "long-topic", "long-base")
        (self.src / "notes.txt").write_text(base.replace("base", "TOPIC_INTENT"))
        self.g("commit", "-qam", "branch edits")
        self.tip = self.g("rev-parse", "HEAD")
        merge = self.merge_of(base.replace("base", "MAIN_INTENT TOPIC_INTENT"))
        out = self.sizing(
            "out=[]; "
            "exec(\"for cap in (v.prompt_cap('codex'), v.prompt_cap('antigravity'), remedy.CLAUDE_CAP):\\n"
            " why=remedy.too_large(repo, main, tip, ['notes.txt'], cap)\\n"
            " three, part=remedy.diffs(repo, main, tip, %r, scratch, ['notes.txt'], cap)\\n"
            " prompt=(remedy.SCOPED_PROMPT if part else remedy.JUDGE_PROMPT) %% tuple(three)\\n"
            " out.append([why, cap[1](prompt), prompt])\"); print(json.dumps(out))" % merge)
        for why, fits, prompt in out:
            self.assertIsNone(why)
            self.assertTrue(fits)
            self.assertIn("MAIN_INTENT", prompt)
            self.assertIn("TOPIC_INTENT", prompt)
        self.assertIn("unchanged characters omitted]", out[0][2])
        self.assertLess(len(out[0][2]), 10000)

    def test_ref_names_and_shas_get_the_same_oversize_refusal(self):
        self.main = self.grow("main", "notes.txt", "main")
        self.tip = self.grow("topic", "notes.txt", "branch")
        out = self.sizing("cap=v.prompt_cap('antigravity'); print(json.dumps(["
                          "remedy.too_large(repo, main, tip, ['notes.txt'], cap), "
                          "remedy.too_large(repo, 'main', 'topic', ['notes.txt'], cap)]))")
        self.assertIsNotNone(out[0])
        self.assertEqual(*out)
        self.assertIn("> 65536 chars", out[0])
        self.assertIn("files 1, both 1", out[0])

    def test_compact_diffs_keep_long_changed_content_and_both_changed_paths(self):
        self.main = self.grow("main", "other.txt", "main")
        self.tip = self.grow("topic", "other.txt", "branch")
        out = self.sizing("print(json.dumps(remedy.too_large(repo, main, tip, ['notes.txt'], "
                          "v.prompt_cap('codex'))))")
        self.assertIn("files 1, both 2", out)
        self.assertIn("other.txt", out, "a nonconflicted path both changed still counts")
        # A novel long line is an edit, never unchanged context to abbreviate.
        self.g("checkout", "-q", "main")
        (self.src / "novel.txt").write_text("x" * 70000 + "\n")
        self.g("add", "novel.txt"); self.g("commit", "-qm", "novel long line")
        self.main = self.g("rev-parse", "HEAD")
        out = self.sizing("base=remedy.git(repo, 'merge-base', main, tip); "
                          "print(json.dumps(remedy.compact(remedy.scoped(repo, base, (main,), ['novel.txt']))[0]))")
        self.assertIn("x" * 70000, out)

    def test_compact_diffs_keep_newline_only_edits(self):
        self.g("checkout", "-q", "main")
        (self.src / "notes.txt").write_text("base line main line\n")
        self.g("commit", "-qam", "join lines")
        self.main = self.g("rev-parse", "HEAD")
        out = self.sizing("old=remedy.git(repo, 'rev-parse', main+'~1'); "
                          "print(json.dumps(remedy.compact(remedy.scoped(repo, old, (main,), ['notes.txt']))[0]))")
        self.assertIn('-"\\n"', out)
        self.assertIn('+" "', out)

    def test_character_edits_preserve_both_inputs_across_window_boundaries(self):
        out = self.sizing(
            "pairs=[('', 'x'*3000), ('x'*3000, ''), "
            "('a'*4500+'old'+'b'*4500, 'A'+'a'*4500+'new'+'b'*4500+'B'), "
            "('line\\n'*1500, 'line '*1500), "
            "('prefix'+'xy'*3000+'suffix', 'prefix'+'z'*2500+'xy'*3000+'SUFFIX')]; "
            "print(json.dumps([[old, new, list(remedy.character_edits(old, new))] for old, new in pairs]))")
        for old, new, edits in out:
            self.assertEqual(''.join(removed for _, removed, _ in edits), old)
            self.assertEqual(''.join(added for _, _, added in edits), new)
            for tag, removed, added in edits:
                if tag == 'equal':
                    self.assertEqual(removed, added)

    def merge_file(self, path, data, mode="100644"):
        """A merge commit (no ref) on top of self.tip and self.main with PATH set to DATA (str or bytes)."""
        raw = data.encode("utf-8") if isinstance(data, str) else data
        blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=raw,
                              capture_output=True, check=True, env=self.env).stdout.decode().strip()
        idx = self.t / "idx"
        e = dict(self.env, GIT_INDEX_FILE=str(idx))
        subprocess.run(["git", "-C", str(self.src), "read-tree", self.tip], check=True, env=e)
        subprocess.run(["git", "-C", str(self.src), "update-index", "--add", "--cacheinfo",
                        "%s,%s,%s" % (mode, blob, path)], check=True, env=e)
        tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], capture_output=True, text=True, check=True,
                              env=e).stdout.strip()
        idx.unlink()
        return self.g("commit-tree", tree, "-p", self.tip, "-p", self.main, "-m", "the merge")

    def seed_large_two_hunk_conflict(self, *, long_conflict=False, extra_conflict_lines=0, main_exec=False):
        """A 20,000-line file with many non-conflicting edits on each side (past every judge's path-scoped cap)
        and a two-hunk conflict at lines 4000 and 16000."""
        n = 20000
        base = ["line %05d: steady shared payload for large file fixture\n" % i for i in range(n)]
        if long_conflict:
            base[4000] = "prefix " + "x" * 20000 + " basetarget " + "y" * 20000 + "\n"
        self.g("checkout", "-q", "-b", "huge-base", "main~1")
        (self.src / "big.py").write_text("".join(base))
        self.g("add", "big.py"); self.g("commit", "-q", "-m", "huge base")

        main_lines = list(base)
        branch_lines = list(base)
        merge_lines = list(base)
        # 60 non-conflicting 12-line hunks per side (> 55 KB per side, > 220 KB across main + branch + merge)
        for k in range(60):
            mi = 100 + k * 320
            if mi not in (4000, 16000):
                block = "".join("main_only_%02d_%02d: %s\n" % (k, j, "m" * 55) for j in range(12))
                main_lines[mi] = block
                merge_lines[mi] = block
            bi = 260 + k * 320
            if bi not in (4000, 16000):
                block = "".join("branch_only_%02d_%02d: %s\n" % (k, j, "b" * 55) for j in range(12))
                branch_lines[bi] = block
                merge_lines[bi] = block

        # Two conflicted hunks at lines 4000 and 16000
        if long_conflict:
            main_lines[4000] = base[4000].replace("basetarget", "MAIN_HUNK_1")
            branch_lines[4000] = base[4000].replace("basetarget", "BRANCH_HUNK_1")
            merge_lines[4000] = base[4000].replace("basetarget", "MAIN_HUNK_1 BRANCH_HUNK_1")
        else:
            extra_m = "".join("main_huge_%d: %s\n" % (j, "M" * 60) for j in range(extra_conflict_lines))
            extra_b = "".join("branch_huge_%d: %s\n" % (j, "B" * 60) for j in range(extra_conflict_lines))
            main_lines[4000] = "main line\nMAIN_HUNK_1\n" + extra_m
            branch_lines[4000] = "branch line\nBRANCH_HUNK_1\n" + extra_b
            merge_lines[4000] = "main line\nMAIN_HUNK_1\n" + extra_m + "branch line\nBRANCH_HUNK_1\n" + extra_b

        main_lines[16000] = "MAIN_HUNK_2\n"
        branch_lines[16000] = "BRANCH_HUNK_2\n"
        merge_lines[16000] = "MAIN_HUNK_2\nBRANCH_HUNK_2\n"

        self.g("checkout", "-q", "-b", "huge-main")
        (self.src / "big.py").write_text("".join(main_lines))
        if main_exec:
            (self.src / "big.py").chmod(0o755)
        self.g("commit", "-qam", "main edits big.py")
        self.main = self.g("rev-parse", "HEAD")

        self.g("checkout", "-q", "-b", "huge-topic", "huge-base")
        (self.src / "big.py").write_text("".join(branch_lines))
        self.g("commit", "-qam", "branch edits big.py")
        self.tip = self.g("rev-parse", "HEAD")
        return base, main_lines, branch_lines, merge_lines

    def test_a_two_hunk_conflict_in_a_large_file_is_judged_on_decided_hunks(self):
        # merge-judge-hunks (bug 3157): a 20,000-line file with many non-conflicting edits per side exceeds every
        # judge's cap even path-scoped and compacted, but hunk-scoping to the two conflicted hunks fits every judge.
        _base, _main_l, _branch_l, merge_lines = self.seed_large_two_hunk_conflict()
        merge = self.merge_file("big.py", "".join(merge_lines))
        out = self.sizing(
            "base=remedy.git(repo, 'merge-base', tip, main)\n"
            "raw=remedy.scoped(repo, base, (main, tip, %r), ['big.py'])\n"
            "raw_c=remedy.compact(raw)\n"
            "res=[]\n"
            "for cap in (v.prompt_cap('codex'), v.prompt_cap('antigravity'), remedy.CLAUDE_CAP):\n"
            "  path_fits=cap[1](remedy.SCOPED_PROMPT %% tuple(raw)) or cap[1](remedy.SCOPED_PROMPT %% tuple(raw_c))\n"
            "  why=remedy.too_large(repo, main, tip, ['big.py'], cap)\n"
            "  three, scope=remedy.diffs(repo, main, tip, %r, scratch, ['big.py'], cap)\n"
            "  prompt=remedy.prompt_for(three, scope)\n"
            "  res.append([path_fits, why, scope, cap[1](prompt), prompt])\n"
            "print(json.dumps(res))\n" % (merge, merge))
        for path_fits, why, scope, fits, prompt in out:
            self.assertFalse(path_fits, "path-scoped diffs must exceed the cap to exercise the hunk rung")
            self.assertIsNone(why, "preflight must allow the hunk-scopable merge")
            self.assertEqual(scope, "hunks")
            self.assertTrue(fits)
            self.assertLess(len(prompt), 12000)
            for token in ("only the hunks the merge itself decided", "MAIN_HUNK_1", "MAIN_HUNK_2",
                          "BRANCH_HUNK_1", "BRANCH_HUNK_2", "line 03997:", "line 04003:", "line 15997:", "line 16003:"):
                self.assertIn(token, prompt)
            # Carried non-conflicting hunks and far-away context are omitted
            self.assertNotIn("main_only_00_00", prompt)
            self.assertNotIn("branch_only_00_00", prompt)
            self.assertNotIn("line 03990:", prompt)
        # End-to-end through the real remedy.py CLI behind the writes wall
        rc, res = self.judge(merge)
        self.assertEqual((rc, res["verdict"], res["scoped"]), (0, "pass", "hunks"), res)

    def test_hunk_scoping_keeps_merge_decided_non_conflicting_hunks_stray_edits_and_mode_loss(self):
        base, _main_l, _branch_l, merge_lines = self.seed_large_two_hunk_conflict(main_exec=True)
        # Drop one non-conflicting hunk of main (index 100 + 20 * 320 = 6500), add a stray edit at 12000,
        # and lose main's executable mode (100644 instead of 100755)
        altered = list(merge_lines)
        altered[100 + 20 * 320] = base[100 + 20 * 320]
        altered[12000] = "STRAY_RESOLVER_EDIT\n"
        merge = self.merge_file("big.py", "".join(altered), mode="100644")
        out = self.sizing(
            "cap=v.prompt_cap('antigravity')\n"
            "three, scope=remedy.diffs(repo, main, tip, %r, scratch, ['big.py'], cap)\n"
            "print(json.dumps([scope, three]))\n" % merge)
        scope, (m_diff, b_diff, r_diff) = out
        self.assertEqual(scope, "hunks")
        # The silently dropped main hunk is visible in MAIN and absent in MERGE; other carried hunks stay omitted
        self.assertIn("main_only_20_00", m_diff)
        self.assertNotIn("main_only_20_00", r_diff)
        self.assertNotIn("main_only_00_00", m_diff)
        # The stray edit in an untouched region is visible in MERGE
        self.assertIn("STRAY_RESOLVER_EDIT", r_diff)
        self.assertNotIn("STRAY_RESOLVER_EDIT", m_diff)
        self.assertNotIn("STRAY_RESOLVER_EDIT", b_diff)
        # The lost executable mode is visible in MAIN
        self.assertIn("old mode 100644\nnew mode 100755", m_diff)
        self.assertNotIn("new mode 100755", r_diff)
        # `-s ours` drops all 60 of main's hunks -> all become decided -> past agy cap (TooLarge) and Claude fails it
        ours_merge = self.merge_file("big.py", "".join(_branch_l), mode="100644")
        ours_agy = self.sizing(
            "cap=v.prompt_cap('antigravity')\n"
            "try:\n"
            "  remedy.diffs(repo, main, tip, %r, scratch, ['big.py'], cap)\n"
            "  print(json.dumps('fitted'))\n"
            "except remedy.TooLarge as ex:\n"
            "  print(json.dumps(str(ex)))\n" % ours_merge)
        self.assertIn("too large to judge", ours_agy)
        rc, res = self.judge(ours_merge)
        self.assertEqual((rc, res["verdict"], res["no_result"]), (3, "fail", False), res)

    def test_hunk_scoping_compacts_long_lines_in_decided_hunks_and_holds_when_truly_too_large(self):
        # Combining merge-judge-small + merge-judge-hunks: a 40 KB line inside one of the two conflicted hunks
        _base, _main_l, _branch_l, merge_lines = self.seed_large_two_hunk_conflict(long_conflict=True)
        merge = self.merge_file("big.py", "".join(merge_lines))
        out = self.sizing(
            "res=[]\n"
            "for cap in (v.prompt_cap('codex'), v.prompt_cap('antigravity'), remedy.CLAUDE_CAP):\n"
            "  why=remedy.too_large(repo, main, tip, ['big.py'], cap)\n"
            "  three, scope=remedy.diffs(repo, main, tip, %r, scratch, ['big.py'], cap)\n"
            "  prompt=remedy.prompt_for(three, scope)\n"
            "  res.append([why, scope, cap[1](prompt), prompt])\n"
            "print(json.dumps(res))\n" % merge)
        for why, scope, fits, prompt in out:
            self.assertIsNone(why)
            self.assertEqual(scope, "hunks")
            self.assertTrue(fits)
            self.assertIn("unchanged characters omitted]", prompt)
            for token in ("MAIN_HUNK_1", "BRANCH_HUNK_1", "MAIN_HUNK_2", "BRANCH_HUNK_2"):
                self.assertIn(token, prompt)
            self.assertNotIn("main_only_00_00", prompt)

    def test_hunk_scoping_holds_when_decided_hunks_alone_exceed_the_cap(self):
        # 2000 novel changed lines per side inside a single conflicted hunk (> 150 KB even hunk-scoped & compacted)
        _base, _main_l, _branch_l, merge_lines = self.seed_large_two_hunk_conflict(extra_conflict_lines=2000)
        merge = self.merge_file("big.py", "".join(merge_lines))
        why = self.sizing("print(json.dumps(remedy.too_large(repo, main, tip, ['big.py'], "
                          "v.prompt_cap('antigravity'))))")
        self.assertIsNotNone(why)
        self.assertIn("> 65536 chars", why)
        rc, res = self.judge(merge)
        self.assertEqual((rc, res["verdict"], res["no_result"]), (3, "unsure", False), res)
        self.assertTrue(res.get("too_large"), res)
        self.assertNotIn("cost_usd", res, "no model was asked")

    def test_hunk_scoping_pure_insertion_boundary_crlf_and_eof_no_newline(self):
        # A non-decided pure insertion sits right between two decided hunks (within 2*CTX lines) and the last line
        # has no trailing newline; CRLF endings are preserved without misaligning git diff -U0 line numbers.
        base_lines = [b"row %02d\r\n" % i for i in range(20)]
        base_lines[-1] = b"last_base"   # no trailing newline
        main_lines = list(base_lines)
        branch_lines = list(base_lines)
        merge_lines = list(base_lines)
        # Decided hunk 1 at index 5
        main_lines[5] = b"MAIN_A\r\n"
        branch_lines[5] = b"BRANCH_A\r\n"
        merge_lines[5] = b"MAIN_A\r\nBRANCH_A\r\n"
        # Non-decided pure insertion by main between index 7 and index 8 (carried verbatim in merge)
        ins = [b"CARRIED_INSERT_%d\r\n" % i for i in range(10)]
        # Decided hunk 2 at index 10 (only 2 base lines after index 8!)
        main_lines[10] = b"MAIN_B\r\n"
        branch_lines[10] = b"BRANCH_B\r\n"
        merge_lines[10] = b"MAIN_B\r\nBRANCH_B\r\n"
        # Decided hunk 3 at EOF (no newline)
        main_lines[-1] = b"last_MAIN"
        branch_lines[-1] = b"last_BRANCH"
        merge_lines[-1] = b"last_MAIN_BRANCH"
        # Insert the 10 carried lines at gap 8 in main and merge (both lists still have 20 slots before splicing)
        main_lines[8:8] = ins
        merge_lines[8:8] = ins

        self.g("checkout", "-q", "-b", "edge-base", "main~1")
        (self.src / "edge.txt").write_bytes(b"".join(base_lines))
        self.g("add", "edge.txt"); self.g("commit", "-q", "-m", "edge base")
        self.g("checkout", "-q", "-b", "edge-main")
        (self.src / "edge.txt").write_bytes(b"".join(main_lines))
        self.g("commit", "-qam", "edge main")
        self.main = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "-b", "edge-topic", "edge-base")
        (self.src / "edge.txt").write_bytes(b"".join(branch_lines))
        self.g("commit", "-qam", "edge branch")
        self.tip = self.g("rev-parse", "HEAD")
        merge = self.merge_file("edge.txt", b"".join(merge_lines))

        out = self.sizing(
            "base=remedy.git(repo, 'merge-base', tip, main)\n"
            "hs=remedy.hunk_scoped(repo, base, (main, tip, %r), ['edge.txt'])\n"
            "print(json.dumps([hs, remedy.compact(hs)]))\n" % merge)
        (m_h, b_h, r_h), (m_c, b_c, r_c) = out
        # Non-decided pure insertion is omitted, and the two adjacent decided hunks stay separate with exact line numbers
        for text in (m_h, b_h, r_h):
            self.assertNotIn("CARRIED_INSERT_", text)
        self.assertIn("MAIN_A", m_h)
        self.assertIn("MAIN_B", m_h)
        self.assertIn("last_MAIN", m_h)
        self.assertIn("\\ No newline at end of file", m_h)
        self.assertIn("@@ -9,6 +19,6 @@", m_h)   # shifted by +10 carried inserted lines
        self.assertIn("@@ -9,6 +20,7 @@", r_h)   # shifted by +1 from hunk 1 and +10 from carried insertion
        self.assertIn("last_MAIN_BRANCH", r_h)
        self.assertIn('="last_"', r_c)
        self.assertIn('+"MAIN_BRANCH"', r_c)
        self.assertIn('+"MAIN"', m_c)
        self.assertIn('+"BRANCH"', b_c)

    def test_hunk_scoping_ignores_global_inter_hunk_context(self):
        # Review S2: global diff.interHunkContext must not fuse separate hunks in _blob_hunks(), which would
        # emit unchanged gap lines as -/+ and drag non-conflicting gap edits into a decided cluster.
        base = ["gap line %02d\n" % i for i in range(16)]
        main_l, branch_l, merge_l = list(base), list(base), list(base)
        main_l[2], branch_l[2], merge_l[2] = "MAIN_CONFLICT\n", "BRANCH_CONFLICT\n", "MAIN_CONFLICT\nBRANCH_CONFLICT\n"
        # Non-conflicting branch edit in the 5-line gap between main's edit at line 2 and main's edit at line 8
        branch_l[5] = merge_l[5] = "CARRIED_BRANCH_GAP\n"
        main_l[8] = merge_l[8] = "CARRIED_MAIN_FAR\n"
        self.g("checkout", "-q", "-b", "ihc-base", "main~1")
        (self.src / "ihc.txt").write_text("".join(base))
        self.g("add", "ihc.txt"); self.g("commit", "-q", "-m", "ihc base")
        self.g("checkout", "-q", "-b", "ihc-main")
        (self.src / "ihc.txt").write_text("".join(main_l))
        self.g("commit", "-qam", "ihc main")
        self.main = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "-b", "ihc-topic", "ihc-base")
        (self.src / "ihc.txt").write_text("".join(branch_l))
        self.g("commit", "-qam", "ihc branch")
        self.tip = self.g("rev-parse", "HEAD")
        merge = self.merge_file("ihc.txt", "".join(merge_l))
        code = ("base=remedy.git(repo, 'merge-base', tip, main)\n"
                "print(json.dumps(remedy.hunk_scoped(repo, base, (main, tip, %r), ['ihc.txt'])))\n" % merge)
        plain = self.sizing(code)
        with_ihc = self.sizing(code, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="diff.interHunkContext",
                               GIT_CONFIG_VALUE_0="10")
        self.assertEqual(with_ihc, plain)
        for text in with_ihc:
            self.assertNotIn("CARRIED_BRANCH_GAP", text)
            self.assertNotIn("CARRIED_MAIN_FAR", text)
            self.assertNotIn("-gap line 03", text)
            self.assertNotIn("+gap line 03", text)
        self.assertIn("+MAIN_CONFLICT", with_ihc[0])
        self.assertIn("+BRANCH_CONFLICT", with_ihc[1])

    def test_hunk_scoping_batches_fallback_for_renames_and_file_dir_conflicts(self):
        # Review S2: non-hunk-scopable fallback paths must be diffed in one batched scoped() call so git -M keeps
        # rename detection (avoiding false TooLarge on a large rename/modify) and file/directory conflicts are not
        # duplicated across per-path diff invocations.
        body = ["def fn_%04d(): return %d\n" % (i, i) for i in range(1500)]   # ~36 KB
        self.g("checkout", "-q", "-b", "fb-base", "main~1")
        (self.src / "old.py").write_text("".join(body))
        (self.src / "pkg").write_text("pkg file base\n")
        self.g("add", "old.py", "pkg"); self.g("commit", "-q", "-m", "fb base")

        main_body = list(body); main_body[10] = "def fn_0010(): return 'main'\n"
        self.g("checkout", "-q", "-b", "fb-main")
        (self.src / "old.py").unlink()
        (self.src / "new.py").write_text("".join(main_body))
        (self.src / "pkg").unlink()
        (self.src / "pkg").mkdir()
        (self.src / "pkg" / "a.py").write_text("pkg dir a\n")
        self.g("add", "-A"); self.g("commit", "-q", "-m", "fb main rename and file->dir")
        self.main = self.g("rev-parse", "HEAD")

        branch_body = list(body); branch_body[10] = "def fn_0010(): return 'branch'\n"
        self.g("checkout", "-q", "-b", "fb-topic", "fb-base")
        (self.src / "old.py").write_text("".join(branch_body))
        (self.src / "pkg").write_text("pkg file branch\n")
        self.g("commit", "-qam", "fb branch edits")
        self.tip = self.g("rev-parse", "HEAD")

        merged_body = list(body); merged_body[10] = "def fn_0010(): return 'main+branch'\n"
        idx = self.t / "idx-fb"
        e = dict(self.env, GIT_INDEX_FILE=str(idx))
        subprocess.run(["git", "-C", str(self.src), "read-tree", self.main], check=True, env=e)
        blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"],
                              input="".join(merged_body).encode("utf-8"), capture_output=True, check=True,
                              env=self.env).stdout.decode().strip()
        subprocess.run(["git", "-C", str(self.src), "update-index", "--add", "--cacheinfo",
                        "100644,%s,new.py" % blob], check=True, env=e)
        tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], capture_output=True, text=True, check=True,
                              env=e).stdout.strip()
        idx.unlink()
        merge = self.g("commit-tree", tree, "-p", self.tip, "-p", self.main, "-m", "fb merge")

        out = self.sizing(
            "base=remedy.git(repo, 'merge-base', tip, main)\n"
            "paths=['new.py', 'old.py', 'pkg', 'pkg/a.py']\n"
            "hs=remedy.hunk_scoped(repo, base, (main, tip, %r), paths)\n"
            "cap=v.prompt_cap('antigravity')\n"
            "why=remedy.too_large(repo, main, tip, ['new.py', 'pkg'], cap)\n"
            "print(json.dumps([hs, why]))\n" % merge)
        (m_h, _b_h, r_h), why = out
        self.assertIsNone(why, "rename/modify must stay under agy cap")
        self.assertIn("rename from old.py\nrename to new.py", m_h)
        self.assertIn("rename from old.py\nrename to new.py", r_h)
        self.assertLess(len(m_h), 4000)
        self.assertEqual(m_h.count("diff --git a/pkg/a.py b/pkg/a.py"), 1, m_h)
        self.assertEqual(m_h.count("diff --git "), 3, m_h)   # old->new rename, pkg deleted, pkg/a.py added

    def test_a_refusal_whose_compact_stopped_keeps_its_words(self):
        # compact-no-budget: past the widest cap compact() has no whole size to give, so the plain hunks' is reported,
        # in the words merge_size_why and the queue cut on
        self.main = self.grow("main", "notes.txt", "main")
        self.tip = self.grow("topic", "notes.txt", "branch")
        merge = self.merged((self.src / "notes.txt").read_text() + self.g("show", self.main + ":notes.txt") + "\n")
        early, late, texts = self.sizing(
            "texts=[]; real=remedy.compact; "
            "remedy.compact=lambda d, limit=None: texts.append(real(d, limit)) or texts[-1]; "
            "early=remedy.too_large(repo, main, tip, ['notes.txt']); "
            "late=remedy.judge(repo, main, tip, %r, scratch, ask=lambda *a: 1 / 0); "
            "print(json.dumps([early, late, texts]))" % merge)
        self.assertEqual(texts, [None] * 4, "two for the size check, two for the judge, each stopped")
        self.assertEqual((late["verdict"], late["no_result"], late["too_large"]), ("unsure", False, True), late)
        cap = self.sizing("print(remedy.CLAUDE_CAP[0])")
        for why in (early, late["why"]):
            size = re.match(r"(\d+) > %d chars; " % cap, why)
            self.assertTrue(size, why)
            self.assertGreater(int(size[1]), cap)

    def test_an_encoded_cap_still_refuses_a_compact_text_within_its_characters(self):
        # a vendor's cap counts bytes: 35,000 two-byte characters pass compact()'s limit, and never the judge's own test
        for branch, frm, end in (("enc-base", "main~1", "base"), ("enc-main", "enc-base", "\u00e9" * 35000),
                                 ("enc-topic", "enc-base", "branch")):
            self.g("checkout", "-q", "-b", branch, frm)
            (self.src / "notes.txt").write_text("x" * 40000 + " " + end + "\n", encoding="utf-8")
            self.g("commit", "-qam", branch)
        self.main, self.tip = self.g("rev-parse", "enc-main"), self.g("rev-parse", "enc-topic")
        why, stopped = self.sizing(
            "texts=[]; real=remedy.compact; "
            "remedy.compact=lambda d, limit=None: texts.append(real(d, limit)) or texts[-1]; "
            "why=remedy.too_large(repo, main, tip, ['notes.txt'], v.prompt_cap('codex')); "
            "print(json.dumps([why, None in texts]))")
        self.assertFalse(stopped)
        self.assertRegex(why, r"^\d+ > 65536 chars; files 1, both 1; ")

    # merge-judge-split: a merge whose decided diffs no judge reads in one prompt is read in pieces
    SPLIT = (
        "calls = []\n"
        "def ask(prompt, seconds, _scratch):\n"
        "  calls.append(prompt)\n"
        "  v = 'fail' if FAIL and FAIL in prompt else 'pass'\n"
        "  return ('Read.\\n' + json.dumps({'main': 'kept', 'branch': 'kept' if v == 'pass' else 'lost', 'verdict': v,\n"
        "          'why': 'said ' + v}), {'error': '', 'cost_usd': 0.25, 'seconds': 2,"
        "                             'model_served': ['claude-opus-5-%d' % (5 + (len(calls) > 1))]}, False)\n"
        "def three(paths, targets, rung, scope):\n"
        "  base = remedy.git(repo, 'merge-base', tip, main)\n"
        "  return len(remedy.prompt_for(remedy._three(remedy._rungs(repo, base, targets, paths)[rung]()[1]), scope))\n")

    # Impose the same exec boundary on every host; real Git still answers reads below it.
    EXEC_LIMIT = (
        "import errno, os\n"
        "from unittest import mock\n"
        "real_run=remedy.subprocess.run\n"
        "arg_faults=[]\n"
        "def limited_run(argv, *a, **kw):\n"
        "  if sum(len(os.fsencode(x))+1 for x in argv) > 262144:\n"
        "    arg_faults.append(True)\n"
        "    raise OSError(errno.E2BIG, 'fixture exec limit')\n"
        "  return real_run(argv, *a, **kw)\n")

    def side(self, word, k, lines=30):
        return "".join("%s_%d_%02d: %s\n" % (word, k, j, word[0].lower() * 40) for j in range(lines))

    def seed_paths(self, n=3):
        """N files whose one block each side rewrote (a conflict per path), and a merge that keeps both blocks: each
        path's diffs a few thousand characters, all N together past a cap that takes one."""
        paths = ["f%d.txt" % k for k in range(n)]
        self.g("checkout", "-q", "-b", "sp-base", "main~1")
        for p in paths:
            (self.src / p).write_text("head\nbase block\ntail\n")
        self.g("add", "-A"); self.g("commit", "-q", "-m", "sp base")
        for branch, word, start in (("sp-main", "MAIN", "sp-base"), ("sp-topic", "BRANCH", "sp-base")):
            self.g("checkout", "-q", "-b", branch, start)
            for k, p in enumerate(paths):
                (self.src / p).write_text("head\n" + self.side(word, k) + "tail\n")
            self.g("commit", "-qam", branch)
        self.main, self.tip = self.g("rev-parse", "sp-main"), self.g("rev-parse", "sp-topic")
        return paths, self.merge_files({p: "head\n" + self.side("MAIN", k) + self.side("BRANCH", k) + "tail\n"
                                        for k, p in enumerate(paths)})

    def merge_files(self, files, parent=None):
        """A merge commit (no ref), starting from PARENT (default self.tip), with FILES set to their text."""
        idx = self.t / "idx"
        e = dict(self.env, GIT_INDEX_FILE=str(idx))
        subprocess.run(["git", "-C", str(self.src), "read-tree", parent or self.tip], check=True, env=e)
        for path, text in files.items():
            blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=text,
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()
            subprocess.run(["git", "-C", str(self.src), "update-index", "--add", "--cacheinfo",
                            "100644,%s,%s" % (blob, path)], check=True, env=e)
        tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], capture_output=True, text=True, check=True,
                              env=e).stdout.strip()
        idx.unlink()
        return self.g("commit-tree", tree, "-p", self.tip, "-p", self.main, "-m", "the merge")

    def one_sided_added_file(self, side):
        """A file larger than the smallest judge's cap, added on one side and edited (including loss) by the merge."""
        added = self.grow("main" if side == "MAIN" else "topic", "large.txt", "carried")
        if side == "MAIN":
            self.main = added
        else:
            self.tip = added
        original = (self.src / "large.txt").read_text()
        self.assertGreater(len(original), 65536)
        dropped = "carried line 1610 of a long change\n"
        edited = original.replace("carried line 1600", "MERGE_EXTRA_EDIT").replace(dropped, "")
        merge = self.merge_files({"large.txt": edited, "notes.txt": "base line\nbranch line\nmain line\n"})
        out = self.sizing(
            "FAIL=''\n%s"
            "out=[]\n"
            "for cap in (v.prompt_cap('codex'), v.prompt_cap('antigravity'), remedy.CLAUDE_CAP):\n"
            "  calls.clear()\n"
            "  early=remedy.sized(repo, main, tip, ['notes.txt'], [cap])\n"
            "  res=remedy.judge(repo, main, tip, %r, scratch, files=['notes.txt'],\n"
            "                   judges=[remedy.Judge('stub', 'stub', cap, ask)])\n"
            "  out.append([early, res, list(calls)])\n"
            "print(json.dumps(out))\n" % (self.SPLIT, merge))
        for early, res, calls in out:
            self.assertEqual(early, [None, 1], "preflight must leave this merge to its one judge turn")
            self.assertEqual(res["verdict"], "pass", res)
            self.assertEqual(len(calls), 1)
            prompt = calls[0]
            self.assertLess(len(prompt), 5000)
            self.assertIn('One-sided path "large.txt"', prompt)
            self.assertIn("%s's version to MERGE's version" % side, prompt)
            self.assertIn("refuse any removal or edit there not needed to reconcile the two sides", prompt)
            self.assertIn("%s added this file" % side, prompt)
            self.assertNotIn("may restore", prompt, "nothing in a new file is a deletion put back")
            self.assertNotIn("carried line 3000", prompt, "the added file is not repeated against the base")
            self.assertIn("+MERGE_EXTRA_EDIT", prompt)
            self.assertIn("-" + dropped.rstrip(), prompt, "lost content remains visible as a deletion")
            main, rest = prompt.split("=== MAIN ===\n")[1].split("=== BRANCH ===\n")
            branch, merged = rest.split("=== MERGE ===\n")
            self.assertNotIn("large.txt", main)
            self.assertNotIn("large.txt", branch)
            self.assertIn("large.txt", merged)
            self.assertIn("+main line", main, "both-sides path keeps its base-relative reading")
            self.assertIn("+branch line", branch)
        # An explicitly conflicted path keeps today's whole/path/hunk readings, even if its entries look one-sided.
        raw, actual = self.sizing(
            "base=remedy.git(repo, 'merge-base', main, tip)\n"
            "raw=remedy.scoped(repo, base, (main, tip, %r), ['large.txt'])\n"
            "pc,=remedy.plan(repo, base, (main, tip, %r), ['large.txt'], [remedy.chars_cap(500000)],\n"
            "                files=['large.txt'])\n"
            "print(json.dumps([raw, pc.three]))\n" % (merge, merge))
        self.assertEqual(actual, raw)

    def restored_deletion(self, side, partial):
        """The prompt for a merge that puts back what SIDE alone deleted: all of its change, or PARTIAL, one deletion."""
        keep = "".join("steady row %d\n" % i for i in range(30))
        guarded = keep + "OPEN_DOOR\n" + keep.replace("steady", "later")
        self.g("checkout", "-q", "-b", "rd-base", "main~1")
        (self.src / "auth.txt").write_text(guarded)
        self.g("add", "-A"); self.g("commit", "-qm", "rd base")
        shas = {}
        for name in ("MAIN", "BRANCH"):
            self.g("checkout", "-q", "-b", "rd-" + name, "rd-base")
            (self.src / "notes.txt").write_text(name.lower() + " line\n")
            if name == side:
                text = guarded.replace("OPEN_DOOR\n", "")
                (self.src / "auth.txt").write_text(text.replace("steady row 2\n", "KEPT_EDIT\n") if partial else text)
            self.g("commit", "-qam", name)
            shas[name] = self.g("rev-parse", "HEAD")
        self.main, self.tip = shas["MAIN"], shas["BRANCH"]
        back = guarded.replace("steady row 2\n", "KEPT_EDIT\n") if partial else guarded
        merge = self.merge_files({"auth.txt": back, "notes.txt": "main line\nbranch line\n"})
        return self.sizing("FAIL=''\n%s"
                           "remedy.judge(repo, main, tip, %r, scratch, files=['notes.txt'],\n"
                           "             judges=[remedy.Judge('stub', 'stub', remedy.CLAUDE_CAP, ask)])\n"
                           "print(json.dumps(calls))\n" % (self.SPLIT, merge))

    def test_a_merge_that_restores_a_one_sided_deletion_says_whose_change_it_loses(self):
        for side in ("MAIN", "BRANCH"):
            for partial in (False, True):
                with self.subTest(side=side, partial=partial):
                    self.tearDown(); self.setUp()
                    prompt, = self.restored_deletion(side, partial)
                    self.assertIn("+OPEN_DOOR", prompt)
                    undone = "MERGE undoes all of %s's change" % side
                    may = "a + line may restore what %s deleted" % side
                    self.assertIn(may if partial else undone, prompt)
                    self.assertNotIn(undone if partial else may, prompt)

    def test_many_one_sided_files_take_a_few_git_calls_and_one_prompt(self):
        # one Git call a file and a long label each made a merge main reads whole a slow one in pieces
        def tree(word):
            blobs = "".join("100644 blob %s\t%s\0" % (blob("%s row %d\nkept\n" % (word, k)), p)
                            for k, p in enumerate(names))
            return subprocess.run(["git", "-C", str(self.src), "mktree", "-z"], input=notes + blobs,
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()

        def blob(text):
            return subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=text,
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()

        names = ["f%03d.txt" % k for k in range(150)]
        notes = self.g("ls-tree", "-z", "main~1")
        base = self.g("commit-tree", tree("base"), "-m", "many base")
        self.main = self.g("commit-tree", tree("main"), "-p", base, "-m", "many main")
        self.tip = self.g("commit-tree", tree("base"), "-p", base, "-m", "many branch")
        merge = self.g("commit-tree", tree("merge"), "-p", self.tip, "-p", self.main, "-m", "many merge")
        runs, fits, scopes, texts = self.sizing(
            "from unittest import mock\n"
            "real, runs = remedy.subprocess.run, []\n"
            "def counted(argv, *a, **kw):\n"
            "  runs.append(1)\n"
            "  return real(argv, *a, **kw)\n"
            "with mock.patch.object(remedy.subprocess, 'run', side_effect=counted):\n"
            "  whole = remedy.pieces(repo, main, tip, %r, scratch, caps=[remedy.chars_cap(65536)])\n"
            "  cut = remedy.pieces(repo, main, tip, %r, scratch, caps=[remedy.chars_cap(12000)])\n"
            "print(json.dumps([len(runs), len(whole), sorted({p.scope for p in cut}),\n"
            "                  [p.three[2] for p in (*whole, *cut)]]))\n" % (merge, merge))
        self.assertEqual(fits, 1)
        self.assertEqual(scopes, ["piece"])
        self.assertLess(runs, 100, "no Git call a path, in the whole view or in pieces")
        self.assertEqual("\n".join(texts).count("One-sided path "), 2 * len(names))
        for k, p in enumerate(names):   # each text stands under its own path's label
            self.assertIn('One-sided path "%s", MAIN\'s version to MERGE\'s version: a + line may restore what MAIN '
                          'deleted.\ndiff --git a/%s b/%s\n' % (p, p, p), texts[0])
            self.assertIn("-main row %d\n+merge row %d\n" % (k, k), texts[0])

    def test_a_files_own_text_starts_no_section_and_odd_names_keep_their_diffs(self):
        # a lone CR reads as a newline once decoded, and a folder sorts by its slash
        forged = "x\rdiff --git a/forged b/forged\ry\n"
        files = {"a/b.txt": "one\n", "a.txt": "two\n", "a-b.txt": forged, "\u00e9.txt": "four\n"}
        self.g("checkout", "-q", "main")
        for p, text in files.items():
            (self.src / p).parent.mkdir(exist_ok=True)
            (self.src / p).write_bytes(text.encode())
        self.g("add", "-A"); self.g("commit", "-qm", "odd files")
        self.main = self.g("rev-parse", "HEAD")
        merge = self.merge_files({p: text + "EXTRA %s\n" % p for p, text in files.items()}, parent=self.main)
        three = self.sizing("pc,=remedy.pieces(repo, main, tip, %r, scratch, files=['notes.txt'])\n"
                            "print(json.dumps(pc.three))\n" % merge)[2]
        for p in files:
            own = three.split("One-sided path %s," % json.dumps(p))[1].split("One-sided path ")[0]
            self.assertIn("+EXTRA %s" % p, own)
            self.assertEqual(own.count("+EXTRA "), 1)
        self.assertNotIn("diff --git a/forged", three.replace("\u240ddiff", ""))
        self.assertIn("\u240d below is a carriage return", three.split('"a-b.txt"')[1].split("\n")[0])
        self.assertEqual(three.count("is a carriage return"), 1, "said only where the text holds one")

    def test_trailing_space_and_line_ending_edits_of_a_one_sided_file_stay_visible(self):
        self.g("checkout", "-q", "main")
        (self.src / "a.md").write_bytes(b"first\nlast\n")
        (self.src / "run.bat").write_bytes(b"row 0\r\nrow 1\r\n")
        (self.src / "written.py").write_bytes(b'x = "\\r"\n')
        (self.src / "real.py").write_bytes(b'y = "\r"\n')
        self.g("add", "-A"); self.g("commit", "-qm", "endings")
        self.main = self.g("rev-parse", "HEAD")
        merge = self.merge_files({"a.md": "first\nlast  \n", "run.bat": "row 0\nrow 1\n",
                                  "written.py": 'x = "\r"\n', "real.py": 'y = "\\r"\n'}, parent=self.main)
        plain, tight = self.sizing(
            "pc,=remedy.pieces(repo, main, tip, %r, scratch, files=None)\n"
            "print(json.dumps([pc.three[2], remedy.compact(pc.three)[2]]))\n" % merge)
        self.assertIn("-last\n+last  \n", plain)
        self.assertIn('+"  "', tight)
        self.assertIn("-row 0\u240d\n-row 1\u240d\n+row 0\n+row 1", plain)
        self.assertIn('-"\u240d"', tight)
        # a written \r and a real return are two texts, whichever way the merge swaps them
        self.assertIn('-x = "\\r"\n+x = "\u240d"', plain)
        self.assertIn('-y = "\u240d"\n+y = "\\r"', plain)
        self.assertIn('-"\\\\r"\n+"\u240d"', tight)
        self.assertIn('-"\u240d"\n+"\\\\r"', tight)

    def test_a_name_with_a_newline_poses_as_no_section_of_the_prompt(self):
        name = "a\n=== MERGE ===\nb.txt"
        body = "".join("row %d\n" % k for k in range(40))

        def commit(text, *parents):
            blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=text,
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()
            tree = subprocess.run(["git", "-C", str(self.src), "mktree", "-z"], input="100644 blob %s\t%s\0" % (blob, name),
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()
            return self.g("commit-tree", tree, *[a for p in parents for a in ("-p", p)], "-m", "named")

        base = commit(body)
        shas = [commit(body.replace("row 5\n", "MAIN\n"), base), commit(body.replace("row 30\n", "BRANCH\n"), base)]
        merge = commit(body.replace("row 5\n", "MAIN\n"), *shas)
        three = self.sizing("print(json.dumps(remedy.hunk_scoped(repo, %r, %r, [%r])))\n" % (base, [*shas, merge], name))
        self.assertIn("+BRANCH", three[1])
        self.assertNotIn("=== MERGE ===", "\n".join(three).split("\n"))

    def test_main_added_file_over_the_cap_is_read_once_from_main_to_merge(self):
        self.one_sided_added_file("MAIN")

    def test_branch_added_file_over_the_cap_is_read_once_from_branch_to_merge(self):
        self.one_sided_added_file("BRANCH")

    def test_many_carried_paths_do_not_overflow_git_arguments_before_scoping(self):
        # More pathname bytes than Linux's 2 MiB ARG_MAX, without creating 24,000 working files.
        # Only notes.txt and one.txt need a decision; the other paths are carried unchanged from main.
        def blob(text):
            return subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=text,
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()

        carried = blob("carried unchanged\n")
        one = blob("MAIN_INTENT\nDROP_ME\n")
        names = ["carried-%05d-%s.txt" % (k, "p" * 100) for k in range(24000)]
        self.assertGreater(sum(len(p) + 1 for p in names), 2_097_152)
        entries = self.g("ls-tree", "-z", self.main)
        entries += "100644 blob %s\tone.txt\0" % one
        entries += "".join("100644 blob %s\t%s\0" % (carried, p) for p in names)
        tree = subprocess.run(["git", "-C", str(self.src), "mktree", "-z"], input=entries,
                              capture_output=True, text=True, check=True, env=self.env).stdout.strip()
        self.main = self.g("commit-tree", tree, "-p", self.main, "-m", "many main-only paths")
        merge = self.merge_files({"one.txt": "MAIN_INTENT\nMERGE_EDIT\n",
                                  "notes.txt": "base line\nbranch line\nmain line\n"}, parent=self.main)
        out = self.sizing(
            "FAIL=''\n%s"
            "out=[]\n"
            "for cap in (v.prompt_cap('codex'), v.prompt_cap('antigravity'), remedy.CLAUDE_CAP):\n"
            "  calls.clear()\n"
            "  res=remedy.judge(repo, main, tip, %r, scratch, files=['notes.txt'],\n"
            "                   judges=[remedy.Judge('stub', 'stub', cap, ask)])\n"
            "  out.append([res, list(calls)])\n"
            "print(json.dumps(out))\n" % (self.SPLIT, merge))
        for res, calls in out:
            self.assertEqual((res["verdict"], res["no_result"]), ("pass", False), res)
            self.assertTrue(res["scoped"])
            self.assertEqual(len(calls), 1)
            self.assertIn('One-sided path "one.txt"', calls[0])
            self.assertIn("MAIN's version to MERGE's version", calls[0])
            self.assertIn("-DROP_ME", calls[0])
            self.assertIn("+MERGE_EDIT", calls[0])
            self.assertNotIn(names[0], calls[0])

    def multibyte_carried_merge(self):
        """Headers fit Claude's character cap, while UTF-8 path arguments exceed 256 KiB."""
        def blob(text):
            return subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=text,
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()

        def tree(entries):
            return subprocess.run(["git", "-C", str(self.src), "mktree", "-z"], input=entries,
                                  capture_output=True, text=True, check=True, env=self.env).stdout.strip()

        carried = blob("carried unchanged\n")
        folder = "🚀" * 63
        leaves = ["%04d" % k + "🚀" * 62 for k in range(540)]
        subtree = tree("".join("100644 blob %s\t%s\0" % (carried, p) for p in leaves))
        root = tree(self.g("ls-tree", "-z", self.main) + "040000 tree %s\t%s\0" % (subtree, folder)
                    + "100644 blob %s\tone.txt\0" % blob("MAIN_INTENT\nDROP_ME\n"))
        self.main = self.g("commit-tree", root, "-p", self.main, "-m", "multibyte main-only paths")
        merge = self.merge_files({"one.txt": "MAIN_INTENT\nMERGE_EDIT\n",
                                  "notes.txt": "base line\nbranch line\nmain line\n"}, parent=self.main)
        return folder, merge

    def test_multibyte_carried_paths_fall_back_when_the_optional_whole_read_hits_e2big(self):
        folder, merge = self.multibyte_carried_merge()
        out = self.sizing(
            "%sFAIL=''\n%s"
            "merge=%r\n"
            "base=remedy.git(repo, 'merge-base', tip, main)\n"
            "targets=(main, tip, merge)\n"
            "paths=remedy.decided(repo, base, *targets, files=['notes.txt'])\n"
            "sides=remedy._one_sided(repo, base, targets, paths, ['notes.txt'])\n"
            "all_paths=sorted(set().union(*(remedy.names(repo, base, x) for x in targets)))\n"
            "j=remedy.Judge('stub', 'stub', remedy.CLAUDE_CAP, ask)\n"
            "with mock.patch.object(remedy.subprocess, 'run', side_effect=limited_run):\n"
            "  res=remedy.judge(repo, main, tip, merge, scratch, files=['notes.txt'], judges=[j])\n"
            "with mock.patch.object(remedy, '_read_diffs', side_effect=PermissionError(errno.EACCES, 'denied')):\n"
            "  denied=remedy.judge(repo, main, tip, merge, scratch, files=['notes.txt'], judges=[j])\n"
            "print(json.dumps([len(arg_faults), remedy._headers(all_paths), remedy.CLAUDE_CAP[0],\n"
            "                  sum(len(os.fsencode(p))+1 for p in all_paths if p not in sides), res, calls, denied]))\n"
            % (self.EXEC_LIMIT, self.SPLIT, merge))
        overflow, headers, cap, argv_bytes, res, calls, denied = out
        self.assertTrue(overflow, out)
        self.assertLess(headers, cap)
        self.assertGreater(argv_bytes, 262144)
        self.assertEqual((res["verdict"], res["no_result"]), ("pass", False), res)
        self.assertTrue(res["scoped"])
        self.assertEqual(len(calls), 1)
        self.assertIn('One-sided path "one.txt"', calls[0])
        self.assertIn("MAIN's version to MERGE's version", calls[0])
        self.assertIn("-DROP_ME", calls[0])
        self.assertIn("+MERGE_EDIT", calls[0])
        self.assertIn("+main line", calls[0])
        self.assertIn("+branch line", calls[0])
        self.assertNotIn(folder, calls[0])
        self.assertTrue(denied["no_result"], "other read failures must still stop the judge")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux's stack-dependent exec limit")
    def test_real_path_lookup_does_not_mask_optional_whole_read_overflow(self):
        folder, merge = self.multibyte_carried_merge()
        denied_bin = self.t / "denied-bin"
        denied_bin.mkdir()
        (denied_bin / "git").write_text("not executable\n")
        (denied_bin / "git").chmod(0o644)
        real_git = shutil.which("git")
        out = self.sizing(
            "import errno, resource, shutil\n"
            "from unittest import mock\n"
            "FAIL=''\n%s"
            "merge=%r\n"
            "base=remedy.git(repo, 'merge-base', main, tip)\n"
            "targets=(main, tip, merge)\n"
            "paths=remedy.decided(repo, base, *targets, files=['notes.txt'])\n"
            "sides=remedy._one_sided(repo, base, targets, paths, ['notes.txt'])\n"
            "all_paths=sorted(set().union(*(remedy.names(repo, base, x) for x in targets)))\n"
            "ordinary=[p for p in all_paths if p not in sides]\n"
            "argv=[*remedy.GIT[1:], '-C', repo, *remedy.DIFF, base, main, '--', *ordinary]\n"
            "resource.setrlimit(resource.RLIMIT_STACK, (1048576, resource.getrlimit(resource.RLIMIT_STACK)[1]))\n"
            "faults=[]\n"
            "for exe in ('git', shutil.which('git')):\n"
            "  try:\n"
            "    remedy.subprocess.run([exe, *argv], capture_output=True, check=True)\n"
            "  except OSError as e:\n"
            "    faults.append(e.errno)\n"
            "  else:\n"
            "    faults.append(None)\n"
            "j=remedy.Judge('stub', 'stub', remedy.CLAUDE_CAP, ask)\n"
            "res=remedy.judge(repo, main, tip, merge, scratch, files=['notes.txt'], judges=[j])\n"
            "with mock.patch.object(remedy, '_read_diffs', side_effect=PermissionError(errno.EACCES, 'denied')):\n"
            "  denied=remedy.judge(repo, main, tip, merge, scratch, files=['notes.txt'], judges=[j])\n"
            "print(json.dumps([faults, res, calls, denied]))\n" % (self.SPLIT, merge),
            PATH=os.pathsep.join((str(denied_bin), str(Path(real_git).parent))))
        faults, res, calls, denied = out
        self.assertEqual(faults, [errno.EACCES, errno.E2BIG], out)
        self.assertEqual((res["verdict"], res["no_result"]), ("pass", False), res)
        self.assertTrue(res["scoped"])
        self.assertEqual(len(calls), 1)
        self.assertIn('One-sided path "one.txt"', calls[0])
        for text in ("MAIN's version to MERGE's version", "-DROP_ME", "+MERGE_EDIT", "+main line", "+branch line"):
            self.assertIn(text, calls[0])
        self.assertNotIn(folder, calls[0])
        self.assertTrue(denied["no_result"], "a genuine permission failure must still stop the judge")

    def replacement_names_keep_both_sides(self, prefix):
        valid, sibling = prefix + "\ufffd.txt", os.fsdecode(os.fsencode(prefix) + b"\xfe.txt")

        def commit(parent, files, parents):
            idx = self.t / "idx-collision"
            env = dict(self.env, GIT_INDEX_FILE=str(idx))
            subprocess.run(["git", "-C", str(self.src), "read-tree", parent], check=True, env=env)
            for path, body in files.items():
                blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=body,
                                      text=True, capture_output=True, check=True, env=self.env).stdout.strip()
                subprocess.run(["git", "-C", str(self.src), "update-index", "--add", "--cacheinfo",
                                "100644,%s,%s" % (blob, path)], check=True, env=env)
            tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], text=True, capture_output=True,
                                  check=True, env=env).stdout.strip()
            idx.unlink()
            return self.g("commit-tree", tree, *[w for p in parents for w in ("-p", p)], "-m", "collision")

        old = self.g("rev-parse", "main~1")
        body = "".join("base row %d\n" % k for k in range(40))
        base = commit(old, {valid: body, sibling: "raw base\n"}, [old])
        main_body = body.replace("base row 10", "MAIN_VALID")
        self.main = commit(base, {valid: main_body, sibling: "raw main\n", "notes.txt": "main line\n"}, [base])
        self.tip = commit(base, {valid: body.replace("base row 30", "BRANCH_VALID"),
                                 "notes.txt": "branch line\n"}, [base])
        merge = commit(self.main, {sibling: "raw merge\n", "notes.txt": "main line\nbranch line\n"},
                       [self.main, self.tip])
        sides, raw, actual, res, calls = self.sizing(
            "FAIL='BRANCH_VALID'\n%s"
            "targets=(main, tip, %r)\n"
            "base=remedy.git(repo, 'merge-base', main, tip)\n"
            "paths=remedy.decided(repo, base, *targets, files=['notes.txt'])\n"
            "sides=remedy._one_sided(repo, base, targets, paths, ['notes.txt'])\n"
            "raw=remedy.scoped(repo, base, targets, [%r])\n"
            "actual=remedy._read_diffs(repo, base, targets, [%r], sides)\n"
            "res=remedy.judge(repo, main, tip, targets[2], scratch, files=['notes.txt'],\n"
            "                 judges=[remedy.Judge('stub', 'stub', remedy.CLAUDE_CAP, ask)])\n"
            "print(json.dumps([sides, raw, actual, res, calls]))\n" % (self.SPLIT, merge, valid, valid))
        self.assertEqual(sides, {sibling: 0})
        self.assertEqual(actual, raw, "the valid both-changed path retains all three base-relative diffs")
        self.assertEqual(res["verdict"], "fail", res)
        self.assertEqual(len(calls), 1)
        self.assertIn("+BRANCH_VALID", calls[0], "the branch's lost non-overlapping edit remains visible")
        self.assertIn("+MAIN_VALID", calls[0])

    def test_replacement_character_and_non_utf8_sibling_keep_both_sides_visible(self):
        for prefix in ("caf", "caf\r"):
            with self.subTest(prefix=prefix):
                self.replacement_names_keep_both_sides(prefix)

    def many_decided_paths_fit(self, both):
        # Tree plumbing keeps these fixtures small even when paths and ancestors overflow exec's argv.
        paths = (["%04d" % k + "p" * 246 for k in range(1050)] if both else
                 ["%04d" % k + "p" * 106 + "/" + "q" * 109 + "/" + "r" * 109 + "/" + "s" * 110
                  for k in range(600)])
        self.assertGreater(sum(len(p.encode()) + 1 for p in paths), 262144)

        def commit(parent, text, notes, parents):
            def blob(body):
                return subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=body,
                                      capture_output=True, text=True, check=True, env=self.env).stdout.strip()

            idx = self.t / "idx-many"
            env = dict(self.env, GIT_INDEX_FILE=str(idx))
            subprocess.run(["git", "-C", str(self.src), "read-tree", parent], check=True, env=env)
            sha = blob(text)
            entries = "".join("100644 %s\t%s\n" % (sha, p) for p in paths)
            entries += "100644 %s\tnotes.txt\n" % blob(notes)
            subprocess.run(["git", "-C", str(self.src), "update-index", "--add", "--index-info"], input=entries,
                           text=True, check=True, env=env, capture_output=True)
            tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], capture_output=True, text=True,
                                  check=True, env=env).stdout.strip()
            idx.unlink()
            return self.g("commit-tree", tree, *[a for p in parents for a in ("-p", p)], "-m", "many paths")

        if both:
            base = self.g("rev-parse", "main~1")
            base = commit(base, "base intent\n", "base line\n", [base])
            self.main = commit(base, "MAIN_INTENT\nDROP_ME\n", "base line\nmain line\n", [base])
            self.tip = commit(base, "MAIN_INTENT\nDROP_ME\n", "base line\nbranch line\n", [base])
        else:
            self.main = commit(self.main, "MAIN_INTENT\nDROP_ME\n", "base line\nmain line\n", [self.main])
        merge = commit(self.main, "MAIN_INTENT\nMERGE_EDIT\n", "base line\nbranch line\nmain line\n",
                       [self.main, self.tip])
        out = self.sizing(
            "%sFAIL=''\n%s"
            "merge=%r\n"
            "def tiny(g, base, targets, paths):\n"
            "  text='\\n'.join('diff --git a/%%s b/%%s\\n-DROP_ME\\n+MERGE_EDIT' %% (p, p) for p in paths)\n"
            "  return [text for _ in targets]\n"
            "with mock.patch.object(remedy.subprocess, 'run', side_effect=limited_run), "
            "mock.patch.object(remedy, 'scoped', side_effect=tiny):\n"
            "  early=remedy.sized(repo, main, tip, ['notes.txt'], [remedy.CLAUDE_CAP])\n"
            "  res=remedy.judge(repo, main, tip, merge, scratch, files=['notes.txt'], "
            "judges=[remedy.Judge('stub', 'stub', remedy.CLAUDE_CAP, ask)])\n"
            "print(json.dumps([res, len(calls), sum(p.count('One-sided path ') for p in calls),\n"
            "                  all(len(p)<=remedy.CLAUDE_CAP[0] for p in calls),\n"
            "                  all('-DROP_ME' in p and '+MERGE_EDIT' in p for p in calls), early]))\n"
            % (self.EXEC_LIMIT, self.SPLIT, merge))
        res, turns, annotations, fits, edits, early = out
        self.assertEqual((res["verdict"], res["no_result"]), ("pass", False), res)
        self.assertEqual(res["scoped"], "pieces")
        self.assertGreater(turns, 1)
        self.assertLessEqual(turns, 24)
        self.assertEqual(annotations, 0 if both else len(paths))
        self.assertTrue(fits)
        self.assertTrue(edits)
        self.assertIsNone(early[0], "preflight must allow the readable pieces")
        self.assertEqual(sorted(p for pc in res["pieces"] for p in pc["paths"]), sorted([*paths, "notes.txt"]))

    def test_many_one_sided_decided_paths_and_ancestors_reach_piece_planning(self):
        self.many_decided_paths_fit(False)

    def test_many_both_changed_paths_and_a_small_conflict_reach_piece_planning(self):
        self.many_decided_paths_fit(True)

    def test_existing_one_sided_file_is_relative_on_every_rung_and_when_packed(self):
        self.g("checkout", "-q", "-b", "os-base", "main~1")
        (self.src / "lib").mkdir()
        original = "".join("steady row %d\n" % i for i in range(40))
        (self.src / "lib" / "one.txt").write_text(original)
        self.g("add", "-A"); self.g("commit", "-qm", "one-sided base")
        self.g("checkout", "-q", "-b", "os-main")
        changed = original.replace("steady row 20", "MAIN_INTENT")
        (self.src / "lib" / "one.txt").write_text(changed)
        self.g("commit", "-qam", "one-sided main")
        self.main = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "-b", "os-topic", "os-base")
        (self.src / "notes.txt").write_text("branch line\n")
        self.g("commit", "-qam", "branch work")
        self.tip = self.g("rev-parse", "HEAD")
        merge = self.merge_files({"lib/one.txt": changed.replace("MAIN_INTENT", "resolver change")})
        out = self.sizing(
            "base=remedy.git(repo, 'merge-base', main, tip)\n"
            "ladder=remedy._rungs(repo, base, (main, tip, %r), ['lib/one.txt'])\n"
            "pc,=remedy._pack([(['lib/one.txt'], ladder)], [remedy.chars_cap(10000)], 0, 1)\n"
            "print(json.dumps([*[r()[1] for r in ladder], pc.three]))\n" % merge)
        for main, branch, merged in out:
            self.assertNotIn("diff --git", main + branch)
            self.assertNotIn("MAIN_INTENT", main + branch)
            self.assertIn('One-sided path "lib/one.txt"', merged)
            self.assertIn("MAIN_INTENT", merged)
            self.assertIn("resolver change", merged)
            self.assertNotIn("steady row 0", merged)

    def test_both_sides_and_rename_delete_mode_and_file_directory_paths_keep_their_reading(self):
        self.g("checkout", "-q", "-b", "special-base", "main~1")
        body = "".join("unchanged row %d\n" % i for i in range(100))
        for p, text in {"old.txt": body, "gone.txt": "deleted\n", "mode.sh": "base mode\n",
                        "pkg": "base file\n"}.items():
            (self.src / p).write_text(text)
        self.g("add", "-A"); self.g("commit", "-qm", "special base")
        self.g("checkout", "-q", "-b", "special-main")
        (self.src / "old.txt").rename(self.src / "new.txt")
        (self.src / "gone.txt").unlink()
        (self.src / "mode.sh").chmod(0o755)
        (self.src / "pkg").unlink(); (self.src / "pkg").mkdir()
        (self.src / "pkg" / "child.txt").write_text("main child\n")
        (self.src / "notes.txt").write_text("main line\n")
        self.g("add", "-A"); self.g("commit", "-qm", "special main")
        self.main = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "-b", "special-topic", "special-base")
        (self.src / "notes.txt").write_text("branch line\n")
        self.g("commit", "-qam", "special branch")
        self.tip = self.g("rev-parse", "HEAD")
        merge = self.merge_files({"new.txt": body.replace("unchanged row 50", "merge rename edit"),
                                  "gone.txt": "resurrected\n", "mode.sh": "merge mode\n",
                                  "pkg/child.txt": "merge child\n", "notes.txt": "main line\nbranch line\n"},
                                 parent=self.main)
        sides, raw, actual = self.sizing(
            "base=remedy.git(repo, 'merge-base', main, tip)\n"
            "targets=(main, tip, %r)\n"
            "paths=sorted(set(remedy.decided(repo, base, *targets)) | {'old.txt', 'pkg'})\n"
            "pc,=remedy.plan(repo, base, targets, paths, [remedy.chars_cap(500000)])\n"
            "print(json.dumps([remedy._one_sided(repo, base, targets, paths),\n"
            "                  remedy.scoped(repo, base, targets, paths), pc.three]))\n" % merge)
        self.assertEqual(sides, {})
        self.assertEqual(actual, raw)
        self.assertIn("rename from old.txt\nrename to new.txt", raw[0])
        self.assertIn("deleted file mode", raw[0])
        self.assertIn("old mode 100644\nnew mode 100755", raw[0])
        self.assertIn("diff --git a/pkg/child.txt b/pkg/child.txt", raw[2])

    def split(self, merge, cap, fail="", pieces_max=None, paths=()):
        """remedy.judge with one judge of CAP (an expression; `one` is the largest path's piece prompt) and the SPLIT
        ask, which fails a piece holding FAIL: [its result, the prompts asked, too_large's why for the same cap]."""
        return self.sizing(
            "FAIL=%r\n%s"
            "merge=%r\n"
            "one=max(three([p], (main, tip, merge), 0, 'piece') for p in %r)\n"
            "%s"
            "cap=%s\n"
            "res=remedy.judge(repo, main, tip, merge, scratch, judges=[remedy.Judge('agy', 'a-model', cap, ask)])\n"
            "print(json.dumps([res, calls, remedy.too_large(repo, main, tip, [], cap)]))\n"
            % (fail, self.SPLIT, merge, list(paths), "" if pieces_max is None else
               "remedy.PIECES_MAX=%d\n" % pieces_max, cap))

    def test_a_merge_too_large_whole_is_judged_in_pieces_and_passes_when_every_piece_does(self):
        paths, merge = self.seed_paths()
        res, calls, early = self.split(merge, "remedy.chars_cap(one + 100)", paths=paths)
        self.assertIsNone(early, "before the resolver: the pieces of main's and the branch's diffs fit")
        self.assertEqual((res["verdict"], res["scoped"], res["no_result"], len(calls)), ("pass", "pieces", False, 3),
                         res)
        self.assertEqual([p["paths"] for p in res["pieces"]], [["f0.txt"], ["f1.txt"], ["f2.txt"]])
        self.assertEqual((res["main"], res["branch"], res["cost_usd"], res["seconds"]), ("kept", "kept", 0.75, 6))
        self.assertEqual([p["model_served"] for p in res["pieces"]],
                         [["claude-opus-5-5"], ["claude-opus-5-6"], ["claude-opus-5-6"]])
        self.assertEqual(res["model_served"], ["claude-opus-5-5", "claude-opus-5-6"], "every piece's ids, once each")
        for k, prompt in enumerate(calls):
            self.assertTrue(prompt.startswith("You judge one git merge."))
            self.assertIn("The merge is judged in pieces", prompt)
            # each piece shows its own path's three sides, and no other path
            for word in ("+MAIN_%d_00" % k, "+BRANCH_%d_00" % k, "+MAIN_%d_29" % k, "+BRANCH_%d_29" % k):
                self.assertIn(word, prompt)
            self.assertNotIn("MAIN_%d_00" % ((k + 1) % 3), prompt)
        # a cap that takes two paths packs them: fewer turns
        res, calls, _ = self.split(merge, "remedy.chars_cap(2 * one)", paths=paths)
        self.assertEqual((res["verdict"], len(calls)), ("pass", 2), res)
        self.assertEqual([p["paths"] for p in res["pieces"]], [["f0.txt", "f1.txt"], ["f2.txt"]])

    def test_one_piece_that_does_not_pass_holds_naming_its_paths(self):
        paths, merge = self.seed_paths()
        res, calls, _ = self.split(merge, "remedy.chars_cap(one + 100)", fail="BRANCH_1_00", paths=paths)
        self.assertEqual((res["verdict"], res["no_result"], res["scoped"], len(calls)), ("fail", False, "pieces", 2),
                         "the first piece that fails ends it: no third turn")
        self.assertTrue(res["why"].startswith("piece 2 of 3 (f1.txt): said fail"), res["why"])
        self.assertEqual([p["verdict"] for p in res["pieces"]], ["pass", "fail"])
        self.assertEqual(res["branch"], "lost")

    def test_a_path_too_large_alone_is_judged_on_its_decided_hunks(self):
        # big.py's path-scoped diffs are past every cap (seed_large_two_hunk_conflict); beside side.txt, no prompt
        # takes both even on hunks, so each is a piece, and big.py's reads only its decided hunks
        _base, _main_l, _branch_l, merge_lines = self.seed_large_two_hunk_conflict()
        for branch, word in (("huge-main", "MAIN"), ("huge-topic", "BRANCH")):
            self.g("checkout", "-q", branch)
            (self.src / "side.txt").write_text(self.side(word, 9))
            self.g("add", "side.txt"); self.g("commit", "-q", "-m", "side")
        self.main, self.tip = self.g("rev-parse", "huge-main"), self.g("rev-parse", "huge-topic")
        merge = self.merge_files({"big.py": "".join(merge_lines),
                                  "side.txt": self.side("MAIN", 9) + self.side("BRANCH", 9)})
        res, calls, early = self.split(
            merge, "remedy.chars_cap(max(three(['big.py'], (main, tip, %r), 2, 'piece-hunks'), "
                   "three(['side.txt'], (main, tip, %r), 0, 'piece')) + 100)" % (merge, merge), paths=["side.txt"])
        self.assertIsNone(early)
        self.assertEqual((res["verdict"], len(calls)), ("pass", 2), res)
        self.assertEqual([(p["paths"], p["scoped"]) for p in res["pieces"]],
                         [(["big.py"], "piece-hunks"), (["side.txt"], "piece")])
        self.assertIn("only the hunks the merge itself decided", calls[0])
        for token in ("MAIN_HUNK_1", "BRANCH_HUNK_2"):
            self.assertIn(token, calls[0])
        self.assertNotIn("main_only_00_00", calls[0])
        self.assertIn("+BRANCH_9_29", calls[1])

    def test_pieces_too_large_or_too_many_hold_as_no_judge(self):
        paths, merge = self.seed_paths()
        # one path alone past the cap, even on its hunks: no judge, asked of no model, held early too
        res, calls, early = self.split(merge, "remedy.chars_cap(2000)", paths=paths)
        self.assertEqual((res["verdict"], res["no_result"], res.get("too_large"), calls), ("unsure", False, True, []))
        self.assertRegex(res["why"], r"^\d+ > 2000 chars; the diffs are too large to judge, even in pieces: f0.txt "
                                     r"alone")
        self.assertRegex(early, r"^\d+ > 2000 chars; files 0, both 3; pieces: f0.txt alone; main [0-9a-f]{12}, "
                                r"branch [0-9a-f]{12}; paths f0.txt, f1.txt, f2.txt$")
        # more pieces than PIECES_MAX: the same
        res, calls, _ = self.split(merge, "remedy.chars_cap(one + 100)", pieces_max=2, paths=paths)
        self.assertEqual((res["verdict"], res.get("too_large"), calls), ("unsure", True, []), res)
        self.assertIn("too large to judge, even in 2 pieces (3 paths)", res["why"])
        res, calls, early = self.split(merge, "remedy.chars_cap(one + 100)", pieces_max=1, paths=paths)
        self.assertIn("; pieces: more than 1; ", early)

    def test_a_merge_too_large_for_its_first_judge_goes_to_the_next_whose_cap_takes_it(self):
        # the judges in preference order: the first whose cap takes the merge whole reads it; the smaller judge
        # alone would read it in pieces
        _paths, merge = self.seed_paths()
        out = self.sizing(
            "FAIL=''\n%s"
            "small, wide = remedy.chars_cap(9000), remedy.chars_cap(100000)\n"
            "res=remedy.judge(repo, main, tip, %r, scratch, judges=[remedy.Judge('agy', 'a-small', small, ask),\n"
            "                 remedy.Judge('codex', 'c-wide', wide, ask)])\n"
            "print(json.dumps(res))\n" % (self.SPLIT, merge))
        self.assertEqual((out["verdict"], out["judge"], out["model"], out["scoped"]), ("pass", "codex", "c-wide", False))

    def test_pieces_with_no_time_left_are_no_result_and_ask_nothing(self):
        # an even share of the budget under a minute: the host's, never the merge's word
        paths, merge = self.seed_paths()
        res, calls = self.sizing(
            "FAIL=''\n%s"
            "merge=%r\n"
            "one=max(three([p], (main, tip, merge), 0, 'piece') for p in %r)\n"
            "res=remedy.judge(repo, main, tip, merge, scratch, budget=lambda: 150, judges=[\n"
            "    remedy.Judge('agy', 'a-model', remedy.chars_cap(one + 100), ask)])\n"
            "print(json.dumps([res, calls]))\n" % (self.SPLIT, merge, paths))
        self.assertEqual((res["verdict"], res["no_result"], res["pieces"], calls), ("unsure", True, [], []), res)
        self.assertRegex(res["why"], r"^no time left for the judge's piece 1 of 3 \(f0.txt\): \d+ s$")

    def test_a_piece_cut_short_by_its_share_is_no_result_and_keeps_what_was_paid(self):
        # the launcher's slicing, never the merge's word; a time-out on a whole JUDGE_MAX turn stays the merge's
        paths, merge = self.seed_paths()
        out = self.sizing(
            "FAIL=''\n%s"
            "merge=%r\n"
            "one=max(three([p], (main, tip, merge), 0, 'piece') for p in %r)\n"
            "def slow(prompt, seconds, s):\n"
            "  if 'BRANCH_1_00' in prompt:\n"
            "    return '', {'error': 'timed out after %%d s' %% seconds, 'cost_usd': 0.5, 'seconds': 1}, False\n"
            "  return ask(prompt, seconds, s)\n"
            "print(json.dumps([remedy.judge(repo, main, tip, merge, scratch, budget=b, judges=[\n"
            "    remedy.Judge('agy', 'a-model', remedy.chars_cap(one + 100), slow)]) for b in (900, 9000)]))\n"
            % (self.SPLIT, merge, paths))
        self.assertEqual([(r["verdict"], r["no_result"], r["cost_usd"]) for r in out],
                         [("unsure", True, 0.75), ("unsure", False, 0.75)], out)

    def test_a_merge_in_one_prompt_with_no_time_left_asks_nothing(self):
        _paths, merge = self.seed_paths()
        res, calls = self.sizing(
            "FAIL=''\n%s"
            "res=remedy.judge(repo, main, tip, %r, scratch, budget=lambda: -5, judges=[\n"
            "    remedy.Judge('agy', 'a-model', remedy.chars_cap(100000), ask)])\n"
            "print(json.dumps([res, calls]))\n" % (self.SPLIT, merge))
        self.assertEqual((res["verdict"], res["no_result"], calls), ("unsure", True, []), res)

    def seed_repack(self, block=0):
        """Eight files whose own one-sided block fills most of a cap, so they take eight pieces; the decided hunks are
        past one prompt together, and share a few. BLOCK adds zz.txt: a block of that many lines the branch deleted
        and main edited one line inside, smaller path-scoped than on its hunks, which print the block as context."""
        paths = ["r%d.txt" % k for k in range(8)]
        gap = "".join("gap %d\n" % j for j in range(20))
        old = self.side("BLOCK", 0, block)

        def text(k, mid, end=""):
            return "head\n" + mid + gap + end + "tail\n"

        def write(files):
            for p, t in files.items():
                (self.src / p).write_text(t)
        zz = {"base": old, "MAIN": old.replace("BLOCK_0_10:", "EDITED:"), "BRANCH": "gone\n"}

        def beside(side):
            return {"zz.txt": "head\n" + zz[side] + "tail\n"} if block else {}
        self.g("checkout", "-q", "-b", "rp-base", "main~1")
        write({**{p: text(k, "base\n") for k, p in enumerate(paths)}, **beside("base")})
        self.g("add", "-A"); self.g("commit", "-q", "-m", "rp base")
        long = [self.side("ONLY", k, 80) for k in range(8)]
        for branch, word in (("rp-main", "MAIN"), ("rp-topic", "BRANCH")):
            self.g("checkout", "-q", "-b", branch, "rp-base")
            write({**{p: text(k, self.side(word, k, 8), long[k] if word == "MAIN" else "")
                      for k, p in enumerate(paths)}, **beside(word)})
            self.g("commit", "-qam", branch)
        self.main, self.tip = self.g("rev-parse", "rp-main"), self.g("rev-parse", "rp-topic")
        return paths, self.merge_files({**{p: text(k, self.side("MAIN", k, 8) + self.side("BRANCH", k, 8), long[k])
                                           for k, p in enumerate(paths)}, **beside("BRANCH")})

    def test_pieces_past_the_limit_are_packed_again_on_their_hunks(self):
        paths, merge = self.seed_repack()
        res, calls, early = self.split(merge, "remedy.chars_cap(one + 100)", pieces_max=4, paths=paths)
        self.assertIsNone(early)
        self.assertEqual((res["verdict"], res["scoped"]), ("pass", "pieces"), res)
        self.assertEqual({p["scoped"] for p in res["pieces"]}, {"piece-hunks"})
        self.assertLessEqual(len(calls), 4)
        self.assertEqual(sorted(x for p in res["pieces"] for x in p["paths"]), paths)

    def test_a_path_smaller_whole_than_on_its_hunks_does_not_stop_the_second_packing(self):
        paths, merge = self.seed_repack(block=85)
        res, calls, early = self.split(merge, "remedy.chars_cap(one + 100)", pieces_max=4, paths=paths)
        self.assertIsNone(early)
        self.assertEqual((res["verdict"], res["scoped"]), ("pass", "pieces"), res)
        self.assertLessEqual(len(calls), 4)
        self.assertEqual(sorted(x for p in res["pieces"] for x in p["paths"]), [*paths, "zz.txt"])

    def held_early(self, base, main, branch, merge, paths):
        """too_large's word on a merge the judge reads: {path: text or None (gone)} for each commit, the cap the
        largest of PATHS' pieces and a little more."""
        def commit(files):
            for p, t in files.items():
                (self.src / p).write_text(t) if t is not None else (self.src / p).unlink()
            self.g("add", "-A"); self.g("commit", "-q", "-m", "side")
        self.g("checkout", "-q", "-b", "he-base", "main~1"); commit(base)
        self.g("checkout", "-q", "-b", "he-main"); commit(main)
        self.g("checkout", "-q", "-b", "he-topic", "he-base"); commit(branch)
        self.main, self.tip = self.g("rev-parse", "he-main"), self.g("rev-parse", "he-topic")
        res, _calls, early = self.split(self.merge_files(merge), "remedy.chars_cap(one + 500)", paths=paths)
        self.assertEqual(res["verdict"], "pass", res)
        return early

    def test_a_block_one_side_deleted_and_the_other_reworded_is_not_held_early(self):
        def text(mid):
            return "head\n" + mid + "tail\n"
        self.assertIsNone(self.held_early({"m.txt": text(self.side("OLD", 0, 60))},
                                          {"m.txt": text(self.side("MAIN", 0, 60))},
                                          {"m.txt": text("gone\n")}, {"m.txt": text("gone\n")}, ["m.txt"]))

    def test_a_file_one_side_split_while_the_other_added_to_it_is_not_held_early(self):
        thirds = [self.side("PART", k, 10) for k in range(3)]
        more = self.side("MAIN", 9, 100)
        split = {"new%d.txt" % k: t for k, t in enumerate(thirds)}
        self.assertIsNone(self.held_early({"old.txt": "".join(thirds)}, {"old.txt": "".join(thirds) + more},
                                          {"old.txt": None, **split}, {"new2.txt": thirds[2] + more},
                                          ["old.txt", "new2.txt"]))

    def test_the_size_check_counts_the_merges_own_diff_and_its_turns(self):
        paths, merge = self.seed_paths()
        why, turns, late = self.sizing(
            "FAIL=''\n%s"
            "merge=%r\n"
            "one=max(three([p], (main, tip, merge), 0, 'piece') for p in %r)\n"
            "cap=remedy.chars_cap(one + 100)\n"
            "_, turns=remedy.sized(repo, main, tip, [], [cap])\n"
            "remedy.PIECES_MAX=2\n"
            "print(json.dumps([remedy.sized(repo, main, tip, [], [cap])[0], turns,\n"
            "                  remedy.judge(repo, main, tip, merge, scratch, ask=ask, cap=cap).get('too_large')]))\n"
            % (self.SPLIT, merge, paths))
        self.assertIn("; pieces: more than 2; ", why, "held before the resolver, as the judge would after it")
        self.assertEqual((turns, late), (4, True), "a third over the three pieces")

    def test_a_piece_shows_a_path_whose_name_is_not_utf8(self):
        name = os.fsdecode(b"caf\xe9.txt")
        paths, merge = self.seed_paths(2)

        def commit(parent, word, *more):
            idx = self.t / "idx8"
            e = dict(self.env, GIT_INDEX_FILE=str(idx))
            blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=word, text=True,
                                  capture_output=True, check=True, env=self.env).stdout.strip()
            subprocess.run(["git", "-C", str(self.src), "read-tree", parent], check=True, env=e)
            subprocess.run(["git", "-C", str(self.src), "update-index", "--add", "--cacheinfo",
                            "100644,%s,%s" % (blob, name)], check=True, env=e)
            tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], capture_output=True, text=True,
                                  check=True, env=e).stdout.strip()
            idx.unlink()
            return self.g("commit-tree", tree, *[w for p in more or (parent,) for w in ("-p", p)], "-m", "caf")
        self.main, self.tip = commit(self.main, "MAINCAFE\n"), commit(self.tip, "BRANCHCAFE\n")
        merge = commit(merge, "BRANCHCAFE\n", self.tip, self.main)
        res, calls, _ = self.split(merge, "remedy.chars_cap(one + 100)", paths=paths)
        self.assertEqual(res["scoped"], "pieces", res)
        self.assertTrue(any("MAINCAFE" in c for c in calls), "the change the merge dropped is shown")

    def test_a_vendor_judge_reads_the_hunks_beside_a_name_that_is_not_utf8(self):
        name = os.fsdecode(b"caf\xe9.txt")
        rows = ["row %d %s\n" % (k, "x" * 40) for k in range(4000)]

        def commit(parent, row, word, parents):
            files = {"big.txt": "".join([*rows[:9], row, *rows[10:]]), name: word}
            idx = self.t / "idx-hunk8"
            e = dict(self.env, GIT_INDEX_FILE=str(idx))
            subprocess.run(["git", "-C", str(self.src), "read-tree", parent], check=True, env=e)
            for path, body in files.items():
                blob = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--stdin"], input=body,
                                      text=True, capture_output=True, check=True, env=self.env).stdout.strip()
                subprocess.run(["git", "-C", str(self.src), "update-index", "--add", "--cacheinfo",
                                "100644,%s,%s" % (blob, path)], check=True, env=e)
            tree = subprocess.run(["git", "-C", str(self.src), "write-tree"], text=True, capture_output=True,
                                  check=True, env=e).stdout.strip()
            idx.unlink()
            return self.g("commit-tree", tree, *[w for p in parents for w in ("-p", p)], "-m", "hunk8")
        old = self.g("rev-parse", "main~1")
        base = commit(old, rows[9], "BASECAFE\n", [old])
        # each side also rewrites the far end of big.txt alone, so only the hunk rung fits a vendor's cap
        tail = rows[2000:]
        rows[2000:] = [r.replace("x", "m") for r in tail]
        self.main = commit(base, "MAIN_ROW\n", "MAINCAFE\n", [base])
        main_rows = rows[:]
        rows[2000:] = tail
        self.tip = commit(base, "BRANCH_ROW\n", "BRANCHCAFE\n", [base])
        rows[:] = main_rows
        merge = commit(self.main, "MAIN_ROW\nBRANCH_ROW\n", "MAINCAFE\nBRANCHCAFE\n", [self.tip, self.main])
        out = self.sizing(
            "FAIL=''\n%s"
            "names=['big.txt', %r]\n"
            "out=[]\n"
            "for cli in ('codex', 'antigravity'):\n"
            "  calls.clear()\n"
            "  cap=v.prompt_cap(cli)\n"
            "  early=remedy.sized(repo, main, tip, names, [cap])\n"
            "  res=remedy.judge(repo, main, tip, %r, scratch, files=names, judges=[remedy.Judge(cli, cli, cap, ask)])\n"
            "  out.append([early, res, list(calls)])\n"
            "print(json.dumps(out))\n" % (self.SPLIT, name, merge))
        for early, res, calls in out:
            self.assertIsNone(early[0], early)
            self.assertEqual((res["verdict"], res["no_result"], res["scoped"]), ("pass", False, "hunks"), res)
            self.assertIn("caf\\351.txt", calls[0], "git's own quoting names the file")
            self.assertIn("+BRANCHCAFE", calls[0])

    def test_a_commit_the_repo_lacks_is_no_result(self):
        # fix round 2, finding 5: a merge the judge cannot read is the host's (run-vendor's MergeJudgeLost), never a hold
        rc, out = self.judge("0" * 40)
        self.assertEqual((rc, out["verdict"], out["no_result"]), (5, "unsure", True), out)
        self.assertIn("nothing to judge", out["why"])

    def asked_on(self, login, **env):
        """The judge's why under remedy.claude_ask(login=LOGIN) (a Python expression), in this env plus ENV."""
        merge = self.merge_of("base line\nbranch line\nmain line\n")
        jl = self.t / "jl"
        jl.mkdir(exist_ok=True)
        code = ("import json, sys; sys.path.insert(0, %r); import remedy; print(json.dumps(remedy.judge(%r, %r, %r, %r, "
                "%r, ask=remedy.claude_ask(login=%s))))" % (str(REMEDY.parent), str(self.src), self.main, self.tip,
                                                             merge, str(jl), login))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env=dict(self.env, STUB_JUDGE="login", **env), timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        return json.loads(r.stdout.splitlines()[-1])["why"]

    def test_the_judge_asks_on_the_login_it_is_handed(self):
        # fix round 2, finding 2: the launcher's inherited login (its dir and its token) never reaches the judge
        inherited = dict(CLAUDE_CONFIG_DIR=str(self.t / "inherited"), CLAUDE_CODE_OAUTH_TOKEN="fake")
        self.assertEqual(self.asked_on(repr(str(self.t / "login-a")), **inherited),
                         "login %s token no" % (self.t / "login-a"))
        # a run record naming no dir: the default login, the inherited dir and token gone too
        self.assertEqual(self.asked_on("remedy.DEFAULT_LOGIN", **inherited), "login none token no")
        # no login handed (`remedy.py judge` from a shell): the caller's own, as it is
        self.assertEqual(self.asked_on("None", **inherited), "login %s token yes" % (self.t / "inherited"))


class Compact(unittest.TestCase):
    """compact() gives difflib's own edits, found faster, and stops at the widest judge's cap (compact-no-budget).
    Seeds, counts and sizes are fixed: a new shape is a new seed, never a case of its own."""
    ALPHABETS = ("a", "ab", "0,", "01, ", " \n}", "abcdefgh", "etaoin shrdlu,.()\n", "ab\u00e9\u4e2d\U0001f600\ud800",
                 "".join(map(chr, range(33, 127))))

    @classmethod
    def setUpClass(cls):
        top = tempfile.mkdtemp(prefix="test-remedy-compact.")
        cls.addClassCleanup(shutil.rmtree, top, True)
        for p in (patch.dict(os.environ, HOME=top, REGATTA_CONFIG=top), patch.object(sys, "path", list(sys.path))):
            p.start()
            cls.addClassCleanup(p.stop)
        sys.path.insert(0, str(REMEDY.parent))
        import remedy
        cls.remedy = remedy

    def text(self, r, n):
        """N characters of one kind: noise, a few words, one word repeated, or numbered rows."""
        kind, al, s = r.randrange(4), r.choice(self.ALPHABETS), ""
        if kind == 0:
            return "".join(r.choice(al) for _ in range(n))
        words = ["".join(r.choice(al) for _ in range(r.randrange(1, 9))) for _ in range(r.randrange(1, 12))]
        row = r.randrange(1000)
        while len(s) < n:
            s += (r.choice(words) if kind == 1 else words[0] if kind == 2
                  else "    row_%d = f(%d, %s)\n" % (row, row * 7 % 13, r.choice(al)))
            row += 1
        return s[:n]

    def mutate(self, r, s):
        for _ in range(r.randrange(12)):
            i, kind = r.randrange(len(s) + 1), r.randrange(4)
            s = (s[:i] + self.text(r, r.randrange(1, 30)) + s[i:] if kind == 0 else
                 s[:i] + s[i + r.randrange(1, 30):] if kind == 1 else
                 s[:i] + r.choice("xy,\n ") + s[i + 1:] if kind == 2 else s.replace(",", ", "))
        return s

    @staticmethod
    def unified(path, a, b, context=3):
        body = difflib.unified_diff(a.splitlines(True), b.splitlines(True), "a/" + path, "b/" + path, n=context)
        lines = [line.rstrip("\n") for line in body]
        return "\n".join(["diff --git a/%s b/%s" % (path, path), *lines]) if lines else ""

    def counted(self, name):
        """The calls of remedy's NAME from here to the case's end, as a list that grows."""
        calls, real = [], getattr(self.remedy, name)
        p = patch.object(self.remedy, name, lambda *a, **k: calls.append(1) or real(*a, **k))
        p.start()
        self.addCleanup(p.stop)
        return calls

    def test_the_faster_search_gives_difflibs_own_opcodes(self):
        r, searched = random.Random(1), []
        real = self.remedy._Matcher.find_longest_match
        with patch.object(self.remedy._Matcher, "find_longest_match",
                          lambda *a, **k: searched.append(1) or real(*a, **k)):
            for n in range(600):
                a = self.text(r, r.choice([0, 1, 5, 40, 200, 600]))
                b = self.mutate(r, a) if r.random() < .7 else self.text(r, r.choice([0, 1, 5, 40, 200, 600]))
                ours, stock = (m(None, a, b, autojunk=False).get_opcodes()
                               for m in (self.remedy._Matcher, difflib.SequenceMatcher))
                self.assertEqual(ours, stock, (n, a, b))
        self.assertGreater(len(searched), 600, "this Python's difflib asks the faster search")

    def test_the_common_prefix_equals_a_plain_loops(self):
        r, longest = random.Random(2), 0
        for _ in range(400):
            run = self.text(r, r.choice([0, 1, 63, 64, 65, 200, 1023, 1024, 1025, 3000]))
            i, j = r.randrange(9), r.randrange(9)
            a, b = ("." * k + run + self.text(r, r.choice([0, 1, 70])) for k in (i, j))
            n = 0
            while i + n < len(a) and j + n < len(b) and a[i + n] == b[j + n]:
                n += 1
            self.assertEqual(self.remedy._common_prefix(a, i, b, j), n, (a, i, b, j))
            longest = max(longest, n)
        self.assertGreater(longest, 1024)

    def test_no_merge_is_decided_otherwise_than_with_difflib_and_no_limit(self):
        # SIDES={}: the readers are stubs, with no repository to sort one-sided paths from
        # the other side is main's compact(): stock difflib, never stopped, and each group's ladder read by itself
        rm, r, seen = self.remedy, random.Random(3), {"plain": 0, "compact": 0, "refused": 0}
        real, compacts, stops = rm.compact, [], []
        room = min(len(t % ("", "", "")) for t in rm.TEMPLATES.values())

        def bounded(diffs, limit=None):
            out = real(diffs, limit)
            compacts.append(1)
            stops.extend([1] if out is None else [])
            return out

        for n in range(250):
            paths, targets = ["f%d.py" % k for k in range(r.randrange(1, 7))], ("m", "t", "x")[:r.choice([2, 3])]
            table = {}
            for p in paths:
                base = self.text(r, r.randrange(60, 201))
                for x in targets:
                    side = self.mutate(r, base)
                    table.update({(k, x, p): self.unified(p, base, side, k) for k in (0, 3)})
            whole = sum(len(d) for (k, _, _), d in table.items() if k)
            caps = [rm.chars_cap(int(room + whole * r.uniform(.02, 1.2))) for _ in range(r.choice([1, 1, 2]))]

            def read(k):
                return lambda g, base, targets, paths: ["\n".join(filter(None, (table[k, x, p] for p in paths)))
                                                        for x in targets]

            def decision(group, **other):
                with patch.multiple(rm, scoped=read(3), hunk_scoped=read(0),
                                    units=lambda g, base, targets, paths: [group([p]) for p in paths], **other):
                    try:
                        return rm.plan(None, "b", targets, paths, caps, sides={})
                    except rm.TooLarge:
                        return "refused"

            compacts.clear()
            ours = decision(list, compact=bounded)
            stock = decision(tuple, compact=lambda diffs, limit=None: real(diffs), _Matcher=difflib.SequenceMatcher)
            self.assertEqual(ours, stock, n)
            if ours == "refused":
                self.assertTrue(compacts, "refused after compact ran")
            seen["refused" if ours == "refused" else "compact" if compacts else "plain"] += 1
        self.assertGreater(min(seen.values()), 10, seen)
        self.assertGreater(len(stops), 10, "the limit was met")

    def test_a_limit_of_the_texts_own_length_returns_them_and_one_less_none(self):
        compact, r = self.remedy.compact, random.Random(4)
        for _ in range(40):
            base = self.text(r, 200)
            diffs = [self.unified("f.py", base, self.mutate(r, base)) for _ in range(r.randrange(1, 4))]
            full = compact(diffs)
            size = sum(map(len, full))
            self.assertEqual(compact(diffs, size), full)
            self.assertIsNone(compact(diffs, size - 1))
        self.assertIsNone(compact([""], 0))

    def test_a_compact_matches_no_more_windows_for_a_longer_block(self):
        noise = [base64.b64encode(random.Random(k).getrandbits(8 * 3 << 20).to_bytes(3 << 20, "big")).decode()
                 for k in (5, 6)]
        windows, seen = self.counted("_Matcher"), []
        for n in (2 << 20, 4 << 20):
            windows.clear()
            diff = "diff --git a/x b/x\n@@ -1 +1 @@\n-%s\n+%s" % tuple(x[:n] for x in noise)
            self.assertIsNone(self.remedy.compact([diff], 65536))
            seen.append(len(windows))
            windows.clear()
            self.assertIsNone(self.remedy.compact([diff], 100))
            self.assertEqual(len(windows), 0, "past the limit before the block: no window is matched")
        self.assertEqual(seen[0], seen[1])
        self.assertLess(0, seen[0])
        self.assertLess(seen[0], 200, "about 65536 characters' worth of 1024-character windows")

    def test_a_refusal_compacts_at_most_twice_a_path_group_and_twice_more(self):
        rm = self.remedy

        def line(p, x, n):
            return "%s %s %s" % (p, x, "k" * n)

        def one(p, x, plain):
            # path-scoped, noise no compact shortens; on the hunks, one long line that compacts to a few hundred
            body = "".join("+%s\n" % line(p, x, 90) for _ in range(60)) if plain else ""
            return "diff --git a/%s b/%s\n@@ -1 +1 @@\n%s-%s\n+%s" % (p, p, body, line(p, "o", 6000), line(p, x, 6000))

        def read(plain):
            return lambda g, base, targets, paths: ["\n".join(one(p, x, plain) for p in paths) for x in targets]

        compacts = self.counted("compact")
        with patch.multiple(rm, scoped=read(True), hunk_scoped=read(False),
                            units=lambda g, base, targets, paths: [[p] for p in paths]):
            piece = len(rm.prompt_for(rm.compact(read(False)(None, "b", "mtx", ["p0"])), "piece-hunks"))
            for paths, cap, most in ((1, 3000, 2), (2, piece + 50, 6), (5, piece + 50, 12)):
                compacts.clear()
                # one piece too few: the first packing reads every group before it gives up
                with patch.object(rm, "PIECES_MAX", max(paths - 1, 1)), self.assertRaises(rm.TooLarge) as refused:
                    rm.plan(None, "b", "mtx", ["p%d" % k for k in range(paths)], [rm.chars_cap(cap)], sides={})
                self.assertEqual(len(compacts), most, (paths, str(refused.exception)))

    def test_a_compact_text_past_the_first_judges_cap_goes_to_a_wider_one(self):
        # the limit is the widest judge's: stopped at the first's, compact() would refuse a merge the second reads
        rm, noise = self.remedy, "".join(chr(33 + k * 7 % 90) for k in range(1500))

        def read(g, base, targets, paths):
            return ["\n".join("diff --git a/%s b/%s\n@@ -1 +1 @@\n-%s base\n+%s %s%s"
                              % (p, p, "k" * 9000, "k" * 9000, x, noise) for p in paths) for x in targets]

        for groups in (["f"], ["f", "g"]):   # one ladder read, then one a group
            with patch.multiple(rm, scoped=read, hunk_scoped=read,
                                units=lambda g, base, targets, paths: [[p] for p in paths]):
                parts = rm.plan(None, "b", "mtx", groups, [rm.chars_cap(3000), rm.chars_cap(9000)], sides={})
            self.assertEqual([p.judge for p in parts], [1] * len(groups), "a piece a group")
            self.assertTrue(all(d.startswith("Compact diff") for p in parts for d in p.three), groups)

    def test_a_path_groups_own_compact_stops_at_the_cap_too(self):
        # as many windows for blocks twice as long: a group's ladder is given the limit, as the first one is
        windows, seen, noise = self.counted("_Matcher"), [], random.Random(7)
        old, new = ("".join(noise.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=80_000)) for _ in "ab")
        for n in (40_000, 80_000):
            def read(g, base, targets, paths, n=n):
                return ["\n".join("diff --git a/%s b/%s\n@@ -1 +1 @@\n-%s\n+%s" % (p, p, old[:n], new[:n])
                                  for p in paths) for _ in targets]
            windows.clear()
            with patch.multiple(self.remedy, scoped=read, hunk_scoped=read,
                                units=lambda g, base, targets, paths: [[p] for p in paths]):
                with self.assertRaises(self.remedy.TooLarge):
                    self.remedy.plan(None, "b", "mt", ["f", "g"], [self.remedy.chars_cap(9000)])
            seen.append(len(windows))
        self.assertEqual(seen[0], seen[1])
        self.assertGreater(seen[0], 0)

    def test_a_block_of_one_repeated_value_costs_seconds(self):
        # difflib's own search took 52 and 46 s of CPU; this one under 2 (docs/compact-no-budget-redo-2026-12-24.md)
        for old, new in ((",".join(["0"] * 2000), ", ".join(["0"] * 2000)), ("\n" * 1500, "}\n" * 1500)):
            began = time.process_time()
            text = self.remedy.compact([self.unified("x", old, new)])[0]
            self.assertLess(time.process_time() - began, 15)
            self.assertGreater(len(text), 10000, "the block was matched, not skipped")


def git_floor(cls):
    """A private merge's own floor, said once for a class."""
    found = subprocess.run(["git", "version"], capture_output=True, text=True).stdout
    if tuple(map(int, re.match(r"git version (\d+)\.(\d+)", found).groups())) < (2, 38):   # cq: git-floor the floor check itself
        raise RuntimeError("the private merge needs git 2.38 or newer; this is " + found)


class PrivateMerge(unittest.TestCase):
    """remedy-wall S2: the merge opened in a private candidate and copied for the editor, the live checkout untouched."""
    g, setUpClass = Judge.g, classmethod(git_floor)

    def setUp(self):
        Judge.setUp(self)
        for p in (patch.dict(os.environ, self.env, clear=True), patch.object(sys, "path", [str(REMEDY.parent), *sys.path])):
            p.start()
            self.addCleanup(p.stop)
        import remedy
        self.remedy, self.scratch = remedy, self.t / "scratch"
        self.scratch.mkdir()

    def commit(self, branch, files):
        """FILES committed on BRANCH; back on topic, whose tip and main's are read again."""
        self.g("checkout", "-q", branch)
        for name, text in files.items():
            (self.src / name).parent.mkdir(parents=True, exist_ok=True)
            (self.src / name).write_text(text)
        self.g("add", "-A"); self.g("commit", "-q", "-m", "more on " + branch)
        self.g("checkout", "-q", "topic")
        self.main, self.tip = self.g("rev-parse", "main"), self.g("rev-parse", "topic")

    def probe(self):
        """The live checkout's own conflicts, its merge undone, as remedy_merge meets them."""
        subprocess.run(["git", "-C", str(self.src), "merge", "-q", self.main], capture_output=True, env=self.env)
        left = self.remedy.stages(functools.partial(self.remedy.git, self.src), "-u")
        self.g("merge", "--abort")
        return left

    def open(self, second=None, **kw):
        if kw.get("question") != "sandbox" and "probe" not in kw:
            kw["probe"] = self.probe()
        return self.remedy.private_merge(str(self.src), self.tip, second or self.main, str(kw.pop("scratch", self.scratch)), **kw)

    def refused(self, kind, words, **kw):
        with self.assertRaisesRegex(self.remedy.Held, words) as got, self.open(**kw):
            self.fail("prepared")
        self.assertIs(type(got.exception), kind)
        self.assertEqual(os.listdir(self.scratch), [])

    def live(self):
        return [self.g(*a) for a in (("status", "--porcelain", "--ignored"), ("worktree", "list"), ("for-each-ref",), ("config", "-l", "--local"))]

    def snapshot(self, files, parent=None):
        """A builder's saved work on PARENT, reachable from a WIP ref alone."""
        self.g("checkout", "-q", "--detach", parent or self.tip)
        for name, text in files.items():
            (self.src / name).write_text(text)
        self.g("add", "-A"); self.g("commit", "-q", "-m", "snapshot")
        snap = self.g("rev-parse", "HEAD")
        self.g("update-ref", "refs/wip/topic", snap)
        self.g("checkout", "-q", "topic")
        return snap

    @staticmethod
    def inodes(top):
        return {(st.st_dev, st.st_ino) for d, _, names in os.walk(top) for st in (os.lstat(os.path.join(d, n)) for n in names)}

    def test_a_conflict_opens_at_the_pinned_ids_and_shares_nothing_writable(self):
        (self.t / "outside").write_text("live\n")
        (self.src / "link").symlink_to(self.t / "outside")
        self.commit("topic", {})
        probe, pinned = self.probe(), self.main
        self.commit("main", {"notes.txt": "main moved on\n"})
        self.g("branch", "-f", "elsewhere", "topic")
        before = self.live()
        # none of the caller's git settings reach the candidate: a hook, a template's hook, another conflict style
        hooks = self.t / "hooks"
        hooks.mkdir()
        for n in ("post-checkout", "pre-merge-commit"):
            (hooks / n).write_text("#!/bin/sh\ntouch '%s'\n" % (self.t / "ran"))
            (hooks / n).chmod(0o755)
        with patch.dict(os.environ, GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="core.hooksPath", GIT_CONFIG_VALUE_0=str(hooks),
                        GIT_CONFIG_KEY_1="merge.conflictStyle", GIT_CONFIG_VALUE_1="diff3", GIT_TEMPLATE_DIR=str(self.t)):
            with self.open(pinned, probe=probe) as m:
                self.assertEqual((m.git("rev-parse", "HEAD"), m.git("rev-parse", "MERGE_HEAD")), (self.tip, pinned))
                self.assertEqual((m.git("remote"), m.git("for-each-ref")), ("", ""))
                self.assertEqual({p: e.stages for p, e in m.inventory.items() if 0 not in e.stages}, probe)
                self.assertEqual((m.markers, m.turns), ({b"notes.txt": [7]}, 1))
                self.assertNotIn("|||||||", (m.candidate / "notes.txt").read_text())
                self.assertEqual(m.inventory[b"link"].work, m.inventory[b"link"].stages[0])
                self.assertEqual(os.readlink(m.editor / "link"), str(self.t / "outside"))
                self.assertEqual((m.editor / "notes.txt").read_bytes(), (m.candidate / "notes.txt").read_bytes())
                roots = [self.inodes(x) for x in (self.src, m.candidate, m.editor)]
                self.assertEqual(len(set().union(*roots)), sum(map(len, roots)), "a file with two names")
                with self.remedy.box(m.editor, m.editor_temp) as b:   # refuses a tree with a second link
                    self.assertEqual(Path(b.temp).parent, m.editor_temp)
                # a turn may outlast the preparation's time, and whoever commits names itself
                with patch.object(self.remedy.time, "time", return_value=time.time() + 9999):
                    made = m.git("commit-tree", self.tip + "^{tree}", "-m", "x", timeout=300, env=dict(
                        m.env, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@example.invalid",
                        GIT_COMMITTER_NAME="c", GIT_COMMITTER_EMAIL="c@example.invalid"))
                self.assertEqual(m.git("log", "-1", "--format=%an %cn", made), "a c")
                root = m.root
        self.assertFalse(root.exists())
        self.assertFalse((self.t / "ran").exists())
        self.assertEqual(self.live(), before)

    def test_a_snapshot_only_a_wip_ref_holds_merges_clean_with_its_new_file(self):
        snap = self.snapshot({"new.txt": "the builder's work\n"})
        self.commit("topic", {"later.txt": "since\n"})
        with self.open(snap, question="sandbox") as m:
            self.assertEqual((m.markers, m.git("rev-parse", "MERGE_HEAD")), ({}, snap))
            self.assertEqual(m.inventory[b"new.txt"].work, m.inventory[b"new.txt"].stages[0])
            self.assertTrue((m.editor / "new.txt").is_file())
        self.refused(self.remedy.Unfit, "not one commit", second=self.snapshot({"b": "2\n"}, snap), question="sandbox")
        self.refused(self.remedy.Held, "names no commit", second="main")

    def test_a_conflict_that_does_not_reproduce_or_cannot_be_judged_holds(self):
        probe = self.probe()
        probe[b"notes.txt"][2] = probe[b"notes.txt"][3]
        self.refused(self.remedy.Unfit, "other conflicts than the checkout's: notes.txt", probe=probe)
        self.refused(self.remedy.Held, "names its question", probe={})
        self.refused(self.remedy.Held, "names its question", question="mrge")
        self.refused(self.remedy.Held, "not prepared within", timeout=0)
        slow = subprocess.TimeoutExpired([*self.remedy.GIT, "status"], 2)
        with self.open() as m, patch.object(self.remedy.subprocess, "run", side_effect=slow):
            with self.assertRaisesRegex(self.remedy.Held, "^git status --porcelain: timed out after 2 s$"):
                m.git("status", "--porcelain")
            with self.assertRaisesRegex(self.remedy.Held, "^git fetch -q origin: timed out after 2 s$"):
                m.git("-c", "gc.auto=0", "-c", "x.y=z", "fetch", "-q", "origin")
        self.refused(self.remedy.TooLarge, "> 50 ", caps=[self.remedy.chars_cap(50)])

    def test_the_drivers_are_the_checkouts_own_or_the_merge_holds(self):
        head = "# TODO\n\n"
        self.commit("main", {"TODO.md": head + "- [a] one\n"})
        self.g("merge", "-q", "-s", "ours", self.main)
        self.commit("topic", {"TODO.md": head + "- [a] one\n- [b] branch\n", "notes.txt": "branch again\n"})
        self.commit("main", {"TODO.md": head + "- [a] one\n- [c] main\n", "notes.txt": "main again\n",
                             ".gitattributes": "TODO.md merge=union\n"})
        info = self.src / ".git" / "info" / "attributes"
        info.write_text("TODO.md merge=union\n")
        self.refused(self.remedy.Unfit, "driver the private one lacks: TODO.md")   # the checkout has git's own union
        subprocess.run([sys.executable, str(HERE.parents[1] / "wharf" / "bin" / "list-merge"), "install", str(self.src)],
                       check=True, capture_output=True, env=self.env)
        subprocess.run(["git", "-C", str(self.src), "merge", "-q", self.main], capture_output=True, env=self.env)
        merged = (self.src / "TODO.md").read_text()
        self.g("merge", "--abort")
        with self.open() as m:
            self.assertEqual((m.editor / "TODO.md").read_text(), merged)
            self.assertIn("[b] branch", merged)
        info.write_text("notes.txt merge=mine\n")
        self.refused(self.remedy.Unfit, "driver the private one lacks: .*notes.txt")

    def test_the_marker_widths_are_the_ones_git_wrote(self):
        self.commit("topic", {".gitattributes": "notes.txt conflict-marker-size=12\n"})
        self.g("merge", "-q", "-s", "ours", self.main)
        self.commit("topic", {"notes.txt": "branch again\n"})
        self.g("branch", "-f", "main", "HEAD~1")
        self.commit("main", {".gitattributes": "notes.txt conflict-marker-size=30\n", "notes.txt": "main again\n"})
        with self.open() as m:   # by the branch's own attributes, not the merged ones
            self.assertEqual(m.markers, {b"notes.txt": [12]})
            self.assertIn("<" * 12 + " ", (m.editor / "notes.txt").read_text())
        body = "".join("line %d\n" % n for n in range(20)) + "<" * 10 + " HEAD\n"   # the last line is the file's own
        self.g("checkout", "-q", "-B", "topic", "main")
        self.commit("topic", {"a.txt": body})
        self.g("branch", "-f", "main", "topic")
        for branch, name in (("main", "b.txt"), ("topic", "c.txt")):
            self.g("checkout", "-q", branch)
            self.g("mv", "a.txt", name)
            self.commit(branch, {name: body.replace("line 9\n", branch + "\n")})
        with self.open() as m:   # an inner conflict's markers are wider
            self.assertEqual(m.markers[b"b.txt"], [8])
        # a driver keeps to its own width, and a fixture's marker shapes are nobody's conflict
        subprocess.run([sys.executable, str(HERE.parents[1] / "wharf" / "bin" / "list-merge"), "install", str(self.src)],
                       check=True, capture_output=True, env=self.env)
        shape = "%s HEAD\n%s\n%s kept\n" % ("<" * 10, "=" * 10, ">" * 10)
        self.g("checkout", "-q", "-B", "topic", "main")
        self.commit("topic", {"TODO.md": "- [a] one\n", "notes.txt": shape + "x\n",
                              ".gitattributes": "TODO.md merge=union conflict-marker-size=12\n"})
        self.g("branch", "-f", "main", "topic")
        for branch in ("main", "topic"):
            self.commit(branch, {"TODO.md": "- [a] %s\n" % branch, "notes.txt": shape + branch + "\n"})
        with self.open() as m:
            self.assertEqual(m.markers, {b"TODO.md": [7], b"notes.txt": [7]})
        rules = ".claude/rules/traps-x.md"   # list-merge leaves this one to git's plain merge, whose label is a temp file's
        self.g("checkout", "-q", "-B", "topic", "main")
        self.commit("topic", {rules: "# Traps\n\n- **A.** one\n", ".gitattributes": rules + " merge=traps conflict-marker-size=12\n"})
        self.g("branch", "-f", "main", "topic")
        for branch in ("main", "topic"):
            self.commit(branch, {rules: "# Traps of %s\n\n- **A.** one\n" % branch})
        with self.open() as m:
            self.assertEqual(m.markers, {rules.encode(): [7]})

    def test_a_conversion_holds_where_one_would_happen(self):
        for said in ("eol=crlf", "ident", "working-tree-encoding=ISO-8859-1"):   # each with `text`
            self.commit("topic", {".gitattributes": "notes.txt text %s\n" % said})
            self.refused(self.remedy.Unfit, "git converts notes.txt")
        self.commit("topic", {".gitattributes": "other.txt text eol=crlf\n", "other.txt": "a\n"})
        with self.open() as m:   # a file the merge leaves alone may convert: its entry says so
            self.assertNotEqual(m.inventory[b"other.txt"].work, m.inventory[b"other.txt"].stages[0])
        self.commit("topic", {".gitattributes": "* text=auto eol=crlf\nnotes.txt -text\n"})
        self.commit("main", {"gone.txt": "a\n"})
        self.g("merge", "-q", "-X", "ours", "--no-edit", self.main)
        self.commit("topic", {"notes.txt": "branch again\n"})
        self.commit("main", {"notes.txt": "main again\n"})
        self.g("checkout", "-q", "main"); self.g("rm", "-q", "gone.txt"); self.g("commit", "-qm", "gone"); self.g("checkout", "-q", "topic")
        self.main = self.g("rev-parse", "main")
        with self.open() as m:   # `-text` and a path the merge deletes convert nothing
            self.assertNotIn(b"gone.txt", m.inventory)

    def test_bytes_git_would_not_take_back_hold_and_a_binary_conflict_does_not(self):
        crlf = subprocess.run(["git", "-C", str(self.src), "hash-object", "-w", "--no-filters", "--stdin"], input=b"a\r\n",
                              capture_output=True, check=True, env=self.env).stdout.decode().strip()
        fit = self.main
        self.g("checkout", "-q", "main")
        self.g("update-index", "--add", "--cacheinfo", "100644,%s,w.txt" % crlf)
        self.g("commit", "-qm", "stored with CRLF"); self.g("checkout", "-q", "-f", "topic")
        self.main = self.g("rev-parse", "main")
        probe = self.probe()
        with self.open(probe=probe):
            pass   # no attribute, no conversion
        for said in ("text", "text=input", "crlf", "crlf=input"):
            self.commit("topic", {".gitattributes": "w.txt %s\n" % said})
            self.refused(self.remedy.Unfit, "git converts w.txt", probe=probe)   # which the live merge could not abort over
        self.commit("topic", {".gitattributes": "* text=auto\n"})
        with self.open(probe=probe):
            pass   # git keeps the CRLF its index has already
        self.g("checkout", "-q", "topic")
        self.commit("topic", {"w.txt": "b\n"})   # and turns it to LF where this side's file holds none
        probe[b"w.txt"] = {n: ("100644", self.g("rev-parse", c + ":w.txt")) for n, c in ((2, "topic"), (3, "main"))}
        self.refused(self.remedy.Unfit, "git converts w.txt", probe=probe)
        self.g("rm", "-q", "w.txt"); self.g("commit", "-qm", "gone")
        self.g("branch", "-f", "main", fit)
        self.main, probe = fit, self.probe()
        for key, value, said in (("core.autocrlf", "true", "# none\n"), ("core.eol", "crlf", "notes.txt text\n")):   # the checkout's own
            self.commit("topic", {".gitattributes": said})
            self.g("config", key, value)
            self.refused(self.remedy.Unfit, "git converts notes.txt", probe=probe)
            self.commit("topic", {".gitattributes": "notes.txt -text\n"})
            with self.open(probe=probe):
                pass
            self.g("config", "--unset", key)
        for branch in ("main", "topic"):
            self.commit(branch, {"logo.png": "\0%s\n" % branch, ".gitattributes": "* text=auto eol=crlf\nnotes.txt -text\n"})
        with self.open() as m:
            self.assertEqual(sorted(m.markers), [b"logo.png", b"notes.txt"])

    def test_a_hook_or_a_filter_from_the_checkout_holds(self):
        self.g("config", "core.hooksPath", "tools/hooks")   # not there yet: the merge itself could bring it
        self.refused(self.remedy.Unfit, "content .tools/hooks")
        self.g("config", "--unset", "core.hooksPath")
        hook = self.src / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.symlink_to("../../notes.txt")
        self.refused(self.remedy.Unfit, "content .notes.txt")
        hook.unlink()
        probe, top = self.probe(), str(self.src)
        (self.t / "alias").symlink_to(top)
        (self.src / "away").symlink_to("/usr/bin/true")   # the merge may turn a link of the checkout's into a script
        (self.t / "far").symlink_to(self.src / "away")
        hook.symlink_to("../../away")
        self.refused(self.remedy.Unfit, "content .away", probe=probe)
        hook.unlink()
        hook.write_text("#!/bin/sh\nexec ./tools/lint.sh\n")   # judged by where it lies, not by what it calls
        with self.open(probe=probe):
            pass
        hook.unlink()
        for key in ("hook.lint.command", "core.fsmonitor"):
            for value, words in ((top + "/tools/lint.sh", "content .tools/lint.sh"), ("/bin/sh %s/lint.sh" % top.upper(), "own content"),
                                 (str(self.t / "alias" / "away"), "content .away"), (str(self.t / "far"), "content .away"),
                                 ("/usr/bin/env --chdir=%s" % top, "content"), (".git/../lint.sh", "content .lint.sh"),
                                 ("tools/lint.sh", "does not say"), ("python3 -m lint", "does not say")):
                with self.subTest(key=key, value=value):
                    self.g("config", key, value)
                    self.refused(self.remedy.Unfit, words, probe=probe)
            self.g("config", "--unset", key)
        self.g("config", "hook.lint.command", "tools/lint.sh")
        self.g("config", "hook.lint.enabled", "false")   # git 2.54 runs a hook by command unless it is off
        self.g("config", "core.fsmonitor", "false")
        with self.open(probe=probe):
            pass
        for key in ("hook.lint.command", "hook.lint.enabled", "core.fsmonitor"):
            self.g("config", "--unset", key)
        for value in ("sh -c 'exec ./tools/lint.sh'", "run-parts tools", "python3 ./kit", "make -Ctools", 'sh "tools/my lint.sh"', "sh tools/my\\ lint.sh",
                      "$PWD/tools/lint.sh", "cd tools && ./lint.sh", '"$(git rev-parse --show-toplevel)"/tools/lint.sh', "/bin/sh ./tools/*.sh",
                      "${ROOT:-.}/tools/lint.sh", "PATH=tools:$PATH lint.sh", "~+/tools/lint.sh", "/bin/sh /opt/f$1.sh", "/bin/sh tools/$1",
                      '/usr/bin/python3 -m "lint"', "/usr/bin/python3 -mlint", "/usr/bin/python3 -c 'import lint'", "/usr/bin/node ./lint",
                      "/usr/bin/run-parts tools", "/bin/sh --rcfile=~/x", "/bin/true\x0c/opt/x", "/bin/true; tools/lint.sh", "/bin/true\ntools/lint.sh", "/bin/true /x{a,b}", "~me/x", "a/b", "lint", ""):
            with self.subTest(value=value):
                self.assertIsNone(self.remedy._command_files(value, top))
        home = os.path.expanduser("~")
        for value, files in (("~/bin/linter --cpp20", [home + "/bin/linter"]), ("$HOME/bin/leak .", [home + "/bin/leak"]),
                             ("/bin/x --rc=$HOME/x", ["/bin/x", home + "/x"]),
                             ("/usr/bin/true --config=/etc/x 2>/dev/null", ["/usr/bin/true", "/etc/x"]),
                             ('${HOME}/bin/x "$@"', [home + "/bin/x"]), ('/bin/x -m $1 "${2}"', ["/bin/x"]),
                             (".git/hooks/watch", [top + "/.git/hooks/watch"])):
            with self.subTest(value=value):
                self.assertEqual(self.remedy._command_files(value, top), files)
                self.g("config", "hook.lint.command", value)
                with self.open(probe=probe):
                    pass
        self.g("config", "--unset", "hook.lint.command")
        self.g("config", "core.attributesFile", "attrs")   # the merge could bring it, and name a filter in it
        self.refused(self.remedy.Unfit, "content .attrs", probe=probe)
        self.g("config", "--unset", "core.attributesFile")
        (self.src / "away").unlink()
        self.g("config", "include.path", "../.gitconfig")
        self.refused(self.remedy.Unfit, "content .*gitconfig", probe=probe)
        self.g("config", "--unset", "include.path")
        # an include is beside the path git opened, here a link to the config file
        (self.t / "dots").mkdir()
        (self.t / "dots" / "gitconfig").write_text("[include]\n\tpath = %s/.gitconfig\n" % self.src.name)
        linked = self.src.parent / "linked.gitconfig"
        linked.symlink_to(self.t / "dots" / "gitconfig")
        self.g("config", "include.path", str(linked))
        self.refused(self.remedy.Unfit, "content ..gitconfig")
        self.g("config", "--unset", "include.path")
        self.g("config", "core.hooksPath", str(self.t / "hm"))   # a hook from elsewhere is the project's to trust
        self.commit("main", {".gitattributes": "notes.txt filter=up\n"})
        with self.open():
            pass   # a filter nobody configured runs nothing
        self.g("config", "filter.up.clean", "tr a-z A-Z")
        self.refused(self.remedy.Unfit, "a filter of the checkout runs on notes.txt")

    def test_the_hook_guard_in_other_layouts_and_settings(self):
        probe, top = self.probe(), self.src
        self.g("config", "core.fsmonitor", ".git/hooks/watch")   # no merge brings a `.git`: a file in a linked worktree,
        self.src = self.t / "linked"
        subprocess.run(["git", "-C", str(top), "worktree", "add", "-q", "-f", str(self.src), "topic"], check=True, env=self.env)
        with self.open(probe=probe):
            pass
        self.src = top
        self.g("config", "core.fsmonitor", "false")
        (top / ".git").rename(self.t / "store")
        (top / ".git").symlink_to(self.t / "store")   # or a link
        with self.open(probe=probe):
            pass
        (top / ".git").unlink()
        (self.t / "store").rename(top / ".git")
        self.g("config", "core.hooksPath", "")   # git finds no hook by it
        with self.open(probe=probe):
            pass
        self.g("config", "core.hooksPath", "tools/hooks")
        self.src = self.t / "proj.git" / "wt"   # a git dir around the checkout excuses nothing in it
        subprocess.run(["git", "clone", "-q", "--bare", str(top), str(self.src.parent)], check=True, env=self.env)
        subprocess.run(["git", "-C", str(self.src.parent), "worktree", "add", "-q", str(self.src), "topic"], check=True, env=self.env)
        with self.open(probe=probe):
            pass
        self.g("config", "core.hooksPath", "tools/hooks")
        self.refused(self.remedy.Unfit, "content .tools/hooks", probe=probe)
        self.src = top
        self.g("config", "--unset", "core.hooksPath")
        # the login's own files, before they hold a setting: the merge may bring what they link to
        os.environ.pop("XDG_CONFIG_HOME", None)
        for name in (".gitconfig", ".config/git/config", ".config/git/attributes"):
            f = Path(os.path.expanduser("~")) / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.symlink_to(top / "dotfile")
            self.refused(self.remedy.Unfit, "content .dotfile", probe=probe)
            f.unlink()
        with patch.dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0="watcher"):
            self.refused(self.remedy.Unfit, "does not say", probe=probe)   # the last one counts
        self.g("config", "core.fsmonitor", "watcher")
        with patch.dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.fsmonitor", GIT_CONFIG_VALUE_0="false"):
            with self.open(probe=probe):
                pass

    def test_a_filter_and_a_line_ending_the_checkout_would_turn_on(self):
        self.g("config", "filter.up.smudge", "tr a-z A-Z")
        info, fit = self.src / ".git" / "info" / "attributes", self.main
        info.parent.mkdir(exist_ok=True)
        for ours, theirs in (("[attr]foo filter=up\n", "*.txt foo\n"), ("new.txt foo\n", "[attr]foo filter=up\n")):
            self.g("branch", "-f", "main", fit)
            self.commit("main", {".gitattributes": theirs, "new.txt": "abc\n"})
            info.write_text("")
            probe = self.probe()
            with self.open(probe=probe):
                pass
            info.write_text(ours)   # neither names the filter alone
            self.refused(self.remedy.Unfit, "a filter of the checkout runs on ", probe=probe)
        info.write_text("")
        self.g("config", "--unset", "filter.up.smudge")
        self.g("branch", "-f", "main", fit)
        self.commit("topic", {".gitattributes": "notes.txt -text\nn.dat text\n"})
        self.commit("main", {"new.txt": "a\nb\n"})
        probe, config = self.probe(), self.src / ".git" / "config"
        said = config.read_text()
        for line, held in (("autocrlf", True), ("autocrlf = 2", True), ("autocrlf = input", False), ("autocrlf = off", False)):
            config.write_text(said + "[core]\n\t%s\n" % line)
            if held:
                self.refused(self.remedy.Unfit, "git converts new.txt", probe=probe)
            else:
                with self.open(probe=probe):
                    pass
        config.write_text(said)
        self.g("branch", "-f", "main", fit)
        self.commit("main", {"n.dat": "a\nb\0c\n"})   # `text` said outright: a NUL makes it no binary
        self.g("config", "core.autocrlf", "true")
        self.refused(self.remedy.Unfit, "git converts n.dat", probe=probe)

    def test_a_submodule_and_a_sparse_checkout_stay_the_live_sides_own(self):
        sub = self.src / "sub"
        subprocess.run(["git", "clone", "-q", str(self.src), str(sub)], check=True, env=self.env)
        self.commit("topic", {"far/deep.txt": "x\n"})
        self.g("sparse-checkout", "set", "--no-cone", "/*", "!/far/")
        self.assertFalse((self.src / "far").exists())
        before = self.live()
        with self.open() as m:
            self.assertEqual(m.inventory[b"sub"].stages[0][0], "160000")
            self.assertEqual(os.listdir(m.editor / "sub"), [])
            self.assertTrue((m.editor / "far" / "deep.txt").is_file())
        self.assertEqual(self.live(), before)
        self.assertTrue((sub / "notes.txt").is_file())
        for branch in ("main", "topic"):   # both sides move the pointer: a person's
            self.g("checkout", "-q", branch)
            self.g("update-index", "--add", "--cacheinfo", "160000,%s,sub" % (self.main if branch == "main" else self.tip))
            self.g("commit", "-q", "-m", "sub")
            self.main, self.tip = self.g("rev-parse", "main"), self.g("rev-parse", "topic")
        self.refused(self.remedy.Unfit, "links or submodules is a person's: sub")

    def test_a_blobless_clone_fetches_what_the_merge_needs(self):
        # the nodes clone so; the snapshot's ref comes without its files, and the candidate has no remote
        snap = self.snapshot({"new.txt": "the builder's work\n"})
        for key in ("uploadpack.allowFilter", "uploadpack.allowAnySHA1InWant"):
            self.g("config", key, "true")
        origin, self.src = self.src, self.t / "partial"
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "-b", "topic", "file://%s" % origin, str(self.src)],
                       check=True, env=self.env)
        self.g("fetch", "-q", "origin", "+refs/wip/topic:refs/remotes/vendor-wip/topic")
        before = self.live()
        with self.open(snap, question="sandbox") as m:
            self.assertEqual((m.editor / "new.txt").read_text(), "the builder's work\n")
        self.assertEqual(self.live(), before)

    def test_a_partial_clone_of_another_shape_fetches_it_too(self):
        for key in ("uploadpack.allowFilter", "uploadpack.allowAnySHA1InWant"):
            self.g("config", key, "true")
        self.commit("main", {"far/deep.txt": "x\n"})
        origin = self.src

        def clone(name, kind):
            self.src = self.t / name
            subprocess.run(["git", "clone", "-q", "--no-checkout", "--filter=" + kind, "-b", "topic", "file://%s" % origin, str(self.src)],
                           check=True, env=self.env)
            self.g("config", "remote.origin.promisor", "yes")   # as true to git
        probe = self.probe()
        clone("treeless", "tree:0")
        self.g("config", "--unset", "remote.origin.partialclonefilter")
        self.g("config", "remote.a.url", str(self.t / "nowhere"))   # read before origin, and gone
        self.g("config", "remote.a.promisor", "true")
        config = self.src / ".git" / "config"
        lines = config.read_text().split("[remote ")
        config.write_text("[remote ".join([lines[0], *lines[:0:-1]]))
        self.assertEqual(self.g("config", "--get-regexp", "promisor$").split()[0], "remote.a.promisor")
        pack = self.t / "pack"   # origin's end of the fetch, which hears what this end's git was told
        pack.write_text('#!/bin/sh\necho "$GIT_TERMINAL_PROMPT" >> "%s"\nexec git-upload-pack "$@"\n' % (self.t / "asked"))
        pack.chmod(0o755)
        self.g("config", "remote.origin.uploadpack", str(pack))
        before = self.live()
        with self.open(probe=probe):
            pass
        self.assertEqual(self.live()[2:], before[2:])
        self.assertEqual(set((self.t / "asked").read_text().split()), {"0"})   # no prompt for a login
        # each side merged the other's earlier tip: git first merges the two bases, on a base of their own
        self.src = origin
        old = self.main, self.tip
        for branch, other in (("main", old[1]), ("topic", old[0])):
            self.g("checkout", "-q", branch)
            self.g("merge", "-q", "-s", "ours", "--no-edit", other)
            (self.src / "notes.txt").write_text("%s after\n" % branch)
            self.g("commit", "-qam", "after")
        self.main, self.tip = self.g("rev-parse", "main"), self.g("rev-parse", "topic")
        self.assertEqual(len(self.g("merge-base", "--all", "main", "topic").split()), 2)
        probe = self.probe()
        clone("crossed", "blob:none")
        with self.open(probe=probe):
            pass

    def test_another_object_format_is_a_persons(self):
        self.src = self.t / "wide"
        subprocess.run(["git", "init", "-q", "--object-format=sha256", str(self.src)], check=True, env=self.env)
        self.refused(self.remedy.Unfit, "object format", probe={b"x": {}})

    def test_the_folders_lie_clear_of_every_checkout_git_dir_and_login(self):
        login, other = self.t / "login", self.t / "other"
        subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True, env=self.env)
        (self.t / "way").symlink_to(self.src)
        for d, words in ((login, "is inside .*login"), (self.t / "way", "is inside .*src"), (self.src / ".git", "is inside .*src"),
                         (other, "inside the repository")):
            d = d / "deep"
            d.mkdir(parents=True)
            self.refused(self.remedy.Held, words, scratch=d, away=[str(login)])
            self.assertEqual(os.listdir(d), [])

    def test_a_launcher_cut_before_the_turn_leaves_nothing_a_git_enters(self):
        before, probe = self.live(), self.probe()
        code = ("import os, sys; sys.path.insert(0, %r); import remedy\n"
                "with remedy.private_merge(%r, %r, %r, %r, probe=%r): os._exit(9)" % (
                    str(REMEDY.parent), str(self.src), self.tip, self.main, str(self.scratch), probe))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env, timeout=120)
        self.assertEqual(r.returncode, 9, r.stderr)
        (orphan,) = os.listdir(self.scratch)
        self.assertEqual(self.live(), before)
        with self.open(probe=probe) as m:
            self.assertNotEqual(m.root.name, orphan)
            m.kept.append("the editor's end was not seen")
        self.assertEqual(len(os.listdir(self.scratch)), 2)


class ImportEdits(unittest.TestCase):
    """remedy-wall S3: what a turn left in the editor comes back once, as bytes under the launcher's names, or not at all."""
    g, setUp, commit, probe, open, live = (Judge.g, PrivateMerge.setUp, PrivateMerge.commit, PrivateMerge.probe,
                                           PrivateMerge.open, PrivateMerge.live)
    setUpClass = classmethod(git_floor)
    ODD = "d/:o\nd\t\"n\\ame\r.txt"

    def fork(self, base, topic, main, anew=False):
        """BASE on both branches (ANEW: and nothing else), then TOPIC's and MAIN's own files (None: deleted)."""
        if anew:
            self.g("rm", "-rq", ".")
        self.commit("topic", base)
        self.g("branch", "-f", "main", "topic")
        for branch, files in (("main", main), ("topic", topic)):
            self.g("checkout", "-q", branch)
            for name in (n for n, text in files.items() if text is None):
                self.g("rm", "-q", "--", name)
            self.commit(branch, {n: text for n, text in files.items() if text is not None})

    def answer(self, e, said, **more):
        """The turn's answer: SAID, path -> action, by the ids it was given."""
        rows = [{"id": e.ids.index(p.encode()), "action": a} for p, a in said.items()]
        return json.dumps(dict({"completion": "resolved", "resolutions": rows}, **more))

    def take(self, m, e, said, **kw):
        (m.editor / e.answer).write_text(said if isinstance(said, str) else self.answer(e, said))
        return self.remedy.import_edits(m, e, **kw)

    def refused(self, m, e, said, words, kind=None, **kw):
        """SAID is refused with WORDS and the candidate is as it was; the editor is put back for the next turn."""
        before = self.remedy.stages(m.git)
        with self.assertRaisesRegex(self.remedy.Held, words) as got:
            self.take(m, e, said, **kw)
        self.assertIs(isinstance(got.exception, self.remedy.Unfit), kind is not self.remedy.Held, repr(got.exception))
        self.assertTrue(str(got.exception).isprintable(), str(got.exception))
        self.assertEqual(self.remedy.stages(m.git), before)
        for x in m.editor.iterdir():
            x.chmod(0o700) if not x.is_symlink() else None
            shutil.rmtree(x) if x.is_dir() and not x.is_symlink() else x.unlink()
        shutil.copytree(m.candidate, m.editor, symlinks=True, dirs_exist_ok=True)

    def held(self, m, tree):
        return {p: (meta.split()[0], m.git("cat-file", "blob", meta.split()[2], strip=False)) for row in
                m.git("ls-tree", "-r", "-z", tree, strip=False).split("\0")[:-1] for meta, _, p in [row.partition("\t")] if " blob " in meta}

    def test_the_turns_bytes_come_back_once_and_nothing_else_of_the_folder_does(self):
        run = "#!/bin/sh\n"
        self.fork({self.ODD: "a\n", "run.sh": run, "gone.txt": "x\n", "keep.txt": "k\n"}, {self.ODD: "b\n"}, {self.ODD: "c\n"})
        (self.src / "run.sh").chmod(0o755)
        (self.src / "link").symlink_to("keep.txt")
        self.commit("topic", {})
        before, argv, real = self.live(), [], subprocess.run

        def traced(a, *more, **k):
            argv.append([str(x) for x in a])
            return real(a, *more, **k)
        with self.open() as m:
            head = [m.git("rev-parse", x) for x in ("HEAD", "MERGE_HEAD")]
            with patch.object(self.remedy.subprocess, "run", traced), self.remedy.open_editor(m) as e:
                self.assertFalse(os.get_inheritable(e.fd))
                self.assertFalse((m.editor / e.answer).exists())
                # the turn: a conflict, a repair and a deletion elsewhere, and its git ruined every way a later git would follow
                (m.editor / self.ODD).write_text("b\nc\n")
                (m.editor / "run.sh").write_text(run + "exit 0\n")
                (m.editor / "gone.txt").unlink()
                sentinel = "#!/bin/sh\ntouch '%s'\n" % (self.t / "ran")
                gitdir = m.editor / ".git"
                (gitdir / "index").write_bytes(b"DIRC no index\0../../escape")
                (gitdir / "config").write_text("[core]\n\tfsmonitor = touch %s\n\tworktree = %s\n" % (self.t / "ran", self.src))
                (gitdir / "index.lock").write_text("")
                (gitdir / "hooks").mkdir(exist_ok=True)
                (gitdir / "hooks" / "post-index-change").write_text(sentinel)
                (gitdir / "commondir").write_text(str(self.src / ".git"))
                got = self.take(m, e, {self.ODD: "edited", "run.sh": "edited", "gone.txt": "delete"})
                (m.editor / self.ODD).write_text("later\n")   # a survivor's write
                shutil.rmtree(m.editor / "d")
            self.assertEqual(self.held(m, got.tree), {
                self.ODD: ("100644", "b\nc\n"), "run.sh": ("100755", run + "exit 0\n"), "keep.txt": ("100644", "k\n"),
                "link": ("120000", "keep.txt"), "notes.txt": ("100644", "base line\nbranch line\n")})
            self.assertEqual(got.changed, {self.ODD.encode(): "edited", b"run.sh": "edited", b"gone.txt": "delete"})
            self.assertEqual((m.git("write-tree"), m.git("status", "--porcelain", "-uall").count("\n")), (got.tree, 2))
            self.assertEqual((m.git("diff", "--name-only"), m.git("ls-files", "-o")), ("", ""))
            self.assertEqual([(m.candidate / f).read_text() for f in (self.ODD, "run.sh")], ["b\nc\n", run + "exit 0\n"])
            self.assertEqual(os.stat(m.candidate / "run.sh").st_mode & 0o777, 0o755)
            self.assertEqual([m.git("rev-parse", x) for x in ("HEAD", "MERGE_HEAD")], head)
            self.assertTrue(argv)
            self.assertEqual({a[a.index("-C") + 1] for a in argv}, {str(m.candidate)})
        self.assertFalse((self.t / "ran").exists())
        self.assertEqual(self.live(), before)

    def test_a_side_and_a_deletion_are_the_launchers_own(self):
        base = {n: "base\n" for n in ("both.txt", "empty.txt", "ours-gone.txt", "theirs-gone.txt", "drop.txt", "sub/last.txt")}
        self.fork(dict(base, **{"bin.dat": "\0base"}),
                  {"both.txt": "t\n", "empty.txt": "t\n", "ours-gone.txt": None, "theirs-gone.txt": "t\n", "drop.txt": "t\n",
                   "sub/last.txt": None, "bin.dat": "\0t"},
                  {"both.txt": "m\n", "empty.txt": "", "ours-gone.txt": "m\n", "theirs-gone.txt": None, "drop.txt": "m\n",
                   "sub/last.txt": "m\n", "bin.dat": "\0m"})
        with self.open() as m, self.remedy.open_editor(m) as e:
            (m.editor / "both.txt").write_text("m\n")   # that side's bytes, or the file as it was: both bear a side out
            (m.editor / "drop.txt").unlink()
            got = self.take(m, e, {"both.txt": "theirs", "empty.txt": "theirs", "ours-gone.txt": "theirs", "theirs-gone.txt": "delete",
                                   "drop.txt": "delete", "sub/last.txt": "delete", "bin.dat": "theirs"})
            self.assertEqual({p: t for p, (_, t) in self.held(m, got.tree).items()}, {
                "both.txt": "m\n", "empty.txt": "", "ours-gone.txt": "m\n", "bin.dat": "\0m", "notes.txt": "base line\nbranch line\n"})
            self.assertFalse((m.candidate / "sub").exists())
        with self.open() as m, self.remedy.open_editor(m) as e:
            sides = {"both.txt": "ours", "empty.txt": "theirs", "ours-gone.txt": "delete", "theirs-gone.txt": "ours",
                     "drop.txt": "ours", "sub/last.txt": "delete", "bin.dat": "ours"}
            for change, words in (({"ours-gone.txt": "ours"}, "ours for ours-gone.txt: that side has no such file"),
                                  ({"notes.txt": "theirs"}, "theirs for notes.txt: it is no file in conflict"),
                                  ({"empty.txt": "edited"}, "edited for empty.txt: the file is as it was")):
                self.refused(m, e, dict(sides, **change), words)
            (m.editor / "both.txt").write_text("neither\n")
            self.refused(m, e, sides, "ours for both.txt: the file is neither that side's nor as it was")
            (m.editor / "both.txt").write_text("neither\n")
            self.refused(m, e, dict(sides, **{"both.txt": "delete"}), "delete for both.txt: the file was edited")
            (m.editor / "bin.dat").write_bytes(b"text\n")
            self.refused(m, e, dict(sides, **{"bin.dat": "edited"}), "edited for bin.dat: a binary file takes a side")
            (m.editor / "empty.txt").unlink()
            self.refused(m, e, dict(sides, **{"empty.txt": "edited"}), "edited for empty.txt: the file is gone")
            (m.editor / "empty.txt").write_text("")   # emptied is no deletion
            got = self.take(m, e, dict(sides, **{"empty.txt": "edited"}))
            self.assertEqual({p: t for p, (_, t) in self.held(m, got.tree).items()}, {
                "both.txt": "t\n", "empty.txt": "", "theirs-gone.txt": "t\n", "drop.txt": "t\n", "bin.dat": "\0t",
                "notes.txt": "base line\nbranch line\n"})

    def test_a_conflict_with_one_binary_side_takes_a_side(self):
        for topic, main in (("t\n", "\0m"), ("\0t", "m\n")):   # git leaves the branch's file there, with no marker
            self.fork({"one.dat": "x\n"}, {"one.dat": topic}, {"one.dat": main})
            with self.open() as m, self.remedy.open_editor(m) as e:
                (m.editor / "one.dat").write_text("edited\n")
                self.refused(m, e, {"one.dat": "edited"}, "edited for one.dat: a binary file takes a side")
                self.assertEqual(self.held(m, self.take(m, e, {"one.dat": "theirs"}).tree)["one.dat"][1], main)

    def test_a_conflict_git_merges_no_text_of_takes_a_side(self):
        for attr in ("-merge", "binary", "merge=binary"):   # git leaves the branch's text there, with no marker
            self.fork({".gitattributes": "a.lock %s\n" % attr, "a.lock": "x\n"}, {"a.lock": "t\n"}, {"a.lock": "m\n"})
            with self.subTest(attr), self.open() as m, self.remedy.open_editor(m) as e:
                self.assertEqual((m.editor / "a.lock").read_text(), "t\n")
                (m.editor / "a.lock").write_text("t\n\n")
                self.refused(m, e, {"a.lock": "edited"}, "edited for a.lock: git merges no text of it")
                self.assertEqual(self.held(m, self.take(m, e, {"a.lock": "theirs"}).tree)["a.lock"][1], "m\n")

        def renamed_folder(attrs, main_attrs):   # git puts the conflict in the folder the branch renamed
            self.fork({".gitattributes": attrs, "z.lock": "a\nb\nc\nd\n", "old/1.txt": "1\n", "old/2.txt": "2\n"},
                      {"z.lock": "a\nb\nc\nt\n", "old/1.txt": None, "old/2.txt": None, "new/1.txt": "1\n", "new/2.txt": "2\n"},
                      {"z.lock": None, "old/z.lock": "a\nb\nc\nm\n", ".gitattributes": main_attrs}, anew=True)
        for main_attrs in ("*.lock -merge\n# as it was\n", "# none\n"):   # git merges by the branch's attributes, not main's
            renamed_folder("*.lock -merge\n", main_attrs)
            with self.subTest(main_attrs), self.open() as m, self.remedy.open_editor(m) as e:
                (m.editor / "new" / "z.lock").write_text("a\nb\nc\nt\n\n")
                self.refused(m, e, {"new/z.lock": "edited"}, "edited for new/z.lock: git merges no text of it")
        both = "a\nb\nc\nt\nm\n"
        renamed_folder("*.lock conflict-marker-size=9\n", "*.lock -merge\n")
        with self.open() as m, self.remedy.open_editor(m) as e:
            self.assertEqual((m.whole, m.markers[b"new/z.lock"]), (set(), [9]))
            (m.editor / "new" / "z.lock").write_text(both)
            self.assertEqual(self.held(m, self.take(m, e, {"new/z.lock": "edited"}).tree)["new/z.lock"][1], both)
        renamed_folder("new/*.lock merge=keepours\n", "new/*.lock merge=keepours\n# more\n")
        self.g("config", "merge.keepours.driver", "true")
        with self.assertRaisesRegex(self.remedy.Unfit, "a driver the private one lacks: new/z.lock"), self.open():
            self.fail("opened")

        self.fork({".gitattributes": "*.lock -merge\n", "p.lock": both}, {"p.lock": None, "a.lock": both + "t\n"},
                  {"p.lock": None, "b.lock": both + "m\n"}, anew=True)
        with self.open() as m, self.remedy.open_editor(m) as e:   # each side's text at that side's new name
            (m.editor / "a.lock").write_text(both + "t\n\n")
            self.refused(m, e, {"p.lock": "delete", "a.lock": "edited", "b.lock": "delete"}, "edited for a.lock: git merges no text of it")

        for attrs, files in (("p.lock -merge\n", {"b.lock": both + "m\n", "a.lock": "main's own\n"}), ("# none\n", {"b.lock": both + "m\n"})):
            self.fork({".gitattributes": attrs, "p.lock": both}, {"p.lock": None, "a.lock": both + "t\n"}, {"p.lock": None, **files}, anew=True)
            with self.subTest(attrs), self.open() as m, self.remedy.open_editor(m) as e:   # git did merge what is at a.lock
                (m.editor / "a.lock").write_text(both + "u\n")
                tree = self.held(m, self.take(m, e, {"p.lock": "delete", "a.lock": "edited", "b.lock": "delete"}).tree)
                self.assertEqual(tree["a.lock"][1], both + "u\n")

        far = "row\n" * 2001 + "\0\n"   # past what git looks at: it merges the text
        self.fork({"far.txt": "x\n" + far}, {"far.txt": "t\n" + far}, {"far.txt": "m\n" + far}, anew=True)
        with self.open() as m, self.remedy.open_editor(m) as e:
            self.assertIn("<<<<<<<", (m.editor / "far.txt").read_text())
            (m.editor / "far.txt").write_text("t\nm\n" + far)
            self.assertEqual(self.held(m, self.take(m, e, {"far.txt": "edited"}).tree)["far.txt"][1], "t\nm\n" + far)

        self.fork({"notes.txt": "row\n" * 3000}, {"far.txt": "t\n"}, {"far.txt": "m\n"})
        with self.open() as m, self.remedy.open_editor(m) as e:   # a NUL of the turn's own is no text, wherever it stands
            (m.editor / "notes.txt").write_text("row\n" * 3000 + "\0\n")
            self.refused(m, e, {"far.txt": "ours", "notes.txt": "edited"}, "edited for notes.txt: a binary file takes a side")
        fixed = "import a\nx = 2\n" + "y\n" * 9   # the merge is clean and is main's text, and only its folder is in question
        self.fork({"z.py": fixed.replace("2", "1"), "old/1": "1\n", "old/2": "2\n"},
                  {"z.py": fixed, "old/1": None, "old/2": None, "new/1": "1\n", "new/2": "2\n"},
                  {"z.py": None, "old/z.py": fixed + "import old\n"}, anew=True)
        with self.open() as m, self.remedy.open_editor(m) as e:
            (m.editor / "new" / "z.py").write_text(fixed + "import new\n")
            self.assertEqual(self.held(m, self.take(m, e, {"new/z.py": "edited"}).tree)["new/z.py"][1], fixed + "import new\n")

        self.fork({".gitattributes": "a.lock -merge\n", "a.lock": "x\n"}, {"a.lock": "t\n"}, {"a.lock": None})
        with self.open() as m, self.remedy.open_editor(m) as e:   # a deletion has no text to leave out
            (m.editor / "a.lock").write_text("u\n")
            self.assertEqual(self.held(m, self.take(m, e, {"a.lock": "edited"}).tree)["a.lock"][1], "u\n")

    def test_a_change_git_shows_nowhere_is_refused_before_the_turn(self):
        text = "".join("line %d\n" % n for n in range(9))
        for attrs, body in (("p.dat -merge\n", text), ("# none\n", "\0" + text)):   # renamed onto a name main took
            self.fork({".gitattributes": attrs, "p.dat": body}, {"p.dat": None, "z.txt": body + "topic\n"},
                      {"p.dat": body + "main\n", "z.txt": "another\n"}, anew=True)
            with self.subTest(attrs), self.assertRaisesRegex(
                    self.remedy.Unfit, "kept one side's text of p.dat and shows the other's nowhere"), self.open():
                self.fail("opened")
        for attrs, body in (("* -merge\n", text), ("# none\n", "\0" + text)):   # both renamed it, and a folder has its name
            self.fork({".gitattributes": attrs, "pkg": body}, {"pkg": None, "pkg/main": body + "topic\n"},
                      {"pkg": None, "other": body + "main\n"}, anew=True)
            with self.subTest(attrs), self.open() as m, self.remedy.open_editor(m) as e:
                tree = self.held(m, self.take(m, e, {"pkg/main": "ours", "other": "theirs"}).tree)
                self.assertEqual((tree["pkg/main"][1], tree["other"][1]), (body + "topic\n", body + "main\n"))
            for name in ("pkg/main", "one"):   # with a mode of main's too, git writes the branch's text under both names
                self.fork({".gitattributes": attrs, "pkg": body}, {"pkg": None, name: body + "topic\n"},
                          {"pkg": None, "other": body + "main\n", "copy": body + "topic\n"}, anew=True)   # a copy there is not its own
                self.g("checkout", "-q", "main")
                (self.src / "other").chmod(0o755)
                self.commit("main", {})
                with self.subTest(attrs, name=name), self.assertRaisesRegex(
                        self.remedy.Unfit, "kept one side's text of other and shows"), self.open():
                    self.fail("opened")
            olds, moved = {"old/1": "1\n", "old/2": "2\n"}, {"old/1": None, "old/2": None, "new/1": "1\n", "new/2": "2\n"}
            self.fork({".gitattributes": attrs, "pkg": body, **olds}, {"pkg": None, "one": body + "topic\n", **moved},
                      {"pkg": None, "old/other": body + "main\n", "copy": body + "topic\n"}, anew=True)
            self.g("checkout", "-q", "main")
            (self.src / "old" / "other").chmod(0o755)
            self.commit("main", {})
            with self.subTest(attrs, name="new/other"), self.assertRaisesRegex(   # a name git gave it, in no tree
                    self.remedy.Unfit, "kept one side's text of new/other and shows"), self.open():
                self.fail("opened")
            more = body.replace("line", "row")   # a second file one side moved to where the other moved this one: all is shown
            for topic, main in (({"one": body + "topic\n", "two": more}, {"two": body + "main\n", "q": more + "main\n"}),
                                ({"one": body + "topic\n", "q": more + "topic\n"}, {"two": body + "main\n", "one": more})):
                self.fork({".gitattributes": attrs, "pkg": body, "q": more}, {"pkg": None, "q": None, **topic},
                          {"pkg": None, "q": None, **main}, anew=True)
                with self.subTest(attrs, main=sorted(main)), self.open() as m:
                    self.assertEqual([m.git("cat-file", "blob", m.inventory[p].stages[n][1], strip=False) for p, n in ((b"one", 2), (b"two", 3))],
                                     [body + "topic\n", body + "main\n"])
        self.fork({"lib/util": text, "src/util": "x\n" + text}, {"src/util": None, "lib/tool": "x\n" + text},
                  {"lib/util": text + "main\n", "src/util": None, "src/util/core": "x\n" + text, "src/extra": "new\n"}, anew=True)
        try:   # a snapshot's alone: the live probe's own abort fails on it
            with self.open(question="sandbox") as m:
                self.assertIn(b"lib/util", m.inventory)   # a git without that slip
        except self.remedy.Unfit as x:
            self.assertRegex(str(x), "git drops lib/util, which both sides hold")
        self.fork({".gitattributes": "* -merge\n", "p\nq": text}, {"p\nq": None, "z.txt": text + "topic\n"},
                  {"p\nq": text + "main\n", "z.txt": "another\n"}, anew=True)
        with self.assertRaisesRegex(self.remedy.Unfit, r"text of p\\nq and shows the other's nowhere"), self.open():
            self.fail("opened")

    def test_a_merge_driver_that_gives_up_holds_before_the_turn(self):
        real, run, note = self.remedy._install_drivers, ["false"], "%s/ran" % self.t

        def install(live, cand, *a):
            real(live, cand, *a)
            self.g("-C", str(cand), "config", "merge.own.driver", run[0])
        text = "".join("line %d\n" % n for n in range(9))
        rule, t, m_ = {".gitattributes": "*.x merge=own\n"}, text + "topic\n", text + "main\n"
        shapes = {   # git's own words tell of none of these, and a renamed file's lost text is in no stage
            "one path": ({"p.x": text}, {"p.x": t}, {"p.x": m_}),
            "renamed apart": ({"p.x": text}, {"p.x": None, "a.x": t}, {"p.x": None, "b.x": m_}),
            "renamed onto main's own": ({"p.x": text}, {"p.x": None, "z.x": t}, {"p.x": m_, "z.x": "another\n"}),
            "two onto one name": ({"p.x": text, "q.x": "q\n" + text}, {"p.x": None, "z.x": t, "q.x": "q\n" + t},
                                  {"q.x": None, "z.x": "q\n" + m_, "p.x": m_}),
            "markers of its own": ({"p.x": "<<<<<<< a\n" + text}, {"p.x": "<<<<<<< a\n" + t}, {"p.x": "<<<<<<< a\n" + m_}),
            "p 'q\n%A.x": ({"p 'q\n%A.x": text}, {"p 'q\n%A.x": t}, {"p 'q\n%A.x": m_})}
        with patch.object(self.remedy, "_install_drivers", install):
            for (name, (base, topic, main)), run[0] in [(x, "false") for x in shapes.items()] + [
                    (("one path", shapes["one path"]), d) for d in ("cp %B %A; exit 1", "cp %O %A; exit 1", ": > %A; exit 1", "echo x >> %A; false # so")]:
                self.fork({**rule, **base}, topic, main, anew=True)
                self.g("config", "merge.own.driver", run[0])
                with self.subTest(name, driver=run[0]), self.assertRaisesRegex(
                        self.remedy.Unfit, r"^a merge driver gave up on (p\.x(?:, [qz]\.x)*|p 'q\\n%A\.x) and marked no conflict there$"), self.open(
                        **({} if "own" not in name else {"question": "sandbox"})):
                    self.fail("opened")
            run[0] = "echo %%L=%L >> '" + note + "'; git merge-file --marker-size=%L -L ours -L base -L theirs %A %O %B"
            self.fork({**rule, "p.x": text}, {"p.x": t}, {"p.x": m_}, anew=True)
            self.g("config", "merge.own.driver", run[0])
            with self.open() as m, self.remedy.open_editor(m) as e:   # one that marks its conflict is as it was, its exit and words too
                self.assertIn("<<<<<<< ours\n", (m.editor / "p.x").read_text())
                self.assertEqual((m.whole, set(Path(note).read_text().split())), (set(), {"%L=7"}))
                self.assertNotIn("gave-up", m.git("config", "--list"))
                (m.editor / "p.x").write_text(t + "main\n")
                self.assertEqual(self.held(m, self.take(m, e, {"p.x": "edited"}).tree)["p.x"][1], t + "main\n")

    def test_a_side_the_merged_attributes_convert_holds_before_the_turn(self):
        for attrs, more, main in (("# none\n", "c text eol=crlf\n", None), ("# none\n", "c ident\n", None),
                                  ("c -merge\n", "c text eol=crlf\n", "$Id$\nm\n")):
            self.fork({".gitattributes": attrs, "c": "$Id$\nx\n"}, {"c": "$Id$\nt\n"}, {"c": main, ".gitattributes": attrs + more}, anew=True)
            with self.subTest(more, main=main), self.assertRaisesRegex(self.remedy.Unfit, "git converts c between its index"), self.open():
                self.fail("opened")
        old = "$Id: c,v 1.4 joe Exp $\nx\n"   # an id already written out is turned on its way in alone
        for attrs, more, text in (("sub/.gitattributes", "c text eol=crlf\n", "x\n"), ("other", "c ident\n", old), ("other", "c text\n", "x\r\n")):
            self.fork({".gitattributes": "# none\n", "c": text, attrs: "# b\n"}, {"c": text + "t\r\n", attrs: "# t\n"},
                      {"c": None, ".gitattributes": more, attrs: "# m\n"}, anew=True)
            with self.subTest(more, beside=attrs), self.assertRaisesRegex(self.remedy.Unfit, "git converts c between its index"), self.open():
                self.fail("opened")
        self.fork({".gitattributes": "# none\n", "sub/.gitattributes": "# b\n", "sub/c": "x\n"}, {"sub/.gitattributes": "# t\n", "sub/c": "t\n"},
                  {"sub/.gitattributes": "# m\n", "sub/c": None, ".gitattributes": "c text eol=crlf\n"}, anew=True)
        with self.assertRaisesRegex(self.remedy.Unfit, "git converts sub/c between its index"), self.open():
            self.fail("opened")   # comments alone are no answer to it
        for main in (None, "x\r\nm\r\n"):   # stored with CRLF before the attribute came: git's add leaves it so
            self.commit("topic", {"c": "x\r\n", ".gitattributes": "# none\n"})
            self.fork({".gitattributes": "* text=auto\n"}, {"c": "x\r\nt\r\n"}, {"c": main})
            with self.subTest(main=main), self.open() as m, self.remedy.open_editor(m) as e:
                self.assertEqual(self.held(m, self.take(m, e, {"c": "ours"}).tree)["c"][1], "x\r\nt\r\n")
        self.fork({".gitattributes": "# none\n", "c": "x\n"}, {"c": "t\n", ".gitattributes": "c -text -eol\n"},
                  {"c": None, ".gitattributes": "c text eol=crlf\n"}, anew=True)
        with self.open() as m, self.remedy.open_editor(m) as e:   # the answer decides the attribute
            self.assertEqual(self.held(m, self.take(m, e, {"c": "ours", ".gitattributes": "ours"}).tree)["c"][1], "t\n")
        self.fork({".gitattributes": "c -merge\n", "c": "x\n"}, {"c": "t\n"},
                  {"c": "$Id$\n", ".gitattributes": "c -merge ident\n"}, anew=True)
        with self.open() as m, self.remedy.open_editor(m) as e:   # one side of two goes back as it is
            self.assertEqual(self.held(m, self.take(m, e, {"c": "ours"}).tree)["c"][1], "t\n")
        self.fork({".gitattributes": "# none\n", "c": "x\n"}, {"c": "t\n"}, {"c": None, ".gitattributes": "c ident\n"}, anew=True)
        with self.open() as m, self.remedy.open_editor(m) as e:   # nothing in it to convert
            self.assertEqual(self.held(m, self.take(m, e, {"c": "ours"}).tree)["c"][1], "t\n")

    def test_an_older_git_is_named_and_is_this_hosts(self):
        real = self.remedy.git
        with patch.object(self.remedy, "git", lambda where, *a, **k: "git version 2.37.1" if a[0] == "version" else real(where, *a, **k)), \
                self.assertRaisesRegex(self.remedy.Held, "needs git 2.38 or newer") as got, self.open():
            self.fail("opened")
        self.assertIs(type(got.exception), self.remedy.Held)

    def test_a_deletion_never_goes_through_a_link(self):
        text = "a\nb\nc\n"
        self.fork({"pkg/main": text}, {"pkg/main": None, "d/main": text}, {"pkg/main": None, "other/main": text})
        (self.src / "pkg").symlink_to("d")   # the folder the branch moved, left as a link
        self.commit("topic", {})
        with self.open() as m, self.remedy.open_editor(m) as e:
            self.assertIsNone(m.inventory[b"pkg/main"].work)
            got = self.take(m, e, {"pkg/main": "delete", "d/main": "ours", "other/main": "delete"})
            self.assertEqual(self.held(m, got.tree), {"d/main": ("100644", text), "pkg": ("120000", "d"),
                                                      "notes.txt": ("100644", "base line\nbranch line\n")})
            self.assertEqual((m.candidate / "d" / "main").read_text(), text)

        out = self.t / "elsewhere"   # an empty folder there is not the import's to clear, nor a file's markers P's own
        (out / "sub").mkdir(parents=True)
        self.fork({"far/sub/main": text}, {"far/sub/main": None, "one": text}, {"far/sub/main": None, "two": text})
        (self.src / "far").symlink_to(out)
        self.commit("topic", {})
        with self.open() as m, self.remedy.open_editor(m) as e:
            self.take(m, e, {"far/sub/main": "delete", "one": "ours", "two": "delete"})
        self.assertTrue((out / "sub").is_dir())
        (out / "sub" / "main").write_text("<<<<<<<<< HEAD\n")
        with self.open() as m:
            self.assertEqual(m.markers[b"far/sub/main"], [7])

    def test_a_folders_file_one_side_made_the_folder_goes_as_answered(self):
        self.fork({"pkg/main": "a\nb\nc\n"}, {"pkg/main": None}, {"pkg/main": None, "other": "a\nb\nc\n"})
        self.commit("topic", {"pkg": "a\nb\nc\n"})
        with self.open() as m, self.remedy.open_editor(m) as e:
            self.assertEqual({p: sorted(x.stages) for p, x in m.inventory.items() if 0 not in x.stages},
                             {b"other": [3], b"pkg": [2], b"pkg/main": [1]})
            got = self.take(m, e, {"pkg/main": "delete", "pkg": "ours", "other": "delete"})
            self.assertEqual(set(self.held(m, got.tree)), {"pkg", "notes.txt"})

    def test_a_folder_that_is_not_the_merges_own_is_refused_whole(self):
        (self.src / "link").symlink_to("notes.txt")
        self.g("clone", "-q", str(self.src), str(self.src / "sub"))
        self.commit("topic", {"d/deep.txt": "x\n", "other.txt": "y\n"})
        out = self.t / "outside"
        out.write_text("base line\nbranch line\nmain line\n")

        def swap(name, make):
            def done(top):
                (top / name).unlink()
                make(top / name)
            return done

        def moved(top):
            (top / "d").rename(top / "e")
            (top / "d").symlink_to("e")

        def nested(top):
            (top / "d" / ".git").mkdir()
        shapes = (
            (lambda t: (t / "other.txt").write_text("z\n"), "leaves out other.txt, edited"),
            (lambda t: (t / "other.txt").unlink(), "leaves out other.txt, gone"),
            (lambda t: (t / "other.txt").chmod(0o755), "the mode of other.txt changed"),
            *(() if os.geteuid() == 0 else (   # root reads them
                (lambda t: (t / "other.txt").chmod(0), "other.txt does not read"),
                (lambda t: (t / "d").chmod(0), "d is no folder that opens"))),
            (lambda t: (t / "new.txt").write_text("n\n"), "new.txt is a new path the turn left"),
            (lambda t: (t / "new.md").write_text("<<<<<<< HEAD\na\n"), "conflict markers in new.md"),
            (lambda t: ((t / "nd" / "er").mkdir(parents=True), (t / "nd" / "er" / "a.md").write_text(">>>>>>> x\n")),
             "conflict markers in nd/er/a.md, a new path"),
            (lambda t: (t / "empty").mkdir(), "empty is a new path"),
            (lambda t: (t / "x\n\x1b[2K\u202e.txt").write_text(""), r"x\\n\\x1b\[2K\\u202e.txt is a new path"),
            *((lambda t, k=k: [(t / ("%s%d" % (n, k))).write_text("<<<<<<< x\n" if n == "m" else "p\n") for n in "am"],
               "conflict markers in m%d, a new path" % k) for k in range(6)),   # whichever the listing gives first
            (nested, "d/.git is a new path"),
            (lambda t: (t / "sub" / ".git").write_text("gitdir: %s\n" % (self.src / ".git")), "the submodule sub holds files"),
            (lambda t: shutil.rmtree(t / "sub"), "sub is gone"),
            (lambda t: shutil.rmtree(t / "d"), "d is gone"),
            (moved, "is a new path|d is no folder that opens"),
            (swap("other.txt", lambda p: p.symlink_to(out)), "other.txt is no regular file"),
            (swap("other.txt", os.mkfifo), "other.txt is no regular file"),
            (swap("other.txt", os.mkdir), "other.txt is no regular file"),
            (swap("other.txt", lambda p: os.link(out, p)), "other.txt has a second name"),
            (swap("link", lambda p: p.symlink_to("other.txt")), "the link link changed"),
            (swap("link", lambda p: p.write_text("notes.txt")), "link does not read"),
            (lambda t: (t / "link").unlink(), "link is gone"),
        )
        with self.open() as m, self.remedy.open_editor(m) as e:
            for shape, words in shapes:
                (m.editor / "notes.txt").write_text("base line\nbranch line\nmain line\n")
                shape(m.editor)
                with self.subTest(words):
                    self.refused(m, e, {"notes.txt": "edited"}, words)
            (m.editor / "notes.txt").write_text("both\n")
            self.assertEqual(self.held(m, self.take(m, e, {"notes.txt": "edited"}).tree)["notes.txt"][1], "both\n")

    def test_the_answer_is_whole_and_of_its_form_or_nothing_comes_back(self):
        with self.open() as m, self.remedy.open_editor(m) as e:
            good = self.answer(e, {"notes.txt": "edited"})
            row = json.loads(good)["resolutions"][0]

            def rows(*r):
                return json.dumps({"completion": "resolved", "resolutions": list(r)})
            for said, words in (
                    ("", "no JSON object"), (good[:-1], "no JSON object"), ("[]", "did not say it resolved"), ("[" * 60000, "JSON object|did not say"),
                    (good.replace('"resolved"', '"I could not\\u202e"'), r"did not say it resolved the merge: .*could not"),
                    (good.replace('"completion": "resolved", ', ""), "did not say"),
                    (json.dumps({"resolutions": [row] * 20, "completion": "caf\u00e9: I could not"}), "merge: caf\u00e9: I could not$"),
                    ('{"completion": "no", ' + good[1:], "a key given twice"), (good[:-1] + ', "path": "x"}', "not of its form"),
                    (json.dumps({"completion": "resolved", "resolutions": {}}), "not of its form"), (rows(), "leaves out notes.txt, in conflict"),
                    (rows(row, row), "names notes.txt twice"), (good + " " * self.remedy.ANSWER_MAX, "the answer is too large"),
                    *((rows(x), "names no path and action") for x in (
                        1, dict(row, id=True), dict(row, id=-1), dict(row, id=len(e.ids)), dict(row, id="0"), dict(row, id="notes.txt"),
                        dict(row, action="keep"), dict(row, action=["edited"]), dict(row, path="notes.txt"), {"id": 0}))):
                (m.editor / "notes.txt").write_text("both\n")
                with self.subTest(said[:80]):
                    self.refused(m, e, said, words)
            with self.assertRaisesRegex(self.remedy.Unfit, "left no answer"):
                self.remedy.import_edits(m, e)
            for make in (lambda p: p.symlink_to(self.t / "word"), os.mkfifo):
                (self.t / "word").write_text(good)
                make(m.editor / e.answer)
                with self.assertRaisesRegex(self.remedy.Unfit, "the answer is no regular file"):
                    self.remedy.import_edits(m, e)
                (m.editor / e.answer).unlink()

    def test_what_steers_git_takes_a_side_and_a_mode_is_merged_as_gits(self):
        self.fork({".gitattributes": "a -text\n", "d/.GitModules": "x\n", "m.sh": "1\n"},
                  {".gitattributes": "b -text\n", "m.sh": "2\n", "n.sh": "2\n"},
                  {".gitattributes": "c -text\n", "m.sh": "3\n", "n.sh": "3\n"})
        self.g("checkout", "-q", "main")
        for n in ("m.sh", "n.sh"):
            (self.src / n).chmod(0o755)
        self.commit("main", {})
        with self.open() as m, self.remedy.open_editor(m) as e:
            sides = {".gitattributes": "theirs", "m.sh": "edited", "n.sh": "theirs"}

            def turn(**files):
                for n, text in dict({"m.sh": "2\n3\n"}, **files).items():
                    (m.editor / n).write_text(text)
            turn(**{".gitattributes": "b -text\nc -text\n"})
            self.refused(m, e, dict(sides, **{".gitattributes": "edited"}), "what steers git takes a side")
            turn()
            self.refused(m, e, dict(sides, **{".gitattributes": "delete"}), "what steers git takes a side")
            turn(**{"d/.GitModules": "y\n"})
            self.refused(m, e, dict(sides, **{"d/.GitModules": "edited"}), "what steers git takes a side")
            turn(**{"n.sh": "2\n3\n"})
            self.refused(m, e, dict(sides, **{"n.sh": "edited"}), "the sides of n.sh disagree on its mode")
            turn()
            held = self.held(m, self.take(m, e, sides).tree)
            self.assertEqual([held[n] for n in ("m.sh", "n.sh", ".gitattributes")],
                             [("100755", "2\n3\n"), ("100755", "3\n"), ("100644", "c -text\n")])

    def test_an_edit_git_would_convert_holds(self):
        self.commit("topic", {".gitattributes": "crlf.txt text eol=crlf\nlf.txt text\n", "crlf.txt": "a\n", "lf.txt": "a\n"})
        self.commit("topic", {".gitattributes": "crlf.txt text eol=crlf\nlf.txt text\nbare.txt text eol=crlf\nauto.txt text=auto\n",
                              "bare.txt": "a", "auto.txt": "a\n"})
        for name, text, words in (("crlf.txt", b"b\r\n", "crlf.txt: git converts it"), ("lf.txt", b"b\r\n", "git converts lf.txt"),
                                  ("bare.txt", b"a\n", "git converts bare.txt"), ("auto.txt", b"b\r\n", "git converts auto.txt")):
            with self.open() as m, self.remedy.open_editor(m) as e:
                (m.editor / "notes.txt").write_text("both\n")
                (m.editor / name).write_bytes(text)
                with self.assertRaisesRegex(self.remedy.Unfit, words):
                    self.take(m, e, {"notes.txt": "edited", name: "edited"})
        self.commit("topic", {"auto.txt": "10%\r20%\n"})   # with a lone CR git takes it for a binary, CRLF and all
        with self.open() as m, self.remedy.open_editor(m) as e:
            (m.editor / "notes.txt").write_text("both\n")
            (m.editor / "auto.txt").write_bytes(b"10%\r20%\r\n")
            self.assertEqual(self.held(m, self.take(m, e, {"notes.txt": "edited", "auto.txt": "edited"}).tree)["auto.txt"][1], "10%\r20%\r\n")
        self.fork({".gitattributes": "# base\n"}, {".gitattributes": "*.dat text\n"}, {"w.dat": "a\r\n"})
        self.commit("main", {".gitattributes": "*.dat -text\n"})
        with self.open() as m, self.remedy.open_editor(m) as e:   # the side taken decides for a file the merge brought
            self.assertNotEqual(self.remedy._quoted(b"caf\xe9"), self.remedy._quoted(b"caf\xe8"))
            for f in m.candidate.rglob("*"):   # old enough that git trusts the times its index holds
                if ".git" not in f.parts:
                    os.utime(f, (1, 1))
            m.git("update-index", "-q", "--refresh", ok=(0, 1))
            with self.assertRaisesRegex(self.remedy.Unfit, "git converts w.dat"):
                self.take(m, e, {".gitattributes": "ours"})
        self.fork({".gitattributes": "# base\n"}, {".gitattributes": "*.txt text eol=crlf\n"}, {".gitattributes": "*.txt eol=lf\n", "w.txt": "a\n"})
        with self.open() as m, self.remedy.open_editor(m) as e:   # and on the way out alone
            with self.assertRaisesRegex(self.remedy.Unfit, "git converts w.txt"):
                self.take(m, e, {".gitattributes": "ours"})

    def test_this_hosts_failure_is_a_plain_held_on_one_line(self):
        def fails(code):
            def call(*_a, **_k):
                raise OSError(code, os.strerror(code))
            return call
        with self.open() as m:
            def touched(*a, **k):   # by a backup or an indexer: the next try may pass
                os.utime(m.editor / "notes.txt")
                return seen(*a, **k)
            seen = os.fstat
            with patch.object(self.remedy.os, "fstat", touched), self.assertRaisesRegex(self.remedy.Held, "changed while it was read") as got:
                self.remedy.open_editor(m).__enter__()
            self.assertIs(type(got.exception), self.remedy.Held)
            for name, code in (("read", errno.EIO), ("scandir", errno.EMFILE), ("open", errno.EACCES), ("read", errno.EPERM)):
                with self.subTest(name), patch.object(self.remedy.os, name, fails(code)), self.assertRaises(self.remedy.Held) as got:
                    self.remedy.open_editor(m).__enter__()
                self.assertIs(type(got.exception), self.remedy.Held)
            with self.remedy.open_editor(m) as e:
                (m.editor / "notes.txt").write_text("both\n")
                (m.candidate / ".git" / "index.lock").write_text("")
                self.refused(m, e, {"notes.txt": "edited"}, "index", self.remedy.Held)
                (m.candidate / ".git" / "index.lock").unlink()
                (m.editor / "notes.txt").write_text("both\n")
                slow, given = m.git, []

                def git(*a, **k):
                    given.append(k["timeout"])
                    time.sleep(0.2)
                    return slow(*a, **k)
                with self.assertRaisesRegex(self.remedy.Held, "took more than 1 s|timed out"):
                    self.take(m._replace(git=git), e, {"notes.txt": "edited"}, timeout=1)
                self.assertTrue(given and max(given) <= 1, given)

    def test_an_editor_the_import_could_never_take_back_holds_before_the_turn(self):
        self.fork({"a": "1\n"}, {"a": "2\n"}, {"a": None, "a/b": "3\n"})
        with self.open() as m, self.assertRaisesRegex(self.remedy.Unfit, "a file and a folder both named a"):
            self.remedy.open_editor(m).__enter__()
        self.fork({".gitattributes": "* -merge\n", "old": "1\n2\n3\n"}, {"old": None, "pkg": "1\n2\n3\n4\n"},
                  {"old": "0\n1\n2\n3\n", "pkg/x": "3\n"}, anew=True)
        with self.open() as m, self.assertRaisesRegex(self.remedy.Unfit, "a file and a folder both named pkg"):
            self.remedy.open_editor(m).__enter__()   # both texts are there, under the name git parks it by
        self.fork({"x": "1\n"}, {"x": "2\n"}, {"x": "3\n"})
        with self.open() as m:
            (m.editor / "x").write_text("other\n")
            with self.assertRaisesRegex(self.remedy.Unfit, "this disk does not hold .*: x"):
                self.remedy.open_editor(m).__enter__()
            (m.editor / "X~").write_text("")   # no word of a turn before one ran
            with self.assertRaisesRegex(self.remedy.Unfit, "^X~ is a new path$"):
                self.remedy.open_editor(m).__enter__()
            with patch.object(self.remedy, "ANSWER_MAX", 40), self.assertRaisesRegex(self.remedy.Unfit, "1 conflicts are more than one answer"):
                self.remedy.open_editor(m).__enter__()

    def test_the_import_is_bounded_and_takes_no_file_that_moves(self):
        self.commit("topic", {"big.txt": "b" * 4000})
        with self.open() as m, self.remedy.open_editor(m) as e:
            said = {"notes.txt": "edited"}
            (m.editor / "notes.txt").write_text("both\n")
            self.refused(m, e, said, "took more than 0 s", self.remedy.Held, timeout=0)
            for name, words in (("notes.txt", "the folder grew by more than 100 bytes"), ("big.txt", "the folder grew by more than 100 bytes")):
                with patch.object(self.remedy, "EDIT_MAX", 100):
                    (m.editor / name).write_text("n" * 9000)
                    self.refused(m, e, said, words)
            with patch.object(self.remedy, "EDIT_MAX", 100):   # room in the folder, and still past what one edit may hold
                (m.editor / "notes.txt").write_text("n" * 101)
                self.refused(m, e, said, "edited for notes.txt: it is past 100 bytes")
            (m.editor / "notes.txt").write_text("both\n")
            real, moved = os.read, []
            for how, text in (("a", "more\n"), ("r+", "BOTH\n")):   # longer, and as long as it was
                def read(fd, n):
                    data = real(fd, n)
                    if data == b"both\n":
                        moved.append(how)
                        with open(m.editor / "notes.txt", how) as f:
                            f.write(text)
                        os.utime(m.editor / "notes.txt", (1, 1))   # a coarse clock may give both writes one time
                    return data
                (m.editor / "notes.txt").write_text("both\n")
                with patch.object(self.remedy.os, "read", read):
                    self.refused(m, e, said, "notes.txt changed while it was read")
            self.assertEqual(moved, ["a", "r+"])


from test_remedy_editor import cases as editor_cases  # noqa: E402  # S4 shares the private-merge fixture
from test_remedy_check import cases as check_cases  # noqa: E402  # S5 too
from test_remedy_install import cases as install_cases  # noqa: E402  # and S6
WalledEditor, CheckedCandidate = editor_cases(PrivateMerge), check_cases(PrivateMerge, ImportEdits)
InstalledMerge = install_cases(PrivateMerge, ImportEdits)


if __name__ == "__main__":
    unittest.main(verbosity=2)

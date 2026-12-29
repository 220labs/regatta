"""A split step's design pass on a scratch repo with the real keel and build-review's own split text, the vendor's turn a
stand-in (early-redesign S12), loaded by test_vendor.sh through test_vendor.py."""
import contextlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import vendorlib as v
import vendorreview

DOC, PART, CODE = "docs/plan-2026-12-01.md", "docs/plan-core-2026-12-01.md", "shop/cart.py"
BRANCH = "claude/x/2026-12-02-cart"
FOUND = ("shop/cart.py:2 — [S2] the total skips a returned line\nverdict: WRONG\nevidence: total([-1]) gives 1\n"
         "> **Design pass.** quoted in a finding\n```\n## Split from S1 into S3 (quoted)\n```")
ANSWER = """APPROACH: The cart assumed every line adds;
  hold signed lines and sum them once.
**KEEPS:** The parser and its cases.
EVIDENCE: shop/cart.py:2 drops the sign, as the finding says.
PROOF: a cart with one return totals zero; it fails on the code as it lands."""


def who(_wt, _cli):
    return ["-c", "user.name=vendor", "-c", "user.email=vendor"]


class DesignPassTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wt = Path(tmp.name).resolve() / "shop"
        (self.wt / "docs").mkdir(parents=True)
        (self.wt / "shop").mkdir()
        for args in (("init", "-q", "-b", BRANCH), ("config", "user.useConfigOnly", "true")):
            v.git(self.wt, *args)
        (self.wt / CODE).write_text("def total(lines):\n    return sum(abs(x) for x in lines)\n")
        self.write("# Plan\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 2 steps done\n\n"
                   "Parts: [core](plan-core-2026-12-01.md)\n\n## Action plan\n\n- **S1 — cart** · status: not started\n- **S2 — shelf** · status: not started\n\n"
                   "## Open feedback\n")
        (self.wt / PART).write_text("# Core\n\nStatus: building — 0 of 0 decisions answered · built by entry S1 (0 of 1 done)\n\n"
                                    "Text.\n")
        self.commit("docs")
        self.br = v.common.load_source("design_pass_build_review", str(v.HERE / "build-review"))
        self.split = self.split_of(["S1"], "S3", "a" * 40)
        self.asked, self.ended = [], []
        self.role = {"site": "vendor.design-pass", "provider": "antigravity", "model": "fixture", "effort": "high",
                     "fallback": "other"}

    def write(self, text):
        (self.wt / DOC).write_text(text, encoding="utf-8")

    def read(self):
        return (self.wt / DOC).read_text(encoding="utf-8")

    def commit(self, words):
        v.git(self.wt, "add", "-A")
        v.git(self.wt, *who(0, 0), "commit", "-qm", words)

    def split_of(self, src, step, hit, found=FOUND):
        """build-review's own split of SRC into STEP, committed; its record."""
        keel, text = v._keel()[1], self.read()
        steps = keel.keel_parse(text.split("\n"))["steps"]
        self.write(self.br.split_text(text, steps, src, step, BRANCH, hit, {"findings": found, "fixed": 0, "left": 1}, DOC))
        self.assertEqual(v._keel_run(v._keel()[0], self.wt, None, "status", "--stamp", DOC).returncode, 0)
        self.commit("split")
        return {"doc": DOC, "step": step, "from": src, "hit": hit}

    @contextlib.contextmanager
    def vendor(self, answer=ANSWER, act=None):
        """The CLI's turn alone is a stand-in: it records what it was asked and answers ANSWER, or runs ACT first."""
        def turn(cli, wt, prompt, **kw):
            self.asked.append((cli, prompt, kw))
            kw["on_pid"](77)
            if act:
                act()
            kw["on_usage"]({"openai": {"input_tokens": 5}})
            return {"last_answer": answer, "cost": {}, "conversation": "c"}
        self.asked.clear()
        with patch.object(v, "turn", side_effect=turn), patch.object(v, "resolve_role", side_effect=lambda *a: dict(self.role)), \
                patch.object(v, "fence", wraps=lambda *a, **k: None) as self.fence, \
                patch.object(vendorreview, "ready", return_value=None), \
                patch.object(v, "vendor_home", side_effect=lambda *a: contextlib.nullcontext("home")):
            yield

    def make(self, split=None, **kw):
        kw = dict(dict(intent="Task: the cart", on_pid=lambda p, _provider: self.ended.append(p), on_usage=lambda c: self.ended.append(c),
                       on_turn_end=lambda: self.ended.append("end")), **kw)
        return v.design_pass(self.wt, BRANCH, split or self.split, "codex", who, **kw)

    def state(self):
        return v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "status", "--porcelain"), self.read()

    def stops(self, kind, words, answer=ANSWER, split=None, act=None):
        """The pass stops with KIND exactly and WORDS; the doc, index and HEAD stay as they were."""
        was = self.state()
        with self.vendor(answer, act), self.assertRaisesRegex(v.Refused, words) as got:
            self.make(split)
        self.assertIs(type(got.exception), kind)
        if not act:
            self.assertEqual(self.state(), was)

    def held(self, step):
        return v._keel_run(v._keel()[0], self.wt, None, "held", DOC, step).returncode

    def test_a_fresh_read_only_turn_writes_the_pass_and_stamps_the_source(self):
        self.assertEqual(self.held("S3"), 3)
        was = self.read()
        with self.vendor():
            got = self.make()
        self.assertEqual((got["stamped"], got["reused"], got["role"]["provider"]), ([(DOC, "S1")], False, "antigravity"))
        text = self.read()
        lines = text.split("\n")
        at = next(i for i, line in enumerate(lines) if line.startswith("## Split from S1 into S3 "))
        self.assertEqual(lines[at + 1:at + 7], [
            "", "> **Design pass.** **Approach:** The cart assumed every line adds; hold signed lines and sum them once.",
            "> **Keeps:** The parser and its cases.",
            "> **Evidence:** shop/cart.py:2 drops the sign, as the finding says.",
            "> **Proof:** a cart with one return totals zero; it fails on the code as it lands.", ""])
        # the section below the pass, its findings and S3's own line are byte for byte the split's
        self.assertEqual(lines[at + 6:], was.split("\n")[at + 1:])
        self.assertIn("· after: S1 · status: not started", next(x for x in lines if x.startswith("- **S3 ")))
        self.assertIn("- **S1 — cart** · status: done", text)
        self.assertIn("(1 of 1 done)", (self.wt / PART).read_text(), "the Course set is stamped with it")
        self.assertEqual(self.held("S3"), 0)
        self.assertRegex(v.git(self.wt, "log", "-1", "--format=%B", "HEAD^"), r"(?m)^Design-pass: %s S3$" % DOC)
        for rev in ("HEAD^", "HEAD"):   # the pass and the stamp: neither reads as the owner's own commit
            self.assertRegex(v.git(self.wt, "log", "-1", "--format=%B", rev), v._keel()[1].AGENT_TRAILER_RE)
        self.assertEqual(v.git(self.wt, "status", "--porcelain"), "")
        (cli, prompt, kw), = self.asked
        self.assertEqual((cli, kw["review"], kw["conversation"], kw["model"], kw["home"]),
                         ("antigravity", True, None, "fixture", "home"))
        for words in ("Task: the cart", "[S2] the total skips a returned line", "git diff origin/main...HEAD", "editing no file"):
            self.assertIn(words, prompt)
        self.assertNotIn("Same-vendor fallback", prompt)
        self.assertNotIn("REPEAT:", prompt)
        self.assertEqual(self.ended, [77, {"openai": {"input_tokens": 5}}, "end"])
        # what the vendor wrote was scanned as the vendor's before the doc took it
        self.assertIn(((self.wt, "antigravity", "", ANSWER), {"paths": True}), [tuple(c) for c in self.fence.call_args_list])

    def test_the_builders_own_vendor_answers_as_a_stranger(self):
        self.role.update(provider="codex", fallback="same")
        with self.vendor():
            self.assertEqual(self.make()["role"]["fallback"], "same")
        self.assertEqual(self.asked[0][0], "codex")
        self.assertIn("Same-vendor fallback: you did not write this", self.asked[0][1])

    def test_a_kept_pass_runs_no_turn_and_a_retry_finishes_the_stamp(self):
        with self.vendor(), patch.object(v, "stamp_steps", side_effect=v.Refused("no stamp")), \
                self.assertRaisesRegex(v.Refused, "no stamp"):
            self.make()
        kept = self.read()
        self.assertEqual(self.held("S3"), 0)
        with self.vendor("never read"):
            got = self.make()
            self.assertEqual((got["reused"], got["stamped"], self.asked), (True, [(DOC, "S1")], []))
            self.assertEqual(self.read().split("## Split from", 1)[1], kept.split("## Split from", 1)[1])
            head = v.git(self.wt, "rev-parse", "HEAD")
            self.assertEqual(self.make()["stamped"], [])   # all done: nothing written
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)

    def test_a_section_with_two_passes_or_an_empty_one_holds(self):
        text = self.read()
        for passes in ("> **Design pass.**", "> **Design pass.** one\n\n> **Design pass.** two"):
            with self.subTest(passes=passes):
                self.write(text.replace("\nWritten by `build-review split`", "\n%s\n\nWritten by `build-review split`" % passes))
                self.commit("another pass")
                self.stops(v.Lasting, "does not read")
        self.assertEqual(self.asked, [])

    def test_an_answer_that_is_not_the_five_fields_is_refused(self):
        for words, answer in (
                ("text before", "Here it is.\n" + ANSWER), ("as asked: APPROACH, KEEPS", ""), ("PROOF twice", ANSWER + "\nPROOF: again"),
                ("as asked: PROOF", ANSWER.split("PROOF")[0]), ("as asked: KEEPS", ANSWER.replace("The parser and its cases.", "none.")),
                ("as asked: APPROACH, KEEPS, PROOF", "APPROACH: **TBD**\nKEEPS: `none`\nEVIDENCE: shop/cart.py:2\nPROOF: - _none_"),
                ("over 1500", ANSWER.replace("The parser", "-" * 60000)),
                ("as asked: REPEAT", ANSWER + "\nREPEAT: smaller cut: x"),
                ("over 1500", ANSWER + " word" * 400),
                ("no line of this tree", ANSWER.replace("shop/cart.py:2", "shop/cart.py:9")),
                ("no line of this tree", ANSWER.replace("shop/cart.py:2", "../shop/cart.py:2")),
                ("no line of this tree", ANSWER.replace("shop/cart.py:2", "old/shop/cart.py:2"))):
            with self.subTest(words=words, answer=answer[-40:]):
                self.stops(v.Refused, words, answer)
        with self.vendor("```text\n%s\n```" % ANSWER):   # one fence round the whole answer is no text of its own
            self.assertEqual(self.make()["stamped"], [(DOC, "S1")])

    def test_evidence_may_cite_any_tracked_path(self):
        paths = ("app/[id]/page.tsx", "app/(shop)/page.tsx", "café/x.py", "docs/a b.md", ".github/ci.yml")
        for path in paths:
            (self.wt / path).parent.mkdir(parents=True, exist_ok=True)
            (self.wt / path).write_text("one\ntwo\n")
        self.commit("paths")
        for text in (*paths, "./shop/cart.py", "%s/shop/cart.py" % self.wt, "`shop/cart.py", "(shop/cart.py",
                     "`shop/cart.py`", "**shop/cart.py**", "[cart](shop/cart.py)", "`app/(shop)/page.tsx`", "word\nshop/cart.py"):
            with self.subTest(text=text):
                self.assertEqual(len(v._cites(self.wt, "see %s:2-3." % text)), 1)
                self.assertEqual(len(v._cites(self.wt, "see %s#L2" % text)), 1)
                self.assertEqual(v._cites(self.wt, "see %s:0 and %s:%s" % (text, text, "9" * 5000)), set())

    def test_a_time_cap_is_a_refusal(self):
        def late():
            raise subprocess.TimeoutExpired(["codex"], 1)
        self.stops(v.Refused, "passed its time cap", act=late)
        real = v._keel_run
        with patch.object(v, "_keel_run", side_effect=lambda exe, wt, env, *a: late() if a[0] == "lint" else real(exe, wt, env, *a)):
            self.stops(v.Refused, "keel lint timed out")
        full = lambda exe, wt, env, *a: (_ for _ in ()).throw(BlockingIOError(11, "no fork")) if a[0] == "lint" else real(exe, wt, env, *a)
        with patch.object(v, "_keel_run", side_effect=full):
            self.stops(v.Refused, "keel lint did not start")
        run = subprocess.run
        with patch.object(v.subprocess, "run", side_effect=lambda argv, **k: late() if "ls-files" in argv and "-z" in argv else run(argv, **k)):
            self.stops(v.Refused, "ls-files timed out")

    def test_reading_the_tree_starts_no_program_the_git_dir_names(self):
        ran = self.wt.parent / "ran"
        hook = self.wt.parent / "monitor"
        hook.write_text("#!/bin/sh\ntouch '%s'\n" % ran)
        hook.chmod(0o755)
        v.git(self.wt, "config", "core.fsmonitor", str(hook))
        self.assertEqual(v._cites(self.wt, "shop/cart.py:2"), {"shop/cart.py:2"})
        self.assertFalse(ran.exists())

    def test_a_failed_clean_up_never_replaces_the_turns_stop(self):
        def stop(ex):
            raise ex
        full, stopped = OSError(28, "disk full"), v.Refused("launcher stopped by signal 15")
        for turn_ex, end_ex, wins in ((v.Tainted("planted"), full, 0), (v.Tainted("planted"), stopped, 0),
                                      (v.Refused("crashed"), full, 0), (v.Refused("crashed"), stopped, 1)):
            with self.subTest(turn=turn_ex, end=end_ex), self.vendor(act=lambda: stop(turn_ex)):
                with self.assertRaises(v.Refused) as got:
                    self.make(on_turn_end=lambda: stop(end_ex))
                self.assertIs(got.exception, (turn_ex, end_ex)[wins])

    def test_the_whole_brief_and_a_named_section_are_scanned(self):
        secret = "the last line"
        long = self.split_of(["S2"], "S5", "d" * 40, FOUND + "\n" + "word " * 9000 + secret)
        for split, intent in ((self.split, "word " * 14000 + secret), (long, "")):
            with self.subTest(intent=len(intent)), self.vendor():
                self.fence.side_effect = lambda *a, **k: (_ for _ in ()).throw(v.Held("a name")) if secret in "".join(a[3:]) else None
                with self.assertRaisesRegex(v.Held, "a name"):
                    self.make(split, intent=intent)
                self.assertEqual(self.asked, [])

    def test_a_hold_keel_could_not_judge_is_no_release(self):
        exe, keel = v._keel()
        real, git, top = keel.held_steps, keel.git, self.state()[0]
        for call, words in ((1, "does not read"), (2, "keel's holds do not read")):
            calls = []

            def full(*a, call=call, calls=calls, **kw):
                calls.append(1)
                if len(calls) == call:
                    raise BlockingIOError(11, "no fork")
                return real(*a, **kw)
            with self.subTest(call=call), patch.object(v, "_keel", return_value=(exe, keel)), patch.object(keel, "held_steps", side_effect=full), \
                    self.vendor(), self.assertRaisesRegex(v.Held, words):
                self.make()
            v.git(self.wt, "reset", "-q", "--hard", top)
        for verb, call, words in (("log", 1, "could not tell what holds S3"), ("show", 2, "could not tell what it cleared")):
            calls = []

            def flaky(top, ref, pairs, verb=verb, call=call, calls=calls, **kw):
                calls.append(1)
                bad = subprocess.CompletedProcess([], 1, "", "")
                with patch.object(keel, "git", side_effect=lambda t, *a, **k: bad if a[0] == verb and len(calls) == call else git(t, *a, **k)):
                    return real(top, ref, pairs, **kw)
            with self.subTest(verb=verb), patch.object(v, "_keel", return_value=(exe, keel)), \
                    patch.object(keel, "held_steps", side_effect=flaky), self.vendor(), self.assertRaisesRegex(v.Held, words):
                self.make()
            self.assertIn("- **S1 — cart** · status: not started", self.read())

    def test_a_turn_that_fails_taints_or_writes_leaves_the_split_held(self):
        for stop in (v.Tainted("planted hook"), v.LimitStop("spent"), v.Refused("launcher stopped by signal 15")):
            def fail(stop=stop):
                raise stop
            with self.subTest(stop=type(stop).__name__):
                self.ended.clear()
                was = self.state()
                self.stops(type(stop), str(stop), act=fail)
                self.assertEqual((self.state(), self.ended), (was, [77, "end"]))
        self.stops(v.Held, "worktree changed", act=lambda: (self.wt / CODE).write_text("pass\n"))
        self.assertEqual((self.wt / CODE).read_text(), "pass\n", "the evidence stands")

    def test_a_credential_in_the_answer_reaches_no_file(self):
        was = self.state()
        with self.vendor():
            self.fence.side_effect = lambda *a, **k: (_ for _ in ()).throw(v.Held("a credential shape")) if "APPROACH" in "".join(a[3:]) else None
            with self.assertRaisesRegex(v.Held, "credential"):
                self.make()
        self.assertEqual(self.state(), was)

    def test_a_split_this_doc_does_not_hold_once_is_refused_before_a_turn(self):
        for change, words in (({"hit": "b" * 40}, "no single section"), ({"from": ["S2"]}, "no single section"),
                              ({"step": "S2"}, "no single section")):
            with self.subTest(change=change):
                self.stops(v.Refused, words, split=dict(self.split, **change))
        text = self.read()
        section = text[text.index("## Split from"):text.index("## Open feedback")]
        self.write(text.replace("## Open feedback", section + "## Open feedback"))
        self.commit("a second section")
        self.stops(v.Refused, "no single section")
        self.write(text.replace("· after: S1 ·", "·"))
        self.commit("no dependency")
        self.stops(v.Refused, "does not wait on S1")
        self.write(text.replace("## Split from", "```\n## Split from").replace("## Open feedback", "```\n\n## Open feedback"))
        self.commit("the section fenced")
        self.stops(v.Refused, "no single section|lint")
        (self.wt / "stray").write_text("x")
        self.stops(v.Held, "clean worktree")
        self.assertEqual(self.asked, [])

    def test_a_lint_complaint_or_a_refused_commit_puts_the_doc_back(self):
        self.stops(v.Refused, "keel lint complains of the design pass", ANSWER.replace("The parser", "<fill: what> The parser"))
        # `core D9` reads as a component's item, which only the set's lint can miss
        self.stops(v.Refused, "keel lint complains of the design pass", ANSWER.replace("The parser", "core D9 and the parser"))
        hook = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "hooks/pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.stops(v.Refused, "git -c failed")
        hook.unlink()
        with self.vendor():
            self.assertEqual(self.make()["stamped"], [(DOC, "S1")])

    def test_an_edit_that_comes_before_the_write_is_never_erased(self):
        def edit():
            self.write(self.read() + "\nanother writer's line\n")
            return self.read()
        head = v.git(self.wt, "rev-parse", "HEAD")
        for act, doc_is in ((edit, True), (lambda: (self.wt / DOC).unlink(), False)):
            with self.subTest(doc_is=doc_is), self.vendor():
                left = []
                self.fence.side_effect = lambda *a, act=act, left=left, **k: left.append(act()) if ANSWER in a else None
                with self.assertRaisesRegex(v.Held, "%s changed before the design pass could be written" % DOC):
                    self.make()
                self.assertEqual((self.wt / DOC).is_file(), doc_is)
                if doc_is:
                    self.assertEqual(self.read(), left[0])
                self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)
                v.git(self.wt, "checkout", "--", DOC)

    def test_an_edit_that_comes_during_the_last_lint_is_never_the_passes(self):
        real, late = v._keel_run, "\nanother writer's line\n"

        def lint(exe, wt, env, *a):
            r = real(exe, wt, env, *a)
            if a[0] == "lint" and "**Design pass.** **" in self.read():
                self.write(self.read() + late)
            return r
        head = v.git(self.wt, "rev-parse", "HEAD")
        with patch.object(v, "_keel_run", side_effect=lint), self.vendor(), \
                self.assertRaisesRegex(v.Held, "changed after the design pass was judged; another edit came, so nothing was put back"):
            self.make()
        self.assertIn("- **S1 — cart** · status: not started", self.read())
        self.assertTrue(self.read().endswith(late))
        self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), head)

    def test_only_this_splits_hold_may_clear(self):
        keel, real = v._keel()[1], []

        def other(top, ref, pairs, **kw):
            found, notes = real[0](top, ref, pairs, **kw)
            return (found if any(f[1] == "S3" for f in found) else [(DOC, "S2", "D1", "x")]), notes
        real.append(keel.held_steps)
        with patch.object(v, "_keel", return_value=(v._keel()[0], keel)), patch.object(keel, "held_steps", side_effect=other), \
                self.vendor(), self.assertRaisesRegex(v.Held, "did not clear S3's hold alone"):
            self.make()
        self.assertIn("- **S1 — cart** · status: not started", self.read())

    def found(self, *cites):
        """A verifier's findings at CITES."""
        return "\n\n".join("%s — [S2] a defect\nverdict: WRONG\nevidence: seen" % c for c in cites)

    def test_a_repeated_split_needs_new_evidence_or_a_smaller_cut(self):
        with self.vendor():
            self.make()
        (self.wt / "shop/shelf.py").write_text("shelf = []\n")
        (self.wt / "docs/notes.md").write_text("notes\n")
        self.commit("the shelf")
        again = self.split_of(["S3"], "S4", "c" * 40, self.found("shop/cart.py:1", "shop/shelf.py:1", DOC + ":1") + " in docs/notes.md:1")
        fresh = ANSWER.replace("hold signed lines and sum them once", "refuse a return at the door") + "\nREPEAT: "
        asked = "the owner is asked"
        self.stops(v.Refused, "as asked: REPEAT", fresh.rpartition("\n")[0], again)
        self.stops(v.Refused, "an earlier split's own approach: the owner is asked", ANSWER + "\nREPEAT: smaller cut: leaves out shop/cart.py:1", again)
        with self.vendor(fresh + "`none`"), self.assertRaisesRegex(v.Refused, asked):
            self.make(again)
        prompt = self.asked[0][1]
        self.assertIn("never one in %s itself" % DOC, prompt)
        self.assertLess(prompt.index("## Split from S1 into S3"), prompt.index("The split you design now:\n\n## Split from S3 into S4"))
        for said in ("the same, but better", "smaller cut:", "smaller cut: No.", "smaller cut: S4 cannot be cut further",
                     "smaller cut: it is not possible to cut shop/cart.py:1 further", "smaller cut: the same as before",
                     "smaller cut: leaves out nothing, shop/cart.py:1 stays", "smaller cut: leaves out the shelf",
                     "smaller cut: leaves out %s:1" % DOC, "new evidence: %s:1 the same finding" % DOC, "new evidence: the shelf",
                     "new evidence: shop/cart.py:1 in a file cited before", "new evidence: %s:1 no finding cites it" % PART,
                     "new evidence: docs/notes.md:1 a finding's evidence names it", "new evidences: shop/shelf.py:1 x", "smaller cut: leaves out docs/notes.md:1, the same"):
            with self.subTest(said=said):
                self.assertFalse(self.repeats(said))
        left = "\n> **Leaves out:** `shop/cart.py`"
        for said, line in (("`new evidence:` shop/shelf.py:1 x", "New evidence:** shop/shelf.py:1 x"),
                           ("**New evidence**: `shop/shelf.py:1` x", "New evidence:** `shop/shelf.py:1` x"),
                           ("Smaller cut: leaves out shop/cart.py:1, no other provider", "Smaller cut:** leaves out shop/cart.py:1, no other provider" + left),
                           ("**smaller cut:** leaves out `shop/cart.py`:1: the types", "Smaller cut:** leaves out `shop/cart.py`:1: the types" + left),
                           ("_smaller cut_: _leaves out_ _shop/cart.py:1_, it", "Smaller cut:** _leaves out_ _shop/cart.py:1_, it" + left),
                           ("__new evidence__: shop/shelf.py:1 x", "New evidence:** shop/shelf.py:1 x"),
                           ("`new evidence: shop/shelf.py:1 x`", "New evidence:** shop/shelf.py:1 x")):
            with self.subTest(said=said):
                self.assertEqual("\n".join(self.repeats(said)), "> **" + line)
        with self.vendor(fresh + "new evidence — shop/shelf.py:1 holds no type"):
            self.assertEqual(self.make(again)["stamped"], [(DOC, "S3")])
        self.assertIn("\n> **New evidence:** shop/shelf.py:1 holds no type\n", self.read())
        self.assertEqual((self.held("S4"), self.held("S3")), (0, 0))

    def repeats(self, said):
        """What REPEAT: SAID writes for the doc's last split, whose earlier ones are all it repeats."""
        *earlier, mine = v._split_sections(v._keel()[1], self.read().split("\n"))
        return v._repeats(self.wt, said, mine, earlier, DOC)

    def test_an_old_finding_is_known_wherever_its_line_moved(self):
        (self.wt / CODE).write_text("import math\n" + (self.wt / CODE).read_text())
        self.commit("the round's fix, above the finding")
        self.split_of(["S3"], "S4", "c" * 40, self.found("shop/cart.py:2", "shop/cart.py:3", "shop/cart.py:90"))
        for line in (2, 3, 90):
            self.assertFalse(self.repeats("new evidence: shop/cart.py:%d the same finding" % line))
        self.assertTrue(self.repeats("smaller cut: leaves out shop/cart.py:90, past the end after the fix"))

    def test_a_finding_is_known_however_its_head_is_written(self):
        (self.wt / "shop/shelf.py").write_text("shelf = []\n")
        self.commit("the shelf")
        base = self.state()[0]
        for head in ("shop/shelf.py:1 — [S2] x", "shop/shelf.py:1 — [S2, was S1] x", "shop/shelf.py — [S2] x", "shop/shelf.py:1 — x",
                     "shop/shelf.py#L1 — [S2] x", "/other/checkout/shop/shelf.py:1 — [S2] x", "Item 2\nshop/shelf.py:1\n— [S2] x",
                     "shop/cart.py:1, shop/shelf.py:1 — [S2] x", "shelf.py:1 — [S2] x", "shop/cart.py:1, shelf.py:1 — [S2] x"):
            with self.subTest(head=head):
                self.split_of(["S3"], "S4", "c" * 40, "%s\nverdict: WRONG\nevidence: seen" % head)
                self.assertTrue(self.repeats("new evidence: shop/shelf.py:1 holds no type"))
                self.split_of(["S4"], "S5", "d" * 40, self.found("shop/shelf.py:1"))
                self.assertFalse(self.repeats("new evidence: shop/shelf.py:1 known since S4"))
                v.git(self.wt, "reset", "-q", "--hard", base)

    def test_a_heads_short_or_bare_name_is_each_file_it_may_be(self):
        paths = ("shop/shelf.py", "Makefile", "bin/dispatch", "AGENTS.md", "modules/shop/AGENTS.md", "a/check.sh", "b/check.sh")
        for path in paths:
            (self.wt / path).parent.mkdir(parents=True, exist_ok=True)
            (self.wt / path).write_text("one\n")
        (self.wt / "Gonefile").write_text("one\n")
        self.commit("the files")
        (self.wt / "Gonefile").unlink()
        self.commit("one gone")
        base = self.state()[0]
        for earlier, own, cited, taken in (
                (("Makefile:3",), "shop/shelf.py:1", "shop/shelf.py", True), (("Makefile:3",), "Makefile:1", "Makefile", False),
                (("shop/cart.py:1, dispatch:1",), "bin/dispatch:1", "bin/dispatch", False),
                (("AGENTS.md:2", "shop/AGENTS.md:1"), "modules/shop/AGENTS.md:1", "modules/shop/AGENTS.md", False),
                (("shop/cart.py:1",), "check.sh:1", "a/check.sh", False), (("shop/cart.py:1",), "shelf.py:1", "shop/shelf.py", True),
                (("the and/or loop",), "shop/shelf.py:1", "shop/shelf.py", False), (("v1.2 loop",), "shop/shelf.py:1", "shop/shelf.py", False),
                (("shop/gone.py:1",), "shop/shelf.py:1", "shop/shelf.py", True), (("Gonefile:1",), "shop/shelf.py:1", "shop/shelf.py", True),
                *(((head,), "shop/shelf.py:1", "shop/shelf.py", False) for head in (
                    "the server on localhost:8080", "the retry at 12:30", "3:1 is the ratio",
                    "localhost:8080 refuses the call", "line:12 is wrong"))):
            with self.subTest(earlier=earlier, own=own):
                self.split_of(["S3"], "S4", "c" * 40, self.found(*earlier))
                self.split_of(["S4"], "S5", "d" * 40, self.found(own))
                self.assertEqual(bool(self.repeats("new evidence: %s:1 no earlier split knew" % cited)), taken)
                v.git(self.wt, "reset", "-q", "--hard", base)

    def test_an_earlier_finding_that_names_no_file_asks_the_owner(self):
        (self.wt / "shop/shelf.py").write_text("shelf = []\n")
        self.commit("the shelf")
        self.split_of(["S3"], "S4", "c" * 40, "the loop — [S2] x\nverdict: WRONG\nevidence: seen")
        self.split_of(["S4"], "S5", "d" * 40, self.found("shop/shelf.py:1"))
        self.assertFalse(self.repeats("new evidence: shop/shelf.py:1 may be the same"))
        self.assertTrue(self.repeats("smaller cut: leaves out shop/shelf.py:1 — the shelf"))

    def test_a_siblings_longer_name_is_another_file(self):
        for path in ("shop/check", "shop/check-run", "shop/check_ci.py", "shop/check two.py"):
            (self.wt / path).write_text("one\n")
        self.commit("siblings")
        base = self.state()[0]
        for path in ("shop/check-run", "shop/check_ci.py", "shop/check two.py"):
            with self.subTest(path=path):
                self.split_of(["S3"], "S4", "c" * 40, self.found(path + ":1"))
                self.assertEqual(self.repeats("smaller cut: leaves out %s:1 — it" % path)[1], "> **Leaves out:** `%s`" % path)
                for said in ("new evidence: shop/check:1 x", "smaller cut: leaves out shop/check:1 — x"):
                    self.assertFalse(self.repeats(said))
                self.split_of(["S4"], "S5", "d" * 40, self.found("shop/check:1"))
                self.assertTrue(self.repeats("new evidence: shop/check:1 no earlier split knew"))
                v.git(self.wt, "reset", "-q", "--hard", base)

    def test_an_approach_only_a_finding_proposed_is_a_new_one(self):
        (self.wt / "shop/shelf.py").write_text("shelf = []\n")
        self.commit("the shelf")
        earlier = self.split_of(["S2"], "S4", "c" * 40, self.found("shop/cart.py:2") + "\nfix: hold signed lines and sum them once")
        with self.vendor():
            self.make(earlier)
        again = self.split_of(["S4"], "S5", "d" * 40, self.found("shop/shelf.py:1"))
        with self.vendor(ANSWER.replace("The cart assumed every line adds;\n  hold", "Hold") + "\nREPEAT: new evidence: shop/shelf.py:1 a caller"):
            self.assertEqual(self.make(again)["stamped"], [(DOC, "S4")])

    def test_only_a_findings_head_makes_it_one(self):
        (self.wt / "shop/shelf.py").write_text("shelf = []\n")
        self.commit("the shelf")
        kept = ANSWER.replace("The parser and its cases.", "The shelf at shop/shelf.py:1 stands; the [S2] in the cart is all.")
        with self.vendor(kept):
            self.make()
        self.split_of(["S3"], "S4", "c" * 40, self.found("shop/cart.py:2") + " here and in\nshop/shelf.py:1, was round 1's [S2]")
        for said in ("new evidence: shop/shelf.py:1 calls it", "smaller cut: leaves out shop/shelf.py:1, the caller"):
            self.assertFalse(self.repeats(said))
        self.split_of(["S4"], "S5", "d" * 40, self.found("shop/shelf.py:1"))
        self.assertTrue(self.repeats("new evidence: shop/shelf.py:1 a pass's words name it, no finding did"))

    def test_no_line_of_the_pass_names_this_hosts_folder(self):
        with self.vendor(ANSWER.replace("shop/cart.py:2", "%s/shop/cart.py:2" % self.wt).replace(
                "The parser and its cases.", "The parser: cd %s && make, in %s." % (self.wt, self.wt))):
            self.make()
        self.assertIn("> **Keeps:** The parser: cd . && make, in ..\n", self.read())
        self.assertIn("> **Evidence:** shop/cart.py:2 drops", self.read())
        self.assertNotIn(str(self.wt), self.read())

    def test_an_answer_with_a_lone_surrogate_is_no_crash(self):
        with self.vendor(ANSWER.replace("The parser", "The \ud83d parser")):
            self.make()
        self.assertIn("> **Keeps:** The ? parser and its cases.", self.read())

    def test_a_cut_names_a_finding_however_it_is_spelled_and_once(self):
        paths = ("shop/__init__.py", "__tests__/cart.js", "(shop)/page.tsx", "[id]/page.tsx")
        for path in paths:
            (self.wt / path).parent.mkdir(exist_ok=True)
            (self.wt / path).write_text("one\n")
        self.commit("paths")
        self.split_of(["S3"], "S4", "c" * 40, self.found(*(p + ":1" for p in (*paths, CODE))))
        for spelled in (*(p + ":1" for p in paths), "./__tests__/cart.js:1", "%s/shop/cart.py:1" % self.wt, "[cart](shop/cart.py):1",
                        "`(shop)/page.tsx:1`", "**[id]/page.tsx**:1", "<shop/cart.py:1>", '"shop/cart.py:1"', "shop/cart.py:1-2"):
            with self.subTest(spelled=spelled):
                self.assertTrue(self.repeats("smaller cut: leaves out %s, the types" % spelled))
        self.assertTrue(self.repeats("smaller cut: `leaves out shop/cart.py:1`, the types"))
        for dash in ("—", " — ", " - ", ": ", "** — "):
            with self.subTest("a dash before the first file", dash=dash):
                self.assertTrue(self.repeats("smaller cut: leaves out%s`shop/cart.py`:1 — the types" % dash))
        self.assertFalse(self.repeats("smaller cut: leaves out — the types, shop/cart.py:1 stays"))
        for tail in (", [id]/page.tsx:1—S6 takes both.", " and [id]/page.tsx:1."):
            with self.subTest("the whole list is recorded", tail=tail):
                self.assertIn("[id]/page.tsx", "".join(self.repeats("smaller cut: leaves out %s:1%s" % (CODE, tail))))
        with self.subTest("an accepted cut is known by its record, whatever its list looked like and what went since"):
            cut = self.repeats("smaller cut: leaves out `__tests__/cart.js:1`; shop/__init__.py:1, 3 + shop/cart.py:1-2 — [id]/page.tsx:1 stays")
            self.write(self.read().replace("\nWritten by `build-review split`", "\n%s\n\nWritten by `build-review split`" % "\n".join(cut)))
            (self.wt / "__tests__/cart.js").unlink()
            self.commit("a cut")
            self.split_of(["S4"], "S5", "e" * 40, self.found("shop/__init__.py:1", CODE + ":1", "[id]/page.tsx:1"))
        for spelled, taken in (("shop/__init__.py:1", False), (CODE + ":1", False), ("[id]/page.tsx:1", True),
                               (CODE + ":1 and [id]/page.tsx:1 — more than before", True), (CODE + ":1 and [id]/page.tsx:1", True),
                               (CODE + ":1, not [id]/page.tsx:1", False), (CODE + ":1, [id]/page.tsx:1 is all S5 keeps", False),
                               (CODE + ":1, [id]/page.tsx:1 stays — so less", False), ("[id]/page.tsx:1, %s:1 stays" % CODE, True)):
            with self.subTest(spelled=spelled):
                self.assertEqual(bool(self.repeats("smaller cut: leaves out %s" % spelled)), taken)

    def test_a_control_character_reaches_no_line(self):
        with self.vendor(ANSWER.replace("The parser", "The\0 \x1b\x07parser")):
            self.make()
        self.assertIn("> **Keeps:** The parser and its cases.\n", self.read())

    def test_a_kept_pass_whose_hold_stands_is_never_stamped(self):
        with self.vendor(), patch.object(v, "stamp_steps", side_effect=v.Refused("no stamp")), self.assertRaises(v.Refused):
            self.make()
        keel, was = v._keel()[1], self.state()
        for found, words in (([(DOC, "S3", keel.SPLIT_ITEM, "")], "still holds S3"), ([], "could not tell")):
            notes = [] if found else ["%s S3 of %s" % (keel.UNJUDGED, DOC)]
            with self.subTest(words=words), self.vendor(), patch.object(v, "_keel", return_value=(v._keel()[0], keel)), \
                    patch.object(keel, "held_steps", return_value=(found, notes)), self.assertRaisesRegex(v.Held, words):
                self.make()
            self.assertEqual((self.state(), self.asked), (was, []))

    def test_a_source_status_that_does_not_read_holds_before_the_turn(self):
        self.write(self.read().replace("- **S1 — cart** · status: not started", "- **S1 — cart** · status: built 2026-12-01 by hand"))
        self.commit("a status keel does not know")
        self.stops(v.Lasting, "status of S1 does not read")
        self.assertEqual(self.asked, [])

    def test_an_edit_that_comes_before_the_undo_is_never_erased(self):
        real, late = v._keel_run, "\nanother writer's line\n"

        def lint(exe, wt, env, *a):
            if a[0] == "lint" and "**Design pass.** **" in self.read():
                self.write(self.read() + late)
            return real(exe, wt, env, *a)
        with patch.object(v, "_keel_run", side_effect=lint), self.vendor(ANSWER.replace("The parser", "<fill: what> The parser")), \
                self.assertRaisesRegex(v.Held, "keel lint complains.*another edit came, so nothing was put back"):
            self.make()
        self.assertTrue(self.read().endswith(late))

    def test_a_stop_inside_the_undos_own_write_still_puts_the_doc_back(self):
        real, stops, was = Path.write_bytes, [], self.state()

        def torn(path, raw):
            if path == self.wt / DOC and b"**Design pass.** **" in path.read_bytes() and not stops:
                stops.append(path)
                real(path, b"")
                raise v.Refused("launcher stopped by signal 15")
            return real(path, raw)
        with patch.object(Path, "write_bytes", torn), self.vendor(ANSWER.replace("The parser", "<fill: what> The parser")), \
                self.assertRaisesRegex(v.Refused, "^launcher stopped by signal 15$"):
            self.make()
        self.assertEqual((self.state(), len(stops)), (was, 1))

    def test_what_a_refusing_hook_rewrote_is_undone_with_the_pass(self):
        hook = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "hooks/pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho >> %s\nexit 1\n" % DOC)
        hook.chmod(0o755)
        self.stops(v.Refused, "git -c failed")

    def test_an_edit_after_the_undos_write_outlives_a_stop(self):
        real, late = v.git, []

        def git(wt, *a):
            if "reset" in a and not late:
                late.append(self.read() + "\nanother writer's line\n")
                self.write(late[0])
                raise v.Refused("launcher stopped by signal 15")
            return real(wt, *a)
        with patch.object(v, "git", side_effect=git), self.vendor(ANSWER.replace("The parser", "<fill: what> The parser")), \
                self.assertRaisesRegex(v.Refused, "^launcher stopped by signal 15; another edit came"):
            self.make()
        self.assertEqual(self.read(), late[0])

    def test_a_long_section_is_named_not_cut(self):
        long = self.split_of(["S2"], "S5", "d" * 40, FOUND + "\n" + "word " * 9000)
        with self.vendor():
            self.make(long)
        prompt = self.asked[0][1]
        self.assertIn("(long: read `## Split from S2 into S5", prompt)
        self.assertLess(len(prompt.encode()), v.MESSAGE_CAP)

    def test_a_chain_of_long_splits_fits_the_prompt(self):
        split = self.split
        for n in range(4, 10):
            (self.wt / ("shop/part%d.py" % n)).write_text("part = %d\n" % n)
        self.commit("parts")
        cut = "\nREPEAT: smaller cut: leaves out shop/part%d.py:1, a part"
        for n in range(4, 9):
            with self.vendor(ANSWER.replace("hold signed", "way %d: hold signed" % n) + (cut % n if n > 4 else "")):
                self.make(split)
            split = self.split_of(["S%d" % (n - 1)], "S%d" % n, ("%x" % n) * 40, FOUND + "\n\n" + self.found("shop/part%d.py:1" % (n + 1)) + " word" * 2800)
        with self.vendor(ANSWER.replace("hold signed", "way 9: hold signed") + cut % 9):
            self.make(split)
        prompt = self.asked[0][1]
        self.assertLess(len(prompt.encode()), v.MESSAGE_CAP)
        self.assertIn("Task: the cart", prompt)
        self.assertIn("(long: read `## Split from S3 into S4", prompt)

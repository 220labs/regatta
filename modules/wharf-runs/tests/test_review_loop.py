"""The build review loop's one text (attended-review-split S10): `build-review prompt --mode build` against the paragraph
main's dispatch held itself. No git, no network, no reviewer. Run by test_build_review.sh, or alone."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "modules/wharf-runs/lib"))
import review_loop

# dispatch's nine values for three builds, with the worktree each is for, and the sha256 of the paragraph main's dispatch
# printed for them before the text moved into the template (its own line, run through bash). A change to a build's words
# is made on purpose: the failing case prints the new digests to put here.
BUILDS = {
    "plain": ("17fac342a46dfa37d4ed6876f366c3bfbad6ce8756bce11626d29192a7446d9f", "/w/repo/.claude/wt", dict(
        brief="/w/repo/.claude/wt/docs/handoff/b.md", p_check="/r/bin/check", p_review="/r/bin/build-review",
        rv_answer="A run on a branch whose loop stopped: read `/r/bin/build-review answer /w`.", rv_cap="2",
        rv_file=" A small defect is filed: `/r/bin/todo-md route /w`.", rv_gate="/r/bin/review-gate", rv_main="main",
        rv_route="`/r/libexec/pr route`")),
    "bare": ("e704adb1c98330d2ea1ccbfe18b662069e07e390e5aa9fcad70fe81bcb6b8dce", "/w/other", dict(
        brief="/w/other/b.md", p_check="check", p_review="build-review", rv_answer="Answer.", rv_cap="1", rv_file="",
        rv_gate="review-gate", rv_main="master", rv_route="wharf's `pr route`")),
    "odd": ("43b255eb32af678e4002788455b81b92e7f4248f3f1f04aa45b9603533a737e7", "/w/a b/@base@", dict(
        brief="/w/a b/@wt@ & \\1 $HOME `x`.md", p_check="/r o/check", p_review="/r o/build-review",
        rv_answer="Two\nlines — “quoted” \"text\" @rv_cap@.", rv_cap="2,3", rv_file=" [build] # no mark", rv_gate="/r o/gate",
        rv_main="release/1.x", rv_route="`/r o/pr route`")),
}


class ReviewLoop(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = Path(temp.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(ROOT) + "\n")
        self.env = dict(PATH=os.environ["PATH"], HOME=temp.name, REGATTA_CONFIG=str(config), PYTHONDONTWRITEBYTECODE="1",
                        PYTHONUTF8="1")

    def prompt(self, wt, *args, stdin):
        return subprocess.run([sys.executable, str(ROOT / "modules/wharf-runs/bin/build-review"), "prompt", wt, *args],
                              input=stdin.encode(), capture_output=True, env=self.env, timeout=60)

    def test_the_build_text_is_mains_paragraph_byte_for_byte(self):
        got = {}
        for name, (_, wt, values) in BUILDS.items():
            p = self.prompt(wt, "--mode", "build", stdin=json.dumps(values))
            self.assertEqual((p.returncode, p.stderr), (0, b""))
            got[name] = hashlib.sha256(p.stdout[:-1]).hexdigest()   # less print's newline
        self.assertEqual(got, {name: row[0] for name, row in BUILDS.items()})

    def test_a_third_reader_is_a_builds_round_1_call_in_the_foreground_and_no_attended_loops(self):
        _, wt, values = BUILDS["plain"]
        said = self.prompt(wt, "--mode", "build", stdin=json.dumps(values)).stdout.decode()
        line = next(x for x in review_loop.TEMPLATE.read_text(encoding="utf-8").splitlines() if "third-reader" in x)
        self.assertTrue(line.startswith("[build] "))
        for words in ("on this session's first round, where that plan names both agents", "as that message's only bash call",
                      "`/r/bin/build-review third-reader /w/repo/.claude/wt --base origin/main --out <third file>`",
                      "in the foreground with a bash timeout of 1800000, never run_in_background",
                      "add `--third-reader <third file>` to that merge and to (e)'s `round`",
                      "a later round takes none, bar the review of a replacement in its copy"):
            self.assertIn(words.lower(), said.lower())

    def test_a_redesign_is_offered_only_where_its_ruling_may_act(self):
        key = Path(self.env["REGATTA_CONFIG"]) / "wharf-runs/diverge-early-mode"
        key.parent.mkdir()
        _, wt, values = BUILDS["plain"]
        for mode, offered in (("off", False), ("shadow", False), ("ab", True), ("arm", True)):
            key.write_text(mode + "\n")
            p = self.prompt(wt, "--mode", "build", stdin=json.dumps(values))
            self.assertEqual((p.returncode, p.stderr, b"PROPOSE_REDESIGN" in p.stdout), (0, b"", offered), mode)

    def test_a_value_missing_extra_or_torn_gets_no_text(self):
        _, wt, values = BUILDS["plain"]
        for stdin in ("", "{torn", "[]", json.dumps({k: v for k, v in values.items() if k != "rv_cap"}),
                      json.dumps(dict(values, rv_cap=2)), json.dumps(dict(values, extra="x"))):
            with self.subTest(stdin=stdin[:20]):
                p = self.prompt(wt, "--mode", "build", stdin=stdin)
                self.assertEqual((p.returncode, p.stdout), (2, b""))
                self.assertIn(b"no loop text", p.stderr)

    def test_a_builds_text_is_printed_for_its_named_mode_alone(self):
        for args in ((), ("--mode", "attended"), ("--mode", "guest")):   # the default is a person's own session's
            with self.subTest(args=args):
                p = self.prompt("/w", *args, stdin=json.dumps(BUILDS["plain"][2]))
                self.assertEqual((p.returncode, p.stdout), (2, b""))

    def test_an_unknown_mark_or_slot_refuses(self):
        for text, why in (("[nobody] x", "no reader nobody"), ("[build nobody] x", "no reader nobody"),
                          ("@nothing@ x", "no value for nothing"), ("# only a note", "any line")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, why):
                review_loop.render({"build"}, {}, text)

    def test_a_near_miss_of_a_mark_or_a_slot_refuses_for_every_reader(self):
        for text in ("[Attended] x", "[attended]x", " [guest] x", "[ours ] x", "[build] [ours] x", "x [guest] y", "[] x",
                     "@Base@ x", "@base x", "@p-review@ x", "[guest] @Base@ x"):
            for readers in ({"build"}, {"attended", "guest"}):
                with self.subTest(text=text), self.assertRaisesRegex(ValueError, "does not read in"):
                    review_loop.render(readers, {"base": "b"}, "fine\n" + text)
        self.assertEqual(review_loop.render({"attended", "ours"}, {}, "[build ours] a\n[guest] b\n[attended] a list, [] too"),
                         "a a list, [] too")

    def test_a_value_that_looks_like_a_mark_or_a_slot_is_printed_as_it_is(self):
        self.assertEqual(review_loop.render({"build"}, {"a": "@b@", "b": "[build] no"}, "@a@ one\n[build] two @b@"),
                         "@b@ one two [build] no")


if __name__ == "__main__":
    unittest.main()

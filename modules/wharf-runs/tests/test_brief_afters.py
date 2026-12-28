"""A refreshed ship brief reaches dispatch's real dependency reader, with examples intact.

Standalone or run by test_ship.sh; scratch Git blobs only, no origin, queue or live config.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


sys.dont_write_bytecode = True
BIN = Path(__file__).resolve().parents[1] / "bin"
REAL = "claude/h/real"
EXAMPLE = "claude/h/example"
STALE = "claude/h/stale"


class BriefAfters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name).resolve()
        cls.repo = cls.root / "repo"
        cls.repo.mkdir()
        (cls.root / "config").mkdir()
        drop = ("GIT_", "REGATTA_", "DISPATCH_", "CLAUDE", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "LANDED_")
        env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
        env.update(HOME=str(cls.root), REGATTA_CONFIG=str(cls.root / "config"),
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
        scoped = patch.dict(os.environ, env, clear=True)
        scoped.start()
        cls.addClassCleanup(scoped.stop)
        subprocess.run(["git", "init", "-q", "-b", "main", str(cls.repo)], check=True)
        sys.path.insert(0, str(BIN))
        cls.addClassCleanup(sys.path.remove, str(BIN))
        import shipforeign
        cls.foreign = shipforeign
        # Extract exactly one function; no suite section or dispatcher startup is executed.
        source = (BIN / "dispatch").read_text()
        start = source.index("read_afters() {\n")
        reader = source[start:source.index("\n}\n", start) + 3]
        cls.script = cls.root / "read-afters.sh"
        cls.script.write_text("set -eu\n" + reader + '\nhere=$1; repo=$2; branch=claude/h/this\n'
                              'afters=(); brief_afters=(); brief_named=()\n'
                              'read_afters "$repo" "$3"\n'
                              'printf "%s\\n" ${afters[@]+"${afters[@]}"}\n')

    def dependencies(self, text):
        blob = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"],
                              input=text, text=True, capture_output=True, check=True).stdout.strip()
        read = subprocess.run(["bash", str(self.script), str(BIN.parent), str(self.repo), blob],
                              text=True, capture_output=True, check=True, cwd=self.repo)
        return read.stdout.split()

    def refreshed(self, text, want):
        changed = self.foreign.rewrite_after_text(
            text, want, None, self.repo, re.compile(r"^[\s*-]*[Aa]fter\**:\**\s+(?P<names>.*)$"),
            re.compile(r"^Ship: "))
        return changed[0] if changed else text

    def test_refreshed_fenced_examples_never_reach_dispatch(self):
        for fence in ("```", "~~~", "````"):
            with self.subTest(fence=fence):
                example = "%smarkdown\nAfter: %s\n%s\n" % (fence, EXAMPLE, fence)
                brief = example + "Ship: docs/course.md S1\nAfter: %s\n" % STALE
                refreshed = self.refreshed(brief, [REAL])
                self.assertIn(example, refreshed)
                self.assertNotIn(STALE, refreshed)
                self.assertEqual(self.dependencies(refreshed), [REAL])

    def test_no_planned_wait_leaves_only_the_preserved_example(self):
        example = "```\nAfter: %s\n```\n" % EXAMPLE
        refreshed = self.refreshed(example + "Ship: docs/course.md S1\nAfter: %s\n" % STALE, [])
        self.assertIn(example, refreshed)
        self.assertEqual(self.dependencies(refreshed), [])

    def test_matching_live_wait_still_ignores_examples(self):
        brief = "~~~\nAfter: %s\n~~~\nShip: docs/course.md S1\nAfter: %s\n" % (EXAMPLE, REAL)
        self.assertEqual(self.refreshed(brief, [REAL]), brief)
        self.assertEqual(self.dependencies(brief), [REAL])

    def test_indented_code_is_not_a_dependency(self):
        self.assertEqual(self.dependencies("    After: %s\n**After:** %s, %s\n" % (EXAMPLE, REAL, REAL)), [REAL])

    def test_inline_backticks_do_not_open_a_fence(self):
        brief = "```literal```\nAfter: claude/h/required\n"
        self.assertEqual(self.dependencies(brief), ["claude/h/required"])
        refreshed = self.refreshed("Ship: docs/course.md S1\n" + brief, [REAL])
        self.assertIn("```literal```", refreshed)
        self.assertEqual(self.dependencies(refreshed), [REAL])

    def test_fence_like_content_cannot_close_the_example(self):
        brief = ("Ship: docs/course.md S1\n```markdown\n```python\n"
                 "After: claude/h/this\n```\nAfter: %s\n" % REAL)
        self.assertEqual(self.dependencies(brief), [REAL])
        self.assertEqual(self.refreshed(brief, [REAL]), brief)

    def test_closers_match_the_shared_fence_contract(self):
        for opener, content, closer in (("```markdown", "````python", "```` \t"),
                                        ("~~~markdown", "~~~python", "~~~~ \t"),
                                        ("  ```markdown", "      ```", "     ```")):
            with self.subTest(opener=opener, content=content):
                brief = "%s\n%s\nAfter: %s\n%s\nAfter: %s\n" % (opener, content, EXAMPLE, closer, REAL)
                self.assertEqual(self.dependencies(brief), [REAL])

    def test_block_mask_agrees_with_the_actual_shared_fence_reader(self):
        common = self.foreign.landed.core()
        self.assertIsNotNone(common)
        for opener in ("```markdown", "~~~markdown", "````", "```literal```", "    ```markdown", "\t~~~"):
            for content in ("```python", "~~~python", "    ```", "```", "`````", "~~~", "~~~~", "```literal```"):
                with self.subTest(opener=opener, content=content):
                    lines = [opener, "After: " + EXAMPLE, content, "After: " + EXAMPLE, "```", "After: " + REAL]
                    expected = [hidden or line.startswith(("    ", "\t"))
                                for line, hidden in zip(lines, common.fenced(lines))]
                    self.assertEqual([line == "" for line in self.foreign.own_lines("\n".join(lines)).split("\n")], expected)

    def test_legacy_value_parser_still_preserves_token_rules_and_duplicates(self):
        parser = self.foreign.landed.brief_afters
        values = "[%s](https://example.invalid/tree/%s), `%s`; %s" % (REAL, EXAMPLE, REAL, STALE)
        self.assertEqual(parser(values, self.repo), [REAL, STALE])
        self.assertEqual(parser(values, self.repo, dedup=False), [REAL, REAL, STALE])
        legacy = subprocess.run([sys.executable, "-B", str(BIN / "landed.py"), "brief-afters", str(self.repo)],
                                input=values, text=True, capture_output=True, check=True)
        self.assertEqual(legacy.stdout.split(), [REAL, STALE])


if __name__ == "__main__":
    unittest.main()

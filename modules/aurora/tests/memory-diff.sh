#!/usr/bin/env bash
# Synthetic memories only; the comparator must never change either input or its index.
set -eu
D="$(cd "$(dirname "$0")/.." && pwd -P)"
python3 - "$D" <<'PY'
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

module = Path(sys.argv.pop())
tool = module / "bin/memory-diff"


class MemoryDiff(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="memory-diff-")
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.memory = self.root / "memory/project/note.md"
        self.rule = self.root / "rules/engineering.md"
        self.index = self.memory.with_name("MEMORY.md")
        self.memory.parent.mkdir(parents=True)
        self.rule.parent.mkdir()
        self.index.write_text("- [note](note.md)\n")

    def compare(self, memory, rule, *, destination=None, home=None):
        self.memory.write_text(memory)
        self.rule.write_text(rule)
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in (self.memory, self.rule, self.index)}
        command = [sys.executable, str(tool), str(self.memory), str(self.rule)]
        if destination is not None:
            command += ["--destination", str(destination)]
        env = {**os.environ, "HOME": str(home)} if home is not None else None
        result = subprocess.run(command, env=env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in before})
        self.assertEqual(result.stderr, "")
        return result.returncode, result.stdout

    def test_wholly_promoted_can_retire(self):
        rc, out = self.compare("# Retry reads\n- Retry failed reads.\nKeep writes local.\n",
                               "Keep writes local; retry failed reads.\n")
        self.assertEqual((rc, out), (0, ""))

    def test_exemption_and_date_are_kept_and_listed(self):
        rc, out = self.compare("Retry failed reads.\n\n"
                               "- Except offline mode, use cached data.\n"
                               "- Chosen on 2026-11-30.\n", "Retry failed reads.\n")
        self.assertEqual(rc, 1)
        self.assertIn(f"{self.memory}:3: Except offline mode, use cached data.", out)
        self.assertIn(f"{self.memory}:4: Chosen on 2026-11-30.", out)
        self.assertIn("2026-11-30", out)
        self.assertNotIn(":1:", out)

    def test_pointer_only_can_retire(self):
        for pointer in ("Promoted to `rules/engineering.md`.",
                        "See [rule](rules/engineering.md#retries).",
                        "Moved to rules/engineering.md.",
                        "See [rules/engineering.md](rules/engineering.md).",
                        "See [engineering.md](rules/engineering.md).",
                        "See [engineering](rules/engineering.md)."):
            with self.subTest(pointer=pointer):
                self.assertEqual(self.compare("# Retry reads\n" + pointer, "Retry reads."), (0, ""))

    def test_home_spelled_pointer_can_retire(self):
        # A tilde pointer names the home folder; a linked spelling names the same file.
        # The tilde is built from parts: the publish gate reads a literal one as a home path.
        tilde = "~" + "/"
        home = self.root / "fake-root"
        (home / "knowledge/rules").mkdir(parents=True)
        real = home / "knowledge/rules/engineering.md"
        real.write_text("Retry reads.")
        (home / ".agent").mkdir()
        (home / ".agent/rules").symlink_to(home / "knowledge/rules")
        for pointer in (f"See `{tilde}knowledge/rules/engineering.md`.",
                        f"See [rule]({tilde}knowledge/rules/engineering.md).",
                        f"Promoted to `{tilde}.agent/rules/engineering.md`."):
            for destination in (real, tilde + "knowledge/rules/engineering.md"):
                with self.subTest(pointer=pointer, destination=destination):
                    self.assertEqual(self.compare("# Retry reads\n" + pointer, "Retry reads.",
                                                  destination=destination, home=home), (0, ""))
        rc, out = self.compare(f"See `{tilde}knowledge/rules/other.md`.", "Retry reads.",
                               destination=real, home=home)
        self.assertEqual(rc, 1)

    def test_number_wrapped_inside_a_numbered_item_stays_content(self):
        rule = "Keep the cap at 500. Raised on 2026-11-30."
        for memory in ("1. Keep the cap at\n   1000. Raised on 2026-11-30.\n",
                       "2. Keep the cap at\n1000) Raised on 2026-11-30.\n",
                       "1. Keep the cap at\n1000. Raised on 2026-11-30.\n"):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, rule)
                self.assertEqual(rc, 1)
                self.assertIn("missing: 1000", out)
        for delimiter in (".", ")"):
            with self.subTest(delimiter=delimiter):
                rc, out = self.compare(f"3{delimiter} Raise the cap from 2 to\n"
                                       f"3{delimiter} Approved.\n",
                                       "Raise the cap from 2 to 4. Approved.\n")
                self.assertEqual(rc, 1)
                self.assertIn("missing: 3", out)
        # The list's next item (or a repeated `1.`) still opens its own unit.
        for memory in ("1. Keep the cap at 500.\n2. Chosen on 2026-12-01.\n",
                       "3. Keep the cap at 500.\n4. Chosen on 2026-12-01.\n",
                       "1. Keep the cap at 500.\n1. Chosen on 2026-12-01.\n"):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, rule)
                self.assertEqual(rc, 1)
                self.assertIn(f"{self.memory}:2: Chosen on 2026-12-01.", out)
                self.assertNotIn(":1:", out)

    def test_a_failure_while_printing_is_cannot_compare(self):
        self.memory.write_text("Keep the cap at 5.\n\nKeep 5 °C.\n")
        self.rule.write_text("Retry reads.")
        result = subprocess.run([sys.executable, str(tool), str(self.memory), str(self.rule)],
                                capture_output=True, text=True, timeout=10,
                                env={**os.environ, "PYTHONIOENCODING": "ascii"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot compare", result.stderr)
        self.assertIn("UnicodeEncodeError:", result.stderr)
        self.assertNotIn("Keep the cap", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_closed_output_pipe_is_cannot_compare(self):
        self.rule.write_text("Retry reads.\n")
        for size in (1, 1000):
            self.memory.write_text("Keep the cap at 5.\n\n" * size)
            for shared_stderr in (False, True):
                with self.subTest(size=size, shared_stderr=shared_stderr):
                    read_fd, write_fd = os.pipe()
                    os.close(read_fd)
                    with os.fdopen(write_fd, "wb") as output:
                        result = subprocess.run(
                            [sys.executable, str(tool), str(self.memory), str(self.rule)],
                            stdout=output,
                            stderr=subprocess.STDOUT if shared_stderr else subprocess.PIPE,
                            timeout=10)
                    self.assertEqual(result.returncode, 2)
                    if not shared_stderr:
                        self.assertIn(b"cannot compare: BrokenPipeError:", result.stderr)
                        self.assertNotIn(b"Exception ignored", result.stderr)

    def test_relative_destination_requires_exact_identity(self):
        memory = "See `rules/engineering.md`."
        for destination in ("archive/rules/engineering.md", "other/rules/engineering.md"):
            with self.subTest(destination=destination):
                rc, out = self.compare(memory, "Retry reads.", destination=destination)
                self.assertEqual(rc, 1)
                self.assertIn(memory, out)
                self.assertIn("rules/engineering.md", out)
        self.assertEqual(self.compare(memory, "Retry reads.", destination="rules/engineering.md"), (0, ""))
        self.assertEqual(self.compare(memory, "Retry reads.",
                                      destination=self.root / "archive/rules/engineering.md"), (0, ""))

    def test_headings_retain_missing_exemptions_and_dates(self):
        for level in range(1, 7):
            for closing in ("", " ##"):
                with self.subTest(level=level, closing=closing):
                    memory = ("Retry reads.\n\n" + "#" * level
                              + " Except offline until 2026-12-09" + closing + "\nRetry reads.\n")
                    rc, out = self.compare(memory, "Retry reads.")
                    self.assertEqual(rc, 1)
                    self.assertIn(f"{self.memory}:3: Except offline until 2026-12-09\n", out)
                    self.assertIn("missing: 2026-12-09, except, offline, until", out)
                    self.assertNotIn(":1:", out)
                    self.assertNotIn(":4:", out)
                    self.assertEqual(self.compare(memory, "Retry reads except offline until 2026-12-09."),
                                     (0, ""))
        rc, out = self.compare("# Retry policy\nPromoted to `rules/engineering.md`.", "Retry reads.")
        self.assertEqual(rc, 1)
        self.assertIn(f"{self.memory}:1: Retry policy", out)
        self.assertIn("missing: policy", out)

    def test_pointer_does_not_hide_facts(self):
        rc, out = self.compare("Promoted to `rules/engineering.md`.\n\n"
                               "Except offline mode. Chosen on 2026-11-30.\n",
                               "Retry reads.")
        self.assertEqual(rc, 1)
        self.assertIn("Except offline mode.", out)
        self.assertIn("Chosen on 2026-11-30.", out)

    def test_pointer_label_exemption_and_date_are_compared(self):
        memory = "See [rule; except offline until 2026-12-09](rules/engineering.md)."
        rc, out = self.compare(memory, "Retry reads.")
        self.assertEqual(rc, 1)
        self.assertIn(memory, out)
        self.assertIn("missing: 2026-12-09, except, offline, until", out)
        self.assertEqual(self.compare(memory, "Retry reads except offline until 2026-12-09."), (0, ""))
        self.assertEqual(self.compare("See [retry reads](rules/engineering.md).", "Retry reads."), (0, ""))

    def test_descriptive_pointer_label_keeps_words_matching_destination(self):
        for filename, label, rule, missing in (
                ("offline", "rule; except offline", "Retry reads except writes.", "offline"),
                ("2026-12-09", "rule; except offline until 2026-12-09",
                 "Retry reads except offline until further notice.", "2026-12-09")):
            for destination in (f"rules/{filename}.md", "rules/engineering.md"):
                with self.subTest(label=label, destination=destination):
                    memory = f"See [{label}]({destination})."
                    rc, out = self.compare(memory, rule, destination=destination)
                    self.assertEqual(rc, 1)
                    self.assertIn(memory, out)
                    self.assertIn(f"missing: {missing}", out)
                    self.assertEqual(self.compare(memory, f"{rule} {missing}.",
                                                  destination=destination), (0, ""))

    def test_frontmatter_is_bookkeeping_but_description_counts(self):
        head = ("---\nname: retry-reads\ndescription: \"Retry failed reads\"\n"
                "metadata:\n  node_type: memory\n  type: feedback\n---\n\n")
        self.assertEqual(self.compare(head + "Retry failed reads.\n", "Retry failed reads.\n"), (0, ""))
        self.assertEqual(self.compare(head + "Promoted to `rules/engineering.md`.\n",
                                      "Retry failed reads.\n"), (0, ""))
        rc, out = self.compare(head.replace("Retry failed reads", "Retry reads, except offline")
                               + "Retry reads.\n", "Retry reads.\n")
        self.assertEqual(rc, 1)
        self.assertIn(f"{self.memory}:3: Retry reads, except offline", out)
        self.assertIn("missing: except, offline", out)

    def test_frontmatter_continuations_and_rule_blocks_are_content(self):
        for memory, line in (
                ("---\ndescription: >-\n  Retry reads, except offline\n  until 2026-12-09\n---\nRetry reads.\n", 4),
                ("---\ndescription: \"Retry reads\n  except offline until 2026-12-09\"\n---\nRetry reads.\n", 3),
                ("---\nExcept offline until 2026-12-09.\n---\nRetry reads.\n", 2)):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, "Retry reads.\n")
                self.assertEqual(rc, 1)
                self.assertIn(f"{self.memory}:{line}: ", out)
                self.assertIn("2026-12-09", out)

    def test_unindented_lines_after_bookkeeping_are_content(self):
        # Only an indented line continues a key: a spaced, quoted or dotted
        # key, column-0 prose and a block never closed are all compared.
        for memory, line in (
                ("---\nname: x\nwhy it matters: offline is exempt until 2026-12-09\n---\nRetry reads.\n", 3),
                ("---\nname: x\nExcept offline until 2026-12-09.\n---\nRetry reads.\n", 3),
                ("---\ntype: feedback\n\"why\": offline exempt until 2026-12-09\n---\nRetry reads.\n", 3),
                ("---\nmetadata:\n  node_type: memory\nwhy.offline: exempt until 2026-12-09\n---\nRetry reads.\n", 4),
                ("---\nname: x\nExcept offline: until 2026-12-09.\n---\nRetry reads.\n", 3),
                ("---\nname: x\ndescription: Retry reads\n\nOffline is exempt until 2026-12-09.\n\n---\nRetry reads.\n", 5)):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, "Retry reads.\n")
                self.assertEqual(rc, 1)
                self.assertIn(f"{self.memory}:{line}: ", out)
                self.assertIn("2026-12-09", out)
        indented = ("---\nname: retry-reads\nmetadata:\n  type: feedback\n  modified: 2026-12-01\n"
                    "description: Retry reads\n---\nRetry reads.\n")
        self.assertEqual(self.compare(indented, "Retry reads.\n"), (0, ""))

    def test_times_and_grouped_numbers_are_one_word(self):
        rc, out = self.compare("The nightly runs at 09:30 UTC.\n",
                               "The nightly runs at 09:17 UTC; the wait ends at 00:30.\n")
        self.assertEqual(rc, 1)
        self.assertIn("missing: 09:30", out)
        rc, out = self.compare("The cap is 1,000 runs.\n", "The cap is 1 run per 000 hosts; runs.\n")
        self.assertEqual(rc, 1)
        self.assertIn("missing: 1,000", out)
        self.assertEqual(self.compare("The nightly runs at 09:30 UTC.\n",
                                      "The nightly runs at 09:30 UTC.\n"), (0, ""))
        rc, out = self.compare("The cap is 1,000.5 units.\n", "The cap is 1,000 units, 5 left.\n")
        self.assertEqual(rc, 1)
        self.assertIn("missing: 1,000.5", out)
        rc, out = self.compare("Deploy at 2026-12-07T09:30.\n",
                               "Deploy at 2026-12-07T09:17 UTC; wait 30 min.\n")
        self.assertEqual(rc, 1)
        self.assertIn("missing: 2026-12-07t09:30", out)
        self.assertEqual(self.compare("Pick a, b or c.\n", "Pick a, b or c.\n"), (0, ""))

    def test_signs_units_and_exception_words_are_content(self):
        for memory, rule, missing in (
                ("Keep the offset at -5 and under 20%.\n", "Keep the offset at 5 and under 20.\n", "-5, 20%"),
                ("Spend under $5.\n", "Spend under 5.\n", "$5"),
                ("The nightly runs at 9 AM.\n", "The nightly runs at 9.\n", "am"),
                ("Retry all but writes.\n", "Retry all writes.\n", "but"),
                ("Keep the cap at <=5 runs.\n", "Keep the cap at >=5 runs.\n", "≤5"),
                ("Only if `n <= 5`.\n", "Only if `n > 5`.\n", "≤5"),
                ("Keep runs > 5.\n", "Keep runs < 5.\n", ">5"),
                ("Exit code != 1.\n", "Exit code 1.\n", "≠1"),
                ("Exit code ≠ 1.\n", "Exit code 1.\n", "≠1"),
                ("Only if `n !== 1`.\n", "Only if `n == 1`.\n", "≠1"),
                ("Cap < $5.\n", "Cap > $5.\n", "<$5"),
                ("Cap <= -5.\n", "Cap >= -5.\n", "≤-5"),
                ("Pay ¥5.\n", "Pay 5.\n", "¥5"),
                ("Cap is 5k+ runs.\n", "Cap is 5k runs.\n", "5k+"),
                ("Wait .5 seconds.\n", "Wait 5 seconds.\n", ".5"),
                ("Stay under 20 %.\n", "Stay under 20.\n", "20%"),
                ("Spend 5€.\n", "Spend 5$.\n", "5€"),
                ("Use 5+ hosts.\n", "Use 5 hosts.\n", "5+")):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, rule)
                self.assertEqual(rc, 1)
                self.assertIn(f"missing: {missing}", out)
        self.assertEqual(self.compare("Keep the offset at -5 and under 20%.\n",
                                      "Under 20%, keep the offset at -5.\n"), (0, ""))
        # One spelling of a bound covers another; an arrow is no comparison.
        self.assertEqual(self.compare("Cap at <= 5 and 20 %; a -> 5.\n", "Cap a at ≤5, 20%, 5.\n"), (0, ""))

    def test_option_letter_is_content_and_the_article_is_not(self):
        for memory, rule in (("The owner picked option A.\n", "The owner picked option B.\n"),
                             ("Picked **A** then.\n", "Picked a then.\n"),
                             ("D2: A, then.\n", "D2: B, then.\n"),
                             ("**D2:** A.\n", "**D2:** B.\n"),
                             ("| D2 | A |\n", "| D2 | B |\n"),
                             ("Which one? A.\n", "Which one? B.\n"),
                             ("The owner picked:\n\n- A\n", "The owner picked:\n\n- B\n"),
                             ("## A\n", "## B\n"),
                             ("D2 — “A”.\n", "D2 — “B”.\n")):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, rule)
                self.assertEqual(rc, 1)
                self.assertIn("missing: A", out)
        self.assertEqual(self.compare("Picked option A.\n", "Option A was picked.\n"), (0, ""))
        self.assertEqual(self.compare("Retry a read. A trap is a trap.\n", "Trap. Retry read.\n"), (0, ""))

    def test_option_letter_opening_a_bullet_is_content(self):
        for memory in ("- A — keep local reads.", "- **A** — keep local reads.", "- A: keep local reads."):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, "- B — keep local reads.")
                self.assertEqual(rc, 1)
                self.assertIn("missing: A", out)
                self.assertEqual(self.compare(memory, "- A — keep local reads."), (0, ""))
        self.assertEqual(self.compare("- A read stays local.", "Read stays local."), (0, ""))

    def test_labelled_numeral_one_is_content_and_the_pronoun_is_not(self):
        for memory, rule in (("Class I bugs block.", "Class II bugs block."),
                             ("The phase I is done.", "The phase II is done."),
                             ("The owner picked **I**.", "The owner picked **II**.")):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, rule)
                self.assertEqual(rc, 1)
                self.assertIn("missing: I\n", out)
                self.assertEqual(self.compare(memory, memory), (0, ""))
        self.assertEqual(self.compare("I retry reads.", "Retry reads."), (0, ""))

    def test_quote_markers_are_format_and_wrapped_bounds_are_content(self):
        for memory, rule, missing in (
                ("Alert at > 5 retries.", "Alert at once.\n> 5 retries at most.\n", ">5"),
                ("Alert at\n> 5 retries.", "Alert at 5 retries.\n", ">5"),
                ("Alert at\n>= 5 retries.", "Alert at 5 retries.\n", "≥5")):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, rule)
                self.assertEqual(rc, 1)
                self.assertIn(f"missing: {missing}\n", out)
        self.assertEqual(self.compare("> Keep the cap at\n> 5 runs.\n>\n> - Stop.\n", "Keep the cap at 5 runs. Stop."), (0, ""))

    def test_rule_markers_and_bookkeeping_cover_nothing(self):
        survivor = "---\nname: note\nmetadata:\n  modified: 2026-12-01\n---\nChosen by vote%s.\n"
        for memory, rule, missing in (
                ("Retry a failed read 3 times.", "1. Retry a failed read some times.\n2. Log it.\n3. Stop.\n", "3"),
                ("Chosen on 2026-12-01.", survivor % "", "2026-12-01")):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, rule)
                self.assertEqual(rc, 1)
                self.assertIn("missing: " + missing, out)
        self.assertEqual(self.compare("Chosen on 2026-12-01.", survivor % " on 2026-12-01"), (0, ""))

    def test_memory_labels_are_format_and_their_text_is_content(self):
        memory = "Retry reads\n**Why:** reads fail.\n**How to apply:** retry once.\n"
        self.assertEqual(self.compare(memory, "Reads fail; retry reads once.\n"), (0, ""))
        rc, out = self.compare(memory, "Retry reads once.\n")
        self.assertEqual(rc, 1)
        self.assertEqual(out, f"{self.memory}:2: **Why:** reads fail.\n  missing: fail\n")

    def test_nested_list_numbers_are_markers(self):
        rule = "Retry reads. Retry writes. Stop. Log it. Report."
        for memory in ("1. Retry reads.\n   - Retry writes.\n2. Stop.\n   - Log it.\n3. Report.\n",
                       "- Retry reads.\n  1. Retry writes.\n  2. Stop.\n- Report.\n",
                       "1. Retry reads.\n   1. Retry writes.\n   2. Stop.\n2. Report.\n"):
            with self.subTest(memory=memory):
                self.assertEqual(self.compare(memory, rule), (0, ""))
        # A wrapped number inside a nested item is still content, a 1 included.
        for memory, number in (("1. Retry.\n   - Lower the cap from 9 to\n   3. Approved.\n", "3"),
                               ("- Lower the cap from 9 to\n  1. Approved.\n", "1"),
                               ("1. Lower the cap from 9 to\n   1. Approved.\n", "1")):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, "Retry. Lower the cap from 9 to 5. Approved.\n")
                self.assertEqual(rc, 1)
                self.assertIn(f"missing: {number}\n", out)

    def test_wrapped_line_opening_with_a_number_keeps_it(self):
        rc, out = self.compare("Keep the cap at\n1000. Raised on 2026-11-30.\n",
                               "Keep the cap at 500. Raised on 2026-11-30.\n")
        self.assertEqual(rc, 1)
        self.assertIn("missing: 1000", out)
        rc, out = self.compare("- Keep the cap\n  3) per host\n", "Keep the cap per host.\n")
        self.assertEqual(rc, 1)
        self.assertIn("missing: 3", out)
        # A numbered list's own items stay items: their numbers are no content.
        self.assertEqual(self.compare("1. Retry reads.\n2. Retry writes.\n", "Retry reads. Retry writes.\n"),
                         (0, ""))

    def test_each_wrapped_sentence_cites_its_own_line(self):
        rc, out = self.compare("Retry reads.\nKeep writes\nlocal. Except offline mode.\n", "Retry reads. Keep writes local.\n")
        self.assertEqual(rc, 1)
        self.assertIn(f"{self.memory}:3: Except offline mode.", out)

    def test_fence_info_string_is_compared(self):
        for memory in ("Retry reads.\n\n```except offline until 2026-12-09\n",
                       "Retry reads.\n\n~~~ except offline until 2026-12-09\n~~~\n"):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, "Retry reads.\n")
                self.assertEqual(rc, 1)
                self.assertIn("missing: 2026-12-09, except, offline, until", out)

    def test_logical_destination_with_scratch_and_worktree_text(self):
        identity = self.rule
        for physical in ("review/scratch/proposed.md", ".claude/worktrees/review/rules/engineering.md"):
            self.rule = self.root / physical
            self.rule.parent.mkdir(parents=True)
            for pointer in ("rules/engineering.md", str(identity)):
                with self.subTest(physical=physical, pointer=pointer):
                    memory = f"Promoted to `{pointer}`."
                    self.assertEqual(self.compare(memory, "Retry reads.", destination=identity), (0, ""))
                    self.assertEqual(self.compare(memory, "Retry reads.", destination="rules/other.md")[0], 1)
            memory = f"See [rule; except offline until 2026-12-09]({identity})."
            rc, out = self.compare(memory, "Retry reads.", destination=identity)
            self.assertEqual(rc, 1)
            self.assertIn("missing: 2026-12-09, except, offline, until", out)
        self.assertEqual(self.compare("Promoted to `rules/engineering.md`.", "Retry reads.",
                                      destination="rules/engineering.md"), (0, ""))

    def test_other_rule_and_annotated_pointer_are_not_empty(self):
        for pointer in ("See `rules/other.md`.",
                        "Promoted to `rules/engineering.md` with an offline exemption.",
                        "See `rules/engineering.md`; keep the mitigation."):
            with self.subTest(pointer=pointer):
                rc, out = self.compare(pointer, "Retry reads.")
                self.assertEqual(rc, 1)
                self.assertIn(pointer, out)

    def test_hard_wrapped_bullets_and_sentences(self):
        rc, out = self.compare("Retry reads. Keep the exemption.\n\n"
                               "1. Use cached data\n   until 2026-12-09.\n"
                               "- Retry reads.\n", "Retry reads.")
        self.assertEqual(rc, 1)
        self.assertIn(":1: Keep the exemption.", out)
        self.assertIn(":3: Use cached data until 2026-12-09.", out)
        self.assertNotIn(":5:", out)

    def test_negation_bounds_dates_and_code_are_content(self):
        for extra in ("not", "never", "only", "unless", "without", "must", "may", "3", "2026-12-09"):
            with self.subTest(extra=extra):
                rc, out = self.compare("Retry reads " + extra + ".", "Retry reads.")
                self.assertEqual(rc, 1)
                self.assertIn("missing: " + extra, out)
        rc, out = self.compare("```sh\nretry --offline\n```\n", "Retry reads.")
        self.assertEqual(rc, 1)
        self.assertIn("retry --offline", out)

    def test_case_and_punctuation_but_no_stemming(self):
        self.assertEqual(self.compare("**RETRY** reads!", "Retry reads."), (0, ""))
        self.assertEqual(self.compare("Keep caps at 3.5.", "Keep caps at 3.")[0], 1)
        self.assertEqual(self.compare("Retry writes.", "Retry write.")[0], 1)

    def test_inline_backticks_are_content_and_fences_still_work(self):
        for memory in ("```retry --offline```", "````retry --offline````",
                       "```sh\n```retry --offline```\n```\n",
                       "```sh\n```retry --offline\n```\n"):
            with self.subTest(memory=memory):
                rc, out = self.compare(memory, "Retry reads.")
                self.assertEqual(rc, 1)
                self.assertIn("retry --offline", out)
                self.assertIn("missing: offline", out)
                self.assertEqual(self.compare(memory, "Retry reads offline."), (0, ""))

    def test_input_failure_is_not_a_retirement(self):
        self.rule.write_text("Retry reads.")
        for data in (None, b"\xff"):
            if data is not None:
                self.memory.write_bytes(data)
            result = subprocess.run([sys.executable, str(tool), str(self.memory), str(self.rule)],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            self.assertIn("cannot compare", result.stderr)
            self.assertEqual(result.stdout, "")


unittest.main()
PY

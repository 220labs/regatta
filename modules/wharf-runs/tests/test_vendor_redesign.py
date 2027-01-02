"""The fixer's proposal, the judge's ruling (early-redesign S14) and the replacement (S15), loaded by test_vendor.sh
through test_vendor.py; no vendor starts: each turn is a stand-in under the real role_turn."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import vendorlib as v
import vendorredesign as r

DOC = "docs/plan-2026-12-01.md"
BRIEF = ("# shop\nTask: Build S2 of %s.\nSteps: S2 of %s\nDone means: the list is sorted; the check is green. Nothing is "
         "sent\nNot this: a new flag; a rewrite\n" % (DOC, DOC))
PLAN = ("# Plan\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 2 steps done\n\n## Action plan\n\n"
        "- **S1 — first** · status: not started\n  - Not of this build.\n  ```\n  - an example\n  ```\n"
        "- **S2 — second.** · Keep the old flag · session `worker` | project `x` ·\n  after: S1 · meets: R1, R2, R4, G1, other R3 · "
        "status: not started\n  - Sort by name,\n    then by date.\n    - ties keep order\n"
        "  - not met: R2 — dropped,\n    with a reason\n"
        "  - Refuse an empty list.\n  - carry: from S1: read it once\n\nAfter the plan.\n\n"
        "## Requirements\n\n- **R1 · must** — Ties keep\n  their order.\n- **R2 · should** — It is quick.\n- **R4 · dropped** — It mails the owner.\n")


def block(n, sev="[S2] ", word="WRONG", evidence="sort([b, a]) gives [b, a]"):
    return "shop.py:%d — %sclaim %d\nverdict: %s\nclass: A\nevidence: %s\nfix: sort it\n" % (n, sev, n, word, evidence)


REPORT = "\n".join([block(1), block(2, "[S1] "), block(3, "[S3] "), block(4, ""), block(5, word="OK-BUT"),
                    block(6, evidence="none"), block(7)])
PROPOSED = {"FINDINGS": "F1, F3", "ASSUMPTION": "every caller sorts its own list",
            "COUNTEREXAMPLE": "F3 — the export passes the list as read", "WHY_PATCHING_LEAKS": "the next caller forgets it too",
            "SMALLER_ALTERNATIVE": "sort once where the list is made"}
MINE = "claude/x/two"
HELD = {"C1": "the list is sorted", "C2": "the check is green"}
NOTE = {"ROOT_CAUSE": "sorting is left to each caller (F1, F3)", "THROW_AWAY": "the sort in every caller",
        "NEW_APPROACH": "one sorted list from its maker", "KEEP_FROM_PILOT": "the export and its tests",
        "DONE_MEANS_CHECK": "C1: kept — the maker sorts it\nC2: kept — the same check line runs"}


def told(first, last, fields, **changed):
    rows = {k: x for k, x in dict(fields, **changed).items() if x is not None}
    return "\n".join(["Some words.", first] + ["%s: %s" % row for row in rows.items()] + [last, "More words."])


def answer(**changed):
    return told(r.OPEN, r.CLOSE, PROPOSED, **changed)


def reply(verdict="REDESIGN_IN_PLACE", **changed):
    return told(r.RULING, r.RULED, dict({"VERDICT": verdict, "WIDENS": "none"}, **NOTE), **changed)


class VendorRedesignTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wt = Path(tmp.name).resolve() / "shop"
        (self.wt / "docs").mkdir(parents=True)
        for args in (("init", "-q", "-b", "main"), ("config", "user.useConfigOnly", "true"),
                     ("config", "user.name", "vendor"), ("config", "user.email", "vendor")):
            v.git(self.wt, *args)
        self.commit(PLAN)
        v.git(self.wt, "checkout", "-q", "-b", MINE)
        self.head = v.git(self.wt, "rev-parse", "HEAD")
        self.found = r.findings(REPORT)

    def commit(self, text):
        (self.wt / DOC).write_text(text, encoding="utf-8")
        v.git(self.wt, "add", "-A")
        v.git(self.wt, "commit", "-qm", "docs")

    def test_only_confirmed_tagged_findings_are_numbered_and_three_make_an_offer(self):
        self.assertEqual(self.found, {"F1": "shop.py:1 — [S2] claim 1", "F2": "shop.py:2 — [S1] claim 2",
                                      "F3": "shop.py:7 — [S2] claim 7"})
        self.assertIn("- F3: shop.py:7 — [S2] claim 7", r.offer(self.found))
        two = dict(list(self.found.items())[:2])
        self.assertEqual(r.offer(two), "")
        self.assertIn("fewer than 3", r.proposal(answer(), two, self.wt, self.head, MINE)[1])

    def test_a_proposal_stands_whole_and_no_other_shape_does(self):
        self.assertEqual(r.proposal(answer(), self.found, self.wt, self.head, MINE), (PROPOSED, ""))
        bold = answer().replace(r.OPEN, "**%s**" % r.OPEN).replace("ASSUMPTION:", "**ASSUMPTION:**")
        self.assertEqual(r.proposal(bold, self.found, self.wt, self.head, MINE), (PROPOSED, ""))
        for mark in ("## %s", "%s:"):
            self.assertEqual(r.proposal(answer().replace(r.OPEN, mark % r.OPEN), self.found, self.wt, self.head, MINE), (PROPOSED, ""))
        for ids in ("F1 and F3", "`F1`, **F3**.", "[F1, F3]", "F1; F3", "F1 & F3"):
            self.assertEqual(r.proposal(answer(FINDINGS=ids), self.found, self.wt, self.head, MINE)[1], "")
        for text in ("", None, "Fixed. I did not need PROPOSE_REDESIGN here."):
            self.assertEqual(r.proposal(text, self.found, self.wt, self.head, MINE), (None, ""))
        cases = [(answer(FINDINGS="F1, F9"), "no confirmed finding: F9"), (answer(FINDINGS="F1 F1"), "fewer than 2"),
                 (answer(FINDINGS=None), "fewer than 2"), (answer(COUNTEREXAMPLE="the export is complicated"), "none of its"),
                 (answer(COUNTEREXAMPLE="F2 — a finding it does not tie"), "none of its"),
                 (answer().replace(r.CLOSE, ""), "no single block"), (answer() + answer(), "no single block"),
                 (answer(ASSUMPTION="it holds here\nASSUMPTION: and here too"), "twice"),
                 (answer().replace("FINDINGS:", "Well then\nFINDINGS:"), "before the first label")]
        cases += [(answer(**{name: x}), name + " is missing or bare") for name in r.PROPOSAL[1:] for x in (None, "", "too complicated")]
        cases += [(answer(**{name: x}), name + " is missing or bare") for name, x in (
            ("ASSUMPTION", "it is complicated"), ("WHY_PATCHING_LEAKS", "Costly to fix."), ("COUNTEREXAMPLE", "F3, too complicated"),
            ("COUNTEREXAMPLE", "F1 F2 F3"),
            ("ASSUMPTION", "it's too complicated"), ("ASSUMPTION", "the approach is too complicated"),
            ("WHY_PATCHING_LEAKS", "it’s too much work"))]
        plain = answer(SMALLER_ALTERNATIVE="the current code would work as is")   # the same plain words, none saying hard
        self.assertEqual(r.proposal(plain, self.found, self.wt, self.head, MINE)[1], "")
        for text, why in cases:
            with self.subTest(why=why, text=text):
                got = r.proposal(text, self.found, self.wt, self.head, MINE)
                self.assertIsNone(got[0])
                self.assertIn(why, got[1])

    def test_a_proposal_that_left_an_edit_or_a_commit_does_not_stand(self):
        v.git(self.wt, "tag", MINE)   # a tag of the branch's name leaves the branch itself readable
        self.assertEqual(r.proposal(answer(), self.found, self.wt, self.head, MINE), (PROPOSED, ""))
        (self.wt / "new.py").write_text("x = 1\n")
        self.assertEqual(r.proposal(answer(), self.found, self.wt, self.head, MINE), (None, "the worktree holds changes"))
        self.commit(PLAN)
        self.assertEqual(r.proposal(answer(), self.found, self.wt, self.head, MINE), (None, "the branch is not at the reviewed head"))
        self.assertEqual(r.proposal(answer(), self.found, self.wt, v.git(self.wt, "rev-parse", "HEAD"), MINE), (PROPOSED, ""))
        v.git(self.wt, "checkout", "-q", "--detach", self.head)   # its commit left on the branch, HEAD where it was reviewed
        off = (None, "the worktree is not on the build's branch")
        self.assertEqual(r.proposal(answer(), self.found, self.wt, self.head, MINE), off)
        v.git(self.wt, "checkout", "-q", "-b", "tmp")
        self.assertEqual(r.proposal(answer(), self.found, self.wt, self.head, MINE), off)

    def test_the_criteria_are_the_briefs_and_its_steps_as_the_branch_found_them(self):
        want = ["the list is sorted; the check is green. Nothing is sent", "S2 — second. · Keep the old flag",
                "S2: Sort by name, then by date. - ties keep order", "S2: Refuse an empty list.",
                "R1 (must): Ties keep their order.", "R2 (should): It is quick.", "S2 meets other R3"]
        self.commit(PLAN.replace("Refuse an empty list", "An empty list is fine"))
        self.assertEqual(r.criteria(BRIEF, self.wt, "main"), ({"C%d" % n: x for n, x in enumerate(want, 1)}, ""))
        mark = "<!-- kn1 %s %s -->" % ("a" * 64, "b" * 64)   # a saved note's receipt is no criterion's words
        self.commit(PLAN.replace("ties keep order\n", "ties keep order\n\n    %s\n" % mark).replace("It is quick.\n", "It is quick.\n\n  %s\n" % mark))
        self.assertEqual(r.criteria(BRIEF, self.wt, "HEAD")[0], {"C%d" % n: x for n, x in enumerate(want, 1)})
        three = ["one, wrapped", "two still two", "Tests: three"]
        listed = "- one,\n  wrapped\n- two\n\n  still two\n- Tests: three\n"
        for brief, want in (
                ("Done means:\n" + listed + "\nOther prose.\n- no criterion\n", three),
                ("Done means:\n\n" + listed + "Ship: x\n", three), ("## Done means\n\n" + listed + "\n## Next\n- none\n", three),
                ("- **Done means:** `a; b` prints 3; or it\n  is closed\n- **Not this:** a flag\n", ["`a; b` prints 3; or it is closed"]),
                ("Done means: all of:\n\n- one\n", ["all of:", "one"]), ("Done means: it runs\n\n- a loose list\n", ["it runs"]),
                ("## Done means\n\nBoth of:\n### One\n- a\n### Two\n- b\n## Next\n- c\n", ["Both of:", "a", "b"]),
                ("Done means: it sorts and the\nREADME: names the flag.\nCheck: none\n", ["it sorts and the README: names the flag."]),
                ("Done means: it runs\nRiders: more bugs\nPull request: its body\n", ["it runs"]),
                ("Done means: the list sorts, and issue\n#504 is closed\nNot this: x\n", ["the list sorts, and issue #504 is closed"]),
                ("## Done means\n\n- one\n#504 is closed\n- two\n", ["one #504 is closed", "two"]),
                ("- **Done means:** it runs\n- **Riders:** more bugs\n- **Steps:** none\n", ["it runs"]),
                ("Done means: a holds\nStart here:\n- ```sh\n  make\n  ```\n## Fix round\nDone means: b holds", ["a holds", "b holds"]),
                ("Done means:\n- Tests: three\n- Check: four\n", ["Tests: three", "Check: four"]),
                ("Done means: it prints:\n```\na\n\n- b\n```\nand it exits 0\nNot this: y\n", ["it prints: ``` a - b ``` and it exits 0"]),
                ("Done means:\n- it prints\n  ```\n  - b\n  ```\n- two\n", ["it prints ``` - b ```", "two"]),
                ("Done means: it runs\n\n```\nan example\n```\n", ["it runs"]),
                ("Done means: it runs\nDecide yourself: any choice\nLast step: y\n", ["it runs"]),
                ("```\nDone means: an example\n```\nDone means: it runs\n\nThe threads, as the lookout read them:\nDone means: no\n", ["it runs"])):
            with self.subTest(brief=brief):
                self.assertEqual(list(r.criteria(brief, self.wt, "main")[0].values()), want)
        for brief, why in (("Task: tidy up\n", "no Done means"), (BRIEF.replace("S2", "S9"), "S9"),
                           (BRIEF.replace("plan-", "gone-"), "S2"),
                           (BRIEF.replace("Steps: S2 of docs/plan", "Steps: S2 of docs/gone"), "S2 of docs/gone"),
                           (BRIEF.replace("Steps: S2", "Steps: S2 and S3"), "steps do not read: Steps: S2 and S3 of docs/plan"),
                           (BRIEF.replace("Steps: S2 of %s" % DOC, "Steps: S2 of %s; S2 of docs/b.md" % DOC), "S2 of docs/b.md"),
                           (BRIEF.replace("Steps: S2 of %s" % DOC, "Steps: S2 of `%s` and `docs/b.md`" % DOC), "S2 of docs/b.md"),
                           (BRIEF.replace("Steps: S2 of", "- **Steps:** S3 of"), "S3 of docs/plan"),
                           (BRIEF.replace("Steps: S2 of", "Steps:\n\n- S3 of"), "S3 of docs/plan"),
                           ("Task: finish the desk S1 (docs/plan-2026-12-01.md): all\nDone means: it runs\n", "finish the desk S1"),
                           ("Task: finish the desk S2 from docs/plan-2026-12-01.md: all\nDone means: it runs\n", "finish the desk S2"),
                           (BRIEF.replace("Build S2 of %s" % DOC, "Build S2 of %s and S3 of docs/b.md" % DOC), "S3 of docs/b.md"),
                           (BRIEF.replace("Build S2 of", "Build S1 to S4 of"), "do not read: S3"),
                           (BRIEF.replace("Build S2 of", "Build S1–3 of"), "do not read: S3"),
                           ("Done means:\n- one\n- Why: its cause is named\n- two\n", "next line: - Why: its cause"),
                           ("- **Done means:**\n  - one\n  - Why: its cause is named\n- **Not this:** x\n", "next line: - Why: its cause"),
                           ("Done means: all of these hold:\n- Why: its cause is named\n- two\n", "next line: - Why: its cause"),
                           ("- **Done means:** one.\n- **Budget:** 3h\n", "next line: - **Budget:** 3h"),
                           ("Done means:\n\nThe list is sorted.\n\n## Fix round\nDone means: b holds\n", "no criterion on it"),
                           ("Done means: the list is sorted.\nTests: a case for each road.\n", "next line: Tests: a case"),
                           ("## Done means\n\n- it runs\nCheck: it is green\n", "next line: Check: it is green"),
                           ("Done means:\n- it runs\n```\nmake\n```\nNot this: x\n", "at the margin after the list"),
                           ("Done means: all of:\n```\nmake\n```\n\n- one\n- two\n", "past a pasted block: - one"),
                           # a flat list: nothing says which of the bullets beside its label are its own
                           *(("- **Done means:**\n- one\n" + x, "no deeper than its own label: - one") for x in (
                               "- two\n- **Not this:**\n  - a flag\n  - a rewrite\n", "- Check: it is green\n- **Not this:** x\n", "- Why: its cause\n- two\n")),
                           ("## Task\n\nBuild S2 of the plan, %s.\n\n## Done means\n\n- one\n" % DOC, "do not read: Build S2 of the plan"),
                           # with no clear Steps line, a step in any form but `S2 of <doc>`, a mention too
                           *(("Task: %s\nDone means: it runs\n" % x.replace("DOC", DOC), "do not read: Task:") for x in (
                               "Build S1 to 3 of DOC", "Build S1 thru S3 of DOC", "Build S1, 2 of DOC", "Build S1; 2 of DOC", "Build s1-s3 of DOC", "Build steps 1/2 of DOC", "Complete s2 of DOC",
                               "Build S2 of DOC, S3", "Build S2 of DOC\nand S3 too", "Build S2 of DOC; S3 of docs/b.md", "sort it (DOC S2)", "sort it (DOC) S2", "sort it as S2 of the plan at DOC",
                               "revise DOC before S5 lands", "wait on the queue (`DOC`, S1-S3 at least)", "build step S3 of the shop's design", "Build S2 of DOC (read S1 first)")),
                           *((BRIEF.replace("Steps: S2", x), y) for x, y in (("Step: S3", "Step: S3 of"), ("Steps: S1, 3", "Steps: S1, 3 of"), ("Steps: all", "Steps: all of"), ("Steps: s1", "Steps: s1 of"),
                                                                             ("## Steps\n\nS1", "do not read: S1 of"), ("Steps:\n\n- S2\n- S3", "Steps: - S2"))),
                           ("Task: the next step.\nShip: %s S2\nDone means: it runs\n" % DOC, "do not read: Ship:"),
                           # a clear Steps line, and a step keel took from the Task line's prose
                           (BRIEF.replace("Build S2 of", "fix the S1 findings for S2 of"), "do not read: S1"),
                           *(("Task: %s\nDone means: it runs\n" % (x % DOC), "do not read: Task:") for x in (
                               "Build S2 of the plan (%s)", "Implement S2 for %s", "Build step 2 of %s", "S2 — the sort (%s)", "%s — build S2", "%s, step S2: the sort")),
                           (BRIEF.replace("Build S2 of %s." % DOC, "Build S2 of %s and S3." % DOC), "do not read: S3"),
                           (BRIEF.replace("Build S2 of %s." % DOC, "Build S2 of %s, then S1." % DOC), "do not read: S1"),
                           ("Task: docs/plan-2026-12-01.md S1: all\nDone means: it runs\n", "docs/plan-2026-12-01.md S1")):
            held, said = r.criteria(brief, self.wt, "main")
            self.assertEqual(held, {})
            self.assertIn(why, said)
        for said in ("Steps: S2 of %s (after S1)", "Steps: S2 of %s; not S1", "Steps: S2 of %s (after S1 of docs/b.md)",
                     "Steps: S2 of %s, as docs/b.md asks"):   # S1 is named and not built
            held, why = r.criteria(BRIEF.replace("Steps: S2 of %s" % DOC, said % DOC), self.wt, "main")
            self.assertEqual((why, len(held)), ("", 7))
        for task in ("Build S2 of %s: S1's list, S3" % DOC, "the desk (S1 landed)", "After S1, S3 and S4 land, build S2 of %s" % DOC,
                     "Build S2 of %s; not S3 of %s" % (DOC, DOC)):   # the clear Steps line says what is built
            self.assertEqual(len(r.criteria(BRIEF.replace("Build S2 of %s" % DOC, task), self.wt, "main")[0]), 7)
        for more in ("## Task\nAfter: S1 and S3 of %s land" % DOC, "- **Task:** Build S2 of %s\n- **After:** S1 of %s" % (DOC, DOC), "Ship: %s S1 (queued)" % DOC):
            self.assertEqual(len(r.criteria(more + "\n" + BRIEF.split("\n", 2)[2], self.wt, "main")[0]), 7)
        for said in ("tidy docs/s2-notes.md and its name-s4 branch", "the desk\nSteps: none (a follow-up of %s)" % DOC):   # no step
            self.assertEqual(r.criteria("Task: %s\nDone means: it runs\n" % said, self.wt, "main"), ({"C1": "it runs"}, ""))
        after = BRIEF.replace("Build S2 of %s" % DOC, "Build S2 of %s after S3 of docs/b.md lands" % DOC)
        self.assertEqual(r.criteria(after, self.wt, "main")[1], "")
        self.commit(PLAN.replace("meets: R1", "scope: the list alone · meets: R1"))
        self.assertIn("S2 — second. · Keep the old flag · scope: the list alone", r.criteria(BRIEF, self.wt, "HEAD")[0].values())
        self.assertIn("do not read", r.criteria(BRIEF, self.wt, "no-such-base")[1])
        self.commit(PLAN.replace("  - Refuse an", "  - Print:\n    ```\n    a\n    ```\n  - Refuse an"))
        self.assertIn("S2's entry holds a fenced block", r.criteria(BRIEF, self.wt, "HEAD")[1])
        self.commit(PLAN.replace("status: not started\n  - Sort", "status: not started — keep the sort stable\n  - Sort"))
        self.assertIn("S2 — second. · Keep the old flag · keep the sort stable", r.criteria(BRIEF, self.wt, "HEAD")[0].values())
        self.commit(PLAN.replace("status: not started\n  - Sort", "status: not started. Keep the sort stable\n  - Sort"))
        self.assertIn("Keep the sort stable", " ".join(r.criteria(BRIEF, self.wt, "HEAD")[0].values()))

    def test_a_whole_ruling_reads_and_every_other_reply_is_a_patch(self):
        for verdict in ("REDESIGN_IN_PLACE", "SPLIT_AND_REDO"):
            got = r.ruling(reply(verdict), HELD)
            self.assertEqual((got["verdict"], got["valid"], got["reason"]), (verdict, True, NOTE["ROOT_CAUSE"]))
            self.assertIn("KEEP_FROM_PILOT: the export and its tests", got["note"])
        only = told(r.RULING, r.RULED, {"VERDICT": "PATCH", "ROOT_CAUSE": "one missing sort"})
        self.assertEqual(r.ruling(only, HELD), {"verdict": "PATCH", "valid": True, "reason": "one missing sort", "note": ""})
        self.assertTrue(r.ruling(only.replace("PATCH", "PATCH — one missing sort"), HELD)["valid"])
        # a PATCH alone with the block's two lines left out is the judge's own word, as two of Codex's were (2026-12-28)
        bare = "VERDICT: PATCH\nROOT_CAUSE: one missing sort"
        for text in (bare, "\n" + bare + "\n", "**VERDICT:** PATCH\n**ROOT_CAUSE:** one missing sort"):
            self.assertEqual(r.ruling(text, HELD), r.ruling(only, HELD), text)
        for text in ("VERDICT: PATCH", "VERDICT: PATCH\nROOT_CAUSE:", "VERDICT: PATCH or REDESIGN_IN_PLACE\nROOT_CAUSE: one missing sort",
                     "I think so.\n" + bare, bare + "\nVERDICT: SPLIT_AND_REDO", bare + "\nINCOMPLETE: the diff did not open",
                     bare + "\n\nincomplete — the diff did not open", "**VERDICT:** PATCH\n**ROOT_CAUSE:** one", "**VERDICT:** PATCH\n**ROOT_CAUSE:** *",
                     r.RULING + "\n" + bare, bare + "\n" + r.RULED, reply().replace(r.RULING, "").replace(r.RULED, "").strip()):
            got = r.ruling(text, HELD)
            self.assertEqual((got["verdict"], got["valid"]), ("PATCH", False), text)
        files = reply(THROW_AWAY="`shop/retry.py`", KEEP_FROM_PILOT="tests/test_shop.py, export.py")
        self.assertEqual(r.ruling(files, HELD)["verdict"], "REDESIGN_IN_PLACE")
        for said in ("the current approach", "the code of the current approach", "the complicated current code"):
            self.assertTrue(r.ruling(reply(THROW_AWAY=said), HELD)["valid"], said)
        for said in ("it is in the current code", "the code here is as is"):
            self.assertTrue(r.ruling(reply(DONE_MEANS_CHECK="C1: kept — %s\nC2: kept — %s" % (said, said)), HELD)["valid"], said)
        self.assertTrue(r.ruling(reply(DONE_MEANS_CHECK=NOTE["DONE_MEANS_CHECK"].replace("C1:", "**C1:**")), HELD)["valid"])
        for said in ("REDESIGN_IN_PLACE — a patch leaves the same defect", "REDESIGN_IN_PLACE — PATCHING leaks", "SPLIT_AND_REDO — the export stands"):
            self.assertEqual(r.ruling(reply(said), HELD)["verdict"], said.split()[0])
        # a second verdict named anywhere, whatever it is named for
        for text in [reply("REDESIGN_IN_PLACE — " + x) for x in ("I would take PATCH here", "rather than PATCH, which leaks", "simpler than PATCH")] + [
                reply("SPLIT_AND_REDO — not REDESIGN_IN_PLACE"), reply(NEW_APPROACH="one sorted list, though I would take PATCH here"),
                reply() + "\nOn reflection I would take PATCH here."]:
            got = r.ruling(text, HELD)
            self.assertEqual((got["verdict"], got["valid"]), ("PATCH", False), text)
        wrapped = reply(NEW_APPROACH="one sorted list; the old check is\nincomplete, so it goes")
        self.assertEqual(r.ruling(wrapped, HELD)["verdict"], "REDESIGN_IN_PLACE")
        for said, want in (("each caller of PATCH /orders sorts", True), ("the `PATCH` handler sorts", True), ("every HTTP PATCH sorts twice", True),
                           ("PATCH requests sort twice; still, PATCH is enough", False), ("it sorts. PATCH, then", False), ("PATCH / REDESIGN", False)):
            self.assertEqual(r.ruling(reply(ROOT_CAUSE=said + " (F1, F3)"), HELD)["verdict"] != "PATCH", want, said)
        split = reply("SPLIT_AND_REDO", DONE_MEANS_CHECK="C1: kept — the maker sorts it\nC2: kept — left to the new step: it is apart")
        self.assertEqual(r.ruling(split, HELD)["verdict"], "SPLIT_AND_REDO")
        check = NOTE["DONE_MEANS_CHECK"]
        self.assertTrue(r.ruling(reply("REDESIGN_IN_PLACE—the cause is shared", DONE_MEANS_CHECK=check.replace(" — ", "—")), HELD)["valid"])
        cases = [("", "no single block"), (None, "no single block"), (reply().replace(r.RULED, ""), "no single block"),
                 (reply() + reply("PATCH"), "no single block"), (reply("PATCH or REDESIGN_IN_PLACE"), "no verdict"),
                 (reply("REDESIGN"), "no verdict"), (reply("REDESIGN_IN_PLACE - no, PATCH"), "no verdict"),
                 (reply("REDESIGN_IN_PLACE — or SPLIT_AND_REDO"), "no verdict"),
                 (reply(NEW_APPROACH="one sorted list here\nINCOMPLETE: the diff did not open"), "incomplete"), (reply() + "\nINCOMPLETE: the diff did not open", "incomplete"),
                 (reply("REDESIGN_IN_PLACE — PATCH"), "no verdict"), (reply("REDESIGN_IN_PLACE — actually PATCH"), "no verdict"),
                 (reply("REDESIGN_IN_PLACE — but PATCH is safer"), "no verdict"), (reply("REDESIGN_IN_PLACE — on reflection, PATCH"), "no verdict"), (reply(ROOT_CAUSE="INCOMPLETE: the diff did not open for F1"), "incomplete"),
                 (only.replace("one missing", "INCOMPLETE: no"), "incomplete"), (reply(ROOT_CAUSE="the approach is too complicated"), "ROOT_CAUSE"),
                 (reply(WIDENS="a new flag"), "widens"), (reply(WIDENS=None), "widens"), (reply(WIDENS="none, bar a flag"), "widens")]
        cases += [(reply(NEW_APPROACH="one sorted list here\n%s the diff did not open" % x), "incomplete") for x in (
            "Coverage: INCOMPLETE —", "1. INCOMPLETE:", "+ INCOMPLETE:", "⚠️ INCOMPLETE:", "Incomplete:", "incomplete:", "- incomplete —")]
        cases += [(reply("REDESIGN_IN_PLACE — %s, PATCH" % x), "no verdict") for x in ("wait", "on second thought")]
        cases += [(reply("REDESIGN_IN_PLACE — " + x), "no verdict") for x in ("hmm. PATCH", "I recommend PATCH", "if the owner agrees, else PATCH")]
        unread = reply(ROOT_CAUSE="INCOMPLETE: the diff did not open").replace(r.RULING, "```\n" + r.RULING).replace(r.RULED, r.RULED + "\n```")
        cases += [(unread.replace("VERDICT: ", x), "incomplete") for x in ("VERDICT:\n", "## VERDICT\n")]
        cases += [(split.replace("SPLIT_AND_REDO", "REDESIGN_IN_PLACE"), "no criterion"), (split.replace("step: it is apart", "step"), "no criterion")]
        cases += [(reply(**{name: x}), name) for name in r.NOTE for x in (None, "", "none", "n/a", "F1, F2, F3")]
        cases += [(reply(DONE_MEANS_CHECK=x), why) for x, why in (
            (check.splitlines()[0], "C2"), (check + "\nC3: kept — a wider contract too", "C3"),
            (check + "\n" + check.splitlines()[0], "C1"), (check.replace("C2: kept", "C2: relaxed"), "no criterion"),
            (check.replace("C2: kept —", "C2: kept, except"), "no criterion"),
            (check.replace("the same check line runs", "yes"), "no criterion"), (check + "\nAll is well then.", "no criterion"))]
        for text, why in cases:
            with self.subTest(why=why, text=text):
                got = r.ruling(text, HELD)
                self.assertEqual((got["verdict"], got["valid"], got["note"]), ("PATCH", False, ""))
                self.assertIn(why, got["reason"])
        self.assertEqual(r.ruling(reply(), {})["verdict"], "PATCH")

    def test_a_redesign_over_a_severity_1_names_a_case_for_each(self):
        owed, two = r.severe(REPORT), "- **F2**: `test_x_two` — a mixed list\nF9: Cases.test_nine() — an empty list comes back empty"
        self.assertEqual((owed, r.severe(block(1))), (["F2"], []))
        got = r.ruling(reply(S1_CASES="F2: `test_two` — a mixed list comes out sorted"), HELD, owed)
        self.assertEqual((got["valid"], got["cases"]), (True, {"F2": "test_two"}))
        self.assertIn("S1_CASES: F2: `test_two`", got["note"])
        self.assertEqual(r.ruling(reply(S1_CASES=two), HELD, ["F2", "F9"])["cases"], {"F2": "test_x_two", "F9": "test_nine"})
        for name in ("`tests/test_shop.py::test_two`", "`tests/test_shop.py::Cases::test_two`", "`tests/test_shop.py`: `test_two`", "tests/test_shop.py::test_two",
                     "`test_two[mixed]`", "`def test_two(self)`", "`test_two(self)`", "`test_two()`", "test_two in tests/test_shop.py", "test_two"):
            self.assertEqual(r.ruling(reply(S1_CASES="F2: %s — a mixed list comes out sorted" % name), HELD, owed).get("cases"), {"F2": "test_two"}, name)
        for name in ("refuses when open_s1 is set", "`refuses when open_s1 is set`", "open_s1 set by hand is refused", "a red/green check", "None is refused",
                     '`TEST_CASE("sorts a mixed list")`', "`TEST(ShopTest, SortsMixed)`", "nothing is lost on a crash"):   # a label, a macro: whole
            self.assertEqual(r.ruling(reply(S1_CASES="F2: %s — a mixed list comes out sorted" % name), HELD, owed).get("cases"), {"F2": name.strip("`")}, name)
        for line in ("F2: `test_two`—raises ValueError", "- **F2**: `test_two` - `x=1` gives 2"):   # a tight dash, few words
            self.assertEqual(r.ruling(reply(S1_CASES=line), HELD, owed).get("cases"), {"F2": "test_two"}, line)
        self.assertEqual(r.ruling(reply(S1_CASES="F2: `sorts a list - twice` - a mixed list comes out sorted"), HELD, owed).get("cases"), {"F2": "sorts a list - twice"})
        for said in ("same as F2", "`same as F2`", "(see F2)", "the same case as F2's"):   # two reports of one defect, in either order
            for lines in (("F2: `test_two`", "F9: " + said), ("F9: " + said, "F2: `test_two`")):
                got = r.ruling(reply(S1_CASES="\n".join("%s — a mixed list comes out sorted" % x for x in lines)), HELD, ["F2", "F9"])
                self.assertEqual(got.get("cases"), {"F2": "test_two", "F9": "test_two"}, lines)
        self.assertNotIn("cases", r.ruling(reply(), HELD), "none is asked where no finding is that severe")
        for said, why in ((None, "misses or adds F2"), ("none", "names no case in"), (two, "misses or adds F9"), ("F2: `ab` — a mixed list is sorted", "names no case"), *(("F2: %s — the new approach has no such path" % x, "names no case") for x in (
                              "`tests/test_shop.py`", "tests/test_shop.py", "none", "`none`", "none needed", "N/A", "nothing", "no case", "no test is needed", "not needed", "not applicable", "no separate case", "(none)",
                              "same as F2", "same as F7")),
                          ("F1: `test_one` — a mixed list is sorted", "misses or adds F1, F2"), ("F2: `test_two` — is sorted at last\nF2: `test_two` — is sorted at last", "names no case")):
            with self.subTest(said):
                got = r.ruling(reply(S1_CASES=said), HELD, owed)
                self.assertEqual((got["verdict"], got["valid"], why in got["reason"]), ("PATCH", False, True), got["reason"])
        split = reply("SPLIT_AND_REDO")
        self.assertEqual(r.ruling(split, HELD, owed)["verdict"], "SPLIT_AND_REDO", "the judge's word, which `approach` refuses")

    def test_the_note_holds_fifty_lines_and_no_more(self):
        size = sum(len(x.splitlines()) for x in NOTE.values())   # the reply's own lines from ROOT_CAUSE to END_RULING
        for more, verdict in ((r.NOTE_LINES - size, "REDESIGN_IN_PLACE"), (r.NOTE_LINES - size + 1, "PATCH")):
            text = reply(NEW_APPROACH=NOTE["NEW_APPROACH"] + "\n\nand one more line" * more)
            self.assertEqual(r.ruling(text, HELD)["verdict"], verdict)

    def test_the_judge_is_one_fresh_read_only_turn_of_its_own_role(self):
        row = v.resolve_role(r.ROLE, "codex", inspect_only=True)
        support, code = r.budget(r.sizes(self.wt, "main", self.head))   # the numbers a rebuild is held to
        sent, said = [], reply(S1_CASES="F2: `test_two` — a mixed list comes out sorted")

        def turn(cli, wt, prompt, **kw):
            sent.append((cli, prompt, kw))
            return {"last_answer": said, "effort": kw["effort"], "cost": {"openai": {"input_tokens": 1}}}

        ready = patch.object(r.vendorreview, "ready", return_value=None)
        with patch.object(v, "resolve_role", return_value=row) as resolve, patch.object(v, "fence") as fence, ready as told_ready, \
                patch.object(v, "vendor_home", side_effect=lambda *a: contextlib.nullcontext("home")), patch.object(v, "turn", side_effect=turn):
            args = (self.wt, "codex", "main", self.head, REPORT)
            for proposed, words in ((PROPOSED, "ASSUMPTION: every caller sorts"), (None, "No proposal:")):
                got = r.judge(*args, HELD, BRIEF, proposed)
                self.assertEqual((got["verdict"], got["role"]["site"], got["cost"]), ("REDESIGN_IN_PLACE", r.ROLE, {"openai": {"input_tokens": 1}}))
                cli, prompt, kw = sent.pop()
                self.assertEqual((cli, kw["review"], kw["conversation"]), ("codex", True, None))
                self.assertNotIn("claim 5", prompt, "what the verifier refuted is no evidence")
                for part in (words, "\nF2: `<case>` — the input it runs and what must hold\n", block(1).strip(), block(4, "").strip(), BRIEF.strip(), "- C2: the check is green", "git diff main...%s" % self.head,
                             "Do not perform\nthe redesign", "judge it as a stranger would", "more than %d lines to\ntest files" % support, "more than %d to every" % code):
                    self.assertIn(part, prompt)
            resolve.assert_called_with(r.ROLE, "codex", self.wt)
            self.assertEqual(fence.call_args.args[3], said, "the reply is fenced before it is read")
            self.assertEqual(r.judge(*args, {}, BRIEF)["verdict"], "PATCH")
            resolve.return_value = dict(row, provider="claude")
            with self.assertRaisesRegex(v.Held, "claude has no road"):
                r.judge(self.wt, "claude", *args[2:], HELD, BRIEF)
            resolve.return_value = row
            told_ready.return_value = "held: vendor fence: a wall"
            with self.assertRaises(v.Held):
                r.judge(*args, HELD, BRIEF)
            self.assertEqual(sent, [], "no turn without criteria, nor past a refused pre-flight")


RULED = r.ruling(reply(), HELD)
CASE = "def test_the_export_is_sorted(): pass\n"
SAID = "Rebuilt.\nREGRESSION: `tests/test_shop.py` — `test_the_export_is_sorted`"


class VendorRebuildTests(unittest.TestCase):
    """The build is a linked worktree, as dispatch makes one: eight production lines and one test over main."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.main = Path(tmp.name).resolve() / "shop"
        self.wt = self.main / ".claude" / "worktrees" / "two"
        self.main.mkdir()
        for args in (("init", "-q", "-b", "main"), ("config", "user.useConfigOnly", "true"),
                     ("config", "user.name", "vendor"), ("config", "user.email", "vendor")):
            v.git(self.main, *args)
        self.put(self.main, **{".gitignore": ".claude/\n", "shop.py": "a = 1\n"})
        self.commit(self.main)
        v.git(self.main, "worktree", "add", "-q", "-b", MINE, str(self.wt))
        self.put(self.wt, **{"shop.py": "a = 1\n" + "b = 2\n" * 8, "tests/test_shop.py": "def test_a(): pass\n"})
        self.commit(self.wt)
        self.head, self.turns, self.checks = v.git(self.wt, "rev-parse", "HEAD"), [], []

    def put(self, at, **files):
        for name, text in files.items():
            (at / name).parent.mkdir(parents=True, exist_ok=True)
            (at / name).write_bytes(text if isinstance(text, bytes) else text.encode())

    def commit(self, at):
        v.git(at, "add", "-A")
        v.git(at, "commit", "-qm", "work")

    def rebuilt(self, at):
        self.put(at, **{"shop.py": "a = 1\n" + "c = 3\n" * 5, "tests/test_shop.py": "def test_a(): pass\n" + CASE})

    def run_it(self, act=None, said=SAID, check=None, ruled=RULED, running=(), ready=None, builder="codex", gate=None, **more):
        """rebuild() with a turn that does ACT in its folder and answers SAID; CHECK stands in for the caller's."""
        def turn(cli, at, prompt, **kw):
            self.turns.append((cli, at, prompt, kw, sorted(k for k in os.environ if k.startswith("BUILD_RESULT"))))
            (act or self.rebuilt)(at)
            return {"last_answer": said(at) if callable(said) else said, "effort": "high", "cost": {"openai": {"input_tokens": 1}}, "running": list(running)}

        def checked(at, tip):
            self.checks.append((at, tip))
            return check(at, tip) if check else (True, "")

        row = v.resolve_role(r.REBUILD, "codex", inspect_only=True)
        with patch.object(v, "resolve_role", return_value=row), patch.object(v, "fence"), patch.object(v, "preflight", return_value=ready), \
                patch.object(v, "limits_gate", side_effect=lambda cli, at: gate and gate(cli, at)), \
                patch.object(v, "vendor_home", side_effect=lambda *a: contextlib.nullcontext("home")), patch.object(v, "turn", side_effect=turn), \
                patch.dict(os.environ, {"BUILD_RESULT": "x", "BUILD_RESULT_TOOL": "y"}):
            got = r.rebuild(self.wt, builder, "main", self.head, MINE, ruled, REPORT, HELD, BRIEF, checked, **more)
            self.assertEqual(os.environ["BUILD_RESULT"], "x")
        return got

    def nothing_left(self):
        """The saved head, no copy and no ref of the candidate's."""
        self.assertEqual(r._off(self.wt, self.head, MINE), "")
        self.assertEqual([x.name for x in self.wt.parent.iterdir()], ["two"])
        self.assertEqual(v.git(self.wt, "for-each-ref", "--format=%(refname)"), "refs/heads/%s\nrefs/heads/main" % MINE)

    def test_the_maker_is_told_what_failed_in_a_red_check(self):
        self.run_it()
        self.run_it(failed="lint rc=1")
        self.run_it(failed="x" * v.MESSAGE_CAP)   # the log gives way to the cap, the colour never
        green, red, cut = (t[2] for t in self.turns)
        says = "The check of the reviewed change is red"
        self.assertEqual([says in x for x in (green, red, cut)], [False, True, True])
        self.assertEqual(("lint rc=1" in red, "x" * 99 in cut), (True, False))

    def gated(self, script):
        """main holds a quality gate of SCRIPT, and the build stands on it."""
        self.put(self.main, **{r.check_quality.SCRIPT: script})
        self.commit(self.main)
        v.git(self.wt, "merge", "-q", "--no-edit", "main")
        self.head = v.git(self.wt, "rev-parse", "HEAD")

    def test_a_quality_finding_gets_one_turn_to_put_it_right(self):
        # as the real gate: it reads the commit alone, so a file left uncommitted passes, and it needs the base it is given
        self.gated("import subprocess, sys\n"
                   "def git(*a):\n    return subprocess.run(('git',) + a, stdout=subprocess.PIPE, check=True).stdout\n"
                   "git('merge-base', sys.argv[3], 'HEAD')\n"
                   "bad = b'load()\\n' in git('show', 'HEAD:shop.py')\n"
                   "print('WARN nothing of note\\nFAIL path-load rose by 1: shop.py\\nquality: FAIL \u2014 1 finding(s)' if bad else 'quality: PASS')\n"
                   "sys.exit(bad)\n")
        plain = {"tests/test_shop.py": "def test_a(): pass\n" + CASE}
        for fixed, text in ((True, "a = 1\nload()  # cq: path-load a true reason\n"), (False, "a = 1\nload()\nmore = 1\n")):
            with self.subTest(fixed=fixed):
                self.turns, self.checks, acts = [], [], [dict(plain, **{"shop.py": "a = 1\nload()\n"}), {"shop.py": text}]

                def act(at, acts=acts):
                    self.assertEqual(v.git(at, "symbolic-ref", "--short", "HEAD"), MINE)
                    self.assertEqual((at / "tests" / "test_shop.py").read_text().count(CASE), len(self.turns) - 1)   # the work is there
                    self.put(at, **acts.pop(0))
                    self.put(at, **{".git/HEAD": "broken\n"})
                with contextlib.redirect_stderr(io.StringIO()):
                    got = self.run_it(act=act, said=lambda at: SAID.replace("`tests/", "`%s/tests/" % at) if len(self.turns) == 1 else "Marked.")
                self.assertEqual((got["why"], len(self.turns), len(self.checks)), ("", 2, 1))   # never a third: the check judges the rest
                self.assertEqual(v.git(self.wt, "show", got["tip"] + ":shop.py"), text.strip())
                self.assertNotEqual(self.turns[0][1], self.turns[1][1])   # the first one's git dir was that turn's to write
                self.assertIn("is done, its regression case included", self.turns[1][2])   # the role's own words ask for it
                self.assertIn("Your folder\n%s holds" % self.turns[1][1], self.turns[1][2])
                self.assertIn("FAIL path-load rose by 1: shop.py\nquality: FAIL", self.turns[1][2])
                self.assertNotIn("WARN", self.turns[1][2])
                self.assertEqual(got["cost"], {"openai": {"input_tokens": 2}})
                self.nothing_left()

    def test_a_repair_that_outgrows_the_budget_is_dropped(self):
        self.gated("import sys\nprint('FAIL x\\nquality: FAIL \u2014 1 finding(s)')\nsys.exit(1)\n")
        acts = [self.rebuilt, lambda at: self.put(at, **{"shop.py": "c = 3\n" * 99})]
        with contextlib.redirect_stderr(io.StringIO()):
            got = self.run_it(act=lambda at: acts.pop(0)(at))
        self.assertIn("production additions grow", got["why"])
        self.assertEqual((got["tip"], self.checks), (None, []))

    def test_a_quality_gate_with_no_finding_asks_for_no_turn(self):
        for script in ("print('quality: PASS')\n", "raise SystemExit('a crash exits 1 as well')\n", "import sys\nsys.exit(2)\n"):
            with self.subTest(script=script):
                self.gated(script)
                self.turns = []
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(self.run_it()["why"], "")
                self.assertEqual(len(self.turns), 1)
        with patch.object(r.check_quality, "BOUND", 0.2), contextlib.redirect_stderr(io.StringIO()) as said:
            self.gated("import time\ntime.sleep(30)\n")
            self.assertEqual(self.run_it()["why"], "")
        self.assertIn("gave no answer: TimeoutExpired", said.getvalue())

    def test_a_gate_that_cannot_be_asked_drops_nothing(self):
        real = r.copied
        for ex, held in ((v.Refused("git fetch failed"), False), (v.Held("a wall"), True), (v.Refused("launcher stopped by signal 15"), True)):
            with self.subTest(ex=str(ex)):
                copies = [real, ex, real]   # the maker's, the gate's, the check's

                def copied(*a, copies=copies):
                    it = copies.pop(0)
                    if isinstance(it, Exception):
                        raise it
                    return it(*a)
                self.checks = []
                with patch.object(r, "copied", side_effect=copied), contextlib.redirect_stderr(io.StringIO()) as said:
                    if held:
                        self.assertRaises(v.Refused, self.run_it)
                    else:
                        self.assertEqual((self.run_it()["why"], len(self.checks)), ("", 1))
                        self.assertIn("gave no answer: Refused", said.getvalue())
                self.nothing_left()

    def test_the_gate_runs_as_a_branchs_own_command(self):
        self.gated("import os, sys\nsys.exit(print('FAIL ' + os.environ.get('GATED', 'no') + '\\nquality: FAIL \u2014 1 finding(s)') or 1)\n")
        with patch.object(r.common, "gated_env", return_value=dict(os.environ, GATED="yes"), create=True), contextlib.redirect_stderr(io.StringIO()):
            self.run_it(act=lambda at: self.rebuilt(at))
        self.assertIn("FAIL yes", self.turns[1][2])

    def test_a_replacement_is_made_apart_and_measured_on_the_same_base(self):
        def act(at):
            self.assertEqual((v.git(at, "remote"), v.git(at, "rev-parse", "HEAD", "origin/main")),
                             ("", "%s\n%s" % (self.head, v.git(self.main, "rev-parse", "main"))))
            self.assertEqual(v.git(at, "rev-parse", "--path-format=absolute", "--git-common-dir"), str(at / ".git"))
            self.assertEqual((at / ".git" / "brief.md").read_text(), BRIEF)
            seen = {x.parent.name for x in self.wt.parent.glob("*/shop.py")}
            self.assertEqual(seen, {"two"}, "keel's globs, one folder deep, never list the copy's docs for the build's")
            self.rebuilt(at)
            (at / ".git" / "config").write_text("[broken")   # the copy's git dir is the turn's: nothing of it is read

        def check(at, tip):
            self.assertEqual(r._off(at, tip, MINE), "", "the check meets the replacement alone, in a clean copy")
            self.assertIn("c = 3", (at / "shop.py").read_text())
            return True, ""

        got = self.run_it(act, check=check, gate=lambda cli, at: (cli, at))
        self.assertEqual((got["stands"], got["why"], got["role"]["site"], got["cost"]), (True, "", r.REBUILD, {"openai": {"input_tokens": 1}}))
        self.assertEqual(got["pilot"], {"code": 8, "support": 1, "added": 9, "deleted": 0, "binary": [],
                                        "paths": {"shop.py": [8, 0], "tests/test_shop.py": [1, 0]}})
        self.assertEqual(got["candidate"], {"code": 5, "support": 2, "added": 7, "deleted": 0, "binary": [],
                                            "paths": {"shop.py": [5, 0], "tests/test_shop.py": [2, 0]}})
        self.assertEqual(v.git(self.wt, "rev-parse", got["tip"] + "^"), self.head)
        self.nothing_left()
        cli, at, prompt, kw, bound = self.turns[0]
        self.assertEqual((cli, at.parent.parent, kw["conversation"], kw.get("review"), bound), ("codex", self.wt.parent, None, None, []))
        self.assertEqual(kw["_identity"], ("codex", self.wt), "the login of the build's own path, as its home is")
        self.assertEqual((at.name, r.v.common.repo_key(at)), ("two", r.v.common.repo_key(self.main)))
        for part in ("adds\nA test file is one", "CHANGELOG.md: at most 3\n", "a README too: at most 8, what", "`test_*` or `*_test.py`, ", RULED["note"], "- C2: the check is green", REPORT.strip(),
                     BRIEF.strip(), "git diff %s %s" % (v.git(self.main, "rev-parse", "main"), self.head)):
            self.assertIn(part, prompt)

    def test_the_budget_holds_to_the_line(self):
        def size(code, support):
            return {"code": code, "support": support}
        for pilot, new, why in ((size(100, 9), size(100, 34), ""), (size(100, 9), size(100, 35), "from 9 to 35, over the 25"),
                                (size(100, 9), size(101, 0), "production additions grow from 100 to 101"),
                                (size(400, 0), size(0, 100), ""), (size(4000, 0), size(0, 100), ""), (size(4000, 0), size(0, 101), "the 100 allowed"),
                                (size(7, 0), size(7, 1), ""), (size(7, 0), size(7, 2), "the 1 allowed"),
                                (size(0, 5), size(0, 5), ""), (size(0, 5), size(0, 6), "the 0 allowed"), (size(0, 5), size(1, 0), "from 0 to 1")):
            with self.subTest(pilot=pilot, new=new):
                (self.assertIn if why else self.assertEqual)(why, r.oversized(pilot, new))
        self.put(self.wt, **{"docs/a.md": "x\n" * 3, "TODO.md": "x\n", "a.png": b"\0\1", "shop.py": "b = 2\n"})
        self.commit(self.wt)
        got = r.sizes(self.wt, "main", "HEAD")
        self.assertEqual((got["code"], got["support"], got["deleted"], got["binary"], got["paths"]["a.png"]), (1, 5, 1, ["a.png"], [0, 0]))
        (self.wt / "a.png").unlink()
        self.commit(self.wt)
        self.assertEqual(r.sizes(self.wt, "HEAD~1", "HEAD")["binary"], [], "a binary that goes is none it adds")

    def test_the_empty_folders_a_vendors_sandbox_leaves_are_no_path_of_the_replacement(self):
        def act(at):   # what Codex on Linux can leave where it worked
            self.rebuilt(at)
            for dot in (".codex", ".gemini", ".agents", ".aws"):
                (at / dot).mkdir()
        got = self.run_it(act)
        self.assertEqual((got["stands"], got["why"]), (True, ""))
        self.assertEqual(v.git(self.wt, "diff", "--name-only", self.head, got["tip"]), "shop.py\ntests/test_shop.py")

    def test_only_an_absent_or_empty_folder_holds_nothing(self):
        # asked directly: a folder no one may read would stop the rebuild's own clean-up
        with tempfile.TemporaryDirectory() as tmp:
            at = Path(tmp)
            for name in ("empty", "full", "nested/in", "shut"):
                (at / name).mkdir(parents=True)
            for name in ("file", "full/a"):
                (at / name).write_text("")
            (at / "link").symlink_to("empty")
            (at / "dangling").symlink_to("nowhere")
            got = {x: r._holds(at / x) for x in ("absent", "empty", "file", "full", "nested", "link", "dangling")}
            self.assertEqual([x for x, held in got.items() if not held], ["absent", "empty"])
            with patch.object(r.os, "listdir", side_effect=PermissionError):   # root reads a mode-0 folder
                self.assertTrue(r._holds(at / "shut"))

    def test_a_replacement_that_fails_is_dropped_and_the_saved_head_stands(self):
        def files(**more):
            return lambda at: (self.rebuilt(at), self.put(at, **more))
        def nested(at):
            files(**{"helper/big.py": "x = 1\n" * 500})(at)
            for args in (("init", "-q"), ("add", "-A"), ("-c", "user.name=vendor", "-c", "user.email=vendor", "commit", "-qm", "x")):
                v.git(at / "helper", *args)

        def late(at):
            raise subprocess.TimeoutExpired(["codex", "x" * 5000], 9)
        cases = [(dict(act=nested), "a repository inside"), (dict(act=late), "it ran out of time"),
                 (dict(ready="no codex feature declared", builder="antigravity"), "vendor.rebuild: no codex feature"),
                 (dict(ruled=dict(RULED, valid=False)), "no valid"), (dict(ruled=r.ruling(reply("SPLIT_AND_REDO"), HELD)), "no valid"),
                 (dict(act=lambda at: None), "changed nothing"), (dict(running=["codex command still open: make"]), "left a command running"),
                 (dict(act=files(**{"shop.py": "c = 3\n" * 10})), "production additions grow from 8 to 10"),
                 (dict(act=files(**{"docs/a.md": "x\n" * 2})), "support additions grow from 1 to 4, over the 2"),
                 (dict(act=files(**{".codex/hooks.json": "{}"})), "the vendor fence closes"),
                 (dict(act=lambda at: (self.rebuilt(at), (at / ".codex").symlink_to("tests"))), "the vendor fence closes"),
                 (dict(said="Rebuilt."), "names no regression case"),
                 (dict(said=SAID.replace("test_the_export_is_sorted", "test_a")), "no new case"),   # the pilot's own case
                 (dict(act=files(**{"tests/test_shop.py": "x = 1  # and more\n"}), said="REGRESSION: tests/test_shop.py — `test_a` and `test_b`"), "no new case"),
                 (dict(act=files(**{"tests/test_shop.py": "def test_a():\n    pass\n"}), said="REGRESSION: tests/test_shop.py — test_a, over shop_list"), "no new case"),
                 (dict(act=files(**{"tests/test_shop.py": "", "tests/test_store.py": "def test_a(): pass\n"}),
                       said="REGRESSION: tests/test_store.py — test_a"), "no new case"),
                 (dict(said="REGRESSION: shop.py — c = 3"), "no new case in a test file"),
                 (dict(check=lambda at, tip: (False, "test_shop is red")), "its check did not pass: test_shop is red")]
        for kw, why in cases:
            with self.subTest(why=why):
                got = self.run_it(**kw)
                self.assertEqual((got["stands"], got["tip"]), (False, None))
                self.assertIn(why, got["why"])
                self.nothing_left()
        self.assertEqual(len(self.checks), 1, "nothing over the budget or without its case is checked")
        for said in ("- **REGRESSION:** tests/test_shop.py - test_the_export_is_sorted, which failed before",
                     "REGRESSION: /nowhere/x.py — test_x\nREGRESSION: tests/test_shop.py:2 — `test_shop.Cases.test_the_export_is_sorted()`",
                     "REGRESSION: [tests/test_shop.py](x/y) — `test_the_export_is_sorted`"):
            self.assertEqual(self.run_it(said=said)["why"], "")
        self.assertIn("no turn", self.run_it(act=lambda at: (_ for _ in ()).throw(v.Refused("no turn")))["why"])
        self.nothing_left()
        for stop in (v.LimitStop("spent"), v.Held("held: x"), v.Refused("launcher stopped by signal 15")):
            for where in ("act", "check"):
                log = io.StringIO()
                with self.assertRaises(type(stop)) as raised, contextlib.redirect_stderr(log):
                    self.run_it(**{where: lambda *_, ex=stop: (_ for _ in ()).throw(ex)})
                self.assertIs(raised.exception, stop)
                said = json.loads(log.getvalue().partition("vendorredesign: ")[2])
                self.assertEqual((said["stands"], said["why"], bool(said["candidate"])), (False, str(stop), where == "check"))
                self.assertEqual((bool(stop.tip), said["tip"]), (where == "check", stop.tip), "a check with no answer is asked again for it")
                self.nothing_left()
        for ready, kind in (("agy pre-flight: " + v.agybuild.PREFLIGHT_LIMIT + "x", v.LimitStop), ("held: a wall", v.Held), ("not signed in", v.HostNotReady)):
            with self.assertRaises(kind):
                self.run_it(ready=ready)
        v.git(self.main, "config", "uploadpack.allowFilter", "true")
        v.git(self.main, "clone", "-q", "--filter=blob:none", "file://%s" % self.main, str(self.main.parent / "part"))
        self.assertEqual((r.partial_clone(self.main.parent / "part"), r.partial_clone(self.wt)), (True, False))
        v.git(self.main, "config", "remote.origin.promisor", "true")
        turns = len(self.turns)
        self.assertEqual((self.run_it()["why"], len(self.turns)), ("a partial clone lacks what a copy of it needs", turns))
        v.git(self.main, "config", "--unset", "remote.origin.promisor")
        self.assertEqual(self.run_it(act=lambda at: (self.rebuilt(at), self.put(at, **{".claude/kept/x": "1"}), (at / ".claude/kept").chmod(0o555)))["why"], "")
        kept = [x for x in self.wt.parent.iterdir() if x.name != "two"]
        self.assertEqual(len(kept), 0 if os.geteuid() == 0 else 1, "what the turn made unwritable stays, and no chmod follows it")
        for x in kept:
            (x / "two/.claude/kept").chmod(0o755)
            shutil.rmtree(x)

    def test_every_file_the_turn_left_counts_or_it_is_dropped(self):
        self.put(self.main, **{"a.png": b"\0a", "b.png": b"\0b", "out/b": "1\n"})
        self.commit(self.main)
        v.git(self.main, "update-index", "--add", "--cacheinfo", "160000,%s,sub" % self.head)
        v.git(self.main, "commit", "-qm", "a submodule")
        v.git(self.wt, "rebase", "-q", "main")
        (self.wt / "a.png").unlink()
        self.put(self.wt, **{".gitignore": ".claude/\n*.png\n*.log\n", "b.png": b"\0c"})
        self.commit(self.wt)
        v.git(self.wt, "sparse-checkout", "set", "--no-cone", "/*", "!/out/")
        self.head = v.git(self.wt, "rev-parse", "HEAD")
        self.assertFalse((self.wt / "out").exists())

        def left(**files):
            return lambda at: (self.rebuilt(at), self.put(at, **files))
        got = self.run_it(left(**{"a.png": b"\0a", "out/b": "2\n", "out/c": "3\n", "x.log": "x\n"}))
        self.assertEqual((got["why"], got["candidate"]["binary"]), ("", ["b.png"]))   # b.png: the reviewed change's own
        self.assertEqual(v.git(self.wt, "ls-tree", "-r", "--name-only", got["tip"]).split("\n"),
                         [".gitignore", "a.png", "b.png", "out/b", "out/c", "shop.py", "sub", "tests/test_shop.py"])
        self.assertEqual(v.git(self.wt, "show", got["tip"] + ":out/b"), "2")
        self.assertIn("a binary it changes has no size to read: b.png", self.run_it(left(**{"b.png": b"\0" * 99}))["why"])

        # a base file the change stopped tracking and ignores: back as the base has it, or a build's output and no part of it
        got = self.run_it(left(**{"a.png": b"\0a" * 9}))
        self.assertEqual((got["why"], got["candidate"]["paths"].get("a.png")), ("", [0, 0]))   # gone, as in the change
        self.assertNotIn("a.png", v.git(self.wt, "ls-tree", "--name-only", got["tip"]).split("\n"))

        def linked(at):   # the folder moves and a link stands in its place: the base's paths reach files through it
            self.rebuilt(at)
            (at / "out").rename(at / "store")
            (at / "out").symlink_to("store")
        got = self.run_it(linked)
        self.assertEqual((got["why"], v.git(self.wt, "ls-tree", "-r", "--name-only", got["tip"], "out", "store").split("\n")), ("", ["out", "store/b"]))

        def submodule(at):
            v.git(at / "sub", "init", "-q")
            v.git(at / "sub", "config", "filter.x.clean", "touch %s" % (self.main.parent / "ran"))
            left(**{"sub/.gitattributes": "* filter=x\n", "sub/f": "x\n"})(at)
        self.assertIn("a repository inside", self.run_it(submodule)["why"])
        self.assertFalse((self.main.parent / "ran").exists())
        self.nothing_left()

    def test_a_submodule_the_change_dropped_and_a_file_put_back_as_asked(self):
        self.put(self.main, **{"gen/run": "#!/bin/sh\n"})
        (self.main / "gen/run").chmod(0o755)
        self.commit(self.main)
        v.git(self.main, "update-index", "--add", "--cacheinfo", "160000,%s,sub" % self.head)
        v.git(self.main, "commit", "-qm", "a submodule")
        base = v.git(self.main, "rev-parse", "HEAD")
        v.git(self.wt, "rebase", "-q", "main")
        v.git(self.wt, "rm", "-q", "--cached", "sub")
        shutil.rmtree(self.wt / "gen")
        self.put(self.wt, **{".gitignore": ".claude/\n*.o\ngen/\n"})
        self.commit(self.wt)
        self.head = v.git(self.wt, "rev-parse", "HEAD")

        def turn(at):   # the ask's own recipe keeps the mode, and with it the file
            self.rebuilt(at)
            self.assertIn("git archive <base> -- <path> | tar -x", r.REBUILD_ASK)   # it writes nothing under .git, which Codex keeps closed
            subprocess.run("git archive %s -- gen/run | tar -x" % base, shell=True, cwd=at, check=True)
        got = self.run_it(turn)
        self.assertEqual((got["why"], v.git(self.wt, "ls-tree", got["tip"], "gen/run", "sub").split()[:1]), ("", ["100755"]))
        self.assertEqual(v.git(self.wt, "ls-tree", "--name-only", got["tip"], "sub"), "")

        got = self.run_it(lambda at: (turn(at), (at / "gen").chmod(0)))   # an ignored folder no command can look into
        self.assertEqual((got["why"], v.git(self.wt, "ls-tree", "-r", "--name-only", got["tip"], "gen")), ("", "gen/run" if os.geteuid() == 0 else ""))
        for x in (x for x in self.wt.parent.iterdir() if x.name != "two"):
            (x / "two/gen").chmod(0o755)
            shutil.rmtree(x)

        self.put(self.wt, **{"sub/f.c": "int x;\n"})   # its folder holds plain files now, and a build's output beside them
        self.commit(self.wt)
        self.head = v.git(self.wt, "rev-parse", "HEAD")
        got = self.run_it(lambda at: (self.rebuilt(at), self.put(at, **{"sub/f.o": "o\n"})))
        self.assertEqual((got["why"], v.git(self.wt, "ls-tree", "-r", "--name-only", got["tip"], "sub")), ("", "sub/f.c"))

    def test_a_branch_that_moved_takes_no_replacement(self):
        def move(*_):
            self.put(self.wt, **{"other.py": "x = 1\n"})
            self.commit(self.wt)
            return True, ""
        got = self.run_it(check=move)
        self.assertEqual((got["stands"], got["tip"], got["why"]), (False, None, "the branch is not at the reviewed head"))
        self.assertEqual(len(self.turns), 1)
        self.run_it()
        self.assertEqual(len(self.turns), 1, "no turn from a head that is not the reviewed one")
        self.head = v.git(self.wt, "rev-parse", "HEAD")
        self.put(self.wt, **{"new.py": "x = 1\n"})
        self.assertEqual(self.run_it()["why"], "the worktree holds changes")
        self.assertEqual(len(self.turns), 1)

    def test_a_replacement_is_checked_under_a_branch_of_its_own(self):
        origin, own = self.main.parent / "origin.git", "%s--redesign-%s" % (MINE, self.head[:12])
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
        v.git(self.main, "remote", "add", "origin", str(origin))
        # another build's branch, named as this one's replacement would be, and the repo's real guard on every push
        v.git(self.main, "push", "-q", "origin", "main", MINE, "main:refs/heads/%s-redesign" % MINE)
        guard = Path(v.git(self.main, "rev-parse", "--path-format=absolute", "--git-path", "hooks")) / "pre-push"
        shutil.copy(Path(r.__file__).resolve().parents[2] / "wharf/templates/code/git-hooks/pre-push", guard)
        guard.chmod(0o755)
        there = lambda: v.git(origin, "for-each-ref", "--format=%(refname:lstrip=2) %(objectname)").split("\n")   # noqa: E731
        before = there()
        stub = self.main.parent / "check"
        stub.write_text("#!%s\n" % sys.executable + """import json, os, subprocess, sys
def git(*a, ok=True):
    p = subprocess.run(["git", "-C", sys.argv[1], *a], capture_output=True, text=True, check=ok)
    return p.stdout.strip() if ok else "an agent may push only its own" in p.stderr
git("push", "-q", "origin", "HEAD")
json.dump({"args": sys.argv[2:6], "branch": git("branch", "--show-current"), "head": git("rev-parse", "HEAD"), "url": git("remote", "get-url", "origin"),
           "guarded": [git("push", "origin", x, ok=False) for x in ("HEAD:main", ":" + git("branch", "--show-current"))],
           "bound": "BUILD_RESULT" in os.environ}, open(os.environ["TOLD"], "w"))
out = sys.argv[sys.argv.index("--out") + 1]
os.makedirs(out)
if os.environ["SAYS"]:
    open(out + "/summary", "w").write("rc=1 a suite\\n" + os.environ["SAYS"] + "\\n")
sys.exit(int(os.environ["ENDS"]))
""")
        stub.chmod(0o755)
        told, tip, check = self.main.parent / "told", self.head, r.candidate_check(self.wt, MINE)
        copy = lambda: r._copy(self.wt, tip, v.git(self.main, "rev-parse", "main"), MINE)   # noqa: E731
        for ends, says, want in ((0, "DONE 2/2", (True, "")), (3, "DONE 2/2, 1 UNRUN", (True, "")), (1, "DONE 1/2", (False, "DONE 1/2")),
                                 (75, "PENDING CI \u2014 slow", v.Held), (143, "", v.Held), (2, "REFUSED no check line", v.Refused),
                                 (1, "FAILED main moved; PR #9 reads DIRTY", (True, "main moved under the replacement: FAILED main moved; PR #9 reads DIRTY")), (1, "FAILED CI head moved to abc", v.Refused),
                                 (1, "FAILED main moved; a local input failed (x); PR #9", (False, "FAILED main moved; a local input failed (x); PR #9"))):
            env = {"VENDOR_CHECK": str(stub), "TOLD": str(told), "SAYS": says, "ENDS": str(ends), "BUILD_RESULT": "x"}
            with patch.dict(os.environ, env), copy() as at:
                os.environ.pop("GIT_PUSH_OK", None)
                if isinstance(want, tuple):
                    self.assertEqual(check(at, tip), want)
                else:
                    with self.assertRaisesRegex(v.Refused, says or "it left no summary") as got:
                        check(at, tip)
                    self.assertIs(type(got.exception), want, "a caller drops a Refused one and asks a Held one again")
            self.assertEqual(json.loads(told.read_text()), {"args": ["--builder", "--ci-no-merge", "--ci-wait", "25"], "branch": own, "head": tip,
                                                            "url": str(origin), "guarded": [True, True], "bound": False})
            self.assertEqual(sorted(there()), sorted([*before, "%s %s" % (own, tip)]), "one branch more, no other moved or gone")
        for fault in (v.Refused("git config failed: x"), subprocess.TimeoutExpired(["git"], 1)):
            with copy() as at, patch.object(r, "_raw", side_effect=fault), self.assertRaisesRegex(v.Held, "did not start"):
                check(at, tip)
        self.assertEqual(v.git(self.wt, "branch", "--show-current"), MINE)

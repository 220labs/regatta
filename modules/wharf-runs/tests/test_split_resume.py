"""An interrupted exit 6 that a later vendor run takes up before any builder turn (early-redesign S19), from what the
first run left: the branch, the round ref and this worktree's record. test_vendor.py mixes these cases into VendorTests, on
test_split_road.py's fixture (the real build-review and keel, the vendor turns and reviewers stand-ins)."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

import attempts
import vendorlib as v
from test_split_road import BRANCH, BRIEF, DOC, HANDOFF, PLAN, REF, TRIP, SplitRoadCases, git

STOP = "launcher stopped by signal 15"
PLAN2 = PLAN.replace("\n\n## Open", "\n- **S2 — sell it** — the next thing · session `sr-worker` | project `repo` · after: S1 · "
                     "status: not started\n\n## Open").replace("0 of 1 steps", "0 of 2 steps")
LATER, NEXT = "docs/handoff/2026-11-05-build.md", "Task: Build S2 of %s\nSteps: S2 of %s\n" % (DOC, DOC)


class SplitResumeCases(SplitRoadCases):
    def tool(self, name="build-review"):
        return v.common.load_source("s19_" + name.replace("-", "_"), str(Path(v.__file__).parent / name))

    def cut_at(self, verb, **how):
        """A run the launcher's stop ends as it calls build-review's VERB; nothing of that call runs."""
        def on(said, _argv):
            if said == verb:
                raise v.Refused(STOP)
        return self.first(on=on, **how)

    def first(self, **how):
        """A run whose one round is the trip that lands and splits."""
        s = self.road(counts=TRIP[-1:], seeded=True, **how)
        self.assertEqual(len(self.did("round")), 1)
        return s

    def committed(self):
        """A run whose split is committed with no pass: a usage limit met in its design turn."""
        def spent(_wt):
            raise v.LimitStop("usage limit (fixture)")
        self.assertEqual(self.first(answer=spent)["outcome"], "limit")
        self.assertIn("Split from", git(self.wt, "show", "HEAD:" + DOC))
        self.split_open()

    def asked_again(self):
        """run-vendor's pre-flight words for the branch as it stands, None where a vendor may take it."""
        with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}):
            return self.tool("run-vendor").redesign_stands(self.wt)

    def resume(self, sid="second", run=None, **how):
        """A second vendor run, its session new, on what the last one left; its record. Dispatch brings the brief back
        before it, as its fire does."""
        with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as why:
            self.assertIn(self.tool().main(["restore-brief", str(self.wt)]), (0, 3), why.getvalue())
        self.assertIsNone(self.asked_again(), "the pre-flight lets a vendor take the split up")
        s = (run or self.road)(again=json.dumps(dict(json.loads(self.fresh), session=sid)), **how)
        self.assertEqual((self.did("round", "review"), [p for p in self.prompts if "waits for its design pass" not in p]),
                         ([], []), "no round again and no builder turn")
        return s

    def landed(self, s, passes):
        """S ended on the published split, one trailer of it on origin, PASSES design turns paid for in that run."""
        self.assertEqual((s["outcome"], len(self.passes), self.did("redesign", "relay")), ("clean", passes, []),
                         s["end_reason"] + self.said)
        self.assertEqual(len([t for t in self.trailers() if t.startswith("split ")]), 1)
        doc = git(self.wt, "show", "HEAD:" + DOC)
        self.assertEqual([len(re.findall(rx, doc, re.M)) for rx in ("^## Split from", r"^> \*\*Design pass\.\*\*")], [1, 1])
        self.assertRegex(doc, r"S1 — build it.*status: done")
        self.assertEqual((self.origin_tip(), s["tip"]), (git(self.wt, "rev-parse", "HEAD"),) * 2)
        self.assertEqual(s["land_split"], {"tip": s["tip"], "check": "green"}, "no round of its own, so its own check")
        spec = self.root / "spec.json"
        with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(self.tool("vendorhandover.py").handover_spec(self.wt, self.record, spec), 0, said.getvalue())

    def not_ours(self, br):
        """An open hit no vendor run takes up is said as one, never as nothing standing."""
        sp, why = br.split_to_resume(str(self.wt), BRANCH)
        self.assertIsNone(sp)
        self.assertIn("is no vendor's to take up", why or "")

    def lose_record(self):
        """The branch as another host has it: no round record of the first run's."""
        Path(git(self.wt, "rev-parse", "--absolute-git-dir"), "claude/build-review.json").unlink()

    def test_s19_a_run_cut_before_its_split_is_taken_up_there(self):
        s = self.cut_at("split")
        self.assertIn(STOP, s["end_reason"])
        self.split_open()
        self.landed(self.resume(), 1)
        self.assertIn("[S2] a defect", git(self.wt, "show", "HEAD:" + DOC), "the findings are the first run's record's")

    def test_s19_a_free_or_finish_only_start_takes_the_split_up_too(self):
        self.cut_at("split")
        brief = self.wt / HANDOFF
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text(BRIEF + "Review: finish only\n")
        git(self.wt, "add", HANDOFF)
        git(self.wt, "commit", "-qm", "brief")
        s = self.resume(shape="free")
        self.landed(s, 1)
        self.assertEqual((s["population"], s["road"]), ("split", "loop"), "no sample of the hash's")

    def test_the_splits_design_pass_reads_the_answers_a_fire_applied(self):
        self.cut_at("split")
        note = "Answered on this branch since its last build commit: D1 of docs/x.md."
        with patch.dict(os.environ, DISPATCH_ANSWERS_APPLIED=note):
            self.landed(self.resume(), 1)
        self.assertEqual([note + " No builder has read them" in p for p in self.prompts], [True], self.prompts)

    def test_s19_a_section_committed_by_a_cut_run_gets_its_pass_and_lands(self):
        self.committed()
        self.landed(self.resume(), 1)

    def test_s19_another_host_takes_up_the_committed_section_alone(self):
        self.committed()
        self.lose_record()
        self.landed(self.resume(), 1)

    def test_s19_findings_no_host_holds_ask_the_owner(self):
        self.cut_at("split")
        self.lose_record()
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("split", "redesign", "end", "relay")),
                         ("held", ["split", "redesign", "end", "relay"]), s["end_reason"] + self.said)
        self.assertTrue([t for t in self.trailers() if "road=ask" in t], "origin holds the hit as the owner's")
        self.assertIn("open for the owner: ", self.asked_again() or "", "so the next pre-flight waits for the answer")

    def test_s19_a_resume_that_stops_too_keeps_the_findings_for_the_next(self):
        self.cut_at("split")
        def on(verb, _argv):
            if verb == "split":
                raise v.Held("held: the fixture's own")
        s = self.resume(on=on)
        self.assertEqual((s["outcome"], self.did("end")), ("held", []), s["end_reason"] + self.said)
        self.landed(self.resume("third"), 1)

    def test_s19_a_kept_pass_is_not_paid_for_again(self):
        s = self.first(wire=lambda: "refused")
        self.assertIn("its hit stays open", s["end_reason"])
        s = self.resume()
        self.landed(s, 0)
        self.assertTrue(s["split"]["reused"])

    def test_s19_an_end_whose_reply_was_lost_is_ended_by_the_next_run(self):
        s = self.lost(99, counts=TRIP[-1:], seeded=True)
        self.assertIn("its end is not proved", s["end_reason"])
        self.split_open()
        self.landed(self.resume(), 0)
        self.assertEqual(self.did("split"), [], "its trailer is written: only the end is owed")
        self.assertIsNone(self.tool().split_to_resume(str(self.wt), BRANCH)[0], "a split handed over is taken up by nobody")

    def test_s19_a_resumed_end_lost_again_is_known_as_the_last_runs(self):
        self.cut_at("split")
        s = self.resume(run=lambda **how: self.lost(99, **how))
        self.assertIn("its end is not proved", s["end_reason"])
        self.landed(self.resume("third"), 0)

    def test_s19_another_runs_published_split_starts_no_landing_here(self):
        self.first()
        self.lose_record()
        self.assertEqual(self.tool().split_to_resume(str(self.wt), BRANCH), (None, None))

    def test_s19_a_split_a_claim_installed_is_no_interrupted_one(self):
        self.first()
        br, gd = self.tool(), Path(git(self.wt, "rev-parse", "--absolute-git-dir"), "claude")
        for name in ("build-review.json", "landing-ready.json", "landing-brief.md"):   # as a host that built nothing has it
            (gd / name).unlink(missing_ok=True)
        with patch.dict(os.environ, BUILD_REVIEW_LOG=str(self.root / "claimer.jsonl")), contextlib.redirect_stdout(io.StringIO()):
            got, why, again, asked = br.nameless_landing(str(self.wt), git(self.wt, "rev-parse", "HEAD"), False)
            self.assertTrue(got, why)
            self.assertFalse(again)
            self.assertIsNone(br.settle_landing(str(self.wt), got, asked))
            d = json.loads((gd / "build-review.json").read_text())
            self.assertEqual((d["outcome"], d.get("split")), ("land-split", None))
            self.assertEqual(br.split_to_resume(str(self.wt), BRANCH), (None, None), "a fix round here builds")

    def test_s19_dirty_work_holds_the_resume_untouched(self):
        self.cut_at("split")
        (self.wt / "f.py").write_text("somebody's\n")
        git(self.wt, "add", "f.py")
        s = self.resume()
        self.assertNotEqual(s["outcome"], "clean", s["end_reason"])
        self.assertEqual((self.did("split", "redesign"), (self.wt / "f.py").read_text()), ([], "somebody's\n"), s["end_reason"])
        self.split_open()
        self.assertIsNone(self.asked_again(), "the next start may find it clean")

    def test_s19_a_step_released_by_its_commits_trailer_alone_is_stamped_and_lands(self):
        self.committed()
        with (self.wt / DOC).open("a") as f:
            f.write("\nThe pass is in the commit.\n")
        git(self.wt, "commit", "-qam", "Docs: pass\n\nDesign-pass: %s S2" % DOC)
        s = self.resume()
        self.assertEqual((s["outcome"], self.passes, self.did("redesign", "relay")), ("clean", [], []), s["end_reason"] + self.said)
        self.assertRegex(git(self.wt, "show", "HEAD:" + DOC), r"S1 — build it.*status: done")

    def test_s19_a_remainder_finished_meanwhile_is_a_persons(self):
        self.committed()
        text = (self.wt / DOC).read_text()
        at = text.index("**S2 — ")
        (self.wt / DOC).write_text(text[:at] + text[at:].replace("status: not started", "status: done 2026-11-05 somewhere", 1))
        git(self.wt, "commit", "-qam", "S2 done")
        s = self.resume()
        self.assertEqual((s["outcome"], self.passes, self.did("redesign", "relay")), ("held", [], []), s["end_reason"] + self.said)
        self.split_open()

    def test_s19_a_question_asked_first_stays_the_owners(self):
        self.cut_at("split")
        br, tree = self.tool(), git(self.wt, "rev-parse", REF + "^{tree}")
        def stack(*says):
            tip = None
            for n, said in enumerate(says):
                tip = git(self.wt, "commit-tree", tree, *(("-p", tip) if tip else ()), "-m", "Round %d\n\nBuild-review: "
                          "round phase=build n=%d found=2 added=10 session=s%d armed=A road=%s" % (n, n, n, said))
            git(self.wt, "update-ref", REF, tip)
            git(self.root / "origin.git", "fetch", "-q", str(self.repo), "+%s:%s" % (REF, REF))
            br._SYNCED.clear()
            return tip
        def said(vendor):
            br._SYNCED.clear()
            with contextlib.redirect_stdout(io.StringIO()) as out:
                return br.stands(str(self.repo), BRANCH, vendor), out.getvalue()
        hit = stack("split")
        self.assertIsNone(self.asked_again())
        self.assertEqual((said(True), said(False)[0]), ((3, ""), 0), "a vendor's draw stands; the plain read as before")
        with patch.object(br, "stands_park", return_value=0) as park:
            self.assertEqual(said(True)[0], 0, "a Cap park item beside it is judged as ever")
            park.assert_called_once()
        stack("ask", "split")
        self.assertIn("a Redesign? question stands", self.asked_again() or "")
        self.assertEqual(said(True)[0], 0)
        self.not_ours(br)
        # an item of the hit in the doc: its road=ask trailer never came here, and the owner was asked all the same
        hit = stack("split")
        text = (self.wt / DOC).read_text()
        (self.wt / DOC).write_text(text.replace("## Action plan", "- **D1 — %s: the loop is diverging**\n  - A — split\n"
                                                "  ➤ Answer:\n\n## Action plan" % br.hit_title(BRANCH, hit), 1))
        self.not_ours(br)
        self.assertIn("a Redesign? question stands", self.asked_again() or "")
        # committed in a doc the brief does not name (`redesign --doc`)
        git(self.wt, "mv", "-f", DOC, "docs/design.md")
        git(self.wt, "commit", "-qam", "asked elsewhere")
        (self.wt / DOC).write_text(text)
        self.not_ours(br)
        self.assertIn("a Redesign? question stands", self.asked_again() or "")
        with patch.object(br, "head_docs", return_value=None):
            self.assertFalse(br.split_resumes(str(self.wt), BRANCH, *br.open_hit(str(self.wt), BRANCH)[:2]), "git did not answer")
        git(self.wt, "checkout", "-q", "HEAD~1", "--", "docs")
        git(self.wt, "rm", "-qf", "docs/design.md")
        built = "split steps=S1 doc=%s built=%s:S1" % (DOC, DOC)
        stack(built)
        self.assertEqual(said(True)[0], 3)
        stack("split source=finish", built)   # joined from two hosts: the earlier one is a person's loop
        self.assertEqual(said(True)[0], 0)
        self.assertIn("a Redesign? question stands", self.asked_again() or "")
        for words in ("split source=finish", "split source=attended", "split steps=S1 doc=" + DOC):
            stack(words)
            self.assertEqual(said(True)[0], 0, words + ": no vendor is drawn over a person's loop, or one that names no brief")
            self.assertIn("a Redesign? question stands", self.asked_again() or "", words)

    def test_s19_a_ref_that_does_not_read_waits(self):
        self.cut_at("split")
        s = self.resume(on=lambda verb, _a: (0, '{"split": null, "why": "torn"}') if verb == "split-standing" else None)
        self.assertIn("does not read: torn", s["end_reason"])
        self.assertEqual(self.did("split", "end"), [])

    def test_s19_a_stop_as_the_split_is_looked_for_is_a_stop(self):
        self.cut_at("split")
        def on(verb, _argv):
            if verb == "split-standing":
                raise v.Refused(STOP)
        s = self.resume(on=on)
        self.assertIn(STOP, s["end_reason"])
        self.landed(self.resume("third"), 1)

    def test_s19_a_red_check_holds_and_leaves_the_branch_to_a_claude_run(self):
        self.cut_at("split")
        self.red.write_text("x")
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("held", []), s["end_reason"] + self.said)
        self.assertIn(": red; the next start of this branch here is a Claude run's", s["end_reason"])
        self.split_open()
        self.assertIn("a Redesign? question stands", self.asked_again() or "")
        self.not_ours(self.tool())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.tool().stands(str(self.repo), BRANCH, True), 0, "the main checkout reads the mark: no vendor is drawn")

    def test_s19_the_split_runs_own_red_check_is_a_claude_runs_next(self):
        s = self.late(red=True)
        self.assertIn("the next start of this branch here is a Claude run's", s["end_reason"])
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_a_check_that_leaves_a_file_is_a_claude_runs_next(self):
        s = self.late(red=False, litter=True)
        self.assertIn("leftover.txt", s["end_reason"])
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_a_status_that_does_not_read_is_a_claude_runs(self):
        self.cut_at("split")
        text = (self.wt / DOC).read_text()
        (self.wt / DOC).write_text(text.replace("status: not started", "status: built 2026-11-04, see the branch", 1))
        git(self.wt, "commit", "-qam", "status")
        s = self.resume()
        self.assertEqual((s["outcome"], self.passes, self.did("redesign", "relay")), ("held", [], []), s["end_reason"])
        self.assertIn("the status of S1 does not read; the next start of this branch here is a Claude run's", s["end_reason"])
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_two_sections_of_a_hit_are_a_claude_runs(self):
        self.committed()
        (self.wt / "docs/copy.md").write_text((self.wt / DOC).read_text())
        git(self.wt, "add", "docs/copy.md")
        git(self.wt, "commit", "-qm", "copy")
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("split", "redesign", "relay")), ("held", []), s["end_reason"])
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_a_red_check_over_a_written_trailer_names_its_end(self):
        first = self.lost(99, counts=TRIP[-1:], seeded=True)
        self.red.write_text("x")
        git(self.wt, "commit", "-q", "--allow-empty", "-m", "later")
        s = self.resume()
        self.assertIn("send `CLAUDE_CODE_SESSION_ID=%s build-review end <worktree> --outcome land-split`" % first["session"], s["end_reason"])

    def test_s19_a_brief_with_a_step_of_another_doc_resumes_its_own(self):
        both = BRIEF.replace("Steps: S1 of %s\n" % DOC, "Steps: S1 of %s\nSteps: S2 of docs/other.md\n" % DOC)
        other = PLAN.replace("S1 — build it", "S2 — build it")
        self.cut_at("split", brief=both, also={"docs/other.md": other})
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("clean", []), s["end_reason"] + self.said)

    def test_s19_a_round_that_recorded_no_step_is_split_by_the_brief(self):
        self.cut_at("split")
        br = self.tool()
        t = dict(br.split_armed_round(br.open_hit(str(self.wt), BRANCH)[1]))
        t.pop("steps"), t.pop("doc", None), t.pop("built")
        with patch.object(br, "split_armed_round", return_value=t), patch.object(br, "open_rounds", return_value=[t]):
            sp = br.split_to_resume(str(self.wt), BRANCH)[0]
            self.assertEqual((sp["from"], sp["doc"], sp["built"]), ([], "", None))
            t["source"] = "finish"
            self.not_ours(br)
        says = json.dumps({"split": sp, "why": None})
        self.landed(self.resume(on=lambda verb, _a: (0, says) if verb == "split-standing" else None), 1)

    def rebrief(self, text, name=HANDOFF):
        self.brief = self.wt / name
        self.brief.parent.mkdir(parents=True, exist_ok=True)
        self.brief.write_text(text)
        git(self.wt, "add", name)
        git(self.wt, "commit", "-qm", "brief")

    def over_a_section(self, text):
        self.committed()
        self.rebrief(text)
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("split", "redesign", "relay"), self.passes), ("held", [], []), s["end_reason"])
        self.split_open()
        return s["end_reason"]

    def test_s19_a_brief_of_no_step_asks_nobody_beside_a_section(self):
        self.assertIn("the split is of S1 in docs/plan.md, which", self.over_a_section("Task: fix the thing\n"))

    def test_s19_a_brief_of_another_doc_writes_no_second_section(self):
        self.committed()
        (self.wt / "docs/other.md").write_text(PLAN)
        git(self.wt, "add", "docs/other.md")
        git(self.wt, "commit", "-qm", "other")
        self.rebrief("Task: Build S1 of docs/other.md\nSteps: S1 of docs/other.md\n")
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("split", "redesign", "relay")), ("held", []), s["end_reason"])
        self.assertEqual(git(self.wt, "show", "HEAD:docs/other.md") + "\n", PLAN)

    def test_s19_a_later_steps_brief_is_never_split_or_stamped(self):
        self.cut_at("split", plan=PLAN2)
        self.rebrief(NEXT, LATER)
        self.asks_for_s1(self.resume())

    def asks_for_s1(self, s):
        """The resume S on the next step's brief: the owner is asked for S1's."""
        self.assertRegex(s["end_reason"], r"the split is of .*S1 in docs/plan\.md, which")
        self.unsplit(s)

    def unsplit(self, s):
        """S asked the owner, and S2 is neither split nor stamped."""
        self.assertEqual((s["outcome"], self.passes, self.did("split", "redesign", "relay")),
                         ("held", [], ["redesign", "relay"]), s["end_reason"] + self.said)
        doc = git(self.wt, "show", "HEAD:" + DOC)
        self.assertNotIn("Split from", doc)
        self.assertRegex(doc, r"S2 — sell it.*status: not started")

    def test_s19_a_brief_the_builder_wrote_for_the_next_step_is_never_split_or_stamped(self):
        # the round itself names S2, the newest brief's; the run was started on S1's
        self.cut_at("split", plan=PLAN2, also={LATER: NEXT})
        self.assertIn(" steps=S2 doc=%s " % DOC, self.trailers()[-1] + " ")
        self.assertIn(" built=%s:S1" % DOC, self.trailers()[-1])
        self.brief = self.wt / LATER
        self.asks_for_s1(self.resume())

    def test_s19_a_question_that_never_reached_origin_is_asked_by_the_resume(self):
        self.refuse(REF, "road=ask")
        s = self.first(plan=PLAN2, also={LATER: NEXT})
        self.assertIn("its question is not asked", s["end_reason"])
        (self.root / "origin.git/hooks/pre-receive").unlink()
        self.brief = self.wt / LATER
        self.asks_for_s1(self.resume())

    def test_s19_a_section_of_the_next_step_a_cut_run_wrote_is_held(self):
        def on(verb, _argv):
            if verb == "show" and self.did("split"):
                raise v.Refused(STOP)
        self.first(on=on, plan=PLAN2, also={LATER: NEXT})
        self.assertIn("Split from S2 into S3", git(self.wt, "show", "HEAD:" + DOC))
        self.brief = self.wt / LATER
        s = self.resume()
        self.assertEqual((s["outcome"], self.passes, self.did("split", "redesign", "relay")), ("held", [], []), s["end_reason"])
        self.assertIn("the split is of S1 in docs/plan.md, which", s["end_reason"])
        self.assertRegex(git(self.wt, "show", "HEAD:" + DOC), r"S2 — sell it.*status: not started")
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_an_id_of_another_doc_is_not_the_splits(self):
        other = PLAN.replace("S1 — build it", "S2 — build it")
        self.cut_at("split", plan=PLAN2, brief=BRIEF + "Steps: S2 of docs/other.md\n", also={"docs/other.md": other})
        self.rebrief(NEXT, LATER)
        self.asks_for_s1(self.resume())

    def test_s19_a_brief_of_no_step_never_resumes_as_the_next_steps(self):
        self.cut_at("split", plan=PLAN2, brief="Task: fix the thing\n", also={LATER: NEXT})
        self.assertIn(" built=- ", self.trailers()[-1] + " ")
        self.brief = self.wt / LATER
        s = self.resume()
        self.unsplit(s)
        self.assertIn("was started on no step", s["end_reason"])

    def test_s19_a_brief_of_no_step_whose_question_was_lost_is_asked_again(self):
        self.refuse(REF, "road=ask")
        s = self.first(plan=PLAN2, brief="Task: fix the thing\n", also={LATER: NEXT})
        self.assertIn("its question is not asked", s["end_reason"])
        (self.root / "origin.git/hooks/pre-receive").unlink()
        self.brief = self.wt / LATER
        self.unsplit(self.resume())

    def test_s19_a_moved_doc_is_a_claude_runs(self):
        self.cut_at("split")
        git(self.wt, "mv", DOC, "docs/plan-b.md")
        git(self.wt, "commit", "-qm", "moved")
        s = self.resume()
        self.assertIn("the brief's steps are not in this tree: S1 of docs/plan.md; the next start of this branch here is a", s["end_reason"])
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_a_split_killed_as_it_wrote_is_a_claude_runs(self):
        def on(verb, argv):
            if verb == "split":
                self.assertEqual(self.call(argv).returncode, 0)
                git(self.wt, "reset", "-q", "HEAD~1")
                raise v.Refused(STOP)
        self.first(on=on)
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("split", "redesign", "relay")), ("held", []), s["end_reason"])
        self.assertIn("uncommitted work", s["end_reason"])
        self.assertIn("Split from S1 into S2", (self.wt / DOC).read_text(), "kept as it stands")
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_a_snapshot_of_unfinished_work_never_dirties_a_resume(self):
        def on(verb, _argv):
            if verb == "round":
                (self.wt / "mine.txt").write_text("left over\n")
        self.assertIn("mine.txt", self.first(on=on)["end_reason"])
        (self.wt / "mine.txt").unlink()
        s = self.resume()
        self.landed(s, 1)
        self.assertFalse((self.wt / "mine.txt").exists())
        self.assertIn("refs/", json.dumps(s.get("snapshot_recovery") or {}), "it is kept at its recovery ref")

    def test_s19_a_brief_of_fewer_steps_than_the_run_built_is_asked(self):
        both = "Task: Build S1 and S2\nSteps: S1 of %s\nSteps: S2 of %s\n" % (DOC, DOC)
        self.cut_at("split", plan=PLAN2, brief=both)
        self.rebrief(BRIEF, LATER)
        s = self.resume()
        self.assertIn("the split is of S1 in docs/plan.md, S2 in docs/plan.md, which", s["end_reason"])
        self.unsplit(s)

    def test_s19_a_paid_design_turn_is_a_started_run(self):
        self.cut_at("split")
        att = {"attempt": "abc123abc123abcd", "repo": "repo", "branch": BRANCH, "kind": "vendor", "store": "direct"}
        logs, rows, real = self.root / "attlogs", [], v.role_turn
        logs.mkdir()
        self.fresh = json.dumps(dict(json.loads(self.fresh), attempt=att, log=str(logs / "run.log"), arm={"name": "a"}, arm_step="new"))

        def started(cli):
            def turn(role, root, prompt, **kw):
                kw["on_pid"](os.getpid())
                if cli == "antigravity":
                    self.assertFalse((logs / "attempts.jsonl").exists(), "agy has no prompt before its thread")
                    kw["on_thread"]("t")
                return real(role, root, prompt, **kw)
            return turn

        def spent(_wt):
            raise v.LimitStop("usage limit (fixture)")
        one_turn, resolve = v._design_turn, v.resolve_role

        def as_cli(cli):   # the role's provider alone changes, so CLI's receipt rule is judged with no CLI here
            def design(root, by, what, turn_args, on_turn_end):
                def told(p, provider, on_pid=turn_args["on_pid"]):
                    self.assertEqual(provider, "codex")
                    on_pid(p, cli)
                return one_turn(root, by, what, dict(turn_args, on_pid=told), on_turn_end)
            return design
        for cli, sid in (("antigravity", "second"), ("codex", "third")):
            rows.clear()
            with patch.object(v, "role_turn", side_effect=started(cli)), \
                    patch.object(v, "_design_turn", side_effect=as_cli(cli)), \
                    patch.object(v, "resolve_role", side_effect=resolve) as asked, \
                    patch.object(v.buildercoin, "write_row", side_effect=lambda _arm, row: rows.append((row.started, bool(row.end)))):
                s = self.resume(sid=sid, answer=spent)
            self.assertEqual((s["outcome"], s["turns"], rows), ("limit", 0, [("1", True)]), s["end_reason"])
            self.assertEqual(len([c for c in asked.call_args_list if c.args[0] == "vendor.design-pass"]), 1, "one login pick a pass")
            attempts.close(str(logs), att, str(self.record))
            said = [json.loads(x) for x in (logs / "attempts.jsonl").read_text().splitlines()]
            self.assertEqual([(x["event"], x.get("outcome")) for x in said], [("confirmed", None), ("ended", "limit")])
            (logs / "attempts.jsonl").unlink()

    def test_s19_an_open_hit_whose_docs_do_not_answer_is_no_free_branch(self):
        self.cut_at("split")
        br = self.tool()
        with patch.object(br, "head_docs", return_value=None):
            sp, why = br.split_to_resume(str(self.wt), BRANCH)
        self.assertIsNone(sp)
        self.assertIn("a doc did not answer", why)
        says = json.dumps({"split": sp, "why": why})
        s = self.resume(on=lambda verb, _a: (0, says) if verb == "split-standing" else None)
        self.assertEqual((s["turns"], self.prompts, self.did("review", "round")), (0, [], []), s["end_reason"])
        self.split_open()

    def test_s19_a_later_brief_taken_away_leaves_the_split_to_its_own_step(self):
        self.cut_at("split", plan=PLAN2, also={LATER: NEXT})
        self.assertIn(" steps=S2 doc=%s " % DOC, self.trailers()[-1] + " ")
        self.rebrief(BRIEF)
        git(self.wt, "rm", "-q", LATER)
        git(self.wt, "commit", "-qm", "the later brief goes")
        s = self.resume()
        self.assertEqual((s["outcome"], len(self.passes), self.did("redesign", "relay")), ("clean", 1, []), s["end_reason"])
        doc = git(self.wt, "show", "HEAD:" + DOC)
        self.assertIn("Split from S1 into S3", doc)
        self.assertRegex(doc, r"S2 — sell it.*status: not started")

    def test_s19_a_later_brief_of_another_doc_taken_away_does_too(self):
        other = "docs/shop.md"
        self.cut_at("split", also={other: PLAN2, LATER: NEXT.replace(DOC, other)})
        self.assertIn(" steps=S2 doc=%s " % other, self.trailers()[-1] + " ")
        self.rebrief(BRIEF)
        git(self.wt, "rm", "-q", LATER)
        git(self.wt, "commit", "-qm", "the later brief goes")
        self.landed(self.resume(), 1)
        self.assertNotIn("status: done", git(self.wt, "show", "HEAD:" + other))

    SHOP = "docs/shop.md"
    BOTH = BRIEF + "Steps: S1 of docs/shop.md\n"

    def other_step(self, first, then):
        """A run started on the brief FIRST, resumed on THEN, which differs in a step of another doc alone."""
        self.cut_at("split", brief=first, also={self.SHOP: PLAN2})
        self.rebrief(then, LATER)
        s = self.resume()
        self.assertEqual((s["outcome"], self.passes, self.did("split", "redesign", "relay")),
                         ("held", [], ["redesign", "relay"]), s["end_reason"] + self.said)
        self.assertIn("which is not what the branch's newest brief names (", s["end_reason"])
        self.assertNotIn("status: done", git(self.wt, "show", "HEAD:" + self.SHOP))

    def test_s19_a_step_of_another_doc_added_is_asked(self):
        self.other_step(BRIEF, self.BOTH)

    def test_s19_a_step_of_another_doc_dropped_is_asked(self):
        self.other_step(self.BOTH, BRIEF)

    def test_s19_a_step_of_another_doc_changed_is_asked(self):
        self.other_step(self.BOTH, BRIEF + "Steps: S2 of docs/shop.md\n")

    def test_s19_an_end_refused_for_what_the_branch_holds_is_a_claude_runs_next(self):
        both = "Task: Build it\nSteps: S1 of %s\nSteps: S2 of %s\n" % (DOC, DOC)

        def spent(_wt):
            raise v.LimitStop("usage limit (fixture)")
        self.first(answer=spent, plan=PLAN2, brief=both)
        self.rebrief("Task: Build it\nSteps: S2 of %s\nSteps: S1 of %s\n" % (DOC, DOC), LATER)
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("held", []), s["end_reason"])
        self.assertRegex(s["end_reason"], "its end is not proved: .*; the next start of this branch here is a Claude run's")
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def leftover(self, reset, move):
        """A `split` killed as it wrote, undone by git RESET; MOVE: main then edits the same doc."""
        def on(verb, argv):
            if verb == "split":
                self.assertEqual(self.call(argv).returncode, 0)
                git(self.wt, "reset", "-q", reset, "HEAD~1")
                raise v.Refused(STOP)
        self.first(on=on)
        if move:
            c = self.root / "mainclone"
            git(self.root, "clone", "-q", "-b", "main", str(self.root / "origin.git"), str(c))
            (c / DOC).parent.mkdir(exist_ok=True)
            (c / DOC).write_text(PLAN + "\nmain moved it\n")
            git(c, "add", ".")
            git(c, "commit", "-qm", "main moves the doc")
            git(c, "push", "-q", "origin", "main")
        s = self.resume()
        self.assertEqual((s["outcome"], self.did("split", "redesign", "relay")), ("held", []), s["end_reason"])
        self.assertIn("the next start of this branch here is a Claude run's", s["end_reason"])
        self.assertIn("Split from S1 into S2", (self.wt / DOC).read_text(), "kept as it stands")
        self.assertIn("a Redesign? question stands", self.asked_again() or "")

    def test_s19_a_killed_splits_leftover_is_marked_before_main_is_merged(self):
        self.leftover("--mixed", True)

    def test_s19_a_killed_splits_staged_leftover_is_marked(self):
        self.leftover("--soft", False)

    def lost_then(self, brief, **how):
        """A run whose end's reply was lost, resumed on the newer BRIEF; the resume's record."""
        s = self.lost(99, counts=TRIP[-1:], seeded=True, **how)
        self.assertIn("its end is not proved", s["end_reason"])
        self.rebrief(brief, LATER)
        return self.resume()

    def test_s19_a_step_of_another_doc_added_over_a_lost_end_is_never_stamped(self):
        s = self.lost_then(self.BOTH, also={self.SHOP: PLAN2})
        self.assertEqual((s["outcome"], self.did("split", "redesign", "end", "relay"), self.passes), ("clean", ["end"], []), s["end_reason"])
        self.assertNotIn("status: done", git(self.root / "origin.git", "show", BRANCH + ":" + self.SHOP))
        spec = self.root / "spec.json"
        with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(self.tool("vendorhandover.py").handover_spec(self.wt, self.record, spec), 3)
        self.assertIn("docs/shop.md S1", said.getvalue())

    def test_s19_a_step_of_the_same_doc_added_over_a_lost_end_is_never_stamped(self):
        s = self.lost_then("Task: Build it\nSteps: S1 of %s\nSteps: S2 of %s\n" % (DOC, DOC), plan=PLAN2)
        self.assertEqual((s["outcome"], self.did("split", "redesign", "relay"), self.passes), ("held", [], []), s["end_reason"])
        self.assertIn("its end is not proved", s["end_reason"])
        doc = git(self.root / "origin.git", "show", BRANCH + ":" + DOC)
        self.assertRegex(doc, r"S1 — build it.*status: done")
        self.assertRegex(doc, r"S2 — sell it.*status: not started")
        # what the hold tells a person to send works once the brief is mended, from a shell that is no vendor's
        self.rebrief(BRIEF, LATER)
        git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/" + BRANCH)
        env = {k: x for k, x in os.environ.items() if k not in ("REGATTA_BUILD_AGENT", "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED")}
        env.update(CLAUDE_CODE_SESSION_ID=re.search(r"CLAUDE_CODE_SESSION_ID=(\S+)", s["end_reason"]).group(1),
                   REGATTA_CONFIG=str(self.root / "cfg"))
        r = subprocess.run([sys.executable, str(Path(v.__file__).parent / "build-review"), "end", str(self.wt), "--outcome", "land-split"],
                           env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_s19_a_hit_another_host_wrote_meanwhile_is_not_marked_for_this_ones(self):
        self.cut_at("split")
        br = self.tool()

        def on(verb, _argv):
            if verb == "end":   # answered elsewhere, and hit again there, as this run ends its split
                hit = br.split_armed_round(br.open_hit(str(self.wt), BRANCH)[1])
                tip = REF
                for said in ("continue session=other by=rule hit=%s cap=5 window=24/3" % br.hit_id(hit),
                             "round phase=build n=1 found=2 added=10 session=other armed=A road=split steps=S1 doc=%s built=%s:S1" % (DOC, DOC)):
                    tip = git(self.wt, "commit-tree", REF + "^{tree}", "-p", tip, "-m", "Elsewhere\n\nBuild-review: " + said)
                git(self.wt, "push", "-q", "origin", tip + ":" + REF)
        s = self.resume(on=on)
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("held", []), s["end_reason"] + self.said)
        self.assertIn("its end is not proved", s["end_reason"])
        self.assertNotIn("Claude run's", s["end_reason"])
        self.assertIsNone(self.asked_again(), "no vendor run here has tried the new hit")

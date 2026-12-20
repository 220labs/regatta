"""Stop questions: real commits, owner provenance, curation, page updates and stop comments. Offline."""
import contextlib
import importlib.machinery
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


KEEL, TEMP = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.argv = [sys.argv[0]] + sys.argv[3:]
sys.path.insert(0, str(KEEL.parents[2] / "regatta/tests"))
from own_config import own
own(TEMP, "stop_docs")
# landing.sh moves HOME: the suite's own git identity, or a commit fails where none survives the move (CircleCI's twin)
os.environ["GIT_CONFIG_GLOBAL"] = str(TEMP / "stop_docs-gitconfig")
Path(os.environ["GIT_CONFIG_GLOBAL"]).write_text("[user]\n\tname = Test\n\temail = t@t\n"
                                                 "[init]\n\tdefaultBranch = main\n")
k = importlib.machinery.SourceFileLoader("stop_docs_keel", str(KEEL)).load_module()
s = k.load_lib("stop_docs")
# Peers: modules/wharf-runs/bin/build-review and modules/wharf-runs/bin/autofinish-run.
BR = KEEL.parents[2] / "wharf-runs/bin/build-review"
af = importlib.machinery.SourceFileLoader("stop_docs_af", str(BR.with_name("autofinish-run"))).load_module()
PLAN = "# Source design\n\n## Action plan\n\n- **S1 — Keep the data** · status: done\n\n## Notes\n\nKeep this.\n"
LINE = "[course](https://example.invalid/page) | [github](https://github.com/test/repo/doc)"


class StopDocs(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(self.scratch.cleanup)
        self.top = Path(self.scratch.name) / "repo"
        self.top.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.top / "docs").mkdir()
        (self.top / "docs/source.md").write_text(PLAN)
        (self.top / "TODO.md").write_text("# TODO\n")
        self.save("source")
        self.git("checkout", "-q", "-b", "claude/test/2026-12-13-demo")
        self.doc = self.top / "docs/handoff/2026-12-13-demo-ask.md"

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.top), *args], text=True, stderr=subprocess.PIPE).strip()

    def save(self, message, agent=False):
        self.git("add", "-A")
        self.git("commit", "-qm", message + ("\n\n" + s.TRAILER if agent else ""))

    def add(self, source="docs/source.md#S1"):
        a = NS(repo=str(self.top), doc=str(self.doc.relative_to(self.top)), source=source,
               question="Which data loss is acceptable?", option=["A=keep the old data", "B=remove the old data"],
               recommend="A", why="Deleting these records cannot be undone")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(s.add(k, a), 0)

    def answer(self, agent=False, applied=True):
        text = self.doc.read_text().replace("➤ Answer:", "➤ Answer: B")
        if applied:
            text += "\n> **Applied.** Built on B.\n"
        self.doc.write_text(text)
        self.save("answer", agent=agent)

    def test_commit_line_and_landing_hold(self):
        self.add()
        self.assertFalse(k.lint(self.doc.read_text())[0])
        self.assertIn("Ask: docs/handoff/2026-12-13-demo-ask.md#D1", self.git("log", "-1", "--format=%B"))
        self.assertIn(s.TRAILER, self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        with patch.object(k, "line", side_effect=lambda _: print(LINE)):
            self.assertEqual(s.handover(k, self.doc)[1], LINE)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(k.landing(self.top, "main"), 1)
        self.assertIn("stop doc:", out.getvalue())

    def test_command_creates_a_committed_question(self):
        run = subprocess.run([str(KEEL), "stop", "add", "--repo", str(self.top),
                              "--doc", str(self.doc.relative_to(self.top)), "--source", "docs/source.md#S1",
                              "--question", "Which data may go?", "--option", "A=keep it", "--option", "B=remove it",
                              "--recommend", "A", "--why", "Removing these records is irreversible"],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(k.lint(self.doc.read_text())[0])

    def test_new_question_goes_before_open_feedback(self):
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("# Brief\n\n## Open feedback\n\nKeep these owner words.\n")
        self.save("brief feedback")
        self.add()
        text = self.doc.read_text()
        self.assertLess(text.index("- **D1"), text.index("## Open feedback"))
        self.assertEqual(text.count("Keep these owner words."), 1)

    def test_feedback_and_sidecars_are_settled_before_pruning(self):
        self.add()
        self.answer()
        text = self.doc.read_text()
        self.doc.write_text(text + "\n## Open feedback\n\nKeep a copy of these records too.\n")
        self.save("owner feedback")
        with self.assertRaisesRegex(k.Stop, "open feedback"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        self.doc.write_text(text)
        target = self.top / "docs/source.md"
        target.write_text(PLAN + "\nKeep a copy of these records too.\n")
        sidecars = [self.doc.with_suffix(ext) for ext in (".review", ".save")]
        for p in sidecars:
            p.write_text("fixture")
        self.save("feedback folded into the source", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        self.assertFalse(any(p.exists() for p in sidecars))
        self.assertIn("Keep a copy of these records too.", target.read_text())

    def test_fold_refuses_linked_questions_before_resolving_them(self):
        self.add()
        self.answer()
        actual = self.doc.with_name("saved-question.md")
        self.doc.rename(actual)
        self.doc.symlink_to(actual.name)
        self.save("a linked question", agent=True)
        with self.assertRaisesRegex(k.Stop, "linked paths"):
            s.fold(k, self.doc)
        self.assertTrue(actual.exists())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)

    def test_ask_doc_naming_a_step_keeps_its_step_obligations(self):
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("# Ask\nSteps: S1 of docs/source.md\nTask: build the step\n")
        target = self.top / "docs/source.md"
        target.write_text(PLAN.replace("status: done", "status: not started"))
        self.save("open build step", agent=True)
        self.add()
        self.answer()
        with self.assertRaisesRegex(k.Stop, "open step"):
            s.fold(k, self.doc)
        target.write_text(PLAN)
        self.save("step done", agent=True)
        saved = ([(self.doc.relative_to(self.top).as_posix(), self.doc.read_text())], None, None)
        with patch.object(k, "saved_briefs", return_value=saved), contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
            self.save("folded", agent=True)
            target.write_text(PLAN.replace("status: done", "status: not started"))
            self.save("step reopened", agent=True)
            self.assertTrue(k.landing_open(self.top, "main"), "the retained intent still holds a reopened step")

    def test_missing_provenance_peer_keeps_the_question(self):
        self.add()
        self.answer()
        with patch.object(k._common(), "tool", return_value=None), self.assertRaisesRegex(s.Unready, "build-review is required"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        # no provenance peer here is keel failing, never the owner's hold: the start waits and retries (review r2)
        with patch.object(k._common(), "tool", return_value=None), \
                self.assertRaisesRegex(k.Stop, "not judged now: build-review is required"):
            k.landing(self.top, "main", startup=True)

    def test_new_owner_feedback_during_fold_is_not_deleted(self):
        self.add()
        self.answer()
        br = k._common().load_source("changing_stop_owner", str(BR))
        br._KEEL[:] = [k]
        answer = br.answer_source
        def changed(*args, **kwargs):
            why = answer(*args, **kwargs)
            self.doc.write_text(self.doc.read_text() + "\n> Owner update: retain another copy too.\n")
            self.save("owner update")
            return why
        with patch.object(br, "answer_source", changed), patch.object(k._common(), "load_source", return_value=br), \
                patch.object(k, "saved_briefs", return_value=([], None, None)), self.assertRaisesRegex(s.Unready, "changed while folding"):
            s.fold(k, self.doc)
        self.assertIn("Owner update", self.doc.read_text())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)

    def test_missing_course_is_named_even_when_line_returns_zero(self):
        with patch.object(k, "line", side_effect=lambda _: print("[github](https://example.invalid/doc)")):
            rc, line, _ = s.handover(k, self.doc)
        self.assertEqual(rc, 1)
        self.assertIn("stop doc: no course", line)

    def test_private_diagnostic_is_not_repeated_in_the_shared_handover(self):
        def refused(_):
            print("keel line: no course — synthetic-private-scope is private", file=sys.stderr)
            return 1
        with patch.object(k, "line", side_effect=refused):
            rc, line, why = s.handover(k, self.doc)
        self.assertEqual(rc, 1)
        self.assertIn("stop doc: no course", line)
        self.assertNotIn("synthetic-private-scope", line)
        self.assertIn("synthetic-private-scope", why)

    def test_agent_answer_cannot_release_its_own_stop(self):
        self.add()
        self.answer(agent=True)
        with self.assertRaisesRegex(k.Stop, "no owner answer provenance"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 1)

    def test_owner_answered_stop_can_start_finish_but_cannot_land(self):
        self.add()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 1, "an unanswered stop holds the start")
        # The Applied record is the started finish's own work (curate.md): an owner answer alone starts it.
        self.answer(applied=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 0)
            self.assertEqual(k.landing(self.top, "main"), 1)
        with self.assertRaisesRegex(k.Stop, "Applied"):
            s.fold(k, self.doc)
        self.doc.write_text(self.doc.read_text() + "\n> **Applied.** Built on B.\n")
        self.save("apply owner answer", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 0)
            self.assertEqual(k.landing(self.top, "main"), 1)
        sweep = k._common().load_source("stop_docs_sweep", str(BR.with_name("autofinish")))
        with patch.object(sweep, "MEMO", str(KEEL)), patch.object(af, "base_of", return_value="main"):
            self.assertIsNone(sweep.open_steps(self.top, "main"))
            for mark in (False, True):
                self.assertEqual(af.open_steps(NS(MEMO=str(KEEL)), NS(path=self.top), mark=mark), ([], None))
        self.assertTrue(self.doc.exists(), "startup must leave curation to finish")
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_saved_intent_cannot_hide_a_removed_unfolded_stop(self):
        self.add()
        self.answer()
        rel, text = self.doc.relative_to(self.top).as_posix(), self.doc.read_text()
        self.doc.unlink()
        self.save("preparation removed brief", agent=True)
        with patch.object(k, "saved_briefs", return_value=([(rel, text)], None, None)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 1)
            self.assertEqual(k.landing(self.top, "main", startup=True), 1)

    def test_fold_uses_real_step_ranges_and_reparses_after_each_insertion(self):
        example = ("```markdown\n## Action plan\n- **S1 — Example** · status: done\n"
                   "> **Applied.** Built on A.\n```\n\n")
        inner = ("  ```markdown\n  # Example heading\n  - **S2 — Example** · status: done\n"
                 "  > **Applied.** Built on A.\n  ```\n")
        original = "# Source\n\n" + example + ("## Action plan\n\n"
            "- **S1 — Real first step** · status: done\n" + inner + "\n"
            "- **S2 — Real second step** · status: done\n\n## Notes\n\nKeep this.\n")
        target = self.top / "docs/source.md"
        target.write_text(original)
        self.save("source with step examples", agent=True)
        self.add()
        self.answer()
        self.add(source="docs/source.md#S2")
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:\n", "➤ Answer: B\n")
                            + "\n> **Applied.** Built on B.\n")
        self.save("owner second answer")
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        result = target.read_text()
        self.assertIn(example, result)
        self.assertIn(inner, result)
        lines = result.splitlines()
        notes = [i for i, line in enumerate(lines) if "**Stop answer" in line]
        steps = {x["id"]: x["line"] for x in k.keel_parse(lines)["steps"]}
        self.assertEqual(len(notes), 2)
        self.assertTrue(all(not k.fenced(lines)[i] for i in notes))
        self.assertLess(steps["S1"], notes[0])
        self.assertLess(notes[0], steps["S2"])
        self.assertLess(steps["S2"], notes[1])
        self.assertLess(result.index("Stop answer", result.index("Real second step")), result.index("## Notes"))
        self.assertFalse(self.doc.exists())

    def test_fold_uses_real_decision_and_ignores_fenced_records_and_boundaries(self):
        decision = ("- **D1 — Which records stay?**\n  - A — keep them\n  - B — remove them\n\n"
                    "  Reversible: no\n\n  ➤ Recommended: A\n\n  ➤ Answer: A\n\n")
        example = "```markdown\n" + decision + "> **Applied.** Built on A.\n```\n\n"
        inner = "```markdown\n# Example heading\n" + decision + "> **Applied.** Built on A.\n```\n\n"
        record = "> **Applied.** Stood 2026-12-01: no objection by Sam — A\n"
        original = "# Source\n\n" + example + decision + inner + record + "\n## Notes\n\nKeep this.\n"
        target = self.top / "docs/source.md"
        target.write_text(original)
        self.save("source with decision examples", agent=True)
        self.add(source="docs/source.md#D1")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        result = target.read_text()
        self.assertIn(example, result)
        self.assertIn(inner, result)
        lines, items, _ = k.parse(result)
        note = next(i for i, line in enumerate(lines) if "**Stop answer" in line)
        self.assertFalse(k.fenced(lines)[note])
        self.assertGreater(note, items[0]["end"])
        self.assertLess(note, lines.index(record.strip()))
        self.assertFalse(self.doc.exists())

    def test_same_title_cannot_borrow_another_items_owner_answer(self):
        self.add()
        self.answer()
        self.add()
        text = self.doc.read_text().replace("➤ Answer:\n", "➤ Answer: B\n")
        self.doc.write_text(text + "\n> **Applied.** Built on B.\n")
        self.save("builder answers D2", agent=True)
        with self.assertRaisesRegex(k.Stop, "no owner answer provenance"), contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)

    def test_builder_cannot_swap_the_options_after_the_owner_picks(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text().replace("A — keep the old data", "A — remove the old data")
                            .replace("B — remove the old data", "B — keep the old data"))
        self.save("builder swaps choices", agent=True)
        with self.assertRaisesRegex(k.Stop, "changed since the owner answered"), contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)

    def test_fold_preserves_the_sources_final_stand_record(self):
        original = ("# Source\n\n- **D1 — Which records stay?**\n  - A — keep them\n  - B — remove them\n\n"
                    "  Reversible: no\n\n  ➤ Recommended: A\n\n  ➤ Answer: A\n\n"
                    "> **Applied.** Stood 2026-12-01: no objection by Sam — A\n")
        target = self.top / "docs/source.md"
        target.write_text(original)
        self.save("source stood", agent=True)
        self.add(source="docs/source.md#D1")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        lines, items, _ = k.parse(target.read_text())
        self.assertEqual(k.stood_answer(items[0], lines)[0], "stood")
        self.assertIn("Stop answer", target.read_text())
        self.assertEqual(items[0]["answer"], "A")

    def test_no_design_can_fold_to_a_new_todo_record(self):
        (self.top / "TODO.md").unlink()
        self.save("no TODO file")
        self.add(source="TODO.md")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        self.assertIn("remove the old data", (self.top / "TODO.md").read_text())

    def test_handover_failure_is_named_without_losing_the_stop(self):
        with patch.object(k, "line", side_effect=ValueError("bad page state")):
            rc, line, _ = s.handover(k, self.doc)
        self.assertEqual(rc, 1)
        self.assertIn("stop doc: no course", line)
        def broken(_):
            raise k.Stop("bad branch state")
        with patch.object(af, "last_reply", return_value="answer D1"), \
                patch.object(af.common, "ending", return_value=("waiting", "answer D1", None)), \
                patch.object(af.common, "tool", return_value="keel"), patch.object(af.common, "load_source", return_value=NS(landing_briefs=broken)):
            self.assertIn("stop doc: no course", af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"))

    def test_unapplied_answer_stays_and_answered_doc_holds_landing(self):
        self.add()
        self.answer(applied=False)
        with self.assertRaisesRegex(k.Stop, "Applied"):
            s.fold(k, self.doc)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 1)

    def test_curation_folds_answer_into_source_and_removes_ask(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text().replace("Which data loss is acceptable?", "Which data loss is acceptable? (clarified)"))
        self.save("display title clarified", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(s.fold(k, self.doc), 0)
        self.assertFalse(self.doc.exists())
        source = (self.top / "docs/source.md").read_text()
        self.assertIn("remove the old data", source)
        self.assertIn("Keep this.", source)
        self.assertLess(source.index("Stop answer"), source.index("## Notes"))
        self.save("fold", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 0)

    @contextlib.contextmanager
    def second_host_deploy(self, reply, refusal=None, live_name=None):
        calls, pins = [], {}
        live = "1a2b3c4d5e6f"
        self.listed = []
        # Spacesheep 1.44.0 liveElsewhere(), with synthetic space, session, host and folder.
        refusal = refusal or ("✗ The live version (%s) was published by another claude-code session on buildbox, "
                              "and this folder has no version of page to build on, so nothing was uploaded or deployed. "
                              "Pull it first with `spacesheep read page -o <dir>` and merge your changes into that folder, "
                              "then deploy from it; or re-run with --base <sha> (the version your files came from) to "
                              "merge onto it; or with --replace (the same as --base latest) to replace it, erasing what "
                              "was published there: spacesheep deploy fixture --space page --replace" % live)
        def run(cmd, **kwargs):
            if cmd[0] != "fake-space":
                return real_run(cmd, **kwargs)
            if cmd[1:3] == ["call", "list_versions"]:
                # The live version's name, `<branch>@<sha7>` as keel writes it; by default this host's own commit.
                self.listed.append(json.loads(kwargs["input"]))
                name = live_name if live_name is not None else "claude/test/2026-12-13-demo@" + self.git("rev-parse", "--short=7", "HEAD")
                rows = {"versions": [{"sha": live + "0" * 28, "version_name": name}]}
                return NS(returncode=0, stdout=json.dumps({"content": [{"type": "text", "text": json.dumps(rows)}]}), stderr="")
            calls.append((cmd, kwargs))
            if cmd[1] == "deploy":
                return NS(returncode=1, stdout="{}", stderr=refusal)
            return NS(returncode=0, stdout=json.dumps(reply), stderr="")
        def update(key, fn):
            pins[key] = fn(pins.get(key, {}))
            return pins[key]
        self.add()
        key = "repo@claude/test/2026-12-13-demo:docs/handoff/2026-12-13-demo-ask.md"
        pins[key] = {"space": "page"}
        real_run = subprocess.run
        with contextlib.ExitStack() as stack:
            for name, value in {"pins": lambda: pins, "update_pin": update, "sheep_bin": lambda: "fake-space",
                                "never_mirrored": lambda *a: None, "adopt_page": lambda *a, **kw: None,
                                "sheep_page": lambda *a, **kw: ("<html>new page</html>", {"ss": {}}),
                                "sheep_book": lambda *a, **kw: None, "page_current": lambda *a: False,
                                "page_dir": lambda *a: self.top / "page-cache",
                                "carry_anchors": lambda *a, **kw: ({}, [], None)}.items():
                stack.enter_context(patch.object(k, name, value))
            stack.enter_context(patch.object(subprocess, "run", run))
            yield calls, pins, key

    def test_second_host_builds_on_live_parent_once(self):
        payload = {"uuid": "page", "url": "https://example.invalid/page", "is_update": True}
        # `spacesheep call deploy --json` prints tools.render().json, retaining the MCP content array.
        reply = {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
        with self.second_host_deploy(reply) as (calls, pins, key):
            url, _, deployed = k.sheep(self.doc)
        self.assertTrue(deployed)
        self.assertEqual(url, "https://example.invalid/page")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][0][1:4], ["call", "deploy", "-"])
        payload = json.loads(calls[1][1]["input"])
        self.assertEqual(payload["parent"], "1a2b3c4d5e6f")
        self.assertEqual(payload["uuid"], "page")
        self.assertEqual(payload["files"][0]["content"], "<html>new page</html>")
        self.assertEqual(pins[key]["space"], "page")
        self.assertEqual(pins[key]["url"], url)

    def test_second_host_never_builds_on_a_newer_live_version(self):
        # Host A deployed a commit this host lacks (or one past it): building on it would show older text.
        (self.top / "TODO.md").write_text("# TODO\n\nA later edit on the other host.\n")
        self.save("newer on the other host", agent=True)
        newer = self.git("rev-parse", "--short=7", "HEAD")
        self.git("reset", "-q", "--hard", "HEAD~1")
        for name in ("claude/test/2026-12-13-demo@" + newer, "claude/test/2026-12-13-demo@0123abc", "Deploy from CLI"):
            with self.subTest(name=name), self.second_host_deploy({}, live_name=name) as (calls, pins, key):
                with self.assertRaisesRegex(k.Stop, "deploy failed"):
                    k.sheep(self.doc)
                self.assertEqual(len(calls), 1, "no retry onto a version this checkout does not hold")
                # two reads: a pin with no version recorded asks for the newest before the deploy (keel-two-roads),
                # and the no_base refusal asks for the version it names
                self.assertEqual(self.listed, [{"uuid": "page"}] * 2)
                self.assertEqual(pins[key], {"space": "page"})

    def test_second_host_builds_on_an_older_live_version(self):
        older = self.git("rev-parse", "--short=7", "HEAD")
        payload = {"uuid": "page", "url": "https://example.invalid/page", "is_update": True}
        reply = {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
        with self.second_host_deploy(reply, live_name="claude/test/2026-12-13-demo@" + older) as (calls, pins, key):
            url, _, deployed = k.sheep(self.doc)
        self.assertTrue(deployed)
        self.assertEqual(len(calls), 2)

    def test_second_host_rejects_mcp_error_before_updating_the_pin(self):
        # Even success-shaped content may not override the envelope's refusal.
        reply = {"content": [{"type": "text", "text": json.dumps({
            "uuid": "page", "url": "https://example.invalid/page", "is_update": True})}], "isError": True}
        with self.second_host_deploy(reply) as (calls, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy refused"):
                k.sheep(self.doc)
            self.assertEqual(len(calls), 2)
            self.assertEqual(pins[key], {"space": "page"})

    def test_second_host_rejects_an_unreadable_mcp_payload_without_updating_the_pin(self):
        with self.second_host_deploy({"content": [{"type": "text", "text": "not JSON"}]}) as (calls, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
            self.assertEqual(len(calls), 2)
            self.assertEqual(pins[key], {"space": "page"})

    def test_live_parent_keeps_legacy_no_base_and_refuses_ordinary_conflicts(self):
        prefix = "The live version (1a2b3c4d5e6f) was published by another session, "
        for clause in ("this save names no parent", "no_base", "this folder has no version of this page to build on"):
            with self.subTest(clause=clause):
                self.assertEqual(s.live_parent(NS(returncode=1, stderr=prefix + clause), {}), "1a2b3c4d5e6f")
        for refusal in ("conflict: stale parent", prefix + "the named parent is stale", "this folder has no version to build on"):
            with self.subTest(refusal=refusal):
                self.assertIsNone(s.live_parent(NS(returncode=1, stderr=refusal), {}))
        self.assertEqual(s.deploy_reply(k, {"uuid": "page", "url": "https://example.invalid/page"}),
                         {"uuid": "page", "url": "https://example.invalid/page"})

    def test_second_host_never_retries_an_ordinary_parent_conflict(self):
        refusal = ("✗ The live version (1a2b3c4d5e6f) was published by another session, "
                   "and the named parent is stale; conflict")
        with self.second_host_deploy({}, refusal) as (calls, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
            self.assertEqual(len(calls), 1)
            self.assertEqual(pins[key], {"space": "page"})

    # keel-two-roads: the whole page by the CLI, the answers by create_version's replacements; each publish records the
    # version it made, and the next whole deploy builds on it (--base) rather than on the CLI folder's own older base
    URL = "https://example.invalid/page"
    PAGE = "<html>\n" + "".join("<p>line %d</p>\n" % i for i in range(60)) + "</html>\n"

    @contextlib.contextmanager
    def two_roads(self, deploy, rows=(), pin=None, created=None, pages=None):
        """k.sheep with a stub CLI whose deploy answers DEPLOY(cmd) as (rc, body, stderr) and whose list_versions lists
        ROWS, and a stub MCP whose create_version answers CREATED. Yields (deploys, listed, mcp calls, pins, key);
        self.events holds "read" and "carry" in the order they ran."""
        deploys, listed, mcp, pins = [], [], [], {}
        self.events = []
        pages = iter(pages or [self.PAGE] * 9)
        real_run = subprocess.run

        def run(cmd, **kwargs):
            if cmd[0] != "fake-space":
                return real_run(cmd, **kwargs)
            if cmd[1:3] == ["call", "list_versions"]:
                listed.append(json.loads(kwargs["input"]))
                self.events.append("read")
                text = json.dumps({"versions": list(rows)})
                return NS(returncode=0, stdout=json.dumps({"content": [{"type": "text", "text": text}]}), stderr="")
            deploys.append(cmd)
            rc, body, err = deploy(cmd)
            return NS(returncode=rc, stdout=json.dumps(body), stderr=err)

        class Mcp:
            def __init__(self, *a, **kw):
                pass

            def call(self, name, args):
                mcp.append((name, args))
                return dict(created or {"ok": True})

        def carry(*a, **kw):
            self.events.append("carry")
            return {}, [], None

        def update(key, fn):
            pins[key] = fn(pins.get(key, {}))
            return pins[key]
        self.add()
        key = "repo@%s:docs/handoff/2026-12-13-demo-ask.md" % self.git("rev-parse", "--abbrev-ref", "HEAD")
        pins[key] = dict(pin or {"space": "page", "url": self.URL})
        with contextlib.ExitStack() as stack:
            for name, value in {"pins": lambda: pins, "update_pin": update, "sheep_bin": lambda: "fake-space",
                                "never_mirrored": lambda *a: None, "adopt_page": lambda *a, **kw: None,
                                "sheep_page": lambda *a, **kw: (next(pages), {"ss": {}}),
                                "sheep_book": lambda *a, **kw: None, "page_current": lambda *a: False,
                                "page_dir": lambda *a: self.top / "page-cache", "sheep_key": lambda: "key",
                                "Mcp": Mcp, "carry_anchors": carry}.items():
                stack.enter_context(patch.object(k, name, value))
            stack.enter_context(patch.object(subprocess, "run", run))
            with contextlib.redirect_stderr(io.StringIO()):
                yield deploys, listed, mcp, pins, key

    def own_row(self, vid, commit=None, field="name"):
        return {"sha": vid, field: "claude/test/2026-12-13-demo@" + (commit or self.git("rev-parse", "--short=7", "HEAD")),
                "latest": True}

    def ok_deploy(self, made):
        made = iter(made)
        return lambda cmd: (0, {"uuid": "page", "url": self.URL, "sha": next(made), "is_update": True}, "")

    ANSWERED = PAGE.replace("<p>line 30</p>", "<p>line 30, answered</p>")
    WHOLE = PAGE.replace("line", "row")

    def test_whole_deploy_after_an_answers_version_builds_on_it(self):
        with self.two_roads(self.ok_deploy(["w1", "w2"]), rows=[self.own_row("newest1")],
                            created={"ok": True, "version": {"id": "ans1"}, "outcome": "saved"},
                            pages=[self.PAGE, self.ANSWERED, self.WHOLE]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
            self.assertEqual(pins[key].get("version"), {"space": "page", "id": "w1"}, "a whole deploy records its version")
            k.sheep(self.doc)
            self.assertEqual(len(deploys), 1, "the answers went by create_version alone")
            self.assertEqual([(n, "replacements" in a, a.get("parent")) for n, a in mcp], [("create_version", True, "w1")],
                             "laid on the recorded version")
            self.assertEqual(pins[key].get("version"), {"space": "page", "id": "ans1"})
            k.sheep(self.doc)
            self.assertEqual(deploys[1][-2:], ["--base", "ans1"], "the whole deploy builds on the answers version")
            self.assertEqual(len(listed), 1, "a recorded version needs no read")

    def test_with_no_record_the_answers_road_declines_and_the_whole_page_goes(self):
        # no record: replacements would go onto whatever is live (maybe another host's newer page) as a version named
        # this host's commit, which the no-record read would then take as its own (helm's board rule: data alone only
        # on a recorded version)
        with self.two_roads(self.ok_deploy(["w1", "w2"]), rows=[self.own_row("live1")],
                            created={"ok": True, "version": {"id": "ans1"}, "outcome": "saved"},
                            pages=[self.PAGE, self.ANSWERED]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
            pins[key].pop("version")
            k.sheep(self.doc)
        self.assertEqual(mcp, [], "no create_version")
        self.assertEqual(len(deploys), 2, "the whole page went")
        self.assertEqual(deploys[1][-2:], ["--base", "live1"], "…on the newest version, read with no record")
        self.assertEqual(pins[key]["version"], {"space": "page", "id": "w2"})

    def test_a_merged_publish_drops_the_record_and_the_next_deploy_builds_on_the_newest(self):
        # the CLI keeps the version a merge was built on (or holds the folder), so a deploy with no --base is refused as
        # the real one would be: the next deploy must read the newest and name it
        clash = ("✗ index.html: changed on both sides (lines 3)\n"
                 "To publish yours over the live version, erasing the changes made there: spacesheep deploy x --replace")
        for first, created in (({"sha": "m1", "merged": {"base_sha": "w0"}}, None),
                               ({"sha": "w1"}, {"ok": True, "version": {"id": "ans1"}, "outcome": "rebased"})):
            answers = created is not None
            with self.subTest(answers=answers):
                replies = iter([first, {"sha": "w2"}])

                def deploy(cmd):
                    if "--space" in cmd and "--base" not in cmd:
                        return 1, {}, clash
                    return 0, dict(next(replies), uuid="page", url=self.URL, is_update=True), ""
                pages = [self.PAGE, self.ANSWERED, self.WHOLE] if answers else [self.PAGE, self.WHOLE]
                with self.two_roads(deploy, rows=[self.own_row("newest1")], created=created,
                                    pages=pages) as (deploys, listed, mcp, pins, key):
                    k.sheep(self.doc)
                    if answers:
                        k.sheep(self.doc)
                        self.assertEqual([a.get("parent") for n, a in mcp], ["w1"])
                    self.assertNotIn("version", pins[key], "a merged, rebased or replayed publish records nothing")
                    self.events.clear()
                    k.sheep(self.doc, deadline=time.time() + 20)
                    self.assertEqual(deploys[-1][-2:], ["--base", "newest1"], "the next deploy builds on the newest")
                    self.assertEqual(pins[key]["version"], {"space": "page", "id": "w2"})
                    if answers:
                        self.assertEqual(self.events, ["read", "carry"],
                                         "after an answers version recorded none of, the hook reads before the carry")

    def test_no_record_builds_on_the_newest_version_only_when_it_is_this_commit_or_older(self):
        for field in ("name", "label"):
            with self.subTest(field=field), self.two_roads(self.ok_deploy(["w1"]), rows=[self.own_row("live1", field=field)]) \
                    as (deploys, listed, mcp, pins, key):
                k.sheep(self.doc)
            self.assertEqual(deploys[0][-2:], ["--base", "live1"], "an answers version from before the record is laid over")
            self.assertEqual(pins[key]["version"], {"space": "page", "id": "w1"})
        with self.two_roads(self.ok_deploy(["w1"]), rows=[self.own_row("live1", "0123abc")]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
        self.assertNotIn("--base", deploys[0], "another host's newer commit is never laid over: the deploy goes as before")
        self.assertEqual(len(listed), 1)

    def test_a_refused_base_goes_once_over_the_newest_version(self):
        clash = ("✗ The server could not lay your files on the version named:\nindex.html: changed on both sides (lines 4)\n"
                 "To publish yours over the live version, erasing the changes made there: spacesheep deploy x --replace")
        def deploy(cmd):
            if cmd[-2:] == ["--base", "old1"] or cmd[-2:] == ["--base", "live1"] and refuse_again:
                return 1, {}, clash
            return 0, {"uuid": "page", "url": self.URL, "sha": "w2", "is_update": True}, ""
        pin = {"space": "page", "url": self.URL, "version": {"space": "page", "id": "old1"}}
        refuse_again = False
        with self.two_roads(deploy, rows=[self.own_row("live1")], pin=pin) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
        self.assertEqual([c[-2:] for c in deploys], [["--base", "old1"], ["--base", "live1"]])
        self.assertEqual(pins[key]["version"], {"space": "page", "id": "w2"})
        refuse_again = True
        with self.two_roads(deploy, rows=[self.own_row("live1")], pin=pin) as (deploys, listed, mcp, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
        self.assertEqual(len(deploys), 2, "once, never a loop")
        self.assertNotIn("version", pins[key], "the spent record is dropped")
        refuse_again = False
        with self.two_roads(deploy, rows=[self.own_row("live1", "0123abc")], pin=pin) as (deploys, listed, mcp, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
        self.assertEqual(len(deploys), 1, "a newest version this checkout does not hold: the refusal stands")
        self.assertNotIn("version", pins[key])
        # in the hook the 20 s never hold the retry: the record is dropped, and the next deploy reads the newest
        with self.two_roads(deploy, rows=[self.own_row("live1")], pin=pin) as (deploys, listed, mcp, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc, deadline=time.time() + 20)
            self.assertEqual((len(deploys), listed), (1, []))
            self.assertNotIn("version", pins[key])
            k.sheep(self.doc, deadline=time.time() + 20)
            self.assertEqual(deploys[-1][-2:], ["--base", "live1"], "the next hook deploy takes the no-record road")

    def test_the_answers_label_keeps_its_sha_on_a_long_branch(self):
        self.git("checkout", "-q", "-b", "claude/test/2026-12-13-" + "a-very-long-topic-" * 3)
        with self.two_roads(self.ok_deploy(["w1"]), created={"ok": True, "version": {"id": "ans1"}, "outcome": "saved"},
                            pages=[self.PAGE, self.ANSWERED]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
            k.sheep(self.doc)
        label = mcp[0][1]["label"]
        self.assertLessEqual(len(label), 80)
        self.assertTrue(label.endswith("@" + self.git("rev-parse", "--short=7", "HEAD")), label)

    def test_sheep_check_reads_the_newest_versions_label(self):
        self.add()
        head = self.git("rev-parse", "HEAD")
        key = "repo@claude/test/2026-12-13-demo:docs/handoff/2026-12-13-demo-ask.md"
        rows = {"versions": [{"id": "v1", "label": "claude/test/2026-12-13-demo@" + head[:7]}]}
        real_run = subprocess.run
        run = lambda cmd, **kw: NS(returncode=0, stdout=json.dumps(rows), stderr="") if cmd[0] == "fake-space" \
            else real_run(cmd, **kw)
        with patch.object(k, "pins", lambda: {key: {"space": "page", "url": self.URL}}), \
                patch.object(k, "sheep_bin", lambda: "fake-space"), patch.object(subprocess, "run", run):
            _, said = k.sheep_check(self.doc)
        self.assertIn("from the page's newest version", said)

    def test_saved_version_names_only_a_version_saved_as_sent(self):
        self.assertEqual(s.saved_version({"uuid": "page", "sha": "w1"}), "w1")
        self.assertEqual(s.saved_version({"ok": True, "version": {"id": "v1"}, "outcome": "saved"}), "v1")
        for res in ({"sha": "w1", "merged": {}}, {"sha": "w1", "outcome": "rebased"}, {"version": {"id": "v1"}, "merged": True},
                    {"ok": True}, None):
            with self.subTest(res=res):
                self.assertIsNone(s.saved_version(res))

    def test_stop_comment_keeps_the_course_line_outside_the_quote_cap(self):
        t = NS(branch="claude/test/demo", primary=str(self.top), path=str(self.top), tip="a" * 40)
        st = dict(session="test", by="handed", rule="E", started="today", stop_line=LINE)
        with patch.object(af, "slug", return_value="test/repo"), patch.object(af.common, "find_pr", return_value={"number": 7}), \
                patch.object(af, "post_comment", side_effect=lambda s, pr, body: body):
            body = af.comment(t, st, "stopped", "G4", ["⚠ step 4 " + "evidence " * 1000])
        self.assertIn(LINE, body)
        detail = af.record_line("today", "stopped", t.branch, "G4", 7, "ask — " + LINE)
        self.assertIn(LINE, detail)

    def test_stopped_owner_question_hands_over_the_committed_doc(self):
        self.add()
        reply = af.common.WAITING_PREFIX + "answer D1 in %s" % self.doc.name
        tool, load = af.common.tool, af.common.load_source
        with patch.object(af, "last_reply", return_value=reply), \
                patch.object(af.common, "tool", side_effect=lambda n: str(KEEL) if n == "keel" else tool(n)), \
                patch.object(af.common, "load_source", side_effect=lambda n, p: k if n == "autofinish_stop_keel" else load(n, p)), \
                patch.object(af, "stop_handover", side_effect=lambda kp, t, st, p: LINE) as handed:
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), LINE)
        self.assertEqual(handed.call_args[0][3], self.doc)

    def test_handover_runs_as_the_stopped_session_under_a_deadline(self):
        # review r2: the waiter inherits its launcher's session id, and record() runs this before `ended` is written
        stub = Path(self.scratch.name) / "keel-stub"
        stub.write_text("#!/bin/sh\n[ \"$STUB_SLEEP\" ] && sleep 5\necho \"[course](x) | $1 $2 $3 | $CLAUDE_CODE_SESSION_ID\"\n")
        stub.chmod(0o755)
        t = NS(path=str(self.top))
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "launcher"}):
            got = af.stop_handover(str(stub), t, {"session": "stopped-run"}, self.doc)
            self.assertEqual(got, "[course](x) | stop line %s | stopped-run" % self.doc)
            self.assertEqual(af.stop_handover(str(stub), t, {}, self.doc), "[course](x) | stop line %s |" % self.doc)
            with patch.dict(os.environ, {"STUB_SLEEP": "1"}), patch.object(af, "STOP_LINE_TIMEOUT", 1):
                self.assertIn("stop doc: no course — keel stop line timed out", af.stop_handover(str(stub), t, {}, self.doc))
        stub.write_text("#!/bin/sh\nexit 3\n")
        self.assertEqual(af.stop_handover(str(stub), t, {}, self.doc), "stop doc: no course — keel stop line exit 3")

    def test_relayed_owner_question_still_hands_over_the_doc(self):
        self.add()
        reply = "⏳ RELAYED TO the skipper — D1 in %s" % self.doc.name
        self.assertEqual(af.common.ending(reply)[0], "relayed")
        tool, load = af.common.tool, af.common.load_source
        with patch.object(af, "last_reply", return_value=reply), \
                patch.object(af.common, "tool", side_effect=lambda n: str(KEEL) if n == "keel" else tool(n)), \
                patch.object(af.common, "load_source", side_effect=lambda n, p: k if n == "autofinish_stop_keel" else load(n, p)), \
                patch.object(af, "stop_handover", side_effect=lambda kp, t, st, p: LINE):
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), LINE)

    def test_a_stop_asking_no_d_item_owes_no_doc(self):
        self.add()
        self.answer()
        for reply in (af.common.WAITING_PREFIX + "tap merge on the PR",
                      "## Do this now\n\n```\nls\n```\n\n" + af.common.WAITING_PREFIX + "run the line above"):
            with self.subTest(reply=reply[:30]), patch.object(af, "last_reply", return_value=reply), \
                    patch.object(af.common, "tool") as tool:
                self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), "")
            tool.assert_not_called()

    def test_an_answered_older_stop_doc_is_not_handed_over_again(self):
        self.add()
        self.answer()
        tool, load = af.common.tool, af.common.load_source
        got = {}
        # a stop naming its doc (a design doc's G4 item, a cap park's brief) hands that doc over itself: no "no course"
        # line beside it (review r3); a stop naming no doc at all still gets one
        for said in ("answer D1 in docs/plan.md", "answer D1"):
            with patch.object(af, "last_reply", return_value=af.common.WAITING_PREFIX + said), \
                    patch.object(af.common, "tool", side_effect=lambda n: str(KEEL) if n == "keel" else tool(n)), \
                    patch.object(af.common, "load_source", side_effect=lambda n, p: k if n == "autofinish_stop_keel" else load(n, p)), \
                    patch.object(af, "stop_handover") as line:
                got[said] = af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped")
            line.assert_not_called()
        self.assertEqual(got["answer D1 in docs/plan.md"], "")
        self.assertIn("left no committed Stop-Doc", got["answer D1"])

    def test_an_unanswered_stop_doc_is_the_owners_hold_not_a_wait(self):
        self.add()
        with patch.object(af, "base_of", return_value="main"):
            for mark in (False, True):
                steps, refusal = af.open_steps(NS(MEMO=str(KEEL)), NS(path=self.top), mark=mark)
                self.assertEqual(steps, [])
                self.assertTrue(str(refusal).startswith("stop doc:"), refusal)
                self.assertEqual(refusal.rc, af.DEAD_ROAD_RC)

    def test_dispatch_wait_asks_no_owner_question(self):
        reply = af.common.WAITING_PREFIX + "the next step waits for a run to end"
        with patch.object(af, "last_reply", return_value=reply), patch.object(af.common, "tool") as tool:
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), "")
        tool.assert_not_called()

    def test_cap_question_links_its_step_and_preserves_earlier_feedback(self):
        br = k._common().load_source("stop_cap_question", str(BR))
        br._KEEL[:] = [k]
        text = "# Brief\nSteps: S1 of docs/source.md\n\n## Open feedback\n\nKeep the owner's words.\n"
        item = br.park_item(1, "demo", 2, "the cap is spent")
        result = br.park_stop_text(self.top, self.doc, text, "## Cap stop\n\n", "## D-list\n\n", "D1", item)
        self.assertIn("Stop-Source: D1 docs/source.md#S1", result)
        self.assertIn("[docs/source.md#S1](<../source.md#S1>)", result)
        self.assertLess(result.index("- **D1"), result.index("## Open feedback"))
        self.assertEqual(result.count("Keep the owner's words."), 1)
        with patch.object(br, "keel", side_effect=k.Stop("no peer")):
            self.assertIn("stop doc: no course", br.park_handover(self.doc)[1])

    # Review r3's cases.
    def test_second_question_leaves_the_first_unanswered(self):
        self.add()
        self.add(source="TODO.md")
        items = k.parse(self.doc.read_text())[1]
        self.assertEqual([it["id"] for it in items], ["D1", "D2"])
        # an empty box reads as no pick at all (None); before review r3, D1 read `Stop-Source: D2 …` as its answer
        self.assertEqual([k.item_pick_of(it)[0] for it in items], [None, None])
        self.assertEqual(s.metadata(k, self.doc.read_text()), {"D1": "docs/source.md#S1", "D2": "TODO.md"})
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:", "➤ Answer: B", 1))
        items = k.parse(self.doc.read_text())[1]
        self.assertEqual(k.item_pick_of(items[0]), ("letter", "B"))
        self.assertIsNone(k.item_pick_of(items[1])[0])

    def test_add_refuses_to_mark_a_doc_asking_unsourced_questions(self):
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("# Ask\n\n- **D1 — Which?**\n  - A — one\n  - B — two\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.save("an ask written another way")
        with self.assertRaisesRegex(k.Stop, "no Stop-Source"):
            self.add()
        self.assertNotIn(s.MARK, self.doc.read_text())

    def test_landing_without_a_base_still_judges_the_trees_stop_docs(self):
        self.add()
        self.git("branch", "-m", "main", "trunk")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(k.landing(self.top), 1)
        self.assertIn("stop doc: docs/handoff/2026-12-13-demo-ask.md", out.getvalue())

    def test_fold_through_a_linked_folder_is_judged_not_a_traceback(self):
        self.add()
        link = Path(self.scratch.name) / "linked"
        link.symlink_to(self.top, target_is_directory=True)
        with self.assertRaisesRegex(k.Stop, "D1"):
            s.fold(k, str(link / self.doc.relative_to(self.top)), check_only=True)

    def test_a_fenced_stop_source_is_no_source(self):
        self.add()
        self.doc.write_text(self.doc.read_text() + "\n```\nStop-Source: D1 TODO.md\n```\n")
        self.assertEqual(s.metadata(k, self.doc.read_text()), {"D1": "docs/source.md#S1"})

    # Review r2's cases.
    def test_add_refuses_the_branchs_dispatch_brief(self):
        brief = self.top / "docs/handoff/2026-12-13-demo.md"
        brief.parent.mkdir(parents=True)
        brief.write_text("# Brief\nTask: build it\n")
        self.save("brief")
        self.doc = brief
        a = NS(repo=str(self.top), doc="docs/handoff/2026-12-13-demo.md", source="docs/source.md#S1",
               question="Which?", option=["A=one", "B=two"], recommend="A", why="irreversible")
        with self.assertRaisesRegex(k.Stop, "never the branch's dispatch brief"):
            s.add(k, a)
        self.assertNotIn(s.MARK, brief.read_text())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_add_refuses_an_ask_topics_dispatch_brief(self):
        # review r3: a branch named …-paste-ask has the brief docs/handoff/<date>-paste-ask.md, which the suffix lets by
        # (an unmarked -ask.md under another name still takes a question: test_new_question_goes_before_open_feedback)
        self.git("checkout", "-q", "-b", "claude/test/2026-11-28-paste-ask")
        brief = self.top / "docs/handoff/2026-11-28-paste-ask.md"
        brief.parent.mkdir(parents=True)
        brief.write_text("# Brief\nTask: build it\n")
        self.save("an -ask topic's brief")
        a = NS(repo=str(self.top), doc="docs/handoff/2026-11-28-paste-ask.md", source="docs/source.md#S1",
               question="Which?", option=["A=one", "B=two"], recommend="A", why="irreversible")
        with self.assertRaisesRegex(k.Stop, "never the branch's dispatch brief"):
            s.add(k, a)
        self.assertNotIn(s.MARK, brief.read_text())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_owner_feedback_beside_an_answer_starts_finish_but_holds_the_prune(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text() + "\n## Open feedback\n\nAlso keep a copy of the export.\n")
        self.save("owner answer and feedback")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 0, "settling feedback is the finish's work")
            self.assertEqual(k.landing(self.top, "main"), 1)
        with self.assertRaisesRegex(k.Stop, "open feedback"):
            s.fold(k, self.doc)

    def test_words_on_the_feedback_marker_line_hold_the_prune(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text() + "\nOpen feedback: also keep a copy of the logs\n")
        self.save("owner words on the marker line")
        with self.assertRaisesRegex(k.Stop, "open feedback"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        lines = ["x", "Open feedback: goes below this line."]
        self.assertFalse(s.feedback_words(k, lines, 1), "the template line holds no words")
        for line in ("Open feedback: fix X", "**Open feedback:** fix X", "**Open feedback.** fix X", "_Open feedback:_ fix X",
                     "## Open feedback: fix X", "Open feedback goes below this line: fix X"):
            self.assertTrue(k.is_feedback_marker(line), line)
            self.assertTrue(s.feedback_words(k, ["x", line], 1), "words on %r" % line)
        for line in ("## Open feedback", "**Open feedback.** Anything the decisions miss goes here.", "Open feedback",
                     "Open feedback goes below this line.", "_Open feedback_"):
            self.assertFalse(s.feedback_words(k, ["x", line], 1), "a bare marker %r" % line)

    def test_a_fenced_marker_is_no_stop_doc(self):
        lr = k._common().load_source("stop_docs_landingready", str(BR.with_name("landingready.py")))
        brief = self.top / "docs/handoff/2026-12-13-demo.md"
        brief.parent.mkdir(parents=True)
        text = "# Brief\nTask: document stop docs\n\n```text\nStop-Doc: yes\nStop-Source: D1 docs/source.md#S1\n```\n"
        brief.write_text(text)
        self.save("a brief quoting the marker")
        self.assertFalse(s.marked(k, text))
        self.assertFalse(lr.stop_marked(text))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 0)
            self.assertEqual(k.landing(self.top, "main", startup=True), 0)
        self.assertTrue(lr.stop_marked(text.replace("```text\n", "")))
        self.assertTrue(s.marked(k, text.replace("```text\n", "")))

    def test_the_startup_hold_names_its_reason(self):
        self.add()
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:", "➤ Answer: B, but keep one backup first"))
        self.save("owner free text")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(k.landing(self.top, "main", startup=True), 1)
        self.assertIn("stop doc: docs/handoff/2026-12-13-demo-ask.md — D1 needs the owner's listed pick", out.getvalue())

    def test_a_note_under_the_letter_stays_inside_the_quoted_record(self):
        self.add()
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:", "➤ Answer: B\n\n  thanks, go ahead")
                            + "\n> **Applied.** Built on B.\n")
        self.save("owner answer with a note")
        self.assertEqual(k.item_pick_of(k.parse(self.doc.read_text())[1][0])[0], "letter")
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        notes = [l for l in (self.top / "docs/source.md").read_text().splitlines() if "Stop answer" in l or "thanks" in l]
        self.assertEqual(len(notes), 1, notes)
        self.assertTrue(notes[0].startswith("> **Stop answer") and "B thanks, go ahead" in notes[0], notes)

    def test_the_answer_lands_above_a_lead_form_feedback_section(self):
        target = self.top / "docs/source.md"
        target.write_text("# Source\n\n- **D1 — Which records stay?**\n  - A — keep them\n  - B — remove them\n\n"
                          "  Reversible: no\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n"
                          "**Open feedback.** Anything the decisions miss goes here.\n\nOwner words here.\n")
        self.save("source with lead feedback", agent=True)
        self.add(source="docs/source.md#D1")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        result = target.read_text()
        self.assertLess(result.index("Stop answer"), result.index("**Open feedback.**"))

    def test_a_marker_above_the_d_list_neither_misplaces_nor_holds_the_fold(self):
        self.add()
        text = self.doc.read_text()
        self.doc.write_text(text.replace("Stop-Source: D1", "Open feedback: thread note from earlier\n\nStop-Source: D1"))
        self.save("a reply-thread marker above the items")
        self.add()
        text = self.doc.read_text()
        self.assertLess(text.index("- **D1"), text.index("- **D2"))
        self.assertIsNone(s.feedback_at(k, text), "a marker with items under it is no feedback section")
        self.assertFalse(s.feedback_words(k, text.split("\n"), s.feedback_at(k, text)))


unittest.main()

#!/usr/bin/env python3
"""Portable proposer cases: the probe's 14 invented ideas, a model stand-in, no network."""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]


class ProposeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        for name in ("cfg", "user", "notes", "in", "archive", "projects"):
            (cls.root / name).mkdir()
        config = cls.root / "sparks.json"
        config.write_text(json.dumps(dict(inbox=str(cls.root / "in"), notes=str(cls.root / "notes"),
            archive=str(cls.root / "archive"), split="topics", commit=False,
            projects=str(cls.root / "projects"), repos=str(cls.root / "repos.json"),
            state=str(cls.root / "state.json"), log=str(cls.root / "sparks.log"))))
        (cls.root / "repos.json").write_text(json.dumps({"repos": {
            "harbor-app": {}, "harbor-site": {}, "ops-notes": {}}}))
        for name in ("harbor-app", "harbor-site", "ops-notes"):
            (cls.root / "projects" / name / ".git").mkdir(parents=True)
        cls.stub = cls.root / "model"
        cls.stub.write_text("#!" + sys.executable + "\nimport json, os, sys\nfrom pathlib import Path\n"
            "p = Path(os.environ['PROPOSE_CAPTURE'])\n"
            "p.write_text(json.dumps(sys.argv[1:]))\n"
            "print(Path(os.environ['PROPOSE_REPLY']).read_text())\n")
        cls.stub.chmod(0o755)
        cls.table = cls.root / "table.json"
        cls.reply = cls.root / "reply.json"
        cls.capture = cls.root / "capture.json"
        env = patch.dict(os.environ, dict(HOME=str(cls.root / "user"), REGATTA_CONFIG=str(cls.root / "cfg"),
            SPARKS_CONFIG=str(config), GATE_TABLE=str(cls.table), CLAUDE_BIN=str(cls.stub),
            SPARKS_ACCOUNT="", PROPOSE_CAPTURE=str(cls.capture), PROPOSE_REPLY=str(cls.reply),
            PATH=os.environ.get("PATH", os.defpath),
            **({"TZ": os.environ["TZ"]} if "TZ" in os.environ else {})), clear=True)   # check.sh's midday, or two zones meet here
        env.start()
        cls.addClassCleanup(env.stop)
        bytecode = patch("sys.dont_write_bytecode", True)
        bytecode.start()
        cls.addClassCleanup(bytecode.stop)
        loader = importlib.machinery.SourceFileLoader("sparks_propose_test", str(BASE / "bin" / "sparks"))
        cls.sp = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        sys.modules[loader.name] = cls.sp
        loader.exec_module(cls.sp)
        cls.lib = cls.sp.proposelib
        cls.repos = cls.sp.candidates()

    def setUp(self):
        self.table.write_text(json.dumps({"sites": {"sparks.propose": {
            "kind": "generate", "provider": "claude", "model": "haiku", "when_off": "skip"}}}))
        self.capture.unlink(missing_ok=True)
        for p in (self.root / "notes").glob("*.md"):
            p.unlink()

    @staticmethod
    def answer(**changes):
        return dict(dict(kind="code", home="harbor-app", size="s", held=[]), **changes)

    def propose(self, note="Add CSV export.", answer=None):
        self.reply.write_text(json.dumps(self.answer() if answer is None else answer))
        return self.lib.propose(note, self.repos, env=self.sp.claude_env)

    def test_probe_14_through_stub(self):
        ideas = json.loads((BASE / "tests" / "fixtures" / "propose-ideas.json").read_text())
        self.assertEqual(len(ideas), 14)
        for idea in ideas:
            with self.subTest(id=idea["id"]):
                kind = idea["kind"][0]
                held = sorted(idea.get("held", []))  # the fixture's own answer: the floor adds, never voids
                value = self.answer(kind=kind, home=idea["home"], size="s" if kind == "code" else None,
                                    held=held)
                proposal = self.propose(idea["words"], value)
                held = sorted(set(held) | self.lib.held_floor(idea["words"]))
                if kind == "none":
                    self.assertIsNone(proposal)
                else:
                    self.assertIsNotNone(proposal)
                    self.assertEqual(proposal["held"], held)
                    self.assertEqual(proposal["kind"], kind)
                    self.assertEqual(proposal["home"], idea["home"])
                    self.assertEqual(proposal["pick"], proposal["ways"][0]["id"])
                    self.assertEqual(proposal["ways"][0]["owner_steps"], sorted(held))
        args = json.loads(self.capture.read_text())
        for flag in ("--tools", "--allowedTools"):
            self.assertEqual(args[args.index(flag) + 1], "")
        self.assertIn("--strict-mcp-config", args)
        self.assertIn("disableAllHooks", " ".join(args))
        self.assertIn("haiku", args)

    def test_bad_fields_void_and_dropped_holds_are_added(self):
        bad = [None, [], "code", {}, self.answer(kind="build"), self.answer(kind=[]),
               self.answer(home="invented"), self.answer(home=[]), self.answer(size=42),
               self.answer(size=[]), self.answer(size="xl"), self.answer(held="send"),
               self.answer(held=[{}]), self.answer(held=["approve"]), self.answer(held=["send", "send"]),
               self.answer(kind="design"), self.answer(pick="approved"), self.answer(ways=[])]
        for value in bad:
            with self.subTest(value=value):
                self.assertIsNone(self.lib.check_proposal(value, "Add export.", self.repos))
        for words, acts in (("Buy it", ["buy"]), ("Send it", ["send"]), ("Delete it", ["delete"]),
                            ("Publish it", ["publish"]), ("Deploy it", ["deploy"]),
                            ("Schedule a call", ["schedule"]), ("Email a report", ["send"]),
                            ("Start emailing customers every week", ["send"]),
                            ("E-mails go out weekly to owners", ["send"]),
                            ("Messages to customers when the berth is free", ["send"]),
                            ("Pay the two invoices from the yard", ["buy"]), ("Cancel both subscriptions", ["buy"]),
                            ("Pay Anna for the rope", ["buy"]), ("Paid ads for the regatta", ["buy"]),
                            ("Make the payment to the marina", ["buy"]),
                            ("Merge it", ["other"]), ("Their approval", ["other"]),
                            ("Buy it and send it, then delete it", ["buy", "send", "delete"])):
            with self.subTest(words=words):
                good = self.answer(kind="task", size=None, held=acts)
                self.assertIsNotNone(self.lib.check_proposal(good, words, self.repos))
                for act in acts:
                    dropped = self.lib.check_proposal(dict(good, held=[h for h in acts if h != act]),
                                                      words, self.repos)
                    self.assertEqual(dropped["held"], sorted(acts))
                    self.assertEqual(dropped["ways"][0]["owner_steps"], sorted(acts))
        for words in ("Build a landing page for the parts box.", "Improve the error message on the login form.",
                      "Add a delete button to the bookings table."):
            with self.subTest(words=words):
                self.assertIsNotNone(self.lib.check_proposal(self.answer(), words, self.repos))

    def test_ways_are_code_owned_by_kind_and_size(self):
        for size in ("docs", "xs", "s", "m", "l", None):
            p = self.propose(answer=self.answer(size=size))
            self.assertEqual(p["pick"], "design" if size in ("l", None) else "build")
        for kind, pick in (("design", "design"), ("venture", "venture"),
                           ("task", "prepare"), ("question", "research")):
            self.assertEqual(self.propose(answer=self.answer(kind=kind, size=None))["pick"], pick)
        self.assertEqual(self.propose(answer=self.answer(home=None))["pick"], "design")

    def test_venture_words_assume_no_buyer(self):
        line = self.lib.PROMPT.split("venture = ", 1)[1].split(";", 1)[0]
        self.assertEqual(line, "something new that others would use or pay for")
        card = " ".join(self.lib.WAYS["venture"])
        self.assertIn("Who is better off, what keeps it going", card)
        for word in ("pays", "business"):
            self.assertNotIn(word, (card + " " + line).lower())

    def test_a_venture_filed_under_the_earlier_words_still_reads(self):
        now = self.lib.check_proposal(self.answer(kind="venture", size=None), "", self.repos)
        old = json.loads(json.dumps(now))
        old["ways"][0]["does"] = "Pain, who pays, alternatives, three names and a verdict"
        self.assertEqual(self.lib.read_proposal(json.dumps(old), "A shared tool library.", self.repos), old)
        for way, words in ((0, "Buy it now"), (1, old["ways"][0]["does"]), (1, None)):
            forged = json.loads(json.dumps(old))
            forged["ways"][way]["does"] = words
            self.assertIsNone(self.lib.read_proposal(json.dumps(forged), "A shared tool library.", self.repos))

    def test_new_keel_rule_cannot_hide_behind_an_existing_match(self):
        keel = self.lib.peer("keel")
        actual = keel.held_class
        words = "Send it under a new held rule."
        with patch.object(keel, "held_class", side_effect=lambda w: "new rule" if w == words else actual(w)):
            self.assertEqual(self.lib.check_proposal(self.answer(held=["send"]), words, self.repos)["held"],
                             ["other", "send"])
            self.assertIsNotNone(self.lib.check_proposal(self.answer(held=["send", "other"]), words, self.repos))

    def test_older_core_without_claude_env(self):
        actual = self.lib.peer
        older = SimpleNamespace(resolve=lambda s: {}, claude_flags=lambda r: [])
        with patch.object(self.lib, "peer", side_effect=lambda n: older if n == "gate" else actual(n)), \
             patch.dict(os.environ, {"CLAUDECODE": "nested"}), \
             patch.object(self.lib.subprocess, "run", return_value=subprocess.CompletedProcess(
                 [], 0, json.dumps(self.answer()), "")) as run:
            self.assertIsNotNone(self.lib.propose("Add CSV export.", self.repos))
            self.assertNotIn("CLAUDECODE", run.call_args.kwargs["env"])

    def test_model_off_failure_timeout_and_bad_json_file_without_proposal(self):
        self.table.write_text(json.dumps({"sites": {"sparks.propose": {
            "kind": "generate", "provider": "off", "when_off": "skip"}}}))
        self.assertIsNone(self.propose())
        self.assertFalse(self.capture.exists())
        self.setUp()
        for wrap in ("```json\n%s\n```", "Here is the JSON:\n%s", "Sorted:\n```\n%s\n```"):
            self.reply.write_text(wrap % json.dumps(self.answer()))
            self.assertEqual(self.lib.propose("Add export.", self.repos)["pick"], "build")
        for raw in ("{}", "```json\n{}\n```", '{"kind":"none","kind":"code"}', "[1]", "x", "[" * 1500,
                    json.dumps(self.answer()) + "\nAlso build a deploy."):
            self.reply.write_text(raw)
            self.assertIsNone(self.lib.propose("Add export.", self.repos))
        for result in (subprocess.CompletedProcess([], 1, "", "failed"),
                       subprocess.TimeoutExpired("model", 120), OSError("no model")):
            kw = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
            with patch.object(self.lib.subprocess, "run", **kw):
                self.assertIsNone(self.propose())

    def test_each_lost_proposal_says_why_and_none_is_silent(self):
        def said(note="Add export.", run=None):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), (patch.object(self.lib.subprocess, "run", return_value=run)
                                                   if run else contextlib.nullcontext()):
                self.assertIsNone(self.lib.propose(note, self.repos))
            return err.getvalue()
        self.assertIn("exit 1: Not logged in",
                      said(run=subprocess.CompletedProcess([], 1, "Not logged in\n", "")))
        lines = said(run=subprocess.CompletedProcess([], 1, "", "one\ntwo\n"))
        self.assertIn("exit 1: one two)", lines)
        self.assertEqual(lines.count("\n"), 1)
        self.assertIn("exit 1: no output", said(run=subprocess.CompletedProcess([], 1, "", "")))
        self.assertIn("over 40000", said("x" * 40001))
        # the owner's section is never sent, so its length costs no proposal
        self.reply.write_text(json.dumps(self.answer()))
        self.assertIsNotNone(self.lib.propose("Add CSV export.\n\n## Your notes\n" + "x" * 41000, self.repos))
        self.reply.write_text(json.dumps(self.answer(home="invented")))
        self.assertIn("reply refused", said())
        self.reply.write_text(json.dumps(self.answer(kind="none", size=None)))
        self.assertEqual(said(), "")

    def test_non_ascii_note_reaches_the_model_unescaped(self):
        self.reply.write_text(json.dumps(self.answer()))
        self.assertIsNotNone(self.lib.propose("Ajouter un résumé à l’écran.", self.repos))
        self.assertIn("résumé à l’écran", " ".join(json.loads(self.capture.read_text())))

    def test_keel_absent_or_broken_never_calls_model(self):
        lookup = self.lib.common.tool
        malformed = self.root / "malformed"
        malformed.write_text("def broken(:\n")
        for broken in (None, self.root / "absent", malformed):
            self.lib.peer.cache_clear()
            with patch.object(self.lib.common, "tool", side_effect=lambda n: broken if n == "keel" else lookup(n)):
                self.assertIsNone(self.propose())
                self.assertIsNone(self.lib.check_proposal(self.answer(), "Add export.", self.repos))
                self.assertFalse(self.capture.exists())
        self.lib.peer.cache_clear()

    def test_bad_projects_do_not_hold_filing_and_off_never_reads_them(self):
        self.reply.write_text(json.dumps(self.answer()))
        with patch.object(self.sp, "candidates", side_effect=AttributeError("bad registry")) as read:
            files = self.sp.file_topics("Export", "## Topics\n### Export\nAdd export.", datetime.datetime.now(), "")
            self.assertNotIn("proposal:", files[0].read_text())
            read.assert_called_once()
            read.reset_mock()
            self.table.write_text(json.dumps({"sites": {"sparks.propose": {
                "kind": "generate", "provider": "off", "when_off": "skip"}}}))
            self.sp.file_topics("Other", "## Topics\n### Other\nAdd export.", datetime.datetime.now(), "")
            read.assert_not_called()

    def test_install_without_keel_files_ideas(self):
        # An actual two-module install: lookup cannot find an in-repo keel by accident.
        self.table.write_text(json.dumps({"sites": {key: {
            "kind": "generate", "provider": "claude", "when_off": "skip"}
            for key in ("sparks.shape", "sparks.propose")}}))
        modules = self.root / "install" / "modules"
        for name in ("regatta", "sextant"):
            shutil.copytree(BASE.parent / name, modules / name, ignore=shutil.ignore_patterns("__pycache__"))
        self.reply.write_text("# Export\n\n## Topics\n### Export\nAdd export.\n")
        env = dict(os.environ, REGATTA_HOME=str(modules.parent))
        script = ("import runpy; s = runpy.run_path(%r); "
                  "assert s['common'].tool('keel') is None; "
                  "assert s['main']() == 0") % str(modules / "sextant" / "bin" / "sparks")
        (self.root / "in" / "idea.txt").write_text("Add export to the reports page.")
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ImportError", result.stderr)
        self.assertEqual(len(list((self.root / "notes").glob("*.md"))), 1)
        self.assertNotIn("proposal:", next((self.root / "notes").glob("*.md")).read_text())

    def test_stamped_card_kick_matches_acts_and_never_sends_words(self):
        from types import SimpleNamespace
        self.reply.write_text(json.dumps(self.answer()))
        when = datetime.datetime.now()
        start = self.sp.startword.format_stamp("reset", "clause", "typed", "board")
        files = self.sp.file_topics("Private export", "## Topics\n### Export\nAdd CSV export.", when,
            "recorded: %s\n" % when.strftime("%Y-%m-%d %H:%M"), "start: " + start + "\n")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.sp.acts([])
        key = json.loads(output.getvalue())[0]["id"]
        run = unittest.mock.Mock(return_value=SimpleNamespace(returncode=0))
        def keys():
            return self.lib.stamped_keys(files, self.sp.front, self.sp.stable_rel, self.sp.startword.parse_stamp)
        self.assertEqual(keys(), [key])
        two = [key, "note-abcdef123456"]
        with patch.object(self.lib.common, "tool", return_value=BASE / "../helm/libexec/helm"), \
                patch.object(self.lib.common, "weekly_host", return_value=("run", "", [])):
            self.assertTrue(self.lib.course_cards(two, run))
            run.assert_called_once()  # one publish, whatever the number of notes
            self.assertEqual(run.call_args.args[0][-4:], ["--only", two[0], "--only", two[1]])
            self.assertNotIn("export", json.dumps(run.call_args.args).lower())
            env = run.call_args.kwargs["env"]
            self.assertIn("SPARKS_CONFIG", os.environ)
            self.assertFalse([k for k in env if k.startswith("SPARKS_")], "helm reads every pool, not this config's")
            self.assertEqual(env["REGATTA_CONFIG"], os.environ["REGATTA_CONFIG"])
            run.return_value.returncode = 1
            self.assertFalse(self.lib.course_cards(two, run))
        run.reset_mock()
        with patch.object(self.lib.common, "tool", return_value=None):
            self.assertFalse(self.lib.course_cards(two, run))
        self.assertTrue(self.lib.course_cards([], run))
        run.assert_not_called()
        files[0].write_text("---\nstatus: new\n---\nJust a note.\n")
        self.assertEqual(keys(), [])

    def test_filed_text_goes_out_whatever_the_card_kick_said(self):
        for keys, ready, want in (([], None, ["text", "commit"]),
                                  (["note-abcdef123456"], True, ["commit", "kick", "text"]),
                                  (["note-abcdef123456"], False, ["commit", "kick", "text · card pending"])):
            order, memo = [], self.root / "in" / "memo.txt"
            memo.write_text("An idea.")
            with self.subTest(ready=ready), patch.object(sys, "argv", ["sparks"]), \
                    patch.dict(self.sp.CFG, dict(voice_memos=False, written=True)), \
                    patch.object(self.sp, "gate_ready", return_value=None), \
                    patch.object(self.sp, "hold_lock", return_value=True), patch.object(self.sp, "save_state"), \
                    patch.object(self.sp, "process", return_value="✓ memo"), \
                    patch.object(self.sp, "filed_message", return_value="text"), \
                    patch.object(self.lib, "stamped_keys", return_value=keys), \
                    patch.object(self.lib, "course_cards", side_effect=lambda *a: order.append("kick") or ready), \
                    patch.object(self.sp, "commit_publish", side_effect=lambda *a, **k: order.append("commit") or []), \
                    patch.object(self.sp, "notify", side_effect=lambda kind, text, *a: order.append(text)), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.sp.main()
            self.assertEqual(order, want)
            memo.unlink()

    def test_filing_and_acts_keep_start_and_proposal(self):
        self.reply.write_text(json.dumps(self.answer()))
        when = datetime.datetime.now()
        start = self.sp.startword.format_stamp("now", "clause", "typed", "board")
        files = self.sp.file_topics("Export", "## Topics\n### Export\nAdd CSV export.", when,
                                   "recorded: %s\n" % when.strftime("%Y-%m-%d %H:%M"), "start: " + start + "\n")
        fm, body = self.sp.front(files[0].read_text())
        self.assertIsNotNone(self.lib.read_proposal(fm["proposal"], body, self.repos))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(self.sp.acts([]), 0)
        item = json.loads(output.getvalue())[0]
        self.assertEqual(item["start"]["road"], "board")
        self.assertEqual(item["proposal"]["pick"], "build")
        forged = dict(item["proposal"], pick="approved")
        self.assertIsNone(self.lib.read_proposal(json.dumps(forged), body, self.repos))
        self.assertIsNone(self.lib.read_proposal("broken", body, self.repos))
        self.table.write_text(json.dumps({"sites": {"sparks.propose": {
            "kind": "generate", "provider": "off", "when_off": "skip"}}}))
        self.capture.unlink()
        files = self.sp.file_topics("Other", "## Topics\n### Other\nAdd PDF export.", when, "")
        self.assertNotIn("proposal:", files[0].read_text())
        self.assertFalse(self.capture.exists())

    def test_release_keeps_private_owner_notes_out_of_model_input_and_checks_their_holds(self):
        rd = self.sp.common.load_source("redactions_private_owner_notes", str(BASE / "bin" / "redactions"))
        when = datetime.datetime.now()
        recorded = when.strftime("%Y-%m-%d %H:%M")
        hidden = "[redacted: person · r7f3ak]"
        owner_notes = "\n## Your notes\n\nEmail the summary to 0123456789.\nPrivate family detail.\n"
        for held in (["publish", "send"], ["publish"]):
            with self.subTest(held=held):
                self.reply.write_text(json.dumps(self.answer()))
                path, = self.sp.file_topics("Export memo", "## Topics\n### Export\nAdd CSV export.\n" + hidden,
                    when, "recorded: %s\n" % recorded)
                filed_hash = self.sp.body_hash(path.read_text())
                path.write_text(path.read_text().split("\n## Your notes", 1)[0] + owner_notes)
                self.assertEqual(self.sp.body_hash(path.read_text()), filed_hash)
                side = self.root / "archive" / "private-notes.txt.redactions.json"
                side.write_text(json.dumps(dict(audio="private-notes.txt", recorded=recorded, released=[],
                    redacted="Add CSV export.\n" + hidden,
                    ids={"r7f3ak": dict(category="person", by="gate", sentence=1, text="Publish the digest.")},
                    notes={path.name: filed_hash})))
                shaped = "# Export memo\n\n## Topics\n### Export\nAdd CSV export. Publish the digest.\n"
                self.reply.write_text(json.dumps(self.answer(held=held)))
                with patch.object(self.sp, "to_note", return_value=(shaped, None)) as shape:
                    self.assertEqual(rd.cmd_release([rd.Rec(self.sp, side)], ["r7f3ak"], False, False), 0)
                args = json.loads(self.capture.read_text())
                prompt = args[args.index("-p") + 1]
                self.assertIn("Publish the digest.", prompt)
                for private in ("0123456789", "Private family detail.", "Email the summary"):
                    self.assertNotIn(private, shape.call_args.args[0])
                    self.assertNotIn(private, prompt)
                fm, body = self.sp.front(path.read_text())
                self.assertTrue(body.endswith(owner_notes))
                # The owner's send joins the proposal's held acts though the model never saw it.
                proposal = self.lib.read_proposal(fm["proposal"], body, self.repos)
                self.assertEqual(proposal["held"], ["publish", "send"])

    def test_release_regenerates_proposals_for_rewritten_and_added_topics(self):
        rd = self.sp.common.load_source("redactions_proposal_release", str(BASE / "bin" / "redactions"))
        when = datetime.datetime.now()
        recorded = when.strftime("%Y-%m-%d %H:%M")
        start = self.sp.startword.format_stamp("now", "clause", "typed", "board")
        hidden = "[redacted: person · r7f3ak]"
        for extra, held in ((False, ["publish", "send"]), (True, ["publish", "send"]), (False, ["send"])):
            with self.subTest(extra=extra, held=held):
                for path in (self.root / "notes").glob("*.md"):
                    path.unlink()
                self.reply.write_text(json.dumps(self.answer(held=["send"])))
                path, = self.sp.file_topics("Export memo", "## Topics\n### Export\nAdd CSV export.\n" + hidden,
                    when, "recorded: %s\naudio: archive/fixture.txt\n" % recorded, "start: " + start + "\n")
                text = path.read_text().split("\n## Your notes", 1)[0] + "\n## Your notes\n\nEmail the summary.\n"
                path.write_text(self.sp.set_front(text, {"tags": '["retained"]'}))
                fm, body = self.sp.front(path.read_text())
                self.assertIsNotNone(self.lib.read_proposal(fm["proposal"], body, self.repos))
                side = self.root / "archive" / "fixture.txt.redactions.json"
                side.write_text(json.dumps(dict(audio="fixture.txt", recorded=recorded, released=[],
                    redacted="Add CSV export.\n" + hidden,
                    ids={"r7f3ak": dict(category="person", by="gate", sentence=1, text="Publish the digest.")},
                    notes={path.name: self.sp.body_hash(path.read_text())})))
                shaped = "# Export memo\n\n## Topics\n### Export\nTags: changed\nAdd CSV export. Publish the digest.\n"
                if extra:
                    shaped += "\n### Metrics\nTags: metrics\nAdd a metrics dashboard.\n"
                self.reply.write_text(json.dumps(self.answer(size="m", held=held)))
                with patch.object(self.sp, "to_note", return_value=(shaped, None)) as shape, \
                     patch.object(self.lib, "propose", wraps=self.lib.propose) as propose:
                    self.assertEqual(rd.cmd_release([rd.Rec(self.sp, side)], ["r7f3ak"], False, False), 0)
                self.assertIn("Publish the digest.", shape.call_args.args[0])
                self.assertEqual(propose.call_count, 1 + int(extra))
                fm, body = self.sp.front(path.read_text())
                self.assertEqual((fm["status"], fm["tags"]), ("new", '["retained"]'))
                self.assertIn("Email the summary.", body)
                self.assertEqual("start" in fm, not extra)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(self.sp.acts([]), 0)
                items = json.loads(output.getvalue())
                self.assertEqual(len(items), 1 + int(extra))
                for item in items:
                    final_fm, final_body = self.sp.front(Path(item["path"]).read_text())
                    self.assertIn(final_body, [call.args[0] for call in propose.call_args_list])
                    self.assertEqual(item["proposal"]["size"], "m")
                    self.assertIn("publish", item["proposal"]["held"])  # the restored act, added by the floor
                    self.assertIsNotNone(self.lib.read_proposal(final_fm["proposal"], final_body, self.repos))

    def test_keel_raising_at_import_or_in_its_rule_is_no_proposal(self):
        lookup = self.lib.common.tool
        raising = self.root / "raising-keel"
        raising.write_text("undefined_name\n")
        self.lib.peer.cache_clear()
        with patch.object(self.lib.common, "tool", side_effect=lambda n: raising if n == "keel" else lookup(n)):
            self.reply.write_text(json.dumps(self.answer()))
            self.assertIsNone(self.propose())
            self.assertIsNone(self.lib.check_proposal(self.answer(), "Add export.", self.repos))
            stored = json.dumps(dict(self.answer(), ways=[], pick="build"))
            self.assertIsNone(self.lib.read_proposal(stored, "Add export.", self.repos))
            text = "---\nstatus: new\n---\nAdd export.\n"
            self.assertEqual(self.lib.stamp_note(text, self.repos), text)
        self.lib.peer.cache_clear()
        keel = self.lib.peer("keel")
        with patch.object(keel, "held_class", side_effect=NameError("rule")):
            self.assertIsNone(self.propose())
            self.assertIsNone(self.lib.check_proposal(self.answer(), "Add export.", self.repos))
            stored = json.dumps(dict(self.answer(), ways=[], pick="build"))
            self.assertIsNone(self.lib.read_proposal(stored, "Add export.", self.repos))

    def test_a_keyed_act_is_whole_and_alone(self):
        self.reply.write_text(json.dumps(self.answer()))
        when = datetime.datetime.now()
        self.sp.file_topics("Two", "## Topics\n### Export\nAdd CSV export. %s\n### Metrics\nAdd a metrics page.\n" % ("word " * 600),
                            when, "recorded: %s\n" % when.strftime("%Y-%m-%d %H:%M"))

        def acts(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = self.sp.acts(list(args))
            return rc, json.loads(out.getvalue() or "null"), err.getvalue()

        both = acts()[1]
        self.assertEqual(len(both), 2)
        long = next(n for n in both if "CSV" in n["text"])
        self.assertEqual(len(long["text"]), 1500)
        rc, (one,), _ = acts("--key", long["id"])
        self.assertEqual((rc, {k: v for k, v in one.items() if k not in ("text", "capture")}),
                         (0, {k: v for k, v in long.items() if k != "text"}))
        self.assertNotIn("capture", long)
        self.assertEqual(one["capture"], dict(verified=False, why="capture evidence is missing"))
        self.assertEqual(self.lib.act_id("note", one["rel"], one["text"]), long["id"], "the whole body hashes to its key")
        path = Path(long["path"])
        path.write_text(path.read_text().replace("Add CSV", "Drop CSV"))
        rc, none, err = acts("--key", long["id"])
        self.assertEqual((rc, none), (self.sp.ACTS_MISSING, None))
        self.assertNotIn("CSV", err)
        for bad in ("", "note-1", "promise-abcdef123456", "note-abcdef123456\n"):
            self.assertEqual(acts("--key", bad)[:2], (2, None), bad)
        self.assertEqual(acts("--key")[0], 2)
        other = next(n for n in both if n is not long)["id"]   # still filed as it was: only the fence can hide it
        self.assertEqual(acts("--key", other)[0], 0)
        with patch.object(self.sp.common, "read_registry", return_value=(None, True)):
            self.assertEqual(acts("--key", other)[:2], (self.sp.ACTS_UNREAD, None))
        with patch.object(self.sp, "REDACT_SOURCE_MISSING", True):
            self.assertEqual(acts("--key", other)[:2], (self.sp.ACTS_MISSING, None))
        self.assertEqual(self.lib.own_notes(one["text"])[1], "", "a filed note's own-notes part is the template's")
        self.assertEqual(self.lib.own_notes("Add it.\n\n## Your notes\n\nBlue."), ("Add it.\n\n", "Blue."))
        with patch.object(self.sp, "acts_hosts", return_value={"another-host"}):
            self.assertEqual(acts("--key", other)[:2], (self.sp.ACTS_ELSEWHERE, None))

    def test_acts_drops_a_home_no_longer_a_candidate(self):
        self.reply.write_text(json.dumps(self.answer()))
        self.sp.file_topics("Export", "## Topics\n### Export\nAdd CSV export.", datetime.datetime.now(),
                            "recorded: %s\n" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
        registry = self.root / "repos.json"
        before = registry.read_text()
        try:
            for change in ({"published": True}, None):
                with self.subTest(change=change):
                    repos = json.loads(before)
                    if change is None:
                        shutil.rmtree(self.root / "projects" / "harbor-app" / ".git")
                    else:
                        repos["repos"]["harbor-app"].update(change)
                    registry.write_text(json.dumps(repos))
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        self.assertEqual(self.sp.acts([]), 0)
                    item, = json.loads(output.getvalue())
                    self.assertNotIn("proposal", item)
                    registry.write_text(before)
        finally:
            registry.write_text(before)
            (self.root / "projects" / "harbor-app" / ".git").mkdir(exist_ok=True)

    def test_interrupted_release_writes_nothing(self):
        rd = self.sp.common.load_source("redactions_interrupted", str(BASE / "bin" / "redactions"))
        when = datetime.datetime.now()
        recorded = when.strftime("%Y-%m-%d %H:%M")
        hidden = "[redacted: person · r7f3ak]"
        self.reply.write_text(json.dumps(self.answer()))
        files = self.sp.file_topics("Export memo", "## Topics\n### Export\nAdd CSV export.\n" + hidden +
                                    "\n### Metrics\nAdd a metrics page.\n", when, "recorded: %s\n" % recorded)
        self.assertEqual(len(files), 2)
        before = {p: p.read_text() for p in files}
        side = self.root / "archive" / "interrupted.txt.redactions.json"
        sidecar = json.dumps(dict(audio="interrupted.txt", recorded=recorded, released=[],
            redacted="Add CSV export.\n" + hidden,
            ids={"r7f3ak": dict(category="person", by="gate", sentence=1, text="Publish the digest.")},
            notes={p.name: self.sp.body_hash(t) for p, t in before.items()}))
        side.write_text(sidecar)
        shaped = ("# Export memo\n\n## Topics\n### Export\nAdd CSV export. Publish the digest.\n"
                  "\n### Metrics\nAdd a metrics page.\n")
        calls = []

        def interrupt(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return None
        with patch.object(self.sp, "to_note", return_value=(shaped, None)), \
             patch.object(self.lib, "propose", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                rd.cmd_release([rd.Rec(self.sp, side)], ["r7f3ak"], False, False)
        self.assertEqual({p: p.read_text() for p in files}, before)
        self.assertEqual(side.read_text(), sidecar)
        calls.clear()
        filed = sorted(self.sp.OUT.glob("*.md"))
        with patch.object(self.lib, "propose", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.sp.file_topics("Other memo", "## Topics\n### One\nAdd one.\n### Two\nAdd two.\n", when, "")
        self.assertEqual(sorted(self.sp.OUT.glob("*.md")), filed)  # no topic filed alone

    def test_acts_adds_an_act_the_owner_wrote_since_filing(self):
        self.reply.write_text(json.dumps(self.answer()))
        path, = self.sp.file_topics("Export", "## Topics\n### Export\nAdd CSV export.", datetime.datetime.now(),
                                    "recorded: %s\n" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
        text = path.read_text().split("\n## Your notes", 1)[0]
        path.write_text(text + "\n## Your notes\n\nPay the two invoices from the yard.\n")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(self.sp.acts([]), 0)
        self.assertEqual(json.loads(output.getvalue())[0]["proposal"]["held"], ["buy"])
        path.write_text(text + "\n## Your notes\n\nEmail it to the team when done.\n")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(self.sp.acts([]), 0)
        item, = json.loads(output.getvalue())
        self.assertEqual(item["proposal"]["held"], ["send"])
        self.assertEqual(item["proposal"]["ways"][0]["owner_steps"], ["send"])
        fm, body = self.sp.front(path.read_text())
        self.assertIsNone(self.lib.read_proposal(fm["proposal"].replace('"build"', '"approved"'), body, self.repos))

    def test_release_refuses_a_note_the_owner_saved_during_its_calls(self):
        rd = self.sp.common.load_source("redactions_owner_saved", str(BASE / "bin" / "redactions"))
        when = datetime.datetime.now()
        recorded = when.strftime("%Y-%m-%d %H:%M")
        hidden = "[redacted: person · r7f3ak]"
        self.reply.write_text(json.dumps(self.answer()))
        files = self.sp.file_topics("Saved memo", "## Topics\n### Export\nAdd CSV export.\n" + hidden +
                                    "\n### Metrics\nAdd a metrics page.\n", when, "recorded: %s\n" % recorded)
        side = self.root / "archive" / "owner-saved.txt.redactions.json"
        sidecar = json.dumps(dict(audio="owner-saved.txt", recorded=recorded, released=[],
            redacted="Add CSV export.\n" + hidden,
            ids={"r7f3ak": dict(category="person", by="gate", sentence=1, text="Publish the digest.")},
            notes={p.name: self.sp.body_hash(p.read_text()) for p in files}))
        side.write_text(sidecar)
        shaped = ("# Saved memo\n\n## Topics\n### Export\nAdd CSV export. Publish the digest.\n"
                  "\n### Metrics\nAdd a metrics page.\n")
        typed = files[0].read_text().split("\n## Your notes", 1)[0] + "\n## Your notes\n\nOWNER TYPED THIS.\n"
        calls = []

        def owner_saves(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                files[0].write_text(typed)
            return None
        with patch.object(self.sp, "to_note", return_value=(shaped, None)), \
             patch.object(self.lib, "propose", side_effect=owner_saves):
            with self.assertRaisesRegex(rd.Refused, "was saved during the release .* run it again"):
                rd.cmd_release([rd.Rec(self.sp, side)], ["r7f3ak"], False, False)
        self.assertEqual(files[0].read_text(), typed)
        self.assertEqual(side.read_text(), sidecar)
        edited = typed.replace("Add CSV export.", "Add CSV and JSON export.")
        self.assertNotEqual(edited, typed)

        def owner_edits(*args, **kwargs):
            files[0].write_text(edited)
            return shaped, None
        files[0].write_text(typed)
        with patch.object(self.sp, "to_note", side_effect=owner_edits), \
             patch.object(self.lib, "propose", return_value=None):
            with self.assertRaisesRegex(rd.Refused, "was edited during the release .* --force"):
                rd.cmd_release([rd.Rec(self.sp, side)], ["r7f3ak"], True, False)
        self.assertEqual(files[0].read_text(), edited)
        self.assertEqual(side.read_text(), sidecar)

        def owner_edits_late(*args, **kwargs):  # the body, during the proposal calls
            files[0].write_text(edited)
            return None
        files[0].write_text(typed)
        with patch.object(self.sp, "to_note", return_value=(shaped, None)), \
             patch.object(self.lib, "propose", side_effect=owner_edits_late):
            with self.assertRaisesRegex(rd.Refused, "was edited during the release .* --force"):
                rd.cmd_release([rd.Rec(self.sp, side)], ["r7f3ak"], False, False)
        self.assertEqual(files[0].read_text(), edited)
        self.assertEqual(side.read_text(), sidecar)

    def test_a_mixed_release_is_all_or_nothing(self):
        rd = self.sp.common.load_source("redactions_mixed", str(BASE / "bin" / "redactions"))
        when = datetime.datetime.now()
        recorded = when.strftime("%Y-%m-%d %H:%M")
        gate, audit = "[redacted: person · r7f3ak]", "[redacted: person · q2m8bd]"
        self.reply.write_text(json.dumps(self.answer()))
        path, = self.sp.file_topics("Mixed memo", "## Topics\n### Export\nAdd CSV export.\n" + gate, when,
                                    "recorded: %s\naudio: archive/mixed.txt\n" % recorded)
        text = path.read_text().split("\n## Your notes", 1)[0] + "\n## Your notes\n\nAsk " + audit + "\n"
        hand = self.root / "notes" / "hand.md"
        hand_text = "---\naudio: archive/mixed.txt\n---\n# Hand\n\nCall " + audit + " back.\n"
        side = self.root / "archive" / "mixed.txt.redactions.json"
        sidecar = json.dumps(dict(audio="mixed.txt", recorded=recorded, released=[],
            redacted="Add CSV export.\n" + gate,
            ids={"r7f3ak": dict(category="person", by="gate", sentence=1, text="Publish the digest."),
                 "q2m8bd": dict(category="person", by="audit", sentence=None, text="Anna")},
            notes={path.name: self.sp.body_hash(text), hand.name: self.sp.body_hash(hand_text)}))
        shaped = "# Mixed memo\n\n## Topics\n### Export\nAdd CSV export. Publish the digest.\n"
        both = ["q2m8bd", "r7f3ak"]

        def saves(p, new):
            def run(*args, **kwargs):
                p.write_text(new)
                return None
            return run
        reply = (shaped, None)
        for shape, propose, left in (
                ((None, "exit 1"), None, (text, hand_text)),
                (reply, saves(path, text + "More.\n"), (text + "More.\n", hand_text)),
                (reply, saves(hand, hand_text + "Later.\n"), (text, hand_text + "Later.\n"))):
            with self.subTest(left=left):
                path.write_text(text)
                hand.write_text(hand_text)
                side.write_text(sidecar)
                with patch.object(self.sp, "to_note", return_value=shape), \
                     patch.object(self.lib, "propose", side_effect=propose, return_value=None), \
                     self.assertRaises(rd.Refused):
                    rd.cmd_release([rd.Rec(self.sp, side)], both, False, False)
                self.assertEqual((path.read_text(), hand.read_text()), left)
                self.assertEqual(side.read_text(), sidecar)
        path.write_text(text)
        hand.write_text(hand_text)
        with patch.object(self.sp, "to_note", return_value=reply):
            self.assertEqual(rd.cmd_release([rd.Rec(self.sp, side)], both, False, False), 0)
        self.assertIn("Call Anna back.", hand.read_text())
        self.assertIn("\n## Your notes\n\nAsk Anna\n", path.read_text())
        self.assertIn("Publish the digest.", path.read_text())
        data = json.loads(side.read_text())
        self.assertEqual(data["released"], both)
        self.assertEqual(data["notes"], {p.name: self.sp.body_hash(p.read_text()) for p in (path, hand)})

    def test_a_proposal_an_editor_rewrote_as_a_block_never_takes_a_top_level_key(self):
        rd = self.sp.common.load_source("redactions_block_proposal", str(BASE / "bin" / "redactions"))
        when = datetime.datetime.now()
        recorded = when.strftime("%Y-%m-%d %H:%M")
        hidden = "[redacted: person · r7f3ak]"
        self.reply.write_text(json.dumps(self.answer()))
        path, = self.sp.file_topics("Block memo", "## Topics\n### Export\nAdd CSV export.\n" + hidden, when,
                                    "recorded: %s\naudio: archive/block.txt\nsize: 4.2 MB\n" % recorded)
        block = "".join("  %s: %s\n" % kv for kv in (("kind", "code"), ("home", "film"), ("size", "s")))
        text = "".join("proposal:\n" + block if line.startswith("proposal: ") else line
                       for line in path.read_text().splitlines(True))
        self.assertIn("proposal:\n  kind: code\n", text)
        path.write_text(text)
        self.assertEqual(self.sp.front(text)[0]["size"], "4.2 MB")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(self.sp.acts([]), 0)
        self.assertNotIn("proposal", json.loads(output.getvalue())[0])
        side = self.root / "archive" / "block.txt.redactions.json"
        side.write_text(json.dumps(dict(audio="block.txt", recorded=recorded, released=[],
            redacted="Add CSV export.\n" + hidden,
            ids={"r7f3ak": dict(category="person", by="gate", sentence=1, text="Publish the digest.")},
            notes={path.name: self.sp.body_hash(text)})))
        shaped = "# Block memo\n\n## Topics\n### Export\nAdd CSV export. Publish the digest.\n"
        with patch.object(self.sp, "to_note", return_value=(shaped, None)):
            self.assertEqual(rd.cmd_release([rd.Rec(self.sp, side)], ["r7f3ak"], False, False), 0)
        fm, body = self.sp.front(path.read_text())
        self.assertEqual(fm["size"], "4.2 MB")
        self.assertIsNotNone(self.lib.read_proposal(fm["proposal"], body, self.repos))


if __name__ == "__main__":
    unittest.main(verbosity=1)

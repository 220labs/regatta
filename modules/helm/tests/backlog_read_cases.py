"""Unread Course history and releases ahead of the clock, against real git and Keel.

Only the page transport is a stand-in. These cases run with test_backlog_course
or alone through check --only modules/helm/tests/backlog_read_cases.py.
"""
import argparse
import contextlib
import copy
import io
import os
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import test_backlog as fixtures
import backlog_answer_cases as answer_cases
import backlog_answers as answers
import backlog_course as c
import backlog_rows as rows

b = fixtures.b


def unread_type():
    return getattr(c, "Unread", c.Refused)


def cases(course):
    Answers = answer_cases.cases(course)

    class Reads(unittest.TestCase):
        setUpClass = classmethod(course.setUpClass.__func__)
        tearDownClass = classmethod(course.tearDownClass.__func__)
        asked_release, next_page, ledger = Answers.asked_release, Answers.next_page, Answers.ledger

        def reload(self):
            c.save(self.state)
            self.state = c.load()

        def push(self):
            self.git("push", "-q", "origin", "+refs/heads/" + self.branch)

        def two(self, *steps):
            """Two ideas asked on one page beside STEPS, on origin too: (idea, number) each."""
            i, _ = self.idea_page()
            j = dict(copy.deepcopy(i), key="note-222222222222", identity=c.ideas.identity("pool/two.md"))
            self.doc["items"] = [i, j, *steps]
            c.constrain([i, j], self.state, self.now)
            self.next_page()
            self.push()
            return [(x, self.state["numbers"][x["key"]]["id"]) for x in (i, j)]

        def stands(self, i):
            row = self.idea_row(i)
            return row["state"], (row.get("grant") or {}).get("choice"), (row.get("stop") or {}).get("event")

        def unread(self, *words):
            """git as it is, but for the first call that names WORDS, which does not answer."""
            real, left = c.git, [words]

            def git(repo, *args, **kw):
                if left and args[:len(words)] == words:
                    left.clear()
                    if kw.get("optional"):
                        return None
                    raise unread_type()("helm backlog: Course git operation refused; no build started")
                return real(repo, *args, **kw)
            return patch.object(c, "git", git)

        def test_a_save_whose_page_is_on_the_branch_folds_where_the_ancestry_does_not_read(self):
            (i, one), _ = self.two()
            page = self.saves(("Sam", {one: "B"}))
            with self.unread("merge-base"):
                self.pull_events(page)
            self.assertEqual(self.stands(i)[:2], ("go", "way:design"))
            (i, one) = (self.setUp(), self.two())[1][0]
            page = self.saves(("Sam", {one: "B"}))
            page[0]["data"]["sha"] = "0" * 40   # a page this clone never held is refused, not waited for
            self.pull_events(page)
            self.assertEqual(self.stands(i)[0], "waiting")

        def whole_pass(self, fail=None, how=None):
            """publish() whole over the scratch branch, its N-th read of a doc version, FAIL, not answered: (its error, the reads)."""
            real, reads = subprocess.run, []

            def run(cmd, *args, **kw):
                if kw.get("timeout") == 60 and cmd[3:4] == ["show"] and str(cmd[4]).endswith(":" + c.DOC):
                    reads.append(cmd[4])
                    if len(reads) == fail:
                        if how == "fork":
                            raise BlockingIOError(11, "Resource temporarily unavailable")
                        if how == "timeout":
                            raise subprocess.TimeoutExpired(cmd, 60)
                        return subprocess.CompletedProcess(cmd, 128, "", "fatal")
                return real(cmd, *args, **kw)
            err = None
            with patch.object(subprocess, "run", run), patch.object(c.b, "build", side_effect=lambda *a, **k: copy.deepcopy(self.doc)), \
                    patch.object(self.keel, "doc_page", return_value={"space": "page"}), patch.object(self.keel, "sheep_pull"), \
                    patch.object(self.keel, "sheep", side_effect=lambda memo, plain, src: ("https://spacesheep.dev/@sam/backlog", src["sha"], True)) as deployed, \
                    contextlib.redirect_stdout(io.StringIO()):
                try:
                    self.publish(argparse.Namespace(scope=None, course_repo=str(self.repo), repo=None, json=False))
                except (c.Refused, OSError) as e:
                    err = e
            if err is not None:
                self.assertFalse(deployed.called, "an unread version must stop before deploying the page")
            return err, len(reads)

        def scene(self, what):
            """The branch as WHAT leaves it for a pass, on origin too."""
            self.setUp()
            tip, text = self.state["cursor"], self.blob()
            twice = "- **D90 — a: one · x:y**\n\n- **D90 — a: two · x:z**\n\n"

            def put(base, text, body="Web edit"):
                self.git("update-ref", "refs/heads/" + self.branch, base)
                made = c.commit(self.repo, self.branch, base, text, "x")
                sha = self.git("commit-tree", made + "^{tree}", "-p", base, "-F", "-", data=body)
                self.git("update-ref", "refs/heads/" + self.branch, sha)
                return sha
            if what in ("hold", "agent"):   # typed in the edit that breaks the doc; the owner's mends the agent's
                ident, words, body = ("D1", "hold", "Web edit") if what == "hold" else ("D2", "A", "Agent edit\n\nCo-Authored-By: Codex")
                typed = self.keel.merge(text, {"items": {ident: words}, "comments": [], "feedback": ""})[0]
                broken = put(tip, typed.replace("- **D", twice + "- **D", 1), body)
                if what == "agent":
                    put(broken, typed)
            else:
                noted = put(tip, text.rstrip("\n") + "\n\n## Open feedback\n\nKeep me.\n")
                if what == "dropped":   # a Save's commit that a rewind left to the next pass
                    self.git("update-ref", "refs/heads/" + self.branch, tip)
                    self.state["dropped"] = [noted]
                    c.save(self.state)
            self.push()

        def sweep(self, what, *wanted):
            """Each read of a doc version in a whole pass fails once, in turn: the next pass ends as if none had."""
            def end():
                return [w["word"] for w in c.load()["words"].values()], self.blob().count("Keep me.")
            self.scene(what)
            err, reads = self.whole_pass()
            self.assertEqual((err, end()), (None, wanted))
            for how in ("fork", "exit", "timeout"):
                for n in range(1, reads + 1):
                    with self.subTest(how=how, read=n):
                        self.scene(what)
                        tip = self.git("rev-parse", "refs/heads/" + self.branch)
                        err, _ = self.whole_pass(n, how)
                        self.assertIsInstance(err, unread_type(), "the failed read must end the pass")
                        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), tip,
                                         "an unread version must leave the branch tip unchanged before retry")
                        retry, _ = self.whole_pass()
                        self.assertEqual((retry, end()), (None, wanted))

        def test_a_hold_in_a_broken_doc_outlives_a_read_that_failed(self):
            self.sweep("hold", ["hold"], 0)

        def test_an_agents_yes_in_a_broken_doc_is_never_the_owners_where_a_read_failed(self):
            self.sweep("agent", [], 0)

        def test_open_feedback_outlives_a_read_that_failed(self):
            self.sweep("feedback", [], 1)

        def test_a_dropped_saves_feedback_outlives_a_read_that_failed(self):
            self.sweep("dropped", [], 1)

        def test_a_dropped_commit_git_pruned_holds_no_pass(self):
            self.state["dropped"] = ["f" * 40]
            c.save(self.state)
            self.assertIsNone(self.whole_pass()[0])

        def test_a_dropped_commit_git_could_not_open_holds_the_pass(self):
            """Git says `missing` of a damaged object too, beside an error a pruned one never gives."""
            self.scene("dropped")
            sha = self.state["dropped"][0]
            path = Path(self.git("rev-parse", "--path-format=absolute", "--git-path", "objects")) / sha[:2] / sha[2:]
            whole = path.read_bytes()
            path.unlink()
            path.write_bytes(b"")
            self.assertIsInstance(self.whole_pass()[0], c.Unread)
            self.assertEqual(c.load()["dropped"], [sha])
            path.write_bytes(whole)
            self.assertIsNone(self.whole_pass()[0])
            self.assertEqual(self.blob().count("Keep me."), 1)

        def refuse(self, *words):
            """The host refuses to start each git whose arguments begin with WORDS."""
            real = subprocess.run

            def run(cmd, *args, **kw):
                if tuple(cmd[3:3 + len(words)]) == words:
                    raise BlockingIOError(11, "Resource temporarily unavailable")
                return real(cmd, *args, **kw)
            return patch.object(c.subprocess, "run", run)

        def test_a_push_that_never_started_rewinds_the_branch(self):
            base = self.git("rev-parse", "refs/heads/" + self.branch)
            sha = c.commit(self.repo, self.branch, base, self.blob() + "\n", "x")
            with self.refuse("push"), self.assertRaises(c.Refused):
                c.push_or_rewind(self.repo, self.branch, base, sha, self.state)
            self.assertEqual((self.git("rev-parse", "refs/heads/" + self.branch), self.state["cursor"]), (base, base))

        def test_an_origin_never_asked_is_unread(self):
            with self.refuse("ls-remote"), self.assertRaises(c.Unread):
                c.origin_lacks(self.repo, "refs/heads/" + self.branch)

        def test_a_cursor_whose_ancestry_does_not_read_is_no_changed_history(self):
            tip = self.git("rev-parse", "refs/heads/" + self.branch)
            with self.unread("merge-base"):
                self.assertEqual(c.read_answers(self.keel, self.repo, self.branch, self.state, self.now), tip)
            with self.unread("merge-base"), self.refuse("rev-list", "refs/heads/" + self.branch), self.assertRaises(c.Unread):
                c.read_answers(self.keel, self.repo, self.branch, self.state, self.now)
            self.state["cursor"] = "f" * 40
            with self.assertRaises(c.Refused) as refused:
                c.read_answers(self.keel, self.repo, self.branch, self.state, self.now)
            self.assertNotIsInstance(refused.exception, c.Unread)

        def test_a_save_waits_where_the_state_does_not_save(self):
            (i, one), _ = self.two()
            page = self.saves(("Sam", {one: "hold"}))
            page[0]["data"]["feedback"] = "One more thing."
            real, left = c.save, [1]

            def save(state):
                if left:
                    left.clear()
                    raise OSError(28, "No space left on device")
                return real(state)
            with patch.object(c, "save", save), self.assertRaises(c.Unread):
                self.pull_events(page)
            pin = self.keel.pins()[self.page_key]
            self.assertEqual((len(pin["saves"]), pin.get("refused_saves", [])), (1, []))
            self.pull_events(page)
            self.assertEqual((self.stands(i)[0], self.blob().count("One more thing.")), ("held", 1))

        def test_a_waiting_save_keeps_the_card_of_a_hold_no_idea_reads(self):
            (_, one), (j, two) = self.two()
            page = self.saves(("Sam", {one: "B", two: "hold"}))
            self.answer(one, "A", "Agent edit\n\nCo-Authored-By: Codex")
            del self.state["ideas"][j["identity"]]
            c.save(self.state)
            tip, card = self.git("rev-parse", "refs/heads/" + self.branch), {"id": two, "why": answers.KEPT}
            with self.unread("show", tip + ":" + c.DOC), self.assertRaises(c.Unread):
                self.pull_events(page)
            self.assertEqual(c.load()["cards"].count(card), 1)
            self.pull_events(page)
            self.assertEqual(c.load()["cards"].count(card), 1)
            self.assertEqual(c.load()["words"][j["key"]]["word"], "hold")

        def test_a_stop_of_a_save_stands_where_its_order_does_not_read(self):
            for unread, wanted in ((None, "waiting"), ("rev-list", "held"), ("tip", "held")):
                with self.subTest(unread=unread):
                    self.setUp()
                    i, ident = self.asked_release()
                    page = self.saves(("Sam", {ident: "hold"}))
                    page[0]["at"] = c.dt.datetime.fromtimestamp(self.now - c.CLOCKS - 60, c.dt.timezone.utc).isoformat()
                    self.answer(ident, "A", "Web edit")
                    self.push()
                    version = getattr(c, "version", lambda repo, ref: c.git(repo, "show", ref + ":" + c.DOC, optional=True) or "")

                    def older(repo, ref):   # the one reader that asks for the branch by name
                        if ref == "refs/heads/" + self.branch:
                            raise unread_type()("not read")
                        return version(repo, ref)
                    with patch.object(c, "version", older, create=True) if unread == "tip" else self.unread(unread) if unread else contextlib.nullcontext():
                        self.pull_events(page)
                    self.assertEqual(self.idea_row(i)["state"], wanted)

        def test_a_version_without_the_doc_has_no_boxes(self):
            root = self.git("rev-list", "--max-parents=0", "refs/heads/" + self.branch).splitlines()[0]
            self.assertEqual(c.snapshot(self.keel, self.repo, root + "^"), {})
            with patch.object(c, "DOC", "docs/none.md"):
                self.assertEqual(c.snapshot(self.keel, self.repo, "refs/heads/" + self.branch), {})
            with self.assertRaises(c.Refused):
                c.snapshot(self.keel, self.repo, "f" * 40)

        def test_a_legacy_go_waits_for_its_proof_and_migrates_on_retry(self):
            for parent in ("", "^"):
                for failure in ("fork", "exit", "timeout"):
                    with self.subTest(parent=parent, failure=failure):
                        self.setUp()
                        i, _ = self.ledger()
                        taken = copy.deepcopy(self.state["words"][i["key"]])
                        c.save(self.state)
                        saved = c.state_path().read_bytes()
                        ref = taken["sha"] + parent + ":" + c.DOC
                        real, failed = subprocess.run, []

                        def run(cmd, *args, **kw):
                            if not failed and list(cmd[3:]) == ["show", ref]:
                                failed.append(ref)
                                if failure == "fork":
                                    raise BlockingIOError(11, "Resource temporarily unavailable")
                                if failure == "timeout":
                                    raise subprocess.TimeoutExpired(cmd, 60)
                                return subprocess.CompletedProcess(cmd, 128, "", "fatal")
                            return real(cmd, *args, **kw)
                        with patch.object(c.subprocess, "run", run), self.assertRaises(c.Unread):
                            c.constrain([i], self.state, self.now)
                            c.save(self.state)   # publication would save a migration that returned normally
                        self.assertEqual(failed, [ref])
                        self.assertEqual(self.state["words"][i["key"]], taken)
                        self.assertEqual(c.state_path().read_bytes(), saved)
                        self.state = c.load()   # the next pass starts from the saved legacy ledger
                        c.constrain([i], self.state, self.now)
                        c.save(self.state)
                        self.state = c.load()
                        self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["grant"]["choice"]), ("go", "go"))
                        self.assertNotIn(i["key"], self.state["words"])

        def test_a_preview_lists_a_legacy_go_whose_proof_does_not_read(self):
            i, _ = self.ledger()
            taken = copy.deepcopy(self.state["words"][i["key"]])
            with self.unread("show"):
                c.constrain([i], self.state, self.now, preview=True)
            self.assertEqual((self.idea_row(i)["state"], taken["word"]), ("waiting", "go"))

        def test_a_legacy_go_uses_readable_ancestry_or_waits_for_retry(self):
            for ancestry in ("exit", "timeout"):
                for fallback in ("healthy", "exit", "timeout", "fork"):
                    with self.subTest(ancestry=ancestry, fallback=fallback):
                        self.setUp()
                        i, _ = self.ledger()
                        taken = copy.deepcopy(self.state["words"][i["key"]])
                        c.save(self.state)
                        saved = c.state_path().read_bytes()
                        real, queries = subprocess.run, []

                        def run(cmd, *args, **kw):
                            operation = cmd[3] if len(cmd) > 3 else None
                            if operation in ("merge-base", "rev-list"):
                                queries.append(operation)
                                failure = ancestry if operation == "merge-base" else fallback
                                if failure == "fork":
                                    raise BlockingIOError(11, "Resource temporarily unavailable")
                                if failure == "timeout":
                                    raise subprocess.TimeoutExpired(cmd, 60)
                                if failure == "exit":
                                    return subprocess.CompletedProcess(cmd, 128, "", "fatal")
                            return real(cmd, *args, **kw)
                        with patch.object(c.subprocess, "run", run):
                            if fallback == "healthy":
                                c.constrain([i], self.state, self.now)
                            else:
                                with self.assertRaises(c.Unread):
                                    c.constrain([i], self.state, self.now)
                                    c.save(self.state)
                                self.assertEqual(self.state["words"][i["key"]], taken)
                                self.assertEqual(c.state_path().read_bytes(), saved)
                        self.assertEqual(queries, ["merge-base", "rev-list"])
                        if fallback != "healthy":
                            self.state = c.load()
                            c.constrain([i], self.state, self.now)
                        c.save(self.state)
                        self.state = c.load()
                        self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["grant"]["choice"]), ("go", "go"))
                        self.assertNotIn(i["key"], self.state["words"])

        def test_a_page_save_waits_whole_where_the_history_does_not_read(self):
            """Keel keeps every answer and feedback pending, then folds the same Save once."""
            for who, words, wanted in (("Sam", "B", "go"), ("Guest", "hold", "held")):
                for unread in ("rev-list", "show tip", "show parent", "show page"):
                    with self.subTest(who=who, unread=unread):
                        self.setUp()
                        (i, one), (j, two) = self.two()
                        page = self.saves((who, {one: words, two: "A"}))
                        page[0]["data"]["feedback"] = "One more thing."
                        self.answer(one, "A", "Agent edit\n\nCo-Authored-By: Codex")
                        tip = self.git("rev-parse", "refs/heads/" + self.branch)
                        ref = {"show tip": tip, "show parent": tip + "^", "show page": page[0]["data"]["sha"]}.get(unread)
                        call = ("show", ref + ":" + c.DOC) if ref else ("rev-list",)
                        with self.unread(*call), self.assertRaises(unread_type()):
                            self.pull_events(page)
                        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), tip)
                        pin = self.keel.pins()[self.page_key]
                        self.assertEqual((len(pin["saves"]), pin.get("refused_saves", [])), (1, []))
                        self.pull_events(page)
                        self.assertEqual((self.idea_row(i)["state"], self.idea_row(j)["state"]),
                                         (wanted, "go" if who == "Sam" else "waiting"))
                        if who == "Sam":
                            self.assertEqual(self.idea_row(i)["grant"]["choice"], "way:design")
                        self.assertEqual(self.blob().count("One more thing."), 1)
                        self.assertFalse(self.keel.pins()[self.page_key]["saves"])

        def test_a_fork_the_host_refuses_is_a_history_that_does_not_read(self):
            (i, one), _ = self.two()
            page = self.saves(("Sam", {one: "B"}))
            self.answer(one, "A", "Agent edit\n\nCo-Authored-By: Codex")
            tip = self.git("rev-parse", "refs/heads/" + self.branch)
            real, left = subprocess.run, [1]

            def run(cmd, *args, **kw):
                if left and list(cmd[3:5]) == ["rev-list", "--first-parent"]:
                    left.clear()
                    raise BlockingIOError(11, "Resource temporarily unavailable")
                return real(cmd, *args, **kw)
            with patch.object(c.subprocess, "run", run), self.assertRaises(unread_type()):
                self.pull_events(page)
            self.assertFalse(left, "the refused fork was reached")
            self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), tip)
            pin = self.keel.pins()[self.page_key]
            self.assertEqual((len(pin["saves"]), pin.get("refused_saves", [])), (1, []))
            self.pull_events(page)
            self.assertEqual(self.idea_row(i)["grant"]["choice"], "way:design")

        def test_a_step_save_waits_where_the_offered_doc_does_not_read(self):
            page = self.saves(("Sam", {"D1": "hold", "D2": "A"}))
            page[0]["data"]["feedback"] = "Keep both answers."
            tip = self.git("rev-parse", "refs/heads/" + self.branch)
            with self.unread("show", page[0]["data"]["sha"] + ":" + c.DOC), self.assertRaises(unread_type()):
                self.pull_events(page)
            self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), tip)
            pin = self.keel.pins()[self.page_key]
            self.assertEqual((len(pin["saves"]), pin.get("refused_saves", [])), (1, []))
            self.pull_events(page)
            self.assertEqual([self.state["words"][self.item(key, "word")["key"]]["word"] for key in ("one", "two")],
                             ["hold", "approve"])
            self.assertEqual(self.blob().count("Keep both answers."), 1)

        def test_a_failed_feedback_receipt_read_keeps_the_refusal_card(self):
            i, lease = self.idea_page()
            page = self.saves(("Sam", {lease["id"]: "not now"}))
            self.doc["items"] = []
            self.next_page()   # the answer's question has left the page: its words go to Open feedback
            self.push()
            real = c.version

            def version(repo, ref):
                if ref == "refs/heads/" + self.branch:
                    raise c.Unread("feedback receipt did not read")
                return real(repo, ref)
            with patch.object(c, "version", version), self.assertRaises(c.Unread):
                self.pull_events(page)
            state = c.load()
            self.assertIn({"id": lease["id"], "why": answers.UNPICKED}, state["cards"])
            self.assertEqual(answers.row_of(state, i["key"])[1]["state"], "held")
            self.assertNotIn(answers.said(lease["id"], "not now"), state.get("told", []))
            self.assertFalse(self.keel.pins()[self.page_key]["saves"], "Keel already committed this Save")
            self.pull_events(page)
            self.assertEqual(self.blob().count("not now"), 1)

        def test_an_optional_git_that_never_started_is_unread_too(self):
            with patch.object(c.subprocess, "run", side_effect=BlockingIOError(11, "No fork")), self.assertRaises(c.Refused):
                c.git(self.repo, "show", "HEAD:" + c.DOC, optional=True)

        def test_a_release_committed_ahead_covers_no_hold_given_after_it(self):
            """issue [idea-release-ahead]: a future commit must not mask a ledger hold read later."""
            i, ident = self.asked_release()
            self.state["words"]["note-999999999999"] = {"word": "hold", "at": time.time() - 600, "sha": None, "event": "session:x"}
            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (time.time() + 2400)):
                self.answer(ident, "A", "Web edit")
            c.read_answers(self.keel, self.repo, self.branch, self.state, time.time())
            self.assertEqual((self.idea_row(i)["state"], rows.RELEASES & set(self.idea_row(i))), ("waiting", set()))
            i.update(key="note-999999999999")   # the edited note, read only now
            c.constrain([i], self.state, time.time())
            self.assertEqual(self.stands(i), ("held", None, "session:x"))

        def test_a_stored_release_ahead_covers_no_hold_given_after_it(self):
            """issue [idea-release-ahead]: drop future release clocks, allowing small clock differences."""
            for field in rows.RELEASES:
                for lead, covers in ((3600, False), (c.CLOCKS, True), (c.CLOCKS - 60, True)):
                    with self.subTest(field=field, lead=lead):
                        self.setUp()
                        i, _ = self.asked_release()
                        now = time.time()
                        rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=now + lead))
                        row = self.idea_row(i)
                        if field != "released":
                            row[field] = row.pop("released")
                        c.save(self.state)
                        with patch.object(c.time, "time", return_value=now):
                            self.state = c.load()
                        self.assertEqual(field in self.idea_row(i), covers)
                        kind = "hold" if field == "released" else "kill"
                        at = now - (600 if kind == "hold" else rows.KILL + 600)
                        self.assertEqual(answers.stop(self.state, [i["identity"]], kind, at, "board:1"), not covers)

    for name in answer_cases.BORROWED:
        setattr(Reads, name, course.__dict__[name])
    return Reads


if __name__ == "__main__":
    import test_backlog_course as course_fixture
    Reads = cases(course_fixture.Course)
    unittest.main()

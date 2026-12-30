"""Two roads (idea-start S23): the board's own drain commits onto the real scratch branch of test_backlog_course's fixture,
and the Course reader judges those commits. Only the queue, the guard list and the page transport are stand-ins."""
import copy
import itertools
import os
from pathlib import Path
import re
import subprocess
import time
import types
import unittest
from unittest.mock import patch

import backlog_answer_cases as answer_cases
import backlog_answers as answers
import backlog_board as board
import backlog_course as c
import backlog_road as road
import backlog_rows as rows
import helm_render as h

DRAINED = "Course: docs/backlog/backlog.md\n\n%sTaken-By: helm act --drain (the board)\nSaved-By: Sam"


def trail(signed, *ties, events=None):
    """A board commit's message as the drain writes it, EVENTS in place of the ties' own where a case says so."""
    return DRAINED % ("".join("Board-Event: %s\n" % e for e in (events or [t[1] for t in ties])) + road.trailers(signed, ties))


def cases(course):
    Answers = answer_cases.cases(course)

    class Road(unittest.TestCase):
        setUpClass = classmethod(course.setUpClass.__func__)
        tearDownClass = classmethod(course.tearDownClass.__func__)
        ledger, asked_release, next_page = Answers.ledger, Answers.asked_release, Answers.next_page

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

        def drain(self, *events, bstate=None, rel=c.DOC, at=None):
            """The board's own drain over (item, words, id, signed) rows; its receipts' states, by id."""
            text = self.git("show", "refs/heads/%s:%s" % (self.branch, rel))
            _, fields = c.helmlib.doc_decisions(self.keel, text, {e[0] for e in events})
            key = "demo@%s:%s" % (self.branch, rel)
            envs = [({"v": 1, "id": ident, "kind": "answer", "key": "%s#%s" % (key, item), "hash": fields[item]["hash"],
                      "text": words, "at": (at or time.time()) + n}, signed, "Sam", "demo", self.branch, rel, item)
                    for n, (item, words, ident, signed) in enumerate(events)]
            self.bstate = bstate or {"drained": {}, "receipts": {}}
            self.drained(key, envs, self.bstate, types.SimpleNamespace(branch_run_going=lambda *a: None))
            return {e[2]: (self.bstate["receipts"].get(e[2]) or {}).get("state") for e in events}

        def drained(self, key, envs, bstate, ask):
            with patch.object(h, "_keel", return_value=self.keel), patch.object(c.helmlib, "repo_tops", return_value={"demo": [self.repo]}), \
                    patch.object(c.helmlib, "guard_unread", return_value=False), patch.object(c.helmlib, "board_strips", return_value=False), \
                    patch.object(h, "_ask_mod", return_value=ask):
                h._drain_doc_saves(key, envs, bstate, time.time())

        def wait_cards(self):
            with patch.object(h, "read_board_state", return_value=self.bstate), patch.object(c.helmlib, "repo_tops", return_value={}), \
                    patch.object(c.helmlib, "guard_unread", return_value=False), patch.object(c.helmlib, "board_strips", return_value=False):
                return [k["title"] for k in h.answer_wait_cards()]

        def bodies(self, since):
            return [self.git("show", "-s", "--format=%B", s) for s in
                    self.git("rev-list", "--reverse", "%s..refs/heads/%s" % (since, self.branch)).splitlines()]

        def stands(self, i):
            row = self.idea_row(i)
            return row["state"], (row.get("grant") or {}).get("choice"), (row.get("stop") or {}).get("event")

        def cards(self, ident):
            return [k["why"] for k in self.state["cards"] if k["id"] == ident]

        def test_a_rooms_yes_and_a_signed_one_in_one_pass_part_and_only_the_signed_grants(self):
            (i, one), (j, two) = self.two()
            tip = self.state["cursor"]
            self.assertEqual(self.drain((one, "A", "ev-room", False), (two, "A", "ev-signed", True)), {"ev-room": "pushed", "ev-signed": "pushed"})
            signed, room = self.bodies(tip)
            self.assertEqual([road.event(signed, two), road.event(room, one)], [("ev-signed", "signed"), ("ev-room", "room")])
            self.assertNotIn("ev-room", signed)
            self.reload()
            self.read()
            self.reload()
            self.assertEqual((self.stands(i), self.cards(one)), (("waiting", None, None), [answers.ROOM]))
            self.assertEqual((self.stands(j), self.cards(two)), (("go", "go", None), []))
            self.assertEqual(self.idea_row(j)["grant"]["event"], "board:ev-signed")

        def test_the_owners_save_supersedes_a_rooms_yes_read_or_not(self):
            for read in (False, True):
                with self.subTest(read=read):
                    self.setUp()
                    (i, one), _ = self.two()
                    page = self.saves(("Sam", {one: "B"}))
                    self.drain((one, "A", "ev-room", False))
                    if read:
                        self.read()
                    self.pull_events(page)
                    self.assertEqual(self.stands(i)[:2], ("go", "way:design"))

        def test_a_marker_that_is_not_whole_grants_nothing(self):
            (i, one), (_, two) = self.two()
            state, tip = copy.deepcopy(self.state), self.state["cursor"]
            whole = trail(True, (one, "e"))
            bad = {"legacy": DRAINED % "Board-Event: e\n", "no event": trail(True, (one, "e")).replace("Board-Event: e\n", ""),
                   "room": trail(False, (one, "e")), "mixed roads": whole.replace("Board-Road: signed", "Board-Road: signed\nBoard-Road: room"),
                   "two signed lines": whole.replace("Board-Road: signed", "Board-Road: signed\nBoard-Road: signed"),
                   "no road": whole.replace("Board-Road: signed\n", ""), "a road unknown": whole.replace(": signed", ": signed, room"),
                   "no tie": trail(True, events=["e"]), "another item's": trail(True, (two, "e")), "a damaged second tie": whole.replace("Taken-By", "Board-Item: %s f g\nTaken-By" % one),
                   "two events": trail(True, (one, "e"), (one, "f")),
                   "one event of two items": trail(True, (one, "e"), (two, "e"), events=["e"]), "a tie to an event not there": trail(True, (one, "f"), events=["e"]),
                   "an event twice": trail(True, (one, "e"), events=["e", "e"]), "an event line alone": "Web edit\n\n board-event: e",
                   "a session's": whole + "\nCo-Authored-By: Codex"}
            for name, body in dict(bad, whole=whole).items():
                with self.subTest(name):
                    self.git("update-ref", "refs/heads/" + self.branch, tip)
                    self.state = copy.deepcopy(state)
                    sha = self.answer(one, "A", body)
                    self.assertEqual(c.not_owners(self.keel, self.repo, self.branch, tip, one, "A"), name != "whole")
                    self.assertEqual(c.proved(self.state, i["key"], dict(sha=sha, word="go", proposal=self.state["numbers"][i["key"]]["proposal"])),
                                     name == "whole")
                    self.read()
                    self.assertEqual(self.stands(i)[0], "go" if name == "whole" else "waiting")
                    self.assertEqual(self.cards(one), [] if name == "whole" else [answers.ROOM])
                    self.assertNotIn("board:e" if name != "whole" else "save:%s:%s" % (sha, one), self.idea_row(i)["seen"])

        def test_a_steps_approve_needs_the_signed_road_too_and_a_hold_does_not(self):
            key = self.item("two", "word")["key"]
            ident, tip = self.state["numbers"][key]["id"], self.state["cursor"]
            for signed, words, wanted in ((False, "A", None), (True, "A", "approve"), (False, "hold", "hold")):
                with self.subTest(signed=signed, words=words):
                    self.git("update-ref", "refs/heads/" + self.branch, tip)
                    self.push()
                    self.git("fetch", "-q", "origin")
                    self.state.update(cursor=tip, words={}, cards=[])
                    self.assertEqual(self.drain((ident, words, "ev", signed)), {"ev": "pushed"})
                    self.read()
                    self.assertEqual((self.state["words"].get(key) or {}).get("word"), wanted)

        def stop_at_writer(self, ident, words, event, signed=True):
            self.reload()
            entry = {"id": event, "doc": "demo@%s:%s" % (self.branch, c.DOC), "item": ident, "text": words, "signed": signed}
            outcome = board.board_stop(entry)["outcome"]
            self.state = c.load()
            return outcome

        def release(self, i):
            rows.transition(self.state, i["identity"], dict(event="release", by="session", id="freed", at=time.time() + 1))

        def test_a_stop_the_writer_took_is_not_taken_again_after_its_release_and_another_is(self):
            for words in ("hold", "D", "not now"):
                with self.subTest(words=words):
                    self.setUp()
                    (i, one), (j, two) = self.two()
                    self.assertEqual(self.stop_at_writer(one, words, "ev-one"), "applied")
                    if words != "D":
                        self.release(i)
                    before = self.stands(i), self.cards(one)
                    # two stops in one commit, of which the writer saw one
                    self.assertEqual(self.drain((one, words, "ev-one", True), (two, words, "ev-two", True)), {"ev-one": "pushed", "ev-two": "pushed"})
                    self.read()
                    self.assertEqual((self.stands(i), self.cards(one)), before)
                    self.assertEqual(self.stands(j), ("held", None, "board:ev-two"))
                    self.assertEqual(self.stop_at_writer(two, words, "ev-two"), "duplicate")

        def test_the_same_words_under_another_event_stop_again(self):
            (i, one), _ = self.two()
            self.stop_at_writer(one, "hold", "ev-one")
            self.release(i)
            self.drain((one, "hold", "ev-two", False))
            self.read()
            self.assertEqual(self.stands(i), ("held", None, "board:ev-two"))

        def test_a_second_choice_the_writer_held_stays_released(self):
            (i, one), _ = self.two()
            rows.transition(self.state, i["identity"], dict(event="choose", offer=one, choice="go", by="course", at=self.now, id="go"))
            self.assertEqual(self.stop_at_writer(one, "B", "ev-b"), "applied")
            self.release(i)
            self.drain((one, "B", "ev-b", True))
            self.read()
            self.assertEqual((self.stands(i), self.cards(one)), (("waiting", None, None), [answers.CHANGED]))

        def test_a_second_choice_read_from_its_commit_holds_under_its_event(self):
            (i, one), _ = self.two()
            rows.transition(self.state, i["identity"], dict(event="choose", offer=one, choice="go", by="course", at=self.now, id="go"))
            self.answer(one, "B", trail(True, (one, "ev-b")))
            self.read()
            self.assertEqual((self.stands(i), self.cards(one)), (("held", None, "board:ev-b"), [answers.CHANGED]))
            self.assertEqual(self.stop_at_writer(one, "B", "ev-b"), "duplicate")

        def test_a_stop_that_only_one_of_two_ideas_took_stops_the_other(self):
            (i, one), (j, _) = self.two()
            self.assertEqual(self.stop_at_writer(one, "hold", "e"), "applied")
            self.release(i)
            self.answer(one, "hold", trail(True, (one, "e")), title="go: Idea · " + j["key"])
            self.read()
            self.assertEqual((self.stands(i)[0], self.stands(j)), ("waiting", ("held", None, "board:e")))

        def test_a_replayed_yes_starts_nothing_after_a_stop_and_its_release(self):
            (i, one), _ = self.two()
            body = trail(True, (one, "e"))
            self.answer(one, "A", body)
            self.read()
            self.assertEqual(self.stands(i)[0], "go")
            self.idea_stop(i, time.time())
            self.release(i)
            self.answer(one, "", "Web edit")
            self.answer(one, "go", body)   # another host's commit of the same event
            self.read()
            self.assertEqual((self.stands(i), self.cards(one)), (("waiting", None, None), []))

        def test_a_broken_doc_after_the_commit_keeps_the_events_word(self):
            """A later edit that breaks the doc, or mends it, is no author of the answer it left as it was."""
            for signed, words, wanted in ((True, "A", "go"), (False, "A", "waiting"), (True, "hold", "waiting")):
                with self.subTest(signed=signed, words=words):
                    self.setUp()
                    (i, one), _ = self.two()
                    if words == "hold":
                        self.stop_at_writer(one, words, "e")
                        self.release(i)
                    self.answer(one, words, trail(signed, (one, "e")))
                    tip, text = self.git("rev-parse", "refs/heads/" + self.branch), self.blob()
                    twice = "- **D90 — a: one · x:y**\n\n- **D90 — a: two · x:z**\n\n"
                    broken = c.commit(self.repo, self.branch, tip, text.replace("- **D", twice + "- **D", 1), "Web edit")
                    c.commit(self.repo, self.branch, broken, text, "Web edit")
                    self.read()
                    self.assertEqual(self.stands(i)[0], wanted)

        def test_a_title_edit_leaves_the_answer_to_the_road_that_gave_it(self):
            for signed, wanted in ((True, "go"), (False, "waiting")):
                with self.subTest(signed=signed):
                    self.setUp()
                    (i, one), _ = self.two()
                    self.answer(one, "A", trail(signed, (one, "e")))
                    self.answer(one, "A", "Web edit", title="go: Another name · " + i["key"])
                    self.read()
                    self.assertEqual(self.stands(i)[0], wanted)

        def test_a_refused_push_is_tried_again_with_its_road_and_grants_once(self):
            (i, one), (j, two) = self.two()
            hook, tip = self.origin / "hooks/pre-receive", self.state["cursor"]
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
            events = (one, "A", "ev-room", False), (two, "A", "ev-signed", True)
            self.assertEqual(set(self.drain(*events).values()), {"retry"})
            self.assertEqual((self.bstate["drained"], self.git("rev-parse", "refs/heads/" + self.branch)), ({}, tip))
            hook.unlink()
            self.assertEqual(set(self.drain(*events, bstate=self.bstate).values()), {"pushed"})
            self.assertEqual([road.event(b, n) for b, n in zip(self.bodies(tip), (two, one))], [("ev-signed", "signed"), ("ev-room", "room")])
            self.read()
            self.assertEqual((self.stands(i)[0], self.stands(j)[0]), ("waiting", "go"))
            self.assertEqual(set(self.drain(*events).values()), {"pushed"})   # a host with no receipts: known by the branch
            self.assertEqual(len(self.bodies(tip)), 2)

        def test_a_held_worktree_defers_the_answers_and_loses_no_road(self):
            (i, one), _ = self.two()
            tree, tip = self.root / "held", self.state["cursor"]
            self.git("worktree", "add", "-q", str(tree), self.branch)
            with patch.object(self.keel, "holder", return_value={"session": "abcdef0123", "age": 1}):
                self.assertEqual(self.drain((one, "A", "ev", True)), {"ev": "retry"})
            self.assertEqual((self.bstate["drained"], self.bodies(tip)), ({}, []))
            self.assertEqual(self.wait_cards(), [], "a session's hold asks nothing of the owner")
            self.assertFalse((self.repo / ".git/worktrees/held/claude").exists(), "no pending row that would strip the road")
            self.git("worktree", "remove", "--force", str(tree))
            self.assertEqual(self.drain((one, "A", "ev", True), bstate=self.bstate), {"ev": "pushed"})
            self.read()
            self.assertEqual(self.stands(i)[0], "go")

        def test_a_failed_second_commit_refuses_its_own_answers_alone(self):
            (_, one), (_, two) = self.two()
            hook = self.origin / "hooks/pre-receive"
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
            real, calls = h._drain_doc_road, []

            def torn(*args):
                calls.append(args)
                if len(calls) > 1:
                    raise subprocess.CalledProcessError(1, "git")
                return real(*args)
            with patch.object(h, "_drain_doc_road", torn):
                got = self.drain((one, "A", "ev-room", False), (two, "A", "ev-signed", True))
            self.assertEqual((got, set(self.bstate["drained"])), ({"ev-room": "refused", "ev-signed": "retry"}, {"ev-room"}))

        def test_a_stop_that_waits_in_the_ledger_is_known_by_its_commit(self):
            i, row = self.ledger()
            c.save(self.state)
            self.push()
            title, opts = "go: Idea · " + i["key"], list(zip("ABCD", ("go", "way:design", "hold", "kill")))
            say = lambda event, words="hold": answers.take(self.state, row["id"], title, words, opts, self.now + 5, "save", True, True, board=event)
            self.assertEqual(self.stop_at_writer(row["id"], "hold", "e"), "kept")
            kept = copy.deepcopy(self.state["words"])
            self.assertEqual((say("board:e"), self.state["words"]), (None, kept))
            self.state.setdefault("lifted", {})[i["key"]] = [self.state["words"].pop(i["key"])["event"]]
            self.assertEqual((say("board:e"), self.state["words"]), (None, {}))
            say("board:f")
            self.assertEqual(self.state["words"][i["key"]]["event"], "board:f")
            c.constrain([i], self.state, self.now + 6)
            self.assertEqual(self.stands(i), ("held", None, "board:f"))

        def test_another_doc_keeps_one_commit_for_both_roads_and_no_new_line(self):
            self.idea_page()
            tip = self.git("rev-parse", "refs/heads/" + self.branch)
            text = "# Doc\n\n" + "".join("- **%s — which?**\n  - A — alpha\n  - B — beta\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n" % d
                                         for d in ("D1", "D2"))
            with patch.object(c, "DOC", "docs/other.md"):
                tip = c.commit(self.repo, self.branch, tip, text, "Another doc")
            self.push()
            self.assertEqual(set(self.drain(("D1", "A", "e1", True), ("D2", "B", "e2", False), rel="docs/other.md").values()), {"pushed"})
            body, = self.bodies(tip)
            self.assertIn("Board-Event: e1\nBoard-Event: e2\nTaken-By: helm act", body)
            self.assertNotRegex(body, "Board-(Road|Item)")

        def test_a_worktree_left_with_work_unfinished_keeps_the_answers_waiting_for_a_while(self):
            (i, one), _ = self.two()
            tree = self.root / "held"
            self.git("worktree", "add", "-q", str(tree), self.branch)
            doc = tree / c.DOC
            was = doc.read_text()
            doc.write_text(was + "\nhalf a thought\n")
            self.assertEqual((self.drain((one, "kill", "ev", True)), self.bstate["drained"]), ({"ev": "retry"}, {}))
            self.assertEqual(len(self.wait_cards()), 1, "work left unfinished is the owner's to end")
            with patch.object(h, "RECEIPT_DAYS", -1):
                self.assertEqual(self.drain((one, "kill", "old", True)), {"old": "refused"})
            doc.write_text(was)
            self.assertEqual(self.drain((one, "kill", "ev", True)), {"ev": "pushed"})
            self.read()
            self.assertEqual(self.stands(i), ("held", None, "board:ev"))

        def test_a_worktree_whose_git_does_not_read_is_named_and_does_not_hold_the_answers_for_good(self):
            (i, one), _ = self.two()
            tree = self.root / "held"
            self.git("worktree", "add", "-q", str(tree), self.branch)
            link = (tree / ".git").read_text()
            (tree / ".git").unlink()
            self.assertEqual((self.drain((one, "kill", "ev", True)), self.bstate["drained"]), ({"ev": "retry"}, {}))
            self.assertIn("the git of the backlog's worktree held does not read", self.bstate["receipts"]["ev"]["why"])
            week = 8 * 86400   # an old answer that meets one unread pass waits on: the bound counts from the first of them
            say = lambda: self.drain((one, "kill", "old", True), bstate=self.bstate, at=time.time() - week)
            self.bstate = None
            self.assertEqual(say(), {"old": "retry"})
            with patch.object(self.keel, "holder", return_value={"session": "abcdef0123", "age": 1}):
                self.bstate["receipts"]["old"]["unread_since"] -= week
                self.assertEqual(say(), {"old": "retry"})
            self.assertNotIn("unread_since", self.bstate["receipts"]["old"], "a pass that reads the lock ends the count")
            self.assertEqual(say(), {"old": "retry"})
            self.bstate["receipts"]["old"]["unread_since"] -= week
            with patch.object(self.keel, "fetch", side_effect=self.keel.Stop("no network")):
                self.assertEqual(say(), {"old": "retry"})   # a pass that ends before the lock neither ends the count nor restarts it
            self.assertEqual(say(), {"old": "refused"})
            self.assertEqual(self.bstate["receipts"]["old"]["why"], "the git of worktree held has not read for 7 days: mend it there, then answer again")
            (tree / ".git").write_text(link)
            self.assertEqual(self.drain((one, "kill", "ev", True)), {"ev": "pushed"})
            self.read()
            self.assertEqual(self.stands(i), ("held", None, "board:ev"))

        def test_one_failed_list_of_the_worktrees_ends_no_wait(self):
            """keel lists them first and finds the held one; either of the drain's own lists may fail after that."""
            (i, one), _ = self.two()
            tree, real = self.root / "held", self.keel.git
            self.git("worktree", "add", "-q", str(tree), self.branch)
            hold = patch.object(self.keel, "holder", return_value={"session": "abcdef0123", "age": 1})
            for nth in (2, 3):
                for age in (0, 8 * 86400):
                    lists = []

                    def git(cwd, *a, **kw):
                        if a[:2] == ("worktree", "list"):
                            lists.append(a)
                            if len(lists) == nth:
                                return subprocess.CompletedProcess(a, 124, "", "timed out")
                        return real(cwd, *a, **kw)
                    with self.subTest(nth=nth, age=age), hold, patch.object(self.keel, "git", git):
                        self.assertEqual(self.drain((one, "kill", "old", True), at=time.time() - age), {"old": "retry"})
                        self.assertGreaterEqual(len(lists), nth)
                        self.assertIn("did not read", self.bstate["receipts"]["old"]["why"])
            self.assertEqual(self.drain((one, "kill", "old", True)), {"old": "pushed"})
            self.read()
            self.assertEqual(self.stands(i), ("held", None, "board:old"))

        def test_one_failed_read_of_a_clean_worktree_ends_no_old_answers_wait(self):
            """The read that fails is keel's own, its status or its first look at the lock, and the drain's own look answers."""
            (i, one), _ = self.two()
            tree, real, blob = self.root / "held", self.keel.git, self.keel._read_git_blob
            self.git("worktree", "add", "-q", str(tree), self.branch)
            say = lambda: self.drain((one, "kill", "old", True), bstate=self.bstate, at=time.time() - 8 * 86400)
            self.bstate = None

            def late(top, ref, *a, **kw):   # the landing guard reads by ref, before the lock; the doc after it is read by commit
                return blob(top, ref, *a, **kw) if ref.startswith("refs/") else ("unread", None)
            with patch.object(self.keel, "holder", return_value={"session": "abcdef0123", "age": 1}):
                self.assertEqual(say(), {"old": "retry"})
            for failing in ("status", "--absolute-git-dir"):
                left = [1]

                def git(cwd, *a, **kw):
                    if failing in a and str(cwd) == str(tree) and left:
                        left.pop()
                        return subprocess.CompletedProcess(a, 124, "", "timed out")
                    return real(cwd, *a, **kw)
                with self.subTest(failing), patch.object(self.keel, "git", git):
                    self.assertEqual((say(), left), ({"old": "retry"}, []))
                    self.assertIn("does not read", self.bstate["receipts"]["old"]["why"])
                self.bstate["receipts"]["old"]["unread_since"] -= 8 * 86400
                with patch.object(self.keel, "_read_git_blob", late):
                    self.assertEqual(say(), {"old": "retry"})   # the lock and the status read, the doc after them did not
                self.assertNotIn("unread_since", self.bstate["receipts"]["old"])
            self.assertEqual(say(), {"old": "pushed"})
            self.read()
            self.assertEqual(self.stands(i), ("held", None, "board:old"))

        def test_the_backlogs_path_on_another_branch_is_a_doc_like_the_rest(self):
            self.assertTrue(h._is_backlog("docs/./backlog/backlog.md", self.branch))
            for rel, branch in ((c.DOC, "claude/other/topic-backlog"), (c.DOC, self.branch + "-raw"), ("docs/other.md", self.branch)):
                self.assertFalse(h._is_backlog(rel, branch), (rel, branch))

        def test_a_rooms_answer_leaves_its_card_owed_and_a_signed_one_does_not(self):
            (_, one), (_, two) = self.two()
            text = self.git("show", "refs/heads/%s:%s" % (self.branch, c.DOC))
            _, fields = c.helmlib.doc_decisions(self.keel, text, {one, two})
            root = self.root / "cache"
            root.mkdir()
            key = "demo@%s:%s#" % (self.branch, c.DOC)
            ask = types.SimpleNamespace(branch_run_going=lambda *a: None)
            with patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(self.root / "actions.jsonl"), "PLAN_NO_DEPLOY": "1"}), \
                    patch.object(h, "_keel", return_value=self.keel), patch.object(h, "_ask_mod", return_value=ask), \
                    patch.object(c.helmlib, "repo_tops", return_value={"demo": [self.repo]}), \
                    patch.object(c.helmlib, "guard_unread", return_value=False), patch.object(c.helmlib, "board_strips", return_value=False):
                for ident, item, more in (("room", one, {}), ("ours", two, {"road": "board (signed)"})):
                    h.append_local_action({"v": 1, "id": ident, "kind": "answer", "key": key + item, "hash": fields[item]["hash"],
                                           "text": "A", "at": time.time(), **more}, root)
                got = h.act_drain(root=root)["receipts"]
            self.assertEqual([got[i]["state"] for i in ("room", "ours")], ["pushed", "pushed"])
            self.assertNotIn("hash", got["room"])   # board.js counts a card answered by its hash alone (doneMap)
            self.assertIn("a yes needs", got["room"]["why"])
            self.assertEqual((got["ours"]["hash"], got["ours"].get("why")), (fields[two]["hash"], None))

        def test_a_held_worktree_still_takes_feedback_as_a_pending_row(self):
            (_, one), _ = self.two()
            tree, taken = self.root / "held", []
            self.git("worktree", "add", "-q", str(tree), self.branch)
            ask = types.SimpleNamespace(branch_run_going=lambda *a: None, PendingAnswered=KeyError,
                                        add_pending=lambda *a, **kw: taken.append((a[2], kw["event"])) or True)
            key = "demo@%s:%s" % (self.branch, c.DOC)
            rows_ = [({"v": 1, "id": ident, "kind": kind, "key": key, "text": "A", "at": time.time()}, True, "Sam", "demo", self.branch, c.DOC, item)
                     for ident, kind, item in (("a", "answer", one), ("f", "feedback", "feedback"))]
            state = {"drained": {}, "receipts": {}}
            with patch.object(self.keel, "holder", return_value={"session": "abcdef0123", "age": 1}), patch.object(h, "_hail_holder", return_value="no hail"):
                self.drained(key, rows_, state, ask)
            self.assertEqual((taken, set(state["drained"]), state["receipts"]["a"]["state"]), ([("feedback", "f")], {"f"}, "retry"))

        # ---- a room's yes gives way (idea-start S32)

        def step(self, action="approve"):
            """A step asked for ACTION beside what the page holds, on origin too: (its key, its number)."""
            i = next((x for x in self.doc["items"] if x["key"] == self.item("two", "word")["key"]), None)
            if action == "sail":
                i = next(x for x in self.doc["items"] if x["key"] == self.item("one", "sailing")["key"])
            elif action == "release":
                self.state["words"][i["key"]] = {"word": "hold", "at": self.now, "sha": None}
                i.update(group="blocked", blocked=True)
                text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel)
                self.state["cursor"] = c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), text, "a pass")
            self.push()
            self.assertEqual(self.state["numbers"][i["key"]]["action"], action)
            return i["key"], self.state["numbers"][i["key"]]["id"]

        def again(self, tip, state):
            self.git("update-ref", "refs/heads/" + self.branch, tip)
            self.push()
            self.git("fetch", "-q", "origin")
            self.state = copy.deepcopy(state)

        def base(self):
            return self.git("rev-parse", "refs/heads/" + self.branch), copy.deepcopy(self.state)

        def word_of(self, key):
            return (self.state["words"].get(key) or {}).get("word")

        def box(self, ident):
            return c.folded(c.on_page(self.keel, self.blob()).get(ident))

        def test_one_answer_of_a_pass_stands_whatever_order_they_come_in(self):
            """A stop beats a yes on either road, a signed stop a room's, a signed yes a room's, then the newer; NAME: (words, signed)."""
            (i, one), _ = self.two()
            tip, state = self.base()
            final = re.search(r"FINAL_RE = /(.+?)/;", (Path(h.HERE) / "board.js").read_text())[1]
            for events, kept, wanted in (((("A", False), ("A", True)), 1, "go"), ((("A", False), ("hold", True)), 1, "held"),
                                         ((("hold", False), ("A", True)), 0, "held"), ((("not now", False), ("B", True)), 0, "held"),
                                         ((("kill", False), ("C", True)), 1, "held"), ((("hold", False), ("not now", True)), 1, "held"),
                                         ((("hold", True), ("A", True)), 0, "held"), ((("hold", False), ("A", False)), 0, "held"),
                                         ((("A", True), ("hold", False), ("A", False)), 1, "held"), ((("A", True), ("hold", False), ("kill", True)), 2, "held"),
                                         # words keel cannot write into a box are no answer
                                         ((("> not yet", False), ("A", True)), 1, "go"), ((("---", False), ("A", True)), 1, "go"),
                                         ((("> not yet", True), ("hold", False)), 1, "held")):
                rows_ = [(one, words, "e%d" % n, signed) for n, (words, signed) in enumerate(events)]
                for order in itertools.permutations(rows_):
                    with self.subTest([e[1:] for e in order]):
                        self.again(tip, state)
                        self.assertEqual(self.drain(*order), {e[2]: "pushed" if e is rows_[kept] else "refused" for e in rows_})
                        for lost in (e[2] for e in rows_ if e is not rows_[kept]):
                            self.assertRegex(self.bstate["receipts"][lost]["why"], final)   # its draft leaves the board
                        self.assertEqual([road.event(b, one) for b in self.bodies(tip)], [("e%d" % kept, "signed" if rows_[kept][3] else "room")])
                        self.read()
                        self.assertEqual(self.stands(i)[0], wanted)

        def test_of_two_answers_of_one_kind_the_newer_stands(self):
            (i, one), _ = self.two()
            self.assertEqual(self.drain((one, "A", "e1", False), (one, "B", "e2", False)), {"e1": "refused", "e2": "pushed"})
            self.assertEqual(self.drain((one, "B", "e3", True), (one, "B", "e4", True)), {"e3": "refused", "e4": "pushed"})
            self.read()
            self.assertEqual(self.stands(i)[:2], ("go", "way:design"))

        def test_two_signed_choices_that_differ_hold_the_idea(self):
            (i, one), _ = self.two()
            self.assertEqual(self.drain((one, "A", "e1", True), (one, "B", "e2", True)), {"e1": "refused", "e2": "refused"})
            self.state = c.load()   # the writer's stop is on the disk, which reload() would write over
            self.read()
            self.assertEqual(self.stands(i)[0], "held")

        def test_a_steps_words_are_judged_as_the_course_reads_them(self):
            for action, room, wanted in (("approve", "= recommended", "hold"), ("approve", "A, as recommended", "approve"), ("approve", "looks good", "approve"),
                                         ("approve", "kill", "kill"), ("sail", "not now", "hold"), ("release", "= recommended", "hold"), ("release", "not now", None)):
                self.setUp()
                key, ident = self.step(action)
                tip, state = self.base()
                for first in (True, False):
                    with self.subTest(action=action, room=room, first=first):
                        self.again(tip, state)
                        events = [(ident, room, "room", False), (ident, "A", "ours", True)]
                        self.drain(*events if first else events[::-1])
                        self.read()
                        self.assertEqual(self.word_of(key), wanted)

        def test_a_signed_answer_after_a_rooms_yes_is_taken_and_a_stop_on_any_road(self):
            (i, one), _ = self.two(self.item("two", "word"))
            key, two = self.step()
            tip, state = self.base()
            for by, read in itertools.product(("board", "page"), (False, True)):
                for signed, words, idea, step in ((True, "A", "go", "approve"), (True, "hold", "held", "hold"), (False, "hold", "held", "hold"),
                                                  (True, "C", "held", "kill"), (False, "A", "waiting", None)):
                    with self.subTest(by=by, read=read, signed=signed, words=words):
                        self.again(tip, state)
                        page = [c.helmlib.doc_decisions(self.keel, self.blob(), {n})[1][n]["hash"] for n in (one, two)]
                        if by == "board":
                            self.drain((one, "A", "r1", False), (two, "A", "r2", False))
                        else:
                            body = "A Save\n\n%s\nSaved-By: (a comment by another account)\nSaved-Event: %s\nSaved-Items: %s"
                            for n in (one, two):
                                self.answer(n, "A", body % (self.keel.TAKEN_BY, "0" * 64, n))
                            self.push()
                        self.assertEqual(page, [c.helmlib.doc_decisions(self.keel, self.blob(), {n})[1][n]["hash"] for n in (one, two)])
                        if read:
                            self.read()
                        got = self.drain((one, words, "e1", signed), (two, words, "e2", signed))
                        self.assertEqual(set(got.values()), {"pushed" if idea != "waiting" else "refused"})
                        self.read()
                        self.assertEqual((self.stands(i)[0], self.word_of(key)), (idea, step))
                        if idea != "waiting":   # a host with no receipts finds the event, though the commit may change no line
                            self.assertEqual(set(self.drain((one, words, "e1", signed), (two, words, "e2", signed)).values()), {"pushed"})

        def refused(self, *idents):
            for words, signed in (("B", True), ("hold", False), ("hold", True), ("kill", True)):
                with self.subTest(words=words, signed=signed):
                    self.assertEqual(set(self.drain(*((n, words, "%s-%s-%s" % (n, words, signed), signed) for n in idents)).values()), {"refused"})

        def test_an_owners_answer_is_never_replaced(self):
            for first, choice, passed in (("A", "go", False), ("A", "go", True), ("go", "go", True), ("way:design", "way:design", True)):
                self.setUp()
                (i, one), _ = self.two(self.item("two", "word"))
                key, two = self.step()
                self.drain((one, first, "e1", True), (two, "A", "e2", True))
                if passed:   # the pass writes a standing choice as its letter
                    self.read()
                    self.next_page()
                    self.push()
                with self.subTest(first=first, passed=passed):
                    self.refused(one, two)
                    self.read()
                    self.assertEqual((self.stands(i)[:2], self.word_of(key)), (("go", choice), "approve"))

        def test_a_box_whose_author_no_version_proves_stays_closed(self):
            """The room gave the same words there before: a later commit that may be the owner's is not read past."""
            (i, one), _ = self.two()
            self.drain((one, "A", "room", False))
            self.answer(one, "", "a pass")
            twice = "- **D90 — a: one · x:y**\n\n- **D90 — a: two · x:z**\n\n"
            text, parent = self.keel.merge(self.blob(), {"items": {one: "A"}, "comments": [], "feedback": ""})[0], self.base()[0]
            broken = c.commit(self.repo, self.branch, parent, text.replace("- **D", twice + "- **D", 1), "x")   # answered and broken in one edit
            c.commit(self.repo, self.branch, broken, text, "x")
            self.push()
            self.refused(one)
            for body in ("Web edit", "A session's\n\nCo-Authored-By: Codex", DRAINED % "Board-Event: old\n"):
                self.setUp()
                (i, one), _ = self.two()
                self.answer(one, "A", body)
                self.push()
                with self.subTest(body=body):
                    self.refused(one)

        def test_a_doc_that_came_in_with_its_answers_names_no_author(self):
            (_, one), _ = self.two()
            text, root = self.blob(), self.git("rev-list", "--max-parents=0", "refs/heads/" + self.branch)
            with_a = self.keel.merge(text, {"items": {one: "A"}, "comments": [], "feedback": ""})[0]
            sha = c.commit(self.repo, self.branch, self.base()[0], with_a, "x")
            self.git("update-ref", "refs/heads/" + self.branch, self.git("commit-tree", sha + "^{tree}", "-p", root, "-F", "-", data=trail(False, (one, "e"))))
            self.push()
            self.refused(one)

        def unread(self, *words):
            """git as it is, but for the first call that starts with WORDS, which does not answer."""
            real, left = c.git, [words]

            def git(repo, *args, **kw):
                if left and args[:len(words)] == words:
                    left.clear()
                    if kw.get("optional"):
                        return None
                    raise c.Unread("helm backlog: Course git operation refused; no build started")
                return real(repo, *args, **kw)
            return patch.object(c, "git", git)

        def test_a_history_that_does_not_read_keeps_the_answers_for_the_next_pass(self):
            (i, one), (_, two) = self.two()
            self.drain((one, "A", "room", False))
            self.drain((two, "A", "other", False))
            tip = self.base()[0]
            for words in (("rev-list",), ("show", self.git("rev-parse", tip + "^") + ":" + c.DOC), ("show", "-s")):
                with self.subTest(words), self.unread(*words):
                    self.assertEqual((self.drain((one, "A", "e", True)), self.bstate["drained"], self.base()[0]), ({"e": "retry"}, {}, tip))
            self.assertEqual(self.drain((one, "A", "e", True)), {"e": "pushed"})
            self.read()
            self.assertEqual(self.stands(i)[0], "go")

        def test_a_signed_yes_in_the_rooms_words_survives_a_refused_push(self):
            """Its commit changes no line, so only a whole read of the branch finds its event."""
            (i, one), _ = self.two()
            self.drain((one, "A", "room", False))
            hook, tip, real = self.origin / "hooks/pre-receive", self.base()[0], h._board_events_on
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
            calls = []

            def events(*args, **kw):
                calls.append(kw)
                return real(*args, **kw) if len(calls) < 3 else None
            with patch.object(h, "_board_events_on", events):   # the read after the push fails too
                self.assertEqual((self.drain((one, "A", "e", True)), self.bstate["drained"]), ({"e": "retry"}, {}))
            self.assertEqual((len(calls), self.base()[0]), (3, tip))
            hook.unlink()
            commit = self.keel.plumb_commit

            def raced(*args, **kw):   # another host's push of this very event won: origin holds it, this push is refused
                sha, _ = commit(*args, **kw)
                return sha, "not pushed: rejected"
            with patch.object(self.keel, "plumb_commit", raced):
                self.assertEqual(self.drain((one, "A", "e", True), bstate=self.bstate), {"e": "pushed"})
            self.read()
            self.assertEqual((self.stands(i)[0], self.idea_row(i)["grant"]["event"]), ("go", "board:e"))

        def test_a_go_from_before_the_rows_is_proved_by_a_signed_commit_that_changed_no_word(self):
            i, row = self.ledger()
            taken = lambda sha: dict(sha=sha, word="go", proposal=row["proposal"])
            for body, wanted in ((trail(True, (row["id"], "e")), True), (trail(False, (row["id"], "e")), False), ("Web edit", False)):
                self.assertEqual(c.proved(self.state, i["key"], taken(self.answer(row["id"], "A", body))), wanted, body)

        def test_a_board_hold_answers_the_release_question_as_a_typed_one_does(self):
            for words, signed, writer in (("hold", True, False), ("B", True, False), ("hold", False, False), ("hold", True, True), ("B", False, True)):
                with self.subTest(words=words, signed=signed, writer=writer):
                    self.setUp()
                    i, ident = self.asked_release()
                    self.push()
                    if writer:
                        self.assertEqual(self.stop_at_writer(ident, words, "e1", signed), "applied")
                    self.assertEqual(self.drain((ident, words, "e1", signed)), {"e1": "pushed"})
                    self.read()
                    for _ in range(2):
                        box = next(it for it in self.keel.parse(self.next_page())[1] if i["key"] in it["title"])
                        self.assertEqual((box["id"], box["answer"].strip()), (ident, words), "the same question, answered")
                        self.assertEqual(self.stands(i), ("held", None, "board:e1"))
                    self.push()
                    self.assertEqual(self.drain((ident, "hold", "e2", signed)), {"e2": "refused"})
                    if writer:
                        time.sleep(1.1)   # a commit's time is whole seconds: the release below is a later one
                    self.pull_events(self.saves(("Sam", {ident: "A"})))
                    self.assertEqual(self.stands(i)[0], "waiting", "the owner's release still counts")

        def test_a_release_typed_after_a_board_hold_lifts_it_in_the_same_pass(self):
            for writer in (False, True):
                with self.subTest(writer=writer):
                    self.setUp()
                    i, ident = self.asked_release()
                    self.push()
                    if writer:
                        self.stop_at_writer(ident, "hold", "e1")
                        time.sleep(1.1)   # a commit's time is whole seconds: the release below is a later one
                    self.drain((ident, "hold", "e1", True))
                    self.now = time.time() + 2
                    self.answer(ident, "A", "Web edit")
                    self.read()
                    self.assertEqual((self.stands(i)[0], self.cards(ident)), ("waiting", []))

        def test_a_signed_release_lifts_a_rooms_hold_on_the_release_question(self):
            for read in (False, True):
                with self.subTest(read=read):
                    self.setUp()
                    i, ident = self.asked_release()
                    self.push()
                    self.drain((ident, "hold", "room", False))
                    if read:
                        self.read()
                        self.next_page()
                        self.push()
                    self.assertEqual(self.drain((ident, "A", "guest", False)), {"guest": "refused"})
                    self.assertEqual(self.drain((ident, "A", "ours", True)), {"ours": "pushed"})
                    self.now = time.time() + 2
                    self.read()
                    self.assertEqual((self.stands(i)[0], self.cards(ident)), ("waiting", []))
                    self.setUp()
                    key, ident = self.step("release")
                    self.drain((ident, "hold", "room", False))
                    if read:
                        self.read()
                    self.assertEqual(self.drain((ident, "A", "ours", True)), {"ours": "pushed"})
                    self.read()
                    self.assertIsNone(self.word_of(key))

        def test_a_rooms_stop_on_any_other_question_stands_over_a_signed_yes(self):
            (i, one), _ = self.two(self.item("two", "word"))
            key, two = self.step()
            self.drain((one, "hold", "r1", False), (two, "hold", "r2", False))
            self.assertEqual(self.drain((one, "A", "e1", True), (two, "A", "e2", True)), {"e1": "refused", "e2": "refused"})
            self.read()
            self.assertEqual((self.stands(i)[0], self.word_of(key)), ("held", "hold"))

        def test_a_save_on_a_step_supersedes_a_rooms_yes_read_or_not(self):
            for who, action, words, wanted in (("Sam", "approve", "A", "approve"), ("Sam", "approve", "hold", "hold"), ("Sam", "approve", "kill", "kill"),
                                               ("Guest", "approve", "hold", "hold"), ("Guest", "sail", "hold", "hold"), ("Guest", "sail", "kill", "kill"),
                                               ("Guest", "approve", "A", None), ("Guest", "approve", "approve", None)):
                for read in (False, True):
                    with self.subTest(who=who, action=action, words=words, read=read):
                        self.setUp()
                        key, ident = self.step(action)
                        page = self.saves((who, {ident: words}))
                        self.drain((ident, "A", "ev-room", False))
                        if read:
                            self.read()
                        self.pull_events(page)
                        self.read()
                        self.assertEqual(self.word_of(key), wanted)

        def test_a_save_on_a_step_keeps_a_stop_and_the_owners_own_answer(self):
            for first, signed, who, words, wanted in (("hold", False, "Sam", "A", "hold"), ("A", True, "Guest", "hold", "approve"), ("A", True, "Sam", "hold", "approve")):
                with self.subTest(first=first, signed=signed, who=who, words=words):
                    self.setUp()
                    key, ident = self.step()
                    page = self.saves((who, {ident: words}))
                    self.drain((ident, first, "ev", signed))
                    self.pull_events(page)
                    self.assertEqual((self.word_of(key), self.box(ident)), (wanted, first))

        def test_an_old_tabs_save_does_not_approve_a_step_again(self):
            """Its box is sent as the page showed it, over one that a pass emptied once the approve was spent, a room's yes in it or not."""
            for room in (False, True):
                with self.subTest(room=room):
                    self.setUp()
                    key, ident = self.step()
                    self.answer(ident, "A", "Web edit")
                    self.push()
                    self.read()
                    self.assertEqual(self.word_of(key), "approve")
                    page = self.saves(("Sam", {ident: "A"}))
                    page[0]["data"]["feedback"] = "One more thing."
                    c.save(self.state)
                    self.assertIsNone(c.spend_approve(key))
                    self.state = c.load()
                    self.answer(ident, "", "a pass\n\nMarked-By: helm")
                    self.push()
                    if room:
                        self.assertEqual(self.drain((ident, "approve", "room", False)), {"room": "pushed"})
                    self.read()
                    self.pull_events(page)
                    self.assertIn("One more thing.", self.blob())
                    self.assertEqual((self.word_of(key), self.box(ident)), (None, "approve" if room else ""))

        def test_a_tab_that_gave_a_spent_approve_sends_only_a_note_over_a_rooms_yes(self):
            """Its page showed an empty box, so the approve it sends again differs from that; the owner gave it already."""
            key, ident = self.step()
            first, again = self.saves(*[("Sam", {ident: "A"})] * 2)
            again["data"]["feedback"] = "One more thing."
            self.pull_events([first])
            self.assertEqual(self.word_of(key), "approve")
            c.save(self.state)
            self.assertIsNone(c.spend_approve(key))
            self.state = c.load()
            self.answer(ident, "", "a pass\n\nMarked-By: helm")
            self.push()
            self.assertEqual(self.drain((ident, "approve", "room", False)), {"room": "pushed"})
            self.read()
            self.pull_events([again])
            self.assertIn("One more thing.", self.blob())
            self.assertEqual((self.word_of(key), self.box(ident)), (None, "approve"))

        def test_a_rooms_stop_stands_on_an_idea_whose_title_was_edited(self):
            for title in ("Go: Idea · %s", "Name · %s", "Idea, reworded", "go: Idea reworded", "go: Idea · reworded"):
                self.setUp()
                (i, one), _ = self.two()
                self.answer(one, "", "Web edit", title=title.replace("%s", i["key"]))
                self.push()
                tip, state = self.base()
                for words, first in itertools.product(("hold", "C", "not now"), (True, False)):
                    with self.subTest(title=title, words=words, first=first):
                        self.again(tip, state)
                        events = [(one, words, "room", False), (one, "A", "ours", True)]
                        self.assertEqual(self.drain(*events if first else events[::-1]), {"room": "pushed", "ours": "refused"})
                        self.read()
                        self.assertEqual(self.stands(i), ("held", None, "board:room"))
                with self.subTest(title=title, words="a room's yes, then its hold"):
                    self.again(tip, state)
                    self.drain((one, "A", "yes", False))
                    self.assertEqual(self.drain((one, "C", "stop", False)), {"stop": "pushed"})
                    self.read()
                    self.assertEqual(self.stands(i), ("held", None, "board:stop"))

        def test_a_save_in_a_rooms_words_is_the_owners_answer_and_a_guests_is_not(self):
            for who, after in (("Sam", "refused"), ("Guest", "pushed")):
                with self.subTest(who=who):
                    self.setUp()
                    (i, one), _ = self.two(self.item("two", "word"))
                    key, two = self.step()
                    page = self.saves((who, {one: "A", two: "A"}))
                    self.drain((one, "A", "r1", False), (two, "A", "r2", False))
                    self.pull_events(page)
                    self.push()
                    self.assertEqual((self.stands(i)[0], self.word_of(key)), ("go", "approve") if who == "Sam" else ("waiting", None))
                    self.assertEqual(self.drain((one, "hold", "h1", False), (two, "B", "h2", True)), {"h1": after, "h2": after})

        def test_a_guests_repeat_of_the_owners_yes_does_not_make_it_the_guests(self):
            (i, one), _ = self.two(self.item("two", "word"))
            key, two = self.step()
            page = self.saves(("Guest", {one: "A", two: "A"}))
            self.drain((one, "A", "e1", True), (two, "A", "e2", True))
            self.pull_events(page)
            self.push()
            self.refused(one, two)
            self.assertEqual((self.stands(i)[0], self.word_of(key)), ("go", "approve"))

        def test_an_owners_other_choice_after_a_signed_yes_in_a_rooms_words_holds(self):
            """The signed yes changed no line, and no pass has read it: an old tab's other choice is still a second one."""
            (i, one), _ = self.two()
            page = self.saves(("Sam", {one: "B"}))
            self.drain((one, "A", "room", False))
            self.drain((one, "A", "ours", True))
            self.pull_events(page)
            self.assertEqual((self.stands(i)[0], answers.CHANGED in self.cards(one), self.box(one)), ("held", True, "A"))

        def test_one_event_id_on_two_questions_opens_only_the_rooms(self):
            """A sender names its own ids: a stop that replaces a room's yes on one question replaces no owner's answer on another."""
            (i, one), _ = self.two(self.item("two", "word"))
            key, two = self.step()
            self.drain((one, "A", "room", False))
            self.drain((two, "A", "ours", True))
            self.drain((one, "hold", "same", False), (two, "kill", "same", False))
            self.read()
            self.assertEqual((self.stands(i)[0], self.word_of(key), self.box(two)), ("held", "approve", "A"))

        def test_a_release_saved_before_a_signed_hold_in_the_boxs_words_does_not_lift_it(self):
            """The page showed a room's hold already, so the owner's signed one changed no line: a newer page's release counts."""
            for idea, read in itertools.product((True, False), (True, False)):
                with self.subTest(idea=idea, read=read):
                    self.setUp()
                    key, ident = self.asked_release() if idea else self.step("release")
                    self.push()
                    held = lambda: self.stands(key)[0] == "held" if idea else self.word_of(key) == "hold"
                    self.drain((ident, "hold", "room", False))
                    page = self.saves(*[("Sam", {ident: "A"})] * 3)
                    for sv, later in zip(page, (0, 1200, 2400)):   # the tab sends its boxes again with each later Save
                        sv["at"] = c.dt.datetime.fromtimestamp(self.now + later, c.dt.timezone.utc).isoformat()
                    self.assertEqual(self.drain((ident, "hold", "ours", True)), {"ours": "pushed"})
                    if read:
                        self.read()
                    for pulled in (page[:2], page[2:]):   # two in one pull, and one in the next
                        self.pull_events(pulled)
                        self.assertEqual((held(), self.box(ident), answers.SIGNED in self.cards(ident)), (True, "hold", True))
                    time.sleep(1.1)   # a commit's time is whole seconds
                    newer = self.saves(("Sam", {ident: "A"}))
                    newer[0]["seq"] = 4
                    self.pull_events(newer)
                    self.assertFalse(held())

        def test_a_release_from_an_empty_page_leaves_a_hold_signed_in_a_guests_words(self):
            for idea, read in itertools.product((True, False), (True, False)):
                with self.subTest(idea=idea, read=read):
                    self.setUp()
                    key, ident = self.asked_release() if idea else self.step("release")
                    self.push()
                    guest, page = self.saves(("Guest", {ident: "hold"}), ("Sam", {ident: "A"}))
                    self.pull_events([guest])
                    self.push()
                    with patch.object(self.keel, "owner_viewer", side_effect=lambda v: v == "Sam"):
                        self.assertEqual(self.drain((ident, "hold", "ours", True)), {"ours": "pushed"})
                    if read:
                        self.read()
                    self.pull_events([page])
                    self.assertEqual("held" if idea else "hold", self.stands(key)[0] if idea else self.word_of(key))
                    self.assertEqual((self.box(ident), answers.SIGNED in self.cards(ident)), ("hold", True))

        def test_an_older_release_leaves_a_signed_hold_under_a_guests_yes(self):
            for idea, sent in itertools.product((True, False), (1, 2)):
                with self.subTest(idea=idea, sent=sent):
                    self.setUp()
                    key, ident = self.asked_release() if idea else self.step("release")
                    self.push()
                    held = lambda: self.stands(key)[0] == "held" if idea else self.word_of(key) == "hold"
                    old = self.saves(*[("Sam", {ident: "A"})] * 2)
                    self.drain((ident, "hold", "ours", True))
                    self.read()
                    if sent == 2:
                        self.pull_events(old[:1])
                    guest = self.saves(("Guest", {ident: "A"}))
                    guest[0]["seq"], old[1]["seq"] = 2, 3
                    self.pull_events(guest)
                    self.pull_events(old[1:])
                    self.assertEqual((held(), answers.SIGNED in self.cards(ident)), (True, True))
                    self.next_page()   # a pass empties the guest's word out of the box
                    self.push()
                    self.assertTrue(held())
                    time.sleep(1.1)   # a commit's time is whole seconds
                    newer = self.saves(("Sam", {self.state["numbers"][key["key"] if idea else key]["id"]: "A"}))
                    newer[0]["seq"] = 4
                    self.pull_events(newer)
                    self.assertFalse(held())

        def test_a_tab_that_only_sends_a_rooms_yes_back_gets_no_card_over_a_signed_hold(self):
            for idea in (True, False):
                with self.subTest(idea=idea):
                    self.setUp()
                    key, ident = self.asked_release() if idea else self.step("release")
                    self.push()
                    self.drain((ident, "A", "room", False))
                    page = self.saves(("Sam", {ident: "A"}))
                    self.drain((ident, "hold", "ours", True))
                    self.pull_events(page)
                    self.assertEqual(self.box(ident), "hold")
                    self.assertFalse({answers.SIGNED, answers.LATER} & set(self.cards(ident)))

        def test_an_older_release_leaves_a_hold_signed_in_a_rooms_words_and_respelled_since(self):
            for signed, wanted in ((True, "held"), (False, "waiting")):
                with self.subTest(signed=signed):
                    self.setUp()
                    i, ident = self.asked_release()
                    self.push()
                    page = self.saves(("Sam", {ident: "A"}))
                    start = self.now
                    page[0]["at"] = c.dt.datetime.fromtimestamp(start + 400, c.dt.timezone.utc).isoformat()
                    when = lambda later: patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (start + later))
                    with when(0):
                        self.drain((ident, "hold", "room", False))
                    if signed:
                        with when(500):
                            self.assertEqual(self.drain((ident, "hold", "ours", True)), {"ours": "pushed"})
                    with when(560):
                        self.answer(ident, "A", "A respelling\n\nCo-Authored-By: Codex")
                    with when(600):
                        self.pull_events(page)
                    self.assertEqual(self.stands(i)[0], wanted)

        def test_a_save_from_a_page_with_an_answer_of_two_lines_replaces_a_rooms_yes(self):
            for words, wanted in (("hold", "hold"), ("kill", "kill"), ("A", "approve")):
                with self.subTest(words=words):
                    self.setUp()
                    key, ident = self.step()
                    self.answer(ident, "line one\nline two")
                    page = self.saves(("Sam", {ident: words}))
                    self.read()
                    self.next_page()
                    self.assertEqual(self.box(ident), "")
                    self.push()
                    self.drain((ident, "A", "room", False))
                    self.pull_events(page)
                    self.assertEqual(self.word_of(key), wanted)

        def test_words_that_pick_nothing_reach_a_steps_box_over_a_signed_hold_in_its_words(self):
            key, ident = self.step("release")
            self.drain((ident, "hold", "room", False))
            guest, page = self.saves(("Guest", {ident: "not yet, wait for the vendor"}), ("Sam", {ident: "not yet, wait for the vendor"}))
            self.drain((ident, "hold", "ours", True))
            self.pull_events([guest])
            self.assertEqual((self.word_of(key), self.box(ident)), ("hold", "hold"))   # a guest's words replace no owner's answer
            self.pull_events([page])
            self.assertEqual((self.word_of(key), self.box(ident)), ("hold", "not yet, wait for the vendor"))
            self.assertNotIn(answers.SIGNED, self.cards(ident))

        def test_a_release_from_a_page_older_than_a_rooms_hold_leaves_it(self):
            """The owner's page did not show the hold: it stands, and a page that shows it releases it."""
            key, ident = self.step("release")
            page = self.saves(("Sam", {ident: "A"}))
            self.drain((ident, "hold", "room", False))
            self.pull_events(page)
            self.assertEqual((self.word_of(key), self.box(ident)), ("hold", "hold"))
            newer = self.saves(("Sam", {ident: "A"}))
            newer[0]["seq"] = 2
            self.pull_events(newer)
            self.assertIsNone(self.word_of(key))

    for name in answer_cases.BORROWED:
        setattr(Road, name, course.__dict__[name])
    return Road

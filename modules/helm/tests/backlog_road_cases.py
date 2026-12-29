"""Two roads (idea-start S23): the board's own drain commits onto the real scratch branch of test_backlog_course's fixture,
and the Course reader judges those commits. Only the queue, the guard list and the page transport are stand-ins."""
import copy
import os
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

        def test_of_two_answers_to_one_question_the_newer_stands_on_either_road(self):
            (i, one), _ = self.two()
            tip, state = self.state["cursor"], copy.deepcopy(self.state)
            for first, last, wanted in ((("A", "room", False), ("B", "ours", True), "go"), (("A", "ours", True), ("B", "room", False), "waiting"),
                                        (("A", "ours", True), ("hold", "room", False), "held")):
                with self.subTest(first=first, last=last):
                    self.git("update-ref", "refs/heads/" + self.branch, tip)
                    self.push()
                    self.git("fetch", "-q", "origin")
                    self.state = copy.deepcopy(state)
                    self.assertEqual(self.drain((one, *first), (one, *last)), {first[1]: "refused", last[1]: "pushed"})
                    self.assertEqual([road.event(b, one) for b in self.bodies(tip)], [(last[1], "signed" if last[2] else "room")])
                    self.read()
                    self.assertEqual(self.stands(i)[0], wanted)

    for name in answer_cases.BORROWED:
        setattr(Road, name, course.__dict__[name])
    return Road

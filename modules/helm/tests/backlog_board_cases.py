"""One board event at the backlog's writer (idea-start S20), on test_backlog_course's fixture: a real state file and lock."""
import copy
import errno
import os
import signal
import unittest
from unittest.mock import patch

import backlog_answer_cases as answer_cases
import backlog_answers as answers
import backlog_board as board
import backlog_course as c
import backlog_rows as rows

SECRET = "not now, says the private note"


def cases(course):
    Answers = answer_cases.cases(course)

    class Board(unittest.TestCase):
        setUpClass = classmethod(course.setUpClass.__func__)
        tearDownClass = classmethod(course.tearDownClass.__func__)
        ledger, granted, asked_release, next_page = Answers.ledger, Answers.granted, Answers.asked_release, Answers.next_page

        def entry(self, item, text="hold", ident="ev", signed=True, **more):
            return dict(dict(id=ident, doc="demo@%s:%s" % (self.branch, c.DOC), item=item, text=text, signed=signed), **more)

        def send(self, item, text, ident="ev", signed=True, **more):
            """The outcome, with the reply's binding checked and the state read back as a fresh process would."""
            entry = self.entry(item, text, ident, signed, **more)
            reply = board.board_stop(entry)
            self.assertEqual({k: reply[k] for k in ("version", "id", "item", "digest", "settled")}, {
                "version": 1, "id": ident, "item": item, "digest": board.board_inbox.digest(entry),
                "settled": reply["outcome"] not in board.OWED})
            self.assertNotIn("private note", str(reply))
            self.state = c.load()
            return reply["outcome"]

        def file(self):
            return c.state_path().read_bytes()

        def cards(self):
            return [k["why"] for k in self.state["cards"]]

        def change(self, i, **event):
            rows.transition(self.state, i["identity"], event)
            c.save(self.state)

        def stop_of(self, i):
            return self.idea_row(i).get("stop")

        def test_every_non_yes_stops_every_state_once(self):
            i, row = self.idea_page()
            now, page = self.now, self.state
            run = [dict(event="choose", at=now - 50, id="g", offer=row["id"], choice="go", by="course"),
                   dict(event="start", at=now - 40, attempt="a", usd=5), dict(event="admitted", at=now - 30, attempt="a", job="j"),
                   dict(event="ended", at=now - 20, attempt="a", outcome="landed")]
            states = {"waiting": [], "go": run[:1], "starting": run[:2], "started": run[:3], "ended": run,
                      "refused": [run[0], dict(event="fail", at=now - 40, why="no room", keep=True)],
                      "word": [dict(event="word", at=now - 50, id="w", usd=9.0, due=None)],
                      "held": [dict(event="stop", at=now - 50, id="h", kind="hold")]}
            for name, events in states.items():
                for text, kind in [(t, "ambiguous") for t in answer_cases.NOT_YES + ("release", SECRET, "\udcff\x00")] \
                        + [("C", "hold"), (" Hold ", "hold"), ("d", "kill")]:
                    with self.subTest(state=name, text=text):
                        self.state = copy.deepcopy(page)
                        for e in events:
                            self.change(i, **e)
                        c.save(self.state)
                        self.assertEqual(self.send(row["id"], text, signed=False, received=now), "applied")
                        after = self.idea_row(i)
                        self.assertEqual(after["state"], name if name in rows.LIVE else "held")
                        self.assertEqual((after["stop"]["kind"], after["stop"]["event"], after["stop"]["at"]), (kind, "board:ev", now))
                        self.assertNotIn("grant", after)
                        self.assertEqual(self.cards(), [answers.UNPICKED] if kind == "ambiguous" else [])
                        saved = self.file()
                        self.assertNotIn(b"private note", saved)
                        self.assertEqual((self.send(row["id"], text, signed=False, received=now), self.file()), ("duplicate", saved))

        def test_a_listed_yes_grants_nothing_and_writes_nothing(self):
            i, row = self.idea_page()
            for text in ("A", "go", "b", "way:design"):
                saved = self.file()
                self.assertEqual([self.send(row["id"], text, signed=s) for s in (True, False)], ["yes", "verify"])
                self.assertEqual(self.file(), saved)
            self.assertEqual(self.send(row["id"], " \n"), "silent")
            self.assertEqual((self.idea_row(i)["state"], self.file()), ("waiting", saved))

        def test_a_second_signed_choice_on_a_go_holds_and_a_rooms_does_not(self):
            i, row = self.idea_page()
            self.granted(i, "go")
            saved = self.file()
            self.assertEqual([self.send(row["id"], "B", "room", signed=False), self.send(row["id"], "A", "same")], ["verify", "yes"])
            self.assertEqual(self.file(), saved)
            self.assertEqual(self.send(row["id"], "B", "other"), "applied")
            self.assertEqual((self.stop_of(i)["kind"], self.cards()), ("ambiguous", [answers.CHANGED]))

        def test_an_old_number_still_stops_and_its_yes_still_passes(self):
            i, row = self.idea_page()
            edited = dict(rows.revision(i), binding="b" * 64)
            self.change(i, event="propose", at=self.now, revision=edited)
            fresh = self.idea_row(i)["offer"]
            self.assertNotEqual(fresh, row["id"])
            self.granted(i, "go")
            page = copy.deepcopy(self.state)
            for leased in (True, False):   # the card changed; then its lease went to another number
                for text, outcome in (("A", "yes"), ("way:design", "yes"), ("B", "yes" if leased else "applied"),
                                      ("C", "applied"), ("hold", "applied"), ("maybe", "applied")):
                    with self.subTest(leased=leased, text=text):
                        self.state = copy.deepcopy(page)
                        if not leased:
                            self.state["numbers"][i["key"]].update(id="D%d" % self.state["next_id"])
                            self.state["next_id"] += 1
                        c.save(self.state)
                        self.assertEqual(self.send(row["id"], text), outcome)
                        self.assertEqual("stop" in self.idea_row(i), outcome == "applied")
            # a new offer no page has leased yet is read by the row that makes it
            self.state = copy.deepcopy(page)
            c.save(self.state)
            self.assertEqual((self.send(fresh, "A"), self.send(fresh, "C", "two")), ("yes", "applied"))
            self.assertEqual(self.stop_of(i)["kind"], "hold")

        def test_a_replay_after_the_release_says_nothing_and_a_new_event_stops(self):
            i, row = self.idea_page()
            released = self.now - 1000
            self.assertEqual(self.send(row["id"], "not now", received=released - 10), "applied")
            self.change(i, event="release", by="course", id="r", at=released)
            saved = self.file()
            self.assertEqual((self.send(row["id"], "not now", received=self.now), self.file()), ("duplicate", saved))
            self.state["cards"] = []
            c.save(self.state)
            page = copy.deepcopy(self.state)
            late = released - c.CLOCKS
            for name, received, outcome in (("over", late - 1, "stale"), ("tie", late, "applied"), ("race", released - 10, "applied"),
                                            ("after", released + 10, "applied"), ("ms", (late - 1) * 1000, "stale")):
                with self.subTest(name):
                    self.state = copy.deepcopy(page)
                    c.save(self.state)
                    self.assertEqual(self.send(row["id"], "not now", name, received=received), outcome)
                    self.assertEqual("stop" in self.idea_row(i), outcome == "applied")
                    self.assertEqual(self.cards(), [answers.UNPICKED] if outcome == "applied" else [])
                    self.assertEqual(self.send(row["id"], "not now", name, received=received), "duplicate")   # stale ones too
            for received in (None, 0, -5, 57, True, "1000", self.now + 9e6, 1798000000000 * 5):   # no time to trust: it is now's
                with self.subTest(received=received):
                    self.state = copy.deepcopy(page)
                    c.save(self.state)
                    self.assertEqual(self.send(row["id"], "hold", "odd", received=received), "applied")
                    self.assertTrue(self.now <= self.stop_of(i)["at"] <= c.time.time())

        def test_a_stop_waits_for_a_note_not_read_and_keeps_its_id_through_the_switch(self):
            for migrated in (False, True):   # no rows yet; rows, and this note unread
                for text, kind in (("not now", "ambiguous"), ("hold", "hold"), ("kill", "kill")):
                    with self.subTest(migrated=migrated, text=text):
                        self.setUp()
                        i, row = self.ledger()
                        if migrated:
                            self.state.update(version=2, ideas={})
                        c.save(self.state)
                        self.assertEqual(self.send(row["id"], "A", "go"), "yes")
                        self.assertEqual(self.send(row["id"], "kill", "first", received=self.now - 20), "kept")
                        self.assertEqual(self.send(row["id"], text, received=self.now - 90), "kept")   # read late: the kill stands
                        self.assertEqual(self.state["words"][i["key"]]["at"], self.now - 20)
                        self.assertEqual(self.cards(), [answers.KEPT] if migrated else [answers.UNPICKED] * (kind == "ambiguous"))
                        saved = self.file()
                        self.assertEqual([self.send(row["id"], text, e) for e in ("first", "ev")], ["duplicate"] * 2)
                        self.assertEqual(self.file(), saved)
                        c.constrain([i], self.state, self.now)
                        c.save(self.state)
                        self.assertEqual(self.stop_of(i), dict(kind="kill", at=self.now - 20, event="board:first", killed=self.now - 20))
                        self.assertNotIn("grant", self.idea_row(i))
                        self.assertEqual([self.send(row["id"], text, e) for e in ("first", "ev")], ["duplicate"] * 2)

        def unread(self, word=None):
            """An idea whose note did not read at the switch: rows, none of its own, and the owner's WORD in the ledger."""
            self.setUp()
            i, row = self.ledger()
            self.state.update(version=2, ideas={})
            if word:
                self.state["words"][i["key"]]["word"] = word
            c.save(self.state)
            return i, row

        def test_a_kill_read_late_leaves_the_hold_that_waits_for_its_note(self):
            for older, late in ((None, 1000), (500, 1000), (None, 100)):   # a still older kill under the hold; a tie, the hold's as in a row
                with self.subTest(older=older, late=late):
                    i, row = self.unread()
                    if older:
                        self.assertEqual(self.send(row["id"], "kill", "k0", received=self.now - older), "kept")
                    self.assertEqual([self.send(row["id"], "hold", "h", received=self.now - 100),
                                      self.send(row["id"], "kill", "k", received=self.now - late)], ["kept"] * 2)
                    saved = self.file()
                    self.assertEqual((self.send(row["id"], "kill", "k"), self.file()), ("duplicate", saved))
                    c.constrain([i], self.state, self.now)
                    c.save(self.state)
                    self.assertEqual(self.stop_of(i), dict(kind="hold", at=self.now - 100, event="board:h", killed=self.now - (older or late)))
                    self.assertEqual(self.send(row["id"], "kill", "k"), "duplicate")

        def test_a_stop_older_than_a_silence_hold_leaves_a_plain_hold_that_settles(self):
            for text in ("hold", "not now"):
                with self.subTest(text=text):
                    i, row = self.unread()
                    self.state["words"][i["key"]] = dict(word="hold", at=self.now - 10, why="unanswered for seven days")
                    c.save(self.state)
                    self.assertEqual(self.send(row["id"], text, received=self.now - 60), "kept")
                    c.constrain([i], self.state, self.now)
                    c.save(self.state)
                    self.assertEqual((self.stop_of(i)["kind"], self.stop_of(i)["at"]), ("hold", self.now - 10))
                    self.assertEqual(self.send(row["id"], text), "duplicate")

        def test_the_ledger_ends_as_a_row_does_whatever_order_two_stops_are_read_in(self):
            stops = [(text, at) for text in ("hold", "maybe", "kill") for at in (100, 500)]
            roads = []
            for page in (self.unread, self.idea_page):   # the ledger, then a row
                self.setUp()
                roads.append((*page(), self.state))
            for one in stops:
                for two in stops:
                    with self.subTest(one=one, two=two):
                        ends = []
                        for i, row, page in roads:
                            self.state = copy.deepcopy(page)
                            c.save(self.state)
                            for ident, (text, at) in (("1", one), ("2", two)):
                                self.assertIn(self.send(row["id"], text, ident, received=self.now - at), ("kept", "applied"))
                            c.constrain([i], self.state, self.now)
                            stop = self.stop_of(i)
                            ends.append((stop["kind"], self.now - stop["at"], stop["event"], stop["killed"] and self.now - stop["killed"]))
                        self.assertEqual(*ends)

        def test_a_second_signed_choice_holds_where_the_first_waits_for_its_note(self):
            for text, signed, outcome, state in (("A", True, "kept", "held"), ("A", False, "verify", "go"),
                                                 ("B", True, "kept", "held"), ("way:design", True, "yes", "go")):
                with self.subTest(text=text, signed=signed):
                    i, row = self.unread("way:design")
                    self.assertEqual((self.send(row["id"], text, signed=signed), self.cards()),
                                     (outcome, [answers.KEPT] if outcome == "kept" else []))
                    self.reads_again(i)
                    self.assertEqual(self.idea_row(i)["state"], state)

        def test_a_second_signed_choice_on_a_number_from_before_the_rows(self):
            i, row = self.ledger()
            c.save(self.state)
            self.assertEqual((self.send(row["id"], "way:design"), self.state["words"][i["key"]]["word"]), ("yes", "go"))   # its own commit would replace the go
            self.state["version"], self.state["ideas"] = 2, {}
            self.reads_again(i)
            self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["offer"] != row["id"]), ("go", True))
            self.assertEqual((self.send(row["id"], "way:design"), self.cards()), ("applied", [answers.CHANGED]))

        def reads_again(self, i):
            """The note reads again, its ledger word borne out by the owner's commit."""
            real = answers._import
            with patch.object(answers, "_import", lambda s, i, now, proved: real(s, i, now, lambda *_: True)):
                c.constrain([i], self.state, self.now)
            c.save(self.state)

        def test_an_id_used_again_on_another_idea_is_no_replay(self):
            i, row = self.idea_page()
            two = dict(i, key="note-%012x" % 7, identity=c.ideas.identity("pool/two.md"))
            rows.transition(self.state, two["identity"], dict(event="propose", at=self.now, revision=rows.revision(two)))
            c.save(self.state)
            offer = self.idea_row(two)["offer"]
            self.assertEqual([self.send(x, "hold", "z") for x in (row["id"], offer, row["id"], offer)], ["applied"] * 2 + ["duplicate"] * 2)
            self.assertEqual([r["stop"]["event"] for r in self.state["ideas"].values()], ["board:z"] * 2)
            other = self.state["numbers"][self.item("one", "sailing")["key"]]["id"]
            self.assertEqual(self.send(other, "hold", "z"), "other")

        def test_a_release_before_the_switch_keeps_the_events_it_lifted(self):
            i, row = self.ledger()
            c.save(self.state)
            self.assertEqual(self.send(row["id"], "hold", received=self.now - 50), "kept")
            self.state["numbers"][i["key"]].update(action="release")
            del self.state["numbers"][i["key"]]["options"]
            answers.take(self.state, row["id"], "release: One · " + i["key"], "A", list(zip("AB", answers.RELEASE)), self.now, "r", True, True)
            c.save(self.state)
            self.assertNotIn(i["key"], self.state["words"])
            self.assertEqual(self.send(row["id"], "hold"), "duplicate")
            c.constrain([i], self.state, self.now)
            c.save(self.state)
            self.assertEqual((self.send(row["id"], "hold"), self.idea_row(i)["state"]), ("duplicate", "waiting"))

        def test_the_writers_lease_decides_a_letter_and_no_page_is_read(self):
            i, row = self.idea_page()   # the branch's tip still shows go, a way, hold and kill
            self.change(i, event="stop", at=self.now - 9, id="h", kind="hold")
            lease = answers.lease(i, "release", self.state, self.now)
            c.save(self.state)
            with patch.object(c, "git", side_effect=AssertionError("a page was read")), \
                    patch.object(c.subprocess, "run", side_effect=AssertionError("a program was run")):
                self.assertEqual(self.send(lease["id"], "A", "yes"), "yes")
                self.assertEqual(self.send(lease["id"], "B"), "applied")
            self.assertEqual((self.stop_of(i)["kind"], self.stop_of(i)["event"]), ("hold", "board:ev"))

        def test_a_letter_on_a_number_from_before_the_rows_is_a_yes_only_on_both_its_cards(self):
            i, row = self.idea_page()
            self.granted(i, "go")
            del self.state["numbers"][i["key"]]["idea"]   # it asked a go and, held, its release: B is a way there and hold here
            page = copy.deepcopy(self.state)
            for text, outcome, kind, cards in (("A", "yes", None, []), ("go", "yes", None, []), ("B", "applied", "ambiguous", [answers.UNPICKED]),
                                               ("hold", "applied", "hold", []),
                                               ("way:design", "applied", "ambiguous", [answers.CHANGED])):
                with self.subTest(text=text):
                    self.state = copy.deepcopy(page)
                    c.save(self.state)
                    self.assertEqual((self.send(row["id"], text), self.cards()), (outcome, cards))
                    self.assertEqual((self.stop_of(i) or {}).get("kind"), kind)

        def test_an_older_release_pulled_after_a_hold_lifts_nothing(self):
            for text in ("B", "hold", "not now"):
                with self.subTest(text=text):
                    self.setUp()
                    i, ident = self.asked_release()
                    release = self.saves(("Sam", {ident: "A"}))[0]
                    release["at"] = c.dt.datetime.fromtimestamp(self.now - 60, c.dt.timezone.utc).isoformat()
                    c.save(self.state)
                    self.assertEqual(self.send(ident, text, received=self.now - 10), "applied")
                    self.pull_events([release])
                    self.read()
                    self.assertEqual((self.idea_row(i)["state"], self.stop_of(i)["event"]), ("held", "board:ev"))
                    self.assertIn(answers.STALE, self.cards())
                    self.assertNotEqual(answers.lease(i, "release", self.state, self.now)["id"], ident)   # asked anew

        def test_a_replay_is_known_when_its_number_names_nothing_or_another_idea(self):
            i, row = self.ledger()
            c.save(self.state)
            self.assertEqual(self.send(row["id"], "hold"), "kept")
            del self.state["numbers"][i["key"]]   # its lease ended before the answer was heard
            c.save(self.state)
            self.assertEqual([self.send(row["id"], "hold", e) for e in ("ev", "new")], ["duplicate", "unassigned"])
            c.constrain([i], self.state, self.now)
            c.save(self.state)
            self.assertEqual((self.send(row["id"], "hold"), self.stop_of(i)["event"]), ("duplicate", "board:ev"))
            self.setUp()
            i, row = self.idea_page()
            self.assertEqual(self.send(row["id"], "not now"), "applied")
            self.change(i, event="propose", at=self.now, revision=dict(rows.revision(i), key="note-%012x" % 7))
            copied = dict(i, identity=c.ideas.identity("pool/copy.md"))   # it reads under the key the number's lease has
            rows.transition(self.state, copied["identity"], dict(event="propose", at=self.now, revision=rows.revision(copied)))
            c.save(self.state)
            saved = self.file()
            self.assertEqual((self.send(row["id"], "not now"), self.file()), ("duplicate", saved))
            self.assertEqual(self.send(row["id"], "hold", "new"), "applied")   # a new event stops every idea the number names
            self.assertEqual([r["stop"]["event"] for r in self.state["ideas"].values()], ["board:new"] * 2)

        def test_a_kill_runs_on_under_a_started_ideas_later_hold(self):
            i, row = self.idea_page()
            self.granted(i, "go")
            self.change(i, event="start", at=self.now - 40, attempt="a", usd=5)
            self.change(i, event="admitted", at=self.now - 30, attempt="a", job="j")
            self.assertEqual([self.send(row["id"], "hold", "h", received=self.now - 10),
                              self.send(row["id"], "kill", "k", received=self.now - 20)], ["applied"] * 2)
            self.assertEqual((self.idea_row(i)["state"], self.stop_of(i)), ("started", dict(
                kind="hold", at=self.now - 10, event="board:h", killed=self.now - 20)))

        def test_what_names_no_idea_stays_owed_or_goes_the_ordinary_way(self):
            i, row = self.idea_page()
            other = self.state["numbers"][self.item("one", "sailing")["key"]]["id"]
            saved = self.file()
            self.assertEqual([self.send(x, "hold") for x in ("D999", "feedback", "", other)], ["unassigned"] * 3 + ["other"])
            good = self.entry(row["id"])
            for bad in (None, [], {}, dict(good, id=""), dict(good, id=" ev"), dict(good, id=7), dict(good, text=None), dict(good, signed=1),
                        dict(good, item=5), dict(good, doc=None), dict(good, title="go: One"), dict(good, received=float("nan")), {k: good[k] for k in ("id", "item", "text", "signed")}):
                with self.subTest(bad=bad):
                    reply = board.board_stop(bad)
                    self.assertEqual((reply["outcome"], reply["settled"], reply["id"], reply["item"]), ("malformed", False, None, None))
            with patch.object(self.common, "weekly_host", return_value=("skip", "another host runs it", [])):
                self.assertEqual(self.send(row["id"], "hold"), "away")
            self.assertEqual(self.file(), saved)
            for n, ident in enumerate(("x" * 300, "bad \udcff", "tab\tid")):   # an id no row can hold goes by its hash
                self.assertEqual([self.send(row["id"], "hold", ident) for _ in "ab"], ["applied", "duplicate"])
                self.assertEqual(len(self.idea_row(i)["seen"]), n + 1)

        def test_an_answer_on_another_page_stops_nothing_here_and_stays_owed(self):
            i, row = self.idea_page()
            saved, here = self.file(), self.entry(row["id"])["doc"]
            for doc in ("", c.DOC, "other@%s:%s" % (self.branch, c.DOC), "demo@claude/x/2026-01-01-backlog:" + c.DOC,
                        "demo@%s:docs/other.md" % self.branch, here + "#" + row["id"]):
                with self.subTest(doc=doc):
                    self.assertEqual([self.send(row["id"], t, doc=doc) for t in ("kill", "A")], ["unassigned"] * 2)
                    self.assertEqual(self.file(), saved)
            with patch.object(c, "git", side_effect=AssertionError("a page was read")):
                self.assertEqual(self.send(row["id"], "kill"), "applied")
            for lost in ("repo", "branch", "cursor"):   # started afresh, before a page: no number is known to be this one's
                del self.state[lost]
            c.save(self.state)
            self.assertEqual(self.send(row["id"], "kill", "two"), "unassigned")

        def test_a_torn_or_lost_state_takes_nothing_and_is_left_as_it_is(self):
            i, row = self.idea_page()
            whole = self.file()
            for torn in (whole[:-40], b"\xff" + whole, whole.replace(b'"waiting"', b'"wating"'), b""):
                c.state_path().write_bytes(torn)
                for _ in "ab":
                    reply = board.board_stop(self.entry(row["id"]))
                    self.assertEqual((reply["outcome"], reply["settled"], self.file()), ("failed", False, torn))
            c.state_path().unlink()
            self.assertEqual(board.board_stop(self.entry(row["id"]))["outcome"], "failed")
            self.assertFalse(c.state_path().exists())
            c.state_path().write_bytes(whole)
            self.assertEqual(self.send(row["id"], "hold"), "applied")

        def test_a_write_that_failed_is_owed_and_its_retry_stops_once(self):
            i, row = self.idea_page()
            page, full = self.file(), OSError(errno.ENOSPC, "full")
            with patch.object(os, "replace", side_effect=full):
                self.assertEqual((self.send(row["id"], "not now"), self.file()), ("failed", page))
            with patch.object(c.durable, "sync", side_effect=full):   # after its rename: it may stand
                self.assertEqual(self.send(row["id"], "not now"), "failed")
                self.assertEqual(self.send(row["id"], "not now"), "failed")   # and is acknowledged only once it is known to
            self.assertEqual(self.send(row["id"], "not now"), "duplicate")
            self.assertEqual((self.idea_row(i)["seen"], self.cards()), (["board:ev"], [answers.UNPICKED]))

        def test_a_board_stop_shows_on_the_page_from_the_row_alone_through_every_refresh(self):
            i, row = self.idea_page()
            shown = lambda text: [l for l in text.splitlines() if l.startswith("  Start: ")]
            self.change(i, event="choose", at=self.now - 50, id="g", offer=row["id"], choice="go", by="course")
            def refresh():   # a fresh process: the state and the branch are all it has, no receipt of the board's
                self.state = c.load()
                c.apply(self.doc, self.state, self.now)
                text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel)
                self.state["cursor"] = c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), text, "a pass")
                c.save(self.state)
                return text
            page = refresh()
            self.assertRegex(shown(page)[0], r"^  Start: go; when: next pass; hold \$\S+; go stands; waits for the starter\.$")
            noted = page.replace(shown(page)[0], shown(page)[0] + " Not before Friday.")
            self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], noted, "Web edit")
            c.save(self.state)
            self.assertEqual(self.send(row["id"], "not now"), "applied")
            for _ in range(3):
                page = refresh()
                self.assertEqual(shown(page), ["  Start: held; when: once released; held: its answer was no offered word."])
                self.assertIn("- %s: %s\n" % (row["id"], answers.UNPICKED), page)
                self.assertEqual((page.count("Not before Friday."), page.count("release: Idea"), page.count("go: Idea")), (1, 1, 0))
            self.assertEqual(self.send(row["id"], "not now"), "duplicate", "nor does a missing receipt release it")
            self.assertEqual(shown(refresh())[0].split(";")[0], "  Start: held")

        def test_a_busy_writer_is_not_waited_for(self):
            i, row = self.idea_page()
            saved = self.file()
            before = signal.signal(signal.SIGALRM, lambda *_: self.fail("the writer waited for the lock"))
            self.addCleanup(signal.signal, signal.SIGALRM, before)
            self.addCleanup(signal.alarm, 0)
            signal.alarm(20)
            with c.locked():
                self.assertEqual((self.send(row["id"], "hold"), self.file()), ("busy", saved))
            self.assertEqual(self.send(row["id"], "hold"), "applied")

    for name in answer_cases.BORROWED:
        setattr(Board, name, getattr(course, name))
    return Board

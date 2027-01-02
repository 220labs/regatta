"""One board event at the backlog's writer (idea-start S20) and on its way there (S24), on test_backlog_course's fixture:
a real state file and lock, and a second host whose ssh is a stand-in."""
import copy
import errno
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import backlog_answer_cases as answer_cases
import backlog_answers as answers
import backlog_board as board
import backlog_course as c
import backlog_rows as rows
from backlog_row_cases import SIZED

SECRET = "not now, says the private note"
# ssh as the laptop has it: only the configured alias is a road, and the far shell parses the words after it again
SSH = """#!/bin/sh
printf '%s\\n' "$*" >> "$SSH_LOG"
while [ "$1" = -o ]; do shift 2; done
host=$1; shift
[ "$host" = buildbox-fleet ] && [ "$SSH_ROAD" != down ] || { echo "ssh: connect to $host: refused" >&2; exit 255; }
printf 'Gr\\374\\337e from buildbox\\n'; printf 'Gr\\374\\337e\\n' >&2   # a login's banner, in no UTF-8
export REGATTA_CONFIG="$SSH_CONFIG" CLAUDE_REPOS_JSON="$SSH_REPOS"
[ "$SSH_ROAD" != lost ] || { sh -c "$*" >/dev/null; exit 255; }
exec sh -c "$*"
"""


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
                   dict(event="start", at=now - 40, attempt="a", usd=5, **SIZED), dict(event="admitted", at=now - 30, attempt="a", job="j"),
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

        def test_a_second_signed_choice_over_a_kept_one(self):
            for kept in (dict(event="fail", why="no room", keep=True), dict(event="defer", due=9e9)):
                for said, outcome, state in (("way:design", "applied", "held"), ("go", "yes", None)):
                    with self.subTest(kept=kept["event"], said=said):
                        self.setUp()
                        i, row = self.idea_page()
                        self.change(i, event="choose", id="first", at=self.now - 40, by="course", choice="go", offer=self.idea_row(i)["offer"])
                        self.change(i, at=self.now - 39, **kept)
                        stood = self.idea_row(i)["state"]
                        self.assertEqual(self.send(row["id"], said), outcome)
                        self.assertEqual(self.idea_row(i)["state"], state or stood)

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
            self.change(i, event="start", at=self.now - 40, attempt="a", usd=5, **SIZED)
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

        def two_hosts(self):
            """This state's config dir is the backlog host's, `buildbox`; the laptop has one of its own that names it."""
            import common   # the real core, for the laptop's readings and the peer's alike
            self.core, self.log = common, self.root / "ssh.log"
            self.ssh, self.laptop = self.root / "ssh", self.root / "laptop"
            self.ssh.write_text(SSH)
            self.ssh.chmod(0o755)
            self.log.touch()
            for cfg, key, value in ((self.common.CONFIG, "home", str(Path(c.__file__).resolve().parents[3])),
                                    (self.common.CONFIG, "wharf-runs/host", "buildbox"), (self.common.CONFIG, "aurora/host", "buildbox"),
                                    (self.laptop, "aurora/host", "BuildBox"), (self.laptop, "regatta/fleet-ssh", "buildbox: buildbox-fleet")):
                (cfg / key).parent.mkdir(parents=True, exist_ok=True)
                (cfg / key).write_text(value + "\n")

        def deliver(self, entry, road="up", **kw):
            """(outcome, settled) of ENTRY sent from the laptop; what it returns and what ssh was told hold none of its words."""
            env = {"ASK_SSH": str(self.ssh), "SSH_ROAD": road, "SSH_LOG": str(self.log), "SSH_CONFIG": str(self.common.CONFIG),
                   "SSH_REPOS": str(self.root / "registry.json")}
            with patch.object(c.helmlib, "_common", return_value=self.core), patch.object(self.core, "CONFIG", self.laptop), \
                    patch.object(self.core, "_host", "laptop"), patch.dict(os.environ, env), \
                    patch.object(board.asklib, "_common", return_value=self.core), \
                    patch.object(board.asklib, "peer_hosts", return_value={"buildbox": "buildbox"}):   # found by its bare name too
                os.environ.pop("PLAN_NO_PEER", None)
                reply = board.deliver(entry, **kw)
            self.assertEqual(set(reply), {"version", "id", "item", "digest", "outcome", "settled"})
            self.assertNotIn("private note", str(reply) + self.log.read_text())
            return reply["outcome"], reply["settled"]

        def test_two_hosts_stop_an_idea_once_whatever_the_road_does(self):
            i, row = self.idea_page()
            self.two_hosts()
            page, event = self.file(), self.entry(row["id"], SECRET, received=self.now)
            self.assertEqual((self.deliver(event, "down"), self.file()), (("unanswered", False), page))
            with c.locked():
                self.assertEqual((self.deliver(event), self.file()), (("busy", False), page))
            (self.common.CONFIG / "aurora/host").write_text("elsewhere\n")   # the role moved, and only the peer has heard
            self.assertEqual((self.deliver(event), self.file()), (("away", False), page))
            (self.common.CONFIG / "aurora/host").write_text("buildbox\n")
            self.assertEqual(self.deliver(event, "lost"), ("unanswered", False))   # saved there, its answer lost
            saved = self.file()
            self.assertNotEqual(saved, page)
            self.assertEqual([self.deliver(event) for _ in "ab"], [("duplicate", True)] * 2)
            self.assertEqual(self.file(), saved)
            self.state = c.load()
            self.assertEqual((self.idea_row(i)["seen"], self.stop_of(i)["at"], self.cards()), (["board:ev"], self.now, [answers.UNPICKED]))
            self.assertEqual(self.deliver(self.entry(row["id"], "\udcff\u2028'\"\\\n", "two")), ("applied", True))   # any words arrive whole
            self.assertTrue(all(" buildbox-fleet python3 - " in line for line in self.log.read_text().splitlines()), self.log.read_text())

        def test_an_answer_that_came_too_late_is_asked_for_again(self):
            i, row = self.idea_page()
            self.two_hosts()
            run, waits = subprocess.run, []

            def late(cmd, timeout, **kw):
                if cmd[0] != str(self.ssh):
                    return run(cmd, timeout=timeout, **kw)   # Git's discovery probes have their own bound
                run(cmd, **kw)
                waits.append(timeout)
                raise subprocess.TimeoutExpired(cmd, timeout)
            event = self.entry(row["id"], "kill")
            with patch.object(board.asklib.subprocess, "run", side_effect=late):
                self.assertEqual(self.deliver(event, deadline=time.time() + 25), ("unanswered", False))
            self.assertTrue(waits and all(0 < w <= 25 for w in waits), waits)
            self.assertEqual(self.deliver(event), ("duplicate", True))

        def test_only_the_writers_whole_reply_for_this_event_settles_it(self):
            self.two_hosts()
            event = self.entry("D1", received=self.now)
            good = board._reply(board._bound(event), "applied")
            none = dict.fromkeys(("id", "item", "digest"))

            def answered(out):
                with patch.object(board.asklib, "peer_ssh", return_value=(out, None)):
                    return self.deliver(event)
            for outcome in board.SETTLED + board.OWED:
                with self.subTest(outcome=outcome):
                    said = board._reply(none if outcome == "malformed" else board._bound(event), outcome)
                    self.assertEqual(answered("a banner\n%s\n" % json.dumps(said)), (outcome, outcome in board.SETTLED))
            wrong = [dict(good, **x) for x in ({"id": "other"}, {"item": "D2"}, {"digest": "0" * 64}, {"version": 2}, {"version": True},
                                               {"version": 1.0}, {"settled": False}, {"settled": 1}, {"outcome": "stopped"}, {"outcome": ["applied"]},
                                               {"outcome": "unproved", "settled": False}, {"outcome": "malformed", "settled": False}, none, {"why": "x"})]
            wrong += [{k: v for k, v in good.items() if k != gone} for gone in good] + [[good], None, 7, "applied"]
            for out in [json.dumps(w) for w in wrong] + ["", "\n", "{", json.dumps(good) + "\nbye", json.dumps(good)[:-1], "[" * 100000]:
                with self.subTest(out=out[:200]):
                    self.assertEqual(answered(out), ("unproved", False))
            self.assertEqual(answered(None), ("unanswered", False))

        def test_the_backlog_host_is_never_guessed_and_calls_itself(self):
            i, row = self.idea_page()
            self.two_hosts()
            event = self.entry(row["id"], SECRET)
            with patch.object(board.asklib, "peer_ssh", side_effect=AssertionError("ssh was asked")):
                self.assertEqual(self.deliver(dict(event, title="go: One")), ("malformed", False))
                self.assertEqual(self.deliver(event, deadline=time.time() + 3), ("unanswered", False))
                clock, late, where = time.time, [0], self.core.weekly_host

                def slow(job):   # git is slow to say which host it is: that time is the delivery's own
                    late[0] = board.WAIT - 4
                    return where(job)
                with patch.object(time, "time", lambda: clock() + late[0]), patch.object(self.core, "weekly_host", slow):
                    self.assertEqual(self.deliver(event), ("unanswered", False))
                for text in ("", "buildbox\nother\n"):
                    (self.laptop / "aurora/host").write_text(text)
                    self.assertEqual(self.deliver(event), ("homeless", False))
                (self.laptop / "aurora/host").write_text("farbox\n")
                self.assertEqual(self.deliver(event), ("roadless", False))
                self.assertEqual(board.deliver(event)["outcome"], "applied")   # on the backlog host itself
            self.state = c.load()
            self.assertEqual(self.idea_row(i)["seen"], ["board:ev"])

        def test_deliver_honours_plan_no_peer_peer_alias_and_far_alarm(self):
            i, row = self.idea_page()
            self.two_hosts()
            event = self.entry(row["id"], SECRET, received=self.now)
            # 1. PLAN_NO_PEER gives roadless without calling ssh
            with patch.object(c.helmlib, "_common", return_value=self.core), patch.object(self.core, "CONFIG", self.laptop), \
                    patch.object(self.core, "_host", "laptop"), patch.object(board.asklib, "_common", return_value=self.core), \
                    patch.dict(os.environ, {"PLAN_NO_PEER": "1"}), \
                    patch.object(board.asklib, "peer_ssh", side_effect=AssertionError("ssh was asked")):
                self.assertEqual(board.deliver(event)["outcome"], "roadless")
            # 2. asklib.peer_alias as the second road when regatta/fleet-ssh has no entry
            (self.laptop / "regatta/fleet-ssh").unlink()
            env = {"ASK_SSH": str(self.ssh), "SSH_ROAD": "up", "SSH_LOG": str(self.log),
                   "SSH_CONFIG": str(self.common.CONFIG), "SSH_REPOS": str(self.root / "registry.json")}
            with patch.object(c.helmlib, "_common", return_value=self.core), patch.object(self.core, "CONFIG", self.laptop), \
                    patch.object(self.core, "_host", "laptop"), patch.dict(os.environ, env), \
                    patch.object(board.asklib, "_common", return_value=self.core), \
                    patch.object(board.asklib, "peer_hosts", return_value={"buildbox": "buildbox-fleet"}):
                os.environ.pop("PLAN_NO_PEER", None)
                self.assertEqual(board.deliver(event)["outcome"], "applied")
            self.state = c.load()
            self.assertEqual(self.idea_row(i)["seen"], ["board:ev"])
            # 3. Far side ends itself via signal.alarm(WAIT) when blocked longer than WAIT, before client timeout
            fifo = self.common.CONFIG / "state/helm/backlog-course.json"
            saved = fifo.read_bytes()
            fifo.unlink()
            os.mkfifo(fifo)
            self.addCleanup(lambda: (fifo.unlink(missing_ok=True), fifo.write_bytes(saved)))
            run, rcs = subprocess.run, []

            def wait_for_far_alarm(cmd, timeout, **kw):
                if cmd[0] != str(self.ssh):
                    return run(cmd, timeout=timeout, **kw)
                r = run(cmd, timeout=15, **kw)
                rcs.append(r.returncode)
                return r
            with patch.object(c.helmlib, "_common", return_value=self.core), patch.object(self.core, "CONFIG", self.laptop), \
                    patch.object(self.core, "_host", "laptop"), patch.dict(os.environ, env), \
                    patch.object(board.asklib, "_common", return_value=self.core), \
                    patch.object(board.asklib, "peer_hosts", return_value={"buildbox": "buildbox-fleet"}), \
                    patch.object(board.asklib, "PEER_CONNECT", 1), \
                    patch.object(board.asklib.subprocess, "run", side_effect=wait_for_far_alarm):
                os.environ.pop("PLAN_NO_PEER", None)
                got = board.deliver(self.entry(row["id"], "hold", "ev-alarm"), deadline=time.time() + 2.8)
            self.assertEqual((got["outcome"], got["settled"]), ("unanswered", False))
            self.assertEqual(len(rcs), 1, rcs)
            self.assertIn(rcs[0], (128 + int(signal.SIGALRM), -int(signal.SIGALRM)), rcs)

    for name in answer_cases.BORROWED:
        setattr(Board, name, getattr(course, name))
    return Board

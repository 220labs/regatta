"""What an answer says to an idea's row (idea-start S2), on test_backlog_course's fixture: real git history and keel."""
import copy
import os
import unittest
from unittest.mock import patch

import backlog_answers as answers
import backlog_course as c
import backlog_rows as rows
from backlog_row_cases import SIZED

b = c.b
NOT_YES = ("not now", "C - not now", "A - but only after the audit", "go, if it is cheap", "way:audit", "E", "= recommended")
BORROWED = ("setUp git blob publish item answer read pull_events saves idea_page pushed_idea idea_row idea_stop deployed only_args "
            "answered_page").split()


def cases(course):
    class Answers(unittest.TestCase):
        setUpClass = classmethod(course.setUpClass.__func__)
        tearDownClass = classmethod(course.tearDownClass.__func__)

        def granted(self, i, by):
            """A Go or a spoken word's wait stands on the idea."""
            event = dict(event="choose", offer=self.idea_row(i)["offer"], choice="go", by="course") if by == "go" \
                else dict(event="word", usd=9.0, due=None)
            rows.transition(self.state, i["identity"], dict(event, at=self.now - 50, id="before"))
            c.save(self.state)
            self.assertIn("grant", self.idea_row(i))

        def held(self, i, state=None):
            row = answers.row_of(state or self.state, i["key"])[1]
            return row["state"] == "held" and row["stop"]["kind"]

        def variants(self):
            """The page as it stands, run again from the same state and tip for each case."""
            i, row = self.idea_page()
            state, tip = self.state, self.state["cursor"]
            def again(by):
                self.git("update-ref", "refs/heads/" + self.branch, tip)
                self.state = copy.deepcopy(state)
                self.granted(i, by)
            return i, row, again

        def broken(self, said, ident):
            """SAID typed in the same edit that leaves the doc unparseable: a D-number stands twice."""
            self.answer(ident, said)
            text = self.blob()
            twice = text.replace("## Other items", "- **%s — again: twice · demo:docs/route.md#S9**\n\n## Other items" % ident, 1)
            self.assertRaises(self.keel.Stop, self.keel.parse, twice)
            c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), twice, "a hand edit")

        def test_no_listed_word_stops_a_go_and_a_wait_on_every_road(self):
            i, row, again = self.variants()
            for by in ("go", "word"):
                for said in NOT_YES:
                    with self.subTest(by=by, said=said):
                        again(by)
                        save = self.saves(("Sam", {row["id"]: said}))[0]
                        c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), save)
                        self.assertEqual(self.held(i, c.load()), "ambiguous", "on disk before keel takes the Save off the page")
                        again(by)
                        self.answer(row["id"], said, "Edit\n\nCo-Authored-By: Codex")
                        self.read()
                        self.assertEqual(self.held(i), "ambiguous", "a stop needs no owner")
                        self.assertEqual(self.state["cards"][-1], {"id": row["id"], "why": answers.UNPICKED})
                again(by)
                self.state["numbers"][i["key"]]["seen"] = self.now - c.LEASE - 10
                self.answer(row["id"], "not now")
                self.read()
                self.assertEqual(self.held(i), "ambiguous", "a stale lease")
                again(by)
                del self.state["numbers"][i["key"]]
                self.answer(row["id"], "C")
                self.read()
                self.assertEqual(self.held(i), "hold", "an old number's own options say what its letter meant")
                again(by)
                self.broken("not now", row["id"])
                self.read()
                self.assertEqual(self.held(i), "ambiguous", "a malformed doc")

        def test_forged_options_never_grant_and_stop_what_stood(self):
            i, row, again = self.variants()
            for by in ("go", "word"):
                again(by)
                text = self.blob().replace("  - B — way:design", "  - B — way:build")
                c.commit(self.repo, self.branch, self.state["cursor"], text, "forged")
                self.answer(row["id"], "B", "Web edit")
                self.read()
                self.assertEqual(self.held(i), "ambiguous")

        def test_a_yes_that_is_not_the_owners_or_not_current_changes_nothing(self):
            i, row = self.idea_page()
            before = copy.deepcopy(self.state["ideas"])
            self.answer(row["id"], "A", "Edit\n\nCo-Authored-By: Codex")
            self.read()
            self.assertEqual((self.state["ideas"], self.state["cards"][-1]["why"]), (before, answers.ROOM))
            self.answer(row["id"], "Taken unattended (%s's yolo, 2026-12-23): A — go" % self.keel.OWNER, "Web edit")
            self.read()
            self.assertEqual(self.state["ideas"], before)
            self.answer(row["id"], "A", "Web edit", title="go: Idea · note-123456abcdef")
            self.read()
            self.assertEqual((self.state["ideas"], self.state["cards"][-1]["why"]), (before, answers.STALE))

        def test_a_title_edited_to_name_another_idea_stops_both(self):
            i, row = self.idea_page()
            other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
            c.constrain([i, other], self.state, self.now)
            self.answer(row["id"], "hold", title="go: Idea · " + other["key"])
            self.read()
            self.assertEqual((self.held(i), self.held(other)), ("hold", "hold"))

        def test_a_steps_number_retitled_to_name_an_idea_says_nothing_to_the_idea(self):
            for action, said in (("release", "release"), ("approve", "hold")):
                for road in ("commit", "Save"):
                    with self.subTest(said=said, road=road):
                        self.setUp()
                        i, _ = self.idea_page()
                        held, step = action == "release", self.item("two", "blocked" if action == "release" else "word")
                        if held:
                            step["blocked"] = True
                            self.state["words"][step["key"]] = dict(word="hold", at=self.now - 50, sha=None)
                            self.idea_stop(i, self.now - 1000)
                            i.update(group="blocked", blocked=True)
                        self.doc["items"] = [i, step]
                        text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel)
                        title = "%s: two · %s" % (action, i["key"])
                        ident = self.state["numbers"][step["key"]]["id"]
                        was = next(it["title"] for it in self.keel.parse(text)[1] if it["id"] == ident)
                        self.assertTrue(was.startswith(action + ":"))
                        if road == "Save":
                            text = text.replace(was, title)
                        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "a page")
                        row, words = copy.deepcopy(self.idea_row(i)), copy.deepcopy(self.state["words"])
                        if road == "commit":
                            self.answer(ident, said, "Web edit", title=title)
                            self.read()
                            why = "answer title key differs from the D-number lease; refused"
                            self.assertEqual(self.state["cards"], [{"id": ident, "why": why}])
                        else:
                            save = self.saves(("Sam", {ident: said}))[0]
                            with self.assertRaisesRegex(c.Refused, "widening refused"):
                                c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), save)
                        self.assertEqual((self.idea_row(i), self.state["words"]), (row, words))

        def beside_a_step(self, i):
            """A page asking the idea and a step: (the step's number, the page's commit)."""
            step = self.item("two", "word")
            self.doc["items"] = [i, step]
            text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel)
            self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "a page")
            return self.state["numbers"][step["key"]]["id"], self.state["cursor"]

        def torn(self, base, text, twice="- **D90 — a: one · x:y**\n\n- **D90 — a: two · x:z**\n\n"):
            """TEXT in a hand edit on BASE that no longer parses."""
            text = text.replace("## Other items", twice + "## Other items", 1)
            self.assertRaises(self.keel.Stop, self.keel.parse, text)
            self.git("update-ref", "refs/heads/" + self.branch, base)
            return c.commit(self.repo, self.branch, base, text, "a hand edit")

        def test_a_steps_retitled_box_in_a_broken_doc_says_nothing_to_the_idea(self):
            for said, action in (("hold", "approve"), ("not now", "approve"), ("hold", "release"), ("not now", "release"), ("B", "release")):
                with self.subTest(said=said, action=action):
                    self.setUp()
                    i, _ = self.idea_page()
                    number, base = self.beside_a_step(i)
                    before = copy.deepcopy(self.idea_row(i))
                    self.answer(number, said, title=action + ": two · " + i["key"])
                    self.torn(base, self.blob())
                    self.read()
                    self.assertEqual(self.idea_row(i), before)
                    self.assertEqual([k["why"] for k in self.state["cards"]], [
                        c.OTHERS_KEY, "Course doc unparseable in this commit; only hold and kill taken"])

        def test_an_ideas_own_retitled_box_still_stops_it_in_a_broken_doc(self):
            for action in ("approve", "raise", "sail"):
                for said, kind in (("hold", "hold"), ("not now", "ambiguous"), ("C", "hold")):
                    with self.subTest(action=action, said=said):
                        self.setUp()
                        i, row = self.idea_page()
                        base = self.state["cursor"]
                        self.answer(row["id"], said, title="%s: Idea · %s" % (action, i["key"]))
                        self.torn(base, self.blob())
                        self.read()
                        self.assertEqual(self.held(i), kind)

        def test_an_ideas_box_under_a_steps_number_still_stops_it_in_a_broken_doc(self):
            for said, kind in (("hold", "hold"), ("not now", "ambiguous"), ("C", "hold")):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    number, base = self.beside_a_step(i)
                    self.granted(i, "go")
                    self.answer(row["id"], said)
                    self.torn(base, self.blob().replace("- **%s — go: " % row["id"], "- **%s — go: " % number), "")
                    self.read()
                    self.assertEqual(self.held(i), kind)

        def test_a_steps_box_whose_own_number_is_doubled_says_nothing_to_the_idea(self):
            i, _ = self.idea_page()
            number, base = self.beside_a_step(i)
            self.answer(number, "hold", title="approve: two · " + i["key"])
            self.torn(base, self.blob(), "- **%s — again: twice · demo:x**\n\n" % number)
            self.read()
            self.assertEqual((self.idea_row(i)["state"], self.state["cards"][0]), ("waiting", {"id": number, "why": c.OTHERS_KEY}))

        def test_a_steps_words_are_not_the_ideas_last_answer_in_a_broken_doc(self):
            for parses in (True, False):
                with self.subTest(parses=parses):
                    self.setUp()
                    i, row = self.idea_page()
                    number, base = self.beside_a_step(i)
                    self.answer(number, "hold", title="approve: two · " + i["key"])
                    one = self.blob()
                    base = self.git("rev-parse", "refs/heads/" + self.branch) if parses else self.torn(base, one)
                    both = self.keel.merge(one, {"items": {row["id"]: "hold"}, "comments": [], "feedback": ""})[0]
                    self.torn(base, both)
                    self.read()
                    self.assertEqual(self.held(i), "hold")

        def test_a_steps_words_under_the_ideas_number_are_not_its_last_answer(self):
            for said, kind in (("hold", "hold"), ("not now", "ambiguous")):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    number, base = self.beside_a_step(i)
                    self.answer(row["id"], said)
                    both = self.blob()
                    self.git("update-ref", "refs/heads/" + self.branch, base)
                    self.answer(number, said)
                    renumbered = ("- **%s — approve: " % number, "- **%s — approve: " % row["id"])
                    one = self.torn(base, self.blob().replace(*renumbered), "")
                    self.torn(one, self.keel.merge(both, {"items": {number: said}, "comments": [], "feedback": ""})[0].replace(*renumbered), "")
                    self.read()
                    self.assertEqual(self.held(i), kind)

        def test_a_box_retitled_to_another_idea_stops_both_in_a_broken_doc(self):
            i, row = self.idea_page()
            other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
            self.doc["items"] = [i, other]
            c.constrain(self.doc["items"], self.state, self.now)
            self.next_page()
            base = self.state["cursor"]
            self.answer(row["id"], "hold", title="go: Idea · " + other["key"])
            self.torn(base, self.blob())
            self.read()
            self.assertEqual((self.held(i), self.held(other)), ("hold", "hold"))

        def asked_release(self, ago=1000):
            """An idea held AGO seconds back whose release question is on the page: (the idea, the question's number)."""
            i, _ = self.idea_page()
            self.idea_stop(i, self.now - ago)
            self.next_page()
            return i, self.state["numbers"][i["key"]]["id"]

        def test_a_hold_answers_its_release_question(self):
            i, ident = self.asked_release()
            for seq in (1, 2):
                self.pull_events([dict(self.saves(("Sam", {ident: "B"}))[0], seq=seq)])
                for _ in range(2):
                    box = next(it for it in self.keel.parse(self.next_page())[1] if i["key"] in it["title"])
                    self.assertEqual((box["id"], box["answer"].strip()), (ident, "B"), "the same question, answered")
                self.assertEqual((self.held(i), self.state["cards"]), ("hold", []))
            self.pull_events([dict(self.saves(("Sam", {ident: "A"}))[0], seq=3)])
            self.assertEqual(self.idea_row(i)["state"], "waiting", "the last word stands")
            self.next_page()
            self.pull_events([dict(self.saves(("Sam", {ident: "B"}))[0], seq=4)])
            self.assertEqual(self.idea_row(i)["state"], "waiting", "an open tab's resend, once the next page asks afresh")

        def test_the_last_word_on_a_release_question_stands_in_one_pull(self):
            i, ident = self.asked_release()
            hold, free = self.saves(("Sam", {ident: "B"}), ("Sam", {ident: "A"}))
            clock, pull = self.now, c.pull   # a live pass reads its clock before its pull, and hands it on
            with patch.object(c.time, "time", side_effect=lambda: clock + 60), patch.object(c, "pull", lambda *a: pull(*a, clock)):
                self.pull_events([hold, free])
            self.assertEqual((self.idea_row(i)["state"], self.state["cards"]), ("waiting", []))
            i, ident = (self.setUp(), self.asked_release())[1]
            self.pull_events(self.saves(("Sam", {ident: "A"}), ("Sam", {ident: "B"})))
            self.assertEqual((self.held(i), self.state["cards"]), ("hold", []))

        def test_a_release_in_a_comment_stands_over_a_hold_saved_before_it(self):
            for saved, wanted in ((("B",), "waiting"), (("hold",), "waiting"), (("B", "A"), "waiting")):
                with self.subTest(saved=saved):   # keel folds the comment first and commits it last
                    self.setUp()
                    i, ident = self.asked_release()
                    saves = self.saves(*[("Sam", {ident: w}) for w in saved])
                    clock, pull = self.now, c.pull
                    said = [c.dt.datetime.fromtimestamp(t, c.dt.timezone.utc).isoformat() for t in (clock - 900, clock)]
                    saves[0]["at"] = said[0]
                    note = {"id": "c1", "body": "A", "anchor": ident, "created_at": said[1]}
                    def live(*a):
                        page = self.keel.Mcp()
                        class Room:   # keel replies in the comment's thread
                            def call(room, name, args):
                                return {"ok": True} if name == "add_comment" else page.call(name, args)
                        with patch.object(self.keel, "sheep_comments", return_value={"comments": [note]}), \
                                patch.object(self.keel, "Mcp", return_value=Room()):
                            pull(*a, clock)
                    with patch.object(c.time, "time", side_effect=lambda: clock + 60), patch.object(c, "pull", live):
                        self.pull_events(saves)
                    self.assertEqual((self.idea_row(i)["state"], self.state["cards"]), (wanted, []))

        def test_an_agents_spelling_of_the_owners_release_brings_no_older_hold_back(self):
            for owner, wanted in ((True, "waiting"), (False, "held")):
                with self.subTest(owner=owner):
                    self.setUp()
                    i, ident = self.asked_release()
                    save = self.sent(ident, "B", 1, c.CLOCKS + 60)
                    if owner:
                        self.answer(ident, "A", "Web edit")
                    self.answer(ident, "release", "Edit\n\nCo-Authored-By: Codex")
                    self.pull_events([save])
                    self.assertEqual(self.idea_row(i)["state"], wanted)

        def test_an_agents_yes_gives_way_to_the_owners_saved_release(self):
            for said in ("release", "A"):
                for ago in (c.CLOCKS + 60, 0):
                    with self.subTest(said=said, ago=ago):
                        self.setUp()
                        i, ident = self.asked_release()
                        save = self.sent(ident, "A", 1, ago)
                        self.answer(ident, said, "Edit\n\nCo-Authored-By: Codex")
                        self.pull_events([save])
                        self.assertEqual(self.idea_row(i)["state"], "waiting")

        def typed_ago(self, ident, words, ago, message):
            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - ago)):
                self.answer(ident, words, message)

        def test_an_agents_release_over_a_newer_hold_lets_no_older_save_lift_it(self):
            agent = "Edit\n\nCo-Authored-By: Codex"
            for held, by, said in (("hold", "Web edit", "release"), ("B", "Web edit", "A"), ("B", agent, "release")):
                with self.subTest(held=held, by=by, said=said):
                    self.setUp()
                    i, ident = self.asked_release()
                    save = self.sent(ident, "A", 1, 3600)
                    self.typed_ago(ident, held, 2400, by)
                    self.typed_ago(ident, said, 1200, agent)
                    self.pull_events([save])
                    self.assertEqual(self.idea_row(i)["state"], "held")

        def test_the_owners_release_after_both_still_lifts_the_hold(self):
            i, ident = self.asked_release()
            save = self.sent(ident, "A", 1, 0)
            self.typed_ago(ident, "hold", 2400, "Web edit")
            self.typed_ago(ident, "release", 1200, "Edit\n\nCo-Authored-By: Codex")
            self.pull_events([save])
            self.assertEqual(self.idea_row(i)["state"], "waiting")

        def test_a_hold_typed_in_a_broken_doc_is_no_older_saves_to_lift(self):
            for said, title in (("release", "Idea"), ("A", "Idea"), ("release", "My idea")):
                for ago, wanted in ((3600, "held"), (600, "waiting")):
                    with self.subTest(said=said, title=title, ago=ago):
                        self.setUp()
                        i, ident = self.asked_release()
                        save, was = self.sent(ident, "A", 1, ago), self.state["cursor"]
                        base = self.git("rev-parse", "refs/heads/" + self.branch)
                        with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - 2400)):
                            self.broken("hold", ident)
                            text = self.blob()
                            line = next(x for x in text.split("\n") if x.startswith("- **%s " % ident))
                            self.git("update-ref", "refs/heads/" + self.branch, base)
                            c.commit(self.repo, self.branch, base, text.replace(line, line.replace("Idea", title, 1)), "Web edit")
                        self.read()
                        self.assertEqual((self.held(i), was != self.state["cursor"]), ("hold", True))
                        self.next_page()
                        self.answer(ident, said, "Edit\n\nCo-Authored-By: Codex")
                        self.pull_events([save])
                        self.assertEqual(self.idea_row(i)["state"], wanted)

        def torn_ago(self, text, ago, twice="- **D90 — a: one · x:y**\n\n- **D90 — a: two · x:z**\n\n"):
            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - ago)):
                return self.torn(self.git("rev-parse", "refs/heads/" + self.branch), text, twice)

        def test_a_hold_in_any_box_of_a_broken_doc_is_no_older_saves_to_lift(self):
            """The idea's hold in each box salvage() takes for it, whichever number the box stands under now."""
            for shape in ("own", "reworded", "pasted twice", "under a step's number", "under a free number", "under a number leased since"):
                for said, ago, wanted in (("release", 3600, "held"), ("A", 3600, "held"), ("release", 600, "waiting")):
                    with self.subTest(shape=shape, said=said, ago=ago):
                        self.setUp()
                        i, ident = self.asked_release(90000)   # long before the broken doc's hold, so the row's stop tells which was taken
                        step = self.item("two", "word")
                        self.doc["items"] = [i, step]
                        self.next_page()
                        number, free = self.state["numbers"][step["key"]]["id"], "D%d" % self.state["next_id"]
                        save, page = self.sent(ident, "A", 1, ago), self.blob()
                        self.assertNotIn(free, page)
                        text = self.keel.merge(page, {"items": {ident: "hold"}, "comments": [], "feedback": ""})[0]
                        it = next(x for x in self.keel.parse(text)[1] if x["id"] == ident)
                        box = "\n".join(text.split("\n")[it["start"]:it["end"]]) + "\n"
                        copied = box.replace("Idea", "My idea", 1)
                        if shape == "reworded":
                            text = text.replace(box, copied, 1)
                        elif shape == "pasted twice":
                            text = page.replace("## Other items", copied + "\n## Other items", 1)
                        elif shape == "under a step's number":
                            text = text.replace("- **%s — release: " % ident, "- **%s — release: " % number, 1)
                        elif shape.startswith("under a "):
                            text = page.replace("## Other items", copied.replace(ident, free, 1) + "\n## Other items", 1)
                        self.torn_ago(text, 2400)
                        self.read()
                        self.assertEqual(self.held(i), "hold")
                        self.assertGreater(self.idea_row(i)["stop"]["at"], self.now - 2500, "the hold in the broken doc was taken")
                        if shape == "under a number leased since":
                            self.doc["items"].append(self.item("4", "word"))
                            self.doc["limits"] = dict(self.doc["limits"], **{"decisions-week": 9})   # room to ask it
                        self.next_page()
                        self.assertEqual(free in [r["id"] for r in self.state["numbers"].values()], shape == "under a number leased since")
                        self.typed_ago(ident, said, 1200, "Edit\n\nCo-Authored-By: Codex")
                        self.pull_events([save])
                        self.assertEqual(self.idea_row(i)["state"], wanted)

        def test_a_hold_in_a_broken_doc_no_pass_has_read_is_no_older_saves_to_lift(self):
            agent = "Edit\n\nCo-Authored-By: Codex"
            # an agent's release that itself mends the doc shows no author, so no Save goes over it
            for mended, ago, wanted in (("by the release", 3600, "held"), ("by the release", 600, "held"),
                                        ("before it", 3600, "held"), ("before it", 600, "waiting")):
                for said in ("release", "A"):
                    with self.subTest(mended=mended, ago=ago, said=said):
                        self.setUp()
                        i, ident = self.asked_release()
                        save, page = self.sent(ident, "A", 1, ago), self.blob()
                        text = self.keel.merge(page, {"items": {ident: "hold"}, "comments": [], "feedback": ""})[0]
                        self.torn_ago(text, 2400)
                        words = {"items": {ident: said}, "comments": [], "feedback": ""}
                        for at, whole in ((1800, page), (1200, self.keel.merge(page, words)[0]))[mended == "by the release":]:
                            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - at)):
                                c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), whole, agent)
                        self.pull_events([save])
                        self.assertEqual(self.idea_row(i)["state"], wanted)

        def test_a_broken_doc_since_the_page_asks_an_older_release_again(self):
            """Nothing tells which words a doc that does not parse gave the idea, so an older Save gives way to it: a step's
            box in it is asked about once more, never read a second time by another rule than salvage()'s."""
            for torn, ago, wanted in ((2400, 3600, "held"), (2400, 600, "waiting"), (4800, 3600, "held")):
                with self.subTest(torn=torn, ago=ago):
                    self.setUp()
                    i, ident = self.asked_release()
                    save, page = self.sent(ident, "A", 1, ago), self.blob()
                    text = self.keel.merge(page, {"items": {ident: "hold"}, "comments": [], "feedback": ""})[0] if torn > ago else page
                    self.torn_ago(text, torn)
                    if torn > ago:   # the commit that mends it shows the hold, and nothing tells it stood there before
                        with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - 2400)):
                            c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), text, "Web edit")
                    self.read()
                    self.next_page()
                    self.typed_ago(ident, "release", 1200, "Edit\n\nCo-Authored-By: Codex")
                    self.pull_events([save])
                    self.assertEqual(self.idea_row(i)["state"], wanted)
                    self.assertTrue([k for k in self.state["cards"] if k["id"] == ident] or wanted == "waiting", "the refusal is said")

        def test_an_unrelated_commit_makes_no_older_hold_newer(self):
            i, ident = self.asked_release()
            save = self.sent(ident, "A", 1, 3600)
            self.typed_ago(ident, "hold", 7200, "Web edit")
            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - 2400)):
                c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), self.blob() + "\nA note.\n", "Web edit")
            self.typed_ago(ident, "release", 1200, "Edit\n\nCo-Authored-By: Codex")
            self.pull_events([save])
            self.assertEqual(self.idea_row(i)["state"], "waiting")

        def test_a_tabs_resend_lifts_no_hold_an_agent_spelled_as_a_release(self):
            i, ident = self.asked_release()
            save = self.sent(ident, "A", 1, 3600)
            self.typed_ago(ident, "hold", 2400, "Web edit")
            self.read()
            self.typed_ago(ident, "release", 1200, "Edit\n\nCo-Authored-By: Codex")
            self.pull_events([save])
            self.assertEqual(self.idea_row(i)["state"], "held")

        def test_a_release_from_before_a_newer_stop_keeps_its_saves_feedback(self):
            for viewer, words in (("Sam", "keep these words"), ("Alex", "keep these words"), ("Sam", "")):
                with self.subTest(viewer=viewer, words=words):
                    self.setUp()
                    i, ident = self.asked_release()
                    old = self.git("rev-parse", "refs/heads/" + self.branch)
                    self.idea_stop(i, self.now)
                    self.assertNotIn("**%s —" % ident, self.next_page())
                    self.pull_events([self.sent(ident, "A", 1, 0, sha=old, feedback=words)] if viewer == "Sam" else
                                     [dict(self.sent(ident, "A", 1, 0, sha=old, feedback=words), **{"from": viewer})])
                    refused = self.keel.pins()[self.page_key].get("refused_saves")
                    self.assertEqual((self.held(i), bool(refused)), ("hold", not words), "a Save with nothing else is refused whole")
                    if words:
                        self.assertIn(words, self.blob())
                        self.assertEqual(self.state["cards"][-1]["id"], ident)

        def test_a_release_that_counted_is_no_refusal_when_a_tab_sends_it_again(self):
            for beside in (False, True):
                with self.subTest(beside=beside):
                    self.setUp()
                    i, ident = self.asked_release()
                    other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
                    other.update(group="word", blocked=False)
                    self.doc["items"] = [i, other]
                    c.constrain([other], self.state, self.now)
                    self.next_page()
                    two, old = self.state["numbers"][other["key"]]["id"], self.git("rev-parse", "refs/heads/" + self.branch)
                    self.pull_events([self.sent(ident, "A", 1, 0)])
                    self.next_page()
                    again = self.sent(ident, "A", 2, 0, sha=old, feedback="keep these words")
                    if beside:
                        again["data"]["items"][two] = "hold"
                    self.pull_events([again])
                    self.assertEqual((self.idea_row(i)["state"], self.held(other), self.state["cards"]),
                                     ("waiting", "hold" if beside else False, []))
                    self.assertIn("keep these words", self.blob())

        def test_a_refusal_met_again_is_the_newest_card(self):
            i, row = self.idea_page()
            for said in ("A", "go"):
                self.answer(row["id"], said, "Edit\n\nCo-Authored-By: Codex")
                self.read()
                self.assertEqual(self.state["cards"][-1], {"id": row["id"], "why": answers.ROOM})
                self.state["cards"] += [{"id": "D%d" % n, "why": answers.ROOM} for n in range(100, 139)] if said == "A" else []
            self.assertEqual(len(self.state["cards"]), 40)

        def test_the_last_word_stands_over_pulls_no_page_came_between(self):
            i, ident = self.asked_release()
            old = self.git("rev-parse", "refs/heads/" + self.branch)
            for seq, words in ((1, "B"), (2, "A"), (3, "BA")):   # a pass that failed after its pull renders no page
                saves = self.saves(*[("Sam", {ident: w}) for w in words])
                for n, sv in enumerate(saves):
                    sv.update(seq=10 * seq + n, data=dict(sv["data"], sha=old))
                self.pull_events(saves)
                self.assertEqual(self.idea_row(i)["state"], "held" if words == "B" else "waiting")

        def test_a_hold_after_its_release_stops_again_until_the_next_page(self):
            for page in ("before the first B", "showing it"):
                for road in ("one pull", "two pulls", "a web release"):
                    with self.subTest(page=page, road=road):
                        self.setUp()
                        i, ident = self.asked_release()
                        old = self.git("rev-parse", "refs/heads/" + self.branch)
                        self.pull_events(self.saves(("Sam", {ident: "B"})))
                        self.next_page()
                        free, hold = self.saves(("Sam", {ident: "A"}), ("Sam", {ident: "B"}))
                        for seq, sv in enumerate((free, hold), 2):
                            sv["seq"] = seq
                            if page.startswith("before"):
                                sv["data"]["sha"] = old
                        if road == "a web release":
                            self.answer(ident, "A", "Web edit")   # no pass has read it when the Save comes
                            self.pull_events([hold])
                        elif road == "two pulls":
                            self.pull_events([free])
                            self.assertEqual(self.idea_row(i)["state"], "waiting")
                            self.pull_events([hold])
                        else:
                            self.pull_events([free, hold])
                        self.assertEqual(self.held(i), "hold")
                        box = next(it for it in self.keel.parse(self.next_page())[1] if i["key"] in it["title"])
                        self.assertEqual((box["id"], box["answer"].strip()), (ident, "" if road == "a web release" else "B"))

        def said_on_two_pages(self, first, then, old=False, between=lambda ident: None):
            """FIRST Saved on a release question, a pass and its page, BETWEEN, then THEN Saved, from the first page where
            OLD: the idea."""
            i, ident = self.asked_release()
            page = self.git("rev-parse", "refs/heads/" + self.branch)
            self.pull_events(self.saves(*[("Sam", {ident: w}) for w in first]))
            self.next_page()
            self.idea_row(i)["stop"]["at"] -= 5   # an earlier pass's: two passes within one second have no order
            between(ident)
            later = self.saves(*[("Sam", {ident: w}) for w in then])
            for seq, sv in enumerate(later, 10):
                sv["seq"] = seq
                if old:
                    sv["data"]["sha"] = page
            self.pull_events(later)
            return i

        def test_both_spellings_of_hold_keep_the_last_word(self):
            for first, then, wanted in ((("B", "hold"), ("A", "B"), "held"), (("hold", "B"), ("A", "hold"), "held"),
                                        (("B",), ("hold", "A", "B"), "held"), (("B", "hold"), ("A", "B", "A"), "waiting")):
                with self.subTest(first=first, then=then):
                    self.setUp()
                    i = self.said_on_two_pages(first, then)
                    self.assertEqual((self.idea_row(i)["state"], self.state["cards"]), (wanted, []))

        def test_an_old_tab_releases_the_hold_it_typed_as_a_word(self):
            i = self.said_on_two_pages(("hold",), ("A",), old=True)
            self.assertEqual((self.idea_row(i)["state"], self.state["cards"]), ("waiting", []))
            self.setUp()   # words typed on GitHub since are newer than that tab's page
            i = self.said_on_two_pages(("hold",), ("A",), True, lambda ident: self.answer(ident, "not now", "Web edit"))
            self.assertEqual(self.held(i), "ambiguous")

        def test_an_untouched_release_lifts_no_later_hold(self):
            i, ident = self.asked_release()
            self.answer(ident, "A", "Web edit")   # the page is deployed at this commit too
            old = self.git("rev-parse", "refs/heads/" + self.branch)
            self.answer(ident, "B", "Web edit")
            self.now = c.time.time()
            self.read()
            self.next_page()
            self.assertEqual(self.held(i), "hold")
            self.idea_row(i)["stop"]["at"] -= 5
            save = self.saves(("Sam", {ident: "A"}))[0]
            save["data"].update(sha=old, feedback="an unrelated note")
            self.pull_events([save])
            self.assertEqual((self.held(i), "an unrelated note" in self.blob()), ("hold", True))

        def test_an_old_tabs_last_word_stands_though_its_saves_waited_for_the_pass(self):
            for viewer in ("Sam", "Alex"):   # the hold before the owner's release is the owner's or a guest's
                with self.subTest(viewer=viewer):
                    self.setUp()
                    i, ident = self.asked_release()
                    page = self.git("rev-parse", "refs/heads/" + self.branch)
                    self.pull_events(self.saves(("Sam", {ident: "hold"})))
                    self.next_page()
                    self.idea_row(i)["stop"]["at"] -= 3600   # the pass before
                    later = self.saves((viewer, {ident: "B"}), ("Sam", {ident: "A"}))
                    for seq, sv in enumerate(later, 10):
                        sv.update(seq=seq, at=c.dt.datetime.fromtimestamp(self.now - 900 + seq, c.dt.timezone.utc).isoformat())
                        sv["data"]["sha"] = page
                    self.pull_events(later)
                    self.assertEqual(self.idea_row(i)["state"], "waiting")

        def sent(self, ident, words, seq, ago, **data):
            """One Save of the owner's, AGO seconds old."""
            sv = self.saves(("Sam", {ident: words}))[0]
            return dict(sv, seq=seq, data=dict(sv["data"], **data),
                        at=c.dt.datetime.fromtimestamp(self.now - ago, c.dt.timezone.utc).isoformat())

        def test_a_release_a_tab_only_sends_again_lifts_no_hold_typed_since(self):
            for said in ("B", "hold"):
                with self.subTest(said=said):
                    self.setUp()
                    i, ident = self.asked_release()
                    page = self.git("rev-parse", "refs/heads/" + self.branch)
                    first = self.sent(ident, "A", 1, 1800)
                    self.answer(ident, said, "Web edit")
                    self.pull_events([first])
                    self.next_page()
                    self.assertEqual(self.held(i), "hold")
                    self.idea_row(i)["stop"]["at"] -= 3600
                    self.pull_events([first, self.sent(ident, "A", 2, 0, sha=page, feedback="an unrelated note")])
                    self.assertEqual((self.held(i), "an unrelated note" in self.blob()), ("hold", True))

        def test_a_hold_typed_after_a_saved_release_stands_in_either_spelling(self):
            for first, then in (("B", "hold"), ("hold", "B")):
                with self.subTest(first=first):
                    self.setUp()
                    i, ident = self.asked_release()
                    self.pull_events([self.sent(ident, first, 1, 5400)])
                    box = next(it for it in self.keel.parse(self.next_page())[1] if i["key"] in it["title"])
                    self.assertEqual((box["id"], box["answer"].strip()), (ident, first), "the box holds the owner's own word")
                    self.idea_row(i)["stop"]["at"] -= 3600
                    free = self.sent(ident, "A", 2, 900)
                    self.answer(ident, then, "Web edit")
                    self.pull_events([free])
                    self.assertEqual(self.held(i), "hold")

        def test_an_old_tabs_release_counts_after_holds_in_two_spellings_over_two_passes(self):
            for first, second, viewer in (("B", "hold", "Sam"), ("hold", "B", "Sam"), ("hold", "B", "Alex"), ("Hold", "hold", "Sam")):
                with self.subTest(first=first, second=second, viewer=viewer):
                    self.setUp()
                    i, ident = self.asked_release()
                    page = self.git("rev-parse", "refs/heads/" + self.branch)
                    for seq, (who, said) in enumerate(((None, first), (viewer, second)), 1):
                        sv = self.sent(ident, said, seq, 60, sha=page)
                        self.pull_events([sv if who in (None, "Sam") else dict(self.saves((who, {ident: said}))[0], seq=seq, at=sv["at"], data=sv["data"])])
                        self.next_page()
                        self.assertEqual(self.held(i), "hold")
                        self.idea_row(i)["stop"]["at"] -= 3600
                    self.pull_events([self.sent(ident, "A", 3, 0, sha=page)])
                    self.assertEqual(self.idea_row(i)["state"], "waiting")

        def test_a_kept_hold_leaves_a_fenced_page_as_it_was(self):
            i, ident = self.asked_release()
            self.common.registry["repos"]["sealed-repo"] = {}
            self.common.registry["scopes"] = {"hold": dict(repos=["sealed-repo"], confidential=True)}
            fence = b.Fence(self.common)
            doc = b.public(copy.deepcopy(self.doc), fence)
            self.pull_events([self.sent(ident, "hold", 1, 0)])
            pages = [self.blob()]
            for _ in range(4):
                selected = c.choose(doc, self.state, self.now)
                pages.append(c.scrub_page(c.render(doc, self.state, selected, pages[-1], self.keel), fence, self.keel, doc, self.state))
            self.assertEqual((len(set(pages[1:])), self.keel.parse(pages[-1])[1][0]["answer"].strip()), (1, "hold"))
            self.assertNotIn("no word picked", pages[-1])

        def test_a_torn_tip_whose_build_refuses_has_one_card(self):
            i, row = self.pushed_idea()
            self.broken("", row["id"])
            self.git("push", "-q", "origin", "refs/heads/" + self.branch)
            for _ in range(2):
                with patch.object(b, "build", side_effect=c.Refused("no build")), self.assertRaisesRegex(c.Refused, "no build"):
                    self.publish(self.only_args(only=None, bar="b"))
            state = c.load()
            self.assertEqual([x["id"] for x in state["cards"]].count("branch tip"), 1)
            old = [x for x in state["cards"] if x["id"] == "branch tip"]   # an earlier tip's card, the oldest of a full list
            state.update(cards=old + [{"id": "D%d" % n, "why": answers.ROOM} for n in range(100, 139)], cursor=self.state["cursor"])
            c.save(state)
            with patch.object(b, "build", side_effect=c.Refused("no build")), self.assertRaisesRegex(c.Refused, "no build"):
                self.publish(self.only_args(only=None, bar="b"))
            self.assertIn("branch tip", [x["id"] for x in c.load()["cards"]][-2:])

        def test_a_release_a_later_hold_beat_says_so(self):
            i, ident = self.asked_release()
            self.idea_stop(i, self.now + 600)
            self.state["numbers"][i["key"]]["stop"] = self.idea_row(i)["stop"]["event"]
            self.answer(ident, "A", "Web edit")
            self.read()
            self.assertEqual((self.held(i), self.state["cards"][-1]), ("hold", {"id": ident, "why": answers.LATER}))

        def test_a_release_sent_twice_counts_once_and_is_not_refused(self):
            i, ident = self.asked_release()
            self.pull_events(self.saves(("Sam", {ident: "A"}), ("Sam", {ident: "A"})))
            self.assertEqual((self.idea_row(i)["state"], self.state["cards"]), ("waiting", []))
            i, ident = (self.setUp(), self.asked_release())[1]
            self.pull_events(self.saves(("Sam", {ident: "A"}), ("Sam", {ident: "not now"})))
            self.assertEqual(self.held(i), "ambiguous")

        def test_a_web_release_after_a_saved_hold_stands(self):
            for before, wanted in ((c.CLOCKS + 60, "waiting"), (c.CLOCKS - 60, "held"), (None, "held")):
                with self.subTest(before=before):   # clocks that close, or a Save with no time, tell no order: it stays held
                    self.setUp()
                    i, ident = self.asked_release()
                    save = self.saves(("Sam", {ident: "B"}))[0]
                    save["at"] = before and c.dt.datetime.fromtimestamp(self.now - before, c.dt.timezone.utc).isoformat()
                    self.answer(ident, "A", "Web edit")
                    self.pull_events([save])
                    self.assertEqual(self.idea_row(i)["state"], wanted)

        def test_a_passs_own_letter_for_a_go_is_no_refused_answer(self):
            for said in ("go", "way:design", "A"):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    self.pull_events(self.saves(("Sam", {row["id"]: said})))
                    kept = {k: copy.deepcopy(self.state[k]) for k in ("cursor", "numbers")}
                    self.next_page()
                    self.state.update(kept)   # its push landed and was never confirmed
                    self.read()
                    self.assertEqual((self.idea_row(i)["state"], self.state["cards"]), ("go", []))

        def test_the_owners_go_confirms_a_spoken_one(self):
            i, row = self.idea_page()
            self.granted(i, "word")
            self.idea_row(i).update(state="go", due=self.now - 60)   # its wait is over
            self.pull_events(self.saves(("Sam", {row["id"]: "A"})))
            self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["grant"]["by"]), ("go", "course"))

        def test_words_keel_reads_as_no_answer_reach_the_page(self):
            for said in ("> not now", "> A", "## no", "---", "not now\n\n> quoted"):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    self.pull_events(self.saves(("Sam", {row["id"]: said})))
                    self.assertEqual((self.held(i), self.state["cards"]), ("ambiguous", [{"id": row["id"], "why": answers.UNPICKED}]))
                    self.assertIn(said.split("\n")[-1], self.next_page().split("## Open feedback")[-1])

        def test_words_on_a_release_question_ask_it_again(self):
            i, ident = self.asked_release()
            self.pull_events(self.saves(("Sam", {ident: "B"}), ("Sam", {ident: "not now"})))
            box = next(it for it in self.keel.parse(self.next_page())[1] if i["key"] in it["title"])
            self.assertEqual((self.held(i), (box["answer"] or "").strip()), ("ambiguous", ""))
            self.assertNotEqual(box["id"], ident)

        def test_an_old_tabs_resend_voids_no_release(self):
            i, row = self.idea_page()
            one, two = self.saves(("Sam", {row["id"]: "not now"}), ("Sam", {row["id"]: "hold"}))
            self.pull_events([one, two])
            self.next_page()
            ident = self.state["numbers"][i["key"]]["id"]
            self.assertNotEqual(ident, row["id"])
            self.idea_row(i)["stop"]["at"] -= 5   # an earlier pass's: two passes within one second have no order
            self.pull_events([dict(one, seq=3), dict(self.saves(("Sam", {ident: "A"}))[0], seq=4)])
            self.assertEqual(self.idea_row(i)["state"], "waiting")

        def test_a_stop_from_a_broken_doc_has_one_card_once_the_doc_is_mended(self):
            i, row = self.idea_page()
            base = self.state["cursor"]
            self.answer(row["id"], "not now", "Web edit")
            good = self.blob()
            self.git("update-ref", "refs/heads/" + self.branch, base)
            twice = good.replace("## Other items", "- **D90 — a: one · x:y**\n\n- **D90 — a: two · x:z**\n\n## Other items", 1)
            self.assertRaises(self.keel.Stop, self.keel.parse, twice)
            c.commit(self.repo, self.branch, c.commit(self.repo, self.branch, base, twice, "a hand edit"), good, "the doc mended")
            self.read()
            self.assertEqual(self.held(i), "ambiguous")
            self.assertEqual([k["why"] for k in self.state["cards"] if k["id"] == row["id"]], [answers.UNPICKED])

        def test_answer_again_rotates_the_number_and_only_a_fresh_save_grants(self):
            i, row = self.idea_page()
            old = self.saves(("Sam", {row["id"]: "A"}))
            self.pull_events(old)
            self.assertEqual(self.idea_row(i)["state"], "go")
            first = self.idea_row(i)["grant"]["event"]
            self.state["cursor"] = self.git("rev-parse", "refs/heads/" + self.branch)
            kept = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel)
            self.assertEqual(self.keel.parse(kept)[1][0]["answer"].strip(), "A", "a standing Go shows in its box")
            rows.transition(self.state, i["identity"], dict(event="fail", at=self.now, why="its checkout is gone"))
            text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel)
            box = self.keel.parse(text)[1][0]
            self.assertNotEqual(box["id"], row["id"])
            self.assertEqual((box["answer"] or "").strip(), "")
            with self.assertRaises(c.Refused):   # the old page, saved again
                c.prepare_save(self.keel, self.repo, self.branch, self.state, text, dict(old[0], seq=8))
            self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "asked again")
            self.answer(box["id"], "", title="go: Idea renamed · " + i["key"])
            self.read()
            self.assertNotIn("grant", self.idea_row(i))
            fresh = dict(self.saves(("Sam", {box["id"]: "A"}))[0], seq=9)
            self.pull_events([fresh])
            self.assertEqual(self.idea_row(i)["state"], "go")
            self.assertNotEqual(self.idea_row(i)["grant"]["event"], first)

        def test_an_old_release_lifts_no_later_stop(self):
            i, row = self.idea_page()
            self.idea_stop(i, self.now - 1000)
            c.choose(self.doc, self.state, self.now)
            old = self.state["numbers"][i["key"]]
            self.idea_stop(i, self.now - 900)
            say = lambda lease, at: answers.take(self.state, lease["id"], "release: Idea · " + i["key"], "A",
                                                 [("A", "release"), ("B", "hold")], at, "e%s" % at, True, True)
            self.assertEqual(say(old, self.now), answers.STALE)
            c.choose(self.doc, self.state, self.now)
            self.assertNotEqual(self.state["numbers"][i["key"]]["id"], old["id"])
            self.assertIsNone(say(self.state["numbers"][i["key"]], self.now + 1))
            self.assertEqual(self.idea_row(i)["state"], "waiting")

        def test_a_second_choice_on_a_go_holds(self):
            i, row = self.idea_page()
            self.answer(row["id"], "A", "Web edit")
            self.answer(row["id"], "B", "Web edit")
            self.read()
            self.assertEqual((self.held(i), self.state["cards"][-1]["why"]), ("ambiguous", answers.CHANGED))

        def test_a_stop_and_a_go_in_one_pull_leave_the_stop(self):
            for order in (("A", "not now"), ("not now", "A")):
                with self.subTest(order=order):
                    self.setUp()
                    i, row = self.idea_page()
                    self.pull_events(self.saves(*(("Sam", {row["id"]: said}) for said in order)))
                    self.assertEqual(self.held(i), "ambiguous")

        def test_a_resent_page_says_nothing_new(self):
            i, row = self.idea_page()
            self.answer(row["id"], "A", "Web edit")
            self.read()
            before = copy.deepcopy(self.state["ideas"])
            save = self.saves(("Sam", {row["id"]: "A"}))[0]
            _, sent = c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), save)
            self.assertEqual((sent["data"]["items"], self.state["ideas"]), ({}, before))

        def test_a_stop_that_quotes_a_hide_tag_fills_its_box(self):
            """keel's merge writes the tag as plain text: the words read back are still the Save's."""
            said = "hold: wrap the costs in <!-- reader-hide --> tags"
            i, row = self.idea_page()
            self.pull_events(self.saves(("Sam", {row["id"]: "hold"}), ("Sam", {row["id"]: said})))
            box = next(it for it in self.keel.parse(self.blob())[1] if it["id"] == row["id"])
            self.assertEqual((box["answer"], self.held(i), self.blob().count("wrap the costs")), (self.keel.tags_apart(said), "ambiguous", 1))

        def test_a_tagged_stop_typed_on_github_and_sent_by_a_page_is_one(self):
            """A hide tag typed on GitHub stands raw in the box; a page's Save of the same words is the same stop."""
            said = "not now: wrap the costs in <!-- reader-hide --> tags"
            for typed_first in (True, False):
                with self.subTest(typed_first=typed_first):
                    self.setUp()
                    i, row = self.idea_page()
                    save = self.saves(("Sam", {row["id"]: said}))[0]

                    def typed():
                        with patch.object(self.keel, "typed_apart", lambda answers: answers):   # the file's own bytes, not merge's
                            self.answer(row["id"], said, "Web edit")
                        self.assertIn(said, self.blob())
                        self.read()

                    def sent():
                        return c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), dict(save, seq=9))[1]["data"]
                    first, second = (typed, sent) if typed_first else (sent, typed)
                    first()
                    self.assertEqual(self.held(i), "ambiguous")
                    later = self.idea_row(i)["stop"]["at"] + rows.KILL + 1
                    rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=later))
                    rows.transition(self.state, i["identity"], dict(event="choose", by="course", id="gone", at=later, choice="go",
                                                                    offer=self.idea_row(i)["offer"]))
                    cards = len(self.state["cards"])
                    got = second()
                    self.assertEqual((self.idea_row(i)["state"], len(self.state["cards"])), ("go", cards))
                    if typed_first:
                        self.assertEqual((got["items"], got.get("feedback") or ""), ({}, ""))

        def test_a_raw_tag_in_a_box_reads_alike_round_a_broken_commit(self):
            """A torn commit that leaves the box alone types nothing; one that types it keeps the credit when it is mended."""
            for said in ("not yet: wrap it in quotes", "not yet: wrap it in <!-- reader-hide --> tags"):
                for typed_torn in (False, True):
                    with self.subTest(said=said, typed_torn=typed_torn), patch.object(self.keel, "typed_apart", lambda answers: answers):
                        self.setUp()
                        key, row = next((k, r) for k, r in self.state["numbers"].items() if r["action"] == "sail")
                        base = self.git("rev-parse", "refs/heads/" + self.branch)
                        typed = self.answer(row["id"], said, "Web edit")
                        good = self.blob()
                        self.assertIn(said, good)
                        if typed_torn:
                            typed = self.torn(base, good)
                            c.commit(self.repo, self.branch, typed, good, "mended")
                        else:
                            self.read()
                            self.torn(typed, good)
                        self.read()
                        self.assertEqual(self.state["words"][key]["sha"], typed)

        def test_a_judged_letter_that_quotes_a_raw_tag_keeps_its_word(self):
            """The judged line's grant is of the words as typed; other words put in that box have none."""
            _, row = next((k, r) for k, r in self.state["numbers"].items() if r["action"] == "sail")
            with patch.object(self.keel, "typed_apart", lambda answers: answers):
                self.answer(row["id"], "A - but keep `<!-- reader-hide -->` out of the docs", "Web edit")
            lines = [l for l in self.blob().split("\n") if "**Reopened.**" not in l]

            def box(read):
                return next(it for it in read("\n".join(lines))[1] if it["id"] == row["id"])
            it = box(self.keel.parse)
            lines[it["end"]:it["end"]] = ["", "  > **Picked.** %s, %s (judged %s)" % self.keel.condition_state(it), ""]
            it = box(lambda text: c.read_boxes(self.keel, text))
            self.assertTrue(it["judged"])
            self.assertEqual([c.word(self.keel, dict(it, answer=a), "sail") for a in (it["answer"], "what?", "A - but something else")],
                             ["sail", None, None])
            # a keel that has the judged line and no tags_apart: a helm updated before it
            with patch.object(self.keel, "tags_apart"):
                del self.keel.tags_apart
                it = box(lambda text: c.read_boxes(self.keel, text))
                self.assertEqual([c.word(self.keel, dict(it, answer=a), "sail") for a in ("B", "what?")], ["hold", None])

        def test_a_tab_left_open_stops_an_idea_once(self):
            for said in ("hold", "not now", "kill", "not now: <!-- reader-hide --> first"):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    save = self.saves(("Sam", {row["id"]: said}))[0]
                    c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), save)
                    stood = copy.deepcopy(self.idea_row(i)["stop"])
                    self.answer(row["id"], said, "Web edit")
                    self.read()
                    self.assertEqual(self.idea_row(i)["stop"], stood, "its commit is the same stop")
                    later = stood["at"] + rows.KILL + 1
                    rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=later))
                    rows.transition(self.state, i["identity"], dict(event="choose", by="course", id="gone", at=later, choice="go",
                                                                    offer=self.idea_row(i)["offer"]))
                    _, sent = c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), dict(save, seq=9))
                    self.assertEqual((sent["data"]["items"], self.idea_row(i)["state"]), ({}, "go"))
                    self.now = later + 60   # what is typed now comes after the release
                    self.typed_ago(row["id"], "", 0, "Web edit")
                    self.typed_ago(row["id"], said, 0, "Web edit")
                    cards = len(self.state["cards"])
                    self.read()
                    self.assertEqual((self.idea_row(i)["state"], len(self.state["cards"])), ("go", cards))
                    self.typed_ago(row["id"], "stop this one", 0, "Web edit")
                    self.read()
                    self.assertEqual(self.held(i), "ambiguous", "new words on the old number still stop")

        def test_a_change_of_mind_on_one_number_is_no_resend(self):
            for said, kind in ((("hold", "kill", "hold"), "hold"), (("not now", "kill", "not now"), "ambiguous"),
                               (("kill", "hold", "kill"), "kill")):
                with self.subTest(said=said, road="saves"):
                    self.setUp()
                    i, row = self.idea_page()
                    self.pull_events(self.saves(*(("Sam", {row["id"]: w}) for w in said)))
                    self.assertEqual(self.held(i), kind)
                    self.assertIsNotNone(self.idea_row(i)["stop"]["killed"], "the kill's cooldown runs on")
                with self.subTest(said=said, road="commits"):
                    self.setUp()
                    i, row = self.idea_page()
                    for w in said:
                        self.answer(row["id"], w, "Web edit")
                    self.read()
                    self.assertEqual(self.held(i), kind)

        def test_a_stop_said_again_after_a_refused_yes_is_no_resend(self):
            """hold, a yes refused on that old number, hold: the last word stands, once, though a Go was given in between."""
            for said, kind in (("hold", "hold"), ("not now", "ambiguous")):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    saves = self.saves(*(("Sam", {row["id"]: w}) for w in (said, said, "A", "A", said, said)))
                    for n, (save, wanted) in enumerate(zip(saves, ("held", "go", "go", "go", "held", "go"))):
                        self.pull_events([save])
                        self.assertEqual(self.idea_row(i)["state"], wanted, "Save %d" % (n + 1))
                        if wanted == "held":
                            self.assertEqual(self.held(i), kind)
                            at = self.idea_row(i)["stop"]["at"] + 1
                            rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed%d" % n, at=at))
                            self.next_page()
                            rows.transition(self.state, i["identity"], dict(event="choose", by="course", id="gone%d" % n, at=at, choice="go",
                                                                            offer=self.idea_row(i)["offer"]))

        def released_go(self, i, tag):
            """The owner's release and a Go on newer pages."""
            at = self.idea_row(i)["stop"]["at"] + 1
            rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed" + tag, at=at))
            self.next_page()
            rows.transition(self.state, i["identity"], dict(event="choose", by="course", id="gone" + tag, at=at, choice="go",
                                                            offer=self.idea_row(i)["offer"]))
            self.next_page()

        def test_a_yes_refused_under_a_hold_makes_no_stop_said_again_newer(self):
            """Saves of the first page, in order; "go" is the owner's release and Go on newer pages. The last Save is an old tab's."""
            for steps in (("not now", "go", "A", "not now", "go", "not now"), ("hold", "A", "hold", "go", "hold"), ("hold", "A", "go", "hold")):
                with self.subTest(steps=steps):
                    self.setUp()
                    i, row = self.idea_page()
                    saves = iter(self.saves(*(("Sam", {row["id"]: w}) for w in steps if w != "go")))
                    for n, step in enumerate(steps):
                        if step == "go":
                            self.assertTrue(self.held(i), "step %d" % n)
                            self.released_go(i, str(n))
                        else:
                            self.pull_events([next(saves)])
                            self.next_page()
                    self.assertEqual(self.idea_row(i)["state"], "go")

        def test_a_yes_refused_under_a_stopped_run_makes_no_stop_said_again_newer(self):
            for said in ("not now", "hold"):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    saves = iter(self.saves(*(("Sam", {row["id"]: w}) for w in (said, "A", said))))
                    self.granted(i, "go")
                    at = self.now - 40
                    rows.transition(self.state, i["identity"], dict(event="start", at=at, attempt="t1", usd=5, **SIZED))
                    c.save(self.state)
                    for _ in range(2):
                        self.pull_events([next(saves)])
                        self.assertEqual((self.idea_row(i)["state"], "stop" in self.idea_row(i)), ("starting", True))
                    rows.transition(self.state, i["identity"], dict(event="sealed", at=at, attempt="t1", why="never queued"))
                    self.assertTrue(self.held(i))
                    self.released_go(i, "1")
                    self.pull_events([next(saves)])   # an old tab's
                    self.assertEqual(self.idea_row(i)["state"], "go")

        def test_a_yes_and_a_stop_pulled_again_after_a_failed_commit_leave_the_stop_a_resend(self):
            i, row = self.idea_page()
            hold, yes, stop, late = self.saves(*(("Sam", {row["id"]: w}) for w in ("hold", "A", "not now", "not now")))
            self.pull_events([hold])
            self.next_page()
            self.released_go(i, "1")
            with patch.object(self.keel, "plumb_commit", side_effect=OSError(28, "full")), self.assertRaises(OSError):
                self.pull_events([yes, stop])
            self.state = c.load()   # the next pass starts from the disk
            self.pull_events([yes, stop])
            self.next_page()
            self.assertEqual(self.held(i), "ambiguous")
            self.released_go(i, "2")
            self.pull_events([late])
            self.assertEqual(self.idea_row(i)["state"], "go")

        def test_a_stop_on_an_unread_note_is_kept_until_it_reads(self):
            i, row = self.ledger()
            tip, state = self.state["cursor"], self.state
            state["next_id"] += 5
            other = dict(copy.deepcopy(i), key="note-fedcba654321", identity=c.ideas.identity("pool/two.md"))
            c.constrain([other], state, self.now)   # the switch, while its proposal does not read
            self.assertEqual((state["version"], list(state["ideas"])), (2, [other["identity"]]))
            for road in ("page", "branch", "session", "unread page", "edited title"):
                for said in ("hold", "kill"):
                    with self.subTest(road=road, said=said):
                        self.state = copy.deepcopy(state)
                        self.git("update-ref", "refs/heads/" + self.branch, tip)
                        if road == "page":
                            c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(),
                                           self.saves(("Sam", {row["id"]: said}))[0])
                        elif road == "unread page":
                            save = self.saves(("Sam", {row["id"]: said}))[0]
                            save["data"]["sha"] = "0" * 40
                            self.assertRaises(c.Refused, c.prepare_save, self.keel, self.repo, self.branch, self.state, self.blob(), save)
                        elif road in ("branch", "edited title"):
                            self.answer(row["id"], said, **({"title": "go: a title of my own"} if road != "branch" else {}))
                            self.read()
                            self.assertEqual(self.state["cards"][-1]["why"], answers.KEPT)
                        else:
                            self.assertTrue(answers.session_stop(self.state, i["key"], said, self.now))
                        c.constrain([i], self.state, self.now + 1)
                        self.assertEqual((self.held(i), self.state["words"]), (said, {}))
                        edited = dict(copy.deepcopy(i), key="note-123456abcdef")
                        c.constrain([edited], self.state, self.now + 2)
                        self.assertEqual(answers.named(self.state, row["id"]), [i["identity"]], "its old number still finds it")

        def test_a_resend_beside_a_refused_answer_keeps_the_feedback(self):
            i, row = self.idea_page()
            other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
            self.doc["items"] = [i, other]
            c.constrain(self.doc["items"], self.state, self.now)
            text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel)
            self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "two questions")
            old = self.state["numbers"][other["key"]]["id"]
            save = self.saves(("Sam", {row["id"]: "hold", old: "A"}))[0]
            save["data"]["feedback"] = "keep these words"
            answers.take(self.state, row["id"], "go: Idea · " + i["key"], "hold", [], self.now, "e", False, True)
            rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=self.now + 1))
            rows.transition(self.state, other["identity"], dict(event="fail", at=self.now, why="its checkout is gone"))
            other["proposal"]["size"] = "xs"
            c.constrain(self.doc["items"], self.state, self.now + 1)
            text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now + 1), text, self.keel)
            _, sent = c.prepare_save(self.keel, self.repo, self.branch, self.state, text, save)
            self.assertEqual((sent["data"]["items"], sent["data"]["feedback"]), ({}, "keep these words"))
            self.assertEqual(self.state["cards"][-1]["id"], old, "the refused answer is said")

        def next_page(self, numbers=None):
            """The page the next pass renders over what the branch holds now, committed as the live one."""
            numbers = copy.deepcopy(self.state["numbers"]) if numbers is None else numbers
            for i in self.doc["items"]:
                held = (self.idea_row(i) or {}).get("state") == "held"   # a step has no row
                i.update(group="blocked" if held else "word", blocked=held)
            outgoing = []
            text = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now), self.blob(), self.keel,
                            numbers=numbers, outgoing=outgoing)
            c.told(self.state, outgoing)
            self.state["cursor"] = c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), text, "a pass")
            c.save(self.state)
            return text

        def test_an_unchanged_go_beside_a_refused_answer_keeps_the_feedback(self):
            i, row = self.idea_page()
            other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
            self.doc["items"] = [i, other]
            c.constrain(self.doc["items"], self.state, self.now)
            self.granted(i, "go")
            self.assertIn("➤ Answer:\n  A", self.next_page())
            old = self.state["numbers"][other["key"]]["id"]
            save = self.saves(("Sam", {row["id"]: "A", old: "A"}))[0]
            save["data"]["feedback"] = "keep these words"
            other["proposal"]["size"] = "xs"
            c.constrain(self.doc["items"], self.state, self.now + 1)
            self.next_page()
            self.pull_events([save])
            self.assertIn("keep these words", self.blob())
            self.assertEqual([k["id"] for k in self.state["cards"]], [old])
            self.assertEqual((self.idea_row(i)["state"], self.idea_row(other)["state"]), ("go", "waiting"))

        def test_free_words_sent_again_are_carried_once_under_their_own_number(self):
            i, row = self.idea_page()
            save = self.saves(("Sam", {row["id"]: "not now, wait for the audit"}))[0]
            for seq in range(1, 4):
                self.pull_events([dict(save, seq=seq)])
                text = self.next_page()
                self.assertEqual((text.count("wait for the audit"), len(self.state["cards"])), (1, 1), seq)
                self.assertIn("> %s, go's answer box" % row["id"], text)
                for generated in ("> Proposal:", "> Owner steps:", "> Start:", "> Estimate:"):
                    self.assertNotIn(generated, text)
            self.assertEqual(self.held(i), "ambiguous")

        def test_late_words_on_a_question_with_no_lease_left_reach_the_page(self):
            i, row = self.idea_page()
            save = self.saves(("Sam", {row["id"]: "not now, wait for the audit"}))[0]
            old = i["key"]
            i.update(key="note-123456abcdef")
            c.constrain(self.doc["items"], self.state, self.now)
            del self.state["numbers"][old]
            self.next_page()
            self.next_page()
            self.pull_events([save])
            self.assertEqual((self.held(i), [k["why"] for k in self.state["cards"]]), ("ambiguous", [answers.UNPICKED]))
            text = self.next_page()
            self.assertIn("> not now, wait for the audit", text)
            self.assertNotIn("> Proposal:", text)
            self.assertNotIn("> Start:", text)

        def test_a_stop_on_a_question_whose_title_was_broken_is_settled(self):
            for beside in (False, True):
                with self.subTest(beside=beside):
                    self.setUp()
                    i, row = self.idea_page()
                    other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
                    self.doc["items"] = [i, other]
                    c.constrain(self.doc["items"], self.state, self.now)
                    self.next_page()
                    second = self.state["numbers"][other["key"]]["id"]
                    save = self.saves(("Sam", {row["id"]: "not now, wait for the audit", **({second: "A"} if beside else {})}))[0]
                    save["data"]["feedback"] = "keep these words"
                    self.answer(row["id"], "", title="my own title")
                    self.pull_events([save])
                    self.assertEqual((self.held(i), self.idea_row(other)["state"]), ("ambiguous", "go" if beside else "waiting"))
                    self.assertEqual(self.state["cards"], [{"id": row["id"], "why": answers.UNPICKED}])
                    text = self.next_page()
                    self.assertEqual((text.count("wait for the audit"), text.count("keep these words")), (1, 1))

        def test_a_second_answer_over_a_go_shown_as_its_letter(self):
            for said, why in (("B", answers.CHANGED), ("way:design", answers.CHANGED), ("not now, wait for the audit", answers.UNPICKED),
                              ("go", None), ("hold", None)):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    first, second = self.saves(("Sam", {row["id"]: "go"}), ("Sam", {row["id"]: said}))
                    self.pull_events([first])
                    self.assertIn("➤ Answer:\n  A", self.next_page())
                    self.pull_events([second])
                    self.assertEqual(self.held(i, c.load()), {"go": False, "hold": "hold"}.get(said, "ambiguous"))
                    self.assertEqual([k["why"] for k in self.state["cards"]], [why] if why else [])
                    self.assertEqual(self.next_page().count("wait for the audit"), int(why == answers.UNPICKED))

        def test_a_kept_choice_stands_as_a_go_does(self):
            """A tapped choice that is tried again after a start the queue never took, and one that waits for its time."""
            for kept in (dict(event="fail", why="no room", keep=True), dict(event="defer", due=9e9)):
                for said, held in (("B", "ambiguous"), ("go", False), ("A", False), ("hold", "hold")):
                    with self.subTest(kept=kept["event"], said=said):
                        self.setUp()
                        i, row = self.idea_page()
                        first, second = self.saves(("Sam", {row["id"]: "go"}), ("Sam", {row["id"]: said}))
                        self.pull_events([first])
                        rows.transition(self.state, i["identity"], dict(kept, at=self.now))
                        c.save(self.state)
                        state = self.idea_row(i)["state"]
                        self.assertIn("➤ Answer:\n  A", self.next_page())
                        self.read()   # the pass's own letter is no answer
                        self.assertEqual((self.idea_row(i)["state"], self.state["cards"]), (state, []))
                        self.pull_events([second])
                        self.assertEqual(self.held(i, c.load()), held)
                        self.assertEqual([k["why"] for k in self.state["cards"]], [answers.CHANGED] if held == "ambiguous" else [])
                        if not held:
                            self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["grant"]["choice"]), (state, "go"))

        def test_a_go_on_a_spoken_wait_is_start_now(self):
            i, row, again = self.variants()
            again("word")
            self.pull_events(self.saves(("Sam", {row["id"]: "B"})))
            self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["grant"]["choice"]), ("go", "way:design"))

        def test_owed_words_double_no_feedback(self):
            i, row = self.idea_page()
            first, second = self.saves(("Sam", {}), ("Sam", {row["id"]: "not now, wait for the audit"}))
            for save in (first, second):
                save["data"]["feedback"] = "keep these words"
            i.update(key="note-123456abcdef")
            c.constrain(self.doc["items"], self.state, self.now)
            self.next_page()
            self.pull_events([first, second])
            self.assertEqual([self.blob().count(w) for w in ("keep these words", "wait for the audit")], [1, 1])

        def test_words_the_page_shows_otherwise_are_told_once(self):
            for said in ("> not now qq", "not now, wait for the audit"):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    save = self.saves(("Sam", {row["id"]: said}))[0]
                    i.update(key="note-123456abcdef")
                    c.constrain(self.doc["items"], self.state, self.now)
                    self.next_page()
                    for seq in range(1, 4):
                        self.pull_events([dict(save, seq=seq)])
                        text = self.next_page()
                        shown = text.replace("audit", "[scope]")   # as the page's own fence would
                        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], shown + "\n", "fenced")
                        self.assertEqual((text.count("answer box (no word picked)"), len(self.state["cards"])), (1, 1), seq)

        def test_words_are_told_only_once_the_page_has_them(self):
            i, row = self.idea_page()
            other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
            self.doc["items"] = [i, other]
            c.constrain(self.doc["items"], self.state, self.now)
            self.next_page()
            words, stop = self.saves(("Sam", {row["id"]: "not now, wait for the audit"}),
                                     ("Sam", {self.state["numbers"][other["key"]]["id"]: "hold"}))
            i.update(key="note-" + "2" * 12)
            c.constrain(self.doc["items"], self.state, self.now)
            self.next_page()
            with patch.object(self.keel, "plumb_commit", side_effect=OSError(28, "full")), self.assertRaises(OSError):
                self.pull_events([words, stop])
            self.state = c.load()   # the next pass starts from the disk
            self.assertEqual(self.held(other), "hold")
            self.pull_events([words, stop])
            self.assertEqual(self.next_page().count("wait for the audit"), 1)

        def test_words_a_later_letter_replaced_reach_the_page_when_sent_again(self):
            i, row = self.idea_page()
            words, letter = self.saves(("Sam", {row["id"]: "not now, wait for the audit"}), ("Sam", {row["id"]: "A"}))
            self.pull_events([words, letter])
            self.next_page()
            for seq in (3, 4):
                self.pull_events([dict(words, seq=seq)])
                self.assertEqual(self.next_page().count("wait for the audit"), 1)
            self.assertEqual(self.held(i), "ambiguous")

        def test_a_guests_choice_leaves_the_owners_go(self):
            for said in ("B", "way:design"):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    first, guest = self.saves(("Sam", {row["id"]: "A"}), ("Alex", {row["id"]: said}))
                    self.pull_events([first])
                    self.next_page()
                    self.pull_events([guest])
                    self.assertEqual((self.idea_row(i)["state"], [k["why"] for k in self.state["cards"]]), ("go", [answers.ROOM]))

        def test_the_last_word_stands_over_broken_commits(self):
            i, row = self.idea_page()
            twice = lambda text: text.replace("## Other items", "- **%s — again: twice · x:y**\n\n## Other items" % row["id"], 1)
            title = self.keel.parse(self.blob())[1][0]["title"]
            page = self.blob()
            for before, last in (("", "hold"), ("hold", "hold")):
                with self.subTest(before=before):
                    self.setUp()
                    i, row = self.idea_page()
                    if before:
                        self.answer(row["id"], before)
                        self.read()
                    for said, name in (("hold", title), ("kill", "go: my words · " + i["key"]), (last, "go: my words · " + i["key"])):
                        text = self.keel.merge(page, {"items": {row["id"]: said}, "comments": [], "feedback": ""})[0].replace(title, name)
                        c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), twice(text), "a hand edit")
                    self.now += 60
                    with patch.object(c, "git", side_effect=self.later(5)):
                        self.read()
                    self.assertEqual(self.held(i), "hold")

        def test_the_last_of_two_stops_in_one_second_stands_over_broken_commits(self):
            i, row = self.idea_page()
            page, second = self.blob(), "%d" % self.now
            real = c.git
            for said in ("hold", "kill"):
                text = self.keel.merge(page, {"items": {row["id"]: said}, "comments": [], "feedback": ""})[0]
                text = text.replace("## Other items", "- **%s — again: twice · x:y**\n\n## Other items" % row["id"], 1)
                c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), text, "a hand edit")
            with patch.object(c, "git", side_effect=lambda repo, *a, **kw: second if "--format=%ct" in a else real(repo, *a, **kw)):
                self.read()
            self.assertEqual(self.held(i), "kill")

        def test_two_choices_hold_though_no_pass_read_the_first(self):
            for first, last in (("A", "B"), ("B", "A"), ("go", "way:design"), ("A", "go")):
                for by, switched in (("Sam", True), ("Alex", True), ("Sam", False)):
                    with self.subTest(first=first, by=by, switched=switched):
                        self.setUp()
                        i, row = self.idea_page()
                        if not switched:
                            self.before_the_rows(i)
                        save = self.saves((by, {row["id"]: last}))
                        self.answer(row["id"], first, "Web edit")
                        self.pull_events(save)
                        c.constrain([i], self.state, self.now)
                        whys = [k["why"] for k in self.state["cards"]]
                        if (first, last) == ("A", "go") or by == "Alex":
                            self.assertEqual(self.idea_row(i)["grant"]["choice"], "way:design" if first == "B" else "go")
                            self.assertEqual(whys, [] if (first, last) == ("A", "go") else [answers.ROOM])
                        else:
                            self.assertEqual((self.held(i), whys[0]), ("ambiguous", answers.CHANGED))

        def before_the_rows(self, i):
            del self.state["ideas"], self.state["numbers"][i["key"]]["idea"]
            self.state["version"] = 1

        def test_a_choice_that_was_not_the_owners_gives_way_to_the_owners(self):
            for first, last in (("B", "A"), ("A", "A"), ("way:design", "go"), ("Taken unattended (yolo): B — way:design", "A")):
                for who in ("agent, unread", "agent, refused", "guest, refused"):
                    with self.subTest(first=first, last=last, who=who):
                        self.setUp()
                        i, row = self.idea_page()
                        guest, owner = self.saves(("Alex", {row["id"]: first}), ("Sam", {row["id"]: last}))
                        if who.startswith("agent"):
                            self.answer(row["id"], first, "Edit\n\nCo-Authored-By: Codex")
                            if who.endswith("refused"):
                                self.read()
                        elif not first.startswith("Taken"):   # its pass ends before its render
                            self.pull_events([guest])
                        self.assertNotIn("grant", self.idea_row(i))
                        self.pull_events([dict(owner, seq=2)])
                        self.assertEqual(self.idea_row(i)["grant"]["choice"], "go")

        def test_a_stop_that_was_not_the_owners_still_holds(self):
            i, row = self.idea_page()
            save = self.saves(("Sam", {row["id"]: "A"}))
            self.answer(row["id"], "not now", "Edit\n\nCo-Authored-By: Codex")
            self.pull_events(save)
            self.assertEqual(self.held(i), "ambiguous")

        def test_an_agents_choice_over_a_standing_go_is_no_second_choice(self):
            i, row = self.idea_page()
            save = self.saves(("Sam", {row["id"]: "A"}))
            self.pull_events(save)
            self.answer(row["id"], "B", "Edit\n\nCo-Authored-By: Codex")
            self.pull_events([dict(save[0], seq=2)])
            self.assertEqual(self.idea_row(i)["grant"]["choice"], "go")

        def test_words_committed_before_a_pull_failed_are_carried_once(self):
            i, other, ident = self.departed()
            words, stop = self.saves(("Sam", {ident: "not now, wait for the audit"}),
                                     ("Sam", {self.state["numbers"][other["key"]]["id"]: "hold"}))
            self.leaves(i)
            real, tries = self.keel.plumb_commit, []
            def second_fails(*a, **kw):
                tries.append(1)
                if len(tries) == 2:
                    raise OSError(28, "full")
                return real(*a, **kw)
            with patch.object(self.keel, "plumb_commit", side_effect=second_fails), self.assertRaises(OSError):
                self.pull_events([words, stop])
            self.state = c.load()
            self.pull_events([words, stop])
            self.next_page()
            for seq in (3, 4):
                self.pull_events([words, stop, dict(words, seq=seq)])
                self.assertEqual(self.next_page().count("wait for the audit"), 1)

        def test_a_source_that_reads_no_idea_makes_no_rows_while_words_wait(self):
            i, row = self.ledger()
            self.state["words"][i["key"]] = dict(word="hold", at=77, sha=None)
            self.assertIn("none read", c.constrain([], self.state, self.now))
            self.assertEqual((self.state["version"], self.state["cards"]), (1, []))
            self.assertIsNone(c.constrain([i], self.state, self.now))
            self.assertEqual(self.held(i), "hold")
            self.setUp()
            i, row = self.idea_page()
            self.before_the_rows(i)
            self.assertIsNone(c.constrain([], self.state, self.now))
            self.assertEqual(self.state["version"], 2, "nothing waits")

        def departed(self):
            """An idea whose question left the page, another whose question stands, and the first one's old number."""
            i, row = self.idea_page()
            other = dict(copy.deepcopy(i), key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
            self.doc["items"] = [i, other]
            c.constrain(self.doc["items"], self.state, self.now)
            self.next_page()
            return i, other, row["id"]

        def leaves(self, i):
            i.update(key="note-" + "2" * 12)
            c.constrain(self.doc["items"], self.state, self.now)
            self.next_page()

        def test_words_of_a_refused_save_are_carried_by_the_next(self):
            for apart in (False, True):
                with self.subTest(apart=apart):
                    self.setUp()
                    i, other, ident = self.departed()
                    title = next(it["title"] for it in self.keel.parse(self.blob())[1] if it["id"] != ident)
                    bad, good = self.saves(*[("Sam", {ident: "not now, wait for the audit"})] * 2)
                    bad["data"]["feedback"] = "What is this?\n- **%s — %s**" % (self.state["numbers"][other["key"]]["id"], title)
                    good["data"]["feedback"] = "what is the second one?"
                    self.leaves(i)
                    if apart:
                        self.pull_events([bad])
                        self.next_page()
                    self.pull_events([bad, good])
                    self.pull_events([bad, good, dict(good, seq=3)])
                    text = self.next_page()
                    self.assertEqual((text.count("wait for the audit"), text.count("the second one?")), (1, 1))
                    self.assertEqual((self.held(i), len(self.state["cards"])), ("ambiguous", 1))

        def test_two_tabs_words_reach_the_page_once_each(self):
            i, _, ident = self.departed()
            saves = self.saves(("Sam", {ident: "not now, wait for the audit"}), ("Sam", {ident: "later\n\n> after zebra"}))
            self.leaves(i)
            for seq in range(1, 7):
                self.pull_events([dict(saves[seq % 2], seq=seq)])
                text = self.next_page()
            self.assertEqual((text.count("the audit"), text.count("zebra"), len(self.state["cards"])), (1, 1, 1))
            self.assertEqual(self.held(i), "ambiguous")

        def test_words_a_refused_push_took_back_are_not_told(self):
            i, row = self.pushed_idea()
            save = self.saves(("Sam", {row["id"]: "not now, wait for the audit"}))[0]
            self.pull_events([save])
            self.git("push", "-q", "origin", "refs/heads/" + self.branch)
            self.state["origin_tip"] = self.state["cursor"]
            c.save(self.state)
            def build(*a, course_state=None, **kw):
                c.constrain([i], course_state, c.time.time())
                return dict(copy.deepcopy(self.doc), items=[dict(copy.deepcopy(i), group="blocked", blocked=True)])
            with patch.object(b, "build", side_effect=build), patch.object(self.keel, "sheep_pull"), \
                    patch.object(self.keel, "sheep", side_effect=self.deployed), patch("builtins.print"):
                with patch.object(c, "pushed", return_value=False), self.assertRaisesRegex(c.Refused, "push was refused"):
                    self.publish(self.only_args(only=None, bar="b"))
                self.state = c.load()
                self.assertEqual(self.state.get("told", []), [])
                self.answer(row["id"], "A", "Web edit")   # the owner's edit that beat the push
                self.git("push", "-q", "origin", "refs/heads/" + self.branch)
                self.publish(self.only_args(only=None, bar="b"))
            self.state = c.load()
            self.assertEqual(self.blob().count("wait for the audit"), 0)
            self.pull_events([dict(save, seq=2)])
            self.assertEqual((self.blob().count("wait for the audit"), self.held(i)), (1, "ambiguous"))

        def test_an_old_go_page_leaves_a_hold_from_before_the_rows(self):
            for switched in (False, True):
                for said, kind in (("A", "hold"), ("B", "hold"), ("way:design", "hold"), ("D", "kill"), ("later", "ambiguous")):
                    with self.subTest(switched=switched, said=said):
                        self.setUp()
                        i, row = self.ledger()
                        ident = row["id"]
                        self.answer(ident, "")
                        self.state["cursor"] = self.git("rev-parse", "refs/heads/" + self.branch)
                        save = self.saves(("Sam", {ident: said}))[0]
                        self.asks_release(i, ident)
                        if switched:
                            c.constrain([i], self.state, self.now)
                        try:
                            self.pull_events([save])
                        except c.Refused:
                            pass
                        c.constrain([i], self.state, self.now)
                        self.assertEqual(self.held(i), kind)

        def asks_release(self, i, ident):
            """S4's page for a held idea: its release question, on the number its go question had."""
            self.state["words"][i["key"]] = dict(word="hold", at=self.now - 9, sha=None)
            self.state["numbers"][i["key"]] = dict(id=ident, action="release", seen=self.now)
            i.update(group="blocked", blocked=True)
            text = c.render(self.doc, self.state, [(self.doc["items"][0], "release")], keel=self.keel)
            self.state["cursor"] = c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), text, "asks a release")
            c.save(self.state)

        def test_a_newer_hold_outlives_an_older_release_before_the_rows(self):
            i, row = self.ledger()
            self.asks_release(i, row["id"])
            save = self.saves(("Sam", {row["id"]: "hold"}))
            self.answer(row["id"], "release", "Web edit")
            self.pull_events(save)
            self.assertEqual(self.state["words"][i["key"]]["word"], "hold")
            self.assertEqual(self.state["cards"][-1]["why"], answers.LATER)
            c.constrain([i], self.state, self.now)
            self.assertEqual(self.held(i), "hold")

        def test_a_yes_from_a_doc_with_a_doubled_title_is_asked_to_be_typed_again(self):
            i, row = self.idea_page()
            page = self.keel.merge(self.blob(), {"items": {row["id"]: "A"}, "comments": [], "feedback": ""})[0]
            title = self.keel.parse(page)[1][0]["title"]
            twice = page.replace("## Other items", "- **%s — %s**\n\n## Other items" % (row["id"], title), 1)
            for text in (twice, page):
                c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), text, "a hand edit")
            self.read()
            self.assertNotIn("grant", self.idea_row(i))
            self.assertIn("retype it", self.state["cards"][-1]["why"])

        def test_a_stop_kept_with_no_number_is_no_replay_of_the_switchs(self):
            i, row = self.ledger()
            key = i["key"]
            self.state["words"][key] = dict(word="hold", at=self.now - 9, sha=None)
            c.constrain([i], self.state, self.now)
            rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=self.now + 1))
            i["key"] = "note-123456abcdef"
            c.constrain([i], self.state, self.now + 2)
            del self.state["numbers"][key]
            self.assertEqual(answers.take(self.state, None, "go: Idea · " + key, "hold", [], self.now + 3, "gap:%s:%s" % ("f" * 40, key), False,
                                          False), answers.KEPT)
            for again in (False, True):
                state = copy.deepcopy(self.state)
                if again:   # an attended session's hold on the old key, beside the one kept
                    self.assertEqual(answers.session_stop(state, key, "hold", self.now + 4), "kept")
                c.constrain([dict(i, key=key)], state, self.now + 5)
                self.assertEqual(self.held(dict(i, key=key), state), "hold")

        def test_two_stops_of_one_tab_keep_their_order_when_read_late(self):
            for first, last, kind in (("kill", "hold", "hold"), ("not now, wait for the audit", "kill", "kill")):
                with self.subTest(first=first):
                    self.setUp()
                    i, row = self.idea_page()
                    with patch.object(self, "read"):   # the pass dies between its pull and its read
                        self.pull_events(self.saves(("Sam", {row["id"]: first}), ("Sam", {row["id"]: last})))
                    self.state, self.now = c.load(), self.now + 60
                    with patch.object(c, "git", side_effect=self.later(5)):
                        self.read()
                    self.assertEqual(self.held(i), kind)

        def later(self, seconds):
            """git, with every commit SECONDS younger than it is and than the one read before it."""
            real, seen = c.git, []
            def run(repo, *args, **kw):
                out = real(repo, *args, **kw)
                if args[0] != "show" or "--format=%ct" not in args:
                    return out
                if args[-1] not in seen:
                    seen.append(args[-1])
                return str(int(out) + seconds * (seen.index(args[-1]) + 1))
            return run

        def test_a_go_after_an_ended_kill_counts_before_the_rows(self):
            for taken in (dict(word="kill", at=self.now - rows.KILL - 86400, sha=None), "junk"):
                with self.subTest(taken=taken):
                    self.setUp()
                    i, row = self.ledger()
                    self.state["words"][i["key"]] = taken
                    self.answer(row["id"], "")
                    sha = self.answer(row["id"], "A", "Web edit")
                    self.read()
                    self.assertEqual((self.state["words"][i["key"]]["word"], self.state["words"][i["key"]]["sha"]), ("go", sha))

        def test_a_way_that_stands_survives_a_broken_title(self):
            i, row = self.idea_page()
            self.answer(row["id"], "B", "Web edit")
            self.read()
            self.next_page()
            text = self.blob()
            asked = next(it for it in self.keel.parse(text)[1] if it["answer"].strip() == "B")
            twice = text.replace(asked["title"], "my words · " + i["key"]).replace("## Other items", "- **D90 — again: one · x:y**\n\n- **D90 — again: two · x:z**\n\n## Other items", 1)
            self.assertRaises(self.keel.Stop, self.keel.parse, twice)
            c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), twice, "a hand edit")
            self.read()
            self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["grant"]["choice"]), ("go", "way:design"))

        def test_the_switch_keeps_silence_apart_from_a_hold(self):
            for at in (self.now, self.now - 1234.56789, 5.0):
                with self.subTest(at=at):
                    self.setUp()
                    i, row = self.ledger()
                    self.state["words"][i["key"]] = dict(word="hold", at=at, why="unanswered for seven days")
                    c.constrain([i], self.state, self.now)
                    self.assertEqual((self.held(i), self.idea_row(i)["stop"]["at"]), ("hold" if at == 5.0 else "unanswered", at))

        def test_a_session_stop_says_where_it_went(self):
            i, row = self.idea_page()
            c.save(self.state)
            edited = dict(copy.deepcopy(i), key="note-123456abcdef")
            def build(repo, scope, course_state=None, keep=None, **kw):
                keep["raw"] = dict(items=[edited])
                return dict(self.doc, items=[{k: v for k, v in edited.items() if k != "identity"}])
            def narrow(key):
                with patch.object(b, "build", side_effect=build), patch("charterlib.unattended", return_value=False), \
                        patch("builtins.print") as said:
                    c.narrow(self.only_args(action="kill", key=key))
                self.state = c.load()
                return said.call_args[0][0]
            self.assertIn("recorded; the next Course pass shows it", narrow(edited["key"]))   # an edit no pass has read
            self.assertEqual((self.held(i), self.state["words"]), ("kill", {}))
            again = dict(edited, key="note-" + "2" * 12)
            c.constrain([again], self.state, self.now + 1)
            self.assertEqual(self.held(again), "kill", "and edited once more it stays")
            self.state["words"]["note-" + "3" * 12] = dict(word="hold", at=self.now, sha=None)
            c.save(self.state)
            self.assertIn(answers.KEPT, narrow("note-" + "3" * 12))
            kept = c.state_path().read_bytes()
            with patch.object(self.common, "weekly_host", return_value=("skip", "backlog: another-host", [])):
                self.assertRaisesRegex(c.Refused, "another-host", narrow, again["key"])
            self.assertEqual(c.state_path().read_bytes(), kept)

        def test_a_stop_on_an_old_release_finds_an_edited_note(self):
            i, _ = self.idea_page()
            self.idea_stop(i, self.now - 1000)
            c.choose(self.doc, self.state, self.now)
            old = self.state["numbers"][i["key"]]["id"]
            title = "release: Idea · " + i["key"]
            rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=self.now))
            i["key"] = "note-123456abcdef"
            c.constrain([i], self.state, self.now)
            self.state["numbers"].clear()
            self.assertEqual(answers.take(self.state, old, title, "not now", [("A", "release"), ("B", "hold")], self.now + 1, "e",
                                          False, False), answers.UNPICKED)
            self.assertEqual(self.held(i), "ambiguous")

        def test_a_question_on_the_page_is_charged_once(self):
            i, _ = self.idea_page()
            self.doc["limits"]["decisions-week"] = "0"   # no room: only what was asked stays
            for asked in (self.now - 60, self.now - 5 * c.DAY):   # the page went live later; the switch carried it over
                state = copy.deepcopy(self.state)
                state["asked"][i["key"]] = asked
                rows.transition(state, i["identity"], dict(event="published", at=self.now, offer=self.idea_row(i)["offer"]))
                late = asked + rows.UNANSWERED + 20
                c.constrain([i], state, late)
                self.assertEqual([x["key"] for x, _ in c.choose(self.doc, state, late)], [i["key"]])
                self.assertEqual(state["asked"][i["key"]], asked)

        def test_a_save_of_an_unread_page_version_still_stops(self):
            i, row = self.idea_page()
            for said, kind in (("A", False), ("B", False), ("way:design", False), ("not now", "ambiguous"), ("D", "kill")):
                self.assertEqual(row["options"], ["go", "way:design", "hold", "kill"])
                save = self.saves(("Sam", {row["id"]: said}))[0]
                save["data"]["sha"] = "f" * 40
                with self.assertRaises(c.Refused):
                    c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), save)
                self.assertEqual(self.held(i), kind)

        def test_a_save_of_an_unread_page_version_stops_before_the_rows_too(self):
            for said, kind in (("hold", "hold"), ("not now", "ambiguous")):
                self.setUp()
                i, row = self.ledger()
                save = self.saves(("Sam", {row["id"]: said}))[0]
                save["data"]["sha"] = "f" * 40
                with self.assertRaises(c.Refused):
                    c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), save)
                self.assertEqual(c.load()["words"][i["key"]]["word"], kind)

        def ledger(self):
            """The state as S4 left it: words, no rows, and the real commit of an owner's Go."""
            i, row = self.idea_page()
            sha = self.answer(row["id"], "A", "Web edit")
            self.state["cursor"] = sha
            del self.state["ideas"], self.state["numbers"][i["key"]]["idea"]
            self.state["version"] = 1
            self.state["words"][i["key"]] = dict(word="go", at=self.now, sha=sha, proposal=c.ideas.signature(i))
            return i, row

        def test_the_switch_carries_a_go_the_branch_still_shows_and_asks_for_any_other(self):
            i, row = self.ledger()
            state = self.state
            asked = state["asked"].setdefault(i["key"], self.now - 5)
            c.constrain([i], self.state, self.now)
            self.assertEqual((self.idea_row(i)["state"], self.idea_row(i)["grant"]["at"]), ("go", self.now))
            selected = c.choose(self.doc, self.state, self.now)
            text = c.render(self.doc, self.state, selected, self.blob(), self.keel)
            box = self.keel.parse(text)[1][0]
            self.assertEqual((box["id"], box["answer"].strip()), (self.idea_row(i)["offer"], "A"))
            self.assertNotEqual(box["id"], row["id"])
            self.assertEqual(self.state["asked"][i["key"]], asked, "the switch spends no second ask")
            self.assertNotIn(i["key"], self.state["words"])
            for name in ("agent", "word", "proposal", "sha", "lease"):
                with self.subTest(name):
                    self.setUp()
                    i, row = self.ledger()
                    taken = self.state["words"][i["key"]]
                    if name == "agent":
                        self.git("update-ref", "refs/heads/" + self.branch, self.git("rev-parse", taken["sha"] + "^"))
                        taken["sha"] = self.answer(row["id"], "A", "Edit\n\nCo-Authored-By: Codex")
                    elif name == "lease":
                        del self.state["numbers"][i["key"]]
                    else:
                        taken[name] = {"word": "way:design", "proposal": "0" * 64, "sha": "f" * 40}[name]
                    c.constrain([i], self.state, self.now)
                    self.assertEqual(self.idea_row(i)["state"], "waiting")
                    self.assertNotIn(i["key"], self.state["words"])

        def test_a_question_from_before_the_rows_is_answered_while_its_page_is_live(self):
            """The rows are made and no page follows: its push was refused, so the page still asks the old number."""
            for name, said, body, state in (("go", "go", "Web edit", "go"), ("a way", "way:design", "Web edit", "go"),
                                            ("an agent's", "go", "Edit\n\nCo-Authored-By: Codex", "waiting"),
                                            ("another proposal", "go", "Web edit", "waiting"),
                                            ("a release", "release", "Web edit", "waiting"),
                                            ("a release under a later hold", "release", "Web edit", "held")):
                with self.subTest(name):
                    self.setUp()
                    i, row = self.ledger()
                    ident, self.state["words"] = row["id"], {}
                    if "release" in name:
                        self.state["words"][i["key"]] = dict(word="hold", at=self.now - 9, sha=None)
                        self.state["numbers"][i["key"]] = dict(id=ident, action="release", seen=self.now)
                        text = c.render(self.doc, self.state, [(self.doc["items"][0], "release")], keel=self.keel)
                        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "asks a release")
                    elif name == "another proposal":
                        i["proposal"]["size"] = "xs"
                    c.constrain([i], self.state, self.now)
                    if name.endswith("hold"):
                        rows.transition(self.state, i["identity"], dict(event="stop", kind="hold", id="later", at=self.now + 1))
                    before = self.idea_row(i)["offer"]
                    self.answer(ident, said, body)
                    self.now = c.time.time() + 60
                    self.read()
                    now = self.idea_row(i)
                    self.assertEqual(now["state"], state, self.state["cards"])
                    self.assertEqual(now.get("grant", {}).get("choice"), {"go": "go", "a way": "way:design"}.get(name))
                    if state == "go":
                        self.assertEqual((now["offer"], self.state["cards"]), (before, []))

        def test_a_session_word_makes_no_rows(self):
            i, row = self.ledger()
            self.git("push", "-q", "origin", "refs/heads/" + self.branch)
            self.state["origin_tip"] = self.state["cursor"]
            c.save(self.state)
            other, seen = "note-123456abcdef", []
            def build(repo, scope, course_state=None, **kw):
                seen.append(course_state)
                return dict(self.doc, items=[dict(i, key=other)])
            with patch.object(b, "build", side_effect=build), patch("charterlib.unattended", return_value=False), patch("builtins.print"):
                c.narrow(self.only_args(action="hold", key=other))
                self.assertRaisesRegex(c.Refused, "absent or fenced", c.narrow, self.only_args(action="hold", key="note-" + "9" * 12))
            state = c.load()
            self.assertEqual((seen, state["version"], state["words"][other]["word"]), ([None, None], 1, "hold"))
            self.assertEqual(state["numbers"], self.state["numbers"], "the live page's questions stand")
            two = dict(copy.deepcopy(i), key=other, identity=c.ideas.identity("pool/two.md"))
            c.constrain([i, two], state, self.now + 1)
            self.assertEqual((self.held(two, state), self.held(i, state)), ("hold", False))

        def test_a_standing_go_leaves_a_fenced_page_as_it_was(self):
            i, row = self.idea_page()
            self.common.registry["repos"]["sealed-repo"] = {}
            first, tip = self.state, self.state["cursor"]
            for scope, said in (("design", "way:design"), ("go", "go"), ("go", "A")):
                with self.subTest(scope=scope, said=said):
                    self.state = copy.deepcopy(first)
                    self.git("update-ref", "refs/heads/" + self.branch, tip)
                    self.common.registry["scopes"] = {scope: dict(repos=["sealed-repo"], confidential=True)}
                    fence = b.Fence(self.common)
                    doc = b.public(copy.deepcopy(self.doc), fence)
                    self.answer(row["id"], said, "Web edit")
                    self.read()
                    pages = [self.blob()]
                    for _ in range(4):
                        selected = c.choose(doc, self.state, self.now)
                        pages.append(c.scrub_page(c.render(doc, self.state, selected, pages[-1], self.keel), fence, self.keel, doc, self.state))
                    self.assertEqual(len(set(pages[1:])), 1)
                    self.assertNotIn("no word picked", pages[-1])
                    self.assertEqual(self.keel.parse(pages[-1])[1][0]["answer"].strip(), "B" if said == "way:design" else "A")

        def test_a_yes_in_a_broken_doc_waits_for_its_fix(self):
            for title in ("live", "reworded", "no lease"):
                for said, kind in (("A", False), ("go", False), ("not now", "ambiguous"), ("C", "ambiguous" if title == "no lease" else "hold"),
                                   ("B", "ambiguous" if title == "no lease" else False)):
                    with self.subTest(title=title, said=said):
                        self.setUp()
                        i, row = self.idea_page()
                        if title == "no lease":
                            del self.state["numbers"][i["key"]]
                        self.answer(row["id"], said, **({"title": "my own words · " + i["key"]} if title == "reworded" else {}))
                        self.broken(said, row["id"])
                        c.salvage(self.keel, self.repo, "refs/heads/" + self.branch, self.state, {}, self.now)
                        self.assertEqual(self.held(i), kind)

        def test_a_save_of_a_broken_page_version_still_stops(self):
            i, row = self.idea_page()
            self.broken("", row["id"])
            save = self.saves(("Sam", {row["id"]: "not now"}))[0]
            with self.assertRaises(self.keel.Stop):
                c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(), save)
            self.assertEqual(self.held(i, c.load()), "ambiguous")

        def test_the_switch_takes_stops_first_and_loses_none(self):
            i, row = self.ledger()
            gone = "note-" + "9" * 12
            self.state["words"] = {i["key"]: dict(word="hold", at=77), gone: dict(word="kill", at=self.now - 9), "demo:x": dict(word="hold", at=5)}
            c.constrain([i], self.state, self.now, whole=False)
            self.assertEqual(self.state["version"], 1, "a partial read makes no rows")
            c.constrain([i], self.state, self.now)
            self.assertEqual((self.held(i), self.idea_row(i)["stop"]["at"]), ("hold", 77))
            self.assertEqual(self.state["cards"][-1], {"id": gone, "why": answers.LOST})
            self.assertEqual(set(self.state["words"]), {gone, "demo:x"})
            back = dict(copy.deepcopy(i), key=gone, identity=c.ideas.identity("pool/back.md"))
            c.constrain([i, back], self.state, self.now + 1)
            self.assertEqual((self.held(back), set(self.state["words"])), ("kill", {"demo:x"}))

        def test_answers_wait_in_the_ledger_until_the_rows_exist(self):
            i, row = self.ledger()
            tip, state = self.state["cursor"], self.state
            for said, body, word in (("not now", "Edit\n\nCo-Authored-By: Codex", "ambiguous"), ("B", "Web edit", "way:design"),
                                     ("B", "Edit\n\nCo-Authored-By: Codex", "go")):
                self.state = copy.deepcopy(state)
                self.git("update-ref", "refs/heads/" + self.branch, tip)
                self.answer(row["id"], said, body)
                self.read()
                self.assertEqual(self.state["words"][i["key"]]["word"], word)
                c.constrain([i], self.state, self.now + 2)
                self.assertEqual(self.idea_row(i)["state"], {"ambiguous": "held", "way:design": "go", "go": "go"}[word])

        def test_a_stop_the_ledger_replaced_is_no_new_stop_after_the_release(self):
            for said, stands in ((("not now", "hold"), "hold"), (("hold", "not now", "hold"), "hold"), (("not now", "kill"), "kill")):
                with self.subTest(said=said):
                    self.setUp()
                    i, row = self.idea_page()
                    self.before_the_rows(i)
                    saves = self.saves(*[("Sam", {row["id"]: s}) for s in said])
                    self.pull_events(saves)
                    c.constrain([i], self.state, self.now)
                    self.assertEqual(self.held(i), stands, "the last one stands")
                    freed = c.time.time() + (rows.KILL if stands == "kill" else 0)
                    rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=freed))
                    self.next_page()
                    self.pull_events(saves + [dict(s, seq=n + 10) for n, s in enumerate(saves)])
                    self.assertEqual(self.idea_row(i)["state"], "waiting", "an open tab's resend")

        def test_a_stop_released_before_the_rows_is_known_after_them(self):
            for again in (False, True):
                with self.subTest(again=again):
                    self.setUp()
                    i, _ = self.idea_page()
                    self.idea_stop(i, self.now - 1000)
                    self.next_page()
                    ident = self.state["numbers"][i["key"]]["id"]
                    self.before_the_rows(i)
                    self.state["numbers"][i["key"]].pop("stop")
                    self.state["words"][i["key"]] = dict(word="hold", at=self.now - 1000, sha=None)
                    for said in ("not now", "release", "not now")[:3 if again else 2]:
                        self.answer(ident, said, "Web edit")
                    self.read()
                    i.update(group="word", blocked=False)
                    c.constrain([i], self.state, self.now + 1)
                    self.assertFalse(self.state.get("lifted"))
                    if again:
                        self.assertEqual(self.held(i), "ambiguous", "said again after the release, it stops")
                        continue
                    self.assertEqual(self.idea_row(i)["state"], "waiting")
                    self.next_page()
                    answers.take(self.state, ident, "release: Idea · " + i["key"], "not now", [("A", "release"), ("B", "hold")],
                                 self.now + 2, "e", True, True)
                    self.assertEqual(self.idea_row(i)["state"], "waiting", "an open tab's resend")

        def test_the_ideas_source_keeps_its_own_reason_beside_the_rows(self):
            i, _ = self.idea_page()
            self.before_the_rows(i)
            self.state["words"][i["key"]] = dict(word="hold", at=self.now, sha=None)
            c.save(self.state)
            import backlog_sources
            with patch.object(backlog_sources, "peer_read", return_value=None):
                said = b.build(None, None)["sources"]["ideas"]
            self.assertTrue(said.startswith("unread or sparks absent (or another host); none read"), said)

        def test_a_kill_keeps_its_cooldown_until_the_rows_exist(self):
            i, row = self.ledger()
            tip, state = self.state["cursor"], self.state
            killed = dict(word="kill", at=self.now - c.DAY, sha=None)
            for road in ("page", "branch", "session"):
                with self.subTest(road=road):
                    self.state = copy.deepcopy(state)
                    self.state["words"][i["key"]] = dict(killed)
                    self.git("update-ref", "refs/heads/" + self.branch, tip)
                    if road == "page":
                        c.prepare_save(self.keel, self.repo, self.branch, self.state, self.blob(),
                                       self.saves(("Sam", {row["id"]: "not now"}))[0])
                    elif road == "branch":
                        self.answer(row["id"], "not now")
                        self.read()
                    else:
                        answers.session_stop(self.state, i["key"], "hold", self.now)
                    c.constrain([i], self.state, self.now + 1)
                    self.assertEqual(self.idea_row(i)["stop"]["killed"], killed["at"])
                    self.assertEqual(self.held(i), "hold" if road == "session" else "ambiguous", "and the later stop stands")
                    c.constrain([i], self.state, killed["at"] + rows.KILL + 1)
                    self.assertEqual(self.idea_row(i)["state"], "held", "no question by itself after the cooldown")

        def test_twin_ideas_refuse_no_stop_on_another_item(self):
            self.pushed_idea()
            seen = []
            def build(*a, **kw):
                seen.append(kw.get("preview"))
                return dict(self.doc, items=[])
            args = self.only_args(action="hold", key="demo:docs/route.md#S77")
            with patch.object(b, "build", side_effect=build), patch("charterlib.unattended", return_value=False), \
                    self.assertRaisesRegex(c.Refused, "absent or fenced"):
                c.narrow(args)
            self.assertEqual(seen, [True])

        def test_an_ambiguous_identity_blocks_the_pass_after_its_stops_are_kept(self):
            i, row = self.pushed_idea()
            twin = dict(copy.deepcopy(i), key="note-123456abcdef")
            self.assertEqual(c.constrain([i, twin], copy.deepcopy(self.state), self.now, preview=True),
                             "two ideas share one location; none is read")
            self.answer(row["id"], "not now")
            self.git("push", "-q", "origin", "refs/heads/" + self.branch)
            def build(*a, course_state=None, **kw):
                c.constrain([i, twin], course_state, self.now)
            with patch.object(b, "build", side_effect=build), patch.object(self.keel, "sheep_pull"), \
                    patch.object(self.keel, "sheep") as deploy, self.assertRaisesRegex(c.Refused, "share one location"):
                self.publish(self.only_args(only=None, bar="b"))
            deploy.assert_not_called()
            self.assertEqual(self.held(i, c.load()), "ambiguous")

        def test_the_seven_days_run_from_the_live_page(self):
            i, _ = self.pushed_idea()
            self.assertIsNone(self.idea_row(i)["published"])
            with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), patch.object(self.keel, "sheep_pull"), \
                    patch.object(self.keel, "sheep", side_effect=self.deployed), patch("builtins.print"):
                self.publish(self.only_args(i["key"]))
            self.state = c.load()
            at = self.idea_row(i)["published"]
            c.constrain([i], self.state, at + rows.UNANSWERED - 1)
            self.assertEqual(self.idea_row(i)["state"], "waiting")
            c.constrain([i], self.state, at + rows.UNANSWERED)
            self.assertEqual((self.held(i), i["blocked_why"]), ("unanswered", "held: unanswered for seven days"))

        def torn_hold(self, ident):
            """A hold that no parsed version of the doc shows: salvage() alone reads it."""
            text = self.keel.merge(self.blob(), {"items": {ident: "hold"}, "comments": [], "feedback": ""})[0]
            self.torn(self.git("rev-parse", "refs/heads/" + self.branch), text)

        def freed_at(self, i, ago):
            """The owner's release AGO seconds back, and a Go since, on the page as it stands."""
            rows.transition(self.state, i["identity"], dict(event="release", by="course", id="freed", at=self.now - ago))
            rows.transition(self.state, i["identity"], dict(event="choose", by="course", id="gone", at=self.now - ago + 1, choice="go",
                                                            offer=self.idea_row(i)["offer"]))

        def test_a_stop_committed_after_the_release_stands_whatever_its_clock_said(self):
            """issue [idea-late-hold]: the branch's order beats a clock an hour behind, also over a pass that ended on such a commit."""
            for said, kind, why in (("hold", "hold", None), ("not now", "ambiguous", answers.UNPICKED), ("kill", "kill", None),
                                    ("B", "ambiguous", answers.CHANGED), ("broken", "hold", None)):
                for between in (False, True):
                    with self.subTest(said=said, between=between):
                        self.setUp()
                        i, _ = self.asked_release()
                        self.freed_at(i, 0)
                        self.next_page()
                        ident = self.idea_row(i)["offer"]
                        with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - 3600)):
                            if between:
                                c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), self.blob() + "\nA note.\n", "Web edit")
                                self.read()
                                self.assertEqual(self.idea_row(i)["state"], "go")
                            if said == "broken":
                                self.torn_hold(ident)
                            else:
                                self.answer(ident, said, "Web edit\n\nSaved-By: Sam")
                        self.read()
                        self.assertEqual((self.held(i), "grant" in self.idea_row(i)), (kind, False))
                        if why:
                            self.assertEqual(self.state["cards"][-1], {"id": ident, "why": why})

        def test_a_commits_place_never_makes_an_owners_release_newer(self):
            """A hold typed in a session after the release was written, under a branch whose last commit is later than both."""
            i, ident = self.asked_release()
            self.idea_stop(i, self.now - 600)
            self.state["numbers"][i["key"]]["stop"] = self.idea_row(i)["stop"]["event"]
            self.typed_ago(ident, "A", 1200, "Course: Save\n\nSaved-By: Sam")
            self.read()
            self.assertEqual((self.held(i), self.state["cards"][-1]["why"]), ("hold", answers.LATER))

        def diverged(self, said, ago, broken=False):
            """The release question's page a day old, released an hour ago; SAID was typed AGO on a copy of the branch read only now."""
            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - 86400)):
                self.setUp()   # its first commits are as old as the page
                i, ident = self.asked_release(90000)
            self.freed_at(i, 3600)
            self.state["cards"] = []
            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - ago)):
                self.torn_hold(ident) if broken else self.answer(ident, said, "Web edit")
            self.read()
            return i, ident

        def test_a_stop_from_surely_before_the_release_is_only_seen(self):
            for said, broken in (("hold", False), ("B", False), ("not now", False), ("hold", True)):
                with self.subTest(said=said, broken=broken):
                    i, ident = self.diverged(said, 3600 + c.CLOCKS + 60, broken)
                    self.assertEqual(self.idea_row(i)["state"], "go")
                    self.assertIn(answers.said(ident, said), self.idea_row(i)["seen"])
                    self.assertEqual([k for k in self.state["cards"] if k["id"] == ident], [])
                    c.save(self.state)
                    self.state = c.load()
                    if broken:
                        continue   # no Save folds into a doc that does not parse
                    tab, new = self.saves(("Sam", {ident: said}), ("Sam", {ident: "stop this one"}))
                    self.pull_events([tab])   # the page it was typed on, still open
                    self.assertEqual(self.idea_row(i)["state"], "go")
                    self.pull_events([new])
                    self.assertEqual(self.held(i), "ambiguous", "new words on the old number still stop")

        def test_a_stop_within_the_clocks_of_the_release_or_a_kill_stands(self):
            for said, ago, kind in (("hold", 3600 + c.CLOCKS - 60, "hold"), ("not now", 3500, "ambiguous"), ("kill", 80000, "kill")):
                with self.subTest(said=said):
                    i, ident = self.diverged(said, ago)
                    self.assertEqual((self.held(i), len([k for k in self.state["cards"] if k["id"] == ident])), (kind, said == "not now"))

        def test_words_read_late_hide_no_same_words_said_after_a_refused_yes(self):
            i, ident = self.asked_release(90000)
            self.freed_at(i, 3600)
            title, n = "release: Idea · " + i["key"], [i["identity"]]
            answers.refused_yes(self.state, ident, self.now - 60)
            for _ in range(2):
                self.assertIsNone(answers.take(self.state, ident, title, "not now", [], self.now - 7200, "e1", False, False))
                self.assertIsNone(answers.take(self.state, None, title, "not now", [], self.now - 7200, "e2", False, False))
            self.assertEqual(self.idea_row(i)["state"], "go")
            self.assertEqual(answers.typed(self.state, ident, n, "not now", "ambiguous", self.now), "new")
            self.assertEqual(self.held(i), "ambiguous")

        def test_a_hold_given_between_a_page_releases_press_and_its_pull_stands(self):
            """The release's commit bears the time of its pull, so it says nothing of a hold given before that."""
            for said, kind in (("hold", "hold"), ("not now", "ambiguous")):
                with self.subTest(said=said), patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - 86400)):
                    self.setUp()
                    i, ident = self.asked_release(90000)
                    base = self.git("rev-parse", "refs/heads/" + self.branch)
                    self.typed_ago(ident, said, 1800, "Web edit")
                    late = self.git("rev-parse", "refs/heads/" + self.branch)
                    self.git("update-ref", "refs/heads/" + self.branch, base)
                    self.typed_ago(ident, "A", 0, "Save\n\nTaken-By: keel sheep pull --plumb\nSaved-By: Sam")
                    self.read()
                    self.assertEqual((self.idea_row(i)["state"], rows.RELEASES & set(self.idea_row(i))), ("waiting", set()))
                    self.git("update-ref", "refs/heads/" + self.branch, late)   # origin's, adopted over the Save's lost push
                    self.state["cursor"] = base
                    self.read()
                    self.assertEqual(self.held(i), kind)
            self.setUp()
            i, ident = self.asked_release()
            self.pull_events(self.saves(("Sam", {ident: "A"})))   # the real drain's own commit
            self.assertEqual(self.idea_row(i)["state"], "waiting")
            self.assertTrue(answers.stop(self.state, [i["identity"]], "hold", self.now - 1200, "board:1"))
            self.assertEqual(self.held(i), "hold")

        def test_a_stop_given_now_stands_over_a_release_read_under_a_fast_clock(self):
            for road in ("session", "commit", "save"):
                with self.subTest(road=road):
                    self.setUp()
                    i, _ = self.asked_release()
                    self.freed_at(i, -3600)
                    self.next_page()   # saves the state
                    self.state = c.load()
                    self.assertNotIn("released", self.idea_row(i), "a release far ahead supplies no clock")
                    ident = self.idea_row(i)["offer"]
                    if road == "session":
                        self.assertEqual(answers.session_stop(self.state, i["key"], "hold", c.time.time()), "row")
                    elif road == "commit":
                        self.answer(ident, "hold", "Web edit")
                        self.read()
                    else:
                        self.pull_events(self.saves(("Sam", {ident: "hold"})))
                    self.assertEqual(self.held(i), "hold")

        def test_a_hold_committed_after_a_release_in_one_pass_stands_whatever_its_clock_said(self):
            with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (self.now - 86400)):
                self.setUp()
                i, ident = self.asked_release(90000)
            self.typed_ago(ident, "A", 60, "Web edit")
            self.typed_ago(ident, "hold", 3600, "Web edit")
            self.read()
            self.assertEqual(self.held(i), "hold")

        def test_a_kill_that_ran_out_covers_its_own_resend_and_no_hold_laid_meanwhile(self):
            i, row = self.idea_page()
            killed = self.now - rows.KILL
            self.idea_stop(i, killed, "kill")
            c.constrain([i], self.state, self.now)
            c.save(self.state)
            self.state = c.load()
            self.assertEqual({k: self.idea_row(i).get(k) for k in rows.RELEASES}, {"released": None, "kill_released": self.now})
            for word, at, wanted in (("kill", killed, "waiting"), ("hold", killed + rows.DAY, "held")):
                answers.take(self.state, row["id"], "go: Idea · " + i["key"], word, [], at, "e", False, False)
                self.assertEqual(self.idea_row(i)["state"], wanted)

    for name in BORROWED:
        setattr(Answers, name, course.__dict__[name])
    return Answers

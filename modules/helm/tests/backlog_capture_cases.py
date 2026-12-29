"""S13's closed eligibility seam: trusted keyed source fixtures, no admission or queue calls."""
import json
import unittest
from unittest.mock import patch


def cases(base):
    import backlog_idea_brief as ib
    import backlog_ideas as ideas
    import idea_capture
    import test_backlog as fixtures

    class CaptureEligibility(unittest.TestCase):
        setUpClass = classmethod(base.setUpClass.__func__)
        tearDownClass = classmethod(base.tearDownClass.__func__)
        setUp, idea = base.setUp, base.idea

        def fixture(self, mode="spoken", road="memo", **fields):
            stamp = dict(when="now", strength="clause", mode=mode, road=road)
            i, act = self.idea(start=stamp, **fields)
            act["capture"] = dict(verified=True)
            return i, act

        def judge(self, i, act):
            with patch.object(fixtures.b, "peer_read", return_value=[act]), \
                    patch.object(ib.st, "run_tool", side_effect=AssertionError("admission ran")):
                result = ib.eligibility(i, self.c)
            self.assertNotIn("canary", json.dumps(result))
            return result

        def typed(self, proof, mode="typed", **capture):
            i, act = self.fixture(mode, "editor")
            act["capture"] = dict(dict(clean=True, drop_file="drop.txt", file_sha256="a" * 64, drop_path_sha256="b" * 64), **capture)
            with patch.object(idea_capture, "find_proof", return_value=proof) as read:
                got = self.judge(i, act)
            self.assertEqual(read.call_args.kwargs, dict(drop_file="drop.txt", file_sha256="a" * 64))
            return got

        def test_an_attended_editor_act_is_eligible_and_each_lack_of_it_asks(self):
            proof = dict(road=idea_capture.EDITOR_ROAD, source="editor", token_verified=False, drop_path_sha256="b" * 64,
                         held=[], state="queued")
            got = self.typed(proof)
            self.assertTrue(got["eligible"], got)
            self.assertFalse(got["spoken_wait"])
            for bad in (None, dict(proof, road="editor"), dict(proof, source="unattended"), dict(proof, source="board"),
                        dict(proof, held=["send"], state="yours"), dict(proof, state="kept"), dict(proof, held=None),
                        dict(proof, drop_path_sha256="c" * 64), dict(proof, road="board (signed)", token_verified=True)):
                self.assertFalse(self.typed(bad)["eligible"], bad)
            self.assertIn("owner step", self.typed(dict(proof, held=["send"], state="yours"))["why"])
            self.assertIn("no attended proof", self.typed(None)["why"])
            unclean = self.typed(proof, clean=False, why="capture word is not one plain parsed clause")
            self.assertEqual((unclean["eligible"], unclean["why"]), (False, "capture word is not one plain parsed clause"))
            self.assertFalse(self.typed(proof, mode="spoken")["eligible"])
            i, act = self.fixture("typed", "editor")   # the label, and a `verified` the note's reader never gives an editor act
            with patch.object(idea_capture, "find_proof", return_value=None):
                self.assertFalse(self.judge(i, act)["eligible"])

        def test_verified_spoken_fixture_and_research(self):
            i, act = self.fixture()
            got = self.judge(i, act)
            self.assertTrue(got["eligible"], got)
            self.assertTrue(got["spoken_wait"])
            i, act = self.fixture("spoken", "board")
            self.assertTrue(self.judge(i, act)["spoken_wait"])
            self.assertFalse(self.judge(i, act)["eligible"])
            i, act = self.fixture(kind="question", size=None)
            self.assertTrue(self.judge(i, act)["eligible"])

        def test_each_predicate_fails_alone(self):
            for field, value in (("road", "room"), ("road", "unattended"), ("road", "cli"),
                                 ("strength", "trailing"), ("when", "unparsed")):
                i, act = self.fixture()
                i["start"][field] = act["start"][field] = value
                self.assertFalse(self.judge(i, act)["eligible"])
            for fields in (dict(held=["send"]), dict(size="l"), dict(size=None), dict(kind="design", size=None), dict(home=None)):
                i, act = self.fixture(**fields)
                self.assertFalse(self.judge(i, act)["eligible"])
            for text in ("word " * 6000, "Add export. Cast off now.", "Add export.\n## Your notes\nMore work."):
                i, act = self.idea(text, start=dict(when="now", strength="clause", mode="spoken", road="memo"))
                act["capture"] = dict(verified=True)
                self.assertFalse(self.judge(i, act)["eligible"])
            i, act = self.fixture()
            for changed in (dict(text="edited"), dict(capture={}), dict(start={}), dict(rel="another/note.md")):
                self.assertFalse(self.judge(i, dict(act, **changed))["eligible"])
            i["lines"] = 1000
            self.assertFalse(self.judge(i, act)["eligible"])

        def test_parent_proof_is_judged_but_never_becomes_owner_evidence(self):
            i, act = self.fixture("typed", "board")
            act["capture"] = dict(drop_file="drop.txt", file_sha256="a" * 64, drop_path_sha256="b" * 64)
            for proof in (None, dict(token_verified=True, source="board", drop_path_sha256="b" * 64),
                          dict(token_verified=False, source="room", drop_path_sha256="b" * 64)):
                with patch.object(idea_capture, "find_proof", return_value=proof) as read:
                    got = self.judge(i, act)
                self.assertFalse(got["eligible"])
                self.assertEqual(read.call_args.kwargs, dict(drop_file="drop.txt", file_sha256="a" * 64))

        def test_an_editor_idea_with_no_proof_here_says_so_on_its_card(self):
            i, act = self.fixture("typed", "editor")
            i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
            act["capture"] = dict(clean=True, drop_file="drop.txt", file_sha256="a" * 64, drop_path_sha256="b" * 64)
            with patch.object(fixtures.b, "peer_read", return_value=[act]), \
                    patch.object(idea_capture, "find_proof", return_value=None):
                ideas.start_state(i, self.c)
            self.assertIn("no attended proof", "\n".join(ideas.lines(i)))

        def test_shortcut_reason_reaches_card_without_source_words(self):
            i, act = self.fixture()
            i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
            act["capture"] = dict(verified=False, why="memo has no independent library entry; Shortcut audio only asks")
            with patch.object(fixtures.b, "peer_read", return_value=[act]):
                ideas.start_state(i, self.c)
            self.assertIn("Shortcut", "\n".join(ideas.lines(i)))
            self.assertNotIn("canary", "\n".join(ideas.lines(i)))

        def test_only_a_plain_idea_costs_a_keyed_read_and_a_question_has_no_build_price(self):
            cap = self.c.CONFIG / "helm/backlog-auto-start-cap"
            cap.parent.mkdir(parents=True, exist_ok=True)
            cap.write_text("1")
            for fields, reads in ((dict(held=["send"]), 0), (dict(home=None), 0), (dict(size="l"), 0), (dict(kind="question", size=None), 1)):
                i, act = self.fixture(**fields)
                i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
                with patch.object(fixtures.b, "peer_read", return_value=[act]) as read:
                    ideas.start_state(i, self.c)
                self.assertEqual(read.call_count, reads, fields)
            self.assertIn("waiting for starter", i["word_why"])
            cap.write_text("0")
            with patch.object(fixtures.b, "peer_read", return_value=[act]):
                ideas.start_state(i, self.c)
            self.assertIn("cap $0", i["word_why"])

        def test_a_cap_that_holds_an_idea_says_so_and_costs_no_keyed_read(self):
            cap = self.c.CONFIG / "helm/backlog-auto-start-cap"
            cap.parent.mkdir(parents=True, exist_ok=True)
            for mode, road in (("spoken", "memo"), ("typed", "editor")):
                for value, says in (("1", "over auto-start cap"), ("0", "cap $0"), ("junk", "cap or hold unread")):
                    cap.write_text(value)
                    i, act = self.fixture(mode, road)
                    act["capture"] = dict(verified=False, why="its own capture reason")
                    i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
                    with patch.object(fixtures.b, "peer_read", return_value=[act]) as read:
                        ideas.start_state(i, self.c)
                    self.assertIn(says, i["word_why"])
                    self.assertEqual(read.call_count, 0, (road, value))

    return CaptureEligibility

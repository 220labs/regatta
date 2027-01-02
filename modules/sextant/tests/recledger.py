#!/usr/bin/env python3
"""recledgerlib's cases (meeting-recordings S5): every source's candidates, one entry per action. Synthetic words only."""
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import promiselib as pl  # noqa: E402
import reccutlib  # noqa: E402
import recledgerlib as lg  # noqa: E402  module under test
import recordingslib  # noqa: E402
import rectranscribelib  # noqa: E402

RID = "rec-" + "1" * 16
P1, P2 = "p-" + "a" * 16, "p-" + "b" * 16
OWNER = "Robin Hill"
PEOPLE = {"owner": [OWNER], "guests": ["Sam Lee", "Robert Ash"], "captions": [OWNER, "Sam Lee"]}


def cand(what, time=100.0, who=OWNER, due="", quote=None, speaker=None, strength="plain"):
    return {"strength": strength, "who": who, "what": what, "due": due, "time": time, "speaker": who if speaker is None else speaker,
            "quote": quote or f"I'll {what} {due}".strip(), "who_differs": False, "due_unheard": False}


def src(kind, *rows, part=P1, version="1", offset=0.0, length=3600.0):
    if kind in ("navigator", "notes"):
        part = ""
    if kind == "notes":
        offset = length = None
    return {"kind": kind, "part": part, "version": version, "offset": offset, "length": length, "candidates": list(rows)}


def fold(*rounds, people=PEOPLE, **settle):
    """The ledger after each of ROUNDS, a list of sources, was merged in turn."""
    doc = {"id": RID, "sources": {}, "apart": [], "actions": []}
    for sources in rounds:
        doc, _ = lg.merge(doc, sources, people)
    return lg.merge(doc, [], people, **settle)[0] if settle else doc


def said(doc, *fields):
    return [tuple(a[f] for f in fields) for a in doc["actions"]]


def keys(doc):
    return [a["key"] for a in doc["actions"]]


DECK = cand("send the deck to Sam", due="by Friday")


class Clock(unittest.TestCase):
    TALK = ["the budget for the spring launch is nearly signed", "we still need a venue with two large rooms",
            "I will send the floor plan before lunch", "please ask the printer about thicker paper"]

    def lines(self, shift, words=None):
        return [{"start": 300.0 * i + shift, "end": 300.0 * i + shift + 4, "name": "", "words": w}
                for i, w in enumerate(words or self.TALK)]

    def test_a_recording_started_four_minutes_late_is_put_on_one_clock(self):
        self.assertAlmostEqual(lg.clock_shift(self.lines(240), self.lines(0)), -240, delta=1)
        # the recorder cuts its lines elsewhere: all four in two long ones
        joined = [{"start": 0.0, "end": 304.0, "words": self.TALK[0] + " and " * 90 + self.TALK[1]}] + self.lines(0)[2:]
        self.assertAlmostEqual(lg.clock_shift(self.lines(240), joined), -240, delta=4)

    def test_too_little_in_common_gives_no_clock(self):
        for other in (self.lines(0, self.TALK[:2]), self.lines(0, ["nothing of that sort was said here"]), []):
            self.assertIsNone(lg.clock_shift(self.lines(240), other))
        self.assertIsNone(lg.clock_shift(self.lines(0), self.lines(0) + self.lines(5000)))      # played back: which one?
        # two recordings of it, one with its start guessed wrong, still give the time
        self.assertAlmostEqual(lg.clock_shift(self.lines(0), self.lines(240), self.lines(260)), 240, delta=1)
        here, there = self.lines(0, self.TALK[:3]), self.lines(900, self.TALK[1:3])     # three agree by chance, two elsewhere
        self.assertIsNone(lg.clock_shift(self.lines(0), here + there))
        chorus = self.lines(0, ["you know what I mean"] * 12)
        self.assertIsNone(lg.clock_shift(chorus, chorus))

    def test_an_untimed_line_needs_half_the_words(self):
        near = cand("send the deck to Robert", 102)
        self.assertEqual(len(fold([src("recording", DECK)], [src("captions", near)])["actions"]), 1)
        doc = fold([src("recording", cand("send the long deck to Sam"))],
                   [src("navigator", cand("send the short note to Sam", 102), offset=None)])
        self.assertEqual([len(a["seen"]) for a in doc["actions"]], [1, 1])
        self.assertEqual(doc["actions"][1]["waits"], keys(doc)[:1])
        notes = [src("notes", cand("send the long deck to Sam", None))]
        self.assertEqual(len(fold(notes, [src("recording", cand("send the short note to Sam"))])["actions"]), 2)
        doc = fold([src("recording", DECK, cand("send the deck", 2000)), *notes], [])
        doc = lg.merge(doc, [], PEOPLE, same=[tuple(keys(doc))])[0]
        self.assertEqual(len(lg.merge(doc, [src("captions", cand("mail the long invoice to Sam", 2001))], PEOPLE)[0]["actions"]), 2)

    def test_a_clock_learnt_later_moves_what_was_read(self):
        nav = src("navigator", DECK, offset=240.0)
        doc = fold([nav], [dict(nav, candidates=None, offset=0.0), src("recording", cand("send Sam the slides deck", 101))])
        self.assertEqual([len(a["seen"]) for a in doc["actions"]], [2])


class Names(unittest.TestCase):
    CAPTIONS = [{"start": 0.0, "end": 4.0, "name": "Sam Lee", "words": "Can you send the deck this week"},
                {"start": 4.0, "end": 9.0, "name": OWNER, "words": "I will send the deck by Friday"}]

    def test_a_line_that_holds_two_speakers_is_named_by_sentence(self):
        line = {"start_s": 0.0, "end_s": 9.0, "text": "Can you send the deck this week? I'll send the deck by Friday."}
        got = lg.name_lines([line], self.CAPTIONS)
        self.assertEqual([(b["name"], b["words"]) for b in got],
                         [("Sam Lee", "Can you send the deck this week?"), (OWNER, "I'll send the deck by Friday.")])
        self.assertEqual(pl.plain_promises(got, OWNER)[0]["speaker"], OWNER)

    def test_captions_that_lag_name_by_their_words_and_time_names_the_rest(self):
        late = [dict(c, start=c["start"] + 4, end=c["end"] + 4) for c in self.CAPTIONS]
        mine = {"start_s": 4.5, "end_s": 8.0, "text": "I will send the deck by Friday."}
        self.assertEqual(lg.name_lines([mine], late)[0]["name"], OWNER)
        both = [dict(c, words="I will send the deck by Friday") for c in self.CAPTIONS]
        self.assertEqual(lg.name_lines([dict(mine, start_s=5.0)], both)[0]["name"], OWNER)
        short = {"start_s": 5.0, "end_s": 6.0, "text": "Sure."}
        self.assertEqual(lg.name_lines([short], self.CAPTIONS)[0]["name"], OWNER)
        for caps in ([], [dict(c, start=0.0, end=9.0) for c in self.CAPTIONS]):     # nobody, or two at once
            self.assertEqual(lg.name_lines([short], caps)[0]["name"], "")

    def test_captions_that_lag_do_not_give_an_echoed_request_to_who_asked(self):
        ask = {"start": 4.0, "end": 8.0, "name": "Sam Lee", "words": "Can you send the deck by Friday"}
        caps = [ask, {"start": 8.0, "end": 12.0, "name": OWNER, "words": "I will send the deck by Friday"}]
        line = {"start_s": 4.0, "end_s": 8.0, "text": "I will send the deck by Friday."}
        self.assertEqual(lg.name_lines([line], caps)[0]["name"], OWNER)
        caps = [dict(ask, words="Can you send the deck this week"), {"start": 8.0, "end": 9.5, "name": OWNER, "words": "Sure"}]
        self.assertEqual(lg.name_lines([{"start_s": 4.2, "end_s": 5.0, "text": "Sure."}], caps)[0]["name"], OWNER)

    def test_a_short_answer_is_not_who_asked_with_the_same_word(self):
        for asked, answer, line in (("Okay can you send the deck by Friday", "OK", "Okay."),
                                    ("Are you sure you can send the deck", "Yeah I'll do it", "Sure."),
                                    ("I will need the deck can you send it", "I'll", "I will.")):
            caps = [{"start": 0.0, "end": 4.0, "name": "Sam Lee", "words": asked}, {"start": 4.0, "end": 5.5, "name": OWNER, "words": answer}]
            self.assertEqual(lg.name_lines([{"start_s": 4.2, "end_s": 5.0, "text": line}], caps)[0]["name"], OWNER, line)

    def named(self, caps, *lines):
        caps = [dict(zip(("start", "end", "name", "words"), c)) for c in caps]
        return [b["name"] for b in lg.name_lines([dict(zip(("start_s", "end_s", "text"), x)) for x in lines], caps)]

    def test_a_closing_quote_or_bracket_ends_a_sentence(self):
        for asked in ('Did Ann say "can you send the whole deck before the board meeting?"', "Can you send the whole deck (the long one?)"):
            caps = [{"start": 0.0, "end": 5.0, "name": "Sam Lee", "words": asked},
                    {"start": 5.0, "end": 7.0, "name": OWNER, "words": "I'll send the deck."}]
            got = lg.name_lines([{"start_s": 0.0, "end_s": 7.0, "text": asked + " I'll send the deck."}], caps)
            self.assertEqual([(b["name"], b["words"]) for b in got], [("Sam Lee", asked), (OWNER, "I'll send the deck.")])

    def test_who_says_the_promise_over_is_not_its_speaker(self):
        for asked, heard, line in (("So you'll send the deck by Friday", "I will send a deck by Friday", "I'll send the deck by Friday."),
                                   ("I'll be away so can you do it", "I will do it", "I'll do it.")):
            self.assertEqual(self.named(((0, 4, "Sam Lee", asked), (4, 8, OWNER, heard)), (4, 8, line)), [""], line)

    def test_a_short_answer_with_a_caption_of_its_own_is_no_piece_of_the_line_beside_it(self):
        for asked, answer, after in (("Can you call me back today?", "Sure.", "5 p.m. works best for me."),
                                     ("So you'll send the deck by Friday,", "yeah.", "Great, thank you.")):
            caps = ((0, 4, "Sam Lee", asked), (4.2, 5, OWNER, answer), (5.2, 8, "Sam Lee", after))
            self.assertEqual(self.named(caps, (0, 4, asked), (4.2, 5, answer), (5.2, 8, after))[1], OWNER, answer)

    def test_an_opening_word_is_its_speakers_though_the_next_line_opens_with_it_too(self):
        caps = ((3.9, 8, OWNER, "Okay I'll send the deck by Friday"), (8, 11, "Sam Lee", "Okay great thank you so much"))
        self.assertEqual(self.named(caps, (4, 8, "Okay. I'll send the deck by Friday.")), [OWNER, OWNER])

    def test_who_speaks_over_a_short_answer_comes_before_who_says_the_word_nearby(self):
        for caps, line, who in (
                (((0, 3.2, "Sam Lee", "can you send the deck by Friday"), (3.2, 4, OWNER, "OK"), (4.2, 5, "Sam Lee", "Okay thanks")),
                 (3.3, 3.9, "Okay."), OWNER),
                (((0, 1, "Sam Lee", "Okay"), (1, 4, "Sam Lee", "can you send the deck"), (4, 5.5, OWNER, "OK")), (4.2, 5, "Okay."), OWNER),
                # captions that lag, and a long answer: who asked is not taken for who said it
                (((4, 8, "Sam Lee", "Can you send the deck this week"), (8, 11, OWNER, "Absolutely not a problem at all")),
                 (4.2, 5, "Absolutely."), "")):
            blocks = [dict(zip(("start", "end", "name", "words"), c)) for c in caps]
            got = lg.name_lines([dict(zip(("start_s", "end_s", "text"), line))], blocks)
            self.assertEqual(got[0]["name"], who, caps)

    def test_a_promise_cut_in_pieces_keeps_one_name(self):
        for lines, echo, quote in ((("I'll send you the deck", "tomorrow."), "Tomorrow, great", "I'll send you the deck tomorrow."),
                                   (("I'll send you the deck", "Friday."), "Friday, great", "I'll send you the deck Friday."),
                                   (("I'll send the deck at 2 p.m. on Friday.",), "On Friday, great", "I'll send the deck at 2 p.m. on Friday."),
                                   (("I'll write to Dr. Brown.",), "Dr. Brown is fine", "I'll write to Dr. Brown.")):
            said_at = [{"start_s": 4.0 * i, "end_s": 4.0 * i + 4, "text": t} for i, t in enumerate(lines)]
            end = 4.0 * len(lines)
            caps = [{"start": 0.0, "end": end, "name": OWNER, "words": quote}, {"start": end, "end": end + 2, "name": "Sam Lee", "words": echo}]
            blocks = lg.name_lines(said_at, caps)
            self.assertEqual({b["name"] for b in blocks}, {OWNER}, quote)
            self.assertEqual(len(pl.check([cand("send the deck", 0, quote=quote)], blocks)[0]), 1)
        caps = [{"start": 0.0, "end": 4.0, "name": "Sam Lee", "words": "Can you send it"}, {"start": 4.0, "end": 5.0, "name": OWNER, "words": "No"},
                {"start": 5.0, "end": 9.0, "name": "Sam Lee", "words": "Will you ask Robert then"}]
        lines = [{"start_s": a, "end_s": b, "text": t} for a, b, t in ((0, 4, "Can you send it"), (4, 5, "No."), (5, 9, "Will you ask Robert then?"))]
        self.assertEqual([b["name"] for b in lg.name_lines(lines, caps)], ["Sam Lee", OWNER, "Sam Lee"])     # an answer is no piece

    def test_a_short_first_name_misspelled_is_not_a_guests(self):
        for owner, heard in (("Eric Hill", "Erik"), ("Mark Stone", "Marc"), ("Иван Петров", "Ивон")):
            people = {"owner": [owner], "guests": ["Sam Lee"], "captions": [owner, "Sam Lee"]}
            self.assertEqual([lg.person(n, people)[0] for n in (heard, "Sam")], ["unassigned", "guest"], heard)

    def test_who_a_name_is(self):
        for name, role in ((OWNER, "owner"), ("hill, robin", "owner"), ("Sam Lee", "guest"), ("sam.lee@" + "example.com", "guest"),
                           ("Robyn Hil", "unassigned"), ("Robin", "unassigned"), ("Bob", "guest"), ("", "unassigned"), ("I", "unassigned"),
                           *((n, "unassigned") for n in ("Sam Lee and Robin Hill", "Sam and Robin", "Robin and Sam", "Sam and I", "me and Sam",
                                                         "both of us", "Hill", "you", "he")), ("Sam and Bob", "guest")):
            self.assertEqual(lg.person(name, PEOPLE)[0], role, name)
        invited = dict(PEOPLE, guests=["sam.lee@" + "example.com"])
        self.assertEqual(lg.person("Sam Lee", invited), ("guest", "Sam Lee"))       # an address is no name to show
        self.assertEqual(lg.person("Ying He", dict(invited, captions=[OWNER, "Ying He"])), ("guest", "Ying He"))     # no pronoun
        nobody = dict(PEOPLE, captions=["R. H.", "Sam Lee"])        # the owner stands in no caption: any stranger may be them
        self.assertEqual(lg.person("R. H.", nobody), ("unassigned", "R. H."))
        self.assertEqual(lg.person("Sam Lee", nobody)[0], "guest")
        self.assertEqual(lg.person("R. H.", dict(nobody, guests=None))[0], "guest")     # no invite: close names alone

    def test_a_misspelled_owner_is_unassigned_and_a_nickname_stays_a_guests(self):
        doc = fold([src("recording", cand("send the deck", who="Robyn Hil"), cand("book a room", 900, who="Bob"))])
        self.assertEqual(said(doc, "whose", "who"), [("unassigned", "Robyn Hil"), ("guest", "Bob")])


class OneEntry(unittest.TestCase):
    def test_one_verb_with_two_recipients_or_two_days_stays_two(self):
        two = [cand("send the deck to Sam"), cand("send the deck to Robert", 102)]
        days = [cand("call Sam", 200, due="on Monday"), cand("call Sam", 202, due="on Tuesday")]
        for rows in (two, days):
            shifted = [dict(r, time=r["time"] + 2) for r in rows]
            doc = fold([src("recording", *rows), src("captions", *shifted)])
            self.assertEqual(said(doc, "waits", "disagree"), [([], []), ([], [])])
            self.assertEqual([len(a["seen"]) for a in doc["actions"]], [2, 2])
        doc = fold([src("recording", *two), src("notes", cand("send the deck", None))])    # a vaguer third parts nothing
        self.assertEqual(said(doc, "waits"), [([],), ([],)])

    def test_a_day_one_source_misheard_is_one_entry_with_the_disagreement(self):
        doc = fold([src("recording", DECK), src("captions", dict(DECK, due="by Monday", time=103))])
        self.assertEqual(said(doc, "due", "disagree"),
                         [("by Friday", [{"field": "due", "source": f"captions:{P1}", "said": "by Monday"}])])
        self.assertEqual(fold([src("recording", DECK), src("captions", dict(DECK, due="on Friday"))])["actions"][0]["disagree"], [])

    def test_a_day_or_a_name_only_another_source_gives_is_shown(self):
        none = cand(DECK["what"])
        for source, due in ((src("captions", DECK), "by Friday"), (src("notes", dict(DECK, time=None)), "")):
            a = fold([src("recording", none), source])["actions"][0]
            self.assertEqual((a["due"], [(d["field"], d["said"]) for d in a["disagree"]]), (due, [("due", "by Friday")]))
        a = fold([src("recording", cand(DECK["what"], who="")), src("notes", cand(DECK["what"], None, who="Sam Lee"))])["actions"][0]
        self.assertEqual((a["whose"], [d["field"] for d in a["disagree"]]), ("unassigned", ["who"]))

    def test_a_person_or_a_meaning_that_differs_is_shown_and_the_owners_promise_is_not_lost(self):
        doc = fold([src("recording", DECK), src("notes", cand("send the deck to Sam", None, who="Sam Lee"))])
        self.assertEqual(said(doc, "whose", "who", "disagree"),
                         [("owner", OWNER, [{"field": "who", "source": "notes", "said": "Sam Lee"}])])
        doc = fold([src("recording", dict(DECK, who="Sam Lee", speaker="Sam Lee")), src("navigator", DECK)])
        self.assertEqual(said(doc, "whose", "who"), [("unassigned", "Sam Lee")])
        doc = fold([src("recording", cand("sign the contract with Sam")), src("captions", cand("sign the contact with Sam"))])
        self.assertEqual([d["field"] for d in doc["actions"][0]["disagree"]], ["what"])
        doc = fold([src("recording", cand("book the room", who="Sam", speaker=OWNER))])      # reported, and shown
        self.assertEqual([d["said"] for d in doc["actions"][0]["disagree"]], [OWNER])

    def test_no_captions_beside_a_named_source_is_one(self):
        for who in ("", "unknown"):
            doc = fold([src("recording", cand(DECK["what"], who=who, due="by Friday")), src("navigator", DECK)])
            self.assertEqual(said(doc, "whose", "who", "disagree"), [("owner", OWNER, [])])
        doc = fold([src("recording", cand("send the deck", who="Robin", speaker="")), src("navigator", cand("send the deck"))])
        self.assertEqual(said(doc, "whose", "who"), [("owner", OWNER)])

    def test_the_far_end_of_a_live_meeting_is_a_guest_until_a_source_names_them(self):
        events = [{"kind": "transcript", "t": 1000.0 + 9 * i, "who": who, "text": text} for i, (who, text) in enumerate(
            (("me", "Who sends the contract?"), ("them", "I'll send the contract on Monday."), ("them", "Robin Hill will book the room.")))]
        asked = [{"strength": "plain", "who": who, "what": what, "due": "", "quote": quote, "time": 9} for who, what, quote in (
            ("", "send the contract", "I'll send the contract on Monday"), (OWNER, "book the room", "Robin Hill will book the room"))]
        rows = pl.check(asked, lg.navigator_blocks(events, OWNER)[1])[0]
        nav = src("navigator", *rows)
        self.assertEqual(said(fold([nav]), "whose", "who", "disagree"), [("guest", "", []), ("owner", OWNER, [])])
        doc = fold([nav], [src("recording", cand("send the contract", rows[0]["time"], who="Sam Lee"))])
        self.assertEqual(said(doc, "whose", "who", "disagree")[0], ("guest", "Sam Lee", []))
        for kind in ("captions", "notes"):          # a source of a lower rank names them too
            doc = fold([nav, src(kind, cand("send the contract", rows[0]["time"], who="Sam Lee"))])
            self.assertEqual(said(doc, "whose", "who", "disagree")[0], ("guest", "Sam Lee", []), kind)
        doc = fold([src("navigator", cand("send the contract", who="The far end", speaker=lg.FAR_END))])
        self.assertEqual(said(doc, "whose", "who"), [("guest", "")])

    def test_the_far_end_is_an_echo_of_the_owner_only_near_in_time(self):
        for at, waits in ((101, 1), (2000, 0)):
            doc = fold([src("navigator", cand("send the contract", who="", speaker=lg.FAR_END), cand("send the contract", at))])
            self.assertEqual([len(a["waits"]) for a in doc["actions"]], [0, waits], at)

    def test_a_thing_left_out_of_a_shorter_wording_is_shown(self):
        both, one = (cand(what, quote="I'll do both today") for what in ("send the deck and call Ann", "call Ann"))
        for rounds in (([src("recording", both)], [src("recording", one)]),
                       ([src("recording", both)], [src("recording", one, version="2")]),
                       ([src("recording", one), src("captions", both)],)):
            doc = fold(*rounds)
            self.assertEqual([(a["what"], [d["said"] for d in a["disagree"]]) for a in doc["actions"]],
                             [("call Ann", ["send the deck and call Ann"])])
        doc = fold([src("recording", cand("send the deck")), src("captions", cand("send the deck to Sam"))])
        self.assertEqual(said(doc, "disagree"), [([],)])        # one word more is the same thing

    def test_the_quote_stands_at_its_time_and_a_soft_word_stays(self):
        doc = fold([src("recording", dict(DECK, time=100), offset=None),
                    src("captions", dict(DECK, time=103, quote="I'll try to send the deck", strength="soft"), offset=60.0)])
        self.assertEqual(said(doc, "quote", "time", "strength"), [("I'll try to send the deck", 163.0, "soft")])


class Waits(unittest.TestCase):
    def test_what_may_be_one_action_waits_and_is_never_doubled(self):
        cases = {
            "repeated": [src("recording", DECK, cand("send the deck", 2000))],
            "repeated in other words": [src("recording", DECK, cand("get Sam the deck", 2000, due="Friday morning"))],
            "paraphrase": [src("recording", DECK), src("notes", cand("share the slides with Sam", None))],
            "Russian": [src("recording", cand("отправить договор Сэму")), src("notes", cand("send the contract to Sam", None))],
            "near": [src("recording", DECK), src("captions", cand("share my slides", 104))],
            "no clock": [src("navigator", DECK, cand("get Sam the deck", 2000, due="Friday morning"), offset=None)],
            "common words": [src("recording", cand("do it"), cand("do it", 2000))],
            "the owner misspelled": [src("recording", cand("send the deck", who="Robyn"), cand("send the deck", 2000))],
        }
        for name, sources in cases.items():
            doc = fold(sources)
            self.assertEqual(said(doc, "waits"), [([],), (keys(doc)[:1],)], name)
            same = fold(sources, same=[tuple(keys(doc))])
            self.assertEqual((keys(same), len(same["actions"][0]["seen"]), same["actions"][0]["was"]),
                             (keys(doc)[:1], 2, keys(doc)[1:]), name)
            self.assertEqual(lg.merge(same, sources, PEOPLE)[0], same, name)          # read again, still one
            apart = fold(sources, apart=[tuple(reversed(keys(doc)))])
            self.assertEqual(said(lg.merge(apart, sources, PEOPLE)[0], "waits"), [([],), ([],)], name)

    def test_a_repeat_under_the_owners_other_spelling_waits(self):
        people = dict(PEOPLE, owner=[OWNER, "R. Hill"])
        doc = fold([src("recording", cand("send the deck", 2000, who="R. Hill")), src("navigator", DECK)], people=people)
        self.assertEqual(said(doc, "whose", "waits"), [("owner", []), ("owner", keys(doc)[:1])])
        doc = fold([src("recording", cand("send the deck", who=OWNER, speaker="R. Hill"))], people=people)
        self.assertEqual(said(doc, "disagree"), [([],)])

    def test_a_sighting_with_no_time_brings_no_later_action_in(self):
        deck, notes = src("recording", cand("send the deck to Sam")), src("notes", cand("send the deck to Sam", None))
        for first in ([deck, notes], [deck, src("navigator", cand("send the deck to Sam", 5), offset=None)]):
            doc = fold(first, [src("captions", cand("send the invoice to Sam", 3000))])
            self.assertEqual([len(a["seen"]) for a in doc["actions"]], [2, 1])
        doc = fold([src("navigator", cand("send the deck to Sam")), notes],
                   [src("recording", cand("mail him the deck", 101), cand("send the invoice to Sam", 3000))])
        self.assertEqual(said(doc, "what", "time")[0], ("send the deck to Sam", 100.0))
        self.assertEqual([len(a["seen"]) for a in doc["actions"]], [2, 1, 1])

    def test_a_row_a_weaker_match_took_leaves_no_second_ready_entry(self):
        deck, invoice = cand("send Sam the deck"), cand("send Sam the invoice", 120)
        doc = fold([src("navigator", invoice)], [src("recording", deck), src("captions", dict(deck, time=101), dict(invoice, time=121))])
        self.assertEqual(said(doc, "waits"), [([],), (keys(doc)[:1],)])

    def test_a_repeat_whose_day_is_named_another_way_waits(self):
        for first, again in (("tomorrow", "on Friday"), ("by Friday", "by the end of the week"), ("завтра", "в пятницу")):
            doc = fold([src("recording", cand("send the deck to Sam", due=first), cand("send the deck to Sam", 2400, due=again))])
            self.assertEqual(said(doc, "waits"), [([],), (keys(doc)[:1],)], first)

    def test_a_pair_settled_as_two_is_never_folded_through_a_third(self):
        rows = [src("recording", cand("call Sam", due="on Monday"), cand("call Sam", 102, due="on Tuesday")), src("notes", cand("phone Sam about it", None))]
        a, b, c = keys(fold(rows))
        doc, refused = lg.merge(fold(rows), [], PEOPLE, same=[(a, c), (b, c)], apart=[(a, b)])
        self.assertEqual((keys(doc), refused), ([a, b], [(b, c)]))

    def test_a_repeat_one_source_misheard_still_waits(self):
        twice = src("recording", DECK, cand("send the deck", 2000, due="by Friday"))
        for what, due in (("send the deck", "by Monday"), ("send the duck", "by Friday")):
            doc = fold([twice], [src("captions", dict(DECK, time=101), cand(what, 2001, due=due))])
            self.assertEqual((said(doc, "waits"), [len(a["seen"]) for a in doc["actions"]]), ([([],), (keys(doc)[:1],)], [2, 2]))

    def test_a_late_source_finds_both_mentions_of_a_settled_pair(self):
        doc = fold([src("navigator", DECK, cand("send the deck", 2000))])
        doc = lg.merge(doc, [], PEOPLE, same=[tuple(keys(doc))])[0]
        late = [src(kind, cand("send the deck by mail", 103), cand("send Sam the deck", 2003)) for kind in ("recording", "captions")]
        got = lg.merge(doc, late, PEOPLE)[0]
        self.assertEqual((keys(got), len(got["actions"][0]["seen"])), (keys(doc), 6))
        self.assertEqual(lg.merge(got, late, PEOPLE)[0], got)
        # words no rule pairs with the second mention wait for the call, as they would on an entry of their own
        for what in ("share the slides with him", "get Sam the deck"):
            got = lg.merge(doc, [src("recording", DECK, cand(what, 2003))], PEOPLE)[0]
            self.assertEqual(said(got, "waits"), [([],), (keys(doc),)])

    def settled(self, *rounds):
        doc = fold(*rounds)
        self.assertEqual(len(doc["actions"]), 2)
        return lg.merge(doc, [], PEOPLE, same=[tuple(keys(doc))])[0]

    def test_a_settled_entry_never_hides_another_action_of_a_late_source(self):
        sam, robert = "send the deck to Sam", "send the deck to Robert"
        twice = [src("recording", cand(sam), cand("send the deck", 2000))]
        with_notes = [src("recording", cand(sam)), src("notes", cand("share the slides with Sam", None))]
        reworded = [src("recording", cand(sam))], [src("recording", cand("get him the slides"), version="2")]
        reread = reworded[0], [src("recording", cand("get him the slides", quote="Okay, him too"))]
        for name, rounds, late, whats in (
                ("no time", [twice], src("notes", cand(sam, None), cand(robert, None)), [sam, robert]),
                ("no clock", [twice], src("navigator", cand(sam, 5), cand(robert, 7), offset=None), [sam, robert]),
                ("one place, two versions", reworded, src("captions", cand(sam, 101), cand(robert, 103)), ["get him the slides", robert]),
                ("one place, two readings", reread, src("captions", cand(sam, 101), cand(robert, 103)), [sam, robert]),
                ("two at one second", [[src("recording", cand(sam), cand("send the deck"))]],
                 src("captions", cand(sam, 101), cand(robert, 103)), [sam, robert]),
                ("near the other mention", [[src("recording", cand(sam), cand("send the deck", 130))]],
                 src("captions", cand(sam, 101), cand(robert, 103)), [sam, robert]),
                ("another mention's words", [[src("recording", cand(sam), cand("get it over to Sam", 2000))]], src("captions", cand("send the report", 2010)), [sam, "send the report"]),
                ("far from the one with a time", [with_notes], src("captions", cand("send the invoice to Sam", 5000)),
                 [sam, "send the invoice to Sam"])):
            doc = self.settled(*rounds)
            got = lg.merge(doc, [late], PEOPLE)[0]
            self.assertEqual([a["what"] for a in got["actions"]], whats, name)
            self.assertEqual(lg.merge(got, [late], PEOPLE)[0], got, name)

    def test_a_pair_settled_in_the_notes_keeps_both_when_they_are_written_again(self):
        doc = self.settled([src("notes", cand("call Sam", None), cand("phone Sam about it", None))])
        again = src("notes", cand("call Sam today", None), cand("phone Sam about it today", None), version="2")
        got = lg.merge(doc, [again], PEOPLE)[0]
        self.assertEqual((keys(got), len(got["actions"][0]["seen"])), (keys(doc), 2))

    def test_what_is_plainly_another_action_does_not_wait(self):
        for other in (cand("book the venue", 104), cand("send the deck to Sam", 2000, who="Sam Lee"),
                      cand("send the deck to Sam", 2000, due="by Monday")):
            self.assertEqual(said(fold([src("recording", DECK, other)]), "waits"), [([],), ([],)])
        self.assertEqual(said(fold([src("recording", DECK), src("captions", cand("book the venue", 900))]), "waits"), [([],), ([],)])

    def test_notes_that_join_one_entry_hold_no_other(self):
        doc = fold([src("recording", DECK), src("captions", cand("book the venue", 900)), src("notes", dict(DECK, time=None))])
        self.assertEqual(said(doc, "waits"), [([],), ([],)])

    def test_an_answer_stays_when_entries_fold_further(self):
        a, b, c = keys(fold(three := [src("recording", DECK, cand("send the deck", 2000), cand("send the deck", 4000))]))
        doc = fold(three, apart=[(b, c)])
        doc, refused = lg.merge(doc, [], PEOPLE, same=[(a, c), (c, a)])
        self.assertEqual((refused, [x["waits"] for x in doc["actions"]]), ([], [[], []]))

    def test_a_pair_with_an_end_that_does_not_exist_is_refused(self):
        doc = fold([src("recording", DECK, cand("book the venue", 900))])
        a, b = keys(doc)
        for pair in ((a, "a-nothing"), (a, a)):
            self.assertEqual(lg.merge(doc, [], PEOPLE, same=[pair], apart=[pair]), (doc, [pair, pair]))

    def test_what_a_later_step_wrote_on_a_folded_entry_stays(self):
        doc = fold([src("recording", DECK, cand("send the deck", 2000))])
        doc["actions"][1]["card"] = "filed"
        one = lg.merge(doc, [], PEOPLE, same=[tuple(keys(doc))])[0]
        self.assertEqual(said(one, "card", "gone", "waits"), [("filed", False, [])])


class Again(unittest.TestCase):
    NAV = [DECK, cand("book the venue", 900)]

    def test_a_late_source_adds_a_source_and_no_action(self):
        late = [dict(DECK, time=103), dict(self.NAV[1], time=903)]
        for source in (src("notes", *(dict(r, time=None) for r in self.NAV)), src("recording", *late), src("captions", *late)):
            first = fold([src("navigator", *self.NAV)])
            doc = lg.merge(first, [source], PEOPLE)[0]
            self.assertEqual((keys(doc), [len(a["seen"]) for a in doc["actions"]]), (keys(first), [2, 2]), source["kind"])
            self.assertEqual(lg.merge(doc, [src("navigator", *self.NAV), source], PEOPLE)[0], doc)

    def test_recorded_only(self):
        doc = fold([src("recording", *self.NAV)])
        self.assertEqual(said(doc, "whose", "what", "due", "time", "gone", "waits"),
                         [("owner", DECK["what"], "by Friday", 100.0, False, []), ("owner", "book the venue", "", 900.0, False, [])])

    def test_a_file_saved_again_keeps_the_keys_whatever_its_start_says(self):
        first = fold([src("recording", *self.NAV)])
        for again in (src("recording", *self.NAV, version="2"), src("recording", *self.NAV, version="2", offset=240.0),
                      src("recording", dict(DECK, what="send Sam the deck", quote="I'll send the deck to Sam by"), self.NAV[1])):
            self.assertEqual(keys(lg.merge(first, [again], PEOPLE)[0]), keys(first))
        garbled = lg.merge(first, [src("recording", cand("send the duck to Sam", 101), self.NAV[1], version="2")], PEOPLE)[0]
        self.assertEqual((keys(garbled), [len(a["seen"]) for a in garbled["actions"]]), (keys(first), [1, 1]))
        self.assertEqual([d["said"] for d in garbled["actions"][0]["disagree"]], ["by Friday", DECK["what"]])       # and says so
        gone = lg.merge(first, [src("recording", DECK, version="2")], PEOPLE)[0]
        self.assertEqual((keys(gone), said(gone, "gone")), (keys(first), [(False,), (True,)]))
        kept = lg.merge(first, [src("recording", DECK)], PEOPLE)[0]         # the same words, a model that listed fewer
        self.assertEqual(kept, first)
        self.assertEqual(lg.merge(gone, [src("recording", *self.NAV, version="3")], PEOPLE)[0]["actions"], first["actions"])

    def test_a_file_saved_again_without_its_first_minute(self):
        first = fold([src("recording", *self.NAV)])
        for what in (DECK["what"], "get Sam the deck"):
            cut = [dict(DECK, time=40, what=what), dict(self.NAV[1], time=840)]
            again = lg.merge(first, [src("recording", *cut, version="2", offset=60.0)], PEOPLE)[0]
            self.assertEqual((keys(again), said(again, "gone", "time")), (keys(first), [(False, 100.0), (False, 900.0)]))

    def test_a_new_versions_other_promise_shows_what_stood_there(self):
        for one, two, field in (("send the deck to Sam", "send the deck to Robert", "what"), ("on Monday", "on Tuesday", "due")):
            a, b = ((cand(w) if field == "what" else cand("call Sam", due=w)) for w in (one, two))
            docs = [fold([src("recording", a)])]
            for n, row in enumerate((b, b, a, b), 2):
                docs.append(lg.merge(docs[-1], [src("recording", dict(row, time=102), version=str(n))], PEOPLE)[0])
            self.assertEqual({tuple(keys(d)) for d in docs}, {tuple(keys(docs[0]))})
            shown = [[(d["field"], d["said"]) for d in x["actions"][0]["disagree"]] for x in docs]
            self.assertEqual(shown, [[], [(field, one)], [(field, one)], [(field, two)], [(field, one)]])

    def test_a_new_versions_other_day_or_person_is_shown_whatever_its_quote(self):
        yes = "Yes, I'll call Sam."
        for one, two, field, old in (
                (cand("call Sam", due="on Monday", quote=yes), cand("call Sam", due="on Tuesday", quote=yes), "due", "on Monday"),
                (cand("send the deck", due="by Friday"), cand("send the deck", quote="I'll send the deck"), "due", "by Friday"),
                (cand("send the deck to Ann"), cand("send the deck to Ann", 102, who="Sam Lee"), "who", OWNER)):
            doc = fold([src("recording", one)], [src("recording", two, version="2")])
            self.assertEqual([[(d["field"], d["said"]) for d in a["disagree"]] for a in doc["actions"]], [[(field, old)]])
            self.assertEqual(lg.merge(doc, [src("recording", two, version="2")], PEOPLE)[0], doc)
        self.assertEqual(said(doc, "whose", "who"), [("unassigned", "Sam Lee")])      # the owner's promise is not lost

    def test_another_answer_about_the_same_file_loses_no_day_and_no_owner(self):
        first, guest = fold([src("recording", DECK)]), dict(DECK, who="Sam Lee", speaker="Sam Lee")
        for row, field, old in ((dict(DECK, due=""), "due", "by Friday"), (dict(guest, speaker=""), "who", OWNER)):
            doc = lg.merge(first, [src("recording", row)], PEOPLE)[0]
            self.assertEqual([(d["field"], d["said"]) for d in doc["actions"][0]["disagree"]], [(field, old)])
            self.assertEqual(lg.merge(doc, [src("recording", row)], PEOPLE)[0], doc)
        self.assertEqual(said(doc, "whose"), [("unassigned",)])
        doc = lg.merge(fold([src("recording", guest)]), [src("recording", dict(DECK, who="", speaker=""), version="2")], PEOPLE)[0]
        self.assertEqual([(d["field"], d["said"]) for d in doc["actions"][0]["disagree"]], [("who", "Sam Lee")])   # saved without captions

    def test_a_pair_settled_as_one_keeps_both_its_places(self):
        doc = fold([src("recording", DECK, cand("send the deck", 2000))])
        doc = lg.merge(doc, [], PEOPLE, same=[tuple(keys(doc))])[0]
        for n, rows in enumerate(([cand("send the long deck", 2030)], [DECK, cand("send the deck", 2000)]), 2):
            doc = lg.merge(doc, [src("recording", *rows, version=str(n))], PEOPLE)[0]
            self.assertEqual((len(doc["actions"]), len(doc["actions"][0]["seen"])), (1, 2))

    def test_a_settled_pair_takes_no_third_promise_of_one_source(self):
        rows = [DECK, cand("send the deck", 2000)]
        doc = fold([src("recording", *rows)])
        doc = lg.merge(doc, [], PEOPLE, same=[tuple(keys(doc))])[0]
        doc = lg.merge(doc, [src("recording", *rows, cand("send the deck to Robert", 2004))], PEOPLE)[0]
        self.assertEqual(said(doc, "what"), [(DECK["what"],), ("send the deck to Robert",)])

    def test_what_one_reading_gave_as_two_stays_two(self):
        sam, robert, venue = cand("send the deck to Sam"), cand("send the deck to Robert", 102), cand("book the venue", 120)
        call, free = cand("call Ann", 900), [([],), ([],)]
        self.assertEqual(said(fold([src("recording", sam)], [src("recording", robert)], [src("recording", sam, robert)]), "waits"), free)
        doc = fold([src("recording", sam, robert)], [src("recording", sam, call)])      # an answer that left one out
        self.assertEqual(said(doc, "waits"), [([],)] * 3)
        doc = fold([src("recording", sam, venue)], [src("recording", venue, version="2")])
        self.assertEqual(said(doc, "waits", "gone"), [([], True), ([], False)])

    def test_a_promise_worded_otherwise_in_a_file_whose_start_moved_waits(self):
        other = cand("get him the slides", quote="Okay, I'll get him the slides")
        for offset in (0.0, 240.0):
            doc = fold([src("recording", DECK)], [src("recording", other, version="2", offset=offset)])
            self.assertEqual(said(doc, "waits"), [([],), (keys(doc)[:1],)])

    def test_a_note_listed_by_another_reading_is_another_note(self):
        rows = [cand(w, None, quote=w) for w in ("Call Sam", "Call Sam about the contract")]
        doc = fold([src("notes", rows[0])], [src("notes", rows[1])])
        self.assertEqual(said(doc, "waits"), [([],), (keys(doc)[:1],)])

    def test_what_only_a_replaced_version_said_is_shown_where_another_source_keeps_the_entry(self):
        v1, v2 = src("recording", DECK), src("recording", version="2")
        a = fold([v1, src("navigator", cand(DECK["what"]))], [v2])["actions"][0]
        self.assertEqual((a["gone"], a["due"], [(d["field"], d["said"]) for d in a["disagree"]]), (False, "", [("due", "by Friday")]))
        sams = src("captions", dict(DECK, who="Sam Lee", speaker="Sam Lee"))
        a = fold([v1, sams], [v2, dict(sams, version="2")])["actions"][0]
        self.assertEqual((a["whose"], [(d["field"], d["said"]) for d in a["disagree"]]), ("unassigned", [("who", OWNER)]))

    def test_a_quote_cut_a_little_otherwise_is_the_same_utterance(self):
        rows = [cand("send the deck to Sam", quote=q) for q in ("I'll send it to Sam.", "I'll send it to Sam")]
        beside = src("captions", dict(DECK, time=101), cand("send the invoice to Sam", 120))
        doc = fold([src("recording", rows[0]), beside], [src("recording", dict(rows[1], what="send the slides to Sam"))])
        self.assertEqual(said(doc, "what", "waits"), [("send the slides to Sam", []), ("send the invoice to Sam", [])])

    def test_captions_that_were_not_read_are_not_gone(self):
        first = fold([src("recording", DECK), src("captions", cand("call Ann", 900))])
        new = [src("recording", DECK, version="2"), dict(src("captions", version="2"), candidates=None)]
        self.assertEqual(said(lg.merge(first, new, PEOPLE)[0], "gone"), [(False,), (False,)])

    def test_a_new_version_moves_all_its_sources_at_once(self):
        both = [src(kind, DECK, version="2", offset=240.0) for kind in ("recording", "captions")]
        self.assertEqual(len(fold([src("captions", DECK)], both)["actions"]), 1)
        alone = fold([src("recording", DECK), src("captions", *self.NAV)], [both[0]])
        self.assertEqual(said(alone, "gone"), [(False,), (True,)])      # its captions went with the old version

    def test_a_settled_pair_heard_otherwise_in_a_new_version_is_never_two_cards(self):
        doc = fold([src("recording", DECK, cand("send the deck", 130))])
        doc = lg.merge(doc, [], PEOPLE, same=[tuple(keys(doc))])[0]
        duck = [cand("send the duck to Sam", 100, due="by Friday"), cand("send the duck to Sam", 130)]
        again = lg.merge(doc, [src("recording", *duck, version="2")], PEOPLE)[0]
        self.assertEqual(said(again, "waits"), [([],), (keys(doc),)])       # its first mention; the second waits for the call

    def test_a_second_reading_never_gives_an_entry_to_another_promise(self):
        one, other = cand("send the deck to Sam", quote="I'll send the deck."), cand("send Robert the deck", 102, quote="I'll send the deck to Robert.")
        doc = fold([src("recording", one)], [src("recording", other)])
        self.assertEqual(said(doc, "what"), [(one["what"],), (other["what"],)])
        self.assertEqual(said(doc, "waits"), [([],), (keys(doc)[:1],)])         # no one reading gave them as two
        self.assertEqual(said(lg.merge(doc, [src("recording", dict(one, strength="soft"), other, cand("call Ann", 900))], PEOPLE)[0], "waits"),
                         [([],)] * 3)
        for who, what in ((OWNER, "book the room"), ("Sam Lee", "send the invoice")):       # the same words, twice
            rows = [cand("sign the contract", quote="I'll do it over"), cand(what, 106, who=who, quote="I'll do it over")]
            doc = fold([src("recording", *rows)], [src("recording", dict(rows[1], time=106.2), version="2")])
            self.assertEqual(said(doc, "what", "gone"), [("sign the contract", True), (what, False)])

    def test_a_promise_a_second_reading_words_otherwise_waits(self):
        sure = [cand(w, quote="Sure.", strength="accepted") for w in ("send Sam the deck", "forward the slides to Sam")]
        over = [cand("send the deck tomorrow", quote="Okay so tomorrow I'll send the deck"),
                cand("send the deck to Sam", quote="I'll send the deck to Sam")]
        for first, second in (sure, over):
            doc = fold([src("recording", first)], [src("recording", second)])
            self.assertEqual(said(doc, "waits"), [([],), (keys(doc)[:1],)])
        self.assertEqual(len(fold([src("recording", DECK)], [src("recording", dict(DECK, what="mail the slides"))])["actions"]), 1)

    def test_two_like_quotes_listed_in_another_order_keep_their_own_keys(self):
        rows = [cand("send the deck"), cand("send the deck to Robert", 102)]
        doc = fold([src("recording", *rows)])
        self.assertEqual(lg.merge(doc, [src("recording", *reversed(rows))], PEOPLE)[0], doc)

    def test_two_recordings(self):
        over = [src("recording", *self.NAV, length=1000.0), src("recording", cand("book the venue", 102), part=P2, offset=800.0)]
        self.assertEqual([len(a["seen"]) for a in fold(over)["actions"]], [1, 2])
        # one after the other they are one source: a promise in each is two
        after = [src("recording", DECK, length=110.0), src("recording", dict(DECK, time=5), part=P2, offset=120.0)]
        self.assertEqual([len(a["seen"]) for a in fold(after)["actions"]], [1, 1])

    def test_one_item_listed_twice_gets_two_keys(self):
        doc = fold([src("notes", cand("call Sam", None, quote="Call Sam."), cand("call Sam", None, quote="Sam: call."))])
        self.assertEqual(len(set(keys(doc))), 2)


class OnDisk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.row = {"id": RID, "owner": "own", "start": "2026-12-30T12:00:00Z", "parts": [
            {"part_id": P1, "version": 1, "started": "2026-12-30T12:04:00Z", "duration_s": 600.0,
             "captions_file": f"parts/{P1}/v1/captions.srt"},
            {"part_id": P2, "version": 1, "started": "2026-12-30T12:30:00Z", "duration_s": 600.0, "captions_file": None}]}
        self.write(self.row)
        folder = reccutlib.work_dir(self.state, RID) / "parts" / P1 / "v1"
        folder.mkdir(parents=True)
        (folder / "captions.srt").write_text("x", encoding="utf-8")
        lines = [{"start_s": 300.0 * i, "end_s": 300.0 * i + 4, "text": t + "."} for i, t in enumerate(Clock.TALK)]
        recordingslib.write_json_0600(folder / "transcript.json", {"duration_s": 600.0, "lines": lines})
        self.events = [{"kind": "transcript", "t": 1798632000 + 300 * i + 4, "who": "me", "text": t} for i, t in enumerate(Clock.TALK)]
        self.events += [{"kind": "transcript", "t": 1798632001, "who": "me", "text": "thank you", "dropped": True}, {"kind": "say", "t": 1}]

    def write(self, row):
        recordingslib.write_json_0600(self.state / "meetings" / f"{RID}.json", row)

    def sources(self, **more):
        captions = [{"start": 600.0, "end": 604.0, "name": OWNER, "words": Clock.TALK[2]}]
        return lg.sources_of(self.state, RID, lambda text: captions, rectranscribelib.read_transcript, owner=OWNER, **more)

    def test_every_source_of_a_meeting_on_one_clock(self):
        got = {lg._sid(s): s for s in self.sources(events=self.events, notes=[{"text": "Send the floor plan"}])}
        self.assertEqual(sorted(got), [f"captions:{P1}", "navigator", "notes", f"recording:{P1}"])      # P2 is not heard yet
        self.assertEqual([b["name"] for b in got[f"recording:{P1}"]["blocks"]], ["", "", OWNER, ""])
        self.assertEqual((got[f"recording:{P1}"]["offset"], got["notes"]["offset"]), (240.0, None))
        nav = got["navigator"]
        self.assertAlmostEqual(nav["offset"] + nav["blocks"][0]["start"], 240.0, delta=4)               # the recorder's clock
        for s in got.values():
            s["candidates"] = pl.plain_promises(s["blocks"], OWNER)
        doc = lg.merge_state(self.state, RID, got.values(), PEOPLE)[0]
        self.assertEqual(said(doc, "whose", "waits"), [("owner", [])])
        self.assertEqual(len(doc["actions"][0]["seen"]), 3)

    def test_captions_that_do_not_read_are_a_source_nobody_read(self):
        self.row["parts"][0].update(captions_file=None, captions_error=True)
        self.write(self.row)
        got = {s["kind"]: s for s in self.sources()}
        self.assertEqual((got["captions"]["blocks"], got["captions"].get("candidates")), ([], None))

    def test_a_file_saved_again_and_not_heard_yet_keeps_the_clock(self):
        def merged(**candidates):
            got = lg.sources_of(self.state, RID, lambda text: [], rectranscribelib.read_transcript, self.events, OWNER)
            for s in got:
                s["candidates"] = candidates.get(s["kind"])
            return lg.merge_state(self.state, RID, got, PEOPLE)[0], got[-1]["offset"]
        nav = [cand("mail him the drawings", 600)]
        doc, offset = merged(recording=[cand("send the floor plan", 600)], navigator=nav)
        self.assertEqual([len(a["waits"]) for a in doc["actions"]], [0, 1])
        self.row["parts"][0].update(version=2, captions_file=None)
        self.write(self.row)
        again, kept = merged(navigator=nav)
        self.assertEqual((kept, [len(a["waits"]) for a in again["actions"]]), (offset, [0, 1]))

    def test_until_whisper_is_done_the_captions_give_the_clock(self):
        talk = [{"start": 300.0 * i, "end": 300.0 * i + 4, "name": "", "words": w} for i, w in enumerate(Clock.TALK)]
        (reccutlib.work_dir(self.state, RID) / "parts" / P1 / "v1" / "transcript.json").unlink()
        _caps, nav = lg.sources_of(self.state, RID, lambda text: talk, rectranscribelib.read_transcript, self.events, OWNER)
        self.assertAlmostEqual(nav["offset"] + nav["blocks"][0]["start"], 240.0, delta=4)

    def test_a_transcript_with_no_words_gives_no_clock(self):
        path = reccutlib.work_dir(self.state, RID) / "parts" / P1 / "v1" / "transcript.json"
        recordingslib.write_json_0600(path, {"duration_s": 600.0, "lines": []})
        talk = [{"start": 300.0 * i, "end": 300.0 * i + 4, "name": "", "words": w} for i, w in enumerate(Clock.TALK)]
        for named, at in ((talk, 240.0), ([], 1.0)):        # the captions', else navigator's own
            nav = lg.sources_of(self.state, RID, lambda text, n=named: n, rectranscribelib.read_transcript, self.events, OWNER)[-1]
            self.assertAlmostEqual(nav["offset"] + nav["blocks"][0]["start"], at, delta=4)

    def test_a_pass_that_read_an_older_file_changes_nothing(self):
        lg.merge_state(self.state, RID, [src("recording", cand("call Ann"))], PEOPLE)
        self.row["parts"][0]["version"] = 2
        self.write(self.row)
        new = lg.merge_state(self.state, RID, [src("recording", DECK, version="2")], PEOPLE)[0]
        self.assertEqual(lg.merge_state(self.state, RID, [src("recording", cand("call Ann"))], PEOPLE)[0], new)

    def test_navigator_alone_keeps_its_own_clock(self):
        self.write(dict(self.row, parts=[]))
        nav, = self.sources(events=self.events)
        self.assertAlmostEqual(nav["offset"] + nav["blocks"][0]["end"], 1798632004 - 1798632000, delta=0.1)

    def test_the_file_is_private_replaced_whole_and_left_alone_by_a_re_run(self):
        sources = [src("recording", DECK)]
        doc = lg.merge_state(self.state, RID, sources, PEOPLE)[0]
        path = lg.ledger_path(self.state, RID)
        before = os.stat(path)
        self.assertEqual(stat.S_IMODE(before.st_mode), 0o600)
        self.assertEqual(lg.merge_state(self.state, RID, sources, PEOPLE)[0], doc)
        self.assertEqual((before.st_ino, before.st_mtime_ns), (os.stat(path).st_ino, os.stat(path).st_mtime_ns))
        lg.merge_state(self.state, RID, [src("captions", DECK)], PEOPLE)
        self.assertNotEqual(before.st_ino, os.stat(path).st_ino)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), lg.read_ledger(self.state, RID))

    def test_a_torn_ledger_and_another_owners_meeting_are_refused(self):
        lg.merge_state(self.state, RID, [src("recording", DECK)], PEOPLE)
        path = lg.ledger_path(self.state, RID)
        for torn in ("", "[]", "{}", json.dumps({"id": RID, "sources": {}, "apart": [], "actions": [1]}), path.read_text(encoding="utf-8")[:-9]):
            path.write_text(torn, encoding="utf-8")
            with self.assertRaises(lg.LedgerError) as e:
                lg.merge_state(self.state, RID, [src("recording", DECK)], PEOPLE)
            self.assertNotIn("deck", str(e.exception))
            self.assertEqual(path.read_text(encoding="utf-8"), torn)
        self.write(dict(self.row, owner="acme"))
        with self.assertRaises(reccutlib.CutRefused):
            lg.merge_state(self.state, RID, [src("recording", DECK)], PEOPLE)
        with self.assertRaises(reccutlib.CutRefused):
            self.sources()


if __name__ == "__main__":
    unittest.main()

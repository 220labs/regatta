"""The threads a watch pass hands comms' reply call, and what becomes of its text (S10), on watching.py's harness."""
import os
import time
import unittest
from unittest.mock import patch

import watching

o, c, PERSON = watching.o, watching.c, watching.PERSON


def load_tests(loader, tests, pattern):
    """This file's own cases alone, as watching.py does."""
    return unittest.TestSuite(Replying(name) for name in sorted(vars(Replying)) if name.startswith("test_"))


class Replying(watching.Harness):
    def playbook(self, *answers, send="confirm", **account):
        """An account with a playbook, an unattended caller and comms' model call stood in: the rows each call gets."""
        path, asked = self.root / "playbook.md", []
        path.write_text("Answer.")
        self.book["accounts"][0].update(playbook=str(path), **account)
        self.book["contacts"][0]["send"] = send
        self.write_book()
        left = iter(answers)

        def ask(setup, rows):
            asked.append(rows)
            answer = next(left, "We open at nine.")
            return (answer() if callable(answer) else answer), 0.01

        for patcher in (patch.object(c.comms_reply, "_set_up", return_value=None),
                        patch.object(c.comms_reply, "_ask", side_effect=ask),
                        patch.dict(os.environ, REGATTA_UNATTENDED="1")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.cli("watch")  # the first run answers nothing
        return asked

    def test_new_mail_is_answered_once_a_day_through_decide(self):
        asked = self.playbook(cap=5)
        self.arrive(1, thread="One", display="Sam Lee")
        self.assertIn("1 new mail, 1 drafts made, 0 sent, 1 waiting", self.cli("watch"))
        [[row]] = asked
        self.assertLess(abs(row["at"] / 1000 - time.time()), 300)  # milliseconds, as comms compares it
        self.assertEqual((row["role"], row["sender"], row["subject"], row["text"]),
                         ("contact", "Sam Lee", "subject 1", "body 1"))  # never the book's name
        self.arrive(2, thread="One")
        self.assertIn("1 new mail, 0 drafts made, 0 sent, 1 waiting", self.cli("watch"))
        self.assertEqual(len(asked), 1)
        self.assertEqual([r["cost_usd"] for r in self.ledger("sends.jsonl") if r["verb"] == "reply-call"], [0.01])

    def test_a_reply_call_never_sees_a_scopes_mail_nor_answers_past_it(self):
        asked, held = self.playbook(cap=5), "counsel" + "@firm.example"
        self.hide(held)
        self.arrive(1, thread="One", address=held, to=[PERSON])
        self.arrive(2, thread="One")
        self.assertIn("1 new mail, 1 drafts made", self.cli("watch"))
        self.assertEqual([[r["text"] for r in rows] for rows in asked], [["body 2"]])
        # The owner's answer to both came last: it is hidden, and the thread is still answered.
        self.arrive(3, thread="Two")
        self.arrive(4, thread="Two", sent=True, to=[PERSON, held])
        self.assertIn("1 new mail, 0 drafts made", self.cli("watch"))
        self.assertEqual(len(asked), 1)
        # The verb by hand, unattended: `read` shows no answer, so the refusal is its one sign.
        chat = next(r["chat"] for r in self.mail_cli("chats") if [x["text"] for x in self.mail_cli("read", "--chat", r["chat"])] == ["body 3"])
        self.assertIn("never answered", self.cli("reply", "--chat", chat, "hello", "--dry-run", code=2))

    def test_a_reply_never_goes_to_another_once_its_message_is_hidden(self):
        def listed_meanwhile():
            self.hide(PERSON)
            return "Written for one person."

        asked = self.playbook(listed_meanwhile, cap=5)
        self.arrive(1, thread="One", address="other" + "@example.com", ago=60)
        self.arrive(2, thread="One")
        self.assertIn("0 drafts made, 0 sent", self.cli("watch"))
        self.assertEqual((len(asked), self.provider.writes), (1, []))

    def test_the_days_cap_counts_the_replies_of_the_same_pass(self):
        self.contact("auto")
        asked = self.playbook(send="auto", cap=1)
        self.arrive(1)
        self.arrive(2)
        self.assertIn("1 sent", self.cli("watch"))
        self.assertEqual((len(asked), sum(path.endswith("/send") for _, path, _ in self.provider.writes)), (2, 1))

    def test_what_gets_no_reply_call(self):
        asked = self.playbook(cap=5)
        for number, (name, value) in enumerate((("List-Unsubscribe", "<x>"), ("Return-Path", "<>"),
                                                ("X-Regatta-Rig", "gmail-rig"), ("List-Id", "<x>")), 1):
            self.arrive(number)["internetMessageHeaders"].append(dict(name=name, value=value))
            self.assertIn("1 new mail, 0 drafts made", self.cli("watch"))
        self.arrive(10, thread="Mine")
        self.arrive(11, thread="Mine", sent=True, to=[PERSON])
        self.cli("watch")  # the owner has answered it
        self.arrive(12, address="stranger" + "@elsewhere.example")
        self.cli("watch")  # an unknown sender, where only listed mail is read
        self.arrive(13)
        self.cli("watch", "--dry-run")
        self.assertEqual((asked, self.provider.writes), ([], []))

    def test_a_failed_body_read_leaves_the_mail_for_the_next_pass(self):
        asked = self.playbook(cap=5)
        self.arrive(1)
        before = self.states()
        with patch.object(o, "full_message", side_effect=o.Refused("Graph read failed (HTTP 503)")):
            self.cli("watch", code=2)
        after = self.states()
        for name in ("cursor.json", "spool.jsonl"):
            self.assertEqual(after[name], before[name], name)
        self.assertIn("1 new mail, 1 drafts made", self.cli("watch"))
        self.assertEqual(len(asked), 1)
        self.arrive(2)
        with patch.object(o, "mail_row", side_effect=o.Refused("a body it cannot show")):
            self.assertIn("1 new mail, 0 drafts made", self.cli("watch"))
        self.assertEqual(len(asked), 1)

    def test_the_call_sees_only_what_the_person_answered_was_on(self):
        asked = self.playbook(cap=5, read="all")
        other = "stranger" + "@elsewhere.example"
        self.arrive(1, thread="One", sent=True, to=[PERSON])
        self.arrive(2, thread="One", sent=True, to=[other])  # the owner's words with somebody else
        self.arrive(3, thread="One", address=other, display="self", to=[watching.ADDRESS])
        self.arrive(4, thread="One", address=other, display="self", to=[watching.ADDRESS, PERSON])
        self.arrive(5, thread="One", to=[watching.ADDRESS])
        self.cli("watch")
        self.assertEqual([[(row["role"], row["text"]) for row in rows] for rows in asked],
                         [[("owner", "body 1"), ("unknown", "body 4"), ("contact", "body 5")]])

    def test_a_long_exchange_with_others_hides_no_earlier_message(self):
        asked = self.playbook(cap=5, read="all")
        other = "stranger" + "@elsewhere.example"
        self.arrive(1, thread="One", to=[watching.ADDRESS])
        for number in range(2, 13):
            self.arrive(number, thread="One", address=other, to=[watching.ADDRESS])
        self.arrive(13, thread="One", to=[watching.ADDRESS])
        self.cli("watch")
        self.assertEqual([[row["text"] for row in rows] for rows in asked], [["body 1", "body 13"]])

    def test_the_owners_words_from_an_alias_are_the_owners(self):
        asked = self.playbook(cap=5, read="all")
        alias = self.arrive(1, thread="One", sent=True, address="alias" + "@example.com", to=[PERSON])
        alias["internetMessageHeaders"] = []
        self.arrive(2, thread="One", to=[watching.ADDRESS])
        self.cli("watch")
        self.assertEqual([[(row["role"], row["sender"]) for row in rows] for rows in asked],
                         [[("owner", "self"), ("contact", "Example Person")]])

    def test_the_call_is_told_of_what_it_is_not_shown_and_which_words_are_the_owners(self):
        asked = self.playbook(cap=5, read="all")
        self.arrive(1, thread="One", sent=True, to=[PERSON])["parentFolderId"] = "Other+/="  # a sent copy filed away
        self.provider.mail["Message+/1="]["internetMessageHeaders"] = []
        self.arrive(2, thread="One", to=[watching.ADDRESS])["attachments"] = ["terms="]
        self.cli("watch")
        self.assertEqual([[(row["role"], row["attached"]) for row in rows] for rows in asked], [[("owner", False), ("contact", True)]])

    def test_a_failed_attachment_listing_stops_no_pass(self):
        asked = self.playbook(cap=5)
        self.arrive(1)
        listed = o.attachment_ids
        # The call's own listing fails; the reply's, which finds the pictures a draft copied, does not.
        answers = iter([o.Refused("Graph read failed (HTTP 404)")])

        def listing(*args, **kw):
            for refused in answers:
                raise refused
            return listed(*args, **kw)

        with patch.object(o, "attachment_ids", listing):
            self.assertIn("1 drafts made", self.cli("watch"))
        self.assertEqual([row["attached"] for row in asked[0]], [True])

    def test_replies_switched_off_or_narrowed_during_the_pass_stop_there(self):
        def switched_off():
            self.book["accounts"][0].pop("playbook")
            self.write_book()
            return "Hello."

        asked = self.playbook(switched_off, send="auto", cap=5)
        self.arrive(1)
        self.arrive(2)
        self.assertIn("the account changed in the book", self.cli("watch"))
        self.assertEqual((len(asked), self.provider.writes), (1, []))

    def test_a_mail_that_takes_the_parser_for_ever_costs_its_own_reply_alone(self):
        asked = self.playbook(cap=5)
        self.arrive(1)["body"] = dict(contentType="html", content="<p>Open?</p>")
        self.arrive(2)

        def spin(_parser, _text):
            while True:
                pass

        with patch.object(c.comms_reply, "MAIL_CPU", 0.2), patch.object(o.MailHTML, "feed", spin):
            self.assertIn("2 new mail, 1 drafts made", self.cli("watch"))
        self.assertIn("0 new mail", self.cli("watch"))
        self.assertEqual(len(asked), 1)

    def test_a_book_caught_half_written_costs_no_other_thread_its_call(self):
        def torn():
            (self.cfg / "comms/book.json").write_text("{")
            return "Lost."

        asked = self.playbook(torn, cap=5)
        for number in (1, 2, 3):
            self.arrive(number)
        self.cli("watch", code=2)
        self.write_book()
        self.assertIn("2 drafts made", self.cli("watch"))
        self.assertEqual(len(asked), 3)

    def test_a_failed_token_refresh_costs_no_other_thread_its_call(self):
        ensure, tokens, faults = o.ensure_token, [], []

        def refresh(*args, **kw):
            if faults:
                raise o.Refused(faults.pop())
            tokens.append(ensure(*args, **kw))
            return tokens[-1]

        def expire(times):
            tokens[-1]["expires_at"] = 0
            faults.extend(["provider request failed"] * times)
            return "Lost."

        with patch.object(o, "ensure_token", refresh):
            asked = self.playbook("One.", lambda: expire(1), "Three.", "One.", lambda: expire(2), cap=20)
            for turn, code in ((1, 0), (2, 2)):  # the second time the next thread's read fails too, and so the pass
                for number in range(3):
                    self.arrive(10 * turn + number)
                self.cli("watch", code=code)
                self.cli("watch")
                self.assertEqual(len(asked), 3 * turn)
        self.assertEqual(sum(path.endswith("/createReply") for _, path, _ in self.provider.writes), 4)

    def test_a_damaged_reply_record_stops_the_replies_alone(self):
        asked = self.playbook(cap=5)
        self.custody.write("replies.json", {})
        self.arrive(1)
        self.assertIn("1 new mail, 0 drafts made", self.cli("watch"))
        self.assertEqual((asked, len(self.mail_cli("chats", "--new"))), ([], 1))
        self.assertIn("watch state: replies.json", self.cli("check", code=1))

    def test_a_thread_that_moved_on_during_the_call_is_not_answered(self):
        news = iter((dict(address="stranger" + "@elsewhere.example"), dict(sent=True, to=[PERSON])))

        def meanwhile():
            self.arrive(number + 10, thread=str(number), **next(news))
            return "Late."

        self.playbook(meanwhile, meanwhile, send="auto", cap=5, read="all")
        for number in (1, 2):
            self.arrive(number, thread=str(number))
            self.assertIn("a newer message came while the reply was written", self.cli("watch"))
        self.assertEqual(self.provider.writes, [])

    def test_two_messages_of_one_instant_are_answered(self):
        self.playbook(cap=5)
        first, second = self.arrive(1, thread="One"), self.arrive(2, thread="One")
        first["receivedDateTime"] = second["receivedDateTime"]
        self.assertIn("1 drafts made", self.cli("watch"))

    def test_an_unattended_reply_leaves_more_mail_alone_than_the_owners(self):
        self.arrive(1)["internetMessageHeaders"].append(dict(name="List-Unsubscribe", value="<x>"))
        ref = self.mail_cli("chats")[0]["chat"]
        with patch.dict(os.environ, REGATTA_UNATTENDED="1"):
            self.assertIn("never answered", self.cli("reply", "--chat", ref, "x", code=2))
        self.cli("reply", "--chat", ref, "x", code=4)


if __name__ == "__main__":
    unittest.main()

"""outlook-rig's watch, ideas and standing job, on outlook.py's socket-free Microsoft with delta rounds (S17)."""
import datetime as dt
import fcntl
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import outlook as base

o, c, ADDRESS = base.o, base.c, base.ADDRESS
w = o.outlookwatch
INBOX, SENT, IDEAS = "Inbox+/=", "Sent+/=", "Ideas+/="
PERSON = "person" + "@example.com"


def load_tests(loader, tests, pattern):
    """This file's own cases alone: the harness they stand on is outlook.py's case class, whose cases run there."""
    return unittest.TestSuite(kind(name) for kind in (Watching, Job) for name in sorted(vars(kind)) if name.startswith("test_"))


class Harness(base.Outlook):
    def setUp(self):
        super().setUp()
        self.inbox = self.root / "sparks"
        self.inbox.mkdir()
        self.provider.named[""] = {IDEAS: "ideas", "Other+/=": "other"}
        self.book["accounts"][0].update(watch="node-a", ideas=dict(inbox=str(self.inbox), prefix="idea:", label="ideas"))
        self.book["contacts"] = [dict(name="Example Person", scopes=["public"], handles={"mail": PERSON})]
        self.write_book()
        self.run_login()
        self.tick = 0

    def arrive(self, number, *, to=(), subject=None, text=None, ago=0, event="created", copy=None, **kw):
        """A message that reaches its folder now, or stood there `ago` seconds since, with its delta event."""
        m = self.message(number, **kw)
        self.tick += 1
        at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=ago) + dt.timedelta(milliseconds=self.tick)
        m["receivedDateTime"] = at.strftime("%Y-%m-%dT%H:%M:%S.%f") + "0Z"
        m.update(toRecipients=o.to_graph(to), ccRecipients=[], bccRecipients=[],
                 internetMessageId=f"<{copy or number}" + "@example.com>")
        if subject is not None:
            m["subject"] = subject
        if text is not None:
            m["body"] = dict(contentType="text", content=text)
        if event:
            self.provider.change(event, m)
        return m

    def move(self, m, folder):
        self.provider.change("removed", m)
        m["parentFolderId"] = folder
        self.provider.change("created", m)

    def hide(self, address):
        """A confidential scope's book that lists this address."""
        path = self.root / "hm/projects/qz-private/.regatta/comms.json"
        if not path.exists():
            self.private_account()
        doc = json.loads(path.read_text())
        doc["contacts"] = [dict(name="Secret", scopes=["qz-private"], handles={"mail": address})]
        path.write_text(json.dumps(doc))

    def state_of(self, name):
        path = self.custody.path(name)
        return path.read_bytes() if path.exists() else None

    def states(self):
        return {n: self.state_of(n) for n in ("cursor.json", "ideas-cursor.json", "ideas.json", "spool.jsonl",
                                              "spool-acks.json", "refs.json", "token.json", "watch.lock")}

    def notes(self):
        return sorted(p.read_text() for p in self.inbox.iterdir())

    def titles(self):
        return sorted(text.splitlines()[0][2:] for text in self.notes())


class Watching(Harness):
    def test_first_run_lists_nothing_then_each_folder_keeps_its_link(self):
        self.arrive(1, ago=900)
        self.arrive(2, sent=True, to=[ADDRESS], ago=900)
        self.arrive(3, folder=IDEAS, ago=900)
        self.assertIn("0 ideas filed, 0 new mail, 0 drafts made, 0 sent, 0 waiting", self.cli("watch"))
        doc = self.custody.read("cursor.json")
        self.assertEqual({k: r["id"] for k, r in doc["folders"].items()}, dict(inbox=INBOX, sentitems=SENT, ideas=IDEAS))
        self.assertEqual(doc["host"], "node-a")
        self.assertEqual(self.custody.path("cursor.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.notes(), [])
        for number in range(10, 15):  # more than two pages of new mail in one round
            self.arrive(number)
        self.arrive(20, address="stranger" + "@elsewhere.example", display="Visitor 5551234567")
        self.assertIn("0 ideas filed, 6 new mail", self.cli("watch"))
        spool = self.state_of("spool.jsonl").decode()
        for private in ("subject", "body", "@", "5551234567"):
            self.assertNotIn(private, spool)
        rows = self.mail_cli("chats", "--new", "--limit", "2")
        self.assertEqual([(r["listed"], r["sender"]) for r in rows], [(False, "Visitor …"), (True, "Example Person")])
        self.assertEqual(len(self.mail_cli("chats", "--new")), 4)
        self.assertEqual(self.mail_cli("chats", "--new"), [])
        self.assertIn("0 new mail", self.cli("watch"))

    def test_both_link_spellings_are_followed_and_any_other_address_refuses(self):
        for form in ("mailfolders('{}')", "mailFolders/{}"):
            self.provider.link_form = form
            self.cli("watch", "--resync")
            self.arrive(1 if "(" in form else 2)
            self.assertIn("1 new mail", self.cli("watch"))
        good = self.custody.read("cursor.json")
        base_link = good["folders"]["inbox"]["delta"]
        for bad in (base_link.replace("127.0.0.1", "elsewhere.example"), base_link.replace("Inbox", "Other"),
                    base_link.replace("/messages/", "/x/../messages/"), base_link + "#x", base_link.split("?")[0],
                    base_link + "&%24skiptoken=x", base_link.replace("http:", "https:")):
            doc = json.loads(json.dumps(good))
            doc["folders"]["inbox"]["delta"] = bad
            self.custody.write("cursor.json", doc)
            before = len(self.provider.calls)
            self.assertIn("invalid cursor", self.cli("watch", code=2))
            self.assertFalse([r for r in self.provider.calls[before:] if "/delta" in r.full_url], bad)
        self.custody.write("cursor.json", good)
        self.provider.link_form = "mailfolders('Other')"
        self.assertIn("unsafe or repeated delta link", self.cli("watch", code=2))
        self.assertEqual(self.custody.read("cursor.json"), good)

    def test_a_dead_link_in_any_folder_names_the_file_moves_nothing_and_resync_prints_the_gap(self):
        self.cli("watch")
        gone = (410, {"error": {"code": "resyncRequired"}})
        expired = (400, {"error": {"code": "BadRequest", "innerError": {"code": "SyncStateNotFound"}}})
        for number, folder, answer in ((1, INBOX, gone), (2, SENT, (404, {"error": {"code": "syncStateNotFound"}})),
                                       (3, IDEAS, (410, None)), (4, INBOX, (410, "<html>Gone</html>")), (5, SENT, expired)):
            self.arrive(number, ago=900)
            self.arrive(number + 50, sent=True, to=[ADDRESS], ago=900)
            before, calls = self.states(), len(self.provider.calls)
            self.provider.dead = {folder: ("since", answer)}
            text = self.cli("watch", code=2)
            self.assertIn(str(self.custody.path("cursor.json")), text)
            self.assertRegex(text, r"no longer honours the cursor \([0-9.]+ hours old\)")
            self.assertEqual(self.states(), before)
            self.assertEqual(self.notes(), [])
            # One request to the dead folder, and none that starts over by itself.
            asked = [r.full_url for r in self.provider.calls[calls:] if "/delta" in r.full_url]
            self.assertFalse([u for u in asked if "changeType" in u])
            self.assertIn("nothing moved", self.cli("watch", "--dry-run", code=2))
            self.provider.dead = {}
        saved = self.custody.read("cursor.json")["at"]
        text = self.cli("watch", "--resync")
        self.assertIn("resync gap: " + dt.datetime.fromtimestamp(saved, dt.timezone.utc).isoformat() + " to ", text)
        self.assertIn("0 ideas filed, 0 new mail", text)

    def test_a_link_that_dies_on_a_late_page_moves_nothing(self):
        self.cli("watch")
        for number in range(1, 6):
            self.arrive(number)
        before = self.states()
        self.provider.dead = {INBOX: (".4", (410, None))}
        self.assertIn("no longer honours", self.cli("watch", code=2))
        self.assertEqual(self.states(), before)
        self.provider.dead = {}
        self.assertIn("5 new mail", self.cli("watch"))

    def test_other_provider_failures_are_no_dead_cursor(self):
        self.cli("watch")
        self.provider.dead = {INBOX: ("since", (429, {"error": {"code": "TooManyRequests"}}))}
        self.assertIn("Graph delta read failed (HTTP 429)", self.cli("watch", code=2))
        for number in range(1, 5):
            self.arrive(number)
        self.provider.dead = {INBOX: ("all", (410, None))}  # a first round has no cursor to blame
        self.assertIn("Graph delta read failed (HTTP 410)", self.cli("watch", "--resync", code=2))

    def test_invalid_foreign_or_torn_cursor_refuses_even_a_resync(self):
        self.cli("watch")
        good = self.custody.read("cursor.json")
        for change in (dict(v=2), dict(at="x"), dict(at=time.time() + 9999), dict(since=-1), dict(since=10 ** 400), dict(ideas="x"),
                       dict(folders=dict(good["folders"], inbox=dict(good["folders"]["inbox"], delta=""))), dict(folders={}), dict(folders=[]),
                       dict(folders=dict(good["folders"], more=good["folders"]["inbox"])), dict(more=1),
                       dict(folders=dict(good["folders"], ideas=good["folders"]["inbox"]))):
            self.custody.write("cursor.json", dict(good, **change))
            for flags in ((), ("--resync",)):
                text = self.cli("watch", *flags, code=2)
                self.assertIn("invalid cursor; repair this file before retrying", text)
                self.assertIn(str(self.custody.path("cursor.json")), text)
        self.custody.write("cursor.json", dict(good, host="node-b"))
        self.assertIn("another host", self.cli("watch", code=2))
        self.custody.write_text("cursor.json", "{")
        self.assertIn("invalid cursor", self.cli("watch", code=2))

    def test_read_marks_moves_and_replays_are_no_new_mail(self):
        old, junk = self.arrive(1, ago=9000), self.arrive(2, folder="Junk+/=")
        self.cli("watch")
        fresh = self.arrive(3)
        self.provider.change("updated", old)
        self.assertIn("1 new mail", self.cli("watch"))
        self.assertEqual(len(self.mail_cli("chats", "--new")), 1)
        for _ in range(3):  # shown once: a later read mark or a replay of the change shows nothing again
            self.provider.change("updated", fresh)
            self.assertIn("0 new mail", self.cli("watch"))
        self.assertEqual(self.mail_cli("chats", "--new"), [])
        gone, trashed = self.arrive(4), self.arrive(5)
        del self.provider.mail[gone["id"]]
        self.move(trashed, "Deleted+/=")
        self.move(junk, "Junk+/=")
        self.arrive(6, draft=True)
        self.assertIn("0 new mail", self.cli("watch"))
        self.move(old, INBOX)  # an old message moved back is not new mail either
        self.assertIn("0 new mail", self.cli("watch"))

    def test_mail_that_comes_while_the_first_round_pages_is_new(self):
        """Graph's link covers all its round listed: a message delivered between two pages is never reported again."""
        real, late = self.provider.delta, {}

        def delta(req, query, folder):
            if "$skiptoken" in query and folder not in late:
                time.sleep(0.01)
                late[folder] = self.arrive(60 + len(late), folder=folder, sent=folder == SENT, to=[ADDRESS], event=None,
                                           subject=f"late {len(late)}")
            return real(req, query, folder)

        for number in range(1, 4):
            for offset, kw in ((0, {}), (10, dict(sent=True, to=[ADDRESS])), (20, dict(folder=IDEAS))):
                self.arrive(number + offset, ago=900, **kw)
        with patch.object(self.provider, "delta", delta):
            self.assertIn("2 ideas filed, 1 new mail", self.cli("watch", "--backfill", "1"))
        self.assertEqual(set(late), {INBOX, SENT, IDEAS})
        self.assertTrue({"late 1", "late 2"} <= set(self.titles()))
        for m in late.values():
            self.provider.change("updated", m)
        self.assertIn("0 ideas filed, 0 new mail", self.cli("watch"))

    def test_mail_just_before_the_first_pass_is_listed_once(self):
        """One rule for the first round and every later one: a mailbox clock behind this host's loses no mail."""
        near = [self.arrive(1, ago=120), self.arrive(2, sent=True, to=[ADDRESS], ago=120), self.arrive(3, folder=IDEAS, ago=120)]
        old = [self.arrive(4, ago=600), self.arrive(5, sent=True, to=[ADDRESS], ago=600), self.arrive(6, folder=IDEAS, ago=600)]
        self.assertIn("2 ideas filed, 1 new mail", self.cli("watch"))
        self.assertEqual(len(self.mail_cli("chats", "--new")), 1)
        for m in near + old:  # he reads them all
            self.provider.change("updated", m)
        self.assertIn("0 ideas filed, 0 new mail", self.cli("watch"))

    def test_a_message_taken_out_during_the_first_round_is_an_idea_when_put_back(self):
        m = self.arrive(1, folder=IDEAS, subject="put back", ago=900)
        real = w._round

        def taken(reader, folder, *args, **kw):
            found, gone, link = real(reader, folder, *args, **kw)
            return found, gone | ({m["id"]} if folder == IDEAS else set()), link

        with patch.object(w, "_round", side_effect=taken):
            self.cli("watch")
        self.provider.change("created", m)
        self.assertIn("1 ideas filed", self.cli("watch"))

    def test_a_mark_on_mail_older_than_the_kept_lists_brings_nothing_back(self):
        self.cli("watch")
        with patch.object(w, "KEPT", 2):
            for number in range(1, 5):
                self.arrive(number)
                self.arrive(number + 10, sent=True, to=[ADDRESS], subject=f"sent {number}")
                self.arrive(number + 20, folder=IDEAS, subject=f"put {number}")
            self.assertIn("8 ideas filed, 4 new mail", self.cli("watch"))
            self.assertEqual(len(self.mail_cli("chats", "--new")), 4)
            self.assertEqual(len(self.custody.read("ideas.json")["filed"]), 2)
            # Eight days on, he marks all of it read.
            doc = self.custody.read("cursor.json")
            real = time.time
            for m in self.provider.mail.values():
                self.provider.change("updated", m)
            with patch.object(w, "time", types.SimpleNamespace(time=lambda: real() + 8 * 86400, monotonic=time.monotonic, sleep=time.sleep)):
                self.custody.write("cursor.json", dict(doc, at=real() + 8 * 86400))
                self.assertIn("0 ideas filed, 0 new mail", self.cli("watch"))
                self.arrive(30, ago=-8 * 86400)
                self.assertIn("1 new mail", self.cli("watch"))
        self.assertEqual(self.custody.read("cursor.json")["since"], doc["since"])

    def test_a_clock_that_steps_back_leaves_a_cursor_that_reads(self):
        real, off = time.time, [30]
        with patch.object(w, "time", types.SimpleNamespace(time=lambda: real() + off[0], monotonic=time.monotonic, sleep=time.sleep)):
            self.cli("watch")
            off[0] = 0
            self.cli("watch")
            doc = self.custody.read("cursor.json")
            self.assertEqual(doc["at"], doc["since"])
            off[0] = 3600
            self.cli("watch")

    def test_a_large_backfill_is_written_and_recorded_in_parts(self):
        for number in range(1, 6):
            self.arrive(number, sent=True, to=[ADDRESS], subject=f"idea {number}", ago=900)
        real, sizes = w._inbox_io, []

        def io(notes, *, write):
            if write and len(sizes) == 2:
                return [], "the ideas inbox did not answer"
            sizes.extend([len(notes)] * write)
            return real(notes, write=write)

        with patch.object(w, "NOTES", 2):
            with patch.object(w, "_inbox_io", side_effect=io):
                self.assertIn("did not answer", self.cli("watch", "--backfill", "5", code=2))
            self.assertEqual((sizes, len(self.custody.read("ideas.json")["filed"])), ([2, 2], 4))
            for path in self.inbox.iterdir():  # Sparks takes them before the next pass
                path.unlink()
            self.assertIn("1 ideas filed", self.cli("watch", "--backfill", "5"))
        self.assertEqual(len(self.notes()), 1)

    def test_a_part_that_stops_records_what_it_wrote(self):
        self.cli("watch")
        self.arrive(1, sent=True, to=[ADDRESS], subject="first")
        self.arrive(2, sent=True, to=[ADDRESS], subject="second")
        loop = "for n in json.load(sys.stdin):"
        self.assertIn(loop, w._INBOX_IO)
        stops = w._INBOX_IO.replace(loop, 'rows = json.load(sys.stdin)\nfor n in rows[:1] if rows[0]["write"] else rows:')
        with patch.object(w, "_INBOX_IO", stops):
            self.assertIn("ideas inbox did not answer", self.cli("watch", code=2))
        self.assertEqual(self.titles(), ["first"])
        next(self.inbox.iterdir()).unlink()  # Sparks takes it before the next pass
        self.assertIn("1 ideas filed", self.cli("watch"))
        self.assertEqual(self.titles(), ["second"])
        # A child that stalls tells what it had written too.
        notes = [types.SimpleNamespace(path=self.inbox / name, text="t", received=1.0) for name in ("a.md", "b.md")]
        with patch.object(w, "_INBOX_IO", stops + "import time\ntime.sleep(60)\n"):
            stands, why = w._inbox_io(notes, write=True, timeout=5)
        self.assertEqual((stands, why), (notes[:1], "the ideas inbox did not answer"))

    def test_own_mail_is_never_new_mail(self):
        self.cli("watch")
        self.arrive(1, address=ADDRESS)  # the delivered copy of a mail to himself
        self.arrive(2, sent=True, to=[PERSON])
        self.arrive(3, sent=True, folder=INBOX)  # a sent copy he moved to his inbox
        self.assertIn("0 ideas filed, 0 new mail", self.cli("watch"))

    def test_each_idea_shape_files_once(self):
        self.cli("watch")
        self.arrive(1, sent=True, to=[ADDRESS], subject="to myself", text="call 5551234567")
        self.arrive(2, sent=True, to=[PERSON], subject=" Idea:  prefixed ")
        self.arrive(3, sent=True, to=[ADDRESS, PERSON], subject="to both")
        self.arrive(4, folder=IDEAS, subject="from a contact 5551234567")
        self.arrive(5, folder=IDEAS, subject="from a stranger", address="stranger" + "@elsewhere.example")
        self.arrive(6, sent=True, folder=IDEAS, to=[PERSON], subject="Idea: moved there 5551234567", text="ring 5551234567")
        self.arrive(7, subject="idea: forged", address=ADDRESS)
        self.arrive(8, sent=True, subject="to nobody")
        self.assertIn("4 ideas filed", self.cli("watch"))
        self.assertEqual(self.titles(), ["from a contact …", "moved there 5551234567", "prefixed", "to myself"])
        own = next(text for text in self.notes() if text.startswith("# to myself"))
        self.assertEqual(own, f"# to myself\n\n{o.MAIL_DATA}\n\n> call 5551234567\n")
        self.assertIn("> ring 5551234567\n", "".join(self.notes()))  # his own words, though he moved them
        for path in self.inbox.iterdir():
            self.assertRegex(path.name, r"^outlook-rig-[0-9a-f]{40}\.md$")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertLess(abs(path.stat().st_mtime - time.time()), 60)
        self.assertNotIn("Message+/5=", self.body_reads())
        for number in (1, 4):
            self.provider.change("updated", self.provider.mail[f"Message+/{number}="])
        self.assertIn("0 ideas filed", self.cli("watch"))
        self.assertRegex(self.cli("ideas", "--report"), r"7d \(4 filed\): p90 0\.\d min")

    def body_reads(self):
        return {i for r, i in zip([r for r in self.provider.calls if "/v1.0/me/messages/" in r.full_url], self.body_ids())
                if re.search(r"body(?:&|$|%2C)", r.full_url)}

    def test_what_stood_in_the_ideas_folder_is_no_idea_until_it_is_put_there_again(self):
        old = self.arrive(1, folder=IDEAS, subject="old", ago=9000)
        self.cli("watch")
        self.provider.change("updated", old)  # he reads it: Graph reports the folder's change all the same
        self.assertIn("0 ideas filed", self.cli("watch"))
        self.move(old, INBOX)
        self.assertIn("0 ideas filed, 0 new mail", self.cli("watch"))
        self.move(old, IDEAS)
        self.assertIn("1 ideas filed", self.cli("watch"))

    def test_a_mail_to_himself_files_once_though_it_is_two_messages(self):
        self.cli("watch")
        self.arrive(1, sent=True, to=[ADDRESS], subject="note", copy="same")
        self.arrive(2, address=ADDRESS, folder=IDEAS, subject="note", copy="same")
        self.book["accounts"][0]["read"] = "all"
        self.write_book()
        self.assertIn("1 ideas filed", self.cli("watch"))
        self.arrive(3, address=ADDRESS, folder=IDEAS, subject="note", copy="same")
        self.assertIn("0 ideas filed", self.cli("watch"))

    def test_his_sent_copy_is_filed_when_the_delivered_one_is_met_first(self):
        self.book["accounts"][0]["read"] = "all"
        self.write_book()
        for number, where in ((1, "other"), (2, IDEAS)):
            with self.subTest(where):
                self.cli("watch")
                words = dict(subject=f"idea: call 555123456{number}", text="ring 5551234567", to=[ADDRESS], copy=f"same{number}")
                self.arrive(number + 10, address=ADDRESS, folder=IDEAS, **words)
                sent = self.arrive(number, sent=True, event=None, **words)
                self.move(sent, "Other+/=" if where == "other" else where)
                self.assertIn("1 ideas filed", self.cli("watch"))
                self.assertIn(f"call 555123456{number}", self.titles())
                self.assertEqual("".join(self.notes()).count("> ring 5551234567\n"), number)
        self.assertIn("0 ideas filed", self.cli("watch"))

    def test_an_idea_dated_before_1970_leaves_a_ledger_that_reads(self):
        self.cli("watch")
        m = self.arrive(1, event=None, subject="imported")
        m["receivedDateTime"] = "0001-01-01T00:00:00Z"
        self.move(m, IDEAS)
        self.assertIn("1 ideas filed", self.cli("watch"))
        self.assertEqual([r["received"] for r in self.custody.read("ideas.json")["filed"].values()], [0.0])
        self.assertIn("0 ideas filed", self.cli("watch"))
        self.cli("ideas", "--report")

    def test_a_backfill_counts_a_mail_to_himself_once(self):
        self.book["accounts"][0]["read"] = "all"
        self.write_book()
        for number in range(1, 5):
            for offset, kw in ((0, dict(sent=True, to=[ADDRESS])), (10, dict(address=ADDRESS, folder=IDEAS))):
                self.arrive(number + offset, subject=f"idea {number}", copy=f"same{number}", ago=9000 - number * 100, **kw)
        self.assertIn("3 ideas filed", self.cli("watch", "--backfill", "3"))
        self.assertEqual(self.titles(), ["idea 2", "idea 3", "idea 4"])

    def test_a_backfill_files_his_sent_copy_rather_than_the_delivered_one(self):
        self.book["accounts"][0]["read"] = "all"
        self.write_book()
        for number in (1, 2, 3):
            for offset, ago, kw in ((0, 2, dict(sent=True)), (10, 0, dict(address=ADDRESS, folder=IDEAS))):
                self.arrive(number + offset, subject=f"idea: call 555123456{number}", text="ring 5551234567", to=[ADDRESS],
                            copy=f"same{number}", ago=9000 - number * 100 + ago, **kw)
        self.arrive(20, folder=IDEAS, subject="older", ago=9500)
        self.assertIn("2 ideas filed", self.cli("watch", "--backfill", "2"))
        self.assertEqual(self.titles(), ["call 5551234562", "call 5551234563"])
        self.assertEqual("".join(self.notes()).count("> ring 5551234567\n"), 2)

    def test_the_report_counts_only_mail_filed_as_it_came(self):
        self.assertIn("7d (0 filed): no ideas filed", self.cli("ideas", "--report"))
        self.arrive(1, sent=True, to=[ADDRESS], ago=20 * 86400)
        older = self.arrive(2, ago=5 * 86400)
        self.cli("watch", "--backfill", "5")
        self.assertIn("7d (1 filed, 1 of older mail not counted): no lag to report", self.cli("ideas", "--report"))
        self.move(older, IDEAS)
        self.arrive(3, sent=True, to=[ADDRESS])
        self.assertIn("2 ideas filed", self.cli("watch"))
        self.assertRegex(self.cli("ideas", "--report"), r"7d \(3 filed, 2 of older mail not counted\): p90 0\.\d min")
        self.book["accounts"][0]["watch"] = "node-b"
        self.write_book()
        self.assertIn("run ideas --report there", self.cli("ideas", "--report", code=2))

    def test_an_idea_he_files_away_before_the_pass_is_still_filed(self):
        self.arrive(9, sent=True, to=[ADDRESS], subject="old", ago=9000)
        self.cli("watch")
        self.move(self.arrive(1, sent=True, to=[ADDRESS], subject="to myself"), "Archive+/=")
        self.move(self.arrive(2, sent=True, to=[PERSON], subject="idea: prefixed 5551234567"), "Archive+/=")
        self.move(self.arrive(3, sent=True, to=[PERSON], subject="a plain letter"), "Archive+/=")
        self.move(self.arrive(4, sent=True, to=[ADDRESS], subject="deleted"), "Deleted+/=")
        self.move(self.provider.mail["Message+/9="], "Archive+/=")
        late, real = self.arrive(5, sent=True, to=[ADDRESS], subject="between the reads"), w._prepare

        def prepare(reader, *args):
            self.move(late, "Archive+/=")
            return real(reader, *args)

        with patch.object(w, "_prepare", side_effect=prepare):
            self.assertIn("3 ideas filed, 0 new mail", self.cli("watch"))
        self.assertEqual(self.titles(), ["between the reads", "prefixed 5551234567", "to myself"])
        self.assertIn("0 ideas filed", self.cli("watch"))

    def test_clearing_out_old_sent_mail_reads_none_of_it(self):
        old = [self.arrive(number, sent=True, to=[ADDRESS], subject="old", ago=90000 + number) for number in range(1, 13)]
        self.cli("watch")
        for number, m in enumerate(old):
            self.move(m, "Archive+/=" if number % 2 else "Deleted+/=")
        self.move(self.arrive(20, sent=True, to=[ADDRESS], subject="kept"), "Archive+/=")
        before = len(self.provider.calls)
        self.assertIn("1 ideas filed", self.cli("watch"))
        asked = [r.full_url for r in self.provider.calls[before:]]
        self.assertEqual(sum("/me/messages/" in u for u in asked), 2)  # the one idea's metadata, then its body
        self.assertLessEqual(sum("/me/messages?" in u for u in asked), 1)

    def test_an_old_note_moved_to_inbox_is_no_idea_when_its_row_has_no_time(self):
        self.arrive(1, sent=True, to=[ADDRESS], subject="old", ago=9000)
        self.cli("watch")
        real = w._round

        def timeless(reader, folder, *args, **kw):
            found, gone, link = real(reader, folder, *args, **kw)
            return {mid: None for mid in found}, gone, link

        self.move(self.provider.mail["Message+/1="], INBOX)
        with patch.object(w, "_round", side_effect=timeless):
            self.assertIn("0 ideas filed, 0 new mail", self.cli("watch"))

    def test_a_letter_that_stood_in_a_newly_named_folder_is_no_idea_for_having_left_sent(self):
        ideas = self.book["accounts"][0]["ideas"]
        ideas["label"] = ""
        self.write_book()
        letter = self.arrive(1, sent=True, to=[PERSON], subject="a letter", ago=3 * 86400)
        self.cli("watch")
        doc = self.custody.read("cursor.json")
        self.custody.write("cursor.json", dict(doc, since=doc["since"] - 10 * 86400))
        self.move(letter, IDEAS)
        ideas["label"] = "ideas"
        self.write_book()
        self.assertIn("0 ideas filed", self.cli("watch"))

    def test_ideas_switched_on_for_a_running_watch_start_at_its_last_pass(self):
        ideas = self.book["accounts"][0].pop("ideas")
        self.write_book()
        old = self.arrive(1, sent=True, to=[ADDRESS], subject="four days old", ago=4 * 86400)
        self.cli("watch")
        doc = self.custody.read("cursor.json")
        self.assertIsNone(doc["ideas"])
        self.custody.write("cursor.json", dict(doc, since=doc["since"] - 30 * 86400))
        self.arrive(2, sent=True, to=[ADDRESS], subject="sent before the first pass with ideas")
        self.book["accounts"][0]["ideas"] = ideas
        self.write_book()
        self.provider.change("updated", old)
        self.assertIn("1 ideas filed", self.cli("watch"))
        self.provider.change("updated", old)
        self.assertIn("0 ideas filed", self.cli("watch"))
        self.assertEqual(self.titles(), ["sent before the first pass with ideas"])
        self.assertEqual(self.custody.read("cursor.json")["ideas"], doc["at"])

    def test_the_prefix_is_cut_where_the_subject_ends_it(self):
        for subject, prefix, want in (("STRASSE: buy oak", "Stra\u00dfe:", "buy oak"), ("Stra\u00dfe: x", "strasse:", "x"),
                                      ("IDEA:", "idea:", ""), ("ideas", "idea:", None), ("ide", "idea:", None), ("x", "", None)):
            self.assertEqual(w._after_prefix(subject, prefix), want)

    def test_refs_name_the_newest_message_of_a_conversation(self):
        self.cli("watch")
        first, second = self.arrive(1), self.arrive(2)
        second["conversationId"] = first["conversationId"]
        for verb in (("watch",), ("chats", "--new")):
            self.cli(*verb)
            rows = self.custody.read("refs.json")["threads"].values()
            self.assertEqual([r["message"] for r in rows], [second["id"]])

    def test_the_rigs_own_sends_are_never_ideas(self):
        self.cli("watch", "--backfill", "3")
        self.run_login("--send")
        self.cli("send", "--self", "--subject", "idea: from the rig", "text")
        sent = next(m for m in self.provider.mail.values() if m["parentFolderId"] == SENT)
        self.provider.change("created", sent)
        elsewhere = self.arrive(5, sent=True, to=[ADDRESS])  # another host's: no log row here, only the mark
        elsewhere["props"] = [dict(id=o.RIG_PROPERTY, value=o.RIG_NAME)]
        self.arrive(6, sent=True, to=[ADDRESS], subject="his own")
        self.assertIn("1 ideas filed", self.cli("watch"))
        sent["props"] = []  # the log alone still knows it
        self.assertIn("0 ideas filed", self.cli("ideas", "--resync", "--backfill", "3"))
        self.assertEqual(self.titles(), ["his own"])

    def test_backfill_files_the_newest_ideas_of_both_folders_and_reads_no_further(self):
        for number in range(1, 9):
            self.arrive(number, sent=number % 2 == 0, folder=None if number % 2 == 0 else IDEAS, to=[ADDRESS],
                        subject=f"idea {number}", ago=9000 - number * 100)
        self.arrive(20, sent=True, to=[PERSON], subject="unrelated")
        self.assertIn("would file 3 ideas", self.cli("watch", "--dry-run", "--backfill", "3"))
        self.assertEqual(self.notes(), [])
        self.assertIn("3 ideas filed", self.cli("watch", "--backfill", "3"))
        self.assertEqual(self.titles(), ["idea 6", "idea 7", "idea 8"])
        lists = [r.full_url for r in self.provider.calls if re.search(r"/mailFolders/[^/]+/messages\?", r.full_url)]
        self.assertEqual(sum("skiptoken" in u for u in lists), 2)  # one further page of Sent Items per run, no more
        self.assertIn("--backfill is for a first run or --resync only", self.cli("watch", "--backfill", "3", code=2))
        self.assertIn("2 ideas filed", self.cli("watch", "--resync", "--backfill", "5"))
        for bad in ("-1", "5001"):
            self.assertIn("backfill must be between", self.cli("watch", "--resync", "--backfill", bad, code=2))

    def test_the_ideas_verb_keeps_its_own_cursor(self):
        self.cli("watch")
        self.cli("ideas")
        self.arrive(1)
        self.arrive(2, sent=True, to=[ADDRESS])
        self.assertIn("1 ideas filed", self.cli("ideas"))
        self.assertEqual(set(self.custody.read("ideas-cursor.json")["folders"]), {"sentitems", "ideas"})
        self.assertIn("0 ideas filed, 1 new mail", self.cli("watch"))
        self.assertIn("takes no other flag", self.cli("ideas", "--report", "--dry-run", code=2))

    def test_the_ideas_folder_is_one_named_folder_of_its_own(self):
        ideas = self.book["accounts"][0]["ideas"]
        self.provider.named = {"": {"Other+/=": "other"}, "inbox": {IDEAS: "ideas"}}  # directly under Inbox
        self.cli("watch")
        self.provider.named[""]["Twin+/="] = "ideas"
        self.assertIn("must name one mail folder", self.cli("watch", code=2))
        for label, folders in (("missing", {}), ("Trash", {"Deleted+/=": "Trash"}), ("Inbox", {INBOX: "Inbox"}),
                               ("Sent", {SENT: "Sent"})):
            ideas["label"], self.provider.named = label, {"": folders}
            self.write_book()
            self.assertIn("must name one mail folder", self.cli("watch", code=2))
        # Another folder named later starts at its own first round: what stands in it is no idea.
        ideas["label"], self.provider.named = "second", {"": {"Second+/=": "second"}}
        self.write_book()
        for number, days in ((1, 1), (3, 3), (4, 6)):
            self.arrive(number, folder="Second+/=", ago=days * 86400)
        doc = self.custody.read("cursor.json")  # a watch that has run for ten days
        self.custody.write("cursor.json", dict(doc, since=doc["since"] - 10 * 86400))
        self.assertIn("0 ideas filed", self.cli("watch"))
        self.arrive(2, folder="Second+/=")
        self.assertIn("1 ideas filed", self.cli("watch"))
        ideas["label"] = ""
        self.write_book()
        self.cli("watch")
        self.assertEqual(set(self.custody.read("cursor.json")["folders"]), {"inbox", "sentitems"})

    def test_inbox_custody_links_and_stalls(self):
        ideas, link = self.book["accounts"][0]["ideas"], self.root / "link"
        link.symlink_to(self.inbox)
        for bad in (str(link), str(self.root / "none"), "relative", 7):
            ideas["inbox"] = bad
            self.write_book()
            self.cli("watch", code=2)
        with patch.object(w, "_INBOX_PROBE", "import time; time.sleep(60)"):
            self.assertFalse(w._inbox_answers(str(self.inbox), timeout=0.2))
        ideas["inbox"] = str(self.inbox)
        self.write_book()
        self.cli("watch")
        self.arrive(1, sent=True, to=[ADDRESS])
        note = [types.SimpleNamespace(path=self.inbox / "n.md", text="t", received=1.0)]
        with patch.object(w, "_INBOX_IO", "import time; time.sleep(60)"):
            self.assertEqual(w._inbox_io(note, write=True, timeout=0.2), ([], "the ideas inbox did not answer"))
        before = self.states()
        with patch.object(w, "_INBOX_IO", "raise SystemExit(1)"):
            self.assertIn("ideas inbox did not answer", self.cli("watch", code=2))
        self.assertEqual(self.states(), before)
        self.cli("watch")
        path = next(self.inbox.iterdir())
        for change, words in ((lambda: path.write_text("other"), "different contents"), (lambda: path.chmod(0o644), "custody")):
            change()
            self.custody.path("ideas.json").unlink(missing_ok=True)
            self.assertIn(words, self.cli("watch", "--resync", "--backfill", "1", code=2))

    def test_a_crash_before_the_cursor_repeats_the_pass_and_doubles_nothing(self):
        self.cli("watch")
        self.arrive(1)
        self.arrive(2, sent=True, to=[ADDRESS])
        cursor, real = self.state_of("cursor.json"), o.Custody.write_text
        for name in ("ideas.json", "refs.json", "spool.jsonl", "cursor.json"):
            def write(custody, target, text, name=name):
                if target == name:
                    raise OSError("disk full")
                return real(custody, target, text)
            with patch.object(o.Custody, "write_text", write):
                self.cli("watch", code=2)
            self.assertEqual(self.state_of("cursor.json"), cursor)
        self.cli("watch")
        self.assertEqual(len(self.notes()), 1)
        self.assertEqual(len(self.mail_cli("chats", "--new")), 1)
        self.arrive(3)
        self.cli("watch")

        def receipts_only(custody, target, text):
            if target == "spool.jsonl":
                raise OSError("disk full")
            return real(custody, target, text)
        with patch.object(o.Custody, "write_text", receipts_only):
            self.cli("chats", "--new", code=2)
        self.assertEqual(self.mail_cli("chats", "--new"), [])  # its receipt went first

    def test_new_mail_is_judged_by_the_book_of_now(self):
        self.cli("watch")
        first, second, third = self.arrive(1), self.arrive(2), self.arrive(3)
        self.cli("watch")
        self.provider.mail.pop(first["id"])
        second["parentFolderId"] = "Deleted+/="
        self.assertEqual(self.mail_cli("chats", "--new", "--unlisted"), [])
        self.book["contacts"] = []
        self.write_book()
        rows = self.mail_cli("chats", "--new", "--unlisted")
        self.assertEqual([(r["listed"], r["domain"]) for r in rows], [(False, "example.com")])
        self.assertEqual(self.custody.read("spool-acks.json")["messages"], [third["id"]])  # what was shown, no more
        self.book["accounts"][0]["watch"] = "node-b"
        self.write_book()
        self.assertIn("run chats --new there", self.cli("chats", "--new", code=2))
        self.assertIn("limit must be", self.cli("chats", "--new", "--limit", "0", code=2))

    def test_mail_put_back_from_junk_is_new_again(self):
        self.cli("watch")
        m = self.arrive(1)
        self.assertIn("1 new mail", self.cli("watch"))
        self.move(m, "Junk+/=")
        self.assertEqual(self.mail_cli("chats", "--new"), [])
        self.assertIn("0 new mail", self.cli("watch"))
        self.move(m, INBOX)
        self.assertIn("1 new mail", self.cli("watch"))
        self.assertEqual(len(self.mail_cli("chats", "--new")), 1)

    def test_output_that_cannot_be_written_consumes_nothing(self):
        self.cli("watch")
        self.arrive(1)
        self.cli("watch")
        before = self.states()
        with patch.object(self.output, "flush", side_effect=OSError("no space")):
            self.cli("chats", "--new", code=2)
        self.assertEqual(self.states(), before)
        self.assertEqual(len(self.mail_cli("chats", "--new")), 1)

    def test_torn_state_refuses_by_name(self):
        self.cli("watch")
        self.arrive(1)
        self.cli("watch")
        for name, bad in (("spool.jsonl", "{\n"), ("spool.jsonl", '{"chat": "#1"}\n'), ("ideas.json", '{"v": 1, "filed": []}'),
                          ("ideas.json", '{"v": 1, "filed": {"a": {"at": 1}}}'), ("spool-acks.json", '{"v": 2, "messages": []}'),
                          ("spool-acks.json", "[")):
            good = self.state_of(name)
            self.custody.write_text(name, bad)
            self.assertIn(name, self.cli("watch", code=2))
            self.assertIn("watch state: " + name, self.cli("check", code=1))
            if good is None:
                self.custody.path(name).unlink()
            else:
                self.custody.write_text(name, good.decode())
        self.cli("watch")

    def test_dry_run_reads_and_writes_nothing(self):
        for number in range(1, 8):
            self.arrive(number, ago=900)
        before, calls = self.states(), len(self.provider.calls)
        self.assertIn("would file 0 ideas, spool 0 new mail, reconcile 0 drafts; cursor kept", self.cli("watch", "--dry-run"))
        self.assertEqual(self.states(), before)  # no lock file, no refreshed token either
        self.assertEqual(sum("/delta" in r.full_url for r in self.provider.calls[calls:]), 3)  # one page a folder
        self.cli("watch")
        self.arrive(10)
        self.arrive(11, sent=True, to=[ADDRESS])
        before = self.states()
        self.assertIn("would file 1 ideas, spool 1 new mail", self.cli("watch", "--dry-run"))
        self.assertEqual((self.states(), self.notes()), (before, []))
        token = self.custody.read("token.json")
        self.custody.write("token.json", dict(token, expires_at=time.time() + 5))
        self.assertIn("run check before the dry run", self.cli("watch", "--dry-run", code=2))
        self.custody.write("token.json", token)
        self.provider.bad_bearer = token["access_token"]
        self.assertIn("run check before the dry run", self.cli("watch", "--dry-run", code=2))
        self.assertEqual(self.custody.read("token.json"), token)

    def test_drafts_the_owner_sent_or_deleted_are_reconciled(self):
        self.contact("confirm")
        for text in ("one", "two", "three"):
            self.cli("send", "--to", "Example Person", text, code=4)
        self.assertIn("0 sent, 3 waiting", self.cli("watch"))
        self.provider.mail["Draft+/1="].update(isDraft=False, parentFolderId=SENT)
        self.provider.mail["Draft+/2="]["parentFolderId"] = "Deleted+/="
        self.assertIn("1 sent, 1 waiting", self.cli("watch"))
        self.assertEqual([r["status"] for r in c.list_drafts(self.acct, status=None, book=c.load_book(reg={}))],
                         ["sent", "discarded", "waiting"])

    def test_the_lock_is_shared_with_sends_and_reentrant_for_one_reader(self):
        self.cli("watch")
        with open(self.custody.path("watch.lock"), "r+") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            for verb in (("watch",), ("ideas",), ("chats", "--new"), ("watch", "--dry-run")):
                self.assertIn("holds the account's watch.lock", self.cli(*verb, code=2))
            with patch.dict(os.environ, OUTLOOK_RIG_SCHEDULED="1"), patch.object(o, "report") as report:
                self.assertIn("this scheduled pass is skipped", self.cli("watch"))
            report.assert_not_called()
        reader = o.MailReader(c, "acct-a")
        newest = self.arrive(1)
        chat = reader.refs([newest])[newest["conversationId"]]
        with reader.exclusive(wait=False), patch.dict(os.environ, AUTOFINISH_CALLER_UNATTENDED="1"):
            self.assertEqual(o.reply(c, "acct-a", chat=chat, text="hello", reader=reader), 4)
        self.assertIsNone(reader.lock_owner)

    def test_scope_host_and_confidential_rules(self):
        self.book["accounts"][0]["watch"] = "node-b"
        self.write_book()
        for verb in ("watch", "ideas"):
            self.cli(verb, code=2)
        self.book["accounts"][0]["watch"] = "node-a"
        self.write_book()
        with patch.object(c, "caller_scope", return_value=c.Caller("open:family", attended=True, reg={})):
            self.cli("watch", code=2)
        with patch.object(c, "caller_scope", return_value=c.Caller("mixed:", attended=True, reg={})):
            self.cli("watch", code=2)
            self.assertIn("own scope", self.cli("chats", "--new", code=2))
        self.assertIsNone(self.state_of("cursor.json"))

    def test_a_scopes_mail_is_no_new_mail_and_no_idea(self):
        held = "counsel" + "@firm.example"
        self.cli("watch")
        self.hide(held)
        self.arrive(1, address=held)
        self.arrive(2, folder=IDEAS, address=held)
        self.arrive(3, sent=True, to=[held], subject="idea: private")
        self.arrive(4)
        self.assertIn("0 ideas filed, 1 new mail", self.cli("watch"))
        self.hide(PERSON)  # spooled before the scope listed them
        self.assertEqual(self.mail_cli("chats", "--new"), [])

    def test_a_confidential_account_files_no_ideas_and_keeps_its_state_under_its_anchor(self):
        anchor, caller, custody = self.private_account()
        book = anchor / ".regatta/comms.json"
        doc = json.loads(book.read_text())
        doc["accounts"][0].update(watch="node-a", ideas=dict(inbox=str(self.inbox), prefix="idea:"))
        book.write_text(json.dumps(doc))
        with patch.object(c, "caller_scope", return_value=caller):
            self.cli("watch", "--account", "private-box")
            self.arrive(1, sent=True, to=[ADDRESS], subject="idea: private")
            self.arrive(2)
            self.assertIn("0 ideas filed, 1 new mail", self.cli("watch", "--account", "private-box"))
            self.assertIn("files no ideas", self.cli("ideas", "--account", "private-box", code=2))
            self.assertIn("files no ideas", self.cli("ideas", "--report", "--account", "private-box", code=2))
        self.assertEqual(self.notes(), [])
        self.assertTrue(str(custody.path("cursor.json")).startswith(str(anchor / ".regatta/comms-state")))
        self.assertTrue(custody.path("cursor.json").exists() and custody.path("spool.jsonl").exists())


class Launcher:
    """launchctl and wharf-runs' shim, GitHub and jobguard, as the rig calls them; the dry child runs in this process."""

    def __init__(self, case):
        self.case, self.jobs, self.calls, self.fail, self.linger = case, {}, [], {}, 0
        self.issues, self.locked, self.running, self.timer, self.shim = [], False, False, "active", None

    def answer(self, code=0, out="", err=""):
        return subprocess.CompletedProcess([], code, out, err)

    def __call__(self, argv, *, env=None, cwd=None, timeout=30):
        self.calls.append((argv, env))
        if argv[1:3] == ["-I", "-c"]:  # does the installed interpreter still run: a real child
            return self.case.real_run(argv, env=env)
        if argv[-1] == "--dry-run":
            return self.child(argv, env, cwd)
        if argv[0].endswith("gh"):
            return self.github(argv[1:])
        if "jobguard.py" in str(argv[1]):
            return self.answer(self.fail.get("guard", 0))
        if self.shim:
            return self.shim(argv, env=env, timeout=timeout)
        verb = argv[1]
        if self.fail.get(verb):
            planned = self.fail[verb].pop(0)
            if planned == "timeout":
                self.act(verb, argv)
                raise o.Refused("job helper unavailable or timed out")
            if planned:
                return self.answer(planned)
        return self.act(verb, argv)

    def act(self, verb, argv):
        if verb == "manager":
            return self.answer()
        if verb == "bootstrap":
            self.jobs[plistlib.loads(Path(argv[3]).read_bytes())["Label"]] = argv[3]
            return self.answer()
        label = argv[2].rsplit("/", 1)[1]
        if verb == "bootout":
            if label not in self.jobs:
                return self.answer(3)
            if self.linger:
                self.pending = self.linger
            else:
                del self.jobs[label]
            return self.answer()
        if self.linger and getattr(self, "pending", None) is not None and label in self.jobs:
            self.pending -= 1
            if self.pending < 0:
                del self.jobs[label]
                self.pending = None
        if label not in self.jobs:
            return self.answer(113, err=f'Bad request.\nCould not find service "{label}" in domain for user gui: 501\n')
        return self.answer(out=f"timer = {self.timer}\n" + ("state = running\n\tpid = 41\n" if self.running else ""))

    def child(self, argv, env, cwd):
        self.case.assertNotIn("OUTLOOK_RIG_SCHEDULED", env)
        self.case.assertEqual(env["CLAUDE_UNATTENDED"], "1")
        self.cwd, before = cwd, self.case.output.tell()
        seams = {k: os.environ[k] for k in ("OUTLOOK_RIG_API", "OUTLOOK_RIG_OAUTH", "TMPDIR")}
        with patch.dict(os.environ, dict(env, **seams), clear=True):
            code = o.main(argv[2:])
        return self.answer(code, err=self.case.output.getvalue()[before:])

    def github(self, args):
        text = " ".join(args)
        if args[0] == "auth":
            return self.answer(self.fail.get("auth", 0))
        if args[:2] == ["issue", "create"]:
            if self.fail.get("create"):
                return self.answer(1)
            self.issues.append(args[args.index("--title") + 1] + "|" + args[args.index("--body") + 1])
            return self.answer()
        if "commits/HEAD" in text:
            return self.answer(out="a" * 40 + "\n")
        if "/git/refs" in text:
            if "DELETE" in args:
                self.locked = False
                return self.answer()
            self.case.assertIn("ref=refs/regatta/locks/outlook-rig-report", args)
            held, self.locked = self.locked, True
            return self.answer(1 if held else 0)
        if "/issues?" in text:
            return self.answer(out="".join(i.split("|")[0] + "\n" for i in self.issues))
        return self.answer(out="bug\n" if "labels" in text else "true\n")


SYSTEMCTL = """#!@PYTHON@
import sys
from pathlib import Path
args, state = sys.argv[2:], Path.home() / "timer-state"
if args[0] == "is-system-running":
    print("running")
elif args[0] == "show" and not (Path.home() / "mute").exists():
    for unit in args[1:]:
        if unit.endswith((".service", ".timer")):
            active = state.read_text() if unit.endswith(".timer") and state.exists() else "inactive"
            load = "loaded" if state.exists() else "not-found"
            print("Id=" + unit + "\\nLoadState=" + load + "\\nActiveState=" + active + "\\nMainPID=0\\n")
elif args[0] == "enable":
    state.write_text("active")
elif args[0] == "disable":
    state.unlink(missing_ok=True)
"""


class Job(Harness):
    def setUp(self):
        super().setUp()
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        for name in ("gh", "guard/jobguard.py", "launchctl"):
            path = bin_dir / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("#!/bin/sh\nexit 1\n")
            path.chmod(0o755)
        (self.root / "hm").mkdir(exist_ok=True)
        (self.cfg / "helm").mkdir(exist_ok=True)
        (self.cfg / "helm/logbook-repo").write_text("example/logbook\n")
        self.launch = Launcher(self)
        tools = {"jobguard.py": bin_dir / "guard/jobguard.py"}
        for context in (patch.object(w, "_run", self.launch), patch.object(w.platform, "system", return_value="Darwin"),
                        patch.object(c.common, "tool", side_effect=lambda name: tools.get(name)),
                        patch.object(c.common, "launchd_domain", return_value="gui/501"),
                        patch.object(w, "_same_tool", return_value=True),
                        patch.dict(os.environ, OUTLOOK_RIG_LAUNCHCTL=str(bin_dir / "launchctl"),
                                   OUTLOOK_RIG_JOB_PATH=f"{bin_dir}:/usr/bin:/bin")):
            self.stack.enter_context(context)
        self.stack.enter_context(patch.object(c, "caller_scope", side_effect=self.caller_now))
        self.key = self.custody.paths["key"]
        self.label = "dev.regatta.outlook-rig.watch." + self.key
        self.plist = self.root / "hm/Library/LaunchAgents" / (self.label + ".plist")

    def caller_now(self, **_):
        away = os.environ.get("CLAUDE_UNATTENDED") == "1"
        return c.Caller("open:", attended=not away, terminal=not away, reg={})

    def test_install_writes_one_job_and_check_agrees(self):
        python = self.root / "other-python"
        python.symlink_to(sys.executable)
        for system in ("Darwin", "Linux"):
            with self.subTest(system), patch.object(w.platform, "system", return_value=system):
                self.assertIn("owed  watch job missing", self.cli("install", "--schedule", "--check", code=1))
                self.assertIn("would install the watch job", self.cli("install", "--schedule", "--dry-run"))
                self.assertFalse(self.plist.exists())
                self.assertIn("installed, every 15 minutes", self.cli("install", "--schedule"))
                job = plistlib.loads(self.plist.read_bytes())
                self.assertEqual((job["Label"], job["StartInterval"]), (self.label, 900))
                self.assertEqual(job["ProgramArguments"][2:], ["watch", "--account", "acct-a"])
                self.assertEqual(job["WorkingDirectory"], str(self.root / "hm"))
                self.assertEqual({job["EnvironmentVariables"][k] for k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED",
                                                                           "OUTLOOK_RIG_SCHEDULED")}, {"1"})
                self.assertNotIn("OUTLOOK_RIG_API", job["EnvironmentVariables"])
                self.assertEqual(job["StandardOutPath"], str(self.custody.path("watch.log")))
                self.assertEqual(self.custody.path("watch.log").stat().st_mode & 0o777, 0o600)
                self.assertEqual(self.launch.cwd, str(self.root / "hm"))
                self.assertIn("identical loaded watch job kept", self.cli("install", "--schedule"))
                self.assertIn("ok    watch job loaded", self.cli("install", "--schedule", "--check"))
                # The installer's PATH override and python are gone from this shell: the installed job is no drift.
                with patch.dict(os.environ), patch.object(sys, "executable", str(python)):
                    del os.environ["OUTLOOK_RIG_JOB_PATH"]
                    self.assertIn("acct-a: watch job loaded", self.cli("check"))
                if system == "Linux":
                    self.launch.timer = "inactive"
                    self.assertIn("missing, inactive or differs", self.cli("check", code=1))
                    self.launch.timer = "active"
                self.assertIn("ok    watch job removed", self.cli("install", "--unschedule"))
                self.assertIn("ok    no watch job was installed", self.cli("install", "--unschedule"))
                self.assertFalse(self.plist.exists() or self.launch.jobs)
                self.assertIn("owed  acct-a: watch job missing", self.cli("check", code=1))

    def test_flags_attendance_and_guards_refuse_before_any_change(self):
        for flags in ((), ("--schedule", "--unschedule"), ("--check", "--dry-run"), ("--unschedule", "--check")):
            self.assertIn("choose --schedule", self.cli("install", *flags, code=1))
        for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "OUTLOOK_RIG_SCHEDULED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
            for verb in ("--schedule", "--unschedule"):
                with patch.dict(os.environ, {marker: "1"}):
                    self.assertIn("unattended caller", self.cli("install", verb, code=1))
        with patch.object(c, "caller_scope", return_value=c.Caller("open:", attended=False, reg={})):
            self.assertIn("unattended caller", self.cli("install", "--schedule", code=1))
        self.launch.fail["guard"] = 1
        self.assertIn("jobguard refused", self.cli("install", "--schedule", code=1))
        self.launch.fail.clear()
        with patch.object(w, "_same_tool", return_value=False):
            self.assertIn("land this branch before installing", self.cli("install", "--schedule", code=1))
            self.assertIn("main checkout differs", self.cli("install", "--dry-run"))
        self.launch.fail["auth"] = 1
        self.assertIn("job logbook auth", self.cli("install", "--schedule", code=1))
        self.launch.fail.clear()
        for bad in ("", "a/b\nc/d\n", "no-slash\n"):
            (self.cfg / "helm/logbook-repo").write_text(bad)
            self.assertIn("helm/logbook-repo", self.cli("install", "--schedule", code=1))
        self.assertFalse(self.plist.exists() or self.launch.jobs)

    def test_a_failed_dry_run_stops_the_install_and_prints_the_cursors_whole_path(self):
        self.cli("watch")
        self.custody.write("cursor.json", dict(self.custody.read("cursor.json"), host="node-b"))
        text = self.cli("install", "--schedule", code=1)
        self.assertIn(str(self.custody.path("cursor.json")), text)
        self.assertIn("dry run failed under the job's environment", text)
        self.assertIn(str(self.custody.path("cursor.json")), self.cli("check", code=1))
        self.assertFalse(self.plist.exists())

    def test_the_dry_child_is_a_real_process_under_the_jobs_environment(self):
        self.stack.enter_context(patch.object(w, "_run", self.real_run))
        job = w._job_definition(c, self.caller_now(), c.load_book(reg={}), self.acct, self.custody)
        # A real child has no stand-in: with no client file it refuses before it asks any provider.
        client = self.custody.path("client.json")
        saved = client.read_bytes()
        client.unlink()
        before = self.output.tell()
        self.assertRaisesRegex(o.Refused, "dry run failed", w._dry_child, job, False)
        text = self.output.getvalue()[before:]
        self.assertRegex(text, r"outlook-rig: (client\.json|cursor|refused|the account)")
        self.assertNotIn("configuration or provider unavailable", text)
        client.write_bytes(saved)

    real_run = staticmethod(w._run)

    def test_the_dry_run_proves_the_tool_the_job_runs(self):
        for same, tool in ((True, w._main_tool()), (False, w._here())):
            with patch.object(w, "_same_tool", return_value=same):
                self.cli("install", "--dry-run")
            argv = next(argv for argv, _ in reversed(self.launch.calls) if argv[-1] == "--dry-run")
            self.assertEqual(argv[1], str(tool))

    def test_the_job_folder_follows_the_accounts_scope(self):
        reg = dict(repos={"boat": {}}, scopes={"family": dict(repos=["boat"])})
        boat = self.root / "hm/projects/boat"
        boat.mkdir(parents=True)
        caller = c.Caller("open:family", attended=True, reg=reg)
        book = c.load_book(reg=reg)
        self.assertEqual(w._job_folder(c, caller, book, dict(self.acct)), self.root / "hm")
        self.assertEqual(w._job_folder(c, caller, book, dict(self.acct, scopes=["family"])), boat)
        self.assertRaisesRegex(o.Refused, "checkout is missing", w._job_folder, c, caller, book, dict(self.acct, scopes=["none"]))

    def test_replacement_failures_restore_the_previous_job(self):
        self.cli("install", "--schedule")
        before = self.plist.read_bytes()
        changed = patch.dict(os.environ, OUTLOOK_RIG_JOB_PATH=os.environ["OUTLOOK_RIG_JOB_PATH"] + ":/sbin")
        for fail in (dict(bootstrap=[1, 1]), dict(bootstrap=["timeout"]), dict(bootout=["timeout"]), dict(bootout=[1])):
            with self.subTest(fail), changed:
                self.launch.fail = {k: list(v) for k, v in fail.items()}
                self.assertIn("previous job restored", self.cli("install", "--schedule", code=1))
                self.assertEqual(self.plist.read_bytes(), before)
                self.assertEqual(list(self.launch.jobs), [self.label])
        with changed:
            self.launch.fail = dict(bootstrap=[1, 1, 1, 1])
            self.assertIn("rollback could not be verified", self.cli("install", "--schedule", code=1))
            self.launch.fail, self.launch.jobs = {}, {self.label: str(self.plist)}
            self.launch.linger = 2  # a bootout that succeeds leaves the job registered a while
            self.assertIn("installed", self.cli("install", "--schedule"))
            self.launch.linger, self.launch.pending = 99, None
        self.assertIn("did not unload", self.cli("install", "--unschedule", code=1))
        self.assertTrue(self.plist.exists())

    def test_a_keypress_during_the_swap_restores_the_previous_job(self):
        self.cli("install", "--schedule")
        before = self.plist.read_bytes()
        real, calls = w._wait_unloaded, []

        def pressed(lc, target):
            calls.append(target)
            if len(calls) == 1:
                raise KeyboardInterrupt
            real(lc, target)

        with patch.dict(os.environ, OUTLOOK_RIG_JOB_PATH=os.environ["OUTLOOK_RIG_JOB_PATH"] + ":/sbin"):
            with patch.object(w, "_wait_unloaded", side_effect=pressed):
                self.assertRaises(KeyboardInterrupt, o.main, ["install", "--schedule", "--account", "acct-a"])
        self.assertIn("replacement stopped; previous job restored", self.output.getvalue())
        self.assertEqual(self.plist.read_bytes(), before)
        self.assertEqual(list(self.launch.jobs), [self.label])

    def test_a_first_install_that_fails_leaves_nothing_and_a_running_pass_is_left_alone(self):
        self.launch.fail = dict(bootstrap=["timeout"])
        self.assertIn("previous unloaded state restored", self.cli("install", "--schedule", code=1))
        self.assertFalse(self.plist.exists() or self.launch.jobs)
        self.cli("install", "--schedule")
        before = self.plist.read_bytes()
        with patch.dict(os.environ, OUTLOOK_RIG_JOB_PATH=os.environ["OUTLOOK_RIG_JOB_PATH"] + ":/sbin"):
            self.launch.running = True
            self.assertIn("watch job is running", self.cli("install", "--schedule", code=1))
            self.launch.running = False
            with open(self.custody.path("watch.lock"), "r+") as held:
                fcntl.flock(held, fcntl.LOCK_EX)
                # The dry child meets the lock first, and says so.
                self.assertIn("holds the account's watch.lock", self.cli("install", "--schedule", code=1))
        self.assertEqual(self.plist.read_bytes(), before)
        self.plist.chmod(0o644)
        self.assertIn("plist custody failed", self.cli("install", "--schedule", code=1))
        self.plist.chmod(0o600)
        self.plist.write_bytes(b"<plist><dict><key>")
        self.assertIn("does not read", self.cli("check", code=1))

    def test_unschedule_finds_the_job_of_an_account_that_left_the_book(self):
        self.cli("install", "--schedule")
        held = self.book["accounts"]
        self.book["accounts"] = [dict(held[0], scopes=["none"], rig="nosuch")]  # a closed entry still holds the id
        self.write_book()
        self.cli("install", "--unschedule", "--account", "acct-a", code=1)
        self.assertTrue(self.plist.exists())
        self.book["accounts"] = []
        self.write_book()
        self.assertIn("no such account", self.cli("install", "--unschedule", "--account", "acct-b", code=1))
        with patch.dict(os.environ, CLAUDE_UNATTENDED="1"):
            self.assertIn("unattended caller", self.cli("install", "--unschedule", "--account", "acct-a", code=1))
        twin = plistlib.loads(self.plist.read_bytes())
        twin["Label"] = "dev.regatta.outlook-rig.watch.twin"
        other = self.plist.with_name(twin["Label"] + ".plist")
        other.write_bytes(plistlib.dumps(twin))
        other.chmod(0o600)
        self.assertIn("2 watch jobs name this account", self.cli("install", "--unschedule", "--account", "acct-a", code=1))
        other.unlink()
        self.assertIn("no longer in the book removed", self.cli("install", "--unschedule", "--account", "acct-a"))
        self.assertFalse(self.plist.exists() or self.launch.jobs)

    def test_another_accounts_unreadable_plist_blocks_no_removal(self):
        name = "dev.regatta.outlook-rig.watch.other.plist"
        for gone in (False, True):
            self.cli("install", "--schedule")
            other = self.plist.with_name(name)
            other.write_bytes(self.plist.read_bytes())
            other.chmod(0o644)
            if gone:
                self.book["accounts"] = []
                self.write_book()
                self.assertIn(f"owed  {name} does not read", self.cli("install", "--unschedule", "--account", "acct-b", code=1))
            text = self.cli("install", "--unschedule", "--account", "acct-a", code=1)
            self.assertIn("no longer in the book removed" if gone else "ok    watch job removed", text)
            self.assertIn(f"owed  {name} does not read", text)
            self.assertNotIn("FAIL", text)
            self.assertFalse(self.plist.exists() or self.launch.jobs)
            other.unlink()

    def test_unschedule_leaves_a_running_pass_alone(self):
        self.cli("install", "--schedule")
        self.launch.running = True
        self.assertIn("unschedule it after the pass ends", self.cli("install", "--unschedule", code=1))
        self.assertTrue(self.plist.exists() and self.launch.jobs)
        self.launch.running = False
        with open(self.custody.path("watch.lock"), "w") as held:  # a pass that starts now holds it
            self.custody.path("watch.lock").chmod(0o600)
            fcntl.flock(held, fcntl.LOCK_EX)
            self.assertIn("holds the account's watch.lock", self.cli("install", "--unschedule", code=1))
        self.assertTrue(self.plist.exists() and self.launch.jobs)
        self.assertIn("ok    watch job removed", self.cli("install", "--unschedule"))

    def test_a_launcher_that_does_not_answer_proves_no_job_gone(self):
        self.cli("install", "--schedule")
        for verb in ("--unschedule", "--schedule"):
            self.launch.fail = dict(print=[113])
            with patch.dict(os.environ, OUTLOOK_RIG_JOB_PATH=os.environ["OUTLOOK_RIG_JOB_PATH"] + ":/sbin"):
                self.assertIn("did not say whether", self.cli("install", verb, code=1))
            self.assertTrue(self.plist.exists() and self.launch.jobs)
        with patch.object(w.time, "sleep"):
            self.launch.fail = dict(print=[0, 113, 113])  # nor does silence after the bootout: it is asked again
            self.assertIn("ok    watch job removed", self.cli("install", "--unschedule"))
        self.assertFalse(self.plist.exists() or self.launch.jobs)

    def test_check_names_a_job_left_on_a_host_that_no_longer_watches(self):
        self.cli("install", "--schedule")
        self.book["accounts"][0]["watch"] = "node-b"
        self.write_book()
        line = "owed  acct-a: a watch job stands here"
        self.assertIn(line, self.cli("check", code=1))
        token = self.custody.path("token.json")
        saved = token.read_bytes()
        token.unlink()  # signed out here since
        self.assertIn(line, self.cli("check", code=1))
        self.custody.write_text("token.json", saved.decode())
        self.assertIn("ok    watch job removed", self.cli("install", "--unschedule"))
        self.assertNotIn("watch job", self.cli("check"))

    def test_check_names_a_loaded_job_whose_passes_fail(self):
        self.cli("install", "--schedule")
        line = "owed  acct-a: watch job loaded, but no pass has finished for"
        self.assertIn("ok    acct-a: watch job loaded", self.cli("check"))  # installed just now: its first pass is due
        os.utime(self.plist, (time.time() - 3 * 3600,) * 2)
        self.assertIn(line + " 3.0 hours", self.cli("check", code=1))
        self.cli("watch")
        self.assertIn("ok    acct-a: watch job loaded", self.cli("check"))
        doc = self.custody.read("cursor.json")
        self.custody.write("cursor.json", dict(doc, since=doc["since"] - 72 * 3600, at=doc["at"] - 72 * 3600))
        self.provider.dead = {INBOX: ("since", (410, None))}
        self.assertIn(line + " 72.0 hours; watch --dry-run --account acct-a gives the reason", self.cli("check", code=1))
        self.assertIn("no longer honours the cursor", self.cli("watch", "--dry-run", code=2))
        self.cli("install", "--unschedule")
        self.provider.dead = {}
        self.cli("install", "--schedule")  # over the old cursor: its first pass is due, not late
        self.assertIn("ok    acct-a: watch job loaded", self.cli("check"))

    def test_check_names_the_log_of_a_pass_that_fails_as_it_writes(self):
        self.cli("install", "--schedule")
        self.cli("watch")
        doc = self.custody.read("cursor.json")
        self.custody.write("cursor.json", dict(doc, since=doc["since"] - 3 * 3600, at=doc["at"] - 3 * 3600))
        os.utime(self.plist, (time.time() - 3 * 3600,) * 2)
        self.arrive(1, sent=True, to=[ADDRESS])
        with patch.object(w, "_inbox_io", side_effect=lambda notes, *, write: ([], "the ideas inbox did not answer" if write else "")):
            self.cli("watch", code=2)
            self.assertIn("cursor kept", self.cli("watch", "--dry-run"))
        self.assertIn(f"/{self.key}/watch.log", self.cli("check", code=1))

    def test_an_install_leaves_an_interpreter_that_no_longer_runs(self):
        self.cli("install", "--schedule")
        broken = self.root / "broken-python"
        broken.write_text("#!/bin/sh\nexit 134\n")
        broken.chmod(0o755)
        doc = plistlib.loads(self.plist.read_bytes())
        doc["ProgramArguments"][0] = str(broken)
        w._write_plist(self.plist, plistlib.dumps(doc))
        self.assertIn("missing, inactive or differs", self.cli("check", code=1))
        self.assertIn("installed, every 15 minutes", self.cli("install", "--schedule"))
        self.assertEqual(plistlib.loads(self.plist.read_bytes())["ProgramArguments"][0], sys.executable)
        self.assertIn("ok    acct-a: watch job loaded", self.cli("check"))

    def test_a_plugins_job_is_no_drift_to_a_check_from_another_login_dir(self):
        first, second = str(self.root / "login-a"), str(self.root / "login-b")
        with patch.object(w, "_checkout", return_value=False):
            with patch.dict(os.environ, CLAUDE_CONFIG_DIR=first):
                self.cli("install", "--schedule")
            for elsewhere in ({}, dict(CLAUDE_CONFIG_DIR=second, REGATTA_HOME=second)):
                with patch.dict(os.environ, elsewhere):
                    self.assertIn("ok    acct-a: watch job loaded", self.cli("check"))
                    self.assertIn("ok    watch job loaded", self.cli("install", "--schedule", "--check"))
            with patch.dict(os.environ, CLAUDE_CONFIG_DIR=second):  # an install takes the dir it is run from
                self.cli("install", "--schedule")
            self.assertEqual(plistlib.loads(self.plist.read_bytes())["EnvironmentVariables"]["CLAUDE_CONFIG_DIR"], second)

    def test_unschedule_works_where_the_host_is_no_longer_a_berth(self):
        anchor, caller, _ = self.private_account()
        path = anchor / ".regatta/comms.json"
        doc = json.loads(path.read_text())
        doc["accounts"][0]["watch"] = "node-a"
        path.write_text(json.dumps(doc))
        ask = ("--account", "private-box")
        with patch.object(c, "caller_scope", side_effect=lambda **_: c.Caller(
                "conf:qz-private", attended=os.environ.get("CLAUDE_UNATTENDED") != "1", terminal=True, reg=caller.reg)):
            self.cli("install", "--schedule", *ask)
            self.assertEqual(len(self.launch.jobs), 1)
            caller.reg["scopes"]["qz-private"]["berths"] = ["node-b"]
            self.assertIn("no berth", self.cli("install", "--schedule", *ask, code=1))
            line = "owed  private-box: a watch job stands here, but "
            self.assertIn(line + "this host is no berth of the account's scope", self.cli("check", code=1))
            shutil.rmtree(anchor / ".regatta/comms-state")  # cleared, as check's custody line asks
            self.assertIn(line + "this host is no berth", self.cli("check", code=1))
            doc["accounts"][0]["watch"] = "node-b"
            path.write_text(json.dumps(doc))
            self.assertIn(line + "this is not the account's watch host", self.cli("check", code=1))
            self.assertIn("ok    watch job removed", self.cli("install", "--unschedule", *ask))
        self.assertEqual(self.launch.jobs, {})
        self.assertEqual(list(self.plist.parent.glob("*.plist")), [])

    def test_unschedule_finds_the_job_an_account_left_under_its_old_label(self):
        self.cli("install", "--schedule")
        anchor, caller, _ = self.private_account()
        path = anchor / ".regatta/comms.json"
        moved = dict(self.book["accounts"][0], scopes=["qz-private"])
        del moved["ideas"]
        path.write_text(json.dumps(dict(json.loads(path.read_text()), accounts=[moved])))

        def scoped(**_):
            return c.Caller("conf:qz-private", attended=True, terminal=True, reg=caller.reg)

        held = self.book["accounts"]
        self.book["accounts"] = []
        self.write_book()
        with patch.object(c, "caller_scope", side_effect=scoped):
            self.assertIn("owed  acct-a: a watch job stands under the label this account had before", self.cli("check", code=1))
            self.assertIn("run install --unschedule, then --schedule",
                          self.cli("install", "--schedule", "--account", "acct-a", code=1))
        self.assertEqual(list(self.launch.jobs), [self.label])
        for accounts, code, left in (([dict(held[0], rig="nosuch")], 1, 1), ([], 0, 0)):  # an id still held elsewhere: not its job
            self.book["accounts"] = accounts
            self.write_book()
            with patch.object(c, "caller_scope", side_effect=scoped):
                text = self.cli("install", "--unschedule", "--account", "acct-a", code=code)
            self.assertIn("ok    watch job removed" if not left else "owed  the shared book holds this id too", text)
            self.assertEqual(len(self.launch.jobs), left)
        self.assertFalse(self.plist.exists())

    def test_a_failed_standing_pass_files_one_issue_that_names_no_account(self):
        self.cli("watch")
        self.provider.dead = {INBOX: ("since", (410, None))}
        path = os.environ["OUTLOOK_RIG_JOB_PATH"]
        self.cli("watch", code=2)
        self.assertEqual(self.launch.issues, [])  # a session's own failure is its own to read
        with patch.dict(os.environ, OUTLOOK_RIG_SCHEDULED="1", PATH=path):
            self.cli("watch", code=2)
            self.cli("watch", code=2)
            self.assertEqual(len(self.launch.issues), 1)
            title, body = self.launch.issues[0].split("|")
            self.assertEqual(title, "outlook-rig watch failed")
            self.assertNotIn("acct-a", body)
            self.assertIn("(exit 2)", body)
            self.assertFalse(self.launch.locked)
            self.launch.issues, self.launch.fail = [], dict(create=1)
            self.assertIn("could not report", self.cli("watch", code=2))
            self.assertTrue(self.launch.locked)  # GitHub may have made it: an owner reconciles, nobody steals the lock
            self.launch.fail = {}
            self.assertIn("could not report", self.cli("watch", code=2))
            self.assertEqual(self.launch.issues, [])
            self.launch.locked = False
            with patch.object(o, "load_comms", side_effect=o.Refused("comms API must be 1")):
                self.cli("watch", code=2)
            self.assertEqual(len(self.launch.issues), 1)
            self.launch.issues = []
            with patch.object(o, "run", side_effect=KeyError("x")):
                self.assertRaises(KeyError, o.main, ["watch"])
            self.assertEqual(len(self.launch.issues), 1)

    def test_the_main_checkouts_tool_is_found_from_a_linked_worktree(self):
        repo = self.root / "repo"
        tool = repo / "modules/outlook-rig/bin/outlook-rig"
        tool.parent.mkdir(parents=True)
        tool.write_text("x")
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"], ["worktree", "add", "-q", str(self.root / "tree")]):
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
        for top in (repo, self.root / "tree"):
            with patch.object(w, "_here", return_value=top / "modules/outlook-rig/bin/outlook-rig"):
                self.assertEqual(w._main_tool(), tool)
        plugin = self.root / "cache/a/b/outlook-rig/bin/outlook-rig"
        plugin.parent.mkdir(parents=True)
        with patch.object(w, "_here", return_value=tool), patch.object(w.subprocess, "run", side_effect=OSError):
            self.assertRaisesRegex(o.Refused, "main checkout could not be found", w._main_tool)
        with patch.object(w, "_here", return_value=plugin), patch.dict(os.environ, REGATTA_HOME="/x", CLAUDE_CONFIG_DIR="/y"):
            self.assertEqual(w._main_tool(), plugin)
            self.assertEqual([w._job_env(c)[k] for k in ("REGATTA_HOME", "CLAUDE_CONFIG_DIR")], ["/x", "/y"])
        self.assertNotIn("REGATTA_HOME", w._job_env(c))

    def test_the_real_linux_shim_runs_a_timer_from_the_rigs_plist(self):
        ctl, units, timer = self.root / "ctl", self.root / "units", self.root / "hm/timer-state"
        ctl.write_text(SYSTEMCTL.replace("@PYTHON@", sys.executable))
        ctl.chmod(0o700)
        self.launch.shim = self.real_run
        env = dict(OUTLOOK_RIG_LAUNCHCTL=str(base.ROOT / "modules/wharf-runs/bin/systemd-launchctl"),
                   SYSTEMD_LAUNCHCTL_SYSTEMCTL=str(ctl), SYSTEMD_LAUNCHCTL_UNITS=str(units))
        with patch.dict(os.environ, env), patch.object(w.platform, "system", return_value="Linux"):
            self.cli("install", "--schedule")
            self.assertIn("watch job loaded", self.cli("check"))
            timer.write_text("inactive")
            self.cli("check", code=1)
            self.cli("install", "--schedule", "--check", code=1)
            self.cli("install", "--schedule")
            self.assertEqual(timer.read_text(), "active")
            mute = self.root / "hm/mute"
            mute.touch()  # a systemctl that does not answer proves no job gone
            self.assertIn("did not say whether", self.cli("install", "--unschedule", code=1))
            self.assertTrue(self.plist.exists())
            mute.unlink()
        service = next(units.glob("*.service")).read_text()
        self.assertIn("OnUnitActiveSec=900", next(units.glob("*.timer")).read_text())
        self.assertIn("WorkingDirectory=" + str(self.root / "hm"), service)
        self.assertIn("REGATTA_UNATTENDED=1", service)


if __name__ == "__main__":
    unittest.main()

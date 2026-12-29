"""By hand (idea-start S28): what `helm inbox` lists and what a person may close, on test_backlog_course's fixture (a real
Course state, a second host whose ssh is a stand-in), with a real inbox, a real action log and a stand-in room."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import backlog_answer_cases as answer_cases
import backlog_board as board
import backlog_course as c
import backlog_rows as rows
import board_inbox as inbox
import board_input
import board_room
import board_settle as settle
import durable

SECRET = "zebra words"
SPACE = "space-s28-room"
MARKS = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_LABEL", "DISPATCH_DEPTH", "DISPATCH_SHIP",
         "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "SKIPPER_SCOPE")


class Room:
    """The room's events by number, all on one page, as the live server answers."""
    def __init__(self, *seqs):
        self.seqs = seqs

    def call(self, name, args):
        page = [{"seq": n, "at": "2026-12-26T00:00:00Z", "name": "_applied", "data": {}, "from": {"name": "Sam"}} for n in self.seqs if n > args["after"]]
        return {"events": page, "next_after": max([args["after"]] + [e["seq"] for e in page])}


def cases(course, writer):
    class Settle(unittest.TestCase):
        setUpClass = classmethod(course.setUpClass.__func__)
        tearDownClass = classmethod(course.tearDownClass.__func__)
        entry, send, file, two_hosts = writer.entry, writer.send, writer.file, writer.two_hosts

        def setUp(self):
            course.setUp(self)
            self.i, row = self.idea_page()
            self.d, self.doc = row["id"], self.entry("D1")["doc"]
            self.log, self.cache, self.room = self.root / "board/actions.jsonl", self.root / "board-cache", Room()
            self.log.parent.mkdir()
            self.cache.mkdir()
            env = {k: v for k, v in os.environ.items() if k not in MARKS}
            held = patch.dict(os.environ, dict(env, HELM_ACTIONS_FILE=str(self.log), PLAN_CACHE_DIR=str(self.cache),
                                               CLAUDE_CODE_SESSION_ATTENDED="1", CLAUDE_CODE_SESSION_ID="s-1"), clear=True)
            held.start()
            self.addCleanup(held.stop)

        def two(self):
            """The number of a second idea's question."""
            two = dict(self.i, key="note-%012x" % 7, identity=c.ideas.identity("pool/two.md"))
            rows.transition(self.state, two["identity"], dict(event="propose", at=self.now, revision=rows.revision(two)))
            c.save(self.state)
            return self.idea_row(two)["offer"]

        def presses(self, *lines):
            """LINES (an action, or a line's own bytes) in this host's log, taken into the inbox: the new ids."""
            with self.log.open("ab") as f:
                f.write(b"".join(x if isinstance(x, bytes) else json.dumps(x).encode() + b"\n" for x in lines))
            return board_input.take_logs(self.log, owner_seen=lambda _: True)["taken"]

        def act(self, item, ident="e1", text="hold", **over):
            return dict({"id": ident, "kind": "answer", "key": "%s#%s" % (self.doc, item), "text": text, "road": "board (signed)"}, **over)

        def helm(self, *args, mcp=None):
            """(exit code, what it printed) of `helm inbox ARGS`."""
            p = argparse.ArgumentParser()
            p.add_argument("--json", action="store_true")
            p.add_argument("--settle")
            p.add_argument("--why")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), \
                    patch.object(settle.board_room.time, "time", side_effect=c.time.time), \
                    patch("helm_render._mcp", side_effect=lambda *_: self.room if mcp is None else mcp()):
                code = settle.command(p.parse_args(args))
            self.assertNotIn("zebra", out.getvalue())
            return code, out.getvalue()

        def close(self, key, why="read by me", **kw):
            return self.helm("--settle", key, "--why", why, **kw)

        def refused(self, key, code=3, words="", **kw):
            before = inbox.path(self.log).read_bytes()
            got, said = self.close(key, **kw)
            self.assertEqual((got, inbox.path(self.log).read_bytes()), (code, before), said)
            self.assertIn(words, said)

        def closed(self, key, **kw):
            self.assertEqual(self.close(key, **kw)[0], 0)
            s = inbox.load(self.log)
            self.assertNotIn(key, s["work"])
            return s["done"][key]

        def test_only_a_person_settles(self):
            key, = self.presses(self.act("D999"))
            for name, value in [(m, "1") for m in MARKS] + [("CLAUDE_CODE_SESSION_ATTENDED", "0")]:
                with self.subTest(name=name), patch.dict(os.environ, {name: value}), \
                        patch.object(board, "stands", side_effect=AssertionError("the writer was asked")):
                    self.refused(key, words="attended")
            os.environ.pop("CLAUDE_CODE_SESSION_ATTENDED")
            with patch("sys.stdin", io.StringIO()):   # a cron job carries no marker
                self.refused(key, words="attended")
            os.environ["CLAUDE_CODE_SESSION_ATTENDED"] = "1"
            for why in ("", " ", "two\nlines", "x" * 301):
                self.refused(key, why=why, words="--why")
            self.assertEqual(self.helm("--settle", key)[0], 3)
            self.closed(key)

        def test_a_list_writes_nothing_and_shows_no_word(self):
            keys = self.presses(self.act("D999", "a", SECRET), self.act(self.d, "b", SECRET), self.act(self.d, "a", SECRET + " too"),
                                self.act("D999", SECRET, SECRET), b'{"text": "' + SECRET.encode() + b'\n')
            self.assertEqual(len(keys), 5)
            self.room = Room(3)
            (self.cache / "overview-space.txt").write_text(SPACE)
            board_room.take_room(self.log, self.cache, lambda: self.room)

            def files():
                return {p: p.read_bytes() for d in (self.log.parent, self.cache, c.state_path().parent) for p in Path(d).rglob("*") if p.is_file()}
            before = files()
            code, said = self.helm("--json")
            got = json.loads(said)
            self.assertEqual((code, got["waiting"], got["writer"]), (0, 1, True))
            self.assertEqual([(r["source"], r["at"], r["reason"], r["next"]) for r in got["records"]], [
                (w["source"], w["at"], why, settle.NEXT[n]) for why, n, w in (
                    (why, n, inbox.load(self.log)["work"][k]) for k, why, n in (
                        (keys[0], "unassigned", "unassigned"), (keys[2], "id_conflict", "open"), (keys[3], "invalid_id", "unassigned"),
                        (keys[4], "corrupt_line", "open"), ("pos:room:%s:2:0" % SPACE, "room_gap", "gap")))])
            self.assertEqual(got["records"][-1]["pos"], {"first": 1, "last": 2, "slot": 0})
            self.assertIn("position 1 to 2", self.helm()[1])
            with patch.object(board, "stands", return_value=(None, [])):   # listed all the same
                self.assertEqual([len(json.loads(self.helm("--json")[1])["records"]), self.helm()[0]], [6, 0])
                self.assertIn("\n6 outstanding, not checked", self.helm()[1])
            self.assertEqual(files(), before)

        def test_a_lost_range_of_the_room_is_closed_and_a_later_one_is_a_new_record(self):
            (self.cache / "overview-space.txt").write_text(SPACE)

            def drain(*seqs):
                self.room = Room(*seqs)
                r = board_room.take_room(self.log, self.cache, lambda: self.room)
                return r["ok"], r["unresolved"]
            key = "pos:room:%s:3:0" % SPACE
            self.assertEqual(drain(4, 5), (False, [key]))
            self.refused(key, 4, "does not read", mcp=lambda: None)
            with patch.object(board, "stands", return_value=(None, [])):
                self.refused(key, 4, "backlog host")
            pin = self.cache / "overview-space.txt"
            pin.unlink()   # a purged cache: the room is not read, and it may show the range again
            self.refused(key, 4, "put the pin")
            pin.write_text(SPACE)
            self.room = Room(3, 4, 5)
            self.refused(key, words="shows an event")
            for seqs in ((), (4,)):   # an empty answer, and a reset no drain has read
                self.room = Room(*seqs)
                self.refused(key, 4, "proves nothing")
            self.room = Room(4, 5)
            row = self.closed(key, why="nothing was pressed then")
            self.assertEqual((row["outcome"], row["why"], row["range"], row["by"].split(", ")[1]),
                             ("by hand", "nothing was pressed then", [1, 3], "session s-1"))
            self.assertAlmostEqual(row["ended"], c.time.time(), delta=60)
            self.assertEqual(drain(4, 5), (True, []))
            later = "pos:room:%s:7:0" % SPACE
            self.assertEqual(drain(4, 5, 8), (False, [later]))
            self.room = Room(8, 9)   # the older events aged out
            self.assertEqual(self.closed(later)["range"], [6, 7])
            old, _ = "pos:room:%s:9:0" % SPACE, self.assertEqual(drain(1, 2)[0], False)   # the room was reset
            self.room = Room(9)   # another room by now: its number 9 is no event of the closed one
            self.assertEqual(self.closed(old)["range"], [9, None])
            self.assertEqual(drain(1, 2), (True, []))

        def test_an_answer_whose_number_names_nothing_is_closed_and_a_known_one_is_the_drains(self):
            away = dict(self.act(self.d, "e2"), key="demo@claude/x/2026-01-01-backlog:%s#%s" % (c.DOC, self.d))
            lost, other, known = self.presses(self.act("D999"), away, self.act(self.d, "e3"))
            saved = self.file()
            self.assertEqual(self.closed(lost)["range"], [inbox.load(self.log)["done"][lost]["at"]] * 2)
            whole = c.state_path().read_bytes()
            marker = c.initialized()
            c.state_path().unlink()
            marker.unlink()   # the role moved here before the state did: an empty state knows no number
            self.refused(other, 4, "backlog host")
            c.state_path().write_bytes(whole)
            marker.touch()
            self.closed(other)
            self.refused(known, words="next drain")
            self.send(self.d, "hold", "e3")
            self.refused(known, words="next drain")
            self.assertNotEqual(self.file(), saved, "the drain's own stop, and no other write")
            self.refused("ev:none", words="no such record")

        def test_a_conflict_waits_for_a_stop_on_each_idea_it_names(self):
            two = self.two()
            first, one = self.presses(self.act(self.d, "x", "A"), self.act(self.d, "x", "kill"))
            both, = self.presses(self.act(two, "x", "hold"))
            mine, second = "`helm backlog hold %s`" % self.i["key"], "`helm backlog hold note-%012x`" % 7
            self.refused(one, words=": %s\n" % mine)
            self.refused(both, words=": %s\n" % ", ".join((second, mine)))
            rows.transition(self.state, self.i["identity"], dict(event="published", at=self.now - 8 * rows.DAY, offer=self.d))
            rows.transition(self.state, self.i["identity"], dict(event="stop", kind="unanswered", at=self.now, id="silence"))
            c.save(self.state)
            self.refused(one, words=mine)   # its silence is no stop of the owner's
            self.assertEqual(self.send(self.d, "hold", "s"), "applied")
            self.closed(one)
            self.refused(both, words=": %s\n" % second)
            self.assertEqual(self.send(two, "kill", "t"), "applied")
            saved = self.file()
            self.closed(both)
            self.assertEqual((self.file(), list(inbox.load(self.log)["work"])), (saved, [first]))

        def test_the_words_of_both_inputs_under_one_id_count(self):
            two = self.two()
            keys = self.presses(self.act("D998", "x", "as in " + self.d), self.act("D999", "x", "kill %s too" % two))
            both = sorted((self.i["key"], "note-%012x" % 7))
            self.refused(keys[1], words=": %s\n" % ", ".join("`helm backlog hold %s`" % k for k in both))
            self.closed(keys[0])   # an answer that reads goes by its number
            self.refused(keys[1], words=": `helm backlog hold note-%012x`\n" % 7)
            self.send(two, "hold", "s")
            self.closed(keys[1])

        def test_a_stop_that_waits_for_its_note_counts_and_a_go_there_does_not(self):
            del self.state["ideas"], self.state["numbers"][self.i["key"]]["idea"]
            self.state.update(version=1)
            self.state["words"][self.i["key"]] = dict(word="go", at=self.now, sha=None)
            c.save(self.state)
            key, = self.presses(self.act(self.d, "bad id"))
            self.refused(key, words=self.i["key"])
            self.state["words"][self.i["key"]] = dict(word="hold", at=self.now, sha=None, why="unanswered for seven days")
            c.save(self.state)
            self.refused(key, words=self.i["key"])   # a silence is no stop of the owner's
            self.assertEqual(self.send(self.d, "hold", received=self.now + 1), "kept")
            self.closed(key)

        def test_an_input_that_did_not_read_names_every_number_in_it(self):
            n, key = self.d[1:], self.i["key"]
            for said in ("#D%s\"" % n, "d%s" % n, "D %s" % n, "D-00%s" % n, "a D%s" % n, "backlog.md#%s" % n, "#D999#%s" % n, "D: %s" % n, "D \u2013 %s" % n, "D     %s" % n):
                with self.subTest(said=said):
                    self.assertIn(int(n), settle._numbers(said))
            self.assertEqual(settle._numbers("add12 id 3 D%s1 0xD D" % n), [int(n + "1")])
            self.assertEqual(settle._plain(r"a\nD1 \u0044\u0032 \\u0044\\u0033 \"D4\"").split("\n")[-1], "a D1 D2 D3 \"D4\"")
            self.assertIsNone(settle._plain("\\" * 600 + "D4"))
            two = self.two()
            page, signed = self.doc, {"road": "board (signed)"}

            def save(items, **over):
                return dict({"id": "s", "kind": "save", "doc": page, "items": items}, **signed, **over)
            one = [save({"D " + n: SECRET}), save({n: "kill"}), save({"D0" + n: "kill"}), save([{"item": self.d}]), save({key: "kill"}),
                   self.act(self.d, kind="odd"), dict(self.act("D"), key=page, item=self.d), dict(self.act("D"), key=page, item=int(n)),
                   self.act(n), self.act(key), self.act("D999", "bad id", "not d" + n), self.act("D0" + n, "z"),
                   self.act("D999", "bad id", "as in " + key), self.act("D999", "bad id", page + "#" + n),
                   self.act("D999", "bad id", "C:\\" + key), *(self.act("D999", "bad id", "backlog.md%23" + x) for x in ("D" + n, n)), save(["D999", key], v=1, corrections=0, asked=5)]
            every = [save({"x": "kill"}), save({}, text="kill"), save("all"), self.act(self.d, key="%s%%23%s" % (page, self.d)), self.act("Dx"),
                     dict(self.act(self.d), key=page), dict(self.act(self.d), key=[page]), dict(self.act(self.d, "bad id"), item={"n": 1}),
                     ('{"key": "#%s", "a"\n' % self.d).encode(), ('{"text": "kill", "key": "%s#\n' % page).encode(), b"\xff{#D4\n"]
            # a field, a value or a form it does not know hides no idea behind the question that does read (the first fix round)
            deep, bare = b'{"kind": "answer", "key": "%s#D999", "z": ' % page.encode(), {"4": "kill"}
            every += [deep + b"[" * 1200 + b"]" * 1200 + b"}\n", save(None, answers=bare), save({}, val="kill"), save({}, question=int(n)),
                      dict(self.act("D"), kind="feedback", key=page, id="bad id", answers=bare), save({}, feedback=bare),
                      self.act("%s#D999" % n), dict(self.act("D"), doc=page, key="note-12ab", item="D999"),
                      dict(self.act("D"), doc=page, key=page.replace("/", "%2F") + "%23" + n, item="D999"),
                      save([{"item": "D999", "text": "hold"}, {"item": "", "text": "kill"}]), save(["D999", ""]), save([{"item": "D999", "text": bare}]),
                      *(dict(self.act("D"), doc=page, key=page.replace("docs/backlog/", "docs%2Fbacklog%2F") + x, item="D999") for x in ("%23D4", "%234")),
                      *(dict(self.act("D"), doc=page, key=page + x, item="D999") for x in ("D4", "4.md", "?q=4")), b'"4"\n', b"4\n", b'["4", "kill"]\n',
                      save({}, **{n: ""}), self.act("D999", kind="kill D" + n), self.act("D999", kind="D" + n), save({}, **{"kill " + n: None}), self.act("D999", "bad id", "note-%012x" % 99),
                      save(["D999"], text="kill"), save(["D999"], hash=page + " " + n),
                      ('{"id": "e1", "kind": "answer", "kind": "feedback", "key": "%s", "text": "kill"}\n' % page).encode(),
                      ('{"id": "e1", "kind": "save", "doc": "%s", "text": "kill", "text": "", "items": {}}\n' % page).encode()]
            none = [self.act("D999", "3f2b1c9e-d%sab-4c1d" % n, kind="odd", hash="d%sab12cd" % n, session="D" + n), save({}), save({}, feedback=7), dict(self.act("D"), kind="feedback", key=page, id="bad id"), self.act("D999", "bad id")]
            named, lacks = [], {}
            for lines, want in ((one, [key]), (every, sorted([key, "note-%012x" % 7])), (none, None)):
                for line in lines:
                    got = self.presses(line)
                    self.assertEqual(len(got), 1, line)
                    named += got
                    lacks[got[0]] = want
            for k, want in lacks.items():
                with self.subTest(raw=inbox.load(self.log)["work"][k]["data"]):
                    if want:
                        self.refused(k, words=": %s\n" % ", ".join("`helm backlog hold %s`" % x for x in want))
                    else:
                        self.closed(k)
            self.send(self.d, "hold", "s")
            self.send(two, "hold", "s2")
            for k in [k for k in named if lacks[k]]:
                self.closed(k)

        def test_a_kept_line_names_its_question_as_its_drained_copy_does(self):
            press = self.act(self.d)
            kept = dict(press, road="board (web)", kept_at=1800000000, kept_from="Sam")   # act_drain's marks on a waiting answer
            drained = dict(press, road="board (web)", drained_at=1800000000)
            for line in (kept, drained):
                with self.subTest(line=line):
                    self.assertEqual(settle._named(json.dumps(line)), [["", self.d]])

        def test_a_cut_line_is_read_where_it_stands_and_else_asks_for_every_idea(self):
            two = self.two()
            pad = "p" * board_input.RAW_CAP
            keys = self.presses(self.act(self.d, "bad id", pad), self.act("D9", "y", pad), self.act(self.d, "y", pad + "."))
            hidden, clash = keys[0], keys[2]
            self.assertTrue(all(inbox.load(self.log)["work"][k]["data"]["cut"] for k in (hidden, clash)))
            for key in (hidden, clash):
                self.refused(key, words=": `helm backlog hold %s`\n" % self.i["key"])
            self.send(self.d, "hold", "s")
            self.closed(clash)
            whole = self.log.read_bytes()
            for text in (whole.replace(self.d.encode(), b"D0"), None):
                self.log.write_bytes(text) if text else self.log.unlink()
                self.refused(hidden, words="every idea). On the backlog host first hold or kill: `helm backlog hold note-%012x`\n" % 7)
            rows.transition(self.state, self.i["identity"], dict(event="propose", at=self.now, revision=dict(rows.revision(self.i), key="note-%012x" % 9)))
            c.save(self.state)   # the note was edited, and its old key still has the number's lease
            self.send(two, "hold", "s2")
            self.assertEqual(self.closed(hidden)["range"][0], 1, "a log line's own bytes")

        def test_a_long_line_that_is_no_text_asks_for_every_idea_as_a_short_one_does(self):
            two, pad = self.two(), "p" * (2 * board_input.RAW_CAP)
            for text in ("x", pad):
                line = json.dumps(self.act("D999", "e1", text)).encode().replace(b"docs/", b"docs/\xff") + b"\n"
                key, = self.presses(line)
                self.assertEqual("cut" in inbox.load(self.log)["work"][key]["data"], text == pad)
                self.refused(key, words="every idea")
            self.send(self.d, "hold", "s")
            self.send(two, "hold", "s2")
            self.closed(key)

        def test_a_number_of_any_length_is_listed_and_closed(self):
            key, other = self.presses(self.act("D" + "9" * 4400), self.act("D998", "e2"))
            self.assertEqual([r["next"] for r in json.loads(self.helm("--json")[1])["records"]], ["can be settled"] * 2)
            self.closed(key)
            self.closed(other)
            self.assertEqual([settle._canon(x) for x in ("D0", "D007", "D\u0664", "D10")], ["D0", "D7", "D4", "D10"])

        def test_an_event_kept_whole_is_read_by_its_data(self):
            self.two()
            both = sorted((self.i["key"], "note-%012x" % 7))
            page = {"id": "e", "kind": "answer", "doc": self.doc}
            stamp = "2026-12-26T00:00:00Z"
            for n, (data, want) in enumerate(((self.act(self.d), [self.i["key"]]), (dict(page, item=self.d[1:]), [self.i["key"]]), (page, both),
                                              (dict(page, item="D999", more=1), both), ([page], both), ("4", both), (None, both), ({"kind": "hail", "key": "demo@claude/x/y:docs/other.md"}, None)), 1):
                event = {"seq": n, "at": stamp, "age_ms": 5, "name": 7, "from": {"name": "Sam"}, "data": data}   # as the server sends one
                recs = board_room._records([(n, event)], "room:" + SPACE, lambda _: True)
                key, = board_input.ingest(self.log, "room:" + SPACE, n - 1, n, recs)["taken"]
                with self.subTest(data=data):
                    if want:
                        self.refused(key, words=": %s\n" % ", ".join("`helm backlog hold %s`" % k for k in want))
                    else:
                        self.closed(key)

        def test_a_press_whose_sender_reads_as_another_names_nothing(self):
            def pressed(n, viewer):
                with patch.object(board_input, "default_owner_seen", return_value=None):
                    recs = board_input.classify(self.act(self.d, "v%d" % n), "room", "room:" + SPACE, n, viewer=viewer)
                return board_input.ingest(self.log, "room:" + SPACE, n - 1, n, recs)["taken"][0]
            theirs, mine, nobody = pressed(1, "Pat"), pressed(2, "Sam"), pressed(3, "")
            with patch.object(board_input, "default_owner_seen", side_effect=lambda v: v == "Sam"):   # "" is not the owner's either
                self.closed(theirs)
                self.refused(mine, words=self.i["key"])
                self.refused(nobody, words=self.i["key"])
            with patch.object(board_input, "default_owner_seen", return_value=None):
                self.refused(mine, words=self.i["key"])

        def test_a_second_word_and_a_crash_around_the_write_change_nothing_twice(self):
            key, other = self.presses(self.act("D999"), self.act("D998", "e2"))
            write = durable.write
            with patch.object(durable, "write", side_effect=OSError):
                self.refused(key, 4, "read it again")

            def torn(*a):
                write(*a)
                raise OSError
            with patch.object(durable, "write", side_effect=torn):
                self.assertEqual(self.close(key, "first")[0], 4)
            saved = inbox.path(self.log).read_bytes()
            self.assertEqual(self.close(key, "second"), (0, "settled before; nothing changed\n"))
            self.assertEqual((inbox.path(self.log).read_bytes(), inbox.load(self.log)["done"][key]["why"]), (saved, "first"))
            stands = board.stands

            def meanwhile(asks):   # another session closes it while the writer is asked
                got = stands(asks)
                inbox.replace(self.log, lambda s: inbox.settle(s, other, settle.BY_HAND, 5, {"by": "a", "why": "b", "range": [s["work"][other]["at"]] * 2}))
                return got
            with patch.object(board, "stands", side_effect=meanwhile):
                self.assertEqual(self.close(other), (0, "settled before; nothing changed\n"))
            self.assertEqual(inbox.load(self.log)["done"][other]["by"], "a")
            inbox.path(self.log).write_text("{")
            self.assertEqual([self.close(key)[0], self.helm()[0]], [4, 4])

        def test_the_writer_is_asked_on_its_own_host_and_only_a_whole_answer_counts(self):
            actions = self.log
            self.two_hosts()   # its own `log` is ssh's
            self.log = actions
            key, = self.presses(self.act(self.d, "bad id", SECRET))
            env = {"ASK_SSH": str(self.ssh), "SSH_LOG": str(self.log.parent / "ssh"), "SSH_CONFIG": str(self.common.CONFIG),
                   "SSH_REPOS": str(self.root / "registry.json"), "SSH_ROAD": "up"}

            def laptop(road, do):
                with patch.object(c.helmlib, "_common", return_value=self.core), patch.object(self.core, "CONFIG", self.laptop), \
                        patch.object(self.core, "_host", "laptop"), patch.dict(os.environ, dict(env, SSH_ROAD=road)), \
                        patch.object(board.asklib, "_common", return_value=self.core), patch.object(board.asklib, "peer_hosts", return_value={}):
                    os.environ.pop("PLAN_NO_PEER", None)
                    return do()
            saved = self.file()
            for road, code in (("down", 4), ("lost", 4), ("up", 3)):
                laptop(road, lambda: self.refused(key, code))
            self.assertEqual(self.file(), saved)
            self.send(self.d, "hold", "s")
            with patch.object(self.common, "weekly_host", return_value=("skip", "another host runs it", [])):
                self.assertIsNone(board.standing({"asks": []})["stands"])   # the peer says it is not the writer
            asks = [["", self.d], ["", "D999"]]
            good = board.standing({"asks": asks})
            self.assertEqual((good["stands"], board.stands(asks)), ([["stopped", []], ["unassigned", []]], (["stopped", "unassigned"], [])))
            with patch.object(durable, "sync", side_effect=OSError):   # the stop may not be on disk
                self.assertEqual(board.stands(asks), (None, []))
            for bad in [dict(good, **x) for x in ({"version": True}, {"digest": "0" * 64}, {"stands": None}, {"stands": good["stands"][:1]}, {"more": 1}, *(
                    {"stands": [x, ["other", []]]} for x in ("stopped", ["yes", []], ["open", []], ["open", ["x"]], ["open", "x"], ["stopped", [self.i["key"]]])))] + [[good], 7, None]:
                with self.subTest(bad=bad), patch.object(board.asklib, "peer_ssh", return_value=("hello\n" + json.dumps(bad), None)):
                    self.assertEqual(laptop("up", lambda: board.stands(asks)), (None, []))
            for ask in (None, {}, {"asks": [["", 1]]}, {"asks": [["D1"]]}, {"asks": "x"}):
                self.assertEqual(board.standing(ask), {"version": 1, "digest": None, "stands": None})
            laptop("up", lambda: self.closed(key))
            c.state_path().write_text("{")
            self.assertEqual(board.stands(asks), (None, []))

    for name in answer_cases.BORROWED:
        if name != "setUp":
            setattr(Settle, name, getattr(course, name))
    return Settle

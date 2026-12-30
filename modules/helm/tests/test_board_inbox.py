"""Torn state (idea-start S3): the board's inbox (bin/board_inbox.py) and the general drain's own files. A file that
does not read stops its reader on every pass, stays as it stands, and replays no history once it is restored."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="board-inbox-")
T = Path(SANDBOX.name).resolve()
os.environ.update({"HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT),
                   "CLAUDE_REPOS_JSON": str(T / "repos.json"), "PLANS_DIR": str(T / "plans"), "MEMO_STATE_DIR": str(T / "memo"),
                   "ASK_CACHE_DIR": str(T / "asks"), "PLAN_NO_DEPLOY": "1", "PLAN_NO_GH": "1", "ASK_NO_KEY_FILES": "1"})
for name in ("HELM_ACTIONS_FILE", "HELM_STATE_DIR", "PLAN_CACHE_DIR", "MEMO_SHEEP_MCP"):
    os.environ.pop(name, None)
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_board_inbox.py")
for d in ("config/regatta", "config/helm", "user"):
    (T / d).mkdir(parents=True)
(T / "config/regatta/owner").write_text("Sam\n")
(T / "repos.json").write_text('{"repos": {}, "scopes": {}}')
sys.path.insert(0, str(MODULE / "bin"))
import board_inbox as inbox  # noqa: E402
import helm_render as h  # noqa: E402

NOW = 1_800_000_000
HAND = {"by": "Sam", "why": "read", "range": [5, 5]}


def item(ident, at, **data):
    return {"id": ident, "at": at, "data": dict(data, id=ident)}


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.log = self.dir / "state/actions.jsonl"
        held = patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(self.log)})
        held.start()
        self.addCleanup(held.stop)


class Inbox(Case):
    def setUp(self):
        super().setUp()
        self.p = inbox.path(self.log)

    def take(self, *items, source="log", start=0, end=10):
        return inbox.replace(self.log, lambda s: inbox.take(s, source, start, end, items))

    def refused(self, error, change):
        before = self.p.read_bytes() if self.p.exists() else None
        with self.assertRaises(error):
            inbox.replace(self.log, change)
        self.assertEqual(self.p.read_bytes() if self.p.exists() else None, before)

    def test_work_and_its_position_are_saved_together_and_kept(self):
        self.assertEqual(inbox.load(self.log)["revision"], 0)
        self.assertFalse(self.log.parent.exists(), "a read initializes nothing")
        self.take(item("e1", 4, text="hold"), item("e2", 10, text="go"))
        s = inbox.load(self.log)
        self.assertEqual((s["revision"], s["positions"], sorted(s["work"])), (1, {"log": 10}, ["e1", "e2"]))
        self.assertEqual(self.p.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.take(start=10)["revision"], 1, "a read that finds nothing writes nothing")
        self.assertEqual(self.take(item("r1", 3), source="room:one", end=3)["positions"], {"log": 10, "room:one": 3})

    def test_a_settled_event_loses_its_words_and_is_known_for_good(self):
        self.take(item("e1", 4, text="a private word"))
        inbox.replace(self.log, lambda s: inbox.settle(s, "e1", "applied", NOW))
        self.assertNotIn("private word", self.p.read_text())
        s = inbox.load(self.log)
        self.assertEqual((s["work"], s["done"]["e1"]["outcome"]), ({}, "applied"))
        got = []
        inbox.replace(self.log, lambda s: got.append(inbox.take(s, "log", 10, 20, [item("e1", 14, text="a private word")])))
        self.assertEqual((got, inbox.load(self.log)["work"]), ([[]], {}), "a replay is no new work")
        inbox.replace(self.log, lambda s: got.append(inbox.settle(s, "e1", "applied", NOW + 9)))
        self.assertEqual((got[1], inbox.load(self.log)["done"]["e1"]["ended"]), (False, NOW))
        self.refused(inbox.Refused, lambda s: inbox.settle(s, "e1", "stale", NOW))
        self.refused(inbox.Refused, lambda s: inbox.settle(s, "e9", "applied", NOW))
        self.refused(inbox.Refused, lambda s: inbox.take(s, "log", 20, 30, [item("e1", 24, text="another word")]))

    @staticmethod
    def nested(n):
        """N lists, one in another."""
        v = []
        for _ in range(n - 1):
            v = [v]
        return v

    def test_the_deepest_input_taken_is_settled_from_any_caller(self):
        self.take(item("e1", 4, when=self.nested(inbox.DEPTH - 1)))

        def deeper(n):
            return deeper(n - 1) if n else inbox.replace(self.log, lambda s: inbox.settle(s, "e1", "applied", NOW))
        self.assertIn("e1", deeper(600)["done"])

    def test_a_read_that_does_not_fit_moves_nothing(self):
        self.take(item("e1", 4, text="hold"))
        good = item("e2", 14)
        for source, start, end, items in (
                ("log", 11, 20, [good]), ("log", 0, 20, [good]), ("log", 10, 9, []), ("room", 1, 20, [good]), ("log", 10, True, []),
                ("", 0, 20, [good]), ("log", 10, 20, [good, item("e3", 10)]), ("log", 10, 20, [good, item("e3", 21)]),
                ("log", 10, 20, [good, item("e3", True)]), ("log", 10, 20, [good, item("", 15)]),
                ("log", 10, 20, [good, item("e1", 15, text="go")]), ("log", 10, 20, [good, item("e2", 15, text="go")]),
                ("log", 10, 20, [good, item("e3", 15, when=self.nested(inbox.DEPTH))]), ("log", 10, 20, [good, {"at": 15, "data": {}}]),
                ("log", 10, 20, [good, {"id": "e3", "at": 15}]), ("log", 10, 20, [good, item("e3", 15, when=self.nested(600))]),
                ("log", 10, 20, [good, item("e3", 15, when=float("nan"))]), ("log", 10, 20, [good, {"id": "e3", "at": 15, "data": "hold"}])):
            with self.subTest(source=source, start=start, end=end, items=items[1:]):
                self.refused(inbox.Refused, lambda s: inbox.take(s, source, start, end, items))
        self.assertEqual(self.take(good, good, start=10, end=20)["positions"], {"log": 20})

    def test_no_change_can_drop_work_or_go_back(self):
        self.take(item("e1", 4, text="hold"), item("e2", 5))
        inbox.replace(self.log, lambda s: inbox.settle(s, "e2", "applied", NOW))
        for change in (lambda s: s["work"].clear(), lambda s: s["done"].clear(), lambda s: s["positions"].update(log=9),
                       lambda s: s.update(positions={}, work={}, done={}), lambda s: s["done"]["e2"].update(outcome="stale"),
                       lambda s: s["work"].update(e1=dict(s["work"]["e1"], data={}, digest=inbox.digest({}))),
                       lambda s: s["work"]["e1"].update(data={1: "a", "1": "b"}), lambda s: s["work"]["e1"].update(data={"a": {1, 2}}),
                       lambda s: s.pop("done"), lambda s: s.update(extra=1)):
            self.refused(inbox.Refused, change)
        self.refused(ZeroDivisionError, lambda s: (inbox.take(s, "log", 10, 20, []), 1 / 0))
        self.refused(FileNotFoundError, lambda s: open(self.dir / "nothing"))   # the caller's own error, never Uncertain

    def test_a_torn_or_malformed_inbox_stops_both_passes_and_stays(self):
        self.take(item("e1", 4, text="hold"), item("e2", 5))
        inbox.replace(self.log, lambda s: inbox.settle(s, "e2", "applied", NOW))
        whole, s = self.p.read_bytes(), inbox.load(self.log)

        def bad(**kw):
            return json.dumps(dict(s, **kw)).encode()
        e1, e2 = s["work"]["e1"], s["done"]["e2"]
        for body in (b"", b"{", b"null", b"[]", b"{}", whole[:-20], whole + b"}", b"\xff" + whole,
                     whole.replace(b'"version": 1', b'"version": 1, "version": 1'), bad(version=2), bad(version=True), bad(revision=0),
                     bad(revision=1.0), bad(positions=[]), bad(positions={"log": -1}), bad(positions={"log": 3}), bad(positions={}),
                     bad(work=None), bad(work={"e1": None}), bad(work={"e1": dict(e1, digest="0" * 64)}), bad(work={"e1": dict(e1, at=0)}),
                     bad(work={"e1": dict(e1, source=[])}), bad(work={"e1": dict(e1, extra=1)}), bad(work={"e2": e1}), bad(work={"": e1}),
                     bad(done={"e2": dict(e2, ended=True)}), bad(done={"e2": dict(e2, outcome="")}), bad(done={"e2": dict(e2, digest=7)}),
                     bad(done={"e2": dict(e2, ended=float("nan"))}), bad(extra=1),
                     *(bad(done={"e2": dict(e2, **hand)}) for hand in (
                         {"by": "Sam"}, {"by": "Sam", "why": "read"}, dict(HAND, by=""), dict(HAND, why="two\nlines"), dict(HAND, why=7),
                         *(dict(HAND, range=r) for r in (None, [], [5], [1, 5, 5], [0, 5], [6, 5], [1, 4], [1, 6], [4, None], [True, 5], ["1", 5]))))):
            with self.subTest(body=body[:200]):
                self.p.write_bytes(body)
                for _ in range(2):
                    self.assertRaises(inbox.Unread, inbox.load, self.log)
                    self.refused(inbox.Unread, lambda s: inbox.take(s, "log", 10, 20, []))
        self.p.write_bytes(whole)
        self.assertEqual(inbox.load(self.log), s)
        for r in ([5, 5], [1, 5], [5, None]):   # settled by a person: the range ends where the record stands, or nobody knows where
            self.p.write_bytes(bad(done={"e2": dict(e2, **dict(HAND, range=r))}))
            self.assertEqual(inbox.load(self.log)["done"]["e2"]["range"], r)

    def test_an_inbox_lost_or_linked_nowhere_is_no_first_run(self):
        self.take(item("e1", 4))
        self.p.unlink()
        self.refused(inbox.Unread, lambda s: inbox.take(s, "log", 0, 10, []))
        inbox.initialized(self.log).unlink()
        self.p.symlink_to(self.dir / "nowhere")
        self.assertRaises(inbox.Unread, inbox.load, self.log)
        self.p.unlink()
        self.assertEqual(inbox.load(self.log)["revision"], 0)

    @unittest.skipIf(os.geteuid() == 0, "root searches any folder")
    def test_a_folder_that_may_not_be_searched_is_no_first_run(self):
        self.take(item("e1", 4))
        self.log.parent.chmod(0)
        try:
            self.assertRaises(inbox.Unread, inbox.load, self.log)
        finally:
            self.log.parent.chmod(0o700)
        self.assertEqual(sorted(inbox.load(self.log)["work"]), ["e1"])

    def test_a_killed_write_leaves_no_words_past_the_next_one(self):
        self.take(item("e1", 4))
        left = self.p.with_name(".%s.dead" % self.p.name)
        left.write_text("a private word")
        self.take(start=10, end=20)
        self.assertFalse(left.exists())

    def test_a_lock_that_does_not_open_is_no_leave_to_write(self):
        self.take()
        self.log.with_suffix(".inbox.lock").unlink()
        self.log.with_suffix(".inbox.lock").mkdir()
        self.refused(inbox.Unread, lambda s: inbox.take(s, "log", 10, 20, []))

    def test_a_failed_write_leaves_one_whole_generation_and_says_it_does_not_know(self):
        real, folder_syncs = os.fsync, []

        def folder_fails(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                folder_syncs.append(fd)
                if len(folder_syncs) == self.fail_at:
                    raise OSError("no sync")
            return real(fd)
        for name, how, fail_at, lands in (("fsync", OSError("full"), 0, False), ("replace", OSError("full"), 0, False),
                                          ("fsync", folder_fails, 1, True)):
            for first in (True, False):
                with self.subTest(name=name, lands=lands, first=first), tempfile.TemporaryDirectory(dir=self.dir) as d:
                    log = Path(d) / "actions.jsonl"
                    if not first:
                        inbox.replace(log, lambda s: inbox.take(s, "log", 0, 10, [item("e1", 4)]))
                    old = inbox.load(log)
                    del folder_syncs[:]
                    self.fail_at = fail_at + (not first and lands)   # a second write confirms the first before its own
                    start = old["positions"].get("log", 0)

                    def change(s):
                        inbox.take(s, "log", start, 20, [item("e2", 14)])
                    with patch.object(os, name, side_effect=how), self.assertRaises(inbox.Uncertain):
                        inbox.replace(log, change)
                    self.assertEqual([p.name for p in Path(d).iterdir() if p.name.startswith(".")], [], "no words left in a temporary")
                    s = inbox.replace(log, lambda s: None)   # read again, as a caller must
                    self.assertEqual("e2" in s["work"], lands)
                    self.assertEqual(s["positions"].get("log", 0), 20 if lands else start)
                    if lands:
                        self.assertTrue(inbox.initialized(log).exists())
                        with self.assertRaises(inbox.Refused):   # the blind retry
                            inbox.replace(log, change)
                    else:
                        self.assertEqual(s, old)
                        inbox.replace(log, change)
                    self.assertEqual(sorted(inbox.load(log)["work"]), ["e2"] if first else ["e1", "e2"])

    def test_a_marker_the_crash_left_out_is_mended(self):
        self.take(item("e1", 4))
        inbox.initialized(self.log).unlink()
        inbox.replace(self.log, lambda s: None)
        self.assertTrue(inbox.initialized(self.log).exists())

    def test_two_cache_roots_write_one_inbox_and_a_reader_meets_it_whole(self):
        child = ("import os, sys; sys.path.insert(0, sys.argv[1]); import board_inbox as i, helm_render as h\n"
                 "src = os.environ['PLAN_CACHE_DIR'][-1]\n"
                 "for n in range(25): i.replace(h.state_actions_file(), lambda s: i.take(s, src, n, n + 1, [{'id': '%s%d' % (src, n), 'at': n + 1, 'data': {'n': n}}]))")
        kids = [subprocess.Popen([sys.executable, "-c", child, str(MODULE / "bin")],
                                 env=dict(os.environ, PLAN_CACHE_DIR=str(self.dir / ("cache-" + r)))) for r in "ab"]
        while any(k.poll() is None for k in kids):
            s = inbox.load(self.log)
            self.assertEqual(len(s["work"]), sum(s["positions"].values()))
        self.assertEqual([k.returncode for k in kids], [0, 0])
        s = inbox.load(self.log)
        self.assertEqual((s["revision"], s["positions"], len(s["work"])), (50, {"a": 25, "b": 25}, 50))


class Drain(Case):
    """act_drain on the real files, each act a stand-in that counts itself."""

    def setUp(self):
        super().setUp()
        self.cache = self.dir / "cache"
        self.cache.mkdir()
        self.board, self.drained, self.later = self.cache / "board-state.json", h.state_drained_file(), h.state_later_file()
        self.acts = []

        def act(name):
            def run(env, bstate, now, *a, **k):
                self.acts.append((name, env["id"]))
                bstate["drained"][env["id"]] = now
                bstate["receipts"][env["id"]] = {"id": env["id"], "kind": env["kind"], "status": "drained", "at": now}
                return True
            return run
        for name in ("_engine_drain", "_drain_hail", "_drain_hold", "_drain_land"):
            held = patch.object(h, name, act(name))
            held.start()
            self.addCleanup(held.stop)
        for n, kind in enumerate(("snooze", "kick", "hail", "hold", "land")):
            self.send("h%d" % n, kind)
        self.assertEqual(h.act_drain(root=self.cache)["drained"], 5)
        self.assertEqual(len(self.acts), 4)
        del self.acts[:]

    def send(self, ident, kind, **more):
        h.append_local_action(dict({"v": 1, "id": ident, "kind": kind, "key": "card-1", "at": h.time.time(), "road": "board (signed)"}, **more), self.cache)

    def files(self):
        return {p: p.read_bytes() for d in (self.cache, self.log.parent) for p in d.iterdir() if p.is_file()}

    def test_a_torn_board_file_stops_every_act_twice_then_replays_nothing(self):
        self.send("new", "hail")
        whole = self.files()
        state = json.loads(whole[self.board])
        torn = [b"", b"{corrupt\n", b"null", b"\xff{}"]
        for p, bodies in ((self.board, torn + [b"[]", b"{}"] + [json.dumps(dict(state, **kw)).encode() for kw in (
                              {"drained": []}, {"drained": {"h1": "yes"}}, {"later": {}}, {"later": ["card-1"]}, {"receipts": {"h1": 1}}, {"receipts": {"h1": {"at": "yesterday"}}})]),
                          (self.drained, torn + [b"[]", b'{"h1": null}', whole[self.drained][:-3]]),
                          (self.later, torn + [b"{}", b'[{"kind": "snooze"}]'])):
            for body in bodies:
                p.write_bytes(body)
                before = self.files()
                for _ in range(2):
                    with self.subTest(file=p.name, body=body[:60]):
                        res = h.act_drain(root=self.cache)
                        self.assertEqual((res["drained"], res["receipts"]), (0, {}))
                        self.assertEqual(res["lines"], ["board state unread: %s does not read; nothing drained" % p.name])
                        self.assertEqual((self.acts, self.files()), ([], before))
            p.write_bytes(whole[p])
        self.assertEqual(h.act_drain(root=self.cache)["drained"], 1)
        self.assertEqual(self.acts, [("_drain_hail", "new")])

    def test_a_lost_cache_reads_both_copies_and_half_a_pair_is_a_loss(self):
        self.send("new", "hail")
        self.board.unlink()
        for p in (self.drained, self.later):
            whole = p.read_bytes()
            p.unlink()
            for _ in range(2):
                self.assertIn(p.name, h.act_drain(root=self.cache)["lines"][0])
            self.assertEqual((self.acts, self.board.exists(), p.exists()), ([], False, False))
            p.write_bytes(whole)
        self.board.symlink_to(self.dir / "nowhere")
        self.assertIn("board-state.json does not read", h.act_drain(root=self.cache)["lines"][0])
        self.board.unlink()
        self.assertEqual(h.act_drain(root=self.cache)["drained"], 1)
        self.assertEqual(self.acts, [("_drain_hail", "new")])
        self.assertEqual([r["id"] for r in json.loads(self.board.read_text())["later"]], ["h0"], "the snooze is kept")

    def test_what_a_page_sends_never_stops_the_next_drain(self):
        self.send("odd", "snooze", at=float("nan"), until={"deep": [1e999]}, hash=None)
        self.send("huge", "bringback", key="card-2", at=10 ** 400)
        h.act_drain(root=self.cache)
        self.assertEqual(json.loads(self.later.read_text())[-1]["until"], "unread")
        with patch.dict(os.environ, {"PLAN_CACHE_DIR": str(self.cache)}):
            self.assertEqual([r["id"] for r in h.read_later()], [], "a time that does not read hides no card")
        for ident in ("n1", "n2"):
            self.send(ident, "hail")
            self.assertIn(ident, " ".join(h.act_drain(root=self.cache)["lines"]))

    def test_half_an_emoji_from_the_room_is_text_that_can_be_saved(self):
        class Room:
            def call(self, name, args):
                return {"events": [] if args["after"] else [{"seq": 1, "name": h.ACTION_EVENT, "from": {"name": "Sam \ud83d"},
                                                             "data": {"id": "e1", "kind": "snooze", "key": "cut \ud83d", "until": ["\ud83d"]}}]}
        got, _ = h._room_actions(Room(), "space")
        json.dumps(got, ensure_ascii=False).encode()
        self.assertEqual((got[0]["from"], got[0]["data"]["key"], got[0]["data"]["id"]), ("Sam ?", "cut ?", "e1"))

    def test_a_snooze_another_cache_root_drained_is_applied_by_this_one_too(self):
        def rows(p):
            v = json.loads(p.read_text())
            return sorted(r["id"] for r in (v["later"] if isinstance(v, dict) else v))
        other = self.dir / "other"
        h.act_drain(root=other)
        for n, during in enumerate((True, False)):
            snooze, brought = "s%d" % n, "b%d" % n
            with self.subTest(during=during):
                mine = h.drain_board_state(self.cache)
                self.send(snooze, "snooze", key="card-%s" % snooze, road="room" if n else "board (signed)")
                if n:   # a room press: the other root writes its line into the log as it drains it
                    held = json.loads(self.drained.read_text())
                    self.drained.write_text(json.dumps(dict(held, **{snooze: NOW})))
                    self.later.write_text(json.dumps(json.loads(self.later.read_text()) + [{"key": "card-" + snooze, "kind": "snooze", "id": snooze}]))
                else:
                    h.act_drain(root=other)
                if during:
                    h.write_board_state(mine, self.cache)   # this root's pass ends after the other's
                    self.assertIn(snooze, rows(self.later), "kept beside the log at once")
                lines = len(self.log.read_text().splitlines())
                self.assertEqual((h.act_drain(root=self.cache)["drained"], h.act_drain(root=self.cache)["drained"]), (1, 0))
                self.assertEqual(len(self.log.read_text().splitlines()), lines, "its line is in the log")
                self.assertIn(snooze, rows(self.board))
                self.assertIn(snooze, rows(self.later))
                mine = h.drain_board_state(self.cache)
                self.send(brought, "bringback", key="card-%s" % snooze)
                h.act_drain(root=other)
                if during:
                    h.write_board_state(mine, self.cache)
                h.act_drain(root=self.cache)
                self.assertNotIn(snooze, rows(self.board) + rows(self.later))
        self.assertEqual(self.acts, [], "no hail or Engine press goes again")

    def test_another_roots_older_press_never_beats_a_newer_one_applied_here(self):
        t, other = h.time.time(), self.dir / "other"
        h.act_drain(root=other)
        for n, (new, old, stays) in enumerate((("done", "snooze", ["new0"]), ("bringback", "snooze", []), ("snooze", "bringback", ["new2"]))):
            with self.subTest(new=new, old=old):
                card = "card-late%d" % n
                self.send("new%d" % n, new, key=card, at=t - 50)
                h.act_drain(root=self.cache)
                self.send("old%d" % n, old, key=card, at=t - 100)
                h.act_drain(root=other)
                for _ in range(2):
                    self.assertEqual(h.act_drain(root=self.cache)["drained"], 0)
                    self.assertEqual([r["id"] for r in json.loads(self.board.read_text())["later"] if r["key"] == card], stays)
                self.send("end%d" % n, "hail")   # a pass that saves writes the same rows
                h.act_drain(root=self.cache)
                self.assertEqual([r["id"] for r in json.loads(self.board.read_text())["later"] if r["key"] == card], stays)
                self.assertIn("old%d" % n, json.loads(self.board.read_text())["drained"])

    def test_a_page_is_told_that_a_torn_file_stopped_its_press(self):
        whole = self.later.read_bytes()
        self.later.write_text("[")
        handler, tok, _ = h._serve_handler(self.cache, 43210)
        sent = []
        req = handler.__new__(handler)
        body = json.dumps({"actions": [{"id": "c1", "kind": "cancel", "key": "k"}, {"id": "s1", "kind": "snooze", "key": "card-9"}]}).encode()
        req.path, req.rfile = "/action", io.BytesIO(body)
        req.headers = {"Origin": "http://127.0.0.1:43210", "X-Helm-Token": tok, "Content-Length": str(len(body))}
        req._send = lambda code, text, ctype="": sent.append((code, json.loads(text)))
        with patch.object(h, "act_drain_fresh", lambda root, verified=(): h.act_drain(root=root, verified=set(verified))):
            req.do_POST()
        code, said = sent[0]
        self.assertEqual((code, {k: v["state"] for k, v in said["receipts"].items()}), (200, {"c1": "refused", "s1": "not drained"}))
        self.assertTrue(all("actions.later.json does not read" in v["why"] for v in said["receipts"].values()))
        self.assertEqual((self.acts, self.later.read_text()), ([], "["))
        self.later.write_bytes(whole)
        self.assertIn("s1", h.act_drain(root=self.cache)["receipts"], "it waited in the log")

    def test_the_page_shows_why_a_torn_file_stopped_each_press(self):
        """blocked_receipts through board.js's own receipt functions, each press stamped `sent` half a second ahead first."""
        doc, sent = "demo@claude/laptop/x:docs/d.md", h.time.time() + 0.5
        envs = [{"id": "e-" + kind, "kind": kind, "key": key, "at": sent} for kind, key in (
            ("answer", doc + "#D1"), ("land", "pr:1"), ("hold", "pr:2"), ("hail", "run:x"), ("snooze", "card-1"))]
        code = """
const fs = require('fs'), vm = require('vm'), d = JSON.parse(fs.readFileSync(0, 'utf8')), said = [], store = {};
const src = fs.readFileSync(d.board, 'utf8'), from = src.indexOf('  function keepRung('), to = src.indexOf("  if (document.addEventListener) document.addEventListener('ss:live'", from);
if (from < 0 || to < 0) throw new Error('the page receipt functions moved');
const c = { B: {}, S: {}, memReceipts: null, ts: (t) => typeof t === 'number' ? t * 1000 : Date.parse(t), drafts: () => ({}), saved: () => ({}),
  render() {}, toast: (m) => said.push(m), document: { getElementById: () => null }, window: {}, console,
  localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => { store[k] = v; } } };
vm.createContext(c); vm.runInContext(src.slice(from, to) + '; clearDrained = function () {};', c);
const rung = (e) => ({ id: e.id, kind: e.kind, key: e.key, state: 'sent', at: e.at });
c.takeReceipts({ [d.doc]: Object.assign(rung(d.envs[0]), { doc: d.doc }) });   // a doc saved before: its own copy stands first
d.envs.forEach((e) => c.takeReceipts({ [e.id]: rung(e) }));
d.envs.forEach((e) => c.takeReceipts({ [e.id]: d.told[e.id] }));
console.log(JSON.stringify({ said, doc: c.docReceipt(d.doc).label, land: c.actReceiptText(c.cardReceipt('pr:1') || {}), hold: c.actReceiptText(c.cardReceipt('pr:2') || {}) }));
"""
        told = h.blocked_receipts(envs, "actions.later.json does not read")
        out = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=60, input=json.dumps(
            {"board": str(MODULE / "bin/board.js"), "doc": doc, "envs": envs, "told": told}))
        self.assertEqual(out.returncode, 0, out.stderr)
        got, why = json.loads(out.stdout), told["e-land"]["why"]
        self.assertTrue(why.startswith("actions.later.json does not read"))
        self.assertEqual(got, {"doc": "not drained — " + why, "land": "Land not run yet — " + why, "hold": "Hold not run yet — " + why,
                               "said": [w + " yet — " + why for w in ("Land not run", "Hold not run", "Hail not sent", "Not taken")]})

    def test_a_hail_never_confirmed_or_refused_is_said_on_the_page(self):
        code = """
const fs = require('fs'), vm = require('vm'), said = [], src = fs.readFileSync(0, 'utf8');
const from = src.indexOf('  function actReceiptText('), to = src.indexOf("  if (document.addEventListener) document.addEventListener('ss:live'", from);
if (from < 0 || to < 0) throw new Error('the page receipt functions moved');
const kept = {}, c = { B: {}, told: 0, receipts: () => kept, keepRung: (rs, k, v) => { rs[k] = v; }, putReceipts() {}, clearDrained() {}, render() {}, toast: (m) => said.push(m) };
vm.createContext(c); vm.runInContext(src.slice(from, to), c);
for (const state of ['sent', 'unclear', 'unclear', 'refused', 'delivered']) c.takeReceipts({ h: { kind: 'hail', state, why: 'W' } });
console.log(JSON.stringify(said));
"""
        out = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=60, input=(MODULE / "bin/board.js").read_text())
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ["Hail not confirmed — W", "Hail refused — W"])

    def test_an_owed_answer_outlives_the_receipts_cut(self):
        state = h.drain_board_state(self.cache)
        state["receipts"] = {k: {"id": k, "requeued": True, "at": 1} for k in ("owed", "h1")}
        h.write_board_state(state, self.cache)
        self.assertEqual(list(json.loads(self.board.read_text())["receipts"]), ["owed"])

    def test_a_room_time_past_a_double_reads_the_envelopes(self):
        self.assertEqual(h._room_time(10 ** 400, {"at": 5}), 5.0)

    def test_an_answer_taken_again_stays_owed_until_it_goes_through(self):
        key, tries = "demo@claude/laptop/2026-11-02-s4:docs/d.md#D1", []

        def saves(doc_key, items, bstate, now):
            tries.append([r[0]["id"] for r in items])
            if len(tries) > 1:
                bstate["drained"]["ans"] = now
                bstate["receipts"]["ans"] = {"id": "ans", "state": "pushed", "status": "pushed", "at": now}
        self.send("ans", "answer", key=key, text="A", road="room", drained_at=NOW)   # the room's event itself may be gone
        state = h.drain_board_state(self.cache)
        state["receipts"]["ans"] = {"id": "ans", "kind": "answer", "key": key, "state": "retry", "status": "retry", "requeued": True, "at": h.time.time()}
        h.write_board_state(state, self.cache)
        with patch.object(h, "_drain_doc_saves", saves):
            for _ in range(3):
                copy = json.loads(self.drained.read_text())
                self.drained.write_text(json.dumps(dict(copy, ans=NOW)))   # another cache root's save, which still holds the id
                h.act_drain(root=self.cache)
        self.assertEqual(tries, [["ans"], ["ans"]])
        self.assertIn("ans", json.loads(self.board.read_text())["drained"])

    def test_a_host_with_only_retries_so_far_keeps_both_copies(self):
        with tempfile.TemporaryDirectory(dir=self.dir) as d, patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(Path(d) / "actions.jsonl")}):
            h.write_board_state(h.drain_board_state(d), d)
            (Path(d) / "board-state.json").unlink()
            self.assertEqual(h.drain_board_state(d), {"later": [], "receipts": {}, "drained": {}})

    def test_another_cache_roots_ids_outlive_this_ones_write(self):
        mine = h.drain_board_state(self.cache)
        other = self.dir / "other"
        self.send("new", "hail")
        h.act_drain(root=other)
        for ids in ({}, {"mine": NOW}):   # an empty set would have cleared the copy, any other left "new" out
            h.write_board_state(dict(mine, drained=ids, receipts={}), self.cache)
            self.assertEqual(sorted(h.drain_board_state(self.cache)["drained"]), sorted(["h0", "h1", "h2", "h3", "h4", "new", *ids]))
        back = {"h2": {"id": "h2", "requeued": True, "at": 1}}   # taken again by this pass: off the copy too, however old
        h.write_board_state(dict(mine, drained={}, receipts=back), self.cache)
        self.assertNotIn("h2", json.loads(self.drained.read_text()))

    def test_each_board_file_is_on_disk_before_its_rename_counts(self):
        state, real, seen = h.drain_board_state(self.cache), os.fsync, []

        def fsync(fd):
            seen.append("folder" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
            return real(fd)
        with patch.object(os, "fsync", fsync):
            h.write_board_state(state, self.cache)
        self.assertEqual(seen, ["file", "folder"] * 3)

    def test_a_copy_torn_during_a_pass_is_not_written_over(self):
        state = h.drain_board_state(self.cache)
        for p, bodies in ((self.drained, ("{", "[1]")), (self.later, ("[", "{}"))):
            for body in bodies:
                p.write_text(body)
                h.write_board_state(state, self.cache)
                self.assertEqual(p.read_text(), body)

    def test_the_command_says_which_file(self):
        self.board.write_text("{")
        out = io.StringIO()
        with patch.dict(os.environ, {"PLAN_CACHE_DIR": str(self.cache)}), contextlib.redirect_stdout(out):
            h.act_main(type("A", (), {})())
        self.assertIn("board-state.json does not read", out.getvalue())

    def test_narrowed_marks_work_monotonically_and_settle_drops_it(self):
        log = self.dir / "narrow-log.jsonl"
        inbox.replace(log, lambda s: inbox.take(s, "log", 0, 10, [{"id": "ev:1", "at": 10, "data": {"id": "1"}}]))
        st = inbox.replace(log, lambda s: self.assertTrue(inbox.narrow(s, "ev:1", "applied")))
        self.assertEqual(st["work"]["ev:1"]["narrowed"], "applied")
        self.assertEqual(inbox.load(log)["work"]["ev:1"]["narrowed"], "applied")
        # idempotent replay; changing or dropping narrowed is refused
        inbox.replace(log, lambda s: self.assertFalse(inbox.narrow(s, "ev:1", "applied")))
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: inbox.narrow(s, "ev:1", "yes"))
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: s["work"]["ev:1"].pop("narrowed"))
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: s["work"]["ev:1"].__setitem__("narrowed", ""))
        st = inbox.replace(log, lambda s: self.assertTrue(inbox.settle(s, "ev:1", "refused", 200)))
        self.assertNotIn("narrowed", st["done"]["ev:1"])
        self.assertEqual(st["done"]["ev:1"]["outcome"], "refused")
        inbox.replace(log, lambda s: self.assertFalse(inbox.narrow(s, "ev:1", "applied")))

    def test_cutover_is_monotonic_and_dropped_on_settle(self):
        log = self.dir / "cutover-log.jsonl"
        st0 = inbox.replace(log, lambda s: self.assertTrue(inbox.set_cutover(s, {"ev-pre-2": 1798400000.5, "ev-pre-1": True})))
        self.assertEqual(st0["cutover"], {"ev-pre-1": 0, "ev-pre-2": 1798400000.5})   # True is no time
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: inbox.set_cutover(s, {"ev-pre-3": 0}))
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: s["cutover"].update({"ev-pre-3": 0}))
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: s.pop("cutover"))
        inbox.replace(log, lambda s: inbox.take(s, "log", 0, 10, [{"id": "ev:c1", "at": 10, "data": {"id": "c1"}}]))
        st = inbox.replace(log, lambda s: self.assertTrue(inbox.mark_cutover(s, "ev:c1")))
        self.assertTrue(st["work"]["ev:c1"]["cutover"])
        inbox.replace(log, lambda s: self.assertFalse(inbox.mark_cutover(s, "ev:c1")))
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: s["work"]["ev:c1"].pop("cutover"))
        with self.assertRaises(inbox.Refused):
            inbox.replace(log, lambda s: s["work"]["ev:c1"].__setitem__("cutover", False))
        st = inbox.replace(log, lambda s: self.assertTrue(inbox.settle(s, "ev:c1", "yes", 200)))
        self.assertNotIn("cutover", st["done"]["ev:c1"])
        self.assertEqual(st["cutover"], {"ev-pre-1": 0, "ev-pre-2": 1798400000.5})
        inbox.replace(log, lambda s: self.assertFalse(inbox.mark_cutover(s, "ev:c1")))


if __name__ == "__main__":
    unittest.main()

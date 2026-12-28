"""Empty after restart (idea-start S22): one read of the room from zero, each place its run stops, and the pin and the
config read strictly. No network: a stand-in answers live_events."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="board-room-")
T = Path(SANDBOX.name).resolve()
os.environ.update({"HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT),
                   "CLAUDE_REPOS_JSON": str(T / "repos.json"), "PLANS_DIR": str(T / "plans"), "MEMO_STATE_DIR": str(T / "memo"),
                   "ASK_CACHE_DIR": str(T / "asks"), "PLAN_NO_DEPLOY": "1", "PLAN_NO_GH": "1", "ASK_NO_KEY_FILES": "1"})
for name in ("HELM_ACTIONS_FILE", "HELM_STATE_DIR", "PLAN_CACHE_DIR", "MEMO_SHEEP_MCP"):
    os.environ.pop(name, None)
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_board_room.py")
for d in ("config/regatta", "config/helm", "user"):
    (T / d).mkdir(parents=True)
(T / "config/regatta/owner").write_text("Sam\n")
(T / "repos.json").write_text('{"repos": {}, "scopes": {}}')
sys.path.insert(0, str(MODULE / "bin"))
import board_inbox as inbox  # noqa: E402
import board_room as br  # noqa: E402
import durable  # noqa: E402

os.fsync = lambda fd: None   # no case here cuts the power: test_board_inbox.py holds the inbox to its syncs
KEY = "demo@claude/laptop/2026-12-25-bl:docs/backlog/backlog.md#D1"
SPACE = "space-s22-room"
SRC = "room:" + SPACE
CONFIG = T / "config/helm/board-space"


def ev(n, eid=None, *, who="Sam", epoch="a", **over):
    """Event N of the room: a page's own (`_applied`) or, with EID, the owner's stop on the backlog."""
    data = {"id": eid, "kind": "answer", "key": KEY, "text": "hold"} if eid else {}
    return dict({"seq": n, "at": "2026-12-26T0%d:00:00.000Z" % (n % 10), "name": "helm-action" if eid else "_applied",
                 "data": data, "from": {"name": who, "seed": epoch}}, **over)


class Room:
    """live_events as the live server answers: pages oldest first, an empty one echoing the caller's `after`. An entry with
    no readable `seq` stands half a place after the one before it. ODD(call number, after, answer) misbehaves."""
    def __init__(self, events=(), size=200, odd=None):
        self.events, self.size, self.odd, self.calls = list(events), size, odd, []

    def call(self, name, args):
        assert name == "live_events" and args["uuid"] == SPACE and args["wait_seconds"] == 0, args
        self.calls.append(args["after"])
        placed, at = [], 0
        for e in self.events:
            at = e["seq"] if isinstance(e, dict) and type(e.get("seq")) is int and e["seq"] else at + .5
            placed.append((at, dict(e, age_ms=len(self.calls)) if isinstance(e, dict) else e))
        page = [x for x in placed if x[0] > args["after"]][:self.size]
        res = {"events": [e for _, e in page], "next_after": max([args["after"]] + [int(p) for p, _ in page])}
        return self.odd(len(self.calls), args["after"], res) if self.odd else res


def upto(n, **kw):
    return [ev(i, **kw) for i in range(1, n + 1)]


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(tmp.cleanup)
        self.log, self.cache = Path(tmp.name) / "state/actions.jsonl", Path(tmp.name) / "cache"
        self.cache.mkdir()
        (self.cache / "overview-space.txt").write_text(SPACE + "\n")
        self.addCleanup(lambda: CONFIG.unlink(missing_ok=True))

    def take(self, room, **kw):
        return br.take_room(self.log, self.cache, lambda: room, **kw)

    def at(self, n):
        """An inbox that read N events whole."""
        self.setUp()
        r = self.take(Room(upto(n)))
        self.assertTrue(r["ok"], r)

    def places(self):
        return inbox.load(self.log)["positions"]

    def stops(self, room, taken, at, why=br.STOPPED, whole=None, **kw):
        """ROOM's read takes TAKEN and stops at AT for one reason, and the next pass over the same room meets the same place."""
        for new in (taken, []):
            room.calls.clear()
            r = self.take(room, **kw)
            self.assertEqual((r["ok"], r["blocked"], r["taken"], self.places()), (False, [why], new, {SRC: at}))
            self.assertEqual([k for k, w in r["inbox"]["work"].items() if w["data"].get("reason") == "room_gap"], [])
            self.assertEqual(room.calls.count(0), 1 + (room.calls[1:2] == [0]))   # one walk
            if whole is not None:
                self.assertEqual(r["read_to_end"], whole)
        return r


class EmptyAfterRestart(Case):
    def test_clean_idle_and_contiguous_reads_advance_with_every_obligation(self):
        r = self.take(Room())
        self.assertEqual((r["ok"], r["blocked"], r["read_to_end"], self.places()), (True, [], True, {SRC: 0}))
        room = Room([ev(1), ev(2, "stop-2"), ev(3)], size=2)
        r = self.take(room)
        self.assertEqual((r["ok"], r["taken"], r["start"], r["end"], room.calls), (True, ["ev:stop-2"], 0, 3, [0, 1, 2, 3]))
        work = r["inbox"]["work"]["ev:stop-2"]
        self.assertEqual((work["source"], work["at"], work["data"]["road"], work["data"]["signed"]), (SRC, 2, "room", False))
        before = inbox.path(self.log).read_bytes()
        r = self.take(room)
        self.assertEqual((r["ok"], r["taken"], r["records"], [x["seq"] for x in r["retained"]]), (True, [], [], [2]))
        self.assertEqual(inbox.path(self.log).read_bytes(), before)
        room.events = [ev(3), ev(4, "stop-4")]   # the older ones aged out, 3 is still what was read
        self.assertEqual((self.take(room)["taken"], self.places()), (["ev:stop-4"], {SRC: 4}))
        r = self.take(Room([ev(5)]))   # 4 aged out as well: the next one follows on
        self.assertEqual((r["ok"], r["end"]), (True, 5))

    def test_a_hole_stops_the_run_and_retained_lists_what_stands_past_it(self):
        r = self.stops(Room([ev(1), ev(2, "stop-2"), ev(4, "stop-4"), ev(5)]), ["ev:stop-2"], 2, whole=False)
        self.assertEqual([x["seq"] for x in r["retained"]], [2, 4])
        r = self.take(Room([ev(1), ev(2, "stop-2"), ev(3), ev(4, "stop-4"), ev(5)]))   # it was a bad answer: the run goes on
        self.assertEqual((r["ok"], r["taken"], self.places()), (True, ["ev:stop-4"], {SRC: 5}))
        self.at(5)
        self.stops(Room([ev(3), ev(5), ev(6, "stop-6")]), [], 5, whole=False)   # below the saved position too
        self.stops(Room([ev(3), ev(4), ev(6, "stop-6")]), [], 5, whole=False)   # the event at it is gone, older ones stand

    def test_a_first_event_past_the_next_position_is_no_fresh_baseline(self):
        r = self.stops(Room([ev(4, "stop-4"), ev(5)]), [], 0, whole=False)
        self.assertEqual([x["seq"] for x in r["retained"]], [4])
        self.at(5)
        self.stops(Room([ev(7, "stop-7")]), [], 5, whole=False)

    def test_another_event_at_the_saved_position(self):
        deep = []
        for _ in range(25):
            deep = [deep]
        for over in ({"at": "2026-12-27T01:00:00.000Z"}, {"name": "_left"}, {"data": {"x": 1}}, {"at": "2026-12-27T01:00:00.000Z", "data": deep}):
            self.setUp()
            was = {"data": deep} if "data" in over and "at" in over else {}
            self.assertTrue(self.take(Room([ev(1, **was)]))["ok"])
            self.assertTrue(self.take(Room([ev(1, **dict(was, **{"from": {"name": "Sammy"}}))]))["ok"])   # a new display name is the same event
            self.stops(Room([ev(1, **over), ev(2, "stop-2")]), [], 1)
        self.at(5)   # a reset that grew past it
        r = self.stops(Room([ev(i, "new-%d" % i) for i in range(1, 9)]), [], 5, whole=False)
        self.assertEqual(len(r["retained"]), 8)

    def test_an_end_that_is_not_the_last_event_read(self):
        said = lambda end: Room(odd=lambda n, after, res: dict({"events": []}, **({} if end is None else {"next_after": end})))
        self.at(5)
        self.assertTrue(self.take(said(5))["ok"])
        for end in (0, 2, 6):
            self.stops(said(end), [], 5, whole=False)
        for end in (None, -1, "5", True, 5.0):
            self.stops(said(end), [], 5, why=br.UNREAD, whole=False)
        self.stops(Room(upto(2)), [], 5, whole=False)   # events, and all below it
        for only in (0, 1, 2):   # past the last event, named by one page alone: the first, the overlapping, the empty one
            self.setUp()
            room = Room([ev(1), ev(2, "stop-2")])
            room.odd = lambda n, after, res, only=only: dict(res, next_after=5) if after == only else res
            self.stops(room, ["ev:stop-2"], 2, whole=False)
        self.setUp()
        self.stops(Room([ev(1), ev(2, "stop-2")], odd=lambda n, after, res: dict(res, next_after=1)), ["ev:stop-2"], 2, whole=False)
        for only, size, at in ((2, 9, 2), (0, 2, 2)):   # below it, named by the empty page alone, or by the first of more
            self.setUp()
            room = Room([ev(1), ev(2, "stop-2")] + ([ev(3, "stop-3")] if size == 2 else []), size=size)
            room.odd = lambda n, after, res, only=only: dict(res, next_after=1) if after == only else res
            self.stops(room, ["ev:stop-2"], at, whole=False)
        self.setUp()   # no end at all, after events
        self.assertTrue(self.take(Room(upto(2), odd=lambda n, after, res: {"events": res["events"]}))["ok"])

    def test_a_reset_between_two_pages_keeps_what_was_read_before_it(self):
        for new in ([ev(1, "b-1")], [ev(i, "b-%d" % i) for i in range(1, 8)], []):
            for cursor in (0, 5):
                with self.subTest(new=len(new), cursor=cursor):
                    self.at(cursor) if cursor else self.setUp()
                    room = Room(upto(4) + [ev(5)])

                    def swap(n, after, res):
                        room.events = new
                        return res
                    room.odd = swap
                    r = self.take(room)
                    self.assertEqual((r["ok"], r["blocked"], r["read_to_end"], self.places()), (False, [br.STOPPED], False, {SRC: 5}))
                    self.stops(Room(new), [], 5)

    def test_every_page_of_a_long_ring_that_moves_all_the_time_is_taken(self):
        room = Room([ev(i, "stop-450" if i == 450 else None) for i in range(1, 501)])

        def roll(n, after, res):
            room.events = room.events[1:] + [ev(room.events[-1]["seq"] + 1)]
            return res
        room.odd = roll
        r = self.take(room)
        self.assertEqual((r["blocked"], r["taken"], self.places()[SRC] > 500), ([br.UNREAD], ["ev:stop-450"], True))   # it never showed an end
        room.odd = None
        self.assertTrue(self.take(room)["ok"])


class CutAndMalformed(Case):
    def test_a_read_cut_short_saves_what_it_saw(self):
        def down(n, after, res):
            if after:
                raise RuntimeError("spacesheep unreachable")
            return res
        cuts = {"down": (down, br.UNREAD), "shape": (lambda n, a, r: {"ok": True} if a else r, br.UNREAD),
                "text": (lambda n, a, r: "busy" if a else r, br.UNREAD),
                "back": (lambda n, a, r: {"events": [], "next_after": 1} if a else r, br.STOPPED),
                "same": (lambda n, a, r: {"events": [ev(1), ev(2, "stop-2")], "next_after": 2}, br.STOPPED),
                "over": (lambda n, a, r: dict(r, events=[ev(3)]) if a else r, br.STOPPED),
                "none": (lambda n, a, r: {"events": [], "next_after": a} if a else r, br.STOPPED)}
        for name, (odd, why) in cuts.items():
            with self.subTest(name):
                self.setUp()
                self.stops(Room([ev(1), ev(2, "stop-2"), ev(3)], size=2, odd=odd), ["ev:stop-2"], 2, why=why, whole=False)
                self.assertEqual((self.take(Room([ev(1), ev(2, "stop-2"), ev(3)]))["ok"], self.places()), (True, {SRC: 3}))

    def test_a_cap_and_a_deadline(self):
        room = Room(upto(6), size=2)
        self.stops(room, [], 4, why=br.UNREAD, whole=False, pages=3)
        self.stops(room, [], 4, why=br.UNREAD, whole=False, pages=1)   # it never came back to 4: no step back
        room.calls.clear()
        r = self.take(room, deadline=1)
        self.assertEqual((r["blocked"], room.calls, self.places()), ([br.UNREAD], [], {SRC: 4}))

    def test_a_page_out_of_order_is_not_taken(self):
        for events in ([ev(2), ev(1)], [ev(1), ev(2), ev(2, "x")]):
            self.setUp()
            self.stops(Room(odd=lambda n, after, res, events=events: {"events": events, "next_after": 2}), [], 0, whole=False)
        self.setUp()   # a later one: the pages before it stand
        late = [ev(2), ev(4, "stop-4"), ev(3, "stop-3")]
        r = self.stops(Room([ev(1), ev(2)], odd=lambda n, after, res: {"events": late, "next_after": 4} if after else res), [], 2, whole=False)
        self.assertEqual([x["seq"] for x in r["retained"]], [4, 3])

    def test_a_short_page_is_no_end_until_an_empty_one_says_so(self):
        room = Room([ev(1), ev(2, "stop-2"), ev(3, "stop-3")], size=1)
        r = self.stops(room, [], 1, whole=False)   # it cannot show an overlap
        self.assertEqual([x["seq"] for x in r["retained"]], [2, 3])   # the walk goes on for these
        self.setUp()
        self.assertTrue(self.take(Room([ev(1)], size=1))["ok"])
        self.setUp()
        big = [ev(1), ev(2), ev(3, "stop-3"), ev(4), ev(5, "stop-5")]

        def cut(n, after, res):   # pages cut by their size: 3 is too large to stand beside another
            left = [e for e in big if e["seq"] > after]
            page = left[:1] if left[:1] and (left[0]["seq"] == 3 or left[1:] and left[1]["seq"] == 3) else left[:2]
            return {"events": page, "next_after": page[-1]["seq"] if page else after}
        r = self.stops(Room(odd=cut), [], 2, whole=False)
        self.assertEqual([x["seq"] for x in r["retained"]], [3, 5])

    def test_an_entry_with_no_readable_seq_stops_the_run(self):
        junk = ev(9, "stop-x", seq="2")
        for events, taken, at in (([ev(1, "a"), junk, ev(3, "c")], ["ev:a"], 1), ([ev(1, "a"), junk], ["ev:a"], 1), ([ev(1, "a"), "junk", ev(2)], ["ev:a"], 1),
                                  ([dict(junk, seq=None), ev(1)], [], 0), ([junk], [], 0), ([ev(1), dict(junk, seq=True)], [], 1), ([dict(junk, seq=0)], [], 0)):
            with self.subTest(events=[e["seq"] if isinstance(e, dict) else e for e in events]):
                self.setUp()
                self.stops(Room(events), taken, at, whole=False)
        self.at(3)   # one that shows below the saved position is no less odd
        self.stops(Room(upto(2) + [junk, ev(3), ev(4, "stop-4")]), [], 3, whole=False)
        self.setUp()   # shown by the overlapping page alone, before the event it begins with
        shown = Room([ev(1, "a"), junk, ev(2, "b"), ev(3)], size=9)
        shown.odd = lambda n, after, res: {"events": [e for e in res["events"] if after or e["seq"] in (1, 2)], "next_after": 2} if n < 3 else res
        r = self.take(shown)
        self.assertEqual((r["blocked"], r["taken"], r["read_to_end"], self.places()), ([br.STOPPED], ["ev:a"], False, {SRC: 1}))

    def test_malformed_events_are_kept_by_their_place(self):
        bad = [ev(1, "x", data="corrupt"), ev(2, "x", data={"id": "bad id!", "kind": "answer", "key": KEY, "text": "hold"}),
               ev(3, "x", data={"id": "sv", "kind": "save", "doc": KEY[:-3], "items": {"D 1": "hold", "D2": "hold"}}), ev(4, name=None)]
        r = self.take(Room(bad))
        self.assertEqual((r["ok"], r["blocked"], r["read_to_end"], self.places()), (True, [], False, {SRC: 4}))
        self.assertEqual({k: r["inbox"]["work"][k]["data"]["reason"] for k in r["unresolved"]},
                         {"pos:%s:1:0" % SRC: "non_object", "pos:%s:2:0" % SRC: "invalid_id", "pos:%s:3:0" % SRC: "invalid_item",
                          "pos:%s:4:0" % SRC: "malformed_event"})
        self.assertIn("ev:sv-D2", r["taken"])
        self.assertEqual(r["unresolved"], self.take(Room([ev(5)]))["unresolved"])   # and outlive the room

    def test_an_action_that_retained_lacks_is_never_said_to_be_gone(self):
        deep = {"id": "d1", "kind": "answer", "key": KEY, "text": "hold"}
        for _ in range(25):
            deep = dict(deep, more=deep)
        for odd in (ev(2, "stop-2", seq="2"), ev(2, "x", data=deep), ev(2, "stop-2", name=None)):
            self.setUp()
            r = self.take(Room([ev(1), odd, ev(3)]))
            self.assertEqual((r["read_to_end"], r["retained"]), (False, []))

    def test_a_named_stranger_leaves_no_work_behind(self):
        deep = {"id": "d1", "kind": "answer", "key": KEY, "text": "hold"}
        for _ in range(25):
            deep = dict(deep, more=deep)
        odd = {"non_object": ev(1, "x", data="z" * 50000), "malformed_event": ev(1, name=None, data={"key": KEY}), "deep": ev(1, "x", data=deep)}
        for reason, e in odd.items():
            for who, refused in (("Mallory", True), ("Sam", False), ("", False), (5, False)):
                with self.subTest(reason=reason, who=who):
                    self.setUp()
                    r = self.take(Room([dict(e, **{"from": {"name": who}})]))
                    self.assertEqual((r["ok"], self.places()), (True, {SRC: 1}))
                    if reason != "deep":
                        self.assertEqual((r["records"][0]["category"], len(r["unresolved"])), ("viewer_refused", 0) if refused else ("unresolved", 1))
                    self.assertEqual(r["read_to_end"], refused or reason == "non_object")
        self.setUp()   # a list of the owner's names that does not read says no to no one
        r = self.take(Room([dict(odd["malformed_event"], **{"from": {"name": "Mallory"}})]), owner_seen=lambda v: None)
        self.assertEqual((len(r["unresolved"]), r["read_to_end"]), (1, False))

    def test_an_event_too_deep_to_write_is_unread(self):
        self.at(1)
        with patch.object(br.board_input, "_safe_raw", side_effect=RecursionError):
            r = self.take(Room([ev(1), ev(2, name=None)]))
            self.assertEqual((r["ok"], r["blocked"], r["read_to_end"], self.places()), (False, [br.UNREAD], False, {SRC: 1}))
        self.assertEqual(self.take(Room([ev(1), ev(2, name=None)]))["end"], 2)

    def test_a_large_entry_is_kept_whole(self):
        big = {"aaa": "x" * 9000, "id": "b", "kind": "answer", "key": KEY, "text": "hold"}
        self.take(Room([ev(1, name=None, data=big)]))
        data = inbox.load(self.log)["work"]["pos:%s:1:0" % SRC]["data"]
        self.assertEqual((KEY in data["raw"], "cut" in data), (True, False))
        self.setUp()   # nor an action no one can place, a Save's child, or an id used again for other words
        long = "y" * 9000
        self.take(Room([ev(1, "bad id!", data=dict(big, id="bad id!", text=long)), ev(2, "a1"), ev(3, "a1", data=dict(big, id="a1", text=long)),
                        ev(4, "x", data={"id": "sv", "kind": "save", "doc": KEY[:-3], "items": {"D 1": long}})]))
        work = inbox.load(self.log)["work"]
        for at, reason in ((1, "invalid_id"), (3, "id_conflict"), (4, "invalid_item")):
            data = work["pos:%s:%d:0" % (SRC, at)]["data"]
            self.assertEqual((data["reason"], long in data["raw"], "cut" in data), (reason, True, False))

    def test_an_unresolved_event_keeps_no_claim_and_says_when_and_from_whom(self):
        claims = {"road": "board (signed)", "signed": True, "token": "t", "capture_proof": "p"}
        self.take(Room([ev(1, name=None, data=dict(claims, items={"D1": dict(claims, text="hold")}), **claims), ev(2, "s1", data=dict(claims, id="s1", kind="stop", key=KEY, text="hold"))]))
        work = inbox.load(self.log)["work"]
        for at in (1, 2):
            self.assertEqual([w for w in claims if w in work["pos:%s:%d:0" % (SRC, at)]["data"]["raw"]], [])
        self.assertIn("hold", work["pos:%s:1:0" % SRC]["data"]["raw"])
        row = work["pos:%s:2:0" % SRC]
        self.assertEqual((row["data"]["reason"], row["data"]["viewer"], row["received_at"] > 1_790_000_000), ("unsupported_kind", "Sam", True))

    def test_a_sender_that_does_not_read_is_no_stranger(self):
        for who, taken in (({"name": 5}, 1), (["Sam"], 1), (7, 1), (None, 0), ({}, 0), ({"name": None}, 0), ({"name": ""}, 0)):
            with self.subTest(who=who):
                self.setUp()
                r = self.take(Room([ev(1, "stop-1", **{"from": who})]))
                self.assertEqual((r["ok"], self.places(), [x["from"] for x in r["retained"]]), (True, {SRC: 1}, [""]))
                self.assertEqual([w["data"]["reason"] for w in r["inbox"]["work"].values()], ["viewer_unread"] * taken)

    def test_a_save_refused_whole_keeps_no_claim_of_its_items(self):
        kid = {"text": "hold", "road": "board (signed)", "signed": True, "token": "t"}
        save = {"id": "s1", "kind": "save", "doc": KEY[:-3], "items": {"D1": kid, "D2": "wait"}}
        for data, reason, kw in ((dict(save, key="demo@claude/x:docs/other.md"), "target_mismatch", {}), (dict(save, items=[kid, "wait"]), "invalid_save_items", {}),
                                 (dict(save, doc="demo@bad:docs/backlog/backlog.md"), "invalid_save_doc", {}), (save, "viewer_unread", {"owner_seen": lambda v: None})):
            self.setUp()
            self.take(Room([ev(1, "x", data=data)]), **kw)
            row = inbox.load(self.log)["work"]["pos:%s:1:0" % SRC]["data"]
            self.assertEqual((row["reason"], [w in row["raw"] for w in ("signed", "token", "road", "hold", "wait")]), (reason, [False] * 3 + [True] * 2))

    def test_claims_are_stripped_and_a_stranger_is_refused(self):
        claims = {"id": "c1", "kind": "answer", "key": KEY, "text": "A \ud83d", "road": "board (signed)", "signed": True, "token": "t", "capture_proof": "p"}
        r = self.take(Room([ev(1, "x", data=claims), ev(2, "m1", who="Mallory")]))
        self.assertEqual((r["ok"], r["taken"], r["records"][1]["category"]), (True, ["ev:c1"], "viewer_refused"))
        self.assertEqual((r["inbox"]["work"]["ev:c1"]["data"]["road"], r["inbox"]["work"]["ev:c1"]["data"]["signed"]), ("room", False))
        self.assertGreater(r["inbox"]["work"]["ev:c1"]["received_at"], 1_790_000_000)   # the room's own time of it
        self.assertEqual(r["retained"][0]["data"], {"id": "c1", "kind": "answer", "key": KEY, "text": "A ?"})
        save = {"id": "s1", "kind": "save", "doc": KEY[:-3], "items": {"D1": dict(claims, id="i"), "D2": "hold"}}
        r = self.take(Room([ev(1, "x", data=claims), ev(2, "m1", who="Mallory"), ev(3, "x", data=save)]))
        self.assertEqual(r["retained"][2]["data"]["items"], {"D1": {"id": "i", "kind": "answer", "key": KEY, "text": "A ?"}, "D2": "hold"})


class SavesAndBinding(Case):
    def test_an_event_that_ages_out_after_a_failed_save_still_blocks(self):
        for left in (Room([ev(2)]), Room(odd=lambda n, after, res: {"events": [], "next_after": 1})):
            self.setUp()
            room = Room([ev(1, "stop-1")])
            inbox.replace(self.log, lambda s: br.bound(s, SPACE))   # so the write that fails is the read's own
            with patch.object(durable, "write", side_effect=OSError("disk full")):
                r = self.take(room)
            self.assertEqual((r["ok"], r["blocked"], self.places(), room.calls), (False, ["inbox write uncertain"], {SRC: 0}, [0, 0, 1]))
            self.stops(left, [], 0)

    def test_one_failed_write_is_tried_again_over_the_same_read(self):
        real = durable.write
        for landed in (False, True):   # before its rename, or after it
            self.setUp()
            inbox.replace(self.log, lambda s: br.bound(s, SPACE))
            room, held = Room([ev(1), ev(2, "stop-2")]), []

            def once(*a):
                if held or landed:
                    real(*a)
                if not held:
                    held.append(1)
                    room.events = []
                    raise OSError("disk full")
            with patch.object(durable, "write", once):
                r = self.take(room)
            self.assertEqual((r["ok"], self.places(), sorted(r["inbox"]["work"]), [x["seq"] for x in r["retained"]]), (True, {SRC: 2}, ["ev:stop-2"], [2]))

    def test_a_pass_that_saved_meanwhile_does_no_harm(self):
        for more, ok in ([], True), ([ev(3, "stop-3")], False):
            self.setUp()
            room = Room([ev(1, "stop-1"), ev(2, "stop-2")])

            def race(n, after, res):   # another cache root's pass saves between this read and its save
                if n == 3:
                    self.take(Room(room.events + more))
                return res
            room.odd = race
            r = self.take(room)
            self.assertEqual((r["ok"], self.places(), sorted(r["inbox"]["work"])), (ok, {SRC: 2 + len(more)}, ["ev:stop-%d" % i for i in range(1, 3 + len(more))]))
            self.assertTrue(self.take(Room(room.events + more))["ok"])

    def test_a_torn_inbox_and_a_missing_client_read_nothing(self):
        def boom():
            raise RuntimeError("the key was refused")
        for client in (lambda: None, boom):
            r = br.take_room(self.log, self.cache, client)
            self.assertEqual((r["ok"], r["blocked"], r["read_to_end"]), (False, ["board room client missing"], False))
        self.assertEqual(self.places(), {SRC: 0})   # never read, and known: its pin lost now is no absence
        self.at(1)
        inbox.path(self.log).write_text("{torn")
        self.assertEqual(self.take(Room([ev(1)]))["blocked"], ["inbox unread"])
        self.assertEqual(inbox.path(self.log).read_text(), "{torn")

    def test_only_a_proved_absence_is_no_room(self):
        pin, asked = self.cache / "overview-space.txt", []
        take = lambda: br.take_room(self.log, self.cache, lambda: asked.append(1))
        for raw in (b"\xff\xfe\n", b"", b"  \n", b"short\n", b"two spaces-here\n"):
            pin.write_bytes(raw)
            self.assertEqual((br.binding(self.cache), take()["blocked"]), ((None, False), ["board room binding unread"]), raw)
        pin.unlink()
        pin.symlink_to(T / "nowhere")
        self.assertEqual(br.binding(self.cache), (None, False))
        pin.unlink()
        for raw in (b"", b"\xff\xfe\n", b"no/space/this\n"):
            CONFIG.write_bytes(raw)
            self.assertEqual(br.binding(self.cache), (None, False), raw)
        CONFIG.write_text(SPACE + "\n")
        self.assertEqual(br.binding(self.cache), (SPACE, True))
        CONFIG.unlink()
        CONFIG.symlink_to(T / "nowhere")
        self.assertEqual(br.binding(self.cache), (None, False))
        CONFIG.unlink()
        self.assertEqual(br.binding(self.cache / "never-made"), (None, True))
        lost = self.cache / "lost"
        lost.symlink_to(T / "nowhere")
        self.assertEqual(br.binding(lost), (None, False))
        import helmlib
        with patch.object(helmlib._common(), "CONFIG", T / "never-made"):
            self.assertEqual(br.binding(self.cache), (None, False))
        r = take()
        self.assertEqual((r["ok"], r["absent"], asked, inbox.path(self.log).exists()), (True, True, [], False))

    def test_a_host_with_no_room_still_lists_what_is_owed(self):
        (self.cache / "overview-space.txt").unlink()
        rec = br.board_input._unresolved("log", 10, 0, "corrupt_line", "unknown", "", "{torn")
        inbox.replace(self.log, lambda s: br.board_input.take_classified(s, "log", 0, 10, [rec]))
        r = self.take(Room())
        self.assertEqual((r["ok"], r["absent"], r["read_to_end"], r["unresolved"]), (True, True, True, ["pos:log:10:0"]))

    def test_a_config_folder_that_links_nowhere_is_unread(self):
        (self.cache / "overview-space.txt").unlink()
        folder = CONFIG.parent
        folder.rename(T / "config/helm-aside")
        try:
            folder.symlink_to(T / "nowhere")
            self.assertEqual(br.binding(self.cache), (None, False))
            folder.unlink()
            self.assertEqual(br.binding(self.cache), (None, True))
        finally:
            folder.unlink(missing_ok=True)
            (T / "config/helm-aside").rename(folder)

    def test_a_host_that_had_a_room_and_lost_its_pin_is_no_host_without_one(self):
        br.take_room(self.log, self.cache, lambda: None)
        (self.cache / "overview-space.txt").unlink()
        self.assertEqual(self.take(Room())["blocked"], ["board room binding lost"])

    def test_the_reader_stays_off_the_drain_until_s25(self):
        self.assertNotIn("board_room", (MODULE / "bin/helm_render.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

"""Empty after restart (idea-start S22): one read of the room from zero, each place its run stops, and the pin and the
config read strictly. Shown twice (S31): the losses and the resets that two reads show. No network: a stand-in answers live_events."""
import errno
import json
import os
from pathlib import Path
import sys
import tempfile
import time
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
import board_drain  # noqa: E402
import board_room as br  # noqa: E402
import durable  # noqa: E402

br.STOOD = 0   # the cases' rooms move at once; the record's first day has a case of its own

os.fsync = lambda fd: None   # no case here cuts the power: test_board_inbox.py holds the inbox to its syncs
KEY = "demo@claude/laptop/2026-12-25-backlog:docs/backlog/backlog.md#D1"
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
    def __init__(self, events=(), size=200, odd=None, space=SPACE):
        self.events, self.size, self.odd, self.calls = list(events), size, odd, []
        self.space = space

    def call(self, name, args):
        assert name == "live_events" and args["uuid"] == self.space and args["wait_seconds"] == 0, args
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

    def gaps(self):
        """Each outstanding gap as (its source, its first position, its last)."""
        return sorted(((w["source"], w["data"]["pos"]["first"], w["data"]["pos"]["last"]) for w in inbox.load(self.log)["work"].values()
                       if w["data"].get("reason") == "room_gap"), key=str)

    def loses(self, room, taken, places, gaps):
        """ROOM's two reads agree: TAKEN is what they take beside the records of GAPS, and the next pass has nothing to add."""
        for new in (taken, []):
            r = self.take(room)
            self.assertEqual((r["ok"], r["blocked"], [k for k in r["taken"] if not k.startswith("pos:")]), (False, [br.GAP], new))
            self.assertEqual((self.places(), self.gaps()), (places, sorted(gaps, key=str)))
        return r

    def stops(self, room, taken, at, why=br.STOPPED, whole=None, walks=1, **kw):
        """ROOM's read takes TAKEN and stops at AT for one reason, and the next pass over the same room meets the same place."""
        for new in (taken, []):
            room.calls.clear()
            r = self.take(room, **kw)
            self.assertEqual((r["ok"], r["blocked"], r["taken"], self.places()), (False, [why], new, {SRC: at}))
            self.assertEqual([k for k, w in r["inbox"]["work"].items() if w["data"].get("reason") == "room_gap"], [])
            one = len(room.calls) // walks
            self.assertEqual(room.calls, room.calls[:one] * walks)
            self.assertEqual(room.calls[:one].count(0), 1 + (room.calls[1:one][:1] == [0]))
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

    def test_an_end_that_is_not_the_last_event_read(self):
        said = lambda end: Room(odd=lambda n, after, res: dict({"events": []}, **({} if end is None else {"next_after": end})))
        self.at(5)
        self.assertTrue(self.take(said(5))["ok"])
        for end in (None, -1, "5", True, 5.0):
            self.stops(said(end), [], 5, why=br.UNREAD, whole=False)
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
                    if new:   # the next pass finds the reset, and what the room held before it is saved
                        self.loses(Room(new), ["ev:b-%d" % i for i in range(1, len(new) + 1)], {SRC: 6, SRC + "#2": len(new)}, [(SRC, 6, None)])
                    else:
                        self.stops(Room(new), [], 5, walks=2)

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


class ShownTwice(Case):
    """The second read is made only where the first came to the room's end and does not follow on."""
    def twice(self, first, second):
        """A room that shows FIRST to one walk and SECOND to the next: events, or "down"."""
        walks, real = [], br.read

        def read(*a, **kw):
            walks.append(1)
            return real(*a, **kw)

        def said(n, after, res):
            now = first if len(walks) < 2 else second
            if now == "down":
                return now
            placed, at = [], 0
            for e in now:
                at = e["seq"] if type(e.get("seq")) is int else at + .5
                placed.append((at, e))
            page = [x for x in placed if x[0] > after]
            return {"events": [e for _, e in page], "next_after": max([after] + [int(p) for p, _ in page])}
        with patch.object(br, "read", read):
            return self.take(Room(odd=said))

    def test_a_hole(self):
        r = self.loses(Room([ev(1), ev(2, "stop-2"), ev(4, "stop-4"), ev(5), ev(8)]), ["ev:stop-2", "ev:stop-4"], {SRC: 8}, [(SRC, 3, 3), (SRC, 6, 7)])
        self.assertEqual(([x["seq"] for x in r["retained"]], r["read_to_end"]), ([2, 4], True))   # both reads lack 3: it is gone
        self.assertEqual((r["unresolved"], r["inbox"]["work"]["pos:%s:3:0" % SRC]["at"]), (["pos:%s:3:0" % SRC, "pos:%s:7:0" % SRC], 3))
        r = self.take(Room([ev(4, "stop-4"), ev(5), ev(8), ev(9, "stop-9")]))   # the room goes on, and the gap still blocks
        self.assertEqual((r["ok"], r["blocked"], r["taken"], self.places()), (False, [br.GAP], ["ev:stop-9"], {SRC: 9}))
        inbox.replace(self.log, lambda s: [inbox.settle(s, "pos:%s:%d:0" % (SRC, n), "by-hand", 1) for n in (3, 7)])
        r = self.take(Room([ev(1), ev(2, "stop-2"), ev(4, "stop-4"), ev(5), ev(8), ev(9, "stop-9"), ev(10, "stop-10")]))
        self.assertEqual((r["ok"], r["taken"], self.places(), self.gaps()), (True, ["ev:stop-10"], {SRC: 10}, []))   # settled, known and passed

    def test_a_hole_below_the_saved_position_is_no_loss(self):
        self.at(5)
        r = self.take(Room([ev(3), ev(5), ev(6, "stop-6")]))
        self.assertEqual((r["ok"], r["read_to_end"], r["taken"], self.places()), (True, True, ["ev:stop-6"], {SRC: 6}))
        self.at(5)   # 4 is back on the second read: one of the two is a bad answer, and 6 waits for the next pass
        r = self.twice([ev(3), ev(5), ev(6, "stop-6")], [ev(3), ev(4), ev(5), ev(6, "stop-6")])
        self.assertEqual((r["blocked"], r["read_to_end"], r["taken"], self.places()), ([br.STOPPED], False, [], {SRC: 5}))

    def test_a_first_read_above_one(self):
        r = self.loses(Room([ev(4, "stop-4"), ev(5)]), ["ev:stop-4"], {SRC: 5}, [(SRC, 1, 3)])
        self.assertEqual(r["read_to_end"], True)
        self.loses(Room([ev(9)]), [], {SRC: 9}, [(SRC, 1, 3), (SRC, 6, 8)])
        self.assertFalse(self.take(Room())["ok"])   # emptied since: no fresh baseline
        self.at(5)
        self.loses(Room([ev(7, "stop-7")]), ["ev:stop-7"], {SRC: 7}, [(SRC, 6, 6)])

    def test_an_end_past_the_last_event(self):
        said = lambda end: Room(odd=lambda n, after, res: {"events": [], "next_after": end})
        self.at(5)
        self.loses(said(6), [], {SRC: 6}, [(SRC, 6, 6)])
        for only in (0, 1, 2):   # named by one page alone: the first, the overlapping, the empty one
            self.setUp()
            room = Room([ev(1), ev(2, "stop-2")])
            room.odd = lambda n, after, res, only=only: dict(res, next_after=5) if after == only else res
            self.loses(room, ["ev:stop-2"], {SRC: 5}, [(SRC, 3, 5)])
        self.setUp()   # an event that shows again where it was lost is read, from a new start
        self.take(Room([ev(1)], odd=lambda n, after, res: dict(res, next_after=2)))
        self.loses(Room([ev(1), ev(3)]), [], {SRC: 3}, [(SRC, 2, 2)])   # still gone, at a place known as lost: the room goes on
        self.setUp()
        self.take(Room([ev(1)], odd=lambda n, after, res: dict(res, next_after=2)))
        self.loses(Room([ev(1), ev(2, "late")]), ["ev:late"], {SRC: 3, SRC + "#2": 2}, [(SRC, 2, 2), (SRC, 3, None)])

    def test_a_reset_below_the_saved_position(self):
        said = lambda end: Room(odd=lambda n, after, res: {"events": [], "next_after": end})
        for room, taken, end, gaps in ((Room([ev(1), ev(2, "b-2")]), ["ev:b-2"], 2, []), (Room([ev(2, "b-2")]), ["ev:b-2"], 2, [(SRC + "#2", 1, 1)]),
                                       (said(2), [], 2, [(SRC + "#2", 1, 2)])):
            with self.subTest(gaps=gaps, taken=taken):
                self.at(5)
                self.assertEqual([x["id"] for x in self.take(room)["records"]][:1], ["pos:%s:6:0" % SRC])   # what the pass took names the reset too
                self.at(5)
                self.loses(room, taken, {SRC: 6, SRC + "#2": end}, [(SRC, 6, None)] + gaps)
                r = self.take(Room([ev(1), ev(2, "b-2"), ev(3, "b-3")][0 if taken and not gaps else 2:]))   # the next pass goes on in the new source
                self.assertEqual((r["ok"], r["source"], r["taken"], len(self.gaps())), (False, SRC + "#2", ["ev:b-3"], 1 + len(gaps)))

    def test_an_emptied_room_is_neither_a_loss_nor_a_reset(self):
        self.at(5)
        before = inbox.path(self.log).read_bytes()
        self.stops(Room(), [], 5, whole=False, walks=2)
        self.assertEqual(inbox.path(self.log).read_bytes(), before)
        for then, first, second in (("bad", [], upto(5)), ("reset", [], upto(2)), ("emptied", upto(6), [])):   # one read alone finds it empty
            with self.subTest(then):
                self.at(5)
                r = self.twice(first, second)
                self.assertEqual((r["ok"], self.places(), self.gaps()), (then != "reset", {SRC: 6 if first else 5}, []))
        for left, taken, places, gaps in (([ev(6, "stop-6")], ["ev:stop-6"], {SRC: 6}, []), ([ev(8, "stop-8")], ["ev:stop-8"], {SRC: 8}, [(SRC, 6, 7)]),
                                          ([ev(1, "b-1")], ["ev:b-1"], {SRC: 6, SRC + "#2": 1}, [(SRC, 6, None)])):   # its next event tells which it was
            self.at(5)
            self.take(Room())
            r = self.take(Room(left))
            self.assertEqual((r["ok"], [k for k in r["taken"] if k.startswith("ev:")], self.places(), self.gaps()), (not gaps, taken, places, gaps))

    def test_a_reset_at_the_saved_position(self):
        deep = []
        for _ in range(25):
            deep = [deep]
        for over in ({"at": "2026-12-27T01:00:00.000Z"}, {"name": "_left"}, {"data": {"x": 1}}, {"at": "2026-12-27T01:00:00.000Z", "data": deep}):
            self.setUp()
            was = {"data": deep} if "data" in over and "at" in over else {}
            self.assertTrue(self.take(Room([ev(1, **was)]))["ok"])
            self.assertTrue(self.take(Room([ev(1, **dict(was, **{"from": {"name": "Sammy"}}))]))["ok"])   # a new display name is the same event
            self.loses(Room([ev(1, **over), ev(2, "stop-2")]), ["ev:stop-2"], {SRC: 2, SRC + "#2": 2}, [(SRC, 2, None)])
        self.loses(Room([ev(1, "again")]), ["ev:again"], {SRC: 2, SRC + "#2": 3, SRC + "#3": 1}, [(SRC, 2, None), (SRC + "#2", 3, None)])   # a second one

    def test_a_reset_past_the_saved_position(self):
        self.at(5)
        r = self.loses(Room([ev(i, "new-%d" % i) for i in range(1, 9)]), ["ev:new-%d" % i for i in range(1, 9)], {SRC: 6, SRC + "#2": 8}, [(SRC, 6, None)])
        self.assertEqual(len(r["retained"]), 8)
        for left in ([1, 2, 3, 4, 6], [3, 4]):   # the event there is gone while older ones stand: no room ages out from its middle
            self.at(5)
            self.take(Room([ev(i) for i in left], odd=lambda n, after, res: dict(res, next_after=max(res["next_after"], 5))))
            self.assertIn((SRC, 6, None), self.gaps())

    def test_one_read_that_lacks_the_saved_position_shows_no_reset_alone(self):
        for first in ([ev(4), ev(6), ev(7)], upto(2)):   # one bad answer, and the second read has let 5 age out
            with self.subTest(first=[e["seq"] for e in first]):
                self.at(5)
                r = self.twice(first, [ev(6), ev(7), ev(8, "stop-8")])
                self.assertEqual((r["ok"], r["taken"], self.places(), self.gaps()), (True, ["ev:stop-8"], {SRC: 8}, []))

    def test_a_reset_room_that_was_still_empty_at_the_first_read(self):
        self.at(1)   # the second read shows another event at the saved position, and an empty one says nothing against it
        r = self.twice([], [ev(1, "b-1"), ev(2, "b-2")])
        self.assertEqual((r["blocked"], [k for k in r["taken"] if k.startswith("ev:")], self.places(), self.gaps()),
                         ([br.GAP], ["ev:b-1", "ev:b-2"], {SRC: 2, SRC + "#2": 2}, [(SRC, 2, None)]))

    def test_an_event_that_one_read_alone_shows_where_it_was_lost(self):
        full, short = [ev(1), ev(2, "late"), ev(3)], [ev(1), ev(3)]
        for first, second, blocked, at in ((full, short, [br.STOPPED, br.GAP], 2), (short, full, [br.GAP], 3)):   # a hole known already asks for no second read
            self.setUp()
            self.take(Room([ev(1)], odd=lambda n, after, res: dict(res, next_after=2)))
            r = self.twice(first, second)
            self.assertEqual((r["blocked"], r["taken"], self.places(), self.gaps()), (blocked, [], {SRC: at}, [(SRC, 2, 2)]))
            self.loses(Room(full), ["ev:late"], {SRC: at + 1, SRC + "#2": 3}, [(SRC, 2, 2), (SRC, at + 1, None)])   # and once both show it, it is read

    def test_what_the_old_room_still_showed_before_a_reset_is_taken(self):
        self.at(3)
        r = self.twice([ev(4, "stop-4"), ev(5, "stop-5"), ev(9, "stop-x", seq="2"), ev(7)], [ev(i, "c-%d" % i) for i in range(1, 9)])
        self.assertEqual((r["blocked"], self.places(), self.gaps()), ([br.GAP], {SRC: 6, SRC + "#2": 8}, [(SRC, 6, None)]))
        self.assertEqual([k for k in r["taken"] if k.startswith("ev:")], ["ev:stop-4", "ev:stop-5"] + ["ev:c-%d" % i for i in range(1, 9)])
        self.assertEqual([(w["source"], w["at"]) for w in r["inbox"]["work"].values() if "stop-x" in w["data"].get("raw", "")], [(SRC, 6)])   # no later pass shows it
        self.at(3)   # the first read knew nothing of the new room: what that one lacks is shown once
        r = self.twice([ev(4, "stop-4"), ev(5), ev(7)], [ev(i, "c-%d" % i) for i in range(2, 9)])
        self.assertEqual((r["blocked"], self.places(), self.gaps()), ([br.STOPPED, br.GAP], {SRC: 6, SRC + "#2": 0}, [(SRC, 6, None)]))

    def test_a_reset_between_the_reads_while_a_gap_stands(self):
        new, junk = [ev(i, "c-%d" % i) for i in range(1, 10)], ev(9, "stop-x", seq="2")
        self.at(2)   # the new room shows 3 again as every restarted one does: that is the reset, not a late event
        self.take(Room([ev(1), ev(2), ev(4), ev(5)]))
        r = self.twice([ev(6, "stop-6"), junk, ev(8)], new)
        self.assertEqual((r["blocked"], self.places(), self.gaps()), ([br.GAP], {SRC: 7, SRC + "#2": 9}, [(SRC, 3, 3), (SRC, 7, None)]))
        self.assertEqual([(w["source"], w["at"]) for w in r["inbox"]["work"].values() if "stop-x" in w["data"].get("raw", "")], [(SRC, 7)])
        self.at(2)   # they disagree about the saved position: the next pass tells
        self.take(Room([ev(1), ev(2), ev(4), ev(5)]))
        r = self.twice([ev(5), ev(6, "stop-6"), ev(8)], new)
        self.assertEqual((r["blocked"], self.places(), self.gaps()), ([br.STOPPED, br.GAP], {SRC: 6}, [(SRC, 3, 3)]))

    def test_a_reset_that_the_second_read_alone_shows_stops_the_pass(self):
        new = [ev(1, "new-1"), ev(3, "new-3"), ev(4)]   # 2 is gone while 1 stands: not the room that was read
        for first in ([], [ev(4, "old-4")]):   # an empty one, and one where 2 aged out
            self.at(2)
            r = self.twice(first, new)
            self.assertEqual((r["blocked"], r["taken"], r["read_to_end"], self.places()), ([br.STOPPED], [], False, {SRC: 2}))
            r = self.twice(new, new)
            self.assertEqual((r["taken"][-3:], self.places()), (["ev:new-1", "pos:%s#2:2:0" % SRC, "ev:new-3"], {SRC: 3, SRC + "#2": 4}))
        self.at(1)   # a gap's end has no event to lack
        self.take(Room([ev(1)], odd=lambda n, after, res: dict(res, next_after=2)))
        r = self.twice([], [ev(1), ev(3, "stop-3")])
        self.assertEqual((r["blocked"], r["taken"], self.places()), ([br.GAP], ["ev:stop-3"], {SRC: 3}))

    def test_an_id_the_old_room_used_again_is_a_conflict_beside_a_reset(self):
        self.setUp()
        self.take(Room([ev(1), ev(2, "stop-2"), ev(3)]))
        again = ev(4, "stop-2", data={"id": "stop-2", "kind": "answer", "key": KEY, "text": "other"})
        r = self.twice([again, ev(6)], [ev(1), ev(2)] + [ev(i, "c-%d" % i) for i in range(3, 8)])
        self.assertEqual((r["conflicts"], self.places()), (["pos:%s:4:0" % SRC], {SRC: 5, SRC + "#2": 7}))

    def test_an_event_that_shows_again_inside_a_gap_is_read_from_a_new_start(self):
        whole = [ev(1), ev(2, "stop-2"), ev(3, "stop-3"), ev(4), ev(5)]
        for first, second in ((whole, whole), (whole, whole[3:] + [ev(6)])):   # one read may have let it age out
            self.setUp()
            self.take(Room([whole[0], whole[1], ev(4), ev(5)]))
            r = self.twice(first, second)
            self.assertEqual((r["ok"], "ev:stop-3" in r["taken"], sorted(r["inbox"]["work"])[:2]), (False, True, ["ev:stop-2", "ev:stop-3"]))   # what was taken before is a replay
            self.assertEqual((self.places(), self.gaps()), ({SRC: 6, SRC + "#2": second[-1]["seq"]}, [(SRC, 3, 3), (SRC, 6, None)]))
        for first, second in ((whole, whole[:2] + whole[3:]), (whole[:2] + whole[3:] + [ev(7)], whole + [ev(6), ev(7)])):   # or they disagree about it
            self.setUp()
            self.take(Room([whole[0], whole[1], ev(4), ev(5)]))
            r = self.twice(first, second)
            self.assertEqual((r["blocked"], r["taken"], self.places()), ([br.STOPPED, br.GAP], [], {SRC: 5}))

    def test_a_known_hole_stops_no_later_read(self):
        for settled in (False, True):
            self.setUp()
            self.take(Room([ev(1), ev(2, "stop-2"), ev(5)]))
            if settled:
                inbox.replace(self.log, lambda s: inbox.settle(s, "pos:%s:4:0" % SRC, "by-hand", 1))
            r = self.twice([ev(1), ev(2, "stop-2"), ev(5), ev(6, "stop-6")], "down")
            self.assertEqual((r["ok"], r["read_to_end"], r["taken"], self.places()), (settled, True, ["ev:stop-6"], {SRC: 6}))
            r = self.twice([ev(1), ev(5), ev(6, "stop-6"), ev(7)], "down")   # a wider one is no known hole: 2 may be left out
            self.assertEqual((r["blocked"][0], r["read_to_end"], self.places()), (br.STOPPED, False, {SRC: 6}))
            self.setUp()   # two that touch are one hole to the room
            self.take(Room([ev(1)], odd=lambda n, after, res: dict(res, next_after=2)))
            self.take(Room([ev(1), ev(5)]))
            self.assertEqual(self.gaps(), [(SRC, 2, 2), (SRC, 3, 4)])
            if settled:
                inbox.replace(self.log, lambda s: [inbox.settle(s, "pos:%s:%d:0" % (SRC, n), "by-hand", 1) for n in (2, 4)])
            r = self.twice([ev(1), ev(5), ev(6, "stop-6")], "down")
            self.assertEqual((r["ok"], r["taken"], self.places()), (settled, ["ev:stop-6"], {SRC: 6}))
        self.setUp()   # an event taken inside the hole is no part of a gap
        self.take(Room([ev(1), ev(2, name=None), ev(5)]))
        r = self.twice([ev(1), ev(5), ev(6)], "down")
        self.assertEqual((r["blocked"][0], self.places()), (br.STOPPED, {SRC: 5}))
        self.setUp()   # one that ends the room is known as well
        room = Room([ev(1)], odd=lambda n, after, res: dict(res, next_after=2))
        self.take(room)
        room.calls.clear()
        self.assertEqual((self.take(room)["blocked"], room.calls.count(0)), ([br.GAP], 1 + (room.calls[1:2] == [0])))

    def test_a_read_of_the_room_before_a_reset_is_not_taken_after_it(self):
        self.at(4)
        room, new = Room([ev(5, "old-5"), ev(6, "old-6")]), Room([ev(i, "b-%d" % i) for i in range(1, 5)])

        def race(n, after, res):   # another cache root's pass finds the reset first
            if n == 1:
                self.assertEqual(self.take(new)["blocked"], [br.GAP])
            return res
        room.odd = race
        r = self.take(room)
        self.assertEqual((r["blocked"], r["taken"], [x["seq"] for x in r["retained"]]), ([br.STOPPED, br.GAP], [], [5, 6]))
        self.loses(new, [], {SRC: 5, SRC + "#2": 4}, [(SRC, 5, None)])

    def test_a_gap_of_another_space_does_not_hold_this_room(self):
        inbox.replace(self.log, lambda s: br.board_input.take_classified(s, "room:other-space", 0, 2, [br._gap("room:other-space", 1, 2)], prefix_digest=br.LOST))
        for _ in range(2):
            r = self.take(Room(upto(2)))
            self.assertEqual((r["ok"], r["unresolved"]), (True, ["pos:room:other-space:2:0", "pos:room:other-space:3:0"]))
        self.assertEqual(self.gaps(), [("room:other-space", 1, 2), ("room:other-space", 3, None)])

    def test_a_binding_change_after_look_cannot_advance_a_closed_cursor(self):
        self.at(1)
        read = br.look(Room(upto(3)).call, SPACE, inbox.load(self.log))
        closed = inbox.replace(self.log, lambda s: br.bound(s, "space-s27-away"))
        key = "pos:%s:2:0" % SRC
        self.assertEqual(closed["positions"][SRC], 2)
        inbox.replace(self.log, lambda s: br.take(s, SPACE, read))
        after = inbox.load(self.log)
        self.assertEqual((after["positions"][SRC], after["positions"][SRC + "#2"]), (2, 0))
        self.assertEqual(after["work"][key], closed["work"][key])
        fresh = self.take(Room(upto(3)))
        self.assertEqual((fresh["source"], fresh["end"], self.places()[SRC]), (SRC + "#2", 3, 2))
        self.assertEqual(inbox.load(self.log)["work"][key], closed["work"][key])

    def test_a_room_come_back_to_goes_on_where_it_was_read(self):
        away = "space-s27-away"
        pin = self.cache / "overview-space.txt"
        for now, want, gaps in ((upto(8)[4:], 8, []), ([ev(n, "new-%d" % n) for n in range(5, 9)], 8, [(SRC + "#2", 1, 4)])):
            with self.subTest(gaps=gaps):
                self.setUp()
                pin = self.cache / "overview-space.txt"
                self.assertTrue(self.take(Room(upto(6)))["ok"])
                pin.write_text(away)
                self.take(Room([]))
                pin.write_text(SPACE)
                for _ in range(2):   # events 1 to 4 have aged out: read before, so no loss, unless the room is another now
                    r = self.take(Room(now))
                self.assertEqual((r["source"], self.places()[SRC + "#2"]), (SRC + "#2", want))
                self.assertEqual([g for g in self.gaps() if g[0] == SRC + "#2"], gaps)

    def test_two_cache_roots_with_rooms_of_their_own_leave_each_others_open(self):
        other, theirs = self.cache.parent / "second-cache", "space-s27-theirs"
        other.mkdir(exist_ok=True)
        (other / "overview-space.txt").write_text(theirs)
        def drain(root):
            return br.take_room(self.log, root, lambda: Room(upto(2)))
        drain(other)
        inbox.load(self.log)
        for _ in range(3):
            self.take(Room(upto(2)))
            drain(other)
        here = [k for k in self.places() if k.split("#")[0] == SRC]
        self.assertEqual((here, [k for k in self.places() if theirs in k][0]), ([SRC], "room:" + theirs))
        settled = len(self.gaps())
        br.rooms_file(self.log).write_text("{")   # not known which root holds which room: none is closed
        drain(other), self.take(Room(upto(2)))
        self.assertEqual(len(self.gaps()), settled)

    def test_a_young_record_closes_no_other_roots_room(self):
        other, theirs = self.cache.parent / "second-cache", "room:space-s27-theirs"
        other.mkdir(exist_ok=True)
        (other / "overview-space.txt").write_text(theirs[len("room:"):])
        inbox.replace(self.log, lambda s: br.board_input.take_classified(s, theirs, 0, 2, [], prefix_digest=br._tail(ev(2))))   # an older helm's drain
        clock = [time.time()]
        with patch.object(br, "STOOD", 86400), patch.object(br.time, "time", side_effect=lambda: clock[0]):
            for _ in range(2):
                self.assertTrue(self.take(Room(upto(2)))["ok"])
            self.assertEqual((self.places()[theirs], self.gaps()), (2, []))
            br.take_room(self.log, other, lambda: Room(upto(2), space=theirs[len("room:"):]))
            clock[0] += 2 * 86400
            self.take(Room(upto(2)))   # discovering the second drain day closes nothing
            self.take(Room(upto(2)))
            self.assertEqual([g for g in self.gaps() if g[0] == theirs and g[2] is None], [])
            (other / "overview-space.txt").write_text(SPACE)   # moved for real: closed, now that the record has stood
            self.take(Room(upto(2)))
            self.assertEqual(len([g for g in self.gaps() if g[0] == theirs and g[2] is None]), 1)

    def test_root_lookup_failure_recovers_without_a_gap_epoch_or_save_hold(self):
        other, theirs = self.cache.parent / "lookup-cache", "space-s27-lookup"
        other.mkdir()
        (other / "overview-space.txt").write_text(theirs)
        source = "room:" + theirs
        clock = [time.time()]
        with patch.object(br, "STOOD", 86400), patch.object(br.time, "time", side_effect=lambda: clock[0]):
            self.take(Room(upto(2)))
            read = br.take_room(self.log, other, lambda: Room(upto(2), space=theirs))
            self.assertTrue(read["ok"], read)
            clock[0] += 86400 + 1
            self.take(Room(upto(2)))
            self.take(Room(upto(2)))   # both age and prior drain-day requirements now permit retirement
            self.assertEqual(self.gaps(), [])
            env = {"v": 1, "id": "lookup-go", "kind": "answer", "key": KEY, "hash": "a" * 64,
                   "text": "A", "at": clock[0], "road": "board (signed)"}
            records = br.board_input.classify(env, "signed", "log", 1)

            def pending(s):
                br.board_input.take_classified(s, "log", 0, 1, records)
                inbox.narrow(s, "ev:lookup-go", "yes")
            inbox.replace(self.log, pending)

            def save_eligible():
                by_doc, by_event = board_drain.backlog_envelopes(inbox.load(self.log), True, True, "Sam")
                self.assertEqual(list(by_event), [env["id"]])
                self.assertTrue(by_doc[KEY.rsplit("#", 1)[0]][0][1])   # the same narrowed signed yes
            save_eligible()
            before = br.rooms_file(self.log).read_bytes()
            aside = other.with_name("lookup-aside")
            other.rename(aside)
            other.symlink_to(other.name, target_is_directory=True)
            try:
                with self.assertRaises(OSError) as error:
                    os.stat(other)
                self.assertEqual(error.exception.errno, errno.ELOOP)
                result = self.take(Room(upto(2)))
                self.assertTrue(result["ok"], result)
                self.assertEqual((self.places()[source], self.gaps()), (2, []))
                self.assertEqual(br.rooms_file(self.log).read_bytes(), before)
                save_eligible()
            finally:
                other.unlink()
                aside.rename(other)
            recovered = br.take_room(self.log, other, lambda: Room(upto(3), space=theirs))
            self.assertEqual((recovered["ok"], recovered["source"], recovered["end"]), (True, source, 3))
            self.assertEqual(self.gaps(), [])
            save_eligible()   # no attended settlement was needed
            other.rename(aside)   # a genuinely absent root can still be retired
            self.take(Room(upto(2)))
            self.assertEqual(self.gaps(), [(source, 4, None)])
            self.assertNotIn(str(other), json.loads(br.rooms_file(self.log).read_text())["roots"])

    def test_a_root_that_lost_its_pin_keeps_its_room_open(self):
        other, theirs = self.cache.parent / "pinless-cache", "space-s27-pinless"
        other.mkdir()
        pin, source = other / "overview-space.txt", "room:" + theirs
        pin.write_text(theirs)
        clock = [time.time()]
        with patch.object(br, "STOOD", 86400), patch.object(br.time, "time", side_effect=lambda: clock[0]):
            self.take(Room(upto(2)))
            self.assertTrue(br.take_room(self.log, other, lambda: Room(upto(2), space=theirs))["ok"])
            clock[0] += 86400 + 1
            self.take(Room(upto(2)))
            pin.unlink()
            self.take(Room(upto(2)))   # age and both drain days now allow a closure
            self.assertEqual((self.places()[source], self.gaps()), (2, []))
            pin.write_text(theirs)
            back = br.take_room(self.log, other, lambda: Room(upto(3), space=theirs))
            self.assertEqual((back["ok"], back["source"], back["end"], self.gaps()), (True, source, 3, []))
            pin.unlink()
            other.rmdir()   # the folder removed: the root is retired and its room's tail is owed
            self.take(Room(upto(2)))
            self.assertEqual(self.gaps(), [(source, 4, None)])

    def test_first_drain_after_idle_days_does_not_close_an_unrecorded_live_root(self):
        theirs = "room:space-s27-sleep"
        other = self.cache.parent / "sleeping-cache"
        other.mkdir()
        (other / "overview-space.txt").write_text(theirs[len("room:"):])
        inbox.replace(self.log, lambda s: br.board_input.take_classified(s, theirs, 0, 2, [], prefix_digest=br._tail(ev(2))))
        clock = [time.time()]
        with patch.object(br, "STOOD", 86400), patch.object(br.time, "time", side_effect=lambda: clock[0]):
            for _ in range(3):
                self.assertTrue(self.take(Room(upto(2)))["ok"])
            clock[0] += 3 * 86400
            self.assertTrue(self.take(Room(upto(2)))["ok"])
            self.assertEqual((self.places()[theirs], self.gaps()), (2, []))
            woke = br.take_room(self.log, other, lambda: Room(upto(3), space=theirs[len("room:"):]))
            self.assertTrue(woke["ok"], woke)
            self.take(Room(upto(2)))
            self.assertEqual((self.places()[theirs], self.gaps()), (3, []))
            (other / "overview-space.txt").write_text(SPACE)
            self.take(Room(upto(2)))
            self.assertEqual(self.gaps(), [(theirs, 4, None)])

    def test_older_rooms_record_relearns_drain_days_before_closing(self):
        self.take(Room(upto(2)))
        path = br.rooms_file(self.log)
        old = json.loads(path.read_text())
        old.pop("days", None)
        old["since"] = time.time() - 3 * 86400
        path.write_text(json.dumps(old))
        abandoned = "room:space-s27-older"
        inbox.replace(self.log, lambda s: br.board_input.take_classified(s, abandoned, 0, 0, []))
        clock = [time.time()]
        with patch.object(br, "STOOD", 86400), patch.object(br.time, "time", side_effect=lambda: clock[0]):
            self.take(Room(upto(2)))
            self.assertEqual(self.gaps(), [])
            clock[0] += 86400 + 1
            self.take(Room(upto(2)))
            self.assertEqual(self.gaps(), [])
            self.take(Room(upto(2)))
            self.assertEqual(self.gaps(), [(abandoned, 1, None)])
        self.assertEqual(len(json.loads(path.read_text())["days"]), 2)

    def test_malformed_drain_days_close_no_room(self):
        self.take(Room(upto(2)))
        path = br.rooms_file(self.log)
        record = json.loads(path.read_text())
        abandoned = "room:space-s27-unread"
        inbox.replace(self.log, lambda s: br.board_input.take_classified(s, abandoned, 0, 0, []))
        for days in (None, [True], [-1], [1.5], [1, 1], [2, 1], [1, 2, 3]):
            path.write_text(json.dumps(dict(record, days=days)))
            self.take(Room(upto(2)))
            self.assertEqual(self.gaps(), [], days)

    def test_a_room_is_not_closed_while_its_last_event_cannot_be_kept(self):
        self.take(Room(upto(6)))
        pin, real = self.cache / "overview-space.txt", durable.write
        pin.write_text("space-s27-away")
        def full(p, *a):
            if p == br.rooms_file(self.log):
                raise OSError("disk full")
            return real(p, *a)
        with patch.object(durable, "write", full):
            self.take(Room([]))
        self.assertEqual((self.places()[SRC], self.gaps()), (6, []))
        self.take(Room([]))
        self.assertEqual(self.places()[SRC], 7)
        pin.write_text(SPACE)
        self.take(Room(upto(8)[4:]))
        self.assertEqual([g for g in self.gaps() if g[0] == SRC + "#2"], [])

    def test_a_ring_that_drops_its_oldest_event_between_the_two_reads(self):
        for start, first, last, gap in ((0, 4, 6, (SRC, 1, 3)), (3, 5, 7, (SRC, 4, 4))):   # at the first read, and from a saved position
            with self.subTest(start=start):
                self.at(start) if start else self.setUp()
                now = [ev(i, "stop-%d" % i) for i in range(first, last + 1)]
                r = self.twice(now, now[1:] + [ev(last + 1, "stop-%d" % (last + 1))])
                self.assertEqual((r["blocked"], r["read_to_end"], self.places(), self.gaps()), ([br.GAP], True, {SRC: last + 1}, [gap]))   # it grew, and is the same gap
                self.assertEqual([k for k in r["taken"] if k.startswith("ev:")], ["ev:stop-%d" % i for i in range(first, last + 2)])
                self.assertEqual([x["seq"] for x in r["retained"]], list(range(first, last + 2)))
        self.setUp()   # it moved past all the first read showed
        r = self.twice([ev(4, "stop-4"), ev(5)], [ev(6), ev(7, "stop-7")])
        self.assertEqual((r["blocked"], self.places(), self.gaps(), "ev:stop-4" in r["taken"]), ([br.GAP], {SRC: 7}, [(SRC, 1, 3)], True))
        self.at(3)   # a reset, whose event at the saved position only the first read still shows
        r = self.twice([ev(3, "b-3"), ev(4), ev(5)], [ev(4), ev(5), ev(6)])
        self.assertEqual((r["blocked"], "ev:b-3" in r["taken"], self.places(), self.gaps()),
                         ([br.GAP], True, {SRC: 4, SRC + "#2": 6}, [(SRC + "#2", 1, 2), (SRC, 4, None)]))
        self.setUp()   # the part of a gap that lies past the first read's end is shown once: the next pass records it
        r = self.twice([ev(1), ev(3)], [ev(1), ev(3), ev(6, "stop-6")])
        self.assertEqual((r["blocked"], self.places(), self.gaps()), ([br.STOPPED, br.GAP], {SRC: 3}, [(SRC, 2, 2)]))
        self.loses(Room([ev(1), ev(3), ev(6, "stop-6")]), ["ev:stop-6"], {SRC: 6}, [(SRC, 2, 2), (SRC, 4, 5)])

    def test_a_second_read_that_fails_or_ends_sooner_proves_nothing(self):
        for second in ("down", [], upto(1), [ev(1), ev(2, "stop-2")]):
            for start, first, taken in ((0, [ev(1), ev(2, "stop-2"), ev(4, "stop-4")], ["ev:stop-2"]), (0, [ev(4, "stop-4")], []), (3, [ev(i, "b-%d" % i) for i in range(1, 6)], [])):
                with self.subTest(second=second if second == "down" else len(second), start=start, first=len(first)):
                    self.at(start) if start else self.setUp()
                    r = self.twice(first, second)
                    self.assertEqual((r["ok"], r["blocked"], r["read_to_end"], r["taken"], self.places(), self.gaps()),
                                     (False, [br.STOPPED], False, taken, {SRC: start or 2 * len(taken)}, []))
                    self.assertLessEqual({e["seq"] for e in first if e["name"] == "helm-action"}, {x["seq"] for x in r["retained"]})

    def test_two_reads_that_disagree_save_nothing_past_that_place(self):
        room = [ev(1), ev(2, "stop-2"), ev(3, "stop-3"), ev(4, "stop-4")]
        for first, second, taken, at, gaps in (
                ([room[0], room[2]], room[:3], [], 1, []),   # the second shows what the first lacked
                ([room[0], room[1], room[3]], [room[0], room[3]], ["ev:stop-2"], 2, []),   # and the other way about: the first read's run stands
                ([room[1], room[3]], room[1:], ["ev:stop-2"], 2, [(SRC, 1, 1)]),   # one loss both show, then a place they do not agree on
                ([room[0], ev(3), ev(4)], [ev(1, "b-1"), ev(3), ev(4)], [], 1, []),   # reset between the two
                ([ev(3), ev(4)], [ev(3), ev(4, "b-4")], [], 3, [(SRC, 1, 2)])):
            with self.subTest(first=[e["seq"] for e in first], second=[e["seq"] for e in second]):
                self.setUp()
                r = self.twice(first, second)
                self.assertEqual((r["blocked"], r["read_to_end"], self.places(), self.gaps()), ([br.STOPPED] + [br.GAP] * len(gaps), False, {SRC: at}, gaps))
                self.assertEqual([k for k in r["taken"] if k.startswith("ev:")], taken)
        self.at(3)   # one shows a reset, the other the event that was read there
        r = self.twice([ev(i, "b-%d" % i) for i in range(1, 6)], upto(5))
        self.assertEqual((r["blocked"], r["taken"], self.places()), ([br.STOPPED], [], {SRC: 3}))
        self.at(3)   # reset twice: the old room is gone by both, and the first read's events are saved before the next pass finds the second
        r = self.twice([ev(i, "b-%d" % i) for i in range(1, 6)], [ev(i, "c-%d" % i) for i in range(1, 6)])
        self.assertEqual((r["blocked"], len(r["taken"]), self.places(), self.gaps()), ([br.STOPPED, br.GAP], 6, {SRC: 4, SRC + "#2": 5}, [(SRC, 4, None)]))

    def test_an_entry_with_no_readable_seq_is_kept_with_the_event_after_it(self):
        junk = dict(ev(9, "stop-x", seq="2"), token="t", age_ms=5)
        raw = lambda: [(w["at"], w["data"]["pos"], w["data"]["viewer"]) for w in inbox.load(self.log)["work"].values() if "stop-x" in w["data"].get("raw", "")]
        for first, second, gaps in (([ev(1), junk, ev(2), ev(3)],) * 2 + ([],), ([ev(1), junk, ev(2), ev(3)], upto(3), []), ([ev(2), junk, ev(3)], [ev(2), ev(3)], [(SRC, 1, 1)]),
                                    ([ev(1), ev(3)], [ev(1), junk, ev(3)], [(SRC, 2, 2)]), ([ev(1), junk, ev(3)],) * 2 + ([(SRC, 2, 2)],)):
            with self.subTest(first=len(first), second=len(second), gaps=gaps):
                self.setUp()
                r = self.twice(first, second)   # one read alone may show it
                at = next((a["seq"] for x in (first, second) for e, a in zip(x, x[1:]) if e is junk), None)
                self.assertEqual((r["blocked"], r["read_to_end"], self.places(), self.gaps()), ([br.GAP] * len(gaps), False, {SRC: 3}, gaps))
                self.assertEqual(raw(), [(at, {"at": at, "slot": -1}, "Sam")])
                self.assertNotIn('"token"', json.dumps(r["inbox"]))
                room = Room([e for e in (first if junk in first else second)] + [ev(4)])   # once kept it stops no later run, settled or not
                self.assertEqual((self.take(room)["blocked"], self.places(), len(raw())), ([br.GAP] * len(gaps), {SRC: 4}, 1))
                inbox.replace(self.log, lambda s: [inbox.settle(s, k, "by-hand", 1) for k in list(s["work"])])
                self.assertEqual((self.take(room)["ok"], raw()), (True, []))
        self.setUp()   # a settled one under a new display name is the same entry
        self.take(Room([ev(1), junk, ev(2)]))
        inbox.replace(self.log, lambda s: [inbox.settle(s, k, "by-hand", 1) for k in list(s["work"])])
        r = self.take(Room([ev(1), dict(junk, **{"from": {"name": "sam", "seed": "b"}}), ev(2), ev(3)]))
        self.assertEqual((r["ok"], r["taken"], self.places()), (True, [], {SRC: 3}))
        self.setUp()   # two reads that place it apart keep it at the earlier place, and list the actions in the room's order
        r = self.twice([ev(2, "a-2"), junk, ev(4)], [ev(1, "a-1"), junk, ev(2, "a-2"), ev(4)])
        self.assertEqual((raw()[0][0], [x["seq"] for x in r["retained"]]), (2, [1, 2]))
        for e in ("junk", None, 7, {"seq": None}):
            self.setUp()
            r = self.take(Room([ev(1, "a"), e, ev(2)]))
            self.assertEqual((r["ok"], r["read_to_end"], self.places(), len(r["unresolved"])), (True, False, {SRC: 2}, 1), e)
        self.at(3)   # below the saved position, where no read showed it before: kept with the next event, or it blocks until one comes
        self.stops(Room(upto(2) + [junk, ev(3)]), [], 3, whole=False, walks=2)
        r = self.take(Room(upto(2) + [junk, ev(3), ev(4, "stop-4")]))
        self.assertEqual((r["ok"], self.places(), raw()), (True, {SRC: 4}, [(4, {"at": 4, "slot": -1}, "Sam")]))
        self.setUp()   # one surely not the owner's leaves no work behind, and stops nothing
        r = self.take(Room([ev(1), dict(junk, **{"from": {"name": "Mallory"}}), ev(2)]))
        self.assertEqual((r["ok"], r["read_to_end"], r["unresolved"], self.places()), (True, True, [], {SRC: 2}))

    def test_a_pass_that_saved_between_the_reads_and_the_save_proves_no_loss(self):
        for left in ([ev(1), ev(3)], [ev(1, "b-1")]):
            self.at(1)
            room = Room(left)

            def race(n, after, res):   # another cache root's pass reads the room further on
                if n == 6:
                    self.assertFalse(self.take(Room([ev(1), ev(3), ev(4, "stop-4")]))["ok"])
                return res
            room.odd = race
            r = self.take(room)
            self.assertEqual((r["blocked"], r["taken"], self.places(), self.gaps()), ([br.STOPPED, br.GAP], [], {SRC: 4}, [(SRC, 2, 2)]))

    def test_a_loss_whose_write_failed_once_is_saved_whole_or_not_at_all(self):
        real = durable.write
        for landed in (False, True):
            self.at(5)
            held = []

            def once(*a):
                if held or landed:
                    real(*a)
                if not held:
                    held.append(1)
                    raise OSError("disk full")
            with patch.object(durable, "write", once):
                r = self.take(Room([ev(1, "b-1"), ev(3, "b-3")]))
            self.assertEqual((r["ok"], self.places(), self.gaps()), (False, {SRC: 6, SRC + "#2": 3}, [(SRC + "#2", 2, 2), (SRC, 6, None)]))
            self.assertEqual(sorted(k for k in r["inbox"]["work"] if k.startswith("ev:")), ["ev:b-1", "ev:b-3"])

    def test_a_long_room_with_a_hole_is_compared_quickly(self):
        events = [ev(i) for i in range(1, 9001) if i != 4500]
        r = self.take(Room(events))
        self.assertEqual((self.places(), self.gaps(), r["blocked"]), ({SRC: 9000}, [(SRC, 4500, 4500)], [br.GAP]))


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

    def test_an_entry_with_no_readable_seq_and_nothing_after_it_stops_the_run(self):
        junk = ev(9, "stop-x", seq="2")
        for events, taken, at in (([ev(1, "a"), junk], ["ev:a"], 1), ([junk], [], 0), ([ev(1), dict(junk, seq=True)], [], 1), ([dict(junk, seq=0)], [], 0)):
            with self.subTest(events=[e["seq"] for e in events]):
                self.setUp()
                self.stops(Room(events), taken, at, whole=False)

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
                self.assertEqual([bool(x.get("viewer_unread")) for x in r["retained"]], [bool(taken)])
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
    def test_an_event_that_ages_out_after_a_failed_save_is_a_gap(self):
        for left, end in ((Room([ev(2)]), 2), (Room(odd=lambda n, after, res: {"events": [], "next_after": 1}), 1)):
            self.setUp()
            room = Room([ev(1, "stop-1")])
            inbox.replace(self.log, lambda s: br.bound(s, SPACE))   # so the write that fails is the read's own
            with patch.object(durable, "write", side_effect=OSError("disk full")):
                r = self.take(room)
            self.assertEqual((r["ok"], r["blocked"], self.places(), room.calls), (False, ["inbox write uncertain"], {SRC: 0}, [0, 0, 1]))
            self.loses(left, [], {SRC: end}, [(SRC, 1, 1)])

    def test_one_failed_write_is_tried_again_over_the_same_read(self):
        real = durable.write
        for landed in (False, True):   # before its rename, or after it
            self.setUp()
            self.take(Room([]))   # the room and this cache root are known, so the write that fails is the read's own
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


if __name__ == "__main__":
    unittest.main()

"""lookout_feed.sh's cases: a Watch with its pages set by hand, over a page server that is a class here."""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import sys
import time
import types
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True
KEEL = str(Path(__file__).resolve().parents[1] / "bin/keel")
_loader = importlib.machinery.SourceFileLoader("keel_feed_case", KEEL)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel_feed_case", _loader))
sys.modules["keel_feed_case"] = m
_loader.exec_module(m)
STATE = Path(os.environ["MEMO_STATE_DIR"])
KA, KB = "demo@claude/laptop/a:docs/d.md", "demo@claude/laptop/b:docs/d.md"


def iso(at):
    return dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Sealed(dict):
    """An event of a page this watch does not read: looking at more than its number and its space's id fails the case."""
    def _shut(self, k):
        if k not in ("seq", "space"):
            raise AssertionError("another page's %s was read" % k)

    def __getitem__(self, k):
        self._shut(k)
        return dict.__getitem__(self, k)

    def get(self, k, d=None):
        self._shut(k)
        return dict.get(self, k, d)


class Server:
    """Rooms and the account's feed; `asked` every call made of it. Two numberings, as the real one's are."""
    def __init__(self):
        self.rooms, self.feed, self.asked, self.missed, self.answer = {}, [], [], False, None

    def room(self, space, name, at, **data):
        evs = self.rooms.setdefault(space, [])
        evs.append({"seq": len(evs) + 1, "at": iso(at), "name": name, "from": {"name": "owner"}, "data": data})

    def tell(self, space, name, at, kind=dict, **extra):
        self.feed.append(kind(seq=str(len(self.feed) + 101), space={"id": space, "name": "@o/" + space}, name=name,
                              created_at=iso(at + 0.1), **extra))

    def both(self, space, name, at, **data):
        self.room(space, name, at, **data)
        self.tell(space, name, at)

    def call(self, name, args):
        self.asked.append((name, args.get("uuid") or args.get("after")))
        if name == "live_events":
            evs = [e for e in self.rooms.get(args["uuid"], []) if e["seq"] > args["after"]][:200]   # the server's own cap
            return {"events": evs, "next_after": max([args["after"]] + [e["seq"] for e in evs])}
        if name != "list_events":
            return {"ok": True}
        if self.answer is not None:
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        after = int(args.get("after") or 0)
        evs = [e for e in self.feed if int(e["seq"]) > after][:args["limit"]]
        return {"events": evs, "page": {"next": str(max([after] + [int(e["seq"]) for e in evs]))}, "missed": self.missed, "kept_days": 7}


class Feed(unittest.TestCase):
    def setUp(self):
        for f in STATE.glob("lookout-*"):
            f.unlink()
        self.server, self.said = Server(), []
        self.w = self.watch()

    def watch(self, key="k1", pages=(("sp-a", KA), ("sp-b", KB))):
        w = m.Watch(key)
        w.say = self.said.append
        w._spawn_mark_push = lambda *a: False
        w.pages = {s: {"keys": {k}, "pin": {}, "cursor": 0, "saves": True} for s, k in pages}
        w.cursor = {s: 0 for s in w.pages}
        w.subs = ["sp-a", "sp-b"]
        w.feed.refreshed()
        self.wk = types.SimpleNamespace(live=True, nap=lambda s: None, mcp=self.server, gen=w.gen, init_after=0.0, last_init=0.0, refused=False,
                                        abandoned=False, busy=None, bound=0, fails=0, fail_spaces=set(), backoffs=0, space=None, reading=None)
        return w

    def turn(self, n=1):
        for _ in range(n):
            self.w.feed.poll(self.wk)
            self.w.feed.rooms(self.wk)

    def kept(self):
        return json.loads((STATE / m.WATCH_FEED).read_text())

    def reads(self, space):
        return sum(1 for a in self.server.asked if a == ("live_events", space))

    def run_pass(self, bad=()):
        """What pass_tick does around one pass over what waits."""
        with self.w.lock:
            keys, saves = sorted(self.w.dirty), [k for k, why in self.w.dirty.items() if "a Save," in why]
            self.w.dirty.clear()
            self.w.feed.started(keys, bool(saves))
        self.w.feed.ended(set(bad), time.time())
        return keys

    def test_a_save_told_by_the_feed_is_read_from_its_room_and_handed(self):
        now = time.time()
        self.server.both("sp-a", "memo-open", now - 2)
        self.server.both("sp-a", "memo-save", now - 1, items={"D1": "B"})
        self.turn()
        self.assertEqual(self.w.dirty, {KA: "a Save, seq 2, on page sp-a (feed)"})
        self.assertEqual((self.reads("sp-a"), self.reads("sp-b")), (1, 1))   # sp-b once: no cursor was kept before
        self.assertGreater(self.w.present["sp-a"], now - 3)
        self.turn(3)
        self.assertEqual(self.reads("sp-a"), 1)

    def test_the_cursor_on_disk_waits_for_the_pass(self):
        now = time.time()
        self.server.both("sp-a", "memo-save", now, items={"D1": "B"})   # feed 101
        self.server.both("sp-b", "memo-open", now)                      # feed 102
        self.turn()
        self.assertEqual(self.kept()["cursor"], 100)
        self.assertEqual(self.w.feed.cursor, 102)   # the long-poll itself goes on
        self.assertEqual(self.run_pass(bad=[KA]), [KA])
        self.assertEqual(self.kept()["cursor"], 100)
        self.assertEqual(self.w.feed.due_again(time.time()), [])
        self.assertEqual(self.w.feed.due_again(time.time() + 61), [KA])   # handed again though no one saves again
        self.w.hand([KA], "a Save, whose pass failed, handed again")
        self.turn()
        self.assertEqual(self.kept()["cursor"], 100)
        self.assertEqual(self.run_pass(), [KA])
        self.assertEqual(self.kept()["cursor"], 102)
        self.assertEqual(self.w.feed.due_again(time.time() + 9999), [])

    def test_a_restart_hears_the_save_whose_pass_failed(self):
        self.server.both("sp-a", "memo-save", time.time(), items={"D1": "B"})
        self.turn()
        self.run_pass(bad=[KA])
        self.w = self.watch()   # nothing left in memory: its room cursor is its pin's again
        self.assertEqual(self.w.feed.cursor, 100)
        self.turn()
        self.assertIn(KA, self.w.dirty)

    def test_a_save_that_lands_while_the_pass_runs_is_not_settled_by_it(self):
        self.server.both("sp-a", "memo-save", time.time(), items={"D1": "B"})
        self.turn()
        with self.w.lock:
            self.w.dirty.clear()
            self.w.feed.started([KA], True)
        self.server.both("sp-a", "memo-save", time.time(), items={"D1": "A"})
        self.w.feed.poll(self.wk)   # told of, its room not read yet
        self.w.feed.ended(set(), time.time())
        self.assertEqual(self.kept()["cursor"], 101)
        self.turn()
        self.assertIn(KA, self.w.dirty)
        self.run_pass()
        self.assertEqual(self.kept()["cursor"], 102)

    def test_a_pass_that_never_started_settles_nothing(self):
        self.server.both("sp-a", "memo-save", time.time(), items={"D1": "B"})
        self.turn()
        with self.w.lock:
            self.w.feed.started([KA], True)   # the hand-back leaves the key in `dirty`
            self.w.feed.unstarted()
        self.turn()
        self.assertEqual(self.kept()["cursor"], 100)

    def test_a_save_for_a_doc_with_no_open_item_holds_the_cursor(self):
        self.w.pages["sp-a"]["saves"] = False
        self.server.both("sp-a", "memo-save", time.time(), items={"D1": "B"})
        self.turn(2)
        self.assertEqual((self.w.dirty, self.kept()["cursor"]), ({}, 100))
        self.w.pages["sp-a"]["saves"] = True
        self.w._flush_pending_saves(self.w.pages)
        self.run_pass()
        self.assertEqual(self.kept()["cursor"], 101)

    def test_missed_reads_every_page_once_from_its_own_room(self):
        self.server.both("sp-a", "memo-open", time.time())
        self.turn()
        before = self.reads("sp-a"), self.reads("sp-b")
        self.server.room("sp-b", "memo-save", time.time(), items={"D1": "A"})   # the feed no longer holds it
        self.server.missed = True
        self.turn()
        self.server.missed = False
        self.turn(3)
        self.assertEqual((self.reads("sp-a"), self.reads("sp-b")), (before[0] + 1, before[1] + 1))
        self.assertEqual(self.w.dirty, {KB: "a Save, seq 1, on page sp-b (feed)"})

    def test_another_pages_event_is_dropped_unread(self):
        now = time.time()
        self.server.tell("sp-other", "memo-save", now, kind=Sealed, data={"items": {"D1": "SEALEDWORD"}}, space_title="SEALEDTITLE")
        self.server.both("sp-a", "memo-open", now)
        self.turn(2)
        self.assertNotIn("sp-other", json.dumps(self.kept()) + " ".join(self.said))
        self.assertNotIn(("live_events", "sp-other"), self.server.asked)
        self.assertEqual((self.kept()["cursor"], sorted(self.kept()["carried"])), (102, ["sp-a"]))

    def test_a_page_new_to_the_watch_is_read_for_what_was_dropped_before(self):
        self.w = self.watch(pages=(("sp-a", KA),))
        self.server.both("sp-b", "memo-save", time.time(), items={"D1": "B"})   # before the watch reads its page
        self.turn()
        self.w.pages["sp-b"] = {"keys": {KB}, "pin": {}, "cursor": 0, "saves": True}
        self.w.last_probe["sp-b"] = time.time()   # read while it was watched once before, so its net is not due
        self.server.both("sp-b", "memo-read", time.time())
        self.turn()
        self.assertEqual(self.w.dirty, {KB: "a Save, seq 1, on page sp-b (feed)"})

    def test_an_answer_it_does_not_know_is_never_said(self):
        for odd in ("SEALEDWORD, no JSON at all", {"events": [{"name": "SEALEDWORD"}], "page": {"next": "9"}}, {"ok": "SEALEDWORD"},
                    m.Stop("spacesheep MCP tools/call: an answer that is not JSON: SEALEDWORD")):
            self.server.answer = odd
            self.w.feed.fails = 0
            for _ in range(3):
                self.w.feed.poll(self.wk)
                self.wk.mcp = self.server
        self.assertTrue(any("the account feed" in s for s in self.said))
        self.assertNotIn("SEALED", " ".join(self.said) + str(self.w.last_fail))
        self.assertEqual((self.w.fails, self.w.backoff_until, self.w.feed.cursor), (0, 0.0, None))   # the pages' breaker untouched

    def test_only_a_page_the_feed_has_carried_leaves_the_page_reads(self):
        m.WatchWorker, was = (lambda *a, **k: types.SimpleNamespace(stop=False)), m.WatchWorker
        self.addCleanup(setattr, m, "WatchWorker", was)
        self.server.both("sp-a", "memo-open", time.time())
        self.w.reconcile(time.time())
        self.assertEqual(self.w.plan["holds"], ["sp-a", "sp-b"])
        self.turn()
        self.w.reconcile(time.time())
        self.assertEqual((self.w.plan["holds"], self.w.plan["fed"]), (["sp-b"], ["sp-a"]))
        self.w.subs, self.w.present = [], {}
        self.w.reconcile(time.time())
        kinds = {self.w.poll_choose(time.time() + i * 1000) for i in range(6)}
        self.assertEqual({a for k, a in kinds if k == "unheld"}, {"sp-b"})
        self.w.subs = ["sp-a", "sp-b"]
        self.w.reconcile(time.time() + 56)   # a hold and a stall with no answer
        self.assertEqual((self.w.plan["holds"], self.w.plan["fed"]), (["sp-a", "sp-b"], []))

    def test_a_page_moved_to_another_team_is_shown_again_first(self):
        self.server.both("sp-a", "memo-open", time.time())
        self.turn()
        self.w.pages["sp-a"]["pin"] = {"team_id": "t2"}
        with self.w.lock:
            self.w.feed.refreshed()
            self.assertEqual(self.w.feed.carries(time.time()), set())

    def test_a_page_with_an_event_the_feed_lacked_is_read_on_its_own_again(self):
        self.server.both("sp-a", "memo-open", time.time() - 500)
        self.turn()
        self.server.room("sp-a", "memo-save", time.time() - 120, items={"D1": "B"})
        self.turn()
        self.assertNotIn(KA, self.w.dirty)
        self.w.last_probe["sp-a"] = time.time() - self.w.k["net"] - 1
        self.turn()
        self.assertIn(KA, self.w.dirty)
        self.assertNotIn("sp-a", self.w.feed.carried)
        self.assertIsNone(self.w.feed.cursor)   # a feed begun afresh would be silent past the old one
        self.turn()
        self.assertNotIn("sp-a", self.w.feed.carried)   # barred for the day, whatever the feed's start says

    def test_a_save_its_room_does_not_show_reaches_the_pass(self):
        self.server.tell("sp-a", "memo-save", time.time())
        self.turn()
        self.assertEqual(self.w.dirty, {})
        self.assertIn("sp-a", self.w.feed.asks)
        self.w.feed.owed["sp-a"]["here"] -= 61
        self.w.feed.asks["sp-a"] = (0.0, 5)
        self.w.feed.rooms(self.wk)
        self.assertEqual(self.w.dirty, {KA: "a Save, told by the account feed alone, on page sp-a"})
        self.assertEqual(self.kept()["cursor"], 100)

    def test_an_old_save_past_a_rooms_first_200_events_is_read_to(self):
        now = time.time()
        self.server.both("sp-a", "memo-open", now - 3000)
        self.turn(2)
        for _ in range(250):
            self.server.room("sp-a", "memo-read", now - 1200)
        self.server.both("sp-a", "memo-save", now - 600, items={"D1": "B"})   # feed 102
        self.turn()
        self.assertEqual(self.kept()["cursor"], 101)   # not read to yet: the disk does not pass it
        self.turn()
        self.assertEqual(self.w.dirty, {KA: "a Save, seq 252, on page sp-a (feed)"})
        self.assertEqual(self.run_pass(), [KA])
        self.assertEqual(self.kept()["cursor"], 102)

    def test_a_room_that_fails_a_thousand_times_does_not_end_the_feed(self):
        self.w.feed.asks["sp-a"] = (0.0, 5000)
        self.w._sweep_one = lambda *a, **k: False
        self.w.feed.rooms(self.wk)
        self.assertEqual(self.w.feed.asks["sp-a"][1], 5001)

    def dead(self, *gone):
        """Pages whose every read fails, beside what the server answers for the others."""
        call = self.server.call

        def answer(name, args):
            if args.get("uuid") in gone:
                raise m.Stop("HTTP 403")
            return call(name, args)
        self.server.call = answer

    def read(self, *spaces):
        for s in spaces:
            self.wk.mcp, self.wk.gen = self.server, self.w.gen
            self.w._sweep_one(self.wk, s, held_live=False, how="feed")

    def test_two_dead_pages_do_not_stop_the_others_reads(self):
        self.w = self.watch(pages=(("sp-a", KA), ("sp-b", KB), ("sp-c", "demo@claude/laptop/c:docs/d.md")))
        self.dead("sp-a", "sp-b")
        self.read("sp-a", "sp-b")
        self.w.feed.poll(self.wk)   # the feed answers: the two are down, not Spacesheep
        self.read(*["sp-a", "sp-b"] * 4)
        self.assertEqual((self.w.backoff_until, self.w.backoffs), (0.0, 0))
        self.assertEqual(self.w.feed.shut(time.time()), {"sp-a", "sp-b"})   # each waits on its own
        self.server = Server()
        self.read("sp-a")
        self.assertEqual((self.w.feed.shut(time.time()), self.w.dead), ({"sp-b"}, {"sp-b"}))

    def test_an_outage_still_backs_off_at_its_third_failure(self):
        self.w = self.watch(pages=[("sp-%d" % i, "demo@claude/laptop/%d:docs/d.md" % i) for i in range(5)])
        self.read("sp-4")
        self.dead(*self.w.pages)
        self.read("sp-0", "sp-1", "sp-0")   # one page failing twice counts twice while nothing answers
        self.assertGreater(self.w.backoff_until, time.time())

    def test_where_every_page_is_dead_beside_a_feed_that_answers_the_watch_backs_off(self):
        self.dead("sp-a", "sp-b")
        self.read("sp-a", "sp-b")
        self.w.feed.poll(self.wk)
        self.read("sp-a")
        self.assertGreater(self.w.backoff_until, time.time())

    def tick(self, text="", rc=0, popen=None):
        """One pass_tick round a pass that printed TEXT and ended RC, or that POPEN raises for."""
        def start(*a, **k):
            if popen:
                raise popen
            k["stdout"].write(text)
            k["stdout"].flush()
            return types.SimpleNamespace(poll=lambda: rc, pid=0)
        with unittest.mock.patch.object(m.subprocess, "Popen", start):
            self.w.pass_tick(time.time())

    def test_a_pass_that_did_not_start_keeps_its_saves_reason(self):
        self.server.room("sp-a", "memo-save", time.time(), items={"D1": "B"})
        self.w.events("sp-a", 0, self.server.call("live_events", {"uuid": "sp-a", "after": 0}), "held")
        why = dict(self.w.dirty)
        self.tick(popen=OSError("no process"))
        self.assertEqual(self.w.dirty, why)
        self.tick(rc=3)   # started; its end is read by the next
        self.tick()
        self.assertEqual(self.w.feed.due_again(time.time() + 61), [KA])

    def test_a_doc_the_pass_did_not_read_is_not_taken(self):
        self.server.both("sp-a", "memo-save", time.time(), items={"D1": "B"})
        self.turn()
        self.tick("  %s: not drained (its doc was not read)\n" % KA)
        self.tick()
        self.assertEqual(self.kept()["cursor"], 100)
        self.assertEqual(self.w.feed.due_again(time.time() + 61), [KA])

    def test_a_page_whose_read_stalled_does_not_cut_the_long_poll_short(self):
        self.server.both("sp-a", "memo-open", time.time())
        self.turn(2)
        self.w.feed.asks["sp-a"] = (0.0, 1)
        self.w.poll_stall["sp-a"] = (time.time() + 30, 1)
        waits, call = [], self.server.call
        self.server.call = lambda name, args: waits.append(args.get("wait_seconds")) or call(name, args)
        self.turn()
        self.assertEqual(len(waits), 1)   # its room not read either
        self.assertGreaterEqual(waits[0], 24)

    def test_a_save_a_hold_read_is_handed_again_after_a_failed_pass(self):
        self.server.room("sp-a", "memo-save", time.time(), items={"D1": "B"})
        self.w.events("sp-a", 0, self.server.call("live_events", {"uuid": "sp-a", "after": 0}), "held")
        self.run_pass(bad=[KA])
        self.assertEqual(self.w.feed.due_again(time.time() + 61), [KA])

    def test_the_kept_cursor_is_this_accounts_and_young(self):
        self.server.both("sp-a", "memo-open", time.time())
        self.turn()
        self.assertEqual(self.watch().feed.cursor, 101)
        self.assertIsNone(self.watch(key="k2").feed.cursor)
        row = self.kept()
        for odd in (dict(row, ts=time.time() - 7 * 86400), dict(row, cursor=None), dict(row, carried=[1]), []):
            (STATE / m.WATCH_FEED).write_text(json.dumps(odd))
            self.assertIsNone(self.watch().feed.cursor)


if __name__ == "__main__":
    unittest.main()

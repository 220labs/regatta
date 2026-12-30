"""The board's reading time (board_seen.js, board_seen.py): what counts as a spell, one event an hour, and the rows the room's
events become. No network and no browser: a stand-in answers live_events, and node runs the page's part on a mocked clock."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="board-seen-")
T = Path(SANDBOX.name).resolve()
os.environ.update({"HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT), "CLAUDE_REPOS_JSON": str(T / "repos.json")})
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_board_seen.py")
(T / "config" / "regatta").mkdir(parents=True, exist_ok=True)
(T / "config" / "regatta" / "owner").write_text("Sam\n")
sys.path.insert(0, str(MODULE / "bin"))
import board_seen  # noqa: E402

NOW = 1_800_000_000.0

PAGE = r"""
var fs = require('fs'), vm = require('vm'), say = [];
var clock = 0, tick, listen = {}, store = {}, sent = [], fail = false;
var document = { visibilityState: 'visible', addEventListener: function (t, f) { listen[t] = f; } };
var window = { localStorage: { getItem: function (k) { return store[k] || null; }, setItem: function (k, v) { store[k] = v; } },
  ss: { emit: function (name, data) { sent.push([clock, name, JSON.parse(JSON.stringify(data))]);
    return { then: function (ok, no) { if (fail) no(); } }; } } };
vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), { window: window, document: document, Date: { now: function () { return clock * 1000; } },
  setInterval: function (f) { tick = f; } });
function run(to, every) { for (; clock < to; clock += 15) { if (every && clock % every === 0) listen.wheel({ isTrusted: true }); tick(); } }
clock = 7200;
listen.wheel({ isTrusted: false }); tick();
say.push(sent.length);                         // 0: a script's input is nobody's
run(7500, 60); run(9000, 0);                   // read to 7500, its last input at 7440, then idle
say.push(sent[0]);
run(9300, 60); document.visibilityState = 'hidden'; run(9600, 60); document.visibilityState = 'visible';
run(9900, 60); run(12000, 0);
say.push(sent.slice(1));
fail = true; run(15000, 60); fail = false;
say.push(sent.length, JSON.parse(store['helm-seen']).spells.length > 0);
console.log(JSON.stringify(say));
"""


class Room:
    def __init__(self, *events):
        self.events, self.calls = [dict({"seq": n + 1, "from": {"name": "Sam"}}, **e) for n, e in enumerate(events)], 0

    def call(self, tool, args):
        assert tool == "live_events" and args["wait_seconds"] == 0
        self.calls += 1
        return {"events": [e for e in self.events if e["seq"] > args["after"]][:2], "next_after": 0}


class Cases(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=T))
        os.environ["OWNER_TIME_DIR"] = str(self.dir)

    def rows(self):
        return [json.loads(x) for f in sorted(self.dir.glob("board-*.jsonl")) for x in f.read_text().splitlines()]

    def test_the_rooms_spells_become_rows_once(self):
        def seen(at, *spells, **over):
            return dict({"name": "helm-seen", "at": at * 1000, "data": {"v": 1, "spells": list(spells)}}, **over)
        room = Room({"name": "helm-action", "at": 1, "data": {"spells": [[1, 2]]}}, seen(NOW - 100, [NOW - 900, NOW - 600], [NOW - 500, NOW - 400]),
                    seen(NOW - 90, [NOW - 300, NOW - 200], **{"from": {"name": "Guest"}}),
                    seen(NOW - 80, [5, 4], ["a", 1], [NOW, NOW + 9000], [0, 90000], 7), {"name": "helm-seen", "at": None, "data": None})
        self.assertEqual(board_seen.drain(room, "s", NOW), 2)
        self.assertEqual([(r["end"] - r["start"], len(r)) for r in self.rows()], [(300, 2), (100, 2)])   # the owner's alone, by their times
        calls = room.calls
        self.assertEqual((board_seen.drain(room, "s", NOW + 60), room.calls), (0, calls))   # the hour is not up: no read at all
        self.assertEqual(board_seen.drain(room, "s", NOW + 4000), 0)
        room.events = [dict(seen(NOW + 5000, [NOW + 4100, NOW + 4200]), seq=1, **{"from": {"name": "Sam"}})]   # the room was emptied
        self.assertEqual((board_seen.drain(room, "s", NOW + 8000), len(self.rows())), (1, 3))

    def test_what_a_page_sends_is_bounded(self):
        def seen(spells, **over):
            return dict({"name": "helm-seen", "at": NOW * 1000, "data": {"spells": spells}}, **over)
        huge = 10 ** 400
        room = Room(seen([[-huge, 5 - huge], [huge, huge + 5], [float("nan"), NOW], [True, 2], [NOW - 15 * 86400, NOW - 15 * 86400 + 60], [NOW - 60, NOW - 30]]),
                    seen([[NOW - 9000 + n, NOW - 9000 + n + .5] for n in range(20000)]), seen([[NOW - 5, NOW]], at=(NOW + 9999) * 1000))
        self.assertEqual(board_seen.drain(room, "s", NOW), 1 + 200)
        self.assertEqual(self.rows()[0], {"start": NOW - 60, "end": NOW - 30})

    def test_only_the_owners_own_are_written_by_the_boards_own_judge(self):
        room = Room(*({"name": "helm-seen", "at": (NOW + n) * 1000, "from": frm, "data": {"spells": [[NOW - 60 * n - 30, NOW - 60 * n]]}}
                      for n, frm in enumerate(({"name": "sam"}, {"name": "Sam P"}, {"name": "Guest"}, {"name": 7}, None))))
        names = T / "config" / "keel" / "owner-viewers"
        names.parent.mkdir(parents=True, exist_ok=True)
        names.write_text("sam p\n")
        try:
            self.assertEqual(board_seen.drain(room, "s", NOW), 2)
        finally:
            names.unlink()
        # a list that stands and does not read: who a viewer is cannot be told, so nothing is written and nothing lost
        real, board_seen.board_input.default_owner_seen = board_seen.board_input.default_owner_seen, lambda v: True if v == "sam" else None
        self.setUp()
        try:
            self.assertEqual((board_seen.drain(room, "s", NOW), self.rows()), (0, []))
        finally:
            board_seen.board_input.default_owner_seen = real
        self.assertEqual(board_seen.drain(room, "s", NOW + 4000), 1)

    def test_a_room_that_does_not_read_costs_nothing_and_is_asked_again(self):
        class Bad:
            def call(self, *_a):
                raise RuntimeError("no")
        self.assertEqual(board_seen.drain(Bad(), "s", NOW), 0)
        self.assertEqual((board_seen.drain(None, "s", NOW + 901), self.rows(), [f.name for f in self.dir.iterdir()]), (0, [], ["board-seen.json"]))

    def test_a_failed_read_waits_and_loses_no_event(self):
        def seen(at):
            return {"name": "helm-seen", "at": at, "data": {"v": 1, "spells": [[at - 60, at - 1]]}}
        room, now = Room(seen(NOW - 100)), NOW
        self.assertEqual(board_seen.drain(room, "s", now), 1)
        room = Room(seen(NOW - 100), seen(NOW + 1000), seen(NOW + 3700))

        class Down(Room):
            def call(self, _tool, _args):
                self.calls += 1
                raise RuntimeError("timed out")
        down, now = Down(), NOW + 3600
        for later in (0, 300, 600, 899):   # the passes of a quarter of an hour, one every five minutes
            self.assertEqual(board_seen.drain(down, "s", now + later), 0)
        self.assertEqual(down.calls, 1)
        self.assertEqual(board_seen.drain(down, "s", now + 900), 0)
        self.assertEqual(down.calls, 2)
        self.assertEqual(board_seen.drain(room, "s", now + 1800), 2)   # what came before the outage and in it, once
        self.assertEqual([r["end"] for r in self.rows()], [NOW - 101, NOW + 999, NOW + 3699])
        self.assertEqual(board_seen.drain(room, "s", now + 1800 + 3300), 0)

    def test_a_pass_killed_while_it_reads_has_tried(self):
        class Kill(Room):
            def call(self, _tool, _args):
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            board_seen.drain(Kill(), "s", NOW)
        room = Room()
        self.assertEqual((board_seen.drain(room, "s", NOW + 300), room.calls), (0, 0))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_page_counts_what_was_on_screen_and_touched(self):
        page = T / "page.js"
        page.write_text(PAGE)
        r = subprocess.run(["node", str(page), str(MODULE / "bin" / "board_seen.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        none, first, later, count, kept = json.loads(r.stdout)
        self.assertEqual(none, 0, "a script's own input is nobody's")
        self.assertEqual(first, [7215, "helm-seen", {"v": 1, "spells": [[7200, 7215]]}])
        # one event in the hour after it: the wheel's last turn at 7440 and a minute more, then a visit cut by a hidden tab
        self.assertEqual(later, [[10815, "helm-seen", {"v": 1, "spells": [[7215, 7500], [9000, 9285], [9600, 9900]]}]])
        self.assertEqual((count, kept), (3, True), "a send that failed keeps its spells for the next")

    def test_the_board_carries_it_and_stands_without_it(self):
        import helm_render
        self.assertIn("ss.emit('helm-seen'", helm_render.board_page({}, "Board"))
        with mock.patch.object(board_seen, "HERE", self.dir):
            page = helm_render.board_page({}, "Board")
        self.assertNotIn("helm-seen", page)
        self.assertIn("window.HELM", page)

    def test_the_page_gets_the_script_and_no_way_out_of_it(self):
        self.assertIn("helm-seen", board_seen.script())
        self.assertNotIn("</script", board_seen.script())


if __name__ == "__main__":
    unittest.main()

"""A long-lived `sheep wait` reads sheep.json only when it changed, keeps one pin and never rewrites it for nothing
(laptop-load P13, 2026-12-15), run by sheep_wait.sh.

sheep.json lives under the suite's MEMO_SHEEP_STATE; spacesheep is a stub answering live_events. No network.
"""
import importlib.machinery
import importlib.util
import json
import os
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
for need in ("HOME", "MEMO_SHEEP_STATE", "XDG_STATE_HOME", "REGATTA_CONFIG"):
    if not os.environ.get(need):
        sys.exit(f"sheep_wait.py: {need} is unset — run it through sheep_wait.sh")
sys.path.insert(0, str(D.parents[1] / "regatta" / "tests"))
import own_config  # noqa: E402

own_config.own(str(Path(os.environ["HOME"]).parent), "sheep_wait.sh", extra=("XDG_STATE_HOME", "MEMO_SHEEP_STATE"))
sys.argv = ["keel"]
ld = importlib.machinery.SourceFileLoader("keel", str(D.parent / "bin" / "keel"))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel", ld))
sys.modules["keel"] = k
ld.exec_module(k)

STATE = Path(os.environ["MEMO_SHEEP_STATE"])
FILE = STATE / "sheep.json"
fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}: expected [{want}] got [{got}]")
        fails += 1


parses = [0]
real_pins = k.pins


def counted():
    parses[0] += 1
    return real_pins()


k.pins = counted
real_strict = k.pins_strict


def counted_strict():
    """update_pin's own parse, under its lock."""
    parses[0] += 1
    return real_strict()


k.pins_strict = counted_strict


def stamp():
    st = FILE.stat()
    return (st.st_ino, st.st_size, st.st_mtime_ns)


STATE.mkdir(parents=True, exist_ok=True)
FILE.write_text(json.dumps({"a@main:d.md": {"space": "sp-a", "events_after": 7, "saves": []},
                            "b@main:d.md": {"space": "sp-b", "ss": "x" * 4096}}))

print("== pin_of: parsed once until sheep.json changes")
check(k.pin_of("a@main:d.md").get("space"), "sp-a", "the pin as pins() reads it")
k.pin_of("a@main:d.md")
k.pin_of("a@main:d.md")
check(parses[0], 1, "three asks of an unchanged file parse it once")
got = k.pin_of("a@main:d.md")
got["space"] = "changed by the caller"
got["saves"].append({"seq": 1})
check(k.pin_of("a@main:d.md").get("space"), "sp-a", "a copy: the caller's change never reaches the next ask")
check(k.pin_of("a@main:d.md").get("saves"), [], "a deep copy: nor a change inside it")
k.update_pin("a@main:d.md", lambda p: dict(p, saves=[{"seq": 9, "at": "t"}]))
n = parses[0]
check(k.pin_of("a@main:d.md").get("saves"), [{"seq": 9, "at": "t"}], "update_pin's write is read at the next ask")
check(parses[0], n + 1, "…by one parse")
check(k.pin_of("b@main:d.md").get("space"), "sp-b", "another key reads its own pin")
check(list(k._PIN_OF), ["b@main:d.md"], "one pin kept, never the map")
check(k.pin_of("nobody@main:d.md"), {}, "a key with no pin reads {}")
FILE.rename(STATE / "gone.json")
check(k.pin_of("a@main:d.md"), {}, "no sheep.json reads {}")
(STATE / "gone.json").rename(FILE)


class Room:
    """spacesheep's live_events: EVENTS past `after`, the call's arguments kept."""

    def __init__(self, events=()):
        self.events, self.asked = list(events), []

    def call(self, name, args):
        self.asked.append((name, dict(args)))
        evs = [e for e in self.events if e["seq"] > args["after"]]
        top = max([args["after"]] + [e["seq"] for e in evs])
        return {"events": evs, "next_after": top}


print("== drain_saves: an empty answer leaves sheep.json as it was")
before = stamp()
counts = {}
added = k.drain_saves(Room(), "a@main:d.md", "sp-a", wait=0, counts=counts)
check(added, [], "nothing past the cursor adds nothing")
check(stamp(), before, "sheep.json not rewritten (inode, size and mtime unchanged)")
check(counts, {"opens": 0, "reads": 0, "dropped": 0}, "the counts say nothing was logged")
old = Room([{"seq": 3, "name": k.SAVE_EVENT, "at": "2026-12-15T10:00:00Z", "data": {"answers": {}}}])
check(k.drain_saves(old, "a@main:d.md", "sp-a"), [], "a Save at or below the cursor (7) adds nothing")
check(stamp(), before, "…and writes nothing either")

k.drain_saves(Room(), "b@main:d.md", "sp-b")
check(json.loads(FILE.read_text())["b@main:d.md"].get("events_after"), 0,
      "a pin with no cursor gets its first: the watch baselines a page that has none")
k.pin_of("a@main:d.md")
n = parses[0]
for _ in range(3):
    k.drain_saves(Room(), "a@main:d.md", "sp-a")
check(parses[0], n, "three more empty polls parse the unchanged file no further (the Team seam's reads too)")

print("== drain_saves: an empty answer still writes a held Save the Team seam put further back")
real_seamed = k.team_seamed
k.team_seamed = lambda saves, *a, **kw: [dict(sv, unwired="commit") for sv in saves]
check(k.drain_saves(Room(), "a@main:d.md", "sp-a"), [], "nothing new is returned")
k.team_seamed = real_seamed
check(json.loads(FILE.read_text())["a@main:d.md"]["saves"], [{"seq": 9, "at": "t", "unwired": "commit"}],
      "the held Save's put-back is in the pin")
k.update_pin("a@main:d.md", lambda p: dict(p, saves=[{"seq": 9, "at": "t"}]))

print("== drain_saves: a Save past the cursor is still taken")
room = Room([{"seq": 8, "name": k.SAVE_EVENT, "at": "2026-12-15T10:01:00Z", "from": {"name": "o"},
              "data": {"answers": {"D1": "A"}}}])
added = k.drain_saves(room, "a@main:d.md", "sp-a")
check([sv["seq"] for sv in added], [8], "the new Save is returned")
pin = json.loads(FILE.read_text())["a@main:d.md"]
check((pin["events_after"], [sv["seq"] for sv in pin["saves"]]), (8, [9, 8]), "…written to the pin, the cursor moved")
check(k.pin_of("a@main:d.md").get("events_after"), 8, "pin_of reads the drain's write")

print("== sheep_wait: the loop itself, its page quiet")
k.update_pin("a@main:d.md", lambda p: dict(p, saves=[], url="https://example.invalid/a"))
doc = STATE / "d.md"
doc.write_text("# d\n")
at_poll, before = [], [None]


class Enough(BaseException):   # past the loop's own `except Exception`
    pass


def comments(*a):   # the loop ends on its sixth poll, never on a clock a loaded runner stalls
    at_poll.append(parses[0])
    if len(at_poll) == 1:
        before[0] = stamp()
    if len(at_poll) == 6:
        raise Enough
    return []


stand = {"sheep_where": lambda memo: (doc, STATE, "main", "d.md", "a", "a@main:d.md", None),
         "team_fence": lambda *a: None, "watch_reads": lambda p: None, "sheep_key": lambda: "k",
         "Mcp": lambda *a, **kw: Room(), "sheep_comments": comments, "team_read": lambda *a: False}
kept = {name: getattr(k, name) for name in stand}
for name, fn in stand.items():
    setattr(k, name, fn)
check(k.sheep_wait("d.md", idle=0), 0, "a wait nobody answered ends 0")
try:
    k.sheep_wait("d.md", idle=600, poll=0)
except Enough:
    pass
for name, fn in kept.items():
    setattr(k, name, fn)
check(len(at_poll), 6, "it polled six times")
check(at_poll[-1] - at_poll[0], 0, "no poll after the first parsed sheep.json again")
check(stamp(), before[0], "…and none rewrote it")

print("sheep_wait: all ok" if not fails else "sheep_wait: %d failing" % fails)
sys.exit(1 if fails else 0)

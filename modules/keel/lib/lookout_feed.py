"""The account's event feed behind `keel lookout watch` (docs/lookout-realtime-2026-11-20.md, "The account feed").

One long-poll (`list_events`) says what happened on every page the account owns. The watch takes from it that a page was
saved, read or opened, and no more: a Save is then read from the page's own room, once, by the same read a sweep makes, so
the room's numbers, the marks and the one-doc pass are what they were and there is no second judge (R2).

What holds here:
- A page leaves the per-page reads only once the feed has carried an event of it, and only while the feed answers. Any
  other page is held and swept as before. A carried page is still read once per `net` seconds: a read that finds an event
  the feed never brought sends the page back to the per-page reads for a day.
- The cursor on disk never passes a Save that no one-doc pass has taken: one such Save holds it back, and a pass that
  failed is run again (ended), which a Save read by a hold or the sweep gets too.
- The feed holds every page of the account. An event of a page this watch does not read is dropped on its space's id, its
  data never looked at; no answer of the feed is printed, whatever its shape.

The feed's numbers are the account's own, not a room's, and its times are stamped about 0.1 s after the room's (probed
2027-01-01). Every method named in capitals in its first line is called with the watch's lock held."""
import hashlib
import json
import os
import threading
import time

FILE = "lookout-feed.json"
LIMIT = 200          # the server's own most events a call
QUICK = 3            # failures tried again at once, before the back-off
YOUNG = 60.0         # s: a Save this new that its room does not show yet is asked for again
SLACK = 5.0          # s: two stamps of one event, the room's and the feed's
BARRED = 86400.0     # s: a page the feed missed an event of stays on the per-page reads
AT_ONCE = 5          # pages read between two long-polls


class Feed:
    def __init__(self, watch, path, names, epoch):
        self.w, self.path, self.epoch = watch, path, epoch
        self.save_name, self.read_name, self.open_name = names
        self.key = hashlib.sha256(str(watch.key or "").encode()).hexdigest()[:12]   # a cursor is one account's
        self.file_lock = threading.Lock()
        self.cursor, self.kept, self.whole = None, 7, False   # whole: the last answer reached the feed's end
        self.carried, self.barred = {}, {}   # space → {heard, team}; space → until when it is not taken as carried
        self.owed = {}                       # space → its Saves no pass has taken: {lo, hi, at, here, fresh}
        self.asks = {}                       # space → (when its room is read next, reads made for it)
        self.again = {}                      # doc key → (when its failed pass runs again, failures)
        self.on, self.on_saves, self.on_owed = set(), False, {}   # the running one-doc pass's keys, and their pages' Saves
        self.ok_at = self.until = self.reread_at = 0.0
        self.fails, self.empties, self.written = 0, 0, None
        self.load(time.time())

    # --- on disk ------------------------------------------------------------------------------------------------
    def load(self, now):
        """The last watch's cursor and carried pages; nothing where the file is absent, another account's, or so old
        that the feed no longer keeps what came after it."""
        try:
            d = json.loads(self.path.read_text())
            kept, cursor = int(d["kept"]), int(d["cursor"])
            if d["key"] != self.key or not 0 <= now - float(d["ts"]) < kept * 86400 - 3600:
                return
            carried = {str(s): {"heard": float(c["heard"]), "team": str(c["team"])} for s, c in d["carried"].items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return
        self.cursor, self.kept, self.carried = cursor, kept, carried

    def save(self):
        with self.w.lock:
            if self.cursor is None:
                return
            held = min([self.cursor] + [o["lo"] - 1 for o in self.owed.values()])
            row = {"key": self.key, "kept": self.kept, "cursor": held, "carried": {s: dict(c) for s, c in self.carried.items()}}
        now = time.time()
        with self.file_lock:
            if self.written and self.written[0] == row and now - self.written[1] < 3600:
                return   # written again within the hour all the same: its age says how long the feed went unread
            tmp = self.path.with_name("%s.%d.tmp" % (self.path.name, os.getpid()))
            try:
                tmp.write_text(json.dumps(dict(row, ts=now), sort_keys=True) + "\n")
                tmp.replace(self.path)
                self.written = (row, now)
            except OSError as e:
                self.w.say("the account feed's cursor is not kept (%s): the next watch reads the feed from its start" % e)

    # --- what the watch asks ------------------------------------------------------------------------------------
    def up(self, now):
        return now - self.ok_at <= self.w.k["hold"] + self.w.k["stall"]

    def carries(self, now):
        """LOCKED. The pages the feed stands for now: those it was seen to carry, while it answers. A page with a ship
        whose room was not read from its start yet stays with the reads that do so."""
        pages = self.w.pages or {}
        if not self.up(now):
            return set()
        return {s for s in self.carried if s in pages and not (pages[s].get("ships") and s not in self.w.ship_primed)}

    def spent(self, fed, now):
        """Reads a day the feed takes: its long-poll, and each carried page's net."""
        return 86400.0 / self.w.k["hold"] + len(fed) * 86400.0 / self.w.k["net"] if self.up(now) else 0.0

    def team(self, space):
        pin = ((self.w.pages or {}).get(space) or {}).get("pin") or {}
        return str(pin.get("team_id") or pin.get("team") or "")

    def refreshed(self):
        """LOCKED. The pages were read again: a page that left them, or moved to another Team, is carried only once the
        feed shows it again, and a page whose Save still waits is looked at again."""
        for s in [s for s, c in self.carried.items() if s not in self.w.pages or c["team"] != self.team(s)]:
            del self.carried[s]
        old = time.time() - self.kept * 86400
        for s in [s for s, o in self.owed.items() if o["here"] < old]:
            del self.owed[s]
        for s in self.owed:
            if s in self.w.pages:
                self.asks.setdefault(s, (0.0, 0))

    # --- the one-doc pass --------------------------------------------------------------------------------------
    def started(self, keys, saves):
        """LOCKED, where the pass's keys leave `dirty`. What it drains is in the rooms already."""
        self.on, self.on_saves = set(keys), saves
        self.on_owed = {s: o["hi"] for s, o in self.owed.items() if self.keys(s) & self.on}

    def unstarted(self):
        """LOCKED. The pass never ran; its keys are in `dirty` again."""
        self.on, self.on_owed = set(), {}

    def ended(self, bad, now):
        """The pass is over, BAD the keys whose page it did not take. Theirs run again, 60 s on and then half as often
        each time: an event whose pass failed (lookout.lock held past its wait) used to be dropped."""
        with self.w.lock:
            for k in self.on:
                if k not in bad:
                    self.again.pop(k, None)
                elif self.on_saves or any(k in self.keys(s) for s in self.on_owed):
                    n = self.again.get(k, (0.0, 0))[1]
                    self.again[k] = (now + min(900.0, self.w.k["retry"] * 2 ** min(n, 10)), n + 1)
            on, self.on = self.on, set()
            for s, hi in self.on_owed.items():
                o = self.owed.get(s)
                if o is None or (bad & on and not self.keys(s)) or self.waits(s):
                    continue
                if o["hi"] <= hi:
                    del self.owed[s]
                else:
                    o["lo"] = hi + 1
                    self.asks.setdefault(s, (0.0, 0))
            self.on_owed = {}
        self.save()

    def due_again(self, now):
        with self.w.lock:
            return [k for k, (at, _n) in self.again.items() if at <= now and k not in self.w.dirty and k not in self.on]

    def keys(self, space):
        return set(((self.w.pages or {}).get(space) or {}).get("keys") or ())

    def shut(self, now):
        """LOCKED. The pages whose read stalled: each waits out a back-off of its own."""
        return {s for s, (until, _n) in self.w.poll_stall.items() if until > now}

    def waits(self, space):
        """LOCKED. Whether a doc of the page still waits for a pass, or its Save for a doc with open items."""
        return bool(self.w.pending_saves.get(space)) or any(
            k in self.w.dirty or k in self.again or k in self.on for k in self.keys(space))

    # --- the worker --------------------------------------------------------------------------------------------
    def run(self, wk):
        while wk.live and self.w.pages is None:
            wk.nap(self.w.k["tick"])
        while wk.live:
            self.rooms(wk)
            now = time.time()
            if now < self.until:
                wk.nap(min(self.w.k["tick"], self.until - now))
            elif wk.live:
                self.poll(wk)

    def poll(self, wk):
        """One long-poll, cut short where a room is to be asked again sooner."""
        now = time.time()
        with self.w.lock:
            cursor, more = self.cursor, self.cursor is None or not self.whole
            shut = self.shut(now)
            soon = min([at for s, (at, _n) in self.asks.items() if s in self.w.pages and s not in shut] + [now + self.w.k["hold"]])
        wait = 0 if more else int(max(0, min(25, soon - now)))
        args = {"limit": LIMIT, "wait_seconds": wait, "name": ",".join((self.save_name, self.read_name, self.open_name))}
        if cursor is not None:
            args["after"] = str(cursor)
        wk.refused = False
        res = self.w.sheep(wk, "feed", "list_events", args, wait)
        if not wk.live:
            return
        got = self.take(res) if res is not None else None
        if got is None:
            self.failed("it did not answer" if res is None else "its answer's shape is unknown", res is not None or wk.refused)
            if self.fails % QUICK == 0:
                wk.mcp = None   # an aged client is made once more, after the back-off
            return
        self.save()
        self.empties = 0 if got or more else self.empties + 1
        if not got and time.time() - now < min(wait, 1):   # a server that does not hold the call
            wk.nap(1.0 if self.empties < QUICK else self.w.k["hold"])
        elif not got and wait == 0:
            wk.nap(self.w.k["tick"])

    def take(self, res):
        """The events of one answer, or None for an answer this tool does not know. An event of another page goes no
        further than its space's id."""
        now, opened = time.time(), set()
        try:
            rows = [(int(e["seq"]), str(e["space"]["id"]), e) for e in res["events"]]
            nxt = int(res["page"]["next"]) if rows or res["page"].get("next") is not None else self.cursor or 0
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        with self.w.lock:
            pages = self.w.pages or {}
            old = res.get("missed") is True or self.cursor is None or nxt < self.cursor
            for seq, space, e in rows:
                if space not in pages:
                    continue
                at, name = self.epoch(str(e.get("created_at") or "")) or now, e.get("name")
                if space in self.carried:
                    self.carried[space]["heard"] = max(self.carried[space]["heard"], at)
                elif self.barred.get(space, 0) <= now:
                    self.carried[space] = {"heard": at, "team": self.team(space)}
                    self.asks[space] = (0.0, 0)   # what came before the page was one of ours was dropped
                if name == self.save_name:
                    o = self.owed.setdefault(space, {"lo": seq, "hi": seq, "at": at, "here": now, "fresh": now - at < YOUNG})
                    o.update(lo=min(o["lo"], seq), hi=max(o["hi"], seq))
                    if at > o["at"]:
                        o.update(at=at, here=now, fresh=now - at < YOUNG)
                    self.asks[space] = (0.0, 0)
                elif name in (self.read_name, self.open_name):
                    self.w.present[space] = max(self.w.present.get(space, 0), min(at, now))
                    if name == self.open_name:
                        opened.add(space)
            if old:   # events are gone, or none was read before: every page is read once from its own room
                for s in pages:
                    self.asks.setdefault(s, (0.0, 0))
            self.cursor, self.whole, self.ok_at, self.fails = nxt, len(rows) < LIMIT, now, 0
            if type(res.get("kept_days")) is int and res["kept_days"] > 0:
                self.kept = res["kept_days"]
        for s in sorted(opened):
            self.w._repush_mark(s, now)
        return len(rows)

    def failed(self, why, refused=False):
        """A long-poll that brought nothing: tried again at once twice, then after a back-off. Its pages go back to the
        per-page reads as soon as the feed has been silent for a hold and a stall (up)."""
        with self.w.lock:
            self.fails += 1
            n = self.fails
            secs = 1.0 if n < QUICK and not refused else min(900.0, self.w.k["backoff"] * 2 ** min(max(0, n - QUICK), 10))
            self.until = time.time() + secs
        if n == QUICK or (refused and n == 1):
            self.w.say("the account feed: %s — every page is read on its own until it does" % why)

    def rooms(self, wk):
        """The rooms to read now: those a Save was told of, then those to read once, else a carried page past its net."""
        now = time.time()
        with self.w.lock:
            pages = self.w.pages or {}
            self.asks = {s: a for s, a in self.asks.items() if s in pages}
            shut = self.shut(now)
            due = sorted((s not in self.owed, at, s) for s, (at, _n) in self.asks.items() if at <= now and s not in shut)
            net = [] if due or not self.whole else sorted(
                (self.w.last_probe.get(s, 0), s) for s in self.carries(now) - shut
                if now - self.w.last_probe.get(s, 0) >= self.w.k["net"])
        for row in (due or net[:2])[:AT_ONCE]:
            if not wk.live:
                return
            self.room(wk, row[-1])
        if due:
            self.save()

    def room(self, wk, space):
        """One page's room read at the watch's own cursor for it; then what the feed said of it is settled."""
        w, now = self.w, time.time()
        with w.lock:
            n = self.asks.get(space, (0.0, 0))[1]
            at = w.cursor.get(space), w.ship_scan.get(space)
            mine = (now + min(YOUNG, 2.0 ** min(n, 10)), n + 1)   # set first: a read that fails or stalls is made again
            self.asks[space] = mine
        if not w._sweep_one(wk, space, held_live=False, how="feed") or not wk.live:
            return
        hand, now = set(), time.time()
        with w.lock:
            if self.asks.get(space) == mine:   # else another Save came meanwhile
                del self.asks[space]
            o, page = self.owed.get(space), self.carried.get(space)
            newest = w.room_at.get(space, (0.0, 0.0))   # its newest event's time, its newest Save's
            if o and newest[1] < o["at"] - SLACK and at != (w.cursor.get(space), w.ship_scan.get(space)):
                self.asks[space] = (0.0, 0)   # a room gives 200 events a read: the Save may be on its next page
            elif o and newest[1] < o["at"] - SLACK and o["fresh"]:
                if now - o["here"] < YOUNG:
                    self.asks.setdefault(space, mine)
                else:   # its room never showed it: the pass's own read judges that
                    hand, o["fresh"] = self.keys(space), False
            elif o and not self.waits(space):   # read here or before, and no doc of it waits
                del self.owed[space]
            missed = page and self.whole and page["heard"] + SLACK < newest[0] < self.ok_at - YOUNG
            if missed:
                del self.carried[space]
                self.barred[space] = now + BARRED
                if now - self.reread_at > BARRED:   # a feed that began afresh is silent past an old cursor
                    self.cursor, self.reread_at = None, now
        if hand:
            w.hand(hand, "a Save, told by the account feed alone, on page %s" % space[:8])
        if missed:
            w.say("the account feed did not carry an event of page %s: it is read on its own for a day" % space[:8])

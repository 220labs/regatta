"""One clock for the owner's time: every sign of the owner is an interval on it, with an owner of its own.

    timeline(acts, replies, spans, settings) -> [(start, end, kind, owner)]     one line, nothing on it twice
    day(segments, start, end, sessions)      -> the numbers of one window of it

Pure: no file, no clock, no config but settings(). The model and the owner's words for it: docs/owner-time-2026-12-29.md.
An OWNER is ("session", id) or ("overhead", scope name or None). Times are epoch seconds.

  acts      [(at, session)]           a message typed, a question answered, a dialog clicked. Acts `gap` or less apart are
                                      active whole, the time between two split in half between their sessions; a run's
                                      last act (a lone one is one) gets `block` more, its session's.
  spans     [(start, end, kind, owner)] measured time (recordings, pages, vscode), where it really stood.
  replies   [(at, session, words)]    the last response of a turn, read once at `wpm`. It comes on top: laid whole into free
                                      clock time, never over a typed run, a page or a recording, so it adds in full and
                                      no hour counts twice. Inside VS Code's own focused time it may lie, since that says
                                      somebody was there and not what they did.

Where a reply is laid: with the owner about when it came (a sign within `gap` before it), in the first free time after
it that holds it, so before the next run where it fits and after it where not. Else it waited for the owner: just before
the run they came back with, back to its own time at the earliest, or after that run's start where it does not fit. Laid
at its own hour it would put an agent's night into the owner's. With no sign of them after it yet it is not laid at all: it waits.
"""
import bisect

ORDER = ("recordings", "pages", "typing", "reading", "vscode")   # who holds a second two signs share: the measured first
DEFAULTS = {"block": 5.0, "wpm": 240.0, "gap": 10.0}             # minutes, words a minute, minutes
BOUNDS = {"block": (0, 10), "wpm": (60, 1000), "gap": (1, 60)}
KEY = "plumb/owner-time"                                         # one line: block=5,wpm=240,gap=10, any of them


def settings(common):
    """(the settings, why the key was not taken or ''): a value that does not read leaves every default standing."""
    out = dict(DEFAULTS)
    lines, why = common.config_read(KEY)
    if lines is None and not why:
        return out, ""
    try:
        for part in ",".join(lines or ()).split(","):
            name, eq, value = part.strip().partition("=")
            low, high = BOUNDS[name.strip()]
            if not eq or not low <= float(value) <= high:
                raise ValueError(part)
            out[name.strip()] = float(value)
    except (KeyError, ValueError):
        return dict(DEFAULTS), "%s does not read: the defaults stand" % KEY
    out["block"] = min(out["block"], out["gap"])   # a run's end never reaches into the next run
    return out, ""


def union(intervals):
    """INTERVALS [(a, b)] as disjoint ones, oldest first."""
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        elif b > a:
            out.append([a, b])
    return out


def typed(acts, gap, block):
    """ACTS as [(start, end, "typing", owner)]."""
    acts, out = sorted(set(acts)), []
    for i, (at, session) in enumerate(acts):
        after = acts[i + 1] if i + 1 < len(acts) else None
        if after is None or after[0] - at > gap:
            out.append((at, at + block, "typing", ("session", session)))
        elif after[1] == session:
            out.append((at, after[0], "typing", ("session", session)))
        else:
            half = (at + after[0]) / 2.0
            out += [(at, half, "typing", ("session", session)), (half, after[0], "typing", ("session", after[1]))]
    return [s for s in out if s[1] > s[0]]


class Free:
    """The clock's taken time, to lay a block into what is left."""

    def __init__(self, taken):
        self.taken = union(taken)

    def _take(self, a, b):
        i = bisect.bisect_left(self.taken, [a, a])
        self.taken.insert(i, [a, b])
        if i + 1 < len(self.taken) and self.taken[i + 1][0] <= b:
            self.taken[i][1] = max(b, self.taken.pop(i + 1)[1])
        if i and self.taken[i - 1][1] >= a:
            self.taken[i - 1][1] = max(self.taken[i - 1][1], self.taken.pop(i)[1])
        return a, b

    def _from(self, at):
        """The index of the first taken interval that ends after AT."""
        i = bisect.bisect_left(self.taken, [at, at])
        return i - 1 if i and self.taken[i - 1][1] > at else i

    def after(self, at, need):
        """NEED seconds in the first free time from AT on that holds them whole."""
        for a, b in self.taken[self._from(at):]:
            if a - at >= need:
                break
            at = max(at, b)
        return self._take(at, at + need)

    def before(self, floor, until, need):
        """NEED seconds in the last free time between FLOOR and UNTIL that holds them whole, or None."""
        i = bisect.bisect_left(self.taken, [until, until]) - 1
        while until - need >= floor:
            if i < 0 or self.taken[i][1] <= until - need:
                return self._take(until - need, until)
            until, i = min(until, self.taken[i][0]), i - 1
        return None


def read(replies, held, signs, gap, wpm):
    """REPLIES as [(start, end, "reading", owner)], laid around HELD. SIGNS: the disjoint times the owner was about."""
    free, out = Free(held), []
    starts, ends = [a for a, _b in signs], [b for _a, b in signs]
    for at, session, words in sorted(replies):
        need = words * 60.0 / wpm
        if need <= 0:
            continue
        i = bisect.bisect_right(starts, at)
        about = i > 0 and at - ends[i - 1] <= gap
        if not about and i == len(starts):
            continue
        back = None if about else starts[i]
        laid = free.before(at, back, need) if back is not None else None
        out.append((laid or free.after(at if back is None else back, need)) + ("reading", ("session", session)))
    return out


def timeline(acts, replies, spans, conf):
    """Every sign on one line: [(start, end, kind, owner)], disjoint, oldest first, each second its first kind's in ORDER."""
    gap, block = conf["gap"] * 60, conf["block"] * 60
    spans = [s for s in spans if s[1] > s[0]]
    typing = typed(acts, gap, block)
    held = [s[:2] for s in typing] + [s[:2] for s in spans if s[2] != "vscode"]
    signs = union(held + [s[:2] for s in spans])
    every = typing + spans + read(replies, held, signs, gap, conf["wpm"])
    edges = sorted({t for s in every for t in s[:2]})
    opens, closes = {}, {}
    for n, s in enumerate(every):
        opens.setdefault(s[0], []).append(n)
        closes.setdefault(s[1], []).append(n)
    live, out = set(), []
    for a, b in zip(edges, edges[1:]):
        live -= set(closes.get(a, ()))
        live |= set(opens.get(a, ()))
        if not live:
            continue
        # of one kind's two at once (two pages on two screens) the later opened holds the time
        _a, _b, kind, owner = every[min(live, key=lambda n: (ORDER.index(every[n][2]), -every[n][0], n))]
        if out and out[-1][1] == a and out[-1][2:] == (kind, owner):
            out[-1] = (out[-1][0], b, kind, owner)
        else:
            out.append((a, b, kind, owner))
    return out


def day(segments, start, end, scope_of):
    """One window's seconds: {"total", "kinds": {kind: s}, "overhead": s, "scopes": {name or None: {"min", "own"}}, "sessions":
    {id: s}, "span": (first, last) or None}. SCOPE_OF: a session's scope, or None.

    Overhead is what no session claims. What a scope alone claims is spread evenly over that scope's sessions of the window,
    the rest over all of them, so the sessions' seconds sum to the total; with no session to take it, a scope keeps its own
    and the rest stays with no scope. A scope's `own` is its share of overhead before the spread."""
    kinds, sessions, own, first, last = dict.fromkeys(ORDER, 0.0), {}, {}, None, None
    for a, b, kind, (what, who) in segments:
        a, b = max(a, start), min(b, end)
        if b <= a:
            continue
        first, last = a if first is None else first, b
        kinds[kind] += b - a
        into = sessions if what == "session" else own
        into[who] = into.get(who, 0.0) + b - a
    overhead, scopes = sum(own.values()), {}
    of = {s: scope_of(s) for s in sessions}
    for scope, spent in own.items():
        scopes.setdefault(scope, {"min": 0.0, "own": 0.0})["own"] += spent
        takers = [s for s in sessions if scope is None or of[s] == scope]
        for s in takers:
            sessions[s] += spent / len(takers)
        if not takers:
            scopes[scope]["min"] += spent
    for s, spent in sessions.items():
        scopes.setdefault(of[s], {"min": 0.0, "own": 0.0})["min"] += spent
    return {"total": sum(kinds.values()), "kinds": kinds, "overhead": overhead, "scopes": scopes, "sessions": sessions,
            "span": None if first is None else (first, last)}

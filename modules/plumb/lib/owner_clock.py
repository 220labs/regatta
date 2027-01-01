"""One clock for the owner's time: every sign of the owner is an interval on it, with an owner of its own.

    timeline(acts, spans, settings, scope_of) -> [(start, end, kind, owner)]    one line, nothing on it twice
    day(segments, start, end, scope_of)       -> the numbers of one window of it

Pure: no file, no clock, no config but settings(). The model and the owner's words for it: docs/owner-time-2026-12-29.md.
An OWNER is ("session", id) or ("overhead", scope name or None). Times are epoch seconds.

  acts      [(at, session)]           a message typed, a question answered, a dialog clicked. Acts `gap` or less apart are
                                      active whole, the time between two split in half between their sessions; a run's
                                      last act (a lone one is one) gets `block` more, its session's.
  spans     [(start, end, kind, owner)] measured time (recordings, pages, vscode), where it really stood.

VS Code's focused time is the owner's at work, whatever they did in it, reading included; no reply's length is ever added. They leave it
to look something up and come back, so a break of `gap` or less between two spells of it, or between a spell and an act, is
theirs too. A stretch no session claims goes to the session whose act is nearest in it (worked()).
"""

ORDER = ("recordings", "pages", "typing", "vscode")   # who holds a second two signs share: the measured first
DEFAULTS = {"block": 5.0, "gap": 10.0}                # minutes
BOUNDS = {"block": (0, 10), "gap": (1, 60)}
KEY = "plumb/owner-time"                              # one line: block=5,gap=10, either of them
RETIRED = ("wpm",)                                    # a reading speed, until 2026-12-30: passed over, the rest of the line stands


def settings(common):
    """(the settings, why the key was not taken or ''): a value that does not read leaves every default standing."""
    out = dict(DEFAULTS)
    lines, why = common.config_read(KEY)
    if lines is None and not why:
        return out, ""
    try:
        for part in ",".join(lines or ()).split(","):
            name, eq, value = part.strip().partition("=")
            if name.strip() in RETIRED:
                continue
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


def apart(spans):
    """SPANS as disjoint [(start, end, owner)]: where two lie on one second it is a session's before a scope's before nobody's, then
    the later opened one's, and the outer one goes on after the inner."""
    edges, out = sorted({t for s in spans for t in s[:2]}), []
    for a, b in zip(edges, edges[1:]):
        live = [s for s in spans if s[0] <= a and s[1] >= b]
        if live:
            out.append((a, b, max(live, key=lambda s: (s[3][0] == "session", s[3][1] is not None, s[0]))[3]))
    return out


def worked(acts, spans, gap, scope_of):
    """VS Code's SPANS with the breaks of GAP or less among them and the ACTS filled, as [(start, end, "vscode", owner)]. A break is
    the spell's before it. What no session claims goes to the nearest act of its run: of its scope's sessions where it has a scope."""
    signs = sorted(apart(spans) + [(at, at, None) for at, _s in acts], key=lambda s: s[:2])
    runs, out = [], []
    for a, b, owner in signs:
        if not runs or a - runs[-1]["end"] > gap:
            runs.append({"from": a, "end": a, "pieces": []})
        run = runs[-1]
        if owner is not None:
            run["pieces"].append([a, owner])
        run["end"] = max(run["end"], b)
    acts = sorted(set(acts))
    for run in runs:
        if not run["pieces"]:
            continue   # acts alone: typed() has them
        run["pieces"][0][0] = run["from"]
        near = [x for x in acts if run["from"] <= x[0] <= run["end"]]
        for (a, owner), b in zip(run["pieces"], [p[0] for p in run["pieces"][1:]] + [run["end"]]):
            theirs = [] if owner[0] == "session" else [x for x in near if owner[1] is None or scope_of(x[1]) == owner[1]]
            for i, (at, session) in enumerate(theirs):
                x = a if not i else max(a, (theirs[i - 1][0] + at) / 2.0)
                y = b if i + 1 == len(theirs) else min(b, (at + theirs[i + 1][0]) / 2.0)
                out.append((x, y, "vscode", ("session", session)))
            if not theirs:
                out.append((a, b, "vscode", owner))
    return [s for s in out if s[1] > s[0]]


def timeline(acts, spans, conf, scope_of=lambda _session: None):
    """Every sign on one line: [(start, end, kind, owner)], disjoint, oldest first, each second its first kind's in ORDER."""
    gap, block = conf["gap"] * 60, conf["block"] * 60
    spans = [s for s in spans if s[1] > s[0]]
    every = typed(acts, gap, block) + [s for s in spans if s[2] != "vscode"] + worked(acts, [s for s in spans if s[2] == "vscode"], gap, scope_of)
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

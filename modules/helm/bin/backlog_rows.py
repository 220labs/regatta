"""One durable row per idea in the Course state (idea-start S1). transition() alone changes a row, under
backlog_course.locked(), saved with the input cursor and leases it was judged by. Nothing here reads a clock, the
queue or a note: each fact arrives in an event, and an event that does not fit raises Refused with nothing changed.

A row is found by its note's location (backlog_ideas.identity), so an edited note keeps its stops and spent word. That
digest and these rows stay in the local state file; public() projects neither."""
import copy
import re

import backlog as b
import backlog_ideas as ideas

DAY = 86400
KILL = 90 * DAY            # a kill's cooldown
CLOCKS = 300               # s two hosts' clocks may differ: two events closer than this have no known order
UNANSWERED = 7 * DAY       # a published offer nobody answered is held
SEALS = 3                  # sealed attempts in one generation before a kept choice is asked again
TAPS = ("course", "board", "session")          # roads of a verified choice; "word" is a start word
STOPS = ("hold", "kill", "ambiguous", "unanswered")
OUTCOMES = ("landed", "died", "cancelled")
OFFERED = ("waiting", "go", "refused", "starting")   # states with a current offer; the others have spent theirs
COMMON = set("state at generation revision offer published spent seen worded reoffered due fixed attempts".split())
# when the owner's newest release lifted a stop, and when a kill last ran out by itself: a row without them had neither yet,
# or a release Saved on the page alone, which covers no stop read late
RELEASES = {"released", "kill_released"}
# state: (the fields it must hold, the ones it may), beside COMMON and RELEASES
FIELDS = {"waiting": ((), ("grant", "reserve")), "go": (("grant",), ("reserve",)), "refused": (("why",), ("grant",)),
          "held": (("stop",), ()), "starting": (("attempt",), ("stop",)), "started": (("attempt",), ("stop",)),
          "ended": (("attempt",), ("stop",))}
LIVE = {"starting": "open", "started": "admitted", "ended": "ended"}   # row state: its named attempt's state
# beside the owner's grant: what the start was charged and sized at, the home it is seeded in, its brief's digest, the seed
# git showed for it, and the queue's own single-use grant for that seed
ATTEMPT = set("id generation revision grant usd lines home brief branch tip queue_grant at state job outcome".split())


class Refused(b.ScopeRefused):
    """Fixed, public diagnostic; never carries a path or subprocess output."""


def number(v):
    return type(v) in (int, float) and 0 <= v < 1e15   # neither NaN, an infinity nor an int no float holds


def text(v):
    return isinstance(v, str) and 0 < len(v) <= 200 and v.isprintable()


def need(ok, why="this event does not fit the idea's row"):
    if not ok:
        raise Refused("helm backlog: %s; nothing changed" % why)


def revision(i):
    """What a permission is bound to: the note's words (its key), the proposal, the offered ways and the start stamp."""
    return {"key": i["key"], "binding": ideas.signature(i), "options": list(ideas.options(i)), "start": i.get("start")}


# ---- what a stored row may hold ---------------------------------------------------------------

def _revision(r):
    start = r["start"]
    return (set(r) == {"key", "binding", "options", "start"} and re.fullmatch(r"note-[0-9a-f]{12}", r["key"])
            and re.fullmatch(r"[0-9a-f]{64}", r["binding"]) and 3 <= len(r["options"]) <= 5
            and len(set(r["options"])) == len(r["options"])
            and r["options"][0] == "go" and r["options"][-2:] == ["hold", "kill"]
            and all(re.fullmatch(r"way:[a-z-]+", w) for w in r["options"][1:-2])
            and (start is None or set(start) == {"when", "strength", "mode", "road"} and all(map(text, start.values()))))


def _grant(g, rev, seen):
    return (set(g) == {"choice", "by", "event", "at"} and g["choice"] in rev["options"][:-2]
            and g["by"] in TAPS + ("word",) and g["event"] in seen and number(g["at"]))


def _seed(a):
    """The seed bound to attempt A, all or none of it, and a queue grant for that very seed alone."""
    branch, tip, grant = a["branch"], a["tip"], a["queue_grant"]
    if branch is None:
        return tip is None and grant is None
    return (text(branch) and branch.startswith("claude/") and branch.endswith("-" + a["id"]) and bool(re.fullmatch(r"[0-9a-f]{40}", tip))
            and (grant is None or [grant["attempt"], grant["branch"], grant["seed_tip"]] == [a["id"], branch, tip]))


def _attempt(a, row):
    return (set(a) == ATTEMPT and text(a["id"]) and type(a["generation"]) is int and 1 <= a["generation"] <= row["generation"]
            and _revision(a["revision"]) and _grant(a["grant"], a["revision"], row["seen"])
            and number(a["usd"]) and a["usd"] > 0 and number(a["at"]) and type(a["lines"]) is int and a["lines"] >= 0
            and text(a["home"]) and re.fullmatch(r"[0-9a-f]{64}", a["brief"]) and _seed(a)
            and a["state"] in ("open", "sealed", "admitted", "ended")
            and (a["job"] is None or text(a["job"])) and (a["job"] is None if a["state"] in ("open", "sealed") else True)
            and (a["outcome"] in OUTCOMES if a["state"] == "ended" else a["outcome"] is None))


def _row(r):
    must, may = FIELDS[r["state"]]
    grant, reserve, stop = r.get("grant"), r.get("reserve"), r.get("stop")
    word = grant is not None and grant["by"] == "word"
    named = [a for a in r["attempts"] if a["id"] == r.get("attempt")]
    return (COMMON | set(must) <= set(r) <= COMMON | RELEASES | set(must) | set(may)
            and all(number(r[k]) for k in RELEASES & set(r))
            and all(isinstance(r[k], list) for k in ("spent", "seen", "attempts"))
            and number(r["at"]) and type(r["generation"]) is int and r["generation"] >= 1 and _revision(r["revision"])
            and (bool(re.fullmatch(r"D[1-9]\d*", r["offer"])) if r["state"] in OFFERED else r["offer"] is None)
            and (r["published"] is None or r["offer"] is not None and number(r["published"]))
            and all(re.fullmatch(r"D[1-9]\d*", d) for d in r["spent"]) and all(map(text, r["seen"]))
            and len(set(r["seen"])) == len(r["seen"]) and all(type(r[k]) is bool for k in ("worded", "reoffered", "fixed"))
            # an instant is the owner's fixed one, or a spoken word's wait, which ends with that word
            and (number(r["due"]) if r["fixed"] else r["due"] is None or word and number(r["due"]))
            and ("grant" not in r or _grant(grant, r["revision"], r["seen"]))
            and ("reserve" in r) == word and (not word or r["worded"] and r["state"] != "refused")
            and (reserve is None or set(reserve) == {"event", "usd"} and reserve["event"] == grant["event"]
                 and number(reserve["usd"]) and reserve["usd"] > 0)
            and (r["due"] is not None if r["state"] == "go" and word or r["state"] == "waiting" and grant and not word else True)
            and ("why" not in r or text(r["why"]))
            and ("stop" not in r or set(stop) == {"kind", "at", "event", "killed"} and stop["kind"] in STOPS
                 and number(stop["at"]) and stop["event"] in r["seen"]
                 and (stop["killed"] == stop["at"] if stop["kind"] == "kill" else stop["killed"] is None or number(stop["killed"])))
            and all(_attempt(a, r) for a in r["attempts"])
            and (len(named) == 1 and named[0]["state"] == LIVE[r["state"]] and named[0]["generation"] == r["generation"]
                 if r["state"] in LIVE else all(a["state"] in ("sealed", "ended") for a in r["attempts"])))


def check(state):
    """STATE's rows, whole or not at all: one bad row stops every admission, for no row may read as an absent one."""
    if type(state.get("version")) is not int or state["version"] not in (1, 2) or ("ideas" in state) != (state["version"] == 2):
        raise Refused("helm backlog: Course state version unreadable; no words taken")
    rows = state.get("ideas", {})
    try:
        ok = isinstance(rows, dict) and all(re.fullmatch(r"[0-9a-f]{64}", k) and _row(r) for k, r in rows.items())
        for names in ([r["revision"]["key"] for r in rows.values()], [a["id"] for r in rows.values() for a in r["attempts"]],
                      [d for r in rows.values() for d in r["spent"] + ([r["offer"]] if r["offer"] else [])]):
            ok = ok and len(names) == len(set(names))
        ok = ok and all(int(d[1:]) < state["next_id"] for d in names)   # the offers, the last list above
    except (TypeError, KeyError, AttributeError, ValueError):   # a field of another shape
        ok = False
    if not ok:
        raise Refused("helm backlog: an idea's row is unreadable; no words taken")
    return state


# ---- the transitions --------------------------------------------------------------------------

def _clear(r, state, due=True):
    """R in STATE with the last state's own fields dropped; DUE drops the instant too, else a spoken wait's alone."""
    for k in ("grant", "reserve", "why", "stop", "attempt"):
        r.pop(k, None)
    if due or not r["fixed"]:
        r.update(due=None, fixed=False)
    r["state"] = state


def _spend(r):
    if r["offer"]:
        r["spent"].append(r["offer"])
    r.update(offer=None, published=None)


def _offer(d, r):
    _spend(r)
    r["offer"] = "D%d" % d["next_id"]
    d["next_id"] += 1


def _wait(d, r):
    _clear(r, "waiting")
    _offer(d, r)


def _settle(r, at):
    """A granted row goes, unless its instant is still ahead or its spoken wait has none yet."""
    later = r["due"] > at if r["due"] is not None else r["grant"]["by"] == "word"
    r["state"] = "waiting" if later else "go"


def _propose(d, r, e):
    if r["revision"] == e["revision"]:
        return
    r["revision"] = copy.deepcopy(e["revision"])
    if r["state"] in ("waiting", "go", "refused"):
        _wait(d, r)


def _published(d, r, e):
    if r["offer"] == e["offer"] and r["published"] is None:
        r["published"] = e["at"]


def _numbered(d, r, e):
    """Another number the idea was asked under (a release's, one from before the rows): a stop on it finds the row."""
    if e["offer"] != r["offer"] and e["offer"] not in r["spent"]:
        r["spent"].append(e["offer"])


def _choose(d, r, e):
    need(r["state"] in ("waiting", "go", "refused") and e["offer"] == r["offer"], "this answer is not on the current offer")
    need(e["by"] in TAPS and e["choice"] in r["revision"]["options"][:-2], "this answer picks nothing the offer holds")
    if r["state"] == "go":   # the same answer sent again changes nothing; another one waits for a stop
        need(r["grant"]["choice"] == e["choice"], "another choice already stands")
        if r["grant"]["by"] != "word":
            return
    _clear(r, "go", due=False)
    r["grant"] = {"choice": e["choice"], "by": e["by"], "event": e["id"], "at": e["at"]}
    _settle(r, e["at"])


def _word(d, r, e):
    """A start word counts once in a row's life, and only on a clean wait: read anywhere else it is spent unused."""
    if r["worded"] or r["state"] != "waiting" or "grant" in r:
        r["worded"] = True
        return
    r.update(worded=True, due=e.get("due"), fixed=bool(e.get("fixed")), reserve={"event": e["id"], "usd": e["usd"]},
             grant={"choice": "go", "by": "word", "event": e["id"], "at": e["at"]})
    _settle(r, e["at"])


def _defer(d, r, e):
    need(r["state"] == "go" and r["due"] is None and number(e["due"]) and e["due"] > e["at"], "a start is timed once, ahead")
    r.update(due=e["due"], fixed=True, state="waiting")


def _due(d, r, e):
    need(r["state"] == "waiting" and "grant" in r and r["due"] is not None and e["at"] >= r["due"], "this start is not due")
    r["state"] = "go"


def _retry(d, r, e):
    need(r["state"] == "refused" and "grant" in r, "no choice stands to try again")
    r.pop("why")
    _settle(r, e["at"])


def _start(d, r, e):
    need(r["state"] == "go")
    r["attempts"].append({"id": e["attempt"], "generation": r["generation"], "revision": copy.deepcopy(r["revision"]),
                          "grant": r["grant"], "usd": e["usd"], "lines": e["lines"], "home": e["home"], "brief": e["brief"],
                          "branch": None, "tip": None, "queue_grant": None, "at": e["at"], "state": "open", "job": None, "outcome": None})
    _clear(r, "starting", due=False)
    r["attempt"] = e["attempt"]


def _open(r, e):
    a = next((x for x in r["attempts"] if x["id"] == e["attempt"]), None)
    need(r["state"] == "starting" and a and a["state"] == "open", "this attempt is not waiting for the queue")
    return a


def _seeded(d, r, e):
    """The seed git showed for the open attempt, bound once. A stop that came meanwhile changes nothing of that fact."""
    a = _open(r, e)
    need(a["branch"] is None or [a["branch"], a["tip"]] == [e["branch"], e["tip"]], "another seed is bound to this attempt")
    a.update(branch=e["branch"], tip=e["tip"])


def _queue_grant(d, r, e):
    """The one grant this attempt is put in the queue by, kept before the put: another would be another first put."""
    a = _open(r, e)
    need("stop" not in r and a["revision"] == r["revision"], "a stop or an edit came after this attempt began")
    need(a["branch"] is not None and a["queue_grant"] in (None, e["grant"]), "no seed, or another grant, is bound to this attempt")
    a["queue_grant"] = copy.deepcopy(e["grant"])


def _refuse(d, r, why, keep):
    """KEEP is the tapped grant a later pass may retry. A grant that is not kept is asked afresh, a word's too: its offer
    may show an older proposal, and its seven days ran while nobody owed an answer."""
    dropped = "grant" in r and not keep
    _clear(r, "refused", due=False)
    r["why"] = why
    if keep:
        r["grant"] = keep
    if dropped:
        _offer(d, r)


def _fail(d, r, e):
    need(r["state"] in ("waiting", "go"))
    grant = r.get("grant")
    _refuse(d, r, e["why"], grant if e.get("keep") and grant and grant["by"] != "word" else None)


def _lifts(stop, e):
    """Whether E, a later word of the owner's, may lift STOP: never inside a kill's cooldown, nor written before it."""
    need(stop["killed"] is None or e["at"] >= stop["killed"] + KILL, "a kill lasts its full cooldown")
    need(e["at"] > stop["at"], "a stop stands that is no older than this word")


def _hold(r, stop):
    _clear(r, "held")
    _spend(r)
    r["stop"] = stop


def covered(r, kind, at):
    """Whether a stop of KIND given at AT was over before it was read: words that hold, surely older than the owner's last
    release; a kill, once a release or its own expiry came after its whole cooldown. In any other order the stop stands."""
    if kind == "kill":
        return max(r.get("released", 0), r.get("kill_released", 0)) >= at + KILL
    return kind in ("hold", "ambiguous") and at + CLOCKS < r.get("released", 0)


def cut(state, now):
    """Drop release times beyond the clock allowance; only a smaller lead can be clamped to NOW."""
    for r in state.get("ideas", {}).values():
        for k in RELEASES & set(r):
            if r[k] > now + CLOCKS:
                del r[k]
            else:
                r[k] = min(r[k], now)
    return state


def _lifted(r, key, at):
    r[key] = max(r.get(key, 0), at)


def _stop(d, r, e):
    need(e["kind"] in STOPS)
    if covered(r, e["kind"], e["at"]):
        return   # its id is recorded as seen
    if e["kind"] == "unanswered":
        need(r["state"] in ("waiting", "refused") and "grant" not in r and r["published"] is not None
             and e["at"] >= r["published"] + UNANSWERED, "this offer's seven days have not run out")
    stop = {"kind": e["kind"], "at": e["at"], "event": e["id"], "killed": e["at"] if e["kind"] == "kill" else None}
    if r["state"] in ("waiting", "go", "refused"):
        return _hold(r, stop)
    # The newest stop stands, whatever order they are read in; a kill's cooldown runs on under a later hold.
    both = [s for s in (r.get("stop"), stop) if s]
    r["stop"] = dict(max(both, key=lambda s: (s["at"], s["kind"] != "kill")),
                     killed=max((s["killed"] for s in both if s["killed"] is not None), default=None))


def _release(d, r, e):
    need(r["state"] == "held")
    _lifts(r["stop"], e)
    owners = e.get("by") in TAPS and bool(e.get("id"))
    need(r["stop"]["kind"] == "kill" or owners, "a hold needs the owner's release")
    if not e.get("pulled"):   # a page Save's own instant is not known here: a stop given before its pull may be the newer word
        _lifted(r, "released" if owners else "kill_released", e["at"])
    _wait(d, r)


def _proof(d, r, e):
    """The queue's word on one attempt. Its charge follows its state, so a proof read twice counts once."""
    a, to = next((x for x in r["attempts"] if x["id"] == e["attempt"]), None), e["event"]
    need(a, "this proof names no attempt of the idea")
    if a["state"] == to or a["state"] == "ended" and to == "admitted":
        return
    need(a["generation"] == r["generation"], "this proof is of an earlier generation")
    need(to != "sealed" or a["state"] == "open", "a run that was admitted cannot be sealed unused")
    a.update(state=to, job=e["job"] if to == "admitted" else a["job"], outcome=e["outcome"] if to == "ended" else None)
    stop, named = r.get("stop"), r.get("attempt") == a["id"]
    if to == "sealed":
        if r["state"] != "starting" or not named:
            return
        if stop:
            return _hold(r, stop)
        tries = sum(x["state"] == "sealed" and x["generation"] == r["generation"] for x in r["attempts"])
        same = a["revision"] == r["revision"]
        r["grant"] = a["grant"]
        _refuse(d, r, e["why"], a["grant"] if same and tries < SEALS and a["grant"]["by"] != "word" else None)
        if not same:
            r.update(due=None, fixed=False)
    elif r["state"] != "ended" and (r["state"] != "started" or named):
        _clear(r, "started" if to == "admitted" else "ended", due=False)
        _spend(r)
        r["attempt"] = a["id"]
        if stop:
            r["stop"] = stop


def _next(d, r, e):
    need(r["state"] == "ended" and e.get("clean") is True and all(a["state"] in ("sealed", "ended") for a in r["attempts"]),
         "the idea's last run is not known to be over")


def _reoffer(d, r, e):
    _next(d, r, e)
    # every run of this generation, not the named one alone: a sealed seed taken by hand may have landed beside it
    over = {a["outcome"] for a in r["attempts"] if a["generation"] == r["generation"] and a["state"] == "ended"}
    need(not r["reoffered"] and "stop" not in r and over == {"died"}, "only a run that died is offered again, once")
    r.update(generation=r["generation"] + 1, reoffered=True)
    _wait(d, r)


def _again(d, r, e):
    _next(d, r, e)
    need(e["by"] == "session", "only an attended Go starts an ended idea again")
    if "stop" in r:
        _lifts(r["stop"], e)
        _lifted(r, "released", e["at"])
    r["generation"] += 1
    _wait(d, r)
    _choose(d, r, dict(e, offer=r["offer"]))


EVENTS = {"propose": _propose, "published": _published, "numbered": _numbered, "choose": _choose, "word": _word, "defer": _defer, "due": _due,
          "retry": _retry, "start": _start, "seeded": _seeded, "queue_grant": _queue_grant, "fail": _fail, "stop": _stop, "release": _release, "admitted": _proof,
          "sealed": _proof, "ended": _proof, "reoffer": _reoffer, "again": _again}
NAMED = ("choose", "word", "stop", "again")   # an owner's input carries its own id, so its replay is known


def transition(state, identity, event):
    """Apply EVENT ({"event", "at", …}) to one idea's row in STATE: True when it changed anything, Refused (and STATE as
    it was) when it does not fit. A replayed event id is dropped before it is read."""
    try:
        return _apply(state, identity, event)
    except (KeyError, TypeError, AttributeError) as e:
        raise Refused("helm backlog: an idea's event lacks a field or holds one of another shape; nothing changed") from e


def _apply(state, identity, event):
    need("ideas" in state, "the ideas are not migrated yet")
    kind, ident = event["event"], event.get("id")
    need(kind in EVENTS and number(event["at"]) and (kind not in NAMED or text(ident)))
    row = copy.deepcopy(state["ideas"].get(identity))
    draft = {"version": 2, "next_id": state["next_id"], "ideas": dict(state["ideas"])}
    if row is None:
        need(kind == "propose", "no row holds this idea")
        row = dict(state="waiting", generation=1, revision=copy.deepcopy(event["revision"]), offer=None, published=None,
                   spent=[], seen=[], worded=False, reoffered=False, due=None, fixed=False, attempts=[])
        _offer(draft, row)
    elif ident is not None and ident in row["seen"]:
        return False
    else:
        if ident is not None:
            row["seen"].append(ident)
        EVENTS[kind](draft, row, event)
        if row == state["ideas"][identity]:
            return False
    row["at"] = max(row.get("at", 0), event["at"])   # a stop read late is no newer change
    draft["ideas"][identity] = row
    check(draft)
    state.update(next_id=draft["next_id"], ideas=draft["ideas"])
    return True


def ledger_stop(state, identity, key, taken, at):
    """A stop from the ledger at its own time, after the kill it was given under; AT where it has none."""
    word, when, killed = taken.get("word"), taken.get("at"), taken.get("killed")
    kind, row = word if word in ("hold", "kill") else "ambiguous", state["ideas"][identity]
    if taken.get("why") == "unanswered for seven days" and number(when) and when > UNANSWERED + 1 and not number(killed) \
            and not taken.get("earlier") and row["state"] == "waiting" and "grant" not in row and row["published"] is None:
        transition(state, identity, {"event": "published", "at": when - UNANSWERED - 1, "offer": row["offer"]})   # a second for rounding
        kind = "unanswered"
    if number(killed):
        transition(state, identity, {"event": "stop", "id": "s4:kill:" + key, "at": killed, "kind": "kill"})
    when = when if number(when) else at
    for event in taken.get("earlier") or []:   # stops the ledger's last one replaced: their resend is known, the last one stands
        transition(state, identity, {"event": "stop", "id": event, "at": when - 1, "kind": "ambiguous"})
    transition(state, identity, {"event": "stop", "id": taken["event"] if text(taken.get("event")) else "s4:" + key,
                                 "at": when, "kind": kind})


def migrate(state, items, at):
    """Give STATE its rows, once, from the ideas as they read now: a stop comes with its own time, a word nobody can
    read is held, and a Go or a way is left for the caller to verify, its idea asked meanwhile. `words` stays as it is.
    Returns the idea keys with a word that no item answers to (an edited note's), which only the caller can place."""
    if state["version"] == 2:
        return []
    draft, keys = dict(copy.deepcopy(state), version=2, ideas={}), set()
    for i in items:
        identity, key = i.get("identity"), i["key"]
        if identity is None:
            continue
        need(identity not in draft["ideas"] and key not in keys, "two ideas share one identity")
        keys.add(key)
        transition(draft, identity, {"event": "propose", "at": at, "revision": revision(i)})
        if key not in draft["words"]:
            continue
        taken = draft["words"][key] if isinstance(draft["words"][key], dict) else {}
        if taken.get("word") != "go" and not re.fullmatch(r"way:[a-z-]+", str(taken.get("word"))):
            ledger_stop(draft, identity, key, taken, at)
    state.update(draft)
    return sorted(k for k in state["words"] if k.startswith("note-") and k not in keys)

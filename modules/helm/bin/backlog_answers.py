"""What an answer says to an idea's row (idea-start S2): the one reading that page Saves, commits on the Course branch, a
doc that does not parse and `helm backlog hold` share. A listed word grants only on the row's current question; anything
else the owner may have said stops the idea, on an old page too. Rows change through backlog_rows.transition alone; the
caller holds backlog_course.locked() and saves."""
import hashlib
import re
import time
import uuid

import backlog_ideas as ideas
import backlog_rows as rows

LETTERS = "ABCDE"
RELEASE = ("release", "hold")
STOPS = ("hold", "kill", "ambiguous")
KEY = re.compile(r"(?:^|· )(note-[0-9a-f]{12})$")
YES = re.compile(r"a|go|release|way:[a-z-]+")
TICK = 1e-5   # s between two commits of one second: a stop and a release are ordered by their instants
UNPICKED = "answer picks no offered idea word; held until released"
CHANGED = "another choice already stood on this idea; held until released"
ROOM = "a Go, a way or a release needs an owner commit; refused"
STALE = "this idea's question is no longer open; answer its current one"
LATER = "a hold no older than this release stands on the question; release it again"
SIGNED = "a stop signed after this page stands on the question; answer again from its current page"
KEPT = "no idea reads under this key now; its stop waits until one does; if the note was edited, stop it under its current key"
UNKNOWN = "answer names no idea this Course holds; refused"
LOST = "an earlier answer matches no idea as its note reads now; answer it again under its current key"
WHYS = (UNPICKED, CHANGED, ROOM, STALE, LATER, KEPT, UNKNOWN, LOST, SIGNED)


def key_of(title):
    m = KEY.search(title or "")
    return m[1] if m else None


def row_of(state, key):
    """(identity, row) of the idea that reads as KEY now, else (None, None)."""
    return next(((n, r) for n, r in state.get("ideas", {}).items() if r["revision"]["key"] == key), (None, None))


def lease_of(state, ident):
    return next((r for r in state["numbers"].values() if r["id"] == ident), None)


def note_of(state, ident, title):
    """The note a question asks about: its title's, else its number's lease's, whose title was edited or does not read."""
    return key_of(title) or next((key_of(k) for k, r in state["numbers"].items() if r["id"] == ident), None)


def named(state, ident, key=None):
    """Every idea a question's number or its title names: a number is never given twice, and an edited note's old title
    is known by the number alone. A title that was edited to name another idea names both."""
    lease = lease_of(state, ident) or {}
    return [n for n, r in state.get("ideas", {}).items()
            if ident and (ident == r["offer"] or ident in r["spent"]) or n == lease.get("idea") or key == r["revision"]["key"]]


def is_idea(state, ident, title):
    """Whether a question is an idea's. A number leased to another kind of item never is, whatever its title was edited to."""
    if ident and any(r["id"] == ident and not key_of(k) for k, r in state["numbers"].items()):
        return False
    return bool(note_of(state, ident, title) or named(state, ident))


def offered(lease, options):
    """The words a question offered: its lease's, or an old question's own where they read as an idea's."""
    if lease:
        return tuple(lease.get("options") or RELEASE)
    words = tuple(w for _, w in options)
    whole = words == RELEASE or 3 <= len(words) <= 5 and words[0] == "go" and words[-2:] == ("hold", "kill") \
        and all(re.fullmatch(r"way:[a-z-]+", w) for w in words[1:-2])
    return words if whole else ()


def asked(lease, title, options):
    """The words the question TITLE offered. A number from before the rows was a go's and then its release's, so a page
    showing the other question than the lease's is read by its own options."""
    action = (title or "").partition(":")[0]
    return offered(None if lease and action in ("go", "release") and action != lease["action"] else lease, options)


def read(answer, options, words):
    """The offered word ANSWER is, whole: the word itself or its bare letter. "ambiguous" is all else, a yes with words
    after it and a letter over options that are not the offered ones included; a plain hold or kill needs no options."""
    a = answer.strip().lower()
    if a in ("hold", "kill"):
        return a
    listed = dict(zip(LETTERS, words))
    if not words or [tuple(o) for o in options] != list(listed.items()):
        return "ambiguous"
    return a if a in words else listed.get(a.upper(), "ambiguous")


def said(ident, answer):
    """The event of a stop typed in a question's box: the same words on the same number are one stop, on whatever road
    and however often an open tab sends them again, bar a stop the board committed, which is known by its event."""
    return "said:%s:%s" % (ident, hashlib.sha256(" ".join(answer.split()).lower().encode("utf-8", "replace")).hexdigest()[:16])


def event_of(ident):
    """The name an idea's row knows board event IDENT by, for good, on the writer's road and its commit's alike."""
    name = "board:" + ident
    return name if rows.text(name) else "board:#" + hashlib.sha256(ident.encode("utf-8", "surrogatepass")).hexdigest()


def known(state, event, targets, key):
    """Whether EVENT was taken before by an idea its number names, TARGETS or the ledger's KEY: in a row, or in
    the ledger where it waits for its note or was released there. An id reused on another idea is no replay. A number that
    names nothing by now, its lease ended, is known by the id alone."""
    everywhere, mine, lifted = not targets and not key, state.get("ideas", {}), state.get("lifted", {})
    held = [w for k, w in state["words"].items() if isinstance(w, dict) and (everywhere or k == key)]
    return any(event in ids for ids in [*(mine[n]["seen"] for n in (mine if everywhere else targets)),
                                        *(ids for k, ids in lifted.items() if everywhere or k == key),
                                        *([w.get("event"), *(w.get("earlier") or [])] for w in held)])


def typed(state, ident, targets, answer, word, at, over=False):
    """Stop TARGETS by the words typed on question IDENT: "new", "stands" where they already did, or None. Words an idea took before
    and has moved on from (released, stopped elsewhere, or asked about since) are an open tab's resend: they say nothing new.
    Said again after other words on the same number (words that stop, until the idea is released, or a yes that refused_yes()
    kept) they are a change of mind, a stop of its own. A plain hold on the release question of the standing stop answers it:
    the question keeps its number, and its box the hold. While that question is
    still the leased one, its words said again after its release stop anew. OVER: the box shows a release that no pass
    may have read, and these words are later than it."""
    base, heard = said(ident, answer), None
    for n in targets:
        row = state["ideas"][n]
        before = [e for e in row["seen"] if e == base or e.startswith(base + ":")]
        later = max((k for k, e in enumerate(row["seen"]) if e.startswith("other:%s:" % ident)), default=-1)
        minded = before and row["seen"].index(before[-1]) < later
        if rows.covered(row, word, at):   # over already: seen, under a name of its own where words said again would count as older than a yes
            if not before:
                stop(state, [n], word, at, base if later < 0 else "late:" + base)
            continue
        stands, asks = (row.get("stop") or {}).get("event", ""), lease_of(state, ident) or {}
        again = not stands and row["state"] == "waiting" and asks.get("action") == "release" and asks.get("idea") == n
        if stands in before and not over:
            heard = heard or "stands"
        elif not before or over or again or minded or stands.startswith("said:%s:" % ident) \
                and not any(r.get("stop") == stands for r in state["numbers"].values()):
            stop_on(state, ident, [n], word, at, "%s:%d" % (base, len(before)) if before else base)
            heard = "new"
    return heard


def refused_yes(state, ident, at):
    """The owner's Saved yes on question IDENT, refused: an idea with a Go or a run keeps that it came after the stops said
    there. With neither, a later release and Go would be the newer words, and the stop said again an open tab's resend."""
    for n in named(state, ident):
        row = state["ideas"][n]
        if "stop" in row or "grant" not in row and "attempt" not in row:   # a stopped run is as a held idea: its release is newer
            continue
        stops = sum(e.startswith("said:%s:" % ident) for e in row["seen"])
        rows.transition(state, n, {"event": "numbered", "at": at, "offer": ident, "id": "other:%s:%d" % (ident, stops)})


def killed(taken):
    """When a ledger's word was, or was given under, a kill; None where it was not."""
    at = (taken.get("at") if taken.get("word") == "kill" else taken.get("killed")) if isinstance(taken, dict) else None
    return at if rows.number(at) else None


def record(state, key, word, at, sha=None, event=None):
    """A stop in the ledger, for an idea with no row yet: settle() spends it when the note reads. A kill's cooldown runs on
    under a later stop, and EVENT names the words, so their resend is known afterwards; `earlier` keeps the ones it replaces."""
    old = state["words"].get(key)
    was, old = killed(old), old if isinstance(old, dict) else {}
    earlier = [e for e in [*(old.get("earlier") or []), old.get("event")] if e and e != event]
    state["words"][key] = {"word": word, "at": at, "sha": sha, **({"event": event} if event else {}), **({"earlier": list(dict.fromkeys(earlier))} if earlier else {}),
                           **({"killed": was} if word != "kill" and was is not None and at < was + rows.KILL else {})}


def stop(state, targets, word, at, event):
    """Hold (or kill) every idea of TARGETS, whatever offer the answer was on; whether a row took it, and no release covers it."""
    return any([rows.transition(state, n, {"event": "stop", "kind": word, "at": at, "id": event})
                and not rows.covered(state["ideas"][n], word, at) for n in targets])


def stop_on(state, ident, targets, word, at, event):
    """stop() by an answer to question IDENT, typed or the board's. A plain hold on the release question of the standing
    stop answers it: the question keeps its number, and its box the hold."""
    asks, took = lease_of(state, ident) or {}, False
    for n in targets:
        row = state["ideas"][n]
        stands = (row.get("stop") or {}).get("event")
        answers_it = word == "hold" and asks.get("idea") == n and (
            asks.get("stop") == stands if stands else row["state"] == "waiting" and asks.get("action") == "release")
        if stop(state, [n], word, at, event):
            took = True
            if answers_it:
                asks.update(stop=state["ideas"][n]["stop"]["event"], kept=True)
    return took


def asked_now(lease, row, ident):
    """What the question on number IDENT asks of ROW now: (the row's offer it answers, the stop it would release). A lease
    from before the rows, whose page a refused push or a session's word left live, still asks what the row does while the
    proposal, or the stop it was shown for, is the same."""
    stop_ = row.get("stop") or {}
    if lease.get("idea"):
        return ident, lease.get("stop")
    return (row["offer"] if lease.get("proposal") == row["revision"]["binding"] else None,
            stop_.get("event") if lease["action"] == "release" and stop_ and stop_["at"] <= lease["seen"] else None)


def standing(row):
    """The choice that stands on ROW's question, or None: a Go's, and a tapped one's that waits for its time or is tried
    again. A start word's wait takes any choice: a Go there is Start now, or keeps the clock time the word named and then stands."""
    grant = (row or {}).get("grant")
    return grant["choice"] if grant and (row["state"] == "go" or grant["by"] != "word") else None


def take(state, ident, title, answer, options, at, event, owner, live, sha=None, floor=0, saved=False, board=None):
    """One answer read from the Course branch; why it did not stand as given, or None. OWNER: its commit is the owner's.
    LIVE: its number was leased when it was written. FLOOR: the newest instant among the commits before its own. A stop is no older
    than that, whatever its clock said; a yes or a release keeps its own time, so that a wrong clock never lifts a stop.
    SAVED: its commit took it in from the page (a Save or a comment), so its time is the pull's, not the owner's.
    BOARD: the board event its commit ties to this very question, as event_of() names it. An idea that knows that event took
    it already, at the writer or by another commit, and may have been released since; any other event is a word of its own."""
    key, lease = key_of(title), lease_of(state, ident)
    word = read(answer, options, asked(lease, title, options))
    if board:
        both, note = named(state, ident, key), note_of(state, ident, title)
        if all(board in state["ideas"][n]["seen"] for n in both) if both else note and known(state, board, [], note):
            stands = (state.get("ideas", {}).get((lease or {}).get("idea")) or {}).get("stop") or {}
            if word == "hold" and stands.get("event") == board and lease["action"] == "release":
                lease.update(stop=board, kept=True)   # the writer took it and left the question open: its commit answers it (stop_on)
            return None
        event = board
    said_here, stopped = said(ident, answer) if ident and not board else event, max(at, floor)
    if "ideas" not in state:
        return _unmigrated(state, key, lease, word, stopped if word in STOPS else at, sha, owner, live, said_here)
    targets = named(state, ident, key)
    if not targets:
        if word in STOPS and note_of(state, ident, title):
            record(state, note_of(state, ident, title), word, stopped, sha, said_here)
            return KEPT
        return UNKNOWN
    if word in STOPS:
        heard = typed(state, ident, targets, answer, word, stopped) if ident and not board else stop_on(state, ident, targets, word, stopped, event)
        return UNPICKED if word == "ambiguous" and heard else None
    if any(event in state["ideas"][n]["seen"] for n in targets):
        return None
    row, choice = state["ideas"][targets[0]], word != "release"
    if choice and len(targets) == 1 and standing(row) == word and row["offer"] == ident and row["grant"]["by"] != "word":
        return None   # the choice that stands, whoever wrote it again: a pass's own render writes it as its letter
    if not owner:
        return ROOM
    if len(targets) > 1 or not live or not lease or key != row["revision"]["key"]:
        return STALE
    offer, lifts = asked_now(lease, row, ident)
    if not choice and lifts and "stop" not in row:
        return None   # its release counted already: a Save sends every box of the page again
    if (offer is None) if choice else lifts is None or lifts != (row.get("stop") or {}).get("event"):
        return STALE
    if choice and offer == row["offer"] and standing(row) not in (None, word):
        if board:   # two answers to one question: neither starts anything
            stop(state, targets, "ambiguous", stopped, event)
        else:
            typed(state, ident, targets, answer, "ambiguous", stopped)
        return CHANGED
    try:
        rows.transition(state, targets[0], {"event": "choose", "offer": offer, "choice": word, "by": "course", "at": at, "id": event}
                        if choice else {"event": "release", "by": "course", "at": at, "id": event, "pulled": saved})
    except rows.Refused:
        return STALE if choice else LATER
    if not choice:
        state["asked"].pop(key, None)   # a fresh question, with its own seven days
    return None


def _unmigrated(state, key, lease, word, at, sha, owner, live, event):
    """Before the rows exist the ledger holds the word for settle() to import: a stop as it stands, a yes to verify."""
    mine = next((k for k, r in state["numbers"].items() if r is lease and key_of(k)), None)
    if not key and not mine:
        return UNKNOWN
    taken = state["words"].get(key)
    taken = taken if isinstance(taken, dict) else {}
    if word in STOPS:
        for k in {key or mine, mine or key}:
            record(state, k, word, at, sha, event)
        return UNPICKED if word == "ambiguous" else None
    if not owner:
        return ROOM
    if not lease or not live or key != mine or (word == "release") != (lease["action"] == "release"):
        return STALE
    if word == "release":
        if killed(taken) is not None and at < killed(taken) + rows.KILL:
            return STALE
        if taken.get("word") in STOPS and rows.number(taken.get("at")) and taken["at"] >= at:
            return LATER
        lifted = [e for e in [*(taken.get("earlier") or []), taken.get("event")] if e]
        if lifted:   # settle() gives them to the row, so an open tab's resend is known there too
            state.setdefault("lifted", {}).setdefault(key, []).extend(lifted)
        state["words"].pop(key, None)
        state["asked"].pop(key, None)
    elif taken and not YES.fullmatch(str(taken.get("word"))) and not (
            taken.get("word") == "kill" and killed(taken) is not None and at >= killed(taken) + rows.KILL):
        return STALE
    else:
        state["words"][key] = {"word": word, "at": at, "sha": sha, "proposal": lease["proposal"]}
    return None


def session_stop(state, key, word, now, identity=None):
    """A hold or a kill typed in an attended session: "row" when an idea took it, found by KEY or by IDENTITY where no pass
    has read its note's edit yet; "kept" when it waits in the ledger; None where nothing answers to KEY."""
    targets = named(state, (state["numbers"].get(key) or {}).get("id"), key) \
        or [n for n in state.get("ideas", {}) if n == identity]
    if targets:
        stop(state, targets, word, now, "session:" + uuid.uuid4().hex)
        return "row"
    if key in state["numbers"] or key in state["words"]:
        record(state, key, word, now, event="session:" + uuid.uuid4().hex)
        return "kept"
    return None


# ---- a pass brings each idea it read to its row ------------------------------------------------

def settle(items, state, now, whole, proved, preview=False):
    """Give each idea in ITEMS its row as the note and the proposal read now, with the clock's own events; an idea that can
    have none leaves ITEMS. The first WHOLE read makes the rows, once. Returns why ideas left, or None. PROVED(key, taken)
    says whether the branch still shows the owner giving a word from before the rows."""
    mine = [i for i in items if i.get("kind") == "idea"]
    known = [i.get("identity") for i in mine if i.get("identity")]
    why = None
    if len(known) != len(set(known)):
        why = "two ideas share one location; none is read"
        if not preview:
            raise rows.Refused("helm backlog: %s: %s" % (why, ", ".join(sorted(i["key"] for i in mine if known.count(i.get("identity")) > 1))))
    elif "ideas" not in state and not whole:
        why = "read in part; no idea is offered until a whole read makes their rows" if mine else None
    elif "ideas" not in state and not mine and any(key_of(k) for k in state["words"]):
        why = "none read, though earlier answers wait; their rows wait too"   # a source switched off answers with none
    if why:
        items[:] = [i for i in items if i.get("kind") != "idea"]
        return why
    if whole and "ideas" not in state:
        lost = rows.migrate(state, mine, now)   # which replaces the state's lists: the cards are read after it
        state["cards"] = state.get("cards", []) + [{"id": k, "why": LOST} for k in lost]
    for i in mine:
        if i.get("identity"):
            rows.transition(state, i["identity"], {"event": "propose", "at": now, "revision": rows.revision(i)})
            old = state["numbers"].get(i["key"])
            if old and not old.get("idea"):   # asked before the rows: its number still finds the idea once the note is edited
                rows.transition(state, i["identity"], {"event": "numbered", "at": now, "offer": old["id"]})
            _import(state, i, now, proved)   # before the lifted ones: the same words said again after the release still stop
            for event in state.get("lifted", {}).pop(i["key"], []):
                row = state["ideas"][i["identity"]]
                rows.transition(state, i["identity"], {"event": "numbered", "at": now, "id": event, "offer": row["offer"] or row["spent"][-1]})
            _clock(state, i, now)
    if len(known) < len(mine):
        items[:] = [i for i in items if i.get("kind") != "idea" or i.get("identity")]
        return "%d ideas name no location; not offered" % (len(mine) - len(known))
    return None


def _import(state, i, now, proved):
    """Spend a word from before the rows (S4's ledger), whenever its note reads under that key again: a stop at its own
    time, a Go only while the proposal and the owner's commit both still bear it out."""
    taken = state["words"].get(i["key"])
    if taken is None:
        return
    taken = taken if isinstance(taken, dict) else {}
    word, at = str(taken.get("word")), taken.get("at")
    at = at if rows.number(at) else now
    if not YES.fullmatch(word):
        rows.ledger_stop(state, i["identity"], i["key"], taken, now)
    elif state["ideas"][i["identity"]]["state"] == "waiting" and word in ideas.options(i) \
            and taken.get("proposal") == ideas.signature(i) and proved(i["key"], taken):
        rows.transition(state, i["identity"], {"event": "choose", "offer": state["ideas"][i["identity"]]["offer"], "at": at,
                                              "choice": word, "by": "course", "id": "s4:" + i["key"]})
    del state["words"][i["key"]]


def _clock(state, i, now):
    """A kill whose cooldown ended is asked again; a published question nobody answered for seven days is held."""
    row, n = state["ideas"][i["identity"]], i["identity"]
    if row["state"] == "held" and row["stop"]["kind"] == "kill" and now >= row["stop"]["killed"] + rows.KILL:
        rows.transition(state, n, {"event": "release", "at": now})
        state["asked"].pop(i["key"], None)
    elif row["state"] in ("waiting", "refused") and "grant" not in row and row["published"] is not None \
            and now >= row["published"] + rows.UNANSWERED:
        stop(state, [n], "unanswered", now, "unanswered:" + row["offer"])


# ---- what the Course page and the backlog read from a row ---------------------------------------

def action_of(row, now):
    """The question an idea's row has open: go, release or none (a kill's cooldown, a run)."""
    if not row or row["state"] not in ("waiting", "go", "refused", "held"):
        return None
    if row["state"] != "held":
        return "go"
    cooling = row["stop"]["killed"] is not None and now < row["stop"]["killed"] + rows.KILL
    return None if cooling or row["stop"]["kind"] == "kill" else "release"


def answered(i, state):
    """A Go or a way stands on the idea's current question: nothing is owed on it until the starter takes it."""
    return "grant" in (row_of(state, i["key"])[1] or {})


def pending(i, state):
    """The idea's current question is on the page, unanswered: it was charged when it was asked, and its seven days run."""
    row = row_of(state, i["key"])[1] or {}
    return row.get("state") in ("waiting", "refused") and "grant" not in row and row["published"] is not None


def held_why(row, now):
    stop_ = row["stop"]
    if stop_["killed"] is not None and now < stop_["killed"] + rows.KILL:
        return "killed: 90-day cooldown"
    return {"unanswered": "held: unanswered for seven days", "kill": "kill cooldown ended; the next pass asks again",
            "ambiguous": "held: its answer was no offered word"}.get(stop_["kind"], "held on the Course doc")


RUNNING = ("starting", "started")   # a run may be queued or at work: at sea, and never a question
RUNS = {"starting": "its run is being queued; the queue's answer is not read yet", "started": "its run is queued or at work",
        "landed": "its run landed", "died": "its run ended without landing", "cancelled": "its run was cancelled"}
STOPPING = {"starting": "a stop is recorded, pending until the queue answers", "started": "a stop is recorded; the run is not undone",
            "ended": "a stop is recorded"}


def clock(at):
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(at))


def _said(i, row, now):
    """(when, why, dollars) of a row whose state says more than an open question's plain lines."""
    state, grant, due = row["state"], row.get("grant"), row["due"]
    if state == "held":
        stop_ = row["stop"]
        when = "next pass" if stop_["kind"] == "kill" else "once released"
        if stop_["killed"] is not None and now < stop_["killed"] + rows.KILL:
            when = "not before " + clock(stop_["killed"] + rows.KILL)
        return when, held_why(row, now), None
    if state in rows.LIVE:
        run = next(a for a in row["attempts"] if a["id"] == row["attempt"])
        why = RUNS[run["outcome"] or state] + ("; " + STOPPING[state] if "stop" in row else "")
        return clock(run["at"]), why, "$%g charged" % round(run["usd"], 2)
    if not grant:
        return "Go", row["why"].rstrip(".") + "; a fresh Go is needed", None
    hold = (i.get("est") or {}).get("hold_list_usd")
    if "reserve" in row:
        usd = "$%g reserved" % round(row["reserve"]["usd"], 2)
    elif grant["choice"] != "go" or i["proposal"]["pick"] != "build":
        usd = None   # the estimate prices the whole idea built, not another way
    else:
        usd = "hold $%g" % hold if rows.number(hold) else "hold unread"
    word = "its start word" if grant["by"] == "word" else grant["choice"]
    if state == "refused":
        return clock(due) if due is not None and now < due else "next pass", "%s; %s stands and is tried again" % (row["why"].rstrip("."), word), usd
    if due is None and state == "waiting":
        return "ten minutes after its start text", word + " stands; its text is not sent yet", usd
    ahead = due is not None and now < due
    return clock(due) if due is not None else "next pass", word + (" stands; it starts then" if ahead else " stands; waits for the starter"), usd


def _put(i, state, when, why, group, asks=0, amount=None):
    """The display fields of one idea, all together. ASKS, the questions it owes the owner, is the estimate's count too."""
    i["start_state"] = {"state": state, "when": when, "why": why, "amount": amount, "asks": asks}
    i.update(group=group, at_sea=group == "at_sea", blocked=group == "blocked", decisions=asks,
             blocked_why=why if group == "blocked" else None, word_why=None if group == "blocked" else why, shown=True)
    if i.get("est"):
        i["est"] = dict(i["est"], decisions_before=asks, owner_asks=asks)


def unread(i, why):
    """An idea whose row cannot be read for it here: no guess at a question, nor at a start."""
    i.update(approval=None, approval_at=None)
    _put(i, "unread", None, why, "blocked")


def show(i, row, now):
    """Bring I's display fields to ROW: the Course page, the JSON and the board's cached copy all show an idea by this alone.
    An open question keeps the plain lines ideas.start_state() gave it, and the group its other guards did. I may be an
    earlier pass's, so whatever that one showed is replaced."""
    was, grant, state = i.get("start_state") or {}, row.get("grant"), row["state"]
    asks = state in ("waiting", "refused") and not grant
    sea = i.get("at_sea") and was.get("state") not in RUNNING   # evidence of work this row does not know of
    i.update(approval=grant["choice"] if grant else None, approval_at=grant["at"] if grant else None)
    plain = was.get("asks", 1) == 1 and was.get("state") in ("waiting", "refused")   # I showed an open question already
    if state == "waiting" and asks:
        spent = row["worded"] and i.get("start")
        kept = plain and was["state"] == "waiting" and not spent
        stamp = None if spent else (i.get("start") or {}).get("when")   # not the last display's: an earlier show() may have replaced it
        when, why, amount = (stamp, was.get("why") or "waiting for Go", None) if kept else (
            stamp, "waiting for Go; its start word is spent" if spent else "waiting for Go", None)
    else:
        when, why, amount = _said(i, row, now)
    if sea and state not in rows.LIVE:
        why = "work that names it is at sea; " + (why if not asks else "no Go is asked meanwhile")
        _put(i, state, when, why, "at_sea", amount=amount)
        return
    open_ = ("waiting", "go", "refused")
    guard = i.get("blocked_why") if i.get("blocked") and state in open_ and was.get("state") in open_ else None
    group = "at_sea" if state in RUNNING else "blocked" if guard or state in ("held", "ended") else "word" if asks else "ready"
    _put(i, state, when, why, group, int(asks), amount)
    if guard:   # another guard's reason, on a question or a Go that stands
        i.update(blocked_why=guard, word_why=why)


def reask(key, state):
    """Another question than the one leased takes its own ask; a number from before the rows keeps the ask it spent."""
    old, row = state["numbers"].get(key) or {}, row_of(state, key)[1]
    if old.get("idea") and row and row["offer"] and old["id"] != row["offer"]:
        state["asked"].pop(key, None)


def lease(i, action, state, now):
    """The question's number: the row's own offer, or one release number per stop, so an old page's release lifts no later
    stop."""
    n, row = row_of(state, i["key"])
    old, new = state["numbers"].get(i["key"]) or {}, dict(action=action, seen=now, idea=n)
    if action == "go":
        new.update(id=row["offer"], options=list(row["revision"]["options"]), proposal=row["revision"]["binding"])
    else:
        new.update(id=old.get("id"), stop=row["stop"]["event"])
        if old.get("stop") != new["stop"]:
            new["id"] = "D%d" % state["next_id"]
            state["next_id"] += 1
            rows.transition(state, n, {"event": "numbered", "at": now, "offer": new["id"]})
        elif old.get("kept"):
            new["kept"] = True
    state["numbers"][i["key"]] = new
    return new


def shown(row, lease):
    """What the question's box holds: the letter of a standing Go, which no fence rewrites as it might the word; else
    nothing, so that the same answer given again is a new one. A hold that answered a release question is the doc's own (render)."""
    if lease["action"] == "release":
        return ""
    grant, words = (row or {}).get("grant"), lease.get("options")
    return LETTERS[words.index(grant["choice"])] if grant and grant["by"] != "word" else ""

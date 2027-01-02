"""A board answer at the backlog's writer (idea-start S20): one event of the board's inbox, narrowed into the Course state
on the backlog host before anything acknowledges it. `board_stop` is the writer's end; `deliver` (S24) reaches it from
any host of the fleet, called by board_drain.py (S25). `stands` (S28) asks the same writer what stops stand, for `helm inbox`.

`board_stop` stops an idea or changes nothing. A listed yes passes, for the document's own commit alone may grant it. The question
is known by its number and read by the writer's own lease: a clone's copy of the page may be an older one. The stop, the
event's id and the refusal card go down in one replacement of the state, and a replay is known by that id, before it is
read, once the idea was released too."""
import contextlib
import copy
import json
import os
import time
from pathlib import Path

import asklib
import backlog_answers as answers
import backlog_course as course
import backlog_rows as rows
import board_inbox
import durable
import helmlib

VERSION = 1
# what an event says, and no more: a title or options from another host's clone are refused. RECEIVED is when a host of
# ours took it in (epoch s or ms), left out where only the viewer's word for it is known
MUST = {"id": str, "doc": str, "item": str, "text": str, "signed": bool}
MAY = ("received", "old")   # OLD, True alone: the board drained it before it had an inbox (S25), so its document handling is over
WRITTEN = ("applied", "kept", "stale")   # on disk now: the row stopped; it waits for its note; a release came after it
# "duplicate" was on disk already. "yes", "verify" (a room's yes), "silent" and "other" (another kind of item) stop nothing
# and leave the document's own handling owed.
SETTLED = (*WRITTEN, "duplicate", "yes", "verify", "silent", "other")
OWED = ("malformed", "away", "busy", "failed", "unassigned")   # not settled: the caller keeps the event
# owed too, and deliver's own words, never the writer's: no host is known to be the backlog's; no ssh alias reaches it; no
# answer came, so the stop may be on disk or not; an answer came that does not prove this event was read
UNREACHED = ("homeless", "roadless", "unanswered", "unproved")
event_of = answers.event_of   # the row's name for an event, the same for its commit (answers.take)
# what `standing` says of the ideas a question names: none; another kind of item has the number; a stop stands on each; not on each
STANDS = ("unassigned", "other", "stopped", "open")
WAIT = 30   # seconds one delivery may take from its start; finding the host counts, though its own git reads are not cut short
# Runs on a peer, MODULE, CALL, SENT and WAIT set in front: its own checkout's endpoint, ended by the kernel past WAIT, since
# an ssh client that gave up leaves it running. Python's own report of a failure is dropped there: it may quote what was sent.
PEER_CALL = r"""
import importlib
import json, os, signal, sys
from pathlib import Path
signal.alarm(WAIT)
sys.stderr = open(os.devnull, "w")
cfg = Path(os.environ.get("REGATTA_CONFIG") or Path.home() / ".config/regatta")
home = Path((cfg / "home").read_text(encoding="utf-8").splitlines()[0].strip()).expanduser()
sys.path.insert(0, str(home / "modules/helm/bin"))   # cq: path-load on the peer, whose own checkout this is
print("\n" + json.dumps(getattr(importlib.import_module(MODULE), CALL)(json.loads(SENT))))
"""


def instant(received, now):
    """When the event was received, no later than NOW, which stands in for a time that is missing or does not read."""
    if not rows.number(received) or received < 1e9:   # a count or a position is no time
        return now
    return min(received / 1000 if received > 1e11 else received, now)


def ours(state, doc):
    """Whether DOC, an event's own `repo@branch:path`, is this state's page: a number means nothing on another one, or on
    one from before this state's numbers began."""
    return bool(state.get("branch")) and doc == "%s@%s:%s" % (Path(state["repo"]).name, state["branch"], course.DOC)


def _word(state, item, targets, text):
    """What TEXT says on question ITEM. A number no lease holds is read by the row that still offers it; where none does,
    nothing says what a letter past A meant, so it stops, as in a doc that does not parse. A lease from before the rows
    asked a go and a release under one number, so its letter is a yes only where it is one on both cards, and ambiguous else."""
    lease = answers.lease_of(state, item)
    words = answers.offered(lease, []) if lease else next(
        (tuple(state["ideas"][n]["revision"]["options"]) for n in targets if state["ideas"][n]["offer"] == item), ())
    if not words and answers.YES.fullmatch(text.strip().lower()):
        return text.strip().lower()
    word = answers.read(text, list(zip(answers.LETTERS, words)), words)
    if lease and not lease.get("idea") and word not in answers.STOPS and len(text.strip()) == 1:
        released = answers.read(text, list(zip(answers.LETTERS, answers.RELEASE)), answers.RELEASE)
        return "ambiguous" if released in answers.STOPS else word
    return word


def _other_choice(state, n, item, word):
    """Whether WORD is a second, different choice on the question whose Go stands (answers.take's rule)."""
    row, lease = state["ideas"][n], answers.lease_of(state, item)
    offer = answers.asked_now(lease, row, item)[0] if lease else item
    return word != "release" and row["offer"] == offer and answers.standing(row) not in (None, word)


def _other_waits(state, key, word):
    """Whether WORD is a second, different choice where the first waits in the ledger for a note not read since the switch to
    rows: once the note reads, the older one would be granted."""
    first = state["words"].get(key)
    return "ideas" in state and word != "release" and isinstance(first, dict) and first.get("word") != word \
        and bool(answers.YES.fullmatch(str(first.get("word"))))


def _wait(state, key, word, at, event):
    """The ledger's stop for a note with no row yet: settle() gives it, and the id, when one reads. As in a row, the newest
    stands, a hold before a kill of the same instant; an older one leaves its id, and a kill its cooldown under a hold."""
    first = state["words"].get(key)
    if isinstance(first, dict) and first.get("word") in answers.STOPS and rows.number(first.get("at")) \
            and (at, word != "kill") <= (first["at"], first["word"] != "kill"):
        first["earlier"] = [*(first.get("earlier") or []), event]
        first.pop("why", None)   # answered, so no silence: settle() would refuse that beside an earlier stop
        if word == "kill" != first["word"]:
            first["killed"] = max(at, answers.killed(first) or at)
        return
    answers.record(state, key, word, at, event=event)


def _unreadable(state, item, targets, text):
    """Whether TEXT is a letter past A on a number that no lease and no row's offer holds, so nothing says what it picked."""
    letter = text.strip().upper()
    return len(letter) == 1 and letter in answers.LETTERS[1:] and not answers.lease_of(state, item) \
        and not any(state["ideas"][n]["offer"] == item for n in targets)


def judge(state, item, text, at, event, signed, old=False):
    """Take one answer into STATE: (its outcome, the card it owes or None). An OLD letter that nothing can read any more was
    acted on when it was given: it stops nothing now, where a new one would. Nor does an OLD yes beside another choice: the
    board of its time settled which of the two stands."""
    if not text.strip():
        return "silent", None
    if any(r["id"] == item and not answers.key_of(k) for k, r in state["numbers"].items()):
        return "other", None
    key = answers.note_of(state, item, None)
    targets = answers.named(state, item, key)
    if answers.known(state, event, targets, key):
        return "duplicate", None
    if not targets and not key:
        return "unassigned", None
    if old and _unreadable(state, item, targets, text):
        return "silent", None
    word, card = _word(state, item, targets, text), answers.UNPICKED
    if old and word not in answers.STOPS:
        return "yes" if signed else "verify", None
    if word not in answers.STOPS:
        second = [n for n in targets if signed and _other_choice(state, n, item, word)]
        if not second and not (signed and not targets and _other_waits(state, key, word)):
            return "yes" if signed else "verify", None
        targets, word, card = second, "ambiguous", answers.CHANGED
    if not targets:
        _wait(state, key, word, at, event)
        return "kept", answers.KEPT if "ideas" in state else card if word == "ambiguous" else None
    if not answers.stop(state, targets, word, at, event):
        return "stale", None
    return "applied", card if word == "ambiguous" else None


def _reads(entry):
    return (isinstance(entry, dict) and set(MUST) <= set(entry) <= set(MUST) | set(MAY) and entry.get("old", True) is True
            and all(type(entry[k]) is t for k, t in MUST.items()) and entry["id"] and entry["id"] == entry["id"].strip())


def _bound(entry):
    """What a reply names of ENTRY: the event, its item and the digest of all it says; None each where it does not read."""
    if _reads(entry):
        with contextlib.suppress(board_inbox.Refused):
            return {"id": entry["id"], "item": entry["item"], "digest": board_inbox.digest(entry)}
    return {"id": None, "item": None, "digest": None}


def _reply(bound, outcome):
    return {"version": VERSION, **bound, "outcome": outcome, "settled": outcome in SETTLED}


def call_peer(host, module, call, sent, end, *, alias=None):
    """(what MODULE's CALL on HOST printed for SENT, None), or (None, why): `roadless`, no alias of the fleet's config or
    its known peers reaches HOST, whose name alone never goes to ssh (ALIAS, one it had before, goes before a discovered name); `late`, past END (epoch s); `unanswered`, off or failed there."""
    # the configured alias first: a peer discovered by its bare name may be a road ssh does not have
    alias = None if os.environ.get("PLAN_NO_PEER") else asklib.fleet_alias(host) or alias or asklib.peer_alias(host)
    if not alias:
        return None, "roadless"
    left = int(end - time.time())
    if left < asklib.PEER_CONNECT:
        return None, "late"
    out, why = asklib.peer_ssh(alias, [], "MODULE = %r\nCALL = %r\nSENT = %r\nWAIT = %d\n%s" % (
        module, call, json.dumps(sent), left, PEER_CALL), timeout=left)
    return out, None if out is not None else "late" if str(why).endswith("TimeoutExpired") else "unanswered"


def last_word(out):
    """The JSON of a peer's last line (a login's banner prints before it), or None."""
    try:
        return json.loads((out.strip().splitlines() or [""])[-1])
    except (ValueError, RecursionError):
        return None


def _proved(bound, out):
    """The outcome a peer's output OUT gives the event BOUND names. Only the writer's whole reply for this very event
    counts, on the last line; anything else proves nothing, so it is `unproved`."""
    got = last_word(out)
    outcome = got.get("outcome") if isinstance(got, dict) else None
    if not isinstance(outcome, str) or outcome not in SETTLED + OWED:
        return "unproved"
    want = _reply(dict.fromkeys(bound) if outcome == "malformed" else bound, outcome)
    # the types too: Python's 1 == True == 1.0
    return outcome if got == want and all(type(got[k]) is type(want[k]) for k in want) else "unproved"


def deliver(entry, deadline=None):
    """Give ENTRY to board_stop on the backlog host, called here where this host is the one, else over ssh, which gets
    what is left of WAIT seconds, or to DEADLINE (epoch s), once the host is found. The reply is board_stop's, with one of UNREACHED where no proof came
    back: the caller sends the same ENTRY again, which stops once however often it arrives. Nothing here says why in a
    peer's words, waits for a lock or calls the starter; call it outside the Course lock."""
    return _sent("board_stop", entry, deadline)


def weigh(entry, deadline=None):
    """`deliver` with no write: what board_stop would answer ENTRY now. For an answer it took before, since a yes sent twice
    may meet a newer choice and stop it."""
    return _sent("board_weigh", entry, deadline)


def _sent(verb, entry, deadline):
    end = time.time() + WAIT
    end = end if deadline is None else min(end, deadline)
    bound = _bound(entry)
    if not bound["digest"]:
        return _reply(bound, "malformed")
    got, why = _reach(verb, entry, end)
    return got if isinstance(got, dict) else _reply(bound, why or _proved(bound, got))


def _reach(verb, entry, end):
    """(this module's VERB of ENTRY where this host is the backlog's, else what the backlog host's own checkout printed; ""
    or the word of UNREACHED that says why there is no answer by END)."""
    core = helmlib._common()
    where = core.weekly_host("backlog")[0]
    if where == "run":
        return globals()[verb](entry), ""
    home = core.role_home(core.WEEKLY_ROLES["backlog"], "aurora/host")[0] if where == "skip" else None
    if not home:
        return None, "homeless"
    out, why = call_peer(home, "backlog_board", verb, entry, end)
    return out, "" if out is not None else "roadless" if why == "roadless" else "unanswered"


def board_stop(entry):
    """Take ENTRY, one board answer, on the backlog host; never waits for the Course lock. The reply names the event, its
    item and the digest of ENTRY as it was read here, and its outcome; `settled` is False where the caller still owes the stop. The document's handling is not in it."""
    bound = _bound(entry)

    def reply(outcome):
        return _reply(bound, outcome)
    if not bound["digest"]:
        return reply("malformed")
    try:
        course.at_home("a board answer")
    except course.Refused:
        return reply("away")
    try:
        with course.locked(wait=False):
            state, now = course.load(), time.time()
            outcome, card = ("unassigned", None) if not ours(state, entry["doc"]) else judge(
                state, entry["item"], entry["text"], instant(entry.get("received"), now), event_of(entry["id"]), entry["signed"],
                old=entry.get("old", False))
            if card:
                course.save_card(state, entry["item"], card)
            if outcome in WRITTEN:
                course.save(state)
            elif outcome == "duplicate":   # the write that recorded it may have failed after its rename
                durable.confirm(course.state_path(), course.initialized())
    except course.Busy:
        return reply("busy")
    except (course.Refused, OSError):
        return reply("failed")
    return reply(outcome)


def board_weigh(entry):
    """board_stop's outcome for ENTRY on the backlog host, judged on a copy: nothing is written, so a WRITTEN one is no proof."""
    bound = _bound(entry)
    if not bound["digest"]:
        return _reply(bound, "malformed")
    try:
        course.at_home("a board answer")
    except course.Refused:
        return _reply(bound, "away")
    try:
        state = course.load()
    except (course.Refused, OSError):
        return _reply(bound, "failed")
    outcome = "unassigned" if not ours(state, entry["doc"]) else judge(
        copy.deepcopy(state), entry["item"], entry["text"], instant(entry.get("received"), time.time()), event_of(entry["id"]),
        entry["signed"], old=entry.get("old", False))[0]
    return _reply(bound, outcome)


def _ledgers(word):
    """The kind of stop a ledger's WORD is, a silence apart (rows.ledger_stop's reading), or what else it says."""
    return None if not isinstance(word, dict) or word.get("why") == "unanswered for seven days" else word.get("word")


def _stands(state, doc, item):
    """(the word of STANDS for question ITEM, the keys of the ideas it names that no stop stands on). DOC is the page it was
    asked on: "" where the input did not say which, so that the number counts here. ITEM may be an idea's own key, and None
    asks of every idea the state knows, as a key it does not know does. A stop counts while it stands on the idea, the owner's by any road: one that ran out
    unanswered is no stop, and one released since is the owner's to give again."""
    if doc and not ours(state, doc):
        return "unassigned", []
    # each note the state knows, by the number it was leased, so that an edited one's old key finds its idea's row
    notes = {k: None for k in state["words"] if answers.key_of(k)}
    notes.update({answers.key_of(k): r["id"] for k, r in state["numbers"].items() if answers.key_of(k)})
    ideas = state.get("ideas", {})
    if item is None:
        targets, keys = list(ideas), [k for k, ident in notes.items() if not answers.named(state, ident, k)]
    else:
        key = answers.note_of(state, item, item)
        targets = answers.named(state, notes.get(key) if key == item else item, key)
        keys = [key] if key in notes and not targets else []
    if not targets and not keys and answers.key_of(item) == item is not None:   # an edited note's old key may have lost its lease
        return _stands(state, doc, None)
    if not targets and not keys:
        return "other" if item and answers.lease_of(state, item) else "unassigned", []
    held = {ideas[n]["revision"]["key"]: (ideas[n].get("stop") or {}).get("kind") for n in targets}
    held.update({k: _ledgers(state["words"].get(k)) for k in keys})
    lacks = sorted(k for k, kind in held.items() if kind not in answers.STOPS)
    return "open" if lacks else "stopped", lacks


def _asks(ask):
    return (isinstance(ask, dict) and set(ask) == {"asks"} and isinstance(ask["asks"], list)
            and all(isinstance(q, list) and len(q) == 2 and isinstance(q[0], str) and (q[1] is None or isinstance(q[1], str)) for q in ask["asks"]))


def standing(ask):
    """Read on the backlog host, nothing written: ASK is {"asks": [[doc, item], …]}, and `stands` answers each by
    `_stands`, or is None where the state is another host's, does not read or never had a page: an empty one knows no
    number, and that is no answer about any. What it was read from is on disk first."""
    if not _asks(ask):
        return {"version": VERSION, "digest": None, "stands": None}
    said = None
    with contextlib.suppress(course.Refused, durable.Unread, OSError):
        course.at_home("a board answer")
        state = course.load()
        if state.get("branch"):
            durable.sync(course.state_path().parent)   # its last write may have failed after the rename
            said = [list(_stands(state, *q)) for q in ask["asks"]]
    return {"version": VERSION, "digest": board_inbox.digest(ask), "stands": said}


def _answer(v):
    """One of `standing`'s answers as a peer may print it: a word of STANDS, with note keys beside `open` alone."""
    return (isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] in STANDS and isinstance(v[1], list)
            and bool(v[1]) == (v[0] == "open") and all(isinstance(k, str) and answers.key_of(k) == k for k in v[1]))


def stands(asks, deadline=None):
    """(`standing`'s word for each of ASKS, [doc, item]; the keys of every idea among them that lacks a stop), read here or
    over ssh as `deliver` goes, or (None, []) where no whole answer to this very question came back. Page addresses, numbers
    and note keys go out, no words of an input. Past DEADLINE, an epoch, nothing is waited for."""
    ask = {"asks": [list(q) for q in asks]}
    end = time.time() + WAIT
    got = _reach("standing", ask, end if deadline is None else min(end, deadline))[0]
    if isinstance(got, str):
        got = last_word(got)
    said = got.get("stands") if isinstance(got, dict) else None
    if not (isinstance(said, list) and len(said) == len(asks) and all(map(_answer, said)) and type(got.get("version")) is int
            and got == {"version": VERSION, "digest": board_inbox.digest(ask), "stands": said}):
        return None, []
    return [word for word, _ in said], sorted({k for _, lacks in said for k in lacks})

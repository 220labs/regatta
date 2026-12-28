"""A board answer at the backlog's writer (idea-start S20): one event of the board's inbox, narrowed into the Course state
on the backlog host before anything acknowledges it. No caller yet: S24 reaches it, S25 feeds it.

It stops an idea or changes nothing. A listed yes passes, for the document's own commit alone may grant it. The question
is known by its number and read by the writer's own lease: a clone's copy of the page may be an older one. The stop, the
event's id and the refusal card go down in one replacement of the state, and a replay is known by that id, before it is
read, once the idea was released too."""
import contextlib
import hashlib
import time
from pathlib import Path

import backlog_answers as answers
import backlog_course as course
import backlog_rows as rows
import board_inbox
import durable

VERSION = 1
# what an event says, and no more: a title or options from another host's clone are refused. RECEIVED is when a host of
# ours took it in (epoch s or ms), left out where only the viewer's word for it is known
MUST = {"id": str, "doc": str, "item": str, "text": str, "signed": bool}
WRITTEN = ("applied", "kept", "stale")   # on disk now: the row stopped; it waits for its note; a release came after it
# "duplicate" was on disk already. "yes", "verify" (a room's yes), "silent" and "other" (another kind of item) stop nothing
# and leave the document's own handling owed.
OWED = ("malformed", "away", "busy", "failed", "unassigned")   # not settled: the caller keeps the event


def event_of(ident):
    """The name an idea's row knows a board event by, for good; S23's commits are matched by it."""
    name = "board:" + ident
    return name if rows.text(name) else "board:#" + hashlib.sha256(ident.encode("utf-8", "surrogatepass")).hexdigest()


def instant(received, now):
    """When the event was received, no later than NOW, which stands in for a time that is missing or does not read."""
    if not rows.number(received) or received < 1e9:   # a count or a position is no time
        return now
    return min(received / 1000 if received > 1e11 else received, now)


def ours(state, doc):
    """Whether DOC, an event's own `repo@branch:path`, is this state's page: a number means nothing on another one, or on
    one from before this state's numbers began."""
    return bool(state.get("branch")) and doc == "%s@%s:%s" % (Path(state["repo"]).name, state["branch"], course.DOC)


def known(state, event, targets, key):
    """Whether a stop under EVENT was taken before by an idea its number names, TARGETS or the ledger's KEY: in a row, or in
    the ledger where it waits for its note or was released there. An id reused on another idea is no replay. A number that
    names nothing by now, its lease ended, is known by the id alone."""
    everywhere, ideas, lifted = not targets and not key, state.get("ideas", {}), state.get("lifted", {})
    held = [w for k, w in state["words"].items() if isinstance(w, dict) and (everywhere or k == key)]
    return any(event in ids for ids in [*(ideas[n]["seen"] for n in (ideas if everywhere else targets)),
                                        *(ids for k, ids in lifted.items() if everywhere or k == key),
                                        *([w.get("event"), *(w.get("earlier") or [])] for w in held)])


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
    return word != "release" and row["state"] == "go" and row["offer"] == offer and row["grant"]["choice"] != word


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


def judge(state, item, text, at, event, signed):
    """Take one answer into STATE: (its outcome, the card it owes or None)."""
    if not text.strip():
        return "silent", None
    if any(r["id"] == item and not answers.key_of(k) for k, r in state["numbers"].items()):
        return "other", None
    key = answers.note_of(state, item, None)
    targets = answers.named(state, item, key)
    if known(state, event, targets, key):
        return "duplicate", None
    if not targets and not key:
        return "unassigned", None
    word, card = _word(state, item, targets, text), answers.UNPICKED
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
    return (isinstance(entry, dict) and set(MUST) <= set(entry) <= set(MUST) | {"received"}
            and all(type(entry[k]) is t for k, t in MUST.items()) and entry["id"] and entry["id"] == entry["id"].strip())


def board_stop(entry):
    """Take ENTRY, one board answer, on the backlog host; never waits for the Course lock. The reply names the event, its
    item and the digest of ENTRY as it was read here, and its outcome; `settled` is False where the caller still owes the stop. The document's handling is not in it."""
    bound = {"id": None, "item": None, "digest": None}
    if _reads(entry):
        with contextlib.suppress(board_inbox.Refused):
            bound = {"id": entry["id"], "item": entry["item"], "digest": board_inbox.digest(entry)}

    def reply(outcome):
        return {"version": VERSION, **bound, "outcome": outcome, "settled": outcome not in OWED}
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
                state, entry["item"], entry["text"], instant(entry.get("received"), now), event_of(entry["id"]), entry["signed"])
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

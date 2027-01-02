"""refs/regatta/cycles: the cycle store, one entry a job and cycle, beside the queue's ref
(docs/evolve-any-node-build-2026-12-27.md S2; the rules in full in its folder's rules.md).

A pass of a scope is due once an ISO week, on whichever host can run it. Each host's tick puts the week's entry and may
claim it, so the entry is the clock's word, the start's lock and the pass's end in one file, cycles/<job>--<cycle>.json:

    v, job, cycle, state (queued | claimed | ended), due, close, deadline, put_by, put_at, wrote
    claim       id, host, at, beat, until, n        while claimed
    tries       [{id, host, at, why, freed}]        each claim that ended without a receipt, a holder's death included
    not_before                                      no claim before it (free's wait), a hand's aside
    skip        [host]                              hosts that may not claim this cycle (the drill)
    end         receipt, host, at, claim, why, sha256, receipt_id (a held one's), manifest, baseline, reasons
    ends        ends a hand reopened, each with its tries

It holds words, never a command, a prompt or a path: any host with write can put one, and nothing here runs. A login is in
none of its own words; one named in a reason is the caller's to leave out.
Times are epoch seconds. A key this code does not know is kept, and so is every file it did not write.

An open scope's entries lie on the fleet queue's home, a confidential one's on its own queue repo (dispatch-queue's
Fleet and Scope: their clone, lock, fetch and leased push), or in this host's folder where that scope has one berth and
no queue repo (Local). A change is judged on a fresh read and written over exactly that read, so of many writers one wins
and the others judge again what it left.

The rules (put, claim, beat, end, free, lapse, reopen, skip, pin) are functions of an entry alone. A Say with `ok` false
changed nothing the caller may build on; a claim that found the third dead try ends the entry and is no claim.
"""
from __future__ import annotations

import datetime
import json
import math
import os
import random
import re
import secrets
import subprocess
import time
import uuid
from typing import Any, Callable, NamedTuple, NoReturn, Optional

REF = "refs/regatta/cycles"
FOLDER = "cycles"
VERSION = 1
LEASE_S = 3 * 3600           # a claim is its holder's this long past its last beat (weekly-run beats every 10 minutes)
SILENT_S = 3600              # a holder is silent once its host's row and its claim's last beat are both this old
MAX_TRIES = 3
WAIT_S, WAIT_MAX = 600, 6 * 3600   # free's wait before the next claim
KEEP_CYCLES = 5              # an ended entry goes once its cycle is more than this many weeks back
TRIES, BUDGET_S = 12, 60     # pushes a change makes, and the time it may take, while other writers win the lease
DAY = 86400
JOB = re.compile(r"pass\.([a-z0-9][a-z0-9-]{0,63})")
CYCLE = re.compile(r"(20[0-9]{2})-W([0-9]{2})")
CLAIM = re.compile(r"[0-9a-f]{16}")
HEX64 = re.compile(r"[0-9a-f]{64}")
HOST = re.compile(r"[a-z0-9._-]{1,64}")
INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
RECEIPTS = ("complete", "quiet", "held", "leaked")   # an end's word by a receipt; without one an entry ends `failed` or `none`
PROOFS = RECEIPTS + ("half", "none")                 # what the proof by cycle may say; `half` is a dream alone, no end
HASHES = ("sha256", "manifest", "baseline", "receipt_id")
WHY_MAX = 160
NO_REASON = "no reason that may be kept"
# what a terminal hides: a colour, an erased line, a title or a link, each whole, or a character nobody sees. No other escape: one
# cut short takes the letters after it for its own, so a reason that still holds one goes whole
UNSEEN = re.compile("(?:\x1b\\[|\x9b)(?:[0-9;:]*m|[0-2]?K)|\x1b\\][^\x07\x1b]*(?:\x07|\x1b\\\\)|\x1b\\(B"
                    "|[\x00-\x08\x0e-\x1a\x7f-\x84\x86-\x9a\x9c-\x9f\xad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
# what a credential starts with: every kind of the core's fence.CREDENTIAL_KIND, a bare `sk-` (`task-runner`) at a word's
# start, or with a key's length behind it
STARTS = re.compile(r"sk-ant-|[sr]k_(?:live|test)_|gh[pousr]_|github_pat_|AKIA|AIza|ya29\.|1//0|xox[abprs]-|eyJ|(?<![A-Za-z0-9])sk-|sk-[A-Za-z0-9_-]{20}|-----BEGIN")
TORN = object()              # a file read, and no entry
FAULTS = (OSError, ValueError, subprocess.SubprocessError)   # what the clone, its lock and git raise beside Unreachable
Entry = dict[str, Any]


class Bad(ValueError):
    """An argument that fits no closed pattern: nothing was read or written."""


class Unsure(Exception):
    """A push went out and no read since says whether it landed. SAY is what it would have said."""

    def __init__(self, say: "Say", why: str) -> None:
        super().__init__(why)
        self.say = say


class Say(NamedTuple):
    word: str
    ok: bool
    entry: Optional[Entry] = None   # as it now stands, None for none
    why: str = ""


Verdict = tuple[Optional[Entry], Say]            # the entry to write (None: write nothing), and the answer
Rule = Callable[[Optional[Entry]], Verdict]
Live = Callable[[str], bool]


# ---- the closed words ------------------------------------------------------------------------------------------------

def scope_of(job: str) -> str:
    m = JOB.fullmatch(job or "")
    if not m:
        raise Bad("a job is pass.<scope>, in lower case")
    return m[1]


def week(cycle: str) -> int:
    """CYCLE's Monday as a day number."""
    m = CYCLE.fullmatch(cycle or "")
    try:
        return datetime.date.fromisocalendar(int(m[1]), int(m[2]), 1).toordinal() if m else _no_cycle()
    except ValueError:
        _no_cycle()


def _no_cycle() -> NoReturn:
    raise Bad("a cycle is an ISO week that is on the calendar, as 2026-W53")


def instant(text: str) -> int:
    """The UTC instant TEXT names, in epoch seconds."""
    try:
        at = datetime.datetime.strptime(text if INSTANT.fullmatch(text or "") else "", "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise Bad("an instant is UTC, as 2026-12-26T15:00:00Z") from None
    return int(at.replace(tzinfo=datetime.timezone.utc).timestamp())


def words(text: Any, private: tuple[str, ...] = ()) -> str:
    """TEXT as a reason an entry may hold: one short line of plain words. A word with a path, an address or a home in it
    goes whole, and so does one that names a scope in PRIVATE, as it came or as it would be kept; where the line that is
    left still names one (in two words, or joined by what went), none of it is kept. Never refused: a reason that does
    not fit must not keep a failed pass's claim standing."""
    def names(line: str) -> bool:
        return any(p in _fold(line) for p in map(_fold, private) if p)
    came = [w for w in str(text or "").split() if not re.search(r"[/\\@~]", w)]
    pairs = [(w, p) for w, p in ((w, re.sub(r"[^A-Za-z0-9 ,.:;()'%=-]", "", w)) for w in came) if p and not names(w) and not names(p)]
    raw, line = (" ".join(x) for x in (zip(*pairs) if pairs else ("", "")))
    cut = line[:WHY_MAX].strip()   # judged apart: a cut may halve a name, or make one
    return cut if cut and not any(map(names, (raw, line, cut))) else NO_REASON


def _unwrapped(text: str) -> list[str]:
    """TEXT with each wrap out: a line's end, or any blank but a space, with every mark and space around it, as a panel's border or
    a `// `. A `_`, `-`, `.` or `/` on either side of it may be a credential's own or the wrap's, so it is read each way."""
    marks = "_./-"

    def one(m: re.Match[str], before: int, after: int) -> str:
        if not re.search(r"[^\S ]", m[0]):
            return m[0]
        run = re.sub(r"[^\s_./-]", "", m[0])
        return run[:len(run) - len(run.lstrip(marks))] * before + run[len(run.rstrip(marks)):] * after
    return [re.sub(r"[^A-Za-z0-9]+", lambda m: one(m, b, a), text) for b in (1, 0) for a in (1, 0)]


def _fold(name: str) -> str:
    """NAME without its case and its separators: `Big_Harbour`, `big harbour` and `bigharbour` are one. It may match across two
    words of a line, which costs a reason and never lets a name out."""
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def new_id() -> str:
    return secrets.token_hex(8)


# ---- the rules -------------------------------------------------------------------------------------------------------

def _no(word: str, entry: Optional[Entry], why: str = "") -> Verdict:
    return None, Say(word, False, entry, why)


def _end(e: Entry, receipt: str, host: str, t: int, **more: Any) -> Entry:
    e.pop("claim", None)
    e.pop("not_before", None)
    e.update(state="ended", end=dict({"receipt": receipt, "host": host, "at": t}, **{k: v for k, v in more.items() if v}))
    return e


def _hashes(hashes: Optional[dict[str, str]], receipt: Optional[str]) -> dict[str, str]:
    if hashes and receipt not in RECEIPTS:
        raise Bad("the hashes go with a receipt's word")
    if any(k not in HASHES or not HEX64.fullmatch(v) for k, v in (hashes or {}).items()):
        raise Bad("a hash is 64 hex")
    return dict(hashes or {})


def _tried(e: Entry, why: str, freed: bool) -> None:
    c = e.pop("claim")
    e["tries"].append({"id": c["id"], "host": c["host"], "at": c["at"], "why": why, "freed": freed})


def takeable(c: Entry, t: int, live: Live) -> str:
    """Why claim C may be another's now, or "". A pass that beats keeps it though its host's sweep hangs."""
    if t >= c["until"]:
        return "its lease ran out"
    return "its host went silent" if t - c.get("beat", c["until"] - LEASE_S) >= SILENT_S and not live(c["host"]) else ""


def put(job: str, cycle: str, host: str, t: int, due: int, close: int, deadline: int) -> Rule:
    """The week's entry, if absent. Its instants are its first putter's for good."""
    monday = (week(cycle) - datetime.date(1970, 1, 1).toordinal()) * DAY
    if not monday - DAY <= due < close < deadline <= monday + 9 * DAY:   # a day either side: the slot has a zone of its own
        raise Bad("due, close and deadline come in that order, within the cycle's own week")

    def rule(e: Optional[Entry]) -> Verdict:
        if e:
            return None, Say("exists", True, e)
        e = {"v": VERSION, "job": job, "cycle": cycle, "state": "queued", "due": due, "close": close, "deadline": deadline,
             "put_by": host, "put_at": t, "tries": []}
        return e, Say("created", True, e)
    return rule


def claim(cid: str, host: str, t: int, live: Live = lambda h: True, hand: bool = False, proof: Optional[str] = None,
          hashes: Optional[dict[str, str]] = None) -> Rule:
    """CID is one start's, never the host's: a second start on the holder's host is `busy`. A dead holder's claim is taken
    over only by a caller that asked the proof (PROOF), else the answer is `dead`; it counts as a try, and the third ends
    the entry. A receipt the proof found ends it too, with that receipt's HASHES, whoever's it is: no pass runs twice.
    The receipt of an end a hand reopened is still in git and counts as none, known by its sha256, a held one by its
    receipt_id (_set_aside).
    HAND sets `due` and the wait after a failed try aside, never `close`."""
    found = _hashes(hashes, proof)

    def rule(e: Optional[Entry]) -> Verdict:
        if not e:
            return _no("none", e)
        if e["state"] == "ended":
            return _no("ended", e)
        c = e.get("claim")
        if c and c["id"] == cid and t < c["until"]:
            return None, Say("mine", True, e)
        if _spent(e, cid) or (c and c["id"] == cid):
            return _no("not-mine", e, "that claim is over: a new start takes a new one")
        dead = takeable(c, t, live) if c else ""
        if c and not dead:
            return _no("busy", e)
        if t >= e["close"]:
            return _no("closed", e)
        if host in e.get("skip", ()):
            return _no("skipped", e)
        if not c and not hand and t < max(e["due"], e.get("not_before", 0)):
            return _no("not-yet", e)
        if c and proof is None:
            return _no("dead", e, "%s: ask the proof, then claim with its word" % dead)
        if c:
            _tried(e, dead, False)
        if proof in RECEIPTS and not _set_aside(e, proof, found.get("sha256"), found.get("receipt_id")):
            return _end(e, proof, host, t, why="its receipt was found", **found), Say("ended", False, e)
        if c and len(e["tries"]) >= MAX_TRIES:
            return _end(e, "failed", host, t, why="the last try's holder died"), Say("ended", False, e)
        e.pop("not_before", None)
        e.update(state="claimed", claim={"id": cid, "host": host, "at": t, "beat": t, "until": t + LEASE_S, "n": len(e["tries"]) + 1})
        return e, Say("claimed", True, e)
    return rule


def _spent(e: Entry, cid: str) -> bool:
    """Whether CID is a claim of E that is over, before a reopen too."""
    ends = [x for x in e.get("ends", ()) if isinstance(x, dict)]
    tries = [x for at in [e, *ends] if isinstance(at.get("tries"), list) for x in at["tries"] if isinstance(x, dict)]
    return cid in [x.get("id") for x in tries] + [x.get("claim") for x in ends]


def _set_aside(e: Entry, proof: str, sha256: Optional[str], receipt_id: Optional[str] = None) -> bool:
    """Whether PROOF's receipt is that of an end of E a hand reopened. The hash is the text's, so a draft once
    `held` and then recorded whole, unchanged, has the same one: `held` sets no `complete` or `quiet` aside.
    A reopened `held` end carrying its canonical `receipt_id` sets aside only that receipt, so a fresh hold of
    identical bytes still ends the entry `held`."""
    for x in e.get("ends", ()):
        if not isinstance(x, dict):
            continue
        if x.get("receipt") == "held" and proof in ("complete", "quiet"):
            continue
        if x.get("receipt") == "held" and proof == "held":
            kept = x.get("receipt_id")
            if isinstance(kept, str) and HEX64.fullmatch(kept):
                if receipt_id:
                    if kept == receipt_id and (not x.get("sha256") or x["sha256"] == sha256):
                        return True
                elif sha256 and x.get("sha256") == sha256:
                    return True
                continue
        if sha256 and x.get("sha256") == sha256:
            return True
    return False


def _holds(e: Optional[Entry], cid: str) -> bool:
    return bool(e and e["state"] == "claimed" and e["claim"]["id"] == cid)


def mine(cid: str, t: int) -> Rule:
    """Whether CID may record now. A lease that ran out is not its own: another host may be taking it over; a beat that
    is answered `beat` makes it so again."""
    def rule(e: Optional[Entry]) -> Verdict:
        if not e or not _holds(e, cid):
            return _no("not-mine", e)
        return (None, Say("mine", True, e)) if t < e["claim"]["until"] else _no("not-mine", e, "its lease ran out")
    return rule


def beat(cid: str, t: int) -> Rule:
    """The holder's lease anew, for one lease past the deadline at most: a clock far ahead must leave no claim that nobody
    can take over or end."""
    def rule(e: Optional[Entry]) -> Verdict:
        if not e or not _holds(e, cid):
            return _no("not-mine", e)
        if t >= e["deadline"] + LEASE_S:
            return _no("not-mine", e, "its deadline is a lease past")
        last = max(t, e["claim"].get("beat", t))   # a clock stepped back shortens no lease
        e["claim"].update(beat=last, until=min(last, e["deadline"]) + LEASE_S)   # the beat as it came: only the lease is bounded
        return e, Say("beat", True, e)
    return rule


def end(cid: str, receipt: str, t: int, hashes: Optional[dict[str, str]] = None, why: str = "") -> Rule:
    """The holder's end, by its receipt's word. Said again after an answer that was lost, it is the same end."""
    if receipt not in RECEIPTS:
        raise Bad("an end is one of %s; anything else is a free" % ", ".join(RECEIPTS))
    kept = _hashes(hashes, receipt)

    def rule(e: Optional[Entry]) -> Verdict:
        if e and e["state"] == "ended" and e["end"].get("claim") == cid and e["end"]["receipt"] == receipt:
            return None, Say("ended", True, e)
        if not e or not _holds(e, cid):
            return _no("not-mine", e)
        return _end(e, receipt, e["claim"]["host"], t, claim=cid, why=why, **kept), Say("ended", True, e)
    return rule


def free(cid: str, why: str, t: int, wait: int = WAIT_S) -> Rule:
    """The holder gives a failed pass back. The third failed try ends the entry: `failed`, whatever failed it."""
    if not 0 <= wait <= WAIT_MAX:
        raise Bad("a wait is 0 to %d seconds" % WAIT_MAX)

    def rule(e: Optional[Entry]) -> Verdict:
        if e and any(x.get("id") == cid and x.get("freed") for x in e["tries"]):   # said again
            return None, Say("failed" if e["state"] == "ended" and e["end"].get("claim") == cid else "freed", True, e)
        if not e or not _holds(e, cid):
            return _no("not-mine", e)
        host = e["claim"]["host"]
        _tried(e, why, True)
        if len(e["tries"]) >= MAX_TRIES:
            return _end(e, "failed", host, t, claim=cid, why=why), Say("failed", True, e)
        e.update(state="queued", not_before=t + wait)
        return e, Say("freed", True, e)
    return rule


def lapse(host: str, t: int, proof: Optional[str] = None, live: Live = lambda h: True, reasons: Optional[dict[str, str]] = None,
          hashes: Optional[dict[str, str]] = None) -> Rule:
    """What nobody may claim any more is ended, past `close` alone: a queued entry `none`, with each berth's reason, and a
    dead holder's claim `failed`, or either by the receipt the proof found, with its HASHES. A live claim stands. A held
    receipt a hand reopened counts as none; a reopened complete one stands, since no pass can come after the close."""
    kept = _hashes(hashes, proof)

    def rule(e: Optional[Entry]) -> Verdict:
        if not e:
            return _no("none", e)
        if e["state"] == "ended":
            return _no("ended", e)
        c = e.get("claim")
        dead = takeable(c, t, live) if c else ""
        if t < e["close"] or (c and not dead):
            return _no("stands", e)
        if proof is None:
            return _no("dead" if c else "unproven", e, "ask the proof, then lapse with its word")
        if c:
            _tried(e, dead, False)
        aside = proof == "held" and _set_aside(e, proof, kept.get("sha256"), kept.get("receipt_id"))
        found = proof if proof in RECEIPTS and not aside else ""
        why = "its receipt was found" if found else "its holder died, and the close has passed" if c else (
            "no try ended with a receipt before the close" if e["tries"] else "no host claimed it")
        return _end(e, found or ("failed" if c else "none"), host, t, why=why, reasons=reasons, **(kept if found else {})), Say("ended", True, e)
    return rule


def reopen(why: str, t: int) -> Rule:
    """By hand alone, before the close: an ended entry is queued anew, with three tries, its end and tries kept."""
    def rule(e: Optional[Entry]) -> Verdict:
        if not e:
            return _no("none", e)
        if e["state"] != "ended":
            return _no("not-ended", e)
        if t >= e["close"]:
            return _no("closed", e)
        e.setdefault("ends", []).append(dict(e.pop("end"), tries=e["tries"], reopened=why, reopened_at=t))
        e.update(state="queued", tries=[])
        return e, Say("reopened", True, e)
    return rule


def skip(host: str, off: bool = False) -> Rule:
    """HOST may not claim this cycle, by hand either; OFF takes that back. A claim it holds runs on."""
    def rule(e: Optional[Entry]) -> Verdict:
        if not e or e["state"] == "ended":
            return _no("ended" if e else "none", e)
        now = set(e.get("skip", ()))
        new = now - {host} if off else now | {host}
        said = Say("unskipped" if off else "skipped", True, e)
        if new == now:
            return None, said
        e["skip"] = sorted(new)
        return e, said
    return rule


def pin(sha256: str, receipt_id: str) -> Rule:
    """Persist a canonical receipt_id onto a legacy held end (no receipt_id yet) before any attempt runs on it.
    Refused once an attempt has started (claimed or tries non-empty), so recovery never absorbs a fresh hold."""
    if not HEX64.fullmatch(sha256 or "") or not HEX64.fullmatch(receipt_id or ""):
        raise Bad("a hash is 64 hex")

    def rule(e: Optional[Entry]) -> Verdict:
        if not e:
            return _no("none", e)
        if e["state"] == "ended":
            x = e.get("end") or {}
            if x.get("receipt") != "held" or x.get("sha256") != sha256:
                return _no("not-pinnable", e, "the current end is not a held receipt of that text hash")
            if x.get("receipt_id") == receipt_id:
                return None, Say("pinned", True, e)
            if x.get("receipt_id"):
                return _no("not-pinnable", e, "that held end already has a canonical receipt_id")
            x["receipt_id"] = receipt_id
            return e, Say("pinned", True, e)
        ends = [x for x in e.get("ends", ()) if isinstance(x, dict)]
        legacy = [x for x in ends if x.get("receipt") == "held" and x.get("sha256") == sha256 and not x.get("receipt_id")]
        if e["state"] == "queued" and not e.get("tries"):
            if len(legacy) == 1:
                legacy[0]["receipt_id"] = receipt_id
                return e, Say("pinned", True, e)
            if not legacy and any(x.get("receipt") == "held" and x.get("sha256") == sha256 and x.get("receipt_id") == receipt_id for x in ends):
                return None, Say("pinned", True, e)
            return _no("not-pinnable", e, "no unique legacy held end of that text hash waits to be pinned")
        if not legacy and any(x.get("receipt") == "held" and x.get("sha256") == sha256 and x.get("receipt_id") == receipt_id for x in ends):
            return None, Say("pinned", True, e)
        return _no("not-pinnable", e, "legacy held receipt cannot be pinned after an attempt has started")
    return rule


# ---- an entry's file -------------------------------------------------------------------------------------------------

def _int(v: Any) -> bool:
    return type(v) is int and 0 <= v < 10 ** 11


def _claimish(c: Any) -> bool:
    return isinstance(c, dict) and isinstance(c.get("id"), str) and isinstance(c.get("host"), str) and _int(c.get("at"))


def fault(e: Any, job: str, cycle: str) -> str:
    """Why E is no entry of JOB and CYCLE, or "". Keys it does not know pass: another version's writer kept them."""
    if not isinstance(e, dict) or (e.get("job"), e.get("cycle")) != (job, cycle):
        return "it is not that job's and cycle's"
    if not isinstance(e.get("wrote", ""), str):
        return "its writer's word does not read"
    if type(e.get("v")) is not int or e["v"] != VERSION:
        return "it is of another version than %d" % VERSION
    if not all(_int(e.get(k)) for k in ("due", "close", "deadline")) or not _int(e.get("not_before", 0)):
        return "an instant is no whole second"
    if not isinstance(e.get("tries"), list) or not all(isinstance(x, dict) for x in e["tries"]):
        return "its tries do not read"
    if not isinstance(e.get("skip", []), list) or not all(isinstance(h, str) for h in e.get("skip", [])) or not isinstance(e.get("ends", []), list):
        return "its skips or its ends do not read"
    state, c, x = e.get("state"), e.get("claim"), e.get("end")
    if state == "claimed":
        ok = _claimish(c) and _int(c.get("until")) and _int(c.get("beat", 0)) and x is None
    elif state == "ended":
        ok = isinstance(x, dict) and isinstance(x.get("receipt"), str) and c is None
    else:
        ok = state == "queued" and c is None and x is None
    return "" if ok else "its state and what it holds disagree"


def name_of(job: str, cycle: str) -> str:
    scope_of(job)
    week(cycle)
    return "%s--%s.json" % (job, cycle)


def named(name: str) -> Optional[tuple[str, str]]:
    """(job, cycle) of an entry's file name, None for any other file."""
    job, _, cycle = name[:-len(".json")].rpartition("--") if name.endswith(".json") else ("", "", "")
    try:
        return (job, cycle) if name_of(job, cycle) == name else None
    except Bad:
        return None


def encode(e: Entry) -> str:
    return json.dumps(e, indent=1, sort_keys=True) + "\n"


def decode(blob: bytes, job: str, cycle: str) -> tuple[Any, str]:
    """(the entry, "") or (TORN, why)."""
    try:
        e = json.loads(blob.decode("utf-8"))
    except (ValueError, RecursionError):
        return TORN, "it does not parse"
    why = fault(e, job, cycle)
    return (TORN, why) if why else (e, "")


# ---- the stores ------------------------------------------------------------------------------------------------------

class _Store:
    """What the stores share. A leg gives the files, the blobs' bytes and `change`. What may be written is judged here and
    not in the verbs, since a tick calls the store itself."""
    q: Any
    own: Optional[str] = None        # the one scope whose entries it takes; None: the fleet's, any scope not in PRIVATE
    private: tuple[str, ...] = ()    # the scopes no reason written here may name

    def takes(self, job: str) -> None:
        scope = scope_of(job)
        if scope in self.private or (self.own is not None and scope != self.own):
            raise Bad("that scope's entries are kept in another store")

    def reason(self, text: Any) -> str:
        """TEXT as `words` leaves it, with what is UNSEEN out. One that holds what a credential STARTS with goes whole, whatever cuts
        the rest of it: a table's next column or a line's number stands between two halves, and no list of such marks ends. It is
        looked for in the text as it stands and as `words` joins it (each word's letters, digits, `_`, `-`, dots and slashes
        alone), _unwrapped, and with a space for each code. The `m` or `K` that ends a code may be the next word's, the code cut
        short: judged with it put back too, and so is a private name. What goes out is scanned once more. Not known: a start that
        text of its own cuts, and a bare `sk-` that is both glued to a letter and cut."""
        came = str(text or "")
        plain, *back = (UNSEEN.sub(lambda m: m[0][-1] if m[0][-1] in put else "", came) for put in ("", "m", "K", "mK"))
        if re.search("[\x1b\x9b]", plain) or (plain != came and any(p in _fold(t) for p in map(_fold, self.private) if p for t in (came, *back))):
            return NO_REASON
        apart = re.sub(r"\[[0-9;:]*m", " ", UNSEEN.sub(" ", came))   # a code whose escape is gone too
        read = dict.fromkeys(x for t in (plain, *back, apart) for x in (t, *_unwrapped(t)))
        joined = dict.fromkeys(" ".join(filter(None, (re.sub(odd, "", w) for w in t.split())))
                               for t in read for odd in (r"[^A-Za-z0-9_./-]", r"[^A-Za-z0-9_.-]"))
        said = words(plain, self.private)
        return NO_REASON if any(map(STARTS.search, (*read, *joined))) or any(map(self.leaks, (came, plain, *joined, said))) else said

    def leaks(self, text: str) -> bool:
        return bool(self.q.hold_mod().leaks(text, ({}, False)))

    def clean(self, e: Entry) -> Entry:
        """E with each reason in it as `reason` leaves it, whichever rule or older writer put it there."""
        ends = [x for x in [e.get("end"), *e.get("ends", ())] if isinstance(x, dict)]
        tries = [x for at in [e, *ends] for x in (at.get("tries") if isinstance(at.get("tries"), list) else ()) if isinstance(x, dict)]
        for at in ends + tries:
            at.update({k: self.reason(at[k]) for k in ("why", "reopened") if k in at})
            if isinstance(at.get("reasons"), dict):
                at["reasons"] = {h: self.reason(w) for h, w in at["reasons"].items() if HOST.fullmatch(h) and not self.leaks(h)}
        return e

    def blob(self, handle: Any) -> bytes:
        raise NotImplementedError

    def look(self, files: dict[str, Any], job: str, cycle: str) -> tuple[Any, str]:
        """(entry | None | TORN, why)."""
        name = name_of(job, cycle)
        return decode(self.blob(files[name]), job, cycle) if name in files else (None, "")

    def judge(self, files: dict[str, Any], job: str, cycle: str, rule: Rule, over_torn: bool) -> Verdict:
        e, why = self.look(files, job, cycle)
        if e is TORN and not over_torn:
            raise self.q.Torn("the entry of %s in the cycle store is torn: %s" % (cycle, why))
        new, say = rule(None if e is TORN else e)
        why = fault(self.clean(new), job, cycle) if new is not None else ""
        if why:
            raise Bad("that change would leave an entry nobody can read: %s" % why)
        return new, say

    def old(self, files: dict[str, Any]) -> list[str]:
        """The files to drop as a new entry is made: an ended or torn one, KEEP_CYCLES weeks past. One nobody ended stays,
        and so does one that cannot be read now: it says nothing of the entry asked for."""
        today, out = self.q.now() // DAY + datetime.date(1970, 1, 1).toordinal(), []
        for name in files:
            key = named(name)
            if key and (today - week(key[1])) // 7 > KEEP_CYCLES:
                try:
                    e, _ = self.look(files, *key)
                except (self.q.Unreachable, *FAULTS):
                    continue
                if e is TORN or e["state"] == "ended":
                    out.append(name)
        return out

    def every(self, files: dict[str, Any]) -> list[Entry]:
        """Each entry, by name; one that does not read as {job, cycle, state: torn, why}."""
        out = []
        for name in sorted(files):
            key = named(name)
            if key:
                e, why = self.look(files, *key)
                out.append({"job": key[0], "cycle": key[1], "state": "torn", "why": why} if e is TORN else e)
        return out


class _Ref(_Store):
    """The store on a ref: methods over dispatch-queue's Fleet or Scope (open_store)."""
    url: str
    ref: str
    git: Callable[..., Any]
    gitb: Callable[..., Any]
    fetch: Callable[..., str]
    push: Callable[..., tuple[str, str]]

    def _queue_only(self, *a: Any, **k: Any) -> NoReturn:
        raise NotImplementedError("refs/regatta/cycles is read and written by lib/cycles.py alone, never from a cache")

    do = write = view = entries = read = register_copy = cached = cached_view = _queue_only

    def down_key(self) -> tuple[str, str]:
        return (self.url, self.ref)   # its own mark: a read of it that timed out sends no queue write to the outbox

    def tree(self, sha: str, path: str = "") -> dict[str, tuple[str, str, str]]:
        """{name: (mode, type, sha)} of SHA's root, or of the folder PATH."""
        if not sha:
            return {}
        r = self.gitb("ls-tree", "-z", sha + (":" + path if path else ""), timeout=30)
        if r.returncode != 0:
            raise self.q.Unreachable("the cycle store's tree did not list")
        rows = (x.partition("\t") for x in r.stdout.decode("utf-8", "surrogateescape").split("\0") if x)
        return {name: tuple(meta.split()) for meta, _, name in rows}   # type: ignore[misc]

    def files(self, sha: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """(the root's other entries, the folder's)."""
        root = self.tree(sha)
        have = root.pop(FOLDER, None)
        if have and have[1] != "tree":
            raise self.q.Torn("the cycle store holds no folder %s" % FOLDER)
        return root, self.tree(sha, FOLDER) if have else {}

    def blob(self, handle: Any) -> bytes:
        if handle[1] != "blob":
            return b""
        r = self.gitb("cat-file", "blob", handle[2], timeout=30)
        if r.returncode != 0:   # not read is not torn: a slow host must not have an entry written over
            raise self.q.Unreachable("an entry of the cycle store did not read")
        return bytes(r.stdout)

    def mktree(self, rows: dict[str, Any], what: str) -> str:
        text = "".join("%s %s %s\t%s\0" % (*bits, name) for name, bits in rows.items())
        r = self.gitb("mktree", "-z", input=text.encode("utf-8", "surrogateescape"))
        return str(self.q._sha(subprocess.CompletedProcess(r.args, r.returncode, r.stdout.decode("ascii", "replace"),
                                                           r.stderr.decode("utf-8", "replace")), what))

    def commit(self, root: dict[str, Any], files: dict[str, Any], name: str, e: Entry) -> str:
        """An orphan commit of the read's own tree with NAME as E. Its message names no job: a scope's repo is read by others."""
        blob = self.q._sha(self.git("hash-object", "-w", "--no-filters", "--stdin", input=encode(e)), "the cycle's entry")
        sub = self.mktree(dict(files, **{name: ("100644", "blob", blob)}), "the cycles' tree")
        top = self.mktree(dict(root, **{FOLDER: ("040000", "tree", sub)}), "the cycle store's root")
        return str(self.q._sha(self.git("commit-tree", top, "-m", "cycles\n\nwrite %s" % uuid.uuid4().hex), "the cycle store's commit"))

    def list(self) -> list[Entry]:
        try:
            return self.every(self.files(self.fetch())[1])
        except FAULTS as x:
            raise self.fault(x) from x

    def fault(self, x: Exception) -> Exception:
        return self.q.Unreachable("this host's clone of the cycle store did not answer (%s)" % type(x).__name__)   # type: ignore[no-any-return]

    def change(self, job: str, cycle: str, rule: Rule, over_torn: bool = False, dry: bool = False) -> Say:
        """RULE's word on the entry, written where it asks for that. It is asked again on every fresh read. A push that
        landed though git said otherwise is known by the entry's `wrote`. Unreachable: nothing was written; Unsure: not known."""
        self.takes(job)
        said: dict[str, Say] = {}
        try:
            return self._rounds(job, cycle, rule, over_torn, dry, said)
        except Bad:
            raise
        except (self.q.Unreachable, self.q.Torn, *FAULTS) as x:
            why = self.fault(x) if isinstance(x, FAULTS) else x
            if said:
                raise Unsure(list(said.values())[-1], str(why)) from x
            raise why from (None if why is x else x)

    def _rounds(self, job: str, cycle: str, rule: Rule, over_torn: bool, dry: bool, said: dict[str, Say]) -> Say:
        name, start = name_of(job, cycle), time.monotonic()
        for n in range(1, TRIES + 1):
            base = self.fetch()
            root, files = self.files(base)
            stands = self.look(files, job, cycle)[0] if said else None
            if isinstance(stands, dict) and stands.get("wrote") in said:
                return said[stands["wrote"]]
            new, say = self.judge(files, job, cycle, rule, over_torn)
            if new is None or dry:
                return say
            if say.word == "created":
                drop = set(self.old(files))   # asked once: each old entry is a git read
                files = {k: v for k, v in files.items() if k not in drop}
            new["wrote"] = new_id()
            commit = self.commit(root, files, name, new)
            said[new["wrote"]] = say
            word, text = self.push(commit, base)
            if word == "ok":
                return say
            if word == "refused":   # the home's own no: it did not land
                said.clear()
                raise self.q.Unreachable("the queue home refused the write: %s" % text)
            delay = random.uniform(0.1, 0.4) * min(n, 5)
            if time.monotonic() - start + delay > BUDGET_S:
                break
            time.sleep(delay)
        raise self.q.Unreachable("the cycle store's ref kept moving under %d pushes" % n if word == "lost" else "a push to the cycle store had no answer")


class _Folder(_Store):
    """The store as files on this host, under dispatch-queue's Local's lock: a confidential scope of one berth."""
    dir: Any
    locked: Callable[[], Any]
    sync_directory: Callable[[], None]

    def blob(self, handle: Any) -> bytes:
        try:
            return bytes(handle.read_bytes())
        except OSError as x:
            raise self.q.Unreachable("an entry of this host's cycle store did not read (%s)" % type(x).__name__) from x

    def files(self) -> dict[str, Any]:
        try:   # never glob, which reads a folder it may not list as an empty one
            return {n: self.dir / n for n in os.listdir(self.dir) if n.endswith(".json")}
        except FileNotFoundError:
            return {}
        except OSError as x:
            raise self.q.Unreachable("this host's cycle store did not list (%s)" % type(x).__name__) from x

    def list(self) -> list[Entry]:
        try:
            with self.locked():   # a put that prunes takes files away between the listing and the reads
                return self.every(self.files())
        except OSError as x:
            raise self.q.Unreachable("this host's cycle store did not list (%s)" % type(x).__name__) from x

    def change(self, job: str, cycle: str, rule: Rule, over_torn: bool = False, dry: bool = False) -> Say:
        """As _Ref's: a disk's error is Unreachable before the file is in its place, Unsure from there on."""
        self.takes(job)
        said: list[Say] = []
        try:
            return self._write(job, cycle, rule, over_torn, dry, said)
        except OSError as x:
            why = "this host's cycle store did not take the write (%s)" % type(x).__name__
            raise (Unsure(said[0], why) if said else self.q.Unreachable(why)) from x

    def _write(self, job: str, cycle: str, rule: Rule, over_torn: bool, dry: bool, said: list[Say]) -> Say:
        with self.locked():
            files = self.files()
            new, say = self.judge(files, job, cycle, rule, over_torn)
            if new is None or dry:
                return say
            path = self.dir / name_of(job, cycle)
            drop = [n for n in self.old(files) if n != path.name] if say.word == "created" else []
            new["wrote"] = new_id()
            tmp = path.with_suffix(".tmp")
            with tmp.open("w") as f:
                f.write(encode(new))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            said.append(say)
            for name in drop:
                files[name].unlink(missing_ok=True)
            self.sync_directory()
            return say


def ref_store(q: Any, url: str, scope: Optional[str] = None) -> Any:
    """The store on URL's ref: the fleet's, or confidential SCOPE's own. Q is the dispatch-queue module. open_store is the
    road to it: that one also tells it what it may hold."""
    base = q.Scope if scope else q.Fleet

    class RefStore(_Ref, base):   # type: ignore[misc, valid-type]   # Q is loaded by path, so its classes have no static type
        def __init__(self) -> None:
            base.__init__(self, *([scope] if scope else []), url)
            self.q, self.ref, self.own = q, REF, scope
            if not scope:
                self.name = "cycles"   # as Hosts and Answers say theirs, in the log; a scope's stays its hex

    return RefStore()


def folder_store(q: Any, scope: str) -> Any:
    base = vars(q)["Local"]   # as an attribute it reads as a LAN host's name to the publish gate

    class FolderStore(_Folder, base):   # type: ignore[misc, valid-type]
        def __init__(self) -> None:
            base.__init__(self, scope)
            self.q, self.own = q, scope
            self.dir = q.cache() / "queue-cycles" / self.scope   # beside queue-local, whose readers take each file as a job
            self.name = "scope=" + q.scope_hex(scope)            # as Scope's: a log line names no confidential scope

    return FolderStore()


def _berths(sc: dict[str, Any]) -> list[str]:
    rows = sc.get("berths")
    return [b.strip().lower() for b in rows if isinstance(b, str) and b.strip()] if isinstance(rows, list) else []


def open_store(q: Any, scope: Optional[str] = None, verb: str = "") -> tuple[Any, bool]:
    """(the store SCOPE's entries are in, whether that scope is confidential); no SCOPE is the fleet's. Every doubt is a
    refusal: an entry in the wrong store is a scope's name in the open, or two passes at once. With VERB a host that is no
    berth of a confidential SCOPE is refused before its store is looked for, which such a host seldom has."""
    reg, torn = q.common.read_registry()
    if torn:
        raise q.Refused("dispatch-queue cycles: the scope registry does not read, so no store can be told", 4)
    scopes = (reg or {}).get("scopes") or {}
    if scope is not None and scope not in scopes:
        raise q.Refused("dispatch-queue cycles: no such scope in this host's registry")
    odd = {n for n, s in scopes.items() if not isinstance(s, dict) or not isinstance(s.get("confidential", False), bool)}
    if scope in odd:
        raise q.Refused("dispatch-queue cycles: the registry does not say whether that scope is confidential", 4)
    closed = q.common.confidential_scopes(reg=reg)
    sc = closed.get(scope)
    private = tuple(sorted((odd | set(closed)) - {scope}))   # of the one read judged above
    if sc is None:
        lines, why = q.common.config_read("wharf-runs/queue-repo")
        url = None if why else q.home_of(lines)
        if not url:
            raise q.Refused("dispatch-queue cycles: wharf-runs/queue-repo %s" % ("does not read" if why else "names no home here"), 4)
        store = ref_store(q, url)
        store.private = private
        return store, False
    if verb:
        _berth(q, str(scope), _host(q, q.host_name()), verb, reg)
    if sc.get("queue_repo") is None and _berths(sc) == [q.host_name()]:
        store = folder_store(q, str(scope))
        store.private = private
        return store, True
    st, why = q.shared_store(scope, reg)
    if st is None:
        raise q.Refused("dispatch-queue cycles: %s, and its berths must share one store" % why, 4)
    store = ref_store(q, st.url, scope)
    store.private = private
    return store, True


def hosts_live(q: Any) -> Live:
    """Whether a host's row on the fleet's hosts ref is under SILENT_S old, the ref read once and only when asked. A row
    that is not there or does not read says nothing, so its host counts as live: its lease still runs out."""
    rows: dict[str, Any] = {} if q.home() else {"sha": None}   # no queue home here, no row to read

    def live(host: str) -> bool:
        try:
            if "sha" not in rows:
                rows["sha"] = None
                rows["store"] = q.Hosts(q.home())
                key = rows["store"].down_key()
                before, behind = q._DOWN.get(key), key in q._UNFETCHED
                try:
                    rows["sha"] = rows["store"].fetch()
                finally:   # a read that only informs marks no home down, or unread, for the queue's own reads and writes
                    (q._UNFETCHED.add if behind else q._UNFETCHED.discard)(key)
                    q._DOWN.pop(key, None)
                    if before is not None:
                        q._DOWN[key] = before
            row = rows["store"].row(rows["store"].listing(rows["sha"]).get(q.row_name(host))) if rows["sha"] else None
        except (q.Unreachable, q.Torn, *FAULTS):
            return True
        at = q._num(row.get("at")) if row else None
        return not at or not math.isfinite(at) or q.now() - at < SILENT_S
    return live


# ---- the verbs -------------------------------------------------------------------------------------------------------

VERBS = ("list", "show", "put", "claim", "mine", "beat", "end", "free", "lapse", "reopen", "skip", "pin")
BY_HAND = ("reopen", "skip")


def arguments(sub: Any) -> None:
    """`cycles`' own arguments, on dispatch-queue's parser. No --host: a claim and the berth fence are this host's own
    (DISPATCH_HOST stands in for the suite)."""
    p = sub.add_parser("cycles")
    p.add_argument("cycles_verb", choices=VERBS)
    p.add_argument("--scope", help="list: this scope's store, not the fleet's")
    p.add_argument("--json", action="store_true", help="list: one JSON list")
    p.add_argument("--dry-run", action="store_true", help="the answer on a fresh read, nothing written")
    p.add_argument("--job")
    p.add_argument("--cycle")
    for f in ("--due", "--close", "--deadline"):
        p.add_argument(f, help="put: a UTC instant")
    p.add_argument("--replace-torn", action="store_true", help="put, by hand: over a file that does not read")
    p.add_argument("--claim", help="the claim's id; claim: ask again after an answer that was `unsure`")
    p.add_argument("--hand", action="store_true", help="claim: before due, or inside a failed try's wait")
    p.add_argument("--proof", choices=PROOFS, help="claim, lapse: what the proof by cycle said")
    p.add_argument("--receipt", choices=RECEIPTS)
    for f in HASHES:
        p.add_argument("--" + f.replace("_", "-"))
    p.add_argument("--why", help="as one word, --why=TEXT: a TEXT that starts with a dash is refused otherwise")
    p.add_argument("--wait", type=int, default=WAIT_S)
    p.add_argument("--reason", action="append", default=[], metavar="HOST=WHY", help="lapse: why a berth could not claim")
    p.add_argument("--of", help="skip: the host")
    p.add_argument("--off", action="store_true", help="skip: take it back")


def _need(a: Any, *names: str) -> None:
    missing = [n for n in names if not getattr(a, n)]
    if missing:
        raise Bad("%s takes %s" % (a.cycles_verb, ", ".join("--" + n.replace("_", "-") for n in missing)))


def _host(q: Any, name: str) -> str:
    h = q.row_name(name)
    if not HOST.fullmatch(h):
        raise Bad("no host word")
    return str(h)


def _reasons(q: Any, pairs: list[str]) -> dict[str, str]:
    """`--reason`'s HOST=WHY pairs. Text that is no host's name in front of the `=` is refused: nothing cleans a host word."""
    out = {}
    for h, eq, why in (p.partition("=") for p in pairs):
        if not eq or _host(q, h) != h.lower() or q.hold_mod().leaks(h, ({}, False)):
            raise Bad("--reason takes HOST=WHY")
        out[_host(q, h)] = why
    return out


def _rule(q: Any, a: Any, host: str) -> Rule:
    """The rule A's verb and arguments name."""
    t, verb = q.now(), a.cycles_verb
    hashes = {k: getattr(a, k) for k in HASHES if getattr(a, k)}
    if hashes and verb not in ("claim", "end", "lapse", "pin"):
        raise Bad("%s takes no hash" % verb)
    if verb == "put":
        _need(a, "due", "close", "deadline")
        return put(a.job, a.cycle, host, t, instant(a.due), instant(a.close), instant(a.deadline))
    if verb == "claim":
        return claim(a.claim or new_id(), host, t, hosts_live(q), a.hand, a.proof, hashes)
    if verb == "lapse":
        return lapse(host, t, a.proof, hosts_live(q), _reasons(q, a.reason), hashes)
    if verb == "reopen":
        _need(a, "why")
        return reopen(a.why, t)
    if verb == "skip":
        _need(a, "of")
        return skip(_host(q, a.of), a.off)
    if verb == "pin":
        _need(a, "sha256", "receipt_id")
        if set(hashes) - {"sha256", "receipt_id"}:
            raise Bad("pin takes --sha256 and --receipt-id alone")
        return pin(a.sha256, a.receipt_id)
    _need(a, "claim")
    if verb == "mine":
        return mine(a.claim, t)
    if verb == "beat":
        return beat(a.claim, t)
    if verb == "end":
        _need(a, "receipt")
        return end(a.claim, a.receipt, t, hashes, a.why or "")
    if a.why is None:   # an empty one is a reason all the same: a pass whose log was empty still gives its claim back
        raise Bad("free takes --why")
    return free(a.claim, a.why, t, a.wait)


def _answer(a: Any, say: Say) -> dict[str, Any]:
    """The verb's one JSON line. It tells a claim's id to its own start alone; `show` and `list` give the entry as it stands."""
    e = say.entry or {}
    out: dict[str, Any] = {"result": say.word, "job": a.job, "cycle": a.cycle, "state": e.get("state")}
    c = e.get("claim") or {}
    if say.word in ("claimed", "mine", "beat") and not (a.dry_run and say.word == "claimed"):   # a dry claim made no id
        out["claim"] = c.get("id")
    if c:
        out.update(host=c["host"], until=c["until"])
    out.update({k: e[k] for k in ("due", "close", "deadline", "not_before", "end") if k in e})
    out["tries"] = len(e.get("tries", ()))
    if say.why:
        out["why"] = say.why
    if a.dry_run:
        out["dry_run"] = True
    return out


def _line(e: Entry) -> str:
    c, x = e.get("claim") or {}, e.get("end") or {}
    more = "on %s" % c["host"] if c else "%s %s" % (x.get("receipt"), x.get("why", "")) if x else e.get("why", "")
    return ("%s %s %s %s" % (e["job"], e["cycle"], e["state"], more)).rstrip()


def run(q: Any, a: Any) -> int:
    """_run, from a folder that stands: git starts in none that is gone, and a reaped worktree's pass gives its claim back too."""
    try:
        os.getcwd()
    except OSError:
        with q._strict_cwd("/"):
            return _run(q, a)
    return _run(q, a)


def _run(q: Any, a: Any) -> int:
    """dispatch-queue cycles VERB. 0: it did, or it is so; 3: a clean no; 4: the store or the registry did not answer, or an
    entry is torn: each with one JSON line on stdout, for every verb but `list`. 2: the arguments, said on stderr alone."""
    verb = a.cycles_verb
    try:
        if verb == "list":
            if a.scope is not None:
                scope_of("pass." + a.scope)
            rows = open_store(q, a.scope)[0].list()
            print(json.dumps(rows, sort_keys=True) if a.json else "\n".join(map(_line, rows)) or "no entries")
            return 0
        _need(a, "job", "cycle")
        scope = scope_of(a.job)
        week(a.cycle)
        if a.claim and not CLAIM.fullmatch(a.claim):
            raise Bad("a claim's id is 16 hex, as `claim` printed it")
        if not a.dry_run and (verb in BY_HAND or a.replace_torn) and (q.caller_unattended() or q.job_caller()):
            raise q.Refused("dispatch-queue cycles %s: a person's to do, never an unattended run's" % verb)
        return _verb(q, a, scope)
    except Bad as x:
        raise q.Refused("dispatch-queue cycles: %s" % x) from None
    except q.Refused as x:
        if x.code not in (3, 4):
            raise
        print(json.dumps({"result": "refused", "job": a.job, "cycle": a.cycle, "why": str(x)}, sort_keys=True))
        return int(x.code)
    except Unsure as x:
        out = _answer(a, x.say)
        print(json.dumps(dict(out, result="unsure", asked=x.say.word, why=str(x)), sort_keys=True))
        return 4
    except (q.Unreachable, q.Torn) as x:
        print(json.dumps({"result": "torn" if isinstance(x, q.Torn) and not isinstance(x, q.Unreachable) else "unread",
                          "job": a.job, "cycle": a.cycle, "why": str(x)}, sort_keys=True))
        return 4


def _berth(q: Any, scope: str, host: str, verb: str, reg: Any) -> None:
    """Refuse where HOST is no berth of confidential SCOPE: 3 for a clean no, 4 where the scope's berths or this host's own
    node config did not read, since a holder told 3 takes its claim for another's. A node is judged by every node folder here, another host by
    its own alone (scope_yard_allowed)."""
    nodes = q.common._nodes_snapshot(reg, me=host)
    ok, why = q.common.scope_yard_allowed(scope, host, reg=reg, me=host, nodes=nodes)
    if not ok:
        rows = reg["scopes"][scope].get("berths", [])
        unread = not isinstance(rows, list) or len(_berths({"berths": rows})) != len(rows) or bool(nodes[-1].get("node") or (host.endswith("-agent") and nodes[1]))
        raise q.Refused("dispatch-queue cycles %s: %s (%s)" % (
            verb, "whether this host is a berth of that scope cannot be told" if unread else "this host is no berth of that scope", why), 4 if unread else 3)


def _verb(q: Any, a: Any, scope: str) -> int:
    verb, host = a.cycles_verb, _host(q, q.host_name())
    store, confidential = open_store(q, scope, "" if verb in ("show", "mine") else verb)
    if verb == "show":
        say = store.change(a.job, a.cycle, lambda e: (None, Say("entry" if e else "none", bool(e), e)))
        print(json.dumps(say.entry or {"result": "none", "job": a.job, "cycle": a.cycle}, sort_keys=True))
        return 0 if say.ok else 3
    if a.why or a.reason:
        _reasons(q, a.reason)
        try:
            inside, unread = q.caller_scopes()
        except OSError:   # this process's folder is gone, as a reaped worktree's
            inside, unread = frozenset(), "no folder"
        if unread or inside - {scope if confidential else None}:   # said inside another confidential scope, or it cannot be told
            # the verb goes on without the words, since a refusal would keep a failed pass's claim standing
            a.why, a.reason = a.why and NO_REASON, []
    say = store.change(a.job, a.cycle, _rule(q, a, host), over_torn=verb == "put" and a.replace_torn, dry=a.dry_run)
    if verb != "mine" and not a.dry_run:
        q.event("cycle", verb=verb, result=say.word, cycle=a.cycle, store=store.name, **({} if confidential else {"job": a.job}))
    print(json.dumps(_answer(a, say), sort_keys=True))
    return 0 if say.ok else 3

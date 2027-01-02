#!/usr/bin/env python3
"""tugland.py — the fence every write of the acting tug goes through (S44–S47 of docs/queue-root-cause-2026-12-15.md).

Python 3.9 stdlib. The rules: docs/queue-root-cause-2026-12-15/s6-redo.md. No verb runs the acting `Pass` yet and no
host says it can (S57 does both), so it moves no landing today. The exclusion around the others' actions is live: `tug
claims`, the queue's sweep, `autofinish`, wharf's `pr` and helm's lander tick ask it, and it writes only where a scope is
armed, a pass is live, or the entry holds the tug's words (S45). S46 adds `Hub`, `not_ours`, `checks`, and `Pass.settle`
/ `park` / `reconcile_card` over the fence to read fresh PRs and required protection, prove only owned merges, settle
closed unmerged PRs, release unarmed green PRs and unreadable protection, emit owed person cards under a reservation,
and return typed check observations for S49–S52. S47 adds `Handover`, the finish's side of a canary's ten places, and S48
its acceptance (`autofinish-run lander handover` calls it), refused everywhere while `PROTOCOL` names none.

A write of a landing is one queue op and the landing's receipt in one revision of the scope's own ref, never the
outbox's. Its moves-log line goes in the same revision; one git would not build follows with this host's next write, as
any op's does. Each CAS round asks all of it again on its own read: the pass lease's generation, the scope's mode,
receipts and armed rollout, the live hosts' protocol, this host's own unsent ops on the key, the entry as it was read,
and its receipt's version.

A receipt stands in tug.json, by scope word and by job and ledger step, so it outlives the claim, the lease, the host, a
park, and the entry itself:

    "landings": {<word>: {"<job>#<step>": {"rev": N, "at": T, "ops": [{"id", "op", "at", "by", "said", "left"}],
                                                <part>: …}}}

`ops` names the newest writes by op_id: how a write whose answer was lost is known to have landed, and `left` what it made
of the entry's BOUND fields. The part `canary` is the landing's place (S47): {rollout, trial, token, state, lease_n, head, pr,
at}, its state one of tugpublish.PLACES. The part `handover` is the acceptance (S48): {state: accepted, token, placed, pr, head,
tree, base, lease_n, session, check, at}, the one proof that a finish left its head to the tug; `withdrawn` names the last token taken back with no place. The other parts are later steps'. The entry holds `tug_receipt` {key, rev} alone, which a put or an
answer over the same job and step keeps, so a receipt an older writer dropped reads as lost, never new."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Callable, NamedTuple, Optional

PROTOCOL: Optional[int] = None   # what every live host speaks once the acting tug is released (S57 names it): None, and nothing is handed over
OPS = 20   # the newest writes a receipt names; an older one tried again meets its own moved ground (tug_at), never a second effect
OWN = ("rev", "at", "ops")
# what an entry must still hold as it was read. `tug` is the mover's short claim (S45)
BOUND = ("id", "job_id", "step", "state", "lease_n", "head", "pr", "tug")
# all a cleanup may touch: entry fields it takes off (never a canary place: `give_back`), and the keys its op may hold, since the
# reducers read more off a `set` than its fields
GIVES = ("tug",)
GIVES_OP = ("op", "key", "fields", "cond", "actor", "op_id", "at", "tug_for", "tug_at", "tug_parts", "tug_base")
PASS_MIN = 60
PASS_MOST = 3600    # tugpublish.PASS_MOST
PASS_SKEW = 300     # tugpublish.PASS_SKEW
RETIRE_S = 14 * 86400   # a receipt no entry names may leave this long after its last write
ON = "the scope is on: no place is needed"
INCUMBENT_TTL = 300  # short exclusive claim an incumbent takes around one external PR action (S45)
RED_CONCLUSIONS = ("failure", "timed_out", "startup_failure")
PENDING_STATES = ("in_progress", "queued", "pending", "waiting", "requested", "expected")
LINUX_CONTEXT = "ci/circleci: check-linux"
TRIGGER_WAIT_S = 3600
_RUN_ID_RE = re.compile(r"/actions/runs/(\d+)")
_JOB_ID_RE = re.compile(r"/actions/runs/\d+/job/(\d+)")
_ISO_FRAC_RE = re.compile(r"\.(\d+)")


class Seen(NamedTuple):
    """A landing as one read of the ref gave it: what a write is bound to."""
    key: str
    entry: dict[str, Any]
    receipt: dict[str, Any]


class Wrote(NamedTuple):
    """STATE: `written`; `refused`, this try wrote nothing of the op (its round may still have
    landed the ranks the ships' hold moved; an earlier try that landed more than OPS writes ago reads so too); `uncertain`, the home's answer was lost and no read has
    settled it: the same op, handed to write() again, is then found, written once, or refused where its landing moved. SEEN is
    the landing as that write left it, None where its entry is gone, went on to another step or has moved since: look() again."""
    state: str
    said: str
    seen: Optional[Seen] = None


class CheckItem(NamedTuple):
    """One required context's observed state on a head (S46, consumed by S49–S52)."""
    context: str
    state: str                  # "pass" | "pending" | "cancelled" | "failed" | "missing" | "unreadable"
    kind: str                   # "check-run" | "status" | "trigger" | "missing" | "unknown"
    run_id: Optional[str] = None
    attempt: Optional[int] = None
    conclusion: str = ""
    made: Optional[float] = None
    url: str = ""
    head_tested: bool = False
    why: str = ""


class CheckObs(NamedTuple):
    """Typed observation of all required checks on a head (S46, consumed by S49–S52)."""
    state: str                  # "green" | "pending" | "cancelled" | "red" | "mixed" | "missing" | "unread"
    sha: str
    required: tuple[str, ...]
    items: tuple[CheckItem, ...]
    why: str = ""


class Outcome(NamedTuple):
    """Typed result of evaluating and settling a claimed landing (S46, consumed by S49–S52 and S57)."""
    kind: str                   # "merged" | "parked" | "released" | "wait" | "dirty" | "red" | "cancelled" | "mixed" | "not-ours" | "unread" | "uncertain" | "refused"
    said: str
    seen: Optional[Seen] = None
    pr: Optional[dict[str, Any]] = None
    checks: Optional[CheckObs] = None
    move: Optional[dict[str, Any]] = None
    card: Optional[str] = None  # None | "sent" | "owed" | "already"


class _Landed(Exception):
    """This op is in the receipt already, an earlier try's push arrived: (the round's entries, the receipt)."""


def _whole(v: Any) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


def _name(e: dict[str, Any]) -> str:
    """A receipt's name: E's job and ledger step."""
    return "%s#%d" % (e.get("job_id"), _whole(e.get("step")) or 1)


def _short(v: Any) -> str:
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()[:16]


def _left(e: dict[str, Any]) -> str:
    """E's BOUND fields in short."""
    return _short([e.get(f) or None for f in BOUND])


def _at(seen: Seen) -> str:
    """SEEN's ground in short: its entry's BOUND fields and its receipt's version."""
    return "%s@%d" % (_left(seen.entry), seen.receipt.get("rev", 0))


def _op_row(row: dict[str, Any], op_id: str) -> Optional[dict[str, Any]]:
    return next((o for o in row.get("ops", ()) if o["id"] == op_id), None)


class Ground:
    """One scope's store as one pass meets it. PROJECT's own store alone is opened (tug_store). GEN is the generation of the
    pass lease this caller took. PROTOCOL is what every live host must speak, None while none does (until S57), and
    COUNT(document, entries) the scope's completed canary landings, its receipts' own where not given (S47). Either unknown
    is dry."""
    PLACED = True   # in a canary, asks the landing's own place

    def __init__(self, q: Any, project: str, gen: str, protocol: Optional[int] = None,
                 count: Optional[Callable[[dict[str, Any], dict[str, Any]], Optional[int]]] = None) -> None:
        self.q, self.project, self.gen, self.protocol = q, project, gen, protocol
        self.count, self.mode = count or (lambda doc, entries: self.tp.landed(doc, self.word)), "off"
        self.tp, self.common = q.tugpublish(), q.common
        reg, torn = self.common.read_registry()
        if torn or reg is None:   # as in _behind
            raise self.tp.Held("the registry does not read here")
        self.s, self.word = q.tug_store(reg, project)[1:]

    def look(self, key: str) -> Seen:
        """KEY's entry, in whatever state, and its receipt from one fresh read. Held where no ledger entry of this scope alone
        stands under it or its receipt does not read; Unreachable or Torn where the ref does not."""
        entries = self.s.read(self.s.fetch())
        why = self._foreign(entries.get(key))
        if why:
            raise self.tp.Held(why)
        return Seen(key, entries[key], self._receipt(self.q.tug_doc(self.s), entries[key])[1])

    def write(self, seen: Seen, op: dict[str, Any], why: str, parts: Optional[dict[str, Any]] = None,
              cleanup: bool = False,
              check: Optional[Callable[[dict[str, Any], dict[str, Any]], Optional[str]]] = None) -> Wrote:
        """OP on SEEN's entry with PARTS laid over its receipt's, or nothing. OP is marked in place with its actor (`tick`,
        the pass's, where it names none), its op_id, its landing (`tug_for`) and its first SEEN's ground (`tug_at`): hand the
        same one in again after `uncertain`, with the same PARTS (`tug_parts`). Any SEEN finds it; it is written only while
        that first ground stands, since a newer look would put it over whoever moved since. After `refused`, look() and build
        a new one. CLEANUP, for a caller that only gives something back (a `set` that takes GIVES off, with no parts), asks
        for no pass, mode or protocol, and for all the rest."""
        if set(parts or ()) & set(OWN):
            raise ValueError("a receipt's own fields are no part")
        fields = op.get("fields")
        if cleanup and (parts or op.get("op") != "set" or not set(op) <= set(GIVES_OP) or not isinstance(fields, dict)
                        or not fields or not set(fields) <= set(GIVES) or any(v is not None for v in fields.values())):
            return Wrote("refused", "a cleanup only takes off %s" % ", ".join(GIVES))
        if op.setdefault("tug_parts", _short(parts or {})) != _short(parts or {}):
            raise ValueError("an op tried before goes with the parts of its first try")
        # the ref an earlier try's push went out on, its answer lost: that push can still land while the ref stands there
        lost, owed, base = op.get("tug_base"), "tug_base" in op, ""
        op["key"] = seen.key
        first = op.setdefault("tug_for", _name(seen.entry))   # a job that went on since has another receipt, never another go
        stood = op.setdefault("tug_at", _at(seen)) == _at(seen)
        self.q.mark_ops([op], actor="tick")
        tried: list[Optional[Seen]] = []

        def here(entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
            return self._debt(seen.key) or self._moved(seen, entries, doc)

        def fence(entries: dict[str, Any]) -> Any:
            nonlocal owed, base
            tried.clear()
            base = self.s.log_base
            doc = self.q.tug_doc(self.s)
            cur = entries.get(seen.key)
            name, row = self._receipt(doc, seen.entry, first)
            if _op_row(row, op["op_id"]):
                raise _Landed(entries, row)
            if self.q.ledger(cur) and _name(cur) == name:
                self._receipt(doc, cur)   # an older writer may have dropped the very receipt that would name this op
            owed = "tug_base" in op and base == lost
            no = None if stood else "the op was tried for %s, which moved since" % first
            # the hosts are read over the network, so what this host alone can answer is asked after it (again)
            no = no or here(entries, doc) or (None if cleanup else self._behind() or here(entries, doc) or self._dry(doc, entries, seen.key))
            if not no and check is not None:
                no = check(entries, doc)
            if no:
                raise self.tp.Held(no)
            placed = not self._unplaced(doc, cur or {})
            return lambda after, said: tried.append(
                self._record(doc, name, row, after, op, said, _named_parts(parts or {}, seen.entry), placed))
        try:   # around the clauses too: one never sees what its sibling raises
            try:
                said = self.s.do([op], why, defer=False, fence=fence)[0]
                return Wrote("written", said, tried[0]) if tried else Wrote("uncertain" if owed else "refused", said)
            except _Landed as x:
                return self._found(seen, op, *x.args)
            except self.tp.Held as x:
                return Wrote("uncertain" if owed else "refused", str(x))
            except (self.q.Unreachable, self.q.Torn):   # git's own text names a scope's repo
                if self.s.pushed:
                    got = self._settled(seen, op, owed)
                    if got.state == "uncertain":
                        op["tug_base"] = base
                    return got
                return Wrote("uncertain" if owed else "refused",
                             "the queue ref does not read" if self.s.pushed is None else "this host's clone could not write it")
        except BaseException:   # cq: broad-except raised on as it came: a deadline's cut or a Ctrl-C, whose push may still arrive
            if base and self.s.pushed:
                op["tug_base"] = base
            raise

    def _settled(self, seen: Seen, op: dict[str, Any], owed: bool) -> Wrote:
        """What a fresh read says of OP, whose push may have arrived; OWED, an earlier one of it may yet."""
        final = not owed and (self.s.contended or self.s.write_refused)   # the home's own no, each time
        try:
            entries = self.s.read(self.s.fetch())
            row = self._receipt(self.q.tug_doc(self.s), seen.entry, op["tug_for"])[1]
        except (self.q.Unreachable, self.q.Torn, self.tp.Held):
            return Wrote("uncertain", "the queue ref did not say whether it took it")
        if _op_row(row, op["op_id"]):
            return self._found(seen, op, entries, row)
        return Wrote("refused", "the queue ref did not take it") if final else Wrote(
            "uncertain", "the queue ref does not show it yet")

    def _found(self, seen: Seen, op: dict[str, Any], entries: dict[str, Any], row: dict[str, Any]) -> Wrote:
        """The answer for OP, which ROW names, by the read that gave ENTRIES."""
        mine, cur = _op_row(row, op["op_id"]) or {}, entries.get(seen.key) or {}
        still = mine is row["ops"][-1] and mine.get("left") == _left(cur) and _name(cur) == op["tug_for"]
        return Wrote("written", mine["said"], Seen(seen.key, cur, row) if still else None)

    # each round's questions: a why, or None ------------------------------------------------------------------------------

    def _debt(self, key: str) -> Optional[str]:
        """An op of this host's own that the ref has not seen; one that does not read may be of any key."""
        try:   # glob reads a folder it may not list as an empty one
            os.scandir(self.q.outbox_dir(getattr(self.s, "outbox_d", None))).close()
        except FileNotFoundError:
            return None
        except OSError:
            return "this host's outbox does not read whole"
        for p in self.s.ob_files():
            try:
                op = json.loads(p.read_text())
            except FileNotFoundError:   # a flush sent it since: the ref has it, or moves under this try's push
                continue
            except (OSError, ValueError, RecursionError):
                op = None
            if not isinstance(op, dict):
                return "this host's outbox does not read whole"
            if op.get("key") == key:
                return "a write of it waits in this host's outbox"
        return None

    def _foreign(self, e: Any) -> Optional[str]:
        """Why E is no ledger entry of this scope alone, by the registry as it reads now."""
        if not isinstance(e, dict) or not self.q.ledger(e):
            return "no ledger entry stands under its key"
        reg, torn = self.common.read_registry()
        if torn:
            return "the registry does not read here"
        names = self.q.tug_scopes(e, reg)
        if isinstance(self.s, self.q.Scope) and (e.get("spawn") or e.get("confined")):   # its store and its mark say whose it is
            hidden = self.common.confidential_scopes(reg=reg or {})
            if self.s.scope in hidden and not set(names) & set(hidden):   # dispatch-queue's scope_fence
                return None
        words = [self.q.queue_blame().tug_word(self.common, n, reg)[0] for n in names]
        return None if words == [self.word] else "its repo is not in this scope alone"

    def _moved(self, seen: Seen, entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
        cur = entries.get(seen.key)
        why = self._foreign(cur)
        if why:
            return why
        gone = [f for f in BOUND if (cur.get(f) or None) != (seen.entry.get(f) or None)]
        if gone:
            return "its entry moved (%s)" % ", ".join(gone)
        return None if self._receipt(doc, cur)[1].get("rev") == seen.receipt.get("rev") else "its receipt moved"

    def _behind(self) -> Optional[str]:
        if self.protocol is None:
            return "no released protocol carries the acting tug"
        reg, torn = self.common.read_registry()
        if torn or reg is None:   # with no scopes read, tug_store hands back the fleet's store for a confidential scope's own
            return "the registry does not read here"
        try:   # stores of its own: a second read of the round's would change what that round writes
            fleet, own, _ = self.q.tug_store(reg, self.project)
            behind = self.q.protocol_hosts(fleet, self.protocol, own)[1]
        except (self.q.Unreachable, self.q.Torn, self.q.Refused):
            return "the live hosts' protocols do not read"
        return "not every live host speaks protocol %d: %s" % (self.protocol, ", ".join(h for h, _ in behind)) if behind else None

    def _lease(self, doc: dict[str, Any], e: dict[str, Any]) -> Optional[str]:
        return self.tp.pass_why(doc, self.word, self.q.host_name(), self.gen, self.q.now())

    def _unplaced(self, doc: dict[str, Any], e: dict[str, Any]) -> Optional[str]:
        """Why landing E holds no accepted place of the armed rollout for this very lease, PR and head, or None."""
        p = (self.tp.places(doc, self.word) or {}).get(_name(e)) or {}
        return None if (p.get("state") == "accepted" and p.get("lease_n") == e.get("lease_n") and p.get("pr") == e.get("pr")
                        and p.get("head") in self.q.owned_heads(e)) else "it has no accepted canary place"

    def _dry(self, doc: dict[str, Any], entries: dict[str, Any], key: str) -> Optional[str]:
        """Why this caller may not move KEY's landing now: the pass lease, then the scope's switches beside their receipts,
        then in a canary the landing's place. A parked one gave its place back, and only its card is still written."""
        cur = entries.get(key) or {}
        why = self._lease(doc, cur)
        if why:
            return why
        done = self.count(doc, entries)
        if done is None:
            return "the scope's canary landings are not counted"
        view = self.q.queue_blame().tug_view(self.common, self.project, done)
        self.mode = view["mode"]
        if self.mode == "off":
            return "the tug is off here: %s" % view["why"]
        why = self.tp.dry_why(view, doc) or self.tp.unarmed_why(doc, self.word)
        if why or self.mode != "canary" or not self.PLACED or self.q.ledger_state(cur) == self.q.PARKED:
            return why
        return self._unplaced(doc, cur)

    # the receipt ----------------------------------------------------------------------------------------------------------

    def _receipt(self, doc: dict[str, Any], e: dict[str, Any], name: str = "") -> tuple[str, dict[str, Any]]:
        """(its name, landing E's receipt or the one of NAME, {} for none yet). Held where it does not read or E names a newer
        one: a mark that may hold a spent fix or an open effect is never begun again."""
        name = name or _name(e)
        table = doc.get("landings", {})
        rows = table.get(self.word, {}) if isinstance(table, dict) else None
        row = rows.get(name) if isinstance(rows, dict) else None
        ops = row.get("ops") if isinstance(row, dict) else None
        if not isinstance(rows, dict) or name in rows and not (isinstance(ops, list) and _whole(row.get("rev")) and all(
                isinstance(o, dict) and isinstance(o.get("id"), str) and isinstance(o.get("said"), str) for o in ops)):
            raise self.tp.Held("its receipt does not read")
        row = row or {}
        ref = e.get("tug_receipt") or {}
        if not isinstance(ref, dict) or ref.get("key") == name and (_whole(ref.get("rev")) or 1) > row.get("rev", 0):
            raise self.tp.Held("its receipt is gone or older than its entry says")
        return name, row

    def _record(self, doc: dict[str, Any], name: str, row: dict[str, Any], after: dict[str, Any], op: dict[str, Any],
                said: str, parts: dict[str, Any], placed: bool) -> Optional[Seen]:
        """OP's receipt laid on the revision do() is about to write, its version on the entry where that is still the
        same job and step (a merge may hand the key on: None then). The canary's count is this same write: a proved merge
        completes the landing's place where it was PLACED, and a park gives it back. Receipts long retired leave here."""
        t, cur = self.q.now(), after.get(op["key"]) or {}
        done = {"id": op["op_id"], "op": op["op"], "at": t, "by": op["actor"], "said": str(said)[:80], "left": _left(cur)}
        new = dict(row, **parts)
        new.update(rev=row.get("rev", 0) + 1, at=t, ops=(row.get("ops", []) + [done])[-OPS:])
        place, proved = new.get("canary"), op["op"] == "prove" and op.get("road") != "superseded" and said != self.q.PARKED
        parked = self.q.ledger_state(cur) == self.q.PARKED and not _unsaid(self.q, cur)
        if _taken(self.tp, place) and (proved or parked and not receipt_blocks(new)):
            new["canary"] = dict(place, state="completed" if proved and placed else "returned", at=t)
        table = doc.get("landings", {})
        named = {n for e in after.values() for n in _own_receipt_names(e)}
        rows = {n: r for n, r in table.get(self.word, {}).items() if n in named or not _retired(self.tp, r, t)}
        rows[name] = new
        self.s.tug = self.q.tug_blob(self.s, dict(doc, landings=dict(table, **{self.word: rows})))
        if name != _name(cur):
            return None
        cur["tug_receipt"] = {"key": name, "rev": new["rev"]}
        return Seen(op["key"], *json.loads(json.dumps([cur, new])))

    # a place given back ----------------------------------------------------------------------------------------------------

    def give_back(self, name: str, token: str) -> Wrote:
        """Landing NAME's place returned by its exact TOKEN, its entry there or gone. It lets nobody move anything, so no
        pass, mode or protocol is asked; on `uncertain` ask again: a place already returned answers `written`. An accepted
        one goes back so only where its landing is over or the tug hands it back: in a canary the fence then stops the tug."""
        def back(doc: dict[str, Any]) -> Optional[dict[str, Any]]:
            if receipt_blocks(self.tp.landing_row(doc, self.word, name)):
                raise self.tp.Held("a hold, fix or external operation of it must be reconciled first")
            return self.tp.give_back(doc, self.word, name, token, self.q.now())
        return self._back(back, "a canary place given back")

    def _back(self, back: Callable[[dict[str, Any]], Optional[dict[str, Any]]], why: str) -> Wrote:
        """BACK(document) written, the document after something is given back, or None where it was already."""
        try:
            self.s.read(self.s.fetch())
            if back(self.q.tug_doc(self.s)) is not None:
                self.q.tug_change(self.s, lambda d: back(d) or d, "tug %s: %s" % (self.word, why))
            return Wrote("written", "returned")
        except self.tp.Held as x:   # a busy ref is no rule's no
            return Wrote("uncertain" if self.q.tug_moving(x) else "refused", str(x))
        except (self.q.Unreachable, self.q.Torn):
            return Wrote("uncertain", "the queue ref did not say whether it took it")

    def reclaim(self) -> list[str]:
        """Give back each place of the armed rollout whose landing is over, by one fresh read: its entry gone, done or
        parked, or launched by a later lease than the place's, or a reservation whose run has ended without acceptance. An
        accepted one whose run ended before its outcome came waits for that word, and one a tug's claim is live on for its
        end, since a return moves the receipt that claim is held by (an incumbent's is held by its token alone). Returns their landings."""
        entries = self.s.read(self.s.fetch())
        by = {_name(e): e for e in entries.values() if self.q.ledger(e)}
        out = []
        for name, p in (self.tp.places(self.q.tug_doc(self.s), self.word) or {}).items():
            e = by.get(name) or {}
            st = self.q.ledger_state(e) if e else self.q.DONE
            if p["state"] == "reserved":
                over = (st, e.get("lease_n")) != ("running", p.get("lease_n"))
            else:
                over = (st == self.q.DONE or st == self.q.PARKED and not _unsaid(self.q, e)
                        or st == self.q.LANDING and e.get("lease_n") != p["lease_n"])
            tug = e.get("tug")
            busy = claim_live(tug, self.q.now()) and not (isinstance(tug, dict) and tug.get("mover"))
            if _taken(self.tp, p) and over and not busy and self.give_back(name, p["token"]).state == "written":
                out.append(name)
        return out


def _taken(tp: Any, place: Any) -> bool:
    return isinstance(place, dict) and place.get("state") in tp.TAKEN


def _unsaid(q: Any, e: dict[str, Any]) -> bool:
    """Whether finish E's run ended and its outcome may still come: the ledger reads it parked meanwhile, and it may be launched."""
    park = e.get("park") if isinstance(e.get("park"), dict) else {}
    spoke = e.get("finish_result_session") and e["finish_result_session"] == (e.get("session") or e.get("finish_session"))
    swept = e.get("outcome") == "died" and e.get("end_why") == q.SWEEP_DIED and not spoke   # a sweep's guess, which the run's own word corrects
    ended = e.get("state") == "ended" or park.get("code") == "finish-pending" or swept and e.get("state") == q.PARKED
    return (e.get("kind") == q.FINISH and ended and (swept or not e.get("outcome"))
            and q.now() - (_whole(e.get("ended_at")) or _whole(park.get("at")) or 0) < q.UNSAID_S)


def _retired(tp: Any, row: Any, t: int) -> bool:
    """Whether receipt ROW, which no entry names, may leave: not written for RETIRE_S, excluding nobody, and its place, where it has one, readable and not completed."""
    return (isinstance(row, dict) and bool(_whole(row.get("at"))) and row["at"] < t - RETIRE_S and not receipt_blocks(row)
            and (row.get("canary") is None or tp.place_reads(row["canary"]) and row["canary"]["state"] != "completed"))


def repo_id(q: Any, repo: Any) -> str:
    """REPO's `owner/name` by its clone here, one word on every host, or "" where this host has none."""
    rc, url = q.git_in(str(q.repo_path(repo or "/nonexistent")), "config", "--get", "remote.origin.url")
    return (q.common.repo_slug(url.strip()) or "").lower() if rc == 0 else ""


class Handover(Ground):
    """The finish's side of a canary's ten places (S47; S48 calls it): a running finish reserves one before it readies its
    head, and the acceptance it commits after that is what lets the tug move the landing. It holds no pass lease: the
    scope's live pass, on whichever host, must say that it reads the repo."""
    PLACED = False   # a place comes from here

    def __init__(self, q: Any, project: str, protocol: Optional[int] = None) -> None:
        super().__init__(q, project, "", protocol)
        self.sent: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}   # {token: an acceptance whose push may still land}

    def _lease(self, doc: dict[str, Any], e: dict[str, Any]) -> Optional[str]:
        return self.tp.cover_why(doc, self.word, repo_id(self.q, e.get("repo")), self.q.now())

    def _run(self, key: str, job_id: str, lease_n: int) -> tuple[Seen, dict[str, Any]]:
        """KEY's landing and the receipts of the same read; Held where it is not the running finish named, or a place
        does not read."""
        seen = self.look(key)
        e = seen.entry
        if (e.get("kind"), self.q.ledger_state(e), e.get("job_id"), e.get("lease_n")) != (self.q.FINISH, "running", job_id, lease_n):
            raise self.tp.Held("that finish is not running here any more")
        doc = self.q.tug_doc(self.s)
        if self.tp.places(doc, self.word) is None:
            raise self.tp.Held("the scope's canary places do not read")
        return seen, doc

    def ask(self, key: str, job_id: str, lease_n: int) -> tuple[str, Optional[str]]:
        """(KEY's landing's receipt name, why the finish JOB_ID runs under LEASE_N cannot hand it over now, or None). It reads
        alone: no place is kept, and whether a canary has one left is `reserve`'s to say."""
        if self.protocol is None:
            return "", str(self._behind())
        try:
            seen, doc = self._run(key, job_id, lease_n)
            return _name(seen.entry), self._debt(key) or self._behind() or self._dry(doc, {key: seen.entry}, key)
        except self.tp.Held as x:
            return "", str(x)
        except (self.q.Unreachable, self.q.Torn):
            return "", "the queue ref does not read"

    def _op(self, seen: Seen) -> dict[str, Any]:
        """The op that carries a place: it names the landing's receipt and changes nothing else of the entry."""
        return {"op": "set", "fields": {"tug_receipt": {"key": _name(seen.entry), "rev": seen.receipt.get("rev", 0) + 1}},
                "actor": self.q.queue_actor()}

    def reserve(self, key: str, job_id: str, lease_n: int, head: str, pr: int) -> Wrote:
        """A place for the finish JOB_ID runs under LEASE_N, about to ready HEAD on PR: `written` with its token as `said`,
        the same one where it asks again; `free` where the scope is on, which needs none. The count and the place are one
        write. Anything else, `uncertain` too, is no place: ask again, or go on as without a tug."""
        try:
            seen, doc = self._run(key, job_id, lease_n)
            name, armed = _name(seen.entry), self.tp.armed_id(doc, self.word)
            if armed is None or not (_whole(pr) and self.q.SHA_RE.fullmatch(str(head))):
                return Wrote("refused", "no full head and PR" if armed else "no rollout is armed")
            qb = self.q.queue_blame()
            full = self._others(doc, name) >= qb.TUG_CANARY
            if full and qb.tug_view(self.common, self.project, self.count(doc, {}))["mode"] != "on" and self.reclaim():
                seen, doc = self._run(key, job_id, lease_n)
        except self.tp.Held as x:
            return Wrote("refused", str(x))
        except (self.q.Unreachable, self.q.Torn):
            return Wrote("refused", "the queue ref does not read")
        mine = seen.receipt.get("canary") or {}
        place = {"rollout": armed[0], "trial": armed[1], "lease_n": lease_n, "head": head, "pr": pr}
        if _taken(self.tp, mine) and {f: mine.get(f) for f in place} == place:
            return Wrote("written", mine["token"], seen)
        if mine.get("state") == "completed":
            return Wrote("refused", "this landing's place is completed")

        def room(entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
            if self.mode == "on":
                return ON
            if self.tp.armed_id(doc, self.word) != armed:
                return "another rollout was armed"
            full = self._others(doc, name) >= self.q.queue_blame().TUG_CANARY
            return "every canary place is taken" if full else None
        new = dict(place, token=uuid.uuid4().hex, state="reserved", at=self.q.now())
        got = self.write(seen, self._op(seen), "tug %s: a canary place" % self.word, {"canary": new}, check=room)
        return Wrote("free", ON) if got.said == ON else got._replace(said=new["token"]) if got.state == "written" else got

    def _others(self, doc: dict[str, Any], name: str) -> int:
        """The places of the armed rollout that other landings than NAME hold or completed."""
        return sum(n != name and p["state"] != "returned" for n, p in (self.tp.places(doc, self.word) or {}).items())

    def _stands(self, name: str, token: str) -> Wrote:
        """Whether landing NAME's place is TOKEN's, accepted (or completed since) and of the armed rollout, by the last read;
        `uncertain` where the places do not read, which says nothing of this one."""
        got = self.tp.places(self.q.tug_doc(self.s), self.word)
        if got is None:
            return Wrote("uncertain", "the scope's canary places do not read")
        p = got.get(name) or {}
        ok = p.get("token") == token and p.get("state") in ("accepted", "completed")
        return Wrote("written", token) if ok else Wrote("refused", "its place was given back since, or another rollout was armed")

    def accept(self, key: str, job_id: str, lease_n: int, token: str, parts: Optional[dict[str, Any]] = None,
               placed: bool = True) -> Wrote:
        """The reservation TOKEN turned into the tug's landing, its ready head verified by the caller, with PARTS (S48's
        proof) in the same write; only `written` hands the landing over. After `uncertain` that write may still land: ask this
        same Handover again, which sends the same one, or where it is lost give_back(TOKEN): `written`, a place completed (the tug
        landed it) and another place there each settle it. Until then the finish does nothing else to the landing. Not PLACED,
        where `reserve` answered `free`: TOKEN is the caller's own, and the scope must still be on."""
        sent = self.sent.get(token)
        try:
            seen = self.look(key) if sent else self._run(key, job_id, lease_n)[0]
        except self.tp.Held as x:
            return Wrote("uncertain" if sent else "refused", str(x))
        except (self.q.Unreachable, self.q.Torn):
            return Wrote("uncertain", "the queue ref does not read")
        if sent is None:
            mine = seen.receipt.get("canary") or {}
            if not token or placed and (mine.get("token") != token or not _taken(self.tp, mine) or mine.get("lease_n") != lease_n):
                return Wrote("refused", "another place stands there, or none")
            if not placed and (seen.receipt.get("withdrawn") or {}).get("token") == token:
                return Wrote("refused", "that hand-over was taken back")
            if placed and mine["state"] == "accepted":
                return self._stands(_name(seen.entry), token)._replace(seen=seen)
            sent = self._op(seen), dict(parts or {}, **({"canary": dict(mine, state="accepted", at=self.q.now())} if placed else {}))
            self.sent[token] = sent

        def same(entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
            if not placed:
                return None if self.mode == "on" else "the scope is not on any more: a place is needed"
            return None if _name(seen.entry) in (self.tp.places(doc, self.word) or {}) else "another rollout was armed"
        got = self.write(seen, sent[0], "tug %s: a landing handed over" % self.word, sent[1], check=same)
        if got.state == "written" and placed:   # it may have landed long ago, its answer lost: what stands now is the answer
            try:
                self.s.read(self.s.fetch())
                got = self._stands(sent[0]["tug_for"], token)._replace(seen=got.seen)
            except (self.q.Unreachable, self.q.Torn):
                return Wrote("uncertain", "the queue ref does not read")
        if got.state == "uncertain":
            return got
        del self.sent[token]
        return got._replace(said=token) if got.state == "written" else got

    def again(self) -> None:
        """Before a later ask in one process: a home that did not answer reads as down for a minute, and no ask would reach it."""
        self.q._DOWN.pop(self.s.down_key(), None)

    def _row(self, name: str, token: str) -> tuple[Optional[dict[str, Any]], bool]:
        """(landing NAME's receipt by one fresh read, {} for none, None where the ref or it does not read; whether it hands the
        landing to the tug by TOKEN). An accepted place of a rollout no longer armed hands nothing: no tug moves that landing."""
        try:
            self.s.read(self.s.fetch())
            doc = self.q.tug_doc(self.s)
            row = self.tp.landing_row(doc, self.word, name)
            handed = _handed(row, token)
            if handed and row["handover"].get("placed") and row["canary"]["state"] == "accepted":
                places = self.tp.places(doc, self.word)
                return (None, False) if places is None else (row, name in places)
            return row, handed
        except (self.tp.Held, self.q.Unreachable, self.q.Torn):
            return None, False

    def settle(self, name: str, token: str, placed: bool) -> tuple[str, dict[str, Any]]:
        """Who has landing NAME, whose finish kept TOKEN and no answer, and the acceptance: (`fleet`, its `handover` part) where
        that stands; (`run`, {}) where it was taken back here and no late write of it can land; (`open`, {}) ask again, the
        finish doing nothing else to the landing meanwhile."""
        row, handed = self._row(name, token)
        if row is None or handed:
            return ("open", {}) if row is None else ("fleet", row["handover"])
        got = self.give_back(name, token) if placed else self._withdraw(name, token)
        if got.state == "written":
            return "run", {}
        row, handed = self._row(name, token)
        if row is not None and handed:
            return "fleet", row["handover"]
        other = placed and got.state == "refused" and row is not None and (row.get("canary") or {}).get("token") != token
        return ("run" if other else "open"), {}

    def _withdraw(self, name: str, token: str) -> Wrote:
        """TOKEN, which holds no place, marked as taken back: that write moves the ref, so none sent before it lands."""
        def back(doc: dict[str, Any]) -> Optional[dict[str, Any]]:
            row, t = self.tp.landing_row(doc, self.word, name), self.q.now()
            if receipt_blocks(row):
                raise self.tp.Held("a hold, fix or external operation of it must be reconciled first")
            if (row.get("withdrawn") or {}).get("token") == token:
                return None
            table, part = doc.get("landings", {}), row.get("handover")
            new = dict({"ops": []}, **dict(row, rev=row.get("rev", 0) + 1, at=t, withdrawn={"token": token, "at": t}))
            if isinstance(part, dict) and part.get("token") == token:
                new["handover"] = dict(part, state="withdrawn")
            return dict(doc, landings=dict(table, **{self.word: dict(table.get(self.word, {}), **{name: new})}))
        return self._back(back, "a hand-over taken back")


def _handed(row: dict[str, Any], token: str) -> bool:
    """Whether receipt ROW says TOKEN's landing was accepted and not given back since, its canary place included."""
    part, place = row.get("handover"), row.get("canary") or {}
    if not (token and isinstance(part, dict) and part.get("state") == "accepted" and part.get("token") == token):
        return False
    return not part.get("placed") or place.get("token") == token and place.get("state") in ("accepted", "completed")


# ---- S45: one mover per PR — claim shape, exclusion predicate, Pass and incumbent CAS ------------------------------------

def _state_open(v: Any, closed: tuple[str, ...]) -> bool:
    """True when receipt field V marks an active/unresolved hold, effect or fix (malformed non-None fails closed)."""
    if v is None or v is False or v == {}:
        return False
    return not (isinstance(v, dict) and v.get("state") in closed)


def pending_effect(row: Any) -> bool:
    """An external provider call recorded as in-flight/uncertain and not yet reconciled."""
    return isinstance(row, dict) and _state_open(row.get("effect"), ("reconciled", "done"))


def active_hold(row: Any) -> bool:
    """A fix-hold acquisition, verified hold or in-flight release not yet retired."""
    return isinstance(row, dict) and _state_open(row.get("hold"), ("released", "retired"))


def active_fix(row: Any) -> bool:
    """A tug-queued fix run not yet ended."""
    return isinstance(row, dict) and _state_open(row.get("fix"), ("done", "ended"))


def _named_parts(parts: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """PARTS, where an open hold, fix or effect names the repo, PR and branch it excludes: what it leaves out is taken from
    ENTRY, the one it is written on, so the receipt still holds the PR once that entry is gone."""
    out = dict(parts)
    for name, is_open in _BLOCKING_PARTS:
        part = parts.get(name)
        if isinstance(part, dict) and is_open(parts):
            out[name] = dict({k: entry[k] for k in ("repo", "pr", "branch") if entry.get(k)},
                             **{k: v for k, v in part.items() if v or k not in ("repo", "pr", "branch")})
    return out


def receipt_blocks(row: Any) -> bool:
    """Whether receipt ROW alone excludes other movers even past a claim's expiry."""
    return pending_effect(row) or active_hold(row) or active_fix(row)


def claim_live(tug: Any, t: int, max_span: int = 2 * PASS_MOST + PASS_SKEW) -> bool:
    """True while entry field TUG holds an unexpired claim (or is malformed: fail closed)."""
    if tug is None:
        return False
    if not isinstance(tug, dict):
        return True
    until, by = _whole(tug.get("until")), tug.get("by")
    if not until or not isinstance(by, str) or not by:
        return True
    return t < until <= t + max_span


def receipt_of(doc: Any, e: dict[str, Any], word: Optional[str] = None) -> tuple[Optional[dict[str, Any]], bool]:
    """(receipt row or {}, damaged). Damaged when DOC is unread/malformed or E's tug_receipt is gone/older."""
    if not isinstance(doc, dict):
        return None, True
    table = doc.get("landings", {})
    if not isinstance(table, dict):
        return None, True
    ref = e.get("tug_receipt")
    if ref is not None and not (isinstance(ref, dict) and isinstance(ref.get("key"), str) and ref["key"]):
        return None, True
    name = ref["key"] if isinstance(ref, dict) else (_name(e) if e.get("job_id") else "")
    pools = [table.get(word, {})] if word is not None else list(table.values())
    if any(not isinstance(rows, dict) for rows in pools):
        return None, True
    row = next((rows[name] for rows in pools if name and name in rows), None)
    if row is not None and not isinstance(row, dict):
        return None, True
    if isinstance(ref, dict):
        if row is None or _whole(row.get("rev")) < (_whole(ref.get("rev")) or 1):
            return None, True
    return row or {}, False


_UNSET = object()


class _TornDoc(Exception):
    """Internal fallback when _receipt_prs / _check_doc_maps is called with q=None."""


def _torn_err(q: Any, msg: str) -> Exception:
    return q.Torn(msg) if q is not None else _TornDoc(msg)


def _norm_repo(q: Any, r: Any) -> str:
    if not (isinstance(r, str) and r):
        return ""
    return os.path.realpath(str(q.repo_path(r) if q is not None else r))


def held(e: Any, t: int, doc: Any = _UNSET, word: Optional[str] = None, *,
         receipt: Optional[dict[str, Any]] = None, q: Any = None) -> bool:
    """True when entry E is held by an active claim, hold acquisition, fix run, pending effect,
    detached active receipt for the same repo/PR/branch, or unreadable/malformed tug.json."""
    if not isinstance(e, dict):
        return False
    if claim_live(e.get("tug"), t) or e.get("tug_fix") or e.get("tug_hold"):
        return True
    if receipt is not None:
        return receipt_blocks(receipt)
    if doc is _UNSET:
        return False
    if doc is None or not isinstance(doc, dict):
        return True
    torn_cls = (q.Torn,) if q is not None else (_TornDoc,)
    try:
        _check_doc_maps(q, doc)
        rprs = _receipt_prs(q, doc, e.get("repo") or "")
    except torn_cls:
        return True
    row, bad = receipt_of(doc, e, word)
    if bad or receipt_blocks(row):
        return True
    e_br = e.get("branch") if isinstance(e.get("branch"), str) and e.get("branch") else None
    return _receipt_hit(rprs, _whole(e.get("pr")), e_br) is not None


def _own_receipt_names(e: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    if e.get("job_id"):
        names.add(_name(e))
    ref = e.get("tug_receipt")
    if isinstance(ref, dict) and isinstance(ref.get("key"), str) and ref["key"]:
        names.add(ref["key"])
    return names


def _sibling_receipt_why(q: Any, doc: dict[str, Any], cur: dict[str, Any], own_word: Optional[str] = None) -> Optional[str]:
    """Why a sibling receipt in DOC (another job or step for the same repo and PR/branch) blocks CUR, or None.
    Raises q.Torn on malformed landings rows/parts."""
    rprs = _receipt_prs(q, doc, cur.get("repo") or "")
    own = _own_receipt_names(cur)
    pr_n = _whole(cur.get("pr"))
    br = cur.get("branch") if isinstance(cur.get("branch"), str) and cur.get("branch") else None
    sibs = [rp for rp in rprs if not (rp["receipt"] in own and (own_word is None or rp.get("word") == own_word))]
    hit = _receipt_hit(sibs, pr_n, br)
    if not hit:
        return None
    if hit["reason"] == "effect":
        return "a pending external operation on %s must be reconciled first" % hit["receipt"]
    return "another landing receipt (%s: %s) holds this PR" % (hit["receipt"], hit["reason"])


class Pass(Ground):
    """One acting tug pass (S45): claims a landing for at most two periods, rechecks authority/PR/time before any
    external call, and releases by exact token (including on rollback)."""

    def __init__(self, q: Any, project: str, gen: str, protocol: Optional[int] = None,
                 count: Optional[Callable[[dict[str, Any], dict[str, Any]], Optional[int]]] = None,
                 period: int = 600, deadline: Optional[float] = None, clock: Optional[Callable[[], float]] = None) -> None:
        super().__init__(q, project, gen, protocol, count)
        if not (PASS_MIN <= period <= self.tp.PASS_MOST):
            raise self.tp.Held("pass period must be %d to %d seconds" % (PASS_MIN, self.tp.PASS_MOST))
        self.period, self.deadline, self.clock = period, deadline, clock or time.monotonic
        self.last_op: Optional[dict[str, Any]] = None
        self.last_parts: Optional[dict[str, Any]] = None

    def left(self) -> Optional[float]:
        return None if self.deadline is None else self.deadline - self.clock()

    def _owns(self, tug: Any) -> bool:
        """True when TUG is this host's and pass generation's own tug claim (not another host's or an incumbent's)."""
        return (isinstance(tug, dict) and str(tug.get("by") or "").lower() == self.q.host_name().lower()
                and tug.get("gen") == self.gen and not tug.get("mover")
                and isinstance(tug.get("token"), str) and bool(tug["token"]))

    def _mine(self, tug: Any, t: int) -> bool:
        return self._owns(tug) and claim_live(tug, t)

    def _claim_check(self, key: str, for_effect: bool) -> Callable[[dict[str, Any], dict[str, Any]], Optional[str]]:
        def check(entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
            cur = entries.get(key)
            if not isinstance(cur, dict):
                return "no ledger entry stands under its key"
            try:
                _check_doc_maps(self.q, doc)
                why = _sibling_receipt_why(self.q, doc, cur, self.word)
            except self.q.Torn as x:
                return str(x)
            if why:
                return why
            if not for_effect and pending_effect(self._receipt(doc, cur)[1]):
                return "a pending external operation must be reconciled first"
            return None
        return check

    def claim(self, seen: Seen, op: Optional[dict[str, Any]] = None, *, for_effect: bool = False) -> Wrote:
        """Claim SEEN's landing for at most two periods. On `uncertain`, hand `self.last_op` back as OP."""
        chk = self._claim_check(seen.key, for_effect)
        if op is not None:
            self.last_op = op
            return self.write(seen, op, "tug %s: claim %s" % (self.word, seen.key), check=chk)
        e, t = seen.entry, self.q.now()
        if not (self.q.ledger_state(e) == self.q.LANDING and e.get("kind") == self.q.FINISH
                and _whole(e.get("pr")) and e.get("head")):
            return Wrote("refused", "not a claimable landing")
        cur_tug = e.get("tug")
        if cur_tug is not None and not self._mine(cur_tug, t) and claim_live(cur_tug, t):
            who = cur_tug.get("by") if isinstance(cur_tug, dict) else "an unreadable claim"
            return Wrote("refused", "already claimed by %s" % who)
        if pending_effect(seen.receipt) and not for_effect:
            return Wrote("refused", "a pending external operation must be reconciled first")
        claim_val = {"by": self.q.host_name(), "gen": self.gen, "token": uuid.uuid4().hex, "at": t,
                     "until": t + 2 * self.period}
        op = {"op": "set", "fields": {"tug": claim_val},
              "cond": {"id": e.get("id"), "state": e.get("state"), "lease_n": e.get("lease_n"), "tug": cur_tug}}
        self.last_op = op
        return self.write(seen, op, "tug %s: claim %s" % (self.word, seen.key), check=chk)

    def still(self, seen: Seen, *, pr: Any = None, min_left: float = 0, allow_hold: bool = False,
              allow_effect: bool = False) -> tuple[Optional[Seen], Optional[str]]:
        """Recheck live authority on the queue, PR head/labels and remaining time right before an external call."""
        need = max(0.0, float(min_left))
        rem = self.left()
        if rem is not None and rem < need:
            return None, "no time left in this pass"
        try:
            entries = self.s.read(self.s.fetch())
        except (self.q.Unreachable, self.q.Torn):
            return None, "the queue ref does not read"
        cur = entries.get(seen.key)
        why = self._foreign(cur)
        if why:
            return None, why
        try:
            doc = self.q.tug_doc(self.s)
            _check_doc_maps(self.q, doc)
            row = self._receipt(doc, cur)[1]
            sib_why = _sibling_receipt_why(self.q, doc, cur, self.word)
        except (self.q.Torn, self.tp.Held) as x:
            return None, str(x)
        if sib_why:
            return None, sib_why
        why = (self._debt(seen.key) or self._moved(seen, entries, doc) or self._behind()
               or self._debt(seen.key) or self._moved(seen, entries, doc) or self._dry(doc, entries, seen.key))
        if why:
            return None, why
        t = self.q.now()
        if not self._mine(cur.get("tug"), t) or cur.get("tug") != seen.entry.get("tug"):
            return None, "this pass no longer holds the claim"
        passes = doc.get("passes")
        prow = passes.get(self.word) if isinstance(passes, dict) else None
        p_until = _whole(prow.get("until")) if isinstance(prow, dict) else 0
        c_until = _whole((cur.get("tug") or {}).get("until"))
        if not p_until or p_until <= t or p_until - t < need:
            return None, "no time left on this pass lease"
        if not c_until or c_until <= t or c_until - t < need:
            return None, "no time left on this landing claim"
        if not allow_effect and pending_effect(row):
            return None, "a pending external operation must be reconciled first"
        if pr is not None:
            p = pr() if callable(pr) else pr
            if not isinstance(p, dict):
                return None, "the PR did not read"
            head = p.get("head") if isinstance(p.get("head"), dict) else {}
            labels = p.get("labels")
            if not isinstance(labels, list) or any(not isinstance(l, dict) or not l.get("name") for l in labels):
                return None, "the PR's labels do not read"
            if p.get("state") != "open" or p.get("draft") is not False:
                return None, "the PR is not open and ready"
            if p.get("number") is not None and p.get("number") != cur.get("pr"):
                return None, "the PR number does not match"
            if head.get("sha") != cur.get("head") or (head.get("ref") and head.get("ref") != cur.get("branch")):
                return None, "the PR head moved"
            names = {l["name"] for l in labels}
            if "hold" in names:
                return None, "the PR carries hold"
            if "lander-hold" in names and not allow_hold:
                return None, "the PR carries lander-hold"
        rem = self.left()
        if rem is not None and rem < need:
            return None, "no time left in this pass"
        t2 = self.q.now()
        if not p_until or p_until <= t2 or p_until - t2 < need or not c_until or c_until <= t2 or c_until - t2 < need:
            return None, "no time left on this claim or pass lease"
        return Seen(seen.key, cur, row), None

    def release(self, seen: Seen, op: Optional[dict[str, Any]] = None) -> Wrote:
        """Release SEEN's claim by exact token, even when dry, rolled back or past the pass lease.
        Only this host and pass generation's own tug claim may be released (never another host's or an incumbent's).
        On `uncertain`, hand `self.last_op` back as OP."""
        if op is not None:
            cond_tug = (op.get("cond") or {}).get("tug") if isinstance(op.get("cond"), dict) else None
            if not self._owns(cond_tug):
                return Wrote("refused", "claim does not belong to this pass")
            self.last_op = op
            return self.write(seen, op, "tug %s: release %s" % (self.word, seen.key), cleanup=True)
        tug = seen.entry.get("tug")
        if not isinstance(tug, dict) or not isinstance(tug.get("token"), str) or not tug["token"]:
            return Wrote("refused", "no landing claim to release")
        if not self._owns(tug):
            return Wrote("refused", "claim does not belong to this pass")
        op = {"op": "set", "fields": {"tug": None}, "cond": {"tug": tug}}
        self.last_op = op
        self.last_parts = None
        return self.write(seen, op, "tug %s: release %s" % (self.word, seen.key), cleanup=True)

    # ---- S46: settle a claimed landing (prove merge, park closed/foreign-merge, release unarmed green, card retry) ----

    def _log_move(self, log: Optional[Callable[[dict[str, Any]], None]], seen: Seen, op: dict[str, Any],
                  said: str, head: str = "", code: str = "", merge: str = "") -> dict[str, Any]:
        move: dict[str, Any] = {"key": seen.key, "op": op["op"], "op_id": op["op_id"], "said": said,
                                "pr": seen.entry.get("pr"), "at": _whole(op.get("at")) or self.q.now(),
                                "actor": op.get("actor", "tick")}
        if head:
            move["head"] = head
        if code:
            move["code"] = code
        if merge:
            move["merge"] = merge
        if log is not None:
            log(move)
        return move

    def _release_if_safe(self, seen: Seen, pr: Optional[dict[str, Any]], why: str,
                         log: Optional[Callable[[dict[str, Any]], None]] = None,
                         checks_obs: Optional[CheckObs] = None,
                         want_move: bool = False) -> tuple[Optional[Seen], Optional[dict[str, Any]], Optional[Outcome]]:
        """Release our claim when held and no blocking receipt part stands. Returns (seen, move, early_outcome)."""
        if not self._owns(seen.entry.get("tug")) or receipt_blocks(seen.receipt):
            return seen, None, None
        rel = self.release(seen)
        if rel.state != "written":
            return None, None, Outcome(rel.state, rel.said, seen=rel.seen, pr=pr, checks=checks_obs)
        move = self._log_move(log, seen, self.last_op or {"op": "set", "op_id": ""}, rel.said)
        if want_move:
            return rel.seen, move, Outcome("released", why, seen=rel.seen, pr=pr, checks=checks_obs, move=move)
        return rel.seen, move, None

    def _card_ready(self, seen: Seen) -> tuple[str, Optional[Seen]]:
        """Re-read fresh ref, pass authority and redrive card state: ('go'|'carded'|'already'|'none'|'hold', seen)."""
        try:
            entries = self.s.read(self.s.fetch())
            doc = self.q.tug_doc(self.s)
            cur = entries.get(seen.key)
            if not isinstance(cur, dict) or self._foreign(cur):
                return "hold", seen
            row = self._receipt(doc, cur)[1]
        except (self.q.Unreachable, self.q.Torn, self.tp.Held):
            return "hold", seen
        fresh = Seen(seen.key, cur, row)
        c = row.get("card")
        if not isinstance(c, dict) or not isinstance(c.get("op_id"), str) or not c["op_id"]:
            return "none", fresh
        if self.q.ledger_state(cur) != self.q.PARKED or not _card_matches_park(cur, c):
            return "none", fresh
        if c.get("state") == "sent":
            return "already", fresh
        if c.get("state") != "owed":
            return "none", fresh
        why = (self._debt(seen.key) or self._moved(seen, entries, doc) or self._behind()
               or self._debt(seen.key) or self._moved(seen, entries, doc) or self._dry(doc, entries, seen.key))
        if why:
            return "hold", seen
        rd = self.q.redrive_lib()
        if rd.carded(self.q, cur):
            return "carded", fresh
        rc = cur.get("redrive_card")
        if rc is not None:
            if not isinstance(rc, dict):
                return "hold", seen
            if rc.get("park") == rd.mark(self.q, cur):
                if rc.get("state") == "pending":
                    # this host's own: its emitter lock is ours, so whoever reserved it here has ended
                    if rc.get("host") != self.q.host_name() and (
                            not _whole(rc.get("at")) or self.q.now() - rc["at"] < rd.CARD_PENDING_TTL):
                        return "hold", seen
                elif rc.get("state") != "carded":
                    return "hold", seen
        return "go", fresh

    def reconcile_card(self, seen: Seen, *, card_fn: Optional[Callable[..., bool]] = None) -> tuple[Optional[str], Optional[Seen]]:
        """Emit an owed person's park card and record its acknowledgment on the receipt (r4-4). The send is reserved in
        redrive's `redrive_card` first and closed with the acknowledgment, under redrive's emitter lock, so neither a peer nor
        redrive sends beside it. One gap is left: a card that went out while its host ended before the acknowledgment
        may go out again from another host once CARD_PENDING_TTL has passed."""
        c = seen.receipt.get("card")
        if not isinstance(c, dict) or not isinstance(c.get("op_id"), str) or not c["op_id"]:
            return None, seen
        if self.q.ledger_state(seen.entry) != self.q.PARKED or not _card_matches_park(seen.entry, c):
            return None, seen
        if c.get("state") == "sent":
            return "already", seen
        if c.get("state") != "owed":
            return None, seen
        try:
            with self.q.redrive_lib()._card_emitter(self.q, self.s, seen.key, seen.entry) as alone:
                return self._send_owed(seen, card_fn) if alone else ("owed", seen)
        except OSError:
            return "owed", seen

    def _send_owed(self, seen: Seen, card_fn: Optional[Callable[..., bool]]) -> tuple[Optional[str], Optional[Seen]]:
        """Reserve, send and acknowledge SEEN's owed card, this host's emitter held."""
        st, cur = self._card_ready(seen)
        if st not in ("go", "carded") or cur is None:
            return ("already" if st == "already" else "owed" if st == "hold" else None), cur
        c = cur.receipt["card"]

        def _ack_check(entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
            now_cur = entries.get(cur.key)
            if not isinstance(now_cur, dict) or self.q.ledger_state(now_cur) != self.q.PARKED or not _card_matches_park(now_cur, c):
                return "park no longer matches card"
            return None
        cond = {"id": cur.entry.get("id"), "state": cur.entry.get("state"), "park": cur.entry.get("park")}
        pat = _whole((cur.entry.get("park") or {}).get("at"))
        fields: dict[str, Any] = {"wake_carded": pat} if pat else {}
        if st == "go":
            rc = {"park": self.q.redrive_lib().mark(self.q, cur.entry), "rid": uuid.uuid4().hex, "host": self.q.host_name(),
                  "at": self.q.now(), "state": "pending"}
            took = self.write(cur, {"op": "set", "fields": {"redrive_card": rc},
                                    "cond": dict(cond, redrive_card=cur.entry.get("redrive_card"))},
                              "tug %s: card reserve %s" % (self.word, cur.key), check=_ack_check)
            if took.state != "written" or took.seen is None:
                return "owed", cur   # nothing sent
            cur, cond = took.seen, dict(cond, redrive_card=rc)
            op_id, code, why = c["op_id"], str(c.get("code") or ""), str(c.get("why") or "its landing stopped")
            at = _whole(c.get("at")) or self.q.now()
            sent = (bool(card_fn(cur.entry, op_id, code, why, at)) if card_fn is not None
                    else _send_person_card(self.q, self.s, cur.key, cur.entry, code, why))
            if not sent:
                back = self.write(cur, {"op": "set", "fields": {"redrive_card": None}, "cond": cond},
                                  "tug %s: card not sent %s" % (self.word, cur.key))
                return "owed", back.seen or cur
            fields["redrive_card"] = dict(rc, state="carded", carded_at=self.q.now())
        ack = {"op": "set", "fields": fields, "cond": cond}
        ack_parts = {"card": dict(c, state="sent", sent_at=self.q.now())}
        self.last_op, self.last_parts = ack, ack_parts
        got = self.write(cur, ack, "tug %s: card ack %s" % (self.word, cur.key), parts=ack_parts, check=_ack_check)
        return ("sent", got.seen) if got.state == "written" else ("owed", cur)

    def _after_park(self, key: str, cur_seen: Optional[Seen], has_card: bool,
                    card_fn: Optional[Callable[..., bool]]) -> tuple[Optional[str], Optional[Seen]]:
        if not has_card:
            return None, cur_seen
        if cur_seen is None:
            try:
                cur_seen = self.look(key)
            except (self.q.Unreachable, self.q.Torn, self.tp.Held):
                return "owed", None
        return self.reconcile_card(cur_seen, card_fn=card_fn)

    def _finish_write(self, seen: Seen, op: dict[str, Any], why: str, *,
                      parts: Optional[dict[str, Any]] = None, pr: Optional[dict[str, Any]] = None,
                      log: Optional[Callable[[dict[str, Any]], None]] = None,
                      card_fn: Optional[Callable[..., bool]] = None) -> Outcome:
        self.last_op, self.last_parts = op, parts
        cleanup = (op.get("op") == "set" and not parts and op.get("fields") == {"tug": None})
        if cleanup:
            cond_tug = (op.get("cond") or {}).get("tug") if isinstance(op.get("cond"), dict) else None
            if not self._owns(cond_tug):
                return Outcome("refused", "claim does not belong to this pass", seen=seen, pr=pr)
        cpart = (parts or {}).get("card")
        fields = op.get("fields")
        card_ack = (op.get("op") == "set" and isinstance(fields, dict) and set(fields) <= {"wake_carded", "redrive_card"}
                    and isinstance(cpart, dict) and cpart.get("state") == "sent")
        chk: Optional[Callable[[dict[str, Any], dict[str, Any]], Optional[str]]] = None
        if card_ack:
            def chk(entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
                cur = entries.get(seen.key)
                if not isinstance(cur, dict) or self.q.ledger_state(cur) != self.q.PARKED or not _card_matches_park(cur, cpart):
                    return "park no longer matches card"
                if "wake_carded" in fields and fields["wake_carded"] != _whole((cur.get("park") or {}).get("at")):
                    return "wake_carded does not match park"
                return None
        elif not cleanup:
            def chk(entries: dict[str, Any], doc: dict[str, Any]) -> Optional[str]:
                cur = entries.get(seen.key)
                if not isinstance(cur, dict) or self.q.ledger_state(cur) != self.q.LANDING:
                    return "not an active landing"
                if not self._mine(cur.get("tug"), self.q.now()):
                    return "this pass does not hold a live landing claim"
                return None
        got = self.write(seen, op, why, parts=parts, cleanup=cleanup, check=chk)
        if got.state != "written":
            return Outcome(got.state, got.said, seen=got.seen, pr=pr)
        if op.get("op") == "set":
            if cleanup:
                move = self._log_move(log, seen, op, got.said)
                return Outcome("released", got.said, seen=got.seen, pr=pr, move=move)
            cstate = "sent" if isinstance(cpart, dict) and cpart.get("state") == "sent" else None
            return Outcome("parked", got.said, seen=got.seen, pr=pr, card=cstate)
        proof = op.get("proof") if isinstance(op.get("proof"), dict) else {}
        head = str(proof.get("head") or (pr.get("head") or {}).get("sha") or "") if isinstance(pr, dict) else str(proof.get("head") or "")
        code = ("head moved" if op["op"] == "prove" and got.said == self.q.PARKED
                else str(op.get("code") or "") if got.said == self.q.PARKED else "")
        merge = str(proof.get("merge") or "") if op["op"] == "prove" and got.said != self.q.PARKED else ""
        move = self._log_move(log, seen, op, got.said, head=head, code=code, merge=merge)
        if got.said == self.q.PARKED:
            owed = isinstance((parts or {}).get("card"), dict) or _person_code(self.q, code)
            cstate, cseen = self._after_park(seen.key, got.seen, owed, card_fn)
            return Outcome("parked", got.said, seen=cseen, pr=pr, move=move, card=cstate)
        return Outcome("merged", got.said, seen=got.seen, pr=pr, move=move)

    def park(self, seen: Seen, code: str, why: str, *, person: bool = False, head: str = "",
             pr: Optional[dict[str, Any]] = None, card_fn: Optional[Callable[..., bool]] = None,
             log: Optional[Callable[[dict[str, Any]], None]] = None, op: Optional[dict[str, Any]] = None,
             parts: Optional[dict[str, Any]] = None) -> Outcome:
        """Park a landing via `unland`, recording an owed person card in the same CAS when it is a person's park."""
        if op is not None:
            return self._finish_write(seen, op, "tug %s: park %s" % (self.word, seen.key),
                                      parts=parts, pr=pr, log=log, card_fn=card_fn)
        e, t = seen.entry, self.q.now()
        if self.q.ledger_state(e) != self.q.LANDING:
            return Outcome("refused", "not an active landing", seen=seen, pr=pr)
        if not self._mine(e.get("tug"), t):
            return Outcome("refused", "this pass does not hold a live landing claim", seen=seen, pr=pr)
        is_person = bool(person or _person_code(self.q, code))
        hm = self.q.hold_mod()
        if is_person:
            row = hm.ROWS.get(code)
            eff_code = ("person" if isinstance(row, dict) and row.get("on") in ("", "finish") and row.get("actor") != hm.OWNER
                        else str(code or "person")[:120])
        else:
            eff_code = str(code or "landing-stopped")[:120]
        safe_why = hm.park_why(why, eff_code or "parked")
        op = {"op": "unland", "key": seen.key, "job_id": e.get("job_id"), "by": self.q.host_name(), "at": t,
              "cond": {f: e.get(f) for f in ("id", "state", "lease_n", "kind", "tip", "head", "pr", "tug", "tug_receipt")},
              "code": eff_code, "why": safe_why, **({"person": True} if is_person else {}),
              **self.q.said_tip(head or e.get("head"), e.get("head"))}
        self.q.mark_ops([op], actor="tick")
        p_parts = dict(parts or {})
        if is_person:
            p_parts["card"] = {"op_id": op["op_id"], "state": "owed", "code": eff_code, "why": safe_why,
                               "at": t, "lease_n": e.get("lease_n"), "park_gen": _whole(e.get("park_gen")) + 1}
        else:
            p_parts["card"] = None
        return self._finish_write(seen, op, "tug %s: %s #%s" % (self.word, eff_code, e.get("pr")),
                                  parts=p_parts, pr=pr, log=log, card_fn=card_fn)

    def settle(self, seen: Seen, hub: Hub, *, card_fn: Optional[Callable[..., bool]] = None,
               log: Optional[Callable[[dict[str, Any]], None]] = None, op: Optional[dict[str, Any]] = None,
               parts: Optional[dict[str, Any]] = None, allow_hold: bool = False) -> Outcome:
        """Read PR & protection afresh, settle a proved merge or closed PR, reconcile owed person cards,
        release unarmed green / unreadable protection, or return typed observations for S49–S52. PARTS without OP
        join the receipt with the proof of an owned merge, and with nothing else: a foreign head's prove parks."""
        if op is not None:
            return self._finish_write(seen, op, "tug %s: retry %s" % (self.word, seen.key),
                                      parts=parts, log=log, card_fn=card_fn)
        e = seen.entry
        if self.q.ledger_state(e) == self.q.PARKED and isinstance(seen.receipt.get("card"), dict):
            cstate, cseen = self.reconcile_card(seen, card_fn=card_fn)
            return Outcome("parked", "card %s" % (cstate or "none"), seen=cseen, card=cstate)
        if not (self.q.ledger_state(e) == self.q.LANDING and _whole(e.get("pr")) and e.get("head")):
            return Outcome("refused", "not an active landing", seen=seen)
        if not self._mine(e.get("tug"), self.q.now()):
            return Outcome("refused", "this pass does not hold a live landing claim", seen=seen)
        repo = str(self.q.repo_path(e.get("repo") or "/nonexistent"))
        slug, base, rwhy = hub.repo_info(repo)
        if not slug or not base:
            return Outcome("unread", rwhy or "repo did not read", seen=seen)
        pr_n = int(e["pr"])
        pr = hub.pull(slug, pr_n)
        if pr is None:
            return Outcome("unread", "PR #%d did not read" % pr_n, seen=seen)
        bad_id = _pr_identity_err(self.q, e, pr, slug)
        if bad_id:
            if bad_id[0] == "unread":
                return Outcome("unread", bad_id[1], seen=seen, pr=pr)
            rel_seen, rel_move, early = self._release_if_safe(seen, pr, bad_id[1], log=log)
            return early or Outcome("not-ours", "foreign: %s" % bad_id[1], seen=rel_seen, pr=pr, move=rel_move)
        if pr.get("merged_at"):
            return self._settle_merged(seen, hub, pr, slug, repo, pr_n, card_fn=card_fn, log=log, parts=parts)
        if pr.get("state") == "closed":
            return self.park(seen, "pr-closed", "its pull request closed unmerged",
                             head=pr["head"]["sha"], pr=pr, card_fn=card_fn, log=log)
        if pr.get("state") != "open":
            return Outcome("unread", "PR state %r does not read" % pr.get("state"), seen=seen, pr=pr)
        return self._settle_open(seen, hub, pr, slug, base, repo, pr_n, allow_hold=allow_hold, log=log)

    def _settle_merged(self, seen: Seen, hub: Hub, pr: dict[str, Any], slug: str, repo: str, pr_n: int, *,
                       card_fn: Optional[Callable[..., bool]], log: Optional[Callable[[dict[str, Any]], None]],
                       parts: Optional[dict[str, Any]] = None) -> Outcome:
        if pr.get("state") != "closed":
            return Outcome("unread", "merged PR state is %r" % pr.get("state"), seen=seen, pr=pr)
        merge_sha = pr.get("merge_commit_sha")
        if not (isinstance(merge_sha, str) and self.q.SHA_RE.fullmatch(merge_sha)):
            return Outcome("unread", "merged PR lacks a valid merge commit sha", seen=seen, pr=pr)
        e, head_sha = seen.entry, pr["head"]["sha"]
        owned, chain = self.q.owned_heads(e), []
        is_owned = head_sha in owned
        if not is_owned:
            pairs = hub.restack_receipts(slug, pr_n)
            if pairs is None:
                return Outcome("unread", "PR restack receipts did not read", seen=seen, pr=pr)
            reach = self.q.restacked_to(owned, pairs)
            is_owned = head_sha in reach
            if is_owned:
                chain = [p for p in pairs if p[0] in reach and p[1] not in owned]
        t = self.q.now()
        proof: dict[str, Any] = {"pr": pr_n, "head": head_sha, "merge": merge_sha, **self.q.merged_when(pr, repo)}
        if chain:
            proof["restacks"] = chain
        op: dict[str, Any] = {
            "op": "prove", "key": seen.key, "job_id": e.get("job_id"), "by": self.q.host_name(), "at": t,
            "cond": {f: e.get(f) for f in ("id", "state", "lease_n", "kind", "tip", "head", "pr", "tug", "tug_receipt")},
            "proof": proof, "why": "its pull request %s merged" % pr_n, **self.q.said_tip(head_sha),
        }
        self.q.mark_ops([op], actor="tick")
        laid: dict[str, Any] = (
            dict(parts or {}, card=None) if is_owned else
            {"card": {"op_id": op["op_id"], "state": "owed", "code": "head moved",
                      "why": "landed at a head its landing did not ready", "at": t,
                      "lease_n": e.get("lease_n"), "park_gen": _whole(e.get("park_gen")) + 1}}
        )
        return self._finish_write(seen, op, "tug %s: prove #%d" % (self.word, pr_n),
                                  parts=laid, pr=pr, log=log, card_fn=card_fn)

    def _settle_open(self, seen: Seen, hub: Hub, pr: dict[str, Any], slug: str, base: str, repo: str, pr_n: int, *,
                     allow_hold: bool, log: Optional[Callable[[dict[str, Any]], None]]) -> Outcome:
        e, head_sha = seen.entry, pr["head"]["sha"]
        restacks = None
        if head_sha not in self.q.owned_heads(e):
            restacks = hub.restack_receipts(slug, pr_n)
            if restacks is None:
                return Outcome("unread", "PR restack receipts did not read", seen=seen, pr=pr)
        reason = not_ours(self.q, e, pr, slug, base, restacks=restacks, allow_hold=allow_hold)
        if reason is not None:
            if reason[0] == "unread":
                return Outcome("unread", reason[1], seen=seen, pr=pr)
            rel_seen, rel_move, early = self._release_if_safe(seen, pr, reason[1], log=log)
            return early or Outcome("not-ours", "%s: %s" % reason, seen=rel_seen, pr=pr, move=rel_move)
        req, req_why = hub.required(slug, base, repo)
        if not req:
            # r4-13: no trustworthy required-checks set -> return the claim to its incumbent
            obs_u = CheckObs("unread", head_sha, (), (), req_why or "required checks unreadable")
            rel_seen, rel_move, early = self._release_if_safe(seen, pr, obs_u.why, log=log, checks_obs=obs_u)
            return early or Outcome("unread", obs_u.why, seen=rel_seen, pr=pr, checks=obs_u, move=rel_move)
        obs = checks(hub, slug, head_sha, base, repo, contexts=req)
        if obs.state == "unread":
            return Outcome("unread", obs.why, seen=seen, pr=pr, checks=obs)
        if obs.state == "pending":
            return Outcome("wait", obs.why or "required checks pending", seen=seen, pr=pr, checks=obs)
        if obs.state in ("red", "mixed", "cancelled"):
            return Outcome(obs.state, obs.why or "required checks %s" % obs.state, seen=seen, pr=pr, checks=obs)
        if pr.get("mergeable_state") == "dirty":
            return Outcome("dirty", "PR conflicts with %s" % base, seen=seen, pr=pr, checks=obs)
        if obs.state == "missing":
            return Outcome("wait", obs.why or "required context missing", seen=seen, pr=pr, checks=obs)
        if "auto_merge" not in pr:
            return Outcome("unread", "PR auto_merge state did not read", seen=seen, pr=pr, checks=obs)
        if pr.get("auto_merge"):
            return Outcome("wait", "green and armed for auto-merge", seen=seen, pr=pr, checks=obs)
        if receipt_blocks(seen.receipt):
            return Outcome("wait", "green and unarmed, but receipt still holds the PR", seen=seen, pr=pr, checks=obs)
        if not self._owns(seen.entry.get("tug")):
            return Outcome("refused", "claim does not belong to this pass", seen=seen, pr=pr, checks=obs)
        rel_seen, rel_move, early = self._release_if_safe(seen, pr, "green and unarmed: released for pr stuck",
                                                          log=log, checks_obs=obs, want_move=True)
        return early or Outcome("released", "green and unarmed: released for pr stuck",
                                seen=rel_seen, pr=pr, checks=obs, move=rel_move)


# ---- claims reader and incumbent action-time CAS exclusion ---------------------------------------------------------------

_BLOCKING_PARTS: tuple[tuple[str, Callable[[Any], bool]], ...] = (
    ("hold", active_hold),
    ("effect", pending_effect),
    ("fix", active_fix),
)


def same_repo(q: Any, a: Any, b: Any) -> bool:
    na, nb = _norm_repo(q, a), _norm_repo(q, b)
    return bool(na and nb and na == nb)


def _check_doc_maps(q: Any, doc: dict[str, Any]) -> None:
    """Validate optional top-level dicts in DOC; raise Torn when malformed."""
    for field in ("scopes", "passes"):
        val = doc.get(field)
        if val is not None and not isinstance(val, dict):
            raise _torn_err(q, "the tug's %s do not read" % field)


def _receipt_prs(q: Any, doc: dict[str, Any], repo: Optional[str]) -> list[dict[str, Any]]:
    """PRs excluded directly by an active hold, fix or pending effect receipt in DOC; raises Torn on malformed rows/parts."""
    out: list[dict[str, Any]] = []
    table = doc.get("landings")
    if table is None:
        return out
    if not isinstance(table, dict):
        raise _torn_err(q, "the tug's landings do not read")
    for w, rows in table.items():
        if not isinstance(rows, dict):
            raise _torn_err(q, "the tug's landings do not read")
        for name, row in rows.items():
            if not isinstance(row, dict):
                raise _torn_err(q, "a tug landing receipt does not read")
            for part_name, is_open in _BLOCKING_PARTS:
                if not is_open(row):
                    continue
                part = row.get(part_name)
                if not isinstance(part, dict):
                    raise _torn_err(q, "a tug landing %s receipt does not read" % part_name)
                pr_n, r_repo = _whole(part.get("pr")), part.get("repo")
                r_branch = part.get("branch") if isinstance(part.get("branch"), str) and part.get("branch") else ""
                if (pr_n or r_branch) and (repo is None or (r_repo and same_repo(q, r_repo, repo))):
                    out.append({"pr": pr_n, "branch": r_branch, "repo": r_repo or "", "receipt": name,
                                "reason": part_name, "word": w})
    return out


def _receipt_hit(rprs: list[dict[str, Any]], pr_n: int, branch: Optional[str]) -> Optional[dict[str, Any]]:
    """First active receipt in RPRS matching PR_N or BRANCH."""
    for rp in rprs:
        if (pr_n and rp["pr"] == pr_n) or (branch and rp.get("branch") == branch):
            return rp
    return None


def _config_path_err(common: Any, key: str) -> Optional[str]:
    """Fail closed when KEY (base or live layer) is a dangling/looping/unreadable symlink or under a broken parent link."""
    live = common.CONFIG / common.LIVE / key
    for path in (common.CONFIG / key, live):
        tag = "its live layer: " if path == live else ""
        try:
            path.lstat()
        except FileNotFoundError:
            if any(d.is_symlink() and not d.exists() for d in list(path.parents)[:3]):
                return "%s (%sa folder on its way is a dangling link)" % (key, tag)
            continue
        except OSError as x:
            return "%s (%s%s)" % (key, tag, x.strerror or type(x).__name__)
        try:
            path.stat()
        except OSError as x:
            return "%s (%s%s)" % (key, tag, x.strerror or type(x).__name__)
    return None


def stores_for_repo(q: Any, repo: Optional[str] = None) -> tuple[Optional[list[Any]], Optional[str]]:
    """(shared stores that can hold REPO's entries, why-unread). Empty list means no shared queue is configured."""
    reg, torn = q.common.read_registry()
    if torn:
        return None, "the registry does not read here"
    reg = reg or {}
    if repo:
        rs, split = q.common.scope_resolver(reg).target(str(q.repo_path(repo)))
        if split:
            return None, split
        if rs:
            shared, conf, out = q.scope_stores(reg), q.common.confidential_scopes(reg=reg), []
            for n in sorted(rs):
                st, _ = shared.get(n, (None, ""))
                if st is not None:
                    out.append(st)
                elif conf.get(n, {}).get("queue_repo") is not None:
                    return None, "its scope's shared queue does not read here"
            return out, None
    link_why = _config_path_err(q.common, "wharf-runs/queue-repo")
    if link_why:
        return None, link_why
    lines, why = q.common.config_read("wharf-runs/queue-repo")
    if why:
        return None, "wharf-runs/queue-repo does not read"
    url = q.home_of(lines)
    shared = q.scope_stores(reg)
    if q._scope_stores_unread(reg, shared):   # the sweep's own rule: a scope not cloned on this host is no unread one
        return None, "a scope's shared queue does not read here"
    return ([q.Fleet(url)] if url else []) + [st for st, _ in shared.values() if st is not None], None


def claims(q: Any, repo: Optional[str] = None) -> dict[str, Any]:
    """Read-only list of PRs currently held by the tug (for REPO, or across all reachable stores)."""
    stores, why = stores_for_repo(q, repo)
    if stores is None:
        return {"prs": [], "branches": [], "claims": [], "unreadable": True, "why": why or "unreadable"}
    t, prs, branches, rows = q.now(), set(), set(), []
    seen_pr: set[tuple[int, str, int]] = set()
    seen_br: set[tuple[int, str, str]] = set()
    for s in stores:
        try:
            entries = s.read(s.fetch())
            doc = q.tug_doc(s)
            _check_doc_maps(q, doc)
            rprs = _receipt_prs(q, doc, repo)
        except (q.Unreachable, q.Torn):
            said = "a scope's queue ref does not read" if isinstance(s, q.Scope) else "the queue ref does not read"
            return {"prs": [], "branches": [], "claims": [], "unreadable": True, "why": said}
        sid, word, hidden = id(s), (q.scope_hex(s.scope) if isinstance(s, q.Scope) else None), (isinstance(s, q.Scope) and repo is None)
        for k, e in entries.items():
            if (repo and not same_repo(q, e.get("repo"), repo)) or not held(e, t, doc, word, q=q):
                continue
            pr_n = _whole(e.get("pr"))
            nrepo = _norm_repo(q, e.get("repo"))
            if pr_n:
                prs.add(pr_n)
                seen_pr.add((sid, nrepo, pr_n))
            else:
                row, bad = receipt_of(doc, e, word)
                if bad:
                    said = "a scope's queue ref does not read" if isinstance(s, q.Scope) else "the queue ref does not read"
                    return {"prs": [], "branches": [], "claims": [], "unreadable": True, "why": said}
                active_prs: list[int] = []
                for part_name, is_open in _BLOCKING_PARTS:
                    if not is_open(row):
                        continue
                    part = (row or {}).get(part_name)
                    if not isinstance(part, dict):
                        said = "a scope's queue ref does not read" if isinstance(s, q.Scope) else "the queue ref does not read"
                        return {"prs": [], "branches": [], "claims": [], "unreadable": True, "why": said}
                    p_val = _whole(part.get("pr"))
                    if p_val:
                        prs.add(p_val)
                        seen_pr.add((sid, nrepo, p_val))
                        active_prs.append(p_val)
                pr_n = active_prs[0] if active_prs else 0
            if e.get("branch"):
                branches.add(e["branch"])
                seen_br.add((sid, nrepo, e["branch"]))
            rows.append({"pr": pr_n or None, "state": e.get("state"),
                         **({} if hidden else {"repo": e.get("repo"), "branch": e.get("branch"), "key": k})})
        for rp in rprs:
            nrepo = _norm_repo(q, rp["repo"])
            if rp["pr"]:
                prs.add(rp["pr"])
            if rp.get("branch"):
                branches.add(rp["branch"])
            if rp["pr"]:
                if (sid, nrepo, rp["pr"]) in seen_pr:
                    continue
                seen_pr.add((sid, nrepo, rp["pr"]))
            elif rp.get("branch"):
                if (sid, nrepo, rp["branch"]) in seen_br:
                    continue
                seen_br.add((sid, nrepo, rp["branch"]))
            else:
                continue
            rows.append({"pr": rp["pr"] or None, "reason": rp["reason"],
                         **({} if hidden else {"repo": rp["repo"], **({"branch": rp["branch"]} if rp.get("branch") else {})})})
    return {"prs": sorted(prs), "branches": sorted(branches) if repo else [], "claims": rows, "unreadable": False}


def _scope_may_act(q: Any, s: Any, e: dict[str, Any], doc: dict[str, Any]) -> bool:
    """True when an acting tug could claim E on store S (scope armed, live pass, or entry already has tug metadata)."""
    _check_doc_maps(q, doc)
    if e.get("tug") or e.get("tug_receipt") or e.get("tug_fix") or e.get("tug_hold"):
        return True
    reg, torn = q.common.read_registry()
    if torn:
        return True
    words = ([q.scope_hex(s.scope)] if isinstance(s, q.Scope) else
             [q.queue_blame().tug_word(q.common, n, reg or {})[0] for n in q.tug_scopes(e, reg or {})])
    scopes, passes = doc.get("scopes") or {}, doc.get("passes") or {}
    return any(isinstance(scopes.get(w), dict) and isinstance(scopes[w].get("armed"), dict)
               or isinstance(passes.get(w), dict) and passes[w].get("live") is True for w in words if w)


def incumbent_take(q: Any, repo: str, pr: Optional[int], mover: str, *, branch: Optional[str] = None,
                   ttl: int = INCUMBENT_TTL, dry: bool = False) -> tuple[str, dict[str, Any]]:
    """Acquire exclusive authority by CAS before an incumbent acts on a managed PR (read-only when DRY).
    Returns ('taken', lease), ('unmanaged', {}), ('held', {why}), or ('unread', {why})."""
    stores, why = stores_for_repo(q, repo)
    if stores is None:
        return "unread", {"why": why or "unreadable"}
    t, pr_n, tp, target = q.now(), _whole(pr), q.tugpublish(), None
    for s in stores:
        try:
            entries = s.read(s.fetch())
            doc = q.tug_doc(s)
            _check_doc_maps(q, doc)
            rprs = _receipt_prs(q, doc, repo)
        except (q.Unreachable, q.Torn):
            return "unread", {"why": "the queue ref does not read"}
        word = q.scope_hex(s.scope) if isinstance(s, q.Scope) else None
        hit = _receipt_hit(rprs, pr_n, branch)
        if hit:
            why_hit = "PR #%d is held by a tug receipt" % hit["pr"] if hit["pr"] else "branch is held by a tug receipt"
            return "held", {"why": why_hit}
        for k, e in entries.items():
            if not (isinstance(e, dict) and same_repo(q, e.get("repo"), repo)
                    and ((pr_n and _whole(e.get("pr")) == pr_n) or (branch and e.get("branch") == branch))):
                continue
            e_pr, e_br = _whole(e.get("pr")), (e.get("branch") if isinstance(e.get("branch"), str) else None)
            if held(e, t, doc, word, q=q) or _receipt_hit(rprs, e_pr, e_br):
                return "held", {"why": "claimed or held by the tug"}
            if not dry and target is None and q.ledger(e) and q.ledger_state(e) == q.LANDING and _scope_may_act(q, s, e, doc):
                target = (s, k, e, word, pr_n or e_pr, branch or e_br)
    if dry or target is None:
        return "unmanaged", {}
    s, k, e, word, check_pr, check_br = target
    t = q.now()   # the reads above may have taken minutes: the claim runs from its write, not from the first of them
    claim_val = {"by": q.host_name(), "mover": mover, "token": uuid.uuid4().hex, "at": t,
                 "until": t + max(30, min(int(ttl), 2 * PASS_MOST))}
    op = {"op": "set", "key": k, "fields": {"tug": claim_val}, "actor": "sweep" if mover == "restack" else "tick",
          "cond": {"id": e.get("id"), "state": e.get("state"), "lease_n": e.get("lease_n"), "tug": e.get("tug"),
                   "tug_receipt": e.get("tug_receipt")}}

    def fence(cur_entries: dict[str, Any]) -> Any:
        doc = q.tug_doc(s)
        _check_doc_maps(q, doc)
        rprs_now = _receipt_prs(q, doc, repo)
        cur = cur_entries.get(k)
        cur_pr = check_pr or (_whole(cur.get("pr")) if isinstance(cur, dict) else 0)
        cur_br = check_br or (cur.get("branch") if isinstance(cur, dict) and isinstance(cur.get("branch"), str) else None)
        if not isinstance(cur, dict) or held(cur, q.now(), doc, word, q=q) or _receipt_hit(rprs_now, cur_pr, cur_br):
            raise tp.Held("claimed or held by the tug")
        return None
    try:
        said = (s.do([op], "%s by %s: claim #%s" % (mover, q.host_name(), pr_n or k), defer=False, fence=fence) or [None])[0]
    except tp.Held as x:
        return "held", {"why": str(x)}
    except (q.Unreachable, q.Torn):
        if getattr(s, "pushed", False):
            incumbent_drop(q, {"store": s, "key": k, "tug": claim_val})
        return "unread", {"why": "the queue ref did not take the claim"}
    if said != "set":
        return "held", {"why": str(said or "moved")}
    lease = {"store": s, "key": k, "tug": claim_val}
    if not claim_live(claim_val, q.now()):
        incumbent_drop(q, lease)
        return "unread", {"why": "the queue ref took too long to take the claim"}
    return "taken", lease


def incumbent_check(q: Any, repo: str, pr: Optional[int], branch: Optional[str] = None) -> tuple[str, dict[str, Any]]:
    """Read-only action-time check for an incumbent: 'held', 'unread' or 'unmanaged'."""
    return incumbent_take(q, repo, pr, "check", branch=branch, dry=True)


def incumbent_drop(q: Any, lease: dict[str, Any]) -> bool:
    """Release an incumbent claim acquired by incumbent_take, by exact token."""
    if not lease or not lease.get("store") or not lease.get("tug"):
        return True
    s, k, tug = lease["store"], lease["key"], lease["tug"]
    op = {"op": "set", "key": k, "fields": {"tug": None}, "cond": {"tug": tug},
          "actor": "sweep" if tug.get("mover") == "restack" else "tick"}
    try:
        return (s.do([op], "%s by %s: release" % (tug.get("mover") or "incumbent", q.host_name()), defer=False) or [None])[0] == "set"
    except (q.Unreachable, q.Torn):
        return False


def incumbent_renew(q: Any, repo: str, pr: Optional[int], lease: dict[str, Any], *, branch: Optional[str] = None,
                    ttl: int = INCUMBENT_TTL) -> bool:
    """True when LEASE's exact token still stands on the ref, renewed by CAS for TTL more: asked right before an effect that
    slow work came ahead of (a rebase before its push). False when another mover took the entry, a receipt holds the PR now,
    or the ref does not say. A guard that took no claim has nothing to renew: its caller asks the guard again instead."""
    if not lease or not lease.get("store") or not lease.get("tug"):
        return True
    s, k, tug, pr_n, t = lease["store"], lease["key"], lease["tug"], _whole(pr), q.now()
    renewed = dict(tug, until=t + max(30, min(int(ttl), 2 * PASS_MOST)))

    def fence(cur_entries: dict[str, Any]) -> Any:
        doc = q.tug_doc(s)
        _check_doc_maps(q, doc)
        cur = cur_entries.get(k)
        cur = cur if isinstance(cur, dict) else {}
        if _receipt_hit(_receipt_prs(q, doc, repo), pr_n or _whole(cur.get("pr")), branch or cur.get("branch")):
            raise q.tugpublish().Held("held by a tug receipt")
        return None
    op = {"op": "set", "key": k, "fields": {"tug": renewed}, "cond": {"tug": tug},
          "actor": "sweep" if tug.get("mover") == "restack" else "tick"}
    try:
        said = (s.do([op], "%s by %s: renew" % (tug.get("mover") or "incumbent", q.host_name()), defer=False, fence=fence)
                or [None])[0]
    except (q.Unreachable, q.Torn, q.tugpublish().Held):
        if getattr(s, "pushed", False):
            incumbent_drop(q, dict(lease, tug=renewed))   # the push may have landed: the caller's drop holds the old value
        return False
    if said != "set":
        return False
    lease["tug"] = renewed
    return True


# ---- shared peer entrypoints for autofinish, pr and lander_tick ----------------------------------------------------------

_TUG_KEYS = ("wharf-runs/tug-live", "wharf-runs/tug-s1", "wharf-runs/tug-s2")
_TUG_HOLDS = ("off", "fail")
_DQ: dict[str, Any] = {}


def _dq(common: Any) -> Any:
    exe = common.tool("dispatch-queue")
    if not exe or not Path(exe).exists():
        return None
    key = str(exe)
    if key not in _DQ:
        _DQ[key] = common.load_source("tugland_dq", key)
    return _DQ[key]


def _tug_switch_err(common: Any) -> Optional[str]:
    """Validate base and live-layer tug switches (matching queue_blame.tug_entries); return unread reason or None."""
    for key in _TUG_KEYS:
        live = common.CONFIG / common.LIVE / key
        for path in (common.CONFIG / key, live):
            try:
                path.lstat()
            except FileNotFoundError:
                if any(d.is_symlink() and not d.exists() for d in list(path.parents)[:3]):
                    return "%s (%sa folder on its way is a dangling link)" % (
                        key, "its live layer: " if path == live else "")
                continue
            except OSError as x:
                return "%s (%s)" % (key, x.strerror or type(x).__name__)
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError) as x:
                return "%s (%s%s)" % (key, "its live layer: " if path == live else "", type(x).__name__)
            if path == live and not common.config_project_entries(text.splitlines()):
                return "%s (its live layer: holds no line)" % key
            if path == live and key not in common.live_keys():
                return "%s (its live layer: this checkout does not declare the key)" % key
            if any(t.lower() in _TUG_HOLDS for t in common.config_dropped(text.splitlines())):
                return "%s (a value with no scope stands after a note)" % key
        entries, why = common.config_read_project(key)
        if why:
            return "%s (%s)" % (key, why)
        if any(w.lower() == common.SCOPE_MARK[:-1] and len(v) > 8 and v[8] == ":"
               and all(c in "0123456789abcdef" for c in v[:8].lower()) for w, v in entries):
            return "%s (a line stands under a whole marker, where the bare 8 hex belongs)" % key
    return None


def tug_configured(common: Any, repo: Any) -> tuple[bool, Optional[str]]:
    """(configured, unread_why) for REPO: True whenever REPO has a shared queue store (even without host-local tug-*
    files), failing closed when any tug switch (base or live layer), registry or queue-repo config does not read."""
    why = _tug_switch_err(common)
    if why:
        return False, why
    reg, torn = common.read_registry()
    if torn:
        return False, "the scope registry does not read"
    rs, split = common.scope_resolver(reg or {}).target(str(repo))
    if split:
        return False, split
    conf = common.confidential_scopes(reg=reg or {})
    if rs:
        return any(conf.get(n, {}).get("queue_repo") is not None for n in rs), None
    link_why = _config_path_err(common, "wharf-runs/queue-repo")
    if link_why:
        return False, link_why
    lines, why = common.config_read("wharf-runs/queue-repo")
    if why:
        return False, "wharf-runs/queue-repo does not read"
    return (any(l.strip() and not l.strip().startswith("#") for l in (lines or []))
            or any(sc.get("queue_repo") is not None for sc in conf.values())), None


def skip_prs(common: Any, repo: Any, q_cmd: Optional[str] = None,
             run_fn: Optional[Callable[[list[str], int], tuple[Optional[int], str, str]]] = None) -> tuple[set[int], Optional[str]]:
    """(PR numbers to skip, unread_why) for REPO from `dispatch-queue tug claims`."""
    exe = q_cmd
    if exe:
        why = _tug_switch_err(common)
        if why:
            return set(), why
    else:
        ok, unread = tug_configured(common, repo)
        if unread:
            return set(), unread
        if not ok:
            return set(), None
        found = common.tool("dispatch-queue")
        exe = str(found) if found else ""
    if not exe or not Path(exe).exists():
        return set(), "dispatch-queue is not installed"
    argv = ([exe] if os.access(exe, os.X_OK) and not str(exe).endswith(".py") else [sys.executable, exe]) + [
        "tug", "claims", "--repo", str(repo), "--json"]
    if run_fn:
        rc, out, err = run_fn(argv, 60)
    else:
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            rc, out, err = r.returncode, r.stdout, r.stderr
        except (OSError, subprocess.TimeoutExpired) as e:
            return set(), "tug claims did not run (%s)" % type(e).__name__
    try:
        d = json.loads(out) if out.strip() else None
    except ValueError:
        d = None
    if rc != 0 or not isinstance(d, dict) or d.get("unreadable"):
        why = d.get("why") if isinstance(d, dict) and d.get("why") else ((err or out or "").strip().splitlines()[:1] or ["tug claims exit %s" % rc])[0]
        return set(), str(why)
    return {int(n) for n in d.get("prs") or () if isinstance(n, int) and not isinstance(n, bool) and n > 0}, None


def peer_guard(common: Any, repo: Any, pr: Optional[int], mover: str, *, branch: Optional[str] = None,
               dry: bool = False, ttl: int = INCUMBENT_TTL) -> tuple[str, dict[str, Any]]:
    """Peer-callable action-time CAS exclusion: returns ('taken', lease), ('unmanaged', {}), ('held', {why}), or ('unread', {why}).
    A queue clone this login cannot open or write (an OSError) is unread too, so one PR's caller never ends on it."""
    ok, unread = tug_configured(common, repo)
    if unread:
        return "unread", {"why": unread}
    if not ok:
        return "unmanaged", {}
    q = _dq(common)
    if q is None:
        return "unread", {"why": "dispatch-queue is not installed"}
    try:
        return incumbent_take(q, str(repo), pr, mover, branch=branch, dry=dry, ttl=ttl)
    except OSError as x:
        return "unread", {"why": "the queue clone does not open here (%s)" % type(x).__name__}


def peer_renew(common: Any, repo: Any, pr: Optional[int], lease: dict[str, Any], *, branch: Optional[str] = None) -> bool:
    """incumbent_renew for a peer: True to go on with the effect."""
    q = _dq(common) if lease and lease.get("store") else None
    try:
        return True if q is None else incumbent_renew(q, str(repo), pr, lease, branch=branch)
    except OSError:
        return False


def peer_drop(common: Any, lease: dict[str, Any]) -> bool:
    q = _dq(common) if lease and lease.get("store") else None
    try:
        return True if q is None else incumbent_drop(q, lease)
    except OSError:
        return False   # the claim ends by its own `until`


# ---- S46: fresh GitHub/protection reader (Hub), ownership check (not_ours), typed checks, and person cards -----------

def _iso_epoch(text: Any) -> Optional[float]:
    if not isinstance(text, str) or not text:
        return None
    s = text.strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    s = _ISO_FRAC_RE.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), s, count=1)
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.timestamp()


def _norm_login(raw: Any) -> str:
    s = raw.strip().lstrip("@").strip() if isinstance(raw, str) else ""
    return s.lower() if s and not any(c.isspace() for c in s) else ""


def _extract_contexts(prot: Any, where: str = "protection") -> tuple[Optional[list[str]], Optional[str]]:
    if not isinstance(prot, dict):
        return None, "%s is not a JSON object" % where
    names: list[str] = []
    contexts, checks_raw = prot.get("contexts"), prot.get("checks")
    if contexts is not None and not isinstance(contexts, list):
        return None, "%s: contexts is not a list" % where
    if checks_raw is not None and not isinstance(checks_raw, list):
        return None, "%s: checks is not a list" % where
    for c in contexts or ():
        if not isinstance(c, str) or not c:
            return None, "%s: a context is not a non-empty string" % where
        if c not in names:
            names.append(c)
    for item in checks_raw or ():
        ctx = item.get("context") if isinstance(item, dict) else None
        if not isinstance(ctx, str) or not ctx:
            return None, "%s: a check has no context name" % where
        if ctx not in names:
            names.append(ctx)
    return names, None


def _git_bytes(repo: str, *args: str) -> Optional[subprocess.CompletedProcess[bytes]]:
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX")}
    env.update(GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(repo)),
               LC_ALL="C", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    try:
        return subprocess.run(["git", "--literal-pathspecs", "-C", repo, *args],
                              capture_output=True, timeout=30, stdin=subprocess.DEVNULL, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _read_base_protection(repo: str, base: str) -> tuple[Optional[list[str]], Optional[str]]:
    """Read origin/<base>:.github/main-protection.json safely; ([], None) if absent, (None, why) if unreadable."""
    if not (Path(repo) / ".git").exists():
        return None, "repo checkout does not exist here"
    ref = "refs/remotes/origin/%s" % base
    chk = _git_bytes(repo, "rev-parse", "--verify", "--quiet", "%s^{commit}" % ref)
    if chk is None or chk.returncode != 0:
        return None, "origin/%s does not read" % base
    for prefix, is_leaf in ((".github", False), (".github/main-protection.json", True)):
        ls = _git_bytes(repo, "ls-tree", "-z", ref, "--", prefix)
        if ls is None or ls.returncode != 0:
            return None, "origin/%s:%s does not read" % (base, prefix)
        entries = [e for e in ls.stdout.split(b"\x00") if e]
        if not entries:
            return [], None
        meta = entries[0].split(b"\t", 1)[0].decode("ascii", errors="replace").split()
        if len(meta) != 3 or meta[0] == "120000" or meta[1] != ("blob" if is_leaf else "tree"):
            return None, "origin/%s:%s is not a plain %s" % (base, prefix, "file" if is_leaf else "directory")
        if is_leaf:
            blob = _git_bytes(repo, "cat-file", "blob", meta[2])
            if blob is None or blob.returncode != 0:
                return None, "origin/%s:%s did not read" % (base, prefix)
            try:
                data = json.loads(blob.stdout.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError):
                return None, "origin/%s:%s is not valid JSON" % (base, prefix)
            if not isinstance(data, dict):
                return None, "origin/%s:%s is not a JSON object" % (base, prefix)
            rsc = data.get("required_status_checks")
            return ([], None) if rsc is None else _extract_contexts(rsc, "origin/%s:%s" % (base, prefix))
    return [], None


class Hub:
    """Fresh GitHub and origin/<base> reads for a tug pass (S46). Inject API / DECLARED / REPO_FN in tests."""

    def __init__(self, q: Any, api: Optional[Callable[..., tuple[int, Any]]] = None, *,
                 tok: Optional[str] = None, now: Optional[Callable[[], float]] = None,
                 declared: Optional[Callable[[str, str], tuple[Optional[list[str]], Optional[str]]]] = None,
                 repo_fn: Optional[Callable[[str], tuple[Optional[str], Optional[str], Optional[str]]]] = None) -> None:
        self.q, self.tok = q, tok
        self._api = api
        self.now = now or (lambda: float(q.now()))
        self._declared = declared
        self._repo_fn = repo_fn

    def api(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        if self._api is not None:
            return self._api(method, path, body)
        return self.q.common.api(method, path, body, tok=self.tok)

    def repo_info(self, repo: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
        if self._repo_fn is not None:
            return self._repo_fn(repo)
        if not (Path(repo) / ".git").exists():
            return None, None, "repo checkout does not exist here"
        rc, remote = self.q.git_in(repo, "config", "--get", "remote.origin.url",
                                   ceiling=os.path.dirname(os.path.realpath(repo)))
        slug = self.q.common.repo_slug(remote.strip()) if rc == 0 else None
        if not slug:
            return None, None, "repo origin slug did not read"
        base = self.q.landed_mod().main_read(repo)
        if not isinstance(base, str) or not base:
            return None, None, "repo main branch did not read"
        return slug, base, None

    def declared_required(self, repo: str, base: str) -> tuple[Optional[list[str]], Optional[str]]:
        if self._declared is not None:
            return self._declared(repo, base)
        return _read_base_protection(repo, base)

    def pull(self, slug: str, pr: int) -> Optional[dict[str, Any]]:
        st, body = self.api("GET", "/repos/%s/pulls/%d" % (slug, pr))
        return body if st == 200 and isinstance(body, dict) else None

    def pages(self, slug: str, path: str, field: Optional[str] = None, max_pages: int = 20) -> Optional[list[dict[str, Any]]]:
        out: list[dict[str, Any]] = []
        sep = "&" if "?" in path else "?"
        for page in range(1, max_pages + 1):
            st, body = self.api("GET", "/repos/%s/%s%sper_page=100&page=%d" % (slug, path, sep, page))
            rows = body.get(field) if field and isinstance(body, dict) else (body if not field else None)
            if st != 200 or not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
                return None
            out.extend(rows)
            if len(rows) < 100:
                return out
        return None

    def check_runs(self, slug: str, sha: str) -> Optional[list[dict[str, Any]]]:
        return self.pages(slug, "commits/%s/check-runs?filter=all" % sha, "check_runs")

    def statuses(self, slug: str, sha: str) -> Optional[list[dict[str, Any]]]:
        return self.pages(slug, "commits/%s/status" % sha, "statuses")

    def run(self, slug: str, run_id: str) -> Optional[dict[str, Any]]:
        st, body = self.api("GET", "/repos/%s/actions/runs/%s" % (slug, run_id))
        return body if st == 200 and isinstance(body, dict) else None

    def job_attempt(self, slug: str, url: str) -> Optional[int]:
        """The run attempt the job behind a check run's URL belongs to, or None where it does not read."""
        m = _JOB_ID_RE.search(url)
        if m is None:
            return None
        st, body = self.api("GET", "/repos/%s/actions/jobs/%s" % (slug, m.group(1)))
        return (_whole(body.get("run_attempt")) or None) if st == 200 and isinstance(body, dict) else None

    def _restack_logins(self) -> Optional[set[str]]:
        st, me = self.api("GET", "/user")
        me_login = _norm_login(me.get("login")) if st == 200 and isinstance(me, dict) else ""
        if not me_login:
            return None
        reg, torn = self.q.common.read_registry()
        if torn:
            return None
        out = {me_login}
        if isinstance(reg, dict):
            for key in ("machine_account", "owner_account"):
                acct = _norm_login(reg.get(key))
                if acct:
                    out.add(acct)
        return out

    def restack_receipts(self, slug: str, pr: int) -> Optional[list[list[str]]]:
        logins = self._restack_logins()
        if logins is None:
            return None
        comments = self.pages(slug, "issues/%d/comments" % pr, max_pages=getattr(self.q, "RESTACK_PAGES", 5))
        if comments is None:
            return None
        pairs: list[list[str]] = []
        for c in comments:
            user = c.get("user")
            login = _norm_login(user.get("login")) if isinstance(user, dict) else ""
            if c.get("author_association") != "OWNER" and login not in logins:
                continue
            body = str(c.get("body") or "")
            new, old = self.q.RESTACK_PUSHED_RE.findall(body), self.q.RESTACK_FROM_RE.findall(body)
            if len(set(new)) == 1 and len(set(old)) == 1 and new[0] != old[0]:
                pairs.append([old[0], new[0]])
        return pairs

    def required(self, slug: str, base: str, repo: str) -> tuple[Optional[list[str]], Optional[str]]:
        """Live required contexts verified against origin/<base>:.github/main-protection.json (r4-13).
        Never substitutes the file alone and never shrinks to ['check']."""
        qbase = urllib.parse.quote(base, safe="")
        live: Optional[list[str]] = None
        st, body = self.api("GET", "/repos/%s/branches/%s/protection/required_status_checks" % (slug, qbase))
        if st == 200 and isinstance(body, dict):
            live, err = _extract_contexts(body, "required status checks")
            if err:
                return None, err
        elif st in (403, 404):
            st2, br = self.api("GET", "/repos/%s/branches/%s" % (slug, qbase))
            if st2 != 200 or not isinstance(br, dict):
                return None, "branch %s protection did not read (HTTP %s)" % (base, st2)
            prot = br.get("protection")
            if not isinstance(prot, dict) or prot.get("enabled") is not True:
                return None, "branch %s protection is hidden or disabled" % base
            live, err = _extract_contexts(prot.get("required_status_checks"), "branch %s protection" % base)
            if err:
                return None, err
        else:
            return None, "required status checks did not read (HTTP %s)" % st
        if not live:
            return None, "live protection names no required checks"
        declared, err = self.declared_required(repo, base)
        if err or declared is None:
            return None, err or "declared protection did not read"
        missing = [c for c in declared if c not in live]
        if missing:
            return None, "live protection misses declared checks: %s" % ", ".join(missing)
        return live, None


def _pr_identity_err(q: Any, entry: dict[str, Any], pr: Any, slug: str) -> Optional[tuple[str, str]]:
    """Verify PR number, branch ref, valid head SHA and non-fork repo (applies to open, closed and merged PRs)."""
    if not isinstance(pr, dict):
        return "unread", "PR did not read"
    if pr.get("number") != entry.get("pr"):
        return "foreign", "PR number %r does not match %r" % (pr.get("number"), entry.get("pr"))
    head = pr.get("head")
    if not isinstance(head, dict) or head.get("ref") != entry.get("branch"):
        return "foreign", "PR branch does not match"
    sha = head.get("sha")
    if not isinstance(sha, str) or not q.SHA_RE.fullmatch(sha):
        return "unread", "PR head sha does not read"
    if "repo" in head:
        hrepo = head.get("repo")
        if not isinstance(hrepo, dict) or str(hrepo.get("full_name") or "").lower() != slug.lower():
            return "foreign", "PR head is from another repository"
    base_obj = pr.get("base")
    if isinstance(base_obj, dict) and "repo" in base_obj:
        brepo = base_obj.get("repo")
        if not isinstance(brepo, dict) or str(brepo.get("full_name") or "").lower() != slug.lower():
            return "foreign", "PR base is in another repository"
    return None


def not_ours(q: Any, entry: dict[str, Any], pr: Any, slug: str, base: str, *,
             restacks: Optional[list[list[str]]] = None, allow_hold: bool = False) -> Optional[tuple[str, str]]:
    """None when open PR is ours to judge (matching repo/branch/base, ready, unheld, owned or restacked head);
    otherwise (kind, why) where kind is 'foreign', 'foreign-head', 'draft', 'hold', 'lander-hold', or 'unread'."""
    bad = _pr_identity_err(q, entry, pr, slug)
    if bad:
        return bad
    if (pr.get("base") or {}).get("ref") != base:
        return "foreign", "PR base is not %s" % base
    draft = pr.get("draft")
    if not isinstance(draft, bool):
        return "unread", "PR draft flag does not read"
    if draft:
        return "draft", "PR is a draft"
    labels = pr.get("labels")
    if not isinstance(labels, list) or any(not isinstance(l, dict) or not isinstance(l.get("name"), str) or not l["name"]
                                           for l in labels):
        return "unread", "PR labels do not read"
    names = {l["name"] for l in labels}
    if "hold" in names:
        return "hold", "PR carries hold"
    if "lander-hold" in names and not allow_hold:
        return "lander-hold", "PR carries lander-hold"
    sha = pr["head"]["sha"]
    owned = q.owned_heads(entry)
    if sha not in owned:
        if restacks is None:
            return "foreign-head", "PR head %s is not owned by this landing" % sha[:12]
        if sha not in q.restacked_to(owned, restacks):
            return "foreign-head", "PR head %s has no restack chain from this landing" % sha[:12]
    return None


def _latest_check_run(runs: list[dict[str, Any]], name: str) -> Optional[dict[str, Any]]:
    best: Optional[dict[str, Any]] = None
    best_key: tuple[bool, float, int] = (False, -1.0, -1)
    for r in runs:
        if r.get("name") != name or str(r.get("conclusion") or "").lower() == "skipped":
            continue
        pending = str(r.get("status") or "").lower() in PENDING_STATES
        ts = _iso_epoch(r.get("started_at") or r.get("completed_at") or r.get("created_at")) or 0.0
        rid = r.get("id")
        key = (pending, ts, rid if isinstance(rid, int) and not isinstance(rid, bool) else 0)
        if best is None or key > best_key:
            best, best_key = r, key
    return best


def _latest_status(statuses: list[dict[str, Any]], ctx: str) -> Optional[dict[str, Any]]:
    best: Optional[dict[str, Any]] = None
    best_key: tuple[float, int] = (-1.0, -1)
    for s in statuses:
        if s.get("context") != ctx:
            continue
        ts = _iso_epoch(s.get("updated_at") or s.get("created_at")) or 0.0
        sid = s.get("id")
        key = (ts, sid if isinstance(sid, int) and not isinstance(sid, bool) else 0)
        if best is None or key > best_key:
            best, best_key = s, key
    return best


def _classify_run(hub: Hub, slug: str, ctx: str, kind: str, run_id: str, base_concl: str,
                  base_made: Optional[float], url: str, head_tested: bool) -> CheckItem:
    run = hub.run(slug, run_id)
    if run is None:
        return CheckItem(ctx, "unreadable", kind, run_id=run_id, conclusion=base_concl, url=url,
                         head_tested=head_tested, why="Actions run %s did not read" % run_id)
    r_status, r_concl = str(run.get("status") or "").lower(), str(run.get("conclusion") or "").lower()
    att = _whole(run.get("run_attempt")) or None
    run_made = _iso_epoch(run.get("created_at"))
    made = run_made if not head_tested else (run_made if run_made is not None else base_made)
    if r_status in PENDING_STATES:
        return CheckItem(ctx, "pending", kind, run_id=run_id, attempt=att, conclusion=r_concl or base_concl,
                         made=made, url=url, head_tested=head_tested, why="%s run %s is %s" % (ctx, run_id, r_status))
    if r_status != "completed":
        return CheckItem(ctx, "unreadable", kind, run_id=run_id, attempt=att, conclusion=r_concl or base_concl,
                         made=made, url=url, head_tested=head_tested,
                         why="%s run %s has unknown status %r" % (ctx, run_id, r_status))
    if kind != "status" and att != 1:
        att = hub.job_attempt(slug, url)   # the run's newest attempt may hold no such job: this verdict is an older one's
    if not head_tested and run_made is None:
        return CheckItem(ctx, "unreadable", kind, run_id=run_id, attempt=att, conclusion=r_concl or base_concl,
                         url=url, head_tested=head_tested, why="Actions run %s created_at did not read" % run_id)
    if r_concl == "cancelled":
        if kind != "status" and base_concl in RED_CONCLUSIONS:
            return CheckItem(ctx, "failed", kind, run_id=run_id, attempt=att, conclusion=base_concl,
                             made=made, url=url, head_tested=head_tested, why="%s run %s ended %s" % (ctx, run_id, base_concl))
        return CheckItem(ctx, "cancelled", kind, run_id=run_id, attempt=att, conclusion="cancelled",
                         made=made, url=url, head_tested=head_tested, why="%s run %s was cancelled" % (ctx, run_id))
    if r_concl in RED_CONCLUSIONS:
        return CheckItem(ctx, "failed", kind, run_id=run_id, attempt=att, conclusion=r_concl,
                         made=made, url=url, head_tested=head_tested, why="%s run %s ended %s" % (ctx, run_id, r_concl))
    return CheckItem(ctx, "unreadable", kind, run_id=run_id, attempt=att, conclusion=r_concl or base_concl,
                     made=made, url=url, head_tested=head_tested,
                     why="%s run %s ended %s (check %s)" % (ctx, run_id, r_concl or "unknown", base_concl or "unknown"))


def _classify_check_run(hub: Hub, slug: str, ctx: str, cr: dict[str, Any]) -> CheckItem:
    status, concl = str(cr.get("status") or "").lower(), str(cr.get("conclusion") or "").lower()
    url = str(cr.get("details_url") or "")
    m = _RUN_ID_RE.search(url)
    rid = m.group(1) if m else None
    made = _iso_epoch(cr.get("started_at") or cr.get("completed_at") or cr.get("created_at"))
    if status in PENDING_STATES:
        return CheckItem(ctx, "pending", "check-run", run_id=rid, conclusion=concl, made=made, url=url,
                         head_tested=False, why="%s is %s" % (ctx, status))
    if status != "completed":
        return CheckItem(ctx, "unreadable", "check-run", run_id=rid, conclusion=concl, made=made, url=url,
                         head_tested=False, why="%s has unknown status %r" % (ctx, status))
    if concl in ("success", "neutral"):
        return CheckItem(ctx, "pass", "check-run", run_id=rid, conclusion=concl, made=made, url=url, head_tested=False)
    if concl not in RED_CONCLUSIONS and concl != "cancelled":
        return CheckItem(ctx, "unreadable", "check-run", run_id=rid, conclusion=concl, made=made, url=url,
                         head_tested=False, why="%s has unknown conclusion %r" % (ctx, concl))
    if rid:
        return _classify_run(hub, slug, ctx, "check-run", rid, concl, made, url, False)
    if concl == "cancelled":
        return CheckItem(ctx, "cancelled", "check-run", conclusion="cancelled", made=made, url=url,
                         head_tested=False, why="%s was cancelled" % ctx)
    return CheckItem(ctx, "failed", "check-run", conclusion=concl, made=made, url=url,
                     head_tested=False, why="%s ended %s" % (ctx, concl))


def _classify_status(hub: Hub, slug: str, ctx: str, st: dict[str, Any]) -> CheckItem:
    s_state, url = str(st.get("state") or "").lower(), str(st.get("target_url") or "")
    m = _RUN_ID_RE.search(url)
    rid = m.group(1) if m else None
    made = _iso_epoch(st.get("updated_at") or st.get("created_at"))
    if s_state in PENDING_STATES:
        return CheckItem(ctx, "pending", "status", run_id=rid, conclusion=s_state, made=made, url=url,
                         head_tested=True, why="%s is %s" % (ctx, s_state))
    if s_state == "success":
        return CheckItem(ctx, "pass", "status", run_id=rid, conclusion="success", made=made, url=url, head_tested=True)
    if s_state in ("failure", "error"):
        if rid:
            return _classify_run(hub, slug, ctx, "status", rid, s_state, made, url, True)
        return CheckItem(ctx, "failed", "status", conclusion=s_state, made=made, url=url,
                         head_tested=True, why="%s ended %s" % (ctx, s_state))
    return CheckItem(ctx, "unreadable", "status", run_id=rid, conclusion=s_state, made=made, url=url,
                     head_tested=True, why="%s has unknown status %r" % (ctx, s_state))


def _classify_trigger(hub: Hub, slug: str, ctx: str, runs: list[dict[str, Any]], now_t: float) -> CheckItem:
    tr = _latest_check_run(runs, "trigger")
    if tr is None:
        return CheckItem(ctx, "missing", "missing", why="required context %s has not reported" % ctx)
    status, concl = str(tr.get("status") or "").lower(), str(tr.get("conclusion") or "").lower()
    url = str(tr.get("details_url") or "")
    m = _RUN_ID_RE.search(url)
    rid = m.group(1) if m else None
    made = _iso_epoch(tr.get("started_at") or tr.get("completed_at") or tr.get("created_at"))
    if status in PENDING_STATES:
        return CheckItem(ctx, "pending", "trigger", run_id=rid, conclusion=concl, made=made, url=url,
                         head_tested=True, why="%s trigger is %s" % (ctx, status))
    if status != "completed":
        return CheckItem(ctx, "unreadable", "trigger", run_id=rid, conclusion=concl, made=made, url=url,
                         head_tested=True, why="%s trigger has unknown status %r" % (ctx, status))
    if concl == "success":
        end = _iso_epoch(tr.get("completed_at") or tr.get("started_at"))
        if end is None:
            return CheckItem(ctx, "unreadable", "trigger", run_id=rid, url=url, head_tested=True,
                             why="trigger completed_at did not read")
        if now_t - end <= TRIGGER_WAIT_S:
            return CheckItem(ctx, "pending", "trigger", run_id=rid, conclusion="success", made=end, url=url,
                             head_tested=True, why="%s trigger succeeded; waiting for status" % ctx)
        return CheckItem(ctx, "missing", "trigger", run_id=rid, conclusion="success", made=end, url=url,
                         head_tested=True, why="%s trigger succeeded over an hour ago with no status" % ctx)
    if concl not in RED_CONCLUSIONS and concl != "cancelled":
        return CheckItem(ctx, "unreadable", "trigger", run_id=rid, conclusion=concl, made=made, url=url,
                         head_tested=True, why="%s trigger has unknown conclusion %r" % (ctx, concl))
    if rid:
        return _classify_run(hub, slug, ctx, "trigger", rid, concl, made, url, True)
    if concl == "cancelled":
        return CheckItem(ctx, "cancelled", "trigger", conclusion="cancelled", made=made, url=url,
                         head_tested=True, why="%s trigger was cancelled" % ctx)
    return CheckItem(ctx, "failed", "trigger", run_id=rid, conclusion=concl, made=made, url=url,
                     head_tested=True, why="%s trigger ended %s" % (ctx, concl))


_ITEM_RANK = {"unreadable": 5, "pending": 4, "failed": 3, "cancelled": 2, "missing": 1, "pass": 0}


def _combine_items(a: Optional[CheckItem], b: Optional[CheckItem]) -> Optional[CheckItem]:
    if a is None or b is None:
        return a or b
    return a if _ITEM_RANK[a.state] >= _ITEM_RANK[b.state] else b


def checks(hub: Hub, slug: str, sha: str, base: str, repo: str, *,
           contexts: Optional[list[str]] = None, now: Optional[float] = None) -> CheckObs:
    """Read required checks on SHA afresh and return a typed CheckObs for S49–S52."""
    if contexts is None:
        req, why = hub.required(slug, base, repo)
        if not req:
            return CheckObs("unread", sha, (), (), why or "required checks unreadable")
    else:
        req = [c for c in contexts if isinstance(c, str) and c]
        if not req:
            return CheckObs("unread", sha, (), (), "no required contexts")
    runs, sts = hub.check_runs(slug, sha), hub.statuses(slug, sha)
    if runs is None or sts is None:
        return CheckObs("unread", sha, tuple(req), (), "check runs or statuses did not read")
    now_t = hub.now() if now is None else float(now)
    items: list[CheckItem] = []
    for ctx in req:
        cr, st = _latest_check_run(runs, ctx), _latest_status(sts, ctx)
        got = _combine_items(_classify_check_run(hub, slug, ctx, cr) if cr is not None else None,
                             _classify_status(hub, slug, ctx, st) if st is not None else None)
        if got is None:
            got = (_classify_trigger(hub, slug, ctx, runs, now_t) if ctx == LINUX_CONTEXT
                   else CheckItem(ctx, "missing", "missing", why="required context %s has not reported" % ctx))
        items.append(got)
    states = {it.state for it in items}
    if "unreadable" in states:
        why = next(it.why for it in items if it.state == "unreadable")
        return CheckObs("unread", sha, tuple(req), tuple(items), why)
    if "pending" in states:
        why = "; ".join(it.why or it.context for it in items if it.state == "pending")
        return CheckObs("pending", sha, tuple(req), tuple(items), why)
    if "failed" in states and "cancelled" in states:
        why = "; ".join(it.why or it.context for it in items if it.state in ("failed", "cancelled"))
        return CheckObs("mixed", sha, tuple(req), tuple(items), why)
    if "failed" in states:
        why = "; ".join(it.why or it.context for it in items if it.state == "failed")
        return CheckObs("red", sha, tuple(req), tuple(items), why)
    if "cancelled" in states:
        why = "; ".join(it.why or it.context for it in items if it.state == "cancelled")
        return CheckObs("cancelled", sha, tuple(req), tuple(items), why)
    if "missing" in states:
        why = "; ".join(it.why or it.context for it in items if it.state == "missing")
        return CheckObs("missing", sha, tuple(req), tuple(items), why)
    return CheckObs("green", sha, tuple(req), tuple(items), "all required checks passed")


def _card_matches_park(cur: dict[str, Any], c: dict[str, Any]) -> bool:
    """True when receipt card C belongs to CUR's current park (at, code, lease_n, park_gen)."""
    park = cur.get("park")
    if not isinstance(park, dict):
        return False
    if park.get("at") != c.get("at") or park.get("code") != c.get("code"):
        return False
    if "lease_n" in c and cur.get("lease_n") != c.get("lease_n"):
        return False
    if "park_gen" in c and _whole(cur.get("park_gen")) != _whole(c.get("park_gen")):
        return False
    return True


def _person_code(q: Any, code: str) -> bool:
    if not code:
        return False
    hm = q.hold_mod()
    row = hm.ROWS.get(code)
    return bool(isinstance(row, dict) and row.get("actor") == hm.OWNER)


def _send_person_card(q: Any, s: Any, key: str, entry: dict[str, Any], code: str, why: str) -> bool:
    """Emit one queue-parked person card, retrying cleanly if an earlier send failed. Its mark is redrive's for this park, so
    either of the two knows here what the other filed. With no logbook set the card is queue.jsonl's line, as redrive's."""
    qid, mark = "%s:%s" % (s.name, key), q.redrive_lib().card_mark(q, entry)
    seen = q.cards_seen()
    if seen.get(qid + "#queue-parked filed") == mark:
        return True
    if seen.get(qid + "#queue-parked") == "queue-parked " + mark:
        q.uncard(qid, "queue-parked")
    text = q.hold_mod().park_why(why, code or "parked", limit=300)
    msg = ("parked on %s (%s): %s" % (q.host_name(), code, text) if code and text != code
           else "parked on %s: %s" % (q.host_name(), text))
    res = q.card("queue-parked", qid, entry, msg, mark=mark, say=False)
    if res is False:
        q.uncard(qid, "queue-parked")
        return False
    q.card_note(qid, "filed", mark)
    return True

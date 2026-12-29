#!/usr/bin/env python3
"""tugland.py — the fence every write of the acting tug goes through (S44 of docs/queue-root-cause-2026-12-15.md).

Python 3.9 stdlib. The rules: docs/queue-root-cause-2026-12-15/s6-redo.md. No verb calls it yet and no host says it can
(S57 does both), so nothing here moves a landing today.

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
of the entry's BOUND fields. The parts are later steps'. The entry holds `tug_receipt` {key, rev} alone, which a put or an
answer over the same job and step keeps, so a receipt an older writer dropped reads as lost, never new."""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Callable, NamedTuple, Optional

OPS = 20   # the newest writes a receipt names; an older one tried again meets its own moved ground (tug_at), never a second effect
OWN = ("rev", "at", "ops")
# what an entry must still hold as it was read. `tug` is the mover's short claim (S45)
BOUND = ("id", "job_id", "step", "state", "lease_n", "head", "pr", "tug")
# all a cleanup may touch: entry fields it takes off (S47 names its place here), and the keys its op may hold, since the
# reducers read more off a `set` than its fields
GIVES = ("tug",)
GIVES_OP = ("op", "key", "fields", "cond", "actor", "op_id", "at", "tug_for", "tug_at", "tug_parts", "tug_base")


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
    COUNT(document, entries) the scope's completed canary landings, None while nobody counts them (S47). Either unknown
    is dry."""

    def __init__(self, q: Any, project: str, gen: str, protocol: Optional[int] = None,
                 count: Optional[Callable[[dict[str, Any], dict[str, Any]], Optional[int]]] = None) -> None:
        self.q, self.project, self.gen, self.protocol, self.count = q, project, gen, protocol, count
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
              cleanup: bool = False) -> Wrote:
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
            no = no or here(entries, doc) or (None if cleanup else self._behind() or here(entries, doc) or self._dry(doc, entries))
            if no:
                raise self.tp.Held(no)
            return lambda after, said: tried.append(self._record(doc, name, row, after, op, said, parts or {}))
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

    def _dry(self, doc: dict[str, Any], entries: dict[str, Any]) -> Optional[str]:
        """Why this pass may move nothing now: its lease, then the scope's switches beside their receipts."""
        why = self.tp.pass_why(doc, self.word, self.q.host_name(), self.gen, self.q.now())
        if why:
            return why
        done = self.count(doc, entries) if self.count else None
        if done is None:
            return "the scope's canary landings are not counted"
        view = self.q.queue_blame().tug_view(self.common, self.project, done)
        if view["mode"] == "off":
            return "the tug is off here: %s" % view["why"]
        return self.tp.dry_why(view, doc) or self.tp.unarmed_why(doc, self.word)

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
                said: str, parts: dict[str, Any]) -> Optional[Seen]:
        """OP's receipt laid on the revision do() is about to write, its version on the entry where that is still the
        same job and step (a merge may hand the key on: None then)."""
        t, cur = self.q.now(), after.get(op["key"]) or {}
        done = {"id": op["op_id"], "op": op["op"], "at": t, "by": op["actor"], "said": str(said)[:80], "left": _left(cur)}
        new = dict(row, **parts)
        new.update(rev=row.get("rev", 0) + 1, at=t, ops=(row.get("ops", []) + [done])[-OPS:])
        table = doc.get("landings", {})
        rows = dict(table.get(self.word, {}), **{name: new})
        self.s.tug = self.q.tug_blob(self.s, dict(doc, landings=dict(table, **{self.word: rows})))
        if name != _name(cur):
            return None
        cur["tug_receipt"] = {"key": name, "rev": new["rev"]}
        return Seen(op["key"], *json.loads(json.dumps([cur, new])))

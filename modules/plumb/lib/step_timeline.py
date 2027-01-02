"""step_timeline — each step's runs and stops, once each (queue-root-cause S22, R16, G2, G6): what every measure reads.

`build(read, cutoff)` takes step_capture's `load` and leaves out what is stamped at CUTOFF or later. A step is the entries
of one repo and branch, with those an unfinished one of them was replaced by (`next_id`), whatever store holds them. Its
rows join by entry id, by branch and by job, a run's to its claim by the lease too; never by topic or by nearness in time.

  a try    one receipt id. Only `confirmed` makes it a run; `failed` is one that never ran (G6). Neither is unknown, and so
           is a ledger start whose receipts do not say it ran, noted in `unread`
  a stop   the ledger line that takes an entry into parked, or into relayed (parked for an answer). The queue's `finished`
           and card events say the same stop again, so none is read here; of the lines that mark a parked entry again, a
           landing's result and a declined launch alone say its gate or its tip better, and a landing's late word that it
           had not stopped takes the stop back. The run's own receipt is the stop where no line parks it: a run no queue
           took, and a landing put again before its result was in the log. An old landing's word told after a newer run
           no queue took is no stop. A park
           after a wake that ran nothing is the old stop still, not a new one. A move out of a park no line shows (it is
           older than the log) has no stop, and is noted in `unseen`
  its end  `wake` (a put, a resume or a word that takes it out of parked) or `restart` (a run began with no wake), once
           nothing shows that it came to nothing: parked again, or tried in vain and then put again or cancelled. A claim
           handed back for want of room was a try in vain too. A put held behind a live job is a wake when it takes over.
           Else `cancelled`, or the road its work was proved by (`landed`, `superseded`), or None: it stands. A stop
           whose work landed ends when it merged, where a line says when; else when the queue saw it, which is by when

What a settle does to other entries (`poison-park`, `budget-park`, `evidence-unpark`) is the queue's own move: its mover reads `sweep`.
Who moved a stop at an ask, or any stop by an answer (`resume`), is who answered, as step_outcomes counts it: a machine that
carried an answer whose line does not say whose is `unknown`.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass, field
from typing import Any, NamedTuple, Optional

from step_capture import Read, stamp
from step_outcomes import ASKS, answerer
from step_report import Row

HOUR = 3600
ASIDE = ("poison-park", "budget-park", "evidence-unpark")   # words of a settle about another entry than its own
STILL = ("parked", "relayed")
LIVE = ("claimed", "waiting", "running")
LOST = ("claim-lost", "lease-lost")   # how a run ends that another host carries on
DECLINED = ("ask", "launch-declined", "no-handover")   # why a build parked to land was not launched, said seconds later
STOPPED = ("stopped", "asked", "held", "failed", "cap", "no-result", "red")   # how a run ends at a gate, its `gate` says which; no `pending`, a wait for CI
EVENTS = ("attempt", "confirmed", "failed", "ended")   # attempts.py's, in the order one try writes them


class Op(NamedTuple):
    """One operation on the queue, however many lines it wrote."""
    id: str
    at: int
    actor: str
    rows: list[Row]


class End(NamedTuple):
    at: int
    how: str
    actor: str
    tip: Optional[str]
    op: str   # the operation's id, or the try's for a restart
    exact: bool = True   # else it was over by `at`, and nobody knows when


@dataclass
class Try:
    id: str
    kind: str = ""
    actor: str = "unknown"
    store: str = ""
    job: str = ""
    lease: Optional[int] = None
    at: Optional[int] = None   # its first line
    confirmed: Optional[int] = None
    failed: Optional[int] = None
    ended: Optional[int] = None
    whole: bool = False   # a launcher's own work may be all of it, so `ended` alone says enough
    outcome: str = ""
    gate: str = ""
    tip: Optional[str] = None
    end_tip: Optional[str] = None


@dataclass
class Stop:
    at: int
    tip: Optional[str]
    gate: str   # the landing's gate, else the park's code; "" for none said
    kind: str   # the entry's, build or finish; a run's no queue took may be yard or remedy
    actor: str   # who wrote the ledger line that parks or ends it; of a run no queue took, who started that
    job: str
    entry: str = ""   # the ledger entry that parked, none for a run no queue took
    end: Optional[End] = None

    def wait(self, cutoff: int) -> int:
        return (self.end.at if self.end else cutoff) - self.at

    def unchanged(self) -> Optional[bool]:
        """Whether it was moved on from the commit it stopped at; None where a tip is not known, or nothing moved it."""
        if self.end is None or self.end.how not in ("wake", "restart") or not (self.tip and self.end.tip):
            return None
        return self.tip == self.end.tip

    @property
    def untimed(self) -> bool:
        """Whether nobody knows that it waited over one hour, or not: it was told over by then, and no line says since when."""
        return self.end is not None and not self.end.exact and self.end.at - self.at > HOUR

    def qualifies(self, cutoff: int) -> bool:
        """The verdict's numerator: over one hour, or a person's to move."""
        return self.wait(cutoff) > HOUR and not self.untimed or bool(self.end and self.end.how in ("wake", "restart") and self.end.actor == "person")


@dataclass
class Step:
    scope: Optional[str]
    names: set[tuple[Optional[str], str]] = field(default_factory=set)   # (repo, branch), none where no line says them
    rows: list[Row] = field(default_factory=list)   # its moves lines, oldest first
    tries: list[Try] = field(default_factory=list)
    stops: list[Stop] = field(default_factory=list)
    unread: list[int] = field(default_factory=list)   # when a ledger start was (the run's end, where that line is lost), of which no receipt says it ran or failed
    unread_of: list[str] = field(default_factory=list)   # the entry each of them was of
    unseen: list[int] = field(default_factory=list)   # when it left a park whose start no line holds

    @property
    def runs(self) -> list[Try]:
        """The confirmed ones, in the order they started."""
        return sorted((t for t in self.tries if t.confirmed is not None), key=lambda t: t.confirmed or 0)


def _aside(row: Row) -> bool:
    """A claim handed back over its budget writes `budget-park` too, about its own entry: only a settle's is aside."""
    word = row.line.get("word")
    return word in ASIDE and (word != "budget-park" or row.line.get("op") == "settle")


def mover(row: Row) -> str:
    return "sweep" if _aside(row) else str(row.line.get("actor") or "unknown")


def _op(row: Row) -> str:
    return str(row.line.get("op_id") or row.line.get("uid"))


def operations(rows: Iterable[Row]) -> list[Op]:
    """ROWS' operations, one an `op_id` (a line from before S13 has none: its own), less what they did aside."""
    out: dict[str, Op] = {}
    for row in rows:
        if not _aside(row):
            out.setdefault(_op(row), Op(_op(row), stamp(row.line) or 0, mover(row), [])).rows.append(row)
    return list(out.values())


class _Groups:
    """Which names are one step's: union-find."""

    def __init__(self) -> None:
        self.up: dict[Hashable, Hashable] = {}

    def top(self, x: Hashable) -> Hashable:
        while self.up.setdefault(x, x) != x:
            self.up[x] = x = self.up[self.up[x]]
        return x

    def join(self, *names: Hashable) -> None:
        for x in names:
            self.up[self.top(x)] = self.top(names[0])


def _entry(row: Row) -> Hashable:
    """The entry ROW is about: for a held put, which is none yet, the live one it waits behind."""
    return ("entry", row.scope, (row.line.get("live_id") if row.line.get("move") == "held" else None) or row.line["id"])


def _job(row: Row) -> Optional[Hashable]:
    job = row.line.get("ended_job") or row.line.get("job_id")
    return ("job", row.scope, row.store, job) if job and row.store != "direct" else None


def _lease(row: Row, job: Optional[Hashable]) -> Optional[Hashable]:
    """The claim of JOB that ROW is of: its line's `n` on a claim, `lease` after it, `lease_n` on a receipt."""
    n = row.line.get("n") if row.line.get("move") == "claim" else row.line.get("lease", row.line.get("lease_n"))
    return (job, n) if job and n is not None else None


def _tries(rows: Iterable[Row]) -> list[tuple[Try, list[Row]]]:
    lines: dict[Hashable, list[Row]] = defaultdict(list)
    for row in rows:
        if row.line.get("attempt") and row.line.get("event") in EVENTS:
            lines[(row.scope, row.store, row.line["attempt"])].append(row)
    out = []
    for own in lines.values():
        own.sort(key=lambda r: EVENTS.index(r.line["event"]))   # the last line's word stands: a claim's calls a yard a finish
        t = Try(str(own[0].line["attempt"]), store=own[0].store, at=min(stamp(r.line) or 0 for r in own))
        for x in (r.line for r in own):
            if x["event"] != "attempt":
                setattr(t, x["event"], stamp(x))
            for name in ("actor", "tip", "kind", "outcome", "gate", "end_tip"):
                setattr(t, name, x.get(name) or getattr(t, name))
            t.whole = t.whole or t.kind in ("vendor", "remedy")
            t.kind = "build" if t.kind == "vendor" else t.kind   # a vendor's receipts say who ran it
            t.job, t.lease = str(x.get("job_id") or t.job), x.get("lease_n", t.lease)
        out.append((t, own))
    return out


class _Walk:
    """One step's lines and tries in time order, and the stop that stands."""

    def __init__(self, step: Step, by_lease: dict[Optional[Hashable], list[Try]]) -> None:
        self.step, self.by_lease = step, by_lease
        self.stop: Optional[Stop] = None
        self.vain = False   # a try since its wake never ran
        self.early: Optional[Stop] = None   # raised by a landing's receipt, before a line parks it
        self.direct: Optional[Try] = None   # the last run no queue took
        self.past: set[str] = set()   # entries that stood parked or ended when it began, and have not moved since
        self.idle: dict[str, int] = {}   # those that stand so now, and since when
        self.begun: set[str] = set()   # tries whose `confirmed` is told
        self.stores: dict[str, str] = {}   # by entry, as are the next seven
        self.kinds: dict[str, str] = {}
        self.codes: dict[str, str] = {}   # its last park's
        self.jobs: dict[str, Optional[Hashable]] = {}
        self.tried: dict[str, list[Try]] = {}   # its last claim's
        self.started: set[str] = set()   # whose run has its start line
        self.held: dict[str, Row] = {}   # the put that waits behind a live job; an answer, which names no entry yet, by the live one
        self.still: dict[str, int] = {}   # when the park it stands in was seen
        self.took: set[str] = set()   # which took another's key, and has no line of its own since: the next word's `was` is the other's

    def close(self, end: Optional[End]) -> None:
        if self.stop:
            self.stop.end = end or self.stop.end
        self.stop, self.vain = None, False

    def by(self, actor: str, line: dict[str, Any]) -> str:
        """Who moved on the stop that stands, where ACTOR did, by LINE."""
        return answerer(line, actor) if self.stop and self.stop.gate in ASKS or line.get("op") == "resume" else actor

    def ran(self, at: int, t: Optional[Try]) -> None:
        """A run began: the wake that stands took effect, or the run itself ends the stop: T, or one no receipt tells of."""
        if self.stop:
            stands = self.stop.end and not (self.vain and t and t.store == "direct")   # that one is no try of the wake's
            self.close(None if stands else End(at, "restart", self.by(t.actor, {}), t.tip, t.id) if t else End(at, "restart", "unknown", None, ""))

    def wake(self, row: Row, at: int) -> None:
        if self.stop and (self.stop.end is None or self.vain):
            self.stop.end = End(at, "wake", self.by(mover(row), row.line), row.line.get("tip"), _op(row))
            self.vain = False

    def halt(self, stop: Stop, gate: str) -> None:
        """STOP, unless one stands: then GATE, where the line names the run's own, says that one better if it is the same entry's, or a direct run's."""
        if self.stop is None:
            self.stop = stop
            self.step.stops.append(stop)
        elif self.stop.end is None and stop.entry in ("", self.stop.entry):
            self.say(gate or self.stop.gate or stop.gate, stop.tip)
        self.stop.end, self.vain = None, False   # a wake that came to nothing: the stop it was for stands

    def say(self, gate: str, tip: Optional[str]) -> None:
        """The stop that stands is told again, with a better reason or the tip it lacked."""
        if self.stop and self.stop.end is None:
            self.stop.gate, self.stop.tip = gate or self.stop.gate, tip or self.stop.tip

    def told(self, entry: str) -> bool:
        """Whether the stop that stands is ENTRY's own, known from its receipt alone so far."""
        return self.stop is not None and self.stop is self.early and self.stop.entry == entry and self.stop.end is None

    def over(self, at: int, how: str, row: Row) -> None:
        if self.stop:
            stands = self.stop.end is not None and not self.vain
            merged = next((t for t in map(stamp, (row.line.get("landed"), row.line.get("proved"))) if t is not None), None)
            self.close(None if stands else End(at if merged is None else max(merged, self.stop.at), how, mover(row), row.line.get("tip"), _op(row),
                                               merged is not None or how not in ("landed", "done")))   # `done`: a host from before S13 named no road

    def line(self, row: Row) -> None:
        x, at, entry = row.line, stamp(row.line) or 0, str(row.line["id"])
        move, state, was = x.get("move"), x.get("state"), x.get("was")
        if move == "held":
            self.held[entry], self.kinds[entry] = row, str(x.get("kind") or "")   # it puts nothing yet
            return
        moved = self.stores.get(entry, row.store) != row.store   # the same entry carried to another store
        self.stores[entry] = row.store
        built = (move == "word" or x.get("corrects_sweep")) and state == "queued" and x.get("outcome") == "built" and entry not in self.took
        self.kinds[entry] = "finish" if built or x.get("op") == "land" else str(x.get("kind") or self.kinds.get(entry, ""))
        tries = self.by_lease.get(_lease(row, _job(row) or self.jobs.get(entry)), [])
        self.jobs[entry] = ("job", row.scope, row.store, x["job_id"]) if x.get("job_id") else self.jobs.get(entry)
        if x.get("park_code"):
            self.codes[entry] = str(x["park_code"])
        if move in ("claim", "start"):
            self.tried[entry] = tries
        if move == "claim":
            self.started.discard(entry)
        if (state if move == "depart" else was) in LIVE:
            if x.get("lease") is None:   # one it names is of another claim than the last one seen where that claim's line is lost
                tries = tries or self.tried.get(entry, [])
            for t in tries:
                if t.confirmed is not None and t.confirmed <= at:
                    self.confirm(t)   # of this very second: it ran before it was over
        since = None
        if (state if move == "depart" else was if entry not in self.took and state not in STILL else None) in STILL:
            if entry not in self.still:
                self.step.unseen.append(at)
            since = self.still.pop(entry, None)
        old = entry in self.past
        if move in ("claim", "put"):
            self.took.discard(entry)
        if move != "depart" and state in (*STILL, "ended"):
            self.idle.setdefault(entry, at)
        else:
            self.idle.pop(entry, None)
        if entry not in self.idle or move == "put":
            self.past.discard(entry)
        if move == "claim":
            self.held.pop(entry, None)
        if move == "word" and was in LIVE and entry not in self.took:
            self.left(row, at, entry, tries)
        if move == "start":
            self.start(at, entry, tries)
        elif move == "put" and state not in STILL and not (moved and not x.get("tip")):
            self.wake(row, at)
            if self.stop:
                self.stop.entry = entry
        elif move == "depart":
            self.depart(row, at, tries)
        elif state in STILL and was not in STILL and (move == "word" or x.get("word") == "finish-result"):
            self.still[entry] = at if move == "word" else self.still.get(entry, at)   # a set tells the old park again
            run = self.direct
            if not (old and run and (self.stop or run.outcome not in LOST or (run.ended or at + 1) > at)):
                self.park(row, at, entry, tries)   # else an old run's end, told over a newer run or its stop
        elif state in STILL and move == "set":
            if self.stop and self.stop.entry == entry and x.get("park_code") in DECLINED:   # else a later fact, no reason of the stop's
                self.say(str(x["park_code"]), x.get("tip"))
        elif move == "set" and x.get("op") == "resume" and state in LIVE:
            self.held[entry] = row   # an answer, which waits as a put does
        elif move == "word" and x.get("op") == "finish-result" and (was in STILL or was == "ended" and self.told(entry)):
            if self.stop and self.stop.entry == entry:   # the landing's own late word: it had not stopped
                if was == "ended" or self.stop.at == since:
                    self.step.stops.remove(self.stop)
                    self.close(None)
                else:
                    self.ran(at, None)   # an older stop, which it ended
        elif move == "word" and state == "done":
            # a tip that moved, or an expired landing, supersedes that entry alone; a pull request closed ends the branch's work
            alone = x.get("road") == "superseded" and (was == "ended" or self.codes.get(entry) == "tip-held")
            if not alone or self.stop and self.stop.entry == entry:
                self.over(at, str(x.get("road") or ("cancelled" if x.get("op") == "cancel" else "done")), row)
        elif move == "word" and was in STILL and state not in STILL:
            self.wake(row, at)
        if move == "word":
            self.took.discard(entry)   # the word of its taking over is told

    def left(self, row: Row, at: int, entry: str, tries: list[Try]) -> None:
        """ENTRY's claim or run is over: what its tries say of it, whatever state it goes to."""
        state = row.line.get("state")
        if row.line.get("was") == "running" and entry not in self.started:
            self.start(at, entry, tries)   # its start line is lost
        self.started.discard(entry)
        if any(t.ended and not t.confirmed for t in tries):
            self.ran(at, None)   # a launcher's own work was the whole of the try: no start, and no failure
        elif state in ("queued", "ended", "done") and (
                tries and all(t.failed for t in tries) or row.line.get("was") != "running"):
            self.vain = True
        if state == "ended" and tries:   # it stopped now, though its result is not in the log yet and may never be
            self.early = self.receipt(tries[-1], at, mover(row), entry)

    def start(self, at: int, entry: str, tries: list[Try]) -> None:
        """A ledger start: its try is the last of its lease set out by then, for a lease may be tried twice."""
        self.started.add(entry)
        t = max((t for t in tries if (t.at or 0) <= at), key=lambda t: t.at or 0, default=next(iter(tries), None))
        if t is None or not (t.confirmed or t.failed or t.ended and t.whole):
            self.step.unread.append(at)
            self.step.unread_of.append(entry)
            self.ran(at, None)

    def depart(self, row: Row, at: int, tries: list[Try]) -> None:
        x, road, after, entry = row.line, (row.line.get("proof") or {}).get("road"), str(row.line.get("next_id")), str(row.line["id"])
        held, own = self.held.get(after) or self.held.get(entry), self.stop is not None and self.stop.entry == entry
        if x.get("action") == "replaced":
            self.took.add(after)
            if self.stop and own:
                self.stop.entry = after
        if x.get("state") == "done" and road:
            if own:
                self.over(at, str(road), row)   # it says so where the word that proved or cancelled it is lost
        elif x.get("action") == "replaced" and x.get("op") == "prove":
            self.over(at, "landed", row)   # only a landed step hands its key on so
        elif x.get("action") == "replaced" and x.get("state") in LIVE:
            if x["state"] == "running" and entry not in self.started:
                self.start(at, entry, tries)   # its start line is lost
            self.vain = True   # what it takes over from has not run since the stop, or none would stand
            if held:
                self.wake(held, at)
        elif x.get("action") == "removed" and own and x.get("state") in STILL and road != "transferred":
            self.over(at, "cancelled", row)

    def park(self, row: Row, at: int, entry: str, tries: list[Try]) -> None:
        x = row.line
        if self.stop and self.told(entry):
            self.stop.at, self.stop.actor = at, mover(row)   # as every queued stop has them, from the line that first parks it
            self.early = None
        result = x.get("park_code") if x.get("word") == "finish-result" and x.get("park_code") != "finish-pending" else None
        self.halt(Stop(at, x.get("tip") or next((t.end_tip for t in reversed(tries) if t.end_tip), None),
                       str(x.get("gate") or x.get("park_code") or x.get("code") or ""),
                       str(x.get("entry_kind") or self.kinds[entry] or (tries[-1].kind if tries else "")), mover(row),
                       str((_job(row) or self.jobs[entry] or ("",))[-1]), entry), str(x.get("gate") or result or ""))

    def confirm(self, t: Try) -> None:
        if t.id not in self.begun:
            self.begun.add(t.id)
            self.ran(t.confirmed or 0, t)
            if t.store == "direct":
                self.direct, self.past = t, set(self.idle)

    def event(self, t: Try, name: str) -> None:
        if name == "confirmed":
            self.confirm(t)
        elif t.store == "direct":
            if t.confirmed is None:
                self.ran(t.ended or 0, t)   # a launcher's own work was the whole of it, or that line is lost
                self.direct, self.past = t, {e for e, since in self.idle.items() if since <= (t.at or 0)}   # not one that ended while it ran
            self.receipt(t, t.ended or 0, t.actor)

    def receipt(self, t: Try, at: int, actor: str, entry: str = "") -> Optional[Stop]:
        """The stop T's own receipt makes, if it is a new one."""
        gate = t.gate or ("ask" if t.outcome == "relayed" else "")   # which has no gate of its own
        if not (t.ended and gate and t.outcome in (*STOPPED, "relayed")):
            return None
        stop = Stop(at, t.end_tip, gate, self.kinds.get(entry) or t.kind, actor, t.job, entry)
        self.halt(stop, gate)
        return stop if self.stop is stop else None


def build(read: Read, cutoff: int) -> list[Step]:
    """Every step of READ as it stood at CUTOFF, in no order a caller may lean on."""
    rows = {k: [r for r in got if (stamp(r.line) or 0) < cutoff] for k, got in read.rows.items()}
    moves, tries, groups = [r for r in rows["moves"] if r.line.get("id")], _tries(rows["attempts"]), _Groups()
    repos: dict[Hashable, str] = {}   # an entry's repo, as the first line that says one has it: its put, which names it
    for r in moves:
        if r.repo:
            repos.setdefault(_entry(r), r.repo)
    names: list[tuple[Hashable, tuple[Optional[str], str]]] = []

    def branch(node: Hashable, scope: Optional[str], repo: Optional[str], x: dict[str, Any]) -> None:
        if x.get("branch"):
            names.append((node, (repo, x["branch"])))
            if repo:
                groups.join(node, ("branch", scope, repo, x["branch"]))

    for r in moves:
        x, node = r.line, _entry(r)
        groups.join(node)
        branch(node, r.scope, repos.get(node), x)
        job = _job(r)
        if job:
            groups.join(node, job)
        if x.get("move") == "depart" and x.get("next_id") and x.get("state") != "done":
            groups.join(node, ("entry", r.scope, x["next_id"]))
    by_lease: dict[Optional[Hashable], list[Try]] = defaultdict(list)
    for i, (t, lines) in enumerate(tries):
        for r in lines:
            branch(("try", i), r.scope, r.repo, r.line)
        job = _job(lines[0])
        if job:
            groups.join(("try", i), job)
            if t.lease is not None:
                by_lease[_lease(lines[0], job)].append(t)
    steps: dict[Hashable, Step] = {}

    def step(node: Hashable, scope: Optional[str]) -> Step:
        return steps.setdefault(groups.top(node), Step(scope))

    for r in moves:
        step(_entry(r), r.scope).rows.append(r)
    for i, (t, lines) in enumerate(tries):
        step(("try", i), lines[0].scope).tries.append(t)
    for node, name in names:
        steps[groups.top(node)].names.add(name)
    for s in steps.values():
        walk = _Walk(s, by_lease)
        told: list[tuple[int, Any]] = [(stamp(r.line) or 0, r) for r in s.rows]
        told += [(at, (t, name)) for t in s.tries for name in ("confirmed", "ended") for at in (getattr(t, name),) if at is not None]
        for _, what in sorted(told, key=lambda x: x[0]):   # of one second, the ledger's lines first
            if isinstance(what, Row):
                walk.line(what)
            else:
                walk.event(*what)
    return list(steps.values())

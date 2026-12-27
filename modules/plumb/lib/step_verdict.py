"""step_verdict — who moved each stop and when, and the fortnight's verdict (queue-root-cause S23, R16, G2).

`report(read, steps, since, until, cutoff, coverage, named, cohort)` takes step_timeline's steps as they stood at `cutoff`, the earlier
of UNTIL and when the logs were read, and answers counts alone; a code or an actor this file does not list reads `other` or `unknown`.

  cohort    G1 over the doc steps first put in the window, as step_outcomes.cohort gives it in COHORT
  stops     those that began in the window: by gate; `moved`, by whom (an ask, by who answered it) and how long after; `cancelled`, `put_again` those the
            step had a put within a minute of; `ended`, proved landed or superseded with no move; `open`. `tips` is over the
            moved ones: `cleared_no_change` were moved on from the very commit they stopped at, `unknown` lack a tip
  person    a person's operations on steps but each step's first put, by 7 days from `since` (the last may be short) and by word.
            `unknown` are the like, by the same weeks, of lines that do not say who: a week that has any is no count of a person's
  doubles   an operation on a job that another actor put, resumed, unparked, landed or cancelled the same way up to 60 seconds
            before, the step after it queued behind the live job apart; `unknown` where a line does not say who. A floor: a second put the queue refused is in no moves line
  starts    confirmed runs, by who started them; a yard and the /finish it goes back to are two. `lander_at_most`: the tick's
            landings, which a receipt tells apart from a chain's or a ship's by nothing
  boundary  from a run's end to the step's next confirmed run, by who started that one: a person, or a `machine` (a session, the
            tick, the sweep). The tries of one claim are one run, and so is a yard no queue took with the /finish it goes back to.
            It takes both logs. Ends with no such time are counted by why: `merged` and `closed` (its work landed before another run,
            on main or not, or was called off and never run again), `launched` (it said it landed the work, and nothing proves or
            denies it), `unfollowed` (48 h or more), `open` (less), `overlap` (another run was on), `unread` (a try since then,
            or still on, that may have run, or its own landing, at a time nobody knows, that the queue saw only after the next run began)
  goals     every key of the design's table; one not measured is null, and `pending` says why
  verdict   `pass` where more than half of the judged stops qualify: moved by a person, or over an hour until something ended
            them or the cutoff. Judged: moved, or over an hour; the rest are `left_out`. `unread`, with `why`: `coverage` (the
            window is not all there), `unplaced` (over UNPLACED of the captured moves or receipts have no owner their host could
            name, so stops may be missing; of an open scope asked by name, NAMED, whose any of them may be, over its own lines), `few` (under 20 judged), `actors` (the short stops that nobody is known to have moved
            would decide it), `untimed` (those whose work landed nobody knows when, told over an hour after they began, would: they
            are left out, and neither a pass nor a fail may rest on that). `unended` are tries with no end said, a run still on or a log that was lost, `unended_before` those from
            before the window; the coverage cannot tell them, nor miss a host that ran only what no queue took
"""
from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Container, Hashable, Iterable
from math import inf
from typing import Any, NamedTuple, Optional

from step_capture import DAY, LOGS, Read, stamp
from step_outcomes import FEW, FOLLOW, UNPLACED, cohort as g1_cohort, landing, when
from step_timeline import HOUR, Op, Step, Stop, Try, operations

ACTORS = ("person", "session", "tick", "sweep")
MOVED = ("wake", "restart")
LANDED = ("launched", "landed")   # attempts.py's: a run's own word, no proof of a merge
NEAR, WEEK = 60, 7 * DAY
WAKES = ("put", "resume", "unpark", "land")   # one attempt at the same thing, whichever word it goes by
WORDS = (*WAKES, "cancel", "set", "requeue", "remove")
OWN = ("claim", "start", "settle")   # a run's own lines, whoever its entry is for
GOALS = {"G1_clean_48h_pct": "", "G1_inconclusive": "", "G2_boundary_median_h": "", "G2_boundary_p90_h": "",
         "G2_boundary_gt_1h_pct": "", "G3_median_runs_per_step": "S27", "G3_mean_runs_per_step": "S27", "G4_parks_no_wake": "S27",
         "G5_median_wall_overhead_pct": "S27", "G5_within_500_pct": "S27", "G6_refused_per_started": "S27"}
GATES = frozenset("""G0 G1 G1r G2 G3 G4 G5 G6 G7 G8 G9 G10 G11 after apply-retry ask branch-gone budget build-died built built-declined
    cap cap-fix-round cap-review ci cut died diverged ended error failed finish-pending handed head-moved held hold-no-record host
    land land-ended landing-proof-missing landing-stopped landing-timeout launch-declined main-red max-depth merge merge-conflict
    merge-left never-started no-branch no-brief no-commit no-handover no-host no-landing nothing-to-land pending person policy
    pr-closed pr-dirty pr-held principal prompt-cap queue-refused refused refused-for-good relayed remedy-spent reservation-expired
    retired review-held review-stopped review-transient review-unread round-ref-unread sandbox scope-word screen start-merge-run stop
    stopped store-unread stuck-key tip-held transient unclaimed unheld unproved vendor-cap-ask vendor-for-now vendor-held
    vendor-preflight waiting wake-spent work-unreadable workflow-scope worktree""".split())


class Run(NamedTuple):
    start: int
    end: Optional[int]
    actor: str
    outcome: str
    entry: Any   # the queue's, None for a run no queue took


def who(actor: str) -> str:
    return actor if actor in ACTORS else "unknown"


def gate(stop: Stop) -> str:
    return stop.gate if stop.gate in GATES else "other" if stop.gate else "none"


def hours(seconds: float) -> float:
    return round(seconds / HOUR, 2)


def _tally(words: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(words).items()))


def _moved(stop: Stop) -> bool:
    return stop.end is not None and stop.end.how in MOVED


def _stops(steps: list[Step], since: int, cutoff: int) -> dict[str, Any]:
    pairs = [(s, x) for s in steps for x in s.stops if x.at >= since]
    moved = [x for _, x in pairs if _moved(x)]
    waits: dict[str, list[int]] = {}
    for x in moved:
        waits.setdefault(who(x.end.actor if x.end else ""), []).append(x.wait(cutoff))
    cut = [(s, x, x.end.at) for s, x in pairs if x.end and x.end.how == "cancelled"]
    still = [x.wait(cutoff) > HOUR for _, x in pairs if x.end is None]
    same = Counter(x.unchanged() for x in moved)
    return {"n": len(pairs), "gates": _tally(gate(x) for _, x in pairs),
            "moved": {k: {"n": len(v), "median_h": hours(statistics.median(v)), "over_1h": sum(w > HOUR for w in v)}
                      for k, v in sorted(waits.items())},
            "tips": {"changed": same[False], "cleared_no_change": same[True], "unknown": same[None]},
            "cancelled": {"n": len(cut), "over_1h": sum(x.wait(cutoff) > HOUR for _, x, _ in cut), "put_again": sum(
                any(r.line.get("move") == "put" and at <= (stamp(r.line) or 0) <= at + NEAR for r in s.rows) for s, _, at in cut)},
            "ended": sum(x.end is not None and not _moved(x) for _, x in pairs) - len(cut),
            "open": {"n": len(still), "over_1h": sum(still)}}


def _word(op: Op) -> str:
    """OP's word; the queue's own wake of a park (`redrive`) is an unpark, its reservations, cards and sends are not, nor is
    its end of one (`expire`, which leaves it done)."""
    word = str(op.rows[0].line.get("op"))
    return "unpark" if word == "redrive" and any(r.line.get("move") == "word" and r.line.get("state") == "queued" for r in op.rows) else word


def _half(op: Op) -> bool:
    """Whether OP is the departure of a put alone: with no `op_id` the put beside it reads as another operation."""
    return op.rows[0].line.get("op") in WAKES and all(r.line.get("move") == "depart" for r in op.rows)


def _person(steps: list[Step], since: int, cutoff: int) -> dict[str, Any]:
    found: dict[str, tuple[str, int, str]] = {}   # one operation may be about two steps
    first: set[str] = set()
    for s in steps:
        ops = operations(s.rows)
        if ops and s.rows[0].line.get("move") == "put":   # else the log does not go back to it
            first.add(ops[0].id)
        for o in ops:
            word, at = str(o.rows[0].line.get("op")), min(when(r.line) for r in o.rows)   # made then, though an outbox told it later
            if o.at >= since and word not in OWN and not _half(o):   # by when it was told, as `build` cuts the other end
                found[o.id] = (who(o.actor), max(at - since, 0) // WEEK, word if word in WORDS else "other")
    own = [x for i, x in found.items() if i not in first]
    weeks = Counter((actor, week) for actor, week, word in own if actor == "person" or word != "other")   # the rest is the queue's own work
    every = range(-(-(cutoff - since) // WEEK))
    return {"n": sum(actor == "person" for actor, _, _ in own), "weeks": [weeks["person", i] for i in every],
            "unknown": [weeks["unknown", i] for i in every], "words": _tally(word for actor, _, word in own if actor == "person")}


def _doubles(steps: list[Step], since: int) -> dict[str, int]:
    out = {"candidates": 0, "unknown": 0}
    for s in steps:
        near: list[tuple[int, str, str, set[Any], int]] = []
        for at, o in sorted(((min(when(r.line) for r in o.rows), o) for o in operations(s.rows)), key=lambda x: x[0]):   # made then, though an outbox told it later
            op = _word(o)
            if op not in (*WAKES, "cancel") or _half(o) or o.rows[0].line.get("held") == "next":   # the next step's put, no move of this one
                continue
            about = {(kind, r.line[k]) for r in o.rows for kind, ks in (("job", ("job_id", "ended_job", "live_job")), ("entry", ("id", "live_id")))
                     for k in ks if r.line.get(k)}   # an answer to a live job names its entry alone
            act = "wake" if op in WAKES else op
            pairs = [(w, told) for t, a, w, them, told in near if at - t <= NEAR and a == act and them & about and (w != who(o.actor) or w == "unknown")]
            others = {w for w, _ in pairs}
            if others and max(o.at, min(told for _, told in pairs)) >= since:   # known once both are told
                out["candidates" if who(o.actor) != "unknown" and others - {"unknown"} else "unknown"] += 1
            near.append((at, act, who(o.actor), about, o.at))
    return out


def _runs(step: Step) -> list[Run]:
    """STEP's confirmed runs in order, the tries of one claim as one: a yard that goes back to /finish waits for nobody."""
    claims: dict[Hashable, list[Try]] = {}
    entries: dict[Hashable, Any] = {}   # whose claim each was
    for r in step.rows:
        job, lease = r.line.get("ended_job") or r.line.get("job_id"), r.line.get("n" if r.line.get("move") == "claim" else "lease")
        if job and lease is not None:
            entries.setdefault((r.store, job, lease), r.line.get("id"))
    back: Optional[tuple[Hashable, str]] = None   # a yard no queue took, which handed back: its /finish is the very next try, if it had one
    for t in sorted(step.tries, key=lambda t: t.at or 0):
        key: Hashable = (t.store, t.job, t.lease) if t.store != "direct" and t.lease is not None else t.id
        if back and t.kind == "finish" and t.store == "direct" and t.actor == back[1]:
            key = back[0]
        back = (key, t.actor) if t.store == "direct" and t.outcome == "handed-back" else None
        if t.confirmed is not None:
            claims.setdefault(key, []).append(t)
    whole = ((key, sorted(ts, key=lambda t: t.confirmed or 0)) for key, ts in claims.items())
    return sorted((Run(ts[0].confirmed or 0, ts[-1].ended, who(ts[0].actor), ts[-1].outcome, entries.get(key)) for key, ts in whole),
                  key=lambda r: r.start)


def _final(line: dict[str, Any]) -> bool:
    """Whether LINE, which ends its entry, says how: a host from before S13 proved a landing and named no road."""
    return bool(line.get("road")) or line.get("op") == "cancel"


def _landings(step: Step) -> dict[Any, tuple[int, str, bool]]:
    """When the work of each entry of STEP landed, whether on main, and whether that time is known: GitHub's, else when the
    queue first said it was done, which is by when. An entry's departure, days later, says it again, and alone where the word before it named no road."""
    out: dict[Any, tuple[int, str, bool]] = {}
    over: dict[Any, int] = {}   # done, by a word that does not say how
    final: set[Any] = set()
    for x in (r.line for r in step.rows):
        i = x.get("id")
        got = landing(x) if i not in final else None
        if got:
            out[i] = (got.at if got.exact else over.get(i, stamp(x) or 0), "merged" if got.word == "merged" else "closed", got.exact)
            final.add(i)
        elif x.get("move") == "word" and x.get("state") == "done":
            if _final(x):
                final.add(i)
            else:
                over.setdefault(i, stamp(x) or 0)
    return out


def _stood(step: Step) -> dict[Any, list[tuple[int, float]]]:
    """When each entry of STEP stood in `landing`, from and to; one that came back does no more, one proved, or merged at another head, does."""
    out: dict[Any, list[tuple[int, float]]] = {}
    for x in (r.line for r in step.rows if r.line.get("move") not in ("depart", "held") and r.line.get("state")):
        spans, at = out.setdefault(x.get("id"), []), stamp(x) or 0
        if x["state"] == "landing" and not (spans and spans[-1][1] == inf):
            spans.append((at, inf))
        elif x["state"] not in ("landing", "done") and x.get("op") != "prove" and spans and spans[-1][1] == inf:
            spans[-1] = (spans[-1][0], at)
    return out


def _left(step: Step, run: Run, landed: Container[Any], stands: dict[Any, list[tuple[int, float]]], cutoff: int) -> str:
    """What became of a step that RUN left, that no other run took up; the entries LANDED did before or beside it."""
    stood: dict[Any, Any] = {}
    codes: dict[Any, Any] = {}   # its last park's
    last: Optional[dict[str, Any]] = None   # the newest change since RUN began: a `set` may only repeat where its entry stands
    for x in (r.line for r in step.rows if r.line.get("move") not in ("depart", "held") and r.line.get("state")):
        i, state = x.get("id"), x["state"]
        codes[i] = x.get("park_code") or codes.get(i)
        if x.get("road") == "superseded" and (x.get("was") == "ended" or codes[i] == "tip-held"):
            continue   # an expired landing, or a tip that moved: that entry's end alone, not the step's
        changed = stood.get(i, state if x.get("move") == "set" else None) != state
        stood[i] = state
        beside = state == "done" and x.get("op") != "cancel" and i != run.entry and run.outcome not in LANDED and any(
            a < (run.end or 0) and (stamp(x) or 0) < (run.end or 0) for a, _ in stands.get(i, ()))   # its landing, that no word here names
        if changed and (stamp(x) or 0) >= run.start and i not in landed and not beside:
            last = x
    state = last["state"] if last else None
    if last and state == "done" and (_final(last) or run.outcome not in LANDED):
        return "closed"
    if run.outcome in LANDED and state not in ("parked", "relayed", "queued", "claimed", "waiting"):   # else it came back
        return "launched"
    return "unfollowed" if cutoff - (run.end or 0) >= FOLLOW else "open"


def _boundary(steps: list[Step], since: int, cutoff: int) -> dict[str, Any]:
    gaps: dict[str, list[int]] = {"machine": [], "person": [], "unknown": []}
    ends = dict.fromkeys(("launched", "merged", "closed", "unfollowed", "open", "overlap", "unread"), 0)
    for s in steps:
        runs, landings, stood = _runs(s), _landings(s), _stood(s)
        dim = [(t.at or 0, t.ended or next((o.start for o in runs if o.start > (t.at or 0)), cutoff))   # it may have run, up to then
               for t in s.tries if t.confirmed is None and t.failed is None and not (t.whole and t.ended)]
        for i, r in enumerate(runs):
            if r.end is None or r.end < since:
                continue
            after = next((o for o in runs[i + 1:] if o.start >= r.end), None)
            until = after.start if after else cutoff
            # A claim's own work may have landed before it ran; a landing that was on beside a run, another entry's or that of a
            # run no queue took, is no end of that run's work.
            placed = sorted((max(at, r.start) if e == r.entry else at, how) for e, (at, how, _) in landings.items()
                            if e == r.entry or r.outcome in LANDED or not (r.start <= at < r.end and (
                                any(a < r.end and at < b for a, b in stood.get(e, ()))
                                or landings[e][2] and any(o.entry is None and o.outcome in LANDED and o.end is not None and o.end <= at for o in runs[:i]))))
            # By when its work landed, where nobody knows when: one that came back, or ran again, had not landed yet.
            by = max((at for e, (at, _, exact) in landings.items() if not exact and (e == r.entry or r.entry is None)
                      and not any(r.end <= b <= until for _, b in stood.get(e, ())) and not any(o.entry == e and o.start >= r.end for o in runs)), default=0)
            told = next(((at, how) for at, how in placed if r.start <= at < until), None)   # what runs later is other work
            if any(o.start < r.end and ((o.end, j) > (r.end, i) if o.end is not None else j > i) for j, o in enumerate(runs) if j != i):
                ends["overlap"] += 1
            elif any(a < (told[0] if told else until) and (a >= r.end or b > r.end) for a, b in (*((t, t) for t in s.unread), *dim)):
                ends["unread"] += 1
            elif after and not told and r.outcome in LANDED and after.start <= by:   # the landing may have been before that run
                ends["unread"] += 1
            elif told:
                ends[told[1]] += 1
            elif after:
                gaps[after.actor if after.actor in ("person", "unknown") else "machine"].append(after.start - r.end)
            else:
                ends[_left(s, r, landings, stood, cutoff)] += 1
    return {**{k: {"n": len(v), "median_h": hours(statistics.median(v)) if v else None,
                   "p90_h": hours(sorted(v)[-(-9 * len(v) // 10) - 1]) if v else None,   # the nearest rank
                   "gt_1h_pct": round(100 * sum(x > HOUR for x in v) / len(v), 1) if v else None} for k, v in gaps.items()}, "ends": ends}


def _least(spans: Iterable[tuple[int, int, int]], since: int, until: int) -> int:
    """The lines lost by those captures, each (start, at, lost), that reach over [since, until) between them, or as far as
    they go, and lost the fewest: no fewer than are missing there, since a line one of them placed is not."""
    cost = {since: 0}   # of reaching so far
    for start, at, lost in sorted(spans, key=lambda x: x[1]):
        near = min([n for t, n in cost.items() if t >= start] or [cost[max(cost)]])
        cost[at] = min(near + lost, cost.get(at, near + lost))
    return min((n for t, n in cost.items() if t >= until), default=cost[max(cost)])


def unplaced(read: Read, since: int, until: int, named: bool, cohort: bool = False) -> dict[str, Optional[float]]:
    """The share of the captured moves and receipts whose owner their own host could not name, over the captures that hold any
    of the window; the queue's events are no part of a stop. None where nothing was captured. An open scope asked by name (NAMED)
    is read from the fleet's captures, which do not say whose their lost lines are: they are weighed against its own lines.
    With COHORT, moves also count lines kept without their `cohort` because its doc's repo did not resolve on the capturing host."""
    out: dict[str, Optional[float]] = {}
    for kind in ("moves", "attempts"):
        counts = [(c, n) for c in read.captures if c.start < until and c.at > since for n in (c.counts[kind],) if n]
        with_cohort = cohort and kind == "moves"
        base = [(c, sum(n.get(k, 0) for k in ("unowned", "ambiguous", "conflict", "torn"))) for c, n in counts]
        drop = [(c, n.get("cohort", 0) if with_cohort else 0) for c, n in counts]
        lost = sum(a + b for (_, a), (_, b) in zip(base, drop))
        every = sum(max(n.get("kept", 0), b) + a for (_, n), (_, a), (_, b) in zip(counts, base, drop))
        if named and counts:
            gone = [(c, a + b) for (c, a), (_, b) in zip(base, drop)]
            if kind == "moves":   # each host copies the one log; a cached copy says less than its time
                gone = [(c._replace(host=""), n) for c, n in gone if c.moves == "read"] or gone
                drop = [(c._replace(host=""), n) for c, n in drop if c.moves == "read"] or drop
            lost = sum(_least([(c.start, c.at, n) for c, n in gone if c.host == host], since, until) for host in {c.host for c, _ in gone})
            own = [r for r in read.rows[kind] if since <= (stamp(r.line) or 0) < until]
            in_own = 0
            if with_cohort:
                cohort_lost = sum(_least([(c.start, c.at, n) for c, n in drop if c.host == host], since, until) for host in {c.host for c, _ in drop})
                in_own = min(sum(bool(r.line.get("cohort_out")) for r in own), cohort_lost)
            every = len(own) - in_own + lost
        out[kind] = lost / every if every else None
    return out


def verdict(read: Read, steps: list[Step], since: int, until: int, cutoff: int, coverage: dict[str, Any], named: bool = False) -> dict[str, Any]:
    gates: dict[str, list[int]] = {}   # judged, qualified
    left = {"censored": 0, "cancelled": 0, "ended": 0, "untimed": 0}
    unknown = 0
    unended = [(t.at or 0) >= since for s in steps for t in s.tries if t.ended is None and t.failed is None]
    for x in (x for s in steps for x in s.stops if x.at >= since):
        if x.untimed:
            left["untimed"] += 1
        elif _moved(x) or x.wait(cutoff) > HOUR:
            got = gates.setdefault(gate(x), [0, 0])
            got[0] += 1
            got[1] += x.qualifies(cutoff)
            unknown += not x.qualifies(cutoff) and x.end is not None and who(x.end.actor) == "unknown"
        else:
            left["censored" if x.end is None else "cancelled" if x.end.how == "cancelled" else "ended"] += 1
    judged, qualified = (sum(g[i] for g in gates.values()) for i in (0, 1))
    shares = unplaced(read, since, until, named)
    passes, untimed = 2 * qualified > judged, left["untimed"]
    def turns(movers: int, waits: int) -> bool:   # more that qualify only raise a pass
        return not passes and 2 * (qualified + movers + waits) > judged + waits
    either, by_actors, by_waits = turns(unknown, untimed), turns(unknown, 0), turns(0, untimed)
    why = [k for k, no in (("coverage", not coverage["complete"]), ("unplaced", any((x or 0) > UNPLACED for x in shares.values())),
                           ("few", judged < FEW), ("actors", either and (by_actors or not by_waits)),
                           ("untimed", either and (by_waits or not by_actors))) if no]
    return {"result": "unread" if why else "pass" if passes else "fail", "why": why, "numerator": qualified, "denominator": judged,
            "unknown": unknown, "left_out": left, "gates": {k: {"judged": a, "qualified": b} for k, (a, b) in sorted(gates.items())},
            "coverage": coverage["complete"], "unplaced": {k: x if x is None else round(x, 4) for k, x in shares.items()}, "window": {"since": since, "until": until, "cutoff": cutoff},
            "unended": sum(unended), "unended_before": len(unended) - sum(unended)}


def report(read: Read, steps: list[Step], since: int, until: int, cutoff: int, coverage: dict[str, Any], named: bool = False,
           cohort: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """The measures; those of the moves log, or of the receipts, are None where no such log is here, which is not none made."""
    here = {k: any(n is not None for n in read.inputs.get(k, [])) or any(c.counts[k] is not None for c in read.captures)
            for k in ("moves", *LOGS)}
    runs = [t for s in steps for t in s.runs if (t.confirmed or 0) >= since]
    boundary = _boundary(steps, since, cutoff) if here["moves"] and here["attempts"] else None   # a merge, a cancel and an unread start are moves
    goals: dict[str, Any] = dict.fromkeys(GOALS)
    pending = {k: "not measured yet (queue-root-cause %s)" % step for k, step in GOALS.items() if step}
    g1 = (cohort if cohort is not None else g1_cohort({}, since, until, cutoff, coverage["complete"])) if here["moves"] else None
    if g1 is None:
        pending["G1_clean_48h_pct"] = pending["G1_inconclusive"] = "no moves log is here"
    else:
        goals["G1_inconclusive"] = g1["inconclusive"]
        if g1["pct"] is None:
            pending["G1_clean_48h_pct"] = "no doc steps were first put in the window"
        else:
            goals["G1_clean_48h_pct"] = g1["pct"]
    none = "nobody knows who started the runs that followed" if boundary and boundary["unknown"]["n"] else "no run in the window was followed by another"
    for k in (k for k in GOALS if k.startswith("G2_")):
        got = {w: boundary[w][k.partition("boundary_")[2]] for w in ("machine", "person")} if boundary else {}
        if set(got.values()) <= {None}:
            pending[k] = none if boundary else "no attempt receipts are here" if here["moves"] else "no moves log is here"
        else:
            goals[k] = got
    return {"cohort": g1, "stops": _stops(steps, since, cutoff) if here["moves"] else None, "person": _person(steps, since, cutoff) if here["moves"] else None,
            "doubles": _doubles(steps, since) if here["moves"] else None,
            "starts": {**{k: sum(who(t.actor) == k for t in runs) for k in (*ACTORS, "unknown")}, "lander_at_most": sum(
                t.actor == "tick" and t.kind in ("finish", "yard") for t in runs)} if here["attempts"] else None,
            "boundary": boundary, "goals": goals, "pending": pending,
            "verdict": verdict(read, steps, since, until, cutoff, coverage, named)}

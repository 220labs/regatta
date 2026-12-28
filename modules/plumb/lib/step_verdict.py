"""step_verdict — who moved each stop and when, G1–G6, S12's deletion counts and the verdict (queue-root-cause S23, S26, S27).

`report(read, steps, since, until, cutoff, coverage, named, cohort, queue, queue_unread)` takes step_timeline's steps as they stood at `cutoff`,
the earlier of UNTIL and when the logs were read, and answers counts alone; a code or an actor this file does not list reads `other` or `unknown`.

  cohort        G1 over the doc steps first put in the window, as step_outcomes.cohort gives it in COHORT
  stops         those that began in the window: by gate; `moved`, by whom (an ask, by who answered it) and how long after; `cancelled`, `put_again` those the
                step had a put within a minute of; `ended`, proved landed or superseded with no move; `open`. `tips` is over the
                moved ones: `cleared_no_change` were moved on from the very commit they stopped at, `unknown` lack a tip
  person        a person's operations on steps but each step's first put, by 7 days from `since` (the last may be short) and by word.
                `unknown` are the like, by the same weeks, of lines that do not say who: a week that has any is no count of a person's
  doubles       an operation on a job that another actor put, resumed, unparked, landed or cancelled the same way up to 60 seconds
                before, the step after it queued behind the live job apart; `unknown` where a line does not say who. A floor: a second put the queue refused is in no moves line
  starts        confirmed runs, by who started them; a yard and the /finish it goes back to are two. `lander_at_most`: the tick's
                landings, which a receipt tells apart from a chain's or a ship's by nothing
  boundary      from a run's end to the step's next confirmed run, by who started that one: a person, or a `machine` (a session, the
                tick, the sweep). The tries of one claim are one run, and so is a yard no queue took with the /finish it goes back to.
                It takes both logs. Ends with no such time are counted by why: `merged` and `closed` (its work landed before another run,
                on main or not, or was called off and never run again), `launched` (it said it landed the work, and nothing proves or
                denies it), `unfollowed` (48 h or more), `open` (less), `overlap` (another run was on), `unread` (a try since then,
                or still on, that may have run, or its own landing, at a time nobody knows, that the queue saw only after the next run began)
  runs_per_step G3 over steps whose main merge proof was logged in `[since, cutoff)` with a build: confirmed `Step.runs` (`build`, `remedy`,
                `finish`, `yard`; a yard and the /finish it hands back to are two) through merge, mean and median, beside
                `landing_only`, `no_runs`, `unknown_base`, `cut_off` (the log does not go back to its start, as far as its first
                line says: one that opens on a later put with no cohort cannot tell) and `unread` (a start on its way that no receipt
                read here says ran or failed, its host's not among them or its own cut short; a lost start line is known by its run's end, so one that ended past the
                merge is not seen), left out of it, and `no_cohort` and `untimed` (some of them in it)
  parks         G4 over a scoped `dispatch-queue list --all --json` snapshot: parked entries, `no_wake`, `person`, `person_no_wake`,
                `by_code`, `unplaced` and `counts`; None when absent or unread, or when it holds no entry of the asked confidential
                scope's own store: a host that does not reach that store leaves it out, unsaid
  overhead      G5 over landed build steps logged in `[since, cutoff)` with an exact merge time and every build interval ended: wall time from first build
                start through merge less the union of `build` intervals, over that build time, excluding builds under 6 min
                (`under_6m`) alongside `untimed`, `unended_build`, `landing_only`, `unknown_base`, `cut_off` and `unread`
  attempts      G6 over `[since, cutoff)`: `refused` tries, those that never launched, over `started` confirmed runs across all steps
                (pre-claim capacity waits write no try), beside `unknown` tries and `unread` ledger starts
  retire        uses in `[since, cutoff)` of each road (`RETIRE_ROADS`), park name (`GATES`, `other` for one not listed or the queue's
                own code of that word, and `none` for a park that names none) and `queue-no-room` card (once a queue key and host) S12 may delete, zeros included.
                `tick_unsaid`: the tick's finish puts that name no road, a chain's or a ship's landing, or a lander's from a host
                before S27. The lander's `round` road is in no count here: it puts a build, as a session (the tick's
                own `stalls.jsonl` holds each; lander.json's `rounds` goes back to 0 once the branch is gone).
                `ci_waits_unanswered`: in-run waits for a check that ended with no verdict, a local check its cap cut among them;
                one that got its answer leaves no word, so 0 is no proof of disuse. None for a part whose log is absent
  goals         every key of the design's table; one not measured is null, and `pending` says why
  verdict       `pass` where more than half of the judged stops qualify: moved by a person, or over an hour until something ended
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
from step_report import Fence
from step_timeline import DECLINED, HOUR, Op, Step, Stop, Try, operations

ACTORS = ("person", "session", "tick", "sweep")
MOVED = ("wake", "restart")
LANDED = ("launched", "landed")   # attempts.py's: a run's own word, no proof of a merge
RUN_KINDS = ("build", "finish", "yard", "remedy")
MIN_BUILD_S = 6 * 60   # overhead probe's 6-minute floor
NEAR, WEEK = 60, 7 * DAY
WAKES = ("put", "resume", "unpark", "land")   # one attempt at the same thing, whichever word it goes by
WORDS = (*WAKES, "cancel", "set", "requeue", "remove")
OWN = ("claim", "start", "settle")   # a run's own lines, whoever its entry is for
GOALS = {k: "" for k in ("G1_clean_48h_pct", "G1_inconclusive", "G2_boundary_median_h", "G2_boundary_p90_h",
                         "G2_boundary_gt_1h_pct", "G3_median_runs_per_step", "G3_mean_runs_per_step", "G4_parks_no_wake",
                         "G5_median_wall_overhead_pct", "G5_within_500_pct", "G6_refused_per_started")}
RETIRE_ROADS = ("done", "limit", "login", "main-red", "red", "refinish", "restart", "stand", "stop", "unblocked")
GATES = frozenset("""G0 G1 G1r G2 G3 G4 G5 G6 G7 G8 G9 G10 G11 after after-merge apply-retry ask branch-gone budget build-died built built-declined
    cap cap-fix-round cap-review ci cut died diverged ended error failed finish-pending handed head-moved held hold-no-record host
    land land-ended landed landing-proof-missing landing-stopped landing-timeout launch-declined main-red max-depth merge merge-conflict
    merge-left never-started no-branch no-brief no-commit no-handover no-host no-landing nothing-to-land pending person policy
    pr-closed pr-dirty pr-held principal prompt-cap queue-refused refused refused-for-good relayed remedy-spent reservation-expired
    retired review-held review-stopped review-transient review-unread round-ref-unread sandbox scope-word screen start-merge-run stop
    stopped store-unread stuck-key tip-held transient unclaimed unclassified unheld unproved vendor-cap vendor-cap-ask vendor-ci-pending
    vendor-cap-fix-round vendor-lifetime-cap vendor-clean vendor-failed vendor-for-now vendor-held vendor-preflight waiting wake-spent work-unreadable workflow-scope
    worktree""".split())
RETIRE_PARKS = tuple(sorted(GATES | {"none", "other"}))


class Merge(NamedTuple):
    """An entry's first landing, as the first line that proves it says."""
    at: int
    word: str   # step_outcomes.Said's
    exact: bool
    named: bool   # its line names the step
    logged: Optional[int]   # when that line was written; None where it is only said again and nothing says since when
    handed: bool   # it gave its key to a waiting --next
    entry: Any
    put: int   # when that entry was last put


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


def _claimed(step: Step) -> dict[Hashable, Any]:
    """The entry each of STEP's claims was of, by store, job and lease."""
    entries: dict[Hashable, Any] = {}
    for r in step.rows:
        job, lease = r.line.get("ended_job") or r.line.get("job_id"), r.line.get("n" if r.line.get("move") == "claim" else "lease")
        if job and lease is not None:
            entries.setdefault((r.store, job, lease), r.line.get("id"))
    return entries


def _runs(step: Step) -> list[Run]:
    """STEP's confirmed runs in order, the tries of one claim as one: a yard that goes back to /finish waits for nobody."""
    claims: dict[Hashable, list[Try]] = {}
    entries = _claimed(step)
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


def _code_word(raw: Any) -> str:
    if not isinstance(raw, str) or not raw:
        return "none"
    norm = raw.replace(" ", "-")
    return norm if norm in GATES else "other"


def parks(fence: Fence, snap: Any) -> Optional[dict[str, Any]]:
    """G4 over a `dispatch-queue list --all --json` object SNAP (without `--all` it leaves out repos not cloned there, unsaid), scoped through FENCE. None when SNAP is unreadable or incomplete, or shows nothing of the asked scope's own store."""
    if not isinstance(snap, dict):
        return None
    entries = snap.get("entries")
    if not isinstance(entries, list) or snap.get("unreadable") is not False or snap.get("bad_stores") != []:   # it says both, always
        return None
    got = fence.slice(entries)
    if fence.scope in fence.secret and not any(r.store.startswith("scope=") for r in got.rows):
        return None   # that host may not reach the scope's store, and the snapshot does not say so; one truly empty reads so too
    unplaced = sum(got.counts[k] for k in ("unowned", "ambiguous", "conflict", "torn"))
    parked = [r.line for r in got.rows if r.line.get("state") == "parked"]
    no_wake = person = person_no_wake = 0
    codes: list[str] = []
    for e in parked:
        p = e.get("park") if isinstance(e.get("park"), dict) else {}
        wake = p.get("wake")
        has_wake = isinstance(wake, str) and bool(wake.strip())
        is_person = p.get("cls") == "person"
        no_wake += not has_wake
        person += is_person
        person_no_wake += is_person and not has_wake
        codes.append(_code_word(p.get("code")))
    return {"parked": len(parked), "no_wake": no_wake, "person": person, "person_no_wake": person_no_wake,
            "by_code": _tally(codes), "unplaced": unplaced, "counts": got.counts}


def _union_s(spans: Iterable[tuple[int, int]]) -> int:
    """Total seconds covered by the union of half-open intervals [a, b)."""
    total, cur_a, cur_b = 0, None, None
    for a, b in sorted(spans):
        if b <= a:
            continue
        if cur_a is None:
            cur_a, cur_b = a, b
        elif a <= cur_b:
            cur_b = max(cur_b, b)
        else:
            total += cur_b - cur_a
            cur_a, cur_b = a, b
    return total + (cur_b - cur_a if cur_a is not None else 0)


def _step_merges(step: Step) -> list[Merge]:
    """Each entry's first landing in STEP, oldest first. One whose word named no road (a host from before S13) is proved by its
    departure, days later: it is logged then, since no report closed before that could count it."""
    out: list[Merge] = []
    over: dict[Any, int] = {}
    puts: dict[Any, int] = {}
    final: set[Any] = set()
    for x in (r.line for r in step.rows):
        i, told = x.get("id"), stamp(x) or 0
        if x.get("move") == "put" or x.get("next_id"):   # a waiting --next takes its key as the one before it leaves
            puts[x.get("next_id") or i] = told
        got = landing(x) if i not in final else None
        if got:
            at = got.at if got.exact else over.get(i, got.at)
            named = isinstance(x.get("cohort"), dict) and bool(x["cohort"].get("step"))
            handed = x.get("move") == "depart" and x.get("op") == "prove" and bool(x.get("next_id"))
            again = x.get("move") == "depart" and x.get("state") == "done" and i not in over   # its word was before this log
            out.append(Merge(at, got.word, got.exact, named, (at if got.exact else None) if again else told, handed, i, puts.get(i, 0)))
            final.add(i)
        elif x.get("move") == "word" and x.get("state") == "done":
            if _final(x):
                final.add(i)
            else:
                over.setdefault(i, told)
    return sorted(out, key=lambda m: (m.at, not m.exact, not m.named))


def _landed(step: Step) -> list[tuple[Merge, list[Try], bool]]:
    """STEP's landings, oldest first, each with the runs that led to it, and whether a start no receipt here tells of did too. Entries that one merge proved are one landing, logged when the
    first of them was. A run belongs to the landing of its own entry, or of the one that replaced it, else to the next one; begun after its
    own entry landed, to none."""
    merges = [m for m in _step_merges(step) if m.word != "elsewhere" or m.handed]   # else its runs go on to main
    entries = _claimed(step)
    then = {r.line.get("id"): r.line["next_id"] for r in step.rows if r.line.get("move") == "depart" and r.line.get("next_id")}
    over = {m.entry: m.at for m in merges if m.word != "elsewhere"}
    runs = [(t.confirmed or 0, entries.get((t.store, t.job, t.lease)), t) for t in step.runs if t.kind in RUN_KINDS]
    # A claimed try of unknown end that ran has its start in `unread`; one no queue took has no such line.
    lost = [*zip(step.unread, step.unread_of), *((t.at or 0, None) for t in step.tries if t.store == "direct"
            and t.confirmed is None and t.failed is None and not (t.whole and t.ended))]
    begun: list[tuple[int, Any, Optional[Try]]] = [x for x in (*runs, *((at, e, None) for at, e in lost)) if x[0] <= over.get(x[1], inf)]
    kept: list[Merge] = []
    place: dict[Any, int] = {}   # each entry's landing in `kept`
    for m in merges:
        last = kept[-1] if kept else None
        if last and "elsewhere" not in (last.word, m.word) and (m.at == last.at if m.exact else m.put < last.at) \
                and not any(last.at < at <= m.at for at, _, _ in begun):
            logged = min((x.logged for x in (last, m) if x.logged is not None), default=None)
            kept[-1] = (m if m.word == "merged" != last.word else last)._replace(logged=logged, named=last.named or m.named)
        else:
            kept.append(m)
        place[m.entry] = len(kept) - 1
    out: list[list[Try]] = [[] for _ in kept]
    unread: set[int] = set()
    for at, e, t in begun:
        seen: set[Any] = set()
        while e not in place and e in then and e not in seen:   # put again before it landed
            seen.add(e)
            e = then[e]
        i = place.get(e)
        if i is None or at > kept[i].at:
            i = next((k for k, m in enumerate(kept) if m.at >= at), None)
        if i is not None and t:
            out[i].append(t)
        elif i is not None:
            unread.add(i)
    return [(m, out[i], i in unread) for i, m in enumerate(kept)]


def _whole(step: Step, began: int) -> bool:
    """Whether the log, which begins at BEGAN, goes back to STEP's start as far as its first line says: a put, of no step first put before."""
    first = step.rows[0].line if step.rows else {}
    cohort = first.get("cohort")
    return first.get("move") == "put" and not (isinstance(cohort, dict) and (stamp(cohort) or began) < began)


def _landed_metrics(steps: list[Step], since: int, cutoff: int, began: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """G3 (runs per landed build step) and G5 (wall overhead over union of build intervals) for landings logged in `[since, cutoff)`."""
    run_counts: list[int] = []
    overheads: list[float] = []
    within = landing_only = no_runs = unknown_base = no_cohort = cut_off = unread = untimed = under_6m = unended_build = 0
    for s in steps:
        whole = _whole(s, began)
        for i, (m, step_runs, lost) in enumerate(_landed(s)):
            if m.word == "elsewhere" or m.logged is None or not since <= m.logged < cutoff:
                continue
            if m.word == "base":
                unknown_base += 1
                continue
            no_cohort += not m.named
            if step_runs and not i and not whole:   # runs before the log began may be missing
                cut_off += 1
                continue
            if lost:   # G3 would read too low, and G5 too high where it was a build
                unread += 1
                continue
            builds = [t for t in step_runs if t.kind == "build"]
            if not builds:
                landing_only += bool(step_runs)
                no_runs += not step_runs
                continue
            run_counts.append(len(step_runs))
            if not m.exact:
                untimed += 1
                continue
            if any(t.ended is None or t.ended < (t.confirmed or 0) for t in builds):
                unended_build += 1
                continue
            wall_s = m.at - min(t.confirmed or 0 for t in builds)
            build_s = _union_s((t.confirmed or 0, min(t.ended, m.at)) for t in builds if t.ended is not None)
            if build_s < MIN_BUILD_S:
                under_6m += 1
                continue
            overheads.append(100.0 * (wall_s - build_s) / build_s)
            within += wall_s <= 6 * build_s
    # Rounded away from the target, as G1 is: a figure prints as its target only where it meets it.
    g3 = {"n": len(run_counts), "median": round(statistics.median(run_counts), 2) if run_counts else None,
          "mean": -(-100 * sum(run_counts) // len(run_counts)) / 100 if run_counts else None, "landing_only": landing_only,
          "no_runs": no_runs, "unknown_base": unknown_base, "cut_off": cut_off, "unread": unread, "no_cohort": no_cohort, "untimed": untimed}
    g5 = {"n": len(overheads), "median_pct": round(statistics.median(overheads), 1) if overheads else None,
          "within_500_pct": 1000 * within // len(overheads) / 10 if overheads else None, "within_500": within,
          "under_6m": under_6m, "untimed": untimed, "unended_build": unended_build,
          "landing_only": landing_only, "unknown_base": unknown_base, "cut_off": cut_off, "unread": unread}
    return g3, g5


def _attempts(steps: list[Step], since: int, has_moves: bool) -> dict[str, Any]:
    """G6: distinct attempts that never launched per confirmed run in `[since, cutoff)`."""
    started = sum(1 for s in steps for t in s.runs if (t.confirmed or 0) >= since)
    refused = sum(1 for s in steps for t in s.tries if t.failed is not None and t.confirmed is None and t.failed >= since)
    unknown = sum(1 for s in steps for t in s.tries
                  if t.confirmed is None and t.failed is None and not (t.whole and t.ended) and (t.at or 0) >= since)
    unread = sum(1 for s in steps for at in s.unread if at >= since) if has_moves else None
    return {"refused": refused, "started": started, "ratio": -(-100 * refused // started) / 100 if started else None,
            "unknown": unknown, "unread": unread}


def _retire(read: Read, steps: list[Step], since: int, cutoff: int, here: dict[str, bool]) -> dict[str, Any]:
    """Uses in `[since, cutoff)` of each road, park name and capacity card S12 may delete, zeros included, and the in-run check waits that ended unanswered."""
    roads = dict.fromkeys(RETIRE_ROADS, 0) if here["moves"] else None
    if roads is not None:
        for o in operations(r for r in read.rows["moves"] if since <= (stamp(r.line) or 0) < cutoff):
            for road in {r.line.get("road") for r in o.rows if r.line.get("move") in ("put", "held")
                         and r.line.get("road") in roads}:
                roads[road] += 1
    unsaid = sum(since <= (stamp(r.line) or 0) < cutoff and r.line.get("move") == "put" and r.line.get("actor") == "tick" and r.line.get("kind") == "finish"
                 and not r.line.get("road") for r in read.rows["moves"]) if here["moves"] else None
    park_uses = dict.fromkeys(RETIRE_PARKS, 0) if here["moves"] else None
    if park_uses is not None:
        seen_park: dict[tuple[str, Any], Optional[str]] = {}
        for r in read.rows["moves"]:
            t = stamp(r.line) or 0
            if t >= cutoff:
                continue
            x = r.line
            move, state = x.get("move"), x.get("state")
            if move == "depart":
                continue
            key = (r.store, x.get("id"))
            prev = seen_park.get(key) if x.get("id") is not None else None
            raw_pc = x.get("park_code")
            cur_pc = raw_pc.replace(" ", "-") if isinstance(raw_pc, str) and raw_pc else None
            names: set[str] = set()
            if move == "word":
                if state == "relayed":
                    names.add("relayed")
                elif state == "parked":
                    for v in (raw_pc, x.get("code"), x.get("gate")):
                        if isinstance(v, str) and v:
                            names.add(_code_word(v))
                    names = names or {"none"}
            elif move == "set" and state == "parked" and x.get("op") != "redrive":
                reclass = (x.get("op") in ("finish-result", "branch-gone")   # each parks anew, whatever stood before
                           or x.get("word") == "finish-result"
                           or (cur_pc is not None and cur_pc != prev
                               and (prev is not None or raw_pc in DECLINED or cur_pc in DECLINED)))
                if reclass:
                    for v in (raw_pc, x.get("code"), x.get("gate")):
                        if isinstance(v, str) and v:
                            names.add(_code_word(v))
                    names = names or {"branch-gone" if x.get("op") == "branch-gone" else "none"}   # an older host's line names no code
            if x.get("id") is not None:
                if state != "parked":
                    seen_park.pop(key, None)
                elif cur_pc is not None:
                    seen_park[key] = cur_pc
            if t >= since:
                for n in names:
                    park_uses[n] += 1
    cards = {"queue-no-room": len({(r.store, r.key, r.line.get("host")) for r in read.rows["queue"] if since <= (stamp(r.line) or 0) < cutoff
                                   and r.line.get("event") == "card" and r.line.get("card") == "queue-no-room"})} if here["queue"] else None
    ci_waits = sum(1 for s in steps for t in s.tries if (t.ended or t.failed or t.at or 0) >= since
                   and (t.outcome == "pending" or t.gate in ("ci", "pending", "vendor-ci-pending"))) if here["attempts"] else None
    return {"roads": roads, "tick_unsaid": unsaid, "parks": park_uses, "cards": cards, "ci_waits_unanswered": ci_waits}


def report(read: Read, steps: list[Step], since: int, until: int, cutoff: int, coverage: dict[str, Any], named: bool = False,
           cohort: Optional[dict[str, Any]] = None, queue: Optional[dict[str, Any]] = None,
           queue_unread: bool = False) -> dict[str, Any]:
    """The measures; those of the moves log, or of the receipts, are None where no such log is here, which is not none made."""
    here = {k: any(n is not None for n in read.inputs.get(k, [])) or any(c.counts[k] is not None for c in read.captures)
            for k in ("moves", *LOGS)}
    runs = [t for s in steps for t in s.runs if (t.confirmed or 0) >= since]
    both = here["moves"] and here["attempts"]
    boundary = _boundary(steps, since, cutoff) if both else None   # a merge, a cancel and an unread start are moves
    g3, g5 = _landed_metrics(steps, since, cutoff, min((stamp(r.line) or 0 for r in read.rows["moves"]), default=0)) if both else (None, None)
    g6 = _attempts(steps, since, here["moves"]) if here["attempts"] else None
    goals: dict[str, Any] = dict.fromkeys(GOALS)
    pending: dict[str, str] = {}
    g1 = (cohort if cohort is not None else g1_cohort({}, since, until, cutoff, coverage["complete"])) if here["moves"] else None
    if g1 is None:
        pending["G1_clean_48h_pct"] = pending["G1_inconclusive"] = "no moves log is here"
    else:
        goals["G1_inconclusive"] = g1["inconclusive"]
        if g1["pct"] is None:
            pending["G1_clean_48h_pct"] = "no doc steps were first put in the window"
        else:
            goals["G1_clean_48h_pct"] = g1["pct"]
    no_both = "no attempt receipts are here" if here["moves"] else "no moves log is here"
    none = "nobody knows who started the runs that followed" if boundary and boundary["unknown"]["n"] else "no run in the window was followed by another"
    for k in (k for k in GOALS if k.startswith("G2_")):
        got = {w: boundary[w][k.partition("boundary_")[2]] for w in ("machine", "person")} if boundary else {}
        if set(got.values()) <= {None}:
            pending[k] = none if boundary else no_both
        else:
            goals[k] = got
    if g3 is None or g3["median"] is None:
        pending["G3_median_runs_per_step"] = pending["G3_mean_runs_per_step"] = (
            no_both if g3 is None else "no landed step in the window was read whole" if g3["cut_off"] or g3["unread"] else "no landed build steps in the window")
    else:
        goals["G3_median_runs_per_step"], goals["G3_mean_runs_per_step"] = g3["median"], g3["mean"]
    if queue is None:
        pending["G4_parks_no_wake"] = "the queue snapshot is unread" if queue_unread else "no queue snapshot is here"
    else:
        goals["G4_parks_no_wake"] = queue["no_wake"]
    if g5 is None or g5["median_pct"] is None:
        pending["G5_median_wall_overhead_pct"] = pending["G5_within_500_pct"] = (
            "no timed landed build steps of at least 6 build minutes in the window" if g5 else no_both)
    else:
        goals["G5_median_wall_overhead_pct"], goals["G5_within_500_pct"] = g5["median_pct"], g5["within_500_pct"]
    if g6 is None or g6["ratio"] is None:
        pending["G6_refused_per_started"] = "no confirmed runs in the window" if g6 else "no attempt receipts are here"
    else:
        goals["G6_refused_per_started"] = g6["ratio"]
    return {"cohort": g1, "stops": _stops(steps, since, cutoff) if here["moves"] else None, "person": _person(steps, since, cutoff) if here["moves"] else None,
            "doubles": _doubles(steps, since) if here["moves"] else None,
            "starts": {**{k: sum(who(t.actor) == k for t in runs) for k in (*ACTORS, "unknown")}, "lander_at_most": sum(
                t.actor == "tick" and t.kind in ("finish", "yard") for t in runs)} if here["attempts"] else None,
            "boundary": boundary, "runs_per_step": g3, "parks": queue, "overhead": g5, "attempts": g6,
            "retire": _retire(read, steps, since, cutoff, here), "goals": goals, "pending": pending,
            "verdict": verdict(read, steps, since, until, cutoff, coverage, named)}

"""The tug's dry week, scored (S28 of docs/queue-root-cause-2026-12-15.md): the moves the tug says it would make beside
the ones the queue's ledger shows. Pure: rows in, one dict out; it reads, writes and publishes nothing. `helm tug
--report` (S2) loads the rows, prints the result and publishes its verdict.

    score(scope, since, predictions, moves, passes, read) -> dict

predictions  the dry tug's log, a row per step per pass: `scope`, `job` and `id` (the entry's job_id and id), `lease`
             (its lease_n as read), `move` (a word of MOVES), `actor`, `at` (when the pass read the queue) and
             `deadline`, epoch seconds
moves        the moves log's rows, from the store the scope's entries live in, from before the week too. `dispatch-queue
             moves --json` prints the home store's alone, not one of a scope with its own queue
passes       a row per pass: `scope`, `at`, `took_s`, `period_s`; `failed` for one that read no queue, with `cut` where
             its own time bound ended it
read         (from, to): what the caller vouches it read whole of all three

A decision is one job at one lease until the next action on that job. The tug repeats itself every pass, so a
decision's first prediction is the one scored; the rest are counted, `revised` each time the move or the actor changed.
A later one never moves the deadline. It matches when the next action is the predicted move, no later than the deadline.
It is a mismatch when that action is another move (`other`), was made on another lease, so the tug read a queue that had
moved on (`stale`), or had not come by the deadline (`missed`). A deadline past the cutoff is still open: counted, never
scored, even where its action came, or the week's last hours would hold only the quick answers.

A put over a parked build of the same job is the wake a plain `dispatch` makes, or its next round: `resume` and `build`
both match it. One over an entry already queued, of the same job and kind, moves nothing and ends no decision.

A line is stamped before its push, so a pass can read the queue without a move already stamped. That gap is allowed for
in a claim and in a repeat; a first prediction made inside it of any other move is scored against the action after.

The actor is reported, not scored: a move a person makes today that the tug would make is what the tug is for.

The verdict: `fail` for a day over period, whatever the rest of the week says: some 24 hours of it more than half filled
by passes that ran past their own period, or 24 hours of passes with no hole between them and no torn row in the week,
none of which kept to it. Else `unread` where the evidence is not a whole week or scores nothing; else `pass` from
PASS_PCT matched, `fail` under FAIL_PCT, and `repeat` between them (another dry week).
"""
from collections import Counter

DAY_S = 24 * 3600
WEEK_S = 7 * DAY_S
PASS_PCT, FAIL_PCT = 70, 40
# the longest a week that was read goes from one pass's start to the next's (or two periods, if longer): a pass reads
# the queue once, at its start, and a stop is judged once it has waited an hour (the doc's counting rules)
HOLE_S = 3600
# how long before a pass's read a claim it did not see may be stamped: a line is stamped before its write is pushed, on
# another host's clock
STAMP_S = 300
# every word a prediction may use: what one ledger line can show. A fix run, a review round and a rebuild show as `build`
# when they come by a put, and as `resume` when a resume or an unpark starts them over the park: the tug's table
# (holdcode.tug_row) says `resume` for a parked build, which matches both. A run's own words (its start, its end, its
# finish's result) are nobody's next move and have none
MOVES = ("build", "land", "resume", "claim", "requeue", "park", "cancel", "prove")
# the codes of a settle that buries a run found dead
DEAD = ("died", "yard-died", "end-unproved")


def whole(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < float("inf")


def action(line):
    """The word of MOVES one ledger line shows, or None: a mark, a held put, or a run's own word."""
    move, op, state, was = (line.get(f) for f in ("move", "op", "state", "was"))
    if move == "claim":
        return "claim"
    if move == "put":
        return "resume" if op == "resume" else "land" if line.get("kind") == "finish" else "build"
    if op == "cancel" and move in ("word", "set"):
        return "cancel"   # whatever its entry shows next: it may have handed the key to a waiting replacement
    if op == "prove" and state != "parked" and move in ("word", "set"):
        return "prove"
    # a settle's words are its run's own, bar the three it writes about another job, a claim handed back before its run
    # started, and the burial of a dead run, which a sweep, a retirement or the lander writes for it
    buried = op == "expire-reservation" or (op == "settle" and (was in ("claimed", "waiting")
                                                                or line.get("code") in DEAD))
    own = op == "finish-result" or (op == "settle" and not buried
                                    and line.get("word") not in ("evidence-unpark", "poison-park", "budget-park"))
    if move != "word" or own or was == "transferring":   # a local put that reached its store: no one's move
        return None
    if op == "land" or (op == "redrive" and line.get("act") == "land" and state == "queued"):
        return "land"   # the lander's put of built work (S5), or a peer transfer (park-wakes-redo S17)
    if state == "queued":
        return "resume" if was == "parked" else "requeue"
    return "park" if state == "parked" and (buried or was in ("queued", "landing", "relayed")) else None


def actions(moves, predictions, cutoff):
    """({job: [(at, word, actor, lease, woke)]} oldest first, the jobs any line names). WOKE is a build put over the
    job's own park. Some lines name no job: theirs is the one a prediction or another line gives their entry, and one
    that still has none is about no predicted entry."""
    names = ("id", "job_id", "ended_job", "op_id", "uid")   # a hand edit's list there would stop every scope's report
    rows = [m for m in moves if isinstance(m, dict) and whole(m.get("at"))
            and all(m.get(f) is None or isinstance(m[f], str) for f in names)]
    rows.sort(key=lambda m: m["at"])
    jobs, ops, out = {p["id"]: p["job"] for p in predictions}, {}, {}
    for m in rows:
        if m.get("id") and m.get("job_id") and m.get("move") != "held":
            jobs.setdefault(m["id"], m["job_id"])
        ops.setdefault(m.get("op_id") or m.get("uid") or id(m), []).append(m)
    named = {jobs.get(m.get("id")) for m in rows}
    for group in ops.values():
        for m in group:
            word = action(m)
            if not word or m["at"] >= cutoff:
                continue
            # an op that gave the key to another job (a put over it, a waiting replacement) moved the job that left
            gone = next((d for d in group if d.get("move") == "depart" and d.get("action") == "replaced"
                         and d.get("key") == m.get("key")), {})
            left, held = gone.get("job_id") or jobs.get(gone.get("id")), m.get("job_id") or jobs.get(m.get("id"))
            job = left or m.get("ended_job") or held
            again = m.get("move") == "put" and left and left == held and gone.get("kind") == m.get("kind")
            if again and gone.get("state") == m.get("state") == "queued":
                continue   # put again where it stood: it is still queued, for the same next move
            woke = bool(again and word == "build" and gone.get("state") in ("parked", "relayed"))
            # the lease it acted on: a claim's `n` is the one it takes, one above; a put names none, and a cancel's is
            # the last settled attempt's, which a refused or requeued claim leaves behind
            lease = None if word == "cancel" else m.get("lease")
            if word == "claim" and whole(m.get("n")):
                lease = m["n"] - 1
            if job:
                out.setdefault(job, []).append((m["at"], word, m.get("actor") or "unknown", lease, woke))
    for acts in out.values():
        acts.sort(key=lambda a: a[0])
    return out, named


def took(act, p):
    """Whether ACT claimed the very lease P read: a pass that had seen it would have read the next one."""
    return act[1] == "claim" and act[3] == p["lease"]


def follows(act, p):
    """Whether ACT came after the read P was made from. An action of the same second is one the pass saw, bar a claim of
    the lease it read, which may even be stamped a little earlier."""
    return act[0] > p["at"] or (took(act, p) and act[0] >= p["at"] - STAMP_S)


def decisions(predictions, acts, cutoff):
    """One dict per decision, oldest first: its first prediction, `next` (the action that ended it, or None), `latest`
    (the move and actor last said), `repeated`, `revised` and `result`: matched, other, stale, missed or open."""
    out, live = [], {}
    for p in sorted(predictions, key=lambda p: p["at"]):
        k = (p["job"], p["lease"])
        d = live.get(k)
        latest = (p["move"], p["actor"])
        # what it last said, said again: a pass that read the queue between the next action's stamp and its push. A
        # claim is that only where a claim came: after any other move the queued step's claim is its own decision
        again = (d and d["next"] and p["move"] == d["latest"][0] and p["at"] - d["next"][0] <= STAMP_S
                 and (p["move"] != "claim" or d["next"][1] == "claim"))
        if d and (d["next"] is None or again or follows(d["next"], p)):
            d["repeated"] += 1
            d["revised"] += latest != d["latest"]
            d["latest"] = latest
            continue
        nxt = next((a for a in acts.get(p["job"], ()) if follows(a, p)), None)
        if p["deadline"] >= cutoff:
            result = "open"
        elif any(took(a, p) and a[0] < p["at"] - STAMP_S for a in acts.get(p["job"], ())):
            result = "stale"   # its lease was long gone when it was read, whatever the next line says of its own
        elif nxt is None or nxt[0] > p["deadline"]:
            result = "missed"
        elif nxt[3] is not None and nxt[3] != p["lease"]:
            result = "stale"
        else:
            result = "matched" if nxt[1] == p["move"] or (nxt[4] and p["move"] == "resume") else "other"
        live[k] = dict(p, next=nxt, repeated=0, revised=0, latest=latest, result=result)
        out.append(live[k])
    return out


def coverage(passes, since, cutoff, torn):
    """The week's passes: how many, how many `failed`, how many were `slow` (past their period; a cut one is, whatever its
    clock says), the `holes` ([from, to]) between the starts of those that read (a failed or a cut one fills none), and `over`, 24 hours of the week more than half filled by slow ones, or with no other pass, or None. TORN
    rows may each be a pass on time, so with any the second rule is not judged."""
    def late(p):
        return bool(p.get("cut")) or p["took_s"] > p["period_s"]
    until, rows = since + WEEK_S, sorted((p for p in passes if p.get("cut") or not p.get("failed")), key=lambda p: p["at"])
    mine = [p for p in rows if since <= p["at"] < until]
    starts = [since] + [p["at"] for p in mine] + [until]
    limits = [max(HOLE_S, 2 * p["period_s"]) for p in mine[:1] + mine] or [HOLE_S]
    read = [p for p in mine if not p.get("cut")]
    holes = [[a, b] for a, b, most in zip([since] + [p["at"] for p in read], [p["at"] for p in read] + [until],
                                          [max(HOLE_S, 2 * p["period_s"]) for p in read[:1] + read] or [HOLE_S]) if b - a > most]
    spans, seen = [], since   # the slow passes' own time, overlaps counted once
    for p in rows:
        if late(p):
            a, seen = max(seen, p["at"]), max(seen, min(cutoff, p["at"] + p["took_s"]))
            spans += [(a, seen)] if a < seen else []
    # some fullest 24 hours start where a slow pass does or end where one does, so no others need a look
    tries = sorted({min(max(t, since), until - DAY_S) for a, b in spans for t in (a, b - DAY_S)})
    over = next(([t, t + DAY_S] for t in tries
                 if 2 * sum(max(0, min(b, t + DAY_S) - max(a, t)) for a, b in spans) > DAY_S), None)
    # where the running stretch with no pass on time began: a tug always late, with idle time between
    chain = since if starts[1] - since <= limits[0] else starts[1]
    for p, after, most in zip(mine, starts[2:], limits[1:]):
        if not late(p):
            chain = p["at"] + 1
        else:
            end = after if after - p["at"] <= most else min(after, p["at"] + p["took_s"])
            if not torn and min(cutoff, end) - chain >= DAY_S:
                over = over or [chain, chain + DAY_S]
        if after - p["at"] > most:
            chain = after
    failed = sum(bool(p.get("failed")) and since <= p["at"] < until for p in passes)
    return {"count": len(mine) + sum(bool(p.get("failed")) and not p.get("cut") and since <= p["at"] < until for p in passes),
            "failed": failed, "slow": sum(late(p) for p in mine), "holes": holes, "over": over}


def good_prediction(p):
    return (all(isinstance(p.get(f), str) and p[f] for f in ("job", "id", "actor")) and p.get("move") in MOVES
            and all(whole(p.get(f)) for f in ("lease", "at", "deadline")))


def good_pass(p):
    return whole(p.get("at")) and number(p.get("took_s")) and number(p.get("period_s")) and p["period_s"] > 0


def score(scope, since, predictions, moves, passes, read):
    """SCOPE's dry week from SINCE (epoch seconds): the counts, the passes and the verdict, with `why` in words."""
    until, read = since + WEEK_S, read or (since, since)
    cutoff = max(since, min(until, read[1]))
    rows, torn = {}, Counter()
    for name, given, good in (("predictions", predictions, good_prediction), ("passes", passes, good_pass)):
        rows[name] = []
        for r in given:
            r = r if isinstance(r, dict) else {}
            if isinstance(r.get("scope"), str) and r["scope"] != scope:
                continue
            if r.get("scope") == scope and good(r):
                rows[name].append(r)
            elif not whole(r.get("at")) or since <= r["at"] < until:
                torn[name] += 1   # a row no one can place may be this scope's and this week's: it is evidence lost
    # an episode the week before opened is that week's, so earlier predictions are read and only the week's are counted
    known = [p for p in rows["predictions"] if p["at"] < cutoff]
    acts, named = actions(moves, known, cutoff)
    found = [d for d in decisions(known, acts, cutoff) if d["at"] >= since]
    ran, unusable = coverage(rows["passes"], since, cutoff, torn["passes"]), sum(torn.values())
    n = Counter(d["result"] for d in found)
    scored, matched = sum(n.values()) - n["open"], n["matched"]
    by_move, movers = {}, Counter()
    for d in found:
        if d["result"] != "open":
            row = by_move.setdefault(d["move"], {"scored": 0, "matched": 0})
            row["scored"] += 1
            row["matched"] += d["result"] == "matched"
        if d["result"] == "matched":
            movers["%s>%s" % (d["actor"], d["next"][2])] += 1
    gaps = [w for bad, w in (
        (read[0] > since or read[1] < until, "the week was not read whole"),
        (ran["holes"], "%d holes between passes" % len(ran["holes"])),
        (unusable, "%d rows do not read" % unusable),
        (scored and not any(d["job"] in named for d in found), "the moves log names none of the predicted jobs"),
        (not scored, "nothing was scored")) if bad]
    if ran["over"]:
        verdict, why = "fail", ["a day over period"]
    elif gaps:
        verdict, why = "unread", gaps
    else:
        pct = 100 * matched
        verdict = "pass" if pct >= PASS_PCT * scored else "fail" if pct < FAIL_PCT * scored else "repeat"
        why = ["%d of %d matched" % (matched, scored)]
    return {
        "scope": scope, "since": since, "until": until, "cutoff": cutoff, "verdict": verdict, "why": why,
        "scored": scored, "matched": matched,
        "pct": 1000 * matched // scored / 10 if scored else None,   # rounded down: 69.96 never reads as a pass
        "mismatched": {r: n[r] for r in ("other", "stale", "missed")}, "open": n["open"],
        "repeated": sum(d["repeated"] for d in found), "revised": sum(d["revised"] for d in found),
        "unusable": unusable, "by_move": by_move, "movers": dict(movers), "passes": ran, "decisions": found}

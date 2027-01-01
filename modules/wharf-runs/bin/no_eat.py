#!/usr/bin/env python3
"""no_eat.py — the judge of `dispatch-queue audit --no-eat` (S6 of docs/queue-no-eat-2026-11-16.md, ported from its
check/no_eat.py): no job was eaten. Pure: it reads what a queue ref holds (the moves log's lines, the removal log, the
entries and leases.json) and returns findings; dispatch-queue fetches the refs, prints, files the cards. Loaded by
dispatch-queue; never run on its own.

A departure is a moves-log `depart` line whose action is `removed` or `replaced`; a `tombstoned` one is a state change
(a finish's end), not a departure. Each rule names the line that makes it a finding (its `host` is that line's writer):

  N1  a departure carries a proof: `landed` (naming a commit: tip, head, merge or sha), `cancelled` (naming who),
      `superseded` (naming the put that took its place, or the queue's own reading of why), or `transferred` (a copy
      that moved between a node-local folder and its scope's store, naming the migration). A ledger job's put that
      carries the same job on under a new entry (a person's put over a park, a resume) is no departure of the job. An
      entry from before the ledger (no `job_id`) is read by its `why`, as the prototype's --legacy did: a cancel and a
      put that replaced it pass; a removal at a run's end, on a failure or at a tombstone's expiry has no proof.
  N2  no departure leaves a live state (claimed, running, reserved, waiting, leased, transferring) but a cancel, a
      transfer, or a word that ended the lease and handed the key to a waiting --replace (ledger_replace: the settle,
      a requeue, a refusal, a set back to queued, the putting session's cancel, a peer's expiry of an
      unstarted reservation), or a scope's transferring reservation
      re-keyed by a set (local_fallback_put). N1 and N2 of an entry with no job are `legacy`: its writer wrote no
      proof, so they are listed and counted, never failed. That holds after the ledger began too: the switch reads off
      again on a lagging host or a failed read, and a relayed copy or a dead entry's re-put of a job-less entry stays
      job-less (round 3 of S6's build review); an outbox put is stamped at its replay (dispatch-queue's
      ledger_stamp). Telling a writer that read the switch on apart needs its reading on the put line.
  N3  every job the log saw put is an entry now, or has a departure in the log (which N1 judges): a job with neither
      left with no line at all (an older writer's commit, a hand edit of the ref).
  N4  a key's lease numbers only rise: no two claims of one key carry one number, and leases.json never holds a
      lower number for a key than its claims in the log.
  N5  no branch (its queue key) has two starts with no end between them: two starts with no line of the entry between
      them (a claim needs a queued entry, so a re-claim always follows a line that ended the run; a sweep's requeue of
      a run still alive is S5's G6). An end in the same second as the second start counts as before
      it: a hand-off across hosts can write both in one second, in either order.
  cut a log line lost: a departure in the removal log with no line in the moves log (both are written in the one
      commit that makes it: an older writer's commit cut the log, or the writer's own log did not build, which
      log_tree says on stderr and the write goes on), or a store whose entries stand while its log is empty.
      dispatch-queue adds this host's own copy against the ref (moves_audit) under the same rule.

Every rule reads only the window each writer still keeps (judge's FLOOR, the UTC day LOG_DAYS-1-LOG_SKEW_DAYS before today): a host
keeps its newest LOG_DAYS day files, so a host with quiet days keeps older ones, and a put of its could outlive the
departure a daily host wrote (round 1 of S6's build review). A line whose id, key, job, branch or repo is not text, or
whose time is no epoch, is counted `malformed` and judged no further: a foreign line never blinds the audit, and a
malformed entry still stands for N3. A node-local folder keeps no moves log: a fallback job's own end is outside the
audit, and its scope reservation's release reads as `transferred`.

Each finding has a stable `fid`, so the sweep's filer says each one once (dispatch-queue's audit_pass), and the repo
the log names for it (`repo`), which the filer's guard reads."""
import hashlib

ROADS = ("landed", "cancelled", "superseded", "transferred")
LIVE = ("claimed", "waiting", "reserved", "running", "leased", "transferring")
RULES = ("N1", "N2", "N3", "N4", "N5", "cut")
TEXT = ("id", "key", "job_id", "branch", "repo", "move", "action", "state", "op", "held", "dropped_replace", "next_id")
# a word that ends the lease itself and may hand the key to a waiting --replace (dispatch-queue's ledger_replace)
HANDS_ON = ("settle", "requeue", "refuse", "set", "cancel", "expire-reservation")


def legacy_proof(d: dict) -> tuple:
    """A departure of an entry from before the ledger (no job_id), read by its `why` (the prototype's --legacy):
    (proof or None, what it is called)."""
    why = str(d.get("why") or "")
    if d.get("action") == "replaced" and d.get("next_id"):
        return {"road": "superseded", "next_id": d["next_id"]}, "replaced by a put"
    if why.startswith("cancelled by") or d.get("op") == "cancel":
        return {"road": "cancelled", "by": why[len("cancelled by "):] or d.get("host") or "?"}, "cancelled"
    if why.startswith("finish tombstone expired"):
        return None, "a finish tombstone expired with no outcome in the line"
    if why.startswith("pre-ledger ended tombstone expired"):
        return None, "an ended tombstone from before the ledger expired: the line cannot say built or failed"
    if why.startswith("its run ended"):
        return None, "removed at its run's end: the line cannot say built or failed"
    if why.startswith("FAILED") or why.startswith("failed on"):
        return None, "removed on a failure"
    return None, "removed, its reason none of the proofs"


def proof_problem(p: dict) -> "str | None":
    """Why proof P proves nothing, or None."""
    road = p.get("road")
    if road not in ROADS:
        return "its proof's road %r is none of %s" % (road, ", ".join(ROADS))
    if road == "landed" and not any(p.get(f) for f in ("tip", "head", "merge", "sha")):
        return "landed, naming no commit"
    if road == "cancelled" and str(p.get("by") or "-").strip() in ("", "-"):
        return "cancelled by nobody"
    if road == "superseded" and not (p.get("next_id") or p.get("why")):
        return "superseded by no put and for no reason"
    if road == "transferred" and not p.get("migration"):
        return "transferred, naming no migration"
    return None


def judge_departure(d: dict, next_job: object = None) -> tuple:
    """(problems, label, legacy) for one depart line D: problems is [(rule, why)], label what the departure was, legacy
    whether its N1 and N2 are listed only. A carried job or a tombstone gives ([], None, False) (no departure).
    NEXT_JOB: the job_id of the put that replaced it, where the log holds that put line (else None)."""
    act = d.get("action")
    if act not in ("removed", "replaced"):
        return [], None, False
    proof = d.get("proof") if isinstance(d.get("proof"), dict) else None
    legacy = not d.get("job_id")
    if d.get("job_id"):
        if not proof:
            # a put that carried the same job on is no departure; one whose put line names another job is
            # (departure_proof gives a new job superseded): the fix round of S6's build review
            carried = next_job is None or next_job == d.get("job_id")
            if act == "replaced" and d.get("state") not in ("done", "ended") and carried:
                return [], None, False
            if act == "replaced" and d.get("state") == "ended" and carried:
                return [], None, False   # a finish tombstone's job carried on by its own put
            if d.get("state") == "ended":
                # an ended finish replaced by another job's put, or removed, with no proof: main's writer gave a
                # cancelled finish tombstone none (S6's departure_proof now proves it cancelled), so it is listed,
                # never failed
                why = "an ended finish %s, no proof (a writer before S6)" % (
                    "replaced by another job" if act == "replaced" else "removed")
                legacy = True
            elif d.get("state") == "transferring" and act == "removed":
                # a scope reservation's release (release_local_fallback): main's writer had no `transferred` proof,
                # and the removal gate lets only a migration touch a transferring entry, so it is listed, never
                # failed (review round 2 of the fix round)
                why, legacy = "a transfer's release with no proof (a writer before S6)", True
            elif d.get("state") == "done":
                why = "done with no proof"
            elif act == "replaced":
                why = "a ledger job replaced by another job's put while %s, no proof" % d.get("state")
            else:
                why = "a ledger job removed while %s, no proof" % d.get("state")
            out = [("N1", why)]
        else:
            bad = proof_problem(proof)
            out = [("N1", bad)] if bad else []
            if bad == "landed, naming no commit" and proof.get("why") and proof.get("by"):
                # main's park_spent proved a landed park with its why alone (162bfad25's road, before S8
                # carried the commit): listed, never failed (the landing review)
                out, legacy = [("N1", "a landed park proved by its why alone (a writer before S8)")], True
        label = (proof or {}).get("road") or "no proof"
    else:
        proof, label = legacy_proof(d)
        out = [] if proof else [("N1", "no proof: %s" % label)]
        label = (proof or {}).get("road") or label
    road = (proof or {}).get("road")
    # a settle is the lease's own end (the holder's word, or its host's evidence, R9), as are a requeue, a refusal, a
    # set back to queued and the putting session's cancel: a waiting --replace that takes the key in that write
    # (ledger_replace, which runs once no run of the job is live) leaves the old job from the state the word ended
    handed = road == "superseded" and (d.get("op") == "settle" or (proof.get("next_job") and d.get("op") in HANDS_ON))
    # a scope's reservation the local fallback re-keys (local_fallback_put: a set with a new id) moves, never leaves
    rekeyed = d.get("state") == "transferring" and d.get("op") == "set" and d.get("action") == "replaced"
    if d.get("state") in LIVE and road not in ("cancelled", "transferred") and not handed and not rekeyed:
        out.append(("N2", "left while %s" % d.get("state")))
    return out, label, legacy


def fid(*parts: object) -> str:
    return hashlib.sha1("\0".join(str(x) for x in parts).encode("utf-8", "surrogateescape")).hexdigest()[:16]


def finding(rule: str, line: dict, why: str, *ident: object) -> dict:
    return {"rule": rule, "key": line.get("key"), "id": line.get("id"), "job_id": line.get("job_id"),
            "host": line.get("host"), "at": line.get("at"), "why": why, "fid": fid(rule, *ident)}


def departures(moves: list, add, labels: dict) -> list:
    """N1 and N2 over MOVES' depart lines, each departure's label counted in LABELS. → the departures (a carried job
    and a tombstone are none). A job-less departure's N1 and N2 are `legacy`."""
    out = []
    put_job = {m.get("id"): m.get("job_id") for m in moves if m.get("move") == "put" and m.get("id")}
    for d in moves:
        if d.get("move") != "depart":
            continue
        probs, label, legacy = judge_departure(d, put_job.get(d.get("next_id")) if d.get("next_id") else None)
        if label is None:
            continue
        out.append(d)
        labels[label] = labels.get(label, 0) + 1
        for rule, why in probs:
            f = finding(rule, d, why, d.get("uid") or (d.get("key"), d.get("id"), d.get("at")))
            if legacy:
                f["legacy"] = True
            add(f)
    return out


def puts_traced(moves: list, departs: list, entries: dict, add) -> None:
    """N3: each job put (a legacy entry's job is its entry id) is an entry now, or has a departure line. A ledger job
    carried on under a new entry keeps its job id, so its trail is its job's; a held --replace (no job of its own yet)
    is traced by its entry id, and the word that dropped it names it (dropped_replace: a person's cancel, or a second
    --replace over the first). DEPARTS are the departures departures() counted: a tombstone or a carried job is no
    trace of a job that later vanished."""
    live = [e for e in entries.values() if isinstance(e, dict)]
    now_ids = {e.get("id") for e in live}
    # a put the ledger holds on a live job (a person's --replace, the holder's --next) waits on that entry: it is there
    now_ids |= {e[f].get("id") for e in live for f in ("replace", "next")
                if isinstance(e.get(f), dict) and isinstance(e[f].get("id"), str)}
    now_jobs = {e.get("job_id") for e in live if e.get("job_id")}
    dep_ids = {d.get("id") for d in departs}
    dep_jobs = {d.get("job_id") for d in departs if d.get("job_id")}
    dropped = {m.get("dropped_replace") for m in moves if m.get("dropped_replace")}
    later = {}
    for m in moves:
        if m.get("id") and m.get("move") != "held":
            later.setdefault(m["id"], []).append(m)
    for m in moves:
        if m.get("move") not in ("put", "held") or (m.get("move") == "held" and m.get("held") == "next"):
            continue   # a held --next is the live job's own next step: the same job, judged by its job's trail
        i, j = m.get("id"), m.get("job_id")
        legacy = not j or j == i
        if i in now_ids or i in dep_ids or i in dropped or (not legacy and (j in now_jobs or j in dep_jobs)):
            continue
        # a held replacement became an entry once its run settled: a line of its id, carrying the job it took
        if m.get("move") == "held" and any(x.get("job_id") in now_jobs | dep_jobs for x in later.get(i, []) if x.get("job_id")):
            continue
        add(finding("N3", m, "put (%s) and gone with no departure in the log" % (m.get("kind") or "build"),
                    m.get("uid") or (m.get("key"), i, m.get("at"))))


def leases_rise(moves: list, leases: dict, store: str, add) -> int:
    """N4: no two claims of one key carry one number, and leases.json holds no key below its claims. → claims read."""
    seen, top, n_claims = {}, {}, 0
    for c in moves:
        if c.get("move") != "claim" or not isinstance(c.get("n"), int):
            continue
        n_claims += 1
        k, n = c.get("key"), c["n"]
        if (k, n) in seen:
            add(finding("N4", c, "lease number %d of this key handed out twice (first at %s on %s)"
                        % (n, seen[(k, n)].get("at"), seen[(k, n)].get("host")), k, n))
        else:
            seen[(k, n)] = c
        top[k] = max(top.get(k, 0), n)
    for k, v in (leases or {}).items():
        n = v.get("n") if isinstance(v, dict) else None
        if isinstance(n, int) and top.get(store + ":" + k, 0) > n:
            add(finding("N4", {"key": store + ":" + k, "at": v.get("at")}, "leases.json holds %d, below the %d its "
                        "claims in the log reached" % (n, top[store + ":" + k]), "file", k, n))
    return n_claims


def starts_end(moves: list, add) -> None:
    """N5: no branch has two starts with no end between them. A run is ended by any later line of its entry whose
    state is not running (its word, a settle, a requeue, a claim) or by its departure; a start while another stands is
    the finding, named on the second start. A branch is its queue key (`store:repo--topic`), which every line carries
    and which names its repo: branch names repeat across repos by design (AGENTS.md's trap), and a start line names no
    branch (round 1 of S6's build review: a bucket by the put's repo word missed a start whose put left the window).
    Lines are in whole seconds and each host's in its own order, so a run's end in the second of the next start counts
    as before it, wherever the log put it (the fix round of S6's build review: one host departs, another claims and
    starts, all at one `at`)."""
    def ends(m):
        return m.get("move") != "start" and (m.get("move") == "depart" or m.get("state") != "running")
    ended = {}   # entry id -> [(its place in the log, the second)] of its ends
    for n, m in enumerate(moves):
        if m.get("id") and ends(m):
            ended.setdefault(m["id"], []).append((n, m.get("at")))
    running, where = {}, {}   # queue key -> {entry id: (its start's place, the start line)}; entry id -> queue key
    for n, m in enumerate(moves):
        i = m.get("id")
        if not i:
            continue
        if m.get("move") == "start":
            b = m.get("key")
            cur = running.setdefault(b, {})
            for oi, (sn, st) in cur.items():
                if any(en > sn and at == m.get("at") for en, at in ended.get(oi, ())):
                    continue   # it ended in this second, after its own start: a hand-off, its lines in another order
                add(finding("N5", m, "started while %s's run of this branch (entry %s, started %s) had not ended"
                            % (st.get("host") or "?", str(oi)[:8], st.get("at")), m.get("uid") or (b, i, m.get("at"))))
            cur[i] = (n, m)
            where[i] = b
        elif i in where and ends(m):
            running.get(where.pop(i), {}).pop(i, None)


def log_whole(moves: list, removals: list, entries: dict, store: str, add, floor: int = 0, any_lines: bool = False) -> None:
    """cut: the removal log's departures each have their line in the moves log, judged from the log's first line on
    (an empty log, all of them: both live LOG_DAYS and REMOVALS_TTL, and any write's log holds its own line); and a
    store whose entries stand holds some log (any line at all, before the floor too: a quiet store keeps its old
    lines on the ref, round 2 of S6's build review)."""
    first = max((moves[0].get("at") or 0) if moves else 0, floor)
    have = {(d.get("key"), d.get("id"), d.get("action")) for d in moves if d.get("move") == "depart"}
    for r in removals or ():
        if int(r.get("at") or 0) < first or r.get("action") not in ("removed", "replaced", "tombstoned"):
            continue
        if (r.get("key"), r.get("id"), r.get("action")) not in have:
            add(finding("cut", r, "the removal log holds this %s; the moves log has no line of it (an older writer's "
                        "commit cut the log, or its writer's own log did not build)" % r.get("action"),
                        r.get("key"), r.get("id"), r.get("action"), r.get("at")))
    if not any_lines and entries:
        # its identity the entries that stand: a cut that recurs over others is said again
        add(finding("cut", {"key": store}, "the moves log is empty while the store holds %d entr%s"
                    % (len(entries), "y" if len(entries) == 1 else "ies"), store, "empty",
                    *sorted(str(e.get("id")) for e in entries.values())))


AT_MAX = 2 ** 33   # an epoch past this is no time a writer made (and past some platforms' time_t)


def well_formed(row: object) -> bool:
    if not isinstance(row, dict) or not all(row.get(f) is None or isinstance(row.get(f), str) for f in TEXT):
        return False
    p = row.get("proof")
    if isinstance(p, dict) and not (p.get("road") is None or isinstance(p.get("road"), str)):
        return False   # a proof's road is a departure's label: one that is no text is a foreign line (fix round)
    at = row.get("at")
    return at is None or (isinstance(at, int) and not isinstance(at, bool) and 0 <= at < AT_MAX)


def judge(moves: list, removals: list = (), entries: "dict | None" = None, leases: "dict | None" = None,
          store: str = "fleet", floor: int = 0) -> tuple:
    """(findings, counts) for one store: MOVES, its moves log's lines oldest first (dispatch-queue's ref_moves, keys
    `store:key`); REMOVALS, its removal log's rows; ENTRIES, {key: entry} now (keys bare); LEASES, leases.json's rows
    (keys bare); FLOOR, the epoch from which every writer still keeps its lines (older ones are not judged). Counts say
    what was judged: departures by label, puts, claims, starts, malformed lines and legacy findings."""
    foreign = {k: e for k, e in (entries or {}).items() if not (isinstance(e, dict) and well_formed(e))}
    entries = {k: e for k, e in (entries or {}).items() if k not in foreign}
    # a malformed entry is counted and judged no further, but it stands: its put is no N3 (round 1 of the fix round)
    traced = dict(entries, **{"\0foreign:%s" % k: {f: e.get(f) for f in ("id", "job_id") if isinstance(e.get(f), str)}
                              for k, e in foreign.items() if isinstance(e, dict)})
    rows = [m for m in moves if isinstance(m, dict)]
    moves = [m for m in rows if well_formed(m) and int(m.get("at") or 0) >= floor]
    malformed = sum(1 for m in rows if not well_formed(m)) + len(foreign)
    removals = [r for r in removals or () if well_formed(r) and int(r.get("at") or 0) >= floor]
    out, labels, fids = [], {}, set()
    repo_of, key_repos = {}, {}   # entry id -> its repo; queue key -> every repo its lines name
    for r in list(moves) + list(removals) + [dict(e, key=store + ":" + k) for k, e in entries.items()]:
        if r.get("repo"):
            if r.get("id"):
                repo_of.setdefault(r["id"], r["repo"])
            if r.get("key"):
                key_repos.setdefault(r["key"], set()).add(r["repo"])

    def add(f):
        if f["fid"] not in fids:
            fids.add(f["fid"])
            # by its own id, else its key where every line of the key names one repo: never another row's (a finding
            # with no id must not borrow one, nor a key two repos' lines share: the fix round of S6's build review)
            by_key = key_repos.get(f["key"]) if f.get("key") else None
            f["repo"] = (repo_of.get(f["id"]) if f.get("id") else None) or \
                (next(iter(by_key)) if by_key and len(by_key) == 1 else None)
            out.append(f)
    departs = departures(moves, add, labels)
    puts_traced(moves, departs, traced, add)
    n_claims = leases_rise(moves, leases or {}, store, add)
    starts_end(moves, add)
    log_whole(moves, removals, entries, store, add, floor, any_lines=any(well_formed(m) for m in rows))
    return out, {"departures": labels, "puts": sum(1 for m in moves if m.get("move") == "put"), "claims": n_claims,
                 "starts": sum(1 for m in moves if m.get("move") == "start"), "malformed": malformed,
                 "legacy": sum(1 for f in out if f.get("legacy"))}

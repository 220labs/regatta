"""The queue's park pass (docs/park-wakes-redo-2026-12-22.md): what each parked job would do next, and why it stays.

dispatch-queue loads it and hands itself in as Q. Four parts. The reader, `lift --cleared --dry-run` (S3): every park in
the stores this host reaches, with holdcode's row for it (`describe`). It takes committed entries only: an outbox
prediction or a last fetch proves nothing, so a store that does not answer is named as unread, never shown from a copy. It
writes no queue entry, card, stand or cached judgement and sends nothing; an ask's proof may read the account's plan anew
(the core's `plan.json`, over the network, once an hour at most), and a missing brief's reads origin's branch and the intent
published for it (`refs/build-intent/<branch>`), whose objects it may fetch with no ref moved; a stopped service's reads origin's
branch too, and GitHub's pull requests of it or this host's own routing publication (S10). One parked job's ask to its scope's skipper (S6,
`tell_skipper`), which the pass alone calls, under its own reservation (S7, `ask_skipper`). The conditional operation a
pass commits (S4), whose `carry` runs at every put over a ledger job. And the pass (S5, last): the sweep's and
`lift --cleared`'s one selection, under one switch, brake, time bound and cap. It moves the rows HANDLERS names:
the parks no machine can move, whose skipper is asked, kind-3 transient service parks (S10), a queued job behind a branch
proved dead, whose skipper is asked for a redo of that branch, once a dead one, the wait kept (S18), and a build with no brief
(S11), woken once origin's branch holds one and ended at 14 days, two days after a notice no host's word stands against, where
nothing could bring one back. It cards every row but the owner's and built work once it is past its deadline (S27), asking its
skipper first where this host can reach them (S24) and holding the card for `wait_max` more at most while an ask that told
nobody may be made again (S28), with cards outside that cap; an owner's park its settlement left uncarded it cards at once
(S25). Each later step adds its own.
Every text an entry carries is scanned (holdcode.park_why) before it is printed; describe's own words are the table's.
"""
from __future__ import annotations

import contextlib
import copy
import fcntl
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.parse
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterator, NamedTuple, Optional

from park_words import QUEUE_WORD as QUEUE_WORD  # retained for readers of the park pass
from park_words import WITHHELD, _deadline, _stays, _when, scanner, store_said

JOB_ID = re.compile(r"[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")   # the queue's own: it names nothing, scan or none
ENDED_ROADS = ("cancelled", "superseded")   # a done job's proof that is no landing
HOME_KEY = "wharf-runs/queue-repo"   # dispatch-queue's home() reads it


def snapshots(q: Any, registry: tuple, say: Any) -> "tuple[list, list]":
    """([(store, its committed entries)], [{what, why} for each store that did not read]), both by REGISTRY's one read."""
    reg, torn = {} if registry[1] else (registry[0] or {}), registry[1]
    read, unread, found, shared = [], [], [], {}

    def failed(what: str, x: Exception) -> None:
        unread.append({"what": what, "why": say("%s: %s" % (type(x).__name__, x))})

    try:
        folder = q.cache() / "queue-local"
        with contextlib.suppress(FileNotFoundError):   # none here. Any other error is raised: Python 3.14's is_dir() hides it
            for name in os.listdir(folder):
                with contextlib.suppress(FileNotFoundError):   # gone since, or a link to nothing: no store
                    os.stat(folder / name)
        found += q.local_stores()
    except Exception as x:   # noqa: BLE001  # cq: broad-except this host's folders fail alone, the rest still listed
        failed("local=*", x)
    # read host-local stores before shared ones so a concurrent migrate_local (put shared, then remove local) is never missed
    lines, why = q.common.config_read(HOME_KEY)   # one read: a key that reads again a moment later would hide the store unsaid
    url = q.home_of(lines)
    if url:
        found.append(q.Fleet(url))
    elif why:   # no home, or one that does not read: only the second hides parks
        unread.append({"what": "fleet", "why": "the queue home's key (%s) does not read" % HOME_KEY})
    try:
        shared = q.scope_stores(reg)
        found += [st for st, _ in shared.values() if st is not None]
    except Exception as x:   # noqa: BLE001  # cq: broad-except the scopes' stores fail alone, the rest still listed
        failed("scope=*", x)
    for s in found:
        try:
            if not isinstance(s, q.Fleet):
                os.scandir(s.dir).close()   # a host's own folder that does not list globs as empty
            read.append((s, s.entries()))
        except Exception as x:   # noqa: BLE001  # cq: broad-except one store that fails is named, never the listing's end
            failed(store_said(q, s, say, registry), x)
    scopes = q.common.confidential_scopes(reg=reg)
    unread += [{"what": "scope=" + q.scope_hex(n), "why": "its shared store is configured, and this host does not reach it"}
               for n, (st, _) in shared.items() if st is None and scopes[n].get("queue_repo") is not None]
    if torn:
        unread.append({"what": "scope=*", "why": q.UNREAD_WHY + "; every text is withheld"})
    return read, unread


def _real(repo: object) -> str:
    return os.path.realpath(str(repo))


def _ended_road(q: Any, p: dict) -> str:
    """The road by which job P is done, "" while it is not. A cancelled finish's tombstone carries no proof (departure_proof)."""
    if q.ledger_state(p) != q.DONE:
        return ""
    return "cancelled" if p.get("state") == "ended" else str(q._as_dict(p.get("proof")).get("road") or "")


def _may_run(q: Any, p: dict, t: float, prepo: str = "", branch: str = "", lm: Any = None) -> str:
    """Why done job P's cancelled run may still push, "" when it cannot: seen within retire's floor (done_hold's rule), never
    dated, confirmed live on this host for exact (repo, branch), or this host's run records do not read (fail closed; a
    torn one last written before P's claim is no record of that run). A cancel drops the claim's time from P, and its attempt keeps it."""
    live, unread = "its cancelled run may still be live", "this host's run records do not read"
    seen = max(q._num(p.get("seen_at")), q._num(p.get("claimed_at")))
    if p.get("running_on") and (not seen or t - seen < q.queue_limit("wharf-runs/retire-floor")):
        return live
    if p.get("running_on") and prepo and branch and str(p["running_on"]).lower() == q.host_name().lower():
        try:
            lm = lm or q.landed_mod()
            prepo_real = _real(prepo)
            matched = []
            since = q._num(p.get("claimed_at")) or max([q._num(a.get("at")) for a in q.history_of(p)
                                                        if str(a.get("host") or "").lower() == q.host_name().lower()], default=0)
            for r in q.records(strict=True, since=since or None):
                if not r.get("session") or r.get("ended"):
                    continue
                rb = r.get("branch")
                if not isinstance(rb, str):
                    if not q.rec_alive(r):
                        continue
                    return unread   # a live run's, of no branch it says: fail closed
                if rb != branch:
                    continue
                if _real(_entry_repo(q, lm, r.get("repo"))) == prepo_real:
                    matched.append(dict(r, repo=prepo_real))
            if matched and q.branch_live_here(q.key_of(prepo_real, branch), matched):
                return live
        except Exception:   # noqa: BLE001  # cq: broad-except unreadable run records or probe error fail closed
            return unread
    return ""


def _read_after_seen(q: Any) -> "tuple[Optional[dict], str]":
    """Read after-seen.json strictly: absent is {}, any read, parse or shape error is unread."""
    p = q.qdir() / "after-seen.json"
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, ""
    except (OSError, UnicodeError) as x:
        return None, "after-seen.json does not read (%s)" % type(x).__name__
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as x:
        return None, "after-seen.json does not read (%s)" % type(x).__name__
    if not isinstance(data, dict):
        return None, "after-seen.json does not read (not an object)"
    return data, ""


def _entry_repo(q: Any, lm: Any, raw: object) -> str:
    """Resolve an entry's repo field strictly: non-string, empty or NUL raises ValueError."""
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise ValueError("entry repo does not read")
    p = q.repo_path(raw)
    return str(lm.after_here(p) if raw.startswith("/") else p)


def _scope_stores_unread(q: Any, prepo: str, read: list, at: Any, reg: "Optional[dict]") -> str:
    """Why PREPO's confidential scope may hold unseen predecessor entries on another host, or ''."""
    if at is None or not isinstance(reg, dict):
        return ""
    try:
        ps, split = at.target(prepo)
    except Exception as x:   # noqa: BLE001  # cq: broad-except a scope lookup crash is unknown, never clear
        return "its scope check failed (%s)" % type(x).__name__
    if split:
        return split
    if not ps:
        return ""
    scopes, me = q.common.confidential_scopes(reg=reg), q.host_name().lower()
    for n in ps:
        sc = scopes.get(n)
        if not isinstance(sc, dict):
            continue
        if sc.get("queue_repo") is None:
            berths = {b.strip().lower() for b in (sc.get("berths") or []) if isinstance(b, str) and b.strip()}
            if berths != {me}:
                return "its scope has no shared queue store, so other hosts' folders are not read"
        elif not any(isinstance(st, q.Scope) and getattr(st, "scope", None) == n for st, _ in read):
            return "its scope's shared store was not read"
    return ""


def _dead(q: Any, lab: str, jobs: list) -> dict:
    """The dead dependency LAB, whose every job JOBS ended: `gen`, a digest of its newest end, whatever order the stores were
    read in, and `end`, when that was. An older end beside it leaves the ledger by its own age, and is no new death to tell."""
    ends = [[q._whole(p.get("done_at") or p.get("ended_at")), q._whole(p.get("lease_n")), str(p.get("job_id") or p.get("id") or ""),
             str(p.get("id") or ""), _ended_road(q, p)] for p in jobs]
    last = max(ends)
    return {"after": lab, "gen": hashlib.sha256(json.dumps(last).encode()).hexdigest()[:16], "end": last[0]}


def _merged_redo(q: Any, lm: Any, branch: str, prepo: str) -> str:
    """The merged redo of dead BRANCH, "" for none (dispatch-queue's `after_redo`, as the after-gone card asks it): no redo is
    owed then, and a card filed after it merged says so (one already standing is not reworded). Its judge probes here, so the listing still keeps no judgement."""
    look = SimpleNamespace(**dict(vars(lm), judge=lambda repo, b, **_: lm.judge(repo, b, github=True, probe=True)))
    return q.after_redo(branch, prepo, look) or ""


def ended_unlanded(q: Any, s: Any, k: str, e: dict, read: list, at: Any, t: float,
                   deps: "Optional[dict]" = None, reg: "Optional[dict]" = None,
                   due: "Optional[Callable[[dict], bool]]" = None, judged: "Optional[dict]" = None) -> "tuple[list, list, list]":
    """(proved, untold, torn): E's predecessors whose job ended and whose work is proved not on main, those whose job ended
    where that could not be told, and each entry of such a branch that does not read, (its place in READ, its key, why). Both proofs are needed (R12): every committed entry of that repo and branch is done by a
    road that is no landing, and landed.judge finds its work off main, from the sightings and the landings this host's after_holds kept
    (after-seen.json, read strictly), as the claim judges it. K: E's key. AT: after_fence_reader's resolver. When DEPS is
    a dict, each proved label's `_dead` is written there. DUE: asked of each dead dependency before the probe, which goes to
    origin and GitHub: one it says no to is passed over, named nowhere. JUDGED: probes made before ({what was asked: its
    answer}), used as they stand; each one made now is added. A branch whose redo has merged is untold, with that said."""
    proved, untold, torn = [], [], []
    kept, kept_why = _read_after_seen(q)
    lm = q.landed_mod()
    own = _entry_repo(q, lm, e.get("repo"))
    if q.after_fence(own, s, bool(e.get("confined") or e.get("spawn")), at):
        return [], [], []   # successor's own repo is a confidential scope's in a non-matching store (or unreadable registry)
    for a in e["after"] if isinstance(e["after"], list) else []:
        if not isinstance(a, dict) or not q.BRANCH_OK.fullmatch(str(a.get("branch") or "")):
            continue
        if "repo" in a and a["repo"] is not None and not isinstance(a["repo"], str):
            untold.append("%s: its repo word does not read" % a["branch"])
            continue
        lab, prepo = q.after_label(a), own
        if a.get("repo"):
            if not lm.after_word(lab):
                untold.append("%s: its repo word does not read" % lab)
                continue
            prepo = lm.after_repo(lab, own)
        if q.after_fence(prepo, s, bool(e.get("confined") or e.get("spawn")), at):
            continue   # another scope's repo (or unreadable registry): neither probed nor named here
        jobs, bad, nameless, prepo_real = [], [], False, _real(prepo)
        for i, (_, entries) in enumerate(read):
            for pk, p in entries.items():
                if not isinstance(p, dict) or p.get("branch") is not None and not isinstance(p.get("branch"), str):
                    bad.append((i, pk, "TypeError"))
                    nameless = True
                    continue
                if p.get("branch") != a["branch"]:
                    continue
                try:
                    if _real(_entry_repo(q, lm, p.get("repo"))) == prepo_real:
                        jobs.append(p)
                except Exception as x:   # noqa: BLE001  # cq: broad-except a torn entry is named itself, never its successor
                    bad.append((i, pk, type(x).__name__))
        torn += bad
        if not all(_ended_road(q, p) in ENDED_ROADS for p in jobs):
            continue   # it has not ended, whatever else does not read
        scope_why = _scope_stores_unread(q, prepo, read, at, reg)
        if scope_why or bad:   # a bad one may be a newer run of the branch
            untold.append("%s: %s" % (lab, scope_why or ("an entry whose branch does not read is in the way" if nameless
                                                          else "an entry of that branch does not read")))
            continue
        if not jobs:
            continue
        if kept is None:
            untold.append("%s: %s" % (lab, kept_why))
            continue
        qid = "%s:%s" % (s.name, k)
        land_keys = ["landed %s %s" % (e["id"], lab)] if e.get("id") else ["landed %s %s" % (qid, lab), "landed %s %s" % (k, lab)]
        if any(kept.get(lk) for lk in land_keys):
            continue
        live = next(filter(None, (_may_run(q, p, t, prepo, a["branch"], lm) for p in jobs)), "")
        if live:
            untold.append("%s: %s" % (lab, live))
            continue
        seen_sha, fork_sha = a.get("seen") or "", a.get("fork") or ""
        if not isinstance(seen_sha, str) or not isinstance(fork_sha, str):
            untold.append("%s: its sighting does not read" % lab)
            continue
        sights = [{"sha": seen_sha, "fork": fork_sha}] if a.get("work") and seen_sha else []
        later = kept.get("%s %s" % (a.get("repo") or e.get("repo"), a["branch"]))
        if later is not None:
            if not isinstance(later, list) or not all(isinstance(x, dict) and isinstance(x.get("sha"), str) and x["sha"] for x in later):
                untold.append("%s: its saved sightings in after-seen.json do not read" % lab)
                continue
            sights += later
        dep = _dead(q, lab, jobs)
        if due is not None and not due(dep):
            continue
        asked = hashlib.sha256(json.dumps([prepo_real, a["branch"], dep["gen"], sights, seen_sha]).encode()).hexdigest()[:16]
        was = (judged or {}).get(asked)
        try:
            v, why = (was["v"], was["why"]) if was else lm.judge(prepo, a["branch"], sights, seen_sha, github=True, probe=True)[:2]
        except Exception as x:   # noqa: BLE001  # cq: broad-except the reader's crash is could-not-tell, never a proof
            v, why = "unknown", "the landed reader failed (%s)" % type(x).__name__
        if v in ("gone", "waiting") and not was:
            redo = _merged_redo(q, lm, a["branch"], prepo)
            v, why = ("redone", "its redo %s merged" % redo) if redo else (v, why)
        if judged is not None and not was:
            judged[asked] = {"at": t, "v": v, "why": why}
        if v in ("gone", "waiting"):   # the probe says neither of a branch never seen on origin
            if lab not in proved:
                proved.append(lab)
            if isinstance(deps, dict):
                deps[lab] = dep
        elif v != "landed":
            untold.append("%s: %s" % (lab, why))
    return proved, untold, torn


SETTLES = ("landed", "pr-closed")   # rows that end by themselves: neither a redo nor a landing is offered


def described(q: Any, e: dict, park: "dict | None", asked: bool = False, s: Any = None) -> "dict | None":
    """holdcode's word on E's PARK, and its skipper's to answer once the pass's own tries for it are spent (R4): no wake or
    start of this code is left at this commit, whatever its row says. ASKED, the words of an ask: a machine's row is asked
    about only once overdue (`ask_due`), or immediately for an incompatible policy fallback (`policy_ask_due`), so its own
    move is not what the skipper is offered."""
    hc, on = q.hold_mod(), mark(q, e)
    d, is_spent, limit = hc.describe(e, park), False, TRIES
    if d and isinstance(park, dict) and park.get("code") in hc.REMEDY and (e.get("remedy") or not hc.REMEDY_READY):
        d = dict(d, actor=hc.LAUNCHER, handler="remedy_turn",
                 blocked="its active remedy remains its launcher's" if e.get("remedy") else hc.REMEDY_WAIT)
    if d and on:
        limit = _tries_max(d["row"])
        tip = tries_tip(q, e, d["row"])
        with contextlib.suppress(LookupError, TypeError, ValueError, AttributeError):   # a spend that does not read is not spent
            is_spent = spent(e, "tries", _tries_code(d["row"], on["code"]), tip)["n"] >= limit
    if is_spent:
        d = hc.describe(e, park, spent=True)
        if limit == 1:
            d["blocked"] = d["blocked"].replace(hc.TRIES_SPENT, "its one Claude fallback turn is spent")
    worn = _worn(q, e, "wake") if d and on and not is_spent and d["row"] == "transient" and d["actor"] == hc.SWEEP_ACT else ""
    if worn:   # no wake of it is taken again
        d = hc.describe(e, park, spent=True)
        d["blocked"] = d["blocked"].replace(hc.TRIES_SPENT, worn)
    if d and on and d["actor"] not in (hc.OWNER, hc.SKIPPER) and d["deadline"] is not None:
        if asked:
            if d["row"] in POLICY_ROWS:
                verdict, pwhy, _ = _policy_judge(q, s, "", e, entries=_SNAP.get(id(s)), writes_only=not q.claims_here(), dry=True)
                if verdict == "ask":
                    pin_bad = pwhy.startswith("pinned to ")
                    return {**d, **hc.asked_of(e),
                            "blocked": "its Claude fallback cannot run under its pin" if pin_bad else "its Claude fallback cannot run as put",
                            "move": ("read its branch first: a finished build there wants its landing. With none, offer the scope's "
                                     "skipper a put or redo from main without the incompatible pin") if pin_bad else hc._READ}
            late = "it is past its %d h bound and its own move has not come" % (d["deadline"] // 3600)
            own, d = d, dict(d, blocked=late, **hc.asked_of(e))
            if d["row"] in SETTLES:
                d["move"] = "read why the queue has not settled it: nothing is to be built or landed again"
            elif d["row"] == "tip-held":   # not landed, and only another tip or a person moves it
                d.update(proof=own["proof"], move="read the refusal: this tip is not landed, and it moves by a new commit on its "
                                                  "branch or a person's /finish there")
            elif e.get("kind") != q.FINISH:
                d["move"] = hc._READ   # a machine's build row may have its finished work on its branch
            if isinstance(park, dict) and park.get("by_evidence") is True:   # queue_blame's breaker may still free it, at any age
                d.update(proof=own["proof"], blocked=late + "; " + own["blocked"],
                         move=d["move"] + "; only once that breaker can free it no more, or the job may run twice")
    return d


def row(q: Any, store: str, k: str, e: dict, say: Any, t: float, after: "list | None" = None, asked: bool = False, s: Any = None) -> dict:
    """One park as the listing says it; AFTER: a queued E's predecessors, proved ended unlanded (no park of its own).
    ASKED: as an ask says it (`described`)."""
    hc = q.hold_mod()
    park = None if after else q.park_of(e)
    d = described(q, e, park, asked, s=s)
    park = park if isinstance(park, dict) else {}
    at = q._num(e.get("queued_at") if after else park.get("at") or (e.get("relayed_at") if e.get("state") == q.RELAYED else 0))
    owner, job = d["actor"] == hc.OWNER, str(e.get("job_id") or e.get("id") or "")
    return {"store": store, "key": say(k), "branch": say(e.get("branch")),
            "job": job if JOB_ID.fullmatch(job) else say(job),
            "entry": "finish" if e.get("kind") == q.FINISH else "build", "lease": q._num(e.get("lease_n")), "at": at,
            "host": "" if after else say(q.land_park_host(e)), "code": say(d["code"]) or d["row"], "row": d["row"], "kind": d["kind"],
            "actor": d["actor"], "handler": "" if owner else d["handler"], "built": d["deadline"] is None, "cause": d["cause"],
            "said": say("waits on " + ", ".join(after) if after else park.get("why") or park.get("reason")),
            "proof": d["proof"], "move": d["move"], "stays": _stays(q, e, park, d, owner), "deadline": _deadline(d, at, t),
            "owner_need": d["move"] if owner else "", "proposal": "", "next": 0}   # the pass's own word: survey, by `propose`


def survey(q: Any, t: float, held: str = "") -> dict:
    """Every park of every store that read, oldest first (a blocked successor by its queue time), and what did not read. A
    row the pass has a proof for, or an overdue one it would ask about, says what it would do now, all of them, whatever its cap. HELD, the brake's word: nothing is probed."""
    registry = q.common.read_registry()   # once: the stores, the scan and the fence judge by the same words
    say = scanner(q, registry)
    read, unread = snapshots(q, registry, say)
    reg = None if registry[1] else (registry[0] or {})
    at = None if registry[1] else q.common.scope_resolver(reg)
    h, wo = q.host_name(), _writes_only(q)
    rows, notes, whole, unjudged, asked = [], [], not unread, 0, []   # an unread store may hold a predecessor's newer run
    stores, until = [store_said(q, s, say, registry) for s, _ in read], time.monotonic() + PASS_BUDGET
    for store, (s, entries) in zip(stores, read):
        for k, e in entries.items():
            try:
                if q.ledger_state(e) == q.PARKED:
                    rows.append(row(q, store, k, e, say, t))
                    if e.get("state") == q.PARKED:
                        if wo:
                            if e.get("kind") != q.FINISH and rows[-1]["row"] in POLICY_ROWS and _mine(q, rows[-1]) and _pin_of(e) == h and not _fenced_off(q, s, e, reg or {}):
                                asked.append((rows[-1], s, k, e, None))
                        elif rows[-1]["row"] in HANDLERS and _mine(q, rows[-1]) or is_overdue(q, e, t):
                            asked.append((rows[-1], s, k, e, None))
                elif e.get("state") != "queued" or not e.get("after") or q._num(e.get("after_clear_at")):
                    continue   # the stamp: every predecessor was proved landed, and is judged no more
                elif not whole or held or time.monotonic() >= until:
                    unjudged += 1
                else:
                    dead: dict = {}
                    proved, untold, torn = ended_unlanded(q, s, k, e, read, at, t, dead, reg)
                    for i, pk, why in torn:
                        bad = {"what": "%s:%s" % (stores[i], say(pk)), "why": "this entry does not read (%s)" % why}
                        unread += [bad] if bad not in unread else []
                    if proved:
                        rows.append(row(q, store, k, e, say, t, after=proved))
                        deps = [dead[lab] for lab in sorted(dead)]
                        if deps and not wo and "after" in HANDLERS and _mine(q, rows[-1]):
                            asked.append((rows[-1], s, k, e, deps))
                    notes += ["%s waits on another branch, and whether that ended unlanded could not be told: %s" % (
                        "%s:%s" % (store, say(k)), say(x)) for x in untold]
            except Exception as x:   # noqa: BLE001  # cq: broad-except one malformed entry is named, never the listing's end
                unread.append({"what": "%s:%s" % (store, say(k)), "why": "this entry does not read (%s)" % type(x).__name__})
    if unjudged:
        notes.append("%d queued jobs wait on another branch; whether it ended unlanded %s" % (
            unjudged, "is not asked while " + held if held else "was not asked, this listing's time was spent" if whole else "needs every store read"))
    rows.sort(key=lambda r: (r["at"], r["store"], r["key"]))
    held = held or ("the scope registry does not read" if registry[1] else "")   # as the pass: no scope's fence can be judged
    for r, s, k, e, deps in sorted(asked, key=lambda x: (x[0]["at"], x[0]["store"], x[0]["key"])):
        if held or time.monotonic() >= until:
            r["stays"] = "its proof was not asked: " + (held or "this listing's time for proofs was spent")
            continue
        try:
            op, why, r["next"] = _proposed(q, s, k, mended(q, e, k, read)[0], read, until, t, writes_only=wo, dry=True, deps=deps)
        except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except one failed proof is said on its own row
            op, why = None, "its proof failed (%s)" % type(x).__name__
        r["proposal"] = "%s: %s" % (op["act"], say(op["why"])) if op else ""
        r["stays"] = "this listing moves nothing" if op else say(why) or r["stays"]
    return {"parks": rows, "stores": stores, "notes": notes, "partial": bool(unread), "unread": unread, "held": held,
            "unjudged": unjudged}


# ---- the ask (S6): one parked job (or queued dead-dependency wait, S18) told to its scope's own skipper --------------
def request_id(e: dict, dep: "Optional[dict]" = None) -> str:
    """One id per park or dead-dependency wait, the same for every host and try, never the reservation a try is made under.
    A wait's names what is asked, a redo of DEP for E's branch, and neither E's job nor its lease: a move between stores may
    change both after an ask that failed here and yet arrived, and the skipper drops a repeat by this id alone."""
    if dep is not None:
        said = ["after", os.path.basename(str(e.get("repo") or "").rstrip("/")), e.get("branch"), dep]
        return hashlib.sha256(json.dumps(said, sort_keys=True).encode()).hexdigest()[:16]
    p = e["park"]
    said = [e.get("job_id") or e.get("id"), e.get("branch"), e.get("lease_n"), e.get("park_gen"), p.get("at"), p.get("code"),
            p.get("tip") or e.get("tip")]
    return hashlib.sha256(json.dumps(said).encode()).hexdigest()[:16]


def _mode(q: Any, e: dict) -> str:
    """`ask relay`'s own field for the mode E was put in, the most careful of its carriers, "" where none reads."""
    env = e["env"] if isinstance(e.get("env"), dict) else {}
    said = [e.get("mode"), env.get("DISPATCH_MODE")] + [v for f, v in q.arg_items(e.get("args")) if f == "--mode"]
    mode = min((m for m in said if m in q.MODE_RANK), key=q.MODE_RANK.get, default="")
    return " — mode: %s%s" % (mode, " (nobody answers but the owner: card it)" if mode == "ask" else "") if mode else ""


def ask_text(q: Any, store: str, k: str, e: dict, say: Any, on: str = "", dep: "Optional[dict]" = None,
             s: Any = None) -> str:
    """`ask relay`'s ASK line for parked E or queued E behind dead DEP: what the listing's table says of it, and why
    it stays. The run's own sentence never goes out, only that the listing shows it: which repos are guarded is each
    host's own list, and the line leaves the machine. No clock is read, and no value of E's can pass for a field. ON: the one host whose listing shows it."""
    def plain(v: object) -> str:
        return say(v).replace("\u2014", "-").replace("\u2013", "-")
    after = [dep["after"]] if dep else None
    r = row(q, store, k, e, plain, 0, after=after, asked=not after, s=s)
    ref = "queue:%s:%s" % (store, r["key"])
    topic = q.topic_of(e.get("branch") or "")
    task = " --task " + shlex.quote(topic) if topic and plain(topic) == topic else ""
    when = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(r["at"])) if r["at"] else "an unrecorded time"
    where = " on " + plain(on) if on else ""
    if after:
        return ("ASK %s %s — a queued %s waits on a dead dependency for its scope's skipper: %s — Reversible: unmarked — "
                "Recommended: %s%s — doc: %s — from: the queue's park pass — evidence: code %s (row %s); branch %s; %s; "
                "job %s lease %d; queued at %s; it stays because %s; what would move it: %s — request: %s — reply: this "
                "line approves nothing and moves nothing: `dispatch-queue lift --cleared --dry-run`%s shows the wait and "
                "the dead dependency; write the redo of the dead branch as one item of your own D-list for the owner, "
                "never on that branch and keeping --after, and relay it: bin/ask relay <doc> <Dn>%s" % (
                    plain(os.path.basename(str(e.get("repo") or "").rstrip("/"))), ref, r["entry"], r["cause"], r["move"],
                    _mode(q, e), ref, r["code"], r["row"], r["branch"], r["said"], r["job"], r["lease"], when, r["stays"],
                    r["proof"], request_id(e, dep), where, task))
    tip = stop_tip(q, e)
    ends = [a for a in q.step_attempts(e) if a.get("cls") != "wait" and (a.get("outcome") == "failed" or a.get("cls") in q.STEP_COUNTED)]
    try:
        tcode = _tries_code(r["row"], str(e["park"].get("code") or "other"))
        tries = "%d" % spent(e, "tries", tcode, tries_tip(q, e, r["row"]))["n"]
    except (LookupError, TypeError, ValueError, AttributeError):   # a count alone: the ask still goes out
        tries = "an unread number of"
    saved = "; it holds work not yet taken in, which a redo would leave behind" if _unsaved(q, e) else ""
    return ("ASK %s %s — a parked %s waits for its scope's skipper: %s — Reversible: unmarked — Recommended: %s%s — doc: %s — "
            "from: the queue's park pass — evidence: code %s (row %s); branch %s; tip %s; job %s lease %d; parked at %s; its "
            "step failed %d times and the pass tried it %s times%s; it stays because %s; what would move it: %s — request: %s — "
            "reply: this line approves nothing and moves nothing: `dispatch-queue lift --cleared --dry-run`%s shows the park and the run's own words; write the remedy or a redo "
            "as one item of your own D-list for the owner, never on that branch, and relay it: bin/ask relay <doc> <Dn>%s" % (
                plain(os.path.basename(str(e.get("repo") or "").rstrip("/"))), ref, r["entry"], r["cause"], r["move"], _mode(q, e),
                ref, r["code"], r["row"], r["branch"], tip[:12] if re.fullmatch(r"[0-9a-f]{40}", tip) else "unread", r["job"],
                r["lease"], when, len(ends), tries, saved, r["stays"], r["proof"], request_id(e), where, task))


def _bound(ask: Any, e: dict) -> dict:
    """The skipper E's own put named, as relay()'s fields, with the scope it was marked for. Never this process's
    environment: a sweep inherits whoever started it."""
    env = e["env"] if isinstance(e.get("env"), dict) else {}
    named = {f: ask.helmlib.env(w, env) for f, w in (("manager", "skipper"), ("manager_host", "skipper_host"),
                                                     ("manager_account", "skipper_account"))}
    return dict(named, scope=env.get("DISPATCH_SKIPPER_SCOPE"), space=env.get("DISPATCH_PLAN_SPACE"))


def _fenced_off(q: Any, s: Any, e: dict, reg: dict) -> str:
    """Why E's words may reach no skipper, or "": an entry put from inside a confidential scope for another repo has none
    (dispatch's skipper_env), nor has one a confidential scope's own store holds for a repo that is not its own."""
    own = getattr(s, "scope", None)
    if e.get("confined") or e.get("spawn") or own == "_spawn":   # that folder's entries drop the word
        return "it was put from inside a confidential scope: no session is its skipper"
    try:
        repo = _entry_repo(q, q.landed_mod(), e.get("repo"))
    except ValueError:
        return "its repo does not read"
    if q.after_fence(repo, s, False, q.common.scope_resolver(reg)):
        return "its repo is a confidential scope's, and this store is not that scope's own"
    held = [n for n in q.common.confidential_scopes(reg=reg) if own in (n, q.scope_word(n))]
    if held and not any(q.common.scope_of_repo(repo, reg={"scopes": {n: reg["scopes"][n]}})[0] for n in held):
        return "a confidential scope's store holds it, and its repo is not that scope's"
    return ""


def _dep_fenced_off(q: Any, s: Any, e: dict, dep: dict, reg: dict) -> str:
    """Why dependency DEP may not be probed or named for E in store S, or ''."""
    at, lm = q.common.scope_resolver(reg), q.landed_mod()
    try:
        own = _entry_repo(q, lm, e.get("repo"))
    except ValueError:
        return "its repo does not read"
    confined = bool(e.get("confined") or e.get("spawn"))
    if q.after_fence(own, s, confined, at):
        return "its repo is a confidential scope's, and this store is not that scope's own"
    w = lm.after_word(dep["after"])
    if not w:
        return "its dependency does not read"
    prepo = lm.after_repo(dep["after"], own) if w[0] else own
    if q.after_fence(prepo, s, confined, at):
        return "its dependency's repo is a confidential scope's, and this store is not that scope's own"
    return ""


def _nameless(say: Any, dep: "Optional[dict]") -> str:
    """Why an ask about dead DEP could not name it, or "": its line would say to redo a branch and not which."""
    text = "waits on " + dep["after"] if dep is not None else ""   # as `row` says it
    return "" if say(text) == text else "the dead branch's name did not pass the scan, so an ask could not say which it is"


def tell_skipper(q: Any, s: Any, k: str, e: dict, dep: "Optional[dict]" = None) -> "tuple[bool | None, str]":
    """(delivered, why): parked E's (or queued E behind dead DEP's) proposal sent to the live skipper of its repo's one scope. Delivered is Talk's own
    `sent` (it took the message; whether the skipper's listener was up it does not say) and nothing else: no road that
    waits for a prompt or a model's tool call is tried, and a refusal, a timeout or a crash is not delivered. It reserves
    nothing, writes nothing on the queue and tries once: the caller (`ask_skipper`) holds the reservation before it and records
    what this returns. None for delivered: another host's try may still arrive, as the skipper E's put named is gone and this
    host has no road to the scope's yard, or nobody is live on that yard and the named one sits where this host cannot ask. Who hears it is judged by the one registry read the fence was."""
    try:
        registry = q.common.read_registry()
        if registry[1]:
            return False, "the scope registry does not read: no scope's skipper can be told"
        reg = registry[0] or {}
        say = scanner(q, registry)
        if dep is not None:
            if not wait_mark(q, e, dep):
                return False, "it is not waiting on that dead dependency"
            d = described(q, e, None)
        else:
            if q.ledger_state(e) != q.PARKED or not isinstance(e.get("park"), dict):
                return False, "it is not parked"
            d = described(q, e, e["park"])
        if d["actor"] == q.hold_mod().OWNER or d["deadline"] is None:
            return False, "it is the owner's" if d["deadline"] is not None else "it is built work"
        off = _fenced_off(q, s, e, reg) or (_dep_fenced_off(q, s, e, dep, reg) if dep is not None else "") or _nameless(say, dep)
        if off:
            return False, off
        repo = _entry_repo(q, q.landed_mod(), e.get("repo"))
        ask, why = q.helm_ask()
        if not ask:
            return False, say(why)
        named = _bound(ask, e)
        ctx, state = ask.asklib.scope_road(repo, named, reg)
        if not ctx:
            reach = getattr(ask.asklib, "bound_out_of_reach", None)
            another = ask.asklib.no_scope_road(repo, None, reg) or (
                isinstance(s, q.Fleet) and ask.asklib.NO_SKIPPER in str(state) and bool(reach and reach(repo, named, reg)))
            return None if another else False, say(state)
        text = ask_text(q, store_said(q, s, say, registry), k, e, say, "" if isinstance(s, q.Fleet) else q.host_name(), dep=dep, s=s)
        name, verdict, detail, tried = ask.asklib.relay(
            ctx, text, [n for n in ask.surfaces.row("ask.relay") if n == "talk"], resolved=(ctx, state))
        if (name, verdict) == ("talk", "sent"):
            return True, say(detail)
        return False, say("; ".join([str(detail)] + ["%s: %s" % x for x in tried]))
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except a peer's crash or exit is no delivery, never the pass's end
        return False, "the ask failed (%s)" % type(x).__name__


def _lines(r: dict, t: float) -> "list[str]":
    age = "%d h ago" % (max(0, t - r["at"]) // 3600) if r["at"] else "at an unrecorded time"
    by = " (%s)" % (r["handler"] or "no handler yet") if r["handler"] or not r["owner_need"] else ""
    return ["%s:%s  %s" % (r["store"], r["key"], r["branch"]),
            "    %s job %s lease %d, %s %s%s" % (r["entry"], r["job"][:8] if r["job"] != WITHHELD else r["job"], r["lease"],
                                                 "queued" if r["row"] == "after" else "built" if r["built"] else "parked", age,
                                                 " on " + r["host"] if r["host"] else ""),
            "    code %s (row %s, kind %d) · next: the %s%s" % (r["code"], r["row"], r["kind"], r["actor"], by),
            "    cause: %s%s" % (r["cause"], " · said: " + r["said"] if r["said"] else ""),
            "    proof it needs: " + r["proof"], "    then: " + r["move"]] + (
                ["    the pass would now: " + r["proposal"]] if r["proposal"] else []) + [
            "    stays: " + r["stays"] + ("; next try after " + _when(r["next"]) if r["next"] else ""),
            "    card by the plan: " + r["deadline"], "    owner: " + (r["owner_need"] or "nothing now")]


def listing(q: Any, as_json: bool = False) -> int:
    """`lift --cleared --dry-run`: the survey printed. 4 when any store or entry did not read, what did still shown."""
    t = q.now()
    got = dict(survey(q, t, brake(q)), mode=q.queue_limit(MODE))
    held = got["held"]   # what kept its proofs from being asked; stands(q): what would hold the pass alone
    got["held"] = held or (_stands_writes(q) if _writes_only(q) else stands(q))
    if as_json:
        print(json.dumps(got, sort_keys=True))
        return 4 if got["partial"] else 0
    for r in got["parks"]:
        print("\n".join(_lines(r, t)))
    built = sum(r["built"] for r in got["parks"])
    owner = sum(r["actor"] == q.hold_mod().OWNER and not r["built"] for r in got["parks"])
    blocked = sum(r["row"] == "after" for r in got["parks"])
    unjudged = got.get("unjudged") or 0
    print("%d parked (%d for the owner), %d queued behind a dead branch%s, %d built · read: %s · nothing was moved" % (
        len(got["parks"]) - built - blocked, owner, blocked,
        " (%d not judged)" % unjudged if unjudged else "",
        built, ", ".join(got["stores"]) or "no store"))
    print("the pass here: wharf-runs/redrive is %s%s" % (got["mode"], "; nothing was probed: " + held if held else "; it is held: " + got["held"] if got["held"] else ""))
    for n in got["notes"]:
        print("note: " + n)
    for x in got["unread"]:
        print("PARTIAL — not read: %s: %s" % (x["what"], x["why"]))
    return 4 if got["partial"] else 0


# ---- the conditional operation (S4): what a pass may commit to a parked job, and what the ledger refuses ------------
# An entry keeps `redrive`: `tries` (wakes and starts) and `relays` (sends), each {"<tip> <code>": {n, waits, at}}, and
# `held`, the one reservation of a start and of a send not yet closed. They ride with the job through a wake, a put over
# it, its next step and a migration. `redrive_receipt`, a send's proved delivery, is one park's and goes with it; a queued
# job's (S18) is {kind: "after", job, lease, items: {a dead dependency's `wait_key`: {park, rid, at}}}, kept through a put
# and a migration while the job waits and has not run (`carry_wait`, `same_wait`). A delivery spends that wait's `relays` too:
# they go wherever the job does, so one end of a branch is told once though a copy lost its receipt.
# `closed`, the last reservations let go (closed, settled or replaced): a copy of the job that still holds one of them does
# not bring it back in a merge. `last`, {park, result, at}: how the last closed send ended, and for which park, as the
# spend is a tip's and a code's and may be an earlier park's (S28). `card_or_ask` alone judges by it, never `_act`.
OP, TRIES, NO_TIP, CLOSED_KEEP, CARD_PENDING_TTL = "redrive", 3, "unknown", 16, 600
SEND_HOLD_TTL = CARD_PENDING_TTL   # 600 s: shields an in-flight send for another wait/park from eviction until closed or expired
BY = ("sweep", "tick")   # the pass's own word (R5), or the tug's; never a person's
SHA = re.compile(r"[0-9a-f]{40}")
NOT_DUE = "refused: not due before "
# holdcode's rows each act may take, every other refused. A row here is a kind an act fits, not a proof: its caller brings
# that, and S14 the one restart that G11, `failed` and `died` share
HANDBACK_ROWS = ("stuck-key", "pr-held", "hold-no-record", "store-unread", "apply-retry")
EXISTING_ROWS = ("ci", "merge-conflict", *HANDBACK_ROWS)
WAKE_ROWS = ("transient", "no-brief", "review-held", "scope-word", "policy", *EXISTING_ROWS)
POLICY_ROWS = ("scope-word", "policy")
POLICY_TRIES = 1   # R8: one claimable Claude fallback turn per job, code and proved tip
_SNAP: "dict[int, dict]" = {}   # store id -> committed entries snapshot during propose() / act()
_DRY: bool = False   # True during dry listing / dry mode so policy proofs leave zero side effects
_NO_ASK_YET = "its own move still stands, so nobody is asked"
KEEP = "keep"   # act: this host's word against an END another gave notice of (`_keep`); it spends no budget
END = "expire"   # act: a park whose row `expires`, proved to have no way on, is done as `superseded`; it spends no budget


def _tries_max(row: str) -> int:
    return POLICY_TRIES if row in POLICY_ROWS else TRIES


def _tries_code(row: str, code: str) -> str:
    """Bucket suffix for `redrive.tries`: keep checkpoint-hook `policy` distinct from generic `other` (`transient`)."""
    return row if row in POLICY_ROWS else code


def _pin_of(e: dict) -> str:
    """Hard pin host name on E, lower-cased, "" for unpinned or malformed."""
    pin = e.get("host")
    return pin.lower() if isinstance(pin, str) and pin and pin.strip() == pin else ""


def _writes_only(q: Any) -> bool:
    """True when this host is positively read as `writes`-only (park-wakes-redo S12)."""
    return not q.claims_here() and q.queue_mode_read()[0] == "writes"
START_ROWS = ("G1", "G1r", "G4", "no-landing", "nothing-to-land", "G11", "failed", "died")
BOOK = {"wake": "tries", "start": "tries", "send": "relays"}   # act: the budget it spends
KEYS = {"op", "act", "key", "store", "job_id", "code", "at", "by", "actor", "op_id", "host", "why", "was", "rid", "tip", "result", "for_act", "dep", "void", "clear", "tips", "verdict"}
GEN_RE = re.compile(r"[0-9a-f]{16}")
# `wait` alone refunds (a stand's, a switch's); `unconfirmed`, a send whose reservation got no answer: nothing went out,
# and the try stays spent; `card` closes `redrive_card` without touching `redrive` spend
CLOSES = {"start": ("started", "failed", "wait"), "send": ("sent", "failed", "wait", "unconfirmed"), "card": ("carded", "failed", "wait")}


def wait_key(dep: dict) -> str:
    """Stable, space-free relay bucket key for one proved dead dependency and its terminal generation."""
    return "after:" + hashlib.sha256(json.dumps([dep["after"], dep["gen"]]).encode()).hexdigest()[:16]


def _valid_dep(q: Any, e: dict, dep: object) -> bool:
    """Whether DEP is one dead dependency actually named by E['after'] with a valid terminal generation."""
    if not isinstance(dep, dict) or set(dep) != {"after", "gen", "end"} or type(dep["end"]) is not int:
        return False
    after = e.get("after") if isinstance(e.get("after"), list) else []
    known = {q.after_label(a) for a in after if isinstance(a, dict) and q.BRANCH_OK.fullmatch(str(a.get("branch") or ""))}
    lab, gen = dep.get("after"), dep.get("gen")
    return isinstance(lab, str) and lab in known and isinstance(gen, str) and bool(GEN_RE.fullmatch(gen))


def wait_mark(q: Any, e: dict, dep: object) -> "dict | None":
    """Wait identity for queued successor E behind dead dependency DEP (S18), None where E does not stand there. The entry's
    own `id` is not in it: each put over the job changes that, and the wait goes on. Compared by `same_wait`."""
    if e.get("state") != "queued" or not e.get("after") or q._num(e.get("after_clear_at")) or not _valid_dep(q, e, dep):
        return None
    return {"kind": "after", "job": e.get("job_id"), "lease": q._whole(e.get("lease_n")),
            "code": "after", "tip": wait_key(dep), "dep": dep}


def same_wait(e: dict, had: object, now: "dict | None") -> bool:
    """Whether HAD, a reservation's or a delivery's, is the wait NOW of queued E: the same job behind the same end of the same
    branch, no run of it since. Its lease number alone may have grown (a put or a migration raises it, `_ran_since`)."""
    return (isinstance(had, dict) and now is not None and had.get("kind") == now.get("kind") == "after"
            and all(had.get(f) == now[f] for f in ("job", "tip", "dep")) and not _ran_since(e, had["lease"]))


def stop_tip(q: Any, e: dict) -> str:
    """The commit parked E stopped at, NO_TIP where nobody read it: a landing's entry goes on naming the tip it was given,
    and a budget kept under that one would start afresh with each new put."""
    return str(e["park"].get("tip") or (e.get("kind") != q.FINISH and e.get("tip")) or NO_TIP)


_EXISTING_SEEN: dict = {}   # authoritative tips retained by guarded proofs; descriptions never discover a branch


def _existing_key(q: Any, e: dict) -> tuple:
    return str(q.repo_path(e.get("repo") or "/nonexistent")), e.get("branch") or "", _pin_of(e), q.host_name()


def tries_tip(q: Any, e: dict, row: str) -> str:
    """The budget tip from retained observations only; branch discovery belongs to a guarded proof."""
    if row in EXISTING_ROWS:
        key = _existing_key(q, e)
        proved, other = _EXISTING_SEEN.get(key), q._ORIGIN_SEEN.get((key[0], key[1]))   # a proof's own stands for its whole pass
        seen = max((x for x in (proved, other if other and time.time() - other[1] < FIRST_S else None) if x), key=lambda x: x[1], default=None)
        if seen:
            return seen[0] or NO_TIP
    return stop_tip(q, e)


def mark(q: Any, e: dict) -> "dict | None":
    """Which park of which job E holds, None where it holds none. `gen` tells apart two parks of one second."""
    park = e.get("park")
    if e.get("state") != q.PARKED or not isinstance(park, dict):
        return None
    return {"id": e.get("id"), "job": e.get("job_id"), "lease": q._whole(e.get("lease_n")), "gen": q._whole(e.get("park_gen")),
            "at": park.get("at"), "code": str(park.get("code") or "other"), "tip": stop_tip(q, e)}


def receipt(q: Any, e: dict, on: "dict | None" = None) -> "dict | None":
    """The delivery proved for the park or wait identity E holds now; an earlier park's or wait's never counts."""
    want = mark(q, e) if on is None else on
    got = e.get("redrive_receipt")
    if not isinstance(got, dict) or want is None:
        return None
    if want.get("kind") == "after":
        items = got.get("items")
        item = items.get(want.get("tip")) if got.get("kind") == "after" and isinstance(items, dict) else None
        return item if isinstance(item, dict) and same_wait(e, item.get("park"), want) else None
    return got if got.get("park") == want else None


def _told_newer(e: dict, now: dict) -> bool:
    """Whether E's skipper was told of this very end of the branch, or of a later one than wait NOW's: this host did not read the entry that
    holds it (another host's own folder), and an older end is no news. The last send's own end counts too: it rides with
    the job (`carry`) where a move dropped the receipt."""
    last = (e.get("redrive") or {}).get("last") or {}
    parks = [i["park"] for i in _told(e).values()] + ([last["park"]] if last.get("result") == "sent" and last["park"].get("kind") == "after" else [])
    return any(p["dep"] == now["dep"] or p["dep"]["after"] == now["dep"]["after"] and p["dep"]["end"] > now["dep"]["end"] for p in parks)


def _told(e: dict) -> dict:
    """The deliveries E's `after` receipt holds, {} where it has none."""
    got = e.get("redrive_receipt")
    return got["items"] if isinstance(got, dict) and got.get("kind") == "after" else {}


def card_mark(q: Any, e: dict) -> str:
    """`cards.json` mark for a redrive card: `park_mark` plus `park_gen`, so a same-second re-park is still carded."""
    return "%s %s" % (q.park_mark(e, q._whole(q.park_of(e).get("at"))), q._whole(e.get("park_gen")))


def carded(q: Any, e: dict) -> bool:
    """Whether parked E's current park is carded: `redrive_card.state == 'carded'` for this park, `wake_carded == park.at`, or
    `end_carded`, a finish whose refusal was carded `queue-failed` before it was parked (S26)."""
    on = mark(q, e)
    if on is None:
        return False
    if e.get("end_carded") is True:
        return True
    rc = e.get("redrive_card")
    if isinstance(rc, dict) and rc.get("state") == "carded" and rc.get("park") == on:
        return True
    return bool(q._whole(on.get("at")) and q._num(e.get("wake_carded")) == q._whole(on.get("at")))


def immediate_card(q: Any, e: dict) -> bool:
    """Whether parked ledger entry E owes an immediate owner card: committed `parked` with a timestamp, OWNER and
    deadline == 0, not D4-C built work."""
    if not q.ledger(e):
        return False
    on = mark(q, e)
    if on is None or not q._whole(on.get("at")):
        return False
    park = q.park_of(e)
    if q.shown_built(e) and park.get("code") in q.LAND_PARKS:
        return False
    d = q.hold_mod().describe(e, park)
    return bool(d and d["actor"] == q.hold_mod().OWNER and d["deadline"] == 0)


def is_overdue(q: Any, e: dict, t: float, d: "dict | None" = None) -> bool:
    """Whether parked ledger entry E is an uncarded non-owner, non-built park at or past its deadline at time T."""
    if not q.ledger(e):
        return False
    on = mark(q, e)
    if on is None or not q._whole(on.get("at")) or carded(q, e):
        return False
    d = d if d is not None else q.hold_mod().describe(e, q.park_of(e))
    return bool(d and d["deadline"] and t - q._whole(on["at"]) >= d["deadline"] and _mine(q, d))


def _reconcilable_card(q: Any, s: Any, k: str, e: dict) -> "dict | None":
    """This host's pending `redrive_card` on E whose card went out here (an unconfirmed close to finish). A mark with no
    `filed` note is a pass cut while it filed: not one, so `_issue_card` files it again."""
    on = mark(q, e)
    rc = e.get("redrive_card") if on is not None else None
    if not isinstance(rc, dict) or rc.get("state") != "pending" or rc.get("park") != on or rc.get("host") != q.host_name():
        return None
    if not isinstance(rc.get("rid"), str) or not rc["rid"]:
        return None
    return rc if _filed(q, "%s:%s" % (s.name, k), card_mark(q, e)) else None


def _relay_state(q: Any, e: dict) -> str:
    """How the skipper relay stands for parked E's card: `delivered`, `exhausted`, `unread`, `tried` (its last ask failed),
    `unasked`, or `""` for an owner's park (never asked)."""
    on = mark(q, e)
    if on is None:
        return "unasked"
    if immediate_card(q, e):
        return ""
    if receipt(q, e) is not None:
        return "delivered"
    try:
        return "exhausted" if spent(e, "relays", on["code"], on["tip"])["n"] >= TRIES else "tried" if _ask_end(e, on) == "failed" else "unasked"
    except (LookupError, TypeError, ValueError, AttributeError):
        return "unread"


def _ask_end(e: dict, on: dict) -> str:
    """How the last ask about park ON ended, by its close's word: "open" where one is reserved and its end not known, ""
    where nobody asked about this very park. A failed one stands before a later one still open."""
    rec = e.get("redrive") or {}
    last, held = rec.get("last") or {}, (rec.get("held") or {}).get("send") or {}
    end = str(last["result"]) if last.get("park") == on else ""
    return "open" if end != "failed" and held.get("park") == on else end


def _hold_until(q: Any, e: dict, on: dict) -> int:
    """Until when the card of overdue E, on park ON, may wait for an ask: its deadline and the longest wait between two."""
    return on["at"] + q.hold_mod().describe(e, q.park_of(e))["deadline"] + q.handback_bounds()["wait_max"]


def spent(e: dict, book: str, code: str, tip: str) -> dict:
    """{n, waits, at} of E's budget BOOK for CODE at TIP; for a tip nobody read, the most spent at any (an unread tip
    resets nothing; asks made while it was unread are not counted at the tip read later). ValueError where it does not read: unknown is never unspent."""
    if "unread" in (e.get("redrive") or {}):
        raise ValueError("two copies' spend did not merge")
    rows = (e.get("redrive") or {}).get(book) or {}
    rows = [r for k, r in rows.items() if (k.split(" ", 1)[1] == code if tip == NO_TIP else k == "%s %s" % (tip, code))]
    if not all(isinstance(r[f], int) and not isinstance(r[f], bool) and r[f] >= 0 for r in rows for f in ("n", "waits", "at")):
        raise ValueError("its spend does not read")
    return {f: max([r[f] for r in rows], default=0) for f in ("n", "waits", "at")}


def next_at(q: Any, e: dict, book: str, code: str, tip: str, limit: int = TRIES) -> "int | None":
    """When the budget lets E's next try go, None once its tries are spent. A send's first is due at once; a wake's or a
    start's waits the first bound from the park, and every try or refunded wait after doubles it, up to the most. It
    raises ValueError, TypeError, AttributeError or a LookupError on a park or a spend that does not read (`_act` refuses those)."""
    r, lim, relay = spent(e, book, code, tip), q.handback_bounds(), book == "relays"
    if r["n"] >= limit:
        return None
    turn = r["n"] + r["waits"] - relay
    return 0 if turn < 0 else max(0 if relay else e["park"]["at"], r["at"]) + min(lim["wait"] * 2 ** min(turn, 20), lim["wait_max"])


def _ran_since(e: dict, lease: int) -> bool:
    """Whether a run of a lease later than LEASE is in E's history. E's lease number alone says no run: a put raises it to
    its store's highest."""
    return any(isinstance(a, dict) and isinstance(a.get("n"), int) and a["n"] > lease for a in e.get("history") or [])


def _let_go(rec: dict, act: str) -> None:
    """RECORD's reservation of ACT out of `held` and into `closed`."""
    rec["closed"] = ((rec.get("closed") or []) + [rec["held"][act]["rid"]])[-CLOSED_KEEP:]
    del rec["held"][act]


def _record(e: dict) -> Any:
    """A copy of E's record, a start that a later run in E's history settled let go: a copy may leave that history behind."""
    rec = copy.deepcopy(e.get("redrive"))
    with contextlib.suppress(LookupError, TypeError, AttributeError):   # one that does not read goes on as it is
        if _ran_since(e, rec["held"]["start"]["park"]["lease"]):
            _let_go(rec, "start")
    return rec


def carry(new: dict, cur: dict) -> None:
    """NEW goes on as CUR's job: it keeps CUR's spend and reservations. Where NEW brings its own (a migrated copy), the
    higher of each count and the later of each act's reservations and of the last sends' ends, so no copy hands back a try."""
    gens = [e["park_gen"] for e in (new, cur) if isinstance(e.get("park_gen"), int)]
    if gens:
        new["park_gen"] = max(gens)
    was, own = _record(cur), _record(new)
    if was is None or own is None or was == own:
        if was is not None or own is not None:
            new["redrive"] = own if was is None else was
        return
    out = copy.deepcopy(was)
    try:
        if "unread" in was or "unread" in own:
            raise ValueError("one of them did not merge before")
        for book in ("tries", "relays"):
            rows = out.setdefault(book, {})
            for key, r in (own.get(book) or {}).items():
                rows[key] = {f: max(r[f], rows[key][f]) for f in r} if key in rows else copy.deepcopy(r)
        closed = [r for r in own.get("closed") or [] if r not in (was.get("closed") or [])]
        closed = (was.get("closed") or []) + closed
        if closed:
            out["closed"] = closed[-CLOSED_KEEP:]   # what is kept; the holds below are judged by all of them
        held = out["held"] = {a: h for a, h in (out.get("held") or {}).items() if h["rid"] not in closed}
        for act, h in (own.get("held") or {}).items():
            if h["rid"] in closed:
                continue
            if act not in held or (h["park"]["lease"], h["at"]) > (held[act]["park"]["lease"], held[act]["at"]):
                held[act] = copy.deepcopy(h)
        ends = [x["last"] for x in (was, own) if x.get("last")]
        if ends:
            out["last"] = copy.deepcopy(max(ends, key=lambda x: x["at"]))
    except (LookupError, TypeError, ValueError, AttributeError):
        parts = []   # each record once, flat: a copy merged with its source again and again must not grow
        for x in (was, own):
            parts += [p for p in (x["unread"] if isinstance(x, dict) and isinstance(x.get("unread"), list) else [x]) if p not in parts]
        out = {"tries": None, "unread": parts}   # a put never fails on it, and every redrive is refused (spent)
    new["redrive"] = out


def carry_wait(new: dict, cur: dict) -> None:
    """A put NEW over queued CUR: what its skipper was told of a dead dependency (S18) stays told. NEW's own deliveries (a
    migrated copy's) stand beside CUR's; `number_park` drops them all once NEW waits no more."""
    got, own = cur.get("redrive_receipt"), new.get("redrive_receipt")
    if isinstance(got, dict) and got.get("kind") == "after" and isinstance(got.get("items"), dict):
        mine = own["items"] if isinstance(own, dict) and own.get("kind") == "after" and isinstance(own.get("items"), dict) else {}
        new["redrive_receipt"] = copy.deepcopy(dict(got, items=dict(got["items"], **mine)))


def reread(new: dict, cur: dict) -> None:
    """NEW, a job's local fallback going home, may hold a spend that never read its store's (fallback_spend's mark). CUR, the
    store's copy, stood frozen meanwhile and reads now: NEW takes its spend, and what it brought itself is merged over it.
    One that still does not merge, or a CUR that does not read either, stays unread."""
    own, theirs = (e.get("redrive") if isinstance(e.get("redrive"), dict) else {} for e in (new, cur))
    if not isinstance(own.get("unread"), list) or "unread" in theirs:
        return
    del new["redrive"]
    carry(new, cur)
    for part in own["unread"]:
        carry(new, dict(new, redrive=part))


def operation(q: Any, s: Any, k: str, e: dict, act: str, why: str = "", by: str = "sweep", **more: Any) -> dict:
    """ACT on entry E of store S, as one committed read gave it: `wake` and `start` name the live `tip` they proved;
    `close` names the reservation's `rid` and its `result`. The whole entry is the condition."""
    dep = more.get("dep")
    on = (wait_mark(q, e, dep) if dep is not None else mark(q, e)) or {}
    code, tip, row = on.get("code") or "other", on.get("tip"), OP   # ROW stands in WHY's place, never the code: a run's own word, unscanned
    if act == "close":   # a start's put may have taken its park
        rc = e.get("redrive_card")
        if isinstance(rc, dict) and rc.get("rid") == more.get("rid") and isinstance(rc.get("park"), dict):
            code, tip = str(rc["park"].get("code") or code), rc["park"].get("tip")
        else:
            with contextlib.suppress(LookupError, TypeError, AttributeError):   # a record that does not read: apply refuses it
                code, tip = next(((str(h["park"]["code"]), h["tip"]) for h in e["redrive"]["held"].values() if h["rid"] == more["rid"]), (code, tip))
    if act in ("send", "card", "close") and SHA.fullmatch(str(tip or "")):
        more.setdefault("tip", tip)   # for its log lines alone: the reducer takes a send's from the park, a close's from its hold
    if e.get("state") == q.PARKED and isinstance(e.get("park"), dict):
        row = q.hold_mod().describe(e, e["park"])["row"]
    elif dep is not None and e.get("state") == "queued" and e.get("after"):
        row = "after"
    return dict({"op": OP, "act": act, "key": k, "store": s.name, "job_id": e.get("job_id"), "code": code, "at": q.now(), "by": by,
                 "actor": by, "host": q.host_name(), "why": q.hold_mod().park_why(why, row) if why else "",
                 "was": copy.deepcopy(e), "rid": uuid.uuid4().hex}, **more)


def commit(q: Any, s: Any, op: dict, dry: bool = False) -> str:
    """OP written to S, never outboxed: its result, or `unconfirmed` where no answer came, which lets nothing go out. Only
    `reserved` lets its caller start or send. DRY says the proposal, unjudged, and writes nothing."""
    def said(what: str, **kw: Any) -> None:
        q.event("redrive-" + what, key="%s:%s" % (s.name, op["key"]), by=op["by"], act=op["act"], code=op["code"], why=op["why"],
                tip=op.get("tip"), **kw)
    if op["store"] != s.name:
        return "refused: another store's"
    if dry:
        said("dry")
        return "dry"
    try:
        got = s.do([op], "redrive %s by %s on %s" % (op["act"], op["by"], op["host"]), defer=False)[0]
    except (q.Unreachable, q.Torn, OSError) as x:   # OSError: a host-local store's own disk
        said("unconfirmed", error=type(x).__name__)
        return "unconfirmed"
    if got in ("queued", "reserved", "noticed", "kept", "clear", q.DONE):
        said("accepted", rid=op["rid"])
    elif got == "closed":
        said("started" if op["result"] == "started" else "closed", rid=op["rid"], result=op["result"])
    return got


def apply(q: Any, cur: dict, op: dict) -> "tuple[bool, str]":
    """apply_op's answer for OP on the ledger entry CUR, judged on a copy: a refusal, or an op or a record that does not
    read, leaves CUR as it was."""
    new = copy.deepcopy(cur)
    try:
        got = _close(q, new, op) if op["act"] == "close" else _card(q, new, op) if op["act"] == "card" else _act(q, new, op)
    except (LookupError, TypeError, ValueError, AttributeError) as x:
        got = "refused: it does not read (%s)" % type(x).__name__
    if got not in ("queued", "reserved", "closed", "noticed", "kept", "clear", q.DONE):
        return False, got
    cur.clear()
    cur.update(new)
    return True, got


def _fenced(q: Any, cur: dict, op: dict) -> str:
    """Why OP is no redrive of the job CUR holds, "" when it is one. A field another op reads never rides on it."""
    if set(op) - KEYS or op["by"] not in BY or op["actor"] != op["by"] or not q._whole(op["at"]) or not re.fullmatch(r"[0-9a-f]{32}", op["rid"]):
        return "refused: malformed"
    if "for_act" in op and (op.get("act") != "close" or op["for_act"] != "card"):
        return "refused: malformed"
    if "dep" in op and (op.get("act") != "send" or op.get("code") != "after"):
        return "refused: malformed"
    return "" if q.ledger(cur) and op["job_id"] == cur["job_id"] else "moved"


def _starting(q: Any, cur: dict) -> bool:
    """Whether a start of CUR is reserved with its end unknown. A run of a later lease settles it."""
    held = ((cur.get("redrive") or {}).get("held") or {}).get("start")
    return bool(held) and not _ran_since(cur, held["park"]["lease"])


def _sending(cur: dict, now: dict, at: int) -> bool:
    """Whether another wait's send may still be going out (SEND_HOLD_TTL), so reserving NOW would evict it and drop its
    receipt or refund. Only where one of the two is a queued wait, which has several dependencies at once: a park has one
    ask, and `card_or_ask` reads a refusal of it as its card's time. A time that does not read, or lies further ahead than
    clocks differ, holds nothing."""
    held = ((cur.get("redrive") or {}).get("held") or {}).get("send")
    if not isinstance(held, dict) or not isinstance(held.get("park"), dict) or "after" not in (held["park"].get("kind"), now.get("kind")):
        return False
    return not same_wait(cur, held["park"], now) and type(held.get("at")) is int and held["at"] > 0 and abs(at - held["at"]) < SEND_HOLD_TTL


def _unsaved(q: Any, cur: dict) -> bool:
    """Whether CUR's entry says it holds work no run has taken in: a snapshot (one that does not read too), a mark, or a
    host's own copy."""
    def untaken(field: str, *ends: str) -> bool:
        got = cur.get(field)
        return bool(got) and not (isinstance(got, dict) and any(got.get(end) for end in ends))
    return bool(q._parked_held(q.landing_pin_typed(cur)) or q.vendor_unsaved(cur) or untaken("vendor_snapshot", "consumed")
                or untaken("vendor_snapshot_completion", "consumed", "superseded"))


def _taken(q: Any, cur: dict, held: bool = True) -> str:
    """Why nobody but its holder may move parked CUR on or end it, "" where the entry names no holder. Not HELD: its pin or
    snapshot stops nothing, as an existing wake's reducer carries the pin and any unsaved mark on."""
    if cur.get("running_on") or cur.get("claimed_by") or cur["park"].get("live_on"):
        return "refused: a run of it may still be live"
    if held and _unsaved(q, cur):
        return "refused: it holds work not yet taken in"
    return "refused: another put of it stands" if q.land_put_of(cur).get("started") or cur.get("replace") else ""


def _unsafe(q: Any, cur: dict, act: str, row: str) -> str:
    """Why a wake or a start of parked CUR waits, "" when nothing on the entry stops it."""
    park, finish = cur["park"], cur.get("kind") == q.FINISH
    handback = act == "wake" and row in HANDBACK_ROWS
    if row not in (WAKE_ROWS if act == "wake" else START_ROWS) or (not handback and (finish != (act == "start") or (finish and park.get("wake") != "lander"))):
        return "refused: no %s of a park like this (%s)" % (act, row)
    if act == "wake" and park.get("by_evidence") is True:
        return "refused: only its host's breaker frees a park by evidence"
    if row in EXISTING_ROWS and park.get("wake") != q.hold_mod().ROWS[row]["wake"]:
        return "refused: its wake does not match its row"
    taken = _taken(q, cur, row not in EXISTING_ROWS)
    if taken:
        return taken
    worn = "" if row in EXISTING_ROWS else _worn(q, cur, act)   # theirs: the park writers' WAKE_MAX and the three tries
    return "refused: " + worn if worn else ""


def _worn(q: Any, cur: dict, act: str) -> str:
    """Which count of CUR's step leaves it no ACT for good, "" where none does."""
    if act == "wake" and q._whole(cur.get("woke_n")) >= q.hold_mod().WAKE_MAX:
        return "its wakes are spent"
    if len(q.step_counted(cur)) >= q.queue_limit("wharf-runs/step-attempts") or len(q.step_failed(cur)) >= q.queue_limit("wharf-runs/step-hard"):
        return "its step's attempts are spent"
    if act == "wake" and sum(a.get("cls") == "unfinished" for a in q.step_counted(cur)) > q.queue_limit("wharf-runs/step-unfinished"):
        return "its step's unfinished runs are spent"   # a landing's stops are unfinished too: three starts a code
    return ""


def _turn_policy(q: Any, cur: dict) -> str:
    """Turn parked vendor build CUR to the Claude road in place; "" on success, else why refused."""
    if cur.get("kind") == q.FINISH or not q.vendor_road(cur):
        return "refused: not on a vendor arm"
    bad = q.bad_args(cur)
    if bad:
        return "refused: " + bad
    try:
        q.claude_turn(cur)
    except (OSError, ValueError, TypeError, LookupError, AttributeError, RuntimeError, ImportError) as x:
        return "refused: claude_turn did not read (%s)" % type(x).__name__
    if q.vendor_road(cur):
        return "refused: residual vendor arm after fallback"
    bad = q.bad_args(cur)
    if bad:
        return "refused: " + bad
    for f in [f for f in cur if f.startswith("inelig_")]:
        cur.pop(f, None)
    for f in ("nohost_since", "stranded_since"):
        cur.pop(f, None)
    return ""


def _act(q: Any, cur: dict, op: dict) -> str:
    act, was = op["act"], op["was"]
    book = BOOK.get(act)
    why = _fenced(q, cur, op) if book or act in (END, KEEP) else "refused: malformed"
    if why:
        return why
    if q.moved_fields(was, cur):
        return "moved"
    at = op["at"]
    if "dep" in op:
        if {"verdict", "tips"} & set(op):
            return "refused: malformed wake evidence"
        if q.ledger_state(cur) != "queued" or not cur.get("after") or q._num(cur.get("after_clear_at")):
            return "refused: not waiting on a dependency"
        if cur.get("running_on") or cur.get("claimed_by"):
            return "refused: a run of it may still be live"
        now = wait_mark(q, cur, op["dep"])
        if now is None:
            return "refused: malformed"
        tip, why = now["tip"], "refused: delivered already" if receipt(q, cur, now) or _told_newer(cur, now) else ""
    else:
        now = mark(q, cur)
        if now is None:
            return "refused: not parked"
        if op["code"] != now["code"]:
            return "refused: malformed"
        d = q.hold_mod().describe(cur, cur["park"])
        if {"verdict", "tips"} & set(op):
            pair = str(op.get("tips") or "").split()
            ci = d["row"] == "ci" and op.get("verdict") in ("green", "red") and "tips" not in op
            base = d["row"] == "merge-conflict" and op.get("verdict") == "clean" and len(pair) == 2 \
                and all(SHA.fullmatch(t) for t in pair) and pair[0] == op.get("tip")
            if act != "wake" or not (ci or base):
                return "refused: malformed wake evidence"
        if d["actor"] == q.hold_mod().OWNER:
            return "refused: it waits for the owner"
        if not q._whole(now["at"]):
            return "refused: its park carries no time"
        if act == END:
            return _end(q, cur, op, now, d)
        if act == KEEP:
            return _keep(cur, op, now)
        if act == "send":
            # the third start is spent the moment it is reserved: no ask goes out over one still going
            tip, why = now["tip"], "refused: built work is no ask" if d["deadline"] is None else "refused: delivered already" if receipt(q, cur) else ""
        else:
            tip, why = op["tip"], _unsafe(q, cur, act, d["row"])
            if not SHA.fullmatch(tip):
                return "refused: malformed"
    if why or _starting(q, cur):
        return why or "busy: a start of it is reserved, its end not known"
    if act == "send" and _sending(cur, now, at):
        return "busy: a send of it is reserved, its end not known"
    limit = TRIES if book == "relays" else _tries_max(d["row"])
    bcode = now["code"] if book == "relays" else _tries_code(d["row"], now["code"])
    due = next_at(q, cur, book, bcode, tip, limit)
    if due is None:
        return "refused: its %d %s spent" % (limit, "try is" if limit == 1 else "tries are")
    if at < due:
        return "%s%d" % (NOT_DUE, due)
    if act == "wake" and d["row"] in POLICY_ROWS:
        rb = getattr(q, "_ROUND_BLAME", (None,))[0]
        if rb is not None:
            if rb.get("unread"):
                return "refused: its store's health did not read"
            hold = q.queue_blame().claim_hold(rb["state"], op["host"], "build", "claude", q.now())
            if hold:
                return "refused: " + hold
        why = _turn_policy(q, cur)
        if why:
            return why
    rec, r = cur.setdefault("redrive", {}), spent(cur, book, bcode, tip)
    rec.setdefault(book, {})["%s %s" % (tip, bcode)] = dict(r, n=r["n"] + 1, at=at)
    if act == "wake":
        wake = cur["park"]["wake"] if d["row"] in EXISTING_ROWS else OP
        skip = q.store_hold_off(cur, op["host"], at) if d["row"] in HANDBACK_ROWS else {}
        return q.ledger_unpark(cur, dict(op, wake=wake, **skip), q.PARKED, at)[1]
    if act in rec.setdefault("held", {}):
        _let_go(rec, act)
    rec["held"][act] = {"rid": op["rid"], "tip": tip, "at": at, "host": op["host"], "park": now}
    return "reserved"


def _notice(cur: dict, now: dict) -> "dict | None":
    """The notice on parked CUR that this park NOW will be ended, or None: the `tip` it was proved at, `at` when and by which
    `host`, and `kept`, what each host said since ({host: its word against the end, "" for a look that found nothing})."""
    n = cur.get("redrive_end")
    return n if isinstance(n, dict) and n.get("park") == now else None


def named_hosts(q: Any, e: dict) -> "tuple[set[str], set[str]]":
    """Where a source of parked E's brief may be alone, by its entry: (the plain hosts that ran it, and the one that put it,
    whose own copy of the branch may hold a commit origin lacks; the builder rows that ran it)."""
    def plain(h: str) -> bool:
        return not q.common.split_builder_row(h)[1]
    ran = {str(h).lower() for h in [e.get("ran_on")] + [a.get("host") for a in q.history_of(e)] if h and h != "-"}
    put = {str(h).lower() for h in [e.get("from")] if h}
    return {h for h in ran | put if plain(h)}, {h for h in ran if not plain(h)}


def owes_word(q: Any, e: dict) -> bool:
    """Whether a notice of parked E's end stands, which this host is asked about at every pass: it may speak, or take a word back."""
    now = mark(q, e)
    return bool(now and _notice(e, now))


def voided(q: Any, e: dict) -> "list[str]":
    """The other hosts parked E's end would wait for that are retired: no dispatch runs there to restore anything. A
    register that does not read voids none. No such host, no read: the pass itself has just fetched it (`stands`)."""
    others = (set(((e.get("redrive_end") or {}).get("kept")) or {}) | named_hosts(q, e)[0]) - {q.host_name()}
    if not others:
        return []
    try:
        return sorted(others & {str(h).lower() for h in q.retirement_view(cached=True)})
    except (q.Unreachable, q.Torn):
        return []


def _keep(cur: dict, op: dict, now: dict) -> str:
    """OP's host's word on that notice, whatever commit it was proved at: against the end where it can restore the brief or
    could not tell, or that it looked and holds nothing (`clear`), which takes an earlier word back."""
    n = _notice(cur, now)
    if n is None or not SHA.fullmatch(op["tip"]):
        return NOT_DUE + "a notice of its end"
    said = "" if op.get("clear") else op["why"][:200] or "it could not tell"
    cur["redrive_end"] = dict(n, kept=dict(n["kept"], **{op["host"]: said}))
    return "kept" if said else "clear"


def _end(q: Any, cur: dict, op: dict, now: dict, d: dict) -> str:
    """Parked CUR, of row D that `expires`, done as `superseded` once that time has passed since its park NOW: R9. What
    could restore a brief may be on one host alone (a receipt, a loop's record), so the end is given notice of NOTICE_S
    before, and a host that can bring the brief back, or cannot tell, says so from then on (`_keep`). No clock ends that
    word, as its host may be asleep: that host alone takes it back, once it finds nothing. And each host the
    entry names (`named_hosts`) must have said that it looked and holds nothing: its silence is no consent. A retired host is not
    waited for (`voided`). Only a park whose one card is out ends, so nobody first hears of a job from its closing: the
    queue's closer says the end on that card, which the proof names."""
    if d["row"] == "tip-held":
        why = _taken(q, cur)
        if why or _starting(q, cur):
            return why or "busy: a start of it is reserved, its end not known"
        if cur.get("kind") != q.FINISH or cur["park"].get("wake") != "tip-moved" or not SHA.fullmatch(op["tip"]) or op["tip"] == stop_tip(q, cur):
            return "refused: origin has not left this finish's tip"
        return q.ledger_op({}, op["key"], cur, q.spent_op(op["key"], cur, op["why"], op["at"], q.PARKED))[1]
    if not d.get("expires") or not SHA.fullmatch(op["tip"]):
        return "refused: malformed" if d.get("expires") else "refused: no end of a park like this (%s)" % d["row"]
    due = now["at"] + d["expires"]
    if op["at"] < due - NOTICE_S:
        return "%s%d" % (NOT_DUE, due)
    why = _taken(q, cur) or ("busy: a start of it is reserved, its end not known" if _starting(q, cur) else "")
    if why or cur.get("next"):
        return why or "refused: another put of it stands"
    # a builder's own home holds its pass (`brake`), so it never speaks; the one that parked the job looked itself, and found none
    named, silent = named_hosts(q, cur)
    silent -= {str(cur["park"].get("by")).lower()}
    if silent:
        return "refused: it ran on %s, whose own clone no pass reads" % ", ".join(sorted(silent))
    if not carded(q, cur):
        return "refused: its card is not out yet"
    n = _notice(cur, now)
    void = set(op.get("void", []))
    kept = {h: said for h, said in n["kept"].items() if h not in void} if n else {}
    against = {h: said for h, said in kept.items() if said}
    if against:
        return "refused: %s keeps it: %s" % min(against.items())
    if n is None or op["tip"] not in (UNTRIED, n["tip"]):   # what a host found nothing of was judged at the other commit
        cur["redrive_end"] = {"park": now, "tip": op["tip"], "host": op["host"], "at": op["at"], "kept": {}}
        return "noticed"
    unheard = sorted(named - void - set(kept) - {op["host"]})
    if unheard:
        return "refused: it was put or ran on %s, not heard from since the notice of its end" % ", ".join(unheard)
    due = max(due, n["at"] + NOTICE_S)
    if op["at"] < due:
        return "%s%d" % (NOT_DUE, due)
    proof = {"why": op["why"][:200], "by": op["host"], "code": now["code"], "tip": op["tip"],
             "card": (cur.get("redrive_card") or {}).get("rid")}
    return q.ledger_op({}, op["key"], cur, dict(op, op="prove", road="superseded", proof=proof))[1]


def _card(q: Any, cur: dict, op: dict) -> str:
    """Reserve `redrive_card` for parked CUR (overdue non-owner or immediate owner park). A pending record belongs to its
    host until a peer takes it over past CARD_PENDING_TTL; replacement never pushes the displaced `rid` into
    `redrive["closed"]`."""
    why = _fenced(q, cur, op)
    if why or not isinstance(op.get("host"), str) or not op["host"]:
        return why or "refused: malformed"
    if q.moved_fields(op["was"], cur):
        return "moved"
    now = mark(q, cur)
    if now is None or op["code"] != now["code"]:
        return "refused: not parked" if now is None else "refused: malformed"
    d, at = q.hold_mod().describe(cur, cur["park"]), op["at"]
    if d["deadline"] is None or (q.shown_built(cur) and now["code"] in q.LAND_PARKS):
        return "refused: built work is not carded"
    if not q._whole(now["at"]):
        return "refused: its park carries no time"
    owner = immediate_card(q, cur)
    if d["actor"] == q.hold_mod().OWNER and not owner:
        return "refused: it waits for the owner"
    if carded(q, cur):
        return "refused: carded already"
    if not owner and at - now["at"] < d["deadline"]:
        return "%s%d" % (NOT_DUE, now["at"] + d["deadline"])
    rc = cur.get("redrive_card")
    if rc is not None:
        if not isinstance(rc, dict):
            return "refused: its card record does not read"
        if rc.get("park") == now:
            if rc.get("state") == "pending":
                if rc.get("host") != op["host"] and (not q._whole(rc.get("at")) or at - rc["at"] < CARD_PENDING_TTL):
                    return "busy: a card of it is pending on %s" % rc.get("host")
            elif rc.get("state") != "carded":
                return "refused: its card record does not read"
    rc_new = {"park": now, "rid": op["rid"], "host": op["host"], "at": at, "state": "pending"}
    if not owner:
        rc_new["relay"] = _relay_state(q, cur)
    cur["redrive_card"] = rc_new
    return "reserved"


def _close_card(q: Any, cur: dict, op: dict) -> str:
    """Close a `redrive_card` reservation. `stale` when absent or holding another `rid`; `closed already` only for the
    same `rid` retried after `carded`."""
    if op.get("result") not in CLOSES["card"]:
        return "refused: malformed"
    rc = cur.get("redrive_card")
    if rc is None:
        return "stale"
    if not isinstance(rc, dict) or not isinstance(rc.get("park"), dict):
        return "refused: malformed"
    if rc.get("rid") != op["rid"] or rc.get("host") != op["host"]:
        return "stale"
    if op["code"] != rc["park"].get("code"):
        return "refused: malformed"
    if rc.get("state") == "carded":
        return "closed already" if op["result"] == "carded" else "stale"
    if rc.get("state") != "pending":
        return "refused: malformed"
    if op["result"] == "carded":
        if rc["park"] != mark(q, cur):
            return "stale"
        cur["redrive_card"] = dict(rc, state="carded", carded_at=op["at"])
        cur.pop("pending_card", None)   # the card a final finish refusal owed (S26)
        if q._whole(rc["park"].get("at")) and q.park_of(cur).get("wake") in q.hold_mod().SWEEP_WAKES:
            cur["wake_carded"] = q._whole(rc["park"]["at"])
    else:
        cur.pop("redrive_card", None)
    return "closed"


def _close(q: Any, cur: dict, op: dict) -> str:
    """The end of the one reservation OP names, let go whatever its end. A start outlives its park (its put may have taken
    it), so a refund rests on the reservation alone, as the budget is no park's; only a receipt needs that very park still there.
    The try stays spent on every other end. Card closes route solely through `_close_card`."""
    why = _fenced(q, cur, op)
    if why:
        return why
    rc = cur.get("redrive_card")
    if op.get("for_act") == "card" or op.get("result") == "carded" or (isinstance(rc, dict) and rc.get("rid") == op["rid"]):
        return _close_card(q, cur, op)
    rec = cur.get("redrive") or {}
    held = rec.get("held") or {}
    act = next((a for a, h in held.items() if h["rid"] == op["rid"]), None)
    if act is None:
        if op["rid"] in (rec.get("closed") or []):
            return "closed already"   # by this word sent twice, or let go since: a later run or reservation took its place
        return "refused: its spend does not read" if "unread" in rec else "stale"   # unread: another copy may hold it
    if op["result"] not in CLOSES[act] or op["code"] != held[act]["park"]["code"]:
        return "refused: malformed"
    h = held[act]
    if op["result"] == "wait":
        book = BOOK[act]
        r = spent(cur, book, h["park"]["code"], h["tip"])
        cur["redrive"][book]["%s %s" % (h["tip"], h["park"]["code"])] = dict(r, n=max(0, r["n"] - 1), waits=r["waits"] + 1, at=op["at"])
    if op["result"] == "sent":
        if h["park"].get("kind") == "after":
            # its tries go with the job through every put, fallback and move, also where its id or an older host drops the
            # receipt: spent, no copy of the job tells the skipper of this end again
            r = spent(cur, "relays", "after", h["tip"])
            cur["redrive"]["relays"]["%s after" % h["tip"]] = dict(r, n=max(TRIES, r["n"]))
            want = wait_mark(q, cur, h["park"].get("dep"))
            if want is not None and same_wait(cur, h["park"], want):   # an earlier wait's receipt left with it (number_park)
                items = dict(_told(cur), **{want["tip"]: {"park": want, "rid": op["rid"], "at": op["at"]}})
                cur["redrive_receipt"] = {"kind": "after", "job": want["job"], "lease": want["lease"], "items": items}
        else:
            want = mark(q, cur)
            if want is not None and h["park"] == want:
                cur["redrive_receipt"] = {"park": h["park"], "rid": op["rid"], "at": op["at"]}
    if act == "send":
        cur["redrive"]["last"] = {"park": h["park"], "result": op["result"], "at": op["at"]}
    _let_go(cur["redrive"], act)
    return "closed"


# ---- the pass (S5): one bounded selection, made by the sweep and by `lift --cleared` alike -----------------------------
MODE, PER_PASS = "wharf-runs/redrive", "wharf-runs/redrive-per-pass"
BRAKE_FILE, BRAKE_KEY = ".studio-brake", "wharf-runs/brake-label"   # what wharf's brake_refusal reads (a case holds the two equal)
PASS_BUDGET = 120   # s: no row's proof starts past it; one under way ends by the bound it is given, or by its own calls'
ASK_S = 100   # s: one ask's own bounds together: two ssh reads, Talk's status and the post
LOOK_S = 15   # s: more for a queued wait's (S18), whose second look reads the stores, origin and GitHub again, each call by its own bound
PROBED = "redrive-probed.json"   # {what was asked: {at, v, why}}, this host's own: `ended_unlanded`'s probes, kept `SWEEP_GH_RECHECK`
FIRST_S = 30   # s: what the one park every pass looks at has for its proof, however long the stores took
NAMED_MISSED, NAMED_KEEP = "redrive-missed.json", 500   # {"<request id> <the skipper its put named>" of a park or a wait (`_named_key`): {at, gone}}, this host's own
NAMED_AGAIN = 24 * 3600   # s: a host that did not say whether the named skipper is there may be a laptop asleep
UNTRIED = "0" * 40   # a commit nobody tried: what the ledger refuses there, it refuses at every tip


class Handler(NamedTuple):
    """One cause's move. PROVE(q, s, k, e, until) reads the current evidence, by the monotonic time UNTIL, and changes
    nothing: a dict for `operation` (its `why`, and the live `tip` of a wake, a start or an end), or the reason it stays, a str.
    EFFECT(q, s, k, e, op) makes a reserved start or send and returns the word `close` takes; None, or a crash, is an end
    nobody knows, and leaves the reservation standing. ROAD: the lander road (autofinish-run's ROADS) an effect starts by."""
    act: str
    prove: Callable[..., Any]
    effect: Optional[Callable[..., Optional[str]]] = None
    road: str = ""


def existing_tip(q: Any, e: dict, row: str) -> "Optional[str]":
    """The branch's authoritative tip: a forge-none hand-back's local copy on its pinned host, otherwise origin."""
    key = _existing_key(q, e)
    repo, branch, pin, host = key
    if row in HANDBACK_ROWS and q.no_origin(repo):
        tip = q.branch_tip(repo, branch) if pin == host else None
    else:
        tip = q.origin_tip(repo, branch)
    _EXISTING_SEEN[key] = (tip, time.time())
    return tip


def existing_wake(q: Any, s: Any, k: str, e: dict, until: float) -> "dict | str":
    """S9: the existing CI, base-pair and hand-back proofs, read by both callers. Their own reducers keep resume and
    hand-back semantics. A tipless hand-back spends against the current branch tip, never a made-up commit."""
    park, h = q.park_of(e), q.host_name()
    wake, by = park.get("wake"), str(park.get("by") or "-").lower()
    if time.monotonic() >= until:
        return "this pass's time for proofs was spent"
    if wake == "ci" and by not in ("", "-", h.lower()) and by not in q.retired_hosts():
        return "only its park host or a host after its retirement reads this CI wake"
    if wake == q.BASE_WAKE:
        unread: list = []
        clean = q.base_wake(e, dry=_DRY, unread=unread)
        if clean:
            lm, repo = q.landed_mod(), str(q.repo_path(e["repo"]))
            lm.forget_heads(repo, e["branch"])
            try:
                main, tip = lm.heads(repo, e["branch"])
            except lm.Unknown:
                return "the base pair's authority did not read after its merge proof"
            if clean[1] != "%s %s" % (tip, main):
                return "the base pair's authority changed after its merge proof"
        return {"why": clean[0], "tip": clean[1].split()[0], "tips": clean[1], "verdict": "clean"} if clean else \
            (unread[0] if unread else "the base pair conflicts, was already tried, or did not read")
    row_name = q.hold_mod().describe(e, park)["row"]
    tip = existing_tip(q, e, row_name)
    if not tip:
        return "its branch tip did not read on an authorized host"
    if wake == "ci":
        if tip != stop_tip(q, e):
            return "origin left the commit whose CI held this build"
        verdict = q.ci_wake(e)
        if not verdict:
            return "its CI verdict is pending or unread"
        if existing_tip(q, e, "ci") != tip:
            return "origin changed or did not read after its CI verdict"
        return {"why": verdict[1], "tip": tip, "verdict": verdict[0]}
    why = q.handback_woken(e, h)
    if why and existing_tip(q, e, row_name) != tip:
        return "its branch authority changed or did not read after its hand-back proof"
    return {"why": why, "tip": tip} if why else "its hand-back proof is absent or unread here"


def _github_reads(q: Any, repo: Path, branch: str, until: float) -> str:
    """"" once GitHub answers build-review's own PR-hold read of BRANCH afresh, no kept answer, else why not."""
    code, url = q.git_in(str(repo), "config", "--get", "remote.origin.url", timeout=max(1, q._left(until, 10)))
    slug = q.common.repo_slug(url.strip()) if code == 0 else None
    if not slug:
        return "its repo has no GitHub origin here"
    path = "/repos/%s/pulls?state=open&head=%s:%s" % (slug, slug.split("/")[0], urllib.parse.quote(branch, safe=""))
    st, got = q.common.api("GET", path, timeout=max(1, q._left(until, 15)), _plain=True)
    if st != 200:
        return "GitHub's pull requests still do not read (%s)" % ("HTTP %d" % st if st else "no answer")
    return "" if isinstance(got, list) else "GitHub's answer for its pull requests is no list"


def _routing_reads(q: Any, e: dict, repo: Path, since: int) -> str:
    """"" once this host's owner has published, after SINCE, a routing verdict that lets a login build E's repo, else why not."""
    if e.get("host") and q._low(q.common.split_builder_row(e["host"])[0]) != q._low(q.host_name()):
        return "its pinned host's routing verdict is not this host's to read"
    rc, ab, key = q.rc_mod(), q.agybuild_mod(), q.common.repo_key(str(repo))
    try:
        mine = rc._own_folder()
        if not mine or not key:
            return "this host publishes no routing verdict for its repo"
        data, t = rc.slot_data(os.path.join(mine, "runs.json"), os.getuid()), q.now()
        if type(data.get("at")) is not int or not 0 <= t - data["at"] <= rc.PEER_FRESH:
            return "the owner's routing publication is stale"
        logins, _, _, oldest = ab.fence_verdict(data, key, t)
    except ab.LimitsHeld as x:
        return str(x)
    except (OSError, ValueError, RecursionError) as x:
        return "the owner's routing publication does not read (%s)" % type(x).__name__
    if min(data["at"], oldest) <= since or not any(r.get("room") is not False and r.get("at", oldest) > since for r in logins):
        return "no login's routing verdict is newer than the park"
    return ""


def transient_wake(q: Any, s: Any, k: str, e: dict, until: float) -> "dict | str":
    """A failed service's wake: the one its own run's launcher named (holdcode.transient_evidence) answers the same read now.
    An error's words pick nothing to read, so a park with those alone waits for its skipper."""
    park = q.park_of(e)
    ev = q.hold_mod().transient_evidence(park.get("transient"))
    if ev is None:
        return "its run named no service that a fresh read could prove"
    if not isinstance(ev.get("lease"), int) or _ran_since(e, ev["lease"]):
        return "the service it names failed under an earlier run"
    if q._left(until, 1) <= 0:
        return "this pass's time for proofs was spent"
    try:
        repo, tip = origin_branch(q, e, until)
    except (ValueError, OSError) as x:
        return str(x) if type(x) is ValueError else "its branch did not read (%s)" % type(x).__name__
    if q._left(until, 1) <= 0:
        return "this pass's time for proofs was spent"
    why = _github_reads(q, repo, e["branch"], until) if ev["kind"] == "http" else _routing_reads(q, e, repo, q._whole(park.get("at")))
    return why or {"why": "GitHub's pull requests read again" if ev["kind"] == "http" else "a newer routing verdict lets it build", "tip": tip}


def _ask_road(q: Any, s: Any, e: dict, dep: "Optional[dict]" = None) -> str:
    """Why this host cannot send an ask about E (or about dead DEP it waits behind) to its scope's skipper, or "" when it
    has a road."""
    others = "another host asks" if isinstance(s, q.Fleet) else "nobody else reads its own store"
    ask, why = q.helm_ask()
    if not ask or not ask.asklib.sheep_key() or not ask.asklib.talk_url():
        return why or "this host has no Talk key or address: " + others
    road = getattr(ask.asklib, "no_scope_road", None)
    reach = getattr(ask.asklib, "bound_out_of_reach", None)
    if road is None or reach is None:
        return "the helm installed here is older than this pass: " + others
    registry = q.common.read_registry()
    if registry[1]:
        return "the scope registry does not read: no scope's skipper can be told"
    reg = registry[0] or {}
    off = (_fenced_off(q, s, e, reg) or (_dep_fenced_off(q, s, e, dep, reg) if dep is not None else "")
           or _nameless(scanner(q, registry), dep))
    if off:
        return off
    repo = _entry_repo(q, q.landed_mod(), e.get("repo"))
    off = road(repo, _bound(ask, e), reg)
    if off:
        return off
    off = _named_missed(q, ask, e, dep=dep) and (road(repo, None, reg) or reach(repo, _bound(ask, e), reg))
    if off:
        return "the skipper its put named was not there when this host asked, and " + off
    refused = getattr(q.common, "sheep_talk_refusal", None)   # an older core has none, as asklib's Talk.available reads it
    no_talk = refused(ask.asklib.sheep_plan()) if refused else None
    if no_talk:
        return "%s: %s" % (no_talk.split(" \u2014 ")[0], others)   # the rest of that line is of a relay's file road, never tried here
    return ""


def ask_due(q: Any, s: Any, k: str, e: dict, until: float, overdue: bool = False,
            dep: "Optional[dict]" = None) -> "dict | str":
    """An ask's proof: that no machine has a move left for parked E (bar a breaker that may still free it, which the line
    says), or that E is overdue (OVERDUE=True), or that queued E waits on proved dead DEP (S18), and that this host has
    a road to its scope's skipper, as the three tries are every host's together: no ssh is made, and whether anyone is
    there is not asked. The account's plan is read last, over the network once an hour at most, by the same call the send
    makes. The ledger judges the rest (`_act`): one delivery a park or wait, the first ask at once."""
    park = q.park_of(e)
    if dep is not None:
        if not wait_mark(q, e, dep):
            return "it is not waiting on that dead dependency"
        d = described(q, e, None)
    else:
        if park.get("code") in q.hold_mod().REMEDY:
            if not q.hold_mod().REMEDY_READY:
                return q.hold_mod().REMEDY_WAIT
            if e.get("remedy"):
                return "its active remedy remains its launcher's"
        d = described(q, e, park)
        if not overdue and d["row"] in EXISTING_ROWS:
            if not existing_tip(q, e, d["row"]):
                return "its branch tip did not read on an authorized host: its wake spend cannot be judged"
            d = described(q, e, park)
    if d["actor"] == q.hold_mod().OWNER or d["deadline"] is None:
        return d["blocked"] or ("it waits for the owner" if d["deadline"] is not None else "built work is no ask")
    if not overdue and d["actor"] != q.hold_mod().SKIPPER:
        return d["blocked"] or _NO_ASK_YET
    if d["move"].startswith("none is owed"):
        return "nobody is asked, as nothing is owed: " + d["cause"]
    why = d["cause"]
    if d["row"] == "remedy-spent" and park.get("code") in q.hold_mod().REMEDY:
        lm = q.landed_mod()
        try:
            lm.forget_heads(str(q.repo_path(e.get("repo") or "/nonexistent")), e.get("branch") or "")
            main = lm.heads(str(q.repo_path(e.get("repo") or "/nonexistent")), e.get("branch") or "")[0]
        except lm.Unknown:
            return "current main did not read: its remedy spend cannot be judged"
        if not q.remedy_spent(e, park["code"], main):
            why = q.hold_mod().REMEDY_PAST + "; main moved since its recorded remedy"
    return _ask_road(q, s, e, dep) or {"why": why, **({"dep": dep} if dep is not None else {})}


def _permanent_claim_refusal(q: Any, turned: dict, h: str, s: Any, why: str) -> bool:
    """True only when claimable()'s refusal WHY on pinned host H is a positively read permanent incompatibility."""
    if not why or why == q.UNREAD_WHY or q.LOGIN_UNREAD in why or "does not read" in why or "did not read" in why:
        return False
    if why == "no claude/* branch" or why == q.bad_args(turned):
        return True
    names, only_err = q.only_here()
    if only_err is None and names is not None and why == q.only_refusal(turned):
        return True
    _, torn = q.common.read_registry()
    feats = q.features()
    if not torn and not getattr(feats, "unreadable", None):
        if why in ("the repo's berths and clone hosts leave out %s" % h,
                   "account is not a login label", "needs is not a list of feature names", q.MACOS_SAID % h,
                   "finish-queue disabled by %s:-finish-queue" % h):
            return True
        if why.startswith(("%s lacks " % h, "%s has no feature line, so lacks " % h, "this host runs builds only")):
            return True
        if why.endswith(("(not set up as an enabled Claude login)", "(a duplicate login row here)")):
            return True
    if why.startswith("no clone of ") and why.endswith(" here"):
        return True
    if not torn:
        if why.endswith("is not one wharf-runs/queue-repos lets this host claim") or why in (
                "its repo is in a confidential scope: a fleet entry never runs one",
                "its scope is no confidential scope in this host's registry",
                "its scope's berths leave out %s" % h,
                "its repo is another confidential scope's: a scope's queue holds its own runs and its spawns alone",
                "its repo is not one of its scope's, and it is no spawn: a scope's queue holds its own runs and its spawns alone"):
            return True
        if why.startswith("its repo runs on its tenant's logins alone, and "):
            return True
    return False


def _clear_claim_caches(q: Any) -> None:
    """Recheck login, tenancy, lane switches and WIP after a wait, before spending the one policy turn."""
    for name in ("login_here", "tenancy_refusal"):
        fn = getattr(q, name, None)
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    for name in ("_SWITCH", "_WIP_COUNTS"):
        d = getattr(q, name, None)
        if isinstance(d, dict):
            d.clear()


def _policy_judge(q: Any, s: Any, k: str, e: dict, entries: "Optional[dict]" = None,
                  writes_only: bool = False, dry: bool = False) -> "tuple[str, str, Optional[dict]]":
    """('wake'|'ask'|'wait', why, turned) for a kind-4 vendor policy/scope-word park E on this host."""
    h, pin, park = q.host_name(), _pin_of(e), q.park_of(e)
    d = q.hold_mod().describe(e, park)
    if not d or d["row"] not in POLICY_ROWS or e.get("kind") == q.FINISH:
        return "wait", "not a vendor policy build park", None
    if e.get("running_on") or e.get("claimed_by") or park.get("live_on") or _unsaved(q, e) \
            or q.land_put_of(e).get("started") or e.get("replace") or _starting(q, e):
        return "wait", "its park is not safe to move", None
    if pin and pin != h:
        return "wait", "only pinned host %s can prove its fallback" % pin, None
    mode, mode_why = q.queue_mode_read(h)
    if mode_why:
        return "wait", mode_why, None
    if writes_only or not q.claims_here():
        if mode == "writes" and not q.claims_here():
            if pin == h and q.vendor_road(e):
                return "ask", "pinned to %s, whose queue-mode is writes" % h, None
            return "wait", "this host's queue-mode is writes", None
        return "wait", "this host's queue-mode is not positively read", None
    if mode != "claim":
        return "wait", "this host's queue-mode is %s" % mode, None
    if not q.vendor_road(e):
        return "wait", "it is not on a vendor arm", None
    bad = q.bad_args(e)
    if bad:
        return "ask", "invalid args: " + bad, None
    turned = copy.deepcopy(e)
    try:
        q.claude_turn(turned)
    except (OSError, ValueError, TypeError, LookupError, AttributeError, RuntimeError, ImportError) as x:
        return "wait", "claude_turn did not read (%s)" % type(x).__name__, None
    if q.vendor_road(turned):
        return "ask", "residual vendor arm after Claude fallback", None
    bad = q.bad_args(turned)
    if bad:
        return "ask", "invalid fallback args: " + bad, None
    for f in [f for f in turned if f.startswith("inelig_")]:
        turned.pop(f, None)
    q.ledger_unpark(turned, {"op": OP, "act": "wake", "wake": OP, "by": "sweep", "why": "Claude fallback"}, q.PARKED, q.now())
    if q.common.read_registry()[1]:
        return "wait", q.UNREAD_WHY, None
    check_keys = ("wharf-runs/only", "wharf-runs/features") + (("wharf-runs/queue-repos",) if s is not None and q.open_fleet(s) else ())
    for key in check_keys:
        lines, err = q.common.config_read(key)
        if err or (lines is None and os.path.lexists(q.common.CONFIG / key)):
            return "wait", "%s does not read (%s)" % (key, err or "dangling link"), None
    if getattr(q.features(), "unreadable", None):
        return "wait", "wharf-runs/features does not read", None
    s_health = q.store_blame(s, entries=entries) if s is not None else None
    if dry:
        with q._dry_claim():
            why = q.claimable(turned, h, t=q.now(), fleet=q.open_fleet(s) if s is not None else False,
                              floor=q.start_floors(), scope=q.scope_of_store(s) if s is not None else None,
                              health=s_health, view=q.switch_view(cached=True))
    else:
        why = q.claimable(turned, h, t=q.now(), fleet=q.open_fleet(s) if s is not None else False,
                          floor=q.start_floors(), scope=q.scope_of_store(s) if s is not None else None, health=s_health)
    if why is None:
        if s_health is not None and s_health.get("unread"):
            return "wait", "its store's health did not read", None
        paused = q.rc_mod().run_pause(h)
        if paused:
            return "wait", "this host is paused (%s)" % paused, None
        return "wake", "Claude host %s can claim the fallback" % h, turned
    if pin == h and _permanent_claim_refusal(q, turned, h, s, why):
        return "ask", "pinned to %s, which cannot take the Claude fallback: %s" % (h, why), None
    return "wait", why if pin == h else "this host cannot claim the fallback (%s); another host may" % why, None


def _policy_live_judge(q: Any, s: Any, k: str, e: dict) -> "tuple[str, str, Optional[dict]]":
    """Refresh the committed entry and its store's health before judging a live policy wake."""
    try:
        entries = s.entries()
    except (q.Unreachable, q.Torn, OSError):
        return "wait", "its store's current health did not read", None
    cur = entries.get(k)
    if cur is None or q.moved_fields(e, cur):
        return "wait", "its park changed", None
    _clear_claim_caches(q)
    return _policy_judge(q, s, k, cur, entries=entries)


def policy_turn(q: Any, s: Any, k: str, e: dict, until: float) -> "dict | str":
    """S12: prove that this host can claim the Claude fallback for a vendor policy/scope-word park E, and confirm the
    current origin tip before waking E once."""
    on = mark(q, e)
    if on is None:
        return "it is not parked"
    if not SHA.fullmatch(on["tip"]):
        return "its park carries no commit to match on origin"
    row_name = q.hold_mod().describe(e, q.park_of(e))["row"]
    tcode = _tries_code(row_name, on["code"])
    if spent(e, "tries", tcode, on["tip"])["n"] >= POLICY_TRIES:
        return "its one Claude fallback turn is spent"
    verdict, why, turned = _policy_judge(q, s, k, e, entries=_SNAP.get(id(s)), dry=True) if _DRY else _policy_live_judge(q, s, k, e)
    if verdict != "wake" or turned is None:
        return why
    left = max(1, int(min(20, until - time.monotonic()))) if until > time.monotonic() else 0
    if not left:
        return "this pass's time was spent"
    repo = str(q.repo_path(turned.get("repo") or "/nonexistent"))
    branch = str(turned.get("branch") or "")
    sha = q.origin_tip(repo, branch, timeout=left)
    if sha is None:
        return "origin did not answer for %s" % branch
    if not SHA.fullmatch(sha):
        return "origin holds no branch %s" % branch
    if sha != on["tip"]:
        return "the branch moved on origin since it parked"
    if spent(e, "tries", tcode, sha)["n"] >= POLICY_TRIES:
        return "its one Claude fallback turn is spent"
    if not _DRY:
        v2, why2, _ = _policy_live_judge(q, s, k, e)
        if v2 != "wake":
            return why2
    return {"tip": sha, "why": why}


def policy_ask_due(q: Any, s: Any, k: str, e: dict, until: float) -> "dict | str":
    """S12: immediate ask proof for a vendor policy/scope-word park whose Claude fallback is permanently incompatible
    (incompatible hard pin, writes-only pinned host, invalid args, or residual vendor arm)."""
    d = described(q, e, q.park_of(e))
    if not d or d["row"] not in POLICY_ROWS or d["actor"] == q.hold_mod().OWNER or d["deadline"] is None:
        return "not a pending vendor policy park"
    verdict, why, _ = _policy_judge(q, s, k, e, entries=_SNAP.get(id(s)), writes_only=not q.claims_here(), dry=_DRY)
    if verdict != "ask":
        return "its Claude fallback can run" if verdict == "wake" else why
    return _ask_road(q, s, e) or {"why": why}


def _named_key(ask: Any, e: dict, dep: "Optional[dict]") -> str:
    """A note's key: this very park or wait, and the skipper E's put names, as a later put over a wait may name another."""
    return "%s %s" % (request_id(e, dep), _bound(ask, e).get("manager") or "")


def _named_missed(q: Any, ask: Any, e: dict, dep: "Optional[dict]" = None) -> bool:
    """Whether this host found the skipper E's put named not there (`_miss_named`), for this very park or wait, and the word stands."""
    got = q._jread(NAMED_MISSED).get(_named_key(ask, e, dep))
    return isinstance(got, dict) and (got.get("gone") is True or q.now() - q._num(got.get("at")) < NAMED_AGAIN)


def _miss_named(q: Any, e: dict, dep: "Optional[dict]" = None) -> None:
    """Kept on this host alone: the skipper E's put named was not there. Asking again would only put off the hosts that have a
    road to the yard or to that skipper, as each try given back delays the next for all. One read as ended is asked for no more; one whose host
    did not say is asked for again after NAMED_AGAIN."""
    ask, _ = q.helm_ask()
    new = {"at": q.now(), "gone": ask.asklib.skipper_state(_bound(ask, e))[0] == "gone"}

    def keep(d: dict) -> None:
        d[_named_key(ask, e, dep)] = new
        for old in sorted(d, key=lambda r: q._num(q._as_dict(d[r]).get("at")))[:-NAMED_KEEP]:
            del d[old]
    q._jupdate(NAMED_MISSED, keep)


def ask_skipper(q: Any, s: Any, k: str, e: dict, op: dict) -> str:
    """An ask's effect, its reservation OP confirmed: E told to its scope's skipper. `failed` is every end that is not
    Talk's own `sent`, a timed-out post among them, which may have arrived: the next try goes out under the same request id.
    `wait`, its try given back, where this host turned out to have nobody it could tell: it keeps that, and stays from then on."""
    dep = op.get("dep")
    sent, why = tell_skipper(q, s, k, e) if dep is None else tell_skipper(q, s, k, e, dep=dep)
    q.event("redrive-ask", key="%s:%s" % (s.name, k), rid=op["rid"], sent=bool(sent), why=why)
    if sent is None:
        _miss_named(q, e, dep)
    return "sent" if sent else "wait" if sent is None else "failed"


NOTICE_S = 2 * 86400   # s: between the notice of an end and the end, for every other host's pass to look at what it alone holds
SOURCE_S = 60   # s: the read of a brief's sources, a git call to origin and the clone's history; and an end's second look


ON_ORIGIN = "origin's branch holds a brief of its topic"   # the wake's to move
GONE = "origin holds no such branch: the sweep judges one that is gone"
NO_CLONE = "this host has no clone of its repo"
NO_ORIGIN = "its repo has no origin here to read its branch in"
NOTHING = (NO_CLONE, NO_ORIGIN)   # and nothing here holds a brief of it: NO_ORIGIN is said once what this host has was read


def _unread(x: BaseException) -> str:
    """What a brief's failed read X says of it: a reason of this file's own, else its type alone."""
    return str(x) if type(x) is ValueError else "its brief does not read as text" if isinstance(x, ValueError) else \
        "what its brief could come from did not read (%s)" % type(x).__name__


def brief_at(q: Any, repo: Path, commit: str, branch: str, until: float) -> str:
    """The brief a dispatch of BRANCH would read at COMMIT: its path, "" where the tree holds none. The choice is dispatch's
    (`brief_re`, the newest date). ValueError where that cannot be said: a git that did not answer, a folder on the
    way or a newest brief that is a link or no plain file, one that does not read or says nothing."""
    def asked(*args: str) -> str:
        rc, out = q.git_in(repo, *args, timeout=max(1, q._left(until, 20)))
        if rc:
            raise ValueError("git did not read its branch's tree")
        return out
    for folder in ("docs", "docs/handoff"):
        row = asked("ls-tree", commit, "--", folder).split()
        if not row:
            return ""
        if row[1] != "tree":
            raise ValueError("%s is no folder on its branch" % folder)
    topic = re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", branch.rsplit("/", 1)[-1])
    rows = [(path, meta.split()) for meta, _, path in (ln.partition("\t") for ln in asked("ls-tree", commit, "--", "docs/handoff/").splitlines())]
    rows = [x for x in rows if re.fullmatch(r"docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-%s\.md" % re.escape(topic), x[0])]
    if not rows:
        return ""
    path, (file_mode, _, blob) = max(rows)
    if file_mode not in ("100644", "100755"):
        raise ValueError("%s is no plain file on its branch" % path)
    if not asked("cat-file", "blob", blob):
        raise ValueError("%s is empty on its branch" % path)
    return path


def origin_branch(q: Any, e: dict, until: float) -> "tuple[Path, str]":
    """(E's clone here, the commit origin's branch of E names now). ValueError with the reason where either is unread: a
    branch that is gone is the sweep's to judge."""
    repo, branch = q.repo_path(str(e.get("repo") or "/nonexistent")), str(e.get("branch") or "")
    try:
        os.stat(repo / ".git")   # pathlib's exists() says no for a folder this login may not search
    except (FileNotFoundError, NotADirectoryError):
        raise ValueError(NO_CLONE) from None
    if not q.BRANCH_OK.fullmatch(branch):
        raise ValueError("its branch's name does not read")
    if q.no_origin(str(repo), timeout=max(1, q._left(until, 20))):
        raise ValueError(NO_ORIGIN)
    tip = q._fetch_ref_sha(repo, "refs/heads/" + branch, end=until)
    if not tip:
        raise ValueError("origin did not answer for its branch" if tip is None else GONE)
    return repo, tip


def origin_brief(q: Any, e: dict, until: float) -> "tuple[str, str]":
    """(the commit origin's branch of E names now, `brief_at` it), or `origin_branch`'s ValueError."""
    repo, tip = origin_branch(q, e, until)
    return tip, brief_at(q, repo, tip, e["branch"], until)


def brief_wakes(q: Any, s: Any, k: str, e: dict, until: float) -> "dict | str":
    """A missing brief's wake: origin's branch holds one now. What stands in a worktree alone proves nothing."""
    try:
        tip, path = origin_brief(q, e, until)
    except (ValueError, OSError) as x:   # raised on, it would keep this host from its word below too
        return _unread(x)
    return {"why": "origin's branch holds %s now" % path, "tip": tip} if path else "origin's branch still holds no brief of its topic"


def _brief_source(q: Any, e: dict, until: float) -> "tuple[str, str, str]":
    """(origin's tip of E's branch, what a dispatch on this host could bring its brief back from, why that is not known):
    "" and "" where every source was read and none holds. Whatever fails on the way is a reason, never raised."""
    try:
        return _sources(q, e, until)
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except a probe that broke says this host cannot tell, never nothing
        return "", "", _unread(x)


def _sources(q: Any, e: dict, until: float) -> "tuple[str, str, str]":
    """`_brief_source`'s reading. A copy of the branch here is judged as a dispatch takes it: one
    behind origin, or whose every commit origin's branch once held, is moved to it, and one ahead runs as it stands, as does
    any where the repo has no origin."""
    alone = ""
    try:
        tip, path = origin_brief(q, e, until)
    except ValueError as x:
        if str(x) != NO_ORIGIN:
            raise
        tip, path, alone = "", "", NO_ORIGIN
    repo, branch, at = q.repo_path(e["repo"]), e["branch"], tip
    if path:
        return tip, "", ON_ORIGIN

    def asked(*args: str) -> "tuple[int, str]":
        rc, out = q.git_in(repo, *args, timeout=max(1, q._left(until, 20)))
        if rc not in (0, 1):
            raise ValueError("git did not read this host's copy of its branch")
        return rc, out.strip()
    own = asked("rev-parse", "-q", "--verify", "refs/heads/%s^{commit}" % branch)[1]
    if alone and not own:
        return "", "", alone
    if own and own != tip and (alone or asked("merge-base", "--is-ancestor", own, tip)[0]):
        if not alone and asked("merge-base", "--is-ancestor", tip, own)[0]:
            stale = q.common.load_source("redrive_stalecopy", str(Path(__file__).resolve().parent / "stalecopy.py"))
            if stale.unseen(str(repo), own, asked("merge-base", own, tip)[1] or tip, branch, timeout=max(1, q._left(until, 20)))[0] != []:
                return tip, "", "this host's copy of its branch went its own way"
        else:
            at = own
            if brief_at(q, repo, own, branch, until):
                return tip, "this host's copy of its branch", ""
    rc, said = _restorable(q, repo, branch, at, max(1, q._left(until, SOURCE_S)))
    return tip, said if rc == 0 else "", "" if rc == 0 else alone if rc == 3 else "whether its brief can be restored could not be told (%s)" % said.split(
        "could not be told: ", 1)[-1]


def brief_kept(q: Any, s: Any, k: str, e: dict, until: float) -> "dict | str":
    """This host's word on an end some host gave notice of. Against it: a dispatch here can restore the brief, or this host
    could not tell (an origin that did not answer it, a tree or a source that did not read, a probe that broke), said anew
    where its reason changed. That it holds nothing, no clone included, where it had a word standing or the entry names it.
    The commit is the notice's own: a host that cannot read origin knows no other."""
    me, n = q.host_name(), e["redrive_end"]
    own = n["kept"].get(me)
    _, held, unread = _brief_source(q, e, until)
    if unread in (ON_ORIGIN, GONE):
        return unread
    if held or (unread and unread not in NOTHING):
        why = "a dispatch on this host can restore its brief from %s" % held if held else unread
        same = q.hold_mod().park_why(why, "no-brief")[:200] == own   # as `operation` and `_keep` write it
        return "its word against the end stands" if same else {"why": why, "tip": n["tip"]}
    if own or (own is None and me in named_hosts(q, e)[0]):
        return {"why": unread or "nothing here could restore its brief", "tip": n["tip"], "clear": True}
    return "nothing here could restore it"


def brief_gone(q: Any, s: Any, k: str, e: dict, until: float) -> "dict | str":
    """A missing brief's end, as far as this host can tell: origin's branch holds none, and every source a dispatch here
    restores one from was read and holds none. Whatever does not read keeps the park. The other hosts' own sources are
    theirs to say, from the notice on (`_end`, `_keep`)."""
    tip, held, unread = _brief_source(q, e, until)
    if held or unread:
        return unread or "a dispatch can restore its brief from %s" % held
    return {"why": "no brief came to its branch, and nothing here could restore one", "tip": tip, "void": voided(q, e)}


def _restorable(q: Any, repo: Path, branch: str, tip: str, timeout: float) -> "tuple[Optional[int], str]":
    """`build-review restorable`: (its exit, the last line it printed), the exit None where it was ended at TIMEOUT."""
    p = subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "build-review"), "restorable", str(repo), branch, "--tip", tip],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                         start_new_session=True)
    ended = False
    try:
        out, _ = p.communicate(timeout=timeout)
        ended = True
    except subprocess.TimeoutExpired:
        return None, "its time ran out"
    finally:
        if not ended:   # its git, which may hold the pipe, goes with it
            q._kill_pg(p.pid, p)
            p.stdout.close()
    return p.returncode, (out.strip().splitlines() or ["it said nothing"])[-1][:200]


ASK = Handler("send", ask_due, ask_skipper)
TRANSIENT = Handler("wake", transient_wake)
POLICY_WAKE = Handler("wake", policy_turn)
POLICY_ASK = Handler("send", policy_ask_due, ask_skipper)
# the rows with nothing but an ask: holdcode's skipper rows (a case holds the two equal), and a vendor hold its remedy missed
ASK_ROWS = ("no-commit", "prompt-cap", "other", "landing-timeout", "landing-stopped", "landing-proof-missing", "review-stopped", "unproved",
            "review-unread", "never-started", "reservation expired", "unclaimed", "retired", "refused-for-good", "refused for good", "no-host",
            "no-branch", "queue-refused", "max-depth", "principal", "vendor-preflight", "work-unreadable", "budget", "remedy-spent",
            "wake-spent", "unclassified", "after", "merge", "sandbox")
# a holdcode row: its moves, the first the ledger would take now made. A step adds its own once whole. ASK is
# for a row no machine moves: an overdue one of the sweep's is asked by `card_or_ask`
HANDLERS: "dict[str, tuple[Handler, ...]]" = {name: (ASK,) for name in ASK_ROWS}
HANDLERS["transient"] = (TRANSIENT, ASK)
for _name in EXISTING_ROWS:
    HANDLERS[_name] = (Handler("wake", existing_wake), ASK)
HANDLERS["tip-held"] = (Handler(END, existing_wake), ASK)
HANDLERS["no-brief"] = (Handler("wake", brief_wakes), Handler(KEEP, brief_kept), Handler(END, brief_gone))
for _name in POLICY_ROWS:
    HANDLERS[_name] = (POLICY_WAKE, POLICY_ASK, ASK)


SEEN = "redrive-sweep.json"   # in qdir(): when a sweep last reached its park pass here, switched on and held by nothing
SEEN_S = 2 * 3600   # s: a sweep starts every 10 min and a loaded host's pass has run past 40


def vouches(common: Any, qb: Any, road: str) -> Optional[str]:
    """None when this host's sweep moves parks by the lander's ROAD, else why not (autofinish-run's sweep_vouches). A
    road no HANDLERS row starts by is served nowhere, whatever the switch says."""
    if not road or not any(h.road == road for moves in HANDLERS.values() for h in moves):
        return "no park handler serves the %s road" % (road or "unnamed")
    mode, bad = qb.parse_limit(MODE, *common.config_read(MODE))
    if bad or mode != "on":
        return "%s is not on here" % MODE
    try:
        at = json.loads((Path.home() / "Library/Caches/run-seed/queue" / SEEN).read_text(encoding="utf-8"))["at"]
        age = time.time() - at
    except (OSError, ValueError, TypeError, KeyError):
        return "no sweep's park pass has run here"
    return None if -60 <= age <= SEEN_S else "no sweep's park pass has run here for %d min" % (age // 60)


def _seen(q: Any) -> None:
    p = q.qdir() / SEEN
    tmp = p.with_name(".%s.%d.tmp" % (p.name, os.getpid()))
    tmp.write_text(json.dumps({"at": time.time()}), encoding="utf-8")
    os.replace(tmp, p)


def brake(q: Any) -> str:
    """Why nothing may be probed or moved for the studio brake, "" only where it is known to be off. wharf's own reading
    lets a start go where a probe fails; here a configured job that cannot be read holds the pass."""
    unread = "whether the studio brake holds could not be told (%s)"
    if os.path.lexists(q.common.CONFIG / "wharf-runs/builder-source"):
        return unread % "a builder's own home shows none of its owner's"   # the owner's pass reaches the same parks
    try:
        os.stat(os.path.join(os.path.expanduser("~"), BRAKE_FILE))
        return "the studio brake holds (its file is there)"
    except FileNotFoundError:
        pass
    except OSError as x:
        return unread % type(x).__name__
    lines, why = q.common.config_read(BRAKE_KEY)
    if why:
        return unread % (BRAKE_KEY + " does not read")
    if not lines:
        return ""

    launchctl = os.environ.get("WHARF_LAUNCHCTL") or (q.LAUNCHCTL if sys.platform == "darwin" else "")
    if not launchctl:
        return ""   # the key names a launchd job, and only a Mac has those to stop

    def ran(*argv: str) -> str:
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=20)
        return r.stdout if r.returncode == 0 else ""
    try:
        job = ran(launchctl, "list", lines[0])
        pid = re.search(r'"PID"\s*=\s*(\d+);', job)
        stat = ran("ps", "-o", "stat=", "-p", pid.group(1)).strip() if pid else ""
    except (OSError, subprocess.SubprocessError) as x:
        return unread % type(x).__name__
    if not job.strip():
        return unread % "launchctl does not list its job"
    if pid and not stat:
        return unread % "its process does not read"
    return "the studio brake holds (its job is stopped)" if stat.startswith("T") else ""   # a job with no process has none stopped


def stands(q: Any, whole: bool = True) -> str:
    """Why this host's pass may do nothing now, "" when it may. WHOLE asks the host's own standing too, as its claim does."""
    why = brake(q) or ("this Mac is in a DarkWake" if q.dark_wake() else "")
    if why or not whole:
        return why
    mode, mode_why = q.queue_mode_read()
    if not q.claims_here():
        return mode_why or "this host's queue-mode is writes"
    if mode_why or mode != "claim":
        return mode_why or "this host's queue-mode is %s" % mode
    return _stands_retired(q)


def _stands_retired(q: Any) -> str:
    if q.common.config_read(HOME_KEY)[1]:
        return "whether this host is retired could not be told"   # retirement_view reads such a key as no home, so no register
    try:
        try:
            retired = q.retirement_view()
        except q.Unreachable:
            retired = q.retirement_view(cached=True)
    except (q.Unreachable, q.Torn):
        return "whether this host is retired could not be told"
    return "this host is retired" if q.host_name() in retired else ""


def _stands_writes(q: Any) -> str:
    """Standing check for S12's narrow writes-only pass: brake, DarkWake, positively read local `writes`, and retirement."""
    why = stands(q, whole=False)
    if why:
        return why
    mode, mode_why = q.queue_mode_read()
    if mode_why or mode != "writes" or q.claims_here():
        return mode_why or "this host's queue-mode is not writes"
    return _stands_retired(q)


def _changed(q: Any, mode: str, writes_only: bool = False) -> str:
    """Why a pass that began in MODE stops now, "" when it goes on: what this machine alone answers, so it is asked last."""
    why = stands(q, whole=False)
    if why:
        return why
    if writes_only:
        if q.claims_here() or q.queue_mode_read()[0] != "writes":
            return "this host's queue-mode changed"
    else:
        qm, qm_why = q.queue_mode_read()
        if not q.claims_here():
            return qm_why or "this host's queue-mode is writes"
        if qm_why or qm != "claim":
            return qm_why or "this host's queue-mode is %s" % qm
    return "%s changed" % MODE if q.queue_limit(MODE) != mode else ""


def _mine(q: Any, d: dict) -> bool:
    """Whether a pass may look at a park of row D: neither the owner's nor built work, which is shown, never moved."""
    return d["actor"] != q.hold_mod().OWNER and not d.get("built") and d["deadline"] is not None


def _apart(q: Any, s: Any, k: str, e: dict, read: list) -> str:
    """Why parked E may not be the whole of its job, "" when READ, every store that answered, shows nothing else of it. A
    store that did not read holds back only the jobs that are also in it."""
    if e.get("fallback_store") and e["fallback_store"] not in [st.name for st, _ in read]:
        return "its shared store did not read"
    for st, entries in read:
        for ok, o in entries.items():
            if (st.name, ok) != (s.name, k) and e.get("job_id") and o.get("job_id") == e["job_id"] and o.get("state") != q.TRANSFERRING \
                    and q.ledger_state(o) != q.DONE:
                return "another store or key holds this job too"
    return ""


def _moves_elsewhere(q: Any, s: Any, k: str, e: dict, read: list) -> bool:
    """Whether another copy of parked E's job, in a store that answered, still moves it, so its card can wait. `_apart` is
    a move's rule: a shared store that does not read, or a second parked copy, moves nothing and holds no card."""
    return any((st.name, ok) != (s.name, k) and e.get("job_id") and o.get("job_id") == e["job_id"]
               and o.get("state") != q.TRANSFERRING and q.ledger_state(o) not in (q.DONE, q.PARKED)
               for st, entries in read for ok, o in entries.items())


def propose(q: Any, s: Any, k: str, e: dict, read: list, until: float, skip_send: bool = False, only: str = "",
            writes_only: bool = False, dry: bool = False,
            deps: "Optional[list]" = None) -> "tuple[Optional[dict], Optional[Handler], str, int]":
    """(op, its handler, why not, the next try's time or 0) for parked E or queued E behind dead DEPS: the first move of
    its row that is proved and that the ledger would take as E stands. The ledger's own reducer is asked before the proof
    too, for a commit nobody tried, so a park whose delay, wakes or attempts hold it costs no probe. SKIP_SEND: leave
    `send` to `card_or_ask` once overdue. ONLY: that act alone. WRITES_ONLY: permit only S12's immediate incompatibility send on a hard-pinned vendor-policy park.
    DRY: read-only proof."""
    global _DRY
    apart, due = _apart(q, s, k, e, read), 0
    why = apart
    park = None if e.get("state") == "queued" else q.park_of(e)   # a job behind a dead branch has no park
    row_name = q.hold_mod().describe(e, park)["row"]
    entries = next((es for st, es in read if st is s), None)
    prev, prev_dry = _SNAP.get(id(s)), _DRY
    if entries is not None:
        _SNAP[id(s)] = entries
    _DRY = dry
    try:
        for h in HANDLERS.get(row_name, ()):
            if (apart and h.act != KEEP) or (writes_only and h is not POLICY_ASK) or (skip_send and h.act == "send") or (only and h.act != only):   # a word moves nothing
                continue
            if h.act == "wake" and row_name not in EXISTING_ROWS and not q._whole(e.get("park_gen")):   # those keep their own reducers; a generic wake needs the generation
                why = "its park is older than the record of whether its run had built: a person's put moves it"   # number_park, S4
                continue
            targets = deps if (h.act == "send" and deps is not None) else [None]
            stays, near = why, (0, "")   # NEAR: the soonest dead dependency's time and its own reason
            for dep in targets:
                got: Any = ({"dep": dep} if dep is not None else {}) if h.act == "send" else {"tip": UNTRIED, "void": voided(q, e)} if h.act == END else {"tip": UNTRIED}
                for proof in (False, True):
                    if proof:
                        got = h.prove(q, s, k, e, until, **({"dep": dep} if dep is not None else {}))
                        if not isinstance(got, dict):
                            cand = got if isinstance(got, str) and got else "its proof does not read"
                            if h.act == END and cand == ON_ORIGIN:
                                cand = stays or cand   # why its wake does not take it
                            if dep is None or cand != "refused: delivered already" or not why:
                                why = cand
                            break
                    op = operation(q, s, k, e, h.act, **got)
                    took, cand = apply(q, copy.deepcopy(e), op)
                    if not took:
                        if h is ASK and stays and described(q, e, park, s=s)["actor"] == q.hold_mod().SWEEP_ACT:
                            cand = stays   # the pass's own move still stands: what that waits for, never the ask's own spend
                        elif h.act in (KEEP, END) and cand.startswith(NOT_DUE):
                            cand = stays or cand   # what its wake waits for, which is asked at every pass
                        elif cand.startswith(NOT_DUE):
                            book = BOOK[h.act]
                            bcode = op["code"] if book == "relays" else _tries_code(row_name, op["code"])
                            limit = TRIES if book == "relays" else _tries_max(row_name)
                            bucket = wait_key(dep) if dep is not None else (op.get("tip") or NO_TIP)
                            at = next_at(q, e, book, bcode, bucket, limit) or 0
                            due = min(due or at, at) if at else due   # the soonest of the row's moves
                            near = (at, cand) if dep is not None and at and not 0 < near[0] <= at else near
                        if dep is None or cand != "refused: delivered already" or not why:
                            why = cand
                        break
                else:
                    if h.act == END and cand == "noticed":   # the ledger's own answer, for the dry line, the log and the listing
                        op["why"] = "notice, two days before its end: " + op["why"]
                    return op, h, "", 0
            why = near[1] or why
            if h.act == KEEP or (stays and ((h is ASK and why == _NO_ASK_YET)
                                            or (h is POLICY_ASK and why in ("its Claude fallback can run", "not a pending vendor policy park")))):
                why = stays   # no source here to speak of, or a fallback ask that did not apply, is no reason of its own
    finally:
        _DRY = prev_dry
        if prev is None:
            _SNAP.pop(id(s), None)
        else:
            _SNAP[id(s)] = prev
    return None, None, why, due


def mended(q: Any, e: dict, k: str, read: list) -> "tuple[dict, dict]":
    """(E, or E with its spend whole; the fields that make it so, {} for none), nothing written: a job's local fallback that parked here before its spend was read from its shared store
    never goes home while it is parked (migrate_local moves queued entries alone), so that store's copy, frozen meanwhile, is read now."""
    rec = e.get("redrive")
    if e.get("state") != q.PARKED or not isinstance(rec, dict) or "unread" not in rec or not e.get("fallback_store"):
        return e, {}
    cur = next((es.get(k) for st, es in read if st.name == e["fallback_store"] and q.same_url(getattr(st, "url", ""), e.get("fallback_url"))), None)
    if not cur or cur.get("id") != e.get("id") or cur.get("state") != q.TRANSFERRING:
        return e, {}
    new = copy.deepcopy(e)
    reread(new, cur)
    if "unread" in (new.get("redrive") or {}):
        return e, {}
    fields = {"redrive": new.get("redrive"), "park_gen": new.get("park_gen"),   # one numbering for both copies, as fallback_spend's
              "lease_n": max(q._whole(e.get("lease_n")), q._whole(cur.get("lease_n")))}
    return {f: v for f, v in dict(new, **fields).items() if v is not None or f not in fields}, fields   # as the store's `set` leaves it


def mend(q: Any, s: Any, k: str, e: dict, read: list) -> "dict | None":
    """E as the store holds it once its spend is whole, or None where it is this park no more."""
    fields = mended(q, e, k, read)[1]
    if not fields:
        return e
    s.do([{"op": "set", "key": k, "fields": fields, "at": q.now(),
           "cond": {"id": e["id"], "state": q.PARKED, "park": e["park"], "redrive": e["redrive"]}}],
         "its spend read from %s" % e["fallback_store"], defer=False)
    now = s.entries().get(k) or {}
    return now if now.get("id") == e["id"] and now.get("state") == q.PARKED and now.get("park") == e["park"] else None


def settle(q: Any, s: Any, k: str, rid: str, result: str, card: bool = False) -> str:
    """Reservation RID closed with RESULT, asked again while no answer comes: its id fences it. One left open is said."""
    got = "unconfirmed"
    for n in range(3):
        if n:
            time.sleep(1)
            if hasattr(s, "down_key"):
                q._DOWN.pop(s.down_key(), None)   # or this ask is answered from the last one's failure, and never made
        try:
            e = s.entries().get(k)
        except (q.Unreachable, q.Torn, OSError):
            continue
        more = {"for_act": "card"} if card else {}
        got = commit(q, s, operation(q, s, k, e, "close", rid=rid, result=result, **more)) if e else "gone"
        if got != "unconfirmed" and not got.startswith("busy transferring"):
            break
    if not card and (got == "gone" or got.startswith("busy transferring")):   # a move took the queued job along, reservation and all
        to = _moved_to(q, s, k, rid)
        if to is not None:
            return settle(q, to, k, rid, result)
    if got not in ("closed", "closed already", "stale", "gone", "moved"):
        q.event("redrive-open", key="%s:%s" % (s.name, k), rid=rid, result=result, why=got)
    return got


def _moved_to(q: Any, s: Any, k: str, rid: str) -> Any:
    """The other store whose copy of the job S held under K goes on with send reservation RID: its scope's (migrate_local), or
    this host's own folder (local_fallback_put). None where no store shows it."""
    for st in q.stores():
        with contextlib.suppress(q.Unreachable, q.Torn, OSError):
            e = st.entries().get(k) if st.name != s.name else None
            held = ((e or {}).get("redrive") or {}).get("held") or {}
            if (held.get("send") or {}).get("rid") == rid and e.get("state") != q.TRANSFERRING:
                return st
    return None


def _card_kept(q: Any, e: dict, op: dict) -> str:
    """Why card reservation OP may not emit a card for E, read back."""
    rc = e.get("redrive_card")
    if not isinstance(rc, dict) or rc.get("rid") != op["rid"] or rc.get("state") != "pending" or rc.get("host") != op["host"]:
        return "its reservation is gone"
    on = mark(q, e)
    if on is None or rc.get("park") != on:
        return "its park changed"
    if carded(q, e):
        return "its park is carded already"
    d = q.hold_mod().describe(e, q.park_of(e))
    return "" if (_mine(q, d) or immediate_card(q, e)) else "its park is no longer the pass's"


def _no_logbook_road(q: Any) -> str:
    """Why this host cannot file a card in the logbook it is configured for; "" where it can, or where no logbook is set
    (its card is then the line in queue.jsonl). The fleet shares the reservation: such a host leaves it to a peer."""
    lines, why = q.common.config_read("helm/logbook-repo")   # an unreadable key is no "not set"
    if why and not lines:
        return "no logbook road: helm/logbook-repo does not read (%s)" % why
    if not lines:
        return ""
    mod, why = q.helm_ask()
    return "" if mod is not None else "no logbook road: %s" % why


def _filed(q: Any, qid: str, own: str) -> bool:
    """Whether this host's card of QID under mark OWN went out: its mark stands (either OWN or a pre-S25 plain prefix
    that suppressed re-emission) and so does the note made after it."""
    seen = q.cards_seen()
    if seen.get(qid + "#queue-parked filed") != own:
        return False
    return seen.get(qid + "#queue-parked") in ("queue-parked " + own, "queue-parked " + own.rsplit(" ", 1)[0])


def _uncard_own(q: Any, qid: str, own: str) -> None:
    """Forget the `queue-parked` mark OWN of QID on this host; another park's mark, written meanwhile, stays."""
    if q.cards_seen().get(qid + "#queue-parked") == "queue-parked " + own:
        q.uncard(qid, "queue-parked")


@contextlib.contextmanager
def _card_emitter(q: Any, s: Any, k: str, e: dict) -> "Iterator[bool]":
    """Hold this host's emitter for one exact park through its filing and close. A dead emitter releases the lock;
    its pending reservation alone cannot distinguish it from an active settlement. Keep the lock's inode stable."""
    identity = json.dumps([s.name, k, mark(q, e)], sort_keys=True).encode("utf-8")
    name = "redrive-card-%s.lock" % hashlib.sha256(identity).hexdigest()
    q.qdir().mkdir(parents=True, exist_ok=True)
    with open(q.qdir() / name, "a", encoding="utf-8") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def _issue_card(q: Any, s: Any, k: str, e: dict, dry: bool = False, by: str = "sweep",
                immediate: bool = False, host: str = "", why: str = "", then: str = "") -> str:
    """Reserve `redrive_card`, emit one `queue-parked` card and close the reservation. On `stale` or a failed logbook
    write, emit no `redrive-card` event and drop this card's own mark from `cards.json`; an `unconfirmed` close keeps the
    mark and the record for reconciliation. `unconfirmed` is also the answer where the reservation got none (nothing sent).
    IMMEDIATE: settlement's owner-card path in every mode, bypassing `stands` and the brake so builders and writes-only
    hosts still card. The local emitter lock also excludes same-host recovery while the logbook call is active."""
    if dry:
        return _issue_card_locked(q, s, k, e, dry, by, immediate, host, why, then)
    try:
        with _card_emitter(q, s, k, e) as alone:
            if not alone:
                return "busy: a card of it is being emitted here"
            return _issue_card_locked(q, s, k, e, dry, by, immediate, host, why, then)
    except OSError as x:
        return "held: its card emitter could not complete (%s)" % type(x).__name__


def _issue_card_locked(q: Any, s: Any, k: str, e: dict, dry: bool, by: str,
                       immediate: bool, host: str, why: str, then: str) -> str:
    """Reserve, emit and close with this host's emitter held, or predict a dry card without taking the lock."""
    no_road = _no_logbook_road(q)
    if no_road:
        return "held: " + no_road
    op = operation(q, s, k, e, "card", why=q.hold_mod().describe(e, q.park_of(e))["cause"], by=by)
    if dry:
        took, why_r = apply(q, copy.deepcopy(e), op)
        return commit(q, s, op, dry=True) if took else why_r
    got = commit(q, s, op)
    if got != "reserved":
        if got == "unconfirmed":
            settle(q, s, k, op["rid"], "failed", card=True)
        return got
    cur: dict = {}
    try:
        why_held = "" if immediate else stands(q)
        if not why_held:
            cur = s.entries().get(k) or {}
            why_held = _card_kept(q, cur, op) or ("" if immediate else _changed(q, "on"))
    except Exception as x:   # noqa: BLE001  # cq: broad-except nothing goes out on a read that failed
        why_held = "its reservation did not read back (%s)" % type(x).__name__
    if why_held:
        settle(q, s, k, op["rid"], "wait", card=True)
        return "held: " + why_held
    qid, park, own = "%s:%s" % (s.name, k), q.park_of(cur), card_mark(q, cur)
    d_cur = q.hold_mod().describe(cur, park)
    owner = immediate_card(q, cur)
    relay = "" if owner else (cur.get("redrive_card") or {}).get("relay") or _relay_state(q, cur)
    pby = q.land_park_host(cur)
    notes = {"delivered": "skipper was told", "exhausted": "skipper relay exhausted",
             "unread": "skipper relay spend unread", "tried": "skipper relay tried, not confirmed",
             "unasked": "no skipper is known to be told"}
    card_then = (" (past its %d h bound; %s)" % (d_cur["deadline"] // 3600, notes.get(relay, "skipper relay " + relay))
                 if d_cur.get("deadline") else then)
    if not _filed(q, qid, own):
        _uncard_own(q, qid, own)   # a pass cut while it filed left the mark, which would pass this card for said
    try:
        emitted = q.park_card(s, k, cur, pby if pby not in ("", "-") else (host or q.host_name()),
                              park.get("why") or park.get("reason") or why or d_cur["cause"],
                              q._whole(park.get("at")), code=park.get("code") or None, then=card_then, overdue=True, mark=own)
    except (Exception, SystemExit):   # noqa: BLE001  # cq: broad-except a card failure releases the reservation
        emitted = False
    if emitted is False:
        _uncard_own(q, qid, own)
        settle(q, s, k, op["rid"], "failed", card=True)
        return "failed"
    q.card_note(qid, "filed", own)
    closed = settle(q, s, k, op["rid"], "carded", card=True)
    if closed in ("closed", "closed already"):
        q.event("redrive-card", key=qid, rid=op["rid"], code=op["code"], why=op["why"], tip=op.get("tip"),
                **({"relay": relay} if relay else {}))
        return "carded"
    if closed == "stale":
        _uncard_own(q, qid, own)
    return closed


def _reconcile_card(q: Any, s: Any, k: str, e: dict, rc: dict) -> str:
    """Close this host's filed pending card under the emitter lock, revalidating its park, reservation and evidence.
    A stale close never clears a successful filing: the same park's mark may now belong to a replacement emitter."""
    try:
        with _card_emitter(q, s, k, e) as alone:
            if not alone:
                return "busy: a card of it is being emitted here"
            cur = s.entries().get(k) or {}
            fresh = _reconcilable_card(q, s, k, cur)
            if mark(q, cur) != mark(q, e) or not fresh or fresh["rid"] != rc["rid"]:
                return "stale"
            qid, on = "%s:%s" % (s.name, k), fresh["park"]
            closed = settle(q, s, k, fresh["rid"], "carded", card=True)
            if closed in ("closed", "closed already"):
                why = q.hold_mod().describe(cur, q.park_of(cur))["cause"]
                tip = on.get("tip") if SHA.fullmatch(str(on.get("tip") or "")) else None
                relay = "" if immediate_card(q, cur) else fresh.get("relay") or _relay_state(q, cur)
                q.event("redrive-card", key=qid, rid=fresh["rid"], code=on.get("code") or "other",
                        why=why, tip=tip, **({"relay": relay} if relay else {}))
                return "carded"
            return closed
    except (q.Unreachable, q.Torn, OSError) as x:
        return "held: its card reconciliation could not complete (%s)" % type(x).__name__


def _kept(q: Any, e: dict, op: dict) -> str:
    """Why reservation OP may not go out for E, read back: "" while it stands on the same park or wait identity, still
    not the owner's, and nothing on the entry stops it."""
    hold = ((e.get("redrive") or {}).get("held") or {}).get(op["act"]) or {}
    if hold.get("rid") != op["rid"]:
        return "its reservation is gone"
    if "dep" in op:
        if e.get("state") != "queued" or not same_wait(e, hold.get("park"), wait_mark(q, e, op["dep"])):
            return "its wait changed"
        return "a run of it may still be live" if e.get("running_on") or e.get("claimed_by") else ""
    if e.get("state") != q.PARKED or hold.get("park") != mark(q, e):
        return "its park changed"
    d = q.hold_mod().describe(e, q.park_of(e))
    if not _mine(q, d):
        return "its park is no longer the pass's"
    return _unsafe(q, e, "start", d["row"]) if op["act"] == "start" else ""


def _after_kept(q: Any, s: Any, k: str, e: dict, op: dict) -> "tuple[str, dict]":
    """Recheck all accessible stores, the fresh successor record, the predecessor record(s) and fresh origin before
    sending an `after` ask (S18): (what holds it or "", the entry to send it from). The wait may have been put again since E
    was read, by another skipper."""
    dep = op.get("dep")
    if not dep:
        return "", e
    registry = q.common.read_registry()
    if registry[1]:
        return "the scope registry does not read", e
    reg, say = registry[0] or {}, scanner(q, registry)
    fresh_read, unread = snapshots(q, registry, say)
    if unread:
        return "not every store read", e
    fresh_e = next((entries.get(k) for st, entries in fresh_read if st.name == s.name), None)
    if not isinstance(fresh_e, dict):
        return "its wait changed", e
    still = _kept(q, fresh_e, op)
    if still:
        return still, e
    apart = _apart(q, s, k, fresh_e, fresh_read)
    if apart:
        return apart, e
    at, lm = q.common.scope_resolver(reg), q.landed_mod()
    try:
        own = _entry_repo(q, lm, fresh_e.get("repo"))
    except ValueError:
        return "its repo does not read", e
    w = lm.after_word(dep["after"])
    if not w:
        return "its dependency does not read", e
    lm.forget_heads(lm.after_repo(dep["after"], own) if w[0] else own, w[1])
    dead: dict = {}
    judged: dict = {}
    _, untold, _ = ended_unlanded(q, s, k, fresh_e, fresh_read, at, q.now(), dead, reg, lambda d: d["after"] == dep["after"], judged)
    _probed(q, judged)   # the pass goes by what was seen last
    unsaid = next((x for x in untold if x.startswith(dep["after"] + ": ")), "")
    return "" if dead.get(dep["after"]) == dep else say(unsaid) or "its dead predecessor changed", fresh_e


def _policy_ask_recheck(q: Any, s: Any, k: str, e: dict, writes_only: bool, entries: "Optional[dict]" = None) -> str:
    """Recheck mode, pin and permanent incompatibility on re-read entry E after reservation."""
    _clear_claim_caches(q)
    if writes_only and (_pin_of(e) != q.host_name() or q.claims_here() or q.queue_mode_read()[0] != "writes"):
        return "its mode or pin changed"
    verdict, _, _ = _policy_judge(q, s, k, e, entries=entries, writes_only=writes_only)
    return "" if verdict == "ask" else "its incompatibility no longer stands"


def act(q: Any, s: Any, k: str, op: dict, h: Handler, used: "list[int]", writes_only: bool = False,
        entries: "Optional[dict]" = None) -> str:
    """What became of OP; USED[0] counts it where it is one of the pass's actions. A wake ends with its write. So does an end, whose
    whole proof is read again first, and only the same commit's counts: an intent or a receipt may have come since. A start or a send goes out
    only from its own confirmed reservation, read back on the park or wait it was made for, with this host's standing asked before
    that read and the brake and the switch after it. It is counted before its write, so a fault after one leaves it counted."""
    if h.prove is existing_wake:
        q.landed_mod().forget_heads(str(q.repo_path(op["was"]["repo"])), op["was"]["branch"])
        again = h.prove(q, s, k, op["was"], time.monotonic() + FIRST_S)
        why = again if isinstance(again, str) else "its proof changed" if any(
            again.get(f) != op.get(f) for f in ("tip", "tips", "verdict")) else ""
        if not why and op["act"] == "wake" and q.hold_mod().describe(op["was"], q.park_of(op["was"]))["row"] in HANDBACK_ROWS \
                and q.branch_live_here(k, q.records()):
            why = "a run of this branch is live here"
        why = why or _changed(q, "on")
        if why:
            return "held: " + why
    elif h is POLICY_WAKE:
        why = _changed(q, "on", writes_only=False)
        if not why:
            again = policy_turn(q, s, k, op["was"], time.monotonic() + SOURCE_S)
            why = again if isinstance(again, str) else "" if again["tip"] == op["tip"] else "its branch moved"
            why = why or _changed(q, "on", writes_only=False)
        if why:
            return "held: " + why
    elif op["act"] == END:
        again = h.prove(q, s, k, op["was"], time.monotonic() + SOURCE_S)
        why = again if isinstance(again, str) else "" if again["tip"] == op["tip"] else "its branch moved"
        why = why or _changed(q, "on")
        if why:
            return "held: " + why
    used[0] += 1
    got = commit(q, s, op)
    if got not in (("queued", q.DONE, "unconfirmed") if op["act"] in ("wake", KEEP, END) else ("reserved", "unconfirmed")):
        used[0] -= 1   # refused, or a word, which is no action
        return got
    if op["act"] in ("wake", KEEP, END):
        return got
    if got == "unconfirmed" or h.effect is None:
        # it may have landed: nothing went out for it, and a send's own word for that holds its card (`card_or_ask`)
        settle(q, s, k, op["rid"], "unconfirmed" if got == "unconfirmed" and op["act"] == "send" else "failed")
        return got if h.effect else "failed: no effect is built"
    e: dict = {}
    all_entries: "Optional[dict]" = None
    try:
        why = _stands_writes(q) if writes_only else stands(q)
        if not why:
            all_entries = s.entries()
            e = all_entries.get(k) or {}
            why = _kept(q, e, op)
            if not why:
                why, e = _after_kept(q, s, k, e, op)
            why = why or _changed(q, "on", writes_only=writes_only)
            if not why and h is POLICY_ASK:
                why = _policy_ask_recheck(q, s, k, e, writes_only, entries=all_entries)
    except Exception as x:   # noqa: BLE001  # cq: broad-except nothing goes out on a read that failed
        why = "its reservation did not read back (%s)" % type(x).__name__
    if why:
        settle(q, s, k, op["rid"], "wait")   # a hold is no try: nothing went out
        return "held: " + why
    prev_snap = _SNAP.get(id(s))
    if all_entries is not None:
        _SNAP[id(s)] = all_entries
    try:
        result = h.effect(q, s, k, e, op)
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except it may have gone out: the reservation stands
        result, why = None, " (%s)" % type(x).__name__
    finally:
        if prev_snap is None:
            _SNAP.pop(id(s), None)
        else:
            _SNAP[id(s)] = prev_snap
    if result not in CLOSES[op["act"]]:
        q.event("redrive-open", key="%s:%s" % (s.name, k), rid=op["rid"], why="its end is not known" + why)
        return "its end is not known" + why
    settle(q, s, k, op["rid"], result)
    return result


@contextlib.contextmanager
def _alone(q: Any) -> "Iterator[bool]":
    """Whether this is the host's only pass: the sweep's and a hand's never share a cap or a place to go on from."""
    q.qdir().mkdir(parents=True, exist_ok=True)
    with open(q.qdir() / "redrive.lock", "a", encoding="utf-8") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def _resume(q: Any, row: "Optional[list]" = None, save: bool = False) -> list:
    """Where the last pass's time ran out: the first ROW it did not look at, kept here (SAVE; None once a pass saw them all)."""
    p = q.qdir() / "redrive-next.json"
    if not save:
        at = q._jread(p.name).get("from")
        return at if isinstance(at, list) and [type(x) for x in at] in ([int, str, str], [float, str, str]) else []
    if row or p.exists():
        tmp = p.with_name(".%s.%d.tmp" % (p.name, os.getpid()))
        tmp.write_text(json.dumps({"from": row} if row else {}), encoding="utf-8")
        os.replace(tmp, p)
    return []


def chosen(q: Any, read: list, unread: list, say: Any, registry: tuple, on: bool = False, writes_only: bool = False) -> list:
    """[(when it parked, its store's name, its key, the store, the entry)] of every row a handler may look at, plus
    every uncarded overdue non-owner park and (when ON) each local reconcilable card and uncarded immediate owner park,
    oldest first across the stores; a queued job behind another branch by its queue time, once a step can move one.
    WRITES_ONLY: only permitted vendor-policy build parks hard-pinned to this host (S12)."""
    rows, whole, t, h = [], not unread, q.now(), q.host_name()   # a store unread, as the listing judges it: a malformed entry met below hides nobody else
    reg = registry[0] or {}
    ended = {p["branch"] for _, entries in read for p in entries.values()   # a branch with no ended job is proved dead by nothing
             if isinstance(p, dict) and isinstance(p.get("branch"), str) and p.get("state") in (q.DONE, "ended")}
    for s, entries in read:
        for k, e in entries.items():
            try:
                park = q.park_of(e)
                if writes_only:
                    if q.ledger_state(e) != q.PARKED or e.get("state") != q.PARKED or e.get("kind") == q.FINISH:
                        continue
                    d = q.hold_mod().describe(e, park)
                    if d["row"] in POLICY_ROWS and _mine(q, d) and _pin_of(e) == h and not _fenced_off(q, s, e, reg):
                        rows.append((q._num(park.get("at")), s.name, k, s, e))
                    continue
                if q.ledger_state(e) == q.PARKED:
                    d, at = q.hold_mod().describe(e, park), q._num(park.get("at"))
                elif e.get("state") == "queued" and e.get("after") and not q._num(e.get("after_clear_at")) and whole:
                    if not any(isinstance(a, dict) and a.get("branch") in ended for a in e["after"]):
                        continue
                    d, at = q.hold_mod().describe(e, None), q._num(e.get("queued_at"))
                else:
                    continue
                if ((d["row"] in HANDLERS and _mine(q, d)) or is_overdue(q, e, t, d)
                        or (on and (_reconcilable_card(q, s, k, e) or (immediate_card(q, e) and not carded(q, e))))):
                    rows.append((at, s.name, k, s, e))
            except Exception as x:   # noqa: BLE001  # cq: broad-except one malformed entry is named, never the pass's end
                unread.append({"what": "%s:%s" % (store_said(q, s, say, registry), say(k)), "why": "this entry does not read (%s)" % type(x).__name__})
    return sorted(rows, key=lambda r: r[:3])


def _proposed(q: Any, s: Any, k: str, e: dict, read: list, until: float, t: float, writes_only: bool = False,
              dry: bool = False, deps: "Optional[list]" = None) -> "tuple[Optional[dict], str, int]":
    """(op, why not, the next try's time or 0): what an `on` pass would move or ask for parked E or queued E behind dead
    DEPS, for the listing. Once parked E is overdue its ask is `card_or_ask`'s to decide, as in `_walk_row`; `propose`'s
    own only says why there is none. A wait has no card."""
    op, why, due = None, "", 0
    try:
        op, _, why, due = propose(q, s, k, e, read, until, writes_only=writes_only, dry=dry, deps=deps)
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except one failed proof is said on its own row
        why = "its proof failed (%s)" % type(x).__name__
    if deps is not None or writes_only or not is_overdue(q, e, t) or op and op["act"] != "send":
        return op, why, due
    why = "its card is due, and no ask goes before it" if op else why
    op = card_or_ask(q, s, k, e, read, until, t)[1]
    return op, why, 0 if op else due


def card_or_ask(q: Any, s: Any, k: str, e: dict, read: list, bound: float, t: float) -> "tuple[str, Optional[dict]]":
    """The one decider once `t - pat >= d["deadline"]`: returns `("card", None)`, `("ask", op)` or `("stay", None)`, by the
    first row that matches (the plan's table). Carded at once: 1 `delivered`, 2 `exhausted` or unread spend, 3 `tried`, the
    last ask of this park failed. Held until `_hold_until`, then carded: 4 the next try is not due, whoever spent the last;
    5 it is due, and this park's last ask told nobody or has no known end, so it is asked again. 6 nobody asked about this
    park: it is asked, at any hour. `ask_due(..., overdue=True)` comes last and only for a due park; any refusal string,
    raised error or ledger refusal cards at once."""
    on = mark(q, e)
    if on is None or not is_overdue(q, e, t) or _moves_elsewhere(q, s, k, e, read):
        return "stay", None
    if _relay_state(q, e) != "unasked":
        return "card", None
    try:
        due, end, held = next_at(q, e, "relays", on["code"], on["tip"]), _ask_end(e, on), t < _hold_until(q, e, on)
    except (LookupError, TypeError, ValueError, AttributeError):
        return "card", None
    if due is None or not held and (due > t or end in ("wait", "unconfirmed", "open")):
        return "card", None
    if due > t:
        return "stay", None
    if _apart(q, s, k, e, read):
        return "card", None
    try:
        got = ask_due(q, s, k, e, bound, overdue=True)
    except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except a broken ask proof never silences an overdue card
        q.event("redrive-error", key="%s:%s" % (s.name, k), why=type(x).__name__)
        return "card", None
    if not isinstance(got, dict):
        return "card", None
    more = dict(got, at=int(t)) if q._whole(int(t)) else got
    op = operation(q, s, k, e, "send", **more)
    if not apply(q, copy.deepcopy(e), op)[0]:
        return "card", None
    return "ask", op


def _queued_deps(q: Any, s: Any, k: str, e: dict, read: list, at: Any, t: float, until: float,
                 say: Any, registry: "Optional[tuple]", got: dict) -> "Optional[list]":
    """The first proved dead dependency of queued entry E that this host may ask about now, recording any torn entries in
    GOT['unread']. The ledger and this host's own road are asked first, as for a park: every host's pass meets the wait
    each time, and one told already, not due, spent, or another host's to tell costs GitHub nothing. An answer is kept
    `SWEEP_GH_RECHECK` here (`_probed`), as a dry pass and one that could not tell leave the ledger as it was."""
    dead: dict = {}
    judged = _probed(q)

    def due(dep: dict) -> bool:
        return not dead and not _apart(q, s, k, e, read) and apply(q, copy.deepcopy(e), operation(q, s, k, e, "send", dep=dep))[0] and isinstance(ask_due(q, s, k, e, until, dep=dep), dict)
    reg, known = None if not registry or registry[1] else (registry[0] or {}), set(judged)
    torn = ended_unlanded(q, s, k, e, read, at, t, dead, reg, due, judged)[2]
    _probed(q, {a: v for a, v in judged.items() if a not in known})
    for idx, pk, why in torn:
        bad = {"what": "%s:%s" % (store_said(q, read[idx][0], say, registry or (reg, False)), say(pk)),
               "why": "this entry does not read (%s)" % why}
        got["unread"] += [bad] if bad not in got["unread"] else []
    return [dead[lab] for lab in sorted(dead)] or None


def _probed(q: Any, new: "Optional[dict]" = None) -> dict:
    """This host's probes of dead branches not older than SWEEP_GH_RECHECK, NEW ones kept first. One that does not read is no answer."""
    def fresh(d: dict) -> dict:
        return {a: r for a, r in d.items() if isinstance(r, dict) and isinstance(r.get("v"), str) and isinstance(r.get("why"), str)
                and 0 <= q.now() - q._num(r.get("at")) < q.SWEEP_GH_RECHECK}

    def keep(d: dict) -> None:
        d.update(new or {})
        for a in set(d) - set(fresh(d)):
            del d[a]
    if new:
        q._jupdate(PROBED, keep)
    return fresh(q._jread(PROBED))


def _walk_overdue(q: Any, s: Any, k: str, e: dict, i: int, rem: int, read: list, bound: float, t: float, until: float,
                  say: Any, where: dict, got: dict, used: "list[int]", cap: int) -> str:
    """Finish an overdue row once non-send handlers stood: ask the skipper first or file its card."""
    on = got["mode"] == "on"
    decision, op = card_or_ask(q, s, k, e, read, bound, t)
    if op and not on:
        got["moves"].append(dict(where, act=op["act"], why=say(op["why"]), result=commit(q, s, op, dry=True)))
        return "next"
    if decision == "stay" or not on:   # dry cards nothing
        got["stay"] += 1
        return "next"
    got["held"] = _changed(q, "on")
    if got["held"]:
        got["left"] += rem
        return "break"
    if decision == "ask":
        if used[0] >= cap:
            got["left"] += 1
            return "next"
        if i and time.monotonic() + ASK_S > until:
            return "late"
        asked = mark(q, e)
        result = act(q, s, k, op, ASK, used)
        got["moves"].append(dict(where, act=op["act"], why=say(op["why"]), result=result))
        held_next = _changed(q, "on")
        if held_next:
            got["held"] = held_next
            got["left"] += rem - 1   # this row was already acted on
            return "break"
        if not (result in ("sent", "failed", "wait", "unconfirmed") or result.startswith("its end is not known")):
            return "next"
        try:
            cur = s.entries().get(k)
        except (q.Unreachable, q.Torn, OSError):
            return "next"
        t = q.now()
        if not cur or mark(q, cur) != asked or not is_overdue(q, cur, t) or _moves_elsewhere(q, s, k, cur, read):
            return "next"
        if result not in ("sent", "failed") and _relay_state(q, cur) == "unasked" and t < _hold_until(q, cur, asked):
            return "next"   # it told nobody, or nobody knows: another try may, and the card waits for it no longer than that
        e = cur
    d_now = q.hold_mod().describe(e, q.park_of(e))
    got["cards"].append(dict(where, why=say(d_now["cause"]), result=_issue_card(q, s, k, e)))
    return "next"


def _walk_row(q: Any, s: Any, k: str, e: dict, i: int, rem: int, read: list, at: Any, until: float,
              say: Any, where: dict, got: dict, used: "list[int]", cap: int, writes_only: bool = False,
              registry: "Optional[tuple]" = None) -> str:
    """Process one row of `_walk`: returns `flow` (`"next"`, `"break"` if held, or `"late"` if out of time), mutating
    `used[0]` in place so a spent action is kept even if a later read or card call raises."""
    on = got["mode"] == "on"
    rc = _reconcilable_card(q, s, k, e) if on and not writes_only else None
    if rc:
        got["cards"].append(dict(where, why=say(q.hold_mod().describe(e, q.park_of(e))["cause"]),
                                 result=_reconcile_card(q, s, k, e, rc)))
        return "next"
    if on and not writes_only and immediate_card(q, e) and not carded(q, e):
        if _moves_elsewhere(q, s, k, e, read):
            got["stay"] += 1
            return "next"
        got["held"] = _changed(q, "on")
        if got["held"]:
            got["left"] += rem
            return "break"
        d_now = q.hold_mod().describe(e, q.park_of(e))
        got["cards"].append(dict(where, why=say(d_now["cause"]), result=_issue_card(q, s, k, e)))
        return "next"
    t = q.now()
    if used[0] >= cap and not (on and not writes_only and is_overdue(q, e, t)):
        # a word against an end is no move: the cap never keeps this host from it (the switch was asked just before this row)
        op, h = propose(q, s, k, e, read, until, only=KEEP)[:2] if on and not writes_only and owes_word(q, e) else (None, None)
        if op and not _changed(q, "on"):
            got["moves"].append(dict(where, act=op["act"], why=say(op["why"]), result=act(q, s, k, op, h, [0])))
            return "next"
        got["left"] += 1
        return "next"
    deps = _queued_deps(q, s, k, e, read, at, t, until, say, registry, got) if e.get("state") == "queued" else None
    if e.get("state") == "queued" and not deps:
        return "next"   # no predecessor is proved dead, or none this host would ask about now
    e = mend(q, s, k, e, read) if on else mended(q, e, k, read)[0]
    if e is None:
        return "next"   # somebody moved it
    t = q.now()
    overdue = False if writes_only else is_overdue(q, e, t)
    bound = until if i else max(until, time.monotonic() + FIRST_S)
    if used[0] < cap:
        if overdue:
            try:
                op, h, _, _ = propose(q, s, k, e, read, bound, skip_send=True, dry=not on)
            except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except a failed handler proof never silences an overdue park
                q.event("redrive-error", key="%s:%s" % (s.name, k), why=type(x).__name__)
                op, h = None, None
        else:
            op, h, _, _ = propose(q, s, k, e, read, bound, writes_only=writes_only, dry=not on, deps=deps)
        if op:
            got["held"] = _changed(q, "on", writes_only=writes_only) if on else ""   # its proof took time
            if got["held"]:
                got["left"] += rem
                return "break"
            if on and h.act == "send" and i and time.monotonic() + ASK_S + (LOOK_S if "dep" in op else 0) > until:
                return "late"   # the next pass starts here, where it always goes out
            snap = next((es for st, es in read if st is s), None)
            result = act(q, s, k, op, h, used, writes_only=writes_only, entries=snap) if on else commit(q, s, op, dry=True)
            if op["act"] == END and result.startswith("held: "):
                result = "held: " + say(result[len("held: "):])   # its second look's own words
            got["moves"].append(dict(where, act=op["act"], why=say(op["why"]), result=result))
            return "next"
        if not overdue:
            got["stay"] += 1
            return "next"
    if not overdue:
        return "next"
    return _walk_overdue(q, s, k, e, i, rem, read, bound, t, until, say, where, got, used, cap)


def _walk(q: Any, got: dict, seen: bool = False, writes_only: bool = False) -> None:
    """The pass itself, GOT filled in: oldest first, from where the last one's time ran out. SEEN: a sweep's, switched on."""
    until, registry = time.monotonic() + PASS_BUDGET, q.common.read_registry()
    _EXISTING_SEEN.clear()   # each pass proves its own tips
    if registry[1]:
        got["held"] = "the scope registry does not read"   # no scope's fence can be judged
        return
    if seen and not writes_only:
        _seen(q)   # before any move: a start this pass makes asks for it
    say, on = scanner(q, registry), got["mode"] == "on"
    read, got["unread"] = snapshots(q, registry, say)
    rows, start = chosen(q, read, got["unread"], say, registry, on=on, writes_only=writes_only), _resume(q)
    first = next((i for i, r in enumerate(rows) if list(r[:3]) >= start), 0) if start else 0
    rows, late, used, cap = rows[first:] + rows[:first], None, [0], q.queue_limit(PER_PASS)
    at = q.common.scope_resolver(registry[0] or {})
    for i, (_, _, k, s, e) in enumerate(rows):
        if time.monotonic() >= until and i:   # the first is always looked at, so no store read, however slow, stops them all
            late, got["unexamined"] = list(rows[i][:3]), len(rows) - i
            break
        got["held"] = _changed(q, got["mode"], writes_only=writes_only)
        if got["held"]:
            got["left"] += len(rows) - i
            break
        where = {"store": store_said(q, s, say, registry), "key": say(k)}
        try:
            flow = _walk_row(q, s, k, e, i, len(rows) - i, read, at, until, say, where, got, used, cap, writes_only=writes_only,
                             registry=registry)
            if flow == "break":
                break
            if flow == "late":
                late, got["unexamined"] = list(rows[i][:3]), len(rows) - i
                break
        except (Exception, SystemExit) as x:   # noqa: BLE001  # cq: broad-except one park's failure never ends the pass
            got["unread"].append({"what": "%(store)s:%(key)s" % where, "why": "its move failed (%s)" % type(x).__name__})
            q.event("redrive-error", key="%s:%s" % (s.name, k), why=type(x).__name__)
    if not got["held"]:
        _resume(q, late, save=True)


def run(q: Any, hand: bool = False, writes_only: bool = False) -> dict:
    """One pass on this host, the sweep's or a HAND's. `on` moves at most redrive-per-pass parks, of every store and act
    together, and cards the overdue ones besides; `dry` logs every proposal, moves none and cards none; `off`, or a hold,
    looks at nothing. WRITES_ONLY: narrow pass on a positively read writes-only host (S12)."""
    got: dict = {"mode": q.queue_limit(MODE), "held": "", "moves": [], "cards": [], "stay": 0, "left": 0, "unexamined": 0, "unread": []}
    if got["mode"] == "off":
        return dict(got, held="%s is off" % MODE)
    with _alone(q) as alone:
        got["held"] = "another pass of this host is running" if not alone else \
            "an unattended session moves no park" if q.caller_unattended() else (_stands_writes(q) if writes_only else stands(q))
        if not got["held"]:
            _walk(q, got, seen=got["mode"] == "on" and not hand and not writes_only, writes_only=writes_only)
    q.event("redrive-pass", host=q.host_name(), mode=got["mode"], hand=hand, held=got["held"], moves=len(got["moves"]),
            cards=len(got["cards"]), **{f: got[f] for f in ("stay", "left", "unexamined")}, unread=len(got["unread"]))
    return got


def _said(got: dict) -> "list[str]":
    dry = got["mode"] == "dry"
    out = ["%s %s:%s: %s (%s)" % ("would " + m["act"] if dry else m["act"], m["store"], m["key"], m["why"], m["result"]) for m in got["moves"]]
    out += ["card %s:%s: %s (%s)" % (c["store"], c["key"], c["why"], c["result"]) for c in got["cards"]]
    if got["held"]:
        out.append("the park pass is held: " + got["held"])
    if got["unexamined"] or got["left"]:
        out.append("not looked at: %d (%s)" % (got["unexamined"] or got["left"], "its time was spent; the next pass starts there" if got["unexamined"]
                                               else "held" if got["held"] else "the pass's %s was reached" % PER_PASS))
    return out + ["PARTIAL — not read: %(what)s: %(why)s" % x for x in got["unread"]]


def sweep(q: Any, writes_only: bool = False) -> bool:
    """The sweep's call: whether a pass ran. Switched off none does, and nothing is read."""
    if q.queue_limit(MODE) == "off":
        return False
    print("".join("redrive: %s\n" % x for x in _said(run(q, writes_only=writes_only))), end="")
    return True


def by_hand(q: Any, as_json: bool = False) -> int:
    """`lift --cleared`: the same pass, its result printed. 3 where it was held, 4 where a store or an entry did not read."""
    got = run(q, hand=True, writes_only=_writes_only(q))
    if as_json:
        print(json.dumps(got, sort_keys=True))
    else:
        moved = 0 if got["mode"] != "on" else sum(m["result"] in ("queued", "started", "sent", q.DONE) for m in got["moves"])
        carded_n = 0 if got["mode"] != "on" else sum(c["result"] == "carded" for c in got["cards"])
        print("\n".join(_said(got) + ["%s is %s: %d moved, %d proposed, %d stay, %d carded" % (
            MODE, got["mode"], moved, len(got["moves"]), got["stay"], carded_n)]))
    return 3 if got["held"] else 4 if got["unread"] else 0

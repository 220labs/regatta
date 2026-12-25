"""The queue's park pass (docs/park-wakes-redo-2026-12-22.md): what each parked job would do next, and why it stays.

dispatch-queue loads it and hands itself in as Q. Today it is the reader, `lift --cleared --dry-run` (S3), and
one parked job's ask to its scope's skipper (S6, `tell_skipper`), which nothing calls before S7. The reader lists every
park in the stores this host reaches, with holdcode's row for it (`describe`). It reads committed entries only: an outbox
prediction or a last fetch proves nothing, so a store that does not answer is named as unread, never shown from a copy.
It writes no queue entry, card, stand or cached judgement; the listing sends nothing. Every text an entry carries is scanned
(holdcode.park_why) before it is printed; describe's own words are the table's.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import time
from typing import Any

WITHHELD = "(withheld: its text did not pass the scan)"
JOB_ID = re.compile(r"[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")   # the queue's own: it names nothing, scan or none
ENDED_ROADS = ("cancelled", "superseded")   # a done job's proof that is no landing
HOME_KEY = "wharf-runs/queue-repo"   # dispatch-queue's home() reads it
QUEUE_WORD = " (the queue's word alone: a lander tick or autofinish's sweep may still move this finish by itself)"


def scanner(q: Any, registry: tuple) -> Any:
    """say(text): TEXT as it may be printed (holdcode.park_why), a scope's name as a folder respells it held back too. A
    character a terminal acts on, or that encodes nowhere (a lone surrogate, which JSON may carry), prints as its escape."""
    hc = q.hold_mod()
    words = [q.scope_word(n) for n in q.common.confidential_scopes(reg=registry[0] or {})]

    def say(text: object, limit: int = 300) -> str:
        one = str(text or "").strip()
        if any(hc.scope_named(w, one) for w in words):
            return WITHHELD
        out = hc.park_why(one, WITHHELD, limit, registry) if one else ""
        return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in out)
    return say


def store_said(q: Any, s: Any, say: Any, registry: tuple) -> str:
    """S as the listing names it: a shared store's name is the fleet's or a marker, a confidential scope's folder its marker."""
    if isinstance(s, q.Fleet):
        return s.name
    own = next((n for n in q.common.confidential_scopes(reg=registry[0] or {}) if q.scope_word(n) == s.scope), None)
    said = WITHHELD if own else say(s.name)
    return "local=" + q.scope_hex(own or s.scope) if said == WITHHELD else said


def snapshots(q: Any, registry: tuple, say: Any) -> "tuple[list, list]":
    """([(store, its committed entries)], [{what, why} for each store that did not read]), both by REGISTRY's one read."""
    reg, torn = {} if registry[1] else (registry[0] or {}), registry[1]
    read, unread, found, shared = [], [], [], {}

    def failed(what: str, x: Exception) -> None:
        unread.append({"what": what, "why": say("%s: %s" % (type(x).__name__, x))})

    url = q.home()
    if url:
        found.append(q.Fleet(url))
    elif q.common.config_read(HOME_KEY)[1]:   # no home, or one that does not read: only the second hides parks
        unread.append({"what": "fleet", "why": "the queue home's key (%s) does not read" % HOME_KEY})
    try:
        shared = q.scope_stores(reg)
        found += [st for st, _ in shared.values() if st is not None]
    except Exception as x:   # noqa: BLE001  # cq: broad-except the scopes' stores fail alone, the rest still listed
        failed("scope=*", x)
    try:
        found += q.local_stores()
    except Exception as x:   # noqa: BLE001  # cq: broad-except this host's folders fail alone, the rest still listed
        failed("local=*", x)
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


def _may_run(q: Any, p: dict, t: float) -> bool:
    """Whether done job P's cancelled run may still push: seen within retire's floor (done_hold's rule), or never dated."""
    seen = max(q._num(p.get("seen_at")), q._num(p.get("claimed_at")))
    return bool(p.get("running_on")) and (not seen or t - seen < q.queue_limit("wharf-runs/retire-floor"))


def ended_unlanded(q: Any, s: Any, k: str, e: dict, read: list, at: Any, t: float) -> "tuple[list, list, list]":
    """(proved, untold, torn): E's predecessors whose job ended and whose work is proved not on main, those whose job ended
    where that could not be told, and each entry of such a branch that does not read, (its place in READ, its key, why). Both proofs are needed (R12): every committed entry of that repo and branch is done by a
    road that is no landing, and landed.judge finds its work off main, from the sightings and the landings this host's after_holds kept
    (after-seen.json, read alone), as the claim judges it. K: E's key. AT: after_fence_reader's resolver."""
    proved, untold, torn, kept = [], [], [], q._jread("after-seen.json")
    lm, own = q.landed_mod(), str(q.repo_path(e.get("repo") or "/nonexistent"))
    for a in e["after"] if isinstance(e["after"], list) else []:
        if not isinstance(a, dict) or not q.BRANCH_OK.fullmatch(str(a.get("branch") or "")):
            continue
        lab, prepo = q.after_label(a), own
        if a.get("repo"):
            if not lm.after_word(lab):
                untold.append("%s: its repo word does not read" % lab)
                continue
            prepo = lm.after_repo(lab, own)
            if q.after_fence(prepo, s, bool(e.get("confined") or e.get("spawn")), at):
                continue   # another scope's repo: neither probed nor named here
        jobs, bad = [], []
        for i, (_, entries) in enumerate(read):
            for pk, p in entries.items():
                if p.get("branch") != a["branch"]:
                    continue
                try:
                    if _real(q.repo_path(p.get("repo") or "/nonexistent")) == _real(prepo):
                        jobs.append(p)
                except Exception as x:   # noqa: BLE001  # cq: broad-except a torn entry is named itself, never its successor
                    bad.append((i, pk, type(x).__name__))
        torn += bad
        if bad:   # it may be a newer run of the branch
            untold.append("%s: an entry of that branch does not read" % lab)
            continue
        if not jobs or not all(_ended_road(q, p) in ENDED_ROADS for p in jobs):
            continue
        if kept.get("landed %s %s" % (e.get("id") or k, lab)):
            continue
        if any(_may_run(q, p, t) for p in jobs):
            untold.append("%s: its cancelled run may still be live" % lab)
            continue
        sights = [{"sha": a["seen"], "fork": a.get("fork") or ""}] if a.get("work") and a.get("seen") else []
        later = kept.get("%s %s" % (a.get("repo") or e.get("repo"), a["branch"]))
        sights += [x for x in later if isinstance(x, dict)] if isinstance(later, list) else []
        try:
            v, why, _ = lm.judge(prepo, a["branch"], sights, a.get("seen") or "", github=True, probe=True)
        except Exception as x:   # noqa: BLE001  # cq: broad-except the reader's crash is could-not-tell, never a proof
            v, why = "unknown", "the landed reader failed (%s)" % type(x).__name__
        if v in ("gone", "waiting"):   # the probe says neither of a branch never seen on origin
            proved.append(lab)
        elif v != "landed":
            untold.append("%s: %s" % (lab, why))
    return proved, untold, torn


def _when(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(t))


def _deadline(d: dict, at: float, t: float) -> str:
    if d["deadline"] is None:
        return "never: built work is shown, not carded"
    if not d["deadline"]:
        return "at once"
    if not at:
        return "unknown: the park carries no time"
    due = at + d["deadline"]
    return _when(due) + (" (overdue)" if due <= t else "") + (
        "; without a brief it may settle superseded after %s" % _when(at + d["expires"]) if d.get("expires") else "")


def _stays(q: Any, e: dict, park: dict, d: dict, owner: bool) -> str:
    """Why this listing moves nothing: the row's own reason first, then a run that may still be going."""
    why = "it waits for the owner" if owner else d["blocked"] or "%s makes that move, once its proof reads" % d["handler"]
    if d["blocked"]:
        why = (why + "; " + d["blocked"] if owner else why) + (QUEUE_WORD if e.get("kind") == q.FINISH else "")
    return why + ("; a run of it may still be live" if e.get("running_on") or park.get("live_on") else "")


def row(q: Any, store: str, k: str, e: dict, say: Any, t: float, after: "list | None" = None) -> dict:
    """One park as the listing says it; AFTER: a queued E's predecessors, proved ended unlanded (no park of its own)."""
    hc = q.hold_mod()
    park = None if after else q.park_of(e)
    d = hc.describe(e, park)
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
            "owner_need": d["move"] if owner else ""}


def survey(q: Any, t: float) -> dict:
    """Every park of every store that read, oldest first (a blocked successor by its queue time), and what did not read."""
    registry = q.common.read_registry()   # once: the stores, the scan and the fence judge by the same words
    say = scanner(q, registry)
    read, unread = snapshots(q, registry, say)
    at = None if registry[1] else q.common.scope_resolver(registry[0] or {})
    rows, notes, whole, unjudged = [], [], not unread, 0   # an unread store may hold a predecessor's newer run
    stores = [store_said(q, s, say, registry) for s, _ in read]
    for store, (s, entries) in zip(stores, read):
        for k, e in entries.items():
            try:
                if q.ledger_state(e) == q.PARKED:
                    rows.append(row(q, store, k, e, say, t))
                elif e.get("state") != "queued" or not e.get("after") or q._num(e.get("after_clear_at")):
                    continue   # the stamp: every predecessor was proved landed, and is judged no more
                elif not whole:
                    unjudged += 1
                else:
                    proved, untold, torn = ended_unlanded(q, s, k, e, read, at, t)
                    for i, pk, why in torn:
                        bad = {"what": "%s:%s" % (stores[i], say(pk)), "why": "this entry does not read (%s)" % why}
                        unread += [bad] if bad not in unread else []
                    if proved:
                        rows.append(row(q, store, k, e, say, t, after=proved))
                    notes += ["%s waits on another branch, and whether that ended unlanded could not be told: %s" % (
                        "%s:%s" % (store, say(k)), say(x)) for x in untold]
            except Exception as x:   # noqa: BLE001  # cq: broad-except one malformed entry is named, never the listing's end
                unread.append({"what": "%s:%s" % (store, say(k)), "why": "this entry does not read (%s)" % type(x).__name__})
    if unjudged:
        notes.append("%d queued jobs wait on another branch; whether it ended unlanded needs every store read" % unjudged)
    rows.sort(key=lambda r: (r["at"], r["store"], r["key"]))
    return {"parks": rows, "stores": stores, "notes": notes, "partial": bool(unread), "unread": unread}


# ---- the ask (S6): one parked job told to its scope's own skipper, over the one road that wakes them -----------------
def request_id(e: dict) -> str:
    """One id per park, the same for every host and try. It names the park, never the reservation a try is made under. A
    listener's session knows a repeat by the whole line, which changes only where what the queue says of the park does."""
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


def ask_text(q: Any, store: str, k: str, e: dict, say: Any, on: str = "") -> str:
    """`ask relay`'s ASK line for parked E: what the listing's table says of it, and why it stays. The run's own sentence
    never goes out, only that the listing shows it: which repos are guarded is each host's own list, and the line leaves
    the machine. No clock is read, and no value of E's can pass for a field. ON: the one host whose listing shows it."""
    def plain(v: object) -> str:
        return say(v).replace("\u2014", "-").replace("\u2013", "-")
    r = row(q, store, k, e, plain, 0)
    ref, tip = "queue:%s:%s" % (store, r["key"]), str(e["park"].get("tip") or (e.get("kind") != q.FINISH and e.get("tip")) or "")   # stop_tip: a landing leaves the tip it was given
    topic = q.topic_of(e.get("branch") or "")
    task = " --task " + shlex.quote(topic) if topic and plain(topic) == topic else ""
    return ("ASK %s %s — a parked %s waits for its scope's skipper: %s — Reversible: unmarked — Recommended: %s%s — doc: %s — "
            "from: the queue's park pass — evidence: code %s (row %s); branch %s; tip %s; job %s lease %d; parked at %s; it "
            "stays because %s; what would move it: %s — request: %s — reply: this line approves nothing and moves nothing: "
            "`dispatch-queue lift --cleared --dry-run`%s shows the park and the run's own words; put the remedy or a redo "
            "proposal in a doc on that branch, and what the owner must decide goes with bin/ask relay <doc> <Dn>%s" % (
                plain(os.path.basename(str(e.get("repo") or "").rstrip("/"))), ref, r["entry"], r["cause"], r["move"], _mode(q, e),
                ref, r["code"], r["row"], r["branch"], tip[:12] if re.fullmatch(r"[0-9a-f]{40}", tip) else "unread", r["job"],
                r["lease"], time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(r["at"])) if r["at"] else "an unrecorded time",
                r["stays"], r["proof"], request_id(e), " on " + plain(on) if on else "", task))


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
    repo = str(q.repo_path(e.get("repo") or "/nonexistent"))
    if q.after_fence(repo, s, False, q.common.scope_resolver(reg)):
        return "its repo is a confidential scope's, and this store is not that scope's own"
    held = [n for n in q.common.confidential_scopes(reg=reg) if own in (n, q.scope_word(n))]
    if held and not any(q.common.scope_of_repo(e.get("repo"), reg={"scopes": {n: reg["scopes"][n]}})[0] for n in held):
        return "a confidential scope's store holds it, and its repo is not that scope's"
    return ""


def tell_skipper(q: Any, s: Any, k: str, e: dict) -> "tuple[bool, str]":
    """(delivered, why): parked E's proposal sent to the live skipper of its repo's one scope. Delivered is Talk's own
    `sent` (it took the message; whether the skipper's listener was up it does not say) and nothing else: no road that
    waits for a prompt or a model's tool call is tried, and a refusal, a timeout or a crash is not delivered. It reserves
    nothing, writes nothing on the queue and tries once: the caller (S7) holds the reservation before it and records what
    this returns. Who hears it is judged by the one registry read the fence was."""
    try:
        registry = q.common.read_registry()
        if registry[1]:
            return False, "the scope registry does not read: no scope's skipper can be told"
        reg = registry[0] or {}
        say = scanner(q, registry)
        if q.ledger_state(e) != q.PARKED or not isinstance(e.get("park"), dict):
            return False, "it is not parked"
        d = q.hold_mod().describe(e, e["park"])
        if d["actor"] == q.hold_mod().OWNER or d["deadline"] is None:
            return False, "it is the owner's" if d["deadline"] is not None else "it is built work"
        off = _fenced_off(q, s, e, reg)
        if off:
            return False, off
        ask, why = q.helm_ask()
        if not ask:
            return False, say(why)
        ctx, state = ask.asklib.scope_road(e.get("repo"), _bound(ask, e), reg)
        if not ctx:
            return False, say(state)
        text = ask_text(q, store_said(q, s, say, registry), k, e, say, "" if isinstance(s, q.Fleet) else q.host_name())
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
            "    proof it needs: " + r["proof"], "    then: " + r["move"], "    stays: " + r["stays"],
            "    card by the plan: " + r["deadline"], "    owner: " + (r["owner_need"] or "nothing now")]


def listing(q: Any, as_json: bool = False) -> int:
    """`lift --cleared --dry-run`: the survey printed. 4 when any store or entry did not read, what did still shown."""
    t = q.now()
    got = survey(q, t)
    if as_json:
        print(json.dumps(got, sort_keys=True))
        return 4 if got["partial"] else 0
    for r in got["parks"]:
        print("\n".join(_lines(r, t)))
    built = sum(r["built"] for r in got["parks"])
    owner = sum(r["actor"] == q.hold_mod().OWNER and not r["built"] for r in got["parks"])
    blocked = sum(r["row"] == "after" for r in got["parks"])
    print("%d parked (%d for the owner), %d queued behind a dead branch, %d built · read: %s · nothing was moved" % (
        len(got["parks"]) - built - blocked, owner, blocked, built, ", ".join(got["stores"]) or "no store"))
    for n in got["notes"]:
        print("note: " + n)
    for x in got["unread"]:
        print("PARTIAL — not read: %s: %s" % (x["what"], x["why"]))
    return 4 if got["partial"] else 0

"""Finish-stop proofs and conditional landing puts for the shared park pass (S14).

The launcher owns the stop predicates and judges them again under its start lock. A put is
not a run: its reservation follows the queued job until a start or a confirmed refusal.
"""
import contextlib
import copy
import hashlib
import http.client
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

STOP_ROWS = ("G1", "G1r", "no-landing", "nothing-to-land")
RESTART_ROWS = ("G11", "failed", "died", "workflow-scope")
ROWS = STOP_ROWS + RESTART_ROWS
RETRY_FIELDS = ("id", "job_id", "tip", "park_gen", "finish", "host", "pin_kind", "args", "env", "needs",
                "after", "account", "force_attended", "force_vouched", "wf_refused", "wf_credential")
SEEN, SEEN_S = "redrive-sweep.json", 2 * 3600
_LAUNCHER = []
_REFUSALS = {}


def _key(e):
    return (e.get("job_id"), e.get("lease_n"), e.get("park_gen"), json.dumps(e.get("park"), sort_keys=True))


def refusal(e):
    return _REFUSALS.get(_key(e), "")


def workflow_right(repo):
    """An authoritative positive for the actual HTTPS push credential, otherwise no clearance: None where the reads show
    no right, "" where git, its credential helper or GitHub did not answer (a timeout, a rate limit, a 5xx, a cut body,
    a helper's own error, a second read that differs from the proved first).

    GitHub's X-OAuth-Scopes is the granted scope set; the repository read must also grant
    push. Fine-grained and app credentials with no informative scopes remain excluded.
    Only a digest leaves this reader; redirects and HTTP authorization overrides refuse.
    """
    def git(*a, data=None):  # cq: git-wrapper credential fill needs stdin and a bounded noninteractive environment
        return subprocess.run(["git", "-C", repo, *a], **({"input": data} if data is not None else {"stdin": subprocess.DEVNULL}),
                              capture_output=True, text=True, timeout=10, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None
    try:
        p = git("remote", "get-url", "--push", "--all", "origin")
        url = p.stdout.strip()
        hit = re.fullmatch(r"https://(?:[^@/\s]+@)?github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?", url)
        if p.returncode:
            return ""
        headers = git("config", "--get-regexp", r"^http\..*extraheader$").returncode if hit else 0
        if headers != 1:
            return "" if headers else None
        slug = hit[1]
        def credential():
            p = git("-c", "credential.interactive=never", "credential", "fill", data="url=%s\n\n" % url)
            fields = dict(line.split("=", 1) for line in p.stdout.splitlines() if "=" in line)
            if not p.returncode and fields.get("password") and fields.get("username"):
                return fields, ""
            # git ends alike for a failed helper and for a login with no credential: only the helper's own words tell them apart
            own = [x for x in (p.stderr or "").splitlines() if x.strip() and not re.match(r"(?i)warning|hint|fatal: could not read ", x)]
            return None, "" if own else None
        cred, unread = credential()
        if not cred:
            return unread
        request = urllib.request.Request("https://api.github.com/repos/" + slug,
                                         headers={"Authorization": "Bearer " + cred["password"], "Accept": "application/vnd.github+json"})
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=15) as response:
            scopes = {s.strip() for s in response.headers.get("X-OAuth-Scopes", "").split(",")}
            body = json.load(response)
            if response.status != 200 or body.get("full_name", "").lower() != slug.lower() \
                    or body.get("permissions", {}).get("push") is not True or body.get("archived") or body.get("disabled") \
                    or "workflow" not in scopes or not ("repo" in scopes or "public_repo" in scopes and body.get("private") is False):
                return None
        return hashlib.sha256((url + "\0" + cred["username"] + "\0" + cred["password"]).encode()).hexdigest() if credential()[0] == cred else ""
    except urllib.error.HTTPError as x:
        limited = x.code == 429 or x.code == 403 and (x.headers.get("Retry-After") or x.headers.get("X-RateLimit-Remaining") == "0")
        return "" if x.code >= 500 or limited else None
    except (OSError, ValueError, subprocess.SubprocessError, http.client.HTTPException):
        return ""
    except (TypeError, AttributeError, RecursionError):
        return None


def origin_pair(load, t):
    """Read both live heads together, fetching only their missing objects, never installing drivers."""
    lm = load("landed.py")
    lm.forget_heads(str(t.primary), t.branch)
    try:
        main, tip = lm.heads(str(t.primary), t.branch)
    except lm.Unknown as x:
        raise ValueError("the origin pair did not read") from x
    if tip != t.tip:
        raise ValueError("origin left the stop's exact tip")
    return main, tip


def launcher(q):
    if not _LAUNCHER:
        _LAUNCHER.append(q.common.load_source("park_launcher", str(q.HERE / "autofinish-run")))
    return _LAUNCHER[0]


def vouches(common, qb, handlers, road, dry=False):
    """Only a named handler and a recent switched-on sweep vouch for a road. DRY, a pass or a listing that writes
    nothing: a switch at `dry` holds no proposal back, or the evidence read before arming would show no start."""
    if not road or not any(h.road == road for moves in handlers.values() for h in moves):
        return "no park handler serves the %s road" % (road or "unnamed")
    mode, bad = qb.parse_limit("wharf-runs/redrive", *common.config_read("wharf-runs/redrive"))
    if dry and not bad and mode == "dry":
        return None
    if bad or mode != "on":
        return "wharf-runs/redrive is not on here"
    try:
        age = time.time() - json.loads((Path.home() / "Library/Caches/run-seed/queue" / SEEN).read_text(encoding="utf-8"))["at"]
    except (OSError, ValueError, TypeError, KeyError):
        return "no sweep's park pass has run here"
    return None if -60 <= age <= SEEN_S else "no sweep's park pass has run here for %d min" % (age // 60)


def _record(q, e):
    """The exact ended local stop, or a refusal; never borrow a sibling worktree's run."""
    h, park = q.host_name(), q.park_of(e)
    if e.get("kind") != q.FINISH or park.get("wake") != "lander" or str(park.get("by") or "").lower() != h:
        return "only the park's own host proves this finish", False
    if not q._whole(e.get("park_gen")):
        return "its park predates the generation record: a person's put moves it", False
    if e.get("host") and e["host"].lower() != h:
        return "its pin names another host", False
    try:
        if q.branch_live_here(q.key_of(e["repo"], e["branch"]), q.records(strict=True, since=q._land_records_since(e))):
            return "a run of this branch is live here", False
    except (OSError, q.Torn):
        return "the host's run records did not read", False
    wt = q.worktree_of(str(q.repo_path(e["repo"])), e["branch"])
    if not wt:
        return "its worktree is absent here", False
    try:
        if q.held_here(str(q.repo_path(e["repo"])), e["branch"], quiet=True,
                       evidence=bool(q._as_dict(e.get("finish")).get("evidence"))):
            return "its local work or pending answers take precedence", False
    except (OSError, ValueError, RuntimeError):
        return "its local held work did not read", False
    m, rd = launcher(q), q.redrive_lib()
    t = m.Tree(str(wt))
    prev = m.read_state(t)
    if prev and (prev.get("hold") or prev.get("keel_hold") or m.stop_waits(prev, m.lander_entry(t).get("wait"))):
        return "its own hold or recorded answer road goes first", False
    if re.search(r"(?:open for|waits for) the owner", q.hold_mod()._unquoted(e.get("line")), re.I):
        return "its finish waits for the owner", False
    sid = e.get("finish_session") or (q.history_of(e) or [{}])[-1].get("session")
    if not sid and e.get("outcome") == "failed":
        return "its queued start failed without a run: offer its landing", True
    if t.branch != e["branch"] or Path(t.primary).resolve() != q.repo_path(e["repo"]).resolve() \
            or not prev or prev.get("session") != sid or not prev.get("ended"):
        return "the latest ended local finish does not match this park", False
    code = prev.get("outcome") if prev.get("outcome") in ("failed", "died") else prev.get("gate")
    if park.get("code") != code:
        return "the latest local stop's code differs from this park", False
    ended = m._when(prev.get("ended"))
    if ended is None or ended.timestamp() > time.time() + 60:
        return "the local stop's clock did not read", False
    if rd.stop_tip(q, e) != t.tip or t.tip not in (prev.get("tip"), prev.get("pushed"), prev.get("end_tip")):
        return "its finish curated, pushed or moved past the recorded stop: offer its landing", True
    return (m, t, prev), False


def judge(q, s, k, e, until):
    """(proof or reason, terminal): a terminal refusal asks without reserving another start."""
    rd = q.redrive_lib()
    if time.monotonic() >= until:
        return "this pass's time for proofs was spent", False
    got, terminal = _record(q, e)
    if isinstance(got, str):
        return got, terminal
    m, t, prev = got
    row = q.hold_mod().describe(e, q.park_of(e))["row"]
    road = "restart" if row in RESTART_ROWS else "stop"
    held = ((e.get("redrive") or {}).get("held") or {}).get("start") or {}
    own = held.get("host") == q.host_name() and held.get("tip") == t.tip and held.get("park") == rd.mark(q, e)
    if road == "restart" and rd.spent(e, "tries", "restart", t.tip)["n"] > int(own):
        return "its one restart across G11, failed and died on this tip is spent", True
    credential = workflow_right(str(t.path)) if row == "workflow-scope" else None
    if credential == "":
        return "this host's push credential did not read", False
    if row == "workflow-scope" and not credential:
        return "this host's push credential has no verified workflow permission: offer its landing", not own   # own: the put's second read, not yet for good
    if credential and credential in q.workflow_denials(e):
        return "GitHub refused this very push credential after it was cleared: offer its landing", True
    t.sweep_credential, t.sweep_dry = credential, bool(rd._DRY)
    try:
        pair = origin_pair(m.load_bin, t)
        t.sweep_main = pair[0]
    except (OSError, ValueError) as x:
        return "the exact origin pair did not read: " + str(x), row in RESTART_ROWS and str(x) == "origin left the stop's exact tip"
    if road == "restart" or row == "nothing-to-land":
        cmd = [str(q.common.tool("list-merge")), "install", str(t.primary)] + (["--check"] if rd._DRY else [])
        try:
            unread = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=15).returncode
        except (OSError, subprocess.SubprocessError):
            unread = 1
        if unread:
            return "the clone's merge drivers are absent or unread", False
    # A no-tick host is sufficient: this road is vouched for by its own sweep.
    why = m.refusal(t, prev, "lander", road=road, dry=True)
    if why:
        text = str(why)
        terminal = getattr(why, "rc", 3) in (m.DEAD_ROAD_RC, m.STUCK_RC) or any(word in text for word in
                    ("no required check that was red", "recorded Actions run is gone", "no line of"))
        return text, terminal
    try:
        if origin_pair(m.load_bin, t) != pair:
            return "origin changed after its finish proof", False
    except (OSError, ValueError) as x:
        return "the exact origin pair did not read again: " + str(x), False
    return {"tip": t.tip, "why": "the exact local finish's %s proof holds" % road,
            **({"credential": credential} if credential else {})}, False


def prove(q, s, k, e, until):
    got, terminal = judge(q, s, k, e, until)
    if terminal:
        _REFUSALS[_key(e)] = got
    else:
        _REFUSALS.pop(_key(e), None)
    return got


def ask(q, s, k, e, until):
    rd = q.redrive_lib()
    row = q.hold_mod().describe(e, q.park_of(e))["row"]
    if rd.next_at(q, e, "tries", rd._tries_code(row, e["park"]["code"]), rd.stop_tip(q, e), rd._tries_max(row)) is None:
        return rd.ask_due(q, s, k, e, until)
    why, terminal = judge(q, s, k, e, until)
    if isinstance(why, dict) and rd._worn(q, e, "start"):
        why, terminal = rd._worn(q, e, "start") + ": offer its landing", True   # proved, but no start is left it
    if not terminal:
        _REFUSALS.pop(_key(e), None)
        return why if isinstance(why, str) else rd._NO_ASK_YET
    got = rd.ask_due(q, s, k, e, until, overdue=True)
    _REFUSALS[_key(e)] = why
    return dict(got, why=why) if isinstance(got, dict) else got


def put(q, cur, op):
    """Typed completion of one reserved start; all original placement and login constraints survive."""
    rd = q.redrive_lib()
    why = rd._fenced(q, cur, op)
    if why or q.moved_fields(op["was"], cur):
        return why or "moved"
    held = ((cur.get("redrive") or {}).get("held") or {}).get("start") or {}
    if held.get("rid") != op["rid"] or held.get("host") != op["host"] or held.get("tip") != op["tip"] \
            or held.get("credential") != op.get("credential"):
        return "stale"
    if str(q.park_of(cur).get("by") or "").lower() != op["host"] or cur.get("host") and cur["host"].lower() != op["host"]:
        return "refused: another host's finish"
    why = rd._kept(q, cur, dict(op, act="start"))
    if why:
        return why
    row = q.hold_mod().describe(cur, q.park_of(cur))["row"]
    fin = op["finish"]
    if row not in ROWS or fin.get("by") != "lander" or fin.get("hold") \
            or fin.get("road") != ("restart" if row in RESTART_ROWS else "stop"):
        return "refused: wrong finish road"
    new = copy.deepcopy(cur)
    q.ledger_restart(new, False)
    if cur.get("died_n") and q.finish_ran(cur, op["tip"]):
        new["died_n"] = cur["died_n"]
    new.update(state="queued", id=op["rid"], actor=op["actor"], tip=op["tip"], finish=fin, put_at=op["at"],
               host=cur.get("host") or op["host"], lease_n=q.ledger_lease(cur, op))
    new["redrive"]["held"]["start"].update(put_id=new["id"], finish=copy.deepcopy(fin))
    denied = q.workflow_denials(new)
    if denied:
        new["wf_denied"] = sorted(denied)   # retain an older denied slot before this proof replaces it
    if row == "workflow-scope":
        if not re.fullmatch(r"[0-9a-f]{64}", str(op.get("credential") or "")):
            return "refused: no verified credential"
        new["wf_credential"] = {"host": op["host"], "id": op["credential"]}
    else:
        clear = q._as_dict(new.get("wf_credential"))
        if clear.get("host") == op["host"] and not clear.get("denied"):
            new["wf_credential"] = dict(clear, reprove=True)   # peers keep the slot; the claim proves the present one
    if q.force_vouched(cur, fin.get("login")):
        new.update(account=fin["login"], force_attended=True)   # a resumed force, on the word its own entry holds
    why = q.finish_bad(new)
    if why:
        return "refused: " + why
    cur.clear()
    cur.update(new)
    return "queued"


def keep_retry(q, cur, held, at):
    """A queued start refunded as a wait keeps a fenced, uncharged retry template, not start permission."""
    if cur.get("id") != held.get("put_id", held["rid"]) or cur.get("job_id") != held["park"]["job"] \
            or cur.get("tip") != held["tip"] or cur.get("park_gen") != held["park"]["gen"] \
            or held.get("finish") and cur.get("finish") != held["finish"]:
        return   # the old try can be refunded, but grants no retry to a newer put or park
    rd = q.redrive_lib()
    code = held.get("bcode", held["park"]["code"])
    due = rd.next_at(q, dict(cur, park={"at": held["park"]["at"]}), "tries", code, held["tip"],
                     1 if code == "restart" else rd.TRIES)
    cur["not_before"] = max(q._whole(cur.get("not_before")), due or 0)
    rec = cur["redrive"]
    if "retry" in rec["held"]:
        q.redrive_lib()._let_go(rec, "retry")
    retry = copy.deepcopy(held)
    retry.update(rid=hashlib.sha256((held["rid"] + ":wait").encode()).hexdigest()[:32], at=at,
                 entry={f: copy.deepcopy(cur.get(f)) for f in RETRY_FIELDS})
    retry["park"]["lease"] = cur["lease_n"]
    rec["held"]["retry"] = retry


def reclaim(q, cur, op, lease):
    """Restore a refunded retry's charge and a new reservation atomically with its next claim."""
    rd = q.redrive_lib()
    rec = copy.deepcopy(cur.get("redrive") or {})
    retry = (rec.get("held") or {}).get("retry")
    if not retry:
        return ""
    try:
        if cur.get("kind") != q.FINISH or set(retry["entry"]) != set(RETRY_FIELDS) or lease <= retry["park"]["lease"] \
                or any(cur.get(f) != v for f, v in retry["entry"].items()) \
                or op["host"].lower() != retry["host"] or cur.get("job_id") != retry["park"]["job"] \
                or cur.get("tip") != retry["tip"] or "start" in rec["held"] or retry["rid"] in rec.get("closed", []):
            return "refused: the refunded finish's authority changed"
        code = "restart" if retry["park"]["code"] in RESTART_ROWS else retry.get("bcode", retry["park"]["code"])
        at = op["at"]
        limit = 1 if code == "restart" else rd.TRIES
        due = rd.next_at(q, dict(cur, park={"at": retry["park"]["at"]}), "tries", code, retry["tip"], limit)
        if due is None:
            return "refused: the refunded finish's tries are spent"
        if at < max(due, q._whole(cur.get("not_before"))):
            return "taken"
        held = copy.deepcopy(retry)
        held.pop("entry")
        held.update(rid=hashlib.sha256((retry["rid"] + ":" + str(lease)).encode()).hexdigest()[:32], at=at, bcode=code,
                    put_id=cur["id"])
        held["park"]["lease"] = lease - 1
        if held["rid"] in rec.get("closed", []):
            return "refused: the refunded finish's claim is stale"
        r = rd.spent(cur, "tries", code, held["tip"])
        rec.setdefault("tries", {})["%s %s" % (held["tip"], code)] = dict(r, n=r["n"] + 1, at=at)
        rd._let_go(rec, "retry")
        rec["held"]["start"] = held
    except (LookupError, ValueError, TypeError, AttributeError):
        return "refused: the refunded finish does not read"
    cur["redrive"] = rec
    return ""


def retire_retry(new: dict, close: Callable[[dict, str], None]) -> None:
    """An accepted replacement, or a park answered since, has its own start authority; close only the superseded template."""
    with contextlib.suppress(LookupError, TypeError, AttributeError):
        rec = new["redrive"]
        retry = rec["held"]["retry"]
        if new.get("id") != retry["entry"]["id"] or new.get("tip") != retry["tip"] \
                or new.get("job_id") != retry["entry"]["job_id"] or new.get("park_gen") != retry["entry"]["park_gen"]:
            close(rec, "retry")


def let_go(rec: dict, act: str, keep: int) -> None:
    """Move one reservation from held to the bounded closed-id record."""
    rec["closed"] = ((rec.get("closed") or []) + [rec["held"][act]["rid"]])[-keep:]
    del rec["held"][act]


def start_ended(e: dict, lease: int) -> bool:
    """A confirmed later attempt settles a start; a sessionless wait or expired pre-start claim still owes its refund."""
    return any(isinstance(a, dict) and isinstance(a.get("n"), int) and a["n"] > lease
               and (a.get("session") or a.get("cls") != "wait" and a.get("code") != "reservation expired")
               for a in e.get("history") or [])


def carried_record(e: dict, close: Callable[[dict, str], None]) -> Any:
    """Copy a job's recovery record, closing reservations settled by a confirmed later attempt."""
    rec = copy.deepcopy(e.get("redrive"))
    with contextlib.suppress(LookupError, TypeError, AttributeError):
        for act in ("start", "retry"):
            if act in rec.get("held", {}) and start_ended(e, rec["held"][act]["park"]["lease"]):
                close(rec, act)
    return rec


def carry(new: dict, cur: dict, read_record: Callable[[dict], Any], keep: int) -> None:
    """Carry the job's spend, reservations and closed ids; an older copy can refund or resurrect nothing."""
    gens = [e["park_gen"] for e in (new, cur) if isinstance(e.get("park_gen"), int)]
    if gens:
        new["park_gen"] = max(gens)
    was, own = read_record(cur), read_record(new)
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
            out["closed"] = closed[-keep:]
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
        parts = []
        for x in (was, own):
            parts += [p for p in (x["unread"] if isinstance(x, dict) and isinstance(x.get("unread"), list) else [x]) if p not in parts]
        out = {"tries": None, "unread": parts}
    new["redrive"] = out


def effect(q, s, k, e, op):
    return q.land_put_step(s, k, e, q.host_name(), q.now(), redrive=op)


def kept(q, e, op):
    """The reservation still owns this exact park or dependency wait."""
    rd = q.redrive_lib()
    hold = ((e.get("redrive") or {}).get("held") or {}).get(op["act"]) or {}
    if hold.get("rid") != op["rid"]:
        return "its reservation is gone"
    if "dep" in op:
        if e.get("state") != "queued" or not rd.same_wait(e, hold.get("park"), rd.wait_mark(q, e, op["dep"])):
            return "its wait changed"
        return "a run of it may still be live" if e.get("running_on") or e.get("claimed_by") else ""
    if e.get("state") != q.PARKED or hold.get("park") != rd.mark(q, e):
        return "its park changed"
    d = q.hold_mod().describe(e, q.park_of(e))
    if not rd._mine(q, d):
        return "its park is no longer the pass's"
    return rd._unsafe(q, e, "start", d["row"]) if op["act"] == "start" else ""


def put_step(q, s, k, e, op):
    """Generate normal landing rights, re-prove, then CAS the exact reservation; never outbox a start."""
    rd = q.redrive_lib()
    row = q.hold_mod().describe(e, q.park_of(e))["row"]
    road = "restart" if row in RESTART_ROWS else "stop"
    if q.lander_waits():
        return "wait"
    got, terminal = _record(q, e)
    if isinstance(got, str):
        return "failed" if terminal else "wait"   # nothing went out: only a refusal for good keeps the charge
    rc, _, spec = q.lander_put(e, road=road)
    if not spec:
        return "wait" if rc == 3 else "failed"
    proof = prove(q, s, k, e, time.monotonic() + rd.FIRST_S)
    if isinstance(proof, str) and not refusal(e):
        return "wait"   # origin moved or did not answer between the two proofs
    if not isinstance(proof, dict) or proof["tip"] != op["tip"] or proof.get("credential") != op.get("credential") \
            or spec.get("tip") != op["tip"] or not spec.get("origin_has_tip"):
        return "failed"
    if rd._changed(q, "on") or q.lander_waits():
        return "wait"
    registry, unread = q.common.read_registry()
    if unread:
        return "wait"
    if rd._fenced_off(q, s, e, registry or {}):
        return "failed"
    fin = spec["finish"]
    if fin.get("forced_resume") is True and q.forced_word(fin.get("forced_off")) and "login" not in fin:
        try:
            q.resume_force(fin, s, k, e["branch"], e["repo"], True)   # cmd_enqueue's judge: the mark never reaches the store
        except q.Refused:
            return "wait"
    word = rd.operation(q, s, k, e, "put", rid=op["rid"], tip=op["tip"], finish=spec["finish"],
                        **({"credential": proof["credential"]} if proof.get("credential") else {}))
    got = rd.commit(q, s, word)
    q.event("redrive-put", key="%s:%s" % (s.name, k), result=q.hold_mod().park_why(got, row))
    if got == "unconfirmed":
        return got   # the put may have committed: reconcile its reservation from a fresh entry
    # only a refusal for good keeps the charge: a lost race (`moved`, `stale`, `busy …`) put nothing
    return "queued" if got == "queued" else "failed" if got.startswith("refused:") else "wait"


def reconcile(q, s, k, e):
    """Close an owned reservation from the run's own record; a lease increase alone proves no start. True: it wrote."""
    rd = q.redrive_lib()
    h = ((e.get("redrive") or {}).get("held") or {}).get("start") or {}
    if h.get("host") != q.host_name():
        return False
    if rd._changed(q, "on"):
        return False
    newer = [a for a in q.history_of(e) if a.get("n", 0) > h["park"]["lease"]]
    mine = e.get("id") == h.get("put_id")
    if mine and e.get("state") not in ("queued", q.PARKED) and not e.get("session"):
        return False   # claimed again before this pass: the try belongs to that claim, whose own end settles it
    result = "started" if any(a.get("session") for a in newer) or e.get("session") and e.get("state") == "running" else \
        "wait" if newer and (newer[-1].get("cls") == "wait" or newer[-1].get("code") == "reservation expired") else "failed" if newer else ""
    if not result and e.get("state") == q.PARKED and q.now() - h["at"] >= 600:
        # Its put never took this park: closing first fences an orphaned late producer out. One that did, parked again
        # with no attempt of its own (unclaimed), ran nothing: its try comes back.
        result = "wait" if mine else "failed"
    return bool(result) and rd.settle(q, s, k, h["rid"], result) == "closed"

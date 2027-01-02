#!/usr/bin/env python3
"""S7 of docs/queue-no-eat-2026-11-16.md: blame and bounds — `queue_blame.py`, `dispatch-queue` and `limits`.

Covers:
  1. All nineteen scenarios of `sim.py` plus the twentieth ("one host's login failing every run with an arm
     fault is benched as a host and arm, and parks no job") across multiple seeds against `queue_blame.py`,
     asserting I1–I5 and E1/E2/E4 every tick, plus `fold_moves` reconstruction parity.
  2. Store and CLI integration on a bare git queue home (`T/queue.git`):
     - `(host, kind)` breaker from the moves log, strike + host-skip clear, trip-1 quiet vs trip-2 `queue-breaker` card
     - canary probe (`DISPATCH_QUEUE_CANARY` and `--jobbin --probe`), half-open 1-trial cap, trial cleared on ask,
       cancel, fail (struck before budget check, doubled cool-down) and pass (breaker closed, trips=0)
     - `(host, arm)` single-host arm breaker (0 budget spent) and `(*, arm)` fleet-wide arm breaker (canary closes directly)
     - poison rule, fleet-code guard (`queue-fleet-fault` card), sole-host park and evidence unpark when breaker opens
     - S8 carry: provisional `ended` + `finish-result` coalesced once per lease; non-GitHub `landed` counted as good
     - 6-hour unclaimed park (`wharf-runs/queue-unclaimed`) and `park_spent` 1-`ls-remote`-per-sweep pass
     - `dispatch-queue health` (`--json` & text, `--store`), scope-store card redaction, `audit --no-eat` clean over
       all S7 move lines, all 24 `dispatch-queue limit` keys, and `wharf-runs/queue-ledger = off`.

Run by test_queue.sh inside its scratch HOME and config dir:
    python3 test_queue_blame.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T.
"""
import copy
import inspect
import json
import os
import random
import shutil
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_queue.sh")
for _dk in [k for k in os.environ if k.startswith("DISPATCH_") and k not in ("DISPATCH_LAUNCHCTL", "DISPATCH_SUDO")]:
    os.environ.pop(_dk, None)
for _uk in ("WEEKLY_RUN", "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
            "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "XPC_SERVICE_NAME", "REGATTA_QUEUE_ACTOR"):
    os.environ.pop(_uk, None)
os.environ.setdefault("BUILDERCOIN_PUBLISH", "off")
os.environ.setdefault("ACCOUNTS_FILE", str(T / "no-accounts.json"))
os.environ.setdefault("DISPATCH_LAUNCHCTL", str(T / "launchctl"))
os.environ.setdefault("DISPATCH_QUEUE_START_PAUSE", "0")
os.environ.setdefault("DISPATCH_HOST", "laptop")
if not os.environ.get("GIT_CONFIG_GLOBAL"):
    _gc = T / "s7-gitconfig"
    _gc.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n", encoding="utf-8")
    os.environ["GIT_CONFIG_GLOBAL"] = str(_gc)
B = Path(QB).parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "modules/regatta/hooks"))
import common  # noqa: E402

q = common.load_source("dq_s7", QB)
qb = common.load_source("qb_s7", str(B / "queue_blame.py"))

QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
URL = str(T / "queue.git")
CTX = ["--cap", "3", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
REPO = T / "s7-repo"
ORIGIN = T / "s7-origin.git"
QL = q.logdir() / "queue.jsonl"
CFG = Path(os.environ["REGATTA_CONFIG"])
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    p = Path(p)
    assert str(p.resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return p


def cfg_write(rel, text):
    p = own(CFG / rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def cfg_drop(*rels):
    for rel in rels:
        p = own(CFG / rel)
        if p.exists() or p.is_symlink():
            p.unlink()


# =====================================================================================================================
# 1. All 20 simulation scenarios (`sim.py`'s 19 + the 20th host-and-arm login fault scenario) over `queue_blame.py`
# =====================================================================================================================
print("S7.1: 20 simulation scenarios over queue_blame.py (I1-I5, E1, E2, E4 and fold_moves parity)")

TICK = 60
SIM_SWEEP = 10
RETIRE_TICKS = 6 * 60


def sim_new(fleet):
    st = qb.new_state(fleet=fleet)
    st.update(jobs={}, gone=[], seen={h: 0 for h in fleet}, hw={})
    return st


def sim_claimable(L, key, host, arm, now_s, lim):
    e = L["jobs"].get(key)
    if not e or e["state"] != qb.QUEUED:
        return "it is %s" % (e["state"] if e else "gone")
    if host in L["retired"]:
        return "this host is retired"
    if now_s < e.get("not_before", 0):
        return "not before its retry time"
    if e.get("eligible") and host not in e["eligible"]:
        return "not eligible here"
    if e.get("needs_arm") and arm != e["needs_arm"]:
        return "its remedy needs the %s arm" % e["needs_arm"]
    if e.get("skip", {}).get(host, 0) > now_s:
        return "skip"
    return qb.claim_hold(L, host, e["kind"], arm, now_s)


def sim_park(L, e, now_s, reason, cls, code, by, wake=None, by_evidence=False):
    e.update(state=qb.PARKED, lease=None,
             park={"reason": reason, "cls": cls, "code": code, "at": now_s, "by": by, "wake": wake,
                   "by_evidence": by_evidence})
    L["job_parks"][e["key"]] = cls
    L["log"].append({"at": now_s, "key": e["key"], "move": "parked", "reason": reason, "cls": cls, "code": code})


def sim_end_lease(L, e, now_s, outcome, cls, code, **kw):
    lease = e["lease"]
    wt = qb.clear_trial(L, e["key"], lease["n"], lease["host"], e["kind"], lease["arm"])
    a = dict({"n": lease["n"], "host": lease["host"], "arm": lease["arm"],
              "kind": qb.kind_of(e["kind"], lease["arm"]), "at": lease["at"], "end": now_s,
              "outcome": outcome, "cls": cls, "code": code, "step": e["step"]}, **kw)
    if wt[0]:
        a["trial"] = True
        if cls in qb.HOSTISH:
            a["struck"] = True
    if wt[1]:
        a["arm_trial"] = True
    e["attempts"].append(a)
    e["lease"] = None
    return a, wt


def sim_budget(L, e, a, now_s, lim):
    unf = len([x for x in qb.counted(e) if x.get("cls") == "unfinished"])
    if len(qb.counted(e)) >= lim["attempts"] or unf > lim["unfinished"] or len(qb.failed(e)) >= lim["attempts_hard"]:
        ev = (a.get("cls") in qb.HOSTISH and len(qb.failed(e)) < lim["attempts_hard"] and unf <= lim["unfinished"])
        sim_park(L, e, now_s, "its budget is spent (%d attempts, %d cut unfinished)" % (len(qb.failed(e)), unf),
                 "budget", a.get("code", ""), a["host"], by_evidence=ev)
        return True
    return False


def sim_lost(L, e, now_s, lim, code, by):
    a, wt = sim_end_lease(L, e, now_s, "lost", "lost", code, by=by)
    e["state"] = qb.QUEUED
    if not a.get("struck"):
        e["skip"][a["host"]] = now_s + lim["skip"]
    if not sim_budget(L, e, a, now_s, lim):
        qb.settle_entry(L, L["jobs"], e["key"], e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
    return a


def sim_apply(L, op, lim):
    kind, key, now_s = op["op"], op.get("key"), op["now"]
    e = L["jobs"].get(key)
    if op.get("host") and kind in ("claim", "start", "beat", "settle", "seen"):
        L["seen"][op["host"]] = now_s
    if kind == "seen":
        return True, "seen"
    if kind == "remove":
        L["log"].append({"at": now_s, "key": key, "move": "remove-refused", "by": op.get("by")})
        return False, "refused: an entry leaves only from done"
    if kind == "canary":
        return qb.canary(L, op["host"], op["kind"], op["ok"], now_s, lim)
    if kind == "retire":
        h = op["host"]
        if h in L["retired"]:
            return False, "already retired"
        L["retired"].append(h)
        L["log"].append({"at": now_s, "key": None, "move": "host-retired", "host": h, "by": op.get("by")})
        for je in list(L["jobs"].values()):
            if je["state"] in qb.LIVE and je["lease"]["host"] == h:
                sim_lost(L, je, now_s, lim, "host retired", op.get("by", "the owner"))
        return True, "retired"
    if kind == "unretire":
        if op["host"] not in L["retired"]:
            return False, "not retired"
        L["retired"].remove(op["host"])
        return True, "unretired"
    if kind == "put":
        new_e = {"key": key, "id": op["id"], "kind": op.get("kind", "build"), "step": 1, "state": qb.QUEUED,
                 "n": L["hw"].get(key, 0), "lease": None, "attempts": [], "since": 0, "not_before": 0, "skip": {},
                 "park": None, "proof": None, "expiries": 0, "remedies": 0, "eligible": op.get("eligible"),
                 "handover": op.get("handover", True), "put_at": now_s, "by": op.get("by")}
        if e is None:
            L["jobs"][key] = new_e
            return True, "queued"
        if e["state"] == qb.DONE:
            L["gone"].append({"key": key, "id": e["id"], "at": now_s, "action": "superseded", "proof": e["proof"]})
            new_e["n"] = e["n"]
            L["jobs"][key] = new_e
            L["job_parks"].pop(key, None)
            return True, "queued"
        if e["state"] == qb.PARKED:
            if not op.get("person"):
                return False, "parked"
            e.update(state=qb.QUEUED, park=None, since=len(e["attempts"]), skip={}, not_before=0, expiries=0, remedies=0, needs_arm=None)
            L["job_parks"].pop(key, None)
            return True, "unparked"
        if e["state"] in qb.LIVE:
            if op.get("next") and op.get("by") == e["lease"].get("session"):
                e["next"] = True
                return True, "next-recorded"
            return False, "busy"
        if e["state"] == qb.LANDING:
            return False, "landing"
        return False, "queued-already"
    if e is None:
        return False, "gone"
    if kind == "claim":
        why = sim_claimable(L, key, op["host"], op.get("arm", "claude"), now_s, lim)
        if why:
            return False, why
        e["n"] += 1
        L["hw"][key] = e["n"]
        e["state"] = qb.RESERVED
        e["lease"] = {"host": op["host"], "n": e["n"], "arm": op.get("arm", "claude"), "at": now_s, "hb": now_s, "session": None}
        qb.mark_trial(L, key, e["n"], op["host"], e["kind"], e["lease"]["arm"], now_s)
        return True, e["n"]
    if kind == "start":
        if not (e["state"] == qb.RESERVED and e["lease"] and e["lease"]["host"] == op.get("host") and e["lease"]["n"] == op.get("n")):
            return False, "stale"
        e["state"] = qb.RUNNING
        e["lease"].update(hb=now_s, session=op.get("session"))
        return True, "running"
    if kind == "beat":
        if not (e["state"] == qb.RUNNING and e["lease"] and e["lease"]["host"] == op.get("host") and e["lease"]["n"] == op.get("n")):
            return False, "stale" if not (e["state"] in qb.LIVE and e["lease"] and e["lease"]["host"] == op.get("host") and e["lease"]["n"] == op.get("n")) else "not started"
        e["lease"]["hb"] = now_s
        return True, "beaten"
    if kind == "expire-reservation":
        if e["state"] != qb.RESERVED or e["lease"]["hb"] != op.get("seen_hb") or now_s - e["lease"]["hb"] < lim["reserve_ttl"]:
            return False, "not expired"
        e["expiries"] += 1
        a = sim_lost(L, e, now_s, lim, "reservation expired", op["by"])
        if e["state"] == qb.QUEUED and e["expiries"] >= lim["expiries"]:
            sim_park(L, e, now_s, "its claims keep expiring before a start", "host", "reservation expired", a["host"])
        return True, e["state"]
    if kind == "settle":
        if not (e["state"] in qb.LIVE and e["lease"] and e["lease"]["host"] == op.get("host") and e["lease"]["n"] == op.get("n")):
            return False, "stale"
        out, cls, code = op["outcome"], op.get("cls"), op.get("code", "")
        if out in ("built", "launched", "asked") and e["state"] != qb.RUNNING:
            return False, "no run"
        if out == "built" and not (op.get("proof") or {}).get("tip_on_origin"):
            return False, "no proof"
        if out == "launched" and not all((op.get("proof") or {}).get(f) for f in ("head", "pr")):
            return False, "no proof"
        if out not in ("built", "launched", "asked") and cls not in qb.CLASSES:
            cls = "unknown"
        a, wt = sim_end_lease(L, e, now_s, out, cls, code)
        if out == "built":
            qb.settle_entry(L, L["jobs"], key, e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
            e["needs_arm"] = None
            if e.pop("next", None):
                e.update(state=qb.QUEUED, step=e["step"] + 1, since=len(e["attempts"]), skip={}, not_before=0, expiries=0, remedies=0)
            elif e["handover"]:
                e.update(kind="finish", state=qb.QUEUED, tip=op["proof"]["tip"], since=len(e["attempts"]), skip={}, not_before=0, expiries=0, remedies=0)
            else:
                sim_park(L, e, now_s, "built; a person lands it", "person", "land", a["host"], wake="landed")
            return True, e["state"]
        if out == "launched":
            qb.settle_entry(L, L["jobs"], key, e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
            e.update(state=qb.LANDING, launched_at=now_s, head=(op.get("proof") or {}).get("head"), pr=(op.get("proof") or {}).get("pr"))
            return True, qb.LANDING
        if out == "asked":
            qb.settle_entry(L, L["jobs"], key, e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
            sim_park(L, e, now_s, "waits for an answer", "person", code or "ask", a["host"], wake="answer")
            return True, qb.PARKED
        if cls == "wait":
            qb.settle_entry(L, L["jobs"], key, e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
            e.update(state=qb.QUEUED, not_before=max(op.get("until", 0), now_s))
            return True, qb.QUEUED
        if cls == "job":
            qb.settle_entry(L, L["jobs"], key, e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
            if code in qb.REMEDIABLE and e["remedies"] < lim["remedy"]:
                e["remedies"] += 1
                e.update(state=qb.QUEUED, needs_arm="claude", remedy=code)
                return True, qb.QUEUED
            sim_park(L, e, now_s, "the job cannot run as put", "job", code, a["host"], wake=code if code in qb.REMEDIABLE else None)
            return True, qb.PARKED
        if sim_budget(L, e, a, now_s, lim):
            qb.settle_entry(L, L["jobs"], key, e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
            return True, qb.PARKED
        e["state"] = qb.QUEUED
        k_fail = max(1, len(qb.failed(e)) + len([x for x in e["attempts"][e["since"]:] if x.get("cls") == "arm"]))
        if cls in qb.HOSTISH and not a.get("struck"):
            if not (e.get("eligible") and len(e["eligible"]) == 1):
                here = len([x for x in qb.failed(e) if x["host"] == a["host"] and x["cls"] in qb.HOSTISH])
                e["skip"][a["host"]] = now_s + min(lim["skip"] * 2 ** (here - 1), lim["skip_max"])
            else:
                e["not_before"] = now_s + min(lim["backoff"] * 2 ** (k_fail - 1), lim["backoff_max"])
        if cls in ("arm", "unknown") and not a.get("struck"):
            e["not_before"] = max(e.get("not_before", 0), now_s + min(lim["backoff"] * 2 ** (k_fail - 1), lim["backoff_max"]))
        if cls == "unfinished":
            e["continue"] = True
        qb.settle_entry(L, L["jobs"], key, e, a, now_s, lim, active_hosts=L["fleet"], was_trial=wt)
        return True, e["state"]
    if kind == "idle":
        if e["state"] != qb.QUEUED or now_s < e.get("not_before", 0):
            return False, "not idle"
        arms = [e["needs_arm"]] if e.get("needs_arm") else ["claude", "vendor"]
        if any(sim_claimable(L, key, h, arm, now_s, lim) is None for h in (e.get("eligible") or L["fleet"]) for arm in arms):
            if e.pop("nohost_since", None) is not None:
                return True, "a host may take it again"
            return False, "a host may take it"
        if not e.get("nohost_since"):
            e["nohost_since"] = now_s
            return True, "no host may take it now"
        if now_s - e["nohost_since"] >= lim["unclaimed"]:
            sim_park(L, e, now_s, "no host may take it for %d h" % (lim["unclaimed"] // 3600), "host", "unclaimed", op.get("by", "-"))
            return True, qb.PARKED
        return False, "waiting"
    if kind == "prove":
        if e["state"] == qb.DONE or e["state"] in qb.LIVE:
            return False, "busy"
        proof = dict(op["proof"], road="landed")
        if e["state"] == qb.LANDING and e.get("head") and proof.get("head") != e["head"]:
            sim_park(L, e, now_s, "landed at a head its landing did not ready", "person", "head moved", op.get("by", "-"))
            return True, qb.PARKED
        e.update(state=qb.DONE, lease=None, park=None, proof=proof, done_at=now_s)
        L["job_parks"].pop(key, None)
        return True, qb.DONE
    if kind == "unpark":
        if e["state"] != qb.PARKED:
            return False, "not parked"
        if not op.get("person") and not (op.get("wake") and op["wake"] == e["park"].get("wake")):
            return False, "refused"
        e.update(state=qb.QUEUED, park=None, skip={}, not_before=0, remedies=0, needs_arm=None)
        if op.get("person"):
            e.update(since=len(e["attempts"]), expiries=0)
        L["job_parks"].pop(key, None)
        return True, qb.QUEUED
    if kind == "expire":
        if e["state"] != qb.DONE or now_s - e.get("done_at", now_s) < lim["done_ttl"]:
            return False, "kept"
        L["gone"].append({"key": key, "id": e["id"], "at": now_s, "action": "expired", "proof": e["proof"]})
        L["hw"][key] = e["n"]
        del L["jobs"][key]
        return True, "expired"
    return False, "unknown"


class SimHost:
    def __init__(self, name, cap=2, eater=None, arm="claude", watch=True, arm_eater=False):
        self.name, self.cap, self.eater, self.arm, self.watch, self.arm_eater = name, cap, eater, arm, watch, arm_eater
        self.up, self.frozen, self.net, self.check = True, False, True, False
        self.runs = {}
        self.stall = 0


class SimWorld:
    def __init__(self, seed, hosts, jobs, chaos=(), flake=0.0, arm_down=(), bad_release=(), horizon=4000, lim=None, main_moves=None):
        self.r = random.Random(seed)
        self.L = sim_new([h.name for h in hosts])
        self.lim = qb.copy_limits(lim)
        self.hosts = {h.name: h for h in hosts}
        self.jobs = jobs
        self.chaos = sorted(chaos)
        self.flake, self.arm_down, self.bad_release, self.horizon = flake, arm_down, bad_release, horizon
        self.main_moves = main_moves
        self.put_ids, self.truth, self.bad = [], {}, []
        self.cuts = {}

    def ap(self, op, t):
        return sim_apply(self.L, dict(op, now=t * TICK), self.lim)

    def plan(self, h, key, t):
        p, e = self.jobs[key], self.L["jobs"][key]
        if p.get("poison") == "det":
            return (1, "failed", "job", "no brief")
        if p.get("poison") == "unk":
            return (2, "failed", "unknown", "no reason kept")
        if h.arm_eater:
            return (2, "failed", "arm", "login expired on host")
        if h.eater:
            return (2, "failed", self.r.choice(["unknown", "host"]), "died at its start")
        if any(a <= t < b for a, b in self.bad_release) and self.r.random() < 0.5:
            return (2, "failed", "host", "the release's fault")
        if any(a <= t < b for a, b in self.arm_down):
            return (3, "failed", "arm", "API error")
        if p.get("conflict") and e["kind"] == "build" and not (self.main_moves is not None and t >= self.main_moves):
            if e.get("needs_arm") == "claude" and h.arm == "claude" and self.r.random() < p["conflict"]:
                p["conflict"] = 0
            else:
                return (1, "failed", "job", "base conflicts")
        if self.r.random() < self.flake:
            return (self.r.randint(2, 20), "failed", "unknown", "a flake")
        if e["kind"] == "build" and self.cuts.get(key, 0) < p.get("cuts", 0):
            return (p.get("size", 30), "failed", "unfinished", "cut at its lifetime")
        if e["kind"] == "build" and p.get("ask") and not p.get("asked"):
            return (p.get("size", 30), "asked", None, "ask")
        return (p.get("size", 30) if e["kind"] == "build" else 10, "built" if e["kind"] == "build" else "launched", None, "")

    def own_dead(self, h, t):
        for key, e in list(self.L["jobs"].items()):
            if e["state"] in qb.LIVE and e["lease"]["host"] == h.name and key not in h.runs:
                self.ap({"op": "settle", "key": key, "host": h.name, "n": e["lease"]["n"],
                         "outcome": "failed", "cls": "host", "code": "its run died with no end recorded"}, t)

    def judge_write(self, key, host, n, accepted, t, what):
        tr = self.truth.get(key)
        if accepted and tr and (tr["host"], tr["n"]) != (host, n):
            self.bad.append("I2 t%d %s: %s accepted from %s n%d, holder is %s n%d" % (t, key, what, host, n, tr["host"], tr["n"]))

    def sweep(self, h, t):
        now_s = t * TICK
        self.ap({"op": "seen", "host": h.name}, t)
        for key, run in list(h.runs.items()):
            if not run["started"]:
                if run.get("stalled") and now_s - self.L["jobs"][key]["lease"]["at"] >= SIM_SWEEP * TICK \
                        and self.L["jobs"][key]["lease"]["n"] == run["n"]:
                    self.ap({"op": "settle", "key": key, "host": h.name, "n": run["n"],
                             "outcome": "failed", "cls": "host", "code": "its launcher stalled"}, t)
                    del h.runs[key]
                continue
            ok_b, _ = self.ap({"op": "beat", "key": key, "host": h.name, "n": run["n"]}, t)
            self.judge_write(key, h.name, run["n"], ok_b, t, "beat")
            if ok_b:
                run["ok_beat"] = now_s
            else:
                del h.runs[key]
        self.own_dead(h, t)
        for bkind in ("build:" + h.arm, "finish:" + h.arm):
            if qb.breaker(self.L, h.name, bkind, now_s) == "canary":
                self.ap({"op": "canary", "host": h.name, "kind": bkind, "ok": h.eater != "hard"}, t)
        if qb.breaker(self.L, h.name, "arm:" + h.arm, now_s) == "canary":
            self.ap({"op": "canary", "host": h.name, "kind": "arm:" + h.arm, "ok": not h.arm_eater}, t)
        if qb.breaker(self.L, "*", "arm:" + h.arm, now_s) == "canary":
            self.ap({"op": "canary", "host": "*", "kind": "arm:" + h.arm, "ok": not any(a <= t < b for a, b in self.arm_down)}, t)
        for key, e in list(self.L["jobs"].items()):
            st = e["state"]
            if st == qb.RESERVED and e["lease"]["host"] != h.name and now_s - e["lease"]["hb"] >= self.lim["reserve_ttl"]:
                self.ap({"op": "expire-reservation", "key": key, "by": h.name, "seen_hb": e["lease"]["hb"]}, t)
            elif st in qb.LIVE and e["lease"]["host"] != h.name and e["lease"]["host"] not in self.L["retired"] \
                    and now_s - self.L["seen"].get(e["lease"]["host"], 0) >= RETIRE_TICKS * TICK:
                self.ap({"op": "retire", "host": e["lease"]["host"], "by": "the owner"}, t)
            elif st == qb.LANDING and now_s - e["launched_at"] >= 20 * TICK:
                self.ap({"op": "prove", "key": key, "by": h.name, "proof": {"pr": e.get("pr"), "head": e.get("head"), "merge": "m%d" % t}}, t)
            elif st == qb.DONE:
                self.ap({"op": "expire", "key": key}, t)
            elif st == qb.QUEUED:
                self.ap({"op": "idle", "key": key, "by": h.name}, t)
            elif st == qb.PARKED and e["park"].get("wake") == "base conflicts" and self.main_moves is not None and t >= self.main_moves:
                self.ap({"op": "unpark", "key": key, "wake": "base conflicts", "by": h.name}, t)

    def host_tick(self, h, t, idx):
        if not h.up or h.frozen:
            return
        now_s = t * TICK
        if not h.net:
            for run in h.runs.values():
                if run["started"]:
                    run["left"] = max(run["left"] - 1, 0)
            return
        if h.check:
            h.check = False
            for key, run in list(h.runs.items()):
                ok_b, why = self.ap({"op": "beat", "key": key, "host": h.name, "n": run["n"]}, t)
                self.judge_write(key, h.name, run["n"], ok_b, t, "back")
                if not ok_b and why != "not started":
                    del h.runs[key]
                elif ok_b:
                    run["ok_beat"] = now_s
            self.own_dead(h, t)
            if h.name in self.L["retired"]:
                self.ap({"op": "unretire", "host": h.name}, t)
        if (t + idx) % SIM_SWEEP == 0:
            self.sweep(h, t)
        for key, run in list(h.runs.items()):
            if not run["started"]:
                if run.get("stalled"):
                    continue
                ok_s, _ = self.ap({"op": "start", "key": key, "host": h.name, "n": run["n"], "session": "s-%s-%d" % (h.name, run["n"])}, t)
                self.judge_write(key, h.name, run["n"], ok_s, t, "start")
                if not ok_s:
                    del h.runs[key]
                    continue
                run["started"] = True
                continue
            run["left"] -= 1
            if run["left"] <= 0:
                _, out, cls, code = run["plan"]
                p, e = self.jobs[key], self.L["jobs"][key]
                sop = {"op": "settle", "key": key, "host": h.name, "n": run["n"], "outcome": out, "cls": cls, "code": code}
                if out == "built":
                    sop["proof"] = {"tip": "t%d" % t, "tip_on_origin": True}
                    if e["step"] < p.get("steps", 1) and e["state"] == qb.RUNNING and e["lease"]["n"] == run["n"]:
                        self.ap({"op": "put", "key": key, "id": "x", "next": True, "by": e["lease"]["session"]}, t)
                if out == "launched":
                    sop["proof"] = {"pr": 100 + t, "head": "c%d" % t}
                ok_st, _ = self.ap(sop, t)
                self.judge_write(key, h.name, run["n"], ok_st, t, "settle")
                if ok_st and cls == "unfinished":
                    self.cuts[key] = self.cuts.get(key, 0) + 1
                if ok_st and out == "asked":
                    p["asked"] = True
                    self.answers.append((t + 30, key))
                del h.runs[key]
        while len(h.runs) < h.cap:
            key = next((k for k in sorted(self.L["jobs"], key=lambda k: self.L["jobs"][k]["put_at"])
                        if not sim_claimable(self.L, k, h.name, h.arm, now_s, self.lim)), None)
            if key is None:
                break
            ok_c, _ = self.ap({"op": "claim", "key": key, "host": h.name, "arm": h.arm}, t)
            if not ok_c:
                break
            n = self.L["jobs"][key]["n"]
            self.truth[key] = {"host": h.name, "n": n}
            pl = self.plan(h, key, t)
            h.runs[key] = {"n": n, "ok_beat": now_s, "plan": pl, "left": pl[0], "started": False}
            if h.stall > 0:
                h.stall -= 1
                h.runs[key]["stalled"] = True

    def run(self):
        self.answers = []
        chaos = list(self.chaos)
        pending = sorted(self.jobs.items(), key=lambda kv: kv[1].get("at", 0))
        names = list(self.hosts)
        for t in range(self.horizon):
            while pending and pending[0][1].get("at", 0) <= t:
                key, p = pending.pop(0)
                jid = "j-%s" % key
                self.ap({"op": "put", "key": key, "id": jid, "eligible": p.get("eligible"),
                         "handover": p.get("handover", True), "by": "a session"}, t)
                self.put_ids.append(jid)
            while chaos and chaos[0][0] <= t:
                _, hn, what = chaos.pop(0)
                h = self.hosts[hn]
                if what == "crash":
                    h.up, h.runs = False, {}
                elif what == "boot":
                    h.up, h.check = True, True
                elif what == "freeze":
                    h.frozen = True
                elif what == "thaw":
                    h.frozen, h.check = False, True
                elif what == "cut":
                    h.net = False
                elif what == "join":
                    h.net, h.check = True, True
                elif what == "reput":
                    for key, e in self.L["jobs"].items():
                        if e["state"] == qb.PARKED:
                            ok_p, _ = self.ap({"op": "put", "key": key, "id": "again-%s-%d" % (key, t), "by": "a retry loop"}, t)
                            if ok_p:
                                self.bad.append("t%d re-put unparked %s" % (t, key))
                elif what == "remove":
                    for key in list(self.L["jobs"]):
                        self.ap({"op": "remove", "key": key, "by": hn}, t)
            for due, key in list(self.answers):
                if due <= t:
                    self.answers.remove((due, key))
                    self.ap({"op": "unpark", "key": key, "by": "the owner", "person": True}, t)
            order = names[:]
            self.r.shuffle(order)
            for hn in order:
                self.host_tick(self.hosts[hn], t, names.index(hn))
            here = {e["id"] for e in self.L["jobs"].values()}
            left = {g["id"]: g for g in self.L["gone"]}
            for jid in self.put_ids:
                if jid not in here and (jid not in left or (left[jid].get("proof") or {}).get("road") not in qb.PROOFS):
                    self.bad.append("I1 t%d eaten %s" % (t, jid))
            running = {}
            for h in self.hosts.values():
                if h.up and not h.frozen:
                    for key, run in h.runs.items():
                        if run["started"]:
                            running.setdefault(key, []).append(h.name)
            for k, v in running.items():
                if len(v) > 1:
                    self.bad.append("I3 t%d two runners of %s: %s" % (t, k, v))
            for e in self.L["jobs"].values():
                if len(qb.counted(e)) > self.lim["attempts"] or len(qb.failed(e)) > self.lim["attempts_hard"]:
                    self.bad.append("I4 t%d %s counted %d failed %d" % (t, e["key"], len(qb.counted(e)), len(qb.failed(e))))
            for bname, hrow in self.L["health"].items():
                if hrow["trial"]:
                    te = self.L["jobs"].get(hrow["trial"][0])
                    if not te or te["state"] not in qb.LIVE or not te["lease"] or te["lease"]["n"] != hrow["trial"][1]:
                        self.bad.append("I5 t%d stuck trial %s -> %s" % (t, bname, hrow["trial"]))
            if (not pending and not chaos and not self.answers
                    and all(e["state"] in (qb.DONE, qb.PARKED) for e in self.L["jobs"].values()) and t > 50
                    and not (self.main_moves is not None and t < self.main_moves + SIM_SWEEP + 1)):
                break
        gone_ids = {g["id"] for g in self.L["gone"]}
        res = {"done": 0, "parked": {}, "bad": self.bad, "log": self.L["log"]}
        for key, p in self.jobs.items():
            e = self.L["jobs"].get(key)
            if e is None:
                if ("j-" + key) in gone_ids:
                    res["done"] += 1
                continue
            if e["state"] == qb.DONE:
                res["done"] += 1
                if p.get("poison"):
                    self.bad.append("E2 poison %s is done" % key)
            elif e["state"] == qb.PARKED:
                c = e["park"]["cls"]
                res["parked"][c] = res["parked"].get(c, 0) + 1
            elif any(h.up and not h.eater and not h.arm_eater for h in self.hosts.values()) and not p.get("may_wait"):
                self.bad.append("E1 %s still %s at horizon" % (key, e["state"]))
        for h in self.hosts.values():
            if (h.eater or h.arm_eater) and not any(m["move"] == "breaker-open" and m.get("host") == h.name for m in self.L["log"]) \
                    and sum(1 for e in self.L["jobs"].values() for a in e["attempts"] if a["host"] == h.name) >= self.lim["trip"] + 2:
                self.bad.append("E4 eater %s never tripped" % h.name)
        return res


def make_jobs(n, r, **over):
    return {"job%02d" % i: dict({"at": r.randint(0, 120), "size": r.randint(15, 90)}, **over) for i in range(n)}


SCENARIOS = [
    "healthy fleet, 3% flakes",
    "one eater of four hosts",
    "an eater whose CLI never starts (its canary fails)",
    "two poison jobs (one says why, one does not)",
    "an eater and a poison job together",
    "two eaters of five hosts",
    "a host dies for good mid-run; another reboots",
    "a host loses the network for 2 h mid-run",
    "the same, its watcher dead while its runs live",
    "a host sleeps 3 h with runs, then wakes",
    "the arm is down for 40 min on every host",
    "the arm is down for 6 h",
    "a bad release: every host fails half its starts for 90 min",
    "runs cut unfinished: two fit on a later try, one never",
    "a job only an eater may take",
    "builds that ask, and builds a person lands",
    "claims that never start; a host dies between claim and start",
    "two-step jobs, base conflicts, a retry loop and an old remover",
    "everything at once",
    "one host's login failing every run with an arm fault is benched as a host and arm, and parks no job",
]


def build_scenario(name, seed):
    r = random.Random(seed * 7919 + sum(map(ord, name)) % 1000)

    def H(n=4, **special):
        return [SimHost("h%d" % i, cap=2, **special.get("h%d" % i, {})) for i in range(n)]

    if name == "healthy fleet, 3% flakes":
        return SimWorld(seed, H(), make_jobs(30, r), flake=0.03)
    if name == "one eater of four hosts":
        return SimWorld(seed, H(h0={"eater": "soft"}), make_jobs(30, r), flake=0.02)
    if name == "an eater whose CLI never starts (its canary fails)":
        return SimWorld(seed, H(h2={"eater": "hard"}), make_jobs(30, r), flake=0.02)
    if name == "two poison jobs (one says why, one does not)":
        j = make_jobs(30, r)
        j["job03"]["poison"], j["job07"]["poison"] = "det", "unk"
        return SimWorld(seed, H(), j, flake=0.02)
    if name == "an eater and a poison job together":
        j = make_jobs(30, r)
        j["job05"]["poison"] = "unk"
        return SimWorld(seed, H(h1={"eater": "soft"}), j, flake=0.02)
    if name == "two eaters of five hosts":
        return SimWorld(seed, H(n=5, h0={"eater": "soft"}, h3={"eater": "hard"}), make_jobs(30, r), flake=0.02)
    if name == "a host dies for good mid-run; another reboots":
        return SimWorld(seed, H(), make_jobs(24, r), chaos=[(40, "h0", "crash"), (60, "h2", "crash"), (240, "h2", "boot")], flake=0.01)
    if name == "a host loses the network for 2 h mid-run":
        return SimWorld(seed, H(), make_jobs(24, r), chaos=[(40, "h1", "cut"), (160, "h1", "join")], flake=0.01)
    if name == "the same, its watcher dead while its runs live":
        return SimWorld(seed, H(h1={"watch": False}), make_jobs(24, r), chaos=[(40, "h1", "cut"), (160, "h1", "join")], flake=0.01)
    if name == "a host sleeps 3 h with runs, then wakes":
        return SimWorld(seed, H(), make_jobs(24, r), chaos=[(40, "h3", "freeze"), (220, "h3", "thaw")], flake=0.01)
    if name == "the arm is down for 40 min on every host":
        return SimWorld(seed, H(), make_jobs(24, r), arm_down=[(30, 70)], flake=0.01)
    if name == "the arm is down for 6 h":
        return SimWorld(seed, H(), make_jobs(24, r), arm_down=[(30, 390)], flake=0.01)
    if name == "a bad release: every host fails half its starts for 90 min":
        return SimWorld(seed, H(), make_jobs(30, r), bad_release=[(30, 120)], flake=0.01)
    if name == "runs cut unfinished: two fit on a later try, one never":
        j = make_jobs(20, r)
        j["job01"]["cuts"], j["job02"]["cuts"], j["job04"]["cuts"] = 1, 2, 99
        return SimWorld(seed, H(), j, flake=0.01)
    if name == "a job only an eater may take":
        j = make_jobs(20, r)
        j["job06"]["eligible"] = ["h0"]
        j["job06"]["may_wait"] = True
        return SimWorld(seed, H(h0={"eater": "soft"}), j, flake=0.01)
    if name == "builds that ask, and builds a person lands":
        j = make_jobs(20, r)
        j["job02"]["ask"] = True
        j["job09"]["handover"] = False
        return SimWorld(seed, H(), j, flake=0.01)
    if name == "claims that never start; a host dies between claim and start":
        hs = H()
        hs[1].stall = 3
        return SimWorld(seed, hs, make_jobs(20, r), chaos=[(30, "h2", "crash"), (200, "h2", "boot")], flake=0.01)
    if name == "two-step jobs, base conflicts, a retry loop and an old remover":
        j = make_jobs(24, r)
        for k in ("job01", "job05", "job09"):
            j[k]["steps"] = 2
        for k in ("job03", "job11", "job13", "job17"):
            j[k]["conflict"] = 0.5
        j["job07"]["poison"] = "det"
        return SimWorld(seed, H(n=5, h4={"arm": "vendor"}), j, flake=0.01, main_moves=900,
                        chaos=[(300, "h0", "reput"), (330, "h0", "reput"), (360, "h0", "reput"), (400, "h1", "remove")])
    if name == "everything at once":
        j = make_jobs(40, r)
        j["job03"]["poison"], j["job11"]["poison"], j["job04"]["cuts"], j["job20"]["ask"] = "unk", "det", 1, True
        j["job22"]["steps"], j["job25"]["conflict"] = 2, 0.5
        return SimWorld(seed, H(n=6, h2={"eater": "soft"}), j, flake=0.03, arm_down=[(200, 230)], main_moves=1200,
                        chaos=[(50, "h0", "crash"), (90, "h4", "cut"), (200, "h4", "join"), (120, "h5", "freeze"),
                               (260, "h5", "thaw"), (300, "h0", "boot"), (500, "h3", "reput"), (520, "h3", "remove")])
    if name == "one host's login failing every run with an arm fault is benched as a host and arm, and parks no job":
        return SimWorld(seed, H(h0={"arm_eater": True}), make_jobs(30, r), flake=0.01)
    raise AssertionError("unknown scenario: " + name)


SEEDS = 5
for sc_name in SCENARIOS:
    sc_bad = []
    sc_parks = {}
    sc_done = 0
    sc_jobs = 0
    sc_logs = []
    for seed in range(SEEDS):
        w = build_scenario(sc_name, seed)
        res = w.run()
        sc_jobs += len(w.jobs)
        sc_done += res["done"]
        for pk, pv in res["parked"].items():
            sc_parks[pk] = sc_parks.get(pk, 0) + pv
        sc_bad.extend("seed %d: %s" % (seed, b) for b in res["bad"])
        sc_logs.extend(res["log"])
    extra_ok = True
    if sc_name == "the arm is down for 6 h":
        extra_ok = (sc_parks == {} and sc_done == sc_jobs
                    and any(m["move"] == "breaker-open" and m.get("host") == "*" for m in sc_logs))
    elif sc_name == "a job only an eater may take":
        extra_ok = sc_done == (sc_jobs - SEEDS)
    elif sc_name == "one host's login failing every run with an arm fault is benched as a host and arm, and parks no job":
        extra_ok = (
            sc_parks == {}
            and sc_done == sc_jobs
            and any(m["move"] == "breaker-open" and m.get("host") == "h0" and m.get("kind") == "arm:claude" for m in sc_logs)
            and not any(m["move"] == "breaker-open" and m.get("host") == "*" for m in sc_logs)
        )
    ok(not sc_bad and extra_ok, "sim [%s]: %d seeds, %d/%d done, parks=%s (%s)"
       % (sc_name, SEEDS, sc_done, sc_jobs, sc_parks or "none", sc_bad[:1] or "all invariants held"))

# Also verify `fold_moves` + `coalesce_moves` directly reconstructs multi-host breaker state & trials:
fm_moves = [
    {"at": 100, "move": "put", "key": "fleet:repo--m1", "job_id": "jm1", "kind": "build"},
    {"at": 110, "move": "claim", "key": "fleet:repo--m1", "claimed_by": "laptop", "n": 1, "kind": "build", "arm": "claude"},
    {"at": 120, "move": "word", "word": "settle", "key": "fleet:repo--m1", "job_id": "jm1", "lease": 1, "outcome": "failed", "cls": "host", "code": "x", "holder": "laptop", "entry_kind": "build", "arm": "claude"},
    {"at": 130, "move": "put", "key": "fleet:repo--m2", "job_id": "jm2", "kind": "build"},
    {"at": 140, "move": "claim", "key": "fleet:repo--m2", "claimed_by": "laptop", "n": 1, "kind": "build", "arm": "claude"},
    {"at": 150, "move": "word", "word": "settle", "key": "fleet:repo--m2", "job_id": "jm2", "lease": 1, "outcome": "failed", "cls": "unknown", "code": "y", "holder": "laptop", "entry_kind": "build", "arm": "claude"},
    {"at": 160, "move": "put", "key": "fleet:repo--m3", "job_id": "jm3", "kind": "build"},
    {"at": 170, "move": "claim", "key": "fleet:repo--m3", "claimed_by": "laptop", "n": 1, "kind": "build", "arm": "claude"},
    {"at": 180, "move": "word", "word": "settle", "key": "fleet:repo--m3", "job_id": "jm3", "lease": 1, "outcome": "failed", "cls": "host", "code": "z", "holder": "laptop", "entry_kind": "build", "arm": "claude"},
    {"at": 3900, "move": "canary", "breaker_host": "laptop", "breaker_kind": "build:claude", "ok": True},
    {"at": 3910, "move": "claim", "key": "fleet:repo--m1", "claimed_by": "laptop", "n": 2, "kind": "build", "arm": "claude"},
]
fm_st = qb.fold_moves(fm_moves, entries={"repo--m1": {"state": "claimed", "lease_n": 2}}, now=3920)
fm_st_dead = qb.fold_moves(fm_moves, entries={"repo--m1": {"state": "queued", "lease_n": 2}}, now=3920)
ok(qb.breaker(fm_st, "laptop", "build:claude", 3920) == "half"
   and fm_st["health"]["laptop|build:claude"]["trial"] == ["repo--m1", 2]
   and fm_st_dead["health"]["laptop|build:claude"]["trial"] is None,
   "fold_moves reconstructs half-open trial from moves log and reconciles stale trials against live entries (I5)")

# Lines written before S7 carry no `arm` on a claim and no `entry_kind` on an end (S7's landing review: on the live
# log they benched 17 breakers, the fleet's Claude arm by codex builders' preflight faults): they end leases and
# trials, and are no breaker's evidence
pre_moves = []
for i, h in enumerate(["laptop", "laptop", "laptop", "b1-codex", "b2-codex", "b3-codex"], 1):
    pre_moves.append({"at": 100 * i, "move": "claim", "key": "fleet:repo--p%d" % i, "claimed_by": h, "n": 1, "kind": "build"})
    pre_moves.append({"at": 100 * i + 50, "move": "word", "word": "settle", "key": "fleet:repo--p%d" % i, "job_id": "jp%d" % i,
                      "lease": 1, "outcome": "failed", "cls": "host" if h == "laptop" else "arm", "code": "vendor-preflight"})
pre_st = qb.fold_moves(pre_moves, entries={}, now=700)
ok(all(qb.breaker(pre_st, bh, bk, 700) == "closed" for bh, _, bk in (n.partition("|") for n in pre_st["health"]))
   and qb.breaker(pre_st, "*", "arm:claude", 700) == "closed" and qb.breaker(pre_st, "laptop", "build:claude", 700) == "closed",
   "  lines written before S7 (no `arm`, no `entry_kind`) trip no breaker: every one stays closed")
# queue-root-cause S5: the lander's put (word `land`) ends the built park, as the finish put it replaces did
LB = {"key": "fleet:repo--l1", "job_id": "jl1"}
land_moves = [dict(LB, at=90, move="put", kind="build"),
              dict(LB, at=100, move="claim", claimed_by="laptop", n=1, kind="build", arm="claude"),
              dict(LB, at=110, move="word", word="settle", lease=1, holder="laptop", entry_kind="build", arm="claude",
                   outcome="built", state="parked", park="built", park_cls="landing")]
ok(qb.fold_moves(land_moves, entries=None, now=200)["job_parks"].get("repo--l1") == "landing"
   and "repo--l1" not in qb.fold_moves(land_moves + [dict(LB, at=150, move="word", word="land", state="queued", was="parked",
                                                           actor="sweep")], entries=None, now=200)["job_parks"],
   "  the lander's put ends the built park in the fold")
mixed = [fm_moves[0], {k: v for k, v in fm_moves[1].items() if k != "arm"}, fm_moves[2]]
ok(qb.fold_moves(mixed, entries={}, now=200)["health"].get("laptop|build:claude", {"ring": []})["ring"] == [],
   "  an S7 end over a lease claimed before S7 is no evidence either")


# =====================================================================================================================
# 2. Store & CLI Integration Cases on T/queue.git
# =====================================================================================================================
print("S7.2: store and CLI integration (breakers, canaries, trials, poison, fleet-code, S8 carry, unclaimed, health, limits)")

now = 1_765_000_000
for _p in (REPO, ORIGIN):
    if _p.exists():
        shutil.rmtree(own(_p))
subprocess.run(["git", "init", "-q", "--bare", str(ORIGIN)], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", str(REPO)], check=True)
subprocess.run(["git", "-C", str(REPO), "config", "user.name", "t"], check=True)
subprocess.run(["git", "-C", str(REPO), "config", "user.email", "t@t"], check=True)
(REPO / "f").write_text("init\n", encoding="utf-8")
subprocess.run(["git", "-C", str(REPO), "add", "f"], check=True)
subprocess.run(["git", "-C", str(REPO), "commit", "-qm", "init"], check=True)
subprocess.run(["git", "-C", str(REPO), "remote", "add", "origin", str(ORIGIN)], check=True)
SHA1 = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
subprocess.run(["git", "--git-dir=%s" % ORIGIN, "fetch", "-q", str(REPO), "refs/heads/main:refs/heads/main"], check=True)
LOGBOOK_CALLS = T / "s7-logbook.jsonl"
ASK_STUB = T / "s7-ask-stub.py"
ASK_STUB.write_text("""#!/usr/bin/env python3
import json, os, types
GUARD_UNREAD = False
GUARDED = set()

class _HL:
    @staticmethod
    def guard_unread():
        return GUARD_UNREAD
    @staticmethod
    def guarded(repo):
        extra = {os.path.realpath(x) for x in os.environ.get("S7_GUARDED_REPOS", "").split(",") if x}
        rp = os.path.realpath(str(repo)) if repo else ""
        return str(repo) in GUARDED or rp in GUARDED or rp in extra

helmlib = _HL()

def issue_note(title, body, comment, labels=()):
    log_p = os.environ["S7_LOGBOOK_CALLS"]
    rows = []
    if os.path.exists(log_p):
        rows = [json.loads(x) for x in open(log_p, encoding="utf-8").read().splitlines() if x.strip()]
    opened = not any(r["title"] == title for r in rows)
    num = next((r["issue"] for r in rows if r["title"] == title), len(rows) + 1)
    row = {"issue": num, "opened": opened, "title": title, "body": body, "comment": comment, "labels": list(labels)}
    with open(log_p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\\n")
    return num, opened, None
""", encoding="utf-8")


def logbook_rows():
    if not LOGBOOK_CALLS.exists():
        return []
    return [json.loads(x) for x in LOGBOOK_CALLS.read_text(encoding="utf-8").splitlines() if x.strip()]


def events(kind=None):
    if not QL.exists():
        return []
    rows = [json.loads(x) for x in QL.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if kind is None or r.get("event") == kind]


def raw_moves():
    """Every host's lines of the store's moves log as their bytes say: moves_rows would read a missing actor `unknown`."""
    r = subprocess.run(QGIT + ["ls-tree", "-r", "--name-only", q.REF, "log/"], capture_output=True, text=True)
    return [json.loads(x) for name in (r.stdout.split() if r.returncode == 0 else [])
            for x in subprocess.run(QGIT + ["show", "%s:%s" % (q.REF, name)], capture_output=True, text=True,
                                    check=True).stdout.splitlines()]


def caused(line, by):
    """True when LINE, a consequence a settle had for another entry or the fleet, is the operation of topic BY's settle:
    its actor and op_id (queue-root-cause S31)."""
    settles = [x for x in raw_moves() if x.get("word") == "settle" and x.get("key") == "fleet:s7-repo--" + by]
    return bool(settles) and line.get("actor") == "session" and bool(line.get("op_id")) \
        and (line["actor"], line["op_id"]) == (settles[-1].get("actor"), settles[-1].get("op_id"))


UNMARKED = []   # each line a case wrote with no actor or no operation id, read before the case's store goes


def reset_store(hosts=("laptop", "buildbox", "studio")):
    global now
    UNMARKED.extend(x for x in raw_moves() if x.get("actor") not in q.ACTORS or not x.get("op_id"))
    now = 1_765_000_000
    for ref in (q.REF, q.HOSTS_REF):
        subprocess.run(QGIT + ["update-ref", "-d", ref], capture_output=True)
    for p in (q.qdir(), q.cache() / "queue-local", QL, q.logdir() / q.AUDIT_VERDICT, q.logdir() / "run-seed-runs", LOGBOOK_CALLS):
        p = own(p)
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    for d in (q.agents(), q.run_jobs()):
        for p in (d.glob("*.plist") if d.is_dir() else []):
            own(p).unlink()
    q._FRESH.clear()
    q._DOWN.clear()
    q._MOVES_CACHE.clear()
    q._LEDGER.clear()
    q._ASK.clear()
    cfg_write("wharf-runs/queue-repo", URL + "\n")
    cfg_write("helm/logbook-repo", "example/logbook\n")
    cfg_write("wharf-runs/features", "\n".join("%s:claude,codex" % h for h in hosts) + "\n")
    for h in hosts:
        rf = own(T / ("s7-host-%s.json" % h))
        rf.write_text(json.dumps({
            "host": h, "protocol": q.LEDGER_PROTOCOL, "at": now,
            "load": {}, "mem": {}, "limits": {}, "headroom": {"room": True},
            "slots": {"busy": 0, "cap": 3}, "runs": [],
        }), encoding="utf-8")
        rc, _, err = cli("hosts", "put", "--file", str(rf), "--refresh", *CTX, host=h, _INPROC="1")
        assert rc == 0, err


def cli(*args, host="laptop", at=None, **extra_env):
    t = now if at is None else at
    env = dict(
        os.environ,
        DISPATCH_HOST=host,
        DISPATCH_QUEUE_NOW=str(t),
        DISPATCH_QUEUE_PUT_PAUSE="0",
        S7_LOGBOOK_CALLS=str(LOGBOOK_CALLS),
        **extra_env,
    )
    # Run in-process with stubbed helm_ask when logbook assertions need it, or subprocess for full CLI fidelity
    if extra_env.get("_INPROC"):
        env.pop("_INPROC", None)
        import contextlib
        import io
        ask_mod = common.load_source("s7_ask_mod", str(ASK_STUB))
        out_io, err_io = io.StringIO(), io.StringIO()
        q._FRESH.clear()
        q._DOWN.clear()
        q._LEDGER.clear()
        old_h = q._HOST
        q._HOST = None
        try:
            with patch.dict(os.environ, env, clear=False), \
                    patch.object(q, "helm_ask", return_value=(ask_mod, None)), \
                    contextlib.redirect_stdout(out_io), contextlib.redirect_stderr(err_io):
                rc = q.main(list(args))
        finally:
            q._HOST = old_h
        return rc, out_io.getvalue(), err_io.getvalue()
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=env, timeout=60)
    return r.returncode, r.stdout, r.stderr


def fleet_do(ops, why, host="laptop", at=None):
    t = now if at is None else at
    env = {"DISPATCH_HOST": host, "DISPATCH_QUEUE_NOW": str(t), "S7_LOGBOOK_CALLS": str(LOGBOOK_CALLS)}
    ask_mod = common.load_source("s7_ask_do", str(ASK_STUB))
    q._FRESH.clear()
    q._DOWN.clear()
    q._LEDGER.clear()
    old_h = q._HOST
    q._HOST = None
    try:
        with patch.dict(os.environ, env, clear=False), \
                patch.object(q, "helm_ask", return_value=(ask_mod, None)):
            return q.Fleet(URL).do(ops, why)
    finally:
        q._HOST = old_h


def branch_of(topic):
    b = "claude/laptop/2026-12-05-" + topic
    subprocess.run(["git", "-C", str(REPO), "branch", "-f", b, SHA1], check=True, capture_output=True)
    subprocess.run(["git", "--git-dir=%s" % ORIGIN, "branch", "-f", b, SHA1], check=True, capture_output=True)
    return b


def put_job(topic, *extra, host="laptop", at=None):
    b = branch_of(topic)
    rc, out, err = cli("enqueue", "--repo", str(REPO), "--branch", b, *extra, *CTX, host=host, at=at, _INPROC="1")
    assert rc == 0, (rc, out, err)
    return json.loads(out.strip().splitlines()[-1])


def entry_of(topic):
    s = q.Fleet(URL)
    q._FRESH.clear()
    return (s.entries() or {}).get("s7-repo--" + topic)


def claim_and_start(topic, host="laptop", sid=None, at=None, via_cli=False):
    t = now if at is None else at
    e = entry_of(topic)
    if not e or e.get("state") != "claimed":
        if via_cli:
            rc, out, err = cli("claim", *CTX, host=host, at=t, _INPROC="1")
            assert rc == 0, (rc, out, err)
        else:
            r = fleet_do([{"op": "claim", "key": "s7-repo--" + topic, "host": host, "at": t,
                           "job": "org.example.claude." + topic, "cond": {"id": e["id"]}}],
                         "claim " + topic, host=host, at=t)[0]
            assert r == "claimed", (topic, host, r, e)
        e = entry_of(topic)
    assert e and e.get("state") == "claimed" and e.get("claimed_by") == host, e
    sid = sid or ("s-%s-%s-%d" % (topic, host, e.get("lease_n") or 1))
    rc, out, err = cli("started", "fleet:s7-repo--" + topic, "--label", e["job"], "--session", sid,
                       "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]), *CTX,
                       host=host, at=t + 2, _INPROC="1")
    assert rc == 0, (rc, out, err)
    return entry_of(topic), sid


def settle_build(topic, host, sid, outcome="failed", cls="host", code="crash", at=None, tip=None):
    t = now if at is None else at
    args = ["ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + topic,
            "--session", sid, "--outcome", outcome]
    if cls:
        args += ["--cls", cls]
    if code:
        args += ["--code", code]
    if tip:
        args += ["--tip", tip, "--tip-on-origin"]
    rc, out, err = cli(*args, *CTX, host=host, at=t, _INPROC="1")
    assert rc == 0, (rc, out, err)
    return entry_of(topic)


# ---- Case A: (host, kind) breaker, strike, canary -> half -> 1 trial -> cleared on ask/cancel/fail/pass ----
reset_store()
for idx, tp in enumerate(("b1", "b2", "b3"), 1):
    put_job(tp, at=now + idx * 10)
    _, sid = claim_and_start(tp, host="laptop", at=now + idx * 10 + 1)
    settle_build(tp, "laptop", sid, outcome="failed", cls="host" if idx < 3 else "unknown", code="start-died", at=now + idx * 10 + 5)

rc_h, out_h, _ = cli("health", "--json", *CTX, at=now + 100)
hdoc = json.loads(out_h)
bk_map = {b["name"]: b for b in hdoc["stores"]["fleet"]["breakers"]}
ok(rc_h == 0 and bk_map.get("laptop|build:claude", {}).get("state") == "open"
   and bk_map["laptop|build:claude"]["trips"] == 1,
   "(host, kind) breaker opens after 3 distinct failed jobs on laptop (%s)" % bk_map.get("laptop|build:claude"))
ok(all(len(q.step_counted(entry_of(tp))) == 0 and "laptop" not in (entry_of(tp).get("refused_by") or {})
       for tp in ("b1", "b2", "b3")),
   "  opening the breaker strikes laptop's failures (0 budget spent) and clears its host skip")
ok(not any("queue-breaker" in r["title"] for r in logbook_rows()),
   "  R18: trip 1 files no queue-breaker logbook issue")

# While build:claude is open on laptop: laptop claims no build, list & claimable report it, finish:claude still claims!
put_job("b4", at=now + 110)
rc_c, out_c, _ = cli("claimable", "--json", *CTX, host="laptop", at=now + 115)
rc_cb, out_cb, _ = cli("claimable", "--json", *CTX, host="buildbox", at=now + 115)
rc_cb_after, out_cb_after, _ = cli("claimable", "--json", *CTX, host="buildbox", at=now + 640)
rc_l, out_l, _ = cli("list", *CTX, host="laptop", at=now + 115)
ok(json.loads(out_c)["count"] == 0 and json.loads(out_cb)["count"] == 3 and json.loads(out_cb_after)["count"] == 4
   and "this host's build:claude breaker is open" in out_l,
   "  open breaker blocks claims on laptop, shows in list/claimable, and leaves buildbox free (3 now, 4 after unknown backoff)")

# A finish job on laptop uses (laptop, finish:claude), which is still closed:
fin_ready = own(T / "s7-fin-ready")
fin_ready.mkdir(exist_ok=True)
fin_lctl = fin_ready / "launchctl"
fin_lctl.write_text('#!/bin/sh\n[ "$1" = print ] || exit 64\nexit 0\n', encoding="utf-8")
fin_lctl.chmod(0o755)
fin_wl = fin_ready / "words.txt"
fin_wl.write_text("zz-synthetic-word\n", encoding="utf-8")
(own(T / "home" / ".claude" / "skills" / "finish")).mkdir(parents=True, exist_ok=True)
(own(T / "home" / ".claude" / "skills" / "finish" / "SKILL.md")).write_text("", encoding="utf-8")
fin_af = own(T / "home" / ".local" / "state" / "autofinish")
fin_af.mkdir(parents=True, exist_ok=True)
(fin_af / "armed").write_text('{"by": "t", "ts": 1}\n', encoding="utf-8")
(fin_af / "landings").write_text('{"by": "t", "ts": 1}\n', encoding="utf-8")
FENV = {"WHARF_RUNS_LAUNCHCTL": str(fin_lctl), "HELLOWORLD_WORDLIST": str(fin_wl), "AUTOFINISH_STATE_DIR": str(fin_af)}
FIN_SPEC = json.dumps({"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True, "hold": False, "merge": False})

branch_of("fin-ok")
rc_fe, _, err_fe = cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-fin-ok",
                       "--kind", "finish", "--tip", SHA1, "--finish", FIN_SPEC, "--claim", *CTX,
                       host="laptop", at=now + 120, _INPROC="1", **FENV)
ok(rc_fe == 0 and (entry_of("fin-ok") or {}).get("claimed_by") == "laptop",
   "  (laptop, finish:claude) remains independent and claimable while (laptop, build:claude) is open (%s)" % err_fe)
# Settle fin-ok landed so it's out of the way
_, fsid = entry_of("fin-ok"), "s-fin-ok"
cli("started", "fleet:s7-repo--fin-ok", "--label", entry_of("fin-ok")["job"], "--session", fsid,
    "--job-id", entry_of("fin-ok")["job_id"], "--lease-n", str(entry_of("fin-ok")["lease_n"]), *CTX,
    host="laptop", at=now + 121, _INPROC="1", **FENV)
cli("landed", "fleet:s7-repo--fin-ok", "--session", fsid, "--tip", SHA1, *CTX, host="laptop", at=now + 122, _INPROC="1", **FENV)

# Cool-down expires (+3601s): state is `canary`; laptop still claims nothing before canary runs
now += 3700
rc_h, out_h, _ = cli("health", "--json", *CTX)
bk_map = {b["name"]: b for b in json.loads(out_h)["stores"]["fleet"]["breakers"]}
cli("claim", *CTX, host="laptop", _INPROC="1")
ok(bk_map["laptop|build:claude"]["state"] == "canary" and entry_of("b4")["state"] == "queued",
   "  past cool-down, breaker enters `canary` and still blocks claims until the probe passes")

# Failed canary -> trip 2, doubled cool-down (7200s), and NOW files 1 `queue-breaker` logbook issue (R18)!
canary_bin = own(T / "s7-canary.sh")
canary_bin.write_text('#!/bin/sh\necho "login probe failed"\nexit 3\n', encoding="utf-8")
canary_bin.chmod(0o755)
rc_sw, _, err_sw = cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
                       "--jobbin", str(B / "dispatch"), host="laptop", DISPATCH_QUEUE_CANARY=str(canary_bin), _INPROC="1")
hdoc2 = json.loads(cli("health", "--json", *CTX)[1])
bk2 = {b["name"]: b for b in hdoc2["stores"]["fleet"]["breakers"]}["laptop|build:claude"]
ok(rc_sw == 0 and bk2["state"] == "open" and bk2["trips"] == 2 and bk2["until"] == now + 7200,
   "  failed canary re-opens breaker on trip 2 with doubled cool-down (7200s) (%s)" % bk2)
bk_cards = [r for r in logbook_rows() if "queue-breaker" in r["title"] and "laptop (build:claude)" in r["title"]]
ok(len(bk_cards) == 1 and common.subject_of(bk_cards[0]["body"]) == {
    "v": 1, "kind": "breaker", "store": "fleet", "breaker": "laptop|build:claude"},
   "  R18+S29: trip 2 files one `queue-breaker` logbook issue with its `breaker` subject (%s)" % [r["title"] for r in logbook_rows()])

# Advance past 7200s cool-down; pass canary via real `bin/canary-probe` + `--jobbin` stand-in (rejecting `--arm`) -> state `half`
now += 7205
canary_dir = own(T / "s7-clock-canary")
canary_dir.mkdir(exist_ok=True)
probe_acct = own(T / "s7-probe-account.sh")
probe_acct.write_text('#!/bin/sh\nprintf \'[{"label":"claude-a","enabled":true,"provider":"claude","here":true,"eligible":true}]\\n\'\n',
                      encoding="utf-8")
probe_acct.chmod(0o755)
probe_clock = own(T / "s7-probe-clock.sh")
probe_clock.write_text('#!/bin/sh\nexit 0\n', encoding="utf-8")
probe_clock.chmod(0o755)
probe_jobbin = own(T / "s7-probe-dispatch.sh")
probe_jobbin.write_text(
    '#!/bin/sh\n'
    'is_probe=0\n'
    'for a in "$@"; do\n'
    '  case "$a" in\n'
    '    --arm|--arm=*) echo "unexpected --arm passed to dispatch" >&2; exit 2 ;;\n'
    '    --probe) is_probe=1 ;;\n'
    '  esac\n'
    'done\n'
    'if [ "$is_probe" = 1 ]; then\n'
    '  python3 -c \'import json,os,time; p=os.path.join(os.environ["CLOCK_CANARY_DIR"],"probe\x40claude-a.beat"); '
    'open(p,"w").write(json.dumps({"at": int(time.time()*1000)+50}))\'\n'
    '  echo "scheduled probe log /tmp/s7-probe.log"\n'
    '  exit 0\n'
    'fi\n'
    'exec "%s" "$@"\n' % (B / "dispatch"),
    encoding="utf-8",
)
probe_jobbin.chmod(0o755)
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(probe_jobbin), host="laptop", _INPROC="1",
    CANARY_PROBE_ACCOUNT=str(probe_acct), CANARY_PROBE_CLOCK=str(probe_clock),
    CLOCK_CANARY_DIR=str(canary_dir), CANARY_PROBE_WAIT="5", CANARY_PROBE_POLL="0.05")
bk_half = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}["laptop|build:claude"]
ok(bk_half["state"] == "half" and bk_half["canary"] is True and bk_half["trial"] is None,
   "  passed canary (`canary-probe` via `--jobbin` without `--arm`) moves breaker to `half`, awaiting one trial claim (%s)" % bk_half)

# With 4 queued builds (b1..b4) and --cap 3, laptop may claim AT MOST ONE trial!
cli("claim", *CTX, host="laptop", _INPROC="1")
claimed_now = [tp for tp in ("b1", "b2", "b3", "b4") if entry_of(tp)["state"] == "claimed" and entry_of(tp).get("claimed_by") == "laptop"]
bk_tr1 = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}["laptop|build:claude"]
ok(len(claimed_now) == 1 and bk_tr1["trial"] == ["s7-repo--" + claimed_now[0], entry_of(claimed_now[0])["lease_n"]],
   "  half-open breaker admits exactly 1 trial claim even with 3 free slots (%s, trial=%s)" % (claimed_now, bk_tr1["trial"]))

# Trial end 1: `asked` (relayed) clears the trial marker (I5) and leaves breaker `half` for the next trial!
tr1_tp = claimed_now[0]
_, sid_tr1 = claim_and_start(tr1_tp, host="laptop", at=now + 1)
rc_ask, _, err_ask = cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + tr1_tp,
                         "--session", sid_tr1, "--closing", "relayed", *CTX, host="laptop", at=now + 5, _INPROC="1")
now += 10
bk_after_ask = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}["laptop|build:claude"]
ok(rc_ask == 0 and bk_after_ask["state"] == "half" and bk_after_ask["trial"] is None,
   "  I5: an `asked` (relayed) end clears the trial marker (%s)" % bk_after_ask)

# Trial end 2: `cancel` of a live trial clears the trial marker (I5) and leaves breaker `half`!
cli("claim", *CTX, host="laptop", _INPROC="1")
tr2_tp = next(tp for tp in ("b1", "b2", "b3", "b4") if entry_of(tp)["state"] == "claimed")
rc_cn, _, err_cn = cli("cancel", "fleet:s7-repo--" + tr2_tp, *CTX, host="laptop", at=now + 2,
                       REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="", _INPROC="1")
now += 5
bk_after_cn = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}["laptop|build:claude"]
ok(rc_cn == 0 and bk_after_cn["state"] == "half" and bk_after_cn["trial"] is None,
   "  I5: cancelling a live trial clears the trial marker (%s)" % bk_after_cn)

# Trial end 2b: `refuse` and `requeue` on a live trial also clear the trial marker (I5), even when folded without entries!
cli("claim", *CTX, host="laptop", _INPROC="1")
tr_ref_tp = next(tp for tp in ("b1", "b2", "b3", "b4") if entry_of(tp)["state"] == "claimed")
fleet_do([{"op": "refuse", "key": "s7-repo--" + tr_ref_tp, "host": "laptop", "at": now + 1, "why": "fire-time hold",
           "cond": {"claimed_by": "laptop", "claimed_at": entry_of(tr_ref_tp)["claimed_at"]}}],
         "refuse trial", host="laptop", at=now + 1)
now += 3700   # past 1h refuse skip
cli("claim", *CTX, host="laptop", _INPROC="1")
tr_rq_tp = next(tp for tp in ("b1", "b2", "b3", "b4") if entry_of(tp)["state"] == "claimed")
_, sid_rq = claim_and_start(tr_rq_tp, host="laptop", at=now + 1)
fleet_do([{"op": "requeue", "key": "s7-repo--" + tr_rq_tp, "host": "laptop", "at": now + 3, "by": "laptop",
           "cond": {"id": entry_of(tr_rq_tp)["id"], "state": "running"}}],
         "requeue trial", host="laptop", at=now + 3)
now += 5
s_fleet = q.Fleet(URL)
folded_no_entries = qb.fold_moves(q.ref_moves(s_fleet, s_fleet.fetch()), entries=None, now=now)
bk_after_rq = folded_no_entries["health"]["laptop|build:claude"]
ok(bk_after_rq["canary"] is True and bk_after_rq["trial"] is None,
   "  I5: `refuse` and `requeue` clear live trial markers in-round and under `fold_moves(..., entries=None)` (%s)" % bk_after_rq)

# Trial end 3: job at 4/5 budget fails as laptop's trial -> failure is STRUCK before budget check (stays queued!)
# Give b3 four counted failures on buildbox/studio (alternating so neither trips). A host end counts once per host
# (park-prevention S4, HOST_ONCE), so the second one on each is `unknown`, which counts per end
tr3_tp = next(tp for tp in ("b1", "b2", "b3", "b4") if entry_of(tp)["state"] == "queued")
for step_i, peer_h in enumerate(("buildbox", "studio", "buildbox", "studio"), 1):
    now += 8000   # past an `unknown` end's backoff
    # Pass a healthy build on peer_h in between so peer_h's ring resets and never trips
    hp = "healthy-%s-%d" % (peer_h, step_i)
    put_job(hp, "--pin", peer_h, "--why", "keep ring green", host=peer_h)
    _, hsid = claim_and_start(hp, host=peer_h)
    settle_build(hp, peer_h, hsid, outcome="built", cls=None, code="", tip=SHA1, at=now + 5)
    now += 10
    # Now fail tr3_tp once on peer_h with distinct codes so poison doesn't fire
    fleet_do([{"op": "claim", "key": "s7-repo--" + tr3_tp, "host": peer_h, "at": now, "job": "org.example.claude.peer",
               "cond": {"id": entry_of(tr3_tp)["id"]}}], "peer claim", host=peer_h, at=now)
    _, psid = claim_and_start(tr3_tp, host=peer_h)
    settle_build(tr3_tp, peer_h, psid, outcome="failed", cls="host" if step_i < 3 else "unknown",
                 code="flake-%d" % step_i, at=now + 5)

now += 8000
assert len(q.step_counted(entry_of(tr3_tp))) == 4 and entry_of(tr3_tp)["state"] == "queued"
# Now laptop (whose breaker is still `half`!) claims tr3_tp as its trial and FAILS it:
r_tr = fleet_do([{"op": "claim", "key": "s7-repo--" + tr3_tp, "host": "laptop", "at": now,
                  "job": "org.example.claude.tr3", "cond": {"id": entry_of(tr3_tp)["id"]}}], "trial claim", host="laptop", at=now)[0]
assert r_tr == "claimed", r_tr
_, sid_tr3 = claim_and_start(tr3_tp, host="laptop")
after_fail_tr = settle_build(tr3_tp, "laptop", sid_tr3, outcome="failed", cls="host", code="still-broken", at=now + 5)
bk_tr3 = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX, at=now + 6)[1])["stores"]["fleet"]["breakers"]}["laptop|build:claude"]
ok(after_fail_tr["state"] == "queued" and len(q.step_counted(after_fail_tr)) == 4
   and after_fail_tr["history"][-1].get("struck") is True and bk_tr3["state"] == "open" and bk_tr3["trips"] == 3,
   "  failed trial strikes its own attempt before budget check (4/5 stays queued!) and re-opens breaker on trip 3")

# Trial end 4: advance past cool-down, pass canary, pass trial (`built`) -> breaker closes and trips reset to 0!
now = bk_tr3["until"] + 10
canary_ok = own(T / "s7-canary-ok.sh")
canary_ok.write_text('#!/bin/sh\necho "ok"\nexit 0\n', encoding="utf-8")
canary_ok.chmod(0o755)
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", DISPATCH_QUEUE_CANARY=str(canary_ok), _INPROC="1")
fleet_do([{"op": "claim", "key": "s7-repo--" + tr3_tp, "host": "laptop", "at": now + 1,
           "job": "org.example.claude.tr4", "cond": {"id": entry_of(tr3_tp)["id"]}}], "trial 4", host="laptop", at=now + 1)
_, sid_tr4 = claim_and_start(tr3_tp, host="laptop", at=now + 1)
settle_build(tr3_tp, "laptop", sid_tr4, outcome="built", cls=None, code="", tip=SHA1, at=now + 5)
bk_closed = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX, at=now + 6)[1])["stores"]["fleet"]["breakers"]}["laptop|build:claude"]
ok(bk_closed["state"] == "closed" and bk_closed["trips"] == 0 and bk_closed["trial"] is None,
   "  passed trial closes (laptop, build:claude) and resets trips to 0 (%s)" % bk_closed)


# ---- Case B: (host, arm) single-host arm breaker AND (*, arm) fleet-wide arm breaker ----
reset_store()
for idx, tp in enumerate(("a1", "a2", "a3"), 1):
    put_job(tp, at=now + idx * 10)
    _, sid = claim_and_start(tp, host="laptop", at=now + idx * 10 + 1)
    settle_build(tp, "laptop", sid, outcome="failed", cls="arm", code="login-expired", at=now + idx * 10 + 5)

now += 100
bks_arm = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}
ok(bks_arm["laptop|arm:claude"]["state"] == "open"
   and bks_arm.get("*|arm:claude", {}).get("state", "closed") == "closed"
   and all(len(q.step_counted(entry_of(tp))) == 0 for tp in ("a1", "a2", "a3")),
   "  3 single-host arm faults open laptop|arm:claude, leave *|arm:claude closed, and spend 0 budget")

# Now 4 arm failures across buildbox and studio inside arm-window (1800s) -> opens *|arm:claude!
reset_store()
for idx, (tp, hname) in enumerate((("fa1", "buildbox"), ("fa2", "studio"), ("fa3", "buildbox"), ("fa4", "studio")), 1):
    put_job(tp, at=now + idx * 10)
    _, sid = claim_and_start(tp, host=hname, at=now + idx * 10 + 1)
    settle_build(tp, hname, sid, outcome="failed", cls="arm", code="api-529", at=now + idx * 10 + 5)

now += 700   # past 600s step-backoff while *|arm:claude is still inside 1800s arm-cool
bks_farm = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}
rc_l_fa, out_l_fa, _ = cli("list", *CTX, host="buildbox")
ok(bks_farm["*|arm:claude"]["state"] == "open" and "the claude arm's breaker is open" in out_l_fa,
   "  4 arm faults across 2 hosts in 30m open *|arm:claude and hold every host")

# Past arm-cool (1800s), passed canary on buildbox closes *|arm:claude directly with no trial!
now = bks_farm["*|arm:claude"]["until"] + 5
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="buildbox", DISPATCH_QUEUE_CANARY=str(canary_ok), _INPROC="1")
bks_farm_closed = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}
ok(bks_farm_closed["*|arm:claude"]["state"] == "closed" and bks_farm_closed["*|arm:claude"]["trips"] == 0,
   "  passed canary closes *|arm:claude immediately without a trial (%s)" % bks_farm_closed["*|arm:claude"])
can = [x for x in raw_moves() if x["move"] == "canary"]
ok(can and all(x.get("actor") == "sweep" and x.get("op_id") for x in can) and len({x["op_id"] for x in can}) == len(can),
   "  each canary's line is the sweep's, an operation of its own (S31: %s)" % can)


# ---- Case C: Poison rule, Fleet-code guard, Sole-host park, and Evidence Unpark ----
reset_store()
put_job("poison1", at=now)
# Fail poison1 3 times with code "bad-migration" across laptop (twice) and buildbox (once)
for idx, hname in enumerate(("laptop", "buildbox", "laptop"), 1):
    now += 4000
    fleet_do([{"op": "claim", "key": "s7-repo--poison1", "host": hname, "at": now, "job": "org.example.claude.p%d" % idx,
               "cond": {"id": entry_of("poison1")["id"]}}], "claim poison1", host=hname, at=now)
    _, psid = claim_and_start("poison1", host=hname)
    settle_build("poison1", hname, psid, outcome="failed", cls="unknown", code="bad-migration", at=now + 5)

assert entry_of("poison1")["state"] == "queued", "not parked before hosts prove well since"
fleet_do([{"op": "set", "key": "s7-repo--poison1", "fields": {"priority": "high"}, "mover": True, "actor": "person"}], "raise poison1", at=now)
assert entry_of("poison1")["actor"] == "person"
# Now laptop and buildbox each finish a healthy job -> poison1 parks automatically as `job`!
for hname in ("laptop", "buildbox"):
    now += 20
    gname = "well-" + hname
    put_job(gname, "--pin", hname, "--why", "prove host well", host=hname)
    _, gsid = claim_and_start(gname, host=hname)
    settle_build(gname, hname, gsid, outcome="built", cls=None, code="", tip=SHA1, at=now + 5)

p1 = entry_of("poison1")
bks_after_p = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX, at=now + 10)[1])["stores"]["fleet"]["breakers"]}
ok(p1["state"] == q.PARKED and p1["park"]["cls"] == "job" and p1["park"].get("by_evidence") is True
   and all(not any(r["key"] == "s7-repo--poison1" and r["verdict"] == "bad" for r in bks_after_p[bn]["ring"])
           for bn in ("laptop|build:claude", "buildbox|build:claude")),
   "  poison job parks cls=job once 2 hosts prove well since, scrubbing its bad rows from their rings (%s)" % p1.get("park"))
pp = [x for x in raw_moves() if x.get("word") == "poison-park"]
ok(p1.get("actor") == pp[0]["actor"] == "session", "  the job it parks says so too, though a person's raise moved it last (queue-root-cause S14: %s)" % p1.get("actor"))
ok(pp[0].get("park_code") == p1["park"]["code"] == "bad-migration", "  the park's line says its code, as any park's does (S27: %s)" % pp[0].get("park_code"))
ok(len(pp) == 1 and caused(pp[0], "well-buildbox"), "  the park's line is the operation of the settle that caused it (S31: %s)" % pp)

# Fleet-code guard: 3 other jobs fail with "bad-release" inside 1h -> 4th job is NOT parked as poison, files queue-fleet-fault!
reset_store()
for idx, (tp, hname) in enumerate((("rel1", "laptop"), ("rel2", "buildbox"), ("rel3", "studio")), 1):
    now += 10
    put_job(tp)
    fleet_do([{"op": "claim", "key": "s7-repo--" + tp, "host": hname, "at": now, "job": "org.example.claude.r%d" % idx,
               "cond": {"id": entry_of(tp)["id"]}}], "claim rel", host=hname, at=now)
    _, rsid = claim_and_start(tp, host=hname)
    settle_build(tp, hname, rsid, outcome="failed", cls="host", code="bad-release", at=now + 3)

# Candidate rel4 fails 3 times with "bad-release" inside the same 1h window (use host-skip=60 via config so all stay <3600s!)
cfg_write("wharf-runs/host-skip", "60\n")
cfg_write("wharf-runs/step-backoff", "60\n")
put_job("rel4", at=now + 10)
for idx, hname in enumerate(("laptop", "buildbox", "laptop"), 1):
    now += 120
    fleet_do([{"op": "claim", "key": "s7-repo--rel4", "host": hname, "at": now, "job": "org.example.claude.r4_%d" % idx,
               "cond": {"id": entry_of("rel4")["id"]}}], "claim rel4", host=hname, at=now)
    _, rsid = claim_and_start("rel4", host=hname)
    settle_build("rel4", hname, rsid, outcome="failed", cls="host", code="bad-release", at=now + 3)
for hname in ("laptop", "buildbox"):
    now += 20
    gname = "relwell-" + hname
    put_job(gname, "--pin", hname, "--why", "prove well", host=hname)
    _, gsid = claim_and_start(gname, host=hname)
    settle_build(gname, hname, gsid, outcome="built", cls=None, code="", tip=SHA1, at=now + 5)

rel4_e = entry_of("rel4")
hdoc_ff = json.loads(cli("health", "--json", *CTX, at=now + 10)[1])
ok(rel4_e["state"] == "queued" and len(hdoc_ff["stores"]["fleet"]["fleet_faults"]) == 1
   and any("queue-fleet-fault" in r["title"] for r in logbook_rows()),
   "  fleet-code rule suppresses poison park during a fleet-wide fault and files 1 `queue-fleet-fault` card")
ff = [x for x in raw_moves() if x["move"] == "fleet-fault"]
settled = {x["op_id"] for x in raw_moves() if x.get("word") == "settle"}
ok(ff and all(x.get("actor") == "session" and x.get("op_id") in settled for x in ff),
   "  a fleet fault's line is the operation of the settle that found it (S31: %s)" % ff)
cfg_drop("wharf-runs/host-skip", "wharf-runs/step-backoff")

# Sole-host park & Evidence Unpark when that host's breaker opens:
reset_store()
cfg_write("wharf-runs/step-backoff", "10\n")
put_job("sole1", "--pin", "studio", "--why", "needs local hardware", host="studio")
for idx in range(3):
    now += 60
    _, ssid = claim_and_start("sole1", host="studio")
    settle_build("sole1", "studio", ssid, outcome="failed", cls="host", code="usb-offline", at=now + 5)
ok(entry_of("sole1")["state"] == q.PARKED and entry_of("sole1")["park"]["cls"] == "host"
   and entry_of("sole1")["park"].get("by_evidence") is True,
   "  sole-host job parks cls=host after `only-host-fails` (3) failures (%s)" % entry_of("sole1").get("park"))

# Now studio fails 2 more distinct jobs -> studio|build:claude trips, strikes studio's attempts on sole1, and UNPARKS sole1!
for tp in ("stu2", "stu3"):
    now += 20
    put_job(tp, "--pin", "studio", "--why", "on studio", host="studio")
    _, ssid = claim_and_start(tp, host="studio")
    settle_build(tp, "studio", ssid, outcome="failed", cls="host", code="usb-offline", at=now + 5)
sole_after = entry_of("sole1")
ok(sole_after["state"] == "queued" and sole_after.get("park") is None and len(q.step_counted(sole_after)) == 0,
   "  breaker opening on studio strikes its attempts on sole1 and unparks sole1 back to queued")
ok(sole_after.get("queued_since") == now + 5, "  and stamps when, though the settle's key is another's (%s)" % sole_after.get("queued_since"))
eu = [x for x in raw_moves() if x.get("word") == "evidence-unpark"]
ok(len(eu) == 1 and caused(eu[0], "stu3"), "  the unpark's line is the operation of the settle that opened the breaker (S31: %s)" % eu)
rc_au_c, out_au_c, err_au_c = cli("audit", "--no-eat", "--json", *CTX)
au_c = json.loads(out_au_c)
ok(rc_au_c == 0 and au_c.get("findings") == [] and all(c.get("malformed", 0) == 0 for c in au_c.get("stores", {}).values()),
   "  `audit --no-eat` passes clean over poison-park and evidence-unpark moves (%s)" % err_au_c)
cfg_drop("wharf-runs/step-backoff")


# ---- Case D: S8 Carry (provisional `ended` + `finish-result` counted once; non-GitHub `landed` counted good) ----
reset_store()
for idx, tp in enumerate(("fcarry1", "fcarry2"), 1):
    now += 30
    branch_of(tp)
    cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + tp,
        "--kind", "finish", "--tip", SHA1, "--finish", FIN_SPEC, "--claim", *CTX,
        host="laptop", _INPROC="1", **FENV)
    fe = entry_of(tp)
    fsid = "s-%s" % tp
    cli("started", "fleet:s7-repo--" + tp, "--label", fe["job"], "--session", fsid,
        "--job-id", fe["job_id"], "--lease-n", str(fe["lease_n"]), *CTX,
        host="laptop", at=now + 1, _INPROC="1", **FENV)
    # 1) Supervisor logs provisional `ended` first
    cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + tp, "--session", fsid,
        *CTX, host="laptop", at=now + 5, _INPROC="1", **FENV)
    # 2) Waiter logs `finished` (`finish-result`) with `never-started` (host failure) for the SAME lease
    cli("finished", "fleet:s7-repo--" + tp, "--session", fsid, "--outcome", "never-started",
        "--job-id", fe["job_id"], "--lease-n", str(fe["lease_n"]), *CTX, host="laptop", at=now + 8, _INPROC="1", **FENV)

bks_s8 = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX, at=now + 20)[1])["stores"]["fleet"]["breakers"]}
fin_bk = bks_s8["laptop|finish:claude"]
ok(fin_bk["state"] == "closed" and len(fin_bk["ring"]) == 2
   and len(entry_of("fcarry1")["history"]) == 1 and len(entry_of("fcarry2")["history"]) == 1,
   "  S8 carry: provisional `ended` + `finish-result` for one lease folds to 1 attempt and 1 breaker ring row (%s)" % fin_bk)

# S7's round-2 finding and its build review: claim_final's final refusal of a claimed finish (the same tip ended, origin
# moved past it) reaches end_claim with no class of its own, which keeps the tombstone classed `unknown` (the live log's
# four such settles, all `was: claimed`, none followed by a finish-result). It is the job's state: neither the live round
# nor the fold blames a host for it, or this third bad on laptop's finish:claude ring (after fcarry1 and fcarry2's
# never-started) trips the breaker and strikes their attempts
now += 30
branch_of("fprov")
cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-fprov",
    "--kind", "finish", "--tip", SHA1, "--finish", FIN_SPEC, "--claim", *CTX,
    host="laptop", _INPROC="1", **FENV)
fpe = entry_of("fprov")
rc_fp, _, err_fp = cli("failed", "fleet:s7-repo--fprov", "--label", fpe["job"],
                       "--why", "FAILED: its run on this tip ended, launched: no retry on the same tip", *CTX,
                       host="laptop", at=now + 5, _INPROC="1", **FENV)
fprov_e = entry_of("fprov")
fprov_h = json.loads(cli("health", "--json", *CTX, at=now + 20)[1])["stores"]["fleet"]
fprov_bk = {b["name"]: b for b in fprov_h["breakers"]}["laptop|finish:claude"]
fprov_ff = [f for f in fprov_h.get("fleet_faults") or [] if f.get("kind") == "finish:claude"]
struck_fp = [t for t in ("fcarry1", "fcarry2", "fprov") if any(a.get("struck") for a in entry_of(t).get("history") or [])]
fp_last = (fprov_e.get("history") or [{}])[-1]
ok(rc_fp == 0 and fprov_e.get("state") == "ended" and fp_last.get("cls") == "unknown" and not struck_fp and not fprov_ff
   and fprov_bk["state"] == "closed" and fprov_bk["trips"] == 0 and len(fprov_bk["ring"]) == 2,
   "  S7 build review: a claimed finish's pre-start refusal, tombstoned `unknown`, blames no host live or in the fold "
   "(rc %s %s, state %s, last %s, struck %s, breaker %s %s ring %d, fleet faults %d)" % (
       rc_fp, err_fp.strip()[-160:], fprov_e.get("state"), (fp_last.get("outcome"), fp_last.get("cls")), struck_fp,
       fprov_bk.get("state"), fprov_bk.get("trips"), len(fprov_bk.get("ring") or []), len(fprov_ff)))

# Non-GitHub `finish-result` with verified `main_proof` (`forge="git"`) folds to `landed` (cls=None) and counts `"good"`:
now += 30
branch_of("fng")
cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-fng",
    "--kind", "finish", "--tip", SHA1, "--finish", FIN_SPEC, "--claim", *CTX,
    host="laptop", _INPROC="1", **FENV)
fng_e = entry_of("fng")
cli("started", "fleet:s7-repo--fng", "--label", fng_e["job"], "--session", "s-fng",
    "--job-id", fng_e["job_id"], "--lease-n", str(fng_e["lease_n"]), *CTX,
    host="laptop", at=now + 1, _INPROC="1", **FENV)
fleet_do([{"op": "finish-result", "key": "s7-repo--fng", "job_id": fng_e["job_id"], "n": fng_e["lease_n"],
           "session": "s-fng", "outcome": "landed", "at": now + 5,
           "main_proof": {"forge": "git", "head": SHA1, "sha": SHA1, "tip": SHA1, "session": "s-fng", "by": "laptop"},
           "cond": {"id": fng_e["id"]}}], "non-github landed", host="laptop", at=now + 5)
fin_bk2 = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX, at=now + 10)[1])["stores"]["fleet"]["breakers"]}["laptop|finish:claude"]
ok(entry_of("fng")["state"] == q.DONE and fin_bk2["ring"][-1]["verdict"] == "good",
   "  S8 carry: non-GitHub `landed` finish-result carries cls=None and records `good` in finish:claude's ring")

# S8 carry + R14: half-open `finish:claude` trial where supervisor `ended` lands BEFORE `finish-result`!
reset_store()
for idx, tp in enumerate(("ft1", "ft2", "ft3"), 1):
    now += 20
    branch_of(tp)
    cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + tp,
        "--kind", "finish", "--tip", SHA1, "--finish", FIN_SPEC, "--claim", *CTX,
        host="laptop", _INPROC="1", **FENV)
    fe = entry_of(tp)
    fsid = "s-%s" % tp
    cli("started", "fleet:s7-repo--" + tp, "--label", fe["job"], "--session", fsid,
        "--job-id", fe["job_id"], "--lease-n", str(fe["lease_n"]), *CTX,
        host="laptop", at=now + 1, _INPROC="1", **FENV)
    cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + tp, "--session", fsid,
        *CTX, host="laptop", at=now + 4, _INPROC="1", **FENV)
    cli("finished", "fleet:s7-repo--" + tp, "--session", fsid, "--outcome", "never-started",
        "--job-id", fe["job_id"], "--lease-n", str(fe["lease_n"]), *CTX, host="laptop", at=now + 6, _INPROC="1", **FENV)

# Put a 4th finish `ftrial` and spend 4/5 of its step budget across buildbox and studio (keeping their rings clean)
now += 30
branch_of("ftrial")
rc_ft0, _, err_ft0 = cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-ftrial",
                         "--kind", "finish", "--tip", SHA1, "--finish", FIN_SPEC, *CTX, host="laptop", _INPROC="1", **FENV)
assert rc_ft0 == 0, err_ft0
for step_i, peer_h in enumerate(("buildbox", "studio", "buildbox", "studio"), 1):
    now += 4000
    gfin = "fwell-%s-%d" % (peer_h, step_i)
    branch_of(gfin)
    rc_gf, _, err_gf = cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + gfin,
                           "--kind", "finish", "--tip", SHA1, "--finish", FIN_SPEC,
                           *CTX, host="laptop", _INPROC="1", **FENV)
    assert rc_gf == 0, err_gf
    fleet_do([{"op": "claim", "key": "s7-repo--" + gfin, "host": peer_h, "at": now, "job": "org.example.claude.gf",
               "cond": {"id": entry_of(gfin)["id"]}}], "claim gfin", host=peer_h, at=now)
    gfe = entry_of(gfin)
    cli("started", "fleet:s7-repo--" + gfin, "--label", gfe["job"], "--session", "s-" + gfin,
        "--job-id", gfe["job_id"], "--lease-n", str(gfe["lease_n"]), *CTX,
        host=peer_h, at=now + 1, _INPROC="1", **FENV)
    fleet_do([{"op": "finish-result", "key": "s7-repo--" + gfin, "job_id": gfe["job_id"], "n": gfe["lease_n"],
               "session": "s-" + gfin, "outcome": "landed", "at": now + 3,
               "main_proof": {"forge": "git", "head": SHA1, "sha": SHA1, "tip": SHA1, "session": "s-" + gfin, "by": peer_h},
               "cond": {"id": gfe["id"]}}], "green finish", host=peer_h, at=now + 3)
    now += 10
    fleet_do([{"op": "claim", "key": "s7-repo--ftrial", "host": peer_h, "at": now, "job": "org.example.claude.ft",
               "cond": {"id": entry_of("ftrial")["id"]}}], "claim ftrial peer", host=peer_h, at=now)
    ft_claimed = entry_of("ftrial")
    cli("started", "fleet:s7-repo--ftrial", "--label", "org.example.claude.ft", "--session", "s-ft-%d" % step_i,
        "--job-id", ft_claimed["job_id"], "--lease-n", str(ft_claimed["lease_n"]), *CTX,
        host=peer_h, at=now + 1, _INPROC="1", **FENV)
    ft_cur = entry_of("ftrial")
    # the second end on each peer is `unknown`: a host end counts once per host (park-prevention S4, HOST_ONCE)
    fleet_do([q.settle_op("s7-repo--ftrial", ft_cur, {"id": ft_cur["id"]}, "failed", "host" if step_i < 3 else "unknown",
                          "fin-flake-%d" % step_i, "transient host glitch", now + 4)],
             "peer finish fail", host=peer_h, at=now + 4)

assert len(q.step_counted(entry_of("ftrial"))) == 4 and entry_of("ftrial")["state"] == "queued"
now += 8000   # past the last `unknown` end's backoff
# Pass canary on laptop so (laptop, finish:claude) enters `half`; claim `ftrial` as the trial
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", DISPATCH_QUEUE_CANARY=str(canary_ok), _INPROC="1", **FENV)
now += 5
fleet_do([{"op": "claim", "key": "s7-repo--ftrial", "host": "laptop", "at": now, "job": "org.example.claude.ft_tr",
           "cond": {"id": entry_of("ftrial")["id"]}}], "claim finish trial", host="laptop", at=now)
fte = entry_of("ftrial")
cli("started", "fleet:s7-repo--ftrial", "--label", fte["job"], "--session", "s-ft-trial1",
    "--job-id", fte["job_id"], "--lease-n", str(fte["lease_n"]), *CTX,
    host="laptop", at=now + 1, _INPROC="1", **FENV)
# Round A: supervisor provisional `ended` (`cls=None`), Round B: waiter `finish-result` `never-started`!
cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-ftrial", "--session", "s-ft-trial1",
    *CTX, host="laptop", at=now + 3, _INPROC="1", **FENV)
cli("finished", "fleet:s7-repo--ftrial", "--session", "s-ft-trial1", "--outcome", "never-started",
    "--job-id", fte["job_id"], "--lease-n", str(fte["lease_n"]), *CTX, host="laptop", at=now + 6, _INPROC="1", **FENV)
fte_after = entry_of("ftrial")
fbk_tr = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX, at=now + 8)[1])["stores"]["fleet"]["breakers"]}["laptop|finish:claude"]
ok(fte_after["state"] == "queued" and len(q.step_counted(fte_after)) == 4 and fte_after["history"][-1].get("struck") is True
   and fbk_tr["state"] == "open" and fbk_tr["trips"] == 2
   and any("queue-breaker" in r["title"] and "laptop (finish:claude)" in r["title"] for r in logbook_rows()),
   "  S8+R14: provisional finish `ended` before failed `finish-result` preserves trial, strikes 4/5 attempt, re-opens on trip 2 and files card")

# Advance past trip-2 cool-down, pass canary, and run a PASSED half-open finish trial (`ended` -> `finish-result` `launched`)!
now = fbk_tr["until"] + 10
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", DISPATCH_QUEUE_CANARY=str(canary_ok), _INPROC="1", **FENV)
fleet_do([{"op": "claim", "key": "s7-repo--ftrial", "host": "laptop", "at": now + 1, "job": "org.example.claude.ft_tr2",
           "cond": {"id": entry_of("ftrial")["id"]}}], "claim finish trial 2", host="laptop", at=now + 1)
fte2 = entry_of("ftrial")
cli("started", "fleet:s7-repo--ftrial", "--label", fte2["job"], "--session", "s-ft-trial2",
    "--job-id", fte2["job_id"], "--lease-n", str(fte2["lease_n"]), *CTX,
    host="laptop", at=now + 2, _INPROC="1", **FENV)
cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-ftrial", "--session", "s-ft-trial2",
    *CTX, host="laptop", at=now + 4, _INPROC="1", **FENV)
cli("finished", "fleet:s7-repo--ftrial", "--session", "s-ft-trial2", "--outcome", "launched", "--pr", "42", "--head", SHA1,
    "--job-id", fte2["job_id"], "--lease-n", str(fte2["lease_n"]), *CTX, host="laptop", at=now + 6, _INPROC="1", **FENV)
fbk_closed = {b["name"]: b for b in json.loads(cli("health", "--json", *CTX, at=now + 8)[1])["stores"]["fleet"]["breakers"]}["laptop|finish:claude"]
ok(entry_of("ftrial")["state"] == q.LANDING and fbk_closed["state"] == "closed"
   and fbk_closed["trips"] == 0 and fbk_closed["trial"] is None,
   "  S8+R14: provisional finish `ended` before `launched` `finish-result` closes (laptop, finish:claude)")


# ---- Case E: 6-hour unclaimed park (`wharf-runs/queue-unclaimed`) & `park_spent` 1-ls-remote-per-pass ----
reset_store()
put_job("unc1")
# Edit features so no host meets a newly injected need on unc1 (simulating a feature/berth removed after enqueue)
fleet_do([{"op": "set", "key": "s7-repo--unc1", "cond": {"id": entry_of("unc1")["id"]},
           "fields": {"needs": ["keep", "gpu-rack"]}}], "require missing feature", host="laptop", at=now + 1)
now += 3700
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", _INPROC="1")
u1 = entry_of("unc1")
h_unc = json.loads(cli("health", "--json", *CTX)[1])
ok(u1["state"] == "queued" and u1.get("nohost_since") == now
   and h_unc["stores"]["fleet"]["jobs"]["unclaimed_waiting"] == 1,
   "  sweep stamps `nohost_since` when no host may claim a queued job and reports `unclaimed_waiting` in health")

# Grant gpu-rack briefly: next sweep clears `nohost_since`!
cfg_write("wharf-runs/features", "laptop:claude,codex,gpu-rack\nbuildbox:claude,codex\nstudio:claude,codex\n")
now += 600
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", _INPROC="1")
ok(entry_of("unc1").get("nohost_since") is None, "  `nohost_since` clears as soon as a host can claim the job again")

# Remove gpu-rack again, stamp `nohost_since`, then advance past `queue-unclaimed` (21600s) -> parks `code="unclaimed"`!
cfg_write("wharf-runs/features", "laptop:claude,codex\nbuildbox:claude,codex\nstudio:claude,codex\n")
now += 600
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", _INPROC="1")
stamped = entry_of("unc1")["nohost_since"]
now = stamped + 21605
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", _INPROC="1")
uparked = entry_of("unc1")
ok(uparked["state"] == q.PARKED and uparked["park"]["cls"] == "host" and uparked["park"]["code"] == "unclaimed"
   and any(e.get("card") == "queue-parked" and "s7-repo--unc1" in str(e.get("key")) for e in events("card")),
   "  after `wharf-runs/queue-unclaimed` (6h), sweep parks the unclaimable job (`code=unclaimed`) and files `queue-parked`")

# park-prevention S4: a landing whose every host holds its tip off (a `tip-held` hand-back each) parks with that cause's
# wake, the tip moving, where a park with none would refuse the next tip's landing; hosts skipped for another cause, a
# later one over an old hand-back of the tip among them (round 10), leave the plain `unclaimed` park
for tp, code_h, held_at, want in (("unctip", "tip-held", 0, ("handback", "tip-held", "tip-moved", SHA1)),
                                  ("uncold", "tip-held", -9000, ("host", "unclaimed", None, SHA1)),
                                  ("uncskip", "stuck-key", 0, ("host", "unclaimed", None, SHA1))):
    branch_of(tp)
    rc_u, _, err_u = cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + tp, "--kind", "finish",
                         "--tip", SHA1, "--finish", FIN_SPEC, *CTX, host="laptop", _INPROC="1", **FENV)
    assert rc_u == 0, err_u
    held_f = {"handbacks": {code_h: {x: {"tip": SHA1, "n": 5, "at": now + held_at, "sess": ""} for x in ("laptop", "buildbox", "studio")}},
              "refused_by": {x: now for x in ("laptop", "buildbox", "studio")},
              "refused_until": {x: now + 604800 for x in ("laptop", "buildbox", "studio")}}
    fleet_do([{"op": "set", "key": "s7-repo--" + tp, "cond": {"id": entry_of(tp)["id"]}, "fields": held_f}],
             "every host holds it off", host="laptop", at=now + 1)
    for wait_s in (10, 21605):
        now += wait_s
        with patch.object(q, "origin_tip", side_effect=lambda rp, br: SHA1):
            cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
                "--jobbin", str(B / "dispatch"), host="laptop", _INPROC="1", **FENV)
    upk = entry_of(tp).get("park") or {}
    ok(entry_of(tp)["state"] == q.PARKED and (upk.get("cls"), upk.get("code"), upk.get("wake"), upk.get("tip")) == want,
       "  a landing every host skips for `%s`%s parks past the bound as %s (%s)"
       % (code_h, " once, for another cause since," if held_at else "", want[:3], upk))
    ok(str(upk.get("reason")).startswith("handed back: ") == (want[0] == "handback")
       and "waits for a run to end" not in str(upk.get("reason")) and "refused for good" not in str(upk.get("reason")),
       "    its reason opens as a hand-back's only when it is one, so dispatch tells a put its wake; never the cap's "
       "waiting words nor `refused for good` (the fresh loop's round 1: %s)" % upk.get("reason"))
# a host that holds the tip off and may no longer take the job at all is out for that, never for the tip (round 10)
branch_of("uncgone")
assert cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-uncgone", "--kind", "finish", "--tip", SHA1,
           "--finish", FIN_SPEC, *CTX, host="laptop", _INPROC="1", **FENV)[0] == 0
gone_e = entry_of("uncgone")
gone_e.update(handbacks={"tip-held": {"laptop": {"tip": SHA1, "n": 5, "at": now, "sess": ""}}}, refused_by={"laptop": now},
              refused_until={"laptop": now + 604800}, nohost_since=now - 30000)
with patch.object(q, "fleet_hosts", lambda *a, **k: ["laptop"]):
    gone_ops = [q.unclaimed_sweep_op(q.Fleet(URL), "s7-repo--uncgone", gone_e, "laptop", now + 1, None, False, {}, ret)
                for ret in (set(), {"laptop"})]
ok([(o or {}).get("fields", {}).get("park", {}).get("code") for o in gone_ops] == ["tip-held", "unclaimed"],
   "  its one host holding the tip off: `tip-held`; that host retired: `unclaimed` (%s)" % gone_ops)
# logbook #3427: a handed finish no host takes only because its landing switch is off runs no unclaimed clock, as an
# `unclaimed` park has no wake and arming a host is what releases it; any other reason still parks it past the bound
branch_of("uncsw")
assert cli("enqueue", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-uncsw", "--kind", "finish", "--tip", SHA1,
           "--finish", FIN_SPEC, *CTX, host="laptop", _INPROC="1", **FENV)[0] == 0
sw_e = entry_of("uncsw")
sw_e.update(nohost_since=now - 30000)
with patch.object(q, "fleet_hosts", lambda *a, **k: ["laptop"]):
    sw_ops = [q.unclaimed_sweep_op(q.Fleet(URL), "s7-repo--uncsw", sw_e, "laptop", now + 1, why, False, {}, set())
              for why in (q.LANDINGS_OFF_SAID, "its own sweep says it may not")]
ok((sw_ops[0] or {}).get("fields") == {"nohost_since": None}
   and (sw_ops[1] or {}).get("fields", {}).get("park", {}).get("code") == "unclaimed",
   "  held by the landing switch alone: no clock, its mark cleared; held for another reason: `unclaimed` (%s)" % sw_ops)
# ...but a host that handed this tip back beside a disarmed one keeps main's `tip-held` park and its wake
sw_e.update(handbacks={"tip-held": {"buildbox": {"tip": SHA1, "n": 5, "at": now, "sess": ""}}}, refused_by={"buildbox": now},
            refused_until={"buildbox": now + 604800})
with patch.object(q, "fleet_hosts", lambda *a, **k: ["laptop", "buildbox"]):
    sw_hb = q.unclaimed_sweep_op(q.Fleet(URL), "s7-repo--uncsw", sw_e, "laptop", now + 1, q.LANDINGS_OFF_SAID, False, {}, set())
sw_pk = (sw_hb or {}).get("fields", {}).get("park", {})
ok((sw_pk.get("code"), sw_pk.get("wake")) == ("tip-held", "tip-moved"),
   "  a disarmed host beside one that handed the tip back: `tip-held`, its wake kept (%s)" % sw_hb)

# `park_spent` reads origin's heads through landed.py's snapshot: one `ls-remote --heads` per repo per sweep pass
# (bug-1701; S7 kept a memo per branch here). The one-ref confirm of a positive answer is live_tip's, not counted.
heads_reads = []
lm = q.landed_mod()
real_git = lm._git
lm.reset()
q._SWEEPING[0] = True
try:
    with patch.object(lm, "_git", side_effect=lambda rp, *a, **k: (
            heads_reads.append(a) if a[:2] == ("ls-remote", "--heads") else None) or real_git(rp, *a, **k)):
        q.park_spent(uparked, "laptop")
        q.park_spent(uparked, "laptop")
finally:
    q._SWEEPING[0] = False
    lm.reset()
ok(len(heads_reads) == 1, "  S3 leftover: `park_spent` runs `ls-remote --heads` once per repo per sweep pass (%d)" % len(heads_reads))


# ---- Case F: `health` text/store, `audit --no-eat` clean, scope-store redaction, and all 24 `limit` keys ----
rc_ht, out_ht, _ = cli("health", "--store", "fleet", *CTX)
rc_hm, _, err_hm = cli("health", "--store", "no-such-store", *CTX)
ok(rc_ht == 0 and "fleet: queued" in out_ht and "ledger: on" in out_ht and rc_hm == 4 and "no store" in err_hm,
   "  `dispatch-queue health` prints text summary for `--store fleet` and exits 4 for an unknown store")

rc_au, out_au, err_au = cli("audit", "--no-eat", "--json", *CTX)
au_doc = json.loads(out_au)
ok(rc_au == 0 and au_doc.get("findings") == [] and all(c.get("malformed", 0) == 0 for c in au_doc.get("stores", {}).values()),
   "  `dispatch-queue audit --no-eat` passes with 0 findings and 0 malformed lines over all S7 moves (%s)" % err_au)

# Confidential scope store redaction on `blame_card`:
LOGBOOK_CALLS.unlink(missing_ok=True)
ask_mod = common.load_source("s7_ask_redact", str(ASK_STUB))
with patch.dict(os.environ, {"S7_LOGBOOK_CALLS": str(LOGBOOK_CALLS)}, clear=False), \
        patch.object(q, "helm_ask", return_value=(ask_mod, None)):
    q.blame_card("queue-breaker", "scope=secret123", "secret-host|build:claude", "secret-host failed secret-code", "trip-2-99")
    q.blame_card("queue-fleet-fault", "scope=secret123", "code secret-err", "secret-err hit secret jobs", "ff-99")
redacted = logbook_rows()
ok(len(redacted) == 2 and all("secret-host" not in (r["title"] + r["body"]) and "secret-err" not in (r["title"] + r["body"])
                              and "kept from the logbook" in r["title"] for r in redacted),
   "  R19: confidential scope store `blame_card` redacts host and failure-code details from logbook issues")

# All 24 `dispatch-queue limit <key>` rows: default, valid override, invalid exit 2, plus `queue-ledger = off`
limit_ok = True
for idx_l, (full_key, (field, default, lo, hi)) in enumerate(sorted(qb.LIMIT_SPECS.items())):
    inproc = {} if idx_l == 0 else {"_INPROC": "1"}   # first key runs subprocess CLI end-to-end; all 24 run cmd_limit
    cfg_drop(full_key)
    rc_d, out_d, err_d = cli("limit", full_key, **inproc)
    if rc_d != 0 or out_d.strip() != str(default):
        limit_ok = False
        ok(False, "limit default %s expected %r got rc=%d out=%r err=%r" % (full_key, default, rc_d, out_d, err_d))
        break
    valid_v = "off" if isinstance(hi, tuple) else str(max(lo, min(hi, int(default) + 1 if int(default) < hi else lo)))
    cfg_write(full_key, valid_v + "  # comment allowed\n")
    rc_v, out_v, _ = cli("limit", full_key.split("/", 1)[1], **inproc)   # short name works too
    bad_v = "maybe" if isinstance(hi, tuple) else str(hi + 1)
    cfg_write(full_key, bad_v + "\n")
    rc_b, _, _ = cli("limit", full_key, **inproc)
    cfg_write(full_key, "laptop:%s\n" % valid_v)   # worded host:val refused on plain limit
    rc_w, _, _ = cli("limit", full_key, **inproc)
    cfg_drop(full_key)
    if not (rc_v == 0 and out_v.strip() == valid_v and rc_b == 2 and rc_w == 2):
        limit_ok = False
        ok(False, "limit bounds/worded check failed on %s: valid=(%d,%r) bad=%d worded=%d"
           % (full_key, rc_v, out_v, rc_b, rc_w))
        break
ok(limit_ok, "  all %d `wharf-runs/*` queue limits pass default, valid, out-of-bounds (exit 2) and worded-refusal probes"
   % len(qb.LIMIT_SPECS))

# ---- Case S19 (docs/queue-root-cause-2026-12-15.md): the tug's three switches, one writer each, and their one view ----
S1, S2, LIVE = "wharf-runs/tug-s1", "wharf-runs/tug-s2", "wharf-runs/tug-live"
tug_reg = own(T / "tug-repos.json")
HIDDEN = "harbour-nine"
HEX = common.scope_marker(HIDDEN)[len(common.SCOPE_MARK):]
tug_reg.write_text(json.dumps({"repos": {}, "scopes": {
    "shop": {"repos": ["shop"]}, "Dock": {"repos": ["dock"]}, "My Shop": {"repos": []}, "twin": {"repos": []}, "Twin": {"repos": []},
    HIDDEN: {"repos": ["nine"], "confidential": True}}}), encoding="utf-8")


def tug(scope, canary=None, reg=tug_reg):
    with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg)}, clear=False):
        return qb.tug_view(common, scope, canary)


def tug_cli(*args, reg=tug_reg):
    return cli("limit", *args, CLAUDE_REPOS_JSON=str(reg), _INPROC="1")


declared = {}
for ln in (B.parent / "limits").read_text(encoding="utf-8").splitlines():
    f = ln.split(None, 3)
    if f and f[0] in qb.TUG_SPECS:
        declared[f[0]] = (f[1], f[2])
ok(declared == {k: ("project", d) for k, (d, _) in qb.TUG_SPECS.items()},
   "S19: `limits` declares each switch project-shaped with its reader's default: %s" % declared)
ok(qb.tug_text(tug("shop")) == "mode=off,s1=off,s2=off", "  no line anywhere: mode=off,s1=off,s2=off")

# every mode against every pair of verdicts: off wins, a fail holds every start, `on` needs the ten landings
wrong = []
for live in qb.TUG_SPECS[LIVE][1]:
    for v1 in qb.TUG_SPECS[S1][1]:
        for v2 in qb.TUG_SPECS[S2][1]:
            for n in (None, 0, 9, 10, True):
                want = "off"
                if live != "off" and "fail" not in (v1, v2):
                    if live == "canary" or (live == "auto" and v1 == v2 == "pass"):
                        want = "canary"
                    elif live == "on" and n == 10:
                        want = "on"
                got = qb.tug_effective(live, v1, v2, n)[0]
                if got != want:
                    wrong.append((live, v1, v2, n, got, want))
ok(not wrong, "  the effective mode over every switch and canary count: %s" % wrong[:4])

# both write orders: each writer sets its own key from whatever it last read, and neither loses the other's word
for order in ((S1, S2), (S2, S1)):
    stale = qb.tug_text(tug("shop"))
    cfg_write(order[0], "shop:pass\n")
    half = tug("shop")["mode"]
    cfg_write(order[1], "shop:pass\n")   # its writer still holds STALE
    both = tug("shop")
    ok(stale == "mode=off,s1=off,s2=off" and half == "off" and qb.tug_text(both) == "mode=canary,s1=pass,s2=pass",
       "  %s written first, the other from a stale read: one pass holds, both enter canary (%s)" % (order[0], both))
    cfg_write(order[0], "shop:fail\n")
    ok(tug("shop")["mode"] == "off", "  a fail after its pass stops the canary")
    cfg_drop(S1, S2)

cfg_write(S1, "shop:pass\n")
cfg_write(S2, "shop:pass\n")
ok(tug("Dock")["mode"] == "off", "  one scope's passes are no other scope's")
cfg_write(LIVE, "shop:off\n")
ok(tug("shop")["mode"] == "off", "  an explicit off wins over both passes")
cfg_write(LIVE, "shop:on\n*:off\n")
braked = tug("shop", canary=10)
cfg_write(LIVE, "shop:on\n*:auto\n")
ok(braked["mode"] == "off" and tug("shop", canary=10)["mode"] == "on" and tug("shop")["mode"] == "off",
   "  the brake: `*:off` stands over a scope's own on; without it on counts at ten landings, never unread ones")
cfg_drop(LIVE)

# a value that does not read holds the scope off, and the trial read refuses it
for key, text in ((S1, "shop:passed\n"), (S1, "shop:\n"), (S2, "shop:pass\nshop:fail\n"), (S2, "shop:pass pass\n"),
                  (S1, "*:pass\n"), (S1, "pass\n"), (LIVE, "shop:mode=on\n"), (LIVE, "*:canary\n"), (LIVE, "*:on\n")):
    cfg_write(S1, "shop:pass\n")
    cfg_write(S2, "shop:pass\n")
    cfg_write(key, text)
    seen, (rc_t, out_t, _) = tug("shop"), tug_cli(key, "--project", "shop")
    ok(seen["mode"] == "off" and key in seen["why"] and rc_t == 2 and not out_t,
       "  %s %r: off, and refused (%s, rc=%d)" % (key, text, seen["why"], rc_t))
    cfg_drop(S1, S2, LIVE)

# a stop written by hand that no scope can read holds them all off; a note alone holds nothing
for text, want in (("# hold every scope\noff\n", "off"), ("# note\noff\nshop:auto\n", "off"), ("shop:auto (why)\noff\n", "off"),
                   ("confidential:%s:off\n" % HEX, "off"), ("# a note\n", "canary"), ("# a note\nshop:auto\n", "canary"),
                   # the overlay writes a row one word per line, a note's words too
                   ("shop:auto\n(small\nscope)\n", "canary"), ("*:auto\n#\nkeep\nauto\n", "canary"),
                   ("#\nkeep\nthis\nshop:auto\n", "canary"), ("shop:auto\n#\nnever\noff\n", "off")):
    for k in (S1, S2):
        cfg_write(k, "shop:pass\n")
    cfg_write(LIVE, text)
    seen, rc_t = tug("shop"), tug_cli(LIVE, "--project", "shop")[0]
    ok((seen["mode"], rc_t) == (want, 2 if want == "off" else 0), "  a base tug-live of %r: %s (%s)" % (text, want, seen["why"]))
    cfg_drop(S1, S2, LIVE)

cfg_write(S1, "shop:pass\n")
own(CFG / S2).write_bytes(b"shop:pass \xff\n")
ok(tug("shop")["mode"] == "off" and tug("shop")["s2"] is None and qb.tug_text(tug("shop")) == "mode=off,s1=pass,s2=unread",
   "  a verdict's file that does not read is unread, never the default's word")
cfg_drop(S1, S2)

# `regatta limit` writes the live layer alone, and the core reads one that does not read as no layer
for key, base, live in ((LIVE, "", b"*:off \xff\n"), (LIVE, "", b"shop:off \xff\n"), (S1, "shop:pass\n", b"shop:fail \xff\n"),
                        (LIVE, "", None), (LIVE, "", b""), (LIVE, "", b"# a note\n"), (S1, "shop:pass\n", b"")):
    for k in (S1, S2):
        cfg_write("live/" + k, "shop:pass\n")
    held = own(CFG / "live" / key)
    if held.exists():
        held.unlink()
    if live is None:
        held.symlink_to(CFG / "gone")
    else:
        held.write_bytes(live)
    if base:
        cfg_write(key, base)
    seen, rc_t, rc_e = tug("shop"), tug_cli(key, "--project", "shop")[0], tug_cli(LIVE, "--project", "shop", "--effective")[0]
    held.unlink()
    after = tug("shop")["mode"]
    ok(seen["mode"] == "off" and "live layer" in seen["why"] and (rc_t, rc_e) == (2, 3) and after == "canary",
       "  a live %s that does not read (%r) holds the scope off, never read as absent (%s)" % (key, live, seen["why"]))
    cfg_drop(S1, "live/" + S1, "live/" + S2)

for k in (S1, S2):
    cfg_write(k, "shop:pass\n")
was = tug("shop")["mode"]
own(CFG / "live").mkdir(exist_ok=True)
folder = own(CFG / "live/wharf-runs")
parked = own(T / "live-wharf-runs-aside")
if folder.is_dir():
    folder.rename(parked)
folder.symlink_to(CFG / "gone")
cut = tug("shop")
folder.unlink()
if parked.is_dir():
    parked.rename(folder)
ok(was == "canary" and cut["mode"] == "off" and "dangling" in cut["why"] and tug("shop")["mode"] == "canary",
   "  a live folder that is a dangling link is unread, never no layer (%s)" % cut["why"])
cfg_drop(S1, S2)

# a scope this host cannot name for sure is off
torn_reg = own(T / "tug-torn.json")
torn_reg.write_text("{", encoding="utf-8")
for key in (S1, S2):
    cfg_write(key, "".join("%s:pass\n" % w for w in ("shop", "nowhere", "twin", "*x", HIDDEN)))
ok([tug(s)["mode"] for s in ("shop", "", None, "nowhere", "twin", "Twin", "*")] == ["canary"] + ["off"] * 6
   and tug("shop", reg=torn_reg)["mode"] == "off" and tug("shop", reg=T / "tug-none.json")["mode"] == "off",
   "  no scope, one the registry lacks, two that share a word, a torn or absent registry: off")

# a confidential scope is its marker's hex on every host; a line under its name is no line, and names it in no output
named = tug(HIDDEN)
rc_n, out_n, err_n = tug_cli(S1, "--project", HIDDEN)
ok(named["mode"] == "off" and named["s1"] == "off" and rc_n == 2 and HEX in err_n and HIDDEN not in out_n + err_n,
   "  a confidential scope's name is refused as a line's word, unprinted (%s)" % err_n.strip())
for key in (S1, S2):
    cfg_write(key, "%s:pass\n" % HEX)
ok({tug(s)["mode"] for s in (HIDDEN, HEX, common.scope_marker(HIDDEN))} == {"canary"}
   and HIDDEN not in json.dumps(tug(HIDDEN)), "  its lines stand under the marker's hex, read by name, marker or hex")
ok(tug_cli(S1, "--project", common.scope_marker(HIDDEN))[:2] == (0, "pass\n") and tug("dock")["word"] == tug("Dock")["word"] == "dock",
   "  the whole marker reads as its hex, and a view's own word names its scope")
ok(tug("My Shop")["word"] is None and "cannot stand" in tug("My Shop")["why"],
   "  a name no limit line can carry has no word, and says so")
cfg_write(S1, "%s:pass\nshop:pass\n*:off\n" % HEX)
ok([tug_cli(S1, "--project", w, reg=T / "tug-none.json")[:2] for w in ("shop", HEX, "*", "web")]
   == [(3, ""), (3, ""), (0, "off\n"), (0, "off\n")],
   "  with no registry at all no line's word can be cleared (3), a name shaped as a hex among them; `*` and a word with no line need none")
cfg_write(S1, "%s:pass\n" % HEX)
open_reg = own(T / "tug-open.json")
open_reg.write_text(json.dumps({"repos": {}, "scopes": {"shop": {"repos": []}}}), encoding="utf-8")
ok([tug_cli(S1, "--project", w)[:2] for w in ("web", HIDDEN, " %s " % HEX)] == [(0, "off\n"), (0, "pass\n"), (0, "pass\n")],
   "  with no line under it a repo's name reads the default, as any project key does, a confidential scope's its hex's line")
cfg_write(LIVE, "shpo:off\ntwin:off\n%s:off\n" % HIDDEN)
lost = [tug_cli(LIVE, "--project", w, reg=r) for w, r in (("shpo", tug_reg), ("twin", tug_reg), (" ", tug_reg), (HIDDEN, open_reg))]
ok([x[0] for x in lost] == [3] * 4 and not any(x[1] or "shpo" in x[2] or HIDDEN in x[2] for x in lost),
   "  a mistyped scope, a word two share, a blank or a name the registry lacks is no line's word (3), unprinted")
held = tug(HIDDEN)
cfg_write(LIVE, "%s:auto\n" % HIDDEN)
eased = tug(HIDDEN)["mode"]
cfg_write(LIVE, "%s:off\n" % common.scope_marker("shop")[len(common.SCOPE_MARK):])
cfg_write(S1, "%s:pass\nshop:pass\n" % HEX)
cfg_write(S2, "%s:pass\nshop:pass\n" % HEX)
ok(held["mode"] == "off" and "flag changed" in held["why"] and HIDDEN not in json.dumps(held) and eased == "canary"
   and tug("shop")["mode"] == "off",
   "  an off set before a scope's confidential flag changed, either way, still holds it, its name unprinted")
cfg_drop(LIVE)
cfg_write(S1, "%s:pass\n" % HEX)
cfg_write(S2, "%s:pass\n" % HEX)
ok([tug_cli("tug-live", "--project", s, "--effective", reg=r)[0] for s, r in (("shop", tug_reg), ("nowhere", tug_reg), ("shop", torn_reg))]
   == [0, 3, 3], "  --effective on a scope or a registry that does not read: could not tell (3)")
ok([tug_cli(S1, "--project", w, reg=torn_reg)[0] for w in (HEX, "shop", "*")] == [3, 3, 0],
   "  with a torn registry a word it cannot clear is could-not-tell (3), never a refusal")
rc_e, out_e, err_e = cli("limit", "tug-live", "--project", HEX, "--effective", CLAUDE_REPOS_JSON=str(tug_reg))
ok((rc_e, out_e) == (0, "mode=canary,s1=pass,s2=pass\n") and "both verdicts pass" in err_e,
   "  the CLI's --effective prints the one-line view, its why on stderr")
ok(json.loads(tug_cli("tug-live", "--project", HEX, "--effective", "--json")[1]) == tug(HEX), "  --json the view itself")
ok([tug_cli(*x)[0] for x in ((LIVE,), (S1, "--project", HEX, "--effective"), ("breaker-trip", "--project", "shop"))] == [2, 2, 2],
   "  no --project, --effective on a verdict, --project on a plain limit: usage errors")
cfg_drop(S1, S2)
# names that differ by case: one typed in lower case is its scope; two, one of them confidential, have no word at all
case_reg = own(T / "tug-case.json")
case_reg.write_text(json.dumps({"repos": {}, "scopes": {
    "Harbour": {"repos": [], "confidential": True}, "quay": {"repos": []}, "Quay": {"repos": [], "confidential": True}}}), encoding="utf-8")
harbour, quay = (common.scope_marker(n)[len(common.SCOPE_MARK):] for n in ("Harbour", "Quay"))
cfg_write(LIVE, "%s:canary\n" % harbour)
ok([tug(s, reg=case_reg)["mode"] for s in ("harbour", "Harbour", harbour)] == ["canary"] * 3
   and tug_cli(LIVE, "--project", "harbour", reg=case_reg)[:2] == (0, "canary\n"),
   "  a confidential scope's name in lower case reads one way in the view and the plain reader")
cfg_write(LIVE, "%s:canary\n" % quay)
ok([tug(s, reg=case_reg)["word"] for s in ("quay", "Quay", quay)] == [None] * 3
   and tug_cli(LIVE, "--project", "quay", reg=case_reg)[:2] == (3, ""),
   "  an open and a confidential scope that differ by case alone: no word, and neither reads the other's line")
cfg_drop(LIVE)
for p in (tug_reg, torn_reg, open_reg, case_reg):
    p.unlink()

# `wharf-runs/queue-ledger = off` turns `ledger_ready` and `moves --audit` off cleanly:
cfg_write("wharf-runs/queue-ledger", "off\n")
rc_h_off, out_h_off, _ = cli("health", "--json", *CTX)
rc_ma, out_ma, _ = cli("moves", "--audit", *CTX)
cfg_drop("wharf-runs/queue-ledger")
ok(rc_h_off == 0 and json.loads(out_h_off)["ledger_ready"] is False
   and "ledger (protocol 3): off" in out_ma,
   "  `wharf-runs/queue-ledger = off` switches `ledger_ready` and `moves --audit` off cleanly")


# ---- Case G: Half-benched fleet-fault persistence, guarded-repo code redaction, 6h arm outage & `--after` unclaimed immunity, `takers:` breakers ----
reset_store()
# 1) Open `build:claude` on 2 of 3 hosts (`laptop` and `buildbox`) -> persists `move: "fleet-fault"` in moves log & `health --json`!
for hname, prefix in (("laptop", "hb1"), ("buildbox", "hb2")):
    for idx in range(1, 4):
        now += 15
        tp = "%s-%d" % (prefix, idx)
        put_job(tp, "--pin", hname, "--why", "bench host", host=hname)
        _, hsid = claim_and_start(tp, host=hname)
        settle_build(tp, hname, hsid, outcome="failed", cls="host", code="disk-full-%s" % hname, at=now + 3)

h_benched = json.loads(cli("health", "--json", *CTX, at=now + 10)[1])
ff_benched = h_benched["stores"]["fleet"]["fleet_faults"]
rc_au_g, out_au_g, err_au_g = cli("audit", "--no-eat", "--json", *CTX, at=now + 10)
ok(any(f.get("kind") == "build:claude" and f.get("benched") == 2 for f in ff_benched)
   and any("queue-fleet-fault" in r["title"] and "kind build:claude" in r["title"] for r in logbook_rows())
   and rc_au_g == 0 and json.loads(out_au_g).get("findings") == [],
   "  half-benched hosts (2 of 3 open) write `move: fleet-fault`, appear in `health --json`, file 1 card, and pass `audit --no-eat` (%s)" % err_au_g)

# 2) `takers:` on `dispatch --queue` (`list`) surfaces open peer host breakers and fleet-wide arm breakers:
cfg_write("wharf-runs/features", "laptop:claude\nbuildbox:claude,codex\nstudio:claude,codex\n")
put_job("codex-takers", "--needs", "codex", "--arg=--harness", "--arg=codex", host="laptop", at=now + 20)
# Open `buildbox|build:codex` so laptop's `list` shows buildbox's open breaker in `takers:`
for idx in range(1, 4):
    now += 25
    tp = "cx-trip-%d" % idx
    put_job(tp, "--pin", "buildbox", "--why", "trip codex", "--needs", "codex", "--arg=--harness", "--arg=codex", host="buildbox")
    _, csid = claim_and_start(tp, host="buildbox")
    settle_build(tp, "buildbox", csid, outcome="failed", cls="host", code="codex-box-fail", at=now + 3)
rc_lt, out_lt, _ = cli("list", *CTX, host="laptop", at=now + 10)
ok(rc_lt == 0 and "buildbox its build:codex breaker is open" in out_lt,
   "  `dispatch --queue` `takers:` reports open peer host breakers (%s)" % out_lt.strip())

# 3) Guarded-repo failure code on open `fleet` store redacts `queue-fleet-fault` logbook issue (R19):
reset_store()
cfg_write("wharf-runs/host-skip", "60\n")
cfg_write("wharf-runs/step-backoff", "60\n")
for idx, (tp, hname) in enumerate((("grel1", "laptop"), ("grel2", "buildbox"), ("grel3", "studio")), 1):
    now += 10
    put_job(tp)
    fleet_do([{"op": "claim", "key": "s7-repo--" + tp, "host": hname, "at": now, "job": "org.example.claude.gr%d" % idx,
               "cond": {"id": entry_of(tp)["id"]}}], "claim grel", host=hname, at=now)
    _, gsid = claim_and_start(tp, host=hname)
    cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + tp, "--session", gsid,
        "--outcome", "failed", "--cls", "host", "--code", "secret-client-code", *CTX, host=hname, at=now + 3,
        S7_GUARDED_REPOS=str(REPO), _INPROC="1")
put_job("grel4", at=now + 10)
for idx, hname in enumerate(("laptop", "buildbox", "laptop"), 1):
    now += 120
    fleet_do([{"op": "claim", "key": "s7-repo--grel4", "host": hname, "at": now, "job": "org.example.claude.gr4_%d" % idx,
               "cond": {"id": entry_of("grel4")["id"]}}], "claim grel4", host=hname, at=now)
    _, gsid = claim_and_start("grel4", host=hname)
    cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-grel4", "--session", gsid,
        "--outcome", "failed", "--cls", "host", "--code", "secret-client-code", *CTX, host=hname, at=now + 3,
        S7_GUARDED_REPOS=str(REPO), _INPROC="1")
for hname in ("laptop", "buildbox"):
    now += 20
    gname = "gwell-" + hname
    put_job(gname, "--pin", hname, "--why", "prove well", host=hname)
    _, gsid = claim_and_start(gname, host=hname)
    cli("ended", "--repo", str(REPO), "--branch", "claude/laptop/2026-12-05-" + gname, "--session", gsid,
        "--outcome", "built", "--tip", SHA1, "--tip-on-origin", *CTX, host=hname, at=now + 5,
        S7_GUARDED_REPOS=str(REPO), _INPROC="1")
g_cards = [r for r in logbook_rows() if "queue-fleet-fault" in r["title"]]
ok(len(g_cards) == 1 and "kept from the logbook" in g_cards[0]["title"]
   and "secret-client-code" not in (g_cards[0]["title"] + g_cards[0]["body"]),
   "  R19: fleet-fault code touching a guarded repo is redacted on the open fleet store (%s)" % g_cards)
cfg_drop("wharf-runs/host-skip", "wharf-runs/step-backoff")

# 4) Fleet-wide arm outage >6h parks NO queued Claude job as `unclaimed`, and `--after` predecessor hold blocks `unclaimed` park:
reset_store()
for idx, (tp, hname) in enumerate((("arm6_1", "laptop"), ("arm6_2", "buildbox"), ("arm6_3", "laptop"), ("arm6_4", "buildbox")), 1):
    now += 10
    put_job(tp)
    _, asid = claim_and_start(tp, host=hname)
    settle_build(tp, hname, asid, outcome="failed", cls="arm", code="anthropic-529", at=now + 3)
put_job("arm6-waiter", at=now + 10)
# Also enqueue a `--ship`-style step waiting on an unlanded `--after` branch while pinned to a host with missing feature
pred_br = branch_of("unlanded-pred")
subprocess.run(["git", "-C", str(REPO), "checkout", "-q", pred_br], check=True)
(REPO / "pred-work").write_text("work\n", encoding="utf-8")
subprocess.run(["git", "-C", str(REPO), "add", "pred-work"], check=True)
subprocess.run(["git", "-C", str(REPO), "commit", "-qm", "pred work"], check=True)
pred_sha = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
subprocess.run(["git", "--git-dir=%s" % ORIGIN, "fetch", "-q", str(REPO), "refs/heads/%s:refs/heads/%s" % (pred_br, pred_br)], check=True)
subprocess.run(["git", "-C", str(REPO), "checkout", "-q", "main"], check=True)
put_job("ship-dep", "--after", pred_br, at=now + 12)
fleet_do([{"op": "set", "key": "s7-repo--ship-dep", "cond": {"id": entry_of("ship-dep")["id"]},
           "fields": {"needs": ["keep", "missing-hw"]}}], "narrow ship-dep", host="laptop", at=now + 13)
# Keep `* | arm:claude` open across 7 hours (failing canary each sweep) and sweep past `queue-unclaimed` (21600s)
now += 1900
cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
    "--jobbin", str(B / "dispatch"), host="laptop", DISPATCH_QUEUE_CANARY=str(canary_bin), _INPROC="1")
for _ in range(13):
    now += 1850
    cli("sweep", "--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude",
        "--jobbin", str(B / "dispatch"), host="laptop", DISPATCH_QUEUE_CANARY=str(canary_bin), _INPROC="1")
ok(entry_of("arm6-waiter")["state"] == "queued" and entry_of("arm6-waiter").get("nohost_since") is None
   and entry_of("ship-dep")["state"] == "queued" and entry_of("ship-dep").get("nohost_since") is None,
   "  fleet-wide arm outage >6h and unlanded `--after` predecessors never stamp `nohost_since` or park as `unclaimed` (pred=%s)" % pred_sha[:7])

# ---- Case G: the build review's round-1 findings, each a pure case on queue_blame and apply_op ----
print("S7 review round 1: what the fold counts good, what a finish's stop blames, who owes a canary")


def g_lines(seq, host="h1", ekind="build"):
    """Moves lines for SEQ of (key, outcome, cls, code), each its own claim and settle (or finish-result)."""
    out, tg = [], 1000
    for i, (gk, gout, gcls, gcode) in enumerate(seq, 1):
        tg += 100
        out.append({"move": "claim", "at": tg, "key": "fleet:" + gk, "claimed_by": host, "n": i, "kind": ekind,
                    "arm": "claude"})
        tg += 100
        word = "finish-result" if ekind == "finish" else "settle"
        out.append({"move": "word", "word": word, "at": tg, "key": "fleet:" + gk, "lease": i, "outcome": gout,
                    "cls": gcls, "code": gcode, "state": "queued", "holder": host, "entry_kind": ekind,
                    "arm": "claude", "job_id": "j-" + gk})
    return out, tg


bad = ("failed", "unknown", "failed")
seq_ended = [("J1",) + bad, ("G1", "ended", None, "ended"), ("J2",) + bad, ("G2", "ended", None, "ended"), ("J3",) + bad]
lines_g, tg = g_lines(seq_ended)
ok(qb.breaker(qb.fold_moves(lines_g), "h1", "build:claude", tg) == "closed",
   "  a Claude run's plain `ended` between failures is a good end: three failures apart trip no breaker")
lines_g, tg = g_lines([s for s in seq_ended if s[1] != "ended"])
ok(qb.breaker(qb.fold_moves(lines_g), "h1", "build:claude", tg) == "open",
   "  …the same three failures in a row still trip it")
ok(not qb.is_good("ended", None, "finish:claude") and qb.is_good("ended", None, "build:codex")
   and not qb.is_good("ended", "host", "build:claude"),
   "  a finish's classless `ended` (the supervisor's provisional word) and a classed `ended` are no good end")

stops = [("F1", "stopped", "unknown", "G4"), ("F2", "stopped", "unknown", "landing-proof-missing"),
         ("F3", "stopped", "unknown", "G1")]
lines_g, tg = g_lines(stops, ekind="finish")
ok(qb.breaker(qb.fold_moves(lines_g), "h1", "finish:claude", tg) == "closed",
   "  landing-gate stops written as `unknown` before S7 blame no finish host")
lines_g, tg = g_lines([(f, "failed", "host", "never-started") for f in ("F1", "F2", "F3")], ekind="finish")
ok(qb.breaker(qb.fold_moves(lines_g), "h1", "finish:claude", tg) == "open",
   "  …three failed finish starts on one host still trip finish:claude")
fr_before = {"kind": q.FINISH, "state": "running", "job_id": "jf", "id": "if", "lease_n": 1,
             "history": [], "running_on": "h1"}
fr_after = dict(fr_before, state="parked", park={"reason": "stopped at G4", "cls": "unfinished"},
                history=[{"i": 0, "n": 1, "host": "h1", "outcome": "stopped", "cls": None, "code": "G4"}])
fr_line = [m for m in q.op_moves({"op": "finish-result", "key": "k", "n": 1, "outcome": "stopped", "code": "G4"},
                                 fr_before, fr_after, None) if m.get("word") == "finish-result"]
ok(fr_line and "cls" not in fr_line[0], "  a finish-result's line carries its attempt's own class, none for a stop (%s)"
   % (fr_line[0].get("cls") if fr_line else "no line"))

tg = 50000
st_g = qb.new_state()
qb._h(st_g, "bad", "arm:claude").update(state="open", until=tg + 1000)
qb._h(st_g, "*", "arm:claude").update(state="open", until=tg - 1)
qb._h(st_g, "cx", "build:claude").update(state="open", until=tg - 1)
ok(qb.due_canaries(st_g, "bad", ("claude",), tg) == []
   and qb.due_canaries(st_g, "good", ("claude",), tg) == [("*", "arm:claude", "claude")],
   "  a host whose own arm is benched is owed no fleet-wide canary; a healthy host takes it")
ok(qb.due_canaries(st_g, "cx", ("codex",), tg) == [],
   "  a codex builder is owed no Claude canary for a breaker pre-S7 lines folded as claude")
qb._h(st_g, "halfh", "arm:claude").update(state="open", until=tg - 1, canary=True)
ok(qb.breaker(st_g, "halfh", "arm:claude", tg) == "half"
   and qb.due_canaries(st_g, "halfh", ("claude",), tg) == [("*", "arm:claude", "claude")],
   "  a host whose own arm canary passed (half) takes the fleet canary: after a fleet-wide outage every host's own "
   "arm breaker trips too, and nothing else would ever close `*` (S7's landing review)")

# a settle that trips a breaker while a same-job `--replace` continuation waits: the strike reaches the continuation
st_r, ents_r, tr = qb.new_state(fleet=("ha", "hb", "hc")), {}, 1000
lim_r = qb.copy_limits()
for i in range(2):
    rk = "o%d" % i
    ents_r[rk] = {"key": rk, "job_id": rk, "kind": "build", "state": "queued", "history": [], "step_since": 0}
    ra = {"i": 0, "n": 1, "host": "ha", "kind": "build:claude", "end": tr, "outcome": "failed", "cls": "host", "code": "c%d" % i}
    ents_r[rk]["history"].append(ra)
    qb.settle_entry(st_r, ents_r, rk, ents_r[rk], ra, tr, lim_r)
    tr += 10
cur_r = {"key": "J", "job_id": "J", "kind": "build", "state": "running", "history": [], "step_since": 0,
         "skip": {"ha": tr + 99999}}
ra = {"i": 0, "n": 1, "host": "ha", "kind": "build:claude", "end": tr, "outcome": "failed", "cls": "host", "code": "cj"}
cur_r["history"].append(ra)
rep_r = dict(cur_r, state="queued", history=copy.deepcopy(cur_r["history"]), skip=dict(cur_r["skip"]))
ents_r["J"] = rep_r
qb.settle_entry(st_r, dict(ents_r, J=dict(cur_r, state="done")), "J", cur_r, ra, tr, lim_r)
q._carry_settle_marks(cur_r, rep_r)
ok(qb.breaker(st_r, "ha", "build:claude", tr) == "open" and rep_r["history"][0].get("struck")
   and not qb.counted(rep_r) and "ha" not in rep_r["skip"],
   "  a breaker trip's strike and cleared skip reach a same-job continuation, not only the settled copy (S7's landing review)")

lim_g = qb.copy_limits()
ents_g = {"o%d" % i: {"job_id": "jo%d" % i, "history": [{"cls": "host", "code": "", "end": tg - 10, "host": "h2"}]}
          for i in range(3)}
ok(not qb._fleet_code(qb.new_state(), ents_g, "me", {"job_id": "jme"}, "", tg, lim_g)
   and qb._fleet_code(qb.new_state(), {kk: {"job_id": vv["job_id"], "history": [dict(vv["history"][0], code="c9")]}
                                        for kk, vv in ents_g.items()}, "me", {"job_id": "jme"}, "c9", tg, lim_g),
   "  the fleet-code guard reads an empty failure code as no shared cause (S7's landing review); a real code counts")

st_g, ents_g, lines_g, tg = qb.new_state(), {}, [], 1000
for gk in ("J1", "J2", "J3", "J4"):
    ents_g[gk] = {"key": gk, "job_id": "j-" + gk, "kind": "build", "state": "queued", "history": [], "step_since": 0}
for gk, gout, gcls in (("J3", "failed", "host"), ("J3", "failed", "host"), ("J4", "built", None),
                       ("J1", "failed", "host"), ("J2", "failed", "host"), ("J3", "failed", "host")):
    ge = ents_g[gk]
    gn = len(ge["history"]) + 1
    tg += 100
    lines_g.append({"move": "claim", "at": tg, "key": "fleet:" + gk, "claimed_by": "h1", "n": gn, "kind": "build",
                    "arm": "claude"})
    tg += 100
    ga = {"i": len(ge["history"]), "n": gn, "host": "h1", "kind": "build:claude", "end": tg, "outcome": gout,
          "cls": gcls, "code": "c"}
    ge["history"].append(ga)
    qb.settle_entry(st_g, ents_g, gk, ge, ga, tg, lim_g, eligible_fn=lambda kk, ee: ["h1"], active_hosts=["h1", "h2"])
    gline = {"move": "word", "word": "settle", "at": tg, "key": "fleet:" + gk, "lease": gn, "outcome": gout,
             "cls": gcls, "code": "c", "state": ge["state"], "holder": "h1", "entry_kind": "build", "arm": "claude",
             "job_id": "j-" + gk}
    if ge["state"] == "parked":
        gline["park_cls"] = ge["park"]["cls"]
        if ge["park"].get("poison"):
            gline["park_poison"] = True
    lines_g.append(gline)
live_b = qb.breaker(st_g, "h1", "build:claude", tg)
ok(ents_g["J3"]["state"] == "parked" and live_b == "closed"
   and qb.breaker(qb.fold_moves(lines_g, entries=ents_g), "h1", "build:claude", tg) == live_b,
   "  a sole-host poison park trips no breaker, live or in the fold (its line says park_poison)")

ok(qb.health_snapshot(qb.new_state(), {"k": {"state": ["queued"]}}, 100)["jobs"]["queued"] == 0,
   "  health reads an entry whose state is no string as nothing, not a crash")

nh = {"k": {"job_id": "jn", "id": "in", "state": "queued", "kind": "build", "nohost_since": 1, "history": []}}
q.apply_op(nh, {"op": "claim", "key": "k", "host": "laptop", "at": 100})
ok(nh["k"]["state"] == "claimed" and "nohost_since" not in nh["k"],
   "  a claim ends the unclaimable spell: `nohost_since` goes with it")
ok("wharf-runs/reserve-ttl" not in qb.LIMIT_SPECS and "wharf-runs/step-expiries" in qb.LIMIT_SPECS,
   "  step-expiries is a live limit (S5's expiry road reads it); reserve-ttl stays S5's own row")


# S7's landing review, round 2: S5's expired reservation is a `lost` end the blame and the bounds read as a settle's
def xr_entry(k, jid, host, t, prior=0):
    hist = [{"i": i, "n": i + 1, "host": "h%d" % i, "at": t - 100, "end": t - 50, "outcome": "failed", "cls": "host",
             "code": "x", "step": 1, "kind": "build:claude"} for i in range(prior)]
    return {"id": "id-" + k, "key": k, "job_id": jid, "lease_n": prior + 1, "step": 1, "step_since": 0, "history": hist,
            "state": "claimed", "claimed_by": host, "running_on": host, "claimed_at": t, "kind": "build",
            "repo": "/nonexistent/r", "branch": "claude/x/" + k, "queued_at": t - 10}


xr_t = 10_000
xr = {"r--p": xr_entry("r--p", "JP", "a", xr_t, prior=4)}
q.apply_op(xr, {"op": "expire-reservation", "key": "r--p", "by": "b", "at": xr_t + 4000, "ttl": 1800})
ok(xr["r--p"]["state"] == "parked" and xr["r--p"]["park"].get("by_evidence"),
   "  an expiry that spends the budget parks by evidence, so a later breaker on its host unparks it (%s)" % xr["r--p"].get("park"))
cfg_write("wharf-runs/step-attempts", "10\n")
cfg_write("wharf-runs/host-skip", "60\n")
xr = {"r--l": xr_entry("r--l", "JL", "a", xr_t, prior=4)}
q.apply_op(xr, {"op": "expire-reservation", "key": "r--l", "by": "b", "at": xr_t + 4000, "ttl": 1800})
ok(xr["r--l"]["state"] == "queued" and (xr["r--l"].get("refused_until") or {}).get("a") == xr_t + 4000 + 60,
   "  the expiry road reads the live step-attempts and host-skip limits (%s)" % xr["r--l"].get("refused_until"))
cfg_drop("wharf-runs/step-attempts", "wharf-runs/host-skip")

xr_ents, xr_state, xr_lines = {}, qb.new_state(fleet=("a", "b", "c")), []
xr_rb = {"store": types.SimpleNamespace(name="fleet"), "state": xr_state, "entries": xr_ents, "lim": q.queue_limits(),
         "retired": set(), "effects": qb.new_effects(), "extra_moves": [], "pending_trial": None}
for xi in range(3):
    xk = "r--x%d" % xi
    xr_ents[xk] = xr_entry(xk, "JX%d" % xi, "a", xr_t)
    xbefore = copy.deepcopy(xr_ents[xk])
    xop = {"op": "expire-reservation", "key": xk, "by": "b", "at": xr_t + 4000, "ttl": 1800}
    q._ROUND_BLAME[0] = xr_rb
    try:
        q.apply_op(xr_ents, xop)
    finally:
        q._ROUND_BLAME[0] = None
    xr_lines += [{"at": xr_t, "move": "put", "key": "fleet:" + xk, "job_id": xbefore["job_id"], "kind": "build", "host": "x"},
                 {"at": xr_t + 1, "move": "claim", "key": "fleet:" + xk, "claimed_by": "a", "n": xbefore["lease_n"],
                  "kind": "build", "arm": "claude", "host": "a"}]
    xr_lines += [dict(m, at=xr_t + 4000, host="b", key="fleet:" + xk)
                 for m in q.op_moves(xop, xbefore, copy.deepcopy(xr_ents[xk]), None)]
    xr_t += 5000
ok(qb.breaker(xr_state, "a", "build:claude", xr_t) == "open" and xr_rb["effects"]["breaker_trips"],
   "  three expired reservations on one host open its breaker in the live round (R14)")
ok(qb.breaker(qb.fold_moves(xr_lines, lim=q.queue_limits()), "a", "build:claude", xr_t) == "open",
   "  …and the fold of their move lines agrees: an expiry line carries its holder, kind and arm")

# ---- Case G: the build review's round-2 findings ----
print("S7 review round 2: the raw arm word, a same-second trial, transient ineligibility, an undone park, vendor canaries")

ok(qb._norm_arm("gpt-mid:4:2026-12-31:1") == "codex" and qb._norm_arm("argon-high") == "antigravity"
   and qb._norm_arm("argon-high:5:2026-12-01:0") == "antigravity" and qb._norm_arm("opus-high:0:2026-12-01:1") == "claude",
   "  a raw DISPATCH_ARM word folds to its own arm, argon an agy arm")

lines_g, tg = g_lines([("T1",) + bad, ("T2",) + bad, ("T3",) + bad], host="alpha")
st_g = qb.fold_moves(lines_g)
t_half = qb._h(st_g, "alpha", "build:claude")["until"] + 10
lines_g.append({"move": "canary", "at": t_half - 5, "breaker_host": "alpha", "breaker_kind": "build:claude", "ok": True})
claim_g = {"move": "claim", "at": t_half, "key": "fleet:T9", "claimed_by": "alpha", "n": 1, "kind": "build",
           "arm": "claude"}
put_g = {"move": "put", "at": t_half, "key": "fleet:T9", "job_id": "j-T9", "kind": "build"}
same = qb.fold_moves(lines_g + [claim_g, put_g])
later = qb.fold_moves(lines_g + [claim_g, dict(put_g, at=t_half + 1)])
ok(qb._h(same, "alpha", "build:claude")["trial"] == ["T9", 1] and qb._h(later, "alpha", "build:claude")["trial"] is None,
   "  a put another host wrote in the trial claim's second keeps the trial (sorted after it by host); a later put clears it")

saved_g = {n: getattr(q, n) for n in ("fleet_hosts", "eligibility", "features", "named_mode", "park_card",
                                      "rc_mod", "primary_ff_in_session")}
try:
    q.fleet_hosts = lambda e, local=False, scope=None: ["a", "b"]
    q.eligibility = lambda e, h, feats=None, *, placing=False: None
    q.features = lambda: types.SimpleNamespace(unreadable=None)
    q.named_mode = lambda h: ""
    e_g = {"repo": "r", "inelig_b": "a landing switch is off"}
    ok(q.eligible_for_entry(object(), e_g, set()) is None and q.eligible_for_entry(object(), {"repo": "r"}, set()) == ["a", "b"],
       "  a peer's hour-long `inelig_` word proves no sole host: the poison rule reads it as not narrowed")
    cards_g = []
    q.park_card = lambda s, k, e, h, why, at, **kw: cards_g.append(k)
    q._emit_blame_effects(object(), {"effects": {"poison_parks": [("J", {}, "h", "w", 100), ("K", {}, "h", "w", 100)],
                                                 "unparked": [("J", {}, "h", 100)], "breaker_trips": [],
                                                 "fleet_faults": []}, "lim": {}})
    ok(cards_g == ["K"], "  a park a trip undid in the same round files no park card (%s)" % cards_g)
    q.primary_ff_in_session = lambda: False
    q.rc_mod = lambda: types.SimpleNamespace(builder_refusal=lambda: "no builder user here")
    env_g = os.environ.pop("DISPATCH_QUEUE_CANARY", None)
    try:
        ok(q._run_canary_probe(None, "h", "build:codex", "codex")[0] is None,
           "  a builder's refusal is no failed vendor canary: unread")
    finally:
        if env_g is not None:
            os.environ["DISPATCH_QUEUE_CANARY"] = env_g
    ok(q._canary_unread_why("agy pre-flight: usage limit: week spent")
       and q._canary_unread_why("no codex builder user configured here (wharf-runs/only)")
       and not q._canary_unread_why("codex is not signed in"),
       "  a spent quota or an unconfigured builder reads unread; a signed-out CLI is the host's")
finally:
    for n, v in saved_g.items():
        setattr(q, n, v)
ok('"--no-job-beat"' in inspect.getsource(q._run_canary_probe)
   and "args.no_job_beat" in (Path(q.__file__).parent / "canary-probe").read_text(),
   "  the queue's canary passes --no-job-beat, so it never beats the daily job's liveness")

# S7's landing review, round 1: an arm breaker never feeds the unclaimed park; an unattended re-put keeps the
# unclaimed clock; a DarkWake runs no canary; a canary's error never stops the sweep's claim
ah = qb.new_state()
for hx in ("h1", "h2"):
    qb._h(ah, hx, "arm:claude").update(state="open", until=10 ** 10)
ok(qb.claim_hold(ah, "h1", "build", "claude", 100, fleet_arm=False) is not None
   and qb.claim_hold(ah, "h1", "build", "claude", 100, fleet_arm=False, host_arm=False) is None,
   "  the unclaimed park reads no arm breaker, the host's own included: an arm down six hours parks nothing")
ok("host_arm=False" in inspect.getsource(q.unclaimed_sweep_op),
   "  …and unclaimed_sweep_op asks claim_hold so")
nc_cur = {"job_id": "jx", "state": "queued", "kind": "build", "nohost_since": 1000, "history": []}
nc_new = {"state": "queued", "kind": "build"}
q.ledger_carry(nc_new, nc_cur, {"op": "put"})
nc_person = {"state": "queued", "kind": "build"}
q.ledger_carry(nc_person, nc_cur, {"op": "put", "person": True})
ok(nc_new.get("nohost_since") == 1000 and "nohost_since" not in nc_person,
   "  an unattended re-put keeps the unclaimed clock; a person's word restarts it")
dw_pm = T / "pmset-dark-s7"
dw_pm.write_text("#!/bin/sh\necho 'Current System Capabilities are: CPU Network Disk'\n")
dw_pm.chmod(0o755)
dw_saved, dw_called = os.environ.get("DISPATCH_PMSET"), []
saved_stores = q.stores
q.stores = lambda *a, **k: dw_called.append(1) or []
os.environ["DISPATCH_PMSET"] = str(dw_pm)
try:
    q.sweep_canaries(None, "laptop")
finally:
    q.stores = saved_stores
    if dw_saved is None:
        os.environ.pop("DISPATCH_PMSET", None)
    else:
        os.environ["DISPATCH_PMSET"] = dw_saved
ok(not dw_called, "  a DarkWake runs no canary: the sleep would cut it and read it failed")
ok("canary-unread" in inspect.getsource(q._sweep),
   "  a canary's error is caught in the sweep, so the claim after it still runs")
ok(qb.LIMIT_SPECS["wharf-runs/breaker-trip"][3] <= 12,
   "  breaker-trip's bound fits the ring's 12 ends")

# S7's landing review, round 2: a lease a pre-S7 claim opened is no evidence live either; the floor runs no clock
lg_moves = []
for i in (1, 2):
    lg_moves += [{"at": 100 * i, "move": "claim", "key": "fleet:r--b%d" % i, "claimed_by": "h1", "n": 1, "kind": "build", "arm": "claude"},
                 {"at": 100 * i + 50, "move": "word", "word": "settle", "key": "fleet:r--b%d" % i, "job_id": "jb%d" % i, "lease": 1,
                  "outcome": "failed", "cls": "host", "code": "x", "holder": "h1", "entry_kind": "build", "arm": "claude"}]
lg_moves.append({"at": 400, "move": "claim", "key": "fleet:r--z", "claimed_by": "h1", "n": 1, "kind": "build"})
lg_st = qb.fold_moves(lg_moves, entries={}, now=450)
lg_e = {"key": "r--z", "job_id": "jz", "kind": "build", "state": "queued", "history": [], "step_since": 0}
lg_a = {"i": 0, "n": 1, "host": "h1", "kind": "build:claude", "end": 450, "outcome": "failed", "cls": "host", "code": "x"}
lg_e["history"].append(lg_a)
lg_fx = qb.settle_entry(lg_st, {"r--z": lg_e}, "r--z", lg_e, lg_a, 450, qb.copy_limits())
ok(("r--z", 1) in lg_st["legacy"] and not lg_fx["breaker_trips"] and not lg_a.get("struck")
   and qb.breaker(lg_st, "h1", "build:claude", 450) == "closed",
   "  a live end of a lease a pre-S7 claim opened trips nothing, strikes nothing: the fold and the round agree")
for floor, pinned in (("held: landing floor", ""), (None, "diverged work: fixture")):
    entry = dict(job_id="floor-job", id="floor-entry", state="queued", kind=q.FINISH,
                 repo="shop", queued_at=1, nohost_since=1, pinned_why=pinned)
    with patch.object(q, "features", return_value={}), patch.object(q, "fleet_hosts", return_value=[]), \
            patch.object(q, "scope_of_store", return_value=None), patch.object(q, "floor_refusal", return_value=floor):
        op = q.unclaimed_sweep_op(types.SimpleNamespace(), "floor-entry", entry, "laptop", 10**7, None, False, {}, set())
    ok(op and op.get("fields") == {"nohost_since": None},
       "  the landing floor or a diverged copy clears the unclaimed clock: each has its own release road")

# ---- canary-verdict-kept: a verdict outlives a push race, a probe with no verdict is said, a canary goes first ----
cv_bin, cv_said = own(T / "cv-canary.sh"), own(T / "cv-canary.said")
CV_SWEEP = ("sweep", "--cap", "1", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch"))


def cv_probe(code, word):
    cv_bin.write_text('#!/bin/sh\necho run >> "%s"\necho "%s"\nexit %d\n' % (cv_said, word, code), encoding="utf-8")
    cv_bin.chmod(0o755)


def cv_open():
    """A fresh store whose laptop|build:claude breaker has just reached its canary; the time its cool-down ended."""
    global now
    reset_store()
    cv_said.write_text("", encoding="utf-8")
    for i, tp in enumerate(("cv1", "cv2", "cv3"), 1):
        put_job(tp, at=now + i * 10)
        _, cv_sid = claim_and_start(tp, host="laptop", at=now + i * 10 + 1)
        settle_build(tp, "laptop", cv_sid, at=now + i * 10 + 5)
    until = cv_row()["until"]
    now = until + 60
    return until


def cv_row():
    return {b["name"]: b for b in json.loads(cli("health", "--json", *CTX)[1])["stores"]["fleet"]["breakers"]}["laptop|build:claude"]


def cv_sweep(lose=0, budget=60, **patches):
    """One sweep on laptop; another host's write moves the real ref just before each of the first LOSE pushes of a
    canary's round, the outbox's replay of one included, so the home itself refuses them."""
    real, left = q.Fleet.push, [lose]

    def push(self, commit, base, guard=None):
        said = subprocess.run(["git", "--git-dir=%s" % self.clone, "log", "-1", "--format=%B", commit], capture_output=True, text=True).stdout
        if left[0] > 0 and self.ref == q.REF and ("canary laptop|" in said or "outbox of laptop" in said):
            left[0] -= 1
            other = subprocess.run(QGIT + ["commit-tree", "-m", "another host %d" % left[0], q.REF + "^{tree}"],
                                   capture_output=True, text=True, check=True).stdout.strip()
            subprocess.run(QGIT + ["update-ref", q.REF, other], check=True)
        return real(self, commit, base, guard)
    with patch.object(q.Fleet, "push", push), patch.object(q, "CANARY_WRITE_BUDGET", budget), \
            patch.object(q.random, "uniform", lambda a, b: 0.01):
        for name, fn in patches.items():
            setattr(q, name, fn)
        rc, out, err = cli(*CV_SWEEP, host="laptop", DISPATCH_QUEUE_CANARY=str(cv_bin), _INPROC="1")
    return rc, left[0], err


def cv_probes():
    return len(cv_said.read_text(encoding="utf-8").split())


def cv_kept():
    return [o for o in q.outbox_ops() if o.get("op") == "canary"]


cv_probe(0, "login answered")
cv_until = cv_open()
cv_rc, cv_left, cv_err = cv_sweep(lose=q.TRIES + 1)
ok(cv_rc == 0 and cv_left == 0 and cv_probes() == 1 and cv_row()["state"] == "half" and not cv_kept()
   and [e.get("result") for e in events("canary")] == ["passed"] and not events("canary-kept"),
   "canary-verdict-kept: a ref that moves under every push of a round: the verdict is written on the fresh ref, one probe (%s %s)"
   % (cv_row(), cv_err[-200:]))

cv_until = cv_open()
cv_probed = now
cv_sweep(lose=10 ** 6, budget=0)
cv_ops = cv_kept()
ok(cv_probes() == 1 and cv_row()["state"] == "canary" and len(cv_ops) == 1 and cv_ops[0]["at"] == cv_probed
   and len(events("canary-kept")) == 1 and "stale info" in events("canary-kept")[0]["why"],
   "  past its bound the verdict waits in the outbox with its probe's time, and the log says why (%s)" % events("canary-kept"))
ok(q.apply_all({}, cv_ops) == {} and cli("list", *CTX, host="laptop")[0] == 0, "  a reader that lays the outbox over the queue passes a verdict by")
now += 600
cv_sweep()
ok(cv_probes() == 1 and cv_row()["state"] == "half" and not cv_kept()
   and [(e.get("result"), e.get("replayed")) for e in events("canary")] == [("passed", True)],
   "  the next sweep writes the kept verdict with no second probe (%s)" % events("canary"))

cv_until = cv_open()
cv_sweep(lose=10 ** 6, budget=0)
now += 600
cv_sweep(lose=10 ** 6, budget=0)
ok(cv_probes() == 1 and len(cv_kept()) == 1, "  still unwritten at the next sweep: one verdict waits, and no second probe is spent")
now += q.CANARY_FRESH
cv_sweep()
ok(cv_probes() == 2 and len(events("canary-dropped")) == 1 and cv_row()["state"] == "half" and not cv_kept(),
   "  a kept verdict past its hour is dropped, said, and probed again (%s)" % events("canary-dropped"))

# a moves log that does not read inside the write is no answer: the verdict stays, and holds no other op back
cv_until = cv_open()
put_job("cv-other")   # before the verdict is kept: an enqueue replays the outbox
cv_sweep(lose=10 ** 6, budget=0)
q.outbox_add({"op": "set", "key": "s7-repo--cv-other", "fields": {"note": "replayed"}, "cond": {}, "at": now})


def cv_torn(*a, **k):
    raise q.Torn("the log timed out")


q._FRESH.clear()
with patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(now)}), patch.object(q, "cached_ref_moves", cv_torn):
    q.flush(q.Fleet(URL))
    q.flush_canaries(q.Fleet(URL))
    q.canary_write(q.Fleet(URL), dict(cv_kept()[0]), "canary")
ok(len(cv_kept()) == 2 and [o.get("op") for o in q.outbox_ops()] == ["canary", "canary"] and not events("canary")
   and entry_of("cv-other").get("note") == "replayed",
   "  a verdict met by a moves log that does not read is kept, not answered `no canary owed` (%s)" % q.outbox_ops())
cv_sweep()
ok(cv_row()["state"] == "half" and not cv_kept() and [e.get("result") for e in events("canary")] == ["passed", "no canary owed"],
   "  …and is written once the log reads; a second copy changes nothing (%s)" % [e.get("result") for e in events("canary")])

# a home that failed the canary alone is no reason to skip the stores' pass
cv_until = cv_open()
cv_asked = []


def cv_down(ctx, h):
    q._DOWN[URL] = (q.time.monotonic(), "connection reset")


cv_saved = q.sweep_canaries, q.prefetch_prs
try:
    cv_sweep(sweep_canaries=cv_down, prefetch_prs=lambda *a, **k: cv_asked.append(1))
finally:
    q.sweep_canaries, q.prefetch_prs = cv_saved
ok(cv_asked and not events("sweep-unreachable"), "  a down mark the canary's own read left does not skip the stores' pass")

# landing-probe-read: one read of the home that fails costs an owed probe a second ask, never the whole sweep
def cv_unread_sweep(fail, mark=False, lose=0, budget=60, dark=False):
    """One sweep whose canaries' own fetches fail FAIL times, marking the home down as a real one that hung does; with
    MARK the home already reads down when they start, as after an earlier step of the pass. DARK: a DarkWake, or
    "between" for one that begins once the first ask has failed. How often they asked it."""
    real_fetch, real_canaries, asks, inside = q.Fleet.fetch, q.sweep_canaries, [], [False]

    def fetch(self, timeout=30, **kw):
        down = q._DOWN.get(self.down_key())
        if inside[0] and not (down and q.time.monotonic() - down[0] < q.DOWN_S):
            asks.append(1)
            if len(asks) <= fail:
                q._DOWN[self.down_key()] = (q.time.monotonic(), "timed out after 30 s")
                raise q.Unreachable("timed out after 30 s")
        return real_fetch(self, timeout, **kw)

    def canaries(ctx, h):
        inside[0] = True
        if mark:
            q._DOWN[URL] = (q.time.monotonic(), "timed out after 30 s")
        try:
            real_canaries(ctx, h)
        finally:
            inside[0] = False
    saved = q.sweep_canaries
    try:
        with patch.object(q.Fleet, "fetch", fetch), patch.object(q, "dark_wake", lambda: bool(asks) if dark == "between" else dark):
            cv_sweep(lose=lose, budget=budget, sweep_canaries=canaries)
    finally:
        q.sweep_canaries = saved
    return len(asks)


cv_probe(0, "login answered")
for cv_fail, cv_mark, cv_what in ((1, False, "a home whose first read hung"), (0, True, "a home an earlier step left marked down")):
    cv_until = cv_open()
    cv_asks = cv_unread_sweep(cv_fail, mark=cv_mark)
    ok(cv_row()["state"] == "half" and cv_probes() == 1 and cv_asks >= cv_fail + 1
       and [e.get("why") for e in events("canary-unread")] == ["timed out after 30 s"],
       "landing-probe-read: %s is asked again in the same sweep, and its owed probe runs (%s, %d, %s)"
       % (cv_what, cv_row()["state"], cv_asks, events("canary-unread")))

cv_until = cv_open()
cv_asks = cv_unread_sweep(10 ** 6)
ok(cv_asks == 2 and cv_probes() == 0 and cv_row()["state"] == "canary" and cv_row()["owed_since"] == cv_until
   and [(e.get("ask"), e.get("why")) for e in events("canary-unread")] == [(n, "timed out after 30 s") for n in (1, 2)]
   and not events("sweep-unreachable"),
   "  a home that stays down is asked twice, said each time, its breaker still owed, and the stores' pass goes on (%d %s)"
   % (cv_asks, events("canary-unread")))

cv_until = cv_open()
cv_sweep(lose=10 ** 6, budget=0)
now += 600
cv_asks = cv_unread_sweep(1, lose=10 ** 6, budget=0)
ok(cv_asks >= 2 and cv_probes() == 1 and len(cv_kept()) == 1 and cv_row()["state"] == "canary"
   and any("still unwritten" in e["why"] for e in events("canary-kept")),
   "  a second ask spends no second probe while a kept verdict is fresh (%d, %d, %s)"
   % (cv_asks, cv_probes(), events("canary-kept")))

cv_until = cv_open()
ok(cv_unread_sweep(0, dark=True) == 0 and cv_probes() == 0 and len(events("canary-skipped")) == 1,
   "  a DarkWake's sweep asks and probes nothing")

cv_until = cv_open()
cv_asks = cv_unread_sweep(1, dark="between")
ok(cv_asks == 1 and cv_probes() == 0 and cv_row()["state"] == "canary" and cv_row()["owed_since"] == cv_until
   and [e.get("ask") for e in events("canary-unread")] == [1] and len(events("canary-skipped")) == 1,
   "  a DarkWake that begins after the first ask failed: no second ask, no probe, the breaker still owed (%d %s)"
   % (cv_asks, events("canary-skipped")))

# two stores, one arm: a cool-down that ended after the first store's probe is probed for itself
cv_times, cv_wrote = iter(range(100, 200, 10)), []


class CvStore(q.Fleet):
    def __init__(self, name, until):
        self.name, self.until, self.retirements = name, until, {}

    def ob_files(self):
        return []

    def ob_ops(self):
        return []

    def fetch(self, timeout=30, **kw):
        return "0" * 40

    def read(self, sha, cached=False):
        return {}


def cv_blame(s, **k):
    st = qb.new_state()
    qb._h(st, "laptop", "build:claude").update(state="open", until=s.until)
    return st


cv_runs = []
with patch.object(q, "stores", lambda *a, **k: [CvStore("one", 50), CvStore("two", 50), CvStore("three", 125)]), \
        patch.object(q, "store_blame", cv_blame), patch.object(q, "cached_ref_moves", lambda *a: []), \
        patch.object(q, "now", lambda: next(cv_times)), patch.object(q, "dark_wake", lambda: False), \
        patch.object(q, "_run_canary_probe", lambda *a: cv_runs.append(1) or (True, "ok")), \
        patch.object(q, "canary_write", lambda s, op, why: cv_wrote.append((s.name, op["at"], s.until))):
    q.sweep_canaries(None, "laptop")
ok(len(cv_runs) == 2 and [w[0] for w in cv_wrote] == ["one", "two", "three"] and all(at >= until for _, at, until in cv_wrote),
   "  one probe serves the stores whose cool-down it is past, another the store it is not (%s)" % cv_wrote)

# landing-probe-read: a store that did not read waits for the others before its second ask
cv_seq = []


class CvMissed(CvStore):
    def down_key(self):
        return "cv-" + self.name

    def fetch(self, timeout=30, **kw):
        cv_seq.append("ask " + self.name)
        if self.name == "one" and cv_seq.count("ask one") == 1:
            raise q.Unreachable("timed out after 30 s")
        return "0" * 40


with patch.object(q, "stores", lambda *a, **k: [CvMissed("one", 50), CvMissed("two", 50)]), \
        patch.object(q, "store_blame", cv_blame), patch.object(q, "cached_ref_moves", lambda *a: []), \
        patch.object(q, "now", lambda: 100), patch.object(q, "dark_wake", lambda: False), \
        patch.object(q, "_clone_ready", lambda s: False), \
        patch.object(q, "_run_canary_probe", lambda *a: cv_seq.append("probe") or (True, "ok")), \
        patch.object(q, "canary_write", lambda s, op, why: cv_seq.append("write " + s.name)):
    q.sweep_canaries(None, "laptop")
ok(cv_seq == ["ask one", "ask two", "probe", "write two", "ask one", "write one"],
   "  the store that did not read is asked again after the others, and their probe serves it (%s)" % cv_seq)

# a failed verdict dropped because its store's home did not answer (the outage may have failed the probe) serves no other
# store: the one asked again after it is probed anew, and the dropping store's other breaker on the arm meets no probe
class CvDropped(CvMissed):
    contended = False

    def do(self, ops, why, defer=True, **kw):
        if self.name == "two":
            raise q.Unreachable("could not resolve host")
        cv_seq.append("write %s %s" % (self.name, ops[0]["ok"]))
        return ["passed"]


def cv_blame_drop(s, **k):
    st = cv_blame(s)
    if s.name == "two":
        qb._h(st, "laptop", "finish:claude").update(state="open", until=s.until)
    return st


for cv_second, cv_want in (((True, "ok"), "write one True"), ((False, "really down"), "write one False")):
    cv_seq, cv_said_events, cv_verdicts = [], [], iter([(False, "no network"), cv_second])
    with patch.object(q, "stores", lambda *a, **k: [CvDropped("one", 50), CvDropped("two", 50)]), \
            patch.object(q, "store_blame", cv_blame_drop), patch.object(q, "cached_ref_moves", lambda *a: []), \
            patch.object(q, "now", lambda: 100), patch.object(q, "dark_wake", lambda: False), \
            patch.object(q, "_clone_ready", lambda s: False), patch.object(q, "CANARY_WRITE_BUDGET", 0), \
            patch.object(q, "event", lambda kind, **kw: cv_said_events.append((kind, kw.get("store"), kw.get("breaker")))), \
            patch.object(q, "_run_canary_probe", lambda *a: cv_seq.append("probe") or next(cv_verdicts)):
        q.sweep_canaries(None, "laptop")
    ok(cv_seq == ["ask one", "ask two", "probe", "ask one", "probe", cv_want]
       and [x for x in cv_said_events if x[1] == "two"] == [("canary-unread", "two", "laptop|build:claude"),
                                                            ("canary-unread", "two", "laptop|finish:claude")],
       "  a failed verdict its own home could not be told is written to no other store (%s %s)" % (cv_seq, cv_said_events))

# a full disk at the sweep's start: room is made before the canary gives up
cv_room, cv_wrote = [], []


class CvFull(CvStore):
    clone = T / "cv-clone"

    def fetch(self, timeout=30, **kw):
        if not cv_room:
            raise q.Unreachable("no space left on device")
        return "0" * 40


with patch.object(q, "stores", lambda *a, **k: [CvFull("full", 50)]), patch.object(q, "store_blame", cv_blame), \
        patch.object(q, "cached_ref_moves", lambda *a: []), patch.object(q, "dark_wake", lambda: False), \
        patch.object(q, "_clone_ready", lambda s: True), patch.object(q, "_disk_low", lambda p: True), \
        patch.object(q, "_sweep_collect", lambda s: cv_room.append(1) or True), patch.object(q, "_lift_down", lambda s, early: None), \
        patch.object(q, "_run_canary_probe", lambda *a: (True, "ok")), patch.object(q, "canary_write", lambda s, op, why: cv_wrote.append(1)):
    q.sweep_canaries(None, "laptop")
ok(len(cv_room) == 1 and len(cv_wrote) == 1, "  on a full disk the canary makes room and is probed in the same pass")

# …and a collection git failed there is run again once the fetch mended the clone, its hold gone
cv_room, cv_wrote = [], []
with patch.object(q, "stores", lambda *a, **k: [CvFull("full", 50)]), patch.object(q, "store_blame", cv_blame), \
        patch.object(q, "cached_ref_moves", lambda *a: []), patch.object(q, "dark_wake", lambda: False), \
        patch.object(q, "_clone_ready", lambda s: True), patch.object(q, "_disk_low", lambda p: True), \
        patch.object(q, "_sweep_collect", lambda s: cv_room.append("early") or False), patch.object(q, "_lift_down", lambda s, early: None), \
        patch.object(q, "_sweep_recollect", lambda s: cv_room.append("again")), \
        patch.object(q, "_run_canary_probe", lambda *a: (True, "ok")), patch.object(q, "canary_write", lambda s, op, why: cv_wrote.append(1)):
    q.sweep_canaries(None, "laptop")
ok(cv_room == ["early", "again"] and len(cv_wrote) == 1, "  a collection that failed before the canary's fetch is run again after it (%s)" % cv_room)


# a disk that takes neither the write nor the outbox: each breaker is said by name, and the pass goes on
class CvNoRoom(CvStore):
    contended = False

    def do(self, ops, why, defer=True, **kw):
        raise q.Unreachable("could not write the entries")

    def ob_add(self, op):
        raise OSError(28, "No space left on device")


def cv_blame_two(s, **k):
    st = cv_blame(s)
    qb._h(st, "laptop", "finish:claude").update(state="open", until=s.until)
    return st


cv_said_events = []
with patch.object(q, "stores", lambda *a, **k: [CvNoRoom("full", 50)]), patch.object(q, "store_blame", cv_blame_two), \
        patch.object(q, "cached_ref_moves", lambda *a: []), patch.object(q, "dark_wake", lambda: False), \
        patch.object(q, "_run_canary_probe", lambda *a: (True, "ok")), \
        patch.object(q, "event", lambda kind, **kw: cv_said_events.append((kind, kw))):
    q.sweep_canaries(None, "laptop")
ok(sorted(kw.get("breaker", "") for kind, kw in cv_said_events if kind == "canary-unread" and "not kept" in kw.get("why", ""))
   == ["laptop|build:claude", "laptop|finish:claude"],
   "  a disk too full to keep a verdict names each breaker and stops no later one (%s)" % cv_said_events)


# kept verdicts cost a command's own flush no round, and a home that takes no write costs a replay one
class CvKept(CvStore):
    contended = False

    def __init__(self, name, folder):
        super().__init__(name, 50)
        self.folder, self.rounds = own(folder), 0
        self.folder.mkdir()
        for i, bk in enumerate(("build:claude", "finish:claude", "arm:claude")):
            (self.folder / ("%d.json" % i)).write_text(json.dumps(
                {"op": "canary", "breaker_host": "laptop", "breaker_kind": bk, "ok": True, "at": q.now(), "why": "ok"}), encoding="utf-8")

    def ob_files(self):
        return sorted(self.folder.glob("*.json"))

    def do(self, ops, why, defer=True, **kw):
        self.rounds += 1
        raise q.Unreachable("the push timed out")


cv_store = CvKept("hung", T / "cv-kept")
cv_flushed = q.flush(cv_store), cv_store.rounds
q.flush_canaries(cv_store)
ok(cv_flushed == ([], 0) and cv_store.rounds == 1 and len(cv_store.ob_files()) == 3,
   "  three kept verdicts cost a flush no write, and a replay the home refuses one (%s, %d)" % (cv_flushed, cv_store.rounds))



# the sweep's replay has the first write's minute, the poll's one round; a down home ends either at once
class CvBusy(CvKept):
    contended, lose = True, 0

    def do(self, ops, why, defer=True, **kw):
        self.rounds += 1
        if self.rounds <= self.lose:
            raise q.Unreachable("stale info")
        return ["passed"]


cv_store = CvBusy("busy", T / "cv-busy")
cv_store.lose = 4
with patch.object(q.random, "uniform", lambda a, b: 0.01):
    cv_polled = q.flush_canaries(cv_store), cv_store.rounds, len(cv_store.ob_files())
    cv_swept = len(q.flush_canaries(cv_store, 60)), cv_store.rounds, len(cv_store.ob_files())
ok(cv_polled == ([], 1, 3) and cv_swept == (3, 7, 0),
   "  a kept verdict the ref's writers beat again is retried by the sweep's replay, once by the poll's (%s %s)" % (cv_polled, cv_swept))


# an outage that stops the write may have failed the probe: a failed verdict is kept only when the home answered
class CvOutage(CvStore):
    def __init__(self, contended):
        super().__init__("outage", 50)
        self.contended, self.kept = contended, []

    def do(self, ops, why, defer=True, **kw):
        raise q.Unreachable("could not resolve host")

    def ob_add(self, op):
        self.kept.append(op["ok"])


cv_outages, cv_said_events = [], []
with patch.object(q, "CANARY_WRITE_BUDGET", 0), patch.object(q, "event", lambda kind, **kw: cv_said_events.append(kind)):
    for cv_cont, cv_ok in ((False, False), (False, True), (True, False)):
        cv_store = CvOutage(cv_cont)
        q.canary_write(cv_store, {"op": "canary", "breaker_host": "laptop", "breaker_kind": "build:claude", "ok": cv_ok,
                                  "at": q.now(), "why": "probe"}, "canary")
        cv_outages.append(cv_store.kept)
ok(cv_outages == [[], [True], [False]] and cv_said_events == ["canary-unread", "canary-kept", "canary-kept"],
   "  a failed verdict met by a down home is not kept, a passed one or a contended one is (%s %s)" % (cv_outages, cv_said_events))

# a host put on queue-mode writes while a verdict waits: its sweep writes a fresh one, and drops a stale one, said
for cv_age, cv_state, cv_kind in ((600, "half", "canary"), (q.CANARY_FRESH + 60, "canary", "canary-dropped")):
    cv_until = cv_open()
    cv_sweep(lose=10 ** 6, budget=0)
    now += cv_age
    cv_claims = q.claims_here
    try:
        cv_sweep(claims_here=lambda *a, **k: False)
    finally:
        q.claims_here = cv_claims
    ok(cv_row()["state"] == cv_state and not cv_kept() and len(events(cv_kind)) == 1 and cv_probes() == 1,
       "  a writes-only host's sweep settles a kept verdict %d s old: %s (%s)" % (cv_age, cv_kind, cv_row()))

cv_probe(3, "login failed")
cv_until = cv_open()
cv_probed = now
cv_sweep(lose=10 ** 6, budget=0)
now += 1800
cv_sweep()
cv_late = cv_row()
ok(cv_late["state"] == "open" and cv_late["trips"] == 2 and cv_late["until"] == cv_probed + 7200,
   "  a failed verdict written half an hour late cools down from its probe, not from its write (%s)" % cv_late)
cv_st = qb.new_state()
qb._h(cv_st, "laptop", "build:claude").update(state="open", until=5000)
ok(qb.canary(cv_st, "laptop", "build:claude", True, 4000) == (False, "no canary owed"),
   "  a kept verdict from before the breaker's last trip changes nothing")

cv_probe(1, "claude-a: skipped, logged out")
cv_until = cv_open()
cv_sweep()
cv_unread = events("canary-unread")
ok(len(cv_unread) == 1 and cv_unread[0].get("breaker") == "laptop|build:claude" and cv_unread[0].get("why") == "claude-a: skipped, logged out"
   and cv_row()["state"] == "canary",
   "  a probe with no verdict leaves one event with its reason (%s)" % cv_unread)
cv_txt = cli("health", *CTX)[1]
ok(cv_row()["owed_since"] == cv_until and cv_row()["until"] == 0
   and "laptop|build:claude: canary (probe owed since %s, trips 1)" % q.time.strftime("%Y-%m-%d %H:%M UTC", q.time.gmtime(cv_until)) in cv_txt,
   "  health says since when a canary is owed (%s)" % [x for x in cv_txt.splitlines() if "canary" in x])

# a pass that dies among its stores: its canary was written before them, and its end is in the log
cv_probe(0, "login answered")
cv_until = cv_open()


def cv_dies(*a, **k):
    raise ValueError("a store's step broke")


cv_saved = q.prefetch_prs
try:
    cv_died = cv_sweep(prefetch_prs=cv_dies)[0] != 0
except ValueError:
    cv_died = True
finally:
    q.prefetch_prs = cv_saved
ok(cv_died and cv_row()["state"] == "half" and cv_row()["owed_since"] == 0
   and [e.get("why") for e in events("sweep-died")] == ["ValueError: a store's step broke"],
   "  an owed canary goes before the stores' pass, and a pass that dies says so (%s)" % events("sweep-died"))
with patch.object(q, "only_here", lambda: (None, "wharf-runs/only does not read here")), patch.object(q, "stores", cv_dies):
    q.sweep_canaries(None, "laptop")
ok(events("canary-unread")[-1:] and events("canary-unread")[-1]["why"] == "wharf-runs/only does not read here",
   "  a host whose arms do not read says so, never nothing")
with patch.object(q, "features", lambda: types.SimpleNamespace(unreadable="not UTF-8", get=lambda h: None)), \
        patch.object(q, "stores", lambda *a, **k: []):
    q.sweep_canaries(None, "laptop")
ok(events("canary-unread")[-1]["why"] == "wharf-runs/features does not read: not UTF-8", "  …and so does one whose features line does not read")
cv_none = types.SimpleNamespace(stdout="", stderr="")
ok(q._last_line(cv_none) == "it said nothing" and q._last_line(types.SimpleNamespace(stdout="a\nb\n", stderr="c")) == "b",
   "  a probe's reason carries its last line")

# ---- Case H (breaker-trial-depart): a depart with a paired settle/finish-result/expire-reservation leaves the trial to it ----
print("breaker-trial-depart: replaced depart paired with settle/finish-result leaves half-open trial to its end word")


def btd_half(host="builder-a", ekind="build", arm="antigravity", trial_key="r--btd-trial", lease=6):
    """Moves that open (HOST, EKIND:ARM), pass its canary, and claim TRIAL_KEY on LEASE as the half-open trial."""
    bkind = qb.kind_of(ekind, arm)
    word = "finish-result" if ekind == "finish" else "settle"
    out, t = [], 10_000
    for i in range(1, 4):
        fk = "r--btd-fail-%d" % i
        out.append({"at": t, "move": "claim", "key": "fleet:" + fk, "claimed_by": host, "n": 1, "kind": ekind, "arm": arm})
        t += 10
        out.append({"at": t, "move": "word", "word": word, "key": "fleet:" + fk, "job_id": "j-" + fk, "lease": 1,
                    "outcome": "failed", "cls": "host", "code": "runner-died", "state": "queued",
                    "holder": host, "entry_kind": ekind, "arm": arm, "op_id": "btd-trip-%d" % i})
        t += 20
    t += qb.LIMITS["cool"] + 10
    out.append({"at": t, "move": "canary", "breaker_host": host, "breaker_kind": bkind, "ok": True})
    t += 10
    out.append({"at": t, "move": "claim", "key": "fleet:" + trial_key, "claimed_by": host, "n": lease, "kind": ekind, "arm": arm})
    return out, t + 20, bkind


btd_base, btd_t, btd_bk = btd_half()
btd_init = qb.fold_moves(btd_base)
ok(qb.breaker(btd_init, "builder-a", btd_bk, btd_t) == "half"
   and btd_init["health"]["builder-a|" + btd_bk]["trial"] == ["r--btd-trial", 6],
   "breaker-trial-depart setup: half-open row holds trial lease 6")

# 1) Trial ends `ended` with no class behind a replaced depart (no settle_follows): breaker closes, trips 0
btd_dep = {"at": btd_t, "move": "depart", "action": "replaced", "op": "settle", "key": "fleet:r--btd-trial",
           "id": "old-id", "next_id": "new-id", "job_id": "j-btd", "state": "running", "kind": "build", "op_id": "op-btd-ok"}
btd_end = {"at": btd_t, "move": "word", "word": "settle", "op": "settle", "key": "fleet:r--btd-trial",
           "id": "new-id", "job_id": "j-btd", "state": "queued", "was": "running", "outcome": "ended",
           "lease": 6, "holder": "builder-a", "entry_kind": "build", "arm": "antigravity", "op_id": "op-btd-ok"}
btd_st_ok = qb.fold_moves(btd_base + [btd_dep, btd_end], entries={"r--btd-trial": {"state": "queued", "lease_n": 6}}, now=btd_t + 10)
btd_row_ok = btd_st_ok["health"]["builder-a|" + btd_bk]
ok(qb.breaker(btd_st_ok, "builder-a", btd_bk, btd_t + 10) == "closed" and btd_row_ok["trips"] == 0 and btd_row_ok["trial"] is None,
   "  ended (no class) behind a replaced depart closes the half-open breaker with trips 0 (%s)" % btd_row_ok)

# 2) Same with a host-class failure: breaker reopens (trips 2, doubled cool-down, trial free)
btd_st_host = qb.fold_moves(btd_base + [
    dict(btd_dep, op_id="op-btd-host"),
    dict(btd_end, op_id="op-btd-host", outcome="failed", cls="host", code="runner-died"),
], entries={"r--btd-trial": {"state": "queued", "lease_n": 6}}, now=btd_t + 10)
btd_row_host = btd_st_host["health"]["builder-a|" + btd_bk]
ok(qb.breaker(btd_st_host, "builder-a", btd_bk, btd_t + 10) == "open" and btd_row_host["trips"] == 2
   and btd_row_host["until"] == btd_t + qb.LIMITS["cool"] * 2 and btd_row_host["canary"] is False and btd_row_host["trial"] is None,
   "  host-class failure behind a replaced depart reopens the half-open breaker (%s)" % btd_row_host)

# 3) Same with a wait-class end (a login's limit): stays half with the trial free
btd_st_wait = qb.fold_moves(btd_base + [
    dict(btd_dep, op_id="op-btd-wait"),
    dict(btd_end, op_id="op-btd-wait", outcome="failed", cls="wait", code="usage-limit"),
], entries={"r--btd-trial": {"state": "queued", "lease_n": 6}}, now=btd_t + 10)
btd_row_wait = btd_st_wait["health"]["builder-a|" + btd_bk]
ok(qb.breaker(btd_st_wait, "builder-a", btd_bk, btd_t + 10) == "half" and btd_row_wait["trips"] == 1 and btd_row_wait["trial"] is None,
   "  wait-class end behind a replaced depart leaves the breaker half with the trial free (%s)" % btd_row_wait)

# 4) Replaced depart paired with `finish-result` (good closes, host reopens) and `expire-reservation` (reopens)
btd_fbase, btd_ft, btd_fbk = btd_half(host="builder-f", ekind="finish", arm="claude", trial_key="r--btd-fin", lease=4)
btd_fdep = {"at": btd_ft, "move": "depart", "action": "replaced", "op": "finish-result", "key": "fleet:r--btd-fin",
            "id": "f-old", "next_id": "f-new", "job_id": "j-bfin", "state": "running", "kind": "finish", "op_id": "op-fr-ok"}
btd_fend = {"at": btd_ft, "move": "word", "word": "finish-result", "op": "finish-result", "key": "fleet:r--btd-fin",
            "id": "f-new", "job_id": "j-bfin", "state": "done", "was": "running", "outcome": "landed",
            "lease": 4, "holder": "builder-f", "entry_kind": "finish", "arm": "claude", "op_id": "op-fr-ok"}
btd_fst_ok = qb.fold_moves(btd_fbase + [btd_fdep, btd_fend], now=btd_ft + 10)
btd_fst_bad = qb.fold_moves(btd_fbase + [
    dict(btd_fdep, op_id="op-fr-bad"),
    dict(btd_fend, op_id="op-fr-bad", state="queued", outcome="failed", cls="host", code="never-started"),
], now=btd_ft + 10)
ok(qb.breaker(btd_fst_ok, "builder-f", btd_fbk, btd_ft + 10) == "closed"
   and btd_fst_ok["health"]["builder-f|" + btd_fbk]["trips"] == 0
   and qb.breaker(btd_fst_bad, "builder-f", btd_fbk, btd_ft + 10) == "open"
   and btd_fst_bad["health"]["builder-f|" + btd_fbk]["trips"] == 2,
   "  replaced depart paired with finish-result closes on landed and reopens on host failure")

btd_xr_st = qb.fold_moves(btd_base + [
    dict(btd_dep, op="expire-reservation", op_id="op-btd-xr"),
    {"at": btd_t, "move": "word", "word": "expire-reservation", "op": "expire-reservation", "key": "fleet:r--btd-trial",
     "id": "new-id", "job_id": "j-btd", "state": "queued", "was": "claimed", "outcome": "lost", "cls": "lost",
     "code": "reservation expired", "lease": 6, "holder": "builder-a", "entry_kind": "build", "arm": "antigravity",
     "op_id": "op-btd-xr"},
], now=btd_t + 10)
ok(qb.breaker(btd_xr_st, "builder-a", btd_bk, btd_t + 10) == "open"
   and btd_xr_st["health"]["builder-a|" + btd_bk]["trips"] == 2,
   "  replaced depart paired with expire-reservation reopens the half-open breaker")

# 5) Departures with no paired settle still free the trial (bare, different op_id, different key, empty op_id, or settle before depart)
for btd_label, btd_tail in (
    ("bare depart", [{"at": btd_t, "move": "depart", "action": "removed", "op": "remove", "key": "fleet:r--btd-trial", "op_id": "op-bare"}]),
    ("different op_id", [dict(btd_dep, op_id="op-one"), dict(btd_end, op_id="op-two")]),
    ("different key", [dict(btd_dep, op_id="op-key"), dict(btd_end, op_id="op-key", key="fleet:r--btd-other")]),
    ("missing op_id", [{k: v for k, v in btd_dep.items() if k != "op_id"}, {k: v for k, v in btd_end.items() if k != "op_id"}]),
    ("settle before depart", [dict(btd_end, op_id="op-rev", lease=5), dict(btd_dep, op_id="op-rev")]),
):
    st_u = qb.fold_moves(btd_base + btd_tail, now=btd_t + 10)
    row_u = st_u["health"]["builder-a|" + btd_bk]
    ok(qb.breaker(st_u, "builder-a", btd_bk, btd_t + 10) == "half" and row_u["trips"] == 1 and row_u["trial"] is None,
       "  unpaired depart (%s) still frees the trial and leaves the breaker half (%s)" % (btd_label, row_u))

# 6) A lease other than the trial's (or another key) behind a replaced depart moves nothing
for btd_o_out, btd_o_cls in (("ended", None), ("failed", "host"), ("failed", "wait")):
    st_o = qb.fold_moves(btd_base + [
        dict(btd_dep, op_id="op-other-lease"),
        dict(btd_end, op_id="op-other-lease", lease=5, outcome=btd_o_out, cls=btd_o_cls),
    ], entries={"r--btd-trial": {"state": "running", "lease_n": 6}}, now=btd_t + 10)
    row_o = st_o["health"]["builder-a|" + btd_bk]
    ok(qb.breaker(st_o, "builder-a", btd_bk, btd_t + 10) == "half" and row_o["trips"] == 1
       and row_o["trial"] == ["r--btd-trial", 6],
       "  other lease (5 vs trial 6, %s/%s) behind replaced depart moves nothing (%s)" % (btd_o_out, btd_o_cls, row_o))
st_ok_other = qb.fold_moves(btd_base + [
    dict(btd_dep, op_id="op-other-k", key="fleet:r--btd-other"),
    dict(btd_end, op_id="op-other-k", key="fleet:r--btd-other", lease=6),
], entries={"r--btd-trial": {"state": "running", "lease_n": 6}}, now=btd_t + 10)
ok(qb.breaker(st_ok_other, "builder-a", btd_bk, btd_t + 10) == "half"
   and st_ok_other["health"]["builder-a|" + btd_bk]["trial"] == ["r--btd-trial", 6],
   "  another key behind replaced depart leaves the trial untouched")

# 7) Live round (`_pre_settle_trial`, `_apply_round_settle`) and `fold_moves` agree on the exact same moves
def btd_live_vs_fold(mode, out, cls, code, want_state, want_trips):
    k = "r--btd-trial"
    base_moves, t0, bk = btd_half(trial_key=k, lease=6)
    lim = q.queue_limits()
    cur = {"id": "id-cur", "key": k, "job_id": "j-btd", "lease_n": 6, "step": 1, "step_since": 0,
           "history": [], "state": "claimed" if mode == "expire" else "running",
           "claimed_by": "builder-a", "running_on": "builder-a", "claimed_at": t0 - 2000,
           "session": "" if mode == "expire" else "s-btd-6", "kind": "build", "harness": "antigravity",
           "args": ["--harness", "antigravity"], "repo": "/nonexistent/r",
           "branch": "claude/builder-a/2027-01-01-btd", "queued_at": t0 - 2100}
    if mode in ("replace", "expire"):
        cur["replace"] = {"id": "id-rep", "key": k, "job_id": "j-btd", "kind": "build",
                          "harness": "antigravity", "args": ["--harness", "antigravity"],
                          "repo": "/nonexistent/r", "branch": "claude/builder-a/2027-01-01-btd", "needs": []}
    elif mode == "next":
        cur["next"] = {"id": "id-nxt", "kind": "build", "harness": "antigravity",
                       "args": ["--harness", "antigravity"], "needs": []}
    ents = {k: cur}
    live_state = qb.fold_moves(base_moves, entries=ents, lim=lim, now=t0)
    rb = {"store": types.SimpleNamespace(name="fleet"), "state": live_state, "entries": ents, "lim": lim,
          "retired": set(), "effects": qb.new_effects(), "extra_moves": [], "pending_trial": None}
    if mode == "expire":
        op = {"op": "expire-reservation", "key": k, "by": "builder-b", "at": t0, "ttl": 1800}
    else:
        op = q.settle_op(k, cur, {"id": "id-cur", "session": "s-btd-6"}, out, cls, code, "fix round end", t0)
    q.mark_ops([op], "session" if mode != "expire" else "sweep")
    raw_round = []
    old_h = q._HOST
    q._HOST = None
    q._ROUND_BLAME[0] = rb
    try:
        with patch.dict(os.environ, {"DISPATCH_HOST": "builder-a", "DISPATCH_QUEUE_NOW": str(t0)}, clear=False):
            res, _ = q.apply_changes(ents, [op], moves=raw_round)
            round_lines, _ = q.move_lines(raw_round, "settle", "fleet", {}, {}, ents)
    finally:
        q._ROUND_BLAME[0] = None
        q._HOST = old_h
    departs = [m for m in round_lines if m.get("move") == "depart"]
    words = [m for m in round_lines if m.get("word") in ("settle", "expire-reservation")]
    folded = qb.fold_moves(base_moves + round_lines, entries=ents, lim=lim, now=t0 + 10)
    bname = "builder-a|" + bk
    live_row, fold_row = live_state["health"][bname], folded["health"][bname]
    live_eff, fold_eff = qb.breaker(live_state, "builder-a", bk, t0 + 10), qb.breaker(folded, "builder-a", bk, t0 + 10)
    same = (live_eff == fold_eff == want_state and live_row["trips"] == fold_row["trips"] == want_trips
            and live_row["until"] == fold_row["until"] and live_row["canary"] == fold_row["canary"]
            and live_row["trial"] == fold_row["trial"] is None and live_row["ring"] == fold_row["ring"])
    ok(res and res[0][0] and len(departs) == 1 and departs[0].get("action") == "replaced"
       and not departs[0].get("settle_follows") and len(words) == 1
       and departs[0].get("op_id") == words[0].get("op_id") and same,
       "  live round and fold agree on %s (%s/%s -> %s, trips %d; live=%s fold=%s)"
       % (mode, out, cls, want_state, want_trips, (live_eff, live_row), (fold_eff, fold_row)))


for btd_args in (
    ("replace", "ended", None, "", "closed", 0),
    ("replace", "failed", "host", "runner-died", "open", 2),
    ("replace", "failed", "wait", "usage-limit", "half", 1),
    ("next", "ended", None, "", "closed", 0),
    ("expire", "lost", "lost", "reservation expired", "open", 2),
):
    btd_live_vs_fold(*btd_args)

# Clean up config keys written by this suite so following sections in test_queue.sh see a clean config dir
cfg_drop("wharf-runs/queue-repo", "wharf-runs/features", "helm/logbook-repo")
UNMARKED.extend(x for x in raw_moves() if x.get("actor") not in q.ACTORS or not x.get("op_id"))
ok(not UNMARKED, "S31: every line these cases wrote names its actor and its operation (%d without: %s)" % (len(UNMARKED), UNMARKED[:2]))
reset_store_refs = [subprocess.run(QGIT + ["update-ref", "-d", ref], capture_output=True) for ref in (q.REF, q.HOSTS_REF)]
for p in (q.qdir(), q.cache() / "queue-local", QL, q.logdir() / q.AUDIT_VERDICT, LOGBOOK_CALLS, REPO, ORIGIN):
    p = own(p)
    if p.is_dir():
        shutil.rmtree(p)
    elif p.exists():
        p.unlink()

if fails:
    print("%d S7 case(s) FAILED" % len(fails), file=sys.stderr)
    sys.exit(1)
print("S7 blame and bounds: all ok")

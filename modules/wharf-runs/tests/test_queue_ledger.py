#!/usr/bin/env python3
"""S2 of docs/queue-no-eat-2026-11-16.md: the reducer. apply_op learns `settle` and the states parked, landing and done;
a ledger entry carries its job id, step, lease number and history; a step's budget parks it; a put over a parked, live,
landing or done job follows the put rules; and an entry that is not done is never removed. ledger.py's transitions,
ported, asked of the real reducer; then the lease number through a write round and the moves log, `mine`'s job id, the
person's flag, and the switch (protocol_ready with S1's review note, ledger_ready).

Run by test_queue.sh, inside its scratch HOME, config dir, queue home and stand-in launchctl:
    python3 test_queue_ledger.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import argparse
import ast
import atexit
import copy
import importlib.machinery
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
B = Path(QB).parent
sys.dont_write_bytecode = True   # no __pycache__ beside bin/dispatch-queue (AGENTS.md: a tree scan meets it on CI)
q = importlib.machinery.SourceFileLoader("dq_ledger", QB).load_module()
# the repo as enqueue writes it (repo_word: the real path): a Mac's temp folder is /var, which resolves to /private/var,
# so an entry written with the unresolved path reads as another repo's, a clash (AGENTS.md: a repo path compared as a string)
REPO = Path(q.repo_word(T / "repo"))
QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
URL = str(T / "queue.git")
CTX = ["--cap", "3", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
SHA = "a" * 40
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    """P, only when it lies under this suite's T: no delete here reaches past it."""
    p = Path(p)
    assert str(p.resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return p


def reset():
    for ref in (q.REF, q.HOSTS_REF):
        subprocess.run(QGIT + ["update-ref", "-d", ref], capture_output=True)
    for p in (q.qdir(), q.logdir() / "queue.jsonl"):
        p = own(p)
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    q._FRESH.clear(); q._DOWN.clear()


def branch(topic):
    return "claude/laptop/2026-11-23-" + topic


def job(topic, **kw):
    """A ledger entry of TOPIC, as a put from S3's code writes it."""
    e = {"id": topic + "-put1", "key": "repo--" + topic, "repo": str(REPO), "branch": branch(topic), "topic": topic,
         "state": "queued", "priority": "normal", "queued_at": 100, "put_at": 100, "by": "sess-put", "from": "laptop",
         "attempts": 0, "session": "", "args": [], "env": {}, "needs": ["keep"],
         "job_id": "job-" + topic, "step": 1, "step_since": 0, "history": [], "lease_n": 0}
    e.update(kw)
    return e


def apply(entries, op):
    return q.apply_op(entries, op)


def claimed(topic, host="laptop", hw=0, **kw):
    """{key: entry}, the entry of TOPIC claimed by HOST and running (lease 1 above HW)."""
    E = {"repo--" + topic: job(topic, **kw)}
    k = "repo--" + topic
    r = apply(E, {"op": "claim", "key": k, "host": host, "at": 200, "job": "lab." + topic, "hw": hw})
    assert r == (True, "claimed"), r
    apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-run", "started": 210}})
    return E, k


def settle(E, k, host="laptop", n=None, jid=None, **kw):
    op = {"op": "settle", "key": k, "host": host, "n": E[k]["lease_n"] if n is None else n,
          "job_id": E[k]["job_id"] if jid is None else jid, "at": 300}
    op.update(kw)
    return apply(E, op)


print("  the ledger's states, read from today's words")
ok(q.ledger_state({"state": "relayed"}) == "parked", "relayed reads as parked, for its answer")
ok(q.ledger_state({"state": "ended", "outcome": "launched"}) == "landing", "ended, launched: landing")
ok(q.ledger_state({"state": "ended", "outcome": "cancelled"}) == "done", "ended, cancelled: done")
ok(q.ledger_state({"state": "ended", "outcome": "died"}) == "parked" and q.ledger_state({"state": "ended"}) == "parked",
   "ended by any other outcome, or none yet: parked")
ok(q.ledger_state({"state": "claimed"}) == "reserved" and q.ledger_state({"state": "waiting"}) == "running",
   "claimed is the reservation, waiting a run")
ok(q.park_of({"state": "relayed"}).get("wake") == "answer", "  a relayed build's park wakes on its answer")
ok(q.ledger(job("a")) and not q.ledger({"id": "x", "state": "queued"}) and not q.ledger({"job_id": ""}),
   "a ledger entry is one with a job id")

print("  a claim takes the key's next lease number, never below its high-water mark (R6, R7)")
E, k = claimed("l1", hw=4)
ok(E[k]["lease_n"] == 5 and E[k]["job"] == "lab.l1", "lease 5 above a high-water 4 (%s)" % E[k]["lease_n"])
E[k]["lease_n"] = 9
apply(E, {"op": "set", "key": k, "fields": {"state": "queued", "claimed_by": None, "running_on": None}})
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 220, "hw": 3})
ok(E[k]["lease_n"] == 10, "  a lower high-water number never lowers the entry's own (%s)" % E[k]["lease_n"])
L = {"repo--old": {"id": "o", "branch": branch("old"), "repo": str(REPO), "state": "queued"}}
apply(L, {"op": "claim", "key": "repo--old", "host": "laptop", "at": 1, "hw": 7})
ok("lease_n" not in L["repo--old"], "  an entry with no job id takes no lease number of its own (today's)")

print("  settle: the fence names the job, the lease and the holder (R7)")
E, k = claimed("l2")
before = copy.deepcopy(E[k])
ok(settle(E, k, n=2, outcome="failed", cls="host") == (False, "stale"), "an older lease number: stale")
ok(settle(E, k, jid="job-other", outcome="failed", cls="host") == (False, "stale"), "another job's id: stale")
ok(settle(E, k, host="buildbox", outcome="failed", cls="host") == (False, "stale"), "another host: stale")
op = {"op": "settle", "key": k, "host": "laptop", "n": 1, "outcome": "failed", "cls": "host", "at": 300}
ok(apply(E, op) == (False, "stale"), "no job id at all: stale (R7: every word names its job)")
ok(E[k] == before, "  a stale word changes nothing")
ok(apply({"x": {"id": "x", "state": "running", "running_on": "laptop"}},
         dict(op, key="x", job_id="j")) == (False, "not a ledger entry"), "  an entry with no job id takes no settle")

print("  built: only with its tip read back from origin (R4); its next step, its landing, or a park for a person")
E, k = claimed("l3")
ok(settle(E, k, outcome="built") == (False, "no proof"), "built with no proof: refused")
ok(settle(E, k, outcome="built", proof={"tip": SHA}) == (False, "no proof"), "  a tip not read back from origin: refused")
ok(settle(E, k, outcome="launched", proof={"head": SHA}) == (False, "no proof"), "launched with no pull request: refused")
E2, k2 = claimed("l3b")
apply(E2, {"op": "set", "key": k2, "fields": {"state": "claimed"}})
ok(settle(E2, k2, outcome="built", proof={"tip": SHA, "tip_on_origin": True}) == (False, "no run"),
   "built from a claim that never started: no run")
r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(r == (True, "parked") and (E[k]["park"]["cls"], E[k]["park"]["wake"]) == (q.LAND_CLS, q.LAND_WAKE) and E[k]["tip"] == SHA
   and not E[k].get("running_on"),
   "built with no next step and no landing named: its landing recorded for the lander's put (queue-root-cause S5: %s)" % (r,))
ok(E[k]["history"][-1]["outcome"] == "built" and E[k]["history"][-1]["n"] == 1, "  its attempt is in its history")
E, k = claimed("l4", args=["--note", "first"])
r = apply(E, {"op": "put", "key": k, "entry": job("l4", id="l4-put2", by="sess-run", args=["--note", "second"])})
ok(r == (True, "next recorded") and E[k]["state"] == "running" and E[k]["next"]["args"] == ["--note", "second"],
   "the holder's own --next over its running job: the job's next step, kept with its arguments (%s)" % (r,))
for _ in range(2):
    E[k]["history"].append({"i": len(E[k]["history"]), "cls": "host", "host": "x", "outcome": "failed"})
r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(r == (True, "queued") and E[k]["step"] == 2 and E[k]["args"] == ["--note", "second"] and "next" not in E[k]
   and E[k]["job_id"] == "job-l4" and not E[k].get("running_on") and not q.step_counted(E[k]),
   "built with its next step: step 2 queued in the same write, its arguments, the same job, a budget of its own (%s)" % (r,))
E, k = claimed("l5")
E[k].update(args=["--mode", "yolo", "--note", "x"], env={"DISPATCH_DEPTH": "1"}, after=[{"branch": branch("pre")}])
r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, finish={"by": "handed", "rule": "A"})
ok(r == (True, "queued") and E[k]["kind"] == "finish" and E[k]["tip"] == SHA and "finish-queue" in E[k]["needs"]
   and "keep" in E[k]["needs"], "built with its landing named (S4's): the finish queued in the same write")
ok(q.finish_bad(E[k]) is None and not E[k]["args"] and not E[k]["env"] and "after" not in E[k],
   "  a finish no flags, env or --after of the build's (finish_bad: %s)" % q.finish_bad(E[k]))
E, k = claimed("l5c", host="buildbox", pinned_why="its worktree holds what origin lacks")
E[k]["host"] = "buildbox"   # a held pin
apply(E, {"op": "put", "key": k, "entry": job("l5c", id="l5c-put2", by="sess-run", **{"from": "buildbox", "host": ""})})
for _ in range(3):
    E[k]["attempts"] = E[k].get("attempts", 0) + 1
E[k].update(last_refusal="a wait", login_requeues=1)
settle(E, k, host="buildbox", outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(not E[k].get("host") and not E[k].get("pinned_why") and E[k].get("prefer") == "buildbox" and E[k]["attempts"] == 0
   and "last_refusal" not in E[k] and "login_requeues" not in E[k],
   "  a held pin ends with the built proof: the next step prefers its host, with a fresh put's counters (%s)"
   % {f: E[k].get(f) for f in ("host", "pinned_why", "prefer", "attempts")})
E, k = claimed("l5d")
E[k]["attempts"] = 4
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, finish={"by": "handed", "rule": "A"})
ok(E[k]["attempts"] == 0, "  the landing made at a built settle starts at attempts 0 (no queue-stuck card for a run not run)")
E, k = claimed("l5e")
apply(E, {"op": "put", "key": k, "entry": job("l5e", id="l5e-put2", by="sess-run", args=["--note", "nxt"])})
settle(E, k, outcome="failed", cls="host")
apply(E, {"op": "put", "key": k, "entry": job("l5e", id="l5e-put3", by="sess-other")})
ok(E[k].get("next", {}).get("args") == ["--note", "nxt"], "  a recorded next step rides a re-put of the queued job")
apply(E, {"op": "claim", "key": k, "host": "buildbox", "at": 900, "hw": 0})
apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "s2"}})
settle(E, k, host="buildbox", outcome="asked")
apply(E, {"op": "put", "key": k, "entry": job("l5e", id="l5e-put4"), "wake": "answer"})
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 950, "hw": 0})
apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "s3"}})
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(E[k]["step"] == 2 and E[k]["args"] == ["--note", "nxt"], "  …and its park's wake put: the built settle takes it (%s)" % E[k].get("args"))
E, k = claimed("l5b", host="buildbox", pin_kind="typed", pin_why="a live system only there")
E[k]["host"] = "buildbox"   # its typed pin
apply(E, {"op": "put", "key": k, "entry": job("l5b", id="l5b-put2", by="sess-run", needs=[], **{"from": "buildbox"})})
settle(E, k, host="buildbox", outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(E[k]["step"] == 2 and E[k].get("host") == "buildbox" and E[k].get("pin_kind") == "typed" and "keep" in E[k]["needs"],
   "  its next step keeps the run's typed pin, and the keep need a non-ledger --next lacked (%s)"
   % {f: E[k].get(f) for f in ("host", "pin_kind", "needs")})

print("  pin demotion survives a ledger job's deferred put and settlement")
for deferred, state in (("next", "running"), ("replace", "claimed"), ("replace", "waiting"), ("replace", "running")):
    for demoted in (False, True):
        topic = "pin-%s-%s-%s" % (deferred, state, demoted)
        E, k = claimed(topic, pin_kind="typed", pin_why="legacy need")
        E[k].update(state=state, host="laptop")
        new = job(topic, id=topic + "-new", by="sess-run" if deferred == "next" else "owner",
                  job_id=E[k]["job_id"] if deferred == "next" else "replacement-" + topic,
                  host="", prefer="laptop", pin_kind="")
        put = {"op": "put", "key": k, "entry": new, "replace": deferred == "replace", "pin_demoted": demoted}
        r = apply(E, put)
        pending = E[k].get(deferred, {})
        ok(r == (True, deferred + " recorded") and E[k].get("host") == "laptop"
           and bool(pending.get("pin_demoted")) == demoted and "pin_demoted" not in E[k],
           "  %s %s, demoted=%s: recorded without changing the live pin (%s)" % (deferred, state, demoted, r))
        before = copy.deepcopy(E)
        ok(apply(E, put) == (False, deferred + " recorded") and E == before,
           "    its replay leaves the pending intent unchanged")
        E = json.loads(json.dumps(E))   # the deferred word must survive a queue write and read before settling
        if deferred == "next":
            r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
        else:
            r = settle(E, k, outcome="failed", cls="host")
        got = E[k]
        ok(r == (True, "queued" if deferred == "next" else "replaced") and got["state"] == "queued"
           and got.get("host") == ("" if demoted else "laptop")
           and got.get("pin_kind") == ("" if demoted else "typed")
           and got.get("pin_why") == (None if demoted else "legacy need")
           and (not demoted or got.get("prefer") == "laptop")
           and "pin_demoted" not in got and deferred not in got,
           "    settlement consumes demotion; unmarked puts keep the legacy pin (%s %s)" % (r, got.get("host")))

E, k = claimed("l6")
r = settle(E, k, outcome="launched", proof={"head": SHA, "pr": 7})
ok(r == (True, "landing") and E[k]["state"] == "landing" and E[k]["head"] == SHA and E[k]["pr"] == 7,
   "launched with its head and pull request: landing (%s)" % (r,))
E, k = claimed("l7")
ok(settle(E, k, outcome="asked", code="D2 open") == (True, "parked") and E[k]["park"]["wake"] == "answer",
   "asked: parked, waking on its answer")

print("  a failure's class (R3) and the step's budget (R12)")
E, k = claimed("f1")
r = settle(E, k, outcome="failed", cls="wait", until=900)
ok(r == (True, "queued") and E[k]["not_before"] == 900 and not q.step_counted(E[k]), "a wait: queued until its time, no budget spent")
E, k = claimed("f2")
r = settle(E, k, outcome="failed", cls="job", code="no brief")
ok(r == (True, "parked") and E[k]["park"]["cls"] == "job", "a job fault: parked (D3-B's remedy run is S11's)")
E, k = claimed("f3")
r = settle(E, k, outcome="failed", cls="some new word")
ok(r == (True, "queued") and E[k]["history"][-1]["cls"] == "unknown", "a class off the list reads as unknown (R3)")
ok(E[k]["refused_by"].get("laptop") == 300 and E[k]["not_before"] > 300, "  unknown: its host skipped, and a backoff")
E, k = claimed("f4")
settle(E, k, outcome="failed", cls="host", code="dirty worktree")
ok(E[k]["refused_until"]["laptop"] == 300 + q.SKIP and not E[k].get("not_before"), "a host fault skips its host the hour")
for i in range(2):
    apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 400 + i, "hw": 0})
    apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "s"}})
    settle(E, k, outcome="failed", cls="host", code="dirty worktree")
ok(E[k]["refused_until"]["laptop"] == 300 + 4 * q.SKIP, "  doubled per such end there (%s)" % E[k]["refused_until"])
E, k = claimed("f5", host="buildbox")
E[k]["host"] = "buildbox"
settle(E, k, host="buildbox", outcome="failed", cls="host")
ok("buildbox" not in (E[k].get("refused_by") or {}) and E[k]["not_before"] > 300, "  a pinned job's only host waits instead of skipping it")


def spend(E, k, cls, times, host="laptop"):
    r = None
    for i in range(times):
        apply(E, {"op": "claim", "key": k, "host": host, "at": 500 + i, "hw": 0})
        apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "s"}})
        r = settle(E, k, host=host, outcome="failed", cls=cls, code="c")
        E[k].pop("refused_by", None); E[k].pop("refused_until", None); E[k].pop("not_before", None)
        if r != (True, "queued"):
            break
    return r


def spend_on(E, k, cls, hosts, code="c"):
    """spend's road with each end on its own host of HOSTS, in turn (park-prevention S4's D3-B)."""
    r = None
    for i, h in enumerate(hosts):
        apply(E, {"op": "claim", "key": k, "host": h, "at": 500 + i, "hw": 0})
        apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "s"}})
        r = settle(E, k, host=h, outcome="failed", cls=cls, code=code)
        E[k].pop("refused_by", None); E[k].pop("refused_until", None); E[k].pop("not_before", None)
        if r != (True, "queued"):
            break
    return r


FIVE = ["host-%d" % i for i in range(5)]
E = {"repo--b1": job("b1")}
r = spend_on(E, "repo--b1", "host", FIVE)
ok(r == (True, "parked") and E["repo--b1"]["park"]["cls"] == "budget" and len(E["repo--b1"]["history"]) == 5,
   "five host faults of one step, on five hosts: parked, its budget spent (%s)" % (r,))

print("  park-prevention S4: a host-class end counts once per host (D3-B, R12); the hard cap of ten stands")
E = {"repo--hc1": job("hc1")}
r = spend(E, "repo--hc1", "host", 9)
ok(r == (True, "queued") and len(q.step_counted(E["repo--hc1"])) == 1 and len(q.step_failed(E["repo--hc1"])) == 9,
   "nine host faults on one host: one counted, nine toward the ceiling, still queued (%s)" % (r,))
r = spend(E, "repo--hc1", "host", 1)
ok(r == (True, "parked") and E["repo--hc1"]["park"]["cls"] == "budget",
   "  the tenth parks it at the hard cap (%s)" % (r,))
E = {"repo--hc2": job("hc2")}
spend(E, "repo--hc2", "host", 2)
for i in range(2):   # a lease lost on the same host (outcome lost: settle_class's `lost`)
    apply(E, {"op": "claim", "key": "repo--hc2", "host": "laptop", "at": 700 + i, "hw": 0})
    apply(E, {"op": "set", "key": "repo--hc2", "fields": {"state": "running", "session": "s"}})
    settle(E, "repo--hc2", outcome="lost")
    E["repo--hc2"].pop("refused_by", None); E["repo--hc2"].pop("refused_until", None); E["repo--hc2"].pop("not_before", None)
ok([x.get("cls") for x in q.step_failed(E["repo--hc2"])] == ["host", "host", "lost", "lost"],
   "  (the ends recorded: %s)" % [x.get("cls") for x in q.step_failed(E["repo--hc2"])])
ok(len(q.step_counted(E["repo--hc2"])) == 1 and len(q.step_failed(E["repo--hc2"])) == 4,
   "a host's lost ends and host ends count once together (%d counted)" % len(q.step_counted(E["repo--hc2"])))
spend(E, "repo--hc2", "host", 1, host="buildbox")
ok(len(q.step_counted(E["repo--hc2"])) == 2, "  another host's end counts again")
E = {"repo--hc3": job("hc3")}
r = spend(E, "repo--hc3", "unknown", 5)
ok(r == (True, "parked") and E["repo--hc3"]["park"]["cls"] == "budget",
   "unknown ends on one host still count each (it may be the job's): the fifth parks (%s)" % (r,))
E = {"repo--hc4": job("hc4", history=[{"i": j, "cls": "host", "host": "-", "outcome": "failed"} for j in range(3)]
                      + [{"i": 3, "cls": "lost", "host": "", "outcome": "failed"}])}
ok(len(q.step_counted(E["repo--hc4"])) == 4, "  an end naming no host counts each time (%d)" % len(q.step_counted(E["repo--hc4"])))
E = {"repo--hc5": job("hc5", history=[{"i": 0, "cls": "host", "host": "laptop", "outcome": "failed", "struck": True},
                                      {"i": 1, "cls": "host", "host": "laptop", "outcome": "failed"}])}
ok(len(q.step_counted(E["repo--hc5"])) == 1, "  a struck end never stands for its host: the next one there counts")
E = {"repo--hc6": job("hc6", history=[{"i": 0, "cls": "host", "host": "Laptop", "outcome": "failed"},
                                      {"i": 1, "cls": "lost", "host": "laptop", "outcome": "failed"}])}
ok(len(q.step_counted(E["repo--hc6"])) == 1, "  a host's two spellings are one host")
E = {"repo--b2": job("b2")}
ok(spend(E, "repo--b2", "arm", 20) == (True, "queued") and not q.step_counted(E["repo--b2"]),
   "twenty arm faults spend nothing, nor does any hard cap count them (R12)")
E = {"repo--b3": job("b3")}
ok(spend(E, "repo--b3", "unfinished", 3) == (True, "parked") and E["repo--b3"]["park"]["cls"] == "budget",
   "a third cut unfinished parks the step")
E = {"repo--b4": job("b4")}
spend(E, "repo--b4", "unfinished", 1)
ok(E["repo--b4"].get("continue") is True, "  one cut: queued to continue (S11)")
E = {"repo--b5": job("b5")}
spend(E, "repo--b5", "wait", 30)
ok(E["repo--b5"]["state"] == "queued", "thirty waits spend nothing")
E = {"repo--b7": job("b7")}
for j in range(60):
    k7 = "repo--b7"
    h7 = "host-%d" % (j // 8)   # each host fault on a host of its own: one host's repeats count once (S4)
    apply(E, {"op": "claim", "key": k7, "host": h7, "at": 600 + j, "hw": 0})
    apply(E, {"op": "set", "key": k7, "fields": {"state": "running", "session": "s"}})
    settle(E, k7, host=h7, outcome="failed", cls="host" if j % 8 == 0 else "arm", code="c")
    for f in ("refused_by", "refused_until", "not_before"):
        E[k7].pop(f, None)
    if E[k7]["state"] != "queued":
        break
ok(E["repo--b7"]["state"] == "parked" and len(E["repo--b7"]["history"]) <= q.HISTORY_KEEP,
   "arm faults between host faults never push the counted ones out of the trimmed history: it parks at five (%s, %d kept)"
   % (E["repo--b7"]["state"], len(E["repo--b7"]["history"])))
E = {"repo--b6": job("b6", history=[{"i": j, "cls": "host", "host": "x", "outcome": "failed"} for j in range(40)],
                    step_since=40)}
E["repo--b6"]["history"] = E["repo--b6"]["history"][-q.HISTORY_KEEP:]
ok(not q.step_counted(E["repo--b6"]) and q.next_i(E["repo--b6"]) == 40, "  a trimmed history keeps its numbering and its budget")

print("  park-prevention S4: a hand-back repeating its code on one tip backs off, then parks with its wake (R13)")
HB = {"wait": 600, "wait_max": 7200, "park": 5}


def finish_job(topic, **kw):
    return job(topic, **dict({"kind": "finish", "tip": SHA, "finish": {"by": "typed", "rule": "A"}}, **kw))


def hand_back(E, k, code, at, host="laptop", bounds=HB, **kw):
    """A claimed finish handed back unstarted, as dispatch-queue's refused verb settles one (_refused_settle_op)."""
    E[k].pop("not_before", None); E[k].pop("refused_by", None); E[k].pop("refused_until", None)
    r = apply(E, {"op": "claim", "key": k, "host": host, "at": at, "hw": 0})
    assert r == (True, "claimed"), r
    op = {"handback": dict(bounds) if isinstance(bounds, dict) else bounds} if bounds is not None else {}
    return settle(E, k, host=host, outcome="failed", cls="wait", code=code, at=at, **op, **kw)


E = {"repo--hb1": finish_job("hb1")}
k = "repo--hb1"
waits = []
for i in range(4):
    r = hand_back(E, k, "stuck-key", 1000 * (i + 1))
    waits.append((r[1], E[k]["refused_until"]["laptop"] - 1000 * (i + 1), E[k].get("not_before")))
ok(waits == [("queued", 600, None), ("queued", 1200, None), ("queued", 2400, None), ("queued", 4800, None)],
   "four hand-backs of one code on one tip from one host: queued, that host skipped, each skip doubled from ten "
   "minutes, no host else held (%s)" % waits)
ok(q.refusal_active(E[k], "laptop", 4100) and not q.refusal_active(E[k], "buildbox", 4100),
   "  the refusing host waits; another host, whose claim reads none of the causes, may take it at once")
ok(not q.step_counted(E[k]) and E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 4, "  no budget spent; the count on the entry")
r = hand_back(E, k, "stuck-key", 5000)
pk = E[k].get("park") or {}
ok(r == (True, "parked") and pk.get("cls") == q.HANDBACK_CLS and pk.get("code") == "stuck-key"
   and pk.get("wake") == "lander-reset" and pk.get("tip") == SHA and pk.get("by") == "laptop",
   "  the fifth parks it, class handback, with its code's wake and tip (%s %s)" % (r, pk))
ok("handed back 5 times" in pk.get("reason", "") and "lander key is reset" in pk.get("reason", "")
   and "waits for a run to end" not in pk.get("reason", "") and "refused for good" not in pk.get("reason", ""),
   "  its reason names the count and the wake, never the cap's waiting words nor `refused for good` (R14): %s"
   % pk.get("reason"))
ok(apply(E, {"op": "unpark", "key": k, "wake": "label-gone", "job_id": E[k]["job_id"], "at": 6000})[0] is False,
   "  another code's wake leaves it parked")
stale = dict(copy.deepcopy(E[k]["park"]), at=1)   # a copy of an earlier park, as a replay from the outbox carries
ok(apply(E, {"op": "unpark", "key": k, "wake": "lander-reset", "job_id": E[k]["job_id"], "at": 6000,
             "cond": {"id": E[k]["id"], "state": "parked", "park": stale}}) == (False, "moved"),
   "  a wake written for another park of the job moves nothing (round 2: the park is in its condition)")
r = apply(E, {"op": "unpark", "key": k, "wake": "lander-reset", "job_id": E[k]["job_id"], "at": 6000,
              "cond": {"id": E[k]["id"], "state": "parked", "park": copy.deepcopy(E[k]["park"])}, "keep_on": "laptop"})
ok(r == (True, "queued") and "handbacks" not in E[k] and "park" not in E[k] and not E[k].get("refused_by")
   and E[k].get("running_on") == "laptop",
   "  its own wake queues it again, its count afresh, held to the host whose sweep saw a run of it live (%s)" % (r,))
E[k].pop("running_on")
E2 = {"repo--hbd": finish_job("hbd", died_n=1)}
for i in range(5):
    hand_back(E2, "repo--hbd", "stuck-key", 1000 * (i + 1))
pk2 = copy.deepcopy(E2["repo--hbd"]["park"])
r2 = apply(E2, {"op": "unpark", "key": "repo--hbd", "wake": "lander-reset", "job_id": "job-hbd", "at": 6000,
                "cond": {"id": E2["repo--hbd"]["id"], "state": "parked", "park": pk2}})
ok(r2 == (True, "queued") and E2["repo--hbd"].get("died_n") == 1,
   "  a hand-back wake of a tip that died keeps its deaths counted, as a same-tip put does (fix round 2: %s %s)"
   % (r2, E2["repo--hbd"].get("died_n")))
r = hand_back(E, k, "stuck-key", 7000)
ok(r == (True, "queued") and E[k]["refused_until"]["laptop"] == 7600, "  a hand-back after the wake waits ten minutes again")

E = {"repo--hb1h": finish_job("hb1h")}
k = "repo--hb1h"
got = [hand_back(E, k, "tip-held", 10000 * (i + 1), host=("laptop", "buildbox")[i % 2])[1] for i in range(8)]
ok(got == ["queued"] * 8 and {h: v["n"] for h, v in E[k]["handbacks"]["tip-held"].items()} == {"laptop": 4, "buildbox": 4},
   "hand-backs from two hosts count per host: eight leave each at four, queued (%s)" % E[k]["handbacks"])
r = hand_back(E, k, "tip-held", 90000)
ok(r == (True, "queued") and E[k]["refused_until"]["laptop"] == 90000 + q.STEP_WAIT_MAX
   and not q.refusal_active(E[k], "buildbox", 90001),
   "  the fifth from one host holds that host off as long as any wait, never the fleet: a claimer's own stop record, "
   "and the putter's claim judges its own (the fix round: %s %s)" % (r, E[k].get("refused_until")))
E = {"repo--hb1p": finish_job("hb1p", host="laptop")}
k = "repo--hb1p"
got = [hand_back(E, k, "tip-held", 10000 * (i + 1))[1] for i in range(5)]
ok(got == ["queued"] * 4 + ["parked"] and E[k]["park"]["by"] == "laptop" and E[k]["park"]["wake"] == "tip-moved",
   "  an entry pinned to that host, which no other may run, parks at its fifth (%s)" % got)

E = {"repo--hb2": finish_job("hb2")}
k = "repo--hb2"
for i in range(4):
    hand_back(E, k, "tip-held", 1000 * (i + 1))
r = hand_back(E, k, "pr-held", 5000)
ok(r == (True, "queued") and E[k]["handbacks"]["pr-held"]["laptop"]["n"] == 1 and E[k]["refused_until"]["laptop"] == 5600,
   "another code counts apart: a pull request held after four tips held waits ten minutes (%s)" % (r,))
E[k]["tip"] = "b" * 40
r = hand_back(E, k, "tip-held", 6000)
ok(r == (True, "queued") and E[k]["handbacks"]["tip-held"]["laptop"]["n"] == 1,
   "  another tip starts a tip's code again (%s)" % E[k]["handbacks"]["tip-held"])
r = hand_back(E, k, "pr-held", 7000)
ok(r == (True, "queued") and E[k]["handbacks"]["pr-held"]["laptop"]["n"] == 2,
   "  a pull request's hold outlasts the tip: its count goes on (%s)" % E[k]["handbacks"]["pr-held"])
hand_back(E, k, "stuck-key", 7200)
E[k]["tip"] = "d" * 40
r = hand_back(E, k, "stuck-key", 7400)
ok(r == (True, "queued") and E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 2,
   "  and so does a stuck key, the branch's, which no tip clears (round 2: %s)" % E[k]["handbacks"]["stuck-key"])
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb2", id="hb2-put2", tip="c" * 40, queued_at=8000, put_at=8000,
                                                        finish={"by": "lander", "rule": "A"})})
ok(r == (True, "replaced") and sorted(E[k]["handbacks"]) == ["pr-held", "stuck-key"]
   and E[k]["handbacks"]["pr-held"]["laptop"]["n"] == 2,
   "  a landing put of another tip keeps the pull request's and the key's counts, drops the tip's (%s %s)"
   % (r, E[k].get("handbacks")))

E = {"repo--hb2e": finish_job("hb2e")}
k = "repo--hb2e"
for i in range(4):
    hand_back(E, k, "pr-held", 1000 * (i + 1))
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 5000, "hw": 0})
apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-run", "started": 5010}})
r = settle(E, k, outcome="failed", cls="arm", code="no-landing", at=6000, fields={"state": "ended"})
ok(E[k]["state"] == "ended" and "handbacks" not in E[k],
   "a run that started and ended ends the hand-backs before it (round 2: %s %s)" % (r, E[k].get("handbacks")))
E[k]["handbacks"] = {"pr-held": {"laptop": {"tip": SHA, "n": 4, "at": 4000}}}   # an older host's tombstone
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb2e", id="hb2e-put2", tip="c" * 40, queued_at=90000,
                                                        put_at=90000, finish={"by": "lander", "rule": "A"})})
ok(r[0] is True and "handbacks" not in E[k], "  and a put over a tombstone carries none (%s %s)" % (r, E[k].get("handbacks")))
r = hand_back(E, k, "pr-held", 95000)
ok(r == (True, "queued") and E[k]["handbacks"]["pr-held"]["laptop"]["n"] == 1,
   "  so the next episode's first hand-back is its first, never a park (%s)" % (r,))

E = {"repo--hb3": finish_job("hb3", host="laptop")}   # pinned: a tip held parks only there
k = "repo--hb3"
got = []
for i in range(9):
    hand_back(E, k, "tip-held", 100000 * (i + 1), bounds=dict(HB, park=10))
    got.append(E[k]["refused_until"]["laptop"] - 100000 * (i + 1))
ok(got[4:] == [7200] * 5 and E[k]["state"] == "queued", "the wait stops doubling at two hours (%s)" % got)
r = hand_back(E, k, "tip-held", 1000000, bounds=dict(HB, park=10))
ok(r == (True, "parked") and E[k]["park"]["wake"] == "tip-moved", "  and parks at a bound of ten, waking when the tip moves")

E = {"repo--hb4": finish_job("hb4")}
k = "repo--hb4"
for i in range(7):
    r = hand_back(E, k, "start-refused", 1000 * (i + 1), bounds=None)
ok(r == (True, "queued") and "handbacks" not in E[k] and not E[k].get("not_before") and not E[k].get("refused_until"),
   "this host's own state (start-refused, no bounds) is counted nowhere: today's wait (%s)" % (r,))
r = hand_back(E, k, "busy-landing", 9000)
ok(r == (True, "queued") and "handbacks" not in E[k], "  nor is a code off the hand-back list, bounds or not")
r = hand_back(E, k, "stuck-key", 10000, bounds="garbled")
ok(r == (True, "queued") and "handbacks" not in E[k], "  nor bounds that are no object (an old replay's)")
r = hand_back(E, k, "stuck-key", 11000, bounds={"wait": "x"})
ok(r == (True, "queued") and E[k]["refused_until"]["laptop"] == 11600, "  a bound off its shape reads as its default")

E = {"repo--hb5": finish_job("hb5")}
k = "repo--hb5"
for i in range(5):
    hand_back(E, k, "pr-held", 1000 * (i + 1))
ok(E[k]["state"] == "parked" and E[k]["park"]["wake"] == "hold-gone", "a pull request held five times: parked, until the hold goes")
lander_put = {"by": "lander", "rule": "A"}
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5", id="hb5-put2", queued_at=9000, put_at=9000, finish=lander_put)})
ok(r[0] is False and r[1].startswith("busy parked"), "  a landing put of the same tip is refused, busy parked (%s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5", id="hb5-put3", tip="c" * 40, queued_at=9100, put_at=9100,
                                                        finish=lander_put)})
ok(r[0] is False and r[1].startswith("busy parked"),
   "  and so is one of another tip: a pull request's hold outlasts the tip (%s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5", id="hb5-put4", queued_at=9200, put_at=9200,
                                                        finish={"by": "typed", "rule": "A"}, unattended=True)})
ok(r[0] is False, "  a typed put under an unattended caller is no person's (%s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5", id="hb5-put5", queued_at=9300, put_at=9300)})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and "handbacks" not in E[k] and not E[k].get("refused_by")
   and E[k]["job_id"] == "job-hb5",
   "  a person's typed landing of the same tip wakes it in hand: the same job, queued, no count, no skip (%s)" % (r,))

E = {"repo--hb5t": finish_job("hb5t", host="laptop")}
k = "repo--hb5t"
for i in range(5):
    hand_back(E, k, "tip-held", 1000 * (i + 1))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5t", id="hb5t-put2", tip="c" * 40, queued_at=9100,
                                                         put_at=9100, finish=lander_put)})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and E[k]["tip"] == "c" * 40 and "handbacks" not in E[k]
   and E[k]["job_id"] == "job-hb5t",
   "a tip held five times: a landing put of another tip is its wake in hand, the same job, queued, its count afresh (%s)"
   % (r,))
E = {"repo--hb5x": finish_job("hb5x", host="laptop")}
k = "repo--hb5x"
for i in range(5):
    hand_back(E, k, "tip-held", 1000 * (i + 1))
E[k]["expiries"] = 2
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5x", id="hb5x-put2", tip="c" * 40, queued_at=9100,
                                                         put_at=9100, finish=lander_put)})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and "expiries" not in E[k],
   "  the old tip's reservation expiries stay behind, as the queued road's fresh tip drops them (the landing review: "
   "%s %s)" % (r, E[k].get("expiries")))

class StubStore:
    """fire_started's store: its view and its write, applied to E as the queue's own reducer applies them."""
    def __init__(self, E):
        self.E = E

    def view(self):
        return self.E, None

    def do(self, ops, why, defer=True):
        return [apply(self.E, o)[1] for o in ops]


E = {"repo--hb2r": finish_job("hb2r")}
k = "repo--hb2r"
for i in range(4):
    hand_back(E, k, "pr-held", 1000 * (i + 1))
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 5000, "hw": 0})
r = q.fire_started(StubStore(E), k, {"running_on": "laptop", "claimed_by": "laptop", "recovery_cancel": None},
                   argparse.Namespace(session="sess-run", qid="fleet:" + k, label="", job_id=E[k]["job_id"],
                                      lease_n=E[k]["lease_n"]), "laptop")
ok(r == "running" and E[k]["state"] == "running" and "handbacks" not in E[k],
   "a run's started word ends the hand-backs before it (the narrow round: %s %s)" % (r, E[k].get("handbacks")))
r = apply(E, {"op": "requeue", "key": k, "host": "laptop", "at": 6000, "cond": {"id": E[k]["id"]}})
ok(r == (True, "requeued"), "  its run handed back by a lid or a sign-out (%s)" % (r,))
r = hand_back(E, k, "pr-held", 7000)
ok(r == (True, "queued") and E[k]["handbacks"]["pr-held"]["laptop"]["n"] == 1,
   "  so the next hand-back after a started run is its first, never a park (%s)" % (r,))

E = {"repo--hb2f": finish_job("hb2f")}
k = "repo--hb2f"
for i in range(3):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 4000, "hw": 0})
settle(E, k, outcome="failed", code="failed", at=4100, fields={"state": "ended"})
ok(E[k]["state"] == "ended" and E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 3,
   "a final refusal that never started keeps the count: its cause is unchanged (%s)" % E[k].get("handbacks"))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb2f", id="hb2f-put2", tip="c" * 40, queued_at=5000,
                                                        put_at=5000, finish={"by": "lander", "rule": "A"})})
r2 = hand_back(E, k, "stuck-key", 6000)
ok(r[0] is True and r2 == (True, "queued") and E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 4,
   "  and a put of another tip over it carries a stuck key's count on (%s %s)" % (r, E[k].get("handbacks")))

E = {"repo--hb2c": finish_job("hb2c")}
k = "repo--hb2c"
for i in range(3):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 4000, "hw": 0})
settle(E, k, outcome="failed", code="failed", at=4100, fields={"state": "ended", "outcome": "failed", "ended_at": 4100,
                                                                 "ran_on": "laptop"})
rc = apply(E, q.legacy_finish_op(k, E[k], 4100 + q.SWEEP, "laptop"))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb2c", id="hb2c-put2", tip="c" * 40, queued_at=5000,
                                                        put_at=5000, finish={"by": "lander", "rule": "A"})})
r2 = hand_back(E, k, "stuck-key", 6000)
ok(rc[0] is True and r == (True, "replaced") and r2 == (True, "queued")
   and E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 4,
   "  as does one over the park the sweep converts that tombstone to (S8's legacy_finish_op: %s %s %s %s)"
   % (rc, r, r2, E[k].get("handbacks")))

E = {"repo--hb5k": finish_job("hb5k")}
k = "repo--hb5k"
for i in range(5):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
ok(E[k]["state"] == "parked" and E[k]["park"]["wake"] == "lander-reset" and E[k]["park"]["by"] == "laptop",
   "a key stuck five times: parked, until the key is reset")
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5k", id="hb5k-put2", tip="c" * 40, queued_at=9100,
                                                         put_at=9100, finish=lander_put)})
ok(r[0] is False and r[1].startswith("busy parked"),
   "  a landing put of another tip from the stuck host leaves it: the key is the branch's (round 2: %s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5k", id="hb5k-put3", queued_at=9200, put_at=9200,
                                                         finish=lander_put, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and "handbacks" not in E[k] and E[k]["job_id"] == "job-hb5k",
   "  a landing put from another host wakes it: that host's claim reads its own store (%s)" % (r,))
ok(q.handback_put_wakes({"code": "stuck-key", "by": "-"}, {}, {"from": ""}) is False,
   "  a put naming no host wakes no stuck key")

E = {"repo--hb5p": finish_job("hb5p", host="laptop", pinned_why="commits origin lacks: 2")}
k = "repo--hb5p"
for i in range(5):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
ok(E[k]["state"] == "parked" and E[k].get("pinned_why"), "a held finish's stuck key parks it, its held pin kept")
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5p", id="hb5p-put2", queued_at=9200, put_at=9200,
                                                         finish=lander_put, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and E[k].get("host") == "laptop"
   and E[k].get("pinned_why") == "commits origin lacks: 2",
   "  a put that wakes it keeps the held pin, as the same put over the queued entry did: the park never drops held "
   "work (round 5: %s)" % ({f: E[k].get(f) for f in ("state", "host", "pinned_why")},))
E = {"repo--hb5q": finish_job("hb5q", host="laptop", pinned_why="answers wait in its worktree here")}
k = "repo--hb5q"
for i in range(5):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
r = apply(E, {"op": "put", "key": k, "person": True,
              "entry": finish_job("hb5q", id="hb5q-put2", queued_at=9200, put_at=9200, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and E[k].get("host") == "laptop"
   and E[k].get("pinned_why") == "answers wait in its worktree here" and "handbacks" not in E[k],
   "  a person's typed landing of the same tip from another host wakes it and keeps that pin too (round 10: %s %s)"
   % (r, {f: E[k].get(f) for f in ("state", "host", "pinned_why")}))

E = {"repo--hb5l": finish_job("hb5l")}
k = "repo--hb5l"
for i in range(5):
    E[k].pop("running_on", None)
    hand_back(E, k, "stuck-key", 1000 * (i + 1), keep_on="laptop")
ok(E[k]["state"] == "parked" and not E[k].get("running_on") and E[k]["park"].get("live_on") == "laptop",
   "a park set while a run of the branch is live on its host says so (round 11: %s)" % E[k].get("park"))
r = apply(E, {"op": "put", "key": k, "person": True,
              "entry": finish_job("hb5l", id="hb5l-put2", queued_at=9200, put_at=9200, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and E[k].get("running_on") == "laptop",
   "  a put from another host that wakes it keeps that hold, as the queued road did (%s %s)" % (r, E[k].get("running_on")))
r = apply(E, {"op": "claim", "key": k, "host": "buildbox", "at": 9300, "hw": 0})
ok(r[0] is False, "  so no other host starts the branch beside that run (%s)" % (r,))

E = {"repo--hb5t": finish_job("hb5t", host="laptop")}
k = "repo--hb5t"
for i in range(5):
    E[k].pop("running_on", None)
    hand_back(E, k, "tip-held", 1000 * (i + 1), keep_on="laptop")
ok(E[k]["state"] == "parked" and E[k]["park"].get("wake") == "tip-moved" and E[k]["park"].get("live_on") == "laptop",
   "a tip held five times on its pinned host, a run of the branch live there: parked to the tip's move, saying so "
   "(%s)" % E[k].get("park"))
r = apply(E, q.spent_op(k, E[k], "origin left its tip", 9000, q.PARKED))
ok(r == (True, "done") and E[k].get("running_on") == "laptop" and E[k].get("seen_at") == 5000,
   "  the sweep's tip-moved wake proves it superseded and keeps that host's hold, seen at the park (the fresh loop's "
   "round 1: %s %s)" % (r, {f: E[k].get(f) for f in ("state", "running_on", "seen_at")}))
D = copy.deepcopy(E)
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5t", id="hb5t-put2", tip="c" * 40, queued_at=9200,
                                                         put_at=9200, finish=lander_put, **{"from": "buildbox"})})
ok(r == (True, "queued") and E[k].get("running_on") == "laptop"
   and apply(E, {"op": "claim", "key": k, "host": "buildbox", "at": 9300, "hw": 0})[0] is False,
   "  so the new tip's put from another host is held there, and no other host starts the branch beside that run (%s %s)"
   % (r, E[k].get("running_on")))
r = apply(D, {"op": "put", "key": k, "entry": finish_job("hb5t", id="hb5t-put3", tip="c" * 40, queued_at=5000 + 21600,
                                                         put_at=5000 + 21600, finish=lander_put, **{"from": "buildbox"})})
ok(r == (True, "queued") and not D[k].get("running_on"),
   "  a put past retire's floor from that sighting is held nowhere: a host gone since holds no new job (%s %s)"
   % (r, D[k].get("running_on")))


def live_park(topic, code="pr-held"):
    """{key: entry}, KEY: a finish parked by five hand-backs of CODE from laptop while a run of its branch is live there."""
    E = {"repo--" + topic: finish_job(topic)}
    for i in range(5):
        E["repo--" + topic].pop("running_on", None)
        hand_back(E, "repo--" + topic, code, 1000 * (i + 1), keep_on="laptop")
    assert E["repo--" + topic]["park"].get("live_on") == "laptop", E["repo--" + topic].get("park")
    return E, "repo--" + topic


E, k = live_park("hb5r")
rets = {}
r = q.fleet_changes(E, [{"op": "retire", "host": "laptop", "record": {"retired": True, "at": 6000, "who": "t",
                                                                       "why": "decommissioned", "from": "buildbox"}}], rets)[0]
ok(r == [(True, "retired")] and E[k]["state"] == "parked" and "live_on" not in E[k]["park"],
   "a hand-back park held to a host that retires: the hold goes, as a done job's does (the fresh loop's round 2: %s %s)"
   % (r, E[k].get("park")))
r = q.fleet_changes(E, [{"op": "put", "key": k, "person": True,
                         "entry": finish_job("hb5r", id="hb5r-put2", queued_at=9000, put_at=9000, **{"from": "buildbox"})}], rets)[0]
held = E[k].get("running_on")
r2 = q.fleet_changes(E, [{"op": "claim", "key": k, "host": "buildbox", "at": 9100, "hw": 0}], rets)[0]
ok(r == [(True, "replaced")] and not held and r2 == [(True, "claimed")],
   "  so a put that wakes it later is held nowhere, and another host claims it (%s %s %s)" % (r, held, r2))

E, k = live_park("hb5c")
r = apply(E, {"op": "cancel", "key": k, "person": True, "by": "sess-person", "at": 6000})
ok(r == (True, "done") and E[k].get("running_on") == "laptop" and E[k].get("seen_at") == 5000,
   "a person's cancel of a hand-back park keeps that host's hold, seen at the park, as prove does (%s %s)"
   % (r, {f: E[k].get(f) for f in ("running_on", "seen_at")}))
r = apply(E, {"op": "put", "key": k, "person": True,
              "entry": finish_job("hb5c", id="hb5c-put2", queued_at=9000, put_at=9000, **{"from": "buildbox"})})
ok(r == (True, "queued") and E[k].get("running_on") == "laptop"
   and apply(E, {"op": "claim", "key": k, "host": "buildbox", "at": 9100, "hw": 0})[0] is False,
   "  so the branch's next put is held there, and no other host starts it beside that run (%s %s)" % (r, E[k].get("running_on")))
E, k = live_park("hb5g")
ok(apply(E, {"op": "branch-gone", "key": k, "at": 6000}) == (False, "not idle") and E[k]["park"].get("live_on") == "laptop",
   "a hand-back park with a run of its branch live is no idle job for branch-gone, as a held queued entry is not")
gone_repo = T / "hb5g-repo"
(gone_repo / ".git").mkdir(parents=True, exist_ok=True)
with patch.object(q, "repo_path", return_value=gone_repo), \
        patch.object(q, "_sweep_landed_judge", return_value=("gone", "no proof", {})), \
        patch.object(q, "queued_branch_deletable", return_value=True), \
        patch.object(q, "park_spent", return_value=("superseded", "origin's branch is gone")):
    op = q.landing_sweep_op(k, E[k], 6000, "laptop")
    ok(op is None, "  so the sweep proposes no branch-gone while it holds a live host: that host frees it first (fix round 2: %s)"
       % (op,))
    apply(E, q.park_free_op(k, E[k], str(gone_repo), "laptop", 6000, "fleet:" + k))
    op = q.landing_sweep_op(k, E[k], 6600, "laptop")
    ok(op and apply(E, op) == (True, "parked") and E[k]["park"]["code"] == "branch-gone",
       "  and once its dead run's hold is freed, the next pass parks it branch-gone (%s)" % (E[k].get("park"),))
E, k = live_park("hb5q")
floor = q.queue_limit("wharf-runs/retire-floor")
ok(q.queue_seen(E, "laptop", 5000 + 60) and not q.queue_seen(E, "buildbox", 5000 + 60)
   and not q.queue_seen(E, "laptop", 5000 + floor + 1),
   "retire's guard counts a hand-back park's live host within its floor, as it counted the queued running_on (fix round 2)")
E, k = live_park("hb5f")
r = apply(E, {"op": "put", "key": k, "person": True, "entry": finish_job("hb5f", id="hb5f-put2", queued_at=5000 + 21600,
                                                                       put_at=5000 + 21600, **{"from": "buildbox"})})
ok(r == (True, "replaced") and not E[k].get("running_on"),
   "a put waking a hand-back park past retire's floor from its sighting is held nowhere, as done_hold judges (%s %s)"
   % (r, E[k].get("running_on")))
E, k = live_park("hb5s")
r = apply(E, {"op": "put", "key": k, "person": True,
              "entry": finish_job("hb5s", id="hb5s-put2", queued_at=9000, put_at=9000, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k].get("running_on") == "laptop" and E[k].get("seen_at") == 5000,
   "  within it, the woken entry is held there with that sighting, which the silent check and done_hold read (%s %s)"
   % (r, {f: E[k].get(f) for f in ("running_on", "seen_at")}))

def sighted(E, k, at):
    """The park's host's sweep sighting its live run at AT, as _sweep writes it (the fresh loop, round 3)."""
    return apply(E, {"op": "set", "key": k, "fields": {"seen_at": at},
                     "cond": {"id": E[k]["id"], "state": "parked", "park": copy.deepcopy(E[k]["park"])}})


E, k = live_park("hb5w")
ok(sighted(E, k, 26000)[0] is True and E[k]["state"] == "parked" and E[k]["park"].get("live_on") == "laptop",
   "a hand-back park's host sights its live run each pass, the park itself unchanged (the fresh loop's round 3)")
r = apply(E, {"op": "put", "key": k, "person": True, "entry": finish_job("hb5w", id="hb5w-put2", queued_at=27200,
                                                                       put_at=27200, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k].get("running_on") == "laptop" and E[k].get("seen_at") == 26000
   and apply(copy.deepcopy(E), {"op": "claim", "key": k, "host": "buildbox", "at": 27300, "hw": 0})[0] is False,
   "  so a put past retire's floor from the park, within it from the last sighting, keeps the branch there (%s %s)"
   % (r, {f: E[k].get(f) for f in ("running_on", "seen_at")}))
E, k = live_park("hb5x")
sighted(E, k, 26000)
r = apply(E, {"op": "cancel", "key": k, "person": True, "by": "sess-person", "at": 27140})
r2 = apply(E, {"op": "put", "key": k, "person": True, "entry": finish_job("hb5x", id="hb5x-put2", queued_at=27200,
                                                                        put_at=27200, **{"from": "buildbox"})})
ok(r == (True, "done") and r2[0] is True and E[k].get("running_on") == "laptop",
   "  and a cancel then a put alike: the done job carries the last sighting (%s %s %s)" % (r, r2, E[k].get("running_on")))

E, k = live_park("hb5b")
r = apply(E, {"op": "put", "key": k, "person": True, "entry": job("hb5b", id="hb5b-put2", queued_at=6000, put_at=6000,
                                                                **{"from": "buildbox"})})
ok(r[0] is True and E[k].get("kind") != "finish" and E[k].get("running_on") == "laptop"
   and apply(copy.deepcopy(E), {"op": "claim", "key": k, "host": "buildbox", "at": 6100, "hw": 0})[0] is False,
   "a person's build put over a hand-back landing park keeps the branch on the host its run is live on, as over the "
   "queued finish (the fresh loop's round 3: %s %s)" % (r, E[k].get("running_on")))

E, k = live_park("hb5t")
rets = {}
q.fleet_changes(E, [{"op": "retire", "host": "laptop", "record": {"retired": True, "at": 6000, "who": "t",
                                                                   "why": "decommissioned", "from": "buildbox"}}], rets)
r = q.fleet_changes(E, [{"op": "set", "key": k, "fields": {"park": dict(E[k]["park"], live_on="laptop", live_at=6100)},
                         "cond": {"id": E[k]["id"], "state": "parked", "park": copy.deepcopy(E[k]["park"])}}], rets)[0]
ok(r == [(False, "retired host holds its branch")] and "live_on" not in E[k]["park"],
   "a retired host's late started word sets no park's live host, as it sets no queued entry's running_on (%s)" % r)
r = q.fleet_changes(E, [{"op": "land", "key": k, "host": "laptop", "live_here": True, "at": 6200}], rets)[0]
ok(r == [(False, "retired host holds its branch")], "nor does the lander's put from there beside a live run (%s)" % r)

E, k = live_park("hb5p", code="stuck-key")
HELD_WHY = "its worktree here holds 2 commits origin lacks"
with patch.object(q, "held_here", lambda repo, br, **kw: HELD_WHY):
    r = apply(E, q.park_free_op(k, E[k], str(REPO), "laptop", 6000, "fleet:" + k))
ok(r[0] is True and E[k]["state"] == "parked" and "live_on" not in E[k]["park"] and E[k].get("host") == "laptop"
   and E[k].get("pinned_why") == HELD_WHY,
   "a hand-back park freed where its run ended with work origin lacks pins the step there, as a queued entry's free "
   "does (the fresh loop's round 3: %s %s)" % (r, {f: E[k].get(f) for f in ("host", "pinned_why")}))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5p", id="hb5p-put2", queued_at=9000, put_at=9000,
                                                         finish=lander_put, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k].get("host") == "laptop" and q.claimable(E[k], "buildbox", 9100),
   "  and the landing put that wakes it keeps the pin: buildbox may not claim it (%s %s)"
   % (r, q.claimable(E[k], "buildbox", 9100)))

E = {"repo--hb5n": finish_job("hb5n")}
k = "repo--hb5n"
for i in range(5):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5n", id="hb5n-put2", queued_at=9000, put_at=9000,
                                                         finish=lander_put, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k]["queued_at"] == 100 and E[k]["priority"] == "normal",
   "a landing put that wakes a hand-back park keeps the finish's place, as over the queued entry (the fresh loop's "
   "round 2: %s %s)" % (r, E[k]["queued_at"]))
E = {"repo--hb5h": finish_job("hb5h", priority="force")}
k = "repo--hb5h"
for i in range(5):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
D = copy.deepcopy(E)
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb5h", id="hb5h-put2", queued_at=9000, put_at=9000, priority="high",
                                                         finish=lander_put, **{"from": "buildbox"})})
ok(r == (True, "replaced") and E[k]["priority"] == "force" and E[k]["queued_at"] == 100,
   "  and its better rank over a put naming a lower one (%s %s)" % (r, E[k]["priority"]))
r = apply(D, {"op": "put", "key": k, "replace": True, "person": True,
              "entry": finish_job("hb5h", id="hb5h-put3", queued_at=9000, put_at=9000, priority="high", **{"from": "buildbox"})})
ok(r[0] is True and D[k]["priority"] == "high" and D[k]["queued_at"] == 9000,
   "  a --replace is the caller's word over both (%s %s %s)" % (r, D[k]["priority"], D[k]["queued_at"]))

E = {"repo--hb5o": finish_job("hb5o")}
k = "repo--hb5o"
for i in range(4):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
apply(E, {"op": "claim", "key": k, "host": "buildbox", "at": 20000, "hw": 0})
# a host still on older code starts the run without dropping the count (its fire_started knows no `handbacks`)
apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-old", "started": 20010, "seen_at": 20010}})
ok(E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 4, "an older host's start leaves the count (its code knows none)")
r = apply(E, {"op": "requeue", "key": k, "host": "buildbox", "at": 20500})
ok(r[0] is True and E[k]["state"] == "queued", "  and a lid hands its run back (%s)" % (r,))
r = hand_back(E, k, "stuck-key", 21000)
ok(r == (True, "queued") and E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 1,
   "  the next hand-back counts afresh: a run started since the count, whatever code started it (round 6: %s %s)"
   % (r, E[k]["handbacks"]))
E[k]["history"].append({"i": 99, "host": "buildbox", "at": 22000, "end": 22500, "outcome": "failed", "cls": "host",
                        "session": "sess-old2"})
r = hand_back(E, k, "stuck-key", 23000)
ok(E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 1,
   "  a run another session settled after the count (its history row) starts it afresh too (%s)" % E[k]["handbacks"])
r = hand_back(E, k, "stuck-key", 24000)
ok(E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 2, "  hand-backs with no run between them still count on")

E = {"repo--hb5w": finish_job("hb5w")}
k = "repo--hb5w"
for i in range(4):
    hand_back(E, k, "pr-held", 1000 * (i + 1))
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 5000, "hw": 0})
r = settle(E, k, host="laptop", outcome="failed", cls="wait", code="pr-held", at=5000, handback=dict(HB),
           park_why="PR #12 is held already (relaunch at bbbbbbb, its session started)")
ok(r == (True, "parked") and (E[k].get("park") or {}).get("why", "").startswith("PR #12 is held already"),
   "a hand-back park keeps the refusal's scanned sentence, as every other park does (R6; round 5: %s)"
   % (E[k].get("park"),))

E = {"repo--hb7": finish_job("hb7")}
k = "repo--hb7"
for i in range(3):
    hand_back(E, k, "stuck-key", 1000 * (i + 1))
E[k]["refused_by"]["buildbox"] = 2500
E[k]["refused_until"]["buildbox"] = 99000
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb7", id="hb7-put2", queued_at=3100, put_at=3100, finish=lander_put)})
ok(r[0] is False and r[1].startswith("queued already") and E[k]["handbacks"]["stuck-key"]["laptop"]["n"] == 3,
   "a sweep's or lander's put of the same tip over a backing-off finish is in hand: its count and skips kept (%s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": finish_job("hb7", id="hb7-put3", queued_at=3200, put_at=3200)})
ok(r == (True, "replaced") and "handbacks" not in E[k] and "laptop" not in (E[k].get("refused_by") or {})
   and (E[k].get("refused_until") or {}).get("buildbox") == 99000,
   "  a person's typed landing drops the hand-backs and their skips, and only theirs (%s %s)"
   % (r, {f: E[k].get(f) for f in ("handbacks", "refused_by", "refused_until")}))
E = {"repo--hb6": job("hb6", state="parked", park={"reason": "r", "cls": "budget", "code": "c", "at": 1, "by": "x",
                                                  "wake": None}, kind="finish", tip=SHA)}
r = apply(E, {"op": "put", "key": "repo--hb6", "entry": job("hb6", id="hb6-put2", kind="finish", tip="c" * 40)})
ok(r[0] is False, "  a budget park takes no such wake: another tip's put is refused (%s)" % (r,))

with patch.object(q, "queue_limit", lambda key: {"wharf-runs/handback-wait": 600, "wharf-runs/handback-wait-max": 60,
                                                 "wharf-runs/handback-park": 5}[key]):
    got = q.handback_bounds()
ok(got == {"wait": 600, "wait_max": 600, "park": 5},
   "a most below the first wait reads as the first wait (round 2: %s)" % got)

print("  the put rules (R6): a parked job, a live one, a landing, a done one")
E, k = claimed("p1")
settle(E, k, outcome="failed", cls="job", code="no brief")
n0 = E[k]["lease_n"]
r = apply(E, {"op": "put", "key": k, "entry": job("p1", id="p1-put2", lease_n=0)})
ok(r[0] is False and r[1].startswith("busy parked:") and E[k]["state"] == "parked",
   "a plain re-put of a parked job: refused, said busy (%s)" % (r,))
ok(apply(E, {"op": "put", "key": k, "entry": job("p1", id="p1-put3"), "wake": "answer"})[0] is False,
   "  a wake that is not the park's own: refused")
r = apply(E, {"op": "put", "key": k, "entry": job("p1", id="p1-put4", args=["--note", "fixed"]), "person": True})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and "park" not in E[k] and E[k]["args"] == ["--note", "fixed"]
   and E[k]["job_id"] == "job-p1" and E[k]["lease_n"] == n0 and not q.step_counted(E[k]),
   "a person's put: the park cleared, the same job and lease number, its budget started again (%s)" % (r,))
E, k = claimed("p2")
settle(E, k, outcome="asked")
for _ in range(1):
    E[k]["history"].append({"i": 99, "cls": "host", "host": "x", "outcome": "failed"})
r = apply(E, {"op": "put", "key": k, "entry": job("p2", id="p2-put2"), "wake": "answer"})
ok(r == (True, "replaced") and E[k]["state"] == "queued" and len(q.step_counted(E[k])) == 1,
   "its own named wake clears the park and keeps the budget (%s)" % (r,))
E = {"repo--p3": job("p3", state="relayed", ran_on="laptop")}
ok(apply(E, {"op": "put", "key": "repo--p3", "entry": job("p3", id="p3-put2")})[1].startswith("busy parked"),
   "a relayed ledger build: parked for its answer, a plain put refused")
ok(apply(E, {"op": "put", "key": "repo--p3", "entry": job("p3", id="p3-put3"), "wake": "answer"}) == (True, "replaced"),
   "  its answer's wake starts it again")
E, k = claimed("p4")
settle(E, k, outcome="launched", proof={"head": SHA, "pr": 9})
ok(apply(E, {"op": "put", "key": k, "entry": job("p4", id="p4-put2"), "person": True})[1].startswith("busy landing"),
   "a landing: busy, a person's put included")
print("  built-park-landing: a build put never clears a built park; its landing does, a rebuild cancels first")
for code in ("land", "launch-declined"):
    E, k = claimed("bpl")
    extra = {} if code == "land" else {"code": code, "why": "no account may run it (claude-a: week 87%)"}
    settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, **extra)
    parked = copy.deepcopy(E[k])
    r = apply(E, {"op": "put", "key": k, "entry": job("bpl", id="bpl-p", args=["--account", "claude-a", "--force"]),
                  "person": True})
    ok(parked["state"] == "parked" and parked["park"]["code"] == code and r[0] is False
       and r[1].startswith(q.BUILT_BUSY + " — ") and "(a built park:" in r[1]
       and "`autofinish-run <its worktree> --by typed`" in r[1]
       and "dispatch %s --cancel" % branch("bpl") in r[1] and "dispatch %s --replace" % branch("bpl") in r[1] and E[k] == parked,
       "a person's build put over a %s park: refused with its landing and the rebuild's road, the park kept (%s)" % (code, r,))
    r = apply(E, {"op": "put", "key": k, "entry": job("bpl", id="bpl-q")})
    ok(r[0] is False and "(a built park:" in r[1] and E[k] == parked,
       "  a plain build put over it names the same roads, never `--person` (%s)" % (r,))
    bits = q.park_bits(q.park_of(E[k]), E[k])
    ok(any("autofinish-run" in b and "--cancel" in b for b in bits), "  the listing names them too (%s)" % bits)
    E2 = copy.deepcopy(E)
    r = apply(E2, {"op": "put", "key": k, "entry": job("bpl", id="bpl-f", kind=q.FINISH, tip=SHA, args=[],
                                                         finish={"by": "typed", "rule": "C"}), "person": True})
    ok(r == (True, "replaced") and E2[k]["kind"] == q.FINISH and E2[k]["state"] == "queued",
       "  a person's finish put still takes the built park: its landing (%s)" % (r,))
    E2 = copy.deepcopy(E)
    r = apply(E2, {"op": "put", "key": k, "entry": job("bpl", id="bpl-h", kind=q.FINISH, tip=SHA, args=[],
                                                         finish={"by": "handed", "rule": "C"}), "wake": "landed"})
    ok(r == (True, "replaced") and E2[k]["kind"] == q.FINISH, "  so does the landing's own put at its wake (%s)" % (r,))
    apply(E, {"op": "cancel", "key": k, "by": "owner", "person": True, "at": 400})
    r = apply(E, {"op": "put", "key": k, "entry": job("bpl", id="bpl-r", job_id="job-bpl2"), "person": True})
    ok(r == (True, "queued") and E[k]["state"] == "queued" and E[k]["job_id"] == "job-bpl2",
       "  a deliberate rebuild: --cancel, then the put, is a new job (%s)" % (r,))
E, k = claimed("bpk", args=["--account", "claude-a", "--login-pin", "--force"])
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, code="launch-declined", why="no account may run it")
r = apply(E, {"op": "put", "key": k, "entry": job("bpk", id="bpk-p"), "person": True})
ok(r[0] is False and "`autofinish-run <its worktree> --by typed --account claude-a --force`" in r[1],
   "  a build its entry forced onto a login: the landing's road names `--by typed --account L --force` (%s)" % (r,))
E, k = claimed("bpn", args=["--account", "claude-a", "--login-pin"])
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, code="launch-declined", why="no account may run it")
r = apply(E, {"op": "put", "key": k, "entry": job("bpn", id="bpn-p"), "person": True})
ok(r[0] is False and "`autofinish-run <its worktree> --by typed`" in r[1] and "--force`" not in r[1],
   "  a pin without --force names no login on the road (%s)" % (r,))
E, k = claimed("bpe")
apply(E, q.end_op(k, E[k], {"session": "sess-run"}))
ended = E[k].get("park", {})
ok(ended.get("code") == "land" and ended.get("reason") == q.LAND_ENDED and not q.built_park(E[k])
   and not any("autofinish-run" in b for b in q.park_bits(ended, E[k])),
   "  an end not yet settled parks `land` but proved nothing built: no built park, no landing road (%s)" % (ended,))
r = apply(E, {"op": "put", "key": k, "entry": job("bpe", id="bpe-p"), "person": True})
ok(r[0] is True, "  so a person's build put still takes it (test_queue_keeps' S3 case) (%s)" % (r,))
E, k = claimed("bpd")
apply(E, q.end_op(k, E[k], {"session": "sess-run"}))
r = apply(E, q.launch_declined_op(k, E[k], "sess-run", "its last reply could not be read (session sess-run)", "launch-declined"))
ok(r[0] is True and E[k]["park"].get("code") == "launch-declined" and not q.built_park(E[k]),
   "  an unsettled end its landing judge reclassified `launch-declined` still proved nothing built: no built park (%s)"
   % (E[k].get("park"),))
r = apply(E, {"op": "put", "key": k, "entry": job("bpd", id="bpd-p"), "person": True})
ok(r[0] is True, "  so a person's build put still takes it, the last attempt's outcome `ended`, never the reason (%s)" % (r,))
print("  built-park-landing: a landing declined because the build's own review left findings open resumes the build")
for road in ("settle", "reclass"):
    E, k = claimed("bpr")
    if road == "settle":
        settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, code="launch-declined",
               why="build-review: the loop was stopped at its cap with findings open", fixable=True)
    else:
        settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
        r = apply(E, q.launch_declined_op(k, E[k], "sess-run", "build-review: the loop was held with findings open",
                                          "launch-declined", fixable=True))
        assert r[0] is True, r
    pk = E[k].get("park") or {}
    ok(pk.get("code") == "launch-declined" and pk.get("fixable") is True and not q.built_park(E[k])
       and not any("autofinish-run" in b for b in q.park_bits(pk, E[k])),
       "  %s road: a review-gate decline parks `launch-declined`, marked fixable: no built park, no landing road (%s)"
       % (road, pk))
    r = apply(E, {"op": "put", "key": k, "entry": job("bpr", id="bpr-p"), "person": True})
    ok(r == (True, "replaced") and E[k]["state"] == "queued" and E[k].get("kind") != q.FINISH,
       "  %s road: a person's build put resumes the build there (the fix round), as before this branch (%s)" % (road, r))
print("  built-park-landing: a build forced onto a login hands its landing that login (finish.login, the entry's account)")
fin_l = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "login": "claude-a"}
E, k = claimed("bpf", account="claude-a")
r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, finish=fin_l, finish_meta={"account": "claude-a"})
ok(r == (True, "queued") and E[k]["kind"] == q.FINISH and E[k].get("account") == "claude-a"
   and E[k]["finish"].get("login") == "claude-a" and q.finish_bad(E[k]) is None,
   "  the built settle's landing carries the forced login, and its account keeps the claim where that login is (%s)" % (r,))
E, k = claimed("bpg", account="claude-a")
r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, finish=fin_l)
ok(r == (True, "parked") and E[k].get("kind") != q.FINISH and "finish.login" in E[k]["park"]["reason"],
   "  a finish.login the landing's own account does not name is refused: parked built, said (%s)" % (r,))
for bad in ("auto", "bound", "a b", 7):
    ok(q.finish_bad(dict(job("bph", kind=q.FINISH, tip=SHA, account=bad), finish=dict(fin_l, login=bad))) is not None,
       "  finish.login %r is no login label: refused" % (bad,))
print("  relaunch-forced-pin: a build's attended force vouches for its landing's login, that login alone")
forced_args = ["--account", "claude-a", "--login-pin", "--force"]
E, k = claimed("bpv", account="claude-a", args=forced_args, force_attended=True)
r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, finish=fin_l, finish_meta={"account": "claude-a"})
ok(r == (True, "queued") and E[k].get("force_attended") is True and q.force_vouched(E[k], "claude-a")
   and not q.force_vouched(E[k], "claude-b"),
   "  its landing keeps the vouch for the very login the build was forced onto (%s)" % (r,))
E, k = claimed("bpw", account="claude-a", args=forced_args, force_attended=True)
r = settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, finish=dict(fin_l, login="claude-b"),
           finish_meta={"account": "claude-b"})
ok(r == (True, "queued") and "force_attended" not in E[k] and not q.force_vouched(E[k], "claude-b"),
   "  a landing naming another login than the build's force: no vouch rides on (%s)" % (r,))
for cur, why in ((job("bpx", args=forced_args), "a force no attended put made"),
                 (job("bpx", args=forced_args, force_attended="yes"), "a vouch that is no true"),
                 (dict(job("bpx", kind=q.FINISH, tip=SHA, account="claude-a"), finish=fin_l), "a landing's login with no vouch"),
                 (None, "no entry")):
    ok(not q.force_vouched(cur, "claude-a"), "  no vouch: %s" % why)
ok(q.force_vouched(dict(job("bpy", kind=q.FINISH, tip=SHA, account="claude-a", force_attended=True), finish=fin_l), "claude-a")
   and not q.force_vouched(dict(job("bpy", kind=q.FINISH, tip=SHA, account="claude-a", force_attended=True), finish=fin_l), "auto"),
   "  a vouched landing (its tombstone too) vouches for its own login, never `auto`")
E, k = claimed("bpa")
settle(E, k, outcome="failed", cls="job", code="no brief")
r = apply(E, {"op": "put", "key": k, "entry": job("bpa", id="bpa-p"), "person": True})
ok(r == (True, "replaced") and E[k]["state"] == "queued",
   "  a person's build put over any other park still clears it (%s)" % (r,))
E, k = claimed("p5")
r = apply(E, {"op": "put", "key": k, "entry": job("p5", id="p5-put2", by="sess-other", **{"from": "buildbox"})})
ok(r == (False, "busy running on laptop"), "another host's put over a live job: busy (kept by S3's outbox) (%s)" % (r,))
E2, k2 = claimed("p5b")
apply(E2, {"op": "put", "key": k2, "entry": job("p5b", id="p5b-put2", by="sess-other"), "replace": True})
r = apply(E2, {"op": "cancel", "key": k2, "by": "sess-put"})
ok(r == (True, "replaced") and E2[k2]["id"] == "p5b-put2" and E2[k2]["state"] == "queued",
   "the putting session's cancel while a person's --replace waits: the person's word is queued (%s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": job("p5", id="p5-put3", by="sess-other"), "replace": True})
ok(r == (True, "replace recorded") and E[k]["state"] == "running" and E[k]["job_id"] == "job-p5",
   "a person's --replace over a live job waits for its run (%s)" % (r,))
n0 = E[k]["lease_n"]
r = settle(E, k, outcome="failed", cls="host")
ok(r == (True, "replaced") and E[k]["id"] == "p5-put3" and E[k]["state"] == "queued" and E[k]["lease_n"] == n0
   and not E[k].get("running_on"), "  …and replaces the job once that run settles, its lease number carried (%s)" % (r,))
E, k = claimed("p6")
apply(E, {"op": "cancel", "key": k, "by": "sess-put"})
r = apply(E, {"op": "put", "key": k, "entry": job("p6", id="p6-put2", job_id="job-p6b", lease_n=0)})
ok(r == (True, "queued") and E[k]["job_id"] == "job-p6b" and E[k]["lease_n"] == 1,
   "a put over a done job: a new job, the lease number carried (%s)" % (E[k].get("lease_n"),))
E = {"repo--p7": job("p7", lease_n=6, not_before=5000, history=[{"i": 0, "cls": "host", "host": "x"}])}
r = apply(E, {"op": "put", "key": "repo--p7", "entry": job("p7", id="p7-put2", job_id="job-new", lease_n=0)})
ok(r == (True, "replaced") and E["repo--p7"]["job_id"] == "job-p7" and E["repo--p7"]["lease_n"] == 6
   and E["repo--p7"]["not_before"] == 5000 and len(E["repo--p7"]["history"]) == 1,
   "a put over a queued job: the same job goes on, its history, wait and lease number kept (%s)" % (r,))
legacy = {k_: v for k_, v in job("p7", id="p7-put3").items() if k_ not in q.LEDGER_FIELDS and k_ != "needs"}
r = apply(E, {"op": "put", "key": "repo--p7", "entry": legacy})
ok(r == (True, "replaced") and E["repo--p7"]["job_id"] == "job-p7" and "keep" in E["repo--p7"]["needs"],
   "  a put without the ledger's fields (the switch off here) keeps them too (%s)" % (r,))
r = apply(E, {"op": "put", "key": "repo--p7", "entry": job("p7", id="p7-put4"), "person": True})
ok(r == (True, "replaced") and "not_before" not in E["repo--p7"] and not q.step_counted(E["repo--p7"]),
   "  a person's put starts its budget again and drops its wait")
E, k = claimed("p7b")
settle(E, k, outcome="failed", cls="host")
r = apply(E, {"op": "put", "key": k, "entry": job("p7b", id="p7b-put2", by="sess-other")})
ok(r == (True, "replaced") and E[k]["refused_by"].get("laptop") == 300 and E[k]["refused_until"].get("laptop") == 300 + q.SKIP,
   "  a plain re-put from the failing host keeps the skip its settle set (%s)" % E[k].get("refused_until"))
E = {"repo--pc": job("pc", kind="finish", tip=SHA, state="ended", outcome="cancelled", finish={"by": "typed", "rule": "A"})}
r = apply(E, {"op": "put", "key": "repo--pc", "entry": job("pc", id="pc-put2", kind="finish", tip=SHA,
                                                         finish={"by": "sweep", "rule": "A"}, unattended=True)})
ok(r[0] is False and "cancelled" in r[1], "a sweep's put of a cancelled landing's tip: held for a person (tomb_holds) (%s)" % (r,))
E = {"repo--pc": job("pc", kind="finish", tip=SHA, state="done", proof={"road": "cancelled"}, finish={"by": "typed", "rule": "A"})}
r = apply(E, {"op": "put", "key": "repo--pc", "entry": job("pc", id="pc-put3", kind="finish", tip=SHA,
                                                         finish={"by": "sweep", "rule": "A"}, unattended=True)})
ok(r[0] is False, "  …and so after the ledger's own cancel (%s)" % (r,))
r = apply(E, {"op": "put", "key": "repo--pc", "entry": job("pc", id="pc-put4", kind="finish", tip=SHA,
                                                         finish={"by": "typed", "rule": "A"})})
ok(r == (True, "queued"), "  a person's launch follows the cancel (%s)" % (r,))
E = {"repo--pe": job("pe", kind="finish", tip=SHA, state="ended", outcome="died", died_n=1, finish={"by": "typed", "rule": "A"})}
apply(E, {"op": "unpark", "key": "repo--pe", "person": True})
ok("outcome" not in E["repo--pe"] and E["repo--pe"]["died_n"] == 1,
   "an unpark drops the tombstone's words, and keeps its tip's deaths as a person's put does")
E["repo--pe"].update(state="done", proof={"road": "landed"}, outcome="died")
r = apply(E, {"op": "put", "key": "repo--pe", "entry": job("pe", id="pe-put2", kind="finish", tip=SHA,
                                                         finish={"by": "lander", "rule": "A"}, unattended=True)})
ok(r[0] is False and "landed" in r[1], "a landed tip is never started again, an old outcome or a lander's road notwithstanding (%s)" % (r,))
E = {"repo--pg": job("pg", kind="finish", tip=SHA, state="ended", outcome="stopped", gate="no-landing",
                    finish={"by": "typed", "rule": "A"})}
apply(E, {"op": "cancel", "key": "repo--pg", "by": "owner", "person": True})
r = apply(E, {"op": "put", "key": "repo--pg", "entry": job("pg", id="pg-put2", kind="finish", tip=SHA,
                                                         finish={"by": "chain", "rule": "A"}, unattended=True)})
ok(r[0] is False and "cancelled" in r[1], "a person's cancel of a stopped landing holds its tip from a chain relaunch (%s)" % (r,))
E, k = claimed("pr")
apply(E, {"op": "put", "key": k, "entry": job("pr", id="pr-A", by="p-a", args=["--note", "A"]), "replace": True})
apply(E, {"op": "requeue", "key": k, "host": "laptop", "at": 400})
apply(E, {"op": "put", "key": k, "entry": job("pr", id="pr-B", by="p-b", args=["--note", "B"]), "replace": True, "person": True})
ok("replace" not in E[k] and E[k]["args"] == ["--note", "B"], "a person's newer put over the queued job drops an older waiting --replace")
E, k = claimed("rq")
apply(E, {"op": "put", "key": k, "entry": job("rq", id="rq-P", job_id="job-rqP", by="p-a", args=["--note", "P"]), "replace": True})
r = apply(E, {"op": "requeue", "key": k, "host": "laptop", "at": 400})
ok(r == (True, "requeued") and E[k]["id"] == "rq-P" and E[k]["job_id"] == "job-rqP" and "replace" not in E[k]
   and E[k]["state"] == "queued" and "requeued_from" not in E[k] and "requeued_at" not in E[k] and E[k]["seen_at"] == 400,
   "a run handed back while a person's --replace waits: the person's word takes the key, never the old job again (%s)" % (r,))
E, k = claimed("rf")
apply(E, {"op": "put", "key": k, "entry": job("rf", id="rf-P", job_id="job-rfP", by="p-a"), "replace": True})
r = apply(E, {"op": "refuse", "key": k, "host": "laptop", "at": 400, "why": "a fire-time refusal", "keep_on": "laptop"})
ok(r == (True, "queued") and E[k]["id"] == "rf-P" and "replace" not in E[k] and E[k].get("running_on") == "laptop",
   "  …and after a fire-time refusal, the mark of a run outside the queue kept (%s)" % (r,))
E, k = claimed("rc", host="buildbox")
apply(E, {"op": "put", "key": k, "entry": job("rc", id="rc-P", job_id="job-rcP", by="p-a"), "replace": True})
apply(E, {"op": "cancel", "key": k, "by": "sess-put"})
ok(E[k]["id"] == "rc-P" and E[k].get("running_on") == "buildbox" and E[k].get("prefer") == "buildbox",
   "the putting session's cancel of a live job: the person's replacement waits on the host the cancelled run may still be on (%s)"
   % {f: E[k].get(f) for f in ("running_on", "prefer", "state")})
E, k = claimed("pp")
E[k].update(host="buildbox", pinned_why="its worktree holds what origin lacks", after=["pre"], priority="high", queued_at=50)
settle(E, k, outcome="failed", cls="job", code="no brief")
E[k].update(host="buildbox", pinned_why="its worktree holds what origin lacks")   # a parked job keeps its pin (ledger_park)
for how in ({"person": True}, {"wake": None}):
    E2 = copy.deepcopy(E)
    if "wake" in how:
        E2[k]["park"]["wake"] = "answer"
        how = {"wake": "answer"}
    r = apply(E2, dict({"op": "put", "key": k, "entry": job("pp", id="pp-put2", by="sess-other", queued_at=900)}, **how))
    e = E2[k]
    ok(r == (True, "replaced") and e["state"] == "queued" and "park" not in e and e.get("host") == "buildbox"
       and e.get("pinned_why") and e.get("after") == ["pre"] and e.get("priority") == "high"
       and e.get("queued_at") == (900 if "person" in how else 50)
       and e["job_id"] == "job-pp", "a %s put clearing a park keeps the held pin, `after` and the better rank; a wake keeps "
       "the place, a person's word takes its own time (S3's landing review, round 3) (%s)"
       % ("person's" if "person" in how else "wake's", {f: e.get(f) for f in ("host", "after", "priority", "queued_at")}))
for st in ("done",):
    E = {"repo--pd": job("pd", branch=branch("other"), state=st, proof={"road": "landed"})}
    ok(apply(E, {"op": "put", "key": "repo--pd", "entry": job("pd", id="pd-put2")}) == (True, "queued"),
       "a done ledger job of another branch frees its key, as a tombstone does")
    E = {"repo--pd": job("pd", state=st, proof={"road": "landed"})}
    ok(apply(E, {"op": "put", "key": "repo--pd", "entry": job("pd", id="pd-m"), "absent": True}) == (True, "queued"),
       "  and a migration's put lands over it")
E = {"repo--p8": job("p8", branch=branch("other"), state="relayed")}
ok(apply(E, {"op": "put", "key": "repo--p8", "entry": job("p8", id="p8-put2")})[1].startswith("busy parked: another branch's job"),
   "another branch's parked ledger job holds the key: busy, never replaced, nor a clash dispatch reads as its one-shot road (S3)")
E = {"repo--p9": job("p9", state="relayed")}
ok(apply(E, {"op": "put", "key": "repo--p9", "entry": job("p9", id="p9-m"), "absent": True}) == (False, "present"),
   "  a migration's put never lands over a parked ledger job")
E = {}
r = apply(E, {"op": "put", "key": "repo--pa", "entry": job("pa", lease_n=0), "hw": 3, "seed_n": 5})
ok(r == (True, "queued") and E["repo--pa"]["lease_n"] == 5, "a new job starts at its key's high-water mark, the log's included (R6)")

print("  removal: only from done (R1, R2)")
for st, kw in (("queued", {}), ("running", {"running_on": "laptop"}), ("parked", {"park": {"reason": "r"}}),
               ("landing", {}), ("relayed", {}), ("ended", {"outcome": "died"})):
    E = {"repo--r": job("r", state=st, **kw)}
    r = apply(E, {"op": "remove", "key": "repo--r", "why": "its run ended"})
    ok(r[0] is False and r[1].startswith("refused: an entry leaves only from done") and "repo--r" in E,
       "a %s job is never removed (%s)" % (st, r[1]))
E = {"repo--r": job("r", state="done", proof={"road": "cancelled"})}
ok(apply(E, {"op": "remove", "key": "repo--r"}) == (True, "removed"), "a done job may leave")
E = {"repo--r": job("r", state="ended", outcome="cancelled")}
ok(apply(E, {"op": "remove", "key": "repo--r"}) == (True, "removed"), "  so may a cancelled tombstone (done by reading)")
E = {"repo--r": job("r", state="transferring")}
ok(apply(E, {"op": "remove", "key": "repo--r", "migration": "r-put1", "transferred": True}) == (True, "removed"),
   "  a transfer into its scope's store moves the job, by the migration's own drop")
E = {"repo--r": job("r")}
ok(apply(E, {"op": "remove", "key": "repo--r", "cond": {"id": "an-older-put"}}) == (False, "moved"),
   "  a stale removal reads moved, as before, so the outbox drops it as stale")
E = {"repo--r": {"id": "x", "branch": branch("r"), "repo": str(REPO), "state": "running"}}
ok(apply(E, {"op": "remove", "key": "repo--r"}) == (True, "removed"), "an entry with no job id: today's removal")

print("  prove, cancel, unpark")
E, k = claimed("w1")
settle(E, k, outcome="launched", proof={"head": SHA, "pr": 4})
r = apply(E, {"op": "prove", "key": k, "proof": {"head": "b" * 40}, "by": "laptop"})
ok(r == (True, "parked") and E[k]["park"]["code"] == "head moved", "merged at a head its landing did not ready: parked (R5)")
E, k = claimed("w2")
ok(apply(E, {"op": "prove", "key": k, "proof": {"head": SHA}}) == (False, "busy running"), "  a live job is never proved")
settle(E, k, outcome="launched", proof={"head": SHA, "pr": 4})
r = apply(E, {"op": "prove", "key": k, "proof": {"head": SHA, "pr": 4}})
ok(r == (True, "done") and E[k]["proof"]["road"] == "landed", "merged at its head: done, landed")
ok(apply(E, {"op": "remove", "key": k}) == (True, "removed"), "  …and only now may it leave")
E, k = claimed("w3")
ok(apply(E, {"op": "cancel", "key": k, "by": "sess-other"})[0] is False, "a cancel by another session: refused")
r = apply(E, {"op": "cancel", "key": k, "by": "sess-put"})
ok(r == (True, "done") and E[k]["proof"]["road"] == "cancelled" and E[k]["history"][-1]["outcome"] == "cancelled",
   "the putting session's cancel: done, cancelled, its live attempt ended with it")
E, k = claimed("w4")
settle(E, k, outcome="failed", cls="job")
ok(apply(E, {"op": "unpark", "key": k, "wake": "answer"})[0] is False, "unpark by a wake that is not its own: refused")
ok(apply(E, {"op": "unpark", "key": k, "person": True}) == (True, "queued"), "  a person's unpark: queued")

print("  claim and listing: the keep need, the retry time, bad_args")
q.QUEUE_PROTOCOL, _p = 2, q.QUEUE_PROTOCOL
ok(not q.builtin_met("keep", "laptop"), "code on protocol 2 meets no `keep`: it would claim a ledger job it cannot end")
q.QUEUE_PROTOCOL = 3
ok(q.builtin_met("keep", "laptop") and q.builtin_met("keep", "a-peer"), "  from LEDGER_PROTOCOL on, it meets it for every host")
ok(q.claimable(job("n3", not_before=1e20), "laptop") == "not before its retry time",
   "  a retry time no clock reads still holds, and never crashes the claim")
ok(q.claimable(job("n2", not_before=q.now() + 600), "laptop").startswith("not before its retry time"),
   "  a ledger step's retry time keeps every host off it")
q.QUEUE_PROTOCOL = 2
ok("keep" in q.claimable(job("n5"), "laptop"), "  on protocol 2 the claim refuses a ledger job for want of keep")
q.QUEUE_PROTOCOL = _p
fb = q.vendor_fallback_fields(job("n4", needs=["codex", "keep"], arm_need="codex", args=["--needs", "codex"],
                                  env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}))
ok("keep" not in (fb.get("args") or []) and q.bad_args(dict(job("n4"), **fb)) is None,
   "a vendor fallback of a ledger build writes no --needs keep (%s)" % fb.get("args"))
ok(q.bad_args(job("n1", args=["--needs", "agy"], needs=["agy", "keep"])) is None,
   "  a ledger entry's keep need is no dispatch flag (bad_args)")
ok(q.bad_args({"id": "x", "args": ["--needs", "agy"], "needs": ["agy", "keep"]}) is not None,
   "  …while an entry with no job id that names it still differs")

print("  the switch (S1's protocol_ready, with its review's note) and ledger_ready")
t = q.now()
rows = {"a": {"at": t, "protocol": 2}, "b": {"at": t - q.RETIRE_FLOOR - 60, "protocol": 1}}
ok(q.protocol_ready(rows, {}, 2, t) == (True, []), "a host unseen past the floor counts as retired")
live = {"repo--x": {"state": "running", "running_on": "b", "seen_at": t - 60}}
ok(q.protocol_ready(rows, {}, 2, t, entries=live) == (False, [("b", "protocol 1")]),
   "  …but not while its runs still beat entries (its sampler stopped): its row's protocol holds it")
ok(q.protocol_ready({"a": {"at": t, "protocol": 2}}, {}, 2, t, writers={"c": t - 60}) == (False, [("c", "it writes the queue with no row")]),
   "a host that writes the queue with no row holds the switch")
ok(q.protocol_ready({"a": {"at": t, "protocol": 2}}, {}, 2, t, writers={"c": t - q.RETIRE_FLOOR - 60})[0] is True,
   "  …until its last write is past the floor")
ok(q.protocol_ready({"a": {"at": t, "protocol": 2}}, {}, 2, t,
                    entries={"repo--y": {"state": "queued", "from": "d", "put_at": t - 5}})[1] == [("d", "it writes the queue with no row")],
   "  a recent put names its writer too")
ok(q.protocol_ready(rows, {}, 2, t, writers={"b": t - 60}) == (False, [("b", "protocol 1")])
   and q.protocol_ready(rows, {}, 2, t, entries={"repo--z": {"state": "queued", "from": "b", "put_at": t - 120}})[0] is False,
   "  a stale row whose host still writes the queue (the moves log, a fresh put) is judged by its protocol")
ok(q.protocol_ready({"a": {"at": t, "protocol": 2}}, {"c": {"retired": True}}, 2, t, writers={"c": t})[0] is True,
   "  a retired writer is no writer")
q.QUEUE_PROTOCOL, _p = 2, q.QUEUE_PROTOCOL
q._LEDGER.clear()
ok(q.LEDGER_PROTOCOL == 3 and q.ledger_ready()[0] is False,
   "code on protocol 2 writes no ledger field: the ledger is written from protocol 3, S3's (%s)" % (q.ledger_ready(),))
q.QUEUE_PROTOCOL = _p
q._LEDGER.clear()
ok(q.QUEUE_PROTOCOL == 6, "this code speaks protocol 6 (3: every caller settles; 4: a write carries the tug's receipts; 5: the ships' words; 6: the ideas' receipts)")
ok(q.wake_word("answer") == "answer", "--wake takes a wake word")
try:
    q.wake_word("Bad;word")
    ok(False, "  a wake word with a ; is refused")
except Exception:
    ok(True, "  a wake word with a ; is refused")


def cli(*args, host="laptop", env=None):
    e = dict(os.environ, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0", DISPATCH_QUEUE_NOW=str(now))
    e.update(env or {})
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=e)
    return r.returncode, r.stdout, r.stderr


def fleet(host="laptop"):
    os.environ["DISPATCH_HOST"] = host
    os.environ["DISPATCH_QUEUE_NOW"] = str(now)
    q._FRESH.clear(); q._DOWN.clear()
    return q.Fleet(URL)


def lines(host="laptop"):
    r = subprocess.run(QGIT + ["show", "%s:log/%s/%s.jsonl" % (q.REF, q.log_day(now), host)], capture_output=True, text=True)
    return [json.loads(x) for x in r.stdout.splitlines()] if r.returncode == 0 else []


def entry(k):
    r = subprocess.run(QGIT + ["show", "%s:queue/%s.json" % (q.REF, k)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


now = q.now()
print("  through a write round: the lease number from leases.json, the same in the entry and the moves log")
reset()
s = fleet()
k = "repo--g1"
legacy = {"id": "g1-old", "key": k, "repo": str(REPO), "branch": branch("g1"), "state": "queued", "queued_at": now}
s.do([{"op": "put", "key": k, "entry": legacy}], "put g1 (today's)")
for i in range(3):
    s.do([{"op": "claim", "key": k, "host": "laptop", "at": now + i, "job": "j%d" % i, "cond": {"id": "g1-old"}}], "claim")
    s.do([{"op": "set", "key": k, "fields": {"state": "queued", "claimed_by": None, "running_on": None}}], "back")
s.do([{"op": "remove", "key": k}], "an old end")
s = fleet()
r = s.do([{"op": "put", "key": k, "entry": job("g1", lease_n=0)}], "put g1 (a ledger job)")
ok(r == ["queued"] and entry(k)["lease_n"] == 3, "a ledger put over a key that carried lease 3: its number starts there (%s)" % entry(k).get("lease_n"))
s.do([{"op": "claim", "key": k, "host": "laptop", "at": now, "job": "lab.g1", "cond": {"id": "g1-put1"}}], "claim g1")
claim = [x for x in lines() if x.get("move") == "claim"][-1]
ok(entry(k)["lease_n"] == 4 and claim.get("n") == 4 and claim.get("job_id") == "job-g1",
   "its claim is lease 4, in the entry and in the moves log's line, which names the job (%s)" % claim)
ok(s.do([{"op": "remove", "key": k, "why": "an old caller's end"}], "remove g1") == ["refused: an entry leaves only from done (it is reserved)"]
   and entry(k) is not None, "an old caller's removal of the ledger job: refused through the round, the entry kept")
s.do([{"op": "set", "key": k, "fields": {"state": "running", "session": "sess-g1"}}], "start g1")
s.do([{"op": "settle", "key": k, "host": "laptop", "n": 4, "job_id": "job-g1", "outcome": "failed", "cls": "unfinished",
       "code": "cut at its lifetime", "at": now}], "settle g1")
word = [x for x in lines() if x.get("word") == "settle"]
ok(word and word[-1].get("cls") == "unfinished" and word[-1].get("lease") == 4 and word[-1].get("job_id") == "job-g1"
   and word[-1].get("state") == "queued", "a settle's line names its job, lease, class and the state it left the job in (%s)" % word[-1:])

moves = []
E3, k3 = claimed("mv")
q.apply_changes(E3, [{"op": "settle", "key": k3, "host": "laptop", "n": 1, "job_id": "job-mv", "outcome": "lost", "cls": "host", "at": 300}], moves)
ok(moves and moves[-1].get("cls") == "lost" and moves[-1].get("job_id") == "job-mv",
   "a settle's line names the class the reducer applied, and the job whose lease ended (%s)" % moves[-1:])
moves = []
E3, k3 = claimed("mv2")
apply(E3, {"op": "put", "key": k3, "entry": job("mv2", id="mv2-put2", job_id="job-B", by="sess-other"), "replace": True})
q.apply_changes(E3, [{"op": "settle", "key": k3, "host": "laptop", "n": 1, "job_id": "job-mv2", "outcome": "failed", "cls": "odd", "at": 300}], moves)
word = [m for m in moves if m.get("word")]
dep = [m for m in moves if m.get("move") == "depart"]
ok([m.get("job_id") for m in word] == ["job-B"] and [m.get("ended_job") for m in word] == ["job-mv2"]
   and [m.get("cls") for m in word] == ["unknown"] and [m.get("job_id") for m in dep] == ["job-mv2"],
   "  …when a person's --replace takes over too: the word names the new job and the one it ended, the departure the old (%s)" % moves)
moves = []
E3, k3 = claimed("mv3")
q.apply_changes(E3, [{"op": "put", "key": k3, "entry": job("mv3", id="mv3-P", job_id="job-mv3P", by="sess-other"), "replace": True}], moves)
q.apply_changes(E3, [{"op": "put", "key": k3, "entry": job("mv3", id="mv3-N", by="sess-run")}], moves)
held = [m for m in moves if m.get("move") == "held"]
ok([(m.get("held"), m.get("id"), m.get("job_id"), m.get("live_id")) for m in held]
   == [("replace", "mv3-P", "job-mv3P", "mv3-put1"), ("next", "mv3-N", "job-mv3", "mv3-put1")]
   and not [m for m in moves if m.get("move") == "put"],
   "a put the ledger holds on a live job is a `held` line naming the put's own id and job, never a put (%s)" % moves)

print("  `mine`: a ledger entry's start names its job (R7)")
qid = "fleet:" + k
s = fleet()
s.do([{"op": "claim", "key": k, "host": "laptop", "at": now, "job": "lab.g1b", "cond": {"id": "g1-put1"}}], "claim g1 again")
g1_lease = s.view()[0][k]["lease_n"]
rc, out, err = cli("mine", qid, "--label", "lab.g1b", *CTX)
ok(rc == 3 and "its job is job-g1" in out and "not unnamed" in out, "no job named: not this job's claim (%d %s)" % (rc, out.strip()))
rc, out, err = cli("mine", qid, "--label", "lab.g1b", "--job-id", "job-other", *CTX)
ok(rc == 3, "  another job's id: refused")
rc, out, err = cli("mine", qid, "--label", "lab.g1b", *CTX, env={"DISPATCH_QUEUE_JOB": "fleet:repo--elsewhere job-g1"})
ok(rc == 3, "  the claim's word for another queue id is never borrowed")
rc, out, err = cli("mine", qid, *CTX, env={"DISPATCH_QUEUE_JOB": "%s job-g1" % qid})
ok(rc == 3 and "lease" in out, "S5 (R7): job_id without lease_n or the claim's label is refused (%d %s)" % (rc, out.strip()))
rc, out, err = cli("mine", qid, "--label", "lab.g1b", *CTX, env={"DISPATCH_QUEUE_JOB": "%s job-g1" % qid})
ok(rc == 0 and out.strip() == "mine",
   "  a pre-S5 claim's word (job id and the claim's own label, no lease) is mine (%d %s)" % (rc, out.strip()))
rc, out, err = cli("mine", qid, "--label", "lab.g1b", "--job-id", "job-g1", "--lease-n", "99", *CTX)
ok(rc == 3 and "lease" in out, "  wrong lease_n is refused (%d %s)" % (rc, out.strip()))
rc, out, err = cli("mine", qid, "--label", "lab.g1b", *CTX, env={"DISPATCH_QUEUE_JOB": "%s job-g1" % qid,
                                                                 "DISPATCH_QUEUE_LEASE": "%s %d" % (qid, g1_lease)})
ok(rc == 0 and out.strip() == "mine", "the claim's own word and lease for this queue id: mine (%d %s %s)" % (rc, out.strip(), err.strip()[-200:]))
rc, out, err = cli("mine", qid, "--label", "lab.g1b", "--job-id", "job-g1", "--lease-n", str(g1_lease), *CTX)
ok(rc == 0, "  --job-id and --lease-n say it too")
seen = []
real_refusal, real_program = q.launch_refusal, q.program
q.launch_refusal = lambda lc, p, plist: seen.append(plist["EnvironmentVariables"]) or "a stand-in: no launchd"
q.program = lambda ctx, args: ["dispatch"] + list(args)
try:
    for e_ in (job("pj", lease_n=1, env={"DISPATCH_QUEUE_JOB": "fleet:repo--pj job-forged", "DISPATCH_QUEUE_LEASE": "fleet:repo--pj 99"}),
               {f: v for f, v in job("pk", env={"DISPATCH_QUEUE_JOB": "fleet:repo--pk job-forged", "DISPATCH_QUEUE_LEASE": "fleet:repo--pk 99"}).items() if f != "job_id"}):
        try:
            q.start_job(type("C", (), {"launchctl": "launchctl"})(), type("S", (), {"name": "fleet"})(), e_["key"], e_, "lab.pj")
        except q.Refused:
            pass
finally:
    q.launch_refusal, q.program = real_refusal, real_program
ok(len(seen) == 2 and seen[0].get("DISPATCH_QUEUE_JOB") == "fleet:repo--pj job-pj"
   and seen[0].get("DISPATCH_QUEUE_LEASE") == "fleet:repo--pj 1"
   and "DISPATCH_QUEUE_JOB" not in seen[1] and "DISPATCH_QUEUE_LEASE" not in seen[1],
   "  the job id and lease_n ride the claim's plist (start_job), never an entry's env: a ledger job's own, none for today's entry (%s)"
   % [(x.get("DISPATCH_QUEUE_JOB"), x.get("DISPATCH_QUEUE_LEASE")) for x in seen])

print("  enqueue: --person refuses an unattended caller; a refused put over a parked job is said busy, exit 3")
reset()
s = fleet()
pj = job("e1", state="parked", park={"reason": "the job cannot run as put", "cls": "job", "wake": None})
s.do([{"op": "put", "key": "repo--e1", "entry": pj}], "a parked ledger job")
rc, out, err = cli("enqueue", "--repo", str(REPO), "--branch", branch("e1"), "--person", *CTX,
                   env={"AUTOFINISH_CALLER_UNATTENDED": "1"})
ok(rc != 0 and "--person is a person's word" in (out + err) and "the next step waits for a run to end" in (out + err),
   "an unattended caller's --person: refused, in the cap's waiting words (%d %s)" % (rc, (out + err).strip()[-200:]))
rc, out, err = cli("enqueue", "--repo", str(REPO), "--branch", branch("e1"), *CTX)
ok(rc == 3 and json.loads(out.strip().splitlines()[-1]).get("result", "").startswith("busy parked"),
   "a plain put over the parked job: exit 3, busy parked (%d %s)" % (rc, out.strip()[-200:]))
ok(entry("repo--e1")["state"] == "parked" and entry("repo--e1")["job_id"] == "job-e1", "  the parked job is kept as it was")
rc, out, err = cli("enqueue", "--repo", str(REPO), "--branch", branch("e1"), "--person", *CTX)
ok(rc == 0 and entry("repo--e1")["state"] == "queued" and entry("repo--e1")["job_id"] == "job-e1",
   "a person's --person put clears the park, the same job (%d %s %s)" % (rc, out.strip()[-200:], err.strip()[-200:]))
reset()

print("  the switch read from the hosts ref and the queue (ledger_ready), with this code on protocol 3")
import contextlib
import io
reset()
saved = q.QUEUE_PROTOCOL
q.QUEUE_PROTOCOL = 3
try:
    row = {"host": "laptop", "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "protocol": 3}
    fleet()
    q.Hosts(URL).put("laptop", row, refresh=True)
    s = fleet()
    s.do([{"op": "put", "key": "repo--z1", "entry": {"id": "z1", "branch": branch("z1"), "repo": str(REPO), "state": "queued",
                                                       "from": "laptop", "put_at": now}}], "put z1")
    q._LEDGER.clear()
    ok(q.ledger_ready() == (True, []), "every live host on 3, this one included: the switch is on (%s)" % (q.ledger_ready(),))
    s = fleet("buildbox")
    s.do([{"op": "put", "key": "repo--z2", "entry": {"id": "z2", "branch": branch("z2"), "repo": str(REPO), "state": "queued",
                                                       "from": "buildbox", "put_at": now}}], "put z2 by buildbox")
    fleet()
    q._LEDGER.clear()
    ok(q.ledger_ready() == (False, [("buildbox", "it writes the queue with no row")]),
       "  a host writing the queue with no row turns it off (%s)" % (q.ledger_ready(),))
    print("  enqueue with the switch on: a ledger entry, its lease number from the key's past")
    reset()
    fleet()
    q.Hosts(URL).put("laptop", row, refresh=True)
    s = fleet()
    s.do([{"op": "put", "key": "repo--e2", "entry": {"id": "e2-old", "branch": branch("e2"), "repo": str(REPO), "state": "queued"}}], "put e2")
    s.do([{"op": "claim", "key": "repo--e2", "host": "laptop", "at": now, "job": "j", "cond": {"id": "e2-old"}}], "claim e2")
    s.do([{"op": "remove", "key": "repo--e2"}], "e2 left")
    q._LEDGER.clear()
    fleet()
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = q.main(["enqueue", "--repo", str(REPO), "--branch", branch("e2")] + CTX)
    e2 = entry("repo--e2") or {}
    ok(rc == 0 and q.ledger(e2) and e2.get("lease_n") == 1 and e2.get("step") == 1 and e2.get("history") == []
       and "keep" in e2.get("needs", []) and q.bad_args(e2) is None,
       "a put: its job id, step 1, lease 1 (the key carried 1), the keep need (%d %s %s)" % (rc, o.getvalue().strip()[-200:],
       {f: e2.get(f) for f in ("job_id", "lease_n", "step", "needs")}))
    fleet()
    with contextlib.redirect_stdout(io.StringIO()):
        q.main(["enqueue", "--repo", str(REPO), "--branch", branch("e2"), "--arg=--note", "--arg=again"] + CTX)
    e3 = entry("repo--e2") or {}
    ok(e3.get("job_id") == e2.get("job_id") and e3.get("id") != e2.get("id") and e3.get("args")[-1:] == ["again"],
       "  a re-put of the queued job: the same job id, a new put (%s)" % ({f: e3.get(f) for f in ("id", "job_id", "args")},))
finally:
    q.QUEUE_PROTOCOL = saved
    q._LEDGER.clear()
reset()

print("  the build review's round 1: a ledger entry's puts keep today's words where today's roads already judge them")
E, k = claimed("f1", kind="finish", tip=SHA, finish={"by": "handed", "rule": "A"})
r = apply(E, {"op": "put", "key": k, "entry": job("f1", id="f1-put2", kind="finish", tip=SHA, finish={"by": "handed", "rule": "A"})})
ok(r == (False, "busy running on laptop (a finish)"), "a finish over a live ledger finish: today's in-hand words (%s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": job("f1", id="f1-put3", kind="finish", tip=SHA, finish={"by": "owner", "rule": "A"}),
              "replace": True, "person": True})
ok(r[0] is False and r[1].endswith("(a finish)") and "replace" not in E[k],
   "  a person's --replace finish of the live landing is no recorded replace: one tip, one landing (%s)" % (r,))
E, k = claimed("f2")
r = apply(E, {"op": "put", "key": k, "entry": job("f2", id="f2-fin", kind="finish", tip=SHA, finish={"by": "handed", "rule": "A"})})
ok(r == (False, "busy running on laptop: a build step of the branch"), "  a finish over a live ledger build: today's words (%s)" % (r,))
E = {"repo--h1": job("h1")}
k = "repo--h1"
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 200, "job": "lab.h1"})
r = apply(E, {"op": "put", "key": k, "entry": job("h1", id="h1-put2", by="sess-other")})
ok(r == (False, "claimed here"), "a put from the host holding a ledger claim: claimed here, as today (%s)" % (r,))
r = apply(E, {"op": "put", "key": k, "entry": job("h1", id="h1-put3", by="sess-other", job_id="job-new"),
              "dead": {"id": "h1-put1", "state": "claimed"}})
ok(r == (True, "replaced") and E[k]["job_id"] == "job-h1" and E[k]["lease_n"] == 1 and E[k].get("running_on") == "laptop",
   "  a dead claim's re-put replaces it, the job and its lease number carried (%s)" % ({f: E[k].get(f) for f in ("job_id", "lease_n")},))
E, k = claimed("h2")
r = apply(E, {"op": "put", "key": k, "entry": job("h2", id="h2-put2", by="sess-other", **{"from": "buildbox"})})
ok(r == (False, "busy running on laptop"), "  another host's put over the live job: busy (%s)" % (r,))

print("  a person's cancel of a live job keeps the branch on its host while the run may live")
E, k = claimed("c1", host="buildbox")
r = apply(E, {"op": "cancel", "key": k, "by": "owner", "person": True, "at": 300})
ok(r == (True, "done") and E[k].get("running_on") == "buildbox", "the done entry keeps running_on (%s)" % (E[k].get("running_on"),))
r = apply(E, {"op": "put", "key": k, "entry": job("c1", id="c1-put2", job_id="job-c1b")})
ok(r == (True, "queued") and E[k].get("running_on") == "buildbox", "  the next job of the branch is held to that host (%s)" % (r,))
r = apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 400})
ok(r == (False, "busy on buildbox"), "  so another host's claim is refused (%s)" % (r,))

print("  a relayed build's answer leaves its arm free to re-draw")
E = {"repo--v1": job("v1", state="relayed", started=150, env={"DISPATCH_ARM": "gpt-big:x"})}
k = "repo--v1"
r = apply(E, {"op": "put", "key": k, "entry": job("v1", id="v1-put2", env={"DISPATCH_ARM": "gpt-big:x"}), "wake": "answer"})
ok(r == (True, "replaced") and not E[k].get("vendor_started"), "the answer's put: not vendor_started (%s %s)" % (r, E[k].get("vendor_started")))

print("  the holder's --next keeps its put's id: a replay moves nothing, and the step it becomes carries the id")
E, k = claimed("n1")
nxt = job("n1", id="n1-next", by="sess-run", args=["--note", "two"])
r1 = apply(E, {"op": "put", "key": k, "entry": dict(nxt)})
before = copy.deepcopy(E)
r2 = apply(E, {"op": "put", "key": k, "entry": dict(nxt)})
ok(r1 == (True, "next recorded") and r2 == (False, "next recorded") and E == before,
   "a replay of the held --next: nothing changes (%s %s)" % (r1, r2))
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(E[k]["id"] == "n1-next" and E[k]["step"] == 2, "  the built settle's next step carries that put's id (%s)" % E[k]["id"])
r3 = apply(E, {"op": "put", "key": k, "entry": dict(nxt)})
ok(r3 == (False, "queued"), "  and a replay after it is a replay (%s)" % (r3,))

print("  a transfer's drop alone moves a ledger job that is not done")
E = {"repo--m1": job("m1")}
r = apply(E, {"op": "remove", "key": "repo--m1", "migration": "m1-put1", "why": "cancelled by laptop"})
ok(r[0] is False and "repo--m1" in E, "a removal naming the migration id but no transfer: refused (%s)" % (r,))
r = apply(E, {"op": "remove", "key": "repo--m1", "migration": "m1-put1", "transferred": True})
ok(r == (True, "removed"), "  the transfer's own drop: removed (%s)" % (r,))

print("  a claim inside a step's backoff is refused at the write, whatever the claimer's view said")
E = {"repo--b1": job("b1", not_before=1000)}
r = apply(E, {"op": "claim", "key": "repo--b1", "host": "buildbox", "at": 500, "cond": {"id": "b1-put1"}})
ok(r == (False, "taken") and E["repo--b1"]["state"] == "queued", "claimed at 500 against not_before 1000: taken (%s)" % (r,))
r = apply(E, {"op": "claim", "key": "repo--b1", "host": "buildbox", "at": 1001, "cond": {"id": "b1-put1"}})
ok(r == (True, "claimed"), "  past it: claimed (%s)" % (r,))
E = {"repo--b2": {f: v for f, v in job("b2", not_before=1000).items() if f != "job_id"}}
r = apply(E, {"op": "claim", "key": "repo--b2", "host": "buildbox", "at": 500})
ok(r == (True, "claimed"), "  today's entry is claimed as before (%s)" % (r,))

print("  a resume (ask-resume-road S2) meets a ledger job by the ledger's rules, never a copy that drops its job")


def resume_op(k, copy_id, fallback=None, hw=0):
    op = {"op": "resume", "key": k, "repo": str(REPO), "branch": branch(k.split("--")[1]), "copy_id": copy_id,
          "ceiling": "default", "cap": "high", "from": "laptop", "at": 400, "hw": hw}
    if fallback is not None:
        op["fallback"] = fallback
    return op


E, k = claimed("r1")
before = copy.deepcopy(E[k])
r = apply(E, resume_op(k, "r1-copy"))
ok(r == (True, "queued") and E[k]["id"] == before["id"] and E[k]["lease_n"] == before["lease_n"]
   and E[k]["replace"]["id"] == "r1-copy" and E[k]["replace"]["job_id"] == before["job_id"],
   "a running ledger job: the answer waits as its replacement, the same job, its run and lease kept (S3: %s)" % (r,))
SPEND = {"tries": {"a other": {"n": 3, "waits": 0, "at": 1}}, "relays": {}, "held": {}}
E[k].update(redrive=SPEND, park_gen=2)   # park-wakes-redo S4: spent while its answer waited
q.ledger_replace(E, k, E[k], t=500)
ok(E[k]["id"] == "r1-copy" and (E[k].get("redrive"), E[k].get("park_gen")) == (SPEND, 2), "  its machine tries as they stand when the answer takes over")
E = {"repo--r2": job("r2", state="relayed", outcome="relayed", lease_n=4, redrive=SPEND, park_gen=2)}
r = apply(E, resume_op("repo--r2", "r2-copy"))
ok(r == (True, "queued") and E["repo--r2"]["id"] == "r2-copy" and E["repo--r2"]["job_id"] == "job-r2"
   and E["repo--r2"]["lease_n"] == 4 and (E["repo--r2"].get("redrive"), E["repo--r2"].get("park_gen")) == (SPEND, 2),
   "  a relayed ledger job reads as parked: its answer is its wake, the same job queued (S3: %s)" % (r,))
E = {"repo--r3": job("r3", lease_n=6)}
r = apply(E, resume_op("repo--r3", "r3-copy"))
ok(r == (True, "kept") and E["repo--r3"]["job_id"] == "job-r3" and E["repo--r3"]["lease_n"] == 6,
   "  a queued ledger job: --resumed in place, its job and lease kept (%s)" % (r,))
E = {"repo--r4": job("r4", state="done", lease_n=7, proof={"road": "cancelled", "by": "laptop"})}
r = apply(E, resume_op("repo--r4", "r4-new", fallback=job("r4", id="r4-fb", job_id="job-r4b", lease_n=2), hw=5))
ok(r == (True, "queued") and E["repo--r4"]["id"] == "r4-new" and E["repo--r4"]["lease_n"] == 7,
   "  a done job is the absent case, its lease number carried into the new job (%s, n=%s)" % (r, E["repo--r4"].get("lease_n")))
E = {"repo--r5": dict(job("r5", state="done", proof={"road": "cancelled"}), branch=branch("other"))}
r = apply(E, resume_op("repo--r5", "r5-new", fallback=job("r5", id="r5-fb", job_id="job-r5b")))
ok(r == (True, "queued") and E["repo--r5"]["branch"] == branch("r5"),
   "  another branch's done job frees the key, as a put's does (%s)" % (r,))
E = {"repo--r6": dict(job("r6", state="relayed"), branch=branch("other"))}
r = apply(E, resume_op("repo--r6", "r6-new", fallback=job("r6", id="r6-fb")))
ok(r == (False, "clash with %s" % branch("other")), "  another branch's parked job clashes (%s)" % (r,))
ok(q.with_hw([{"op": "resume", "key": "kk"}], {"kk": {"n": 4, "at": 1}})[0]["hw"] == 4,
   "a resume op is given its key's high-water number in the write round")
E = {"repo--r7": job("r7", state="done", lease_n=9, proof={"road": "cancelled"})}
r = apply(E, resume_op("repo--r7", "r7-new", fallback=job("r7", id="r7-fb", job_id="job-r7b", lease_n=0)))
ok(r == (True, "queued") and E["repo--r7"]["job_id"] == "job-r7b" and E["repo--r7"]["lease_n"] == 9,
   "  a ledger fallback over a done job starts at that job's number (%s, n=%s)" % (r, E["repo--r7"].get("lease_n")))
E = {"repo--r8": dict(job("r8", state="done", lease_n=11, proof={"road": "cancelled"}), branch=branch("other"))}
r = apply(E, resume_op("repo--r8", "r8-new", fallback=job("r8", id="r8-fb", job_id="job-r8b")))
ok(r == (True, "queued") and E["repo--r8"]["lease_n"] == 11,
   "  …and over another branch's done job too, its number read before the key is freed (n=%s)" % E["repo--r8"].get("lease_n"))
E = {}
op = resume_op("repo--r9", "r9-new", fallback=job("r9", id="r9-fb", job_id="job-r9"), hw=3)
op["seed_n"] = 6
r = apply(E, op)
ok(r == (True, "queued") and E["repo--r9"]["lease_n"] == 6,
   "  a ledger fallback into an empty key starts at the moves log's claim lines (n=%s)" % E["repo--r9"].get("lease_n"))
rc, out, err = cli("enqueue", "--resume", "--repo", str(REPO), "--branch", branch("r10"), "--person", *CTX)
ok(rc == 7 and "--resume takes" in err, "  enqueue --resume --person: refused for good, never the flag dropped (%d %s)" % (rc, err.strip()[-120:]))
rc, out, err = cli("enqueue", "--resume", "--repo", str(REPO), "--branch", branch("r10"), "--wake", "answer", *CTX)
ok(rc == 7 and "--resume takes" in err, "  …and --wake (%d)" % rc)

print("  a same-host put by another session waits for a run's settle, never replaces it (R2, R12)")
E, k = claimed("h1")
r = apply(E, {"op": "put", "key": k, "entry": job("h1", id="h1-put2", by="sess-helm", **{"from": "laptop"}), "hw": 0})
ok(r == (False, "busy running on laptop") and E[k]["id"] == "h1-put1", "a stall retry from the run's host: busy (%s)" % (r,))
r = settle(E, k, outcome="failed", cls="host", code="x")
ok(r[0] is True and len(E[k]["history"]) == 1, "  the run's own settle still lands and spends the step (%s)" % (r,))
E = {"repo--h2": job("h2")}
apply(E, {"op": "claim", "key": "repo--h2", "host": "laptop", "at": 200, "job": "lab.h2", "hw": 0})
r = apply(E, {"op": "put", "key": "repo--h2", "entry": job("h2", id="h2-put2", by="sess-helm", **{"from": "laptop"}), "hw": 0})
ok(r == (False, "claimed here") and E["repo--h2"]["job_id"] == "job-h2",
   "  a claim with no run yet: today's roads judge it, as before (%s)" % (r,))

print("  a replayed --replace moves nothing")
E, k = claimed("rp")
put = {"op": "put", "key": k, "entry": job("rp", id="rp-put2", job_id="job-rp2", by="sess-p"), "replace": True, "person": True}
ok(apply(E, put) == (True, "replace recorded"), "a person's --replace over the run: recorded")
before = copy.deepcopy(E)
ok(apply(E, put) == (False, "replace recorded") and E == before, "  its replay: unchanged, so no commit and no put line")

print("  a ledger job leaves with its proof (no_eat's N1)")
E = {"repo--pf": job("pf", state="done", proof={"road": "landed", "merge": "b" * 40})}
res, gone = q.apply_changes(E, [{"op": "put", "key": "repo--pf", "entry": job("pf", id="pf-put2", job_id="job-pf2")}])
ok(res[0][0] and gone and gone[0].get("proof", {}).get("merge") == "b" * 40 and gone[0].get("job_id") == "job-pf",
   "a put over a done job: the departure keeps that job's own proof (%s)" % (gone,))
rows = q.removal_log([], gone, "w")
ok(rows and rows[0].get("proof", {}).get("road") == "landed", "  and the removal log names it")
E, k = claimed("pr")
E[k]["state"] = "queued"
res, gone = q.apply_changes(E, [{"op": "put", "key": k, "entry": job("pr", id="pr-put2")}])
ok(res[0][0] and not gone[0].get("proof"), "  a put that carries the same job on: no proof, the job stays (%s)" % (gone,))

print("  a built settle's landing drops the build's held pin and vendor fields")
E, k = claimed("fh", host="builder", pinned_why="commits origin lacks", vendor_retry_why="x", vendor_end_session="vs")
E[k]["host"] = "builder"
r = settle(E, k, host="builder", outcome="built", proof={"tip": SHA, "tip_on_origin": True},
           finish={"by": "handed", "rule": "M"})
f = E[k]
ok(f.get("kind") == q.FINISH and not f.get("host") and not f.get("pinned_why") and not f.get("vendor_retry_why")
   and not f.get("vendor_end_session"), "the finish is no host's held pin and no vendor retry (%s %s)" % (r, {x: f.get(x) for x in ("host", "pinned_why", "vendor_retry_why")}))

print("  a done job's host hold ends with its host")
E = {"repo--dh": job("dh", state="done", running_on="xhost", proof={"road": "cancelled"}, done_at=100, seen_at=100)}
ops, _ = q.retirement_ops(E, "xhost", {"why": "gone", "at": 500})
ok(len(ops) == 1 and apply(E, ops[0])[0] and not E["repo--dh"].get("running_on"),
   "retirement clears a done job's running_on on the retired host (%s)" % (ops,))
E = {"repo--dh": job("dh", state="done", running_on="xhost", proof={"road": "cancelled"}, done_at=100, seen_at=100)}
apply(E, {"op": "put", "key": "repo--dh", "entry": job("dh", id="dh-put2", job_id="job-dh2", put_at=100 + q.RETIRE_FLOOR + 60)})
ok(not E["repo--dh"].get("running_on"), "  a put past retire's floor copies no hold (%s)" % E["repo--dh"].get("running_on"))
E = {"repo--dh": job("dh", state="done", running_on="xhost", proof={"road": "cancelled"}, done_at=100, seen_at=100)}
apply(E, {"op": "put", "key": "repo--dh", "entry": job("dh", id="dh-put2", job_id="job-dh2", put_at=160)})
ok(E["repo--dh"].get("running_on") == "xhost", "  one within it keeps the cancelled run's host")

print("  the build fix round (2026-11-25): the parked round's seven findings")
E, k = claimed("fx1")
nxt = job("fx1", id="fx1-next", by="sess-run", args=["--note", "step2"])
apply(E, {"op": "put", "key": k, "entry": dict(nxt)})
settle(E, k, outcome="failed", cls="host", code="c")
before = copy.deepcopy(E)
r = apply(E, {"op": "put", "key": k, "entry": dict(nxt)})
ok(r == (False, "next recorded") and E == before and E[k]["step"] == 1,
   "a replayed --next over the queued job that still holds it: nothing moves (%s)" % (r,))
E = {"repo--fx2": job("fx2", kind=q.FINISH, tip=SHA, finish={"by": "handed"}, needs=["finish-queue", "keep"],
                      not_before=50000, **{"continue": True, "refused_by": {"hosta": 300}, "refused_until": {"hosta": 4000}})}
r = apply(E, {"op": "put", "key": "repo--fx2", "entry": job("fx2", id="fx2-put2")})
f = E["repo--fx2"]
ok(r == (True, "replaced") and not f.get("not_before") and not f.get("continue")
   and "hosta" not in (f.get("refused_by") or {}) and f.get("job_id") == "job-fx2",
   "a build put over a queued finish: the job goes on, the finish's waits and skips stay behind (%s %s)"
   % (r, {x: f.get(x) for x in ("not_before", "continue", "refused_by")}))
E, k = claimed("fx3", host="deadhost")
T0 = 200 + 2 * 86400
apply(E, {"op": "cancel", "key": k, "by": "owner", "person": True, "at": T0})
apply(E, {"op": "put", "key": k, "entry": job("fx3", id="fx3-put2", job_id="job-fx3b", put_at=T0 + 3600)})
ok(not E[k].get("running_on") and "runs on" not in str(q.claimable(E[k], "otherhost", t=T0 + 3700)),
   "a cancel of a run last seen two days ago holds no new job to its host (%s)" % (E[k].get("running_on"),))
E, k = claimed("fx4")
E[k]["history"] = [{"i": i, "cls": "host", "host": "x", "outcome": "failed", "step": 1} for i in range(4)]
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
fin = job("fx4", id="fx4-fin", kind=q.FINISH, tip=SHA, finish={"by": "handed"}, needs=["finish-queue", "keep"])
r = apply(E, {"op": "put", "key": k, "entry": fin, "wake": "landed"})
ok(r == (True, "replaced") and not q.step_counted(E[k]), "a landing put over a built park: a budget of its own (%s)" % (r,))
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 400, "hw": 0})
apply(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "s"}})
r = settle(E, k, outcome="failed", cls="host", code="c")
ok(r == (True, "queued"), "  its first host failure queues it again, never parks it (%s)" % (r,))
E, k = claimed("fx5", host="pinbox", pin_kind="typed", pin_why="a live system only there")
E[k]["host"] = "pinbox"
apply(E, {"op": "put", "key": k, "entry": job("fx5", id="fx5-rep", by="owner"), "replace": True, "person": True})
r = settle(E, k, host="pinbox", outcome="failed", cls="wait", code="w")
ok(r == (True, "replaced") and E[k].get("host") == "pinbox" and E[k].get("pin_kind") == "typed",
   "a person's --replace of a --pin step keeps the pin at the old run's settle (%s %s)"
   % (r, {x: E[k].get(x) for x in ("host", "pin_kind", "prefer")}))
E, k = claimed("fx5b", host="builder")
apply(E, {"op": "put", "key": k, "entry": job("fx5b", id="fx5b-rep", by="owner"), "replace": True, "person": True})
settle(E, k, host="builder", outcome="failed", cls="host", code="c")
ok(E[k].get("prefer") == "builder" and E[k].get("freed_at") == 300,
   "  an unpinned replacement prefers the host it ran on, its grace from the settle (%s)"
   % ({x: E[k].get(x) for x in ("prefer", "freed_at")},))
E, k = claimed("fx6")
apply(E, {"op": "put", "key": k, "entry": job("fx6", id="fx6-next", by="sess-run", put_at=-600)})
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(E[k].get("freed_at") == 300 and E[k].get("prefer") == "laptop" and E[k].get("put_at") == -600,
   "a built settle's next step: freed_at at the run's end, so a peer waits out the grace (%s)" % (E[k].get("freed_at"),))
cards, events = [], []
real_card, real_event = q.card, q.event
q.card = lambda kind, key, e, why, **kw: cards.append(key)
q.event = lambda kind, **kw: events.append((kind, kw.get("key"), kw.get("result")))
try:
    class Stub:
        name = "scope:x"

        def __init__(self, entries):
            self.E = entries

        def entries(self):
            return self.E

        def do(self, ops, msg, defer=False):
            return ["moved", "set"][:len(ops)]
    E = {"a": job("ra", state="done", running_on="h", proof={"road": "cancelled"}, done_at=100, seen_at=100),
         "b": job("rb", state="running", running_on="h", claimed_by="h", claimed_at=100, seen_at=100, session="s")}
    q.reconcile_scope_retirements(Stub(E), {"h": {"why": "gone", "at": 500}})
finally:
    q.card, q.event = real_card, real_event
ok(cards == ["scope:x:b"] and events == [("scope-retired", "scope:x:b", "set")],
   "a scope's retirement reads each op's own result: the done job's hold has no card (%s %s)" % (cards, events))

print("  the build review's round 1 (2026-11-25): its confirmed findings")
E, k = claimed("g3")
nxt = job("g3", id="g3-next", by="sess-run")
apply(E, {"op": "put", "key": k, "entry": dict(nxt)})
settle(E, k, outcome="asked", code="ask")
before = copy.deepcopy(E)
r = apply(E, {"op": "put", "key": k, "entry": dict(nxt)})
ok(r == (False, "next recorded") and E == before and not q.stale(r[1]),
   "a replay of the held --next over the parked job: no refusal, nothing moves (%s)" % (r,))
E, k = claimed("g5", host="hostx")
apply(E, {"op": "cancel", "key": k, "by": "owner", "person": True, "at": 300})
apply(E, {"op": "put", "key": k, "entry": job("g5", id="g5-b", job_id="job-g5b", put_at=320)})
apply(E, {"op": "cancel", "key": k, "by": "owner", "person": True, "at": 330})
ok(E[k].get("running_on") == "hostx", "a cancel of a queued job held behind a live run keeps the hold (%s)" % E[k].get("running_on"))
apply(E, {"op": "put", "key": k, "entry": job("g5", id="g5-c", job_id="job-g5c", put_at=340)})
r = apply(E, {"op": "claim", "key": k, "host": "hosty", "at": 350})
ok(E[k].get("running_on") == "hostx" and r == (False, "busy on hostx"),
   "  so the next job is held there too, its sighting carried (%s %s)" % (r, E[k].get("seen_at")))
E, k = claimed("g7")
apply(E, {"op": "put", "key": k, "entry": job("g7", id="g7-next", by="sess-run", args=["--note", "old"])})
settle(E, k, outcome="failed", cls="host", code="c")
apply(E, {"op": "put", "key": k, "entry": job("g7", id="g7-rep", by="owner", args=["--note", "mine"]),
          "replace": True, "person": True})
ok(E[k]["id"] == "g7-rep" and not E[k].get("next"), "a person's --replace over a queued job drops an earlier --next (%s)" % E[k].get("next"))
E, k = claimed("g1", host="pinbox", pin_kind="typed", pin_why="a live system only there")
E[k]["host"] = "pinbox"
apply(E, {"op": "put", "key": k, "entry": job("g1", id="g1-next", by="sess-run", host="pinbox", pinned_why="held work",
                                              **{"from": "pinbox"})})
settle(E, k, host="pinbox", outcome="built", proof={"tip": SHA, "tip_on_origin": True})
ok(E[k].get("pin_kind") == "typed" and E[k].get("pin_why") == "a live system only there" and not E[k].get("pinned_why"),
   "a held pin to the typed pin's own host is no word against it at a built --next (%s)"
   % ({x: E[k].get(x) for x in ("host", "pin_kind", "pinned_why")},))
E, k = claimed("g11", host="hostx")
apply(E, {"op": "cancel", "key": k, "by": "owner", "person": True, "at": 300})
fb = job("g11", id="g11-fb", job_id="job-g11b", put_at=360)
r = apply(E, {"op": "resume", "key": k, "repo": str(REPO), "branch": branch("g11"), "copy_id": "g11-copy",
              "ceiling": "default", "cap": "high", "from": "laptop", "at": 360, "fallback": fb})
ok(r[0] and E[k].get("running_on") == "hostx", "a resume over a done job is held where its cancelled run may live (%s %s)"
   % (r, E[k].get("running_on")))
E = {"repo--g12": job("g12", branch=branch("g12-other"), state="done", lease_n=9, proof={"road": "landed"})}
apply(E, {"op": "put", "key": "repo--g12", "entry": job("g12", id="g12-b", job_id="job-g12b")})
ok(E["repo--g12"]["lease_n"] >= 9, "another branch's put over a done job carries its lease number (%s)" % E["repo--g12"]["lease_n"])
odd = {"x": job("g15", state="running", running_on=5, claimed_by=7, seen_at=now, claimed_at=now, **{"from": 3, "put_at": now})}
try:
    act = q.protocol_active(now, odd, {5: now, "hostw": now})
    ok(set(act) == {"hostw"}, "an entry's non-string host names no host for the switch (%s)" % act)
except Exception as x:
    ok(False, "an entry's non-string host names no host for the switch (%s)" % x)
E = {"repo--g19": job("g19", state="relayed", relayed_at=50)}
n = {f: v for f, v in job("g19", id="g19-local", put_at=100).items() if f not in ("job_id", "step", "step_since", "history", "lease_n")}
ok(apply(E, {"op": "put", "key": "repo--g19", "entry": n, "absent": True, "migration": "g19-local"}) == (False, "present"),
   "an absent put over a parked ledger job is refused present (migrate_local holds the copy, said)")
E = {"repo--g19": job("g19", state="done", proof={"road": "cancelled"})}
ok(apply(E, {"op": "put", "key": "repo--g19", "entry": n, "absent": True, "migration": "g19-local"}) == (True, "queued"),
   "  and taken over a done one, which migrate_local now reads as holding no run")

print("  the build review's round 2 (2026-11-25): its confirmed findings")
E, k = claimed("w2")
apply(E, {"op": "set", "key": k, "fields": {"state": "waiting"}})
r = apply(E, {"op": "put", "key": k, "entry": job("w2", id="w2-put2", by="sess-other")})
ok(r == (False, "claimed here"), "another session's put over a waiting job from its own host: claimed here, as today (%s)" % (r,))
E, k = claimed("w6", host="hostx")
apply(E, {"op": "put", "key": k, "entry": job("w6", id="w6-rep", by="owner"), "replace": True, "person": True})
E[k].update(state="queued", claimed_by=None, session="")   # a held queued job (a dead claim's re-put) with the replace
r = apply(E, {"op": "cancel", "key": k, "by": "sess-put", "at": 400})
ok(r == (True, "replaced") and E[k].get("running_on") == "hostx",
   "the putting session's cancel of a held queued job: the replacement keeps the hold (%s %s)" % (r, E[k].get("running_on")))
E, k = claimed("w7")
moves = []
q.apply_changes(E, [{"op": "put", "key": k, "entry": {f: v for f, v in job("w7", id="w7-rep", by="owner").items() if f != "job_id"},
                     "replace": True, "person": True}], moves)
held_lines = [m for m in moves if m.get("move") == "held"]
ok(held_lines and "job_id" not in held_lines[0] and held_lines[0].get("live_job") == "job-w7",
   "a held --replace with no job id of its own never names the live job as its job (%s)" % held_lines)
ok("parked" in str(q.claimable(job("w8", migrate_parked="scope=x"), "laptop")),
   "a local copy held behind its parked store job is no claim here")

print("  the landing review (2026-11-26): its confirmed findings")
E = {"repo--v1": job("v1", id="v1-putB", job_id="job-v1b")}
r = apply(E, {"op": "cancel", "key": "repo--v1", "person": True, "by": "owner", "job_id": "job-v1a", "cond": {"id": "v1-putA"}})
ok(r[0] is False and E["repo--v1"]["state"] == "queued", "a replayed cancel naming an older job never ends the newer one (%s)" % (r,))
r = apply(E, {"op": "prove", "key": "repo--v1", "job_id": "job-v1a", "proof": {"head": SHA}})
ok(r == (False, "another job") and E["repo--v1"]["state"] == "queued", "  nor does a late prove of it (%s)" % (r,))
E["repo--v1"].update(state=q.PARKED, park={"reason": "x", "cls": "person", "wake": "answer", "at": 1})
r = apply(E, {"op": "unpark", "key": "repo--v1", "wake": "answer", "cond": {"id": "v1-putA"}})
ok(r == (False, "moved") and E["repo--v1"]["state"] == q.PARKED, "  nor an unpark by a wake meant for an earlier put (%s)" % (r,))
ok(apply(E, {"op": "unpark", "key": "repo--v1", "wake": "answer", "job_id": "job-v1b", "cond": {"id": "v1-putB"}}) == (True, "queued"),
   "  while the word naming this job still acts")
E, k = claimed("v3", host="hostx")
apply(E, {"op": "cancel", "key": k, "by": "owner", "person": True, "at": 300})
apply(E, {"op": "put", "key": k, "entry": job("v3", id="v3-b", job_id="job-v3b", put_at=320)})
r = apply(E, {"op": "prove", "key": k, "proof": {"head": SHA}, "at": 330})
ok(r == (True, "done") and E[k].get("running_on") == "hostx", "a prove of a queued job held behind a live run keeps the hold, as cancel does (%s %s)"
   % (r, E[k].get("running_on")))
apply(E, {"op": "put", "key": k, "entry": job("v3", id="v3-c", job_id="job-v3c", put_at=340)})
r = apply(E, {"op": "claim", "key": k, "host": "hosty", "at": 350})
ok(r == (False, "busy on hostx"), "  so the next job is held there too (%s)" % (r,))
E, k = claimed("v4")
apply(E, {"op": "put", "key": k, "entry": job("v4", id="v4-next", by="sess-run", args=["--note", "step 2"])})
settle(E, k, outcome="asked", code="ask")
r = apply(E, {"op": "prove", "key": k, "proof": {"head": SHA}, "at": 400})
ok(r == (True, "queued") and E[k]["id"] == "v4-next" and E[k]["step"] == 2 and not E[k].get("next"),
   "a prove of a job with its --next waiting takes it as the next step, never drops it (%s %s)" % (r, E[k].get("id")))
ok(q.bad_args(job("v5", args=["--needs", "gpu,keep"], needs=["gpu", "keep"])) is None,
   "a typed keep on a ledger entry is the queue's own need, not a mismatch (bad_args)")


class _Loc:
    """A queue-local store holding one copy, parked behind its store job by an earlier sweep."""
    name, scope = "local=s", "s"

    def __init__(self, e):
        self.E, self.ops = {e["key"]: e}, []

    def entries(self):
        return dict(self.E)

    def _read(self):
        return dict(self.E)

    @contextlib.contextmanager
    def locked(self):
        yield

    def do(self, ops, why, defer=True):
        self.ops += ops
        return ["set"] * len(ops)


class _Down:
    name, url = "scope=s", "https://example.invalid/s.git"

    def entries(self):
        raise q.Unreachable("the store did not answer (a test)")


loc = _Loc(job("v2", migrate_parked="scope=s", migrate_held="parked there"))
saved = (q.local_stores, q.common.read_registry, q.scope_stores, q.scopes_by_word, q.common.confidential_scopes,
         q.features, q.records, q.event)
q.local_stores, q.common.read_registry = (lambda: [loc]), (lambda: ({"scopes": {}}, False))
q.scope_stores, q.scopes_by_word = (lambda reg: {"s": (_Down(), None)}), (lambda sc: {"s": ["s"]})
q.common.confidential_scopes, q.features, q.records = (lambda reg=None: {}), (lambda: {}), (lambda: {})
q.event = lambda kind, **kw: None
try:
    q.migrate_local("laptop")
finally:
    (q.local_stores, q.common.read_registry, q.scope_stores, q.scopes_by_word, q.common.confidential_scopes,
     q.features, q.records, q.event) = saved
cleared = [o for o in loc.ops if "migrate_parked" in (o.get("fields") or {}) and not o["fields"]["migrate_parked"]]
ok(not cleared, "a sweep whose store does not answer keeps the copy's parked hold (%s)" % loc.ops)

print("  finish-over-park: a person's finish put takes any parked build of its branch")
# cap park and held park: a person's finish put takes them (step_fresh + ledger_restart), while non-person,
# unattended, other-branch, and pre-park replayed puts stay refused busy parked
for code in ("vendor cap", "vendor held", "budget"):
    E, k = claimed("fop-" + code.replace(" ", "-"))
    E[k]["history"] = [{"i": i, "cls": "host", "host": "x", "outcome": "failed", "step": 1} for i in range(4)]
    E[k]["attempts"] = 4
    E[k]["park"] = {"reason": "its vendor build ended %s: 2 rounds" % code, "cls": "person", "code": code, "at": 500, "by": "node1", "wake": None}
    E[k]["state"] = q.PARKED
    E[k].pop("claimed_by", None)
    E[k].pop("running_on", None)
    fin = job("fop-" + code.replace(" ", "-"), id="fop-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"}, needs=["finish-queue", "keep"])
    # non-person put stays busy parked
    r_np = apply(E, {"op": "put", "key": k, "entry": dict(fin)})
    ok(r_np[0] is False and r_np[1].startswith("busy parked:") and E[k]["state"] == q.PARKED,
       "non-person finish over %s park: refused busy parked (%s)" % (code, r_np))
    # crafted person=True with unattended=True stays refused busy parked
    r_un = apply(E, {"op": "put", "key": k, "entry": dict(fin, unattended=True), "person": True})
    ok(r_un[0] is False and r_un[1].startswith("busy parked:") and E[k]["state"] == q.PARKED,
       "unattended person finish over %s park: refused busy parked (%s)" % (code, r_un))
    # replayed person put written before the park stays refused
    r_old = apply(E, {"op": "put", "key": k, "entry": dict(fin), "person": True, "queued_op_at": 499})
    ok(r_old[0] is False and "parked after this put was written" in r_old[1] and E[k]["state"] == q.PARKED,
       "replayed person finish from before %s park: refused (%s)" % (code, r_old))
    # attended person put replaces the park cleanly with a fresh step budget
    r_ok = apply(E, {"op": "put", "key": k, "entry": dict(fin), "person": True, "queued_op_at": 501})
    ok(r_ok == (True, "replaced") and E[k]["kind"] == q.FINISH and E[k]["state"] == "queued"
       and "park" not in E[k] and E[k]["attempts"] == 0 and not q.step_counted(E[k]),
       "person finish over %s park: replaced with fresh step budget (%s)" % (code, r_ok))

# a park holding work origin lacks (a held pin, an unpublished vendor snapshot) stays: the person's finish would land
# origin's tip and drop the park that records the work (the build review's round 1)
for held_kw, where in (({"host": "buildbox", "pinned_why": "its worktree there holds 2 commits origin lacks"}, "buildbox"),
                       ({"vendor_snapshot": {"ref": "refs/x", "sha": "b" * 40, "pushed": False}, "ran_on": "node2"}, "node2")):
    E, k = claimed("fop-held")
    E[k]["park"] = {"reason": "its budget is spent", "cls": "person", "code": "budget", "at": 500, "by": "node1", "wake": None}
    E[k]["state"] = q.PARKED
    E[k].pop("claimed_by", None)
    E[k].pop("running_on", None)
    E[k].update(held_kw)
    fin = job("fop-held", id="fop-held-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"}, needs=["finish-queue", "keep"])
    r_h = apply(E, {"op": "put", "key": k, "entry": dict(fin), "person": True, "queued_op_at": 501})
    ok(r_h[0] is False and r_h[1].endswith("(its work is held on %s, which origin lacks)" % where)
       and E[k]["state"] == q.PARKED and E[k].get("kind") != q.FINISH,
       "person finish over a park holding work on %s: refused, the park kept (%s)" % (where, r_h))
# the same held test over a typed pin's diverged hold, a built park at another tip, and a parked finish at another
# tip: a typed /finish's implicit --person never drops the work another host holds (the landing review's round 1)
OTHER = "c" * 40
for name, kind, code, tip, held_kw in (
        ("fop-div", None, "budget", SHA, {"host": "buildbox", "pin_kind": "typed",
                                          "pinned_why": "diverged work: its worktree there holds 2 local-only commits"}),
        ("fop-land", None, "land", OTHER, {"host": "buildbox", "pinned_why": "its worktree there holds 2 commits origin lacks"}),
        ("fop-ff", q.FINISH, "budget", OTHER, {"host": "buildbox", "pinned_why": "its worktree there holds 2 commits origin lacks"})):
    E, k = claimed(name, **({"kind": kind} if kind else {}))
    E[k].update(state=q.PARKED, tip=tip, park={"reason": "its budget is spent", "cls": "person", "code": code, "at": 500,
                                               "by": "node1", "wake": None}, **held_kw)
    E[k].pop("claimed_by", None)
    E[k].pop("running_on", None)
    r_x = apply(E, {"op": "put", "key": k, "entry": job(name, id=name + "-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"},
                                                        needs=["finish-queue", "keep"]), "person": True, "queued_op_at": 501})
    ok(r_x[0] is False and r_x[1].endswith("(its work is held on buildbox, which origin lacks)") and E[k]["state"] == q.PARKED
       and E[k].get("pinned_why") == held_kw["pinned_why"],
       "person finish over %s (%s park, tip %s): refused, the held work kept (%s)" % (name, code, tip[:4], r_x))
# the same park put from the host that holds the work: that worktree's tip is what lands, so the park is taken
E, k = claimed("fop-own")
E[k].update(state=q.PARKED, park={"reason": "its budget is spent", "cls": "person", "code": "budget", "at": 500, "by": "node1", "wake": None},
            host="laptop", pinned_why="its worktree there holds 2 commits origin lacks")
E[k].pop("claimed_by", None)
E[k].pop("running_on", None)
r_own = apply(E, {"op": "put", "key": k, "entry": job("fop-own", id="fop-own-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"},
                                                       needs=["finish-queue", "keep"], **{"from": "laptop"}), "person": True, "queued_op_at": 501})
ok(r_own == (True, "replaced"), "person finish from the host holding the park's work: replaced (%s)" % (r_own,))
# an unpublished snapshot with no host recorded still reads as held, in one word autofinish-run's reader takes
E, k = claimed("fop-anon")
E[k].update(state=q.PARKED, park={"reason": "its run ended: cap", "cls": "person", "code": "vendor cap", "at": 500, "by": "-", "wake": None},
            vendor_snapshot={"ref": "refs/x", "sha": "b" * 40, "pushed": False})
for f in ("claimed_by", "running_on", "ran_on"):
    E[k].pop(f, None)
r_an = apply(E, {"op": "put", "key": k, "entry": job("fop-anon", id="fop-anon-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"},
                                                      needs=["finish-queue", "keep"]), "person": True, "queued_op_at": 501})
ok(r_an[0] is False and r_an[1].endswith("(its work is held on its-builder, which origin lacks)"),
   "person finish over an unpublished snapshot with no host: refused, held on its-builder (%s)" % (r_an,))
# held-park-stale: a verified held_stale proof bound to this exact parked entry and finish tip lets parked_put take the
# put, the snapshot record leaving with the park; a stale or mismatched proof still refuses
E, k = claimed("fop-stale-ok")
E[k].update(state=q.PARKED, park={"reason": "its budget is spent", "cls": "person", "code": "budget", "at": 500, "by": "node1", "wake": None},
            vendor_snapshot={"ref": "refs/wip/claude/laptop/2026-11-02-fop-stale-ok", "sha": "b" * 40, "pushed": False},
            ran_on="node2")
for f in ("claimed_by", "running_on"):
    E[k].pop(f, None)
cur_ref = E[k]
proof_ok = q._held_sig(cur_ref, SHA, "node2")
saved = dict(cur_ref, vendor_snapshot={"ref": "refs/wip/b", "sha": "d" * 40, "pushed": True, "behind": False})
ok(all(q._held_sig(dict(saved, **x), SHA, "node2") != q._held_sig(saved, SHA, "node2") for x in (
    dict(vendor_snapshot_behind=True), dict(vendor_snapshot=dict(saved["vendor_snapshot"], behind=True)))),
   "a proof names whether the host may hold unsaved work, so a mark set after it voids it")
# mismatched id, tip, snap_sha, pinned_why or park_at keeps the refusal
for bad_field, bad_val in (("id", "other-id"), ("tip", "d" * 40), ("snap_sha", "e" * 40),
                           ("pinned_why", "other reason"), ("park_at", 501), ("held", "other-host")):
    bad_proof = dict(proof_ok, **{bad_field: bad_val})
    r_bad = apply(E, {"op": "put", "key": k, "entry": job("fop-stale-ok", id="fop-stale-bad", kind=q.FINISH, tip=SHA,
                                                          finish={"by": "typed"}, needs=["finish-queue", "keep"]),
                      "person": True, "queued_op_at": 501, "held_stale": bad_proof})
    ok(r_bad[0] is False and r_bad[1].endswith("(its work is held on node2, which origin lacks)") and E[k]["state"] == q.PARKED,
       "held_stale with mismatched %s keeps the refusal (%s)" % (bad_field, r_bad))
r_st = apply(E, {"op": "put", "key": k, "entry": job("fop-stale-ok", id="fop-stale-fin", kind=q.FINISH, tip=SHA,
                                                     finish={"by": "typed"}, needs=["finish-queue", "keep"]),
                 "person": True, "queued_op_at": 501, "held_stale": proof_ok})
ok(r_st == (True, "replaced") and E[k]["kind"] == q.FINISH and E[k]["state"] == "queued"
   and "vendor_snapshot" not in E[k],
   "held_stale matching proof replaces parked build, its snapshot record leaving with the park (%s)" % (r_st,))
# a hand-back park keeps place and rank over a person's put (handback_keep_held), but never the held pin a proof showed
# stale: the finish is not pinned to the host the proof cleared
E, k = claimed("fop-stale-hb")
E[k].update(state=q.PARKED, park={"reason": "its tip is held", "cls": q.HANDBACK_CLS, "code": "tip-held", "at": 500, "by": "node1", "wake": None},
            host="node2", pinned_why="commits origin lacks in its worktree here (bbbbbbbbbb)")
for f in ("claimed_by", "running_on", "pin_kind"):
    E[k].pop(f, None)
r_hb0 = apply(copy.deepcopy(E), {"op": "put", "key": k, "entry": job("fop-stale-hb", id="fop-stale-hb0", kind=q.FINISH, tip=SHA,
                                                                    finish={"by": "typed"}, needs=["finish-queue", "keep"]),
                                 "person": True, "queued_op_at": 501})
ok(r_hb0[0] is False and r_hb0[1].endswith("(its work is held on node2, which origin lacks)"),
   "hand-back park with a held pin, no proof: refused as held (%s)" % (r_hb0,))
r_hb = apply(E, {"op": "put", "key": k, "entry": job("fop-stale-hb", id="fop-stale-hb1", kind=q.FINISH, tip=SHA,
                                                     finish={"by": "typed"}, needs=["finish-queue", "keep"]),
                 "person": True, "queued_op_at": 501, "held_stale": q._held_sig(E[k], SHA, "node2")})
ok(r_hb[0] is True and E[k]["kind"] == q.FINISH and not E[k].get("host") and not E[k].get("pinned_why")
   and q.parked_work_held_on(E[k], {}) is None,
   "hand-back park, matching proof: the finish is taken and carries no stale held pin (%s %s %s)" % (r_hb, E[k].get("host"), E[k].get("pinned_why")))
# direct _snapshot_covered_by_origin check (stalecopy's per-path rule, no merge-tree: the oldest runner Mac's git)
hs_dir = T / "hs-replay"
if hs_dir.exists():
    shutil.rmtree(hs_dir)
hs_dir.mkdir(parents=True)
def _hgit(*a):
    return subprocess.run(["git", "-C", str(hs_dir), *a], capture_output=True, text=True, check=True).stdout.strip()
_hgit("init", "-b", "main")
_hgit("config", "user.name", "test")
_hgit("config", "user.email", "t@t")
_hgit("remote", "add", "origin", str(hs_dir))
(hs_dir / "code.py").write_text("v = 1\n")
_hgit("add", ".")
_hgit("commit", "-m", "base")
hs_base = _hgit("rev-parse", "HEAD")
# snapshot: updates code.py and adds a docs/handoff brief
_hgit("checkout", "-q", "-b", "snap", hs_base)
(hs_dir / "code.py").write_text("v = 2\n")
(hs_dir / "docs/handoff").mkdir(parents=True)
(hs_dir / "docs/handoff/2026-12-19-x.md").write_text("brief\n")
_hgit("add", ".")
_hgit("commit", "-m", "snap")
hs_snap = _hgit("rev-parse", "HEAD")
# curated origin tip: updates code.py to v = 2 and drops the brief
_hgit("checkout", "-q", "-b", "curated", hs_base)
(hs_dir / "code.py").write_text("v = 2\n")
_hgit("add", ".")
_hgit("commit", "-m", "curated")
hs_origin = _hgit("rev-parse", "HEAD")
# true hold snapshot: adds extra code outside docs/handoff
_hgit("checkout", "-q", "-b", "extra", hs_base)
(hs_dir / "code.py").write_text("v = 2\n")
(hs_dir / "extra.py").write_text("more = 1\n")
_hgit("add", ".")
_hgit("commit", "-m", "extra")
hs_extra = _hgit("rev-parse", "HEAD")
ok(q._snapshot_covered_by_origin(hs_dir, hs_origin, hs_snap) is True,
   "_snapshot_covered_by_origin: curated rewrite adding only docs/handoff is covered")
ok(q._snapshot_covered_by_origin(hs_dir, hs_origin, hs_extra) is False,
   "_snapshot_covered_by_origin: snapshot adding code outside docs/handoff is not covered")
# unpushed vendor_snapshot lacking a valid 40-hex sha fails closed (never falls into else branch)
from unittest.mock import patch
with patch.object(q, "_fetch_ref_sha", return_value=hs_origin), \
        patch.object(q, "_probe_held_host_tip", return_value=hs_origin) as m_probe, \
        patch.object(q, "no_origin", return_value=False):
    bad_snap = {"id": "e1", "job_id": "j1", "state": q.PARKED, "park": {"at": 500, "code": "cap", "cls": "person"},
                "vendor_snapshot": {"ref": "refs/wip/br", "pushed": False}, "ran_on": "buildbox"}
    ok(q.held_park_stale(hs_dir, "br", hs_origin, bad_snap) is None and m_probe.call_count == 0,
       "held_park_stale fails closed when unpushed vendor_snapshot has no valid 40-hex sha")
# held-park-stale D1-B: a fix round that reverts or deletes round-1 work the curated tip still holds is a true hold.
# M0 holds f and lib.py; R1 (origin's branch, pushed) adds dbg.py and two lines; the held commits remove all of it (hr_del,
# netting to nothing from M0) or drop one of the two lines (hr_part); main moves to M1; C, origin's curated tip, is R1 picked onto M1
hr_dir = T / "hs-revert"
if hr_dir.exists():
    shutil.rmtree(hr_dir)
hr_dir.mkdir(parents=True)
def _rgit(*a):
    return subprocess.run(["git", "-C", str(hr_dir), *a], capture_output=True, text=True, check=True).stdout.strip()
def _rcommit(msg, files=(), rm=()):
    for name, text in files:
        (hr_dir / name).parent.mkdir(parents=True, exist_ok=True)
        (hr_dir / name).write_text(text)
    for name in rm:
        _rgit("rm", "-q", name)
    _rgit("add", "-A")
    _rgit("commit", "-q", "-m", msg)
    return _rgit("rev-parse", "HEAD")
_rgit("init", "-q", "-b", "main")
_rgit("config", "user.name", "test")
_rgit("config", "user.email", "t@t")
_rgit("remote", "add", "origin", str(hr_dir))
hr_m0 = _rcommit("M0", [("f", "f\n"), ("lib.py", "a = 1\nb = 2\n")])
_rgit("checkout", "-q", "-b", "br", hr_m0)
hr_r1 = _rcommit("R1", [("dbg.py", "dbg = 1\n"), ("lib.py", "a = 1\ndbg = True\nL2 = 2\nb = 2\n")])
hr_del = _rcommit("fix: remove dbg", [("lib.py", "a = 1\nb = 2\n")], rm=("dbg.py",))
_rgit("checkout", "-q", "-B", "part", hr_r1)
hr_part = _rcommit("fix: drop L2", [("lib.py", "a = 1\ndbg = True\nb = 2\n")])
_rgit("checkout", "-q", "-B", "brief", hr_r1)
hr_brief = _rcommit("fix round brief", [("docs/handoff/2026-12-21-br.md", "brief\n")])
_rgit("checkout", "-q", "main")
hr_m1 = _rcommit("M1", [("f", "f\ng\n")])
_rgit("checkout", "-q", "-B", "cur", hr_m1)
_rgit("cherry-pick", hr_r1)
hr_c = _rgit("rev-parse", "HEAD")
_rgit("checkout", "-q", "main")
ok(_rgit("diff", "--name-only", hr_m0, hr_del) == "", "(fixture: the dbg.py fix round nets to nothing from M0)")
# no value origin's branch held here: the merge base, and its backstop reads the touched-and-reverted paths as unread
ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_del) is False,
   "_snapshot_covered_by_origin: a revert of curated work with no seen value is unread, never covered")
# origin's branch held R1, then the curated C replaced it (the tracking ref's reflog): judged from R1
_rgit("update-ref", "refs/remotes/origin/br", hr_r1)
_rgit("update-ref", "refs/remotes/origin/br", hr_c)
ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_del, "br") is False,
   "_snapshot_covered_by_origin: deleting dbg.py and its line, which origin's curated tip holds, is not covered")
ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_part, "br") is False,
   "_snapshot_covered_by_origin: a partial revert inside one file is not covered")
ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_brief, "br") is True,
   "_snapshot_covered_by_origin: a fix round adding only a docs/handoff brief over R1 is covered")
def _hr_fetch(snap, br="br"):
    def f(repo, ref, want=None, end=None):
        if ref == "refs/heads/" + br:
            return hr_c if want in (None, hr_c) else ""
        return hr_m1 if ref == "refs/heads/main" else snap if ref == "refs/wip/" + br else ""
    return f
# br2: this host's reflog never saw R1, only the seed it pushed (M0) before the curated C: the held commits are judged
# from M0, where R1's add and the fix round's removal net to nothing, so the backstop must read them (round 1's S2)
_rgit("update-ref", "refs/remotes/origin/br2", hr_m0)
_rgit("update-ref", "refs/remotes/origin/br2", hr_c)
ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_del, "br2") is False,
   "_snapshot_covered_by_origin: a reflog holding only the seed reads the dbg.py revert as unread, never covered")
ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_brief, "br2") is True,
   "_snapshot_covered_by_origin: a reflog holding only the seed still covers a brief-only fix round")
for br_hr, cases in (("br", (("dbg.py removed", hr_del, None), ("partial revert", hr_part, None), ("brief only", hr_brief, "proof"))),
                     ("br2", (("dbg.py removed, seed-only reflog", hr_del, None), ("brief only, seed-only reflog", hr_brief, "proof")))):
    for road in ("refs/wip", "host tip"):
        for label, snap, want in cases:
            cur_hr = {"id": "e-hr", "job_id": "j-hr", "state": q.PARKED, "host": "buildbox",
                      "park": {"at": 500, "code": "cap", "cls": "person"}}
            cur_hr["pinned_why"] = ("commits origin lacks in its worktree here (%s)" % snap[:10] if road == "refs/wip"
                                    else "diverged work: here %s, origin %s" % (snap[:7], hr_c[:7]))
            with patch.object(q, "_fetch_ref_sha", side_effect=_hr_fetch(snap if road == "refs/wip" else "", br_hr)), \
                    patch.object(q, "_probe_held_host_tip", return_value=(snap if road == "host tip" else None)), \
                    patch.object(q, "no_origin", return_value=False):
                got = q.held_park_stale(hr_dir, br_hr, hr_c, cur_hr)
            ok((got is None) if want is None else (isinstance(got, dict) and got.get("tip") == hr_c),
               "held_park_stale on the %s road, %s: %s" % (road, label, "refusal stands" if want is None else "proof"))
# a branch name made again on origin from a newer main: this host's reflog keeps life 1's R3 (old.py), whose held copy
# is R3 plus a brief, and life 2's L2 (new.py) lacks old.py. stalecopy's guard: origin's own change touches none of the
# copy's paths, so no verdict (round 2), never "covered" from R3
_rgit("checkout", "-q", "-B", "life1", hr_m0)
hr_r3 = _rcommit("life 1", [("old.py", "old = 1\n")])
hr_s3 = _rcommit("life 1 brief", [("docs/handoff/2026-12-21-br3.md", "brief\n")])
_rgit("checkout", "-q", "-B", "life2", hr_m1)
hr_l2 = _rcommit("life 2", [("new.py", "new = 1\n")])
_rgit("checkout", "-q", "main")
_rgit("update-ref", "refs/remotes/origin/br3", hr_r3)
_rgit("update-ref", "refs/remotes/origin/br3", hr_l2)
ok(q._snapshot_covered_by_origin(hr_dir, hr_l2, hr_s3, "br3") is None,
   "_snapshot_covered_by_origin: a branch name made again on origin keeps the old life's reflog: no verdict, never covered")
# the same with a path both lives touch (each adds its CHANGELOG line): sharing a path proves nothing, origin's tip
# must hold life 1's own change by content (round 3)
_rgit("checkout", "-q", "-B", "life1b", hr_m0)
hr_r4 = _rcommit("life 1b", [("old.py", "old = 1\n"), ("CHANGELOG.md", "- life 1\n")])
hr_s4 = _rcommit("life 1b brief", [("docs/handoff/2026-12-21-br4.md", "brief\n")])
_rgit("checkout", "-q", "-B", "life2b", hr_m1)
hr_l4 = _rcommit("life 2b", [("new.py", "new = 1\n"), ("CHANGELOG.md", "- life 2\n")])
_rgit("checkout", "-q", "main")
_rgit("update-ref", "refs/remotes/origin/br4", hr_r4)
_rgit("update-ref", "refs/remotes/origin/br4", hr_l4)
ok(q._snapshot_covered_by_origin(hr_dir, hr_l4, hr_s4, "br4") is None,
   "_snapshot_covered_by_origin: a branch made again whose lives share a CHANGELOG still gives no verdict")
# the shapes a dispatched copy really has (the fix round's build review, round 1): it merged main after the value origin
# held, its own round rewrote a line of R1's that the curated tip then took, and its CHANGELOG entry carries a blank line
_lib = "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n"
def _seen(br, *vals):
    for v in vals:
        _rgit("update-ref", "refs/remotes/origin/" + br, v)
    return br
def _covered(tip, snap, br, want, why):
    got = q._snapshot_covered_by_origin(hr_dir, tip, snap, br)
    ok(got is True if want else got is not True, "_snapshot_covered_by_origin: %s (%s)" % (why, got))
_rgit("checkout", "-q", "-B", "mbase", hr_m1)
mg_0 = _rcommit("base", [("lib2.py", _lib), ("CHANGELOG.md", "# log\n\n- old\n")])
mg_1 = _rcommit("main 1", [("g", "g\n"), ("lib2.py", _lib + "main1 = 1\n")])
mg_2 = _rcommit("main 2", [("lib2.py", _lib.replace("d = 4\n", "d = 4\nmain2 = 2\n") + "main1 = 1\n")])
_feat = lambda text, n=1: text.replace("a = 1\n", "a = 1\nfeat = %d\n" % n)
_rgit("checkout", "-q", "-B", "mr1", mg_0)
mg_r = _rcommit("R1", [("feat.py", "x = 1\n"), ("lib2.py", _feat(_lib))])
_rgit("merge", "-q", "--no-edit", mg_1)
mg_s = _rcommit("brief", [("docs/handoff/2026-12-22-mg.md", "brief\n")])
mg_del = _rcommit("fix: remove feat.py", rm=("feat.py",))
_rgit("checkout", "-q", "-B", "mevil", mg_r)
_rgit("merge", "-q", "--no-commit", "--no-ff", mg_1)
mg_evil = _rcommit("merge that drops main's line", [("lib2.py", _feat(_lib))])
_rgit("checkout", "-q", "-B", "mc1", mg_1)
mg_c1 = _rcommit("curated on main 1", [("feat.py", "x = 1\n"), ("lib2.py", _feat(_lib + "main1 = 1\n"))])
_rgit("checkout", "-q", "-B", "mc2", mg_2)
mg_c2 = _rcommit("curated on main 2", [("feat.py", "x = 1\n"), ("lib2.py", _feat(_lib.replace("d = 4\n", "d = 4\nmain2 = 2\n") + "main1 = 1\n"))])
_rgit("update-ref", "refs/heads/main", mg_2)
_covered(mg_c1, mg_s, _seen("mg1", mg_r, mg_c1), True, "a copy that merged main after R1 is covered")
_covered(mg_c1, mg_s, _seen("mg2", mg_0, mg_c1), True, "the same from a reflog holding only the seed")
_covered(mg_c2, mg_s, _seen("mg3", mg_r, mg_c2), True, "a merge of main names no path of its own, though main moved the file since")
_covered(mg_c2, mg_s, "mg-none", True, "the same with no seen value, from the merge base")
_covered(mg_c1, mg_del, _seen("mg4", mg_r, mg_c1), False, "a delete after the merge of main is a true hold")
_covered(mg_c2, mg_evil, _seen("mg5", mg_r, mg_c2), False, "a merge that dropped main's line is a true hold")
_covered(mg_c2, mg_evil, "mg-none", False, "the same with no seen value")
_rgit("update-ref", "refs/heads/main", hr_m1)
_rgit("checkout", "-q", "-B", "mr2", mg_r)
mg_rw = _rcommit("the held round rewrites R1's line", [("lib2.py", _feat(_lib, 2)), ("docs/handoff/2026-12-22-rw.md", "brief\n")])
_rgit("checkout", "-q", "-B", "mc3", mg_1)
mg_c3 = _rcommit("curated with the rewrite", [("feat.py", "x = 1\n"), ("lib2.py", _feat(_lib + "main1 = 1\n", 2))])
_covered(mg_c3, mg_rw, _seen("mg6", mg_r, mg_c3), False, "a held round that rewrote R1's own line, a line of the tip's own in that file: it may be the old one, reworded")
with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: mg_1 if ref == "refs/heads/main" else ""):
    _covered(mg_c3, mg_rw, _seen("mg6", mg_r, mg_c3), True, "the same where that line is main's: the rewrite, curated since, is covered")
_covered(mg_c1, mg_rw, _seen("mg7", mg_r, mg_c1), False, "the same where the tip still holds R1's line is a true hold")
# a copy that merged main after R1, main having changed the same files again since: main's own lines are no held work,
# while a line of the branch's that the merge dropped, or an emptied file, is
def _rmerge(ref, files):
    _rgit("merge", "-q", "--no-commit", "--no-ff", "-s", "ours", ref)
    _rgit("checkout", "-q", ref, "--", "g", "lib2.py")
    return _rcommit("merge main", files)
_cl = lambda *entries: "# log\n\n" + "".join("- %s\n" % e for e in entries)
_rgit("checkout", "-q", "-B", "mm", mg_1)
mm_1 = _rcommit("main 1b", [("CHANGELOG.md", _cl("main 1", "old")), ("new.py", "n = 1\nm = 2\n")])
mm_2 = _rcommit("main 2b", [("CHANGELOG.md", _cl("main 2", "main 1", "old")), ("g", "g2\n")])
mm_f = [("feat.py", "x = 1\n"), ("lib2.py", _feat(_lib + "main1 = 1\n"))]
_rgit("checkout", "-q", "-B", "mmc", mm_2)
mm_c = _rcommit("curated, no entry of its own", mm_f)
mm_g = _rcommit("a later round on the tip edits g", [("g", "g2\nmine\n")])
_rgit("checkout", "-q", "-B", "mmcl", mm_c)
mm_cl = _rcommit("curated, its entry", [("CHANGELOG.md", _cl("mine", "main 2", "main 1", "old"))])
_rgit("checkout", "-q", "-B", "mmr", mg_r)
mm_s = _rmerge(mm_1, [("CHANGELOG.md", _cl("main 1", "old")), ("new.py", "n = 1\nm = 2\n"), mm_f[1]])
mm_e = _rcommit("the held round empties main's new file", [("new.py", "")])
_rgit("checkout", "-q", "-B", "mmr2", mg_r)
mm_r = _rcommit("R1's entry", [("CHANGELOG.md", _cl("mine", "old"))])
mm_sl = _rmerge(mm_1, [("CHANGELOG.md", _cl("mine", "main 1", "old")), ("new.py", "n = 1\nm = 2\n"), mm_f[1]])
_rgit("checkout", "-q", "-B", "mmr3", mm_r)
mm_sd = _rmerge(mm_1, [("CHANGELOG.md", _cl("main 1", "old")), ("new.py", "n = 1\nm = 2\n"), mm_f[1]])
_rgit("checkout", "-q", "-B", "mmn", mm_r)
mm_n = _rcommit("a later round on R1", [("more.py", "m = 1\n")])
_rgit("checkout", "-q", "-B", "mmd", mg_0)
_rcommit("an unseen round", mm_f[:1] + [("g", "dbg\n")])
_rcommit("the held round undoes g", rm=("g",))
mm_u = _rmerge(mm_1, [("CHANGELOG.md", _cl("main 1", "old")), ("new.py", "n = 1\nm = 2\n"), ("lib2.py", _lib + "main1 = 1\n")])
_rgit("checkout", "-q", "-B", "mmx", mm_1)
mm_cu = _rcommit("curated from the unseen round", mm_f[:1] + [("g", "dbg\ng\n")])
_rgit("checkout", "-q", "-B", "mmp", mg_1)
mm_p1 = _rcommit("pushed round 1", [("dbg.py", "d = 1\n"), ("k.py", "k = 1\n")])
mm_p2 = _rcommit("pushed round 2 deletes dbg.py", rm=("dbg.py",))
mm_ps = _rcommit("brief", [("docs/handoff/2026-12-22-mm.md", "brief\n")])
_rgit("checkout", "-q", "-B", "mmpc", mm_1)
mm_pc = _rcommit("a tip made from round 1", [("dbg.py", "d = 1\n"), ("k.py", "k = 1\n")])
mm_pk = _rcommit("a tip made from round 2", rm=("dbg.py",))
with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: mm_2 if ref == "refs/heads/main" else ""):
    _covered(mm_c, mm_s, _seen("mm1", mg_r, mm_c), True, "main changed a file again after the copy merged it")
    _covered(mm_c, mm_s, "mm-none", True, "the same with no seen value")
    _covered(mm_g, mm_s, _seen("mm1g", mg_r, mm_g), True, "a merge of main touches no path of its own (log -c, never -m), though the tip's round did")
    _covered(mm_g, mm_s, "mm-none", False, "the same with no seen value waits: the tip's round may be work a rewrite here dropped")
    _covered(mm_cl, mm_sl, _seen("mm2", mm_r, mm_cl), True, "R1's CHANGELOG entry beside two of main's")
    _covered(mm_cl, mm_sl, _seen("mm3", mg_0, mm_cl), True, "the same from a reflog holding only the seed")
    _covered(mg_r, mm_s, _seen("mm4", mg_r), True, "a copy whose only new commit merges a newer main")
    _covered(mm_cl, mm_sd, _seen("mm5", mm_r, mm_cl), False, "a merge that dropped R1's own entry is a true hold")
    _covered(mm_n, mm_sd, _seen("mm6", mm_r, mm_n), False, "the same on a tip that descends from R1")
    _covered(mm_c, mm_e, _seen("mm7", mg_r, mm_c), False, "a held commit that empties a file main added is a true hold")
    _covered(mm_cu, mm_u, _seen("mm8", mg_0, mm_cu), False, "an unseen round's change undone, then main merged, is a true hold")
    _covered(mm_pc, mm_ps, _seen("mm9", mm_p1, mm_p2, mm_pc), False, "a file one pushed round added and a later one deleted, back on the tip")
    _covered(mm_pk, mm_ps, _seen("mm10", mm_p1, mm_p2, mm_pk), True, "the same on a tip that keeps the delete")
_log = lambda *entries: "# log\n\n" + "".join("- %s\n\n" % e for e in entries)
_rgit("checkout", "-q", "-B", "ml0", mg_1)
ml_0 = _rcommit("log base", [("CHANGELOG.md", _log("old"))])
ml_1 = _rcommit("main's entry", [("CHANGELOG.md", _log("main's", "old"))])
_rgit("checkout", "-q", "-B", "ml2", ml_0)
ml_s = _rcommit("held entry", [("CHANGELOG.md", _log("mine", "old"))])
_rgit("checkout", "-q", "-B", "ml3", ml_1)
ml_c = _rcommit("curated entry", [("CHANGELOG.md", _log("mine", "main's", "old"))])
_ml = lambda repo, ref, want=None, end=None: ml_1 if ref == "refs/heads/main" else ""
with patch.object(q, "_fetch_ref_sha", side_effect=_ml):
    _covered(ml_c, ml_s, "ml-none", True, "a CHANGELOG entry with a blank line is covered though main added a blank line too")
    _covered(ml_1, ml_s, "ml-none", False, "the same entry on a tip that lacks it is a true hold")
# judged from main as the copy sits on it (_held_over_main): what a round undid is a hold only where the tip still has it
_li = lambda **k: "".join((k.get("l%d" % i) or "l%d = 0" % i) + "\n" for i in range(12))
def _on(ref, msg, files=(), rm=()):
    _rgit("checkout", "-q", "-f", "-B", "mn", ref)
    return _rcommit(msg, files, rm)
_k = ("k.py", "k = 1\n")
mn_0 = _on(mg_0, "base", [("w.py", _li()), ("CHANGELOG.md", _cl("old"))])
mn_1 = _on(mn_0, "main 1", [("w.py", _li(l0="l0 = main")), ("CHANGELOG.md", _cl("main 1", "old")), ("new.py", "n = 1\n")])
mn_t = _on(mn_1, "main takes R1", [("w.py", _li(l0="l0 = main", l5="bad()")), ("dbg.py", "d = 1\n"), _k])
mn_2 = _on(mn_t, "main 2", [("CHANGELOG.md", _cl("main 2", "main 1", "old"))])
mn_c = _on(mn_2, "the branch goes on", [("next.py", "n\n")])
mn_r = _on(mn_0, "R1", [("w.py", _li(l5="bad()")), ("dbg.py", "d = 1\n"), _k])
mn_s = _on(mn_r, "the held round undoes both", [("w.py", _li())], rm=("dbg.py",))
_rgit("merge", "-q", "--no-edit", mn_1)
mn_sm = _rgit("rev-parse", "HEAD")
mn_e = _on(mn_0, "R1's entry", [_k, ("CHANGELOG.md", _cl("mine", "old"))])
mn_w = _on(mn_e, "the held round rewords it", [("CHANGELOG.md", _cl("mine, reworded", "old"))])
_on(mn_e, "the copy merges main 1", [("CHANGELOG.md", _cl("mine", "main 1", "old")), ("w.py", _li(l0="l0 = main")), ("new.py", "n = 1\n")])
mn_em = _rgit("commit-tree", "HEAD^{tree}", "-p", mn_e, "-p", mn_1, "-m", "Merge main")
mn_wm = _on(mn_em, "and rewords it", [("CHANGELOG.md", _cl("mine, reworded", "main 1", "old"))])
mn_cw = _on(mn_2, "curated", [_k, ("CHANGELOG.md", _cl("mine, reworded", "main 2", "main 1", "old"))])
mn_p2 = _on(mn_e, "pushed round 2 drops its entry", [("CHANGELOG.md", _cl("old"))])
mn_p = _on(mn_p2, "the held round writes another", [("CHANGELOG.md", _cl("mine, reworded", "old"))])
_on(mn_e, "a debug line", [("w.py", _li(l3="dbg()"))])
mn_g = _rcommit("the held round takes it out again", [("w.py", _li())])
mn_cg = _on(mn_2, "curated from R1", [_k, ("CHANGELOG.md", _cl("mine", "main 2", "main 1", "old"))])
mn_x = _on(mn_em, "the held round deletes main's file", rm=("w.py",))
mn_z = _on(mn_em, "the held round empties the file main added", [("new.py", "")])
mn_c1 = _on(mn_1, "curated on main 1", [_k, ("CHANGELOG.md", _cl("mine", "main 1", "old"))])
with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: mn_2 if ref == "refs/heads/main" else ""):
    _covered(mn_c, mn_s, "mn-none", False, "an undone round that main itself took is a true hold")
    _covered(mn_c, mn_sm, _seen("mn1", mn_0, mn_c), False, "the same once the copy merged an older main")
    _covered(mn_cw, mn_w, _seen("mn2", mn_e, mn_cw), True, "a reworded CHANGELOG entry beside main's")
    _covered(mn_cw, mn_wm, _seen("mn3", mn_e, mn_cw), True, "the same in a copy that merged main first")
    _covered(mn_cw, mn_p, _seen("mn4", mn_e, mn_p2, mn_cw), True, "a pushed line a later pushed round dropped, gone from the tip")
    _covered(mn_cg, mn_g, _seen("mn5", mn_e, mn_cg), True, "a held line put in and taken out, main having changed the file")
    _covered(mn_cg, mn_x, _seen("mn6", mn_e, mn_cg), False, "a held delete of a file main changed")
    _covered(mn_c1, mn_z, _seen("mn7", mn_e, mn_c1), False, "a held commit that empties a file main added")
    # (R1's w.py, the tip's): each undone by the held round and still on the tip, which edited the lines around it
    for i, (r1w, tipw, what) in enumerate((
            (_li(l3="l4 = 0", l4="l3 = 0"), _li(l3="l4 = 0", l4="l3 = 0", l5="l5 = c"), "a move"),
            (_li(l5="l5 = 0\nbad()"), _li(l5="l5 = c\nbad()", l6="l6 = c"), "an added line"),
            (_li().replace("l3 = 0\n", ""), _li(l4="l4 = c").replace("l3 = 0\n", ""), "a dropped line"),
            (_li(l3="bad()", l8="bad(8)"), _li(l3="bad()"), "one of two lines"),
            (_li(l5="l5 = 0\nretry(5)"), _li(l5="l5 = 0\nretry(7)"), "an added line, since reworded,"),
            (_li() + "def f():\n    return 1\n", _li() + "if X:\n    def f():\n        return 1\n", "a function, since re-indented,"),
            (_li(l5="l5 = 0\nl1 = 0"), _li(l5="l5 = c\nl1 = 0", l6="l6 = c"), "a second copy of a line, both neighbours edited,"))):
        r = _on(mn_0, "R1", [_k, ("w.py", r1w)])
        s = _rcommit("undone", [("w.py", _li())])
        c = _on(mn_0, "curated from R1", [_k, ("w.py", tipw)])
        _covered(c, s, _seen("mnu%d" % i, r, c), False, "%s the held round undid, still on the tip" % what)
    r = _on(mn_0, "R1", [_k, ("w.py", _li(l5="l5 = 0\nretry(5)"))])
    _rcommit("undone", [("w.py", _li())])
    _rgit("merge", "-q", "--no-edit", mn_1)
    s = _rgit("rev-parse", "HEAD")
    c = _on(mn_1, "curated from R1", [_k, ("w.py", _li(l0="l0 = main", l5="l5 = 0\nretry(7)"))])
    _covered(c, s, _seen("mnm", r, c), False, "a reworded line the held round undid, the copy having merged main since")
    c = _on(mn_1, "curated from the undo", [_k])
    _covered(c, s, _seen("mnn", r, c), True, "the same on a tip that took the undo")
    r = _on(mn_0, "R1", [_k, ("dbg.py", "d = 1\n")])
    s = _rcommit("undone", rm=("dbg.py",))
    c = _on(mn_0, "curated from R1", [_k, ("dbg.py", "debug = 2\n")])
    _covered(c, s, _seen("mnf", r, c), False, "a file the held round deleted, reworded on the tip")
    # the 2026-12-23 brief's D1-A: a file the held round deleted, on the tip under another name, whatever it holds there
    _note = "docs/handoff/2026-12-23-ren.md"
    r = _on(mn_0, "R1", [_k, ("dbg.py", "d = 1\n"), (_note, "brief\n")])
    s = _rcommit("the held round deletes dbg.py", rm=("dbg.py",))
    for i, (files, want, what) in enumerate((
            ([_k, ("debug.py", "d = 1\n")], False, "a file the held round deleted, renamed on the tip"),
            ([_k, ("debug.py", "debug = 2\n")], False, "the same, rewritten there too"),
            ([_k, ("docs/handoff/2026-12-23-tip.md", "brief\n")], True, "a deleted file, the tip adding only a brief"),
            ([_k], True, "a deleted file, the tip adding nothing the copy lacks"))):
        for j, base in enumerate((mn_0, mn_1)):   # mn_1: main's own new.py, which the copy lacks, is no file the tip adds
            c = _on(base, "curated", files)
            for br in ("mn-none", _seen("mnr%d%d" % (i, j), r, c), _seen("mns%d%d" % (i, j), mn_0, c)):
                _covered(c, s, br, want, "%s (main %d, %s)" % (what, j, br))
    r1 = _on(mn_0, "R1", [_k, (_note, "brief\n")])
    s = _rcommit("the held round deletes main's file", rm=("w.py",))
    c = _on(mn_0, "curated", [_k, ("w2.py", _li())], rm=("w.py",))
    _covered(c, s, "mn-none", False, "a file of main's the held round deleted, renamed on the tip")
    c = _on(mn_0, "curated", [_k], rm=("w.py",))
    _covered(c, s, "mn-none", True, "the same on a tip that took the delete")
    s = _on(r1, "the held round renames it", [("w2.py", _li())], rm=("w.py",))
    c = _on(mn_0, "curated", [_k, ("w2.py", _li())], rm=("w.py",))
    _covered(c, s, "mn-none", True, "the held round's own rename, which the tip took")
    s = _on(r1, "the held round deletes only its brief", rm=(_note,))
    c = _on(mn_0, "curated, then a later round", [_k, ("later.py", "l\n")])
    _covered(c, s, _seen("mnb", r1, c), True, "a tip that adds a file where the copy deleted a brief alone")
    _on(r1, "R1 again", [("k2.py", "k = 2\n")])
    _rgit("merge", "-q", "--no-commit", "--no-ff", mn_1)
    _rgit("rm", "-q", "-f", "new.py")
    s = _rcommit("a merge that leaves main's new file out")
    c = _on(mn_1, "curated", [_k, ("k2.py", "k = 2\n"), ("new2.py", "n = 1\n")], rm=("new.py",))
    _covered(c, s, "mn-none", False, "a file of main's the copy's merge left out, renamed on the tip")
    r = _on(mn_0, "R1", [_k, ("dbg", "d = 1\n")])
    s = _rcommit("the held round deletes dbg", rm=("dbg",))
    m = _on(mn_0, "main adds a folder of that name", [("dbg/x.py", "x = 1\n")])
    c = _on(m, "curated from R1", [_k, ("debug", "d = 1\n")])
    _rgit("checkout", "-q", "-f", "-B", "mn", s)
    _rgit("merge", "-q", "--no-edit", m)
    s = _rgit("rev-parse", "HEAD")
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: m if ref == "refs/heads/main" else ""):
        for br in ("mn-none", _seen("mnt", r, c), _seen("mnts", mn_0, c)):
            _covered(c, s, br, False, "a deleted file renamed on the tip, a folder of main's under its old name (%s)" % br)
    _on(mn_0, "R1", [_k])
    _rgit("update-index", "--chmod=+x", "w.py")
    _rgit("commit", "-q", "-m", "R1's exec bit")
    r = _rgit("rev-parse", "HEAD")
    s = _rgit("commit-tree", _on(mn_0, "undone", [_k]) + "^{tree}", "-p", r, "-m", "undone")
    c = _rgit("commit-tree", r + "^{tree}", "-p", mn_0, "-m", "curated from R1")
    _covered(c, s, _seen("mnx", r, c), False, "an exec bit the held round took off, still on the tip")
    _on(mn_0, "R1", [_k, ("w.py", _li(l5="mine"))])
    _rgit("update-index", "--chmod=+x", "w.py")
    _rgit("commit", "-q", "--amend", "-m", "R1's line and exec bit")
    r = _rgit("rev-parse", "HEAD")
    s = _rgit("commit-tree", _on(mn_0, "reworded, bit off", [_k, ("w.py", _li(l5="mine, reworded"))]) + "^{tree}", "-p", r, "-m", "reworded")
    _rgit("update-index", "--chmod=+x", "w.py")
    _rgit("commit", "-q", "-m", "curated with the rewording, bit kept")
    c = _rgit("commit-tree", "HEAD^{tree}", "-p", mn_0, "-m", "curated")
    _covered(c, s, _seen("mny", r, c), False, "an exec bit the held round took off a file it also reworded")
# the 2026-12-23 landing's review: undone work the tip carries elsewhere, an undo the seen-base road cannot see, and an
# undone line whose text main added too, each under no seen value, a seed-only reflog and R1 in the reflog
_fn = "def legacy():\n    sweep('x')\n    return 'legacy'\n"
_two = _li(l3="l3 = 0\ngood()", l9="l9 = 0\nbad()")
_ret = "        return None"
mt_w = _li(l10="l10 = 0\n" + _ret)
mt_1 = _on(mn_0, "main adds the twin line", [("w.py", mt_w)])
for i, (main, r1f, heldf, held_rm, tipf, want, what) in enumerate((
        (mn_0, [("w.py", _li(l2=_fn))], [("w.py", _li())], (), [("lib2.py", _lib + _fn)], False, "a function the held round removed, in another file of the tip"),
        (mn_0, [("w.py", _li(l2=_fn))], [("w.py", _li())], (), [("n.py", _fn)], False, "the same in a new file"),
        (mn_0, [("dbg.py", _fn)], [], ("dbg.py",), [("lib2.py", _lib + _fn)], False, "a file the held round deleted, folded into another"),
        (mn_0, [("dbg.py", "x = 1\nbad()\n")], [("debug.py", "x = 1\n")], ("dbg.py",), [("debug.py", "x = 1\nbad()\n")], False,
         "a file the held round renamed less its last line, whole on the tip"),
        (mn_0, [("w.py", _li(l2="l2 = 0\n" + _fn))], [("w.py", _li())], (), [("w.py", _li() + _fn)], False, "a function the held round removed, moved within the file"),
        (mn_0, [("w.py", _two)], [("w.py", _li(l3="l3 = 0\ngood()"))], (), [("w.py", _two)], False, "one of two lines the held round dropped"),
        (mn_0, [("w.py", _two)], [("w.py", _li(l3="l3 = 0\ngood()"))], (), [("w.py", _two.replace("bad()", "bad(7)"))], False,
         "one of two lines the held round dropped, reworded on the tip"),
        (mt_1, [("w.py", _li(l5="l5 = 0\n    return None"))], [("w.py", _li())], (), [("w.py", _li(l5="l5 = 0\n" + _ret, l10="l10 = 0\n" + _ret))], False,
         "an undone line re-indented to one main added, main merged into the copy"),
        (mt_1, [("w.py", _li(l5="l5 = 0\n    return None"))], [("w.py", _li())], (), [("w.py", mt_w)], True, "the same on a tip that took the undo"),
        (mn_0, [("w.py", _two)], [("w.py", _li(l3="l3 = 0\ngood()"))], (), [("w.py", _li(l3="l3 = 0\ngood()"))], True, "a partial undo the tip took"),
        (mn_0, [("w.py", _li(l5="retry(5)"))], [("w.py", _li(l5="retry(7)"))], (), [("w.py", _li(l5="retry(7)"))], True, "a reworded line the tip took"),
        # the fix round's review: a removed line both reworded and moved, in its own file or in one the tip adds
        (mn_0, [("w.py", _li(l5="l5 = 0\nretry(5)"))], [("w.py", _li())], (), [("w.py", _li(l9="l9 = 0\nretry(7)"))], False,
         "a line the held round removed, reworded further down its file"),
        (mn_0, [("w.py", _li(l2=_fn))], [("w.py", _li())], (), [("n.py", "def older():\n    brush('y')\n    return 'older'\n")], False,
         "a function the held round removed, reworded in a file the tip adds"),
        (mn_0, [], [("w.py", _li().replace("l5 = 0\n", ""))], (), [("w.py", _li(l9="l9 = 0\nl5 = 7").replace("l5 = 0\n", ""))], False,
         "main's own line the held round removed, reworded further down"),
        (mt_1, [], [("w.py", _li().replace("l5 = 0\n", ""))], (), [("w.py", mt_w.replace("l5 = 0\n", ""))], True,
         "the same on a tip that took the removal beside a line of main's"))):
    seed = _on(mn_0, "seed", [("docs/handoff/2026-12-23-mv.md", "brief\n")])
    r = _on(seed, "R1", [_k, *r1f])
    s = _rcommit("the held round", heldf, held_rm)
    if main != mn_0:
        _rgit("merge", "-q", "--no-edit", main)
        s = _rgit("rev-parse", "HEAD")
    c = _on(main, "curated", [_k, *tipf])
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None, main=main: main if ref == "refs/heads/main" else ""):
        for br in ("mn-none", _seen("mvs%d" % i, seed, c), _seen("mvr%d" % i, seed, r, c)):
            _covered(c, s, br, want, "%s (%s)" % (what, br))
        if not want:
            with patch.object(q, "_fetch_ref_sha", return_value=None):
                _covered(c, s, "mvr%d" % i, False, "%s, main unread" % what)
# the same drop made by a merge settled to main's side of the file, which git log -c names no path for
r = _on(mn_0, "R1", [_k, ("w.py", _li(l2="l2 = 0\n" + _fn))])
m = _on(mn_0, "main edits the file", [("w.py", _li(l9="l9 = main"))])
s = _rgit("commit-tree", _on(m, "main's side", [_k]) + "^{tree}", "-p", r, "-p", m, "-m", "Merge main")
with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: m if ref == "refs/heads/main" else ""):
    for new_py, want in (([("n.py", "def older():\n    brush('y')\n    return 'older'\n")], False), ([], True)):
        c = _on(m, "curated", [_k, *new_py])
        _covered(c, s, _seen("mgd%d" % want, r, c), want, "a function a merge dropped, %s" % ("nowhere on the tip" if want else "reworded in a file the tip adds"))
# the same where an equal line stands elsewhere in the copy; and main itself taking the round's line, which holds nothing
for i, (kpy, wpy, new_py, mainw, want, what) in enumerate((
        ("k = 1\nretry(5)\n", _li(l2="l2 = 0\nretry(5)"), "retry(7)\n", _li(l9="l9 = main"), False, "a call, an equal one in k.py"),
        ("k = 1\n", _li(l5="l5 = 0\nl5 = 0"), "l5 = 7\n", _li(l9="l9 = main"), False, "a second copy of main's own line"),
        ("k = 1\n", _li(l2="l2 = 0\nretry(5)"), "z = 1\n", None, True, "nothing: main took the round's own line"))):
    r = _on(mn_0, "R1", [("k.py", kpy), ("w.py", wpy)])
    m = _on(mn_0, "main edits the file", [("w.py", mainw or wpy)])
    s = _rgit("commit-tree", _on(m, "main's side", [("k.py", kpy)]) + "^{tree}", "-p", r, "-p", m, "-m", "Merge main")
    c = _on(m, "curated", [("k.py", kpy), ("n.py", new_py)])
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None, m=m: m if ref == "refs/heads/main" else ""):
        _covered(c, s, _seen("mge%d" % i, r, c), want, "a merge drops %s" % what)
# lines count by file: an equal line main put in another file the copy touched is not the one a merge dropped
def _by_main(m):
    return patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: m if ref == "refs/heads/main" else "")
def _merge(tree, *parents):
    return _rgit("commit-tree", tree + "^{tree}", *(x for p in parents for x in ("-p", p)), "-m", "Merge")
mh_0 = _on(mn_0, "base", [("k.py", "k = 1\nk2 = 1\n")])
r = _on(mh_0, "R1 only adds", [("w.py", _li(l2="l2 = 0\nretry(5)")), ("k.py", "kk = 1\nk = 1\nk2 = 1\n")])
m = _on(mh_0, "main adds an equal line", [("w.py", _li(l9="l9 = main")), ("k.py", "k = 1\nk2 = 1\nretry(5)\n")])
s = _merge(_on(m, "main's side", [("k.py", "kk = 1\nk = 1\nk2 = 1\nretry(5)\n")]), r, m)
c = _on(m, "curated", [("k.py", "kk = 1\nk = 1\nk2 = 1\nretry(5)\n"), ("n.py", "retry(7)\n")])
with _by_main(m):
    _covered(c, s, _seen("mgf", r, c), False, "a merge drops a line main put in another file")
# and main's own line, in at one merge and out at the next, is none the copy put in
r = _on(mh_0, "R1 only adds", [("w.py", _li(l2="l2 = 0\nreturn None"))])
m1 = _on(mh_0, "main 1", [("w.py", _li(l9="l9 = 0\nreturn None"))])
s1 = _merge(_on(m1, "both", [("w.py", _li(l2="l2 = 0\nreturn None", l9="l9 = 0\nreturn None"))]), r, m1)
m = _on(m1, "main 2", [("w.py", _li())])
s = _merge(r, s1, m)
c = _on(m, "curated", [("w.py", _li(l2="l2 = 0\nreturn None")), ("z.py", "z = 1\n")])
with _by_main(m):
    _covered(c, s, _seen("mgg", r, c), True, "main's own line came and went, and the tip adds a file")
# a line the merge's own resolution wrote, which the next merge drops, is the copy's as a commit's would be
r = _on(mh_0, "R1 only adds", [("k.py", "kk = 1\nk = 1\nk2 = 1\n")])
m1 = _on(mh_0, "main 1", [("w.py", _li(l9="l9 = main"))])
s1 = _merge(_on(r, "the resolution", [("w.py", _li(l9="l9 = main", l2="l2 = 0\nguard(5)"))]), r, m1)
m = _on(m1, "main 2", [("w.py", _li(l9="l9 = main", l7="l7 = main"))])
s = _merge(_on(m, "main's side", [("k.py", "kk = 1\nk = 1\nk2 = 1\n")]), s1, m)
with _by_main(m):
    for new_py, want in (([("n.py", "guard(7)\n")], False), ([], True)):
        c = _on(m, "curated", [("k.py", "kk = 1\nk = 1\nk2 = 1\n"), *new_py])
        _covered(c, s, _seen("mgj%d" % want, r, c), want, "a merge drops what an earlier merge wrote, %s" % ("nowhere on the tip" if want else "reworded in a file the tip adds"))
# a side branch the copy merged, from a later main: the copy left main at the older fork, whichever commit is dated first
for early in (False, True):
    def _side(base):
        with patch.dict(os.environ, GIT_COMMITTER_DATE="2026-01-01T00:00:00Z" if early else "2036-01-01T00:00:00Z"):
            return _on(base, "side", [("b.py", "b = 1\n")])
    what = "its first commit dated %s" % ("first" if early else "last")
    m0 = _on(mh_0, "main 0", [("w.py", _li(l5="retry(5)"))])
    m1 = _on(m0, "main drops it", [("w.py", _li())])
    m = _on(m1, "main puts it back", [("w.py", _li(l5="retry(5)"))])
    r, b = _on(m0, "R1 adds a second", [("w.py", _li(l5="retry(5)", l2="l2 = 0\nretry(5)"))]), _side(m1)
    s = _merge(_on(m, "main's side", [("b.py", "b = 1\n")]), _merge(_on(r, "both", [("b.py", "b = 1\n")]), r, b), m)
    c = _on(m, "curated", [("b.py", "b = 1\n"), ("n.py", "retry(7)\n")])
    with _by_main(m):
        _covered(c, s, _seen("mgh%d" % early, r, c), False, "a merge drops the round's line beside a side branch, %s" % what)
    m = _on(mh_0, "main takes R1's line", [("w.py", _li(l2="l2 = 0\nretry(5)"))])
    r, b = _on(mh_0, "R1", [("w.py", _li(l2="l2 = 0\nretry(5)"))]), _side(m)
    s = _merge(b, r, b)
    c = _on(m, "curated", [("b.py", "b = 1\n"), ("z.py", "z = 1\n")])
    with _by_main(m):
        _covered(c, s, _seen("mgi%d" % early, r, c), True, "a side branch from the main that took the round's line, %s" % what)
# the tip goes on from the pushed round and also reworks another file of it: that file is not held, and the undone
# change is found all the same
mp_1 = _on(mn_0, "R1, pushed", [_k, ("p.py", "p = 1\nq = 1\n")])
for i, (r2, held, tip, want, what) in enumerate((
        (_two, _li(l3="l3 = 0\ngood()"), _two.replace("bad()", "bad(7)"), False, "a dropped line, reworded on the tip"),
        (_li(l9="l9 = 0\ngood()").replace("l5 = 0\n", ""), _li(l9="l9 = 0\ngood()"), _li(l9="l9 = 0\ngood()").replace("l5 = 0\n", ""), False, "a line of main's put back, gone from the tip"),
        (_two, _li(l3="l3 = 0\ngood()"), _li(l3="l3 = 0\ngood()"), True, "a dropped line the tip dropped too"))):
    r = _on(mp_1, "R2", [("w.py", r2)])
    s = _rcommit("the held round", [("w.py", held)])
    for pt in ("p = 1\nq = 1\n", "p = 2\nq = 1\n"):
        c = _on(mp_1, "the tip goes on", [("w.py", tip), ("p.py", pt)])
        with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: mn_0 if ref == "refs/heads/main" else ""):
            for br, seen in (("mn-none", ()), ("mps%d%s" % (i, pt[4]), (mp_1, c)), ("mpr%d%s" % (i, pt[4]), (mp_1, r, c))):
                # with no seen value the tip's own rework of p.py may be pushed work a rewrite here dropped: it waits
                _covered(c, s, _seen(br, *seen), want and (bool(seen) or pt[4] == "1"), "%s, p.py at %s (%s)" % (what, pt[4], br))
# a line the copy's own merge of main wrote, which a later round took out and the tip carries in another file
mr_1 = _on(mn_0, "R1", [_k])
_on(mr_1, "the merge of main 1, resolved with a line of its own", [("w.py", _li(l0="l0 = main") + "evil()\n"), ("new.py", "n = 1\n"), ("CHANGELOG.md", _cl("main 1", "old"))])
mr_m = _rgit("commit-tree", "HEAD^{tree}", "-p", mr_1, "-p", mn_1, "-m", "Merge main")
mr_s = _on(mr_m, "the held round takes it out", [("w.py", _li(l0="l0 = main"))])
mr_c = _on(mn_1, "curated", [_k, ("lib2.py", _lib + "evil()\n")])
mr_ok = _on(mn_1, "curated from the held round", [_k])
with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: mn_1 if ref == "refs/heads/main" else ""):
    for br, seen in (("mn-none", ()), ("mrs", (mr_1, mr_c)), ("mrr", (mr_1, mr_m, mr_c))):
        _covered(mr_c, mr_s, _seen(br, *seen), False, "a merge's own line the held round removed, in another file of the tip")
    _covered(mr_ok, mr_s, "mn-none", True, "the same on a tip without it")
# lines of main's a held round removed, which the tip carries elsewhere; one of two equal lines removed (by count); and a
# copy rewritten on the held host (a squash), whose own commits never show the pushed work it dropped
ml_0 = _on(mn_0, "main holds legacy()", [("w.py", _li(l2=_fn)), ("old.py", _fn.replace("legacy", "older"))])
_old, _two_r = _fn.replace("legacy", "older"), [("a.py", "a = 1\nretry = True\n"), ("b.py", "b = 1\nretry = True\n")]
_one_r = [_two_r[0], ("b.py", "b = 1\n")]
for i, (main, r1f, heldf, held_rm, tipf, tip_rm, want, what) in enumerate((
        (ml_0, [], [("w.py", _li())], (), [("w.py", _li()), ("lib2.py", _lib + _fn)], (), False, "main's function the held round removed, in another file of the tip"),
        (ml_0, [], [("w.py", _li())], (), [("w.py", _li()), ("n.py", _fn)], (), False, "the same in a new file"),
        (ml_0, [], [("w.py", _li())], (), [("w.py", _li() + _fn)], (), False, "the same moved within its file"),
        (ml_0, [], [], ("old.py",), [("lib2.py", _lib + _old)], ("old.py",), False, "main's file the held round deleted, folded into another"),
        (ml_0, [], [("w.py", _li())], ("old.py",), [("w.py", _li())], ("old.py",), True, "main's function and file, gone from the tip too"),
        (mn_0, _two_r, [("b.py", "b = 1\n")], (), [*_one_r, ("c.py", "c = 1\nretry = True\n")], (), False, "one of two equal lines the held round removed, in a third file of the tip"),
        (mn_0, _two_r, [("b.py", "b = 1\n")], (), _one_r, (), True, "the same on a tip that took the removal"),
        (mn_0, [("n.md", "a\n- \u05e9\u05dc\u05d5\u05dd\n")], [("n.md", "a\n")], (), [("n.md", "a\n"), ("lib2.py", _lib + "- \u05e9\u05dc\u05d5\u05dd\n")], (), False,
         "a line of a non-Latin script the held round removed, in another file of the tip"))):
    seed = _on(main, "seed", [("docs/handoff/2026-12-23-ml.md", "brief\n")])
    r = _on(seed, "R1", [_k, *r1f])
    s = _rcommit("the held round", heldf, held_rm)
    _on(main, "curated", [_k, *tipf])
    c = _rcommit("curated, its files gone", rm=tip_rm) if tip_rm else _rgit("rev-parse", "HEAD")
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None, main=main: main if ref == "refs/heads/main" else ""):
        for br in ("mn-none", _seen("mls%d" % i, seed, c), _seen("mlr%d" % i, seed, r, c)):
            _covered(c, s, br, want, "%s (%s)" % (what, br))
for i, (r1f, squash, want, what) in enumerate((
        ([("dbg.py", "x = 1\n")], [], False, "a file"), ([("dbg.py", "")], [], False, "an empty file"),
        ([("w.py", _two)], [("w.py", _li(l3="l3 = 0\ngood()"))], False, "a line"), ([("w.py", _two)], [("w.py", _two)], True, "nothing"),
        ([("w.py", _li(l5="    l5 = 0"))], [], False, "a re-indent"), ([("w.py", _li(l5="l6 = 0", l6="l5 = 0"))], [], False, "a reorder"),
        ([("w.py", _li(l5="l5 = 0\n)"))], [], False, "a line with no letter in it"))):
    seed = _on(mn_0, "seed", [("docs/handoff/2026-12-23-mq.md", "brief\n")])
    r = _on(seed, "R1, pushed", [_k, *r1f])
    s = _on(mn_0, "R1 and the review's fix, squashed", [_k, *squash])
    am = _on(seed, "R1 amended with the review's fix", [_k, *squash])
    c = _on(mn_0, "curated from R1", [_k, *r1f])
    # the reflog a dispatched branch has starts at its pushed seed, which an amended copy still sits on
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: mn_0 if ref == "refs/heads/main" else ""):
        for br, seen in (("mn-none", ()), ("mq%d" % i, (r, c)), ("mqs%d" % i, (seed, r, c)), ("mqo%d" % i, (seed, c))):
            _seen(br, *seen)
            _covered(c, s, br, want, "a squash on the held host that dropped %s of the pushed round (%s)" % (what, br))
            _covered(c, am, br, want, "an amend that did (%s, %s)" % (what, br))
        _covered(r, am, _seen("mqr%d" % i, seed, r), want, "an amend that dropped %s, the pushed round still origin's tip" % what)
_on(mn_0, "R1", [_k])
_rgit("update-index", "--chmod=+x", "w.py")
_rgit("commit", "-q", "--amend", "-m", "R1 and an exec bit")
c = _rgit("rev-parse", "HEAD")
s = _on(mn_0, "R1 squashed, the bit dropped", [_k])
# main moves a line of its own while the copy waits: that is no reorder of the branch's
m = _on(mn_0, "main moves a line", [("w.py", _li(l5="l6 = 0", l6="l5 = 0"))])
s2, c2 = (_on(x, "R1 squashed", [_k, ("w.py", y)]) for x, y in ((mn_0, _li(l9="l9 = 0\nmine")), (m, _li(l5="l6 = 0", l6="l5 = 0", l9="l9 = 0\nmine"))))
for main, tip, snap, want, what in ((mn_0, c, s, False, "a squash that dropped an exec bit of the pushed round"), (m, c2, s2, True, "a squash, main having moved a line since")):
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None, main=main: main if ref == "refs/heads/main" else ""):
        _covered(tip, snap, "mn-none", want, what)
# a rewrite that put back what the pushed round took from main: the tip lacks it, and no commit of the copy says so
_cut = _li().replace("l5 = 0\n", "")
for i, (r1f, r1_rm, squash, sq_rm, want, what) in enumerate((
        ([("w.py", _cut)], (), [], (), False, "a line of main's"), ([], ("old.py",), [], (), False, "a file of main's"),
        ([("w.py", _cut)], ("old.py",), [("w.py", _cut)], ("old.py",), True, "nothing"))):
    ps_0 = _on(ml_0, "base", [("w.py", _li())])
    r, s, c = (_on(ps_0, m, [_k, *f], rm=x) for m, f, x in (("R1, pushed", r1f, r1_rm), ("squashed", squash, sq_rm), ("curated", r1f, r1_rm)))
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: ps_0 if ref == "refs/heads/main" else ""):
        for br, seen in (("mn-none", ()), ("mpb%d" % i, (r, c))):
            _covered(c, s, _seen(br, *seen), want, "a squash on the held host that put back %s (%s)" % (what, br))
# a merge of main settled to the copy's side leaves main's function out, and git log -c names no path of it
mo_r = _on(mn_0, "R1", [_k, ("w.py", _li(l2="l2 = 2"))])
mo_m = _on(mn_0, "main adds legacy()", [("w.py", _li(l2=_fn))])
_rgit("checkout", "-q", "-f", "-B", "mn", mo_r)
_rgit("merge", "-q", "--no-edit", "-X", "ours", mo_m)
mo_s = _rgit("rev-parse", "HEAD")
mo_c, mo_ok = (_on(mo_m, m, [_k, ("w.py", _li(l2="l2 = 2")), *f]) for m, f in (("curated, legacy() moved", [("lib2.py", _lib + _fn)]), ("curated", [])))
# main took out one of the equal lines the tip moved: its removal counts as its additions do
_far = "a = %d\n" + _lib.replace("a = 1\n", "") + "f = 6\n%sg = 7\n"
mz_0 = _on(mn_0, "main holds a retry", [("a.py", _far % (1, "retry = True\n"))])
mz_r = _on(mz_0, "R1 adds another", [_k, ("b.py", "b = 1\nretry = True\n"), ("a.py", _far % (2, "retry = True\n"))])
mz_s = _rcommit("the held round takes it out", [("b.py", "b = 1\n")])
mz_m = _on(mz_0, "main drops its own", [("a.py", _far % (1, ""))])
mz_c, mz_ok = (_on(mz_m, m, [_k, ("b.py", "b = 1\n"), ("a.py", _far % (2, "")), *f]) for m, f in (("curated, retry moved", [("lib2.py", _lib + "retry = True\n")]), ("curated", [])))
for main, r, s, c, c_ok, what in ((mo_m, mo_r, mo_s, mo_c, mo_ok, "main's function a merge settled away"), (mz_m, mz_r, mz_s, mz_c, mz_ok, "a removed line main took out elsewhere")):
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None, main=main: main if ref == "refs/heads/main" else ""):
        for br, seen in (("mn-none", ()), ("mo-" + c[:7], (r, c))):
            _covered(c, s, _seen(br, *seen), False, "%s, in another file of the tip (%s)" % (what, br))
        _covered(c_ok, s, _seen("mk-" + c[:7], r, c_ok), True, "%s, gone from the tip" % what)
# one failed merge-base read is unread, never a step to the road that cannot see an undone change
mf_r = _on(mn_0, "R1 drops l5", [_k, ("w.py", _li(l9="l9 = 0\ngood()").replace("l5 = 0\n", ""))])
mf_s = _rcommit("the held round puts it back", [("w.py", _li(l9="l9 = 0\ngood()"))])
mf_c = _on(mn_0, "curated from R1", [_k, ("w.py", _li(l9="l9 = 0\ngood()").replace("l5 = 0\n", ""))])
mf_sc = q.common.load_source("stalecopy", str(q.HERE / "stalecopy.py"))
mf_git, mf_got = mf_sc._git, []
for nth in range(1, 9):
    mf_n = [0]
    def _fail_nth(where, *a, **kw):
        mf_n[0] += a[0] == "merge-base" and "--is-ancestor" not in a
        return (124, b"" if kw.get("text") is False else "", "timed out") if a[0] == "merge-base" and mf_n[0] == nth else mf_git(where, *a, **kw)
    with patch.object(mf_sc, "_git", _fail_nth), patch.object(q.common, "load_source", return_value=mf_sc), \
            patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: mn_0 if ref == "refs/heads/main" else ""):
        mf_got.append(q._snapshot_covered_by_origin(hr_dir, mf_c, mf_s, "mn-none"))
ok(True not in mf_got and mf_got[0] is None, "_snapshot_covered_by_origin: one merge-base read that fails never reads as covered (%s)" % (mf_got,))
# log.showSignature puts the verifier's words into git log's output, ahead of a signed commit's first path
sg_gpg = T / "hs-gpg"
sg_gpg.write_text("#!/bin/sh\necho 'No signature' >&2\nexit 1\n")
sg_gpg.chmod(0o755)
_on(mn_0, "to be signed", [_k])
sg_raw = subprocess.run(["git", "-C", str(hr_dir), "cat-file", "commit", "HEAD"], capture_output=True, text=True, check=True).stdout
sg_raw = sg_raw.replace("\n\n", "\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n AAAA\n -----END PGP SIGNATURE-----\n\n", 1)
sg_c = subprocess.run(["git", "-C", str(hr_dir), "hash-object", "-t", "commit", "-w", "--stdin"], input=sg_raw, capture_output=True, text=True, check=True).stdout.strip()
sg_cfg = ("-c", "log.showSignature=true", "-c", "gpg.program=" + str(sg_gpg))
sg_env = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "log.showSignature", "GIT_CONFIG_VALUE_0": "true",
          "GIT_CONFIG_KEY_1": "gpg.program", "GIT_CONFIG_VALUE_1": str(sg_gpg)}
sg_said = subprocess.run(["git", "-C", str(hr_dir), *sg_cfg, "log", "-1", "--format=", "--name-only", sg_c], capture_output=True, text=True).stdout
with patch.dict(os.environ, sg_env):
    sg_got = q._touched(q.common.load_source("stalecopy", str(q.HERE / "stalecopy.py")), str(hr_dir), time.monotonic() + 30, "-1", sg_c)
ok("No signature" in sg_said and sg_got == {"k.py"}, "_touched: a signed commit's paths read plain under log.showSignature (%s, %r)" % (sg_got, sg_said))
_rgit("checkout", "-q", "-f", mg_1)
# a held commit that undoes a submodule bump, under ignore = all: git's log and diff both leave it out unless asked
def _bump(sha, msg):
    _rgit("update-index", "--add", "--cacheinfo", "160000,%s,s" % (sha * 40))
    _rgit("commit", "-q", "--allow-empty", "-m", msg)
    return _rgit("rev-parse", "HEAD")
_rgit("checkout", "-q", "-B", "sub", hr_m1)
_rcommit("submodule", [(".gitmodules", '[submodule "s"]\n\tpath = s\n\turl = https://example.org/s.git\n\tignore = all\n')])
sm_0 = _bump("a", "s at a")
sm_1 = _bump("b", "R1 bumps s")
sm_s = _bump("a", "fix: undo the bump")
_rgit("checkout", "-q", "-B", "sub2", sm_0)
sm_c = _bump("b", "curated bump")
_covered(sm_c, sm_s, "sm-none", False, "an undone submodule bump under ignore = all is never covered")
_rgit("checkout", "-q", "-f", "main")
# the held-host probe reaches placement's own aliases (wharf-runs/ssh) alone: a kick alias may name a confidential
# scope's node, which no placement reader reaches (round 2)
_cl_real = q.common.config_lines
_ssh_calls = []
def _fake_run(cmd, *a, **kw):
    _ssh_calls.append(cmd)
    return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"state": "tip", "tip": hr_c, "wt": False}) + "\n", stderr="")
with patch.object(q.common, "config_lines", side_effect=lambda key: {"wharf-runs/ssh": ["buildbox: bb-alias"],
                                                                    "wharf-runs/kick-ssh": ["qz-node: qz-alias"]}.get(key, _cl_real(key))), \
        patch.object(q.subprocess, "run", side_effect=_fake_run):
    got_kick = q._probe_held_host_tip("qz-node", "repo", "br")
    n_kick = len(_ssh_calls)
    got_bb = q._probe_held_host_tip("buildbox", "repo", "br")
ok(got_kick is None and n_kick == 0, "held-host probe: a host named by a kick alias alone is never reached over ssh (%s)" % (_ssh_calls,))
ok(got_bb == hr_c and len(_ssh_calls) == 1 and "bb-alias" in _ssh_calls[0],
   "held-host probe: a wharf-runs/ssh alias is reached and its tip read (%s)" % (_ssh_calls,))
# the real probe over a stand-in ssh: a branch whose worktree stopped in a rebase reads detached, so its half-done work
# must answer unread, never the pre-rebase tip as a clean one
hr_ssh, hr_wt = T / "hs-ssh", T / "hs-rebase"
hr_ssh.write_text('#!/bin/sh\nfor a in "$@"; do last=$a; done\nexec sh -c "$last"\n')
hr_ssh.chmod(0o755)
_rgit("checkout", "-q", "-B", "rbase", hr_m0)
rb_onto = _rcommit("theirs", [("lib.py", "a = 9\nb = 2\n")])
_rgit("checkout", "-q", "-B", "rbx", hr_m0)
rb_tip = _rcommit("mine", [("lib.py", "a = 7\nb = 2\n")])
_rgit("checkout", "-q", "main")
_rgit("worktree", "add", "-q", str(hr_wt), "rbx")
def _probe_rb(**kw):
    with patch.object(q.common, "config_lines", side_effect=lambda key: ["buildbox: bb-alias"] if key == "wharf-runs/ssh" else _cl_real(key)), \
            patch.dict(os.environ, {"DISPATCH_SSH": str(hr_ssh)}):
        return q._probe_held_host_tip("buildbox", str(hr_dir), "rbx", **kw)
# a pin that names work in the worktree is cleared only by a worktree read on the branch: the same dirt left in one
# detached, or carried to another branch, still holds it
got_wt = [_probe_rb(need_wt=True)]
(hr_wt / "lib.py").write_text("a = 7\nb = 3\n")
for wt_move in ((), ("--detach",), ("-b", "rbx-other")):
    if wt_move:
        subprocess.run(["git", "-C", str(hr_wt), "checkout", "-q", *wt_move], check=True)
    got_wt.append(_probe_rb(need_wt=True))
got_wt.append(_probe_rb())
subprocess.run(["git", "-C", str(hr_wt), "checkout", "-q", "-f", "rbx"], check=True)
(hr_wt / "new_module.py").write_text("n = 1\n")
got_un = [_probe_rb(need_wt=True), _probe_rb(need_wt=True, untracked=True)]
(hr_wt / "new_module.py").unlink()
got_un.append(_probe_rb(need_wt=True, untracked=True))
ok(got_un == [rb_tip, None, rb_tip], "held-host probe: a new untracked file holds a vendor's work alone, never a pin's (%s)" % (got_un,))
subprocess.run(["git", "-C", str(hr_wt), "checkout", "-q", "-f", "rbx"], check=True)
ok(got_wt == [rb_tip, None, None, None, rb_tip],
   "held-host probe: worktree dirt on the branch, detached or on another branch never reads clean for a pin that names it (%s)" % (got_wt,))
for why_wt, want_wt in (("uncommitted work in its worktree here", True), ("commits origin lacks in its worktree here (%s)" % hr_brief[:10], True),
                        ("its worktree here could not be judged", True), ("diverged work: here 1234567, origin 7654321", True),
                        ("its brief is restorable only here: a preparation receipt whose intent origin does not carry (overhead-s7)", True),
                        ("commits origin lacks in its branch here (%s); %s" % (hr_brief[:10], q.WT_UNREAD_MARK), True), ("commits origin lacks in its branch here (%s)" % hr_brief[:10], False)):
    with patch.object(q, "_fetch_ref_sha", side_effect=_hr_fetch("")), patch.object(q, "no_origin", return_value=False), \
            patch.object(q, "_probe_held_host_tip", return_value=None) as m_wt:
        q.held_park_stale(hr_dir, "br", hr_c, {"id": "e-wt", "job_id": "j-wt", "state": q.PARKED, "host": "buildbox", "pinned_why": why_wt,
                                               "park": {"at": 500, "code": "cap", "cls": "person"}})
    ok(m_wt.call_count == 1 and m_wt.call_args.kwargs.get("need_wt") is want_wt, "held_park_stale: a pin '%s…' needs the worktree read: %s" % (why_wt[:42], want_wt))
# a worktree whose status failed: the pin says so beside the commits, and the host is asked though refs/wip covers them
for up_ur, want_ur in ((hr_m0, "commits origin lacks in its worktree here ("), (rb_onto, "diverged work: ")):
    for fails_ur in (True, False):
        with patch.object(q, "git_in", side_effect=lambda w, *a, _real=q.git_in, _f=fails_ur, **kw: (124, "") if _f and "status" in a else _real(w, *a, **kw)), \
                patch.object(q, "origin_tip", return_value=up_ur):
            got_ur = q.held_here(hr_dir, "rbx", quiet=True)
        ok(str(got_ur).startswith(want_ur) and (q.WT_UNREAD_MARK in got_ur) is fails_ur, "held_here: a status that %s beside commits (%s)" % ("fails" if fails_ur else "reads", got_ur))
# what the held worktree no longer shows, or cannot say, refs/wip still answers for
for why_wip, wip, asked, want in (("uncommitted work in its worktree here", hr_part, 0, False), ("uncommitted work in its worktree here", None, 0, False),
                                  ("uncommitted work in its worktree here", hr_brief, 1, True), ("uncommitted work in its worktree here", "", 1, True),
                                  ("commits origin lacks in its worktree here (%s); %s" % (hr_brief[:10], q.WT_UNREAD_MARK), hr_brief, 1, True)):
    held_refs = {"refs/heads/br": hr_c, "refs/heads/main": hr_m1, "refs/wip/br": wip}
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: held_refs.get(ref, "")), \
            patch.object(q, "_probe_held_host_tip", return_value=hr_c) as m_wip, patch.object(q, "no_origin", return_value=False):
        got_wip = q.held_park_stale(hr_dir, "br", hr_c, {"id": "e-wip", "job_id": "j-wip", "state": q.PARKED, "host": "buildbox", "pinned_why": why_wip,
                                                         "park": {"at": 500, "code": "cap", "cls": "person"}})
    ok(isinstance(got_wip, dict) == want and m_wip.call_count == asked, "held_park_stale: a clean host, a pin '%s', refs/wip at %s: %s" % (why_wip[-30:], str(wip)[:7], "proof" if want else "refusal stands"))
# a snapshot with no verdict goes to the host as the work its tip must hold; a pushed one refs/wip moved past counts by
# itself; a failed checkpoint with no live snapshot asks for the host's new files; past the budget the refusal stands
_pin_nv, _snap_nv = "commits origin lacks in its worktree here (%s)" % hr_brief[:10], {"ref": "refs/wip/br", "sha": hr_part, "pushed": True, "behind": False}
for what_nv, more_nv, wip, verdict, budget, asked, want in (
        ("no verdict on refs/wip", {}, hr_brief, None, 25, (hr_brief, False), True),
        ("a pushed snapshot refs/wip moved past", {"vendor_snapshot": _snap_nv}, hr_brief, "real", 25, None, False),
        ("a pushed snapshot whose ref is gone", {"vendor_snapshot": _snap_nv}, "", "real", 25, None, False),
        ("the same with the snapshot covered", {"vendor_snapshot": dict(_snap_nv, sha=hr_brief)}, "", "real", 25, ("", False), True),
        ("a pushed snapshot an older host wrote, with no mark", {"vendor_snapshot": {"ref": "refs/wip/br", "sha": hr_brief, "pushed": True}}, hr_brief, "real", 25, ("", True), True),
        ("a failed checkpoint with no snapshot", {"vendor_snapshot_behind": True}, hr_brief, "real", 25, ("", True), True),
        ("no time left", {}, hr_brief, "real", 0, None, False)):
    held_refs = {"refs/heads/br": hr_c, "refs/heads/main": hr_m1, "refs/wip/br": wip}
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: held_refs.get(ref, "")), patch.object(q, "HELD_BUDGET", budget), \
            patch.object(q, "_snapshot_covered_by_origin", side_effect=q._snapshot_covered_by_origin if verdict == "real" else lambda *a: None), \
            patch.object(q, "_probe_held_host_tip", return_value=hr_c if budget else None) as m_nv, patch.object(q, "no_origin", return_value=False):
        got_nv = q.held_park_stale(hr_dir, "br", hr_c, dict({"id": "e-nv", "job_id": "j-nv", "state": q.PARKED, "host": "buildbox", "pinned_why": _pin_nv,
                                                             "park": {"at": 500, "code": "cap", "cls": "person"}}, **more_nv))
    said_nv = (m_nv.call_args.args[3], m_nv.call_args.kwargs.get("untracked")) if m_nv.call_count and budget else None
    ok(isinstance(got_nv, dict) == want and said_nv == asked, "held_park_stale: %s: %s (the host asked %s)" % (what_nv, "proof" if want else "refusal stands", said_nv))
for nv_e, nv_rec, nv_want in (({}, {"checkpoint_error": "no push"}, True), ({}, {"checkpoint_unsafe": True, "snapshot": {"sha": hr_brief, "consumed": True}}, True),
                              ({"vendor_snapshot_behind": True}, {"turns": 1}, None), ({}, {}, "absent"),
                              # a run that ended before its first turn says nothing of the tree
                              ({"vendor_snapshot_behind": True}, {"turns": 0}, True), ({"vendor_snapshot": dict(_snap_nv, behind=True)}, {}, True),
                              ({"vendor_snapshot": dict(_snap_nv, pushed=False)}, {}, True), ({"vendor_snapshot": _snap_nv}, {}, "absent"),
                              ({"vendor_snapshot": dict(_snap_nv, behind=True)}, {"turns": 1}, "absent"), ({}, {"checkpoint_error": "no push", "snapshot": _snap_nv}, "absent")):
    nv_got = q.vendor_recovery(nv_e, nv_rec)[0].get("vendor_snapshot_behind", "absent")
    ok(nv_got is nv_want or nv_got == nv_want, "vendor_recovery: a failed checkpoint's own mark after %s: %s" % (sorted(nv_rec), nv_got))
nv_t0, nv_past = time.monotonic(), time.monotonic() - 1
ok(q._fetch_ref_sha(hr_dir, "refs/heads/main", end=nv_past) is None and q._snapshot_covered_by_origin(hr_dir, hr_c, hr_brief, "br", nv_past) is None
   and _probe_rb(end=nv_past) is None and time.monotonic() - nv_t0 < 5, "past the deadline no ref, snapshot or host is read")
# every git call the judgement makes has the budget's rest at most, the ones with a limit of their own included
nv_calls = []
def _nv_git(w, *a, _real=q.git_in, **kw):
    nv_calls.append((a[0], kw.get("timeout", 60)))
    return (0, "origin") if a == ("remote",) else _real(w, *a, **kw)
with patch.object(q, "git_in", _nv_git), patch.object(q, "HELD_BUDGET", 4), patch.object(q, "_probe_held_host_tip", return_value=hr_c), \
        patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: {"refs/heads/br": hr_c, "refs/heads/main": hr_m1, "refs/wip/br": hr_brief}.get(ref, "")):
    q.held_park_stale(hr_dir, "br", hr_c, {"id": "e-bt", "job_id": "j-bt", "state": q.PARKED, "host": "buildbox", "pinned_why": _pin_nv,
                                           "park": {"at": 500, "code": "cap", "cls": "person"}})
nv_verbs = {v for v, _ in nv_calls}
ok({"remote", "rev-parse", "merge-base"} <= nv_verbs and max(t for _, t in nv_calls) <= 4,
   "held_park_stale: no git call outlasts the budget (%s)" % (sorted((v, round(t, 1)) for v, t in nv_calls if t > 4) or sorted(nv_verbs),))
# ssh starts the snippet in the login's home: a json.py there is never imported
nv_home = T / "hs-login"
nv_home.mkdir(exist_ok=True)
(nv_home / "json.py").write_text("raise SystemExit(9)\n")
hr_ssh.write_text('#!/bin/sh\nfor a in "$@"; do last=$a; done\ncd "%s" && exec sh -c "$last"\n' % nv_home)
ok(_probe_rb() == rb_tip, "held-host probe: a json.py in the login's home is never imported")
got_rb0 = _probe_rb()
rb = subprocess.run(["git", "-C", str(hr_wt), "rebase", rb_onto], capture_output=True, text=True)
got_rb1 = _probe_rb()
ok(got_rb0 == rb_tip and rb.returncode != 0 and got_rb1 is None,
   "held-host probe: a worktree stopped in a rebase of the branch is unread (%s, rebase rc %s, %s)" % (got_rb0, rb.returncode, got_rb1))
subprocess.run(["git", "-C", str(hr_wt), "rebase", "--abort"], capture_output=True)
_rgit("worktree", "remove", "--force", str(own(hr_wt)))
# an unpushed snapshot that lost its lease (vendorcheckpoint's preserve_conflict: a recovery_ref) leaves another run's
# work on refs/wip: that work must be covered too
for label, wip, want in (("another run's work the tip lacks", hr_part, False), ("nothing", "", True), ("the same snapshot", hr_brief, True),
                         ("a snapshot that does not read", None, False)):
    cur_rr = {"id": "e-rr", "job_id": "j-rr", "state": q.PARKED, "ran_on": "buildbox", "park": {"at": 500, "code": "cap", "cls": "person"},
              "vendor_snapshot": {"ref": "refs/wip/br", "sha": hr_brief, "pushed": False, "behind": False, "recovery_ref": "refs/recovery/br"}}
    held_refs = {"refs/heads/br": hr_c, "refs/heads/main": hr_m1, "refs/wip/br": wip, "refs/recovery/br": hr_brief}
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: held_refs.get(ref, "")), \
            patch.object(q, "_probe_held_host_tip", return_value=None), patch.object(q, "no_origin", return_value=False):
        got_rr = q.held_park_stale(hr_dir, "br", hr_c, cur_rr)
    ok(isinstance(got_rr, dict) if want else got_rr is None,
       "held_park_stale: a snapshot on its recovery ref, refs/wip holding %s: %s" % (label, "proof" if want else "refusal stands"))
# refs/wip moved past a snapshot with no recovery ref: that newer work must be covered too; and a record older code
# wrote, with no `behind`, is no proof that the snapshot is the whole work
for wip, mark, want in ((hr_part, {"behind": False}, False), (hr_brief, {"behind": False}, True), (hr_brief, {}, False)):
    held_refs = {"refs/heads/br": hr_c, "refs/heads/main": hr_m1, "refs/wip/br": wip}
    with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: held_refs.get(ref, "") if want in (None, held_refs.get(ref)) else ""), \
            patch.object(q, "_probe_held_host_tip", return_value=None) as m_nr, patch.object(q, "no_origin", return_value=False):
        got_nr = q.held_park_stale(hr_dir, "br", hr_c, {"id": "e-nr", "job_id": "j-nr", "state": q.PARKED, "ran_on": "buildbox", "park": {"at": 500, "code": "cap", "cls": "person"},
                                                        "vendor_snapshot": dict({"ref": "refs/wip/br", "sha": hr_brief, "pushed": False}, **mark)})
    ok(isinstance(got_nr, dict) == want and m_nr.call_count == int(not mark),
       "held_park_stale: a snapshot marked %s, refs/wip at %s: %s" % (mark, "another run's work" if wip == hr_part else "itself", "proof" if want else "refusal stands"))
# a run whose last checkpoint failed keeps its older snapshot: the entry says so, and only the held host's own worktree
# answers for the park
for sn_rec, sn_behind in (({}, False), ({"checkpoint_error": "no push"}, True), ({"checkpoint_unsafe": True}, True)):
    sn = {"ref": "refs/wip/br", "sha": hr_brief, "pushed": False, "recovery_ref": "refs/recovery/br"}
    sn_got = q.vendor_recovery({}, dict(sn_rec, snapshot=sn))[0]["vendor_snapshot"]
    ok(sn_got == dict(sn, behind=sn_behind), "vendor_recovery: a snapshot behind a failed checkpoint is marked (%s)" % (sorted(sn_rec),))
    held_refs = {"refs/heads/br": hr_c, "refs/heads/main": hr_m1, "refs/recovery/br": hr_brief}
    for sn_tip in (None, hr_c):
        with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: held_refs.get(ref, "")), \
                patch.object(q, "_probe_held_host_tip", return_value=sn_tip) as m_sn, patch.object(q, "no_origin", return_value=False):
            got_sn = q.held_park_stale(hr_dir, "br", hr_c, {"id": "e-sn", "job_id": "j-sn", "state": q.PARKED, "ran_on": "buildbox", "vendor_snapshot": sn_got,
                                                            "park": {"at": 500, "code": "cap", "cls": "person"}})
        ok(isinstance(got_sn, dict) == (not sn_behind or bool(sn_tip)) and m_sn.call_count == int(sn_behind)
           and (not sn_behind or m_sn.call_args.kwargs.get("need_wt") is m_sn.call_args.kwargs.get("untracked") is True),
           "held_park_stale: a snapshot %s, the host's worktree %s" % ("behind" if sn_behind else "whole", "clean" if sn_tip else "unread"))
# a pushed snapshot says so too (issue [pushed-snapshot-behind]): beside a pin its host is asked, new files included
for pu_rec, pu_behind in (({}, False), ({"checkpoint_error": "no push"}, True)):
    pu = {"ref": "refs/wip/br", "sha": hr_brief, "pushed": True}
    pu_got = q.vendor_recovery({}, dict(pu_rec, snapshot=pu))[0]["vendor_snapshot"]
    ok(pu_got == dict(pu, behind=pu_behind), "vendor_recovery: a pushed snapshot, %s (%s)" % ("behind" if pu_behind else "whole", pu_got))
    held_refs = {"refs/heads/br": hr_c, "refs/heads/main": hr_m1, "refs/wip/br": hr_brief}
    for pu_tip in (None, hr_c):
        with patch.object(q, "_fetch_ref_sha", side_effect=lambda repo, ref, want=None, end=None: held_refs.get(ref, "")), \
                patch.object(q, "_probe_held_host_tip", return_value=pu_tip) as m_pu, patch.object(q, "no_origin", return_value=False):
            got_pu = q.held_park_stale(hr_dir, "br", hr_c, {"id": "e-pu", "job_id": "j-pu", "state": q.PARKED, "host": "buildbox", "vendor_snapshot": pu_got,
                                                            "pinned_why": "commits origin lacks in its worktree here (%s)" % hr_brief[:10], "park": {"at": 500, "code": "cap", "cls": "person"}})
        ok(isinstance(got_pu, dict) == (not pu_behind or bool(pu_tip)) and m_pu.call_count == int(pu_behind)
           and (not pu_behind or (m_pu.call_args.args[3] == "" and m_pu.call_args.kwargs.get("untracked") is m_pu.call_args.kwargs.get("need_wt") is True)),
           "held_park_stale: a pushed snapshot %s, the host's worktree %s" % ("behind" if pu_behind else "whole", "clean" if pu_tip else "unread"))
# an ancestry read that fails (a timeout) on the newest seen value is unread, never a step to an older value's base:
# reflog [C, R1] with R1's read failing would otherwise judge a brief-only fix round from M0's merge base and pass
_sc_real = q.common.load_source("stalecopy", str(q.HERE / "stalecopy.py"))
_anc_real, _ls_real = _sc_real._ancestor, q.common.load_source
with patch.object(_sc_real, "_ancestor", side_effect=lambda w, a, b, t: None if a == hr_r1 else _anc_real(w, a, b, t)), \
        patch.object(q, "_held_over_main", return_value=False), \
        patch.object(q.common, "load_source", side_effect=lambda name, path, *a, **kw: _sc_real if name == "stalecopy" else _ls_real(name, path, *a, **kw)):
    ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_brief, "br") is None,
       "_snapshot_covered_by_origin: a seen value whose ancestry does not read gives no verdict")
ok(q._snapshot_covered_by_origin(hr_dir, hr_c, hr_brief, "br") is True, "  (and with the read answering, the brief-only round is covered)")
# local_fallback_put path: cmd_enqueue reads parked entry from shared_store (Scope) when store fell back to Local
sc_fb_git = T / "hs-scope-fb.git"
if sc_fb_git.exists():
    shutil.rmtree(sc_fb_git)
subprocess.run(["git", "init", "-q", "--bare", str(sc_fb_git)], check=True)
sc_fb = q.Scope("hs-fb", str(sc_fb_git))
fb_br = "claude/laptop/2026-12-19-hs-fb"
fb_k = q.key_of(hs_dir, fb_br)
fb_parked = job("hs-fb", key=fb_k, branch=fb_br, repo=q.repo_word(hs_dir), state=q.PARKED, host="berth1", pin_kind="",
                pinned_why="commits origin lacks in its worktree here (%s)" % hs_origin[:10],
                park={"reason": "cap", "cls": "person", "code": "vendor cap", "at": 500, "by": "berth1", "wake": None})
ok(sc_fb.do([{"op": "put", "key": fb_k, "entry": fb_parked}], "seed scope held park", defer=False) == ["queued"],
   "seeded held park in Scope shared_store")
seen_cur = []
def _fake_stale(r, br, t, cur):
    seen_cur.append(cur)
    return q._held_sig(cur, t, "berth1") if cur.get("id") == fb_parked["id"] else None
fb_argv = ["enqueue", "--repo", str(hs_dir), "--branch", fb_br, "--cwd", str(hs_dir),
           "--kind", q.FINISH, "--tip", hs_origin, "--finish", json.dumps({"by": "typed", "rule": "C"}),
           "--person", "--by", "typed"]
buf_fb = io.StringIO()
with patch.object(q, "route", return_value=(sc_fb, True)), \
        patch.object(q, "fleet_hosts", side_effect=lambda p, local=False, scope=None: ["laptop"] if local else []), \
        patch.object(q, "eligibility", return_value=None), patch.object(q, "berth_candidates", return_value=(["laptop"], {})), \
        patch.object(q, "held_here", return_value=None), patch.object(q, "caller_unattended", return_value=False), \
        patch.object(q, "kick_soon"), patch.object(q, "held_park_stale", side_effect=_fake_stale), \
        contextlib.redirect_stdout(buf_fb):
    rc_fb = q.main(fb_argv)
res_fb = json.loads(buf_fb.getvalue()) if buf_fb.getvalue().strip() else {}
ok(rc_fb == 0 and res_fb.get("result") in ("queued", "replaced") and len(seen_cur) == 1 and seen_cur[0].get("id") == fb_parked["id"]
   and sc_fb.entries()[fb_k]["kind"] == q.FINISH and sc_fb.entries()[fb_k]["state"] == q.TRANSFERRING
   and q.Local("hs-fb").entries()[fb_k]["kind"] == q.FINISH and q.Local("hs-fb").entries()[fb_k]["state"] == "queued",
   "local_fallback_put clears stale held park in Scope shared_store (rc=%s, res=%s, seen=%s)" % (rc_fb, res_fb, [c.get("id") for c in seen_cur]))
q.Local("hs-fb").do([{"op": "remove", "key": fb_k}], "cleanup", defer=False)
# the fix round's finding: this host's own Local entry is a park the local put takes (one held here, or a same-tip built
# park), so the refusal is the shared store's, and its stale held park is the one judged and cleared
fb_h = q.host_name()
fb_pin = "commits origin lacks in its worktree here (%s)" % hs_origin[:10]
ok(q.held_refuses(dict(fb_parked, id="e-loc-other"), {"op": "put", "key": fb_k, "person": True,
                                                     "entry": job("hs-fb", id="probe", key=fb_k, branch=fb_br, repo=q.repo_word(hs_dir),
                                                                  kind=q.FINISH, tip=hs_origin, finish={"by": "typed"}, **{"from": fb_h})}),
   "held_refuses: a Local park held on another host draws the held refusal, so that entry is the one judged")
for shape, fb_sc, loc_e in (
        ("held here", "hs-fb-here", job("hs-fb", id="e-loc-here", key=fb_k, branch=fb_br, repo=q.repo_word(hs_dir), state=q.PARKED,
                          host=fb_h, pin_kind="", pinned_why=fb_pin,
                          park={"reason": "cap", "cls": "person", "code": "vendor cap", "at": 490, "by": fb_h, "wake": None})),
        ("same-tip built park", "hs-fb-built", job("hs-fb", id="e-loc-built", key=fb_k, branch=fb_br, repo=q.repo_word(hs_dir), state=q.PARKED,
                                    host="berth2", pin_kind="", pinned_why=fb_pin, tip=hs_origin,
                                    park={"reason": "built", "cls": "person", "code": "launch-declined", "at": 490,
                                          "by": "berth2", "wake": None}))):
    ok(not q.held_refuses(loc_e, {"op": "put", "key": fb_k, "person": True,
                                  "entry": job("hs-fb", id="probe", key=fb_k, branch=fb_br, repo=q.repo_word(hs_dir),
                                               kind=q.FINISH, tip=hs_origin, finish={"by": "typed"}, **{"from": fb_h})}),
       "held_refuses: a %s Local park draws no held refusal of this host's put" % shape)
    shutil.rmtree(sc_fb_git)
    subprocess.run(["git", "init", "-q", "--bare", str(sc_fb_git)], check=True)
    sc_fb = q.Scope(fb_sc, str(sc_fb_git))
    ok(sc_fb.do([{"op": "put", "key": fb_k, "entry": fb_parked}], "seed scope held park", defer=False) == ["queued"]
       and q.Local(fb_sc).do([{"op": "put", "key": fb_k, "entry": loc_e}], "seed local park", defer=False) == ["queued"],
       "seeded a stale held park in the Scope and a %s park in Local" % shape)
    seen_cur.clear()
    buf_fb = io.StringIO()
    with patch.object(q, "route", return_value=(sc_fb, True)), \
            patch.object(q, "fleet_hosts", side_effect=lambda p, local=False, scope=None: [fb_h] if local else []), \
            patch.object(q, "eligibility", return_value=None), patch.object(q, "berth_candidates", return_value=([fb_h], {})), \
            patch.object(q, "held_here", return_value=None), patch.object(q, "caller_unattended", return_value=False), \
            patch.object(q, "kick_soon"), patch.object(q, "held_park_stale", side_effect=_fake_stale), \
            contextlib.redirect_stdout(buf_fb):
        rc_fb = q.main(fb_argv)
    res_fb = json.loads(buf_fb.getvalue()) if buf_fb.getvalue().strip() else {}
    ok(rc_fb == 0 and res_fb.get("result") in ("queued", "replaced") and [c.get("id") for c in seen_cur] == [fb_parked["id"]]
       and sc_fb.entries()[fb_k]["kind"] == q.FINISH and sc_fb.entries()[fb_k]["state"] != q.PARKED,
       "a %s Local park: the Scope's stale held park is judged and cleared (rc=%s, res=%s, seen=%s)"
       % (shape, rc_fb, res_fb, [c.get("id") for c in seen_cur]))
    if fb_k in q.Local(fb_sc).entries():
        q.Local(fb_sc).do([{"op": "remove", "key": fb_k}], "cleanup", defer=False)
shutil.rmtree(sc_fb_git)
shutil.rmtree(hs_dir)
# a person's retry of a died tip keeps its deaths counted (ledger_restart would pop died_n)
E, k = claimed("fop-died", kind=q.FINISH, tip=SHA)
E[k].update(state="ended", outcome="died", died_n=2, ended_at=400, ran_on="node1")
E[k].pop("claimed_by", None)
E[k].pop("running_on", None)
r_d = apply(E, {"op": "put", "key": k, "entry": job("fop-died", id="fop-died-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"},
                                                     needs=["finish-queue", "keep"]), "person": True})
ok(r_d[0] is True and E[k].get("died_n") == 2, "person retry of a died tip keeps died_n 2 (%s, %s)" % (r_d, E[k].get("died_n")))
# a finish-pending park (a sweep's conversion of an outcome-less tombstone): a typed /finish's implicit --person waits
# out UNSAID_S as the tombstone did, past it the person's word goes on, and another --by's explicit --person clears it
for by, ended, want in (("typed", None, False), ("typed", -q.UNSAID_S - 60, True), ("manual", None, True)):
    E, k = claimed("fop-fp", kind=q.FINISH, tip=SHA)
    t_end = q.now() + (ended if ended is not None else -60)
    E[k].update(state=q.PARKED, ended_at=t_end, ran_on="buildbox",
                park={"reason": "its finish outcome has not arrived", "cls": "person", "code": "finish-pending",
                      "at": t_end, "by": "buildbox", "wake": "finished"})
    E[k].pop("claimed_by", None)
    E[k].pop("running_on", None)
    r_fp = apply(E, {"op": "put", "key": k, "entry": job("fop-fp", id="fop-fp-fin", kind=q.FINISH, tip=SHA, finish={"by": by},
                                                          needs=["finish-queue", "keep"]), "person": True})
    ok((r_fp[0] is True) == want and (want or r_fp[1].endswith("(its end not recorded yet)")),
       "person finish by %s over a finish-pending park ended %s s ago: %s (%s)"
       % (by, int(q.now() - t_end), "replaced" if want else "held", r_fp))
# a launched landing that parked again (a conflicted PR): a typed same-tip put hears that it stopped, never a bare launched
E, k = claimed("fop-unl", kind=q.FINISH, tip=SHA)
E[k].update(state=q.PARKED, outcome="launched", ended_at=q.now() - 60, ran_on="buildbox",
            park={"reason": "its pull request conflicts", "cls": "lander", "code": "pr-dirty", "at": q.now() - 60,
                  "by": "buildbox", "wake": "lander"})
E[k].pop("claimed_by", None)
E[k].pop("running_on", None)
r_unl = apply(E, {"op": "put", "key": k, "entry": job("fop-unl", id="fop-unl-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"},
                                                       needs=["finish-queue", "keep"]), "person": True})
ok(r_unl[0] is False and r_unl[1].endswith(": launched, its landing stopped (pr-dirty)"),
   "a typed same-tip put over a launched landing parked again hears that it stopped: %s" % (r_unl,))
E, k = claimed("fop-pub")
E[k].update(state=q.PARKED, park={"reason": "its budget is spent", "cls": "person", "code": "budget", "at": 500, "by": "node1", "wake": None},
            vendor_snapshot={"ref": "refs/x", "sha": "b" * 40, "pushed": True})
E[k].pop("claimed_by", None)
E[k].pop("running_on", None)
r_p = apply(E, {"op": "put", "key": k, "entry": job("fop-pub", id="fop-pub-fin", kind=q.FINISH, tip=SHA, finish={"by": "typed"},
                                                     needs=["finish-queue", "keep"]), "person": True, "queued_op_at": 501})
ok(r_p == (True, "replaced"), "person finish over a park whose snapshot is published: replaced (%s)" % (r_p,))

# another branch's parked job holding the same key is still refused even for a person finish put
E = {"repo--fop-other": job("fop-other", branch=branch("fop-other-a"), state=q.PARKED,
                            park={"reason": "its vendor build ended cap", "cls": "person", "code": "vendor cap", "at": 500, "by": "node1", "wake": None})}
fin_other = job("fop-other", id="fop-other-fin", branch=branch("fop-other-b"), kind=q.FINISH, tip=SHA, finish={"by": "typed"}, needs=["finish-queue", "keep"])
r_other = apply(E, {"op": "put", "key": "repo--fop-other", "entry": fin_other, "person": True})
ok(r_other[0] is False and r_other[1].startswith("busy parked: another branch's job"),
   "person finish over another branch's parked job: still refused (%s)" % (r_other,))

# CLI: enqueue --kind finish --person refuses unattended and SKIPPER_SCOPE callers
for env_name, env_val in (("CLAUDE_UNATTENDED", "dispatch"), ("REGATTA_UNATTENDED", "1"), ("SKIPPER_SCOPE", "dock")):
    rc, _, err = cli("enqueue", "--kind", "finish", "--repo", str(REPO), "--branch", branch("fop-cli"),
                     "--tip", SHA, "--finish", json.dumps({"by": "typed", "rule": "C", "from": "laptop"}),
                     "--person", "--host", "laptop", "--cap", "2", "--launchctl", "/bin/true",
                     "--prefix", "org.example.claude", "--jobbin", str(QB),
                     env={env_name: env_val})
    ok(rc == 2 and "--person" in err, "enqueue --kind finish --person under %s: refused exit 2 (%s %s)" % (env_name, rc, err.strip()))

# cancel_entry cancels a non-finish ledger entry whose state is `ended` (which ledger_state reads as PARKED)
E = {"repo--fop-ended": job("fop-ended", state="ended", outcome="cap", ended_at=500)}
ok(not q.entry_done(E["repo--fop-ended"]) and q.ledger_state(E["repo--fop-ended"]) == q.PARKED,
   "ended non-finish ledger entry is parked (not done) to cancel")
r_can = apply(E, {"op": "cancel", "key": "repo--fop-ended", "cond": {"id": E["repo--fop-ended"]["id"], "state": "ended"},
                  "job_id": E["repo--fop-ended"]["job_id"], "person": True, "by": "laptop", "at": 600})
ok(r_can == (True, q.DONE) and E["repo--fop-ended"]["state"] == q.DONE and E["repo--fop-ended"]["proof"]["road"] == "cancelled",
   "cancel op transitions ended-parked non-finish ledger entry to done (%s)" % (r_can,))

# cmd_cancel with a linked worktree and a torn store reports the torn store once (not twice), and ignores non-/.git common dirs
wt_fop = T / "wt-fop-torn"
subprocess.run(["git", "-C", str(REPO), "worktree", "add", "-q", "-b", branch("fop-torn"), str(wt_fop)], check=True)
try:
    class _TornFleet:
        name = "fleet"

        def view(self):
            raise q.Torn("corrupt ref")

    ns = argparse.Namespace(qid=None, repo=str(wt_fop), branch=branch("fop-torn"), no_fleet=False, fleet_only=False,
                            for_session=None, repo_default=False, host="laptop", cap=2, jobbin=str(QB),
                            prefix="org.example.claude", prefix_previous="", launchctl="/usr/bin/true", rch="")
    saved_st = q.stores
    q.stores = lambda reg=None: [_TornFleet()]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc_t = q.cmd_cancel(ns, ns)
    finally:
        q.stores = saved_st
    torn_lines = [line for line in buf.getvalue().splitlines() if line]
    ok(rc_t == 4 and torn_lines == ["queue unreadable — fleet: corrupt ref"],
       "cmd_cancel on linked worktree with torn store prints torn error once (%s %s)" % (rc_t, torn_lines))
    # bare-repo worktree (common dir ends in <name>.git, not /.git): cmd_cancel must not fold repo to bare's parent
    bare_wrap = T / "barewrap"
    bare_git = bare_wrap / "bare.git"
    bare_wt = bare_wrap / "bwt"
    bare_wrap.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q", "--bare", str(bare_git)], check=True)
    subprocess.run(["git", "-C", str(REPO), "push", "-q", str(bare_git), "main:main"], check=True)
    subprocess.run(["git", "--git-dir=%s" % bare_git, "worktree", "add", "-q", "-b", branch("fop-bare"), str(bare_wt), "main"], check=True)
    seen_repo = []
    saved_find = q.find
    q.find = lambda r, b, *a, **kw: (seen_repo.append(r), [])[1]
    q.stores = lambda reg=None: []
    try:
        ns_bare = argparse.Namespace(**dict(vars(ns), repo=str(bare_wt), branch=branch("fop-bare")))
        q.cmd_cancel(ns_bare, ns_bare)
    finally:
        q.find = saved_find
        q.stores = saved_st
    ok(seen_repo == [str(bare_wt.resolve())],
       "cmd_cancel keeps bare-repo worktree path intact (does not rewrite to bare parent: %s)" % (seen_repo,))
finally:
    subprocess.run(["git", "-C", str(REPO), "worktree", "remove", "--force", str(wt_fop)], check=False)

print("  S8: finish outcomes settle in either order, and only their recorded head proves completion")
from types import SimpleNamespace


def finished(E, k, **kw):
    op = dict(op="finish-result", key=k, job_id=E[k]["job_id"], n=E[k]["lease_n"],
              session="sess-run", at=400, outcome="launched", pr="7", head=SHA, gate="")
    op.update(kw)
    return apply(E, op)


for end_first in (False, True):
    E, k = claimed("s8-order", kind="finish", tip=SHA)
    end = q.end_op(k, E[k], {"session": "sess-run"})
    if end_first:
        apply(E, end)
    r = finished(E, k)
    ok(r == (True, "landing") and E[k]["head"] == SHA and E[k]["pr"] == 7,
       "finished carries the PR/head into landing, end first=%s (%s)" % (end_first, r))
    if not end_first:
        apply(E, end)
    ok(E[k]["state"] == "landing" and len(E[k]["history"]) == 1,
       "a late end never overwrites landing or records a second attempt")
    old = copy.deepcopy(E)
    ok(not finished(E, k)[0] and E == old, "a finished replay changes nothing")
    moved = dict(op="prove", key=k, job_id=E[k]["job_id"], at=500, proof={"head": "b" * 40, "pr": 7})
    ok(apply(E, moved) == (True, "parked") and E[k]["park"]["code"] == "head moved", "another merged head parks")
    ok(not apply(E, moved)[0] and E[k]["state"] == "parked", "a repeated wrong-head proof never marks done")

for end_first in (False, True):
    E, k = claimed("s8-start", kind="finish", tip=SHA)
    if end_first:
        apply(E, q.end_op(k, E[k], {"session": "sess-run"}))
    r = finished(E, k, outcome="never-started", gate="never-started")
    ok(r == (True, "queued") and len(q.step_counted(E[k])) == 1 and len(E[k]["history"]) == 1,
       "never-started queues under its host budget, either end order (%s)" % (r,))
    old = copy.deepcopy(E)
    ok(not finished(E, k, n=0)[0] and E == old, "a stale lease result cannot change a queued retry")

E, k = claimed("s8-stop", kind="finish", tip=SHA)
r = finished(E, k, outcome="stopped", gate="G1r")
ok(r == (True, "parked") and E[k]["park"]["code"] == "G1r" and E[k]["park"]["wake"] == "lander",
   "a stopped landing parks with its gate and lander wake")
old = copy.deepcopy(E)
r = apply(E, {"op": "put", "key": k, "person": True,
              "entry": job("s8-stop", id="typed-finish", kind="finish", tip=SHA, finish={"by": "typed"})})
ok(not r[0] and r[1].startswith("ran ") and E == old,
   "a person's finish put cannot bypass the same-tip stopped refusal")
new = job("s8-stop", id="fix-round")
r = apply(E, {"op": "put", "key": k, "entry": new})
ok(r == (True, "replaced") and E[k]["job_id"] == "job-s8-stop" and E[k]["step"] == 2 and not q.step_counted(E[k]),
   "a fix round over a finish park starts its own step, retaining the job and lease")

E, k = claimed("s8-tomb", kind="finish", tip=SHA)
apply(E, q.end_op(k, E[k], {"session": "sess-run"}))
r = apply(E, {"op": "put", "key": k, "entry": job("s8-tomb", id="fix-tomb")})
ok(r[0] and E[k]["step"] == 2 and E[k]["job_id"] == "job-s8-tomb" and not q.step_counted(E[k]),
   "a fix build over a raw finish tombstone also starts its own step")

# limit-finish-pending: a finish-pending park accepts its own finish-result (even if session was empty on the ended
# lease, fenced by job_id and lease_n), turning into a lander-wake stop that a --by chain or new-tip put replaces;
# another session's finish-pending park or a mismatched lease stays stale
for empty_sid, new_tip in ((False, SHA), (False, "c" * 40), (True, "c" * 40)):
    E, k = claimed("s8-fp", kind="finish", tip=SHA)
    if empty_sid:
        E[k]["session"] = ""
    apply(E, q.end_op(k, E[k], {"session": E[k]["session"]}))
    apply(E, q.legacy_finish_op(k, E[k], 500, "buildbox"))
    ok(E[k]["state"] == q.PARKED and E[k]["park"]["code"] == "finish-pending",
       "setup parked finish-pending (empty_sid=%s)" % empty_sid)
    if empty_sid:
        # wrong job_id or wrong lease_n stays rejected
        ok(finished(E, k, job_id="wrong-job", outcome="stopped", gate="no-landing") == (False, "another job"),
           "empty-session finish-pending rejects wrong job_id")
        ok(finished(E, k, n=99, outcome="stopped", gate="no-landing") == (False, "stale"),
           "empty-session finish-pending rejects wrong lease_n")
    else:
        ok(finished(E, k, session="other-sess", outcome="stopped", gate="no-landing") == (False, "stale"),
           "finish-pending with a session rejects a different session")
    r_fp_res = finished(E, k, outcome="stopped", gate="no-landing", pr="", head="")
    ok(r_fp_res == (True, "parked") and E[k]["park"]["wake"] == "lander" and E[k]["gate"] == "no-landing",
       "finish-result folds into finish-pending (empty_sid=%s): %s" % (empty_sid, r_fp_res))
    r_fp_put = apply(E, {"op": "put", "key": k,
                         "entry": job("s8-fp", id="chain-reput", kind="finish", tip=new_tip,
                                      finish={"by": "chain", "skip": ["acct-a"]}, needs=["finish-queue", "keep"])})
    ok(r_fp_put == (True, "replaced") and E[k]["state"] == "queued" and E[k]["tip"] == new_tip,
       "chain put after finish-result over finish-pending replaces (empty_sid=%s, same_tip=%s): %s"
       % (empty_sid, new_tip == SHA, r_fp_put))

# a sessionless tombstone that has its outcome keeps it: a start's own `failed`, a retired host's `died`
for out in ("failed", "died"):
    E, k = claimed("s8-fp-said", kind="finish", tip=SHA)
    apply(E, q.end_op(k, E[k], {"session": E[k]["session"]}))
    E[k].update(session="", outcome=out)
    before = copy.deepcopy(E)
    for late, gate in (("stopped", "no-landing"), ("never-started", "refused")):
        ok(finished(E, k, outcome=late, gate=gate, pr="", head="") == (False, "stale") and E == before,
           "a late %s never overwrites a sessionless %s tombstone" % (late, out))

E, k = claimed("s8-no-head", kind="finish", tip=SHA)
ok(finished(E, k, head="")[1] == "parked" and E[k]["park"]["code"] == "landing-proof-missing",
   "a launched reply with no owned head never becomes done")
for outcome in ("launched", "landed"):
    for end_first in (False, True):
        for pr, head in (("", ""), ("7", ""), ("", SHA), ("7", SHA)):
            E, k = claimed("s8-alias", kind="finish", tip=SHA)
            if end_first:
                apply(E, q.end_op(k, E[k], {"session": "sess-run"}))
            r = finished(E, k, outcome=outcome, pr=pr, head=head)
            proved = bool(pr and head)
            ok(r == (True, "landing" if proved else "parked") and E[k]["outcome"] == "launched"
               and len(E[k]["history"]) == 1,
               "%s verifies the receipt, end first=%s, PR=%s head=%s" % (outcome, end_first, bool(pr), bool(head)))
            if proved:
                ok(apply(E, dict(op="prove", key=k, job_id=E[k]["job_id"], at=500,
                                 proof={"head": SHA, "pr": 7})) == (True, "done"),
                   "%s completes only after the recorded head's merge" % outcome)
            else:
                ok(E[k]["park"]["code"] == "landing-proof-missing", "%s with an incomplete receipt stays parked" % outcome)
E, k = claimed("s8-proof", kind="finish", tip=SHA)
finished(E, k)
with patch.object(q, "repo_path", return_value=T / "missing-landing-checkout"):
    ok(q.landing_sweep_op(k, E[k], 500, "buildbox") is None, "a missing checkout proves no merge")
    op = q.landing_sweep_op(k, E[k], 400 + q.LANDING_MAX, "buildbox")
    C = copy.deepcopy(E)
    ok(apply(C, op) == (True, "parked") and C[k]["park"]["code"] == "landing-timeout",
       "the landing bound still parks when the checkout is missing")
with patch.object(q, "git_in", return_value=(0, "https://github.com/test/repo.git")):
    for head, merged, state, expected in ((SHA, None, "open", None), (SHA, "today", "closed", "prove"),
                                          ("b" * 40, "today", "closed", "prove"), (SHA, None, "closed", "unland")):
        pr = {"head": {"ref": E[k]["branch"], "sha": head}, "merged_at": merged, "merge_commit_sha": "c" * 40, "state": state}
        # a head the landing did not record asks the PR's comments for restack receipts too: none here
        with patch.object(q.common, "api", side_effect=lambda m, path, *a, **kw: (200, [] if "/comments" in path else pr)):
            op = q.landing_sweep_op(k, E[k], 500, "buildbox")
        ok((op or {}).get("op") == expected, "the sweep reads merge/close proof (%s, %s)" % (merged, state))
        if merged and head == SHA:
            C = copy.deepcopy(E)
            ok(apply(C, op) == (True, "done") and C[k]["proof"]["head"] == SHA, "an exact merged head proves done")
    # S8's landing review: a conflicted open PR unlands to the lander's wake, which a new tip's put then takes
    dirty = {"head": {"ref": E[k]["branch"], "sha": SHA}, "merged_at": None, "state": "open", "mergeable_state": "dirty"}
    with patch.object(q.common, "api", return_value=(200, dirty)):
        op = q.landing_sweep_op(k, E[k], 500, "buildbox")
    ok((op or {}).get("op") == "set" and op["fields"] == {"dirty_since": 500},
       "a conflicted open PR is first noted, giving pr restack its chance (%s)" % (op,))
    C = copy.deepcopy(E)
    ok(apply(C, op)[0] and C[k]["state"] == "landing" and C[k]["dirty_since"] == 500, "the note keeps it landing")
    with patch.object(q.common, "api", return_value=(200, dirty)):
        ok(q.landing_sweep_op(k, C[k], 500 + q.DIRTY_WAIT - 1, "buildbox") is None, "inside two sweeps nothing moves")
        op = q.landing_sweep_op(k, C[k], 500 + q.DIRTY_WAIT, "buildbox")
    ok((op or {}).get("op") == "unland" and op.get("code") == "pr-dirty", "still conflicted past two sweeps, it unlands (%s)" % (op,))
    clean = dict(dirty, mergeable_state="clean")
    with patch.object(q.common, "api", return_value=(200, clean)):
        op2 = q.landing_sweep_op(k, C[k], 600, "buildbox")
    ok((op2 or {}).get("op") == "set" and op2["fields"] == {"dirty_since": None}, "a restacked, clean PR clears the note")
    ok(apply(C, op) == (True, "parked") and C[k]["park"]["code"] == "pr-dirty" and C[k]["park"]["wake"] == "lander",
       "a conflicted landing parks with the lander's wake")
    r = apply(C, {"op": "put", "key": k,
                  "entry": job("s8-proof", id="new-tip", kind="finish", tip="d" * 40, finish={"by": "sweep"})})
    ok(r == (True, "replaced") and C[k]["job_id"] == E[k]["job_id"],
       "a new tip's unattended finish takes the conflicted landing's park, the job kept (%s)" % (r,))
    C = copy.deepcopy(E)
    moved = dict(op="prove", key=k, job_id=E[k]["job_id"], at=500, proof={"head": "b" * 40, "pr": 7})
    apply(C, moved)
    new = job("s8-proof", id="new-tip-2", kind="finish", tip="d" * 40, finish={"by": "sweep"})
    r = apply(C, {"op": "put", "key": k, "entry": new})
    ok(not r[0] and r[1].startswith("busy parked") and C[k]["park"]["code"] == "head moved",
       "a person-class park (head moved) refuses an unattended put (R6) (%s)" % (r,))
    r = apply(C, {"op": "put", "key": k, "person": True, "entry": dict(new, id="new-tip-3")})
    ok(r == (True, "replaced"), "a person's put clears the head-moved park (%s)" % (r,))
    C = copy.deepcopy(E)
    apply(C, moved)
    r = apply(C, {"op": "put", "key": k, "person": True, "entry": dict(new, id="same-tip-person", tip=SHA)})
    ok(r == (True, "replaced"), "a person's same-tip put clears a person-class park too (round 2) (%s)" % (r,))
    # gh-quota-5: a sweep reads every landing PR of a repo in one GraphQL query; landing_sweep_op then makes no REST read
    calls = []

    def gql(method, path, body=None, **kw):
        calls.append((method, path))
        if method == "POST" and path == "/graphql":
            q_text = body["query"]
            ok(body["variables"] == {"o": "test", "n": "repo"} and "p7: pullRequest(number: 7)" in q_text
               and "mergeStateStatus" in q_text, "the prefetch asks the repo's PRs by number in one query")
            return 200, {"data": {"repository": {"p7": {
                "number": 7, "state": "MERGED", "mergedAt": "2026-12-10T00:00:00Z", "mergeCommit": {"oid": "c" * 40},
                "headRefName": E[k]["branch"], "headRefOid": SHA, "baseRefName": "main", "mergeStateStatus": "UNKNOWN"}}}}
        return 503, {}
    P = dict(E)
    P[k] = dict(E[k], pr="7", head=SHA)
    with patch.object(q.common, "api", side_effect=gql):
        q.prefetch_prs(P)
        op = q.landing_sweep_op(k, P[k], 500, "buildbox")
    ok([c for c in calls if c[0] == "GET"] == [] and len([c for c in calls if c[0] == "POST"]) == 1,
       "a prefetched PR costs one GraphQL query and no REST read (%s)" % (calls,))
    ok((op or {}).get("op") == "prove" and op["proof"] == {"pr": "7", "head": SHA, "merge": "c" * 40, "at": 1796860800},
       "the prefetched merge proves the landing as the REST read did (%s)" % (op,))
    shaped = q._pr_shape({"number": 8, "state": "OPEN", "mergedAt": None, "mergeCommit": None, "headRefName": "b",
                          "headRefOid": SHA, "baseRefName": "main", "mergeStateStatus": "DIRTY"})
    ok(shaped == {"number": 8, "state": "open", "merged_at": None, "merge_commit_sha": None,
                  "head": {"ref": "b", "sha": SHA}, "base": {"ref": "main"}, "mergeable_state": "dirty"},
       "an open conflicted PR reads as REST's open and dirty (%s)" % (shaped,))
    ok(q._pr_shape({"number": 9, "state": "CLOSED", "mergedAt": "x", "headRefName": "b"})["merged_at"] is None
       and q._pr_shape(None) is None and q._pr_shape({"number": 9, "state": "?"}) is None,
       "a closed PR has no merge; a node that does not read is no answer")
    ok(q._pr_shape({"number": 9, "state": "MERGED", "mergedAt": "x", "mergeCommit": None, "headRefName": "b"}) is None
       and q._pr_shape({"number": 9, "state": "OPEN", "mergeStateStatus": "UNKNOWN", "headRefName": "b"}) is None,
       "a merge with no merge commit, or an open PR GitHub has not judged, is left to the REST read")
    q._PR_PREFETCH[("test/repo", "7")] = (0, {"state": "open"})
    with patch.object(q.common, "api", return_value=(200, {"from": "rest"})):
        ok(q.landing_pr("test/repo", "7") == (200, {"from": "rest"}), "an answer older than its sweep's pass is never served")
    q._PR_PREFETCH[("test/repo", "7")] = (q.time.time(), {"state": "open"})
    with patch.object(q.common, "api", side_effect=AssertionError("no REST read")):
        ok(q.landing_pr("Test/Repo", "07") == (200, {"state": "open"}), "the number is read as a number, the slug in any case")
    ok(q._PR_NUM.fullmatch("²") is None, "a digit that is no ASCII digit is no PR number")
    # the live shapes: a 200 with a null alias and an `errors` entry; more than PR_BATCH; an entry the loop never judges
    many = {}
    for n in range(1, q.PR_BATCH + 2):
        many["m%d" % n] = dict(E[k], pr=str(n), head=SHA)
    many["done"] = dict(E[k], pr="999", head=SHA, state="done")
    posts, gets = [], []

    def partial(method, path, body=None, **kw):
        if method == "POST":
            asked = [int(w[1:-1]) for w in body["query"].split() if w.startswith("p") and w[1:-1].isdigit() and w.endswith(":")]
            posts.append(asked)
            nodes = {"p%d" % x: {"number": x, "state": "CLOSED", "mergedAt": None, "mergeCommit": None,
                                 "headRefName": E[k]["branch"], "headRefOid": SHA, "mergeStateStatus": "UNKNOWN"}
                     for x in asked if x != 2}
            nodes["p2"] = None
            return 200, {"data": {"repository": nodes}, "errors": [{"type": "NOT_FOUND", "path": ["repository", "p2"]}]}
        gets.append(path)
        return 503, {}
    with patch.object(q.common, "api", side_effect=partial):
        q.prefetch_prs(many)
        q.landing_pr("test/repo", "2")
        q.landing_pr("test/repo", "1")
    ok(len(posts) == 2 and sorted(x for p_ in posts for x in p_) == list(range(1, q.PR_BATCH + 2)),
       "more than PR_BATCH PRs take two queries, and an entry the loop never judges (done) is left out (%s)" % (posts,))
    ok(gets == ["/repos/test/repo/pulls/2"], "a null alias beside the others goes by REST, the others are served (%s)" % (gets,))
    q._PR_PREFETCH.clear()
    calls.clear()
    with patch.object(q.common, "api", side_effect=lambda m, p, b=None, **kw: (calls.append((m, p)) or (502, {}))):
        q.prefetch_prs(P)
        q.landing_sweep_op(k, P[k], 500, "buildbox")
    ok([c[0] for c in calls] == ["POST", "GET"],
       "a failed query leaves the PR to its own REST read, and clears the last sweep's answers (%s)" % (calls,))
    q._PR_PREFETCH.clear()
    with patch.object(q.common, "api", return_value=(503, {})):
        ok(q.landing_sweep_op(k, E[k], 500, "buildbox") is None, "an unread PR leaves the landing waiting")
        op = q.landing_sweep_op(k, E[k], 400 + q.LANDING_MAX, "buildbox")
        ok(apply(E, op) == (True, "parked") and E[k]["park"]["code"] == "landing-timeout", "48 hours without proof parks")
print("  head-moved-own-push: a merge at the landing's own later head ends done; a head no landing made still parks (R5)")
HA, HB, HC, HD, HX = SHA, "b" * 40, "c" * 40, "d" * 40, "e" * 40


def proved(E, k, head, **kw):
    return apply(E, dict(op="prove", key=k, job_id=E[k]["job_id"], at=500, proof=dict({"head": head, "pr": 7}, **kw)))


# readies A, pushes its own fix B, readies again: the run's receipt is B, with A beside it
E, k = claimed("own-reready", kind="finish", tip=SHA)
r = finished(E, k, head=HB, heads=[HA, HB, "not-a-sha", HA])
ok(r == (True, "landing") and E[k]["head"] == HB and E[k]["heads"] == [HA],
   "a re-readied landing records its last head and its earlier one, nothing else (%s %s)" % (r, E[k].get("heads")))
C1 = copy.deepcopy(E)
ok(proved(C1, k, HB) == (True, "done") and C1[k]["proof"]["road"] == "landed" and C1[k]["proof"]["head"] == HB,
   "  B merges: done, landed")
C1 = copy.deepcopy(E)
ok(proved(C1, k, HA) == (True, "done"), "  a merge at its first ready head A is its own too")
C1 = copy.deepcopy(E)
ok(proved(C1, k, HX)[1] == "parked" and C1[k]["park"]["code"] == "head moved",
   "  a head no landing readied still parks head moved (R5 kept)")
# readies A, pushes its own fix B and lets automerge take it: the session ended on B
E, k = claimed("own-push", kind="finish", tip=SHA)
finished(E, k, head=HA, heads=HB)
ok(E[k]["head"] == HA and E[k]["heads"] == [HB], "the head its session ended on rides beside the ready head")
ok(proved(copy.deepcopy(E), k, HB) == (True, "done"), "  a merge at the landing's own pushed head B: done, landed")
# the old receipt shape (no heads) keeps today's check
E, k = claimed("own-none", kind="finish", tip=SHA)
finished(E, k)
ok("heads" not in E[k] and proved(copy.deepcopy(E), k, HB)[1] == "parked", "no other heads: only the readied one proves")
# pr restack's receipts: a rebase of an owned head is owned, link by link; one from a stranger's head is not
E, k = claimed("own-restack", kind="finish", tip=SHA)
finished(E, k)
C1 = copy.deepcopy(E)
ok(proved(C1, k, HC, restacks=[[HA, HC]]) == (True, "done") and C1[k]["proof"]["restacks"] == [[HA, HC]],
   "a restack of the readied head merges: done, its receipt kept on the proof")
ok(proved(copy.deepcopy(E), k, HC, restacks=[[HA, HD], [HD, HC]]) == (True, "done"), "  two restacks in a row too")
for bad, why in (([[HX, HC]], "from a head the landing never had"), ([[HC, HA]], "the wrong way round"),
                 ([[HA, "c" * 39]], "a short sha"), ("HA>HC", "not a list")):
    C1 = copy.deepcopy(E)
    ok(proved(C1, k, HC, restacks=bad)[1] == "parked" and C1[k]["park"]["code"] == "head moved",
       "  a restack receipt %s proves nothing: parked" % why)
# a later landing's receipt replaces the earlier one's heads; a cleared step drops them
E, k = claimed("own-later", kind="finish", tip=SHA)
finished(E, k, head=HB, heads=[HA])
q.ledger_restart(E[k], False)
ok("heads" not in E[k] and "head" not in E[k], "a restarted step keeps no earlier landing's heads")
MANY = ["%040x" % i for i in range(40)]
ok(q.sha_list("%s, %s,%s,x" % (HA, HB, HA)) == [HA, HB] and q.sha_list([HA] * 3 + MANY) == MANY[-20:],
   "sha_list reads a comma list or a list, full shas once each, the newest 20")
ok(q.owned_heads({"head": HA, "heads": MANY}) == {HA, *MANY[-19:]},
   "owned_heads keeps the recorded head and the newest 19 others beside it")

# the sweep reads the receipts from the PR's comments only for a head the landing did not record
E, k = claimed("own-sweep", kind="finish", tip=SHA)
finished(E, k, head=HA, heads=[HB])
merged = {"head": {"ref": E[k]["branch"], "sha": HC}, "merged_at": "today", "merge_commit_sha": HD, "state": "closed"}


def gh(comments, status=200, calls=None):
    def api(method, path, *a, **kw):
        if calls is not None:
            calls.append(path)
        if "/comments" in path:
            return status, comments
        if path == "/user":
            return 200, {"login": "fleet-bot"}
        return 200, dict(merged)
    return api


red = {"user": {"login": "fleet-bot"}, "author_association": "OWNER", "body": "<!-- pr-restack pushed=%s --> <!-- pr-restack red=%s --> "
       "<!-- pr-restack red-from=%s -->\n**pr restack:** …" % (HC, HC, HB)}
dirty = {"user": {"login": "fleet-machine"}, "author_association": "COLLABORATOR", "body": "<!-- pr-restack pushed=%s --> <!-- pr-restack from=%s -->\n…" % (HC, HA)}
noise = [{"user": {"login": "fleet-bot"}, "author_association": "OWNER", "body": "<!-- pr-restack tip=%s -->\nnot restacked" % HA},
         {"user": {"login": "fleet-bot"}, "author_association": "OWNER",
          "body": "<!-- pr-restack pushed=%s --> <!-- pr-restack from=%s -->" % (HD, HX)}]
REG = T / "restack-repos.json"   # the registry's machine account: the other Mac's agents
REG.write_text(json.dumps({"machine_account": "fleet-machine"}))
with patch.object(q, "git_in", return_value=(0, "https://github.com/test/repo.git")), \
        patch.object(q.common, "repos_json", return_value=REG):
    for comments, label in (([red], "the red road's marks (S2's #1290)"), ([dirty], "the dirty road's from mark")):
        with patch.object(q.common, "api", side_effect=gh(noise + comments)):
            op = q.landing_sweep_op(k, E[k], 500, "buildbox")
        C1 = copy.deepcopy(E)
        ok(op["op"] == "prove" and apply(C1, op) == (True, "done"),
           "a merge at a restack of the landing's head is proved by %s (%s)" % (label, op.get("proof")))
    # every host reads a receipt alike: the owner's (the laptop's restack) by OWNER on a machine-account host, the
    # machine account's by name on the owner's laptop, either where /user does not answer
    owners = dict(dirty, user={"login": "the-owner"}, author_association="OWNER")
    for me, comments, label in (("fleet-machine", [owners], "the owner's receipt, swept as the machine account"),
                                ("the-owner", [dirty], "the machine account's receipt, swept as the owner"),
                                (None, [dirty], "the machine account's receipt where /user is unread")):
        def api(method, path, *a, _me=me, _c=comments, **kw):
            if path == "/user":
                return (200, {"login": _me}) if _me else (401, {})
            return gh(noise + _c)(method, path, *a, **kw)
        with patch.object(q.common, "api", side_effect=api):
            op = q.landing_sweep_op(k, E[k], 500, "buildbox")
        ok(op["op"] == "prove" and apply(copy.deepcopy(E), op) == (True, "done"), "  %s proves done" % label)
    # an entry already parked "head moved" (S2's live park) is proved done once its receipt is read
    P1 = copy.deepcopy(E)
    with patch.object(q.common, "api", side_effect=gh(noise)):
        apply(P1, q.landing_sweep_op(k, P1[k], 500, "buildbox"))
    with patch.object(q.common, "api", side_effect=gh(noise + [red])):
        op = q.landing_sweep_op(k, P1[k], 600, "buildbox")
    ok(P1[k]["park"]["code"] == "head moved" and apply(P1, op) == (True, "done"),
       "  a parked 'head moved' entry is proved done by a receipt read later")
    for who, assoc in (("stranger", "NONE"), ("read-only-friend", "COLLABORATOR"), ("org-peer", "MEMBER")):
        outsider = dict(dirty, user={"login": who}, author_association=assoc)
        with patch.object(q.common, "api", side_effect=gh(noise + [outsider])):
            op = q.landing_sweep_op(k, E[k], 500, "buildbox")
        C1 = copy.deepcopy(E)
        ok("restacks" not in op["proof"] and apply(C1, op)[1] == "parked" and C1[k]["park"]["code"] == "head moved",
           "  a receipt from %s (%s), not a login pr restack runs as, proves nothing: parked (R5)" % (who, assoc))
    with patch.object(q.common, "api", side_effect=gh(None, status=503)):
        ok(q.landing_sweep_op(k, E[k], 500, "buildbox") is None, "  unread comments: no proof and no park this sweep")
        op = q.landing_sweep_op(k, E[k], 400 + q.LANDING_MAX, "buildbox")
        ok((op or {}).get("op") == "unland" and op.get("code") == "landing-timeout",
           "  comments unread for 48 hours: the landing bound still parks it (%s)" % (op,))
    full = [{"user": {"login": "fleet-bot"}, "author_association": "OWNER", "body": "a note"}] * 100   # every page full: the newest are unread
    with patch.object(q.common, "api", side_effect=gh(full)):
        ok(q.restack_receipts("test/repo", 7) is None and q.landing_sweep_op(k, E[k], 500, "buildbox") is None,
           "  a read that ends on a full last page is unread: no proof, no park")
    calls = []
    merged["head"]["sha"] = HB
    with patch.object(q.common, "api", side_effect=gh([], calls=calls)):
        op = q.landing_sweep_op(k, E[k], 500, "buildbox")
    ok(apply(copy.deepcopy(E), op) == (True, "done") and not [c for c in calls if "/comments" in c],
       "  a merge at a head the landing recorded reads no comments (%s)" % (calls,))

E, k = claimed("s8-hand", tip=SHA)
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
with patch.object(q, "landed_mod", return_value=SimpleNamespace(judge=lambda *a, **kw: ("landed", "hand proof", {}),
                                                            heads=lambda *a: (SHA, SHA), live_tip=lambda *a: SHA)):
    op = q.landing_sweep_op(k, E[k], 500, "laptop")
    ok(apply(E, op) == (True, "done"), "a parked built job can be proved landed by hand")
E, k = claimed("s8-gone", tip=SHA)
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
with patch.object(q, "landed_mod", return_value=SimpleNamespace(judge=lambda *a, **kw: ("gone", "no proof", {}))), \
        patch.object(q, "park_spent", return_value=("superseded", "origin's branch is gone")):
    op = q.landing_sweep_op(k, E[k], 500, "laptop")
    ok(apply(E, op) == (True, "parked") and E[k]["park"]["code"] == "branch-gone", "branch deletion alone parks, never proves done")
    ok(apply(E, dict(op="expire", key=k, at=9999999)) == (False, "kept"), "expiry refuses an unproved departure")

print("  S8's landing review, round 2: stops spend nothing, park_spent's roads, legacy failed tombstones")
E, k = claimed("s8-stops", kind="finish", tip=SHA)
for n in range(3):
    if n:
        E[k].update(state="running", running_on="laptop", session="sess-%d" % n, lease_n=n + 1)
        E[k].pop("park", None)
    finished(E, k, outcome="stopped", gate="G1r", session=E[k]["session"], n=E[k]["lease_n"])
ok(E[k]["state"] == "parked" and not q.step_counted(E[k]), "three gate stops spend no step budget (%s)"
   % [a.get("cls") for a in E[k]["history"]])
E, k = claimed("s8-budget", kind="finish", tip=SHA)
ends = 0
for n in range(q.STEP_HARD + 1):
    if E[k]["state"] != "running":
        if E[k]["state"] == "parked":
            break
        E[k].update(state="running", running_on="laptop", session="sess-b%d" % n, lease_n=E[k]["lease_n"] + 1)
    finished(E, k, outcome="never-started", gate="never-started", session=E[k]["session"], n=E[k]["lease_n"])
    ends += 1
# park-prevention S4 (D3-B): a never-started end is a host end, counted once per host; every end counts toward the hard cap
ok(E[k]["state"] == "parked" and E[k]["park"]["cls"] == "budget" and ends == q.STEP_HARD
   and len(q.step_counted(E[k])) == 1,
   "never-started ends on one host count once, and park at the hard cap (%d ends: %s)" % (ends, E[k].get("park")))
r = apply(E, {"op": "put", "key": k, "person": True,
              "entry": job("s8-budget", id="person-budget", kind="finish", tip=SHA, finish={"by": "typed"})})
ok(r == (True, "replaced"), "a person's same-tip put clears a spent budget's park (R6, round 2) (%s)" % (r,))
E, k = claimed("s8-roads", tip=SHA)
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True})
with patch.object(q, "landed_mod", return_value=SimpleNamespace(judge=lambda *a, **kw: ("unknown", "no read", {}),
                                                            heads=lambda *a: ("c" * 40, SHA), live_tip=lambda *a: SHA)), \
        patch.object(q, "git_in", return_value=(0, "c" * 40)):
    with patch.object(q, "park_spent", return_value=("landed", "merged by hand")):
        op = q.landing_sweep_op(k, E[k], 500, "laptop")
    ok((op or {}).get("op") == "prove" and op["proof"]["sha"] == "c" * 40, "park_spent's landed road proves done (%s)" % (op,))
    with patch.object(q, "park_spent", return_value=("superseded", "its pull request closed unmerged")):
        op = q.landing_sweep_op(k, E[k], 500, "laptop")
    ok((op or {}).get("op") == "prove" and op.get("road") == "superseded",
       "a closed unmerged PR over a park keeps main's superseded proof (%s)" % (op,))
    with patch.object(q, "park_spent", return_value=("superseded", "origin's branch is gone")):
        op = q.landing_sweep_op(k, E[k], 500, "laptop")
    ok((op or {}).get("op") == "branch-gone" and op.get("why"), "only a gone branch parks branch-gone, with its why")
legacy = dict(job("s8-legacy", kind="finish", tip=SHA), state="ended", outcome="failed", gate=None,
              end_why="refused for good", session="sess-run", ran_on="laptop", ended_at=100)
op = q.legacy_finish_op("repo--s8-legacy", legacy, 900, "laptop")
ok(op["fields"]["park"]["code"] == "failed" and op["why"] == "refused for good" and op["nocard"],
   "a failed tombstone parks under its own words, with no second card (%s)" % (op,))
op = q.legacy_finish_op("repo--s8-legacy", dict(legacy, outcome="launched"), 900, "laptop")
ok(op["fields"]["park"]["code"] == "landing-proof-missing" and not op["nocard"], "a legacy launched one keeps its proof-missing park")

print("  S8: vendor failures use the same job budget; a sole builder stays eligible after its backoff")
E, k = claimed("s8-vendor")
rec = dict(mode="vendor", outcome="failed", turns=1, ended=300, session="sess-run", model="model-x", effort="high", end_reason="failed")
with patch.object(q, "free_fields", return_value={}), patch.object(q, "now", return_value=300):
    for n in range(q.STEP_ATTEMPTS):
        E[k].update(state="running", running_on="laptop", session="sess-run", lease_n=n + 1)
        op = q.vendor_end_op(k, E[k], dict(rec, built=n == 0), str(REPO), "laptop", "fleet:" + k)
        r = apply(E, op)
        ok(E[k]["job_id"] == "job-s8-vendor" and len(q.step_counted(E[k])) == n + 1,
           "vendor retry %d spends one attempt of this job" % (n + 1))
        ok(E[k].get("vendor_retry_built") is True, "vendor retry %d retains this step's earlier build" % (n + 1))
        if n < q.STEP_ATTEMPTS - 1:
            ok(r[1] == "queued" and not E[k].get("refused_until") and E[k].get("not_before", 0) > 300,
               "retry backs off without skipping its only builder for an hour")
    ok(E[k]["state"] == "parked" and E[k]["park"]["cls"] == "budget", "vendor retries park at the common step budget")
    ok(E[k].get("vendor_end_session") == rec["session"] and E[k].get("vendor_next", "").startswith("parked for a person"),
       "a budget park retains its end receipt and tells a replay that it parked")
    r = apply(E, dict(op="put", key=k, person=True, entry=job("s8-vendor", id="next-build")))
    ok(r[0] and not E[k].get("vendor_retry_built"), "a fresh build put does not inherit the previous step's built marker")
# park-prevention S2: the settle's code is holdcode's table's (a held end of these words `other`, a cap `cap`); S8's
# class is its cls
for out, code in (("held", "other"), ("cap", "cap")):
    E, k = claimed("s8-" + out)
    op = q.vendor_end_op(k, E[k], dict(rec, outcome=out), str(REPO), "laptop", "fleet:" + k)
    ok(apply(E, op)[1] == "parked" and E[k]["history"][-1]["cls"] == "unfinished"
       and E[k]["history"][-1]["code"] == code, "vendor %s is classed unfinished" % out)
print("  S11: lifetime cuts continue twice on their own arm, then park under the live step budget")
cut_rec = dict(rec, turns=3, failure_class="unfinished", failure_code="vendor-lifetime-cap")
for drawn in (False, True):
    E, k = claimed("s11-cut-" + str(drawn), args=["--tier", "worker"],
                   env={"DISPATCH_ARM": "gpt-mid:4:2026-12-05:0"} if drawn else {})
    for n in range(3):
        if n:
            apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 400 + n, "job": "cut-job"})
            E[k].update(state="running", session="sess-run", started=410 + n)
        with patch.object(q, "free_fields", return_value={}), patch.object(q, "now", return_value=500 + n):
            op = q.vendor_end_op(k, E[k], dict(cut_rec, built=n == 0, ended=500 + n), str(REPO), "laptop", "fleet:" + k)
        before = copy.deepcopy(E)
        stale = dict(op, n=E[k]["lease_n"] + 1)
        ok(apply(E, stale) == (False, "stale") and E == before, "a cut's stale lease changes nothing")
        r = apply(E, op)
        ok(E[k]["job_id"] == "job-s11-cut-" + str(drawn) and E[k]["step"] == 1
           and E[k]["history"][-1]["code"] == "vendor-lifetime-cap" and len(q.step_counted(E[k])) == n + 1,
           "cut %d keeps the job, step and lifetime cause (drawn=%s)" % (n + 1, drawn))
        ok(E[k].get("vendor_retry_built") is True, "a later cut with no new build retains the earlier build")
        if n < 2:
            ok(r == (True, "queued") and E[k].get("continue") is True and not E[k].get("refused_until")
               and E[k]["vendor_next"].startswith("re-queued") and E[k]["vendor_retries"] == n + 1,
               "cut %d continues without skipping its only builder" % (n + 1))
            ok(("--model" not in E[k]["args"]) == drawn and E[k]["args"][:2] == ["--tier", "worker"],
               "the continuation retains its arguments and model road")
        else:
            ok(r == (True, "parked") and E[k]["park"]["cls"] == "budget"
               and not E[k]["park"].get("by_evidence") and E[k]["vendor_next"].startswith("parked for a person"),
               "a third cut parks for a person, with no evidence-unpark")

for limit, bound in (("step-unfinished", 0), ("step-attempts", 1), ("step-hard", 1)):
    E, k = claimed("s11-live-" + limit)
    def live_limit(key, row=limit, value=bound, read=q.queue_limit):
        return value if key == "wharf-runs/" + row else read(key)
    with patch.object(q, "queue_limit", side_effect=live_limit):
        r = settle(E, k, outcome="failed", cls="unfinished", code="cut", park={"reason": "old supervisor park"})
    ok(r == (True, "parked") and E[k]["park"]["cls"] == "budget", "a cut reads live " + limit)
E, k = claimed("s11-old-supervisor")
ok(settle(E, k, outcome="failed", cls="unfinished", code="cut", park={"reason": "old supervisor park"})
   == (True, "queued"), "an older supervisor's park cannot bypass the lifetime budget")

for recovery in ({"snapshot": {"ref": "refs/wip/cut", "sha": SHA, "pushed": False}},
                 {"snapshot_completion": {"consumed": False, "note": "retirement owed"}},
                 {"checkpoint_error": "snapshot not saved"}):
    E, k = claimed("s11-snapshot")
    op = q.vendor_end_op(k, E[k], dict(cut_rec, **recovery), str(REPO), "laptop", "fleet:" + k)
    apply(E, op)
    ok(E[k]["state"] == "waiting" and E[k]["lease_n"] == 1 and not E[k]["history"]
       and E[k].get("vendor_wait_n") == 1, "a cut waits for publication and retirement before ending its lease")

E, k = claimed("s11-supervisor")
store = SimpleNamespace(name="fleet", offline=False,
                        do=lambda ops, why: [apply(E, op)[1] for op in ops])
args = SimpleNamespace(session="sess-run", cls="unfinished", code="cap", park=True, outcome="failed",
                       job_id=E[k]["job_id"], lease_n=1)
with patch.object(q, "free_fields", return_value={}), patch.object(q, "park_card") as cards:
    said, handled = q._branch_word_ended(store, k, E[k], False, cut_rec, args, str(REPO), "laptop", "")
ok(handled and E[k]["state"] == "queued" and E[k]["history"][-1]["code"] == "vendor-lifetime-cap"
   and said.startswith("re-queued") and not cards.called,
   "ended --vendor-record retains a lifetime continuation over generic supervisor cap flags")

E, k = claimed("s11-finish-cut")
E[k]["kind"] = q.FINISH
with patch.object(q, "free_fields", return_value={}), patch.object(q, "now", return_value=500):
    op = q.vendor_end_op(k, E[k], dict(cut_rec, ended=500), str(REPO), "laptop", "fleet:" + k)
ok(op is not None and apply(E, op)[1] == "parked" and not E[k].get("continue"),
   "a finish's lifetime cut parks: a landing is no build to go on with")

print("  S11: a base conflict parks with its dry-merge wake")
E, k = claimed("s11-base")
r = settle(E, k, outcome="failed", cls="job", code="merge-conflict")
ok(r == (True, "parked") and E[k]["park"]["cls"] == "job" and E[k]["park"]["wake"] == "merge-conflict"
   and not E[k]["park"].get("by_evidence"), "a base conflict parks, its wake the dry merge, with no evidence-unpark")
ok(not q.sweep_waked({"park": E[k]["park"]}), "and it is carded at once, as any job park")
ok(apply(E, {"op": "unpark", "key": k, "wake": "ci", "at": 400})[0] is False and E[k]["state"] == "parked",
   "another wake never clears it")
E[k]["continue"] = True
for n in (1, 2):
    r = apply(E, {"op": "unpark", "key": k, "wake": "merge-conflict", "at": 400 + n, "why": "merges now"})
    ok(r == (True, "queued") and E[k]["woke_n"] == n and "vendor_wake" not in E[k] and E[k]["job_id"] == "job-s11-base",
       "wake %d queues the same job from its start, never as a build to resume" % n)
    apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 500 + n, "job": "base-job"})
    E[k].update(state="running", session="sess-run", started=510 + n)
    settle(E, k, outcome="failed", cls="job", code="merge-conflict")
ok(E[k]["state"] == "parked" and E[k]["park"]["wake"] is None,
   "a step woken twice that conflicts again waits for a person: the two merges disagree")
apply(E, {"op": "unpark", "key": k, "person": True, "at": 600})
ok(E[k]["state"] == "queued" and "woke_n" not in E[k], "a person's word clears it and the count")
E, k = claimed("s11-wip", wip_step=True)
settle(E, k, outcome="failed", cls="job", code="merge-conflict")
apply(E, {"op": "unpark", "key": k, "wake": "merge-conflict", "at": 400, "why": "merges now", "tips": "t m"})
ok(E[k]["state"] == "queued" and q.entry_wip_step(E[k]) and E[k]["base_woke"]["tips"] == "t m" and "woke" not in E[k],
   "a new design step this wake queues still meets wip-limit: no run of it started")
E, k = claimed("s11-went-on", wip_step=True)
settle(E, k, outcome="failed", cls="unfinished", code="cut")
apply(E, {"op": "claim", "key": k, "host": "laptop", "at": 400, "job": "base-job"})
settle(E, k, outcome="failed", cls="job", code="merge-conflict")
apply(E, {"op": "unpark", "key": k, "wake": "merge-conflict", "at": 500, "why": "merges now", "tips": "t m"})
ok(E[k]["state"] == "queued" and E[k].get("continue") is True and not q.entry_wip_step(E[k]),
   "a step cut once, then parked on the conflict, goes on from the wake: no new design step to wip-limit")
E, k = claimed("s11-other-job")
settle(E, k, outcome="failed", cls="job", code="no-brief")
ok(E[k]["park"]["wake"] is None, "no other job fault has the wake")

print("  S11: base wakes go oldest-asked first, timed by their own proofs")
bw_parks = {"p%d" % i: {"state": q.PARKED, "job_id": "job-bw-%d" % i, "park": {"wake": q.BASE_WAKE}} for i in range(4)}
bw_parks["other"] = {"state": q.PARKED, "job_id": "job-bw-other", "park": {"wake": "ci"}}
bw_clock, bw_asked = [0.0], []


def bw_ask(e, dead=None):
    bw_asked.append(e["job_id"])
    bw_clock[0] += 50   # each proof takes 50 s of the sweep's 120
    return ("clean", "a b") if e["job_id"] == "job-bw-3" else None


def bw_sweep(spent):
    del bw_asked[:]
    with patch.object(q, "base_wake", bw_ask), patch.object(q, "ledger", lambda e: True), \
            patch.object(q.time, "monotonic", lambda: bw_clock[0]):
        return q.base_wakes(bw_parks, set(), spent)


(q.qdir() / "base-wakes-asked.json").unlink(missing_ok=True)
got = bw_sweep([0.0])
ok(bw_asked == ["job-bw-0", "job-bw-1", "job-bw-2"] and got == {},
   "a sweep asks parks in name order until its proofs spend the budget, and only base-wake parks (%s)" % bw_asked)
got = bw_sweep([0.0])
ok(bw_asked[0] == "job-bw-3" and got == {"p3": ("clean", "a b")},
   "the park the budget left out goes first at the next sweep (%s)" % bw_asked)
bw_sweep([100.0])
ok(len(bw_asked) == 1, "the budget is the sweep's, across its stores: a store after 100 s asks one park (%s)" % bw_asked)
bw_sweep([120.0])
ok(bw_asked == [], "and a store after the whole budget asks none")
(q.qdir() / "base-wakes-asked.json").unlink(missing_ok=True)

print("  S11: the dry merge itself, on a real origin")
WG = dict(os.environ, GIT_AUTHOR_NAME="s", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="s",
          GIT_COMMITTER_EMAIL="t@t")
WO, WR = T / "wake-origin.git", Path(q.repo_word(T)) / "wake-repo"


def wg(*a, at=WR):
    return subprocess.run(["git", "-C", str(at), *a], check=True, capture_output=True, text=True, env=WG).stdout.strip()


def wcommit(branch, text, msg):
    wg("checkout", "-q", branch)
    (WR / "f").write_text(text)
    wg("add", "f"); wg("commit", "-q", "-m", msg); wg("push", "-q", "origin", branch)


subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(WO)], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", str(WR)], check=True)
wg("remote", "add", "origin", str(WO))
(WR / "f").write_text("base\n")
wg("add", "f"); wg("commit", "-q", "-m", "base"); wg("push", "-q", "origin", "main")
wg("branch", "topic")
wcommit("topic", "the branch's\n", "topic")
wcommit("main", "main's\n", "main moves")
we = {"job_id": "job-wake", "repo": str(WR), "branch": "topic"}
heads0, worked = (wg("rev-parse", "main"), wg("rev-parse", "topic")), []


def wake_now(rel=(2, 43), dead=None):
    q.landed_mod()._HEADS.clear()   # a sweep is a fresh process: origin is read again
    lm = q.landed_mod()
    with patch.object(q, "git_release", return_value=rel), \
            patch.object(lm, "_git", side_effect=lambda wt, *a, _g=lm._git, **kw: (worked.append(a[0]), _g(wt, *a, **kw))[1]):
        return q.base_wake(we, dead=dead)


def plumb(branch, parent, path, text):
    """BRANCH pushed as PARENT plus one file at PATH (bytes), by plumbing: a Mac's disk cannot hold a name not UTF-8."""
    env = dict(WG, GIT_INDEX_FILE=str(T / "plumb.index"))

    def g(*a, stdin=None):
        return subprocess.run(["git", "-C", str(WR), *a], check=True, capture_output=True, env=env, input=stdin).stdout.strip().decode()
    g("read-tree", parent)
    g("update-index", "--add", "--cacheinfo", b"100644," + g("hash-object", "-w", "--stdin", stdin=text).encode() + b"," + path)
    sha = g("commit-tree", g("write-tree"), "-p", parent, "-m", "plumb")
    g("push", "-q", "origin", "+%s:refs/heads/%s" % (sha, branch))


if q.git_release() < q.GIT_DRY_MERGE:
    print("  FAIL this suite needs git 2.38 or newer for `merge-tree --write-tree` (AGENTS.md's traps: a floor is said)")
    fails.append("git older than 2.38")
else:
    ok(wake_now((2, 37)) is None and "merge-tree" not in worked, "a git older than 2.38 is never asked")
    ok(wake_now() is None and worked.count("merge-tree") == 1, "two tips that conflict prove no wake")
    ok(wake_now() is None and worked.count("merge-tree") == 1, "and are not merged again until one of them moves")
    ok((wg("rev-parse", "main"), wg("rev-parse", "topic")) == heads0 and not wg("status", "--porcelain"),
       "a dry merge moves no branch and no worktree")
    wcommit("main", "base\n", "main takes it back")
    said = wake_now()
    ok(said and "merges into its branch" in said[0], "main taking its side back proves the wake (%s)" % (said,))
    we["base_woke"] = {"tips": said[1]}
    ok(wake_now() is None, "a pair that woke the step once, and conflicted at its start, is no proof again")
    del we["base_woke"]
    wcommit("main", "main's again\n", "main moves again")
    ok(wake_now() is None, "a main that conflicts again proves none")
    tip0 = wg("rev-parse", "topic")
    plumb("topic", tip0, b"caf\xe9.txt", b"the branch's\n")
    plumb("main", wg("rev-parse", "main"), b"caf\xe9.txt", b"main's\n")
    ok(wake_now() is None, "a conflicted path that is not UTF-8 proves none, and raises nothing into the sweep")
    # the drivers the start merges with: one TODO item both sides edited conflicts there, where git's own union is clean
    wg("checkout", "-q", "--orphan", "items")
    (WR / ".gitattributes").write_text("TODO.md merge=union\n")
    for side, text in (("items", "first"), ("topic-items", "the branch's"), ("items", "main's")):
        if side != wg("branch", "--show-current"):
            wg("checkout", "-q", *(("-b",) if side == "topic-items" else ()), side)
        (WR / "TODO.md").write_text("# TODO\n\n- [one] kept\n- [two] %s\n" % text)
        wg("add", "-A"); wg("commit", "-q", "-m", text)
    wg("push", "-q", "origin", "+items:main", "+topic-items:topic")
    for d in ("union", "keel"):
        subprocess.run(["git", "-C", str(WR), "config", "--remove-section", "merge.%s" % d], capture_output=True)
    plain = subprocess.run(["git", "-C", str(WR), "merge-tree", "--write-tree", "topic-items", "items"], capture_output=True)
    ok(plain.returncode == 0 and wake_now() is None and wg("config", "merge.union.driver"),
       "a TODO item both sides edited proves none on a clone that never had wharf's drivers (git alone: exit %d)" % plain.returncode)
    wg("checkout", "-q", "topic-items"); wcommit("topic-items", "the branch's\n", "clean")
    (WR / "TODO.md").write_text("# TODO\n\n- [one] kept\n- [two] main's\n")
    wg("add", "-A"); wg("commit", "-q", "-m", "the same words"); wg("push", "-q", "origin", "+topic-items:topic")
    (WR / ".gitattributes").write_text("")
    ok(wake_now() is None, "a checkout whose merge attributes are not the branch's proves none")
    (WR / ".gitattributes").write_text("TODO.md merge=union\n")
    ok(wake_now() is not None, "and with the same attributes the same two tips prove it")
    with patch.object(q.common, "tool", return_value=T / "no-such-list-merge"):
        wcommit("items", "x\n", "moves")
        wg("push", "-q", "origin", "+items:main")
        ok(wake_now() is None and worked[-1] != "merge-tree", "drivers that do not install prove none")
    wg("push", "-q", "origin", ":topic")
    ok(wake_now() is None, "a branch gone from origin proves none")
    wg("remote", "set-url", "origin", str(T / "no-such-origin"))
    ok(wake_now() is None, "an origin that does not answer proves none")
    dead = set()
    ok(wake_now(dead=dead) is None and dead == {str(q.repo_path(we["repo"]))},
       "and names its repo to the sweep (%s)" % (dead,))
    worked.clear()
    with patch.object(q.landed_mod(), "heads", side_effect=AssertionError("asked")):
        ok(wake_now(dead=dead) is None and not worked, "whose other parks ask nothing more of that origin this sweep")
    lmq, dead = q.landed_mod(), set()
    with patch.object(lmq, "heads", side_effect=lmq.Unknown("could not fetch topic from origin")):
        ok(wake_now(dead=dead) is None and dead == set(),
           "a branch whose own fetch fails proves none, and spares the repo's other parks nothing (%s)" % (dead,))
    with patch.object(lmq, "heads", side_effect=lmq.Unknown("could not fetch main from origin")):
        ok(wake_now(dead=dead) is None and dead == {str(q.repo_path(we["repo"]))}, "while main's failing fetch does")
    (q.qdir() / "base-wakes-asked.json").unlink(missing_ok=True)
    with patch.object(q, "base_wake", side_effect=AssertionError("asked")), patch.object(q, "ledger", lambda e: True):
        got = q.base_wakes({"w": dict(we, state=q.PARKED, park={"wake": q.BASE_WAKE})}, dead, [0.0])
    bw_f = q.qdir() / "base-wakes-asked.json"
    ok(got == {} and "job-wake" not in (json.loads(bw_f.read_text()) if bw_f.exists() else {}),
       "a park whose repo's origin is dead this sweep is neither asked nor stamped, and keeps its place")

E, k = claimed("s8-fallback", needs=["codex", "keep"], host="laptop", pin_kind="typed")
E[k]["host"] = "laptop"
loc = q.Local("s8-fallback")
loc.do([dict(op="put", key=k, entry=E[k])], "fallback fixture")
with patch.object(q, "split_qid", return_value=(loc, k)), patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "unreserve"), patch.object(q, "event"):
    q.cmd_fire(SimpleNamespace(verb="vendor-fallback", qid=loc.name + ":" + k, label="lab.s8-fallback", why="pre-flight"), {})
fallback = loc.entries()[k]
ok(fallback["state"] == "queued" and fallback["job_id"] == E[k]["job_id"] and fallback["lease_n"] == E[k]["lease_n"]
   and fallback["history"][-1]["cls"] == "wait" and not q.step_counted(fallback) and fallback["host"] == "laptop"
   and "codex" not in fallback["needs"], "the fallback handler settles the same job, preserves its pin and spends no budget")

# redesign-vendor-loop (2026-12-19): vendor-fallback --park-ask parks a claimed vendor job on the owner's ask
# (code ask, wake answer, cls person), turns it to Claude, spends no budget and cards the owner
E, k = claimed("s8-park-ask", needs=["codex", "keep"], args=["--harness", "codex"], env={})
E[k]["state"] = "claimed"
loc = q.Local("s8-park-ask")
loc.do([dict(op="put", key=k, entry=E[k])], "park-ask fixture")
ask_cards = []
with patch.object(q, "split_qid", return_value=(loc, k)), patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "unreserve"), patch.object(q, "event"), \
        patch.object(q, "card", side_effect=lambda *a, **kw: ask_cards.append(a)):
    rc = q.cmd_fire(SimpleNamespace(verb="vendor-fallback", qid=loc.name + ":" + k, label="lab.s8-park-ask",
                                    why="open for the owner: docs/plan.md D1", park_ask=True), {})
parked = loc.entries()[k]
ok(rc == 0 and parked["state"] == "parked" and parked["park"]["code"] == "ask"
   and parked["park"]["cls"] == "person" and parked["park"]["wake"] == "answer"
   and parked["park"]["why"] == "open for the owner: docs/plan.md D1"
   and parked["history"][-1]["cls"] == "wait" and parked["history"][-1]["code"] == "vendor-preflight"
   and parked["history"][-1]["code"] in q.ARM_NOT_RUN and not q.step_counted(parked)
   and "--harness" not in parked["args"] and "codex" not in parked["needs"] and q.bad_args(parked) is None
   and len(ask_cards) == 1 and "(ask): open for the owner: docs/plan.md D1" in ask_cards[0][3],
   "vendor-fallback --park-ask parks on the owner's ask with a card, turns to Claude and spends no budget")

# coin-drawn entry parked via --park-ask and resumed still permits redraw (attempt code stays in ARM_NOT_RUN)
E_coin, k_coin = claimed("s8-park-ask-coin", needs=["codex", "keep"], args=[], arm_need="codex",
                         env={"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"})
E_coin[k_coin]["state"] = "claimed"
op_coin = q.vendor_ask_park_op(k_coin, E_coin[k_coin], {}, "open for the owner: docs/plan.md D1")
ch_c, res_c = q.apply_op(E_coin, op_coin)
ch_r, res_r = q.apply_op(E_coin, dict(op="resume", key=k_coin, repo=str(REPO), branch=E_coin[k_coin]["branch"],
                                      copy_id="s8-coin-resumed", ceiling="default", at=q.now() + 20))
coin_env = E_coin[k_coin].get("env") or {}
ok(ch_c and res_c == q.PARKED and ch_r and res_r == "queued"
   and q.redraw_guard("fleet:" + k_coin, E_coin[k_coin], coin_env, str(coin_env.get("DISPATCH_ARM") or "")) is None,
   "a coin-drawn entry parked via --park-ask and resumed keeps redraw eligibility")

# non-ledger entry: vendor-fallback --park-ask takes the plain Claude fallback, queued with no card: it holds no park
# keel's answer wake reads, and a relayed one would wait for an ask relay this road records none of
nl_k = "shop--s8-park-ask-nonledger"
nl_e = dict(id="nl-1", state="claimed", claimed_by="laptop", running_on="laptop", claimed_at=10, job="lab.nl",
            repo="shop", branch="claude/laptop/2026-12-19-nl", topic="nl", priority="normal",
            needs=["codex"], args=["--harness", "codex"], env={})
nl_loc = q.Local("s8-park-ask-nl")
nl_loc.do([dict(op="put", key=nl_k, entry=nl_e)], "non-ledger park-ask fixture")
nl_cards = []
with patch.object(q, "split_qid", return_value=(nl_loc, nl_k)), patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "unreserve"), patch.object(q, "event"), \
        patch.object(q, "card", side_effect=lambda *a, **kw: nl_cards.append(a)):
    nl_rc = q.cmd_fire(SimpleNamespace(verb="vendor-fallback", qid=nl_loc.name + ":" + nl_k, label="lab.nl",
                                       why="open for the owner: docs/plan.md D1", park_ask=True), {})
nl_got = nl_loc.entries()[nl_k]
ok(nl_rc == 0 and nl_got["state"] == "queued" and "--harness" not in nl_got["args"] and "codex" not in nl_got["needs"]
   and not nl_cards,
   "vendor-fallback --park-ask on a non-ledger entry takes the plain Claude fallback, queued, no park and no card (%s)"
   % (nl_got.get("state"),))

# the landing's round 1 verifier: park words the scan redacts (a torn registry, a confidential name) name no item keel's
# answer wake reads, so --park-ask takes the plain Claude fallback, queued, never a park only a person could wake
E_rd, k_rd = claimed("s8-park-ask-redacted", needs=["codex", "keep"], args=["--harness", "codex"], env={})
E_rd[k_rd]["state"] = "claimed"
with patch.object(q.hold_mod(), "leaks", return_value="a scan that cannot judge"):
    op_rd = q.vendor_ask_park_op(k_rd, E_rd[k_rd], {}, "open for the owner: docs/plan.md D1")
ch_rd, res_rd = q.apply_op(E_rd, op_rd)
ok(ch_rd and E_rd[k_rd]["state"] == "queued" and not E_rd[k_rd].get("park") and "--harness" not in E_rd[k_rd]["args"],
   "--park-ask whose words the scan redacts takes the plain Claude fallback, queued, no park (%s)"
   % (E_rd[k_rd].get("state"),))

# disabled-arm-strikes (2026-12-14): a claimed entry whose drawn arm is dead at fire goes back with no arm (today's
# builder, as no coin runs for it), settled as a wait (no arm strike, no budget): its word and step
# off, every vendor need off it, typed ones too (a Claude host takes it), another typed need kept
DEAD = "neon-high:6:2000-01-01:0"
for tp, needs, args, arm_need, want_needs, want_args in (
        ("s8-redraw-arm", ["agy", "keep"], [], "agy", ["keep"], []),
        ("s8-redraw-typed", ["agy", "keep"], ["--needs", "agy"], None, ["keep"], []),
        ("s8-redraw-other", ["agy", "chrome", "keep"], ["--needs", "agy,chrome"], None, ["chrome", "keep"],
         ["--needs", "chrome"])):
    E, k = claimed(tp, needs=needs, args=args, arm_need=arm_need,
                   env={"DISPATCH_ARM": DEAD, "DISPATCH_ARM_STEP": "new", "DISPATCH_DEPTH": "0"})
    loc = q.Local(tp)
    loc.do([dict(op="put", key=k, entry=E[k])], "redraw fixture")
    with patch.object(q, "split_qid", return_value=(loc, k)), patch.object(q, "host_name", return_value="laptop"), \
            patch.object(q, "unreserve"), patch.object(q, "event"):
        rc = q.cmd_fire(SimpleNamespace(verb="vendor-fallback", qid=loc.name + ":" + k, label="lab." + tp,
                                        why="its arm is dead", arm_dead=DEAD), {})
    got = loc.entries()[k]
    last = got["history"][-1]
    ok(rc == 0 and got["state"] == "queued" and got["job_id"] == E[k]["job_id"]
       and (last["outcome"], last["cls"], last["code"]) == ("failed", "wait", "arm-redrawn") and not q.step_counted(got)
       and "DISPATCH_ARM" not in got["env"] and "DISPATCH_ARM_STEP" not in got["env"] and got["redrawn_from"] == DEAD
       and got["needs"] == want_needs and got["args"] == want_args and got.get("arm_need") is None
       and got["env"].get("DISPATCH_DEPTH") == "0",
       "%s: back with no arm, a wait that spends no budget, needs %s (got rc %s, %s %s %s %s)"
       % (tp, want_needs, rc, got["env"], got["needs"], got["args"], last))
ok("arm-redrawn" in q.ARM_NOT_RUN, "  the attempt reads as no arm run (cmd_redraw's one-arm-per-step guard)")
for tp, word in (("s8-redraw-bad", "not-a-word"), ("s8-redraw-other-word", "gpt-big:3:2000-01-01:0")):
    E, k = claimed(tp, env={"DISPATCH_ARM": DEAD})
    loc = q.Local(tp)
    loc.do([dict(op="put", key=k, entry=E[k])], "redraw fixture")
    with patch.object(q, "split_qid", return_value=(loc, k)), patch.object(q, "host_name", return_value="laptop"), \
            patch.object(q, "unreserve"), patch.object(q, "event"):
        try:
            rc = q.cmd_fire(SimpleNamespace(verb="vendor-fallback", qid=loc.name + ":" + k, label="lab." + tp, why="x",
                                            arm_dead=word), {})
        except q.Refused as x:
            rc = x.code
    ok(rc == 2 and loc.entries()[k]["state"] == "running" and loc.entries()[k]["env"]["DISPATCH_ARM"] == DEAD,
       "%s: a dead word that is not the entry's own arm (%s) is refused, the entry left as it was" % (tp, word))
# the owner's written 0 (`arm`'s exit 4): the word kept, marked owed, no claim takes it, the dispatch host's sweep
# judges it on the owner's own keys (never Claude by itself under draw-override `none`)
E, k = claimed("s8-redraw-owed", needs=["agy", "keep"], args=[], arm_need="agy",
               env={"DISPATCH_ARM": DEAD, "DISPATCH_ARM_STEP": "new", "DISPATCH_DEPTH": "0"})
loc = q.Local("s8-redraw-owed")
loc.do([dict(op="put", key=k, entry=E[k])], "redraw fixture")
with patch.object(q, "split_qid", return_value=(loc, k)), patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "unreserve"), patch.object(q, "event"):
    rc = q.cmd_fire(SimpleNamespace(verb="vendor-fallback", qid=loc.name + ":" + k, label="lab.s8-redraw-owed",
                                    why="weighs 0", arm_dead=DEAD, arm_road="owed", brief_class="gpt-big"), {})
got = loc.entries()[k]
last = got["history"][-1]
ok(rc == 0 and got["state"] == "queued" and (last["cls"], last["code"]) == ("wait", "arm-redrawn")
   and got["env"].get("DISPATCH_ARM") == DEAD and got["needs"] == ["agy", "keep"] and got.get("arm_need") == "agy"
   and got.get("redraw_owed") == DEAD and got.get("redraw_brief") == "gpt-big",
   "owed: the word and its need kept, marked for the sweep's re-draw, a wait (got rc %s, %s)" % (rc, got))
ok("re-draw is owed" in (q.claimable(got, "laptop") or ""), "  no claim takes an owed entry (%s)" % q.claimable(got, "laptop"))
ok(got.get("owed_rounds") == 1, "  the hand-back counted, owed_rounds 1 (got %s)" % got.get("owed_rounds"))
coin = q.coin_mod()
from contextlib import ExitStack
TICK = [q.now()]
def owed_op(e, *more, dh="", rows=None, odds=None, override=False, draw=None, tick=True, seat="owner"):
    """redraw_op on E as the dispatch host's sweep sees it: a fresh sweep's t each call (owed_redraw_op re-draws one
    owed entry a pass), no rotation window unless ROWS gives (end, why), the odds ODDS, the dispatch-host line DH. SEAT
    `stand-in`: laptop's sweep, buildbox the dispatch host, seated as the planted lane switch says."""
    TICK[0] += 1 if tick else 0
    with ExitStack() as st:
        st.enter_context(patch.object(q, "only_here", return_value=(None, None)))
        if seat == "stand-in":
            st.enter_context(patch.object(q, "host_name", return_value="laptop"))
        st.enter_context(patch.object(q, "dispatch_host_read", return_value=("buildbox" if seat == "stand-in" else dh, False)))
        st.enter_context(patch.object(coin, "rotation_window", return_value=rows or (None, "builder rotation off: no key")))
        st.enter_context(patch.object(coin, "_read_odds", return_value=(odds, None, "odds")))
        st.enter_context(patch.object(coin, "claude_override", return_value=override))
        if draw is not None:
            st.enter_context(patch.object(coin, "draw", **draw))
        for m in more:
            st.enter_context(m)
        return q.redraw_op("Q", k, e, TICK[0])
with patch.object(q, "only_here", return_value=({"agy"}, None)):
    ok(q.redraw_op("Q", k, got, q.now()) is None, "  a builder row's sweep never re-draws it (its odds are copies)")
seen = {}
def fake_draw(primary, needs=(), pin="", brief_class="", origin="", branch="", fresh=False):
    seen.update(needs=list(needs), brief=brief_class, fresh=fresh, primary=primary)
    return "gpt-big:3:2099-01-01:0", "new", "drawn"
op = owed_op(got, draw={"side_effect": fake_draw})
f = op["fields"] if op else {}
ok(op and op["op"] == "set" and f["env"].get("DISPATCH_ARM") == "gpt-big:3:2099-01-01:0"
   and f["env"].get("DISPATCH_ARM_STEP") == "new" and f["needs"] == ["keep", "codex"] and f["arm_need"] == "codex"
   and f["args"] == ["--needs", "codex"] and f["redraw_owed"] is None and f["redrawn_from"] == DEAD
   and op["cond"]["redraw_owed"] == DEAD and op["cond"]["redraw_owed_at"] == got["redraw_owed_at"] and not op.get("firm") and seen.pop("primary") == os.path.realpath(str(q.repo_path(got["repo"])))
   and seen == {"needs": [], "brief": "gpt-big", "fresh": True},
   "  off a builder row the sweep re-draws it on its sized brief, a --next its own coin (got %s, drew with %s)" % (op, seen))
retried = dict(got, vendor_retry_why="codex failed", vendor_retry_built=True)
op = owed_op(retried, draw={"side_effect": fake_draw})
ok(op and op["fields"].get("vendor_retry_why", "kept") is None and op["fields"].get("vendor_retry_built", "kept") is None,
   "  a re-draw to another arm carries no vendor retry of the old arm (got %s)" % (op and op["fields"]))
# one owed re-draw a sweep: a draw may wait on the hosts ref and the fresh-builder probe
first = owed_op(got, draw={"side_effect": fake_draw})
second = owed_op(got, draw={"side_effect": fake_draw}, tick=False)
ok(first and second is None, "  one owed re-draw a sweep pass, the next waits for the next pass (got %s, %s)" % (bool(first), second))
# on the dispatch host alone where that line is set: another non-builder host (a yard node) judges nothing
ok(owed_op(got, dh="some-other-host", draw={"side_effect": AssertionError("drawn off the dispatch host")}) is None,
   "  a host the dispatch-host line does not name never re-draws it")
# the owner's odds here still weigh the owed arm, the window on and no fence: the builder's copy was stale, so the same
# word goes back re-dated, never rolled away (an owner's forced pick kept)
end = __import__("datetime").date(2099, 1, 1)
forced = dict(got, redraw_owed="neon-high:6:2000-01-01:1", env=dict(got["env"], DISPATCH_ARM="neon-high:6:2000-01-01:1"))
w = [0] * len(coin.ARMS); w[6] = 1
op = owed_op(forced, patch.object(coin, "fence_verdict", return_value=(None, {}, False)), rows=(end, "on"), odds=w,
             draw={"side_effect": AssertionError("drawn though the owner's odds weigh it")})
ok(op and op["fields"]["env"].get("DISPATCH_ARM") == "neon-high:6:2099-01-01:1" and op["fields"]["redraw_owed"] is None
   and op["fields"]["needs"] == ["keep", "agy"] and op["fields"].get("vendor_retry_why", "untouched") == "untouched",
   "  the owner's odds still weigh it: the same word put back re-dated, forced kept (got %s)" % (op and op["fields"]))
# a principal-worker owed word is judged on the class key the fire judged it by (buildercoin's _arm_odds), never on
# builder-odds: base odds weighing neon-xhigh while the principal key weighs it 0 draw afresh on the principal class,
# never put the same word back to be owed again (the landing review)
pw = dict(got, redraw_brief="principal-worker", redraw_owed="neon-xhigh:10:2000-01-01:0",
          env=dict(got["env"], DISPATCH_ARM="neon-xhigh:10:2000-01-01:0"))
base = [0] * len(coin.ARMS); base[10] = 1
prin = [0] * len(coin.ARMS); prin[9] = 1
seen.clear()
op = owed_op(pw, patch.object(coin, "fence_verdict", return_value=(None, {}, False)),
             patch.object(coin, "size_odds", return_value=(tuple(prin), "principal key")), rows=(end, "on"), odds=base,
             draw={"side_effect": lambda *a, **k: (seen.update(brief=k.get("brief_class")), ("opus-xhigh:9:2099-01-01:0", None, "drawn"))[1]})
ok(op and op["fields"]["env"].get("DISPATCH_ARM") == "opus-xhigh:9:2099-01-01:0" and seen.get("brief") == "principal-worker",
   "  a principal owed word its own key weighs 0 is drawn afresh on that key, not put back on builder-odds (got %s, %s)"
   % (op and op["fields"], seen))
# the class the fire read becomes the entry's: the aged re-draw and the owner's redraw judge by brief_class (the fix round)
for put, fired in (("gpt-big", "principal-worker"), ("principal-worker", "gpt-big"), ("principal-worker", None)):
    op = owed_op(dict(pw, brief_class=put, redraw_brief=fired), draw={"return_value": ("neon-high:6:2099-01-01:0", None, "drawn")})
    ok(op and op["fields"].get("brief_class", "unset") == fired,
       "  put as %s and fired as %s: the re-drawn entry carries the fire's class (got %s)" % (put, fired, op and op["fields"]))
op = owed_op(got, draw={"return_value": (None, None, "builder rotation off: it ended")})
ok(op and "DISPATCH_ARM" not in op["fields"]["env"] and op["fields"]["needs"] == ["keep"] and op["fields"]["arm_need"] is None,
   "  a draw of nothing (the switch off since) leaves today's builder, no vendor need (got %s)" % (op and op["fields"]))
# a fence's words name a scope: never pushed to the fleet ref (settle_op's rule)
with patch.object(q.hold_mod(), "leaks", return_value=True):
    op = owed_op(got, draw={"return_value": (None, None, "builder rotation fenced: scope qz-sealed does not rotate "
                                                        "(rotation: false) \u2014 today\u0027s builder, no row")})
ok(op and "qz-sealed" not in op["fields"]["redraw_why"] and op["fields"]["redraw_why"] == "owed re-draw of neon-high",
   "  a why that leaks a scope's name rides as its arm alone (got %s)" % (op and op["fields"]["redraw_why"]))
# a could-not-tell draw (an unreadable key here, a torn registry, an absent switch off the dispatch host) is no owner's
# word: the mark stays; carded once it has waited OWED_STALE
for why in ("builder rotation off: no wharf-runs/builder-rotation", "builder rotation off: wharf-runs/builder-odds unreadable",
            "builder rotation fenced: the scope registry does not read \u2014 today\u0027s builder, no row"):
    with patch.object(q, "event") as ev, patch.object(q, "card") as cd:
        op = owed_op(got, draw={"return_value": (None, None, why)})
    ok(op is None and ev.call_args and ev.call_args[0][0] == "redraw-error" and not cd.called,
       "  a draw of nothing that is no firm verdict (%s) re-draws nothing, the mark kept (got %s)" % (why, op))
host = q.host_name()
op = owed_op(got, dh=host, draw={"return_value": (None, None, "builder rotation off: no wharf-runs/builder-rotation")})
ok(op and "DISPATCH_ARM" not in op["fields"]["env"],
   "  on the dispatch host an absent switch is the owner's off, as `arm` reads it off a builder row (got %s)" % op)
stale = dict(got, redraw_owed_at=q.now() - q.OWED_STALE - 60)
with patch.object(q, "event"), patch.object(q, "card") as cd, patch.object(q, "logbook_card") as lb, \
        patch.object(q, "cards_seen", return_value={}):
    op = owed_op(stale, draw={"return_value": (None, None, "builder rotation off: wharf-runs/builder-odds unreadable")})
ok(op is None and cd.call_args and cd.call_args[0][0] == q.OWED_CARD and lb.called,
   "  a mark no sweep settled in OWED_STALE: one card, the logbook told, the mark kept (got %s)" % (op,))
# a builder-source host with no `only` file is a builder row: it never re-draws
with patch.object(coin, "builder_row", return_value=True):
    ok(owed_op(got, draw={"side_effect": AssertionError("drawn on a builder row")}) is None,
       "  a builder-source host never re-draws it")
# owed OWED_ROUNDS times (a builder's copies and the owner's odds disagree for good): word and mark kept, one card,
# never Claude by itself; the owner's draw-override `claude` alone runs today's builder
spent = dict(got, owed_rounds=q.OWED_ROUNDS)
with patch.object(q, "card") as cd, patch.object(q, "logbook_card"), patch.object(q, "cards_seen", return_value={}):
    op = owed_op(spent, draw={"side_effect": AssertionError("drawn past the rounds")})
ok(op is None and cd.call_args and cd.call_args[0][0] == q.OWED_CARD and "owed %d times" % q.OWED_ROUNDS in cd.call_args[0][3],
   "  owed %d times: the word and mark kept, carded, no draw (got %s)" % (q.OWED_ROUNDS, op))
op = owed_op(spent, override=True, draw={"side_effect": AssertionError("drawn past the rounds")})
ok(op and "DISPATCH_ARM" not in op["fields"]["env"] and op["fields"]["needs"] == ["keep"],
   "  under the owner's draw-override `claude`: today's builder (got %s)" % (op and op["fields"]))
ok(op and "the owner's draw-override" in str(op["fields"].get("redraw_why")),
   "  and its why names the override (got %s)" % (op and op["fields"].get("redraw_why")))
# a principal-worker entry's own fallback drops it with no override, and its why says so (principal-draw's landing review)
op = owed_op(dict(spent, redraw_brief="principal-worker"), draw={"side_effect": AssertionError("drawn past the rounds")})
ok(op and "DISPATCH_ARM" not in op["fields"]["env"] and "principal-worker's own fallback" in str(op["fields"].get("redraw_why"))
   and "draw-override" not in str(op["fields"].get("redraw_why")),
   "  a principal-worker entry past the rounds: today's builder, its why names its own fallback (got %s)" % (op and op["fields"]))
# a role table that does not read, or lacks the opus-xhigh arm, is no fallback and never ends the sweep (the fix round)
gate = coin.role_gate()
for why in ("wharf-runs/models.json: not valid JSON", "vendor.build: no build arm opus-xhigh"):
    with patch.object(q, "card"), patch.object(q, "logbook_card"), patch.object(coin, "arm_of", side_effect=gate.GateError(why)):
        op = owed_op(dict(spent, redraw_brief="principal-worker"), draw={"side_effect": AssertionError("drawn past the rounds")})
        on = coin.fallback_allowed("principal-worker")
    ok(op is None and on is False, "  %s: the principal entry waits, no traceback (got %s, %s)" % (why, op, on))
# aged principal Neon entries behind one fresh but busy agy builder: a sweep pass asks builder_host once for each repo,
# need and other needs, never once an entry; every one waits, and the next pass asks again (principal-probe-cap)
q._HOST_PASS.clear()
aged = {"id": "p", "state": "queued", "repo": "repo", "needs": ["agy", "mac"], "args": ["--needs", "agy,mac"], "arm_need": "agy",
        "env": {"DISPATCH_ARM": "neon-xhigh:10:2099-01-01:0"}, "brief_class": "principal-worker", "put_at": 1000}
pile = [dict(aged, id="p%d" % i, branch="claude/laptop/2026-11-02-p%d" % i) for i in range(4)]
pile[1]["needs"] = ["mac", "agy"]   # the same needs in another order: the same ask
asked = []
def busy_host(primary, need, needs=(), **kw):
    asked.append((os.path.basename(primary), need, sorted(needs)))
    return ("buildbox", None, False) if need == "agy" else (None, "no fresh codex host", False)
def principal_pass(entries, host=busy_host):
    """The re-draws of ENTRIES in one new sweep pass (one t), builder_host answered by HOST."""
    TICK[0] += 1
    return [owed_op(x, patch.object(coin, "builder_host", side_effect=host), tick=False) for x in entries]
ops = principal_pass(pile)
ok(ops == [None] * 4 and asked == [("repo", "agy", ["mac"])],
   "aged principal Neon entries behind one busy agy builder: one probe a pass, all wait (got %s, %s)" % (asked, ops))
principal_pass(pile)
ok(len(asked) == 2, "  the next pass asks again, once (got %s)" % asked)
del asked[:]
codex = dict(aged, id="c", needs=["codex", "mac"], args=["--needs", "codex,mac"], arm_need="codex",
             env={"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"})
ops = principal_pass(pile + [dict(aged, id="r", repo="other"), dict(aged, id="n", needs=["agy"], args=["--needs", "agy"]), codex])
ok(asked == [("repo", "agy", ["mac"]), ("other", "agy", ["mac"]), ("repo", "agy", []), ("repo", "codex", ["mac"])]
   and ops[:6] == [None] * 6 and ops[6] and ops[6]["fields"]["needs"] == ["mac"],
   "  another repo, need set or vendor need is its own ask, no answer borrowed (got %s, %s)" % (asked, ops[6]))
del asked[:]
def dead_host(primary, need, needs=(), **kw):
    asked.append(need)
    raise OSError("the hosts ref did not answer")
ops = principal_pass(pile, dead_host)
ok(len(asked) == 1 and all(o and o["fields"]["env"]["DISPATCH_ARM"].startswith("opus-xhigh:") for o in ops),
   "  a probe that cannot answer is asked once too, each entry falling back to Opus xhigh (got %s, %s)" % (asked, ops))
# an arm_need that is no word (a list a malformed put wrote) is no need, never a crash of the sweep
ok(q.needs_without_vendor(dict(got, arm_need=["agy"]))[0] == ["keep"], "  an arm_need that is no word crashes nothing")
# owed-redraw-host-off S1: the seat. While the dispatch host's builds lane reads off on the hosts ref, another host that
# is no builder row stands in for the judges that ask sweep_seat; the two gates every other judge asks stay the owner's
def plant_switch(body, forget=True):
    """BODY as the hosts ref's lane switches, written past every verb; FORGET this process's own view of them."""
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    git = lambda *a, **kw: subprocess.run(QGIT + list(a), capture_output=True, check=True, **kw).stdout.decode().strip()  # noqa: E731
    blob = git("hash-object", "-w", "--stdin", input=raw)
    tree = git("mktree", input=("100644 blob %s\t%s\n" % (blob, q.SWITCH_FILE)).encode())
    git("update-ref", q.HOSTS_REF, git("commit-tree", tree, "-m", "plant switch"))
    if forget:
        q._SWITCH.clear()
def seat(host="laptop"):
    """sweep_seat on HOST in a pass of its own, and the two gates' answers, which read no switch."""
    TICK[0] += 1
    with patch.object(q, "host_name", return_value=host):
        got = q.sweep_seat(TICK[0], coin)
        with patch.object(q, "switch_view", side_effect=AssertionError("a gate read the switch")):
            return got, q.owner_sweep(coin), q.carry_judge_here()
def standing_in(e, tick=True, qid="Q"):
    """redraw_op on E as laptop's sweep, buildbox the dispatch host: (its op, the cards, the logbook's), a draw refused."""
    TICK[0] += 1 if tick else 0
    with patch.object(q, "host_name", return_value="laptop"), patch.object(q, "event") as ev, \
            patch.object(q, "logbook_card") as lb, patch.object(coin, "draw", side_effect=AssertionError("drawn on a stand-in")):
        op = q.redraw_op(qid, k, e, TICK[0])
    return op, [c.kwargs["why"] for c in ev.call_args_list if c.args[0] == "card"], lb.call_count
OFF, ON = {"buildbox": {"off": ["builds"], "at": 1}}, {"buildbox": {"off": [], "at": 1}}
keyf = q.common.CONFIG / "wharf-runs"
dh_was = (keyf / "dispatch-host").read_bytes() if (keyf / "dispatch-host").exists() else None
(keyf / "dispatch-host").write_text("buildbox\n")
for said, body, want in (("on", ON, None), ("off for finishes alone", {"buildbox": {"off": ["finishes"], "at": 1}}, None),
                         ("off for builds", OFF, "stand-in"), ("off on another host", {"laptop": OFF["buildbox"]}, None),
                         ("a torn file", b"{not json", None), ("a malformed entry", {"buildbox": {"off": "builds", "at": 1}}, None)):
    plant_switch(body)
    ok(seat() == (want, False, False), "the dispatch host's lane %s: another host's seat is %s, neither gate holds (got %s)" % (said, want, seat()))
    ok(seat("buildbox") == ("owner", True, True), "  and the dispatch host itself judges as the owner")
plant_switch(OFF)
for key in ("only", "builder-source"):
    for text in (b"agy\n", b"\xff\xfe\n", None):
        f = keyf / key
        f.symlink_to(T / "no-such-target") if text is None else f.write_bytes(text)
        try:
            got_seat, own_seat = seat(), seat("buildbox")
        finally:
            f.unlink()
        ok(got_seat == (None, False, False) and (own_seat[0] == "owner") is (text is None),
           "  a builder row (%s: %s) has no seat; a link that does not resolve costs the dispatch host none (got %s, %s)"
           % (key, text or "a dangling link", got_seat, own_seat))
offline = {"rows": OFF, "bad": set(), "unreadable": None, "offline": "timed out"}
with patch.object(q, "switch_view", return_value=offline):
    ok(seat()[0] is None, "  the home did not answer, a copy here that says off: no seat")
with patch.object(q, "home", return_value=str(T / "no-such-queue.git")):
    ok(seat() == (None, False, False) and seat("buildbox")[0] == "owner", "  a switch never fetched here: no seat, the dispatch host's as ever")
q._DOWN.clear(); q._SWITCH.clear()
dhf = keyf / "dispatch-host"
for said, write in (("bytes that are no text", lambda: dhf.write_bytes(b"\xff\xfe\n")), ("a dangling link", lambda: dhf.symlink_to(T / "no-such-target"))):
    dhf.unlink()
    write()
    ok(seat() == seat("buildbox") == (None, False, False), "  a dispatch-host line that does not read (%s): no host judges" % said)
dhf.unlink()
with patch.object(q, "switch_view", side_effect=AssertionError("read the switch")):
    ok(seat() == ("owner", True, True), "  no dispatch-host line: every host judges as the owner, no switch read (main's rule)")
dhf.write_text("buildbox\n")
# the seat's read is never the view the claim after the pass judges lanes by; one that stood before is left as it was
ok(seat()[0] == "stand-in" and "v" not in q._SWITCH, "  the seat leaves no switch view behind")
plant_switch(dict(OFF, laptop=OFF["buildbox"]), forget=False)
ok("switched off on laptop" in (q.switch_hold({}, "laptop") or ""), "  so a lane switched off since holds the claim after the pass")
stood = q._SWITCH.get("v")
ok(stood and seat()[0] == "stand-in" and q._SWITCH.get("v") is stood, "  and a view the process held before stays")
plant_switch(OFF)
# a pass with no seat because a read failed says so once; one whose lane is on, or that never asked, says nothing
def unseated(asks=2):
    """The sweep-seat-unread events of one pass in which ASKS owed builds asked for the seat on laptop."""
    TICK[0] += 1
    with patch.object(q, "host_name", return_value="laptop"), patch.object(q, "event") as ev:
        for _ in range(asks):
            q.sweep_seat(TICK[0], coin)
    return [c.kwargs["why"] for c in ev.call_args_list if c.args[0] == "sweep-seat-unread"]
for said, body, want in (("the lane on", ON, 0), ("the lane off", OFF, 0), ("a torn file", b"{not json", 1),
                         ("a malformed entry", {"buildbox": {"off": "builds", "at": 1}}, 1)):
    plant_switch(body)
    ok(len(unseated()) == want, "  %s: %d seat event a pass (got %s)" % (said, want, unseated()))
with patch.object(q, "switch_view", return_value={"rows": OFF, "bad": set(), "unreadable": None, "offline": "timed out"}):
    ok(len(unseated()) == 1, "  a home that did not answer: one seat event a pass")
with patch.object(q, "dispatch_host_read", return_value=("", True)):
    ok(len(unseated()) == 1, "  a dispatch-host line that does not read: one seat event a pass")
    with patch.object(q, "only_here", return_value=({"agy"}, None)):
        ok(not unseated(), "  the same on a builder row, which has no seat to lose: no event")
plant_switch(OFF)
# an owed build on a stand-in whose keys give no verdict (no window key here): no slot spent, one card per mark once OWED_STALE old
fresh_owed = dict(got, redraw_owed_at=TICK[0])
with patch.object(q, "switch_view", wraps=q.switch_view) as sv:
    two = [standing_in(fresh_owed), standing_in(dict(fresh_owed, id="another"), tick=False, qid="Q2")]
ok(two == [(None, [], 0)] * 2 and sv.call_count == 1 and not q._OWED_PASS.get(TICK[0]),
   "two owed builds in a stand-in's pass: neither drawn nor carded yet, one switch read, no slot spent (got %s, %d reads)" % (two, sv.call_count))
old_owed = dict(got, redraw_owed_at=TICK[0] - q.OWED_STALE - 60)
first, again = standing_in(old_owed, qid="Q3"), standing_in(old_owed, qid="Q3")
ok(first[0] is None and len(first[1]) == 1 and "builds lane is switched off" in first[1][0] and first[2] == 1 and again == (None, [], 0),
   "  past OWED_STALE: one card and one logbook word, once per mark (got %s, %s)" % (first, again))
newer = standing_in(dict(old_owed, redraw_owed_at=old_owed["redraw_owed_at"] + 1), qid="Q3")
ok(newer[2] == 1, "  a later mark of the same word is carded again (got %s)" % (newer,))
spent_at = [standing_in(dict(fresh_owed, owed_rounds=q.OWED_ROUNDS, redraw_brief=b), qid="Q4" + b) for b in ("", "principal-worker")]
ok(all(op is None and len(said) == 1 and "owed %d times" % q.OWED_ROUNDS in said[0] and n == 1 for op, said, n in spent_at),
   "  handed back OWED_ROUNDS times: carded at once, a fallback allowed or not (got %s)" % spent_at)
ok(all("lane is switched off" in x[1][0] for x in spent_at) and ["own next sweep runs today" in x[1][0] for x in spent_at] == [False, True],
   "  the card names the lane, and that host's own sweep where a fallback is allowed (got %s)" % [x[1] for x in spent_at])
with patch.object(coin, "fallback_allowed", return_value=True):   # this host's own draw-override is no word of the dispatch host's
    said = []
    for b, on in (("", True), ("principal-worker", True), ("principal-worker", False)):
        with patch.object(coin, "_principal_fallback_on", return_value=on):
            said += standing_in(dict(fresh_owed, owed_rounds=q.OWED_ROUNDS, redraw_brief=b), qid="Q6%s%d" % (b, on))[1]
ok(["where its draw-override says" in x for x in said] == [True, False, True], "  that sweep's today's builder is said to hang on its own draw-override, a principal build's apart while its own fallback is on (got %s)" % said)
# S2: the verdict table of docs/owed-redraw-host-off-2026-12-25.md, row by row, on this host's own keys; four readers of
# the builder inventory raise, since a stand-in asks no builder host
GPT_OWED, UNTIL = "gpt-big:3:2000-01-01:0", "2099-01-01"
def weigh(**arms):
    return tuple(arms.get(a[0].replace("-", "_"), 0) for a in coin.ARMS)
def owes(word=GPT_OWED, step="new", **kw):
    env = dict({k_: v for k_, v in got["env"].items() if not k_.startswith("DISPATCH_ARM")}, DISPATCH_ARM=word, **({"DISPATCH_ARM_STEP": step} if step else {}))
    need = coin.need_of(word)
    return dict(dict(got, env=env, needs=[need, "keep"], args=["--needs", need], arm_need=need, redraw_owed=word, redraw_brief=None,
                     redraw_owed_at=TICK[0], owed_rounds=1), **kw)
def settled(e, odds, *more, rows=(end, "on"), gate=(None, {}), ran=(None, None), refs=None, tick=True):
    """What laptop's sweep does with owed E by odds ODDS, window ROWS, fence GATE, step's arm RAN and hosts rows REFS:
    (word or None, step, op, why it gave none, cards). The word "" is today's builder, None no op at all."""
    boom, whys, cards = AssertionError("read the builder inventory"), [], []
    def heard(name, **kw):
        whys.append(kw.get("why")) if name == "redraw-error" else cards.append(kw["why"]) if name == "card" else None
    with ExitStack() as st:
        for obj, attr in ((coin, "builder_host"), (q, "builder_repo_hosts"), (q, "builder_verdicts"), (q, "berth_candidates")):
            st.enter_context(patch.object(obj, attr, side_effect=boom))
        for obj, attr, back in ((q, "vendor_no_row_op", None), (coin, "rotation_gate", gate), (coin, "vendor_wall", None),
                                (coin, "step_arm", ran), (q, "hosts_rows_cached", refs or {}), (q, "cards_seen", {}), (q, "logbook_card", None)):
            st.enter_context(patch.object(obj, attr, return_value=back))
        st.enter_context(patch.object(q, "event", side_effect=heard))
        op = owed_op(e, *more, rows=rows, odds=odds, tick=tick, seat="stand-in")
    env = op["fields"]["env"] if op else {}
    return (env.get("DISPATCH_ARM", "") if op else None), env.get("DISPATCH_ARM_STEP"), op, " ".join(map(str, whys)), cards
OPUS, ENDED, FENCED = weigh(opus_high=1), (None, "builder rotation off: it ended 2020-01-01"), "its scope does not rotate (rotation: false)"
NOWHERE, PIN = "qz-tide is in no scope", {"host": "boxc-codex"}
first_owed = owes()
word, step, op, _, _ = settled(first_owed, OPUS)
after = dict(first_owed, **op["fields"]) if op else {}
ok(op and word == "opus-high:0:%s:0" % UNTIL and step == "new" and after["needs"] == ["keep"] and "--needs" not in after["args"]
   and op["firm"] is True and "host" in op["cond"] and op["cond"]["redraw_owed_at"] == first_owed["redraw_owed_at"] and "stand-in" in after["redraw_why"],
   "S2: the vendors weigh 0 on a stand-in: a Claude word, firm, the mark's time in its cond (got %s)" % op)
ok(op and q.bad_args({f: v for f, v in after.items() if v is not None}) is None and "is owed" not in (q.claimable(after, "laptop") or ""),
   "  in a shape a claim takes")
for said, args, kw, want in (
        ("row 1: pinned to a builder row, the window ended", (owes(**PIN), OPUS), {"rows": ENDED}, None),
        ("row 2: the window ended", (owes(), OPUS), {"rows": ENDED}, ""),
        ("row 2: the window ended, the odds unset", (owes(), coin.ODDS_DEFAULT), {"rows": ENDED}, ""),
        ("row 2: the window ended, the repo in no scope", (owes(), OPUS), {"rows": ENDED, "gate": (NOWHERE, {})}, ""),
        ("row 3: no window key", (owes(), OPUS), {"rows": (None, "builder rotation off: no %s" % coin.ROTATION_KEY)}, None),
        ("row 3: a malformed window key", (owes(), OPUS), {"rows": (None, "builder rotation off: it says 'x', not `until YYYY-MM-DD`")}, None),
        ("row 4: rotation: false", (owes(), OPUS), {"gate": (FENCED, {})}, ""),
        ("row 4: rotation: false, the odds unset", (owes(), coin.ODDS_DEFAULT), {"gate": (FENCED, {})}, ""),
        ("row 5: the registry unread", (owes(), OPUS), {"gate": ("the scope registry does not read", {})}, None),
        ("row 5: the repo in no scope", (owes(), OPUS), {"gate": (NOWHERE, {})}, None),
        ("row 5: no scope, the odds unset", (owes(), coin.ODDS_DEFAULT), {"gate": (NOWHERE, {})}, None),
        ("row 6: builder-odds unset", (owes(), coin.ODDS_DEFAULT), {}, None),
        ("row 7: the owed arm still weighed", (owes(), weigh(opus_high=1, gpt_big=1)), {}, "gpt-big:3:%s:0" % UNTIL),
        ("row 10: odds of 0 on every arm", (owes(), weigh()), {}, ""),
        ("row 11: odds that do not read", (owes(), None), {}, None)):
    word, step, op, why, cards = settled(*args, **kw)
    ok(word == want and not cards and (op is None) == bool(why),
       "  %s: %s (got %r, %s)" % (said, {None: "no verdict", "": "today's builder"}.get(want, "the same word, re-dated"), word, why))
word, *_, why, _ = settled(owes(), OPUS, patch.object(coin, "fix_unread", return_value="the fix's odds do not read"))
ok(word is None and "fix's odds" in why, "  row 6: a fix's own odds that could not be told: no verdict (got %r, %s)" % (word, why))
word, *_, why, _ = settled(owes(), weigh(gpt_mid=1), patch.object(coin, "vendor_wall", return_value=coin.GUARDED))
ok(word == "", "  row 10: a guarded repo whose odds weigh vendors alone: today's builder (got %r, %s)" % (word, why))
shut = [patch.object(coin, "build_weights", side_effect=lambda ws: tuple(w_ if a[3] == "claude" else 0 for a, w_ in zip(coin.ARMS, ws)))]
word, *_, why, _ = settled(owes(), weigh(gpt_mid=1), *shut)
ok(word == "", "  row 10: every weighed provider switched off: today's builder (got %r, %s)" % (word, why))
word, *_, why, _ = settled(owes(), OPUS, patch.object(coin, "draw", return_value=(None, None, "builder rotation fenced: %s \u2014 today's builder, no row" % NOWHERE)))
ok(word is None and "qz-" in why, "  a draw that meets no scope is never firm (got %r, %s)" % (word, why))
long_owed = owes(redraw_owed_at=TICK[0] - q.OWED_STALE - 60)
for fence in (NOWHERE, "scope qz-tide's rotation is 'no', not true or false"):
    *_, why, cards = settled(long_owed, OPUS, gate=(fence, {}))
    ok(fence in why and len(cards) == 1 and "no firm word on this repo" in cards[0] and "qz-" not in cards[0],
       "  a fence that is no firm word is said whole in this host's log, never on the card (got %s, %s)" % (why, cards))
# each brief and branch by its own key: a principal's stands with builder-odds unset, a size's narrows it, a fix's replaces it;
# written odds that equal the default are the owner's word
def keyed(e, base, own, key, *more):
    """settled() with KEY reading OWN and builder-odds BASE."""
    odds = patch.object(coin, "_read_odds", side_effect=lambda key_=coin.ODDS_KEY, default=None: (own if key_ == key else base, "odds", "odds"))
    word, step, *_ = settled(e, base, odds, *more)
    return word and word.split(":")[0], step
for said, got_word, want in (
        ("a principal build, builder-odds unset", keyed(owes(DEAD, redraw_brief="principal-worker"), coin.ODDS_DEFAULT, weigh(opus_xhigh=1), coin.SIZE_KEYS["principal-worker"]), "opus-xhigh"),
        ("a principal build whose arm builder-odds alone weigh", keyed(owes("neon-xhigh:10:2000-01-01:0", redraw_brief="principal-worker"), weigh(neon_xhigh=1), weigh(opus_xhigh=1), coin.SIZE_KEYS["principal-worker"]), "opus-xhigh"),
        ("a sized brief", keyed(owes(redraw_brief="gpt-mid"), weigh(opus_high=1000, sonnet_high=1), weigh(sonnet_high=1), coin.SIZE_KEYS["gpt-mid"]), "sonnet-high"),
        ("a bug fix, its own odds set", keyed(owes(branch="claude/laptop/2026-12-22-bl-bug-7-tide"), OPUS, weigh(gpt_mid=1), None,
                                              patch.object(coin, "fix_weights", side_effect=lambda b: (weigh(gpt_mid=1), "fix", "fix") if "-bl-bug-" in b else None)), "gpt-mid"),
        ("odds written as the default is", keyed(owes(), tuple(list(coin.ODDS_DEFAULT)), None, None), "gpt-big")):
    ok(got_word == (want, "new"), "  %s: %s, its step kept new (got %s)" % (said, want, got_word))
# row 8 and the step's word (row 9): a step's started arm is kept to; a re-drawn or a new step has none to look up
ran = {"word": DEAD, "session": "s1", "host": "boxa", "ts": "x", "fallback": False}
for said, step0, got_ran, want in (("the step started on another arm", None, (ran, None), (None, None)),
                                   ("the step's rows do not read", None, (None, "no answer"), (None, None)),
                                   ("the step ran on the owed arm", None, (dict(ran, word=GPT_OWED), None), ("opus-high", "redrawn:odds0")),
                                   ("itself a re-draw, its newest start another's", "redrawn:odds0", (ran, None), ("opus-high", "redrawn:odds0")),
                                   ("a kept step with no started row", "kept:abc123", (None, None), ("opus-high", None))):
    word, step, _, why, _ = settled(owes(step=step0), OPUS, ran=got_ran)
    ok((word and word.split(":")[0], step) == want, "  %s: %s (got %r, %r, %s)" % (said, want, word, step, why))
# a started row this host cannot read is no word that none started: an arm a newer host has, or a row with no session
STEP_ARM, at_step = coin.step_arm, dict(ran, branch=got["branch"], arm="opus-high", coin=0, until=UNTIL)
for said, row, want in (("an arm this host does not know", {"arm": "moon-high", "coin": 17}, None), ("no session", {"session": None}, None),
                        ("one that never started", {"arm": "moon-high", "coin": 17, "never_started": True}, "opus-high")):
    word, step, _, why, _ = settled(owes(step=None), OPUS, patch.object(coin, "step_arm", STEP_ARM), patch.object(coin, "same_repo", return_value=True),
                                    patch.object(coin, "local_rows", return_value=[]), patch.object(coin, "fleet_rows", return_value=([dict(at_step, **row)], None)))
    ok((word and word.split(":")[0]) == want and (want or "started row does not read" in why), "  the step's newest row, %s: %s (got %r, %s)" % (said, want, word, why))
with patch.object(coin, "judged_odds", return_value=(weigh(), "odds")):
    cached = patch.object(coin, "step_arm", side_effect=lambda *a, **kw: (None, None) if kw.get("cached") is True else (None, "fetched"))
    ok(settled(owes(step=None), OPUS, cached)[0], "  the step's rows are read from the last fetch, no network")
# a vendor whose builders' own rows all refuse the repo is not drawn, nor given its own word back
def agy_row(claims):
    return {"boxa-agy": dict({"host": "boxa-agy", "features": ["agy"]}, **({} if claims is None else {"claims": claims, "claims_pinned": []}))}
one, beside = weigh(neon_high=1), weigh(neon_high=1000, sonnet_high=1)
with patch.object(q, "_cached_retired_hosts", return_value=set()), patch.object(q.common, "read_registry", return_value=({}, None)):
    for said, e, odds, claims, want in (
            ("its one weighed vendor refuses the repo", owes(), one, ["other"], None),
            ("the same, the owed arm that vendor's own", owes(DEAD), one, ["other"], None),
            ("a Claude arm weighed beside it", owes(), beside, ["other"], "sonnet-high"),
            ("the same, the owed arm that vendor's own", owes(DEAD), beside, ["other"], "sonnet-high"),
            ("a row that takes the repo", owes(), one, ["tide"], "neon-high"),
            ("a row that cannot tell", owes(), one, None, "neon-high")):
        word, _, _, why, cards = settled(dict(e, repo="tide", redraw_owed_at=TICK[0] - q.OWED_STALE - 60), odds, refs=agy_row(claims))
        ok((word and word.split(":")[0]) == want and len(cards) == (want is None) and all("own rows refuse this repo" in c for c in cards), "  %s: %s (got %r, %s, %s)" % (said, want, word, why, cards))
    # a plain-named vendor host takes the builds pinned to it (claims_pinned): the pin is asked with the repo
    refs = dict(agy_row(["other"]), custombox={"host": "custombox", "features": ["agy"], "claims": [], "claims_pinned": ["tide"]})
    for said, odds in (("alone", one), ("beside a Claude arm", beside)):
        for host, want in (("custombox", "neon-high"), ("", "sonnet-high" if odds is beside else None)):
            word, *_, why, _ = settled(dict(owes(DEAD), repo="tide", host=host), odds, refs=refs)
            ok((word and word.split(":")[0]) == want, "  its vendor weighed %s, pinned to %s: %s (got %r, %s)" % (said, host or "none", want, word, why))
    refs["boxc-codex"] = {"host": "boxc-codex", "features": ["codex"], "claims": ["other"], "claims_pinned": []}
    for said, odds, want in (("alone", weigh(gpt_big=1), None), ("beside a Claude arm", weigh(gpt_big=1000, opus_high=1), "opus-high")):
        word, *_, why, _ = settled(dict(owes(DEAD), repo="tide", host="custombox"), odds, refs=refs)
        ok((word and word.split(":")[0]) == want, "  pinned to custombox, another vendor whose rows refuse the repo weighed %s: %s (got %r, %s)" % (said, want, word, why))
    refs["custombox"]["features"] = ["codex", "agy"]
    for said, odds in (("alone", one), ("beside a Claude arm", beside)):
        word, *_, why, _ = settled(dict(owes(), repo="tide", host="custombox"), odds, refs=refs)
        ok((word and word.split(":")[0]) == "neon-high", "  pinned to a custombox that runs both, its other vendor weighed %s: neon-high (got %r, %s)" % (said, word, why))
# no fallback word: a principal build whose builder this host's registry leaves out keeps the vendor's word, never Opus
word, _, op, why, _ = settled(owes(DEAD, redraw_brief="principal-worker"), weigh(neon_xhigh=1))
ok(word == "neon-xhigh:10:%s:0" % UNTIL and op["fields"]["needs"] == ["keep", "agy"], "  a principal build: the vendor's word, never Opus (got %r, %s)" % (word, why))
# a build with no verdict, or whose reads raise, never costs the next one its turn; the card says no more than the raise's kind
aged_owed = dict(owes(), redraw_owed_at=TICK[0] - q.OWED_STALE - 60)
for said, how in (("no verdict", {"rows": (None, "builder rotation off: no key")}), ("a raise", {})):
    more = [patch.object(coin, "rotation_window", side_effect=coin.role_gate().GateOff("qz-off"))] if not how else []
    first = settled(aged_owed, OPUS, *more, **how)
    second, third = settled(owes(), OPUS, tick=False), settled(owes(), OPUS, tick=False)
    ok(first[0] is None and len(first[4]) == 1 and "qz-off" not in first[4][0] and ("disabled build providers" in first[4][0]) is (not how) and second[0] and third[0] is None and not third[3],
       "  %s first: carded, and the next owed build settled in the same pass, one a pass (got %s, %r, %r)" % (said, first[3:], second[0], third[0]))
word, _, op, why, _ = settled(owes(), OPUS, patch.object(q, "bad_args", return_value="no shape"))
ok(op is None and "no shape" in why and not q._OWED_PASS.get(TICK[0]), "  a shape no claim takes is no verdict (got %s)" % why)
# R14: the settle with the lane on, an unreadable switch and on a builder row
for said, body, more in (("the lane on", ON, []), ("a torn switch file", b"{not json", []),
                         ("a builder row", OFF, [patch.object(q, "only_here", return_value=({"agy"}, None))])):
    plant_switch(body)
    ok(settled(owes(), OPUS, *more)[2] is None, "  %s: nothing settled" % said)
plant_switch(OFF)
# two hosts read one owed build before either writes: the first write lands, the second gets `moved`
ref_was = subprocess.run(QGIT + ["rev-parse", "-q", "--verify", q.REF], capture_output=True, text=True).stdout.strip()
q._FRESH.clear(); q._DOWN.clear()
two = q.Fleet(URL)
two.do([dict(op="put", key="owed-two", entry=dict(owes(), key="owed-two", id="owed-two"))], "seed", defer=False)
cur = two.entries()["owed-two"]
ops = [dict(settled(cur, odds)[2], key="owed-two") for odds in (OPUS, weigh(sonnet_high=1))]
res = [q.Fleet(URL).do([o], "sweep", defer=False) for o in ops]
q._FRESH.clear()
now_owed = q.Fleet(URL).entries()["owed-two"]
ok(res == [["set"], ["moved"]] and now_owed["env"]["DISPATCH_ARM"].startswith("opus-high:") and not now_owed.get("redraw_owed"),
   "  two hosts settle one owed build once (got %s)" % res)
# laptop's own sweep, by this host's keys as written: a write the home refuses is dropped under its own word, never outboxed
subprocess.run(QGIT + ["update-ref", "-d", q.REF], check=True)
q._FRESH.clear()
q.Fleet(URL).do([dict(op="put", key="owed-two", entry=dict(owes(), key="owed-two", id="owed-swept", redraw_owed_at=now))], "seed", defer=False)
subprocess.run(["git", "-C", str(REPO), "branch", "-f", got["branch"]], check=True)   # one that is gone would park it
rotation, refuse = keyf / "builder-rotation", own(T / "queue.git/hooks/pre-receive")
rotation_was = rotation.read_bytes() if rotation.exists() else None
rotation.write_text("until 2020-01-01\n")
def unplant():   # on any exit: test_queue.sh runs more suites on this home and config
    refuse.unlink() if refuse.exists() else None
    rotation.write_bytes(rotation_was) if rotation_was is not None else rotation.unlink() if rotation.exists() else None
atexit.register(unplant)
refuse.parent.mkdir(exist_ok=True)
refuse.write_text("#!/bin/sh\nexit 1\n"); refuse.chmod(0o755)
swept = [cli("sweep", *CTX, "--cap", "0")]
refuse.unlink()
held = json.loads(subprocess.run(QGIT + ["show", q.REF + ":queue/owed-two.json"], capture_output=True, check=True).stdout)
swept.append(cli("sweep", *CTX, "--cap", "0"))
done = json.loads(subprocess.run(QGIT + ["show", q.REF + ":queue/owed-two.json"], capture_output=True, check=True).stdout)
logged = [json.loads(x)["event"] for x in (q.logdir() / "queue.jsonl").read_text().splitlines()]
ok(held.get("redraw_owed") == GPT_OWED and "owed-redraw-dropped" in logged, "  a settle the home refused is dropped and said, the mark kept (got %s)" % (swept[0],))
ok(not done.get("redraw_owed") and "DISPATCH_ARM" not in done["env"] and done["needs"] == ["keep"] and "vendor-redraw" in logged,
   "  the next sweep of a stand-in whose window ended writes today's builder (got %s, %s)" % (swept[1], done.get("redraw_why")))
# an op of the pass already rewrites the build (its inherited login goes): the settle waits a pass, its slot the next build's
login = ["--account", "acct-b", "--account-why", sorted(q.INHERITED_ACCOUNT_WHYS)[0]]
seed = [dict(owes(), key=k_, id=k_, redraw_owed_at=now) for k_ in ("owed-aa", "owed-bb")]
seed[0] = dict(seed[0], args=seed[0]["args"] + login)
q._FRESH.clear()
q.Fleet(URL).do([dict(op="put", key=e_["key"], entry=e_) for e_ in seed], "seed", defer=False)
marks = []
for _ in range(2):
    cli("sweep", *CTX, "--cap", "0")
    marks.append([json.loads(subprocess.run(QGIT + ["show", "%s:queue/%s.json" % (q.REF, k_)], capture_output=True, check=True).stdout) for k_ in ("owed-aa", "owed-bb")])
ok("--account" not in marks[0][0]["args"] and [bool(x.get("redraw_owed")) for m in marks for x in m] == [True, False, False, False],
   "  a build whose login this pass strips is settled the next pass, another in this one (got %s)" % [[x.get("redraw_owed") for x in m] for m in marks])
unplant()
atexit.unregister(unplant)
subprocess.run(["git", "-C", str(REPO), "branch", "-q", "-D", got["branch"]], check=True)
subprocess.run(QGIT + (["update-ref", q.REF, ref_was] if ref_was else ["update-ref", "-d", q.REF]), check=True)
q._FRESH.clear()
plant_switch(ON)
ok(standing_in(old_owed, qid="Q5") == (None, [], 0), "  with the lane on the mark is the dispatch host's: no card from here")
plant_switch(OFF)
# the four judges that are no stand-in's: each answers on the dispatch host and gives None here, that host's lane off
PRIN = dict(aged, repo=got["repo"], branch="b")
FREE = dict(id="f", state="queued", repo=got["repo"], branch="b", needs=["agy"], args=["--needs", "agy"], arm_need="agy", env={"DISPATCH_ARM": DEAD})
store, blank = q.Fleet(URL), {}
view = ({}, set(), {"rows": {}, "bad": set(), "unreadable": None, "offline": None}, {})
JUDGES = {"redraw_op's principal turn": lambda: q.redraw_op("Q", "k", PRIN, TICK[0]),
          "vendor_stranded": lambda: q.vendor_stranded(FREE),
          "arm_stamp_op": lambda: q.arm_stamp_op(store, "Q", "k", FREE, TICK[0], blank),
          "no_room_redraw_op": lambda: q.no_room_redraw_op(store, {"k": FREE}, [], TICK[0], blank)}
for name, judge in JUDGES.items():
    said = {}
    for host in ("buildbox", "laptop"):
        TICK[0] += 1
        with ExitStack() as st:
            for obj, attr, back in ((q, "host_name", host), (q, "claim_view", view), (q, "no_room_guard", "agy"), (q, "arm_shut", False),
                                    (q, "open_fleet", True), (q, "redraw_due", ("busy", 1)), (q, "no_room_draw", {"op": "set"}),
                                    (q, "builder_verdicts", {"stranded": True, "why": ""}), (coin, "claude_override", False),
                                    (q, "builder_repo_hosts", ["boxa"] if name.startswith("redraw_op") else []),
                                    (coin, "builder_host", (None, "no host fresh", False))):
                st.enter_context(patch.object(obj, attr, return_value=back))
            said[host] = judge()
    ok(said["buildbox"] and said["laptop"] is None, "  %s: the dispatch host's alone, never a stand-in's (got %s)" % (name, said))
# S3: vendor_no_row_op runs on a stand-in too, firm, where every unretired builder row of that vendor refuses the repo
said = {}
for host in ("buildbox", "laptop"):
    TICK[0] += 1
    with patch.object(q, "host_name", return_value=host), patch.object(q, "builder_repo_hosts", return_value=[]), \
            patch.object(q, "row_claims_vendor", return_value=False):
        said[host] = q.vendor_no_row_op("k", FREE, TICK[0])
ok(said["buildbox"] and not said["buildbox"].get("firm") and said["laptop"] and said["laptop"].get("firm") is True
   and said["laptop"]["fields"]["needs"] == [] and "DISPATCH_ARM" not in said["laptop"]["fields"]["env"],
   "  vendor_no_row_op: turns on both seats, firm on the stand-in (got %s)" % (said,))
# a judge new to the seat names itself here, where a reviewer reads which guards it has against an older copy of the keys
SEAT_JUDGES = {"owed_redraw_op", "vendor_no_row_op"}
tree = ast.parse(Path(QB).read_text())
asks = {getattr(f, "name", "module level") for f in tree.body for n in ast.walk(f) if isinstance(n, ast.Name) and n.id == "sweep_seat"}
ok(asks == SEAT_JUDGES, "sweep_seat is asked by its listed judges alone (got %s)" % sorted(asks))
dhf.unlink() if dh_was is None else dhf.write_bytes(dh_was)
subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], check=True)
q._SWITCH.clear(); q._SEAT.clear()
# an entry off the ledger: one plain set of the same fields under the caller's cond
plain = {"env": {"DISPATCH_ARM": DEAD}, "needs": ["agy"], "args": ["--needs", "agy"], "arm_need": "agy"}
with patch.object(q, "ledger", return_value=False):
    op = q.arm_redraw_op("kx", plain, {"id": "x"}, "dead")
ok(op["op"] == "set" and op["cond"] == {"id": "x"} and op["fields"]["needs"] == [] and op["fields"]["args"] == []
   and "DISPATCH_ARM" not in op["fields"]["env"] and op["fields"]["redrawn_from"] == DEAD,
   "off the ledger: a plain set, no arm, no vendor need (got %s)" % op)

E, k = claimed("s8-death", kind="finish", tip=SHA)
finished(E, k, outcome="died")
qh = importlib.machinery.SourceFileLoader("qh_s8", str(B / "queue_holds.py")).load_module()
holds = qh.Holds("/nonexistent")
holds._got = ([E[k]], [], None)
ok(holds.why(str(REPO), E[k]["branch"], finish_holds=True) is None
   and holds.ended(str(REPO), E[k]["branch"])["died_n"] == 1,
   "the first death park reaches autofinish's tombstone retry logic")
ok(not qh.retryable_finish_death(dict(E[k], job_id=None))
   and not qh.retryable_finish_death(dict(E[k], park={"code": "died", "cls": "budget"})),
   "the death exception clears neither legacy parks nor budget parks")
r = apply(E, dict(op="put", key=k, entry=job("s8-death", id="retry-death", kind="finish", tip=SHA, finish={"by": "sweep"})))
ok(r[0] and E[k].get("died_n") == 1, "a same-tip death retry carries its count across the parked put")
E[k].update(state="running", running_on="laptop", session="retry-run", lease_n=2)
finished(E, k, outcome="died", session="retry-run")
holds._got = ([E[k]], [], None)
ok(holds.why(str(REPO), E[k]["branch"], finish_holds=True) and E[k]["died_n"] == 2,
   "the second death remains held at the same-tip cap")
old = copy.deepcopy(E)
r = apply(E, dict(op="put", key=k, entry=job("s8-death", id="third-death", kind="finish", tip=SHA, finish={"by": "sweep"})))
ok(not r[0] and E == old, "a third automatic same-tip death put is refused")

print("  S8 review: supervisor-only and retirement death parks retain the retry and its same-tip cap")
for retired in (False, True):
    topic = "s8-convert-" + str(retired)
    E, k = claimed(topic, kind="finish", tip=SHA, gate="old-gate")
    for count in (1, 2):
        sid = E[k]["session"]
        if retired:
            ops, freed = q.retirement_ops(E, "laptop", {"why": "gone", "at": 300 + count})
            ok(len(ops) == len(freed) == 1, "retirement emits the running finish's end")
            op = ops[0]
        else:
            op = q.end_op(k, E[k], {"session": sid}, outcome="died", at=300 + count)
        ok(apply(E, op)[0] and E[k]["state"] == "ended", "death %d leaves a tombstone, retired=%s" % (count, retired))
        op = q.legacy_finish_op(k, E[k], 400 + count, "buildbox")
        ok(apply(E, op)[0] and E[k]["park"]["code"] == "died" and E[k]["park"]["cls"] == "unfinished"
           and E[k]["died_n"] == count and len(E[k]["history"]) == count
           and E[k]["history"][-1]["code"] == "died" and E[k]["history"][-1]["cls"] == "host",
           "conversion preserves the death park/count and its one attempt, retired=%s" % retired)
        holds._got = ([E[k]], [], None)
        ok(bool(holds.why(str(REPO), E[k]["branch"], finish_holds=True)) == (count == 2)
           and bool(holds.ended(str(REPO), E[k]["branch"])) == (count == 1),
           "without a waiter, death %d reaches the reader's retry/cap, retired=%s" % (count, retired))
        if retired:
            before = copy.deepcopy(E)
            ok(finished(E, k, outcome="died", session=sid) == (False, "stale") and E == before,
               "retirement fences the gone session's late waiter result")
        before = copy.deepcopy(E)
        r = apply(E, dict(op="put", key=k, entry=job(topic, id="death-put-%d" % count, kind="finish",
                                                    tip=SHA, finish={"by": "sweep"})))
        if count == 1:
            ok(r[0] and E[k]["died_n"] == 1, "the first converted death retries with its count intact")
            E[k].update(state="running", running_on="laptop", session="retry-run", lease_n=2)
        else:
            ok(not r[0] and E == before, "the second converted death refuses another automatic same-tip put")

print("  S8 review: a missing origin branch preserves the putting host's queued work")
for kind, provenance, should_park in (("build", False, False), ("finish", False, False), ("finish", True, True)):
    e = job("s8-origin-" + kind + str(provenance), kind=kind, host="laptop",
            finish={"origin_has_tip": provenance})
    with patch.object(q, "git_in", return_value=(0, SHA)), patch.object(q, "park_spent", return_value=("superseded", "origin's branch is gone")):
        op = q.landing_sweep_op(e["key"], e, 500, "laptop")
    ok(bool(op and op.get("op") == "branch-gone") == should_park,
       "queued %s with origin_has_tip=%s preserves its local/provenance rights" % (kind, provenance))
    if kind == "build":
        with patch.object(q, "git_in", return_value=(1, "")), patch.object(q, "held_here", return_value="pending answers"), \
                patch.object(q, "park_spent", return_value=("superseded", "origin's branch is gone")):
            ok(q.landing_sweep_op(e["key"], e, 500, "laptop") is None, "held work survives a missing local branch")
        with patch.object(q, "park_spent", return_value=("superseded", "origin's branch is gone")):
            ok(q.landing_sweep_op(e["key"], e, 500, "buildbox") is None, "a peer cannot judge the owner's local-only build deleted")
        with patch.object(q, "git_in", return_value=(1, "")), patch.object(q, "held_here", return_value=None), \
                patch.object(q, "park_spent", return_value=("superseded", "origin's branch is gone")):
            ok(q.landing_sweep_op(e["key"], e, 500, "laptop")["op"] == "branch-gone",
               "confirmed deletion with no local or held work still parks")

print("  S8 review: non-GitHub finishes prove their own final head against verified main")
proof_repo = T / "main-proof"
subprocess.run(["git", "init", "-q", "-b", "main", str(proof_repo)], check=True)


def proof_git(*args):
    return subprocess.run(["git", "-C", str(proof_repo), *args], check=True, capture_output=True, text=True).stdout.strip()


(proof_repo / "work").write_text("base\n")
proof_git("add", "work"); proof_git("commit", "-qm", "base")
base = proof_git("rev-parse", "HEAD")
bn = branch("main-proof")
proof_git("checkout", "-qb", bn)
(proof_repo / "work").write_text("built\n")
proof_git("commit", "-qam", "build")
queued_tip = proof_git("rev-parse", "HEAD")
proof_git("commit", "--amend", "-qm", "curated build")
final_tip = proof_git("rev-parse", "HEAD")
proof_git("update-ref", "refs/heads/main", final_tip)
state_path = proof_repo / ".git/claude/autofinish.json"
state_path.parent.mkdir()
state = {"session": "sess-run", "tip": queued_tip, "end_tip": final_tip, "ended": 400, "outcome": "launched"}
state_path.write_text(json.dumps(state))
for fg in ("none", "git"):
    for end_first in (False, True):
        E, k = claimed("s8-main-" + fg + str(end_first), kind="finish", tip=queued_tip, repo=str(proof_repo), branch=bn)
        if end_first:
            apply(E, q.end_op(k, E[k], {"session": "sess-run"}))
        loc = q.Local("s8-main-" + fg + str(end_first))
        loc.do([dict(op="put", key=k, entry=E[k])], "non-GitHub fixture")
        with patch.object(q, "split_qid", return_value=(loc, k)), patch.object(q, "host_name", return_value="laptop"), \
                patch.object(q.common, "forge", return_value=fg), patch.object(q, "origin_tip", return_value=final_tip), \
                patch.object(q, "event"), patch.object(q, "park_card") as card:
            q.cmd_finished(SimpleNamespace(qid=loc.name + ":" + k, session="sess-run", outcome="launched",
                                           gate="", pr="", head="", line=None, job_id=E[k]["job_id"], lease_n=1), {})
        done = loc.entries()[k]
        ok(done["state"] == "done" and done["proof"]["head"] == final_tip and done["proof"]["sha"] == final_tip
           and done["proof"]["forge"] == fg and len(done["history"]) == 1 and not card.called,
           "forge %s completion verifies curated head on main without a false park, end first=%s" % (fg, end_first))
        C = copy.deepcopy(E)
        finished(C, k, head="", pr="")
        with patch.object(q.common, "forge", return_value=fg), patch.object(q, "origin_tip", return_value=final_tip):
            op = q.landing_sweep_op(k, C[k], 500, "laptop")
        ok(apply(C, op) == (True, "done") and C[k]["proof"]["sha"] == final_tip,
           "the sweep recovers an older non-GitHub missing-proof park from verified main")
    # limit-finish-pending: the real verb on an ended entry with no session, matched by job id and lease
    for said, want in (("", "done"), ("failed", "ended")):
        E, k = claimed("s8-nosid-" + fg + said, kind="finish", tip=queued_tip, repo=str(proof_repo), branch=bn)
        apply(E, q.end_op(k, E[k], {"session": "sess-run"}))
        E[k].update(session="", outcome=said or None)
        loc = q.Local("s8-nosid-" + fg + said)
        loc.do([dict(op="put", key=k, entry=E[k])], "no-session fixture")
        with patch.object(q, "split_qid", return_value=(loc, k)), patch.object(q, "host_name", return_value="laptop"), \
                patch.object(q.common, "forge", return_value=fg), patch.object(q, "origin_tip", return_value=final_tip), \
                patch.object(q, "event"), patch.object(q, "park_card") as card:
            q.cmd_finished(SimpleNamespace(qid=loc.name + ":" + k, session="sess-run", outcome="launched",
                                           gate="", pr="", head="", line=None, job_id=E[k]["job_id"], lease_n=1), {})
        got = loc.entries()[k]
        ok(got["state"] == want and (got.get("outcome") == said if said else True) and not card.called,
           "forge %s, no session, outcome %r: the finished verb leaves it %s" % (fg, said, want))
        E, k = claimed("s8-main-" + fg + "True", kind="finish", tip=queued_tip, repo=str(proof_repo), branch=bn)
    with patch.object(q.common, "forge", return_value=fg), patch.object(q, "origin_tip", return_value=base):
        proof_git("update-ref", "refs/heads/main", base)
        ok(q.finish_main_proof(E[k], "laptop") is None, "forge %s never proves a head main lacks" % fg)
        proof_git("update-ref", "refs/heads/main", final_tip)
        if fg == "git":
            ok(q.finish_main_proof(E[k], "laptop") is None, "local main alone cannot prove a failed remote-main push")
    with patch.object(q.common, "forge", return_value=fg), patch.object(q, "origin_tip", return_value=final_tip):
        state_path.write_text(json.dumps(dict(state, session="another-run")))
        ok(q.finish_main_proof(E[k], "laptop") is None, "another finish session's record supplies no proof")
        state_path.write_text(json.dumps(state))
        ok(q.finish_main_proof(E[k], "buildbox") is None, "another host's local main supplies no proof")

print("  S8: a confidential scope settles and logs only in its own shared store")
private = T / "s8-private.git"
subprocess.run(["git", "init", "-q", "--bare", str(private)], check=True)
reset()
sc = q.Scope("sealed-project", str(private))
E, k = claimed("s8-private", kind="finish", tip=SHA)
sc.do([{"op": "put", "key": k, "entry": E[k]}], "private put")
sc.do([dict(op="finish-result", key=k, job_id=E[k]["job_id"], n=1, session="sess-run",
            outcome="launched", head=SHA, pr="7", at=400)], "private finish")
sc.do([dict(op="prove", key=k, job_id=E[k]["job_id"], proof={"head": SHA, "pr": 7, "merge": "c" * 40}, at=500)], "private merge")
log = subprocess.run(["git", "--git-dir=" + str(private), "ls-tree", "-r", "--name-only", q.REF, "log/"], capture_output=True, text=True)
ok(sc.entries()[k]["state"] == "done" and "log/" in log.stdout, "private store has its completion and moves log")
sc.do([dict(op="expire", key=k, job_id=E[k]["job_id"], at=500 + q.ENDED_TTL)], "private expiry")
ok(k not in sc.entries(), "only a proved done private job expires after seven days")
r = subprocess.run(QGIT + ["rev-parse", "--verify", q.REF], capture_output=True)
ok(r.returncode != 0, "private puts and completion wrote no fleet ref")

print("  lander-done-builds: the done road's finish takes a build parked review-held for a transient reason")
# under the ledger a loop held "main moved twice" parks `review-held` (dispatch's review_failure); the lander's
# `--road done` finish at the park's tip takes it, and nothing else does: another reason, road, tip or caller stays busy
for n, (reason, fin_spec, tip, want) in enumerate((
        ("its review loop ended held: main moved twice", {"by": "lander", "road": "done"}, SHA, True),
        ("its review loop ended held: the check gave no verdict (exit 4)", {"by": "lander", "road": "done"}, SHA, True),
        ("its review loop ended held: D1 open", {"by": "lander", "road": "done"}, SHA, False),
        ("its review loop ended held: main moved twice; D1 open", {"by": "lander", "road": "done"}, SHA, False),
        ("its review loop ended cap", {"by": "lander", "road": "done"}, SHA, False),
        ("its review loop ended held: main moved twice", {"by": "lander", "road": "refinish"}, SHA, False),
        ("its review loop ended held: main moved twice", {"by": "lander", "road": "done"}, "d" * 40, False),
        ("its review loop ended held: main moved twice", {"by": "sweep"}, SHA, False))):
    E, k = claimed("ldb-%d" % n, tip=SHA)
    E[k]["park"] = {"reason": reason, "cls": "unfinished", "code": "review-held", "at": 500, "by": "laptop", "wake": None}
    E[k]["state"] = q.PARKED
    E[k].pop("claimed_by", None)
    E[k].pop("running_on", None)
    fin = job("ldb-%d" % n, id="ldb-fin-%d" % n, kind=q.FINISH, tip=tip, finish=fin_spec, needs=["finish-queue", "keep"])
    r = apply(E, {"op": "put", "key": k, "entry": dict(fin)})
    took = r == (True, "replaced") and E[k]["kind"] == q.FINISH and "park" not in E[k]
    busy = r[0] is False and str(r[1]).startswith("busy parked:") and E[k]["state"] == q.PARKED
    ok(took if want else busy, "%s over `%s`, tip %s: %s (%s)" % (
        fin_spec, reason, tip[:4], "taken" if want else "busy parked", r))

print("  S10: the owner's exact-park answers, through ask and the real queue reducer")
reset()
e = job("s10", state=q.PARKED, lease_n=7, history=[{"i": 1, "cls": "host"}],
        park={"at": 800, "code": "job-fault", "cls": "job", "reason": "check failed"}, args=["--note", "earlier context"],
        attempts=5, last_refusal="no room", handed_back_at=790, requeued_at=700, login_requeues=2, event_at=100)
k, qid = e["key"], "fleet:" + e["key"]
s = fleet()
s.do([dict(op="put", key=k, entry=e)], "park to answer")
ask = q.common.tool("ask")
answer = [sys.executable, str(ask), "answer", "queue:" + qid]
identity = ["--job", e["job_id"], "--park-at", "800", "--lease-n", "7", "--from", "Owner"]
env = dict(os.environ, ASK_DISPATCH_QUEUE=QB, REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="")

def answer_cli(word, extra=(), env_add=None):
    return subprocess.run(answer + [word] + list(extra) + identity, capture_output=True, text=True,
                          env=dict(env, **(env_add or {})))

r = answer_cli("retry", ["--dry-run"])
ok(r.returncode == 0 and entry(k)["state"] == q.PARKED, "a dry answer leaves the park standing: " + r.stderr)
for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
    r = answer_cli("retry", env_add={marker: "test"})
    ok(r.returncode != 0 and entry(k)["state"] == q.PARKED, marker + " refuses the owner's answer")
    rc, out, err = cli("unpark", qid, "--job", e["job_id"], "--park-at", "800", "--lease-n", "7", env={marker: "test"})
    ok(rc == 2 and entry(k)["state"] == q.PARKED, "direct unpark also refuses " + marker)
rc, out, err = cli("unpark", qid, "--job", "another-job", "--park-at", "800", "--lease-n", "7")
ok(rc == 3 and entry(k)["state"] == q.PARKED, "an old issue's job id cannot answer a replacement")
rc, out, err = cli("cancel", qid, "--job", e["job_id"], "--park-at", "799", "--lease-n", "7")
ok(rc == 3 and entry(k)["state"] == q.PARKED, "an old issue's park cannot cancel a later park")
rc, out, err = cli("unpark", qid, "--job", e["job_id"], "--park-at", "800", "--lease-n", "6")
ok(rc == 3 and entry(k)["state"] == q.PARKED, "a same-second park from an older lease cannot restart the budget")
for word in ("retry", "brief"):
    if word == "brief":
        s = fleet()
        s.do([dict(op="set", key=k, fields=copy.deepcopy(e))], "repeated refusals before the other answer")
    r = answer_cli(word)
    got = entry(k)
    ok(r.returncode == 0 and got["state"] == "queued" and got["args"] == e["args"]
       and (word != "brief" or got.get("brief_changed_at")) and got["id"] == e["id"]
       and got["job_id"] == e["job_id"] and got["lease_n"] == 7 and got["history"] == e["history"]
       and got["step_since"] > 1, word + " keeps identity, lease and history; starts a fresh budget: " + r.stderr)
    ok(got["attempts"] == 0 and not any(got.get(f) for f in (
        "last_refusal", "handed_back_at", "login_requeues", "requeued_at"))
       and all(got[f] == now for f in ("queued_at", "put_at", "event_at")),
       word + " after repeated refusals starts a fresh queue wait, with no stale refusal or claim counters")
ok(answer_cli("cancel").returncode == 3 and entry(k)["state"] == "queued", "a replay cannot cancel the resumed job")
s = fleet()
s.do([dict(op="set", key=k, fields={"state": q.PARKED, "park": e["park"]})], "another parked fixture")
r = answer_cli("cancel")
ok(r.returncode == 0 and entry(k)["state"] == q.DONE and entry(k)["proof"]["road"] == "cancelled",
   "the cancel answer records done with a proof: " + r.stderr)
# A replay can race a new park of the same job after its initial read; the reducer rechecks the whole park.
E = {k: copy.deepcopy(e)}
op = dict(op="unpark", key=k, job_id=e["job_id"], person=True, cond={"park": copy.deepcopy(e["park"])})
E[k]["park"]["at"] += 1
ok(apply(E, op) == (False, "moved"), "CAS or outbox replay refuses an answer to the previous park")
from unittest.mock import patch
with patch.object(q.Fleet, "fetch", side_effect=AssertionError("a cached health read fetched")), \
        patch.object(q, "ledger_ready", side_effect=AssertionError("a cached health read judged the live switch")):
    ok(q.main(["health", "--cached", "--store", "fleet", "--json"]) == 0, "cached health reads no network or live switch")

print("  S10 review: settlement cards answer the committed park, never the entry before its write")
for road in ("failed", "refused", "vendor-end"):
    reset()
    E, k = claimed("s10-card-" + road)
    before = copy.deepcopy(E[k])
    qid = "fleet:" + k
    s = fleet()
    s.do([dict(op="put", key=k, entry=before)], "running fixture for a park card")
    with patch.object(q, "now", return_value=2000), patch.object(q, "host_name", return_value="laptop"), \
            patch.object(q, "split_qid", return_value=(s, k)), patch.object(q, "records", return_value=[]), \
            patch.object(q, "unreserve"), patch.object(q, "event"), patch.object(q, "card") as said, \
            contextlib.redirect_stdout(io.StringIO()):
        if road == "vendor-end":
            rec = dict(mode="vendor", session="sess-run", outcome="held", ended=2000,
                       end_reason="brief judgement held", hold_code="brief-held")
            a = SimpleNamespace(session="sess-run", job_id=before["job_id"], lease_n=before["lease_n"])
            _, handled = q._branch_word_ended(s, k, before, False, rec, a, str(REPO), "laptop", "")
            assert handled
        else:
            rc = q.main([road, qid, "--why", "refused for good", "--cls", "job", "--code", "job-fault",
                         "--job-id", before["job_id"], "--lease-n", str(before["lease_n"])])
            assert rc == 0
    parked = entry(k)
    ok("park" not in before and parked["state"] == q.PARKED and parked["park"]["at"] == 2000,
       road + " commits a new park without changing the caller's earlier snapshot")
    ok(said.call_count == 1, road + " emits one park card")
    if not said.call_args:
        continue
    card_e = said.call_args.args[2]
    with patch.object(q.common, "OWNER_NAME", "Owner O'Hara"):   # quoted as the card prints it, so a shell takes it whole
        _, body, note = q._logbook_card_copy("queue-parked", qid, card_e, "parked", "laptop", False)
    commands = [shlex.split(x) for x in body.split("`") if x.startswith("ask answer queue:")]
    note_commands = [shlex.split(x) for x in note.split("`") if x.startswith("ask answer queue:")]
    ok(len(commands) == 3 and note_commands == commands and all(
        words[words.index("--park-at") + 1] == "2000" for words in commands)
       and said.call_args.kwargs["mark"].endswith(" 2000 %s" % parked["park_gen"]), road + " card and dedup mark name the committed park")
    for words in commands:
        # the card's words as printed, the owner's name included (issue [park-card-runnable]): nothing replaced
        r = subprocess.run([sys.executable, str(ask)] + words[1:] + ["--dry-run"],
                           capture_output=True, text=True, env=env)
        ok(words[-2:] == ["--from", "Owner O'Hara"] and r.returncode == 0,
           road + " card's " + words[3] + " runs as printed through the real ask parser and queue guard: " + r.stderr)

with patch.object(q.common, "OWNER_NAME", ""):
    _, unnamed, _ = q._logbook_card_copy("queue-parked", qid, card_e, "parked", "laptop", False)
ok(unnamed.count("--from <owner>`") == 3, "with no owner named the card keeps the <owner> placeholder, never an empty --from")

# A card read racing a new job/lease or an unpark cannot publish an answer to the old settlement.
for fields in ({"job_id": "replacement"}, {"id": "replacement"}, {"lease_n": 2}, {"state": "queued"}, {"park": {}}):
    changed = dict(parked, **fields)
    with patch.object(s, "entries", return_value={k: changed}), patch.object(q, "card") as said:
        q.park_card(s, k, before, "laptop", "old end", 2000)
    ok(not said.called, "a moved or incomplete park emits no stale answer: " + str(fields))

def no_answer(said):
    """One park card was said, its copy naming no answer to an exact park."""
    if said.call_count != 1:
        return False
    body = q._logbook_card_copy("queue-parked", "fleet:" + k, said.call_args.args[2], "parked", "laptop", False)[1]
    return "ask answer queue:" not in body and "did not answer" in body and "--person" in body

predicted = dict(before, state=q.PARKED, park={"at": 2000, "code": "job-fault", "reason": "x"})
for error in (q.Torn("unread fixture"), q.Unreachable("offline fixture")):
    for held in (before, predicted):
        with patch.object(s, "entries", side_effect=error), patch.object(q, "card") as said, \
                patch.object(q, "cards_seen", return_value={}):
            q.park_card(s, k, held, "laptop", "old end", 2000)
        ok(no_answer(said) and said.call_args.kwargs["mark"] == "%s %s 2000 unread" % (before["job_id"], before["lease_n"]),
           "a home that does not answer leaves the park its card, with no answer commands (%s)" % type(error).__name__)
with patch.object(s, "offline", "deferred"), patch.object(s, "entries") as read, patch.object(q, "card") as said:
    q.park_card(s, k, before, "laptop", "old end", 2000)
ok(not read.called and no_answer(said), "a deferred settlement cards its park with no predicted answer, and asks no home")
with patch.object(s, "entries") as read, patch.object(q, "card") as said, patch.object(q, "cards_seen", return_value={
        "%s:%s#queue-parked" % (s.name, k): "queue-parked %s %s 2000" % (parked["job_id"], parked["lease_n"])}):
    q.park_card(s, k, parked, "laptop", "still parked", 2000)
ok(not read.called and not said.called, "a standing park already carded costs the sweep no fetch")
said_marks = []
with patch.object(q, "card", side_effect=lambda *a, **kw: said_marks.append((kw["mark"], q._logbook_card_copy(
        "queue-parked", "fleet:" + k, a[2], "parked", "laptop", False)[1]))), patch.object(q, "cards_seen", side_effect=lambda: {
        "%s:%s#queue-parked" % (s.name, k): "queue-parked " + said_marks[-1][0]} if said_marks else {}):
    with patch.object(s, "offline", "deferred"):
        q.park_card(s, k, parked, "laptop", "parked", 2000)
    with patch.object(s, "entries", return_value={k: parked}):
        q.park_card(s, k, parked, "laptop", "parked", 2000)
ok(len(said_marks) == 2 and "ask answer queue:" not in said_marks[0][1] and "ask answer queue:" in said_marks[1][1],
   "a park carded while its home was down is said again with its answers once the home reads (%s)" % [m for m, _ in said_marks])
with patch.object(s, "view", return_value=({k: parked}, None)), patch.object(s, "entries", return_value={k: before}), \
        patch.object(q, "card") as said:
    q.park_card(s, k, before, "laptop", "old end", 2000)
ok(not said.called, "an outbox-only park never supplies the owner's answer commands")

# The claim's own final refusal: the spawn gate refuses for good after the claim raised the lease, so the entry the pass
# read first names an older one; driven through the real claim (the lease is the case: 0 as read, 1 as parked).
reset()
e = job("s10-card-claim")
k, qid = e["key"], "fleet:" + e["key"]
s = fleet()
s.do([dict(op="put", key=k, entry=e)], "queued fixture for a claim refused for good")
ctx = SimpleNamespace(cap=3, launchctl=str(T / "launchctl"), prefix="org.example.claude", jobbin=str(B / "dispatch"))
with patch.object(q, "stores", return_value=[s]), patch.object(q, "claims_here", return_value=True), \
        patch.object(q, "dark_wake", return_value=False), patch.object(q, "claimable", return_value=None), \
        patch.object(q, "headroom_refuses", return_value=None), patch.object(q, "busy", return_value=0), \
        patch.object(q, "claim_refusal", return_value=("no vouching review", True)), \
        patch.object(q, "start_job", side_effect=AssertionError("a claim refused for good started")), \
        patch.object(q, "card") as said, contextlib.redirect_stdout(io.StringIO()):
    started = q._claim(ctx)
parked = entry(k)
ok(not started and parked["state"] == q.PARKED and parked["lease_n"] == 1, "a claim refused for good parks its job at the claim's lease")
ok([c.args[0] for c in said.call_args_list] == ["queue-parked"], "  and files its one park card (%s)" % said.call_args_list)
if said.call_args:
    card_e = said.call_args.args[2]
    ok(card_e["lease_n"] == 1 and card_e["park"] == parked["park"], "  which names the committed park and its lease")

# The home goes silent between the settle's push and the card's read: the write landed, so the caller is not told "(outbox)".
reset()
E, k = claimed("s10-silent")
s = fleet()
s.do([dict(op="put", key=k, entry=copy.deepcopy(E[k]))], "running fixture for a home gone silent")
real_do, real_fetch = s.do, s.fetch

def do_then_silent(*a, **kw):
    res = real_do(*a, **kw)
    s.url = str(T / "gone.git")
    return res

said_out = io.StringIO()
with patch.object(q, "now", return_value=2000), patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "split_qid", return_value=(s, k)), patch.object(q, "records", return_value=[]), \
        patch.object(q, "ledger_ready", return_value=(True, [])), patch.object(s, "do", side_effect=do_then_silent), \
        patch.object(q, "unreserve") as freed, patch.object(q, "event"), patch.object(q, "card") as said, \
        contextlib.redirect_stdout(said_out):
    q.main(["failed", "fleet:" + k, "--why", "refused for good", "--cls", "job", "--code", "job-fault",
            "--job-id", E[k]["job_id"], "--lease-n", "1"])
ok(entry(k)["state"] == q.PARKED and no_answer(said), "the landed park is carded though the home went silent (%s)" % said.call_args_list)
ok(freed.called and "outbox" not in said_out.getvalue() and not s.offline and s.down_key() not in q._DOWN,
   "  and the card's failed read marks neither the store nor the home down: " + said_out.getvalue().strip())

# A torn committed read clears the store's state before it raises: committed_entry puts back what the caller reads next
# (cmd_retire's scope cleanup reads s.retirements right after park_card; the S10 landing review).
reset()
s = fleet()
s.retirements, s.removals, s.leases = {"h1": {"at": 1}}, [{"key": "x"}], {"k": 2}
s.tug, s.ships, s.log_base, s.log_lines = ("b1", b"{}"), ("b2", b"{}"), "abc", ["line"]


def torn_read(sha, cached=False):
    s.retirements, s.removals, s.leases, s.tug, s.ships, s.log_base, s.log_lines = {}, [], {}, ("", b""), ("", b""), "", []
    raise q.Torn("an entry does not parse")


with patch.object(s, "read", side_effect=torn_read):
    got = q.committed_entry(s, "k")
ok(got is None and s.retirements == {"h1": {"at": 1}} and s.removals == [{"key": "x"}] and s.leases == {"k": 2}
   and s.tug == ("b1", b"{}") and s.ships == ("b2", b"{}") and s.log_base == "abc" and s.log_lines == ["line"],
   "a torn committed read leaves the store's retirements, removals, leases, tug receipts, ships' words and log as they stood (%r)" % (s.retirements,))

print("  S10 review: an owner's answer starts the job as a person's put does")
VENDOR_OLD = dict(vendor_end_session="s1", vendor_next="resolve the hold and dispatch again", vendor_retry_why="review round failed",
                  vendor_retry_built=True, vendor_limit_built=True, vendor_pending_built=True, woke={"wake": "ci"})
for word in ("retry", "brief"):
    E = {"k": job("s10-held", key="k", state=q.PARKED, lease_n=1, tip="a" * 40, put_unattended=True, wip_step=True,
                  wip_hold="held", wip_unjudged=1, park={"at": 800, "code": "held", "cls": "job"}, **VENDOR_OLD)}
    r = apply(E, dict(op="unpark", key="k", job_id="job-s10-held", person=True, at=900, changed_brief=word == "brief"))
    left = [f for f in list(VENDOR_OLD) + ["tip", "put_unattended", "wip_hold", "wip_unjudged"] if f in E["k"]]
    ok(r == (True, "queued") and not left and E["k"]["wip_step"] is False,
       word + " carries no held tip, vendor words or unattended mark (%s, %s)" % (r, left))
apply(E, {"op": "claim", "key": "k", "host": "laptop", "at": 1000, "job": "lab.held"})
apply(E, {"op": "set", "key": "k", "fields": {"state": "running", "session": "sess-run", "started": 1010}})
r = settle(E, "k", outcome="ended", at=1100)
r2 = apply(E, {"op": "put", "key": "k", "wake": "landed", "at": 1200,
               "entry": job("s10-held", key="k", id="landing-put", kind=q.FINISH, tip="b" * 40)})
ok(r == (True, q.PARKED) and r2 == (True, "replaced"), "  its rerun's built park takes the landing's put at the new tip (%s, %s)" % (r, r2))
E = {"k": job("s10-fin", key="k", kind=q.FINISH, tip=SHA, state=q.PARKED, lease_n=2, died_n=2, outcome="died",
              park={"at": 800, "code": "died", "cls": "job"})}
r = apply(E, dict(op="unpark", key="k", job_id="job-s10-fin", person=True, at=900))
ok(r == (True, "queued") and E["k"]["tip"] == SHA and E["k"]["died_n"] == 2,
   "a retried landing keeps its tip and its deaths, so a third one is never retried by itself (%s)" % E["k"].get("died_n"))

for code in ("ci", "vendor-ci-pending", "held"):
    E = {"k": job("s10-ci", key="k", state=q.PARKED, lease_n=1, park={"at": 800, "code": code, "cls": "wait"}, vendor_pending_built=True)}
    P = copy.deepcopy(E)
    apply(E, dict(op="unpark", key="k", job_id="job-s10-ci", person=True, at=900))
    apply(P, {"op": "put", "key": "k", "person": True, "at": 900, "entry": job("s10-ci", key="k", id="person-put")})
    ok(bool(E["k"].get("vendor_pending_built")) == bool(P["k"].get("vendor_pending_built")) == (code != "held"),
       "a retry over a `%s` park %s the build it stands on, as a person's put does" % (code, "drops" if code == "held" else "resumes"))

print("  S10 review: a landing that stopped on its tip is offered no same-tip retry")
for outcome, gate, held in (("stopped", "review", True), ("launched", None, True), ("failed", None, False), ("died", None, False)):
    reset()
    e = job("s10-stop", kind=q.FINISH, tip=SHA, state=q.PARKED, lease_n=1, outcome=outcome, gate=gate, ran_on="laptop", died_n=1,
            finish={"by": "typed", "rule": "A"}, park={"at": 800, "code": gate or outcome, "cls": "unfinished", "wake": "lander", "reason": "x"})
    k = e["key"]
    s = fleet()
    s.do([dict(op="put", key=k, entry=e)], "a parked landing to answer")
    body = q._logbook_card_copy("queue-parked", "fleet:" + k, e, "parked", "laptop", False)[1]
    err = io.StringIO()
    with patch.object(q, "caller_unattended", return_value=False), patch.object(q, "kick_soon"), \
            contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        rc = q.main(["unpark", "fleet:" + k, "--job", e["job_id"], "--park-at", "800", "--lease-n", "1"])
    offered = "ask answer queue:fleet:%s retry" % k in body
    ok(offered != held and rc == (3 if held else 0) and ("no retry on the same tip" in body) == held
       and (entry(k)["state"] == q.PARKED) == held and "ask answer queue:fleet:%s cancel" % k in body,
       "%s: %s (%s, %s)" % (outcome, "its card and the answer name the roads past it" if held else "retried", rc, err.getvalue().strip()[:90]))

with patch.object(q, "caller_unattended", return_value=False), contextlib.redirect_stdout(io.StringIO()), \
        contextlib.redirect_stderr(io.StringIO()):
    rc = q.main(["unpark", "local=probe:repo--none", "--job", "j", "--park-at", "1", "--lease-n", "1"])
ok(rc == 3, "an answer to a local store's park is judged, never a crash (%s)" % rc)

print("  S10 review: a typed reason never leaves a confidential scope for the fleet ref")
for verb in ("unpark", "cancel"):
    reset()
    e = job("s10-scope", state=q.PARKED, lease_n=1, park={"at": 800, "code": "job-fault", "cls": "job", "reason": "x"})
    k = e["key"]
    s = fleet()
    s.do([dict(op="put", key=k, entry=e)], "park to answer from a scope")
    words = [verb, "fleet:" + k, "--job", e["job_id"], "--park-at", "800", "--lease-n", "1"]
    err = io.StringIO()
    with patch.object(q, "caller_scopes", return_value=(frozenset({"fixture"}), None)), \
            patch.object(q, "caller_unattended", return_value=False), patch.object(q, "kick_soon"), \
            contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        told = (q.main(words + ["--why", "a client's words"]), entry(k)["state"])
        rc = q.main(words)
    ok(told == (2, q.PARKED) and "confidential scope" in err.getvalue(), verb + " --why is refused there (%s)" % (told,))
    ok(rc == 0 and entry(k)["state"] != q.PARKED, "  and answers without one (%s)" % rc)

print("  landing-workflow-scope: a host whose token cannot push workflow files takes no branch that changes one")
WR, WO, WC = T / "wf-repo", T / "wf-origin.git", T / "wf-clone"


def wg(*args, cwd=WR):
    return subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True, text=True, check=True,
                          stdin=subprocess.DEVNULL).stdout.strip()


subprocess.run(["git", "init", "-q", "--bare", str(WO)], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", str(WR)], check=True)
wg("config", "user.name", "Fixture")
wg("config", "user.email", "t@t")
(WR / "a.txt").write_text("a\n")
wg("add", ".")
wg("commit", "-qm", "base")
wg("remote", "add", "origin", str(WO))
wg("push", "-q", "origin", "main")
wg("checkout", "-qb", branch("wf-ci"))
(WR / ".github/workflows").mkdir(parents=True)
(WR / ".github/workflows/check.yml").write_text("on: push\n")
wg("add", ".")
wg("commit", "-qm", "ci")
CI_TIP = wg("rev-parse", "HEAD")
wg("push", "-q", "origin", branch("wf-ci"))
wg("checkout", "-q", "main")
wg("checkout", "-qb", branch("wf-doc"))
(WR / "b.txt").write_text("b\n")
wg("add", ".")
wg("commit", "-qm", "doc")
DOC_TIP = wg("rev-parse", "HEAD")
wg("push", "-q", "origin", branch("wf-doc"))
wg("checkout", "-q", "main")
# main moves on with a workflow file of its own: three dots read the branch's change alone, never main's
(WR / ".github/workflows").mkdir(parents=True, exist_ok=True)
(WR / ".github/workflows/main.yml").write_text("on: push\n")
wg("add", ".")
wg("commit", "-qm", "main's own workflow")
wg("push", "-q", "origin", "main")
wg("fetch", "-q", "origin")
subprocess.run(["git", "clone", "-q", "--no-local", "--single-branch", "-b", "main", str(WO), str(WC)], check=True,
               capture_output=True)   # a node's clone: main only, the finish tip not here (--no-local: a
# path clone would hard-link every object, the tip's too)
GHB = T / "wf-bin"
GHB.mkdir()
GH_LOG = T / "wf-gh.log"
(GHB / "gh").write_text('#!/bin/sh\necho "$*" >> "%s"\nprintf "%%s\\n" "$WF_GH_OUT"\n' % GH_LOG)
(GHB / "gh").chmod(0o755)


def gh_says(scopes, state="success", active=True):
    return json.dumps({"hosts": {"github.com": [{"state": state, "active": active, "host": "github.com",
                                                 "login": "acct-a", "scopes": scopes}]}})


def fin(topic, tip, repo=WR):
    return dict(job(topic, kind="finish", tip=tip, branch=branch(topic.split("@")[0]), finish={"by": "lander"}),
                repo=str(repo))


def wf_case(out):
    """A fresh process's reading: the scope probe and the change cache, both once per process."""
    q._WF_SCOPE.clear()
    q._WF_CHANGE.clear()
    q._WF_FRESH.clear()
    q._WF_REPO.clear()
    q._CHECK_NEEDS.clear()
    GH_LOG.unlink() if GH_LOG.exists() else None
    os.environ["WF_GH_OUT"] = out


def gh_asked():
    return GH_LOG.read_text().count("auth status") if GH_LOG.exists() else 0


with patch.dict(os.environ, {"PATH": str(GHB) + os.pathsep + os.environ.get("PATH", "")}), \
        patch.object(q, "host_name", return_value="laptop"), patch.object(q, "gh_pushes", return_value=True), \
        patch.object(q, "berth_candidates", return_value=(["laptop", "buildbox"], {})):
    wf_case(gh_says("gist, read:org, repo"))
    ok(q.workflow_change(fin("wf-ci", CI_TIP)) is True and q.workflow_change(fin("wf-doc", DOC_TIP)) is False,
       "a finish tip that adds a workflow file changes one; a branch of docs changes none, though main added one since")
    ok(q.workflow_change(job("wf-ci", repo=str(WR))) is True and q.workflow_change(job("wf-new", repo=str(WR))) is False,
       "a build is read at its branch as the clone fetched it; a branch the clone never saw changes nothing yet")
    ok(gh_asked() == 0, "  the reads ask gh nothing")
    why = q.eligibility(fin("wf-ci", CI_TIP), "laptop", {})
    ok(bool(why) and "lacks the workflow scope" in why and "gist, read:org, repo" in why and gh_asked() == 1,
       "a host whose token lists no workflow scope may not take that landing, saying why (%s)" % why)
    ok(len(q.inelig_text(why)) <= q.INELIG_WHY_MAX and q.inelig_text(why).startswith("laptop's GitHub token"),
       "  its reason fits the sweep's inelig_ word")
    ok(q.eligibility(fin("wf-ci", CI_TIP), "buildbox", {}) is None,
       "  a peer is judged by its own claim, never by this host's token")
    ok(q.eligibility(fin("wf-doc", DOC_TIP), "laptop", {}) is None, "  a landing that changes no workflow file stays its")
    ok(q.eligibility(job("wf-ci", repo=str(WR)), "laptop", {}) is not None, "  nor the build of a branch that changes one")
    ok(q.eligibility(job("wf-new", repo=str(WR), needs=["keep", q.WORKFLOW_NEED]), "laptop", {}) is not None,
       "  a typed --needs workflow-scope holds it too, before the branch exists")
    ok(gh_asked() == 1, "  gh asked once for the process (%d)" % gh_asked())

    wf_case(gh_says("gist, read:org, repo, workflow"))
    ok(q.eligibility(fin("wf-ci", CI_TIP), "laptop", {}) is None
       and q.eligibility(job("wf-new", repo=str(WR), needs=["keep", q.WORKFLOW_NEED]), "laptop", {}) is None,
       "a token with the workflow scope takes both, the typed need met")
    wf_case(gh_says("gist, read:org, repo, workflow"))
    q.eligibility(fin("wf-doc", DOC_TIP), "laptop", {})
    ok(gh_asked() == 0, "a branch that changes no workflow file asks gh nothing")
    for out, what in ((gh_says(""), "a token that lists no scopes (fine-grained)"),
                      (gh_says("repo", state="error"), "a login gh cannot use"),
                      (gh_says("repo", active=False), "no active login"),
                      ("not json", "gh's words that do not parse"),
                      ("", "a gh that says nothing")):
        wf_case(out)
        ok(q.eligibility(fin("wf-ci", CI_TIP), "laptop", {}) is None, "only GitHub's own word holds work: %s holds none" % what)

    wf_case(gh_says("repo"))
    e = fin("wf-ci", CI_TIP, repo=WC)
    ok(q.workflow_change(e) is None, "a tip the clone lacks is unread without a fetch")
    ok(q.workflow_change(e, fetch=True) is True, "  and read once fetched")
    refs = wg("for-each-ref", "--format=%(refname)", cwd=WC).split()
    ok(("refs/remotes/origin/" + branch("wf-ci")) not in refs and not (WC / ".git/FETCH_HEAD").exists(),
       "  the fetch writes no ref and no FETCH_HEAD (%s)" % refs)
    shutil.rmtree(own(T / "wf-clone2"), ignore_errors=True)
    subprocess.run(["git", "clone", "-q", "--no-local", "--single-branch", "-b", "main", str(WO), str(T / "wf-clone2")], check=True,
                   capture_output=True)
    wf_case(gh_says("repo"))
    ok(bool(q.eligibility(fin("wf-ci", CI_TIP, repo=T / "wf-clone2"), "laptop", {})),
       "a host whose token lacks the scope fetches a missing landing tip, and refuses it")
    shutil.rmtree(own(T / "wf-clone3"), ignore_errors=True)
    subprocess.run(["git", "clone", "-q", "--no-local", "--single-branch", "-b", "main", str(WO), str(T / "wf-clone3")], check=True,
                   capture_output=True)
    wf_case(gh_says("repo, workflow"))
    ok(q.eligibility(fin("wf-ci", CI_TIP, repo=T / "wf-clone3"), "laptop", {}) is None,
       "a host whose token has the scope takes a tip it lacks")
    ok(subprocess.run(["git", "-C", str(T / "wf-clone3"), "cat-file", "-e", CI_TIP + "^{commit}"],
                      capture_output=True).returncode != 0, "  its clone still lacks the tip: nothing was fetched")
    gone = dict(fin("wf-gone", "b" * 40, repo=WC))
    wf_case(gh_says("repo"))
    ok(q.eligibility(gone, "laptop", {}) is None, "a tip origin cannot give either holds nothing: its push is the judge")
    real_git_in, fetches = q.git_in, []

    def counting_git_in(wt, *args, **kw):
        if args and args[0] == "fetch":
            fetches.append(args)
        return real_git_in(wt, *args, **kw)
    wf_case(gh_says("repo"))
    with patch.object(q, "git_in", counting_git_in):
        for _ in range(3):
            q.eligibility(gone, "laptop", {})
    ok(len([f for f in fetches if "refs/heads/" + branch("wf-gone") in f]) == 1,
       "  and it is fetched once for the process, however often eligibility asks (%d)" % len(fetches))

    # sweep-repeat-reads: the tip and main in one process, read afresh at every call, never from the kept verdict
    asked = []

    def noting_git_in(wt, *args, **kw):
        asked.append(args[0])
        return real_git_in(wt, *args, **kw)

    def torn_batch(wt, *args, **kw):
        return (128, "") if "--batch-check" in args[1] else real_git_in(wt, *args, **kw)
    wf_case(gh_says("repo, workflow"))
    q._wf_repo(str(WR))
    with patch.object(q, "git_in", noting_git_in):
        ok(q.workflow_change(job("wf-ci", repo=str(WR))) is True and asked == ["cat-file", "diff"],
           "a build's first reading costs one read of its refs and one diff (%s)" % asked)
        asked.clear()
        ok(q.workflow_change(job("wf-ci", repo=str(WR))) is True and asked == ["cat-file"], "  asked again, its refs alone (%s)" % asked)
        wg("update-ref", "refs/remotes/origin/" + branch("wf-ci"), DOC_TIP)
        ok(q.workflow_change(job("wf-ci", repo=str(WR))) is False, "  a branch that moved during the pass is judged at its new tip")
        wg("update-ref", "refs/remotes/origin/" + branch("wf-ci"), CI_TIP)
        q.workflow_change(fin("wf-ci", CI_TIP))
        asked.clear()
        ok(q.workflow_change(fin("wf-ci", CI_TIP)) is True and not asked, "  a finish asked again, at its fixed tip, costs none (%s)" % asked)
        # sweep-one-reader: the same readings inside a sweep's pass, where its one reader answers for the refs
        wf_case(gh_says("repo, workflow"))
        q._wf_repo(str(WR))
        q.landed_mod().pass_open()
        try:
            asked.clear()
            first = q.workflow_change(job("wf-ci", repo=str(WR)))
            wg("update-ref", "refs/remotes/origin/" + branch("wf-ci"), DOC_TIP)
            moved = q.workflow_change(job("wf-ci", repo=str(WR)))
            wg("update-ref", "refs/remotes/origin/" + branch("wf-ci"), CI_TIP)
            ok((first, moved) == (True, False) and "cat-file" not in asked and q.workflow_change(job("wf-new", repo=str(WR))) is False,
               "  in a sweep's pass no ref read starts a process, and a moved branch is judged at its new tip (%s)" % asked)
        finally:
            q.landed_mod().pass_close()

    def no_landed():
        raise SyntaxError("landed.py does not load")
    for loaded, what in (([], "that does not load"), ([SimpleNamespace()], "older than its readers")):
        wf_case(gh_says("repo, workflow"))
        with patch.object(q, "_LANDED", loaded), patch.object(q, "landed_mod", no_landed):
            ok(q.workflow_change(job("wf-ci", repo=str(WR))) is True, "  a landed.py %s stops no judging of a workflow change" % what)
    wf_case(gh_says("repo"))
    with patch.object(q, "git_in", torn_batch):
        ok(q.workflow_change(job("wf-ci", repo=str(WR))) is True and q.workflow_change(fin("wf-doc", DOC_TIP)) is False
           and q.workflow_change(job("wf-new", repo=str(WR))) is False and q.workflow_change(dict(gone), fetch=True) is None,
           "  a batch git did not answer is asked ref by ref, to the same answers")

    # a clone whose origin/main predates the branch's fork point: main's own workflow commit is no change of the branch
    shutil.rmtree(own(T / "wf-stale"), ignore_errors=True)
    wg("checkout", "-q", "main")
    wg("checkout", "-qb", branch("wf-late"))
    (WR / "c.txt").write_text("c\n")
    wg("add", ".")
    wg("commit", "-qm", "late doc")
    LATE_TIP = wg("rev-parse", "HEAD")
    wg("push", "-q", "origin", branch("wf-late"))
    wg("checkout", "-q", "main")
    subprocess.run(["git", "clone", "-q", "--no-local", str(WO), str(T / "wf-stale")], check=True, capture_output=True)
    BASE0 = wg("rev-list", "--max-parents=0", "main")
    wg("update-ref", "refs/remotes/origin/main", BASE0, cwd=T / "wf-stale")   # the clone saw main before its workflow file
    late = fin("wf-late", LATE_TIP, repo=T / "wf-stale")
    wf_case(gh_says("repo"))
    ok(q.workflow_change(late) is True, "a stale origin/main reads main's workflow commit as the branch's (the cheap read)")
    ok(q.eligibility(late, "laptop", {}) is None,
       "  a host lacking the scope judges it again against origin's main now, and takes the branch of docs")

    # a partial clone: the cheap read fetches nothing behind its back, on any host
    shutil.rmtree(own(T / "wf-partial"), ignore_errors=True)
    subprocess.run(["git", "-C", str(WO), "config", "uploadpack.allowFilter", "true"], check=True)
    subprocess.run(["git", "clone", "-q", "--no-local", "--filter=blob:none", "--single-branch", "-b", "main", str(WO),
                    str(T / "wf-partial")], check=True, capture_output=True)
    wf_case(gh_says("repo, workflow"))
    ok(q.workflow_change(fin("wf-ci", CI_TIP, repo=T / "wf-partial")) is None
       and q.eligibility(fin("wf-ci", CI_TIP, repo=T / "wf-partial"), "laptop", {}) is None,
       "a partial clone's tip reads unread without the network, and a host with the scope takes it")
    ok(subprocess.run(["git", "-C", str(T / "wf-partial"), "cat-file", "-e", CI_TIP + "^{commit}"],
                      capture_output=True, env=dict(os.environ, GIT_NO_LAZY_FETCH="1")).returncode != 0,
       "  and its clone still lacks the tip: nothing was fetched lazily")

    # a checkout whose git did not answer this pass (repo_check_needs) is not asked again
    wf_case(gh_says("repo"))
    q._CHECK_NEEDS[str(WR)] = ([], "git did not answer", 10 ** 12)
    ok(q.workflow_change(fin("wf-ci", CI_TIP)) is False and q.eligibility(fin("wf-ci", CI_TIP), "laptop", {}) is None,
       "a checkout whose git did not answer this pass reads no change: no second wait, nothing held")
    q._CHECK_NEEDS.clear()

    wf_case(gh_says("'gist', 'read:org', 'repo'"))
    ok(bool(q.eligibility(fin("wf-ci", CI_TIP), "laptop", {})), "scopes in their quoted display form read as scopes")
    wf_case(gh_says("'repo', 'workflow'"))
    ok(q.eligibility(fin("wf-ci", CI_TIP), "laptop", {}) is None, "  workflow among them, quoted, is the scope")

    # GitHub's refusal on the entry holds that host for any reader, whatever its gh says
    wf_case(gh_says(""))
    ok(bool(q.eligibility(dict(fin("wf-ci", CI_TIP), wf_refused=["laptop"]), "laptop", {}))
       and q.eligibility(dict(fin("wf-ci", CI_TIP), wf_refused=["laptop"]), "buildbox", {}) is None,
       "a host GitHub refused a run of this entry on is held from it; another host is not")
os.environ.pop("WF_GH_OUT", None)

print("  landing-workflow-scope: gh's token is judged only where git pushes with it")
for name, url, helper, want in (("wf-gh", "https://github.com/acct-a/wf.git", "!gh auth git-credential", True),
                                ("wf-gate", "https://github.com/acct-a/wf.git", "!/opt/regatta/modules/wharf/gate/git-credential", True),
                                ("wf-quoted-gh", "https://github.com/acct-a/wf.git", '!"/opt/my tools/gh" auth git-credential', True),
                                ("wf-ssh", "ssh://github.com/acct-a/wf.git", "!gh auth git-credential", False),
                                ("wf-keychain", "https://github.com/acct-a/wf.git", "osxkeychain", False),
                                ("wf-nohelper", "https://github.com/acct-a/wf.git", "", False)):
    d = T / name
    shutil.rmtree(own(d), ignore_errors=True)
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    subprocess.run(["git", "-C", str(d), "remote", "add", "origin", url], check=True)
    if helper:
        subprocess.run(["git", "-C", str(d), "config", "credential.https://github.com.helper", helper], check=True)
    q._WF_REPO.clear()
    # COUNT 0: a run a launcher started carries its own credential helper in GIT_CONFIG_COUNT's pairs
    with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_COUNT": "0"}):
        ok(q.gh_pushes(str(d)) is want, "%s: git pushes with gh's token: %s" % (name, want))
q._WF_REPO.clear()
with patch.dict(os.environ, {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_COUNT": "2",
    "GIT_CONFIG_KEY_0": "credential.https://github.com.helper", "GIT_CONFIG_VALUE_0": "",
    "GIT_CONFIG_KEY_1": "credential.https://github.com.helper",
    "GIT_CONFIG_VALUE_1": "!/opt/regatta/modules/wharf/gate/git-credential",
}):
    ok(q.gh_pushes(str(T / "wf-gh")) is True, "wf-gh under GIT_CONFIG_COUNT gate/git-credential override stays True")
q._WF_REPO.clear()
for wf_last, want in (("osxkeychain", True), ("", False)):   # a login-wide helper the override wrote after the gate's; a reset
    with patch.dict(os.environ, {
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_COUNT": "4",
        **{"GIT_CONFIG_KEY_%d" % i: "credential.https://github.com.helper" for i in range(4)},
        "GIT_CONFIG_VALUE_0": "", "GIT_CONFIG_VALUE_1": "!/opt/regatta/modules/wharf/gate/git-credential",
        "GIT_CONFIG_VALUE_2": wf_last, "GIT_CONFIG_VALUE_3": "osxkeychain",
    }):
        ok(q.gh_pushes(str(T / "wf-nohelper")) is want, "the gate's helper before %r and a keychain: %s" % (wf_last, want))
    q._WF_REPO.clear()

print("  landing-workflow-scope: a landing GitHub refused for the token's scope goes back to the queue, its host skipped")
E, k = claimed("wf-g11", kind="finish", tip=SHA)
r = finished(E, k, outcome="stopped", gate="G11", pr="", head="", fault=q.WORKFLOW_NEED, line="⚠ step 11 — push refused")
last = E[k]["history"][-1]
ok(r == (True, "queued") and E[k]["state"] == "queued" and "laptop" in E[k].get("refused_by", {})
   and last.get("cls") == "host" and last.get("code") == q.WORKFLOW_NEED,
   "a workflow-scope stop is the host's: queued again, this host skipped (%s, %s)" % (r, last))
ok(not any(E[k].get(f) for f in ("outcome", "gate", "line", "park")),
   "  no stop left on the entry for a same-tip rule to read (%s)" % {f: E[k].get(f) for f in ("outcome", "gate", "line")})
ok(q.refusal_active(E[k], "laptop", 400) and not q.refusal_active(E[k], "buildbox", 400),
   "  the host that failed it skips it for a while; another host does not")
ok(E[k].get("wf_refused") == ["laptop"] and q.workflow_refused_on(E[k], "laptop")
   and not q.workflow_refused_on(E[k], "buildbox"),
   "  and GitHub's refusal is on the entry, holding that host past its skip (%s)" % E[k].get("wf_refused"))
E, k = claimed("wf-g11-pin", kind="finish", tip=SHA)
E[k]["host"] = "laptop"   # pinned to the host that ran it
r = finished(E, k, outcome="stopped", gate="G11", pr="", head="", fault=q.WORKFLOW_NEED, line="⚠ step 11 — push refused")
ok(r == (True, "parked") and E[k]["park"]["code"] == "G11" and "workflow scope" in E[k]["park"]["reason"]
   and E[k].get("gate") == "G11",
   "a pinned landing has no other host: parked for the lander, as main parks it, the fault named (%s)" % (r,))
for fault, what in (("", "no fault"), ("bogus", "a fault the queue does not know")):
    E, k = claimed("wf-g11-" + (fault or "none"), kind="finish", tip=SHA)
    r = finished(E, k, outcome="stopped", gate="G11", pr="", head="", fault=fault)
    ok(r == (True, "parked") and E[k]["park"]["code"] == "G11", "a G11 stop with %s parks for the lander, as before" % what)
E, k = claimed("wf-launch", kind="finish", tip=SHA)
ok(finished(E, k, fault=q.WORKFLOW_NEED) == (True, "landing"), "a fault word beside a launch changes nothing")


class _WfStore:
    """cmd_finished's store, enough of it: the view, and the ops it is handed."""
    offline = False

    def __init__(self, e):
        self.e, self.ops = e, []

    def view(self):
        return {self.e["key"]: self.e}, None

    def do(self, ops, msg):
        self.ops.extend(ops)
        return ["queued"]


st_ = _WfStore(dict(job("wf-cli", kind="finish", tip=SHA, state="running", session="sess-run", lease_n=1)))
with patch.object(q, "split_qid", return_value=(st_, st_.e["key"])), patch.object(q, "event"), \
        contextlib.redirect_stdout(io.StringIO()):
    for fault in (q.WORKFLOW_NEED, "bogus"):
        q.cmd_finished(argparse.Namespace(qid="fleet:" + st_.e["key"], session="sess-run", outcome="stopped", gate="G11",
                                          pr="", head="", heads="", job_id=None, lease_n=None, line="", fault=fault), None)
ok([o.get("fault") for o in st_.ops] == [q.WORKFLOW_NEED, None],
   "`finished --fault` carries a known fault into the op, and no other word (%s)" % [o.get("fault") for o in st_.ops])

print("  finish-evidence-redo S5: a landing that names its evidence is held for no preparation, by any judge")
ev_t = own(T / "ev-pin")
shutil.rmtree(ev_t, ignore_errors=True)
ev_t.mkdir()
EV, ev_br, ev_k = "e" * 40, branch("evpin"), "r--evpin"
EV_WHY = "the prepared brief's evidence is on this host"


def _ev(*a, at="r"):
    return subprocess.run(["git", "-C", str(ev_t / at), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, check=True).stdout.strip()


subprocess.run(["git", "init", "-q", "-b", "main", str(ev_t / "r")], check=True)
(ev_t / "r/a").write_text("1\n")
_ev("add", ".")
_ev("commit", "-qm", "base")
_ev("checkout", "-qb", ev_br)
_ev("commit", "-q", "--allow-empty", "-m", "work")
subprocess.run(["git", "clone", "-q", "--bare", str(ev_t / "r"), str(ev_t / "o.git")], check=True)
_ev("remote", "add", "origin", str(ev_t / "o.git"))
_ev("fetch", "-q", "origin")
ev_tip, ev_repo = _ev("rev-parse", "HEAD"), q.repo_word(ev_t / "r")
ev_c = ev_t / "r/.git/claude"
ev_c.mkdir()
ev_rec = {"branch": ev_br, "tip": ev_tip, "intent_ref": "4" * 40}
(ev_c / "landing-ready.json").write_text(json.dumps(ev_rec))
(ev_c / "build-review.json").write_text(json.dumps({"branch": ev_br, "ended": 1, "outcome": "clean", "preparation": ev_rec}))


def ev_job(named=True, by="handed", tip=ev_tip, i="ev1", **kw):
    rights = dict({"by": by, "rule": "C", "from": "laptop", "origin_has_tip": True}, **({"evidence": EV} if named else {}))
    return finish_job("evpin", id=i, key=ev_k, repo=ev_repo, branch=ev_br, tip=tip, finish=rights, **kw)


def ev_freed(e):
    with patch.object(q, "event"), patch.object(q, "card"), patch.object(q, "laptop_prefer", return_value="laptop"):
        return q.free_fields(e, ev_repo, "laptop", 5, "fleet:" + ev_k)


def ev_landed(named, **pin):
    meta = dict({"host": "", "pin_kind": "", "pinned_why": "", "prefer": "laptop"}, **pin)
    with patch.object(q, "eligibility", return_value=None), patch.object(q, "doc_priority", return_value=None), \
            patch.object(q, "event"), patch.object(q, "card"):
        return q.land_meta(argparse.Namespace(name="fleet"), ev_k, ev_job(named), meta, "laptop", [], named)[0]


def ev_why():
    """[(an entry that names none, the same one named)]: why the run's end holds it here, and why the lander's put does."""
    return [[str(f(n).get("pinned_why") or "-") for n in (False, True)] for f in (lambda n: ev_freed(ev_job(n)), ev_landed)]


why_ = ev_why()
ok(all(a.startswith("its brief is restorable only here") and b == "-" for a, b in why_),
   "prepared and clean: main's entry is held, the named one free (%s)" % why_)
(ev_t / "r/a").write_text("dirty\n")
why_ = ev_why()
ok(all(b == q.UNCOMMITTED_HERE for _, b in why_), "  uncommitted work holds a named one too, by its own reason (%s)" % why_)
(ev_t / "r/a").write_text("1\n")
f_ = ev_freed(ev_job(host="laptop", pinned_why=q.UNCOMMITTED_HERE))
ok((f_["host"], f_["pinned_why"]) == ("", None), "  its work gone, that pin is let go (%s)" % f_)
ok(ev_freed(ev_job(False, host="laptop", pinned_why=EV_WHY))["host"] == "laptop", "  an entry queued before names none, and keeps its pin")
_ev("commit", "-q", "--allow-empty", "-m", "the brief, written back at an end")
why_ = ev_why()
ok(all(b.startswith("commits origin lacks") for _, b in why_), "an end that wrote the brief back: its next start is here (%s)" % why_)
_ev("reset", "-q", "--hard", ev_tip)
os.rename(ev_t / "o.git", ev_t / "gone")
why_ = ev_why()
ok(all(b.startswith("origin did not answer") for _, b in why_), "  origin silent: held until it answers (%s)" % why_)
os.rename(ev_t / "gone", ev_t / "o.git")
_ev("update-ref", "refs/heads/" + ev_br, _ev("commit-tree", "-p", "main", "-m", "rewritten", "main^{tree}", at="o.git"), at="o.git")
f_ = ev_freed(ev_job())
said_ = str(q.claimable(ev_job(**f_), "laptop", now))
ok(f_["host"] == "laptop" and f_["pinned_why"].startswith("diverged work:") and "diverged" in said_,
   "  origin's branch rewritten: diverged work, which holds the start here too (%s; %s)" % (f_.get("pinned_why"), said_))
_ev("update-ref", "refs/heads/" + ev_br, ev_tip, at="o.git")

ASK_WHY = "a mode ask launch is judged by this host's plans"   # a ladder's pin, as --finish-spec hands it to the settle
f_ = ev_landed(False, host="laptop", prefer="", pinned_why=ASK_WHY)
ladder_ = {x: f_[x] for x in ("host", "pin_kind", "pin_why")}
f_ = ev_landed(True, host="laptop", prefer="", pinned_why="answers wait in its worktree here")
ok((f_["host"], f_.get("pin_kind") or "", f_.get("pinned_why")) == ("laptop", "", "answers wait in its worktree here"),
   "the lander's put of a named landing keeps its pin a held one, which a sweep may lift (%s)" % f_)
for named, why, pin, want in ((True, q.UNCOMMITTED_HERE, {}, ""), (True, EV_WHY, {}, ""), (False, EV_WHY, {}, "laptop"),
                              (False, None, ladder_, "laptop")):   # a whole sweep
    reset()
    now = q.now()
    e_ = ev_job(named, **dict({"host": "laptop", "pinned_why": why, "queued_at": now, "put_at": now}, **pin))
    fleet().do([{"op": "put", "key": ev_k, "entry": e_, "at": now}], "put")
    rc, out, err = cli("sweep", *CTX)
    got = entry(ev_k) or {}
    ok((got.get("host"), got.get("state"), (got.get("finish") or {}).get("evidence")) == (want, "queued", EV if named else None),
       "a sweep over %s held for %r: %s (%s %s)" % ("a named landing" if named else "main's", (why or pin["pin_why"])[:24], "kept" if want else "let go", got.get("host"), err[-200:]))

print("  what a put over a named landing leaves of its name and its pin (probe_roads.py)")
TYPED = {"host": "laptop", "pin_kind": "typed", "pin_why": EV_WHY}
for what, cur, new, want in (
        ("a sweep's, the same tip", ev_job(), ev_job(False, "sweep", i="ev2"), (EV, "", False)),
        ("a person's, the same tip", ev_job(), ev_job(False, "typed", i="ev2"), (None, "", False)),
        ("a sweep's, a new tip", ev_job(), ev_job(False, "sweep", SHA, "ev2"), (None, "", False)),
        ("a person's, over one held here", ev_job(host="laptop", pinned_why=q.UNCOMMITTED_HERE), ev_job(False, "typed", i="ev2"), (None, "laptop", False)),
        ("the same session's, named, over its own typed pin (L6)", ev_job(False, **TYPED), ev_job(tip=SHA, i="ev2"), (EV, "laptop", True))):
    E = {ev_k: copy.deepcopy(cur)}
    r = apply(E, {"op": "put", "key": ev_k, "entry": new, "at": 400, "person": new["finish"]["by"] == "typed"})
    e = E[ev_k]
    ok((e["finish"].get("evidence"), e.get("host") or "", e.get("pin_kind") == "typed") == want, "%s: %s %s" % (what, r, want))
chain_pin = q.LANDER_HOLD_PIN + ", this host's lander.json)"
ok(q.died_unpin(ev_job(False, "chain", **dict(TYPED, pin_why=chain_pin)))
   and not q.died_unpin(ev_job(False, "chain", **dict(TYPED, pin_why=EV_WHY + "; " + chain_pin))),
   "a run that died lets go of the chain hold's pin alone, never of one its evidence leads")
# finish_bad as code before S3 has it: the one list of a finish's words without this one
old_fn = ast.unparse(next(n for n in ast.parse(Path(QB).read_text()).body if isinstance(n, ast.FunctionDef) and n.name == "finish_bad"))
old_ = dict(vars(q))
exec(old_fn.replace("'evidence', ", "", 1), old_)
resumed = q.resume_copy(dict(ev_job(), state=q.PARKED), {"copy_id": "c", "key": ev_k, "at": 5, "from": "laptop", "tip": SHA})
ok(resumed["finish"].get("evidence") == EV and not old_["finish_bad"](ev_job(False))
   and all(old_["finish_bad"](e) and not q.finish_bad(e) for e in (ev_job(), resumed)),
   "code that does not know the word refuses the entry and its resume, and no other (%s)" % old_["finish_bad"](resumed))

print("  work-sizing S11: the build a finish lands, by its job and its commit, never by the branch's name")
W1, W2 = ({"version": 1, "original_id": c * 24, "bundle_id": c * 24, "kind": "step", "members": ["docs/x.md#S1"]} for c in "12")
E, k = claimed("wk1", work=W1)
settle(E, k, outcome="built", proof={"tip": SHA, "tip_on_origin": True}, finish={"by": "handed", "rule": "C"})
ok((E[k]["kind"], E[k].get("work"), q.finish_bad(E[k])) == ("finish", W1, None), "a build handed on in the same write keeps it: %s" % E[k]["kind"])
LAND = {"state": "ended", "outcome": "launched", "work": W1}
for what, cur, new, want in (
        ("a stopped landing, reworked", {"state": q.PARKED, "outcome": "stopped", "work": W1}, {"tip": "b" * 40}, W1),
        ("a cancelled one's own commit", dict(LAND, outcome="cancelled"), {}, W1),
        ("a landed one, the branch reused", LAND, {"tip": "b" * 40}, None),
        ("a cancelled one, the branch reused", dict(LAND, outcome="cancelled"), {"tip": "b" * 40}, None),
        ("a landed one, sent again by the lander", LAND, {"tip": "b" * 40, "finish": {"by": "lander", "rule": "C"}}, W1),
        ("a landed one, another build handed", LAND, {"tip": "b" * 40, "work": W2}, W2)):
    E = {"repo--wk2": finish_job("wk2", **cur)}
    r = apply(E, {"op": "put", "key": "repo--wk2", "entry": finish_job("wk2", id="wk2-b", **new), "at": 400, "person": True})
    ok(E["repo--wk2"]["id"] == "wk2-b" and E["repo--wk2"].get("work") == want, "%s: %s %s" % (what, r, (E["repo--wk2"].get("work") or {}).get("original_id")))
# work taken by the branch's name alone goes on with the commits its job is known by, for the start to judge
Tb, Tc, Td = ("bcd"[i] * 40 for i in range(3))
STOPPED = {"state": q.PARKED, "outcome": "stopped", "work": W1, "ran_tip": Tb, "head": Tc}
for what, cur, new, want in (
        ("reworked past every commit it is known by", STOPPED, {"tip": Td}, sorted([SHA, Tb, Tc])), ("at a head its landing readied", STOPPED, {"tip": Tc}, None),
        ("handed with its own work", STOPPED, {"tip": Td, "work": W1}, None), ("taken twice", dict(STOPPED, work_tips=[Tb]), {}, [Tb]),
        ("cancelled, at the head it readied", dict(STOPPED, state="ended", outcome="cancelled"), {"tip": Tc}, None)):
    E = {"repo--wk3": finish_job("wk3", **cur)}
    apply(E, {"op": "put", "key": "repo--wk3", "entry": finish_job("wk3", id="wk3-b", **new), "at": 400, "person": True})
    e = E["repo--wk3"]
    ok((e["id"], e.get("work"), e.get("work_tips"), q.finish_bad(e)) == ("wk3-b", W1, want, None), "%s: %s" % (what, e.get("work_tips")))
ok(q.resume_copy(dict(finish_job("wk3", **STOPPED), work_tips=[Tb]), {"copy_id": "c", "key": "repo--wk3", "at": 5, "from": "laptop", "tip": Td}).get("work_tips") == [Tb]
   and "work_tips" in q.REPUT_FIELDS, "a resume and a re-put carry them with the work")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

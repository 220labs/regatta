#!/usr/bin/env python3
"""S2 of docs/queue-root-cause-2026-12-15.md, the queue's half: `dispatch-queue tug pass`, a scope's pass lease and its
entries, and `tug moves`, the moves log of the store they live in, on two scratch queue refs (the fleet's and a
confidential scope's own).

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_tug_pass.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_tug_pass", QB)
tp = q.tugpublish()
URL, OWN = str(T / "queue.git"), str(T / "tug-own.git")
HIDDEN = "harbour-nine"
HEX = common.scope_marker(HIDDEN)[len(common.SCOPE_MARK):]
PERIOD = 600
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    assert str(Path(p).resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return Path(p)


def git(*args, **kw):
    return subprocess.run(["git"] + list(args), capture_output=True, text=True, stdin=subprocess.DEVNULL, **kw)


now = q.now()
own(OWN)
git("init", "-q", "--bare", OWN)
nine = own(T / "tug-nine")
git("init", "-q", str(nine))
git("-C", str(nine), "remote", "add", "origin", OWN)
reg = own(T / "tug-pass-repos.json")
reg.write_text(json.dumps({"repos": {}, "scopes": {
    "shop": {"repos": [str(T / "shop")]}, "dock": {"repos": [str(T / "dock")]},
    HIDDEN: {"repos": [str(nine)], "queue_repo": str(nine), "berths": ["laptop", "buildbox"], "confidential": True}}}))
os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now), CLAUDE_REPOS_JSON=str(reg))


def fresh():
    q._FRESH.clear()
    q._DOWN.clear()


def reset(protocol=q.QUEUE_PROTOCOL):
    for url in (URL, OWN):
        for ref in (q.REF, q.HOSTS_REF):
            git("--git-dir=" + url, "update-ref", "-d", ref)
    shutil.rmtree(own(q.qdir()), ignore_errors=True)
    fresh()
    for h, p in (("laptop", q.QUEUE_PROTOCOL), ("buildbox", protocol)):
        q.Hosts(URL).put(h, {"host": h, "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [],
                             "protocol": p}, refresh=True)


def run(*args, host="laptop", at=None):
    fresh()
    out, err = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, {"DISPATCH_HOST": host, "DISPATCH_QUEUE_NOW": str(at or now)}), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = q.main(["tug"] + [str(x) for x in args])
    return rc, out.getvalue(), err.getvalue()


def a_pass(scope="shop", *more, host="laptop", at=None):
    rc, out, err = run("pass", "--project", scope, "--period", PERIOD, *more, host=host, at=at)
    return rc, json.loads(out) if rc == 0 else {}, err


def tip(url=URL):
    return git("--git-dir=" + url, "rev-parse", "-q", "--verify", q.REF).stdout.strip()


def lease(word="shop", url=URL):
    return (json.loads(git("--git-dir=" + url, "show", "%s:%s" % (q.REF, tp.FILE)).stdout or "{}").get("passes") or {}).get(word)


def put(topic, repo, store=None, **kw):
    fresh()
    (store or q.Fleet(URL)).do([{"op": "put", "key": "repo--" + topic, "entry": dict({
        "id": topic, "branch": "claude/laptop/2026-12-24-" + topic, "repo": str(repo), "state": "queued", "from": "laptop",
        "put_at": now}, **kw)}], "put " + topic)


print("  the pass lease: any berth takes it, one at a time, and a silent holder loses it in two periods")
reset()
put("m1", T / "shop")
put("m2", T / "dock")
rc, d, err = a_pass()
first = lease() or {}
ok(rc == 0 and first == {"host": "laptop", "at": now, "until": now + 2 * PERIOD, "gen": first.get("gen")} and len(first["gen"]) == 32,
   "the first pass takes it, under a name of its own and no right to act (%d %s %s)" % (rc, first, err))
ok([e["id"] for e in d.get("entries", [])] == ["m1"] and d["at"] == now and d["word"] == "shop", "and prints that scope's entries alone")
before = tip()
rc, _, err = a_pass(host="buildbox", at=now + PERIOD)
ok(rc == q.TUG_PASS_HELD and "laptop" in err and tip() == before, "another host is told who holds it, exit 5, and writes nothing")
ok(a_pass(at=now + PERIOD)[0] == 0 and lease()["until"] == now + 3 * PERIOD and lease()["gen"] != first["gen"], "the holder renews it, as another pass")
ok(a_pass(host="buildbox", at=now + 3 * PERIOD - 1)[0] == 5 and a_pass(host="buildbox", at=now + 3 * PERIOD)[0] == 0
   and lease()["host"] == "buildbox", "two silent periods after its last pass another host takes it")
ok(a_pass("dock")[0] == 0 and lease()["host"] == "buildbox" and lease("dock")["host"] == "laptop", "each scope has its own")
put("m3", T / "shop")
ok(lease()["host"] == "buildbox", "an ordinary put keeps it")
before = tip()
ok(a_pass("shop", "--dry-run")[0] == 0 and tip() == before, "--dry-run reads with another's lease standing, and takes none")
for row in ("x", {"host": 3}, {"host": "gone", "until": "x"}, {"host": "gone", "until": now + 10 ** 6}):
    q.tug_change(q.Fleet(URL), lambda doc, row=row: dict(doc, passes={"shop": row}), "a torn lease")
    ok(a_pass()[0] == 0 and lease()["host"] == "laptop", "a row that does not hold, %s, is taken over" % json.dumps(row))
q.tug_change(q.Fleet(URL), lambda doc: dict(doc, passes=[1]), "a torn table")
ok(tp.parse(git("--git-dir=" + URL, "show", "%s:%s" % (q.REF, tp.FILE)).stdout.encode()).get("scopes", {}) == {} and a_pass()[0] == 0,
   "a table that does not read stops no receipt's reader, and no pass")
reset(protocol=q.TUG_PROTOCOL - 1)
put("m1", T / "shop")
before = tip()
rc, _, err = a_pass()
ok(rc == 2 and "buildbox (protocol" in err and tip() == before, "a live host whose writes would drop it: refused, nothing written (%s)" % err.strip()[-90:])
ok(run("pass", "--project", "shop", "--period", 5)[0] == 2 and run("pass", "--project", "nosuch", "--period", PERIOD)[0] == 2,
   "a period no job runs at, and a scope the registry lacks: refused")
with patch.object(q, "tug_change", lambda *a: (_ for _ in ()).throw(tp.Held("the queue ref kept moving under 8 tries"))):
    reset()
    put("m1", T / "shop")
    ok(a_pass()[0] == 4, "a ref too busy to write is could-not-tell, never not-for-this-host")

print("  what a pass says of an entry")
reset()
put("held", T / "shop", not_before=now + 999)
put("gone", T / "shop", state="parked", park={"code": "ask", "cls": "person", "wake": "answer", "at": now - 50, "reason": "r"})
put("bad", T / "shop", state="parked", park={"code": "zzz", "cls": "job", "at": now - 50, "reason": "r"})
rows = {e["id"]: e for e in a_pass()[1]["entries"]}
ok(rows["held"]["not_before"] == now + 999 and "park" not in rows["held"] and rows["held"]["repo"] == "shop", "a queued one: its times, its repo's name")
ok({f: rows["gone"]["park"][f] for f in ("row", "wake", "actor", "at")} == {"row": "ask", "wake": "answer", "actor": "owner", "at": now - 50} and rows["bad"]["park"]["row"] == "unclassified",
   "a parked one: its row in holdcode's table, `unclassified` where none names it")

put("split", T / "shop", pinned_why="diverged work: two tips")
put("drawn", T / "shop", redraw_owed="gpt-big")
put("plain", T / "shop")
put("stray", T / "nobodys")
put("over", T / "shop", state="ended", outcome="cancelled", kind="finish")
with patch.object(q, "listed_hold", lambda *a, **k: "this host's start floor"):
    d = a_pass()[1]
rows = {e["id"]: e for e in d["entries"]}
ok((rows["split"]["barred"], rows["drawn"]["barred"], rows["held"]["barred"]) == ("diverged", "redraw", None), "one no host may claim says why")
ok("over" not in rows and "stray" not in rows and d["no_scope"] == 1, "a cancelled tombstone is no step, and an entry of no scope is counted")
ok(rows["plain"]["held"] == [] and rows["plain"]["held_here"] == ["start_hold"], "this host's own floor holds one here alone (%s)" % rows["plain"]["held_here"])
with patch.object(q, "_stored_wip_hold", lambda e: "x"), patch.object(q, "wip_limit_hold", lambda e: None), \
        patch.object(q, "entry_wip_step", lambda e: False):
    ok(q.wip_clear_op("repo--held", {"id": "held", "wip_hold": "x"})["fields"] == {"wip_hold": None, "wip_clear_at": now},
       "the sweep that lifts an open-PR hold stamps when")

WIP = "wip-limit: 9 open PRs of 5"
print("  the clock and the holds of what a pass reads")
real_fetch = q.Fleet.fetch


def slow_fetch(self, *a, **kw):
    """A fetch that takes 7 s."""
    got = real_fetch(self, *a, **kw)
    os.environ["DISPATCH_QUEUE_NOW"] = str(int(os.environ["DISPATCH_QUEUE_NOW"]) + 7)
    return got


with patch.object(q.Fleet, "fetch", slow_fetch):
    ok(a_pass("shop", "--dry-run")[1]["at"] == now + 7, "`at` is when the read came back, so a put it holds is no later move")
e = {"id": "b", "kind": "build", "branch": "b", "repo": str(T / "shop"), "state": "queued", "put_at": now - 5 * 3600, "wip_hold": WIP}
with patch.object(q, "is_wip_hold", lambda why: why == WIP):
    ok(q.tug_entry(None, "repo--b", e, {})["held"] == ["wip_hold"] and q.tug_entry(None, "repo--b", dict(e, wip_hold=None), {})["held"] == [],
       "a stored open-PR hold holds until the sweep drops it and stamps when, whatever this host counts")
low = dict(e, wip_hold=None, kind="finish", priority="low", queued_at=now - 3 * 3600)
ok(q.tug_entry(None, "repo--b", dict(low, priority_from="build"), {})["floor_clear_at"] == now - 3600, "a carried low landing says when its age passed the floor")
ok([q.floor_lapsed_at(x) for x in (low, dict(low, priority_from="build", queued_at=now - 60), dict(low, priority_from="build", priority="high"),
                                   dict(low, priority_from="build", kind="build"))] == [None] * 4,
   "a typed low, a young one, one over the floor and a build say none")

print("  when a step came back to the queue, by each road the reducer has")
OLD, WAKE = now - 30 * 3600, now - 600


def back(op, **kw):
    """What `tug pass` says of an entry put 30 h ago that OP moved ten minutes ago."""
    e = dict({"id": "b", "job_id": "jb", "branch": "claude/laptop/2026-12-24-b", "repo": str(T / "shop"), "state": "queued",
              "from": "laptop", "put_at": OLD, "lease_n": 1}, **kw)
    entries = {"repo--b": e}
    op = op(e) if callable(op) else dict({"key": "repo--b", "at": WAKE, "host": "laptop"}, **op)
    moved = q.apply_op(entries, op)
    return moved, entries["repo--b"]


CLAIM = dict(claimed_by="laptop", claimed_at=OLD)
RUN = dict(CLAIM, state="running", session="s", running_on="laptop", started=OLD)
for name, op, kw in (
        ("a machine's unpark", {"op": "unpark", "id": "b", "by": "sweep", "wake": "ci", "why": "its CI is green"},
         dict(state="parked", park={"code": "ci", "cls": "job", "wake": "ci", "at": OLD})),
        ("a freed reservation", {"op": "expire-reservation", "id": "b", "cond": {"id": "b"}}, dict(CLAIM, state="claimed", running_on="laptop")),
        ("a run that was cut", lambda e: q.settle_op("repo--b", e, {"id": "b"}, "failed", "unfinished", "cut", "why", at=WAKE, fields={}), RUN),
        ("a run that died", lambda e: q.settle_op("repo--b", e, {"id": "b"}, "died", "host", "died", "why", at=WAKE, fields={}), RUN)):
    moved, e = back(op, **kw)
    ok(e["state"] == "queued" and e.get("queued_since") == WAKE, "%s stamps when (%s, %s)" % (name, moved, e.get("queued_since")))
moved, e = back({"op": "set", "fields": {"topic": "x"}, "cond": {"id": "b"}})
ok(moved[0] and "queued_since" not in e, "a write that leaves a queued entry queued stamps nothing (%s)" % (moved,))
for was, to, stamped in (("low", "high", True), ("normal", "force", False)):
    moved, e = back({"op": "set", "fields": {"priority": to}, "cond": {"id": "b"}}, kind="finish", priority=was)
    ok(moved[0] and (e.get("queued_since") == WAKE) is stamped, "a landing raised from %s: %s" % (was, "the floor lifts, stamped" if stamped else "no floor held it"))
moved, e = back({"op": "set", "fields": {"priority": "high"}, "cond": {"id": "b"}}, priority="low")
ok(moved[0] and "queued_since" not in e, "a raised build had no floor over it")
ok({"queued_since", "redrawn_at"} <= set(q.TUG_FIELDS), "and a pass prints both that and an arm's re-draw")

print("  which parks an answer wakes")
for words, wake in (("open for the owner: docs/x.md D3", "answer"), ("its last reply stops for a yes on the plan", None),
                    ("the owner stopped this branch at its build review's cap park", None)):
    e = {"id": "b", "kind": "build", "branch": "b", "repo": str(T / "shop"), "state": "parked", "put_at": OLD,
         "park": {"code": "ask", "cls": "person", "wake": "answer", "at": WAKE, "reason": words, "why": words}}
    got = q.tug_entry(None, "repo--b", e, {})["park"]
    ok(got["row"] == "ask" and got["wake"] == wake, "'%s': %s" % (words, "its answer" if wake else "a person's put, no answer"))

print("  a confidential scope's own store")
rc, _, err = a_pass(HIDDEN)
own_store = q.shared_store(HIDDEN)[0]
ok(rc == 0 and lease(HEX, OWN)["host"] == "laptop" and lease(HEX) is None, "its lease stands on its own ref, under its word (%d %s)" % (rc, err.strip()))
put("n1", nine, own_store)
rc, d, _ = a_pass(HIDDEN)
ok([e["id"] for e in d["entries"]] == ["n1"] and d["word"] == HEX, "and its entries are its store's")
fleet_ref = git("--git-dir=" + URL, "grep", "-l", HIDDEN, q.REF)
ok(not fleet_ref.stdout and HIDDEN not in json.dumps(lease(HEX, OWN)), "the fleet's ref never names it")
before = tip(OWN)
rc, _, err = a_pass(HIDDEN, host="node-a")
ok(rc == 2 and "no berth" in err and HIDDEN not in err and tip(OWN) == before, "a host that is no berth of it: refused, unnamed (%s)" % err.strip())

print("  the moves log of the store the scope's entries live in")
rc, out, _ = run("moves", "--project", HIDDEN, "--since", now - 9 * 86400)
got = json.loads(out)
ok(rc == 0 and {r.get("id") for r in got["rows"]} == {"n1"} and got["torn"] == 0 and got["to"] == now and got["from"] == now - 9 * 86400,
   "its own store's lines, never the fleet's, whole from the time asked")
got = json.loads(run("moves", "--project", "shop")[1])
ok(got["from"] == q.audit_floor(now) and "n1" not in {r.get("id") for r in got["rows"]},
   "with no time asked, whole from the first day every host still keeps")
with patch.object(q, "moves_rows", lambda data, real=q.moves_rows: real(data)[1:]):
    ok(json.loads(run("moves", "--project", "shop")[1])["torn"] > 0, "a line that does not read is counted, not dropped in silence")
git("--git-dir=" + URL, "update-ref", "-d", q.REF)
Path(URL).rename(own(T / "queue-away.git"))
try:
    ok(run("moves", "--project", "shop")[0] == 4 and a_pass()[0] == 4, "a home that does not answer: could not tell, never the last fetch")
finally:
    own(T / "queue-away.git").rename(URL)
reg.unlink()
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

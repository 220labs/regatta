#!/usr/bin/env python3
"""S45 of docs/queue-root-cause-2026-12-15.md: one mover per PR — Pass.claim / still / release,
expiry and pending-effect handover, hold and r5-21 queued fix exclusion, sweep cond races,
S5 first-put preservation, incumbent action-time CAS exclusion, and dispatch-queue tug claims.

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_tug_claim.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import atexit
import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch as _patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_tug_claim", QB)
tl, tp = common.load_source("dq_tugland_s45", str(Path(QB).with_name("tugland.py"))), q.tugpublish()
atexit.register(lambda: [(CONFIG / "wharf-runs" / k).unlink() for k in ("tug-live", "tug-s1", "tug-s2") if (CONFIG / "wharf-runs" / k).exists()])
URL, OWN, CONFIG = str(T / "queue.git"), str(T / "tug-claim-own.git"), Path(os.environ["REGATTA_CONFIG"])
HIDDEN, PERIOD, HEAD, now = "harbour-ten", 600, "a" * 40, q.now()
HEX = common.scope_marker(HIDDEN)[len(common.SCOPE_MARK):]
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    assert str(Path(p).resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return Path(p)


def git(*args):
    return subprocess.run(["git"] + list(args), capture_output=True, text=True, stdin=subprocess.DEVNULL)


git("init", "-q", "--bare", str(own(OWN)))
ten = own(T / "tug-claim-ten")
git("init", "-q", str(ten))
git("-C", str(ten), "remote", "add", "origin", OWN)
reg = own(T / "tug-claim-repos.json")
SCOPES = {"shop": {"repos": [str(T / "shop")]}, "dock": {"repos": [str(T / "dock")]},
          HIDDEN: {"repos": [str(ten)], "queue_repo": str(ten), "berths": ["laptop", "buildbox"], "confidential": True}}
os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now), CLAUDE_REPOS_JSON=str(reg))


def fresh():
    q._FRESH.clear()
    q._DOWN.clear()


def key(name, text):
    (CONFIG / "wharf-runs").mkdir(exist_ok=True)
    (CONFIG / "wharf-runs" / name).write_text(text)


def store(scope="shop"):
    fresh()
    return q.tug_store(json.loads(reg.read_text()), scope)[1]


def doc(scope="shop"):
    s = store(scope)
    s.read(s.fetch())
    return q.tug_doc(s)


def turn(change, scope="shop"):
    q.tug_change(store(scope), change, "fixture")


def lease(gen="g1", word="shop", live=True, at=now, scope="shop"):
    turn(lambda d: tp.take_pass(d, word, q.host_name(), at, PERIOD, gen, live), scope)


def arm(row, word="shop", scope="shop"):
    turn(lambda d: tp.put(d, word, "armed", row), scope)


def entry(topic="x", scope="shop"):
    s = store(scope)
    return s.read(s.fetch()).get("repo--" + topic)


def put(topic="x", repo=T / "shop", scope="shop", **kw):
    s = store(scope)
    e = dict({"id": topic, "job_id": "j-" + topic, "step": 2, "branch": "claude/laptop/2026-12-24-" + topic, "repo": str(repo), "from": "laptop",
              "put_at": now, "lease_n": 1, "kind": "finish", "tip": HEAD, "actor": "person", "queued_since": now - 9,
              "finish": {"by": "handed", "rule": "B"}, "state": "landing", "head": HEAD, "pr": 7, "launched_at": now - 60}, **kw)
    base = s.fetch()
    entries = s.read(base)
    entries["repo--" + topic] = e
    assert s.push(s.write(entries, "fixture"), base)[0] == "ok"


def host_row(h, protocol=q.QUEUE_PROTOCOL):
    q.Hosts(URL).put(h, {"host": h, "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "protocol": protocol}, refresh=True)


START = {}


def reset():
    reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
    for url in (URL, OWN):
        for ref in (q.REF, q.HOSTS_REF):
            git("--git-dir=" + url, "update-ref", "-d", ref)
    shutil.rmtree(own(q.qdir()), ignore_errors=True)
    fresh()
    key("tug-live", "shop:on\ndock:on\n%s:on\n" % HEX)
    if START:
        for ref, sha in START.items():
            assert git("--git-dir=" + URL, "update-ref", ref, sha).returncode == 0
        return
    host_row("laptop"), host_row("buildbox")
    put()
    lease()
    arm({"rollout": now - 99, "trial": "t1"})
    START.update({ref: git("--git-dir=" + URL, "rev-parse", "--verify", ref).stdout.strip() for ref in (q.REF, q.HOSTS_REF)})


print("  S45: Pass.claim / Pass.still / Pass.release, two hosts, expiry, pending effect, and rollback")
reset()
for bad_p in (0, 30, 99999):
    try:
        tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=bad_p, clock=lambda: now)
        ok(False, "bad period %d: accepted" % bad_p)
    except tp.Held as x:
        ok("period" in str(x), "bad period %d: Pass refused (%s)" % (bad_p, x))

for why, kw in (("queued", {"state": "queued"}), ("parked", {"state": "parked", "park": {"code": "ci"}}),
                ("done", {"state": "done"}), ("build", {"kind": "build"})):
    reset()
    put(**kw)
    p = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
    got = p.claim(p.look("repo--x"))
    ok(got.state == "refused" and not entry().get("tug"), "non-landing entry (%s): Pass.claim refused (%s)" % (why, got.said))

reset()
clock_t = [now]
p = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, deadline=now + 300, clock=lambda: clock_t[0])
c1 = p.claim(p.look("repo--x"))
tug1 = entry().get("tug") or {}
ok(c1.state == "written" and tug1.get("by") == "laptop" and tug1.get("gen") == "g1"
   and tug1.get("at") == now and tug1.get("until") == now + 2 * PERIOD and len(tug1.get("token", "")) >= 16,
   "Pass.claim writes {by, gen, token, at, until=at+2*period} (%s)" % c1.said)
pr_ok = {"number": 7, "state": "open", "draft": False, "head": {"sha": HEAD}, "labels": []}
fresh_seen, why = p.still(c1.seen, pr=pr_ok, min_left=60)
ok(fresh_seen is not None and why is None, "Pass.still ok on live claim and clean open PR (%s)" % why)
ok(p.still(c1.seen, pr=pr_ok, min_left=400)[0] is None, "Pass.still refuses when remaining time < min_left")
for why_pr, bad_pr in (
        ("closed", dict(pr_ok, state="closed")), ("draft", dict(pr_ok, draft=True)),
        ("moved head", dict(pr_ok, head={"sha": "b" * 40})), ("wrong pr", dict(pr_ok, number=8)),
        ("hold label", dict(pr_ok, labels=[{"name": "hold"}])),
        ("lander-hold default", dict(pr_ok, labels=[{"name": "lander-hold"}]))):
    ok(p.still(c1.seen, pr=bad_pr)[0] is None, "Pass.still refuses %s" % why_pr)
ok(p.still(c1.seen, pr=dict(pr_ok, labels=[{"name": "lander-hold"}]), allow_hold=True)[0] is not None,
   "Pass.still allows lander-hold when allow_hold=True")

# uncertain retry on Pass.claim and Pass.release reuses Pass.last_op without constructing a fresh op
reset()
p_u = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
s_u = p_u.look("repo--x")
p_u.s.push = lambda *a, **k: ("down", "cut")
u1 = p_u.claim(s_u)
c_op = p_u.last_op
ok(u1.state == "uncertain" and isinstance(c_op, dict) and c_op.get("op_id"), "Pass.claim lost push: uncertain with last_op")
p_u2 = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
u2 = p_u2.claim(s_u, op=c_op)
ok(u2.state == "written" and entry()["tug"]["token"] == c_op["fields"]["tug"]["token"],
   "Pass.claim retry with same last_op: written once")
p_u2.s.push = lambda *a, **k: ("down", "cut")
ru1 = p_u2.release(u2.seen)
r_op = p_u2.last_op
ok(ru1.state == "uncertain" and isinstance(r_op, dict) and r_op.get("op_id"), "Pass.release lost push: uncertain with last_op")
p_u3 = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
ru2 = p_u3.release(u2.seen, op=r_op)
ok(ru2.state == "written" and not entry().get("tug"), "Pass.release retry with same last_op: released once")

# two hosts, expiry handover, and late host A refused
reset()
clock_t = [now]
pa = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: clock_t[0])
ca = pa.claim(pa.look("repo--x"))
ok(ca.state == "written", "host A claims repo--x")
# pass lease expires at now + 2*PERIOD? No: check pass lease window — move past pass expiry by setting host A's pass earlier
turn(lambda d: dict(d, passes={"shop": dict(d["passes"]["shop"], at=now - 2 * PERIOD, until=now - 1)}))
os.environ["DISPATCH_HOST"] = "buildbox"
lease("g2", "shop", True, now)
pb = tl.Pass(q, "shop", "g2", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: clock_t[0])
cb_early = pb.claim(pb.look("repo--x"))
ok(cb_early.state == "refused" and entry()["tug"]["by"] == "laptop", "host B blocked while host A claim is live (%s)" % cb_early.said)
clock_t[0] = now + 2 * PERIOD + 5
os.environ["DISPATCH_QUEUE_NOW"] = str(clock_t[0])
lease("g2", "shop", True, clock_t[0])
pb2 = tl.Pass(q, "shop", "g2", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: clock_t[0])
cb_after = pb2.claim(pb2.look("repo--x"))
ok(cb_after.state == "written" and entry()["tug"]["by"] == "buildbox", "past 2*period host B takes over (%s)" % cb_after.said)
os.environ["DISPATCH_HOST"] = "laptop"
ok(pa.still(ca.seen, pr=pr_ok)[0] is None, "host A late still refused after handover")
ra_late = pa.release(ca.seen)
ok(ra_late.state == "refused" and entry()["tug"]["by"] == "buildbox", "host A late release refused: host B claim intact")
os.environ["DISPATCH_QUEUE_NOW"] = str(now)

# pending_effect survives expiry until reconciled
reset()
clock_t = [now]
pa = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: clock_t[0])
ca = pa.claim(pa.look("repo--x"))
pe = pa.write(ca.seen, {"op": "set", "fields": {"note": "eff"}}, "pending effect", {"effect": {"op": "merge", "at": now}})
ok(pe.state == "written" and tl.pending_effect(pe.seen.receipt), "pending effect recorded in receipt")
ok(pa.still(pe.seen, pr=pr_ok)[0] is None and pa.still(pe.seen, pr=pr_ok, allow_effect=True)[0] is not None,
   "Pass.still refuses pending effect unless allow_effect=True")
clock_t[0] = now + 3 * PERIOD
os.environ["DISPATCH_QUEUE_NOW"] = str(clock_t[0])
lease("g1", "shop", True, clock_t[0])
pa_late = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: clock_t[0])
ok(tl.held(entry(), clock_t[0], doc()), "expired claim with pending effect is still held()")
ok(pa_late.claim(pa_late.look("repo--x")).state == "refused", "ordinary Pass.claim refuses unresolved pending effect")
ok(pa_late.claim(pa_late.look("repo--x"), for_effect=True).state == "written", "Pass.claim(for_effect=True) claims to reconcile")
os.environ["DISPATCH_QUEUE_NOW"] = str(now)

# rollback: brake off stops Pass.still, Pass.release still succeeds, then incumbent resumes
reset()
p = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c = p.claim(p.look("repo--x"))
key("tug-live", "shop:off\n")
ok(p.still(c.seen, pr=pr_ok)[0] is None, "rollback (tug-live off): Pass.still refused")
rel = p.release(c.seen)
ok(rel.state == "written" and not entry().get("tug"), "rollback (tug-live off): Pass.release still clears claim")
st_inc, lease_inc = tl.incumbent_take(q, str(T / "shop"), 7, "stuck")
ok(st_inc == "taken", "after rollback release, incumbent resumes (%s)" % st_inc)
tl.incumbent_drop(q, lease_inc)
ok(not entry().get("tug"), "incumbent_drop clears incumbent lease")

print("  S45: hold acquisition, queued fix run (r5-21), sweep cond race, and S5 initial put preserved")
reset()
p = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c = p.claim(p.look("repo--x"))
hw = p.write(c.seen, {"op": "set", "fields": {"note": "h"}}, "hold intent", {"hold": {"state": "intent", "at": now}})
p.release(hw.seen)
ok(not entry().get("tug") and tl.held(entry(), now, doc()), "receipt hold intent holds PR even after claim release")
# r5-21: queued fix run (state=queued, no tug, receipt carries fix) still held and listed by tug claims
put(state="queued", kind="build", tug=None, tug_receipt={"key": "j-x#2", "rev": 2}, pr=7)
turn(lambda d: dict(d, landings={"shop": {"j-x#2": {"rev": 2, "fix": {"state": "queued", "at": now}, "ops": []}}}))
ok(tl.held(entry(), now, doc()), "r5-21: queued fix run with receipt fix is held()")
ok(tl.claims(q, str(T / "shop"))["prs"] == [7], "r5-21: claims() lists PR #7 while fix run is queued")
ok(tl.incumbent_take(q, str(T / "shop"), 7, "restack")[0] == "held", "r5-21: incumbent_take sees held")

# park-wakes-redo ci park (no tug, no tug_receipt) is NOT held
reset()
put(state="parked", park={"code": "ci", "at": now}, tug=None)
ok(not tl.held(entry(), now, doc()) and tl.claims(q, str(T / "shop"))["prs"] == [],
   "park-wakes-redo ci park is unaffected by tug exclusion")

# sweep ops carry tug in cond and race cleanly against Pass.claim in both orders (including dirty_since)
shop_repo = own(T / "shop")
git("init", "-q", str(shop_repo))
git("-C", str(shop_repo), "remote", "add", "origin", "https://github.com/o/r.git")
reset()
e0 = entry()
real_landing_pr = q.landing_pr


def sw_op_for(e_in, pr_data, d_in):
    q.landing_pr = lambda slug, n: (200, pr_data)
    try:
        return q.landing_sweep_op("repo--x", e_in, now, "laptop", doc=d_in)
    finally:
        q.landing_pr = real_landing_pr


BR = e0["branch"]
SW_CASES = (
    ("prove", e0, {"state": "closed", "merged_at": "2026-12-24T00:00:00Z", "merge_commit_sha": "c" * 40,
                   "head": {"ref": BR, "sha": HEAD}}),
    ("unland", e0, {"state": "closed", "merged_at": None, "head": {"ref": BR, "sha": HEAD}}),
    ("dirty_since set", e0, {"state": "open", "merged_at": None, "mergeable_state": "dirty",
                             "head": {"ref": BR, "sha": HEAD}}),
    ("dirty_since clear", dict(e0, dirty_since=now - 5), {"state": "open", "merged_at": None, "mergeable_state": "clean",
                                                          "head": {"ref": BR, "sha": HEAD}}),
)
for kind_name, e_arg, pr_data in SW_CASES:
    reset()
    if "clear" in kind_name:
        put(dirty_since=now - 5)
    sw_op = sw_op_for(e_arg, pr_data, doc())
    ok(sw_op is not None and "tug" in sw_op.get("cond", {}), "sweep %s carries tug in cond" % kind_name)
    p = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
    seen = p.look("repo--x")
    # order 1: tug claims first -> stale sweep op refused
    ok(p.claim(seen).state == "written", "  %s order 1: tug claims first" % kind_name)
    msg_r = store().do([dict(sw_op, actor="sweep")], "stale sweep", defer=False)[0]
    ok(msg_r == "moved" and entry()["state"] == "landing" and entry()["tug"]["by"] == "laptop",
       "  %s order 1: stale sweep refused (%s), tug claim intact" % (kind_name, msg_r))
    # order 2: sweep wins first -> stale Pass.claim refused when state changed
    reset()
    if "clear" in kind_name:
        put(dirty_since=now - 5)
    p2 = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
    seen2 = p2.look("repo--x")
    msg_w = store().do([dict(sw_op, actor="sweep")], "sweep first", defer=False)[0]
    ok(msg_w not in ("moved", "refused", "missing", "absent") and not str(msg_w).startswith("refused"),
       "  %s order 2: sweep writes first (%s)" % (kind_name, msg_w))
    if kind_name in ("prove", "unland"):
        c_late = p2.claim(seen2)
        ok(c_late.state == "refused", "  %s order 2: stale Pass.claim refused after state change" % kind_name)
# sweep skips when held or tug.json is torn (doc=None)
reset()
p = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
p.claim(p.look("repo--x"))
ok(sw_op_for(entry(), SW_CASES[0][2], doc()) is None, "landing_sweep_op skips claimed entry")
reset()
ok(sw_op_for(entry(), SW_CASES[0][2], None) is None, "landing_sweep_op skips when tug.json is torn (doc=None)")

# S5 initial landing put preserved: built park without tug is due; with active tug is not due; distinct actor/origin/put_at intact
reset()
s5_park = {"code": "land", "at": now - 120, "cls": "person", "wake": "landed", "by": "laptop"}
s5_hist = [{"outcome": "built", "at": now - 120, "host": "laptop", "tip": HEAD}]
put(state="parked", kind="build", park=s5_park, history=s5_hist, ran_on="laptop", tip=HEAD, finish=None)
e_s5 = entry()
ok(q.land_put_due(e_s5, "laptop", now, 60), "S5: built park without tug -> land_put_due True")
lrec = q.land_record_op("repo--x", e_s5)
ok(lrec is not None and "tug" in lrec["cond"], "S5: land_record_op carries tug in cond")
e_t = json.loads(json.dumps(e_s5))
q.ledger_to_finish(e_t, {"by": "handed", "rule": "B"}, HEAD, ran_on="laptop", t=now + 1)
e_l = json.loads(json.dumps(e_s5))
ok_l, why_l = q.ledger_land(e_l, {"op": "land", "actor": "sweep", "host": "buildbox", "finish": {"by": "handed", "rule": "B"},
                                  "proof": {"tip_on_origin": True, "tip": HEAD}}, now + 2)
ok(ok_l and e_t["actor"] == "session" and e_l["from"] == "buildbox" and e_l["put_at"] == now + 2 and e_t["put_at"] == now,
   "S5: ledger_to_finish and ledger_land preserve distinct actor, origin and put_at (%s)" % why_l)
put(state="parked", kind="build", park=s5_park, history=s5_hist, ran_on="laptop", tip=HEAD, finish=None,
    tug={"by": "laptop", "gen": "g1", "token": "t-s5", "at": now, "until": now + 2 * PERIOD})
ok(not q.land_put_due(entry(), "laptop", now, 60), "S5: built park with active tug -> land_put_due False")

print("  S45: prelisted incumbent race, unarmed green, unmanaged zero-write, dry mode, confidential and unread claims")
# prelisted race both orders
reset()
ok(tl.claims(q, str(T / "shop"))["prs"] == [], "prelisted: claims initially empty")
p = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c = p.claim(p.look("repo--x"))
ok(c.state == "written" and tl.incumbent_take(q, str(T / "shop"), 7, "restack")[0] == "held",
   "prelisted race order 1: tug claims -> incumbent_take returns held")
p.release(c.seen)
st_i, lease_i = tl.incumbent_take(q, str(T / "shop"), 7, "stuck")
ok(st_i == "taken" and entry()["tug"]["mover"] == "stuck", "prelisted race order 2 (unarmed green): incumbent_take wins")
p2 = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
ok(p2.claim(p2.look("repo--x")).state == "refused", "  concurrent Pass.claim refused while incumbent holds lease")
tl.incumbent_drop(q, lease_i)
ok(p2.claim(p2.look("repo--x")).state == "written", "  after incumbent_drop, Pass.claim succeeds")

# unmanaged scope: zero queue writes when no tug-live/s1/s2 and no tug/tug_receipt on entry
reset()
(CONFIG / "wharf-runs/tug-live").unlink()
arm(None)
turn(lambda d: {k: v for k, v in d.items() if k != "passes"})
was_sha = git("--git-dir=" + URL, "rev-parse", q.REF).stdout
st_u, lease_u = tl.incumbent_take(q, str(T / "shop"), 7, "restack")
ok(st_u == "unmanaged" and not lease_u and git("--git-dir=" + URL, "rev-parse", q.REF).stdout == was_sha,
   "unmanaged scope: incumbent_take returns unmanaged with zero queue writes")

# dry mode (live=False pass, tug-live off)
reset()
key("tug-live", "shop:off\n")
lease("g1", "shop", False, now)
p_dry = tl.Pass(q, "shop", "g1", None, None, period=PERIOD, clock=lambda: now)
ok(p_dry.claim(p_dry.look("repo--x")).state == "refused" and tl.claims(q, str(T / "shop"))["prs"] == [],
   "dry mode: Pass.claim refused and claims() empty")

# dispatch-queue tug claims CLI: open, confidential --repo, open omits confidential, unread exits 4
reset()
put("h", ten, HIDDEN, pr=9)
lease("h1", HEX, scope=HIDDEN)
arm({"rollout": now - 99, "trial": "t2"}, HEX, HIDDEN)
p_open = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
p_open.claim(p_open.look("repo--x"))
p_hid = tl.Pass(q, HIDDEN, "h1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
p_hid.claim(p_hid.look("repo--h"))
cp_shop = subprocess.run([sys.executable, QB, "tug", "claims", "--repo", str(T / "shop")], capture_output=True, text=True, stdin=subprocess.DEVNULL)
cp_hid = subprocess.run([sys.executable, QB, "tug", "claims", "--repo", str(ten)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
cp_all = subprocess.run([sys.executable, QB, "tug", "claims"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
ok(cp_shop.returncode == 0 and json.loads(cp_shop.stdout)["prs"] == [7], "CLI tug claims --repo shop -> [7]")
ok(cp_hid.returncode == 0 and json.loads(cp_hid.stdout)["prs"] == [9], "CLI tug claims --repo confidential -> [9]")
ok(cp_all.returncode == 0 and "tug-claim-ten" not in cp_all.stdout and HIDDEN not in cp_all.stdout and "claude/laptop/2026-12-24-h" not in cp_all.stdout,
   "CLI tug claims (open): omits confidential repo and branch names")
# unread confidential ref in Pass.still leaks no path
p_hid_still = tl.Pass(q, HIDDEN, "h1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
seen_h = p_hid_still.look("repo--h")
p_hid_still.s.fetch = lambda *a, **k: (_ for _ in ()).throw(q.Unreachable("cannot read " + OWN))
seen_h, why_h = p_hid_still.still(seen_h, pr={"number": 9, "state": "open", "draft": False, "head": {"sha": HEAD}, "labels": []})
ok(seen_h is None and "own.git" not in (why_h or ""), "confidential Pass.still unread ref: refused, leaks no repo path")
# unread claims store: CLI exits 4, unreadable=True, incumbent_take returns unread
bad_s = store()
b_base = bad_s.fetch()
b_ent = bad_s.read(b_base)
bad_s.tug = (q._sha(bad_s.git("hash-object", "-w", "--stdin", input="{"), "torn"), b"{")
assert bad_s.push(bad_s.write(b_ent, "fixture"), b_base)[0] == "ok"
cp_bad = subprocess.run([sys.executable, QB, "tug", "claims", "--repo", str(T / "shop")], capture_output=True, text=True, stdin=subprocess.DEVNULL)
ok(cp_bad.returncode == 4 and json.loads(cp_bad.stdout)["unreadable"] is True, "CLI tug claims on torn tug.json: exit 4, unreadable=true")
ok(tl.incumbent_take(q, str(T / "shop"), 7, "restack")[0] == "unread", "incumbent_take on torn tug.json: unread")

print("  S45 review regressions: clean tug_receipt S5 put, ledger_op clears tug, min_left, release ownership, torn docs, live switches")
# 1 & 9: land_put_due with clean closed tug_receipt + real doc returns True; with None or active hold returns False
reset()
s5_park = {"code": "land", "at": now - 120, "cls": "person", "wake": "landed", "by": "laptop"}
s5_hist = [{"outcome": "built", "at": now - 120, "host": "laptop", "tip": HEAD}]
put(state="parked", kind="build", park=s5_park, history=s5_hist, ran_on="laptop", tip=HEAD, finish=None,
    tug=None, tug_receipt={"key": "j-x#2", "rev": 2})
turn(lambda d: dict(d, landings={"shop": {"j-x#2": {"rev": 2, "hold": {"state": "released", "at": now - 10}, "ops": []}}}))
e_clean = entry()
ok(q.land_put_due(e_clean, "laptop", now, 60, doc=doc()) is True,
   "S5: built park with clean closed tug_receipt -> land_put_due(..., doc=tug_d) True")
ok(q.land_put_due(e_clean, "laptop", now, 60, doc=None) is False,
   "S5: built park with tug_receipt and torn tug.json (doc=None) -> land_put_due False")
turn(lambda d: dict(d, landings={"shop": {"j-x#2": {"rev": 2, "hold": {"state": "held", "at": now - 10}, "ops": []}}}))
ok(q.land_put_due(e_clean, "laptop", now, 60, doc=doc()) is False,
   "S5: built park with active hold receipt -> land_put_due False")

# 2: ledger_op unland, prove, cancel clear live tug claim (receipt still holds when open)
for tr_name, tr_op in (
        ("unland", {"op": "unland", "job_id": "j-x", "by": "laptop", "at": now, "code": "pr-closed", "why": "closed"}),
        ("prove", {"op": "prove", "job_id": "j-x", "by": "laptop", "at": now, "proof": {"pr": 7, "head": HEAD, "merge": "c" * 40}}),
        ("cancel", {"op": "cancel", "job_id": "j-x", "by": "laptop", "at": now, "person": True})):
    reset()
    p_tr = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
    p_tr.claim(p_tr.look("repo--x"))
    cur_map = {"repo--x": json.loads(json.dumps(entry()))}
    changed, res_tr = q.ledger_op(cur_map, "repo--x", cur_map["repo--x"], tr_op)
    ok(changed and not cur_map["repo--x"].get("tug") and not tl.held(cur_map["repo--x"], now, doc()),
       "ledger_op %s clears live tug claim (%s)" % (tr_name, res_tr))

# 4: Pass.still enforces min_left against landing claim and pass-lease lifetime even when deadline is far
reset()
p_ml = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, deadline=now + 9000, clock=lambda: now)
c_ml = p_ml.claim(p_ml.look("repo--x"))
os.environ["DISPATCH_QUEUE_NOW"] = str(now + 2 * PERIOD - 2)
ok(p_ml.still(c_ml.seen, pr=pr_ok, min_left=60)[0] is None,
   "Pass.still refuses when claim/pass lease has only 2s left (< min_left=60)")
os.environ["DISPATCH_QUEUE_NOW"] = str(now)

# 5 & 11: Pass.release refuses to clear another host's live claim or an incumbent CAS lease
reset()
turn(lambda d: dict(d, passes={"shop": dict(d["passes"]["shop"], at=now - 2 * PERIOD, until=now - 1)}))
os.environ["DISPATCH_HOST"] = "buildbox"
lease("g2", "shop", True, now)
pb_own = tl.Pass(q, "shop", "g2", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
pb_own.claim(pb_own.look("repo--x"))
os.environ["DISPATCH_HOST"] = "laptop"
pa_other = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
r_other = pa_other.release(pa_other.look("repo--x"))
ok(r_other.state == "refused" and entry()["tug"]["by"] == "buildbox",
   "Pass.release refuses to clear another host's live tug claim (%s)" % r_other.said)
reset()
st_inc2, lease_inc2 = tl.incumbent_take(q, str(T / "shop"), 7, "stuck")
pa_inc = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
r_inc = pa_inc.release(pa_inc.look("repo--x"))
ok(st_inc2 == "taken" and r_inc.state == "refused" and (entry().get("tug") or {}).get("mover") == "stuck",
   "Pass.release refuses to clear an active incumbent CAS lease (%s)" % r_inc.said)
tl.incumbent_drop(q, lease_inc2)

# 3: torn tug.json (doc=None) on an ended launched ledger finish defers (held=True) instead of parking as landing-proof-missing
reset()
e_end = dict(entry(), state="ended", outcome="launched", ended_at=now - 900, running_on=None)
ok(tl.held(e_end, now, None) is True, "ended launched finish with torn tug.json (doc=None) is held() so _sweep defers")

# 6 & 12: _receipt_prs & claims fail closed on non-dict row/part, and closed hold never shadows active fix
reset()
for label, bad_landings in (
        ("non-dict row", {"shop": {"j-bad#1": "corrupt"}}),
        ("non-dict active part", {"shop": {"j-bad#2": {"rev": 2, "hold": "corrupt", "ops": []}}})):
    raised = False
    try:
        tl._receipt_prs(q, {"landings": bad_landings}, None)
    except q.Torn:
        raised = True
    ok(raised, "_receipt_prs raises Torn on %s" % label)
mixed_doc = {"landings": {"shop": {"j-mix#2": {
    "rev": 2, "ops": [],
    "hold": {"state": "released", "pr": 7, "repo": str(T / "shop")},
    "fix": {"state": "queued", "pr": 8, "repo": str(T / "shop")},
}}}}
mprs = tl._receipt_prs(q, mixed_doc, str(T / "shop"))
ok([r["pr"] for r in mprs] == [8] and mprs[0]["reason"] == "fix",
   "_receipt_prs skips closed hold (#7) and surfaces active fix (#8)")

# 10: stale landing_sweep_op refused after Pass.claim -> hold intent -> Pass.release (tug_receipt in cond + sweep fence)
reset()
sw_stale = sw_op_for(entry(), SW_CASES[1][2], doc())
ok("tug_receipt" in sw_stale.get("cond", {}), "landing_sweep_op includes tug_receipt in cond")
p_r10 = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c_r10 = p_r10.claim(p_r10.look("repo--x"))
h_r10 = p_r10.write(c_r10.seen, {"op": "set", "fields": {"note": "h"}}, "hold intent", {"hold": {"state": "intent", "at": now}})
p_r10.release(h_r10.seen)
msg_r10 = store().do([dict(sw_stale, actor="sweep")], "stale sweep after release", defer=False)[0]
ok(msg_r10 == "moved" and entry()["state"] == "landing",
   "stale sweep op refused after claim->hold->release (%s), landing intact" % msg_r10)
# sweep fence also refuses when tug.json holds entry even without cond mismatch
s_f = store()
f_hit = False
try:
    s_f.do([{"op": "set", "key": "repo--x", "fields": {"dirty_since": now}, "actor": "sweep"}],
           "fenced sweep", defer=False, fence=q._tug_sweep_fence(s_f, "repo--x"))
except tp.Held:
    f_hit = True
ok(f_hit and not entry().get("dirty_since"), "_tug_sweep_fence blocks sweep write when tug.json holds entry")

# 13: non-dict passes in tug.json returns unread (no AttributeError)
reset()
bad_p = store()
bp_base = bad_p.fetch()
bp_ent = bad_p.read(bp_base)
bp_raw = json.dumps({"scopes": {}, "passes": ["bad"]}).encode()
bad_p.tug = (q._sha(bad_p.git("hash-object", "-w", "--stdin", input=bp_raw.decode()), "bad-passes"), bp_raw)
assert bad_p.push(bad_p.write(bp_ent, "fixture"), bp_base)[0] == "ok"
ok(tl.incumbent_take(q, str(T / "shop"), 7, "restack")[0] == "unread",
   "non-dict passes in tug.json: incumbent_take returns unread without AttributeError")

# 7 & 14: live-layer tug-live errors fail closed, absent local tug-live still checks shared queue, missing dispatch-queue fails closed
reset()
(CONFIG / "wharf-runs/tug-live").unlink()
ok(tl.tug_configured(common, str(T / "shop")) == (True, None),
   "absent/unset local tug-live with queue-repo still configures shared exclusion")
live_dir = CONFIG / common.LIVE / "wharf-runs"
live_dir.mkdir(parents=True, exist_ok=True)
live_f = live_dir / "tug-live"
try:
    live_f.write_bytes(b"\xff\xfe")
    ok(tl.tug_configured(common, str(T / "shop"))[1] is not None, "bad UTF-8 live tug-live fails closed as unread")
    live_f.write_text("")
    ok(tl.tug_configured(common, str(T / "shop"))[1] is not None, "empty live tug-live fails closed as unread")
    live_f.unlink()
    live_f.symlink_to(T / "no-such-target")
    ok(tl.tug_configured(common, str(T / "shop"))[1] is not None, "dangling symlink live tug-live fails closed as unread")
finally:
    live_f.unlink(missing_ok=True)
real_tool = common.tool
try:
    common.tool = lambda name: None if name == "dispatch-queue" else real_tool(name)
    ok(tl.skip_prs(common, str(T / "shop"))[1] is not None, "missing dispatch-queue: skip_prs fails closed as unread")
    ok(tl.peer_guard(common, str(T / "shop"), 7, "restack")[0] == "unread", "missing dispatch-queue: peer_guard fails closed as unread")
finally:
    common.tool = real_tool

# 15: _sweep preserves op object identity (`id(o)`) for woken/no_commit_parks/died_ops side tables and strips _tug_fence
reset()
s_id = store()
woke_e = {
    "id": "woke-1", "job_id": "j-woke", "step": 1, "state": q.PARKED, "kind": "build",
    "repo": str(T / "shop"), "branch": "claude/laptop/2026-12-27-woke", "topic": "woke",
    "lease_n": 1, "park": {"code": "ci", "cls": "sweep", "wake": "ci", "at": now - 60, "by": "laptop", "reason": "ci"},
}
s_id.do([{"op": "put", "key": "repo--woke", "entry": woke_e, "at": now - 60, "by": "laptop", "actor": "sweep"}],
        "seed woke", defer=False)
seen_evts, seen_keys = [], []
real_sdo = q.Fleet.do
def _rec_do(self, ops, why, *a, **kw):
    for op in ops:
        seen_keys.append("_tug_fence" in op)
    return real_sdo(self, ops, why, *a, **kw)
_ctx = SimpleNamespace(launchctl=str(T / "launchctl"), cap=3, prefix="org.example.claude", jobbin=str(Path(QB).with_name("dispatch")))
with contextlib.ExitStack() as st:
    st.enter_context(_patch.object(q, "stores", return_value=[s_id]))
    st.enter_context(_patch.object(q, "records", return_value=[]))
    st.enter_context(_patch.object(q, "claim", return_value=[]))
    st.enter_context(_patch.object(q, "sample_soon", return_value=None))
    st.enter_context(_patch.object(q, "poll_tend", return_value=None))
    st.enter_context(_patch.object(q, "drain_land", return_value=[]))
    st.enter_context(_patch.object(q, "kick_hold", return_value=None))
    st.enter_context(_patch.object(q, "prefetch_prs", return_value=None))
    st.enter_context(_patch.object(q, "ci_wake", side_effect=lambda ent: ("red", "CI red") if ent.get("id") == "woke-1" else None))
    st.enter_context(_patch.object(q, "landing_sweep_op", side_effect=lambda k, e, t, h, **kw: (
        {"op": "set", "key": k, "fields": {"dirty_since": t}, "cond": {"id": e.get("id"), "state": e.get("state"), "lease_n": e.get("lease_n")}}
        if k == "repo--x" else None)))
    st.enter_context(_patch.object(q, "event", side_effect=lambda name, **kw: seen_evts.append((name, kw))))
    st.enter_context(_patch.object(q.Fleet, "do", _rec_do))
    q._sweep(_ctx, _ctx)
ok(any(n == "parked-woke" and kw.get("verdict") == "red" for n, kw in seen_evts) and not any(seen_keys),
   "_sweep keeps id(o) for woken/died/no_commit_parks side tables and strips _tug_fence before s.do (%s)" % (seen_evts,))

# 16: committed tug_fenced parking op still files park_card when later deferrable ops give way and set s.offline
reset()
s_pc = store()
queued_e = {
    "id": "q-other", "job_id": "j-other", "step": 1, "state": "queued", "kind": "build",
    "repo": str(T / "shop"), "branch": "claude/laptop/2026-12-27-other", "topic": "other",
    "lease_n": 1, "by": "sess-1", "from": "laptop", "by_seen": 0, "queued_at": now - 10,
}
s_pc.do([{"op": "put", "key": "repo--other", "entry": queued_e, "at": now - 10, "by": "laptop", "actor": "sweep"}],
        "seed other", defer=False)
carded_keys, ops_deferred = [], []
real_pc_do = q.Fleet.do
def _defer_ops_do(self, ops_in, why, defer=True, give_way=False, fence=None):
    if give_way and any(o.get("key") == "repo--other" for o in ops_in):
        self.offline = "held: a start is waiting on buildbox"
        ops_deferred.append(True)
        return ["set" for _ in ops_in]
    return real_pc_do(self, ops_in, why, defer=defer, give_way=give_way, fence=fence)
with contextlib.ExitStack() as st:
    st.enter_context(_patch.object(q, "stores", return_value=[s_pc]))
    st.enter_context(_patch.object(q, "records", return_value=[]))
    st.enter_context(_patch.object(q, "claim", return_value=[]))
    st.enter_context(_patch.object(q, "sample_soon", return_value=None))
    st.enter_context(_patch.object(q, "poll_tend", return_value=None))
    st.enter_context(_patch.object(q, "drain_land", return_value=[]))
    st.enter_context(_patch.object(q, "kick_hold", return_value=None))
    st.enter_context(_patch.object(q, "prefetch_prs", return_value=None))
    st.enter_context(_patch.object(q, "session_live", return_value=True))
    st.enter_context(_patch.object(q, "landing_sweep_op", side_effect=lambda k, e, t, h, **kw: (
        {"op": "unland", "key": k, "job_id": e.get("job_id"), "by": h, "at": t, "code": "pr-closed", "why": "PR closed",
         "cond": {"id": e.get("id"), "state": e.get("state"), "lease_n": e.get("lease_n"), "head": e.get("head"),
                  "pr": e.get("pr"), "tug": e.get("tug"), "tug_receipt": e.get("tug_receipt")}}
        if k == "repo--x" else None)))
    st.enter_context(_patch.object(q, "park_card", side_effect=lambda st_a, k_a, *a, **kw: carded_keys.append((k_a, getattr(st_a, "offline", None)))))
    st.enter_context(_patch.object(q.Fleet, "do", _defer_ops_do))
    q._sweep(_ctx, _ctx)
ok(carded_keys == [("repo--x", None)] and entry()["state"] == q.PARKED and ops_deferred == [True],
   "committed tug_fenced park still files park_card online even when later deferrable ops set s.offline (%s, %s)" % (carded_keys, ops_deferred))

# 17: Pass.still enforces post-pr() lease/claim expiry even with default min_left=0
reset()
p_exp = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c_exp = p_exp.claim(p_exp.look("repo--x"))
def _slow_pr_claim():
    os.environ["DISPATCH_QUEUE_NOW"] = str(now + 2 * PERIOD)
    return pr_ok
try:
    got_s, why_s = p_exp.still(c_exp.seen, pr=_slow_pr_claim)
    ok(got_s is None and "no time left" in (why_s or ""),
       "Pass.still(min_left=0) refuses when claim expires during pr() (%s)" % why_s)
finally:
    os.environ["DISPATCH_QUEUE_NOW"] = str(now)

# 18: incumbent_take without pr (branch-only caller like lander_tick road_decisions/upkeep) honors active receipts
reset()
put(state="queued", kind="build", tug=None, tug_receipt=None, pr=43)
turn(lambda d: dict(d, landings={"shop": {"j-old#1": {
    "rev": 1, "ops": [], "hold": {"state": "held", "pr": 43, "repo": str(T / "shop")},
}}}))
ok(tl.incumbent_take(q, str(T / "shop"), None, "lander-tick", branch=entry()["branch"])[0] == "held",
   "incumbent_take(pr=None, branch=...) checks entry's pr against active receipts -> held")
reset()
br_det = "claude/laptop/2026-12-27-detached"
turn(lambda d: dict(d, landings={"shop": {"j-det#1": {
    "rev": 1, "ops": [], "fix": {"state": "queued", "pr": 44, "repo": str(T / "shop"), "branch": br_det},
}}}))
ok(tl.incumbent_take(q, str(T / "shop"), None, "lander-tick", branch=br_det)[0] == "held",
   "incumbent_take(pr=None, branch=...) matches detached active receipt carrying branch -> held")
# fence inside incumbent_take also refuses when a receipt for the branch-matched entry's pr lands before CAS
reset()
real_it_do = q.Fleet.do
def _race_receipt_do(self, ops_in, why, defer=True, give_way=False, fence=None):
    turn(lambda d: dict(d, landings={"shop": {"j-race#1": {
        "rev": 1, "ops": [], "hold": {"state": "intent", "pr": 7, "repo": str(T / "shop")},
    }}}))
    return real_it_do(self, ops_in, why, defer=defer, give_way=give_way, fence=fence)
with _patch.object(q.Fleet, "do", _race_receipt_do):
    st_rf, _ = tl.incumbent_take(q, str(T / "shop"), None, "lander-tick", branch=entry()["branch"])
ok(st_rf == "held" and not entry().get("tug"),
   "incumbent_take(pr=None, branch=...) CAS fence refuses concurrent receipt for entry's pr (%s)" % st_rf)

# 19: legacy_finish_op carries tug/tug_receipt in cond, clears tug in fields, and loses race to Pass.claim on ended/launched
reset()
put(state="ended", outcome="launched", ended_at=now - 900, running_on=None, session="s-leg", pr=7, head=HEAD)
e_leg = entry()
lop = q.legacy_finish_op("repo--x", e_leg, now, "buildbox")
ok("tug" in lop["cond"] and "tug_receipt" in lop["cond"] and lop["fields"].get("tug") is None,
   "legacy_finish_op carries tug/tug_receipt in cond and clears tug in fields")
p_leg = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c_leg = p_leg.claim(p_leg.look("repo--x"))
msg_leg = store().do([dict(lop, actor="sweep")], "stale legacy_finish_op", defer=False)[0]
ok(c_leg.state == "written" and msg_leg == "moved" and entry()["state"] == "ended" and entry()["tug"]["by"] == "laptop",
   "stale legacy_finish_op refused after Pass.claim on ended/launched landing (%s)" % msg_leg)

# 20: dangling symlink at wharf-runs/queue-repo (base and live layer) fails closed as unread
reset()
qr_path = CONFIG / "wharf-runs" / "queue-repo"
qr_saved = qr_path.read_text()
try:
    qr_path.unlink()
    qr_path.symlink_to(T / "missing-queue-repo-target")
    ok(tl.tug_configured(common, str(T / "shop"))[1] is not None,
       "dangling symlink at wharf-runs/queue-repo: tug_configured fails closed as unread")
    ok(tl.stores_for_repo(q, str(T / "shop"))[0] is None,
       "dangling symlink at wharf-runs/queue-repo: stores_for_repo fails closed as unread")
    ok(tl.incumbent_take(q, str(T / "shop"), 7, "restack")[0] == "unread",
       "dangling symlink at wharf-runs/queue-repo: incumbent_take returns unread")
    cp_dng = subprocess.run([sys.executable, QB, "tug", "claims", "--repo", str(T / "shop")],
                            capture_output=True, text=True, stdin=subprocess.DEVNULL)
    ok(cp_dng.returncode == 4 and json.loads(cp_dng.stdout)["unreadable"] is True,
       "dangling symlink at wharf-runs/queue-repo: CLI tug claims exits 4, unreadable=true")
finally:
    qr_path.unlink(missing_ok=True)
    qr_path.write_text(qr_saved)
live_qr = CONFIG / common.LIVE / "wharf-runs" / "queue-repo"
live_qr.parent.mkdir(parents=True, exist_ok=True)
try:
    live_qr.symlink_to(T / "missing-live-queue-repo")
    ok(tl.tug_configured(common, str(T / "shop"))[1] is not None and tl.stores_for_repo(q, str(T / "shop"))[0] is None,
       "dangling symlink at live/wharf-runs/queue-repo: tug_configured and stores_for_repo fail closed as unread")
finally:
    live_qr.unlink(missing_ok=True)

# 21: sweep fencing and exclusion honor detached active tug.json receipts and malformed sibling landings rows
reset()
put(job_id="j-new", step=1, tug=None, tug_receipt=None, pr=7, launched_at=now - 72 * 3600)
e_det = entry()
turn(lambda d: dict(d, landings={"shop": {"j-old#1": {
    "rev": 1, "ops": [], "hold": {"state": "held", "repo": str(T / "shop"), "pr": 7, "branch": e_det["branch"]},
}}}))
d_det = doc()
ok(tl.held(e_det, now, d_det, q=q) is True,
   "detached active hold receipt under j-old#1: tugland.held returns True for j-new#1")
ok(q.landing_sweep_op("repo--x", e_det, now, "laptop", doc=d_det) is None,
   "detached active hold receipt: landing_sweep_op skips entry")
s_det = store()
det_op = {"op": "unland", "key": "repo--x", "job_id": e_det["job_id"], "by": "laptop", "at": now,
          "code": "landing-timeout", "why": "timeout",
          "cond": {"id": e_det["id"], "state": e_det["state"], "lease_n": e_det["lease_n"],
                   "head": e_det["head"], "pr": e_det["pr"], "tug": None, "tug_receipt": None}}
try:
    s_det.do([det_op], "stale timeout under detached hold", defer=False, fence=q._tug_sweep_fence(s_det, "repo--x"))
    ok(False, "detached active hold receipt: _tug_sweep_fence allowed unland write")
except tp.Held:
    ok(entry()["state"] == "landing", "detached active hold receipt: _tug_sweep_fence refuses unland write")
bp_det = dict(e_det, state="parked", kind="build", park=s5_park, history=s5_hist, ran_on="laptop",
              pr=None, head=None, finish=None)
ok(not q.land_put_due(bp_det, "laptop", now, 60, doc=d_det),
   "detached active hold receipt: land_put_due returns False for built park on that branch")
for bad_lbl, bad_row in (("non-dict row", "corrupt"), ("non-dict active part", {"rev": 1, "ops": [], "effect": "corrupt"})):
    reset()
    put(job_id="j-clean", step=1, tug=None, tug_receipt=None, pr=7)
    turn(lambda d, br=bad_row: dict(d, landings={"shop": {"j-other#1": br}}))
    d_bad = doc()
    e_bad = entry()
    ok(tl.held(e_bad, now, d_bad, q=q) is True and q.landing_sweep_op("repo--x", e_bad, now, "laptop", doc=d_bad) is None,
       "malformed sibling landings (%s): held True and landing_sweep_op skips" % bad_lbl)
    s_bad = store()
    dirty_op = {"op": "set", "key": "repo--x", "fields": {"dirty_since": now},
                "cond": {"id": e_bad["id"], "state": e_bad["state"], "lease_n": e_bad["lease_n"],
                         "tug": None, "tug_receipt": None}}
    try:
        s_bad.do([dirty_op], "dirty under corrupt sibling", defer=False, fence=q._tug_sweep_fence(s_bad, "repo--x"))
        ok(False, "malformed sibling landings (%s): _tug_sweep_fence allowed write" % bad_lbl)
    except q.Torn:
        ok(not entry().get("dirty_since"),
           "malformed sibling landings (%s): _tug_sweep_fence raises Torn and blocks write" % bad_lbl)

# 22: torn tug.json fails closed for real S5 built parks (no pr/tug/tug_receipt), and land_record_op is fenced in _sweep and _land_pass
reset()
put(state="parked", kind="build", park=s5_park, history=s5_hist, ran_on="laptop", tip=HEAD,
    finish=None, pr=None, head=None, tug=None, tug_receipt=None)
bp_real = entry()
ok(tl.held(bp_real, now, None, q=q) is True and not q.land_put_due(bp_real, "laptop", now, 60, doc=None),
   "real S5 built park without pr/tug/tug_receipt: torn doc=None -> held True and land_put_due False")
s_torn = store()
b_torn = s_torn.fetch()
e_torn = s_torn.read(b_torn)
s_torn.tug = (q._sha(s_torn.git("hash-object", "-w", "--stdin", input="{"), "torn"), b"{")
assert s_torn.push(s_torn.write(e_torn, "corrupt tug.json"), b_torn)[0] == "ok"
with contextlib.ExitStack() as st:
    st.enter_context(_patch.object(q, "stores", return_value=[s_torn]))
    st.enter_context(_patch.object(q, "records", return_value=[]))
    st.enter_context(_patch.object(q, "claim", return_value=[]))
    st.enter_context(_patch.object(q, "sample_soon", return_value=None))
    st.enter_context(_patch.object(q, "poll_tend", return_value=None))
    st.enter_context(_patch.object(q, "drain_land", return_value=[]))
    st.enter_context(_patch.object(q, "kick_hold", return_value=None))
    st.enter_context(_patch.object(q, "prefetch_prs", return_value=None))
    q._sweep(_ctx, _ctx)
ok((entry()["park"].get("cls"), entry()["park"].get("wake")) == ("person", "landed"),
   "_sweep with torn tug.json leaves real S5 built park untouched (no unfenced land_record_op)")
# _land_pass also fences land_record_op on Fleet stores when tug.json is torn
q._land_pass("laptop", _ctx, {"cands": [(s_torn, "repo--x", bp_real, [])], "wait": [None]})
# when left=LAND_PUTS_PER_SWEEP is exhausted, rest runs land_record_op through _tug_sweep_fence
q._land_pass("laptop", _ctx, {"cands": [(s_torn, "repo--x", bp_real, [])] * (q.LAND_PUTS_PER_SWEEP + 1), "wait": [None]})
ok((entry()["park"].get("cls"), entry()["park"].get("wake")) == ("person", "landed"),
   "_land_pass fences land_record_op on Fleet stores and skips write on torn tug.json")

# 23: Pass.claim and Pass.still refuse detached sibling active effect/hold/fix receipts and malformed landings rows
for sib_part, sib_val in (
    ("effect", {"state": "pending", "repo": str(T / "shop"), "pr": 7}),
    ("hold", {"state": "held", "repo": str(T / "shop"), "pr": 7}),
    ("fix", {"state": "queued", "repo": str(T / "shop"), "pr": 7}),
):
    reset()
    put(job_id="j-new", step=1, tug=None, tug_receipt=None, pr=7, head=HEAD)
    turn(lambda d, sp=sib_part, sv=sib_val: dict(d, landings={"shop": {"j-old#1": {"rev": 1, "ops": [], sp: sv}}}))
    p_sib = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
    c_sib = p_sib.claim(p_sib.look("repo--x"))
    c_sib_fe = p_sib.claim(p_sib.look("repo--x"), for_effect=True)
    ok(c_sib.state == "refused" and c_sib_fe.state == "refused" and not entry().get("tug"),
       "detached sibling %s receipt under j-old#1 refuses Pass.claim (even for_effect=True) (%s)" % (sib_part, c_sib.said))
reset()
put(job_id="j-new", step=1, tug=None, tug_receipt=None, pr=7, head=HEAD)
p_sib2 = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c_ok2 = p_sib2.claim(p_sib2.look("repo--x"))
ok(c_ok2.state == "written", "Pass.claim succeeds before sibling receipt lands")
turn(lambda d: dict(d, landings=dict(d.get("landings") or {}, shop=dict(
    (d.get("landings") or {}).get("shop") or {},
    **{"j-old#1": {"rev": 1, "ops": [], "effect": {"state": "pending", "repo": str(T / "shop"), "pr": 7}}}))))
ok(p_sib2.still(c_ok2.seen, pr=pr_ok, allow_effect=True, allow_hold=True)[0] is None,
   "Pass.still refuses when detached sibling pending effect exists (even with allow_effect/allow_hold)")
# concurrent malformed sibling landings row refuses Pass.claim and Pass.still
turn(lambda d: dict(d, landings=dict(d.get("landings") or {}, shop=dict(
    (d.get("landings") or {}).get("shop") or {}, **{"j-corrupt#1": "bad"}))))
ok(p_sib2.still(c_ok2.seen, pr=pr_ok)[0] is None, "Pass.still refuses on malformed sibling landings row")
reset()
put(job_id="j-new", step=1, tug=None, tug_receipt=None, pr=7, head=HEAD)
p_race = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
seen_race = p_race.look("repo--x")
turn(lambda d: dict(d, landings={"shop": {"j-old#1": {
    "rev": 1, "ops": [], "effect": {"state": "pending", "repo": str(T / "shop"), "pr": 7},
}}}))
c_race = p_race.claim(seen_race)
ok(c_race.state == "refused" and not entry().get("tug"),
   "Pass.claim CAS fence refuses concurrent sibling effect written after look() (%s)" % c_race.said)

# 24: unfiltered claims(q, repo=None) deduplicates per (store, repo, pr/branch), never dropping another repo/scope's PR
reset()
p_m = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
ok(p_m.claim(p_m.look("repo--x")).state == "written", "multi-repo claims: shop claims PR #7")
turn(lambda d: dict(d, landings=dict(d.get("landings") or {},
    shop=dict((d.get("landings") or {}).get("shop") or {},
              **{"j-dup#1": {"rev": 1, "ops": [], "hold": {"state": "held", "repo": str(T / "shop"), "pr": 7}}}),
    dock={"j-dock#1": {"rev": 1, "ops": [], "hold": {"state": "held", "repo": str(T / "dock"), "pr": 7}},
          "j-dock-br#1": {"rev": 1, "ops": [], "fix": {"state": "queued", "repo": str(T / "dock"), "branch": "claude/laptop/shared-br"}}},
    shop_br={"j-shop-br#1": {"rev": 1, "ops": [], "fix": {"state": "queued", "repo": str(T / "shop"), "branch": "claude/laptop/shared-br"}}})))
turn(lambda d: dict(d, landings={HEX: {"j-ten#1": {
    "rev": 1, "ops": [], "hold": {"state": "held", "repo": str(ten), "pr": 7},
}}}), scope=HIDDEN)
cl_all = tl.claims(q, repo=None)
pr7_rows = [r for r in cl_all["claims"] if r.get("pr") == 7]
br_rows = [r for r in cl_all["claims"] if r.get("branch") == "claude/laptop/shared-br"]
ok(not cl_all["unreadable"] and cl_all["prs"] == [7] and len(pr7_rows) == 3
   and sum(1 for r in pr7_rows if r.get("repo") == str(T / "shop")) == 1
   and sum(1 for r in pr7_rows if r.get("repo") == str(T / "dock")) == 1
   and sum(1 for r in pr7_rows if "repo" not in r and "branch" not in r) == 1
   and len(br_rows) == 2 and {r.get("repo") for r in br_rows} == {str(T / "shop"), str(T / "dock")},
   "unfiltered claims(): preserves PR #7 across shop, dock and redacted confidential scope while deduplicating same-repo duplicate (%s)" % (cl_all["claims"],))

# 25: an incumbent's claim is renewed by its exact token right before the effect, never past another mover's
print("  S45 landing review: claim renewal, a clone that does not open, and the sweep's one round per store")


def at_clock(t):
    os.environ["DISPATCH_QUEUE_NOW"] = str(t)
    return tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: t)


SHOP = str(T / "shop")
try:
    reset()
    _, l_rn = tl.incumbent_take(q, SHOP, 7, "restack")
    old_tok = l_rn["tug"]["token"]
    at_clock(now + 290)
    ok(tl.incumbent_renew(q, SHOP, 7, l_rn) and entry()["tug"] == l_rn["tug"] and l_rn["tug"]["token"] == old_tok
       and l_rn["tug"]["until"] == now + 290 + tl.INCUMBENT_TTL, "incumbent_renew keeps the token and moves `until` on")
    p_rn = at_clock(now + 400)
    ok(p_rn.claim(p_rn.look("repo--x")).state == "refused", "  a tug's claim past the first 300 s is refused while renewed")
    ok(tl.incumbent_drop(q, l_rn) and not entry().get("tug"), "  and the renewed lease still drops")
    reset()
    at_clock(now)
    _, l_ex = tl.incumbent_take(q, SHOP, 7, "restack")
    p_ex = at_clock(now + 301)
    ok(p_ex.claim(p_ex.look("repo--x")).state == "written", "an expired incumbent claim goes to the tug")
    ok(not tl.incumbent_renew(q, SHOP, 7, l_ex) and entry()["tug"].get("gen") == "g1",
       "  the late incumbent's renewal says no and leaves the tug's claim")
    reset()
    at_clock(now)
    _, l_rc = tl.incumbent_take(q, SHOP, 7, "restack")
    turn(lambda d: dict(d, landings={"shop": {"j-old#1": {"rev": 1, "ops": [], "hold": {"state": "held", "repo": SHOP, "pr": 7}}}}))
    ok(not tl.incumbent_renew(q, SHOP, 7, l_rc), "a hold receipt written meanwhile refuses the renewal")
    was_ref = git("--git-dir=" + URL, "rev-parse", q.REF).stdout
    ok(tl.incumbent_renew(q, SHOP, 7, {}) and git("--git-dir=" + URL, "rev-parse", q.REF).stdout == was_ref,
       "no claim taken (nothing armed): renewal goes on and writes nothing")
finally:
    os.environ["DISPATCH_QUEUE_NOW"] = str(now)

# 26: a queue clone this login cannot open is unread for that PR, never a traceback that ends the caller's pass
reset()
dq_peer = tl._dq(common)
l_os = {"store": dq_peer.Fleet(URL), "key": "repo--x", "tug": {"token": "t", "mover": "restack"}}
with _patch.object(dq_peer.Fleet, "fetch", side_effect=PermissionError(13, "Permission denied", "clone.lock")):
    st_os, why_os = tl.peer_guard(common, SHOP, 7, "restack")
    ok(st_os == "unread" and "clone.lock" not in why_os["why"], "peer_guard: an OSError is unread, no path said (%s)" % why_os)
    ok(tl.peer_drop(common, l_os) is False and tl.peer_renew(common, SHOP, 7, l_os) is False,
       "peer_drop and peer_renew: an OSError is a no, never raised")

# 27: the sweep's landing writes go in one round per store, give way to a waiting start for a bounded time, leave out a held key


def dirty_ops():
    return [{"op": "set", "key": "repo--" + n, "fields": {"dirty_since": now}, "cond": {"id": n}, "actor": "sweep"} for n in "xyz"]


def fenced(ops):
    """(results by key, pushes of the queue ref, keys said deferred, files in the outbox) of one _tug_fenced_do."""
    s, said, pushes, real_push = store(), [], [], q.Fleet.push
    with _patch.object(q, "event", side_effect=lambda name, **kw: said.append(kw.get("key")) if name == "tug-sweep-deferred" else None), \
            _patch.object(q.Fleet, "push", lambda self, *a, **k: pushes.append(1) or real_push(self, *a, **k)):
        got = q._tug_fenced_do(s, ops, "sweep by laptop", "laptop")
    return {o["key"]: r for o, r in got}, len(pushes), [k.split(":", 1)[1] for k in said], len(s.ob_files())


reset()
put("y", pr=8), put("z", pr=9)
ok(fenced(dirty_ops()) == ({"repo--x": "set", "repo--y": "set", "repo--z": "set"}, 1, [], 0),
   "three landing writes, nobody waiting: one round, one push")
reset()
put("y", pr=8), put("z", pr=9)
p_hk = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
p_hk.claim(p_hk.look("repo--x"))
got_hk = fenced(dirty_ops())
ok(got_hk == ({"repo--y": "set", "repo--z": "set"}, 1, ["repo--x"], 0) and not entry().get("dirty_since"),
   "a key the tug holds is left out and said, the rest land in one round (%s)" % (got_hk,))


def start_waits(t):
    os.environ.update(DISPATCH_HOST="buildbox", DISPATCH_QUEUE_NOW=str(t))
    s = store()
    s.fetch()
    s.say_waiting()
    q._SAID.clear()
    os.environ["DISPATCH_HOST"] = "laptop"


try:
    reset()
    put("y", pr=8), put("z", pr=9)
    all_said, held_rows = ["repo--x", "repo--y", "repo--z"], []
    for t_w in (now, now + 120, now + 240):
        start_waits(t_w)
        held_rows.append(fenced(dirty_ops()))
    ok(held_rows == [({}, 0, all_said, 0)] * 3, "a start waits: no push, nothing in the outbox, each key said (%s)" % held_rows)
    start_waits(now + q.GIVE_WAY_MAX)
    got_gw = fenced(dirty_ops())
    ok(set(got_gw[0].values()) == {"set"} and got_gw[1] == 1 and not (store().clone.parent / q.HELD_OWN).exists(),
       "  past GIVE_WAY_MAX in a row they go on, though the outbox never held them, and the row ends (%s)" % (got_gw,))
finally:
    os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now))
    q._PAST_BOUND.clear()

print("  S45 landing review, round 2: same-second renewal, a slow take, a scope store that does not resolve, named parts")
reset()
_, l_ss = tl.incumbent_take(q, SHOP, 7, "restack")
s_ss = store()
s_ss.do([{"op": "set", "key": "repo--x", "fields": {"tug": dict(l_ss["tug"], token="another")}, "actor": "sweep"}], "fixture", defer=False)
ok(not tl.incumbent_renew(q, SHOP, 7, l_ss) and entry()["tug"]["token"] == "another",
   "a claim replaced within the second it was taken in is lost, not kept")

reset()
real_fetch, slow_by = q.Fleet.fetch, []


def slow_fetch(self, *a, **k):
    if not slow_by:
        slow_by.append(1)
        os.environ["DISPATCH_QUEUE_NOW"] = str(now + 301)
    return real_fetch(self, *a, **k)


try:
    with _patch.object(q.Fleet, "fetch", slow_fetch):
        st_sl, l_sl = tl.incumbent_take(q, SHOP, 7, "stuck")
    ok(st_sl == "taken" and l_sl["tug"]["until"] == now + 301 + tl.INCUMBENT_TTL, "a claim runs from its write, not from before a slow read")
    tl.incumbent_drop(q, l_sl)
    os.environ["DISPATCH_QUEUE_NOW"] = str(now)
    real_do = q.Fleet.do

    def slow_do(self, ops, why, *a, **k):
        got = real_do(self, ops, why, *a, **k)
        if ": claim" in why:
            os.environ["DISPATCH_QUEUE_NOW"] = str(now + 301)
        return got
    with _patch.object(q.Fleet, "do", slow_do):
        st_sd, _ = tl.incumbent_take(q, SHOP, 7, "stuck")
    ok(st_sd == "unread" and not entry().get("tug"), "  one that was over before its write came back is unread, and dropped (%s)" % st_sd)
finally:
    os.environ["DISPATCH_QUEUE_NOW"] = str(now)

reset()
ok(tl.stores_for_repo(q, SHOP)[0] is not None, "a shared repo: every scope's store resolves")
git("-C", str(ten), "remote", "remove", "origin")
try:
    ok(tl.stores_for_repo(q, SHOP)[0] is None and tl.incumbent_take(q, SHOP, 7, "restack")[0] == "unread" and tl.claims(q, SHOP)["unreadable"],
       "  a scope's clone here with no origin is unread for a shared repo, never nothing held")
finally:
    git("-C", str(ten), "remote", "add", "origin", OWN)

reset()
p_np = tl.Pass(q, "shop", "g1", q.QUEUE_PROTOCOL, lambda d, e: 10, period=PERIOD, clock=lambda: now)
c_np = p_np.claim(p_np.look("repo--x"))
w_np = p_np.write(c_np.seen, {"op": "set", "fields": {"note": "e"}}, "effect", {"effect": {"op": "merge", "at": now, "pr": None}})
part_np = w_np.seen.receipt["effect"]
ok({k: part_np.get(k) for k in ("op", "repo", "pr", "branch")} == {"op": "merge", "repo": SHOP, "pr": 7, "branch": entry()["branch"]},
   "an open effect written with no repo, PR or branch takes its entry's (%s)" % (part_np,))
put("x", id="x2", job_id="j-next")
ok(tl.claims(q, SHOP)["prs"] == [7] and tl.incumbent_take(q, SHOP, 7, "restack")[0] == "held", "  so it holds the PR once another job has the key")
ok(tl._named_parts({"hold": {"state": "released"}, "other": {"a": 1}}, entry()) == {"hold": {"state": "released"}, "other": {"a": 1}},
   "  a closed part and any other part stay as given")

try:
    reset()
    put("y", pr=8), put("z", pr=9)
    mark_old = store().clone.parent / q.HELD_OWN
    start_waits(now)
    mark_old.write_text("%d\n" % (now - 4 * 3600))
    got_old = fenced(dirty_ops())
    ok(got_old == ({}, 0, all_said, 0) and int(mark_old.read_text()) == now, "a hold's mark hours old is an earlier row's: the write gives way (%s)" % (got_old,))
finally:
    os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now))
    q._PAST_BOUND.clear()

print("FAILED: %d" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

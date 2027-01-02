#!/usr/bin/env python3
"""S44 of docs/queue-root-cause-2026-12-15.md: the fence every write of the acting tug goes through (bin/tugland.py), on two
scratch queue refs (the fleet's and a confidential scope's own), through the real reducers.

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_tug_land.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import atexit
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_tug_land", QB)
tl, tp = common.load_source("dq_tugland", str(Path(QB).with_name("tugland.py"))), q.tugpublish()
atexit.register(lambda: [(CONFIG / "wharf-runs" / k).unlink() for k in ("tug-live", "tug-s1", "tug-s2") if (CONFIG / "wharf-runs" / k).exists()])
URL, OWN, CONFIG = str(T / "queue.git"), str(T / "tug-land-own.git"), Path(os.environ["REGATTA_CONFIG"])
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
ten = own(T / "tug-ten")
git("init", "-q", str(ten))
git("-C", str(ten), "remote", "add", "origin", OWN)
reg = own(T / "tug-land-repos.json")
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


START = {}   # the refs reset() leaves, built once by real writes and put back by name after


def reset():
    """A landing of `shop` on the fleet's ref, a live pass of this host's, a trial armed, every host on this protocol. The scope is
    `on`, its ten counted by ground(): a canary asks each landing's place too (test_tug_prove.py, 20)."""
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


def host_row(h, protocol=q.QUEUE_PROTOCOL):
    q.Hosts(URL).put(h, {"host": h, "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "protocol": protocol}, refresh=True)


def ground(scope="shop", gen="g1", count=lambda d, e: 10, protocol=q.QUEUE_PROTOCOL):
    fresh()
    return tl.Ground(q, scope, gen, protocol, count)


def down(*a, **k):
    raise q.Unreachable("no home")


def claim(by="laptop"):
    return {"op": "set", "fields": {"tug": {"by": by, "until": now + 2 * PERIOD}}}


def between(g, first=None, answer=None, after=None):
    """G's next push meets FIRST(), another writer's word, once, and AFTER() once it is made; ANSWER is said in place of
    what the home did."""
    real, ran = g.s.push, []

    def push(*a, **kw):
        if first and not ran:
            ran.append(1)
            first()
        got = real(*a, **kw)
        if after:
            after()
        return answer or got
    g.s.push = push


def refused(g, seen, why, words, **kw):
    was = git("--git-dir=" + (OWN if g.word == HEX else URL), "rev-parse", q.REF).stdout
    got = g.write(seen, claim(), "claim", **kw)
    ok(got.state == "refused" and words in got.said and was == git("--git-dir=" + (OWN if g.word == HEX else URL), "rev-parse", q.REF).stdout,
       "%s: refused, nothing written (%s)" % (why, got.said))


print("  one revision holds the move, its line and its receipt, and nothing else of the file or the entry changes")
reset()
turn(lambda d: tp.take_pass(dict(d, landings={"dock": {"other": 1}}), "dock", "buildbox", now, PERIOD, "d1", True))
s = store()
entries = s.read(s.fetch())
s.ships = (q._sha(s.git("hash-object", "-w", "--stdin", input='{"a": 1}\n'), "ships"), b"")
assert s.push(s.write(entries, "fixture"), s.log_base)[0] == "ok"
was, g = doc(), ground()
put("y")
g.write(g.look("repo--y"), claim(), "tug shop: another landing", {"spent": 1})
seen = g.look("repo--x")
got = g.write(seen, claim(), "tug shop: claimed", {"runs": {"500": "asked"}})
e, d = entry(), doc()
row = d["landings"]["shop"]["j-x#2"]
ok(got.state == "written" and e["tug"]["by"] == "laptop" and e["tug_receipt"] == {"key": "j-x#2", "rev": 1} and row["runs"] == {"500": "asked"},
   "written: the claim, the receipt under its scope, job and step, and the entry's reference (%s)" % got.said)
ok({k: v for k, v in d.items() if k != "landings"} == {k: v for k, v in was.items() if k != "landings"} and d["landings"]["dock"] == {"other": 1}
   and d["landings"]["shop"]["j-y#2"]["spent"] == 1, "the pass, the armed trial, this scope's other landing and another scope's rows stand")
ok(e["actor"] == "person" and e["queued_since"] == now - 9, "the entry keeps its actor and its queue time")
s = store()
line = [m for m in q.ref_moves(s, s.fetch(), 0) if m.get("op_id") == row["ops"][0]["id"]]
ok([(m["actor"], m["key"]) for m in line] == [("tick", s.name + ":repo--x")] and s.read(s.fetch()) and json.loads(s.ships[1])["a"] == 1,
   "its line names the pass as the actor and the receipt's own op, and the ships' file rides on")
got2 = g.write(got.seen, claim("again"), "tug shop: renewed", {"fix": 1})
row = doc()["landings"]["shop"]["j-x#2"]
ok(got2.state == "written" and row["rev"] == 2 and row["runs"] == {"500": "asked"} and row["fix"] == 1 and [o["by"] for o in row["ops"]] == ["tick", "tick"],
   "the next write starts from what the last one gave back, and clears no part it does not name")
refused(ground(), seen, "a writer that read before both", "moved")

print("  no pass, mode, rollout, protocol or count: dry")
reset()
for why, g, words in (("a pass that has ended", ground(gen="g0"), "another pass"), ("no released protocol", ground(protocol=None), "protocol"),
                      ("a host behind it", ground(protocol=q.QUEUE_PROTOCOL + 1), "buildbox"), ("a count nobody keeps", ground(count=lambda d, e: None), "not counted")):
    refused(g, g.look("repo--x"), why, words)
g = ground()
for why, change, words in (("a dry pass", lambda: lease(live=False), "dry"), ("one run out", lambda: lease(at=now - 2 * PERIOD), "no tug pass"),
                           ("the switch off", lambda: key("tug-live", "shop:off\n"), "off"), ("nothing armed", lambda: arm(None), "no rollout"),
                           ("no trial named", lambda: arm({"rollout": now}), "no trial")):
    change()
    refused(g, g.look("repo--x"), why, words)
    if why in ("the switch off", "one run out"):
        put(tug=claim()["fields"]["tug"])
        seen, back = g.look("repo--x"), {"op": "set", "actor": "sweep", "fields": {"tug": None}}
        for op, parts in (({"op": "unland", "fields": {"tug": None}}, None), ({"op": "set", "fields": {"tug": None, "head": None}}, None),
                          (claim(), None), (dict(back), {"spent": 0}), ({"op": "set", "fields": {}}, None), (dict(back, mover=True), None),
                          (dict(back, cohort={"doc": "docs/b.md", "step": "S9"}), None)):
            got = g.write(seen, op, "no release", parts, cleanup=True)
            ok(got.state == "refused" and entry()["state"] == "landing" and entry()["tug"], "  …a cleanup that does more than give back: refused (%s)" % op["op"])
        debt = g.s.ob_add({"op": "set", "key": "repo--x", "fields": {}})
        ok(g.write(seen, dict(back), "release", cleanup=True).state == "refused", "  …and one with an unsent op on the key")
        debt.unlink()
        put(tug={"by": "buildbox", "until": now + 9})
        ok(g.write(seen, dict(back), "release", cleanup=True).state == "refused" and entry()["tug"]["by"] == "buildbox", "  …and one over a successor's claim")
        put(tug=claim()["fields"]["tug"])
        got = g.write(seen, back, "release", cleanup=True)
        ok(got.state == "written" and not entry().get("tug") and got.seen.receipt["ops"][0]["by"] == "sweep", "  …what only gives back still goes, by its own actor")
    reset()
verdict = {"state": "verified", "id": "p", "since": now - 80, "until": now - 9, "result": "pass", "owed": [], "sent_until": 0, "at": now, "host": "laptop"}
key("tug-s1", "shop:pass\n")
turn(lambda d: tp.put(d, "shop", "s1", dict(verdict, rollout=now - 99)))
refused(ground(), ground().look("repo--x"), "one verdict of the two", "only one")
key("tug-s2", "shop:pass\n")
for more in ({"state": "writing"}, {"result": "fail", "owed": [now - 80]}):
    turn(lambda d, more=more: tp.put(d, "shop", "s2", dict(verdict, rollout=now - 99, **more)))
    refused(ground(), ground().look("repo--x"), "a second receipt that vouches for nothing (%s)" % list(more)[0], "s2")
turn(lambda d: tp.put(d, "shop", "s2", dict(verdict, rollout=now - 99)))
ok(ground().write(ground().look("repo--x"), claim(), "claim").state == "written", "two verified receipts of the armed rollout: written")
arm({"rollout": now - 50})
refused(g, g.look("repo--x"), "a pair from before the tug was turned off and on", "another rollout")
(CONFIG / "wharf-runs/tug-s1").unlink(), (CONFIG / "wharf-runs/tug-s2").unlink()

print("  every try asks again: what changes between two of them ends the write")
for why, first, words in (
        ("the brake", lambda: (key("tug-live", "shop:off\n"), put("y")), "off"),
        ("a host behind the protocol", lambda: (host_row("buildbox", 3), put("y")), "buildbox"),
        ("another mover's claim", lambda: put(tug={"by": "buildbox", "until": now + 9}), "tug"), ("another PR", lambda: put(pr=8), "pr"),
        ("another job", lambda: put(job_id="j-z"), "job_id"), ("another put", lambda: put(id="x2"), "(id"),
        ("another pass", lambda: lease("g2"), "another pass"), ("a new head", lambda: put(head="b" * 40), "head"),
        ("a next lease", lambda: put(lease_n=2), "lease_n"), ("a next step", lambda: put(step=3), "step"), ("a landing gone", lambda: put(state="parked"), "state"),
        ("a second scope over its repo", lambda: (reg.write_text(json.dumps({"scopes": dict(SCOPES, dock=SCOPES["shop"])})), put("y")), "scope"),
        ("another write of its receipt", lambda: ground().write(ground().look("repo--x"), dict(claim(), fields={"note": 1}), "note"), "receipt")):
    reset()
    g = ground()
    seen = g.look("repo--x")
    between(g, first)
    got = g.write(seen, claim(), "claim")
    ok(got.state == "refused" and words in got.said and (entry().get("tug") or {}).get("by") != "laptop", "%s: refused (%s)" % (why, got.said))
reset()
g = ground()
seen = g.look("repo--x")
between(g, lambda: put("y"))
ok(g.write(seen, claim(), "claim").state == "written" and entry("y"), "another entry's write in between: written on the next try, both kept")
reset()
g = ground()
seen = g.look("repo--x")
between(g, lambda: put(note=2))
got = g.write(seen, dict(claim(), cond={"note": None}), "claim")
ok(got.state == "refused" and not entry().get("tug"), "the op's own condition gone in between: refused (%s)" % got.said)
os.environ["DISPATCH_HOST"] = "buildbox"
refused(ground(), ground().look("repo--x"), "another host with this pass's own name", "another pass")
os.environ["DISPATCH_HOST"] = "laptop"
hosts, q.protocol_hosts = q.protocol_hosts, down
refused(ground(), ground().look("repo--x"), "live hosts that do not read", "do not read")
for why, change, words in (("the switch goes off", lambda: key("tug-live", "shop:off\n"), "off"),
                           ("the pass runs out", lambda: os.environ.update(DISPATCH_QUEUE_NOW=str(now + 2 * PERIOD + 9)), "no tug pass"),
                           ("an op of it is deferred", lambda: store().ob_add({"op": "set", "key": "repo--x", "fields": {}}), "outbox")):
    reset()
    g = ground()
    seen, q.protocol_hosts = g.look("repo--x"), lambda *a, change=change: (hosts(*a), change())[0]
    refused(g, seen, "%s while the hosts are read" % why, words)
    q.protocol_hosts = hosts
    os.environ["DISPATCH_QUEUE_NOW"] = str(now)

print("  what this host still owes, an answer that was lost, and a receipt that does not read")
reset()
g = ground()
seen, op = g.look("repo--x"), claim()
debt = g.s.ob_add({"op": "set", "key": "repo--x", "fields": {}})
refused(g, seen, "an unsent op on the key", "outbox")
debt.write_text("{")
refused(g, seen, "an outbox file that does not read", "outbox")
debt.unlink()
if os.getuid():   # root lists any folder
    reset()
    g = ground()
    seen, box = g.look("repo--x"), q.outbox_dir()
    g.s.ob_add({"op": "set", "key": "repo--x", "fields": {"note": "x"}, "op_id": "o9", "actor": "person", "at": now})
    os.chmod(box, 0o300)
    try:
        refused(g, seen, "an outbox folder this login may not list", "does not read whole")
    finally:
        os.chmod(box, 0o700)
    refused(g, seen, "  …the same one, listed again", "waits in this host's outbox")
    reset()
listing = q.outbox_files
for torn in (False, True):   # a flush sends another key's op between two looks at the outbox, or as one is read
    for when in ("between", "during"):
        g, sent, bad, calls = ground(), g.s.ob_add({"op": "set", "key": "repo--w", "fields": {}}), g.s.ob_add({}), []
        bad.write_text("{") if torn else bad.unlink()

        def files(d=None, when=when, sent=sent, calls=calls):
            calls.append(1)
            if when == "between" and len(calls) == 2:
                sent.unlink()
            got = listing(d)
            if when == "during" and len(calls) == 1:
                sent.unlink()
            return got
        q.outbox_files = files
        why = g._debt("repo--x")
        q.outbox_files = listing
        ok(why == ("this host's outbox does not read whole" if torn else None),
           "another key's op sent %s: %s" % (when, "the file that does not read still stops it" if torn else "no debt of this one"))
        for p in listing():
            p.unlink()
g = ground()
between(g, answer=("down", "cut"))
got = g.write(seen, op, "claim")
ok(got.state == "written" and doc()["landings"]["shop"]["j-x#2"]["rev"] == 1, "a push that landed and whose answer was cut is found (%s)" % got.said)
g = ground()
again = g.write(seen, op, "claim")
ok(again.state == "written" and doc()["landings"]["shop"]["j-x#2"]["rev"] == 1, "the same op handed in again is written once")
g.s.push = lambda *a, **k: ("down", "cut")
op = claim("late")
got = g.write(again.seen, op, "claim")
ok(got.state == "uncertain" and not g.s.ob_files(), "one that did not land is uncertain, and waits in no outbox")
g = ground()
g.s.fetch = down
ok(g.write(again.seen, op, "claim").state == "uncertain" and g.write(again.seen, claim("new"), "claim").state == "refused",
   "  …stays uncertain while the ref does not read, where a new op is refused")
last = ground().write(again.seen, op, "claim")
ok(last.state == "written" and entry()["tug"]["by"] == "late", "  …and goes with the same op")
for said in (("lost", "moved"), ("refused", "no")):
    g = ground()
    g.s.push = lambda *a, said=said, **k: said
    op = claim("never")
    ok([g.write(last.seen, op, "claim").state for _ in "12"] == ["refused"] * 2 and "tug_base" not in op and entry()["tug"]["by"] == "late",
       "the home's own no (%s): refused, and again" % said[0])
for why, after in (("claim", lambda: put(tug={"by": "buildbox", "until": now + 9})), ("receipt", lambda: ground().write(ground().look("repo--x"), dict(claim(), fields={"note": 1}), "note"))):
    reset()
    g, op = ground(), claim()
    between(g, answer=("down", "cut"), after=after)
    got = g.write(g.look("repo--x"), op, "claim")
    ok(got.state == "written" and got.seen is None and ground().write(ground().look("repo--x"), dict(claim(), op_id=op["op_id"]), "claim").seen is None,
       "found, but another writer moved the %s since: written, and nothing to go on from" % why)

g = ground()
last, op, real, n = g.look("repo--x"), claim("once"), g.s.fetch, []
g.write(last, op, "claim")
g.s.fetch = lambda *a, **k: n.append(1) or (real(*a, **k) if len(n) == 1 else down())
got = g.write(last, op, "claim")
ok(got.state == "written" and got.seen, "found by a try's own read: no second one is asked")
g = ground()
last, op, g.s.write = g.look("repo--x"), claim("full"), down
ok([g.write(last, op, "claim").state for _ in "12"] == ["refused"] * 2 and entry()["tug"]["by"] == "once", "a clone that cannot write: refused, no push was made")


def lost(landed=True, op=None):
    """(OP, SEEN), a claim by default, tried on `repo--x`: its answer cut and the read after it too; it LANDED, or did not."""
    g, op = ground(), op or claim()
    seen, fetch = g.look("repo--x"), g.s.fetch
    between(g, answer=("down", "cut"), after=lambda: setattr(g.s, "fetch", down))
    if not landed:
        g.s.push = lambda *a, **k: (setattr(g.s, "fetch", down), ("down", "cut"))[1]
    ok(g.write(seen, op, "claim", {"spent": 1}).state == "uncertain", "a claim whose answer and the read after it were cut: uncertain")
    g.s.fetch = fetch
    return op, seen


PROVE = {"op": "prove", "key": "repo--x", "proof": {"road": "pr-merged", "pr": 7, "by": "laptop", "head": HEAD, "sha": "c" * 40, "merge": "c" * 40}}
NEXT = {"id": "n1", "kind": "build", "branch": "claude/laptop/2026-12-24-x", "repo": str(T / "shop"), "from": "laptop", "needs": []}
reset()
op, seen = lost()
turn(lambda d: {k: v for k, v in d.items() if k != "landings"})
got = ground().write(seen, op, "claim", {"spent": 1})
ok(got.state == "uncertain" and entry()["tug"], "  …then its receipt dropped by an older writer: still uncertain (%s)" % got.said)
for landed in (True, False):
    reset()
    put(next=NEXT)
    op, seen = lost(landed)
    store().do([dict(PROVE, actor="sweep")], "merged", defer=False)
    got = ground().write(ground().look("repo--x"), op, "claim", {"spent": 1})
    ok((got.state, got.seen) == ("written" if landed else "refused", None) and entry()["step"] == 3 and not entry().get("tug"),
       "  …then the job's next step, looked at afresh: %s, and never on that step" % got.state)

print("  an op tried before goes on its first look's ground alone, whatever look it is handed back with")
PEER = {"by": "buildbox", "until": now + 9}
for why, landed, op, moved in (
        ("a claim that did not land, then a peer's", False, claim(), lambda: put(tug=PEER)),
        ("a park that did not land, then a new head", False, {"op": "unland", "code": "x", "why": "w"}, lambda: put(head="b" * 40)),
        ("one that did not land, then a write of the receipt alone", False, claim(),
         lambda: ground().write(ground().look("repo--x"), {"op": "set", "fields": {"note": 1}}, "note")),
        ("one that landed and left the newest writes, then a peer's", True, claim(), lambda: (turn(lambda d: dict(d, landings={"shop": {
            "j-x#2": dict(d["landings"]["shop"]["j-x#2"], rev=9, ops=[])}})), put(tug=PEER)))):
    reset()
    op, seen = lost(landed, op)
    moved()
    was = entry()
    for look in (seen, ground().look("repo--x")):
        got = ground().write(look, op, "again", {"spent": 1})
        ok(got.state == "refused" and "moved" in got.said and entry() == was, "%s: refused (%s)" % (why, got.said))
reset()
op, seen = lost(False)
put("y")
for parts in (None, {"spent": 2}):
    try:
        ground().write(seen, op, "again", parts)
        ok(False, "other parts than its first try's: taken")
    except ValueError:
        ok(not entry().get("tug"), "  …with other parts than its first try's: raised, nothing written")
ok(ground().write(ground().look("repo--x"), json.loads(json.dumps(op)), "again", {"spent": 1}).state == "written"
   and doc()["landings"]["shop"]["j-x#2"]["spent"] == 1, "nothing of it moved: a fresh look writes it once, its parts too")

CHANGES = q.fleet_changes
print("  a push still on its way keeps its op uncertain until the ref moves off the base it went out on")
for why, no, back in (("the brake", lambda g: key("tug-live", "shop:off\n"), lambda: key("tug-live", "shop:on\n")),
                      ("the home's own no", lambda g: setattr(g.s, "push", lambda *a, **k: ("refused", "no")), lambda: None),
                      ("a clone that cannot write", lambda g: setattr(g.s, "write", down), lambda: None),
                      ("the reducer's no", lambda g: setattr(q, "fleet_changes", lambda *a, **k: ([(False, "no")], [], [])), lambda: setattr(q, "fleet_changes", CHANGES))):
    for moved in (False, True):
        reset()
        g, op, held = ground(), claim(), []
        real, g.s.push = g.s.push, lambda *a, **k: (held.append((a, k)), ("down", "cut"))[1]
        seen = g.look("repo--x")
        ok(g.write(seen, op, "claim").state == "uncertain", "a push held on its way: uncertain")
        if moved:
            put("y")
        g2 = ground()
        no(g2)
        got = g2.write(seen, op, "claim")
        fresh()
        late = real(*held[0][0], **held[0][1])[0]
        back()
        ok((got.state, late == "ok", bool(entry().get("tug"))) == (("refused", False, False) if moved else ("uncertain", True, True)),
           "  …%s on the retry, the ref %s: %s, and the late push %s" % (why, "moved on" if moved else "as it was", got.state, "lands" if late == "ok" else "is refused"))
        if not moved:
            ok(ground().write(seen, op, "claim").state == "written" and doc()["landings"]["shop"]["j-x#2"]["rev"] == 1, "  …and the next retry finds it, written once")


class Cut(BaseException):
    """A deadline's alarm, as helm's `tug.bounded` raises it."""


def cut(g, lands, settling=False):
    """G's next push is cut while it waits, or answers `down` and the read that would settle it is (SETTLING); it LANDS
    first, or is held: [the push itself]."""
    held, real = [], g.s.push

    def push(*a, **k):
        held.append(lambda: real(*a, **k))
        if lands:
            held[-1]()
        if settling:
            g.s.fetch = push_cut
            return "down", "cut"
        raise Cut

    def push_cut(*a, **k):
        raise Cut
    g.s.push = push
    return held


for lands, settling, older in ((True, False, False), (False, False, False), (True, True, False), (False, True, False), (False, True, True)):
    reset()
    g, op = ground(), claim()
    seen = g.look("repo--x")
    if older:   # an earlier push of it was lost on a base the ref has left since
        g.s.push = lambda *a, **k: ("down", "cut")
        ok(g.write(seen, op, "claim").state == "uncertain", "the answer lost on an older base")
        put("y")
        g = ground()
    held = cut(g, lands, settling)
    try:
        g.write(seen, op, "claim")
        ok(False, "a cut push: answered")
    except Cut:
        pass
    g = ground()
    key("tug-live", "shop:off\n")
    if lands:
        g.s.fetch = down
    ok(g.write(seen, op, "claim").state == "uncertain" and (lands or held[0]()[0] == "ok") and entry()["tug"],
       "a deadline cut the %s%s: the retry is uncertain" % ("read after a lost push" if settling else "push", " once it had landed, and the ref does not read" if lands else " on its way, and the brake is off"))
    key("tug-live", "shop:on\n")
n, bad = 0, []
while n is not None:   # a cut at each line write() runs once its push's answer was lost
    reset()
    n, (g, op, left) = n + 1, (ground(), claim(), [n])
    seen, held, was = g.look("repo--x"), [], sys.gettrace()
    real, g.s.push = g.s.push, lambda *a, **k: (held.append((a, k)), ("down", "cut"))[1]

    def line(frame, event, arg, left=left, held=held):
        if event == "line" and held:
            left[0] -= 1
            if left[0] < 0:
                raise Cut
        return line
    sys.settrace(lambda frame, event, arg: line if frame.f_code is tl.Ground.write.__code__ else None)
    try:
        g.write(seen, op, "claim")
        lines, n = n - 1, None
    except Cut:
        pass
    finally:
        sys.settrace(was)
    key("tug-live", "shop:off\n")
    if ground().write(seen, op, "claim").state != "uncertain" or real(*held[0][0], **held[0][1])[0] != "ok":
        bad.append(n)
    key("tug-live", "shop:on\n")
ok(lines > 4 and not bad, "cut at any of the %d lines after a lost push, which then lands: the retry is uncertain (%s)" % (lines, bad))
reset()
g, op, held = ground(), claim(), []
seen = g.look("repo--x")
for n in (1, 2):
    real, g.s.push = g.s.push, lambda *a, **k: (held.append((real, a, k)), ("down", "cut"))[1]
    ok(g.write(seen, op, "claim").state == "uncertain", "the answer lost on base %d" % n)
    if n == 1:
        put("y")
        g = ground()
key("tug-live", "shop:off\n")
ok(ground().write(seen, op, "claim").state == "uncertain" and [p(*a, **k)[0] == "ok" for p, a, k in held] == [False, True], "  …the second may still land: uncertain, and it does")
key("tug-live", "shop:on\n")
for why, words in (("fetch", "does not read"), ("write", "clone")):
    reset()
    g = ground()
    seen = g.look("repo--x")
    between(g, lambda: (put("y"), setattr(g.s, why, down)))
    got = g.write(seen, claim(), "claim")
    ok(got.state == "refused" and words in got.said, "a lease lost for certain, then no %s: refused (%s)" % (why, got.said))
reset()
g, op, mine = ground(), claim(), {"runs": {500: "asked"}}
got = g.write(g.look("repo--x"), op, "claim", mine)
mine["runs"][501] = "asked"
ok(got.seen.receipt == doc()["landings"]["shop"]["j-x#2"], "the receipt handed back is the one on the ref, whatever its caller does to its parts")
reset()
g, op = ground(), claim()
seen = g.look("repo--x")
q.mark_ops([op], actor="tick")
g.s.fetch = down
ok(g.write(seen, op, "claim").state == "refused", "an op marked before its first try, the ref unread: refused, since nothing was sent")
g, blob = ground(), q.tug_blob
q.tug_blob = down
got = g.write(seen, claim(), "claim")
q.tug_blob = blob
ok(got.state == "refused" and "clone" in got.said, "a receipt this clone cannot store: refused, by that name (%s)" % got.said)

print("  a round in which the ships' hold moves the landing's rank too (ship-priority S2)")
for why, cond, state in (("an op refused", {"tug": {"by": "another"}}, "refused"), ("an op taken", {}, "written")):
    reset()
    e, s = entry(), store()
    entries = s.read(s.fetch())
    rows = {"ships": {q.branch_ship(e["repo"], e["branch"]): {"word": "high", "at": now, "by": "person"}}}
    s.ships = q.root_blob(s, json.dumps(rows) + "\n", "ships")
    assert s.push(s.write(entries, "fixture"), s.log_base)[0] == "ok"
    g = ground()
    got = g.write(g.look("repo--x"), dict(claim(), cond=cond), "claim", {"spent": 1})
    e, rows = entry(), doc().get("landings") or {}
    ok(got.state == state and e.get("priority") == "high" and bool(rows) == bool(e.get("tug")) == ("tug_receipt" in e) == (state == "written"),
       "%s: %s, the hold's rank written, a receipt only beside a claim (%s)" % (why, state, got.said))

    if state == "refused":
        g, op = ground(), dict(claim(), cond=cond)
        seen = g.look("repo--x")
        rows = {"ships": {q.branch_ship(e["repo"], e["branch"]): {"word": "low", "at": now + 1, "by": "person"}}}
        s = store()
        entries = s.read(s.fetch())
        s.ships = q.root_blob(s, json.dumps(rows) + "\n", "ships")
        assert s.push(s.write(entries, "fixture"), s.log_base)[0] == "ok"
        held = cut(g, False)
        try:
            g.write(seen, op, "claim")
            ok(False, "  …the hold's own push cut: nothing was raised")
        except Cut:
            ok(len(held) == 1 and "tug_base" not in op, "  …the hold's own push cut: the op, never in it, is not marked as sent")
        ok(ground().write(seen, op, "claim").state == "refused", "  …and handed in again it is refused, not uncertain")

print("  the same job and step put again keeps the reference; the next step gets neither it nor the old receipt")
for road in ("put", "resume"):
    reset()
    g = ground()
    got = g.write(g.look("repo--x"), claim(), "claim", {"spent": 1})
    got = g.write(got.seen, {"op": "unland", "code": "x", "why": "w"}, "park")
    e = entry()
    again = {f: e[f] for f in ("branch", "repo", "from", "kind", "finish")}
    op = {"op": "put", "entry": dict(again, tip="b" * 40, id="x2", state="queued", put_at=now + 5, actor="person", needs=[]), "person": True} if road == "put" else {
        "op": "resume", "names": ["x"], "repo": e["repo"], "branch": e["branch"], "copy_id": "r9", "tip": "b" * 40}
    store().do([dict(op, key="repo--x", actor="person")], road, defer=False)
    ok(e["state"] == "parked" and entry()["tip"] == "b" * 40 and ground().look("repo--x").receipt["spent"] == 1, "%s over its park: the receipt still reads" % road)
    turn(lambda d: {k: v for k, v in d.items() if k != "landings"})
    try:
        ground().look("repo--x")
        ok(False, "%s, then a dropped receipt: read as new" % road)
    except tp.Held as x:
        ok("gone" in str(x), "  …and one dropped after it is held")
reset()
put(kind="build", state="running", running_on="laptop", claimed_by="laptop", claimed_at=now - 50, started=now - 40, session="s-1", args=[], env={}, needs=[], finish=None)
g, e = ground(), entry()
got = g.write(g.look("repo--x"), claim(), "claim", {"spent": 0})
store().do([{"op": "resume", "key": "repo--x", "names": ["x"], "repo": e["repo"], "branch": e["branch"], "copy_id": "r9", "tip": "b" * 40, "from": "laptop",
             "actor": "person"}], "answer", defer=False)
g.write(g.look("repo--x"), claim("two"), "claim", {"spent": 1})
store().do([{"op": "requeue", "key": "repo--x", "host": "laptop", "at": now}], "end", defer=False)
ok(entry()["id"] == "r9" and entry()["tug_receipt"]["rev"] == 2 and ground().look("repo--x").receipt["spent"] == 1,
   "an answer held behind its run takes the receipt as the run left it")
for cut in (None, ("down", "cut")):
    reset()
    put(next=NEXT)
    g = ground()
    got = g.write(g.look("repo--x"), claim(), "claim", {"spent": 1})
    between(g, answer=cut)
    got = g.write(got.seen, dict(PROVE), "prove")
    e = entry()
    ok((got.state, got.seen, e["step"]) == ("written", None, 3) and "tug_receipt" not in e and ground().look("repo--x").receipt == {},
       "a merge that hands the key on%s: nothing to go on from, and step 3 starts clean" % (", its answer cut" if cut else ""))
reset()
g = ground()
g.write(g.write(g.look("repo--x"), claim(), "claim").seen, claim("again"), "claim")
whole = doc()
for why, broken in (("damaged", {"j-x#2": {"rev": "x"}}), ("dropped", {}), ("older", {"j-x#2": dict(whole["landings"]["shop"]["j-x#2"], rev=1)}), ("a table", [])):
    turn(lambda d, broken=broken: dict(d, landings={"shop": broken}))
    try:
        ground().look("repo--x")
        ok(False, "%s: read" % why)
    except tp.Held as x:
        ok("receipt" in str(x) and doc()["passes"] == whole["passes"], "%s: held, never begun again, the pass still read (%s)" % (why, x))

reset()
g = ground()
seen, s = g.look("repo--x"), store()
base = s.fetch()
entries = s.read(base)
s.tug = (q._sha(s.git("hash-object", "-w", "--stdin", input="{"), "torn"), b"{")
assert s.push(s.write(entries, "fixture"), base)[0] == "ok"
refused(g, seen, "a receipts file that does not read", "does not read")

print("  a confidential scope: its own ref alone")
reset()
put("h", ten, HIDDEN)
lease("h1", HEX, scope=HIDDEN)
arm({"rollout": now - 99, "trial": "t2"}, HEX, HIDDEN)
was, g = git("--git-dir=" + URL, "rev-parse", q.REF).stdout, ground(HIDDEN, "h1")
got = g.write(g.look("repo--h"), claim(), "claim")
ok(got.state == "written" and list(doc(HIDDEN)["landings"]) == [HEX] and was == git("--git-dir=" + URL, "rev-parse", q.REF).stdout,
   "written there under its marker, and the fleet's ref never moved (%s)" % (got.said,))
for why, repos in (("two scopes", {"dock": {"repos": [str(T / "dock"), str(ten)]}}), ("another scope", {"dock": {"repos": [str(ten)]}, HIDDEN: dict(SCOPES[HIDDEN], repos=[str(T / "eleven")])})):
    reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
    g = ground(HIDDEN, "h1")
    reg.write_text(json.dumps({"repos": {}, "scopes": dict(SCOPES, **repos)}))
    refused(g, got.seen, "its entry's repo in %s by now" % why, "scope")
reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
for why, torn in (("torn", (None, True)), ("absent", (None, False))):
    g, real = ground(HIDDEN, "h1"), common.read_registry
    seen, judge = g.look("repo--h"), g._behind

    def behind(judge=judge, torn=torn, real=real):
        common.read_registry = lambda *a, **k: torn
        try:
            return judge()
        finally:
            common.read_registry = real
    g._behind = behind
    refused(g, seen, "a registry %s for the hosts' read alone" % why, "the registry does not read")
for why, first in (("torn", (None, True)), ("absent", (None, False))):
    real, reads = common.read_registry, [first]
    common.read_registry = lambda *a, reads=reads, real=real, **k: reads.pop() if reads else real(*a, **k)
    try:
        ground(HIDDEN, "h1")
        ok(False, "a registry %s at the first read alone: a store was opened" % why)
    except tp.Held as x:
        ok(not reads and "registry" in str(x), "a registry %s at the first read alone: no ground, never the fleet's store for the scope's" % why)
    finally:
        common.read_registry = real
scopes = dict(SCOPES, **{"harbour-two": {"repos": [str(T / "eleven")], "confidential": True}})
reg.write_text(json.dumps({"repos": {}, "scopes": scopes}))
for i, (why, repo, mark, taken) in enumerate((
        ("spawned into an open scope's repo", T / "shop", {"spawn": True}, True), ("spawned into a repo of no scope", T / "loose", {"spawn": True}, True),
        ("confined to an open scope's repo", T / "shop", {"confined": True}, True), ("unmarked, of an open scope's repo", T / "shop", {}, False),
        ("spawned into another confidential scope's repo", T / "eleven", {"spawn": True}, False))):
    put("s%d" % i, repo, HIDDEN, **mark)
    g = ground(HIDDEN, "h1")
    try:
        got = g.write(g.look("repo--s%d" % i), claim(), "claim")
        done = g.write(got.seen, {"op": "set", "fields": {"tug": None}, "cond": {"tug": got.seen.entry["tug"]}}, "release", cleanup=True)
        ok(taken and (got.state, done.state) == ("written", "written"), "a landing %s: claimed and released in its scope's own store" % why)
    except tp.Held as x:
        ok(not taken and "scope" in str(x), "a landing %s: not this scope's to move" % why)
reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
put("s0", T / "shop", spawn=True)
ok(ground().look("repo--s0").entry["spawn"], "on the fleet's ref the mark changes nothing: its repo's scope alone judges")
put("h", ten)
try:
    ground().look("repo--h")
    ok(False, "its entry on the fleet's ref: read as shop's")
except tp.Held as x:
    ok("scope" in str(x), "its entry on the fleet's ref is not another scope's to move")
g.s.fetch = lambda *a, **k: (_ for _ in ()).throw(q.Unreachable("cannot read " + OWN))
got = g.write(got.seen, claim(), "claim")
ok(got.state == "refused" and "own.git" not in got.said, "a ref that does not read: refused, and the words name no repo of it")

print("FAILED: %d" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

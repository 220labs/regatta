#!/usr/bin/env python3
"""S29 of docs/queue-root-cause-2026-12-15.md: a tug verdict's publication (`dispatch-queue tug publish`) and the
receipt a reader asks for (`tug receipt`), on a scratch queue ref and a stand-in fleet of three hosts; the last cases
run the real `regatta limit` on this host and a peer behind a stand-in ssh.

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_tug_publish.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import argparse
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
q = common.load_source("dq_tug", QB)
tp = q.tugpublish()
URL = str(T / "queue.git")
QGIT = ["git", "--git-dir=" + URL]
S1, S2, LIVE = "wharf-runs/tug-s1", "wharf-runs/tug-s2", "wharf-runs/tug-live"
HOSTS = ("laptop", "buildbox", "node-a")
HIDDEN = "harbour-nine"
HEX = common.scope_marker(HIDDEN)[len(common.SCOPE_MARK):]
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    assert str(Path(p).resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return Path(p)


now = q.now()
reg = own(T / "tug-publish-repos.json")
reg.write_text(json.dumps({"repos": {}, "scopes": {"shop": {"repos": ["shop"]}, "dock": {"repos": ["dock"]},
                                                 HIDDEN: {"repos": ["nine"], "confidential": True}}}))
os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now), CLAUDE_REPOS_JSON=str(reg))
for name in common.UNATTENDED_NAMES + ("AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_LABEL", "DISPATCH_DEPTH", "SKIPPER_SCOPE",
                                       "WEEKLY_RUN", "DISPATCH_WIP_UNATTENDED"):
    os.environ.pop(name, None)
lines = {}      # the stand-in fleet: {host: {key: {word: value}}}
stale = set()   # hosts whose reader still answers its old value
during = []     # run once, inside the next set, before its write


def fake_limit(args, timeout):
    verb, key = args[:2]
    if verb == "set":
        assert args[3] == "--all" and args[4] == "--why" and args[5].startswith("window "), args
        for fn in during[:]:
            during.remove(fn)
            fn()
        w, v = args[2].split(":")
        for h in lines:
            lines[h].setdefault(key, {})[w] = v
        return 0, "", ""
    w = args[3]
    return 0, "".join("%s  %s  %s\n" % (key, h, "off  default (project %s) · last: none on record" % w if h in stale or w not in got.get(key, {})
                                        else "%s  live (project %s) · last: now" % (got[key][w], w)) for h, got in lines.items()), ""


def reset(rows=False, protocol=q.QUEUE_PROTOCOL):
    """An empty queue ref and fleet; ROWS: each host's row put again too, node-a's at PROTOCOL."""
    for ref in (q.REF,) + ((q.HOSTS_REF,) if rows else ()):
        subprocess.run(QGIT + ["update-ref", "-d", ref], capture_output=True)
    shutil.rmtree(own(q.qdir()), ignore_errors=True)
    q._FRESH.clear(); q._DOWN.clear()
    lines.clear(); stale.clear(); during.clear()
    lines.update({h: {} for h in HOSTS})
    for h in HOSTS if rows else ():
        q.Hosts(URL).put(h, {"host": h, "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [],
                             "protocol": protocol if h == "node-a" else q.QUEUE_PROTOCOL}, refresh=True)


def run(*args, env=None):
    q._FRESH.clear(); q._DOWN.clear()
    out, err = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, env or {}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = q.main(["tug"] + [str(x) for x in args])
    return rc, out.getvalue() + err.getvalue()


def publish(key=S1, scope="shop", result="pass", until=now - 60, rollout=now - 9000, more=(), env=None):
    return run("publish", key, "--project", scope, "--result", result, "--rollout", rollout, "--since", until - 600,
               "--until", until, "--why", "21 of 30 stops", *more, env=env)


def doc():
    r = subprocess.run(QGIT + ["show", "%s:%s" % (q.REF, tp.FILE)], capture_output=True)
    return tp.parse(r.stdout) if r.returncode == 0 else None


def tip():
    return subprocess.run(QGIT + ["rev-parse", "-q", "--verify", q.REF], capture_output=True, text=True).stdout.strip()


def s1(scope="shop"):
    return doc()["scopes"][scope]["s1"]


def dry(scope="shop", host="laptop"):
    """Why SCOPE is dry with HOST's switches, or None."""
    view = {"word": scope, "s1": lines[host].get(S1, {}).get(scope, "off"), "s2": lines[host].get(S2, {}).get(scope, "off")}
    return tp.dry_why(view, doc() or {})


def put(topic):
    q._FRESH.clear()
    q.Fleet(URL).do([{"op": "put", "key": "repo--" + topic, "entry": {
        "id": topic, "branch": "claude/laptop/2026-12-22-" + topic, "repo": str(T / "repo"), "state": "queued", "from": "laptop",
        "put_at": now}}], "put " + topic)


limit_stub = patch.object(q, "regatta_limit", fake_limit)
limit_stub.start()

print("  a publication, its pair, and what carries or drops the receipt")
reset(rows=True)
rc, out = publish()
row = (doc() or {}).get("scopes", {}).get("shop", {}).get("s1") or {}
ok(rc == 0 and row.get("state") == "verified" and row["result"] == "pass" and row["until"] == now - 60 and doc()["writing"] == {},
   "set on every host, read back, then verified; the key's lock is gone (%d %s)" % (rc, out.strip()))
rc2, _ = publish(S2, until=now - 30)
both = doc()["scopes"]["shop"]
ok(rc2 == 0 and both["s1"] == row and both["s2"]["until"] == now - 30 and dry() is None,
   "the other writer's receipt changes its own field alone, and the pair agrees")
put("m1")
ok(doc()["scopes"]["shop"] == both and "repo--m1" in q.Fleet(URL).entries(), "an ordinary put by this code keeps the receipts")
listing = subprocess.run(QGIT + ["ls-tree", tip()], capture_output=True, text=True).stdout
root = subprocess.run(QGIT + ["mktree"], input="".join(x + "\n" for x in listing.splitlines() if not x.endswith(tp.FILE)),
                      capture_output=True, text=True).stdout.strip()
old = subprocess.run(QGIT + ["commit-tree", root, "-m", "an older writer"], capture_output=True, text=True).stdout.strip()
subprocess.run(QGIT + ["update-ref", q.REF, old], check=True)
ok(doc() is None and "no receipt" in dry(), "a write by older code drops them, and the scope reads dry")
ok(run("receipt", "--project", "shop")[0] == 0, "  this host's own switches are off: nothing there to vouch for")

print("  what is refused, and writes nothing")
reset(rows=True, protocol=3)
before = tip()
rc, out = publish()
ok(rc == 2 and "node-a (protocol 3)" in out and "changed no verdict" in out and tip() == before and not lines["laptop"], "a live host on protocol 3 holds the first receipt (%s)" % out.strip())
q.Hosts(URL).put("node-a", {"host": "node-a", "at": now - 9 * 3600, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {},
                            "runs": [], "protocol": 3}, refresh=True)
gone = lines.pop("node-a")
rc, out = publish()
ok(rc == 0 and "2 live host(s)" in out, "  one unseen past the retire floor is not live and holds nothing (%d %s)" % (rc, out.strip()[-90:]))
lines["node-a"] = gone
reset(rows=True)
publish()
before, was = tip(), json.dumps(lines, sort_keys=True)
with patch.object(q, "regatta_limit", lambda args, timeout: (2, "", "limit: no road to node-a") if args[0] == "get" else 1 / 0):
    for more in ((), ("--dry-run",)):
        rc, out = publish(result="off", until=now - 30, more=more)
        ok(rc == 2 and "no road to node-a" in out and "changed no verdict" in out and tip() == before,
           "a live host with no road from here: named, before any write (%s)" % (more or ("publish",))[0])
q.Hosts(URL).put("node-a", {"host": "node-a", "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [],
                            "protocol": 3}, refresh=True)
rc, out = publish(result="fail", until=now - 30)
ok(rc == 2 and "changed no verdict" in out and doc()["scopes"]["shop"]["s1"]["state"] == "verified" and json.dumps(lines, sort_keys=True) == was,
   "a fail past a host that is behind: exit 2, and the pass still stands")
reset(rows=True)
publish()
before = tip()
for why, got in (("an unattended caller", publish(env={common.UNATTENDED_NAMES[0]: "x"})),
                 ("  a scope's skipper, its dry run too", publish(more=("--dry-run",), env={"SKIPPER_SCOPE": "shop"})),
                 ("an older window", publish(until=now - 120)), ("an older rollout", publish(rollout=now - 9999)),
                 ("a window still open", publish(until=now + 60)), ("one that starts before its rollout", publish(rollout=now - 70)),
                 ("the mode, which no report writes", publish(LIVE)), ("a result off the list", publish(result="unread")),
                 ("a miss report on a pass", publish(more=("--report", "owed")))):
    ok(got[0] == 2 and tip() == before, "%s (%d %s)" % (why, got[0], got[1].strip()[-110:]))
ok(publish(scope="nowhere")[0] == 2 and publish(scope=HIDDEN)[0] == 2 and run("receipt", "--project", "nowhere")[0] == 3 and tip() == before,
   "a scope the registry lacks, or a confidential one with no shared queue: refused, and its receipt reads could not tell")
rc, out = publish(until=now - 30, more=("--dry-run",))
ok(rc == 0 and tip() == before and "3 live host(s)" in out, "a dry run judges and writes nothing (%s)" % out.strip())

print("  two writers interleaved")
reset()
inner = []
during.append(lambda: inner.append(publish(scope="dock")))
rc, _ = publish()
ok(rc == 0 and inner[0][0] == 2 and "is being published from laptop" in inner[0][1] and "dock" not in doc()["scopes"],
   "a second scope's writer of the same key is refused while the first writes (%s)" % inner[0][1].strip()[-90:])
during.append(lambda: inner.append(publish(S2, scope="dock")))
rc, _ = publish(until=now - 50)
ok((rc, inner[1][0]) == (0, 0) and set(doc()["scopes"]) == {"shop", "dock"}, "  one of the other key goes through, and neither loses its receipt")


def taken_over():
    s = q.Fleet(URL)
    q.tug_change(s, lambda d: tp.lock(tp.unlock(d, S1, d["writing"][S1]["id"]), S1, "other", "buildbox", now), "a takeover")


during.append(taken_over)
rc, out = publish(until=now - 40)
ok(rc == 3 and "lock was lost" in out and doc()["scopes"]["shop"]["s1"]["state"] == "writing" and doc()["writing"][S1]["id"] == "other",
   "a writer whose lock another took verifies nothing and leaves that lock")
os.environ["DISPATCH_QUEUE_NOW"] = str(now + tp.LEASE_S + 1)
ok(publish(until=now - 40)[0] == 0 and dry() is None, "  a lock past its end is taken, and the same window's rerun is verified")
os.environ["DISPATCH_QUEUE_NOW"] = str(now)

print("  stale and partial read-back, a failed CAS, an interruption")
reset()
publish()
stale.add("node-a")
rc, out = publish(result="fail", until=now - 50, more=("--report", "owed"))
ok(rc == 3 and "node-a" in out and "buildbox" not in out and "not verified" in dry(), "a host that still reads its old value: exit 3, dry (%s)" % out.strip()[-60:])
stale.clear()
gone = lines.pop("buildbox")
rc, out = publish(result="fail", until=now - 50, more=("--report", "owed"))
ok(rc == 3 and "buildbox" in out and doc()["writing"] == {}, "  a live host with no answer at all: the same, the lock released")
lines["buildbox"] = gone
real_push, real_change, tries = q.Fleet.push, q.tug_change, []


def lose(self, commit, base, guard=None):
    tries.append(1)
    return ("lost", "stale info") if len(tries) in lost else real_push(self, commit, base, guard)


with patch.object(q.Fleet, "push", lose), patch.object(q.time, "sleep", lambda s: None):
    lost = {1, 3}
    rc, _ = publish(result="fail", until=now - 50, more=("--report", "owed"))
    ok(rc == 0 and doc()["scopes"]["shop"]["s1"]["state"] == "verified", "a round that loses the lease is made again from a fresh read")
    tries.clear()
    lost = set(range(3, 3 + q.HOSTS_PUT_TRIES))   # the lock and the invalidation land, the verification never does
    rc, _ = publish(result="fail", until=now - 45, more=("--report", "owed"))
ok(rc == 3 and doc()["scopes"]["shop"]["s1"]["state"] == "writing" and "not verified" in dry(), "  one that never lands leaves the receipt unverified")
with patch.object(q.Fleet, "push", lose), patch.object(q.time, "sleep", lambda s: None):
    tries.clear()
    lost = set(range(1, 1 + q.HOSTS_PUT_TRIES))
    before = tip()
    rc, out = publish(result="fail", until=now - 45, more=("--report", "owed"))
    ok(rc == 2 and "changed no verdict" in out and tip() == before, "  the lock's own round never landing: nothing written, and said")
    tries.clear()
    lost = set(range(4, 4 + q.HOSTS_PUT_TRIES))
    rc, out = publish(result="fail", until=now - 45, more=("--report", "owed"))
    ok(rc == 0 and "was not let go" in out and doc()["scopes"]["shop"]["s1"]["state"] == "verified" and S1 in doc()["writing"],
       "  an unlock that never lands: published, and the lock is said to run out by itself")


def landed_unsaid(self, commit, base, guard=None):
    st = real_push(self, commit, base, guard)
    tries.append(1)
    return ("down", "the answer was cut") if len(tries) == 3 else st


reset()
tries.clear()
with patch.object(q.Fleet, "push", landed_unsaid):
    rc, _ = publish()
ok(rc == 0 and doc()["scopes"]["shop"]["s1"]["state"] == "verified", "a verification that landed and whose answer was cut is read back and counts")


def cut():
    raise KeyboardInterrupt


during.append(cut)
told = io.StringIO()
real_err, sys.stderr = sys.stderr, told
try:
    q.tug_set(argparse.Namespace(since=now - 700, until=now - 100, rollout=now - 9000, result="fail", why="x", over=False), S2, "dock")
except KeyboardInterrupt:
    pass
finally:
    sys.stderr = real_err
ok("reads dry until it is published again" in told.getvalue() and "stays locked for" in told.getvalue(), "an interrupted write says what it leaves")
during.append(cut)
try:
    publish(result="fail", until=now - 45, more=("--report", "owed"))
except KeyboardInterrupt:
    pass
ok(doc()["scopes"]["shop"]["s1"]["state"] == "writing" and S1 in doc()["writing"] and publish(until=now - 50)[0] == 2,
   "an interruption between the write and its check reads dry, keeps the lock and still refuses an older window")

reset()
publish()


def read_cut(args, timeout):
    """The read-back alone interrupted: the `get` after the write."""
    if args[0] == "set":
        wrote.append(1)
    elif wrote:
        raise KeyboardInterrupt
    return fake_limit(args, timeout)


wrote, told, raised = [], io.StringIO(), False
real_out = contextlib.redirect_stderr
with patch.object(q, "regatta_limit", read_cut), patch.object(contextlib, "redirect_stderr", lambda _: real_out(told)):
    try:
        publish(result="fail", until=now - 45)
    except KeyboardInterrupt:
        raised = True
ok(raised and s1()["state"] == "writing" and doc()["writing"] == {} and "reads dry until it is published again" in told.getvalue()
   and "stays locked" not in told.getvalue() and publish(scope="dock")[0] == 0,
   "  one in the read-back lets the key go, since the write has ended, and says the scope is dry")

print("  a verdict whose receipt an older writer dropped, off by its own line")
reset()
publish(result="fail", more=("--report", "owed"))
publish(result="off", until=now - 40)
real_change(q.Fleet(URL), lambda d: {"writing": d["writing"]}, "an older writer")
view = {"word": "shop", "s1": "off", "s2": "off", "own": ["s1"]}
ok("own line with no receipt" in tp.dry_why(view, doc()) and tp.dry_why(dict(view, own=[]), doc()) is None, "it reads dry; two switches off by default do not")
before = tip()
for res in ("pass", "off"):
    rc, out = publish(result=res, until=now - 30)
    ok(rc == 2 and "--report none" in out and "--report owed" in out and tip() == before, "  the next %s is refused and told the way on (%d)" % (res, rc))
ok(publish(result="fail", more=("--report", "owed"))[0] == 0 and publish(result="off", until=now - 40)[0] == 0
   and s1()["owed"] == [now - 60] and publish(until=now - 30)[0] == 2, "  the fail published again owes its report again, past a later off")
ok(publish(result="off", until=now - 40, more=("--report", "none"))[0] == 0 and s1()["owed"] == [now - 60], "  `none` settles no report a receipt still owes")
real_change(q.Fleet(URL), lambda d: {"writing": d["writing"]}, "an older writer")
ok(publish(result="off", until=now - 40, more=("--report", "none"))[0] == 0 and s1()["owed"] == [] and publish(until=now - 30)[0] == 0,
   "  `--report none` publishes the off where none was owed, and then the pass is taken")
ok(publish(result="fail", until=now - 20, more=("--report", "none"))[0] == 2 and publish(result="off", until=now - 20, more=("--report", "owed"))[0] == 2,
   "  `none` goes with an off alone, `owed` with a fail alone")
for how in ("the receipt stands", "it is gone"):
    reset()
    publish(result="fail", more=("--report", "owed") if how == "it is gone" else ())
    publish(result="off", until=now - (40 if how == "it is gone" else 60))
    if how == "it is gone":
        real_change(q.Fleet(URL), lambda d: {"writing": d["writing"]}, "an older writer")
    before, was = tip(), json.dumps(lines, sort_keys=True)
    rc, out = publish(result="fail", more=("--report", "sent"))
    ok(rc == 2 and tip() == before and json.dumps(lines, sort_keys=True) == was, "  a `sent` that no owed report answers never turns an off into the fail (%s)" % how)
reset()
for until in (80, 60):
    publish(result="fail", until=now - until, more=("--report", "owed"))
real_change(q.Fleet(URL), lambda d: {"writing": d["writing"]}, "an older writer")
rc, out = publish(until=now - 20)
ok(rc == 2 and "the oldest window first" in out, "  two reports owed: the way on names their order (%d)" % rc)
seen = [publish(result="fail", until=now - until, more=("--report", "owed") + more) for until, more in ((80, ("--dry-run",)), (80, ()), (60, ()))]
ok([x[0] for x in seen] == [0, 0, 0] and ["earlier receipt is gone" in x[1] for x in seen] == [True, True, False] and s1()["owed"] == [now - 80, now - 60]
   and publish(until=now - 20)[0] == 2, "  published so, both are owed again; the first one, its dry run too, says what may be lost")
reset()
with patch.object(q.queue_blame(), "tug_view", lambda common, scope: {"s1": "off", "own": ["s1"]}):
    ok(publish()[0] == 2 and doc() is None, "  this host's own such line is enough")

print("  a confidential scope: its receipt in its own store, under its hex; the key's lock in the fleet's")
reset()
nine = own(T / "nine-queue.git")
subprocess.run(["git", "init", "-q", "--bare", str(nine)], check=True)
with patch.object(q, "shared_store", lambda name, r=None: (q.Scope(name, str(nine)), None)):
    during.append(lambda: inner.append(S1 in doc()["writing"]))
    rc, out = publish(scope=HIDDEN)
    seen = run("receipt", "--project", HEX, "--json")
    was = subprocess.run(["git", "--git-dir=%s" % nine, "rev-parse", q.REF], capture_output=True, text=True).stdout.strip()
    during.append(lambda: subprocess.run(["git", "--git-dir=%s" % nine, "update-ref", "-d", q.REF], check=True))
    lost_row = publish(scope=HIDDEN, until=now - 30)
    subprocess.run(["git", "--git-dir=%s" % nine, "update-ref", q.REF, was], check=True)
old_row = {"host": "node-a", "at": now - 9 * 3600, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "protocol": 3}
q.Hosts(URL).put("node-a", old_row, refresh=True)
q._FRESH.clear()
q.Scope(HIDDEN, str(nine)).do([{"op": "put", "key": "repo--n1", "entry": {
    "id": "n1", "branch": "claude/node-a/2026-12-22-n1", "repo": str(T / "repo"), "state": "queued", "from": "node-a", "put_at": now}}], "put n1")
with patch.object(q, "shared_store", lambda name, r=None: (q.Scope(name, str(nine)), None)):
    berth = publish(scope=HIDDEN, until=now - 20)
q.Hosts(URL).put("node-a", dict(old_row, at=now, protocol=q.QUEUE_PROTOCOL), refresh=True)
ok(berth[0] == 2 and "node-a (protocol 3)" in berth[1] and HIDDEN not in berth[1], "an older host that only the scope's own store has seen of late holds its receipt")
with patch.object(q, "shared_store", lambda name, r=None: (q.Scope(name, str(T / "harbour-nine-gone.git")), None)):
    unread = run("receipt", "--project", HEX)
ok(lost_row[0] == 3 and "its receipt changed while it ran" in lost_row[1], "its receipt dropped while the hosts were written: not verified, never refused")
ok(unread[0] == 3 and HEX in unread[1] and HIDDEN not in unread[1], "a store of it that does not answer is named by its hex, without git's text")
theirs = tp.parse(subprocess.run(["git", "--git-dir=%s" % nine, "show", "%s:%s" % (q.REF, tp.FILE)], capture_output=True).stdout)
ok(rc == 0 and inner[-1] is True and doc() == {"writing": {}} and theirs["scopes"][HEX]["s1"]["state"] == "verified",
   "locked on the fleet's ref, which holds no word of the scope; verified on its own")
ok(HIDDEN not in out + seen[1] + json.dumps(theirs) and lines["laptop"][S1] == {HEX: "pass"} and "receipt says pass" in seen[1],
   "  its name is printed and stored nowhere")

reset()
with patch.object(q, "regatta_limit", lambda args, timeout: (None, "", "killed after 900 s") if args[0] == "set" else fake_limit(args, timeout)):
    rc, out = publish()
ok(rc == 3 and "was cut" in out and "stays locked" in out and S1 in doc()["writing"],
   "a write cut at its bound: exit 3, and the lock runs out by itself, since a peer's ssh may still write")
rc, out = publish()
ok(rc == 2 and "already dry" in out, "  its rerun is refused, and never says that a verdict stands (%s)" % out.strip()[-120:])

print("  what one call cannot do is said, and costs no more than it must")
reset()
publish()
kept_row = s1()
with patch.object(q, "regatta_limit", lambda args, timeout: (2, "", "regatta limit: refused: nothing written") if args[0] == "set" else fake_limit(args, timeout)):
    rc, out = publish(until=now - 30)
    ok(rc == 2 and "nothing written" in out and s1() == kept_row and dry() is None and doc()["writing"] == {},
       "a pass `regatta limit` refused whole: exit 2, and the receipt it had is back")
    ok(publish(S2)[0] == 2 and set(doc()["scopes"]["shop"]) == {"s1"}, "  a scope with none has none again")
    for result in ("off", "fail"):
        publish_was = lines["laptop"][S1]["shop"]
        rc, out = publish(result=result, until=now - 30)
        ok(rc == 3 and "nothing written" in out and publish_was == "pass" and "not verified" in dry() and doc()["writing"] == {},
           "  a refused %s leaves the scope dry: the old pass does not outlive it" % result)
reset()
publish()
gone, before = lines.pop("buildbox"), tip()
for more in ((), ("--dry-run",)):
    rc, out = publish(until=now - 30, more=more)
    ok(rc == 2 and "buildbox" in out and tip() == before, "a pass with a live host that does not answer: refused before any write (%s)" % (more or ("publish",))[0])
rc, out = publish(result="off", until=now - 30, more=("--dry-run",))
ok(rc == 3 and "would end unverified" in out and "buildbox" in out and tip() == before, "  an off's dry run says how it would end")
lines["buildbox"] = gone
over = []


def far_limit(args, timeout):
    rc, out, err = fake_limit([x for x in args if x != "--over"], timeout)
    if args[0] == "set":
        over.append("--over" in args)
        return 3, out, "\n".join("regatta limit: " + x for x in (
            "could not reach attic (attic): timed out — its value is unchanged", "could not reach node-a (node-a): the answer was lost",
            "--over: %s on laptop: last set by x (could not reach cellar, not written)" % S1))
    return rc, out, err


with patch.object(q, "regatta_limit", far_limit):
    rc, out = publish(until=now - 30, more=("--over",))
    publish(until=now - 30)
ok(rc == 0 and "could not reach attic" in out and "keeps its earlier line, and reads dry where that is not pass" in out, "a host that is not live and was not written is named, exit 0")
ok("node-a (node-a)" not in out and "cellar" not in out, "  a live host just read back is not, nor what an earlier why quotes")
ok(tp.unwritten(["could not reach node-a (node-a): x", "K on Laptop: not written: y", "regatta limit: could not reach node (n): z"], ["node-a", "laptop"])
   == ["could not reach node (n): z"], "  by its whole name")
ok(tp.unwritten(["regatta limit: --all is %s; no road to attic, cellar (regatta/fleet-ssh names none)" % ", ".join("host-%03d" % i for i in range(60))], [])
   == ["no road to attic, cellar (regatta/fleet-ssh names none)"], "  hosts with no road are named however many the fleet has")
ok(over == [True, False], "  --over reaches `regatta limit set` when typed, and only then")
real_fetch, cuts = q.Fleet.fetch, []


def cut_fetch(self, *args, **kw):
    """The home's fetch failing as the real one does, down mark included, wherever CUTS names its turn."""
    if cuts:
        cuts[0] -= 1
        if cuts[0] == 0:
            cuts.pop(0)
            q._DOWN[self.down_key()] = (q.time.monotonic(), "timed out")
            raise q.Unreachable("the home did not answer")
    return real_fetch(self, *args, **kw)


with patch.object(q.Fleet, "fetch", cut_fetch), patch.object(q.time, "sleep", lambda s: None):
    during.append(lambda: cuts.append(1))
    rc, out = publish(until=now - 25)
ok("the earlier verdict stands no longer" in out and "may still stand" not in out, "past the write, the text never says the earlier verdict may stand")
ok(rc == 4 and doc()["writing"] == {}, "one failed fetch after the write: could not tell, and the key's lock is let go all the same (%s)" % out.strip()[-80:])
reset()
publish()
tries.clear()


def restore_unsaid(self, commit, base, guard=None):
    st = real_push(self, commit, base, guard)
    tries.append(1)
    if len(tries) != 3:   # the lock, the invalidation, then the row put back
        return st
    cuts.append(1)
    return "down", "the answer was cut"


with patch.object(q, "regatta_limit", lambda args, timeout: (2, "", "nothing written") if args[0] == "set" else fake_limit(args, timeout)), \
        patch.object(q.Fleet, "push", restore_unsaid), patch.object(q.Fleet, "fetch", cut_fetch), patch.object(q.time, "sleep", lambda s: None):
    rc, out = publish(until=now - 30)
ok(rc == 4 and "nothing written" in out and "may still stand" in out and "reads dry;" not in out and dry() is None and doc()["writing"] == {},
   "a refused pass whose old receipt went back unconfirmed: could not tell, never dry (%d)" % rc)
stale.add("node-a")
with patch.object(q.Fleet, "fetch", cut_fetch), patch.object(q.time, "sleep", lambda s: None):
    during.append(lambda: cuts.append(1))
    rc, out = publish(result="fail", until=now - 25)
ok(rc == 3 and "node-a" in out, "  with a host already known not to have it: exit 3, and that host is named (%d)" % rc)
stale.clear(); cuts.clear()
reset()
tries.clear()


def lock_unsaid(self, commit, base, guard=None):
    st = real_push(self, commit, base, guard)
    tries.append(1)
    if len(tries) > 1:
        return st
    cuts.append(1)
    return "down", "the answer was cut"


with patch.object(q.Fleet, "push", lock_unsaid), patch.object(q.Fleet, "fetch", cut_fetch), patch.object(q.time, "sleep", lambda s: None):
    rc, out = publish()
ok(rc == 4 and doc() == {"writing": {}} and not lines["laptop"], "a lock that landed and could not be confirmed is let go (%d)" % rc)
reset()
publish()
tries.clear()


def lock_cut(self, commit, base, guard=None):
    st = real_push(self, commit, base, guard)
    tries.append(1)
    if len(tries) == 1:
        raise KeyboardInterrupt
    return st


raised = False
with patch.object(q.Fleet, "push", lock_cut):
    try:
        publish(until=now - 30)
    except KeyboardInterrupt:
        raised = True
ok(raised and doc()["writing"] == {} and s1()["state"] == "verified" and publish(scope="dock")[0] == 0,
   "  one interrupted as it landed is let go too: no host was written, and another scope publishes")
real_read, tears = q.Fleet.read, []


def torn_read(self, sha):
    if tears:
        tears.pop()
        raise q.Torn("the queue did not read in 60 s")
    return real_read(self, sha)


def unsaid(turn):
    """A push whose TURN-th call lands with its answer cut, the read that should confirm it torn once."""
    n = []

    def push(self, commit, base, guard=None):
        st = real_push(self, commit, base, guard)
        n.append(1)
        if len(n) != turn:
            return st
        tears.append(1)
        return "down", "the answer was cut"
    return push


reset()
publish()
with patch.object(q, "regatta_limit", lambda args, timeout: (2, "", "nothing written") if args[0] == "set" else fake_limit(args, timeout)), \
        patch.object(q.Fleet, "push", unsaid(3)), patch.object(q.Fleet, "read", torn_read), patch.object(q.time, "sleep", lambda s: None):
    rc, out = publish(until=now - 30)
ok(rc == 4 and not tears and "nothing written" in out and "reads dry;" not in out and dry() is None and doc()["writing"] == {},
   "the same where the read that should confirm it is torn: could not tell (%d)" % rc)
reset()
with patch.object(q.Fleet, "push", unsaid(1)), patch.object(q.Fleet, "read", torn_read), patch.object(q.time, "sleep", lambda s: None):
    rc, out = publish()
ok(rc == 4 and not tears and doc() == {"writing": {}} and not lines["laptop"], "  and a lock so met is let go (%d)" % rc)

reset()
publish()
before = tip()
with patch.object(q.Fleet, "push", lambda self, commit, base, guard=None: ("refused", "remote: write access denied")):
    rc, out = publish(until=now - 30)
ok(rc == 2 and "write access denied" in out and "not let go" not in out and "changed no verdict" in out and tip() == before,
   "a home that refuses the push wrote nothing: exit 2, and no lock is said to stand (%d)" % rc)
real_change(q.Fleet(URL), lambda d: tp.lock(d, S1, "another", "buildbox", now), "another publication")
for more in (("--dry-run",), ()):
    rc, out = publish(until=now - 30, more=more)
    ok(rc == 2 and "being published from buildbox" in out, "a key another publication holds is refused, a dry run too (%s)" % (more or ("publish",))[0])

print("  an owed miss report, a rollback, a new rollout")
reset()
publish(result="fail", more=("--report", "owed"))
publish(S2)
ok("miss report" in dry() and publish(until=now - 30)[0] == 2, "an undelivered miss report holds the scope and refuses a later pass")
ok(publish(result="off", until=now - 40)[0] == 0 and s1()["owed"] == [now - 60], "  an off does not deliver it")
was = json.dumps(lines, sort_keys=True)
sent = publish(result="fail", more=("--report", "sent"))[0]
ok(sent == 0 and [s1()[k] for k in ("result", "until", "owed", "sent_until")] == ["off", now - 40, [], now - 60]
   and json.dumps(lines, sort_keys=True) == was, "  its own window's `sent` does, and leaves the off and every host as they are")
ok(publish(until=now - 40)[0] == 2
   and publish(until=now - 30)[0] == 0 and dry() is None, "  once sent, a newer window's pass is taken, the off window's own is not")
lines["node-a"][S1]["shop"] = "off"
ok(dry(host="laptop") is None and "receipt says pass" in dry(host="node-a"), "a line set back by hand on one host holds that host dry")
publish(rollout=now - 700, until=now - 20)
ok("different rollouts" in dry(), "a new rollout's first verdict does not pair with the old rollout's")
publish(S2, rollout=now - 700, until=now - 20)
ok(dry() is None, "  its second one does")

reset()
publish(result="fail", more=("--report", "owed"))
ok(publish(result="fail", until=now - 30, more=("--report", "sent"))[0] == 0 and "miss report" in dry(), "a later fail's `sent` does not deliver an earlier miss")
reset()
publish(result="fail", more=("--report", "owed"))
publish(result="fail", until=now - 30, more=("--report", "owed"))
ok(s1()["owed"] == [now - 60, now - 30] and publish(result="fail", until=now - 30, more=("--report", "sent"))[0] == 0
   and s1()["owed"] == [now - 60] and publish(until=now - 20)[0] == 2, "a second miss keeps the first one's report owed, and a pass waits for both")
ok(publish(result="fail", more=("--report", "sent"))[0] == 0 and s1()["owed"] == [] and publish(until=now - 20)[0] == 0,
   "  the older one is marked by its own window, and then the pass is taken")
reset()
publish(result="fail", more=("--report", "owed"))
publish(result="fail", more=("--report", "sent"))
ok(publish(result="fail", more=("--report", "owed"))[0] == 0 and s1()["owed"] == [] and dry() is None, "a miss published again after its delivery is not owed again")
reset()
publish(result="fail", more=("--report", "owed"))
ok(publish(result="off")[0] == 0 and publish(result="fail", more=("--report", "sent"))[0] == 0, "a fail rolled back to off, its report then sent")
before = tip()
rc, out = publish(result="fail", more=("--report", "sent"))
ok(rc == 0 and "nothing to mark" in out and tip() == before and s1()["result"] == "off" and lines["node-a"][S1]["shop"] == "off",
   "  the same line again changes nothing: the off stands on every host")
publish(result="off", until=now - 30)
ok(publish(result="fail", more=("--report", "sent"))[0] == 0, "  nor is it refused once a newer window has the receipt")
reset()
publish(result="fail", more=("--report", "owed"))
publish(result="fail", until=now - 30, more=("--report", "owed"))
publish(result="fail", until=now - 30, more=("--report", "sent"))
rc, out = publish(result="fail", until=now - 61, more=("--report", "sent"))
ok("still owed: %d" % (now - 60) in out and "already" not in out and s1()["owed"] == [now - 60], "a mistyped window is told what is still owed (%d)" % rc)
for how in ("one host dark", "refused by `regatta limit`"):
    reset()
    publish(result="fail", more=("--report", "owed"))
    gone = lines.pop("node-a") if how == "one host dark" else None
    with patch.object(q, "regatta_limit", (lambda args, timeout: (2, "", "nothing written") if args[0] == "set" else fake_limit(args, timeout))
                      if gone is None else fake_limit):
        off = publish(result="off")[0]
    if gone is not None:
        lines["node-a"] = gone
    was = json.dumps(lines, sort_keys=True)
    rc, out = publish(result="fail", more=("--report", "sent"))
    ok((off, rc) == (3, 0) and "marked the miss report" in out and json.dumps(lines, sort_keys=True) == was
       and [s1()[k] for k in ("state", "result", "owed")] == ["writing", "off", []] and publish(result="off")[0] == 0,
       "a `sent` marks its report alone past an unverified off of the same window (%s)" % how)
reset()
gone = lines.pop("node-a")
publish(result="fail", more=("--report", "owed"))
rc, out = publish(result="fail", more=("--report", "sent"))
ok(rc == 3 and "marked as sent" in out and (s1()["state"], s1()["owed"], s1()["sent_until"]) == ("writing", [], now - 60),
   "a delivery is kept while its own window's verdict cannot be verified")
lines["node-a"] = gone
reset()
publish(result="fail", more=("--report", "owed"))
before = []


def overtaken(s, change, why):
    """Another publication of the same window invalidates the row between the caller's read and its CAS round."""
    if not before:
        before.append(1)
        real_change(q.Fleet(URL), lambda d: tp.put(d, "shop", "s1", dict(d["scopes"]["shop"]["s1"], state="writing")), "another")
    return real_change(s, change, why)


with patch.object(q, "tug_change", overtaken):
    rc, out = publish(result="fail", more=("--report", "sent"))
ok(rc == 2 and "marked the" not in out and s1()["owed"] == [now - 60], "a `sent` whose round finds nothing to mark says so, never `marked` (%d)" % rc)


def dropped(s, change, why):
    real_change(q.Fleet(URL), lambda d: {"writing": d.get("writing", {})}, "an older writer")
    return real_change(s, change, why)


reset()
publish(result="fail", more=("--report", "owed"))
with patch.object(q, "tug_change", dropped):
    rc, out = publish(result="fail", more=("--report", "sent"))
ok(rc == 2 and "receipt is gone" in out, "  one whose receipt went meanwhile names that")
reset()
during.append(lambda: real_change(q.Fleet(URL), lambda d: {"writing": d["writing"]}, "an older writer"))
rc, out = publish(result="fail", more=("--report", "sent"))
ok(rc == 3 and "changed while it ran" in out and "marked as sent" not in out, "  and exit 3 never says a report is marked where the receipt is gone")
reset()
with patch.object(q.queue_blame(), "tug_view", lambda common, scope: {"s1": "fail", "own": ["s1"]}):   # this host's own
    rc, out = publish()
    ok(rc == 2 and "its receipt is gone" in out and publish(result="off")[0] == 2 and doc() is None and publish(result="fail")[0] == 0
       and publish(until=now - 30)[0] == 0, "a fail whose receipt an older writer dropped refuses a pass, and an off, until it is published again")
reset()
lines["buildbox"][S1] = {"shop": "fail"}
rc, out = publish()
ok(rc == 2 and "buildbox reads fail and its receipt is gone" in out and doc() is None, "  the same where another live host reads that fail and this one missed it")
reset(rows=True)
lines["attic"] = {S1: {"shop": "fail"}}
ok(publish()[0] == 0, "  a host that is not live holds nothing with its old fail")
reset()
gone = lines.pop("buildbox")
rc, out = publish(result="off")
ok(rc == 2 and "buildbox" in out and doc() is None and publish(result="fail")[0] == 3, "  an off waits for a dark host that may hold one, a fail does not")
lines["buildbox"] = gone
reset()
publish()
lines.update({h: {S1: {"shop": "pass"}} for h in ("laptop", "node-a")}, buildbox={S1: {"shop": "fail"}})   # the fail reached one host
real_change(q.Fleet(URL), lambda d: {"writing": d.get("writing", {})}, "an older writer")
gone = lines.pop("buildbox")
seen = [publish(result="fail", until=now - 40, more=("--report", "owed")), publish(result="fail", until=now - 40)]
ok(seen[0][0] == 3 and "buildbox cannot be read now: it may hold a fail" in seen[0][1] and "oldest window first" in seen[0][1]
   and "may hold a fail" not in seen[1][1], "  but it says that one may be owed a report, once: with a receipt again it says nothing")
lines["buildbox"] = gone

print("  a receipt's own write keeps the rest of the ref, and a lock outlasts both calls it covers")
reset()
put("m3")
s = q.Fleet(URL)
s.do([{"op": "claim", "key": "repo--m3", "host": "laptop", "job": "j1", "at": now}], "claim m3")
q._FRESH.clear()


def rest():
    listing = subprocess.run(QGIT + ["ls-tree", "-r", q.REF], capture_output=True, text=True).stdout.splitlines()
    return [x for x in listing if not x.endswith(tp.FILE)]


was = rest()
publish()
ok(was == rest() and any("queue/repo--m3" in x for x in was) and any("\tlog/" in x for x in was), "every entry and log line is as it was (%d files)" % len(was))
ok(tp.LEASE_S > 2 * tp.CHILD_S, "the lock is longer than a write and its read-back together")

print("  a host that is not verified is named with why")
reset()
HELD = "regatta limit: %s on buildbox: not written: its live layer there does not read as lines; repair or remove that file by hand first" % S1


def held_limit(args, timeout):
    """buildbox's live file is empty: the write leaves it out and says so, and its reader refuses it."""
    rc, out, err = fake_limit(args, timeout)
    if args[0] == "set":
        lines["buildbox"].pop(S1, None)
        return 3, out, HELD
    return 3, "".join("%s  buildbox  ?  its reader refuses the config as merged (exit 2) · last: now\n" % S1 if "  buildbox  " in x else x + "\n"
                      for x in out.splitlines()), err


with patch.object(q, "regatta_limit", held_limit):
    seen = [publish(result="fail"), publish(until=now - 30)]
ok(seen[0][0] == 3 and "repair or remove that file by hand first" in seen[0][1] and "its reader refuses the config" in seen[0][1] and "laptop (" not in seen[0][1],
   "exit 3 says what the write and the read-back said of it, and of no other host (%s)" % seen[0][1].strip()[-200:])
ok(seen[1][0] == 2 and "buildbox (reads ?, its reader refuses the config" in seen[1][1], "  a pass refused for it says so too")
ok(tp.named("", S1, [], ["node-a"]) == ["node-a (no answer)"], "  one with no row at all: no answer")
STORED = ("%s on Node-A: the line is stored, but that host's registry does not read or does not list the scope, so it reads off "
          "there: repair that registry, never unset the line" % S1)
ok(tp.named("", S1, ["regatta limit: " + STORED, "regatta limit: %s on node-ab: written, but x" % S1, "regatta limit: --over: %s on node-a: last set by x" % S1],
            ["node-a"]) == ["node-a (no answer; %s)" % STORED], "  a line stored where the registry lacks the scope: repair it, and no line of another host")

print("  one host's answer, as `regatta limit get` prints it")
HEAD = S1 + "  node-a  pass  "
for want, state in (([], "live (project shop) · last: set 1 h ago (window 1-2: x)"),
                    ([], 'live (project shop) · last: now ("was off · last: none on record")'),
                    (["node-a"], "live (project shop); not read back (no regatta checkout there) · last: now"),
                    (["node-a"], "config (project shop) · last: now"), (["node-a"], "live (*:) (project shop) · last: now")):
    ok(tp.unread_hosts(HEAD + state, S1, "shop", "pass", ["node-a"]) == want, "%s: %s" % ("read" if not want else "not read", state[:75]))
for want, state in (([], "pass  live (project shop)"), ([], "off  live (project shop); its reader reads off"), (["node-a"], "?  could not reach node-a: x"),
                    (["node-a"], "pass  live (project shop); its reader reads nothing"),
                    (["node-a"], "pass  live (project shop); not read back (no regatta checkout there)")):
    ok(tp.dark_hosts(S1 + "  node-a  " + state + " · last: now", S1, ["node-a"]) == want, "%s now: %s" % ("dark" if want else "answers", state[:60]))
row = {"id": "a", "rollout": 1, "since": 1, "until": 2, "result": "pass", "at": 2, "host": "laptop"}
rows = "%s  node-a  FAIL  live (project shop) · last: now\n%s  buildbox  OFF  live (project shop) · last: now\n" % (S1, S1)
ok(tp.reads_fail(rows, S1, ["node-a", "buildbox"]) == ["node-a"] and tp.own_offs(rows, S1, "shop", ["node-a", "buildbox"]) == ["buildbox"],
   "a line set by hand in capitals is read as its reader reads it")
mine = tp.invalidate({}, "shop", "s1", row, "", [], [])
for call in (lambda: tp.verify(mine, "shop", "s1", dict(row, id="b"), 3), lambda: tp.restore(mine, "shop", "s1", "b", None)):
    try:
        call()
        ok(False, "another publication's row was taken for its own")
    except tp.Held:
        ok(True, "another publication's row is neither verified nor put back")

print("  the file itself")
for text in (b"{", b"[]", b'{"scopes": {"shop": []}}', b'{"scopes": {"shop": {"s1": {"state": "verified"}}}}', b'{"writing": {"k": {"until": "x"}}}'):
    try:
        tp.parse(text)
        ok(False, "%r reads" % text)
    except ValueError:
        pass
blob = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input=b"{", capture_output=True).stdout.decode().strip()
s = q.Fleet(URL)
base = s.fetch()
entries = s.read(base)
s.git("hash-object", "-w", "--stdin", input="{")
s.tug = (blob, b"{")
s.push(s.write(entries, "a torn receipts file"), base)
put("m2")
rc, out = run("receipt", "--project", "shop")
ok("repo--m2" in q.Fleet(URL).entries() and rc == 3 and "does not read" in out and publish(until=now - 10)[0] == 4,
   "a torn file holds no put and carries on; the scope and its writers read it as could not tell")

print("  the real `regatta limit`: this host and a peer")
limit_stub.stop()
ok(q.regatta_limit(["list"], 0.01)[0] is None, "a call past its bound is killed and says so")
slow, pidfile = own(T / "tug-core"), own(T / "tug-child.pid")
(slow / "bin").mkdir(parents=True, exist_ok=True)
(slow / "bin/regatta").write_text("import subprocess, time\np = subprocess.Popen(['sleep', '60'])\nopen(%r, 'w').write(str(p.pid))\ntime.sleep(60)\n" % str(pidfile))



def orphan():
    return subprocess.run(["ps", "-o", "stat=", "-p", pidfile.read_text()], capture_output=True, text=True).stdout.strip() if pidfile.exists() else "no pid file"


with patch.object(common, "__file__", str(slow / "hooks/common.py")):
    for bound in (3, 10, 30):   # a loaded runner may take longer to start it: only a call that got as far as its child counts
        got = q.regatta_limit(["set"], bound)
        if pidfile.exists() and pidfile.read_text():
            break
    child = orphan()
    ok(got[0] is None and child[:1] in ("", "Z"), "  and its own children with it (%r)" % child)
    for end, said in (("os.kill(os.getpid(), 9)", "signal 9"), ("sys.exit(130)", "interrupted")):
        own(pidfile).unlink(missing_ok=True)
        (slow / "bin/regatta").write_text("import os, subprocess, sys\nn = subprocess.DEVNULL\np = subprocess.Popen(['sleep', '60'], stdout=n, stderr=n)\n"
                                          "open(%r, 'w').write(str(p.pid))\n%s\n" % (str(pidfile), end))
        got, child = q.regatta_limit(["set"], 60), orphan()
        ok(got[0] is None and said in got[2] and child[:1] in ("", "Z"), "  one that ends by %s is a cut call too, its children killed (%r %r)" % (said, got, child))
peer = own(T / "tug-peer")
peer.mkdir(exist_ok=True)
ssh = own(T / "tug-ssh")
ssh.write_text('#!/bin/sh\nwhile [ "$1" != -- ]; do shift; done\nshift 2\nHOME="%s" REGATTA_CONFIG="%s" LIMIT_HOST=buildbox DISPATCH_HOST=buildbox exec sh -c "$1"\n' % (peer, peer))
ssh.chmod(0o755)
(peer / "home").write_text(str(Path(QB).resolve().parents[3]) + "\n")
fleet_ssh = own(common.CONFIG / "regatta" / "fleet-ssh")
kept = fleet_ssh.read_text() if fleet_ssh.exists() else None
fleet_ssh.parent.mkdir(parents=True, exist_ok=True)
fleet_ssh.write_text("buildbox:buildbox\n")
HOSTS = ("laptop", "buildbox")
reset(rows=True)
env = {"REGATTA_SSH": str(ssh), "LIMIT_HOST": "laptop"}
try:
    rc, out = publish(env=env, more=("--why", "x" * 1200))   # a refusal below quotes it whole
    ok(rc == 0 and [(d / "live" / S1).read_text() for d in (common.CONFIG, peer)] == ["shop:pass\n"] * 2,
       "the line on both hosts, read back by each one's reader (%d %s)" % (rc, out.strip()[-300:]))
    rc, out = run("receipt", "--project", "shop", "--json", env=env)
    ok(rc == 0 and json.loads(out)["receipts"]["s1"]["result"] == "pass", "  `tug receipt` reads this host's switch beside it (%s)" % out.strip()[-120:])
    rc, out = publish(result="fail", until=now - 30, env=dict(env, REGATTA_SSH="/usr/bin/false"))
    ok(rc == 3 and "buildbox" in out, "  a peer out of reach is named and nothing is verified (%s)" % out.strip()[-160:])
    publish(until=now - 28, env=env, more=("--over",))
    rc, out = publish(result="fail", until=now - 25, env=dict(env, CLAUDE_CODE_SESSION_ID="another-session"))
    ok(rc == 3 and "--over" in out and "not verified" in tp.dry_why({"word": "shop", "s1": "pass", "s2": "off"}, doc()),
       "  another session's fail over a pass set today: refused, dry, and the way on is said (%s)" % out.strip()[-200:])
    rc, out = publish(until=now - 20, env=dict(env, REGATTA_SSH="/usr/bin/false"), more=("--dry-run",))
    ok(rc == 2 and "none can be read now from buildbox" in out, "  a pass is refused while it is out of reach (%s)" % out.strip()[:160])
finally:
    for p in (common.CONFIG / "live" / S1, fleet_ssh):
        own(p).unlink(missing_ok=True)
    if kept is not None:
        fleet_ssh.write_text(kept)
reg.unlink()
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

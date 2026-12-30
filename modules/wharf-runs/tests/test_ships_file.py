#!/usr/bin/env python3
"""ship-priority S1 (docs/ship-priority-2026-12-26.md): ships.json, each ship's priority word, rides on every write of
a store's queue ref, the fleet's and a scope's alike. Nothing here writes a row through a verb: the file is put by hand.
Its `born` (ship-order S1), which every write brings up to date, is left out of the comparison; test_ship_priority.py has its cases.
idea-start S6: idea-receipts.json rides beside it, each case held for both. Its bytes are the ships' and one more, so that
neither file can stand in for the other.

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_ships_file.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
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
q = common.load_source("dq_ships", QB)
CTX = ["--cap", "3", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(Path(QB).parent / "dispatch")]
KEY = "repo--m1"
WORDS = b'{"ships": {"0f0f": {"word": "high", "at": 7}},\n "a later field": [1]}\n'   # not as this code would dump it
TORN = b'{"ships": {"0f0f": \xff'
CARRIED = (q.SHIPS_FILE, q.IDEA_FILE)
now = q.now()
os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now))
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    assert str(Path(p).resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return Path(p)


def git(url, *args, data=None):
    return subprocess.run(["git", "--git-dir=" + url, *args], input=data, capture_output=True)


def root(url):
    """{name: tree line} of the queue ref's root."""
    return {x.split("\t")[1]: x for x in git(url, "ls-tree", q.REF).stdout.decode().splitlines()}


def held(url):
    """The bytes ships.json holds, WORDS for a file of its fields and `born`, None for no file or `born` alone; both files' where
    the ideas' are not those and one more."""
    ships, ideas = (r.stdout if r.returncode == 0 else None for r in (git(url, "show", "%s:%s" % (q.REF, n)) for n in CARRIED))
    if ships and ships.startswith(b'{"') and ships != TORN:
        doc = json.loads(ships)
        if "born" in doc:
            del doc["born"]
            ships = WORDS if doc == json.loads(WORDS) else ships if doc else None
    return ships if ideas == (None if ships is None else ships + b" ") else [ships, ideas]


def by_hand(url, body):
    """The queue ref's tree with ships.json at BODY's bytes and the ideas' at held()'s, or without them for None, committed by no code of the queue's."""
    rows = {n: x for n, x in root(url).items() if n not in CARRIED}
    if body is not None:
        for n, data in zip(CARRIED, (body, body + b" ")):
            blob = git(url, "hash-object", "-w", "--no-filters", "--stdin", data=data).stdout.decode().strip()
            rows[n] = "100644 blob %s\t%s" % (blob, n)
    tree = git(url, "mktree", data="".join(x + "\n" for x in rows.values()).encode()).stdout.decode().strip()
    commit = git(url, "commit-tree", tree, "-m", "by hand").stdout.decode().strip()
    assert git(url, "update-ref", q.REF, commit).returncode == 0
    q._FRESH.clear()


def entry(url):
    return json.loads(git(url, "show", "%s:queue/%s.json" % (q.REF, KEY)).stdout or b"{}")


def put(topic):
    return {"op": "put", "key": "repo--" + topic, "entry": {
        "id": topic, "branch": "claude/laptop/2026-12-27-" + topic, "repo": str(T / "repo"), "state": "queued",
        "from": "laptop", "put_at": now, "queued_at": now, "priority": "normal"}}


def writes(make, old):
    """[(name, a call that writes the store)]: every kind of write, in an order each can take. OLD: the host it retires,
    by the owner's word in the fleet's store and by freeing what that host held in a scope's, which keeps no register."""
    record = {"retired": True, "at": now, "who": "owner", "why": "sold", "from": "laptop"}

    def do(op, why):
        q._FRESH.clear()
        return make().do([op], why, defer=False)
    def retire():
        s = make()
        return q.reconcile_scope_retirements(s, {old: record}) if isinstance(s, q.Scope) else \
            do({"op": "retire", "host": old, "record": record}, "retire " + old)
    return [
        ("a put", lambda: do(put(old), "put " + old)),
        ("the old host's claim", lambda: do({"op": "claim", "key": "repo--" + old, "host": old, "at": now - 40 * 86400, "job": "j0", "cond": {"id": old}}, "claim")),
        ("a claim", lambda: do({"op": "claim", "key": KEY, "host": "laptop", "at": now, "job": "j1", "cond": {"id": "m1"}}, "claim m1")),
        ("a sweep's hand-back", lambda: do({"op": "requeue", "key": KEY, "host": "laptop", "at": now, "by": "laptop", "why": "lid"}, "sweep")),
        ("a tug change", lambda: q.tug_change(make(), lambda d: dict(d, passes={}), "tug")),
        ("a retirement", retire),
    ]


shutil.rmtree(own(q.qdir()), ignore_errors=True)
for kind, name in (("the fleet's store", None), ("a scope's store", "harbour-nine")):
    url = str(own(T / ("ships-%s.git" % (name or "fleet"))))
    subprocess.run(["git", "init", "-q", "--bare", url], check=True)
    make = (lambda u=url: q.Fleet(u)) if name is None else (lambda u=url, n=name: q.Scope(n, u))
    print("  " + kind)
    make().do([put("m1")], "put m1", defer=False)
    ok(held(url) is None, "no file: a write makes no word")
    s = make()
    s.read(s.fetch())
    ok(set(q.ship_doc(s)) == {"born"}, "  and it reads as no rows")
    for what, body, old in (("a file put by hand", WORDS, "oldbox"), ("a torn one", TORN, "rustbox")):
        q.Hosts(url).put(old, {"host": old, "at": now - 40 * 86400, "load": {}, "mem": {}, "limits": {}, "headroom": {},
                               "slots": {}, "runs": [], "protocol": 5}, refresh=True)   # a retirement judges its last sample
        by_hand(url, body)
        ranks = entry(url).get("priority")
        for write, call in writes(make, old):
            before = git(url, "rev-parse", q.REF).stdout
            call()
            ok(git(url, "rev-parse", q.REF).stdout != before and held(url) == body, "%s outlives %s whole" % (what, write))
        ok(ranks == entry(url).get("priority") == "normal", "  and moves no rank")
        s = make()
        ok(KEY in s.read(s.fetch()) and {f: v for f, v in q.ship_doc(s).items() if f != "born"} == (json.loads(body) if body == WORDS else {}),
           "  its document reads" if body == WORDS else "  it reads as no rows, and holds no entry back")
        by_hand(url, None)
    for n, odd in enumerate((b"", b"[1]", b"null", b"[" * 200000)):
        by_hand(url, odd)
        before = git(url, "rev-parse", q.REF).stdout
        s = make()
        s.do([put("odd%d" % n)], "put odd%d" % n, defer=False)   # a key each: a put of one the queue holds writes nothing
        s.read(s.fetch())
        ok(git(url, "rev-parse", q.REF).stdout != before and held(url) == odd and q.ship_doc(s) == {}, "%r is carried, and reads as no rows" % odd[:4])
    s = make()   # one store that read the file, then writes after it went: its old pair must not come back
    s.read(s.fetch())
    by_hand(url, None)
    was, before = root(url), git(url, "rev-parse", q.REF).stdout
    s.do([{"op": "set", "key": KEY, "fields": {"note": "x"}}], "set", defer=False)
    ok(git(url, "rev-parse", q.REF).stdout != before and held(url) is None and set(was) | {q.SHIPS_FILE} == set(root(url)), "the words taken away stay away: the root holds the names it had (%s)" % ", ".join(sorted(was)))
    by_hand(url, TORN)
    s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}, "why": "done"} for k, e in s.entries().items()], "empty", defer=False)
    ok(not s.entries() and "queue" not in root(url) and held(url) == TORN, "a write that empties the queue keeps it (%s)" % sorted(s.entries()))
    s.do([put("again")], "put again", defer=False)
    ok(len(s.entries()) == 1 and held(url) == TORN, "  and so does the first put after it")

print("  the real sweep, over the fleet's store and a scope's")
url, far, home = str(own(T / "queue.git")), str(own(T / "ships-nine.git")), own(T / "ships-nine-queue")
for ref in (q.REF, q.HOSTS_REF):   # the suite's own store, as an earlier case left it
    git(url, "update-ref", "-d", ref)
shutil.rmtree(own(q.qdir()), ignore_errors=True)
q._FRESH.clear()
subprocess.run(["git", "init", "-q", "--bare", far], check=True)
subprocess.run(["git", "clone", "-q", far, str(home)], check=True, capture_output=True)
reg = own(T / "ships-repos.json")
reg.write_text(json.dumps({"repos": {str(T / "repo"): {"hosts": ["laptop"]}, str(home): {}}, "scopes": {"harbour-nine": {
    "confidential": True, "repos": [str(T / "repo"), str(home)], "berths": ["laptop"], "queue_repo": str(home)}}}))
before = {}
for u, make in ((url, lambda: q.Fleet(url)), (far, lambda: q.Scope("harbour-nine", far))):
    make().do([put("m1")], "put m1", defer=False)
    make().do([{"op": "claim", "key": KEY, "host": "laptop", "at": now - 9 * 3600, "job": "gone", "cond": {"id": "m1"}}], "claim m1", defer=False)
    by_hand(u, WORDS)
    before[u] = git(u, "rev-parse", q.REF).stdout
r = subprocess.run([sys.executable, QB, "sweep", *CTX], capture_output=True, text=True, env=dict(os.environ, CLAUDE_REPOS_JSON=str(reg)))
for u, whose in ((url, "the fleet's"), (far, "the scope's")):
    ok(r.returncode == 0 and git(u, "rev-parse", q.REF).stdout != before[u] and held(u) == WORDS,
       "a sweep that writes %s store keeps the file (%d %s)" % (whose, r.returncode, r.stderr[-200:]))

print("  what a host says, and what a strict read takes")
ok(q.QUEUE_PROTOCOL >= q.SHIPS_PROTOCOL == 5, "this code's row says it carries the file")
ok(q.protocol_ready({"a": {"at": now, "protocol": 5}, "b": {"at": now, "protocol": 4}}, {}, q.SHIPS_PROTOCOL, now)[0] is False,
   "a live host on the tug's protocol is behind it")
ok({n.encode() for n in CARRIED} <= set(q.STRICT_META), "a strict read judges the file's mode")
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

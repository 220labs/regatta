#!/usr/bin/env python3
"""S2 of docs/evolve-any-node-build-2026-12-27.md: lib/cycles.py and `dispatch-queue cycles`, the cycle store, on scratch
homes: the fleet's, a confidential scope's own, and this host's folder.

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_cycles.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_cycles", QB)
import cycles as cy   # beside siderefs, on the path dispatch-queue set

HOME, OWN, URL = T / "cycles.git", T / "cycles-own.git", T / "queue.git"
N, H = 6, 3600
HIDDEN, ALONE, STRAY, AWAY = "harbour-nine", "harbour-ten", "harbour-two", "harbour-six"
WEEK = "2026-W53"
DUE, CLOSE, DEADLINE = (cy.instant(x) for x in ("2027-01-02T15:00:00Z", "2027-01-04T05:00:00Z", "2027-01-04T10:00:00Z"))
SLOT = ("--due", "2027-01-02T15:00:00Z", "--close", "2027-01-04T05:00:00Z", "--deadline", "2027-01-04T10:00:00Z")
NOW = DUE + 60
hosts = ["host%d" % i for i in range(N)]
os.environ["DISPATCH_QUEUE_NOW"] = str(NOW)   # the prune reads the clock: these weeks stay this year's
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    assert str(Path(p).resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return Path(p)


def git(home, *args, input=None):
    e = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    r = subprocess.run(["git", "--git-dir=%s" % home] + list(args), input=input, capture_output=True, env=e)
    assert r.returncode == 0, r.stderr
    return r.stdout.decode().strip()


def tip(home=HOME):
    return git(home, "for-each-ref", "--format=%(objectname)", cy.REF)


def plant(files, home=HOME):
    """The ref holds FILES ({path: text}) as another writer would have left them."""
    e = dict(os.environ, GIT_INDEX_FILE=str(T / "cycles.index"))
    own(T / "cycles.index").unlink(missing_ok=True)
    for path, text in files.items():
        blob = git(home, "hash-object", "-w", "--stdin", input=text.encode())
        subprocess.run(["git", "--git-dir=%s" % home, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, path)], check=True, env=e)
    tree = subprocess.run(["git", "--git-dir=%s" % home, "write-tree"], check=True, capture_output=True, text=True, env=e).stdout.strip()
    git(home, "update-ref", cy.REF, git(home, "commit-tree", tree, "-m", "planted"))


def store(i=0):
    """Host I's store: a clone of its own, as each host has."""
    s = cy.ref_store(q, str(HOME))
    s.clone = T / ("cycles-clone-%d" % i) / "clone.git"
    return s


def key(scope):
    return "pass." + scope, WEEK


def putter(scope, i=0, due=DUE, close=CLOSE):
    return cy.put(*key(scope), hosts[i], NOW, due, close, DEADLINE)


def go(i, scope, rule):
    return stores[i].change(*key(scope), rule)


def said(title, got, want):
    names = [s.word for s in got]
    counts = {w: names.count(w) for w in names}
    ok(counts == want, "%s %s" % (title, "" if counts == want else "%s, not %s" % (counts, want)))


def all_at_once(scope_of, rule_of):
    with ThreadPoolExecutor(N) as ex:
        return list(ex.map(lambda i: go(i, scope_of(i), rule_of(i)), range(N)))


def cid(i, n=1):
    return "%08x%08x" % (i, n)


def claims(i, n=1, t=NOW, **kw):
    return cy.claim(cid(i, n), hosts[i], t, **kw)


git(T, "init", "-q", "--bare", str(own(HOME)))
stores = [store(i) for i in range(N)]
real_sleep, cy.time.sleep = cy.time.sleep, lambda s: real_sleep(s / 10)
stores[0].reason("x")   # the credential scan loads here, once, and not from six threads at a time
silent = {"live": lambda h: False, "proof": "none"}   # the host's row says silent, whatever the pass itself does


def prototype():
    print("the prototype's twenty-six rules, each host on a clone of its own")
    said("six clocks put one key at once", all_at_once(lambda i: "alpha", lambda i: putter("alpha", i)), {"created": 1, "exists": 5})
    said("six berths claim it at once", all_at_once(lambda i: "alpha", claims), {"claimed": 1, "busy": 5})
    hi = hosts.index(go(0, "alpha", putter("alpha")).entry["claim"]["host"])
    other = (hi + 1) % N
    said("the others try to end it", [go(i, "alpha", cy.end(cid(i), "complete", NOW)) for i in range(N) if i != hi], {"not-mine": 5})
    said("a clock puts again while it runs", [go(0, "alpha", putter("alpha", due=DUE + 60))], {"exists": 1})
    said("a hand pass beside the live claim", [go(other, "alpha", claims(other, 2, hand=True))], {"busy": 1})
    said("a second start on the holder's own host", [go(hi, "alpha", claims(hi, 2, hand=True))], {"busy": 1})
    said("the holder's own start asks again", [go(hi, "alpha", claims(hi))], {"mine": 1})
    said("the holder ends it with its receipt", [go(hi, "alpha", cy.end(cid(hi), "complete", NOW))], {"ended": 1})
    got = all_at_once(lambda i: "alpha", lambda i: putter("alpha", i))
    said("six clocks put the same cycle again", got, {"exists": 6})
    ok(got[0].entry["due"] == DUE, "  …and its instants are its first putter's")
    said("six berths claim the ended entry", all_at_once(lambda i: "alpha", claims), {"ended": 6})

    go(0, "beta", putter("beta"))
    go(0, "beta", claims(0, 9))
    late = NOW + cy.LEASE_S
    said("six berths take over a dead claim at once", all_at_once(lambda i: "beta", lambda i: claims(i, t=late, proof="none")), {"claimed": 1, "busy": 5})

    go(0, "gamma", putter("gamma"))
    go(0, "gamma", claims(0))
    said("a failed pass frees its entry, with a wait", [go(0, "gamma", cy.free(cid(0), "login full", NOW, 600))], {"freed": 1})
    said("six berths claim inside the wait", all_at_once(lambda i: "gamma", lambda i: claims(i, 2, t=NOW + 599)), {"not-yet": 6})

    go(0, "delta", putter("delta"))
    go(0, "delta", claims(0))
    said("a host whose own pass died claims again", [go(0, "delta", claims(0, 2, t=late, proof="none"))], {"claimed": 1})
    said("the dead pass wakes: it may not end or free", [go(0, "delta", cy.end(cid(0), "complete", late)),
                                                       go(0, "delta", cy.free(cid(0), "woke", late))], {"not-mine": 2})

    go(0, "epsilon", putter("epsilon"))
    go(0, "epsilon", claims(0))
    go(0, "epsilon", cy.beat(cid(0), NOW + 2 * H - 600))
    said("a host row gone old beside a beating pass", [go(1, "epsilon", claims(1, t=NOW + 2 * H, **silent))], {"busy": 1})
    said("the row and the beat both an hour old", [go(1, "epsilon", claims(1, t=NOW + 3 * H - 600, **silent))], {"claimed": 1})

    early = DUE - 3 * cy.DAY
    said("a hand start before the slot puts, then claims", [go(0, "zeta", putter("zeta")), go(0, "zeta", claims(0, t=early, hand=True))],
         {"created": 1, "claimed": 1})

    go(0, "eta", putter("eta"))
    go(0, "eta", claims(0, t=CLOSE - 600))
    said("past the close a live claim runs on", [go(1, "eta", cy.lapse(hosts[1], CLOSE + 60, "none"))], {"stands": 1})
    over = CLOSE + cy.LEASE_S
    said("a dead one is not taken over, it is ended", [go(1, "eta", claims(1, t=over, proof="none")), go(1, "eta", cy.lapse(hosts[1], over, "none"))],
         {"closed": 1, "ended": 1})
    go(0, "theta", putter("theta"))
    said("a queued entry past its close, asked by hand", [go(0, "theta", claims(0, t=CLOSE, hand=True))], {"closed": 1})

    go(0, "iota", putter("iota"))
    got = []
    for n in range(3):
        go(0, "iota", claims(0, n))
        got.append(go(0, "iota", cy.free(cid(0, n), "the same failure", NOW, 0)))
    said("the third failed try ends the entry", got, {"freed": 2, "failed": 1})
    said("an ended entry reopened by hand, then claimed", [go(0, "iota", cy.reopen("put right", NOW)), go(0, "iota", claims(0, 7, hand=True))],
         {"reopened": 1, "claimed": 1})

    go(0, "kappa", putter("kappa"))
    got = [go(0, "kappa", claims(0, n, t=NOW + n * (cy.LEASE_S + 1), proof="none")) for n in range(4)]
    said("three dead holders: the fourth start ends the entry", got, {"claimed": 3, "ended": 1})
    ok(not got[3].ok and got[3].entry["end"]["receipt"] == "failed" and len(got[3].entry["tries"]) == 3, "  …failed, and claims nothing")

    go(0, "lambda", putter("lambda"))
    for n in range(2):
        go(0, "lambda", claims(0, n))
        go(0, "lambda", cy.free(cid(0, n), "the same failure", NOW, 0))
    go(0, "lambda", claims(0, 2))
    x = go(1, "lambda", claims(1, t=late, proof="complete"))
    ok((x.word, x.ok, x.entry["end"]["receipt"]) == ("ended", False, "complete"), "two frees and a death, the dead pass's receipt in git")
    said("six writers, six keys, at once", all_at_once(lambda i: "s%d" % i, lambda i: putter("s%d" % i, i)), {"created": 6})
    rows = stores[0].list()
    ok(len(rows) == 17 and not [r for r in rows if r["state"] == "torn"], "seventeen entries, each whole")
    ok(git(HOME, "rev-list", "--count", cy.REF) == "1" and "alpha" not in git(HOME, "log", "-1", "--format=%B", cy.REF),
       "one orphan commit holds them, and its message names no scope")


def rules():
    print("what the design adds to them")
    e = go(0, "mu", putter("mu")).entry
    ok(set(e) == {"v", "job", "cycle", "state", "due", "close", "deadline", "put_by", "put_at", "tries", "wrote"}, "a fresh entry holds these words alone")
    go(0, "mu", claims(0))
    dead = go(1, "mu", claims(1, t=NOW + cy.LEASE_S))
    ok((dead.word, dead.ok) == ("dead", False) and dead.entry["claim"]["id"] == cid(0), "a dead claim is not taken before the proof was asked")
    ok(go(1, "mu", claims(1, t=NOW + cy.LEASE_S, proof="held")).entry["end"]["receipt"] == "held", "  …and a receipt it found ends the entry, no pass")
    go(0, "nu", putter("nu"))
    go(0, "nu", claims(0))
    late = NOW + cy.LEASE_S
    ok(go(0, "nu", cy.mine(cid(0), late)).word == "not-mine" and go(0, "nu", claims(0, t=late, proof="none")).word == "not-mine",
       "a lease that ran out: not its own to record, nor its id's to claim again")
    ok(go(0, "nu", cy.beat(cid(0), late)).ok and go(0, "nu", cy.mine(cid(0), late)).ok, "  …until a beat renews it, nobody having taken it")
    before = go(0, "nu", cy.beat(cid(0), NOW)).entry["claim"]["until"]
    ok(before == late + cy.LEASE_S, "  …and a clock that stepped back shortens nothing")
    go(0, "chi", putter("chi"))
    go(0, "chi", claims(0))
    far, bound = NOW + 365 * 86400, DEADLINE + cy.LEASE_S
    ok(go(0, "chi", cy.beat(cid(0), far)).word == "not-mine" and go(0, "chi", cy.beat(cid(0), bound - 1)).entry["claim"]["until"] == bound,
       "a clock far ahead renews nothing, and no beat holds a claim over a lease past the deadline")
    ok(go(0, "chi", cy.beat(cid(0), NOW + 60)).entry["claim"]["until"] == bound and go(1, "chi", cy.lapse(hosts[1], bound, "none")).entry["end"]["receipt"] == "failed",
       "  …so what a wrong clock wrote is ended all the same")
    a, b = "a" * 64, "b" * 64
    done = go(0, "nu", cy.end(cid(0), "quiet", late, {"manifest": a, "baseline": b}))
    again = go(0, "nu", cy.end(cid(0), "quiet", late + 5, {}))
    ok(done.entry["end"]["manifest"] == a and again.ok and again.entry == done.entry, "an end holds its hashes, and said twice is one end")
    ok(not go(0, "nu", cy.end(cid(0), "complete", late)).ok, "  …by another word it is none")
    go(0, "xi", putter("xi"))
    go(0, "xi", claims(0))
    go(0, "xi", cy.free(cid(0), "half", NOW))
    ok(go(0, "xi", cy.free(cid(0), "half", NOW)).word == "freed" and len(go(0, "xi", putter("xi")).entry["tries"]) == 1, "a free said twice is one try")
    ok(go(0, "xi", claims(0, 2, t=NOW + 5, hand=True)).word == "claimed", "a hand sets a failed try's wait aside")
    go(0, "omicron", putter("omicron"))
    ok(go(0, "omicron", cy.lapse(hosts[0], CLOSE - 1, "none")).word == "stands" and go(0, "omicron", cy.lapse(hosts[0], CLOSE)).word == "unproven",
       "a queued entry stands to its close, then waits for the proof")
    ok(go(0, "omicron", cy.lapse(hosts[0], CLOSE, "none", reasons={"host1": "no clone"})).entry["end"]["reasons"] == {"host1": "no clone"},
       "  …and ends `none` with each berth's reason")
    ok(go(0, "omicron", cy.reopen("again", CLOSE)).word == "closed", "nothing reopens past the close")
    go(0, "psi", putter("psi"))
    go(0, "psi", claims(0))
    go(0, "psi", cy.free(cid(0), "x", NOW, 0))
    go(0, "psi", claims(0, 2))
    go(0, "psi", cy.end(cid(0, 2), "held", NOW))
    go(0, "psi", cy.reopen("again", NOW))
    ok([go(0, "psi", claims(0, n)).word for n in (1, 2, 3)] == ["not-mine", "not-mine", "claimed"], "an old start's id claims nothing after a reopen, a new one does")
    go(0, "upsilon", putter("upsilon"))
    go(0, "upsilon", claims(0))
    go(0, "upsilon", cy.free(cid(0), "the login was full", NOW))
    x = go(0, "upsilon", cy.lapse(hosts[0], CLOSE, "none")).entry
    ok((x["end"]["receipt"], x["end"]["why"]) == ("none", "no try ended with a receipt before the close"), "  …and one that was tried is not said to be claimed by nobody")
    go(0, "pi", putter("pi"))
    go(0, "pi", cy.skip(hosts[1]))
    ok(go(1, "pi", claims(1, hand=True)).word == "skipped" and go(2, "pi", claims(2)).ok, "a skipped host claims nothing, by hand either; another does")
    kept = go(0, "iota", putter("iota")).entry["ends"][0]
    ok(kept["receipt"] == "failed" and len(kept["tries"]) == 3 and kept["reopened"] == "put right", "a reopened entry keeps its end and its tries")
    home = "/".join(("", "srv", "x"))
    ok(cy.words("no clone at %s, ask crew@shore\n$(rm) of Harbour-Nine" % home, (HIDDEN,)) == "no clone at ask (rm) of", "a reason loses its paths, addresses and private names")
    for text, private in (("the pass of **harbour**-nine held it", HIDDEN), ("harbour_-nine failed", HIDDEN), ("harbour /x nine failed", HIDDEN),
                          ("acme corp failed", "acme corp"), ("x" * (cy.WHY_MAX - 7) + " acme corp", "acme corp"), ("big-harbour is full", "big_harbour"), ("big_harbour is full", "big_harbour"), ("harbour_nine failed", HIDDEN),
                          ("harbournine failed", HIDDEN), ("HarbourNine failed", HIDDEN), ("big-harbour is full", "bigharbour"), ("r&d failed", "r&d"), ("the acme+corp login", "acme+corp")):
        said_ = cy.words(text, (private,))
        ok(cy._fold(private)[:6] not in cy._fold(said_) and re.sub("[^a-z]", "", private) not in said_ and cy.words(said_, (private,)) == said_, "  …in any spelling: %s" % text[-40:])
    ok(cy.words("the login was full") == "the login was full", "  …and a plain one stands")
    shape = "ghp_" + "a1B2" * 9
    ok([stores[0].reason(x) for x in ("it printed " + shape, "x" * (cy.WHY_MAX - 9) + " " + shape, "exit 1")] == [cy.NO_REASON, cy.NO_REASON, "exit 1"],
       "a reason with a credential's shape goes whole, cut or not")
    for scope in ("a--b", "a-"):
        ok(cy.named(cy.name_of(*key(scope))) == key(scope), "the file of scope %s is read back as its own" % scope)
    go(0, "rho", putter("rho"))
    go(0, "rho", claims(0))
    x = go(1, "rho", claims(1, t=NOW + cy.LEASE_S, proof="quiet", hashes={"manifest": a}))
    ok(x.entry["end"]["receipt"] == "quiet" and x.entry["end"]["manifest"] == a, "an end by the proof's word holds the receipt's hashes")
    try:
        claims(1, proof="none", hashes={"manifest": a})
        ok(False, "a hash with no receipt is refused")
    except cy.Bad:
        ok(True, "a hash with no receipt is refused")
    for bad in (("pass.Alpha", WEEK), ("sweep.alpha", WEEK), ("pass.a/b", WEEK), ("pass.alpha", "2027-W53"), ("pass.alpha", "2026-W00"), ("pass.alpha", "2026-53")):
        try:
            cy.name_of(*bad)
            ok(False, "a job or a cycle off the closed patterns: %s" % (bad,))
        except cy.Bad:
            pass
    for name, args in (("out of order", (CLOSE, DUE, DEADLINE)), ("another week's", (DUE - 9 * cy.DAY, CLOSE, DEADLINE))):
        try:
            cy.put("pass.rho", WEEK, "host0", NOW, *args)
            ok(False, "instants %s are refused" % name)
        except cy.Bad:
            ok(True, "instants %s are refused" % name)


def files():
    print("what lies on the ref beside an entry, and what does not read")
    entry = go(0, "alpha", putter("alpha")).entry
    old = {k: v for k, v in dict(entry, job="pass.beta", cycle="2026-W40").items() if k != "wrote"}
    older = dict(old, cycle=WEEK, state="claimed", claim={"id": cid(3), "host": "host3", "at": NOW, "until": NOW + cy.LEASE_S}, colour="blue")
    older.pop("end")
    text = {"cycles/pass.beta--2026-W40.json": json.dumps(old), "cycles/pass.beta--%s.json" % WEEK: json.dumps(older),
            "cycles/pass.beta--2026-W41.json": "{", "cycles/pass.beta--2026-W42.json": json.dumps(dict(older, cycle="2026-W42")),
            "cycles/pass.gamma--%s.json" % WEEK: "{", "cycles/notes": "kept", "README": "kept",
            "cycles/pass.delta--%s.json" % WEEK: json.dumps(dict(entry, job="pass.delta", v=2))}
    plant(text)
    beat = go(3, "beta", cy.beat(cid(3), NOW + 60))
    ok(beat.ok and beat.entry["colour"] == "blue", "an older writer's entry, with no beat and a key unknown here, is read and kept")
    raises = []
    for scope in ("gamma", "delta"):
        try:
            go(0, scope, putter(scope))
        except q.Torn:
            raises.append(scope)
    ok(raises == ["gamma", "delta"], "a torn file and a newer version's are written over by nobody")
    now = tip()
    ok([r["state"] for r in stores[0].list()].count("torn") == 3 and tip() == now, "  …and listed as torn, beside the whole ones")
    ok(stores[0].change(*key("gamma"), putter("gamma"), over_torn=True).word == "created", "  …until a person puts over it")
    names = set(git(HOME, "ls-tree", "-r", "--name-only", cy.REF).split())
    ok(names == set(text) - {"cycles/pass.beta--2026-W40.json", "cycles/pass.beta--2026-W41.json"},
       "a new entry drops the ended and the torn past five cycles, and no other file")
    plant({"cycles/pass.s%d--2026-W4%d.json" % (n, w): json.dumps(dict(old, job="pass.s%d" % n, cycle="2026-W4%d" % w)) for n in range(4) for w in range(4)})
    s, asked = stores[0], []
    real = s.gitb
    s.gitb = lambda *a, **k: (asked.append(a[0]), real(*a, **k))[1]
    ok(s.change(*key("alpha"), putter("alpha")).word == "created" and asked.count("cat-file") == 16, "  …each old entry read once, not once a file")
    del s.gitb
    plant({"cycles/pass.s0--2026-W40.json": json.dumps(dict(old, job="pass.s0"))})
    s.gitb = lambda *a, **k: (_ for _ in ()).throw(OSError(24, "too many open files")) if a[0] == "cat-file" else real(*a, **k)
    ok(s.change(*key("alpha"), putter("alpha")).word == "created" and "pass.s0--2026-W40" in git(HOME, "ls-tree", "-r", "--name-only", cy.REF), "  …and one git could not start on stays, and stops no put")
    del s.gitb
    plant({"cycles/pass.beta--%s.json" % WEEK: json.dumps(dict({k: v for k, v in entry.items() if k != "end"}, job="pass.beta", state="queued", ends=[{"receipt": "held", "tries": 3}, 7]))})
    ok(go(0, "beta", claims(0)).word == "claimed", "a reopened end whose tries do not read stops no claim")
    plant({"cycles/pass.alpha--%s.json" % WEEK: json.dumps(dict({k: v for k, v in entry.items() if k != "end"}, state="queued"))})
    now = tip()
    for name, scope, rule in (("due", "omega", cy.put(*key("omega"), hosts[0], NOW, DUE + 0.5, CLOSE, DEADLINE)), ("wait", "alpha", cy.free(cid(0), "x", NOW, 600.5))):
        if name == "wait":
            go(0, "alpha", claims(0))
            now = tip()
        try:
            go(0, scope, rule)
            ok(False, "a %s of half a second is refused, not written torn" % name)
        except cy.Bad:
            ok(tip() == now, "a %s of half a second is refused, not written torn" % name)
    plant({"cycles/pass.beta--%s.json" % WEEK: json.dumps(dict(older, wrote=["x"]))})
    ok([r["state"] for r in stores[0].list()] == ["torn"], "a writer's word that is no word is torn")


def pushes():
    print("a push whose answer was lost, and one the home refused")
    s = stores[0]
    real = type(s).push
    with patch.object(type(s), "push", lambda self, c, b: (real(self, c, b), ("lost", "stale info"))[1]):
        ok(s.change(*key("sigma"), putter("sigma")).word == "created", "a put that landed and read as lost is known by its own word")
        ok(s.change(*key("sigma"), claims(0)).word == "claimed" and s.change(*key("sigma"), cy.free(cid(0), "x", NOW)).word == "freed", "  …a claim and a free too")

    def cut(self, c, b):
        real(self, c, b)
        self.fetch = lambda *a, **k: (_ for _ in ()).throw(q.Unreachable("no answer"))
        return "down", "timed out"
    with patch.object(type(s), "push", cut):
        try:
            s.change(*key("sigma"), claims(0, 2, hand=True))
            ok(False, "a push nobody can read back is unsure")
        except cy.Unsure as x:
            ok(x.say.entry["claim"]["id"] == cid(0, 2), "a push nobody can read back is unsure, and names its claim")
    del s.fetch
    ok(s.change(*key("sigma"), claims(0, 2, hand=True)).word == "mine", "  …which, asked again, is its own")
    print("a clone whose lock does not open")

    def shut(*a, **k):
        raise OSError(24, "too many open files")

    def landed(self, c, b):
        real(self, c, b)
        self.locked = shut
        return "down", "timed out"
    with patch.object(type(s), "push", landed):
        try:
            s.change(*key("phi"), putter("phi"))
            ok(False, "after a push that landed: unsure")
        except cy.Unsure as x:
            ok(x.say.word == "created", "after a push that landed: unsure")
    for name, ask in (("a change", lambda: s.change(*key("phi"), putter("phi"))), ("a list", s.list)):
        try:
            ask()
            ok(False, "%s before any push: unread" % name)
        except q.Unreachable:
            ok(True, "%s before any push: unread" % name)
    del s.locked
    ok(s.change(*key("phi"), putter("phi")).word == "exists", "  …and the put had landed")
    now = tip()
    with patch.object(type(s), "push", lambda self, c, b: ("refused", "declined")):
        try:
            s.change(*key("tau"), putter("tau"))
            ok(False, "a refused push is no put")
        except q.Unreachable:
            ok(tip() == now, "a refused push is no put, and not unsure")
    with patch.object(type(s), "push", lambda self, c, b: ("lost", "stale info")), patch.object(cy, "BUDGET_S", 0):
        try:
            s.change(*key("tau"), putter("tau"))
            ok(False, "a lease lost to the end of the budget is said")
        except cy.Unsure:
            ok(tip() == now, "a lease lost to the end of the budget is said")


def run(*args, host="laptop", at=NOW, **env):
    q._DOWN.clear()
    out, err = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, dict({"DISPATCH_HOST": host, "DISPATCH_QUEUE_NOW": str(at)}, **env)), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = q.main(["cycles"] + [str(x) for x in args])
        except SystemExit as x:   # the parser's own no
            rc = x.code
    text = out.getvalue().strip()
    return rc, json.loads(text) if text.startswith(("{", "[")) else text, err.getvalue()


def on(scope):
    return "--job", "pass." + scope, "--cycle", WEEK


def reopened():
    print("a receipt that a hand set aside")
    old, new = {"sha256": "a" * 64}, {"sha256": "b" * 64}
    late = NOW + cy.LEASE_S
    for word in ("held", "complete"):
        scope = "re-" + word
        for r in (putter(scope), claims(0), cy.end(cid(0), word, NOW, old), cy.reopen("put right", NOW)):
            go(0, scope, r)
        ok(go(1, scope, claims(1, proof=word, hashes=old)).word == "claimed", "the old %s, found again on the queued entry: it is claimed" % word)
        x = go(2, scope, claims(2, t=late, proof=word, hashes=old))
        ok((x.word, len(x.entry["tries"])) == ("claimed", 1), "  …and on its dead holder's claim: taken over, one try spent")
        x = go(3, scope, claims(3, t=late + cy.LEASE_S, proof=word, hashes=new))
        ok((x.word, x.entry["end"]["sha256"]) == ("ended", new["sha256"]), "  …a new receipt ends it")
    for word in ("complete", "quiet"):
        scope = "whole-" + word
        for r in (putter(scope), claims(0), cy.end(cid(0), "held", NOW, old), cy.reopen("put right", NOW)):
            go(0, scope, r)
        x = go(1, scope, claims(1, proof=word, hashes=old))
        ok((x.word, x.entry["end"]["receipt"]) == ("ended", word), "a held draft recorded %s over the same bytes: it ends the entry, no pass twice" % word)

    print("canonical held receipt identities across reopen, takeover, lapse and legacy pin")
    r1 = {"sha256": "a" * 64, "receipt_id": "1" * 64}
    r2 = {"sha256": "a" * 64, "receipt_id": "2" * 64}
    for r in (putter("re-id"), claims(0), cy.end(cid(0), "held", NOW, r1), cy.reopen("put right", NOW)):
        go(0, "re-id", r)
    e = go(0, "re-id", putter("re-id")).entry
    ok(e["ends"][0].get("receipt_id") == r1["receipt_id"], "reopen retains the canonical held receipt_id")
    ok(go(1, "re-id", claims(1, proof="held", hashes=r1)).word == "claimed", "the same held receipt_id is still set aside on claim")
    x = go(2, "re-id", claims(2, t=late, proof="held", hashes=r2))
    ok((x.word, x.entry["state"], x.entry["end"]["receipt"], x.entry["end"]["receipt_id"], len(x.entry["tries"]))
       == ("ended", "ended", "held", r2["receipt_id"], 1),
       "a fresh hold of identical bytes (new receipt_id) ends a dead claim held on another host")
    for r in (putter("re-id-comp"), claims(0), cy.end(cid(0), "held", NOW, r1), cy.reopen("put right", NOW)):
        go(0, "re-id-comp", r)
    x = go(1, "re-id-comp", claims(1, proof="complete", hashes={"sha256": "a" * 64}))
    ok((x.word, x.entry["end"]["receipt"]) == ("ended", "complete"), "a later complete receipt of the same bytes still counts")
    for r in (putter("re-id-lapse"), claims(0), cy.end(cid(0), "held", NOW, r1), cy.reopen("put right", NOW)):
        go(0, "re-id-lapse", r)
    x = go(1, "re-id-lapse", cy.lapse(hosts[1], CLOSE + 60, proof="held", hashes=r1))
    ok((x.word, x.entry["end"]["receipt"]) == ("ended", "none"), "lapse sets aside a reopened held receipt_id")
    for name, more, tries in (("re-id-lapse3", (), 0), ("re-id-lapse4", (claims(1),), 1)):
        for r in (putter(name), claims(0), cy.end(cid(0), "complete", NOW, {"sha256": "a" * 64}), cy.reopen("again", NOW), *more):
            go(0, name, r)
        x = go(2, name, cy.lapse(hosts[2], CLOSE + 60, proof="complete", hashes={"sha256": "a" * 64}, live=lambda h: False))
        ok((x.word, x.entry["end"]["receipt"], len(x.entry["tries"])) == ("ended", "complete", tries),
           "lapse ends a reopened week by its complete receipt" + (", a dead second pass or not" if tries else ""))
    for r in (putter("re-id-lapse2"), claims(0), cy.end(cid(0), "held", NOW, r1), cy.reopen("put right", NOW)):
        go(0, "re-id-lapse2", r)
    x = go(1, "re-id-lapse2", cy.lapse(hosts[1], CLOSE + 60, proof="held", hashes=r2))
    ok((x.word, x.entry["end"]["receipt"], x.entry["end"].get("receipt_id")) == ("ended", "held", r2["receipt_id"]),
       "lapse settles held on a fresh identical-text hold")
    for r in (putter("pin-end"), claims(0), cy.end(cid(0), "held", NOW, old)):
        go(0, "pin-end", r)
    ok(go(0, "pin-end", cy.pin(old["sha256"], r1["receipt_id"])).word == "pinned", "pin persists receipt_id onto a legacy ended held entry")
    ok(go(0, "pin-end", cy.pin(old["sha256"], r1["receipt_id"])).word == "pinned", "  …idempotent when asked again with the same id")
    ok(go(0, "pin-end", cy.pin(old["sha256"], r2["receipt_id"])).word == "not-pinnable", "  …refuses overwriting with another id")
    for r in (putter("pin-q"), claims(0), cy.end(cid(0), "held", NOW, old), cy.reopen("put right", NOW)):
        go(0, "pin-q", r)
    ok(go(0, "pin-q", cy.pin(old["sha256"], r1["receipt_id"])).word == "pinned", "pin persists receipt_id onto a freshly reopened legacy held end (0 tries)")
    ok(go(0, "pin-q", putter("pin-q")).entry["ends"][0].get("receipt_id") == r1["receipt_id"], "  …stored on ends[0]")
    for r in (putter("pin-live"), claims(0), cy.end(cid(0), "held", NOW, old), cy.reopen("put right", NOW), claims(1)):
        go(0, "pin-live", r)
    ok(go(0, "pin-live", cy.pin(old["sha256"], r1["receipt_id"])).word == "not-pinnable", "pin refuses once a claim has started")
    go(1, "pin-live", cy.free(cid(1), "stopped", NOW))
    ok(go(0, "pin-live", cy.pin(old["sha256"], r1["receipt_id"])).word == "not-pinnable", "  …and refuses once a try was recorded")


def late_beats():
    print("a pass that beats past its deadline")
    go(0, "late", putter("late"))
    go(0, "late", claims(0, t=CLOSE - 60))
    last = DEADLINE + 70 * 60
    for t in (DEADLINE - 600, last):
        go(0, "late", cy.beat(cid(0), t))
    ask = lambda t: go(1, "late", cy.lapse(hosts[1], t, "none", live=lambda h: False)).word   # noqa: E731
    ok(ask(last + 60) == "stands", "its beat is a minute old, so it stands though its host's row went stale")
    ok(ask(DEADLINE + cy.LEASE_S) == "ended", "  …until its lease runs out, one lease past the deadline")


def unseen():
    print("a credential beside what a terminal hides, or cut by it")
    token, cut = "gh" + "p_" + "A1b2" * 9, "sk-" + "ant-%soat01-" + "A1b2" * 12
    pat = "github" + "_pat_" + "A1b2" * 9
    slashed = "1/" + "/0g" + "A1b2" * 12
    jwt = "ey" + "JhbGciOiJI" + "A1b2" * 5 + ".ey" + "JzdWIiOiIx" + "A1b2" * 5 + "." + "A1b2" * 5
    for name, text in (("behind a colour code", "exit \x1b[31m%s\x1b[0m" % token), ("behind a word and a code", "exit\x1b[31m%s" % token),
                       ("cut by a colour code", cut % "\x1b[0m"), ("cut by a character nobody sees", token[:12] + "\u200b" + token[12:]),
                       ("glued by a code and cut by another", "exit\x1b[31m%s\x1b[0m%s" % (token[:12], token[12:])), ("glued to a letter and cut", "x\x1b[31m" + cut % "\x1b[0m"),
                       ("behind a code whose escape is printed", "^[[31m" + token), ("behind a code whose escape is gone", "[31m" + token),
                       ("behind a code cut short", "exit \x1b[31" + token), ("cut inside its prefix by one", "g\x1b[31" + token[1:]),
                       ("cut by one that takes its dash", "sk\x1b" + (cut % "")[2:]), ("cut by one that takes its K", "A\x1b[KIA" + "A1B2" * 4 + "\x1b[0m"),
                       ("cut by a variation selector", pat[:20] + "\ufe0f" + pat[20:]), ("cut by a line drawn", token[:12] + "\u2502" + token[12:]),
                       ("cut by a mark that a reason keeps", token[:12] + "'" + token[12:]),
                       ("of two parts, behind a word and a code", "exit\x1b[31m" + jwt), ("of two parts, cut", jwt[:12] + "\u2502" + jwt[12:]),
                       ("behind a word, with another's prefix inside,", "exit\x1b[31m" + token[:12] + "ey" + "J" + token[12:]),
                       ("cut by a line's end", token[:16] + "\n    " + token[16:]), ("cut by a no-break space", token[:16] + "\u00a0" + token[16:]),
                       ("behind a word and wrapped", "exit\x1b[31m" + token[:16] + "\n" + token[16:]),
                       ("wrapped in a panel", "\u2502 %s \u2502\n\u2502 %s \u2502" % (token[:12], token[12:])),
                       ("wrapped behind a gutter", token[:12] + "\n | " + token[12:]), ("wrapped in a comment", "// %s\n// %s" % (token[:4], token[4:])),
                       ("wrapped in a list before its own mark", "%s\n- %s" % (token[:3], token[3:])), ("wrapped beside its own mark and another", token[:4] + "\u2502\n" + token[4:]), ("wrapped with a hyphen", token[:12] + "-\n" + token[12:]),
                       ("folded in a table's cell", "\u2502 %s \u2502 login \u2502\n\u2502 %s \u2502 failed \u2502" % (token[:20], token[20:])),
                       ("wrapped behind line numbers", "11 | %s\n12 | %s" % (token[:12], token[12:])), ("of the plain kind, behind a mark", "exit+sk-" + "A1b2" * 3 + " 12 " + "A1b2" * 6), ("of the plain kind, glued to a letter", "xsk-" + "A1b2" * 9), ("in two strings", '"%s" + "%s"' % (token[:12], token[12:])),
                       ("of the plain kind, in a coloured cell", "x\x1b[31m%s\x1b[0m 2 %s" % ("sk-" + "A1b2" * 3, "A1b2" * 6)),
                       ("in a panel, a private key's", "\u2502 -----BEGIN OPENSSH PRIV" + "ATE \u2502\n\u2502 KEY----- \u2502\n\u2502 b3Blbn \u2502"),
                       ("with slashes, wrapped and cut", slashed[:9] + "\n" + slashed[9:16] + "\u2502" + slashed[16:]),
                       ("with slashes, wrapped", slashed[:12] + "\n" + slashed[12:]), ("with slashes, behind a word and wrapped", "exit\x1b[31m" + slashed[:16] + "\n" + slashed[16:])):
        ok(stores[0].reason(text) == cy.NO_REASON, "a credential %s goes whole" % name)
    began = time.monotonic()
    ok(stores[0].reason("a" + " " * 40000 + "b") == "a b" and time.monotonic() - began < 5, "a long run of spaces is read at once")
    fence = common.load_source("fence_cycles", Path(common.__file__).resolve().parent / "fence.py")
    ok(cy.STARTS.pattern == fence.CREDENTIAL_KIND.pattern.replace("|sk-|", "|", 1) + "|(?<![A-Za-z0-9])sk-|sk-[A-Za-z0-9_-]{20}|-----BEGIN", "  …by every prefix the core's scan knows")
    for text in ("login full, the task-runner stopped", "no clone here", "main moved to %s" % ("a1b2" * 10), "the build failed\n  two cases\nlogin full"):
        ok(stores[0].reason(text) == " ".join(text.split()), "  …and a plain one is kept: %s" % text[:34])
    ok([stores[0].reason(x) for x in ("\x1b[31mexit 1\x1b[0m", "remote: denied\x1b[K")] == ["exit 1", "remote: denied"], "  …and a plain reason loses its colour alone")
    ok(stores[0].reason("\x1b[2Jno clone here") == cy.NO_REASON, "  …one that holds any other escape goes whole")
    with patch.object(stores[0], "private", (HIDDEN,)):
        for text in ("stopped \x1b[31%s full" % HIDDEN, "stopped \x1b%s full" % HIDDEN, "stopped %s\x1b[31%s full" % (HIDDEN[:8], HIDDEN[8:])):
            ok(stores[0].reason(text) == cy.NO_REASON, "a code cut short takes no letter off a private name: %r" % text[8:14])
        ok(stores[0].reason("stopped %s full" % HIDDEN) == "stopped full", "  …and one with no code before it goes alone")


def verbs():
    print("the verbs, their stores and their fences")
    git(URL, "update-ref", "-d", q.HOSTS_REF)   # the suite's cases before leave rows here, and stores of this host
    stores_before = [s.name for s in q.local_stores()]
    git(T, "init", "-q", "--bare", str(own(OWN)))
    nine = own(T / "cycles-nine")
    subprocess.run(["git", "init", "-q", str(nine)], check=True)
    subprocess.run(["git", "-C", str(nine), "remote", "add", "origin", str(OWN)], check=True)
    reg = own(T / "cycles-repos.json")
    conf = {"confidential": True, "repos": [str(nine)]}
    reg.write_text(json.dumps({"repos": {}, "scopes": {
        "shop": {"repos": [str(T / "shop")]}, "dock": {"repos": [str(T / "dock")]}, HIDDEN: dict(conf, queue_repo=str(nine), berths=["laptop", "buildbox"]),
        ALONE: dict(conf, repos=[str(T / "ten")], berths=["laptop"]), STRAY: dict(conf, repos=[str(T / "two")], berths=["laptop", "buildbox"]),
        AWAY: dict(conf, repos=[str(T / "six")], queue_repo=str(T / "six"), berths=["laptop"])}}))
    os.environ.update(CLAUDE_REPOS_JSON=str(reg), DISPATCH_HOST="laptop")
    put = ("put", *SLOT)
    rc, out, _ = run(*put, *on("shop"), "--dry-run")
    ok((rc, out["result"], out.get("dry_run"), tip(URL)) == (0, "created", True, ""), "a dry put answers and writes nothing")
    got = [run(*put, *on("shop"), host=h) for h in ("laptop", "buildbox")]
    ok([(rc, out["result"]) for rc, out, _ in got] == [(0, "created"), (0, "exists")], "two hosts put one entry, both exit 0")
    rc, out, _ = run("claim", *on("shop"))
    mine = ("--claim", out["claim"])
    ok(rc == 0 and out["until"] == NOW + cy.LEASE_S and cy.CLAIM.fullmatch(out["claim"]), "a claim prints its own id")
    rc, out, _ = run("claim", *on("shop"), host="buildbox")
    ok((rc, out["result"], out["host"], "claim" in out) == (3, "busy", "laptop", False), "another's answer names the host, never the id")
    before = tip(URL)
    ok(run("claim", *on("shop"), "--host", "buildbox")[0] == 2 and tip(URL) == before, "no verb takes another host's name")
    ok(run("free", *mine, *on("shop"), "--why=----------", "--dry-run")[1]["result"] == "freed", "a reason that is a rule of dashes still gives the claim back")
    dry = [run(*v, *on("shop"), "--dry-run")[1]["result"] for v in (
        ("beat", *mine), ("end", *mine, "--receipt", "held"), ("free", *mine, "--why", "x"), ("skip", "--of", "buildbox"), ("mine", *mine))]
    ok(dry == ["beat", "ended", "freed", "skipped", "mine"] and tip(URL) == before, "each writer has its dry run, and none writes")
    ok(run("mine", "--claim", cid(9), *on("shop"))[0] == 3 and run("mine", *mine, *on("shop"))[0] == 0, "mine: 0 or 3")

    print("a silent holder, by its row on the hosts ref")
    row = {"host": "laptop", "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}
    ask = ("claim", *on("shop"), "--proof", "none")
    ok(run(*ask, host="buildbox", at=NOW + H)[1]["result"] == "busy", "a holder with no row there keeps its lease")
    git(URL, "update-ref", "-d", q.HOSTS_REF)
    with patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(NOW + H)}):
        q.Hosts(str(URL)).put("laptop", dict(row, at=NOW + H - 60), refresh=True)
    ok(run(*ask, host="buildbox", at=NOW + H)[1]["result"] == "busy", "  …so does one whose row is fresh")
    with patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(NOW + H)}):
        q.Hosts(str(URL)).put("laptop", dict(row, at=NOW - 60), refresh=True)
    rc, out, _ = run(*ask, host="buildbox", at=NOW + H)
    ok((rc, out["result"], out["host"], out["tries"]) == (0, "claimed", "buildbox", 1), "  …and one whose row and beat are an hour old loses it, a try spent")
    rc, out, _ = run("free", "--claim", out["claim"], *on("shop"), "--why", "%s would not start" % HIDDEN, at=NOW + H)
    held = run("show", *on("shop"))[1]
    ok(rc == 0 and held["tries"][1]["why"] == "would not start", "a reason on the fleet's store names no confidential scope")

    print("words said inside a confidential scope")
    week_ = ("--job", "pass.dock", "--cycle", "2026-W52")
    run("put", "--due", "2026-12-26T15:00:00Z", "--close", "2026-12-28T05:00:00Z", "--deadline", "2026-12-28T10:00:00Z", *week_, at=NOW - 7 * cy.DAY)
    then, here = {"at": NOW - 7 * cy.DAY}, os.getcwd()
    try:
        os.chdir(nine)
        held = run("claim", *week_, **then)[1]["claim"]
        rc, out, _ = run("free", "--claim", held, *week_, "--why", "the client asked to stop the merger review", **then)
        ok((rc, out["result"]) == (0, "freed") and run("show", *week_)[1]["tries"][0]["why"] == cy.NO_REASON, "a reason is not kept on the fleet's store, and the claim is given back")
        rc, out, _ = run("lapse", *week_, "--proof", "none", "--reason", "buildbox=the merger")
        ok((rc, out["result"]) == (0, "ended") and "reasons" not in run("show", *week_)[1]["end"], "  …a berth's reason neither")
    finally:
        os.chdir(here)

    for scope, kept in ((STRAY, cy.NO_REASON), (HIDDEN, "the merger review")):   # the caller's own scope: another's, then this one
        with patch.object(q, "caller_scopes", lambda s=scope: (frozenset({s}), None)):
            run(*put, *on(HIDDEN))
            held = run("claim", "--hand", *on(HIDDEN))[1]["claim"]
            run("free", "--claim", held, *on(HIDDEN), "--why", "the merger review")
        ok(run("show", *on(HIDDEN))[1]["tries"][-1]["why"] == kept, "  …on a confidential scope's store %s" % ("nor another's words" if scope == STRAY else "its own are kept"))
    git(OWN, "update-ref", "-d", cy.REF)

    print("a pass whose own folder is gone")
    gone = own(T / "cycles-gone")
    gone.mkdir()
    before_ = {"at": NOW - 14 * cy.DAY}
    week_ = ("--job", "pass.dock", "--cycle", "2026-W51")
    run("put", "--due", "2026-12-19T15:00:00Z", "--close", "2026-12-21T05:00:00Z", "--deadline", "2026-12-21T10:00:00Z", *week_, **before_)
    held = run("claim", *week_, **before_)[1]["claim"]
    try:
        os.chdir(gone)
        gone.rmdir()
        rc, out, _ = run("free", "--claim", held, *week_, "--why", "the pass failed", **before_)
    finally:
        os.chdir(here)
    ok((rc, out["result"]) == (0, "freed") and run("show", *week_)[1]["tries"][0]["why"] == cy.NO_REASON, "it gives its claim back on the fleet's store, without its words")

    print("a person's verbs")
    late = {"at": NOW + 2 * H}
    held = run("claim", *on("shop"), **late)[1]["claim"]
    run("end", "--claim", held, "--receipt", "held", *on("shop"), **late)
    again = ("reopen", "--why", "put right", *on("shop"))
    rc, _, err = run(*again, CLAUDE_UNATTENDED="1", **late)
    ok(rc == 2 and "a person" in err and run("skip", "--of", "x", *on("shop"), CLAUDE_UNATTENDED="1")[0] == 2, "reopen and skip refuse an unattended caller")
    ok([run(*v, *on("shop"), WEEKLY_RUN="aurora", **late)[0] for v in (("reopen", "--why", "x"), ("skip", "--of", "x"), (*put, "--replace-torn"))] == [2, 2, 2],
       "  …and a weekly job's session, which carries no such mark")
    ok(run(*again, **late)[1]["result"] == "reopened", "  …and take a person's")
    s_hash, r_id = "c" * 64, "d" * 64
    c_pin = run("claim", *on("shop"), **late)[1]["claim"]
    run("end", "--claim", c_pin, "--receipt", "held", "--sha256", s_hash, *on("shop"), **late)
    before_pin = tip(URL)
    ok(run("pin", "--sha256", s_hash, "--receipt-id", r_id, *on("shop"), "--dry-run", **late)[1]["result"] == "pinned" and tip(URL) == before_pin,
       "pin --dry-run answers without writing")
    rc, out, _ = run("pin", "--sha256", s_hash, "--receipt-id", r_id, *on("shop"), **late)
    ok((rc, out["result"]) == (0, "pinned") and run("show", *on("shop"))[1]["end"].get("receipt_id") == r_id, "pin CLI persists receipt_id")
    ok(run("pin", "--sha256", s_hash, *on("shop"), **late)[0] == 2, "pin without --receipt-id is refused")
    run(*again, **late)

    print("a confidential scope's entries stay in its own store")
    fleet = tip(URL)
    ok(run(*put, *on(HIDDEN))[1]["result"] == "created" and tip(OWN) and tip(URL) == fleet, "its entry lies on its own queue repo, none on the fleet's")
    ok(HIDDEN not in git(OWN, "log", "-1", "--format=%B", cy.REF), "  …under a message that does not name it")
    ok(run("claim", *on(HIDDEN), host="stranger")[0] == 3 and run("claim", *on(HIDDEN), host="buildbox")[0] == 0, "its berths alone claim it")
    ok({r["job"] for r in run("list", "--json")[1]} == {"pass.dock", "pass.shop"} and [r["job"] for r in run("list", "--json", "--scope", HIDDEN)[1]] == ["pass." + HIDDEN],
       "a plain list reads the fleet's alone")
    ok(run(*put, *on(ALONE))[1]["result"] == "created" and run("claim", *on(ALONE))[0] == 0 and run("claim", *on(ALONE))[1]["result"] == "busy",
       "one of a single berth and no queue repo keeps them in this host's folder, under the same rules")
    ok(tip(URL) == fleet and [r["state"] for r in run("list", "--json", "--scope", ALONE)[1]] == ["claimed"] and [s.name for s in q.local_stores()] == stores_before, "  …where no reader of the queue looks")
    log = (q.logdir() / "queue.jsonl").read_text()
    ok('"event": "cycle"' in log and HIDDEN not in log and ALONE not in log, "this host's log names the open scope's job, never a confidential one's")
    rc, out, _ = run(*put, *on(STRAY))
    ok((rc, out["result"]) == (4, "refused"), "  …and one of two berths with none is refused: they would share no lock")
    ok(run("claim", *on(HIDDEN), host="stranger")[1]["result"] == "refused", "a refusal by the berths is one JSON line too")
    nodes = q.common._nodes_snapshot
    with patch.object(q.common, "_nodes_snapshot", lambda *a, **k: nodes(*a, **k)[:-1] + ({"node": "does not read"},)):
        ok(run("beat", "--claim", cid(9), *on(HIDDEN))[0] == 4, "a node config that does not read is no clean no")
    with patch.object(q.common, "_nodes_snapshot", lambda *a, **k: (nodes(*a, **k)[0], "nodes/other does not read") + nodes(*a, **k)[2:]):
        ok(run("claim", *on(HIDDEN), host="stranger")[0] == 3, "  …another node's is no reason to doubt it")
    ok([run("claim", *on(s), host="stranger")[0] for s in (ALONE, AWAY)] == [3, 3], "no berth is 3 where the scope's store is not here either")
    whole = reg.read_text()
    for odd in ("laptop", ["laptop", ""], None):
        d = json.loads(whole)
        d["scopes"][HIDDEN]["berths"] = odd
        reg.write_text(json.dumps(d))
        ok(run("beat", "--claim", cid(9), *on(HIDDEN))[0] == 4, "berths that read %r are no clean no either" % (odd,))
    reg.write_text(whole)

    print("what a caller of the library meets")
    fleet_, own_ = cy.open_store(q, "shop")[0], cy.open_store(q, HIDDEN)[0]
    for s, scope in ((fleet_, HIDDEN), (own_, "shop"), (cy.open_store(q, ALONE)[0], HIDDEN)):
        try:
            s.change(*key(scope), putter(scope))
            ok(False, "a store takes no other store's scope")
        except cy.Bad:
            ok(True, "a store takes no other store's scope")
    path = "/".join(("no clone at", "srv", HIDDEN))
    fleet_.change("pass.shop", "2026-W52", cy.put("pass.shop", "2026-W52", "laptop", NOW, *(v - 7 * cy.DAY for v in (DUE, CLOSE, DEADLINE))))
    x = fleet_.change("pass.shop", "2026-W52", cy.lapse("laptop", CLOSE, "none", reasons={"buildbox": path + " for crew@shore", "a b": "x"}))
    ok(x.entry["end"]["reasons"] == {"buildbox": "no clone for"}, "a reason it hands over is cleaned by the store")
    past, token = [v - 14 * cy.DAY for v in (DUE, CLOSE, DEADLINE)], "gh" + "p_" + "a1b2" * 9
    fleet_.change("pass.shop", "2026-W51", cy.put("pass.shop", "2026-W51", "laptop", NOW, *past))
    ask, before = ("lapse", "--job", "pass.shop", "--cycle", "2026-W51", "--proof", "none", "--reason"), tip(URL)
    ok([run(*ask, odd)[0] for odd in ("Harbour-Nine login full", "login full=x", token + "=x", "=x")] == [2] * 4 and tip(URL) == before,
       "a --reason with no host in front of its = is refused, nothing written")
    x = fleet_.change("pass.shop", "2026-W51", cy.lapse("laptop", CLOSE, "none", reasons={"buildbox": "full", token: "x"}))
    ok(x.entry["end"]["reasons"] == {"buildbox": "full"}, "  …and the store drops a host word with a credential's shape")
    q._DOWN.clear()

    def down(self, *a, **k):
        q._DOWN[self.down_key()] = (q.time.monotonic(), "no answer")
        raise q.Unreachable("no answer")
    with patch.object(q.Hosts, "fetch", down):
        ok(cy.hosts_live(q)("laptop") and not q._DOWN, "a hosts read that failed marks no home down")
    with patch.object(q.Hosts, "fetch", lambda *a, **k: (_ for _ in ()).throw(OSError(24, "too many open files"))):
        ok(cy.hosts_live(q)("laptop"), "  …and one this host could not start says nothing of the holder")
    q._UNFETCHED.clear()
    late_fetch = lambda self, *a, **k: subprocess.CompletedProcess(a, 124, "", "timed out")   # noqa: E731
    with patch.object(q.Hosts, "git", late_fetch):
        ok(cy.hosts_live(q)("laptop") and not q._DOWN and not q._UNFETCHED, "  …nor leaves the queue's own entries unread")
    mark = q.Hosts(q.home()).down_key()
    q._UNFETCHED.add(mark)
    ok(cy.hosts_live(q)("laptop") and mark in q._UNFETCHED, "  …and one that answered does not say the queue's were read")
    q._UNFETCHED.clear()
    ok((fleet_.name, HIDDEN in own_.name) == ("cycles", False), "the log tells this ref's trouble from the queue's, and names no confidential scope")

    for scope, other in ((HIDDEN, ALONE), (ALONE, HIDDEN)):
        s = cy.open_store(q, scope)[0]
        ok(other in s.private and scope not in s.private, "a confidential scope's store knows the other one's name")
    ended = lambda e: (dict(e, state="ended", end={"receipt": "held", "why": "%s full" % HIDDEN, "at": NOW, "host": "laptop", "tries": []}), cy.Say("ended", True, e))   # noqa: E731
    fleet_.change("pass.dock", WEEK, cy.put("pass.dock", WEEK, "laptop", NOW, DUE, CLOSE, DEADLINE))
    private, fleet_.private = fleet_.private, ()
    fleet_.change("pass.dock", WEEK, cy.claim(cid(1), "laptop", NOW))
    fleet_.change("pass.dock", WEEK, cy.free(cid(1), "%s full" % HIDDEN, NOW))
    fleet_.change("pass.dock", WEEK, ended)
    fleet_.private = private
    x = fleet_.change("pass.dock", WEEK, cy.reopen("again", NOW)).entry
    ok(x["ends"][0]["why"] == x["ends"][0]["tries"][0]["why"] == "full", "a name an older registry let through goes at the next write, a reopened end's too")

    print("a disk that fails under this host's folder")
    folder = cy.open_store(q, ALONE)[0]
    locked, held_ = type(folder).locked, []
    with patch.object(type(folder), "locked", lambda self: (held_.append(1), locked(self))[1]):
        ok(len(folder.list()) == 1 and held_ == [1], "a list waits for a put that prunes")
    with patch.object(vars(q)["Local"], "locked", lambda self: (_ for _ in ()).throw(OSError(24, "too many open files"))):
        ok(run("list", "--scope", ALONE)[0] == 4, "  …and is unread where the lock does not open")
    had = folder.list()[0]["claim"]["id"]
    with patch.object(q, "caller_scopes", lambda: os.stat(T / "a-folder-that-is-gone")):
        rc, out, _ = run("free", "--claim", had, *on(ALONE), "--why", "its folder went")
    ok((rc, out["result"], folder.list()[0]["tries"][-1]["why"]) == (0, "freed", cy.NO_REASON), "a caller whose own folder is gone gives its claim back, without its words")
    run("claim", "--hand", *on(ALONE))
    late_ = folder.dir / ("pass.%s--2026-W46.json" % ALONE)
    late_.write_text("{")
    slot = [v - 49 * cy.DAY for v in (DUE, CLOSE, DEADLINE)]
    folder.change("pass." + ALONE, "2026-W46", cy.put("pass." + ALONE, "2026-W46", "laptop", NOW, *slot), over_torn=True)
    ok(json.loads(late_.read_text())["state"] == "queued", "a put over an old torn file keeps what it wrote")
    had = {n: folder.dir / n for n in os.listdir(folder.dir)}
    with patch.object(type(folder), "blob", lambda self, h: (_ for _ in ()).throw(q.Unreachable("no"))):
        ok(folder.old({"pass.%s--2026-W45.json" % ALONE: late_, **had}) == [], "an old entry that does not read waits for a later prune, and stops no put")
    late_.unlink()
    with patch.object(cy.os, "listdir", lambda *a: (_ for _ in ()).throw(PermissionError(13, "no"))):
        ok([run(v, *on(ALONE))[0] for v in ("show", "claim")] == [4, 4] and run("list", "--scope", ALONE)[0] == 4, "a folder that does not list is unread, never empty")
    had = folder.list()[0]["claim"]["id"]
    with patch.object(cy.os, "replace", lambda *a: (_ for _ in ()).throw(OSError(28, "full"))):
        rc, out, _ = run("beat", "--claim", had, *on(ALONE))
        ok((rc, out["result"]) == (4, "unread"), "before the file is in its place: unread")
    with patch.object(vars(q)["Local"], "sync_directory", lambda self: (_ for _ in ()).throw(OSError(5, "io"))):
        rc, out, _ = run("free", "--claim", had, *on(ALONE), "--why", "")
        ok((rc, out["result"], out["asked"]) == (4, "unsure", "freed"), "after it: unsure")
    rc, out, _ = run("free", "--claim", had, *on(ALONE), "--why", "")
    ok((rc, out["result"]) == (0, "freed"), "  …and an empty reason still gives the claim back")

    print("could not tell")
    ok(run(*put, *on("nobody"))[0] == 2 and run(*put, "--job", "pass.Shop", "--cycle", WEEK)[0] == 2 and run("claim", "--job", "pass.shop")[0] == 2, "a scope nobody registered, an odd job, no cycle: 2")
    text = reg.read_text()
    for odd in ("true", 1, None):
        d = json.loads(text)
        d["scopes"]["shop"]["confidential"] = odd
        reg.write_text(json.dumps(d))
        ok(run(*put, *on("shop"))[0] == 4, "a scope whose flag is %r is neither open nor confidential: 4" % (odd,))
    ok("shop" in cy.open_store(q, "dock")[0].private, "  …and no reason may name it")
    reg.write_text("{")
    rc, out, _ = run(*put, *on("shop"))
    ok((rc, out["result"]) == (4, "refused"), "a torn registry: 4, nothing put")
    reg.write_text(text)
    plant({"cycles/pass.shop--%s.json" % WEEK: "{"}, URL)
    rc, out, _ = run("show", *on("shop"))
    ok((rc, out["result"]) == (4, "torn") and run(*put, *on("shop"), "--replace-torn", CLAUDE_UNATTENDED="1")[0] == 2, "a torn entry: 4, and no run puts over it")
    ok(run(*put, *on("shop"), "--replace-torn")[1]["result"] == "created", "  …a person does")
    shutil.move(str(URL), str(own(T / "queue.away")))
    try:
        rc, out, _ = run("mine", *mine, *on("shop"))
        ok((rc, out["result"]) == (4, "unread"), "a home that does not answer: 4, never not-mine")
    finally:
        shutil.move(str(T / "queue.away"), str(URL))


try:
    for part in (prototype, rules, reopened, late_beats, unseen, files, pushes, verbs):
        part()
finally:
    cy.time.sleep = real_sleep
    for url in (URL,):
        for ref in (cy.REF, q.HOSTS_REF):
            git(url, "update-ref", "-d", ref)
    for d in [HOME, OWN, T / "cycles-nine", q.cache() / "queue-cycles", q.qdir()] + list(T.glob("cycles-clone-*")):
        shutil.rmtree(own(d), ignore_errors=True)
    q._DOWN.clear()

print("all ok" if not fails else "%d FAILED" % len(fails))
sys.exit(1 if fails else 0)

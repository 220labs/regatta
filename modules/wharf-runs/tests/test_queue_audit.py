#!/usr/bin/env python3
"""S6 of docs/queue-no-eat-2026-11-16.md: the audit, `dispatch-queue audit --no-eat` (bin/no_eat.py's rules N1 to N5
and `cut`), the sweep's hourly pass (its verdict for `regatta check`, the weekly host's one card per store, each
finding said once) and the transfer's proof.

Run by test_queue.sh, inside its scratch HOME, config dir, queue home and stand-in launchctl:
    python3 test_queue_audit.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import json
import os
import time
import shutil
import subprocess
import sys
from pathlib import Path

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
B = Path(QB).parent
sys.dont_write_bytecode = True   # no __pycache__ beside bin/ (AGENTS.md: a tree scan meets it on CI)
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "modules/regatta/hooks"))
import common
q = common.load_source("dq_audit", QB)
NE = common.load_source("no_eat_cases", str(B / "no_eat.py"))
QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
URL = str(T / "queue.git")
CTX = ["--cap", "3", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
REPO = T / "repo"
QL = q.logdir() / "queue.jsonl"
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
    for p in (q.qdir(), QL, q.logdir() / q.AUDIT_VERDICT):
        p = own(p)
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    q._FRESH.clear(); q._DOWN.clear()


def cli(*args, host="laptop"):
    e = dict(os.environ, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0", DISPATCH_QUEUE_NOW=str(now))
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=e)
    return r.returncode, r.stdout, r.stderr


def fleet(host="laptop"):
    os.environ["DISPATCH_HOST"] = host
    os.environ["DISPATCH_QUEUE_NOW"] = str(now)
    q._FRESH.clear(); q._DOWN.clear()
    return q.Fleet(URL)


def branch(topic):
    return "claude/laptop/2026-12-05-" + topic


def ljob(topic, **kw):
    """A ledger entry of TOPIC (test_queue_keeps.py's shape)."""
    e = {"id": topic + "-put1", "key": "repo--" + topic, "repo": str(REPO), "branch": branch(topic), "topic": topic,
         "state": "queued", "priority": "normal", "queued_at": now, "put_at": now, "by": "sess-put", "from": "laptop",
         "attempts": 0, "session": "", "args": [], "env": {}, "needs": ["keep"], "job_id": "job-" + topic, "step": 1,
         "step_since": 0, "history": [], "lease_n": 0}
    e.update(kw)
    return e


def rewrite(drop=(), put=None):
    """A commit of the queue ref as a hand edit (or a writer this code does not know) makes it: DROP's paths gone,
    PUT's {path: text} written, everything else as it was, and no line in any log."""
    base = subprocess.run(QGIT + ["rev-parse", q.REF], capture_output=True, text=True, check=True).stdout.strip()
    idx, wt = own(T / "audit.index"), own(T / "audit.wt")
    wt.mkdir(exist_ok=True)   # update-index wants a work tree; nothing is read from it
    env = dict(os.environ, GIT_INDEX_FILE=str(idx), GIT_WORK_TREE=str(wt))
    subprocess.run(QGIT + ["read-tree", base], env=env, check=True)
    for path in drop:
        subprocess.run(QGIT + ["update-index", "--force-remove", path], env=env, check=True)
    for path, text in (put or {}).items():
        blob = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input=text, capture_output=True, text=True,
                              check=True).stdout.strip()
        subprocess.run(QGIT + ["update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, path)], env=env, check=True)
    tree = subprocess.run(QGIT + ["write-tree"], env=env, capture_output=True, text=True, check=True).stdout.strip()
    c = subprocess.run(QGIT + ["commit-tree", tree, "-m", "a hand edit"], capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(QGIT + ["update-ref", q.REF, c, base], check=True)
    idx.unlink()


def cards():
    out = []
    for x in (QL.read_text().splitlines() if QL.exists() else []):
        try:
            d = json.loads(x)
        except ValueError:
            continue
        if d.get("event") == "card" and d.get("card") == "queue-audit":
            out.append(d)
    return out


def rules(fs):
    return sorted(f["rule"] for f in fs)


now = q.now()
H = "laptop"


def mv(move, key="fleet:repo--a", **kw):
    """A moves-log line as move_lines writes it."""
    d = {"move": move, "key": key, "host": kw.pop("host", H), "at": kw.pop("at", 100), "uid": kw.pop("uid", None)}
    d.update(kw)
    if not d["uid"]:
        d["uid"] = "u%d" % (len(LOGUID) + 1)
        LOGUID.append(d["uid"])
    return d


LOGUID = []

print("  the judge (bin/no_eat.py): each rule on hand-built lines")
clean = [
    mv("put", id="a1", job_id="ja", branch="b-a", repo="repo"),
    mv("claim", id="a1", job_id="ja", n=1, at=110),
    mv("start", id="a1", state="running", at=111),
    mv("word", id="a1", state="parked", word="settle", job_id="ja", at=150),
    mv("depart", id="a1", action="removed", op="remove", state="done", job_id="ja",
       proof={"road": "landed", "by": "laptop", "tip": "c1"}, at=200),
    mv("put", key="fleet:repo--b", id="b1", job_id="b1", branch="b-b", repo="repo", at=120),
    mv("depart", key="fleet:repo--b", id="b1", action="replaced", op="put", state="queued", next_id="b2", at=130),
    mv("put", key="fleet:repo--b", id="b2", job_id="b2", branch="b-b", repo="repo", at=130),
    mv("depart", key="fleet:repo--b", id="b2", action="removed", op="cancel", state="waiting", why="cancelled by laptop", at=140),
    mv("put", key="fleet:repo--c", id="c1", job_id="jc", branch="b-c", repo="repo", at=150),
    mv("depart", key="fleet:repo--c", id="c1", action="replaced", op="put", state="parked", job_id="jc", next_id="c2", at=160),
    mv("put", key="fleet:repo--c", id="c2", job_id="jc", branch="b-c", repo="repo", at=160),
    mv("depart", key="fleet:repo--c", id="c2", action="tombstoned", op="settle", state="running", job_id="jc", at=170),
]
f, c = NE.judge(clean, entries={"repo--c": {"id": "c2", "job_id": "jc", "state": "ended"}}, leases={"repo--a": {"n": 1, "at": 110}})
ok(f == [], "a landed job, a legacy entry replaced then cancelled, a job carried on by a put and tombstoned: clean (%s)" % f)
ok(c["departures"] == {"landed": 1, "superseded": 1, "cancelled": 1} and c["puts"] == 5 and c["claims"] == 1,
   "  the counts: one landed, one superseded, one cancelled; the carried put and the tombstone no departure (%s)" % c)

eaten = [mv("put", id="e1", job_id="e1", branch="b-e", repo="repo"),
         mv("depart", id="e1", action="removed", op="remove", state="running", why="its run ended", at=300)]
f, _ = NE.judge(eaten)
ok(rules(f) == ["N1", "N2"] and "its run's end" in f[0]["why"] and f[0]["host"] == H,
   "N1 and N2: an entry from before the ledger removed at its run's end, named on its writer (%s)" % rules(f))
f, _ = NE.judge([mv("depart", id="p1", action="removed", op="remove", state="parked", job_id="jp", at=300)])
ok(rules(f) == ["N1"] and "removed while parked" in f[0]["why"], "N1: a ledger job removed while parked, no proof (%s)" % f)
f, _ = NE.judge([mv("depart", id="d1", action="replaced", op="put", state="done", job_id="jd", next_id="d2", at=300)])
ok(rules(f) == ["N1"] and "done with no proof" in f[0]["why"], "N1: a done job replaced with no proof of its own (%s)" % f)
for proof, why in (({"road": "landed", "by": "x"}, "naming no commit"), ({"road": "cancelled", "by": "-"}, "by nobody"),
                   ({"road": "superseded"}, "no put"), ({"road": "transferred"}, "no migration"),
                   ({"road": "lost"}, "none of")):
    f, _ = NE.judge([mv("depart", id="x1", action="removed", op="remove", state="done", job_id="jx", proof=proof)])
    ok(rules(f) == ["N1"] and why in f[0]["why"], "N1: a proof %s (%s)" % (why, f and f[0]["why"]))
f, _ = NE.judge([mv("depart", id="t1", action="removed", op="remove", state="transferring", job_id="jt",
                    proof={"road": "transferred", "migration": "t1", "to": "scope=ab"})])
ok(f == [], "a transfer naming its migration: proved, and no N2 for its live state (%s)" % f)
f, _ = NE.judge([mv("depart", id="s1", action="replaced", op="put", state="running", next_id="s2", at=300)])
ok(rules(f) == ["N2"], "N2: an entry from before the ledger replaced while its run went on (%s)" % rules(f))
f, _ = NE.judge([mv("depart", id="w1", action="removed", op="cancel", state="running", why="cancelled by laptop")])
ok(f == [], "  a cancel of a running entry is no N2 (%s)" % f)

f, _ = NE.judge([mv("put", id="g1", job_id="jg", branch="b-g", repo="repo")], entries={})
ok(rules(f) == ["N3"] and "no departure" in f[0]["why"], "N3: a job put and gone with no line at all (%s)" % f)
f, _ = NE.judge([mv("put", id="g1", job_id="jg"), mv("depart", id="g1", action="replaced", op="put", state="queued",
                                                      job_id="jg", next_id="g2"), mv("put", id="g2", job_id="jg")],
                entries={"repo--a": {"id": "g9", "job_id": "jg"}})
ok(f == [], "  a job carried on under two later entries, an entry now: no N3 (%s)" % f)
held = [mv("put", id="h0", job_id="jh"), mv("claim", id="h0", job_id="jh", n=1),
        mv("held", id="h1", held="replace", live_id="h0", live_job="jh")]
f, _ = NE.judge(held + [mv("word", id="h0", word="cancel", state="done", job_id="jh", dropped_replace="h1"),
                        mv("depart", id="h0", action="removed", op="remove", state="done", job_id="jh",
                           proof={"road": "cancelled", "by": "a person"})])
ok(f == [], "  a held --replace a person's cancel dropped (named on its word line): no N3 (%s)" % f)
f, _ = NE.judge(held + [mv("depart", id="h0", action="replaced", op="settle", state="running", job_id="jh", next_id="h1",
                           proof={"road": "superseded", "next_id": "h1", "next_job": "jh2"}),
                        mv("word", id="h1", word="settle", state="queued", job_id="jh2", ended_job="jh")],
                entries={"repo--a": {"id": "h1", "job_id": "jh2"}})
ok(f == [], "  a held --replace that took the key at the run's settle: no N3 (%s)" % f)
f, _ = NE.judge(held, entries={"repo--a": {"id": "h0", "job_id": "jh", "state": "running", "replace": {"id": "h1"}}})
ok(rules(f) == [], "  a held --replace still waiting on the live job is on its entry now… (%s)" % f)
f, _ = NE.judge(held, entries={})
ok(rules(f) == ["N3", "N3"], "  …and with its job gone with no line, both puts are N3 (%s)" % rules(f))

f, _ = NE.judge([mv("claim", id="k1", n=2, at=10), mv("claim", id="k2", n=2, host="studio", at=20)])
ok(rules(f) == ["N4"] and f[0]["host"] == "studio" and "twice" in f[0]["why"],
   "N4: one lease number handed out twice on a key, named on the second claim (%s)" % f)
f, _ = NE.judge([mv("claim", id="k1", n=3)], leases={"repo--a": {"n": 2, "at": 1}})
ok(rules(f) == ["N4"] and "below" in f[0]["why"], "N4: leases.json below the log's claims (%s)" % f)
f, _ = NE.judge([mv("claim", id="k1", n=1, at=10), mv("claim", id="k2", n=2, at=20)], leases={"repo--a": {"n": 2, "at": 20}})
ok(f == [], "  numbers that rise, the file at the top: clean (%s)" % f)

# a branch is its queue key: an older writer's entry y1 took the key while x1 ran, with no line of x1's end (and y1's
# put is outside the window: its start alone names it, round 1 of the build review)
two = [mv("put", key="fleet:repo--x", id="x1", branch="b-x", repo="repo"),
       mv("start", key="fleet:repo--x", id="x1", state="running", at=200),
       mv("start", key="fleet:repo--x", id="y1", state="running", host="studio", at=210)]
f, _ = NE.judge(two, entries={"repo--x": {"id": "y1"}})
n5 = [x for x in f if x["rule"] == "N5"]
ok(rules(f) == ["N3", "N5"] and n5[0]["host"] == "studio" and n5[0]["repo"] == "repo",
   "N5: two starts of one branch with no end between, the second with no put line; x1 gone unsaid is N3 (%s)" % f)
other = [mv("put", key="fleet:repo--x", id="x1", branch="b-x", repo="repo"),
         mv("put", key="fleet:other--x", id="y1", branch="b-x", repo="other"),
         mv("start", key="fleet:repo--x", id="x1", state="running", at=200),
         mv("start", key="fleet:other--x", id="y1", state="running", host="studio", at=210)]
f, _ = NE.judge(other, entries={"repo--x": {"id": "x1"}, "other--x": {"id": "y1"}})
ok(f == [], "  the same branch name in two repos is two branches (%s)" % f)
ended = two[:2] + [mv("word", key="fleet:repo--x", id="x1", state="parked", at=205)] + two[2:]
f, _ = NE.judge(ended, entries={"repo--x": {"id": "y1"}})
ok(rules(f) == ["N3"], "  a run that ended before the second start: no N5 (%s)" % f)

print("  round 1 of the build review: the window, the hand-offs, the traces, a foreign line")
f, _ = NE.judge([mv("put", id="w1", job_id="w1", at=10)], removals=[{"key": "fleet:repo--a", "id": "w1",
                                                                      "action": "removed", "at": 20}], floor=50)
ok(f == [], "a put and a removal before the floor every writer keeps: not judged (%s)" % f)
f, _ = NE.judge([mv("put", id="w1", job_id="w1", at=10), mv("put", key="fleet:repo--b", id="w2", job_id="w2", at=60)],
                floor=50)
ok(rules(f) == ["N3"] and f[0]["id"] == "w2", "  one after it still judged (%s)" % f)
for word in ("requeue", "refuse", "set", "cancel", "settle"):
    f, _ = NE.judge([mv("depart", id="h1", job_id="jh", action="replaced", op=word, state="running",
                        proof={"road": "superseded", "next_id": "h2", "next_job": "jh2"})])
    ok(f == [], "a %s that hands a live ledger job to a waiting --replace: no N2 (%s)" % (word, f))
f, _ = NE.judge([mv("depart", id="h1", job_id="jh", action="replaced", op="expire-reservation", state="claimed",
                    proof={"road": "superseded", "next_id": "h2", "next_job": "jh2"})])
ok(f == [], "a peer's expiry of an unstarted claim that hands the key to a waiting --replace: no N2 (%s)" % f)
f, _ = NE.judge([mv("depart", id="h1", job_id="jh", action="replaced", op="claim", state="running",
                    proof={"road": "superseded", "next_id": "h2", "next_job": "jh2"})])
ok(rules(f) == ["N2"], "  a claim that took a running job's key: N2 (%s)" % f)
f, _ = NE.judge([mv("depart", id="t1", action="replaced", op="set", state="transferring", next_id="t2")])
ok(f == [], "a scope's transferring reservation re-keyed by a set: no N2 (%s)" % f)
f, _ = NE.judge([mv("depart", id="o1", action="removed", op="remove", state="running", why="its run ended")])
ok(rules(f) == ["N1", "N2"] and all(x.get("legacy") for x in f), "an entry from before the ledger: legacy N1 and N2 (%s)" % f)
f, c = NE.judge([mv("put", id=["x"]), mv("start", id="s1", branch=["b"], state="running")])
ok(c["malformed"] == 2 and f == [], "a line whose id or branch is no text is counted malformed, never a crash (%s %s)" % (f, c))
f, _ = NE.judge([mv("put", id="t1", job_id="t1", kind="finish"),
                 mv("depart", id="t1", action="tombstoned", state="ended", at=150)])
ok(rules(f) == ["N3"], "a tombstone is no trace of a finish that later vanished unsaid (%s)" % f)
f, _ = NE.judge([mv("put", id="g1", job_id="jg"), mv("depart", id="g1", job_id="jg", action="replaced", state="parked",
                                                       op="put", at=150), mv("put", id="g2", job_id="jg", at=150)])
ok("N3" in rules(f), "nor a carry of a job that later vanished unsaid (%s)" % f)
f, _ = NE.judge([mv("put", id="a1", job_id="ja"), mv("held", id="h1", held="replace", at=110),
                 mv("held", id="h2", held="replace", dropped_replace="h1", at=120)],
                entries={"repo--a": {"id": "a1", "job_id": "ja", "replace": {"id": "h2"}}})
ok(f == [], "a held --replace a second one dropped, named on its line: traced (%s)" % f)
lines = q.op_moves({"op": "put", "key": "repo--a", "entry": {"id": "h2"}},
                   {"id": "a1", "job_id": "ja", "state": "running", "replace": {"id": "h1"}},
                   {"id": "a1", "job_id": "ja", "state": "running", "replace": {"id": "h2"}}, None)
ok(lines and lines[-1].get("move") == "held" and lines[-1].get("dropped_replace") == "h1",
   "  op_moves' held line names the --replace it dropped (%s)" % lines)

lines = [mv("put", id="r1", job_id="r1"), mv("depart", id="r1", action="removed", op="cancel", state="queued",
                                              why="cancelled by laptop", at=150)]
f, _ = NE.judge(lines, removals=[{"key": "fleet:repo--a", "id": "r1", "action": "removed", "at": 150},
                                 {"key": "fleet:repo--z", "id": "z1", "action": "removed", "at": 160},
                                 {"key": "fleet:repo--old", "id": "o1", "action": "removed", "at": 5}])
ok(rules(f) == ["cut"] and f[0]["key"] == "fleet:repo--z",
   "cut: a departure in the removal log the moves log lacks; one older than the log's first line is not judged (%s)" % f)
f, _ = NE.judge([], entries={"repo--a": {"id": "a1"}})
ok(rules(f) == ["cut"], "cut: entries stand and the moves log is empty (%s)" % f)
f2, _ = NE.judge(eaten)
ok([x["fid"] for x in NE.judge(eaten)[0]] == [x["fid"] for x in f2], "  a finding's fid is the same on every read")

print("  round 2 of the build review: unstamped puts, a quiet store, foreign rows, the proof of a cancelled finish")
lines = [mv("put", key="fleet:repo--l", id="l1", job_id="jl", at=100),
         mv("put", key="fleet:repo--u", id="u1", job_id="u1", at=200),
         mv("depart", key="fleet:repo--u", id="u1", action="removed", op="remove", state="running", why="its run ended", at=300)]
f, _ = NE.judge(lines, entries={"repo--l": {"id": "l1", "job_id": "jl"}})
ok(rules(f) == ["N1", "N2"] and all(x.get("legacy") for x in f),
   "a job-less put after the store's ledger began (the switch read off, a relayed copy): legacy still (%s)" % f)
f, _ = NE.judge([mv("put", id="q1", job_id="jq", at=10)], entries={"repo--a": {"id": "q1", "job_id": "jq"}}, floor=50)
ok(f == [], "a quiet store whose lines are all before the floor: no empty-log cut (%s)" % f)
f, c = NE.judge([mv("put", id="z1", job_id="jz", at=10 ** 20)], removals=[{"key": "fleet:repo--a", "id": "z9",
                                                                            "action": "removed", "at": 10 ** 20}])
ok(c["malformed"] == 1 and f == [], "a time past any epoch is malformed, never a finding that will not print (%s)" % f)
f, c = NE.judge([mv("put", key="fleet:repo--m", id="m1", job_id="jm", at=100)],
                entries={"repo--m": {"id": "m1", "job_id": "jm", "branch": ["x"], "state": "queued"}})
ok(c["malformed"] == 1 and f == [], "a standing entry with a field that is no text: malformed, and its put no N3 (%s %s)" % (f, c))
ok("at ?" in q.audit_line({"rule": "cut", "key": "k", "at": 10 ** 20, "why": "w"}), "  and audit_line says so")
f, _ = NE.judge([mv("put", id="n1", job_id="jn")], entries={"repo--a": {"id": "n1", "job_id": "jn", "replace": {"id": ["x"]}}})
ok(f == [], "a nested id that is no text: no crash (%s)" % f)
f, _ = NE.judge([mv("claim", key="fleet:secret--x", id="k1", n=3)],
                entries={"stray": {"repo": "tools"}}, leases={"secret--x": {"n": 2, "at": 1}})
ok(rules(f) == ["N4"] and f[0]["repo"] is None, "an id-less finding never borrows an id-less row's repo (%s)" % f)
tomb = {"id": "ft1", "job_id": "jf", "kind": "finish", "state": "ended", "outcome": "cancelled", "ran_on": "studio"}
ok(q.departure_proof(tomb, None, "removed") == {"road": "cancelled", "by": "studio"},
   "a cancelled finish tombstone with no proof departs proved cancelled (%s)" % q.departure_proof(tomb, None, "removed"))
nxt = {"id": "ft2", "job_id": "jf2", "state": "queued"}
ok((q.departure_proof(tomb, nxt, "replaced") or {}).get("road") == "cancelled",
   "  and so when a put replaces it (%s)" % q.departure_proof(tomb, nxt, "replaced"))
real_ready = q.ledger_ready
q.ledger_ready = lambda store=None: (True, [])
try:
    ops = [{"op": "put", "key": "repo--o", "entry": {"id": "o1", "needs": []}},
           {"op": "put", "key": "repo--p", "entry": {"id": "p1", "job_id": "jp"}}]
    q.ledger_stamp(fleet(), ops)
    ok(ops[0]["entry"].get("job_id") and ops[0]["entry"].get("lease_n") == 0 and ops[0]["entry"].get("id") == "o1"
       and ops[1]["entry"]["job_id"] == "jp", "an outbox put with no job takes the ledger's fields at its replay (%s)" % ops)
    ops = [{"op": "resume", "key": "repo--r", "fallback": {"id": "r1", "needs": []}, "judged_needs": []}]
    q.ledger_stamp(fleet(), ops)
    ok(ops[0]["fallback"].get("job_id") and ops[0]["judged_needs"] == sorted(q.keep_needs([]))
       and ops[0]["judged_needs"] == sorted(ops[0]["fallback"]["needs"]),
       "a guarded resume's judged needs take the stamp's need too, or its replay is refused (%s)" % ops)
    st = fleet()
    q._DOWN[st.down_key()] = (time.monotonic(), "down")
    asked = []
    q.ledger_ready = lambda store=None: asked.append(1) or (True, [])
    ops = [{"op": "put", "key": "repo--d", "entry": {"id": "d1", "needs": []}}]
    q.ledger_stamp(st, ops)
    ok(asked == [] and not ops[0]["entry"].get("job_id"), "a home marked down: no switch read, no second wait (%s)" % asked)
    q._DOWN.clear()
finally:
    q.ledger_ready = real_ready
st = fleet()
st.fetch = lambda *a, **k: (_ for _ in ()).throw(OSError("read-only clone"))
got = q.audit_store(st, own_copy=True)
ok(got[0] is None and "OSError" in (got[2] or ""), "a store whose clone will not write reads unread, never a crash (%s)" % (got,))

print("  park's fix round: a key two repos share, a same-second hand-off, a lost line's wording, the stamp's one wait")
both = [mv("put", key="fleet:tools--t", id="p1", job_id="j1", repo="acme/tools"),
        mv("put", key="fleet:tools--t", id="p2", job_id="j2", repo="tools", at=110),
        mv("depart", key="fleet:tools--t", id="p2", job_id="j2", action="removed", op="cancel", state="queued",
           proof={"road": "cancelled", "by": "laptop"}, at=120),
        mv("claim", key="fleet:tools--t", id="p1", job_id="j1", n=3, at=130)]
f, _ = NE.judge(both, entries={"tools--t": {"id": "p1", "job_id": "j1"}}, leases={"tools--t": {"n": 2, "at": 1}})
ok(rules(f) == ["N4"] and f[0]["repo"] is None,
   "a key whose lines name two repos (one basename): an id-less finding takes neither (%s)" % f)
f, _ = NE.judge([dict(x, repo="tools") if x.get("repo") else x for x in both],
                entries={"tools--t": {"id": "p1", "job_id": "j1", "repo": "tools"}}, leases={"tools--t": {"n": 2, "at": 1}})
ok(rules(f) == ["N4"] and f[0]["repo"] == "tools", "  a key whose lines all name one repo: that one (%s)" % f)
hand = [mv("start", key="fleet:repo--h", id="i1", host="zeta", state="running", at=100),
        mv("claim", key="fleet:repo--h", id="i2", host="alpha", n=2, at=200),
        mv("start", key="fleet:repo--h", id="i2", host="alpha", state="running", at=200),
        mv("word", key="fleet:repo--h", id="i1", host="zeta", state="parked", at=200)]
f, _ = NE.judge(hand, entries={"repo--h": {"id": "i2"}})
ok("N5" not in rules(f), "N5: a run ended in the second the next start was written, its line after it: a hand-off (%s)" % f)
late = hand[:3] + [dict(hand[3], at=201)]
f, _ = NE.judge(late, entries={"repo--h": {"id": "i2"}})
ok(rules(f) == ["N5"], "  ended a second later: two starts with no end between (%s)" % rules(f))
again = [mv("start", key="fleet:repo--h", id="i1", state="running", at=200)] + hand[1:3]
f, _ = NE.judge([mv("word", key="fleet:repo--h", id="i1", state="parked", at=200)] + again, entries={"repo--h": {"id": "i2"}})
ok(rules(f) == ["N5"], "  an end before its own start in that second ends nothing (%s)" % rules(f))
f, _ = NE.judge([], removals=[{"key": "fleet:repo--a", "id": "r1", "action": "removed", "at": 100, "host": H}])
ok(rules(f) == ["cut"] and "or its writer's own log did not build" in f[0]["why"],
   "cut names both roads to a lost line: an older writer's commit, or its writer's own log (%s)" % (f and f[0]["why"]))
tomb = [mv("put", key="fleet:repo--f", id="n1", job_id="jn", kind="finish", at=1600),
        mv("depart", key="fleet:repo--f", id="t1", job_id="jt", action="replaced", op="put", state="ended",
           next_id="n1", at=1600)]
f, c = NE.judge(tomb, entries={"repo--f": {"id": "n1", "job_id": "jn"}}, floor=1500)
ok(rules(f) == ["N1"] and f[0].get("legacy") and c["legacy"] == 1,
   "an ended finish another job's put replaced with no proof (main's writer): a departure, listed legacy (%s)" % f)
f, _ = NE.judge([mv("put", key="fleet:repo--f", id="t1", job_id="jt", kind="finish", at=1550)] + tomb,
                entries={"repo--f": {"id": "n1", "job_id": "jn"}}, floor=1500)
ok(rules(f) == ["N1"] and f[0].get("legacy"), "  its put in the window too: no false N3 (%s)" % rules(f))
f, _ = NE.judge([mv("put", key="fleet:repo--f", id="n1", job_id="jt", at=1600), dict(tomb[1])],
                entries={"repo--f": {"id": "n1", "job_id": "jt"}}, floor=1500)
ok(f == [], "  the same job carried on by its put: no departure (%s)" % f)
f, _ = NE.judge([mv("put", key="fleet:repo--v", id="v2", job_id="jv2", at=1600),
                 mv("depart", key="fleet:repo--v", id="v1", job_id="jv", action="replaced", op="put", state="parked",
                    next_id="v2", at=1600)], entries={"repo--v": {"id": "v2", "job_id": "jv2"}}, floor=1500)
ok(rules(f) == ["N1"] and not f[0].get("legacy") and "replaced by another job" in f[0]["why"],
   "a ledger job another job's put replaced with no proof: N1 (%s)" % f)
f, c = NE.judge([mv("depart", id="x9", job_id="j9", action="removed", op="remove", state="queued",
                    proof={"road": ["landed"]}, at=3000)])
ok(c["malformed"] == 1 and f == [], "a proof whose road is no text: malformed, never a judge that crashes (%s %s)" % (f, c))
f, _ = NE.judge([mv("depart", id="r1", job_id="jr", action="removed", op="remove", state="transferring", at=300)])
ok(rules(f) == ["N1", "N2"] and all(x.get("legacy") for x in f) and "transfer's release" in f[0]["why"],
   "a transfer's release main's writer left with no proof: listed legacy, never failed (%s)" % f)
f, c = NE.judge([mv("depart", id="x8", job_id="j8", action="replaced", op="put", state="queued", next_id=["x"], at=300)])
ok(c["malformed"] == 1 and f == [], "a next_id that is no text: malformed, never a judge that crashes (%s %s)" % (f, c))
day0 = q.dt.datetime(2026, 12, 6, tzinfo=q.dt.timezone.utc)
ok(q.audit_floor(int(day0.timestamp()) + 3600) == int((day0 - q.dt.timedelta(days=q.LOG_DAYS - 1 - q.LOG_SKEW_DAYS)).timestamp()),
   "the floor leaves out the oldest day a writer a day ahead has dropped (%s)" % q.audit_floor(int(day0.timestamp()) + 3600))
q._jupdate(q.AUDIT_FILE, lambda d: d.update(at="x"))
real_all = q.audit_all
q.audit_all = lambda: ([], {}, [])
try:
    ran = q.audit_pass()
finally:
    q.audit_all = real_all
ok(ran is not None and q._jread(q.AUDIT_FILE).get("at") == now,
   "an `at` in audit.json that is no number reads as never: the pass runs and its stamp heals it (%s)" % q._jread(q.AUDIT_FILE))
q._jupdate(q.AUDIT_FILE, lambda d: d.update(at=now + 86400))
q.audit_all = lambda: ([], {}, [])
try:
    ran = q.audit_pass()
finally:
    q.audit_all = real_all
ok(ran is not None and q._jread(q.AUDIT_FILE).get("at") == now,
   "an `at` in the future (a clock ahead, then stepped back) reads as never: the pass runs and restamps (%s)" % q._jread(q.AUDIT_FILE))
f, _ = NE.judge([mv("depart", id="lp", action="removed", op="remove", state="done", job_id="jl",
                    proof={"road": "landed", "by": "h", "why": "its PR #7 merged into main at 26e6eba"})])
ok(rules(f) == ["N1"] and f[0].get("legacy"),
   "a landed park proved by its why alone (main's park_spent before S6 landed): listed legacy, never failed (%s)" % f)
st = fleet()


def unreachable(*a, **k):
    q._DOWN[st.down_key()] = (time.monotonic(), "no answer")
    st.offline = "no answer"
    raise q.Unreachable("no answer")


st.fetch = unreachable
q._LEDGER.clear()
ops = [{"op": "put", "key": "repo--w", "entry": {"id": "w1", "needs": []}}]
q.ledger_stamp(st, ops)
ok(st.down_key() in q._DOWN and not ops[0]["entry"].get("job_id"),
   "a replay whose switch read found the home down keeps the mark: its do waits no second time (%s)" % q._DOWN)
q._DOWN.clear()
q.ledger_stamp(st, ops)
ok(st.down_key() not in q._DOWN, "  a switch read before the flush leaves the do its own try (%s)" % q._DOWN)
q._LEDGER.clear()
q._DOWN.clear()
real_rr, real_stores = q.common.read_registry, q.stores
asked = []
q.common.read_registry = lambda *a, **k: (None, False)
q.stores = lambda reg=None, *a, **k: asked.append(reg) or []
try:
    q.audit_all()
finally:
    q.common.read_registry, q.stores = real_rr, real_stores
ok(asked == [{}], "no registry file: no scopes, never a second read of it (%s)" % asked)
q.audit_verdict([], {"fleet": {"cached": True}, "scope=ab": {"cached": False}}, [], now)
v = json.loads((q.logdir() / q.AUDIT_VERDICT).read_text())
ok(v.get("cached") == ["fleet"], "the verdict names a store read from this host's last fetch (%s)" % v)
reset()
s = fleet()
s.do([{"op": "put", "key": "repo--y", "entry": ljob("y")}], "put y")
real_ma = q.moves_audit
fids = []
try:
    for held in (3, 5):
        q.moves_audit = lambda *a, held=held, **k: ([], ["2026-12-06 laptop: 1 of this host's %d line(s) are missing "
                                                         "from the ref (an older writer's commit)" % held])
        got = q.audit_store(fleet(), own_copy=True)
        fids += [x["fid"] for x in got[0] or [] if x.get("copy")]
finally:
    q.moves_audit = real_ma
ok(len(fids) == 2 and fids[0] != fids[1], "a second loss on one day is a finding of its own (%s)" % fids)
reset()

print("  the transfer's proof (S6: a migration's removal of a ledger copy left with none)")
E = {"repo--t": ljob("t", state=q.TRANSFERRING)}
before = dict(E["repo--t"])
op = {"op": "remove", "key": "repo--t", "migration": before["id"], "transferred": True, "to": "scope=ab"}
res, deps = q.apply_changes(E, [op], moves=[])
ok(res == [(True, "removed")] and deps and deps[0].get("proof") == {"road": "transferred", "migration": before["id"],
                                                                     "to": "scope=ab"},
   "a transfer's removal departs proved transferred, naming its migration and store (%s)" % (deps and deps[0].get("proof")))
got = q.op_moves(op, before, None, "removed")
ok(got and got[0].get("proof", {}).get("road") == "transferred", "  …and its depart line carries the proof (%s)" % got)
ok(q.departure_proof(before, None, "removed", {"op": "remove", "migration": "other", "transferred": True}) is None,
   "  a removal naming another copy's migration is no transfer of this one")

print("  `dispatch-queue audit --no-eat` on a queue home")
reset()
rc, out, err = cli("audit", *CTX)
ok(rc == 2 and "--no-eat" in err, "audit names its audit: exit 2 without --no-eat (%d %s)" % (rc, err.strip()))
s = fleet()
k = "repo--j1"
s.do([{"op": "put", "key": k, "entry": ljob("j1")}], "put j1")
s.do([{"op": "claim", "key": k, "host": H, "at": now, "job": "lab.j1", "cond": {"id": "j1-put1"}}], "claim j1")
s.do([{"op": "set", "key": k, "fields": {"state": "running", "session": "sess-run", "started": now}, "cond": {"id": "j1-put1"}}],
     "started j1")
e = s.entries()[k]
s.do([q.end_op(k, e, {"session": "sess-run"})], "ended j1")
s.do([{"op": "prove", "key": k, "job_id": "job-j1", "proof": {"tip": "c0ffee", "by": H}, "at": now}], "landed j1")
s.do([{"op": "remove", "key": k, "cond": {"id": "j1-put1", "state": q.DONE}, "why": "done, kept 7 days"}], "drop j1")
s.do([{"op": "put", "key": "repo--j2", "entry": ljob("j2")}], "put j2")
s.do([{"op": "cancel", "key": "repo--j2", "by": "sess-put", "at": now}], "cancel j2")
rc, out, err = cli("audit", "--no-eat", *CTX)
ok(rc == 0 and out.strip().endswith("no-eat: clean") and "fleet: 1 departure(s) (1 landed)" in out,
   "a job landed and dropped from done, one cancelled and kept done: exit 0, clean (%d %s %s)" % (rc, out.strip()[-300:], err.strip()[-200:]))
rc, out, err = cli("audit", "--no-eat", "--json", *CTX)
d = json.loads(out) if rc == 0 and out.strip() else {}
ok(d.get("findings") == [] and d.get("stores", {}).get("fleet", {}).get("puts") == 2 and d.get("unread") == [],
   "  --json: one object, the store's counts, no finding, nothing unread (%s)" % out.strip()[:200])

s = fleet()
# an entry from before the ledger (no job_id), put a day before the store's first ledger put: its removal is taken
# from any state, as main's was
os.environ["DISPATCH_QUEUE_NOW"] = str(now - 86400)
s.do([{"op": "put", "key": "repo--old1", "entry": dict(ljob("old1"), job_id=None, needs=[])}], "put old1")
s.do([{"op": "set", "key": "repo--old1", "fields": {"state": "running", "session": "s-old"}, "cond": {"id": "old1-put1"}}], "run old1")
s.do([{"op": "remove", "key": "repo--old1", "cond": {"id": "old1-put1"}, "why": "its run ended"}], "drop old1")
os.environ["DISPATCH_QUEUE_NOW"] = str(now)
s.do([{"op": "put", "key": "repo--g", "entry": ljob("g")}], "put g")
rewrite(drop=["queue/repo--g.json"])
rc, out, err = cli("audit", "--no-eat", *CTX)
fl = out.splitlines()
ok(rc == 3 and any(x.startswith("LEGACY N1 fleet:repo--old1") for x in fl) and any(x.startswith("LEGACY N2 fleet:repo--old1") for x in fl)
   and any(x.startswith("FINDING N3 fleet:repo--g") for x in fl)
   and out.strip().endswith("no-eat: 1 finding(s): N3 1; 2 legacy (an entry from before the ledger: no proof to judge)"),
   "an entry removed at its run's end and a job a hand edit took off the ref: exit 3, N1, N2 and N3 named (%d %s)" % (rc, out.strip()[-500:]))
rc, out, err = cli("audit", "--no-eat", "--since", str(now + 1), *CTX)
ok(rc == 0 and out.strip().endswith("no-eat: clean"), "  --since past them names none (%d %s)" % (rc, out.strip()[-120:]))
rewrite(drop=[x for x in subprocess.run(QGIT + ["ls-tree", "-r", "--name-only", q.REF], capture_output=True, text=True).stdout.split()
              if x.startswith(q.LOG_DIR + "/")])
rc, out, err = cli("audit", "--no-eat", *CTX)
ok(rc == 3 and "FINDING cut fleet" in out and "missing from the ref" in out and "the moves log has no line of it" in out,
   "a commit that cut the moves log: `cut`, from this host's copy and from the removal log (%d %s)" % (rc, out.strip()[-400:]))
rc, out, err = cli("audit", "--no-eat", "--since", str(now + 3600), *CTX)
ok(rc == 3 and "the moves log is empty" in out, "  --since keeps a finding of the store's state now, which has no time (%d)" % rc)

print("  `moves --audit` names the ledger's switch beside the protocol")
rc, out, err = cli("moves", "--audit", *CTX)
ok("ledger (protocol 3): " in out, "its line is there (%s)" % [x for x in out.splitlines() if "ledger" in x])

print("  the sweep's pass: a verdict on every host, the weekly host's card, each finding said once")
reset()
s = fleet()
s.do([{"op": "put", "key": "repo--c1", "entry": ljob("c1")}], "put c1")
rewrite(drop=["queue/repo--c1.json"])
real = q.common.weekly_host
q.common.weekly_host = lambda job, scope=None: ("skip", "skipped: another host", [])
try:
    got = q.audit_pass(force=True)
    v = json.loads((q.logdir() / q.AUDIT_VERDICT).read_text())
    ok(got is not None and rules(got) == ["N3"] and v.get("findings") == 1 and v.get("rules") == {"N3": 1}
       and v.get("stores") == ["fleet"] and "repo--c1" not in json.dumps(v),
       "a host the weekly jobs skip: its verdict written, counts and no key (%s)" % v)
    ok(cards() == [] and "seen" not in q._jread(q.AUDIT_FILE), "  …and no card, no finding marked said (%s)" % cards())
    ok(q.audit_pass() is None, "  a second pass within the hour does not run")
    q.common.weekly_host = lambda job, scope=None: ("run", "", [])
    q.audit_pass(force=True)
    ok(cards() == [], "the weekly host's first pass: what stands is history, no card (%s)" % cards())
    s = fleet()
    s.do([{"op": "put", "key": "repo--c2", "entry": ljob("c2")}], "put c2")
    rewrite(drop=["queue/repo--c2.json"])
    q.audit_pass(force=True)
    cs = cards()
    ok(len(cs) == 1 and cs[0].get("key") == "fleet" and "1 new finding(s): N3 1" in cs[0].get("why", ""),
       "  a later finding: one card for the store, naming the new one alone (%s)" % cs)
    q.audit_pass(force=True)
    ok(len(cards()) == 1, "  the next pass says nothing new (%d cards)" % len(cards()))
    s = fleet()
    s.do([{"op": "put", "key": "repo--c3", "entry": ljob("c3")}], "put c3")
    rewrite(drop=["queue/repo--c3.json"])
    sent = q.audit_card
    q.audit_card = lambda store, found, t: False
    try:
        q.audit_pass(force=True)
    finally:
        q.audit_card = sent
    q.audit_pass(force=True)
    cs = cards()
    ok(len(cs) == 2 and "1 new finding(s): N3 1" in cs[-1].get("why", ""),
       "  a card the logbook did not take is said again at the next pass (%s)" % cs[1:])
    seen = q._jread(q.AUDIT_FILE).get("seen") or {}
    ok(sorted(seen) == ["fleet"] and len(seen["fleet"]) == 3, "  `seen` is kept per store (%s)" % sorted(seen))
    receipt = os.path.join(str(q.common.CONFIG), "wharf-runs/builder-source")
    os.makedirs(os.path.dirname(receipt), exist_ok=True)
    with open(receipt, "w") as fh:
        fh.write("{}\n")
    try:
        s = fleet()
        s.do([{"op": "put", "key": "repo--c4", "entry": ljob("c4")}], "put c4")
        rewrite(drop=["queue/repo--c4.json"])
        got = q.audit_pass(force=True)
        v = json.loads((q.logdir() / q.AUDIT_VERDICT).read_text())
        ok(got is not None and v.get("findings") == 4 and len(cards()) == 2,
           "a builder login (its make receipt) writes its verdict and files no card, though weekly_host says run (%s %s)"
           % (v.get("findings"), cards()[2:]))
    finally:
        os.remove(receipt)
    stamp = q._jread(q.AUDIT_FILE).get("at")
    ok(q.audit_pass() is None and q._jread(q.AUDIT_FILE).get("at") == stamp,
       "  the hour's gate reads and stamps under one lock: a pass within the hour neither runs nor stamps")
finally:
    q.common.weekly_host = real

print("  the card's guard reads the repo the log names, never the key's basename")


class StubHl:
    @staticmethod
    def guard_unread():
        return False

    @staticmethod
    def guarded(repo):
        return repo.split("/")[0] == "acme"


class StubAsk:
    helmlib = StubHl
    notes = []

    @classmethod
    def issue_note(cls, title, body, note, labels=()):
        cls.notes.append((title, body))
        return 7, True, None


saved = (q.helm_ask, q.common.config_lines)
q.helm_ask = lambda: (StubAsk, None)
q.common.config_lines = lambda key, *a, **k: ["owner/logbook"] if key == "helm/logbook-repo" else saved[1](key, *a, **k)
try:
    base = {"rule": "N3", "id": "e1", "job_id": "e1", "host": "laptop", "at": now, "why": "put and gone", "fid": "f"}
    for repo, key, shut, why in (("acme/tools", "fleet:tools--t", True, "a repo under a guarded folder"),
                                 (None, "fleet:tools--t", True, "a keyed finding whose repo the log does not name"),
                                 ("tools", "fleet:tools--t", False, "an open repo")):
        StubAsk.notes = []
        okd = q.audit_card("fleet", [dict(base, repo=repo, key=key)], now)
        title, body = StubAsk.notes[-1]
        ok(okd and ("kept from the logbook" in title) == shut and ("tools--t" in body) != shut,
           "%s: %s (%s)" % (why, "counts only" if shut else "named", title))
finally:
    q.helm_ask, q.common.config_lines = saved
reset()

print("failed: %d" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

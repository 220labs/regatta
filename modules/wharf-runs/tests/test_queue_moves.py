#!/usr/bin/env python3
"""S1 of docs/queue-no-eat-2026-11-16.md (built once with queue-issues S1): the moves log. Every queue write that moves
an entry appends one line per move to `log/<day>/<host>.jsonl` in the same commit; each write builds its host's day file
from the round's own read, a host's local copy restores what an older writer's commit dropped, 14 days are kept, each
key's high-water lease number outlives its entry, and every host's row says the protocol it speaks.

Run by test_queue.sh, inside its scratch HOME, config dir, queue home and stand-in launchctl:
    python3 test_queue_moves.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import ast
import contextlib
import importlib.machinery
import io
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path
from unittest import mock

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
B = Path(QB).parent
sys.dont_write_bytecode = True   # no __pycache__ beside bin/dispatch-queue (AGENTS.md: a tree scan meets it on CI)
q = importlib.machinery.SourceFileLoader("dq_moves", QB).load_module()
QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
URL = str(T / "queue.git")
CTX = ["--cap", "3", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
REPO = T / "repo"
HOOK = T / "queue.git" / "hooks" / "pre-receive"
QL = q.logdir() / "queue.jsonl"
DAY = 86400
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
    for p in (q.qdir(), QL, q.logdir() / "run-seed-runs"):
        p = own(p)
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    for d in (q.agents(), q.run_jobs()):
        for p in (d.glob("*.plist") if d.is_dir() else []):
            own(p).unlink()
    own(HOOK).unlink(missing_ok=True)
    q._FRESH.clear(); q._DOWN.clear()


def cli(*args, host="laptop", at=None):
    e = dict(os.environ, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0")
    # every call on the suite's one clock unless a case moves it: a run across 00:00 UTC files no write under the next
    # day (round 2's item 4), and an in-process fleet(at=…) never moves a later CLI call's clock
    e["DISPATCH_QUEUE_NOW"] = str(now if at is None else at)
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=e)
    return r.returncode, r.stdout, r.stderr


def branch(topic):
    return "claude/laptop/2026-11-22-" + topic


def enqueue(topic, host="laptop", at=None):
    return cli("enqueue", "--repo", str(REPO), "--branch", branch(topic), *CTX, host=host, at=at)


def tip():
    return subprocess.run(QGIT + ["rev-parse", "-q", "--verify", q.REF], capture_output=True, text=True).stdout.strip()


def day_file(host, at):
    r = subprocess.run(QGIT + ["show", "%s:log/%s/%s.jsonl" % (q.REF, q.log_day(at), host)], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def lines(host, at):
    return [json.loads(x) for x in (day_file(host, at) or "").splitlines()]


def leases():
    r = subprocess.run(QGIT + ["show", "%s:%s" % (q.REF, q.LEASES_FILE)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def entry(topic):
    r = subprocess.run(QGIT + ["show", "%s:queue/repo--%s.json" % (q.REF, topic)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def fleet(host="laptop", at=None):
    os.environ["DISPATCH_HOST"] = host
    os.environ["DISPATCH_QUEUE_NOW"] = str(now if at is None else at)
    q._FRESH.clear(); q._DOWN.clear()
    return q.Fleet(URL)


def syn(topic):
    """A synthetic queued entry of TOPIC, for a put made in-process."""
    return {"id": topic + "id", "branch": branch(topic), "repo": str(REPO), "state": "queued", "queued_at": now}


def older_writer():
    """A commit as main's dispatch-queue writes it (before S1): the root rebuilt from queue/, retired.json and
    removals.jsonl alone, so log/ and leases.json are gone."""
    base = tip()
    tree = subprocess.run(QGIT + ["ls-tree", base], capture_output=True, text=True).stdout
    keep = "".join(x + "\n" for x in tree.splitlines() if x.split("\t")[-1] in ("queue", "retired.json", q.REMOVALS_FILE))
    root = subprocess.run(QGIT + ["mktree"], input=keep, capture_output=True, text=True).stdout.strip()
    c = subprocess.run(QGIT + ["commit-tree", root, "-m", "an older writer"], capture_output=True, text=True).stdout.strip()
    subprocess.run(QGIT + ["update-ref", q.REF, c, base], check=True)


def brief(topic, text):
    """BRANCH's brief committed on its own branch in the suite's repo, as dispatch's seed leaves it."""
    g = ["git", "-C", str(REPO)]
    subprocess.run(g + ["checkout", "-q", "-B", branch(topic), "main"], check=True)
    p = REPO / "docs" / "handoff" / ("2026-11-22-%s.md" % topic)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    subprocess.run(g + ["add", "docs"], check=True)
    subprocess.run(g + ["commit", "-qm", "brief " + topic], check=True)
    subprocess.run(g + ["checkout", "-q", "main"], check=True)


now = q.now()
os.environ["DISPATCH_QUEUE_NOW"] = str(now)   # one clock from here on, this process's as every CLI call's (cli)

print("  a line per put, claim, start, word and departure, in the write's own commit")
reset()
brief("m1", "Task: a synthetic step.\nSteps: S1, S3 of docs/synthetic-2026-11-16.md\n")
rc, out, err = enqueue("m1")
e = entry("m1")
got = lines("laptop", now)
ok(rc == 0 and e and len(got) == 1, "a put: one line in log/<day>/laptop.jsonl (%d %s %s)" % (rc, err.strip()[-120:], got))
put = got[0] if got else {}
ok(put.get("move") == "put" and put.get("key") == "fleet:repo--m1" and put.get("id") == (e or {}).get("id")
   and put.get("job_id") == (e or {}).get("id") and put.get("kind") == "build" and put.get("state") == "queued"
   and put.get("branch") == branch("m1") and put.get("host") == "laptop" and isinstance(put.get("at"), int),
   "  the put names its key, entry and job id, kind, state, branch, host and time (%s)" % put)
ok(put.get("steps") == ["docs/synthetic-2026-11-16.md S1", "docs/synthetic-2026-11-16.md S3"],
   "  …and the steps its brief's Steps: line names (%s)" % put.get("steps"))
c = subprocess.run(QGIT + ["show", "--stat", "--format=%s", q.REF], capture_output=True, text=True).stdout
ok("enqueue repo--m1" in c and "log/" in c and "queue/repo--m1.json" in c, "  the line is in the put's own commit")
s = fleet()
k = "repo--m1"
s.do([{"op": "claim", "key": k, "host": "laptop", "at": now, "job": "org.example.claude.dispatch.m1", "cond": {"id": e["id"]}}], "claim m1")
s.do([{"op": "set", "key": k, "fields": {"seen_at": now + 1}, "cond": {"id": e["id"]}}], "seen m1")
s.do([{"op": "set", "key": k, "fields": {"state": "running", "session": "sess-m1", "started": now}, "cond": {"id": e["id"]}}], "started m1")
s.do([{"op": "set", "key": k, "fields": {"state": "waiting"}, "cond": {"id": e["id"]}, "why": "waits on a run"}], "waiting m1")
got = lines("laptop", now)
ok([x["move"] for x in got] == ["put", "claim", "start", "word"],
   "a claim, a start and a word each a line; a heartbeat (seen_at) none (%s)" % [x["move"] for x in got])
ok(got[1].get("n") == 1 and got[1].get("claimed_by") == "laptop", "  the claim is lease 1 of its key (%s)" % got[1])
ok(got[2].get("session") == "sess-m1" and got[2].get("was") == "claimed", "  the start names its session and the state it left")
ok(got[3].get("state") == "waiting" and got[3].get("why") == "waits on a run", "  the word names its state and why")
rc, out, err = cli("cancel", "--repo", str(REPO), "--branch", branch("m1"), *CTX)
got = lines("laptop", now)
ok(got[-1]["move"] == "depart" and got[-1].get("action") == "removed" and got[-1].get("state") == "waiting"
   and got[-1].get("id") == e["id"], "a departure: removed, from the state it was in (%s)" % got[-1])
ok((leases() or {}).get(k, {}).get("n") == 1, "  the key's lease number outlives its entry (%s)" % leases())

print("  a re-put after the entry left starts above the key's high-water lease number")
enqueue("m1")
e2 = entry("m1")
s = fleet()
s.do([{"op": "claim", "key": k, "host": "laptop", "at": now, "job": "j2", "cond": {"id": e2["id"]}}], "claim m1 again")
ok(lines("laptop", now)[-1].get("n") == 2 and leases()[k]["n"] == 2, "lease 2, never 1 again (%s)" % lines("laptop", now)[-1])
ok(lines("laptop", now)[-2]["move"] == "put" and lines("laptop", now)[-2]["id"] == e2["id"], "  the re-put its own line")

print("  a replacement is its departure, then the new put")
enqueue("m2")
first = entry("m2")
enqueue("m2", host="buildbox")
bb = lines("buildbox", now)
ok([x["move"] for x in bb] == ["depart", "put"] and bb[0].get("action") == "replaced" and bb[0].get("id") == first["id"]
   and bb[0].get("next_id") == entry("m2")["id"], "buildbox's own file: replaced, then its put (%s)" % [x["move"] for x in bb])
ok(lines("laptop", now)[-1]["key"] == "fleet:repo--m2", "  laptop's file is laptop's alone")

print("  two writers on one host: both lines, none lost, none reordered")
gate = own(T / "barrier")
gate.mkdir()
before = day_file("laptop", now)
HOOK.write_text('#!/bin/sh\ntouch "%s/$$"; i=0\nwhile [ "$(ls "%s" | wc -l)" -lt 2 ] && [ $i -lt 200 ]; do sleep 0.1; i=$((i + 1)); done\nexit 0\n'
                % (gate, gate))
HOOK.chmod(0o755)
env = dict(os.environ, DISPATCH_HOST="laptop", DISPATCH_QUEUE_PUT_PAUSE="0")
env["DISPATCH_QUEUE_NOW"] = str(now)
ps = [subprocess.Popen([sys.executable, QB, "enqueue", "--repo", str(REPO), "--branch", branch(t), *CTX],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env) for t in ("both1", "both2")]
outs = [p.communicate(timeout=180) for p in ps]
own(HOOK).unlink()
shutil.rmtree(gate)
after = day_file("laptop", now) or ""
new = [json.loads(x) for x in after[len(before):].splitlines()] if after.startswith(before) else None
ok([p.returncode for p in ps] == [0, 0] and new is not None and sorted(x["key"] for x in new) == ["fleet:repo--both1", "fleet:repo--both2"],
   "both puts' lines after the file as it was, one each (%s)" % (([p.returncode for p in ps], new),))
local = (fleet().log_dir() / (q.log_day(now) + ".jsonl")).read_text()
ok(local == after, "  this host's copy holds the file as the ref does")

print("  a lost race leaves no line")
s = fleet()
real = s.push
calls = []


def lose_once(commit, base, **kw):
    calls.append(commit)
    if len(calls) == 1:
        enqueue("race2", host="buildbox")   # another host's write lands first: this round's lease is stale
        return "lost", "stale info"
    return real(commit, base, **kw)


s.push = lose_once
before = day_file("laptop", now)
enqueue_ops = [{"op": "put", "key": "repo--race1", "entry": syn("race1")}]
s.do(enqueue_ops, "enqueue repo--race1 by laptop")
after = day_file("laptop", now)
got = [json.loads(x) for x in after[len(before):].splitlines()]
ok(len(calls) == 2 and [x["key"] for x in got] == ["fleet:repo--race1"], "the round that lost wrote nothing; its retry one line (%s)" % got)
ok(any(x["key"] == "fleet:repo--race2" for x in lines("buildbox", now)), "  the winner's line stands in its host's file")
s = fleet()
s.push = lambda commit, base, **kw: ("lost", "stale info")
before = day_file("laptop", now)
s.do([{"op": "put", "key": "repo--race3", "entry": syn("race3")}], "enqueue race3")
ok(day_file("laptop", now) == before and (fleet().log_dir() / (q.log_day(now) + ".jsonl")).read_text() == before,
   "every round lost: no line on the ref, none in this host's copy (the op waits in the outbox)")
for p in (q.qdir() / "outbox").glob("*.json"):
    own(p).unlink()

print("  a stale copy is no base: a sibling's save between two reads drops nothing (round 1's items 1 and 7)")
cur = day_file("laptop", now)
cp = fleet().log_dir() / (q.log_day(now) + ".jsonl")
cp.write_text("".join(cur.splitlines(True)[:1]))   # the text an earlier save left, beside no id of its own
enqueue("stale-copy")
got = day_file("laptop", now) or ""
ok(got.startswith(cur) and json.loads(got[len(cur):].splitlines()[0])["key"] == "fleet:repo--stale-copy",
   "the ref's lines all kept, the new one after them")
ok(cp.read_text() == got, "  and the copy holds the ref's file again")

print("  an older writer's commit drops the log; each host's next write restores its own lines")
mine = day_file("laptop", now)
bbs = day_file("buildbox", now)
hw = leases()
older_writer()
ok(day_file("laptop", now) is None and leases() is None, "the older writer's commit has no log/ and no leases.json")
rc, out, err = cli("moves", "--audit", *CTX)
ok(rc == 3 and "FINDING" in out and "missing from the ref" in out, "  moves --audit names the lines this host's copy holds and the ref lacks (%d)" % rc)
enqueue("after-old")
restored = day_file("laptop", now) or ""
ok(restored.startswith(mine) and json.loads(restored[len(mine):].splitlines()[0])["key"] == "fleet:repo--after-old"
   and len(restored[len(mine):].splitlines()) == 1, "laptop's next write restores its lines in their order, then its new one")
ok(day_file("buildbox", now) is None, "  another host's lines wait for that host's own write")
ok(leases() == hw, "  the lease numbers come back from this host's copy (%s)" % leases())
enqueue("bb-after", host="buildbox")
ok((day_file("buildbox", now) or "").startswith(bbs), "  …and buildbox's next write restores buildbox's")
rc, out, err = cli("moves", "--audit", *CTX)
ok(rc == 0 and "FINDING" not in out, "moves --audit is clean again (%d %s)" % (rc, out.strip()[-200:]))
cli("cancel", "--repo", str(REPO), "--branch", branch("m1"), *CTX)
enqueue("m1")
s = fleet()
e3 = entry("m1")
s.do([{"op": "claim", "key": k, "host": "laptop", "at": now, "job": "j3", "cond": {"id": e3["id"]}}], "claim m1 a third time")
ok(lines("laptop", now)[-1].get("n") == 3, "  a claim after the drop is lease 3: the number never went back")

print("  14 days kept: a host's newest 14 day files, none past 28 days (log_kept; the landing review, round 2)")
reset()   # a fleet whose only days are this case's
old = now - 30 * DAY
enqueue("long-ago", at=old)
ok(day_file("laptop", old) is not None, "a write 30 days ago filed under its own day")
s = fleet(at=old + 10 * DAY)
s.do([{"op": "set", "key": "repo--long-ago", "fields": {"priority": "high"}, "cond": {"id": entry("long-ago")["id"]}}], "raise")
ok(day_file("laptop", old) is not None and lines("laptop", old + 10 * DAY)[-1].get("fields") == ["priority"],
   "  ten days on: still kept, and a field's change is a `set` naming it")
cli("cancel", "--repo", str(REPO), "--branch", branch("long-ago"), *CTX)
ok(day_file("laptop", old) is not None, "  the first write after 20 silent days drops nothing (past every day on the ref: round 3)")
enqueue("long-ago2")
ok(day_file("laptop", old) is None and day_file("laptop", now) is not None, "  at the next write the 30-day-old day is gone (past 28 days), today's kept")
copy = fleet().log_dir()
ok(not (copy / (q.log_day(old) + ".jsonl")).exists(), "  …and from this host's copy")
s = fleet(at=old)
s.do([{"op": "put", "key": "repo--behind", "entry": syn("behind")}], "a host whose clock is behind")
ok(day_file("laptop", now) is not None, "  a write from a host whose clock is 30 days behind keeps today's day (a later day stays)")
fleet()

print("  a host whose clock runs ahead drops no other host's days (round 1's item 3)")
fleet()
enqueue("here-lap")
enqueue("here-bb", host="buildbox")
enqueue("ahead", at=now + DAY)
ok(day_file("buildbox", now) is not None and day_file("laptop", now) is not None and day_file("laptop", now + DAY) is not None,
   "a write a day ahead (a UTC midnight apart) adds its own day and drops none")
s = fleet(at=now + DAY + 60)
s.do([{"op": "set", "key": "repo--ahead", "fields": {"priority": "high"}, "cond": {"id": entry("ahead")["id"]}}], "raise ahead")
ok(day_file("buildbox", now) is not None and day_file("laptop", now) is not None, "  …nor on its second write (round 2's item 1)")
fleet()
s = fleet(host="slowbox", at=now - 20 * DAY)
s.do([{"op": "put", "key": "repo--slow", "entry": syn("slow")}], "a put from a clock 20 days behind")
fleet()
slow = day_file("slowbox", now - 20 * DAY) or ""
ok("fleet:repo--slow" in slow and day_file("buildbox", now) is not None and day_file("laptop", now) is not None,
   "  a clock 20 days behind files under its own day and drops no other host's (the landing review)")
enqueue("after-slow", host="buildbox")
ok(day_file("slowbox", now - 20 * DAY) == slow, "  …and another host's next write keeps it: its owner's window holds it (round 2's item 2)")
s = fleet(host="fastbox", at=now + 20 * DAY)
s.do([{"op": "put", "key": "repo--fast", "entry": syn("fast")}], "a put from a clock 20 days ahead")
s = fleet(host="fastbox", at=now + 20 * DAY + 60)
s.do([{"op": "set", "key": "repo--fast", "fields": {"priority": "high"}, "cond": {"id": entry("fast")["id"]}}], "raise fast")
ok(day_file("buildbox", now) is not None and day_file("laptop", now) is not None,
   "  a clock 20 days ahead drops no other host's days, on its second write too (the landing review; the slow host's day, 40 "
   "days behind it, is past the quiet host's limit)")
fleet()
enqueue("after-fast")
ok(lines("laptop", now)[-1].get("key") == "fleet:repo--after-fast" and day_file("laptop", now + 7 * DAY) is None,
   "  …and the next sane write files under its own day, never the future one's floor")
ok(day_file("fastbox", now + 20 * DAY) is not None, "  the future day stays its owner's to age")
s = fleet(host="fastbox")
s.do([{"op": "put", "key": "repo--fast2", "entry": syn("fast2")}], "fastbox, its clock put right")
enqueue("after-fast2")
ok(day_file("fastbox", now) is not None and "fleet:repo--fast2" in day_file("fastbox", now),
   "  its clock put right, its today's lines stay through another host's write (the landing review, round 2)")
reset()
for i, at in enumerate((now - 2 * DAY, now)):
    s = fleet(host="skewbox", at=at)
    s.do([{"op": "put", "key": "repo--sk%d" % i, "entry": syn("sk%d" % i)}], "skewbox's real days")
s = fleet(host="skewbox", at=now + 15 * DAY)
s.do([{"op": "put", "key": "repo--sk2", "entry": syn("sk2")}], "one write 15 days ahead")
ok(day_file("skewbox", now - 2 * DAY) is not None and day_file("skewbox", now) is not None
   and (fleet(host="skewbox").log_dir() / (q.log_day(now) + ".jsonl")).exists(),
   "a host's one write 15 days ahead keeps its own real days, on the ref and in its copy (the landing review, round 2)")
reset()
enqueue("q-old", at=now - 20 * DAY)
enqueue("q-new")
older_writer()
enqueue("q-after")
ok(day_file("laptop", now - 20 * DAY) is not None and "fleet:repo--q-old" in day_file("laptop", now - 20 * DAY),
   "after an older writer, a quiet host's 20-day-old day comes back with its next write (the landing review, round 3)")
rc, out, err = cli("moves", "--audit", *CTX)
ok("missing from the ref" not in out, "  …and the audit finds nothing missing (%s)" % out.strip()[-200:])
enqueue("q-bb", host="buildbox", at=now - 25 * DAY)
s = fleet(at=now + 30 * DAY)
s.do([{"op": "put", "key": "repo--q-far", "entry": syn("q-far")}], "one write 30 days past every day on the ref")
ok(day_file("buildbox", now - 25 * DAY) is not None and day_file("laptop", now - 20 * DAY) is not None
   and (fleet().log_dir() / (q.log_day(now - 20 * DAY) + ".jsonl")).exists(),
   "  a write past every day on the ref drops nothing, on the ref or in its copy (round 3)")
fleet()
cli("cancel", "--repo", str(REPO), "--branch", branch("ahead"), *CTX)

print("  hosts gone quiet never pin the window: one host's moves alone keep 14 days (the build review's round 2)")
reset()
enqueue("quiet", host="buildbox", at=now - 40 * DAY)
for i in range(39, -1, -1):
    s = fleet(at=now - i * DAY)
    s.do([{"op": "put", "key": "repo--solo%d" % i, "entry": syn("solo%d" % i)}], "a put of the one mover")
fleet()
days = subprocess.run(QGIT + ["ls-tree", "--name-only", q.REF + ":log"], capture_output=True, text=True).stdout.split()
ok(day_file("buildbox", now - 40 * DAY) is None and len(days) <= q.LOG_DAYS + q.LOG_SKEW_DAYS and q.log_day(now) in days,
   "the quiet host's 40-day-old day is gone, and the log holds %d days, today's included" % len(days))

print("  the audit judges log_tree's window, and the lease copy ages as the ref does (round 1's items 14 and 6)")
reset()
edge = now - 13 * DAY
enqueue("edge", at=edge)
enqueue("edge2")
enqueue("edge3", host="buildbox", at=now + DAY)
rc, out, err = cli("moves", "--audit", *CTX, at=now + DAY)
ok(rc == 0 and "FINDING" not in out, "a day the ref dropped at the window's edge is no finding (%d %s)" % (rc, out.strip()[-200:]))
reset()
enqueue("aged", at=now)
s = fleet(at=now)
s.do([{"op": "claim", "key": "repo--aged", "host": "laptop", "at": now, "job": "ja", "cond": {"id": entry("aged")["id"]}}], "claim aged")
s = fleet(at=now)
s.do([{"op": "remove", "key": "repo--aged", "why": "gone"}], "remove aged")
later = now + 61 * DAY
enqueue("aged-b", at=later)
enqueue("aged-c", at=later)
ok("repo--aged" not in (leases() or {}) and "repo--aged" not in fleet().lease_copy(), "61 days after its last claim a gone key leaves the ref and this host's copy")
rc, out, err = cli("moves", "--audit", *CTX, at=later)
ok("lower lease number" not in out, "  …and the audit names no lower lease number (%s)" % out.strip()[-160:])
fleet()

print("  a folder under log/ that is no real day goes, and the log goes on (round 2's item 3)")
base = tip()
blob = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input="{}\n", capture_output=True, text=True).stdout.strip()
bad = subprocess.run(QGIT + ["mktree"], input="100644 blob %s\tx.jsonl\n" % blob, capture_output=True, text=True).stdout.strip()
log = subprocess.run(QGIT + ["ls-tree", base + ":log"], capture_output=True, text=True).stdout + "040000 tree %s\t2026-13-45\n" % bad
logt = subprocess.run(QGIT + ["mktree"], input=log, capture_output=True, text=True).stdout.strip()
top = "".join(x + "\n" for x in subprocess.run(QGIT + ["ls-tree", base], capture_output=True, text=True).stdout.splitlines()
              if not x.endswith("\tlog")) + "040000 tree %s\tlog\n" % logt
root = subprocess.run(QGIT + ["mktree"], input=top, capture_output=True, text=True).stdout.strip()
c = subprocess.run(QGIT + ["commit-tree", root, "-m", "a bad day"], capture_output=True, text=True).stdout.strip()
subprocess.run(QGIT + ["update-ref", q.REF, c, base], check=True)
before = day_file("laptop", now) or ""
enqueue("after-bad")
names = subprocess.run(QGIT + ["ls-tree", "--name-only", q.REF + ":log"], capture_output=True, text=True).stdout.split()
ok("2026-13-45" not in names and (day_file("laptop", now) or "").startswith(before) and lines("laptop", now)[-1]["key"] == "fleet:repo--after-bad",
   "the bad folder dropped, this write's line on the log (%s)" % names)
ok(q.day_ok("2026-11-22") and not q.day_ok("2026-13-45") and not q.day_ok("２026-11-22"), "  day_ok reads a real day, ASCII digits only")
ok(lines("laptop", now)[-1].get("uid") and len({x["uid"] for x in lines("laptop", now)}) == len(lines("laptop", now)),
   "every line carries its own uid (round 2's item 5)")

print("  a brief that will not decode never fails the put (round 2's item 8)")
brief("latin", "x")
g = ["git", "-C", str(REPO)]
subprocess.run(g + ["checkout", "-q", branch("latin")], check=True)
(REPO / "docs" / "handoff" / "2026-11-22-latin.md").write_bytes(b"caf\xe9\nSteps: S2 of docs/x-2026-11-01.md\n")
subprocess.run(g + ["commit", "-qam", "a latin-1 brief"], check=True)
subprocess.run(g + ["checkout", "-q", "main"], check=True)
rc, out, err = enqueue("latin")
ok(rc == 0 and entry("latin") and lines("laptop", now)[-1].get("steps") == ["docs/x-2026-11-01.md S2"],
   "queued, its steps read past the stray byte (%d %s)" % (rc, err.strip()[-160:]))
ok(q.put_steps(None, None) == [] and q.put_steps(str(T / "no-such-repo"), branch("x")) == [], "  put_steps on what it cannot read: none")

print("  a scheduled cap refusal keeps the observation captured before its first fire")
brief("work-carry", "Task: scheduled fix\nEstimate: code=900 tests=110\n")
rw = q.common.load_source("moves_work", str(B / "runwhy.py"))
frozen = rw.work_record("Task: scheduled fix\nEstimate: code=50 tests=110\n", str(REPO), at=10)
os.environ["DISPATCH_WORK"] = json.dumps(frozen)
try:
    rc, out, err = enqueue("work-carry", at=now + 20)
finally:
    os.environ.pop("DISPATCH_WORK")
ok(rc == 0 and (entry("work-carry") or {}).get("work") == frozen,
   "enqueue transports the scheduled pair and first timestamp, before any run record (%d %s)" % (rc, err.strip()[-160:]))
wtp = "/a/b/" + ".".join(["", "claude/worktrees"]) + "/t/docs/d.md"   # a worktree's path, spelled at run time
ok(q.brief_step_names("Steps: S1 of %s\nSteps: S2 of /elsewhere/docs/d.md\n" % wtp +
                      "Steps: S3 of /tmp/x.md\nSteps: S4 of ~acct-a/d.md\nSteps: S5 of docs/d.md\n")
   == ["docs/d.md S1", "docs/d.md S2", "docs/d.md S5"],
   "  an absolute doc reads from its docs/ on, as keel reads it; any other absolute or home path none (the landing review)")
wt = T / "wt-prepared"
subprocess.run(["git", "-C", str(REPO), "worktree", "add", "-q", "-b", branch("prepared"), str(wt), "main"], check=True)
gd = Path(subprocess.run(["git", "-C", str(wt), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
(gd / "claude").mkdir(exist_ok=True)
(gd / "claude" / "landing-brief.md").write_text("Task: x\nSteps: S4 of docs/x-2026-11-01.md\n")
ok(q.put_steps(str(REPO), branch("prepared")) == [] and q.put_steps(str(REPO), branch("prepared"), str(wt)) == ["docs/x-2026-11-01.md S4"]
   and q.put_steps(str(REPO), branch("other"), str(wt)) == [],
   "  a prepared build's tip holds no brief: its finish's put reads the brief its worktree saved, on that branch only")
ptip = subprocess.run(["git", "-C", str(wt), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
rc, out, err = cli("enqueue", "--kind", "finish", "--repo", str(REPO), "--branch", branch("prepared"), "--cwd", str(wt), "--tip", ptip,
                   "--finish", json.dumps({"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop"}), *CTX)
fin = [x for x in lines("laptop", now) if x.get("key") == "fleet:repo--prepared" and x.get("move") == "put"]
ok(fin and fin[-1].get("steps") == ["docs/x-2026-11-01.md S4"], "  …through enqueue --kind finish (%d %s)" % (rc, (err or out).strip()[-200:]))
subprocess.run(["git", "-C", str(REPO), "worktree", "remove", "--force", str(own(wt))], check=True)

print("  a changed home starts with no copy of the old one's lines (round 1's item 2)")
reset()
enqueue("secret-topic")
other = own(T / "queue2.git")
subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True)
s = q.Fleet(str(other))
s.do([{"op": "put", "key": "repo--plain", "entry": {"id": "plainid", "branch": branch("plain"), "repo": str(REPO), "state": "queued", "queued_at": now}}], "a put to another home")
r = subprocess.run(["git", "--git-dir=%s" % other, "show", "%s:log/%s/laptop.jsonl" % (q.REF, q.log_day(now))], capture_output=True, text=True)
ok([json.loads(x)["key"] for x in r.stdout.splitlines()] == ["fleet:repo--plain"], "the new home's file holds its own line alone (%s)" % r.stdout.strip()[-200:])
shutil.rmtree(other)
reset()
enqueue("m2")
enqueue("m2", host="buildbox")

print("  the moves verb: every host's lines, oldest first")
rc, out, err = cli("moves", "--json", *CTX, host="nexthost")
rows = [json.loads(x) for x in out.splitlines() if x.strip()]
ok(rc == 0 and {r["host"] for r in rows} >= {"laptop", "buildbox"} and rows == sorted(rows, key=lambda r: (r["at"], r["host"], r["day"], r["index"])),
   "read on a third host: laptop's and buildbox's lines, in time order (%d %d)" % (rc, len(rows)))
rc, out, err = cli("moves", "--key", "repo--m2", *CTX)
ok(rc == 0 and "buildbox depart fleet:repo--m2 (replaced" in out and "laptop put fleet:repo--m2 (queued" in out,
   "  --key: the plain listing (%s)" % out.strip()[-300:])
rc, out, err = cli("list", "--moves", "--key", "repo--m2", *CTX)
ok(rc == 0 and "fleet:repo--m2" in out and "repo--m1" not in out, "  dispatch --queue --moves's road (list --moves)")
rc, out, err = cli("moves", "--writer", "buildbox", "--json", *CTX)
ok(rc == 0 and out.strip() and all(json.loads(x)["host"] == "buildbox" for x in out.splitlines()), "  --writer: one host's lines")

print("  the protocol switch S2 waits on")
rc, out, err = cli("features", *CTX)
ok(json.loads(out).get("protocol") == q.QUEUE_PROTOCOL, "features prints the queue protocol (%s)" % out.strip())
t = now
rows = {"a": {"at": t, "protocol": 1}, "b": {"at": t - 60, "protocol": 1}}
ok(q.protocol_ready(rows, {}, 1, t) == (True, []), "every live host on it: ready")
ok(q.protocol_ready(dict(rows, c={"at": t}), {}, 1, t) == (False, [("c", "protocol none")]), "  a live row with none holds it")
ok(q.protocol_ready(dict(rows, c={"at": t, "protocol": 1}), {}, 2, t)[0] is False, "  so does an older protocol than the one wanted")
ok(q.protocol_ready(dict(rows, c={"at": t - q.RETIRE_FLOOR - 1}), {}, 1, t) == (True, []), "  a host unseen past the retire floor counts as retired")
ret = {"c": {"retired": True, "at": t, "who": "o", "why": "gone", "from": "a"}}
ok(q.protocol_ready(dict(rows, c={"at": t}), ret, 1, t) == (True, []), "  a retired host is skipped")
ok(q.protocol_ready(dict(rows, c=None), {}, 1, t) == (False, [("c", "its row does not read")]), "  a torn row holds it")
ok(q.protocol_ready(dict(rows, c={"at": t - q.RETIRE_FLOOR - 1}), {}, 1, t, starts={"c": t - 3600})[0] is False,
   "  a stale row whose host started a run within the floor still counts (round 2's item 7)")
ok(q.protocol_ready({}, {}, 1, t) == (False, [("-", "no live host row reads")])
   and q.protocol_ready({"c": {"at": t - q.RETIRE_FLOOR - 1}}, {}, 1, t)[0] is False, "  no live row at all is no fleet on it (round 1)")
row = {"host": "laptop", "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "protocol": 1}
fleet()
ok(q.Hosts(URL).put("laptop", row, refresh=True)[0] == "pushed", "a row that says protocol 1 is put")
os.environ["DISPATCH_HOST"] = "oldbox"   # a host puts its own row only
q.Hosts(URL).put("oldbox", {k: v for k, v in dict(row, host="oldbox").items() if k != "protocol"}, refresh=True)   # an older sampler's row
fleet()
rc, out, err = cli("moves", "--audit", *CTX)
ok("protocol %d: not every host" % q.QUEUE_PROTOCOL in out and "oldbox: protocol none" in out and "laptop: protocol 1" in out,
   "  moves --audit names each host's protocol (a row older than this code's holds it), and one that speaks none (%s)"
   % out.strip()[-300:])
hb = subprocess.run(QGIT + ["rev-parse", q.HOSTS_REF], capture_output=True, text=True).stdout.strip()
ls_ = subprocess.run(QGIT + ["ls-tree", "-r", hb], capture_output=True, text=True).stdout.splitlines()
lap = [x for x in ls_ if x.endswith("/laptop.json") or x.endswith("\tlaptop.json")][0].split("\t")[1]
folder = lap.rsplit("/", 1)[0] if "/" in lap else ""
torn = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input="{torn", capture_output=True, text=True).stdout.strip()
sub = subprocess.run(QGIT + ["ls-tree", hb + (":" + folder if folder else "")], capture_output=True, text=True).stdout
sub_t = subprocess.run(QGIT + ["mktree"], input=sub + "100644 blob %s\ttornbox.json\n" % torn, capture_output=True, text=True).stdout.strip()
if folder:
    top_ = "".join(x + "\n" for x in subprocess.run(QGIT + ["ls-tree", hb], capture_output=True, text=True).stdout.splitlines()
                   if x.split("\t")[-1] != folder) + "040000 tree %s\t%s\n" % (sub_t, folder)
    sub_t = subprocess.run(QGIT + ["mktree"], input=top_, capture_output=True, text=True).stdout.strip()
c_ = subprocess.run(QGIT + ["commit-tree", sub_t, "-m", "a torn row"], capture_output=True, text=True).stdout.strip()
subprocess.run(QGIT + ["update-ref", q.HOSTS_REF, c_, hb], check=True)
fleet()
hs_ = q.Hosts(URL)
ok(("tornbox", "its row does not read") in q.protocol_ready(hs_.rows(hs_.fetch()), {}, 1)[1], "a torn row on the ref holds the switch")
try:
    got_ = q.retirement_sample(URL, "tornbox")
except q.Refused as x:
    got_ = str(x)
ok(got_ == 0, "  …and retire accepts its host, judged by its last start alone (the landing review: %s)" % got_)
real_gitb = q.Hosts.gitb
q.Hosts.gitb = lambda self, *a, **kw: subprocess.CompletedProcess(a, 124, b"", b"timed out") if a[:2] == ("cat-file", "blob") else real_gitb(self, *a, **kw)
try:
    q.retirement_sample(URL, "laptop")
    got_ = "retired"
except q.Refused as x:
    got_ = str(x)
finally:
    q.Hosts.gitb = real_gitb
ok("did not read" in got_, "  a row whose read fails is no torn row: refused, as before (the landing review, round 2: %s)" % got_)
calls = []
def once(self, *a, **kw):
    if a[:2] == ("cat-file", "blob") and not calls:
        calls.append(a)
        return subprocess.CompletedProcess(a, 124, b"", b"timed out")
    return real_gitb(self, *a, **kw)
q.Hosts.gitb = once
try:
    q.retirement_sample(URL, "laptop")
    got_ = "retired"
except q.Refused as x:
    got_ = str(x)
finally:
    q.Hosts.gitb = real_gitb
ok("less than" in got_, "  a row whose first read fails and whose second parses takes its own floor (round 3: %s)" % got_)

print("  the pure parts")
ok(q.log_merge("a\nb\n", "a\n") == "a\nb\n" and q.log_merge("", "a\nb\n") == "a\nb\n" and q.log_merge("a\n", "a\nb\n") == "a\nb\n"
   and q.log_merge("x\n", "a\n") == "x\na\n" and q.log_merge("a\nb\n", "a\nc\n") == "a\nb\nc\n",
   "log_merge: the longer of two prefixes; else the ref's lines where they are, then the copy's others (none moves)")
ok(q.log_merge('{"a": 1}', "") == '{"a": 1}\n' and q.log_merge("x\n", "a") == "x\na\n",
   "log_merge: a last line left open is ended, so no line is glued onto it (the landing review, round 2)")
d0 = q.log_day(now)
ok(q.log_kept([q.day_shift(d0, -i) for i in range(20)], d0) == {q.day_shift(d0, -i) for i in range(q.LOG_DAYS)}
   and q.day_shift(d0, 30) in q.log_kept([d0, q.day_shift(d0, 30)], d0) and q.log_kept([q.day_shift(d0, -40)], d0) == set(),
   "log_kept: a host's newest 14 days, a later one kept, one past the backstop gone")
ok(q.lease_rows(b'{"k": {"n": 2, "at": 1}, "bad": {"n": "x", "at": 1}, "neg": {"n": -1, "at": 1}}') == {"k": {"n": 2, "at": 1}}
   and q.lease_rows(b"{torn") == {}, "lease_rows: a row that does not read is skipped, a torn file reads empty")
ok(q.lease_merge({"k": {"n": 2, "at": 5}}, {"k": {"n": 3, "at": 1}, "j": {"n": 1, "at": 1}}) == {"k": {"n": 3, "at": 1}, "j": {"n": 1, "at": 1}},
   "lease_merge: each key's highest number")
lines_, ls = q.move_lines([{"move": "claim", "key": "x"}], "w", "fleet", {"x": {"n": 4, "at": 1}, "gone": {"n": 1, "at": 1}}, {}, {"x": {}})
ok(lines_[0]["n"] == 5 and ls["x"]["n"] == 5 and "gone" not in ls, "move_lines: a claim is the next number; a key gone LEASE_KEEP since its claim is dropped")
ok(not q.op_moves({"op": "set", "key": "x"}, {"state": "queued", "seen_at": 1}, {"state": "queued", "seen_at": 2, "inelig_h": 3}, None),
   "op_moves: a heartbeat alone is no move")
dep = q.op_moves({"op": "end", "key": "x", "why": "its PR merged into main"}, {"id": "e1", "state": "running", "kind": "finish"},
                 {"id": "e1", "state": "ended", "outcome": "launched"}, "tombstoned")
ok(len(dep) == 1 and dep[0].get("outcome") == "launched" and dep[0].get("why") == "its PR merged into main",
   "op_moves: a tombstone's departure carries the outcome its fields keep, beside a free-text why (%s)" % dep)
rep = q.op_moves({"op": "put", "key": "x"}, {"id": "e1", "state": "ended", "outcome": "failed"}, {"id": "e2", "state": "queued", "outcome": "x"}, "replaced")
ok("outcome" not in rep[0], "  …and a replacement's departure never takes the new entry's fields (%s)" % rep[0])
live = {"id": "e1", "key": "x", "state": "running", "kind": "build"}
gone = q.op_moves(q.end_op("x", live, {}, outcome="launched", why="its PR merged into main"), live, None, "removed")
ok(gone[0].get("outcome") == "launched", "  …a removal's carries its op's (%s)" % gone[0])
ok("outcome" not in q.op_moves(q.end_op("x", live, {}), live, None, "removed")[0], "  …and none where the end said none")
old = {"id": "e1", "key": "x", "state": "queued", "kind": "build"}   # no job_id: spent_op removes it
said = [q.op_moves(q.spent_op("x", old, "already landed", 1, "queued", road=r), old, None, "removed")[0].get("outcome") for r in ("landed", "superseded")]
ok(said == ["landed", None], "  …a job-less build dropped at its claim says landed where its work did, and nothing where it did not (%s)" % said)
tip_ = "a" * 40
held_ = {"id": "e1", "job_id": "j1", "state": "parked", "tip": tip_, "park": {"code": "review-held", "tip": tip_, "reason": "its review loop ended held: main moved twice"}}
road = {"id": "f1", "kind": "finish", "state": "queued", "tip": tip_, "finish": {"by": "lander", "road": "done"}}
took = [q.op_moves({"op": "put", "key": "x"}, held_, n, "replaced")[0].get("built") for n in (road, dict(road, finish={"by": "typed"}))]
ok(took == [True, None], "op_moves: a held park the lander's done road takes departs as built work, one a person takes does not (%s)" % took)
put_roads = [q.op_moves({"op": "put", "key": "x"}, held_, n, "replaced")[1].get("road") for n in (road, dict(road, finish={"by": "typed"}))]
ok(put_roads == ["done", None], "op_moves: a lander finish put carries its finish.road, a non-lander put carries none (%s)" % put_roads)
held_road = q.op_moves({"op": "put", "key": "x", "entry": road}, {"id": "e1", "job_id": "j1", "state": "running"},
                       {"id": "e1", "job_id": "j1", "state": "running", "replace": road}, None)
ok(held_road and held_road[0].get("move") == "held" and held_road[0].get("road") == "done",
   "op_moves: a held lander finish put carries its finish.road (%s)" % held_road)
parked = q.op_moves({"op": "settle", "key": "x", "outcome": "ended"}, {"id": "e1", "state": "running"},
                    {"id": "e1", "state": "parked", "park": {"reason": "its run ended; its landing's put", "code": "land"}}, None)
ok(parked and parked[-1].get("park_code") == "land" and "built" not in parked[-1],
   "op_moves: a settle that parks carries the park's code beside its reason, and an end that proved nothing is not built (%s)" % parked)
built = q.op_moves({"op": "settle", "key": "x", "outcome": "built"}, {"id": "e1", "state": "running"},
                   {"id": "e1", "state": "parked", "park": {"reason": "built", "code": "land"}, "history": [{"n": 1, "outcome": "built"}]}, None)
ok(built[-1].get("built") is True, "  …a built park says so, by shown_built (%s)" % built)
swept = q.op_moves({"op": "set", "key": "x", "why": "its finish outcome has not arrived"}, {"id": "e1", "state": "ended"},
                   {"id": "e1", "state": "parked", "park": {"reason": "late", "code": "no-outcome"}}, None)
ok(swept[0].get("move") == "word" and swept[0].get("park_code") == "no-outcome",
   "  …and so does a sweep's set that parks an ended entry (%s)" % swept)
declined = q.op_moves({"op": "set", "key": "x", "why": "the judge declined"},
                      {"id": "e1", "state": "parked", "park": {"reason": "built", "code": "land"}},
                      {"id": "e1", "state": "parked", "park": {"reason": "declined", "code": "launch-declined"}}, None)
ok(len(declined) == 1 and declined[0].get("move") == "set" and declined[0].get("park_code") == "launch-declined",
   "op_moves: a park reclassed in place carries its new code (%s)" % declined)
gate = q.op_moves({"op": "set", "key": "x", "why": "findings open"},
                  {"id": "e1", "state": "parked", "park": {"reason": "built", "code": "land"}},
                  {"id": "e1", "state": "parked", "park": {"reason": "declined", "code": "launch-declined", "fixable": True}}, None)
ok(gate[0].get("fixable") is True and "built" not in gate[0] and "fixable" not in declined[0],
   "  …and says so where its own review gate declined it, never otherwise (%s)" % gate)
other = q.op_moves({"op": "set", "key": "x"}, {"id": "e1", "state": "parked", "park": {"code": "land"}},
                   {"id": "e1", "state": "parked", "park": {"code": "land"}, "priority": "high"}, None)
ok("park_code" not in other[0], "  …and a set that leaves the park alone names none (%s)" % other)
late = q.op_moves({"op": "set", "key": "x", "why": "outbox of mac-b"}, {"id": "e1", "state": "ended"},
                  {"id": "e1", "state": "ended", "outcome": "failed"}, None)
ok(len(late) == 1 and late[0].get("move") == "set" and late[0].get("outcome") == "failed",
   "op_moves: a late set of an ended entry's outcome carries its value (%s)" % late)
proved = q.op_moves({"op": "prove", "key": "x", "road": "superseded", "why": "its PR #4 closed unmerged at abc"},
                    {"id": "e1", "state": "parked"}, {"id": "e1", "state": "done", "proof": {"road": "superseded"}}, None)
ok(proved[0].get("road") == "superseded", "op_moves: a word into done says its proof's road (%s)" % proved)
legacy = {"id": "e1", "job_id": "j1", "state": "ended", "kind": "finish", "outcome": "cancelled", "lease_n": 1}
lop = q.legacy_finish_op("x", legacy, 5, "mac-b")
swept = q.op_moves(lop, legacy, dict(legacy, **lop["fields"]), None)
ok(swept[0].get("state") == "done" and swept[0].get("road") == "cancelled",
   "  …and so does the sweep's set of a cancelled tombstone (%s)" % swept)

ok(q.moves_rows(b'{"move": "put", "at": 5, "steps": [1, 2]}\n{"move": "put", "at": 99999999999999999}\n{"move": "put", "at": true}\n')
   == [{"move": "put", "at": 5, "actor": "unknown"}], "moves_rows: a line whose steps are no strings keeps no steps; an `at` no time prints is skipped")

base = tip()
blob = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input='{"move": "put", "at": 1}\n', capture_output=True, text=True).stdout.strip()
ls = subprocess.run(QGIT + ["ls-tree", "-z", "%s:log/%s" % (base, q.log_day(now))], capture_output=True, text=True).stdout
dayt = subprocess.run(QGIT + ["mktree", "-z"], input=ls + "100644 blob %s\tx\ny.jsonl\0" % blob, capture_output=True, text=True).stdout.strip()
logl = "".join(x + "\n" for x in subprocess.run(QGIT + ["ls-tree", base + ":log"], capture_output=True, text=True).stdout.splitlines()
               if x.split("\t")[-1] != q.log_day(now)) + "040000 tree %s\t%s\n" % (dayt, q.log_day(now))
logt = subprocess.run(QGIT + ["mktree"], input=logl, capture_output=True, text=True).stdout.strip()
top = "".join(x + "\n" for x in subprocess.run(QGIT + ["ls-tree", base], capture_output=True, text=True).stdout.splitlines()
              if not x.endswith("\tlog")) + "040000 tree %s\tlog\n" % logt
c_ = subprocess.run(QGIT + ["commit-tree", subprocess.run(QGIT + ["mktree"], input=top, capture_output=True, text=True).stdout.strip(),
                            "-m", "a foreign name"], capture_output=True, text=True).stdout.strip()
subprocess.run(QGIT + ["update-ref", q.REF, c_, base], check=True)
rc, out, err = cli("moves", "--json", *CTX)
ok(rc == 0 and out.strip(), "a foreign day file named with a newline never stops `moves` (the landing review, round 3: %d %s)" % (rc, err.strip()[-160:]))
enqueue("after-foreign")
names = subprocess.run(QGIT + ["ls-tree", "-z", "--name-only", "%s:log/%s" % (q.REF, q.log_day(now))], capture_output=True, text=True).stdout.split("\0")
ok("x\ny.jsonl" not in names and lines("laptop", now)[-1]["key"] == "fleet:repo--after-foreign", "  …and the next write drops it and logs")

print("  an unwritable log never holds the write")
s = fleet()
real_gitb = s.gitb   # log_tree lists the log in bytes (round 3)
s.gitb = lambda *a, **kw: subprocess.CompletedProcess(a, 1, b"", b"no") if a[:2] == ("ls-tree", "-r") and "-t" in a else real_gitb(*a, **kw)
before = day_file("laptop", now)
r = s.do([{"op": "put", "key": "repo--nolog", "entry": syn("nolog")}], "enqueue nolog")
ok(r == ["queued"] and entry("nolog") and day_file("laptop", now) == before, "a log that does not list: the put lands, the log as it was (%s)" % r)
ok(any(json.loads(x).get("event") == "log-unwritten" for x in open(QL)), "  …said in queue.jsonl")
enqueue("nolog3")
got = lines("laptop", now)
ok((day_file("laptop", now) or "").startswith(before) and got[-1]["key"] == "fleet:repo--nolog3", "  and the next write logs again")
ok([x["key"] for x in got[-2:]] == ["fleet:repo--nolog", "fleet:repo--nolog3"],
   "  …its copy restoring the line the failed round's log did not take (the landing review)")

print("  the build review's fixes")
s = fleet()
day = q.log_day(now)
cp = s.log_dir() / (day + ".jsonl")
cp.parent.mkdir(parents=True, exist_ok=True)
a_, b_, c_ = ('{"move": "put", "uid": "%s"}\n' % x for x in ("a", "b", "c"))
cp.write_text(a_ + b_)   # a sibling saved a,b: a line the ref lost to an older writer's commit
s.log_written = {day: (a_ + c_, q.blob_id(a_ + c_))}
s.log_save()
ok(cp.read_text() == a_ + c_ + b_, "log_save: a copy the committed text does not extend keeps its own lines after it (item 1)")
t0 = now
os.environ["DISPATCH_QUEUE_NOW"] = str(t0 + 61 * DAY)
_, ls = q.move_lines([{"move": "depart", "key": "k", "action": "removed"}], "w", "fleet", {"k": {"n": 4, "at": t0}}, {}, {})
ok(ls.get("k", {}).get("n") == 4 and ls["k"].get("gone") == t0 + 61 * DAY,
   "a key that leaves 61 days after its last claim keeps its number from its departure (item 6: %s)" % ls)
os.environ["DISPATCH_QUEUE_NOW"] = str(t0 + 100 * DAY)
lines_, ls2 = q.move_lines([{"move": "claim", "key": "k"}], "w", "fleet", q.lease_rows(json.dumps(ls)), {}, {"k": {}})
ok(lines_[0]["n"] == 5 and "gone" not in ls2["k"], "  a re-put's claim 39 days later is lease 5, and the row is live again")
os.environ["DISPATCH_QUEUE_NOW"] = str(t0 + 122 * DAY)
_, ls3 = q.move_lines([], "w", "fleet", q.lease_rows(json.dumps(ls)), {}, {})
ok("k" not in ls3, "  LEASE_KEEP past its departure it goes")
ok(q.lease_merge({"k": {"n": 4, "at": 1}}, {"k": {"n": 4, "at": 1, "gone": 9}}) == {"k": {"n": 4, "at": 1, "gone": 9}},
   "  lease_merge keeps a departure one map alone saw")
s = fleet()
real_git, real_gitb = s.git, s.gitb
def no_log_object(*a, **kw):
    if a[:1] == ("rev-parse",) and str(a[-1]).endswith(":log"):
        return subprocess.CompletedProcess(a, 0, "ab" * 20 + "\n", "")   # a tree this clone does not hold
    return real_git(*a, **kw)
s.git = no_log_object
s.gitb = lambda *a, **kw: subprocess.CompletedProcess(a, 1, b"", b"no") if a[:2] == ("ls-tree", "-r") and "-t" in a else real_gitb(*a, **kw)
r = s.do([{"op": "put", "key": "repo--noobj", "entry": syn("noobj")}], "enqueue noobj")
ok(r == ["queued"] and entry("noobj"), "a base log tree the clone lacks never fails the write (item 7: %s)" % r)
enqueue("noobj2")
ok(lines("laptop", now) and lines("laptop", now)[-1]["key"] == "fleet:repo--noobj2", "  the next write logs again, its own lines restored")
s = fleet()
s.read(tip())
s.leases = {}
own(s.log_dir() / q.LEASES_FILE).write_text(json.dumps({"repo--x": {"n": 3, "at": now}}) + "\n")
_, fs = q.moves_audit(s, tip(), leases_read=False)
_, fs2 = q.moves_audit(s, tip())
ok(not any("lower lease number" in x for x in fs) and any("lower lease number" in x for x in fs2),
   "moves --audit after a torn read judges no lease number (item 9)")
own(s.log_dir() / q.LEASES_FILE).write_text(json.dumps({"repo--x": {"n": 3, "at": now - 70 * DAY}}) + "\n")
_, fs3 = q.moves_audit(s, tip())
_, fs4 = q.moves_audit(s, tip(), entries={"repo--x": {}})
ok(not any("lower lease number" in x for x in fs3) and any("lower lease number" in x for x in fs4),
   "  a key past LEASE_KEEP is judged while its entry is still queued (the landing review, round 2)")
own(s.log_dir() / q.LEASES_FILE).unlink()
rc, out, err = cli("list", "--key", "repo--m2", *CTX)
rc2, out2, err2 = cli("list", "--since", "5", *CTX)
ok(rc == 2 and rc2 == 2 and "--moves" in err, "list --key or --since without --moves is refused, never the whole queue (item 10: %d %d)" % (rc, rc2))

print("  queue-root-cause S13: every line names who moved it (actor) and its operation (op_id)")
MARKS = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "SKIPPER_SCOPE", "WEEKLY_RUN", "REGATTA_DOOR",
         "DISPATCH_WIP_UNATTENDED", "DISPATCH_DEPTH", "DISPATCH_LABEL", "DISPATCH_SHIP", "DISPATCH_PLAN", "REGATTA_QUEUE_ACTOR",
         "CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "AGY_SESSION_ID", "AGY_CLI",
         "GEMINI_SESSION_ID", "GEMINI_CLI")
for name in MARKS:   # a session that runs this suite is no caller of its cases: each names its own
    os.environ.pop(name, None)
sys.stdin = open(os.devnull)
SEEN = {"CLAUDE_CODE_SESSION_ID": "sess-attended"}   # an agent's session with no unattended marker: attended
UNATT = dict(SEEN, CLAUDE_UNATTENDED="1")


def who(verb="enqueue", env=None, claiming=False, **flags):
    """queue_actor's answer for VERB with FLAGS under ENV, asked as main asks it."""
    q._COMMAND[0] = types.SimpleNamespace(verb=verb, **dict({"why": ""}, **flags)) if verb else None
    try:
        with mock.patch.dict(os.environ, env or {}):
            if claiming:
                with q.machine_pass():
                    return q.queue_actor()
            return q.queue_actor()
    finally:
        q._COMMAND[0] = None


def asked(env, *args, **kw):
    """One CLI call under ENV alone."""
    with mock.patch.dict(os.environ, env):
        return cli(*args, **kw)


def put_as(topic, env, *more, **kw):
    """enqueue TOPIC under ENV with MORE flags: (exit, its newest line)."""
    rc, out, err = asked(env, "enqueue", "--repo", str(REPO), "--branch", branch(topic), *more, *CTX, **kw)
    got = [x for x in lines(kw.get("host", "laptop"), kw.get("at") or now) if x.get("key") == "fleet:repo--" + topic]
    return rc, (got[-1] if got else {})


for want, why, got in (
        ("person", "an attended session's put", who(env=SEEN)),
        ("person", "a put dispatch judged attended", who(attended=True)),
        ("session", "a put with nothing that shows a person", who()),
        ("session", "an unattended run's put", who(env=UNATT)),
        ("session", "  …dispatch's --attended beside the marker", who(env=UNATT, attended=True)),
        ("session", "  …a peer's job for one", who(env=dict(SEEN, AUTOFINISH_CALLER_UNATTENDED="1"))),
        ("session", "a scope's skipper", who(env=dict(SEEN, SKIPPER_SCOPE="acme"))),
        ("session", "--unattended", who(env=SEEN, unattended=True)),
        ("session", "--next-start", who(env=SEEN, next_start=True)),
        ("person", "  …beside --attended: a typed --next", who(env=SEEN, attended=True, next_start=True)),
        ("person", "  …which asks for person", who(env=SEEN, attended=True, next_start=True, actor="person")),
        ("session", "  …under an unattended marker", who(env=UNATT, attended=True, next_start=True)),
        ("session", "--refused", who(env=SEEN, refused="no room")),
        ("session", "a peer leg's cancel for a session", who("cancel", env=SEEN, for_session="s1")),
        ("session", "  …which names no one", who("cancel", env=SEEN, for_session="")),
        ("session", "a run's own end", who("ended", env=SEEN)),
        ("sweep", "the sweep", who("sweep", env=SEEN)),
        ("sweep", "a lid's requeue", who("requeue", env=SEEN, why="lid")),
        ("person", "a requeue by hand", who("requeue", env=SEEN, why="going out")),
        ("tick", "--actor over the environment's word", who(actor="tick", env=dict(UNATT, REGATTA_QUEUE_ACTOR="sweep"))),
        ("sweep", "the environment's word over the command", who(env=dict(SEEN, REGATTA_QUEUE_ACTOR="sweep"))),
        ("person", "--actor person from a caller nothing marks", who("cancel", actor="person")),
        ("session", "--actor person from an unattended one", who(actor="person", env=UNATT)),
        ("session", "  …the environment's person too", who(env=dict(UNATT, REGATTA_QUEUE_ACTOR="person"))),
        ("person", "a word off the list is passed over", who(env=dict(SEEN, REGATTA_QUEUE_ACTOR="owner"))),
        ("session", "--actor person from a weekly job", who(actor="person", env=dict(SEEN, WEEKLY_RUN="sextant"))),
        ("session", "  …from a run's own dispatch", who(actor="person", env=dict(SEEN, DISPATCH_WIP_UNATTENDED="1"))),
        ("session", "  …from a chain's depth", who(actor="person", env=dict(SEEN, DISPATCH_DEPTH="1"))),
        ("person", "  …which dispatch judged attended", who(actor="person", attended=True, env=dict(SEEN, DISPATCH_DEPTH="1"))),
        ("sweep", "a claim pass in a person's put", who(env=SEEN, claiming=True)),
        ("sweep", "  …asked for as person", who(env=SEEN, claiming=True, actor="person")),
        ("tick", "  …a tick's claim is the tick's", who(env={"REGATTA_QUEUE_ACTOR": "tick"}, claiming=True)),
        ("session", "a write no command makes", who(None))):
    ok(got == want, "%s: %s (%s)" % (why, want, got))
ok(hasattr(q._claim, "__wrapped__") and hasattr(q.migrate_local, "__wrapped__"), "  every claim and migration is a machine pass")

reset()
rc, x = put_as("who1", SEEN)
ok(rc == 0 and x.get("actor") == "person" and x.get("op_id") and x["op_id"] != x["uid"], "an attended put's line: person, its op_id no uid (%s)" % x)
rc, x = put_as("who1", UNATT, "--actor", "person")
two = lines("laptop", now)[-2:]
ok([y["move"] for y in two] == ["depart", "put"] and {y["actor"] for y in two} == {"session"} and len({y["op_id"] for y in two}) == 1
   and len({y["uid"] for y in two}) == 2, "an unattended replacement: its departure and put, one operation, a session's (%s)" % two)
rc, out, err = asked(SEEN, "cancel", "--actor", "tick", "--repo", str(REPO), "--branch", branch("who1"), *CTX)
x = lines("laptop", now)[-1]
ok(rc == 0 and x["move"] == "depart" and x["actor"] == "tick", "a cancel --actor tick is the tick's (%d %s %s)" % (rc, err.strip()[-120:], x))
put_as("who3", SEEN)
r = subprocess.run(["sh", "-c", 'exec "$@" <&-', "sh", sys.executable, QB, "cancel", "--repo", str(REPO), "--branch", branch("who3"), *CTX],
                   capture_output=True, text=True, env=dict(os.environ, DISPATCH_QUEUE_PUT_PAUSE="0"))
x = lines("laptop", now)[-1]
ok(r.returncode == 0 and entry("who3") is None and x["actor"] == "session", "a cancel with its stdin closed still cancels (%d %s)" % (r.returncode, x))
n = len(lines("laptop", now))
rc, x = put_as("who2", SEEN, "--actor", "owner")
ok(rc == 2 and len(lines("laptop", now)) == n, "--actor off the list is refused, nothing put (%d)" % rc)
rc, out, err = cli("moves", *CTX)
ok("by person: " in out and "by session: " in out, "  moves prints the actor (%s)" % out.strip()[-160:])

reset()
s = fleet()
k = "repo--own"
s.do([{"op": "put", "key": k, "entry": syn("own")}], "put own")
with q.machine_pass():
    s.do([{"op": "claim", "key": k, "host": "laptop", "at": now, "job": "j", "cond": {"id": "ownid"}}], "claim own")
s.do([{"op": "set", "key": k, "fields": {"seen_at": now + 1}}], "seen")
s.do([{"op": "set", "key": k, "fields": {"priority": "high"}, "actor": "tick"}], "raise own")
s.do([{"op": "remove", "key": k}], "remove own")
got = lines("laptop", now)
ok([(x["move"], x["actor"]) for x in got] == [("put", "session"), ("claim", "sweep"), ("set", "tick"), ("depart", "session")]
   and len({x["op_id"] for x in got}) == 4, "each move its own mover, never the putter's; a heartbeat still no line (%s)" % got)
live = dict(syn("live"), state="running", session="s1", running_on="laptop", job_id="J1", lease_n=1, step=1, history=[])
moves = []
hold = q.mark_ops([{"op": "put", "key": "repo--live", "entry": dict(syn("live"), id="nextid", by="s1", **{"from": "laptop"})}], "session")
q.apply_changes({"repo--live": live}, hold, moves)
ok([(x["move"], x.get("held"), x["actor"], x["op_id"]) for x in moves] == [("held", "next", "session", hold[0]["op_id"])],
   "a held put's line carries both (%s)" % moves)
old = dict(syn("gone"), state="claimed", claimed_by="oldbox", running_on="oldbox", claimed_at=now - 9 * DAY, seen_at=now - 9 * DAY)
moves, ops = [], q.mark_ops([{"op": "retire", "host": "oldbox", "record": {"who": "x", "why": "sold", "from": "laptop", "at": now}}], "person")
three = {"repo--g%d" % i: dict(old, id="g%d" % i) for i in range(3)}   # read before the retirement below changes OLD
q.fleet_changes({"repo--gone": old}, ops, {}, moves=moves)
ok([x.get("actor") for x in moves if x.get("key")] == ["person"] and moves[-1]["op_id"] == ops[0]["op_id"],
   "a retirement's moves are its own operation's (%s)" % moves)
ok(moves[0]["move"] == "retire" and {(x.get("actor"), x.get("op_id")) for x in moves} == {("person", ops[0]["op_id"])},
   "  its own line too (S31: %s)" % moves[0])
held = {"queued": dict(syn("h1"), state="queued", running_on="oldbox", actor="session"),
        "done": dict(syn("h2"), state=q.DONE, running_on="oldbox", job_id="J2", lease_n=1, step=1, history=[], actor="session"),
        "park": dict(syn("h3"), state=q.PARKED, job_id="J3", lease_n=1, step=1, history=[], actor="session",
                     park={"cls": q.HANDBACK_CLS, "live_on": "oldbox"})}
moves = []
q.fleet_changes(held, ops, {}, moves=moves)
ok({k: e.get("actor") for k, e in held.items()} == dict.fromkeys(held, "person")
   and [x.get("actor") for x in moves if x.get("key")] == ["person"] * 3,
   "  a step it only held, a done job's hold and a hand-back park's: the entry says it too (S14: %s)" % held)
back, reg = [], {"oldbox": dict(ops[0]["record"], retired=True)}
ops2 = q.mark_ops([{"op": "unretire", "host": "oldbox", "record": {"who": "x", "why": "bought back", "from": "laptop", "at": now}}], "session")
q.fleet_changes({}, ops2, reg, moves=back)
ok([(x["move"], x.get("actor"), x.get("op_id")) for x in back] == [("unretire", "session", ops2[0]["op_id"])], "  and an unretire's (S31: %s)" % back)
sent = []
scoped = types.SimpleNamespace(name="acme", entries=lambda: {}, do=lambda ops, why, defer: sent.extend(ops) or ["lost"] * len(ops))
q.reconcile_scope_retirements(scoped, {"oldbox": ops[0]["record"]}, three)
ok(len(sent) == 3 and len({o.get("op_id") for o in sent}) == 1 and sent[0]["op_id"] and {o["actor"] for o in sent} == {"session"},
   "  a scope's store too: one host's recovery there is one operation (%s)" % [(o.get("op_id"), o.get("actor")) for o in sent])
q._COMMAND[0] = outer = types.SimpleNamespace(verb="enqueue", why="", actor="tick")
with contextlib.redirect_stdout(io.StringIO()):
    q.main(["moves", *CTX])
ok(q._COMMAND[0] is outer, "  a verb run inside another's process gives the outer one back")
q._COMMAND[0] = None

print("  an operation keeps its actor and id through a lost lease, the outbox and its replay across UTC midnight")
s = fleet()
real, calls = s.push, []
s.push = lose_once
op = {"op": "put", "key": "repo--raced", "entry": syn("raced")}
s.do([op], "enqueue raced")
got = [x for x in lines("laptop", now) if x.get("key") == "fleet:repo--raced"]
ok(len(calls) == 2 and [x["op_id"] for x in got] == [op["op_id"]], "a lost round and its retry: one line, one id (%s)" % got)
reset()
enqueue("seed")
late = (now // DAY) * DAY + DAY - 1   # 23:59:59 UTC, then the next second's day
off = own(T / "queue.git").rename(T / "queue.off")
rc, x = put_as("night", SEEN, at=late)
off.rename(T / "queue.git")
files = q.outbox_files()
held = json.loads(files[0].read_text()) if files else {}
ok(len(files) == 1 and held.get("actor") == "person" and held.get("op_id"), "an attended put the home did not take waits as a person's (%d %s)" % (rc, held.get("actor")))
rc, out, err = asked(dict(UNATT, REGATTA_QUEUE_ACTOR="tick"), "enqueue", "--repo", str(REPO), "--branch", branch("other"), *CTX, at=late + 1)
got = {x["key"]: x for x in lines("laptop", late + 1)}
n1, n2 = got.get("fleet:repo--night", {}), got.get("fleet:repo--other", {})
ok(n1.get("actor") == "person" and n1.get("op_id") == held.get("op_id") and n1.get("deferred_at") == late and n1.get("at") == late + 1,
   "a tick's flush the next day lands it still a person's, on the replay's day (%s)" % n1)
ok(n2.get("actor") == "tick" and n2.get("op_id") != n1.get("op_id"), "  the tick's own put is the tick's (%s)" % n2)
s = fleet()
p = q.outbox_add({"op": "put", "key": "repo--older", "entry": syn("older"), "person": True})
older = json.loads(p.read_text())
p.write_text(json.dumps({f: v for f, v in older.items() if f not in ("actor", "op_id")}))   # as a file from before S13
with mock.patch.dict(os.environ, SEEN):
    q._COMMAND[0] = types.SimpleNamespace(verb="enqueue", why="")
    q.flush(s)
    q._COMMAND[0] = None
x = lines("laptop", now)[-1]
ok(x.get("key") == "fleet:repo--older" and x.get("actor") == "session" and x.get("op_id"),
   "an older outbox's op reads session under a person's flush, whatever it claims (%s)" % x)
ok({q.legacy_actor({"op": o}) for o in ("claim", "expire", "prove", "unland", "branch-gone")} == {"sweep"}, "  a landing sweep's op too")
ok([q.legacy_actor(o) for o in ({"op": "expire-reservation"}, {"op": "unpark", "wake": "ci"}, {"op": "unpark", "person": True}, {"op": "settle"},
                                    {"op": "requeue", "force": True}, {"op": "requeue", "skip": True})]
   == ["sweep", "sweep", "session", "session", "sweep", "session"], "  an op only a sweep makes reads sweep")
rows = q.moves_rows(b'{"move": "put", "at": 5}\n{"move": "put", "at": 5, "actor": "owner"}\n{"move": "put", "at": 5, "actor": "tick"}\n')
ok([x["actor"] for x in rows] == ["unknown", "unknown", "tick"], "a line with no actor reads unknown, never a guess")

print("  queue-root-cause S14: the entry holds its mover, and queue.jsonl's events say it")


def led(topic, **kw):
    """A ledger entry of TOPIC, a person's put."""
    return dict({"id": topic + "id", "key": "repo--" + topic, "repo": str(REPO), "branch": branch(topic), "topic": topic,
                 "state": "queued", "priority": "normal", "queued_at": 100, "put_at": 100, "by": "sess-put", "from": "laptop",
                 "attempts": 0, "session": "", "args": [], "env": {}, "needs": ["keep"], "job_id": "job-" + topic, "step": 1,
                 "step_since": 0, "history": [], "lease_n": 0, "actor": "person"}, **kw)


def after(e, *ops, moves=None):
    """The entry E stands as after OPS, each `(actor, op)`."""
    E = {e["key"]: json.loads(json.dumps(e))}
    q.apply_changes(E, [dict(o, key=e["key"], actor=a, op_id="x") for a, o in ops], moves if moves is not None else [])
    return E.get(e["key"]) or {}


LIVE_E = led("held", state="running", session="s1", claimed_by="laptop", running_on="laptop", lease_n=1)
claim = {"op": "claim", "host": "laptop", "at": 200, "job": "j", "hw": 0}
run = {"op": "set", "fields": {"state": "running", "session": "s1"}}
back = {"op": "requeue", "host": "laptop", "at": 300, "by": "laptop", "why": "lid", "force": True}
parked = led("p", state=q.PARKED, lease_n=2, park={"at": 800, "code": "job-fault", "cls": "job", "reason": "check failed"})
answer = {"job_id": "job-p", "person": True, "by": "laptop", "at": 900, "cond": {"id": "pid", "state": q.PARKED, "park": parked["park"], "lease_n": 2}}
moving = led("held", state=q.TRANSFERRING)
for want, why, got in (
        ("tick", "a put is its putter's", after(led("p"), ("tick", {"op": "put", "entry": led("p", id="p2", actor="sweep")}))),
        ("person", "a claim leaves the word that put it", after(led("p"), ("sweep", claim))),
        ("person", "  …and its run's start", after(led("p"), ("sweep", claim), ("session", run))),
        ("person", "a heartbeat is no move", after(LIVE_E, ("sweep", {"op": "set", "fields": {"seen_at": 5}}))),
        ("person", "  …nor a sweep's note", after(led("p"), ("sweep", {"op": "set", "fields": {"prefer_off": 5}}))),
        ("person", "  …nor one a tick's claim pass makes", after(led("p"), ("tick", {"op": "set", "fields": {"prefer_off": 5}}))),
        ("person", "  …nor its own run's", after(led("p"), ("sweep", claim), ("session", {"op": "set", "fields": {"needs": ["x"]}}), ("session", run))),
        ("tick", "a tick's raise is the tick's", after(led("p"), ("tick", {"op": "set", "mover": True, "fields": {"priority": "high"}}))),
        ("sweep", "a lid's requeue is the sweep's", after(led("p"), ("sweep", claim), ("session", run), ("sweep", back))),
        ("tick", "a claim a tick's pass hands back", after(led("p"), ("tick", claim), ("tick", {"op": "refuse", "host": "laptop", "at": 201, "why": "no start"}))),
        ("tick", "a tick's retry of a park", after(dict(parked, actor="sweep"), ("tick", dict(answer, op="unpark")))),
        ("person", "a person's retry of a sweep's park", after(dict(parked, actor="sweep"), ("person", dict(answer, op="unpark")))),
        ("session", "a park's cancel", after(parked, ("session", dict(answer, op="cancel")))),
        ("person", "a move between stores", after(moving, ("sweep", {"op": "set", "fields": {"state": "queued"}})))):
    ok(got.get("actor") == want, "%s: %s (%s %s)" % (why, want, got.get("actor"), got.get("state")))
back_park = dict(parked, park=dict(parked["park"], live_on="laptop", cls=q.HANDBACK_CLS), actor="person")
s = types.SimpleNamespace(name="fleet", do=lambda ops, why: seen.extend(ops) or ["set"])
seen = []
q.handback_live_word(s, "repo--p", back_park, "laptop", "ended", str(REPO))
got = after(back_park, ("session", seen[0])) if seen else {}
ok(got.get("actor") == "session" and not got.get("park", {}).get("live_on"), "a run's end that frees a hand-back park says so on the entry (%s)" % got.get("actor"))
got = after(LIVE_E, ("tick", {"op": "put", "entry": led("held", id="nextid", actor="session", by="s1")}))
ok(got.get("actor") == "person" and (got.get("next") or {}).get("actor") == "tick", "a held --next is its putter's, the live job still its own's (%s %s)"
   % (got.get("actor"), (got.get("next") or {}).get("actor")))
end = {"op": "settle", "host": "laptop", "n": 1, "job_id": "job-held", "at": 300, "outcome": "built",
       "proof": {"tip": "a" * 40, "tip_on_origin": True}}
got = after(got, ("session", end))
ok(got.get("id") == "nextid" and got.get("actor") == "tick", "  which it keeps when the run's end hands it the key (%s %s)" % (got.get("id"), got.get("actor")))
RIGHTS = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop"}
for want, by, unattended, why in (
        ("session", "handed", True, "a settle into a landing the build's run handed over"),
        ("sweep", "sweep", True, "  …one the sweep's word asks for"),
        ("tick", "chain", True, "  …a chain's"),
        ("person", "typed", False, "  …a person's own"),
        ("session", "typed", True, "  …which an unattended caller typed")):
    moves = []
    got = after(LIVE_E, ("sweep" if want != "sweep" else "session", dict(end, finish=dict(RIGHTS, by=by), finish_meta={"unattended": unattended})), moves=moves)
    ok((got.get("kind"), got.get("actor")) == (q.FINISH, want) and got["finish"] == dict(RIGHTS, by=by)
       and {x["actor"] for x in moves} == {"sweep" if want != "sweep" else "session"},
       "%s: the landing's initiator on the entry, never the build's putter nor the settle, whose line is its own (%s %s)" % (why, got.get("actor"), moves))
land = led("p", kind=q.FINISH, finish=dict(RIGHTS, by="typed"))
no_start = {"op": "refuse", "host": "laptop", "at": 201, "why": "no start"}
for want, why, ops in (
        ("person", "a landing its host refused", [("session", no_start)]),
        ("person", "  …one a run handed back", [("session", run), ("session", back)]),
        ("person", "  …one a sweep buried", [("session", run), ("sweep", back)]),
        ("person", "  …and claimed again on a peer", [("session", no_start), ("sweep", dict(claim, host="buildbox", at=5000))])):
    moves = []
    got = after(land, ("sweep", claim), *ops, moves=moves)
    ok(got.get("actor") == want and moves[1]["actor"] == ops[0][0] and got.get("state") == ("claimed" if len(ops) > 1 and ops[1][1].get("op") == "claim" else "queued"),
       "%s: its initiator stands, the move's line its mover's (%s %s %s)" % (why, got.get("actor"), got.get("state"), [x["actor"] for x in moves]))
got = after(LIVE_E, ("sweep", dict(end, finish=dict(RIGHTS, by="nobody"))))
ok((got.get("state"), got.get("actor")) == (q.PARKED, "sweep"), "  a refused landing parks the build: the settle's move (%s %s)" % (got.get("state"), got.get("actor")))
ok(set(q.FINISH_ACTOR) == set(q.FINISH_BY) and set(q.FINISH_ACTOR.values()) <= set(q.ACTORS), "every word of FINISH_BY has its actor")
moves = []
got = after(led("p"), ("tick", {"op": "set", "fields": {"priority": "high"}}), moves=moves)
ok([(x["actor"], x.get("fields")) for x in moves] == [("tick", ["priority"])], "a set's line names what moved, never the mover's own field (%s)" % moves)
E = {"repo--p": led("p", actor="person")}
q.apply_op(E, {"op": "set", "key": "repo--p", "fields": {"priority": "high"}})
ok(E["repo--p"]["actor"] == "person", "an op that names no actor stamps none")


def events(kind):
    return [x for x in (json.loads(y) for y in (QL.read_text().splitlines() if QL.exists() else [])) if x.get("event") == kind]


reset()
for i, (want, why, env, more) in enumerate((
        ("person", "an attended put", SEEN, ()),
        ("session", "--unattended with no marker in the environment", SEEN, ("--unattended",)),
        ("session", "--next-start with none", SEEN, ("--next-start",)),
        ("session", "--refused with none", SEEN, ("--refused", "no room")),
        ("tick", "a helm tick's", dict(UNATT, REGATTA_QUEUE_ACTOR="tick"), ("--unattended",)))):
    rc, x = put_as("ent%d" % i, env, *more)
    e, ev = entry("ent%d" % i) or {}, (events("enqueued") or [{}])[-1]
    ok((rc, x.get("actor"), e.get("actor"), ev.get("by")) == (0, want, want, want), "%s: %s on the entry, its line and its event (%d %s %s %s)"
       % (why, want, rc, x.get("actor"), e.get("actor"), ev.get("by")))
rc, x = put_as("ent0", UNATT)
ok(entry("ent0")["actor"] == "session", "a re-put is its own putter's (%d)" % rc)
rc, out, err = asked(SEEN, "raise", "--repo", str(REPO), "--branch", branch("ent1"), "--priority", "high", "--builds", *CTX)
ok(rc == 0 and entry("ent1")["actor"] == "person" and events("raised")[-1].get("by") == "person", "a build's raise by hand (%d %s)" % (rc, err.strip()[-160:]))
rc, x = put_as("fin", UNATT, "--kind", "finish", "--tip", "c" * 40, "--finish",
               json.dumps({"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True, "hold": False, "merge": False}))
rc, out, err = asked(dict(SEEN, REGATTA_QUEUE_ACTOR="tick"), "raise", "--repo", str(REPO), "--branch", branch("fin"), "--priority", "high", *CTX)
ok(rc == 0 and entry("fin")["actor"] == "tick" and (events("raised")[-1].get("entry_kind"), events("raised")[-1].get("by")) == ("finish", "tick"),
   "a finish's raise by a tick (%d %s)" % (rc, err.strip()[-160:]))
put_as("pin", UNATT, "--pin", "laptop", "--why", "a case")
rc, out, err = asked(SEEN, "repin", "fleet:repo--pin", "any", *CTX)
ok(rc == 0 and entry("pin")["actor"] == "person" and not entry("pin").get("host"), "a repin by hand (%d %s)" % (rc, err.strip()[-160:]))
fleet().do([{"op": "put", "key": "repo--p", "entry": dict(parked, lease_n=0), "actor": "sweep"}], "a parked job")
at = str(entry("p")["park"]["at"])
rc, out, err = asked(SEEN, "cancel", "fleet:repo--p", "--job", "job-p", "--park-at", at, "--lease-n", "0", *CTX)
x = lines("laptop", now)[-1]
ok(rc == 0 and x.get("actor") == "person" and (entry("p") or {}).get("state") == q.DONE and entry("p").get("actor") == "person",
   "the guarded cancel of a park is the person's (%d %s %s)" % (rc, err.strip()[-160:], x))
was = entry("ent2")
rc, out, err = asked(UNATT, "cancel", "fleet:repo--ent2", "--actor", "tick", *CTX)
ok(rc == 2 and entry("ent2") == was, "an unattended cancel --actor tick of another session's entry is still refused (%d)" % rc)
rc, out, err = asked(SEEN, "cancel", "fleet:repo--ent2", "--actor", "tick", *CTX)
x = lines("laptop", now)[-1]
ok(rc == 0 and entry("ent2") is None and (x["move"], x["actor"]) == ("depart", "tick"), "  by hand it goes, its line the tick's (%d %s)" % (rc, x))
s = fleet()
s.do([{"op": "put", "key": "repo--end", "entry": syn("end"), "actor": "person"}], "put end")
s.do([{"op": "claim", "key": "repo--end", "host": "laptop", "at": now, "job": "j", "cond": {"id": "endid"}, "actor": "sweep"}], "claim end")
s.do([{"op": "set", "key": "repo--end", "fields": {"state": "running", "session": "s-end"}, "actor": "session"}], "start end")
ok(entry("end")["actor"] == "person", "a running job is still its putter's")
rc, out, err = asked({}, "ended", "--repo", str(REPO), "--branch", branch("end"), "--session", "s-end", *CTX)
ok((events("ended") or [{}])[-1].get("by") == "session", "a run's own end is a session's on its event (%d %s %s)" % (rc, err.strip()[-160:], events("ended")[-1:]))
for topic, env, more, want in (("fin1", {}, (), "session"), ("fin2", SEEN, ("--actor", "sweep"), "sweep")):
    asked({}, "enqueue", "--kind", "finish", "--repo", str(REPO), "--branch", branch(topic), "--tip", "b" * 40, "--finish",
          json.dumps(dict(RIGHTS, by="ship", origin_has_tip=True)), "--actor", "tick", *CTX)
    s.do([{"op": "claim", "key": "repo--" + topic, "host": "laptop", "at": now, "job": "j", "cond": {"id": entry(topic)["id"]}, "actor": "sweep"}], "claim")
    s.do([{"op": "set", "key": "repo--" + topic, "fields": {"state": "running", "session": "s-" + topic}, "actor": "session"}], "start")
    ok(entry(topic)["actor"] == "tick", "a claimed landing keeps its initiator (%s)" % entry(topic)["actor"])
    rc, out, err = asked(env, "finished", "fleet:repo--" + topic, "--session", "s-" + topic, "--outcome", "stopped", "--gate", "G3", *more, *CTX)
    x, ev = [y for y in lines("laptop", now) if y.get("key") == "fleet:repo--" + topic][-1], (events("finished") or [{}])[-1]
    ok(rc == 0 and x["move"] != "claim" and (x["actor"], ev.get("by")) == (want, want),
       "  its end is a move of its own, the event's `by` the line's actor: %s (%d %s %s %s)" % (want, rc, x, ev, err.strip()[-160:]))
rc, x = put_as("free", SEEN)
s.do([{"op": "set", "key": "repo--free", "fields": {"running_on": "laptop"}, "actor": "session"}], "a run outside the queue")
ok(entry("free")["actor"] == "person", "a run on a queued step's branch is no word on the step")
rc, out, err = asked({}, "ended", "--repo", str(REPO), "--branch", branch("free"), "--session", "s-other", *CTX)
ok(entry("free")["actor"] == "session" and not entry("free").get("running_on"), "  its end's free is (%d %s)" % (rc, err.strip()[-160:]))
s.do([{"op": "set", "key": "repo--free", "fields": {"state": "running", "session": "s-ask", "running_on": "laptop", "claimed_by": "laptop"}, "actor": "sweep"}], "it runs")
rc, out, err = asked(dict(UNATT, REGATTA_QUEUE_ACTOR="tick"), "ended", "--repo", str(REPO), "--branch", branch("free"), "--session", "s-ask", "--closing", "relayed", *CTX)
e = entry("free") or {}
ok((e.get("state"), e.get("actor")) == (q.RELAYED, "tick") and events("ended")[-1].get("by") == "tick", "a relayed end's word (%d %s %s)" % (rc, err.strip()[-160:], e))
rc, x = put_as("pref", SEEN, "--prefer", "laptop")
rc, x = put_as("full", dict(UNATT, REGATTA_QUEUE_ACTOR="tick"), "--unattended", "--claim", "--cap", "0")
ok(entry("pref")["actor"] == "person", "a preference a tick's claim pass notes renames no other entry (%s)" % {f: entry("pref").get(f) for f in ("actor", "prefer_off")})
rc, x = put_as("dead", SEEN)
s.do([{"op": "set", "key": "repo--dead", "fields": {"running_on": "laptop"}, "actor": "session"}], "a run outside the queue")
rc, out, err = asked({}, "sweep", *CTX)
e, was = entry("dead") or {}, [x for x in lines("laptop", now) if x.get("key") == "fleet:repo--dead" and x.get("move") == "set"]
ok(e.get("actor") == "sweep" and e.get("freed_at") and was[-1].get("actor") == "sweep",
   "a run that died with no end word: the sweep's free is the sweep's, as its end's would be the run's (%d %s %s)" % (rc, err.strip()[-160:], e))
got = q.park_free_op("repo--h", led("h", state=q.PARKED, park={"cls": q.HANDBACK_CLS, "live_on": "laptop"}), str(REPO), "laptop", now, "fleet:repo--h")
ok(got.get("mover") is True, "  a hand-back park's free is a move on both roads too")
SAY = ("enqueued", "resumed", "raised", "owner-redraw", "ended")
said = [(n.args[0].value, any(k.arg == "by" for k in n.keywords)) for n in ast.walk(ast.parse(Path(QB).read_text(encoding="utf-8")))
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "event" and n.args and getattr(n.args[0], "value", None) in SAY]
ok({x for x, _ in said} == set(SAY) and all(by for _, by in said), "every such event names its mover (%s)" % [x for x, by in said if not by])
s = q.Local("s14")
with mock.patch.dict(os.environ, REGATTA_QUEUE_ACTOR="tick"):
    s.do([{"op": "put", "key": "repo--loc", "entry": syn("loc")}], "a local put")
ok(s.entries()["repo--loc"].get("actor") == "tick", "a host's own store keeps the mover too (%s)" % s.entries()["repo--loc"])
s.do([{"op": "remove", "key": "repo--loc"}], "and goes")

print("  queue-root-cause S31: the lines written outside op_moves, and one list of every producer")
reset()
q._COMMAND[0] = types.SimpleNamespace(verb="sweep", why="")
op = {"op": "canary", "breaker_host": "laptop", "breaker_kind": "build:claude", "ok": True, "at": now}
moves = []
q.fleet_changes({}, q.mark_ops([op]), {}, moves=moves)
q._COMMAND[0] = None
ok([(x["move"], x.get("actor"), x.get("op_id")) for x in moves] == [("canary", "sweep", op["op_id"])], "a canary's line is the sweep's (%s)" % moves)
put = {"op": "put", "key": "repo--moved", "migration": "movedid", "entry": syn("moved")}
with q.machine_pass():
    fleet().do([put], "migrate moved")
    fleet().do([dict(put, op_id=None)], "migrate moved again")
got = [x for x in lines("laptop", now) if x.get("key") == "fleet:repo--moved"]
ok([(x["move"], x.get("actor"), x.get("op_id")) for x in got] == [("put", "sweep", put["op_id"])],
   "a migration's put is the sweep's, and its retry writes no second line (%s)" % got)

# Each function of dispatch-queue that builds a line of the moves log, and where the line gets its actor and op_id: ""
# is in the line itself (`**op_mark(op)`), else the function that marks what this one returns or leaves. A new producer
# goes here with a case of its own; blame's (_record_blame_effects) are test_queue_blame.py's.
PRODUCERS = {"op_moves": "apply_changes", "_op_move_depart": "apply_changes", "_record_blame_effects": "apply_changes",
             "_apply_canary_op": "", "fleet_changes": "", "ship_rank": "", "link_line": "",
             "ship_drop": ""}   # the last two: test_ship_from.py's


def names_move(n):
    """True where the node N gives a dict its `move`: a literal's key, a pair, a keyword or an assignment."""
    def word(x):
        return isinstance(x, ast.Constant) and x.value == "move"
    if isinstance(n, ast.Dict):
        return any(word(x) for x in n.keys)
    if isinstance(n, ast.Tuple):
        return len(n.elts) == 2 and word(n.elts[0])
    if isinstance(n, ast.Call):
        return any(k.arg == "move" for k in n.keywords)
    targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, (ast.AnnAssign, ast.AugAssign)) else []
    return any(isinstance(x, ast.Subscript) and word(x.slice) for x in targets)


def calls(node, name):
    return any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == name for x in ast.walk(node))


def unattributed(src):
    """What of SRC writes the moves log and names no actor: [fault], empty when every producer is on PRODUCERS and
    marked as it says."""
    out, seen, tree = [], set(), ast.parse(src)
    owner = {}
    for f in ast.walk(tree):   # breadth first, so a nested function's nodes end up its own
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            owner.update((id(x), f) for x in ast.walk(f))
    named = {f.name: f for f in owner.values()}
    for n in ast.walk(tree):
        name = getattr(owner.get(id(n)), "name", "the module")
        if names_move(n):
            seen.add(name)
            if name not in PRODUCERS:
                out.append("%s builds a line and is not on the list" % name)
            elif not PRODUCERS[name] and not calls(n, "op_mark"):
                out.append("%s builds a line with no op_mark" % name)
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "move_lines" and name != "do":
            out.append("%s makes the log's lines itself" % name)
    out += ["%s is on the list and builds no line" % x for x in PRODUCERS if x not in seen]
    out += ["%s marks no line" % x for x in sorted(set(PRODUCERS.values()) - {""}) if x not in named or not calls(named[x], "op_mark")]
    return out


print("moves --cached-code tells a read of this host's last fetch")
def moves_exit(*flags):
    with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()):
        return q.main(["moves", *CTX, "--json", *flags]), o.getvalue()


def down(self, *a, **kw):
    raise q.Unreachable("down")


live = moves_exit("--cached-code")
with mock.patch.object(q.Fleet, "fetch", down):
    ok(live[0] == 0 and live[1] and moves_exit("--cached-code") == (q.MOVES_CACHED, live[1]) and moves_exit() == live,
       "exit %d over the same lines; without the flag exit 0 (queue-issues S9)" % q.MOVES_CACHED)
with mock.patch.object(q, "moves_audit", return_value=([], ["2026-12-25 h: 1 of this host's 2 line(s) are missing from the ref"])):
    ok(moves_exit("--audit", "--cached-code")[0] == 3, "  an audit's finding is exit 3")
    with mock.patch.object(q.Fleet, "fetch", down):
        ok((moves_exit("--audit", "--cached-code")[0], moves_exit("--audit")[0]) == (q.MOVES_CACHED, 3),
           "  of this host's last fetch it is exit %d too, and 3 where the caller did not ask" % q.MOVES_CACHED)
with mock.patch.object(q, "cmd_moves", side_effect=RuntimeError("a bug")):
    ok((moves_exit("--cached-code")[0], moves_exit()[0]) == (4, 5), "  a crash is no cached read: exit 4 with the flag, 5 without")

SRC = Path(QB).read_text(encoding="utf-8")
ok(unattributed(SRC) == [], "every producer of a moves line is listed and names its actor (%s)" % unattributed(SRC))
for why, was, new, want in (
        ("a new producer", "def fleet_changes(", "def sneaks(moves):\n    moves.append({'move': 'new'})\n\n\ndef fleet_changes(", "sneaks builds"),
        ("a producer that builds pairs", "def fleet_changes(", "def sneaks(moves):\n    moves.append(dict([('move', 'new')]))\n\n\ndef fleet_changes(", "sneaks builds"),
        ("a canary with no mark", '("passed" if ok else "failed")))[:300], **op_mark(op),', '("passed" if ok else "failed")))[:300],', "_apply_canary_op builds")):
    got = unattributed(SRC.replace(was, new, 1)) if was in SRC else ["the case's text is gone"]
    ok(len(got) == 1 and got[0].startswith(want), "  %s fails it (%s)" % (why, got))

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

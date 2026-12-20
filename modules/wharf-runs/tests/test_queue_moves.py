#!/usr/bin/env python3
"""S1 of docs/queue-no-eat-2026-11-16.md (built once with queue-issues S1): the moves log. Every queue write that moves
an entry appends one line per move to `log/<day>/<host>.jsonl` in the same commit; each write builds its host's day file
from the round's own read, a host's local copy restores what an older writer's commit dropped, 14 days are kept, each
key's high-water lease number outlives its entry, and every host's row says the protocol it speaks.

Run by test_queue.sh, inside its scratch HOME, config dir, queue home and stand-in launchctl:
    python3 test_queue_moves.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import importlib.machinery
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

ok(q.moves_rows(b'{"move": "put", "at": 5, "steps": [1, 2]}\n{"move": "put", "at": 99999999999999999}\n{"move": "put", "at": true}\n')
   == [{"move": "put", "at": 5}], "moves_rows: a line whose steps are no strings keeps no steps; an `at` no time prints is skipped")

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

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

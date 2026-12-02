#!/usr/bin/env python3
"""S14 of docs/framework-overhead-2026-11-12.md, the queue keeps what it is given: a put the home refuses is tried
again and then said not queued (exit 6, a card, nothing in the outbox); a build's claim with no run one sweep on goes
back to the queue after the owner acknowledges cancellation under its start lock; a foreign sweep requests that
judgement by full claim identity, never by live-only display rows. Every departure is in the queue ref's own log.
queue-no-eat S3 (docs/queue-no-eat-2026-11-16.md), every caller settles: after each road that ended a lease or took an
entry off the queue, a ledger entry is still there, or has left only from done with its proof; an old-style removal is
refused; the outbox keeps what it cannot send, read or replay.

Run by test_queue.sh, inside its scratch HOME, config dir, queue home and stand-in launchctl:
    python3 test_queue_keeps.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import contextlib
import copy
import importlib.machinery
import io
import json
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")   # it rewrites wharf-runs/queue-repo in the config dir test_queue.sh makes
B = Path(QB).parent
q = importlib.machinery.SourceFileLoader("dq_keeps", QB).load_module()
QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
URL = str(T / "queue.git")
CTX = ["--cap", "3", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
REPO = str(T / "repo")
HOOK = T / "queue.git" / "hooks" / "pre-receive"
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
    subprocess.run(QGIT + ["update-ref", "-d", q.REF], capture_output=True)
    subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], capture_output=True)
    for p in (q.qdir(), QL, q.logdir() / "run-seed-runs"):
        p = own(p)
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    for d in (q.agents(), q.run_jobs()):
        for p in (d.glob("*.plist") if d.is_dir() else []):
            own(p).unlink()
    for p in T.glob("running.*"):
        own(p).unlink()
    own(T / "calls").unlink(missing_ok=True)
    own(HOOK).unlink(missing_ok=True)
    q._FRESH.clear(); q._DOWN.clear()


def cli(*args, host="laptop", at=None, **env):
    e = dict(os.environ, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0", **env)
    if at is not None:
        e["DISPATCH_QUEUE_NOW"] = str(at)
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=e)
    return r.returncode, r.stdout, r.stderr


def enqueue(topic, *more, **kw):
    return cli("enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-14-" + topic, *more, *CTX, **kw)


def entry(topic):
    r = subprocess.run(QGIT + ["show", "%s:queue/repo--%s.json" % (q.REF, topic)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def events(kind):
    return [json.loads(x) for x in open(QL)] if QL.exists() and kind is None else \
        [json.loads(x) for x in open(QL) if '"event": "%s"' % kind in x] if QL.exists() else []


def hook(script):
    HOOK.write_text("#!/bin/sh\n" + script)
    HOOK.chmod(0o755)


def fleet():
    q._FRESH.clear(); q._DOWN.clear()
    return q.Fleet(URL)


def removals(host="buildbox", *more):
    rc, out, err = cli("removals", "--json", *more, *CTX, host=host)
    return rc, [json.loads(x) for x in out.splitlines() if x.strip()]


now = q.now()

print("  a put the home refuses is tried again")
reset()
hook('n=$(cat "%s" 2>/dev/null || echo 0); echo $((n + 1)) > "%s"; [ "$n" -ge 1 ]\n' % (T / "pushes", T / "pushes"))
own(T / "pushes").unlink(missing_ok=True)
rc, out, err = enqueue("k1")
ok(rc == 0 and (entry("k1") or {}).get("state") == "queued", "refused once, then taken: exit 0 and queued (%d %s)" % (rc, err.strip()[-120:]))
ok([e.get("attempt") for e in events("write-refused")] == [1] and not events("not-queued"),
   "  one write-refused line, its attempt counted, and no not-queued")
ok(not list((q.qdir() / "outbox").glob("*.json")) if (q.qdir() / "outbox").is_dir() else True, "  nothing left in the outbox")

print("  a put the home refuses every time is said not queued, never left to a one-shot")
reset()
hook("exit 1\n")
rc, out, err = enqueue("k2")
ok(rc == q.NOT_QUEUED == 6, "exit 6, not queued (got %d)" % rc)
ok("not queued" in err and "3 times" in err and "nothing scheduled in its place" in err, "  said on stderr: %s" % err.strip()[-160:])
ok(entry("k2") is None and not out.strip(), "  nothing in the queue, nothing on stdout a reader would take for an entry")
ok(not list((q.qdir() / "outbox").glob("*.json")) if (q.qdir() / "outbox").is_dir() else True, "  and nothing in the outbox")
ok([e.get("attempt") for e in events("write-refused")] == [1, 2, 3], "  tried PUT_TRIES times, each said")
wr = events("write-refused")
ok(all("pre-receive hook declined" in e.get("why", "") and "pre-receive hook declined" in e.get("push", "")
       and "failed to push some refs" in e.get("push", "") for e in wr),
   "  each names the refusing line, and keeps push's whole text, not its last line (%s)" % (wr[-1] if wr else None))
cards = [e for e in events("card") if e.get("card") == "queue-not-queued"]
ok(len(cards) == 1 and cards[0]["key"] == "fleet:repo--k2" and "queue-not-queued" in q.LOGBOOK_CARDS,
   "  one queue-not-queued card, a logbook card")
row_f = own(T / "host-row.json")
row_f.write_text(json.dumps({"host": "laptop", "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}))
hrc, _, _ = cli("hosts", "put", "--file", str(row_f), "--refresh")
hf = events("hosts-put-failed")
ok(hrc == 6 and hf and "pre-receive hook declined" in hf[-1].get("why", "") and "failed to push some refs" in hf[-1].get("push", ""),
   "  hosts put keeps push's whole text on a failed push too (%s)" % (hf[-1] if hf else None))
row_f.unlink()
own(HOOK).unlink()

print("  a push that lost a race is lost, never the home's refusal (queue-refused-race-fix)")
SHA_ = "d" * 40
GH_URL = "https://github.com/example/queue-home.git"
lost_texts = {
    # GitHub's answer to a lease another write won, as this host's queue.jsonl read it (2026-11-16)
    "GitHub's lock line": "To %s\n!\t%s:refs/regatta/queue\t[remote rejected] (cannot lock ref 'refs/regatta/queue': is at "
                          "%s but expected %s)\nDone\nerror: failed to push some refs to '%s'" % (GH_URL, SHA_, "e" * 40, "b" * 40, GH_URL),
    "the client's lease check": "!\t%s:refs/regatta/queue\t[rejected] (stale info)\nDone\nerror: failed to push some refs" % SHA_,
    "git's receive-pack": "!\t%s:refs/regatta/queue\t[remote rejected] (failed to update ref)\nDone\nremote: error: cannot lock ref "
                          "'refs/regatta/queue': is at %s but expected %s\nerror: failed to push some refs" % (SHA_, "e" * 40, "b" * 40),
    "an atomic pair": "!\t%s:refs/regatta/hosts\t[remote rejected] (atomic transaction failed)\n!\t%s:refs/regatta/queue\t"
                      "[remote rejected] (atomic transaction failed)\nDone\nerror: failed to push some refs" % (SHA_, SHA_),
    "a rejected ref naming no refusal": "remote: fatal error in commit_refs\n!\t%s:refs/regatta/queue\t[remote rejected] (failure)\n"
                                        "Done\nerror: failed to push some refs" % SHA_,
    "incorrect old value": "!\t%s:refs/regatta/queue\t[remote rejected] (incorrect old value provided)\nDone" % SHA_,
}
refused_texts = {
    "a pre-receive hook's decline": "!\t%s:refs/regatta/queue\t[remote rejected] (pre-receive hook declined)\nDone\n"
                                    "remote: no writes from you\nerror: failed to push some refs" % SHA_,
    "a home whose filesystem refuses the lock": "!\t%s:refs/regatta/queue\t[remote rejected] (failed to update ref)\nDone\nremote: error: "
                                                "cannot lock ref 'refs/regatta/queue': Unable to create 'q.lock': Permission denied" % SHA_,
    "no write access": "remote: Permission to example/queue-home.git denied to acct-a.\nfatal: unable to access '%s/': The requested "
                       "URL returned error: 403" % GH_URL,
    "a hook's decline whose message holds a lease word": "remote: error: non-fast-forward updates are not allowed here\n!\t%s:"
        "refs/regatta/queue\t[remote rejected] (pre-receive hook declined)\nDone\nerror: failed to push some refs" % SHA_,
    "a hook's decline that says a file exists": "!\t%s:refs/regatta/queue\t[remote rejected] (pre-receive hook declined)\nDone\n"
        "remote: a freeze file exists: no writes\nerror: failed to push some refs" % SHA_,
    "a rule's decline": "!\t%s:refs/regatta/queue\t[remote rejected] (push declined due to repository rule violations)\nDone" % SHA_,
}
for k, t in lost_texts.items():
    ok(q.push_verdict(1, t) == "lost", "lost: %s (%s)" % (k, q.push_verdict(1, t)))
for k, t in refused_texts.items():
    ok(q.push_verdict(1, t) == "refused", "refused: %s (%s)" % (k, q.push_verdict(1, t)))
ok(q.push_verdict(128, "fatal: unable to access '%s/': Could not resolve host: github.com" % GH_URL) == "down"
   and q.push_verdict(124, lost_texts["the client's lease check"]) == "down", "no answer, or a timeout, is down")
cut = q.push_text("To x\n" + "remote: y\n" * 600 + "error: failed to push some refs")
ok(len(cut) <= q.PUSH_TEXT_MAX and cut.startswith("To x") and cut.endswith("failed to push some refs"),
   "push's text is cut to %d with its head and tail kept" % q.PUSH_TEXT_MAX)

reset()
real_git = q.Fleet.git
answered = []
def home_answers(text, rc=1):
    def git(self, *args, **kw):
        if args and args[0] == "push" and not answered:
            answered.append(args)
            return subprocess.CompletedProcess(args, rc, text.split("\nDone\n")[0] + "\nDone\n" if "\nDone\n" in text else "",
                                               text.split("\nDone\n")[1] if "\nDone\n" in text else text)
        return real_git(self, *args, **kw)
    return git
def enqueue_here(topic):
    with patch.dict(os.environ, DISPATCH_HOST="laptop", DISPATCH_QUEUE_PUT_PAUSE="0"), contextlib.redirect_stdout(io.StringIO()):
        try:
            return q.main(["enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-14-" + topic, *CTX]) or 0
        except SystemExit as x:
            return x.code
        except q.Refused as x:
            return "refused: %s" % x
with patch.object(q.Fleet, "git", home_answers(lost_texts["a rejected ref naming no refusal"])):
    rc = enqueue_here("rr1")
ok(answered and rc == 0 and (entry("rr1") or {}).get("state") == "queued",
   "a rejected ref naming no refusal, then taken: the round tries again and the put is queued (%s)" % (rc,))
ok(not events("write-refused") and not events("not-queued") and not events("outbox"), "  no write-refused, no outbox")

reset()
answered.clear()
down = "error: RPC failed; HTTP 502 curl 22 The requested URL returned error: 502\nsend-pack: unexpected disconnect\n" \
       "error: failed to push some refs to '%s'" % GH_URL
with patch.object(q.Fleet, "git", home_answers(down, rc=128)):
    rc = enqueue_here("rr2")
ob = events("outbox")
ok(answered and ob and ob[-1].get("error", "").startswith("error: failed to push") and "HTTP 502" in ob[-1].get("push", ""),
   "a push the home did not answer goes to the outbox, its event keeping push's whole text (%s)" % (ob[-1] if ob else None))

reset()
print("  two puts from one host at once both end queued")
gate = own(T / "barrier")
gate.mkdir()
# both pushes wait in the home's pre-receive until the other is there too, so both carry one base and one loses the
# lease at the home; any later push (the loser's retry) passes at once. A guard, not the reproduction: a local home's
# lost race prints `cannot lock ref … but expected`, which main read as lost too; the rr1 case above is the one main fails
hook('touch "%s/$$"; i=0\nwhile [ "$(ls "%s" | wc -l)" -lt 2 ] && [ $i -lt 200 ]; do sleep 0.1; i=$((i + 1)); done\nexit 0\n'
     % (gate, gate))
env = dict(os.environ, DISPATCH_HOST="laptop", DISPATCH_QUEUE_PUT_PAUSE="0")
ps = [subprocess.Popen([sys.executable, QB, "enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-14-" + t, *CTX],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env) for t in ("both1", "both2")]
outs = [p.communicate(timeout=180) for p in ps]
ok([p.returncode for p in ps] == [0, 0] and all((entry(t) or {}).get("state") == "queued" for t in ("both1", "both2")),
   "both queued (%s)" % [(p.returncode, o[1].strip()[-120:]) for p, o in zip(ps, outs)])
ok(len(list(gate.iterdir())) >= 3, "  the home saw the race: two pushes at once, then the loser's retry (%d)" % len(list(gate.iterdir())))
ok(not events("write-refused") and not events("not-queued"), "  no write-refused, no not-queued")
ok(not list((q.qdir() / "outbox").glob("*.json")) if (q.qdir() / "outbox").is_dir() else True, "  nothing in the outbox")
own(HOOK).unlink()
shutil.rmtree(gate)

print("  every departure is in the queue ref's own log, which any host reads")
reset()
enqueue("r1")
rc, out, err = cli("cancel", "--repo", REPO, "--branch", "claude/laptop/2026-11-14-r1", *CTX)
rc, rows = removals("buildbox")
ok(rc == 0 and len(rows) == 1 and rows[0]["key"] == "fleet:repo--r1" and rows[0]["host"] == "laptop"
   and rows[0]["action"] == "removed" and rows[0]["state"] == "queued" and rows[0].get("why"),
   "a cancel on one host, read on another: when, the key, the host, the prior state and why (%s)" % rows)
ok(rows and rows[0].get("branch") == "claude/laptop/2026-11-14-r1", "  with its branch")
rc, text, _ = cli("removals", "--key", "repo--r1", *CTX, host="buildbox")
ok(rc == 0 and "fleet:repo--r1 removed by laptop (queued)" in text, "  the plain listing says the same: %s" % text.strip())
enqueue("r2")
enqueue("r2", "--priority", "high", host="buildbox")
rc, rows = removals("laptop", "--key", "fleet:repo--r2")
ok(len(rows) == 1 and rows[0]["action"] == "replaced" and rows[0]["host"] == "buildbox" and rows[0].get("next_id"),
   "a replacement too, naming the entry that replaced it")
rc, rows = removals("laptop")
ok([r["key"] for r in rows] == ["fleet:repo--r1", "fleet:repo--r2"], "  the log keeps both, oldest first")
row = {"host": "laptop", "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}
ok(q.Hosts(URL).put("laptop", row, refresh=True)[0] == "pushed" and len(removals("buildbox")[1]) == 2,
   "a hosts sample's queue commit keeps the log (it copies the queue's tree)")
s = fleet()
base = s.fetch()
ents = s.read(base)
s.removals = []   # an older writer: it rebuilds the root from queue/ and retired.json alone
ok(s.push(s.write(ents, "older writer"), base)[0] == "ok" and removals("buildbox")[1] == [], "an older writer's commit drops the log…")
enqueue("r3")
cli("cancel", "--repo", REPO, "--branch", "claude/laptop/2026-11-14-r3", *CTX)
ok([r["key"] for r in removals("buildbox")[1]] == ["fleet:repo--r3"], "  …and the next departure starts it again")
s = fleet()
base = s.fetch()
ents = s.read(base)
good = s.removals[0]
blob = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input="{torn\n[1]\n%s\n" % json.dumps(good), capture_output=True, text=True).stdout.strip()
tree = subprocess.run(QGIT + ["ls-tree", base], capture_output=True, text=True).stdout
tree = "".join(x + "\n" for x in tree.splitlines() if not x.endswith("\t" + q.REMOVALS_FILE)) + "100644 blob %s\t%s\n" % (blob, q.REMOVALS_FILE)
root = subprocess.run(QGIT + ["mktree"], input=tree, capture_output=True, text=True).stdout.strip()
c = subprocess.run(QGIT + ["commit-tree", root, "-m", "a torn log line"], capture_output=True, text=True).stdout.strip()
subprocess.run(QGIT + ["update-ref", q.REF, c])
s = fleet()
ok(s.read(s.fetch()) == ents and s.removals == [good], "a log line that does not parse is skipped, never a torn queue")
one = fleet()
one.read(one.fetch())
blob1 = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input=json.dumps(good) + "\n", capture_output=True, text=True).stdout.strip()
tree1 = tree.replace(blob, blob1)
root1 = subprocess.run(QGIT + ["mktree"], input=tree1, capture_output=True, text=True).stdout.strip()
subprocess.run(QGIT + ["update-ref", q.REF, subprocess.run(QGIT + ["commit-tree", root1, "-m", "one line"], capture_output=True, text=True).stdout.strip()])
s = fleet()
ok(s.read(s.fetch()) == ents and s.removals == [good], "  a log of one line (one JSON object) reads as a log, not an entry")
old = [{"at": now - q.REMOVALS_TTL - 1, "key": "fleet:gone"}] + [{"at": now - i, "key": "fleet:k%d" % i} for i in range(q.REMOVALS_KEEP + 20)]
kept = q.removal_log(old, [{"key": "new", "id": "e9", "state": "queued", "action": "removed", "why": "w"}], "x")
ok(len(kept) == q.REMOVALS_KEEP and kept[-1]["key"] == "fleet:new" and all(r["key"] != "fleet:gone" for r in kept)
   and len(old) == q.REMOVALS_KEEP + 21, "the log keeps REMOVALS_KEEP lines no older than REMOVALS_TTL, the caller's rows unchanged")

print("  a build's claim with no run one sweep on goes back to the queue")
reset()
rc, out, err = enqueue("c1", "--claim")
e = entry("c1") or {}
label = e.get("job") or ""
ok(e.get("state") == "claimed" and label, "claimed here, its job loaded (%s)" % e.get("state"))
(T / ("running." + label)).write_text("")
t0 = int(e.get("claimed_at") or now)
cli("sweep", *CTX, at=t0 + q.SWEEP - 60)
ok((entry("c1") or {}).get("state") == "claimed", "its job running, inside one sweep: kept")
rc, out, err = cli("sweep", *CTX, at=t0 + q.SWEEP + 5)
e = entry("c1") or {}
calls = (T / "calls").read_text() if (T / "calls").exists() else ""
ok(e.get("state") == "queued" and "laptop" in (e.get("refused_by") or {}), "one sweep on, its job still running with no run: back to queued, skipped here the hour (%s)" % e.get("state"))
ok("bootout" in calls and label in calls and not any(x.exists() for x in q.run_plists(label)), "  its stalled job booted out")
ok("did not start its run within one sweep" in (e.get("last_refusal") or ""), "  the reason on the entry: %s" % e.get("last_refusal"))
ok(any(x.get("key") == "fleet:repo--c1" for x in events("claim-stalled")), "  a claim-stalled line")
reset()
enqueue("c2", "--claim")
t0 = int((entry("c2") or {}).get("claimed_at") or now)
cli("sweep", *CTX, at=t0 + q.SWEEP + 5)
ok((entry("c2") or {}).get("state") == "queued", "no job and no run, one sweep on: back to queued, not at the 15-minute lease")
reset()
enqueue("c3", "--claim")
e = entry("c3") or {}
t0 = int(e.get("claimed_at") or now)
fleet().do([{"op": "set", "key": "repo--c3", "fields": {"state": "waiting"}}], "fixture", defer=False)
cli("sweep", *CTX, at=t0 + q.SWEEP + 5)
ok((entry("c3") or {}).get("state") == "waiting", "a waiting step (after() holds it for its branch's earlier run) keeps the lease")
ok(not q.stalled_claim({"state": "claimed", "kind": q.FINISH, "claimed_at": 0}, q.SWEEP * 9)
   and q.stalled_claim({"state": "claimed", "claimed_at": 0}, q.SWEEP)
   and not q.stalled_claim({"state": "claimed", "claimed_at": 0}, q.SWEEP, foreign=True),
   "a finish keeps the lease; another host judges after two sweeps, the claimer after one")

print("  the hand-back is written before the bootout: the booted job's own `failed` then moves nothing")
reset()
trap = T / "launchctl-trap"
trap.write_text("#!/bin/sh\n"
                'echo "$*" >> "%s"\n' % (T / "calls") +
                'case "$1" in\n'
                '  print) [ -f "%s/running.${2##*/}" ] && printf \'\\tstate = running\\n\';;\n' % T +
                '  bootout) [ -n "${STUB_QID:-}" ] && "%s" "%s" failed "$STUB_QID" --label "${2##*/}" --why "booted" %s; '
                % (sys.executable, QB, " ".join(CTX)) +
                'rm -f "%s/running.${2##*/}";;\n' % T +
                "esac\nexit 0\n")
trap.chmod(0o755)
TCTX = [x if x != str(T / "launchctl") else str(trap) for x in CTX]
enqueue("c4", "--claim")
e = entry("c4") or {}
label = e.get("job") or ""
(T / ("running." + label)).write_text("")
cli("sweep", *TCTX, at=int(e.get("claimed_at") or now) + q.SWEEP + 5, STUB_QID="fleet:repo--c4")
e = entry("c4") or {}
calls = (T / "calls").read_text() if (T / "calls").exists() else ""
ok(e.get("state") == "queued" and "bootout" in calls, "a bootout whose job says `failed` as its trap would: still queued (%s)" % e.get("state"))
ok(not [x for x in events("card") if x.get("card") == "queue-failed"], "  no queue-failed card: its word read moved")
reset()
enqueue("c5", "--claim")
e = entry("c5") or {}
label = e.get("job") or ""
(T / ("running." + label)).write_text("")
lock = q.cache() / "start.lock"
lock.mkdir(parents=True, exist_ok=True)
(lock / "pid").write_text("%d\n" % os.getpid())
cli("sweep", *CTX, at=int(e.get("claimed_at") or now) + q.SWEEP + 5)
ok((entry("c5") or {}).get("state") == "claimed", "a start holding dispatch's start lock (its claude may be seconds from its record): kept this sweep")
own(lock / "pid").unlink(); lock.rmdir()
cli("sweep", *CTX, at=int(e.get("claimed_at") or now) + q.SWEEP + 5)
ok((entry("c5") or {}).get("state") == "queued", "  the lock gone, the next sweep hands it back")
reset()
enqueue("c6", "--claim")
e = entry("c6") or {}
cond = {"id": e.get("id"), "state": "claimed", "running_on": "laptop", "claimed_at": e.get("claimed_at"), "job": e.get("job")}
cli("started", "fleet:repo--c6", "--label", e.get("job") or "", "--session", "s6", *CTX)
import argparse
ctx = argparse.Namespace(launchctl=str(T / "launchctl"))
own(T / "calls").unlink(missing_ok=True)
r = q.stall(ctx, fleet(), "repo--c6", "fleet:repo--c6", e, "laptop", now, cond, "test", boot=True)
ok(r == "moved" and (entry("c6") or {}).get("state") == "running" and not (T / "calls").exists(),
   "a `started` that won the race: the hand-back reads moved, nothing booted, the run's entry kept (%s)" % r)
reset()
cfg = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "queue-repo"
was = cfg.read_text()
cfg.write_text(str(T / "no-such-queue.git") + "\n")
rc, out, err = cli("removals", *CTX)
ok(rc == 4 and "never fetched" in err and "no removals" not in out, "removals with the home down and no fetch here: exit 4, never 'no removals' (%d)" % rc)
cfg.write_text(was)

print("  a foreign sweep requests the owner's judgement, never authorizes recovery from a live-only sample")


def foreign(topic, row_at, runs, claimed_at, judge=None):
    reset()
    enqueue(topic)
    fleet().do([{"op": "set", "key": "repo--" + topic, "fields": {
        "state": "claimed", "running_on": "buildbox", "claimed_by": "buildbox", "claimed_at": claimed_at,
        "seen_at": claimed_at, "job": "org.example.claude.dispatch.repo.%s.q1" % topic}}], "fixture", defer=False)
    if row_at is not None:
        r = {"host": "buildbox", "at": row_at, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": runs}
        q.Hosts(URL).put("buildbox", r, refresh=True)
    return cli("sweep", *CTX, at=judge or claimed_at + 2 * q.SWEEP + 60)


c0 = now - 3 * q.SWEEP
rc, out, err = foreign("f1", c0 + q.SWEEP + 60, [], c0)
e = entry("f1") or {}
request = e.get("recovery_request") or {}
ok(e.get("state") == "claimed" and e.get("claimed_by") == "buildbox" and request.get("claim") == q.claim_identity("fleet:repo--f1", e),
   "a minute-11 empty sample cannot requeue the claim at minute 20; its request names the full claim")
ok("recovery requested fleet:repo--f1" in out, "the request is said, without claiming a cancellation acknowledgement")
rc, out, err = foreign("f2", c0 + q.SWEEP + 60, [{"topic": "f2", "repo": "repo", "state": "busy"}], c0)
ok((entry("f2") or {}).get("recovery_request"), "a live-only sample also waits for the owner's claim-specific judgement")
rc, out, err = foreign("f3", c0 + 60, [], c0)
ok((entry("f3") or {}).get("state") == "claimed", "an old sample grants no recovery permission")
rc, out, err = foreign("f4", None, None, c0)
ok((entry("f4") or {}).get("state") == "claimed", "no row: the owner must still acknowledge cancellation")
rc, out, err = foreign("f5", c0 + q.SWEEP + 60, None, c0)
ok((entry("f5") or {}).get("state") == "claimed", "unreadable runs are never evidence of no run")
c0 = now - 12 * q.SWEEP
rc, out, err = foreign("f6", c0 + q.SWEEP + 60, [], c0, judge=c0 + 10 * q.SWEEP)
ok((entry("f6") or {}).get("state") == "claimed", "a stale sample cannot authorize recovery either")
rc, out, err = foreign("same-topic", now - q.SWEEP, [{"topic": "same-topic", "repo": "another-repo"}], now - 3 * q.SWEEP)
e = entry("same-topic") or {}
ok((e.get("recovery_request") or {}).get("claim", {}).get("qid") == "fleet:repo--same-topic",
   "another repository's same-topic run cannot suppress a request for this full queue identity")

def record_of(e, **fields):
    d = q.logdir() / "run-seed-runs"
    d.mkdir(parents=True, exist_ok=True)
    st = dict(queue="fleet:" + e["key"], queue_job=e["job"], repo=REPO, branch=e["branch"],
              started=e["claimed_at"] + 12 * 60, session="started-run", **fields)
    (d / "run.json").write_text(json.dumps(st))
    return d / "run.json"

rc, out, err = foreign("late-start", now - q.SWEEP, [], now - 3 * q.SWEEP)
e = entry("late-start")
record_of(e)
previous_host = q._HOST
try:
    with patch.object(q, "rec_alive", return_value=True):
        q.main(["sweep", *CTX, "--host", "buildbox"])
finally:
    q._HOST = previous_host
ok(entry("late-start")["state"] == "running" and entry("late-start")["session"] == "started-run",
   "a minute-12 start after a minute-11 empty sample is reconciled as running, never handed back at minute 20")

rc, out, err = foreign("completed", now - q.SWEEP, [], now - 3 * q.SWEEP)
e = entry("completed")
record_of(e, ended=now - 60)
rc, out, err = cli("sweep", *CTX, host="buildbox")
ok(rc == 0 and entry("completed") is None and "claimed fleet:repo--completed" not in out,
   "an unsent completed run is reconciled by its owner, never requeued from an empty live list")

rc, out, err = foreign("unread", now - q.SWEEP, [], now - 3 * q.SWEEP)
e = entry("unread")
bad = record_of(e)
bad.write_text("{torn")
rc, out, err = cli("sweep", *CTX, host="buildbox")
ok((entry("unread") or {}).get("state") == "claimed", "an unreadable run record is unknown: no cancellation or requeue")
with patch.object(Path, "iterdir", side_effect=PermissionError("records denied")):
    try:
        q.records(strict=True)
        ok(False, "an unreadable record directory is unknown")
    except q.Torn:
        ok(True, "an unreadable record directory is unknown, never an empty reading")
# one torn record of an older run holds no later claim's hand-back: strict reads only what may be the claim's own
claimed = int(e["claimed_at"])
os.utime(bad, (claimed - 3600, claimed - 3600))
ok(isinstance(q.records(strict=True, since=claimed), list),
   "a torn record written an hour before the claim is skipped by the claim's strict read (the S14 landing review)")
try:
    q.records(strict=True, since=claimed - 3600)
    ok(False, "a torn record from the claim's own time is still unknown")
except q.Torn:
    ok(True, "a torn record from the claim's own time is still unknown")

print("  a running entry whose run lost its claim before its first turn goes back to the queue (the landing review)")


def lost_run(topic, lost_qid, ended=True, session="lost-s"):
    reset()
    enqueue(topic)
    at = now - 600
    fleet().do([{"op": "set", "key": "repo--" + topic, "fields": {
        "state": "running", "running_on": "buildbox", "claimed_by": "buildbox", "claimed_at": at, "seen_at": at,
        "job": "org.example.claude.dispatch.repo.%s.q1" % topic, "session": "lost-s", "started": at + 10}}],
        "fixture", defer=False)
    d = q.logdir() / "run-seed-runs"
    d.mkdir(parents=True, exist_ok=True)
    st = dict(lost_queue=lost_qid, session=session, repo=REPO, branch="claude/laptop/2026-11-14-" + topic,
              started=at + 10, end_reason="never started: its claim moved (S14)")
    if ended:
        st["ended"] = at + 20
    (d / "lost.json").write_text(json.dumps(st))
    return cli("sweep", *CTX, host="buildbox")


rc, out, err = lost_run("lostrun", "fleet:repo--lostrun")
ok((entry("lostrun") or {}).get("state") == "queued" and not (entry("lostrun") or {}).get("session"),
   "a `started` that landed but read as down, its run ended: queued again, never running under a dead session")
ok(any(x.get("key") == "fleet:repo--lostrun" for x in events("lost-claim-requeued")), "  …said in the queue's log")
rc, out, err = lost_run("lostother", "fleet:repo--lostother", session="other-s")
ok((entry("lostother") or {}).get("state") == "running", "a lost record of another session hands nothing back")

print("  a concurrent start wins over no-job recovery, including the reservation")
reset()
rc, out, err = enqueue("race", "--claim")
assert rc == 0, (rc, out, err)
e = entry("race")
label = e["job"]
resfiles = list(q.claims_dir().glob("*.json"))
own(T / "calls").unlink(missing_ok=True)   # ignore the initial job load's own bootout
real_do = q.Fleet.do
won = []
def start_wins(self, ops, why, defer=True):
    if why.startswith("cancel stalled claim") and not won:
        won.append(True)
        real_do(self, [{"op": "set", "key": "repo--race", "fields": {"state": "running", "session": "winner", "started": now}}],
                "concurrent started", defer=False)
    return real_do(self, ops, why, defer=defer)
with patch.object(q.Fleet, "do", start_wins), patch.dict(os.environ, DISPATCH_QUEUE_NOW=str(e["claimed_at"] + q.SWEEP + 5)):
    q.main(["sweep", *CTX])
ok(won and (entry("race") or {}).get("state") == "running" and (entry("race") or {}).get("session") == "winner",
   "a start at claim age 605 seconds cannot be overwritten by the no-job branch")
calls = (T / "calls").read_text() if (T / "calls").exists() else ""
ok(all(p.exists() for p in resfiles) and not any("bootout" in line and line.endswith("/" + label) for line in calls.splitlines()),
   "a lost hand-back CAS neither stops that job nor releases its reservation")

print("  cancellation is claim-specific and acknowledged before the entry becomes claimable")
reset()
enqueue("ack", "--claim")
e = entry("ack")
ctx = argparse.Namespace(launchctl=str(T / "launchctl"))
with patch.object(q, "stop_claim_job", return_value=False):
    r = q.stall(ctx, fleet(), "repo--ack", "fleet:repo--ack", e, "laptop", now, q.claim_condition(e), "test")
ok(r == "unacknowledged" and entry("ack")["state"] == "claimed", "a refused cancellation keeps the claim unclaimable elsewhere")
rc, out, err = cli("mine", "fleet:repo--ack", "--label", e["job"], *CTX)
ok(rc == 3, "a cancelled claim cannot obtain start permission")
rc, out, err = cli("started", "fleet:repo--ack", "--label", e["job"], "--session", "late", *CTX)
ok("moved" in out and entry("ack")["state"] == "claimed", "a delayed started word cannot cross the cancellation fence")
e = entry("ack")
r = q.stall(ctx, fleet(), "repo--ack", "fleet:repo--ack", e, "laptop", now, q.claim_condition(e), "test")
ok(r == "queued" and entry("ack")["recovery_ack"]["job"] == e["job"], "the owner's successful cancellation publishes the exact claim acknowledgement")
with patch.object(q.subprocess, "run", side_effect=[subprocess.CompletedProcess([], 1, b"", b"denied"),
                                                    subprocess.CompletedProcess([], 1, "", "permission denied")]):
    ok(not q.stop_claim_job(ctx, e["job"]), "a refused bootout and unreadable job status cannot acknowledge cancellation")
with patch.object(q.subprocess, "run", side_effect=[subprocess.CompletedProcess([], 0, b"", b""),
                                                    subprocess.CompletedProcess([], 1, "", "permission denied")]):
    ok(not q.stop_claim_job(ctx, e["job"]), "a successful bootout with an unreadable status is still no cancellation acknowledgement")
with patch.object(q.subprocess, "run", side_effect=[subprocess.CompletedProcess([], 1, b"", b"gone"),
                                                    subprocess.CompletedProcess([], 113, "", 'Could not find service "another-job"')]):
    ok(not q.stop_claim_job(ctx, e["job"]), "an absent different job cannot acknowledge this claim's cancellation")
with patch.object(q.subprocess, "run", side_effect=[subprocess.CompletedProcess([], 1, b"", b"gone"),
                                                    subprocess.CompletedProcess([], 113, "", 'Could not find service "%s"' % e["job"])]):
    ok(q.stop_claim_job(ctx, e["job"]), "a job explicitly absent from the manager acknowledges cancellation")

print("  an offline start cannot become a deferred permission grant")
reset()
enqueue("offline", "--claim")
e = entry("offline")
hook("exit 1\n")
rc, out, err = cli("started", "fleet:repo--offline", "--label", e["job"], "--session", "late", *CTX)
ok(rc == 4 and "unconfirmed" in out and not q.outbox_files(), "a refused start publication returns unconfirmed and leaves no started op to replay")
ok(entry("offline")["state"] == "claimed" and list(q.claims_dir().glob("*.json")), "unconfirmed start permission releases no reservation")

print("  an owning host retires obsolete reservations without touching a newer claim")
reset()
enqueue("obsolete", "--claim")
e = entry("obsolete")
new = e["job"]
old = new + "-old"
q._reswrite("fleet:repo--obsolete", "old", dict(qid="fleet:repo--obsolete", label=old, at=now - 9000, pid=os.getpid(), entry_id="old-entry"))
(T / ("running." + old)).write_text("")
(T / ("running." + new)).write_text("")
(q.agents() / (old + ".plist")).write_text("old job")
q.reconcile_reservations(ctx, fleet(), {})   # the new claim landed after the sweep's initial empty snapshot
ok(not (T / ("running." + old)).exists() and not q._resfile("fleet:repo--obsolete", "old").exists(),
   "the original hung job is stopped and its ten-lease-old reservation released")
ok((T / ("running." + new)).exists() and any(json.loads(p.read_text()).get("label") == new for p in q.claims_dir().glob("*.json")),
   "the newer claim's running job and reservation stay intact")


# ---- queue-no-eat S3: every caller settles -------------------------------------------------------------------------
# Each road that ended a lease or took an entry off the queue, asked of a ledger entry: its op is a ledger word, and
# after it the entry is still there (or has left only from done, with its proof); an old-style removal is refused.
SHA3 = "c" * 40


def ljob(topic, **kw):
    """A ledger entry of TOPIC (S3's puts write these once the switch is on)."""
    e = {"id": topic + "-put1", "key": "repo--" + topic, "repo": REPO, "branch": "claude/laptop/2026-11-25-" + topic,
         "topic": topic, "state": "queued", "priority": "normal", "queued_at": 100, "put_at": 100, "by": "sess-put",
         "from": "laptop", "attempts": 0, "session": "", "args": [], "env": {}, "needs": ["keep"],
         "job_id": "job-" + topic, "step": 1, "step_since": 0, "history": [], "lease_n": 0}
    e.update(kw)
    return e


def lrun(topic, host="laptop", state="running", **kw):
    """{key: entry}, TOPIC's ledger job claimed by HOST (lease 1) and, by default, running under sess-run."""
    k = "repo--" + topic
    E = {k: ljob(topic, **kw)}
    assert q.apply_op(E, {"op": "claim", "key": k, "host": host, "at": 200, "job": "lab." + topic}) == (True, "claimed")
    if state != "claimed":
        q.apply_op(E, {"op": "set", "key": k, "fields": {"state": state, "session": "sess-run", "started": 210}})
    return E, k


def run(E, op):
    return q.apply_op(E, op)


print("  queue-no-eat S3: the protocol is the ledger's, and the gate refuses an old removal")
ok(q.QUEUE_PROTOCOL == q.LEDGER_PROTOCOL == 3 and q.builtin_met("keep", "laptop"),
   "this code speaks protocol 3, LEDGER_PROTOCOL, and meets the ledger's need `keep`")
for st in ("queued", "claimed", "running"):
    E, k = lrun("g0", state=st) if st != "queued" else ({"repo--g0": ljob("g0")}, "repo--g0")
    r = run(E, {"op": "remove", "key": k, "why": "an old caller's end"})
    ok(r[0] is False and r[1].startswith("refused: an entry leaves only from done") and k in E,
       "  an old-style removal of a %s ledger job is refused, the entry kept (%s)" % (st, r[1]))

_p = q.QUEUE_PROTOCOL
q.QUEUE_PROTOCOL = 2
ok("keep" in q.eligibility(ljob("g9"), "laptop", {"laptop": {"keep"}}),
   "  a features line naming `keep` grants nothing: code below LEDGER_PROTOCOL still lacks it (R20)")
q.QUEUE_PROTOCOL = _p

print("  the run's end word (end_op, no outcome): settled, parked built for its landing's put, or its --next taken")
E, k = lrun("e1")
op = q.end_op(k, E[k], {"session": "sess-run"})
ok(op["op"] == "settle" and op["outcome"] == "ended" and op["n"] == 1 and op["job_id"] == "job-e1" and op["host"] == "laptop",
   "a plain end is a settle naming the job, its lease and its holder (%s)" % {f: op.get(f) for f in ("op", "outcome", "n", "host")})
r = run(E, op)
e = E.get(k) or {}
ok(r == (True, "parked") and e.get("park", {}).get("code") == "land" and e["park"].get("wake") == "landed"
   and e["job_id"] == "job-e1" and e["history"][-1]["outcome"] == "ended" and not e.get("running_on"),
   "  after it the job is still there, parked built (land, its wake landed), the attempt recorded (%s)" % (r,))
ok(run(E, dict(op)) == (False, "moved"), "  a replay of the end moves nothing (its cond names the run's session)")
r = run(E, {"op": "put", "key": k, "entry": ljob("e1", id="e1-put2", by="sess-other", job_id="job-new")})
ok(r[0] is False and r[1].startswith("busy parked") and E[k]["id"] == "e1-put1", "  another session's build put over it is busy parked (%s)" % r[1])
fin = ljob("e1", id="e1-fin", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"], job_id="job-fin", args=[],
           finish={"by": "handed", "rule": "A"})
r = run(E, {"op": "put", "key": k, "entry": fin})
e = E[k]
ok(r == (True, "replaced") and e.get("kind") == q.FINISH and e["state"] == "queued" and e["job_id"] == "job-e1"
   and e.get("step_since") == q.next_i(e) and "park" not in e,
   "  its landing's put takes the built park: the same job, a step of its own, queued (%s)" % (r,))
E, k = lrun("e2")
nxt = ljob("e2", id="e2-next", by="sess-run", **{"from": "laptop"})
nxt["args"] = ["--note", "step two"]
ok(run(E, {"op": "put", "key": k, "entry": nxt}) == (True, "next recorded"), "  the holder's own --next is recorded on the live job")
op = q.end_op(k, E[k], {"session": "sess-run"})
op["free"] = {"host": "laptop", "prefer": "", "pinned_why": "its worktree holds what origin lacks"}
r = run(E, op)
e = E[k]
ok(r == (True, "queued") and e["step"] == 2 and e["args"] == ["--note", "step two"] and e["job_id"] == "job-e2"
   and e.get("host") == "laptop" and e.get("pinned_why"),
   "  with a --next recorded, the end takes it as step 2 of the same job, held here where its worktree holds the work (%s)" % (r,))

print("  a RELAYED end: an asked settle kept relayed, and the answer (the resume op) is its wake")
E, k = lrun("r1")
op = q.end_op(k, E[k], {"session": "sess-run"}, closing=q.RELAYED, at=400)
ok(op["op"] == "settle" and op["outcome"] == "asked" and op.get("relayed"), "a relayed end is an asked settle")
r = run(E, op)
e = E[k]
ok(r == (True, "relayed") and e["state"] == q.RELAYED and e.get("ran_on") == "laptop" and e["job_id"] == "job-r1"
   and q.ledger_state(e) == "parked", "  kept relayed, its job and the host it ran on with it (%s)" % (r,))
res = {"op": "resume", "key": k, "repo": REPO, "branch": e["branch"], "copy_id": "r1-copy", "from": "laptop", "at": 500}
r = run(E, dict(res))
e = E[k]
ok(r == (True, "queued") and e["id"] == "r1-copy" and e["job_id"] == "job-r1" and e["lease_n"] == 1 and e["state"] == "queued"
   and "--resumed" in e["args"] and e.get("prefer") == "laptop",
   "  the answer wakes it: the same job queued again, its lease number kept, --resumed (%s)" % (r,))
ok(run(E, dict(res)) == (False, "queued"), "  a replay of that resume moves nothing")
E, k = lrun("r2")
r = run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "r2-copy", "from": "laptop", "at": 500})
ok(r == (True, "queued") and E[k]["state"] == "running" and E[k]["replace"]["id"] == "r2-copy",
   "  over a live job the answer is recorded as its waiting replacement, exit 0's word (%s)" % (r,))
ok(run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "r2-copy", "from": "laptop"}) == (False, "queued"),
   "  a replay of it moves nothing")
r = run(E, q.end_op(k, E[k], {"session": "sess-run"}))
ok(r == (True, "replaced") and E[k]["id"] == "r2-copy" and E[k]["state"] == "queued" and E[k]["job_id"] == "job-r2",
   "  the run's settle hands the key to it, the same job (%s)" % (r,))
E = {"repo--r3": dict(ljob("r3"), state="parked", park={"reason": "its budget is spent", "cls": "budget", "code": "x", "at": 300,
                                                         "by": "laptop", "wake": None})}
r = run(E, {"op": "resume", "key": "repo--r3", "repo": REPO, "branch": E["repo--r3"]["branch"], "copy_id": "r3-copy", "from": "laptop"})
ok(r == (True, "queued") and E["repo--r3"]["job_id"] == "job-r3" and "park" not in E["repo--r3"],
   "  the owner's answer to any parked job wakes it, its budget's history kept (%s)" % (r,))

print("  a dead run, a failed start and the host-failure cap: host and unknown ends, queued again")
E, k = lrun("d1")
r = run(E, q.end_op(k, E[k], q.claim_condition(E[k]), outcome="died", why="its claude is gone with no end recorded"))
e = E[k]
ok(r == (True, "queued") and "laptop" in e.get("refused_by", {}) and e["history"][-1]["cls"] == "host",
   "the sweep's dead run: a host end, queued, its host skipping it (%s)" % (r,))
E, k = lrun("f1", state="claimed")
r = run(E, q.end_op(k, E[k], {"running_on": "laptop", "claimed_by": "laptop"}, outcome="failed", why="FAILED: no worktree"))
e = E[k]
ok(r == (True, "queued") and e["history"][-1]["cls"] == "unknown" and e.get("not_before", 0) > 300,
   "a failed start: an unknown end, queued again, backed off (%s)" % (r,))
E, k = lrun("f2", state="claimed")
op = q.settle_op(k, E[k], {}, "cancelled", None, "if-room", "FAILED: --if-room: no week room")
r = run(E, op)
ok(r == (True, "done") and E[k]["proof"]["road"] == "cancelled", "--if-room's skip: done, cancelled by its own word (%s)" % (r,))
E, k = lrun("f3", state="claimed")
op = q.end_op(k, E[k], {}, outcome="failed", why="failed on its host 3 times")
op.update(cls="host", code="host-failure cap")
ok(run(E, op) == (True, "queued") and "laptop" in E[k].get("refused_by", {}), "the host-failure cap: a host end, queued, skipped here")

print("  a retirement, the spawn gate's final refusal and a cancel")
E, k = lrun("t1", host="gone")
E["repo--t2"] = ljob("t2", state="claimed", running_on="gone", claimed_by="gone", claimed_at=200, lease_n=1,
                     replace=ljob("t2", id="t2-rep", job_id="job-t2b"))
E["repo--t3"] = ljob("t3", state=q.TRANSFERRING, local_owner="gone")
ops, _ = q.retirement_ops(E, "gone", {"why": "unseen", "at": 900})
for o in ops:
    run(E, o)
ok(E[k]["state"] == "queued" and E[k]["history"][-1]["cls"] == "host" and "gone" in E[k].get("refused_by", {}),
   "a retired host's running job: settled as a host end and queued, never removed")
ok(E["repo--t2"]["id"] == "t2-rep" and E["repo--t2"]["state"] == "queued",
   "  its reserved job handed back hands the key to a person's waiting --replace")
ok(E["repo--t3"]["state"] == "parked" and "local_owner" not in E["repo--t3"],
   "  a scope store's reservation for its local fallback parks for a person, never removed")
E, k = lrun("s1", state="claimed")
op = q.settle_op(k, E[k], {"state": "claimed", "claimed_by": "laptop"}, "failed", "job", "refused for good", "confidential-reach S6: x", 300)
ok(run(E, op) == (True, "parked") and E[k]["park"]["cls"] == "job", "the spawn gate's final refusal: a job end, parked")
E = {"repo--c1": ljob("c1")}
r = run(E, {"op": "cancel", "key": "repo--c1", "cond": {"id": "c1-put1"}, "job_id": "job-c1", "person": True, "by": "laptop"})
ok(r == (True, "done") and E["repo--c1"]["proof"]["road"] == "cancelled", "a person's cancel: done, its proof cancelled")
ok(run(E, {"op": "remove", "key": "repo--c1", "cond": {"state": "done"}}) == (True, "removed"),
   "  and from done (only) it may leave")

print("  a finish's end keeps its tombstone; a put over it is judged by today's rules, the job carried")
E, k = lrun("n1", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"])
op = q.end_op(k, E[k], {"session": "sess-run"}, outcome="died", why="its claude is gone")
r = run(E, op)
e = E[k]
ok(op["op"] == "settle" and r == (True, "set") and e["state"] == "ended" and e["outcome"] == "died" and e["history"][-1]["cls"] == "host",
   "a finish's dead run: its tombstone written by a settle, the attempt recorded (%s)" % (r,))
retry = ljob("n1", id="n1-retry", kind=q.FINISH, tip=SHA3, finish={"by": "sweep"}, job_id="job-other")
r = run(E, {"op": "put", "key": k, "entry": retry})
ok(r == (True, "queued") and E[k]["id"] == "n1-retry" and E[k]["job_id"] == "job-n1" and E[k]["lease_n"] >= 1,
   "  the died tip's retry is never refused busy parked: queued, the same job (%s)" % (r,))
E, k = lrun("n2", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"])
run(E, q.end_op(k, E[k], {"session": "sess-run"}, outcome="stopped"))
r = run(E, {"op": "put", "key": k, "entry": ljob("n2", id="n2-b", kind=q.FINISH, tip=SHA3, finish={"by": "sweep"})})
ok(r[0] is False and r[1].startswith("ran "), "  a same-tip put after a stop is held by tomb_holds, today's word (%s)" % r[1])
r = run(E, {"op": "put", "key": k, "entry": ljob("n2", id="n2-c", kind=q.FINISH, tip="d" * 40, finish={"by": "typed"})})
ok(r == (True, "queued") and E[k]["tip"] == "d" * 40 and E[k]["job_id"] == "job-n2", "  a new tip's landing takes its place, the same job")
E, k = lrun("n3", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"])
r = run(E, q.settle_op(k, E[k], {"session": "sess-run"}, "failed", "host", "never-started", "finish never started (refused)"))
ok(r == (True, "queued") and E[k]["state"] == "queued", "a finish that never started: queued again, a host end (%s)" % (r,))
E, k = lrun("n4", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"], state="claimed")
op = q.end_op(k, E[k], {"running_on": "laptop"}, outcome="launched")
op = q.settle_op(k, E[k], op["cond"], "landed", None, "landed", "its tip is on main")
op["proof"] = {"tip": SHA3}
ok(run(E, op) == (True, "done") and E[k]["proof"]["road"] == "landed", "a queued finish whose tip the fire path read on main: done, landed")

E, k = lrun("n5", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"])
run(E, q.end_op(k, E[k], {"session": "sess-run"}, outcome="stopped"))
ok(E[k]["history"][-1].get("cls") is None and not q.step_counted(E[k]),
   "a finish's ordinary end (stopped) spends nothing of its budget (round 1's review)")
r = run(E, {"op": "put", "key": k, "entry": ljob("n5", id="n5-other", branch="claude/laptop/2026-12-01-n5", job_id="job-x")})
ok(r == (True, "queued") and E[k]["branch"].endswith("12-01-n5") and E[k]["lease_n"] >= 1,
   "  another branch's put over a ledger finish's tombstone takes the key, as today's, its lease number carried (%s)" % (r,))


class ViewStore:
    """A store for a road's own verb: view() and do() over ENTRIES through apply_op, as the home's round answers."""
    offline = None

    def __init__(self, entries):
        self.entries = entries

    def view(self):
        return self.entries, None

    def do(self, ops, msg=""):
        return [q.apply_op(self.entries, o)[1] for o in ops]


E, k = lrun("n8", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"])
run(E, q.end_op(k, E[k], {"session": "sess-run"}))
before = E[k]["history"][-1].get("cls")
with patch.object(q, "split_qid", return_value=(ViewStore(E), k)), patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "event"), contextlib.redirect_stdout(io.StringIO()):
    q.cmd_finished(SimpleNamespace(qid="fleet:" + k, session="sess-run", outcome="died", gate=None, pr=None, line=None), {})
ok(before is None and E[k]["state"] == "ended" and E[k]["outcome"] == "died" and E[k]["history"][-1].get("cls") == "host"
   and len(q.step_counted(E[k])) == 1 and len(E[k]["history"]) == 1,
   "a finish's death said after its end word (cmd_finished) is counted as the sweep's would be, its row reclassed (%s)"
   % E[k]["history"][-1].get("cls"))
e = ljob("n6", kind=q.FINISH, state="ended", tip=SHA3, ran_on="laptop", session="s6", host="laptop", pin_kind="typed")
for i in range(q.STEP_ATTEMPTS):
    op = q.never_started_set("repo--n6", e, {"id": e["id"], "session": "s6"}, "laptop", "finish never started (refused)", 1000 + i)
    e.update({f: v for f, v in op["fields"].items() if v is not None})
    if e["state"] == "queued":
        ok("laptop" not in e.get("refused_by", {}) and e.get("not_before", 0) > 1000, "  a pinned finish that never started waits, never skips its only host") if i == 0 else None
        e.update(state="ended")
ok(e["state"] == "parked" and e["park"]["cls"] == "budget",
   "a finish that keeps never starting, read from its tombstone, parks at its budget (%s)" % e.get("state"))
E = {"repo--n7": dict(ljob("n7", kind=q.FINISH, tip=SHA3), state="parked", park={"reason": "r", "cls": "budget", "code": "x",
                                                                                  "at": 1, "by": "laptop", "wake": None})}
r = run(E, {"op": "resume", "key": "repo--n7", "repo": REPO, "branch": E["repo--n7"]["branch"], "copy_id": "n7-c", "from": "laptop"})
ok(r == (False, "busy parked (a finish)") and E["repo--n7"]["kind"] == q.FINISH, "a parked finish is no resume's to wake (%s)" % (r,))
E, k = lrun("r4")
run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "r4-copy", "from": "laptop", "at": 500})
run(E, {"op": "put", "key": k, "entry": ljob("r4", id="r4-next", by="sess-run")})
r = run(E, q.end_op(k, E[k], q.claim_condition(E[k]), outcome="died"))
ok(r == (True, "replaced") and E[k]["history"][-1].get("outcome") == "died" and E[k].get("next", {}).get("id") == "r4-next",
   "an answer held behind its run carries the settled attempt and the holder's --next (%s)" % (r,))

E, k = lrun("bp")
E[k]["host"] = ""
for i in range(q.STEP_ATTEMPTS - 1):
    E[k].setdefault("history", []).append({"i": 100 + i, "n": 1, "outcome": "failed", "cls": "unknown", "host": "studio", "at": 150, "end": 160 + i, "code": "x", "step": 1})
r = run(E, q.end_op(k, E[k], q.claim_condition(E[k]), outcome="died",
                    fields={"host": "laptop", "pinned_why": "commits origin lacks"}))
ok(E[k]["state"] == "parked" and E[k].get("host") == "laptop" and E[k].get("pinned_why") == "commits origin lacks",
   "round 2's review: a dead run that spends the budget parks with the road's held pin (%s, %s, %s)"
   % (r, E[k].get("host"), E[k].get("pinned_why")))

print("  round 2's review: the readers, the answer's --next, a vendor retry's words, the peer's cancel")
qh = importlib.machinery.SourceFileLoader("qh_keeps", str(B / "queue_holds.py")).load_module()
ok(qh.holds_no_step({"state": "parked", "park": {"code": "land"}}) and qh.holds_no_step({"state": "done"})
   and not qh.holds_no_step({"state": "parked", "park": {"code": "budget"}}) and not qh.holds_no_step({"state": "queued"}),
   "autofinish's readers hold no branch for a done job or a built park (its landing's put is the wake), only another park")
E = {"repo--h1": ljob("h1", kind=q.FINISH, tip=SHA3)}
run(E, {"op": "cancel", "key": "repo--h1", "cond": {"id": "h1-put1"}, "job_id": "job-h1", "person": True, "by": "laptop"})
h = qh.Holds()
h._got = (list(E.values()), [], None)
t = h.ended(REPO, E["repo--h1"]["branch"]) or {}
r = run(E, {"op": "put", "key": "repo--h1", "entry": ljob("h1", id="h1-put2", kind=q.FINISH, tip=SHA3, by="sess-sweep",
                                                         finish={"by": "sweep"})})
ok(E["repo--h1"]["state"] == "done" and t.get("tip") == SHA3 and t.get("outcome") == "cancelled" and r[0] is False,
   "  a cancelled ledger finish (done) reads as its tombstone, so autofinish waits for a new commit (%s, %s)" % (t.get("outcome"), r))
E, k = lrun("r5")
run(E, {"op": "put", "key": k, "entry": ljob("r5", id="r5-next", by="sess-run")})
run(E, q.end_op(k, E[k], {"session": "sess-run"}, closing=q.RELAYED, at=400))
run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "r5-copy", "from": "laptop", "at": 500})
ok(E[k]["id"] == "r5-copy" and E[k].get("next", {}).get("id") == "r5-next", "  the answer that wakes a relayed job carries the holder's --next")
ok(E[k]["state"] == "queued" and E[k].get("started") is None, "  the woken copy is a queued job with no started of its own")
E, k = lrun("r7")
r = run(E, q.end_op(k, E[k], {"session": "sess-run"}, closing=q.RELAYED, at=400))
ok(r == (True, q.RELAYED) and E[k].get("started") == 210 and E[k].get("ran_on") == "laptop",
   "  a ledger job's RELAYED end keeps started, as today's relayed shape does (the closer's proof reads it) (%s)" % (r,))
E, k = lrun("r6")
run(E, q.end_op(k, E[k], {"session": "sess-run"}, closing=q.RELAYED, at=400))
r = run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "r6-copy", "from": "laptop", "queued_op_at": 300})
ok(r[0] is False and "parked after this answer was written" in r[1], "  an answer replayed from before the park clears nothing (%s)" % r[1])
E, k = lrun("v1", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"])
rec = {"mode": "vendor", "outcome": "failed", "turns": 3, "session": "sess-run", "end_reason": "boom", "tip": "a" * 40,
       "model": "m", "effort": "high"}
with patch.object(q, "free_fields", return_value={"running_on": None}), patch.object(q, "coin_mod", side_effect=RuntimeError):
    op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
r = run(E, op)
ok(r == (True, "queued") and "tip" not in E[k] and E[k].get("vendor_retries") == 1,
   "  a vendor retry settles queued with its own words, never the failed attempt's tip (%s)" % (r,))
ok(q.vendor_said(dict(op, outcome="ended", fields={"vendor_next": "build clean"}), "parked") == "build clean",
   "  a clean vendor end's built park says the clean move, never --person")
ok(q.settled_class({"outcome": "held", "fields": {"state": "ended"}, "park": {}}) is None,
   "  a vendor held park spends nothing, in the moves log and the history alike")

print("  the sweep's spent tombstone and relayed roads prove the job superseded; done leaves only after its time")
E = {"repo--x1": ljob("x1", kind=q.FINISH, state="ended", outcome="stopped", tip=SHA3, ended_at=100)}
op = q.spent_op("repo--x1", E["repo--x1"], "finish tombstone expired and origin left its tip", 900)
ok(op["op"] == "prove" and run(E, op) == (True, "done") and E["repo--x1"]["proof"]["road"] == "superseded",
   "an expired ledger tombstone is proved superseded, never removed by its expiry")
E = {"repo--x2": ljob("x2", state=q.RELAYED, relayed_at=100, ran_on="laptop", next=ljob("x2", id="x2-next"))}
op = q.spent_op("repo--x2", E["repo--x2"], "origin's branch is gone", 900, q.RELAYED)
ok(run(E, op) == (True, "done") and E["repo--x2"]["state"] == "done" and "next" not in E["repo--x2"],
   "  a relayed job whose branch is gone: superseded, its waiting --next leaving with it")
E = {"repo--x3": ljob("x3", kind=q.FINISH, state="ended", outcome="stopped", tip=SHA3, ended_at=100)}
ok(q.spent_op("repo--x3", dict(E["repo--x3"], job_id=""), "x", 900)["op"] == "remove",
   "  an entry off the ledger keeps today's removal")

print("  a replayed person's put never clears a park set after it was written")
E = {"repo--p1": dict(ljob("p1"), state="parked", park={"reason": "r", "cls": "person", "code": "x", "at": 500, "by": "laptop",
                                                         "wake": None})}
r = run(E, {"op": "put", "key": "repo--p1", "entry": ljob("p1", id="p1-b"), "person": True, "queued_op_at": 400})
ok(r[0] is False and "parked after this put was written" in r[1], "a person's put written before the park: refused (%s)" % r[1])
r = run(E, {"op": "put", "key": "repo--p1", "entry": ljob("p1", id="p1-c"), "person": True, "queued_op_at": 600})
ok(r[0] is True and E["repo--p1"]["id"] == "p1-c", "  one written after it clears it (%s)" % (r,))

print("  the outbox keeps what it cannot send, read or replay, with a card (R15)")
reset()
ob = q.outbox_dir()
ob.mkdir(parents=True, exist_ok=True)
(ob / "0000000000000000001-1.json").write_text("{not json")
old_put = {"op": "put", "key": "repo--o1", "entry": ljob("o1"), "queued_op_at": now - q.OUTBOX_TTL - 60}
(ob / "0000000000000000002-1.json").write_text(json.dumps(old_put))
q.flush(fleet())
kept = sorted(p.name for p in (ob / "kept").glob("*.json")) if (ob / "kept").is_dir() else []
ok(kept == ["0000000000000000001-1.json", "0000000000000000002-1.json"] and not list(ob.glob("*.json")),
   "an unreadable file and a day-old put are kept aside, not deleted, and leave the outbox's replay (%s)" % kept)
kc = [x for x in events("card") if x.get("card") == "queue-kept"]
ok(len(kc) == 2 and "queue-kept" in q.LOGBOOK_CARDS and all("kept on" in x.get("why", "") for x in kc),
   "  each with one queue-kept card, a logbook card naming where it waits")
q.flush(fleet())
ok(len([x for x in events("card") if x.get("card") == "queue-kept"]) == 2, "  a later flush says nothing again")

print("  S3's build review, round 2: the fixes it confirmed")
E, k = lrun("d2")
held = {"host": "laptop", "prefer": "", "pinned_why": "its worktree holds what origin lacks"}
r = run(E, q.end_op(k, E[k], q.claim_condition(E[k]), outcome="died", why="its claude is gone with no end recorded", fields=held))
e = E[k]
ok(r == (True, "queued") and e.get("host") == "laptop" and e.get("pinned_why") and "laptop" not in e.get("refused_by", {})
   and e.get("not_before", 0) > 0,
   "the sweep's dead run whose work this host holds: pinned here and waiting for it, never skipped here (%s)" % (r,))
E, k = lrun("a1")
r = run(E, q.end_op(k, E[k], {"session": "sess-run"}, at=250))
ok(r == (True, "parked") and E[k]["park"]["at"] == 250 and E[k]["history"][-1]["end"] == 250,
   "  an end carries its own time (the run record's), never the writing time, to the park and the attempt")
r = run(E, {"op": "put", "key": k, "entry": ljob("a1", id="a1-p"), "person": True, "queued_op_at": 1000})
ok(r[0] is True, "  so a person's put written after the end and before the settle takes the park (%s)" % (r,))
ok(q.replay_noop("queued already (by sweep)") and q.replay_noop("queued") and not q.replay_noop("ran 2 min ago"),
   "a finish put's replay answered `queued already (by …)` is in hand, no refusal")
reset()
ob = q.outbox_dir()
ob.mkdir(parents=True, exist_ok=True)
(ob / "0000000000000000003-1.json").write_text(json.dumps({"op": "put", "key": "repo--o2", "entry": ljob("o2"),
                                                           "queued_op_at": now}))
f = fleet()
with patch.object(f, "do", return_value=["queued already (by sweep)"]):
    q.flush(f)
ok(not list(ob.glob("*.json")) and not ((ob / "kept").is_dir() and list((ob / "kept").glob("*.json")))
   and not [x for x in events("card") if x.get("card") == "queue-kept"],
   "  flush deletes it as sent: nothing kept, no queue-kept card")
for t_ in ("Queue: fleet:repo--x parked (queue-parked)", "Queue: fleet:repo--x kept in an outbox (queue-kept)"):
    ok(bool(q.CARD_TITLE.match(t_)), "the closer reads a %s card's title (%s)" % (t_.split("(")[-1].rstrip(")"), t_))
# every logbook kind files its card: a fleet parked card lost its note in model-pin-why's rebase, and the broad except
# turned the UnboundLocalError into a `logbook` event, no issue (its finish review)
class _Ask:
    helmlib = SimpleNamespace(guard_unread=lambda: False, guarded=lambda r: False)
    def __init__(self): self.notes = []
    def issue_note(self, title, body, note, *a, **k): self.notes.append((title, note)); return (5, True, None)
    def issue_open(self, *a, **k): return (5, None)
for kind_ in q.LOGBOOK_CARDS:
    ask_, evs_ = _Ask(), []
    with patch.object(q.common, "config_lines", return_value=["o/logbook"]), \
            patch.object(q, "helm_ask", return_value=(ask_, None)), patch.object(q, "host_name", return_value="hostA"), \
            patch.object(q, "card_issue", return_value=(None, None, False)), \
            patch.object(q, "event", side_effect=lambda *a, **k: evs_.append(k)):
        q.logbook_card(kind_, "fleet:repo--x", {"branch": "b", "repo": "r"}, "why")
    ok(not [x for x in evs_ if "Error" in str(x.get("why") or "")] and ask_.notes,
       "  a fleet %s card reaches the logbook (%s)" % (kind_, evs_ or ask_.notes))
pj = dict(ljob("pc"), state=q.DONE, proof={"road": "cancelled", "by": "laptop"}, done_at=900)
it = {"title": "Queue: fleet:repo--pc parked (queue-parked)", "created_at": "2026-11-28T00:00:00Z", "number": 7,
      "body": "The queue's job fleet:repo--pc (%s) ended on laptop, parked: x" % pj["branch"]}
proof, why, _ = q.card_proof(it, {"repo--pc": pj}, [])
ok(bool(proof) and "done" in proof, "  a parked card whose job is done is proved (%s)" % (proof or why))
hist = [{"i": 0, "n": 1, "host": "laptop", "at": 0, "end": 1, "outcome": "ended", "cls": None, "code": "ended", "step": 1}]
tomb = ljob("rt", kind=q.FINISH, state="ended", tip=SHA3, ended_at=300, ran_on="laptop", outcome="stopped", history=hist,
            step=2, lease_n=3, finish={"by": "lander"}, needs=["finish-queue", "keep"])
E = {"repo--rt": tomb}
r = run(E, {"op": "resume", "key": "repo--rt", "repo": REPO, "branch": tomb["branch"], "copy_id": "rt-copy", "from": "laptop",
            "at": 500, "fallback": ljob("rt", id="rt-fb", job_id="job-fresh", step=1, history=[], lease_n=0)})
e = E["repo--rt"]
ok(r == (True, "queued") and e["job_id"] == "job-rt" and e["step"] == 2 and len(e["history"]) == 1 and e["lease_n"] == 3,
   "an answer over a ledger finish's tombstone carries the job, as a put does: its id, step and history (%s)" % (r,))
E, k = lrun("ns", kind=q.FINISH, tip=SHA3, finish={"by": "lander"}, needs=["finish-queue", "keep"])
run(E, q.end_op(k, E[k], {"id": E[k]["id"], "session": "sess-run"}))
r = run(E, q.never_started_set(k, E[k], {"id": E[k]["id"], "session": "sess-run"}, "laptop", "finish never started (refused)", 400))
h_ = E[k]["history"]
ok(r == (True, "set") and len(h_) == 1 and h_[0]["cls"] == "host" and h_[0]["code"] == "never-started" and h_[0]["at"] == 200,
   "a finish that never started, its end word first: the tombstone's attempt reclassed, never a second row (%s)" % (h_,))

print("  S3's build review, its last round: the fixes it confirmed")
E, k = lrun("vc", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"], vendor_retries=1)
rec = {"mode": "vendor", "outcome": "clean", "turns": 3, "session": "sess-run", "end_reason": "done", "tip": "a" * 40,
       "model": "m", "effort": "high", "ended": 250}
op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
r = run(E, op)
ok(r == (True, "parked") and E[k]["park"]["code"] == "land" and not E[k].get("tip") and E[k]["park"]["at"] == 250,
   "a retried vendor build's clean end parks built with no tip, at the record's end time (%s)" % (r,))
fin = ljob("vc", id="vc-fin", kind=q.FINISH, tip="b" * 40, needs=["finish-queue", "keep"], finish={"by": "lander"}, job_id="job-f")
r = run(E, {"op": "put", "key": k, "entry": fin})
ok(r == (True, "replaced") and E[k].get("kind") == q.FINISH, "  so its landing's put at a later tip takes the park (%s)" % (r,))
E, k = lrun("v7", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"])
rec = {"mode": "vendor", "outcome": "held", "turns": 3, "session": "sess-run", "end_reason": "held: x", "tip": "a" * 40,
       "ended": 260}
op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
ok(op["at"] == 260 and run(E, op) == (True, "parked") and E[k]["park"]["at"] == 260,
   "a vendor end's park carries the record's end time, never the settling sweep's")
done_tomb = ljob("cx", kind=q.FINISH, state="ended", outcome="cancelled", tip=SHA3, finish={"by": "typed"},
                 needs=["finish-queue", "keep"], ended_at=100)
op = q.spent_op("repo--cx", done_tomb, "finish tombstone expired and origin left its tip", 900)
E = {"repo--cx": done_tomb}
ok(q.ledger_state(done_tomb) == q.DONE and op["op"] == "remove" and run(E, op) == (True, "removed") and "repo--cx" not in E,
   "an older host's cancelled finish tombstone (done to the ledger) leaves by its removal, never a prove refused each pass")
pk = dict(ljob("pr"), state=q.PARKED, park={"reason": "r", "cls": "person", "code": "retired", "at": 1, "by": "gonehost", "wake": None})
q._RETIRED["v"] = set()
ok(q.park_spent(pk, "laptop") is None, "a park another live host names is that host's to judge")
q._RETIRED["v"] = {"gonehost"}
with patch.object(q, "origin_tip", return_value=""), patch.object(q, "no_origin", return_value=False):
    got = q.park_spent(pk, "laptop")
q._RETIRED.pop("v", None)
ok(got == "origin's branch is gone", "  one a retired host names is any host's: proved once origin's branch is gone (%s)" % got)

print("  S3's landing review: the fixes it confirmed")
E, k = lrun("vn", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"], vendor_retries=1,
            next={"branch": "claude/laptop/2026-11-25-vn2", "repo": REPO, "args": []})
rec = {"mode": "vendor", "outcome": "clean", "turns": 3, "session": "sess-run", "end_reason": "done", "tip": "a" * 40,
       "model": "m", "effort": "high", "ended": 250}
seen = []
with patch.object(q, "free_fields", side_effect=lambda *x: seen.append(x) or {"prefer": "laptop", "freed_at": 250}):
    op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
ok(op.get("free") == {"prefer": "laptop", "freed_at": 250} and seen and seen[0][0].get("branch") == "claude/laptop/2026-11-25-vn2",
   "a retried vendor build's clean end with a recorded --next carries free_fields over that next, as relayed_end does")
for code, wake in (("never-started", None), ("ask", "answer")):
    E = {"repo--pa": dict(ljob("pa"), state=q.PARKED, park={"reason": "r", "cls": "budget", "code": code, "at": 1, "by": "laptop", "wake": wake})}
    put = {"op": "put", "key": "repo--pa", "entry": ljob("pa", id="pa-copy", by="skipper")}
    r1 = run(copy.deepcopy(E), dict(put))
    r2 = run(E, dict(put, answer=True))
    ok(r1[0] is False and r1[1].startswith("busy parked") and r2[0] is True,
       "  a %s park: a plain put is busy parked, the local resume road's answer put wakes it (%s, %s)" % (code, r1, r2))
fin_done = dict(ljob("rd", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"]), state=q.DONE, proof={"road": "cancelled"})
fin_park = dict(ljob("rp", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"]), state=q.PARKED,
                park={"reason": "r", "cls": "budget", "code": "never-started", "at": 1, "by": "laptop", "wake": None})
for fe in (fin_done, fin_park):
    with patch.object(q, "stores", return_value=[]), patch.object(q, "find", return_value=[(fleet(), fe["key"], fe, False)]):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            rc = q.cmd_raise(SimpleNamespace(repo=REPO, branch=fe["branch"], priority="high"), None)
    ok(rc == 3, "  raise over a ledger finish %s exits 3, so dispatch's build put goes on (%s)" % (fe["state"], o.getvalue().strip()))
dj = dict(ljob("cd"), state=q.DONE, proof={"road": "cancelled"}, running_on="laptop", by="sess-other")
cancelled = []
a = SimpleNamespace(qid=None, repo=REPO, branch=dj["branch"], no_fleet=False, fleet_only=False, for_session=None, repo_default=False)
with patch.object(q, "stores", return_value=[]), patch.object(q, "find", return_value=[(fleet(), dj["key"], dj, False)]), \
        patch.object(q, "caller_unattended", return_value=True), patch.object(q, "callers_record", return_value={"session": "sess-me"}), \
        patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "cancel_entry", side_effect=lambda *x, **kw: cancelled.append(x[2]) or False):
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = q.cmd_cancel(a, None)
ok(rc != 2 and cancelled == [dj["key"]] and "another session" not in o.getvalue(),
   "  an unattended cancel over a done ledger job held by another session's run is not refused (rc %s)" % rc)
sys.path.insert(0, str(B))
import queue_holds
hq = queue_holds.Holds("/nonexistent")
br = "claude/laptop/2026-11-25-ph"
hq._got = ([dict(ljob("ph"), state="relayed", branch=br)], [], None)
ok(hq.why(REPO, br) is None and "relayed" in (hq.why(REPO, br, put_holds=True) or ""),
   "  a relayed ledger job holds no step for autofinish, but holds the branch for a plain put (typed-send)")
hq._got = ([dict(ljob("ph"), state="parked", branch=br, park={"code": "land", "reason": "built", "wake": "landed"})], [], None)
ok(hq.why(REPO, br) is None and "parked" in (hq.why(REPO, br, put_holds=True) or ""),
   "  a land-parked ledger job: no hold for autofinish, a hold for a plain put")
hq._got = ([dict(ljob("ph"), state="relayed", branch=br)], [], None)
ok("relayed" in (hq.why(REPO, br, finish_holds=True) or ""),
   "  round 2's review: a relayed ledger job holds the branch for autofinish's landing (its finish put is refused busy parked)")
hq._got = ([dict(ljob("ph"), state="parked", branch=br, park={"code": "budget", "reason": "spent"})], [], None)
ok("spent" in (hq.why(REPO, br, finish_holds=True) or ""), "  a budget-parked one holds it too, its reason named")
hq._got = ([dict(ljob("ph"), state="parked", branch=br, park={"code": "land", "reason": "built", "wake": "landed"})], [], None)
ok(hq.why(REPO, br, finish_holds=True) is None and not queue_holds.holds_finish(dict(state="relayed")),
   "  a land park stays the landing's own wake; an old-style relayed entry (no job) holds nothing")

print("  S3's landing review, round 3: the fixes it confirmed")
reset()
ob = q.outbox_dir()
ob.mkdir(parents=True, exist_ok=True)
(ob / "0000000000000000004-1.json").write_text(json.dumps({"op": "put", "key": "repo--o3", "queued_op_at": now,
                                                           "entry": ljob("o3", kind=q.FINISH, tip=SHA3)}))
f = fleet()
with patch.object(f, "do", return_value=["busy running on studio (a finish)"]):
    q.flush(f)
ok(not list(ob.glob("*.json")) and not ((ob / "kept").is_dir() and list((ob / "kept").glob("*.json")))
   and not [x for x in events("card") if x.get("card") in ("queue-kept", "queue-dropped")],
   "a finish put replayed `busy … (a finish)` is in hand, as autofinish-run reads it: deleted as sent, no card")
ok(not q.finish_in_hand({"op": "put", "entry": ljob("o4")}, "busy running on studio (a finish)")
   and q.finish_in_hand({"op": "put", "entry": ljob("o4", kind=q.FINISH)}, "busy queued by session abcd1234 (a finish)"),
   "  a build's put answered so is no finish in hand; a finish's queued-by answer is")
k = "repo--pb"
E = {k: dict(ljob("pb"), state="parked", attempts=5, last_refusal="host: died", queued_at=100,
             park={"reason": "its budget is spent", "cls": "budget", "code": "budget", "at": 300, "by": "laptop", "wake": None})}
r = run(E, {"op": "put", "key": k, "entry": ljob("pb", id="pb-p", queued_at=900, put_at=900), "person": True})
e = E[k]
ok(r[0] is True and e["state"] == "queued" and e.get("attempts") == 0 and not e.get("last_refusal") and e["queued_at"] == 900,
   "a person's put over a budget park starts its claim counters afresh: no queue-stuck card at once (%s)"
   % ({f_: e.get(f_) for f_ in ("attempts", "last_refusal", "queued_at")},))
E, k = lrun("mv", kind=q.FINISH, tip=SHA3, finish={"by": "lander"}, needs=["finish-queue", "keep"])
mv = []
q.apply_changes(E, [q.end_op(k, E[k], {"id": E[k]["id"], "session": "sess-run"})], moves=mv)
ok([m.get("move") for m in mv] == ["depart", "word"] and mv[0].get("action") == "tombstoned"
   and mv[1].get("word") == "settle" and mv[1].get("lease") == 1,
   "a ledger finish's end logs its departure and its settle's word line, with its lease (%s)" % mv)
e = ljob("n8", kind=q.FINISH, state="ended", tip=SHA3, ran_on="laptop", session="s8")
for i, t_ in enumerate((1000, 5000)):
    op = q.never_started_set("repo--n8", e, {"id": e["id"], "session": "s8"}, "laptop", "finish never started (refused)", t_)
    e.update({f_: v for f_, v in op["fields"].items() if v is not None})
    want = t_ + min(q.SKIP * 2 ** i, q.STEP_SKIP_MAX)
    ok(e["state"] == "queued" and e["refused_until"]["laptop"] == want,
       "  a never-started finish skips its host as a settle would, doubled per such end there (try %d)" % (i + 1))
    e.update(state="ended")
br_ = "claude/laptop/2026-11-25-rc"
run_e = dict(ljob("rc"), state="running")
w = q.retire_card_why("laptop", run_e, dict(run_e, state="queued", host="laptop"), True)
ok("pinned to laptop" in w and "--person" in w and "another host may start" not in w,
   "a retirement's card over a step requeued pinned to the gone host says so, and names --person")
w = q.retire_card_why("laptop", run_e, dict(run_e, state="parked", park={"reason": "its budget is spent"}), True)
ok("parked (its budget is spent)" in w and "--person" in w and "Before dispatching" not in w,
   "  over a job the retirement parked: the park and --person, never a plain dispatch")
w = q.retire_card_why("laptop", run_e, {}, False)
ok("did not read back" in w, "  over a job whose state did not read back: says so")
ok("another host may start" in q.retire_card_why("laptop", run_e, dict(run_e, state="queued", host=""), True),
   "  an unpinned requeue keeps its words")
w = q.retire_card_why("laptop", run_e, dict(run_e, state="queued", host="laptop", pinned_why="commits origin lacks"), True)
ok("held one" in w and "--cancel" in w and "--person" not in w,
   "  a held pin, which a person's put keeps: the card says cancel, then dispatch again, never --person")
w = q.retire_card_why("laptop", run_e, dict(run_e, state="queued", id="rc-rep", job_id="job-rc-rep"), True)
ok("--replace took the key" in w and "(a host end)" not in w,
   "  a person's waiting --replace that took the key at the retirement's settle: the card says so")
w = q.retire_card_why("laptop", run_e, dict(run_e, state="queued", id="rc-ans", resumed_from="rc"), True)
ok("skipper's answer" in w and "resumed the same job" in w and "--replace" not in w,
   "  round 2's review: a skipper's answer held behind the run (the same job) is named as a resume, not a --replace")

print("  S3's landing review, round 4: a watch ends on a ledger job done, parked or landing")
for st in ("done", "parked", "landing", "relayed", "claimed"):
    Ew = {"repo--w": {"id": "w1", "key": "repo--w", "state": st, "queued_at": 100, "job_id": "j"}}
    with patch.object(q, "split_qid", return_value=("fleet", "repo--w")), \
            patch.object(q, "watch_read", return_value=(Ew, False)), patch.object(q, "reservations", return_value={}), \
            contextlib.redirect_stdout(io.StringIO()):
        rc = q.cmd_watch(SimpleNamespace(qid="fleet:repo--w", until="waiting", for_min=0), SimpleNamespace(launchctl=None))
    ok(rc == (1 if st == "claimed" else 3), "  a watch over a %s entry exits %s (%s)" % (st, 1 if st == "claimed" else 3, rc))

reset()
print("%d failed" % len(fails) if fails else "  all S14 and queue-no-eat S3 cases ok")
sys.exit(1 if fails else 0)

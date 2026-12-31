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
import datetime
import importlib.machinery
import io
import json
import os
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch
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
# the first try is two pushes, the second without the work's advisory copy (work-sizing S2): both refused, it is one refusal
hook('n=$(cat "%s" 2>/dev/null || echo 0); echo $((n + 1)) > "%s"; [ "$n" -ge 2 ]\n' % (T / "pushes", T / "pushes"))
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
# accounts-todo: a listing read on another host names its clock
for zone in ("UTC", "America/Los_Angeles"):
    rc, text, _ = cli("removals", "--key", "repo--r1", *CTX, host="buildbox", TZ=zone)
    ok(rc == 0 and re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} (UTC|P[DS]T) fleet:repo--r1 removed", text)
       and (" UTC " in text) == (zone == "UTC"), "  the plain listing names its zone (%s): %s" % (zone, text.strip()))
    rc, text, _ = cli("moves", "--key", "repo--r1", *CTX, host="buildbox", TZ=zone)
    ok(rc == 0 and text.strip() and all(re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} (UTC|P[DS]T) ", l) for l in text.splitlines()),
       "  and so does the moves listing (%s): %s" % (zone, text.strip()))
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
def start_wins(self, ops, why, defer=True, **kw):
    if why.startswith("cancel stalled claim") and not won:
        won.append(True)
        real_do(self, [{"op": "set", "key": "repo--race", "fields": {"state": "running", "session": "winner", "started": now}}],
                "concurrent started", defer=False)
    return real_do(self, ops, why, defer=defer, **kw)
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
rc, out, err = cli("mine", "fleet:repo--ack", "--label", e["job"], "--peek", *CTX)
ok(rc == 0 and json.loads(out)["id"] == e["id"] and entry("ack") == e, "mine --peek prints the claim and writes nothing (S18)")
rc, out, err = cli("mine", "fleet:repo--ack", "--label", e["job"], "--entry", *CTX)
ok(rc == 0 and json.loads(out)["id"] == e["id"], "mine --entry grants the start and prints the claim")
e = entry("ack")
ctx = argparse.Namespace(launchctl=str(T / "launchctl"))
with patch.object(q, "stop_claim_job", return_value=False):
    r = q.stall(ctx, fleet(), "repo--ack", "fleet:repo--ack", e, "laptop", now, q.claim_condition(e), "test")
ok(r == "unacknowledged" and entry("ack")["state"] == "claimed", "a refused cancellation keeps the claim unclaimable elsewhere")
rc, out, err = cli("mine", "fleet:repo--ack", "--label", e["job"], "--peek", *CTX)
ok(rc == 3 and out.strip() == "this claim is being cancelled by its owner", "a peek judges as the start's own question does")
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
ok(q.QUEUE_PROTOCOL >= q.LEDGER_PROTOCOL == 3 and q.builtin_met("keep", "laptop"),
   "this code speaks LEDGER_PROTOCOL, 3, or later, and meets the ledger's need `keep`")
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
# node-identity-redo S6: {cut session: its host} outlives each road that puts another entry on the key
E, k = lrun("cut")
E[k]["requeued_sessions"] = {"s-old": "buildbox"}
E[k]["replace"] = ljob("cut", id="cut-rep", job_id="job-cutb")
r = run(E, {"op": "requeue", "key": k, "host": "laptop", "at": 500, "cond": {"id": E[k]["id"]}})
both = {"s-old": "buildbox", "sess-run": "laptop"}
ok(r == (True, "requeued") and E[k]["id"] == "cut-rep" and E[k].get("requeued_sessions") == both and "requeued_from" not in E[k],
   "a requeue that hands its key to a waiting --replace keeps the cut session's host, and the one before it (%s %s)" % (r, E[k]))
r = run(E, {"op": "put", "key": k, "entry": ljob("cut", id="cut-put", by="other"), "queued_op_at": 600})
ok(r[0] and E[k]["id"] == "cut-put" and E[k].get("requeued_sessions") == both, "  so does a fresh dispatch over it (%s %s)" % (r, E[k]))
E, k = lrun("cutask")
E[k]["requeued_sessions"] = dict(both)
run(E, q.end_op(k, E[k], {"session": "sess-run"}, closing=q.RELAYED, at=400))
asked = E[k]["state"]
r = run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "cut-copy", "from": "laptop", "at": 500})
ok(asked == q.RELAYED and r == (True, "queued") and E[k]["id"] == "cut-copy" and E[k].get("requeued_sessions") == both,
   "  and an asked end with the resume that answers it (%s %s %s)" % (asked, r, E[k]))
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
    name = "fleet"

    def __init__(self, entries):
        self._entries = entries

    def entries(self):
        return self._entries

    def view(self):
        return self._entries, None

    def do(self, ops, msg=""):
        return [q.apply_op(self._entries, o)[1] for o in ops]


print("  queue-land-reclass: lifetime cuts, landing refusals and stale words")
for reason, expected in (("max lifetime 8.0 h", "unfinished"), ("exit 4", "unfinished"), ("exit 40", "unknown")):
    reset()
    enqueue("sweep-cut", "--claim")
    e = entry("sweep-cut")
    # Put this fixture's claimed build on the ledger, independently of the fleet rollout switch.
    s = fleet()
    s.do([{"op": "set", "key": "repo--sweep-cut", "cond": {"id": e["id"]},
           "fields": {"job_id": "sweep-cut-job", "lease_n": 1, "step": 1, "step_since": 0, "history": []}}], "prepare cut fixture")
    # S5 (R7): a start names the job and lease it holds, or the compare-and-swap reads it stale
    cli("started", "fleet:repo--sweep-cut", "--label", e["job"], "--session", "sweep-cut-session",
        "--job-id", "sweep-cut-job", "--lease-n", "1", *CTX)
    at = q.now()
    folder = own(q.logdir() / "run-seed-runs")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "sweep-cut.json").write_text(json.dumps({"mode": "rc", "session": "sweep-cut-session", "repo": REPO,
        "branch": e["branch"], "topic": "sweep-cut", "queue": "fleet:repo--sweep-cut", "started": at,
        "ended": at + 1, "end_reason": reason}))
    rc, _, err = cli("sweep", *CTX, "--cap", "0", at=at + q.SWEEP + 2)
    after = entry("sweep-cut") or {}
    ok(rc == 0 and (after.get("history") or [{}])[-1].get("cls") == expected
       and bool(after.get("continue")) == (expected == "unfinished"),
       "the sweep that wins the end race reads %s as %s (%s)" % (reason, expected, err[-80:]))
reset()
E, k = lrun("cut")
args = SimpleNamespace(repo=REPO, branch=E[k]["branch"], session="sess-run", verb="ended",
                       outcome="failed", cls="unfinished", code="cut", park=True)
with patch.object(q, "stores", return_value=[]), patch.object(q, "find", side_effect=lambda *a, **kw: [(ViewStore(E), k, E[k], False)]), \
        patch.object(q, "free_fields", return_value={"host": "laptop", "pinned_why": "work origin lacks"}), patch.object(q, "event"):
    q.cmd_branch_word(args, {})
ok(E[k]["state"] == "queued" and E[k].get("continue") and E[k].get("host") == "laptop"
   and E[k]["history"][-1]["cls"] == "unfinished", "an older supervisor's cut still retries unfinished with its held work kept")
for cut in range(2, 4):
    run(E, {"op": "claim", "key": k, "host": "laptop", "at": 300 + cut, "job": "cut-%d" % cut})
    E[k].update(state="running", session="cut-%d" % cut)
    run(E, q.build_ended_op(k, E[k], {"session": E[k]["session"]}, args, REPO, "laptop", "fleet:" + k, 400 + cut))
    ok(E[k]["state"] == ("queued" if cut == 2 else "parked"), "unfinished cut %d respects its budget" % cut)
ok(E[k]["park"]["cls"] == "budget" and len(q.step_counted(E[k])) == 3, "the third cut parks with three counted attempts")

for code in ("ask", "launch-declined", "no-handover"):
    E, k = lrun("decline")
    run(E, q.end_op(k, E[k], {"session": "sess-run"}, at=250))
    before = copy.deepcopy(E[k])
    op = q.launch_declined_op(k, E[k], "sess-run", "D1 needs an answer" if code == "ask" else "landing switch is off", code)
    ok(op is not None and run(E, op) == (True, "set") and E[k]["park"]["code"] == code
       and E[k]["park"]["wake"] == ("answer" if code == "ask" else "landed"), "a %s refusal records its reason and wake" % code)
    ok(len(E[k]["history"]) == 1 and E[k]["history"][0]["end"] == 250 and not q.step_counted(E[k]),
       "reclassification adds no attempt or budget spend")
    nxt = ljob("decline", id="decline-finish", kind=q.FINISH, tip=SHA3, finish={"by": "handed"})
    result = run(E, {"op": "put", "key": k, "entry": nxt})
    ok(result[0] == (code != "ask"), "a landing put wakes %s only when landing is its wake" % code)
    if code == "ask":
        ok(run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "answer-copy", "from": "laptop"})[0],
           "an owner answer wakes the ask park")
    E[k] = copy.deepcopy(before)
    ok(q.launch_declined_op(k, E[k], "older-session", "old refusal", code) is None, "another session cannot reclass this park")
    E[k]["lease_n"] += 1
    ok(q.launch_declined_op(k, E[k], "sess-run", "late refusal", code) is None, "a later lease refuses the old session")
    E[k] = before
    stale = q.launch_declined_op(k, E[k], "sess-run", "late refusal", code)
    E[k]["park"] = dict(E[k]["park"], code="budget")
    ok(run(E, stale)[0] is False, "a CAS retry cannot replace a newer park")

    E, k = lrun("built-decline")
    args = SimpleNamespace(outcome="built", tip=SHA3, tip_on_origin=True, code=code,
                           why="D1 needs an answer" if code == "ask" else "landing switch is off")
    with patch.object(q, "free_fields", return_value={}):
        op = q.build_ended_op(k, E[k], {"session": "sess-run"}, args, REPO, "laptop", "fleet:" + k, 300)
    ok(run(E, op) == (True, "parked") and E[k]["park"]["code"] == code
       and E[k]["park"]["reason"] == args.why
       and (E[k]["park"]["cls"], E[k]["park"]["wake"]) == {"ask": ("person", "answer"), "launch-declined": ("person", "landed"),
                                                           "no-handover": (q.LAND_CLS, q.LAND_WAKE)}[code],
       "a built settle carries the judge's %s refusal atomically" % code)

# forced-landing-unclaimed (2026-12-15): a build's settle into its forced landing (ledger_to_finish) is a landing's put
# too. Its login not set up on the writing host refuses the landing (parked built, the cause said), never queued where
# no host has it; a login set up here, or one that does not read (a wait), still queues it
fspec = T / "forced-spec.json"
fspec.write_text(json.dumps({"tip": SHA3, "origin_has_tip": True, "meta": {"account": "claude-a"},
                             "finish": {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop",
                                        "login": "claude-a"}}))
for fault, want in (("login claude-a is unavailable here (not signed in as that login)", "parked"),
                    (None, "queued"), ("login claude-a does not read here " + q.LOGIN_UNREAD, "queued")):
    E, k = lrun("forced-settle-%s" % want + ("-unread" if fault and want == "queued" else ""),
                args=["--account", "claude-a", "--force"], force_attended=True)
    args = SimpleNamespace(outcome="built", tip=SHA3, tip_on_origin=True, code=None, why=None, finish_spec=str(fspec))
    err = io.StringIO()
    with patch.object(q, "free_fields", return_value={}), patch.object(q, "login_here", return_value=fault), \
            contextlib.redirect_stderr(err):
        op = q.build_ended_op(k, E[k], {"session": "sess-run"}, args, REPO, "laptop", "fleet:" + k, 300)
    r = run(E, op)
    if want == "parked":
        ok(r == (True, "parked") and E[k].get("kind") != q.FINISH and "its landing was refused" in E[k]["park"]["reason"]
           and "claude-a is unavailable here" in E[k]["park"]["reason"] and "--account claude-a --force" in err.getvalue(),
           "a forced landing whose login the build's host lacks: refused at its settle, parked built, the cause and the "
           "road said (%s)" % (r,))
    else:
        ok(r == (True, "queued") and E[k]["kind"] == q.FINISH and E[k]["finish"].get("login") == "claude-a"
           and E[k].get("force_attended") is True and q.force_vouched(E[k], "claude-a"),
           "  a login %s: its landing queued, the build's attended force vouching for it (%s)"
           % ("set up here" if not fault else "that does not read (a wait)", r))

# the fix round's review (item 8): a build with a recorded next step settles into that step, never its landing, so no
# forced landing is judged or said refused there
E, k = lrun("forced-settle-next", args=["--account", "claude-a", "--force"], force_attended=True)
E[k]["next"] = {"branch": "claude/x/2026-12-15-next", "repo": REPO}
args = SimpleNamespace(outcome="built", tip=SHA3, tip_on_origin=True, code=None, why=None, finish_spec=str(fspec))
err = io.StringIO()
with patch.object(q, "free_fields", return_value={}), \
        patch.object(q, "login_here", side_effect=AssertionError("judged a landing it never puts")), \
        contextlib.redirect_stderr(err):
    op = q.build_ended_op(k, E[k], {"session": "sess-run"}, args, REPO, "laptop", "fleet:" + k, 300)
ok("finish_refused" not in op and "is refused" not in err.getvalue(),
   "  a forced build with a recorded next step: no landing judged or said refused (%s)" % err.getvalue()[:120])

E, k = lrun("ask-held")
args = SimpleNamespace(outcome="asked", code="ask", why="WAITING FOR docs/plan.md D1")
with patch.object(q, "free_fields", return_value={"host": "laptop", "pinned_why": "work origin lacks"}):
    op = q.build_ended_op(k, E[k], {"session": "sess-run"}, args, REPO, "laptop", "fleet:" + k, 300)
ok(run(E, op) == (True, "parked") and E[k]["park"]["wake"] == "answer"
   and E[k]["park"]["reason"] == args.why and E[k].get("host") == "laptop"
   and E[k].get("pinned_why") == "work origin lacks" and not q.step_counted(E[k]),
   "an owner ask keeps its reason and local work without spending the retry budget")

E, k = lrun("landed-build", state="claimed")
with patch.object(q, "landed_mod", return_value=SimpleNamespace(judge=lambda *a, **kw: ("landed", "content proof", None))), \
        patch.object(q, "event"):
    q.end_claim(SimpleNamespace(verb="landed", tip=SHA3, why="content proof", qid="fleet:" + k), ViewStore(E), k,
                q.claim_condition(E[k]), "laptop")
ok(E[k]["state"] == "done" and E[k]["proof"]["road"] == "landed" and E[k]["proof"]["tip"] == SHA3,
   "a missing-brief build with its tip proved landed settles done")
E, k = lrun("no-brief", state="claimed")
with patch.object(q, "park_card"), patch.object(q, "event"):
    q.end_claim(SimpleNamespace(verb="failed", why="FAILED: refused for good, no docs/handoff/brief.md", qid="fleet:" + k),
                ViewStore(E), k, q.claim_condition(E[k]), "laptop")
ok(E[k]["state"] == "parked" and E[k]["park"]["cls"] == "job", "a permanent missing brief parks as a job fault, without host retries")

E, k = lrun("offline-decline")
end = q.end_op(k, E[k], {"session": "sess-run"})
later = q.launch_declined_op(k, E[k], "sess-run", "D1 needs an answer", "ask")
run(E, end)
ok(later is not None and run(E, later) == (True, "set") and E[k]["park"]["wake"] == "answer",
   "an offline end and refusal replay in order into the ask park")
ok(run(E, later)[0] is False, "a replayed refusal never rewrites the park twice")

# park-prevention S5: built work leaves by its landing or its pull request's close, as any park does (park_spent)
for code in ("budget", "land", "launch-declined"):
    pk = dict(ljob("spent"), state=q.PARKED, park={"by": "laptop", "code": code}, tip=SHA3)
    for verdict, closed, road in (("landed", None, "landed"), ("waiting", "PR #7 closed unmerged", "superseded"),
                                  ("unknown", None, None), ("waiting", None, None)):
        lm = SimpleNamespace(judge=lambda *a, v=verdict, **kw: (v, "content proof", None),
                             closed_unmerged=lambda *a, c=closed, **kw: c, origin_tip=lambda *a: SHA3,
                             live_tip=lambda *a: SHA3)
        with patch.object(q, "landed_mod", return_value=lm), patch.object(q, "no_origin", return_value=False), \
                patch.object(q, "origin_tip", return_value=SHA3):
            proof = q.park_spent(pk, "laptop")
        ok((proof[0] if proof else None) == road, "a %s %s park with closed=%s gives %s" % (verdict, code, bool(closed), road))
        if proof:
            E = {pk["key"]: copy.deepcopy(pk)}
            ok(run(E, q.spent_op(pk["key"], pk, proof[1], 900, q.PARKED, road=proof[0])) == (True, "done")
               and E[pk["key"]]["proof"]["road"] == road, "  the sweep preserves the proof road (%s)" % code)

print("  park-prevention S1: the landed gate asked at the claim and at an unattended put")
S1R = own(T / "s1-repo")
(S1R / ".git").mkdir(parents=True, exist_ok=True)
s1_calls = []


def s1_lm(verdict, closed=None, boom=False):
    def judge(*a, **kw):
        s1_calls.append(("judge", kw.get("github")))
        s1_calls.append(("required_tip", kw.get("required_tip")))
        if boom:
            raise RuntimeError("a reader that crashed")
        return verdict, "content proof", None

    def closed_unmerged(*a, **kw):
        s1_calls.append(("closed",))
        return closed
    return SimpleNamespace(judge=judge, closed_unmerged=closed_unmerged, origin_tip=lambda *a: SHA3,
                           live_tip=lambda *a: SHA3, retry_unanswered=lambda *a: None)


def s1_proof(e, lm, up=SHA3, t=1000, brief=False, live=None):
    del s1_calls[:]
    with patch.object(q, "landed_mod", return_value=lm), patch.object(lm, "origin_tip", return_value=up), \
            patch.object(lm, "live_tip", return_value=up if live is None else live), \
            patch.object(q, "brief_past", return_value=brief), patch.object(q, "event"):
        return q.own_proof("fleet:" + e["key"], e, t)


unatt = ljob("s1-u", repo=str(S1R), put_unattended=True)
person = ljob("s1-p", repo=str(S1R))
got = s1_proof(unatt, s1_lm("landed"))
ok(got and got[0] == "landed" and ("judge", "cached") in s1_calls and ("required_tip", SHA3) in s1_calls,
   "a queued build whose branch landed is proved landed at its claim, judged with the cached GitHub road and origin's "
   "tip as the tip the proof must hold (%s)" % (got,))
got = s1_proof(dict(unatt, id="s1-brief"), s1_lm("landed"), brief=True)
ok(got is None, "a brief committed past the landed head is new work: it runs (round 1)")
got = s1_proof(dict(unatt, id="s1-moved"), s1_lm("landed"), live="d" * 40)
ok(got is None, "origin moved since the pass's snapshot (a round pushed mid-pass): the snapshot's proof stands not, it runs")
got = s1_proof(dict(unatt, id="s1-moved-closed"), s1_lm("waiting", "its PR #7 closed unmerged at ccccccc"), live="d" * 40)
ok(got is None, "  nor a closed PR's, once origin moved past the head it closed at")
for held in ({"pinned_why": "uncommitted work in its worktree here", "host": "laptop"},
             {"next": {"id": "n1", "by": "sess-run", "args": []}}):
    got = s1_proof(dict(unatt, id="s1-held-%d" % len(held), **held), s1_lm("landed"))
    ok(got is None and not s1_calls, "an entry %s is never judged at the claim" % ("held here for what origin lacks"
                                                                                  if "pinned_why" in held else "holding a recorded --next"))
got = s1_proof(person, s1_lm("landed"))
ok(got and got[0] == "landed", "a person's put on a landed branch is proved landed too: R1 has no carve-out (%s)" % (got,))
got = s1_proof(unatt, s1_lm("waiting", "its PR #7 closed unmerged at ccccccc"))
ok(got == ("superseded", "its PR #7 closed unmerged at ccccccc"),
   "an unattended put whose closed unmerged PR covers its work is proved superseded (D2-B; %s)" % (got,))
got = s1_proof(person, s1_lm("waiting", "its PR #7 closed unmerged at ccccccc"))
ok(got is None and ("closed",) not in s1_calls, "a person's put on a closed one runs, its closed read never asked (R2)")
got = s1_proof(dict(unatt, id="s1-u-put2"), s1_lm("waiting", "its PR #7 closed unmerged"), up="")
ok(got is None and ("closed",) not in s1_calls, "a branch not on origin runs: the gone leg is the sweep's alone")
got = s1_proof(dict(unatt, id="s1-u-put3"), s1_lm("waiting", None))
ok(got is None, "a branch pushed past its closed head, or a reopened PR (closed_unmerged None), runs")
for verdict in ("unknown", "gone", "waiting"):
    got = s1_proof(dict(unatt, id="s1-v-" + verdict), s1_lm(verdict, None))
    ok(got is None, "a %s verdict runs as today" % verdict)
got = s1_proof(dict(unatt, id="s1-boom"), s1_lm("landed", boom=True))
ok(got is None, "a reader that crashes is could-not-tell, never a proof")
fin = dict(unatt, id="s1-fin", kind=q.FINISH, tip=SHA3)
got = s1_proof(fin, s1_lm("landed"))
ok(got is None and not s1_calls, "a finish is never judged here: its fire path reads its tip on main")
got = s1_proof(dict(unatt, id="s1-noclone", repo=str(T / "s1-nowhere")), s1_lm("landed"))
ok(got is None and not s1_calls, "no clone of the repo here: not judged, it runs")
typed = dict(unatt, id="s1-typed", host=q.host_name())
with patch.object(q, "held_here", return_value="uncommitted work in its worktree here"):
    got = s1_proof(typed, s1_lm("landed"))
ok(got is None and not s1_calls, "a typed pin to this host whose worktree holds work is never judged (landing review)")
with patch.object(q, "held_here", side_effect=RuntimeError("unread")):
    got = s1_proof(dict(typed, id="s1-typed-unread"), s1_lm("landed"))
ok(got is None and not s1_calls, "a typed pin whose worktree could not be judged runs")
with patch.object(q, "held_here", return_value=None):
    got = s1_proof(dict(typed, id="s1-typed-clear"), s1_lm("landed"))
ok(got and got[0] == "landed", "a typed pin holding nothing here is proved landed (%s)" % (got,))
lc = SimpleNamespace(heads=lambda repo, branch: ("a" * 40, "b" * 40))
with patch.object(q, "landed_mod", return_value=lc):
    ok(q.landed_commits(unatt) == {"tip": "b" * 40, "sha": "a" * 40},
       "the claim's landed proof names origin's tip and main, the commits no_eat's N1 asks")
with patch.object(q, "landed_mod", return_value=SimpleNamespace(heads=Mock(side_effect=RuntimeError("down")))):
    ok(q.landed_commits(unatt) == {}, "unread commits leave the proof as it was")
E = {"repo--s1n": ljob("s1n")}
op = q.spent_op("repo--s1n", E["repo--s1n"], "proved at claim", 900, "queued", road="landed")
op["proof"].update({"tip": "b" * 40, "sha": "a" * 40})
ok(run(E, op) == (True, "done") and E["repo--s1n"]["proof"].get("sha") == "a" * 40
   and E["repo--s1n"]["proof"].get("tip") == "b" * 40, "a landed proof that names its commits is kept whole by the store")

print("  park-prevention S1: the claim pays one cached read per job, never one per pass of a hand-back")
cj = dict(unatt, id="s1-cache", key="repo--s1-cache")
s1_proof(cj, s1_lm("waiting", None), t=5000)
s1_proof(cj, s1_lm("landed"), t=5000 + q.LANDED_RECHECK - 1)
ok(not s1_calls, "a job read as neither within LANDED_RECHECK is not read again")
got = s1_proof(dict(cj, job_id="job-s1-cache-2"), s1_lm("landed"), t=5000 + 10)
ok(got and got[0] == "landed", "a new job of the key is read afresh")
got = s1_proof(cj, s1_lm("landed"), t=5000 + q.LANDED_RECHECK)
ok(got and got[0] == "landed", "and the job itself once LANDED_RECHECK has passed")

print("  park-prevention S1: the proof is written while the entry is queued, never over a live claim")
for road in ("landed", "superseded"):
    E = {"repo--s1w": ljob("s1w")}
    ok(run(E, q.spent_op("repo--s1w", E["repo--s1w"], "proved at claim", 900, "queued", road=road)) == (True, "done")
       and E["repo--s1w"]["proof"]["road"] == road, "a queued ledger job proved %s at its claim is done, its road kept" % road)
E, k = lrun("s1c", state="claimed")
ok(run(E, q.spent_op(k, ljob("s1c"), "proved", 900, "queued", road="landed"))[0] is False and E[k]["state"] == "claimed",
   "a proof whose entry was claimed meanwhile moves nothing")
old_shape = {k_: v_ for k_, v_ in ljob("s1o").items() if k_ not in q.LEDGER_FIELDS}
ok(q.spent_op("repo--s1o", old_shape, "proved", 900, "queued", road="landed")["op"] == "remove",
   "an entry of the old shape leaves by today's removal")

print("  park-prevention S1: an unattended put's answer")
with patch.object(q, "landed_or_closed", return_value=("landed", "every file it changed read so on origin/main")), \
        patch.object(q, "event"):
    ok(q.put_proof(str(S1R), "claude/laptop/2026-11-25-s1put") == ("already landed", "every file it changed read so on origin/main"),
       "a landed branch: `already landed`")
with patch.object(q, "landed_or_closed", return_value=("superseded", "its PR #9 closed unmerged at ccccccc")), \
        patch.object(q, "event"):
    ok(q.put_proof(str(S1R), "claude/laptop/2026-11-25-s1put") == ("closed unmerged", "its PR #9 closed unmerged at ccccccc"),
       "a closed one: `closed unmerged`")
with patch.object(q, "landed_or_closed", side_effect=RuntimeError("down")), patch.object(q, "event"):
    ok(q.put_proof(str(S1R), "claude/laptop/2026-11-25-s1put") is None, "a read that fails queues it, as today")
ok(q.put_proof(str(S1R), "main") is None, "no claude/* branch: never judged")

print("  park-prevention S1: brief_past reads a brief origin's main lacks, on origin's tip or the local branch")
BP = own(T / "s1-bp")
subprocess.run(["git", "init", "-q", "-b", "main", str(BP)], check=True)
subprocess.run(["git", "-C", str(BP), "commit", "-q", "--allow-empty", "-m", "base"], check=True)
bmain = subprocess.run(["git", "-C", str(BP), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(BP / "f").write_text("work\n")
subprocess.run(["git", "-C", str(BP), "add", "f"], check=True)
subprocess.run(["git", "-C", str(BP), "commit", "-q", "-m", "work"], check=True)
bwork = subprocess.run(["git", "-C", str(BP), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
(BP / "docs" / "handoff").mkdir(parents=True)
(BP / "docs" / "handoff" / "2026-12-08-next.md").write_text("# the next round\n")
subprocess.run(["git", "-C", str(BP), "add", "docs"], check=True)
subprocess.run(["git", "-C", str(BP), "commit", "-q", "-m", "brief"], check=True)
bbrief = subprocess.run(["git", "-C", str(BP), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
blm = SimpleNamespace(heads=lambda *a, **k: (bmain, None), Unknown=RuntimeError)
with patch.object(q, "landed_mod", return_value=blm):
    ok(q.brief_past(str(BP), "claude/laptop/2026-11-25-nolocal", bwork) is False, "a tip with no brief past main: no new round")
    ok(q.brief_past(str(BP), "claude/laptop/2026-11-25-nolocal", bbrief) is True, "a tip holding a brief main lacks: a new round")
    ok(q.brief_past(str(BP), "claude/laptop/2026-11-25-nolocal", "0" * 40) is True, "a tip that does not read: says new (it runs)")


def bp_git(*a):
    return subprocess.run(["git", "-C", str(BP)] + list(a), capture_output=True, text=True, check=True).stdout.strip()


def bp_commit(parent, files, msg):
    """A commit on PARENT whose tree is PARENT's with FILES ({path: text, or None to drop}) applied: plumbing, no checkout."""
    idx = str(T / "bp.idx")
    env = dict(os.environ, GIT_INDEX_FILE=idx)
    subprocess.run(["git", "-C", str(BP), "read-tree", parent], env=env, check=True)
    for path, text in files.items():
        if text is None:
            subprocess.run(["git", "-C", str(BP), "update-index", "--force-remove", path], env=env, check=True)
        else:
            blob = subprocess.run(["git", "-C", str(BP), "hash-object", "-w", "--stdin"], input=text, capture_output=True,
                                  text=True, check=True).stdout.strip()
            subprocess.run(["git", "-C", str(BP), "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, path)],
                           env=env, check=True)
    tree = subprocess.run(["git", "-C", str(BP), "write-tree"], env=env, capture_output=True, text=True, check=True).stdout.strip()
    os.unlink(idx)
    return bp_git("commit-tree", tree, "-p", parent, "-m", msg)


BRIEF = "# park-prevention S9 — a step of a queued ship\nTask: build S9 of the doc.\nTier: sr-worker\n" * 4
LB = "claude/laptop/2026-11-25-bplocal"
seed = bp_commit(bmain, {"docs/handoff/2026-11-25-seed.md": BRIEF}, "Seed")
raw = bp_commit(seed, {"f2": "work\n"}, "work after its seed brief")
curated = bp_commit(bmain, {"f2": "work\n"}, "curated")
landed_main = bp_commit(bmain, {"f2": "work\n"}, "landed")
held = bp_commit(bmain, {"docs/handoff/2026-11-01-stray.md": "a stray brief main held\n"}, "main holds a stray brief")
inh = bp_commit(held, {"f3": "work\n"}, "work over an inherited brief")
held_main = bp_commit(bp_commit(held, {"f3": "work\n"}, "landed"), {"docs/handoff/2026-11-01-stray.md": None}, "main drops it")
other_main = bp_commit(landed_main, {"docs/handoff/2026-12-06-other.md": BRIEF.replace("S9", "S8")}, "main gains a like brief")
renamed = bp_commit(curated, {"docs/handoff/2026-12-08-round.md": BRIEF.replace("S9", "S7")}, "a fix round's brief")
unpushed = bp_commit(curated, {"docs/handoff/2026-12-08-local.md": "# next\n"}, "an unpushed round")


def bp(tip, main, local=None):
    if local:
        bp_git("update-ref", "refs/heads/" + LB, local)
    else:
        subprocess.run(["git", "-C", str(BP), "update-ref", "-d", "refs/heads/" + LB], capture_output=True)
    with patch.object(q, "landed_mod", return_value=SimpleNamespace(heads=lambda *a, **k: (main, None), Unknown=RuntimeError)):
        return q.brief_past(str(BP), LB, tip)


ok(bp(raw, landed_main) is False, "a tip never curated, its seed brief before its work: its own brief, no new round (round 2)")
ok(bp(inh, held_main) is False, "a brief inherited from main, which main dropped since: no new round")
ok(bp(curated, landed_main, local=raw) is False, "an older raw copy here holding its seed brief, not past origin's tip: never read")
ok(bp(renamed, other_main) is True, "a fix round's brief named like one main gained: never paired as a rename, a new round")
ok(bp(curated, landed_main, local=unpushed) is True, "a brief committed here past origin's tip, unpushed: a new round")
bp(curated, landed_main)


E, k = lrun("n8", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"])
run(E, q.end_op(k, E[k], {"session": "sess-run"}))
before = E[k]["history"][-1].get("cls")
with patch.object(q, "split_qid", return_value=(ViewStore(E), k)), patch.object(q, "host_name", return_value="laptop"), \
        patch.object(q, "event"), contextlib.redirect_stdout(io.StringIO()):
    q.cmd_finished(SimpleNamespace(qid="fleet:" + k, session="sess-run", outcome="died", gate=None, pr=None, line=None), {})
ok(before is None and E[k]["state"] == "parked" and E[k]["outcome"] == "died" and E[k]["history"][-1].get("cls") == "host"
   and len(q.step_counted(E[k])) == 1 and len(E[k]["history"]) == 1,
   "a finish's death said after its end word (cmd_finished) is counted as the sweep's would be, its row reclassed (%s)"
   % E[k]["history"][-1].get("cls"))
e = ljob("n6", kind=q.FINISH, state="ended", tip=SHA3, ran_on="laptop", session="s6", host="laptop", pin_kind="typed")
n6_states = []
for i in range(q.STEP_HARD):
    op = q.never_started_set("repo--n6", e, {"id": e["id"], "session": "s6"}, "laptop", "finish never started (refused)", 1000 + i)
    e.update({f: v for f, v in op["fields"].items() if v is not None})
    n6_states.append(e["state"])
    if e["state"] == "queued":
        ok("laptop" not in e.get("refused_by", {}) and e.get("not_before", 0) > 1000, "  a pinned finish that never started waits, never skips its only host") if i == 0 else None
        e.update(state="ended")
# park-prevention S4 (D3-B): its one host's never-started ends count once, so the pinned finish parks at the hard cap of
# ten, never at five (STEP_HARD counts every one)
ok(n6_states == ["queued"] * (q.STEP_HARD - 1) + ["parked"] and e["park"]["cls"] == "budget",
   "a pinned finish that keeps never starting on its one host, read from its tombstone, parks at the hard cap (%s)"
   % n6_states)
SHA4 = "4" * 40
E = {"repo--n7": dict(ljob("n7", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"],
                           unattended=True, force_attended=True, account="acct-a", mode="yolo",
                           finish={"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True,
                                   "login": "acct-a", "owed": ["docs/x.md S1"]}),
                      build_record={"fake": True},
                      state="parked", park={"reason": "r", "cls": "unfinished", "code": "G1r",
                                            "at": 1, "by": "laptop", "wake": "lander"})}
r = run(E, {"op": "resume", "key": "repo--n7", "repo": REPO, "branch": E["repo--n7"]["branch"], "copy_id": "n7-c",
            "from": "laptop", "ceiling": "ask", "tip": SHA4, "origin_has_tip": True})
ok(r == (True, "queued") and E["repo--n7"]["state"] == "queued" and E["repo--n7"]["kind"] == q.FINISH
   and E["repo--n7"]["tip"] == SHA4 and E["repo--n7"]["finish"]["by"] == "yolo"
   and E["repo--n7"].get("unattended") is True and E["repo--n7"].get("force_attended") is True
   and E["repo--n7"].get("account") == "acct-a" and not E["repo--n7"].get("env")
   and "build_record" not in E["repo--n7"] and "owed" not in E["repo--n7"]["finish"]
   and E["repo--n7"]["finish"]["origin_has_tip"] is True and q.RESUMED not in (E["repo--n7"].get("args") or [])
   and q.finish_bad(E["repo--n7"]) is None,
   "a parked finish wakes on resume_op, preserving rights/unattended/force_attended and passing finish_bad (%s, %s)" % (r, E["repo--n7"]))
ok(E["repo--n7"].get("resumed_from") and E["repo--n7"].get("resumed_at") == E["repo--n7"]["put_at"],
   "  the woken entry says when its answer resumed it")
# a landing whose pull request is up is no answer's to restart at the same tip: the park keeps the PR its merge is proved by
def _dirty():
    return {"repo--n7d": dict(ljob("n7d", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"],
                                   finish={"by": "handed", "rule": "C", "from": "laptop"}),
                              state="parked", outcome="launched", pr=77, head=SHA3,
                              park={"reason": "r", "cls": "unfinished", "code": "pr-dirty", "at": 1, "by": "laptop", "wake": "lander"})}
E1 = _dirty()
_op = {"op": "resume", "key": "repo--n7d", "repo": REPO, "branch": E1["repo--n7d"]["branch"], "copy_id": "n7d-c",
       "from": "laptop", "ceiling": "ask", "tip": SHA3, "origin_has_tip": True}
r1 = run(E1, dict(_op))
E2 = _dirty()
r2 = run(E2, dict(_op, tip=SHA4))
ok(r1[0] is False and "busy parked" in r1[1] and E1["repo--n7d"]["pr"] == 77 and E1["repo--n7d"]["state"] == "parked"
   and r2 == (True, "queued"),
   "  a launched landing's park stands at its own tip, PR and head kept; a moved tip still wakes it (%s, %s)" % (r1, r2))
_b = dict(ljob("n7b"), state="running", resumed_from="old-put", resumed_at=5)
q.ledger_to_finish(_b, {"by": "handed", "rule": "C"}, SHA3)
ok(_b["kind"] == q.FINISH and "resumed_from" not in _b and "resumed_at" not in _b,
   "  a resumed build's landing is no resumed finish")
E_loc = {"repo--n7b": dict(ljob("n7b", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"],
                                finish={"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True}),
                           state="parked", park={"reason": "r", "cls": "person", "code": "ask",
                                                 "at": 1, "by": "laptop", "wake": "answer"})}
r_loc = run(E_loc, {"op": "resume", "key": "repo--n7b", "repo": REPO, "branch": E_loc["repo--n7b"]["branch"],
                    "copy_id": "n7b-c", "from": "laptop", "ceiling": "ask", "tip": SHA4, "origin_has_tip": False})
ok(r_loc == (True, "queued") and "origin_has_tip" not in E_loc["repo--n7b"]["finish"] and q.finish_bad(E_loc["repo--n7b"]) is None,
   "a guarded/forge-none finish resume omits origin_has_tip instead of writing False (%s, %s)" % (r_loc, E_loc["repo--n7b"]))
E["repo--n7"]["state"] = "running"
r_live = run(E, {"op": "resume", "key": "repo--n7", "repo": REPO, "branch": E["repo--n7"]["branch"], "copy_id": "n7-c2", "from": "laptop"})
ok(r_live == (False, "busy running (a finish)"), "a live finish still stays in hand on resume_op (%s)" % (r_live,))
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
for code in ("launch-declined", "no-handover", "ask"):
    e = dict(ljob("read-decline"), state="parked", park={"code": code})
    ok(qh.holds_no_step(e) == (code != "ask") and qh.holds_finish(e) == (code == "ask"),
       "the shared queue reader keeps the %s wake consistent with finish puts" % code)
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
for c in ("land", "no-handover", "launch-declined", None):
    said = q.vendor_said({"op": "settle", "outcome": "built", "code": c, "fields": {"vendor_next": "x"}}, "parked")
    ok(said.startswith("built (%s)" % (c or "land")) and "--replace" in said and "--person" not in said,
       "  park-prevention S5: a vendor build settled built work (%s) says its landing takes it, never --person (%s)" % (c, said))
# the op a real vendor clean end makes (dispatch's `ended --outcome built --tip T --tip-on-origin`, no --code):
# build_ended_op writes code `built`, which settle_built parks `land` (S5's build review, round 2)
E, k = lrun("v5built", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"])
_va = SimpleNamespace(outcome="built", cls=None, code=None, why=None, finish_spec=None, tip="a" * 40,
                      tip_on_origin=True, cap_park=None, park=False)
_vop = q.build_ended_op(k, E[k], {"session": "sess-run"}, _va, REPO, "laptop", "fleet:" + k, 500)
_vr = run(E, _vop)
said = q.vendor_said(_vop, q.PARKED)
ok(_vop.get("code") == "built" and q.built_park(E[k]) and said.startswith("built (land)") and "--person" not in said,
   "  a real vendor built end (code %r, settled %s) says its landing takes it, never --person (%s)" % (_vop.get("code"), _vr, said))
# S5's review (verify-2, item 2): a vendor's clean end is never put, one that settled built included, on its own host too
_vh = q.land_park_host(E[k]) or "laptop"
ok(q.vendor_end(E[k]) and not q.land_put_due(E[k], _vh, 500 + q.LAND_PARK_BOUND + 10, q.LAND_PARK_BOUND)
   and "a person" in q.land_put_word(E[k]),
   "  a vendor's built end is no put past the bound, on %s either: a person lands it (%s)" % (_vh, q.land_put_word(E[k])))
ok(q.vendor_said(dict(_vop, outcome="asked", code="ask"), q.PARKED).startswith("parked for the owner's answer (ask)"),
   "  a vendor end settled asked, its brief only on this host, says the answer starts it too")
ok(q.vendor_said(dict(_vop, code="ask"), q.PARKED).startswith("parked for the owner's answer (ask)"),
   "  a built end the judge parked as an owner's question keeps its own words (unproved-reason's asked_built)")
# S5's narrow review: a Claude build the coin drew (a Claude arm, or a vendor draw that fell back to opus-high) carries
# an `arm` too, and is a Claude build: the lander puts it past the bound on its own host, never "a vendor's clean end"
for _cw in ("opus-high:0:2026-12-31:0", "opus-high:3:2026-12-31:0"):
    E, k = lrun("v5claude", env={"DISPATCH_ARM": _cw})
    run(E, q.build_ended_op(k, E[k], {"session": "sess-run"}, _va, REPO, "laptop", "fleet:" + k, 500))
    _ch = q.land_park_host(E[k]) or "laptop"
    ok(q.built_park(E[k]) and not q.vendor_end(E[k])
       and q.land_put_due(E[k], _ch, 500 + q.LAND_PARK_BOUND + 10, q.LAND_PARK_BOUND),
       "  a coin-drawn Claude build (%s) is no vendor's end: its landing is put past the bound (%s)"
       % (_cw, q.land_put_word(E[k])))
ok(q.vendor_end({"history": [{"arm": "no-such:word"}]}) and not q.vendor_end({"history": [{"kind": "build:claude",
   "arm": "opus-high:3:2026-12-31:0"}]}), "  an arm word coin cannot read is a vendor's; a Claude kind is Claude's")
# park-prevention S5's build review: park_card judges the new park's code a caller gives, never the built code of the
# entry before the op (the sweep's branch-gone re-park, read back from a failed view). The store is offline: S10's
# committed read is skipped and the card judged on E (a home that does not answer still gets its card, unread)
_filed = []
with patch.object(q, "card", side_effect=lambda *a, **kw: _filed.append(a)):
    _bs = type("S", (), {"name": "fleet", "offline": True})()
    _be = {"id": "x", "job_id": "j", "state": "parked", "park": {"code": "launch-declined", "reason": "built"},
           "history": [{"n": 1, "outcome": "built"}]}
    q.park_card(_bs, "k", _be, "laptop", "its branch is gone", 1)
    ok(not _filed, "  park-prevention S5: built work is never carded (%s)" % _filed)
    q.park_card(_bs, "k", _be, "laptop", "its branch is gone", 1, code="branch-gone")
    ok(len(_filed) == 1 and "branch-gone" in _filed[0][3],
       "  a branch-gone re-park over built work is carded by its own code (%s)" % _filed)
    # S5's landing review: built work whose park host is retired has no lander, so the sweep cards it (force), as main did
    _filed.clear()
    q.park_card(_bs, "k", _be, "laptop", "built", 1, force=True)
    ok(len(_filed) == 1, "  a retired host's built work is carded when the sweep forces it (%s)" % _filed)
_long = "the landing judge declined: mode ask holds it until the owner answers D3 in docs/example-2026-12-01.md, its plan"
_pk = {"code": "launch-declined", "reason": _long, "why": _long, "cls": "person", "wake": "landed"}
_hist = [{"n": 1, "outcome": "built", "code": "launch-declined"}]
_bits = q.park_bits(_pk, {"job_id": "j" * 8, "state": "parked", "park": _pk, "history": _hist})
ok(_bits[0].startswith("built: ") and "why (launch-declined): " + _long in _bits,
   "  park-prevention S5's build review: dispatch --queue keeps built work's code and whole sentence (%s)" % _bits)
_pk = dict(_pk, fixable=True)
_bits = q.park_bits(_pk, {"job_id": "j" * 8, "state": "parked", "park": _pk, "history": _hist})
ok(_bits[0].startswith("parked: ") and q.vendor_said(dict(_vop, code="launch-declined", fixable=True), q.PARKED).startswith("parked for a person"),
   "  a review gate's decline (`fixable`) is unfinished work: listed and said as a park, never as built (%s)" % _bits)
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
# park-prevention S5: --replace, a person's, over work shown as built: a proved build and a clean vendor end alike
for out, proved in (("a clean vendor end", False), ("a proved build", True)):
    E, k = lrun("a2")
    run(E, q.settle_op(k, E[k], {"session": "sess-run"}, "built", None, "built", "built", at=250,
                       proof={"tip": SHA3, "tip_on_origin": True}) if proved
        else q.settle_op(k, E[k], {"session": "sess-run"}, "ended", None, "vendor clean", "clean", at=250))
    ok(q.shown_built(E[k]) and q.built_park(E[k]) == proved, "  %s: shown as built, a built park only where proved" % out)
    _by = (E[k]["park"].get("by") or E[k].get("ran_on") or "laptop")
    ok(q.land_put_due(E[k], _by, 250 + q.LAND_PARK_BOUND + 10, q.LAND_PARK_BOUND) == proved
       and (proved or "the lander leaves its landing to a person" in " ".join(q.park_bits(E[k]["park"], E[k]))),
       "  %s: past the bound %s (D4-C: a vendor's end is the builder row's park)"
       % (out, "the lander puts it" if proved else "the lander leaves it to a person"))
    _b0 = q.park_bits(E[k]["park"], E[k])[0]
    ok(_b0.startswith("built") and _b0.count("takes it") == 1,
       "  %s: listed as built, its taker said once (the landing's review, 2026-12-13: %r)" % (out, _b0))
    r = run(E, {"op": "put", "key": k, "entry": ljob("a2", id="a2-r"), "replace": True, q.PERSON_REPLACE: True, "queued_op_at": 200})
    ok(r[0] is False and "after this put was written" in r[1] and E[k].get("park"),
       "  a person's --replace written before %s never takes the park it did not see (%s)" % (out, r))
    r = run(E, {"op": "put", "key": k, "entry": ljob("a2", id="a2-b"), "replace": True, "queued_op_at": 1000})
    ok(r[0] is False and r[1].startswith(q.BUILT_BUSY if proved else "busy parked"),
       "  a replace with no person's mark (the resume road's own) never reruns it (%s)" % (r,))
    r = run(E, {"op": "put", "key": k, "entry": ljob("a2", id="a2-p"), "replace": True, q.PERSON_REPLACE: True, "queued_op_at": 1000})
    ok(r[0] is True and E[k]["state"] == "queued" and not E[k].get("park") and not q.step_counted(E[k]),
       "  a person's --replace written after it takes the park, its budget started again (%s)" % (r,))
# early-redesign S11: a split whose origin answered neither of dispatch's reads ends by its record alone, and the hand-over
# sent once origin answers takes that park; parked `unproved`, as a clean build is, it would be refused
# (its first attempt's end is relayed_end's `ended`; a retried entry's is `vendor clean`)
for code, op in (("ended", None), ("vendor clean", ("ended", None)), ("unproved", ("failed", "unfinished"))):
    E, k = lrun("a3")
    run(E, q.settle_op(k, E[k], {"session": "sess-run"}, *op, code, "its end", at=250,
                       park={"reason": "its end", "cls": "unfinished"} if code == "unproved" else None) if op
        else q.relayed_end(k, E[k], {"session": "sess-run"}, None, "/src/shop", "laptop", "s:" + k, at=250))
    r = run(E, {"op": "put", "key": k, "entry": ljob("a3", id="a3-fin", kind=q.FINISH, tip=SHA3, needs=["finish-queue", "keep"],
                                                     finish={"by": "handed", "rule": "C"}, unattended=True)})
    ok(r[0] == (code != "unproved") and (r[0] or r[1].startswith("busy parked")),
       "  an unattended landing's put over a build ended %s: %s" % (code, r))
# the landing review (2026-12-15): the lander never puts what the hand-over judge refused, nor a retired host's park
E, k = lrun("a4")
run(E, q.settle_op(k, E[k], {"session": "sess-run"}, "built", None, "built", "built", at=250,
                   proof={"tip": SHA3, "tip_on_origin": True}))
_by = (E[k]["park"].get("by") or E[k].get("ran_on") or "laptop")
_late = 250 + q.LAND_PARK_BOUND + 10
ok(q.land_put_due(E[k], _by, _late, q.LAND_PARK_BOUND), "  a proved build's land park: past the bound the lander puts it")
E[k]["park"] = dict(E[k]["park"], code="launch-declined", reason="its last reply contains a ⚠ stop")
ok(q.shown_built(E[k]) and not q.land_put_due(E[k], _by, _late, q.LAND_PARK_BOUND)
   and "its hand-over declined it" in q.land_put_word(E[k]),
   "  a launch-declined built park stays shown as built, never put: a person lands it (%s)" % q.land_put_word(E[k]))
E[k]["park"] = dict(E[k]["park"], code="land", by=_by)
q._RETIRED["v"] = {_by.lower()}
ok(not q.land_put_due(E[k], _by, _late, q.LAND_PARK_BOUND) and "is retired: a person lands it" in q.land_put_word(E[k]),
   "  a retired host's built park is never promised a put (%s)" % q.land_put_word(E[k]))
# S5's review (verify-2, item 3): the host is the park's `by`, else where it ran; a `-` park that ran on a retired host,
# and one that names no host at all, are orphans (land_orphan) as the sweep's card reads them
E[k]["park"] = dict(E[k]["park"], by="-")
E[k]["ran_on"] = _by
ok(q.land_orphan(E[k]) and "is retired: a person lands it" in q.land_put_word(E[k]),
   "  a `-` park whose run's host is retired is an orphan (%s)" % q.land_put_word(E[k]))
q._RETIRED.pop("v", None)
q._RETIRED["v"] = set()
E[k].pop("ran_on", None)
ok(q.land_orphan(E[k]) and not q.land_put_due(E[k], _by, _late, q.LAND_PARK_BOUND)
   and "no host holds its park: a person lands it" in q.land_put_word(E[k]),
   "  a `-` park with no host it ran on is an orphan too, never promised a put (%s)" % q.land_put_word(E[k]))
q._RETIRED.pop("v", None)
E, k = lrun("a3")
run(E, q.end_op(k, E[k], {"session": "sess-run"}, at=250))
# the fix round's review: an end that proved nothing (a person's --end, no outcome word) is unfinished work, never built
ok(E[k]["park"]["reason"] == q.LAND_ENDED and not q.shown_built(E[k]) and q.park_bits(E[k]["park"], E[k])[0].startswith("parked: "),
   "  an end that proved nothing is a park, listed as one (%s)" % (E[k]["park"],))
_filed = []
with patch.object(q, "card", side_effect=lambda *a, **kw: _filed.append(a)):
    q.park_card(type("S", (), {"name": "fleet", "offline": True})(), k, E[k], "laptop", q.LAND_ENDED, 250)   # S10: no committed read
ok(len(_filed) == 1, "  and its card is filed (%s)" % _filed)
r = run(E, {"op": "put", "key": k, "entry": ljob("a3", id="a3-r"), "replace": True, q.PERSON_REPLACE: True, "queued_op_at": 1000})
ok(r[0] is False and r[1].startswith("busy parked"), "  --replace clears no such park: a person's --person does (%s)" % (r,))
# the build review: an owner's answer wakes built work on both of its roads, as on main (they disagreed)
for code in q.LAND_PARKS:
    for road in ("resume", "answer"):
        E, k = lrun("ans")
        # a proved build parked with this code (round 2's review: an unproved end never reached the exemption tested)
        run(E, q.settle_op(k, E[k], {"session": "sess-run"}, "built", None, code, "built", at=250,
                           proof={"tip": SHA3, "tip_on_origin": True}))
        ok(q.built_park(E[k]) and q.shown_built(E[k]) and E[k]["park"]["code"] == code,
           "  (%s: a built park, shown as built, before the %s road: %s)" % (code, road, E[k].get("park")))
        if road == "resume":
            r = run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "ans-copy", "from": "laptop"})
        else:
            r = run(E, {"op": "put", "key": k, "entry": ljob("ans", id="ans-copy"), "answer": True, "wake": "landed",
                        "queued_op_at": 1000})
        ok(r[0] is True and E[k]["state"] == "queued" and not E[k].get("park"),
           "  an owner's answer over built work (%s) wakes it on the %s road (%s)" % (code, road, r))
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
_cr_logbook = q.common.config_read
for kind_ in q.LOGBOOK_CARDS:
    ask_, evs_ = _Ask(), []
    with patch.object(q.common, "config_read", side_effect=lambda k_, _r=_cr_logbook: (["o/logbook"], None) if k_ == "helm/logbook-repo" else _r(k_)), \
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
with patch.object(q.landed_mod(), "origin_tip", return_value=""), patch.object(q.landed_mod(), "live_tip", return_value=""), \
        patch.object(q, "no_origin", return_value=False):
    got = q.park_spent(pk, "laptop")
q._RETIRED.pop("v", None)
ok(got == ("superseded", "origin's branch is gone"), "  one a retired host names is any host's: proved once origin's branch is gone (%s)" % (got,))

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
print("  a vendor cap follows its build-review park, never an un-wakeable person park")
E, k = lrun("vcp", args=["--harness", "codex"])
nxt = ljob("vcp", id="vcp-next", by="sess-run", args=[], put_at=245)
run(E, {"op": "put", "key": k, "entry": nxt})
rec = {"mode": "vendor", "outcome": "cap", "turns": 3, "session": "sess-run", "ended": 260,
       "end_reason": "build-review round cap", "tip": SHA3,
       "cap_park": {"road": "fix-round", "line": "the next step waits for a run to end", "at": 250,
                    "ended": 240, "session": "sess-run"}}
with patch.object(q, "free_fields", return_value={"prefer": "buildbox", "freed_at": 260}):
    op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
r = run(E, op)
ok(op["outcome"] == "ended" and r == (True, "queued") and E[k]["id"] == "vcp-next" and E[k]["step"] == 2,
   "a cap's dispatched fix round settles ended and takes its recorded next (%s)" % (r,))
ok(E[k]["history"][-1]["outcome"] == "ended" and E[k]["history"][-1]["cls"] is None
   and E[k]["prefer"] == "buildbox" and not E[k].get("park"),
   "  no failure spent or person park, and the next takes free_fields")
for label, put_at, by, receipt in (
        ("early", 230, "sess-run", rec["cap_park"]),
        ("late", 255, "sess-run", rec["cap_park"]),
        ("foreign-put", 245, "other", rec["cap_park"]),
        ("foreign-receipt", 245, "sess-run", dict(rec["cap_park"], session="other")),
        ("old-receipt", 245, "sess-run", {"road": "fix-round", "at": 250})):
    E, k = lrun("vcp-" + label, args=["--harness", "codex"])
    nxt = ljob("vcp-" + label, id="unrelated-next", by="sess-run", put_at=put_at)
    ok(run(E, {"op": "put", "key": k, "entry": nxt}) == (True, "next recorded"),
       "  vendor %s: the earlier next put is recorded" % label)
    E[k]["next"]["by"] = by
    with patch.object(q, "free_fields", return_value={"running_on": None}):
        op = q.vendor_end_op(k, E[k], dict(rec, cap_park=receipt), REPO, "laptop", "fleet:" + k)
    r = run(E, op)
    ok(r == (True, "parked") and E[k]["next"]["id"] == "unrelated-next" and E[k]["step"] == 1
       and not E[k]["park"].get("wake") and "its recorded next is not park's fix round" in E[k]["park"]["reason"],
       "  vendor %s: an unrecorded park put never releases an unrelated next (%s)" % (label, r))
E, k = lrun("vca", args=["--harness", "agy"])
rec = dict(rec, cap_park={"road": "ask", "line": "RELAYED TO the skipper — D1", "at": 250})
op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
r = run(E, op)
ok(r == (True, "parked") and E[k]["park"]["wake"] == "answer" and E[k]["park"]["at"] == 260
   and E[k]["outcome"] == "cap" and E[k]["history"][-1]["cls"] is None,
   "a relayed cap question parks for its answer, preserving the vendor cap and end time (%s)" % (r,))
ok(q.vendor_said(op, r[1]) == rec["cap_park"]["line"], "  the next move says the relay, never dispatch --person")
ok("--harness" not in (E[k].get("args") or []) and not q.vendor_road(E[k]),
   "  the parked question is on the Claude road: only a Claude run acts on a Cap park answer")
ok(run(E, {"op": "resume", "key": k, "repo": REPO, "branch": E[k]["branch"], "copy_id": "vca-answer",
           "from": "buildbox", "at": 500}) == (True, "queued"), "  the answer really wakes the cap's parked job")
E, k = lrun("vca-coin", args=["--harness", "codex"], env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"})
op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
E["other"] = {"id": "other", "state": "queued"}
with patch.object(q, "coin_mod", side_effect=RuntimeError("coin unread")):
    batch, _ = q.apply_changes(E, [op, {"op": "set", "key": "other", "fields": {"seen_at": 500}}])
ok(batch == [(True, "parked"), (True, "set")] and E["other"]["seen_at"] == 500
   and E[k]["park"]["wake"] == "answer" and q.vendor_road(E[k])
   and E[k]["history"][-1]["outcome"] == "cap",
   "  a failed coin read retains the vendor answer park and commits the unrelated batched op")
ok(any(ev.get("key") == k and "coin unread" in ev.get("why", "") for ev in events("cap-park-claude-failed")),
   "  the failed turn to Claude is named in an event")
for st in ("claimed", "waiting"):
    # the claim's started word lost: the cap's question still parks for its answer (the landing review: an
    # `asked` settle is refused "no run" off a running entry, and the sweep re-issued it every pass)
    E, k = lrun("vcs", state=st, args=["--harness", "codex"])
    op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
    r = run(E, op)
    ok(r == (True, "parked") and E[k]["park"]["wake"] == "answer" and E[k]["outcome"] == "cap",
       "  a %s entry's cap question parks for its answer (%s)" % (st, r))
for outcome in ("cap", "held"):
    E, k = lrun("vcu", args=["--harness", "codex"])
    old = dict(rec, outcome=outcome)
    if outcome == "cap":
        old.pop("cap_park")
    op = q.vendor_end_op(k, E[k], old, REPO, "laptop", "fleet:" + k)
    r = run(E, op)
    ok(r == (True, "parked") and not E[k]["park"].get("wake"),
       "  %s without its own cap park keeps the existing person hold" % outcome)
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
hq._got = ([dict(ljob("ph"), state="parked", branch=br, park={"code": "ci", "reason": "pending", "wake": "ci"})], [], None)
ok((hq.why(REPO, br) or "").startswith("its job waits on its wake `ci`")
   and (hq.why(REPO, br, put_holds=True) or "").startswith("its job is parked"),
   "  park-prevention S2: a `ci` park reads as waiting on its sweep's wake (helm queues it, no S1); a plain put is still held")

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

print("queue-no-eat S4 and S3 leftovers (docs/queue-no-eat-2026-11-16.md)")


def s4_ledger_hosts(t=10000):
    for h in ("laptop", "buildbox"):
        rf = T / ("s4-host-%s.json" % h)
        rf.write_text(json.dumps({"host": h, "protocol": q.LEDGER_PROTOCOL, "at": t,
                                  "load": {}, "mem": {}, "limits": {},
                                  "headroom": {"room": True}, "slots": {"busy": 0, "cap": 3}, "runs": []}))
        rc, _, err = cli("hosts", "put", "--file", str(rf), "--refresh", host=h, at=t)
        assert rc == 0, err


def s4_claim(topic, *extra, host="laptop", at=10000, **env):
    rc, out, err = enqueue(topic, *extra, "--claim", host=host, at=at, **env)
    assert rc == 0, (rc, out, err)
    e = entry(topic)
    assert e and e.get("state") == "claimed", e
    return e


def s4_start(topic, *extra, host="laptop", at=10000, sid="s-s4"):
    e = s4_claim(topic, *extra, host=host, at=at)
    rc, out, err = cli("started", "fleet:repo--" + topic, "--label", e["job"], "--session", sid,
                       "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]), *CTX, host=host, at=at + 10)
    assert rc == 0, (rc, out, err)
    return entry(topic), e["job"]


# 1. end_claim & CLI failed/ended across all 6 classes, implicit phrases, pre-start FINISH
reset()
s4_ledger_hosts(10000)

e = s4_claim("s4wait", at=10000)
rc, _, err = cli("failed", "fleet:repo--s4wait", "--label", e["job"], "--cls", "wait", "--code", "after-unlanded",
                 "--wait-s", "600", "--why", "waiting for predecessor", *CTX, host="laptop", at=10050)
w = entry("s4wait")
ok(rc == 0 and w["state"] == "queued" and w.get("not_before") == 10650 and not q.step_counted(w),
   "S4 end_claim wait: queued until backoff without spending budget (%s)" % (w,))

e = s4_claim("s4host", at=10000)
rc, _, err = cli("failed", "fleet:repo--s4host", "--label", e["job"], "--cls", "host", "--code", "worktree",
                 "--why", "invalid worktree", *CTX, host="laptop", at=10050)
h = entry("s4host")
ok(rc == 0 and h["state"] == "queued" and (h.get("refused_until") or {}).get("laptop") == 10050 + q.SKIP
   and h["history"][-1]["cls"] == "host",
   "S4 end_claim host: skips host for SKIP and records host class (%s)" % (h,))

e = s4_claim("s4hostcode", "--pin", "laptop", at=10000)
rc, _, err = cli("refused", "fleet:repo--s4hostcode", "--label", e["job"], "--host-failure",
                 "--cls", "host", "--code", "worktree", "--why", "invalid worktree", *CTX, host="laptop", at=10050)
hc = entry("s4hostcode")
ok(rc == 0 and hc["state"] == "queued" and hc["history"][-1]["cls"] == "host"
   and hc["history"][-1]["code"] == "worktree" and len(q.step_counted(hc)) == 1,
   "S4 refused at the old host cap: preserves the explicit failure code and counts one end (%s)" % (hc,))

e = s4_claim("s4arm", at=10000)
rc, _, err = cli("failed", "fleet:repo--s4arm", "--label", e["job"], "--cls", "arm", "--code", "no-login",
                 "--why", "no account", *CTX, host="laptop", at=10050)
a = entry("s4arm")
ok(rc == 0 and a["history"][-1]["cls"] == "arm" and a["history"][-1].get("code") == "no-login",
   "S4 end_claim arm: records arm class and code (%s)" % (a,))

e = s4_claim("s4job", at=10000)
rc, _, err = cli("failed", "fleet:repo--s4job", "--label", e["job"], "--cls", "job", "--code", "no-brief",
                 "--why", "missing brief", *CTX, host="laptop", at=10050)
jb = entry("s4job")
ok(rc == 0 and jb["state"] == "parked" and (jb.get("park") or {}).get("cls") == "job"
   and (jb.get("park") or {}).get("code") == "no-brief",
   "S4 end_claim job: parked immediately (%s)" % (jb,))

for code in ("waiting", "cut", "cap-review"):
    tp = "s4u-" + code
    e, _ = s4_start(tp, host="laptop", at=10000, sid="s-" + tp)
    rc, _, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-" + tp,
                     "--outcome", "failed", "--cls", "unfinished", "--code", code, "--why", code + " stop",
                     "--park", *CTX, host="laptop", at=10050)
    u = entry(tp)
    if code == "cut":
        ok(rc == 0 and u["state"] == "queued" and u.get("continue") and u["history"][-1]["cls"] == "unfinished",
           "S4 older cut with --park: retries within its unfinished budget (%s)" % (u,))
    elif code == "waiting":
        ok(rc == 0 and u["state"] == "parked" and u["park"]["code"] == "ask" and u["park"]["wake"] == "answer"
           and not q.step_counted(u), "S4 older waiting with --park: an answer wakes it, no retry budget spent (%s)" % (u,))
    else:
        ok(rc == 0 and u["state"] == "parked" and u["park"]["cls"] == "unfinished" and u["park"]["code"] == code,
           "S4 unfinished %s: parked with unfinished class (%s)" % (code, u))
ok(sum(1 for ev in events("card") if ev.get("card") == "queue-parked" and str(ev.get("branch") or "").startswith("claude/laptop/2026-11-14-s4u-")) == 2,
   "  filing R18 queue-parked cards for the answer and review stops")

print("  issue 1277: a Claude build's cap takes the fix round build-review park recorded as its next")


def cap_end(tp, receipt, put_at=10020, next_put=True):
    """TP's Claude build ends at its review cap, as dispatch's supervisor says it, after its run put a --next at PUT_AT
    (park's fix round) and build-review's park left RECEIPT (a dict, raw text, or None for no --cap-park)."""
    sid = "s-" + tp
    e, _ = s4_start(tp, host="laptop", at=10000, sid=sid)
    if next_put:
        rc_n, out_n, _ = enqueue(tp, "--by", sid, "--arg=--note", "--arg=fix round 1", host="laptop", at=put_at)
        assert rc_n == 0 and "next recorded" in out_n, (rc_n, out_n)
    extra = [] if receipt is None else ["--cap-park", receipt if isinstance(receipt, str) else json.dumps(receipt)]
    rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", sid,
                       "--outcome", "failed", "--cls", "unfinished", "--code", "cap-review",
                       "--why", "its review loop ended cap", "--park", *extra, *CTX, host="laptop", at=10050)
    return rc, out, err, entry(tp)


def fix_receipt(tp, **kw):
    return dict({"road": "fix-round", "at": 10025, "ended": 10015, "session": "s-" + tp}, **kw)


rc, out, err, cp = cap_end("s4cp-take", fix_receipt("s4cp-take"))
last = (cp.get("history") or [{}])[-1]
ok(rc == 0 and "settled: next-taken" in out and cp["state"] == "queued" and cp.get("step") == 2
   and "--note" in (cp.get("args") or []) and not cp.get("park") and not cp.get("next"),
   "a Claude cap whose park put fix round 1 as next: the settle frees it, queued as step 2, never parked (%s %s)" % (out, cp))
ok(last.get("outcome") == "ended" and last.get("cls") is None and last.get("code") == "cap fix-round"
   and cp.get("kind") != q.FINISH and not cp.get("tip") and not cp.get("proof"),
   "  the end is no failure spent and no build: no tip, no proof, no landing (%s)" % (last,))
ok(not any(ev.get("card") == "queue-parked" and str(ev.get("branch") or "").endswith("s4cp-take")
           for ev in events("card")), "  no queue-parked card: nothing waits on a person (no S6 stall)")

for tp, receipt, kw, why in (
        ("s4cp-none", None, {}, "no --cap-park (an older supervisor)"),
        ("s4cp-ask", fix_receipt("s4cp-ask", road="ask"), {}, "park asked (its fix rounds spent)"),
        ("s4cp-early", fix_receipt("s4cp-early", ended=10030, at=10040), {}, "a --next put before the loop's cap end"),
        ("s4cp-late", fix_receipt("s4cp-late", at=10018), {}, "a --next put after park's record"),
        ("s4cp-sess", fix_receipt("s4cp-sess", session="s-other"), {}, "another session's receipt"),
        ("s4cp-bad", "{not json", {}, "a receipt that does not read"),
        ("s4cp-noend", fix_receipt("s4cp-noend", ended=None), {}, "a receipt with no cap end"),
        ("s4cp-nonext", fix_receipt("s4cp-nonext"), {"next_put": False}, "no recorded next")):
    rc, out, err, cp = cap_end(tp, receipt, **kw)
    ok(rc == 0 and cp["state"] == "parked" and cp["park"]["cls"] == "unfinished" and cp["park"]["code"] == "cap-review"
       and cp.get("step", 1) == 1 and "settled: next-taken" not in out,
       "  %s: the cap still parks for a person (%s)" % (why, cp.get("park")))
    if tp == "s4cp-nonext":
        ok("not recorded as this entry's next" in cp["park"]["reason"],
           "  a fix round park counted with no recorded next says so on the park (%s)" % (cp["park"]["reason"],))
    elif tp in ("s4cp-early", "s4cp-late", "s4cp-sess"):
        ok("its recorded next is not park's fix round" in cp["park"]["reason"],
           "  a recorded next park did not write is named so on the park (%s)" % (cp["park"]["reason"],))
# the taken entry stays claimed as step 2, and every host here counts one machine's runs: cancel it, or it fills
# buildbox's cap of 3 before the unknown case below claims (S7's merge of main)
cli("cancel", "fleet:repo--s4cp-take", *CTX, at=10060)

e = s4_claim("s4unk", host="buildbox", at=10000)
rc, _, err = cli("failed", "fleet:repo--s4unk", "--label", e["job"], "--cls", "unknown", "--code", "crash",
                 "--why", "unexpected failure", *CTX, host="buildbox", at=10050)
uk = entry("s4unk")
ok(rc == 0 and uk["history"][-1]["cls"] == "unknown", "S4 end_claim unknown: records unknown class (%s)" % (uk,))

e = s4_claim("s4rfg", at=10000)
cli("failed", "fleet:repo--s4rfg", "--label", e["job"], "--why", "refused for good, cannot build",
    *CTX, host="laptop", at=10050)
rfg = entry("s4rfg")
ok(rfg["state"] == "parked" and (rfg.get("park") or {}).get("cls") == "job",
   "S3 leftover: refused for good implicit phrase settles as job (%s)" % (rfg,))

e = s4_claim("s4going", at=10000)
cli("failed", "fleet:repo--s4going", "--label", e["job"], "--why", "other run is still going after 120 min",
    *CTX, host="laptop", at=10050)
going = entry("s4going")
ok(going["state"] == "queued" and going["history"][-1]["cls"] == "wait",
   "S4 implicit phrase 'is still going after ': settles as wait (%s)" % (going,))

s4_fr = T / "s4-finish-ready"
s4_fr.mkdir(exist_ok=True)
s4_lctl = s4_fr / "launchctl"
s4_lctl.write_text('#!/bin/sh\n[ "$1" = print ] || exit 64\nexit 0\n')
s4_lctl.chmod(0o755)
s4_wl = s4_fr / "wordlist.txt"
s4_wl.write_text("zz-fixture-word\n")
(T / "home" / ".claude" / "skills" / "finish").mkdir(parents=True, exist_ok=True)
(T / "home" / ".claude" / "skills" / "finish" / "SKILL.md").write_text("")
s4_af = T / "s4-afstate"
s4_af.mkdir(exist_ok=True)
(s4_af / "armed").write_text('{"by": "t", "ts": 1}\n')
s4_fenv = {"WHARF_RUNS_LAUNCHCTL": str(s4_lctl), "HELLOWORLD_WORDLIST": str(s4_wl), "AUTOFINISH_STATE_DIR": str(s4_af)}

fin_json = json.dumps({"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True, "hold": False, "merge": False})
e = s4_claim("s4fpre", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
rc, _, err = cli("failed", "fleet:repo--s4fpre", "--label", e["job"], "--cls", "wait", "--code", "headroom",
                 "--why", "full", *CTX, host="laptop", at=10050, **s4_fenv)
fp = entry("s4fpre")
ok(rc == 0 and fp["state"] == "queued" and fp.get("kind") == q.FINISH and fp["state"] != "ended",
   "S4 pre-start FINISH fail settles cleanly without ended tombstone (%s)" % (fp,))

for replacing in (False, True):
    reset()
    s4_ledger_hosts(10000)
    topic = "s4livewait" + ("rep" if replacing else "")
    e = s4_claim(topic, host="laptop", at=10000)
    previous = record_of(e, pid=os.getpid())
    prior = json.loads(previous.read_text())
    prior.update(started=9000, session="previous-run")
    prior.pop("queue"); prior.pop("queue_job")
    previous.write_text(json.dumps(prior))
    rc, _, err = cli("waiting", "fleet:" + e["key"], "--label", e["job"], *CTX, at=10010)
    assert rc == 0, err
    if replacing:
        rc, _, err = enqueue(topic, "--replace", "--by", "replacement", at=10020,
                             REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="")
        assert rc == 0, err
    rc, _, err = cli("failed", "fleet:" + e["key"], "--label", e["job"], "--cls", "wait",
                     "--code", "prev-running", "--wait-s", "600", *CTX, at=10050)
    held = entry(topic)
    ok(rc == 0 and held["state"] == "queued" and held.get("running_on") == "laptop"
       and not q.step_counted(held) and (not replacing or held.get("by") == "replacement"),
       "S4 previous run still live: wait preserves its branch hold, replacement=%s" % replacing)
    rc, _, err = cli("claim", *CTX, host="buildbox", at=10651)
    ok(rc == 0 and entry(topic)["state"] == "queued",
       "  a peer cannot claim beside the earlier run after the wait, replacement=%s" % replacing)
    own(previous).unlink()
    rc, _, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "previous-run",
                     *CTX, host="laptop", at=10652)
    ok(rc == 0 and not entry(topic).get("running_on"),
       "  the earlier run's own end releases its branch hold, replacement=%s" % replacing)
    rc, _, err = cli("claim", *CTX, host="buildbox", at=10653)
    ok(rc == 0 and entry(topic)["state"] == "claimed" and entry(topic).get("claimed_by") == "buildbox",
       "  a peer can claim once the earlier run ended, replacement=%s" % replacing)

# 2. cmd_ended: built without proof refused; built + finish-spec atomic FINISH; pinned vs unpinned; next beats FINISH
reset()
s4_ledger_hosts(10000)

e, _ = s4_start("s4np", host="laptop", at=10000, sid="s-np")
rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-np",
                   "--outcome", "built", *CTX, host="laptop", at=10050)
ok(rc == 0 and (entry("s4np") or {}).get("state") == "running"
   and (events("ended") or [{}])[-1].get("result") == "no proof",
   "S4 ended built without proof: refused cleanly (%s)" % ((events("ended") or [{}])[-1],))

spec_f = T / "s4-spec.json"
spec_f.write_text(json.dumps({
    "tip": SHA3, "origin_has_tip": True,
    "finish": {"by": "yolo", "rule": "M", "from": "buildbox", "origin_has_tip": True, "hold": False, "merge": False},
    "meta": {"test": 1},
}))
# The autofinish spec omits priority unless its caller explicitly authorizes an override.
for priority in (None, "high", "force"):
    E, k = lrun("force-af-" + str(priority), priority="force", rank=q.RANKS["force"])
    spec = json.loads(spec_f.read_text())
    meta = {"prefer": "laptop", "unattended": True, "waiter": ""}
    if priority:
        meta["priority"] = priority
    op = q.settle_op(k, E[k], q.claim_condition(E[k]), "built", None, "built", "completed build",
                     finish=spec["finish"], finish_meta=meta, proof={"tip": SHA3, "tip_on_origin": True})
    result = run(E, op)
    f = E[k]
    # priority-carry (the owner, 2026-12-19: force transfers): with no override the force build's landing carries
    # its rank as force, and force's slot over the cap is the only place it differs.
    expected = priority or "force"
    with patch.object(q, "rc_mod", return_value=SimpleNamespace(shared_cap=lambda n: n, builder_refusal=lambda: None)):
        cap = q.cap_for(3, f["priority"], kind=f.get("kind"))
    ok(result == (True, "queued") and f.get("kind") == q.FINISH and f.get("priority") == expected
       and f.get("rank") == q.RANKS[expected] and cap == (4 if expected == "force" else 3)
       and (f.get(q.CARRIED) == "build") == (priority is None),
       "S4 autofinish force build: finish priority %s, its cap (%s, %s)" % (expected, result, f))
e, _ = s4_start("s4unpin", host="buildbox", at=10000, sid="s-unpin")
rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-unpin",
                   "--outcome", "built", "--tip", SHA3, "--tip-on-origin", "--finish-spec", str(spec_f),
                   *CTX, host="buildbox", at=10050)
fu = entry("s4unpin")
ok(rc == 0 and "settled: finish-queued" in out and fu["state"] == "queued" and fu.get("kind") == q.FINISH
   and fu.get("prefer") == "buildbox" and not fu.get("host") and isinstance(fu.get("freed_at"), int),
   "S3/S4 built + finish-spec (unpinned): atomic FINISH prefers ran_on and stamps freed_at (%s)" % (fu,))

e, _ = s4_start("s4pin", "--pin", "buildbox", "--why", "local device", host="buildbox", at=10000, sid="s-pin")
rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-pin",
                   "--outcome", "built", "--tip", SHA3, "--tip-on-origin", "--finish-spec", str(spec_f),
                   *CTX, host="buildbox", at=10050)
fpi = entry("s4pin")
ok(rc == 0 and fpi.get("host") == "buildbox" and fpi.get("pin_kind") == "typed",
   "S4 built + finish-spec (pinned): preserves typed host pin (%s)" % (fpi,))

e, _ = s4_start("s4nxt", host="buildbox", at=10000, sid="s-nxt")
rc_n, out_n, err_n = enqueue("s4nxt", "--by", "s-nxt", "--arg=--note", "--arg=step 2", host="buildbox", at=10020)
ok(rc_n == 0 and "next recorded" in out_n, "S4 holder --next recorded on running entry (%s)" % (out_n,))
rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-nxt",
                   "--outcome", "built", "--tip", SHA3, "--tip-on-origin", "--finish-spec", str(spec_f),
                   *CTX, host="buildbox", at=10050)
fn = entry("s4nxt")
ok(rc == 0 and "settled: next-taken" in out and fn["state"] == "queued" and fn.get("step") == 2
   and fn.get("kind") != q.FINISH and "--note" in (fn.get("args") or []),
   "S4 built with both holder --next and finish-spec: --next wins cleanly (%s)" % (fn,))

# 3. S3 leftovers: mine replaces, LAND_PARK_BOUND, ended record in sweep, park_spent, outbox non-dict, stale, branch_elsewhere
reset()
s4_ledger_hosts(10000)

e = s4_claim("s4rep", "--by", "s-old", host="laptop", at=10000)
# attach replace (both person --replace and answer replace copy paths) via put
rc_r, _, err_r = enqueue("s4rep", "--by", "s-new", "--replace", "--arg=--note", "--arg=replaced step", host="laptop", at=10020,
                        REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="")
ok(rc_r == 0 and bool((entry("s4rep") or {}).get("replace")), "S3 leftover: --replace on claimed entry stores replace dict")
rc_m, out_m, err_m = cli("mine", "fleet:repo--s4rep", "--label", e["job"], "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]), *CTX, host="laptop", at=10030)
rep_e = entry("s4rep")
ok(rc_m == 3 and rep_e["state"] == "queued" and rep_e.get("by") == "s-new" and "replace" not in rep_e,
   "S3 leftover cmd_mine: refuses replaced claim (exit 3), settles wait/replaced and promotes replacement (%s)" % (rep_e,))
ok(not list(q.claims_dir().glob("*.json")) if q.claims_dir().is_dir() else True,
   "  unreserving its claim slot")

for waiting in (False, True):
    reset()
    s4_ledger_hosts(10000)
    topic = "s4ownlive" + ("wait" if waiting else "claim")
    e = s4_claim(topic, host="laptop", at=10000)
    previous = record_of(e, pid=os.getpid())
    prior = json.loads(previous.read_text())
    prior.update(started=9000, session="previous-run")
    prior.pop("queue"); prior.pop("queue_job")
    previous.write_text(json.dumps(prior))
    if waiting:
        rc, _, err = cli("waiting", "fleet:" + e["key"], "--label", e["job"], *CTX, at=10010)
        assert rc == 0, err
    rc, _, err = enqueue(topic, "--replace", "--by", "replacement", at=10020,
                         REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="")
    assert rc == 0, err
    rc, _, err = cli("mine", "fleet:" + e["key"], "--label", e["job"], "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]), *CTX, at=10030)
    held = entry(topic)
    ok(rc == 3 and held["state"] == "queued" and held.get("running_on") == "laptop"
       and held.get("by") == "replacement" and not q.step_counted(held),
       "S4 mine replacement preserves earlier live run's host, waiting=%s" % waiting)
    rc, _, err = cli("claim", *CTX, host="buildbox", at=10651)
    ok(rc == 0 and entry(topic)["state"] == "queued",
       "  mine's replacement cannot start on a peer beside the earlier run, waiting=%s" % waiting)
    own(previous).unlink()
    rc, _, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "previous-run",
                     *CTX, host="laptop", at=10652)
    ok(rc == 0 and not entry(topic).get("running_on"),
       "  earlier run releases mine's replacement branch hold on its own end, waiting=%s" % waiting)
    rc, _, err = cli("claim", *CTX, host="buildbox", at=10653)
    ok(rc == 0 and entry(topic)["state"] == "claimed" and entry(topic).get("claimed_by") == "buildbox",
       "  mine's replacement becomes claimable by a peer after the earlier run ends, waiting=%s" % waiting)

subprocess.run(["git", "-C", REPO, "branch", "-f", "claude/laptop/2026-11-14-s4lp", "main"], check=True)
e, _ = s4_start("s4lp", host="laptop", at=10000, sid="s-lp")
cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-lp",
    "--outcome", "built", "--tip", SHA3, "--tip-on-origin", *CTX, host="laptop", at=10050)
cli("sweep", *CTX, host="laptop", at=10050 + q.LAND_PARK_BOUND - 10)
ok(not [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]],
   "S3 leftover LAND_PARK_BOUND: no queue-parked card before LAND_PARK_BOUND")
cli("sweep", *CTX, host="laptop", at=10050 + q.LAND_PARK_BOUND + 10)
lp_cards = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
lp = entry("s4lp")
ok(not lp_cards and lp["state"] == "parked" and lp["park"]["code"] == "land",
   "park-prevention S5: built work is never carded, past LAND_PARK_BOUND too, and stays parked `land` (%s)" % (lp_cards,))
# park-prevention S5 (D4-B, kept by D4-C): a build put over built work is told its landing takes it, a person's --person included;
# only --replace runs the build again
for more in ((), ("--person",)):
    rc, out, err = enqueue("s4lp", *more, host="laptop", at=10050 + q.LAND_PARK_BOUND + 20)
    res = json.loads(out.splitlines()[-1]).get("result") if out.strip() else None
    lp = entry("s4lp")
    ok(rc == 3 and str(res).startswith(q.BUILT_BUSY + " — ") and q.built_park_road(lp) in res and lp["state"] == "parked" and lp["park"]["code"] == "land",
       "park-prevention S5: a build put%s over built work exits 3, %r and its roads, and the park stays (%s %s)" % (
           " with --person" if more else "", q.BUILT_BUSY, res, err[-200:]))
listed = cli("list", *CTX, host="laptop")[1]
ok("built normal" in listed and "built (its landing takes it)" in listed and "parked:" not in listed,
   "park-prevention S5: dispatch --queue lists built work as built, its reason and its landing (%s)" % listed[:300])
js = [x for x in json.loads(cli("list", "--json", *CTX, host="laptop")[1])["entries"] if x.get("branch") == e["branch"]]
ok([x.get("shown_built") for x in js] == [True], "  its `list --json` row carries shown_built, which hosts and adoptlib read")
hj = json.loads(cli("health", "--json", *CTX, host="laptop")[1])["stores"]["fleet"]["jobs"]
ok(hj.get("built") == 1 and hj["parked"] == 0, "  health counts it as built, apart from parked (%s)" % hj)
rc, _, err = enqueue("s4lp", "--replace", "--by", "s-person", host="laptop", at=10050 + q.LAND_PARK_BOUND + 20,
                     SKIPPER_SCOPE="dock")
ok(rc == 2 and "an unattended caller is refused it" in err and entry("s4lp")["state"] == "parked",
   "  a skipper's scope is refused --replace over it, as --person is: exit 2, still parked (%s %s)" % (rc, err[-160:]))
rc, out, err = enqueue("s4lp", "--replace", "--by", "s-person", host="laptop", at=10050 + q.LAND_PARK_BOUND + 30)
lp = entry("s4lp")
ok(rc == 0 and lp["state"] == "queued" and not lp.get("park") and lp["job_id"] == e["job_id"]
   and not q.step_counted(lp),
   "  a person's --replace runs the build again: queued, the park gone, the same job, its budget started again (%s %s)"
   % (lp, err[-200:]))
rc, _, err = cli("cancel", "fleet:repo--s4lp", *CTX, at=10050 + q.LAND_PARK_BOUND + 40)
ok(rc == 0 and (entry("s4lp") or {}).get("state") in (None, "done"), "  (the replaced job cancelled again: %s)" % err[-200:])
subprocess.run(["git", "-C", REPO, "branch", "-D", "claude/laptop/2026-11-14-s4lp"], capture_output=True)

# park-prevention S5, D4-C (the owner, 2026-12-15): built work is shown as built for the bound, then the lander puts its
# landing itself on dispatch's hand-over road (`autofinish-run <worktree> --by handed --rule C`), every gate still run: a
# default build only, where the landing switch is on; a try a bound, LAND_PUT_TRIES at most, a refusal said on the entry
# and in the listing, never a card; a switch that is off spends no try and is said once. queue-root-cause S5: the bound
# is land-put-bound (a refused try waits land-park-bound), autofinish-run only judges (`--finish-spec`), and the entry
# becomes its landing in one fenced write. A stand-in stands for autofinish-run, its spec the default answer
LANDER = T / "lander-standin"
LANDER_ARGS = T / "lander.args"
LANDER_SPEC = T / "lander-spec.json"
SPEC = {"tip": SHA3, "origin_has_tip": True, "meta": {"host": "", "prefer": "laptop", "unattended": True},
        "finish": {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop"}}
LANDER_SPEC.write_text(json.dumps(SPEC) + "\n")
LANDER.write_text("#!/bin/sh\nprintf '%%s\\n' \"$*\" >> '%s'\nif [ -n \"${LANDER_SAYS:-}\" ]; then printf '%%s\\n' \"$LANDER_SAYS\"\n"
                  "else printf 'Fast-forward\\n'; cat \"${LANDER_SPEC:-%s}\"; fi\nexit \"${LANDER_RC:-0}\"\n" % (LANDER_ARGS, LANDER_SPEC))
LANDER.chmod(0o755)
AF_OPEN, AF_SHUT, AF_ARMED = T / "af-open", T / "af-shut", T / "af-armed"
for d in (AF_OPEN, AF_SHUT, AF_ARMED):
    d.mkdir(exist_ok=True)
(AF_OPEN / "landings").write_text('{"by": "test", "ts": 1}')
(AF_ARMED / "armed").write_text('{"by": "test", "ts": 1}')   # the sweep's switch alone: a handed finish's claim refuses
PLANS = T / "plans-d4c"   # helm's branch modes (`helm mode --branch`): a default build is what the lander puts
PLANS.mkdir(exist_ok=True)
lander_calls = lambda: LANDER_ARGS.read_text().splitlines() if LANDER_ARGS.exists() else []
calls_of = lambda wt: [c for c in lander_calls() if c.startswith("%s " % wt)]


def lander_sweep(at, gate=AF_OPEN, host="laptop", **env):
    return cli("sweep", *CTX, host=host, at=at, DISPATCH_QUEUE_LANDER=str(LANDER), AUTOFINISH_STATE_DIR=str(gate),
               PLANS_DIR=str(PLANS), **env)


CLEAN_REPLY = "Built and pushed.\n\n" + q.common.IDLE_PREFIX + "built; its landing is put past the bound"


def land_record(sid, reply, at=None, **fields):
    """The run record a build of session SID left on this host, its last answer REPLY (dispatch-rc's last_answer reads
    a record's own `last_answer` first): what the lander judges before a put (S5's review, verify-2 item 1)."""
    d = q.logdir() / "run-seed-runs"
    d.mkdir(parents=True, exist_ok=True)
    p = own(d / ("land-%s.json" % sid))
    p.write_text(json.dumps(dict({"session": sid, "started": (at or 1) - 40, "ended": at or 1, "end_reason": "idle",
                                  "last_answer": reply}, **fields)))
    return p


def built_for_lander(topic, at, mode="default", reply=CLEAN_REPLY):
    br = "claude/laptop/2026-11-14-" + topic
    wt = T / ("wt-" + topic)
    subprocess.run(["git", "-C", REPO, "branch", "-f", br, "main"], check=True)
    subprocess.run(["git", "-C", REPO, "worktree", "add", "-q", str(wt), br], check=True, capture_output=True)
    if mode:
        f = PLANS / "branch-modes.json"
        bm = json.loads(f.read_text()) if f.exists() else {}
        # keyed by the repo as helm keys it (a key-less entry only lowers a sent task's mode)
        bm[q.helm_lib().branch_key(br, str(q.repo_path(REPO)))] = {"mode": mode, "ts": 1}
        f.write_text(json.dumps(bm))
    s4_ledger_hosts(at)   # the hosts rows fresh at AT: a ledger job
    e, _ = s4_start(topic, host="laptop", at=at, sid="s-" + topic)
    cli("ended", "--repo", REPO, "--branch", br, "--session", "s-" + topic,
        "--outcome", "built", "--tip", SHA3, "--tip-on-origin", *CTX, host="laptop", at=at + 50)
    if reply is not None:
        land_record("s-" + topic, reply, at=at + 50)   # written after its end: the settle reads no extra record
    return br, wt, (Path(subprocess.run(["git", "-C", str(wt), "rev-parse", "--show-toplevel"], capture_output=True,
                                        text=True).stdout.strip()))


B5, P5 = q.LAND_PARK_BOUND, q.LAND_PUT_BOUND
PUT_ARGS = "%s --by handed --rule C --finish-spec"
ok(P5 == q.SWEEP == q.queue_limit("wharf-runs/land-put-bound"), "queue-root-cause S5: built work waits one pass for its put, by a live limit")
br5, wt5, top5 = built_for_lander("s5lc", 50000)
with patch.dict(os.environ, PLANS_DIR=str(PLANS)):
    ok(q.lander_declines(entry("s5lc")) is None, "park-prevention S5 (D4-C): (a default build the lander would put: "
       "the fixture's mode reads)")
ok({f: entry("s5lc")["park"].get(f) for f in ("cls", "code", "wake", "by")}
   == {"cls": "landing", "code": "land", "wake": "lander-put", "by": "laptop"} and entry("s5lc")["tip"] == SHA3,
   "queue-root-cause S5: a clean build's settle records its landing: no person's park, no wake `landed`, the proved tip kept (%s)"
   % entry("s5lc")["park"])
lander_sweep(50050 + P5 - 10, LANDER_RC="5", LANDER_SAYS="refused: a held slice")
ok(not lander_calls() and not (entry("s5lc") or {}).get("land_put") and q.shown_built(entry("s5lc")),
   "  built work before the bound is shown as built and no landing is put (%s)" % lander_calls())
listed = cli("list", *CTX, host="laptop")[1]
ok("past %dm the lander puts its landing itself, every gate still run" % (P5 // 60) in listed,
   "  the listing says when the lander puts it (%s)" % listed[:400])
lander_sweep(50050 + P5 + 10, LANDER_RC="5", LANDER_SAYS="refused: a held slice")
e5 = entry("s5lc")
lp5 = e5.get("land_put") or {}
ok(lander_calls() == [PUT_ARGS % top5],
   "  past the bound the lander puts its landing on the hand-over road, on its worktree (%s)" % lander_calls())
ok(lp5.get("n") == 1 and lp5.get("rc") == 5 and lp5.get("why") == "refused: a held slice"
   and lp5.get("by") == "laptop" and q.shown_built(e5) and e5["park"]["code"] == "land",
   "  a gate's refusal is said on the entry, the work still shown as built (%s)" % (lp5,))
ok(not [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == br5],
   "  and never carded")
listed = cli("list", *CTX, host="laptop")[1]
ok("the lander's put, try 1 of %d: refused: a held slice" % q.LAND_PUT_TRIES in listed,
   "  the listing says the refusal and its try (%s)" % listed[:400])
lander_sweep(50050 + P5 + B5 - q.SWEEP, LANDER_RC="5")
ok(len(lander_calls()) == 1, "  a later pass within land-park-bound of a refusal tries nothing more (%s)" % lander_calls())
for i in (1, 2, 3):
    lander_sweep(50050 + P5 + 10 + i * (B5 + 5), LANDER_RC="5")
lp5 = entry("s5lc").get("land_put") or {}
ok(len(lander_calls()) == q.LAND_PUT_TRIES and lp5.get("n") == q.LAND_PUT_TRIES,
   "  a try a bound, %d at most for one park (%s, %s)" % (q.LAND_PUT_TRIES, lander_calls(), lp5))
ok("its tries are spent: a person lands it" in q.land_put_word(entry("s5lc")),
   "  spent, the listing says a person lands it (%s)" % q.land_put_word(entry("s5lc")))
ok((entry("s5lc")["park"]["cls"], entry("s5lc")["park"]["wake"]) == ("person", "landed") and q.shown_built(entry("s5lc")),
   "  and so does its park, still shown as built (%s)" % entry("s5lc")["park"])
_wt5 = q.worktree_of(REPO, br5)
ok(_wt5 and Path(_wt5).resolve() == top5.resolve(), "  (the lander finds its worktree: %s)" % _wt5)

# S5's review (verify-2, item 1): a `no-handover` park's build was never judged by a hand-over judge, and the put's
# `--by handed` reads no reply, so the lander judges the build's last reply (its run record here) before it puts: a
# reply that stops for the owner, or one that does not read, declines with its reason (a try spent, said)
for reply, said in (("Built it.\n\n⚠ the token is missing: paste it first", "contains a ⚠ stop"),
                    ("Built.\n\n## Do this now\n\n```\nmake token\n```\n", "a Do-this-now step"),
                    ("Built.\n\n" + q.common.WAITING_PREFIX + "D1 in docs/x.md (the token)", "the WAITING line"),
                    ("Built. Shall I land it?", "asks (ends in ?)"),
                    (CLEAN_REPLY + "\n\nOne more thing: I'll also update the docs.", "followed by more work"),
                    ("Built.\n\n" + q.common.PENDING_PREFIX.split(" — ", 1)[0], "incomplete or followed by more work"),
                    ("", "its last reply does not read")):
    land_record("s-s5lc", reply, at=50050)
    with patch.dict(os.environ, PLANS_DIR=str(PLANS)):
        got = str(q.lander_declines(entry("s5lc")))
    ok(said in got and got.endswith(": the owner lands it"), "  a last reply that holds it declines its put: %r (%s)" % (said, got))
# bare-waiting-line (logbook #6401): a build no hand-over judged keeps its reply judgement even with a vendor `done` result
land_record("s-s5lc", "Built.\n\n" + q.common.PENDING_PREFIX.split(" — ", 1)[0], at=50050,
            mode="vendor", outcome="clean", result={"outcome": "done", "tip": "a" * 40})
with patch.dict(os.environ, PLANS_DIR=str(PLANS)):
    got = str(q.lander_declines(entry("s5lc")))
ok("incomplete or followed by more work" in got and got.endswith(": the owner lands it"),
   "  no-handover bare closing line still declines with typed done result (%s)" % got)
for reply in (CLEAN_REPLY, "Built.\n\n" + q.common.HANDOVER_LINE):
    land_record("s-s5lc", reply, at=50050)
    with patch.dict(os.environ, PLANS_DIR=str(PLANS)):
        ok(q.lander_declines(entry("s5lc")) is None,
           "  a clean end, or the hand-over line of a run gone, is put (%s)" % q.lander_declines(entry("s5lc")))
land_record("s-s5lc", CLEAN_REPLY, at=50050, end_reason="idle; " + q.rc_mod().API_ERROR_END)
with patch.dict(os.environ, PLANS_DIR=str(PLANS)):
    ok("half done" in str(q.lander_declines(entry("s5lc"))), "  a run whose last turn ended on an API error declines")
own(q.logdir() / "run-seed-runs" / "land-s-s5lc.json").unlink()
with patch.dict(os.environ, PLANS_DIR=str(PLANS)):
    ok("no run record of session" in str(q.lander_declines(entry("s5lc"))), "  no run record here: its reply does not read")
with patch.dict(os.environ, PLANS_DIR=str(PLANS)), patch.object(q, "af_mod", side_effect=SystemExit(2)):
    land_record("s-s5lc", CLEAN_REPLY, at=50050)
    ok(str(q.lander_declines(entry("s5lc"))).startswith("its last reply could not be judged (SystemExit)"),
       "  a judge that will not load holds it, never ends the sweep")
# on the sweep: a `no-handover` park whose build ended on a ⚠ is never put, its decline said on the entry
LANDER_ARGS.unlink(missing_ok=True)
br9, wt9, top9 = built_for_lander("s5lr", 55000, reply="Built.\n\n⚠ run the migration by hand first")
cli("ended", "--repo", REPO, "--branch", br9, "--session", "s-s5lr", "--launch-reason",
    "no hand-over: the landing switch was off at the build start", "--launch-code", "no-handover", *CTX, host="laptop", at=55060)
ok((entry("s5lr").get("park") or {}).get("code") == "no-handover" and q.shown_built(entry("s5lr")),
   "  (a no-handover built park: %s)" % (entry("s5lr").get("park"),))
ok(entry("s5lr")["park"]["wake"] == "lander-put", "  whose park names its lander's put too (%s)" % entry("s5lr")["park"])
lander_sweep(55060 + P5 + 10)
lp9 = entry("s5lr").get("land_put") or {}
ok(not calls_of(top9) and lp9.get("n") == 1 and "its last reply contains a" in str(lp9.get("why"))
   and q.shown_built(entry("s5lr")),
   "  a no-handover park ending on a ⚠: no put, a try spent, its reason said, still built (%s %s)" % (lander_calls(), lp9))
rc, _, err = cli("cancel", "fleet:repo--s5lr", *CTX, at=55060 + B5 + 20)
ok(rc == 0, "  (the held job cancelled: %s)" % err[-200:])
subprocess.run(["git", "-C", REPO, "worktree", "remove", "--force", str(wt9)], capture_output=True)
subprocess.run(["git", "-C", REPO, "branch", "-D", br9], capture_output=True)

# a mode the lander declines itself: ask, yolo, dnd, none and one that does not read spend a try, say why, put nothing
LANDER_ARGS.unlink(missing_ok=True)
br6, wt6, top6 = built_for_lander("s5lk", 60000, mode=None)
for mode, said_words in (("ask", "mode ask: the owner lands it"),
                         ("dnd", "a dnd branch lands by its mode's launch: the owner lands it"),
                         ("yolo", "a yolo branch lands by its mode's launch: the owner lands it"),
                         (None, "no sent task gives it a mode: the owner lands it")):
    with patch.dict(sys.modules, {"helmlib": SimpleNamespace(branch_mode=lambda b, r, m=mode: (m, "its plan"))}), \
            patch.object(q.common, "tool", return_value=B / "helmlib.py"):
        ok(q.lander_declines(entry("s5lk")) == said_words, "  mode %s: the lander declines (%s)" % (mode, said_words))
with patch.dict(sys.modules, {"helmlib": SimpleNamespace(branch_mode=lambda b, r: ("dnd", "its plan"))}), \
        patch.object(q.common, "tool", return_value=B / "helmlib.py"), \
        patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER), AUTOFINISH_STATE_DIR=str(AF_OPEN)), \
        patch.object(q, "primary_ff_in_session", return_value=False):
    said = q.land_put_step(fleet(), "repo--s5lk", entry("s5lk"), "laptop", 60050 + B5 + 10)
lp6 = entry("s5lk").get("land_put") or {}
ok(said == (None, "a dnd branch lands by its mode's launch: the owner lands it") and not lander_calls()
   and lp6.get("n") == 1 and lp6.get("rc") is None and q.shown_built(entry("s5lk")),
   "  a dnd branch: a try spent, its decline said, nothing put (dnd's slice is its own launch's), still built (%s %s)"
   % (said, lp6))
with patch.dict(sys.modules, {"helmlib": SimpleNamespace(branch_mode=lambda b, r: 1 / 0)}), \
        patch.object(q.common, "tool", return_value=B / "helmlib.py"):
    ok(str(q.lander_declines(entry("s5lk"))).startswith("its mode does not read"), "  a mode that does not read declines too")
lander_sweep(60050 + 3 * B5)
ok(not calls_of(top6), "  a branch no sent task gives a mode is never put by a sweep (%s)" % lander_calls())
rc, _, err = cli("cancel", "fleet:repo--s5lk", *CTX, at=60050 + 3 * B5 + 10)
ok(rc == 0 and (entry("s5lk") or {}).get("state") in (None, "done"), "  (the declined job cancelled: %s)" % err[-200:])

# on the real road (no stand-in) a session's pass, or a DarkWake's, starts no landing; a scheduled one names autofinish-run
_no_standin = {k: v for k, v in os.environ.items() if k != "DISPATCH_QUEUE_LANDER"}
with patch.dict(os.environ, _no_standin, clear=True), patch.dict(os.environ, AUTOFINISH_STATE_DIR=str(AF_OPEN)):
    with patch.object(q, "primary_ff_in_session", return_value=True), patch.object(q, "dark_wake", return_value=False):
        ok(q.lander_waits() == "a session's or a DarkWake's pass starts no landing" and q.lander_cmd() is None,
           "  a session's pass starts no landing (%s)" % q.lander_waits())
    with patch.object(q, "primary_ff_in_session", return_value=False), patch.object(q, "dark_wake", return_value=True):
        ok(q.lander_cmd() is None, "  nor a DarkWake's")
    with patch.object(q, "primary_ff_in_session", return_value=False), patch.object(q, "dark_wake", return_value=False):
        ok(q.lander_waits() is None and Path(q.lander_cmd()[0]).resolve() == (B / "autofinish-run").resolve(),
           "  a scheduled sweep's names autofinish-run (%s)" % q.lander_cmd())

# the landing switch off (none, or only the sweep's `armed`) spends no try and is said once; once on, an answer that is no
# landing (exit 0 with no spec) is tried again a bound later, and a judged one makes the entry its landing in place
LANDER_ARGS.unlink(missing_ok=True)
br7, wt7, top7 = built_for_lander("s5lg", 70000)
n_waits = lambda: len([ev for ev in events("land-put-waits") if ev.get("key") == "fleet:repo--s5lg"])
lander_sweep(70050 + P5 + 10, gate=AF_SHUT)
lp7 = entry("s5lg").get("land_put") or {}
ok(not lander_calls() and not lp7.get("n") and lp7.get("waited") and n_waits() == 1,
   "  the landing switch off: no put and no try spent, said in the log (%s %s)" % (lander_calls(), lp7))
lander_sweep(70050 + P5 + 20, gate=AF_ARMED)
lander_sweep(70050 + P5 + 30, gate=AF_SHUT)
ok(not lander_calls() and n_waits() == 1 and not (entry("s5lg").get("land_put") or {}).get("n"),
   "  armed alone (the sweep's switch) puts nothing either, and the wait is said once a park (%d)" % n_waits())
ok("it waits: the landing switch is off here" in q.land_put_word(entry("s5lg")),
   "  the listing says why it waits (%s)" % q.land_put_word(entry("s5lg")))
lander_sweep(70050 + P5 + 40, LANDER_SAYS="not confirmed: its queue did not read")
lp7 = entry("s5lg").get("land_put") or {}
ok(calls_of(top7) == [PUT_ARGS % top7] and lp7.get("n") == 1 and lp7.get("rc") == 0 and entry("s5lg")["state"] == "parked",
   "  the switch on: its landing asked for; an exit 0 with no spec puts nothing (%s %s)" % (lander_calls(), lp7))
_job7, _hist7 = entry("s5lg")["job_id"], len(entry("s5lg")["history"])
# its branch on an origin that answers: this host may take no finish, and work not proved there refuses its landing
for a in (["init", "-q", "--bare", str(T / "s5lg.git")], ["-C", REPO, "remote", "add", "origin", str(T / "s5lg.git")],
          ["-C", REPO, "push", "-q", "origin", br7]):
    subprocess.run(["git", *a], check=True)
lander_sweep(70050 + P5 + 40 + B5 + 10)
subprocess.run(["git", "-C", REPO, "remote", "remove", "origin"], check=True)
e7 = entry("s5lg")
ok(len(calls_of(top7)) == 2 and e7.get("kind") == q.FINISH and e7["state"] == "queued" and e7["tip"] == SHA3
   and e7["job_id"] == _job7 and len(e7["history"]) == _hist7 and not e7.get("park") and not e7.get("land_put")
   and "land_end_session" not in e7,
   "  a bound later the judged landing takes the entry in place: the same job at its proved tip, no park (%s)" % e7)
(wt7 / "f").write_text("an edit made after the build ended\n")   # for the real held_here (S5's review)
with patch.object(q, "eligibility", return_value=None), patch.object(q, "doc_priority", return_value=None):
    m7 = q.land_meta(SimpleNamespace(name="fleet"), "repo--s5lg", e7, SPEC["meta"], "laptop", [])[0]
ok(m7["host"] == "laptop" and "uncommitted" in m7["pinned_why"] and not e7.get("host"),
   "  an edit left in its worktree pins the landing here (%s)" % m7["pinned_why"])
with patch.object(q, "eligibility", return_value="finish-queue: not ready"), patch.object(q, "doc_priority", return_value=None):
    m7, why7 = q.land_meta(SimpleNamespace(name="fleet"), "repo--s5lg", e7, SPEC["meta"], "laptop", [])
ok(m7 is None and "uncommitted" in why7 and "not ready" in why7, "  and refuses it on a host that may take no finish (%s)" % why7)
ok(e7.get("finish") == SPEC["finish"] and e7.get("actor") == "sweep" and "actor" not in e7["finish"],
   "  its rights as judged, `finish` unchanged, its actor the sweep and never the hand-over's word (%s %s)" % (e7.get("actor"), e7.get("finish")))
ok(q.finish_bad(e7) is None and q.bad_args(e7) is None and e7.get("attempts") == 0 and e7.get("step_since") == q.next_i(e7)
   and q.FINISH_NEED in e7["needs"], "  a landing any host's claim takes, a budget of its own")
line7 = [m for m in map(json.loads, cli("moves", "--json", *CTX, host="laptop")[1].splitlines())
         if str(m.get("key")).endswith("repo--s5lg") and m.get("word") == "land"]
ok(len(line7) == 1 and [line7[0].get(f) for f in ("move", "was", "state", "actor", "tip")] == ["word", "parked", "queued", "sweep", SHA3],
   "  and the moves log says it once, the sweep's (%s)" % line7)
listed = cli("list", *CTX, host="laptop")[1]
ok("its landing takes it" not in "\n".join(x for x in listed.splitlines() if "s5lg" in x), "  and the listing shows a landing, no built park")
_n7 = len(calls_of(top7))
lander_sweep(70050 + 5 * B5)
ok(len(calls_of(top7)) == _n7, "  a landing put is never asked for again (%s)" % lander_calls())

# another host's sweep puts nothing: the worktree is the park's host's; the park's host then asks for it
LANDER_ARGS.unlink(missing_ok=True)
br8, wt8, top8 = built_for_lander("s5lo", 80000)
lander_sweep(80050 + P5 + 10, host="buildbox")
ok(not lander_calls() and not (entry("s5lo") or {}).get("land_put"), "  another host's sweep puts nothing (%s)" % lander_calls())
lander_sweep(80050 + P5 + 20, LANDER_RC="5")
ok(calls_of(top8) == [PUT_ARGS % top8], "  and the park's own host asks for it (%s)" % lander_calls())
# what an answer says: a refusal's words are stderr's, after stdout's own lines; an exit 0 with no landing, one past its
# time and one that could not start put nothing, and each says so
LANDER_ERR = T / "lander-standin-err"
LANDER_ERR.write_text("#!/bin/sh\nprintf '%s\\n' 'starting it here, as before the queue'\n"
                      "printf '%s\\n' 'refused: the hold on its pull request' >&2\nexit 3\n")
LANDER_ERR.chmod(0o755)
e8 = entry("s5lo")
with patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER), LANDER_SAYS="held: busy queued fleet:x -- not started here"):
    r = q.lander_put(e8)
ok(r == (0, "held: busy queued fleet:x -- not started here", None), "  `held:` with exit 0 is no landing (%s)" % (r,))
with patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER)):
    r = q.lander_put(e8)
ok(r == (0, "judged", SPEC), "  the spec is the last line that reads as one, whatever a fast-forward printed first (%s)" % (r,))
with patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER), LANDER_RC="4"):
    ok(q.lander_put(e8)[2] is None, "  a spec beside a non-zero exit is no landing")
with patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER_ERR)):
    r = q.lander_put(e8)
ok(r == (3, "refused: the hold on its pull request", None), "  a refusal says stderr's words, never stdout's (%s)" % (r,))
# S5's landing review: an answer that is no UTF-8 never escapes lander_put (it would end the sweep before its claim)
LANDER_BAD = T / "lander-standin-bad"
LANDER_BAD.write_text("#!/bin/sh\nprintf 'odd: \\377 landing\\n'\nexit 0\n")
LANDER_BAD.chmod(0o755)
with patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER_BAD)):
    try:
        r = q.lander_put(e8)
    except ValueError as x:
        r = ("escaped", type(x).__name__, None)
ok(r[0] == 0 and r[1].startswith("odd:") and r[2] is None, "  an answer that is no UTF-8 is read, never raised (%s)" % (r,))
with patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER)), \
        patch.object(q.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
    r = q.lander_put(e8)
ok(r[0] is None and r[2] is None and "was not judged" in r[1], "  one past its time put nothing: tried again (%s)" % (r,))
with patch.dict(os.environ, DISPATCH_QUEUE_LANDER=str(LANDER)), \
        patch.object(q.subprocess, "run", side_effect=PermissionError(1, "denied")):
    r = q.lander_put(e8)
ok(r[0] is None and r[2] is None and "did not start" in r[1], "  one that could not start put nothing (%s)" % (r,))

# the reducer's own fence (ledger_land): only a landing the lander puts, at the tip the build proved, with a finish's rights
def built_job(topic, code="built", host="laptop", **kw):
    E, k = lrun(topic)
    run(E, dict(q.settle_op(k, E[k], {"session": "sess-run"}, "built", None, code, "built", at=250,
                            proof={"tip": SHA3, "tip_on_origin": True}), **kw))
    return E, k


def lands(E, k, spec=SPEC, **kw):
    op, why = q.land_op(k, E[k], {"id": E[k]["id"], "state": "parked", "park": copy.deepcopy(E[k]["park"])}, spec, "laptop", 900)
    return run(E, dict(op, **kw))


for code in ("built", "land", "no-handover"):
    E, k = built_job("s5r" + code[:2], code)
    before = copy.deepcopy(E[k])
    mv = None
    r = lands(E, k)
    mv = q.op_moves(dict(op="land", key=k, job_id=before["job_id"], actor="sweep", code="land", at_tip=SHA3), before, E[k], None)
    ok(r == (True, "queued") and E[k]["kind"] == q.FINISH and E[k]["actor"] == "sweep",
       "  a `%s` built park becomes its landing (%s)" % (code, r))
ok([(m["move"], m.get("word"), m.get("was"), m["state"], m.get("tip"), m.get("job_id")) for m in mv]
   == [("word", "land", "parked", "queued", SHA3, before["job_id"])], "  one line in the moves log says so: `land`, its tip (%s)" % mv)
# the landing is put by its lander's host and by no session (the fix round's review): a build another host's open session
# dispatched leaves a landing this host watches, and a person's own put still replaces it
E, k = built_job("s5by")
E[k].update({"by": "sess-put", "by_seen": 240, "from": "otherhost"})
r = lands(E, k, dict(SPEC, meta=dict(SPEC["meta"], prefer="buildbox")))
with patch.object(q, "eligibility", return_value=None), patch.object(q, "prefer_wait", return_value="prefers buildbox"):
    ok(r[0] and (E[k]["by"], E[k]["from"], E[k]["put_at"], "by_seen" in E[k]) == ("", "laptop", 900, False) and q.watched(E[k], "laptop", 910),
       "  a landing names its lander's host and no session, and that host watches it (%s)" % {f: E[k].get(f) for f in ("by", "from", "put_at")})
with patch.object(q, "session_live", return_value=True):
    r = run(E, {"op": "put", "key": k, "person": True, "at": 950,
                "entry": ljob("s5by", id="s5by-typed", kind=q.FINISH, tip=SHA3, finish={"by": "typed", "merge": True}, by="sess-typed")})
ok(r == (True, "replaced") and E[k]["finish"].get("merge") is True, "  and a person's typed /finish replaces it, its rights theirs (%s)" % (r,))
E, k = built_job("s5r" + code[:2], code)
r = lands(E, k)
ok(lands({k: before}, k)[0] and run({k: E[k]}, dict(op="land", key=k, cond={"id": before["id"], "state": "parked"}))[0] is False,
   "  and a second write finds no park")
for what, code, kw in (("launch-declined", "launch-declined", {}), ("ask", "ask", {}), ("fixable", "launch-declined", {"fixable": True})):
    E, k = built_job("s5n" + what[:3], code, **kw)
    ok(E[k]["park"]["cls"] == "person" and lands(E, k) == (False, "no landing the lander puts") and E[k]["state"] == "parked",
       "  a `%s` park stays a person's, and no write lands it (%s)" % (what, E[k]["park"]))
E, k = lrun("s5un")
run(E, q.end_op(k, E[k], {"session": "sess-run"}, at=250))
ok(lands(E, k)[0] is False and (E[k]["park"]["cls"], E[k]["park"]["wake"]) == ("person", "landed"), "  an end that proved nothing stays a person's")
for what, spec in (("a tip origin lacks", dict(SPEC, origin_has_tip=False)), ("no tip", dict(SPEC, tip="")),
                   ("another tip than the build proved", dict(SPEC, tip="9" * 40)),
                   ("no finish's rights", dict(SPEC, finish={"by": "nobody"})),
                   ("an actor inside `finish`", dict(SPEC, finish=dict(SPEC["finish"], actor="sweep")))):
    E, k = built_job("s5bad")
    r = lands(E, k, spec)
    ok(r[0] is False and E[k]["state"] == "parked" and E[k].get("kind") != q.FINISH, "  %s: refused, the park stays (%s)" % (what, r))
E, k = built_job("s5vb")
E[k]["history"][-1]["kind"] = "build:codex"
ok(lands(E, k)[0] is False and q.land_record_op(k, E[k]) is None, "  a vendor's built end is none the lander puts")
with patch.object(q, "forced_login_fault", return_value="login claude-a is unavailable here"):
    E, k = built_job("s5fl")
    op, why = q.land_op(k, E[k], {}, dict(SPEC, finish=dict(SPEC["finish"], login="claude-a")), "laptop", 900)
ok(op is None and "runs there alone and is refused" in why, "  a forced landing whose login this host lacks is refused, as at a settle (%s)" % why)
ok(q.legacy_actor({"op": "land"}) == "sweep", "  a `land` op that names no actor is the sweep's")


# S5's review: the judging cost minutes, so a home that does not take the write leaves it in the outbox, as a finish's put;
# its replay lands that very park, once, and an answer lost after the push lands nothing twice
def judged(topic, at):
    built_for_lander(topic, at)
    e = entry(topic)
    return e, q.land_op("repo--" + topic, e, {"id": e["id"], "state": "parked", "park": e["park"]}, SPEC, "laptop", at + 700)[0]


e, op = judged("s5ob", 82000)
s5 = fleet()
with patch.object(s5, "fetch", side_effect=q.Unreachable("the home is silent")):
    s5.offline = "the home is silent"
    r = q.land_write(s5, op, "laptop")
ok(r == (True, "queued: its landing (outbox: the home is silent)") and entry("s5ob")["state"] == "parked"
   and [json.loads(f.read_text())["op"] for f in q.outbox_files()] == ["land"], "  a judged landing a silent home did not take waits in the outbox (%s)" % (r,))
q.flush(fleet())
e = entry("s5ob")
ok(e["kind"] == q.FINISH and e["state"] == "queued" and e["actor"] == "sweep" and not q.outbox_files(), "  its replay lands it, still the sweep's (%s)" % e["state"])
ok(q.land_write(fleet(), dict(op, op_id="again"), "laptop")[0] is False and entry("s5ob") == e, "  a second write finds no park and changes nothing")
e, op = judged("s5od", 83000)
with patch.object(q, "event") as ev:
    q.outbox_add(dict(op))
    _f = q.outbox_files()[0]
    _f.write_text(json.dumps(dict(json.loads(_f.read_text()), queued_op_at=q.now() - q.OUTBOX_TTL - 60)))
    q.flush(fleet())
ok(entry("s5od")["state"] == "parked" and not q.outbox_files() and [c.args[0] for c in ev.call_args_list] == ["outbox-dropped"]
   and "while it has tries left" in ev.call_args.kwargs["why"],
   "  one a day old is dropped, said: its park stands for the lander's next pass (%s)" % ev.call_args_list)
# the fix round's review: a judged landing the outbox still holds is fenced on the try that made it, so no further try is
# spent while it waits; its home refuses the outbox's write alone here. Its landing then counts among health's puts
e, op = judged("s5ow", 83500)
q.outbox_add(dict(op))
LANDER_ARGS.unlink(missing_ok=True)
hook('while read old new ref; do case "$(git log -1 --format=%s "$new")" in "outbox of"*) echo no >&2; exit 1;; esac; done\n')
lander_sweep(83550 + P5 + 10, LANDER_RC="5", LANDER_SAYS="refused: tried again")
own(HOOK).unlink()
ok(not any("wt-s5ow" in c for c in lander_calls()) and not entry("s5ow").get("land_put") and entry("s5ow")["park"] == e["park"] and len(q.outbox_files()) == 1,
   "  one that waits there is not tried again by the next pass (%s %s)" % (lander_calls(), entry("s5ow").get("land_put")))


def puts_said():
    return json.loads(cli("health", "--json", *CTX, host="laptop", at=84300)[1])["stores"]["fleet"]["activity"]["put"]


n_puts = puts_said()
lander_sweep(83550 + P5 + 60, LANDER_RC="5", LANDER_SAYS="refused: none is due")
ok(entry("s5ow")["kind"] == q.FINISH and puts_said() == n_puts + 1, "  its replay lands it, one more put in health's day (%s, then %s)" % (n_puts, puts_said()))
# a landing sent to the dispatch host by preference: this host's poll watches for that host's release, as after a put
for topic, prefer, off, watch in (("s5pw", "buildbox", None, [84700 + q.PREFER_GRACE]), ("s5pn", "laptop", None, []),
                                  ("s5po", "buildbox", "the home is silent", [])):
    E, k = built_job(topic)
    s5 = fleet()
    s5.offline = off
    with patch.object(q, "lander_waits", return_value=None), patch.object(q, "lander_declines", return_value=None), \
            patch.object(q, "lander_put", return_value=(0, "judged", SPEC)), patch.object(q, "now", return_value=84700), \
            patch.object(q, "land_meta", return_value=(dict(SPEC["meta"], prefer=prefer), None)), \
            patch.object(q, "land_write", return_value=(True, "queued: its landing")), patch.object(q, "records", return_value=[]), \
            patch.object(s5, "do", return_value=["set"]), patch.object(q, "note_watch") as nw, patch.object(q, "kick_soon") as ks, contextlib.redirect_stdout(io.StringIO()):
        q.land_put_step(s5, k, E[k], "laptop", 84700, "ctx")
    ok([c.args[0] for c in nw.call_args_list] == watch and [c.args for c in ks.call_args_list] == [("fleet:" + k, None, "ctx")] * len(watch),
       "  a landing that prefers %s%s: watched till %s, its peer kicked as often" % (prefer, ", in the outbox" if off else "", watch))
# a run of its branch the queue did not start, live here by the time of the write: the landing holds here beside it
for topic, live in (("s5lv", True), ("s5nl", False)):
    built_for_lander(topic, 84000)
    e = entry(topic)
    with patch.object(q, "lander_waits", return_value=None), patch.object(q, "lander_declines", return_value=None), \
            patch.object(q, "lander_put", return_value=(0, "judged", SPEC)), patch.object(q, "land_meta", return_value=(SPEC["meta"], None)), \
            patch.object(q, "rec_alive", return_value=live), \
            patch.object(q, "records", return_value=[{"session": "typed", "repo": e["repo"], "branch": e["branch"]}]), \
            contextlib.redirect_stdout(io.StringIO()):
        q.land_put_step(fleet(), "repo--" + topic, e, "laptop", 84700)
    e = entry(topic)
    ok(e["kind"] == q.FINISH and e["state"] == "queued" and (e.get("running_on") or "") == ("laptop" if live else ""),
       "  a landing put %s a live run of its branch: running_on %r" % ("beside" if live else "with no", e.get("running_on")))
with patch.object(q.Fleet, "do", side_effect=q.Torn("torn")):
    ok(q.land_write(fleet(), op, "laptop") == (False, "its landing was not put: the queue did not take it (Torn)"), "  a ref that does not read is said")

# S5's review: what a finish's put judges on this host, and autofinish-run's spec leaves to it (land_meta)
E, k = built_job("s5mt")
META, SAID = SPEC["meta"], []


def meta_of(e=None, held=None, laptops=(), doc=None, st=None, meta=META, able=None, hosts=("laptop", "buildbox")):
    with patch.object(q, "held_here", side_effect=held if isinstance(held, Exception) else None, return_value=held), \
            patch.object(q, "laptops", return_value=set(laptops)), patch.object(q, "dispatch_host", return_value="buildbox"), \
            patch.object(q, "fleet_hosts", return_value=list(hosts)), \
            patch.object(q, "eligibility", side_effect=lambda x, h, *a, **kw: able if h == "laptop" else None), \
            patch.object(q, "scope_fence", return_value=None), patch.object(q, "doc_priority", return_value=doc), patch.object(q, "event"):
        return q.land_meta(st or SimpleNamespace(name="fleet"), k, e or E[k], meta, "laptop", SAID)


ok(meta_of() == (dict(META, prefer_asked=None), None), "  nothing held, no laptop, no word of the owner's: the spec's own meta (%s)" % (meta_of(),))
m = meta_of(held="uncommitted work in its worktree here")[0]
ok((m["host"], m["prefer"], m["pinned_why"]) == ("laptop", "", "uncommitted work in its worktree here"), "  work held here pins the landing here (%s)" % m)
for why in ("the landing ladder holds it (a binary), judged by this host's plans", "forge none: the repo has no remote"):
    m2 = meta_of(meta=dict(META, host="laptop", prefer="", pin_kind="", pinned_why=why))[0]
    E2 = copy.deepcopy(E)
    ok(lands(E2, k, dict(SPEC, meta=m2))[0] and (E2[k]["host"], E2[k]["pin_kind"], E2[k]["pin_why"]) == ("laptop", "typed", why)
       and not E2[k].get("pinned_why"), "  a pin autofinish-run set itself is typed, which no sweep clears as held work (%s)" % m2)
E2 = copy.deepcopy(E)
r = lands(E2, k, dict(SPEC, meta=m))
ok(r == (True, "queued") and E2[k]["host"] == "laptop" and E2[k]["pinned_why"] and not E2[k].get("pin_kind") and q.finish_bad(E2[k]) is None,
   "  and the entry holds that pin, of no typed kind (%s)" % E2[k].get("pinned_why"))
# the real eligibility: the build's login, preferred or inherited, is none the landing needs (round 2)
for what, more in (("preferred", {"args": ["--account", "acct-x", "--login-prefer"]}), ("inherited", {"account_why": "chain: preserve the inherited login"})):
    with patch.object(q, "held_here", return_value="answers wait"), patch.object(q, "doc_priority", return_value=None), \
            patch.object(q, "builtin_met", return_value=True), patch.object(q, "event"), \
            patch.object(q, "finish_feature_refusal", return_value=None), \
            patch.object(q, "login_here", side_effect=lambda a, *r, **kw: "login %s is unavailable here" % a if a else None) as lh:
        m = q.land_meta(SimpleNamespace(name="fleet"), k, dict(E[k], account="acct-x", **more), META, "laptop", [])[0]
    ok(m["host"] == "laptop" and not any(c.args[0] for c in lh.call_args_list), "  a build's %s login this host lacks drops no held pin (%s)" % (what, m))
for what, e in (("unpinned", None), ("typed-pinned", dict(E[k], host="laptop", pin_kind="typed", pin_why="the build's"))):
    m, why = meta_of(e=e, held="answers wait", able="finish-queue: not ready")
    ok(m is None and "answers wait" in why and "not ready" in why,
       "  work held on a host that may not take a finish refuses the landing of a build %s, which a peer would land without it (%s)" % (what, why))
ok(not meta_of(held=RuntimeError("unread"))[0].get("host"), "  a worktree that cannot be judged holds none on the fleet's queue")
_scope = q.Scope.__new__(q.Scope)
_scope.name, _scope.scope = "scope", "qz-sealed"
ok(meta_of(held=RuntimeError("unread"), st=_scope)[0]["host"] == "laptop"
   and meta_of(held="answers wait", able="off the berths", st=_scope)[0] is None, "  a scope's is pinned, or refused where its berths could never claim it")
for hosts in (("laptop",), ()):
    m, why = meta_of(able="lacks gpu", hosts=hosts)
    ok(m is None and "no host may take its landing" in why, "  a landing no host may take by the config is refused, its park kept (%s)" % why)
ok(meta_of(able="lacks gpu")[0] is not None, "  one a peer may take is put")
# a typed pin was the build's: its landing holds none, bar the one its own meta names
for what, m, pin in (("no pin", META, ("", "")), ("its own", dict(META, host="buildbox", prefer="", pin_kind="typed", pin_why="there"), ("buildbox", "typed"))):
    E2 = copy.deepcopy(E)
    E2[k].update(host="laptop", pin_kind="typed", pin_why="the build's")
    r = lands(E2, k, dict(SPEC, meta=m))
    ok(r == (True, "queued") and (E2[k].get("host") or "", E2[k].get("pin_kind") or "") == pin and E2[k].get("pin_why") != "the build's",
       "  a build typed-pinned here lands with %s (%s)" % (what, E2[k].get("host")))
m = meta_of(laptops=("laptop",))[0]
ok((m["prefer"], m["prefer_asked"]) == ("buildbox", "laptop") and [d["to"] for d in SAID] == ["buildbox"],
   "  a laptop's own preference goes to the dispatch host, its event left to the caller's write (%s %s)" % (m, SAID))
ok(meta_of(laptops=("laptop",), st=q.Local("s5loc"))[0]["prefer"] == "", "  in a node-local folder to none: no other host reads it")
E2 = copy.deepcopy(E)
lands(E2, k, dict(SPEC, meta=m))
ok((E2[k].get("prefer"), E2[k].get("prefer_asked")) == ("buildbox", "laptop"), "  on the entry too")
ok(meta_of(doc="high")[0]["priority"] == "high" and "priority" not in meta_of(doc="low")[0] and "priority" not in meta_of(doc="normal")[0]
   and "priority" not in meta_of(dict(E[k], priority="high"), doc="high")[0], "  the owner's word on the doc ranks it where it is better than the build's")

# built parks already in the ref, of the shape before S5 (a person's, waking on `landed`): one pass of their host records
# their landing, and past the bound they are put as any other
E, k = built_job("s5old")
E[k]["park"].update(cls="person", wake="landed")
op = q.land_record_op(k, E[k])
ok(run(E, op) == (True, "set") and (E[k]["park"]["cls"], E[k]["park"]["wake"]) == ("landing", "lander-put")
   and E[k]["park"]["at"] == 250 and q.land_record_op(k, E[k]) is None, "  an older built park is made to say its landing, once (%s)" % E[k]["park"])
E[k]["land_put"] = {"at": 250, "n": q.LAND_PUT_TRIES, "t": 300}
ok(q.land_words(E[k]) == ("person", "landed") and q.land_record_op(k, E[k])["fields"]["park"]["cls"] == "person",
   "  and a person's once its tries are spent")
# the build loop's review: a third try's landing in the outbox is fenced on the park as it reads now, so upkeep waits for it
op = q.land_op(k, E[k], {"id": E[k]["id"], "state": "parked", "park": copy.deepcopy(E[k]["park"])}, SPEC, "laptop", 900)[0]
ok(q.land_record_op(k, E[k], [dict(op, key="repo--other")]) and q.land_record_op(k, E[k], [op]) is None,
   "  never while its judged landing waits in the outbox")
E2 = copy.deepcopy(E)
ok(run(E2, dict(op, live_here=True)) == (True, "queued") and E2[k].get("running_on") == "laptop"
   and run(E, op) == (True, "queued") and not E[k].get("running_on"),
   "  which then lands it, held here only while a run of its branch is live here")


def repark(topic, **fields):
    """TOPIC's parked entry with FIELDS set (None removes one), fenced on its state."""
    e = entry(topic)
    return fleet().do([{"op": "set", "key": "repo--" + topic, "fields": fields,
                        "cond": {"id": e["id"], "state": "parked"}}], "test: repark", defer=False)


# S5's review (verify-2, item 3): built work no host holds (its park's host retired, or none named) is carded once past
# the bound, from another host's sweep, and never put: the card judged by the host the lander reads (land_park_host)
LANDER_ARGS.unlink(missing_ok=True)
park_cards = lambda b: [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == b]
br10, wt10, top10 = built_for_lander("s5ro", 85000)
repark("s5ro", park=dict(entry("s5ro")["park"], by="oldhost"))
br11, wt11, top11 = built_for_lander("s5rn", 85000)
repark("s5rn", park=dict(entry("s5rn")["park"], by="-"), ran_on=None)
ok(entry("s5rn")["park"]["by"] == "-" and not entry("s5rn").get("ran_on"), "  (a `-` park with no ran_on: %s)" % entry("s5rn"))
_prev_host = q._HOST
try:
    for at in (85050 + B5 + 10, 85050 + B5 + 20):   # an orphan is carded past land-park-bound
        with patch.dict(os.environ, DISPATCH_QUEUE_NOW=str(at), DISPATCH_QUEUE_PUT_PAUSE="0", DISPATCH_HOST="buildbox",
                        DISPATCH_QUEUE_LANDER=str(LANDER), AUTOFINISH_STATE_DIR=str(AF_OPEN), PLANS_DIR=str(PLANS)), \
                patch.object(q, "retired_hosts", return_value={"oldhost"}):
            q.main(["sweep", *CTX, "--host", "buildbox"])
finally:
    q._HOST = _prev_host
ok(len(park_cards(br10)) == 1 and len(park_cards(br11)) == 1 and not calls_of(top10) and not calls_of(top11),
   "  a retired host's built park and a `-` one that ran nowhere: one queue-parked card each, no put (%s %s %s)"
   % (park_cards(br10), park_cards(br11), lander_calls()))
for tp in ("s5ro", "s5rn"):
    cli("cancel", "fleet:repo--" + tp, *CTX, at=85050 + B5 + 30)

# S5's review (verify-2, item 5): with the landing switch off, an entry the lander already said waits spends none of a
# pass's puts, so a third due entry still gets its own word on the next pass
LANDER_ARGS.unlink(missing_ok=True)
waits_built = [built_for_lander(tp, 90000) for tp in ("s5w1", "s5w2", "s5w3")]
for tp in ("s5w1", "s5w2", "s5w3"):   # as a host before S5 left them
    repark(tp, park=dict(entry(tp)["park"], cls="person", wake="landed"))
lander_sweep(90050 + P5 - 10, gate=AF_SHUT)
ok([entry(tp)["park"]["wake"] for tp in ("s5w1", "s5w2", "s5w3")] == ["lander-put"] * 3 and not lander_calls(),
   "queue-root-cause S5: one pass records the landing of every built park already in the ref, before any put")
lander_sweep(90050 + P5 + 10, gate=AF_SHUT)
lander_sweep(90050 + P5 + 20, gate=AF_SHUT)
_w = [ev.get("key") for ev in events("land-put-waits") if ev.get("key") in ("fleet:repo--s5w1", "fleet:repo--s5w2", "fleet:repo--s5w3")]
ok(sorted(_w) == ["fleet:repo--s5w1", "fleet:repo--s5w2", "fleet:repo--s5w3"] and not lander_calls()
   and all((entry(tp).get("land_put") or {}).get("waited") for tp in ("s5w1", "s5w2", "s5w3")),
   "  three built entries, the switch off: each said once (three land-put-waits), no put (%s %s)" % (_w, lander_calls()))
for tp in ("s5w1", "s5w2", "s5w3"):
    cli("cancel", "fleet:repo--" + tp, *CTX, at=90050 + B5 + 30)
for br_, wt_ in [(br10, wt10), (br11, wt11)] + [(b_, w_) for b_, w_, _ in waits_built]:
    subprocess.run(["git", "-C", REPO, "worktree", "remove", "--force", str(wt_)], capture_output=True)
    subprocess.run(["git", "-C", REPO, "branch", "-D", br_], capture_output=True)
for br_, wt_ in ((br5, wt5), (br6, wt6), (br7, wt7), (br8, wt8)):
    subprocess.run(["git", "-C", REPO, "worktree", "remove", "--force", str(wt_)], capture_output=True)
    subprocess.run(["git", "-C", REPO, "branch", "-D", br_], capture_output=True)
LANDER_ARGS.unlink(missing_ok=True)

# queue-land-reclass's landing review: a built park the judge refused is built work (park-prevention S5: never carded),
# and one parked as an owner's question is carded at once
for code, at_once in (("launch-declined", False), ("ask", True)):
    br = "claude/laptop/2026-11-14-s4lr" + code[:3]
    subprocess.run(["git", "-C", REPO, "branch", "-f", br, "main"], check=True)
    e, _ = s4_start("s4lr" + code[:3], host="laptop", at=20000, sid="s-lr" + code)
    cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-lr" + code,
        "--outcome", "built", "--tip", SHA3, "--tip-on-origin", "--code", code, "--why", "refused: " + code,
        *CTX, host="laptop", at=20050)
    cards = lambda: [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
    ok(entry("s4lr" + code[:3]).get("park", {}).get("code") == code and len(cards()) == (1 if at_once else 0),
       "a built %s park is carded %s (%s)" % (code, "at once" if at_once else "not before the bound", cards()))
    cli("sweep", *CTX, host="laptop", at=20050 + q.LAND_PARK_BOUND + 10)
    ok(len(cards()) == (1 if at_once else 0), "  and %s past LAND_PARK_BOUND, %s (%s)" % (
        "files no second card" if at_once else "files none (park-prevention S5: built work)", code, cards()))
    subprocess.run(["git", "-C", REPO, "branch", "-D", br], capture_output=True)

# round 2: a later refusal that reclasses this session's `land` park to an owner's question is carded at once
br = "claude/laptop/2026-11-14-s4lrre"
subprocess.run(["git", "-C", REPO, "branch", "-f", br, "main"], check=True)
e, _ = s4_start("s4lrre", host="laptop", at=30000, sid="s-lrre")
cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-lrre",
    "--outcome", "built", "--tip", SHA3, "--tip-on-origin", *CTX, host="laptop", at=30050)
rc, _, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-lrre",
                 "--launch-reason", "open for the owner: D1", "--launch-code", "ask", *CTX, host="laptop", at=30060)
re_cards = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
ok(rc == 0 and entry("s4lrre").get("park", {}).get("code") == "ask" and len(re_cards) == 1,
   "a reclass to an owner's question files one queue-parked card at once (%s %s)" % (err, re_cards))
subprocess.run(["git", "-C", REPO, "branch", "-D", br], capture_output=True)

# built-park-landing's review, item D: a landing its build's own review gate declined (dispatch's `--launch-fixable`) is
# unfinished work: its `launch-declined` park is marked, never a built park, on the settle road and the reclass road
for road in ("settle", "reclass"):
    tp = "s4fx" + road[:3]
    br = "claude/laptop/2026-11-14-" + tp
    subprocess.run(["git", "-C", REPO, "branch", "-f", br, "main"], check=True)
    e, _ = s4_start(tp, host="laptop", at=40000, sid="s-" + tp)
    if road == "settle":
        rc, _, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-" + tp, "--outcome", "built",
                         "--tip", SHA3, "--tip-on-origin", "--code", "launch-declined", "--why", "build-review: findings open",
                         "--launch-fixable", *CTX, host="laptop", at=40050)
    else:
        cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-" + tp,
            "--outcome", "built", "--tip", SHA3, "--tip-on-origin", *CTX, host="laptop", at=40050)
        rc, _, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-" + tp, "--launch-reason",
                         "build-review: findings open", "--launch-fixable", *CTX, host="laptop", at=40060)
    pk = entry(tp).get("park", {})
    ok(rc == 0 and pk.get("code") == "launch-declined" and pk.get("fixable") is True and not q.built_park(entry(tp)),
       "a review gate's decline (%s road, --launch-fixable): `launch-declined`, marked fixable, no built park (%s %s)"
       % (road, err, pk))
    cli("sweep", *CTX, host="laptop", at=40060 + q.LAND_PARK_BOUND + 10)
    fx_cards = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
    js = [x for x in json.loads(cli("list", "--json", *CTX, host="laptop")[1])["entries"] if x.get("branch") == e["branch"]]
    ok([x.get("shown_built") for x in js] == [False], "  its `list --json` row says it is no built work")
    ok(len(fx_cards) == 1, "  and carded past LAND_PARK_BOUND: unfinished work, not built work (park-prevention S5: %s)" % fx_cards)
    subprocess.run(["git", "-C", REPO, "branch", "-D", br], capture_output=True)

# dispatch's queue_declined passes the mark only for its `fixable` word, on both of its roads
dsrc = (B / "dispatch").read_text()
qd_fn = dsrc[dsrc.index("queue_declined() {"):dsrc.index("\n}\n", dsrc.index("queue_declined() {")) + 3]
stub_q = T / "qd-stub.py"
stub_q.write_text('import sys\nprint("Q " + " ".join(sys.argv[1:]))\n')
qd_script = r'''
start=0; probe=0; sid=s-qd; rc=0; qback=""; fromq=q; repo=/r; branch=b; Q=$1; qctx=(--ctx)
requeued_end() { return 1; }
queue_on() { return 0; }
''' + qd_fn + r'''
queue_declined "build-review: findings open" "" fixable
queue_declined "origin does not hold this build tip"
queue_declined "no hand-over: the mode is ask" no-handover fixable
queue_end_pending=1; ho_decline_fixable=""
queue_declined "build-review: findings open" "" fixable; echo "pending [$ho_decline_reason] [$ho_decline_code] [$ho_decline_fixable]"
queue_declined "origin does not hold this build tip"; echo "pending [$ho_decline_reason] [$ho_decline_code] [$ho_decline_fixable]"
'''
qd = subprocess.run(["bash", "-u", "-c", qd_script, "qd", str(stub_q)], capture_output=True, text=True)
qd_lines = qd.stdout.splitlines()
ok(qd.returncode == 0 and len(qd_lines) == 5
   and qd_lines[0].endswith("--launch-reason build-review: findings open --launch-code launch-declined --launch-fixable --ctx")
   and "--launch-fixable" not in qd_lines[1] and "--launch-fixable" not in qd_lines[2]
   and qd_lines[3] == "pending [build-review: findings open] [launch-declined] [--launch-fixable]"
   and qd_lines[4] == "pending [origin does not hold this build tip] [launch-declined] []",
   "dispatch's queue_declined: --launch-fixable for the review gate's word alone, said or held for the settle (%s %s)"
   % (qd_lines, qd.stderr))

# S5's build review: the fire road's declined landing carries its claim's DISPATCH_QUEUE_JOB and _LEASE; the entry is
# parked `land` by then, never running, and the word still reclasses it (the stale guards let a launch reason through)
br = "claude/laptop/2026-11-14-s4lrenv"
subprocess.run(["git", "-C", REPO, "branch", "-f", br, "main"], check=True)
e, _ = s4_start("s4lrenv", host="laptop", at=31000, sid="s-lrenv")
qenv = {"DISPATCH_QUEUE_JOB": "fleet:%s %s %d" % (e["key"], e["job_id"], e["lease_n"]),
        "DISPATCH_QUEUE_LEASE": "fleet:%s %d" % (e["key"], e["lease_n"])}
cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-lrenv",
    "--outcome", "built", "--tip", SHA3, "--tip-on-origin", *CTX, host="laptop", at=31050, **qenv)
rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-lrenv",
                   "--launch-reason", "open for the owner: D1", "--launch-code", "ask", *CTX, host="laptop", at=31060,
                   **qenv)
env_cards = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
ok(rc == 0 and "settled: stale" not in out and entry("s4lrenv").get("park", {}).get("code") == "ask"
   and len(env_cards) == 1,
   "a declined landing's word with its claim's env reclasses the land park to ask and files one card (%s %s %s)"
   % (out.strip(), err.strip(), env_cards))
subprocess.run(["git", "-C", REPO, "branch", "-D", br], capture_output=True)

# dead claimed entry whose run record read ended -> host or unknown in _sweep, never ended->built (land)
e = s4_claim("s4deadrec", host="laptop", at=10000)
record_of(e, ended=10040, end_reason="screen vanished")
cli("sweep", *CTX, host="laptop", at=10050)
dr = entry("s4deadrec")
ok(dr["state"] == "queued" and dr["history"][-1]["cls"] == "host" and dr.get("park") is None,
   "S3 leftover _sweep ended record on claimed entry (host reason): settles host, never built/land (%s)" % (dr,))

e = s4_claim("s4deadunk", host="laptop", at=10000)
record_of(e, ended=10040, end_reason="exit 1")
cli("sweep", *CTX, host="laptop", at=10050)
du = entry("s4deadunk")
ok(du["history"][-1]["cls"] == "unknown" and du.get("park") is None,
   "S3 leftover _sweep ended record on claimed entry (plain exit): settles unknown, never built/land (%s)" % (du,))

# round 2: dispatch-rc writes "never started" as the end reason, never an outcome: still a host end
e = s4_claim("s4deadns", host="buildbox", at=10000)
record_of(e, ended=10040, end_reason="never started")
cli("sweep", *CTX, host="buildbox", at=10050)
dn = entry("s4deadns")
ok(dn["history"][-1]["cls"] == "host" and dn["history"][-1]["code"] == "never-started",
   "the sweep reads dispatch-rc's never-started end reason as a host end (%s)" % (dn,))

# round 2: a queued entry a direct run marked live here is freed at that run's proved end, as by main's bare ended
rc_d, out_d, err_d = enqueue("s4dfree", at=10000)
rc_d, out_d, err_d = cli("started", "--repo", REPO, "--branch", "claude/laptop/2026-11-14-s4dfree", "--session", "s-direct",
                         *CTX, host="laptop", at=10010)
live_d = (entry("s4dfree") or {}).get("running_on")
rc_d, out_d, err_d = cli("ended", "--repo", REPO, "--branch", "claude/laptop/2026-11-14-s4dfree", "--session", "s-direct",
                         "--outcome", "built", "--tip", SHA3, "--tip-on-origin", *CTX, host="laptop", at=10050)
fd = entry("s4dfree") or {}
ok(live_d == "laptop" and rc_d == 0 and fd.get("state") == "queued" and not fd.get("running_on") and "settled: stale" not in out_d,
   "a direct run's proved end frees the queued entry it marked live here (%s %s %s)" % (live_d, fd, out_d))

ok(q.park_spent({"repo": REPO, "branch": "claude/laptop/2026-11-14-missing", "park": {"by": "laptop"}}, "laptop") is not None
   and q.park_spent({"repo": REPO, "branch": "claude/laptop/2026-11-14-missing", "park": {"by": "retired-host"}}, "laptop") is None,
   "S3 leftover park_spent no_origin: None when by not in ('', host.lower())")

# outbox_ops and flush on valid non-dict JSON
ob = q.qdir() / "outbox"
ob.mkdir(parents=True, exist_ok=True)
bad_ob = ob / "99999-non-dict.json"
bad_ob.write_text("[1, 2, 3]\n")
ok(isinstance(q.outbox_ops(), list), "S3 leftover outbox_ops skips valid non-dict JSON safely")
cli("sweep", *CTX, host="laptop", at=10060)
ok(not bad_ob.exists() and (ob / "kept" / "99999-non-dict.json").is_file(),
   "S3 leftover flush quarantines non-dict JSON into outbox/kept/")

ok(all(q.stale(w) for w in ("stale", "no run", "no proof", "another job", "not a ledger entry",
                            "done already", "not parked", "refused: something")),
   "S3 leftover stale(): matches every ledger refusal message")

# branch_elsewhere & cmd_branch_word ignore DONE ledger jobs
reset()
s4_ledger_hosts(10000)
e, _ = s4_start("s4done", host="buildbox", at=10000, sid="s-done")
cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-done",
    "--outcome", "cancelled", "--why", "done test", *CTX, host="buildbox", at=10050)
ok(entry("s4done").get("state") == q.DONE and q.ledger_state(entry("s4done")) == q.DONE,
   "cancelled ledger job reads DONE")
ok(q.branch_elsewhere(e["branch"]) == [],
   "S3 leftover branch_elsewhere: ignores DONE ledger job")
rc_bw, out_bw, _ = cli("started", "--repo", REPO, "--branch", e["branch"], "--session", "s-other", *CTX, host="laptop", at=10060)
ok(rc_bw == 0 and entry("s4done").get("state") == q.DONE,
   "S3 leftover cmd_branch_word: ignores DONE ledger job (rc=%s, out=%s)" % (rc_bw, out_bw))
before_done = copy.deepcopy(entry("s4done"))
rc_bw, out_bw, _ = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-done",
                       "--outcome", "built", "--finish-spec", str(spec_f), *CTX, host="buildbox", at=10070)
ok(rc_bw == 0 and "settled: stale" in out_bw and entry("s4done") == before_done,
   "a delayed finish spec reports its stale settle, so its supervisor never launches another landing")

print("S4: a deferred landing waits for its build settle to confirm")
# Exercise the supervisor's fallback with the real queue handler. The landing judge defers
# the yard road's spec, and the launcher only records calls in this fixture.
dispatch_source = (B / "dispatch").read_text()
end_function = dispatch_source[dispatch_source.index("queue_ended() {"):dispatch_source.index("\n# answer-road-redo S3 (docs", dispatch_source.index("queue_ended() {"))]
launch_function = dispatch_source[dispatch_source.index("yolo_launch() {"):dispatch_source.index("\n# The fire path's quiet refusals:")]
deferred_launcher = T / "s4-deferred-launcher"
deferred_launcher.write_text('#!/bin/sh\nprintf "launch\\n" >> "$S4_FALLBACK_CALLS"\n')
deferred_launcher.chmod(0o755)
deferred_script = r'''
start=0; probe=0; sid=$1; repo=$2; branch=$3; state=$4; Q=$5; here=$6
fromq=$7; AFRUN=$8; proof_tip=$9; wt=$repo
qctx=(--cap 3 --launchctl "$here/../tests/nonexistent-launcher" --prefix org.example.claude --jobbin "$here/bin/dispatch")
mode=yolo; yolo=1; handed=0; rc=0; ho_judged=0; ho_spec_defer=0
ho_m=; ho_rule=; ho_by=; launched=0; fix_round=0
requeued_end() { return 1; }
lease_lost_end() { return 1; }
_stale_salvage() { :; }
queue_on() { return 0; }
_classify_build_end() { printf 'clean\037\037\0370\037\n'; }
_head_origin_tip() { printf '%s 1\n' "$proof_tip"; }
yolo_judge() { ho_m=yolo; ho_rule=M; ho_by=yard; ho_spec_defer=1; return 2; }
declined() { printf 'declined: %s\n' "$1"; }
note_launch() { :; }
forced_pin() { return 1; }   # no owner's forced pin here (built-park-landing: yolo_launch carries one)
'''
deferred_script += end_function + "\n" + launch_function + "\nqueue_ended; yolo_launch 0\n"


def deferred_end(e, queue_bin=QB):
    calls = T / "s4-deferred-calls"
    own(calls).unlink(missing_ok=True)
    state = T / "s4-deferred-state.json"
    session = e.get("session") or "s-done"
    state.write_text(json.dumps({"session": session}))
    env = dict(os.environ, DISPATCH_HOST="laptop", S4_FALLBACK_CALLS=str(calls),
               DISPATCH_QUEUE_NOW="10080", DISPATCH_QUEUE_JOB="fleet:%s %s" % (e["key"], e["job_id"]),
               DISPATCH_QUEUE_LEASE="fleet:%s %d" % (e["key"], e.get("lease_n") or 0))
    p = subprocess.run(["bash", "-u", "-c", deferred_script, "deferred-end", session, REPO,
                        e["branch"], str(state), queue_bin, str(B.parent), "fleet:" + e["key"],
                        str(deferred_launcher), SHA3], capture_output=True, text=True, env=env)
    return p, calls.exists()


late, launched = deferred_end(before_done)
ok(late.returncode == 0 and "settled: stale" in late.stdout and not launched and entry("s4done") == before_done,
   "a deferred landing never launches after a stale build settle (%s %s)" % (late.stdout, late.stderr))
e, _ = s4_start("s4deferred", host="laptop", at=10000, sid="s-deferred")
unread, launched = deferred_end(e, str(T / "missing-queue-handler"))
ok(unread.returncode == 0 and not launched and entry("s4deferred")["state"] == "running",
   "a deferred landing never launches after an unreadable build settle (%s %s)" % (unread.stdout, unread.stderr))
partial_queue = T / "s4-partial-queue.py"
partial_queue.write_text('print("settled: parked")\nraise SystemExit(4)\n')
partial, launched = deferred_end(e, str(partial_queue))
ok(partial.returncode == 0 and not launched and entry("s4deferred")["state"] == "running",
   "a deferred landing requires a successful settle exit as well as its parked word")
accepted, launched = deferred_end(e)
ok(accepted.returncode == 0 and "settled: parked" in accepted.stdout and launched
   and entry("s4deferred")["park"]["code"] == "land",
   "a deferred landing still launches after its own built park is confirmed (%s %s)" % (accepted.stdout, accepted.stderr))

print("S4: the cancel, spawn, dead-run and retirement handlers keep the ledger job")
reset()
s4_ledger_hosts()
e = s4_claim("s4cancel")
rc, out, err = cli("cancel", "fleet:repo--s4cancel", *CTX, at=10050)
cancelled = entry("s4cancel")
ok(rc == 0 and cancelled["state"] == q.DONE and cancelled["proof"]["road"] == "cancelled",
   "cancel_entry through cancel: done with cancellation proof, never removed (%s %s)" % (out, err))

reset()
s4_ledger_hosts()
enqueue("s4spawn", at=10000)
with patch.object(q, "now", return_value=10010), \
        patch.object(q, "claim_refusal", return_value=("fixture brief has no review", True)), \
        patch.object(q, "start_job") as spawn, contextlib.redirect_stdout(io.StringIO()):
    q.main(["claim", *CTX, "--host", "laptop"])
spawned = entry("s4spawn")
ok(spawned["state"] == q.PARKED and spawned["park"]["cls"] == "job" and not spawn.called,
   "_claim spawn gate: final refusal parks its job before any launcher starts")

reset()
s4_ledger_hosts()
e, _ = s4_start("s4died", sid="s-dead")
record_of(e, pid=99999999)
cli("sweep", *CTX, at=11000 - q.SETTLE_GRACE)
ok(entry("s4died")["state"] == "running", "a missing process alone gives the launcher time to settle")
rc, _, err = cli("sweep", *CTX, at=11000)
dead = entry("s4died")
ok(rc == 0 and dead["state"] == "queued" and dead["history"][-1]["cls"] == "host",
   "_sweep died road: a dead run settles host and keeps its job (%s)" % err)

reset()
s4_ledger_hosts()
e, _ = s4_start("s4unproved", sid="s-unproved")
record_of(e, ended=10730, end_reason="idle after its last turn")
cli("sweep", *CTX, at=11000)
ok(entry("s4unproved")["state"] == "running", "_sweep lets the supervisor publish its build proof first")
cli("sweep", *CTX, at=12000)
unproved = entry("s4unproved")
ok(unproved["state"] == "queued" and unproved["history"][-1]["code"] == "end-unproved",
   "_sweep without completion proof: unknown end, never a built park")

for outcome, cls in (("failed", "unknown"), ("died", "host")):
    reset()
    s4_ledger_hosts()
    e, _ = s4_start("s4-record-" + outcome)
    record_of(e, ended=10730, outcome=outcome)
    cli("sweep", *CTX, at=12000)
    settled_record = entry("s4-record-" + outcome)
    ok(settled_record["state"] == "queued" and settled_record["history"][-1]["cls"] == cls,
       "_sweep with explicit %s record: settles %s, never a built park" % (outcome, cls))

# the landing review (2026-12-05, the rebase onto account-drain S5): a claimed vendor entry whose started word never
# landed and whose record ended on a usage limit settles S5's wait, its host skipped, no budget counted, never the
# ended-unstarted unknown the sweep's gate gave once its outcome tuple lacked `limit`
reset()
s4_ledger_hosts()
e = s4_claim("s4vlimit")
record_of(e, mode="vendor", outcome="limit", turns=2, ended=10730, limit="the week's usage limit",
          end_reason="its login met a usage limit")
cli("sweep", *CTX, at=12000)
vl = entry("s4vlimit")
ok(vl["state"] == "queued" and vl["history"][-1]["cls"] == "wait" and (vl.get("refused_until") or {}).get("laptop")
   and not [x for x in q.step_counted(vl)],
   "_sweep: a claimed vendor entry ended on a usage limit settles wait, this host skipped, no budget (%s)"
   % {f: vl.get(f) for f in ("state", "history", "refused_until")})

# round 2's review (2026-12-05): a clean retry run (vendor_retries) whose started word was lost settles vendor_end_op's
# keep_clean end, the sweep calling it in every live state as main did, never the counted ended-unstarted unknown
reset()
s4_ledger_hosts()
e = s4_claim("s4vclean")
fleet().do([{"op": "set", "key": "repo--s4vclean", "fields": {"vendor_retries": 1}}], "fixture", defer=False)
record_of(e, mode="vendor", outcome="clean", turns=3, ended=10730, end_reason="its vendor build ended clean")
cli("sweep", *CTX, at=12000)
vc = entry("s4vclean")
ok(vc["state"] != "queued" and not [x for x in q.step_counted(vc)]
   and not [x for x in (vc.get("history") or []) if x.get("code") == "ended-unstarted"],
   "_sweep: a claimed clean vendor retry settles its keep_clean end, no budget counted (%s)"
   % {f: vc.get(f) for f in ("state", "history", "park")})

reset()
s4_ledger_hosts()
e, _ = s4_start("s4retired", host="buildbox", sid="s-retired")
with patch.object(q, "now", return_value=10000 + q.RETIRE_FLOOR + 1000), \
        patch.object(q, "tailnet_step", return_value=0), \
        contextlib.redirect_stdout(io.StringIO()):
    rc = q.main(["retire", "buildbox", "--why", "fixture host lost"])
retired = entry("s4retired")
ok(rc == 0 and retired["state"] == "queued" and retired["history"][-1]["cls"] == "host"
   and retired["job_id"] == e["job_id"],
   "cmd_retire with a local bare home: running job settles host and keeps its identity")

reset()
s4_ledger_hosts()
e = s4_claim("s4answer")
enqueue("s4answer", "--resume", "--by", "s-answer", at=10020, host="buildbox")
rc, out, err = cli("mine", "fleet:repo--s4answer", "--label", e["job"], "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]), *CTX, at=10030)
answer = entry("s4answer")
ok(rc == 3 and answer["state"] == "queued" and answer["id"] != e["id"]
   and answer["history"][-1]["cls"] == "wait",
   "mine over an answer held as replace: the old claim never starts, its answer takes the key (%s %s)" % (out, err))

# S4's landing review: a wait refusal with no --wait-s is this host's own, so it skips this host and leaves the
# entry free for every other host at once, as the old refuse op did; a login's cooldown keeps its own end
reset()
s4_ledger_hosts()
e = s4_claim("s4rwait")
rc, out, err = cli("refused", "fleet:repo--s4rwait", "--label", e["job"], "--cls", "wait", "--code", "run-cap",
                   "--why", "the run cap is full", *CTX, host="laptop", at=10050)
rw = entry("s4rwait")
ok(rc == 0 and rw["state"] == "queued" and not rw.get("not_before") and (rw.get("refused_by") or {}).get("laptop") == 10050
   and not q.step_counted(rw),
   "a host-local wait refusal skips only the refusing host, no fleet backoff, no budget (%s %s)" % (rw, err))
rc, _, err = cli("claim", *CTX, host="buildbox", at=10060)
ok(rc == 0 and entry("s4rwait")["state"] == "claimed" and entry("s4rwait").get("claimed_by") == "buildbox",
   "  a peer with room claims it at once (%s)" % (entry("s4rwait"),))

reset()
s4_ledger_hosts()
e = s4_claim("s4rwaits")
rc, _, err = cli("refused", "fleet:repo--s4rwaits", "--label", e["job"], "--cls", "wait", "--code", "after-unlanded",
                 "--wait-s", "300", "--why", "an earlier step has not landed", *CTX, host="laptop", at=10050)
rws = entry("s4rwaits")
ok(rc == 0 and rws["state"] == "queued" and rws.get("not_before") == 10350 and not (rws.get("refused_by") or {}),
   "an explicit --wait-s keeps its fleet-wide backoff (%s)" % (rws,))

# a bare `ended` (a person's `dispatch --end`, dispatch's own fallback, a supervisor started before S4) keeps S3's
# ended settle: parked for a person, never a counted failure another host reruns
reset()
s4_ledger_hosts()
e, _ = s4_start("s4bare", host="laptop", sid="s-bare")
rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-bare", *CTX, host="laptop", at=10050)
bare = entry("s4bare")
ok(rc == 0 and bare["state"] == "parked" and (bare.get("park") or {}).get("cls") == "person"
   and not q.step_counted(bare) and not (bare.get("refused_by") or {}),
   "a bare ended word parks for a person, uncounted, with no host skip (%s %s)" % (bare, err))

# a claimed finish's refusal from this host's own state carries a class that spends no budget
reset()
s4_ledger_hosts()
e = s4_claim("s4fsw", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
for i in range(6):
    hst = ("laptop", "buildbox")[i % 2]
    cur = entry("s4fsw")
    if cur["state"] != "claimed":
        rc, _, err = cli("claim", *CTX, host=hst, at=10000 + 4000 * i, **s4_fenv)
        cur = entry("s4fsw")
    if cur["state"] != "claimed":
        break
    cli("refused", "fleet:repo--s4fsw", "--label", cur["job"], "--skip-hour", "--cls", "arm", "--code", "landings-off",
        "--why", "the landing switch is off on this Mac", *CTX, host=cur.get("claimed_by") or hst,
        at=10000 + 4000 * i + 10, **s4_fenv)
fsw = entry("s4fsw")
ok(fsw["state"] != "parked" and not q.step_counted(fsw),
   "a finish refused for its host's switch (arm) never spends its budget (%s)" % (fsw,))

# the second landing review: a wait refusal on the entry's only host (pinned there) writes no skip there, and one on
# a host it only prefers releases the preference without a skip; a host's login refusal (arm with its skip) holds no
# other host; a new refusal replaces an old deadline; a claimed finish's own-state refusal spends no budget
reset()
s4_ledger_hosts()
e = s4_claim("s4rwpin", "--pin", "laptop", "--why", "local device", at=10000)
rc, _, err = cli("refused", "fleet:repo--s4rwpin", "--label", e["job"], "--cls", "wait", "--code", "run-cap",
                 "--why", "the run cap is full", *CTX, host="laptop", at=10050)
rp = entry("s4rwpin")
ok(rc == 0 and rp["state"] == "queued" and not (rp.get("refused_by") or {}).get("laptop") and not rp.get("not_before"),
   "a wait refusal on a pinned entry's only host writes no skip there (%s %s)" % (rp, err))
rc, _, err = cli("claim", *CTX, host="laptop", at=10060)
ok(rc == 0 and entry("s4rwpin")["state"] == "claimed", "  its host claims it again once room frees (%s)" % (entry("s4rwpin"),))

reset()
s4_ledger_hosts()
e = s4_claim("s4rwpsk", "--pin", "laptop", "--why", "local device", at=10000)
rc, _, err = cli("refused", "fleet:repo--s4rwpsk", "--label", e["job"], "--skip-hour", "--cls", "wait", "--code", "account-limits",
                 "--why", "no account may run this now", *CTX, host="laptop", at=10050)
rk = entry("s4rwpsk")
ok(rc == 0 and (rk.get("refused_by") or {}).get("laptop") == 10050 and not rk.get("not_before"),
   "a login's skip-hour refusal still skips a pinned entry's only host (%s %s)" % (rk, err))

# the fix round's review: claim_back's hand-back (an unanswered start word) is a wait under --start-held; five on
# one host spend no budget and park nothing, where `host` counted each and parked at the fifth
reset()
s4_ledger_hosts()
cb_ok = True
for i in range(5):
    e = s4_claim("s4cb", at=10000 + 100 * i) if i == 0 else None
    if i:
        rc, _, err = cli("claim", *CTX, host="laptop", at=10000 + 100 * i)
        e = entry("s4cb")
        cb_ok = cb_ok and rc == 0 and e.get("state") == "claimed"
    rc, _, err = cli("refused", "fleet:repo--s4cb", "--label", e["job"], "--start-held", "--cls", "wait", "--code", "queue-unread",
                     "--why", "the queue did not confirm the start of fleet:repo--s4cb", *CTX, host="laptop", at=10050 + 100 * i)
    cb_ok = cb_ok and rc == 0
cb = entry("s4cb")
ok(cb_ok and cb["state"] == "queued" and len(q.step_counted(cb)) == 0 and not (cb.get("refused_by") or {}).get("laptop"),
   "five claim_back hand-backs (wait, start-held) leave the job queued, nothing counted, no host skipped (%s)"
   % ((cb.get("state"), len(q.step_counted(cb)), cb.get("refused_by")),))

reset()
s4_ledger_hosts()
e = s4_claim("s4rwpref", "--prefer", "laptop", at=10000)
rc, _, err = cli("refused", "fleet:repo--s4rwpref", "--label", e["job"], "--cls", "wait", "--code", "run-cap",
                 "--why", "the run cap is full", *CTX, host="laptop", at=10050)
rf = entry("s4rwpref")
ok(rc == 0 and rf.get("prefer_off") and not (rf.get("refused_by") or {}).get("laptop"),
   "a wait refusal on a preferred host releases the preference, no skip (%s %s)" % (rf, err))

reset()
s4_ledger_hosts()
e = s4_claim("s4rarm", at=10000)
rc, _, err = cli("refused", "fleet:repo--s4rarm", "--label", e["job"], "--skip-hour", "--cls", "arm", "--code", "no-login",
                 "--why", "no login with room on laptop", *CTX, host="laptop", at=10050)
ra = entry("s4rarm")
ok(rc == 0 and ra["state"] == "queued" and not ra.get("not_before") and (ra.get("refused_by") or {}).get("laptop") == 10050,
   "a host's login refusal skips that host and sets no fleet backoff (%s %s)" % (ra, err))
rc, _, err = cli("claim", *CTX, host="buildbox", at=10060)
ok(rc == 0 and entry("s4rarm").get("claimed_by") == "buildbox", "  a host with the login claims it at once (%s)" % (entry("s4rarm"),))

reset()
s4_ledger_hosts()
e = s4_claim("s4rstale", at=10000)
rc, _, err = cli("refused", "fleet:repo--s4rstale", "--label", e["job"], "--host-failure", "--cls", "host", "--code", "dirty",
                 "--why", "its worktree is dirty here", *CTX, host="laptop", at=10050)
cur = entry("s4rstale")
old_until = (cur.get("refused_until") or {}).get("laptop")
rc, _, err = cli("claim", *CTX, host="laptop", at=(old_until or 10050) + 10)
cur = entry("s4rstale")
if cur["state"] == "claimed" and cur.get("claimed_by") == "laptop":
    rc, _, err = cli("refused", "fleet:repo--s4rstale", "--label", cur["job"], "--cls", "wait", "--code", "headroom",
                     "--why", "memory headroom", *CTX, host="laptop", at=(old_until or 10050) + 20)
    rs = entry("s4rstale")
    ok("laptop" not in (rs.get("refused_until") or {}) and (rs.get("refused_by") or {}).get("laptop") == (old_until or 10050) + 20,
       "a new wait refusal replaces the host's expired deadline (%s %s)" % (rs, err))
else:
    ok(False, "the stale-deadline case could not reclaim on laptop (%s %s)" % (cur, err))

reset()
s4_ledger_hosts()
e = s4_claim("s4fsr", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
for i in range(6):
    cur = entry("s4fsr")
    if cur["state"] != "claimed":
        rc, _, err = cli("claim", *CTX, host="laptop", at=10000 + 4000 * i, **s4_fenv)
        cur = entry("s4fsr")
    if cur["state"] != "claimed":
        break
    cli("refused", "fleet:repo--s4fsr", "--label", cur["job"], "--cls", "wait", "--code", "start-refused",
        "--why", "another start on this worktree is under way", *CTX, host="laptop", at=10000 + 4000 * i + 10, **s4_fenv)
fsr = entry("s4fsr")
ok(fsr["state"] != "parked" and not q.step_counted(fsr) and not fsr.get("not_before"),
   "a finish refused for its host's own state (wait) never spends its budget nor backs off (%s)" % (fsr,))

# fix round, item 3: a claimed finish's final refusal (a classless `failed`, autofinish-run's claim_final) keeps its
# tombstone, as main did; requeued, every host would claim the stopped tip again
reset()
s4_ledger_hosts()
e = s4_claim("s4ffinal", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
rc, _, err = cli("failed", "fleet:repo--s4ffinal", "--label", e["job"],
                 "--why", "FAILED: its run on this tip ended launched — no retry on the same tip", *CTX,
                 host="laptop", at=10050, **s4_fenv)
ff = entry("s4ffinal")
ok(rc == 0 and ff["state"] == "ended" and not ff.get("not_before") and not (ff.get("refused_by") or {}),
   "a claimed finish's classless final refusal keeps its tombstone, never requeued (%s %s)" % (ff, err))
e = s4_claim("s4ffwait", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
rc, _, err = cli("failed", "fleet:repo--s4ffwait", "--label", e["job"], "--why", "its earlier run is still going after 5m",
                 *CTX, host="laptop", at=10050, **s4_fenv)
ok(rc == 0 and entry("s4ffwait")["state"] == "queued",
   "  a classless prev-running word still waits, no tombstone (%s %s)" % (entry("s4ffwait"), err))
# round 2's review: a claimed finish's start ended by a signal (dispatch's cleanup, its trap now on the landq road too)
# says `host signal` and is handed back, never tombstoned as a final refusal is
e = s4_claim("s4ffsig", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
rc, _, err = cli("failed", "fleet:repo--s4ffsig", "--label", e["job"], "--cls", "host", "--code", "signal",
                 "--why", "FAILED: its start was stopped by a signal", *CTX, host="laptop", at=10050, **s4_fenv)
fs = entry("s4ffsig")
ok(rc == 0 and fs["state"] == "queued" and fs.get("kind") == "finish",
   "  a claimed finish's start stopped by a signal (host signal) is handed back, no tombstone (%s %s)" % (fs, err))

# fix round, item 10: a built settle whose finish finish_bad refuses parks built in the same write, never left running
bad_fin = {"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True, "hold": False, "merge": False,
           "owed": ["docs/x.md S1"]}
E, k = lrun("s4badfin")
op = q.settle_op(k, E[k], q.claim_condition(E[k]), "built", None, "built", "completed build",
                 finish=bad_fin, finish_meta={"prefer": "laptop"}, proof={"tip": SHA3, "tip_on_origin": True})
result = run(E, op)
bf = E[k]
ok(result == (True, q.PARKED) and bf.get("kind") != q.FINISH and bf.get("tip") == SHA3
   and "landing was refused" in json.dumps(bf.get("park")),
   "a built settle with a refused finish parks built, saying why (%s, %s)" % (result, bf))

# fix round, item 9: the built park keeps a vendor end's words, as the ended road does
E, k = lrun("s4vfields")
op = q.settle_op(k, E[k], q.claim_condition(E[k]), "built", None, "built", "completed build",
                 fields={"vendor_end_session": "v-1", "vendor_next": "parked built"},
                 proof={"tip": SHA3, "tip_on_origin": True})
result = run(E, op)
vf = E[k]
ok(result == (True, q.PARKED) and vf.get("vendor_end_session") == "v-1" and vf.get("vendor_next") == "parked built",
   "a vendor built end's words ride on its built park (%s, %s)" % (result, vf))

# build review round 1 (the fix round): a vendor build's cap end, dispatch's word carrying no why, parks with the
# vendor op's words, so its card names the round record, never a bare "cap" or "its run ended"
class CapStore(ViewStore):
    name = "fleet"


E, k = lrun("s4vcap", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"])
rec = {"mode": "vendor", "outcome": "cap", "turns": 3, "session": "sess-run", "ended": 300,
       "end_reason": "its review loop ended cap: 3 rounds, 2 real left", "tip": "a" * 40}
cards = []
word = SimpleNamespace(outcome="failed", cls="unfinished", code="cap", park=True, why=None, finish_spec=None, wait_s=0,
                       session="sess-run", tip=None, tip_on_origin=False)
with patch.object(q, "park_card", lambda st, key, ent, host, why, at, **kw: cards.append(why)), \
        patch.object(q, "records", lambda *x, **kw: []), contextlib.redirect_stdout(io.StringIO()):
    q._branch_word_ended(CapStore(E), k, E[k], None, rec, word, REPO, "laptop", None)
vc = E[k]
ok(vc["state"] == "parked" and "3 rounds, 2 real left" in json.dumps(vc.get("park"))
   and cards and "3 rounds, 2 real left" in cards[0],
   "a vendor cap end's park and card name its round record (%s, %s)" % (vc.get("park"), cards))

print("park-prevention S4 (docs/park-prevention-2026-12-06.md): a claimed finish handed back with its code backs off,")
print("parks at the fifth with its card, and the sweep proves its wake")
reset()
s4_ledger_hosts()
# pinned to laptop: a tip held is the claimer's own cause, which parks the entry only where no other host may run it
e = s4_claim("s4hb", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, "--pin", "laptop", "--why", "local device",
             host="laptop", at=10000, **s4_fenv)
hb_seen, others = [], []
for i in range(6):
    at = 10000 + 8000 * i   # past each wait (4800 at most here)
    cur = entry("s4hb")
    if cur["state"] != "claimed":
        cli("claim", *CTX, host="laptop", at=at, **s4_fenv)
        cur = entry("s4hb")
    if cur["state"] != "claimed":
        break
    rc, out, err = cli("refused", "fleet:repo--s4hb", "--label", cur["job"], "--cls", "wait", "--code", "tip-held",
                       "--why", "a refusal no wait fixes holds this tip", *CTX, host=cur["claimed_by"], at=at + 5,
                       **s4_fenv)
    got = entry("s4hb")
    hb_seen.append((got["state"], int((got.get("refused_until") or {}).get("laptop") or 0) - (at + 5)
                    if got["state"] == "queued" else None, got.get("not_before")))
    others.append(q.refusal_active(got, "buildbox", at + 10))
hb = entry("s4hb")
ok(hb_seen == [("queued", 600, None), ("queued", 1200, None), ("queued", 2400, None), ("queued", 4800, None),
               ("parked", None, None)] and not any(others),
   "five hand-backs of tip-held from one host: that host skipped 10, 20, 40 and 80 minutes, no other held, then parked "
   "(%s %s)" % (hb_seen, others))
pk = hb.get("park") or {}
ok(pk.get("cls") == q.HANDBACK_CLS and pk.get("wake") == "tip-moved" and pk.get("tip") == SHA3 and not q.step_counted(hb),
   "  class handback, waking when its tip moves, no budget spent (%s)" % pk)
hb_cards = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == hb["branch"]]
ok(len(hb_cards) == 1 and "it wakes once its branch moves off this tip" in hb_cards[0].get("why", ""),
   "  its one card says the wake (%s)" % [c.get("why") for c in hb_cards])
by = pk.get("by")
q._FRESH.clear(); q._DOWN.clear()
previous_host = q._HOST
try:
    with patch.object(q, "origin_tip", return_value=SHA3), patch.object(q, "no_origin", return_value=False), \
            contextlib.redirect_stdout(io.StringIO()):
        q.main(["sweep", *CTX, "--host", by])
    held = entry("s4hb")
    q._FRESH.clear(); q._DOWN.clear()
    with patch.object(q, "origin_tip", return_value="e" * 40), patch.object(q, "no_origin", return_value=False), \
            contextlib.redirect_stdout(io.StringIO()) as said:
        q.main(["sweep", *CTX, "--host", "buildbox"])
finally:
    q._HOST = previous_host
ok(held["state"] == "parked", "  a sweep while origin is still on the tip keeps it parked")
woke = entry("s4hb")
ok(woke["state"] == "done" and (woke.get("proof") or {}).get("road") == "superseded" and woke.get("job_id") == hb["job_id"],
   "  once origin moves off the tip, any host's sweep proves the job superseded: its tip can never start (%s)"
   % {f: woke.get(f) for f in ("state", "proof")})
ok("woke fleet:repo--s4hb (tip-moved)" in said.getvalue()
   and [ev for ev in events("handback-woken") if ev.get("wake") == "tip-moved"],
   "  and says so, with its event, once its write landed (%s)" % said.getvalue()[-300:])

print("  a stuck key's wake: a person's start during the sweep's pass keeps the woken landing on its host")
reset()
s4_ledger_hosts()
s4_claim("s4sk", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
for i in range(6):
    at = 10000 + 8000 * i
    cur = entry("s4sk")
    if cur["state"] != "claimed":
        cli("claim", *CTX, host="laptop", at=at, **s4_fenv)
        cur = entry("s4sk")
    if cur["state"] != "claimed":
        break
    cli("refused", "fleet:repo--s4sk", "--label", cur["job"], "--cls", "wait", "--code", "stuck-key",
        "--why", "its lander key is stuck past the lander's caps", *CTX, host=cur["claimed_by"], at=at + 5, **s4_fenv)
sk = entry("s4sk")
skp = sk.get("park") or {}
ok(sk["state"] == "parked" and skp.get("wake") == "lander-reset" and skp.get("by") == "laptop",
   "  five stuck-key hand-backs from laptop park it, waking at its key's reset there (%s)" % skp)
# the person's start that resets the key (autofinish-run's start_here, past a queue that did not answer) writes its run
# record before the reset, so the record appears after the pass's first read of the records and before the wake
live = []
person = {"session": "sess-person", "repo": REPO, "branch": sk["branch"], "pid": 4242, "proc_start": "x"}
q._FRESH.clear(); q._DOWN.clear()
previous_host = q._HOST
try:
    with patch.object(q, "records", lambda *x, **kw: list(live)), patch.object(q, "rec_alive", lambda r: True), \
            patch.object(q, "lander_wake", lambda repo, br, code, reason=None, **kw: live.append(person) or "woken: %s reset" % code), \
            patch.object(q, "origin_tip", return_value=SHA3), patch.object(q, "no_origin", return_value=False), \
            contextlib.redirect_stdout(io.StringIO()):
        q.main(["sweep", *CTX, "--host", "laptop"])
finally:
    q._HOST = previous_host
sk = entry("s4sk")
ok(sk["state"] == "queued" and (sk.get("running_on") or "").lower() == "laptop" and live,
   "  the wake reads the records again once proved: the person's run, begun during the pass, holds it to laptop, "
   "so no host starts the branch beside it (%s)" % {f: sk.get(f) for f in ("state", "running_on")})
ok(not sk.get("attempts") and not sk.get("last_refusal") and not sk.get("handbacks"),
   "  the wake starts its claim counters afresh: the hand-backs were never runs, so no queue-stuck card follows the "
   "proved wake (%s)" % {f: sk.get(f) for f in ("attempts", "last_refusal", "handbacks")})

print("  a run of the branch started while a hand-back park stands holds it there, as it held the queued entry")


def s4_stuck_park(topic):
    """TOPIC's landing parked by five stuck-key hand-backs from laptop, no run of its branch live anywhere."""
    reset()
    s4_ledger_hosts()
    s4_claim(topic, "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
    for i in range(6):
        at = 10000 + 8000 * i
        cur = entry(topic)
        if cur["state"] != "claimed":
            cli("claim", *CTX, host="laptop", at=at, **s4_fenv)
            cur = entry(topic)
        if cur["state"] != "claimed":
            break
        cli("refused", "fleet:repo--" + topic, "--label", cur["job"], "--cls", "wait", "--code", "stuck-key",
            "--why", "its lander key is stuck past the lander's caps", *CTX, host=cur["claimed_by"], at=at + 5, **s4_fenv)
    got = entry(topic)
    assert got["state"] == "parked" and not (got.get("park") or {}).get("live_on"), got
    return got


def s4_sweep(host, recs, wake):
    """One sweep on HOST in this process, its run records RECS, `lander wake` answering WAKE."""
    q._FRESH.clear(); q._DOWN.clear()
    previous = q._HOST
    try:
        with patch.object(q, "records", lambda *x, **kw: list(recs)), patch.object(q, "rec_alive", lambda r: True), \
                patch.object(q, "lander_wake", lambda repo, br, code, reason=None, **kw: wake), \
                patch.object(q, "origin_tip", return_value=SHA3), patch.object(q, "no_origin", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()):
            q.main(["sweep", *CTX, "--host", host])
    finally:
        q._HOST = previous


sl = s4_stuck_park("s4sl")
rc, _, err = cli("started", "--repo", REPO, "--branch", sl["branch"], "--session", "sess-bb", *CTX, host="buildbox",
                 at=60000, **s4_fenv)
slp = entry("s4sl").get("park") or {}
ok(rc == 0 and slp.get("live_on") == "buildbox" and slp.get("live_at") == 60000 and slp.get("code") == "stuck-key",
   "  a run's started word on buildbox marks the park live there, as the queued entry's running_on (the fresh loop's "
   "round 2: %s %s)" % (rc, slp))
s4_sweep("laptop", [], "woken: stuck-key reset")
sl = entry("s4sl")
ok(sl["state"] == "queued" and (sl.get("running_on") or "").lower() == "buildbox",
   "  the park's own host proves the key reset: its wake keeps the branch on buildbox, where the run is, though none "
   "is live on laptop (%s)" % {f: sl.get(f) for f in ("state", "running_on")})
se = s4_stuck_park("s4se")
cli("started", "--repo", REPO, "--branch", se["branch"], "--session", "sess-bb", *CTX, host="buildbox", at=60000,
    **s4_fenv)
rc, _, err = cli("ended", "--repo", REPO, "--branch", se["branch"], "--session", "sess-bb", *CTX, host="buildbox",
                 at=60100, **s4_fenv)
sep = entry("s4se")
ok(rc == 0 and sep["state"] == "parked" and "live_on" not in (sep.get("park") or {})
   and "live_at" not in (sep.get("park") or {}) and (sep.get("park") or {}).get("code") == "stuck-key",
   "  that run's end word frees the hold and leaves the park as it was (%s %s)" % (rc, sep.get("park")))
sd = s4_stuck_park("s4sd")
cli("started", "--repo", REPO, "--branch", sd["branch"], "--session", "sess-lp", *CTX, host="laptop", at=60000, **s4_fenv)
s4_sweep("laptop", [], None)
sdp = entry("s4sd")
ok(sdp["state"] == "parked" and "live_on" not in (sdp.get("park") or {}),
   "  a run on the park's host that died with no end word: that host's sweep, finding none live, frees the hold (%s)"
   % sdp.get("park"))
cli("started", "--repo", REPO, "--branch", sd["branch"], "--session", "sess-lp2", *CTX, host="laptop", at=61000,
    **s4_fenv)
sd_seen = int(entry("s4sd").get("seen_at") or 0)
s4_sweep("laptop", [{"session": "sess-lp2", "repo": REPO, "branch": sd["branch"], "pid": 4244, "proc_start": "x"}], None)
sdl = entry("s4sd")
ok((sdl.get("park") or {}).get("live_on") == "laptop" and sdl["state"] == "parked"
   and int(sdl.get("seen_at") or 0) > max(sd_seen, 61000),
   "  one still live there keeps it, sighted afresh each pass as a queued entry's is, so retire's floor never drops a "
   "live run's hold (the fresh loop's round 3: %s %s)" % (sdl.get("park"), sdl.get("seen_at")))
sp = s4_stuck_park("s4sp")
cli("started", "--repo", REPO, "--branch", sp["branch"], "--session", "sess-lp", *CTX, host="laptop", at=60000, **s4_fenv)
with patch.object(q, "held_here", lambda repo, br, **kw: "its worktree here holds 2 commits origin lacks"):
    s4_sweep("laptop", [], None)
spp = entry("s4sp")
ok(spp["state"] == "parked" and "live_on" not in (spp.get("park") or {}) and (spp.get("host") or "").lower() == "laptop"
   and spp.get("pinned_why") == "its worktree here holds 2 commits origin lacks",
   "  a dead run that left work origin lacks: the sweep's free pins the step there, as a queued entry's free does (%s)"
   % {f: spp.get(f) for f in ("host", "pinned_why", "park")})

print("  a claim's run found live by the sweep, its started word lost: its start ends the hand-back episode")
reset()
s4_ledger_hosts()
s4_claim("s4rc", "--kind", "finish", "--tip", SHA3, "--finish", fin_json, host="laptop", at=10000, **s4_fenv)
for i in range(2):
    at = 10000 + 8000 * i
    cur = entry("s4rc")
    if cur["state"] != "claimed":
        cli("claim", *CTX, host="laptop", at=at, **s4_fenv)
        cur = entry("s4rc")
    cli("refused", "fleet:repo--s4rc", "--label", cur["job"], "--cls", "wait", "--code", "pr-held",
        "--why", "PR #7 is held already (refinish at abc1234)", *CTX, host="laptop", at=at + 5, **s4_fenv)
cli("claim", *CTX, host="laptop", at=30000, **s4_fenv)
rc_e = entry("s4rc")
ok(rc_e["state"] == "claimed" and (rc_e.get("handbacks") or {}).get("pr-held"),
   "  claimed again with two pr-held hand-backs counted (%s)" % {f: rc_e.get(f) for f in ("state", "handbacks")})
live_rec = {"queue": "fleet:repo--s4rc", "queue_job": rc_e["job"], "started": 30010, "session": "sess-rc", "repo": REPO,
            "branch": rc_e["branch"], "pid": 4243, "proc_start": "x"}
q._FRESH.clear(); q._DOWN.clear()
previous_host = q._HOST
try:
    with patch.object(q, "records", lambda *x, **kw: [live_rec]), patch.object(q, "rec_alive", lambda r: True), \
            patch.object(q, "origin_tip", return_value=SHA3), patch.object(q, "no_origin", return_value=False), \
            contextlib.redirect_stdout(io.StringIO()):
        q.main(["sweep", *CTX, "--host", "laptop"])
finally:
    q._HOST = previous_host
rc_e = entry("s4rc")
ok(rc_e["state"] == "running" and rc_e.get("session") == "sess-rc" and not rc_e.get("handbacks"),
   "  the sweep marks it running from its record, and that start ends the hand-backs as fire_started's does "
   "(round 5: %s)" % {f: rc_e.get(f) for f in ("state", "session", "handbacks")})

print("  handback_woken: whose sweep judges which wake")


def label_only_seen(x):
    label_only.append(x)
base = dict(ljob("hw", branch="claude/laptop/2026-11-25-hw"), kind=q.FINISH, tip=SHA3, state=q.PARKED)


def hw(code, wake, by, **kw):
    return dict(base, park=dict({"reason": "r", "cls": q.HANDBACK_CLS, "code": code, "at": 1, "by": by, "wake": wake,
                                 "tip": SHA3}, **kw))


asked, label_only = [], []
q._RETIRED["v"] = {"gonehost"}
try:
    with patch.object(q, "lander_wake", lambda repo, br, code, reason=None, label_only=False:
                      asked.append((code, reason)) or label_only_seen(label_only) or "woken: %s" % code), \
            patch.object(q, "origin_tip", return_value="e" * 40):
        ok(q.handback_woken(hw("stuck-key", "lander-reset", "laptop"), "laptop") == "woken: stuck-key",
           "a stuck key's reset is read on the host the park names")
        ok(q.handback_woken(hw("stuck-key", "lander-reset", "laptop"), "buildbox") is None
           and q.handback_woken(hw("pr-held", "hold-gone", "laptop"), "buildbox") is None,
           "  never on another live host: only the putting host's store holds the key and the hold")
        ok(q.handback_woken(hw("pr-held", "hold-gone", "laptop"), "laptop") == "woken: pr-held",
           "  the hold's end likewise, read there")
        ok("retired" in (q.handback_woken(hw("stuck-key", "lander-reset", "gonehost"), "laptop") or "")
           and "retired" in (q.handback_woken(hw("pr-held", "hold-gone", "gonehost"), "laptop") or ""),
           "  a retired host's: its store went with it, and no other host's claim reads one")
        ok(q.handback_woken(hw("hold-no-record", "label-gone", "gonehost"), "laptop") == "woken: hold-no-record"
           and q.handback_woken(hw("hold-no-record", "label-gone", "-"), "laptop") == "woken: hold-no-record",
           "a label's removal: a retired host's park, or one naming none, is any host's to read")
        ok(q.handback_woken(hw("hold-no-record", "label-gone", "buildbox"), "laptop") is None,
           "  a live host's park is that host's")
        ok(q.handback_woken(hw("hold-no-record", "label-gone", "laptop"), "laptop") == "woken: hold-no-record",
           "  and read there")
        ok(q.handback_woken(hw("tip-held", "tip-moved", "laptop"), "laptop").startswith("origin's")
           and q.handback_woken(hw("tip-held", "tip-moved", "buildbox"), "laptop").startswith("origin's"),
           "a tip moved on origin: woken, by origin's answer, on any host that holds the repo")
        ok(q.handback_woken(hw("tip-held", "lander-reset", "laptop"), "laptop") is None
           and q.handback_woken(dict(hw("stuck-key", "lander-reset", "laptop"), park=dict(hw("x", "y", "laptop")["park"],
                                                                                          cls="budget")), "laptop") is None,
           "  a park whose wake is not its code's, or no hand-back park at all, is never woken here")
        ok(q.handback_woken(dict(hw("pr-held", "hold-gone", "laptop"), branch="main"), "laptop") is None,
           "  nor a branch off the pattern")
    with patch.object(q, "origin_tip", return_value=None):
        ok(q.handback_woken(hw("tip-held", "tip-moved", "laptop"), "laptop") is None, "  an origin that did not answer keeps it")
    with patch.object(q, "origin_tip", return_value=SHA3):
        ok(q.handback_woken(hw("tip-held", "tip-moved", "laptop"), "laptop") is None, "  nor does origin on the same tip")
    with patch.object(q, "origin_tip", return_value=""):
        ok(q.handback_woken(hw("tip-held", "tip-moved", "laptop"), "laptop") is None, "  a branch gone is park_spent's")
finally:
    q._RETIRED.pop("v", None)
ok([c for c, _ in asked] == ["stuck-key", "pr-held", "hold-no-record", "hold-no-record", "hold-no-record"],
   "  lander wake asked only where the park is that host's to read (%s)" % asked)
ok(label_only == [False, False, True, True, False],
   "  another host judges a label's removal by the label alone, never its own store's hold records; the putter reads "
   "its own (%s)" % label_only)
ok([r for _, r in asked] == [None, None, None, None, None],
   "  a pr-held park of a finish no road holds asks with no --reason (%s)" % asked)
ok([q.finish_hold_reason({"finish": f}) for f in ({"by": "lander", "road": "refinish"}, {"by": "lander", "road": "login"},
                                                    {"by": "chain"}, {"by": "handed"}, {})]
   == ["refinish", "relaunch", "relaunch", None, None],
   "  finish_hold_reason: the hold its start takes, as autofinish-run's start_hold_reason (a lander road's, a chain's)")
asked = []
with patch.object(q, "lander_wake", lambda repo, br, code, reason=None, **kw: asked.append((code, reason)) and None or "woken"):
    q.handback_woken(dict(hw("pr-held", "hold-gone", "laptop"), finish={"by": "lander", "road": "refinish"}), "laptop")
    q.handback_woken(dict(hw("stuck-key", "lander-reset", "laptop"), finish={"by": "lander", "road": "refinish"}), "laptop")
ok(asked == [("pr-held", "refinish"), ("stuck-key", None)],
   "  a lander refinish's pr-held park asks with its road's hold, so its own unstarted record wakes it; no other code "
   "carries one (%s)" % asked)
wake_argv = []


def wake_run(rc, said):
    """subprocess.run as `autofinish-run lander wake` answers, checking the words dispatch-queue sends it against the
    verb's own parser (the trap: a stub that takes any argument hides the tool's refusal)."""
    def run(argv, **kw):
        wake_argv.append(argv)
        assert argv[1].endswith("/autofinish-run") and argv[2:4] == ["lander", "wake"], argv
        assert kw.get("stdin") == q.subprocess.DEVNULL and kw.get("timeout"), kw
        ns = af.lander_parser().parse_args(argv[3:])
        assert (ns.repo, ns.branch, ns.worktree) == (REPO, "claude/laptop/2026-11-25-hw", None), ns
        assert (ns.code, ns.label_only) in (("pr-held", False), ("hold-no-record", True)), ns
        assert ns.reason in (None, "refinish"), ns
        return SimpleNamespace(returncode=rc, stdout=said)
    return run


af = importlib.machinery.SourceFileLoader("af_hb", str(B / "autofinish-run")).load_module()
with patch.object(q.subprocess, "run", side_effect=wake_run(3, "holds: x\n")):
    ok(q.lander_wake(REPO, "claude/laptop/2026-11-25-hw", "pr-held") is None, "lander wake's exit 3: it holds")
with patch.object(q.subprocess, "run", side_effect=q.subprocess.TimeoutExpired("x", 1)):
    ok(q.lander_wake(REPO, "claude/laptop/2026-11-25-hw", "pr-held") is None, "  a lander wake past its time keeps it")
with patch.object(q.subprocess, "run", side_effect=wake_run(0, "woken: off\n")):
    ok(q.lander_wake(REPO, "claude/laptop/2026-11-25-hw", "pr-held") == "woken: off", "  exit 0: its line")
    ok(q.lander_wake(REPO, "claude/laptop/2026-11-25-hw", "pr-held", "refinish") == "woken: off"
       and wake_argv[-1][-2:] == ["--reason", "refinish"], "  a road's hold reason rides as --reason")
    ok(q.lander_wake(REPO, "claude/laptop/2026-11-25-hw", "hold-no-record", label_only=True) == "woken: off"
       and wake_argv[-1][-1] == "--label-only", "  another host's label read rides as --label-only")
ok(len(wake_argv) == 4, "  its words read by lander wake's own parser (%s)" % wake_argv[:1])
ok(set(q.HANDBACK_WAKES) == set(q.HANDBACK_SAID) and set(q.HANDBACK_WAKES.values()) == set(q.HANDBACK_WAKE_SAID),
   "every hand-back code says its cause and its wake")
ok(set(af.HANDBACK_CODES) == set(q.HANDBACK_WAKES) and set(af.WAKE_CODES) == {c for c, w in q.HANDBACK_WAKES.items()
                                                                                if w not in ("tip-moved", "store-reads")},
   "autofinish-run's hand-back codes are the queue's, and lander wake reads every one neither origin nor the answer store does (%s)"
   % (af.HANDBACK_CODES,))
# vendor-pending-carry (2026-12-16): a put of another step sheds the pending state; the same step, rank aside, keeps it.
for ledger_entry, state in ((True, "queued"), (False, "queued"), (False, "ended")):
    # note first is the order dispatch writes; note inheritance appends the kept note last (r1 of fix round 1)
    for same_step, omit_note, note_first in ((True, False, False), (True, True, False), (True, False, True),
                                             (True, True, True), (False, False, False), (False, False, True)):
        if omit_note and state != "queued":
            continue   # note inheritance belongs to a queued put, never a legacy ended entry
        old_args = (["--note", "pending step", "--harness", "codex"] if note_first
                    else ["--harness", "codex", "--note", "pending step"])
        old = ljob("pending-carry", args=old_args, needs=["codex", "keep"], state=state, outcome="pending", vendor_pending_built=True,
                   vendor_limit_built=True, vendor_pending_retries=2, vendor_pending_at=300, not_before=2100,
                   history=[{"code": "vendor-ci-pending", "cls": "wait", "outcome": "pending"}])
        if not ledger_entry:
            old = {f: v for f, v in old.items() if f not in q.LEDGER_FIELDS}
            old["not_before"] = 2100
        new_args = ((["--harness", "codex"] if omit_note else old_args) + ["--priority", "high"] if same_step
                    else ["--harness", "codex", "--note", "new step"])
        new = dict(old, id="pending-carry-new", state="queued", args=new_args, priority="high")
        carried = ("vendor_pending_built", "vendor_limit_built", "vendor_pending_retries", "vendor_pending_at", "not_before")
        for f in carried:
            new.pop(f, None)
        test_entries = {old["key"]: copy.deepcopy(old)}
        r = run(test_entries, {"op": "put", "key": old["key"], "entry": new})
        got = test_entries[old["key"]]
        if same_step:
            expected = ("vendor_pending_built",) if state == "ended" else carried
            kept = all(got.get(f) == old[f] for f in expected)
        else:
            kept = not any(f in got for f in carried)
        ok(r[0] and got["state"] == "queued" and kept,
           "pending carry: ledger=%s state=%s same step=%s inherited note=%s note first=%s (%s)"
           % (ledger_entry, state, same_step, omit_note, note_first, r))
        if ledger_entry and not same_step:
            backoff = copy.deepcopy(old)
            backoff["history"][-1].update(code="arm-failure", cls="arm", outcome="failed")
            test_entries = {old["key"]: backoff}
            run(test_entries, {"op": "put", "key": old["key"], "entry": new})
            ok(test_entries[old["key"]].get("not_before") == 2100,
               "a new step sheds a pending wait alone: the ledger's failure backoff still stands")
for ledger_entry in (False, True):
    for saved_args, put_args in ((5, []), ([["x"]], []), (["--note", 7], []), (["--note", "x"], 5),
                                 (["--note", "x"], "ab")):
        old = ljob("pending-malformed", args=saved_args)
        new = ljob("pending-malformed", id="pending-malformed-new", args=put_args)
        if not ledger_entry:
            old = {f: v for f, v in old.items() if f not in q.LEDGER_FIELDS}
            new = {f: v for f, v in new.items() if f not in q.LEDGER_FIELDS}
        test_entries = {old["key"]: old, "other": {"state": "queued"}}
        batch, _ = q.apply_changes(test_entries, [{"op": "put", "key": old["key"], "entry": new},
                                                {"op": "set", "key": "other", "fields": {"seen_at": 500}}])
        ok(batch == [(True, "replaced"), (True, "set")] and test_entries[old["key"]]["args"] == put_args
           and test_entries["other"]["seen_at"] == 500,
           "malformed args stay replaceable in a batch: ledger=%s saved=%s put=%s" % (ledger_entry, saved_args, put_args))
for saved_history in ({"old": "record"}, ["old"], [], None):
    old = ljob("pending-history", args=["--note", "old"], history=saved_history, not_before=2100)
    new = ljob("pending-history", id="pending-history-new", args=["--note", "new"])
    test_entries = {old["key"]: old, "other": {"state": "queued"}}
    batch, _ = q.apply_changes(test_entries, [{"op": "put", "key": old["key"], "entry": new},
                                            {"op": "set", "key": "other", "fields": {"seen_at": 500}}])
    ok(batch == [(True, "replaced"), (True, "set")] and test_entries[old["key"]]["args"] == new["args"]
       and test_entries[old["key"]]["not_before"] == 2100 and test_entries["other"]["seen_at"] == 500,
       "a replacement normalizes unread history for its pending-wait judge and completes the batch: %s" % saved_history)
# vendor-pending-retry (2026-12-05): CheckPending requeues twice as a ~30 min timed wait (work, pin and sticky built
# flag kept, 0 budget spent, DISPATCH_VENDOR_PENDING_BUILT exported), parks on the third pending end, resets on a
# person's unpark, and strips vendor_pending_* when transitioning to a finish step.
E, k = lrun("s4vpend", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"])
pwhy = "PENDING CI — no CI verdict within --ci-wait"
for step_i, (end_t, built) in enumerate(((400, True), (2300, False)), 1):
    E[k].update(state="running", running_on="laptop", session="sess-%d" % step_i, lease_n=step_i)
    rec = {"mode": "vendor", "outcome": "pending", "turns": 1, "session": "sess-%d" % step_i, "ended": end_t,
           "end_reason": pwhy, "tip": SHA3, "built": built}
    with patch.object(q, "free_fields", return_value={"running_on": None, "freed_at": end_t, "prefer": "laptop"}):
        op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
    r = run(E, op)
    ok(r == (True, "queued") and E[k]["not_before"] == end_t + 1800 and E[k]["vendor_pending_retries"] == step_i
       and E[k]["vendor_pending_built"] is True and not q.step_counted(E[k]),
       "pending CI wait %d requeues 30 min out with sticky built and 0 budget (%s, %s)" % (step_i, r, E[k]))
    if step_i == 1:
        reput = dict(ljob("s4vpend", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"},
                          args=["--harness", "codex", "--priority", "high"]),
                     id="s4vpend-prio", priority="high")
        nl_E = {k: {f: v for f, v in E[k].items() if f not in q.LEDGER_FIELDS}}
        nl_E[k]["not_before"] = end_t + 1800
        nl_new = {f: v for f, v in reput.items() if f not in q.LEDGER_FIELDS}
        r_nl = run(nl_E, {"op": "put", "key": k, "entry": nl_new})
        ok(r_nl == (True, "replaced") and not q.ledger(nl_E[k]) and nl_E[k].get("vendor_pending_retries") == 1
           and nl_E[k].get("vendor_pending_built") is True and nl_E[k].get("not_before") == end_t + 1800
           and isinstance(nl_E[k].get("vendor_pending_at"), int),
           "non-ledger put over a queued pending wait keeps vendor_pending_* and not_before (%s, %s)" % (r_nl, nl_E[k]))
        r_put = run(E, {"op": "put", "key": k, "entry": reput})
        ok(r_put == (True, "replaced") and E[k].get("vendor_pending_retries") == 1
           and E[k].get("vendor_pending_built") is True and E[k].get("not_before") == end_t + 1800
           and isinstance(E[k].get("vendor_pending_at"), int),
           "a non-person put over a queued pending wait keeps vendor_pending_* and not_before (%s, %s)" % (r_put, E[k]))
import plistlib
sctx = SimpleNamespace(rch="", launchctl=str(T / "launchctl"), prefix="org.example.claude", jobbin=str(B / "dispatch"))
lbl, _ = q.start_job(sctx, fleet(), k, E[k], "org.example.claude.pend")
pfile = next(x for x in q.run_plists(lbl) if x.exists())
penv = plistlib.loads(pfile.read_bytes())["EnvironmentVariables"]
ok(penv.get("DISPATCH_VENDOR_PENDING_BUILT") == "1",
   "start_job forwards DISPATCH_VENDOR_PENDING_BUILT=1 to dispatch (%s)" % (penv,))
E[k].update(state="running", running_on="laptop", session="sess-3", lease_n=3)
rec = {"mode": "vendor", "outcome": "pending", "turns": 1, "session": "sess-3", "ended": 4200,
       "end_reason": pwhy, "tip": SHA3, "built": False}
with patch.object(q, "free_fields", return_value={"running_on": None, "freed_at": 4200,
                                                  "host": "buildbox", "pinned_why": "held here: worktree ahead"}):
    op = q.vendor_end_op(k, E[k], rec, REPO, "buildbox", "fleet:" + k)
r = run(E, op)
ok(r == (True, "parked") and E[k]["park"]["code"] == "ci" and E[k]["park"]["cls"] == "unfinished"
   and E[k]["park"].get("wake") == "ci" and E[k].get("tip") == SHA3
   and E[k].get("host") == "buildbox" and E[k].get("pinned_why") == "held here: worktree ahead",
   "third pending CI end parks with park-prevention S2's code and wake `ci` and keeps free_fields' held pin (%s, %s)" % (r, E[k]))
# Cross-wait sticky built: a run stopped on limit (built=True), resumed into pending (built=False), then failed
# (built=False) preserves built across all three transitions within the step.
E_cw, k_cw = lrun("s4vpendcw", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"])
with patch.object(q, "free_fields", return_value={"running_on": None, "freed_at": 100}):
    run(E_cw, q.vendor_end_op(k_cw, E_cw[k_cw],
                              {"mode": "vendor", "outcome": "limit", "turns": 1, "session": "sess-run",
                               "ended": 100, "end_reason": "usage limit", "built": True},
                              REPO, "laptop", "fleet:" + k_cw))
    E_cw[k_cw].update(state="running", running_on="laptop", session="cw-2", lease_n=2)
    run(E_cw, q.vendor_end_op(k_cw, E_cw[k_cw],
                              {"mode": "vendor", "outcome": "pending", "turns": 1, "session": "cw-2",
                               "ended": 200, "end_reason": pwhy, "built": False},
                              REPO, "laptop", "fleet:" + k_cw))
    ok(E_cw[k_cw].get("vendor_pending_built") is True and "vendor_limit_built" not in E_cw[k_cw],
       "pending wait after a limit-resumed run inherits sticky built and replaces vendor_limit_built (%s)" % (E_cw[k_cw],))
    E_cw[k_cw].update(state="running", running_on="laptop", session="cw-3", lease_n=3)
    run(E_cw, q.vendor_end_op(k_cw, E_cw[k_cw],
                              {"mode": "vendor", "outcome": "failed", "turns": 1, "session": "cw-3",
                               "ended": 2100, "end_reason": "agy turn timed out", "built": False,
                               "model": "gpt-big", "effort": "high"},
                              REPO, "laptop", "fleet:" + k_cw))
    ok(E_cw[k_cw].get("vendor_retry_built") is True,
       "failure retry after a pending-resumed run inherits sticky built (%s)" % (E_cw[k_cw],))
    # Subsequent pending or limit wait after that earlier failed retry clears vendor_retry_why and vendor_retry_built
    # so start_job and run-vendor take the wait-resume prompt instead of the stale failure-retry prompt.
    E_cw[k_cw].update(state="running", running_on="laptop", session="cw-4", lease_n=4)
    run(E_cw, q.vendor_end_op(k_cw, E_cw[k_cw],
                              {"mode": "vendor", "outcome": "pending", "turns": 1, "session": "cw-4",
                               "ended": 2800, "end_reason": pwhy, "built": False},
                              REPO, "laptop", "fleet:" + k_cw))
    lbl_cw1, _ = q.start_job(sctx, fleet(), k_cw, E_cw[k_cw], "org.example.claude.cwpend")
    env_cw1 = plistlib.loads(next(x for x in q.run_plists(lbl_cw1) if x.exists()).read_bytes())["EnvironmentVariables"]
    ok(E_cw[k_cw].get("vendor_pending_built") is True
       and "vendor_retry_why" not in E_cw[k_cw] and "vendor_retry_built" not in E_cw[k_cw]
       and env_cw1.get("DISPATCH_VENDOR_PENDING_BUILT") == "1"
       and "DISPATCH_VENDOR_RETRY_WHY" not in env_cw1 and "DISPATCH_VENDOR_RETRY_BUILT" not in env_cw1,
       "pending wait after failed retry clears stale vendor_retry_why/vendor_retry_built (%s, %s)" % (E_cw[k_cw], env_cw1))
    E_cw[k_cw].update(state="running", running_on="laptop", session="cw-5", lease_n=5,
                      vendor_retry_why="stale failure", vendor_retry_built=True)
    run(E_cw, q.vendor_end_op(k_cw, E_cw[k_cw],
                              {"mode": "vendor", "outcome": "limit", "turns": 1, "session": "cw-5",
                               "ended": 4700, "end_reason": "usage limit", "built": False},
                              REPO, "laptop", "fleet:" + k_cw))
    lbl_cw2, _ = q.start_job(sctx, fleet(), k_cw, E_cw[k_cw], "org.example.claude.cwlim")
    env_cw2 = plistlib.loads(next(x for x in q.run_plists(lbl_cw2) if x.exists()).read_bytes())["EnvironmentVariables"]
    ok(E_cw[k_cw].get("vendor_limit_built") is True and "vendor_pending_built" not in E_cw[k_cw]
       and "vendor_retry_why" not in E_cw[k_cw] and "vendor_retry_built" not in E_cw[k_cw]
       and env_cw2.get("DISPATCH_VENDOR_LIMIT_BUILT") == "1"
       and "DISPATCH_VENDOR_RETRY_WHY" not in env_cw2 and "DISPATCH_VENDOR_RETRY_BUILT" not in env_cw2,
       "limit wait after failed retry clears stale vendor_retry_why/vendor_retry_built (%s, %s)" % (E_cw[k_cw], env_cw2))
    # Non-person queued put after pending -> limit preserves sticky vendor_limit_built alongside vendor_pending_retries.
    reput_cw = dict(ljob("s4vpendcw", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"},
                         args=["--harness", "codex", "--priority", "high"]),
                    id="s4vpendcw-prio", priority="high")
    r_cwput = run(E_cw, {"op": "put", "key": k_cw, "entry": reput_cw})
    ok(r_cwput == (True, "replaced") and E_cw[k_cw].get("vendor_limit_built") is True
       and E_cw[k_cw].get("vendor_pending_retries") == 2,
       "non-person put after pending-to-limit transition keeps vendor_limit_built (%s, %s)" % (r_cwput, E_cw[k_cw]))
    # limit stop carrying a pending step (checked_tip + pending_context) exposes vendor_pending_tip,
    # vendor_pending_context, start_job env, replacement put preservation, and vendor_attempted.
    ctx_kl = {"branch": E_cw[k_cw]["branch"], "tip": SHA_, "brief": "docs/handoff/2026-11-25-s4vpendcw.md",
              "blob": SHA4, "intent": "Build it.\n", "work": "w", "shape": "loop", "prepared": True,
              "result": {"outcome": "done", "tip": SHA4}, "last_answer": "Built.", "next_blob": "", "next": False}
    E_cw[k_cw].update(state="running", running_on="laptop", session="cw-6", lease_n=6)
    run(E_cw, q.vendor_end_op(k_cw, E_cw[k_cw],
                              {"mode": "vendor", "outcome": "limit", "turns": 1, "session": "cw-6",
                               "branch": E_cw[k_cw]["branch"], "tip": SHA_, "checked_tip": SHA_,
                               "brief": ctx_kl["brief"], "result": ctx_kl["result"], "last_answer": "Built.",
                               "pending_context": ctx_kl, "ended": 4800, "end_reason": "usage limit", "built": True},
                              REPO, "laptop", "fleet:" + k_cw))
    lbl_kl, _ = q.start_job(sctx, fleet(), k_cw, E_cw[k_cw], "org.example.claude.cwlimctx")
    env_kl = plistlib.loads(next(x for x in q.run_plists(lbl_kl) if x.exists()).read_bytes())["EnvironmentVariables"]
    ok(E_cw[k_cw].get("vendor_limit_built") is True and "vendor_pending_built" not in E_cw[k_cw]
       and E_cw[k_cw].get("vendor_pending_tip") == SHA_ and E_cw[k_cw].get("vendor_pending_context") == ctx_kl
       and env_kl.get("DISPATCH_VENDOR_LIMIT_BUILT") == "1"
       and "DISPATCH_VENDOR_PENDING_BUILT" not in env_kl
       and env_kl.get("DISPATCH_VENDOR_PENDING_TIP") == SHA_,
       "limit end with checked_tip carries pending step context and env (%s, %s)" % (E_cw[k_cw], env_kl))
    ok(q.vendor_attempted(E_cw[k_cw], {"branch": E_cw[k_cw]["branch"], "turns": 0, "retry_vendor": True,
                                      "resumed_ci": SHA_, "vendor_pending_tip": SHA_}) is True
       and q.vendor_attempted(E_cw[k_cw], {"branch": E_cw[k_cw]["branch"], "turns": 0, "retry_vendor": True,
                                           "resumed_ci": SHA4, "vendor_pending_tip": SHA_}) is False,
       "vendor_attempted accepts resumed limit run only when resumed_ci matches vendor_pending_tip")
    reput_kl = dict(ljob("s4vpendcw", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"},
                         args=["--harness", "codex", "--priority", "high"]),
                    id="s4vpendcw-prio-kl", priority="high")
    E_kl_new = copy.deepcopy(E_cw)
    r_klnew = run(E_kl_new, {"op": "put", "key": k_cw, "entry": dict(
        ljob("s4vpendcw", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex", "--note", "new-step"]),
        id="s4vpendcw-klnew")})
    r_klput = run(E_cw, {"op": "put", "key": k_cw, "entry": reput_kl})
    ok(r_klput == (True, "replaced") and E_cw[k_cw].get("vendor_limit_built") is True
       and E_cw[k_cw].get("vendor_pending_tip") == SHA_ and E_cw[k_cw].get("vendor_pending_context") == ctx_kl
       and r_klnew == (True, "replaced") and "vendor_pending_tip" not in E_kl_new[k_cw]
       and "vendor_pending_context" not in E_kl_new[k_cw],
       "non-person put keeps limit pending step context for same step and drops it for new step (%s, %s, %s)" % (r_klput, E_cw[k_cw], r_klnew))
    E_cw[k_cw].update(state="running", running_on="laptop", session="cw-7", lease_n=7)
    run(E_cw, q.vendor_end_op(k_cw, E_cw[k_cw],
                              {"mode": "vendor", "outcome": "limit", "turns": 1, "session": "cw-7",
                               "ended": 4900, "end_reason": "usage limit", "built": False},
                              REPO, "laptop", "fleet:" + k_cw))
    ok(E_cw[k_cw].get("vendor_limit_built") is True
       and "vendor_pending_tip" not in E_cw[k_cw] and "vendor_pending_context" not in E_cw[k_cw],
       "later limit end without checked_tip clears stale pending step (%s)" % (E_cw[k_cw],))
    # Limit stop with built=False under vendor_wake (and under validated pending_context alone) still sets
    # vendor_limit_built=True, exposes env, and keeps vendor_pending_tip/context.
    for case_i, wake_val in enumerate(("CI green on bbbbbbbb: its review goes on", None), start=8):
        e_wk = copy.deepcopy(ljob("s4vpendcw", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"},
                                  args=["--harness", "codex"]))
        e_wk.update(id="s4vpendcw-wk-%d" % case_i, state="running", running_on="laptop",
                    session="cw-%d" % case_i, lease_n=case_i)
        if wake_val:
            e_wk["vendor_wake"] = wake_val
        state_wk = {k_cw: e_wk}
        run(state_wk, q.vendor_end_op(k_cw, state_wk[k_cw],
                                      {"mode": "vendor", "outcome": "limit", "turns": 1, "session": "cw-%d" % case_i,
                                       "branch": e_wk["branch"], "tip": SHA_, "checked_tip": SHA_,
                                       "brief": ctx_kl["brief"], "result": ctx_kl["result"], "last_answer": "Built.",
                                       "pending_context": ctx_kl, "ended": 4900 + case_i,
                                       "end_reason": "usage limit", "built": False},
                                      REPO, "laptop", "fleet:" + k_cw))
        lbl_wk, _ = q.start_job(sctx, fleet(), k_cw, state_wk[k_cw], "org.example.claude.cwwk%d" % case_i)
        env_wk = plistlib.loads(next(x for x in q.run_plists(lbl_wk) if x.exists()).read_bytes())["EnvironmentVariables"]
        ok(state_wk[k_cw].get("vendor_limit_built") is True
           and state_wk[k_cw].get("vendor_pending_tip") == SHA_
           and state_wk[k_cw].get("vendor_pending_context") == ctx_kl
           and env_wk.get("DISPATCH_VENDOR_LIMIT_BUILT") == "1"
           and env_wk.get("DISPATCH_VENDOR_PENDING_TIP") == SHA_,
           "limit end with built=False (wake=%r) keeps vendor_limit_built and pending context (%s, %s)" % (
               wake_val, state_wk[k_cw], env_wk))
    # Non-ledger 3rd pending end (state=ended, outcome=pending, vendor_pending_built=True) preserves vendor_pending_built on re-dispatch put.
    nl3 = {k_cw: {"id": "nl3-1", "key": k_cw, "repo": str(REPO), "branch": "claude/laptop/2026-11-25-s4vpendcw",
                  "topic": "s4vpendcw", "state": "running", "running_on": "laptop", "session": "nl3-s",
                  "args": ["--harness", "codex"], "env": {"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"},
                  "needs": [], "queued_at": 100, "put_at": 100,
                  "vendor_pending_retries": 2, "vendor_pending_built": True}}
    r_nl3_end = run(nl3, q.vendor_end_op(k_cw, nl3[k_cw],
                                         {"mode": "vendor", "outcome": "pending", "turns": 1, "session": "nl3-s",
                                          "ended": 5000, "end_reason": pwhy, "built": False},
                                         REPO, "laptop", "fleet:" + k_cw))
    r_nl3_put = run(nl3, {"op": "put", "key": k_cw,
                          "entry": {"id": "nl3-2", "key": k_cw, "repo": str(REPO),
                                    "branch": "claude/laptop/2026-11-25-s4vpendcw", "topic": "s4vpendcw",
                                    "state": "queued", "args": ["--harness", "codex"],
                                    "env": {"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"},
                                    "needs": [], "queued_at": 5100, "put_at": 5100}})
    ok(r_nl3_end == (True, "set") and r_nl3_put == (True, "queued")
       and nl3[k_cw].get("state") == "queued" and nl3[k_cw].get("vendor_pending_built") is True
       and "vendor_pending_retries" not in nl3[k_cw],
       "re-dispatch put after 3rd non-ledger pending end keeps vendor_pending_built (%s, %s, %s)"
       % (r_nl3_end, r_nl3_put, nl3[k_cw]))
E_put = copy.deepcopy(E)
person_entry = dict(ljob("s4vpend", env={"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, args=["--harness", "codex"]),
                    id="s4vpend-person", put_at=4300, queued_at=4300)
r_pput = run(E_put, {"op": "put", "key": k, "person": True, "entry": person_entry})
ok(r_pput == (True, "replaced") and E_put[k]["state"] == "queued"
   and "vendor_pending_retries" not in E_put[k] and "vendor_pending_at" not in E_put[k]
   and "not_before" not in E_put[k] and E_put[k].get("vendor_pending_built") is True,
   "a person's put over a vendor-ci-pending park resets retries/not_before and keeps vendor_pending_built (%s, %s)"
   % (r_pput, E_put[k]))
lbl2, _ = q.start_job(sctx, fleet(), k, E_put[k], "org.example.claude.pend2")
pfile2 = next(x for x in q.run_plists(lbl2) if x.exists())
ok(plistlib.loads(pfile2.read_bytes())["EnvironmentVariables"].get("DISPATCH_VENDOR_PENDING_BUILT") == "1",
   "start_job after dispatch --person still forwards DISPATCH_VENDOR_PENDING_BUILT=1")
r = run(E, {"op": "unpark", "key": k, "person": True, "cond": {"id": E[k]["id"], "job_id": E[k]["job_id"]}})
ok(r == (True, "queued") and "vendor_pending_retries" not in E[k] and "not_before" not in E[k],
   "a person's unpark resets vendor_pending_retries and not_before (%s, %s)" % (r, E[k]))
E[k].update(state="running", running_on="laptop", session="sess-land", lease_n=4,
            vendor_pending_retries=1, vendor_pending_built=True, vendor_pending_at=5000)
r = run(E, q.settle_op(k, E[k], q.claim_condition(E[k]), "built", None, "built", "built",
                       proof={"tip": SHA3, "tip_on_origin": True}))
ok(r == (True, "parked") and E[k]["park"]["code"] == "land"
   and not any(f in E[k] for f in ("vendor_pending_retries", "vendor_pending_built", "vendor_pending_at")),
   "settle_built without finish strips vendor_pending_* on land park (%s, %s)" % (r, E[k]))
r = run(E, {"op": "unpark", "key": k, "person": True, "cond": {"id": E[k]["id"], "job_id": E[k]["job_id"]}})
ok(r == (True, "queued") and "vendor_pending_built" not in E[k],
   "unparking a land park does not resurrect vendor_pending_built (%s, %s)" % (r, E[k]))
E[k].update(state="running", running_on="laptop", session="sess-5", lease_n=5,
            vendor_pending_retries=1, vendor_pending_built=True, vendor_pending_at=5500)
r = run(E, q.settle_op(k, E[k], q.claim_condition(E[k]), "built", None, "built", "built",
                       finish={"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True,
                               "hold": False, "merge": False},
                       proof={"tip": SHA3, "tip_on_origin": True}))
ok(r == (True, "queued") and E[k]["kind"] == q.FINISH
   and not any(f in E[k] for f in ("vendor_pending_retries", "vendor_pending_built", "vendor_pending_at")),
   "ledger_to_finish strips vendor_pending_* fields (%s, %s)" % (r, E[k]))
# park-prevention S2 (docs/park-prevention-2026-12-06.md): a vendor hold's code, its sentence and its wake
print("  park-prevention S2: a hold's code of the closed table, the sentence a park keeps, a `ci` wake a sweep proves")
VARM = {"env": {"DISPATCH_ARM": "gpt-big:0:2026-11-23:0"}, "args": ["--harness", "codex"]}
# an ask whose last words name one question parks in the words keel's take-in wakes (PARK_OPEN_RE)
ASKED = {w: "open for the owner: docs/x-2026-12-06.md D2" for w in (
    "builder held: Built most of it. WAITING FOR docs/x-2026-12-06.md D2",
    "builder held: the suite showed PENDING CI earlier. WAITING FOR docs/x-2026-12-06.md D2")}
HOLDS = (("merge", "held", "held: origin/main does not merge cleanly; its merge run m1 did not settle it", None),
         ("sandbox", "held", "builder held: the sandbox refused the commit", None),
         ("scope-word", "held", "vendor verdict holds a confidential scope name", None),
         ("ci", "held", "PENDING CI — no CI verdict within --ci-wait: no CI verdict on this tree", None),
         ("cap", "cap", "its review loop ended cap: 3 rounds, 2 real left", None),
         ("ask", "held", "builder held: THIS SESSION IS WAITING FOR YOU — D2 open", None),
         ("ask", "held", "builder held: Built most of it. WAITING FOR docs/x-2026-12-06.md D2", None),
         ("ask", "held", "builder held: the suite showed PENDING CI earlier. WAITING FOR docs/x-2026-12-06.md D2", None),
         ("other", "held", "agy turn timed out", None),
         ("merge", "held", "the launcher's own words", "merge"))
for want, outcome, words, said in HOLDS:
    # park-prevention S3: a merge or sandbox hold whose one remedy (this job, code and main) is spent parks as S2's did
    E, k = lrun("h2" + want.replace("-", "") + str(len(words)), **VARM,
                **({"remedies": [{"code": want, "main": ""}]} if want in q.hold_mod().REMEDY else {}))
    rec = {"mode": "vendor", "outcome": outcome, "turns": 3, "session": "sess-run", "end_reason": words, "tip": "a" * 40,
           "ended": 270}
    if said:
        rec["hold_code"] = said
    op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
    r = run(E, op)
    pk = E[k].get("park") or {}
    want_wake = "ci" if want == "ci" else "answer" if want == "ask" else None
    ok(r == (True, "parked") and pk.get("code") == want and pk.get("why") == ASKED.get(words, words)
       and pk.get("wake") == want_wake and E[k].get("tip") == "a" * 40,
       "  a vendor %s end%s parks with the code %s, its sentence and %s (%s)" % (
           outcome, " its launcher named" if said else "", want, want_wake or "no wake", pk))
# a wake spent WAKE_MAX times: its next ci hold parks with no wake, a person's
E, k = lrun("h2wmax", **VARM)
E[k]["woke_n"] = q.hold_mod().WAKE_MAX
op = q.vendor_end_op(k, E[k], {"mode": "vendor", "outcome": "held", "turns": 3, "session": "sess-run", "tip": "a" * 40,
                               "end_reason": "PENDING CI — no CI verdict within --ci-wait", "hold_code": "ci", "ended": 270},
                     REPO, "laptop", "fleet:" + k)
ok(op["code"] == "ci" and op["park"]["wake"] is None and not q.sweep_waked(op)
   and "parked for a person" in q.vendor_said(op, "parked"),
   "  a step its wake queued WAKE_MAX times parks its next ci hold with no wake, for a person (%s)" % op["park"])
E, k = lrun("h2wsaid", **VARM)
op = q.vendor_end_op(k, E[k], {"mode": "vendor", "outcome": "held", "turns": 3, "session": "sess-run", "tip": "a" * 40,
                               "end_reason": "PENDING CI — no CI verdict within --ci-wait", "hold_code": "ci", "ended": 270},
                     REPO, "laptop", "fleet:" + k)
ok(q.sweep_waked(op) and "the sweep queues it again" in q.vendor_said(op, "parked")
   and "--person" not in q.vendor_said(op, "parked"),
   "  a ci park's comment says its sweep queues it again, never a person's re-dispatch (%s)" % q.vendor_said(op, "parked"))
ok(q.hold_mod().code_of("held", "x holds a confidential scope name", "merge") == "scope-word"
   and q.hold_mod().code_of("held", "x", "not-a-code") == "other",
   "  a scope word outranks the launcher's class, and a code off the table reads `other`")
ok(q.hold_mod().code_of("held", "held: origin/main does not merge cleanly into claude/x/2026-12-06-redesign-y") == "merge"
   and q.hold_mod().code_of("held", "the check could not run: keel-redesign") == "sandbox"
   and q.hold_mod().code_of("held", "D3 redesign in docs/x.md: RELAYED TO s") == "ask",
   "  a branch's topic holding `redesign` reads its own cause; the launcher's `D<n> redesign` reads `ask`")
ok(q.hold_mod().wake_of("ask") == "answer"
   and q.hold_mod().code_of("held", "builder held: `git fetch` failed, sandbox has no network access.", "ask") == "sandbox"
   and q.hold_mod().code_of("held", "builder held: OWNER, THIS SESSION IS WAITING FOR SOMETHING — suites", "ask") == "sandbox"
   and q.hold_mod().code_of("held", "builder held: Done.\nTHIS SESSION IS WAITING FOR SOMETHING — the owner's answer on D3 "
                            "in docs/x.md", "ask") == "ask"
   and q.hold_mod().code_of("held", "held: origin/main does not merge cleanly", "ask") == "merge"
   and q.hold_mod().code_of("held", "builder held: D1 written.\nWAITING FOR the owner on D1", "ask") == "ask"
   and q.hold_mod().code_of("held", "builder held: Need choice.\nWAITING FOR D1", "ask") == "ask"
   and q.hold_mod().code_of("held", "builder held: Need choice.\nWAITING FOR approval", "ask") == "ask"
   and q.hold_mod().code_of("held", "builder held: I checked build-review round cap.\nWAITING FOR D1", "ask") == "ask"
   and q.hold_mod().code_of("held", "builder held: review loop ended cap?\nWAITING FOR D1", "ask") == "ask"
   and q.hold_mod().code_of("held", "build-review round cap", None) == "cap"
   and q.hold_mod().code_of("held", "held: build-review round cap", None) == "cap"
   and q.hold_mod().code_of("held", "no launch — its review loop ended cap", None) == "cap"
   and q.hold_mod().code_of("held", "held: FAILED merge of origin/main conflicted: Redesign?", "merge") == "merge"
   and q.hold_mod().code_of("held", "PENDING CI — build-review round cap", "ci") == "ci"
   and q.hold_mod().code_of("held", "the check could not run: INTERRUPTED by no room", "other") == "other",
   "  queue-root-cause S3: vendor ask wakes on answer, words refine generic said='ask' (excluding WAITING FOR SOMETHING), typed launcher codes hold")
E, k = lrun("h2askw", **VARM)
E[k]["woke_n"] = q.hold_mod().WAKE_MAX
op_ask = q.vendor_end_op(k, E[k], {"mode": "vendor", "outcome": "held", "turns": 3, "session": "sess-run", "tip": "a" * 40,
                                   "end_reason": "D1 redesign in docs/x.md: RELAYED TO s", "ended": 270},
                         REPO, "laptop", "fleet:" + k)
ok(op_ask["code"] == "ask" and op_ask["park"]["wake"] == "answer"
   and "the answer starts it again" in q.vendor_said(op_ask, "parked"),
   "  a vendor ask keeps its answer wake even at WAKE_MAX and says the answer starts it again (%s)" % op_ask["park"])
ok(op_ask["park"]["why"] == "open for the owner: docs/x.md D1"
   and q.hold_mod().ask_words("builder held: done. WAITING FOR `docs/x.md` D3, D4.") == "open for the owner: docs/x.md D3, D4"
   and [q.hold_mod().ask_words(w) for w in ("", None, "builder held: WAITING FOR approval", "WAITING FOR docs/x.md D1 and a login")]
   == [""] * 4,
   "  its park names the question as keel's take-in reads it, only where the words end on it (%s)" % op_ask["park"]["why"])
# the question is read from the whole end, never from the park's 200 characters or past the launcher's snapshot note
ASK_D = "WAITING FOR docs/x-2026-12-06.md D%d"
ASK_LONG = "builder held: " + "Built the step and ran its cases. " * 12
ASK_CUT = ("builder held: " + "x" * 300)[:200 - len(ASK_D % 1) - 1] + " " + ASK_D % 12
assert ASK_CUT[:200].endswith(" D1")   # a cut park would name D1
SNAP = "; snapshot refs/wip/claude/x/2026-12-06-y/s1 at abc1234 (3 files, +10/-2 lines)"
for topic, words, item in (
        ("h2asklong", ASK_LONG + ASK_D % 2, 2), ("h2askcut", ASK_CUT, 12),
        ("h2asksnap", "builder held: Done. " + ASK_D % 2 + SNAP + "; retained locally, push owed", 2),
        ("h2asknosnap", "builder held: Done. " + ASK_D % 2 + "; snapshot unavailable: no room on the disk", 2),
        ("h2askblocked", "builder blocked: the merge run left two versions\n" + ASK_D % 2 + SNAP, 2),   # Blocked's words
        ("h2asklongsnap", ASK_LONG + ASK_D % 12 + "." + SNAP, 12)):
    for outcome in ("held", "failed"):
        # a `failed` end parks through the retry road only when its class is the job's
        E, k = lrun("%s-%s" % (topic, outcome), **VARM)
        op_l = q.vendor_end_op(k, E[k], dict({"mode": "vendor", "outcome": outcome, "turns": 3, "session": "sess-run",
                                              "tip": "a" * 40, "hold_code": "ask", "end_reason": words, "ended": 270,
                                              "model": "gpt-big", "effort": "high"},
                                             **({"failure_class": "job"} if outcome == "failed" else {})),
                               REPO, "laptop", "fleet:" + k)
        r = run(E, op_l)
        pk = E[k].get("park") or {}
        ok(r == (True, "parked") and pk.get("why") == "open for the owner: docs/x-2026-12-06.md D%d" % item
           and pk.get("wake") == "answer" and "the answer starts it again" in q.vendor_said(op_l, "parked"),
           "  a vendor ask of %d characters (%s, %s) parks on its own question, D%d (%s)" % (
               len(words), topic, outcome, item, pk))
ANS_E, ANS_K = lrun("s3answered", **VARM)
ANS_OP = q.vendor_park({"outcome": "held", "park_why": "answered"}, ANS_E[ANS_K], "ask",
                       rec={"end_reason": "D3 in docs/x.md is answered: a Claude run acts on it (build-review answer)"})
ok(ANS_OP["park"]["wake"] is None, "an ask answered already waits for no answer: a person's")
ASK_AT = [q.hold_mod().ask_words("WAITING FOR %s.md D1" % ("d" * n)) for n in (168, 169)]
ok([len(x) for x in ASK_AT] == [194, 0], "a question keel's take-in would read as cut (195 characters) is not worded")
ok(q.hold_mod().code_of("held", "builder held: THIS SESSION IS WAITING FOR SOMETHING — the launcher's checks; "
                        "snapshot refs/wip/claude/mac/2026-12-01-owner-page/s1") == "sandbox",
   "a branch's name in the launcher's snapshot note makes no ask")
ok(q.hold_mod().ask_words("WAITING FOR docs/%s.md D12" % ("x" * 200)) == "",
   "  a question too long for a park's sentence is not named by a cut one")
with patch.object(q.hold_mod(), "leaks", lambda text, registry=None: "a credential shape"):
    ok(q.hold_mod().ask_words(ASK_D % 2) == "", "  nor one the leak scan withholds")
E, k = lrun("h2askn", **VARM)
op_n = q.vendor_end_op(k, E[k], {"mode": "vendor", "outcome": "held", "turns": 3, "session": "sess-run", "tip": "a" * 40,
                                 "hold_code": "ask", "end_reason": "builder held: Need choice.\nWAITING FOR approval", "ended": 270},
                       REPO, "laptop", "fleet:" + k)
ok(op_n["code"] == "ask" and op_n["park"]["wake"] == "answer" and "--person" in q.vendor_said(op_n, "parked"),
   "  one that names no D-item says the move that works, a person's --person (%s)" % q.vendor_said(op_n, "parked"))
with patch.object(q.common, "OWNER_NAME", "Sam"):
    ok([q.hold_mod().code_of("held", "builder held: Done.\nTHIS SESSION IS WAITING FOR SOMETHING — " + w, "ask")
        for w in ("Sam's pick of the colour", "Samples to finish")] == ["ask", "sandbox"],
       "  a pending wait that names the owner by regatta/owner's name is an ask, a word it only starts is not")

SEALED = ({"repos": {}, "scopes": {"qz-sealed": {"confidential": True, "repos": []}}}, False)
for words, why in (("held: a verdict quoting qz-sealed's notes", "a fixture scope's name"),
                   ("held: it printed sk-ant-" + "q" * 24, "a credential shape")):
    E, k = lrun("h2leak", **VARM)
    rec = {"mode": "vendor", "outcome": "held", "turns": 3, "session": "sess-run", "end_reason": words, "tip": "a" * 40,
           "ended": 270}
    with patch.object(q.common, "read_registry", return_value=SEALED):
        op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
    run(E, op)
    seen = json.dumps(E[k]) + json.dumps(op)
    ok(E[k]["park"]["why"] == "other" and "qz-sealed" not in seen and "sk-ant" not in seen,
       "  a hold's sentence holding %s is its code alone, on the park, the entry and the settle (%s)" % (why, E[k]["park"]))
with patch.object(q.common, "read_registry", return_value=(None, True)):
    ok(q.hold_mod().park_why("plain words", "merge") == "merge",
       "  a registry that does not read keeps no sentence: the code alone")

E, k = lrun("h2job")
sent = "refused for good: keel could not judge the step's no-pick hold (docs/x.md has no S9)"
r = run(E, q.settle_op(k, E[k], {"id": E[k]["id"]}, "failed", "job", "refused-for-good", sent, 280))
ok(r == (True, "parked") and E[k]["park"]["reason"] == sent and E[k]["park"]["why"] == sent
   and E[k]["park"]["code"] == "refused-for-good",
   "  a job park keeps the refusal's sentence, where it kept only `the job cannot run as put: <code>` (%s)" % E[k]["park"])
# a landing judge's declined words are scanned as a park's sentence (R6, R16)
dl = dict(ljob("h2decl"), state=q.PARKED, lease_n=1, land_end_session="s-decl",
          history=[{"i": 0, "n": 1, "host": "laptop", "at": 10, "end": 11, "outcome": "ended", "cls": None, "code": "ended", "step": 1}],
          park={"reason": "built", "cls": "person", "code": "land", "at": 500, "by": "laptop", "wake": "landed"})
with patch.object(q.common, "read_registry", return_value=SEALED):
    op = q.launch_declined_op("repo--h2decl", dl, "s-decl", "/work/qz-sealed-sync has uncommitted changes", "declined")
seen = json.dumps(op)
ok(op and "qz-sealed" not in seen and op["fields"]["park"].get("why") == "declined",
   "  a declined landing's words naming a fixture scope park as its code alone, the moves log's word too (%s)" % op)
E, k = lrun("h2jobleak")
with patch.object(q.common, "read_registry", return_value=SEALED):
    op = q.settle_op(k, E[k], {"id": E[k]["id"]}, "failed", "job", "refused-for-good",
                     "refused for good: docs/qz-sealed/plan.md has no S9", 280)
r = run(E, op)
mv = q.op_moves(op, ljob("h2jobleak"), E[k], None)
seen = json.dumps(E[k]) + json.dumps(op) + json.dumps(mv)
ok(r == (True, "parked") and "qz-sealed" not in seen and op["why"] == "refused-for-good",
   "  a job refusal naming a fixture scope rides as its code alone: the settle's words, the park and the moves log (%s)"
   % op.get("why"))
HB = [{"i": i, "n": i + 1, "host": "laptop", "at": 10 + i, "end": 11 + i, "outcome": "failed", "cls": "unknown",
       "code": "end-unproved", "step": 1} for i in range(q.STEP_ATTEMPTS - 1)]
E, k = lrun("h2bud", history=HB, lease_n=q.STEP_ATTEMPTS - 1)
run(E, q.settle_op(k, E[k], {"id": E[k]["id"]}, "failed", "unknown", "end-unproved", "the run left no word", 300))
pk = E[k].get("park") or {}
ok(E[k]["state"] == "parked" and pk.get("cls") == "budget" and str(pk.get("why", "")).startswith("the run "),
   "  a spent budget's park keeps its last attempt's sentence beside the count (%s)" % pk)

before = dict(ljob("h2mv"), state="running")
after = dict(ljob("h2mv"), state=q.PARKED, park={"reason": "r", "why": "the whole sentence", "code": "ci", "wake": "ci"})
mv = q.op_moves({"op": "settle", "key": "repo--h2mv", "outcome": "held", "code": "ci"}, before, after, None)
ok(any(m.get("park_why") == "the whole sentence" for m in mv), "  the moves log's word line names the park's sentence (%s)" % mv)

# the card: a `ci` park files none at its park; a merge park's card names its code and its scanned sentence
class CardStore(ViewStore):
    name = "fleet"


for want, words in (("ci", "PENDING CI — no CI verdict within --ci-wait"),
                    ("merge", "held: origin/main does not merge cleanly")):
    E, k = lrun("h2card" + want, **VARM, **({"remedies": [{"code": "merge", "main": ""}]} if want == "merge" else {}))
    rec = {"mode": "vendor", "outcome": "held", "turns": 3, "session": "sess-run", "end_reason": words, "tip": "a" * 40,
           "ended": 300}
    got = []
    word = SimpleNamespace(outcome=None, cls=None, code=None, park=False, why=None, finish_spec=None, wait_s=0,
                           session="sess-run", tip=None, tip_on_origin=False)
    with patch.object(q, "card", lambda kind, qid, e, why, **kw: got.append(why)), \
            patch.object(q, "records", lambda *x, **kw: []), contextlib.redirect_stdout(io.StringIO()):
        q._branch_word_ended(CardStore(E), k, E[k], None, rec, word, REPO, "laptop", None)
    ok(E[k]["state"] == "parked" and (got == [] if want == "ci" else
                                      len(got) == 1 and "(merge)" in got[0] and "does not merge cleanly" in got[0]),
       "  a %s hold's park %s (%s)" % (want, "files no card: its wake is a sweep's" if want == "ci"
                                       else "files one card naming its code and sentence", got))
got = []
with patch.object(q, "card", lambda kind, qid, e, why, **kw: got.append(why)), \
        patch.object(q.common, "read_registry", return_value=SEALED):
    pe = dict(ljob("h2c"), state=q.PARKED, park={"at": 5, "code": "other"})
    q.park_card(CardStore({"repo--h2c": pe}), "repo--h2c", pe, "laptop", "x says qz-sealed", 5, code="other")
ok(got and "qz-sealed" not in got[0] and got[0].endswith(": other"),
   "  a card whose text holds a fixture scope's name says the code alone (%s)" % got)

# the wake: ci_wake reads the tip's required checks; green or red queues the same step again, pending waits
pe = dict(ljob("h2wake", **VARM), state=q.PARKED, tip="b" * 40, vendor_end_session="v-1", vendor_next="resolve the hold",
          park={"reason": "its vendor build ended held: PENDING CI", "why": "PENDING CI", "cls": None, "code": "ci",
                "at": 500, "by": "laptop", "wake": "ci"})
def git_noprot(repo, *argv, **kw):   # a main with no committed protection file: the API answers
    return (128, "") if argv[0] == "show" else (0, "https://github.com/example/shop.git\n")
gh = []
def fake_state(state, words=""):
    return lambda slug, sha, ctx, tok=None: gh.append((slug, sha, tuple(ctx))) or (state, words)
for state, want in (("success", "green"), ("failure", "red"), ("pending", None)):
    with patch.object(q, "no_origin", return_value=False), \
            patch.object(q, "git_in", git_noprot), \
            patch.object(q.common, "required_contexts", return_value=["check"]), \
            patch.object(q.common, "check_state", fake_state(state, "the required check `check` ended failure")), \
            patch.object(q.common, "api", lambda *a, **k: (404, None)):   # no job reads: a red stays red
        got = q.ci_wake(pe)
    ok((got or (None,))[0] == want and gh[-1] == ("example/shop", "b" * 40, ("check",)),
       "  ci_wake on %s required checks: %s (%s)" % (state, want or "no wake yet", got))
with patch.object(q, "no_origin", return_value=False), \
        patch.object(q, "git_in", git_noprot), \
        patch.object(q.common, "required_contexts", return_value=[]):
    ok(q.ci_wake(pe) is None, "  a main with no required checks proves no wake")
ok(q.ci_wake(dict(pe, tip="")) is None, "  a park with no tip proves no wake")
# a red no test made: GitHub never started the job (a billing stop), which check_ci holds PENDING on
def gh_api(method, path, **kw):
    if "/check-runs?" in path:
        return 200, {"check_runs": [{"id": 77, "conclusion": "failure", "status": "completed"}]}
    if path.endswith("/actions/jobs/77"):
        return 200, {"id": 77, "status": "completed", "conclusion": "failure", "steps": [], "runner_name": None}
    return 200, []
with patch.object(q, "no_origin", return_value=False), patch.object(q, "git_in", git_noprot), \
        patch.object(q.common, "required_contexts", return_value=["check"]), \
        patch.object(q.common, "check_state", fake_state("failure", "the required check `check` ended failure on bbbbbbbb")), \
        patch.object(q.common, "api", gh_api):
    ok(q.ci_wake(pe) is None, "  a required job GitHub never started is no verdict: no red wake")
with patch.object(q, "no_origin", return_value=False), \
        patch.object(q, "git_in", git_noprot), \
        patch.object(q.common, "required_contexts", return_value=["check"]), \
        patch.object(q.common, "check_state", fake_state("failure", "the required check `check` ended stale on bbbbbbbb")):
    ok(q.ci_wake(pe) is None, "  a CI run gone stale is no verdict, as check_ci reads it: no wake")
# a cancel is judged as check_ci's void_cancel: no step ended, or no failed step and no timeout, is no verdict;
# a job GitHub cancelled past its timeout-minutes, or one that does not read, is a red (the landing review)
def cancel_api(steps, notes, job_reads=True):
    def api(method, path, **kw):
        if "/check-runs?" in path:
            return 200, {"check_runs": [{"id": 78, "conclusion": "cancelled", "status": "completed"}]}
        if path.endswith("/actions/jobs/78"):
            return (200, {"id": 78, "status": "completed", "conclusion": "cancelled", "steps": steps}) if job_reads \
                else (502, None)
        if path.endswith("/check-runs/78/annotations"):
            return 200, notes
        return 404, None
    return api
RAN = [{"name": "suite", "conclusion": "success"}, {"name": "tail", "conclusion": "cancelled"}]
for steps, notes, reads, want, what in (
        ([], [], True, None, "cancelled before any step ended"),
        (RAN, [{"message": "The run was canceled by @someone."}], True, None, "cancelled by a person after steps ran"),
        (RAN, [{"message": "The job running on runner x has exceeded the maximum execution time of 40 minutes."}], True,
         "red", "cancelled past its timeout-minutes"),
        (RAN + [{"name": "lint", "conclusion": "failure"}], [], True, "red", "cancelled after a failed step"),
        (RAN, [], False, "red", "cancelled, its job unread")):
    with patch.object(q, "no_origin", return_value=False), patch.object(q, "git_in", git_noprot), \
            patch.object(q.common, "required_contexts", return_value=["check"]), \
            patch.object(q.common, "check_state", fake_state("failure", "the required check `check` ended cancelled on bbbbbbbb")), \
            patch.object(q.common, "api", cancel_api(steps, notes, reads)):
        got = q.ci_wake(pe)
    ok((got or (None,))[0] == want, "  a required job %s: %s (%s)" % (what, want or "no verdict, no wake", got))
# every required context is read: a void cancel first never hides a real red behind it
def per_ctx(slug, sha, ctx, tok=None):
    return ("failure", "the required check `%s` ended %s on bbbbbbbb" % (ctx[0], "cancelled" if ctx[0] == "check" else "failure"))
with patch.object(q, "no_origin", return_value=False), patch.object(q, "git_in", git_noprot), \
        patch.object(q.common, "required_contexts", return_value=["check", "check-linux"]), \
        patch.object(q.common, "check_state", per_ctx), \
        patch.object(q.common, "api", lambda m, path, **kw: (200, {"check_runs": []}) if "check_name=check-linux" in path
                     else cancel_api([], [])(m, path)):
    got = q.ci_wake(pe)
ok(got and got[0] == "red" and "check-linux" in got[1],
   "  a void cancel in the first required check does not hide a red in the next (%s)" % (got,))
# main's committed rule is read first, as check_ci's is: a token the protection API hides from still reads it
PROT = json.dumps({"required_status_checks": {"contexts": ["ci/circleci: check-linux"], "checks": [{"context": "check"}]}})
def fake_git(repo, *argv, **kw):
    return (0, PROT) if argv[0] == "show" else (0, "https://github.com/example/shop.git\n")
with patch.object(q, "no_origin", return_value=False), patch.object(q, "git_in", fake_git), \
        patch.object(q.common, "required_contexts", side_effect=AssertionError("the API, before the file")), \
        patch.object(q.common, "check_state", fake_state("success")):
    got = q.ci_wake(pe)
ok(got and got[0] == "green" and [tuple(x[2]) for x in gh[-2:]] == [("check",), ("ci/circleci: check-linux",)],
   "  ci_wake reads main's committed protection before the API, each context in turn (%s, %s)" % (got, gh[-2:]))
# ci-wake-reads-round: a parked build reads check_ci's ROUND_CTX in place of LINUX_CTX when LINUX_CTX is absent;
# when both are present, the required Linux context wins; a parked finish reads required contexts alone
CCI = q.check_ci_mod()
def round_api(statuses, check_concl="success", linux_runs=(), run_status="completed", fail_status_once=False, mac=None):
    """MAC is what the Mac's lighter round (`check (round)`) ended as, "" while it runs: the head then has no `check`."""
    seen_st = [0]
    def api(method, path, **kw):
        if mac is not None and "/check-runs?check_name=check%20%28round%29&" in path:
            return 200, {"check_runs": [{"id": 11, "status": "completed" if mac else "in_progress", "conclusion": mac or None}]}
        if "/check-runs?check_name=check&" in path:
            return 200, {"check_runs": [{"id": 10, "status": "completed", "conclusion": check_concl}] if mac is None else []}
        if "/check-runs?" in path:
            return 200, {"check_runs": list(linux_runs) if "ci%2Fcircleci" in path else []}
        if "/status?" in path:
            seen_st[0] += 1
            if fail_status_once and seen_st[0] == 1:
                return 502, None
            return 200, {"statuses": list(statuses)}
        if "/actions/runs/91/jobs" in path:
            return 200, {"jobs": [{"id": 92, "status": "completed", "conclusion": "failure",
                                   "steps": [{"name": "suite", "conclusion": "failure"}], "runner_name": "r1"}]}
        if path.endswith("/actions/runs/91"):
            return 200, {"id": 91, "status": run_status}
        if path.endswith("/check-runs/92/annotations"):
            return 200, []
        return 404, None
    return api
def wake_with(entry, statuses, **kw):
    with patch.object(q, "no_origin", return_value=False), patch.object(q, "git_in", fake_git), \
            patch.object(q.common, "api", round_api(statuses, **kw)):
        return q.ci_wake(entry)
got = wake_with(pe, [{"context": CCI.ROUND_CTX, "state": "success"}])
ok(got and got[0] == "green", "  round green and check green, required Linux absent: wakes green (%s)" % (got,))
got = wake_with(pe, [{"context": CCI.ROUND_CTX, "state": "failure",
                      "target_url": "https://github.com/example/shop/actions/runs/91"}])
ok(got and got[0] == "red" and CCI.ROUND_CTX in got[1],
   "  round red wakes red with the round's words (%s)" % (got,))
got = wake_with(pe, [{"context": CCI.ROUND_CTX, "state": "failure",
                      "target_url": "https://github.com/example/shop/actions/runs/91"}], run_status="in_progress")
ok(got is None, "  round red whose Actions run still goes on is no verdict: no wake (%s)" % (got,))
ok(wake_with(pe, [{"context": CCI.ROUND_CTX, "state": "pending"}]) is None,
   "  round pending with required Linux absent: no wake")
ok(wake_with(pe, []) is None, "  round absent and required Linux absent: no wake")
got = wake_with(pe, [{"context": CCI.LINUX_CTX, "state": "success"}, {"context": CCI.ROUND_CTX, "state": "failure"}])
ok(got and got[0] == "green", "  both present (required green, round red): required wins (%s)" % (got,))
got = wake_with(pe, [{"context": CCI.LINUX_CTX, "state": "failure"}, {"context": CCI.ROUND_CTX, "state": "success"}])
ok(got and got[0] == "red" and CCI.LINUX_CTX in got[1],
   "  both present (required red, round green): required wins (%s)" % (got,))
ok(wake_with(pe, [{"context": CCI.LINUX_CTX, "state": "pending"}, {"context": CCI.ROUND_CTX, "state": "success"}]) is None,
   "  both present (required pending, round green): required wins, no wake")
ok(wake_with(pe, [{"context": CCI.LINUX_CTX, "state": "failure"}, {"context": CCI.ROUND_CTX, "state": "success"}],
             fail_status_once=True) is None,
   "  an unread status blip on the required check does not let round green override it")
pe_fin = dict(pe, kind=q.FINISH, finish={"by": "typed"})
ok(wake_with(pe_fin, [{"context": CCI.ROUND_CTX, "state": "success"}]) is None,
   "  a parked finish with only a round green: no wake")
# mac-rounds-lighter: the Mac's lighter round is `check (round)`, read where the head has no `check`
greens = [{"context": CCI.ROUND_CTX, "state": "success"}]
for mac, want in (("success", "green"), ("failure", "red"), ("", None)):
    got = wake_with(pe, greens, mac=mac)
    ok((got or (None,))[0] == want, "  a Mac round ended %s and no `check`: %s (%s)" % (mac or "running", want or "no wake", got))
ok(wake_with(pe_fin, [{"context": CCI.LINUX_CTX, "state": "success"}], mac="success") is None,
   "  a parked finish whose head has only the Mac's lighter round: no wake")
got = wake_with(pe_fin, [{"context": CCI.LINUX_CTX, "state": "success"}])
ok(got and got[0] == "green", "  a parked finish with the required Linux context green still wakes green (%s)" % (got,))
E = {"repo--h2wake": copy.deepcopy(pe)}
r = run(E, q.wake_op("repo--h2wake", pe, "ci", "CI green on bbbbbbbb: its review goes on", 900))
w = E["repo--h2wake"]
ok(r == (True, "queued") and "park" not in w and "tip" not in w and "vendor_end_session" not in w
   and w.get("woke", {}).get("wake") == "ci" and w.get("step_since") == 0,
   "  a proved ci wake queues the same step again: no park, no held tip, its budget kept, the wake recorded (%s)" % (r,))
ok(w.get("woke_n") == 1 and w.get("vendor_wake") == "CI green on bbbbbbbb: its review goes on",
   "  the woken job counts its wake and keeps the resume word its fire hands the run (%s)" % {f: w.get(f) for f in ("woke_n", "vendor_wake")})
E = {"repo--h2wake": dict(copy.deepcopy(pe), vendor_retry_why="old failure", vendor_retry_built=True)}
run(E, q.wake_op("repo--h2wake", pe, "ci", "CI red on bbbbbbbb (x): queued for its fix round", 900))
ok("vendor_retry_why" not in E["repo--h2wake"] and "vendor_retry_built" not in E["repo--h2wake"],
   "  a wake drops a spent retry's words, which would tell the run to fix an older failure")
# the fire hands the woken run its resume word (start_job's plist), as the retry's and the limit's are handed
seen = []
real_refusal, real_program = q.launch_refusal, q.program
q.launch_refusal = lambda lc, p, plist: seen.append(plist["EnvironmentVariables"]) or "a stand-in: no launchd"
q.program = lambda ctx, args: ["dispatch"] + list(args)
try:
    try:
        q.start_job(type("C", (), {"launchctl": "launchctl"})(), type("S", (), {"name": "fleet"})(), "repo--h2wake", w, "lab.h2w")
    except q.Refused:
        pass
    try:   # the draw's class goes with the arm: a fix round's brief may name no tier
        q.start_job(type("C", (), {"launchctl": "launchctl"})(), type("S", (), {"name": "fleet"})(), "repo--h2wake",
                    dict(w, brief_class="principal-worker"), "lab.h2w")
    except q.Refused:
        pass
finally:
    q.launch_refusal, q.program = real_refusal, real_program
ok("DISPATCH_ARM_CLASS" not in seen[0] and seen[1].get("DISPATCH_ARM_CLASS") == "principal-worker",
   "  an entry's brief_class reaches its job as DISPATCH_ARM_CLASS, none where it has none")
ok(seen and seen[0].get("DISPATCH_VENDOR_WAKE") == "CI green on bbbbbbbb: its review goes on",
   "  the woken job's fire hands its run DISPATCH_VENDOR_WAKE (%s)" % [x.get("DISPATCH_VENDOR_WAKE") for x in seen])
# only a sweep's wake is a CI resume: an answer's wake of an ask park keeps today's road
E = {"repo--h2ans": dict(ljob("h2ans"), state=q.PARKED, tip="b" * 40, vendor_wake="CI green on aaaaaaaa", woke_n=1,
                         park={"reason": "waits for an answer", "cls": "person", "code": "ask", "at": 500, "wake": "answer"})}
r = run(E, {"op": "unpark", "key": "repo--h2ans", "wake": "answer", "at": 900, "cond": {"id": E["repo--h2ans"]["id"]}})
ok(r == (True, "queued") and not {"vendor_wake", "woke"} & set(E["repo--h2ans"]) and E["repo--h2ans"].get("woke_n") == 1,
   "  an answer's wake is no CI resume: an earlier CI wake's resume word goes, its count stays, no wake record (%s)" % (r,))
E = {"repo--h2wake": dict(copy.deepcopy(pe), vendor_wake="CI green on bbbbbbbb", woke_n=2, wake_carded=500)}
r = run(E, {"op": "unpark", "key": "repo--h2wake", "person": True, "at": 950, "cond": {"id": pe["id"]}})
ok(r == (True, "queued") and not {"vendor_wake", "woke_n", "wake_carded"} & set(E["repo--h2wake"]),
   "  a person's unpark starts the step afresh: no earlier wake's resume word, count or card mark (%s)" % (r,))
# the landing review: a plain re-put over the woken, queued job keeps its wake count and its resume word
E = {"repo--h2wake": copy.deepcopy(pe)}
run(E, q.wake_op("repo--h2wake", pe, "ci", "CI green on bbbbbbbb: its review goes on", 900))
again = dict(ljob("h2wake"), id="h2wake-put2", queued_at=1000, put_at=1000, by="sess-other")
for f in ("job_id", "step", "step_since", "history", "lease_n"):
    again.pop(f, None)
r = run(E, {"op": "put", "key": "repo--h2wake", "entry": again, "at": 1000})
w = E["repo--h2wake"]
ok(r[0] is True and w.get("woke_n") == 1 and w.get("vendor_wake") == "CI green on bbbbbbbb: its review goes on"
   and (w.get("woke") or {}).get("wake") == "ci",
   "  a re-put over a woken job keeps its wake count, its resume word and its wake (%s, %s)"
   % (r, {f: w.get(f) for f in ("woke_n", "vendor_wake")}))
E = {"repo--h2wake": copy.deepcopy(pe)}
run(E, q.wake_op("repo--h2wake", pe, "ci", "CI green on bbbbbbbb: its review goes on", 900))
r = run(E, {"op": "put", "key": "repo--h2wake", "entry": dict(again, by="sess-person"), "person": True, "at": 1000})
ok(r[0] is True and not {"woke_n", "vendor_wake", "woke"} & set(E["repo--h2wake"]),
   "  a person's put starts afresh: no wake count or resume word rides on (%s)" % (r,))
# round 2's landing review: a woken step that built spent its wake, and a finish is another step
E = {"repo--h2wake": copy.deepcopy(pe)}
run(E, q.wake_op("repo--h2wake", pe, "ci", "CI green on bbbbbbbb: its review goes on", 900))
w = copy.deepcopy(E["repo--h2wake"])
w["wake_carded"] = 500
q.settle_built(w, {"outcome": "ended", "fields": {}}, "ended", "laptop", {}, 1200)
ok(w.get("state") == q.PARKED and not {"vendor_wake", "woke", "woke_n", "wake_carded"} & set(w),
   "  a woken step's clean end drops its resume word, wake, count and card mark (%s)" % sorted(w))
cur = dict(copy.deepcopy(E["repo--h2wake"]), kind=None)
fin = dict(ljob("h2wake", kind=q.FINISH, tip=SHA3), id="h2wake-fin")
q.ledger_carry(fin, cur, {"op": "put"})
ok(not {"vendor_wake", "woke", "woke_n"} & set(fin), "  a finish put over a woken build carries none of its wake (%s)" % sorted(fin))
same = dict(ljob("h2wake"), id="h2wake-same")
same.pop("kind", None)
q.ledger_carry(same, dict(cur, kind="build"), {"op": "put"})
ok(same.get("woke_n") == 1 and same.get("vendor_wake"), "  a build put over a build (one unnamed) keeps the wake count (%s)" % sorted(same))
# a required status context (check-linux's gather) whose Actions run's failed jobs never started is no verdict
NEVER = {"id": 77, "status": "completed", "conclusion": "failure", "steps": [], "runner_name": None}
def status_api(jobs, run_status="completed"):
    def api(method, path, *a, **kw):
        if "/check-runs?" in path or path.endswith("/check-runs"):
            return 200, {"check_runs": []}
        if "/status" in path:
            return 200, {"statuses": [{"context": "ci/circleci: check-linux", "state": "failure",
                                       "target_url": "https://github.com/example/shop/actions/runs/55"}]}
        if path.endswith("/actions/runs/55"):
            return 200, {"status": run_status}
        if "/actions/runs/55/jobs" in path:
            return 200, {"jobs": jobs}
        if "/annotations" in path:
            return 200, []
        return 404, None
    return api
words = "the required check `ci/circleci: check-linux` ended failure on " + "b" * 40
with patch.object(q.common, "api", side_effect=status_api([NEVER])), \
        patch.object(q.common, "job_not_started", side_effect=lambda job, notes=(), **kw: "no runner" if not job.get("steps") else ""):
    ok(q.red_never_ran("example/shop", "b" * 40, words) == "no runner",
       "  a status context whose run's failed jobs never started reads as never ran")
RAN = dict(NEVER, id=78, steps=[{"name": "t", "conclusion": "failure"}])
with patch.object(q.common, "api", side_effect=status_api([NEVER, RAN])), \
        patch.object(q.common, "job_not_started", side_effect=lambda job, notes=(), **kw: "no runner" if not job.get("steps") else ""):
    ok(q.red_never_ran("example/shop", "b" * 40, words) == "",
       "  one failed job that ran keeps the status context's red")
with patch.object(q.common, "api", side_effect=status_api([NEVER], run_status="in_progress")), \
        patch.object(q.common, "job_not_started", side_effect=lambda job, notes=(), **kw: "no runner"):
    ok(q.red_never_ran("example/shop", "b" * 40, words) == "its run goes on",
       "  the narrow round: a status context's run still going (a rerun) is no verdict, as check_ci's pend_going reads it")
CANC = dict(NEVER, id=79, conclusion="cancelled", steps=[{"name": "t", "conclusion": "success"}])
with patch.object(q.common, "api", side_effect=status_api([CANC, dict(CANC, id=80)])), \
        patch.object(q.common, "job_not_started", side_effect=lambda job, notes=(), **kw: ""):
    ok(q.red_never_ran("example/shop", "b" * 40, words) == "cancelled whole",
       "  the narrow round: a status context's run cancelled whole, no test failed, is no verdict (cancelled_whole)")
TIMED = {"message": "The job running on runner x has exceeded the maximum execution time of 40 minutes."}
def timed_api(m, path, *a, **kw):
    return (200, [TIMED]) if "/annotations" in path else status_api([CANC])(m, path)
with patch.object(q.common, "api", side_effect=timed_api), \
        patch.object(q.common, "job_not_started", side_effect=lambda job, notes=(), **kw: ""):
    ok(q.red_never_ran("example/shop", "b" * 40, words) == "", "  a status context's run cut at its timeout keeps its red")
ok(tuple(qh.SWEEP_WAKES) == tuple(q.hold_mod().SWEEP_WAKES), "  queue_holds' copy of SWEEP_WAKES is holdcode's")
BAD = json.dumps({"required_status_checks": {"checks": [{"context": "check"}, {"context": ""}]}})
with patch.object(q, "git_in", lambda repo, *argv, **kw: (0, BAD)), \
        patch.object(q.common, "required_contexts", side_effect=AssertionError("a file that answered")):
    ok(q.required_of("/nonexistent", "example/shop") == [],
       "  a committed rule with a malformed name reads as no rule, as check_ci refuses it: never a narrower green")
E = {"repo--h2wake": dict(copy.deepcopy(pe), park=dict(pe["park"], at=600))}
ok(run(E, q.wake_op("repo--h2wake", pe, "ci", "late", 900)) == (False, "moved"),
   "  a wake judged on an older park never clears a newer one")
E = {"repo--h2wake": dict(copy.deepcopy(pe), park=dict(pe["park"], wake=None, code="merge"))}
w2 = dict(pe, park=E["repo--h2wake"]["park"])
ok(run(E, q.wake_op("repo--h2wake", w2, "ci", "x", 900))[0] is False,
   "  a wake the park does not name is refused")

# unproved-reason (2026-12-15): the two settles dispatch's vendor road sends for a clean record whose hand-over spec was
# refused (test_queue.sh checks that it sends them): a pushed tip whose only refusal is an owner's question parks built,
# woken by the answer, carded at once, its record saying the answer starts it again (vendor_said), never `--person`;
# any other failed proof parks unproved under the sentence that names it
reset()
s4_ledger_hosts(21000)
for topic, words in (("urask", ["--outcome", "built", "--tip", SHA3, "--tip-on-origin", "--code", "ask",
                                "--why", "open for the owner: docs/x.md D1 (Where the export job runs)"]),
                     ("urunp", ["--outcome", "failed", "--cls", "unfinished", "--code", "unproved", "--park",
                                "--why", "its build completion could not be proved: its worktree holds uncommitted changes"])):
    br = "claude/laptop/2026-11-14-" + topic
    subprocess.run(["git", "-C", REPO, "branch", "-f", br, "main"], check=True)
    e, _ = s4_start(topic, host="laptop", at=21000, sid="s-" + topic)
    vrec = T / (topic + "-vendor.json")
    vrec.write_text(json.dumps({"mode": "vendor", "outcome": "clean", "turns": 1, "session": "s-" + topic, "ended": 21050,
                                "repo": REPO, "branch": e["branch"], "tip": SHA3, "last_answer": "Built."}))
    rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-" + topic, "--vendor-record",
                       str(vrec), *words, *CTX, host="laptop", at=21060)
    got = entry(topic) or {}
    pk = got.get("park") or {}
    said = json.loads(vrec.read_text()).get("vendor_next") or ""
    cards = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
    if topic == "urask":
        ok(rc == 0 and pk.get("code") == "ask" and pk.get("wake") == "answer"
           and (got.get("history") or [{}])[-1].get("outcome") == "built"
           and str(pk.get("reason") or got.get("park_why") or "").startswith("open for the owner: docs/x.md D1")
           and len(cards) == 1 and said.startswith("parked for the owner's answer (ask)") and "--person" not in said,
           "  a clean vendor end asking the owner parks built, woken by the answer, carded, said so (%s, %r, %s, %s)"
           % (pk, said, len(cards), err[-200:]))
    else:
        ok(rc == 0 and pk.get("code") == "unproved"
           and "its worktree holds uncommitted changes" in str(pk.get("reason") or "")
           and (got.get("history") or [{}])[-1].get("outcome") == "failed",
           "  a clean vendor end whose proof failed parks unproved, naming the proof (%s, %r, %s)" % (pk, said, err[-200:]))
    subprocess.run(["git", "-C", REPO, "branch", "-D", br], capture_output=True)

# the sweep: a ci park waits silent, cards once past WAKE_BOUND, and a proved wake queues it again
reset()
s4_ledger_hosts(20000)
subprocess.run(["git", "-C", REPO, "branch", "-f", "claude/laptop/2026-11-14-h2sw", "main"], check=True)
e, _ = s4_start("h2sw", host="laptop", at=20000, sid="s-h2")
vrec = T / "h2sw-vendor.json"
vrec.write_text(json.dumps({"mode": "vendor", "outcome": "held", "turns": 2, "session": "s-h2", "ended": 20050,
                            "repo": REPO, "branch": e["branch"],
                            "end_reason": "PENDING CI — no CI verdict within --ci-wait", "hold_code": "ci",
                            "tip": SHA3}))
rc, out, err = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-h2", "--vendor-record", str(vrec),
                   *CTX, host="laptop", at=20060)
pk = (entry("h2sw") or {}).get("park") or {}
ok(rc == 0 and pk.get("code") == "ci" and pk.get("wake") == "ci"
   and not [ev for ev in events("card") if ev.get("branch") == e["branch"]],
   "  through `ended --vendor-record`: a ci hold parks with its wake and files no card (%s, %s)" % (pk, err[-200:]))


def sweep_at(t, woke=None, host="laptop"):
    with patch.object(q, "ci_wake", lambda ent: woke), \
            patch.dict(os.environ, DISPATCH_HOST=host, DISPATCH_QUEUE_NOW=str(t)), \
            contextlib.redirect_stdout(io.StringIO()):
        q._FRESH.clear(); q._DOWN.clear()
        q.main(["sweep", *CTX])


rc, out, err = cli("list", *CTX, host="laptop", at=20070)
ok("why (ci): PENDING CI — no CI verdict within --ci-wait" in out,
   "  `dispatch --queue` prints the park's code and its whole sentence (%s)" % out[-300:])
pat = int(pk.get("at") or 20060)
sweep_at(pat + 3600)
ok((entry("h2sw") or {}).get("state") == "parked" and not [ev for ev in events("card") if ev.get("branch") == e["branch"]],
   "  an unproved ci wake inside its bound: still parked, no card")
# the landing review: the mark is written apart and never outboxed; a home that does not take it files no card and
# leaves no mark, so the next sweep cards the park
real_do = q.Fleet.do
def mark_down(self, ops, why, defer=True, **kw):
    if "an unproved wake's card" in why:
        raise q.Unreachable("the home did not answer")
    return real_do(self, ops, why, defer, **kw)
with patch.object(q.Fleet, "do", mark_down):
    sweep_at(pat + q.hold_mod().WAKE_BOUND + 10)
ok(not [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
   and "wake_carded" not in (entry("h2sw") or {}),
   "  a mark the home did not take files no card and leaves no mark behind")
sweep_at(pat + q.hold_mod().WAKE_BOUND + 700)
wc = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
ok(len(wc) == 1 and "unproved after 48 hours" in wc[0].get("why", ""),
   "  unproved past its bound: one card, filed once (%s)" % (wc,))
ok((entry("h2sw") or {}).get("wake_carded") == pat, "  the park records that it was carded (wake_carded)")
sweep_at(pat + 2 * q.hold_mod().WAKE_BOUND + 10, host="buildbox")
wc = [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == e["branch"]]
ok(len(wc) == 1 and (entry("h2sw") or {}).get("state") == "parked",
   "  past twice the bound another host never cards a park its own host carded, nor wakes it (%s)" % (wc,))
sweep_at(pat + q.hold_mod().WAKE_BOUND + 1400, woke=("red", "CI red on cccccccc (x): queued for its fix round"))
w = entry("h2sw") or {}
ok(w.get("state") in ("queued", "claimed") and "tip" not in w and (w.get("woke") or {}).get("wake") == "ci"
   and [ev for ev in events("parked-woke") if ev.get("verdict") == "red"],
   "  a red verdict proved by the sweep queues the step for its fix round, which a claim may take at once (%s)" % ({f: w.get(f) for f in ("state", "woke")},))

# queue-no-eat S11: a base conflict parks with its dry-merge wake, carded at once; any host's sweep may prove it
eb, jb = s4_start("h2base", at=20000, sid="s-h2base")
subprocess.run(["git", "-C", REPO, "branch", "-f", eb["branch"], "main"], check=True)
rc, out, err = cli("failed", "fleet:repo--h2base", "--label", jb, "--cls", "job", "--code", "merge-conflict",
                   "--why", "main conflicts", *CTX, host="laptop", at=20050)
pb = (entry("h2base") or {}).get("park") or {}
cards = [ev for ev in events("card") if ev.get("branch") == eb["branch"]]
ok(rc == 0 and pb.get("wake") == "merge-conflict" and len(cards) == 1,
   "S11: a base conflict parks with its wake and one card (%s, %s, %s)" % (pb, len(cards), err[-200:]))
with patch.object(q, "base_wake", lambda ent, dead=None: None):
    sweep_at(20100, host="buildbox")
ok((entry("h2base") or {}).get("state") == "parked", "  unproved, another host's sweep leaves it parked")
with patch.object(q, "base_wake", lambda ent, dead=None: ("main merges now", "tip main") if ent.get("branch") == eb["branch"] else None):
    sweep_at(20200, host="buildbox")
w = entry("h2base") or {}
ok(w.get("state") in ("queued", "claimed") and (w.get("base_woke") or {}).get("tips") == "tip main" and "woke" not in w
   and [ev for ev in events("parked-woke") if ev.get("wake") == "merge-conflict" and ev.get("verdict") == "clean"],
   "  proved by another host's sweep, it is queued again and said so (%s)" % ({f: w.get(f) for f in ("state", "base_woke")},))

# a ci park whose own host stopped sweeping (not retired): no other host cards it inside twice the bound, one
# does past it, once, and none wakes it
eo, _ = s4_start("h2off", host="buildbox", at=20000, sid="s-h2o")
subprocess.run(["git", "-C", REPO, "branch", "-f", eo["branch"], "main"], check=True)
vrec2 = T / "h2off-vendor.json"
vrec2.write_text(json.dumps({"mode": "vendor", "outcome": "held", "turns": 2, "session": "s-h2o", "ended": 20050,
                             "repo": REPO, "branch": eo["branch"], "hold_code": "ci",
                             "end_reason": "PENDING CI — no CI verdict within --ci-wait", "tip": SHA3}))
rc, out, err = cli("ended", "--repo", REPO, "--branch", eo["branch"], "--session", "s-h2o", "--vendor-record", str(vrec2),
                   *CTX, host="buildbox", at=20060)
po = int(((entry("h2off") or {}).get("park") or {}).get("at") or 20060)
def off_cards():
    return [ev for ev in events("card") if ev.get("card") == "queue-parked" and ev.get("branch") == eo["branch"]]
sweep_at(po + q.hold_mod().WAKE_BOUND + 10, woke=("green", "CI green on cccccccc: its review goes on"))
ok(rc == 0 and not off_cards() and (entry("h2off") or {}).get("state") == "parked",
   "  another host neither cards nor wakes a ci park inside twice the bound (%s)" % err[-200:])
sweep_at(po + 2 * q.hold_mod().WAKE_BOUND + 10, woke=("green", "CI green on cccccccc: its review goes on"))
sweep_at(po + 2 * q.hold_mod().WAKE_BOUND + 700, woke=("green", "CI green on cccccccc: its review goes on"))
wo = entry("h2off") or {}
ok(len(off_cards()) == 1 and wo.get("wake_carded") == po and wo.get("state") == "parked"
   and not [ev for ev in events("parked-woke") if ev.get("key", "").endswith("h2off")],
   "  past twice the bound another host cards it once, marks it, and never wakes it (%s)" % (off_cards(),))

# park-prevention S3 (docs/park-prevention-2026-12-06.md): a merge or sandbox hold takes one Claude remedy run of the
# same job, judged by its launcher, and the step goes back to its drawn arm; a second hold of the code on that main parks
print("  park-prevention S3: a merge or sandbox hold's one Claude remedy run, then its arm; a second hold parks")
MAIN1, MAIN2, SNAP = "1" * 40, "2" * 40, "5" * 40


def hold_rec(code, words, main=MAIN1, outcome="held", session="sess-run", **kw):
    rec = {"mode": "vendor", "agent": "codex", "outcome": outcome, "turns": 3, "session": session, "end_reason": words,
           "tip": "a" * 40, "ended": 270, "hold_code": code, "hold_main": main}
    rec.update(kw)
    return rec


ok(q.hold_mod().REMEDY_READY is True, "  holdcode.REMEDY_READY ships True: every case below runs on it unpatched")
# with the switch off every end goes on as if the road were not there: a held one parks with no remedy, and a failed one
# keeps its budgeted retry on its arm
with patch.object(q.hold_mod(), "REMEDY_READY", False):
    for gated_code in ("merge", "sandbox"):
        E, k = lrun("s3gated" + gated_code, **VARM)
        rec = hold_rec(gated_code, "held: its remedy is unavailable")
        op = q.vendor_end_op(k, E[k], rec, REPO, "laptop", "fleet:" + k)
        ok(run(E, op) == (True, "parked") and "remedy" not in E[k] and E[k]["park"]["code"] == gated_code,
           "  switched off, %s holds park and start no remedy" % gated_code)
    E, k = lrun("s3gatedfail", **VARM)
    op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: done", outcome="failed",
                                            model="gpt-big", effort="high"),
                         REPO, "laptop", "fleet:" + k)
    ok(run(E, op) == (True, "queued") and E[k].get("vendor_retries") == 1 and "DISPATCH_REMEDY" not in json.dumps(E[k]),
       "  switched off, a failed sandbox end retries on its arm (%s)" % E[k].get("vendor_next"))
E, k = lrun("s3merge", **VARM)
arm = {f: copy.deepcopy(E[k].get(f)) for f in ("args", "env", "needs")}
op = q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly; its merge turn held",
                                        built=True), REPO, "laptop", "fleet:" + k)
r = run(E, op)
x = E[k]
ok(r == (True, "queued") and op["cls"] == "wait" and op["code"] == "remedy-merge" and "park" not in x
   and "--harness" not in x["args"] and not q.vendor_road(x) and x["env"].get("DISPATCH_REMEDY") == "merge"
   and x["env"].get("DISPATCH_REMEDY_CLI") == "codex" and x["remedy"]["arm"]["args"] == arm["args"]
   and x["args"][x["args"].index("--model-why") + 1].startswith("park-prevention: the Claude remedy")
   and x["remedy"]["arm"]["env"] == arm["env"] and x["remedies"][-1]["code"] == "merge"
   and x["remedies"][-1]["main"] == MAIN1 and not q.step_counted(x),
   "  a merge hold turns the job to the Claude road for one remedy run, its arm kept, no budget spent (%s, %s)"
   % (r, {f: x.get(f) for f in ("args", "env", "remedies")}))
with patch.object(q, "only_here", return_value=({"codex"}, None)):
    ok(q.only_refusal(x), "  a builder row takes no remedy entry: it needs no vendor feature (%s)" % q.only_refusal(x))
# the remedy run's own end: remedied goes back to the arm as a resume, naming the remedy
q.apply_op(E, {"op": "claim", "key": k, "host": "mac", "at": 300, "job": "lab.s3merge"})
q.apply_op(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-rem", "started": 310}})
op = q.vendor_end_op(k, E[k], {"mode": "vendor", "remedy": "merge", "outcome": "remedied", "session": "sess-rem",
                               "end_reason": "remedied merge: main 111111111111 merged by its remedy run", "tip": "b" * 40,
                               "turns": 0, "ended": 400}, REPO, "mac", "fleet:" + k)
r = run(E, op)
x = E[k]
ok(r == (True, "queued") and x["args"] == arm["args"] and x["env"].get("DISPATCH_ARM") == arm["env"]["DISPATCH_ARM"]
   and x["env"].get("DISPATCH_REMEDY_DONE") == "merge:sess-rem" and "DISPATCH_REMEDY" not in x["env"]
   and q.vendor_road(x) and "remedy" not in x and str(x.get("vendor_wake", "")).startswith("remedy merge: ")
   and x["remedies"][-1].get("outcome") == "remedied" and x["remedies"][-1].get("head") == "b" * 40,
   "  a remedied end returns the step to its drawn arm, a resume naming the remedy (%s)"
   % ({f: x.get(f) for f in ("args", "env", "vendor_wake", "remedies")},))
ok(x.get("remedy_at") and x["remedies"][-1].get("held") and not x.get("claimed_at"),
   "  its hand-back is stamped and its history names the held run, which helm's stall watch reads (%s)"
   % ({f: x.get(f) for f in ("remedy_at", "remedies", "claimed_at")},))
# the arm's run after it names the remedy once: its own end drops the mark
q.apply_op(E, {"op": "claim", "key": k, "host": "laptop", "at": 500, "job": "lab.s3merge"})
q.apply_op(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-arm2", "started": 510}})
op = q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly; its merge turn held",
                                        session="sess-arm2"), REPO, "laptop", "fleet:" + k)
r = run(E, op)
x = E[k]
ok(r == (True, "parked") and x["park"]["code"] == "merge" and "DISPATCH_REMEDY_DONE" not in x["env"]
   and len(x["remedies"]) == 1,
   "  a second merge hold on the same main parks for the owner, never a second remedy (%s)" % (x.get("park"),))
# a merge hold at the run's start built nothing: after its remedy the arm builds the step on the remedied tip, never a
# resume of a build that is not there, and the remedy entry is no new design step to wip-limit (the landing review)
E, k = lrun("s3mergeunbuilt", wip_step=True, **VARM)
op = q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly; its merge turn held"),
                     REPO, "laptop", "fleet:" + k)
r = run(E, op)
x = E[k]
ok(r == (True, "queued") and x["remedy"].get("built") is False and not q.entry_wip_step(x),
   "  a remedy of a start's merge hold records that nothing built and is no wip-limit step (%s, %s)"
   % (x.get("remedy", {}).get("built"), q.entry_wip_step(x)))
q.apply_op(E, {"op": "claim", "key": k, "host": "mac", "at": 300, "job": "lab.s3mergeunbuilt"})
q.apply_op(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-rem", "started": 310}})
op = q.vendor_end_op(k, E[k], {"mode": "vendor", "remedy": "merge", "outcome": "remedied", "session": "sess-rem",
                               "end_reason": "remedied merge: main 111111111111 merged by its remedy run", "tip": "b" * 40,
                               "turns": 0, "ended": 400}, REPO, "mac", "fleet:" + k)
r = run(E, op)
x = E[k]
ok(r == (True, "queued") and q.vendor_road(x) and not x.get("vendor_wake") and x.get("requeued_at")
   and x["env"].get("DISPATCH_REMEDY_DONE") == "merge:sess-rem" and not q.entry_wip_step(x),
   "  a remedied start hold goes back to its arm as a requeue that builds, no resume wake (%s)"
   % ({f: x.get(f) for f in ("vendor_wake", "requeued_at", "vendor_next")},))
# a new main tip: the job's remedy for it is its own
E, k = lrun("s3main", **VARM, remedies=[{"code": "merge", "main": MAIN1, "outcome": "remedied"}])
op = q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly", main=MAIN2),
                     REPO, "laptop", "fleet:" + k)
ok(run(E, op) == (True, "queued") and E[k]["remedies"][-1]["main"] == MAIN2,
   "  a merge hold on a newer main tip takes its own remedy run (%s)" % E[k].get("remedies"))
# the remedy's own hold parks, its arm put back for a person's --person
E, k = lrun("s3remheld", **VARM)
run(E, q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly"), REPO, "laptop", "fleet:" + k))
q.apply_op(E, {"op": "claim", "key": k, "host": "mac", "at": 300, "job": "lab.s3remheld"})
q.apply_op(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-rem", "started": 310}})
op = q.vendor_end_op(k, E[k], {"mode": "vendor", "remedy": "merge", "outcome": "held", "session": "sess-rem", "turns": 0,
                               "end_reason": "held: origin/main does not merge cleanly; its merge run m1 did not settle it",
                               "hold_code": "merge", "hold_main": MAIN1, "ended": 400}, REPO, "mac", "fleet:" + k)
r = run(E, op)
x = E[k]
ok(r == (True, "parked") and x["park"]["code"] == "merge" and x["park"]["wake"] is None and "remedy" not in x
   and q.vendor_road(x) and "--harness" in x["args"] and "DISPATCH_REMEDY" not in x["env"]
   and x["remedies"][-1]["outcome"] == "held",
   "  the remedy run's own hold parks for the owner, its arm put back (%s)" % ({f: x.get(f) for f in ("park", "args")},))
# sandbox: the pushed snapshot is the remedy's start; an unpushed one parks
E, k = lrun("s3sand", **VARM)
op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: done", outcome="failed",
                                        snapshot={"ref": "refs/wip/x", "sha": SNAP, "pushed": True, "files": 2}),
                     REPO, "laptop", "fleet:" + k)
r = run(E, op)
ok(r == (True, "queued") and E[k]["env"].get("DISPATCH_REMEDY") == "sandbox"
   and E[k]["env"].get("DISPATCH_REMEDY_SNAP") == SNAP and not E[k].get("vendor_retries"),
   "  a sandbox failure with a pushed snapshot takes a remedy from it, never a retry on its arm (%s)" % (E[k].get("env"),))
E, k = lrun("s3sandheld", **VARM)
op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "builder held: the sandbox refused the commit",
                                        snapshot={"ref": "refs/wip/x", "sha": SNAP, "pushed": False, "files": 2}),
                     REPO, "laptop", "fleet:" + k)
ok(run(E, op) == (True, "parked") and E[k]["park"]["code"] == "sandbox" and "remedy" not in E[k],
   "  a sandbox hold whose snapshot origin does not hold parks (%s)" % (E[k].get("park"),))
E, k = lrun("s3sandnone", **VARM)
op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: nothing to add", outcome="failed",
                                        model="gpt-big", effort="high"),
                     REPO, "laptop", "fleet:" + k)
ok(op.get("code") != "remedy-sandbox" and "DISPATCH_REMEDY" not in json.dumps(op),
   "  a sandbox failure with no snapshot takes no remedy: its arm's retry, as before (%s)" % op.get("code"))
# no remedy where no Claude run reaches it, nor for a code off the remedy rows
E, k = lrun("s3pin", **VARM)
E[k].update(host="buildbox", pin_kind="typed", pin_why="a device only it reaches")
op = q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly"), REPO, "laptop", "fleet:" + k)
ok(op.get("code") == "merge" and "park" in op, "  a merge hold pinned to a host parks: no Claude run reaches it (%s)" % op.get("code"))
E, k = lrun("s3ci", **VARM)
op = q.vendor_end_op(k, E[k], hold_rec("other", "agy turn timed out"), REPO, "laptop", "fleet:" + k)
ok(op.get("code") == "other" and "park" in op, "  an `other` hold takes no remedy (%s)" % op.get("code"))
E, k = lrun("s3claude", env={}, args=[])
op = q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly"), REPO, "laptop", "fleet:" + k)
ok("remedy" not in json.dumps(op.get("fields") or {}), "  an entry off the vendor road takes no remedy")
ok(q.hold_mod().REMEDY == ("merge", "sandbox") and q.hold_mod().branch_scope(
    "claude/x/2026-12-08-qz-sealed-sync", SEALED) == q.hold_mod().SCOPE_BRANCH
   and q.hold_mod().branch_scope("claude/x/2026-12-08-plain", SEALED) == ""
   and q.hold_mod().branch_scope("claude/x/y", (None, True)) == "the scope registry does not read",
   "  the remedy codes are holdcode's rows; a branch naming a fixture scope is the pre-flight's, never said")
# round 1's review: the turned entries are claimable (item 7), a re-put keeps the job's remedies (item 3), and a builder's
# dirty tree, the work its pushed snapshot holds, pins no sandbox remedy to the builder (item 8)
E, k = lrun("s3claim", **dict(VARM, needs=["codex"]))   # a real arm's entry: its --harness beside its need
ok(q.bad_args(E[k]) is None, "  the drawn arm's own entry reads before its hold (%s)" % q.bad_args(E[k]))
run(E, q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly"), REPO, "laptop", "fleet:" + k))
x = E[k]
ok(x["env"].get("DISPATCH_REMEDY") == "merge" and q.bad_args(x) is None
   and q.bad_args(dict(x, env=dict(x["env"], DISPATCH_REMEDY="rebase")))
   and q.bad_args(dict(x, env=dict(x["env"], DISPATCH_REMEDY_SNAP="nope"))),
   "  a remedy entry reads as one a queued run may carry, a word dispatch would drop does not (%s)" % q.bad_args(x))
q.apply_op(E, {"op": "claim", "key": k, "host": "mac", "at": 300, "job": "lab.s3claim"})
q.apply_op(E, {"op": "set", "key": k, "fields": {"state": "running", "session": "sess-rem", "started": 310}})
run(E, q.vendor_end_op(k, E[k], {"mode": "vendor", "remedy": "merge", "outcome": "remedied", "session": "sess-rem",
                                 "end_reason": "remedied merge: main merged", "tip": "b" * 40, "turns": 0, "ended": 400},
                       REPO, "mac", "fleet:" + k))
x = E[k]
ok(x["env"].get("DISPATCH_REMEDY_DONE") == "merge:sess-rem" and q.bad_args(x) is None,
   "  the arm's entry after a remedy reads too (%s)" % q.bad_args(x))
new = {"kind": "build", "args": list(x["args"]), "env": dict(x["env"])}
q.ledger_carry(new, x, {})
mine = {"kind": "build", "args": list(x["args"]), "env": dict(x["env"])}
q.ledger_carry(mine, x, {"person": True})
ok(new.get("remedies") == x["remedies"] and "remedies" not in mine,
   "  an unattended re-put keeps the job's remedies, a person's put starts afresh (%s, %s)" % (new.get("remedies"), mine.get("remedies")))
dirty = {"running_on": None, "freed_at": 1, "host": "laptop", "prefer": "", "pinned_why": q.UNCOMMITTED_HERE}
builder_here = patch.object(q, "only_here", return_value=({"codex"}, None))   # the ending host is a builder row
with patch.object(q, "free_fields", return_value=dict(dirty)):
    E, k = lrun("s3sandclauderow", **VARM)
    # a model and effort, as s3gatedfail's: the kept pin takes main's retry road, which reads them for an undrawn arm
    op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: done", outcome="failed",
                                            model="gpt-big", effort="high",
                                            snapshot={"ref": "refs/wip/x", "sha": SNAP, "pushed": True, "files": 2}),
                         REPO, "laptop", "fleet:" + k)
    ok(op.get("code") != "remedy-sandbox",
       "  a Claude row's dirty tree keeps its pin: it would claim the remedy and hold not clean (%s)" % op.get("code"))
with patch.object(q, "free_fields", return_value=dict(dirty)), builder_here:
    E, k = lrun("s3sanddirty", **VARM)
    op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: done", outcome="failed",
                                            snapshot={"ref": "refs/wip/x", "sha": SNAP, "pushed": True, "files": 2}),
                         REPO, "laptop", "fleet:" + k)
    ok(op.get("code") == "remedy-sandbox" and not (op.get("fields") or {}).get("host"),
       "  a builder's dirty tree pins no sandbox remedy whose snapshot origin holds (%s, %s)"
       % (op.get("code"), (op.get("fields") or {}).get("host")))
    E, k = lrun("s3mergedirty", **VARM)
    op = q.vendor_end_op(k, E[k], hold_rec("merge", "held: origin/main does not merge cleanly"), REPO, "laptop", "fleet:" + k)
    ok(op.get("code") == "merge" and "park" in op, "  a merge hold whose builder holds work stays pinned there (%s)" % op.get("code"))
with patch.object(q, "free_fields", return_value=dict(dirty, pinned_why="unpushed commits in its worktree here")):
    E, k = lrun("s3sandcommits", **VARM)
    op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: done", outcome="failed",
                                            model="gpt-big", effort="high",
                                            snapshot={"ref": "refs/wip/x", "sha": SNAP, "pushed": True, "files": 2}),
                         REPO, "laptop", "fleet:" + k)
    ok(op.get("code") != "remedy-sandbox", "  any other reason to keep the step on its builder still pins it (%s)" % op.get("code"))
# round 2's review: a held pin to the builder judged again (item 16), a queued row is no spent remedy (item 11), a second
# sandbox hold of the failed shape parks (R9), and a requeue after the arm's run started drops its remedy word (item 15)
with patch.object(q, "free_fields", return_value=dict(dirty)), builder_here:
    E, k = lrun("s3sandheld", **VARM)
    E[k].update(host="laptop", pinned_why=q.UNCOMMITTED_HERE)
    op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: done", outcome="failed",
                                            snapshot={"ref": "refs/wip/x", "sha": SNAP, "pushed": True, "files": 2}),
                         REPO, "laptop", "fleet:" + k)
    f = op.get("fields") or {}
    ok(op.get("code") == "remedy-sandbox" and f.get("host") == "" and f.get("pinned_why") is None,
       "  a held pin to the builder for its dirty tree is judged again: the remedy runs (%s, %r)" % (op.get("code"), f.get("host")))
ok(q.remedy_spent({"remedies": [{"code": "merge", "main": MAIN1, "outcome": "queued"}]}, "merge", MAIN1) is None
   and q.remedy_spent({"remedies": [{"code": "merge", "main": MAIN1, "outcome": "held"}]}, "merge", MAIN1),
   "  a remedy row still queued (a re-put replaced it) is no remedy that ran")
E, k = lrun("s3sandagain", **VARM)
E[k]["remedies"] = [{"code": "sandbox", "main": MAIN1, "outcome": "remedied"}]
op = q.vendor_end_op(k, E[k], hold_rec("sandbox", "the builder committed nothing: done", outcome="failed",
                                        model="gpt-big", effort="high",
                                        snapshot={"ref": "refs/wip/x", "sha": SNAP, "pushed": True, "files": 2}),
                     REPO, "laptop", "fleet:" + k)
ok("park" in op and op.get("code") != "remedy-sandbox" and "spent" in str((op.get("fields") or {}).get("vendor_next")),
   "  a second sandbox hold on a tip whose remedy ran parks, never a retry (%s, %s)" % (op.get("code"), op.get("cls")))
# redo-remedy-flip: a failed `merge` end takes its remedy too, never the retry on its arm that would meet the same conflict,
# and none of the step's retry budget is spent; once that tip's remedy ran, it parks
for spent in (False, True):
    E, k = lrun("s3mergefail%d" % spent, **VARM)
    E[k]["remedies"] = [{"code": "merge", "main": MAIN1, "outcome": "remedied"}] if spent else []
    op = q.vendor_end_op(k, E[k], hold_rec("merge", "FAILED merge of origin/main: could not merge main", outcome="failed",
                                            model="gpt-big", effort="high"), REPO, "laptop", "fleet:" + k)
    ok(("park" in op and op.get("code") != "remedy-merge") if spent else
       (op.get("code") == "remedy-merge" and op.get("cls") == "wait" and run(E, op) == (True, "queued")
        and not E[k].get("vendor_retries") and E[k]["env"].get("DISPATCH_REMEDY") == "merge"),
       "  a failed merge end %s (%s, %s)" % ("whose tip's remedy ran parks" if spent else "takes its one remedy, no retry",
                                            op.get("code"), op.get("cls")))
for state, kept in (("running", False), ("claimed", True)):
    E, k = lrun("s3requeue" + state, state=state, **dict(VARM, env=dict(VARM["env"], DISPATCH_REMEDY_DONE="merge:sess-rem")))
    run(E, {"op": "requeue", "key": k, "host": "laptop", "at": 400})
    ok(("DISPATCH_REMEDY_DONE" in E[k]["env"]) == kept and E[k]["env"].get("DISPATCH_ARM"),
       "  a requeue %s the remedy's word once the arm's run %s" % ("keeps" if kept else "drops",
                                                                   "had not started" if kept else "started"))
# gh-quota (2026-12-09): the sweep asks GitHub of a branch at most once per SWEEP_GH_RECHECK on a host. It asked every
# queued, parked and launched-ended branch on every host's sweep (judge's github=True), about 116 calls a sweep, and the
# fleet spent the machine account's 5,000 an hour.
print("gh-quota: the sweep's GitHub reads are cached")
ok(q.SWEEP_GH_RECHECK >= 45 * 60 and q.SWEEP_GH_STAMP != "gh_checked",
   "  the sweep's recheck is about an hour, on a stamp of its own (%s, %s)" % (q.SWEEP_GH_RECHECK, q.SWEEP_GH_STAMP))
lm_gq = importlib.machinery.SourceFileLoader("landed_gq0", str(B / "landed.py")).load_module()
ok(lm_gq.GH_RECHECK >= 45 * 60,
   "  a cached reader's own recheck (helm, the claim) is about an hour too (%s): 600 s spent the quota" % lm_gq.GH_RECHECK)
seen_kw = []
glm = SimpleNamespace(judge=lambda *a, **kw: seen_kw.append(kw) or ("waiting", "not on origin/main yet", None),
                      closed_unmerged=lambda *a, **kw: seen_kw.append(dict(kw, road="closed")) or None)
gq_repo = own(T / "gq-repo")
subprocess.run(["git", "init", "-q", str(gq_repo)], check=True)
ge = {"state": "queued", "branch": "claude/h/2026-12-09-gq", "tip": "a" * 40, "repo": str(gq_repo)}
with patch.object(q, "landed_mod", return_value=glm), patch.object(q, "queued_branch_deletable", return_value=False):
    q.landing_sweep_op("gq", ge, q.now(), "h2")
ok(seen_kw and all(kw.get("github") == "cached" and kw.get("recheck") == q.SWEEP_GH_RECHECK
                   and kw.get("stamp") == q.SWEEP_GH_STAMP for kw in seen_kw if kw.get("road") != "closed"),
   "  the landing sweep judges a queued branch cached, hourly, on its own stamp (%s)" % seen_kw)
seen_kw.clear()
with patch.object(q, "landed_mod", return_value=glm), patch.object(q, "queued_branch_deletable", return_value=False):
    q.landing_sweep_op("gq", ge, q.now(), "h2", fresh=True)
ok(seen_kw and seen_kw[0].get("github") is True, "  a launched finish's one judgement asks GitHub fresh (%s)" % seen_kw)
seen_kw.clear()
dlm = SimpleNamespace(GH_DEFERRED="GitHub not asked again yet",
                      judge=lambda *a, **kw: ("unknown", "GitHub not asked again yet: its ref is off origin", None),
                      closed_unmerged=lambda *a, **kw: seen_kw.append("closed") or "its PR #9 closed unmerged")
with patch.object(q, "landed_mod", return_value=dlm), patch.object(q, "origin_tip", return_value=""):
    got = q.landed_or_closed(str(gq_repo), ge["branch"], ge["tip"], gone=True, github="cached", recheck=3000)
ok(got is None and not seen_kw, "  a deferred GitHub ask with origin's branch gone proves nothing, no branch-gone (%s)" % (got,))
seen_kw.clear()
with patch.object(q, "landed_mod", return_value=glm), patch.object(q, "no_origin", return_value=False), \
        patch.object(q, "origin_tip", return_value="b" * 40), \
        patch.object(glm, "origin_tip", create=True, return_value="b" * 40):   # the pass's snapshot (bug-1701)
    q.park_spent(dict(ge, state="parked"), "h2")
ok(seen_kw and all(kw.get("recheck") == q.SWEEP_GH_RECHECK for kw in seen_kw)
   and [kw for kw in seen_kw if kw.get("road") != "closed" and kw.get("github") == "cached"]
   and [kw for kw in seen_kw if kw.get("road") == "closed"],
   "  a park's landed and closed reads are both spaced hourly (%s)" % seen_kw)
lmod = importlib.machinery.SourceFileLoader("landed_gq", str(B / "landed.py")).load_module()
asked = []
gq_pf = own(T / "gq-proofs.json")
with patch.object(lmod, "heads", return_value=("c" * 40, "d" * 40)), \
        patch.object(lmod, "_prs", side_effect=lambda r, b, recheck=None: asked.append(b) or []), \
        patch.object(lmod, "proofs_file", return_value=gq_pf):
    lmod.closed_unmerged(str(gq_repo), ge["branch"], recheck=3600)
    lmod.closed_unmerged(str(gq_repo), ge["branch"], recheck=3600)
    once = len(asked)
    lmod.closed_unmerged(str(gq_repo), ge["branch"])
ok(once == 1 and len(asked) == 2, "  the closed read asks GitHub once an hour with a recheck, every time without (%s)" % asked)
now_s = int(q.now())
ok(lmod.stamp_age({"k": now_s - 100}, "k") is not None and 99 <= lmod.stamp_age({"k": now_s - 100}, "k") < 200
   and lmod.stamp_age({"k": now_s + 3600}, "k") is None and lmod.stamp_age({"k": "x"}, "k") is None
   and lmod.stamp_age("not a dict", "k") is None and lmod.stamp_age({}, "k") is None,
   "  a stamp in the future, unreadable or absent never holds a GitHub read off")
asked.clear()
with patch.object(lmod, "heads", return_value=("c" * 40, None)), \
        patch.object(lmod, "_prs", side_effect=lambda r, b, recheck=None: asked.append(b) or []), \
        patch.object(lmod, "proofs_file", return_value=own(T / "gq-proofs2.json")):
    gkw = dict(seen="e" * 40, fetch=False, github="cached", recheck=3000, stamp="gh_sweep_checked")
    lmod.keep_proof(str(gq_repo), "claude/h/2026-12-09-gone", gh_sweep_checked=now_s,
                    gh_sweep_checked_said={"": {"at": now_s, "off": True, "none": False}})
    v1 = lmod.judge(str(gq_repo), "claude/h/2026-12-09-gone", **gkw)
    v1asked = list(asked)
    lmod.keep_proof(str(gq_repo), "claude/h/2026-12-09-left", gh_sweep_checked=now_s,
                    gh_sweep_checked_said={"": {"at": now_s, "off": False, "none": True}})
    v4 = lmod.judge(str(gq_repo), "claude/h/2026-12-09-left", **gkw)
    v4asked = list(asked)
    lmod.reset()
    v5 = lmod.judge(str(gq_repo), "claude/h/2026-12-09-left", **gkw)
ok(v1[0] == "unknown" and v1[1].startswith(lmod.GH_DEFERRED) and not v1asked,
   "  a fresh sweep stamp off origin, GitHub's last word no answer, reads unknown, never gone, asking nothing (%s)" % (v1,))
ok(v4asked == ["claude/h/2026-12-09-left"] and v4[0] == "gone",
   "  a branch that left origin since GitHub's last word is asked about once, then may read gone (%s, %s)" % (v4asked, v4))
ok(len(asked) == 1 and v5[0] == "gone",
   "  GitHub's no merged PR, said off origin for these tips, stands in the next process: gone, asking nothing (%s, %s)"
   % (asked, v5))
lmod.reset()
asked.clear()
with patch.object(lmod, "heads", return_value=("c" * 40, None)), \
        patch.object(lmod, "_prs", side_effect=lambda r, b, recheck=None: asked.append(b) or []), \
        patch.object(lmod, "proofs_file", return_value=own(T / "gq-proofs3.json")):
    kw = dict(seen="e" * 40, fetch=False, github="cached", recheck=3000, stamp="gh_sweep_checked")
    v2 = lmod.judge(str(gq_repo), "claude/h/2026-12-09-twice", **kw)
    v3 = lmod.judge(str(gq_repo), "claude/h/2026-12-09-twice", **kw)
ok(len(asked) == 1 and not v3[1].startswith(lmod.GH_DEFERRED) and v2[0] == v3[0],
   "  one process judging a branch twice (the sweep's landing read, then park_spent) asks GitHub once and "
   "reuses its answer, never a deferral (%s, %s, %s)" % (asked, v2, v3))
lmod.reset()
gq_main = lmod.main_name(str(gq_repo))
merged = [{"number": 5, "state": "closed", "merged_at": "2026-12-09T00:00:00Z", "closed_at": "2026-12-09T00:00:00Z",
           "base": {"ref": gq_main}, "head": {"sha": "f" * 40}}]
with patch.object(lmod, "heads", return_value=("c" * 40, None)), patch.object(lmod, "_prs", return_value=merged), \
        patch.object(lmod, "proofs_file", return_value=own(T / "gq-proofs4.json")):
    v6 = lmod.judge(str(gq_repo), "claude/h/2026-12-09-reuse", fetch=False, github=True)
    v7 = lmod.judge(str(gq_repo), "claude/h/2026-12-09-reuse", seen="e" * 40, fetch=False, github=True)
ok(v6[0] == "landed" and v7[0] == "unknown" and "is not here" in v7[1],
   "  a reused GitHub answer still meets a tip seen but not here: unknown, never landed (%s, %s)" % (v6, v7))
lmod.reset()

calls = []


def twice(*a, **kw):
    calls.append(kw)
    return ("waiting", "not on origin/main yet", None) if len(calls) == 1 else ("landed", "its PR #5 merged", None)


llm = SimpleNamespace(GH_DEFERRED="GitHub not asked again yet", judge=twice, saw_live=lambda r, b: True,
                      forget_heads=lambda r, b: calls.append("forgot"), closed_unmerged=lambda *a, **kw: None,
                      origin_tip=lambda *a: "", live_tip=lambda *a: "")   # snapshot and live read agree: gone
with patch.object(q, "landed_mod", return_value=llm), patch.object(q, "origin_tip", return_value=""):
    got = q.landed_or_closed(str(gq_repo), ge["branch"], ge["tip"], gone=True, github="cached", recheck=3000)
ok(got == ("landed", "its PR #5 merged") and "forgot" in calls,
   "  a branch judge read live that origin no longer has is judged again before reading it gone (%s, %s)" % (got, calls))
calls.clear()
llm.saw_live = lambda r, b: False
with patch.object(q, "landed_mod", return_value=llm), patch.object(q, "origin_tip", return_value=""):
    got = q.landed_or_closed(str(gq_repo), ge["branch"], ge["tip"], gone=True, github="cached", recheck=3000)
ok(got == ("superseded", "origin's branch is gone") and len(calls) == 1,
   "  one judge read off origin already reads gone at once (%s)" % (got,))

cg = own(T / "gq-closed")
subprocess.run(["git", "init", "-q", str(cg)], check=True)


def gitc(*a):
    return subprocess.run(["git", "-C", str(cg)] + list(a), check=True, capture_output=True, text=True).stdout.strip()


gitc("commit", "-q", "--allow-empty", "-m", "old work, merged")
old = gitc("rev-parse", "HEAD")
gitc("commit", "-q", "--allow-empty", "-m", "new work, closed")
new = gitc("rev-parse", "HEAD")
cmain = lmod.main_name(str(cg))
pr_old = {"number": 1, "state": "closed", "merged_at": "2026-12-08T00:00:00Z", "closed_at": "2026-12-08T00:00:00Z",
          "base": {"ref": cmain}, "head": {"sha": old}}
pr_new = {"number": 2, "state": "closed", "merged_at": None, "closed_at": "2026-12-09T00:00:00Z",
          "base": {"ref": cmain}, "head": {"sha": new}}
with patch.object(lmod, "heads", return_value=(old, new)), patch.object(lmod, "_prs", return_value=[pr_old, pr_new]):
    c1 = lmod.closed_unmerged(str(cg), "claude/h/2026-12-09-reused")
with patch.object(lmod, "heads", return_value=(old, new)), \
        patch.object(lmod, "_prs", return_value=[dict(pr_old, head={"sha": new}), pr_new]):
    c2 = lmod.closed_unmerged(str(cg), "claude/h/2026-12-09-reused")
ok(c1 and "#2" in c1 and c2 is None,
   "  an older merge of the name never stops a closed PR's superseded; a merged PR holding the work does (%s, %s)"
   % (c1, c2))
ok(lmod.stamp_age({"k": float("inf")}, "k") is None, "  an Infinity stamp reads as none, never a crash")
bad = own(T / "gq-proofs5.json")
bad.write_text('{"claude/h/x": "not a row"}')
with patch.object(lmod, "proofs_file", return_value=bad):
    lmod.keep_proof(str(gq_repo), "claude/h/x", gh_sweep_checked=now_s)
ok(json.loads(bad.read_text())["claude/h/x"].get("gh_sweep_checked") == now_s,
   "  a proof file's non-dict row is replaced, never a crash")

# gh-quota-3 (2026-12-09): the claim's after test asked GitHub of every predecessor on every claim and clone (56
# branches a claim); it judges through the sweep's stamp now, and a merge since the last ask is asked at once.
print("gh-quota-3: the claim's predecessor reads are cached, a fresh merge asked at once")
lmod.reset()
seen_kw.clear()
ae = {"state": "queued", "branch": "claude/h/2026-12-09-next", "repo": str(gq_repo), "id": "gq3",
      "queued_at": int(q.now()), "after": [{"branch": "claude/h/2026-12-09-pre", "seen": "", "work": False}]}
with patch.object(q, "landed_mod", return_value=glm):
    q.after_holds("fleet:gq3", ae)
ok(seen_kw and all(kw.get("github") == "cached" and kw.get("recheck") == q.SWEEP_GH_RECHECK
                   and kw.get("stamp") == q.SWEEP_GH_STAMP for kw in seen_kw),
   "  the claim judges a predecessor cached, hourly, on the sweep's stamp (%s)" % seen_kw)
asked.clear()
live_kw = dict(fetch=False, github="cached", recheck=3000, stamp="gh_sweep_checked")
for tag, recent, want in (("none", {}, 0), ("old", {"claude/h/2026-12-09-live": now_s - 7200}, 0),
                          ("fresh", {"claude/h/2026-12-09-live": now_s}, 1)):
    lmod.reset()
    asked.clear()
    # cg's real commits: a fake tip fails git before GitHub's road is reached
    with patch.object(lmod, "heads", return_value=(old, new)), \
            patch.object(lmod, "_prs", side_effect=lambda r, b, recheck=None: asked.append(b) or []), \
            patch.object(lmod, "recent_merges", return_value=recent), \
            patch.object(lmod, "proofs_file", return_value=own(T / ("gq3-%s.json" % tag))):
        lmod.keep_proof(str(cg), "claude/h/2026-12-09-live", gh_sweep_checked=now_s - 600,
                        gh_sweep_checked_said={"": {"at": now_s - 600, "off": False, "none": True}})
        lmod.judge(str(cg), "claude/h/2026-12-09-live", **live_kw)
    ok(len(asked) == want, "  a live branch asked 10 minutes ago, %s merge in GitHub's newest closed: %s ask (%s)"
       % ({"none": "no", "old": "an older", "fresh": "a newer"}[tag], want, asked))
lmod.reset()
api_calls = []


def fake_api(method, path, *a, **kw):
    api_calls.append(path)
    return 200, [{"head": {"ref": "claude/h/a"}, "merged_at": "2026-12-09T10:00:00Z"},
                 {"head": {"ref": "claude/h/a"}, "merged_at": "2026-12-08T10:00:00Z"},
                 {"head": {"ref": "claude/h/b"}, "merged_at": None},
                 "not a row"]


fcore = SimpleNamespace(repo_slug=lambda u: "o/r" if u else None, api=fake_api)
env_gh = {k: v for k, v in os.environ.items() if k not in ("LANDED_PRS", "LANDED_NO_GH")}
with patch.object(lmod, "core", return_value=fcore), patch.object(lmod, "_out", return_value="https://github.com/o/r.git"), \
        patch.dict(os.environ, env_gh, clear=True):
    r1 = lmod.recent_merges(str(gq_repo))
    r2 = lmod.recent_merges(str(gq_repo))
ok(len(api_calls) == 1 and "state=closed" in api_calls[0] and set(r1) == {"claude/h/a"} and r1 == r2
   and abs(r1["claude/h/a"] - datetime.datetime(2026, 12, 9, 10, tzinfo=datetime.timezone.utc).timestamp()) < 1,
   "  GitHub's newest closed PRs: one call a process, merged ones only, the newest merge per branch (%s, %s)"
   % (api_calls, r1))
lmod.reset()
api_calls.clear()
fcore.api = lambda *a, **kw: api_calls.append(1) or (502, None)
with patch.object(lmod, "core", return_value=fcore), patch.object(lmod, "_out", return_value="https://github.com/o/r.git"), \
        patch.dict(os.environ, env_gh, clear=True):
    r3 = lmod.recent_merges(str(gq_repo))
    r4 = lmod.recent_merges(str(gq_repo))
with patch.dict(os.environ, {"LANDED_PRS": str(T / "none.json")}):
    r5 = lmod.recent_merges(str(gq_repo))
ok(r3 == {} and r4 == {} and len(api_calls) == 1 and r5 == {},
   "  a GitHub that does not answer gives no trigger, asked once a process; the LANDED_PRS stand-in gives none")
lmod.reset()

# queue-root-cause S3: pre-ledger ended tombstones (no job_id, finish or build) sweep once past done_ttl even when
# origin still holds the tip; fresh ones inside done_ttl stay
reset()
s4_ledger_hosts(30000)
now_t = 30000 + q.ENDED_TTL + 100
old_fin = {"id": "pl-fin", "key": "repo--plfin", "repo": REPO, "branch": "claude/laptop/2026-11-04-plfin",
           "topic": "plfin", "kind": q.FINISH, "state": "ended", "tip": SHA3, "ended_at": 30000}
old_bld = {"id": "pl-bld", "key": "repo--plbld", "repo": REPO, "branch": "claude/laptop/2026-11-29-plbld",
           "topic": "plbld", "state": "ended", "ended_at": 30000}
fresh_fin = {"id": "pl-fresh", "key": "repo--plfresh", "repo": REPO, "branch": "claude/laptop/2026-12-03-plfresh",
             "topic": "plfresh", "kind": q.FINISH, "state": "ended", "tip": SHA3, "ended_at": now_t - 60}
# a non-ledger tombstone ended since the ledger's cutover (the ledger off, an older host) keeps tomb_spent's guard
post_fin = {"id": "pl-post", "key": "repo--plpost", "repo": REPO, "branch": "claude/laptop/2026-12-14-plpost",
            "topic": "plpost", "kind": q.FINISH, "state": "ended", "tip": SHA3, "ended_at": 30100}
st_pl = q.Fleet(URL)
st_pl.do([{"op": "put", "key": x["key"], "entry": x} for x in (old_fin, old_bld, fresh_fin, post_fin)], "seed pre-ledger",
         defer=False)
with patch.object(q, "tomb_spent", return_value=False), patch.object(q, "LEDGER_CUTOVER", 30050):
    sweep_at(now_t, host="laptop")
ok(entry("plfin") is None and entry("plbld") is None and (entry("plfresh") or {}).get("state") == "ended"
   and (entry("plpost") or {}).get("state") == "ended",
   "queue-root-cause S3: pre-ledger ended tombstones past done_ttl sweep even when tomb_spent is False, fresh ones and "
   "one ended since the cutover stay (%s, %s, %s, %s)" % (entry("plfin"), entry("plbld"), entry("plfresh"), entry("plpost")))

# queue-root-cause S3 fix round: _finish_resume_tip fetches an unfetched descendant on origin before merge-base
bare_r = own(T / "frt-origin.git")
ca_r, cb_r = own(T / "frt-a"), own(T / "frt-b")
for p in (bare_r, ca_r, cb_r):
    if p.exists():
        shutil.rmtree(p)
subprocess.run(["git", "init", "-q", "--bare", str(bare_r)], check=True)
subprocess.run(["git", "clone", "-q", str(bare_r), str(ca_r)], check=True)
br_frt = "claude/laptop/2026-12-16-frt"
subprocess.run(["git", "-C", str(ca_r), "checkout", "-q", "-b", br_frt], check=True)
(ca_r / "a.txt").write_text("1\n")
subprocess.run(["git", "-C", str(ca_r), "add", "a.txt"], check=True)
subprocess.run(["git", "-C", str(ca_r), "commit", "-qm", "c1"], check=True)
c1 = subprocess.run(["git", "-C", str(ca_r), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
subprocess.run(["git", "-C", str(ca_r), "send-pack", str(bare_r), "%s:refs/heads/%s" % (br_frt, br_frt)], check=True)
subprocess.run(["git", "clone", "-q", str(bare_r), str(cb_r)], check=True)
subprocess.run(["git", "-C", str(cb_r), "checkout", "-q", br_frt], check=True)
(ca_r / "a.txt").write_text("2\n")
subprocess.run(["git", "-C", str(ca_r), "commit", "-qam", "c2"], check=True)
c2 = subprocess.run(["git", "-C", str(ca_r), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
subprocess.run(["git", "-C", str(ca_r), "send-pack", str(bare_r), "%s:refs/heads/%s" % (br_frt, br_frt)], check=True)
ok(q._finish_resume_tip(str(cb_r), br_frt, guarded=False, cur={"tip": c1, "finish": {}}) == (c2, True),
   "queue-root-cause S3: _finish_resume_tip fetches unfetched origin descendant before ancestry check")

with patch.object(q, "origin_tip", return_value=None):
    ok(q._finish_resume_tip(str(cb_r), br_frt, guarded=False, cur={"tip": c1, "finish": {}}) == (None, None),
       "  an origin that does not answer reads as no tip")

# queue-root-cause S3's landing review: no answer queues a parked landing the claim would then end for good
for by_who, tip_read, says in (("handed", (None, None), "did not read"), ("chain", (SHA3, True), "put by the chain"),
                               ("lander", (SHA3, True), "put by the lander"), ("handed", (SHA3, True), "")):
    reset()
    s4_ledger_hosts(30000)
    br_pk = "claude/laptop/2026-12-22-finpark"
    k_pk = q.key_of(REPO, br_pk)
    fleet().do([{"op": "put", "key": k_pk, "entry": {
        "id": "fp-1", "key": k_pk, "repo": REPO, "branch": br_pk, "topic": "finpark", "kind": q.FINISH, "state": "parked",
        "outcome": "stopped", "tip": SHA3, "ended_at": 29000, "job_id": "job-fp", "step": 1, "step_since": 0, "lease_n": 1,
        "needs": [q.FINISH_NEED, q.KEEP_NEED], "history": [], "finish": {"by": by_who, "from": "laptop", "rule": "C"},
        "park": {"reason": "asked D1", "cls": "person", "code": "ask", "wake": "answer", "at": 29000}}}],
        "seed parked finish", defer=False)
    said_pk = ""
    with patch.object(q, "_finish_resume_tip", return_value=tip_read), \
            patch.object(q, "features", return_value={"laptop": {"keep", "finish-queue"}}), \
            patch.object(q, "fleet_hosts", return_value=["laptop"]), \
            patch.object(q, "eligibility", return_value=None), \
            patch.object(q, "resume_ceiling", return_value=("default", "test")), \
            patch.dict(os.environ, {"DISPATCH_HOST": "laptop"}):
        ns = SimpleNamespace(
            repo=REPO, branch=br_pk, on_here=False, needs="", by="", cwd=REPO,
            arg=None, env=None, after=None, kind=None, pin=None, prefer=None, replace=False,
            refused=None, wait=False, claim=False, tip=None, finish=None, priority="normal",
            arm_need="", why=None, log=None, queued_at=None, refused_at=None, skip_hour=False,
            build_record=None, prefer_berth=None, person=False, wake="", attended=False,
            unattended=False, next_start=False)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                q.cmd_resume(ns, ns)
        except Exception as ex:   # noqa: BLE001  # cq: broad-except the refusal's words are the case
            said_pk = str(ex)
        said_pk += buf.getvalue()
    got_pk = entry("finpark") or {}
    ok((got_pk.get("state") == "parked" and says in said_pk) if says else got_pk.get("state") == "queued",
       "queue-root-cause S3: an answer to a landing parked by %s, tip %s: %s (%s, %s)" % (
           by_who, tip_read[0] and "read", "the park stands" if says else "queued", got_pk.get("state"), said_pk))

# queue-root-cause S3 fix round: cmd_resume excludes ended ledger finish tombstones from parked_finish
reset()
s4_ledger_hosts(30000)
br_tomb = "claude/laptop/2026-12-16-fintomb"
k_tomb = q.key_of(REPO, br_tomb)
tomb_e = {"id": "ft-1", "key": k_tomb, "repo": REPO, "branch": br_tomb, "topic": "fintomb",
          "kind": q.FINISH, "state": "ended", "outcome": "failed", "tip": SHA3, "ended_at": 30000,
          "job_id": "job-ft", "step": 1, "step_since": 0, "lease_n": 1, "needs": [q.FINISH_NEED, q.KEEP_NEED],
          "history": [{"n": 1, "kind": q.FINISH, "outcome": "failed", "ended_at": 30000}],
          "finish": {"by": "handed", "from": "laptop", "rule": "C"}}
fleet().do([{"op": "put", "key": k_tomb, "entry": tomb_e}], "seed ledger finish tombstone", defer=False)
with patch.object(q, "held_here", return_value="local held work"), \
        patch.object(q, "features", return_value={"laptop": {"keep", "mac", "finish-queue"}}), \
        patch.object(q, "fleet_hosts", return_value=["laptop"]), \
        patch.object(q, "eligibility", return_value=None), \
        patch.object(q, "resume_ceiling", return_value=("default", "test")):
    old_host = os.environ.get("DISPATCH_HOST")
    os.environ["DISPATCH_HOST"] = "laptop"
    try:
        ns = SimpleNamespace(
            repo=REPO, branch=br_tomb, on_here=True, needs="mac", by="", cwd=REPO,
            arg=None, env=None, after=None, kind=None, pin=None, prefer=None, replace=False,
            refused=None, wait=False, claim=False, tip=None, finish=None, priority="normal",
            arm_need="", why=None, log=None, queued_at=None, refused_at=None, skip_hour=False,
            build_record=None, prefer_berth=None, person=False, wake="", attended=False,
            unattended=False, next_start=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_tomb = q.cmd_resume(ns, ns)
    finally:
        if old_host is None:
            os.environ.pop("DISPATCH_HOST", None)
        else:
            os.environ["DISPATCH_HOST"] = old_host
got_tomb = entry("fintomb") or {}
ok(rc_tomb == 0 and got_tomb.get("state") == "queued" and got_tomb.get("kind") != q.FINISH
   and "mac" in (got_tomb.get("needs") or []),
   "queue-root-cause S3: guarded --on-here resume over ended ledger finish tombstone probes and queues fallback build (%s, %s)"
   % (rc_tomb, got_tomb))

# answer-road-redo S8: a tip moved by answers alone, a parked finish's answer that is a build's, and the two hand-back
# codes of an answer that could not be applied. A real clone with a real origin, the doc's boxes written by keel's merge
KEEL8 = q.common.load_source("keel_s8", str(q.common.tool("keel")))
ASK8 = q.common.load_source("asklib_s8", str(q.common.tool("asklib.py")))
PAST8 = q.common.load_source("answerspast", str(B / "answerspast.py"))
OWN8 = "Relayed from %s (%s, chat, 2026-12-24): " % (ASK8.owner(), ASK8.owner())
SIGNED8 = "Relayed from %s (%s, board (signed), 2026-12-24): " % (ASK8.owner(), ASK8.owner())
SKIP8 = "Relayed from sk-1 (skipper, 2026-12-24): "
W8, O8, BR8, DOC8 = own(T / "s8"), own(T / "s8.git"), "claude/laptop/2026-12-24-s8", "docs/x.md"
DOC8_TEXT = """# Plan

- **D1 — Which road.** One of two.
  - A — the short one
  - B — the long one

  Reversible: yes
  ➤ Recommended: A
  ➤ Answer:

- **D2 — Drop the old data.** It does not come back.
  - A — drop it
  - B — keep it

  Reversible: no
  ➤ Recommended: B
  ➤ Answer:

## After

Some prose.
"""


def g8(*args, wt=None):
    return subprocess.run(["git", "-C", str(wt or W8), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def commit8(msg, files=()):
    for rel, text in dict(files).items():
        (W8 / rel).parent.mkdir(parents=True, exist_ok=True)
        (W8 / rel).write_text(text)
        g8("add", "--", rel)
    g8("commit", "-q", "--allow-empty", "-m", msg)
    return g8("rev-parse", "HEAD")


def origin8(at):
    """The origin's branch at commit AT, and this clone's reading of it."""
    g8("fetch", "-q", str(W8), "+refs/heads/*:refs/heads/*", wt=O8)
    g8("update-ref", "refs/heads/" + BR8, at, wt=O8)
    g8("fetch", "-q", "origin")


def answered8(items, text=None):
    return KEEL8.merge(text or (W8 / DOC8).read_text(), {"items": items}, today="2026-12-24")[0]


for p in (W8, O8):
    if p.exists():
        shutil.rmtree(p)
subprocess.run(["git", "init", "-q", "--bare", str(O8)], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", str(W8)], check=True)
g8("remote", "add", "origin", str(O8))
commit8("one", {"code.py": "x = 1\n", DOC8: DOC8_TEXT})
g8("checkout", "-q", "-b", BR8)
base8 = commit8("the build", {"code.py": "x = 2\n"})
SAID8 = "Answer: docs/x.md %s relayed\n\nAsk-Answered: docs/x.md#%s"
d1_8 = commit8(SAID8 % ("D1", "D1"), {DOC8: answered8({"D1": SKIP8 + "A"})})
ok(q.answers_past(str(W8), base8, d1_8) and PAST8.why_not(str(W8), base8, d1_8) is None,
   "answers_past: one answer commit, a skipper's on a reversible item (%s)" % PAST8.why_not(str(W8), base8, d1_8))
d2_8 = commit8(SAID8 % ("D2", "D2"), {DOC8: answered8({"D2": OWN8 + "B"})})
ok(q.answers_past(str(W8), base8, d2_8), "  two of them, the owner's on a Reversible: no item (%s)" % PAST8.why_not(str(W8), base8, d2_8))
# an item an earlier answer reopened: keel writes its own `Picked.` line under the box with the owner's pick
g8("checkout", "-q", "-B", "s8-case", base8)
none8 = commit8(SAID8 % ("D1", "D1"), {DOC8: answered8({"D1": OWN8 + "neither, ask me again"})})
text8 = answered8({"D1": OWN8 + "B"})
picks8 = {}
for label8, body8 in (("the pick", text8), ("one more line", text8.replace("Some prose.", "Other prose.")),
                      ("other words on keel's line", text8.replace("> **Picked.** B", "> **Picked.** B, and drop the old data too"))):
    g8("reset", "-q", "--hard", none8)
    picks8[label8] = PAST8.why_not(str(W8), none8, commit8(SAID8 % ("D1", "D1"), {DOC8: body8}))
g8("checkout", "-q", BR8)
ok("> **Picked.** B" in text8 and picks8["the pick"] is None, "  the owner's pick on a reopened item, keel's own line with it (%s)" % picks8["the pick"])
ok(all("outside the answers" in str(picks8[x]) for x in list(picks8)[1:]), "  never with one more edit, or other words on that line (%s)" % picks8)
ok("outside the answers" in str(PAST8.why_not(str(W8), base8, none8)), "  nor an answer that reopens its item, which is still open")
ok(not q.answers_past(str(W8), d2_8, base8) and not q.answers_past(str(W8), base8, base8)
   and not q.answers_past(str(W8), base8, "f" * 40) and not q.answers_past(str(W8), "", d1_8),
   "  never backwards, nowhere, to a commit git lacks or from no tip")
ok((PAST8.before(str(W8), d2_8), PAST8.before(str(W8), base8)) == ((base8, d2_8), (None, None)),
   "  before: the commit under the answers a tip ends on and the newest of them, none where it ends on none")


def branch8(msg, files):
    """The verdict on one more commit over the build, made on a branch of its own."""
    g8("checkout", "-q", "-B", "s8-case", base8)
    at = commit8(msg, {f: v() if callable(v) else v for f, v in files.items()})
    why = PAST8.why_not(str(W8), base8, at)
    g8("checkout", "-q", BR8)
    return why


D1A = lambda: answered8({"D1": SKIP8 + "A"})   # noqa: E731
for said, msg, files, word in (
        ("a commit with the trailer that edits other text of the doc", SAID8 % ("D1", "D1"),
         {DOC8: lambda: D1A().replace("Some prose.", "Other prose.")}, "outside the answers"),
        ("  or the item's own options", SAID8 % ("D1", "D1"),
         {DOC8: lambda: D1A().replace("the short one", "the shorter one")}, "outside the answers"),
        ("  or answers an item it does not name", SAID8 % ("D1", "D1"),
         {DOC8: lambda: answered8({"D2": OWN8 + "B"}, D1A())}, "outside the answers"),
        ("  or edits code beside the answer", SAID8 % ("D1", "D1"), {DOC8: D1A, "code.py": "x = 3\n"}, "other files"),
        ("  or adds a file", SAID8 % ("D1", "D1"), {DOC8: D1A, "docs/y.md": "y\n"}, "adds, removes"),
        ("  or names an item and answers nothing", SAID8 % ("D1", "D1"), {DOC8: DOC8_TEXT + "\n"}, ""),
        ("an answer with no trailer", "Answer: docs/x.md D1", {DOC8: D1A}, "no answer commit"),
        ("a non-owner line on a Reversible: no item", SAID8 % ("D2", "D2"),
         {DOC8: lambda: answered8({"D2": SKIP8 + "A"})}, "not the owner's"),
        ("a code commit", "fix", {"code.py": "x = 4\n"}, "no answer commit")):
    why8 = branch8(msg, files)
    ok(why8 is not None and word in why8, "%s: not past (%s)" % (said, why8))
was8 = base8
for first8, then8, want8 in ((OWN8 + "B", SKIP8 + "A", False), ("B", SKIP8 + "A", False), (OWN8 + "B", OWN8 + "A", True), (SKIP8 + "B", SKIP8 + "A", True)):
    g8("checkout", "-q", "-B", "s8-case", was8)
    one8 = commit8("asked", {DOC8: DOC8_TEXT.replace("➤ Answer:", "➤ Answer: " + first8, 1)})
    two8 = commit8(SAID8 % ("D1", "D1"), {DOC8: DOC8_TEXT.replace("➤ Answer:", "➤ Answer: " + then8, 1)})
    g8("checkout", "-q", BR8)
    why8 = PAST8.why_not(str(W8), one8, two8)
    ok((why8 is None) is want8, "%s's answer over %s: %s (%s)" % ("the owner" if then8.startswith(OWN8) else "a skipper",
       "theirs" if first8.startswith(OWN8) else "one typed in the box" if first8 == "B" else "a skipper's", "past" if want8 else "not past", why8))
# a step's first fire applies answers before its run: such commits are no work of the step (wip-limit's gate still holds it)
GO8, BRIEF8 = "claude/laptop/2026-12-24-s8go", "# go\n\nSteps: S1 of docs/x.md\n"
g8("checkout", "-q", "-B", GO8, base8)
commit8("Seed", {"docs/handoff/2026-12-24-s8go.md": BRIEF8})
commit8(SAID8 % ("D1", "D1"), {DOC8: D1A()})
ok(q._step_already_started(str(W8), GO8, BRIEF8) is False, "a step whose doc an answer commit alone moved: not started yet")
commit8("the step's own words", {DOC8: D1A().replace("Some prose.", "Built.")})
ok(q._step_already_started(str(W8), GO8, BRIEF8) is True, "  an edit of the same doc beside it: started")
# the same where the answer is in the step's own brief: a commit of the fire's, no newer brief
ASK8B = BRIEF8 + "\n" + DOC8_TEXT.split("- **D2")[0].split("\n", 2)[2]
g8("checkout", "-q", "-B", GO8, base8)
commit8("Seed", {"docs/handoff/2026-12-24-s8go.md": ASK8B})
seed8b = g8("rev-parse", "HEAD")
SAIDB8 = "Answer: D1\n\nAsk-Answered: docs/handoff/2026-12-24-s8go.md#D1"
DONE8B = {"docs/handoff/2026-12-24-s8go.md": answered8({"D1": SKIP8 + "A"}, ASK8B)}
commit8(SAIDB8, DONE8B)
ok(q._step_already_started(str(W8), GO8, ASK8B) is False, "  an answer in the step's own brief, no work under it: not started")
g8("reset", "-q", "--hard", seed8b)
commit8("the step's work", {"code.py": "x = 3\n"})
commit8(SAIDB8, DONE8B)
ok(q._step_already_started(str(W8), GO8, ASK8B) is True, "  work, then an answer in its brief: still started")
g8("checkout", "-q", BR8)
# the scope gate under such answers (answer-road-redo S3): the core's gate refuses each tip here for good and passes the build
GATE8 = lambda tip: PAST8.spawn_gate(str(W8), tip, None, topic="b8")   # noqa: E731
CORE8 = lambda repo, at, *a, **k: q.common.Spawn(None if at == base8 else "not the text reviewed", final=at != base8)   # noqa: E731
NOTE8 = lambda repo, at, *a, **k: q.common.Spawn("a note no review read", final=True)   # noqa: E731
with patch.object(PAST8.common, "spawn_gate", side_effect=CORE8), patch.object(PAST8.common, "seed_commit", return_value=base8):
    ok((GATE8(d1_8).why, GATE8(d1_8).final) == ("not the text reviewed", True), "spawn_gate: an answer origin does not hold: refused for good, any session can type one")
    g8("push", "-q", "origin", "%s:refs/heads/%s" % (d1_8, BR8))
    ok(GATE8(d1_8).why is None, "  one origin holds: judged under it")
    ok(GATE8(d2_8).final, "  one more on it that origin lacks: refused for good")
    for line8, passes8 in ((SKIP8 + "A, as recommended", True), (SKIP8 + "B — session ab-12", True), (OWN8 + "B — the long one", True),
                           ("Relayed from coding-7 (%s, chat, 2026-12-24): B" % ASK8.owner(), True), ("Relayed from %s (%s's GitHub, 2026-12-24): A" % (ASK8.owner(), ASK8.owner()), True),
                           (SIGNED8 + "A", True), (SIGNED8 + "= recommended", True), (OWN8 + "= recommended", True), (OWN8 + "as recommended", True),
                           (SIGNED8 + "A, the customer is Example Corp", False), (SIGNED8 + "= recommended, the customer is Example Corp", False),
                           (SIGNED8 + "= recommended — the long one", False), (OWN8 + "as recommended for Example Corp", False),
                           (OWN8 + "A = recommended", False), (OWN8 + "recommended", False), (SIGNED8.replace("(signed)", "(Example Corp)") + "A", False),
                           (OWN8 + "B — the customer is Example Corp", False), ("the customer is Example Corp", False),
                           (SKIP8 + "the customer is Example Corp", False), (SKIP8 + "A\n    the customer is Example Corp", False),
                           ("Relayed from Example Corp budget (skipper, 2026-12-24): A", False)):
        g8("checkout", "-q", "-B", "s8-case", base8)
        c8 = commit8(SAID8 % ("D1", "D1"), {DOC8: DOC8_TEXT.replace("➤ Answer:", "➤ Answer: " + line8, 1)})
        g8("push", "-q", "-f", "origin", "%s:refs/heads/s8-words" % c8)
        ok((GATE8(c8).why is None) is passes8 and q.answers_past(str(W8), base8, c8), "  held by origin, %r: %s" % (line8, "judged under it" if passes8 else "words no review read, refused"))
    g8("checkout", "-q", "-B", "s8-main", "main")
    commit8("main moves", {"other.md": "o\n"})
    g8("push", "-q", "origin", "s8-main:refs/heads/main")
    g8("checkout", "-q", "-B", "s8-case", d1_8)
    g8("merge", "-q", "--no-ff", "-m", "Merge origin/main", "s8-main")
    ok(GATE8(g8("rev-parse", "HEAD")).why is None, "  a merge of main on it: stepped over")
    (W8 / "other.md").write_text("typed into the merge\n")
    g8("commit", "-q", "-a", "--amend", "--no-edit")
    ok(GATE8(g8("rev-parse", "HEAD")).final, "  a merge with text of its own: refused for good")
    def merged8(msg, files):
        """The merge into the answer's tip of main after one more commit of its own, which origin lacks yet."""
        g8("checkout", "-q", "s8-main")
        commit8(msg, files)
        g8("checkout", "-q", "-B", "s8-case", d1_8)
        g8("merge", "-q", "--no-ff", "-m", "Merge s8-main", "s8-main")
        return g8("rev-parse", "HEAD")

    m8 = merged8("main moves again", {"other.md": "o2\n"})
    ok(GATE8(m8).final, "  a merge of what origin lacks: refused for good")
    g8("push", "-q", "origin", "s8-main:refs/heads/main")
    ok(GATE8(m8).why is None, "  the same once origin holds main's side: stepped over")
    # main edits the answered doc too, away from the answer: git merges it clean, and the doc then differs from both parents
    m8 = merged8("main edits the doc", {DOC8: DOC8_TEXT.replace("Some prose.", "Main's prose.")})
    g8("push", "-q", "origin", "s8-main:refs/heads/main")
    if tuple(int(n) for n in re.findall(r"\d+", g8("version"))[:2]) >= (2, 38):
        ok(GATE8(m8).why is None, "  main changed the answered doc too, merged by git alone: stepped over (%s)" % GATE8(m8).why)
    else:
        ok(GATE8(m8).final, "  main changed the answered doc too, under a git with no merge-tree --write-tree: not proved, refused")
    typed8 = (W8 / DOC8).read_text().replace("Main's prose.", "Typed prose.")
    g8("push", "-q", "origin", "%s:refs/heads/s8-pushed" % m8)
    ok(GATE8(m8).why is None, "    and once origin holds that merge, whatever the git")
    (W8 / DOC8).write_text(typed8)
    g8("commit", "-q", "-a", "--amend", "--no-edit")
    ok(GATE8(g8("rev-parse", "HEAD")).final, "    never with other words typed into it")
    m8 = merged8("main brings a brief", {"docs/handoff/2026-10-02-b8.md": "# other\n"})
    g8("push", "-q", "origin", "s8-main:refs/heads/main")
    ok(GATE8(m8).final, "  a merge that brings a brief of this topic: refused for good")
    ok(PAST8.spawn_gate(str(W8 / "docs"), m8, None, topic="b8").final, "    with the repository named by a subfolder too")
    with patch.object(PAST8, "_doc", side_effect=PAST8.Unread("git did not answer")):
        ok((GATE8(d1_8).final, "git did not answer" in GATE8(d1_8).why) == (False, True), "  a read git could not answer: refused for now")
        with patch.object(PAST8.common, "spawn_gate", side_effect=NOTE8):
            ok((GATE8(d1_8).why, GATE8(d1_8).final) == ("a note no review read", True), "    never where the reviewed text itself is refused: for good, in the core's words")
        with patch.object(PAST8.common, "seed_commit", return_value=None):
            ok(GATE8(d1_8).final, "    nor where no review stands: for good")
    # a login that signs its commits and has git log print each signature's check: no sha of ours is read from that text
    (T / "gpg8").write_text("#!/bin/sh\ncase \"$*\" in *--verify*) echo 'gpg: a word on it' >&2; echo '[GNUPG:] GOODSIG 1 t'; exit 0;; esac\n"
                            "cat > /dev/null; printf '\\n[GNUPG:] SIG_CREATED \\n' >&2\n"
                            "printf '%s\\n' '-----BEGIN PGP SIGNATURE-----' '' x '-----END PGP SIGNATURE-----'\n")
    (T / "gpg8").chmod(0o755)
    for key8, val8 in (("gpg.program", str(T / "gpg8")), ("log.showSignature", "true")):
        g8("config", key8, val8)
    g8("checkout", "-q", "-B", "s8-case", d1_8)
    g8("commit", "-q", "-S", "--amend", "--no-edit")
    s8 = g8("rev-parse", "HEAD")
    g8("push", "-q", "origin", "%s:refs/heads/s8-signed" % s8)
    ok("a word on it" in g8("log", "-1", s8) and GATE8(s8).why is None, "  a signed answer, its check printed by git log: judged under it (%s)" % GATE8(s8).why)
    for key8 in ("gpg.program", "log.showSignature"):
        g8("config", "--unset", key8)
    RUN8 = subprocess.run
    for how8, code8 in (("killed", -9), ("of an object this clone lacks", 128)):
        def cut8(argv, **kw):
            return subprocess.CompletedProcess(argv, code8, b"", b"") if "cat-file" in argv else RUN8(argv, **kw)
        with patch.object(PAST8.subprocess, "run", side_effect=cut8):
            ok(GATE8(d1_8).final is False, "  a read %s: for now too" % how8)
    for lost8, tools8 in (("does not load", {"load_source": SyntaxError("half a file")}), ("is not installed", {"tool": None})):
        with patch.object(PAST8, "_TOOLS", {}), patch.object(PAST8.common, "load_source", side_effect=tools8.get("load_source")), \
                patch.object(PAST8.common, "tool", return_value=tools8.get("tool", "/k/keel")):
            v8 = GATE8(d1_8)
        ok((v8.final, lost8.replace("does", "did") in v8.why) == (False, True), "  a keel that %s: for now (%s)" % (lost8, v8.why))
g8("checkout", "-q", "-B", "s8-side", base8)
commit8("side", {"other.py": "o\n"})
g8("checkout", "-q", "-B", "s8-case", d1_8)
g8("merge", "-q", "--no-ff", "-m", SAID8 % ("D1", "D1"), "s8-side")
ok("merge" in (PAST8.why_not(str(W8), base8, g8("rev-parse", "HEAD")) or ""), "a merge carrying the trailer: not past")
g8("checkout", "-q", BR8)
with patch.object(PAST8, "MAX_COMMITS", 1):
    ok("more than 1" in (PAST8.why_not(str(W8), base8, d2_8) or ""), "more commits than the bound: not past")
with patch.object(PAST8, "_git", side_effect=PAST8.NotPast("git did not answer")):
    ok(PAST8.why_not(str(W8), base8, d1_8) == "git did not answer", "a git that does not answer: not past")

# the claim: a queued finish whose branch moved by answers alone goes on at the new tip, its evidence judged at its own
origin8(d2_8)
ok(af.answered_tip(str(W8), BR8, base8) == d2_8 and af.answered_tip(str(W8), BR8, d2_8) is None,
   "autofinish-run's answered_tip: the answers' tip, none where the branch never moved")
for label8, fin8, code8, want8 in (("answers alone", {}, 0, d2_8), ("a merge yes", {"merge": True, "by": "typed"}, 0, None),
                                   ("answers, the lander's start for the stop it judged", {"by": "lander"}, 0, None),
                                   ("answers, a chain's", {"by": "chain"}, 0, None),
                                   ("answers, then this host's own wait", {}, 4, None),
                                   ("an answer committed here, pinned and not pushed", {"from": "laptop"}, "ahead", d2_8)):
    words8, ran8 = [], []
    ent8 = {"branch": BR8, "tip": base8, "host": "laptop" if code8 == "ahead" else "", "finish": dict({"by": "sweep", "rule": "A", "origin_has_tip": True, "from": "buildbox"}, **fin8)}

    def word8(verb, *a):
        words8.append(verb)
        return (0, json.dumps(ent8), "") if verb == "mine" else (0, "", "")

    def wt8(repo, branch, tip, **kw):
        if tip == base8:
            return (None, 4, "ahead of origin") if code8 == "ahead" else (None, 5, "origin's branch is not at the queued tip")
        return (str(W8), 0, None) if code8 in (0, "ahead") else (None, code8, "busy")

    with patch.dict(os.environ, DISPATCH_LABEL="s8-job"), patch.object(af, "queue_word", side_effect=word8), \
            patch.object(af, "self_host", return_value="laptop"), patch.object(af, "queued_worktree", side_effect=wt8), \
            patch.object(af, "read_state", return_value=None), patch.object(af, "run_main", side_effect=lambda a: ran8.append(a) or 0), \
            contextlib.redirect_stdout(io.StringIO()):
        af.queued_main(["fleet:s8", "--repo", str(W8), "--branch", BR8])
    ok([(a.queued_tip, a.queue_entry_tip) for a in ran8] == ([(want8, base8)] if want8 else []) and words8[1:] == ([] if want8 else ["refused" if code8 else "failed"]),
       "  a claim whose branch moved by %s: %s (%s, %s)" % (
           label8, "runs at the new tip" if want8 else "handed back" if code8 else "ends as before", ran8 and ran8[0].queued_tip[:7], words8))

# the host's own worktree still at the tip, the answer committed on origin alone (helm's owner intake): moved on, never ended
g8("checkout", "-q", "--detach", d2_8)
g8("worktree", "add", "-q", "-B", BR8, str(T / "s8-own"), base8)
for label8, held8, fin8, want8 in (("its own put", {"own": True, "pinned": False}, {"by": "handed"}, d2_8), ("a pin here", {"own": False, "pinned": True}, {"by": "handed"}, d2_8),
                                   ("a merge yes", {"own": True, "pinned": False}, {"by": "typed", "merge": True}, base8)):
    g8("reset", "-q", "--hard", base8, wt=T / "s8-own")
    with patch.object(af, "lock_refusal", return_value=None), contextlib.redirect_stdout(io.StringIO()):
        got8 = af.claimed_worktree(str(W8), BR8, base8, fin8, dict(held8, sent=False, origin_held=True))
    ok(got8[0] == want8 and got8[1][1] == 0 and g8("rev-parse", "HEAD", wt=T / "s8-own") == want8,
       "  an answer on origin alone, %s: the worktree %s (%s)" % (label8, "goes on to it" if want8 == d2_8 else "stays at the tip", got8))
g8("worktree", "remove", "--force", str(T / "s8-own"))
# a vendor build's evidence rides, a docs-only or free receipt's lane read there too (vendorhandover's head, S10); a
# land-split's, judged at origin's own tip, does not: that claim ends as before, for its true cause
gone8 = (None, 5, "origin's branch is not at the queued tip")
for label8, run8, rec8, want8 in (("ordinary evidence", {}, {}, d2_8), ("a docs-only receipt", {"review_mode": "docs_only"}, {}, d2_8),
                                  ("a free receipt", {"review_mode": "free"}, {}, d2_8),
                                  ("a land-split's", {}, {"review": {"outcome": "land-split"}}, base8)):
    e8 = {"tip": base8, "build_record": dict({"run": dict({"tip": base8}, **run8)}, **rec8)}
    with patch.object(af, "queued_worktree", side_effect=lambda r, b, tip, **kw: gone8 if tip == base8 else (str(W8), 0, None)), \
            contextlib.redirect_stdout(io.StringIO()):
        got8 = af.claimed_worktree(str(W8), BR8, base8, {"by": "handed"}, {"own": False, "pinned": False, "sent": True, "origin_held": True}, e8)
    ok(got8 == ((d2_8, (str(W8), 0, None)) if want8 == d2_8 else (base8, gone8)),
       "  a branch moved by answers under %s: the claim %s (%s)" % (label8, "goes on there" if want8 == d2_8 else "ends at the queued tip", got8))
g8("checkout", "-q", BR8)
g8("reset", "-q", "--hard", d2_8)

# the queue finds that run by the entry's own tip, which its record keeps through write_state's contract
ok("queue_entry_tip" in af.OPTIONAL_KEYS, "  the run's record keeps the entry's tip")
gd8 = Path(g8("rev-parse", "--absolute-git-dir")) / "claude"
gd8.mkdir(exist_ok=True)
fin_e8 = dict(ljob("s8"), kind=q.FINISH, repo=str(W8), branch=BR8, tip=base8, session="s8-run", running_on="laptop", lease_n=2)
yard8 = {"by": "yard", "queue": "fleet:s8", "session": "s8-run", "tip": d2_8, "queue_job_id": fin_e8["job_id"], "queue_lease_n": 2}
g8("update-ref", "refs/heads/s8-main", d2_8)
for kept8 in (True, False):
    tip8 = {"queue_entry_tip": base8} if kept8 else {}
    with patch.object(q, "repo_path", return_value=W8), patch.object(q, "worktree_read", return_value=(0, str(W8))), \
            patch.object(q, "_main_of_clone", return_value="s8-main"), patch.object(q.common, "forge", return_value="none"):
        (gd8 / "autofinish.json").write_text(json.dumps(dict(yard8, by="handed", ended="x", outcome="launched", **tip8)))
        proof8 = q.finish_main_proof(fin_e8, "laptop")
        ok(q.ran_past(fin_e8, "s8-run") == (d2_8 if kept8 else None) and q.ran_past(fin_e8, "other") is None,
           "  the tip it ran at is %s" % ("read for the entry" if kept8 else "its own tip: nothing to say"))
    ok((proof8 or {}).get("tip") == (base8 if kept8 else None),
       "  a landing with no pull request %s (%s)" % ("is proved at the entry's tip" if kept8 else "at a tip the entry never had is not", proof8))
    ok((q.run_entry_tip(dict(yard8, **tip8)) == base8) is kept8, "  the yard's record %s" % ("matches it" if kept8 else "without it does not"))
(gd8 / "autofinish.json").unlink()

# the resume's tip: origin behind the parked tip keeps the parked one; forge none reads the local branch
origin8(d1_8)
got8 = [q._finish_resume_tip(str(W8), BR8, False, {"tip": t8}) for t8 in (d2_8, d1_8, base8)]
ok(got8 == [(d2_8, False), (d1_8, True), (d1_8, True)],
   "a parked tip ahead of a lagging origin stays; origin at it or past it is origin's (%s)" % (got8,))
ok([q._finish_resume_tip(str(W8), BR8, False, {"tip": t8, "finish": {"origin_has_tip": True}}) for t8 in (d2_8, d1_8)] == [("", None), (d1_8, True)],
   "  one origin held and lost was taken back by somebody: no answer lands it again")
g8("checkout", "-q", "-B", "s8-case", base8)
off8 = commit8("another line", {"code.py": "x = 9\n"})
g8("checkout", "-q", BR8)
ok(q._finish_resume_tip(str(W8), BR8, False, {"tip": off8}) == ("", None), "  a branch rewritten off it: refused as before")
# a clone that never saw the parked tip, whose push failed on its own host: the entry's pin says who holds it
C8 = own(T / "s8-clone")
subprocess.run(["git", "clone", "-q", "--single-branch", "-b", BR8, "file://%s" % O8, str(C8)], check=True, capture_output=True)
far8 = {"tip": d2_8, "host": "buildbox", "finish": {"by": "handed", "from": "buildbox"}}
ok(q.git_in(str(C8), "cat-file", "-e", d2_8)[0] != 0 and q._finish_resume_tip(str(C8), BR8, False, far8) == (d2_8, False)
   and q.lagging_pin(str(C8), BR8, far8, "laptop") == {}, "  answered from a clone that lacks the parked tip: kept for the host that put and holds it")
try:
    said8 = "taken %s" % q.lagging_pin(str(C8), BR8, dict(far8, host=""), "laptop")
except q.Refused as x8:
    said8 = str(x8)
ok("no host is known" in said8, "    and refused for now with no pin to say who does (%s)" % said8[:90])
shutil.rmtree(C8)
with patch.object(q, "held_here", return_value="its worktree here holds commits origin lacks"):
    ok(q.lagging_pin(str(W8), BR8, {"tip": d2_8}, "laptop").get("host") == "laptop"
       and q.lagging_pin(str(W8), BR8, {"tip": d2_8, "host": "laptop"}, "laptop") == {},
       "  such a wake is pinned to the host that holds the tip, one pinned there already left alone")
    for label8, kw8, from8, out8 in (("a finish pinned to the host that put it", {}, "buildbox", {}),
                                     ("a build in its place", {"build": True}, "buildbox", {"host": "buildbox", "pinned_why": q.LACKED_COMMITS, "prefer": ""}),
                                     ("a finish pinned to a host that did not put it", {}, "laptop", "no host is known"),
                                     ("a build in its place", {"build": True}, "laptop", "no host is known")):
        try:
            said8 = q.lagging_pin(str(W8), BR8, {"tip": d2_8, "host": "buildbox", "finish": {"by": "handed", "from": from8}}, "laptop", **kw8)
        except q.Refused as x8:
            said8 = str(x8)
        ok(said8 == out8 if isinstance(out8, dict) else out8 in said8, "  %s: %s" % (label8, "taken there" if from8 == "buildbox" else "refused for now"))
    try:
        q.lagging_pin(str(W8), BR8, {"tip": off8}, "laptop")
        said8 = "taken"
    except q.Refused as x8:
        said8 = "%s %s" % (x8.code, x8)
    ok(said8.startswith("%d " % q.FOR_NOW) and "no host is known" in said8, "  and refused for now where none is known to (%s)" % said8[:90])
    sent8 = {"tip": d2_8, "finish": {"by": "handed", "from": "buildbox"}}
    for label8, kw8, out8 in (("a finish another host put, which a claim here reads from origin", {}, "no host is known"),
                              ("  a build in its place, which a claim here takes from its branch", {"build": True}, "laptop")):
        try:
            said8 = q.lagging_pin(str(W8), BR8, sent8, "laptop", **kw8)["host"]
        except q.Refused as x8:
            said8 = str(x8)
        ok(out8 in said8, "%s: %s" % (label8, "pinned here" if kw8 else "refused for now"))
    g8("checkout", "-q", "main")
    try:
        said8 = "taken %s" % q.lagging_pin(str(W8), BR8, {"tip": d2_8}, "laptop")
    except q.Refused as x8:
        said8 = str(x8)
    g8("checkout", "-q", BR8)
    ok("no host is known" in said8, "  and where only the branch here holds the tip, no worktree of it (%s)" % said8[:90])
with patch.object(q, "no_origin", return_value=True):
    ok(q._finish_resume_tip(str(W8), BR8, False, {"tip": base8}) == (d2_8, False), "  forge none: the local branch's tip")

# the reducer: a vendor build's evidence rides past answers alone, at the tip it vouches for, and goes with any other move
ev8 = lambda mode: {"run": {"mode": "vendor", "agent": "codex", "session": "s8", "ended": 700, "outcome": "clean", "tip": SHA3,   # noqa: E731
                            "branch": "claude/laptop/2026-11-25-ev8", "repo": REPO, "review_mode": mode,
                            "docs_lane": {"base": "a" * 40, "tip": SHA3, "check": "green"}}, "review": None, "gates": []}
ASKED8 = {"reason": "asked D1", "cls": "person", "code": "ask", "wake": "answer", "at": 800, "by": "laptop"}


def park8(topic, fin=None, park=None, **kw):
    return {"repo--" + topic: dict(dict(ljob(topic, kind=q.FINISH, tip=SHA3, finish=fin or {"by": "handed", "rule": "C"},
                                             needs=["finish-queue", "keep"]), state="parked", outcome="stopped", ended_at=800,
                                        park=dict(ASKED8, **(park or {}))), **kw)}


def wake8(E, topic, **kw):
    e = E["repo--" + topic]
    return run(E, dict({"op": "resume", "key": "repo--" + topic, "repo": e["repo"], "branch": e["branch"], "copy_id": topic + "-c",
                        "from": "laptop", "at": 900}, **kw))


for past8, mode8, want8 in ((True, "finish_only", (SHA3, True)), (False, "finish_only", ("d" * 40, False)),
                            (True, "docs_only", (SHA3, True)), (False, "docs_only", ("d" * 40, False)), (True, "land_split", ("d" * 40, False))):
    E = park8("ev8", build_record=ev8(mode8))
    if mode8 == "land_split":
        E["repo--ev8"]["build_record"]["review"] = {"outcome": "land-split"}
    r = wake8(E, "ev8", tip="d" * 40, origin_has_tip=True, **({"answers_past": True} if past8 else {}))
    e8 = E["repo--ev8"]
    ok(r == (True, "queued") and (e8["tip"], "build_record" in e8) == want8 and (mode8 == "land_split" or q.bad_args(e8) is None),
       "a parked finish woken past %s, its evidence %s: %s (%s, %s)" % (
           "answers alone" if past8 else "a code commit", mode8, "kept at its tip" if want8[1] else "cleared", r, q.bad_args(e8)))
for fin8, past8, want8 in (({"by": "typed", "rule": "C"}, True, True), ({"by": "typed", "rule": "C"}, False, False),
                           ({"by": "typed", "rule": "C", "merge": True}, True, False)):
    E = park8("ty8", fin=fin8)
    r = wake8(E, "ty8", tip="d" * 40, origin_has_tip=True, **({"answers_past": True} if past8 else {}))
    ok(r[0] is want8, "  a typed finish%s past %s: %s (%s)" % (" with a merge yes" if fin8.get("merge") else "",
                                                              "answers alone" if past8 else "a commit", "woken" if want8 else "stays", r))

for label8, kw8, tip8 in (("its run launched at the answers' tip", {"head": "d" * 40, "pr": 7}, "d" * 40),
                          ("its run launched and recorded no head", {}, "d" * 40), ("a later commit", {"head": "d" * 40, "pr": 7}, "b" * 40)):
    E = park8("ev8", build_record=ev8("finish_only"), **dict(kw8, outcome="launched"))
    r = wake8(E, "ev8", tip=tip8, origin_has_tip=True, answers_past=True)
    ok(r[0] is (tip8 != "d" * 40) and (r[0] or "its landing launched" in r[1]), "  a landing kept at its tip, its pull request up, %s: %s (%s)" % (
        label8, "woken" if r[0] else "stays", r))

# that tip rides on the ended entry, so the one-run-per-tip rule holds the commit its run stopped on, and a new one starts
E = {"repo--rt8": dict(ljob("rt8", kind=q.FINISH, tip=SHA3, finish={"by": "sweep", "rule": "A"}, needs=["finish-queue", "keep"]),
                       state="running", running_on="laptop", session="rt8-s", lease_n=1, claimed_at=800)}
r = run(E, {"op": "finish-result", "key": "repo--rt8", "job_id": E["repo--rt8"]["job_id"], "n": 1, "session": "rt8-s", "outcome": "stopped",
            "gate": "tests", "at": 900, "ran_tip": "d" * 40})
e8 = E["repo--rt8"]
ok(r[0] and e8["state"] == "parked" and e8["ran_tip"] == "d" * 40 and e8["tip"] == SHA3, "a landing stopped at the answers' tip: its entry says so (%s)" % (r,))
for at8, held8 in (("d" * 40, True), ("b" * 40, False)):
    E2 = copy.deepcopy(E)
    r = run(E2, {"op": "put", "key": "repo--rt8", "entry": dict(ljob("rt8", id="rt8-put2", kind=q.FINISH, tip=at8, finish={"by": "sweep", "rule": "A"},
                                                                   needs=["finish-queue", "keep"]), put_at=950)})
    ok(("ran " in r[1]) is held8 and ("ran_tip" in E2["repo--rt8"]) is held8, "  a put of %s: %s (%s)" % (
        "the commit it ran" if held8 else "a newer one", "refused, one run per tip" if held8 else "taken, the old run's words gone", r))

# each road that holds one run per tip reads the commit the run went at, from its start on (the fix round's findings 1-3)
D8, SWEEP8 = "d" * 40, {"by": "sweep", "rule": "A"}


def ran8(topic, tip=SHA3, ran=D8):
    """{key: entry}, TOPIC's landing at TIP started on laptop at RAN through the start's own op."""
    k = "repo--" + topic
    E = {k: ljob(topic, kind=q.FINISH, tip=tip, finish=dict(SWEEP8), needs=["finish-queue", "keep"], state="claimed",
                 running_on="laptop", claimed_by="laptop", session="", lease_n=1, claimed_at=800, ran_tip="e" * 40)}
    r = run(E, {"op": "start", "key": k, "host": "laptop", "session": topic + "-s", "at": 810, "job_id": E[k]["job_id"], "n": 1,
                **({"ran_tip": ran} if ran else {})})
    assert r == (True, "running"), r
    return E, k


def put8(E, k, tip, by=None):
    topic = E[k]["topic"]
    return run(E, {"op": "put", "key": k, "entry": dict(ljob(topic, id="%s-p%s" % (topic, tip[:3]), kind=q.FINISH, tip=tip,
                                                             finish=by or dict(SWEEP8), needs=["finish-queue", "keep"]), put_at=950)})


E, k = ran8("st8")
E2, k2 = ran8("st9", ran=None)
ok(E[k]["ran_tip"] == D8 and "ran_tip" not in E2[k2], "a landing's start says the commit it went at past its tip, and clears an older run's")
st8 = {"session": "st8-s", "tip": D8, "queue_entry_tip": SHA3}
for label8, state8, flag8, want8 in (("its landing record", st8, "", D8), ("a yard's own word, no record yet", {}, D8, D8),
                                     ("a word that is no commit", {}, "HEAD", None), ("a start at the entry's own tip", dict(st8, tip=SHA3, queue_entry_tip=None), "", None)):
    E3, k3 = ran8("st8")
    E3[k3].update(state="claimed", session="", job="lab")
    E3[k3].pop("ran_tip")
    store3 = SimpleNamespace(view=lambda: (E3, None), do=lambda ops, why, defer=True: [run(E3, o)[1] for o in ops])
    with patch.object(q, "finish_state", return_value=state8):
        r = q.fire_started(store3, k3, {}, argparse.Namespace(session="st8-s", qid="fleet:" + k3, label="lab", job_id=E3[k3]["job_id"],
                                                              lease_n=1, ran_tip=flag8), "laptop")
    ok(r == "running" and E3[k3].get("ran_tip") == want8, "  read at the start from %s: %s (%s)" % (label8, (want8 or "none")[:7], r))
for label8, road8, word8 in (("a person's cancel", "cancelled", "ran ddddddd on laptop: cancelled"), ("a landing", "landed", "ran ddddddd: landed")):
    E, k = ran8("dn8")
    E[k].update(state="done", ran_on="laptop", proof={"road": road8, "by": "laptop"}, done_at=900, ended_at=900)
    got8 = [put8(copy.deepcopy(E), k, t8) for t8 in (D8, SHA3, "b" * 40)]
    ok([g[0] for g in got8] == [False, False, True] and got8[0][1] == word8, "after %s the commit its run went at is held as its tip is, a newer one free (%s)" % (label8, got8))
E, k = ran8("en8")
r = run(E, q.end_op(k, E[k], {"session": "en8-s"}, at=900, tip=""))
ok(E[k]["state"] == "ended" and not E[k].get("outcome"), "a run's end word before its outcome: the tombstone (%s)" % (r,))
got8 = [put8(copy.deepcopy(E), k, t8) for t8 in (D8, "b" * 40)]
ok(got8[0][0] is False and "its end not recorded yet" in got8[0][1] and got8[1][0], "  a put of the commit that ran is held in that gap, a newer one free (%s)" % got8)
with patch.object(q, "repo_path", return_value=W8), patch.object(q, "no_origin", return_value=False):
    for at8, want8 in ((D8, False), (SHA3, False), ("b" * 40, True)):
        with patch.object(q, "origin_tip", return_value=at8):
            ok(q.tomb_spent(dict(E[k], branch=BR8)) is want8, "  its tombstone past its time, origin at %s: %s" % (at8[:7], "gone" if want8 else "kept"))


# answer-road-redo S10: a woken landing whose claim finds no answer left on the tip its run stopped at goes back to the park
# it was woken from, whatever wakes that; an entry that kept no park is handed back as any wait is
for park9 in ({}, {"cls": "machine", "code": "ci-red", "wake": "ci", "reason": "its check is red"}):
    E8 = park8("sp8", park=park9, build_record=json.loads(json.dumps(ev8("finish_only")).replace("ev8", "sp8")))
    was8 = copy.deepcopy(E8["repo--sp8"])
    r = wake8(E8, "sp8", tip=SHA3)
    e8 = E8["repo--sp8"]
    assert r == (True, "queued") and "park" not in e8 and e8["park_was"]["park"] == was8["park"] and q.bad_args(e8) is None, (r, e8)
    kept8 = copy.deepcopy(e8)
    for has8 in (False, True):
        e8 = E8["repo--sp8"] = copy.deepcopy(kept8)
        if not has8:
            e8.pop("park_was")
        e8.update(state="claimed", claimed_by="laptop", running_on="laptop", claimed_at=910, lease_n=e8["lease_n"] + 1)
        word8 = SimpleNamespace(why="no retry on the same tip", cls="wait", code="answers-spent", wait_s=0, skip_hour=False,
                                host_failure=False, start_held=False, refused_at=None, label="job-sp8", qid="fleet:repo--sp8")
        r = run(E8, q._refused_settle_op(word8, "repo--sp8", e8, "laptop", {"id": e8["id"]})[0])
        e8 = E8["repo--sp8"]
        if has8:
            ok(r == (True, q.PARKED) and e8["state"] == q.PARKED and e8["park"] == dict(was8["park"], tip=SHA3) and "park_was" not in e8
               and not e8.get("claimed_by") and all(e8.get(f) == was8.get(f) for f in ("outcome", "ended_at", "tip", "build_record")),
               "a woken landing with no answer left: parked again as it was, waking on %s (%s, %s)" % (
                   was8["park"]["wake"], r, {f: (was8.get(f), e8.get(f)) for f in ("park", "park_was", "claimed_by", "outcome", "ended_at") if was8.get(f) != e8.get(f)}))
            r = wake8(E8, "sp8", tip=SHA3, copy_id="sp8-c2")
            ok(r == (True, "queued"), "  and its next answer wakes it (%s)" % (r,))
        else:
            ok(r[0] and e8["state"] == "queued", "  with no park kept: queued again, never ended (%s)" % (r,))

# a woken landing names the answers' commit from the resume on, before its run starts
ev9 = lambda topic: json.loads(json.dumps(ev8("finish_only")).replace("2026-11-25-ev8", "2026-11-25-" + topic))   # noqa: E731
for label8, by8, moves8, word8 in (
        ("cancelled while queued", "handed", (), "cancelled"), ("cancelled while claimed", "handed", ("claimed",), "cancelled"),
        ("still queued", "handed", None, "queued already"), ("a typed one still queued", "typed", None, "queued already")):
    for put_by in ("sweep", "lander", "handed", "chain"):
        E8 = park8("wk8", fin={"by": by8, "rule": "C"}, build_record=ev9("wk8"), died_n=1)
        r = wake8(E8, "wk8", tip=D8, answers_past=True)
        e8 = E8["repo--wk8"]
        assert r == (True, "queued") and (e8["tip"], q.finish_at(e8), e8.get("died_n")) == (SHA3, D8, None) and q.bad_args(e8) is None, (r, e8)
        if moves8 is not None:
            e8.update({"state": "claimed", "claimed_by": "laptop", "running_on": "laptop", "claimed_at": 910} if moves8 else {})
            run(E8, {"op": "cancel", "key": "repo--wk8", "cond": {"id": e8["id"]}, "job_id": e8["job_id"], "person": True, "by": "laptop"})
        before8 = copy.deepcopy(E8)
        r = put8(E8, "repo--wk8", D8, by={"by": put_by, "rule": "C"})
        ok(r[0] is False and word8 in r[1] and E8 == before8, "a landing woken past answers, %s: a %s's put of the answers' commit changes nothing (%s)" % (label8, put_by, r[1]))
E8 = park8("wd8", build_record=ev9("wd8"), died_n=1, ran_tip=D8)
wake8(E8, "wd8", tip=D8, answers_past=True)
ok(E8["repo--wd8"].get("died_n") == 1, "  its deaths are the commit's it runs at: one that died there keeps the count, a new one starts at none")
sweep8 = importlib.machinery.SourceFileLoader("sweep_keeps8", str(B / "autofinish")).load_module()
ok([sweep8.tip_spent(dict(E[k], outcome="stopped"), t8) for t8 in (D8, SHA3, "b" * 40)] == [True, True, False]
   and [sweep8.tip_spent(dict(E[k], outcome="died", died_n=n8), D8) for n8 in (1, 2)] == [False, True],
   "  autofinish's sweep asks the same of a tombstone: both commits had their run, a death its one retry")
line8 = q.yard_end_line(E[k], {"ended": "2026-12-18T12:00:00+00:00"}, "died", 1)
ok(" died %s ddddddd " % E[k]["branch"] in line8, "  the line of a death the sweep settles names the commit that ran (%s)" % line8)
hold8 = {"hold": "mode is ask", "hold_from": "s-orig", "keel_hold": True, "launched_by": "skipper", "handover": True}
(gd8 / "autofinish.json").write_text(json.dumps(dict(hold8, tip=SHA3, session="s-orig", ended="2026-11-13T10:05:00+00:00", outcome="stopped")))
with patch.object(q, "repo_path", return_value=W8), patch.object(q, "worktree_of", return_value=str(W8)):
    for at8 in ("10:20", "10:40"):
        q.tomb_state(dict(E[k], outcome="stopped", ran_on="buildbox"), "2026-11-13T%s:00+00:00 stopped x held" % at8, "laptop")
        got8 = json.loads((gd8 / "autofinish.json").read_text())
        ok(got8["tip"] == D8 and {f: got8.get(f) for f in hold8} == hold8, "  its end at %s keeps this host's hold, whichever of its commits the record names" % at8)
(gd8 / "autofinish.json").unlink()


def deaths8(tip, ran):
    """How many runs a landing gets that dies each time, the sweep putting the branch's tip again after each."""
    E, k = ran8("dd8", tip=tip, ran=ran)
    for n in range(1, 9):
        run(E, {"op": "finish-result", "key": k, "job_id": E[k]["job_id"], "n": E[k]["lease_n"], "session": E[k]["session"],
                "outcome": "died", "gate": "", "at": 900 + n * 10})
        if not put8(E, k, D8)[0]:
            return n
        E[k].update(state="claimed", running_on="laptop", claimed_by="laptop", lease_n=E[k]["lease_n"] + 1, claimed_at=905 + n * 10)
        r = run(E, {"op": "start", "key": k, "host": "laptop", "session": "dd8-s%d" % n, "at": 906 + n * 10, "job_id": E[k]["job_id"], "n": E[k]["lease_n"]})
        assert r == (True, "running"), r
    return None


ok(deaths8(SHA3, D8) == deaths8(D8, None) == q.DIED_MAX, "a commit that crashes gets %d runs, whether the entry was at it or behind it by answers (%s, %s)" % (
    q.DIED_MAX, deaths8(SHA3, D8), deaths8(D8, None)))

# the reducer: an answer that is a build's to act on takes the parked finish's place, the same job
fb8 = lambda topic, **kw: ljob(topic, id=topic + "-fb", job_id="job-fresh", **dict({"needs": ["mac"], "args": ["--needs", "mac"]}, **kw))   # noqa: E731
E = park8("ab8", step=3, history=[{"i": 1, "n": 1, "step": 3, "outcome": "stopped", "cls": "unfinished"}], lease_n=4)
r = wake8(E, "ab8", as_build=True, fallback=fb8("ab8"))
e8 = copy.deepcopy(E["repo--ab8"])
ok(r == (True, "queued") and "kind" not in e8 and e8["args"].count("--resumed") == 1 and e8["job_id"] == "job-ab8" and e8["step"] == 4
   and e8["lease_n"] == 4 and e8["needs"] == ["keep", "mac"] and not {"tip", "finish", "park", "outcome", "build_record"} & set(e8)
   and q.bad_args(e8) is None,
   "a build takes the parked finish's place: --resumed, the same job, its next step, nothing of the landing (%s, %s)" % (r, e8))
ok(wake8(E, "ab8", as_build=True, fallback=fb8("ab8")) == (False, "queued") and E["repo--ab8"] == e8, "  its replay moves nothing")
E = park8("vb8", vendor_snapshot_behind=True)
r = wake8(E, "vb8", as_build=True, fallback=fb8("vb8"))
ok(r == (True, "queued") and E["repo--vb8"].get("vendor_snapshot_behind") is True and "vendor_snapshot_behind" not in e8,
   "  a vendor worktree's unsaved work, marked on the landing, stays marked on the build (%s)" % (r,))
for label8, kw8, op8, word in (
        ("replayed from before the park", {}, {"queued_op_at": 700}, "parked after this answer"),
        ("whose pull request is up", {"outcome": "launched"}, {}, "launched"),
        ("whose end is not recorded yet", {"park": {"code": "finish-pending", "at": q.now()}, "ended_at": q.now()}, {}, "not recorded"),
        ("whose commits another host holds", {"host": "buildbox", "pinned_why": "commits origin lacks"}, {}, "held on buildbox")):
    E = park8("no8", **kw8)
    before8 = copy.deepcopy(E)
    r = wake8(E, "no8", as_build=True, fallback=fb8("no8"), **op8)
    ok(r[0] is False and word in r[1] and E == before8, "  one %s stays parked (%s)" % (label8, r))
for rank8 in ("force", "high", "low"):
    E = park8("rk8", priority=rank8)
    wake8(E, "rk8", as_build=True, fallback=fb8("rk8", args=["--needs", "mac", "--priority", "high"]))
    ok(E["repo--rk8"]["priority"] == rank8 and E["repo--rk8"]["args"][-3:] == ["--priority", rank8, "--resumed"] and q.bad_args(E["repo--rk8"]) is None, "  at the landing's rank, %s" % rank8)
for label8, pin8, kept8 in (
        ("a declared reason's pin", {"pin_kind": "typed", "pin_why": "printer: only it reaches it"}, True),
        ("the owner's repin", {"pin_kind": "typed", "pin_why": q.REPIN_WHYS[0]}, True),
        ("a login's pin", {"pin_kind": "login", "account": "acct-a"}, True),
        ("the ladder's pin", {"pin_kind": "typed", "pin_why": "a mode yolo launch is judged by this host's plans"}, False),
        ("the ladder's pin as a settled build's landing carries it", {"pinned_why": "a mode yolo launch is judged by this host's plans"}, False),
        ("a pin with no reason", {"pin_kind": "typed"}, False)):
    fb9 = fb8("tp8", prefer="laptop")
    with patch.object(q, "pin_reasons", return_value={"printer"}):
        held8 = q.pin_build(fb9, park8("tp8", host="buildbox", **pin8)["repo--tp8"])
    got8 = {f: fb9.get(f) for f in ("host", "prefer", "pin_kind", "pin_why", "account") if fb9.get(f)}
    ok(held8 is False and got8 == (dict(pin8, host="buildbox") if kept8 else {"prefer": "buildbox"}), "  %s: %s (%s)" % (
        label8, "the build's too" if kept8 else "the landing's alone, the build prefers that host", got8))
    ok(q.bad_args(dict(fb9, args=[*fb9["args"], "--resumed"])) is None, "    a claim takes it")
t8 = lambda *lad, **kw: SimpleNamespace(ladder=(*lad, None), **kw)   # noqa: E731
whys8 = [af.ladder_stay(t, argparse.Namespace(rule=rule), by) for t, rule, by in (
    (t8("a binary", None, False), "C", "sweep"), (t8(None, None, True), "C", "sweep"), (t8(None, "yolo", False), "C", "sweep"),
    (t8(None, None, False), "C", "ship"), (t8(None, None, False), "M", "sweep"), (t8(None, None, False), "C", "brief"),
    (t8(None, None, False), "C", "handed"), (t8(None, None, False), "C", "lander"), (t8(None, None, False, chain_holds=True), "C", "chain"))]
bad8 = [w for w in whys8 + ["the prepared brief's evidence is on this host"]
        if not w or q.parked_work_held_on(q.landing_pin_typed({"host": "laptop", "pinned_why": w}), {}) is not None]
ok(not bad8, "  every reason autofinish-run keeps a landing on its host for reads as the landing's own pin (%s)" % bad8)
ok(all(q.parked_work_held_on(q.landing_pin_typed({"host": "laptop", "pinned_why": w}), {}) == "laptop" for w in (
    q.LACKED_COMMITS, "commits origin lacks", "diverged work: local a, origin b", "forge none: the repo has no remote, so this host alone holds it")),
   "  and work origin lacks, or a repo with no origin, as held there still")
E = park8("ph8", host="buildbox", pinned_why="commits origin lacks")
r = wake8(E, "ph8", as_build=True, fallback=fb8("ph8", host="buildbox", pinned_why="commits origin lacks"))
E9 = park8("pl8", park={"cls": q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads"}, host="buildbox", pinned_why=whys8[2])
r9 = wake8(E9, "pl8", as_build=True, fallback=fb8("pl8", prefer="buildbox"))
ok(r9 == (True, "queued") and not E9["repo--pl8"].get("host") and E9["repo--pl8"]["prefer"] == "buildbox", "  a hand-back's park gives the build the ladder's pin back no more than another's (%s)" % (r9,))
ok(r == (True, "queued") and E["repo--ph8"]["host"] == "buildbox", "  and goes where the build is pinned to that host (%s)" % (r,))

# the two codes: five hand-backs from one host park a finish and a build alike, with a wake the sweep proves
b8 = {"wait": 600, "wait_max": 7200, "park": 5}
for kind8 in (q.FINISH, None):
    for code8 in ("store-unread", "apply-retry"):
        E, k = {"repo--hb8": ljob("hb8", **({"kind": q.FINISH, "tip": SHA3, "finish": {"by": "handed", "rule": "C"}} if kind8 else
                                            {"args": ["--resumed"], "vendor_wake": "its CI is green", "continue": True}))}, "repo--hb8"
        waits8 = []
        if kind8:
            E[k]["ran_tip"] = D8   # woken past answers: the card names the commit it goes at
        for i in range(5):
            at8 = 10000 + 10000 * i
            E[k].update(state="claimed", claimed_by="laptop", claimed_at=at8, job="lab", lease_n=i + 1, not_before=0, refused_by={}, refused_until={})
            op8 = q.settle_op(k, E[k], {}, "failed", "wait", code8, "the store did not read", at=at8, until=0, fields={})
            op8.update(handback=b8, host="laptop", by="laptop")
            r = run(E, op8)
            waits8.append("parked" if E[k]["state"] == "parked" else ((E[k].get("refused_until") or {}).get("laptop") or 0) - at8)
        pk8 = E[k].get("park") or {}
        ok(waits8 == [600, 1200, 2400, 4800, "parked"] and (pk8.get("cls"), pk8.get("code"), pk8.get("wake")) ==
           (q.HANDBACK_CLS, code8, "store-reads"),
           "%s handed back under %s: 10 minutes doubling, the fifth parks (%s, %s)" % ("a finish" if kind8 else "a build", code8, waits8, pk8))
        if kind8:
            ok(" on ddddddd:" in str(pk8.get("reason")) and pk8.get("tip") != D8, "  its card names the commit it goes at (%s)" % pk8.get("reason"))
        E[k].update(requeued_from="buildbox", requeued_at=300)
        r = run(E, {"op": "unpark", "key": k, "wake": "store-reads", "job_id": E[k]["job_id"], "at": 99000})
        ok((E[k].get("requeued_from"), E[k].get("requeued_at")) == ((None, None) if kind8 else ("buildbox", 300)),
           "  %s" % ("a landing's requeue marks go" if kind8 else "a cut build is still known to have started: no re-draw of its step"))
        ok(r == (True, "queued") and "handbacks" not in E[k] and ("--resumed" in (E[k].get("args") or [])) is (not kind8),
           "  its wake queues the same step, its count afresh (%s)" % (r,))
        ok(kind8 or (E[k].get("vendor_wake"), E[k].get("continue")) == ("its CI is green", True), "  what the build's next run resumes stands")


def store8(rows=(), fail=None):
    def read(word, branch):
        if fail:
            raise fail
        return list(rows)
    return patch.object(q, "answers_store", return_value=SimpleNamespace(rows=read))


_low8 = lambda e: str(e.get("host") or "").lower()   # noqa: E731
hp8 = lambda code, by="laptop": dict(ljob("s8"), repo=str(W8), branch=BR8, state="parked",   # noqa: E731
                                     park={"reason": "r", "cls": q.HANDBACK_CLS, "code": code, "wake": "store-reads", "by": by, "at": 1, "tip": ""})
row8 = {"rel": DOC8, "item": "D1", "line": SKIP8 + "A"}
with patch.object(q, "repo_path", return_value=W8):
    with store8([row8]):
        ok(all(q.handback_woken(hp8(c), "laptop") for c in ("store-unread", "apply-retry")), "the store reads again: both parks wake")
        with patch.object(q, "eligibility", side_effect=lambda e, h, feats=None, *, placing=False: "pinned" if _low8(e) not in ("", h) else None):
            ok(q.handback_woken(hp8("store-unread", "buildbox"), "laptop"), "  by any host that may run it: the store is the fleet's")
            ok(q.handback_woken(dict(hp8("store-unread", "buildbox"), host="buildbox"), "laptop") is None, "  never by one that may not")
        off8 = q.store_hold_off(hp8("store-unread", "buildbox"), "laptop", 1000)
        E = {"repo--s8": hp8("store-unread", "buildbox")}
        r = run(E, dict({"op": "unpark", "key": "repo--s8", "wake": "store-reads", "job_id": E["repo--s8"]["job_id"], "at": 1000}, **off8))
        ok(r == (True, "queued") and E["repo--s8"]["refused_until"].get("buildbox", 0) > 1000
           and not q.store_hold_off(hp8("store-unread"), "laptop", 1000), "  which holds off the one that could not read it (%s)" % off8)
        with patch.object(q.common, "load_source", return_value=SimpleNamespace(nopick_holds=Mock(side_effect=SystemExit("no history")))):
            ok(q.handback_woken(hp8("apply-retry"), "laptop") is None and q.handback_woken(hp8("store-unread"), "laptop"),
               "  a row whose history never reads keeps an apply-retry park, or it would wake and park again without end")
    for fail8 in (q.Unreachable("away"), q.Torn("torn"), q.Refused("no home", q.FOR_NOW)):
        with store8(fail=fail8):
            ok(q.handback_woken(hp8("store-unread"), "laptop") is None, "  a store that does not read keeps it (%s)" % type(fail8).__name__)

# what the answer asks for: the brief's own question or a standing Redesign? hit is a build's; a doc's item is the finish's
brm8 = lambda hit=None, why=None, synced=True: SimpleNamespace(open_hit=lambda wt, br: (hit, [], why), _SYNCED={(str(W8), BR8): synced})   # noqa: E731
for label8, rel8, br8, want8 in (("the dispatch brief", "docs/handoff/2026-12-24-s8.md", brm8(), True), ("a doc's item", DOC8, brm8(), False),
                                 ("an owner stop's -ask.md", "docs/handoff/2026-12-24-s8-ask.md", brm8(), False),
                                 ("a doc's item, a Redesign? hit standing", DOC8, brm8("a" * 40), True)):
    with store8([dict(row8, rel=rel8)]), patch.object(q, "_build_review", return_value=br8):
        ok(q.answer_wants_build(str(W8), BR8, False) is want8, "an answer to %s: %s" % (label8, "a build" if want8 else "the finish again"))
for taken8, want8 in ((50, False), (150, True)):
    with store8([dict(row8, rel="docs/handoff/2026-12-24-s8.md", taken={"entry": "old", "host": "laptop", "at": taken8}), row8]), \
            patch.object(q, "_build_review", return_value=brm8()):
        ok(q.answer_wants_build(str(W8), BR8, False, 100, "old") is False, "a brief's row the parked finish's own run took: the finish again")
        ok(q.answer_wants_build(str(W8), BR8, False, 100, "other") is want8, "a brief's row taken %s the parked finish was put: %s" % (
            "after" if want8 else "before", "a build" if want8 else "acted on by the build that handed it over"))
for label8, st8, br8 in (("a store that does not read", store8(fail=q.Unreachable("away")), brm8()),
                         ("a round ref that does not read", store8([row8]), brm8(why="no commit")),
                         ("origin's round ref not fetched", store8([row8]), brm8(synced="failed"))):
    with st8, patch.object(q, "_build_review", return_value=br8):
        try:
            said8 = "answered %s" % q.answer_wants_build(str(W8), BR8, False)
        except q.Refused as x8:
            said8 = "%s %s" % (x8.code, x8)
    ok(said8.startswith("%d " % q.FOR_NOW), "  %s: refused for now (%s)" % (label8, said8[:80]))

reset()
# work-sizing S2: the hosts ref hangs while the queue ref answers. One put losing two leases waits for the work's copy once.
hang_store = fleet()
hang_entry = dict(id="copyhang" * 4, key="repo--copyhang", repo=REPO, branch="claude/laptop/2026-11-14-copyhang", state="queued",
                  priority="normal", queued_at=1, event_at=1, put_at=1, attempts=0, args=[], env={},
                  work={"version": 1, "kind": "task", "original_id": "a" * 24, "bundle_id": "b" * 24,
                        "members": ["copy hang"], "first_put_at": 1})
hang_fetch, hang_push, hang_asked, hang_lost = q.Fleet.fetch, q.Fleet.push, [], []


def hung(self, timeout=30):
    if self.ref != q.HOSTS_REF:
        return hang_fetch(self, timeout)
    hang_asked.append(timeout)
    q._DOWN[self.down_key()] = (q.time.monotonic(), "timed out")
    raise q.Unreachable("timed out")


def lose_twice(self, *a, **k):
    if len(hang_lost) == 2:
        return hang_push(self, *a, **k)
    self.work_guard(k.get("guard"))   # push's own ask, before its lease is lost
    hang_lost.append(1)
    return "lost", "stale info"


with patch.object(q.Fleet, "fetch", hung), patch.object(q.Fleet, "push", lose_twice):
    hang_store.do([{"op": "put", "key": "repo--copyhang", "entry": hang_entry}], "put")
    ok((len(hang_lost), len(hang_asked), dict(q._DOWN)) == (2, 1, {}) and (entry("copyhang") or {}).get("work"),
       "a hanging work copy costs one put one wait, lands it and marks no home down (%d lost, %d asked, %s)"
       % (len(hang_lost), len(hang_asked), dict(q._DOWN)))
    hang_store.do([{"op": "set", "key": "repo--copyhang", "fields": {"note": "again"}}], "set")
    ok(len(hang_asked) == 2, "  and the next write asks the copy again (%d asked)" % len(hang_asked))

reset()
print("%d failed" % len(fails) if fails else "  all S14, queue-no-eat S3 and S4 cases ok")
sys.exit(1 if fails else 0)

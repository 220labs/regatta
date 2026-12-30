#!/usr/bin/env python3
"""queue-claim-dead (TODO.md's item, 2026-11-24/25): a start whose write to the queue ref loses the swap is asked again
from a fresh read, and one that loses past its bound leaves its claim to dispatch's hand-back (`refused --start-held`,
its claim_back), queued again and claimed again, never `claimed` with no run. queue-fire-race (2026-12-15): a lost
lease is contention, asked again within START_CONTEND_S outside asks and START_LOST_MAX asks and said `contended:` past them, its
hand-back (`--contended`) giving the attempt back; an unanswered push keeps its one more ask. The item's three refusal shapes, each as the
home answers git's push: a stale-info reject (the client's lease), a ref lock mismatch (`cannot lock ref … but
expected`), and an unpublished start permission (a push the home never answered: `start permission was not published`).
Each against both start words dispatch asks: `mine` (its fence under the start lock) and `started` (its record's word).

queue-start-first (2026-12-26): a start that lost an ask says so at refs/regatta/waiting/<host>, and a background write
on any host gives way to it for a bounded time (the last block).

Run by test_queue.sh, inside its scratch HOME, config dir, queue home and stand-in launchctl:
    python3 test_queue_start_retry.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import contextlib
import importlib.machinery
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
B = Path(QB).parent
q = importlib.machinery.SourceFileLoader("dq_start_retry", QB).load_module()
QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
URL = str(T / "queue.git")
CTX = ["--cap", "3", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
REPO = str(T / "repo")
QL = q.logdir() / "queue.jsonl"
# the stand-in tips are no commits: a claim that asks origin for a prepared build's evidence hears that it holds none
NO_EVIDENCE = SimpleNamespace(nameless_landing=lambda wt, tip, own: (None, None, False, (None,)))
ENV = {"DISPATCH_HOST": "laptop", "DISPATCH_QUEUE_PUT_PAUSE": "0", "DISPATCH_QUEUE_START_PAUSE": "0"}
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


def queue_push(args):
    """A push of the queue, not of a start's waiting signal: the pushes a case counts and fails."""
    return bool(args) and args[0] == "push" and not any(q.WAITING_REF in str(a) for a in args)


def signals():
    """{ref: commit message} of the waiting signals the home holds."""
    r = subprocess.run(QGIT + ["for-each-ref", "--format=%(refname)", q.WAITING_REF], capture_output=True, text=True)
    return {x: subprocess.run(QGIT + ["log", "-1", "--format=%B", x], capture_output=True, text=True).stdout
            for x in r.stdout.split()}


def reset():
    for x in signals():
        subprocess.run(QGIT + ["update-ref", "-d", x], capture_output=True)
    q._SAID.clear(); q._PAST_BOUND.clear()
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
    q._FRESH.clear(); q._DOWN.clear()


def cli(*args, host="laptop", at=None):
    env = dict(ENV, DISPATCH_HOST=host)
    if at is not None:
        env["DISPATCH_QUEUE_NOW"] = str(at)
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=dict(os.environ, **env))
    return r.returncode, r.stdout, r.stderr


def entry(topic):
    r = subprocess.run(QGIT + ["show", "%s:queue/repo--%s.json" % (q.REF, topic)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def events(kind):
    return [json.loads(x) for x in open(QL) if '"event": "%s"' % kind in x] if QL.exists() else []


def claimed_here(topic, at=None):
    """An entry put and claimed by this host's own claim, as a fired job finds it: (qid, its job's label)."""
    rc, out, err = cli("enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-25-" + topic, "--claim", *CTX, at=at)
    e = entry(topic) or {}
    assert rc == 0 and e.get("state") == "claimed" and e.get("job"), (rc, out, err, e)
    return "fleet:repo--" + topic, e["job"]


SHA_ = "d" * 40
HOME_URL = "https://github.com/example/queue-home.git"
# (verdict the push text reads as, the home's answer as git prints it): stdout's porcelain, then stderr
SHAPES = {
    "a stale-info reject": (1, "lost", "!\t%s:refs/regatta/queue\t[rejected] (stale info)\nDone\n" % SHA_,
                            "error: failed to push some refs to '%s'" % HOME_URL),
    "a ref lock mismatch": (1, "lost", "To %s\n!\t%s:refs/regatta/queue\t[remote rejected] (cannot lock ref 'refs/regatta/queue': is at "
                            "%s but expected %s)\nDone\n" % (HOME_URL, SHA_, "e" * 40, "b" * 40), "error: failed to push some refs"),
    "an unpublished start permission": (128, "down", "", "error: RPC failed; HTTP 502 curl 22 The requested URL returned error: 502\n"
                                        "send-pack: unexpected disconnect\nerror: failed to push some refs to '%s'" % HOME_URL),
}
real_git = q.Fleet.git


class Clock:
    """Only the queue sees this clock; subprocess waiting keeps the real time module."""
    def __init__(self):
        self.value = 1000.0

    def monotonic(self):
        return self.value

    def sleep(self, seconds):
        self.value += seconds

    def __getattr__(self, name):
        return getattr(time, name)


def home_answers(rc, out, err, times, before=None):
    """A stand-in for git whose first TIMES pushes the home answers with OUT and ERR (exit RC), the rest real.
    BEFORE runs at the last such push (a peer's write meanwhile, after the first ask's last read). Returns (git,
    pushes seen)."""
    seen = []

    def git(self, *args, **kw):
        if queue_push(args):
            seen.append(args)
            if len(seen) <= times:
                if before and len(seen) == times:
                    before()
                return subprocess.CompletedProcess(args, rc, out, err)
        return real_git(self, *args, **kw)
    return git, seen


def run(argv, at=None, env=None):
    """q.main in this process, under the suite's env and ENV's extra: (rc, stdout)."""
    buf = io.StringIO()
    env = dict(ENV, **(env or {}))
    if at is not None:
        env["DISPATCH_QUEUE_NOW"] = str(at)
    with patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
        try:
            rc = q.main(argv) or 0
        except SystemExit as x:
            rc = x.code
    q._FRESH.clear(); q._DOWN.clear()
    return rc, buf.getvalue()


for name, (prc, verdict, hout, herr) in SHAPES.items():
    ok(q.push_verdict(prc, hout + herr) == verdict, "%s reads %s, as the home's answer at the queue's three starts did" % (name, verdict))
    # a lost lease is tried TRIES times inside one do(), a push the home never answered once: the first ask spent whole
    times = q.TRIES if verdict == "lost" else 1
    for word in ("mine", "started"):
        print("  %s, %s: one retry that wins" % (name, word))
        reset()
        qid, label = claimed_here("w")
        git, seen = home_answers(prc, hout, herr, times)
        with patch.object(q.Fleet, "git", git):
            argv = [word, qid, "--label", label] + (["--session", "sess-w"] if word == "started" else []) + CTX
            rc, said = run(argv)
        e = entry("w") or {}
        want = ("claimed", None) if word == "mine" else ("running", "sess-w")
        ok(rc == 0 and len(seen) == times + 1 and (e.get("state"), e.get("session") or None) == want,
           "the second ask wins from a fresh read: exit 0, %s (%s; %d pushes; %s)" % (want[0], rc, len(seen), said.strip()[-120:]))
        retries = events("start-retry")
        ok(len(retries) == 1 and retries[0].get("what") == word and retries[0].get("key") == qid,
           "  one start-retry line in queue.jsonl, naming the word and the entry (%s)" % retries)

        if verdict == "lost":
            # queue-fire-race (2026-12-15): a lost lease is contention, asked again within START_CONTEND_S. do()'s
            # own pauses between its TRIES pushes are skipped here (up to 18 lost pushes a case); the bound is clocked
            print("  %s, %s: lost three asks in a row, then won" % (name, word))
            reset()
            qid, label = claimed_here("c")
            git, seen = home_answers(prc, hout, herr, 3 * times)
            with patch.object(q.Fleet, "git", git), patch.object(q.time, "sleep", lambda _s: None):
                argv = [word, qid, "--label", label] + (["--session", "sess-c"] if word == "started" else []) + CTX
                rc, said = run(argv)
            e = entry("c") or {}
            want = ("claimed", None) if word == "mine" else ("running", "sess-c")
            ok(rc == 0 and len(seen) == 3 * times + 1 and (e.get("state"), e.get("session") or None) == want
               and len(events("start-retry")) == 3,
               "  the fourth ask wins: exit 0, %s, three start-retry lines (%s; %d pushes; %d retries; %s)"
               % (want[0], rc, len(seen), len(events("start-retry")), said.strip()[-120:]))

            print("  %s, %s: lost past the bound, handed back held with no attempt spent" % (name, word))
            reset()
            t0 = int(time.time())
            qid, label = claimed_here("h", at=t0)
            prev_attempts = int((entry("h") or {}).get("attempts") or 0)
            git, seen = home_answers(prc, hout, herr, 99)
            with patch.object(q.Fleet, "git", git), patch.object(q.time, "sleep", lambda _s: None):
                argv = [word, qid, "--label", label] + (["--session", "sess-h"] if word == "started" else []) + CTX
                rc, said = run(argv, at=t0)
            ok(rc == 4 and len(seen) == q.START_LOST_MAX * times,
               "  asked START_LOST_MAX times, lost each: exit 4 (%s; %d pushes; %s)" % (rc, len(seen), said.strip()[-160:]))
            ok(len(said.strip().splitlines()) == 1 and said.startswith(q.CONTENDED) and "rejected]" in said
               and "asked %d times" % q.START_LOST_MAX in said,
               "  saying so in one line: contended, the home's answer, the asks (%s)" % said.strip()[-200:])
            ok((entry("h") or {}).get("state") == "claimed", "  the claim is left for its job's hand-back, unchanged")
            # dispatch's claim_back of a contended word: held, its attempt given back
            rc, out, err = cli("refused", qid, "--label", label, "--why", "the queue did not authorize %s (%s); the next "
                               "step waits for a run to end" % (qid, said.strip()), "--start-held", "--contended",
                               "--cls", "wait", "--code", "queue-contended", *CTX, at=t0 + 1)
            e = entry("h") or {}
            ok(rc == 0 and ": queued" in out and e.get("state") == "queued" and not e.get("claimed_by")
               and "laptop" not in (e.get("refused_by") or {}) and int(e.get("attempts") or 0) == prev_attempts - 1,
               "  `refused --contended` puts it back queued, no host skipping it, its attempt given back (%s %s attempts=%s)"
               % (rc, out.strip(), e.get("attempts")))
            rc, out, err = cli("claim", *CTX, at=t0 + 5)
            e = entry("h") or {}
            ok(e.get("state") == "claimed" and int(e.get("attempts") or 0) == prev_attempts and e.get("job") != label,
               "  and the next claim takes it again, counting one attempt as the first did (attempts=%s state=%s)"
               % (e.get("attempts"), e.get("state")))

            print("  %s, %s: the time bound stops the asks before START_LOST_MAX" % (name, word))
            reset()
            qid, label = claimed_here("b")
            git, seen = home_answers(prc, hout, herr, 99)
            with patch.object(q.Fleet, "git", git), patch.object(q, "time", Clock()), \
                    patch.object(q.random, "uniform", return_value=1.0):
                argv = [word, qid, "--label", label] + (["--session", "sess-b"] if word == "started" else []) + CTX
                rc, said = run(argv, env={"DISPATCH_QUEUE_START_CONTEND_S": "0.001", "DISPATCH_QUEUE_START_PAUSE": "1"})
            ok(rc == 4 and len(seen) == times and not events("start-retry") and q.CONTENDED in said,
               "  one ask only, said contended (%s; %d pushes; %s)" % (rc, len(seen), said.strip()[-160:]))
            continue

        print("  %s, %s: unanswered again, handed back to queued and claimed again" % (name, word))
        reset()
        # Step dispatch-queue's fake clock (DISPATCH_QUEUE_NOW) between claims: job_label stamps whole seconds
        # (.q<YYYYmmddHHMMSS>), and on the "down" shape nothing sleeps (DISPATCH_QUEUE_START_PAUSE=0), so a fast runner
        # otherwise completes both claims within one wall-clock second and gets the same label text.
        t0 = int(time.time())
        qid, label = claimed_here("h", at=t0)
        prev_attempts = int((entry("h") or {}).get("attempts") or 0)
        git, seen = home_answers(prc, hout, herr, 2 * times)
        with patch.object(q.Fleet, "git", git):
            argv = [word, qid, "--label", label] + (["--session", "sess-h"] if word == "started" else []) + CTX
            rc, said = run(argv, at=t0)
        ok(rc == 4 and len(seen) == 2 * times, "asked twice, unanswered twice: exit 4 (%s; %d pushes; %s)"
           % (rc, len(seen), said.strip()[-160:]))
        ok(len(said.strip().splitlines()) == 1 and "failed to push some refs" in said and "asked twice" in said
           and q.CONTENDED not in said and ("unreadable: " in said if word == "mine" else "unconfirmed" in said),
           "  saying so in one line, with the home's answer, never as contention (%s)" % said.strip()[-160:])
        ok((entry("h") or {}).get("state") == "claimed", "  the claim is left for its job's hand-back, unchanged")
        # dispatch's claim_back: the job's own conditional hand-back, its cap words
        rc, said, err = cli("refused", qid, "--label", label, "--why", "the queue did not authorize %s under the start lock "
                            "(unreadable: x); the next step waits for a run to end" % qid, "--start-held", *CTX, at=t0 + 1)
        e = entry("h") or {}
        ok(rc == 0 and ": queued" in said and e.get("state") == "queued" and not e.get("claimed_by")
           and "laptop" not in (e.get("refused_by") or {}),
           "  claim_back's `refused --start-held` puts it back queued, no host skipping it (%s %s)" % (rc, said.strip()))
        rc, said, err = cli("claim", *CTX, at=t0 + 5)
        e = entry("h") or {}
        ok(e.get("state") == "claimed" and e.get("claimed_by") == "laptop"
           and int(e.get("attempts") or 0) == prev_attempts + 1
           and e.get("job") and e.get("job") != label,
           "  and the next claim takes it again, under a new job (prev=%s job=%s attempts=%s state=%s)"
           % (label, e.get("job"), e.get("attempts"), e.get("state")))

print("  start-budget-one-ask: slow asks lose twice then win; continued losses still stop at the ask cap")
for word in ("mine", "started"):
    for losses in (2, q.START_LOST_MAX):
        reset()
        qid, label = claimed_here("slow")
        clock = Clock()
        prc, _, out, err = SHAPES["a stale-info reject"]
        git, seen = home_answers(prc, out, err, losses * q.TRIES)

        def slow_git(self, *args, **kw):
            if queue_push(args):
                clock.sleep(40.0 / q.TRIES)
            return git(self, *args, **kw)

        with patch.object(q.Fleet, "git", slow_git), patch.object(q, "time", clock), \
                patch.object(q.random, "uniform", return_value=1.0):
            argv = [word, qid, "--label", label, "--no-retry-down"] + \
                (["--session", "sess-slow"] if word == "started" else []) + CTX
            rc, said = run(argv, env={"DISPATCH_QUEUE_START_PAUSE": "2"})
        e = entry("slow") or {}
        if losses == 2:
            ok(rc == 0 and len(seen) == 2 * q.TRIES + 1 and len(events("start-retry")) == 2
               and e.get("state") == ("claimed" if word == "mine" else "running"),
               "%s: two 40 s lost asks then a grant (%s; %d pushes; %s)" % (word, rc, len(seen), said.strip()))
        else:
            ok(rc == 4 and len(seen) == q.START_LOST_MAX * q.TRIES and said.startswith(q.CONTENDED)
               and "asked %d times in %d s" % (q.START_LOST_MAX, clock.value - 1000) in said,
               "%s: six slow lost asks refused with count and total seconds (%s)" % (word, said.strip()))

print("  queued-finish waits for slow mine asks, preserving a grant or the contention refund")
af = importlib.machinery.SourceFileLoader("af_start_retry", str(B / "autofinish-run")).load_module()
real_run, real_do, real_locked = subprocess.run, q.Fleet.do, q.Fleet.locked
for losses, fetch_s, push_s, lock_s, pending, down_first in (
        (2, 10, 10, 0, False, False),
        (5, 29, 31, 0, False, False),
        (q.START_LOST_MAX, 20, 30, 0, False, False),
        (5, 29, 59, 44, True, False),
        (q.START_LOST_MAX, 29, 59, 44, True, False),
        (5, 29, 59, 44, True, True)):
    reset()
    qid, label = claimed_here("queued-slow")
    e = entry("queued-slow")
    q.Fleet(URL).do([{"op": "set", "key": "repo--queued-slow", "fields": {
        "kind": "finish", "tip": "a" * 40, "finish": {"by": "sweep", "rule": "A", "from": "laptop"}}}],
        "test: a queued finish", defer=False)
    clock, calls, flushing, transport = Clock(), [], [False], []
    down_sent = [False]
    if pending:
        q.outbox_add({"op": "set", "key": "repo--queued-slow", "fields": {"retry_probe": True}})
    prc, _, out, err = SHAPES["a stale-info reject"]
    git, seen = home_answers(prc, out, err, losses * q.TRIES)

    class QueueProcess:
        """Run the actual queue in-process and enforce the caller's timeout against simulated elapsed time."""
        def run(self, cmd, **kw):
            if cmd[:2] != [sys.executable, af.QUEUE]:
                return real_run(cmd, **kw)
            calls.append((cmd[2:], kw["timeout"]))
            before = clock.monotonic()
            rc, said = run(cmd[2:] + CTX, env={"DISPATCH_QUEUE_START_PAUSE": "2"})
            if clock.monotonic() - before > kw["timeout"]:
                raise subprocess.TimeoutExpired(cmd, kw["timeout"])
            return subprocess.CompletedProcess(cmd, rc, said, "")

        def __getattr__(self, name):
            return getattr(subprocess, name)

    def queued_do(self, ops, why, defer=True):
        flushing[0] = why.startswith("outbox of ")
        try:
            return real_do(self, ops, why, defer=defer)
        finally:
            flushing[0] = False

    def queued_locked(self, wait=75):
        if calls and calls[-1][0][0] == "mine" and wait == 45:
            assert lock_s < wait, "fixture exceeds the clone lock wait"
            clock.sleep(lock_s)
        return real_locked(self, wait=wait)

    def queued_slow_git(self, *args, **kw):
        if calls and calls[-1][0][0] == "mine" and args and args[0] == "push" and not queue_push(args):
            clock.sleep(10)   # the waiting signal and its clearing, within their own bound
            return git(self, *args, **kw)
        if calls and calls[-1][0][0] == "mine" and args and args[0] in ("fetch", "push"):
            cost = fetch_s if args[0] == "fetch" else push_s
            assert cost < kw.get("timeout", 60), "fixture exceeds an individual transport timeout"
            clock.sleep(cost)
            role = "copy" if args[0] == "fetch" and args[-1] == "+%s:%s" % (q.HOSTS_REF, q.HOSTS_REF) else args[0]
            transport.append((role, flushing[0]))
            if args[0] == "push" and flushing[0]:
                # Keep the real outbox pending through every ask, consuming its full CAS round before the view.
                return subprocess.CompletedProcess(args, prc, out, err)
            if args[0] == "push" and down_first and not down_sent[0]:
                down_sent[0] = True
                return subprocess.CompletedProcess(args, 124, "", "test: unanswered push")
        return git(self, *args, **kw)

    buf = io.StringIO()
    with patch.dict(os.environ, dict(ENV, DISPATCH_LABEL=label, AUTOFINISH_HOST="laptop")), \
            patch.object(q.Fleet, "git", queued_slow_git), patch.object(q.Fleet, "do", queued_do), \
            patch.object(q.Fleet, "locked", queued_locked), patch.object(q, "time", clock), \
            patch.object(q.random, "uniform", return_value=1.0), patch.object(af, "subprocess", QueueProcess()), \
            patch.object(af, "queued_worktree", return_value=(REPO, 0, "")), \
            patch.object(af, "load_bin", return_value=NO_EVIDENCE), \
            patch.object(af, "Tree"), patch.object(af, "read_state", return_value=None), \
            patch.object(af, "run_main", return_value=0) as launch, contextlib.redirect_stdout(buf):
        rc = af.queued_main([qid, "--repo", REPO, "--branch", e["branch"]])
    current = entry("queued-slow")
    spent = clock.value - 1000
    asks = min(losses + 1, q.START_LOST_MAX) + int(down_first)
    ok(transport.count(("fetch", False)) == asks + transport.count(("push", False))
       and transport.count(("push", True)) == (q.TRIES * asks if pending else 0),
       "  each ask pays for its view, every CAS fetch/push and pending outbox (pending=%s)" % pending)
    # A push fetches the hosts copy only while its archive holds a key the cached copy lacks (Fleet.push): every
    # such fetch is inside the simulated budget above, and a claim over a known archive moves no hosts ref.
    ok(transport.count(("copy", False)) <= transport.count(("push", False))
       and transport.count(("copy", True)) <= transport.count(("push", True)),
       "  work publication fetches the hosts copy at most once a push, inside the budget (pending=%s)" % pending)
    if losses < q.START_LOST_MAX:
        ok(rc == 0 and spent > (5490 if down_first else 900 if losses == 5 else 120) and launch.call_count == 1
           and len(seen) == losses * q.TRIES + 1 and len(calls) == 1,
           "  slow mine grant reaches queued-finish's launcher after %d s (pending=%s; unanswered=%s; %s)"
           % (spent, pending, down_first, buf.getvalue().strip()))
    else:
        ok(rc == 0 and spent > 900 and not launch.called and len(calls) == 2
           and "--contended" in calls[-1][0] and "queue-contended" in calls[-1][0]
           and calls[-1][1] == af.QUEUE_S and current["state"] == "queued"
           and current["attempts"] == e["attempts"] - 1,
           "  exhausted mine refunds the attempt after %d s (pending=%s; %s)"
           % (spent, pending, buf.getvalue().strip()))

print("  the contention budget still bounds accumulated pauses, excluding slow asks")
reset()
qid, label = claimed_here("pause-budget")
clock = Clock()
git, seen = home_answers(prc, out, err, 99)
with patch.object(q.Fleet, "git", slow_git), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", return_value=1.0):
    rc, said = run(["mine", qid, "--label", label] + CTX,
                   env={"DISPATCH_QUEUE_START_PAUSE": "8", "DISPATCH_QUEUE_START_CONTEND_S": "16"})
ok(rc == 4 and len(seen) == 3 * q.TRIES and said.startswith(q.CONTENDED)
   and "asked 3 times in %d s" % (clock.value - 1000) in said,
   "three slow asks, two 8 s pauses, then refused without another pause (%s)" % said.strip())

print("  start-flush-contended: a replay's lost lease does not turn a failed start read into contention")
for off in (False, True):
    reset()
    qid, label = claimed_here("flush-down")

    def replay_lost(store):
        store.contended = True
        return []

    def unread_view(self):
        if off:
            return {}, "test: home unavailable after replay"
        raise q.Unreachable("test: home unavailable after replay")

    with patch.object(q, "flush", replay_lost), patch.object(q.Fleet, "view", unread_view):
        rc, said = run(["started", qid, "--label", label, "--session", "sess-flush-down", "--no-retry-down"] + CTX)
    ok(rc == 4 and not events("start-retry") and q._START_TALLY["asks"] == 1
       and q._START_TALLY["lost"] == 0 and q._START_TALLY["down"] == 1 and q.CONTENDED not in said
       and "asked once in " in said,
       "failed view (offline=%s): no retry, unconfirmed with count and seconds (%s)" % (off, said.strip()))

print("  a retry never grants a claim that moved meanwhile")
reset()
qid, label = claimed_here("m")
def peer_takes():
    q.Fleet(URL).do([{"op": "set", "key": "repo--m", "fields": {"claimed_by": "buildbox", "running_on": "buildbox"}}],
                    "test: claimed elsewhere", defer=False)
prc, _, out, err = SHAPES["a stale-info reject"]
git, seen = home_answers(prc, out, err, q.TRIES, before=peer_takes)
with patch.object(q.Fleet, "git", git):
    rc, said = run(["mine", qid, "--label", label] + CTX)
ok(rc == 3 and "claimed by buildbox" in said, "the second ask reads the peer's claim and says no (%s %s)" % (rc, said.strip()))
cli("refused", qid, "--label", label, "--why", "x", "--start-held", *CTX)
ok((entry("m") or {}).get("claimed_by") == "buildbox", "  and a hand-back by the old job moves nothing (its condition fails)")

print("  the home's own refusal of this host is not asked again")
reset()
qid, label = claimed_here("r")
git, seen = home_answers(1, "!\t%s:refs/regatta/queue\t[remote rejected] (pre-receive hook declined)\nDone\n" % SHA_,
                         "error: failed to push some refs", 99)
with patch.object(q.Fleet, "git", git):
    rc, said = run(["mine", qid, "--label", label] + CTX)
ok(rc == 4 and len(seen) == 1 and not events("start-retry"), "one push, no retry, exit 4 (%s, %d pushes)" % (rc, len(seen)))

print("  the start fence's `mine --no-retry-down`: a push that timed out is not asked again under the lock")
reset()
qid, label = claimed_here("t")
git, seen = home_answers(124, "", "timed out after 60 s", 99)
with patch.object(q.Fleet, "git", git):
    rc, said = run(["mine", qid, "--label", label, "--no-retry-down"] + CTX)
ok(rc == 4 and len(seen) == 1 and not events("start-retry"), "one push, no retry, exit 4 (%s, %d pushes)" % (rc, len(seen)))
reset()
qid, label = claimed_here("v")
prc, _, out, err = SHAPES["an unpublished start permission"]
git, seen = home_answers(prc, out, err, 99)
with patch.object(q.Fleet, "git", git):
    rc, said = run(["mine", qid, "--label", label, "--no-retry-down"] + CTX)
ok(rc == 4 and len(seen) == 1 and not events("start-retry"),
   "  nor a 502, no lost lease in it: one push, exit 4 (%s, %d pushes)" % (rc, len(seen)))
reset()
qid, label = claimed_here("u")
prc, _, out, err = SHAPES["a stale-info reject"]
git, seen = home_answers(prc, out, err, q.TRIES)
with patch.object(q.Fleet, "git", git):
    rc, said = run(["mine", qid, "--label", label, "--no-retry-down"] + CTX)
ok(rc == 0 and len(seen) == q.TRIES + 1 and len(events("start-retry")) == 1,
   "  while a lost lease is still asked once more (%s, %d pushes)" % (rc, len(seen)))

print("  a `started` word that landed but read as down: the retry finds it and says set")
reset()
qid, label = claimed_here("l")
seen = []
def landed_then_down(self, *args, **kw):
    if queue_push(args) and not seen:
        seen.append(args)
        real_git(self, *args, **kw)
        return subprocess.CompletedProcess(args, 128, "", "fatal: the remote end hung up unexpectedly")
    return real_git(self, *args, **kw)
with patch.object(q.Fleet, "git", landed_then_down):
    rc, said = run(["started", qid, "--label", label, "--session", "sess-l"] + CTX)
e = entry("l") or {}
ok(rc == 0 and e.get("state") == "running" and e.get("session") == "sess-l",
   "exit 0, running under its session (%s %s)" % (rc, said.strip()))

print("  two claims in the same wall-clock second get distinct digit-only job labels")
reset()
with patch.object(q, "now", return_value=1795848500):
    rc1, _ = run(["enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-25-s", "--claim", *CTX])
    e1 = entry("s") or {}
    label1 = e1.get("job") or ""
    rc2, _ = run(["refused", "fleet:repo--s", "--label", label1, "--why", "same-second test", "--start-held", *CTX])
    rc3, _ = run(["claim", *CTX])
e2 = entry("s") or {}
label2 = e2.get("job") or ""
ok(rc1 == 0 and rc2 == 0 and rc3 == 0 and e2.get("state") == "claimed" and label1 and label2
   and label2 != label1 and label2.rsplit(".q", 1)[-1].isdigit(),
   "new claim within the same second holds a distinct digit-only label (%s vs %s)" % (label2, label1))

print("  queue-claim-lease-guess: a claim's job carries the lease its own round minted, though the read after it is torn")
reset()
# a ledger entry needs every live host's row at LEDGER_PROTOCOL (ledger_ready): the case puts its own, never leaning on
# a row an earlier case's detached sampler may or may not have left (green on a Mac, red on the Linux runner)
row = own(T / "lease-guess-host.json")
row.write_text(json.dumps({"host": "laptop", "protocol": q.LEDGER_PROTOCOL, "at": int(time.time()), "load": {}, "mem": {},
                           "limits": {}, "headroom": {"room": True}, "slots": {"busy": 0, "cap": 3}, "runs": []}),
               encoding="utf-8")
rc, out, err = cli("hosts", "put", "--file", str(row), "--refresh", *CTX)
ok(rc == 0, "  this host's row put at the ledger's protocol (%s %s)" % (rc, (err or out).strip()[-160:]))
q._LEDGER.clear()
rc, out, err = cli("enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-25-g", *CTX)
e0 = entry("g") or {}
ok(rc == 0 and e0.get("state") == "queued" and q.ledger(e0), "  a ledger entry put, queued (%s %s)" % (rc, e0.get("state")))
real_do, real_view, landed = q.Fleet.do, q.Fleet.view, []
def do(self, ops, why, defer=True):
    r = real_do(self, ops, why, defer)
    if any(op.get("op") == "claim" for op in ops) and r and r[0] == "claimed":
        landed.append(True)
    return r
def view(self, *a, **kw):
    if landed:
        raise q.Torn("the tree of x does not list (test)")   # the post-claim read the old guess fell back on
    return real_view(self, *a, **kw)
# the key's high-water number above the entry's own (another claim of the key seen in the moves log): the claim mints
# max(lease_n, hw, seed_n) + 1, which `lease_n + 1` misses
with patch.object(q.Fleet, "do", do), patch.object(q.Fleet, "view", view), \
        patch.object(q, "ledger_lease", lambda cur, op: 41):
    rc, said = run(["claim"] + CTX)
e = entry("g") or {}
plists = [p for d in (q.run_jobs(), q.agents()) if d.is_dir() for p in d.glob("*.plist")]
env = {}
for pl in plists:
    try:
        env = plistlib.loads(pl.read_bytes()).get("EnvironmentVariables") or {}
    except Exception:   # noqa: BLE001 — a plist that does not read fails the case below
        continue
    if env.get("DISPATCH_QUEUE_LEASE"):
        break
ok(landed and e.get("state") == "claimed" and e.get("lease_n") == 42
   and env.get("DISPATCH_QUEUE_LEASE") == "fleet:repo--g 42",
   "  the claim minted 42 and its job names 42, never the guessed %d (lease_n=%s env=%s; %s)"
   % (int(e0.get("lease_n") or 0) + 1, e.get("lease_n"), env.get("DISPATCH_QUEUE_LEASE"), said.strip()[-160:]))

# the landing review (2026-12-15): each ask is judged by its own write. A store's `contended` is the last do()'s, and an
# ask that fails at its view runs no do(): a home gone down after one lost round is no lost lease, never `contended:`,
# and never retried under --no-retry-down. The home's own no (write_refused, which Hosts.start_permission now records
# as Fleet.do does) is never contention either, even after a lost ask or on a ref-lock line PUSH_LOST would match.
class Store:
    contended = False
    write_refused = None


lost_x = q.Unreachable(SHAPES["a stale-info reject"][2])
down_x = q.Unreachable("fatal: unable to access '%s': Could not resolve host: github.com" % HOME_URL)
lock_refused = q.Unreachable("start permission was not published: ! refs/regatta/queue [remote rejected] (cannot lock ref "
                             "'refs/regatta/queue': Unable to create '/srv/queue.git/refs/regatta/queue.lock': Permission denied)")
with patch.object(q.time, "sleep", lambda _s: None), patch.dict(os.environ, {"DISPATCH_QUEUE_START_PAUSE": "0"}):
    s = Store()
    q.start_ask(first=True)
    s.contended = True
    first = q.start_retry(s, lost_x, "started", "fleet:repo--sr", down=False)
    q.start_ask()
    again = q.start_retry(s, down_x, "started", "fleet:repo--sr", down=False)
    line = q.start_unanswered(down_x, "queue fleet:repo--sr: unconfirmed — ")
    ok(first and not again and q._START_TALLY["asks"] == 2 and q._START_TALLY["down"] == 1,
       "a lost round, then a home that stops answering under --no-retry-down: retried once, never again (tally %s)"
       % q._START_TALLY)
    ok(not line.startswith(q.CONTENDED) and line.startswith("queue fleet:repo--sr: unconfirmed"),
       "  said unconfirmed, never `contended:` (%s)" % line[:120])

    s = Store()
    q.start_ask(first=True)
    first = q.start_retry(s, lost_x, "mine", "fleet:repo--sr")
    q.start_ask()
    s.write_refused = "pre-receive hook declined"
    again = q.start_retry(s, q.Unreachable("! x [remote rejected] (pre-receive hook declined)"), "mine", "fleet:repo--sr")
    line = q.start_unanswered(q.Unreachable("! x [remote rejected] (pre-receive hook declined)"))
    ok(first and not again and not line.startswith(q.CONTENDED) and line.startswith("unreadable: "),
       "a lost ask, then the home refuses this host's write: not retried, said unreadable, never `contended:` (%s)"
       % line[:120])

    s = Store()
    s.write_refused = "cannot lock ref"
    q.start_ask(first=True)
    again = q.start_retry(s, lock_refused, "mine", "fleet:repo--sr")
    line = q.start_unanswered(lock_refused)
    ok(not again and q._START_TALLY["lost"] == 0 and not line.startswith(q.CONTENDED),
       "a start permission the home refused (a ref lock it may not take): never asked again as a lost lease (%s)"
       % line[:120])
src = Path(QB).read_text()
perm = src[src.index("    def start_permission(self, host):"):src.index("    def put(self, host, row, refresh=False):")]
ok('if st == "refused":\n' in perm and "self.write_refused = last" in perm,
   "  Hosts.start_permission records the home's no as write_refused, as Fleet.do does")

print("queue-start-first: a start that lost once wins because the other host's sweep held")


def queued(topic):
    """A queued entry a background write stamps, put by this host with no claim."""
    rc, out, err = cli("enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-25-" + topic, *CTX)
    assert rc == 0 and (entry(topic) or {}).get("state") == "queued", (rc, out, err)
    return "repo--" + topic


def stamp(key, at, actor="sweep"):
    return {"op": "set", "key": key, "fields": {"by_seen": at}, "actor": actor}


def background(at=None, host="buildbox", key="repo--bg", actor="sweep", store=None):
    """One sweep write of HOST's, as _sweep makes it: (True when it was held in the outbox, the store)."""
    env = {"DISPATCH_HOST": host}
    if at is not None:
        env["DISPATCH_QUEUE_NOW"] = str(at)
    with patch.dict(os.environ, env):
        st = store or q.Fleet(URL)
        had = len(st.ob_files())
        st.do([stamp(key, q.now(), actor)], "sweep by %s" % host, give_way=True)
        return len(st.ob_files()) > had, st


def waiting(at, host="laptop", store=None):
    """HOST's start says it waits at AT, and dies: nothing clears the signal."""
    with patch.dict(os.environ, {"DISPATCH_HOST": host, "DISPATCH_QUEUE_NOW": str(at)}):
        st = store or q.Fleet(URL)
        st.fetch()
        st.say_waiting()
    q._SAID.clear()


prc, _, out, err = SHAPES["a stale-info reject"]
for word in ("mine", "started"):
    reset()
    qid, label = claimed_here("first")
    queued("bg")
    inside, held, asked = [], [], []

    def raced(self, *args, **kw):
        """Before each push of the start's, buildbox's sweep writes: a real write, which takes the lease."""
        if queue_push(args) and not inside:
            asked.append(args)
            inside.append(1)
            try:
                held.append(background()[0])
            finally:
                inside.pop()
        return real_git(self, *args, **kw)

    with patch.object(q.Fleet, "git", raced):
        rc, said = run([word, qid, "--label", label] + (["--session", "sess-f"] if word == "started" else []) + CTX)
    ok(rc == 0 and len(asked) == q.TRIES + 1 and held == [False] * q.TRIES + [True]
       and (entry("first") or {}).get("state") == ("claimed" if word == "mine" else "running"),
       "%s: one ask lost to the sweep's writes, the next wins as the sweep holds (%s; %d pushes; held %s; %s)"
       % (word, rc, len(asked), held, said.strip()[-160:]))
    ev = events("write-held")
    ok(len(ev) == 1 and ev[0].get("for") == ["laptop"] and ev[0].get("why") == "sweep by buildbox",
       "  queue.jsonl says the write held, and for whom (%s)" % ev)
    ok(not signals() and len(q.outbox_files()) == 1,
       "  the start cleared its signal as it won, and the sweep's op waits in the outbox (%s)" % signals())
    with patch.dict(os.environ, {"DISPATCH_HOST": "buildbox"}):
        q.flush(q.Fleet(URL), give_way=True)
    ok(not q.outbox_files() and (entry("bg") or {}).get("by_seen"), "  whose replay writes it once nobody waits")

print("  a start that gives up clears its signal too, and leaves a sibling's newer one")
reset()
qid, label = claimed_here("gives-up")
git, seen = home_answers(prc, out, err, 99)
asked_of = []


def watched(self, *args, **kw):
    if args and args[0] == "push" and not queue_push(args):
        asked_of.append(args)
    return git(self, *args, **kw)


with patch.object(q.Fleet, "git", watched), patch.object(q.time, "sleep", lambda _s: None):
    rc, said = run(["mine", qid, "--label", label] + CTX)
ok(rc == 4 and said.startswith(q.CONTENDED) and len(asked_of) == q.START_LOST_MAX and not signals(),
   "a signal after each lost ask but the last, then cleared (%s; %d signal pushes; %s)" % (rc, len(asked_of), signals()))
first = q.Fleet(URL)
first.fetch()
first.say_waiting()
mine = dict(q._SAID)
q._SAID.clear()
first.say_waiting()
newer = signals()
q._SAID.clear(); q._SAID.update(mine)
q.waiting_clear()
ok(newer and signals() == newer, "a start's clearing takes its own signal alone (%s)" % signals())

t0 = int(time.time())
print("  a signal counts for %d s: a dead start's ages out" % q.WAITING_TTL)
reset()
queued("bg")
waiting(t0)
ok(background(at=t0 + q.WAITING_TTL)[0], "held at %d s" % q.WAITING_TTL)
ok(not background(at=t0 + q.WAITING_TTL + 1)[0] and signals(), "written one second later, the dead signal still there")

print("  a host holds its background writes %d s in a row at most, whatever the signals say" % q.GIVE_WAY_MAX)
reset()
queued("bg")
got = []
for after in (0, 200, q.GIVE_WAY_MAX - 1, q.GIVE_WAY_MAX):
    waiting(t0 + after)
    got.append(background(at=t0 + after)[0])
ok(got == [True, True, True, False], "held, held, held, then written under a fresh signal (%s)" % got)
ok(not background(at=t0 + q.GIVE_WAY_MAX)[0], "  and so is the rest of that pass")
q._PAST_BOUND.clear()
waiting(t0 + q.GIVE_WAY_MAX + 60)
ok(not background(at=t0 + q.GIVE_WAY_MAX + 60)[0], "  and a later pass, while the held ops still wait")
q._PAST_BOUND.clear()
with patch.dict(os.environ, {"DISPATCH_HOST": "buildbox"}):
    q.flush(q.Fleet(URL))
waiting(t0 + q.GIVE_WAY_MAX + 120)
ok(background(at=t0 + q.GIVE_WAY_MAX + 120)[0], "  once they are written, a new row may hold")
reset()
queued("bg")
waiting(t0)
a = background(at=t0)[0]
with patch.dict(os.environ, {"DISPATCH_HOST": "buildbox"}):
    q.flush(q.Fleet(URL))
waiting(t0 + 600)
ok(a and background(at=t0 + 600)[0], "held ops that another road wrote end their row: ten minutes on, a new one holds")
q._PAST_BOUND.clear()
reset()
queued("bg")
waiting(t0)
a = background(at=t0)[0]
for x in signals():
    subprocess.run(QGIT + ["update-ref", "-d", x], capture_output=True)
b = background(at=t0 + 10)[0]
waiting(t0 + q.GIVE_WAY_MAX)
c = background(at=t0 + q.GIVE_WAY_MAX)[0]
ok((a, b, c) == (True, False, True), "a write with no start waiting ends the row (%s)" % ((a, b, c),))

print("  a run's word, a person's, a claim and a park never hold; a start's own replay neither")
reset()
queued("bg")
waiting(t0)
for actor in ("session", "person", "tick"):
    ok(not background(at=t0, actor=actor)[0], "a %s's write goes through" % actor)
asked_signals = []


def reads(self, *args, **kw):
    if args and args[0] == "fetch" and any(q.WAITING_REF in str(x) for x in args):
        asked_signals.append(args)
    return real_git(self, *args, **kw)


with patch.object(q.Fleet, "git", reads), patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(t0)}):
    for op in ("claim", "finish-result", q.REDRIVE, "set"):
        q.Fleet(URL).do([{"op": op, "key": "repo--none", "cond": {"id": "none"}, "actor": "sweep"}], "w", give_way=True)
ok(len(asked_signals) == 1, "nor do the sweep's claim, finish result or redrive read a signal (%d read)" % len(asked_signals))
ok(q.parks([{}], [(True, q.PARKED)]) and q.parks([{"fields": {"state": q.PARKED}}], [(True, "set")])
   and not q.parks([{}, {"fields": {"state": q.PARKED}}], [(True, "queued"), (False, "moved")]),
   "a batch that parks an entry is told from one that does not")
q.outbox_add(stamp("repo--bg", t0))
with patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(t0)}):
    got = q.flush(q.Fleet(URL), give_way=True)
    ok(got == [] and len(q.outbox_files()) == 1, "a background replay stays for the next pass (%s)" % got)
    q.flush(q.Fleet(URL))
    ok(not q.outbox_files(), "  the replay a start makes before its own word goes through")
    q.outbox_add(stamp("repo--bg", t0 + 1))
    q.outbox_add(stamp("repo--bg", t0 + 2, "session"))
    q.flush(q.Fleet(URL), give_way=True)
    ok(not q.outbox_files() and (entry("bg") or {}).get("by_seen") == t0 + 2,
       "  and so does a background replay holding a run's word")

print("  the replay before a claim gives way too; a probe's verdict never does, kept or new")
reset()
queued("bg")
q.outbox_add(stamp("repo--bg", t0))
waiting(t0)
with patch.object(q, "claim", lambda ctx: []), patch.object(q, "poll_tend", lambda *a, **k: None):
    rc, said = run(["claim", *CTX], at=t0, env={"DISPATCH_HOST": "buildbox"})
ok(rc == 0 and len(q.outbox_files()) == 1 and [x.get("why") for x in events("write-held")] == ["outbox of buildbox"],
   "claim's replay left the sweep's op for the next pass (%s; %s)" % (rc, events("write-held")))
reset()
queued("bg")
asked_way, real_do = [], q.Fleet.do


def told(self, ops, why, defer=True, **kw):
    if ops[0].get("op") == "canary":
        asked_way.append(kw.get("give_way", False))
        raise q.Unreachable("test: not written")
    return real_do(self, ops, why, defer, **kw)


verdict = {"op": "canary", "at": t0, "ok": True, "why": "w", "breaker_host": "buildbox", "breaker_kind": "build:claude"}
q.outbox_add(dict(verdict))
with patch.object(q.Fleet, "do", told), patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(t0)}):
    q.flush_canaries(q.Fleet(URL))
    q.canary_write(q.Fleet(URL), dict(verdict), "w")
ok(asked_way == [False, False], "neither the replay nor the probe's write asks to give way (%s)" % asked_way)

print("  the sweep's own verb gives way: its replay and its own batch")
reset()
rc, said, errs = cli("enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-25-mine", "--pin", "laptop", "--why", "x",
                     *CTX, at=t0)
assert rc == 0 and (entry("mine") or {}).get("state") == "queued", (rc, said, errs)
q.outbox_add(stamp("repo--mine", t0))
waiting(t0)
rc, said, errs = cli("sweep", *CTX, host="buildbox", at=t0)
ev = events("write-held")
ok(rc == 0 and [x.get("why") for x in ev] == ["outbox of buildbox", "outbox of buildbox", "sweep by buildbox"]   # the replay again before the batch
   and all(x.get("for") == ["laptop"] for x in ev) and not (entry("mine") or {}).get("inelig_buildbox")
   and any(o.get("fields", {}).get("inelig_buildbox") for o in q.outbox_ops()),
   "both held for laptop's start, the batch's word on the entry in the outbox (%s; %s; %s)" % (rc, ev, errs.strip()[-200:]))
rc, said, errs = cli("sweep", *CTX, host="buildbox", at=t0 + q.WAITING_TTL + 1)
ok(rc == 0 and not q.outbox_files() and (entry("mine") or {}).get("inelig_buildbox"),
   "  and the next pass writes them (%s; %s)" % (rc, errs.strip()[-200:]))

print("  a start that ends between a pass's replay and its batch: the held ops still land first")
reset()
rc, said, errs = cli("enqueue", "--repo", REPO, "--branch", "claude/laptop/2026-11-25-mine", "--pin", "laptop", "--why", "x",
                     *CTX, at=t0)
assert rc == 0 and (entry("mine") or {}).get("state") == "queued", (rc, said, errs)
waiting(t0)
rc, said, errs = cli("sweep", *CTX, host="buildbox", at=t0)
assert rc == 0 and q.outbox_files(), (rc, said, errs)
waiting(t0 + 10)
ended = []


def start_ends(self, ops, why, defer=True, **kw):
    try:
        return real_do(self, ops, why, defer, **kw)
    finally:
        if why == "outbox of buildbox" and not ended:   # the pass's first replay was held; now the start ends
            ended.append(1)
            for x in signals():
                subprocess.run(QGIT + ["update-ref", "-d", x], capture_output=True)


with patch.object(q.Fleet, "do", start_ends), patch.object(q, "claim", lambda ctx: []), \
        patch.object(q, "poll_tend", lambda *a, **k: None), patch.object(q, "sample_soon", lambda *a, **k: None):
    rc, said = run(["sweep", *CTX], at=t0 + 10, env={"DISPATCH_HOST": "buildbox"})
ok(rc == 0 and ended and not q.outbox_files() and (entry("mine") or {}).get("inelig_buildbox") == t0 + 10,
   "the newer pass's stamp stands, nothing left to replay over it (%s; %s; %s)"
   % (rc, len(q.outbox_files()), (entry("mine") or {}).get("inelig_buildbox")))

print("  a signal that does not read, fetch or write leaves things as they were")
reset()
queued("bg")
empty = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input="", capture_output=True, text=True).stdout.strip()
tree = subprocess.run(QGIT + ["mktree"], input="", capture_output=True, text=True).stdout.strip()
torn = subprocess.run(QGIT + ["-c", "user.name=t", "-c", "user.email=t", "commit-tree", tree, "-m", "waiting soon"],
                      capture_output=True, text=True).stdout.strip()
for name, sha in (("blob", empty), ("torn", torn)):
    subprocess.run(QGIT + ["update-ref", "%s/%s" % (q.WAITING_REF, name), sha], check=True)
ok(not background()[0], "a signal that is no `waiting <time>` commit holds nothing")
odd = subprocess.run(QGIT + ["-c", "user.name=t", "-c", "user.email=t", "commit-tree", tree], input=b"waiting \xe9\n",
                     capture_output=True).stdout.decode().strip()
subprocess.run(QGIT + ["update-ref", "%s/odd" % q.WAITING_REF, odd], check=True)
ok(not background()[0], "nor does one whose words are no UTF-8, and the write does not raise")
waiting(t0)


def no_signals(self, *args, **kw):
    if args and args[0] == "fetch" and any(q.WAITING_REF in str(x) for x in args):
        return subprocess.CompletedProcess(args, 128, "", "fatal: bad object refs/regatta/waiting/x")
    return real_git(self, *args, **kw)


with patch.object(q.Fleet, "git", no_signals):
    ok(not background(at=t0)[0], "a fetch the signals break is asked again without them, and the write goes through")
stray = q.Fleet(URL).clone / q.WAITING_REF / "stray"
stray.parent.mkdir(parents=True, exist_ok=True)
stray.write_text("1" * 40 + "\n")
ok(background(at=t0)[0] and not stray.exists(), "a broken local copy is removed before any fetch reads it")
reset()
qid, label = claimed_here("unsaid")
git, seen = home_answers(prc, out, err, q.TRIES)


def unsaid(self, *args, **kw):
    if args and args[0] == "push" and not queue_push(args):
        return subprocess.CompletedProcess(args, 1, "", "remote: denied")
    return git(self, *args, **kw)


with patch.object(q.Fleet, "git", unsaid):
    rc, said = run(["mine", qid, "--label", label] + CTX)
ok(rc == 0 and len(seen) == q.TRIES + 1 and events("waiting-unsaid") and not signals(),
   "a signal the home refuses: the start asks again as before and wins (%s %s)" % (rc, said.strip()[-120:]))

print("  a confidential scope's queue: the signal names no job, and holds that store's writes alone")
reset()
queued("bg")
scope_home = own(T / "scope-waiting.git")
if scope_home.exists():
    shutil.rmtree(scope_home)
subprocess.run(["git", "init", "-q", "--bare", str(scope_home)], check=True)
sc = q.Scope("qz-sealed", str(scope_home))
sc.do([{"op": "put", "key": "repo--bg", "entry": entry("bg")}], "test: the scope's entry", defer=False)
waiting(t0, store=sc)
r = subprocess.run(["git", "--git-dir=%s" % scope_home, "for-each-ref", "--format=%(refname)%0a%(contents)", q.WAITING_REF],
                   capture_output=True, text=True).stdout
ok(q.re.fullmatch(r"refs/regatta/waiting/laptop\nwaiting %d\n\nwrite [0-9a-f]{32}\n+" % t0, r),
   "its ref is the host's and its words a time and a nonce (%r)" % r)
ok(background(at=t0, store=sc)[0] and not background(at=t0)[0],
   "the scope's background write gives way, the fleet's (no signal there) does not")

print("  a second signal that does not land, and git output that does not decode")
reset()
st = q.Fleet(URL)
st.fetch()
st.say_waiting()


def timed_out(self, *args, **kw):
    if args and args[0] == "push" and any(str(a).startswith("+") for a in args):
        return subprocess.CompletedProcess(args, 124, "", "timed out after 15 s")
    return real_git(self, *args, **kw)


with patch.object(q.Fleet, "git", timed_out):
    st.say_waiting()
q.waiting_clear()
ok(not signals(), "the clearing takes the earlier signal the ref still holds (%s)" % signals())


def garbled(self, *args, **kw):
    if args and args[0] == "push" and not queue_push(args):
        raise UnicodeDecodeError("utf-8", b"\xe9", 0, 1, "invalid continuation byte")
    return real_git(self, *args, **kw)


reset()
st = q.Fleet(URL)
st.fetch()
with patch.object(q.Fleet, "git", garbled):
    st.say_waiting()
    q.waiting_clear()
ok(len(events("waiting-unsaid")) == 2, "neither the signal nor its clearing raises (%s)" % events("waiting-unsaid"))

reset()
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

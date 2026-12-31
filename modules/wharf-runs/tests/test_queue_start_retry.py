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
import errno
import fcntl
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
from typing import Any, Optional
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
    for p in (q.qdir(), QL, q.logdir() / "run-seed-runs", T / "laptop-home"):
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


def cli(*args, host="laptop", at=None, home=None):
    env = dict(ENV, DISPATCH_HOST=host)
    if at is not None:
        env["DISPATCH_QUEUE_NOW"] = str(at)
    if home is not None:
        env["HOME"] = str(home)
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
        if (calls and calls[-1][0][0] == "mine" and args and args[0] in ("fetch", "push")
                and any(q.WAITING_REF in str(a) for a in args) and not any(q.REF in str(a) for a in args)):
            clock.sleep(10)   # the waiting signal, its reading and its clearing, within their own bound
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


def waiting(at, host="laptop", store=None, since=None):
    """HOST's start says it waits at AT, and dies: nothing clears the signal."""
    with patch.dict(os.environ, {"DISPATCH_HOST": host, "DISPATCH_QUEUE_NOW": str(at)}):
        st = store or q.Fleet(URL)
        st.fetch()
        st.say_waiting(since=since)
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
print("queue-starts-take-turns: waiting starts hold for longer-waiting hosts, longest wait first")


class TurnClock(Clock):
    """Clock whose wall time advances with sleep() so q.now() and time.monotonic() stay in lockstep."""
    def __init__(self, start):
        super().__init__()
        self.value = float(start)

    def time(self):
        return self.value


for word in ("mine", "started"):
    reset()
    t0 = int(time.time())
    qid_a, label_a = claimed_here("turn-a", at=t0)
    rc, out_b, err_b = cli("enqueue", "--repo", REPO, "--branch", "claude/buildbox/2026-11-25-turn-b", "--claim", *CTX,
                           host="buildbox", at=t0)
    e_b = entry("turn-b") or {}
    assert rc == 0 and e_b.get("state") == "claimed", (rc, out_b, err_b, e_b)
    qid_b, label_b = "fleet:repo--turn-b", e_b["job"]

    # First, the earlier starter (laptop at t0) sees buildbox's newer signal (t0+10) and does not hold: it writes first.
    waiting(t0 + 10, host="buildbox", since=t0 + 10)
    clock_a = TurnClock(t0)
    git_a, seen_a = home_answers(prc, out, err, q.TRIES)
    with patch.object(q, "WAITING_HOLD", 10), patch.object(q, "WAITING_POLL", 2), \
            patch.object(q.Fleet, "git", git_a), patch.object(q, "time", clock_a), \
            patch.object(q.random, "uniform", return_value=0.0):
        argv_a = [word, qid_a, "--label", label_a] + (["--session", "sess-ta"] if word == "started" else []) + CTX
        rc_a, said_a = run(argv_a)
    want_a = "claimed" if word == "mine" else "running"
    ok(rc_a == 0 and (entry("turn-a") or {}).get("state") == want_a and not events("start-held"),
       "%s: earlier waiter does not hold for later host (%s; %s)" % (word, rc_a, said_a.strip()))

    # Now buildbox loses at t0+10 while laptop (since=t0) has refreshed its waiting stamp to t0+30 (newer than t0+10!):
    # buildbox holds for laptop by first-lost time, lets laptop write and clear first, then wins its next ask.
    reset()
    t0 = int(time.time())
    qid_a, label_a = claimed_here("turn-a", at=t0)
    rc, out_b, err_b = cli("enqueue", "--repo", REPO, "--branch", "claude/buildbox/2026-11-25-turn-b", "--claim", *CTX,
                           host="buildbox", at=t0)
    e_b = entry("turn-b") or {}
    assert rc == 0 and e_b.get("state") == "claimed", (rc, out_b, err_b, e_b)
    qid_b, label_b = "fleet:repo--turn-b", e_b["job"]
    waiting(t0 + 30, host="laptop", since=t0)
    clock_b = TurnClock(t0 + 10)
    git_b, seen_b = home_answers(prc, out, err, q.TRIES)
    order, sig_reads = [], [0]

    def two_host_git(self, *args, **kw):
        if args and args[0] == "fetch" and any(q.WAITING_REF in str(x) for x in args):
            sig_reads[0] += 1
            if sig_reads[0] == 2:
                # While buildbox holds, laptop wins its ask first (from its own HOME/clone) and clears its signal.
                lrc, lout, lerr = cli(word, qid_a, "--label", label_a,
                                      *(["--session", "sess-la"] if word == "started" else []), *CTX,
                                      host="laptop", at=int(clock_b.value), home=T / "laptop-home")
                assert lrc == 0, (lrc, lout, lerr)
                order.append(("laptop", (entry("turn-a") or {}).get("state"), (entry("turn-b") or {}).get("state")))
                subprocess.run(QGIT + ["update-ref", "-d", q.WAITING_REF + "/laptop"], check=True)
        return git_b(self, *args, **kw)

    with patch.object(q, "WAITING_HOLD", 10), patch.object(q, "WAITING_POLL", 2), \
            patch.object(q.Fleet, "git", two_host_git), patch.object(q, "time", clock_b), \
            patch.object(q.random, "uniform", return_value=0.0):
        argv_b = [word, qid_b, "--label", label_b] + (["--session", "sess-tb"] if word == "started" else []) + CTX
        rc_b, said_b = run(argv_b, env={"DISPATCH_HOST": "buildbox"})
    order.append(("buildbox", (entry("turn-a") or {}).get("state"), (entry("turn-b") or {}).get("state")))
    want_b = "claimed" if word == "mine" else "running"
    held_ev = events("start-held")
    ok(rc_b == 0 and len(seen_b) == q.TRIES + 1 and len(events("start-retry")) == 1
       and len(held_ev) == 1 and held_ev[0].get("for") == "laptop" and held_ev[0].get("seconds") == 2.0
       and order == [("laptop", want_b, "claimed"), ("buildbox", want_b, want_b)],
       "%s: newer waiter holds for refreshed earlier waiter, writes second and wins (%s; order=%s; ev=%s)"
       % (word, rc_b, order, held_ev))

print("  the older signal goes away during the hold: the hold ends at once, not at its bound")
reset()
t0 = int(time.time())
qid, label = claimed_here("gone-early", at=t0)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, q.TRIES)
polls = [0]


def gone_early_git(self, *args, **kw):
    if args and args[0] == "fetch" and any(q.WAITING_REF in str(x) for x in args):
        polls[0] += 1
        if polls[0] == 2:
            subprocess.run(QGIT + ["update-ref", "-d", q.WAITING_REF + "/buildbox"], check=True)
    return git(self, *args, **kw)


with patch.object(q, "WAITING_HOLD", 20), patch.object(q, "WAITING_POLL", 2), \
        patch.object(q.Fleet, "git", gone_early_git), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", side_effect=lambda a, _b: 0.0 if a < 0.5 else 1.0):
    rc, said = run(["mine", qid, "--label", label] + CTX, env={"DISPATCH_QUEUE_START_PAUSE": "2"})
held_ev = events("start-held")
ok(rc == 0 and clock.value - (t0 + 5) == 2.0 and len(held_ev) == 1
   and held_ev[0].get("for") == "buildbox" and held_ev[0].get("seconds") == 2.0,
   "hold ended at once when older signal disappeared with no extra retry pause (%s; elapsed=%.1f; ev=%s)"
   % (rc, clock.value - (t0 + 5), held_ev))

print("  a dead host's signal holds no longer than the bound, and expired signals hold nobody")
reset()
t0 = int(time.time())
qid, label = claimed_here("dead-sig", at=t0)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, 99)
with patch.object(q, "WAITING_HOLD", 5), patch.object(q, "WAITING_POLL", 1), \
        patch.object(q.Fleet, "git", git), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", return_value=0.0):
    rc, said = run(["mine", qid, "--label", label] + CTX)
held_ev = events("start-held")
ok(rc == 4 and len(seen) == q.START_LOST_MAX * q.TRIES and len(events("start-retry")) == q.START_LOST_MAX - 1
   and len(held_ev) == 1 and held_ev[0].get("for") == "buildbox" and held_ev[0].get("seconds") == 5.0
   and clock.value - (t0 + 5) == 5.0,
   "dead signal held once up to bound (5s), spent no START_LOST_MAX (%s; pushes=%d; ev=%s)" % (rc, len(seen), held_ev))
reset()
t0 = int(time.time())
qid, label = claimed_here("ttl-sig", at=t0 + q.WAITING_TTL + 1)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + q.WAITING_TTL + 1)
git, seen = home_answers(prc, out, err, q.TRIES)
with patch.object(q, "WAITING_HOLD", 5), patch.object(q, "WAITING_POLL", 1), \
        patch.object(q.Fleet, "git", git), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", return_value=0.0):
    rc, said = run(["mine", qid, "--label", label] + CTX)
ok(rc == 0 and not events("start-held") and clock.value == t0 + q.WAITING_TTL + 1,
   "signal past WAITING_TTL holds nobody (%s; held=%s)" % (rc, events("start-held")))

print("  a signal in today's form is read, and today's reader still reads the new form")
reset()
t0 = int(time.time())
qid, label = claimed_here("legacy-sig", at=t0 + 5)
waiting(t0, host="buildbox")   # today's form: no `since` line in body
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, q.TRIES)
with patch.object(q, "WAITING_HOLD", 3), patch.object(q, "WAITING_POLL", 1), \
        patch.object(q.Fleet, "git", git), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", return_value=0.0):
    rc, said = run(["mine", qid, "--label", label] + CTX)
held_ev = events("start-held")
ok(rc == 0 and len(held_ev) == 1 and held_ev[0].get("for") == "buildbox" and held_ev[0].get("seconds") == 3.0,
   "today's form without since is read by its waiting time (%s; ev=%s)" % (rc, held_ev))
reset()
queued("bg")
waiting(t0, host="laptop", since=t0 - 20)
subj_out = subprocess.run(QGIT + ["for-each-ref", "--format=%(refname) %(contents:subject)", q.WAITING_REF],
                          capture_output=True, text=True).stdout.splitlines()
ok(len(subj_out) == 1 and q.WAITING_LINE.fullmatch(subj_out[0]) and background(at=t0, host="buildbox")[0],
   "today's WAITING_LINE matches the new signal's subject whole and background writes still give way (%s)" % subj_out)

print("  equal times: exactly one of the two holds")
held_by = {}
for me_h, other_h in (("alpha", "beta"), ("beta", "alpha")):
    reset()
    t0 = int(time.time())
    rc, out_e, err_e = cli("enqueue", "--repo", REPO, "--branch", "claude/%s/2026-11-25-tie" % me_h, "--claim", *CTX,
                           host=me_h, at=t0)
    e_t = entry("tie") or {}
    assert rc == 0 and e_t.get("state") == "claimed", (rc, out_e, err_e, e_t)
    waiting(t0, host=other_h, since=t0)
    clock = TurnClock(t0)
    git, seen = home_answers(prc, out, err, q.TRIES)
    with patch.object(q, "WAITING_HOLD", 3), patch.object(q, "WAITING_POLL", 1), \
            patch.object(q.Fleet, "git", git), patch.object(q, "time", clock), \
            patch.object(q.random, "uniform", return_value=0.0):
        rc_t, _ = run(["mine", "fleet:repo--tie", "--label", e_t["job"]] + CTX, env={"DISPATCH_HOST": me_h})
    assert rc_t == 0
    held_by[me_h] = len(events("start-held"))
ok(held_by == {"alpha": 0, "beta": 1}, "exactly one of two tied hosts holds (%s)" % held_by)

print("  the signals do not read: the start asks as today")
reset()
t0 = int(time.time())
qid, label = claimed_here("unread-init", at=t0 + 5)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, q.TRIES)


def sig_fetch_fail(self, *args, **kw):
    if args and args[0] == "fetch" and any(q.WAITING_REF in str(x) for x in args):
        return subprocess.CompletedProcess(args, 128, "", "fatal: bad object refs/regatta/waiting/x")
    return git(self, *args, **kw)


with patch.object(q, "WAITING_HOLD", 10), patch.object(q, "WAITING_POLL", 2), \
        patch.object(q.Fleet, "git", sig_fetch_fail), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", return_value=0.0):
    rc, _ = run(["mine", qid, "--label", label] + CTX)
    st_clr = q.Fleet(URL)
    st_clr.waiting, st_clr.waiting_since = {"buildbox": t0}, {"buildbox": t0}
    ok(not st_clr.signals_read() and not st_clr.waiting and not st_clr.waiting_since,
       "  failed signals_read clears stale waiting state")
ok(rc == 0 and len(seen) == q.TRIES + 1 and not events("start-held") and clock.value == t0 + 5,
   "failed signal fetch holds nobody and asks as today (%s; ev=%s)" % (rc, events("start-held")))

reset()
t0 = int(time.time())
qid, label = claimed_here("unread-refs", at=t0 + 5)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, q.TRIES)
real_gitb = q.Fleet.gitb


def sig_refs_fail(self, *args, **kw):
    if args and args[0] == "for-each-ref" and q.WAITING_REF in args:
        return subprocess.CompletedProcess(args, 1, b"", b"fatal: corrupt waiting ref")
    return real_gitb(self, *args, **kw)


with patch.object(q, "WAITING_HOLD", 10), patch.object(q, "WAITING_POLL", 2), \
        patch.object(q.Fleet, "git", git), patch.object(q.Fleet, "gitb", sig_refs_fail), \
        patch.object(q, "time", clock), patch.object(q.random, "uniform", return_value=0.0):
    rc, _ = run(["mine", qid, "--label", label] + CTX)
ok(rc == 0 and len(seen) == q.TRIES + 1 and not events("start-held") and clock.value == t0 + 5,
   "failed for-each-ref holds nobody and asks as today (%s; ev=%s)" % (rc, events("start-held")))

reset()
t0 = int(time.time())
qid, label = claimed_here("unread-poll", at=t0 + 5)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, q.TRIES)
polls = [0]


def sig_poll_fail(self, *args, **kw):
    if args and args[0] == "fetch" and any(q.WAITING_REF in str(x) for x in args):
        polls[0] += 1
        if polls[0] == 2:
            return subprocess.CompletedProcess(args, 128, "", "fatal: bad object refs/regatta/waiting/x")
    return git(self, *args, **kw)


with patch.object(q, "WAITING_HOLD", 10), patch.object(q, "WAITING_POLL", 2), \
        patch.object(q.Fleet, "git", sig_poll_fail), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", return_value=0.0):
    rc, _ = run(["mine", qid, "--label", label] + CTX)
held_ev = events("start-held")
ok(rc == 0 and len(held_ev) == 1 and held_ev[0].get("seconds") == 2.0 and clock.value - (t0 + 5) == 2.0,
   "failed poll during hold stops holding at once (%s; ev=%s)" % (rc, held_ev))

print("  a failed poll still waits out the pause the lost ask drew")
reset()
t0 = int(time.time())
qid, label = claimed_here("poll-pause", at=t0 + 5)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, q.TRIES)
polls = [0]
with patch.object(q, "WAITING_HOLD", 10), patch.object(q, "WAITING_POLL", 2), \
        patch.object(q.Fleet, "git", sig_poll_fail), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", side_effect=lambda a, _b: 0.0 if a < 0.5 else 1.0):
    rc, _ = run(["mine", qid, "--label", label] + CTX, env={"DISPATCH_QUEUE_START_PAUSE": "6"})
ok(rc == 0 and [e.get("seconds") for e in events("start-held")] == [2.0] and clock.value - (t0 + 5) == 6.0,
   "a 2 s hold whose poll failed sleeps the other 4 s of its 6 s pause (%s; elapsed=%.1f)" % (rc, clock.value - (t0 + 5)))

print("  a busy clone lock does not carry a hold past its bound, and a held start says its signal again")
reset()
t0 = int(time.time())
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
st = q.Fleet(URL)
with patch.dict(os.environ, ENV), patch.object(q, "WAITING_HOLD", 4), patch.object(q, "WAITING_POLL", 1), \
        patch.object(q, "time", clock):
    q.start_ask(first=True)
    q._START_TALLY["lost_at"] = t0 + 5
    assert st.signals_read() and st.waiting == {"buildbox": t0}, st.waiting
    with st.locked(1):
        owed = q._hold_for_waiters(st, "fleet:repo--busy", "mine", q._START_TALLY, 60.0, 0.0)
    held_ev, said_again = events("start-held"), signals().get(q.WAITING_REF + "/laptop", "")
    q.waiting_clear()
ok(owed == 0.0 and len(held_ev) == 1 and 4.0 <= held_ev[0].get("seconds") <= 4.5,
   "a poll waits for the lock only what is left of the hold (%s)" % held_ev)
ok(said_again.startswith("waiting %d\n" % int(t0 + 5 + held_ev[0]["seconds"])) and "\nsince %d" % (t0 + 5) in said_again,
   "the signal is said again as the hold ends, its first time kept (%r)" % said_again)

print("  a dead host's signal costs a start with real pauses no more than one of its asks")
reset()
t0 = int(time.time())
qid, label = claimed_here("dead-pauses", at=t0)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, 99)
with patch.object(q.Fleet, "git", git), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", side_effect=lambda a, _b: 0.0 if a < 0.5 else 1.0):
    rc, said = run(["mine", qid, "--label", label] + CTX, env={"DISPATCH_QUEUE_START_PAUSE": str(q.START_RETRY_PAUSE)})
held_ev = events("start-held")
ok(rc == 4 and len(seen) >= (q.START_LOST_MAX - 1) * q.TRIES and len(held_ev) == 1
   and held_ev[0].get("seconds") == float(q.WAITING_HOLD) and clock.value - (t0 + 5) <= q.START_CONTEND_S,
   "the real bounds leave a start that held its asks (%s; pushes=%d; ev=%s)" % (rc, len(seen), held_ev))

print("  a last poll the bound cuts short still uses up the dead host's hold: one hold, not one per lost ask")
reset()
t0 = int(time.time())
qid, label = claimed_here("dead-slow-read", at=t0)
waiting(t0, host="buildbox", since=t0)
clock = TurnClock(t0 + 5)
git, seen = home_answers(prc, out, err, 99)
cut = []


def slow_read(self, *args, **kw):
    """A signal read that takes 1.1 s of the clock, and is killed at its timeout when that is shorter."""
    if args and args[0] == "fetch" and any(q.WAITING_REF in str(x) for x in args) and q.REF not in str(args):
        clock.sleep(min(1.1, kw["timeout"]))
        if kw["timeout"] < 1.1:
            cut.append(kw["timeout"])
            return subprocess.CompletedProcess(args, 124, "", "timed out")
    return git(self, *args, **kw)


with patch.object(q.Fleet, "git", slow_read), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", side_effect=lambda a, _b: 0.0 if a < 0.5 else 1.0):
    rc, said = run(["mine", qid, "--label", label] + CTX, env={"DISPATCH_QUEUE_START_PAUSE": str(q.START_RETRY_PAUSE)})
held_ev = events("start-held")
ok(rc == 4 and len(cut) == 1 and len(seen) == q.START_LOST_MAX * q.TRIES
   and [e.get("seconds") for e in held_ev] == [float(q.WAITING_HOLD)],
   "a read cut at the bound: held once, and asked START_LOST_MAX times (%s; pushes=%d; cut=%s; ev=%s)"
   % (rc, len(seen), cut, held_ev))

print("  two starts on one host: neither holds for the other")
reset()
t0 = int(time.time())
qid, label = claimed_here("same-host", at=t0 + 10)
waiting(t0, host="laptop", since=t0)
clock = TurnClock(t0 + 10)
git, seen = home_answers(prc, out, err, q.TRIES)
with patch.object(q, "WAITING_HOLD", 5), patch.object(q, "WAITING_POLL", 1), \
        patch.object(q.Fleet, "git", git), patch.object(q, "time", clock), \
        patch.object(q.random, "uniform", return_value=0.0):
    rc, _ = run(["mine", qid, "--label", label] + CTX)
st_own = q.Fleet(URL)
st_own.waiting = {"laptop": t0 + 20}
st_own.waiting_since = {"laptop": t0}
with patch.object(q, "time", clock):
    own_older = q._older_waiter(st_own, t0 + 10, set())
ok(rc == 0 and not events("start-held") and clock.value == t0 + 10 and not signals() and own_older is None,
   "two starts on one host share one signal and neither holds for its own host (%s; own=%s)" % (rc, own_older))

WORKER_CODE = """\
import fcntl, importlib.machinery, importlib.util, json, os, subprocess, sys, time
from pathlib import Path

mode = sys.argv[1]
if mode == "hold":
    ready_p, lock_p = Path(sys.argv[2]), Path(sys.argv[3])
    lock_p.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_p, "a")
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    tmp = ready_p.with_name(ready_p.name + ".tmp")
    tmp.write_text("locked\\n")
    os.replace(tmp, ready_p)
    time.sleep(600)
    sys.exit(0)

cfg = json.loads(Path(sys.argv[2]).read_text())
for k, v in cfg.get("env", {}).items():
    os.environ[k] = str(v)
_ldr = importlib.machinery.SourceFileLoader("dq_worker", cfg["qb"])
_spec = importlib.util.spec_from_loader(_ldr.name, _ldr)
q = importlib.util.module_from_spec(_spec)
sys.modules[_ldr.name] = q
_ldr.exec_module(q)
q.TURN_HOLD = float(cfg["hold_s"])
q.TURN_POLL = float(cfg["poll_s"])
q.random.uniform = lambda *_a: float(cfg.get("uniform", 0.0))
prc, hout, herr = 1, "!\\t%s:refs/regatta/queue\\t[rejected] (stale info)\\nDone\\n" % ("d" * 40), "error: failed to push some refs"
real_git, real_view, real_do = q.Fleet.git, q.Fleet.view, q.Fleet.do
ask_n, fail_pushes, barrier_done = [0], [0], [False]
max_fail = int(cfg.get("fail_asks", 1)) * q.TRIES


def trace(ev, **extra):
    tf = cfg.get("trace_file")
    if not tf:
        return
    rec = {"name": cfg["name"], "ask": ask_n[0], "event": ev, "t": time.time()}   # one clock for all workers: monotonic() is per process on a Mac's 3.9
    rec.update(extra)
    with open(tf + ".lock", "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        with open(tf, "a") as out:
            out.write(json.dumps(rec) + "\\n")


def wrapped_git(self, *args, **kw):
    if args and args[0] == "push" and not any(q.WAITING_REF in str(a) for a in args):
        if fail_pushes[0] < max_fail:
            if not barrier_done[0] and cfg.get("barrier_dir"):
                barrier_done[0] = True
                bd = Path(cfg["barrier_dir"])
                (bd / cfg["name"]).touch()
                dead = time.monotonic() + 15.0
                while len(list(bd.iterdir())) < int(cfg["barrier_count"]) and time.monotonic() < dead:
                    time.sleep(0.02)
            fail_pushes[0] += 1
            return subprocess.CompletedProcess(args, prc, hout, herr)
        delay = float(cfg.get("ask2_delay", 0.0))
        if delay > 0:
            time.sleep(delay)
    return real_git(self, *args, **kw)


def wrapped_view(self, *args, **kw):
    ask_n[0] += 1
    trace("enter")
    return real_view(self, *args, **kw)


def wrapped_do(self, ops, why, defer=True, **kw):
    try:
        return real_do(self, ops, why, defer=defer)
    finally:
        trace("exit")
        if ask_n[0] == 1 and cfg.get("lost_marker"):
            Path(cfg["lost_marker"]).touch()


q.Fleet.git = wrapped_git
q.Fleet.view = wrapped_view
q.Fleet.do = wrapped_do
q._FRESH.clear(); q._DOWN.clear(); q._SAID.clear(); q._PAST_BOUND.clear()
argv = [cfg["word"], cfg["qid"], "--label", cfg["label"]]
if cfg.get("session"):
    argv += ["--session", cfg["session"]]
argv += cfg["ctx"]
try:
    sys.exit(q.main(argv) or 0)
except SystemExit as x:
    sys.exit(x.code)
"""


def _turn_lock_path() -> Path:
    return q.qdir() / "start-turn.lock"


def _is_turn_lock_free() -> bool:
    """True when start-turn.lock can be taken non-blocking and freed right away."""
    lock_p = _turn_lock_path()
    lock_p.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_p, "a") as lf:
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(lf, fcntl.LOCK_UN)
        return True


def _locked_tickets() -> list:
    """Sorted list of currently flock-held ticket files in start-turns/."""
    d = q.qdir() / "start-turns"
    if not d.is_dir():
        return []
    held = []
    for p in sorted(d.iterdir()):
        if p.name.startswith(".") or not p.is_file():
            continue
        with open(p, "r") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                held.append(p)
    return held


def _wait_tickets(want: int, timeout: float = 15.0) -> list:
    """Poll until at least WANT locked ticket files sit in start-turns/."""
    dead = time.monotonic() + timeout
    while time.monotonic() < dead:
        got = _locked_tickets()
        if len(got) >= want:
            return got
        time.sleep(0.03)
    return _locked_tickets()


def _wait_file(path: Path, timeout: float = 15.0) -> bool:
    """Poll until PATH exists."""
    dead = time.monotonic() + timeout
    while time.monotonic() < dead:
        if path.exists():
            return True
        time.sleep(0.02)
    return path.exists()


def _spawn_worker(worker_py: Path, cfg_name: str, cfg: dict, procs: list) -> subprocess.Popen:
    """Write CFG under T and spawn turn_worker.py running it."""
    cfg_p = own(T / cfg_name)
    cfg_p.write_text(json.dumps(cfg))
    proc = subprocess.Popen([sys.executable, str(worker_py), "run", str(cfg_p)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    procs.append(proc)
    return proc


def _spawn_holder(worker_py: Path, ready_p: Path, lock_p: Path, procs: list) -> subprocess.Popen:
    """Spawn a process holding an exclusive flock on LOCK_P until killed."""
    proc = subprocess.Popen([sys.executable, str(worker_py), "hold", str(ready_p), str(lock_p)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    procs.append(proc)
    return proc


def _reap_procs(procs: list) -> None:
    for proc in procs:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)


def _worker_cfg(name: str, word: str, qid: str, label: str, **extra: Any) -> dict:
    """Build a worker configuration inheriting test_queue_start_retry's ENV."""
    env = dict(ENV)
    env.update(extra.pop("env", {}))
    cfg = {"qb": QB, "name": name, "word": word, "qid": qid, "label": label, "ctx": CTX,
           "hold_s": 30.0, "poll_s": 0.05, "fail_asks": 1, "ask2_delay": 0.0, "env": env}
    cfg.update(extra)
    return cfg


def _read_trace(trace_p: Path) -> list:
    if not trace_p.exists():
        return []
    return [json.loads(line) for line in trace_p.read_text().splitlines() if line.strip()]


def _ask_intervals(rows: list, ask_no: int) -> list:
    """Sorted [(enter_t, exit_t, name)] for ASK_NO from worker trace rows."""
    by_name = {}
    for r in rows:
        if r.get("ask") == ask_no:
            by_name.setdefault(r["name"], {})[r["event"]] = r["t"]
    out_iv = [(v["enter"], v["exit"], n) for n, v in by_name.items() if "enter" in v and "exit" in v]
    return sorted(out_iv)


def _check_first_ask_no_turn(lock_p: Path) -> None:
    """While start-turn.lock is held, a start's first ask still proceeds as today without waiting."""
    lock_p.parent.mkdir(parents=True, exist_ok=True)
    for word in ("mine", "started"):
        reset()
        t0 = int(time.time())
        qid, label = claimed_here("first-" + word, at=t0)
        lock_p.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_p, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            t_s = time.monotonic()
            with patch.object(q, "TURN_HOLD", 30.0):
                argv = [word, qid, "--label", label] + (["--session", "sess-" + word] if word == "started" else []) + CTX
                rc, said = run(argv, at=t0)
            elapsed = time.monotonic() - t_s
        ok(rc == 0 and elapsed < 10.0 and not events("start-turn-wait"),
           "%s: first ask ignores held turn lock and logs no wait (rc=%s elapsed=%.2f said=%s)"
           % (word, rc, elapsed, said.strip()))


def _check_same_host_no_overlap(worker_py: Path) -> None:
    """Case 1: several starts on one host lose Ask 1; later asks never overlap and none loses to neighbours."""
    print("same-host-start-turns: several starts take non-overlapping turns after a lost ask")
    _check_first_ask_no_turn(_turn_lock_path())
    for word in ("mine", "started"):
        reset()
        t0 = int(time.time())
        bdir, trace_p = own(T / ("barrier-" + word)), own(T / ("trace-" + word + ".jsonl"))
        shutil.rmtree(bdir, ignore_errors=True)
        bdir.mkdir(parents=True)
        trace_p.unlink(missing_ok=True)
        own(Path(str(trace_p) + ".lock")).unlink(missing_ok=True)
        procs = []
        lock_p = _turn_lock_path()
        lock_p.parent.mkdir(parents=True, exist_ok=True)
        fh = open(lock_p, "a")   # held until all three queue, or on a busy host they come one by one and none waits
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            items = [claimed_here("ov-%s-%d" % (word, i), at=t0) for i in range(3)]
            for i, (qid, label) in enumerate(items):
                cfg = _worker_cfg("w%d" % i, word, qid, label,
                                  session=("sess-ov-%d" % i) if word == "started" else "",
                                  hold_s=30.0, poll_s=0.05, fail_asks=1, ask2_delay=0.15,
                                  barrier_dir=str(bdir), barrier_count=3, trace_file=str(trace_p))
                _spawn_worker(worker_py, "cfg-ov-%d.json" % i, cfg, procs)
            assert len(_wait_tickets(3, timeout=25.0)) == 3
            fh.close()
            rcs = [p.wait(timeout=30) for p in procs]
        finally:
            fh.close()
            _reap_procs(procs)
        ivs = _ask_intervals(_read_trace(trace_p), 2)
        non_overlap = len(ivs) == 3 and all(ivs[j][1] <= ivs[j + 1][0] for j in range(len(ivs) - 1))
        waits = events("start-turn-wait")
        retries = events("start-retry")
        if word == "mine":
            states_ok = all(int((entry("ov-%s-%d" % (word, i)) or {}).get("seen_at") or 0) >= t0 for i in range(3))
        else:
            states_ok = all((entry("ov-%s-%d" % (word, i)) or {}).get("state") == "running" for i in range(3))
        left_tickets = _locked_tickets()
        ok(rcs == [0, 0, 0] and states_ok and len(retries) == 3 and non_overlap and len(waits) == 3
           and all(isinstance(w.get("seconds"), (int, float)) for w in waits)
           and _is_turn_lock_free() and not left_tickets,
           "%s: 3 retrying starts serialized Ask 2 cleanly (rcs=%s retries=%d ivs=%s waits=%s lock_free=%s)"
           % (word, rcs, len(retries), [(n, round(a, 3), round(b, 3)) for a, b, n in ivs], len(waits), _is_turn_lock_free()))


def _check_same_host_order(worker_py: Path) -> None:
    """Case 2: the start whose first ask was lost earliest gets the turn first."""
    print("  the start that lost earliest gets the turn first (lost_at and same-second lost_ts)")
    for word in ("mine", "started"):
        reset()
        t0 = int(time.time())
        qid2, lbl2 = claimed_here("ord2-" + word, at=t0)
        qid1, lbl1 = claimed_here("ord1-" + word, at=t0)
        trace_p = own(T / ("trace-ord-" + word + ".jsonl"))
        trace_p.unlink(missing_ok=True)
        own(Path(str(trace_p) + ".lock")).unlink(missing_ok=True)
        lock_p, procs = _turn_lock_path(), []
        lock_p.parent.mkdir(parents=True, exist_ok=True)
        fh = open(lock_p, "a")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _spawn_worker(worker_py, "cfg-ord2.json", _worker_cfg(
                "L2", word, qid2, lbl2, session="sess-o2" if word == "started" else "",
                hold_s=30.0, poll_s=0.05, trace_file=str(trace_p), env={"DISPATCH_QUEUE_NOW": str(t0 + 20)}), procs)
            got1 = _wait_tickets(1, timeout=15.0)
            assert len(got1) == 1, got1
            _spawn_worker(worker_py, "cfg-ord1.json", _worker_cfg(
                "L1", word, qid1, lbl1, session="sess-o1" if word == "started" else "",
                hold_s=30.0, poll_s=0.05, trace_file=str(trace_p), env={"DISPATCH_QUEUE_NOW": str(t0 + 10)}), procs)
            got2 = _wait_tickets(2, timeout=15.0)
            assert len(got2) == 2, got2
            fh.close()
            rcs = [p.wait(timeout=25) for p in procs]
        finally:
            fh.close()
            _reap_procs(procs)
        ivs = _ask_intervals(_read_trace(trace_p), 2)
        ok(rcs == [0, 0] and [x[2] for x in ivs] == ["L1", "L2"] and ivs[0][1] <= ivs[1][0],
           "%s: earlier lost_at (L1) ran Ask 2 before queued-first later loser (L2) (rcs=%s ivs=%s)" % (word, rcs, ivs))

    reset()
    t0 = int(time.time())
    qid1, lbl1 = claimed_here("tie1", at=t0)
    qid2, lbl2 = claimed_here("tie2", at=t0)
    trace_p, lm = own(T / "trace-ord-tie.jsonl"), own(T / "ord-tie.lost")
    for fp in (trace_p, Path(str(trace_p) + ".lock"), lm):
        fp.unlink(missing_ok=True)
    lock_p, procs = _turn_lock_path(), []
    lock_p.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_p, "a")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _spawn_worker(worker_py, "cfg-tie1.json", _worker_cfg(
            "L1", "mine", qid1, lbl1, hold_s=30.0, poll_s=0.05, uniform=1.0, lost_marker=str(lm),
            trace_file=str(trace_p), env={"DISPATCH_QUEUE_NOW": str(t0), "DISPATCH_QUEUE_START_PAUSE": "2"}), procs)
        assert _wait_file(lm, timeout=15.0), "L1 did not lose Ask 1 in time"
        _spawn_worker(worker_py, "cfg-tie2.json", _worker_cfg(
            "L2", "mine", qid2, lbl2, hold_s=30.0, poll_s=0.05,
            trace_file=str(trace_p), env={"DISPATCH_QUEUE_NOW": str(t0), "DISPATCH_QUEUE_START_PAUSE": "0"}), procs)
        assert len(_wait_tickets(2, timeout=15.0)) == 2
        fh.close()
        rcs = [p.wait(timeout=25) for p in procs]
    finally:
        fh.close()
        _reap_procs(procs)
    ivs = _ask_intervals(_read_trace(trace_p), 2)
    ok(rcs == [0, 0] and [x[2] for x in ivs] == ["L1", "L2"] and ivs[0][1] <= ivs[1][0],
       "same-second lost_at tie breaks by earlier microsecond lost_ts (rcs=%s ivs=%s)" % (rcs, ivs))


def _check_same_host_killed(worker_py: Path) -> None:
    """Case 3: a killed holder (and a killed earlier ticket holder) frees the turn at once."""
    print("  a process killed while holding the turn frees it for the next start at once")
    for word in ("mine", "started"):
        reset()
        t0 = int(time.time())
        qid, lbl = claimed_here("kill-" + word, at=t0)
        ready_p, lock_p, procs = own(T / ("hold-" + word + ".ready")), _turn_lock_path(), []
        ready_p.unlink(missing_ok=True)
        try:
            holder = _spawn_holder(worker_py, ready_p, lock_p, procs)
            assert _wait_file(ready_p, timeout=10.0), "holder did not lock turn"
            waiter = _spawn_worker(worker_py, "cfg-kill.json", _worker_cfg(
                "w", word, qid, lbl, session="sess-kill" if word == "started" else "",
                hold_s=30.0, poll_s=0.05, env={"DISPATCH_QUEUE_NOW": str(t0)}), procs)
            assert len(_wait_tickets(1, timeout=15.0)) == 1, "waiter never entered turn queue"
            t_kill = time.monotonic()
            holder.kill()
            holder.wait(timeout=10)
            rc = waiter.wait(timeout=15)
            elapsed = time.monotonic() - t_kill
        finally:
            _reap_procs(procs)
        ev = events("start-turn-wait")
        want_state = "claimed" if word == "mine" else "running"
        ok(rc == 0 and elapsed < 10.0 and (entry("kill-" + word) or {}).get("state") == want_state
           and len(ev) == 1 and ev[0].get("key") == qid and ev[0].get("what") == word and ev[0].get("seconds", 99) < 10.0,
           "%s: killed holder freed turn immediately (rc=%s elapsed=%.2fs ev=%s)" % (word, rc, elapsed, ev))

    reset()
    t0 = int(time.time())
    qid, lbl = claimed_here("dead-ticket", at=t0)
    turns_dir = q.qdir() / "start-turns"
    turns_dir.mkdir(parents=True, exist_ok=True)
    dead_ticket = turns_dir / ("%012d.%016d.99999.dead" % (t0 - 10, (t0 - 10) * 1_000_000))
    dead_ready, procs = own(T / "dead-ticket.ready"), []
    dead_ready.unlink(missing_ok=True)
    try:
        dead_holder = _spawn_holder(worker_py, dead_ready, dead_ticket, procs)
        assert _wait_file(dead_ready, timeout=10.0)
        dead_holder.kill()
        dead_holder.wait(timeout=10)
    finally:
        _reap_procs(procs)
    git, seen = home_answers(prc, out, err, q.TRIES)
    t_s = time.monotonic()
    with patch.object(q, "TURN_HOLD", 30.0), patch.object(q, "TURN_POLL", 0.05), patch.object(q.Fleet, "git", git):
        rc, _ = run(["mine", qid, "--label", lbl] + CTX, at=t0)
    elapsed = time.monotonic() - t_s
    ok(rc == 0 and len(seen) == q.TRIES + 1 and elapsed < 10.0 and not events("start-turn-wait")
       and not dead_ticket.exists(),
       "killed earlier waiter ticket is cleaned up at once without waiting (rc=%s elapsed=%.2fs exists=%s)"
       % (rc, elapsed, dead_ticket.exists()))


def _check_same_host_bound() -> None:
    """Case 4: turn held past TURN_HOLD / START_CONTEND_S asks as today and spends none of START_LOST_MAX."""
    print("  a turn held past the bound lets the start ask as today without spending START_LOST_MAX")
    lock_p = _turn_lock_path()
    for word in ("mine", "started"):
        reset()
        t0 = int(time.time())
        qid, lbl = claimed_here("bound-" + word, at=t0)
        lock_p.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_p, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            git, seen = home_answers(prc, out, err, q.TRIES)
            argv = [word, qid, "--label", lbl] + (["--session", "sess-bnd"] if word == "started" else []) + CTX
            with patch.object(q, "TURN_HOLD", 0.25), patch.object(q, "TURN_POLL", 0.04), \
                    patch.object(q.Fleet, "git", git), patch.object(q.random, "uniform", return_value=0.0):
                rc, _ = run(argv, at=t0)
            ev = events("start-turn-wait")
            want = "claimed" if word == "mine" else "running"
            ok(rc == 0 and len(seen) == q.TRIES + 1 and (entry("bound-" + word) or {}).get("state") == want
               and len(ev) == 1 and ev[0].get("key") == qid and ev[0].get("host") == "laptop"
               and ev[0].get("what") == word and 0.15 <= ev[0].get("seconds", -1) <= 2.0,
               "%s: held past TURN_HOLD asked Ask 2 anyway and won (rc=%s ev=%s)" % (word, rc, ev))

        reset()
        qid_m, lbl_m = claimed_here("max-" + word, at=t0)
        lock_p.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_p, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            git_m, seen_m = home_answers(prc, out, err, 99)
            argv_m = [word, qid_m, "--label", lbl_m] + (["--session", "sess-max"] if word == "started" else []) + CTX
            with patch.object(q, "TURN_HOLD", 0.12), patch.object(q, "TURN_POLL", 0.04), \
                    patch.object(q.Fleet, "git", git_m), patch.object(q.random, "uniform", return_value=0.0):
                rc_m, said_m = run(argv_m, at=t0)
        ok(rc_m == 4 and len(seen_m) == q.START_LOST_MAX * q.TRIES and said_m.startswith(q.CONTENDED)
           and len(events("start-turn-wait")) == q.START_LOST_MAX - 1
           and len(events("start-retry")) == q.START_LOST_MAX - 1,
           "%s: repeated turn waits spend none of START_LOST_MAX (rc=%s pushes=%d waits=%d)"
           % (word, rc_m, len(seen_m), len(events("start-turn-wait"))))

        reset()
        qid_c, lbl_c = claimed_here("cap-" + word, at=t0)
        lock_p.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_p, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            git_c, seen_c = home_answers(prc, out, err, 99)
            argv_c = [word, qid_c, "--label", lbl_c] + (["--session", "sess-cap"] if word == "started" else []) + CTX
            t_s = time.monotonic()
            with patch.object(q, "TURN_HOLD", 30.0), patch.object(q, "TURN_POLL", 0.04), \
                    patch.object(q.Fleet, "git", git_c), patch.object(q.random, "uniform", return_value=0.0):
                rc_c, said_c = run(argv_c, at=t0, env={"DISPATCH_QUEUE_START_CONTEND_S": "0.25"})
            elapsed_c = time.monotonic() - t_s
        ok(rc_c == 4 and len(seen_c) == 2 * q.TRIES and elapsed_c < 5.0 and said_c.startswith(q.CONTENDED)
           and len(events("start-turn-wait")) == 1 and len(events("start-retry")) == 1,
           "%s: START_CONTEND_S caps TURN_HOLD and still allows Ask 2 (rc=%s pushes=%d elapsed=%.2fs)"
           % (word, rc_c, len(seen_c), elapsed_c))


def _check_same_host_unopenable() -> None:
    """Case 5: an unopenable or non-contention lock error lets the start ask as today."""
    print("  an unopenable or non-held turn lock lets the start ask as today")
    lock_p, real_flock = _turn_lock_path(), fcntl.flock
    for word in ("mine", "started"):
        argv_base = [word]
        reset()
        t0 = int(time.time())
        qid, lbl = claimed_here("isdir-" + word, at=t0)
        lock_p.parent.mkdir(parents=True, exist_ok=True)
        lock_p.mkdir(exist_ok=True)
        git, seen = home_answers(prc, out, err, q.TRIES)
        try:
            argv = argv_base + [qid, "--label", lbl] + (["--session", "sess-d"] if word == "started" else []) + CTX
            with patch.object(q.Fleet, "git", git):
                rc, _ = run(argv, at=t0)
        finally:
            lock_p.rmdir()
        ok(rc == 0 and len(seen) == q.TRIES + 1 and not events("start-turn-wait"),
           "%s: directory at start-turn.lock falls back to asking (rc=%s ev=%s)" % (word, rc, events("start-turn-wait")))

        if os.geteuid() != 0:
            reset()
            qid_p, lbl_p = claimed_here("perm-" + word, at=t0)
            lock_p.parent.mkdir(parents=True, exist_ok=True)
            lock_p.touch()
            os.chmod(lock_p, 0o000)
            git_p, seen_p = home_answers(prc, out, err, q.TRIES)
            try:
                argv_p = [word, qid_p, "--label", lbl_p] + (["--session", "sess-p"] if word == "started" else []) + CTX
                with patch.object(q.Fleet, "git", git_p):
                    rc_p, _ = run(argv_p, at=t0)
            finally:
                os.chmod(lock_p, 0o600)
            ok(rc_p == 0 and len(seen_p) == q.TRIES + 1 and not events("start-turn-wait"),
               "%s: chmod 000 on start-turn.lock falls back cleanly (rc=%s)" % (word, rc_p))

        reset()
        qid_f, lbl_f = claimed_here("enolck-" + word, at=t0)
        git_f, seen_f = home_answers(prc, out, err, q.TRIES)

        def fail_turn_flock(fd: Any, op: int) -> None:
            if getattr(fd, "name", "").endswith("start-turn.lock"):
                raise OSError(errno.ENOLCK, "no locks available")
            real_flock(fd, op)

        argv_f = [word, qid_f, "--label", lbl_f] + (["--session", "sess-f"] if word == "started" else []) + CTX
        with patch.object(q.fcntl, "flock", fail_turn_flock), patch.object(q.Fleet, "git", git_f):
            rc_f, _ = run(argv_f, at=t0)
        ok(rc_f == 0 and len(seen_f) == q.TRIES + 1 and not events("start-turn-wait"),
           "%s: non-contention flock OSError (ENOLCK) falls back cleanly (rc=%s)" % (word, rc_f))


def _check_same_host_cross_hold(worker_py: Path) -> None:
    """Case 6: a cross-host hold still works and start-turn.lock stays free during holds and pauses."""
    print("  hold for another host still works and the turn stays free during hold and pause")
    for word in ("mine", "started"):
        reset()
        t0 = int(time.time())
        qid1, lbl1 = claimed_here("xh1-" + word, at=t0 + 5)
        qid2, lbl2 = claimed_here("xh2-" + word, at=t0 - 2)
        waiting(t0, host="buildbox", since=t0)
        git, _seen = home_answers(prc, out, err, q.TRIES)
        hold_lock_free, child_rcs, real_sleep, procs = [], [], time.sleep, []

        def hold_sleep(seconds: float) -> None:
            if q._START_TALLY.get("held") and not hold_lock_free:
                hold_lock_free.append(_is_turn_lock_free())
                p2 = _spawn_worker(worker_py, "cfg-xh2.json", _worker_cfg(
                    "s2", word, qid2, lbl2, session="sess-xh2" if word == "started" else "",
                    hold_s=20.0, poll_s=0.05, env={"DISPATCH_QUEUE_NOW": str(t0 - 1)}), procs)
                child_rcs.append(p2.wait(timeout=20))
            real_sleep(seconds)

        try:
            argv = [word, qid1, "--label", lbl1] + (["--session", "sess-xh1"] if word == "started" else []) + CTX
            with patch.object(q, "WAITING_HOLD", 1), patch.object(q, "WAITING_POLL", 0.3), \
                    patch.object(q, "TURN_HOLD", 20.0), patch.object(q, "TURN_POLL", 0.05), \
                    patch.object(q.Fleet, "git", git), patch.object(q.time, "sleep", hold_sleep), \
                    patch.object(q.random, "uniform", return_value=0.0):
                rc, _ = run(argv, at=t0 + 5)
        finally:
            _reap_procs(procs)
        held_ev, wait_ev = events("start-held"), events("start-turn-wait")

        reset()
        qid3, lbl3 = claimed_here("xhp-" + word, at=t0 + 5)
        git_p, _seen_p = home_answers(prc, out, err, q.TRIES)
        pause_lock_free = []

        def pause_sleep(seconds: float) -> None:
            if seconds >= 0.2:
                pause_lock_free.append(_is_turn_lock_free())
            real_sleep(seconds)

        argv_p = [word, qid3, "--label", lbl3] + (["--session", "sess-xhp"] if word == "started" else []) + CTX
        with patch.object(q.Fleet, "git", git_p), patch.object(q.time, "sleep", pause_sleep), \
                patch.object(q.random, "uniform", side_effect=lambda a, _b: 0.0 if a < 0.5 else 1.0):
            rc_p, _ = run(argv_p, at=t0 + 5, env={"DISPATCH_QUEUE_START_PAUSE": "1.5"})
        ok(rc == 0 and rc_p == 0 and child_rcs == [0] and len(held_ev) == 1
           and held_ev[0].get("for") == "buildbox" and held_ev[0].get("what") == word
           and hold_lock_free == [True] and pause_lock_free and all(pause_lock_free) and not wait_ev,
           "%s: hold worked, second same-host start won during hold, lock stayed free (%s/%s; child=%s; hold=%s; pause=%s)"
           % (word, rc, rc_p, child_rcs, hold_lock_free, pause_lock_free))


def _check_same_host_slow_neighbours() -> None:
    """Case 7: at the real bounds, a turn a slow neighbour never frees leaves a start four asks, each signalled."""
    print("  slow asks and a turn never freed: the real bounds leave four asks, each with a fresh waiting signal")
    lock_p = _turn_lock_path()
    for word in ("mine", "started"):
        reset()
        t0 = int(time.time())
        qid, lbl = claimed_here("slow-" + word, at=t0)
        clock, seen, said_at, cleared = TurnClock(t0), [], [], []
        lost_git, _ = home_answers(prc, out, err, 99)

        def slow_git(self: Any, *args: Any, **kw: Any) -> Any:
            if queue_push(args):
                if len(seen) % q.TRIES == 0:
                    said_at.append((int(clock.value), signals().get(q.WAITING_REF + "/laptop", "")))
                seen.append(args)
                clock.sleep(5)
            return lost_git(self, *args, **kw)

        def neighbour_won(seconds: float) -> None:
            if seconds <= q.TURN_POLL and len(seen) not in cleared:   # once a wait: the shared ref, as a winner clears it
                cleared.append(len(seen))
                subprocess.run(QGIT + ["update-ref", "-d", q.WAITING_REF + "/laptop"], capture_output=True)
            clock.sleep(seconds)

        lock_p.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_p, "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            argv = [word, qid, "--label", lbl] + (["--session", "sess-slow"] if word == "started" else []) + CTX
            with patch.object(q.Fleet, "git", slow_git), patch.object(q, "time", clock), \
                    patch.object(q.random, "uniform", side_effect=lambda a, _b: 0.0 if a < 0.5 else 1.0):
                rc, said = run(argv, env={"DISPATCH_QUEUE_START_PAUSE": str(q.START_RETRY_PAUSE)})
        waits, asks = events("start-turn-wait"), len(seen) // q.TRIES
        ok(rc == 4 and asks == 4 and [w.get("got") for w in waits] == [False] * 3,
           "%s: a slow neighbour leaves four asks (rc=%s asks=%d waits=%s)" % (word, rc, asks, waits))
        ok(len(said_at) == 4 and all(text.startswith("waiting %d\n" % at) and "\nsince " in text
                                     for at, text in said_at[1:]),
           "%s: the signal is said again after each wait for the turn (%s)" % (word, said_at))


def _check_same_host_scope_fence() -> None:
    """Case 8: a scoped start that lost the fleet home's start fence says its signal again there, not in its scope."""
    print("  a scoped start that lost the fleet home's fence says its signal again to the home, not to its scope")
    reset()
    scope_home, lock_p = own(T / "scope-turn.git"), _turn_lock_path()
    if scope_home.exists():
        shutil.rmtree(scope_home)
    subprocess.run(["git", "init", "-q", "--bare", str(scope_home)], check=True)
    scope_git = ["git", "--git-dir=%s" % scope_home, "for-each-ref", q.WAITING_REF]
    t0 = int(time.time())
    _qid, label = claimed_here("scoped", at=t0)
    sc = q.Scope("qz-sealed", str(scope_home))
    sc.do([{"op": "put", "key": "repo--scoped", "entry": entry("scoped")}], "test: the scope's entry", defer=False)
    asks, args = [], SimpleNamespace(qid="scope=qz-sealed:repo--scoped", session="sess-scoped", label=label)
    lock_p.parent.mkdir(parents=True, exist_ok=True)

    def fence(self: Any, _host: str) -> tuple:
        """The fleet home's fence: lost at the first ask, whose signal a neighbour's win then clears; else granted."""
        self.fetch()
        asks.append((signals(), subprocess.run(scope_git, capture_output=True, text=True).stdout))
        if len(asks) == 1:
            raise q.Unreachable("! [rejected] (stale info)")
        return "ok", ""

    def cleared_in_wait(turns_dir: Path, my_name: str) -> bool:
        """Clear the signal inside the wait for the turn alone: subprocess sleeps too while it waits for a push."""
        subprocess.run(QGIT + ["update-ref", "-d", q.WAITING_REF + "/laptop"], capture_output=True)
        return real_earlier(turns_dir, my_name)

    real_earlier = q._earlier_turn_waiter
    with open(lock_p, "a") as fh, patch.dict(os.environ, ENV), patch.object(q, "TURN_HOLD", 0.2), \
            patch.object(q, "TURN_POLL", 0.04), patch.object(q.Hosts, "start_permission", fence), \
            patch.object(q, "_earlier_turn_waiter", cleared_in_wait):
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        got = q.fire_started(sc, "repo--scoped", {}, args, "laptop")
        q.waiting_clear()
    ok(got == "running" and len(asks) == 2 and list(asks[1][0]) == [q.WAITING_REF + "/laptop"] and not asks[1][1]
       and len(events("start-turn-wait")) == 1,
       "the signal is said again where the ask was lost, never in the scope (%s; asks=%s)" % (got, asks))


_TURN_WORKER = own(T / "turn_worker.py")
_TURN_WORKER.write_text(WORKER_CODE)
try:
    _check_same_host_no_overlap(_TURN_WORKER)
    _check_same_host_order(_TURN_WORKER)
    _check_same_host_killed(_TURN_WORKER)
    _check_same_host_bound()
    _check_same_host_slow_neighbours()
    _check_same_host_scope_fence()
    _check_same_host_unopenable()
    _check_same_host_cross_hold(_TURN_WORKER)
finally:
    _TURN_WORKER.unlink(missing_ok=True)

reset()
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

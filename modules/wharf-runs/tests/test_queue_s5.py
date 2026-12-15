#!/usr/bin/env python3
"""queue-no-eat S5 (docs/queue-no-eat-2026-11-16.md): the reservation and the returning host.

Covers R7, R8, R9, R10, R16, R18, G5, G6:
- mine, started, and settle enforce (job_id, lease_n); takeover is refused (R7, R9, D2-A).
- Pre-spawn start CAS (`claimed`/`waiting` -> `running`), retry on stale-info push rejection (S2 2026-11-26 replay),
  and peer reservation expiry past `wharf-runs/reserve-ttl` (R8, R16).
- Fixture races replayed against the real dispatch-queue reducer and bare git repo:
  expire-reservation vs start (both orders), retire vs late settle (both orders), parked guards, multi-host run.
- `dispatch-queue list` shows `uncertain` past two sweeps; one `queue-host-silent` issue at RETIRE_FLOOR replaces
  per-claim `queue-silent` cards (R18).
- Shadow `would-take` / `came-back` lines at 30/45/60/90 min in queue.jsonl (D2-B for S12).
- Returning host (`lease-check`, watcher `watch`, retired sweep, moved-lease sweep, late stale settle) stops its
  process (SIGTERM -> SIGKILL) and salvages commits to `refs/wip/<branch>--<host>-<n>` without touching `refs/wip/<branch>` (R10).

Run by test_queue.sh inside its scratch HOME, config dir, queue home and stand-in launchctl:
    python3 test_queue_s5.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config
own_config.own(T, "test_queue.sh")


def _load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


B = Path(QB).parent
RC_BIN = str(B / "dispatch-rc")
q = _load("dq_s5", QB)
rc_mod = _load("drc_s5", RC_BIN)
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
    p = Path(p)
    assert str(p.resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return p


def reset():
    subprocess.run(QGIT + ["update-ref", "-d", q.REF], capture_output=True, stdin=subprocess.DEVNULL)
    subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], capture_output=True, stdin=subprocess.DEVNULL)
    for p in (q.qdir(), QL, q.logdir() / "run-seed-runs"):
        p = own(p)
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    for d in (q.agents(), q.run_jobs()):
        for p in (d.glob("*.plist") if d.is_dir() else []):
            own(p).unlink()
    for p in (T / "cfg" / "wharf-runs" / "reserve-ttl", T / "cfg" / "live" / "wharf-runs" / "reserve-ttl"):
        if p.exists():
            own(p).unlink()
    own(HOOK).unlink(missing_ok=True)
    q._FRESH.clear()
    q._DOWN.clear()


def cli(*args, host="laptop", at=None, **env):
    e = dict(os.environ, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0", DISPATCH_QUEUE_START_PAUSE="0", **env)
    if at is not None:
        e["DISPATCH_QUEUE_NOW"] = str(at)
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=e, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def fleet():
    return q.Fleet(URL)


def seed_hosts(at=10000, names=("laptop", "buildbox", "worker2")):
    hs = q.Hosts(URL)
    for h in names:
        hs.put(h, {"at": at, "host": h, "protocol": q.LEDGER_PROTOCOL, "load": {}, "mem": {},
                   "limits": {}, "headroom": {"room": True}, "slots": {"busy": 0, "cap": 3}, "runs": []},
               refresh=False)


def entry(topic):
    r = subprocess.run(QGIT + ["show", "%s:queue/repo--%s.json" % (q.REF, topic)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return json.loads(r.stdout) if r.returncode == 0 else None


def branch(topic):
    return "claude/laptop/2026-12-05-" + topic


def enqueue(topic, *more, host="laptop", at=10000, **env):
    return cli("enqueue", "--repo", REPO, "--branch", branch(topic), *more, *CTX, host=host, at=at, **env)


def claim_one(topic, host="laptop", at=10000):
    rc, out, err = enqueue(topic, host=host, at=at)
    assert rc == 0, (rc, out, err)
    rc, out, err = cli("claim", *CTX, host=host, at=at + 1)
    assert rc == 0, (rc, out, err)
    e = entry(topic)
    assert e and e["state"] == "claimed" and e["claimed_by"] == host, e
    return e


def events(kind=None):
    if not QL.exists():
        return []
    rows = [json.loads(x) for x in QL.read_text().splitlines() if x.strip()]
    return rows if kind is None else [r for r in rows if r.get("event") == kind]


def hook(script):
    HOOK.write_text("#!/bin/sh\n" + script)
    HOOK.chmod(0o755)


def test_r7_and_takeover():
    print("S5: R7 lease_n identity on mine, started, settle; D2-A takeover refused")
    reset()
    seed_hosts(10000)
    e = claim_one("r7", host="laptop", at=10000)
    qid = "fleet:" + e["key"]
    jid, ln, lab = e["job_id"], e["lease_n"], e["job"]
    ok(ln == 1, "first claim mints lease_n=1 (%s)" % ln)

    rc, out, _ = cli("mine", qid, "--job-id", jid, *CTX, at=10010)
    ok(rc == 3 and "lease" in out, "mine without lease_n or the claim's label is refused (%d %s)" % (rc, out.strip()))
    # a claim made before S5: its plist's DISPATCH_QUEUE_JOB is "QID JOB_ID" with no lease, and its label is the
    # claim's own (unique per claim), so it still starts once the host runs S5 (S5's build review)
    rc, out, _ = cli("mine", qid, "--label", lab, *CTX, at=10010, DISPATCH_QUEUE_JOB="%s %s" % (qid, jid))
    ok(rc == 0 and out.strip() == "mine", "a pre-S5 claim's env (job id, its own label, no lease) is mine (%d %s)"
       % (rc, out.strip()))
    rc, out, _ = cli("mine", qid, "--label", lab + "x", *CTX, at=10010, DISPATCH_QUEUE_JOB="%s %s" % (qid, jid))
    ok(rc == 3, "  and another label with no lease is refused (%d %s)" % (rc, out.strip()))
    rc, out, _ = cli("mine", qid, "--label", lab, "--job-id", jid, "--lease-n", "2", *CTX, at=10010)
    ok(rc == 3 and "lease" in out, "mine with wrong lease_n is refused (%d %s)" % (rc, out.strip()))
    rc, out, _ = cli("mine", qid, "--label", lab, "--job-id", jid, "--lease-n", "1", *CTX, at=10010)
    ok(rc == 0 and out.strip() == "mine", "mine with matching job_id and lease_n succeeds")

    rc, out, _ = cli("started", qid, "--label", lab, "--session", "s-r7", "--job-id", jid, "--lease-n", "9", *CTX, at=10020)
    ok(rc == 3 and "stale" in out and entry("r7")["state"] == "claimed", "started with wrong lease_n refused as stale")
    rc, out, _ = cli("started", qid, "--label", lab, "--session", "s-r7", "--job-id", jid, "--lease-n", "1", *CTX, at=10020)
    ok(rc == 0 and "running" in out and entry("r7")["state"] == "running", "started with matching (job_id, lease_n) flips to running")
    rc, out, _ = cli("started", qid, "--label", lab, "--session", "s-r7", "--job-id", jid, "--lease-n", "1", *CTX, at=10025)
    ok(rc == 0 and "running" in out, "idempotent started retry with same session and lease_n succeeds")

    # D2-A / R9: takeover op is refused by the reducer
    res = fleet().do([{"op": "takeover", "key": e["key"], "host": "buildbox", "at": 10030}], "takeover attempt", defer=False)[0]
    ok(res.startswith("refused") and entry("r7")["state"] == "running" and entry("r7")["running_on"] == "laptop",
       "D2-A (R9): takeover op refused, running lease untouched (%s)" % res)

    # Stale settle refused
    rc, out, _ = cli("ended", "--repo", REPO, "--branch", e["branch"], "--session", "s-r7",
                     "--outcome", "failed", "--cls", "host", "--code", "boom",
                     "--job-id", jid, "--lease-n", "99", *CTX, at=10040)
    ok(rc == 0 and "settled: stale" in out and entry("r7")["state"] == "running",
       "settle with stale lease_n is refused (%s)" % out.strip())

    # Stale lease_n also refused on waiting and unstart (R7 fencing across fire verbs)
    rc_u, out_u, _ = cli("unstart", qid, "--label", lab, "--session", "s-r7",
                         "--job-id", jid, "--lease-n", "99", *CTX, at=10045)
    ok(rc_u == 3 and entry("r7")["state"] == "running",
       "unstart with stale lease_n is refused (%d %s)" % (rc_u, out_u.strip()))
    rc_w, out_w, _ = cli("waiting", qid, "--label", lab,
                         "--job-id", jid, "--lease-n", "99", *CTX, at=10046)
    ok(rc_w == 0 and "moved" in out_w and entry("r7")["state"] == "running",
       "waiting with stale lease_n is refused (%d %s)" % (rc_w, out_w.strip()))

    # Direct expire-reservation with wrong job_id/n is refused stale
    e_exp = claim_one("r7-exp", host="laptop", at=10050)
    r_bad = fleet().do([{"op": "expire-reservation", "key": e_exp["key"], "by": "buildbox",
                         "at": 10050 + 31 * 60, "ttl_s": 30 * 60,
                         "job_id": e_exp["job_id"], "n": e_exp["lease_n"] + 5}],
                       "bad expire", defer=False)[0]
    ok(r_bad == "stale" and entry("r7-exp")["state"] == "claimed",
       "expire-reservation with wrong lease_n refused stale (%s)" % r_bad)


def _two_clone_race(op_win, op_lose, tag):
    """Run two independent Fleet clones off the same base commit to test real --force-with-lease push contention."""
    fa, fb = q.Fleet(URL), q.Fleet(URL)
    fa.clone = own(T / ("race-a-" + tag))
    fb.clone = own(T / ("race-b-" + tag))
    for p in (fa.clone, fb.clone):
        if p.exists():
            shutil.rmtree(p)
    q._FRESH.clear()
    base_a = fa.fetch()
    ea = fa.read(base_a)
    q._FRESH.clear()
    base_b = fb.fetch()
    eb = fb.read(base_b)
    assert base_a == base_b, (base_a, base_b)
    res_a, _, _ = q.fleet_changes(ea, [op_win], fa.retirements)
    res_b, _, _ = q.fleet_changes(eb, [op_lose], fb.retirements)
    assert res_a[0][0] and res_b[0][0], (res_a, res_b)
    ca = fa.write(ea, "race-win " + tag)
    cb = fb.write(eb, "race-lose " + tag)
    pa = fa.push(ca, base_a)
    pb = fb.push(cb, base_b)
    q._FRESH.clear()
    try:
        retry_res = fb.do([op_lose], "race-retry " + tag, defer=False)[0]
    except q.Refused as x:
        retry_res = "Refused:%d" % x.code
    for p in (fa.clone, fb.clone):
        if p.exists():
            shutil.rmtree(p)
    return pa[0], pb[0], retry_res


def test_fixture_races():
    print("S5: fixture.py races on real dispatch-queue reducer + bare git repo (same-base --force-with-lease)")
    # Race 1A: expire-reservation wins push race over start (same base ref)
    reset()
    seed_hosts(10000)
    e = claim_one("race-exp-a", host="laptop", at=10000)
    k = e["key"]
    op_exp = {"op": "expire-reservation", "key": k, "by": "buildbox", "at": 10000 + 31 * 60,
              "ttl_s": 30 * 60, "job_id": e["job_id"], "n": e["lease_n"]}
    op_start = {"op": "start", "key": k, "host": "laptop", "session": "s-late", "at": 10000 + 31 * 60 + 5,
                "job_id": e["job_id"], "n": e["lease_n"]}
    p1, p2, r_retry = _two_clone_race(op_exp, op_start, "1a")
    cur = entry("race-exp-a")
    ok(p1 == "ok" and p2 == "lost" and r_retry == "stale"
       and cur["state"] == "queued" and cur.get("expiries") == 1,
       "Race 1A (same-base lease race): expire-reservation wins, start push loses & retries stale (%s %s %s)"
       % (p1, p2, r_retry))

    # Race 1B: start wins push race over expire-reservation (same base ref)
    reset()
    seed_hosts(10000)
    e = claim_one("race-exp-b", host="laptop", at=10000)
    k = e["key"]
    op_start = {"op": "start", "key": k, "host": "laptop", "session": "s-win", "at": 10000 + 29 * 60,
                "job_id": e["job_id"], "n": e["lease_n"]}
    op_exp = {"op": "expire-reservation", "key": k, "by": "buildbox", "at": 10000 + 31 * 60,
              "ttl_s": 30 * 60, "job_id": e["job_id"], "n": e["lease_n"]}
    p1, p2, r_retry = _two_clone_race(op_start, op_exp, "1b")
    cur = entry("race-exp-b")
    ok(p1 == "ok" and p2 == "lost" and r_retry == "not expired"
       and cur["state"] == "running" and cur["session"] == "s-win",
       "Race 1B (same-base lease race): start wins, expire-reservation push loses & retries not expired (%s %s %s)"
       % (p1, p2, r_retry))

    # Race 2A: retire wins push race over late settle (same base ref)
    reset()
    seed_hosts(10000)
    e = claim_one("race-ret-a", host="buildbox", at=10000)
    k = e["key"]
    fleet().do([{"op": "start", "key": k, "host": "buildbox", "session": "s-ret-a", "at": 10010,
                 "job_id": e["job_id"], "n": e["lease_n"]}], "start", defer=False)
    t_ret = 10000 + q.RETIRE_FLOOR + 100
    op_ret = {"op": "retire", "host": "buildbox", "record": {"retired": True, "at": t_ret, "who": "owner",
              "from": "laptop", "why": "silent"}}
    op_settle = {"op": "settle", "key": k, "job_id": e["job_id"], "n": e["lease_n"],
                 "host": "buildbox", "at": t_ret + 10,
                 "outcome": "failed", "cls": "job", "code": "late", "why": "late"}
    with patch.object(q, "now", return_value=t_ret):
        p1, p2, r_retry = _two_clone_race(op_ret, op_settle, "2a")
    cur = entry("race-ret-a")
    ok(p1 == "ok" and p2 == "lost" and r_retry == "stale"
       and cur["state"] == "queued" and cur["history"][-1].get("by") == "retire",
       "Race 2A (same-base lease race): retire wins, late settle push loses & retries stale (%s %s %s)"
       % (p1, p2, r_retry))

    # Race 2B: late settle wins push race over retire (same base ref) -> retire refuses on fresh read
    reset()
    seed_hosts(10000)
    e = claim_one("race-ret-b", host="buildbox", at=10000)
    k = e["key"]
    fleet().do([{"op": "start", "key": k, "host": "buildbox", "session": "s-ret-b", "at": 10010,
                 "job_id": e["job_id"], "n": e["lease_n"]}], "start", defer=False)
    t_late = 10000 + q.RETIRE_FLOOR + 100
    op_settle = {"op": "settle", "key": k, "job_id": e["job_id"], "n": e["lease_n"],
                 "host": "buildbox", "at": t_late, "outcome": "failed",
                 "cls": "host", "code": "late-win", "why": "late win"}
    op_ret = {"op": "retire", "host": "buildbox", "record": {"retired": True, "at": t_late + 60, "who": "owner",
              "from": "laptop", "why": "thought dead"}}
    with patch.object(q, "now", return_value=t_late + 60):
        p1, p2, r_retry = _two_clone_race(op_settle, op_ret, "2b")
    ok(p1 == "ok" and p2 == "lost" and r_retry == "Refused:2",
       "Race 2B (same-base lease race): late settle wins, retire push loses & fresh read refuses (%s %s %s)"
       % (p1, p2, r_retry))

    # expire-reservation promoting a waiting --replace records ended_job in moves log (S6 N3)
    reset()
    seed_hosts(10000)
    e_rep = claim_one("race-exp-rep", host="laptop", at=10000)
    old_jid = e_rep["job_id"]
    rc_rep, _, err_rep = enqueue("race-exp-rep", "--replace", "--person", host="buildbox", at=10010,
                                 REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="")
    assert rc_rep == 0, err_rep
    r_er = fleet().do([{"op": "expire-reservation", "key": e_rep["key"], "by": "buildbox",
                        "at": 10000 + 31 * 60, "ttl_s": 30 * 60,
                        "job_id": old_jid, "n": e_rep["lease_n"]}], "expire replace", defer=False)[0]
    cur_rep = entry("race-exp-rep")
    rc_mv, out_mv, _ = cli("moves", "--json", *CTX, host="buildbox", at=10000 + 31 * 60 + 5)
    exp_moves = [m for m in (json.loads(x) for x in out_mv.splitlines() if x.strip())
                 if m.get("word") == "expire-reservation"]
    ok(rc_mv == 0 and r_er == "replaced" and cur_rep["job_id"] != old_jid
       and exp_moves and exp_moves[-1].get("ended_job") == old_jid,
       "expire-reservation promoting --replace logs ended_job (%s, %s)" % (r_er, exp_moves[-1:] if exp_moves else None))

    # Race 3: parked job guards + person unpark preserves job_id and advances lease_n on next claim
    reset()
    seed_hosts(10000)
    e = claim_one("race-park", host="laptop", at=10000)
    k = e["key"]
    fleet().do([{"op": "settle", "key": k, "job_id": e["job_id"], "n": e["lease_n"], "host": "laptop", "at": 10020,
                 "outcome": "failed", "cls": "job", "code": "bad-brief", "why": "bad"}], "park", defer=False)
    cur = entry("race-park")
    ok(cur["state"] == q.PARKED, "Race 3: job-class failure parks immediately")
    rc_p, out_p, _ = enqueue("race-park", host="laptop", at=10030)
    ok(rc_p == 3 and "busy parked" in out_p, "Race 3: session put over parked job refused")
    r_rm = fleet().do([{"op": "remove", "key": k}], "remove parked", defer=False)[0]
    ok(r_rm.startswith("refused"), "Race 3: remove over parked job refused (%s)" % r_rm)
    r_can = fleet().do([{"op": "cancel", "key": k, "by": "other-session", "person": False, "at": 10035}], "cancel", defer=False)[0]
    ok(r_can.startswith("refused"), "Race 3: other session cancel over parked job refused (%s)" % r_can)
    rc_per, _, err_per = enqueue("race-park", "--person", host="laptop", at=10040,
                                 REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="")
    cur2 = entry("race-park")
    ok(rc_per == 0 and cur2["state"] == "queued" and cur2["job_id"] == e["job_id"] and cur2["lease_n"] == e["lease_n"],
       "Race 3: person re-put unparks keeping job_id and lease_n (%d %s)" % (rc_per, err_per))
    rc_c, _, _ = cli("claim", *CTX, host="buildbox", at=10050)
    cur3 = entry("race-park")
    ok(rc_c == 0 and cur3["state"] == "claimed" and cur3["lease_n"] == e["lease_n"] + 1,
       "Race 3: next claim after unpark increments lease_n (%s -> %s)" % (e["lease_n"], cur3.get("lease_n")))


def _stale_info_git(fail_pushes):
    real_git = q.Fleet.git
    seen = []
    def fake_git(self, *args, **kw):
        if args and args[0] == "push":
            seen.append(args)
            if len(seen) <= fail_pushes:
                return subprocess.CompletedProcess(
                    list(args), 1, "",
                    "To %s\n!\t0000:refs/regatta/queue\t[rejected] (stale info)\nerror: failed to push some refs\n" % URL)
        return real_git(self, *args, **kw)
    return fake_git, seen


def test_stale_info_start_retry_and_reserve_ttl():
    print("S5: S2 2026-11-26 stale-info retry on started, reserve-ttl expiry and parking")
    reset()
    seed_hosts(10000)
    # Replay S2's 2026-11-26 09:17 PST landing failure: a ledger finish whose `started` hits `[rejected] (stale info)`
    fin_spec = json.dumps({"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True})
    rc, out, err = cli("enqueue", "--kind", "finish", "--repo", REPO, "--branch", branch("s2-retry"),
                       "--tip", "a" * 40, "--finish", fin_spec, *CTX, host="laptop", at=10000)
    assert rc == 0, (rc, out, err)
    e0 = entry("s2-retry")
    fleet().do([{"op": "claim", "key": e0["key"], "host": "laptop", "at": 10005,
                 "job": "org.example.claude.finish.s2-retry", "cond": {"id": e0["id"]}}], "claim fin", defer=False)
    e = entry("s2-retry")
    qid = "fleet:" + e["key"]
    fake_git, seen = _stale_info_git(q.TRIES)
    buf = io.StringIO()
    with patch.object(q.Fleet, "git", fake_git), patch.object(q, "now", return_value=10020), \
            patch.dict(os.environ, {"DISPATCH_HOST": "laptop", "DISPATCH_QUEUE_START_PAUSE": "0"}), \
            contextlib.redirect_stdout(buf):
        rc = q.main(["started", qid, "--label", e["job"], "--session", "s-s2",
                     "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]), "--no-retry-down", *CTX])
    q._FRESH.clear(); q._DOWN.clear()
    ok(rc == 0 and "running" in buf.getvalue() and len(seen) == q.TRIES + 1
       and entry("s2-retry")["state"] == "running"
       and any(ev.get("what") == "started" for ev in events("start-retry")),
       "S2 replay: stale-info rejection on finish started retries once and succeeds (%d %s)" % (rc, buf.getvalue().strip()))

    # When every ask rejects with stale info (queue-fire-race: asked again up to START_LOST_MAX), started exits 4, said as
    # contention, and never tombstones the finish
    reset()
    seed_hosts(10000)
    rc, out, err = cli("enqueue", "--kind", "finish", "--repo", REPO, "--branch", branch("s2-fail2"),
                       "--tip", "b" * 40, "--finish", fin_spec, *CTX, host="laptop", at=10000)
    assert rc == 0, (rc, out, err)
    e0 = entry("s2-fail2")
    fleet().do([{"op": "claim", "key": e0["key"], "host": "laptop", "at": 10005,
                 "job": "org.example.claude.finish.s2-fail2", "cond": {"id": e0["id"]}}], "claim fin2", defer=False)
    e = entry("s2-fail2")
    qid = "fleet:" + e["key"]
    fake_git2, seen2 = _stale_info_git(99)
    buf2 = io.StringIO()
    # do()'s own pauses between lost pushes skipped too: 18 of them, and the bound under test is clocked, not slept
    with patch.object(q.Fleet, "git", fake_git2), patch.object(q, "now", return_value=10020), \
            patch.object(q.time, "sleep", lambda _s: None), \
            patch.dict(os.environ, {"DISPATCH_HOST": "laptop", "DISPATCH_QUEUE_START_PAUSE": "0"}), \
            contextlib.redirect_stdout(buf2):
        rc2 = q.main(["started", qid, "--label", e["job"], "--session", "s-s2b",
                      "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]), "--no-retry-down", *CTX])
    q._FRESH.clear(); q._DOWN.clear()
    cur = entry("s2-fail2")
    ok(rc2 == 4 and q.CONTENDED in buf2.getvalue() and len(seen2) == q.START_LOST_MAX * q.TRIES and cur["state"] == "claimed",
       "S2 replay: repeated stale-info rejection exits 4 contended, finish untouched (%d %s)" % (rc2, buf2.getvalue().strip()))

    # started settling a waiting --replace retries cleanly on stale-info rejection (without calling cmd_mine)
    reset()
    seed_hosts(10000)
    e_r = claim_one("s2-rep-retry", host="laptop", at=10000)
    rc_rp, _, err_rp = enqueue("s2-rep-retry", "--replace", "--person", host="buildbox", at=10005,
                               REGATTA_UNATTENDED="", CLAUDE_UNATTENDED="", AUTOFINISH_CALLER_UNATTENDED="")
    assert rc_rp == 0, err_rp
    fake_git3, seen3 = _stale_info_git(q.TRIES)
    buf3 = io.StringIO()
    with patch.object(q.Fleet, "git", fake_git3), patch.object(q, "now", return_value=10020), \
            patch.dict(os.environ, {"DISPATCH_HOST": "laptop", "DISPATCH_QUEUE_START_PAUSE": "0"}), \
            contextlib.redirect_stdout(buf3):
        rc3 = q.main(["started", "fleet:" + e_r["key"], "--label", e_r["job"], "--session", "s-rep",
                      "--job-id", e_r["job_id"], "--lease-n", str(e_r["lease_n"]), "--no-retry-down", *CTX])
    q._FRESH.clear(); q._DOWN.clear()
    cur_r = entry("s2-rep-retry")
    ok(rc3 == 3 and "replaced" in buf3.getvalue() and len(seen3) == q.TRIES + 1 and cur_r["job_id"] != e_r["job_id"],
       "started retries --replace settle cleanly on stale-info (%d %s %d)" % (rc3, buf3.getvalue().strip(), len(seen3)))

    # Peer reservation expiry honoring wharf-runs/reserve-ttl and parking at STEP_EXPIRIES=3
    reset()
    seed_hosts(10000)
    ttl_path = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "reserve-ttl"
    ttl_path.parent.mkdir(parents=True, exist_ok=True)
    ttl_path.write_text("10\n")
    peer_ctx = ["--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
    e = claim_one("ttl-job", host="laptop", at=10000)
    # 5 min < 10 min TTL: peer sweep does not expire
    cli("sweep", *peer_ctx, host="buildbox", at=10000 + 5 * 60)
    ok(entry("ttl-job")["state"] == "claimed", "peer sweep before reserve-ttl (5m < 10m) keeps claim")
    # 11 min > 10 min TTL: peer sweep expires reservation
    cli("sweep", *peer_ctx, host="buildbox", at=10000 + 11 * 60)
    cur = entry("ttl-job")
    ok(cur["state"] == "queued" and cur.get("expiries") == 1 and cur["history"][-1]["code"] == "reservation expired",
       "peer sweep past reserve-ttl (11m > 10m) returns unstarted claim to queued (%s)" % (cur,))
    # Expire 2 more times -> parks at STEP_EXPIRIES=3
    for i in (2, 3):
        t_c = 10000 + i * 2000
        fleet().do([{"op": "claim", "key": e["key"], "host": "laptop", "at": t_c, "job": "lab-%d" % i,
                     "cond": {"id": cur["id"]}}], "claim %d" % i, defer=False)
        cli("sweep", *peer_ctx, host="buildbox", at=t_c + 11 * 60)
        cur = entry("ttl-job")
    ok(cur["state"] == q.PARKED and cur.get("expiries") == 3 and cur["park"]["code"] == "reservation expired",
       "3rd reservation expiry parks the job cleanly (%s)" % (cur.get("park"),))
    own(ttl_path).unlink()


def test_uncertain_silent_card_and_shadow():
    print("S5: uncertain listing, one queue-host-silent at RETIRE_FLOOR, shadow would-take / came-back")
    reset()
    seed_hosts(10000)
    e1 = claim_one("sil-1", host="buildbox", at=10000)
    e2 = claim_one("sil-2", host="buildbox", at=10005)
    for e, sname in ((e1, "s-sil-1"), (e2, "s-sil-2")):
        fleet().do([{"op": "start", "key": e["key"], "host": "buildbox", "session": sname, "at": 10020,
                     "job_id": e["job_id"], "n": e["lease_n"]}], "start", defer=False)

    # Fresh (< 2 * SWEEP): not uncertain
    # Only this case's two entries: an earlier block's scope store (S8's private queue) is no fleet ref reset() clears,
    # and `list` shows every store
    mine = (e1["key"], e2["key"])
    rc, out, _ = cli("list", *CTX, host="laptop", at=10020 + 600)
    rcj, outj, _ = cli("list", "--json", *CTX, host="laptop", at=10020 + 600)
    rows = [r for r in json.loads(outj)["entries"] if r.get("key") in mine]
    out = "\n".join(ln for ln in out.splitlines() if ln.split()[:1] in (["sil-1"], ["sil-2"]))
    ok(rc == 0 and rcj == 0 and "uncertain" not in out and all(not r.get("uncertain") for r in rows),
       "fresh running entries are not marked uncertain")

    # Unseen 25 min (> 2 * SWEEP): uncertain in text and JSON, ZERO queue-silent cards
    t25 = 10020 + 25 * 60
    rc, out, _ = cli("list", *CTX, host="laptop", at=t25)
    rcj, outj, _ = cli("list", "--json", *CTX, host="laptop", at=t25)
    rows = [r for r in json.loads(outj)["entries"] if r.get("key") in mine]
    out = "\n".join(ln for ln in out.splitlines() if ln.split()[:1] in (["sil-1"], ["sil-2"]))
    ok(rc == 0 and rcj == 0 and "uncertain" in out and len(rows) == 2 and all(r.get("uncertain") is True for r in rows),
       "running entries unseen past two sweeps show uncertain in text and --json")
    cli("sweep", *CTX, host="laptop", at=t25)
    ok(not [ev for ev in events("card") if ev.get("card") in ("queue-silent", "queue-host-silent")],
       "25 min silent produces zero queue-silent or queue-host-silent cards")
    ok(entry("sil-1")["state"] == "running" and entry("sil-2")["state"] == "running",
       "peer sweep never releases running entries")

    # Shadow lines at 30, 45, 60, 90 min (no extra pushes on queue ref)
    head_before = subprocess.run(QGIT + ["rev-parse", q.REF], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    for mins in (31, 46, 61, 91):
        cli("sweep", *CTX, host="laptop", at=10020 + mins * 60)
    head_after = subprocess.run(QGIT + ["rev-parse", q.REF], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    wt = [ev for ev in events("would-take") if ev.get("key") == "fleet:repo--sil-1"]
    ok(sorted(ev["threshold_min"] for ev in wt) == [30, 45, 60, 90] and head_before == head_after,
       "shadow would-take logged once at 30/45/60/90 min with zero queue ref pushes (%s)" % [ev["threshold_min"] for ev in wt])

    # Holder beats sil-1 -> came-back emitted for all 4 thresholds
    fleet().do([{"op": "set", "key": e1["key"], "fields": {"seen_at": 10020 + 95 * 60},
                 "cond": {"state": "running", "session": "s-sil-1"}}], "beat", defer=False)
    cli("sweep", *CTX, host="laptop", at=10020 + 96 * 60)
    cb = [ev for ev in events("came-back") if ev.get("key") == "fleet:repo--sil-1"]
    ok(sorted(ev["threshold_min"] for ev in cb) == [30, 45, 60, 90] and all(ev.get("how") == "beat" for ev in cb),
       "holder beat emits shadow came-back for all 4 thresholds (%s)" % [(ev["threshold_min"], ev["how"]) for ev in cb])

    # Holder settles sil-2 -> came-back emitted with how="settled"
    fleet().do([{"op": "settle", "key": e2["key"], "job_id": e2["job_id"], "n": e2["lease_n"],
                 "host": "buildbox", "at": 10020 + 95 * 60, "outcome": "failed",
                 "cls": "host", "code": "boom", "why": "holder settled"}], "settle sil-2", defer=False)
    cli("sweep", *CTX, host="laptop", at=10020 + 96 * 60)
    cb2 = [ev for ev in events("came-back") if ev.get("key") == "fleet:repo--sil-2"]
    ok(sorted(ev["threshold_min"] for ev in cb2) == [30, 45, 60, 90] and all(ev.get("how") == "settled" for ev in cb2),
       "holder settle emits shadow came-back with how=settled (%s)" % [(ev["threshold_min"], ev["how"]) for ev in cb2])

    # Legacy queued entry without seen_at on buildbox does NOT mask a silent running entry at RETIRE_FLOOR,
    # while queue_seen (recent settle within RETIRE_FLOOR) DOES suppress queue-host-silent
    fleet().do([{"op": "put", "key": "repo--sil-leg", "entry": {
        "id": "leg-1", "key": "repo--sil-leg", "repo": q.repo_word(REPO),
        "branch": branch("sil-leg"), "topic": "sil-leg", "state": "queued",
        "running_on": "buildbox", "queued_at": 10000, "args": [], "env": {},
        "host": "", "needs": [], "priority": "normal"}}], "legacy queued", defer=False)
    # 1 hour after sil-2 settled -> still within RETIRE_FLOOR of settle, so queue_seen suppresses card
    cli("sweep", *CTX, host="laptop", at=10020 + 96 * 60 + 3600)
    ok(not [ev for ev in events("card") if ev.get("card") == "queue-host-silent"],
       "recent settle on buildbox suppresses queue-host-silent via queue_seen")

    # Past RETIRE_FLOOR since last activity: sil-1 unseen >= 24h -> ONE queue-host-silent card even beside legacy queued
    t_ret = 10020 + 96 * 60 + q.RETIRE_FLOOR + 600
    cli("sweep", *CTX, host="laptop", at=t_ret)
    cards = [ev for ev in events("card") if ev.get("card") == "queue-host-silent"]
    old_silent = [ev for ev in events("card") if ev.get("card") == "queue-silent"]
    ok(len(cards) == 1 and cards[0]["key"] == "host:buildbox" and "dispatch-queue retire buildbox --why TEXT" in cards[0]["why"]
       and not old_silent,
       "RETIRE_FLOOR emits ONE queue-host-silent card even with legacy queued entry and zero queue-silent cards (%s)" % cards)


def test_returning_host_stop_and_salvage():
    print("S5: R10 returning host self-stop (SIGTERM->SIGKILL) and salvage to refs/wip/<branch>--<host>-<n>")
    reset()
    seed_hosts(10000)

    # Create a bare origin + worktree with an unpushed commit and a pre-existing refs/wip/<branch>
    bare = T / "s5-origin.git"
    wt = T / "s5-wt"
    if bare.exists():
        shutil.rmtree(own(bare))
    if wt.exists():
        shutil.rmtree(own(wt))
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "init", "-q", str(wt)], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(wt), "config", "user.name", "Test"], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(wt), "config", "user.email", "test@example.invalid"], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(wt), "remote", "add", "origin", str(bare)], check=True, stdin=subprocess.DEVNULL)
    br = branch("salvage")
    subprocess.run(["git", "-C", str(wt), "checkout", "-q", "-b", br], check=True, stdin=subprocess.DEVNULL)
    (wt / "a.txt").write_text("base\n")
    subprocess.run(["git", "-C", str(wt), "add", "a.txt"], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(wt), "commit", "-q", "-m", "base"], check=True, stdin=subprocess.DEVNULL)
    base_sha = subprocess.run(["git", "-C", str(wt), "rev-parse", "HEAD"], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout.strip()
    subprocess.run(["git", "-C", str(wt), "push", "-q", "origin", "HEAD:refs/wip/%s" % br], check=True, stdin=subprocess.DEVNULL)
    (wt / "b.txt").write_text("local work on returning host\n")
    subprocess.run(["git", "-C", str(wt), "add", "b.txt"], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(wt), "commit", "-q", "-m", "unpushed wip"], check=True, stdin=subprocess.DEVNULL)
    wip_sha = subprocess.run(["git", "-C", str(wt), "rev-parse", "HEAD"], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout.strip()

    # Claim and start on buildbox
    e = claim_one("salvage", host="buildbox", at=10000)
    qid = "fleet:" + e["key"]
    fleet().do([{"op": "start", "key": e["key"], "host": "buildbox", "session": "s-salvage", "at": 10010,
                 "job_id": e["job_id"], "n": e["lease_n"]}], "start", defer=False)

    # lease-check: 0 when mine, 4 when home unreachable
    rc0, out0, _ = cli("lease-check", qid, "--session", "s-salvage", "--job-id", e["job_id"], "--lease-n", "1", *CTX, host="buildbox", at=10020)
    ok(rc0 == 0 and out0.strip() == "mine", "lease-check returns 0 (mine) while lease holds (%d %s)" % (rc0, out0.strip()))
    qrepo_file = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "queue-repo"
    saved_qrepo = qrepo_file.read_text()
    qrepo_file.write_text(str(T / "no-such-home.git") + "\n")
    rc4, _, _ = cli("lease-check", qid, "--session", "s-salvage", "--job-id", e["job_id"], "--lease-n", "1", *CTX, host="buildbox", at=10025)
    qrepo_file.write_text(saved_qrepo)
    ok(rc4 == 4, "lease-check returns 4 (unreadable) when home is unreachable: never stops a live run (%d)" % rc4)

    # Retire buildbox -> lease-check returns 3 (stale/retired)
    with patch.object(q, "now", return_value=10000 + q.RETIRE_FLOOR + 100), \
            patch.object(q, "tailnet_step", return_value=0), \
            contextlib.redirect_stdout(io.StringIO()):
        assert q.main(["retire", "buildbox", "--why", "offline"]) == 0
    rc3, out3, _ = cli("lease-check", qid, "--session", "s-salvage", "--job-id", e["job_id"], "--lease-n", "1",
                       *CTX, host="buildbox", at=10000 + q.RETIRE_FLOOR + 200)
    ok(rc3 == 3 and "retired" in out3, "lease-check returns 3 after host retirement (%d %s)" % (rc3, out3.strip()))

    # Returning host running `ended --outcome failed` on retired queued entry (same lease_n, running_on="") prints settled: stale
    rc_st, out_st, _ = cli("ended", "--repo", REPO, "--branch", br, "--session", "s-salvage",
                           "--outcome", "failed", "--cls", "host", "--code", "boom",
                           "--job-id", e["job_id"], "--lease-n", str(e["lease_n"]),
                           *CTX, host="buildbox", at=10000 + q.RETIRE_FLOOR + 210)
    ok(rc_st == 0 and "settled: stale" in out_st,
       "returning host ended --outcome failed on retired queued entry prints settled: stale (%d %s)"
       % (rc_st, out_st.strip()))

    # Spawn a child that IGNORES SIGTERM to verify SIGTERM -> SIGKILL escalation via retired host's sweep!
    stub = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(120)"],
                            stdin=subprocess.DEVNULL)
    try:
        ps = rc_mod.proc_start_settled(stub.pid)
        runs_dir = q.logdir() / "run-seed-runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        rec_path = runs_dir / "salvage.json"
        rec_path.write_text(json.dumps({
            "repo": REPO, "topic": "salvage", "branch": br, "wt": str(wt),
            "session": "s-salvage", "pid": stub.pid, "proc_start": ps,
            "started": 10010, "queue": qid, "queue_job": e["job"],
            "queue_job_id": e["job_id"], "queue_lease_n": e["lease_n"],
        }))
        rc_sw, _, err_sw = cli("sweep", *CTX, host="buildbox", at=10000 + q.RETIRE_FLOOR + 300,
                               DISPATCH_RC_STOP_WAIT="0.5")
        stub.wait(timeout=10)
        rec_after = json.loads(rec_path.read_text())
        want_ref = "refs/wip/%s--buildbox-%d" % (br, e["lease_n"])
        got_wip = subprocess.run(["git", "--git-dir=%s" % bare, "rev-parse", "--verify", want_ref],
                                 capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        orig_wip = subprocess.run(["git", "--git-dir=%s" % bare, "rev-parse", "--verify", "refs/wip/%s" % br],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        ok(rc_sw == 0 and stub.poll() is not None and rec_after.get("lease_lost") is True
           and rec_after.get("ended") and rec_after.get("salvage_ref") == want_ref
           and got_wip == wip_sha and orig_wip == base_sha,
           "retired host sweep kills SIGTERM-ignoring run (SIGKILL), salvages to %s, keeps refs/wip/<branch> intact (%s %s)"
           % (want_ref, rec_after, err_sw.strip()))
    finally:
        if stub.poll() is None:
            stub.kill()
            stub.wait()

    # Also test live watcher (`dispatch-rc watch`) catching moved lease on a live (non-retired) host!
    reset()
    seed_hosts(10000)
    e2 = claim_one("watch-lost", host="laptop", at=10000)
    qid2 = "fleet:" + e2["key"]
    fleet().do([{"op": "start", "key": e2["key"], "host": "laptop", "session": "s-wl", "at": 10010,
                 "job_id": e2["job_id"], "n": e2["lease_n"]}], "start", defer=False)
    # Move the entry's lease away (as if retired/reclaimed)
    fleet().do([{"op": "settle", "key": e2["key"], "job_id": e2["job_id"], "n": e2["lease_n"],
                 "host": "laptop", "at": 10050, "outcome": "failed", "cls": "host", "code": "moved", "why": "moved"}],
               "move", defer=False)
    stub2 = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL)
    try:
        ps2 = rc_mod.proc_start_settled(stub2.pid)
        rec2 = T / "watch-lost.json"
        rec2.write_text(json.dumps({
            "repo": REPO, "topic": "watch-lost", "branch": br, "wt": str(wt),
            "session": "s-wl", "pid": stub2.pid, "proc_start": ps2,
            "started": 10010, "queue": qid2, "queue_job": e2["job"],
            "queue_job_id": e2["job_id"], "queue_lease_n": e2["lease_n"],
        }))
        wenv = dict(os.environ, DISPATCH_HOST="laptop", DISPATCH_QUEUE_BIN=QB,
                    DISPATCH_RC_LEASE_CHECK="0", DISPATCH_RC_STOP_WAIT="0.5",
                    DISPATCH_RC_POLL="0.2", DISPATCH_QUEUE_NOW="10060")
        wp = subprocess.run([sys.executable, RC_BIN, "watch", str(rec2)],
                            capture_output=True, text=True, env=wenv, timeout=20, stdin=subprocess.DEVNULL)
        stub2.wait(timeout=10)
        rec2_after = json.loads(rec2.read_text())
        want_ref2 = "refs/wip/%s--laptop-%d" % (br, e2["lease_n"])
        got_wip2 = subprocess.run(["git", "--git-dir=%s" % bare, "rev-parse", "--verify", want_ref2],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        ok(wp.returncode == 0 and stub2.poll() is not None and rec2_after.get("lease_lost") is True
           and rec2_after.get("salvage_ref") == want_ref2 and got_wip2 == wip_sha,
           "dispatch-rc watch detects moved lease via lease-check, stops run and salvages to %s (%d %s)"
           % (want_ref2, wp.returncode, rec2_after))
    finally:
        if stub2.poll() is None:
            stub2.kill()
            stub2.wait()

    # Non-ledger queued entry held by live run on same host (--next behind live run): lease-check stays mine (0)
    fleet().do([{"op": "put", "key": "repo--next-leg", "entry": {
        "id": "nl-1", "key": "repo--next-leg", "repo": q.repo_word(REPO),
        "branch": branch("next-leg"), "topic": "next-leg", "state": "queued",
        "running_on": "laptop", "queued_at": 10000, "args": [], "env": {},
        "host": "", "needs": [], "priority": "normal"}}], "legacy next", defer=False)
    rc_nl, out_nl, _ = cli("lease-check", "fleet:repo--next-leg", "--session", "s-live", *CTX, host="laptop", at=10070)
    ok(rc_nl == 0 and out_nl.strip() == "mine",
       "lease-check keeps mine (0) for non-ledger queued entry held by live run (%d %s)" % (rc_nl, out_nl.strip()))


def test_stop_lost_keeps_reason_and_host_silent_closer():
    print("S5 build review: stop_lost keeps a requeue's own reason; a silent host's issue is the closer's")
    reset()
    # item 4: a record mid-requeue (its `ending` written, not ended) keeps that reason when its lease-check stops it
    stub = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL)
    try:
        rec = own(T / "s5-stop-reason.json")
        rec.write_text(json.dumps({"repo": REPO, "topic": "stop-reason", "branch": branch("stop-reason"),
                                   "session": "s-sr", "pid": stub.pid, "proc_start": rc_mod.proc_start_settled(stub.pid),
                                   "started": 10010, "ending": "requeued by dispatch --requeue"}))
        r = subprocess.run([sys.executable, RC_BIN, "stop-lost", str(rec), "lease moved: stale"], capture_output=True,
                           text=True, timeout=30, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, DISPATCH_RC_STOP_WAIT="0.5"))
        stub.wait(timeout=10)
        got = json.loads(rec.read_text())
        ok(r.returncode == 0 and got.get("lease_lost") is True and str(got.get("end_reason") or "").startswith("requeued")
           and got.get("lease_lost_why") == "lease moved: stale",
           "stop_lost keeps the requeue's end reason and says the lost lease beside it (%s)" % got)
    finally:
        if stub.poll() is None:
            stub.kill()
            stub.wait()
    # landing review round 2: a live pid stop_lost could not prove (no recorded start time) is never signalled;
    # its record stays open, lease_lost set, for the next sweep or lease check, never ended over a live run
    stub = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL)
    try:
        rec = own(T / "s5-stop-unproven.json")
        rec.write_text(json.dumps({"repo": REPO, "topic": "stop-unproven", "branch": branch("stop-unproven"),
                                   "session": "s-un", "pid": stub.pid, "started": 10010}))
        r = subprocess.run([sys.executable, RC_BIN, "stop-lost", str(rec), "lease moved: stale"], capture_output=True,
                           text=True, timeout=30, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, DISPATCH_RC_STOP_WAIT="0.5"))
        got = json.loads(rec.read_text())
        ok(r.returncode == 3 and not got.get("ended") and got.get("lease_lost") is True and stub.poll() is None,
           "stop_lost leaves an unprovable live run's record open, exit 3, its process unsignalled (%s %s)"
           % (r.returncode, got))
        # a recorded start time the live pid does not carry proves another process: the record ends
        rec.write_text(json.dumps(dict(json.loads(rec.read_text()), proc_start="Thu Jan  1 00:00:00 1970")))
        r = subprocess.run([sys.executable, RC_BIN, "stop-lost", str(rec), "lease moved: stale"], capture_output=True,
                           text=True, timeout=30, stdin=subprocess.DEVNULL,
                           env=dict(os.environ, DISPATCH_RC_STOP_WAIT="0.5"))
        got = json.loads(rec.read_text())
        ok(r.returncode == 0 and got.get("ended") and stub.poll() is None,
           "  and a pid provably another process's is left alone while the record ends (%s %s)" % (r.returncode, got))
    finally:
        if stub.poll() is None:
            stub.kill()
            stub.wait()
    # item 6: the closer reads a silent host's title and proves it by the host's own row or its retirement
    title = "Queue: host buildbox silent past %d hours (queue-host-silent)" % (q.RETIRE_FLOOR // 3600)
    ok(q.card_title(title) == ("host:buildbox", "queue-host-silent"), "the closer reads a silent host's title (%s)"
       % (q.card_title(title),))
    it = {"title": title, "created_at": "1970-01-01T05:00:00Z", "body": ""}   # 18000
    st = type("St", (), {"retirements": {}})()
    proof, why, _ = q.host_silent_proof(it, "buildbox", st, rows={q.row_name("buildbox"): {"at": 17000}})
    ok(proof is None and why, "a host with no row since the issue opened keeps it open (%s)" % why)
    proof, why, _ = q.host_silent_proof(it, "buildbox", st, rows={q.row_name("buildbox"): {"at": 19000}})
    ok(proof and why is None, "a host that wrote its row again closes it (%s)" % proof)
    retired = type("St", (), {"retirements": {"buildbox": {"retired": True}}})()
    proof, why, _ = q.host_silent_proof(it, "buildbox", retired, rows={})
    ok(proof and "retired" in proof, "a retired host's issue closes (%s)" % proof)
    with patch.object(q, "fleet_rows", return_value={}):
        proof, why, _ = q.card_proof(it, {}, [], store=st)
    ok(proof is None, "  and card_proof routes the title there: no row read is no word (%s)" % why)
    # round 2: a run a pre-S5 claim started records its job but no lease; its own host's sweep leaves it running,
    # and stops it once the lease it named moves (a record naming the lease still meets the full comparison)
    stopped = []
    e = {"state": "running", "running_on": "laptop", "session": "s1", "job_id": "job-a", "lease_n": 4, "job": "lab.a"}
    pre = {"queue": "fleet:repo--a", "session": "s1", "queue_job_id": "job-a"}
    sname = type("S", (), {"name": "fleet"})()
    with patch.object(q, "_stop_lost_record", lambda rec, why: stopped.append(why)), \
            patch.object(q, "rec_alive", lambda r: True):
        q.sweep_reconcile_lost_leases(sname, {"repo--a": e}, [pre], "laptop")
        ok(stopped == [], "a pre-S5 run (its record names no lease) on its own live entry is left running (%s)" % stopped)
        q.sweep_reconcile_lost_leases(sname, {"repo--a": e}, [dict(pre, queue_lease_n=3)], "laptop")
        ok(len(stopped) == 1, "  a record naming an older lease is stopped (%s)" % stopped)
        q.sweep_reconcile_lost_leases(sname, {"repo--a": dict(e, session="s2")}, [pre], "laptop")
        ok(len(stopped) == 2, "  and a pre-S5 run whose entry another session holds is stopped (%s)" % stopped)
        # the landing review: RECS is read before the store's fetch; a run that ended since (its record file now
        # says ended, its end word settled the entry) is no lost lease
        rf = T / "s5-ended-record.json"
        rf.write_text(json.dumps(dict(pre, queue_lease_n=3, ended=10500)))
        q.sweep_reconcile_lost_leases(sname, {"repo--a": dict(e, state="parked")},
                                      [dict(pre, queue_lease_n=3, _record_file=str(rf))], "laptop")
        ok(len(stopped) == 2, "  a run whose record file says ended since the sweep's read is left alone (%s)" % stopped)
        rf.write_text(json.dumps(dict(pre, queue_lease_n=3)))
        q.sweep_reconcile_lost_leases(sname, {"repo--a": dict(e, state="parked")},
                                      [dict(pre, queue_lease_n=3, _record_file=str(rf))], "laptop")
        ok(len(stopped) == 3, "  and one still unended in its file is stopped (%s)" % stopped)
        own(rf).unlink()


def test_fenced_start_with_no_record():
    print("S5 landing review: a start fenced running whose launcher died before its record goes back queued")
    reset()
    seed_hosts(10000)
    own_ctx = ["--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
    e = claim_one("fenced-dead", host="laptop", at=10000)
    r = fleet().do([{"op": "start", "key": e["key"], "host": "laptop", "session": "s-fenced", "at": 10010,
                     "job_id": e["job_id"], "n": e["lease_n"]}], "start", defer=False)[0]
    assert r == "running", r
    cli("sweep", *own_ctx, host="laptop", at=10010 + 60)
    ok(entry("fenced-dead")["state"] == "running", "within START_SURE its own sweep leaves a fenced start running")
    cli("sweep", *own_ctx, host="laptop", at=10010 + q.START_SURE + 60)
    cur = entry("fenced-dead")
    ok(cur["state"] == "queued" and not cur.get("running_on") and cur.get("job_id") == e["job_id"],
       "past START_SURE, no record and no job: its own sweep hands it back queued, the same job (%s)"
       % {f: cur.get(f) for f in ("state", "running_on", "job_id")})
    # round 2: a finish's start is fenced the same way, so the same death hands it back, while no outcome is folded
    fin_spec = json.dumps({"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": True})
    rc, out, err = cli("enqueue", "--kind", "finish", "--repo", REPO, "--branch", branch("fenced-fin"),
                       "--tip", "c" * 40, "--finish", fin_spec, *CTX, host="laptop", at=20000)
    assert rc == 0, (rc, out, err)
    f0 = entry("fenced-fin")
    fleet().do([{"op": "claim", "key": f0["key"], "host": "laptop", "at": 20005,
                 "job": "org.example.claude.finish.fenced-fin", "cond": {"id": f0["id"]}}], "claim fin", defer=False)
    f1 = entry("fenced-fin")
    r = fleet().do([{"op": "start", "key": f1["key"], "host": "laptop", "session": "s-fenced-fin", "at": 20010,
                     "job_id": f1["job_id"], "n": f1["lease_n"]}], "start fin", defer=False)[0]
    assert r == "running", r
    cli("sweep", *own_ctx, host="laptop", at=20010 + q.START_SURE + 60)
    cur = entry("fenced-fin")
    ok(cur["state"] == "queued" and not cur.get("running_on"),
       "  and a fenced finish with no record and no job goes back queued too (%s)"
       % {f: cur.get(f) for f in ("state", "running_on")})
    # round 2: a finish whose waiter's outcome folded before dispatch's own `ended` is no moved lease (no salvage)
    fin = {"job_id": "j-fin", "lease_n": 2, "kind": q.FINISH, "state": "ended", "ended_at": 30000,
           "finish_result_session": "s-fin", "running_on": ""}
    a_end = types.SimpleNamespace(verb="ended", session="s-fin", finish_spec=None, outcome=None)
    ok(q._branch_word_moved(a_end, fin, "fleet:repo--fin", "laptop") is False,
       "a finish's late `ended` after its own folded outcome is not judged a moved lease")


def test_s14_remedy_waiting():
    print("S14's fix round: the remedy's waiting word through the real verb, and its bound")
    reset()
    seed_hosts(10000)
    ttl_path = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs" / "reserve-ttl"
    ttl_path.parent.mkdir(parents=True, exist_ok=True)
    ttl_path.write_text("10\n")
    e = claim_one("s14-w", host="laptop", at=10000)
    qid, jid, ln, lab = "fleet:" + e["key"], e["job_id"], e["lease_n"], e["job"]
    fleet().do([{"op": "set", "key": e["key"], "fields": {"remedy": True}}], "grant", defer=False)
    q._FRESH.clear()
    word = ["waiting", qid, "--label", lab, "--job-id", jid, "--remedy-spent", *CTX]
    rc, out, _ = cli(*word, "--lease-n", str(ln + 5), at=10010)
    cur = entry("s14-w")
    ok(rc == 3 and "moved" in out and cur["state"] == "claimed" and cur.get("remedy") is True,
       "a remedy word on a moved lease exits 3, the grant kept (%d %s)" % (rc, out.strip()))
    fleet().do([{"op": "set", "key": e["key"], "fields": {"recovery_cancel": "buildbox"}}], "recovery", defer=False)
    q._FRESH.clear()
    rc, out, _ = cli(*word, "--lease-n", str(ln), at=10020)
    cur = entry("s14-w")
    ok(rc == 3 and cur["state"] == "claimed" and cur.get("remedy") is True,
       "  and on a claim a stall is booting out (recovery_cancel) too (%d %s)" % (rc, out.strip()))
    fleet().do([{"op": "set", "key": e["key"], "fields": {"recovery_cancel": None}}], "recovered", defer=False)
    q._FRESH.clear()
    rc, out, _ = cli("waiting", qid, "--label", lab, "--job-id", jid, "--lease-n", str(ln + 5), *CTX, at=10025)
    ok(rc == 0 and "moved" in out, "  a plain waiting word keeps exit 0 (after() ignores it) (%d %s)" % (rc, out.strip()))
    rc, out, _ = cli(*word, "--lease-n", str(ln), at=10030)
    cur = entry("s14-w")
    ok(rc == 0 and cur["state"] == "waiting" and "remedy" not in cur and cur.get("remedy_at") == 10030,
       "the word taken: exit 0, waiting, the grant spent, its bound stamped (%d %s %s)"
       % (rc, out.strip(), {f: cur.get(f) for f in ("state", "remedy", "remedy_at")}))
    peer_ctx = ["--cap", "0", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(B / "dispatch")]
    cli("sweep", *peer_ctx, host="buildbox", at=10030 + 5 * 60)
    ok(entry("s14-w")["state"] == "waiting", "a peer leaves a remedy's waiting claim inside reserve-ttl")
    cli("sweep", *peer_ctx, host="buildbox", at=10030 + 11 * 60)
    cur = entry("s14-w")
    ok(cur["state"] == "queued" and "remedy" not in cur and "remedy_at" not in cur and cur.get("expiries") == 1
       and cur["history"][-1]["code"] == "reservation expired",
       "past it, a peer expires the hung remedy's claim, with no second remedy (%s)"
       % {f: cur.get(f) for f in ("state", "remedy", "remedy_at", "expiries")})
    e2 = claim_one("s14-plain", host="laptop", at=20000)
    cli("waiting", "fleet:" + e2["key"], "--label", e2["job"], "--job-id", e2["job_id"], "--lease-n", str(e2["lease_n"]),
        *CTX, at=20010)
    cli("sweep", *peer_ctx, host="buildbox", at=20010 + 60 * 60)
    ok(entry("s14-plain")["state"] == "waiting", "an after() wait (no remedy) is never expired by a peer, as before")
    # round 1 after the fix round: a remedy's stamp is its own claim's. A stalled remedy (its claimer's refuse) leaves
    # none, and the step's next claim, waiting in after(), is never expired by it
    e3 = claim_one("s14-stall", host="laptop", at=30000)
    q3 = "fleet:" + e3["key"]
    cli("waiting", q3, "--label", e3["job"], "--job-id", e3["job_id"], "--lease-n", str(e3["lease_n"]), "--remedy-spent",
        *CTX, at=30010)
    fleet().do([{"op": "refuse", "key": e3["key"], "host": "laptop", "at": 30020, "why": "stalled"}], "stall", defer=False)
    q._FRESH.clear()
    cur = entry("s14-stall")
    ok(cur["state"] == "queued" and "remedy_at" not in cur and "remedy_ttl" not in cur,
       "a stall's hand-back drops the remedy's stamp (%s)" % {f: cur.get(f) for f in ("state", "remedy_at", "remedy_ttl")})
    fleet().do([{"op": "set", "key": e3["key"], "fields": {"remedy_at": 30010}}], "an older writer's stamp", defer=False)
    q._FRESH.clear()
    fleet().do([{"op": "claim", "key": e3["key"], "host": "buildbox", "at": 40000, "job": "lab.s14s2",
                 "cond": {"id": cur["id"]}}], "claim again", defer=False)
    q._FRESH.clear()
    cur = entry("s14-stall")
    ok(cur["state"] == "claimed" and "remedy_at" not in cur, "  and a claim drops any stamp left over (%s)" % cur.get("remedy_at"))
    fleet().do([{"op": "set", "key": e3["key"], "fields": {"remedy_at": 30010}}], "an older writer's stamp", defer=False)
    q._FRESH.clear()
    cli("waiting", q3, "--label", "lab.s14s2", "--job-id", cur["job_id"], "--lease-n", str(cur["lease_n"]), *CTX,
        host="buildbox", at=40010)
    cli("sweep", *peer_ctx, host="worker2", at=40010 + 2 * 60)
    cur = entry("s14-stall")
    ok(cur["state"] == "waiting" and "remedy_at" not in cur,
       "  and the next claim's plain after() wait drops it too, so no peer expires it (%s)"
       % {f: cur.get(f) for f in ("state", "remedy_at")})
    # the claimer's own ttl bounds its remedy: a peer whose ttl is shorter waits it out
    ttl_path.write_text("30\n")
    e4 = claim_one("s14-ttl", host="laptop", at=50000)
    cli("waiting", "fleet:" + e4["key"], "--label", e4["job"], "--job-id", e4["job_id"], "--lease-n", str(e4["lease_n"]),
        "--remedy-spent", *CTX, at=50010)
    cur = entry("s14-ttl")
    ok(cur.get("remedy_ttl") == 1800, "the remedy's word stamps its claimer's reserve-ttl (%s)" % cur.get("remedy_ttl"))
    ttl_path.write_text("10\n")
    cli("sweep", *peer_ctx, host="buildbox", at=50010 + 20 * 60)
    ok(entry("s14-ttl")["state"] == "waiting",
       "a peer with a 10-minute ttl leaves a 30-minute claimer's remedy running at 20 minutes")
    cli("sweep", *peer_ctx, host="buildbox", at=50010 + 31 * 60)
    ok(entry("s14-ttl")["state"] == "queued", "  and expires it past the claimer's own 30")
    own(ttl_path).unlink()


test_r7_and_takeover()
test_fixture_races()
test_stale_info_start_retry_and_reserve_ttl()
test_uncertain_silent_card_and_shadow()
test_returning_host_stop_and_salvage()
test_stop_lost_keeps_reason_and_host_silent_closer()
test_fenced_start_with_no_record()
test_s14_remedy_waiting()
reset()
if fails:
    print("%d FAILED:\n  - %s" % (len(fails), "\n  - ".join(fails)))
    sys.exit(1)
print("all ok")

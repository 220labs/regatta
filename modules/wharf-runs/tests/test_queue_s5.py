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
  process (SIGTERM -> SIGKILL) and salvages commits to `refs/wip/<branch>--salvage-<n>-<sha[:8]>` without touching `refs/wip/<branch>` (R10).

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


def both_spellings(spec):
    """A registry's repos keyed by REPO as written and as resolved: a direct call judges the first, an entry and
    `fresh` the real path (/private/var on a Mac, where $T sits under /var)."""
    return {REPO: spec, str(Path(REPO).resolve()): spec}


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
    q._SWITCH.clear()
    q._ROWS_AT.clear()
    q._SEAT.clear()


def cli(*args, host="laptop", at=None, **env):
    e = dict(os.environ, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0", DISPATCH_QUEUE_START_PAUSE="0", **env)
    if at is not None:
        e["DISPATCH_QUEUE_NOW"] = str(at)
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, env=e, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def fleet():
    return q.Fleet(URL)


@contextlib.contextmanager
def dispatch_host(h):
    """The fixture names buildbox the dispatch host, and the no-carrier turn judges there, or on a stand-in while its
    builds lane is off: name H instead."""
    path = q.common.CONFIG / "wharf-runs/dispatch-host"
    old = path.read_bytes() if path.exists() else None
    path.write_text(h + "\n")
    try:
        yield
    finally:
        if old is None:
            path.unlink()
        else:
            path.write_bytes(old)


def seed_hosts(at=10000, names=("laptop", "buildbox", "worker2"), features=None):
    hs = q.Hosts(URL)
    for h in names:
        hs.put(h, {"at": at, "host": h, "protocol": q.LEDGER_PROTOCOL, "load": {}, "mem": {},
                   "limits": {}, "headroom": {"room": True}, "slots": {"busy": 0, "cap": 3}, "runs": [],
                   **({"features": features[h]} if features is not None else {})},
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
        if args and args[0] == "push" and not any(q.WAITING_REF in str(a) for a in args):   # a start's signal is no ask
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
    print("S5: R10 returning host self-stop (SIGTERM->SIGKILL) and salvage to refs/wip/<branch>--salvage-<n>-<sha[:8]>")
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
        want_ref = "refs/wip/%s--salvage-%d-%s" % (br, e["lease_n"], wip_sha[:8])
        got_wip = subprocess.run(["git", "--git-dir=%s" % bare, "rev-parse", "--verify", want_ref],
                                 capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        orig_wip = subprocess.run(["git", "--git-dir=%s" % bare, "rev-parse", "--verify", "refs/wip/%s" % br],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        ok(rc_sw == 0 and stub.poll() is not None and rec_after.get("lease_lost") is True
           and rec_after.get("ended") and rec_after.get("salvage_ref") == want_ref
           and rec_after.get("salvage_host") == "buildbox"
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
        want_ref2 = "refs/wip/%s--salvage-%d-%s" % (br, e2["lease_n"], wip_sha[:8])
        got_wip2 = subprocess.run(["git", "--git-dir=%s" % bare, "rev-parse", "--verify", want_ref2],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
        ok(wp.returncode == 0 and stub2.poll() is not None and rec2_after.get("lease_lost") is True
           and rec2_after.get("salvage_ref") == want_ref2 and rec2_after.get("salvage_host") == "laptop"
           and got_wip2 == wip_sha,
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


def test_vendor_repo_carry():
    print("arm-no-row: static carry verdict and sweep recovery, including resumed and owed entries")
    reset()
    feat_path = q.common.CONFIG / "wharf-runs/features"
    old_features = feat_path.read_bytes() if feat_path.exists() else None
    registry = T / "no-row-registry.json"
    rk = str(Path(REPO).resolve())   # entries and `fresh` judge the real path (/private/var on a Mac)
    registry.write_text(json.dumps({"repos": {rk: {"hosts": ["laptop", "buildbox-codex"]}},
                                    "scopes": {"shop": {"repos": [rk]}}}))
    feat_path.write_text("laptop:keep\nbuildbox-codex:codex\nbuildbox-antigravity:agy\n")
    inventory = {"laptop": ["keep"], "buildbox-codex": ["codex"], "buildbox-antigravity": ["agy"]}
    seed_hosts(names=tuple(inventory), features=inventory)
    try:
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry), DISPATCH_HOST="worker2"), dispatch_host("worker2"):
            ok(q.builder_repo_hosts(rk, ["agy"]) == [], "a vendor row carrying another repo is no carrier")
            ok(q.builder_repo_hosts(rk, ["codex"]) == ["buildbox-codex"],
               "the other vendor's explicit clone host carries the repo, with no fresh row required")
            rc, out, err = cli("fresh", "--repo", REPO, "--needs", "agy", "--carry-only")
            ok(rc == 3 and json.loads(out)["hosts"] == [], "the real carry-only CLI reports no agy carrier")
            for name, word, extra in (("no-row-draw", "neon-high:6:2099-01-01:0", {}),
                                      ("no-row-resume", "neon-high:6:2099-01-01:0",
                                       {"requeued_from": "laptop", "vendor_retry_built": True}),
                                      ("no-row-owed", "neon-high:6:2099-01-01:0",
                                       {"redraw_owed": "neon-high:6:2099-01-01:0"}),
                                      ("no-row-legacy", None, {})):
                subprocess.run(["git", "-C", REPO, "branch", branch(name)], check=True, stdin=subprocess.DEVNULL)
                rc, out, err = enqueue(name)
                assert rc == 0, (rc, out, err)
                e = entry(name)
                fields = dict(extra, needs=["agy", q.KEEP_NEED], arm_need="agy",
                              args=["--needs", "agy", "--priority", "high"], priority="high",
                              env={"DISPATCH_ARM": word, "DISPATCH_ARM_STEP": "kept:prior"},
                              prefer="laptop", nohost_since=1, inelig_laptop=1, inelig_why_laptop="laptop lacks agy")
                if word is None:
                    fields.update(env=None, args=["--needs", "agy", "--priority", "high", "--harness", "agy"])
                fleet().do([{"op": "set", "key": e["key"], "fields": fields}], "old vendor put", defer=False)
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="laptop", at=10005)
            assert rc == 0, (rc, out, err)
            ok(all(entry(n)["needs"] == ["agy", q.KEEP_NEED] and entry(n).get("arm_need") == "agy"
                   for n in ("no-row-draw", "no-row-resume", "no-row-owed", "no-row-legacy")),
               "a sweep off the dispatch host turns nothing: its registry may be an older copy")
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="worker2", at=10010)
            assert rc == 0, (rc, out, err)
            for name in ("no-row-draw", "no-row-resume", "no-row-owed", "no-row-legacy"):
                e = entry(name)
                ok(e["state"] == "queued" and e["needs"] == [q.KEEP_NEED]
                   and e["args"][:2] == ["--priority", "high"] and "--harness" not in e["args"] and not e["env"]
                   and not e.get("arm_need") and not e.get("redraw_owed") and not e.get("vendor_retry_built")
                   and e.get("nohost_since", 10010) >= 10010 and not e.get("inelig_laptop")
                   and e["priority"] == "high" and e["prefer"] == "laptop" and not q.bad_args(e),
                   "%s returns to a valid undrawn Claude road, preserving rank and preference" % name)
            legacy = entry("no-row-legacy")
            why = "vendor fallback: no builder row carries this repo for agy"
            ok(str(legacy.get("model_why")).startswith(why)
               and legacy["args"][legacy["args"].index("--model-why") + 1] == legacy["model_why"],
               "a typed vendor run's Opus pin names the no-carrier turn, never a pre-flight that did not run")
            store = fleet()
            moves = q.ref_moves(store, store.fetch())
            # The ref owns the move history; recovery must be recorded exactly once per entry.
            ok(sum("no builder row carries this repo" in m.get("why", "") for m in moves) == 4,
               "one moves-history reason per repaired entry")
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="worker2", at=10020)
            assert rc == 0, (rc, out, err)
            moves = q.ref_moves(store, store.fetch())
            ok(sum("no builder row carries this repo" in m.get("why", "") for m in moves) == 4,
               "a second sweep never repeats the turn")
            e = entry("no-row-draw")
            e.update(needs=["codex"], env={"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"})
            ok(q.vendor_no_row_op(e["key"], e, 10030) is None,
               "a carried repo with a stale or busy vendor keeps its arm without draw-override")
            e.update(needs=["agy"], env={"DISPATCH_ARM": "neon-high:6:2099-01-01:0"})
            op = q.vendor_no_row_op(e["key"], e, 10030)
            raced = dict(e, state="claimed", lease_n=e.get("lease_n", 0) + 1)
            ok(q.apply_op({e["key"]: raced}, op)[1] == "moved", "a claim racing recovery keeps its vendor lease")
            e.update(host="laptop", pin_kind="typed", pinned_why="physical device")
            op = q.vendor_no_row_op(e["key"], e, 10030)
            ok("host" not in op["fields"] and "pin_kind" not in op["fields"], "recovery grants no placement change")
            with patch.object(q, "coin_mod", side_effect=SyntaxError("buildercoin.py will not load")):
                ok(q.vendor_no_row_op(e["key"], e, 10030) is None
                   and q.redraw_op("fleet:" + e["key"], e["key"], dict(e, needs=[], env={}), 10030) is None,
                   "a coin that will not load turns nothing and stops no sweep, a plain entry never loading it")
            only = q.common.CONFIG / "wharf-runs/only"
            only.write_text("codex\n")
            try:
                ok(q.vendor_no_row_op(e["key"], e, 10030) is None, "a builder row never turns an entry: its keys are copies")
            finally:
                only.unlink()
            # an admitted row of the need's vendor whose feature is off (builder-host took it off on a failed check)
            registry.write_text(json.dumps({"repos": {rk: {"hosts": ["laptop", "buildbox-antigravity"]}},
                                            "scopes": {"shop": {"repos": [rk]}}}))
            feat_path.write_text("laptop:keep\nbuildbox-codex:codex\n")
            off = {h: {"host": h, "features": fs, "at": 10030} for h, fs in
                   (("laptop", ["keep"]), ("buildbox-codex", ["codex"]), ("buildbox-antigravity", []),
                    ("worker2", []))}
            with patch.object(q, "hosts_rows_cached", return_value=off):
                ok(q.builder_repo_hosts(rk, ["agy"]) is None and q.vendor_no_row_op(e["key"], e, 10030) is None,
                   "an admitted vendor row with its feature off is a carrier away for now, never proof of none")
                gone = dict(off, **{"buildbox-antigravity": dict(off["buildbox-antigravity"], features=["agy"])})
                registry.write_text(json.dumps({"repos": {rk: {"hosts": ["laptop"]}}, "scopes": {"shop": {"repos": [rk]}}}))
                with patch.object(q, "hosts_rows_cached", return_value=gone):
                    ok(q.builder_repo_hosts(rk, ["agy"]) == [], "a vendor row the bound leaves out still proves none")
            registry.write_text("{")
            ok(q.vendor_no_row_op(e["key"], e, 10030) is None, "an unread registry proves no missing carrier")
            # owed-redraw-host-off S3: when the dispatch host's builds lane reads off on the hosts ref, another
            # non-builder host runs vendor_no_row_op (firm, behind row_claims_vendor), and two hosts sweeping settle once
            standin_inv = {"laptop": ["keep"], "buildbox-codex": ["codex"]}
            feat_path.write_text("laptop:keep\nbuildbox-codex:codex\n")
            registry.write_text(json.dumps({"repos": {rk: {"hosts": ["laptop", "buildbox-codex"]}},
                                            "scopes": {"shop": {"repos": [rk]}}}))
            subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], check=True)
            seed_hosts(names=tuple(standin_inv), features=standin_inv)
            reseed_off = lambda tag: fleet().do([{"op": "set", "key": e["key"],
                                                  "fields": {"id": "no-row-off-" + tag, "state": "queued",
                                                             "host": "", "pin_kind": "", "pinned_why": None,
                                                             "needs": ["agy", q.KEEP_NEED], "arm_need": "agy",
                                                             "args": ["--needs", "agy"],
                                                             "env": {"DISPATCH_ARM": "neon-high:6:2099-01-01:0"},
                                                             "redraw_owed": "neon-high:6:2099-01-01:0",
                                                             "redraw_owed_at": 1, "owed_rounds": 1}}],
                                                "reseed for switched-off dispatch host", defer=False)
            reseed_off("1")
            # lane on (finishes off only): laptop's sweep leaves it alone
            rc, out, err = cli("switch", "off", "worker2", "--lane", "finishes", host="laptop")
            assert rc == 0, (rc, out, err)
            q._SWITCH.clear(); q._SEAT.clear(); q._ROWS_AT.clear()
            with patch.dict(os.environ, DISPATCH_HOST="laptop"):
                ok(not q.carry_judge_here(), "finishes-only off on dispatch host leaves carry_judge_here False on peer")
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="laptop", at=10035)
            assert rc == 0, (rc, out, err)
            ok(entry("no-row-draw")["needs"] == ["agy", q.KEEP_NEED],
               "finishes-only off on dispatch host: peer sweep leaves missing-carrier entry untouched")
            # builds lane off on dispatch host: two stand-ins sweeping settle once, firm
            rc, out, err = cli("switch", "off", "worker2", "--lane", "builds", host="laptop")
            assert rc == 0, (rc, out, err)
            q._SWITCH.clear(); q._SEAT.clear(); q._ROWS_AT.clear()
            cur_off = fleet().entries()[e["key"]]
            with patch.dict(os.environ, DISPATCH_HOST="laptop"):
                ok(not q.carry_judge_here(), "carry_judge_here stays False on peer even with builds lane off")
                op_a = q.vendor_no_row_op(e["key"], cur_off, 10040)
            with patch.dict(os.environ, DISPATCH_HOST="otherbox"):
                op_b = q.vendor_no_row_op(e["key"], cur_off, 10041)
            ok(op_a is not None and op_a.get("firm") is True and op_b is not None and op_b.get("firm") is True,
               "two stand-in sweeps both prepare firm missing-carrier ops")
            with patch.dict(os.environ, DISPATCH_HOST="laptop"):
                r_a = fleet().do([op_a], "no-row by laptop", defer=False)
                r_b = fleet().do([op_b], "no-row by otherbox", defer=False)
            settled = fleet().entries()[e["key"]]
            ok(r_a == ["set"] and r_b == ["moved"] and settled["needs"] == [q.KEEP_NEED]
               and "DISPATCH_ARM" not in settled["env"] and settled.get("redraw_owed") is None and not q.bad_args(settled),
               "concurrent missing-carrier sweeps settle once (%s, %s)" % (r_a, r_b))
            # torn switch file leaves today's rule: laptop turns nothing
            reseed_off("2")
            g = ["git", "--git-dir=%s" % URL]
            blob = subprocess.run(g + ["hash-object", "-w", "--stdin"], input=b"{torn", capture_output=True, check=True).stdout.decode().strip()
            # the seeded host rows stay: the switch file alone is torn, so nothing but the seat holds the entry
            kept = [x for x in subprocess.run(g + ["ls-tree", q.HOSTS_REF], capture_output=True, text=True,
                                              check=True).stdout.splitlines() if x.split("\t", 1)[1] != q.SWITCH_FILE]
            tree = subprocess.run(g + ["mktree"], input="\n".join(kept + ["100644 blob %s\t%s" % (blob, q.SWITCH_FILE)]) + "\n",
                                  capture_output=True, text=True, check=True).stdout.strip()
            commit = subprocess.run(g + ["commit-tree", tree, "-m", "torn switch"], capture_output=True, text=True, check=True).stdout.strip()
            subprocess.run(g + ["update-ref", q.HOSTS_REF, commit], check=True)
            q._SWITCH.clear(); q._SEAT.clear(); q._ROWS_AT.clear()
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="laptop", at=10045)
            assert rc == 0, (rc, out, err)
            ok(entry("no-row-draw")["needs"] == ["agy", q.KEEP_NEED],
               "torn switch: peer sweep leaves missing-carrier entry untouched")
            q.Hosts(URL).fetch()
            q._SWITCH.clear(); q._SEAT.clear(); q._ROWS_AT.clear()
            with patch.dict(os.environ, DISPATCH_HOST="laptop"):
                ok(q.hosts_rows_cached() and q.builder_repo_hosts(rk, ["agy"]) == [] and q.row_claims_vendor(rk, "agy") is False
                   and q.vendor_no_row_op(e["key"], entry("no-row-draw"), 10046) is None,
                   "  the torn switch alone holds it: the rows read and refuse the repo")
            # restore clean hosts ref, switch worker2 builds off, and verify real cli("sweep") on laptop settles it
            subprocess.run(g + ["update-ref", "-d", q.HOSTS_REF], check=True)
            seed_hosts(names=tuple(standin_inv), features=standin_inv)
            rc, out, err = cli("switch", "off", "worker2", host="laptop")
            assert rc == 0, (rc, out, err)
            hook("exit 1\n")
            cli("sweep", *CTX, "--cap", "0", host="laptop", at=10048)
            own(HOOK).unlink()
            dropped = [x["event"] for x in events() if x["event"].endswith("-dropped") and e["key"] in str(x.get("key"))]
            ok(dropped[-1:] == ["no-carrier-dropped"] and entry("no-row-draw")["needs"] == ["agy", q.KEEP_NEED],
               "a turn the home refused is dropped under its own word, the entry left for the next sweep (got %s)" % dropped)
            moves_before = sum("no builder row carries this repo" in m.get("why", "") for m in q.ref_moves(fleet(), fleet().fetch()))
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="laptop", at=10050)
            assert rc == 0, (rc, out, err)
            got_cli = entry("no-row-draw")
            ok(got_cli["needs"] == [q.KEEP_NEED] and "DISPATCH_ARM" not in got_cli["env"] and not got_cli.get("redraw_owed"),
               "real cli sweep on laptop settles missing-carrier entry when worker2 is switched off")
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="otherbox", at=10055)
            assert rc == 0, (rc, out, err)
            moves_after = sum("no builder row carries this repo" in m.get("why", "") for m in q.ref_moves(fleet(), fleet().fetch()))
            ok(moves_after == moves_before + 1, "second peer sweep adds no duplicate move (%d -> %d)" % (moves_before, moves_after))
            # and a builder row sweeping via CLI while worker2 is off still turns nothing
            only.write_text("codex\n")
            try:
                reseed_off("3")
                rc, out, err = cli("sweep", *CTX, "--cap", "0", host="laptop", at=10060)
                assert rc == 0, (rc, out, err)
                ok(entry("no-row-draw")["needs"] == ["agy", q.KEEP_NEED],
                   "builder row CLI sweep turns nothing even while dispatch host is switched off")
            finally:
                only.unlink()
    finally:
        if old_features is None:
            feat_path.unlink()
        else:
            feat_path.write_bytes(old_features)


def test_inherited_partial_inventory():
    print("arm-no-row fix round: cached candidates cannot prove an inherited fleet complete")
    reset()
    feat_path = q.common.CONFIG / "wharf-runs/features"
    old_features = feat_path.read_bytes() if feat_path.exists() else None
    registry = T / "inherited-inventory-registry.json"
    key = q.common.repo_key(REPO)
    registry.write_text(json.dumps({"repos": {key: {"github": "example/shop"}},
                                    "scopes": {"shop": {"repos": [key]}}}))
    try:
        for own, peer, need, word in (("buildbox-codex", "buildbox-antigravity", "agy", "neon-high:6:2099-01-01:0"),
                                      ("buildbox-antigravity", "buildbox-codex", "codex", "gpt-big:3:2099-01-01:0")):
            feat_path.write_text(own + ":" + ("codex" if need == "agy" else "agy") + "\n")
            e = {"id": own, "state": "queued", "repo": REPO, "needs": [need], "arm_need": need,
                 "env": {"DISPATCH_ARM": word}, "args": ["--needs", need]}
            with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry), DISPATCH_HOST=own), dispatch_host(own):
                q.berth_candidates(REPO, own)  # load the real berth parser
                berth = q._BERTH[0]
                ok(not q.common.config_lines("lighthouse/hosts"), "no independent fleet roster is configured")
                for present in (False, True):
                    names = {"laptop": [], "buildbox": [], own: ["codex" if need == "agy" else "agy"]}
                    if present:
                        names[peer] = [need]
                    rows = {h: {"host": h, "features": fs, "at": berth.time.time(),
                                "builder": h.endswith(berth.BUILDER_SUFFIXES)} for h, fs in names.items()}
                    response = subprocess.CompletedProcess([], 0, json.dumps({"rows": rows, "retired": {}}), "")
                    # Feed the real cached-response parser, rather than patching its candidates or fleet list.
                    with patch.object(q, "hosts_rows_cached", return_value=rows), \
                            patch.object(berth, "subprocess", types.SimpleNamespace(run=lambda *a, **kw: response)), \
                            patch.object(berth, "_REF_HOSTS", {}), patch.object(berth, "_REF_HELD", {}):
                        candidates, why = q.berth_candidates(REPO, own)
                        ok((peer in candidates) == present and why["hosts"] is None and why["berths"] is None,
                           "%s: the cached peer alone determines inherited membership (%s)" % (own, present))
                        ok(q.builder_repo_hosts(REPO, [need]) is None,
                           "%s: a rule that leaves builders on an inherited fleet proves no absence (%s)" % (own, present))
                        ok(q.vendor_no_row_op("key", e, 10010) is None,
                           "%s: recovery preserves the inherited peer's arm and need (%s)" % (own, present))
                        with patch.object(q, "hosts_rows_cached", side_effect=AssertionError("read")):
                            ok(q.builder_repo_hosts(REPO, [need]) is None,
                               "%s: an unbounded verdict reads no cached inventory (a sweep asks per entry)" % own)
                        # the issue's shape: berth's own rule keeps the vendor's builder rows off this open repo
                        rule = ("antigravity_takes", lambda key: False) if need == "agy" else \
                            ("builder_takes", lambda key, reg: False)
                        with patch.object(berth, *rule):
                            got = q.builder_repo_hosts(REPO, [need])
                            ok(got == [], "%s: the rule's bar proves no carrier, its own vendor's rows never "
                               "carrying the repo however the cache holds them (%s: %s)" % (own, present, got))
                            op = q.vendor_no_row_op("key", e, 10010)
                            ok(op is not None and op["fields"]["needs"] == [] and "DISPATCH_ARM" not in op["fields"]["env"],
                               "%s: the sweep turns the barred repo's entry to Claude (%s)" % (own, present))
                            # a pin to a builder row keeps its wait (typed, by login, or held by the worktree's work, no
                            # kind): turned, no Claude run could start there
                            for kind, held_why in (("typed", None), ("login", None), ("", "diverged work: 2 commits")):
                                pinned = dict(e, host=peer, pin_kind=kind, pinned_why=held_why)
                                ok(q.vendor_no_row_op("key", pinned, 10010) is None,
                                   "%s: a %s pin to builder row %s is never turned (%s)"
                                   % (own, kind or "held", peer, present))
                            # a plain host declaring the need that candidates leave out (a row past berth's freshness
                            # bound) may claim once back: unknown, never no carrier
                            stale = dict(rows, oldbox={"host": "oldbox", "features": [need], "at": 0, "builder": False})
                            with patch.object(q, "hosts_rows_cached", return_value=stale):
                                ok(q.builder_repo_hosts(REPO, [need]) is None,
                                   "%s: a plain carrier candidates leave out proves no absence (%s)" % (own, present))
                            # a dispatch-host key that does not read is no unset key: every host would judge
                            dh = q.common.CONFIG / "wharf-runs/dispatch-host"
                            kept = dh.read_bytes()
                            for shape, write in (("is not UTF-8", lambda: dh.write_bytes(b"\xff\xfe\n")),
                                                 ("is a dangling link", lambda: dh.symlink_to(T / "no-such-host-key"))):
                                dh.unlink()
                                write()
                                try:
                                    ok(q.vendor_no_row_op("key", e, 10010) is None,
                                       "%s: a dispatch-host key that %s turns nothing (%s)" % (own, shape, present))
                                finally:
                                    dh.unlink()
                                    dh.write_bytes(kept)
                            with patch.object(q, "hosts_rows_cached", return_value={}):
                                ok(q.builder_repo_hosts(REPO, [need]) is None,
                                   "%s: the bar with no cached inventory is still unknown (a plain host may carry)" % own)
                        # a rule that failed closed on an unread tenancy file is no bar (arm-no-row's landing review)
                        tenants = q.common.CONFIG / "lighthouse/tenants.json"
                        tenants.parent.mkdir(parents=True, exist_ok=True)
                        tenants.write_text("{")
                        try:
                            with patch.object(berth, "_AGY_HELD", []):
                                ok(berth.builder_takes(q.common.repo_key(REPO), q.common.read_registry()[0]) is False
                                   and q.builder_repo_hosts(REPO, [need]) is None
                                   and q.vendor_no_row_op("key", e, 10010) is None,
                                   "%s: an unread tenancy keeps builders off candidates, yet proves no absence (%s)"
                                   % (own, present))
                        finally:
                            tenants.unlink()
                        # a confinement of nothing (a shape that did not read, or every row parked) and a vault key
                        # that does not read are fail-closed answers too, never a bar (the landing's narrow round)
                        vault = q.common.CONFIG / "lighthouse/vault"
                        for shape, write in ((need == "agy" and "a confined that is no object",
                                              lambda: tenants.write_text(json.dumps({"t-a": {"confined": "oops"}}))),
                                             ("a vault key that is not UTF-8", lambda: vault.write_bytes(b"\xff\xfe\n")),
                                             # a tenant holding the repo beside the vault: read as no vault, it is
                                             # another's, the bar
                                             ("a vault key that is a dangling link",
                                              lambda: (tenants.write_text(json.dumps({"tenant-aaaaaaaa": {"repos": [
                                                  "vaultrepo", q.common.repo_key(REPO)]}})),
                                                  vault.symlink_to(T / "no-such-vault")))):
                            if not shape:
                                continue
                            write()
                            try:
                                with patch.object(berth, "_AGY_HELD", []):
                                    ok(q.builder_repo_hosts(REPO, [need]) is None
                                       and q.vendor_no_row_op("key", e, 10010) is None,
                                       "%s: %s proves no absence (%s)" % (own, shape, present))
                            finally:
                                for f in (tenants, vault):
                                    if os.path.lexists(f):
                                        f.unlink()
                        # no registry file on the dispatch host says nothing of the builder rows' copies: no bar
                        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(T / "no-such-registry.json")):
                            ok(q.builder_repo_hosts(REPO, [need]) is None
                               and q.vendor_no_row_op("key", e, 10010) is None,
                               "%s: a registry file that is not there proves no absence (%s)" % (own, present))
                        if need == "agy":
                            # a parked login, or a confinement label that does not read, narrows the routing for
                            # now: a wait, never a bar; with every login on and every label read, the bar stands
                            accounts = q.common.CONFIG / "lighthouse/accounts.json"
                            old_accounts = accounts.read_bytes() if accounts.exists() else None
                            agy_rows = [{"label": "agy-1", "provider": "antigravity"},
                                        {"label": "agy-2", "provider": "antigravity"}]
                            rk = q.common.repo_key(REPO)
                            for shape, rows_, confined, want in (
                                    ("one login parked", [agy_rows[0], dict(agy_rows[1], enabled=False)],
                                     {"agy-1": ["elsewhere"]}, None),
                                    ("a label that is no list", agy_rows, {"agy-1": ["elsewhere"], "agy-2": "oops"}, None),
                                    ("a label with an absolute entry", agy_rows,
                                     {"agy-1": ["elsewhere"], "agy-2": ["/abs"]}, None),
                                    ("every login on, every label read", agy_rows,
                                     {"agy-1": ["elsewhere"], "agy-2": ["elsewhere"]}, False)):
                                if want is False and not (B / "yard-node").is_file():
                                    # berth reads the tenancy rule from yard-node, which is not public: with none it
                                    # fails closed (None), so no verdict of absence stands in the published tree
                                    print("  SKIP %s: %s reads %s (%s): yard-node is not in this tree" % (own, shape, want, present))
                                    continue
                                accounts.write_text(json.dumps({"accounts": rows_}))
                                tenants.write_text(json.dumps({"t-a": {"confined": confined}}))
                                try:
                                    with patch.object(berth, "_AGY_HELD", []):
                                        got = berth.builder_takes_read(rk, q.common.read_registry()[0], True)
                                        ok(got is want and (want is False or (
                                            q.builder_repo_hosts(REPO, [need]) is None
                                            and q.vendor_no_row_op("key", e, 10010) is None)),
                                           "%s: %s reads %s (%s)" % (own, shape, want, present))
                                finally:
                                    tenants.unlink()
                                    if old_accounts is None:
                                        accounts.unlink()
                                    else:
                                        accounts.write_bytes(old_accounts)
                        with patch.object(berth, *rule):
                            if present:
                                plain = dict(rows, laptop=dict(rows["laptop"], features=[need]))
                                with patch.object(q, "hosts_rows_cached", return_value=plain):
                                    ok(q.builder_repo_hosts(REPO, [need]) == ["laptop"],
                                       "%s: a plain host declaring the need still carries the barred repo" % own)
    finally:
        if old_features is None:
            feat_path.unlink()
        else:
            feat_path.write_bytes(old_features)


def test_custom_host_inventory():
    print("arm-no-row review: an explicit custom builder needs its own inventory row")
    reset()
    feat_path = q.common.CONFIG / "wharf-runs/features"
    old_features = feat_path.read_bytes() if feat_path.exists() else None
    registry = T / "custom-host-registry.json"
    registry.write_text(json.dumps({"repos": both_spellings({"hosts": ["laptop", "Vendorbox"]}), "scopes": {}}))
    feat_path.write_text("laptop:keep\n")
    seed_hosts(names=("laptop",), features={"laptop": ["keep"]})
    e = {"id": "custom-host", "state": "queued", "repo": REPO, "needs": ["codex"], "arm_need": "codex",
         "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}, "args": ["--needs", "codex"]}
    try:
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry), DISPATCH_HOST="laptop"), dispatch_host("laptop"):
            candidates, why = q.berth_candidates(REPO, "laptop")
            ok(candidates == ["laptop"] and "Vendorbox" in why["hosts"],
               "the real berth parser filters out the explicitly allowed custom peer")
            ok("vendorbox" in q.berth_candidates(REPO, "vendorbox")[0],
               "the custom host's own berth judgement admits it")
            rows = {"laptop": {"host": "laptop", "features": ["keep"]}}
            with patch.object(q, "hosts_rows_cached", return_value=rows):
                ok(q.builder_repo_hosts(REPO, ["codex"]) is None,
                   "a missing explicit custom-host row makes absence unknown")
                ok(q.redraw_op("fleet:custom-host", "custom-host", e, 10010) is None,
                   "recovery preserves the arm and need while the custom host's row is missing")
                rows["vendorbox"] = {"host": "vendorbox", "features": ["codex"]}
                ok(q.builder_repo_hosts(REPO, ["codex"]) == ["vendorbox"]
                   and q.vendor_no_row_op("custom-host", e, 10010) is None,
                   "the cached custom-host row proves carry and preserves its vendor arm")
                rows["vendorbox"]["features"] = []
                ok(q.builder_repo_hosts(REPO, ["codex"]) == []
                   and q.vendor_no_row_op("custom-host", e, 10010) is not None,
                   "complete explicit-policy coverage still permits proven no-carrier recovery")
    finally:
        if old_features is None:
            feat_path.unlink()
        else:
            feat_path.write_bytes(old_features)


def test_malformed_arm_need():
    print("arm-no-row review: malformed arm_need cannot abort recovery or the sweep's claim pass")
    reset()
    feat_path = q.common.CONFIG / "wharf-runs/features"
    old_features = feat_path.read_bytes() if feat_path.exists() else None
    registry = T / "malformed-need-registry.json"
    registry.write_text(json.dumps({"repos": both_spellings({"hosts": ["laptop"]}), "scopes": {}}))
    feat_path.write_text("laptop:keep\n")
    seed_hosts(names=("laptop",), features={"laptop": ["keep"]})
    try:
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry)), dispatch_host("laptop"):
            for name, more in (("malformed-arm-need", ()), ("valid-beside-bad-need", ("--priority", "high"))):
                subprocess.run(["git", "-C", REPO, "branch", branch(name)], check=True, stdin=subprocess.DEVNULL)
                rc, out, err = enqueue(name, *more)
                assert rc == 0, (rc, out, err)
            cur = entry("malformed-arm-need")
            fields = {"arm_need": ["agy"], "needs": ["agy", q.KEEP_NEED], "args": ["--needs", "agy"],
                      "env": {"DISPATCH_ARM": "neon-high:6:2099-01-01:0"}}
            fleet().do([{"op": "set", "key": cur["key"], "fields": fields}], "malformed arm need", defer=False)
            malformed = entry("malformed-arm-need")
            op = q.redraw_op("fleet:" + cur["key"], cur["key"], malformed, 10010)
            ok(op is not None and op["fields"]["arm_need"] is None and op["fields"]["needs"] == [q.KEEP_NEED],
               "real redraw safely recovers an orphan whose arm_need is a list")
            rc, out, err = cli("sweep", *CTX, "--cap", "1", at=10010)
            ok(rc == 0 and entry("valid-beside-bad-need")["state"] == "claimed",
               "the real sweep reaches and claims valid queued work beside the malformed entry (%s %s %s)"
               % (rc, out, err))
            got = entry("malformed-arm-need")
            ok(got["state"] == "queued" and got["needs"] == [q.KEEP_NEED] and not got.get("arm_need")
               and not got.get("env") and not q.bad_args(got),
               "the same sweep leaves the recovered orphan on a valid Claude road (%s)"
               % {f: got.get(f) for f in ("state", "needs", "arm_need", "env")})
    finally:
        if old_features is None:
            feat_path.unlink()
        else:
            feat_path.write_bytes(old_features)


def test_partial_inventory_and_malformed_arms():
    print("arm-no-row review: builder inventories and malformed arms cannot remove peer arms or stop the sweep")
    reset()
    feat_path = q.common.CONFIG / "wharf-runs/features"
    old_features = feat_path.read_bytes() if feat_path.exists() else None
    registry = T / "partial-inventory-registry.json"
    inventory = {"laptop": ["keep"], "buildbox-codex": ["codex"], "buildbox-antigravity": ["agy"]}
    seed_hosts(names=tuple(inventory), features=inventory)
    try:
        for own, peer, need, word in (("buildbox-codex", "buildbox-antigravity", "agy", "neon-high:6:2099-01-01:0"),
                                      ("buildbox-antigravity", "buildbox-codex", "codex", "gpt-big:3:2099-01-01:0")):
            feat_path.write_text(own + ":" + inventory[own][0] + "\n")
            registry.write_text(json.dumps({"repos": both_spellings({"hosts": [peer]}), "scopes": {}}))
            e = {"id": own, "state": "queued", "repo": REPO, "needs": [need], "arm_need": need,
                 "env": {"DISPATCH_ARM": word}, "args": ["--needs", need]}
            with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry)), dispatch_host(own):
                ok(dict(q.features()) == {own: set(inventory[own])}, "the builder's real parser reads its own row only")
                with patch.object(q, "hosts_rows_cached", return_value={}):
                    ok(q.builder_repo_hosts(REPO, [need]) is None and q.vendor_no_row_op("key", e, 10010) is None,
                       "%s: no cached inventory means unknown, preserving the omitted peer's arm" % own)
                incomplete = {h: {"host": h, "features": fs} for h, fs in inventory.items() if h != peer}
                with patch.object(q, "hosts_rows_cached", return_value=incomplete):
                    ok(q.builder_repo_hosts(REPO, [need]) is None,
                       "a cached inventory missing an allowed peer cannot prove absence")
                ok(q.builder_repo_hosts(REPO, [need]) == [peer] and q.vendor_no_row_op("key", e, 10010) is None,
                   "%s: the fleet snapshot supplies the omitted peer's feature declaration" % own)
                s = fleet()
                s.do([{"op": "put", "key": own, "entry": dict(e, key=own, branch=branch(own), queued_at=10000,
                                                              put_at=10000, priority="normal")}], "old peer build", defer=False)
                rc, out, err = cli("sweep", *CTX, "--cap", "0", host=own, at=10010)
                assert rc == 0, (rc, out, err)
                got = s.entries()[own]
                ok(got["env"]["DISPATCH_ARM"] == word and got["needs"] == [need],
                   "%s: a real builder sweep preserves its peer-vendor build" % own)
        reset()
        feat_path.write_text("laptop:keep\n")
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry)), dispatch_host("laptop"):
            registry.write_text(json.dumps({"repos": both_spellings({"hosts": ["laptop"]}), "scopes": {}}))
            for name, arm in (("malformed-list", [1]), ("malformed-number", 7), ("valid-beside-malformed", "")):
                rc, out, err = enqueue(name)
                assert rc == 0, (rc, out, err)
                if arm:
                    cur = entry(name)
                    op = {"op": "set", "key": cur["key"], "fields": {"env": {"DISPATCH_ARM": arm}}}
                    fleet().do([op], "malformed older entry", defer=False)
                    malformed = entry(name)
                    ok(q.redraw_op("fleet:" + cur["key"], cur["key"], malformed, 10010) is None,
                       "%s: recovery skips the malformed arm before decoding it" % name)
            rc, out, err = cli("sweep", *CTX, "--cap", "1", at=10010)
            ok(rc == 0 and entry("valid-beside-malformed")["state"] == "claimed",
               "the real sweep skips both malformed entries and reaches its claim pass (%s %s)" % (out, err))
    finally:
        if old_features is None:
            feat_path.unlink()
        else:
            feat_path.write_bytes(old_features)


def test_stand_in_older_registry():
    print("owed-redraw-host-off S3: stand-in no-carrier turn defers to claiming, mute, torn or pinned rows")
    reset()
    feat_path = q.common.CONFIG / "wharf-runs/features"
    saved = {p: (p.read_bytes() if p.exists() else None) for p in (feat_path,)}
    p_repo = own(q.common.PROJECTS / "carry-repo")
    registry = T / "standin-older-registry.json"
    feat_path.write_text("laptop:keep\nworker2:keep\nbuildbox-codex:codex\nbuildbox-antigravity:agy\n")
    if p_repo.exists():
        shutil.rmtree(own(p_repo))
    p_repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(p_repo)], check=True, stdin=subprocess.DEVNULL)
    (p_repo / "README").write_text("x\n")
    subprocess.run(["git", "-C", str(p_repo), "add", "README"], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(p_repo), "commit", "-qm", "init"], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", str(p_repo), "branch", branch("standin-old-1")], check=True, stdin=subprocess.DEVNULL)

    def seed_rows(agy_claims, agy_feats=("agy",), extra=None):
        hs = q.Hosts(URL)
        agy_row = {"features": list(agy_feats), "builder": True}
        if agy_claims is not None:
            agy_row.update(claims=list(agy_claims), claims_pinned=[])
        rows = [
            ("laptop", {"features": ["keep"]}),
            ("worker2", {"features": ["keep"]}),
            ("buildbox", {"features": ["keep"]}),
            ("buildbox-codex", {"features": ["codex"], "claims": ["other"], "claims_pinned": []}),
            ("buildbox-antigravity", agy_row),
        ]
        for h, row in list(rows) + list((extra or {}).items()):
            hs.put(h, dict(row, host=h, at=10000, protocol=q.LEDGER_PROTOCOL, load={}, mem={}, limits={},
                           headroom={"room": True}, slots={"busy": 0, "cap": 3}, runs=[]), refresh=False)
        q._SWITCH.clear()
        q._SEAT.clear()
        q._ROWS_AT.clear()
        if q._BERTH:
            q._BERTH[0]._REF_HOSTS.clear()

    def seed_entry(owed=False, host="", pin_kind="", pinned_why=None):
        fields = {"id": "standin-old-id", "state": "queued", "host": host, "pin_kind": pin_kind,
                  "pinned_why": pinned_why, "needs": ["agy", q.KEEP_NEED], "arm_need": "agy",
                  "args": ["--needs", "agy"], "env": {"DISPATCH_ARM": "neon-high:6:2099-01-01:0"}}
        if owed:
            fields.update({"redraw_owed": "neon-high:6:2099-01-01:0", "redraw_owed_at": 10000, "owed_rounds": 1})
        else:
            fields.update({"redraw_owed": None, "redraw_owed_at": None, "owed_rounds": 0})
        fleet().do([{"op": "set", "key": ek, "fields": fields}],
                   "seed stand-in old-registry entry", defer=False)

    try:
        rc, out, err = cli("enqueue", "--repo", str(p_repo), "--branch", branch("standin-old-1"), *CTX, host="worker2", at=10000)
        assert rc == 0, (rc, out, err)
        ek = next(k for k, v in fleet().entries().items() if v.get("branch") == branch("standin-old-1"))
        seed_entry(owed=False)
        seed_rows(["carry-repo"])
        rc, out, err = cli("switch", "off", "worker2", "--lane", "builds", host="laptop")
        assert rc == 0, (rc, out, err)
        q._SWITCH.clear(); q._SEAT.clear(); q._ROWS_AT.clear()
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry), DISPATCH_HOST="laptop"), dispatch_host("worker2"):
            # Older registry on stand-in omits buildbox-antigravity from the repo's hosts
            registry.write_text(json.dumps({"repos": {"carry-repo": {"hosts": ["laptop", "buildbox-codex"]}},
                                            "scopes": {"shop": {"repos": ["carry-repo"]}}}))
            cur = fleet().entries()[ek]
            ok(q.builder_repo_hosts("carry-repo", ["agy"]) == [],
               "stand-in's older registry sees no carrier in builder_repo_hosts")
            ok(q.row_claims_vendor("carry-repo", "agy") is True and q.vendor_no_row_op(ek, cur, 10010) is None,
               "stand-in leaves missing-carrier entry alone while agy builder's row claims carry-repo")
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="laptop", at=10015)
            assert rc == 0, (rc, out, err)
            kept = fleet().entries()[ek]
            ok(kept["needs"] == ["agy", q.KEEP_NEED] and kept["env"].get("DISPATCH_ARM") == "neon-high:6:2099-01-01:0",
               "real stand-in CLI sweep preserves vendor arm when builder's row claims carry-repo")
            seed_rows(["carry-repo"], agy_feats=())
            ok(q.row_claims_vendor("carry-repo", "agy") is True
               and q.vendor_no_row_op(ek, fleet().entries()[ek], 10016) is None,
               "stand-in also defers to a builder row whose feature is momentarily off while its claims keep carry-repo")
            # Older registry on stand-in lacks carry-repo entirely ('is in no scope')
            seed_rows(["carry-repo"])
            registry.write_text(json.dumps({"repos": {}, "scopes": {"shop": {"repos": ["other"]}}}))
            cur = fleet().entries()[ek]
            ok(q.vendor_no_row_op(ek, cur, 10020) is None,
               "stand-in leaves build alone on old registry lacking repo when builder row claims it")
            rc, out, err = cli("sweep", *CTX, "--cap", "0", host="laptop", at=10025)
            assert rc == 0, (rc, out, err)
            still = fleet().entries()[ek]
            ok(still["needs"] == ["agy", q.KEEP_NEED] and still["env"].get("DISPATCH_ARM") == "neon-high:6:2099-01-01:0",
               "real stand-in CLI sweep keeps vendor arm when registry lacks repo")
            # Dispatch host's own registry decides there, overriding stale builder claims
            registry.write_text(json.dumps({"repos": {"carry-repo": {"hosts": ["laptop", "buildbox-codex"]}},
                                            "scopes": {"shop": {"repos": ["carry-repo"]}}}))
            with patch.dict(os.environ, DISPATCH_HOST="worker2"):
                op_dh = q.vendor_no_row_op(ek, cur, 10030)
                ok(op_dh is not None and not op_dh.get("firm") and op_dh["fields"]["needs"] == [q.KEEP_NEED]
                   and "DISPATCH_ARM" not in op_dh["fields"]["env"],
                   "dispatch host turns missing-carrier entry even when stale builder row still claims carry-repo")
            # Stand-in turns when builder row refuses carry-repo, or when claiming builder row is retired
            seed_rows(["other"])
            op_unclaimed = q.vendor_no_row_op(ek, cur, 10040)
            ok(q.row_claims_vendor("carry-repo", "agy") is False and op_unclaimed is not None
               and op_unclaimed.get("firm") is True and op_unclaimed["fields"]["needs"] == [q.KEEP_NEED]
               and "DISPATCH_ARM" not in op_unclaimed["fields"]["env"],
               "stand-in turns build (firm) when builder row on hosts ref refuses carry-repo")
            seed_rows(["carry-repo"])
            fleet().do([{"op": "retire", "host": "buildbox-antigravity",
                         "record": {"retired": True, "at": 10045, "who": "owner", "from": "worker2", "why": "offline"}}],
                       "retire agy builder", defer=False)
            op_ret = q.vendor_no_row_op(ek, cur, 10050)
            ok(q.row_claims_vendor("carry-repo", "agy") is False and op_ret is not None and op_ret.get("firm") is True
               and op_ret["fields"]["needs"] == [q.KEEP_NEED] and "DISPATCH_ARM" not in op_ret["fields"]["env"],
               "stand-in turns build (firm) when only claiming builder row is retired")
            unret = fleet().do([{"op": "unretire", "host": "buildbox-antigravity",
                                 "record": {"retired": False, "at": 10052, "who": "owner", "from": "worker2", "why": "back"}}],
                               "unretire agy builder", defer=False)
            assert unret == ["unretired"], unret
            # Three-valued unknown cases: torn retirement register, no rows, mute row (no claims), torn vendor row
            seed_rows(["other"])
            with patch.object(q, "retirement_view", side_effect=q.Torn("torn register")):
                ok(q.row_claims_vendor("carry-repo", "agy") is None and q.vendor_no_row_op(ek, cur, 10055) is None,
                   "torn retirement register gives None and leaves build alone on stand-in")
            with patch.object(q, "hosts_rows_cached", return_value={}), \
                    patch.object(q, "builder_repo_hosts", return_value=[]):
                ok(q.row_claims_vendor("carry-repo", "agy") is None and q.vendor_no_row_op(ek, cur, 10056) is None,
                   "no rows gives None and leaves build alone on stand-in")
            seed_rows(None)
            ok(q.row_claims_vendor("carry-repo", "agy") is None and q.vendor_no_row_op(ek, cur, 10057) is None,
               "builder row publishing no claims gives None and leaves build alone on stand-in")
            torn_rows = dict(q.hosts_rows_cached(), **{"buildbox-antigravity": None})
            with patch.object(q, "hosts_rows_cached", return_value=torn_rows), \
                    patch.object(q, "builder_repo_hosts", return_value=[]):
                ok(q.row_claims_vendor("carry-repo", "agy") is None and q.vendor_no_row_op(ek, cur, 10058) is None,
                   "torn vendor builder row gives None and leaves build alone on stand-in")
            # Build pinned to a host with no builder suffix is left where that host's row holds carry-repo in claims_pinned
            seed_rows(["other"], extra={"custombox": {"features": ["agy"], "claims": [], "claims_pinned": ["carry-repo"]}})
            pinned_e = dict(cur, host="custombox", pin_kind="typed", pinned_why="local device")
            ok(q.row_claims_vendor("carry-repo", "agy", "custombox") is True
               and q.vendor_no_row_op(ek, pinned_e, 10060) is None,
               "build pinned to non-builder-suffix host is left where its row holds repo in claims_pinned")
            op_unpinned = q.vendor_no_row_op(ek, cur, 10061)
            # that host's vendor feature off for now: its claim still holds the build, and a plain host's row never does
            seed_rows(["other"], extra={"custombox": {"features": [], "claims": [], "claims_pinned": ["carry-repo"]}})
            ok(q.row_claims_vendor("carry-repo", "agy", "custombox") is True
               and q.vendor_no_row_op(ek, pinned_e, 10062) is None,
               "build pinned to a non-builder-suffix host is left while that host's vendor feature is off")
            seed_rows(["other"], extra={"custombox": {"features": []}})
            ok(q.row_claims_vendor("carry-repo", "agy", "custombox") is False
               and (q.vendor_no_row_op(ek, pinned_e, 10063) or {}).get("firm") is True,
               "build pinned to a plain host that publishes no claims is turned")
            seed_rows(["other"], extra={"custombox": {"features": ["agy"], "claims": [], "claims_pinned": ["carry-repo"]}})
            ok(q.row_claims_vendor("carry-repo", "agy", "") is False and op_unpinned is not None
               and op_unpinned.get("firm") is True,
               "same claims_pinned row does not hold back an unpinned build")
            ok(q._row_claims_repo({"claims": [], "claims_pinned": ["carry-repo"]}, "carry-repo", "") is False,
               "_row_claims_repo never treats claims_pinned as unpinned when row lacks host")
            # A pass with nothing to turn reads no switch
            registry.write_text(json.dumps({"repos": {"carry-repo": {"hosts": ["laptop", "buildbox-codex", "buildbox-antigravity"]}},
                                            "scopes": {"shop": {"repos": ["carry-repo"]}}}))
            q._SWITCH.clear(); q._SEAT.clear()
            with patch.object(q, "switch_view", wraps=q.switch_view) as read:   # counted: a raise here is caught as no verdict
                ok(q.vendor_no_row_op(ek, cur, 10070) is None and not read.called,
                   "a pass with a carried vendor build reads no switch")
                ok(q.vendor_no_row_op(ek, dict(cur, needs=[q.KEEP_NEED], arm_need=None, env={}), 10071) is None and not read.called,
                   "a pass with a plain Claude build reads no switch")
            # Confidential scope repos are omitted from open hosts-ref claims (claim_words): row_claims_vendor returns
            # None and a stand-in leaves the entry alone; a torn registry and Scope-store entries stay untouched too
            registry.write_text(json.dumps({"repos": {"acme-app": {"github": "example/acme-app"}},
                                            "scopes": {"acme": {"confidential": True, "berths": ["laptop"],
                                                                "repos": ["acme-app"]}}}))
            conf_e = dict(cur, repo="acme-app", needs=["codex", q.KEEP_NEED], arm_need="codex",
                          args=["--needs", "codex"], env={"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"})
            ok(q.builder_repo_hosts("acme-app", ["codex"]) == []
               and q.row_claims_vendor("acme-app", "codex", "") is None
               and q.vendor_no_row_op(ek, conf_e, 10072) is None,
               "confidential scope repo gives None in row_claims_vendor and stays untouched on stand-in")
            with patch.dict(os.environ, DISPATCH_HOST="worker2"):
                op_conf_dh = q.vendor_no_row_op(ek, conf_e, 10073)
                ok(op_conf_dh is not None and not op_conf_dh.get("firm"),
                   "dispatch host still judges a confidential scope entry on its own authoritative registry")
            registry.write_text("{")
            ok(q.row_claims_vendor("carry-repo", "agy", "") is None,
               "torn registry gives None in row_claims_vendor")
            # A Scope or Local store entry whose repo is absent from the stand-in's older registry is left untouched on stand-in
            registry.write_text(json.dumps({"repos": {},
                                            "scopes": {"open": {"berths": ["laptop"], "repos": ["*"]}}}))
            new_conf_e = dict(conf_e, repo="acme-new")
            q._SWITCH.clear(); q._SEAT.clear()
            ok((q.redraw_op("fleet:" + ek, ek, new_conf_e, 10074) or {}).get("firm") is True
               and q.redraw_op("scope=deadbeef:" + ek, ek, new_conf_e, 10074) is None
               and q.redraw_op("local=acme:" + ek, ek, new_conf_e, 10074) is None,
               "stand-in leaves Scope and Local store entries untouched, though it turns the same entry in the fleet's store")
            with patch.dict(os.environ, DISPATCH_HOST="worker2"):
                ok(q.redraw_op("scope=deadbeef:" + ek, ek, new_conf_e, 10075) is not None
                   and q.redraw_op("local=acme:" + ek, ek, new_conf_e, 10075) is not None,
                   "dispatch host still judges Scope and Local store entries in redraw_op")
            ok(q.row_claims_vendor("", "codex") is None and q.row_claims_vendor("carry-repo", "") is None,
               "empty repo or need gives None in row_claims_vendor")
    finally:
        if p_repo.exists():
            shutil.rmtree(own(p_repo))
        for p, data in saved.items():
            if data is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(data)


test_custom_host_inventory()
test_malformed_arm_need()
test_inherited_partial_inventory()
test_partial_inventory_and_malformed_arms()
test_vendor_repo_carry()
test_stand_in_older_registry()
test_r7_and_takeover()
test_fixture_races()
test_stale_info_start_retry_and_reserve_ttl()
test_uncertain_silent_card_and_shadow()
test_returning_host_stop_and_salvage()
test_stop_lost_keeps_reason_and_host_silent_closer()
test_fenced_start_with_no_record()
reset()
if fails:
    print("%d FAILED:\n  - %s" % (len(fails), "\n  - ".join(fails)))
    sys.exit(1)
print("all ok")

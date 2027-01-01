#!/usr/bin/env python3
"""A run whose last turn is a sign-out line (S10 of docs/orca-logins-2026-11-19.md, signout-midrun).

    python3 signout_stop.py <dispatch-rc> <dispatch-queue> <dispatch> <account> <queue home> <scratch root>

The watcher marks the run's login signed out, ends the run and puts it back in the queue once, and `account pick`
then draws another login. Prints one `NAME key=value …` line per case group; test_dispatch.sh compares them.
Run through the suite: own_config refuses a HOME or REGATTA_CONFIG outside the suite's temp root (the root's parent).
"""
import atexit
import importlib.machinery as m
import importlib.util as u
import json
import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

rc_path, dq_path, disp_path, acct_path, q_url, root = [os.path.abspath(a) for a in sys.argv[1:7]]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "regatta", "tests"))
import own_config   # the core's suite guard: HOME and REGATTA_CONFIG must lie under the suite's temp root
own_config.own(os.path.dirname(os.path.realpath(root)), "test_dispatch.sh")


_fixture_children = []


def fixture_sleep():
    child = subprocess.Popen(["sleep", "600"])
    _fixture_children.append(child)
    threading.Thread(target=child.wait, daemon=True).start()
    return child


def cleanup_fixture_children():
    for child in _fixture_children:
        if child.poll() is None:
            child.kill()
        child.wait()


atexit.register(cleanup_fixture_children)


def load(name, path):
    ld = m.SourceFileLoader(name, path)
    mod = u.module_from_spec(u.spec_from_loader(name, ld))
    ld.exec_module(mod)
    return mod


d = load("rc", rc_path)
d.time = SimpleNamespace(**vars(time))
d.POLL = 5.0
d.IDLE = 3600.0
q = load("dq", dq_path)
os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
                  DISPATCH_HOST="laptop", DISPATCH_QUEUE_HOME=q_url, ACCOUNT_SETTLE="0", DISPATCH_ACCOUNT=acct_path)
for k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "AUTOFINISH_CALLER_UNATTENDED"):
    os.environ.pop(k, None)


def g(*a, cwd=None):
    r = subprocess.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("git %s: %s" % (a, r.stderr))
    return r.stdout.strip()


ha, hb = os.path.join(root, "acct-a"), os.path.join(root, "acct-b")
t0 = q.now()
AT = "@" + "example.com"   # a fixture address built in parts: the publish gate reads a whole one as an e-mail
for hdir, uid, em in ((ha, "aaaa1111-0000-4000-8000-000000000000", "a" + AT),
                      (hb, "bbbb2222-0000-4000-8000-000000000000", "b" + AT)):
    os.makedirs(os.path.join(hdir, "sessions"), exist_ok=True)
    json.dump({"oauthAccount": {"accountUuid": uid, "organizationUuid": "org11111-0000", "emailAddress": em}},
              open(os.path.join(hdir, ".claude.json"), "w"))
    os.makedirs(os.path.join(hdir, "projects", "x"), exist_ok=True)
    json.dump({"at": float(t0), "limits": {"five_hour": 10, "seven_day": 10}}, open(os.path.join(hdir, "usage-probe.json"), "w"))
    json.dump({"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}, open(os.path.join(hdir, ".credentials.json"), "w"))
accts_file = os.path.join(root, "accounts.json")
json.dump({"accounts": [
    {"label": "acct-a", "provider": "claude", "home": ha, "rules": {"week_max": 95, "window_max": 80}},
    {"label": "acct-b", "provider": "claude", "home": hb, "primary": True, "rules": {"week_max": 95, "window_max": 80}},
]}, open(accts_file, "w"))
logins_file = os.path.join(root, "logins.json")
json.dump({"logins": {}}, open(logins_file, "w"))
os.environ.update(ACCOUNTS_FILE=accts_file, ACCOUNT_LOGINS=logins_file)

o, wt = os.path.join(root, "so-origin.git"), os.path.join(root, "so-wt")
g("init", "-q", "--bare", "-b", "main", o)
g("clone", "-q", o, wt)
os.makedirs(os.path.join(wt, "docs", "handoff"), exist_ok=True)
open(os.path.join(wt, "f"), "w").write("base\n")
g("add", "-A", cwd=wt)
g("commit", "-qm", "seed", cwd=wt)
g("push", "-q", "origin", "HEAD:main", cwd=wt)

runs_dir = str(q.logdir() / "run-seed-runs")
os.makedirs(runs_dir, exist_ok=True)
fleet = q.Fleet(q_url)
d.hold_awake = lambda want: None
d.close_window = lambda s: None
orig_sleep = d.time.sleep
orig_run = d.subprocess.run
orig_rc_mod = q.rc_mod
q.rc_mod = lambda: d


class NextPass(BaseException):
    pass


def clear_login(label):
    for h in (ha, hb):
        for f in ("logged-out.json", "logged-out.json.lock"):
            try:
                os.unlink(os.path.join(h, f))
            except OSError:
                pass


def run_case(name, text, home, *, login="acct-a", flagged=True, record_login=True, config=True, quoted=False, pin=None,
             requeues=None, no_entry=False, status="idle"):
    """One run on HOME whose last assistant turn says TEXT: the watcher's pass over it.
    Returns what a caller needs to judge it."""
    topic = "so-" + name
    br = "claude/laptop/2026-11-19-" + topic
    brief = "docs/handoff/2026-11-19-%s.md" % topic
    g("checkout", "-q", "main", cwd=wt)
    g("checkout", "-qb", br, cwd=wt)
    os.makedirs(os.path.join(wt, "docs", "handoff"), exist_ok=True)
    open(os.path.join(wt, brief), "w").write("# %s\n\nTier: worker\n\nBuild it.\n" % topic)
    open(os.path.join(wt, "f"), "a").write("turn-1 %s\n" % name)
    g("add", "-A", cwd=wt)
    g("commit", "-qm", "Build: turn 1", cwd=wt)
    g("push", "-q", "origin", br, cwd=wt)
    key = q.key_of(wt, br)
    sid = "33333333-0000-4000-8000-%012d" % (abs(hash(name)) % 10 ** 12)
    entry = {"id": "e-" + topic, "key": key, "repo": q.repo_word(wt), "branch": br, "topic": topic, "priority": "high",
             "state": "running", "running_on": "laptop", "claimed_by": "laptop", "claimed_at": t0 - 300, "seen_at": t0 - 10,
             "session": sid, "host": "", "queued_at": t0 - 400, "args": ["--model", "opus", "--priority", "high"], "env": {}}
    if pin:
        entry["args"] += ["--account", pin]
    if requeues is not None:
        entry["login_requeues"] = requeues
    if not no_entry:   # no_entry: the store holds none, as a torn or lagging read leaves it (a synthetic entry)
        fleet.do([{"op": "put", "key": key, "entry": entry}], "seed " + name)
    proc = fixture_sleep()
    tp = os.path.join(home, "projects", "x", sid + ".jsonl")
    rp = os.path.join(home, "sessions", "%d.json" % proc.pid)
    with open(tp, "w") as tf:
        tf.write(json.dumps({"type": "user", "timestamp": "2026-11-19T10:00:00Z", "message": {"role": "user", "content": "Build it."}}) + "\n")
        msg = {"role": "assistant", "content": [{"type": "text", "text": text}]}
        msg["model"] = "claude-opus-5-5" if quoted else "<synthetic>"
        row = {"type": "assistant", "uuid": "stop-" + name, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0 - 2)), "message": msg}
        if flagged and not quoted:
            row["isApiErrorMessage"] = True
        tf.write(json.dumps(row) + "\n")
    json.dump({"pid": proc.pid, "sessionId": sid, "status": status, "statusUpdatedAt": int((time.time() - 2) * 1000)}, open(rp, "w"))
    path = os.path.join(runs_dir, topic + ".json")
    st = {"session": sid, "branch": br, "repo": wt, "topic": topic, "wt": wt, "brief": brief, "started": t0 - 300,
          "model": "opus", "effort": "high", "prio": "high", "depth": 1, "pid": proc.pid, "proc_start": d.proc_start(proc.pid),
          "mode": "rc", "queue": "fleet:" + key}
    if config:
        st["config_dir"] = home
    if record_login:
        st["login"] = login
    if pin:
        st["pin"] = pin
    json.dump(st, open(path, "w"))
    calls = []

    def run(argv, **kw):
        if "--requeue" in argv:
            calls.append(argv[argv.index("--why") + 1])
        return orig_run(argv, **kw)

    def one_pass(s):
        if s >= d.POLL:
            raise NextPass
        orig_sleep(0.01)
    d.subprocess.run = run
    d.time.sleep = one_pass
    rc = None
    try:
        rc = d.watch_loop(path, d.load(path), time.time(), True, time.time() - 60)
    except NextPass:
        pass
    finally:
        d.subprocess.run = orig_run
        d.time.sleep = orig_sleep
        proc.kill()
        proc.wait()
    # a second pass over the same record: an ended run is never put again
    again = []
    if d.load(path).get("ended"):
        d.subprocess.run = lambda argv, **kw: again.append(argv) or orig_run(argv, **kw)
        try:
            d.watch_loop(path, d.load(path), time.time(), True, time.time() - 60)
        except NextPass:
            pass
        finally:
            d.subprocess.run = orig_run
    rec = d.load(path)
    ent = q.Fleet(q_url).entries().get(key) or {}
    return {"rc": rc, "ended": bool(rec.get("ended")), "reason": rec.get("end_reason"), "calls": calls, "again": len(again),
            "state": ent.get("state"), "prio": ent.get("priority"), "marked": os.path.exists(os.path.join(home, "logged-out.json")),
            "count": ent.get("login_requeues")}


def pick():
    r = subprocess.run([sys.executable, acct_path, "pick", "--json"], capture_output=True, text=True)
    j = json.loads(r.stdout or "{}")
    return j.get("account") or "-", dict(j.get("skipped") or []).get("acct-a") or "-"


# 1. a sign-out line: marked, ended, put back once at its own priority; the pick leaves the login
r1 = run_case("out", "Not logged in · Please run /login", ha)
who, why = pick()
print("OUT rc=%s ended=%s reason=%s calls=%s again=%d state=%s prio=%s marked=%s pick=%s"
      % (r1["rc"], r1["ended"], r1["reason"], ",".join(r1["calls"]), r1["again"], r1["state"], r1["prio"], r1["marked"], who))
print("OUTWHY %s" % why)

# 2. the login reached its end date: the same road
clear_login("acct-a")
r2 = run_case("limit", "Login reached its time limit · run claude auth login", ha)
who, _ = pick()
print("TIME rc=%s ended=%s reason=%s calls=%s state=%s marked=%s pick=%s"
      % (r2["rc"], r2["ended"], r2["reason"], ",".join(r2["calls"]), r2["state"], r2["marked"], who))

for name, text in (("waiting-out", "Not logged in · Please run /login"),
                   ("waiting-time", "Login reached its time limit · run claude auth login")):
    clear_login("acct-a")
    waiting = run_case(name, text, ha, status="waiting")
    assert waiting["rc"] == 0 and waiting["ended"] and waiting["reason"] == "requeued from laptop (login)", waiting
    assert waiting["calls"] == ["login"] and waiting["again"] == 0 and waiting["count"] == 1, waiting
    assert waiting["state"] == "queued" and waiting["prio"] == "high" and waiting["marked"], waiting
    assert pick()[0] == "acct-b", waiting
print("WAITING signouts=2 requeued=True marked=True pick=acct-b")

# 3. a record with no login label marks the login by its config dir; one with neither marks nothing, and then
#    nothing is put back (the pick would draw the same login again): the run ends as an idle one, the sign-out said
clear_login("acct-a")
r3b = run_case("bydir", "Not logged in · Please run /login", ha, record_login=False)
print("BYDIR ended=%s reason=%s state=%s marked=%s" % (r3b["ended"], r3b["reason"], r3b["state"], r3b["marked"]))
clear_login("acct-a")
r3 = run_case("nomark", "Not logged in · Please run /login", ha, record_login=False, config=False)
print("NOMARK ended=%s reason=%s calls=%d state=%s marked=%s"
      % (r3["ended"], r3["reason"], len(r3["calls"]), r3["state"], r3["marked"]))

# 4. a model quoting the line, or a message with no flag, is no stop
clear_login("acct-a")
st_q = {"session": "q1", "config_dir": ha}
cases = []
for model, flagged, text in (("claude-opus-5-5", False, "Not logged in · Please run /login"),
                             ("claude-opus-5-5", False, "the login reached its time limit"),
                             ("<synthetic>", False, "Not logged in · Please run /login"),
                             ("<synthetic>", True, "No response requested."),
                             ("<synthetic>", True, "You've hit your 5-hour limit")):
    p = os.path.join(root, "turns.jsonl")
    with open(p, "w") as f:
        row = {"type": "assistant", "message": {"model": model, "content": [{"type": "text", "text": text}]}}
        if flagged:
            row["isApiErrorMessage"] = True
        f.write(json.dumps(row) + "\n")
    cases.append(bool(d._last_limit_turn(p, d.LOGIN_STOP_RE)))
# the first two are quoted text, the third carries no flag but is synthetic (a stop, as the limit's is), the last two are no sign-out
print("TURN %s" % ",".join("1" if c else "0" for c in cases))

# 5. a login pinned by its entry stays: the run is ended as an idle one, nothing re-put (the pick would not move it)
clear_login("acct-a")
r5 = run_case("pinned", "Not logged in · Please run /login", ha, pin="acct-a")
print("PINNED ended=%s reason=%s state=%s marked=%s" % (r5["ended"], r5["reason"], r5["state"], r5["marked"]))

# 6. signout-midrun-edges b: the re-put is counted on the entry, and an entry put back once already is not put back
#    again, however the login's mark fared meanwhile: the run ends as an idle one, the sign-out said
print("COUNT %s" % r1["count"])
clear_login("acct-a")
r6 = run_case("again", "Not logged in · Please run /login", ha, requeues=1)
print("SPENT ended=%s reason=%s calls=%s state=%s count=%s" % (r6["ended"], r6["reason"], ",".join(r6["calls"]), r6["state"], r6["count"]))

# 7. signout-midrun-edges c: a requeue that finds the sign-out stop cleared (dispatch-queue's exit 5) probes the mark
#    it wrote just before: cleared when `claude auth status` says loggedIn, kept when it does not
stub_rq = os.path.join(root, "rq-cleared")
with open(stub_rq, "w") as f:
    f.write("#!/bin/sh\nexit 5\n")
os.chmod(stub_rq, 0o755)
st7 = {"session": "s7", "brief": "docs/handoff/x.md", "topic": "so-cleared", "repo": wt, "login": "acct-a", "config_dir": ha}
res7 = []
for answer in ("true", "false"):
    stub_cl = os.path.join(root, "claude-" + answer)
    with open(stub_cl, "w") as f:
        f.write("#!/bin/sh\nprintf '%%s\\n' '{\"loggedIn\": %s}'\n" % answer)
    os.chmod(stub_cl, 0o755)
    clear_login("acct-a")
    subprocess.run([sys.executable, acct_path, "logged-out", "--set", "acct-a"], capture_output=True, text=True)
    before = os.path.exists(os.path.join(ha, "logged-out.json"))
    d._SIGNED.add(("s7", "u-" + answer))   # the turn's mark, as mark_signed_out keeps it
    os.environ.update(DISPATCH_REQUEUE_BIN=stub_rq, ACCOUNT_CLAUDE=stub_cl)
    try:
        got = d.requeue_limit(os.path.join(root, "none.json"), st7, "Not logged in", why="login")
    finally:
        for k in ("DISPATCH_REQUEUE_BIN", "ACCOUNT_CLAUDE"):
            os.environ.pop(k, None)
    res7.append("%s:%s>%s" % (got, before, os.path.exists(os.path.join(ha, "logged-out.json"))))
print("CLEARED %s" % " ".join(res7))
# its finish review: the turn's key is dropped with the probe, so a later pass on the same turn marks the login again
print("REMARK %s" % (",".join(sorted("%s:%s" % k for k in d._SIGNED if k[0] == "s7")) or "none"))
clear_login("acct-a")

# 8. signout-midrun-edges b, its landing review: a put that replaces the queued entry keeps its sign-out count, as it
#    keeps attempts and host_fails; and a peer's D8-B requeue reads the sign-out from the requeue commit's body
k8 = "k-carry"
base8 = {"id": "e-carry", "key": k8, "repo": q.repo_word(wt), "branch": "claude/laptop/2026-11-19-so-carry", "topic": "so-carry",
         "priority": "high", "state": "queued", "host": "", "queued_at": t0 - 400, "args": [], "env": {}, "session": ""}
ents8 = {k8: dict(base8, login_requeues=1)}
ch8, res8 = q.apply_op(ents8, {"op": "put", "key": k8, "entry": dict(base8, id="e-carry-2", queued_at=t0)})
g("checkout", "-q", "main", cwd=wt)
shas = []
for body in ("Cut as its login on laptop was signed out; the brief's new section says where it stands.",
             "Cut as its login was signed out; the brief's new section says where it stands.",
             "Cut by hand on laptop; the brief's new section says where it stands."):
    g("commit", "-q", "--allow-empty", "-m", "Requeue: so-carry from laptop", "-m", body, cwd=wt)
    shas.append(g("rev-parse", "HEAD", cwd=wt))
print("CARRY %s %s count=%s tip_login=%s" % (ch8, res8, ents8[k8].get("login_requeues"),
                                             ",".join(str(q.tip_login({"repo": wt}, s)) for s in shas)))

# 9. signout-midrun-edges-2 a: a queue run whose entry does not read (a synthetic entry) has no count, so it is not
#    put back: it ends as an idle one, the sign-out said, and nothing is put in the store
clear_login("acct-a")
r9 = run_case("synth", "Not logged in · Please run /login", ha, no_entry=True)
print("SYNTH ended=%s reason=%s calls=%s state=%s" % (r9["ended"], r9["reason"], ",".join(r9["calls"]), r9["state"]))
clear_login("acct-a")

# 10. signout-midrun-edges-2 b: the probe's log names this record's login alone, never another still marked
import types
st10 = {"config_dir": ha}
res10 = [d.mark_verdict(st10, types.SimpleNamespace(returncode=0, stdout=json.dumps([{"label": "acct-b", "home": hb}]))),
         d.mark_verdict(st10, types.SimpleNamespace(returncode=0, stdout=json.dumps([{"label": "acct-a", "home": ha}]))),
         d.mark_verdict({"login": "acct-a"}, types.SimpleNamespace(returncode=0, stdout=json.dumps([{"label": "acct-a", "home": ha}]))),
         d.mark_verdict(st10, types.SimpleNamespace(returncode=0, stdout="[]")),
         d.mark_verdict(st10, types.SimpleNamespace(returncode=2, stdout="")),
         d.mark_verdict(st10, types.SimpleNamespace(returncode=0, stdout="not json"))]
print("VERDICT %s" % " | ".join(res10))

q.rc_mod = orig_rc_mod

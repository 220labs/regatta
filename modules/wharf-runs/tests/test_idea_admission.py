#!/usr/bin/env python3
"""S33 of docs/idea-start-2026-12-22.md: synchronous, atomic idea admission.

Run by test_queue.sh inside its scratch HOME and config dir:
    python3 test_idea_admission.py DISPATCH_QUEUE T
Synthetic repos, hosts and queue refs only. Every delete stays under T."""
import contextlib
import copy
import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import atexit
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if len(sys.argv) == 1:
    scratch = tempfile.TemporaryDirectory(prefix="idea-admission-")
    atexit.register(scratch.cleanup)
    T = Path(scratch.name)
    QB = str(Path(__file__).resolve().parents[1] / "bin/dispatch-queue")
    os.environ.update(HOME=str(T / "caller"), REGATTA_CONFIG=str(T / "caller-cfg"))
    Path(os.environ["HOME"]).mkdir()
    Path(os.environ["REGATTA_CONFIG"]).mkdir()
else:
    QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True

BOX = Path(T) / "idea-s33"


def own(p):
    assert str(Path(p).resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return Path(p)


shutil.rmtree(own(BOX), ignore_errors=True)
BOX.mkdir(parents=True)
ISO_CFG = BOX / "cfg"
ISO_UBOX = BOX / "u-box"
ISO_CFG.mkdir(parents=True)
ISO_UBOX.mkdir(parents=True)
os.environ["REGATTA_CONFIG"] = str(ISO_CFG)
os.environ["HOME"] = str(ISO_UBOX)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common

q = common.load_source("dq_idea_s6", QB)
ir = q.idea_receipts()

ROOT = Path(QB).resolve().parents[3]
DISPATCH = str(Path(QB).resolve().parent / "dispatch")
URL = str(BOX / "queue.git")
QGIT = ["git", "--git-dir=" + URL]
HOSTS = ("laptop", "buildbox")
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


gitconfig = BOX / "gitconfig"
gitconfig.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n"
                     "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)

now = q.now()
for name in common.UNATTENDED_NAMES + (
    "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "AGY_SESSION_ID", "AGY_CLI",
    "GEMINI_SESSION_ID", "GEMINI_CLI", "DISPATCH_LABEL", "DISPATCH_DEPTH", "DISPATCH_WIP_ATTENDED",
    "DISPATCH_WIP_UNATTENDED", "DISPATCH_WIP_NEXT", "SKIPPER_SCOPE", "WEEKLY_RUN", "REGATTA_DOOR",
    "DISPATCH_SHIP", "DISPATCH_PLAN",
):
    os.environ.pop(name, None)
for name in list(os.environ):
    if name.startswith("DISPATCH_") or name in ("REGATTA_WORKTREE", "REGATTA_HOME", "REGATTA_LEGACY", "CHECK_LOGS"):
        os.environ.pop(name, None)

cfg = common.CONFIG
(cfg / "wharf-runs").mkdir(parents=True, exist_ok=True)
(cfg / "wharf-runs" / "queue-repo").write_text(URL + "\n")
(cfg / "wharf-runs" / "hosts-sample").write_text("off\n")
(cfg / "wharf-runs" / "features").write_text("laptop: finish-queue\nbuildbox: finish-queue\n")
(cfg / "wharf-runs" / "ssh").write_text("laptop:laptop-ssh\nbuildbox:buildbox-ssh\n")
(cfg / "wharf-runs" / "dispatch-host").write_text("buildbox\n")
(cfg / "home").write_text(str(ROOT) + "\n")
(cfg / "regatta").mkdir(parents=True, exist_ok=True)
(cfg / "regatta" / "home").write_text(str(ROOT) + "\n")
PRIV_PATH = BOX / "projects" / "secretshop"
reg_file = BOX / "repos.json"
reg_file.write_text(json.dumps({
    "repos": {"shop": {"berths": ["laptop", "buildbox"]}, str(PRIV_PATH): {}},
    "scopes": {"priv": {"repos": [str(PRIV_PATH)], "confidential": True}},
}) + "\n")
os.environ["CLAUDE_REPOS_JSON"] = str(reg_file)
os.environ["DISPATCH_HOST"] = "laptop"
os.environ["DISPATCH_QUEUE_NOW"] = str(now)
os.environ["DISPATCH_QUEUE_PUT_PAUSE"] = "0"


def git_run(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


def make_repo(name, with_origin=True):
    rp = BOX / "projects" / name
    shutil.rmtree(own(rp), ignore_errors=True)
    rp.mkdir(parents=True)
    git_run(rp, "init", "-q", "-b", "main")
    (rp / "README.md").write_text("hello\n")
    git_run(rp, "add", "README.md")
    git_run(rp, "commit", "-q", "-m", "init")
    if with_origin:
        orig = BOX / (name + ".git")
        shutil.rmtree(own(orig), ignore_errors=True)
        subprocess.run(["git", "init", "-q", "--bare", str(orig)], check=True)
        git_run(rp, "remote", "add", "origin", str(orig))
        git_run(rp, "push", "-q", "origin", "main")
    return rp


def seed_branch(repo, topic, body="Task: idea seed\nTier: worker\n"):
    br = "claude/laptop/2026-12-26-" + topic
    git_run(repo, "checkout", "-q", "-B", br, "main")
    hf = repo / "docs" / "handoff"
    hf.mkdir(parents=True, exist_ok=True)
    (hf / ("2026-12-26-%s.md" % topic)).write_text(body)
    git_run(repo, "add", "docs/handoff")
    git_run(repo, "commit", "-q", "-m", "Seed: " + topic)
    tip = git_run(repo, "rev-parse", "HEAD")
    git_run(repo, "push", "-q", "origin", br)
    git_run(repo, "checkout", "-q", "main")
    return br, tip


def reset_queue(protocol=q.QUEUE_PROTOCOL, extra_rows=None):
    shutil.rmtree(own(URL), ignore_errors=True)
    subprocess.run(["git", "init", "-q", "--bare", URL], check=True)
    shutil.rmtree(own(q.qdir()), ignore_errors=True)
    q._FRESH.clear()
    q._DOWN.clear()
    q._LEDGER.clear()
    rows = {h: protocol for h in HOSTS}
    if extra_rows:
        rows.update(extra_rows)
    hs = q.Hosts(URL)
    for h, p in rows.items():
        if p is None:
            continue
        hs.put(h, {"host": h, "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {},
                   "slots": {}, "runs": [], "protocol": p}, refresh=True)
    q._FRESH.clear()
    q._DOWN.clear()
    q._LEDGER.clear()


def ref_receipts():
    r = subprocess.run(QGIT + ["show", "%s:%s" % (q.REF, q.IDEA_FILE)], capture_output=True)
    return ir.parse(r.stdout) if r.returncode == 0 else None


def ref_receipts_blob():
    r = subprocess.run(QGIT + ["rev-parse", "-q", "--verify", "%s:%s" % (q.REF, q.IDEA_FILE)],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def ref_entries():
    s = q.Fleet(URL)
    sha = s.fetch()
    return s.read(sha) if sha else {}


def run_q(*args, env=None):
    q._FRESH.clear()
    q._DOWN.clear()
    q._LEDGER.clear()
    out, err = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, env or {}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = q.main([str(x) for x in args])
    return rc, out.getvalue(), err.getvalue()


SHOP = make_repo("shop")
DEST = q.repo_word(str(SHOP))
KEY_A = "note-0123456789ab"
TOPIC_A = ir.make_topic(KEY_A, "a1b2c3d4e5f6")
BR_A, TIP_A = seed_branch(SHOP, TOPIC_A)

def grant():
    return ir.issue_grant(cfg, destination=DEST, attempt=TOPIC_A, branch=BR_A, seed_tip=TIP_A,
                          issued_at=now - 10, expires_at=now + 60)


def enqueue(*args, env=None):
    return run_q("enqueue", "--repo", SHOP, "--branch", BR_A, *args, env=env)


def receipt():
    return (ref_receipts() or {}).get("receipts", {}).get(DEST, {}).get(TOPIC_A)


def first(tag="first", g=None, attended=False):
    e = {"id": tag, "repo": DEST, "branch": BR_A, "topic": TOPIC_A, "priority": "normal", "state": "queued",
         "queued_at": now, "put_at": now, "event_at": now, "from": "laptop", "by": "", "session": "",
         "args": [], "env": {}, "needs": [], "host": "", "prefer": ""}
    return {"op": "put", "key": q.key_of(str(SHOP), BR_A), "entry": e,
            "idea_admission": {"destination": DEST, "attempt": TOPIC_A, "branch": BR_A, "seed_tip": TIP_A,
                               "repo_path": str(SHOP), "grant": g, "attended": attended}}


# The original pure-rule and file-preservation cases run beside their new caller.
legacy = subprocess.run([sys.executable, str(Path(__file__).with_name("test_idea_receipts.py")), QB, str(T)],
                        capture_output=True, text=True, env=dict(os.environ, HOME=str(ISO_UBOX), REGATTA_CONFIG=str(cfg)))
ok(legacy.returncode == 0, "S6 pure rules and unsupported-store regressions: " + legacy.stdout[-800:] + legacy.stderr[-800:])

# S7: the branch reply is deliberately never passed to either endpoint.
def idea(action, **kw):
    rc, out, err = run_q("idea", action, "--repo", SHOP, "--attempt", TOPIC_A, **kw)
    return rc, json.loads(out), err


k, unattended = q.key_of(str(SHOP), BR_A), {"REGATTA_UNATTENDED": "1"}
reset_queue()
with patch.object(q.Fleet, "view", side_effect=AssertionError("cached evidence")) as cached:
    rc, out, _ = idea("read")
ok(rc == 0 and out["state"] == "absent" and not cached.called, "fresh absent read needs no branch reply or cache")
rc, out, _ = idea("close", env=unattended)
sealed, seal_tip = out["idea_receipt"], q.Fleet(URL).fetch()
ok(rc == 0 and out["state"] == "sealed" and not ref_entries(), "an unattended close seals unused, starts nothing")
rc, out, _ = idea("close")
ok(rc == 0 and out["idea_receipt"] == sealed and q.Fleet(URL).fetch() == seal_tip, "close replay keeps the first seal")
rc, _, err = enqueue("--idea-grant", json.dumps(grant()))
ok(rc != 0 and "sealed" in err and not ref_entries(), "a delayed first put cannot cross a seal")
late = first("late", g=grant())
q.outbox_add(late)
q.flush(q.Fleet(URL))
ok(receipt() == sealed and not ref_entries(), "an outbox replay cannot cross the seal either")
for p in q.outbox_files():
    p.unlink()
rc, out, _ = idea("read")
ok(rc == 0 and out["idea_receipt"] == sealed, "a fresh read retains the seal after replay")
rc, _, err = enqueue("--resume", "--attended")
ok(rc == 7 and "sealed" in err and KEY_A in err, "a sealed resume refuses for good and names the idea")
reset_queue()
rc, out, _ = run_q("idea", "close", "--repo", SHOP, "--attempt", TOPIC_A, "--branch", BR_A, "--seed-tip", TIP_A)
ok(rc == 0 and json.loads(out)["idea_receipt"]["seed_tip"] == TIP_A, "close retains the branch and tip when known")
reset_queue()
s = q.Fleet(URL)
base = s.fetch()
assert s.push(s.write({k: first("unreceipted")["entry"]}, "old writer's unreceipted job"), base)[0] == "ok"
rc, out, _ = idea("close")
ok(rc == 4 and out["state"] == "unread" and receipt() is None, "an unreceipted job never becomes a seal")

# A real competing ref write between judgement and push forces each loser to retry on the winner's document.
for winner in ("put", "close"):
    reset_queue()
    s, delayed, g = q.Fleet(URL), first("racing", g=grant()), grant()
    raced, real_push = [], s.push_round

    def compete(commit, base, guard, ideas):
        if not raced:
            raced.append(True)
            peer = q.Fleet(URL)
            other = first("winner", g=g) if winner == "put" else dict(
                op="idea-close", destination=DEST, attempt=TOPIC_A, why="no acknowledgement")
            peer.do([other], "competing " + winner, defer=False)
        return real_push(commit, base, guard, ideas)

    delayed_op = dict(op="idea-close", destination=DEST, attempt=TOPIC_A, why="no acknowledgement") if winner == "put" else delayed
    with patch.object(s, "push_round", compete):
        result = s.do([delayed_op], "lost acknowledgement race", defer=False)[0]
    ok(raced and receipt()["state"] == ("admitted" if winner == "put" else "sealed")
       and len(ref_entries()) == (1 if winner == "put" else 0), "CAS race retains the %s winner" % winner)
    if winner == "put":
        ok(result["state"] == "admitted" and result["idea_receipt"] == receipt(), "close returns the admission that won")
    else:
        ok("sealed" in result, "put losing to close is refused")

# Close's snapshot may precede cancellation or cleanup; it must never overwrite either winner with a seal.
for cleanup in (False, True):
    reset_queue()
    enqueue("--attended")
    s, read = q.Fleet(URL), q.Fleet.read

    def cancel_after_read(sha, *args, **kw):
        es = read(s, sha, *args, **kw)
        peer = q.Fleet(URL)
        peer.do([dict(op="cancel", key=k, person=True, by="buildbox")], "racing cancellation", defer=False)
        if cleanup:
            with patch.object(q, "now", return_value=now + 100 * 86400):
                peer.do([dict(op="expire", key=k)], "racing cleanup", defer=False)
        return es

    with patch.object(s, "read", cancel_after_read):
        out = s.do([dict(op="idea-close", destination=DEST, attempt=TOPIC_A, why="lost reply")], "racing close", defer=False)[0]
    ok(out["state"] == "admitted" and receipt()["state"] == "terminal" and bool(ref_entries()) != cleanup,
       "close cannot overwrite concurrent %s" % ("cleanup" if cleanup else "cancellation"))

# Unknown publication is never a seal, even with a locally prepared commit or a fresh cache hit.
reset_queue()
with patch.object(q.Fleet, "push_round", return_value=("down", "lost reply")):
    rc, out, _ = idea("close")
ok(rc == 4 and out["state"] == "unread" and receipt() is None and not q.outbox_files(), "unconfirmed close never says sealed")
for action in ("read", "close"):
    with patch.object(q.Fleet, "fetch", side_effect=q.Unreachable("home unreachable")):
        rc, out, _ = idea(action)
    ok(rc == 4 and out["state"] == "unread", "unreachable %s rejects all cached evidence" % action)
reset_queue(protocol=5)
rc, out, _ = idea("close")
ok(rc == 4 and out["state"] == "unread" and receipt() is None, "an unsupported writer roster cannot seal")

reset_queue()
enqueue("--attended")
s = q.Fleet(URL)
es, whole = s.entries(), receipt()
s.ideas = q.root_blob(s, "{torn", "torn fixture")
assert s.push(s.write(es, "torn receipt fixture"), s.cached())[0] == "ok"
for action in ("read", "close"):
    rc, out, _ = idea(action)
    ok(rc == 4 and out["state"] == "unread", "torn receipts yield unread on %s" % action)
kept = ref_entries()[k]
s.do([dict(op="set", key=k, fields={"seen_at": now + 5})], "a run's own word beside unread receipts", defer=False)
ok(ref_entries()[k].get("seen_at") == now + 5, "a run's word still lands beside unread receipts")
s.do([dict(op="cancel", key=k, person=True, by="laptop")], "cancel beside unread receipts", defer=False)
ended = ref_entries()[k]
ok(ended["state"] == q.DONE and ended["job_id"] == kept["job_id"] and ended["proof"]["road"] == "cancelled",
   "a job's end beside unread receipts stays on its entry")
with patch.object(q, "now", return_value=now + 100 * 86400):
    said = s.do([dict(op="expire", key=k)], "cleanup beside unread receipts", defer=False)[0]
ok(said.startswith("idea-unread:") and ref_entries()[k] == ended, "cleanup beside unread receipts keeps the job: %s" % said)
es, good = s.entries(), json.dumps({"version": 1, "receipts": {DEST: {TOPIC_A: whole}}})
s.ideas = q.root_blob(s, good, "repaired fixture")
assert s.push(s.write(es, "repaired receipt fixture"), s.cached())[0] == "ok"
s.do([dict(op="expire", key=k)], "cleanup once they read", defer=False)
with patch.object(q, "now", return_value=now + 100 * 86400):
    s.do([dict(op="expire", key=k)], "cleanup once they read", defer=False)
ok(not ref_entries() and receipt()["terminal"]["proof"]["road"] == "cancelled", "the receipt takes that proof once it reads")

for road in ("cancelled", "landed", "superseded"):
    reset_queue()
    enqueue("--attended")
    admitted = receipt()
    rc, out, _ = idea("close")
    ok(rc == 0 and out["idea_receipt"] == admitted, "closing an admission never cancels its job")
    s = q.Fleet(URL)
    op = dict(op="cancel", key=k, person=True, by="laptop") if road == "cancelled" else dict(
        op="prove", key=k, road=road, proof={"head": TIP_A}, by="laptop")
    s.do([op], "terminal " + road, defer=False)
    end = receipt()
    ok(end["state"] == "terminal" and end["terminal"]["job_id"] == admitted["job_id"]
       and end["terminal"]["proof"]["road"] == road, "the %s proof is committed with its job's end" % road)
    with patch.object(q, "now", return_value=now + 100 * 86400):
        s.do([dict(op="expire", key=k)], "ordinary queue cleanup", defer=False)
    rc, out, _ = idea("read")
    ok(not ref_entries() and rc == 0 and out["idea_receipt"] == end, "cleanup keeps terminal proof until Helm releases it")
    rc, _, err = enqueue("--attended")
    ok(rc != 0 and not ref_entries() and receipt() == end, "replaying an attempt after cleanup cannot start again")
    for field in ("job_id", "entry_id", "at", "by", "proof"):
        bad = copy.deepcopy(end)
        bad["terminal"].pop(field)
        ok(not ir.row_ok(bad, DEST, TOPIC_A), "terminal schema requires " + field)

reset_queue()
enqueue("--attended")
s = q.Fleet(URL)
s.do([dict(op="set", key=k, fields={"state": "done", "proof": {"road": "landed"}})], "job end", defer=False)
end, tip = receipt(), s.fetch()
enqueue("--attended")
ok(receipt() == end and s.fetch() == tip, "a duplicate put changes neither terminal proof nor queue ref")
reset_queue()
enqueue("--attended")
s = q.Fleet(URL)
s.do([dict(op="set", key=k, fields={"state": "parked", "park": {"reason": "needs owner"}})], "park", defer=False)
rc, out, _ = idea("close")
ok(rc == 0 and out["state"] == "admitted" and ref_entries()[k]["state"] == "parked", "parked remains admitted")
before_remove = ref_entries()
try:
    s.do([dict(op="remove", key=k)], "cleanup without proof", defer=False)
except q.Torn:
    pass
ok(ref_entries() == before_remove and receipt()["state"] == "admitted", "cleanup without proof cannot erase the job")

# S7 review: an unresolved cancellation's expiry must not abort the sweep's other writes and claims.
for held in ({"running_on": "buildbox"}, {"kind": q.FINISH, "state": q.LANDING, "tip": TIP_A, "pr": 7}):
    reset_queue()
    assert enqueue("--attended")[0] == 0
    s = q.Fleet(URL)
    s.do([dict(op="set", key=k, fields=held), dict(op="cancel", key=k, person=True, by="laptop")],
         "cancel an idea still held elsewhere", defer=False)
    cancelled, admitted = ref_entries()[k], receipt()
    assert cancelled["state"] == q.DONE and admitted["state"] == "admitted"
    other = dict(first("expiry-other")["entry"], branch="claude/laptop/2026-12-26-expiry-other", topic="expiry-other",
                 job_id="expiry-other-job", step=1, step_since=0, history=[], lease_n=0, inelig_laptop=now)
    other_key = q.key_of(str(SHOP), other["branch"])
    s.do([dict(op="put", key=other_key, entry=other)], "unrelated queued work", defer=False)
    batches, claims, real_do = [], [], s.do

    def sweep_write(ops, why, **kw):
        batches.extend(copy.deepcopy(ops))
        return real_do(ops, why, **kw)

    def take_other(ctx):
        claims.extend(real_do([dict(op="claim", key=other_key, host="laptop", at=q.now(), job="fixture-job")],
                              "claim unrelated work", defer=False))
        return []   # the queue claim is real; no fixture job is launched

    quiet = ("gh_share_tend", "reconcile_retired_scopes", "sample_soon", "kick_hold", "sweep_canaries",
             "reconcile_reservations", "sweep_reconcile_lost_leases", "prefetch_prs", "_sweep_collect", "shadow_sweep",
             "_land_pass", "sweep_leftovers", "host_off_owed", "room_cards_here", "answers_sweep", "poll_tend",
             "no_room_redraw_op", "arm_stamp_op", "redraw_op", "landing_sweep_op", "logins_fence",
             "claim_floor_refusal", "card", "unclaimed_sweep_op", "eligibility", "audit_pass")
    answers = dict(retirement_view={}, claims_here=True, records=[], drain_land=[], migrate_local=[], stores=[s],
                   _scope_stores_unread=False, _disk_low=False, base_wakes={}, redrive_on=False, store_blame=None,
                   memory_alarm=False, close_cards=[], reput_dead=[], kicks_mid_pass=False, sweep_redrive=False,
                   origin_tip="", kl=SimpleNamespace(watchdog=lambda *a: None),
                   rc_mod=SimpleNamespace(refresh_soon=lambda: None, builder_refresh=lambda: None))
    error = ""
    with contextlib.ExitStack() as stubs:
        for name in quiet:
            stubs.enter_context(patch.object(q, name, return_value=None))
        for name, value in answers.items():
            stubs.enter_context(patch.object(q, name, return_value=value))
        stubs.enter_context(patch.object(q, "claim", side_effect=take_other))
        stubs.enter_context(patch.object(s, "do", side_effect=sweep_write))
        stubs.enter_context(patch.object(q, "now", return_value=now + 100 * 86400))
        stubs.enter_context(contextlib.redirect_stdout(io.StringIO()))
        try:
            q._sweep(SimpleNamespace(), SimpleNamespace(launchctl="fixture"))
        except q.Torn as x:
            error = str(x)
    label = "PR" if held.get("pr") else "running hold"
    ok(not error and any(o.get("op") == "expire" and o.get("key") == k for o in batches),
       "sweep refuses %s expiry individually, without aborting: %s" % (label, error))
    ok(ref_entries().get(k) == cancelled and receipt() == admitted, "%s expiry retains the job and admitted receipt" % label)
    remaining = ref_entries()[other_key]
    ok("inelig_laptop" not in remaining and claims == ["claimed"] and remaining["state"] == "claimed",
       "%s expiry lets unrelated maintenance publish and the sweep claim queued work" % label)

# The landing's review: a /finish over that unresolved job is refused alone, so a flush still carries its neighbours.
for held in ({"running_on": "buildbox"}, {"pr": 7}):
    reset_queue()
    enqueue("--attended")
    s = q.Fleet(URL)
    s.do([dict(op="set", key=k, fields=held), dict(op="cancel", key=k, person=True, by="laptop")], "held cancel", defer=False)
    cancelled, admitted = ref_entries()[k], receipt()
    landing = {"op": "put", "key": k, "entry": dict(first("landing")["entry"], kind=q.FINISH, tip=TIP_A, job_id="landing-job")}
    beside = dict(first("beside")["entry"], branch="claude/laptop/2026-12-26-beside", topic="beside", job_id="beside-job")
    beside_key = q.key_of(str(SHOP), beside["branch"])
    for put in (landing, {"op": "put", "key": beside_key, "entry": beside}):
        q.outbox_add(put)
    q.flush(q.Fleet(URL))
    ok(beside_key in ref_entries() and not q.outbox_files(), "a landing over a held cancelled job never stops the outbox")
    ok(ref_entries()[k] == cancelled and receipt() == admitted, "  and the job and its admitted receipt stand")
    said = q.Fleet(URL).do([copy.deepcopy(landing)], "landing over a held cancel", defer=False)[0]
    ok(said.startswith("idea-refused:") and "still held" in said, "  and its caller is told why: %s" % said)

# A linked worktree is its primary; what close would not call unused, read does not call absent.
linked = BOX / "projects" / "shop-linked"
git_run(SHOP, "worktree", "add", "-q", "--detach", str(linked), "main")
reset_queue()
enqueue("--attended")
for action in ("read", "close"):
    rc, out, _ = run_q("idea", action, "--repo", linked, "--attempt", TOPIC_A)
    ok(rc == 0 and json.loads(out)["idea_receipt"] == receipt(), "%s from a linked worktree finds the admission" % action)
    rc, out, _ = run_q("idea", action, "--repo", BOX / "projects" / "mistyped", "--attempt", TOPIC_A)
    ok(rc == 4 and json.loads(out)["state"] == "unread", "%s of no checkout is unread" % action)
git_run(SHOP, "worktree", "remove", str(linked))
other_repo = make_repo("other")
rc, out, _ = run_q("idea", "read", "--repo", other_repo, "--attempt", TOPIC_A)
ok(rc == 4 and "another destination" in out, "read never says absent of an attempt admitted elsewhere")
reset_queue()
s = q.Fleet(URL)
base = s.fetch()
assert s.push(s.write({k: first("unreceipted")["entry"]}, "old writer's unreceipted job"), base)[0] == "ok"
rc, out, _ = idea("read")
ok(rc == 4 and out["state"] == "unread", "read never says absent beside an unreceipted job")

# One store per repo: a caller's confidential scope neither admits elsewhere nor reads, seals or writes --why outside it.
PRIV, SCOPE_REPO, SCOPE_URL = make_repo("secretshop"), make_repo("scope-queue"), BOX / "scope-queue.git"
scoped = BOX / "repos-scoped.json"
scoped.write_text(json.dumps({
    "repos": {"shop": {"berths": list(HOSTS)}, str(PRIV_PATH): {}},
    "scopes": {"priv": {"repos": [str(PRIV_PATH), str(SCOPE_REPO)], "confidential": True, "queue_repo": str(SCOPE_REPO), "berths": list(HOSTS)}}}) + "\n")
with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(scoped)}):
    st = q.scope_stores()["priv"][0]
    assert isinstance(st, q.Scope), q.scope_stores()
    reset_queue()
    rc, _, err = enqueue("--cwd", PRIV, "--idea-grant", json.dumps(grant()))
    ok(rc == 2 and "own queue alone" in err and receipt() is None and not st.entries(), "no admission outside the repo's own queue: %s" % err)
    enqueue("--attended")
    admitted, here = receipt(), os.getcwd()
    try:
        os.chdir(PRIV)
        for action in ("read", "close"):
            rc, out, _ = idea(action)
            ok(rc == 4 and out["state"] == "unread" and receipt() == admitted, "%s from inside a scope is unread" % action)
    finally:
        os.chdir(here)
    reset_queue()
    dirs = common.caller_dirs
    with patch.object(common, "caller_dirs", side_effect=lambda cwd, sid=None: list(dirs(cwd, None)) + ([str(PRIV)] if sid else [])):
        rc, out, _ = run_q("idea", "close", "--repo", SHOP, "--attempt", TOPIC_A, "--why", "scope words", env={"CLAUDE_CODE_SESSION_ID": "s-1"})
    ok(rc == 4 and "scope words" not in out and receipt() is None, "a scope's session writes no reason outside it after a cd")

    # A landing that fell back to a host's own folder gives the shared reservation back, with that copy's end, once it is known.
    WORDS = {"end word first": ("landed", [dict(state="ended", outcome=None), dict(state=q.LANDING, outcome="launched", pr=7),
                                          dict(state=q.DONE, proof={"road": "landed"})]),
             "cancelled idle": ("cancelled", [dict(state=q.DONE, proof={"road": "cancelled"})]),
             "cancelled with its pull request open": ("", [dict(state=q.LANDING, pr=7), dict(state=q.DONE, proof={"road": "cancelled"})]),
             "cancelled while it ran": ("", [dict(state="running", running_on="laptop"), dict(state=q.DONE, proof={"road": "cancelled"})])}
    for name, (road, words) in WORDS.items():
        shutil.rmtree(own(SCOPE_URL))
        subprocess.run(["git", "init", "-q", "--bare", str(SCOPE_URL)], check=True)
        q._FRESH.clear()
        st = q.scope_stores()["priv"][0]
        sk = q.key_of(str(PRIV), BR_A)
        job = dict(first("scoped")["entry"], key=sk, repo=q.repo_word(str(PRIV)), job_id="scoped-job", state=q.PARKED,
                   park={"reason": "land", "cls": "person", "code": "land", "at": now, "by": "laptop", "wake": None})
        row = dict(admitted, destination=job["repo"], job_id="scoped-job", entry_id="scoped")
        base = st.fetch()
        st.ideas = q.root_blob(st, json.dumps({"version": 1, "receipts": {job["repo"]: {TOPIC_A: row}}}), "scoped fixture")
        assert ir.row_ok(row, job["repo"], TOPIC_A) and st.push(st.write({sk: job}, "scoped fixture"), base)[0] == "ok"
        loc = q.Local("priv")
        put = {"op": "put", "key": sk, "person": True, "entry": dict(job, id="scoped-landing", kind=q.FINISH, tip=TIP_A, state="queued", job_id="scoped-landing")}
        put["entry"].pop("park")
        q.local_fallback_put(loc, st, put)
        assert st.entries()[sk]["state"] == q.TRANSFERRING, st.entries()
        for n, fields in enumerate(words, 1):
            loc.do([dict(op="set", key=sk, fields=fields)], "the local landing's words", defer=False)
            q.migrate_local("laptop")   # its orphan pass meets every state between two words
            held = sk in st.entries()
            ok(held == (n < len(words) or not road), "%s: word %d %s the reservation" % (name, n, "keeps" if held else "gives back"))
        loc.do([dict(op="remove", key=sk, migration="scoped-landing", transferred=True)], "the local copy leaves", defer=False)
        end = (st.entries(), q.idea_receipt(q.idea_doc(st), job["repo"], TOPIC_A))[1]
        ok(sk not in st.entries() and end["state"] == ("terminal" if road else "admitted")
           and (not road or end["terminal"]["proof"]["road"] == road), "%s: the release leaves the receipt %s" % (name, end["state"]))

if os.environ.get("IDEA_ADMISSION_CASES") == "close":
    print("%d failed" % len(fails) if fails else "all close cases passed")
    sys.exit(1 if fails else 0)

reset_queue()
for env in ({}, {"REGATTA_UNATTENDED": "1"}, {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"},
            {"CLAUDE_CODE_SESSION_ATTENDED": "0"}, {"DISPATCH_DEPTH": "2"}):
    rc, out, err = enqueue(*([] if not env else ["--attended"]), env=env)
    ok(rc == 2 and "grant" in err and not ref_entries() and not q.outbox_files(), "unattended put needs grant: %s" % env)

g = grant()
rc, out, err = enqueue("--idea-grant", json.dumps(g), env={"REGATTA_UNATTENDED": "1"})
rec, ents = receipt(), ref_entries()
ok(rc == 0 and len(ents) == 1 and rec and rec["job_id"] == next(iter(ents.values()))["job_id"]
   and rec["seed_tip"] == TIP_A and rec["authority"] == "grant" and json.loads(out)["idea_receipt"] == rec,
   "one publication commits the receipt with its admitted job: %s" % err)
before = json.dumps(ents, sort_keys=True)
rc, out, err = enqueue("--idea-grant", json.dumps(g), env={"DISPATCH_QUEUE_NOW": str(now + 70)})
ok(rc == 0 and json.dumps(ref_entries(), sort_keys=True) == before, "same grant put settles a lost reply, even after expiry")
rc, _, err = enqueue("--idea-grant", json.dumps(grant()))
ok(rc == 2 and "admitted already" in err and len(ref_entries()) == 1, "a fresh grant cannot reuse the attempt")

for flags in (("--seed-tip", "f" * 40, "--attended"),
              ("--idea-grant", json.dumps(dict(g, expires_at=now - 1))),
              ("--idea-grant", json.dumps(dict(g, mac="0" * 64)))):
    reset_queue()
    rc, _, err = enqueue(*flags)
    ok(rc == 2 and not ref_entries() and not receipt() and not q.outbox_files(), "bad tip, expired or tampered grant refuses: %s" % err.strip())
reset_queue()
with patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(now + 70)}):
    rc, _, err = enqueue("--idea-grant", json.dumps(g))
ok(rc == 2 and "expired" in err and not ref_entries(), "a correctly signed expired grant refuses")

for protocol in (5, 0):
    reset_queue(extra_rows={"buildbox": protocol})
    rc, _, err = enqueue("--attended")
    ok(rc == 2 and "protocol 6" in err and not ref_entries() and not q.outbox_files(), "every live writer must speak protocol 6")

# Races use independent clones and real bare-origin leases, with a deterministic interleaving.
for manual in (False, True):
    reset_queue()
    winner, loser = first("winner", grant(), manual), first("loser", grant())
    if manual:
        winner["idea_admission"]["grant"] = None
    push = q.Fleet.push
    injected, lost = [False], []

    def race(self, commit, base, guard=None):
        if not injected[0]:
            injected[0] = True
            peer = q.Fleet(URL)
            peer.clone = BOX / ("racer-%s.git" % manual)
            assert peer.do([winner], "winner", defer=False) == ["queued"]
        result = push(self, commit, base, guard=guard)
        lost.append(result[0])
        return result

    with patch.object(q.Fleet, "push", race):
        result = q.Fleet(URL).do([loser], "loser", defer=False)
    ok("lost" in lost and result[0].startswith("idea-refused:") and len(ref_entries()) == 1
       and receipt()["job_id"] == ref_entries()[winner["key"]]["job_id"]
       and receipt()["authority"] == ("manual" if manual else "grant"), "one job wins a stale-lease race, manual=%s" % manual)

ordinary = {"op": "put", "key": "ordinary", "entry": {"id": "ordinary", "repo": DEST,
            "branch": "claude/laptop/2026-12-29-ordinary", "topic": "ordinary", "state": "queued", "priority": "normal"}}
reset_queue()
push, injected = q.Fleet.push, [False]


def ordinary_race(self, commit, base, guard=None):
    if not injected[0]:
        injected[0] = True
        other = q.Fleet(URL)
        other.clone = BOX / "ordinary-racer.git"
        assert other.do([ordinary], "ordinary", defer=False) == ["queued"]
    return push(self, commit, base, guard=guard)


with patch.object(q.Fleet, "push", ordinary_race):
    rc, _, err = enqueue("--attended")
ok(rc == 0 and len(ref_entries()) == 2 and receipt(), "stale lease retries and preserves an ordinary job beside the idea")

reset_queue()
push = q.Fleet.push


def expire(self, commit, base, guard=None):
    os.environ["DISPATCH_QUEUE_NOW"] = str(now + 70)
    return "lost", "peer won the lease"


with patch.object(q.Fleet, "push", expire), patch.dict(os.environ):
    rc, _, err = enqueue("--idea-grant", json.dumps(g))
ok(rc == 2 and "expired" in err and not ref_entries() and not q.outbox_files(), "grant is judged again after a stale lease")

# The advisory hosts copy may be refused before a queue-only retry. That is another admission write try too.
for case in ("expired", "live", "ordinary"):
    reset_queue()
    copy_op = copy.deepcopy(ordinary) if case == "ordinary" else first("copy-" + case, grant())
    copy_op["entry"]["work"] = {"version": 1, "kind": "task", "original_id": "a" * 24, "bundle_id": "b" * 24,
                                "members": ["idea copy"], "first_put_at": now,
                                "planned": {"code": None, "tests": None}}
    real_git, pushes = q.Fleet.git, []

    def refuse_copy(self, *args, **kwargs):
        if args[0] == "push":
            pushes.append("--atomic" in args)
            if "--atomic" in args:
                os.environ["DISPATCH_QUEUE_NOW"] = str(now + (70 if case == "expired" else 1))
                return SimpleNamespace(returncode=128, stdout="", stderr="fatal: receiving end does not support --atomic push")
        return real_git(self, *args, **kwargs)

    with patch.object(q.Fleet, "git", refuse_copy), patch.dict(os.environ):
        said = q.Fleet(URL).do([copy_op], "advisory fallback", defer=False)
    if case == "expired":
        ok(said[0].startswith("idea-refused:") and "expired" in said[0] and pushes == [True]
           and not receipt() and not ref_entries() and not q.outbox_files(),
           "the advisory-copy fallback rejudges an expired grant before publishing a job or receipt: %r" % ((said, pushes),))
    else:
        entries = ref_entries()
        ok(said == ["queued"] and pushes == [True, False] and len(entries) == 1 and not q.outbox_files()
           and (case == "ordinary" and not receipt() or case == "live"
                and entries[copy_op["key"]]["job_id"] == receipt()["job_id"]),
           "the advisory-copy fallback still publishes the %s job atomically with its receipt, if any: %r" % (case, (said, pushes)))

reset_queue()
push = q.Fleet.push


def lost_reply(self, commit, base, guard=None):
    result = push(self, commit, base, guard=guard)
    assert result[0] == "ok", result
    return "down", "success reply lost"


with patch.object(q.Fleet, "push", lost_reply):
    rc, out, err = enqueue("--idea-grant", json.dumps(g))
ok(rc == 4 and q.IDEA_RETRY in err and receipt() and len(ref_entries()) == 1 and not q.outbox_files(),
   "lost success reply exits 4 and never enters the outbox")
before = ref_entries()
rc, out, err = enqueue("--idea-grant", json.dumps(g))
ok(rc == 0 and ref_entries() == before and json.loads(out)["idea_receipt"] == receipt(), "sending again reads back the one admitted")

for target, method in ((q.Fleet, "fetch"), (q.Hosts, "fetch"), (q, "origin_tip")):
    reset_queue()
    kw = {"return_value": None} if method == "origin_tip" else {"side_effect": q.Unreachable("silent")}
    with patch.object(target, method, **kw):
        rc, _, err = enqueue("--attended", "--seed-tip", TIP_A)
    ok(rc == 4 and q.IDEA_RETRY in err and not q.outbox_files() and not ref_entries(), "silent %s.%s leaves no queued put or outbox" % (target.__name__, method))

reset_queue()
s = q.Fleet(URL)
with patch.object(q, "_idea_protocol_error", side_effect=q.Unreachable("silent hosts")):
    result = s.do([first(attended=True), ordinary], "mixed", defer=False)
ok(result[0].startswith("idea-unread:") and result[1] == "queued" and list(ref_entries()) == ["ordinary"], "unread idea admission never blocks an ordinary put beside it")

reset_queue()
initial_note = ["--arg=--note", "--arg=initial task"]
with patch.object(q.Fleet, "push", lost_reply):
    rc, _, err = enqueue("--attended", "--seed-tip", TIP_A, *initial_note)
ok(rc == 4 and receipt()["authority"] == "manual" and not q.outbox_files(),
   "an attended first put records manual authority despite a lost reply")
manual_job = receipt()["job_id"]
with patch.object(q, "origin_tip", return_value=None) as origin_read:
    rc, out, err = enqueue("--attended", "--seed-tip", TIP_A, *initial_note)
ok(rc == 0 and not origin_read.called and len(ref_entries()) == 1 and receipt()["job_id"] == manual_job
   and json.loads(out).get("idea_receipt") == receipt() and not q.outbox_files(),
   "the same manual put with --seed-tip settles its lost reply without reading origin: " + err)
with patch.object(q, "origin_tip", return_value=None) as origin_read:
    rc, _, err = enqueue("--attended", "--seed-tip", "f" * 40)
ok(rc == 4 and origin_read.called and receipt()["job_id"] == manual_job and not q.outbox_files(),
   "a continuation's different seed tip still needs live origin")
rc, out, err = enqueue("--attended", *initial_note)
ok(rc == 0 and len(ref_entries()) == 1 and receipt()["job_id"] == manual_job
   and json.loads(out).get("idea_receipt") == receipt(),
   "sending the manual put again reads back the same admitted job and receipt")
s = q.Fleet(URL)
entries = s.entries()
k = q.key_of(str(SHOP), BR_A)
ran = entries[k]
ran.update(state="running", session="manual-first-run", started=now - 10, claimed_at=now - 20,
           running_on="laptop", claimed_by="laptop", lease_n=1)
q._attempt(ran, {}, "built", None, "built", now)
next_entry = first("manual-next")["entry"]
next_entry["args"] = ["--note", "next task"]
q.ledger_take_next(ran, next_entry, "laptop", now + 1)
assert s.push(s.write(entries, "manual job advanced"), s.cached())[0] == "ok"
advanced, admitted_blob = ref_entries(), ref_receipts_blob()
with patch.object(q, "origin_tip", return_value=None) as origin_read:
    rc, out, err = enqueue("--attended", "--seed-tip", TIP_A, *initial_note)
ok(rc == 0 and not origin_read.called and ref_entries() == advanced and ref_receipts_blob() == admitted_blob
   and json.loads(out).get("idea_receipt") == receipt() and not q.outbox_files(),
   "the original manual admission retry acknowledges its receipt without replacing the queued next task: " + err)
rc, out, err = enqueue("--attended", "--arg=--note", "--arg=intentional continuation")
ok(rc == 0 and ref_entries()[k]["args"] == ["--note", "intentional continuation"]
   and ref_entries()[k]["job_id"] == manual_job and ref_receipts_blob() == admitted_blob,
   "a different manual task retains ordinary continuation rights and the admitted job")
blob = ref_receipts_blob()
q.Fleet(URL).do([ordinary], "ordinary beside idea", defer=False)
ok(ref_receipts_blob() == blob and len(ref_entries()) == 2, "ordinary write preserves the receipt byte for byte")
local = q.Local("idea-admission-local")
ok(local.do([first(attended=True)], "unsupported") == ["idea-refused: unsupported store or writer"], "Local cannot keep a receipt and refuses")

# The later put keeps main's outbox policy, while the receipt continues to name the same job.
s = q.Fleet(URL)
entries = s.entries()
k = q.key_of(str(SHOP), BR_A)
entries[k]["history"] = [{"session": "sess-offline-ran", "outcome": "lost"}]
assert s.push(s.write(entries, "a run ended"), s.cached())[0] == "ok"
later = first("offline-later")
later.pop("idea_admission")
later["entry"].update(job_id="later-id", step=1, lease_n=0, history=[], needs=["keep"])
with patch.object(q.Fleet, "fetch", side_effect=q.Unreachable("silent later")):
    said = s.do([later], "later put")
ok(said == ["replaced"] and len(q.outbox_files()) == 1 and q.outbox_ops()[0]["entry"]["id"] == "offline-later",
   "an admitted job's later put still takes the ordinary outbox policy")
q._DOWN.clear()
with patch.object(q.Fleet, "push", return_value=("lost", "peer won the lease")), patch.object(q, "TRIES", 1):
    projected = list(q._has_reads([s])())[0][1]
ok(projected[k]["id"] == "offline-later" and projected[k]["job_id"] == receipt()["job_id"]
   and q.outbox_files() and ref_entries()[k]["id"] != "offline-later",
   "has projects a pending continuation after an unsuccessful flush, keeping its admitted job")
q.flush(s)
ok(not q.outbox_files() and ref_entries()[k]["job_id"] == receipt()["job_id"],
   "later replay keeps the admitted job id")

# Hand-back history alone must not lend a grantless caller a first run.
s, op = q.Fleet(URL), first("later")
op.pop("idea_admission")
entries = ref_entries()
k = op["key"]
entries[k]["history"] = [{"outcome": "failed", "code": "refused", "session": ""}]
state = {"doc": ref_receipts(), "changed": False, "store": s, "base": s.cached()}
got, _ = q._apply_idea_op(entries, op, [], None, state)
ok(got[0][1].startswith("idea-refused:") and entries[k]["id"] != "later", "failed claim never authorizes unattended takeover")
entries[k]["history"][0]["session"] = "sess-ran"
op["entry"].update(job_id="new-id", step=1, lease_n=0, history=[], needs=["keep"])
got, _ = q._apply_idea_op(entries, op, [], None, state)
ok(got[0][1] == "replaced" and entries[k]["job_id"] == receipt()["job_id"], "after a real run a later put takes ordinary rules and keeps its job id")
op["entry"].update(kind=q.FINISH, tip=TIP_A)
empty = {"doc": ir.parse(b""), "changed": False}
with patch.object(q, "ship_apply", return_value=([(True, "queued")], [])) as applied:
    q._apply_idea_op({}, op, [], None, empty)
    ok(applied.called and not empty["changed"], "a landing needs no receipt")
for row in (dict(receipt(), branch=BR_A + "x"), {"state": "sealed"}):
    barred = {"doc": {"receipts": {DEST: {TOPIC_A: row}}}, "changed": False}
    got, _ = q._apply_idea_op({}, op, [], None, barred)
    ok(got[0][1].startswith("idea-refused:"), "sealed or differently admitted attempt refuses a landing")

# A landing needs no admission receipt, including while lease contention keeps it in the outbox.
reset_queue()
s = q.Fleet(URL)
landing = first("pending-landing")
landing.pop("idea_admission")
landing["entry"].update(kind=q.FINISH, tip=TIP_A)
with patch.object(q.Fleet, "push", return_value=("lost", "peer won the lease")), patch.object(q, "TRIES", 1):
    said = s.do([landing], "pending landing")
    with patch.object(q, "stores", return_value=[s]):
        rc, out, err = run_q("has", "--repo", SHOP, "--branch", BR_A, "--state", "queued")
ok(said == ["queued"] and rc == 3 and "queued" in out and q.outbox_files()
   and not ref_entries() and not receipt(),
   "has sees an idea landing after unsuccessful flushes without inventing a receipt: " + err)
q.flush(s)
ok(not q.outbox_files() and ref_entries()[k]["id"] == "pending-landing" and not receipt(),
   "the pending landing flushes under ordinary policy without an admission receipt")

# A failed landing is parked in the ledger, even while its cancel-facing entry is ended.
reset_queue()
rc, _, err = enqueue("--idea-grant", json.dumps(grant()))
assert rc == 0, err
s = q.Fleet(URL)
admitted = s.entries()
k = q.key_of(str(SHOP), BR_A)
original = copy.deepcopy(admitted[k])
tomb = copy.deepcopy(original)
tomb.update(kind=q.FINISH, state="ended", outcome="failed", code="died", tip=TIP_A,
            session="landing-ran", started=now - 10, ended_at=now - 1,
            history=[{"session": "build-ran", "outcome": "built"}])
assert q.entry_done(tomb) and q.ledger_state(tomb) == q.PARKED
admitted[k] = tomb
assert s.push(s.write(admitted, "failed landing"), s.cached())[0] == "ok"
blob = ref_receipts_blob()
rc, _, err = enqueue("--attended")
ok(rc == 0 and ref_entries()[k].get("kind") != q.FINISH
   and ref_entries()[k]["job_id"] == original["job_id"] and ref_receipts_blob() == blob,
   "an attended build after a failed landing retains the admitted job and receipt: " + err)

state = {"doc": ref_receipts(), "changed": False, "store": s}
resume = {"op": "resume", "key": k, "repo": DEST, "branch": BR_A, "copy_id": "answer-1",
          "ceiling": "default", "from": "laptop", "at": now, "fallback": copy.deepcopy(original),
          "held": {"host": "laptop", "why": "answers wait here"}}
unrun = copy.deepcopy(original)
unrun.update(wip_hold="owner's hold", prefer="buildbox")
entries = {k: copy.deepcopy(unrun)}
got, _ = q._apply_idea_op(entries, resume, [], None, state)
ok(got[0][1].startswith("idea-refused:") and entries[k] == unrun,
   "an unattended resume cannot pin or clear the WIP hold before the admitted job runs")
for history in ([], [{"session": "", "outcome": "failed"}]):
    entries = {k: dict(copy.deepcopy(unrun), history=history)}
    before = copy.deepcopy(entries)
    got, _ = q._apply_idea_op(entries, resume, [], None, state)
    ok(got[0][1].startswith("idea-refused:") and entries == before,
       "empty or pre-start-failure history lends a resume no run authority")
entries = {k: copy.deepcopy(unrun)}
got, _ = q._apply_idea_op(entries, dict(resume, idea_attended=True), [], None, state)
ok(got[0][1] == "kept" and entries[k]["job_id"] == original["job_id"]
   and "--resumed" in entries[k]["args"] and not entries[k].get("wip_hold")
   and entries[k]["host"] == "laptop", "an attended resume takes ordinary guarded-resume policy before a first run")

live = dict(copy.deepcopy(original), state="running", session="live-build", started=now - 10,
            running_on="laptop", claimed_by="laptop", lease_n=1)
entries, ordinary_entries = {k: copy.deepcopy(live)}, {k: copy.deepcopy(live)}
ordinary_got, _ = q.ship_apply(ordinary_entries, [resume], [], None, idea_checked=True)
got, _ = q._apply_idea_op(entries, resume, [], None, state)
ok(got == ordinary_got == [(True, "queued")] and entries == ordinary_entries
   and entries[k]["replace"]["id"] == "answer-1"
   and entries[k]["replace"]["job_id"] == original["job_id"],
   "an answer during a live build records the ordinary replacement under the admitted job")

def foreign_replacement(entries, ops, moves, ships, **kwargs):
    entries[k]["replace"] = {"id": "foreign-answer", "job_id": "another-job"}
    return [(True, "queued")], []

entries = {k: copy.deepcopy(live)}
with patch.object(q, "ship_apply", side_effect=foreign_replacement):
    got, _ = q._apply_idea_op(entries, resume, [], None, state)
ok(got[0][1].startswith("idea-refused:") and entries[k] == live,
   "a replacement introducing another job is refused without changing the running job")
entries = {k: dict(copy.deepcopy(tomb), outcome="cancelled")}
before = copy.deepcopy(entries)
got, _ = q._apply_idea_op(entries, dict(resume, idea_attended=True), [], None, state)
ok(got[0][1].startswith("idea-refused:") and entries == before,
   "attendance never revives a terminal admitted job")
entries = {k: dict(copy.deepcopy(tomb), session="", started=None, history=[])}
before = copy.deepcopy(entries)
got, _ = q._apply_idea_op(entries, resume, [], None, state)
ok(got[0][1].startswith("idea-refused:") and entries == before,
   "an ended landing's unrun build fallback needs build continuation authority")
with patch.object(q, "ship_apply", return_value=([(True, "queued")], [])) as applied:
    landing_resume = dict(resume, fallback=dict(original, kind=q.FINISH))
    q._apply_idea_op({k: dict(original, kind=q.FINISH)}, landing_resume, [], None,
                     {"doc": ir.parse(b""), "changed": False})
    ok(applied.called, "a landing resume still needs neither a receipt nor build continuation authority")

# Exercise cmd_resume too: it carries attendance onto the stored op, never inventing it.
reset_queue()
rc, _, err = enqueue("--idea-grant", json.dumps(grant()))
assert rc == 0, err
before = ref_entries()
rc, _, err = enqueue("--resume", env={"REGATTA_UNATTENDED": "1"})
ok(rc == 4 and ref_entries() == before, "cmd_resume refuses an unrun grantless unattended build")
rc, _, err = enqueue("--resume", "--attended", env={"REGATTA_UNATTENDED": "1"})
ok(rc == 4 and ref_entries() == before, "an unattended environment cannot claim resume attendance")
rc, _, err = enqueue("--resume", "--attended")
ok(rc == 0 and ref_entries()[k]["job_id"] == before[k]["job_id"]
   and "--resumed" in ref_entries()[k]["args"], "cmd_resume carries an attended caller onto the continuation: " + err)

# Prior-run authority belongs to the job even after a new step and many pre-start refusals.
reset_queue()
with patch.object(q, "put_proof", side_effect=AssertionError("a first admission must reach its receipt judge")):
    rc, _, err = enqueue("--idea-grant", json.dumps(grant()), env={"REGATTA_UNATTENDED": "1"})
assert rc == 0, err
s = q.Fleet(URL)
entries = s.entries()
cold = copy.deepcopy(entries[k])
ran = copy.deepcopy(cold)
ran.update(state="running", session="real-build", started=now - 10, claimed_at=now - 20,
           running_on="laptop", claimed_by="laptop", lease_n=1)
q._attempt(ran, {}, "built", None, "built", now)
q.ledger_take_next(ran, first("recorded-next")["entry"], "laptop", now + 1)
resume_after_trim = {"op": "resume", "key": k, "repo": DEST, "branch": BR_A, "copy_id": "after-trim",
                     "ceiling": "default", "from": "laptop", "at": now + 100}
state = {"doc": ref_receipts(), "changed": False, "store": s}
ok(q._idea_continues(state["doc"], {k: ran}, resume_after_trim), "a real run authorizes its recorded next step")

def refuse_before_start(entry):
    for i in range(q.HISTORY_KEEP + 1):
        entry.update(state="claimed", claimed_by="laptop", claimed_at=now + i + 2,
                     lease_n=entry["lease_n"] + 1)
        q._attempt(entry, {}, "failed", "arm", "arm-refused", now + i + 3)
        q.ledger_free(entry)
        entry["state"] = "queued"

refuse_before_start(ran)
ok(len(q.history_of(ran)) == q.HISTORY_KEEP and not q.step_counted(ran)
   and any(row.get("session") == "real-build" for row in q.history_of(ran)),
   "history trimming preserves the job's newest real run without spending the next step's budget")
resumed = {k: copy.deepcopy(ran)}
got, _ = q._apply_idea_op(resumed, resume_after_trim, [], None, state)
ok(got[0][1] == "kept" and resumed[k]["job_id"] == cold["job_id"],
   "an unattended resume retains prior-run authority after more than 30 sessionless arm refusals")
never_ran = copy.deepcopy(cold)
refuse_before_start(never_ran)
unrun = {k: copy.deepcopy(never_ran)}
got, _ = q._apply_idea_op(unrun, resume_after_trim, [], None, state)
ok(got[0][1].startswith("idea-refused:") and unrun[k] == never_ran
   and not any(row.get("session") for row in q.history_of(never_ran)),
   "history trimming grants no authority to a job whose attempts all failed before a start")

# A later unattended put takes the same closed-PR gate and claim marker as an ordinary put.
entries[k] = ran
assert s.push(s.write(entries, "the admitted job ran and returned to queued"), s.cached())[0] == "ok"
before, blob = ref_entries(), ref_receipts_blob()
with patch.object(q, "landed_or_closed", return_value=("closed", "its PR closed at the unchanged head")) as proof:
    rc, out, err = enqueue(env={"REGATTA_UNATTENDED": "1"})
ok(rc == 0 and proof.called and json.loads(out)["result"].startswith("closed unmerged:")
   and ref_entries() == before and ref_receipts_blob() == blob and not q.outbox_files(),
   "a closed unmerged PR stops an unattended idea continuation before it queues")
with patch.object(q, "landed_or_closed", return_value=None):
    rc, _, err = enqueue(env={"REGATTA_UNATTENDED": "1"})
continued = ref_entries()[k]
ok(rc == 0 and continued.get("put_unattended") is True and continued["job_id"] == cold["job_id"]
   and ref_receipts_blob() == blob, "an unattended continuation carries the ordinary claim-proof marker and job id")

def closed_at_claim(repo, branch, tip, **kwargs):
    return ("closed", "its PR closed after the put") if kwargs.get("closed") else None

with patch.object(q, "landed_or_closed", side_effect=closed_at_claim) as proof:
    got = q.own_proof("idea-continuation-claim", continued, t=now + 1000)
ok(got and got[0] == "closed" and proof.call_args.kwargs.get("closed") is True,
   "a PR closed after the continuation put is still caught at claim time")
with patch.object(q, "put_proof") as proof:
    rc, _, err = enqueue("--attended")
ok(rc == 0 and not proof.called and not ref_entries()[k].get("put_unattended"),
   "an attended continuation keeps the ordinary person's closed-PR policy")

# 13. Real `dispatch` CLI: no one-shot fallback without queue home, and SSH relay (unattended & attended)
reset_queue()
# Stand-in launchctl (records plist paths, never touches real launchd)
stub_bin = BOX / "stubs"
stub_bin.mkdir(exist_ok=True)
lc_stub = stub_bin / "launchctl"
lc_stub.write_text("#!/bin/sh\nexit 0\n")
lc_stub.chmod(0o755)
ssh_log = BOX / "ssh.log"
# Real sh -c "$*" SSH stand-in (traps-suites.md: faithfully splits/runs remote command like ssh!)
ssh_stub = stub_bin / "ssh"
ssh_stub.write_text(
    "#!/bin/sh\n"
    "while [ $# -gt 0 ]; do case \"$1\" in -o) shift 2;; -*) shift;; *) break;; esac; done\n"
    "host=\"$1\"; shift\n"
    "printf '%s :: %s\\n' \"$host\" \"$*\" >> \"" + str(ssh_log) + "\"\n"
    "exec env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED -u AUTOFINISH_CALLER_UNATTENDED "
    "-u CLAUDE_CODE_DISABLE_BACKGROUND_TASKS -u CLAUDE_CODE_SESSION_ID -u CLAUDECODE "
    "-u DISPATCH_WIP_ATTENDED -u DISPATCH_WIP_UNATTENDED "
    "DISPATCH_HOST=buildbox DISPATCH_LAUNCHCTL=\"" + str(lc_stub) + "\" "
    "sh -c \"$*\"\n"
)
ssh_stub.chmod(0o755)

base_disp_env = dict(os.environ,
                     HOME=str(BOX / "disp-box"),
                     DISPATCH_SSH=str(ssh_stub),
                     DISPATCH_LAUNCHCTL=str(lc_stub),
                     DISPATCH_HOST="laptop",
                     DISPATCH_NEXT_DELAY="120")
Path(base_disp_env["HOME"], "projects").mkdir(parents=True, exist_ok=True)
# Link BOX/projects/shop under disp-box/projects/shop so peer_dir matches the projects folder
shop_link = Path(base_disp_env["HOME"], "projects", "shop")
if not shop_link.exists():
    os.symlink(str(SHOP), str(shop_link))

rc, _, err = enqueue("--idea-grant", json.dumps(grant()))
assert rc == 0, err
before = ref_entries()
for attended in (False, True):
    env = dict(base_disp_env, CLAUDE_CODE_SESSION_ID="typing-session")
    if not attended:
        env["REGATTA_UNATTENDED"] = "1"
    result = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), "--resume-entry"],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
    ok((result.returncode == 0 and ref_entries()[k]["job_id"] == before[k]["job_id"]
        and "--resumed" in ref_entries()[k]["args"]) if attended else
       (result.returncode == 4 and ref_entries() == before),
       "dispatch carries typing-host resume attendance=%s: %s" % (attended, result.stderr.strip()))
reset_queue()

# 13a. Relay unattended idea dispatch WITHOUT grant over SSH -> refused on peer!
ssh_log.write_text("")
env_unatt = dict(base_disp_env, REGATTA_UNATTENDED="1")
r_ssh_u = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), "--on", "buildbox"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_unatt)
ssh_text_u = ssh_log.read_text()
plists_u = list((Path(base_disp_env["HOME"]) / ".local/state/wharf-runs/jobs").glob("*.plist"))
ok(r_ssh_u.returncode == 0 and "REGATTA_UNATTENDED=" not in ssh_text_u   # the peer would read an inherited rank as a raise
   and "--wip-caller unattended" in ssh_text_u and len(plists_u) == 1
   and not ref_entries(),
   "SSH relay schedules the first put as unattended, without admitting a job: " + r_ssh_u.stderr)
for p in plists_u:
    mark = plistlib.loads(p.read_bytes()).get("EnvironmentVariables") or {}
    ok(mark.get("DISPATCH_WIP_UNATTENDED") == "1" and "DISPATCH_WIP_ATTENDED" not in mark,
       "unattended peer fire carries no manual admission authority")
    rc, _, err = enqueue("--unattended", env={"DISPATCH_WIP_UNATTENDED": mark["DISPATCH_WIP_UNATTENDED"]})
    ok(rc == 2 and "grant" in err and not ref_entries(), "the carried unattended put is refused without its grant")
    p.unlink()

# 13b. --idea-grant refuses SSH relay via --on peer (host-local HMAC key), and skips DISPATCH_DEFAULT_ON to enqueue locally
ssh_log.write_text("")
grant_ssh = ir.issue_grant(cfg, destination=q.repo_word(str(shop_link.resolve())), attempt=TOPIC_A,
                           branch=BR_A, seed_tip=TIP_A, issued_at=now - 10, expires_at=now + 3600)
r_ssh_g = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), "--on", "buildbox",
                          "--idea-grant", json.dumps(grant_ssh)],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_unatt)
ok(r_ssh_g.returncode == 2 and "cannot be relayed over ssh" in r_ssh_g.stderr and not ssh_log.read_text().strip(),
   "--on peer with --idea-grant refuses ssh relay (host-local grant key, rc=%d)" % r_ssh_g.returncode)
env_def_on = dict(env_unatt, DISPATCH_DEFAULT_ON="buildbox")
r_def_g = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), "--queue-only",
                          "--idea-grant", json.dumps(grant_ssh)],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_def_on)
rec_def = receipt()
ok(r_def_g.returncode == 0 and not ssh_log.read_text().strip() and rec_def is not None and rec_def["authority"] == "grant",
   "DISPATCH_DEFAULT_ON with --idea-grant enqueues locally on shared queue without ssh relay (rc=%d)" % r_def_g.returncode)
for p in (Path(base_disp_env["HOME"]) / ".local/state/wharf-runs/jobs").glob("*.plist"):
    p.unlink()
reset_queue()

# 13c. Relay attended idea dispatch over SSH -> peer schedules plist with DISPATCH_WIP_ATTENDED=1
ssh_log.write_text("")
env_att = dict(base_disp_env, CLAUDE_CODE_SESSION_ID="sess-idea-s6-att")
r_ssh_a = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), "--on", "buildbox"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_att)
plists_a = list((Path(base_disp_env["HOME"]) / ".local/state/wharf-runs/jobs").glob("*.plist"))
ok(r_ssh_a.returncode == 0 and len(plists_a) == 1 and "--wip-caller attended" in ssh_log.read_text(),
   "attended dispatch relays attendance over ssh (rc=%d)" % r_ssh_a.returncode)
if plists_a:
    pd_a = plistlib.loads(plists_a[0].read_bytes())
    penv_a = pd_a.get("EnvironmentVariables") or {}
    ok(penv_a.get("DISPATCH_WIP_ATTENDED") == "1" and "DISPATCH_WIP_UNATTENDED" not in penv_a,
       "peer plist carries DISPATCH_WIP_ATTENDED=1 for attended manual admission at fire")
    for p in plists_a:
        p.unlink()

# 13d. Direct attended dispatch (local, no --on) admits manual receipt; direct unattended without grant refused
reset_queue()
r_dir_u = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), "--queue-only"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_unatt)
ok(r_dir_u.returncode == 2 and "needs the starter's grant" in r_dir_u.stderr and not ref_entries(),
   "direct unattended dispatch --queue-only refuses idea seed without grant (rc=%d)" % r_dir_u.returncode)

# A resend reaches the queue's receipt before dispatch asks whether origin still has the seed.
reset_queue()
reply_grant = grant()
real_push = q.Fleet.push

def lost_dispatch_reply(self, commit, base, guard=None):
    result = real_push(self, commit, base, guard=guard)
    assert result[0] == "ok", result
    return "down", "admission reply lost"

with patch.object(q.Fleet, "push", lost_dispatch_reply):
    rc, _, err = enqueue("--idea-grant", json.dumps(reply_grant), env={"REGATTA_UNATTENDED": "1"})
assert rc == 4 and receipt() and not q.outbox_files(), err
admitted_receipt = receipt()
origin = Path(git_run(SHOP, "config", "--get", "remote.origin.url"))
git_run(origin, "update-ref", "-d", "refs/heads/" + BR_A)
retry_args = [DISPATCH, BR_A, "--repo", str(shop_link), "--queue-only", "--idea-grant", json.dumps(reply_grant)]
result = subprocess.run(retry_args, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_unatt)
ok(result.returncode == 0 and receipt() == admitted_receipt and len(ref_entries()) == 1
   and ref_entries()[k]["job_id"] == admitted_receipt["job_id"] and not q.outbox_files(),
   "dispatch settles a lost admission reply after origin deletes the seed: " + result.stderr.strip())
git_run(origin, "update-ref", "refs/heads/" + BR_A, TIP_A)
silent_origin = origin.with_name("silent-origin.git")
origin.rename(silent_origin)
try:
    result = subprocess.run(retry_args, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_unatt)
    ok(result.returncode == 0 and receipt() == admitted_receipt and len(ref_entries()) == 1
       and ref_entries()[k]["job_id"] == admitted_receipt["job_id"] and not q.outbox_files(),
       "dispatch settles the same admission while origin does not read: " + result.stderr.strip())
    reset_queue()
    for p in (Path(base_disp_env["HOME"]) / ".local/state/wharf-runs/jobs").glob("*.plist"):
        p.unlink()
    result = subprocess.run(retry_args, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_unatt)
    ok(result.returncode == 4 and q.IDEA_RETRY in result.stderr and not receipt() and not ref_entries()
       and not q.outbox_files()
       and not list((Path(base_disp_env["HOME"]) / ".local/state/wharf-runs/jobs").glob("*.plist")),
       "a fresh dispatch with unread origin exits 4, without an outbox or one-shot: " + result.stderr.strip())
finally:
    silent_origin.rename(origin)
git_run(origin, "update-ref", "-d", "refs/heads/" + BR_A)
result = subprocess.run(retry_args, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_unatt)
ok(result.returncode == 2 and "idea seed is not on origin" in result.stderr and not receipt()
   and not ref_entries() and not q.outbox_files(),
   "a fresh dispatch still validates origin's seed tip: " + result.stderr.strip())
git_run(origin, "update-ref", "refs/heads/" + BR_A, TIP_A)

# The landing review's cases. A failed second read of the queue, made to judge the protocol, costs the round nothing.
reset_queue()
s = q.Fleet(URL)
OTHER = ir.make_topic("note-ffffffffffff", "ffffffffffff")
s.do([ordinary], "seed", defer=False)
kept_row = {"version": 1, "destination": DEST, "attempt": OTHER, "idea_key": "note-ffffffffffff", "state": "admitted",
            "branch": "claude/laptop/2026-12-26-" + OTHER, "seed_tip": "a" * 40, "job_id": "oj", "entry_id": "o",
            "authority": "manual", "grant_id": None, "admitted_at": now, "admitted_by": "laptop"}
entries = s.entries()
s.ideas = q.root_blob(s, json.dumps({"version": 1, "receipts": {DEST: {OTHER: kept_row}}}) + "\n", "the idea receipts")
s.retirements = {"oldhost": {"retired": True, "at": now, "who": "o", "why": "gone", "from": "laptop"}}
assert s.push(s.write(entries, "seed the root's files"), s.cached())[0] == "ok"
real_git, real_protocol = q.Fleet.git, q.protocol_hosts


def no_tree(self, *args, **kwargs):
    if args[0] == "ls-tree":
        return SimpleNamespace(returncode=128, stdout="", stderr="fatal: injected")
    return real_git(self, *args, **kwargs)


def torn_protocol(*args):
    with patch.object(q.Fleet, "git", no_tree):
        return real_protocol(*args)


beside = copy.deepcopy(ordinary)
beside["key"] = beside["entry"]["id"] = beside["entry"]["topic"] = "beside"
beside["entry"]["branch"] += "-beside"
blob = ref_receipts_blob()
with patch.object(q, "protocol_hosts", torn_protocol):
    said = q.Fleet(URL).do([first(attended=True), beside], "a torn second read", defer=False)
s = q.Fleet(URL)
ok(said[0].startswith("idea-unread:") and said[1] == "queued" and sorted(s.entries()) == ["beside", "ordinary"]
   and ref_receipts_blob() == blob and "oldhost" in s.retirements,
   "a failed protocol read beside a write keeps the receipts and the retirement register: %r" % said)

# One command typed twice in a session is one put: what each call mints is no part of it.
reset_queue()
call = ["--attended", "--env", "DISPATCH_MODE=ask", "--env", "DISPATCH_DEPTH=1", "--env"]
rc, _, err = enqueue(*call, "DISPATCH_SID=aaaaaaaa-0000-4000-8000-000000000001")
assert rc == 0, err
s, k = q.Fleet(URL), q.key_of(str(SHOP), BR_A)
queued = s.entries()


def stand(**fields):
    """The admitted job's entry as it would stand later, written over the one queued."""
    reads = q.Fleet(URL)
    entries = reads.entries()
    entries[k] = dict(copy.deepcopy(queued[k]), **fields)
    assert reads.push(reads.write(entries, "the job went on"), reads.cached())[0] == "ok"
    return ref_entries()


again = [*call, "DISPATCH_SID=aaaaaaaa-0000-4000-8000-000000000002"]
live_fields = {"state": "running", "session": "peer-run", "started": now - 10, "claimed_at": now - 20,
               "running_on": "buildbox", "claimed_by": "buildbox", "lease_n": 1}
before = stand(**live_fields)
rc, out, err = enqueue(*again)
ok(rc == 0 and json.loads(out)["idea_receipt"] == receipt() and json.loads(out)["result"] == "queued" and ref_entries() == before,
   "a second session link id is still the same put, read back over its running job: " + err)

# The same put over a job nothing will start says so, and a person's own words reach the ordinary rules.
park = {"code": "budget", "reason": "step budget spent", "wake": "person", "at": now, "class": "job"}
before = stand(state="parked", park=park)
rc, out, err = enqueue(*again)
ok(rc == 3 and json.loads(out)["result"] == "busy parked: step budget spent" and json.loads(out)["idea_receipt"] == receipt()
   and ref_entries() == before, "the same put over a parked job answers its park: %s%s" % (out, err))
rc, out, err = enqueue(*again, "--person")
ok(rc == 0 and ref_entries()[k]["state"] == "queued" and ref_entries()[k]["job_id"] == receipt()["job_id"],
   "a person's word clears the park and keeps the admitted job: " + err)
before = stand(state="done", proof={"road": "landed", "at": now})
rc, out, err = enqueue(*again)
ok(rc == 3 and json.loads(out)["result"].startswith("busy done") and ref_entries() == before,
   "the same put over a done job starts nothing and says it ended: %s%s" % (out, err))

# A person's --replace over the running build is recorded under the admitted job.
stand(**live_fields)
rc, out, err = enqueue(*again, "--replace")
ok(rc == 0 and json.loads(out)["result"] == "replace recorded"
   and ref_entries()[k]["replace"]["job_id"] == ref_entries()[k]["job_id"] == receipt()["job_id"],
   "a person's --replace is recorded for the admitted job: %s%s" % (out, err))

# A continuation whose job ended before its write is told that, not that its branch is wrong.
late = first("late")
late.pop("idea_admission")
state = {"doc": ref_receipts(), "changed": False, "store": s}
got, _ = q._apply_idea_op({k: dict(copy.deepcopy(queued[k]), state="done")}, late, [], None, state)
ok("the admitted job ended" in got[0][1], "a continuation past its job's end names the end: %r" % (got,))

# A later put waits in the outbox while the receipts do not read, as behind a torn ref.
stand(history=[{"session": "sess-ran", "outcome": "lost"}])
s, late = q.Fleet(URL), first("late")
late.pop("idea_admission")
s.ob_add(late)
with patch.object(q, "idea_doc", side_effect=q.Torn("torn receipts")):
    q.flush(s)
ok(len(q.outbox_files()) == 1 and not list((q.outbox_dir() / "kept").glob("*.json")),
   "a later put waits in the outbox while the receipts do not read")

# A first put refused for a standing reason says it, never `send it again`.
for branch, code, words in ((BR_A, 3, "busy landing"), (BR_A.replace("laptop", "buildbox"), 3, "busy landing")):
    reset_queue()
    held = first("held")["entry"]
    held.update(kind=q.FINISH, tip=TIP_A, branch=branch, state=q.LANDING, pr=7, job_id="held-job", step=1,
                step_since=0, history=[], lease_n=1)
    s = q.Fleet(URL)
    s.fetch()
    assert s.push(s.write({k: held}, "a landing with no receipt"), s.cached())[0] == "ok"
    rc, out, err = enqueue("--attended")
    ok(rc == code and words in out + err and q.IDEA_RETRY not in err and not receipt(),
       "a first put behind %s's landing says what holds the key: rc=%s %s%s" % (branch, rc, out, err))

# A landing needs no receipt in this host's own folder either.
local = q.Local("idea-landing-local")
landing = first("local-landing")
landing.pop("idea_admission")
landing["entry"].update(kind=q.FINISH, tip=TIP_A)
ok(local.do([landing], "a landing kept here") == ["queued"], "this host's own folder takes an idea's landing")

# No remote named origin is no silence: no wait gives the clone one.
bare = make_repo("no-origin", with_origin=False)
try:
    q.idea_seed_tip(str(bare), BR_A)
    ok(False, "a clone with no origin refuses the seed")
except q.Refused as x:
    ok("needs a remote named origin" in str(x), "a clone with no origin refuses the seed")

# A lost reply leaves the worktree's lock handed over: the run it may have queued finds the mark.
reset_queue()
tree = SHOP / ".claude" / "worktrees" / TOPIC_A
git_run(SHOP, "worktree", "add", "-q", str(tree), BR_A)
lock = Path(git_run(tree, "rev-parse", "--absolute-git-dir")) / "claude"
lock.mkdir(exist_ok=True)
common.write_owner(lock, "typing-session", BR_A)
git_bin, lost_mark = shutil.which("git"), BOX / "reply-lost"
shim = BOX / "git-shim"
shim.mkdir()
(shim / "git").write_text("""#!/bin/sh
case " $* " in *" push "*queue.git*|*queue.git*" push "*)
  "%(git)s" "$@" >/dev/null 2>&1; : > "%(mark)s"; echo "fatal: the remote end hung up unexpectedly" >&2; exit 128;; esac
if [ -e "%(mark)s" ]; then case " $* " in *" fetch "*|*" ls-remote "*queue.git*) echo "fatal: unable to connect" >&2; exit 128;; esac; fi
exec "%(git)s" "$@"
""" % {"git": git_bin, "mark": lost_mark})
(shim / "git").chmod(0o755)
result = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), "--on", "here"], stdin=subprocess.DEVNULL, capture_output=True,
                        text=True, env=dict(base_disp_env, CLAUDE_CODE_SESSION_ID="typing-session",
                                            PATH=str(shim) + os.pathsep + os.environ["PATH"]))
ok(result.returncode == 4 and list(ref_entries()) == [k] and "lock taken back" not in result.stderr
   and "the next step waits for a run to end" in result.stderr and q.IDEA_RETRY in result.stderr,
   "a lost reply keeps the lock's hand-over and says the waiting words: rc=%s %s" % (result.returncode, result.stderr[-600:]))
git_run(SHOP, "worktree", "remove", "--force", str(tree))

# The second landing review's cases. The builder draw's words are no part of the put, and a running job names its host.
reset_queue()
rc, _, err = enqueue(*call, "DISPATCH_ARM=opus-high:10:2026-12-30:1", "--brief-class", "plain")
assert rc == 0, err
queued = q.Fleet(URL).entries()
before = stand(**live_fields)
rc, out, err = enqueue(*call, "DISPATCH_ARM=opus-high:10:2026-12-30:1", "--env", "DISPATCH_ARM_STEP=kept:11111111-1111-4111-8111-111111111111", "--brief-class", "specced")
ok(rc == 0 and json.loads(out)["result"] == "queued" and json.loads(out)["admitted_on"] == "buildbox" and ref_entries() == before,
   "a resend whose builder draw moved is still the same put: rc=%s %s%s" % (rc, out, err))
env_typing = dict(base_disp_env, CLAUDE_CODE_SESSION_ID="typing-session")


def typed(*args, env=env_typing):
    return subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link), *args], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, env=env)


reset_queue()
assert typed("--on", "here").returncode == 0
queued = q.Fleet(URL).entries()
before = stand(**live_fields)
result = typed("--on", "here")
ok(result.returncode == 0 and "admitted already and runs on buildbox" in result.stdout and "slot frees" not in result.stdout
   and ref_entries() == before, "dispatch names the host of the running build: rc=%s %s%s" % (
       result.returncode, result.stdout[-300:], result.stderr[-300:]))
for fields in ({}, {"pr": 7}):
    stand(**dict(live_fields, kind=q.FINISH, tip=TIP_A, **fields))
    result = typed("--on", "here")
    ok(result.returncode == 2 and "the job waits for its landing" in result.stderr
       and ("that pull request to merge" in result.stderr) == bool(fields),
       "dispatch speaks of a pull request only where the landing has one, %r: %s" % (fields, result.stderr[-300:]))

# A person's --replace opens a step of its own: no older --next, no spent budget, the admitted job and its history kept.
spent = [{"i": i, "session": "s%d" % i, "outcome": "failed", "cls": "job", "code": "unfinished", "host": "laptop", "step": 1,
          "at": now - 100 + i} for i in (1, 2, 3)]
stand(**dict(live_fields, history=spent, running_on="laptop", claimed_by="laptop"))
rc, out, err = enqueue("--unattended", "--next-start", "--by", "peer-run", "--arg=--note", "--arg=OLD NEXT",
                       env={"REGATTA_UNATTENDED": "1"})
assert rc == 0 and json.loads(out)["result"] == "next recorded", (out, err)
rc, out, err = enqueue("--attended", "--replace", "--arg=--note", "--arg=NEWER")
assert rc == 0 and json.loads(out)["result"] == "replace recorded", (out, err)
q._FRESH.clear()
q.Fleet(URL).do([{"op": "settle", "key": k, "host": "laptop", "job_id": receipt()["job_id"], "n": 1, "outcome": "failed",
                  "cls": "job", "code": "unfinished", "at": now}], "the run ends", defer=False)
e = ref_entries()[k]
ok(e["state"] == "queued" and "NEWER" in e["args"] and not e.get("next") and e["job_id"] == receipt()["job_id"]
   and len(e["history"]) == 4 and e["step"] == 2 and not q.step_counted(e) and q.PERSON_REPLACE not in e,
   "a person's --replace starts a fresh step of the admitted job: %r" % {f: e.get(f) for f in ("state", "args", "next", "step", "step_since")})

# A malformed grant is no grant left out. The decoder's own depth limit moves with the Python, so its error is put in by hand.
reset_queue()
real_loads = json.loads


def shallow(text, *args, **kwargs):
    if text == "[[too deep]]":
        raise RecursionError
    return real_loads(text, *args, **kwargs)


with patch.object(q.json, "loads", shallow):
    for bad in ("null", "[[too deep]]"):
        rc, _, err = enqueue("--attended", "--idea-grant", bad)
        ok(rc == 2 and "takes a JSON object" in err and not ref_entries(), "--idea-grant %s is refused as malformed: rc=%s %s" % (bad, rc, err))

# A resume no wait can clear is refused for good.
assert enqueue("--attended")[0] == 0
queued = q.Fleet(URL).entries()
before = stand(state="done", proof={"road": "landed", "at": now})
rc, _, err = enqueue("--resume", "--attended")
ok(rc == 7 and "new attempt" in err and ref_entries() == before, "a resume over the ended job is refused for good: rc=%s %s" % (rc, err))
got, _ = q._apply_idea_op({}, {"op": "resume", "key": "shop--bl-idea-v2-x", "repo": DEST, "branch": "claude/x/2026-12-26-bl-idea-v2-x"},
                          [], None, {"doc": ref_receipts(), "changed": False, "store": s})
ok(got[0][1].startswith(q.RESUME_FOR_GOOD), "a resume of an unknown idea version is refused for good: %r" % (got,))

# A later put whose job ends while it waits for the flush is refused there, never said to be queued.
stand(history=[{"i": 1, "session": "s1", "outcome": "failed", "cls": "host", "host": "laptop", "code": "died"}])
pushes, ended = [], []


def losing(self, commit, base, guard=None):
    pushes.append(1)
    return ("lost", "lost") if len(pushes) <= 3 else real_push(self, commit, base, guard=guard)


def ends_meanwhile(*args):
    if len(pushes) == 3 and not ended and sys._getframe(1).f_code.co_name == "cmd_enqueue":
        ended.append(1)
        with patch.object(q.Fleet, "push", real_push):
            stand(state="done", ended="cancelled", ended_at=now)
        q._FRESH.clear()


with patch.object(q.Fleet, "push", losing), patch.object(q.time, "sleep", ends_meanwhile):
    rc, out, err = enqueue("--attended", "--arg=--note", "--arg=later")
ok(rc == 2 and ended and "the admitted job ended" in err and '"queued"' not in out,
   "a put the flush refuses is refused, not queued: rc=%s %s%s" % (rc, out, err))

# A landing parked in this host's own folder resumes there.
local = q.Local("idea-landing-resume")
assert local.do([copy.deepcopy(landing)], "a landing kept here") == ["queued"]
held = local.entries()[k]
held.update(state="parked", park={"code": "ask", "reason": "an ask", "wake": "answer", "at": now - 50, "class": "job"},
            ended_at=now - 50, session="s1", started=now - 100, job_id="local-job", step=1, step_since=0, history=[], lease_n=0,
            finish={"by": "typed", "from": "laptop", "rule": "A"})
local.restore(k, held)
answer = {"op": "resume", "key": k, "repo": DEST, "branch": BR_A, "copy_id": "answer-local", "ceiling": "default", "from": "laptop",
          "at": now, "fallback": first("local-fallback")["entry"], "tip": TIP_A, "origin_has_tip": True, "at_tip": TIP_A, "names": None}
said = local.do([answer], "its answer")
ok(said == ["queued"] and local.entries()[k]["state"] == "queued", "a landing parked in this host's folder resumes there: %r" % said)

# A timed put that fires over its own ended job says so for good; a refusal of the queue promises no one-shot.
reset_queue()
jobs = Path(base_disp_env["HOME"]) / ".local/state/wharf-runs/jobs"
at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 7200))
env_timed = {n: v for n, v in env_typing.items() if n != "DISPATCH_QUEUE_NOW"}
had = set(jobs.glob("*.plist"))
result = typed("--at", at, env=env_timed)
plists = {p: d for p in set(jobs.glob("*.plist")) - had for d in [plistlib.loads(p.read_bytes())]
          if "DISPATCH_LOG" in d.get("EnvironmentVariables", {})}
assert result.returncode == 0 and len(plists) == 1, (result.returncode, had, list(plists), result.stderr)
(path, job), = plists.items()
raw = path.read_bytes()
for turn in ("first", "second"):
    path.write_bytes(raw)
    # the job names the primary checkout's launcher: this one's stands in
    fired_run = subprocess.run([re.sub(r"\S*/modules/wharf-runs/bin/dispatch(?=\s|$)", str(DISPATCH), word) for word in job["ProgramArguments"]], cwd="/", stdin=subprocess.DEVNULL, capture_output=True, text=True,
                   env=dict({n: v for n, v in base_disp_env.items() if n != "DISPATCH_QUEUE_NOW"},
                            # fired now, not at its time: two hours on is another year late on December 31, and dispatch runs no other year's job
                            **dict(job["EnvironmentVariables"], DISPATCH_YEAR=time.strftime("%Y"))))
    if turn == "first":
        assert k in ref_entries(), (fired_run.returncode, fired_run.stdout[-600:], fired_run.stderr[-600:])
        queued = q.Fleet(URL).entries()
        stand(state="done", proof={"road": "landed", "at": now})
fired = Path(job["EnvironmentVariables"]["DISPATCH_LOG"]).read_text()
ok("FAILED: refused for good" in fired and "one branch, one host" not in fired, "a fire over the ended job is refused for good: " + fired[-400:])
for p in jobs.glob("*.plist"):
    p.unlink()
reset_queue()
result = typed("--on", "here", "--note", "x" * 9000)
ok(result.returncode == 2 and "nothing is scheduled in its place" in result.stderr and "a one-shot" not in result.stderr,
   "a put the queue refuses promises no one-shot: rc=%s %s" % (result.returncode, result.stderr[-400:]))

# The third landing review's cases. A landing that waits or runs under the admitted job is said as one, never as a build.
reset_queue()
rc, _, err = enqueue(*again)
assert rc == 0, err
queued = q.Fleet(URL).entries()
for fields, words in (({"state": "queued"}, ": it waits in the queue"), (live_fields, ": it runs on buildbox"),
                      (dict(live_fields, pr=7), " (pull request 7)")):
    before = stand(**dict(fields, kind=q.FINISH, tip=TIP_A))
    rc, out, err = enqueue(*again)
    ok(rc == 3 and json.loads(out)["result"] == "busy landing" + words and ref_entries() == before,
       "the same put over a %s landing says it is one: rc=%s %s%s" % (fields["state"], rc, out, err))

# A home that says no to the write is said as that, after the ordinary tries, and never as silence.
reset_queue()
hook = Path(URL) / "hooks" / "pre-receive"
hook.parent.mkdir(exist_ok=True)
hook.write_text("#!/bin/sh\necho 'this host may not write' >&2\nexit 1\n")
hook.chmod(0o755)
rc, out, err = enqueue("--attended")
ok(rc == q.NOT_QUEUED and "refused laptop's write %d times" % q.PUT_TRIES in err and q.IDEA_RETRY not in err
   and not q.outbox_files() and not receipt(), "a refused write is not queued, with no outbox: rc=%s %s%s" % (rc, out, err[-400:]))
hook.unlink()

# The step record of a first put names the entry the queue holds.
reset_queue()
rc, _, err = enqueue("--attended", env={"DISPATCH_SHIP_STEP": "%s S1 docs/plan.md" % BR_A})
held = ref_entries()[k]
ok(rc == 0 and held[q.COHORT]["id"] == held["id"] == receipt()["entry_id"], "the step record names the admitted entry: %s %s" % (held.get(q.COHORT), err))

# A view seconds after this process's own write judges a waiting later put by that write's receipts, not the cached ref's.
reset_queue()
s, locked = q.Fleet(URL), q.Fleet.locked


@contextlib.contextmanager
def busy(self, *a, wait=None, **kw):
    if wait == 1:
        raise q.Unreachable("a gc holds the clone")
    with (locked(self, *a, **kw) if wait is None else locked(self, *a, wait=wait, **kw)) as got:
        yield got


with patch.object(q.Fleet, "locked", busy):
    assert s.do([first("fresh", grant())], "first", defer=False) == ["queued"]
later = first("later")
later.pop("idea_admission")
later.update(idea_attended=True)
later["entry"]["args"] = ["--note", "later"]
s.ob_add(later)
s = q.Fleet(URL)
ok(s.view()[0][k]["args"] == ["--note", "later"], "a fresh view lays a waiting later put over the write's own receipts")

# tidy's view of the queue holds an idea's landing that waits in this host's outbox.
reset_queue()
q.Fleet(URL).do([ordinary], "ordinary", defer=False)
q.Fleet(URL).fetch()
q.Hosts(URL).fetch()
q.Fleet(URL).ob_add(landing)
(BOX / "tidy_view.py").write_text("""import importlib.machinery, importlib.util, json, sys
loader = importlib.machinery.SourceFileLoader("tidy_under_test", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
(entries, bad, why), _ = m.cached_state()
print(json.dumps([sorted(e["qid"] for e in entries), why]))
""")
seen = subprocess.run([sys.executable, str(BOX / "tidy_view.py"), str(Path(QB).resolve().parents[1] / "libexec/tidy")],
                      stdin=subprocess.DEVNULL, capture_output=True, text=True)
ok(seen.returncode == 0 and "fleet:" + k in json.loads(seen.stdout)[0],
   "tidy sees an idea's landing waiting in the outbox: %s%s" % (seen.stdout, seen.stderr[-400:]))
ok(k in q.Fleet(URL).view()[0], "  and so does the queue's own view")


def strict_row():
    """The idea's entry in scratch-tidy's strict rows; the temp root it names holds none of this fixture."""
    out, _, bad = q.strict_rows(str(BOX / "strict-root"))
    assert "fleet" not in [store for store, _ in bad], bad
    return {key: e for s, key, e in out if s.name == "fleet"}.get(k, {})


(BOX / "strict-root").mkdir()
ok(strict_row().get("id") == "local-landing", "  and the strict rows: %r" % strict_row())
reset_queue()
rc, _, err = enqueue("--idea-grant", json.dumps(grant()))
assert rc == 0, err
q.Fleet(URL).ob_add(later)
ok(strict_row().get("args") == ["--note", "later"], "the strict rows show a later put waiting in the outbox by its own args: %r" % strict_row().get("args"))

# The same put sent again over this host's own claim is judged as an ordinary branch's second put is: a live claim is in hand,
# a dead one (claim_dead: no reservation, no run, no job launchd runs) is taken over, and `running` is said of a run alone.
reset_queue()
jobs_up, lc_jobs = BOX / "jobs-up", BOX / "launchctl-jobs"
lc_jobs.write_text("#!/bin/sh\n[ \"$1\" = print ] || exit 0\n[ -e '%s' ] && { printf '\\tstate = running\\n'; exit 0; }\n"
                   "echo 'Could not find service' >&2; exit 113\n" % jobs_up)
lc_jobs.chmod(0o755)
said = ["--attended", "--arg=--note", "--arg=the seed", "--launchctl", str(lc_jobs)]
rc, _, err = enqueue(*said)
assert rc == 0, err
rows = [(BR_A, k)]
plain_branch = ordinary["entry"]["branch"]   # an ordinary branch in the same states, to compare with
git_run(SHOP, "branch", "-f", plain_branch, "main")
rc, _, err = run_q("enqueue", "--repo", SHOP, "--branch", plain_branch, *said)
assert rc == 0, err
rows.append((plain_branch, q.key_of(str(SHOP), plain_branch)))
held = {"claimed_at": now - 30, "running_on": "laptop", "claimed_by": "laptop", "job": "org.example.claude.run", "lease_n": 1}


def sent_again(state, up=False, on="laptop", words=said, env=None):
    """Both entries stood in STATE on host ON, their job loaded or not, and each branch's put sent again:
    [(exit code, its JSON answer, its entry before, its entry after)]."""
    jobs_up.touch() if up else jobs_up.unlink(missing_ok=True)
    s, got = q.Fleet(URL), []
    entries = s.entries()
    for _, key in rows:
        entries[key].update(held, state=state, running_on=on, claimed_by=on)
    assert s.push(s.write(entries, "a claim stood in"), s.cached())[0] == "ok"
    for branch, key in rows:
        before = ref_entries()[key]
        rc, out, err = run_q("enqueue", "--repo", SHOP, "--branch", branch, *words, env=env)
        got.append((rc, json.loads(out) if out else {"err": err}, before, ref_entries()[key]))
    return got


def answer(got):
    return got[0], got[1].get("result"), got[1].get("admitted_on")


admitted = receipt()
for turn in ("once", "and again once it was claimed anew"):
    mine, plain = sent_again("claimed")
    ok(mine[0] == plain[0] == 0 and mine[1]["result"] == plain[1]["result"] == "replaced" and "admitted_on" not in mine[1]
       and mine[3]["state"] == plain[3]["state"] == "queued" and mine[3]["job_id"] == admitted["job_id"]
       and mine[3]["args"] == mine[2]["args"] and mine[1]["idea_receipt"] == receipt() == admitted and not q.outbox_files(),
       "the same put takes over this host's dead claim under the admitted job, %s: %r %r" % (turn, answer(mine), answer(plain)))
mine, plain = sent_again("waiting")
ok((mine[0], mine[1]["result"]) == (plain[0], plain[1]["result"]) == (3, "busy waiting on laptop") and mine[2] == mine[3],
   "over a dead waiting claim it answers as an ordinary put does, and the sweep frees it: %r %r" % (answer(mine), answer(plain)))
for state in ("claimed", "waiting"):
    mine, plain = sent_again(state, up=True)
    ok(mine[0] == plain[0] == 0 and mine[1]["result"] == plain[1]["result"] == "claimed here" and "admitted_on" not in mine[1]
       and mine[2] == mine[3] and mine[1]["idea_receipt"] == admitted, "a live %s job here is in hand: %r" % (state, answer(mine)))
    mine = sent_again(state, on="buildbox")[0]
    ok(mine[0] == 0 and mine[1]["result"] == "queued" and "admitted_on" not in mine[1] and mine[2] == mine[3],
       "one %s on another host is that host's, and is not said to run: %r" % (state, answer(mine)))

# What the claim became between that judgement and the write is judged in the write round; a write that does not land is said.
def moved_on(**fields):
    def judged(ctx, qid, e):
        reads = q.Fleet(URL)
        entries = reads.entries()
        entries[k].update(fields)
        assert reads.push(reads.write(entries, "the claim moved"), reads.cached())[0] == "ok"
        return True
    return judged


def home_refuses(ctx, qid, e):
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    return True


both, rows = rows, rows[:1]
for fields, wanted in ((dict(live_fields), (0, "queued", "buildbox")),
                       ({"state": "queued", "step": 2, "args": ["--note", "the next task"]}, (0, "queued", None)),
                       ({"state": "done", "proof": {"road": "landed", "at": now}}, (3, "busy done: this attempt's one job has ended", None))):
    was = ref_entries()[k]
    with patch.object(q, "claim_dead", moved_on(**fields)):
        mine = sent_again("claimed")[0]
    ok(answer(mine) == wanted and mine[3]["id"] == was["id"] and mine[3]["state"] == fields["state"]
       and mine[3]["args"] == fields.get("args", was["args"]),
       "a dead claim that went %s before the write is left as it is: %r" % (fields["state"], answer(mine)))
    s = q.Fleet(URL)
    entries = s.entries()
    entries[k] = was
    assert s.push(s.write(entries, "as it was"), s.cached())[0] == "ok"
with patch.object(q, "claim_dead", home_refuses):
    mine = sent_again("claimed")[0]
hook.unlink()
ok(mine[0] == 4 and q.IDEA_RETRY in mine[1]["err"] and mine[2] == mine[3] and not q.outbox_files(),
   "a refused write over a dead claim moves nothing, waits nowhere and asks for the put again: %r" % (mine[:2],))
rows = both
mine = sent_again("running")[0]
ok(mine[0] == 0 and mine[1].get("admitted_on") == "laptop" and mine[2] == mine[3], "a running one names its host: %r" % (answer(mine),))
s = q.Fleet(URL)
entries = s.entries()
entries[k]["args"] = ["--note", "the next task"]
assert s.push(s.write(entries, "the job went on to another task"), s.cached())[0] == "ok"
mine = sent_again("claimed")[0]
ok(mine[1]["result"] == "claimed here" and mine[2] == mine[3], "the first put never takes over a later task's dead claim: %r" % (answer(mine),))
reset_queue()
rows, starter = rows[:1], ["--idea-grant", json.dumps(grant()), "--launchctl", str(lc_jobs)]
unattended = {"REGATTA_UNATTENDED": "1"}
rc, _, err = enqueue(*starter, env=unattended)
assert rc == 0, err
mine = sent_again("claimed", words=starter, env=unattended)[0]
ok(mine[0] == 0 and mine[1]["result"] == "claimed here" and mine[2] == mine[3],
   "a starter's put sent again leaves an unrun job's dead claim to the sweep: %r" % (answer(mine),))

# 13e. No queue home -> dispatch refuses idea seed (no one-shot fallback!)
(cfg / "wharf-runs" / "queue-repo").unlink()
r_noq = subprocess.run([DISPATCH, BR_A, "--repo", str(shop_link)],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_att)
ok(r_noq.returncode == 2 and "no one-shot fallback" in r_noq.stderr,
   "dispatch refuses idea seed when no queue home is configured (no one-shot fallback)")
(cfg / "wharf-runs" / "queue-repo").write_text(URL + "\n")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

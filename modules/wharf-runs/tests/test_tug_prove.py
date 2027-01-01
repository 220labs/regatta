#!/usr/bin/env python3
"""S46 of docs/queue-root-cause-2026-12-15.md: Hub, not_ours, checks and Pass.settle / park / reconcile_card
over real reducers on two scratch queue refs (fleet + confidential scope) and fake GitHub.

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_tug_prove.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import atexit
import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch as _patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_tug_prove", QB)
tl, tp = common.load_source("dq_tugland_s46", str(Path(QB).with_name("tugland.py"))), q.tugpublish()
atexit.register(lambda: [(CONFIG / "wharf-runs" / k).unlink() for k in ("tug-live", "tug-s1", "tug-s2") if (CONFIG / "wharf-runs" / k).exists()])
URL, OWN, CONFIG = str(T / "queue.git"), str(T / "tug-prove-own.git"), Path(os.environ["REGATTA_CONFIG"])
HIDDEN, PERIOD, now = "harbour-ten", 600, q.now()
HEX = common.scope_marker(HIDDEN)[len(common.SCOPE_MARK):]
HEAD_A, HEAD_B, HEAD_C, FOREIGN, MERGE_SHA = "a" * 40, "b" * 40, "c" * 40, "f" * 40, "d" * 40
BRANCH = "claude/laptop/2026-12-24-x"
SLUG = "o/shop"
LINUX = tl.LINUX_CONTEXT
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def own(p):
    assert str(Path(p).resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return Path(p)


def git(*args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    return subprocess.run(["git"] + list(args), capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env)


def make_repo(path, remote_url, prot_json=None, symlink_prot=False, corrupt_prot=False):
    p = own(path)
    shutil.rmtree(p, ignore_errors=True)
    p.mkdir(parents=True)
    git("init", "-q", "-b", "main", str(p))
    git("-C", str(p), "config", "maintenance.auto", "false")
    git("-C", str(p), "config", "gc.auto", "0")
    git("-C", str(p), "remote", "add", "origin", remote_url)
    (p / "README.md").write_text("hi\n")
    if prot_json is not None or corrupt_prot or symlink_prot:
        (p / ".github").mkdir(exist_ok=True)
        mp = p / ".github" / "main-protection.json"
        if symlink_prot:
            os.symlink("README.md", str(mp))
        elif corrupt_prot:
            mp.write_text("{bad")
        else:
            mp.write_text(json.dumps(prot_json) + "\n")
    git("-C", str(p), "add", "-A")
    git("-C", str(p), "commit", "-q", "-m", "init")
    sha = git("-C", str(p), "rev-parse", "HEAD").stdout.strip()
    git("-C", str(p), "update-ref", "refs/remotes/origin/main", sha)
    return p


git("init", "-q", "--bare", str(own(OWN)))
SHOP = make_repo(T / "tug-prove-shop", "https://github.com/%s.git" % SLUG,
                 {"required_status_checks": {"contexts": ["check", LINUX]}})
NO_FILE = make_repo(T / "tug-prove-nofile", "https://github.com/o/nofile.git", None)
BAD_FILE = make_repo(T / "tug-prove-badfile", "https://github.com/o/badfile.git", corrupt_prot=True)
LINK_FILE = make_repo(T / "tug-prove-linkfile", "https://github.com/o/linkfile.git", symlink_prot=True)
TEN = make_repo(T / "tug-prove-ten", OWN, {"required_status_checks": {"contexts": ["check"]}})
reg = own(T / "tug-prove-repos.json")
SCOPES = {"shop": {"repos": [str(SHOP), str(NO_FILE), str(BAD_FILE), str(LINK_FILE)]},
          HIDDEN: {"repos": [str(TEN)], "queue_repo": str(TEN), "berths": ["laptop", "buildbox"], "confidential": True}}
os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now), CLAUDE_REPOS_JSON=str(reg))


def fresh():
    q._FRESH.clear()
    q._DOWN.clear()


def key(name, text):
    (CONFIG / "wharf-runs").mkdir(exist_ok=True)
    (CONFIG / "wharf-runs" / name).write_text(text)


def store(scope="shop"):
    fresh()
    return q.tug_store(json.loads(reg.read_text()), scope)[1]


def doc(scope="shop"):
    s = store(scope)
    s.read(s.fetch())
    return q.tug_doc(s)


def turn(change, scope="shop"):
    q.tug_change(store(scope), change, "fixture")


def lease(gen="g1", word="shop", live=True, at=now, scope="shop"):
    turn(lambda d: tp.take_pass(d, word, q.host_name(), at, PERIOD, gen, live), scope)


def arm(row, word="shop", scope="shop"):
    turn(lambda d: tp.put(d, word, "armed", row), scope)


def entry(topic="x", scope="shop"):
    s = store(scope)
    return s.read(s.fetch()).get("repo--" + topic)


def put(topic="x", repo=SHOP, scope="shop", **kw):
    s = store(scope)
    e = dict({"id": topic, "job_id": "j-" + topic, "step": 2, "branch": BRANCH, "repo": str(repo), "from": "laptop",
              "put_at": now, "lease_n": 1, "kind": "finish", "tip": HEAD_A, "actor": "person", "queued_since": now - 9,
              "finish": {"by": "handed", "rule": "B"}, "state": "landing", "head": HEAD_A, "pr": 7, "launched_at": now - 60}, **kw)
    base = s.fetch()
    entries = s.read(base)
    entries["repo--" + topic] = e
    assert s.push(s.write(entries, "fixture"), base)[0] == "ok"


def host_row(h, protocol=q.QUEUE_PROTOCOL):
    q.Hosts(URL).put(h, {"host": h, "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": [], "protocol": protocol}, refresh=True)


START = {}


def reset():
    reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
    for url in (URL, OWN):
        for ref in (q.REF, q.HOSTS_REF):
            git("--git-dir=" + url, "update-ref", "-d", ref)
    shutil.rmtree(own(q.qdir()), ignore_errors=True)
    fresh()
    key("tug-live", "shop:canary\n%s:canary\n" % HEX)
    if START:
        for ref, sha in START.items():
            assert git("--git-dir=" + URL, "update-ref", ref, sha).returncode == 0
        return
    host_row("laptop"), host_row("buildbox")
    put()
    lease()
    arm({"rollout": now - 99, "trial": "t1"})
    START.update({ref: git("--git-dir=" + URL, "rev-parse", "--verify", ref).stdout.strip() for ref in (q.REF, q.HOSTS_REF)})


def make_pass(scope="shop", gen="g1"):
    fresh()
    return tl.Pass(q, scope, gen, q.QUEUE_PROTOCOL, lambda d, e: 0, period=PERIOD, clock=lambda: now)


def mk_pr(state="open", sha=HEAD_A, **kw):
    base_d = {"number": 7, "state": state, "draft": False, "mergeable_state": "clean", "auto_merge": None,
              "merged_at": None, "merge_commit_sha": None, "labels": [],
              "head": {"ref": BRANCH, "sha": sha, "repo": {"full_name": SLUG}},
              "base": {"ref": "main", "repo": {"full_name": SLUG}}}
    base_d.update(kw)
    return base_d


def make_hub(routes, repo_fn=None):
    def api(method, path, body=None):
        val = routes.get(path)
        if callable(val):
            return val(method, path, body)
        return val if val is not None else (404, {})
    return tl.Hub(q, api=api, now=lambda: float(now), repo_fn=repo_fn)


def restack_comment(old_sha, new_sha, assoc="OWNER", login="owner-a"):
    return {"author_association": assoc, "user": {"login": login},
            "body": "<!-- pr-restack pushed=%s --> <!-- pr-restack from=%s -->\nrestacked" % (new_sha, old_sha)}


def green_routes(sha=HEAD_A, slug=SLUG, prot_200=True, pr_obj=None, comments=None):
    r = {
        "/user": (200, {"login": "acct-self"}),
        "/repos/%s/pulls/7" % slug: (200, pr_obj or mk_pr(sha=sha)),
        "/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (slug, sha):
            (200, {"check_runs": [{"id": 10, "name": "check", "status": "completed", "conclusion": "success",
                                   "started_at": "2026-12-24T00:00:00Z", "details_url": "https://github.com/%s/actions/runs/100" % slug}]}),
        "/repos/%s/commits/%s/status?per_page=100&page=1" % (slug, sha):
            (200, {"statuses": [{"id": 20, "context": LINUX, "state": "success",
                                 "updated_at": "2026-12-24T00:01:00Z", "target_url": "https://github.com/%s/actions/runs/200" % slug}]}),
        "/repos/%s/issues/7/comments?per_page=100&page=1" % slug: (200, comments if comments is not None else []),
    }
    if prot_200:
        r["/repos/%s/branches/main/protection/required_status_checks" % slug] = (200, {"contexts": ["check", LINUX]})
    else:
        r["/repos/%s/branches/main/protection/required_status_checks" % slug] = (404, {"message": "Not Found"})
        r["/repos/%s/branches/main" % slug] = (200, {"protection": {"enabled": True, "required_status_checks": {"contexts": ["check", LINUX]}}})
    return r


print("  1. hidden protection (r4-13): 404 uses branch read; no trustworthy set returns the claim")
reset()
h404 = make_hub(green_routes(prot_200=False))
req, why = h404.required(SLUG, "main", str(SHOP))
ok(req == ["check", LINUX] and why is None, "protection 404 falls back to branch protection matching declared file (%s, %s)" % (req, why))

# r4-13: no trustworthy set returns the claim (never reduces to ['check'] and never trusts file alone)
for label, bad_routes, repo_dir in (
        ("branch 404 (file alone cannot prove live protection)",
         {"/repos/%s/branches/main/protection/required_status_checks" % SLUG: (404, {}),
          "/repos/%s/branches/main" % SLUG: (404, {})}, SHOP),
        ("branch protection empty contexts",
         {"/repos/%s/branches/main/protection/required_status_checks" % SLUG: (404, {}),
          "/repos/%s/branches/main" % SLUG: (200, {"protection": {"enabled": True, "required_status_checks": {"contexts": []}}})}, SHOP),
        ("branch protection disabled",
         {"/repos/%s/branches/main/protection/required_status_checks" % SLUG: (404, {}),
          "/repos/%s/branches/main" % SLUG: (200, {"protection": {"enabled": False, "required_status_checks": {"contexts": ["check", LINUX]}}})}, SHOP),
        ("branch protection enabled omitted",
         {"/repos/%s/branches/main/protection/required_status_checks" % SLUG: (404, {}),
          "/repos/%s/branches/main" % SLUG: (200, {"protection": {"required_status_checks": {"contexts": ["check", LINUX]}}})}, SHOP),
        ("live misses declared check-linux",
         {"/repos/%s/branches/main/protection/required_status_checks" % SLUG: (404, {}),
          "/repos/%s/branches/main" % SLUG: (200, {"protection": {"enabled": True, "required_status_checks": {"contexts": ["check"]}}})}, SHOP),
        ("protection HTTP 500",
         {"/repos/%s/branches/main/protection/required_status_checks" % SLUG: (500, {})}, SHOP),
        ("corrupt main-protection.json",
         {"/repos/o/badfile/branches/main/protection/required_status_checks": (200, {"contexts": ["check"]})}, BAD_FILE),
        ("symlink main-protection.json",
         {"/repos/o/linkfile/branches/main/protection/required_status_checks": (200, {"contexts": ["check"]})}, LINK_FILE)):
    reset()
    put(repo=repo_dir)
    p = make_pass()
    c = p.claim(p.look("repo--x"))
    assert c.state == "written" and entry().get("tug")
    slug_use = "o/badfile" if repo_dir == BAD_FILE else "o/linkfile" if repo_dir == LINK_FILE else SLUG
    routes = dict(green_routes(slug=slug_use, pr_obj=mk_pr(head={"ref": BRANCH, "sha": HEAD_A, "repo": {"full_name": slug_use}},
                                                           base={"ref": "main", "repo": {"full_name": slug_use}})))
    routes.update(bad_routes)
    out = p.settle(c.seen, make_hub(routes))
    ok(out.kind == "unread" and not entry().get("tug"), "r4-13 %s: unread and claim returned (%s)" % (label, out.said))

# Repo with no main-protection.json file at all still trusts live protection
h_nf = make_hub({"/repos/o/nofile/branches/main/protection/required_status_checks": (200, {"contexts": ["check"]})})
req_nf, why_nf = h_nf.required("o/nofile", "main", str(NO_FILE))
ok(req_nf == ["check"] and why_nf is None, "absent main-protection.json trusts live protection (%s, %s)" % (req_nf, why_nf))


print("  2. missing context: not green, never releases as unarmed green")
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
r_miss = green_routes()
r_miss["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": []})
out = p.settle(c.seen, make_hub(r_miss))
ok(out.kind == "wait" and out.checks and out.checks.state == "missing" and entry().get("tug"),
   "missing check-linux context: wait with checks.state=missing, claim kept (%s)" % out.said)
# stale trigger > 1h old with no status also reads missing
r_stale_tr = dict(r_miss)
r_stale_tr["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
    {"id": 10, "name": "check", "status": "completed", "conclusion": "success"},
    {"id": 11, "name": "trigger", "status": "completed", "conclusion": "success", "completed_at": "2020-01-01T00:00:00Z"},
]})
obs_st = tl.checks(make_hub(r_stale_tr), SLUG, HEAD_A, "main", str(SHOP))
ok(obs_st.state == "missing", "stale trigger (>1h) with no status reads missing (%s)" % obs_st.state)


print("  3. not_ours: foreign, draft, held, lander-hold, and foreign-head")
for why_bad, bad_pr, want_kind in (
        ("wrong PR number", mk_pr(number=99), "foreign"),
        ("wrong branch", mk_pr(head={"ref": "claude/laptop/2026-12-24-other", "sha": HEAD_A, "repo": {"full_name": SLUG}}), "foreign"),
        ("fork repo", mk_pr(head={"ref": BRANCH, "sha": HEAD_A, "repo": {"full_name": "stranger/shop"}}), "foreign"),
        ("deleted fork", mk_pr(head={"ref": BRANCH, "sha": HEAD_A, "repo": None}), "foreign"),
        ("wrong base", mk_pr(base={"ref": "dev", "repo": {"full_name": SLUG}}), "foreign"),
        ("draft PR", mk_pr(draft=True), "draft"),
        ("owner hold", mk_pr(labels=[{"name": "hold"}]), "hold"),
        ("lander-hold", mk_pr(labels=[{"name": "lander-hold"}]), "lander-hold"),
        ("unowned head", mk_pr(sha=FOREIGN), "foreign-head")):
    reset()
    p = make_pass()
    c = p.claim(p.look("repo--x"))
    got_no = tl.not_ours(q, entry(), bad_pr, SLUG, "main", restacks=[])
    ok(got_no is not None and got_no[0] == want_kind, "not_ours detects %s (%s)" % (why_bad, got_no))
    r_bad = green_routes(pr_obj=bad_pr, comments=[])
    out = p.settle(c.seen, make_hub(r_bad))
    ok(out.kind == "not-ours" and not entry().get("tug"), "settle releases claim on %s (%s)" % (why_bad, out.said))

ok(tl.not_ours(q, entry(), mk_pr(labels=[{"name": "lander-hold"}]), SLUG, "main", allow_hold=True) is None,
   "not_ours permits lander-hold when allow_hold=True")


print("  4. valid restack chain vs untrusted/unread comments (open and merged)")
reset()
chain_comments = [restack_comment(HEAD_A, HEAD_B), restack_comment(HEAD_B, HEAD_C)]
# open PR at 2-hop restacked head HEAD_C is ours
ok(tl.not_ours(q, entry(), mk_pr(sha=HEAD_C), SLUG, "main", restacks=[[HEAD_A, HEAD_B], [HEAD_B, HEAD_C]]) is None,
   "open PR at valid 2-hop restack head is ours")
# merged PR at 2-hop restack head proves done with restacks chain
p = make_pass()
c = p.claim(p.look("repo--x"))
moves = []
merged_pr = mk_pr(state="closed", sha=HEAD_C, merged_at="2026-12-24T01:02:03Z", merge_commit_sha=MERGE_SHA)
out = p.settle(c.seen, make_hub(green_routes(sha=HEAD_C, pr_obj=merged_pr, comments=chain_comments)), log=moves.append)
e = entry()
ok(out.kind == "merged" and out.said == "done" and e["state"] == "done" and e["proof"]["head"] == HEAD_C
   and e["proof"]["restacks"] == [[HEAD_A, HEAD_B], [HEAD_B, HEAD_C]] and e["proof"]["merge"] == MERGE_SHA
   and len(moves) == 1 and moves[0]["op"] == "prove",
   "2-hop valid restack chain proves merge and logs once (%s)" % out.said)

# unread comments on non-direct merged head: unread, never proves and never parks
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
r_unr = green_routes(sha=HEAD_C, pr_obj=merged_pr)
r_unr["/repos/%s/issues/7/comments?per_page=100&page=1" % SLUG] = (500, {})
out = p.settle(c.seen, make_hub(r_unr))
ok(out.kind == "unread" and entry()["state"] == "landing", "unread restack comments: unread, stays landing")

# untrusted commenter fake restack marker is ignored -> merged at foreign head parks as person (head moved), NOT done!
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
cards, moves = [], []
fake_c = [restack_comment(HEAD_A, FOREIGN, assoc="NONE", login="stranger")]
merged_f = mk_pr(state="closed", sha=FOREIGN, merged_at="2026-12-24T01:02:03Z", merge_commit_sha=MERGE_SHA)
out = p.settle(c.seen, make_hub(green_routes(sha=FOREIGN, pr_obj=merged_f, comments=fake_c)),
               card_fn=lambda e, oid, code, why, at: cards.append((oid, code)) or True, log=moves.append)
e = entry()
ok(out.kind == "parked" and out.said == "parked" and e["state"] == "parked" and e["park"]["code"] == "head moved"
   and e["park"]["cls"] == "person" and len(moves) == 1 and moves[0]["code"] == "head moved"
   and len(cards) == 1 and cards[0][1] == "head moved" and out.card == "sent",
   "untrusted restack ignored: foreign merge parks head moved (person) and emits one card (%s)" % (cards,))


print("  5. closed unmerged (machine park, no person card) and incomplete merged PR")
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
cards, moves = [], []
closed_pr = mk_pr(state="closed", merged_at=None, merge_commit_sha=None)
out = p.settle(c.seen, make_hub(green_routes(pr_obj=closed_pr)),
               card_fn=lambda *a: cards.append(a) or True, log=moves.append)
e = entry()
ok(out.kind == "parked" and e["state"] == "parked" and e["park"]["code"] == "pr-closed"
   and len(moves) == 1 and not cards and out.card is None,
   "closed unmerged parks pr-closed, logs once, sends zero person cards")

reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
for why_inc, bad_m in (("missing merge_commit_sha", mk_pr(state="closed", merged_at="2026-12-24T01:00:00Z", merge_commit_sha=None)),
                       ("open with merged_at", mk_pr(state="open", merged_at="2026-12-24T01:00:00Z", merge_commit_sha=MERGE_SHA))):
    out = p.settle(c.seen, make_hub(green_routes(pr_obj=bad_m)))
    ok(out.kind == "unread" and entry()["state"] == "landing", "%s: unread, stays landing" % why_inc)


print("  6. typed observations for S49-S52: pending, cancelled, red, mixed (both orders), dirty, peer green/red")
reset()
# pending check run
r_pend = green_routes()
r_pend["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
    {"id": 10, "name": "check", "status": "in_progress", "conclusion": None, "details_url": "https://github.com/%s/actions/runs/301" % SLUG}
]})
obs = tl.checks(make_hub(r_pend), SLUG, HEAD_A, "main", str(SHOP))
ok(obs.state == "pending" and obs.items[0].state == "pending" and obs.items[0].run_id == "301", "pending check run observed")

# queued rerun of a failed Actions run reads pending
r_rerun = green_routes()
r_rerun["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
    {"id": 10, "name": "check", "status": "completed", "conclusion": "failure", "details_url": "https://github.com/%s/actions/runs/302" % SLUG}
]})
r_rerun["/repos/%s/actions/runs/302" % SLUG] = (200, {"status": "queued", "conclusion": None, "run_attempt": 2, "created_at": "2026-12-24T00:00:00Z"})
obs = tl.checks(make_hub(r_rerun), SLUG, HEAD_A, "main", str(SHOP))
ok(obs.state == "pending" and obs.items[0].attempt == 2, "queued rerun of failed run reads pending (attempt=2)")

# cancelled job
r_can = green_routes()
r_can["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
    {"id": 10, "name": "check", "status": "completed", "conclusion": "cancelled", "details_url": "https://github.com/%s/actions/runs/303" % SLUG}
]})
r_can["/repos/%s/actions/runs/303" % SLUG] = (200, {"status": "completed", "conclusion": "cancelled", "run_attempt": 1, "created_at": "2026-12-24T00:00:00Z"})
p = make_pass()
c = p.claim(p.look("repo--x"))
out = p.settle(c.seen, make_hub(r_can))
ok(out.kind == "cancelled" and out.checks.state == "cancelled" and out.checks.items[0].run_id == "303",
   "cancelled check run returns typed cancelled observation")

# mixed (cancelled + failed in BOTH orders)
for label, c1, c2 in (("check failed + linux cancelled", "failure", "cancelled"),
                      ("check cancelled + linux failed", "cancelled", "failure")):
    r_mix = green_routes()
    r_mix["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
        {"id": 10, "name": "check", "status": "completed", "conclusion": c1, "details_url": "https://github.com/%s/actions/runs/401" % SLUG}
    ]})
    r_mix["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": [
        {"id": 20, "context": LINUX, "state": "failure", "target_url": "https://github.com/%s/actions/runs/402" % SLUG}
    ]})
    r_mix["/repos/%s/actions/runs/401" % SLUG] = (200, {"status": "completed", "conclusion": c1, "run_attempt": 1, "created_at": "2026-12-24T00:00:00Z"})
    r_mix["/repos/%s/actions/runs/402" % SLUG] = (200, {"status": "completed", "conclusion": c2, "run_attempt": 1, "created_at": "2026-12-24T00:01:00Z"})
    out = p.settle(c.seen, make_hub(r_mix))
    ok(out.kind == "mixed" and out.checks.state == "mixed"
       and {it.state for it in out.checks.items} == {"failed", "cancelled"}
       and out.checks.items[0].head_tested is False and out.checks.items[1].head_tested is True,
       "mixed (%s): returns mixed with both items typed" % label)

# mixed single run: check-run failed while workflow run ended cancelled -> still failed ("A mixed run is failed")
r_mixrun = green_routes()
r_mixrun["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
    {"id": 10, "name": "check", "status": "completed", "conclusion": "failure", "details_url": "https://github.com/%s/actions/runs/403" % SLUG}
]})
r_mixrun["/repos/%s/actions/runs/403" % SLUG] = (200, {"status": "completed", "conclusion": "cancelled", "run_attempt": 1, "created_at": "2026-12-24T00:00:00Z"})
obs_mr = tl.checks(make_hub(r_mixrun), SLUG, HEAD_A, "main", str(SHOP))
ok(obs_mr.state == "red" and obs_mr.items[0].state == "failed", "mixed run (failed check-run in cancelled workflow) reads failed")

# green check run cannot hide a red same-name commit status
r_both = green_routes()
r_both["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": [
    {"id": 20, "context": LINUX, "state": "success"},
    {"id": 21, "context": "check", "state": "failure"},
]})
obs_both = tl.checks(make_hub(r_both), SLUG, HEAD_A, "main", str(SHOP))
ok(obs_both.state == "red" and obs_both.items[0].state == "failed", "green check run cannot hide red same-name status")

# dirty PR (missing checks and green checks -> dirty; pending check -> wait)
r_dirty = green_routes(pr_obj=mk_pr(mergeable_state="dirty"))
r_dirty["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": []})
r_dirty["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": []})
out_d = p.settle(c.seen, make_hub(r_dirty))
ok(out_d.kind == "dirty", "dirty PR with no checks yet returns dirty (%s)" % out_d.said)


print("  7. unarmed green releases claim for pr stuck; armed green waits; pending effect blocks release")
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
out_armed = p.settle(c.seen, make_hub(green_routes(pr_obj=mk_pr(auto_merge={"merge_method": "rebase"}))))
ok(out_armed.kind == "wait" and entry()["state"] == "landing" and entry().get("tug"),
   "armed green waits for GitHub merge (green check never proves merge)")

moves = []
out_unarmed = p.settle(c.seen, make_hub(green_routes(pr_obj=mk_pr(auto_merge=None))), log=moves.append)
ok(out_unarmed.kind == "released" and not entry().get("tug") and len(moves) == 1,
   "unarmed green releases claim via Pass.release and logs move")
st_inc, lease_inc = tl.incumbent_take(q, str(SHOP), 7, "stuck")
ok(st_inc == "taken", "after unarmed green release, pr stuck acquires incumbent CAS lease (%s)" % st_inc)
tl.incumbent_drop(q, lease_inc)

# pending effect keeps claim on unarmed green
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
pe = p.write(c.seen, {"op": "set", "fields": {"note": "eff"}}, "effect", {"effect": {"op": "arm", "at": now}})
out_pe = p.settle(pe.seen, make_hub(green_routes(pr_obj=mk_pr(auto_merge=None))))
ok(out_pe.kind == "wait" and entry().get("tug"), "unarmed green with pending effect keeps claim")

# another host's claim on unarmed green refuses instead of reporting released
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
p_other = tl.Pass(q, "shop", "g2", q.QUEUE_PROTOCOL, lambda d, e: 0, period=PERIOD, clock=lambda: now)
out_other = p_other.settle(c.seen, make_hub(green_routes(pr_obj=mk_pr(auto_merge=None))))
ok(out_other.kind == "refused" and entry().get("tug"), "unarmed green with another pass's claim refuses and keeps claim")


print("  8. merge proof: direct head, waiting --next step, and refused prove logs nothing")
reset()
NEXT = {"id": "n1", "kind": "build", "branch": BRANCH, "repo": str(SHOP), "from": "laptop", "needs": []}
put(next=NEXT)
p = make_pass()
c = p.claim(p.look("repo--x"))
moves = []
merged_direct = mk_pr(state="closed", sha=HEAD_A, merged_at="2026-12-24T02:00:00Z", merge_commit_sha=MERGE_SHA)
out = p.settle(c.seen, make_hub(green_routes(pr_obj=merged_direct)), log=moves.append)
ok(out.kind == "merged" and out.said == "queued" and out.seen is None and entry()["step"] == 3
   and "tug_receipt" not in entry() and len(moves) == 1 and moves[0]["merge"] == MERGE_SHA,
   "direct merge with waiting --next hands key to step 3 (seen=None) and logs once")

# refused prove (brake off) logs zero moves
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
key("tug-live", "shop:off\n")
moves = []
out = p.settle(c.seen, make_hub(green_routes(pr_obj=merged_direct)), log=moves.append)
ok(out.kind == "refused" and not moves and entry()["state"] == "landing", "refused prove logs nothing")


print("  9. cut CAS reply and r4-4 / Round 3: lose park push reply + first readback, recover exactly one owed person card")
# (a) cut CAS reply on owned merge prove -> uncertain, zero moves; retry with last_op -> merged, one move
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
real_push = p.s.push
p.s.push = lambda *a, **k: (real_push(*a, **k), setattr(p.s, "fetch", lambda *fa, **fk: (_ for _ in ()).throw(q.Unreachable("cut"))), ("down", "cut"))[2]
moves = []
out1 = p.settle(c.seen, make_hub(green_routes(pr_obj=merged_direct)), log=moves.append)
saved_op, saved_parts = p.last_op, p.last_parts
ok(out1.kind == "uncertain" and not moves and entry()["state"] == "done",
   "cut CAS reply + failed readback on prove: uncertain, nothing logged yet")
p2 = make_pass()
out2 = p2.settle(c.seen, make_hub(green_routes(pr_obj=merged_direct)), log=moves.append, op=saved_op, parts=saved_parts)
ok(out2.kind == "merged" and len(moves) == 1, "retry with last_op finds landed prove and logs once")

# (b) r4-4 Road A: foreign merged head person park -> lose push reply AND first readback -> retry with last_op
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
real_push = p.s.push
p.s.push = lambda *a, **k: (real_push(*a, **k), setattr(p.s, "fetch", lambda *fa, **fk: (_ for _ in ()).throw(q.Unreachable("cut"))), ("down", "cut"))[2]
cards, moves = [], []
out1 = p.settle(c.seen, make_hub(green_routes(sha=FOREIGN, pr_obj=merged_f, comments=[])),
                card_fn=lambda e, oid, code, why, at: cards.append((oid, code)) or True, log=moves.append)
saved_op, saved_parts = p.last_op, p.last_parts
ok(out1.kind == "uncertain" and not moves and not cards and entry()["state"] == "parked"
   and doc()["landings"]["shop"]["j-x#2"]["card"]["state"] == "owed",
   "r4-4 step 1: lost park push reply + failed readback -> uncertain, 0 moves, 0 cards, receipt marks card owed")
p2 = make_pass()
out2 = p2.settle(c.seen, make_hub(green_routes(sha=FOREIGN, pr_obj=merged_f, comments=[])),
                 card_fn=lambda e, oid, code, why, at: cards.append((oid, code)) or True, log=moves.append,
                 op=saved_op, parts=saved_parts)
ok(out2.kind == "parked" and out2.card == "sent" and len(moves) == 1 and len(cards) == 1
   and cards[0][0] == saved_op["op_id"] and doc()["landings"]["shop"]["j-x#2"]["card"]["state"] == "sent",
   "r4-4 Road A: retry finds landed park, logs once, sends exactly one card by op_id and marks sent")
p3 = make_pass()
out3 = p3.settle(c.seen, make_hub(green_routes(sha=FOREIGN, pr_obj=merged_f, comments=[])),
                 card_fn=lambda e, oid, code, why, at: cards.append((oid, code)) or True,
                 op=saved_op, parts=saved_parts)
ok(out3.card == "already" and len(cards) == 1, "r4-4 Road A replay: already sent, zero duplicate cards")

# (c) r4-4 Road B + Round 3: cross-host recovery after crash + failed card retry by exact op_id
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
real_push = p.s.push
p.s.push = lambda *a, **k: (real_push(*a, **k), setattr(p.s, "fetch", lambda *fa, **fk: (_ for _ in ()).throw(q.Unreachable("cut"))), ("down", "cut"))[2]
out1 = p.settle(c.seen, make_hub(green_routes(sha=FOREIGN, pr_obj=merged_f, comments=[])))
op_id = p.last_op["op_id"]
ok(out1.kind == "uncertain", "r4-4 Road B: host A crashed/uncertain after landing person park")
# Host B takes over the pass lease after Host A's expires, with NO in-memory op_id
turn(lambda d: dict(d, passes={"shop": dict(d["passes"]["shop"], at=now - 2 * PERIOD, until=now - 1)}))
os.environ["DISPATCH_HOST"] = "buildbox"
lease("g2", "shop", True, now)
pb = make_pass(gen="g2")
attempts = []

def flaky_card(e, oid, code, why, at):
    attempts.append((oid, code))
    return len(attempts) >= 2   # fail first, succeed second

out_b1 = pb.settle(pb.look("repo--x"), make_hub(green_routes()), card_fn=flaky_card)
ok(out_b1.kind == "parked" and out_b1.card == "owed" and len(attempts) == 1 and attempts[0][0] == op_id
   and doc()["landings"]["shop"]["j-x#2"]["card"]["state"] == "owed",
   "r4-4 Road B + Round 3: failed card stays owed on receipt with exact op_id")
out_b2 = pb.settle(pb.look("repo--x"), make_hub(green_routes()), card_fn=flaky_card)
ok(out_b2.kind == "parked" and out_b2.card == "sent" and len(attempts) == 2 and attempts[1][0] == op_id
   and doc()["landings"]["shop"]["j-x#2"]["card"]["state"] == "sent",
   "r4-4 Road B retry: succeeds with same op_id and marks card sent")
out_b3 = pb.settle(pb.look("repo--x"), make_hub(green_routes()), card_fn=flaky_card)
ok(out_b3.card == "already" and len(attempts) == 2, "r4-4 Road B third pass: already sent, zero extra calls")
os.environ["DISPATCH_HOST"] = "laptop"

# (d) default _send_person_card retry through real q.card / q.uncard / cards.json when logbook_card fails then succeeds
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
lb_calls = []
with _patch.object(q, "logbook_card", side_effect=lambda *a, **k: lb_calls.append(a[0]) or len(lb_calls) >= 2):
    out_d1 = p.settle(c.seen, make_hub(green_routes(sha=FOREIGN, pr_obj=merged_f, comments=[])))
    ok(out_d1.card == "owed" and len(lb_calls) == 1, "default card sender keeps owed when logbook_card fails")
    out_d2 = p.settle(p.look("repo--x"), make_hub(green_routes()))
    ok(out_d2.card == "sent" and len(lb_calls) == 2, "default card sender retries cleanly and acks on success")
    out_d3 = p.settle(p.look("repo--x"), make_hub(green_routes()))
    ok(out_d3.card == "already" and len(lb_calls) == 2, "default card sender sends no duplicate after ack")

# (e) reconcile_card rechecks fresh ref and pass authority before calling card_fn; Pass.park redacts scope names (R16)
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
off_calls = []
p_leak = p.park(c.seen, "held", "failed on %s scope" % HIDDEN, person=True,
                card_fn=lambda *a: off_calls.append(a) or False)
ok(p_leak.kind == "parked" and p_leak.card == "owed" and HIDDEN not in entry()["park"]["reason"]
   and HIDDEN not in doc()["landings"]["shop"]["j-x#2"]["card"]["why"],
   "R16: Pass.park redacts confidential scope name before writing fleet ref or card receipt")
stale_owed = p.look("repo--x")
key("tug-live", "shop:off\n")
c_off, _ = p.reconcile_card(stale_owed, card_fn=lambda *a: off_calls.append("off") or True)
ok(c_off == "owed" and "off" not in off_calls, "reconcile_card emits no card while scope is off")
key("tug-live", "shop:canary\n%s:canary\n" % HEX)
sent_once = []
c_ok, _ = p.reconcile_card(stale_owed, card_fn=lambda *a: sent_once.append(1) or True)
c_dup, _ = p.reconcile_card(stale_owed, card_fn=lambda *a: sent_once.append(2) or True)
ok(c_ok == "sent" and c_dup == "already" and sent_once == [1],
   "reconcile_card re-reads fresh ref on stale seen and skips duplicate card after ack")


print("  10. confidential scope settle touches only scope ref, never fleet ref")
reset()
put("h", TEN, HIDDEN)
lease("h1", HEX, scope=HIDDEN)
arm({"rollout": now - 99, "trial": "t2"}, HEX, HIDDEN)
fleet_before = git("--git-dir=" + URL, "rev-parse", q.REF).stdout
ph = make_pass(HIDDEN, "h1")
ch = ph.claim(ph.look("repo--h"))
ten_pr = mk_pr(state="closed", sha=HEAD_A, merged_at="2026-12-24T03:00:00Z", merge_commit_sha=MERGE_SHA,
               head={"ref": BRANCH, "sha": HEAD_A, "repo": {"full_name": "o/ten"}},
               base={"ref": "main", "repo": {"full_name": "o/ten"}})
hub_h = make_hub(green_routes(slug="o/ten", pr_obj=ten_pr), repo_fn=lambda r: ("o/ten", "main", None))
out_h = ph.settle(ch.seen, hub_h)
ok(out_h.kind == "merged" and entry("h", HIDDEN)["state"] == "done"
   and fleet_before == git("--git-dir=" + URL, "rev-parse", q.REF).stdout,
   "confidential scope prove writes only its own ref and leaves fleet ref untouched")


print("  11. live claim enforcement: incumbent, peer, expired, unclaimed and cleanup retry")
# (a) active incumbent claim on buildbox cannot be clobbered by Pass.settle or Pass.park
reset()
os.environ["DISPATCH_HOST"] = "buildbox"
st_inc, lease_inc = tl.incumbent_take(q, str(SHOP), 7, "restack")
os.environ["DISPATCH_HOST"] = "laptop"
assert st_inc == "taken" and entry().get("tug", {}).get("mover") == "restack"
p = make_pass()
seen_inc = p.look("repo--x")
out_im = p.settle(seen_inc, make_hub(green_routes(pr_obj=merged_direct)))
out_ip = p.park(seen_inc, "pr-closed", "closed")
ok(out_im.kind == "refused" and out_ip.kind == "refused"
   and entry()["state"] == "landing" and entry().get("tug") == lease_inc["tug"],
   "incumbent claim blocks Pass.settle and Pass.park without wiping tug")

# (e) cleanup retry op targeting incumbent's tug is refused by Pass.settle(..., op=...)
inc_rel_op = {"op": "set", "fields": {"tug": None}, "cond": {"tug": lease_inc["tug"]}}
out_ic = p.settle(seen_inc, make_hub(green_routes()), op=inc_rel_op)
ok(out_ic.kind == "refused" and entry().get("tug") == lease_inc["tug"],
   "cleanup retry op targeting incumbent tug is refused by Pass.settle")

# (b) peer pass claim blocks another pass's settle and park
reset()
p1 = make_pass(gen="g1")
c1 = p1.claim(p1.look("repo--x"))
assert c1.state == "written"
p2 = make_pass(gen="g2")
out_pm = p2.settle(c1.seen, make_hub(green_routes(pr_obj=merged_direct)))
out_pp = p2.park(c1.seen, "pr-closed", "closed")
ok(out_pm.kind == "refused" and out_pp.kind == "refused"
   and entry()["state"] == "landing" and entry().get("tug", {}).get("gen") == "g1",
   "peer pass claim blocks Pass.settle and Pass.park")

# (c) expired own claim with live pass lease is refused upfront AND at CAS time
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
assert c.state == "written"
later = now + 2 * PERIOD + 100
turn(lambda d: tp.take_pass(d, "shop", "laptop", later, PERIOD, "g1", True))
os.environ["DISPATCH_QUEUE_NOW"] = str(later)
out_em = p.settle(c.seen, make_hub(green_routes(pr_obj=merged_direct)))
out_ep = p.park(c.seen, "pr-closed", "closed")
ok(out_em.kind == "refused" and out_ep.kind == "refused" and entry()["state"] == "landing",
   "expired own claim refuses Pass.settle and Pass.park upfront")
# expire mid-settle (after upfront check, before CAS write)
os.environ["DISPATCH_QUEUE_NOW"] = str(now)
turn(lambda d: tp.take_pass(d, "shop", "laptop", now, PERIOD, "g1", True))
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
turn(lambda d: tp.take_pass(d, "shop", "laptop", later, PERIOD, "g1", True))
r_exp = green_routes(pr_obj=merged_direct)

def pull_then_expire(method, path, body):
    os.environ["DISPATCH_QUEUE_NOW"] = str(later)
    return (200, merged_direct)

r_exp["/repos/%s/pulls/7" % SLUG] = pull_then_expire
out_cas_exp = p.settle(c.seen, make_hub(r_exp))
os.environ["DISPATCH_QUEUE_NOW"] = str(now)
ok(out_cas_exp.kind == "refused" and entry()["state"] == "landing",
   "claim expiring before CAS write is refused by Ground.write check")

# (d) unclaimed entry (tug=None) with unarmed green PR refuses instead of returning released
reset()
p = make_pass()
unclaimed = p.look("repo--x")
assert unclaimed.entry.get("tug") is None
out_u = p.settle(unclaimed, make_hub(green_routes(pr_obj=mk_pr(auto_merge=None))))
ok(out_u.kind == "refused" and entry()["state"] == "landing",
   "unclaimed entry on unarmed green PR returns refused, never released")


print("  12. stale receipt card bound to its creating park across unpark and re-landing")
reset()
p = make_pass()
c1 = p.claim(p.look("repo--x"))
p_held = p.park(c1.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
ok(p_held.kind == "parked" and p_held.card == "owed" and doc()["landings"]["shop"]["j-x#2"]["card"]["state"] == "owed",
   "lease 1 person park leaves owed card on receipt")
# unpark via real op='unpark' and re-enter LANDING at lease_n=2 on the same j-x#2
s_unp = store()
assert s_unp.do([{"op": "unpark", "key": "repo--x", "person": True, "by": "owner", "at": now + 10}],
                "unpark", defer=False)[0] == "queued"
s_re = store()
base_re = s_re.fetch()
ents_re = s_re.read(base_re)
ents_re["repo--x"].update(state="landing", lease_n=2, head=HEAD_A, pr=7, launched_at=now + 20)
assert s_re.push(s_re.write(ents_re, "re-land"), base_re)[0] == "ok"
p = make_pass()
c2 = p.claim(p.look("repo--x"))
stale_cards = []
out_cl = p.settle(c2.seen, make_hub(green_routes(pr_obj=closed_pr)),
                  card_fn=lambda *a: stale_cards.append(a) or True)
out_after = p.settle(p.look("repo--x"), make_hub(green_routes()),
                     card_fn=lambda *a: stale_cards.append(a) or True)
ok(out_cl.kind == "parked" and out_cl.card is None and doc()["landings"]["shop"]["j-x#2"]["card"] is None
   and not stale_cards and out_after.card is None,
   "lease 2 machine park clears lease 1 owed card and emits zero person cards")

# Even if an external park left lease 1's owed card intact on the receipt, reconcile_card ignores it
reset()
p = make_pass()
c1 = p.claim(p.look("repo--x"))
p.park(c1.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
s_unp = store()
assert s_unp.do([{"op": "unpark", "key": "repo--x", "person": True, "by": "owner", "at": now + 10}],
                "unpark", defer=False)[0] == "queued"
s_re = store()
base_re = s_re.fetch()
ents_re = s_re.read(base_re)
ents_re["repo--x"].update(state="landing", lease_n=2, head=HEAD_A, pr=7, launched_at=now + 20)
assert s_re.push(s_re.write(ents_re, "re-land"), base_re)[0] == "ok"
# external unland leaves tug.json untouched with lease 1's owed card
assert store().do([{"op": "unland", "key": "repo--x", "job_id": "j-x", "by": "buildbox",
                    "at": now + 30, "code": "pr-closed", "why": "closed"}], "ext unland", defer=False)[0] == "parked"
ext_cards = []
p = make_pass()
c_st, _ = p.reconcile_card(p.look("repo--x"), card_fn=lambda *a: ext_cards.append(a) or True)
out_ext = p.settle(p.look("repo--x"), make_hub(green_routes()), card_fn=lambda *a: ext_cards.append(a) or True)
ok(c_st is None and out_ext.card is None and not ext_cards
   and doc()["landings"]["shop"]["j-x#2"]["card"]["state"] == "owed",
   "unbound stale card from earlier lease/park is ignored by reconcile_card and Pass.settle")

# owned merge also clears stale card from an earlier park on the same job#step
reset()
p = make_pass()
c1 = p.claim(p.look("repo--x"))
p.park(c1.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
assert store().do([{"op": "unpark", "key": "repo--x", "person": True, "by": "owner", "at": now + 10}],
                  "unpark", defer=False)[0] == "queued"
s_re = store()
base_re = s_re.fetch()
ents_re = s_re.read(base_re)
ents_re["repo--x"].update(state="landing", lease_n=2, head=HEAD_A, pr=7, launched_at=now + 20)
assert s_re.push(s_re.write(ents_re, "re-land"), base_re)[0] == "ok"
p = make_pass()
c2 = p.claim(p.look("repo--x"))
out_om = p.settle(c2.seen, make_hub(green_routes(pr_obj=merged_direct)))
ok(out_om.kind == "merged" and doc()["landings"]["shop"]["j-x#2"]["card"] is None,
   "owned merge clears stale receipt card from earlier park")


print("  13. Hub.restack_receipts uses Hub.api and Hub.tok (org MEMBER comments and machine_account)")
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
org_comments = [restack_comment(HEAD_A, HEAD_B, assoc="MEMBER", login="acct-bot")]
merged_b = mk_pr(state="closed", sha=HEAD_B, merged_at="2026-12-24T01:02:03Z", merge_commit_sha=MERGE_SHA)
hub_user_hits = []
common_hits = []
r_org = green_routes(sha=HEAD_B, pr_obj=merged_b, comments=org_comments)
r_org["/user"] = lambda m, path, body: (hub_user_hits.append(path), (200, {"login": "acct-bot"}))[1]
with _patch.object(q.common, "api", side_effect=lambda *a, **k: (common_hits.append((a, k)), (404, {}))[1]):
    out_org = p.settle(c.seen, make_hub(r_org))
ok(out_org.kind == "merged" and entry()["state"] == "done" and hub_user_hits == ["/user"] and not common_hits,
   "injected Hub.api serves /user for org MEMBER restack receipts without calling common.api")

# explicit Hub(q, tok=...) forwards tok to /user and comments alike
tok_calls = []

def fake_common_api(method, path, body=None, tok=None):
    tok_calls.append((method, path, tok))
    if path == "/user":
        return (200, {"login": "acct-tok"}) if tok == "t1" else (401, {})
    if "issues/7/comments" in path:
        return (200, [restack_comment(HEAD_A, HEAD_B, assoc="MEMBER", login="acct-tok")]) if tok == "t1" else (401, {})
    return (404, {})

with _patch.object(q.common, "api", side_effect=fake_common_api):
    pairs_tok = tl.Hub(q, tok="t1").restack_receipts(SLUG, 7)
ok(pairs_tok == [[HEAD_A, HEAD_B]] and ("GET", "/user", "t1") in tok_calls,
   "Hub(q, tok=...) passes tok to /user when resolving restack logins (%s)" % (pairs_tok,))

# machine_account in registry also authorizes org MEMBER restack comments (case-insensitive, @/whitespace trimmed)
reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES, "machine_account": " @Acct-Mach ", "owner_account": "@Acct-Owner"}))
r_mach = {"/user": (200, {"login": "acct-self"}),
          "/repos/%s/issues/7/comments?per_page=100&page=1" % SLUG:
          (200, [restack_comment(HEAD_A, HEAD_B, assoc="MEMBER", login="acct-mach")])}
pairs_mach = make_hub(r_mach).restack_receipts(SLUG, 7)
ok(pairs_mach == [[HEAD_A, HEAD_B]], "registry machine_account authorizes MEMBER restack receipts case-insensitively")

# owner_account in registry authorizes org MEMBER restack comments on a machine-account berth
reset()
reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES, "machine_account": "@Acct-Bot", "owner_account": "@Acct-Owner"}))
p = make_pass()
c = p.claim(p.look("repo--x"))
r_own = green_routes(sha=HEAD_B, pr_obj=merged_b,
                     comments=[restack_comment(HEAD_A, HEAD_B, assoc="MEMBER", login="acct-owner")])
r_own["/user"] = (200, {"login": "acct-bot"})
out_own = p.settle(c.seen, make_hub(r_own))
ok(out_own.kind == "merged" and entry()["state"] == "done",
   "owner_account authorizes org MEMBER restack merge without parking head moved (%s)" % out_own.kind)

# /user HTTP 500 or torn repos.json fails closed to unread (never parks head moved)
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
r_500 = green_routes(sha=HEAD_B, pr_obj=merged_b,
                     comments=[restack_comment(HEAD_A, HEAD_B, assoc="MEMBER", login="acct-bot")])
r_500["/user"] = (500, {})
cards_500 = []
out_500 = p.settle(c.seen, make_hub(r_500), card_fn=lambda *a: cards_500.append(a) or True)
ok(out_500.kind == "unread" and entry()["state"] == "landing" and not cards_500,
   "GET /user HTTP 500 fails closed to unread instead of parking head moved (%s)" % out_500.kind)

reg.write_text("{torn")
r_torn = green_routes(sha=HEAD_B, pr_obj=merged_b,
                      comments=[restack_comment(HEAD_A, HEAD_B, assoc="MEMBER", login="acct-owner")])
r_torn["/user"] = (200, {"login": "acct-bot"})
out_torn = p.settle(c.seen, make_hub(r_torn), card_fn=lambda *a: cards_500.append(a) or True)
reg.write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
ok(out_torn.kind == "unread" and entry()["state"] == "landing" and not cards_500,
   "torn repos.json fails closed to unread instead of parking head moved (%s)" % out_torn.kind)


print("  14. check classification fails closed on non-red/unknown conclusions and contradictory runs")
reset()
for concl in ("action_required", "stale", None):
    r_unk = green_routes()
    r_unk["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
        {"id": 10, "name": "check", "status": "completed", "conclusion": concl}
    ]})
    obs_u = tl.checks(make_hub(r_unk), SLUG, HEAD_A, "main", str(SHOP))
    ok(obs_u.state == "unread" and obs_u.items[0].state == "unreadable",
       "check run conclusion %r fails closed to unread (%s, %s)" % (concl, obs_u.state, obs_u.items[0].state))

# cancelled check run whose Actions run completed with non-red non-cancelled conclusion (e.g. success after rerun)
for r_concl in ("success", "action_required", None):
    r_contra = green_routes()
    r_contra["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
        {"id": 10, "name": "check", "status": "completed", "conclusion": "cancelled",
         "details_url": "https://github.com/%s/actions/runs/303" % SLUG}
    ]})
    r_contra["/repos/%s/actions/runs/303" % SLUG] = (200, {"status": "completed", "conclusion": r_concl, "run_attempt": 2,
                                                           "created_at": "2026-12-24T00:00:00Z"})
    obs_c = tl.checks(make_hub(r_contra), SLUG, HEAD_A, "main", str(SHOP))
    ok(obs_c.state == "unread" and obs_c.items[0].state == "unreadable",
       "cancelled check run with %r Actions run fails closed to unread (%s)" % (r_concl, obs_c.state))

# failed attempt-2 check run (head_tested=False) whose Actions run lacks created_at fails closed to unread
r_nocreate = green_routes()
r_nocreate["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
    {"id": 10, "name": "check", "status": "completed", "conclusion": "failure",
     "started_at": "2026-12-25T10:00:00Z", "details_url": "https://github.com/%s/actions/runs/304" % SLUG}
]})
r_nocreate["/repos/%s/actions/runs/304" % SLUG] = (200, {"status": "completed", "conclusion": "failure", "run_attempt": 2})
obs_nc = tl.checks(make_hub(r_nocreate), SLUG, HEAD_A, "main", str(SHOP))
ok(obs_nc.state == "unread" and obs_nc.items[0].state == "unreadable",
   "attempt-2 check run missing Actions run created_at fails closed to unread (%s)" % obs_nc.state)

# unknown/missing status on check-run, Actions run, and trigger fails closed to unread (never pending)
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
for bad_st in (None, "bogus", "action_required"):
    r_bst = green_routes()
    r_bst["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
        {"id": 10, "name": "check", "status": bad_st, "conclusion": None}
    ]})
    r_bst["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": [
        {"id": 20, "context": LINUX, "state": "failure"}
    ]})
    out_bst = p.settle(c.seen, make_hub(r_bst))
    ok(out_bst.kind == "unread" and out_bst.checks.state == "unread" and out_bst.checks.items[0].state == "unreadable",
       "check run status %r fails closed to unread, not pending (%s)" % (bad_st, out_bst.kind))

    r_brs = green_routes()
    r_brs["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
        {"id": 10, "name": "check", "status": "completed", "conclusion": "failure",
         "details_url": "https://github.com/%s/actions/runs/305" % SLUG}
    ]})
    r_brs["/repos/%s/actions/runs/305" % SLUG] = (200, {"status": bad_st, "conclusion": None, "created_at": "2026-12-24T00:00:00Z"})
    obs_brs = tl.checks(make_hub(r_brs), SLUG, HEAD_A, "main", str(SHOP))
    ok(obs_brs.state == "unread" and obs_brs.items[0].state == "unreadable",
       "Actions run status %r fails closed to unread (%s)" % (bad_st, obs_brs.state))

    r_bts = green_routes()
    r_bts["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": []})
    r_bts["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
        {"id": 10, "name": "check", "status": "completed", "conclusion": "success"},
        {"id": 11, "name": "trigger", "status": bad_st, "conclusion": None},
    ]})
    obs_bts = tl.checks(make_hub(r_bts), SLUG, HEAD_A, "main", str(SHOP))
    ok(obs_bts.state == "unread" and obs_bts.items[1].state == "unreadable",
       "trigger status %r fails closed to unread (%s)" % (bad_st, obs_bts.state))

# trigger check run with neutral, action_required, or None fails closed to unread
for t_concl in ("neutral", "action_required", None):
    r_tr = green_routes()
    r_tr["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": []})
    r_tr["/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"check_runs": [
        {"id": 10, "name": "check", "status": "completed", "conclusion": "success"},
        {"id": 11, "name": "trigger", "status": "completed", "conclusion": t_concl},
    ]})
    obs_t = tl.checks(make_hub(r_tr), SLUG, HEAD_A, "main", str(SHOP))
    ok(obs_t.state == "unread" and obs_t.items[1].state == "unreadable",
       "trigger conclusion %r fails closed to unread (%s)" % (t_concl, obs_t.state))


print("  15. release move logging consistent on not-ours and unreadable protection")
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
moves_dr = []
out_dr = p.settle(c.seen, make_hub(green_routes(pr_obj=mk_pr(draft=True))), log=moves_dr.append)
ok(out_dr.kind == "not-ours" and out_dr.move is not None and len(moves_dr) == 1 and not entry().get("tug"),
   "first-try release on draft PR logs move and populates Outcome.move")

reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
moves_un = []
r_uprot = dict(green_routes())
r_uprot["/repos/%s/branches/main/protection/required_status_checks" % SLUG] = (500, {})
out_un = p.settle(c.seen, make_hub(r_uprot), log=moves_un.append)
ok(out_un.kind == "unread" and out_un.move is not None and len(moves_un) == 1 and not entry().get("tug"),
   "first-try release on unreadable protection logs move and populates Outcome.move")


print("  16. _git_bytes ignores inherited GIT_DIR / GIT_WORK_TREE")
reset()
r_short_prot = {"/repos/%s/branches/main/protection/required_status_checks" % SLUG: (200, {"contexts": ["check"]})}
with _patch.dict(os.environ, {"GIT_DIR": str(NO_FILE / ".git"), "GIT_WORK_TREE": str(NO_FILE)}):
    req_g, why_g = make_hub(r_short_prot).required(SLUG, "main", str(SHOP))
ok(req_g is None and "misses declared checks" in (why_g or ""),
   "inherited GIT_DIR cannot divert _read_base_protection to another repo (%s, %s)" % (req_g, why_g))


print("  17. Pass.park(person=True) writes real person park (cls=person, wake=None, owner row)")
rd = q.redrive_lib()
hm = q.hold_mod()
for label, p_code, want_code, want_row in (
        ("skipper code landing-stopped", "landing-stopped", "person", "person"),
        ("unlisted custom code", "unknown-custom-code", "unknown-custom-code", "person"),
        ("owner code held", "held", "held", "held")):
    reset()
    p = make_pass()
    c = p.claim(p.look("repo--x"))
    out_p = p.park(c.seen, p_code, "needs owner attention", person=True, card_fn=lambda *a: True)
    e = entry()
    desc = hm.describe(e, e["park"])
    ok(out_p.kind == "parked" and e["park"]["cls"] == "person" and e["park"]["wake"] is None
       and e["park"]["code"] == want_code and desc["row"] == want_row and desc["actor"] == hm.OWNER
       and desc["deadline"] == 0 and not rd.is_overdue(q, e, now + 172800),
       "person park (%s): cls=person, wake=None, owner row=%s, not overdue (%s)" % (label, desc["row"], e["park"]))


print("  18. redrive card coordination in both orders and reconcile_card stale-seen return")
# (a) Order 1: tug cards first -> wake_carded stamped -> redrive sees carded=True and emits 0 duplicates
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
lb_hits = []
with _patch.object(q, "logbook_card", side_effect=lambda *a, **k: lb_hits.append(a[0]) or True):
    out_tr = p.park(c.seen, "held", "PR held by owner", person=True)
    e_tr = entry()
    ok(out_tr.card == "sent" and len(lb_hits) == 1 and e_tr.get("wake_carded") == e_tr["park"]["at"]
       and rd.immediate_card(q, e_tr) and rd.carded(q, e_tr),
       "tug->redrive: wake_carded stamped so redrive.carded is True (cards=%d)" % len(lb_hits))
    # run real redrive._walk_row on the parked entry -> must emit 0 additional cards
    got_rd = {"mode": "on", "cards": [], "moves": [], "stay": 0, "left": 0, "held": ""}
    s_rd = store()
    rd._walk_row(q, s_rd, "repo--x", e_tr, 0, 1, [(s_rd, {"repo--x": e_tr})], now, float(now + 60),
                 lambda x: x, {"key": "repo--x"}, got_rd, [0], 5)
    ok(len(lb_hits) == 1 and not got_rd["cards"],
       "tug->redrive: redrive._walk_row emits zero duplicate cards (cards=%d)" % len(lb_hits))

# (b) Order 2: redrive cards while receipt['card'] is owed -> Pass.settle marks sent with 0 duplicate cards
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
out_ow = p.park(c.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
assert out_ow.card == "owed"
e_ow = entry()
s_ow = store()
on_ow = rd.mark(q, e_ow)
assert s_ow.do([{"op": "set", "key": "repo--x",
                 "fields": {"redrive_card": {"park": on_ow, "rid": "1" * 32, "host": "buildbox",
                                             "at": now, "state": "carded", "carded_at": now}},
                 "cond": {"id": e_ow["id"]}}], "redrive carded", defer=False)[0] == "set"
dup_calls = []
out_r2 = p.settle(p.look("repo--x"), make_hub(green_routes()), card_fn=lambda *a: dup_calls.append(a) or True)
ok(out_r2.kind == "parked" and out_r2.card == "sent" and not dup_calls
   and doc()["landings"]["shop"]["j-x#2"]["card"]["state"] == "sent",
   "redrive->tug: already-carded park marks receipt sent with zero duplicate cards")

# (c) Unexpired pending redrive_card holds off Pass.reconcile_card until expired
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
p.park(c.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
e_pend = entry()
on_pend = rd.mark(q, e_pend)
assert store().do([{"op": "set", "key": "repo--x",
                    "fields": {"redrive_card": {"park": on_pend, "rid": "2" * 32, "host": "buildbox",
                                                "at": now, "state": "pending"}},
                    "cond": {"id": e_pend["id"]}}], "redrive pending", defer=False)[0] == "set"
pend_calls = []
c_hold, _ = p.reconcile_card(p.look("repo--x"), card_fn=lambda *a: pend_calls.append(a) or True)
ok(c_hold == "owed" and not pend_calls, "unexpired pending redrive_card holds off Pass.reconcile_card")

# (d) Finding 7: cut card-ack push reply + concurrent unpark returns ('sent', None), never stale pre-ack cur
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
p.park(c.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
p_ack = make_pass()
seen_owed = p_ack.look("repo--x")
real_push = p_ack.s.push

def push_cut_then_unpark(*a, **k):
    res = real_push(*a, **k)
    assert res[0] == "ok"
    if (entry().get("redrive_card") or {}).get("state") == "pending":
        return res   # the reservation's push; the acknowledgment's is the one cut
    assert store().do([{"op": "unpark", "key": "repo--x", "person": True, "by": "owner", "at": now + 5}],
                      "concurrent unpark", defer=False)[0] == "queued"
    return ("down", "cut")

p_ack.s.push = push_cut_then_unpark
c_st, c_seen = p_ack.reconcile_card(seen_owed, card_fn=lambda *a: True)
ok(c_st == "sent" and c_seen is None and entry()["state"] == "queued",
   "cut card-ack push + concurrent unpark returns ('sent', None), never stale pre-ack Seen (%s, %s)" % (c_st, c_seen))

# (e) a peer's redrive pass runs while the tug's card is in flight: the reservation keeps it off
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
p.park(c.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
ok(not entry().get("redrive_card"), "a card that did not go out gives its reservation back")
sent_e, peer_e = [], []


def send_beside_peer(*a):
    sent_e.append(a)
    os.environ["DISPATCH_HOST"] = "buildbox"
    try:
        # another host has a lock folder of its own, so the reservation alone must hold it off
        with _patch.object(rd, "_card_emitter", side_effect=lambda *a: contextlib.nullcontext(True)), \
                _patch.object(q, "logbook_card", side_effect=lambda *a, **k: sent_e.append(a) or True):
            peer_e.append(rd._issue_card(q, store(), "repo--x", entry(), immediate=True))
    finally:
        os.environ["DISPATCH_HOST"] = "laptop"
    return True


c_e, _ = p.reconcile_card(p.look("repo--x"), card_fn=send_beside_peer)
ok(c_e == "sent" and len(sent_e) == 1 and "pending on laptop" in str(peer_e[0]) and entry()["redrive_card"]["state"] == "carded",
   "a peer's redrive finds the tug's reservation and sends nothing (%s)" % peer_e)

# (f) the card went out, its acknowledgment did not: a peer holds off, and this host closes it without a second card
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
p.park(c.seen, "held", "PR held by owner", person=True, card_fn=lambda *a: False)
lb_f, p_f = [], make_pass()
seen_f, push_f = p_f.look("repo--x"), p_f.s.push
p_f.s.push = lambda *a, **k: ("down", "cut") if (entry().get("redrive_card") or {}).get("state") == "pending" else push_f(*a, **k)
with _patch.object(q, "logbook_card", side_effect=lambda *a, **k: lb_f.append(a) or True):
    c_f, _ = p_f.reconcile_card(seen_f)
    ok(c_f == "owed" and len(lb_f) == 1 and entry()["redrive_card"]["state"] == "pending", "a cut acknowledgment leaves the card owed and reserved")
    turn(lambda d: dict(d, passes={"shop": dict(d["passes"]["shop"], at=now - 2 * PERIOD, until=now - 1)}))
    os.environ["DISPATCH_HOST"] = "buildbox"
    lease("g2", "shop", True, now)
    c_peer, _ = make_pass(gen="g2").reconcile_card(make_pass(gen="g2").look("repo--x"))
    os.environ["DISPATCH_HOST"] = "laptop"
    ok(c_peer == "owed" and len(lb_f) == 1, "a peer sends no second card while the reservation is fresh")
    turn(lambda d: dict(d, passes={"shop": dict(d["passes"]["shop"], at=now - 2 * PERIOD, until=now - 1)}))
    lease("g3", "shop", True, now)
    p_f3 = make_pass(gen="g3")
    c_f3, _ = p_f3.reconcile_card(p_f3.look("repo--x"))
    ok(c_f3 == "sent" and len(lb_f) == 1 and entry()["redrive_card"]["state"] == "carded",
       "the host that filed it closes the reservation and files nothing (%s, %d)" % (c_f3, len(lb_f)))


print("  18b. a caller's parts, a check's own attempt, and reads the tug must not guess")
CANARY = {"canary": {"state": "completed"}}
for label, head, comments, lands in (("owned", HEAD_A, None, True), ("foreign", FOREIGN, [], False)):
    reset()
    p = make_pass()
    c = p.claim(p.look("repo--x"))
    pr_m = mk_pr(state="closed", sha=head, merged_at="2026-12-24T02:00:00Z", merge_commit_sha=MERGE_SHA)
    out_c = p.settle(c.seen, make_hub(green_routes(sha=head, pr_obj=pr_m, comments=comments)), parts=dict(CANARY), card_fn=lambda *a: True)
    row_c = doc()["landings"]["shop"]["j-x#2"]
    ok(out_c.kind == ("merged" if lands else "parked") and (row_c.get("canary") == CANARY["canary"]) is lands,
       "%s merge: the caller's part is %s" % (label, "written with the proof" if lands else "left out"))
ATT = "/repos/%s/commits/%s/check-runs?filter=all&per_page=100&page=1" % (SLUG, HEAD_A)
r_att = green_routes()
r_att[ATT] = (200, {"check_runs": [
    {"id": 10, "name": "check", "status": "completed", "conclusion": "failure", "started_at": "2026-12-24T00:00:00Z",
     "details_url": "https://github.com/%s/actions/runs/501/job/9001" % SLUG},
    {"id": 11, "name": "check", "status": "completed", "conclusion": "skipped", "started_at": "2026-12-24T01:00:00Z",
     "details_url": "https://github.com/%s/actions/runs/501/job/9002" % SLUG}]})
r_att["/repos/%s/actions/runs/501" % SLUG] = (200, {"status": "completed", "conclusion": "cancelled", "run_attempt": 2, "created_at": "2026-12-24T00:00:00Z"})
it_none = tl.checks(make_hub(r_att), SLUG, HEAD_A, "main", str(SHOP)).items[0]
r_att["/repos/%s/actions/jobs/9001" % SLUG] = (200, {"run_attempt": 1})
it_one = tl.checks(make_hub(r_att), SLUG, HEAD_A, "main", str(SHOP)).items[0]
ok((it_none.state, it_none.attempt, it_one.state, it_one.attempt) == ("failed", None, "failed", 1),
   "a failed check names its own job's attempt, or none where that does not read (%s, %s)" % (it_none.attempt, it_one.attempt))
r_fp = green_routes()
r_fp[ATT] = (200, {"check_runs": [{"id": 10, "name": "check", "status": "completed", "conclusion": "failure"}]})
r_fp["/repos/%s/commits/%s/status?per_page=100&page=1" % (SLUG, HEAD_A)] = (200, {"statuses": [{"id": 20, "context": LINUX, "state": "pending"}]})
ok(tl.checks(make_hub(r_fp), SLUG, HEAD_A, "main", str(SHOP)).state == "pending", "one failed and one pending check reads pending")
r_nr = green_routes()
r_nr[ATT] = (502, {})
ok(tl.checks(make_hub(r_nr), SLUG, HEAD_A, "main", str(SHOP)).state == "unread", "a check list that does not read is unread, never empty")
reset()
p = make_pass()
c = p.claim(p.look("repo--x"))
pe = p.write(c.seen, {"op": "set", "fields": {"note": "eff"}}, "effect", {"effect": {"op": "arm", "at": now}})
r_hid = green_routes()
r_hid["/repos/%s/branches/main/protection/required_status_checks" % SLUG] = (500, {})
out_h2 = p.settle(pe.seen, make_hub(r_hid))
ok(out_h2.kind == "unread" and entry().get("tug"), "hidden protection with an open effect keeps the claim")


print("  19. _iso_epoch handles 1-, 2-, 4-, 5-, 7-digit fractions and naive UTC on Python 3.9+")
for ts in ("2026-12-24T00:00:00Z", "2026-12-24T00:00:00.5Z", "2026-12-24T00:00:00.50Z",
           "2026-12-24T00:00:00.1234Z", "2026-12-24T00:00:00.12345Z", "2026-12-24T00:00:00.1234567z",
           "2026-12-24T00:00:00"):
    val = tl._iso_epoch(ts)
    ok(isinstance(val, float) and abs(val - 1798070400.0) < 1.0, "_iso_epoch parses %r -> %s" % (ts, val))

print("FAILED: %d" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""stuck-ships S1's cases for autofinish-run's lander: the roads and their refusals, the caps in lander.json, the mode
flag, the resets. test_lander.sh builds the scratch repo, HOME and config dir, then runs this:

    python3 lander_cases.py <bin dir> <worktree> <primary> <scratch dir>

GitHub, the account tool, keel and dispatch's verdict are stood in for in-process; git and the store are real.
Prints one `ok`/`FAIL` line per case and exits with the failures' count (capped at 1)."""
import argparse
import collections
import contextlib
import datetime
import importlib.machinery
import io
import json
import os
import re
import subprocess
import sys
import time
import types
import urllib.parse
import uuid
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config
own_config.own(sys.argv[4] if len(sys.argv) > 4 else sys.argv[1], "test_lander.sh")
B, W, R, T = sys.argv[1:5]
# a case run outside test_lander.sh would delete this Mac's lander.json and write its day log (AGENTS.md's trap)
for _v in ("HOME", "AUTOFINISH_STATE_DIR"):
    if not os.path.realpath(os.environ.get(_v) or "/").startswith(os.path.realpath(T) + os.sep):
        sys.exit("lander_cases.py: %s is not under the suite's scratch %s — run it through test_lander.sh" % (_v, T))
m = importlib.machinery.SourceFileLoader("afr_lander", os.path.join(B, "autofinish-run")).load_module()
READ_OUTCOME = m.read_outcome   # the real one, for queue-claim-dead's cases: earlier cases stand it in for good
fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s: expected [%s] got [%s]" % (label, want, got))
        fails += 1


def git(where, *a):
    return subprocess.run(["git", "-C", where] + list(a), capture_output=True, text=True, check=True).stdout.strip()


def head():
    return git(W, "rev-parse", "HEAD")


def origin_main():
    return git(R, "ls-remote", "origin", "refs/heads/main").split()[0]


def advance_main(msg):
    """A commit on main, published to origin as a merge elsewhere would leave it (no push verb in the suite's text)."""
    git(R, "commit", "-q", "--allow-empty", "-m", msg)
    subprocess.run(["git", "-C", R, "send-pack", os.path.join(T, "origin.git"), "main:refs/heads/main"],
                   capture_output=True, check=True)
    git(R, "update-ref", "refs/remotes/origin/main", "main")


def iso(ago=0):
    return datetime.datetime.fromtimestamp(time.time() - ago).astimezone().isoformat(timespec="seconds")


def settlement_activity_cases():
    """Real state/dispatch readers and process checks; PR and hold writes stay in memory."""
    root = os.path.join(T, "hold-activity")
    state_dir, runs = os.path.join(root, "state"), os.path.join(root, "runs")
    os.makedirs(state_dir, exist_ok=True)
    os.makedirs(runs, exist_ok=True)
    t = argparse.Namespace(state_dir=state_dir, primary=root, branch="claude/laptop/hold-activity", tip="a" * 40)
    sid = "abcdef34-0000-0000-0000-000000000001"
    state_path, owner_path = os.path.join(state_dir, m.STATE), os.path.join(state_dir, m.common.OWNER_FILE)
    old_path, new_path = [os.path.join(runs, name + ".abcdef34.json") for name in ("older", "resumed")]
    later_sid = "fedcba98-0000-0000-0000-000000000002"
    later_path = os.path.join(runs, "later.fedcba98.json")
    entry, row = {}, {}
    rc = m.load_bin("dispatch-rc")

    def write(path, data):
        with open(path, "w") as f:
            json.dump(data, f)

    def setup(reason, legacy=False):
        for path in (state_path, owner_path, old_path, new_path, later_path):
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
        m.write_state(t, {"session": sid, "started": iso(300), "ended": iso(60), "outcome": "stopped"})
        entry["hold"] = {"label": "lander-hold", "head": t.tip, "reason": reason, "started": True, "at": iso(200)}
        if not legacy:
            entry["hold"]["session"] = sid
        row.update(number=7, labels=[{"name": "lander-hold"}], head={"sha": t.tip})

    def held(label):
        before = entry["hold"].copy()
        check((m.settle_hold(t)[0], entry.get("hold"), row["labels"]),
              (3, before, [{"name": "lander-hold"}]), label)

    def unlabel(slug, number):
        row["labels"] = []
        return True

    ended = {"session": sid, "started": int(time.time()) - 300, "ended": int(time.time()) - 60}
    live = {"session": sid, "started": int(time.time()) - 10, "ended": None, "pid": os.getpid(), "mode": "headless"}
    with patch.multiple(m, RUNS=runs, lander_entry=lambda t: entry, lander_key=lambda *a: "hold-activity",
                        lander_update=lambda key, op: op(entry), open_pr_row=lambda t: ("test/repo", row),
                        unlabel_hold=unlabel, load_bin=lambda name: rc):
        for reason in ("relaunch", "refinish"):
            setup(reason)
            write(old_path, ended)
            real_lstat = os.lstat

            def denied_lookup(path, *args, **kw):
                if os.fspath(path) in (state_path, owner_path):
                    raise PermissionError("state directory lookup refused")
                return real_lstat(path, *args, **kw)

            def denied_read(path, *args, **kw):
                if os.fspath(path) == state_path:
                    raise PermissionError("state directory read refused")
                return open(path, *args, **kw)

            with patch.object(m, "open", denied_read, create=True), patch.object(m.os, "lstat", side_effect=denied_lookup):
                held("%s: denied state-directory reads and lookups retain the hold" % reason)
            setup(reason)
            write(old_path, ended)
            with patch.object(m.os, "lstat", side_effect=denied_lookup):
                held("%s: denied owner lookup with readable ended state retains the hold" % reason)
            setup(reason)
            write(old_path, ended)
            write(owner_path, {"session": "active-owner"})
            with patch.object(m.os.path, "getmtime", side_effect=PermissionError("owner timestamp read refused")):
                held("%s: an unreadable owner timestamp retains the hold" % reason)
            setup(reason)
            write(old_path, ended)
            os.remove(state_path)
            check((m.settle_hold(t)[0], entry.get("hold"), row["labels"]), (0, None, []),
                  "%s: provably absent state and owner files allow release on the ended dispatch record" % reason)

            for order in ((old_path, new_path), (new_path, old_path)):
                setup(reason)
                write(old_path, ended)
                write(new_path, live)
                with patch.object(m.os, "scandir") as listing:
                    listing.return_value.__enter__.side_effect = lambda: iter([
                        argparse.Namespace(path=p, name=os.path.basename(p)) for p in order])
                    held("%s: a resumed live record retains the hold in order %s" % (reason, tuple(
                        os.path.basename(p) for p in order)))

            for field in ("pid", "watcher"):
                setup(reason)
                write(new_path, {"session": sid, "ended": None, field: str(os.getpid()), "mode": "headless"})
                held("%s: a live legacy string %s retains the hold" % (reason, field))

            for activity in ("live", "torn", "ended"):
                setup(reason)
                write(old_path, ended)
                m.write_state(t, {"session": later_sid, "started": iso(40), "ended": iso(10), "outcome": "stopped"})
                if activity == "torn":
                    with open(later_path, "w") as f:
                        f.write("{torn")
                else:
                    write(later_path, dict(live if activity == "live" else ended, session=later_sid))
                if activity != "ended":
                    held("%s: A's hold checks %s dispatch activity for the later ended state B" % (reason, activity))
                else:
                    check((m.settle_hold(t)[0], entry.get("hold"), row["labels"]), (0, None, []),
                          "%s: A's hold lifts once B's resumed activity has ended too" % reason)

            for tied in (False, True):
                for order in ((old_path, new_path), (new_path, old_path)):
                    setup(reason)
                    os.remove(state_path)
                    write(old_path, dict(ended, started="10" if tied else "9", ended=None))
                    write(new_path, dict(ended, started="10", ended=str(int(time.time()) - 60)))
                    with patch.object(m.os, "scandir") as listing:
                        listing.return_value.__enter__.side_effect = lambda: iter([
                            argparse.Namespace(path=p, name=os.path.basename(p)) for p in order])
                        check((m.settle_hold(t)[0], entry.get("hold"), row["labels"]), (0, None, []),
                              "%s: absent state uses the completed resume, timestamps %s, order %s" % (
                                  reason, "tied" if tied else "numeric strings", tuple(os.path.basename(p) for p in order)))

            for activity in ("live", "torn", "ended", "absent"):
                setup(reason, legacy=True)
                if activity == "torn":
                    with open(new_path, "w") as f:
                        f.write("{torn")
                elif activity != "absent":
                    write(new_path, live if activity == "live" else ended)
                if activity in ("live", "torn"):
                    held("%s: a legacy hold checks its ended state's session against %s dispatch activity" % (
                        reason, activity))
                else:
                    check((m.settle_hold(t)[0], entry.get("hold"), row["labels"]), (0, None, []),
                          "%s: a legacy hold with %s dispatch activity still lifts" % (reason, activity))


def tree():
    return m.Tree(W)


def set_prev(**kw):
    """The worktree's last run, ended unless a case says otherwise."""
    st = {"started": iso(3600), "session": str(uuid.uuid4()), "tip": head(), "by": "sweep", "rule": "A",
          "window": "finish · lander", "account": "acct-pro", "ended": iso(60), "outcome": "stopped", "pr": 7,
          "gate": "G4", "base": "main", "base_tip": origin_main()}
    st.update(kw)
    m.write_state(tree(), st)
    return st


def set_last(gate, text, ts=None):
    """The stop's own `autofinished` line, stamped with the worktree's last run's `ended` (as record() writes it), or
    TS: a road reads its stop's own line only (stop_line)."""
    t = tree()
    os.makedirs(os.path.join(t.common, "claude"), exist_ok=True)
    ts = ts or (m.read_state(t) or {}).get("ended") or "2000-01-01T00:00:00+00:00"
    with open(os.path.join(t.common, "claude", "autofinished"), "a") as f:
        f.write("%s stopped %s %s %s\n" % (ts, t.branch, gate, text))


def store():
    try:
        with open(m.lander_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def entry():
    t = tree()
    return store().get(m.lander_key(t.primary, t.branch)) or {}


def clear_store():
    """A fresh store, and the stand-in PR without the lander's label a hold of the old store put on (S5: a label with
    no record is an orphan, which no road takes over)."""
    for p in (str(m.lander_path()),):
        try:
            os.remove(p)
        except OSError:
            pass
    if isinstance(PR.get("labels"), list):
        PR["labels"] = [l for l in PR["labels"] if l.get("name") != "lander-hold"]


def judge(by, road=None):
    """(rc, text) of refusal() for the worktree as it stands: rc 0 when it would start."""
    t = tree()
    why = m.refusal(t, m.read_state(t), by, road=road)
    return (getattr(why, "rc", 3), str(why)) if why else (0, "")


# GitHub: one open PR, #7, whose fields a case sets
PR = {}
CLOSED = []   # the head's closed PRs (the done road reads them when none is open)


API_CALLS = []
AM_SEQ = []   # the auto_merge each pulls/7 read gives next (a slow disarm), consumed one a read
DISARM_OK = [True]   # GraphQL's disablePullRequestAutoMerge answers (False: an error, auto-merge left on)
LIST_OK = [True]     # the open-PR list reads (False: a failed read, which is no "no PR")


def api(method, path, body=None, tok=None, timeout=15):
    API_CALLS.append((method, path))
    if method == "GET" and "/pulls?state=open" in path:
        return (200, [dict(PR, number=7)] if PR else []) if LIST_OK[0] else (502, None)
    if method == "GET" and "/pulls?state=closed" in path:   # the done road's let-go test: CLOSED as GitHub lists it
        return (200, [dict(c) for c in CLOSED]) if LIST_OK[0] else (502, None)
    if not PR:
        return 404, None
    if method == "POST" and path == "/graphql":
        if not DISARM_OK[0]:
            return 200, {"errors": [{"message": "stand-in refusal"}]}
        PR["auto_merge"] = None
        return 200, {"data": {"disablePullRequestAutoMerge": {"clientMutationId": None}}}
    if method == "GET" and path.endswith("/pulls/7"):
        if AM_SEQ:
            PR["auto_merge"] = AM_SEQ.pop(0)
        return 200, dict(PR, number=7)
    # the lander's hold (S5): the label made, put on and taken off #7, as GitHub answers
    if method == "POST" and path.endswith("/labels") and "/issues/" not in path:
        return 201, {}
    if method == "POST" and path.endswith("/issues/7/labels"):
        PR["labels"] = [l for l in PR.get("labels") or []]
        PR["labels"] += [{"name": n} for n in body["labels"] if n not in [l["name"] for l in PR["labels"]]]
        return 200, PR["labels"]
    if method == "DELETE" and "/issues/7/labels/" in path:
        name = path.rsplit("/", 1)[1]
        had = [l for l in PR.get("labels") or [] if l["name"] == name]
        PR["labels"] = [l for l in PR.get("labels") or [] if l["name"] != name]
        return (200 if had else 404), None
    return 404, None


m.common.api = api
m.DISARM_WAIT_S, m.DISARM_POLL_S = 0.3, 0.01   # a disarm that never comes ends in a case's second, not a minute
m.common.find_pr = lambda slug, branch, tok=None: dict(PR, number=7) if PR else None   # the list's row carries auto_merge


def pr(state="dirty", sha=None, draft=False, auto_merge=None, labels=()):
    PR.clear()
    PR.update(mergeable_state=state, head={"sha": sha or head()}, draft=draft, auto_merge=auto_merge, node_id="PR_7",
              labels=[{"name": n} for n in labels] if labels is not None else None)


class FakeAf:
    """bin/autofinish's ladder, stood in: a mode, and a held slice that holds whatever it is asked."""

    def __init__(self, mode=None, unread=False, handed=None, live=()):
        self.mode, self.unread, self.handed, self.live = mode, unread, handed, list(live)
        self.asked = []

    def live_sessions(self):
        return [{"sessionId": s} for s in self.live]

    def landing_mode(self, branch, primary=None):
        return self.mode, ("helm did not load" if self.unread else None)

    def mode_unreadable(self, why):
        return self.unread

    def effective_mode(self, by, mode, **kw):
        return mode or by

    def held_slice(self, *a):
        return "a held path (.claude/workflow.json; the autofinish_exclude list)"

    def brief_held(self, *a):
        return None

    def handed_held(self, *a, **kw):
        self.asked.append("handed_held")
        return self.handed

    def memo_status(self, *a, **kw):
        return None   # keel could not say: the stand road waits


REAL_LANDER = m._lander
m._lander = lambda: FakeAf()
CALLS = []
real_start_cmd = m.start_cmd


def start_cmd(*a, **kw):
    cmd = real_start_cmd(*a, **kw)
    CALLS.append(cmd)
    return cmd


m.start_cmd = start_cmd
m.account_pick = lambda t, cached=False: ("acct-new", None, "the stub's pick")
m.end_warm = lambda t, args, cap=None: None
m.draw_arm = lambda t: (None, "rotation off: no %s" % m.ROTATION_KEY)
m.open_sessions = lambda *a, **k: []
# Main's exec'd waiter passes (waiter, t, args, out_path); this pre-rebase copy passes (fn, out_path).
# Keep both call shapes harmless while these cases travel through the landing's rebase.
m.detach = lambda waiter, t, args=None, out_path=None: None
VERDICT = ["started"]
m.await_verdict = lambda t, sid, log_from, bound: (VERDICT[0], "the stub's verdict")


def start(by, road=None, verdict="started", merge=False, run_session=None, lifted=True):
    """start() as run_main calls it, dispatch's verdict stood in: (rc, stderr). LIFTED: a started lander hold the run
    before left is taken off first, as that session's `pr ready` would have (S5); an unstarted one stays."""
    VERDICT[0] = verdict
    key = m.lander_key(tree().primary, tree().branch)
    held = store() if isinstance(store(), dict) else {}
    held = held.get(key) if isinstance(held.get(key), dict) else {}
    if lifted and isinstance(held.get("hold"), dict) and held["hold"].get("started"):
        m.lander_update(key, lambda e: e.update(hold=None))
        PR["labels"] = [l for l in PR.get("labels") or [] if l.get("name") != "lander-hold"] if PR.get("labels") is not None else None
    args = argparse.Namespace(by=by, road=road, rule="C", merge=merge, hold=False, digest=None, session=None, on="here",
                              priority=None, run_session=run_session, bundle=None, ticket=None, sent_from=None, dry=False,
                              queue=None, job=None, sent=False)
    t = tree()
    t.shipped, t.stay, t.budget, t.deadline, t.reserve = None, None, 100, time.time() + 100, 5
    try:
        os.remove(os.path.join(t.state_dir, "owner.json"))
    except OSError:
        pass
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        rc = m.start(t, args)
    return rc, err.getvalue()


def state():
    return m.read_state(tree())


def end_run(**kw):
    """The run start() wrote, ended as its waiter would: a stop on that tip."""
    st = state()
    st.update(dict({"ended": iso(), "outcome": "stopped", "gate": "no-landing", "base": "main",
                    "base_tip": st.get("base_tip") or origin_main()}, **kw))
    m.write_state(tree(), st)


def day_log():
    try:
        with open(os.path.join(m.LOGS, "autofinish-%s.log" % m.log_day())) as f:
            return f.read()
    except OSError:
        return ""


print("the refinish road (a): a DIRTY PR after main moved, on this worktree's HEAD")
clear_store()
base = origin_main()
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
check(judge("lander", "refinish")[0], 3, "main unmoved since the run: the road waits (exit 3)")
check("has not moved" in judge("lander", "refinish")[1], True, "  saying main has not moved")
for by in ("sweep", "override", "typed", "chain"):
    check(judge(by)[0], 3, "  and every other by is refused on that tip (%s)" % by)
advance_main("main moves")
check(judge("lander", "refinish"), (0, ""), "main moved: the refinish road starts on the same tip")
check(judge("sweep")[0], 3, "  while the same-tip rule still refuses a sweep")
check(getattr(m.refusal(tree(), state(), "sweep"), "same_tip", False), True, "  a refusal marked same-tip")
set_prev(outcome="stopped", gate="no-landing", base_tip=base)
check(judge("lander", "refinish")[0], 0, "a no-landing stop with a ready PR: taken")
pr("dirty", draft=True)
check(judge("lander", "refinish")[0], m.DEAD_ROAD_RC, "  a draft PR: not, and never by this road (DEAD_ROAD_RC, S3's (3))")
pr("dirty")
set_prev(outcome="stopped", gate="G11", base_tip=base)
check(judge("lander", "refinish")[0], 0, "a G11 stop: taken")
for g in ("G1r", "G4", "held", "G1"):
    set_prev(outcome="stopped", gate=g, base_tip=base)
    check(judge("lander", "refinish")[0], 3, "a %s stop: not the refinish road's" % g)
set_prev(outcome="launched", gate=None, base_tip=None)
check(judge("lander", "refinish")[0], 0, "a record with no base_tip (a failed ls-remote, a pre-S1 run): main read from git")
set_prev(outcome="launched", gate=None, base_tip=origin_main())
check(judge("lander", "refinish")[0], 0, "a base_tip equal to main now (a conflict landed mid-run): main is past HEAD")
pr("dirty", labels=["hold"])
r = judge("lander", "refinish")
check(r[0], m.DEAD_ROAD_RC, "a PR labelled hold: never re-finished, the owner's (DEAD_ROAD_RC)")
check("labelled `hold`" in r[1], True, "  saying so")
pr("dirty", labels=["lander-hold"])
check(judge("lander", "refinish")[0], 0, "  the lander's own lander-hold label is no such hold")
pr("dirty", labels=None)
check(judge("lander", "refinish")[0], 3, "labels that do not read: the road waits")
set_prev(outcome="stopped", gate="G11", base_tip=base)
pr("dirty", draft=True)
check(judge("lander", "refinish")[0], m.DEAD_ROAD_RC, "a G11 stop's draft PR: not re-finished, the owner's (DEAD_ROAD_RC)")
pr("dirty", draft=None)
check(judge("lander", "refinish")[0], 3, "  nor one whose draft flag did not read")
pr("dirty")
set_prev(outcome="launched", gate=None, base_tip=base, pushed="1" * 40)
r = judge("lander", "refinish")
check(r[0], 3, "HEAD past the tip its run pushed: not the refinish road's")
check("the work since is the sweep's" in r[1], True, "  saying whose it is")
set_prev(outcome="launched", gate=None, base_tip=base, pushed=head())
check(judge("lander", "refinish")[0], 0, "HEAD the tip its run pushed: taken")
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty", sha="0" * 40)
r = judge("lander", "refinish")
check(r[0], 3, "a DIRTY PR whose head is not this worktree's HEAD: skipped")
check("another Mac's" in r[1], True, "  as another Mac's")
pr("clean")
check(judge("lander", "refinish")[0], 3, "a PR that is not DIRTY: not re-finished")
pr("dirty")
prev_tip = head()
git(W, "commit", "-q", "--allow-empty", "-m", "a curation rewrote HEAD")
set_prev(outcome="stopped", gate="G1r", tip=prev_tip)
check(judge("sweep"), (0, ""), "a rewritten HEAD is not refused by the same-tip test")

print("a DIRTY re-finish spends a re-finish whatever HEAD did; the third is refused STUCK_RC")
clear_store()
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
check(start("lander", "refinish")[0], 0, "the first re-finish starts")
check(entry().get("refinishes"), 1, "  and spends one")
check(state().get("by"), "lander", "  recorded by lander")
git(W, "merge", "-q", "--no-edit", "refs/remotes/origin/main")   # the re-finish's rebase: main is in HEAD now
pr("dirty")
end_run(gate="G11", pushed=head())   # the tip its push sent, read back at its end (landing_fields)
check(judge("lander", "refinish")[0], 3, "  the next waits until main moves past HEAD again")
advance_main("main moves under the re-finished PR")
pr("dirty")
check(start("lander", "refinish")[0], 0, "a second on a moved HEAD starts")
check(entry().get("refinishes"), 2, "  and spends the second")
end_run(gate="G11", pushed=head())
advance_main("and again")
pr("dirty")
rc, err = start("lander", "refinish")
check(rc, m.STUCK_RC, "the third is refused STUCK_RC")
check("refinish road is spent" in err, True, "  naming the spent road")
check(entry().get("refinishes"), 2, "  spending nothing")
has = day_log()
check(" road=refinish stopped_on=" in has, True, "the start line names the road and the stopped run's login")
check(" account=acct-new " in has, True, "  beside account=, the new pick")
check(" by=lander via=" in has, True, "  by=lander, via the stopped run's by")

print("a start dispatch refused spends nothing; an unconfirmed one spends")
clear_store()
advance_main("main moves again")
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
check(start("lander", "refinish", verdict="refused")[0], m.REFUSED_RC, "dispatch refused the start (no room): exit 5")
check(entry().get("refinishes", 0), 0, "  no re-finish spent")
# the waiter's record of a refused start, as record() writes it: no base_tip, the new pick's account, its own start
real_read_outcome = m.read_outcome
m.read_outcome = lambda t, sid, log_from: ("never-started", None, "refused", ["FAILED: no room on this host"])
with redirect_stdout(io.StringIO()):
    m.record(tree(), dict(state()), 0, 5, None, [])
m.read_outcome = real_read_outcome
check((state().get("gate"), state().get("base_tip"), state().get("account")), ("refused", None, "acct-new"),
      "  the waiter recorded the refused start (no base_tip, the new pick)")
check(judge("lander", "refinish"), (0, ""), "  and the road judges the stop it passed on, not that record: it starts")
check(start("lander", "refinish")[0], 0, "  the retry starts")
has = day_log().splitlines()[-1]
check("road=refinish stopped_on=acct-pro" in has, True, "  stopped_on names the stop's login, never the refused pick's")
check(" via=launched" in has or " via=sweep" in has, True, "  via the stop's by")
check(entry().get("refinishes"), 1, "  one re-finish spent")
end_run(gate="G11")
clear_store()
advance_main("main moves for the no-account case")
set_prev(outcome="launched", gate=None, base_tip=base)
real_pick = m.account_pick


NOACC = [40]


def no_account(t, cached=False):
    NOACC[0] += 1   # pick's reasons quote a pace that moves every tick
    raise m.NoAccount("acct-pro: cooling down; 5h %d%% > 80%%, over pace %d%%" % (NOACC[0] + 40, NOACC[0]))


m.account_pick = no_account
check(start("lander", "refinish")[0], 3, "no account for it: refused before any write (exit 3)")
check(entry().get("refinishes", 0), 0, "  no re-finish spent")
m.account_pick = real_pick


class Killed(BaseException):
    pass


def killed(*a):
    raise Killed()


m.await_verdict = killed
try:
    start("lander", "refinish")
except Killed:
    pass
m.await_verdict = lambda t, sid, log_from, bound: (VERDICT[0], "the stub's verdict")
check(entry().get("refinishes"), 1, "a caller killed during the verdict wait leaves the road spent (spent before the detach)")
end_run(gate="G11")
clear_store()
advance_main("main moves for the queued case")
set_prev(outcome="launched", gate=None, base_tip=base)
# finish-as-task: a finish queued in the fleet writes nothing here and spends at its claim's start (test_finish_queue.sh's
# lander cases); dispatch --start says no `queued` any more, so the verdicts left are started, refused and unconfirmed
check(start("lander", "refinish", verdict="unconfirmed")[0], 0, "an unconfirmed re-finish (exit 0: it may be going)…")
check(entry().get("refinishes"), 1, "  spends its road: the run may be going")
r = judge("lander", "refinish")
check(r[0], 3, "  the next tick's road waits (exit 3) while that run has not ended…")
check("has not ended" in r[1], True, "  …never answered by the cap")
end_run(gate="G11")
advance_main("main moves once more")
check(start("lander", "refinish")[0], 0, "a started one…")
check(entry().get("refinishes"), 2, "  spends its road too")
r = judge("lander", "refinish")
check(r[0], 3, "  and a run not ended waits before the spent cap is read")
end_run(gate="G11")
advance_main("main moves past it")
check(judge("lander", "refinish")[0], m.STUCK_RC, "  once it ended, the spent cap: STUCK_RC")

print("the login road (b): the stop's class, never the logged-out row")
clear_store()
acct_home = os.path.join(T, "acct-pro-home")
os.makedirs(acct_home, exist_ok=True)
lo_calls = os.path.join(T, "logged-out.calls")
stub = os.path.join(T, "account-stub")
with open(stub, "w") as f:
    f.write("#!/bin/sh\n"
            "if [ \"$*\" = 'limits --all --parked --json --cached' ]; then\n"
            "  printf '%%s\\n' '[{\"label\": \"acct-pro\", \"home\": \"%s\"}, "
            "{\"label\": \"acct spaced\", \"home\": \"%s\"}]'\n"
            "  exit 0\n"
            "fi\n"
            "if [ \"$1\" = 'logged-out' ] && [ \"$2\" = '--set' ] && [ $# -eq 3 ] && [ -n \"$3\" ]; then\n"
            "  printf '%%s\\n' \"$3\" >> '%s'\n"
            "  exit 0\n"
            "fi\n"
            "echo \"account: bad call: $*\" >&2; exit 2\n" % (acct_home, acct_home, lo_calls))
os.chmod(stub, 0o755)
m.ACCOUNT = stub
real_ro, real_comment = m.read_outcome, m.comment
try:
    m.comment = lambda *a: (None, "")
    m.read_outcome = lambda t, sid, lf: ("stopped", None, "no-landing", ["Not logged in · Please run /login"])
    st_rec = set_prev(outcome=None, ended=None, gate=None, account="acct-pro")
    with redirect_stdout(io.StringIO()):
        m.record(tree(), st_rec, 0, 0, None, [])
    check(open(lo_calls).read().splitlines() if os.path.exists(lo_calls) else [], ["acct-pro"],
          "record() marks a login stop's registry login logged-out (account logged-out --set)")
    st_tok = set_prev(outcome=None, ended=None, gate=None, account="oauth-token")
    with redirect_stdout(io.StringIO()):
        m.record(tree(), st_tok, 0, 0, None, [])
    m.read_outcome = lambda t, sid, lf: ("stopped", None, "no-landing", ["API Error: 500 Internal server error"])
    st_net = set_prev(outcome=None, ended=None, gate=None, account="acct-pro")
    with redirect_stdout(io.StringIO()):
        m.record(tree(), st_net, 0, 0, None, [])
    check(open(lo_calls).read().splitlines(), ["acct-pro"],
          "  oauth-token and non-login stops leave logged-out untouched")
    # a refused mark (account exits 1) is said in the run's end line, not lost (the landing review, 2026-11-07)
    stub_no = os.path.join(T, "account-stub-refuses")
    with open(stub_no, "w") as f:
        f.write("#!/bin/sh\n"
                "if [ \"$1\" = 'logged-out' ] && [ \"$2\" = '--set' ] && [ $# -eq 3 ]; then\n"
                "  echo \"account: no account $3\" >&2; exit 1\n"
                "fi\n"
                "echo \"account: bad call: $*\" >&2; exit 2\n")
    os.chmod(stub_no, 0o755)
    m.ACCOUNT, said_lines, real_log = stub_no, [], m.log
    m.log = lambda line: said_lines.append(line)
    m.read_outcome = lambda t, sid, lf: ("stopped", None, "no-landing", ["Not logged in · Please run /login"])
    try:
        st_no = set_prev(outcome=None, ended=None, gate=None, account="acct-pro")
        with redirect_stdout(io.StringIO()):
            m.record(tree(), st_no, 0, 0, None, [])
    finally:
        m.ACCOUNT, m.log = stub, real_log
    check(any("logged-out not set (exit 1: account: no account acct-pro)" in x for x in said_lines), True,
          "  a refused logged-out mark is said in the end line (exit and why)")
finally:
    m.read_outcome, m.comment = real_ro, real_comment
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in · Please run /login")
check(judge("lander", "login"), (0, ""), "a login stop is lifted on the same tip (its row already cleared: no row read)")
check(start("lander", "login")[0], 0, "  started")
check(entry().get("relaunches", {}).get("login"), 1, "  one login relaunch spent")
end_run(gate="no-landing")
set_last("no-landing", "Not logged in · Please run /login")
check(judge("lander", "login")[0], m.STUCK_RC, "  a second: STUCK_RC")
clear_store()
set_last("no-landing", "API Error: 500 the server")
check(judge("lander", "login")[0], 3, "a network stop is no login road's")
set_last("G1", "⚠ step 1 — the /login route's test failed")
check(judge("lander", "login")[0], 3, "a G1 stop naming /login is no login road's (a no-landing stop only)")
check(judge("lander", "stand")[0], 3, "  nor the stand road's")

print("the limit road (c): any login with room (revision 10), one per login per 5h window (S2)")
clear_store()
ex = os.path.join(acct_home, "exhaustion.jsonl")
try:
    os.remove(ex)
except OSError:
    pass
# Revision 10(a): with another login (`acct-new`) having room, a limit stop migrates at once even with no exhaustion
# row, before the stopped login's reset, on a weekly limit, or from oauth-token / an unknown login; an Opus limit never does.
set_prev(outcome="stopped", gate="no-landing", account="acct-pro", started=iso(3600))
set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
check(judge("lander", "limit"), (0, ""), "another login (`acct-new`) has room: migrates with no exhaustion row")
set_last("no-landing", "You've hit your weekly limit · resets Mon 9am")
check(judge("lander", "limit"), (0, ""), "  weekly limit migrates to another login with room too")
set_prev(outcome="stopped", gate="no-landing", account="oauth-token", started=iso(3600))
set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
check(judge("lander", "limit"), (0, ""), "  a caller's token migrates to a registry login with room")
set_last("no-landing", "You've hit your Opus limit · resets 9pm")
check(judge("lander", "limit")[0], 3, "an Opus model limit is outside the limit road (exit 3, never DEAD_ROAD_RC)")

# When NO other login has room, the stopped login is eligible only once its recorded `resets_at` has passed;
# no login with room (or no exhaustion row) is always a plain wait (exit 3), never DEAD_ROAD_RC.
POOL = []


def pool_pick(t, cached=False, skip=()):
    sk = {m._norm_acct(s) for s in (skip or ())}
    for cand in POOL:
        if m._norm_acct(cand) not in sk:
            return cand, None, "pool picked %s" % cand
    raise m.NoAccount("no eligible login with room")


real_pick_stub = m.account_pick
real_limit_now = m.limit_now
m.account_pick = pool_pick
try:
    POOL[:] = ["acct-pro"]
    set_prev(outcome="stopped", gate="no-landing", account="acct-pro", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    r = judge("lander", "limit")
    check(r[0], 3, "no other login has room and acct-pro has no exhaustion row: plain wait (exit 3, never DEAD_ROAD_RC)")
    with open(ex, "w") as f:   # an older window's row (before the run) is not its own
        f.write(json.dumps({"at": time.time() - 9000, "window": "five_hour", "resets_at": time.time() - 5400}) + "\n")
    check(judge("lander", "limit")[0], 3, "  a row written before the run started is not its window's (exit 3)")
    with open(ex, "a") as f:
        f.write(json.dumps({"at": time.time() - 1800, "window": "five_hour", "resets_at": time.time() + 600}) + "\n")
    r = judge("lander", "limit")
    check((r[0], "resets at" in r[1]), (3, True), "  refused before its reset (exit 3, saying when)")
    with open(ex, "a") as f:
        f.write(json.dumps({"at": time.time() - 900, "window": "seven_day", "resets_at": time.time() + 86400}) + "\n")
        f.write(json.dumps({"at": time.time() - 600, "window": "five_hour", "resets_at": time.time() - 60}) + "\n")
    check(judge("lander", "limit"), (0, ""), "once acct-pro's newest five_hour row's reset passed: its own login is eligible")
    set_last("no-landing", "You've hit your weekly limit · resets Mon 9am")
    check(judge("lander", "limit")[0], 3, "  on a weekly limit, acct-pro waits for its seven_day reset even after five_hour passed")
    with open(ex, "a") as f:
        f.write(json.dumps({"at": time.time() - 300, "window": "seven_day", "resets_at": time.time() - 30}) + "\n")
    check(judge("lander", "limit"), (0, ""), "  once seven_day's reset passed, acct-pro is eligible on a weekly limit too")
    with open(ex, "w") as f:   # the window's one row, written by a probe before the run started; reset since
        f.write(json.dumps({"at": time.time() - 5400, "window": "five_hour", "resets_at": time.time() - 60}) + "\n")
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    check(judge("lander", "limit"), (0, ""), "  a row written before the run, for the window it ran in, counts too")
    POOL[:] = []
    set_prev(outcome="stopped", gate="no-landing", account="acct-gone", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    check(judge("lander", "limit")[0], 3, "an unknown login with no other login having room: plain wait (exit 3)")
    set_prev(outcome="stopped", gate="no-landing", account="oauth-token", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    check(judge("lander", "limit")[0], 3, "  and a caller's token with no registry login having room: plain wait (exit 3)")
    POOL[:] = ["acct spaced"]
    with open(ex, "a") as f:
        f.write(json.dumps({"at": time.time() - 600, "window": "five_hour", "resets_at": time.time() - 60}) + "\n")
    set_prev(outcome="stopped", gate="no-landing", account="acct_spaced", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    check(judge("lander", "limit"), (0, ""), "a label with a space, as pick records it, is read")
    # an Orca profile's log holds another seat's rows copied in: only the login's own seat's rows judge (round 3)
    POOL[:] = ["acct-pro"]
    with open(os.path.join(acct_home, ".claude.json"), "w") as f:
        json.dump({"oauthAccount": {"accountUuid": "aaaaaaaa-1111", "organizationUuid": "oooooooo-2222"}}, f)
    with open(ex, "w") as f:
        f.write(json.dumps({"at": time.time() - 1200, "window": "five_hour", "resets_at": time.time() + 7200,
                            "account": "aaaaaaaa"}) + "\n")
        f.write(json.dumps({"at": time.time() - 600, "window": "five_hour", "resets_at": time.time() - 60,
                            "account": "bbbbbbbb"}) + "\n")
    set_prev(outcome="stopped", gate="no-landing", account="acct-pro", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    r = judge("lander", "limit")
    check((r[0], "resets at" in r[1]), (3, True), "a newer row of another seat (copied into the profile) never lifts the road: its own reset waits")
    os.remove(os.path.join(acct_home, ".claude.json"))

    # a stopped run recorded by its config dir (its `account which` failed) is the same login as its label: pick's
    # --skip reads labels, so limit_pick names the row's label and compares homes (the landing review, 2026-11-07)
    POOL[:] = ["acct-pro", "acct-new"]
    with open(ex, "w") as f:
        f.write(json.dumps({"at": time.time() - 1200, "window": "five_hour", "resets_at": time.time() + 7200}) + "\n")
    lp = m.limit_pick(None, {"account": acct_home, "started": iso(3600)}, "You've hit your 5-hour limit · resets 9pm")
    check((lp[0], lp[3]), ("acct-new", None), "a stopped login recorded by its home is skipped by its label: acct-new picked")
    POOL[:] = ["acct-pro"]
    lp = m.limit_pick(None, {"account": acct_home, "started": iso(3600)}, "You've hit your 5-hour limit · resets 9pm")
    check((lp[0], isinstance(lp[3], m.Refusal)), (None, True), "  with only it left, it waits for its reset (no relaunch onto it)")

    # S2 & Revision 10(b): at most one road=limit relaunch per target login (`account=`) per 5-hour window.
    POOL[:] = ["acct-new", "acct-third"]
    clear_store()
    set_prev(outcome="stopped", gate="no-landing", account="acct-pro", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    check(start("lander", "limit")[0], 0, "first limit stop migrates onto acct-new")
    check(state().get("account"), "acct-new", "  recorded on acct-new")
    end_run(gate="no-landing", account="acct-new")
    set_last("no-landing", "You've hit your 5-hour limit · resets 2am")
    check(judge("lander", "limit")[0], m.STUCK_RC, "  a second limit relaunch on the same branch: STUCK_RC")
    clear_store()   # simulate a second stopped branch in the same 5-hour window, also stopped_on=acct-pro
    set_prev(outcome="stopped", gate="no-landing", account="acct-pro", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    check(start("lander", "limit")[0], 0, "second branch in the window skips spent acct-new and migrates onto acct-third")
    check(state().get("account"), "acct-third", "  landed on acct-third (read on account=, not stopped_on=acct-pro)")
    clear_store()   # a third stopped branch in the same window finds both acct-new and acct-third spent
    set_prev(outcome="stopped", gate="no-landing", account="acct-pro", started=iso(3600))
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    r = judge("lander", "limit")
    check(r[0], 3, "third branch waits (exit 3) when every login with room already took one limit relaunch in this window")

    # Revision 10(b) explicit check: stopped_on=acct-new does NOT spend acct-new; never-started does NOT spend acct-new;
    # and the 5-hour window spans midnight across two autofinish-<date>.log files.
    for fn in os.listdir(m.LOGS):
        if fn.startswith("autofinish-") and fn.endswith(".log"):
            os.remove(os.path.join(m.LOGS, fn))
    POOL[:] = ["acct-new"]
    d1 = datetime.datetime(2026, 11, 1, 23, 30, 0).astimezone()
    d2 = datetime.datetime(2026, 11, 2, 1, 30, 0).astimezone()
    m.limit_now = lambda: d2.timestamp()
    log_d1 = os.path.join(m.LOGS, "autofinish-2026-11-01.log")
    log_d2 = os.path.join(m.LOGS, "autofinish-2026-11-02.log")
    with open(log_d1, "w") as f:
        # stopped_on=acct-new landing on acct-other does not spend acct-new
        f.write("%s run repo b1 started session=11111111 tip=abc1234 rule=C by=lander via=sweep road=limit "
                "stopped_on=acct-new account=acct-other window=\"w\" — picked\n" % d1.isoformat(timespec="seconds"))
        # never-started session on acct-new does not spend acct-new
        f.write("%s run repo b2 started session=22222222 tip=abc1234 rule=C by=lander via=sweep road=limit "
                "stopped_on=acct-pro account=acct-new window=\"w\" — picked\n" % d1.isoformat(timespec="seconds"))
    with open(log_d2, "w") as f:
        f.write("%s run repo b2 never-started gate=refused session=22222222 tip=abc1234 rule=C by=lander — refused\n"
                % d2.isoformat(timespec="seconds"))
    check(judge("lander", "limit"), (0, ""),
          "stopped_on=acct-new (account=acct-other) and never-started leave acct-new's window unspent")
    with open(log_d1, "a") as f:
        f.write("%s run repo b3 started session=33333333 tip=abc1234 rule=C by=lander via=sweep road=limit "
                "stopped_on=acct-pro account=acct-new window=\"w\" — picked\n" % d1.isoformat(timespec="seconds"))
    check(judge("lander", "limit")[0], 3,
          "a started road=limit line at 23:30 in yesterday's log spends acct-new's window at 01:30 across midnight")
finally:
    m.account_pick = real_pick_stub
    m.limit_now = real_limit_now
    for fn in os.listdir(m.LOGS) if os.path.isdir(m.LOGS) else ():
        if fn.startswith("autofinish-") and fn.endswith(".log"):
            os.remove(os.path.join(m.LOGS, fn))

print("the stand road (d): a G4 stop whose items stood")
clear_store()
doc = os.path.join(W, "docs", "design.md")
os.makedirs(os.path.dirname(doc), exist_ok=True)
with open(doc, "w") as f:
    f.write("# A design\n\n1. **D1 — which way**\n  - A — this\n\n  Reversible: yes\n\n  ➤ Answer:\n")
git(W, "add", "docs/design.md")
git(W, "commit", "-q", "-m", "the design")
memo = os.path.join(T, "memo-stub")
open_n = os.path.join(T, "memo-open")
verdict_f = os.path.join(T, "memo-verdict")
unstandable_f = os.path.join(T, "memo-unstandable")   # keel's `unstandable`, as JSON; [] when absent
applied_f = os.path.join(T, "memo-applied")           # each `stand --apply` call, one doc a line
KEEL = os.path.realpath(os.path.join(B, "..", "..", "keel", "bin", "keel"))
with open(verdict_f, "w") as f:
    f.write("due")
STATUS_OK = ("printf '{\"verdict\": \"%%s\", \"items\": 1, \"unanswered\": %%s, \"deadline\": \"2026-11-08T00:00:00Z\", "
             "\"unstandable\": %%s}\\n' \"$(cat %s)\" \"$(cat %s)\" \"$(cat %s 2>/dev/null || echo '[]')\"\n"
             % (verdict_f, open_n, unstandable_f))


def keel_stub(status=STATUS_OK, landing=None):
    """keel stood in for `status` (it needs a GitHub link) and `stand --apply` (a commit as keel's makes: the reply,
    Stood-By: autofinish), each call's arguments checked as the real verb takes them (AGENTS.md's stub trap); keel's
    own `stand --list` and `landing` run for real (S6: the lander reads keel's item parsing, never a copy)."""
    with open(memo, "w") as f:
        f.write("#!/bin/sh\nbad() { echo \"keel: bad call: $*\" >&2; exit 2; }\n"
                "case \"$1 $2\" in\n"
                "  'stand --list') { [ $# -eq 4 ] && [ \"$3\" = --base ]; } || bad \"$@\"; exec %(keel)s \"$@\" ;;\n"
                "  'landing --base') [ $# -eq 3 ] || bad \"$@\"; %(landing)s ;;\n"
                # autofinish-run asks keel's startup view (stop docs an owner answered may start the finish)
                "  'landing --startup') case \"$3\" in\n"
                "    --base) [ $# -eq 4 ] || bad \"$@\"; %(landing)s ;;\n"
                "    --mark) { [ $# -eq 5 ] && [ \"$4\" = --base ]; } || { [ $# -eq 6 ] && [ \"$4 $5\" = '--dry-run --base' ]; } "
                "|| bad \"$@\"; exec %(keel)s \"$@\" ;;\n"
                "    *) bad \"$@\" ;;\n  esac ;;\n"
                "  'landing --mark') { [ $# -eq 4 ] && [ \"$3\" = --base ]; } || { [ $# -eq 5 ] && [ \"$3 $4\" = '--dry-run --base' ]; } "
                "|| bad \"$@\"; exec %(keel)s \"$@\" ;;\n"
                "  'stand --apply') { [ $# -eq 3 ] && [ -f \"$3\" ]; } || bad \"$@\"\n"
                "    echo \"$3\" >> %(applied)s; printf '\\n> **Applied.** Stood: the recommendation stands\\n' >> \"$3\"\n"
                "    git commit -q -m \"Memo: $3 stood\" -m 'Stood-By: autofinish' -- \"$3\" || exit 1\n"
                "    echo 0 > %(open)s; echo stood > %(verdict)s; exit 0 ;;\n"
                "  'status --json') { [ $# -eq 4 ] && [ \"$3\" = --no-fetch ] && [ -f \"$4\" ]; } || "
                "{ [ $# -eq 3 ] && [ -f \"$3\" ]; } || bad \"$@\"\n%(status)s ;;\n"
                "  *) bad \"$@\" ;;\nesac\n"
                % {"keel": KEEL, "landing": landing or 'exec %s "$@"' % KEEL, "applied": applied_f, "open": open_n, "verdict": verdict_f, "status": status})
    os.chmod(memo, 0o755)


keel_stub()
os.environ["AUTOFINISH_MEMO"] = memo
m._lander = REAL_LANDER
with open(open_n, "w") as f:
    f.write("1")
set_prev(outcome="stopped", gate="G4")
set_last("G4", "⚠ step 4 — 1 open item before this branch can be finished")
r = judge("lander", "stand")
check(r[0], 3, "an unstood G4 stop is refused")
check("docs/design.md (1 open)" in r[1], True, "  naming the open doc (a numbered D-list, as keel reads one)")
with open(open_n, "w") as f:
    f.write("0")
check(judge("lander", "stand"), (0, ""), "a stood one is lifted on the same tip")
with open(verdict_f, "w") as f:
    f.write("taken")
check(judge("lander", "stand")[0], m.DEAD_ROAD_RC, "a doc keel yolo took: never stood (yolo-veto D1), DEAD_ROAD_RC")
with open(verdict_f, "w") as f:
    f.write("too-big")
with open(open_n, "w") as f:
    f.write("1")
check(judge("lander", "stand")[0], m.DEAD_ROAD_RC, "a doc keel never stands (too-big) with items open: DEAD_ROAD_RC")
with open(verdict_f, "w") as f:
    f.write("ask-mode")
check(judge("lander", "stand")[0], m.DEAD_ROAD_RC, "  and one in mode ask (keel's ask-mode): DEAD_ROAD_RC")
with open(verdict_f, "w") as f:
    f.write("blank")
check(judge("lander", "stand")[0], m.DEAD_ROAD_RC, "  and a scaffold with a blank left (keel's blank): DEAD_ROAD_RC")


def blank_lander():
    """bin/autofinish whose G4 reader holds docs/pick.md on a scaffold blank, as `_open_d_items` reads an answered
    scaffold with a blank row, or an unfilled one keel's stand list omits (the finish review of ad-hoc-decisions S2)."""
    af = REAL_LANDER()
    af._open_d_items = lambda wt, main: (["docs/pick.md (a scaffold blank)"], ["docs/pick.md (a scaffold blank)"])
    return af


with open(open_n, "w") as f:
    f.write("0")
with open(verdict_f, "w") as f:
    f.write("answered")
m._lander = blank_lander
r = judge("lander", "stand")
check((r[0], "docs/pick.md holds a scaffold blank" in r[1]), (m.DEAD_ROAD_RC, True),
      "  and a blank autofinish holds where keel reads nothing open (answered, or unlisted): DEAD_ROAD_RC")


def listed_blank_lander():
    """The same hold on a doc keel's stand list names, its items open and its verdict `blank`."""
    af = REAL_LANDER()
    af._open_d_items = lambda wt, main: (["docs/design.md (a scaffold blank)"], ["docs/design.md (a scaffold blank)"])
    return af


with open(open_n, "w") as f:
    f.write("1")
with open(verdict_f, "w") as f:
    f.write("blank")
m._lander = listed_blank_lander
r = judge("lander", "stand")
check((r[0], r[1].count("docs/design.md "), "reads blank with" in r[1]), (m.DEAD_ROAD_RC, 1, False),
      "  a listed scaffold with a blank and an open item is named once, as a blank (the finish review's round 3)")
m._lander = REAL_LANDER
with open(open_n, "w") as f:
    f.write("0")
with open(verdict_f, "w") as f:
    f.write("answered")
note = os.path.join(W, "docs", "design", "reviews", "round1.md")
os.makedirs(os.path.dirname(note), exist_ok=True)
with open(note, "w") as f:
    f.write("**D1:** a finding that quotes the item\n")
git(W, "add", "docs/design/reviews/round1.md")
git(W, "commit", "-q", "-m", "the review notes")
r = judge("lander", "stand")
check(r[0], 3, "  an unmarked Markdown commit since the stop: new work, not the stand road's")
check("more than a stand's answers" in r[1], True, "    saying so")
set_prev(outcome="stopped", gate="G4")   # the note was there at the stop
set_last("G4", "⚠ step 4 — 1 open item before this branch can be finished")
check(judge("lander", "stand"), (0, ""), "  an answered nested doc already present at the stop: judged too")
with open(open_n, "w") as f:
    f.write("1")
check("docs/design/reviews/round1.md (1 open)" in judge("lander", "stand")[1], True,
      "  a nested doc with open items is never skipped")
with open(open_n, "w") as f:
    f.write("0")
stop_tip = head()
with open(os.path.join(W, "docs", "design.md"), "a") as f:
    f.write("\n> **Stood.** the stand's answer\n")
git(W, "commit", "-q", "-am", "keel stand: the answers", "-m", "Stood-By: autofinish")
check(judge("lander", "stand"), (0, ""), "  the stand's commit on a memo doc since the stop: taken")
git(W, "reset", "-q", "--hard", stop_tip)
with open(os.path.join(W, "AGENTS.md"), "a") as f:
    f.write("\n- a rule added after the stop\n")
git(W, "commit", "-q", "-am", "a contract edit")
r = judge("lander", "stand")
check((r[0], "not a keel stand or mark commit" in r[1]), (3, True), "  an unmarked contract edit since the stop: refused")
git(W, "reset", "-q", "--hard", stop_tip)

# Keel sweep_docs stands nested docs, and stand_apply stamps the whole set, including an entry without D-items.
nested = "docs/topic/choices.md"
os.makedirs(os.path.join(W, "docs/topic"), exist_ok=True)
with open(os.path.join(W, nested), "w") as f:
    f.write(open(doc).read())
entry_doc = "docs/topic/entry.md"
with open(os.path.join(W, entry_doc), "w") as f:
    f.write("# The set\n\nStatus: proposed\n")
git(W, "add", nested, entry_doc)
git(W, "commit", "-qm", "the nested design set")
set_prev(outcome="stopped", gate="G4")
set_last("G4", "⚠ step 4 — open items")
nested_tip = head()
with open(os.path.join(W, nested), "a") as f:
    f.write("\n> **Applied.** Stood today: the recommendation stands\n")
with open(os.path.join(W, entry_doc), "w") as f:
    f.write("# The set\n\nStatus: answered\n")
git(W, "commit", "-q", "-am", "Memo: choices stood", "-m", "Stood-By: autofinish")
check(judge("lander", "stand"), (0, ""), "  a nested stand plus a set entry stamp without D-items: taken")
with open(os.path.join(W, nested), "a") as f:
    f.write("\n> **Applied.** A second stand\n")
git(W, "commit", "-q", "-am", "Memo: another stand", "-m", "Stood-By: autofinish")
check(judge("lander", "stand"), (0, ""), "  several consecutive keel stand commits: taken")
git(W, "reset", "-q", "--hard", nested_tip)
with open(os.path.join(W, "f"), "a") as f:
    f.write("\nunjudged work\n")
git(W, "commit", "-q", "-am", "a stand trailer cannot excuse code", "-m", "Stood-By: autofinish")
check(judge("lander", "stand")[0], 3, "  a marked commit that changes code: refused")
git(W, "revert", "--no-edit", "HEAD")
git(W, "commit", "-q", "--allow-empty", "-m", "a later stand", "-m", "Stood-By: autofinish")
check(judge("lander", "stand")[0], 3, "  reverted intervening code is still unjudged: every commit is checked")
git(W, "reset", "-q", "--hard", nested_tip)
with open(os.path.join(W, nested), "a") as f:
    f.write("\nnew work after the stop\n")
git(W, "commit", "-q", "-am", "unmarked doc edit")
check(judge("lander", "stand")[0], 3, "  an unmarked edit even to a standable doc: refused")
git(W, "reset", "-q", "--hard", stop_tip)
set_prev(outcome="stopped", gate="G4")
set_last("G4", "⚠ step 4 — open items")
keel_stub("exit 3")
check(judge("lander", "stand")[0], 3, "  keel status failing (exit 3): a wait, never a dead road (round 1)")
keel_stub("echo 'memo: docs/design.md has no link' >&2; exit 1")
check(judge("lander", "stand")[0], m.DEAD_ROAD_RC, "  keel's own refusal (exit 1, a memo: line): DEAD_ROAD_RC (round 2)")
keel_stub("echo 'Traceback (most recent call last):' >&2; echo 'memo: x' >&2; exit 1")
check(judge("lander", "stand")[0], 3, "  a crash, though its last line says memo: : a wait")
with open(memo, "w") as f:
    f.write("#!/bin/sh\nexit 3\n")
r = judge("lander", "stand")
check((r[0], "keel stand --list did not answer" in r[1]), (3, True), "  keel's stand --list failing: a wait (S6)")
keel_stub()
with open(open_n, "w") as f:
    f.write("0")
keel_stub("printf '{\"verdict\": \"answered\", \"items\": 0, \"unanswered\": 0}\\n'")
r = judge("lander", "stand")
keel_stub()
check(r[0], m.DEAD_ROAD_RC, "  a doc whose D-list keel reads no items in: no stand road (round 3)")
keel_stub('echo \'{"verdict": "overruled", "items": 1, "unanswered": 0, "reason": "D1 stood on A, the box picks B — a redo on B owed (a fix round), then > **Applied.** Built on B."}\'')
r = judge("lander", "stand")
check((r[0], "overruled:" in r[1], "a redo on B owed" in r[1], "Built on B." in r[1]),
      (m.DEAD_ROAD_RC, True, True, True), "  an overrule with no open items is a dead road naming the build's move")
for prefix, reason in (("overruled:", "a redo on B owed (a fix round), then > **Applied.** Built on B."),
                       ("unread answer:", "the owner: type the listed letter alone in the Answer box")):
    keel_stub(landing="echo '%s docs/design.md — D1 %s'; exit 1" % (prefix, reason))
    r = judge("lander", "stand")
    check((r[0], prefix in r[1], reason in r[1]), (m.DEAD_ROAD_RC, True, True),
          "  keel landing's %s is a dead road with its whose-move line, never a wait" % prefix)
keel_stub(landing="echo 'Traceback (most recent call last):' >&2; echo 'KeyError: x' >&2; exit 1")
r = judge("lander", "stand")
check((r[0], "did not answer" in r[1]), (3, True), "  keel landing crashing (exit 1, a traceback): a wait, never the owner's (S6 round 1)")
keel_stub(landing="echo 'memo: steps marked but not committed: a lock' >&2; exit 1")
check(judge("lander", "stand")[0], 3, "  keel landing's own error (exit 1, a memo: line, no step named): a wait")
keel_stub(landing="echo 'must not met: docs/handoff/b.md names docs/c.md S1, done, which names R1 not met — out of time'; "
                  "echo 'refused: 1 must named not met on a done step'; exit 1")
r = judge("lander", "stand")
check((r[0], "a must not met" in r[1]), (m.DEAD_ROAD_RC, True),
      "  keel landing refusing a done step's must cut: the owner's, said as a cut (keel-requirements S6)")
keel_stub(landing="echo 'pending board feedback: docs/d.md: run bin/ask apply in /wt'; exit 1")
r = judge("lander", "stand")
check((r[0], "bin/ask apply" in r[1], "did not answer" in r[1]), (m.DEAD_ROAD_RC, True, False),
      "  board feedback waiting in another worktree: the owner's card that names the intake, never keel failing "
      "nor a wait no road ends (the landing review)")
keel_stub(landing="echo 'pending board feedback: docs/d.md: run bin/ask apply in %s'; exit 1" % W)
r = judge("lander", "stand")
check(("waits for that intake" in r[1], r[0] == m.DEAD_ROAD_RC), (False, False),
      "  board feedback waiting in this worktree: the road goes on, the /finish it starts applies it at G4")
w = []
keel_stub(landing="echo 'would mark: docs/x.md S3'; echo 'pending board feedback: docs/d.md: run bin/ask apply in /wt'; exit 1")
m.open_steps(m._lander(), tree(), would=w)   # the stub stands in for plain landing; --mark runs keel itself
check(w, ["would mark: docs/x.md S3"], "  the mark's lines are kept beside a feedback hold (the landing review)")
keel_stub()
set_last("G1r", "⚠ step 1 — the review found 2 S1s")
check(judge("lander", "stand")[0], 3, "a G1r stop is no stand road's")

GOOD_AM = ("HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'hold') || "
           "contains(github.event.pull_request.labels.*.name, 'lander-hold') }}\n"
           "            | grep -qxE 'hold|lander-hold'; then\n")
BAD_AM = "HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'hold') }}\n"


def set_automerge(text):
    """automerge.yml on main, published to origin as a merge elsewhere would leave it."""
    path = os.path.join(R, ".github", "workflows", "automerge.yml")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    git(R, "add", path)
    git(R, "commit", "-q", "-m", "automerge.yml")
    subprocess.run(["git", "-C", R, "send-pack", os.path.join(T, "origin.git"), "main:refs/heads/main"],
                   capture_output=True, check=True)
    git(R, "update-ref", "refs/remotes/origin/main", "main")


print("lander stand (S6): the G4 road's move before `--road stand` — keel's mark, then keel's stand when due")


def stand(*extra):
    """`autofinish-run lander stand --worktree W` in-process: (rc, stdout + stderr)."""
    try:
        os.remove(os.path.join(tree().state_dir, "owner.json"))
    except OSError:
        pass
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        rc = m.lander_cmd(["stand", "--worktree", W] + list(extra))
    return rc, out.getvalue()


def applied():
    try:
        with open(applied_f) as f:
            return f.read().split()
    except OSError:
        return []


def g4_stop(n_open=1, verdict="due", unstandable="[]"):
    """A G4 stop on HEAD, its doc's items as keel's status would read them, a fresh store and no stand made."""
    clear_store()
    for fn, v in ((open_n, str(n_open)), (verdict_f, verdict), (unstandable_f, unstandable)):
        with open(fn, "w") as f:
            f.write(v)
    if os.path.exists(applied_f):
        os.remove(applied_f)
    set_prev(outcome="stopped", gate="G4")
    set_last("G4", "⚠ step 4 — 1 open item before this branch can be finished")


s6_tip = head()
g4_stop()
m._lander = blank_lander
rc, out = stand("--dry")
m._lander = REAL_LANDER
check(("docs/pick.md holds a scaffold blank: never stood" in out, head(), applied()), (True, s6_tip, []),
      "--dry beside a scaffold blank autofinish holds: names it the owner's, writes nothing")
g4_stop()
rc, out = stand("--dry")
check((rc, "would stand docs/design.md" in out, head(), applied()), (0, True, s6_tip, []),
      "--dry: says it would stand the due doc, writes nothing")
check(judge("lander", "stand")[0], 3, "  the road's start still waits: nothing stood yet")
rc, out = stand()
check(rc, 0, "a standable doc, due: stood (exit 0)")
check(applied(), ["docs/design.md", "docs/design/reviews/round1.md"],
      "  through keel's stand --apply, once on each due doc keel lists (the nested one too)")
check(git(W, "log", "-1", "--format=%(trailers:key=Stood-By,valueonly)").strip(), "autofinish", "  keel's commit on the stop's tip")
check("next: autofinish-run --by lander --road stand" in out, True, "  naming the start it opens")
check(entry().get("relaunches", {}).get("stand", 0), 0, "  the stand spends nothing")
check(judge("lander", "stand"), (0, ""), "  and the road's start is lifted on the stood tip")
check(start("lander", "stand")[0], 0, "  which launches --by lander --road stand")
check(entry().get("relaunches", {}).get("stand"), 1, "  spending the stand road (one per branch)")
with open(m.lander_path()) as f:
    store_keep = f.read()
end_run(gate=sorted(m.REFUSED_GATES)[0], outcome="never-started")
rc, out = stand()
check((rc != m.STUCK_RC, entry().get("relaunches", {}).get("stand")), (True, 0),
      "  a start dispatch refused: lander stand gives its road back, as the start does, never stuck (round 3)")
with open(m.lander_path(), "w") as f:
    f.write(store_keep)
end_run(gate="G4")
set_last("G4", "⚠ step 4 — open items again")
check(stand()[0], m.STUCK_RC, "a second G4 stop after the stand's launch: the road spent, STUCK_RC")
check(judge("lander", "stand")[0], m.STUCK_RC, "  and a second stand launch refused by its cap")
git(W, "reset", "-q", "--hard", s6_tip)
# S5's rule reaches the stand too: a repo whose automerge.yml does not read lander-hold gets no road, so the stand
# marks and stands nothing for a start that would be dead (the fix round's build review, round 3)
set_automerge(BAD_AM)
g4_stop()
rc, out = stand()
check((rc, applied(), head()), (m.DEAD_ROAD_RC, [], s6_tip),
      "automerge.yml without lander-hold: DEAD_ROAD_RC, nothing stood or committed")
set_automerge(GOOD_AM)

# S15: the tick's own stand keeps main's roads. An ended hold is the next road's to take over, a mode's hold is carried
# by the start for the owner's tap, and a hold that is still someone's keeps the stand off.
g4_stop()
set_prev(outcome="stopped", gate="G4", session="s-over", started=iso(300), ended=iso(60))
set_last("G4", "⚠ step 4 — 1 open item before this branch can be finished")   # its own stamp: the clock may have moved a second since g4_stop's
hold_s15 = {"label": "lander-hold", "head": "f" * 40, "reason": "relaunch", "started": True, "session": "s-over", "at": iso(310)}
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=dict(hold_s15)))
check((m.hold_over(tree(), hold_s15), stand()[0], applied()),
      (True, 0, ["docs/design.md", "docs/design/reviews/round1.md"]), "an ended relaunch hold the next road takes over: stood")
git(W, "reset", "-q", "--hard", s6_tip)
g4_stop()
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=dict(hold_s15, reason="round")))
rc, out = stand()
check((rc, "explicit lander hold" in out, applied()), (3, True, []), "a fix round's hold: the stand waits, nothing written")
g4_stop()
set_prev(outcome="stopped", gate="G4", hold="mode ask: the owner lands it")
set_last("G4", "⚠ step 4 — 1 open item before this branch can be finished")   # its own stamp: the clock may have moved a second since g4_stop's
check((stand()[0], applied()), (0, ["docs/design.md", "docs/design/reviews/round1.md"]), "a mode-held G4 stop: the tick still stands it")
check(start("lander", "stand")[0], 0, "  and its start is made")
check((m.read_state(tree()) or {}).get("hold"), "mode ask: the owner lands it", "  carrying the hold for the owner's tap")
git(W, "reset", "-q", "--hard", s6_tip)

g4_stop(verdict="stands-at")
rc, out = stand()
check((rc, "stands at" in out, head(), applied()), (3, True, s6_tip, []), "a doc not yet due (stands-at): a wait, nothing written")
g4_stop(unstandable='[["D1", "unmarked"]]')
rc, out = stand()
check((rc, "docs/design.md: D1 unmarked" in out, applied()), (m.DEAD_ROAD_RC, True, []),
      "an unmarked item (no Reversible mark): stays, the owner's (DEAD_ROAD_RC), nothing stood")
g4_stop(unstandable='[["D1", "Reversible: no"]]')
check(stand()[0], m.DEAD_ROAD_RC, "  a Reversible: no item: the owner's too")
g4_stop(verdict="voided")
check(stand()[0], m.DEAD_ROAD_RC, "  a doc keel voided (the owner touched it): the owner's")
g4_stop()
keel_stub("echo 'memo: docs/design.md has no link: its answer lines are not on origin/x (memo url)' >&2; exit 1")
rc, out = stand()
keel_stub()
check((rc, "has no link" in out, applied()), (m.DEAD_ROAD_RC, True, []), "an unlinked doc (no `due`): stays, the owner's")
g4_stop()
keel_stub("exit 3")
check(stand()[0], 3, "keel status failing: a wait")
keel_stub()
g4_stop()
with redirect_stdout(io.StringIO()):
    m.lander_cmd(["stuck", "--worktree", W])
check(stand()[0], m.STUCK_RC, "a stuck key: STUCK_RC, nothing stood")
g4_stop()
set_prev(outcome="stopped", gate="G4", ended=None)
check(stand()[0], 3, "a run not ended: a wait")
g4_stop()
set_prev(outcome="stopped", gate="G1r")
set_last("G1r", "⚠ step 1 — findings")
check(stand()[0], 3, "a G1r stop: no stand road")
g4_stop()
with open(os.path.join(W, "f"), "a") as f:
    f.write("work after the stop\n")
git(W, "commit", "-q", "-am", "work after the stop")
rc, out = stand()
check((rc, applied()), (3, []), "work since the stop that is no stand or mark: the sweep's, nothing stood")
git(W, "reset", "-q", "--hard", s6_tip)

print("lander stand (S6): a step the build left unmarked — keel landing --mark, on its proof")
os.makedirs(os.path.join(W, "docs", "handoff"), exist_ok=True)
with open(os.path.join(W, "docs", "plan.md"), "w") as f:
    f.write("# Plan\n\n## Action plan\n\n- **S1 — the thing** · session `worker` · after: — · status: not started\n")
with open(os.path.join(W, "docs", "handoff", "2026-11-06-lander.md"), "w") as f:
    f.write("Task: build S1\nSteps: S1 of docs/plan.md\n")
git(W, "add", "docs")
git(W, "commit", "-q", "-m", "Seed: the brief")
with open(os.path.join(W, "built.py"), "w") as f:
    f.write("x = 1\n")
git(W, "add", "built.py")
git(W, "commit", "-q", "-m", "the build")
mark_tip = head()
br_line = os.path.join(T, "br-line")
br_stub = os.path.join(T, "br-stub")
with open(br_stub, "w") as f:
    f.write("#!/bin/sh\n[ \"$1\" = ended ] && [ $# -eq 2 ] && [ -d \"$2\" ] || { echo \"build-review: bad call: $*\" >&2; exit 2; }\n"
            "[ -s %s ] || { echo none; exit 1; }\ncat %s\n" % (br_line, br_line))
os.chmod(br_stub, 0o755)
os.environ["KEEL_BUILD_REVIEW"] = br_stub


def build_end(outcome):
    with open(br_line, "w") as f:
        f.write(json.dumps({"branch": tree().branch, "session": "s-build", "outcome": outcome, "tip": mark_tip, "ended": 1}) + "\n")


g4_stop(n_open=0, verdict="answered")
build_end("cap")
rc, out = stand()
check((rc, "ended cap" in out, head()), (m.DEAD_ROAD_RC, True, mark_tip),
      "a step whose build's durable end is cap: stays, the owner's (DEAD_ROAD_RC), nothing marked")
check(judge("lander", "stand")[0], m.DEAD_ROAD_RC, "  and the road's start says the same")
build_end("clean")
rc, out = stand("--dry")
check((rc, "would mark: docs/plan.md S1" in out, head()), (0, True, mark_tip),
      "--dry with a step the mark would take: carries keel's would mark: line, exit 0, nothing written")
rc, out = stand()
check((rc, "steps marked" in out), (0, True), "a step built and reviewed clean: marked (exit 0)")
check(git(W, "log", "-1", "--format=%(trailers:key=Marked-By,valueonly)").strip(), "keel landing", "  keel's mark commit")
check("status: done" in open(os.path.join(W, "docs", "plan.md")).read(), True, "  the step reads done")
check(judge("lander", "stand"), (0, ""), "  and the road's start is lifted on the marked tip")
NO_ITEMS = "printf '{\"verdict\": \"answered\", \"items\": 0, \"unanswered\": 0}\\n'"
keel_stub(NO_ITEMS)
check(judge("lander", "stand"), (0, ""), "  with no D-list doc keel reads items in too: the lander's mark lifts it")
git(W, "reset", "-q", "--hard", mark_tip)
plan = os.path.join(W, "docs", "plan.md")
with open(plan, "w") as f:
    f.write(open(plan).read().replace("status: not started", "status: done 2026-11-07 x"))
git(W, "commit", "-q", "-am", "the finish's own mark", "-m", "Marked-By: keel landing")
set_prev(outcome="stopped", gate="G4", tip=mark_tip, ended=iso(-5))
set_last("G4", "⚠ step 4 — other open items")
check(judge("lander", "stand")[0], m.DEAD_ROAD_RC,
      "  a mark the stopped finish made itself (before its stop ended), no D-list doc: no lift, the owner's (round 1)")
keel_stub()
git(W, "reset", "-q", "--hard", mark_tip)
git(W, "rm", "-q", "built.py")
git(W, "commit", "-q", "-m", "no code after all")
g4_stop(n_open=0, verdict="answered")
rc, out = stand()
check((rc, "changed nothing outside docs/" in out), (m.DEAD_ROAD_RC, True), "a step whose branch built nothing outside docs/: stays")
del os.environ["KEEL_BUILD_REVIEW"]
git(W, "reset", "-q", "--hard", s6_tip)
clear_store()
with redirect_stderr(io.StringIO()):
    check(m.lander_cmd(["stand"]), 2, "lander stand without --worktree: exit 2")
with redirect_stderr(io.StringIO()):
    check(m.lander_cmd(["show", "--dry"]), 2, "--dry with another verb: exit 2")
m._lander = lambda: FakeAf()

print("a died held lander run: the sweep's retry stays held, a person's typed --merge does not (round 3)")
clear_store()
set_prev(by="lander", outcome="died", gate=None, hold="the held slice holds it", hold_from="s-lander", tip=head())
start("typed", merge=True)
check((state().get("hold"), state().get("merge")), (None, True), "a person's typed --merge keeps its merge, unheld")
set_prev(by="lander", outcome="died", gate=None, hold="the held slice holds it", hold_from="s-lander", tip=head())
start("sweep")
check(state().get("hold"), "the held slice holds it", "  the sweep's retry carries the died run's hold")
end_run(gate="no-landing")

print("a died lander that committed before dying still requires the owner's tap")
m._lander = lambda: FakeAf("default")
held_tip = head()
git(W, "commit", "-q", "--allow-empty", "-m", "the lander commits before dying")
inherited_hold = "mode ask — nothing lands by itself"
set_prev(by="lander", outcome=m.DIED, gate=None, hold=inherited_hold, hold_from="s-stop", keel_hold=False, land_by=None, tip=held_tip)
CALLS.clear()
check(start("sweep")[0], 0, "  the sweep retries a descendant of the died run's start tip")
check(state().get("hold"), inherited_hold, "  mode default does not erase the inherited ask hold")
check("--hold" in CALLS[-1][2], True, "  its finish prompt still requires the tap")
for retry in (2, 3):
    end_run(outcome=m.DIED, gate=None)
    git(W, "commit", "-q", "--allow-empty", "-m", "sweep retry %d commits before dying" % (retry - 1))
    check(start("sweep")[0], 0, "  sweep retry %d starts after the previous retry moved HEAD and died" % retry)
    check(state().get("by"), "sweep", "  retry %d records its own caller" % retry)
    check(state().get("hold"), inherited_hold, "  retry %d keeps the inherited hold" % retry)
    check(bool(state().get("keel_hold")), False, "  retry %d carries the hold without the keel's no" % retry)
    check("--hold" in CALLS[-1][2], True, "  retry %d still requires the tap in its finish prompt" % retry)
end_run(outcome=m.DIED, gate=None)
check(start("override")[0], 0, "  a bare override retries without giving the owner's tap")
check(state().get("hold"), inherited_hold, "  an override without --merge keeps the hold")
end_run(outcome=m.DIED, gate=None)
os.environ["CLAUDE_UNATTENDED"] = "1"
try:
    check(start("typed")[0], 0, "  an unattended caller can retry with the typed label")
    check(state().get("hold"), inherited_hold, "  the label alone gives no tap: the hold stays")
finally:
    del os.environ["CLAUDE_UNATTENDED"]
end_run(outcome=m.DIED, gate=None)
check(start("typed", merge=True)[0], 0, "  a person's typed --merge can give the tap on that descendant")
check((state().get("hold"), state().get("merge")), (None, True), "  keeping the person's launch unheld")
git(W, "reset", "-q", "--hard", held_tip)
end_run(gate="no-landing")
m._lander = lambda: FakeAf()

print("a refused retry keeps the died run's inherited hold until a person's tap")
clear_store()
m._lander = lambda: FakeAf("default")
real_read_outcome = m.read_outcome
try:
    for gate in sorted(m.REFUSED_GATES):
        set_prev(by="lander", outcome=m.DIED, gate=None, hold=inherited_hold, hold_from="s-stop", keel_hold=False, land_by=None)
        m.read_outcome = lambda *a: ("never-started", None, gate, ["dispatch refused the retry"])
        for retry in (1, 2):
            check(start("sweep", verdict="refused")[0], m.REFUSED_RC,
                  "%s retry %d: dispatch's refusal is reported" % (gate, retry))
            with redirect_stdout(io.StringIO()):
                m.record(tree(), state(), 0, 1, None, [])
            check((state().get("outcome"), state().get("gate"), state().get("hold"), bool(state().get("keel_hold"))),
                  ("never-started", gate, inherited_hold, False), "  the refused record still holds it without keel_hold")
        CALLS.clear()
        check(start("sweep")[0], 0, "  the next sweep retry starts")
        check(state().get("hold"), inherited_hold, "  the inherited hold survives both refused starts")
        check("--hold" in CALLS[-1][2], True, "  its finish prompt still requires the owner's tap")
        end_run(outcome="never-started", gate=gate)
        os.environ["CLAUDE_UNATTENDED"] = "1"
        try:
            check(start("typed")[0], 0, "  an unattended typed retry starts after the refusal")
            check(state().get("hold"), inherited_hold, "  the typed label alone still releases no hold")
        finally:
            del os.environ["CLAUDE_UNATTENDED"]
        end_run(outcome="never-started", gate=gate)
        check(start("typed", merge=True)[0], 0, "  an attended typed merge can release the refused retry's hold")
        check((state().get("hold"), state().get("merge")), (None, True), "  that person's launch stays unheld")
finally:
    m.read_outcome = real_read_outcome

print("a refused or died run's own hold is judged again, never carried: a mode raised since is read (the S1 landing's review)")
clear_store()
own_hold = "mode ask — nothing lands by itself"
real_landing = m.landing
m.landing = lambda t, by, rule: (None, None, None)   # the mode raised since: this start's own judgement holds nothing
try:
    for outcome, gate in ((None, sorted(m.REFUSED_GATES)[0]), (m.DIED, None)):
        set_prev(by="sweep", outcome=outcome or "never-started", gate=gate, hold=own_hold, keel_hold=False)
        CALLS.clear()
        check(start("sweep")[0], 0, "  a sweep retry of a %s sweep run held by its own mode ask" % (outcome or gate))
        check(state().get("hold"), None, "  …is unheld: the hold was that run's own judgement, not a carried one")
        check("--hold" in CALLS[-1][2], False, "  …and its prompt asks no tap")
        end_run(gate="no-landing")
    set_prev(by="sweep", outcome="never-started", gate=sorted(m.REFUSED_GATES)[0], hold=own_hold, keel_hold=False,
             hold_from="s-carried")
    check(start("sweep")[0], 0, "  a refused retry whose hold it carried (hold_from)")
    check((state().get("hold"), state().get("hold_from")), (own_hold, "s-carried"), "  …carries it on, naming whose")
    end_run(gate="no-landing")
finally:
    m.landing = real_landing

print("a carried hold rides past a retry held by its own judgement, a mode raised before the next (round 2)")
real_landing = m.landing
m.landing = lambda t, by, rule: ("mode ask — nothing lands by itself", "ask", None)   # R1 runs under mode ask
try:
    set_prev(by="lander", outcome=m.DIED, gate=None, hold=inherited_hold, hold_from="s-stop", keel_hold=False)
    check(start("sweep", verdict="refused")[0], m.REFUSED_RC, "  R1, the sweep's retry under mode ask: refused by dispatch")
    with redirect_stdout(io.StringIO()):
        m.record(tree(), state(), 0, 1, None, [])
    check((state().get("hold"), state().get("hold_from")), (inherited_hold, "s-stop"),
          "  R1's refused record names the carried hold, though its own landing() held too")
    m.landing = lambda t, by, rule: (None, "default", None)   # the mode raised before R2
    CALLS.clear()
    check(start("sweep")[0], 0, "  R2 starts under mode default")
    check((state().get("hold"), "--hold" in CALLS[-1][2]), (inherited_hold, True), "  …still held for the owner's tap")
    end_run(gate="no-landing")
    # a chain relaunch records whose hold it carries; so does a lander start that carries its stop's
    set_prev(by="sweep", hold="the held slice holds it", hold_from=None, gate="no-landing")
    set_last("no-landing", "API Error: 500 Internal server error")   # a stop a chain relaunch takes
    sess = state()["session"]
    check(start("chain")[0], 0, "  a chain relaunch of a held run")
    check(state().get("hold_from"), sess, "  …records the run whose hold it carries")
    end_run(gate="no-landing")
    # a lander start's own hold (a re-finish of a launched PR gone DIRTY): marked carried, from this run, unless it
    # is the mode's ask, which a later retry judges again
    for own, mode, marked in (("the handed slice holds it", "default", True), ("mode ask — nothing lands by itself", "ask", False)):
        m.landing = lambda t, by, rule, own=own, mode=mode: (own, mode, None)
        clear_store()
        set_prev(outcome="launched", gate=None, base_tip=origin_main())
        pr("dirty")
        check(start("lander", "refinish")[0], 0, "  a lander re-finish held by its own %s judgement starts" % mode)
        check(state().get("hold_from") == state().get("session"), marked,
              "  …%s" % ("its hold marked carried, from this run" if marked else "its mode-ask hold left to be judged again"))
        end_run(gate="no-landing")
finally:
    m.landing = real_landing

print("a retry whose waiter cannot detach also keeps the inherited hold")
set_prev(by="lander", outcome=m.DIED, gate=None, hold=inherited_hold, hold_from="s-stop", keel_hold=False, land_by=None)
real_detach = m.detach


def refuse_detach(*a):
    raise OSError("the retry waiter could not start")


m.detach = refuse_detach
try:
    for retry in (1, 2):
        check(start("sweep")[0], 1, "detach retry %d: nothing started" % retry)
        check((state().get("outcome"), state().get("gate"), state().get("hold")),
              ("never-started", m.REFUSED, inherited_hold), "  give_back preserves the inherited hold")
finally:
    m.detach = real_detach
check(start("sweep")[0], 0, "  the next retry starts once detach works")
check(state().get("hold"), inherited_hold, "  and still requires the owner's tap")
end_run(gate="no-landing")
m._lander = lambda: FakeAf()

print("a stuck key: refused STUCK_RC for every by that is not a person's")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "API Error: 500")
t0 = tree()
m.lander_update(m.lander_key(t0.primary, t0.branch), lambda e: e.update(state="stuck"))
for by in ("lander", "chain", "sweep", "handed", "yolo", "dnd", "brief", "ship"):
    check(judge(by, "login" if by == "lander" else None)[0], m.STUCK_RC, "stuck refuses --by %s" % by)
check(judge("typed")[0], 3, "  a person's typed start meets today's rule, not the stuck key")
# a claim of another host's put (sent) reads no store here: that host's store is the branch's, judged at its put (round 1)
for by in ("sweep", "chain", "brief"):
    why = m.refusal(t0, state(), by, sent=True)
    check(getattr(why, "rc", 3) != m.STUCK_RC, True, "  a claim of another host's --by %s put: this host's stuck key never refuses it" % by)
# …through tree_refusal too, where this host's own last run has not ended (its second leg; round 2)
set_prev(outcome=None, gate=None, ended=None)
for by in ("sweep", "handed", "brief"):
    why = m.tree_refusal(t0, state(), by, True)
    check(getattr(why, "rc", 3) != m.STUCK_RC, True, "  tree_refusal of a claimed --by %s put: never this host's stuck key" % by)
check(getattr(m.tree_refusal(t0, state(), "sweep", False), "rc", 3), m.STUCK_RC, "  while this host's own sweep start still meets it")
# a claim this host put, refused by its stuck key: final (failed) only for a lander's road; another launch hands
# its tip back (refused), so a later `lander reset` lets the sweep put it again (the S1 landing's review)
check(m.claim_final(m.STUCK_RC, False, "lander", "stuck"), True, "  a claimed lander start of this host's put, stuck: its tip held (failed)")
check(m.claim_final(m.DEAD_ROAD_RC, False, "lander", "dead"), True, "  …a dead road too")
for by in ("sweep", "handed", "ship", "yolo"):
    check(m.claim_final(m.STUCK_RC, False, by, "stuck"), False, "  a claimed --by %s start, stuck: handed back (refused), never failed" % by)
check(m.claim_final(m.STUCK_RC, True, "lander", "stuck"), False, "  a claim of another host's lander put: never final here")
set_prev(outcome="stopped", gate="no-landing")


def wake(code, worktree=W):
    """`lander wake` (park-prevention S4): (rc, its line)."""
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        rc = m.lander_cmd(["wake", "--worktree", worktree, "--code", code])
    return rc, out.getvalue().strip()


print("park-prevention S4: a refusal a claimed finish hands back names its code; `lander wake` reads the cause")
why = m.refusal(tree(), state(), "sweep")
check((getattr(why, "rc", 3), m.handback_code(why)), (m.STUCK_RC, "stuck-key"), "a stuck key's refusal names stuck-key")
rargs = argparse.Namespace(by="sweep", road=None, rule="C", dry=True, sent=False)
m.refuse(tree(), rargs, why)
check((getattr(rargs.refused_why, "handback", None), m.handback_code(rargs.refused_why)), ("stuck-key", "stuck-key"),
      "  refuse()'s one-line copy keeps it, for queued_main")
check(m.handback_code(m.Refusal("x", for_tip=True)), "tip-held", "  a refusal no wait fixes on this tip: tip-held")
check((m.handback_code(m.Refusal("x")), m.handback_code("plain words"), m.handback_code(m.Refusal("x", handback="odd"))),
      (None, None, None), "  this host's own state, a plain text or a code off the list: none (start-refused, as today)")
check(wake("stuck-key")[0], 3, "lander wake while the key is stuck: exit 3, holds")
os.environ["CLAUDE_UNATTENDED"] = "1"
check(judge("typed")[0], m.STUCK_RC, "  a --by typed start under CLAUDE_UNATTENDED is no person: STUCK_RC")
check(judge("override")[0], m.STUCK_RC, "  nor a bare override under it")
args = argparse.Namespace(by="typed", road=None, merge=False)
m.lander_after_start(tree(), args, state())
check(entry().get("state"), "stuck", "  and such a start resets nothing")
del os.environ["CLAUDE_UNATTENDED"]

print("the resets: a person's start, `lander reset`; the hold kept")
m.lander_update(m.lander_key(t0.primary, t0.branch), lambda e: e.update(
    refinishes=2, hold={"label": "lander-hold", "head": "abc", "reason": "refinish", "started": True}))
m.lander_after_start(tree(), argparse.Namespace(by="override", road=None, merge=False), state())
check((entry().get("state"), entry().get("refinishes")), ("stuck", 2), "an override start (an unnamed caller) resets nothing")
m.lander_after_start(tree(), argparse.Namespace(by="typed", road=None, merge=False), state())
check((entry().get("state"), entry().get("refinishes")), (None, 0), "a typed start resets the counts and the state")
check(wake("stuck-key"), (0, "woken: %s is no longer stuck in %s" % (tree().branch, m.lander_path())),
      "  so lander wake proves a stuck-key park's cause gone (park-prevention S4)")
check((entry().get("hold") or {}).get("head"), "abc", "  keeping the hold until lift")
for verb in ("lift", "reset"):
    r = subprocess.run([os.path.join(B, "autofinish-run"), "lander", verb, "--worktree", W], capture_output=True,
                       text=True, env=dict(os.environ, CLAUDE_UNATTENDED="1"))
    check(r.returncode, 2, "  `lander %s` under CLAUDE_UNATTENDED refused (exit 2): %s" % (verb, r.stderr.strip()))
check((entry().get("hold") or {}).get("head"), "abc", "  the hold still there after both")
m.lander_update(m.lander_key(t0.primary, t0.branch), lambda e: e.update(state="stuck", refinishes=1))
m.lander_after_start(tree(), argparse.Namespace(by="override", road=None, merge=True), state())
check(entry().get("state"), None, "a person's --merge start resets too")

print("the mode flag, the hold and the ladder")
m._lander = lambda: FakeAf("dnd")
clear_store()
set_prev(outcome="stopped", gate="no-landing", by="dnd")
set_last("no-landing", "Not logged in")
CALLS.clear()
check(start("lander", "login")[0], 0, "a lander start of a dnd run")
check(state().get("land_by"), "dnd", "  records land_by dnd")
check("--dnd" in CALLS[-1][2], True, "  and its prompt keeps --dnd: %s" % CALLS[-1][2])
end_run(gate="no-landing")
clear_store()
set_last("no-landing", "Not logged in")
CALLS.clear()
start("lander", "login")
check((state().get("by"), state().get("land_by")), ("lander", "dnd"), "a second lander start keeps land_by from the lander run")
check("--dnd" in CALLS[-1][2], True, "  and --dnd in its prompt")
end_run(gate="no-landing")
clear_store()
set_prev(outcome="stopped", gate="no-landing", by="dnd", hold="the held slice: a public publish")
set_last("no-landing", "Not logged in")
CALLS.clear()
start("lander", "login")
check(state().get("hold"), "the held slice: a public publish", "a held dnd relaunch is held again, the hold verbatim")
check("--hold" in CALLS[-1][2], True, "  its prompt says --hold")
m._lander = lambda: FakeAf()
t1 = tree()
check(m.landing(t1, "lander", "C")[0], None, "an unheld lander relaunch lands though the held slice would hold it (D1-C)")
check(m.landing(t1, "dnd", "C")[0] is not None, True, "  where a dnd launch is held by it")
m._lander = lambda: FakeAf("ask")
check(m.landing(t1, "lander", "C")[0], "mode ask — nothing lands by itself", "a lander start under mode ask is held")
m._lander = lambda: FakeAf(unread=True)
check((m.landing(t1, "lander", "C")[0] or "").startswith("the mode is unreadable"), True,
      "a lander start whose mode cannot be read is held")
m._lander = lambda: None
check(m.landing(t1, "lander", "C")[0], "the lander's judge did not load (bin/autofinish)", "  and one whose ladder did not load")
m._lander = lambda: FakeAf("dnd")
end_run(gate="no-landing")
clear_store()
set_prev(outcome="stopped", gate="no-landing", by="dnd")
set_last("no-landing", "Not logged in")
CALLS.clear()
start("lander", "login")
check((state().get("land_by"), "--dnd" in CALLS[-1][2]), ("dnd", True), "the mode still dnd: --dnd carried")
m._lander = lambda: FakeAf("default")
end_run(gate="no-landing")
clear_store()
set_prev(outcome="stopped", gate="no-landing", by="dnd")
set_last("no-landing", "Not logged in")
CALLS.clear()
start("lander", "login")
check((state().get("land_by"), "--dnd" in CALLS[-1][2]), (None, False),
      "the mode lowered to default since: no --dnd (a chain relaunch's held_slice would hold it)")
m._lander = lambda: FakeAf()
why = m.ladder_stay(t1, argparse.Namespace(rule="C"), "lander")
check(why is not None, True, "ladder_stay pins a lander finish to this host (finish-as-task's pin, as handed)")
check("lander.json" in (why or ""), True, "  for the lander's own reason, its caps in this host's store: %s" % why)

print("a lander run's chain relaunch stays a lander run")
m._lander = lambda: FakeAf("dnd")
clear_store()
end_run(gate="no-landing")
st = state()
st.update(by="lander", land_by="dnd", hold=None)
m.write_state(tree(), st)
set_last("no-landing", "API Error: 500 Internal server error")
CALLS.clear()
check(start("chain")[0], 0, "the chain relaunch starts")
check((state().get("by"), state().get("land_by")), ("lander", "dnd"), "  recorded lander, land_by carried")
check("--dnd" in CALLS[-1][2], True, "  --dnd in its prompt")
check(entry().get("starts", 0), 0, "  and it spends no road (the chain's cap is CHAIN_RELAUNCHES)")
check(state().get("hold"), "a held path (.claude/workflow.json; the autofinish_exclude list)",
      "  judged by held_slice as a dnd launch, held as a chain of a plain dnd run is (round 1)")
check("--hold" in CALLS[-1][2], True, "  --hold in its prompt")
end_run(gate="no-landing")
st = state()
st.update(by="lander", land_by="dnd", hold=None)
m.write_state(tree(), st)
set_last("no-landing", "API Error: 500 Internal server error")
m._lander = lambda: FakeAf("default")
CALLS.clear()
os.remove(os.path.join(tree().state_dir, m.CHAIN))
check(start("chain")[0], 0, "a chain relaunch of a lander run after the mode was lowered to default")
check((state().get("by"), state().get("land_by"), "--dnd" in CALLS[-1][2]), ("lander", None, False),
      "  drops the flag: no --dnd (review 2)")
print("a chain relaunch of a plain chain record carries no flag (the /finish review, 2026-11-03)")
m._lander = lambda: FakeAf("dnd")
end_run(gate="no-landing")
st = state()
st.update(by="chain", land_by="dnd", hold=None)
m.write_state(tree(), st)
set_last("no-landing", "API Error: 500 Internal server error")
CALLS.clear()
try:
    os.remove(os.path.join(tree().state_dir, m.CHAIN))
except OSError:
    pass
rc, err = start("chain")
check(rc, 0, "a chain relaunch of a `chain` record holding a land_by starts: %s" % err.strip()[-200:])
check((state().get("by"), state().get("land_by"), "--dnd" in (CALLS[-1][2] if CALLS else "")), ("chain", None, False),
      "  recorded chain, no land_by, no --dnd: landing() judges `chain` by no slice")
m._lander = lambda: FakeAf()

print("a refused record of another start: no kept stop is judged for it")
clear_store()
advance_main("main moves for the stale-stop case")
set_prev(outcome="launched", gate=None, base_tip=origin_main())
advance_main("and moves on")
pr("dirty")
check(start("lander", "refinish")[0], 0, "a re-finish starts, keeping the stop it passed on")
end_run(gate="G1r", outcome="stopped")
git(W, "commit", "-q", "--allow-empty", "-m", "the fix round's commit")
set_prev(by="sweep", outcome="never-started", gate="refused", base_tip=None, account="acct-new", tip=head())
advance_main("main moves again under it")
pr("dirty")
r = judge("lander", "refinish")
check(r[0], 3, "a sweep dispatch refused after a G1r stop: the refinish road never judges the older kept stop")
check("not kept here" in r[1], True, "  a wait, saying the stop before it is not kept")
clear_store()
set_prev(outcome="stopped", gate="no-landing", account="acct-new", by="sweep")
set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
set_prev(by="sweep", outcome="never-started", gate="refused", base_tip=None, account="acct-new")
check(judge("lander", "limit")[0], 3, "  nor does the limit road read the refused pick's login (exit 3, never DEAD)")

print("an unconfirmed start that dispatch refused after all gives its road back once")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
check(start("lander", "login", verdict="unconfirmed")[0], 0, "an unconfirmed login relaunch")
check(entry().get("relaunches", {}).get("login"), 1, "  spends the road")
end_run(outcome="never-started", gate="refused")
check(judge("lander", "login"), (0, ""), "its refused record: the road given back and the kept stop judged")
check((entry().get("relaunches", {}).get("login"), "spent" in entry()), (0, False), "  refunded once, the spend forgotten")
check(judge("lander", "login"), (0, ""), "  a second judgement refunds nothing more")
check(entry().get("relaunches", {}).get("login"), 0, "  still 0")

print("an unconfirmed start dispatch refused is given back where its record is written, before another start replaces it")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
check(start("lander", "login", verdict="unconfirmed")[0], 0, "an unconfirmed login relaunch spends the road")
real_read_outcome = m.read_outcome
m.read_outcome = lambda t, sid, log_from: ("never-started", None, "refused", ["FAILED: no room on this host"])
with redirect_stdout(io.StringIO()):
    m.record(tree(), dict(state()), 0, 5, None, [])
m.read_outcome = real_read_outcome
check((entry().get("relaunches", {}).get("login"), "spent" in entry()), (0, False), "  record() gave it back")
set_prev(outcome="stopped", gate="no-landing", by="sweep")   # the sweep's run replaced the refused record, and stopped
set_last("no-landing", "Not logged in")
check(judge("lander", "login"), (0, ""), "  the next login road is open, not STUCK")

print("a reset keeps the kept stop; --dry writes no refund")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
start("lander", "login", verdict="unconfirmed")
subprocess.run([os.path.join(B, "autofinish-run"), "lander", "reset", "--worktree", W], capture_output=True, check=True)
end_run(outcome="never-started", gate="refused")
check(judge("lander", "login"), (0, ""), "a lander start refused after a reset still judges its kept stop")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
start("lander", "login", verdict="unconfirmed")
end_run(outcome="never-started", gate="refused")
t2 = tree()
check(m.refusal(t2, m.read_state(t2), "lander", road="login", dry=True), None, "a dry judgement reads the refund owed")
check(entry().get("relaunches", {}).get("login"), 1, "  and writes nothing")

print("a lander start's refusals made outside refusal() are logged once an hour per text too")
m.account_pick = no_account
n0 = day_log().count("cooling down")
for _ in range(3):
    start("lander", "login")
check(day_log().count("cooling down") - n0, 1, "three no-account refusals: one line")
m.account_pick = real_pick

print("round 4: a lander start that never replied, a failed state write, another start's refund")
clear_store()
advance_main("main moves for the never-replied case")
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
check(start("lander", "refinish")[0], 0, "a re-finish starts")
end_run(outcome="never-started", gate="never-started")
check(judge("lander", "refinish"), (0, ""), "  its session never replied: the road re-judges the stop it passed on")
check(start("lander", "refinish")[0], 0, "  the second re-finish starts")
end_run(outcome="never-started", gate="never-started")
check(judge("lander", "refinish")[0], m.STUCK_RC, "  and the cap of 2 bounds it: STUCK_RC, raised")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
start("lander", "login", verdict="refused")
with redirect_stdout(io.StringIO()):
    real_read_outcome = m.read_outcome
    m.read_outcome = lambda t, sid, log_from: ("never-started", None, "refused", ["FAILED: no room"])
    m.record(tree(), dict(state()), 0, 5, None, [])
    m.read_outcome = real_read_outcome
a_sid = state().get("session")
check(entry().get("stop_for"), a_sid, "A, refused: the kept stop is A's")
real_write_state = m.write_state


def full_disk(t, st):
    raise OSError(28, "No space left on device")


m.write_state = full_disk
try:
    start("lander", "login")
except OSError:
    pass
m.write_state = real_write_state
check((entry().get("stop_for"), entry().get("relaunches", {}).get("login"), "spent" in entry()), (a_sid, 0, False),
      "B's state write failed: its spend and stop_for given back")
check(judge("lander", "login"), (0, ""), "  A's refused record still judges the kept stop")
t3 = tree()
m.lander_update(m.lander_key(t3.primary, t3.branch), lambda e: e.update(spent={"session": "B-later", "road": "login"},
                                                                         relaunches={"login": 1}))
m.lander_spend(t3, argparse.Namespace(road="login"), -1, "A-earlier")
check(entry().get("relaunches", {}).get("login"), 1, "a late refund of A never gives back B's spend")
m.lander_update(m.lander_key(t3.primary, t3.branch), lambda e: e.update(relaunches={"login": m.ROAD_CAPS["login"]}))
got = m.lander_spend(t3, argparse.Namespace(road="login"), 1, "C-racing")
check((isinstance(got, m.Refusal), getattr(got, "rc", None), entry().get("relaunches", {}).get("login")),
      (True, m.STUCK_RC, m.ROAD_CAPS["login"]),
      "a spend past the cap under the lock refuses as stuck and spends nothing (a stale start lock's race)")
clear_store()
set_prev(outcome="stopped", gate="G11")
set_last("no-landing", "Not logged in")
check(judge("lander", "login")[0], 3, "a G11 stop whose last line is an older login failure: no login road")
print("E12's standing yes never carries a lander's --yolo where the branch has no mode (round 3: the tick is no person)")
real_merge_auto = m.merge_auto
for label, env, auto in (("a caller with no marker (the tick's launchd job)", {}, True),
                         ("an unattended caller", {"CLAUDE_UNATTENDED": "1"}, True),
                         ("a repo that is not merge: auto", {}, False)):
    clear_store()
    set_prev(outcome="stopped", gate="no-landing", by="yolo", eff_mode="yolo")
    set_last("no-landing", "Not logged in")
    m.merge_auto = lambda t, auto=auto: auto
    os.environ.update(env)
    CALLS.clear()
    start("lander", "login")
    for k in env:
        del os.environ[k]
    check((state().get("land_by"), "--yolo" in CALLS[-1][2]), (None, False), "  %s: the flag stays behind" % label)
    end_run(gate="no-landing")
m.merge_auto = real_merge_auto

print("round 5: the flag over two hops (the mode still yolo), a reset after a start that never replied, a peer's stop, a torn entry")
m._lander = lambda: FakeAf("yolo")
clear_store()
set_prev(outcome="stopped", gate="no-landing", by="yolo", eff_mode="yolo")
set_last("no-landing", "Not logged in")
start("lander", "login")
check(state().get("eff_mode"), "yolo", "a lander hop that keeps --yolo records the mode it stands for")
end_run(gate="no-landing")
set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
st = state()
st.update(started=iso(3600), account="acct-pro")   # the login the hop ran on, whose window it waits for
m.write_state(tree(), st)
with open(ex, "w") as f:
    f.write(json.dumps({"at": time.time() - 600, "window": "five_hour", "resets_at": time.time() - 60}) + "\n")
CALLS.clear()
check(start("lander", "limit")[0], 0, "  the second hop (a limit relaunch of the lander run) starts")
check((state().get("land_by"), "--yolo" in CALLS[-1][2]), ("yolo", True), "  and keeps --yolo")
m._lander = lambda: FakeAf()
clear_store()
stop = set_prev(outcome="stopped", gate="no-landing", by="sweep")
with open(os.path.join(tree().common, "claude", "autofinished"), "a") as f:
    f.write("%s stopped %s no-landing Not logged in\n" % (stop["ended"], tree().branch))
start("lander", "login")
end_run(outcome="never-started", gate="never-started", ended=iso())
with open(os.path.join(tree().common, "claude", "autofinished"), "a") as f:
    f.write("%s never-started %s the screen's last line\n" % (state()["ended"], tree().branch))
check(judge("lander", "login")[0], m.STUCK_RC, "a login start that never replied: the cap of 1 answers")
subprocess.run([os.path.join(B, "autofinish-run"), "lander", "reset", "--worktree", W], capture_output=True, check=True)
check(judge("lander", "login"), (0, ""), "  after a reset, the road reads the kept stop's own autofinished line: open")
clear_store()
set_prev(outcome="stopped", gate="no-landing", host="some-peer")
set_last("no-landing", "Not logged in")
r = judge("lander", "login")
check((r[0], "that host's tick" in r[1]), (3, True), "a stop that ran on another host (a finish it claimed) is that host's to road")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
t4 = tree()
with open(m.lander_path(), "w") as f:
    json.dump({m.lander_key(t4.primary, t4.branch): ["stuck"]}, f)
check(judge("lander", "login")[0], 3, "an entry that is not an object: a lander start refused")
check(judge("sweep")[0], 3, "  and a sweep too (a narrowing that cannot be read narrows)")
check(start("sweep")[0], 3, "  a sweep's start refused, its refusal counted nowhere")
check(start("sweep")[0], 3, "  and the next one too: the refusal's own write never replaced the entry")
check(store().get(m.lander_key(t4.primary, t4.branch)), ["stuck"], "  the entry left as it was")
subprocess.run([os.path.join(B, "autofinish-run"), "lander", "reset", "--worktree", W], capture_output=True, check=True)
check(isinstance(store().get(m.lander_key(t4.primary, t4.branch)), dict), True, "  a reset writes a fresh entry over it")
clear_store()

print("a store that does not write refuses the start")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
lock = str(m.lander_path()) + ".lock"
open(lock, "a").close()
os.chmod(lock, 0o444)
if os.access(lock, os.W_OK):
    print("  --   skipped: this user writes a 0444 file (root)")
else:
    ended = []
    m.end_warm = lambda t, args, cap=None: ended.append(t.branch)
    rc, err = start("lander", "login")
    m.end_warm = lambda t, args, cap=None: None
    check(rc, 3, "the spend cannot be written: refused (exit 3)")
    check("does not write" in err, True, "  saying so")
    check(ended, [], "  before any warm run was ended for it (round 1)")
os.chmod(lock, 0o644)

print("each refusal text a lander start meets is logged; a repeat only after an hour")
clear_store()
set_last("G4", "⚠ step 4 — open items")
n0 = day_log().count("refused tip=")
start("lander", "login")
start("lander", "stand")
start("lander", "login")
check(day_log().count("refused tip=") - n0, 2, "two texts, three refusals: two lines")
m._lander = lambda: FakeAf()

print("the road's own waits are logged once an hour, uncounted")
clear_store()
end_run(gate="no-landing")
set_last("G4", "⚠ step 4 — open items")
n0 = day_log().count("road=login")
start("lander", "login")
start("lander", "login")
check(day_log().count("road=login") - n0, 1, "two waits on the login road: one log line")
check(entry().get("refusals"), None, "  and no same-tip refusal counted")

print("the sweep's retry of a died lander run keeps its mode flag")
st = state()
st.update(by="lander", land_by="yolo", outcome="died", gate=None)
m.write_state(tree(), st)
check(REAL_LANDER().runner_by(W, "A"), "yolo", "runner_by reads land_by")

print("a same-tip refusal goes to lander.json, never autofinish.json, and is logged once an hour")
clear_store()
set_prev(outcome="stopped", gate="G4")
before = open(os.path.join(tree().state_dir, "autofinish.json")).read()
n0 = day_log().count("— its run on this tip")
check(start("sweep")[0], 3, "a sweep on the same tip: refused")
check(start("sweep")[0], 3, "  twice")
r = entry().get("refusals") or {}
check((r.get("tip"), r.get("n"), r.get("by")), (head(), 2, "sweep"), "  counted per tip in lander.json, naming the caller")
check(open(os.path.join(tree().state_dir, "autofinish.json")).read(), before, "  autofinish.json untouched")
check(day_log().count("— its run on this tip") - n0, 1, "  logged once in the hour")
start("typed")
start("typed")
check(day_log().count("— its run on this tip") - n0, 3, "  a person's typed refusal is logged every time")
check((entry().get("refusals") or {}).get("n"), 4, "  and counted")

print("automerge: the PR's request at the run's end")
pr("clean", auto_merge={"merge_method": "rebase", "enabled_by": {"login": "the-bot"}})
check(m.automerge_at_end(tree()), {"merge_method": "rebase", "enabled_by": "the-bot"}, "read from the open PR")
m.read_outcome = lambda t, sid, log_from: ("stopped", 7, "no-landing", ["DONE — waiting for automerge"])
m.comment = lambda *a: (7, "")
m.rotation_row = lambda *a: None
st = set_prev(ended=None, outcome=None, gate=None)
with redirect_stdout(io.StringIO()):
    m.record(tree(), dict(st), 0, 0, None, [])
check(state().get("automerge"), {"merge_method": "rebase", "enabled_by": "the-bot"}, "record() writes it at the end")
pr("clean")
st = set_prev(ended=None, outcome=None, gate=None)
with redirect_stdout(io.StringIO()):
    m.record(tree(), dict(st), 0, 0, None, [])
check("automerge" in state(), False, "  and none when the PR has no request")

print("an unreadable store: no road starts, the plain rule is untouched")
with open(m.lander_path(), "w") as f:
    f.write("{torn")
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
r = judge("lander", "login")
check(r[0], 3, "a lander start is refused while lander.json does not read")
check("does not read" in r[1], True, "  saying so")
git(W, "commit", "-q", "--allow-empty", "-m", "a new tip")
check(judge("sweep")[0], 3, "  a sweep is refused too: a stuck key it might hold narrows (AGENTS.md's trap)")
check(judge("typed"), (0, ""), "  a person's typed start on a new tip still starts")
clear_store()

print("the landing review of 2026-11-02 (the merge of main)")
m._lander = lambda: FakeAf()
clear_store()
check(m.STUCK_RC != m.ORIGIN_RC, True, "STUCK_RC is not the origin gate's ORIGIN_RC (cold_prompt blocks on that)")
check(m.judged_stop.__code__.co_varnames[:2], ("t", "args"), "judged_stop is main's origin-gate rule; the road's is road_stop")
advance_main("main moves for the tree_refusal case")
set_prev(outcome="launched", gate=None)
pr("dirty")
t3 = tree()
check(bool(m.tree_refusal(t3, state(), "sweep")), True, "tree_refusal refuses a sweep on a launched tip (main's rule)")
check(m.tree_refusal(t3, state(), "lander", road="refinish"), None,
      "  and judges a lander start whole: the refinish road lifts a launched run's same-tip refusal")
set_prev(outcome="launched", gate=None)
check(start("lander", "refinish")[0], 0, "  so a lander re-finish of a launched run starts through start()")
end_run(gate="no-landing")
clear_store()
FAKE = FakeAf(handed="the launcher's own gate (a binary: x.png)")
m._lander = lambda: FAKE
t4 = tree()
t4.stop = {}
check(m.landing(t4, "lander", "C")[0], "the launcher's own gate (a binary: x.png)",
      "a lander start is judged by handed_held: a binary holds it")
check(FAKE.asked, ["handed_held"], "  asked of handed_held")
check(m.landing(t4, "lander", "M")[0], "a held path (.claude/workflow.json; the autofinish_exclude list)",
      "a rule-M lander start is a mode launch, judged by held_slice")
m._lander = lambda: FakeAf("dnd")
t4.stop = {"by": "dnd"}
check(m.landing(t4, "lander", "C")[0], "a held path (.claude/workflow.json; the autofinish_exclude list)",
      "a lander start carrying the stop's --dnd (the mode still dnd) is that mode's launch: held_slice")
FAKE = FakeAf("dnd", handed="the launcher's own gate (a binary: x.png)")
m._lander = lambda: FAKE
t4.flag_word = (None,)
check(m.landing(t4, "lander", "C"), ("the launcher's own gate (a binary: x.png)", "dnd", None),
      "a claimed lander start whose put judged no flag: judged by handed_held though the mode is dnd now (round 1)")
t4.flag_word = ("dnd",)
check(m.landing(t4, "lander", "C")[0], "a held path (.claude/workflow.json; the autofinish_exclude list)",
      "  one whose put judged the same --dnd: that mode's launch, as before")
t4.flag_word = None
m._lander = lambda: FakeAf()

print("no road starts on work the stop never saw")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
check(judge("lander", "login"), (0, ""), "a login stop on its own tip: taken")
stop_tip = head()
git(W, "commit", "-q", "--allow-empty", "-m", "work after the stop")
r = judge("lander", "login")
check(r[0], 3, "  a commit since: refused (the sweep judges the new tip)")
check("past the stop's tip" in r[1], True, "  saying so")
git(W, "reset", "-q", "--hard", stop_tip)

print("a road reads its own stop's autofinished line only")
clear_store()
set_last("no-landing", "Not logged in", ts="2001-01-01T00:00:00+00:00")   # an older run's line
set_prev(outcome="stopped", gate="no-landing", ended=iso(7777))   # a stamp no other case's line holds
r = judge("lander", "login")
check(r[0], 3, "an older run's login text is no road for this stop")
set_last("no-landing", "Not logged in")
check(judge("lander", "login"), (0, ""), "  its own line is")

print("a chain relaunch of a lander run that never started: the road judges the kept stop")
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
check(start("lander", "login", verdict="unconfirmed")[0], 0, "a lander login start")
kept = entry().get("stop") or {}
st = state()
st.update(session=str(uuid.uuid4()), ended=iso(), outcome="never-started", gate="no-landing", by="lander")
m.write_state(tree(), st)   # the chain's relaunch of it, under its own session, never started
check(m.road_stop(state(), entry()).get("session"), kept.get("session"),
      "  its never-started chain relaunch is judged as the kept stop, not as a stop of its own")
check(judge("lander", "login")[0], m.STUCK_RC, "  so the login road's spent cap answers, never a wedge")

print("a store key in a shape no writer makes refuses as an unreadable store")
t5 = tree()
key = m.lander_key(t5.primary, t5.branch)
for bad, label in (({"relaunches": [1]}, "a relaunches list"), ({"state": "Stuck"}, "a state no writer writes"),
                   ({"refinishes": "2"}, "a counter that is text"), ({"relaunches": {"login": "x"}}, "a relaunch that is text")):
    clear_store()
    with open(m.lander_path(), "w") as f:
        json.dump({key: dict(m.fresh_entry(), **bad)}, f)
    r = judge("lander", "login")
    check((r[0], "does not read" in r[1]), (3, True), "%s: no road starts, saying the store does not read" % label)
    check(judge("sweep")[0], 3, "  nor a sweep")
    rc = subprocess.run([os.path.join(B, "autofinish-run"), "lander", "spend", "reruns", "--worktree", W],
                        capture_output=True).returncode
    check(rc, 3, "  `lander spend` refuses it (exit 3, never a crash)")
clear_store()
with open(m.lander_path(), "w") as f:
    json.dump({key: dict(m.fresh_entry(), relaunches=[1], hold={"head": "abc"})}, f)
subprocess.run([os.path.join(B, "autofinish-run"), "lander", "reset", "--worktree", W], capture_output=True, check=True)
check((entry().get("relaunches"), (entry().get("hold") or {}).get("head")), (m.fresh_entry()["relaunches"], "abc"),
      "a reset writes over it, the hold kept")
clear_store()

print("a null branch entry is unreadable, even when HEAD moved past the last stop")
set_prev(outcome="stopped", gate="no-landing")
null_prev = state()
null_tip = head()
git(W, "commit", "-q", "--allow-empty", "-m", "work past a stop with a null lander entry")
t_null = tree()
null_key = m.lander_key(t_null.primary, t_null.branch)
check(m.lander_entry(t_null), {}, "an absent branch entry still reads as empty")
with open(m.lander_path(), "w") as f:
    json.dump({null_key: None}, f)
os.environ["CLAUDE_UNATTENDED"] = "1"
try:
    for gate in (m.tree_refusal, m.refusal):
        for by in ("sweep", "chain", "lander", "handed", "yolo", "dnd", "brief", "ship", "typed", "override"):
            why = gate(t_null, null_prev, by)
            check((getattr(why, "rc", None), "is not an object" in str(why)), (3, True),
                  "%s --by %s: a null entry refuses before any start or tree move" % (gate.__name__, by))
finally:
    del os.environ["CLAUDE_UNATTENDED"]
for gate in (m.tree_refusal, m.refusal):
    check(gate(t_null, null_prev, "typed"), None, "%s: a person's start still passes" % gate.__name__)
    check(gate(t_null, null_prev, "sweep", sent=True), None,
          "%s: another host's claimed put still reads only its own store" % gate.__name__)
check(store(), {null_key: None}, "the malformed entry is kept for an explicit reset")
clear_store()
git(W, "reset", "-q", "--hard", null_tip)

print("round 1 of the build review")
m._lander = lambda: FakeAf()
clear_store()
set_prev(outcome="launched", gate=None, pushed=head())
advance_main("main moves for the kept-pushed case")
pr("dirty")
check(start("lander", "refinish", verdict="unconfirmed")[0], 0, "a lander re-finish start, never replied")
check(entry().get("stop", {}).get("pushed"), head(), "  the kept stop keeps the tip its run pushed")
end_run(outcome="never-started", gate="no-landing", by="lander")
git(W, "commit", "-q", "--allow-empty", "-m", "a hand push after the stop")
pr("dirty")
r = judge("lander", "refinish")
check((r[0], "its last run pushed" in r[1]), (3, True), "  the next re-finish on a HEAD past it: refused")
git(W, "reset", "-q", "--hard", "HEAD~1")
pr("dirty")
check(judge("lander", "refinish"), (0, ""), "  on that tip: the kept stop's road, not a wedge (fix 9 through refinish)")

FAKE = FakeAf(None)
m._lander = lambda: FAKE
t6 = tree()
t6.stop = {"by": "yolo", "eff_mode": "yolo"}
m.merge_auto = lambda t: True
check(m.landing(t6, "lander", "C")[0], None,
      "a lander start with no mode, the stop's eff_mode yolo, merge: auto: no E12 yes, judged as handed (round 3)")
check(FAKE.asked, ["handed_held"], "  by handed_held")
t6.stop = {"by": "dnd", "eff_mode": "dnd"}
check(m.landing(t6, "lander", "C")[0], None, "  a dnd flag with no mode never rides either")
m.merge_auto = real_merge_auto
m._lander = lambda: FakeAf()

print("account limits with no rows yet is a wait, never a dead road")
real_account, real_run_group = m.ACCOUNT, m.common.run_group
m.ACCOUNT = "/bin/true"
m.common.run_group = lambda cmd, timeout: subprocess.CompletedProcess(cmd, 0, "[]", "")
home, why = m.account_home("acct-pro")
check((home, getattr(why, "rc", None)), (None, 3), "an empty --cached reading: exit 3")
m.ACCOUNT, m.common.run_group = real_account, real_run_group

print("old refusal-only entries are pruned at the next write")
clear_store()
t7 = tree()
old = (datetime.datetime.now().astimezone() - datetime.timedelta(days=8)).isoformat(timespec="seconds")
with open(m.lander_path(), "w") as f:
    json.dump({"x/old": dict(m.fresh_entry(), refusals={"tip": "a", "n": 3, "last": old}),
               "x/new": dict(m.fresh_entry(), refusals={"tip": "a", "n": 1, "last": iso()}),
               "x/held": dict(m.fresh_entry(), hold={"head": "a"}, refusals={"tip": "a", "n": 1, "last": old})}, f)
m.lander_update(m.lander_key(t7.primary, t7.branch), lambda e: None)
check(sorted(k for k in store() if k.startswith("x/")), ["x/held", "x/new"], "a week-old count alone goes; a hold or a fresh count stays")
clear_store()

print("a start lock's refusal of a lander start is logged once an hour")
lockf = os.path.join(tree().state_dir, m.START_LOCK)
open(lockf, "w").close()
n0 = day_log().count("another start on this worktree")
for _ in range(2):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        rc = m.main([W, "--by", "lander", "--road", "login"])
check(rc, 3, "refused while another start holds the lock")
check(day_log().count("another start on this worktree") - n0, 1, "  two refusals: one line")
os.remove(lockf)
clear_store()

print("round 2 of the build review")
m._lander = lambda: FakeAf()
clear_store()
t8 = tree()
check(m.count_refusal(t8, "lander", counted=False, text="a wait"), True, "a road's wait on branch A: logged")
check(m.count_refusal(t8, "lander", counted=False, text="a wait"), False, "  again within the hour: not")
m.lander_update("other-repo/branch-b", lambda e: e.update(road_logged={"x": time.time()}))
check(m.count_refusal(t8, "lander", counted=False, text="a wait"), False,
      "  a write for branch B prunes not A's hour record (round 2)")
clear_store()

set_prev(outcome="stopped", gate="no-landing", by="lander")   # L1: a lander run, stopped on the network
set_last("no-landing", "API Error: 500")
l1 = state()
check(start("chain")[0], 0, "a chain relaunch of a lander run starts")
check((entry().get("stop") or {}).get("session"), l1["session"], "  keeping that lander run as the stop, no road spent")
check(entry().get("stop_for"), state()["session"], "  stop_for the chain's own session")
check(entry().get("starts", 0), 0, "  spending nothing")
end_run(outcome="never-started", gate="no-landing", by="lander")
check(m.road_stop(state(), entry()).get("session"), l1["session"], "  dead, the road judges that lander run (round 2)")
clear_store()

set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(state="stuck"))
os.environ["SKIPPER_SCOPE"] = "s"
check(judge("typed")[0], m.STUCK_RC, "a skipper's --by typed is no person: the stuck key refuses it (round 2)")
del os.environ["SKIPPER_SCOPE"]
clear_store()

set_prev(outcome="launched", gate=None, pushed=None, tip=head())
advance_main("main moves for the no-pushed case")
pr("dirty")
check(judge("lander", "refinish")[0], 0, "a launched record with no pushed, on its start tip: taken")
git(W, "commit", "-q", "--allow-empty", "-m", "a rewrite or new work, nobody can tell")
pr("dirty")
check(judge("lander", "refinish")[0], m.DEAD_ROAD_RC, "  on any other HEAD: DEAD_ROAD_RC, the owner's (round 2)")
git(W, "reset", "-q", "--hard", "HEAD~1")
clear_store()

check(m.stand_doc("docs/handoff/brief.md"), False, "keel's stand sweep excludes handoff briefs")
check(m.stand_doc("docs/topic/choices.md"), True, "  and includes nested Markdown docs")

check(m.lander_key("/var/tmp-x-nowhere/../tmp", "b"), m.lander_key(os.path.realpath("/var/tmp"), "b"),
      "a repo outside the projects folder: one key whatever its spelling (round 2)")

print("round 3 of the build review")
m._lander = lambda: FakeAf()
clear_store()
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "Not logged in")
here = head()
git(W, "commit", "-q", "--allow-empty", "-m", "a commit only origin has")
br = git(W, "rev-parse", "--abbrev-ref", "HEAD")
subprocess.run(["git", "-C", W, "send-pack", os.path.join(T, "origin.git"), "+HEAD:refs/heads/" + br], capture_output=True, check=True)
git(W, "reset", "-q", "--hard", here)
ended = []
m.end_warm = lambda t, args, cap=None: ended.append(t.branch)
rc, err = start("lander", "login")
m.end_warm = lambda t, args, cap=None: None
check((rc, head(), ended), (m.ORIGIN_RC, here, []),
      "origin ahead of a lander start: refused at the origin gate, the tree unmoved and no warm run ended")

print("every automatic start checks the cap store before ending a run or following origin")
for bad_store in ("stuck", "unreadable"):
    for by in ("sweep", "handed", "ship", "yolo", "dnd", "brief"):
        git(W, "reset", "-q", "--hard", here)
        clear_store()
        set_prev(outcome="stopped", gate="no-landing")
        before = state()
        if bad_store == "stuck":
            m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(state="stuck"))
        else:
            with open(m.lander_path(), "w") as f:
                f.write("{torn")
        ended = []
        m.end_warm = lambda t, args, cap=None: ended.append(t.branch)
        rc, err = start(by)
        m.end_warm = lambda t, args, cap=None: None
        check((rc, head(), ended, state()), (m.STUCK_RC if bad_store == "stuck" else 3, here, [], before),
              "  %s store: --by %s refuses before a warm run ends, HEAD or its record moves" % (bad_store, by))
clear_store()
subprocess.run(["git", "-C", W, "send-pack", os.path.join(T, "origin.git"), "+HEAD:refs/heads/" + br], capture_output=True, check=True)
clear_store()

set_prev(outcome="stopped", gate="no-landing", pushed=None)
set_last("no-landing", "Not logged in")
st = state()
git(W, "commit", "-q", "--allow-empty", "-m", "the finish's curation, pushed, then the login failed")
m.write_state(tree(), dict(st, pushed=head()))
check(judge("lander", "login"), (0, ""), "a login stop after its run pushed a curated tip: HEAD is that tip, taken")
git(W, "reset", "-q", "--hard", "HEAD~1")
clear_store()

set_prev(outcome="stopped", gate="no-landing", hold="mode ask — nothing lands by itself", keel_hold=True)
set_last("no-landing", "Not logged in")
check(start("lander", "login", verdict="unconfirmed")[0], 0, "a lander start of a keel-held stop")
check(entry().get("stop", {}).get("keel_hold"), True, "  the kept stop keeps the keel's no")
end_run(outcome="never-started", gate="refused")
start("lander", "login")
check(state().get("keel_hold"), True, "  the next lander start, judging the kept stop, records it (round 3)")
clear_store()

class NoSlice(FakeAf):
    def held_slice(self, *a):
        return None


m._lander = lambda: NoSlice("dnd")
set_prev(outcome=m.DIED, gate=None, by="lander", land_by="dnd", hold="the launcher's own gate (a binary: x.png)", hold_from="s-lander")
st = state()
check(start("dnd")[0], 0, "the sweep's retry of a died lander run (--by dnd from its land_by)")
check(state().get("hold"), "the launcher's own gate (a binary: x.png)", "  carries the hold that run carried (round 3)")
m._lander = lambda: FakeAf()
clear_store()

print("the lander's hold (stuck-ships S5): a road that pushes onto a ready PR holds it first")
def labels():
    return [l["name"] for l in PR.get("labels") or []]


def label_calls():
    return [c for c in API_CALLS if c[0] in ("POST", "DELETE") and "/labels" in c[1]]


def unlock():
    """The run's end as its waiter leaves it: the lock released (release())."""
    try:
        os.remove(os.path.join(tree().state_dir, "owner.json"))
    except OSError:
        pass


def verb(*argv):
    """`autofinish-run lander VERB …` in-process: (rc, its words)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = m.lander_cmd(list(argv))
    return rc, out.getvalue() + err.getvalue()


for name, path in (("regatta's", os.path.join(B, "..", "..", "..", ".github", "workflows", "automerge.yml")),
                   ("wharf's template", os.path.join(B, "..", "..", "wharf", "templates", "code", ".github",
                                                     "workflows", "automerge.yml"))):
    if os.path.exists(path):
        with open(path) as f:
            text = f.read()
        check(m.reads_lander_hold(text), True,
              "%s automerge.yml reads lander-hold in its payload HOLD and its live re-read" % name)
check(m.automerge_refusal(tree()), None, "the fixture's automerge.yml on origin's main reads lander-hold")
HALF = ("# `lander-hold` is read where `hold` is\n"
        "HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'lander-hold') }}\n"
        "  | jq -e 'any(.[]?; .name? == \"hold\")'\n  echo \"not armed: carries hold or lander-hold\"\n")
check(m.reads_lander_hold(HALF), False, "a live re-read of hold alone, lander-hold named only in a comment and an echo: "
      "no (round 2)")
check(m.reads_lander_hold(HALF.replace('"hold")', '"hold" or .name? == "lander-hold")')), True,
      "  regatta's jq form of the live read: yes")

clear_store()
set_automerge(BAD_AM)
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
for road in m.ROADS:
    r = judge("lander", road)
    check(r[0], m.DEAD_ROAD_RC, "an automerge.yml that does not read lander-hold: the %s road is DEAD_ROAD_RC" % road)
check("does not read `lander-hold`" in judge("lander", "refinish")[1], True, "  saying why")
API_CALLS.clear()
check(start("lander", "refinish")[0], m.DEAD_ROAD_RC, "  and its start refused so")
check(label_calls(), [], "  the PR never labelled: the road judged dry first")
os.remove(os.path.join(R, ".github", "workflows", "automerge.yml"))
git(R, "commit", "-q", "-am", "automerge.yml gone")
subprocess.run(["git", "-C", R, "send-pack", os.path.join(T, "origin.git"), "main:refs/heads/main"], capture_output=True, check=True)
git(R, "update-ref", "refs/remotes/origin/main", "main")
check(judge("lander", "login")[0], m.DEAD_ROAD_RC, "no automerge.yml on main at all: DEAD_ROAD_RC too")
set_automerge(GOOD_AM)

print("a re-finish's hold: recorded, labelled, disarmed, then started")
clear_store()
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
API_CALLS.clear()
real_detach = m.detach
m.detach = lambda *a, **k: API_CALLS.append(("DETACH", ""))
try:
    check(start("lander", "refinish")[0], 0, "a re-finish of a ready DIRTY PR starts")
finally:
    m.detach = real_detach
h = entry().get("hold") or {}
check((h.get("label"), h.get("head"), h.get("reason"), h.get("started"), h.get("session")),
      ("lander-hold", head(), "refinish", True, state().get("session")),
      "  its hold recorded at the PR's head, reason refinish, started with its session once the verdict came")
check("lander-hold" in labels(), True, "  the PR labelled lander-hold")
order = [c[0] if c[0] == "DETACH" else c[1] for c in API_CALLS]
check(order.index("/repos/test/repo/issues/7/labels") < order.index("DETACH"), True,
      "  labelled before the session's start")
check(PR.get("auto_merge"), None, "  and its auto-merge read null before it")
check(verb("settle", "--worktree", W)[0], 3, "the tick's settle while its run is live: held")
end_run(gate="no-landing", pushed=head())
unlock()
pr("dirty", labels=["lander-hold"])
check(verb("settle", "--worktree", W)[0], 0, "settle once the run ended, the PR's head the held one: lifted")
check((entry().get("hold"), labels()), (None, []), "  the record cleared and the label off")

print("overhead S15: a refinish or relaunch hold ends with its run; a moved head stays held for the next road's takeover")
clear_store()
ended_sid = state()["session"]
for reason in ("refinish", "relaunch"):
    for outcome in ("stopped", "launched"):
        st_ = state()
        m.write_state(tree(), dict(st_, session=ended_sid, ended=iso(), outcome=outcome,
                                   gate="no-landing" if outcome == "stopped" else None))
        m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e, r=reason: e.update(
            hold={"label": "lander-hold", "head": head(), "reason": r, "started": True,
                  "session": ended_sid, "at": iso(120)}))
        pr("dirty", sha="f" * 40, labels=["lander-hold"])
        held = entry()["hold"]
        rc, words = verb("settle", "--worktree", W)
        check((rc, entry().get("hold"), labels(), "published without `pr ready`" in words),
              (3, held, ["lander-hold"], True),
              "a %s hold whose session ended %s, the PR's head moved: the label stays (the finish review's A)"
              % (reason, outcome))
        check(m.hold_over(tree(), held), True, "  and the next road may take that ended hold over")
        pr("dirty", labels=["lander-hold"])
        check((verb("settle", "--worktree", W)[0], entry().get("hold"), labels()), (0, None, []),
              "a %s hold whose session ended %s, the PR at the held head: lifted" % (reason, outcome))
set_prev(outcome="stopped", gate="no-landing", session=ended_sid)
parent = git(W, "rev-parse", "HEAD~1")
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": parent, "reason": "refinish", "started": True,
          "session": ended_sid, "at": iso(120)}))
pr("dirty", sha=parent, labels=["lander-hold"])
held = entry()["hold"]
rc, words = verb("settle", "--worktree", W)
check((rc, entry().get("hold"), labels(), "a push may still come" in words), (3, held, ["lander-hold"], True),
      "the PR at the held head and the worktree's HEAD ahead of it, the session ended: held (a push may still come)")
diverged = git(W, "commit-tree", git(W, "rev-parse", parent + "^{tree}"), "-p", parent, "-m", "a diverged PR head")
check((m.is_ancestor(W, parent, diverged), m.is_ancestor(W, diverged, head())), (True, False),
      "  a real commit in the repo, diverged from the worktree's HEAD (merge-base exits 1)")
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": diverged, "reason": "relaunch", "started": True,
          "session": ended_sid, "at": iso(120)}))
pr("dirty", sha=diverged, labels=["lander-hold"])
check((verb("settle", "--worktree", W)[0], labels()), (0, []),
      "  a diverged PR head, the session ended: lifted")
set_prev(outcome="launched", gate=None, session=ended_sid)
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": head(), "reason": "relaunch", "started": True,
          "session": ended_sid, "at": iso(120)}))
PR.clear()
check((verb("settle", "--worktree", W)[0], entry().get("hold")), (0, None),
      "no open PR left after a launched session: settle clears the hold record")
for outcome, gate in (("never-started", "refused"), (m.DIED, None)):
    set_prev(outcome=outcome, gate=gate, session=ended_sid)
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
        hold={"label": "lander-hold", "head": head(), "reason": "relaunch", "started": True,
              "session": ended_sid, "at": iso(120)}))
    pr("dirty", labels=["lander-hold"])
    check((verb("settle", "--worktree", W)[0], entry().get("hold"), labels()), (0, None, []),
          "a hold whose session ended %s: lifted so the retry road can run" % outcome)
set_prev(outcome="stopped", gate="no-landing", session=ended_sid)
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": head(), "reason": "refinish", "started": True}))
pr("dirty", sha="f" * 40, labels=["lander-hold"])
check((verb("settle", "--worktree", W)[0], labels(), m.hold_over(tree(), entry()["hold"])), (3, ["lander-hold"], False),
      "a pre-S15 hold record without session, the head moved: held, and no road takes it over (its lifter's)")
pr("dirty", labels=["lander-hold"])
check((verb("settle", "--worktree", W)[0], entry().get("hold"), labels()), (0, None, []),
      "a pre-S15 hold record without session, the run ended, the PR at the held head: lifted")
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": head(), "reason": "refinish", "started": True}))
pr("dirty", sha="f" * 40)
check((verb("settle", "--worktree", W)[0], entry().get("hold")), (0, None),
      "a started record whose label is off (a readied that failed), the head moved: cleared (round 2)")
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": head(), "reason": "refinish", "started": False}))
pr("dirty", labels=["lander-hold"])
check(verb("settle", "--worktree", W)[0], 3, "a hold whose session never started: not lifted")

print("overhead S15: settle holds while the session has not ended or state is unreadable, and unblocks the next road")
clear_store()
check(verb("hold", "--worktree", W, "--head", head(), "--reason", "refinish", "--started", "--session", "sid-unrun")[0],
      0, "lander hold --started --session records the session")
pr("dirty", labels=["lander-hold"])
rc, words = verb("settle", "--worktree", W)
check((rc, "has not ended" in words, labels()), (3, True, ["lander-hold"]),
      "  an older ended run in autofinish.json does not end a newer hold's session: held")
later_sid = str(uuid.uuid4())
set_prev(outcome="stopped", gate="no-landing", session=later_sid, started=iso(-5), ended=iso(-10))
check((verb("settle", "--worktree", W)[0], entry().get("hold"), labels()), (0, None, []),
      "  once a later run on the worktree started and ended after the hold: lifted")
rec_sid = "abcdef12-0000-0000-0000-000000000001"
os.makedirs(m.RUNS, exist_ok=True)
rec_hold = os.path.join(m.RUNS, "2026-11-15-hold.abcdef12.json")
with open(rec_hold, "w") as f:
    json.dump({"session": rec_sid, "started": int(time.time()) - 300, "ended": int(time.time()) - 60}, f)
try:
    set_prev(outcome="stopped", gate="no-landing", session=ended_sid, started=iso(3600), ended=iso(60))
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
        hold={"label": "lander-hold", "head": head(), "reason": "relaunch", "started": True,
              "session": rec_sid, "at": iso(200)}))
    pr("dirty", labels=["lander-hold"])
    real_run_live = m.run_live
    m.run_live = lambda s, **kw: s == rec_sid
    try:
        check(verb("settle", "--worktree", W)[0], 3,
              "dispatch's run record still live for the hold's session: held")
    finally:
        m.run_live = real_run_live
    check((verb("settle", "--worktree", W)[0], entry().get("hold"), labels()), (0, None, []),
          "dispatch's run record ended for the hold's session: lifted")
    for reason in ("relaunch", "refinish"):
        set_prev(outcome="stopped", gate="no-landing", session=rec_sid)
        m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e, r=reason: e.update(
            hold={"label": "lander-hold", "head": head(), "reason": r, "started": True,
                  "session": rec_sid, "at": iso(200)}))
        pr("dirty", labels=["lander-hold"])
        held = entry()["hold"]
        for broken in ("{torn", "[]"):
            with open(rec_hold, "w") as f:
                f.write(broken)
            check((m.hold_live(rec_sid), verb("settle", "--worktree", W)[0], entry().get("hold"), labels()),
                  (True, 3, held, ["lander-hold"]),
                  "a %s hold, ended autofinish state but a broken dispatch record %r: held"
                  % (reason, broken))
        with open(rec_hold, "w") as f:
            json.dump({"session": rec_sid, "ended": int(time.time()) - 60}, f)

        def refused_record(path, *args, **kw):
            if os.fspath(path) == rec_hold:
                raise PermissionError("dispatch record read refused")
            return open(path, *args, **kw)

        with patch.object(m, "open", refused_record, create=True):
            check((m.hold_live(rec_sid), verb("settle", "--worktree", W)[0], entry().get("hold"), labels()),
                  (True, 3, held, ["lander-hold"]),
                  "a %s hold, ended autofinish state but a dispatch record read error: held" % reason)
        os.remove(rec_hold)
        check((m.hold_live(rec_sid), verb("settle", "--worktree", W)[0], entry().get("hold"), labels()),
              (False, 0, None, []),
              "a %s hold with ended autofinish state and no dispatch record: lifted" % reason)
finally:
    if os.path.exists(rec_hold):
        os.remove(rec_hold)
settlement_activity_cases()
set_prev(outcome="stopped", gate="no-landing", session=ended_sid)
state_path = os.path.join(tree().state_dir, m.STATE)
saved_state = open(state_path).read()
try:
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
        hold={"label": "lander-hold", "head": head(), "reason": "refinish", "started": True,
              "session": ended_sid, "at": iso(120)}))
    pr("dirty", labels=["lander-hold"])
    with open(state_path, "w") as f:
        f.write("{torn")
    check((verb("settle", "--worktree", W)[0], labels()), (3, ["lander-hold"]),
          "torn autofinish.json on disk: settle fails closed (held)")
    os.remove(state_path)
    check((verb("settle", "--worktree", W)[0], labels()), (3, ["lander-hold"]),
          "missing autofinish.json and no dispatch record for the hold's session: held")
finally:
    with open(state_path, "w") as f:
        f.write(saved_state)
owner_path = os.path.join(tree().state_dir, m.common.OWNER_FILE)
with open(owner_path, "w") as f:
    f.write("{torn")
try:
    check((verb("settle", "--worktree", W)[0], labels()), (3, ["lander-hold"]),
          "torn owner.json on disk: settle fails closed (held)")
finally:
    unlock()
clear_store()

s15_before = head()
s15_br = tree().branch
s15_pick = m.account_pick
m.account_pick = lambda t, cached=False, skip=(): ("acct-fresh", None, "the stub's fresh pick")
try:
    git(W, "commit", "-q", "--allow-empty", "-m", "tip before the relaunch")
    subprocess.run(["git", "-C", W, "send-pack", os.path.join(T, "origin.git"), "+HEAD:refs/heads/" + s15_br],
                   capture_output=True, check=True)
    set_prev(outcome="stopped", gate="no-landing", account="acct-pro")
    set_last("no-landing", "API Error: 500 Internal server error")
    pr("clean")
    check(start("chain")[0], 0, "S15 incident replay: a relaunch starts on a ready PR and takes lander-hold")
    held_before = (entry().get("hold") or {}).get("head")
    git(W, "commit", "-q", "--allow-empty", "-m", "curated tip pushed before the 5-hour limit")
    subprocess.run(["git", "-C", W, "send-pack", os.path.join(T, "origin.git"), "+HEAD:refs/heads/" + s15_br],
                   capture_output=True, check=True)
    end_run(gate="no-landing", account="acct-pro", pushed=head())
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    unlock()
    pr("clean", sha=head(), labels=["lander-hold"])
    check(held_before != head(), True, "  the finished relaunch moved the PR's head without pr ready")
    ended_hold = entry().get("hold")
    rc_s, words_s = verb("settle", "--worktree", W)
    check((rc_s, entry().get("hold"), labels()), (3, ended_hold, ["lander-hold"]),
          "  settle keeps lander-hold on the head the relaunch published unreviewed (the finish review's A)")
    API_CALLS.clear()
    check(start("lander", "limit", lifted=False)[0], 0,
          "  and the limit road takes the ended relaunch's hold over with no settle: not blocked by a run that is over")
    h = entry().get("hold") or {}
    check((h.get("head"), h.get("reason"), h.get("started"), h.get("session") not in (None, ended_hold.get("session")),
           labels(), label_calls()), (head(), "relaunch", True, True, ["lander-hold"], []),
          "  its own hold at the moved head, started with its own session; the label never came off")
    check(h.get("lift_at"), held_before, "  carrying lift_at, the relaunch's held head, through the takeover")
    end_run(gate="no-landing", pushed=head())
    unlock()
    rc_l, words_l = verb("settle", "--worktree", W)
    check((rc_l, labels(), "published without `pr ready`" in words_l), (3, ["lander-hold"], True),
          "  the limit road ends without its own pr ready: settle still holds the unreviewed head (round 2)")
    check(m.hold_over(tree(), entry().get("hold")), True, "  and a later road may take its ended hold over in turn")
finally:
    m.account_pick = s15_pick
    git(W, "reset", "-q", "--hard", s15_before)
    subprocess.run(["git", "-C", W, "send-pack", os.path.join(T, "origin.git"), "+HEAD:refs/heads/" + s15_br],
                   capture_output=True, check=True)
    clear_store()
    set_prev(outcome="stopped", gate="no-landing", pushed=head())
pr("dirty", labels=["lander-hold"])
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=None))
rc, words = verb("settle", "--worktree", W)
check(rc, m.DEAD_ROAD_RC, "a lander-hold label with no record: an orphan, DEAD_ROAD_RC (raised once, S3)")
check("orphan" in words, True, "  saying so")
pr("dirty")
check(verb("settle", "--worktree", W)[0], 0, "  no label, no record: nothing held")
pr("dirty", labels=["lander-hold"])
t = tree()
rc_ = m.road_hold(t, "relaunch")
check((getattr(rc_, "rc", None), entry().get("hold"), labels()), (m.DEAD_ROAD_RC, None, ["lander-hold"]),
      "an orphan label: no road takes it over, DEAD_ROAD_RC, nothing written (round 3)")
st_ = state()
m.write_state(tree(), dict(st_, host="otherhost"))
rc, words = verb("settle", "--worktree", W)
check((rc, "another host" in words), (3, True), "  settle: a label whose road ran on another host is held, no orphan")
m.write_state(tree(), st_)
pr("dirty", sha="e" * 40, labels=["lander-hold"])
check(verb("settle", "--worktree", W)[0], 3, "  nor where this worktree's HEAD is not the PR's head")
check((m.road_ran_here(head(), head(), {}), m.road_ran_here(head(), head(), {"host": "otherhost"}),
       m.road_ran_here(None, head(), {})), (True, False, False), "road_ran_here: one judge for settle and pr stuck")
pr("dirty")
os.environ["CLAUDE_UNATTENDED"] = "1"
check(verb("settle", "--worktree", W)[0], 2, "settle from an unattended caller: refused (exit 2)")
del os.environ["CLAUDE_UNATTENDED"]

print("an armed DIRTY PR: the road disarms it itself (no pull_request workflow runs on a conflicting PR)")
clear_store()
advance_main("main moves under the armed PR")
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty", auto_merge={"merge_method": "rebase"})
API_CALLS.clear()
check(start("lander", "refinish")[0], 0, "an armed DIRTY PR whose automerge.yml never runs: the road starts")
check(("POST", "/graphql") in API_CALLS, True, "  having disarmed it through GraphQL, as automerge.yml does")
check((entry().get("hold") or {}).get("started"), True, "  held, started")
end_run(gate="no-landing", pushed=head())
unlock()

print("a disarm that does not come starts nothing; the next road waits on the same record")
clear_store()
advance_main("main moves under the PR")
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty", auto_merge={"merge_method": "rebase"})
DISARM_OK[0] = False
before = state()
rc, err = start("lander", "refinish")
check(rc, 3, "auto-merge still armed past the label: refused for now (exit 3)")
check("still reads auto-merge armed" in err, True, "  saying so")
h = entry().get("hold") or {}
check((h.get("started"), h.get("head"), "lander-hold" in labels()), (False, head(), True),
      "  its hold kept, unstarted, the label on (the disarm may still come)")
check((state(), entry().get("refinishes", 0)), (before, 0), "  no run recorded, no re-finish spent")
at = h.get("at")
start("lander", "refinish")
check((entry().get("hold") or {}).get("at"), at, "  the next road waits again on the same record")
AM_SEQ[:] = [{"merge_method": "rebase"}, None]
check(start("lander", "refinish")[0], 0, "  a disarm on the second read: the road starts")
check((entry().get("hold") or {}).get("started"), True, "  its hold started")
DISARM_OK[0] = True
end_run(gate="no-landing", pushed=head())
unlock()

print("another hold's record is never taken over; a give-back returns only what the road put (round 1)")
clear_store()
advance_main("main moves under a PR another road holds")
set_prev(outcome="launched", gate=None, base_tip=base)
for prior in ({"label": "lander-hold", "head": "a" * 40, "reason": "refinish", "started": True},
              {"label": "lander-hold", "head": head(), "reason": "round", "started": True},
              {"label": "lander-hold", "head": head(), "reason": "refinish", "started": True}):
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=dict(prior)))
    pr("dirty", labels=["lander-hold"])
    API_CALLS.clear()
    rc, err = start("lander", "refinish", verdict="refused", lifted=False)
    check((rc, "held already" in err), (3, True), "a %s hold (started, at %s): the road waits" % (
        prior["reason"], "the PR's head" if prior["head"] == head() else "another head"))
    check((entry().get("hold"), labels(), label_calls()), (prior, ["lander-hold"], []),
          "  the record, the label untouched")
clear_store()
unfinished = {"label": "lander-hold", "head": head(), "reason": "refinish", "started": False, "at": "then"}
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=dict(unfinished)))
pr("dirty", labels=["lander-hold"])
API_CALLS.clear()
check(start("lander", "refinish", verdict="refused")[0], m.REFUSED_RC, "a road on an earlier road's unstarted hold, refused by dispatch")
check((entry().get("hold"), labels(), label_calls()), (unfinished, ["lander-hold"], []),
      "  gives back neither the label it did not put nor the record it found")
end_run(gate="no-landing", pushed=head())
unlock()
clear_store()
ended_over = {"label": "lander-hold", "head": "a" * 40, "reason": "relaunch", "started": True,
              "session": state()["session"], "at": iso(120)}
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=dict(ended_over)))
pr("dirty", labels=["lander-hold"])
API_CALLS.clear()
check((m.hold_over(tree(), ended_over), start("lander", "refinish", verdict="refused", lifted=False)[0]),
      (True, m.REFUSED_RC), "overhead S15: an ended relaunch's hold taken over by a road dispatch then refused")
check((entry().get("hold"), labels(), label_calls()), (ended_over, ["lander-hold"], []),
      "  the ended hold given back as found, the label never touched")
unlock()
set_prev(outcome="stopped", gate="no-landing", session=ended_over["session"], started=iso(300), ended=iso(60))
pr("dirty", auto_merge={"merge_method": "rebase"}, labels=["lander-hold"])
DISARM_OK[0] = False
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=dict(ended_over)))
t_over = tree()
t_over.deadline, t_over.reserve = time.time() + 1, 0
r_over = m.road_hold(t_over, "refinish")
check((getattr(r_over, "rc", None), "still reads auto-merge armed" in str(r_over), entry().get("hold"), labels()),
      (3, True, ended_over, ["lander-hold"]),
      "a takeover whose disarm never comes: the ended hold given back as found, the label on (round 2)")
DISARM_OK[0] = True
real_locked = m.hold_locked
depth, seen = [0], []


@contextlib.contextmanager
def counted(t):
    with real_locked(t):
        depth[0] += 1
        try:
            yield
        finally:
            depth[0] -= 1


real_update, real_unlabel = m.lander_update, m.unlabel_hold
m.hold_locked = counted
m.lander_update = lambda key, fn, **kw: (seen.append(("store", depth[0])), real_update(key, fn, **kw))[1]
m.unlabel_hold = lambda slug, n: (seen.append(("unlabel", depth[0])), real_unlabel(slug, n))[1]
try:
    unlock()
    set_prev(outcome="stopped", gate="no-landing", session=ended_over["session"], started=iso(300), ended=iso(60))
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(hold=dict(ended_over)))
    pr("dirty", labels=["lander-hold"])
    seen.clear()
    t_lock = tree()
    t_lock.deadline, t_lock.reserve = time.time() + 5, 0
    check(m.road_hold(t_lock, "refinish"), None, "a road takes an ended hold over")
    check(bool(seen) and all(d > 0 for _, d in seen), True,
          "  its read, takeover and label decision all under the branch's hold lock (round 2)")
    m.give_back_hold(t_lock)
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
        hold=dict(ended_over, head=head())))
    unlock()
    set_prev(outcome="stopped", gate="no-landing", session=ended_over["session"], started=iso(300), ended=iso(60))
    pr("dirty", labels=["lander-hold"])
    seen.clear()
    rc_k, words_k = verb("settle", "--worktree", W)
    check((rc_k, any(k == "unlabel" for k, _ in seen), all(d > 0 for _, d in seen)), (0, True, True),
          "  and settle's unlabel and clear run under the same lock (round 2)")
finally:
    m.hold_locked, m.lander_update, m.unlabel_hold = real_locked, real_update, real_unlabel
clear_store()

print("an open-PR list that does not read is a wait, never \"no PR\" (round 1)")
clear_store()
pr("dirty")
LIST_OK[0] = False
t = tree()
check(m.road_hold(t, "relaunch").rc if m.road_hold(t, "relaunch") else None, 3, "road_hold: a wait, no road starts unheld")
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": head(), "reason": "refinish", "started": True}))
PR["labels"] = [{"name": "lander-hold"}]
check(verb("settle", "--worktree", W)[0], 3, "settle: a wait")
check(verb("readied", "--worktree", W)[0], 3, "readied: a wait")
check(verb("lift", "--worktree", W)[0], 3, "lift: a wait")
check((bool(entry().get("hold")), labels()), (True, ["lander-hold"]), "  the record kept beside its label")
LIST_OK[0] = True
clear_store()

print("a road refused dry leaves the PR unlabelled; a draft or no PR takes no hold")
clear_store()
git(W, "merge", "-q", "--no-edit", "refs/remotes/origin/main")
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
API_CALLS.clear()
check(start("lander", "refinish")[0], 3, "main unmoved: the refinish road refused")
check((label_calls(), entry().get("hold")), ([], None), "  the PR never labelled, nothing recorded")
pr("clean", draft=True)
t = tree()
check((m.road_hold(t, "relaunch"), t.road_held, entry().get("hold"), labels()), (None, None, None, []),
      "a draft PR: automerge skips it, no hold")
PR.clear()
check(m.road_hold(t, "relaunch"), None, "no open PR: no hold")

print("a dispatch refused gives a fresh hold back")
clear_store()
advance_main("main moves again under the PR")
set_prev(outcome="launched", gate=None, base_tip=base)
pr("dirty")
check(start("lander", "refinish", verdict="refused")[0], m.REFUSED_RC, "dispatch refused the re-finish")
check((entry().get("hold"), labels()), (None, []), "  the hold it took given back: no record, no label")
end_run(gate="no-landing", pushed=head())
unlock()

print("a chain relaunch on a ready PR holds it first, reason relaunch")
clear_store()
git(W, "commit", "-q", "--allow-empty", "-m", "a tip of the chain case's own")
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "API Error: 500 Internal server error")
pr("clean")
check(start("chain")[0], 0, "the tick's chain relaunch of an API-error end starts")
h = entry().get("hold") or {}
check((h.get("reason"), h.get("started"), "lander-hold" in labels()), ("relaunch", True, True),
      "  holding the ready PR first, reason relaunch")
end_run(gate="no-landing")
unlock()
clear_store()
set_automerge(BAD_AM)
git(W, "commit", "-q", "--allow-empty", "-m", "another tip for the chain case")
set_prev(outcome="stopped", gate="no-landing")
set_last("no-landing", "API Error: 500 Internal server error")
pr("clean")
check(start("chain")[0], 0, "a chain relaunch where automerge.yml does not read the label: today's relaunch")
check((entry().get("hold"), labels()), (None, []), "  unheld, as before S5")
end_run(gate="no-landing")
unlock()
set_automerge(GOOD_AM)

print("a chain relaunch onto a ready PR stays on this host, which holds it (round 1)")
t = tree()
t.ladder = (None, None, False, None)
cargs = argparse.Namespace(rule="C", on=None)
t.chain_holds = True
check(bool(m.ladder_stay(t, cargs, "chain")), True, "a chain relaunch that will hold a ready PR: pinned here")
t.chain_holds = False
check(m.ladder_stay(t, cargs, "chain"), None, "  one onto a draft or no PR: free to any host, as before")

print("lift and readied: the label off, then the record")
clear_store()
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": head(), "reason": "round", "started": True}))
pr("clean", labels=["lander-hold", "hold"])
rc, words = verb("readied", "--worktree", W)
check((rc, bool(entry().get("hold"))), (3, True), "readied while the PR still carries lander-hold: the record stays")
PR["labels"] = [{"name": "hold"}]
check(verb("readied", "--worktree", W)[0], 0, "readied once pr ready took the label off: the record cleared")
check((entry().get("hold"), labels()), (None, ["hold"]), "  the owner's hold left on")
os.environ["CLAUDE_UNATTENDED"] = "1"
check(verb("readied", "--worktree", W)[0], 0, "readied from an unattended session (its pr ready): allowed, nothing held")
del os.environ["CLAUDE_UNATTENDED"]
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(
    hold={"label": "lander-hold", "head": head(), "reason": "refinish", "started": False}))
pr("clean", labels=["lander-hold", "hold"])
check(verb("lift", "--worktree", W)[0], 0, "lift: the tick's or a person's")
check((entry().get("hold"), labels()), (None, ["hold"]), "  lander-hold off, the record gone, the owner's hold left on")

print("the fix round (lander round): spent, held, dispatched at high, pinned here, the build's skipper carried")
clear_store()
SID = str(uuid.uuid4())
round_base = head()
os.makedirs(os.path.join(W, "docs", "handoff"), exist_ok=True)
with open(os.path.join(W, "docs", "handoff", "2026-10-31-lander.md"), "w") as f:
    f.write("# lander\n\n## Fix round\n\nFix the review findings.\n")
git(W, "add", "docs/handoff/2026-10-31-lander.md")
git(W, "commit", "-q", "-m", "the review stop's fix-round brief")
set_prev(outcome="stopped", gate="G1r", session=SID)
loop = os.path.join(tree().state_dir, m.FINISH_LOOP)


def finish_loop(outcome):
    with open(loop, "w") as f:
        json.dump({"session": SID, "outcome": outcome}, f)


finish_loop("cap")
os.makedirs(m.RUNS, exist_ok=True)
rec = os.path.join(m.RUNS, "2026-11-06-x.abcdef01.json")
with open(rec, "w") as f:
    json.dump({"branch": tree().branch, "repo": R, "brief": "docs/handoff/2026-10-31-lander.md",
               "started": int(time.time()) - 600, "manager": "sk-1", "manager_host": "skhost",
               "manager_account": "acct-sk", "plan": "ship-1", "plan_space": "space-1",
               "manager_typed": 1, "manager_scope": "dock"}, f)
stub = os.path.join(T, "round-bin")
os.makedirs(stub, exist_ok=True)
# AGENTS.md's peer-stub trap: validate the flags, repo, priority, pin and committed handoff brief as real dispatch does.
with open(os.path.join(stub, "dispatch"), "w") as f:
    f.write(r"""#!/usr/bin/env python3
import json, os, re, subprocess, sys, time


def die(msg, rc=2):
    print(msg, file=sys.stderr)
    sys.exit(rc)


args = sys.argv[1:]
branch = repo = prio = pin = on = note = why = None
i = 0
while i < len(args):
    a = args[i]
    if a in ("--repo", "--priority", "--pin", "--on", "--note", "--model", "--effort", "--why"):
        if i + 1 >= len(args):
            die("dispatch: %s takes a value" % a)
        v = args[i + 1]
        if a == "--repo":
            repo = v
        elif a == "--priority":
            if v not in ("low", "normal", "high", "force"):
                die("dispatch: --priority takes low, normal, high or force")
            prio = v
        elif a == "--pin":
            if pin is not None:
                die("dispatch: --pin given twice")
            if v.lower() in ("", "auto"):
                die("dispatch: --pin takes a host or here")
            pin = v
        elif a == "--on":
            on = v
        elif a == "--why":
            if why is not None or not v.strip():
                die("dispatch: --why takes a reason")
            why = v
        elif a == "--note":
            if not v:
                die("dispatch: --note takes text")
            note = v
        i += 2
    elif a.startswith("-"):
        die("dispatch: unknown option %s" % a)
    elif branch is None:
        branch = a
        i += 1
    else:
        die("dispatch: unexpected argument %s" % a)
if on is not None and pin is not None:
    die("dispatch: give one of --on and --pin")
if pin is not None and why is None:
    die("dispatch: --pin is only for a run only that host can do; pass --why TEXT")   # pin-why
if why is not None and pin is None:
    die("dispatch: --why goes with --pin or --requeue")   # real dispatch's own refusal; its --why=TEXT is no option at all
if not branch:
    die("dispatch: BRANCH required")
m_br = re.match(r"^claude/(?:[a-z0-9-]+/)?[0-9]{4}-[0-9]{2}-[0-9]{2}-(?P<topic>[A-Za-z0-9._-]+)$", branch)
if not m_br:
    die("dispatch: %s is not a claude/* branch" % branch)
if not repo or not os.path.isdir(repo):
    die("dispatch: no such repo")
if prio in ("high", "force") and (os.environ.get("CLAUDE_UNATTENDED") or os.environ.get("REGATTA_UNATTENDED")):
    die("dispatch: unattended caller cannot raise --priority %s" % prio)
topic = m_br.group("topic")
brief_re = re.compile(r"^docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-%s\.md$" % re.escape(topic))
found = False
for ref in ("refs/heads/" + branch, "refs/remotes/origin/" + branch):
    r = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", ref, "--", "docs/handoff"],
                       capture_output=True, text=True)
    if r.returncode == 0 and any(brief_re.match(line) for line in r.stdout.splitlines()):
        found = True
        break
# real dispatch's direct road never refuses a missing brief when called: it queues or schedules and exits 0, and its
# fire fails later (dispatch's `if [ "$next" = 1 ]`); the stand-in does the same, recording what the fire would read
if os.environ.get("STUB_SLEEP"):
    time.sleep(float(os.environ["STUB_SLEEP"]))
tmp = __ROUND_OUT__ + ".tmp"
with open(tmp, "w") as out:
    json.dump({"argv": sys.argv[1:], "brief": found, "env": {k: v for k, v in os.environ.items() if k.startswith("DISPATCH_")}}, out)
os.replace(tmp, __ROUND_OUT__)
sys.exit(int(os.environ.get("STUB_RC") or 0))
""".replace("__ROUND_OUT__", repr(os.path.join(T, "round.json"))))
os.chmod(os.path.join(stub, "dispatch"), 0o755)
real_here = m.HERE
m.HERE = stub
os.environ["DISPATCH_TASK"] = "the caller's own"


def dispatched():
    with open(os.path.join(T, "round.json")) as f:
        return json.load(f)


try:
    for bad_argv, label in (
        ([tree().branch, "--repo", R, "--tier", "sr-worker"], "unknown --tier"),
        ([tree().branch, "--repo", R, "--pin", "auto"], "--pin auto"),
        ([tree().branch, "--repo", R, "--pin", "here", "--on", "laptop"], "--pin with --on"),
        ([tree().branch, "--repo", R, "--pin", "here"], "--pin without --why"),
        ([tree().branch, "--repo", R, "--pin", "here", "--why=x"], "--why=TEXT (real dispatch: unknown option)"),
        ([tree().branch, "--repo", R, "--why", "x"], "--why without --pin"),
        ([tree().branch, "--repo", R, "--priority", "urgent"], "bad --priority"),
        ([tree().branch, "--repo", os.path.join(T, "no-repo")], "missing --repo"),
        (["--repo", R], "missing branch"),
    ):
        r_bad = subprocess.run([os.path.join(stub, "dispatch")] + bad_argv, capture_output=True, text=True)
        check(r_bad.returncode, 2, "dispatch stub validates %s (exit 2)" % label)
    pr("clean")
    rc, words = verb("round", "--worktree", W, "--dry")
    check((rc, "would dispatch" in words, entry().get("rounds", 0), labels()), (0, True, 0, []),
          "round --dry: judged, the dispatch said, nothing spent or labelled")
    before_round = time.time()
    rc, words = verb("round", "--worktree", W)
    check(rc, 0, "a review stop with findings left: the fix round dispatched")
    ra = entry().get("round_at")
    check(isinstance(ra, float) and before_round <= ra <= time.time(), True,
          "  `round_at` written with the spend: the tick reads a round out by it (the S3 landing's fix round)")
    d = dispatched()
    check(d["argv"][:2], [tree().branch, "--repo"], "  the branch, in its repo")
    check(d.get("brief"), True, "  the brief the fire will read is on the branch")
    check(" ".join(d["argv"]).count("--priority high --on here"), 1, "  at high, on the Mac that holds its store")
    check((d["env"].get("DISPATCH_HOST_PIN"), d["env"].get("DISPATCH_HOP"), d["env"].get("DISPATCH_HOST_PIN_WHY")),
          ("1", "lander", "the lander's fix round: its cap and hold are this host's lander.json"),
          "  with its internal pin, the hop word dispatch honours it by, and its fixed reason (no typed pin to declare)")
    check("--pin" in d["argv"] or "--why" in d["argv"], False, "  no typed root pin to judge")
    check("--model" in d["argv"] or "--effort" in d["argv"], False, "  no tier: dispatch's builder coin picks it (a build)")
    check((d["env"].get("DISPATCH_SKIPPER"), d["env"].get("DISPATCH_SKIPPER_HOST"), d["env"].get("DISPATCH_SHIP"),
           d["env"].get("DISPATCH_PLAN_SPACE")), ("sk-1", "skhost", "ship-1", "space-1"),
          "  the build's skipper carried from its last run record")
    check((d["env"].get("DISPATCH_SKIPPER_TYPED"), d["env"].get("DISPATCH_SKIPPER_SCOPE")), ("1", "dock"),
          "  typed-send's marks carried too")
    check(d["env"].get("DISPATCH_TASK"), None, "  the caller's own chain dropped")
    h = entry().get("hold") or {}
    check((entry().get("rounds"), h.get("reason"), h.get("started"), "lander-hold" in labels()), (1, "round", True, True),
          "  rounds spent, the ready PR held for the round")
    check(verb("settle", "--worktree", W)[0], 3, "a round's hold is not the tick's to lift, the round dead or alive")
    PR["labels"] = []
    check(verb("settle", "--worktree", W)[0], 3, "  its label off (a readied that failed) while the round runs: kept")
    with open(rec) as f:
        r_ = json.load(f)
    r_.update(started=int(time.time()) + 1, ended=int(time.time()) + 2)
    with open(rec, "w") as f:
        json.dump(r_, f)
    pr("clean", sha="f" * 40, labels=["lander-hold"])
    check((verb("settle", "--worktree", W)[0], labels()), (3, ["lander-hold"]),
          "  S15: a round hold keeps its rule — even after its run ended and the PR's head moved, settle leaves lander-hold on")
    pr("clean")
    check((verb("settle", "--worktree", W)[0], entry().get("hold")), (0, None),
          "  its label off and the round's run ended: the record cleared (round 3)")
    PR["labels"] = [{"name": "lander-hold"}]
    rc, words = verb("round", "--worktree", W)
    check(rc, m.STUCK_RC, "a second round: refused by the cap (rounds 1)")
    clear_store()
    pr("clean")
    with open(rec, "w") as f:
        json.dump({"branch": tree().branch, "repo": R, "brief": "docs/handoff/2026-10-31-lander.md", "started": 1}, f)
    os.remove(os.path.join(T, "round.json"))
    check(verb("round", "--worktree", W)[0], 0, "a branch whose build had no skipper: dispatched")
    check(dispatched()["env"].get("DISPATCH_SKIPPER"), None, "  plain")
    # pipeline S2: the round keeps the build's arm and shape, never a new draw; a vendor arm's round is preferred here,
    # not pinned (only a builder host runs it); a fallback or a record with no arm draws afresh
    m.HERE = real_here
    try:
        gpt = {"name": "gpt-mid", "model": "gpt-6.1-sol", "effort": "high", "coin": 4, "until": "2099-01-01",
               "forced": False, "agent": "codex"}
        argv, env = m.round_cmd(tree(), {"arm": gpt, "arm_source": "coin", "model": "gpt-6.1-sol", "effort": "high",
                                         "shape": "free"})
        check((env.get("DISPATCH_ARM"), env.get("DISPATCH_SHAPE"), "DISPATCH_HOST_PIN" in env,
               argv[argv.index("--on") + 1] if "--on" in argv else None),
              ("gpt-mid:4:2099-01-01:0", "free", False, "here"), "a vendor arm's round keeps its arm and shape, preferred here")
        coin = m.common.load_source("lander_buildercoin", os.path.join(m.HERE, "buildercoin.py"))
        off = coin.role_gate().GateOff("vendor.build is off")
        load = m.common.load_source
        with patch.object(m.common, "load_source", side_effect=lambda n, p: coin if n == "lander_buildercoin" else load(n, p)), \
                patch.object(coin, "arm_of", side_effect=off):
            argv, env = m.round_cmd(tree(), {"arm": gpt, "arm_source": "coin", "model": "gpt-6.1-sol", "effort": "high",
                                             "shape": "free"})
        check((env.get("DISPATCH_ARM"), env.get("DISPATCH_SHAPE")), (None, "free"),
              "  an arm whose provider is off now is not carried: a fresh draw, never a refused round")
        opus = dict(gpt, name="opus-high", model="claude-opus-5-5", coin=0, agent="claude")
        argv, env = m.round_cmd(tree(), {"arm": opus, "model": "claude-opus-5-5", "effort": "high", "shape": "loop"})
        check((env.get("DISPATCH_ARM"), env.get("DISPATCH_SHAPE"), env.get("DISPATCH_HOST_PIN")),
              ("opus-high:0:2099-01-01:0", "loop", "1"), "  a Claude arm's round keeps its arm and its pin here")
        check(env.get("DISPATCH_ARM_CLASS"), None, "  a record naming no class: none carried")
        neon = dict(gpt, name="neon-xhigh", model="gemini-4-neon-xhigh", effort="xhigh", coin=10, agent="agy")
        oxh = dict(gpt, name="opus-xhigh", model="claude-opus-5-5", effort="xhigh", coin=9, agent="claude")
        with patch.object(m, "round_arm", side_effect=lambda r: (coin.word_of(r["arm"]), r["arm"]["agent"])):
            for a, field in ((neon, "brief_class"), (oxh, "arm_brief")):
                argv, env = m.round_cmd(tree(), {"arm": a, "model": a["model"], "effort": "xhigh", field: "principal-worker"})
                check((env.get("DISPATCH_ARM"), env.get("DISPATCH_ARM_CLASS")),
                      (coin.word_of(a), "principal-worker"), "  a principal %s build's round carries its class (%s)" % (a["name"], field))
        argv, env = m.round_cmd(tree(), {"arm": dict(gpt, fallback=True), "model": "gpt-6.1-sol", "effort": "high"})
        check((env.get("DISPATCH_ARM"), env.get("DISPATCH_SHAPE")), (None, None), "  a fallback arm and no shape: a fresh draw")
        argv, env = m.round_cmd(tree(), {"arm": gpt, "model": "claude-opus-5-5", "effort": "high", "shape": "half"})
        check((env.get("DISPATCH_ARM"), env.get("DISPATCH_SHAPE")), (None, None),
              "  an arm the record did not run, and a shape that does not read: neither carried")
        # round_record() also reads vendor-builds.jsonl (cross-host vendor handover, different checkout path),
        # so lander round dispatches with the vendor arm and shape instead of exiting 3 on prev["from"]
        os.remove(rec)
        vblog = os.path.join(T, "vendor-builds.jsonl")
        with open(vblog, "w") as vf:
            vf.write(json.dumps({
                "branch": tree().branch, "repo": "/other-host/projects/" + os.path.basename(R),
                "brief": "docs/handoff/2026-10-31-lander.md", "mode": "vendor", "started": 200,
                "arm": gpt, "arm_source": "coin", "model": "gpt-6.1-sol", "effort": "high", "shape": "free",
            }) + "\n")
        old_brl = os.environ.get("BUILD_REVIEW_LOG")
        os.environ["BUILD_REVIEW_LOG"] = os.path.join(T, "build-review.jsonl")
        stub_links = [os.path.join(stub, n) for n in ("buildercoin.py", "build-review")]
        for p in stub_links:   # round_arm's and round_record's own loads, from the stubbed HERE
            if not os.path.lexists(p):
                os.symlink(os.path.join(real_here, os.path.basename(p)), p)
            else:
                stub_links = [q for q in stub_links if q != p]
        table = os.path.join(T, "settings")   # buildercoin reads its module's role table beside the stubbed bin
        os.symlink(os.path.join(os.path.dirname(real_here), "settings"), table)
        try:
            got_rec = m.round_record(tree())
            check((got_rec or {}).get("shape"), "free", "round_record reads cross-host vendor-builds.jsonl")
            clear_store()
            pr("clean")
            set_prev(outcome="stopped", gate="G1r", session=SID, **{"from": "buildbox-codex"})
            if os.path.exists(os.path.join(T, "round.json")):
                os.remove(os.path.join(T, "round.json"))
            m.HERE = stub
            rc_vb, _ = verb("round", "--worktree", W)
            check(rc_vb, 0, "  cross-host vendor fix round dispatches instead of waiting on prev['from']")
            d_vb = dispatched()
            check((d_vb["env"].get("DISPATCH_ARM"), d_vb["env"].get("DISPATCH_SHAPE"), "DISPATCH_HOST_PIN" in d_vb["env"]),
                  ("gpt-mid:4:2099-01-01:0", "free", False), "  keeping its vendor arm, shape and --on here")
        finally:
            for p in stub_links:
                os.unlink(p)
            os.unlink(table)
            if old_brl is None:
                os.environ.pop("BUILD_REVIEW_LOG", None)
            else:
                os.environ["BUILD_REVIEW_LOG"] = old_brl
            os.remove(vblog)
            set_prev(outcome="stopped", gate="G1r", session=SID)
            with open(rec, "w") as f:
                json.dump({"branch": tree().branch, "repo": R, "brief": "docs/handoff/2026-10-31-lander.md", "started": 1}, f)
    finally:
        m.HERE = stub
    clear_store()
    pr("clean")
    os.environ["STUB_RC"] = "1"
    rc, words = verb("round", "--worktree", W)
    del os.environ["STUB_RC"]
    check((rc, entry().get("rounds", 0), entry().get("hold"), labels()), (3, 0, None, []),
          "dispatch refused the round: the round and the hold given back")
    check("round_at" in entry(), False, "  and its `round_at` cleared with the refund")
    with_brief = head()
    git(W, "rm", "-q", "docs/handoff/2026-10-31-lander.md")
    git(W, "commit", "-q", "-m", "curated: handoff brief dropped")
    set_prev(outcome="stopped", gate="G1r", session=SID)
    clear_store()
    pr("clean")
    if os.path.exists(os.path.join(T, "round.json")):
        os.remove(os.path.join(T, "round.json"))
    rc, words = verb("round", "--worktree", W)
    check((rc, "no committed docs/handoff/" in words, entry().get("rounds", 0), entry().get("hold"), labels(),
           os.path.exists(os.path.join(T, "round.json"))),
          (m.DEAD_ROAD_RC, True, 0, None, [], False),
          "a curated branch with no docs/handoff/ brief: refused before dispatch (whose direct road would queue it "
          "and exit 0), nothing spent, no hold, dispatch never called")
    rc, words = verb("round", "--worktree", W, "--dry")
    check((rc, "no committed docs/handoff/" in words), (m.DEAD_ROAD_RC, True), "  and its dry run says the same: a dead road, raised once")
    m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(rounds=1))
    rc, words = verb("round", "--worktree", W)
    check((rc, entry().get("rounds"), entry().get("hold"), labels()), (m.STUCK_RC, 1, None, []),
          "  its one round already spent: stuck, the cap read before the brief (the S5 landing's review, round 2)")
    check(verb("round", "--worktree", W, "--dry")[0], m.STUCK_RC, "  and dry the same")
    git(W, "reset", "-q", "--hard", with_brief)
    set_prev(outcome="stopped", gate="G1r", session=SID)
    clear_store()
    pr("clean")
    m.HERE = os.path.join(T, "no-such-bin")
    try:
        rc, words = verb("round", "--worktree", W)
    finally:
        m.HERE = stub
    check((rc, "dispatch did not start" in words, entry().get("rounds", 0), entry().get("hold"), labels()),
          (3, True, 0, None, []), "dispatch cannot be started (OSError): round and hold given back, never exit 1")
    clear_store()
    pr("clean")
    if os.path.exists(os.path.join(T, "round.json")):
        os.remove(os.path.join(T, "round.json"))
    real_disp_s, real_floor_s = m.ROUND_DISPATCH_S, m.ROUND_FLOOR_S
    m.ROUND_DISPATCH_S, m.ROUND_FLOOR_S = 0.15, 0.15
    os.environ["STUB_SLEEP"] = "0.45"
    try:
        rc, words = verb("round", "--worktree", W)
    finally:
        m.ROUND_DISPATCH_S, m.ROUND_FLOOR_S = real_disp_s, real_floor_s
        os.environ.pop("STUB_SLEEP", None)
    h_unconf = entry().get("hold") or {}
    check((rc, "not confirmed" in words, entry().get("rounds"), h_unconf.get("reason"), h_unconf.get("started"),
           "lander-hold" in labels()), (0, True, 1, "round", False, True),
          "detached dispatch past the timeout: exit 0 not confirmed, round spent, hold kept unstarted")
    wait_end = time.time() + 5
    while not os.path.exists(os.path.join(T, "round.json")) and time.time() < wait_end:
        time.sleep(0.05)
    check(os.path.exists(os.path.join(T, "round.json")) and dispatched()["argv"][0] == tree().branch, True,
          "  dispatch was not killed mid-put and finished on its own")
    check(verb("settle", "--worktree", W)[0], 3, "  settle leaves the unstarted round hold to its round's pr ready")
    PR["labels"] = []
    check((verb("readied", "--worktree", W)[0], entry().get("hold")), (0, None),
          "  readied clears the unstarted round hold once pr ready took the label off")
    clear_store()
    pr("clean", draft=True)
    check((verb("round", "--worktree", W)[0], labels()), (0, []), "a draft PR: dispatched, nothing to hold")
    check((entry().get("rounds"), entry().get("hold"), isinstance(entry().get("round_at"), float)), (1, None, True),
          "  rounds spent and `round_at` written with no hold: the tick reads the round out by its time alone")
    k_ra = m.lander_key(tree().primary, tree().branch)
    for bad_ra in ("x", None, -1, True, 1.7e12, float("inf"), float("nan")):
        m.lander_update(k_ra, lambda e, v=bad_ra: e.update(round_at=v), replace=True)
        check(m.entry_problem(entry()) is not None, True,
              "  a `round_at` of %r no writer makes: the entry does not read (narrows)" % (bad_ra,))
    m.lander_update(k_ra, lambda e: e.update(round_at=time.time()), replace=True)
    old_d = {"gone/b": {"rounds": 0, "round_at": time.time() - 30 * 86400,
                        "refusals": {"last": "2020-01-01T00:00:00"}},
             "gone/c": {"rounds": 0, "refusals": {"last": "2020-01-01T00:00:00"}}}
    m.prune_entries(old_d)
    check(list(old_d), ["gone/b"], "  an entry holding a `round_at` is never pruned, as one holding a hold (its twin without is)")
    clear_store()
    pr("clean")
    if os.path.exists(os.path.join(T, "round.json")):
        os.remove(os.path.join(T, "round.json"))
    real_hold = m.road_hold

    def hold_raises(t_, reason):
        raise RuntimeError("boom after the spend")
    m.road_hold = hold_raises
    raised = None
    try:
        verb("round", "--worktree", W)
    except RuntimeError as x:
        raised = str(x)
    finally:
        m.road_hold = real_hold
    check((raised, entry().get("rounds", 0), "round_at" in entry(), os.path.exists(os.path.join(T, "round.json"))),
          ("boom after the spend", 0, False, False),
          "a raise between the spend and dispatch's start: the round given back, no `round_at`, nothing dispatched")
    clear_store()
    finish_loop("clean")
    check(verb("round", "--worktree", W)[0], 3, "a loop that ended clean: no fix round")
    finish_loop("held")
    set_prev(outcome="stopped", gate="G4", session=SID)
    check(verb("round", "--worktree", W)[0], 3, "a G4 stop: no fix round")
    set_prev(outcome="stopped", gate="G1r", session=SID)
    set_automerge(BAD_AM)
    check(verb("round", "--worktree", W)[0], m.DEAD_ROAD_RC, "automerge.yml without lander-hold: DEAD_ROAD_RC")
    set_automerge(GOOD_AM)
    saved = open(rec).read()
    os.remove(rec)
    set_prev(outcome="stopped", gate="G1r", session=SID, **{"from": "otherhost"})
    rc, words = verb("round", "--worktree", W)
    check((rc, "holds the build's run record" in words), (3, True),
          "a finish claimed from another host, no build record here: the round waits, never a plain dispatch (round 1)")
    with open(rec, "w") as f:
        f.write(saved)
    set_prev(outcome="stopped", gate="G1r", session=SID)
    os.environ["CLAUDE_UNATTENDED"] = "1"
    check(verb("round", "--worktree", W)[0], 2, "round from an unattended caller: refused (exit 2)")
    check(verb("hold", "--worktree", W, "--head", head(), "--reason", "refinish", "--started")[0], 2,
          "  and hold, whose record settle acts on")
    del os.environ["CLAUDE_UNATTENDED"]
finally:
    git(W, "reset", "-q", "--hard", round_base)
    m.HERE = real_here
    os.environ.pop("DISPATCH_TASK", None)
    if os.path.exists(rec):
        os.remove(rec)
clear_store()
PR.clear()

print("overhead S12: --by lander --road limit on a locally curated unpushed stop (end_tip)")
saved_head = head()
s12_base = git(W, "ls-remote", "origin", "refs/heads/" + tree().branch).split()[0]
try:
    # origin stays at s12_base while the stopped /finish rewrote HEAD onto a diverged squash commit (end_tip)
    git(W, "reset", "-q", "--hard", s12_base + "~1")
    git(W, "commit", "-q", "--allow-empty", "-m", "curated: squashed for landing")
    curated_tip = head()
    check(m.is_ancestor(W, s12_base, curated_tip) or m.is_ancestor(W, curated_tip, s12_base), False,
          "fixture: origin's pre-curation tip and the worktree's curated end_tip diverge")
    set_prev(tip=s12_base, end_tip=curated_tip, outcome="stopped", gate="no-landing", account="acct-pro")
    set_last("no-landing", "You've hit your 5-hour limit · resets 9pm")
    t_s12 = tree()
    check(m.moved_since_stop(t_s12, m.read_state(t_s12), "limit"), None,
          "moved_since_stop: locally curated end_tip is the stop's own work, not post-stop commits")
    a_lander = argparse.Namespace(by="lander", road="limit", rule="A", dry=False, queue=None, on=None)
    check(m.tip_gate(t_s12, a_lander, follow=False), None,
          "tip_gate: --by lander passes on a diverged local end_tip when origin still holds stop.tip")
    a_chain = argparse.Namespace(by="chain", road=None, rule="A", dry=False, queue=None, on=None)
    check("neither holds the other" in (m.tip_gate(tree(), a_chain, follow=True) or ""), True,
          "  while --by chain still refuses the diverged unpushed rewrite")
    # a commit added after end_tip, or origin moving past stop.tip, is still refused
    git(W, "commit", "-q", "--allow-empty", "-m", "post-stop work")
    check("past the stop's tip" in str(m.moved_since_stop(tree(), m.read_state(tree()), "limit") or ""), True,
          "  commits past end_tip: refused by moved_since_stop")
    git(W, "reset", "-q", "--hard", curated_tip)
    set_prev(tip="1" * 40, end_tip=curated_tip, outcome="stopped", gate="no-landing", account="acct-pro")
    check("neither holds the other" in (m.tip_gate(tree(), a_lander, follow=False) or ""), True,
          "  origin moved independently of stop.tip: refused by tip_gate")
    # Finding 1: road_stop unwraps prev_stop after a non-lander REFUSED_GATES attempt
    set_prev(tip=curated_tip, outcome="never-started", gate="refused", account="acct-alt", by="chain",
             prev_stop={"session": SID, "tip": s12_base, "end_tip": curated_tip, "by": "handed", "rule": "A",
                        "account": "acct-pro", "ended": "2026-11-13T10:00:00+00:00", "outcome": "stopped", "gate": "no-landing"})
    check(m.road_stop(m.read_state(tree()), {})["account"], "acct-pro",
          "  road_stop unwraps prev_stop past a non-lander refused attempt")
    # Finding 7: local_curated_stop + tip_gate pass when remote == '' (never pushed) and when stop.tip was ahead of origin before rebase
    set_prev(tip=curated_tip, outcome="stopped", gate="no-landing", account="acct-pro")
    check(m.local_curated_stop(tree(), ""), True,
          "  local_curated_stop: never-pushed branch (remote == '') stays local rather than pushing unreviewed commits")
    git(W, "reset", "-q", "--hard", s12_base)
    git(W, "commit", "-q", "--allow-empty", "-m", "ahead of origin before curate")
    ahead_tip = head()
    git(W, "reset", "-q", "--hard", s12_base + "~1")
    git(W, "commit", "-q", "--allow-empty", "-m", "curated from ahead-of-origin tip")
    rebased_cur = head()
    set_prev(tip=ahead_tip, end_tip=rebased_cur, outcome="stopped", gate="no-landing", account="acct-pro")
    check((m.local_curated_stop(tree(), s12_base), m.tip_gate(tree(), a_lander, follow=False)), (True, None),
          "  local_curated_stop + tip_gate: ahead-of-origin stop.tip rebased locally passes without ORIGIN_RC")
finally:
    git(W, "reset", "-q", "--hard", saved_head)
    clear_store()

print("never-block S2: the lookout restarts no landing (R2's question, read from keel)")
import ast  # noqa: E402
with open(os.path.join(B, "..", "..", "keel", "bin", "keel")) as f:
    keel_src = f.read()
lookouts = {n.name: ast.get_source_segment(keel_src, n) or "" for n in ast.parse(keel_src).body
            if isinstance(n, ast.FunctionDef) and n.name.startswith("lookout")}
check(sorted(n for n, src in lookouts.items() if "autofinish-run" in src or "autofinish_run" in src), [],
      "no keel lookout function starts autofinish-run: an answer relaunches no stopped landing")
check("--beside" in lookouts.get("lookout_spawn", "") + lookouts.get("lookout_start", ""), True,
      "  an answer on a branch no session holds is seeded beside it (lookout_start), a build, never the landing")

print("never-block S2: `lander wait` and the unblocked road")
clear_store()
saved_wait_head = head()
os.makedirs(os.path.join(W, "docs"), exist_ok=True)
with open(os.path.join(W, "docs", "wait.md"), "w") as f:
    f.write("# Waits\n\n1. **D1 — one**\n  - A — a\n\n  ➤ Answer:\n\n2. **D2 — two**\n  - A — a\n\n  ➤ Answer:\n")
with open(os.path.join(W, "docs", "prose.md"), "w") as f:
    f.write("# Prose\n\nSee D2 of the old memo.\n")
with open(os.path.join(W, "docs", "unmarked.md"), "w") as f:
    f.write("# Unmarked\n\n**D3 — no list marker**\n- A — a\n\n➤ Answer:\n")
with open(os.path.join(W, "docs", "fenced.md"), "w") as f:
    f.write("# Fenced\n\nAn example:\n\n```\n2. **D2 — an example item**\n```\n")
git(W, "add", "docs/wait.md", "docs/prose.md", "docs/unmarked.md", "docs/fenced.md")
git(W, "commit", "-q", "-m", "a doc with two items")
ANSWERED = os.path.join(T, "item-answered")
UNREAD = os.path.join(T, "item-unread")
with open(os.path.join(T, "item_stub.py"), "w") as f:
    f.write("import os, json\n"
            "def answered(task, ask):\n"
            "    with open(os.environ['ITEM_STUB_LOG'], 'a') as f:\n"
            "        f.write(json.dumps([task, ask]) + '\\n')\n"
            "    if os.path.exists(%r):\n"
            "        return None\n"
            "    return os.path.exists(%r)\n" % (UNREAD, ANSWERED))
os.environ["AUTOFINISH_ITEM_ANSWERED"] = os.path.join(T, "item_stub.py")
os.environ["ITEM_STUB_LOG"] = os.path.join(T, "item-stub.log")
SID_W = str(uuid.uuid4())
os.environ["CLAUDE_CODE_SESSION_ID"] = SID_W
PR.clear()   # no open PR: a road takes no hold (S5), so the start reads the road alone
armed = patch.multiple(m, lander_armed=lambda road=None: None, roads_dead=lambda p: None)
set_prev(session=SID_W, ended=None, outcome=None, gate=None)
with armed:
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")[0], 0, "an item wait on an armed host: exit 0")
    clear_store()
    set_prev(session=SID_W)
    check((verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")[0], entry().get("wait")), (3, None),
          "no run going on the worktree (a typed /finish here): exit 3, nothing written, the lander's line stays")
    set_prev(session=str(uuid.uuid4()), ended=None, outcome=None, gate=None)
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")[0], 3,
          "  nor for a run of another session than the caller's")
    set_prev(session=SID_W, ended=None, outcome=None, gate=None)
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "./docs/wait.md#D2")[0], 2,
          "an item's doc spelt otherwise than git names it: exit 2 (one key, one reader's spelling)")
    check((verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2", "--dry")[0], entry().get("wait")),
          (2, None), "`lander wait --dry`: exit 2, nothing written (another verb's flag)")
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/prose.md#D2")[0], 2,
          "a doc that names the id in prose only, no item of it: exit 2")
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/fenced.md#D2")[0], 2,
          "an item header inside a fenced example only: exit 2, no item keel reads (the fix round)")
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/unmarked.md#D3")[0], 0,
          "an item header with no list marker (`**D3 — …**`, keel's ITEM_RE reads it): recorded (round 1)")
    clear_store()
    t_r = tree()
    m.lander_update(m.lander_key(t_r.primary, t_r.branch), lambda e: e.update(wait={"on": "x", "key": "k"}), replace=True)
    check(judge("sweep")[0], 3, "a wait in a shape no writer makes: the store's entry does not read")
    check(verb("reset", "--worktree", W)[0], 0, "  `lander reset` on it")
    check(("wait" in entry(), judge("sweep")[1].startswith("the lander's store")), (False, False), "  drops it: the entry reads again")
with patch.multiple(m, lander_armed=lambda road=None: "the relaunch gate is off", roads_dead=lambda p: None):
    clear_store()
    rc, said = verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")
    check((rc, m.WAIT_RECORDED in said, entry().get("wait")), (3, False, None),
          "not armed: exit 3, no recorded line, nothing written — the stop keeps the lander's line")
with armed:
    clear_store()
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D9")[0], 2, "an item HEAD's doc does not name: exit 2")
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md")[0], 2, "an item without its #D<n>: exit 2")
    check(verb("wait", "--worktree", W, "--on", "item")[0], 2, "--on without --what: exit 2")
    set_prev(session=SID_W, ended=None, outcome=None, gate=None, hold="mode ask holds it")
    rc, said = verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")
    check((rc, m.WAIT_RECORDED in said), (3, False), "a held launch's stop: exit 3, the lander's line stays")
    set_prev(session=SID_W, ended=None, outcome=None, gate=None)
    rc, said = verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")
    w = entry().get("wait") or {}
    check((rc, said.startswith(m.WAIT_RECORDED)), (0, True), "a stop's item wait: recorded, its success line first")
    check((w.get("key"), w.get("tip"), w.get("session")), ("item:docs/wait.md#D2", head(), SID_W),
          "  keyed by the item, at HEAD, under the finishing session")

print("  the road judges the stop the wait is its own")
stop_tip = head()
set_prev(session=SID_W, tip=stop_tip, outcome="stopped", gate="G4")
check(judge("lander", "unblocked")[0], 3, "an item not answered on origin's branch: a wait (exit 3)")
check(m.OWNER_MOVE in judge("lander", "unblocked")[1], True, "  marked as the owner's move not made yet (no 3 h card)")
open(UNREAD, "w").close()
rc, said = judge("lander", "unblocked")
check((rc, "did not run" in said, m.OWNER_MOVE in said), (3, True, False),
      "a reader that could not read (None): a wait the 3 h bound cards, never the owner's move (round 1)")
os.remove(UNREAD)
import importlib.util  # noqa: E402
sys.path.insert(0, os.path.join(B, "..", "..", "helm", "bin"))
_spec = importlib.util.spec_from_file_location("asklib_for_unread", os.path.join(B, "..", "..", "helm", "bin", "asklib.py"))
asklib_u = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(asklib_u)
nowhere = {"repo": os.path.join(T, "no-such-repo"), "branch": "b"}
nowhere_ask = {"doc": os.path.join(T, "no-such-repo", "d.md"), "ref": "d.md#D1", "ask_head": "0" * 40}
check((asklib_u.ask_answered(nowhere, nowhere_ask), asklib_u.ask_answered(nowhere, nowhere_ask, unread=None)), (False, None),
      "  asklib.ask_answered: a read that fails says False by default, the unread value the road passes (None) when asked")
ER = os.path.join(T, "edit-repo")
os.makedirs(os.path.join(ER, "docs"))


def eg(*a):
    return subprocess.run(["git", "-C", ER, *a], capture_output=True, text=True, check=True).stdout.strip()


eg("init", "-q", "-b", "main")
eg("checkout", "-q", "-b", "claude/x/2026-11-30-t")
EDOC = "# Waits\n\n## Decisions\n\n1. **D1 — one**\n  - A — alpha\n  - B — beta\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n%s\n## Open feedback\n"


def eput(text, msg):
    with open(os.path.join(ER, "docs", "w.md"), "w") as f:
        f.write(text)
    eg("add", "docs/w.md")
    eg("commit", "-q", "-m", msg)
    return eg("rev-parse", "HEAD")


e_t0 = eput(EDOC % "", "asked")
e_task = {"repo": ER, "branch": "claude/x/2026-11-30-t"}
e_ask = {"doc": os.path.join(ER, "docs", "w.md"), "ref": "docs/w.md#D1", "ask_head": e_t0}
eg("update-ref", "refs/remotes/origin/claude/x/2026-11-30-t", eput(EDOC % "\n  A\n", "answered"))
eg("reset", "-q", "--hard", e_t0)
check(asklib_u.ask_answered(e_task, e_ask, unread=None), True, "  asklib: origin answers, the worktree at the asked head: answered")
e_c1 = eput((EDOC % "").replace("beta", "gamma"), "options edited")
eg("update-ref", "refs/remotes/origin/claude/x/2026-11-30-t", eput((EDOC % "\n  A\n").replace("beta", "gamma"), "answered"))
eg("reset", "-q", "--hard", e_c1)
check((asklib_u.ask_answered(e_task, e_ask), asklib_u.ask_answered(e_task, e_ask, unread=None)), (False, None),
      "  a local commit edited the question, then origin answered: unread for the road (a 3 h card), never the owner's "
      "move (the finish review's round 2); False as before by default")
with open(os.path.join(W, "docs", "wait.md"), "a") as f:
    f.write("  B\n")
rc, said = judge("lander", "unblocked")
check((rc, "uncommitted" in said, m.OWNER_MOVE in said), (3, True, False),
      "an answer typed in the worktree, not committed: a wait the 3 h bound raises, never a restart")
git(W, "checkout", "-q", "--", "docs/wait.md")
check("not answered" in judge("lander", "unblocked")[1], True, "  saying so")
open(ANSWERED, "w").close()
check(judge("lander", "unblocked"), (0, ""), "the item answered: the road holds")
with open(os.environ["ITEM_STUB_LOG"]) as f:
    task, ask = json.loads(f.read().splitlines()[-1])
check((task["branch"], ask["ref"], ask["ask_head"]), (tree().branch, "docs/wait.md#D2", stop_tip),
      "  the reader asked for the waited item, from the wait's own tip")
set_prev(session=str(uuid.uuid4()), tip=stop_tip, outcome="stopped", gate="G4")
check(judge("lander", "unblocked")[0], m.DEAD_ROAD_RC, "a stop the wait is not its own (another session's): dead, the owner's")
set_prev(session=SID_W, tip=stop_tip, outcome="stopped", gate="G4", hold="the keel holds it (--hold)")
check(judge("lander", "unblocked")[0], m.DEAD_ROAD_RC, "a held launch's stop: dead (the owner's tap)")
set_prev(session=SID_W, tip=stop_tip, outcome="stopped", gate="G11")
check(judge("lander", "unblocked")[0], m.DEAD_ROAD_RC, "a G11 stop: dead (the owner's)")
set_prev(session=SID_W, tip=stop_tip, outcome="stopped", gate="G4")
with open(os.path.join(W, "docs", "wait.md"), "a") as f:
    f.write("  B\n")
git(W, "commit", "-q", "-am", "the owner's answer")
check(judge("lander", "unblocked"), (0, ""), "HEAD past the stop by the answer's commit alone (the waited doc): passes")
with open(os.path.join(W, "other.txt"), "w") as f:
    f.write("more\n")
git(W, "add", "other.txt")
git(W, "commit", "-q", "-m", "other work")
rc, said = judge("lander", "unblocked")
check((rc, "more than docs/wait.md's answer" in said), (3, True), "every other commit since the stop still refuses")
git(W, "reset", "-q", "--hard", stop_tip)
with open(os.path.join(W, "docs", "wait.md")) as f:
    doc_text = f.read()
with open(os.path.join(W, "docs", "wait.md"), "w") as f:
    f.write(doc_text.replace("# Waits", "# Waits, a plan changed") + "  B\n")
git(W, "commit", "-q", "-am", "the answer and a plan edit")
rc, said = judge("lander", "unblocked")
check((rc, "changed outside its D-list" in said), (3, True), "  a commit on the waited doc that edits its plan too: refused")
git(W, "reset", "-q", "--hard", stop_tip)
with open(os.path.join(W, "docs", "wait.md"), "w") as f:
    f.write(doc_text.replace("  ➤ Answer:\n\n2.", "  ➤ Answer:\n  A\n\n2.") + "  B\n")
git(W, "commit", "-q", "-am", "one Save answers D1 and D2")
check(judge("lander", "unblocked"), (0, ""), "  one commit answering the waited item and another (one keel Save): passes")
reopen_doc = ("# Doc\n\n## Decisions\n\n- **D1 — Which road**\n  - A — the first road\n  - B — the second road\n\n"
              "  ➤ Answer:\n  A\n\n  > **Reopened.** the first road needs a host; the owner's new Answer, please\n\n"
              "## After\n\nText.\n")
with open(os.path.join(W, "docs", "reopen.md"), "w") as f:
    f.write(reopen_doc)
git(W, "add", "docs/reopen.md")
git(W, "commit", "-q", "-m", "a box a session reopened")
check(m.keel_item_answered(tree(), "docs/reopen.md", "D1"), False,
      "keel's reading: a filled box a session reopened (`> **Reopened.**`) is open, as G4 counts it (round 2)")
with open(os.path.join(W, "docs", "reopen.md"), "w") as f:
    f.write(reopen_doc.replace("  > **Reopened.** the first road needs a host; the owner's new Answer, please\n\n", ""))
git(W, "commit", "-q", "-am", "the box alone")
check((m.keel_item_answered(tree(), "docs/reopen.md", "D1"), m.keel_item_answered(tree(), "docs/reopen.md", "D7"),
       m.keel_item_answered(tree(), "docs/none.md", "D1")), (True, None, None),
      "  the box alone reads answered; an item or a doc keel does not find reads None, a wait")
git(W, "reset", "-q", "--hard", stop_tip)
fenced_was = "# Doc\n\n1. **D1 — one**\n```\n# a shell comment\n```\n  ➤ Answer:\n\nAfter.\n"
check(m.outside_dlist(fenced_was) == m.outside_dlist(fenced_was.replace("➤ Answer:\n", "➤ Answer:\n  A\n")), True,
      "  a `#` line inside a fenced block in an item is no heading: an answer below it stays inside the item (round 1)")
for marker in ("### Open feedback", "## Feedback from the owner", "## 2. Open feedback"):
    fb_was = "# Doc\n\n1. **D1 — one**\n  ➤ Answer:\n\n%s\n\n" % marker
    check(m.outside_dlist(fb_was) == m.outside_dlist(fb_was.replace("➤ Answer:\n", "➤ Answer:\n  A\n") + "a note\n"),
          True, "  feedback under keel's marker %r rides with the answer (the fix round)" % marker)
fb_was = "# Doc\n\n1. **D1 — one**\n  ➤ Answer:\n\n### Open feedback\n\n## After\n\nText.\n"
check(m.outside_dlist(fb_was) == m.outside_dlist(fb_was + "more plan\n"), False,
      "  the feedback section ends at the next heading: plan text after it is outside the D-list")
# course-priority-steps D1-A: one Save carries the answer and a changed Priority switch, written by keel's own set_priority
keel_m = m.common.load_source("keel_for_priority", str(m.common.tool("keel")))
with_priority = lambda text, word: "\n".join(keel_m.set_priority(text.split("\n"), word))
with_answer = lambda text: text.replace("➤ Answer:\n", "➤ Answer:\n  A\n")
for shape, top_lines in (("a Status paragraph", "# Doc\n\nStatus: building\nVerdict: firm\n\n"), ("a listed Status", "# Doc\n\n- Status: building\n"),
                   ("no Status", "# Doc\nWords.\n\n")):
    pr_was = top_lines + "## Decisions\n\n1. **D1 — one**\n  ➤ Answer:\n\n## Plan\n\nPriority: low\n"
    high = with_priority(pr_was, "high")
    check((high != pr_was, m.answers_only(pr_was, with_answer(high)), m.answers_only(high, with_answer(with_priority(high, "force"))),
           m.answers_only(high, with_answer(with_priority(high, "normal")))), (True, True, True, True),
          "  %s: a Priority line set, changed or taken out beside the answer rides with it" % shape)
    check([m.answers_only(pr_was, with_answer(x)) for x in (high.replace("# Doc", "# Doc, a plan changed"), high.replace("## Plan\n", "## Plan\nmore\n"),
                                                         high.replace("Priority: low", "Priority: force"), high.replace("## Plan\n\n", "## Plan\n"))],
          [False] * 4, "  any other edit beside it still refuses: the title, the plan, a Priority line that is no header's, a blank below the header")
check(m.answers_only("# Doc\nWords.\n\n## A\n", "# Doc\n\nWords.\n\n## A\n"), False, "  a blank line alone in the header, no Priority changed: refused as before")
with open(os.path.join(W, "docs", "wait.md"), "w") as f:
    f.write(with_priority(doc_text, "high") + "  B\n")
git(W, "commit", "-q", "-am", "one Save answers D2 and sets the priority")
check(judge("lander", "unblocked"), (0, ""), "  the waited item's answer and a changed priority in one commit: the landing restarts")
git(W, "reset", "-q", "--hard", stop_tip)
fetched = []
fake_asklib = type(sys)("asklib")
fake_asklib.ask_answered = lambda task, ask, **kw: fetched.append(kw.get("fetch"))
t_dry = tree()
t_dry.dry_pred = True
stub_was = os.environ.pop("AUTOFINISH_ITEM_ANSWERED")
with patch.dict(sys.modules, {"asklib": fake_asklib}):
    m.item_answered(t_dry, {"on": "item", "what": "docs/wait.md#D2", "key": "item:docs/wait.md#D2"})
    m.item_answered(tree(), {"on": "item", "what": "docs/wait.md#D2", "key": "item:docs/wait.md#D2"})
os.environ["AUTOFINISH_ITEM_ANSWERED"] = stub_was
check(fetched, [False, True], "the item reader fetches nothing for a --dry judgement, and fetches otherwise (the fix round)")
git(W, "reset", "-q", "--hard", stop_tip)
with open(os.path.join(W, "own.txt"), "w") as f:
    f.write("the stopped run's own commit\n")
git(W, "add", "own.txt")
git(W, "commit", "-q", "-m", "the stopped run's learnings")
run_tip = head()
with open(os.path.join(W, "docs", "wait.md"), "a") as f:
    f.write("  B\n")
git(W, "commit", "-q", "-am", "the owner's answer")
set_prev(session=SID_W, tip=stop_tip, end_tip=run_tip, outcome="stopped", gate="G4")
check(judge("lander", "unblocked"), (0, ""), "a stop that committed past its start (end_tip): the answer is judged from there")
git(W, "reset", "-q", "--hard", stop_tip)
with open(os.path.join(W, "docs", "stop-ask.md"), "w") as f:
    f.write("the stop's own ask doc\n")
git(W, "add", "docs/stop-ask.md")
git(W, "commit", "-q", "-m", "the stop's ask doc, before its wait")
wait_tip = head()
set_prev(session=SID_W, tip=stop_tip, outcome="stopped", gate="G4")
was_wait = dict(entry()["wait"])
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(wait=dict(e["wait"], tip=wait_tip)))
with open(os.path.join(W, "docs", "wait.md"), "a") as f:
    f.write("  B\n")
git(W, "commit", "-q", "-am", "the owner's answer")
check(judge("lander", "unblocked"), (0, ""),
      "a stop that committed before its wait, no end_tip: the answer is judged from the wait's tip (PR 972's review)")
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(wait=was_wait))
git(W, "reset", "-q", "--hard", stop_tip)
set_prev(session=SID_W, tip=stop_tip, outcome="stopped", gate="G4")
print("  an answer made on GitHub, on origin's branch alone")
saved_origin = git(W, "ls-remote", "origin", "refs/heads/" + tree().branch).split()[0]
with open(os.path.join(W, "docs", "wait.md"), "a") as f:
    f.write("  B\n")
git(W, "commit", "-q", "-am", "the owner's answer on GitHub")
answer = head()
subprocess.run(["git", "-C", W, "send-pack", "--force", os.path.join(T, "origin.git"), "+HEAD:refs/heads/" + tree().branch],
               capture_output=True, check=True)
git(W, "update-ref", "refs/remotes/origin/" + tree().branch, answer)
git(W, "reset", "-q", "--hard", stop_tip)
t_o = tree()
t_o.lander_wait = m.lander_read()[m.lander_key(t_o.primary, t_o.branch)]["wait"]
a_unb = argparse.Namespace(by="lander", road="unblocked", rule="C", dry=False, queue=None, on=None)
check(m.unblocked_follow(t_o, a_unb), True, "origin ahead by the answer's commit alone: the gate may fast-forward the tree")
check(m.unblocked_follow(t_o, argparse.Namespace(by="lander", road="stand", rule="C", dry=False, queue=None, on=None)), False,
      "  never for another road")
check(bool(m.tip_gate(t_o, a_unb, follow=m.unblocked_follow(t_o, a_unb))) and head() == answer, True,
      "  the gate moves HEAD to the answer and stops; the next tick starts on it")
check(judge("lander", "unblocked"), (0, ""), "  where the road then holds")
git(W, "reset", "-q", "--hard", stop_tip)
with open(os.path.join(W, "other.txt"), "w") as f:
    f.write("more\n")
git(W, "add", "other.txt")
git(W, "commit", "-q", "-m", "other work on GitHub")
git(W, "update-ref", "refs/remotes/origin/" + tree().branch, head())
git(W, "reset", "-q", "--hard", stop_tip)
check(m.unblocked_follow(tree(), a_unb), False, "  origin ahead by any other commit: no fast-forward (the sweep's)")
subprocess.run(["git", "-C", W, "send-pack", "--force", os.path.join(T, "origin.git"), "+%s:refs/heads/%s" % (saved_origin, tree().branch)],
               capture_output=True, check=True)
git(W, "update-ref", "refs/remotes/origin/" + tree().branch, saved_origin)
rc, err = start("lander", road="unblocked")
check(rc, 0, "the unblocked start runs")
check((entry().get("waits"), (entry().get("spent") or {}).get("wait")), ({"item:docs/wait.md#D2": 1}, "item:docs/wait.md#D2"),
      "  its spend counts this wait, never the branch")
os.environ["CLAUDE_CODE_SESSION_ID"] = state()["session"]   # the restart's own session, its run going
spent_entry = json.loads(json.dumps(entry()))
with armed:
    rc, said = verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D1")
check((rc, said.startswith(m.WAIT_RECORDED)), (0, True), "the restart stops on another item: recorded")
check(entry().get("waits"), {}, "  the restart got past D2: its spent count is dropped (the finish review's round 1)")
end_run(gate="G4", session=state()["session"])
check(judge("lander", "unblocked"), (0, ""), "  and that wait gets its own restart")
m.write_state(tree(), dict(state(), ended=None, outcome=None))
with armed:
    rc, said = verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")
check((rc, said.startswith(m.WAIT_RECORDED), entry().get("state")), (0, True, None),
      "  a later stop on D2 after a different wait: a new wait, recorded, never stuck by the old count")


def back_to_spent(e):
    e.clear()
    e.update(spent_entry)


m.lander_update(m.lander_key(tree().primary, tree().branch), back_to_spent)
with armed:
    rc, said = verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")
check((rc, m.WAIT_RECORDED in said, entry().get("state")), (m.STUCK_RC, False, "stuck"),
      "a restart that stops again on the same wait: STUCK_RC, the key stuck, the lander's line stays")
end_run(gate="G4", session=state()["session"])
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.update(state=None, wait=dict(
    e["wait"], key="item:docs/wait.md#D2", what="docs/wait.md#D2")))
check(judge("lander", "unblocked")[0], m.STUCK_RC, "  the road on a spent wait: STUCK_RC (the tick sets it stuck)")

print("  main's red is main-red's shared card, never a wait (the port onto main-red, 2026-12-15)")
clear_store()
os.environ["CLAUDE_CODE_SESSION_ID"] = SID_W
set_prev(session=SID_W, ended=None, outcome=None, gate=None)
with armed:
    # argparse refuses a choice outside WAIT_ONS by SystemExit(2), which in-process would end this file: read its code
    try:
        rc, said = verb("wait", "--worktree", W, "--on", "main", "--what", "check")
    except SystemExit as exc:
        rc = exc.code
check((rc, entry().get("wait")), (2, None),
      "`lander wait --on main`: exit 2, nothing written — a red main waits on main_red.py's card and its main-red road")
with armed:
    check(verb("wait", "--worktree", W, "--on", "item", "--what", "docs/wait.md#D2")[0], 0, "an item wait: recorded")
set_prev(session=SID_W, tip=head(), outcome="stopped", gate="G4")
with open(os.path.join(W, "other.txt"), "w") as f:
    f.write("later\n")
git(W, "add", "other.txt")
git(W, "commit", "-q", "-m", "a later commit")
m.lander_update(m.lander_key(tree().primary, tree().branch), lambda e: e.pop("wait", None) and None)
rc, said = judge("lander", "unblocked")
check((rc, "no wait was recorded" in said), (m.DEAD_ROAD_RC, True),
      "  no wait recorded, HEAD past the stop's tip: the dead refusal, never a plain wait (the fix round)")
git(W, "reset", "-q", "--hard", saved_wait_head)
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
for k in ("AUTOFINISH_ITEM_ANSWERED", "ITEM_STUB_LOG"):
    os.environ.pop(k, None)   # the later cases read the real item reader, never this block's stand-in
if os.path.exists(ANSWERED):
    os.remove(ANSWERED)
clear_store()

print("queue-claim-dead: a run dispatch ended on its lost queue claim lets its tip go again")
clear_store()
os.makedirs(m.RUNS, exist_ok=True)
lost_sid = "c1a1d0ed-0000-0000-0000-000000000001"
lost_rec = os.path.join(m.RUNS, "2026-11-26-lost.%s.json" % lost_sid[:8])


def lost_record(reason, key="end_reason"):
    with open(lost_rec, "w") as f:
        json.dump(dict({"session": lost_sid, "branch": tree().branch, "repo": R, "started": int(time.time()) - 120,
                        "lost_queue": "fleet:repo--lander"}, **{key: reason}), f)


try:
    for key, reason in (("end_reason", "never started: its claim moved (S14)"), ("ending", "never started: its claim moved (S14)")):
        lost_record(reason, key)
        for reply in (None, "", "Now the bundle, the answered item, and the brief."):
            with patch.object(m, "last_reply", return_value=reply):
                got = READ_OUTCOME(tree(), lost_sid, 0)
            label = "%s, %s" % (key, "partial first turn" if reply else "no reply (%r)" % reply)
            check(got[:3], ("never-started", None, m.REFUSED),
                  "read_outcome: lost claim (%s) reads never-started at `refused`" % label)
            check(bool(got[3]), True, "  %s: the refusal keeps its diagnostic lines" % label)
            set_prev(session=lost_sid, outcome=got[0], pr=got[1], gate=got[2])
            check(m.refusal(tree(), state(), "sweep", sent=True), None,
                  "  %s: a requeued claim may start on the same tip" % label)

        # A real stop or a closed reply keeps its outcome even if dispatch lost its claim.
        done = m.common.FINISH_LINES[0]
        for label, reply, expected in (
                ("warning", "⚠ step 4 — open items remain", ("stopped", None, "G4")),
                ("warning before launch", "⚠ step 4 — open items remain\nShipped: merged #42\n" + done,
                 ("stopped", None, "G4")),
                ("launched", "Shipped: merged #42\n" + done, ("launched", 42, None)),
                ("rollback launch", "rollback: revert #42\n" + done, ("launched", 42, None)),
                ("closed stop", "No landing completed.\n" + m.common.WAITING_PREFIX + "resolve the open item",
                 ("stopped", None, "no-landing")),
                ("done without launch", done, ("stopped", None, "no-landing"))):
            with patch.object(m, "last_reply", return_value=reply):
                got = READ_OUTCOME(tree(), lost_sid, 0)
            check(got[:3], expected, "lost claim (%s): %s keeps its outcome" % (key, label))
            set_prev(session=lost_sid, outcome=got[0], pr=got[1], gate=got[2])
            why = m.refusal(tree(), state(), "sweep", sent=True)
            check(bool(getattr(why, "same_tip", False)), True,
                  "  %s: the same tip stays refused" % label)

        # A run that left something behind keeps its stop: text past a closing line, a launch marker with no
        # closing line, a login end, a push of the branch, a moved HEAD (lost-claim-stop's review).
        partial = "Now the bundle, the answered item, and the brief."
        for label, reply, pushed, moved in (
                ("text after a closing line", "Shipped: merged #42\n" + done + "\nOne more note.", None, False),
                ("launch marker, no closing line", "Shipped: merged #42", None, False),
                ("login end", "Not logged in · Please run /login", None, False),
                ("a push of the branch", partial, "abc1234", False),
                ("a moved HEAD", partial, None, True)):
            t = tree()
            if moved:
                t.tip = "0" * 40
            with patch.object(m, "last_reply", return_value=reply), \
                    patch.object(m, "push_sent", return_value=pushed):
                got = READ_OUTCOME(t, lost_sid, 0)
            check(got[:2], ("stopped", None), "lost claim (%s): %s keeps a stop" % (key, label))
            check(got[2] != m.REFUSED, True, "  %s: never read as a refused start" % label)

    lost_record("never started: its claim moved (S14)")
    st = set_prev(session=lost_sid, ended=None, outcome=None, gate=None, pr=None)
    with patch.object(m, "read_outcome", READ_OUTCOME), \
            patch.object(m, "last_reply", return_value="Now the bundle, the answered item, and the brief."), \
            redirect_stdout(io.StringIO()):
        m.record(tree(), st, 0, 1, None, [])
    check((state()["outcome"], state()["gate"]), ("never-started", m.REFUSED),
          "record() persists a partial reply on a lost claim as a refused start")
    check(start("sweep")[0], 0, "  the next start on that unchanged tip succeeds")
    set_prev(session=lost_sid, outcome="never-started", gate=m.REFUSED)
    for by in ("sweep", "typed", "override"):
        check(judge(by), (0, ""), "  the same tip starts again (%s)" % by)
    check(m.refusal(tree(), state(), "sweep", sent=True), None, "  and on the host whose claim of the handed-back entry runs it (sent)")
    # a state written before queue-claim-dead: the gate read `never-started`; its run record says why
    set_prev(session=lost_sid, outcome="never-started", gate="never-started")
    check(judge("sweep"), (0, ""), "an older never-started state on the lost claim's record: the same tip starts again")
    lost_record("idle: no reply in 600 s")
    check(judge("sweep")[0], 3, "  a never-started run with any other end (no reply, a CLI stuck at a dialog): still no retry on the same tip")
    with patch.object(m, "last_reply", return_value=""):
        check(READ_OUTCOME(tree(), lost_sid, 0)[2], "never-started", "  and read_outcome keeps its `never-started` gate")
    with patch.object(m, "last_reply", return_value="Now the bundle, the answered item, and the brief."):
        check(READ_OUTCOME(tree(), lost_sid, 0)[:3], ("stopped", None, "no-landing"),
              "  an ordinary end with a partial reply stays stopped at no-landing")
    os.remove(lost_rec)
    check(judge("sweep")[0], 3, "  a never-started state whose run record is gone: no retry on the same tip, as before")
finally:
    for p in (lost_rec,):
        if os.path.exists(p):
            os.remove(p)
    clear_store()

print("done builds whose own finish never started")


def done_build_cases():
    from pathlib import Path
    t = tree()
    bp = Path(t.state_dir, "build-review.json")
    sp = Path(t.state_dir, m.STATE)
    before = sp.read_bytes() if sp.exists() else None
    br_before = bp.read_bytes() if bp.exists() else None
    QH = m.load_bin("queue_holds.py")
    q = QH.Holds()
    q._got = ([], [], None)
    real_load = m.load_bin

    holds_args = []

    def load(name):
        return argparse.Namespace(Holds=lambda *a: holds_args.append(a) or q, holds_no_step=QH.holds_no_step,
                                  done_held_park=QH.done_held_park) \
            if name == "queue_holds.py" else real_load(name)

    def record(**kw):
        d = {"branch": t.branch, "repo": t.primary, "session": "build-done", "loop_full": True,
             "started": int(time.time()) - 100, "ended": int(time.time()), "tip": head(),
             "outcome": "held", "why": "main moved twice",
             "rounds": [{"tip": head(), "reviewed": head(), "found": 0, "left": 0, "open_s1": 0, "check": "green"}]}
        d.update(kw)
        bp.write_text(json.dumps(d))
        return d

    try:
        sp.unlink(missing_ok=True)
        clear_store()
        pr("clean")
        real_record = m.run_record
        built = {"handed": 1}   # the build's dispatch record: started with the landing switch on (handed)

        def build_record(sid, strict=False):
            return ("p", dict(built)) if sid == "build-done" else real_record(sid, strict=strict)

        with patch.object(m, "load_bin", load), patch.object(m, "run_live", return_value=False), \
                patch.object(m, "_lander", return_value=FakeAf("default")), patch.object(m, "run_record", build_record), \
                patch.object(m.common, "autofinish_landings", return_value={"by": "t"}):
            record()
            check(judge("lander", "done"), (0, ""), "held for main moved twice: the done road starts without a finish stop")
            # dispatch read the switch at the build's start: one started with it off was told its landing is the
            # owner's /finish, whatever the switch says now (the build review, round 2)
            for rec, what in (({"handed": 0}, "started with the switch off"), ({}, "a record with no handed"),
                              (None, "no dispatch record")):
                with patch.object(m, "run_record", return_value=("p", rec) if rec is not None else (None, None)):
                    check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "%s, the switch on now: the owner's /finish" % what)
            # logbook #1816: a vendor build's record never carries handed; the switch on now consents
            with patch.object(m, "run_record", return_value=("p", {"mode": "vendor"})):
                check(judge("lander", "done")[0], 0, "a vendor build's record (no handed), the switch on now: starts")
                with patch.object(m.common, "autofinish_landings", return_value=None):
                    check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "  the switch off: the owner's /finish")
            # the landing review (2026-12-15): judged by the mode the vendor build started in, not today's default
            for rec, what in (({"mode": "vendor", "dispatch_mode": "ask"}, "started in mode ask"),
                              ({"mode": "vendor", "dispatch_mode": "yolo"}, "started in mode yolo"),
                              ({"mode": "vendor", "mode_unread": True}, "its start mode unread")):
                with patch.object(m, "run_record", return_value=("p", rec)):
                    check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "  a vendor build %s, default now: the owner's /finish" % what)
            # logbook #1815: a resumed run's newer record lost handed; the build's own record of the session says it
            older, resumed = {"session": "build-done", "handed": 1}, {"session": "build-done", "resumed_from": "build-done"}
            with patch.object(m, "run_record", return_value=("p", resumed)):
                with patch.object(m, "run_records", return_value=iter([("a", older), ("b", resumed)])):
                    check(judge("lander", "done")[0], 0, "a resumed run's newer record beside the build's handed one: starts")
                with patch.object(m, "run_records", return_value=iter([("b", resumed)])):
                    check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "  a resumed record alone, none handed: the owner's /finish")
            check(holds_args[-1:], [(m.QUEUE,)], "the absence check reads the queue the put goes to (QUEUE)")
            # consent (the build review, round 1): a first landing needs the landing switch or a fix round, in a
            # default branch; a yolo or dnd branch lands by its mode's launch (held_slice), never this road
            with patch.object(m.common, "autofinish_landings", return_value=None):
                check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "the landing switch off: the owner's /finish, not the done road")
                with patch.object(m, "run_record", return_value=("p", {"handed": 1, "fix_round": 1})):
                    check(judge("lander", "done")[0], 0, "  a fix round hands over whatever the switch says: starts")
                with patch.object(m, "run_record", side_effect=PermissionError("unread")):
                    check(judge("lander", "done")[0], 3, "  its run record does not read: waits")
            for af, rc, what in ((FakeAf("yolo"), m.DEAD_ROAD_RC, "a yolo branch"), (FakeAf("dnd"), m.DEAD_ROAD_RC, "a dnd branch"),
                                 (FakeAf("ask"), m.DEAD_ROAD_RC, "an ask branch (the build review, round 1)"),
                                 (FakeAf(None), m.DEAD_ROAD_RC, "no sent task's mode"), (FakeAf(unread=True), 3, "an unread mode")):
                with patch.object(m, "_lander", return_value=af):
                    check(judge("lander", "done")[0], rc, "%s: no done start" % what)
            with patch.object(m, "_lander", return_value=None):
                check(judge("lander", "done")[0], 3, "bin/autofinish will not load: waits")
            # a live session no dispatch record names (an owner's resumed one, idle mid-loop): the build's or the lock's
            with patch.object(m, "_lander", return_value=FakeAf("default", live=["build-done"])):
                check(judge("lander", "done")[0], 3, "the build's own session is live: waits")
            with patch.object(m, "_lander", return_value=FakeAf("default", live=["lock-holder"])), \
                    patch.object(m.common, "read_owner", return_value={"session": "lock-holder"}):
                check(judge("lander", "done")[0], 3, "the worktree lock's holder is live: waits")
            with patch.object(m.common, "read_owner", return_value={"session": "gone-holder"}):
                check(judge("lander", "done")[0], 0, "a lock whose holder is gone holds nothing")
            # a tree a cut run left mid-turn: uncommitted edits, a merge of main mid-way (the build review, round 2)
            Path(W, "half-made.py").write_text("x = 2\n")
            check(judge("lander", "done")[0], 3, "uncommitted work in the worktree: waits")
            os.remove(os.path.join(W, "half-made.py"))
            Path(t.gitdir, "MERGE_HEAD").write_text(head() + "\n")
            check(judge("lander", "done")[0], 3, "a merge mid-way (MERGE_HEAD): waits")
            os.remove(os.path.join(t.gitdir, "MERGE_HEAD"))
            with patch.object(m, "porcelain_dirty", return_value=([], "exit 128")):
                check(judge("lander", "done")[0], 3, "git status does not read: waits")
            with patch.object(m.subprocess, "run", side_effect=m.subprocess.TimeoutExpired("git", 60)):
                check(m.closed_pr_holds_tip(t, {"head": {"sha": "d" * 40}}), True,
                      "a merge-base that times out: the closed PR holds the tip (no crash)")
            # an autofinish.json that does not read is no "no finish ever ran"
            sp.write_text("{")
            check(judge("lander", "done")[0], 3, "autofinish.json does not read: waits")
            sp.unlink()
            # the build's own CI hold (its note in the body) is /finish's to take off; an unmarked one is the owner's
            pr("clean", labels=["hold"])
            PR["body"] = "the build\n\n" + m.common.CI_HOLD_NOTE
            check(judge("lander", "done")[0], 0, "build CI's marked `hold`: the done road starts")
            PR["body"] = "the build"
            check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "an unmarked `hold`: the owner's")
            pr("clean")
            record(ended=None, outcome=None, tip=None)
            check(judge("lander", "done"), (0, ""), "host died after the last round, no end and no queue claim: starts")
            d = record(ended=None, outcome=None, tip=None)
            d["rounds"][-1]["check"] = "red"
            bp.write_text(json.dumps(d))
            check(judge("lander", "done")[0], 3, "  its last round's check red: the loop owed another round, no done road")
            for changes in ({"loop_full": False}, {"rounds": []}, {"tip": "a" * 40},
                            {"started": "unread"}, {"ended": "unread"},
                            {"outcome": "cap"}, {"outcome": "asked"}, {"outcome": "diverging"},
                            {"why": "review cap"}, {"why": "D1 open"}, {"why": "main moved twice; D1 open"}):
                record(**changes)
                check(judge("lander", "done")[0], 3, "no done road for %r" % changes)
            for field in ("left", "open_s1", "open_s2"):
                d = record()
                d["rounds"][-1][field] = 1
                bp.write_text(json.dumps(d))
                check(judge("lander", "done")[0], 3, "an unresolved %s: held" % field)
            d = record()
            d["rounds"][-1].update(found=2, fixed=2)
            bp.write_text(json.dumps(d))
            check(judge("lander", "done")[0], 0, "fixed findings leave no open items: /finish reviews the fixes")
            for why in ("check gave no verdict", "network loss", "host lost"):
                record(why=why)
                check(judge("lander", "done")[0], 0, "%s with a complete loop: starts" % why)
            record()
            # the queue names a repo resolved (dispatch-queue's job), as t.primary is: R's /var spelling of a Mac's
            # temp folder is /private/var there, and Holds._of resolves only the asking side
            for state_ in ("queued", "claimed", "running", "relayed"):
                q._got = ([{"repo": t.primary, "branch": t.branch, "kind": "build", "state": state_,
                            "running_on": "buildbox"}], [], None)
                check(judge("lander", "done")[0], 3, "%s on another host: no competing landing" % state_)
            # main's queue ledger (queue-no-eat S3): a build job done, or parked built for its landing's put, is the
            # shape this road exists for; relayed, any other park and a finish not ended still hold the branch
            job = {"repo": t.primary, "branch": t.branch, "kind": "build", "job_id": "j1"}
            for e, rc, what in (
                    (dict(job, state="done"), 0, "a ledger build job done"),
                    (dict(job, state="parked", park={"code": "land", "wake": "landed"}), 0, "a ledger build parked `land`"),
                    (dict(job, state="parked", park={"code": "no-handover"}), 0, "a ledger build parked `no-handover`"),
                    (dict(job, state="parked", park={"code": "launch-declined"}), 3, "a ledger build its hand-over declined"),
                    (dict(job, state="parked", park={"code": "cap-review"}), 3, "a ledger build parked for a person"),
                    (dict(job, state="relayed"), 3, "a ledger build relayed for its answer"),
                    (dict(job, state="parked", park={"code": "land"}, kind="finish", tip="b" * 40), 3,
                     "a finish parked at another tip"),
                    (dict(job, state="done", kind="finish", tip="b" * 40), 0, "a finish done at an older tip"),
                    (dict(job, state="done", kind="finish", tip=head()), 3, "a finish done at this very tip"),
                    ({"repo": t.primary, "branch": t.branch, "kind": "build", "state": "done"}, 3,
                     "`done` with no ledger job: not the ledger's word"),
                    # the held loop's own park under the ledger (dispatch's review_failure; the build review, round 1)
                    (dict(job, state="parked", tip=head(), park={"code": "review-held",
                                                                "reason": "its review loop ended held: main moved twice"}),
                     0, "a ledger build parked review-held for main moved twice"),
                    (dict(job, state="parked", tip=head(), park={"code": "review-held",
                                                                "reason": "its review loop ended held: D1 open"}),
                     3, "a ledger build parked review-held for an open item"),
                    (dict(job, state="parked", tip="b" * 40, park={"code": "review-held",
                                                                  "reason": "its review loop ended held: main moved twice"}),
                     3, "a ledger build parked review-held at another tip")):
                q._got = ([e], [], None)
                check(judge("lander", "done")[0], rc, "%s: %s" % (what, "starts" if rc == 0 else "held"))
            q._got = (None, [], "queue offline")
            check(judge("lander", "done")[0], 3, "queue cannot answer: absence is not proved")
            q._got = ([], [{"store": "fleet"}], "queue torn")
            check(judge("lander", "done")[0], 3, "unread fleet store: held")
            q._got = ([], [], None)
            # work let go: a closed or merged PR with none open, or a branch origin lacks (the build review, round 1)
            PR.clear()
            CLOSED[:] = [{"number": 9, "merged_at": "2026-11-25T10:00:00Z"}]
            check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "no open PR, a merged one: the done road never revives it")
            CLOSED[:] = [{"number": 9, "merged_at": None}]
            check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "no open PR, one the owner closed: never revived")
            # a closed PR whose head is older work than this tip never let this tip go (the build review, round 1)
            older = git(W, "rev-parse", "HEAD~1")
            PR.clear()
            CLOSED[:] = [{"number": 9, "merged_at": None, "head": {"sha": older}}]
            check(judge("lander", "done")[0], 0, "a closed PR of older work, none open: the newer tip starts")
            CLOSED[:] = [{"number": 9, "merged_at": None, "head": {"sha": head()}}]
            check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "a closed PR of this very tip: never revived")
            CLOSED[:] = [{"number": 9, "merged_at": None, "head": {"sha": "c" * 40}}]
            check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "a closed PR whose head is unknown here: never revived")
            CLOSED[:] = []
            LIST_OK[0] = False
            check(judge("lander", "done")[0], 3, "the closed PRs do not read: the done road waits")
            LIST_OK[0] = True
            with patch.object(m, "read_origin", return_value=""):
                check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "origin has no such branch: never pushed back")
            with patch.object(m, "read_origin", return_value=None):
                check(judge("lander", "done")[0], 3, "origin does not read: the done road waits")
            check(judge("lander", "done")[0], 0, "no PR at all, origin holds the branch: starts")
            # an ended loop whose end tip carries code past its last recorded round (a round's fixes before its check
            # met main moving twice) is no done build; a restored brief (prose) past it still is
            round_tip = head()
            Path(W, "done-fix.py").write_text("x = 1\n")
            git(W, "add", "done-fix.py")
            git(W, "commit", "-q", "-m", "a round's unrecorded fix")
            d = record(tip=head())
            d["rounds"][-1]["tip"] = round_tip
            bp.write_text(json.dumps(d))
            check(judge("lander", "done")[0], 3, "held end with code past the last recorded round: no done road")
            git(W, "reset", "-q", "--hard", round_tip)
            Path(W, "docs", "handoff").mkdir(parents=True, exist_ok=True)
            Path(W, "docs", "handoff", "done-brief.md").write_text("restored\n")
            git(W, "add", "docs/handoff/done-brief.md")
            git(W, "commit", "-q", "-m", "Docs: restore the dispatch brief for a stopped build")
            d = record(tip=head())
            d["rounds"][-1]["tip"] = round_tip
            bp.write_text(json.dumps(d))
            check(judge("lander", "done")[0], 0, "held end with only prose past the last recorded round: starts")
            git(W, "reset", "-q", "--hard", round_tip)
            record()
            pr("clean", labels=["hold"])
            check(judge("lander", "done")[0], m.DEAD_ROAD_RC, "the owner's hold label: no done start")
            pr("clean", labels=None)
            check(judge("lander", "done")[0], 3, "unread PR labels: no done start")
            pr("clean")
            for af in (FakeAf("ask"), FakeAf(unread=True), FakeAf(handed="a binary"),
                       FakeAf(handed=".gitattributes"), FakeAf(handed="the launcher's own gate")):
                with patch.object(m, "_lander", return_value=af):
                    check(bool(m.landing(tree(), "lander", "C")[0]), True, "the done road retains mode and handed gates")
            with patch.object(m, "run_live", return_value=True):
                check(judge("lander", "done")[0], 3, "the build's local dispatch still lives: held")
            with patch.object(m, "run_live", side_effect=PermissionError("unread")):
                check(judge("lander", "done")[0], 3, "unread local dispatch activity: held")
            claim = {"repo": t.primary, "branch": t.branch, "kind": "finish", "state": "claimed", "qid": "fleet:k",
                     "job": "finish-job", "running_on": m.self_host()}
            q._got = ([claim], [], None)
            t.done_claim = (claim["qid"], claim["job"])
            check(m.done_build_wait(t, record(), queued=q), None, "a claimed finish may skip its own authorized qid/job")
            q._got = ([dict(claim, job="other-job")], [], None)
            check(bool(m.done_build_wait(t, record(), queued=q)), True, "a different claim job is never skipped")
            q._got = ([], [], None)
            check(start("lander", "done")[0], 0, "the completed build starts a fresh lander finish")
            check((state().get("by"), state().get("road")), ("lander", "done"), "recorded as lander, never typed")
            check(entry().get("done_tips", {}).get(head()), 1, "one start spent on this exact tip")
            end_run(gate="no-landing")
            check(judge("lander", "done")[0], m.STUCK_RC, "the second start on the same tip is capped")
            sp.unlink()
            check(judge("lander", "done")[0], m.STUCK_RC, "losing the finish record does not lose the tip's cap")
            clear_store()
            check(start("lander", "done", verdict="refused")[0], m.REFUSED_RC, "dispatch refused: nothing started")
            check(entry().get("done_tips", {}).get(head()), 0, "the refused start refunds that tip alone")
            sp.unlink(missing_ok=True)
            check(judge("lander", "done")[0], 0, "the refused start may be retried")
            other = argparse.Namespace(**vars(tree()))
            other.tip = "b" * 40
            args = argparse.Namespace(road="done")
            check(m.lander_spend(t, args, 1, "done-first"), True, "the done tip is spent under the store lock")
            check(getattr(m.lander_spend(t, args, 1, "done-again"), "rc", None), m.STUCK_RC,
                  "the locked spend also refuses a duplicate on the same tip")
            check(m.lander_spend(other, args, 1, "done-other"), True, "another tip has its own allowance")
            m.lander_spend(other, args, -1, "done-other")
            check((entry()["done_tips"][head()], entry()["done_tips"][other.tip]), (1, 0),
                  "a refused new tip refunds only its own count")
            # an older kept stop never reads as a done start's own (stop_for), so a refused done start is no stop
            clear_store()
            m.lander_update(m.lander_key(t.primary, t.branch), lambda e: e.update(stop={"gate": "G1", "session": "old"}))
            t.stop = {}
            check(m.lander_spend(t, args, 1, "done-kept"), True, "a done start beside an older kept stop spends")
            check(entry().get("stop_for"), None, "  and leaves stop_for unset: the kept stop is not this start's")
            refused = {"session": "done-kept", "by": "lander", "road": "done", "gate": sorted(m.REFUSED_GATES)[0]}
            check(m.road_stop(refused, entry()), refused,
                  "  a refused done start's record is its own, never the older kept stop (retried, not dead)")
            clear_store()
            m.lander_update(m.lander_key(t.primary, t.branch), lambda e: e.update(done_tips={"bad": "1"}))
            check(judge("lander", "done")[0], 3, "malformed tip counts fail closed")
    finally:
        clear_store()
        for path, data in ((sp, before), (bp, br_before)):
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(data)


done_build_cases()


def fleet_cases(hm, t, run, row, invoke, refuses, root, api):
    """queue-root-cause S48: the reviewed head left to the tug. The ref's side is a stand-in here (its real reducers:
    test_tug_prove.py, 21); the facts, the mark, the verb and read_outcome are the real ones."""
    sid, mark = run["session"], os.path.join(t.state_dir, hm.FLEET_MARK)
    Wrote = collections.namedtuple("Wrote", "state said")

    class Hand:
        """A queue that says what the case sets, and keeps what was written."""
        def __init__(self, **kw):
            self.reserved, self.accepts, self.part, self.calls, self.lost = Wrote("written", "tok"), ["written"], {}, [], False
            self.why, self.open, self.q = None, 0, None
            self.__dict__.update(kw)

        def again(self):
            self.agains = getattr(self, "agains", 0) + 1

        def ask(self, *a):
            return "j-1#1", self.why

        def reserve(self, *a):
            self.calls.append("reserve")
            return self.reserved

        def accept(self, key, job, lease, token, parts, placed):
            self.calls.append("accept")
            said = self.accepts.pop(0) if len(self.accepts) > 1 else self.accepts[0]
            if said == "written" or self.lost:
                self.part = parts["handover"]
            return Wrote(said, "said " + said)

        def give_back(self, *a):
            self.calls.append("give_back")
            return Wrote("written", "returned")

        def settle(self, name, token, placed):
            self.calls.append("settle")
            if self.open:
                self.open -= 1
                return "open", {}
            return ("fleet", self.part) if self.part.get("token") == token else ("run", {})

    plain, began = os.path.join(root, "pr-fleet"), os.path.join(root, "pr-fleet.ran")
    with open(plain, "w") as f:
        f.write("#!/bin/sh\n: > '%s'\necho \"$HANDOVER_READY_SAYS\" >&2\nexit ${HANDOVER_READY_RC:-0}\n" % began)
    os.chmod(plain, 0o755)
    claimed = dict(run, queue="fleet:repo--handover", queue_job_id="j-1", queue_lease_n=2)
    hm.write_state(t, claimed)
    check("no released protocol" in str(hm.fleet_side(t, claimed)[1]) and hm.handover_linger(t) == 0, True,
          "fleet: no protocol is released, so today no finish hands over and none waits less for CI")
    for extra, word in ((dict(hold="ask"), "held"), (dict(keel_hold=True), "held"), (dict(queue_lease_n=None), "no queue claim")):
        check(word in str(hm.fleet_hand(t, dict(claimed, **extra))[2]), True, "fleet: a landing with %s is not the tug's" % extra)

    lost_ready = "pr: the PR is still a draft — GitHub would not mark it ready"

    def go(hand, rc=0, pr=None, asks=None, says="", waits=(), **kw):
        """One `lander handover` against HAND: (exit, text, whether pr ready ran, the mark left)."""
        for p in (began, mark):
            if os.path.exists(p) and not kw.get("again"):
                os.remove(p)
        reads = []

        def read(method, path, *a, **k):
            if path.endswith("/pulls/7"):
                reads.append(path)
                if len(reads) > 1 and pr is not None:   # after the facts' own read
                    return pr(len(reads) - 1)
            return api(method, path, *a, **k)
        with patch.object(hm, "fleet_hand", lambda *a, **k: (hand, "repo--handover", None)), patch.object(hm, "FLEET_PAUSE", 0), \
                patch.object(hm.fleet_lib("tugland.py"), "incumbent_check", lambda *a: asks or ("unmanaged", {})), \
                patch.object(hm, "pr_bin", return_value=plain), patch.object(hm.common, "api", side_effect=read), \
                patch.object(hm, "open_steps", lambda af, t_, here=None: (here.extend(waits), ([], None))[1]), \
                patch.dict(os.environ, HANDOVER_READY_RC=str(rc), HANDOVER_READY_SAYS=says):
            code, text = invoke(**{k: v for k, v in kw.items() if k != "again"})
        return code, text, os.path.exists(began), os.path.exists(mark)

    def ended(hand, said, who=sid):
        with patch.object(hm, "fleet_hand", lambda *a, **k: (hand, "repo--handover", None)), patch.object(hm, "FLEET_PAUSE", 0), \
                patch.object(hm, "run_record", return_value=("x", {})), patch.object(hm, "last_reply", return_value=said):
            try:
                return hm.read_outcome(t, who, 0)[:2]
            except hm.FleetUnread:
                return "unread"

    now_ready = dict(row, draft=False)
    good = lambda n: (200, now_ready)
    h = Hand()
    with patch.object(hm, "lander_armed", return_value="no verdict road"):
        check((go(h, dry=True)[0], h.calls), (0, []), "fleet dry: the facts and the question alone")
        code, text, ran, kept = go(h, pr=good)
    check((code, hm.common.closing_kind(text), ran, h.calls, hm.lander_entry(t).get("verdict")), (0, "lander", True, ["reserve", "accept"], None),
          "fleet: a clean review before CI ends on the lander's line, and no verdict record beside it")
    check((h.part["pr"], h.part["head"], h.part["lease_n"], h.part["session"], len(h.part["check"])), (7, t.tip, 2, sid, 64), "  its proof names the PR, head, lease, run and check")
    check((ended(h, "Built.\n\n" + text), ended(h, "cut mid-sent"), ended(h, text, "another")), (("launched", 7), ("launched", 7), ("stopped", None)),
          "  launched by the receipt, whatever that session's last words; another session's same line launches nothing")
    st = {}
    ended(h, text)
    hm.record_launched_heads(t, st, sid, 7, "b" * 40)
    check((st["ready_head"], "ready_heads" in st), (t.tip, False), "  and the accepted head alone is its own, never one pushed after it")
    h.part = dict(h.part, session="another")
    check(ended(h, text), ("stopped", None), "  a mark that names another run's acceptance launches nothing")
    os.remove(mark)
    check(ended(Hand(), text), ("stopped", None), "fleet: a forged closing line with no mark is a stop")
    with open(mark, "w") as f:
        json.dump(dict(session=sid, queue="q:k", queue_job_id="j-1", queue_lease_n=2, name="j-1#1", token="tok", placed=True, pr=7, head=t.tip), f)
    check((ended(Hand(), text), os.path.exists(mark)), (("stopped", None), False), "  and so is one with a forged mark, which the ref does not bear out")

    for label, kw, want in (
            ("no place", dict(hand=Hand(reserved=Wrote("refused", "every canary place is taken"))), (3, "place is taken", False, False)),
            ("the queue unsure of a place", dict(hand=Hand(reserved=Wrote("uncertain", "lost"))), (3, "no place", False, False)),
            ("pr ready refused, the PR a draft", dict(hand=Hand(), rc=1, says="pr: NOT readied — strays", pr=lambda n: (200, dict(row, draft=True))), (3, "strays", True, False)),
            ("pr ready refused, the PR ready from before", dict(hand=Hand(), rc=1, says="pr: NOT readied — strays", pr=good), (3, "strays", True, False)),
            ("GitHub's answer to pr ready lost, one draft read and then ready", dict(hand=Hand(), rc=1, says=lost_ready, pr=lambda n: (200, dict(row, draft=n < 2))), (0, "watched to the merge", True, True)),
            ("GitHub's answer to pr ready lost, the PR a draft yet", dict(hand=Hand(), rc=1, says=lost_ready, pr=lambda n: (200, dict(row, draft=True))), (4, "ask again", True, True)),
            ("the owner's hold left on", dict(hand=Hand(), pr=lambda n: (200, dict(now_ready, labels=[{"name": "hold"}]))), (3, "carries hold", True, False)),
            ("a push after the review", dict(hand=Hand(), pr=lambda n: (200, dict(now_ready, head={"sha": "b" * 40, "ref": t.branch}))), (3, "moved after the review", True, False)),
            ("CI first, the PR merged by now", dict(hand=Hand(), pr=lambda n: (200, dict(now_ready, state="closed", merged=True))), (3, "merged or closed", True, False)),
            ("the acceptance refused", dict(hand=Hand(accepts=["refused"]), pr=good), (3, "said refused", True, False)),
            ("GitHub not answering after pr ready", dict(hand=Hand(), pr=lambda n: (503, None)), (4, "ask again", True, True)),
            ("pr ready done and GitHub still saying draft", dict(hand=Hand(), pr=lambda n: (200, dict(row, draft=True))), (4, "ask again", True, True)),
            ("no answer to the acceptance, nor from the ref", dict(hand=Hand(accepts=["uncertain"], open=99), pr=good), (4, "ask again", True, True)),
            ("the acceptance's answer lost, the ref showing it", dict(hand=Hand(accepts=["uncertain"], lost=True), pr=good), (0, "watched to the merge", True, True)),
            ("pr ready's answer lost, the PR ready", dict(hand=Hand(), rc=1, says=lost_ready, pr=good), (0, "watched to the merge", True, True))):
        code, text, ran, kept = go(**kw)
        check((code, want[1] in text, ran, kept), (want[0], True, want[2], want[3]), "fleet: %s (%s)" % (label, text[:90]))
        check("accept" in kw["hand"].calls, want[0] == 0 or "acceptance" in label, "  accepted only for a ready head")
    h = Hand()
    go(h, pr=lambda n: (503, None))
    h.calls.clear()
    code, text, ran, kept = go(h, pr=good, again=True)
    check((code, h.calls), (0, ["settle", "reserve", "accept"]), "fleet: asked again, the cut hand-over is settled before a new one")
    h.calls.clear()
    check((go(h, pr=good, again=True)[0], h.calls), (0, ["settle"]), "  and one that stands answers its line, with no second hand-over")
    h = Hand(part={"token": "tok"}, open=99)
    with open(mark) as f:
        check((go(h, pr=good, again=True)[0], json.load(f)["token"]), (4, "tok"), "  one no read settles keeps its mark, and readies nothing")
    os.remove(mark)
    with patch.object(hm, "lander_armed", return_value="no verdict road"):
        for hand, kw, word in ((Hand(why="no tug pass of this scope is running"), {}, "no tug pass"),
                               (Hand(), dict(asks=("held", {"why": "another landing holds it"})), "another landing holds it"),
                               (Hand(), dict(waits=["pending board feedback: run x in here"]), "pending board feedback")):
            check((lambda g: (g[0], word in g[1], "no verdict road" in g[1], g[2], hand.calls))(go(hand, **kw)), (3, True, True, False, []), "fleet: %s: today's finish, nothing kept" % word)
    # the run's end, its receipt unread: no outcome yet, and a run killed after its acceptance is launched all the same
    h = Hand()
    code, text, ran, kept = go(h, pr=good)
    h.open = 2
    check((ended(h, "cut"), h.agains), (("launched", 7), 2), "fleet: two reads missed at the run's end, the down mark dropped before each later one")
    h.open = 99
    check(ended(h, text), "unread", "  none read: no stop is recorded, the next pass asks again")
    os.utime(mark, (1, 1))
    check(ended(h, text), ("stopped", None), "  …and not for ever")
    os.utime(mark)
    held = os.path.join(root, "start.lock")
    for label, left, want in (("accepted", 0, ["launched"]), ("its receipt unread", 99, [])):
        h.open, seen = left, []
        Path(held).touch()
        hm.write_state(t, claimed)
        with patch.object(hm, "fleet_hand", lambda *a, **k: (h, "repo--handover", None)), patch.object(hm, "FLEET_PAUSE", 0), \
                patch.object(hm, "take_start_lock", return_value=held), patch.object(hm, "release", return_value=[]), \
                patch.object(hm, "run_record", return_value=("x", {})), patch.object(hm, "limit_reput"), \
                patch.object(hm, "comment", side_effect=AssertionError("a death was told")), \
                patch.object(hm, "record", side_effect=lambda t_, st, *a, **k: seen.append(hm.read_outcome(t_, st["session"], 0)[0])):
            hm.bury(t, "host restarted")
        check((seen, (hm.read_state(t) or {}).get("ended")), (want, None), "fleet: killed after the hand-over, no end written, %s" % label)
    with patch.object(hm.fleet_lib("tugland.py"), "PROTOCOL", None):
        check(hm.fleet_hand(t, claimed)[2] == hm.NO_PROTOCOL and hm.fleet_hand(t, claimed, settling=True)[2] != hm.NO_PROTOCOL, True,
              "fleet: a protocol withdrawn since hides no hand-over already made")
    os.remove(mark)
    hm.write_state(t, run)


def handover_cases():
    """Real git, check/review evidence and store; only GitHub, the tick and pr ready are stood in for."""
    hm = m.common.load_source("afr_handover", os.path.join(B, "autofinish-run"))
    root = os.path.join(T, "handover")
    repo, wt, remote = [os.path.join(root, n) for n in ("repo", "worktree", "origin.git")]
    os.makedirs(root)
    git(T, "init", "-q", "--bare", remote)
    git(T, "init", "-q", "-b", "main", repo)
    protection = os.path.join(repo, ".github", "main-protection.json")
    os.makedirs(os.path.dirname(protection))

    def write(path, value):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(value, f)

    write(protection, {"required_status_checks": {"checks": [{"context": "check"}, {"context": "linux"}]}})
    # the second names HEAD, so its receipt is check's `<HEAD>@<merge base>` form (gate-pass-memory-base)
    commands = ["python3 scripts/new_check.py", "python3 scripts/extra_check.py --ref HEAD"]
    with open(os.path.join(repo, "AGENTS.md"), "w") as f:
        f.write("- check: `" + " && ".join(commands) + "`\n")
    os.makedirs(os.path.join(repo, "scripts"))
    for name in ("new_check.py", "extra_check.py"):
        with open(os.path.join(repo, "scripts", name), "w") as f:
            f.write("print('passed')\n")
    with open(os.path.join(repo, "code.py"), "w") as f:
        f.write("value = 1\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    git(repo, "remote", "add", "origin", "https://github.com/test/handover.git")
    git(repo, "config", "url." + remote + ".insteadOf", "https://github.com/test/handover.git")
    branch = "claude/laptop/2026-12-05-handover"
    git(repo, "worktree", "add", "-qb", branch, wt)
    with open(os.path.join(wt, "code.py"), "a") as f:
        f.write("other = 2\n")
    git(wt, "commit", "-qam", "work")
    git(repo, "send-pack", remote, branch + ":refs/heads/" + branch, "main:refs/heads/main")
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    t, sid = hm.Tree(wt), "handover-session"
    summary, report, calls = [os.path.join(root, n) for n in ("check", "report.md", "calls.json")]
    review = os.path.join(t.state_dir, "build-review-finish.json")
    owner = os.path.join(t.state_dir, hm.common.OWNER_FILE)
    key = hm.lander_key(t.primary, branch)
    row = {"number": 7, "head": {"sha": t.tip, "ref": branch}, "base": {"ref": "main"},
           "state": "open", "merged": False, "merged_at": None,
           "draft": True, "labels": [], "auto_merge": None, "node_id": "PR_test"}
    run = dict(session=sid, started=iso(60), ended=None, by="handed", tip=t.tip)
    reviewed = dict(session=sid, phase="finish", branch=branch, ended=time.time(), outcome="reviewed", tip=t.tip)
    meta = dict(head=t.tip, worktree=wt, dirty=False, untracked=False, partial=None)
    write(owner, {"session": sid})
    hm.write_state(t, run)
    write(review, reviewed)
    write(os.path.join(summary, ".check-run.json"), meta)
    for mark, said in (("ci-pushed", t.tip), ("ci-local-passed", "1")):   # check's own, beside a verdict owed on the head
        with open(os.path.join(summary, mark), "w") as f:
            f.write(said + "\n")
    with open(os.path.join(summary, "summary"), "w") as f:
        f.write("PENDING CI — the verdict is owed\n")
    with open(report, "w") as f:
        f.write("The finish report\n")
    ready = os.path.join(root, "pr")
    with open(ready, "w") as f:
        f.write("#!" + sys.executable + "\n" + '''import json, os, sys
assert sys.argv[1:3] == ["ready", "--body-file"]
assert len(sys.argv) in (4, 5)
assert len(sys.argv) == 4 or sys.argv[4] == "--hold"
assert open(sys.argv[3]).read() == "The finish report\\n"
store = json.load(open(os.environ["HANDOVER_STORE"]))
assert store[os.environ["HANDOVER_KEY"]]["verdict"]["head"] == os.environ["HANDOVER_HEAD"]
json.dump(sys.argv[1:], open(os.environ["HANDOVER_CALLS"], "w"))
sys.exit(int(os.environ.get("HANDOVER_READY_RC", "0")))
''')
    os.chmod(ready, 0o755)

    def api(method, path, body=None, **kwargs):
        if method == "GET" and "/pulls?state=open" in path:
            return 200, [{"number": 7}]
        if method == "GET" and path.endswith("/pulls/7"):
            return 200, row
        if method == "GET" and path.endswith("/protection/required_status_checks"):
            return 200, {"contexts": ["check", "linux"]}
        if method == "POST" and path == "/graphql":
            assert "markPullRequestReadyForReview" in body["query"]
            row["draft"] = False
            return 0, None   # GitHub applied the mutation; its response was lost
        raise AssertionError("unexpected GitHub call " + path)

    def invoke(**kw):
        return hm.lander_handover(t, summary, report, **kw)

    def refuses(word, label, **kw):
        before = hm.lander_read()
        if os.path.exists(calls):
            os.remove(calls)
        rc, text = invoke(**kw)
        check((rc, word in text, hm.lander_read(), os.path.exists(calls)), (3, True, before, False), label)

    env = {"CLAUDE_CODE_SESSION_ID": sid, "REGATTA_UNATTENDED": "1", "HANDOVER_STORE": str(hm.lander_path()),
           "HANDOVER_KEY": key, "HANDOVER_HEAD": t.tip, "HANDOVER_CALLS": calls,
           "REVIEW_GATE_LOG": os.path.join(root, "review-gate.jsonl"), "CHECK_LOGS": os.path.join(root, "checks"),
           "CHECK_PASS_TTL": "86400"}
    with patch.dict(os.environ, env), patch.object(hm.common, "api", side_effect=api), \
            patch.object(hm, "lander_armed", return_value=None), patch.object(hm, "roads_dead", return_value=None), \
            patch.object(hm, "pr_bin", return_value=ready):
        before = hm.lander_read()
        rc, text = invoke(dry=True)
        check((rc, "would record verdict" in text, hm.lander_read(), os.path.exists(calls)), (0, True, before, False),
              "handover dry: the facts pass, no store write and no ready")
        with patch.object(hm, "unattended_caller", return_value=False):
            refuses("own unattended finish", "handover: an attended caller is refused")
        write(owner, {"session": "another-session"})
        refuses("own unattended finish", "handover: another worktree owner is refused")
        write(owner, {"session": sid})
        hm.write_state(t, dict(run, ended=iso()))
        refuses("own unattended finish", "handover: an ended finish is refused")
        hm.write_state(t, run)
        for flag in ("here", "local"):
            refuses("today's finish", "handover: --" + flag + " keeps today's road", **{flag: True})
        workflow = os.path.join(repo, ".claude", "workflow.json")
        write(workflow, {"in_place": ["code.py"]})
        refuses("in_place", "handover: a vault keeps today's road")
        os.remove(workflow)
        registry = os.path.join(root, "torn-registry.json")
        with open(registry, "w") as f:
            f.write("{torn")
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=registry):
            refuses("registry does not read", "handover: a torn registry refuses before a write")
        with patch.object(hm.common, "fenced_scopes", return_value={"qz-sealed"}):
            refuses("confidential scope", "handover: a confidential scope without whole-line CI refuses")
        real_load = hm.common.load_source

        class Unanswered(Exception):
            pass

        def ci_raises(name, path):
            if name != "handover_check_ci":
                return real_load(name, path)
            def stalled(*args, **kwargs):
                raise Unanswered("git ls-tree timed out")
            return types.SimpleNamespace(CI=stalled)
        with patch.object(hm.common, "fenced_scopes", return_value={"qz-sealed"}), \
                patch.object(hm.common, "load_source", side_effect=ci_raises):
            refuses("did not answer", "handover: CI's unanswered reading of main is a refusal line, not a crash")
        with open(os.path.join(wt, "untracked"), "w") as f:
            f.write("dirt")
        refuses("not clean", "handover: untracked work refuses")
        os.remove(os.path.join(wt, "untracked"))
        git(repo, "update-ref", "refs/remotes/origin/" + branch, t.tip)
        git(repo, "send-pack", remote, ":refs/heads/" + branch)
        refuses("origin's branch head", "handover: a cached tracking ref cannot prove publication")
        git(repo, "send-pack", remote, branch + ":refs/heads/" + branch)
        with patch.dict(row["head"], sha="a" * 40):
            refuses("PR's head", "handover: a mismatched PR head refuses")
        with patch.dict(row["base"], ref="other"):
            refuses("target", "handover: a different PR base refuses")
        with patch.object(hm, "open_pr_row", return_value=("test/handover", None)):
            refuses("open PR", "handover: no open PR refuses")
        # The list still names #7; its detail changed before the second read. Never let ready create #8.
        for changed in ({"state": "closed"}, {"merged": True}, {"merged_at": iso()}, {"merged": None}):
            with patch.dict(row, changed):
                refuses("open and unmerged", "handover: open-list / changed-detail race refuses " + str(changed))
        for field, value in (("outcome", "cap"), ("session", "another-session"), ("ended", None), ("tip", "main")):
            write(review, dict(reviewed, **{field: value}))
            refuses("review", "handover: review " + field + " mismatch refuses")
        for outcome in ("clean", "fixed-at-cap", "reviewed"):
            write(review, dict(reviewed, outcome=outcome))
            check(invoke(dry=True)[0], 0, "handover: ended " + outcome + " on this code passes")
        for field, value in (("head", "a" * 40), ("dirty", True), ("untracked", True), ("partial", "--only one"),
                             ("worktree", repo)):
            write(os.path.join(summary, ".check-run.json"), dict(meta, **{field: value}))
            refuses("check summary", "handover: summary " + field + " mismatch refuses")
        write(os.path.join(summary, ".check-run.json"), meta)
        with open(os.path.join(summary, "summary"), "a") as f:
            f.write("FAILED a later check\n")
        refuses("end PENDING", "handover: only the final summary line supplies its colour")
        # check's exit 75 opens the same way, its head maybe never pushed or a local input (the publish gate) unfinished
        with open(os.path.join(summary, "summary"), "w") as f:
            f.write("PENDING CI — the push was refused: no CI verdict on this tree\n")
        for mark, said in (("ci-pushed", None), ("ci-pushed", "0" * 40), ("ci-local-passed", None)):
            path = os.path.join(summary, mark)
            with open(path) as f:
                kept = f.read()
            if said is None:
                os.unlink(path)
            else:
                with open(path, "w") as f:
                    f.write(said + "\n")
            refuses("waits on more than its CI verdict",
                    "handover: a PENDING with %s %s refuses" % (mark, "missing" if said is None else "naming another head"))
            with open(path, "w") as f:
                f.write(kept)
        with open(os.path.join(summary, "summary"), "w") as f:
            f.write("PENDING CI — the verdict is owed\n")
        with open(os.path.join(summary, "summary"), "w") as f:
            f.write("".join("UNRUN " + c + "\n" for c in commands) + "PENDING CI — the verdict is owed\n")
        refuses("UNRUN commands", "handover: PENDING with unpassed UNRUN commands refuses")
        for i, command in enumerate(commands):
            checked = subprocess.run([os.path.join(B, "check"), wt, "--local", "--only", command.split()[1],
                                      "--out", os.path.join(root, "hand-check-%d" % i)],
                                     capture_output=True, text=True, timeout=60)
            check((checked.returncode, checked.stdout.endswith("DONE 1/1\n")), (0, True),
                  "handover: check records a real pass for " + command)
            if i == 0:
                refuses(commands[1], "handover: one passed UNRUN command leaves the other owed")
        check(invoke(dry=True)[0], 0, "handover: every UNRUN command's recorded pass on this head is accepted")
        cache = os.path.join(env["CHECK_LOGS"], "passed", git(wt, "rev-parse", "HEAD^{tree}"))
        with open(cache) as f:
            receipts = f.read()
        for bad_receipts, label in ((receipts.replace(t.tip, "a" * 40), "a different head"),
                                    ("\n".join("0\t" + r.split("\t", 1)[1] for r in receipts.splitlines()), "expired passes"),
                                    ("not a receipt\n", "malformed passes")):
            with open(cache, "w") as f:
                f.write(bad_receipts)
            refuses("UNRUN commands", "handover: " + label + " cannot discharge UNRUN")
        with open(cache, "w") as f:
            f.write(receipts)
        with patch.dict(os.environ, CHECK_PASS_TTL="0"):
            refuses("UNRUN commands", "handover: disabled pass memory cannot discharge UNRUN")
        with patch.dict(os.environ, CHECK_PASS_TTL=""):
            rc, text = invoke(dry=True)
            check("UNRUN" in text, False, "handover: an empty CHECK_PASS_TTL reads as check's default, not memory off")
        with open(os.path.join(summary, "summary"), "w") as f:
            f.write("PENDING CI — the verdict is owed\n")
        for contexts in ([], ["check"]):
            with patch.object(hm.common, "required_contexts", return_value=contexts):
                refuses("live protection", "handover: protection off or a missing live context refuses")
        real_git = hm.git
        with patch.object(hm, "git", side_effect=lambda where, *args: "{" if args[:1] == ("show",)
                          and args[-1].endswith("main-protection.json") else real_git(where, *args)):
            refuses("protection contexts", "handover: main's unreadable protection file refuses")
        with patch.object(hm, "lander_armed", return_value="verdict road is off"):
            refuses("road is off", "handover: an unarmed verdict road refuses")
        fleet_cases(hm, t, run, row, invoke, refuses, root, api)
        hm.lander_update(key, lambda e: e.update(state="stuck"))
        refuses("stuck", "handover: a stuck entry refuses even in dry mode", dry=True)
        hm.lander_update(key, lambda e: e.update(state=None, reruns=1))
        with patch.dict(os.environ, HANDOVER_READY_RC="3"):
            rc, text = invoke()
        check((rc, "taken back" in text, hm.lander_entry(t).get("verdict"), hm.lander_entry(t)["reruns"]),
              (3, True, None, 1), "handover: refused ready takes back the verdict and keeps caps")
        prior = dict(head=t.tip, tree=git(wt, "rev-parse", "HEAD^{tree}"), pr=6, session="prior", at=iso())
        hm.lander_update(key, lambda e: e.update(verdict=prior))
        with patch.dict(os.environ, HANDOVER_READY_RC="3"):
            invoke()
        check(hm.lander_entry(t)["verdict"], prior, "handover: a failed repeat preserves the earlier verdict")
        real_run = subprocess.run

        def lost_ready(cmd, *args, **kwargs):
            if cmd[0] != ready:
                return real_run(cmd, *args, **kwargs)
            # Exercise the real GraphQL ready reader, not just a nonzero stand-in exit.
            check(hm.common.ready_pr(dict(row)), False, "handover: a lost GraphQL reply reports ready as failed")
            return subprocess.CompletedProcess(cmd, 1, "", "ready reply lost")

        with patch.object(hm.subprocess, "run", side_effect=lost_ready):
            rc, text = invoke()
        check((rc, "verdict retained" in text, row["draft"], hm.lander_entry(t)["verdict"]["pr"]),
              (3, True, False, 7), "handover: ready despite a lost response keeps the new verdict")

        def timed_out_ready(cmd, *args, **kwargs):
            if cmd[0] != ready:
                return real_run(cmd, *args, **kwargs)
            row["draft"] = False
            raise subprocess.TimeoutExpired(cmd, 120)

        hm.lander_update(key, lambda e: e.update(verdict=prior))
        with patch.object(hm.subprocess, "run", side_effect=timed_out_ready):
            rc, text = invoke()
        check((rc, "verdict retained" in text, hm.lander_entry(t)["verdict"]["pr"]), (3, True, 7),
              "handover: a timeout after readiness keeps the verdict")
        row["draft"] = True
        hm.lander_update(key, lambda e: e.update(verdict=prior))
        reads = []

        def readback_denied(method, path, **kwargs):
            if method == "GET" and path.endswith("/pulls/7"):
                reads.append(path)
                if len(reads) > 1:
                    return 503, None
            return api(method, path, **kwargs)

        with patch.object(hm.common, "api", side_effect=readback_denied), patch.dict(os.environ, HANDOVER_READY_RC="3"):
            rc, text = invoke()
        check((rc, "verdict retained" in text, hm.lander_entry(t)["verdict"]["pr"]), (3, True, 7),
              "handover: an unreadable ready read-back keeps the verdict")
        for label in ("hold", hm.LANDER_HOLD):
            hm.lander_update(key, lambda e: e.update(verdict=prior))
            with patch.dict(row, draft=False, labels=[{"name": label}]), patch.dict(os.environ, HANDOVER_READY_RC="3"):
                rc, text = invoke()
            check((rc, "taken back" in text, hm.lander_entry(t)["verdict"]), (3, True, prior),
                  "handover: a confirmed disarmed " + label + " restores the prior verdict")
        with patch.dict(row, draft=False, labels=[{"name": "hold"}], auto_merge={"merge_method": "rebase"}), \
                patch.dict(os.environ, HANDOVER_READY_RC="3"):
            rc, text = invoke()
        check((rc, "verdict retained" in text, hm.lander_entry(t)["verdict"]["pr"]), (3, True, 7),
              "handover: a hold whose auto-merge is still armed cannot erase tracking")
        hm.write_state(t, dict(run, hold="the keel holds it (--hold)"))
        rc, text = invoke()
        got = hm.lander_entry(t)["verdict"]
        check((rc, got["head"], got["tree"], got["pr"], got["session"], bool(got["at"])),
              (0, t.tip, git(wt, "rev-parse", "HEAD^{tree}"), 7, sid, True), "handover: records the head, tree, PR, time and session")
        check(json.load(open(calls))[-1], "--hold", "handover: a held launch passes its hold to pr ready")
        check(hm.common.closing_kind(text), "lander", "handover: success prints the lander closing line")
        # A refusal-only entry can age out, but a verdict must survive another branch's store write.
        pruned = hm.lander_read()
        pruned[key] = dict(hm.fresh_entry(), verdict=got)
        hm.prune_entries(pruned)
        check(pruned[key]["verdict"], got, "handover: verdict survives pruning")
        os.remove(review)
        write(os.environ["REVIEW_GATE_LOG"], {})
        refuses("logged skip", "handover: no current skip is no review proof")
        skip = dict(ts=iso(), repo=wt, project=t.repo, branch=branch, phase="finish", skipped="build-reviewed clean")
        write(os.environ["REVIEW_GATE_LOG"], skip)
        br = hm.yard_br()
        with patch.object(hm, "yard_br", return_value=br):
            # The round ref is authoritative even when a failed save leaves the old reviewed JSON in place.
            br._SYNCED[(wt, branch)] = True  # all round writes in this fixture stay local
            ref = br.round_ref(branch)
            sha, why = br.append(wt, branch, "a later unanswered stop",
                                 "round 1 phase=finish session=" + sid + " found=1 armed=1", push=False)
            check((bool(sha), why), (True, None), "handover: the later armed stop is recorded on the actual ref")
            write(review, reviewed)
            with patch.object(br, "save", side_effect=PermissionError("save refused")):
                try:
                    br.save(br.where(wt, "finish")[0], dict(reviewed, ended=None, outcome=None))
                except PermissionError:
                    pass
            check(json.load(open(review)), reviewed, "handover: a refused reopen save leaves the stale reviewed record")
            check(br.ref_stop(wt, branch), (1, None), "handover: the actual ref reader sees the unanswered stop")
            refuses("armed stop", "handover: a stale reviewed record cannot overrule the armed ref")
            os.remove(review)
            with patch.object(br, "covers", return_value=(True, "covered")):
                refuses("armed stop", "handover: logged skip coverage cannot overrule the armed ref")
            git(wt, "update-ref", ref, git(wt, "rev-parse", "HEAD^{tree}"))
            write(review, reviewed)
            check(br.ref_stop(wt, branch)[0], None, "handover: a non-commit round ref is unreadable")
            refuses("round ref does not read", "handover: an unreadable ref cannot credit a reviewed record")
            os.remove(review)
            with patch.object(br, "covers", return_value=(True, "covered")):
                refuses("round ref does not read", "handover: an unreadable ref cannot credit a logged skip")
            git(wt, "update-ref", "-d", ref)
            with patch.object(br, "covers", return_value=(True, "covered")):
                check(invoke(dry=True)[0], 0, "handover: a current logged skip rechecks coverage")
                with open(os.environ["REVIEW_GATE_LOG"]) as f:
                    logged = f.read()
                with open(os.environ["REVIEW_GATE_LOG"], "w") as f:
                    f.write('{"ts": "2026-12-0\n' + logged)
                check(invoke(dry=True)[0], 0, "handover: a torn row of the shared review log leaves a valid skip readable")
                with open(os.environ["REVIEW_GATE_LOG"], "w") as f:
                    f.write(logged)
                path = br.where(wt, "finish")[0]
                real_read = type(path).read_text

                def denied_record(p, *args, **kwargs):
                    if p == path:
                        raise PermissionError("review record denied")
                    return real_read(p, *args, **kwargs)

                write(review, reviewed)
                with patch.object(type(path), "read_text", denied_record):
                    refuses("record does not read", "handover: a denied review record cannot fall through to a valid skip")
                path.write_text("{torn")
                refuses("malformed JSON", "handover: malformed review JSON cannot fall through to a valid skip")
                for malformed in (None, [], {}, dict(reviewed, session=None)):
                    write(review, malformed)
                    refuses("malformed record", "handover: malformed review shape cannot fall through to a valid skip")
                os.remove(review)
                path.symlink_to(path.with_name("absent-review"))
                refuses("dangling link", "handover: a dangling review link is not an absent record")
                path.unlink()
                write(review, dict(reviewed, session="earlier-session"))
                check(invoke(dry=True)[0], 0, "handover: an older finish record cannot hide this run's valid skip")
                for changed in ({"outcome": "cap"}, {"ended": None}):
                    write(review, dict(reviewed, **changed))
                    refuses("review loop", "handover: a logged skip cannot bypass this run's blocked or open loop")
                os.remove(review)
            with patch.object(br, "covers", return_value=(False, "code moved")):
                refuses("no longer covers", "handover: a logged skip alone cannot vouch for moved code")

            # Preflight must never heal or publish an unsent or diverged round ref, including inside covers.
            plan = os.path.join(root, "review-plan")
            with open(plan, "w") as f:
                f.write("#!" + sys.executable + "\nimport sys\n"
                        "assert sys.argv[1:] == ['plan', '--json', '--base', 'origin/main']\n"
                        "print('{\"principal\": false}')\n")
            os.chmod(plan, 0o755)
            build = dict(session="build-session", branch=branch, ended=time.time(), outcome="clean",
                         rounds=[{"reviewed": t.tip}])
            unsent, why = br.append(wt, branch, "unsent clean review", "clean session=build-session", push=False)
            check((bool(unsent), why), (True, None), "handover: an unsent round ref is prepared locally")

            def snapshot():
                return (git(wt, "for-each-ref"), git(remote, "for-each-ref"),
                        git(wt, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)"),
                        hm.lander_read(), os.path.exists(calls))

            def preflight(label, want_rc, word, **kwargs):
                if os.path.exists(calls):
                    os.remove(calls)
                br._SYNCED.pop((wt, branch), None)
                before = snapshot()
                writes = []

                def observe(cmd, *args, **kw):
                    if cmd[0] == "git" and any(verb in cmd[1:] for verb in
                            ("fetch", "push", "update-ref", "commit-tree", "mktree", "send-pack")):
                        writes.append(cmd)
                        return subprocess.CompletedProcess(cmd, 1, "", "preflight may not mutate round refs")
                    return real_run(cmd, *args, **kw)

                with patch.object(hm.subprocess, "run", side_effect=observe):
                    rc, text = invoke(**kwargs)
                check((rc, word in text, writes, snapshot() == before), (want_rc, True, [], True), label)

            with patch.object(br, "covering_record", return_value=(build, "the build's record")), \
                    patch.object(br, "oversight", return_value={"claude": br.ALL}), \
                    patch.object(br, "review_gate", return_value=plan):
                for source in ("ended review", "logged skip"):
                    if source == "ended review":
                        write(review, reviewed)
                    elif os.path.exists(review):
                        os.remove(review)
                    preflight("handover: dry " + source + " leaves unsent refs untouched", 0,
                              "would record verdict", dry=True)
                    with patch.object(hm.common, "required_contexts", return_value=[]):
                        preflight("handover: protection-refused " + source + " leaves unsent refs untouched", 3,
                                  "live protection")
                    with patch.object(hm, "lander_armed", return_value="verdict road is off"):
                        preflight("handover: road-refused " + source + " leaves unsent refs untouched", 3,
                                  "road is off")

                local, _ = br.append(wt, branch, "local round", "round 1 source=finish found=0", push=False)
                git(wt, "update-ref", ref, unsent)
                other, _ = br.append(wt, branch, "origin's newer stop",
                                     "round 1 source=finish found=1 armed=1", push=False)
                check((bool(local), bool(other), local != other), (True, True, True),
                      "handover: distinct local and remote round histories are prepared")
                # Both histories' objects exist here; only the bare fixture receives this remote tip.
                git(wt, "send-pack", remote, ref + ":" + ref)
                git(wt, "update-ref", ref, local)
                for source in ("ended review", "logged skip"):
                    if source == "ended review":
                        write(review, reviewed)
                    elif os.path.exists(review):
                        os.remove(review)
                    preflight("handover: diverged " + source + " refuses without replay or publication", 3,
                              "diverged", dry=True)
                before = snapshot()
                covered, why = br.covers(wt, "origin/main", audit=False, sync=False)
                check((covered, "diverged" in why, snapshot() == before), (False, True, True),
                      "handover: read-only skip coverage also refuses divergence without repair")
                git(wt, "update-ref", ref, unsent)
                preflight("handover: a readable newer remote stop is judged without updating the local ref", 3,
                          "armed stop", dry=True)
                with patch.object(br, "_ls_remote_origin", return_value=("f" * 40 + "\t" + ref + "\n", None)):
                    preflight("handover: unavailable remote history refuses without a fetch", 3,
                              "not readable here", dry=True)
                with patch.object(br, "_ls_remote_origin", return_value=("", "read refused")):
                    preflight("handover: unreadable origin refuses without synchronization", 3,
                              "round ref does not read", dry=True)
    with patch.dict(sys.modules, stalls_tick=argparse.Namespace(LANDER_ROADS=True)):
        check("no verdict road" in hm.tick_roads("verdict"), True, "handover: an old tick leaves verdict unarmed")
    with patch.dict(sys.modules, stalls_tick=argparse.Namespace(VERDICT_ROAD=True)):
        check(hm.tick_roads("verdict"), None, "handover: S4's tick switch arms the verdict road")


def verdict_cases():
    """finish-two-phase S3: every row of the verdict table and --road red against a selected-fields REST stub."""
    vm = m.common.load_source("afr_verdict", os.path.join(B, "autofinish-run"))
    root = os.path.join(T, "verdict")
    repo, wt, remote = [os.path.join(root, n) for n in ("repo", "worktree", "origin.git")]
    os.makedirs(root)
    git(T, "init", "-q", "--bare", remote)
    git(T, "init", "-q", "-b", "main", repo)
    os.makedirs(os.path.join(repo, ".github", "workflows"))
    with open(os.path.join(repo, ".github", "main-protection.json"), "w") as f:
        json.dump({"required_status_checks": {"checks": [{"context": "check"}, {"context": "linux"}]}}, f)
    with open(os.path.join(repo, ".github", "workflows", "automerge.yml"), "w") as f:
        f.write("HOLD: ${{ contains(github.event.pull_request.labels.*.name, 'hold') || contains(github.event.pull_request.labels.*.name, 'lander-hold') }}\n"
                "            | grep -qxE 'hold|lander-hold'; then\n")
    with open(os.path.join(repo, "AGENTS.md"), "w") as f:
        f.write("- check: `true`\n")
    with open(os.path.join(repo, "CHANGELOG.md"), "w") as f:
        f.write("# Changelog\n\n## Unreleased\n\n- base\n")
    with open(os.path.join(repo, "code.py"), "w") as f:
        f.write("value = 1\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    git(repo, "remote", "add", "origin", "https://github.com/test/verdict.git")
    git(repo, "config", "url." + remote + ".insteadOf", "https://github.com/test/verdict.git")
    branch = "claude/laptop/2026-12-06-verdict"
    git(repo, "worktree", "add", "-qb", branch, wt)
    with open(os.path.join(wt, "code.py"), "a") as f:
        f.write("added = 2\n")
    with open(os.path.join(wt, "CHANGELOG.md"), "a") as f:
        f.write("- branch change\n")
    git(wt, "commit", "-qam", "work")
    h1 = git(wt, "rev-parse", "HEAD")
    t1 = git(wt, "rev-parse", "HEAD^{tree}")
    git(repo, "send-pack", remote, branch + ":refs/heads/" + branch, "main:refs/heads/main")
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    git(repo, "update-ref", "refs/remotes/origin/" + branch, h1)

    # the follow's guard: a path the new head adds that stands untracked or ignored here stays put (traps-overlay)
    aw = os.path.join(root, "added")
    git(T, "init", "-q", "-b", "main", aw)
    with open(os.path.join(aw, ".gitignore"), "w") as f:
        f.write("gen.txt\n")
    git(aw, "add", ".")
    git(aw, "commit", "-qm", "a")
    a_old = git(aw, "rev-parse", "HEAD")
    with open(os.path.join(aw, "gen.txt"), "w") as f:
        f.write("tracked\n")
    os.makedirs(os.path.join(aw, "dir"))
    with open(os.path.join(aw, "dir", "x"), "w") as f:
        f.write("x\n")
    git(aw, "add", "-f", "gen.txt", "dir/x")
    git(aw, "commit", "-qm", "b")
    a_new = git(aw, "rev-parse", "HEAD")
    git(aw, "checkout", "-q", a_old)
    check(vm._added_in_the_way(aw, a_old, a_new), None, "follow guard: nothing standing in the way passes")
    with open(os.path.join(aw, "gen.txt"), "w") as f:
        f.write("LOCAL\n")
    got = vm._added_in_the_way(aw, a_old, a_new) or ""
    check(("gen.txt" in got, "the tree stays" in got), (True, True), "follow guard: an ignored file the new head adds blocks")
    os.remove(os.path.join(aw, "gen.txt"))
    with open(os.path.join(aw, "dir"), "w") as f:
        f.write("a file where a folder comes\n")
    got = vm._added_in_the_way(aw, a_old, a_new) or ""
    check("(dir)" in got, True, "follow guard: a file where the new head adds a folder blocks")
    os.remove(os.path.join(aw, "dir"))
    check(bool(vm._added_in_the_way(aw, a_old, "0" * 40)), True, "follow guard: a git that cannot answer blocks")

    t = vm.Tree(wt)
    key = vm.lander_key(t.primary, branch)
    sid = "verdict-session-1"
    real_pr = os.path.abspath(os.path.join(B, "..", "..", "wharf", "libexec", "pr"))

    def set_verdict(head=h1, tree_sha=t1, pr_num=17, at=None, session=sid, extra=None):
        rec = {"head": head, "tree": tree_sha, "pr": pr_num, "at": at or iso(120), "session": session}
        if extra:
            rec.update(extra)
        vm.lander_update(key, lambda e: e.update(verdict=rec, state=None,
                                                 relaunches={"login": 0, "limit": 0, "stand": 0, "red": 0},
                                                 hold=None), replace=True)
        return rec

    def set_run(outcome="stopped", gate="no-landing", hold=None, keel_hold=False, by="handed", ended=None,
                pushed=h1, session=sid, extra=None):
        row = {"started": iso(300), "session": session, "tip": h1, "by": by, "rule": "C",
               "window": t.session, "account": "acct-a", "ended": ended if ended is not None else iso(120),
               "outcome": outcome, "pr": 17, "gate": gate, "hold": hold, "keel_hold": keel_hold,
               "pushed": pushed, "base": "main", "base_tip": git(repo, "rev-parse", "main")}
        if extra:
            row.update(extra)
        vm.write_state(t, row)

    # Strict selected-fields REST stub: returns only documented fields for each route, raises on unexpected routes.
    state = {
        "pr": {"number": 17, "state": "open", "merged": False, "merged_at": None,
               "head": {"sha": h1, "ref": branch}, "base": {"ref": "main"}, "draft": False,
               "labels": [], "auto_merge": {"merge_method": "rebase"}, "mergeable_state": "clean",
               "node_id": "PR_v17", "html_url": "https://github.com/test/verdict/pull/17", "title": "work"},
        "contexts": ["check", "linux"],
        "check_runs": {},
        "status": {},
        "statuses": [],
        "runs": {},
        "run_jobs": {},
        "jobs": {},
        "annotations": {},
        "comments": [],
        "user": "acct-owner",
        "labels_posted": [],
        "disarmed": 0,
    }

    def api(method, path, body=None, **kwargs):
        if method == "GET" and path == "/user":
            return (200, {"login": state["user"]}) if state["user"] else (503, None)
        if method == "GET" and "/pulls?state=open" in path:
            if state["pr"]["state"] == "open":
                return 200, [{"number": state["pr"]["number"], "head": dict(state["pr"]["head"]),
                              "base": dict(state["pr"]["base"]), "draft": state["pr"]["draft"],
                              "labels": list(state["pr"]["labels"]), "auto_merge": state["pr"].get("auto_merge")}]
            return 200, []
        if method == "GET" and path == "/repos/test/verdict/pulls/17":
            return 200, dict(state["pr"])
        if method == "GET" and path == "/repos/test/verdict/branches/main/protection/required_status_checks":
            return (200, {"contexts": list(state["contexts"])}) if state["contexts"] is not None else (503, None)
        if method == "GET" and "/check-runs?check_name=" in path:
            sha = path.split("/commits/")[1].split("/check-runs")[0]
            q = path.split("check_name=")[1].split("&")[0]
            ctx = urllib.parse.unquote(q)
            rows = state["check_runs"].get((sha, ctx), [])
            return (200, {"check_runs": list(rows)}) if rows is not None else (503, None)
        if method == "GET" and "/commits/" in path and "/status?" in path:
            sha = path.split("/commits/")[1].split("/status?")[0]
            rows = state["status"].get(sha, [])
            at = 100 * (int((re.findall(r"[?&]page=(\d+)", path) or ["1"])[0]) - 1)
            return (200, {"statuses": list(rows[at:at + 100])}) if rows is not None else (503, None)
        if method == "GET" and "/commits/" in path and "/statuses?" in path:
            return 200, list(state["statuses"])
        if method == "GET" and "/actions/runs/" in path and "/jobs?" in path:
            rid = path.split("/actions/runs/")[1].split("/jobs?")[0]
            if "filter=all" in path:
                return 200, {"jobs": list(state.get("attempt_jobs", []))}
            return 200, {"jobs": list(state["run_jobs"].get(rid, []))}
        if method == "GET" and "/actions/runs/" in path and "/attempts/" in path:
            return 200, {"jobs": list(state.get("attempt_jobs", []))}
        if method == "GET" and "/actions/runs/" in path:
            rid = path.split("/actions/runs/")[1].split("?")[0]
            r = state["runs"].get(rid)
            return (200, dict(r)) if r else (404, None)
        if method == "GET" and "/actions/jobs/" in path:
            jid = path.split("/actions/jobs/")[1].split("?")[0]
            if jid in state["jobs"] and state["jobs"][jid] is None:
                return 503, None
            j = state["jobs"].get(jid)
            return (200, dict(j)) if j else (404, None)
        if method == "GET" and "/check-runs/" in path and "/annotations" in path:
            jid = path.split("/check-runs/")[1].split("/annotations")[0]
            if jid in state["annotations"] and state["annotations"][jid] is None:
                return 503, None
            return 200, list(state["annotations"].get(jid, []))
        if method == "GET" and "/issues/17/comments?" in path:
            return (200, list(state["comments"])) if state["comments"] is not None else (503, None)
        if method == "POST" and path == "/repos/test/verdict/labels":
            return 201, {}
        if method == "POST" and path == "/repos/test/verdict/issues/17/labels":
            for lbl in (body or {}).get("labels") or []:
                state["labels_posted"].append(lbl)
                if not any(x.get("name") == lbl for x in state["pr"]["labels"]):
                    state["pr"]["labels"].append({"name": lbl})
            return 200, state["pr"]["labels"]
        if method == "POST" and path == "/graphql":
            if "disablePullRequestAutoMerge" in (body or {}).get("query", ""):
                state["disarmed"] += 1
                state["pr"]["auto_merge"] = None
                return 200, {"data": {"disablePullRequestAutoMerge": {"clientMutationId": None}}}
            raise AssertionError("unexpected GraphQL " + str(body))
        raise AssertionError("unexpected GitHub call %s %s" % (method, path))

    pr_stub = os.path.join(root, "pr-stub")
    merge_calls_file = os.path.join(root, "merge-calls.jsonl")
    with open(pr_stub, "w") as f:
        f.write("#!" + sys.executable + "\n" + '''import json, os, subprocess, sys
# supports --verdict
if sys.argv[1] == "carry":
    if os.environ.get("CARRY_LOG"):
        open(os.environ["CARRY_LOG"], "a").write(json.dumps(sys.argv[1:]) + "\\n")
    if os.environ.get("STUB_CARRY_OUT"):
        print(os.environ["STUB_CARRY_OUT"])
        sys.exit(int(os.environ.get("STUB_CARRY_RC", "0")))
    sys.exit(subprocess.call([sys.executable, os.environ["REAL_PR"]] + sys.argv[1:]))
if sys.argv[1] == "carried":
    open(os.environ["CARRIED_LOG"], "a").write(json.dumps(sys.argv[1:]) + "\\n")
    print("Carries: nothing")
    sys.exit(0)
if sys.argv[1] == "merge":
    assert "--verdict" in sys.argv and "--head" in sys.argv
    open(os.environ["MERGE_LOG"], "a").write(json.dumps({"argv": sys.argv[1:], "sid": os.environ.get("CLAUDE_CODE_SESSION_ID")}) + "\\n")
    rc = int(os.environ.get("STUB_MERGE_RC", "0"))
    print(os.environ.get("STUB_MERGE_OUT", "merged [verdict#17 (work)](u17): ok"))
    sys.exit(rc)
sys.exit(2)
''')
    os.chmod(pr_stub, 0o755)
    carried_log = os.path.join(root, "carried.jsonl")

    env = {"REAL_PR": real_pr, "CARRIED_LOG": carried_log, "MERGE_LOG": merge_calls_file}

    with patch.dict(os.environ, env), patch.object(vm.common, "api", side_effect=api), \
            patch.object(vm, "pr_bin", return_value=pr_stub), \
            patch.object(vm, "kick_backlog", lambda: None), \
            patch.object(vm, "queue_home", return_value=None), \
            patch.object(vm, "account_pick", lambda *a, **k: ("acct-a", None, "stub pick")), \
            patch.object(vm, "detach", lambda *a, **k: None), \
            patch.object(vm, "await_verdict", lambda *a, **k: ("started", "stub")):

        # 0. No verdict record
        vm.lander_update(key, lambda e: e.pop("verdict", None), replace=True)
        check(vm.lander_verdict(t)[0], 0, "verdict: absent record is a quiet no-op (exit 0)")

        # 1. Row 6: pending check, within verdict-wait and past verdict-wait (R10)
        set_run()
        set_verdict(at=iso(600))
        state["check_runs"] = {(h1, "check"): [{"id": 10, "name": "check", "status": "in_progress", "conclusion": None}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "pending"}]}
        rc, text = vm.lander_verdict(t)
        check((rc, "pending" in text, "overdue" in text, bool(vm.lander_entry(t).get("verdict"))),
              (3, True, False, True), "verdict Row 6: pending within verdict-wait waits quietly")
        set_verdict(at=iso(7 * 3600))
        rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), bool(vm.lander_entry(t).get("verdict"))),
              (3, True, True), "verdict Row 6: pending past default 6h verdict-wait raises overdue, still watched")
        cfg_vw = os.path.join(os.environ["REGATTA_CONFIG"], "wharf-runs", "verdict-wait")
        os.makedirs(os.path.dirname(cfg_vw), exist_ok=True)
        with open(cfg_vw, "w") as f:
            f.write("2\n")
        set_verdict(at=iso(3 * 3600))
        rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), "2h" in text), (3, True, True),
              "verdict Row 6: custom wharf-runs/verdict-wait=2 raises at 3h")
        os.remove(cfg_vw)

        # 2. Row 4: owner's hold and lander-hold wait
        set_verdict(at=iso(600))
        state["pr"]["labels"] = [{"name": "hold"}]
        rc, text = vm.lander_verdict(t)
        check((rc, "owner's" in text, bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict Row 4: PR labelled hold waits for the owner's tap")
        state["pr"]["labels"] = [{"name": vm.LANDER_HOLD}]
        rc, text = vm.lander_verdict(t)
        check((rc, vm.LANDER_HOLD in text), (3, True), "verdict Row 4: lander-hold waits")
        state["pr"]["labels"] = []

        # 3. Row 8: DIRTY PR defers to today's refinish road
        state["pr"]["mergeable_state"] = "dirty"
        rc, text = vm.lander_verdict(t)
        check((rc, "refinish" in text, bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict Row 8: DIRTY PR defers to today's refinish road")
        # a record that followed a restack while the tree stayed behind (a lock, dirt) tries the follow again here,
        # so refinish finds HEAD on the PR's head (the S3 landing's review, round 2)
        followed = "f" * 40
        state["pr"]["head"]["sha"] = followed
        set_verdict(head=followed, extra={"from_heads": [h1]})
        tried = []
        with patch.object(vm, "_verdict_ensure_tree", side_effect=lambda tt, vv: tried.append(vv["head"]) or False):
            rc, text = vm.lander_verdict(t, dry=True)
            check((rc, tried), (3, []), "verdict Row 8: --dry moves no tree on a followed DIRTY head")
            rc, text = vm.lander_verdict(t)
        check((rc, "refinish" in text, tried), (3, True, [followed]),
              "verdict Row 8: a DIRTY followed head whose tree stayed behind tries the follow again")
        state["pr"]["head"]["sha"] = h1
        set_verdict()
        state["pr"]["mergeable_state"] = "clean"

        # 4. Row 5: green armed (< 30m waits, >= 30m overdue) & green unarmed (< 10m waits, >= 10m merges once)
        state["check_runs"] = {(h1, "check"): [{"id": 11, "name": "check", "status": "completed",
                                                "conclusion": "success", "completed_at": iso(120)}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "success", "updated_at": iso(120)}]}
        set_verdict(at=iso(900))
        state["pr"]["auto_merge"] = {"merge_method": "rebase"}
        rc, text = vm.lander_verdict(t)
        check((rc, "auto-merge is armed" in text, "overdue" in text), (3, True, False),
              "verdict Row 5: green with auto-merge armed < 30 min waits")
        set_verdict(at=iso(3000), extra={"green_at": iso(2000)})
        rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict Row 5: green with auto-merge armed >= 30 min raises overdue, still watched")

        # Green completed long before handover: green_since clamped to >= v['at'], not immediately overdue
        state["check_runs"] = {(h1, "check"): [{"id": 11, "name": "check", "status": "completed",
                                                "conclusion": "success", "completed_at": iso(3600)}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "success", "updated_at": iso(3600)}]}
        set_verdict(at=iso(120))
        state["pr"]["auto_merge"] = {"merge_method": "rebase"}
        rc, text = vm.lander_verdict(t)
        check((rc, "auto-merge is armed" in text, "overdue" in text), (3, True, False),
              "verdict Row 5: green_done before handover clamps to v['at'] (not immediately overdue)")
        # First unarmed observation records unarmed_at and waits 10 min even when v['at'] > 10 min ago
        state["pr"]["auto_merge"] = None
        set_verdict(at=iso(900))
        rc, text = vm.lander_verdict(t)
        check((rc, "< 10 min" in text, bool(vm.lander_entry(t)["verdict"].get("unarmed_at")), os.path.exists(merge_calls_file)),
              (3, True, True, False),
              "verdict Row 5: first unarmed green records unarmed_at and waits 10 min despite old v['at']")
        # Armed clears unarmed_at
        state["pr"]["auto_merge"] = {"merge_method": "rebase"}
        rc, text = vm.lander_verdict(t)
        check((rc, vm.lander_entry(t)["verdict"].get("unarmed_at")), (3, None),
              "verdict Row 5: armed auto-merge clears unarmed_at")
        # Unarmed green >= 10 min: dry says would merge, writes nothing; transient pr: merge refused clears merge_tried & returns 3; live merges ONCE
        state["pr"]["auto_merge"] = None
        set_verdict(at=iso(900), extra={"unarmed_at": iso(700)})
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "would merge" in text, os.path.exists(merge_calls_file)), (0, True, False),
              "verdict Row 5: unarmed green >= 10 min --dry says would merge, runs nothing")
        with patch.dict(os.environ, STUB_MERGE_RC="1", STUB_MERGE_OUT="pr: merge refused — GitHub 502"):
            rc, text = vm.lander_verdict(t)
        check((rc, "temporarily refused" in text, vm.lander_entry(t)["verdict"].get("merge_tried")),
              (3, True, None), "verdict Row 5: transient pr: merge refused clears merge_tried and returns 3")
        # Persistent pr: merge refused keeps merge_tried set and emits overdue past 30 min (no infinite retry loop)
        os.remove(merge_calls_file)
        set_verdict(at=iso(3000), extra={"green_at": iso(2400), "unarmed_at": iso(700)})
        with patch.dict(os.environ, STUB_MERGE_RC="1", STUB_MERGE_OUT="pr: merge refused — HTTP 405 Pull Request is not mergeable"):
            rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), vm.lander_entry(t)["verdict"].get("merge_tried")),
              (3, True, h1), "verdict Row 5: persistent pr: merge refused retains merge_tried and raises overdue past 30 min")
        rc, text = vm.lander_verdict(t)
        calls_list = [json.loads(l) for l in open(merge_calls_file).read().splitlines()] if os.path.exists(merge_calls_file) else []
        check((rc, text.startswith("overdue:"), len(calls_list)), (3, True, 1),
              "verdict Row 5: persistent merge refusal is not retried on the next tick")
        # CAS mismatch on _verdict_update prevents concurrent pr merge --verdict
        os.remove(merge_calls_file)
        v_stale = set_verdict(at=iso(900), extra={"unarmed_at": iso(700)})
        vm.lander_update(key, lambda e: e.update(verdict=dict(v_stale, at=iso(10))))
        rc_cas, txt_cas = vm._verdict_run_merge(t, v_stale, pr_stub, 600.0)
        check((rc_cas, "changed concurrently" in txt_cas, os.path.exists(merge_calls_file)), (3, True, False),
              "verdict Row 5: CAS mismatch on merge_tried aborts before calling pr merge")
        # A head that moved during the merge wait (a restack's push) is a re-read, never a dead road's card
        v_mv = set_verdict(at=iso(900), extra={"unarmed_at": iso(700)})
        state["pr"]["head"]["sha"] = "e" * 40
        with patch.dict(os.environ, STUB_MERGE_RC="1", STUB_MERGE_OUT="pr: NOT merged — the PR's head moved after the check"):
            rc_mv, txt_mv = vm._verdict_run_merge(t, v_mv, pr_stub, 600.0)
        check((rc_mv, "verdict re-reads" in txt_mv), (3, True),
              "verdict Row 5: pr: NOT with a moved head waits (3), no DEAD_ROAD_RC")
        state["pr"]["head"]["sha"] = h1
        v_nm = set_verdict(at=iso(900), extra={"unarmed_at": iso(700)})
        with patch.dict(os.environ, STUB_MERGE_RC="1", STUB_MERGE_OUT="pr: NOT merged — a hold label is on the PR"):
            rc_nm, txt_nm = vm._verdict_run_merge(t, v_nm, pr_stub, 600.0)
        check((rc_nm, "re-judge" in txt_nm), (vm.DEAD_ROAD_RC, True),
              "verdict Row 5: pr: NOT at the recorded head stays a dead road")
        # a registry caught mid-write is told apart from a repo of another team: the first waits, the second is final
        for said, want in (("pr: NOT merged — the registry /x/repos.json does not parse (JSONDecodeError)", (3, None)),
                           ("pr: merge refused — the registry /x/repos.json does not parse (JSONDecodeError)", (3, None)),
                           ("pr: NOT merged — git gives no answer for the origin of ., so whose repo it is cannot be told", (3, None)),
                           ("pr: NOT merged — o/g is another team's repo: the PR stays open and merging is theirs", (vm.DEAD_ROAD_RC, h1))):
            v_un = set_verdict(at=iso(900), extra={"unarmed_at": iso(700)})
            with patch.dict(os.environ, STUB_MERGE_RC="1", STUB_MERGE_OUT=said):
                rc_un, _ = vm._verdict_run_merge(t, v_un, pr_stub, 600.0)
            check((rc_un, vm.lander_entry(t)["verdict"].get("merge_tried")), want, "verdict Row 5: %s" % said[17:60])
        if os.path.exists(merge_calls_file):
            os.remove(merge_calls_file)
        set_verdict(at=iso(900), extra={"unarmed_at": iso(700)})
        rc, text = vm.lander_verdict(t)
        calls_list = [json.loads(l) for l in open(merge_calls_file).read().splitlines()] if os.path.exists(merge_calls_file) else []
        check((rc, len(calls_list), calls_list[0]["sid"] if calls_list else None,
               "--verdict" in calls_list[0]["argv"], h1 in calls_list[0]["argv"]),
              (0, 1, sid, True, True), "verdict Row 5: unarmed green >= 10 min merges via pr merge --verdict --head")
        # Repeat while PR still shows open & unarmed: never merges a second time
        rc, text = vm.lander_verdict(t)
        calls_list = [json.loads(l) for l in open(merge_calls_file).read().splitlines()]
        check((rc, len(calls_list), "already tried" in text), (3, 1, True),
              "verdict Row 5: unarmed green is merged once (no second pr merge on same head)")

        # Held launch refused by REAL modules/wharf/libexec/pr re-judge!
        set_run(hold="mode ask — nothing lands by itself")
        set_verdict(at=iso(900), extra={"unarmed_at": iso(700)})
        pr_real_wrap = os.path.join(root, "pr-real-wrap")
        with open(pr_real_wrap, "w") as f:
            f.write("#!" + sys.executable + "\n" + '''import importlib.machinery, importlib.util, os, sys
# supports --verdict
loader = importlib.machinery.SourceFileLoader("pr_real_verdict", os.environ["REAL_PR"])
spec = importlib.util.spec_from_loader(loader.name, loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
pr_row = {"number": 17, "state": "open", "draft": False, "labels": [], "auto_merge": None,
          "head": {"sha": os.environ["PR_WANT_HEAD"], "ref": os.environ["PR_WANT_BRANCH"]},
          "base": {"ref": "main"}, "html_url": "https://github.com/test/verdict/pull/17", "title": "work"}
mod.common.token = lambda: "t"
mod.common.forge = lambda *a, **k: "github"
mod.common.repo_slug = lambda url: "test/verdict"
mod.common.find_pr = lambda s, b, tok=None: pr_row
mod.common.api = lambda m, p, body=None, tok=None, timeout=15: (200, [])
mod.common.merge_pr_waiting = lambda *a, **k: (print("REAL MERGE CALLED") or (True, "ok"))
mod.main()
''')
        os.chmod(pr_real_wrap, 0o755)
        with patch.object(vm, "pr_bin", return_value=pr_real_wrap), \
                patch.dict(os.environ, PR_WANT_HEAD=h1, PR_WANT_BRANCH=branch):
            rc, text = vm.lander_verdict(t)
        check((rc, "refused by pr re-judge" in text, "held at a ready PR" in text), (vm.DEAD_ROAD_RC, True, True),
              "verdict Row 5: real pr re-judge refuses a held launch on unarmed green (DEAD_ROAD_RC)")
        set_run()

        # 5. Row 9: GitHub never started a required job (regatta#1108 / R9) -> local road, never --road red!
        set_verdict(at=iso(600))
        state["check_runs"] = {(h1, "check"): [{"id": 20, "name": "check", "status": "completed",
                                                "conclusion": "failure", "started_at": iso(300),
                                                "details_url": "https://github.com/test/verdict/actions/runs/500/job/20"}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "success"}]}
        state["runs"] = {"500": {"id": 500, "status": "completed", "conclusion": "failure", "created_at": iso(300)}}
        state["jobs"] = {"20": {"id": 20, "status": "completed", "conclusion": "failure",
                                "steps": [], "runner_name": None, "runner_id": None}}
        state["annotations"] = {"20": [{"message": "The job was not started because recent account payments have failed"}]}
        rc, text = vm.lander_verdict(t)
        check((rc, "local road" in text, vm.lander_entry(t)["relaunches"]["red"]), (3, True, 0),
              "verdict Row 9: never-started check run takes local road, never starts --road red")
        # Direct --road red also refuses never-started
        check(isinstance(vm.road_red(t, vm.read_state(t)), vm.Refusal), True,
              "verdict Row 9: --road red refuses a never-started check directly")

        # A mixed failure must not wait for the never-started peer's rerun once the real red's rerun is spent.
        mixed = {(h1, "check"): state["check_runs"][(h1, "check")],
                 (h1, "linux"): [{"id": 23, "name": "linux", "status": "completed", "conclusion": "failure",
                                  "started_at": iso(-60),
                                  "details_url": "https://github.com/test/verdict/actions/runs/501/job/23"}]}
        real_run = {"id": 501, "status": "completed", "conclusion": "failure", "created_at": iso(-60)}
        real_job = {"id": 23, "status": "completed", "conclusion": "failure",
                    "steps": [{"name": "test"}], "runner_name": "box-1", "runner_id": 1}
        spent = [{"body": "<!-- pr-restack rerun=501 -->", "user": {"login": "acct-owner"}}]
        with patch.dict(state, check_runs=mixed, runs={**state["runs"], "501": real_run,
                                                       "500": dict(state["runs"]["500"], created_at=iso(-60))},
                        jobs={**state["jobs"], "23": real_job}, comments=spent):
            for order in (["check", "linux"], ["linux", "check"]):
                set_verdict(at=iso(600))
                with patch.object(vm, "_verdict_required", return_value=(order, None)):
                    rc, text = vm.lander_verdict(t, dry=True)
                    check((rc, "--road red" in text, "waiting on pr restack" in text,
                           vm.lander_entry(t)["relaunches"]["red"]), (0, True, False, 0),
                          "mixed failures: spent real rerun reaches --road red in either context order")
                    check(vm.road_red(t, vm.read_state(t)), None,
                          "mixed failures: the direct red road sees no available never-started rerun")
                    # A check run alone is not the context's proof: its same-name status ran and failed.
                    status = {"context": "check", "state": "failure",
                              "target_url": "https://github.com/test/verdict/actions/runs/502"}
                    with patch.dict(state, status={h1: [status]}, statuses=[status],
                                    runs={**state["runs"], "502": dict(real_run, id=502)},
                                    run_jobs={"502": [dict(real_job, id=24)]},
                                    jobs={**state["jobs"], "24": dict(real_job, id=24)}):
                        rc, text = vm.lander_verdict(t, dry=True)
                        check((rc, "waiting on pr restack" in text, "500" in text), (3, True, True),
                              "mixed sources: same-name executed failed status keeps the check's unspent move")
                        check(isinstance(vm.road_red(t, vm.read_state(t)), vm.Refusal), True,
                              "mixed sources: the direct red road also waits for that move")
                    state["comments"] = []
                    rc, text = vm.lander_verdict(t, dry=True)
                    check((rc, "run 501" in text, "500" in text), (3, True, False),
                          "mixed failures: only the genuine failure's unspent rerun holds the verdict")
                    state["comments"] = spent
                    with patch.dict(state["jobs"], {"20": None}):
                        rc, text = vm.lander_verdict(t, dry=True)
                    check((rc, "unread" in text), (3, True),
                          "mixed failures: an unread never-started proof waits in either context order")

        # The never-started check's rerun is spent and main has not moved, so nothing but the same-name status holds the
        # red road: one with no verdict yet waits in both callers, and only one that ran and failed starts it.
        peer = {"context": "check", "state": "failure",
                "target_url": "https://github.com/test/verdict/actions/runs/502"}
        spent = [{"body": "<!-- pr-restack rerun=500 -->", "user": {"login": "acct-owner"}}]
        run_502 = {"id": 502, "status": "completed", "conclusion": "failure", "created_at": iso(-60)}
        filler = [{"context": "advisory-%d" % i, "state": "success"} for i in range(100)]
        for name, rows, run, dead_job, want in (
                ("pending", [dict(peer, state="pending")], run_502, False, "wait"),
                ("unread (HTTP 503)", None, run_502, False, "wait"),
                ("failed, its run going again", [peer], dict(run_502, status="in_progress"), False, "wait"),
                ("failed, its run's jobs unread", [peer], run_502, None, "wait"),
                ("failed, its job never started", [peer], run_502, True, "local"),
                ("failed for real, on the statuses' second page", filler + [peer], run_502, False, "red")):
            job = dict(state["jobs"]["20"], id=24) if dead_job else dict(real_job, id=24)
            with patch.dict(state, status={h1: rows}, statuses=[peer], comments=spent,
                            check_runs={(h1, "check"): state["check_runs"][(h1, "check")],
                                        (h1, "linux"): [{"id": 21, "name": "linux", "status": "completed",
                                                         "conclusion": "success"}]},
                            runs={"500": dict(state["runs"]["500"], created_at=iso(-60)), "502": run},
                            run_jobs={"502": [job]}, jobs={**state["jobs"], "24": None if dead_job is None else job},
                            annotations={**state["annotations"], "24": state["annotations"]["20"]}):
                set_verdict(at=iso(600))
                rc, text = vm.lander_verdict(t, dry=True)
                check((rc, "--road red" in text, "pending or unread" in text, "local road" in text),
                      {"wait": (3, False, True, False), "local": (3, False, False, True),
                       "red": (0, True, False, False)}[want],
                      "same-name status %s beside a spent never-started check: %s" % (name, want))
                check(isinstance(vm.road_red(t, vm.read_state(t)), vm.Refusal), want != "red",
                      "  the direct red road agrees")

        # Status context whose Actions run failed with never-started jobs -> local road too
        state["check_runs"] = {(h1, "check"): [{"id": 21, "name": "check", "status": "completed", "conclusion": "success"}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "failure",
                                 "target_url": "https://github.com/test/verdict/actions/runs/501"}]}
        state["statuses"] = [{"id": 1, "context": "linux", "state": "failure",
                              "target_url": "https://github.com/test/verdict/actions/runs/501"}]
        state["runs"]["501"] = {"id": 501, "status": "completed", "conclusion": "failure", "created_at": iso(300)}
        state["run_jobs"]["501"] = [{"id": 22, "status": "completed", "conclusion": "failure"}]
        state["jobs"]["22"] = {"id": 22, "status": "completed", "conclusion": "failure",
                               "steps": [], "runner_name": None, "runner_id": None}
        state["annotations"]["22"] = [{"message": "The job was not started because recent account payments have failed"}]
        rc, text = vm.lander_verdict(t)
        check((rc, "local road" in text, vm.lander_entry(t)["relaunches"]["red"]), (3, True, 0),
              "verdict Row 9: never-started status run takes local road, never starts --road red")
        # D1-A: no-steps/no-runner WITHOUT NOT_STARTED_RE annotation is NOT never-started -> goes to --road red
        state["annotations"]["22"] = []
        state["comments"] = [{"body": "<!-- pr-restack rerun=501 -->", "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "--road red" in text), (0, True),
              "verdict Row 9/D1-A: no-steps/no-runner without NOT_STARTED_RE annotation goes to --road red")
        # Unread job/annotations API error waits (exit 3), never launches --road red!
        state["annotations"]["22"] = None
        rc, text = vm.lander_verdict(t)
        check((rc, "unread" in text, vm.lander_entry(t)["relaunches"]["red"]), (3, True, 0),
              "verdict Row 9: unread annotations error waits instead of launching --road red")
        state["annotations"]["22"] = [{"message": "The job was not started because recent account payments have failed"}]
        # Green earlier attempt + never-started rerun -> still local road, not --road red
        state["jobs"]["22"]["run_attempt"] = 2
        state["jobs"]["22"]["run_id"] = 501
        state["jobs"]["22"]["name"] = "linux"
        state["attempt_jobs"] = [{"name": "linux", "status": "completed", "conclusion": "success",
                                  "steps": [{"name": "t"}], "runner_name": "box-1", "runner_id": 1}]
        rc, text = vm.lander_verdict(t)
        check((rc, "local road" in text), (3, True),
              "verdict Row 9: green attempt 1 + never-started rerun still takes local road")
        # Cancelled required context beside never-started failure -> waits, never enters local road
        state["check_runs"] = {(h1, "check"): [{"id": 21, "name": "check", "status": "completed", "conclusion": "cancelled"}],
                               (h1, "linux"): []}
        rc, text = vm.lander_verdict(t)
        check((rc, "cancelled" in text, "local road" in text), (3, True, False),
              "verdict Row 9: cancelled required check beside never-started failure waits, never enters local road")
        # action_required is not in VERDICT_RED_CONCLUSIONS (matches pr restack) -> waits, never deadlocks restack
        state["check_runs"] = {(h1, "check"): [{"id": 21, "name": "check", "status": "completed", "conclusion": "action_required"}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "success"}]}
        rc, text = vm.lander_verdict(t)
        check((rc, "unknown conclusion" in text), (3, True),
              "verdict: action_required conclusion waits cleanly instead of deadlocking pr restack")
        # R10 (the build review, round 2): an unknown conclusion past verdict-wait is raised like a pending one
        rec_at = vm.lander_entry(t)["verdict"]["at"]
        vm.lander_update(key, lambda e: e["verdict"].update(at=iso(7 * 3600)))
        rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), "past verdict-wait 6h" in text, bool(vm.lander_entry(t).get("verdict"))),
              (3, True, True, True), "verdict Row 6: an action_required check at 7h raises overdue, still watched")
        vm.lander_update(key, lambda e: e["verdict"].update(at=rec_at))
        # Non-Actions check run (no run_id, /actions/jobs -> 404) & workflow startup_failure (404): never deadlocks as unread
        state["check_runs"] = {(h1, "check"): [{"id": 77, "name": "check", "status": "completed",
                                                "conclusion": "failure", "started_at": iso(-60)}],
                               (h1, "linux"): []}
        state["comments"] = []
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "--road red" in text), (0, True),
              "verdict: non-Actions check run failure (no run_id / 404 job) routes to --road red, not unread deadlock")
        state["check_runs"] = {(h1, "check"): [{"id": 78, "name": "check", "status": "completed",
                                                "conclusion": "startup_failure", "started_at": iso(-60)}],
                               (h1, "linux"): []}
        state["annotations"]["78"] = [{"message": "Invalid workflow file"}]
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "--road red" in text), (0, True),
              "verdict: workflow startup_failure (404 job, YAML error annotation) routes to --road red")
        state["annotations"]["78"] = [{"message": "The job was not started because recent account payments have failed"}]
        rc, text = vm.lander_verdict(t)
        check((rc, "local road" in text), (3, True),
              "verdict: workflow startup_failure (404 job, NOT_STARTED_RE annotation) routes to local road")
        # _verdict_required fails closed when main-protection.json is missing/unreadable or empty
        with patch.object(vm.common, "required_contexts", return_value=["check", "linux"]):
            check(vm._verdict_required(t, "test/verdict", "no-such-base")[0], None,
                  "verdict: _verdict_required fails closed when main-protection.json cannot be read")
        state["attempt_jobs"] = []

        # 6. Row 7: real red (ran and failed) -> wait while pr restack has a move, then --road red (cap 1 -> STUCK_RC)
        before_main = iso(300)
        after_main = iso(-60)
        state["check_runs"] = {(h1, "check"): [{"id": 29, "name": "check", "status": "completed",
                                                "conclusion": "failure", "started_at": before_main,
                                                "details_url": "https://github.com/test/verdict/actions/runs/599/job/29"}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "success"}]}
        state["runs"]["599"] = {"id": 599, "status": "completed", "conclusion": "failure", "created_at": before_main}
        state["jobs"]["29"] = {"id": 29, "status": "completed", "conclusion": "failure",
                               "steps": [{"name": "test"}], "runner_name": "box-1", "runner_id": 1}
        state["comments"] = []
        state["pr"]["auto_merge"] = {"merge_method": "rebase"}
        rc, text = vm.lander_verdict(t)
        check((rc, "waiting on pr restack" in text, "stale base" in text), (3, True, True),
              "verdict Row 7: stale red waits for pr restack rebase")
        state["comments"] = [{"body": "<!-- pr-restack red-from=%s -->" % h1, "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "--road red" in text), (0, True),
              "verdict Row 7: stale red after red-from mark leaves no restack move -> --road red")
        state["check_runs"] = {(h1, "check"): [{"id": 30, "name": "check", "status": "completed",
                                                "conclusion": "failure", "started_at": after_main,
                                                "details_url": "https://github.com/test/verdict/actions/runs/600/job/30"}],
                               (h1, "linux"): []}
        state["runs"]["600"] = {"id": 600, "status": "completed", "conclusion": "failure", "created_at": after_main}
        state["jobs"]["30"] = {"id": 30, "status": "completed", "conclusion": "failure",
                               "steps": [{"name": "test"}], "runner_name": "box-1", "runner_id": 1}
        state["comments"] = []
        state["pr"]["auto_merge"] = {"merge_method": "rebase"}
        rc, text = vm.lander_verdict(t)
        check((rc, "waiting on pr restack" in text, vm.lander_entry(t)["relaunches"]["red"]), (3, True, 0),
              "verdict Row 7: real red with rerun unasked waits for pr restack")
        # Once pr restack already asked its rerun (no move left): dry says would start --road red
        state["comments"] = [{"body": "<!-- pr-restack rerun=600 -->\nrerun asked", "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "--road red" in text, vm.lander_entry(t)["relaunches"]["red"]), (0, True, 0),
              "verdict Row 7: no restack move left --dry would start --road red, spends nothing")
        # Live: starts --road red, puts lander-hold on PR and disarms auto-merge BEFORE start, spends red cap (1)
        state["labels_posted"].clear()
        state["disarmed"] = 0
        rc, text = vm.lander_verdict(t)
        check((rc, vm.LANDER_HOLD in state["labels_posted"], state["disarmed"] >= 1,
               vm.lander_entry(t)["relaunches"]["red"]),
              (0, True, True, 1), "verdict Row 7: starts --road red with lander-hold + disarm and spends cap 1")
        # While the red fix finish is running, verdict waits on the live session first
        rc, text = vm.lander_verdict(t)
        check((rc, "run is going" in text), (3, True), "verdict Row 7: waits while red session is running")
        # After red finish ends while lander-hold is still on the PR, verdict waits on lander-hold
        st_red = vm.read_state(t)
        st_red.update(ended=iso(10), outcome="stopped", gate="no-landing")
        vm.write_state(t, st_red)
        rc, text = vm.lander_verdict(t)
        check((rc, vm.LANDER_HOLD in text), (3, True), "verdict Row 7: waits while lander-hold is active")
        # After lander-hold is lifted: second red start is STUCK_RC!
        state["pr"]["labels"] = []
        rc, text = vm.lander_verdict(t)
        check((rc, "red road is spent" in text), (vm.STUCK_RC, True),
              "verdict Row 7: second red start via verdict is STUCK_RC")
        # Also verify direct --by lander --road red is STUCK_RC
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            rc_direct = vm.main([wt, "--by", "lander", "--road", "red", "--dry"])
        check(rc_direct, vm.STUCK_RC, "verdict Row 7: direct --by lander --road red past cap is STUCK_RC")

        # An older run that ran and failed beneath a newer never-started rerun stays a real red (not local road!)
        set_run()
        set_verdict(at=iso(600))
        state["check_runs"] = {(h1, "check"): [
            {"id": 35, "name": "check", "status": "completed", "conclusion": "failure", "started_at": after_main,
             "details_url": "https://github.com/test/verdict/actions/runs/605/job/35"},
            {"id": 30, "name": "check", "status": "completed", "conclusion": "failure", "started_at": after_main,
             "details_url": "https://github.com/test/verdict/actions/runs/600/job/30"},
        ], (h1, "linux"): []}
        state["runs"]["605"] = {"id": 605, "status": "completed", "conclusion": "failure", "created_at": after_main}
        state["jobs"]["35"] = {"id": 35, "status": "completed", "conclusion": "failure",
                               "steps": [], "runner_name": None, "runner_id": None}
        state["annotations"]["35"] = []
        state["comments"] = [{"body": "<!-- pr-restack rerun=605 -->", "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "--road red" in text), (0, True),
              "verdict Row 9/7: never-started rerun cannot hide an earlier red that ran")

        # 7. Row 2 & Row 3: restacked head vs foreign push vs closed PR vs draft PR
        # Advance main with a new list-only commit and rebase branch -> h2 (pr carry says CARRY!)
        with open(os.path.join(repo, "CHANGELOG.md"), "a") as f:
            f.write("- main change\n")
        git(repo, "commit", "-qam", "main changelog")
        m2 = git(repo, "rev-parse", "main")
        git(repo, "send-pack", remote, "main:refs/heads/main")
        git(repo, "update-ref", "refs/remotes/origin/main", m2)
        # Create restacked commit h2 off m2 with same code.py + merged CHANGELOG.md in a temp branch
        git(repo, "checkout", "-q", "-b", "restack-tmp", m2)
        with open(os.path.join(repo, "code.py"), "a") as f:
            f.write("added = 2\n")
        with open(os.path.join(repo, "CHANGELOG.md"), "a") as f:
            f.write("- branch change\n")
        git(repo, "commit", "-qam", "work (restacked)")
        h2 = git(repo, "rev-parse", "HEAD")
        t2 = git(repo, "rev-parse", "HEAD^{tree}")
        # Also create a code-changed commit h3 (pr carry says RUN!)
        with open(os.path.join(repo, "code.py"), "a") as f:
            f.write("sneaky = 3\n")
        git(repo, "commit", "-qam", "work (edited)")
        h3 = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-q", "main")
        git(repo, "branch", "-qD", "restack-tmp")
        git(repo, "send-pack", remote, "+" + h2 + ":refs/heads/" + branch)
        git(repo, "update-ref", "refs/remotes/origin/" + branch, h2)

        # Foreign push (no comment): clears verdict, DEAD_ROAD_RC
        set_run()
        set_verdict(head=h1, tree_sha=t1)
        state["pr"]["head"]["sha"] = h2
        state["comments"] = []
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, bool(vm.lander_entry(t).get("verdict"))), (vm.DEAD_ROAD_RC, True),
              "verdict Row 3: foreign push --dry returns DEAD_ROAD_RC without clearing")
        rc, text = vm.lander_verdict(t)
        check((rc, vm.lander_entry(t).get("verdict")), (vm.DEAD_ROAD_RC, None),
              "verdict Row 3: foreign push clears verdict with DEAD_ROAD_RC")

        # Spoofed comment from another user: still rejected!
        set_verdict(head=h1, tree_sha=t1)
        state["comments"] = [{"body": "<!-- pr-restack pushed=%s -->" % h2, "user": {"login": "stranger"}}]
        rc, text = vm.lander_verdict(t)
        check((rc, vm.lander_entry(t).get("verdict")), (vm.DEAD_ROAD_RC, None),
              "verdict Row 2/3: pushed= comment from a foreign login cannot move the record")

        # Own login comment, but code changed (pr carry says RUN): rejected!
        set_verdict(head=h1, tree_sha=t1)
        state["pr"]["head"]["sha"] = h3
        state["comments"] = [{"body": "<!-- pr-restack pushed=%s -->" % h3, "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t)
        check((rc, vm.lander_entry(t).get("verdict")), (vm.DEAD_ROAD_RC, None),
              "verdict Row 2/3: pr carry RUN refuses new head even with own pushed= comment")

        # Own login comment + real pr carry CARRY on h2: moves record AND worktree to h2!
        set_verdict(head=h1, tree_sha=t1)
        state["pr"]["head"]["sha"] = h2
        state["comments"] = [{"body": "<!-- pr-restack pushed=%s -->" % h2, "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "would follow restacked head" in text, vm.lander_entry(t)["verdict"]["head"], git(wt, "rev-parse", "HEAD")),
              (0, True, h1, h1), "verdict Row 2: restacked head --dry says would follow without mutating")
        rc, text = vm.lander_verdict(t)
        check((rc, "followed restacked head" in text, vm.lander_entry(t)["verdict"]["head"],
               vm.lander_entry(t)["verdict"]["tree"], git(wt, "rev-parse", "HEAD")),
              (0, True, h2, t2, h2), "verdict Row 2: verified restack moves verdict record and clean worktree to new head")

        # 8. Row 1: PR merges at the restacked head h2 -> settles as launched!
        rot_row = {"ts": iso(300), "host": "laptop", "repo": t.repo, "primary": t.primary, "slug": "test/verdict",
                   "main": "main", "branch": branch, "tip": h1, "session": sid, "started": iso(300),
                   "by": "handed", "outcome": "stopped", "gate": "no-landing", "pr": None, "pushed": h1,
                   "landing": None, "merged_at": None}
        with vm.rotation_lock() as rpath:
            with open(rpath, "a") as f:
                f.write(json.dumps(rot_row) + "\n")
        merged_z = "2026-12-06T12:00:00Z"
        state["pr"].update(state="closed", merged=True, merged_at=merged_z)
        rc, text = vm.lander_verdict(t, dry=True)
        check((rc, "would settle" in text, bool(vm.lander_entry(t).get("verdict"))), (0, True, True),
              "verdict Row 1: merged at restacked head --dry says would settle, keeps record")
        rc, text = vm.lander_verdict(t)
        st_after = vm.read_state(t)
        rot_after = [r for r in vm.read_rows(os.path.join(vm.LOGS, vm.ROTATION_LOG))
                     if r.get("session") == sid][-1]
        af_lines = open(os.path.join(t.common, "claude", vm.RECORD)).read().splitlines()
        day_log = open(os.path.join(vm.LOGS, "autofinish-%s.log" % vm.log_day())).read()
        carried_rows = [json.loads(l) for l in open(carried_log).read().splitlines()] if os.path.exists(carried_log) else []
        merged_norm = st_after["merged_at"]
        parsed_ok = (isinstance(merged_norm, str) and not merged_norm.endswith("Z")
                     and bool(datetime.datetime.fromisoformat(merged_norm))
                     and bool(datetime.datetime.fromisoformat(af_lines[-1].split()[0])))
        check((rc, vm.lander_entry(t).get("verdict"), st_after["outcome"], st_after["gate"],
               st_after["pr"], parsed_ok, rot_after["landing"], rot_after["merged_at"],
               rot_after["pr"], "launched %s #17" % branch in af_lines[-1], "via=verdict" in day_log,
               any(vm.common.RUN_LAUNCHED.match(l) for l in day_log.splitlines()),
               carried_rows[-1] if carried_rows else None),
              (0, None, "launched", None, 17, True, "settled", merged_norm, 17, True, True, True,
               ["carried", "--launched-via", "17"]),
              "verdict Row 1: Z merged_at normalized for Py3.9 fromisoformat; settles state, autofinished, rotation, day log via=verdict matching RUN_LAUNCHED, pr carried and clears verdict")
        merged_iso = merged_z

        # Already-settled fallback launch at v['head'] clears verdict without double-appending to autofinished
        af_count = len(open(os.path.join(t.common, "claude", vm.RECORD)).read().splitlines())
        set_verdict(head=h2, tree_sha=t2)
        rc, text = vm.lander_verdict(t)
        check((rc, "already settled" in text, vm.lander_entry(t).get("verdict"),
               len(open(os.path.join(t.common, "claude", vm.RECORD)).read().splitlines())),
              (0, True, None, af_count),
              "verdict Row 1: already-settled fallback launch at v['head'] clears verdict without double-settling")

        # --road red launch where branch auto-delete left pushed=None (end_tip=h2) clears cleanly (not DEAD_ROAD_RC)
        set_run(extra={"session": "red-sess-1", "outcome": "launched", "pr": 17, "pushed": None, "end_tip": h2})
        set_verdict(head=h1, tree_sha=t1)
        rc, text = vm.lander_verdict(t)
        check((rc, "already settled" in text, vm.lander_entry(t).get("verdict")), (0, True, None),
              "verdict Row 1: --road red launch with pushed=None and end_tip=pr_head clears verdict cleanly")

        # Unended session (including v['session']) waits BEFORE settling merge, draft clear, or pr_head != v['head']
        set_run(extra={"ended": None, "outcome": None})
        set_verdict(head=h1, tree_sha=t1)
        state["pr"].update(state="closed", merged=True, merged_at=merged_iso)
        state["pr"]["head"]["sha"] = h1
        rc, text = vm.lander_verdict(t)
        check((rc, "run is going" in text, bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict: unended handover session waits before settling a fast merge")
        state["pr"].update(state="open", merged=False, merged_at=None, draft=True)
        rc, text = vm.lander_verdict(t)
        check((rc, "run is going" in text, bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict: unended handover session waits before clearing draft PR")
        set_run()

        # lander-hold checked BEFORE pr_head != v['head'] so --road red push under lander-hold is not cleared
        set_verdict(head=h1, tree_sha=t1)
        state["pr"].update(state="open", draft=False, labels=[{"name": vm.LANDER_HOLD}])
        state["pr"]["head"]["sha"] = h3
        state["comments"] = []
        rc, text = vm.lander_verdict(t)
        check((rc, vm.LANDER_HOLD in text, bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict: lander-hold waits before pr_head != v['head'] (protects --road red / refinish pushes)")
        state["pr"]["labels"] = []

        # moved_since_stop('refinish') accepts restacked verdict head t.tip == v['head']
        set_verdict(head=h2, tree_sha=t2)
        t.tip = git(wt, "rev-parse", "HEAD")
        check(vm.moved_since_stop(t, {"tip": h1, "pushed": h1}, "refinish"), None,
              "verdict: moved_since_stop('refinish') accepts restacked verdict head")

        # merged=True without merged_at waits (exit 3), never clears as closed unmerged; missing head/base refs wait
        state["pr"].update(state="closed", merged=True, merged_at=None)
        rc, text = vm.lander_verdict(t)
        check((rc, "without merged_at" in text, bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict: merged=True without merged_at waits instead of clearing as closed unmerged")
        state["pr"].update(state="open", merged=False, merged_at=None)
        state["pr"]["base"]["ref"] = ""
        rc, text = vm.lander_verdict(t)
        check((rc, "refs did not read" in text, bool(vm.lander_entry(t).get("verdict"))), (3, True, True),
              "verdict: empty base.ref waits instead of failing open")
        state["pr"]["base"]["ref"] = "main"

        # Unrefunded refused --road red spend is refunded by settle_refused_spend rather than returning STUCK_RC
        set_run(extra={"session": "refused-red", "gate": vm.REFUSED, "outcome": "refused"})
        vm.lander_update(key, lambda e: e.update(
            relaunches=dict(e["relaunches"], red=1),
            spent={"road": "red", "session": "refused-red"},
            verdict={"head": h2, "tree": t2, "pr": 17, "at": iso(600), "session": sid},
        ))
        rc_r, txt_r = vm._verdict_start_red(t, vm.lander_entry(t), vm.lander_entry(t)["verdict"], "check", dry=True)
        check((rc_r, "would start --by lander --road red" in txt_r), (0, True),
              "verdict: _verdict_start_red refunds refused red spend before checking cap")
        # _verdict_start_red forwards stopped run's --rule M (preserving held_slice rights)
        set_run(extra={"rule": "M"})
        set_verdict(head=h2, tree_sha=t2)
        seen_argv = []
        with patch.object(vm, "main", side_effect=lambda a: seen_argv.append(list(a)) or 0):
            rc_m, _ = vm._verdict_start_red(t, vm.lander_entry(t), vm.lander_entry(t)["verdict"], "check", dry=False)
        check((rc_m, "--rule" in (seen_argv[0] if seen_argv else []), "M" in (seen_argv[0] if seen_argv else [])),
              (0, True, True), "verdict: _verdict_start_red forwards --rule M from stopped run")
        set_run()

        # Fast-automerge race with stale origin/main AND deleted branch ref on remote -> refreshes origin/main separately!
        m1_old = git(repo, "rev-parse", m2 + "~1")
        git(repo, "update-ref", "refs/remotes/origin/main", m1_old)
        git(repo, "send-pack", remote, ":refs/heads/" + branch)   # delete remote branch ref as automerge does
        set_run()
        set_verdict(head=h1, tree_sha=t1)
        state["pr"].update(state="closed", merged=True, merged_at=merged_iso)
        state["pr"]["head"]["sha"] = h2
        state["comments"] = [{"body": "<!-- pr-restack pushed=%s -->" % h2, "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t)
        check((rc, "followed restacked head" in text, vm.lander_entry(t)["verdict"]["head"],
               git(repo, "rev-parse", "refs/remotes/origin/main")),
              (0, True, h2, m2),
              "verdict Row 2/1: stale origin/main + deleted branch ref still refreshes origin/main and follows h2")
        rc, text = vm.lander_verdict(t)
        check((rc, "settled PR #17" in text, vm.lander_entry(t).get("verdict")), (0, True, None),
              "verdict Row 2/1: next call settles the restacked merge and clears verdict")

        # Owner login from helm/mention is accepted in _verdict_own_logins, and unreadable repos.json/helm/mention return None (wait)
        hm_file = os.path.join(os.environ["REGATTA_CONFIG"], "helm", "mention")
        os.makedirs(os.path.dirname(hm_file), exist_ok=True)
        with open(hm_file, "w") as f:
            f.write("@YardOwner\n")
        check("yardowner" in (vm._verdict_own_logins() or set()), True,
              "verdict: _verdict_own_logins includes helm/mention owner login case-insensitively")
        with open(hm_file, "wb") as f:
            f.write(b"\xff\xfe")
        check(vm._verdict_own_logins(), None,
              "verdict: unreadable helm/mention returns None instead of risking false foreign clear")
        os.remove(hm_file)
        bad_reg = os.path.join(root, "bad-repos.json")
        with open(bad_reg, "w") as f:
            f.write("{torn")
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=bad_reg):
            check(vm._verdict_own_logins(), None,
                  "verdict: unreadable repos.json returns None instead of silently ignoring machine_account")

        # Merge-commit fast-automerge: h2 merged into main via --no-ff BEFORE verdict runs -> uses pre-merge base m2 and follows!
        git(repo, "checkout", "-q", "main")
        git(repo, "merge", "-q", "--no-ff", h2, "-m", "Merge PR #17")
        m3 = git(repo, "rev-parse", "main")
        git(repo, "send-pack", remote, "main:refs/heads/main")
        git(repo, "update-ref", "refs/remotes/origin/main", m3)
        set_run()
        set_verdict(head=h1, tree_sha=t1)
        state["pr"].update(state="closed", merged=True, merged_at=merged_iso, merge_commit_sha=m3)
        state["pr"]["head"]["sha"] = h2
        state["comments"] = [{"body": "<!-- pr-restack pushed=%s -->" % h2, "user": {"login": "acct-owner"}}]
        rc, text = vm.lander_verdict(t)
        check((rc, "followed restacked head" in text, vm.lander_entry(t)["verdict"]["head"]), (0, True, h2),
              "verdict Row 2/1: merge-commit merge uses pre-merge base for pr carry instead of clearing DEAD_ROAD_RC")
        rc, text = vm.lander_verdict(t)
        check((rc, "settled PR #17" in text, vm.lander_entry(t).get("verdict")), (0, True, None),
              "verdict Row 2/1: merge-commit restacked head settles as launched on next call")
        # Restore main back to m2 for subsequent cases
        git(repo, "reset", "--hard", "-q", m2)
        git(repo, "send-pack", remote, "+" + m2 + ":refs/heads/main")
        git(repo, "update-ref", "refs/remotes/origin/main", m2)
        state["pr"].pop("merge_commit_sha", None)

        # _verdict_green retries moving worktree ONLY when t.tip is a verified prior verdict head (never resets unpushed local commits!)
        git(wt, "reset", "--hard", "-q", h1)
        with open(os.path.join(wt, "local_only.txt"), "w") as f:
            f.write("unpushed work\n")
        git(wt, "add", "local_only.txt")
        git(wt, "commit", "-qm", "local unpushed commit")
        h_local = git(wt, "rev-parse", "HEAD")
        t.tip = h_local
        set_verdict(head=h2, tree_sha=t2, at=iso(3000),
                    extra={"green_at": iso(2400), "unarmed_at": iso(700), "from_heads": [h1]})
        state["pr"].update(state="open", merged=False, merged_at=None, draft=False, auto_merge=None)
        state["pr"]["head"]["sha"] = h2
        state["check_runs"] = {(h2, "check"): [{"id": 91, "name": "check", "status": "completed", "conclusion": "success", "completed_at": iso(2400)}],
                               (h2, "linux"): []}
        state["status"] = {h2: [{"context": "linux", "state": "success", "updated_at": iso(2400)}]}
        rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), git(wt, "rev-parse", "HEAD")), (3, True, h_local),
              "verdict Row 5: _verdict_ensure_tree refuses to reset away unpushed local commits not in from_heads")
        git(wt, "reset", "--hard", "-q", h1)
        t.tip = h1
        with open(os.path.join(wt, "code.py"), "a") as f:
            f.write("# dirty\n")
        rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), git(wt, "rev-parse", "HEAD")), (3, True, h1),
              "verdict Row 5: dirty worktree blocking head follow past 30 min raises overdue")
        git(wt, "checkout", "-q", "--", "code.py")
        os.remove(merge_calls_file)
        rc, text = vm.lander_verdict(t)
        check((rc, git(wt, "rev-parse", "HEAD"), os.path.exists(merge_calls_file)), (0, h2, True),
              "verdict Row 5: clean worktree at verified prior head retries moving to v['head'] before merging")
        t.tip = git(wt, "rev-parse", "HEAD")

        # 9. Closed unmerged PR and draft PR clear verdict with DEAD_ROAD_RC
        set_verdict(head=h2, tree_sha=t2)
        state["pr"].update(state="closed", merged=False, merged_at=None)
        rc, text = vm.lander_verdict(t)
        check((rc, "closed unmerged" in text, vm.lander_entry(t).get("verdict")), (vm.DEAD_ROAD_RC, True, None),
              "verdict Row 3: closed unmerged PR clears verdict with DEAD_ROAD_RC")
        set_verdict(head=h2, tree_sha=t2)
        state["pr"].update(state="open", draft=True)
        rc, text = vm.lander_verdict(t)
        check((rc, "draft" in text, vm.lander_entry(t).get("verdict")), (vm.DEAD_ROAD_RC, True, None),
              "verdict Row 3: draft PR (uncertain ready) clears verdict with DEAD_ROAD_RC")

        # Round 1 of the build review: the restack proof is restack's own (`pr carry --restack`), and only a
        # different patch clears; a carry git could not answer, or a pr without --restack, waits
        state["pr"].update(state="open", draft=False, merged=False, merged_at=None, auto_merge={"merge_method": "rebase"})
        state["pr"]["head"]["sha"] = h2
        state["comments"] = [{"body": "<!-- pr-restack pushed=%s -->" % h2, "user": {"login": "acct-owner"}}]
        carry_log = os.path.join(root, "carry-calls.jsonl")
        for out, code, why in (("UNREAD git diff 1234abcd: fatal: bad object", "2", "a carry git could not answer"),
                               ("pr carry: unknown option --restack", "1", "a pr without --restack")):
            set_run()
            set_verdict(head=h1, tree_sha=t1)
            with patch.dict(os.environ, {"STUB_CARRY_OUT": out, "STUB_CARRY_RC": code, "CARRY_LOG": carry_log}):
                rc, text = vm.lander_verdict(t)
            check((rc, vm.lander_entry(t).get("verdict", {}).get("head")), (3, h1),
                  "verdict Row 2: %s waits, the record kept (never cleared as foreign)" % why)
        check("--restack" in json.loads(open(carry_log).read().splitlines()[-1]), True,
              "verdict Row 2: the restack proof asks pr carry --restack, restack's own, never CI's")
        set_run()
        set_verdict(head=h1, tree_sha=t1)
        with patch.dict(os.environ, {"STUB_CARRY_OUT": "RUN code.py differs between the two patches (its added or removed lines)",
                                     "STUB_CARRY_RC": "1"}):
            rc, text = vm.lander_verdict(t)
        check((rc, vm.lander_entry(t).get("verdict")), (vm.DEAD_ROAD_RC, None),
              "verdict Row 3: a different patch under an own mark still clears")

        # a core older than regatta#1108 cannot tell a never-started job: the verdict waits, never the red road
        saved = vm.common.__dict__.pop("job_not_started", None)
        try:
            ns = vm._verdict_never_started(None, h2, [{"ctx": "check"}])
        finally:
            if saved is not None:
                vm.common.job_not_started = saved
        check(ns, ("unread", "job_not_started unavailable"),
              "verdict Row 9: no job_not_started in the core reads unread, never ran")

        # a merge read between record()'s ended state and its rotation row: the settle waits for the row
        owed = "owed-sess"
        set_run(session=owed, ended=iso(60))
        set_verdict(head=h2, tree_sha=t2, session=owed)
        state["pr"].update(state="closed", merged=True, merged_at=merged_iso)
        state["comments"] = []
        rc, text = vm.lander_verdict(t)
        check((rc, "rotation row is not written yet" in text, bool(vm.lander_entry(t).get("verdict")),
               vm.read_state(t)["outcome"]), (3, True, True, "stopped"),
              "verdict Row 1: a run ended moments ago with no rotation row yet: the settle waits, nothing written")
        set_run(session=owed, ended=iso(vm.VERDICT_ROW_GRACE_S + 60))
        rc, text = vm.lander_verdict(t)
        day_log = open(os.path.join(vm.LOGS, "autofinish-%s.log" % vm.log_day())).read()
        check((rc, vm.lander_entry(t).get("verdict"), "rotation row not found" in day_log), (0, None, True),
              "verdict Row 1: past the grace a missing row is named on the settle's line, and the record settles")

        # --- the S3 finish review's fix round ---
        # finding 12: the restack marks and red rule the verdict copies from wharf's pr stay pr's
        prm = vm.common.load_source("pr_verdict_consts", real_pr)
        check([getattr(vm, k) == getattr(prm, k) for k in ("RESTACK_MARK", "RESTACK_DONE", "RESTACK_RED",
                                                             "RESTACK_RED_FROM", "RESTACK_RERUN")]
              + [vm.VERDICT_RED_CONCLUSIONS == prm.RED_CONCLUSIONS, vm.VERDICT_RUN_ID_RE.pattern == prm.RUN_ID_RE.pattern],
              [True] * 7, "verdict: the restack marks, red conclusions and run-id pattern match wharf's pr")
        # finding 5: GitHub's concurrent-merge 405 is transient; a bare number in the text is no status
        rx = vm._TRANSIENT_MERGE_RE.search
        check((bool(rx("pr: merge refused — Base branch was modified. Review and try the merge again.")),
               bool(rx("pr: merge refused — HTTP 502")), bool(rx("pr: merge refused — GitHub 502")),
               bool(rx("pr: merge refused — Pull Request #502 is not mergeable")),
               bool(rx("pr: merge refused — HTTP 405 Pull Request is not mergeable"))),
              (True, True, True, False, False),
              "verdict Row 5: base-branch-modified and HTTP 5xx are transient; #502 and a plain 405 are not")

        # findings 2 and 9: a red waiting on a pr restack that never acts is raised past verdict-wait, the clock from
        # the hand-over (first_at), never restarted by a follow
        set_run()
        state["pr"].update(state="open", merged=False, merged_at=None, draft=False, mergeable_state="clean",
                           labels=[], auto_merge={"merge_method": "rebase"})
        state["pr"]["head"]["sha"] = h1
        state["check_runs"] = {(h1, "check"): [{"id": 30, "name": "check", "status": "completed",
                                                "conclusion": "failure", "started_at": after_main,
                                                "details_url": "https://github.com/test/verdict/actions/runs/600/job/30"}],
                               (h1, "linux"): []}
        state["status"] = {h1: [{"context": "linux", "state": "success"}]}
        state["comments"] = []
        set_verdict(head=h1, tree_sha=t1, at=iso(600))
        rc, text = vm.lander_verdict(t)
        check((rc, "waiting on pr restack" in text, text.startswith("overdue:")), (3, True, False),
              "verdict Row 7: a red waiting on pr restack within verdict-wait waits quietly")
        set_verdict(head=h1, tree_sha=t1, at=iso(600), extra={"first_at": iso(7 * 3600)})
        rc, text = vm.lander_verdict(t)
        check((rc, text.startswith("overdue:"), "waiting on pr restack" in text, bool(vm.lander_entry(t).get("verdict"))),
              (3, True, True, True), "verdict Row 7: still waiting on pr restack 7h after the hand-over raises overdue")
        nxt = vm._verdict_next_record({"head": h1, "tree": t1, "pr": 17, "at": iso(3600), "session": sid}, h2, t2)
        again = vm._verdict_next_record(dict(nxt, at=iso(60)), h3, t2)
        check((nxt["first_at"] == iso(3600) or abs(vm._when(nxt["first_at"]).timestamp() - (time.time() - 3600)) < 5,
               again["first_at"] == nxt["first_at"]), (True, True),
              "verdict Row 2: a follow carries the hand-over's first_at, so R10's clock never restarts")

        # finding 7: the local road's placeholder is raised past verdict-wait like any wait with no verdict
        v7 = {"head": h1, "tree": t1, "pr": 17, "at": iso(7 * 3600), "session": sid}
        rc, text = vm.verdict_local_road(t, v7, state["pr"], {"check": "never started"})
        check((rc, text.startswith("overdue:"), "never started" in text, "`pr merge`" in text,
               "owner's admin merge or a rerun that starts" in text), (3, True, True, True, True),
              "verdict Row 9: a never-started job routes to pr merge, with no rerun or restack spent")

        # finding 8: a follow that moves the tree by stale_move says its line on stderr, never the verb's stdout
        out, err = io.StringIO(), io.StringIO()
        with patch.object(vm, "tip_relation", return_value="apart"), \
                patch.object(vm, "stale_move", side_effect=lambda tt, tip, br: print("autofinish-run: moved line") or None), \
                redirect_stdout(out), redirect_stderr(err):
            got = vm._verdict_follow_tree(t, t.tip, t.tip)
        check((got, out.getvalue(), "moved line" in err.getvalue()), (None, "", True),
              "verdict Row 2: stale_move's moved line goes to stderr inside lander verdict")

        # finding 6: the red start's own fault or exit is a wait with its words; main()'s environment is put back
        set_run()
        set_verdict(head=t.tip, tree_sha=git(wt, "rev-parse", "HEAD^{tree}"))

        def bad_start(argv):
            os.environ["CLAUDE_CONFIG_DIR"] = "/nowhere"
            print("a detail line")
            raise ValueError("boom")
        before_env = dict(os.environ)
        err = io.StringIO()
        with patch.object(vm, "main", side_effect=bad_start), redirect_stderr(err):
            rc_b, txt_b = vm._verdict_start_red(t, vm.lander_entry(t), vm.lander_entry(t)["verdict"], "check")
        check((rc_b, "ValueError: boom" in txt_b, "a detail line" in err.getvalue(), dict(os.environ) == before_env),
              (3, True, True, True), "verdict Row 7: a start that raises is a wait with its words, its env put back")
        set_verdict(head=t.tip, tree_sha=git(wt, "rev-parse", "HEAD^{tree}"))
        with patch.object(vm, "main", side_effect=SystemExit("autofinish-run: refused here")):
            rc_b, txt_b = vm._verdict_start_red(t, vm.lander_entry(t), vm.lander_entry(t)["verdict"], "check")
        check((rc_b, "refused here" in txt_b), (3, True), "verdict Row 7: a start's SystemExit is a wait, never escaping")

        # finding 1 (the skipper's pick a): a merged PR whose worktree sync.py removed settles by --repo --branch;
        # findings 3 and 4: a settle run again (its clear failed, or sync wrote the launch) writes nothing twice
        def vverb(*argv):
            # the verb in-process on this fixture's module (its pr, backlog and GitHub stand-ins), as verb() is on m's
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                rc = vm.lander_cmd(list(argv))
            return rc, out.getvalue() + err.getvalue()

        gone_b = "claude/laptop/2026-12-06-gone"
        gone_wt = os.path.join(root, "gone-wt")
        git(repo, "worktree", "add", "-qb", gone_b, gone_wt, "main")
        with open(os.path.join(gone_wt, "gone.txt"), "w") as f:
            f.write("gone\n")
        git(gone_wt, "add", "gone.txt")
        git(gone_wt, "commit", "-qm", "gone work")
        hg = git(gone_wt, "rev-parse", "HEAD")
        tg = git(gone_wt, "rev-parse", "HEAD^{tree}")
        git(repo, "worktree", "remove", "--force", gone_wt)
        git(repo, "branch", "-qD", gone_b)
        gkey = vm.lander_key(t.primary, gone_b)
        gsid = "gone-session-1"
        vg = {"head": hg, "tree": tg, "pr": 17, "at": iso(600), "session": gsid}
        vm.lander_update(gkey, lambda e: e.update(verdict=dict(vg)), replace=True)
        with vm.rotation_lock() as rpath:
            with open(rpath, "a") as f:
                f.write(json.dumps(dict(rot_row, branch=gone_b, session=gsid, tip=hg, pushed=hg)) + "\n")
        state["pr"].update(state="closed", merged=True, merged_at=merged_iso, draft=False)
        state["pr"]["head"] = {"sha": hg, "ref": gone_b}
        state["comments"] = []
        rc, said = vverb("verdict", "--worktree", gone_wt)
        check((rc, "--repo R --branch B" in said), (2, True),
              "verdict by a gone worktree's path: exit 2, naming --repo R --branch B")
        check((vverb("verdict")[0], vverb("verdict", "--worktree", wt, "--branch", gone_b)[0],
               vverb("verdict", "--repo", repo)[0]), (2, 2, 2),
              "verdict takes --worktree W, or --repo R --branch B, never both or half")
        rc, said = vverb("verdict", "--repo", repo, "--branch", gone_b, "--dry")
        check((rc, "would settle" in said, bool(vm.lander_read()[gkey].get("verdict"))), (0, True, True),
              "verdict by branch, worktree gone: --dry says would settle, writes nothing")
        af_path = os.path.join(t.common, "claude", vm.RECORD)
        launched_line = "launched %s #17" % gone_b
        with patch.object(vm, "_verdict_clear", side_effect=vm.StoreUnreadable("its entry is torn")):
            rc, said = vverb("verdict", "--repo", repo, "--branch", gone_b)
        check((rc, open(af_path).read().count(launched_line)), (3, 1),
              "verdict by branch: a settle whose clear fails exits 3 and has written its launch once")
        rc, said = vverb("verdict", "--repo", repo, "--branch", gone_b)
        day_log = open(os.path.join(vm.LOGS, "autofinish-%s.log" % vm.log_day())).read()
        gone_lines = [l for l in day_log.splitlines() if " %s launched" % gone_b in l and "via=verdict" in l]
        rot_gone = [r for r in vm.read_rows(os.path.join(vm.LOGS, vm.ROTATION_LOG)) if r.get("session") == gsid][-1]
        check((rc, "settled PR #17" in said, vm.lander_read().get(gkey, {}).get("verdict"),
               open(af_path).read().count(launched_line), len(gone_lines),
               "carries not read" in (gone_lines[0] if gone_lines else ""), rot_gone["landing"]),
              (0, True, None, 1, 1, True, "settled"),
              "verdict by branch, worktree gone: the next call settles once (autofinished, day log, rotation) and clears")
        vm.lander_update(gkey, lambda e: e.update(verdict=dict(vg)), replace=True)
        rc, said = vverb("verdict", "--repo", repo, "--branch", gone_b)
        check((rc, open(af_path).read().count(launched_line)), (0, 1),
              "verdict by branch: a launch already the branch's last line (sync's settle_landed) is not written again")
        state["pr"].update(state="open", merged=False, merged_at=None)
        vm.lander_update(gkey, lambda e: e.update(verdict=dict(vg)), replace=True)
        rc, said = vverb("verdict", "--repo", repo, "--branch", gone_b)
        check((rc, "no worktree here" in said, bool(vm.lander_read()[gkey].get("verdict"))), (vm.DEAD_ROAD_RC, True, True),
              "verdict by branch: an open PR with no worktree is the owner's (DEAD_ROAD_RC), the record kept")
        state["pr"]["head"] = {"sha": h2, "ref": branch}
        rc, said = vverb("verdict", "--repo", repo, "--branch", branch, "--dry")
        check((rc != 2, "no worktree here" in said), (True, False),
              "verdict by branch with its worktree here judges that worktree")


print("finish-two-phase S2: the hand-over facts, record and ready rollback")
handover_cases()

print("park-prevention S4: `lander wake` for a hold with no record reads its label on GitHub")
saved_pr = dict(PR)
pr(labels=("lander-hold",))
check(wake("hold-no-record"), (3, "holds: PR #7 carries `lander-hold`"), "the label on: exit 3, holds")
pr(labels=("other",))
check(wake("hold-no-record"), (0, "woken: `lander-hold` is off PR #7"), "the label off: exit 0, woken")
pr(labels=None)
check(wake("hold-no-record")[0], 4, "labels that do not read: exit 4, unknown (the park stays)")
LIST_OK[0] = False
check(wake("hold-no-record")[0], 4, "an open-PR list that does not read: exit 4")
LIST_OK[0] = True
PR.clear()
check(wake("hold-no-record"), (0, "woken: %s has no open pull request" % tree().branch), "no open pull request: woken")
PR.update(saved_pr)

print("  and for a held pull request, the other road's hold record, as road_hold refuses on it (the build review's round 1)")
hkey = m.lander_key(tree().primary, tree().branch)
saved_hold = entry().get("hold")
m.lander_update(hkey, lambda e: e.update(hold={"label": "lander-hold", "head": "abc1234", "reason": "round",
                                               "started": False}))
pr(labels=("other",))
held_line = (3, "holds: %s's hold (round at abc1234) stands in %s" % (tree().branch, m.lander_path()))
check(wake("pr-held"), held_line, "its record stands with the label off: exit 3, holds")
out = io.StringIO()
with redirect_stdout(out), redirect_stderr(io.StringIO()):
    rc = m.lander_cmd(["wake", "--repo", tree().primary, "--branch", tree().branch, "--code", "pr-held"])
check((rc, out.getvalue().strip()), held_line, "  the same read by --repo and --branch, as dispatch-queue's sweep asks")
m.lander_update(hkey, lambda e: e.update(hold={"label": "lander-hold", "head": "abc1234", "reason": "refinish",
                                               "started": True, "session": "s-ended"}))
with patch.object(m, "hold_over", lambda t, h: True):
    check(wake("pr-held"), (0, "woken: %s's hold (refinish at abc1234) ended: the next road takes it over" % tree().branch),
          "an ended hold the next road takes over: exit 0, woken")
with patch.object(m, "worktree_of", lambda repo, branch: None):
    check(wake("pr-held")[0], 4, "  one that may have ended, with no worktree here and no run record: exit 4, unknown")
    with patch.object(m, "hold_live", lambda sid: False), \
            patch.object(m, "run_record", lambda sid, strict=False: ("r", {"session": sid, "ended": "2026-12-01T00:00:00"})):
        check(wake("pr-held"), (0, "woken: %s's hold (refinish at abc1234) ended: the next road takes it over" % tree().branch),
              "  its session's run record says ended: woken with no worktree, as the next claim's fresh one judges (round 10)")
    with patch.object(m, "hold_live", lambda sid: True), \
            patch.object(m, "run_record", lambda sid, strict=False: ("r", {"session": sid, "ended": "2026-12-01T00:00:00"})):
        check(wake("pr-held")[0], 4, "  a run of it still live: exit 4, the park stays")
check(wake("pr-held")[0], 3, "  one still its road's (the real judge: no run record ends it): exit 3, holds")


def wake_reason(reason):
    """`lander wake --code pr-held --reason REASON`, as dispatch-queue's sweep asks for a parked road's own hold."""
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        rc = m.lander_cmd(["wake", "--worktree", W, "--code", "pr-held", "--reason", reason])
    return rc, out.getvalue().strip()


print("  a pr-held park's own road's unstarted record at the PR's head: road_hold waits on it again (the build review's round 2)")
m.lander_update(hkey, lambda e: e.update(hold={"label": "lander-hold", "head": "b" * 40, "reason": "refinish",
                                               "started": False}))
pr(sha="b" * 40, labels=("lander-hold",))
check(wake_reason("refinish"), (0, "woken: %s's hold (refinish at bbbbbbb) is its road's own, unstarted: road_hold waits "
                                   "on it again" % tree().branch), "the refinish road's own record at the head: exit 0, woken")
check(wake("pr-held")[0], 3, "  without --reason (no road named): exit 3, holds, as before")
check(wake_reason("relaunch")[0], 3, "  another road's reason: exit 3, holds (road_hold refuses it pr-held)")
pr(sha="c" * 40, labels=("lander-hold",))
check(wake_reason("refinish")[0], 3, "  the PR's head moved past the record: exit 3, holds (road_hold refuses it pr-held)")
LIST_OK[0] = False
check(wake_reason("refinish")[0], 4, "  an open-PR list that does not read: exit 4, unknown")
LIST_OK[0] = True
m.lander_update(hkey, lambda e: e.update(hold={"label": "lander-hold", "head": "b" * 40, "reason": "refinish",
                                               "started": True, "session": "s-live"}))
pr(sha="b" * 40, labels=("lander-hold",))
check(wake_reason("refinish")[0], 3, "  the same record once its session started: exit 3, holds")
m.lander_update(hkey, lambda e: e.pop("hold", None))
pr(labels=("lander-hold",))
check(wake("pr-held"), (0, "woken: no road's hold on %s is recorded in %s" % (tree().branch, m.lander_path())),
      "the record gone: exit 0, woken, the label left to hold-no-record's own count")
check(wake("hold-no-record")[0], 3, "  with the label on and no record, a hold with no record holds")
m.lander_update(hkey, lambda e: e.update(hold={"label": "lander-hold", "head": "abc1234", "reason": "round",
                                               "started": False}))
check(wake("hold-no-record"), (0, "woken: a hold record now stands for %s in %s" % (tree().branch, m.lander_path())),
      "a record written under the orphan label wakes it, the label still on: road_hold judges that record now (the fix round)")
out = io.StringIO()
with redirect_stdout(out), redirect_stderr(io.StringIO()):
    rc = m.lander_cmd(["wake", "--worktree", W, "--code", "hold-no-record", "--label-only"])
check((rc, out.getvalue().strip()), (3, "holds: PR #7 carries `lander-hold`"),
      "  --label-only (another host's read of the putter's park): this host's record proves nothing, the label holds "
      "(the landing's build review, round 4)")
print("  a draft pull request, or none open, lets road_hold's start through: woken (the landing's build review, round 4)")
pr(labels=("lander-hold",), draft=True)
check(wake("pr-held"), (0, "woken: PR #7 is a draft, which road_hold lets through"),
      "a pr-held park whose PR went back to draft, its record standing: exit 0, woken")
m.lander_update(hkey, lambda e: e.pop("hold", None))
check(wake("hold-no-record"), (0, "woken: PR #7 is a draft, which road_hold lets through"),
      "  a hold-no-record park on a draft, the orphan label still on: exit 0, woken")
m.lander_update(hkey, lambda e: e.update(hold={"label": "lander-hold", "head": "abc1234", "reason": "round",
                                               "started": False}))
PR.clear()
check(wake("pr-held"), (0, "woken: %s has no open pull request" % tree().branch),
      "  a pr-held park whose PR is no longer open, its record standing: exit 0, woken")
pr(labels=("lander-hold",))
check(wake("pr-held")[0], 3, "  and on a ready open PR the record holds, as before")
with patch.object(m, "open_pr_row", lambda t: (None, None)):
    check(wake("pr-held"), (0, "woken: %s's origin is not on GitHub: road_hold holds no pull request" % tree().branch),
          "  origin off GitHub, a record standing: road_hold holds no pull request, so a pr-held park wakes (round 6)")
    m.lander_update(hkey, lambda e: e.pop("hold", None))
    check(wake("hold-no-record"), (0, "woken: %s's origin is not on GitHub: road_hold holds no pull request"
                                   % tree().branch), "  and so does a hold-no-record park (round 5)")
m.lander_update(hkey, lambda e: e.update(hold=saved_hold) if isinstance(saved_hold, dict) else e.pop("hold", None))
PR.clear()
PR.update(saved_pr)


def lander_rc(argv):
    """lander_cmd's exit, argparse's usage exit included."""
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return m.lander_cmd(argv)
    except SystemExit as x:
        return x.code


check(lander_rc(["wake", "--worktree", W]), 2, "wake without --code: exit 2")
check(lander_rc(["show", "--worktree", W, "--code", "pr-held"]), 2, "  --code with another verb: exit 2")
check(lander_rc(["wake", "--worktree", W, "--code", "tip-held"]), 2, "  tip-held is origin's to judge, never lander wake's")
check(lander_rc(["wake", "--worktree", W, "--code", "stuck-key", "--reason", "refinish"]), 2,
      "  --reason names a pr-held park's road, and only it")
check(lander_rc(["wake", "--worktree", W, "--code", "pr-held", "--label-only"]), 2,
      "  --label-only goes with hold-no-record, and only it")

print("finish-two-phase S3: the verdict verb and the red road")
verdict_cases()


def resumed_finish_cases():
    """queue-root-cause S3 fix round: resumed refusal preserves lander/chain rules; stored_write runs after
    refusals and stale_move, fails back on missing/failing ask, and stored_end runs at finish settle."""
    t = tree()
    key = m.lander_key(t.primary, t.branch)
    m.lander_update(key, lambda e: e.update(
        wait={"on": "item", "key": "item:docs/x.md#D1"}, relaunches={"stand": 99}), replace=True)
    prev_stop = {"tip": t.tip, "ended": iso(60), "outcome": "stopped", "gate": "G4", "session": "s-prev"}
    # 1. by="lander" with resumed=True still runs lander_refusal (sets wait_key and enforces road caps)
    t_unb = tree()
    with patch.object(m, "automerge_refusal", return_value=None), \
            patch.object(m, "moved_since_stop", return_value=None), \
            patch.dict(m.ROAD_PREDICATES, {"unblocked": lambda _t, _p: None}):
        r_unb = m.refusal(t_unb, prev_stop, by="lander", road="unblocked", resumed=True)
    check((r_unb is None, getattr(t_unb, "wait_key", None)), (True, "item:docs/x.md#D1"),
          "resumed lander unblocked runs lander_refusal and sets t.wait_key")
    t_st = tree()
    with patch.object(m, "automerge_refusal", return_value=None):
        r_st = m.refusal(t_st, prev_stop, by="lander", road="stand", resumed=True)
    check(isinstance(r_st, m.Refusal) and r_st.rc == m.STUCK_RC, True,
          "resumed lander stand still enforces road cap (STUCK_RC)")
    # 2. by="chain" with resumed=True still runs chain_refusal
    r_ch = m.refusal(tree(), prev_stop, by="chain", resumed=True)
    check(isinstance(r_ch, m.Refusal) and "not stopped by the network" in r_ch, True,
          "resumed chain still enforces chain_refusal on non-network G4 stop")
    # 3. plain same-tip refusal is lifted for resumed ended non-launched prev, kept for live or launched
    check(m.refusal(tree(), prev_stop, by="handed", resumed=True), None,
          "resumed plain finish lifts same-tip refusal for ended non-launched prev")
    # the resume is spent on the run it started: a claim made again on its lost end word is a plain retry
    prev_ran = dict(prev_stop, started=iso(120))
    began = datetime.datetime.fromisoformat(prev_ran["started"]).timestamp()
    check([m.refusal(tree(), prev_ran, by="handed", resumed=at) is None for at in (began + 60, began - 60)], [True, False],
          "resumed plain finish lifts the refusal for the stop before the resume, never for a run the resume started")
    prev_live = dict(prev_stop, ended=None)
    check(bool(m.refusal(tree(), prev_live, by="handed", resumed=True)), True,
          "resumed plain finish still refuses unended prev")
    prev_launched = dict(prev_stop, outcome="launched")
    check(bool(m.refusal(tree(), prev_launched, by="handed", resumed=True)), True,
          "resumed plain finish still refuses launched prev")
    # 4. stored_write refuses with store_unread when ask is missing or answerapply reports store unread (exit 4),
    #    apply-retry on transient exit 4, and for_tip on permanent will_recur (exit 1) (answer-road-redo S9)
    t_sw = tree()
    ns = argparse.Namespace(resumed_from="old-1", queue_entry_id="e-1", queue_repo=R, by="handed", queue="fleet:k")
    with patch.object(m.common, "tool", return_value=None):
        w_miss = m.stored_write(t_sw, ns)
    check(isinstance(w_miss, m.Refusal) and w_miss.store_unread and w_miss.handback == "store-unread", True,
          "stored_write returns store_unread Refusal when helm's ask is absent")
    with patch.object(m.common, "tool", return_value=Path("/stub/ask")), \
            patch.object(m, "run_answer_apply", return_value=(4, "== the answer store did not read (exit 4): nothing applied\n", "")):
        w_unread = m.stored_write(t_sw, ns)
    check(isinstance(w_unread, m.Refusal) and w_unread.store_unread and w_unread.handback == "store-unread", True,
          "stored_write returns store_unread Refusal when answerapply exits 4 (store unread)")
    with patch.object(m.common, "tool", return_value=Path("/stub/ask")), \
            patch.object(m, "run_answer_apply", return_value=(4, "== the applied answers (docs/ask.md D1) did not push (rejected): worktree untouched\n", "")):
        w_retry = m.stored_write(t_sw, ns)
    check(isinstance(w_retry, m.Refusal) and not w_retry.store_unread and w_retry.handback == "apply-retry", True,
          "stored_write returns apply-retry Refusal when answerapply exits 4 (push retry)")
    with patch.object(m.common, "tool", return_value=Path("/stub/ask")), \
            patch.object(m, "run_answer_apply", return_value=(1, "== docs/ask.md D1: gitignored doc\n", "")):
        w_recur = m.stored_write(t_sw, ns)
    check(isinstance(w_recur, m.Refusal) and w_recur.for_tip, True,
          "stored_write returns for_tip Refusal when answerapply exits 1 (will_recur)")
    # 5. stored_write success converts Path to str (JSON-serializable for detach), records applied items and updates tip
    new_tip = "b" * 40
    with patch.object(m.common, "tool", return_value=Path("/stub/ask")), \
            patch.object(m, "run_answer_apply", return_value=(0, "== answers applied\napplied D1 docs/ask.md\n", "")), \
            patch.object(m, "git", return_value=new_tip), patch.object(m, "log"):
        w_ok = m.stored_write(t_sw, ns)
    check((w_ok, isinstance(t_sw.stored_ask, str), t_sw.stored_applied, t_sw.stored_entry, t_sw.tip),
          (None, True, [["D1", "docs/ask.md"]], "e-1", new_tip),
          "stored_write populates JSON-serializable stored_ask, stored_applied, stored_entry and updates tip")
    # 5b. a claim with no resume mark (limit_reput's relaunch of a resumed landing) runs answerapply too, and store unread
    # never hands it back; a non-claimed start with no queue home and no pending rows skips answerapply
    ns_re = argparse.Namespace(resumed_from=None, queue_entry_id="e-2", queue_repo=R, by="handed", queue="fleet:k")
    t_re, t_no = tree(), tree()
    with patch.object(m.common, "tool", return_value=Path("/stub/ask")), \
            patch.object(m, "queue_home", return_value=False), \
            patch.object(m, "run_answer_apply", return_value=(0, "== answers applied\napplied D1 docs/ask.md\n", "")) as ran, \
            patch.object(m, "git", return_value=new_tip), patch.object(m, "log"):
        w_re = m.stored_write(t_re, ns_re)
        w_no = m.stored_write(t_no, argparse.Namespace(resumed_from=None, queue_entry_id=None, queue_repo=None, by="handed", queue=None))
    check((w_re, t_re.stored_applied, t_re.stored_entry, w_no, ran.call_count), (None, [["D1", "docs/ask.md"]], "e-2", None, 1),
          "stored_write runs answerapply for every claimed finish, and skips unqueued starts with no store/pending rows")
    with patch.object(m.common, "tool", return_value=Path("/stub/ask")), \
            patch.object(m, "run_answer_apply", return_value=(4, "== the answer store did not read (exit 4): nothing applied\n", "")):
        check(m.stored_write(tree(), ns_re), None, "  a store that does not read hands back a resumed claim alone")
    # 6. stored_end passes --entry when settled, omits --entry when refused / never-started
    end_calls = []
    with patch.object(m.subprocess, "run", side_effect=lambda argv, **kw: end_calls.append(argv)):
        m.stored_end(t_sw, {"outcome": "launched", "gate": None, "session": ""})
        m.stored_end(t_sw, {"outcome": "never-started", "gate": m.REFUSED, "session": ""})
    check(("--entry" in end_calls[0] and "--end" in end_calls[0],
           "--entry" not in end_calls[1] and "--end" in end_calls[1]),
          (True, True),
          "stored_end passes --entry on settled finish and omits --entry on never-started/refused finish")
    # 7. start() refuses before stored_write when lock_refusal fails (no mutation on refused start)
    sw_calls = []
    ns_ref = argparse.Namespace(
        worktree=W, rule="C", by="handed", merge=False, hold=False, digest=None, session=None, on="here",
        why_session=None, priority=None, dry=False, queue="fleet:k", job="j1", queue_job_id=None,
        queue_lease_n=None, sent=False, sent_from=None, road=None, entry_land_by=None, entry_chain_by=None,
        skip_login=[], skip_until=None, skip_always=[], resumed_from="old-1", queue_entry_id="e-1",
        queue_repo=R, queued_tip=head(), stale_to=None)
    with patch.object(m, "lock_refusal", return_value="locked"), \
            patch.object(m, "stored_write", side_effect=lambda *a: sw_calls.append(1)):
        rc_ref = m.start(tree(), ns_ref)
    check((rc_ref == 3, sw_calls), (True, []),
          "start() refuses before calling stored_write on lock refusal")
    # 8. start_here() releases stored answers via stored_end when write_state raises OSError
    t_ws = tree()
    t_ws.ladder = (None, "default", False, None)
    t_ws.stored_waits, t_ws.stored_applied, t_ws.stored_ask, t_ws.stored_repo, t_ws.stored_entry = [], [], None, None, None
    ws_ends = []
    orig_tool = m.common.tool
    with patch.object(m, "account_pick", return_value=("acct-a", None, "picked")), \
            patch.object(m, "end_warm", return_value=None), \
            patch.object(m, "use_account"), \
            patch.object(m, "open_sessions", return_value=[]), \
            patch.object(m, "start_hold_reason", return_value=None), \
            patch.object(m.common, "tool", side_effect=lambda name: Path("/stub/ask") if name == "ask" else orig_tool(name)), \
            patch.object(m, "run_answer_apply", return_value=(3, "", "")), \
            patch.object(m, "write_state", side_effect=OSError("disk full")), \
            patch.object(m, "stored_end", side_effect=lambda t_, st_: ws_ends.append((t_.stored_ask, st_.get("outcome"), st_.get("gate")))):
        raised = False
        try:
            m.start_here(t_ws, ns_ref, None, "handed", "")
        except OSError:
            raised = True
    check((raised, ws_ends), (True, [("/stub/ask", "never-started", m.REFUSED)]),
          "start_here() calls stored_end when write_state raises OSError")


print("queue-root-cause S3 fix round: resumed refusal and stored answers")
resumed_finish_cases()

print("every writer under the lock")


def bump(n):
    t = tree()
    for _ in range(n):
        m.lander_update(m.lander_key(t.primary, t.branch), lambda e: e.update(starts=int(e.get("starts") or 0) + 1))


pids = []
for _ in range(6):
    pid = os.fork()
    if pid == 0:
        try:
            bump(20)
        finally:
            os._exit(0)
    pids.append(pid)
for pid in pids:
    os.waitpid(pid, 0)
check(entry().get("starts"), 120, "six writers at once, 20 writes each: none lost")
sys.exit(1 if fails else 0)

"""Origin-tip plumbing, push leases, local fast-forward, and wake_park=False (keel-approve-split S4), run by approve.sh."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

if not os.environ.get("APPROVE_T"):
    sys.exit("approve_tip.py: run it through approve.sh")
T, D = Path(os.environ["APPROVE_T"]), Path(__file__).resolve().parent
TIP = T / "tip"
os.environ["MEMO_SHEEP_STATE"] = str(TIP / "memo")
os.environ["MEMO_STATE_DIR"] = str(TIP / "keel")
sys.argv = ["keel"]
ld = importlib.machinery.SourceFileLoader("keel_tip", str(D.parent / "bin" / "keel"))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel_tip", ld))
sys.modules["keel_tip"] = k
ld.exec_module(k)

fails, TODAY = 0, k.dt.date.today().isoformat()


def check(got, want, name):
    global fails
    ok = got == want
    fails += not ok
    print("  ok   %s" % name if ok else "  FAIL %s\n    got:  %r\n    want: %r" % (name, got, want))


def git(*a, top=None, ok=True):
    r = subprocess.run(["git", "-C", str(top or TOP)] + list(a), capture_output=True, text=True)
    if ok and r.returncode:
        sys.exit("git %s: %s" % (" ".join(a), r.stderr.strip()))
    return r.stdout.strip()


ORIGIN, TOP, REL = TIP / "origin.git", TIP / "p" / "widget", "docs/widget-2026-12-24.md"
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(ORIGIN)], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", str(TOP)], check=True)
git("remote", "add", "origin", str(ORIGIN))
git("commit", "-q", "--allow-empty", "-m", "first")
git("push", "-q", "origin", "main")

DOC = """# Widget — a fixture (design, 2026-12-24)

Status: answered — 1 of 1 decision answered · action plan: 0 of 1 steps done · handed over 2026-12-24

One paragraph of the doc.

- **D\x31 — Which store** (context).
  - A — the file
  - B — the table

  Reversible: yes

  \u27a4 Recommended: A

  \u27a4 Answer: A

## Action plan

- **S1 — First** — it builds. · session `worker` · after: — · lines: 400 · status: not started

## Open feedback
"""
N, WOKE = [0], []


class Room:
    events, threads = [], []

    def __init__(self, *a, **kw):
        self.timeout = 5

    def call(self, name, args):
        if name == "live_events":
            evs = [e for e in Room.events if e["seq"] > args["after"]]
            return {"events": evs, "next_after": max([args["after"]] + [e["seq"] for e in evs])}
        return {"ok": True, "tabs": 0, "id": "r-1"}


k.Mcp = Room
k.sheep_comments = lambda *a, **kw: {"comments": Room.threads}
k.wake_answer_park = lambda *a, **kw: WOKE.append(a)


def deploys():
    f = T / "bin" / "deploys"
    return f.read_text().split() if f.exists() else []


def commit_doc(repo, text, msg="doc", rel=REL):
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text)
    git("add", rel, top=repo)
    git("commit", "-q", "-m", msg, top=repo)


def scene(text=DOC, push=True, name=None):
    N[0] += 1
    branch = "claude/x/2026-12-24-%s" % (name or "t%d" % N[0])
    git("checkout", "-q", "-B", branch, "main")
    commit_doc(TOP, text)
    sha = git("rev-parse", "HEAD")
    key = "widget@%s:%s" % (branch, REL)
    k.update_pin(key, lambda p: {"space": "sp-%d" % N[0], "url": "https://spacesheep.example/sp-%d" % N[0],
                                 "sha": sha, "branch": branch, "fmt": k.PAGE_FMT, "repo_path": str(TOP)})
    if push:
        git("push", "-q", "-u", "origin", branch)
    git("checkout", "-q", "main")
    Room.events, Room.threads = [], []
    return branch, key


def add_save(data, viewer="sam"):
    seq = max([e["seq"] for e in Room.events] or [0]) + 1
    at = "2026-12-24T12:00:%02dZ" % seq
    Room.events.append({"seq": seq, "at": at, "name": k.SAVE_EVENT, "from": {"name": viewer},
                        "data": dict({"items": {}, "comments": [], "feedback": "", "savedAt": at}, **data)})


def ap(text=DOC):
    add_save({"approve": True, "seal": k.seal(text)})


def pull(key, origin_tip=True, wake_park=False):
    out, buf, d0 = {}, io.StringIO(), len(deploys())
    with contextlib.redirect_stdout(buf):
        try:
            k.sheep_pull(key, write=True, plumb=True, out=out, origin_tip=origin_tip, wake_park=wake_park)
        except k.Stop as e:
            out["stop"] = str(e)
    return out, buf.getvalue(), len(deploys()) - d0


def origin_doc(branch):
    return git("show", "refs/heads/%s:%s" % (branch, REL), top=ORIGIN) + "\n"


def test_tip_pushes():
    print("== test_tip_pushes (local, lease onto origin, moved/dropped lease refusal)")
    br = "claude/x/2026-12-24-tip"
    for only in (False, True):
        for mode in ("lands", "refused", "moved", "gone"):
            d = TIP / ("push-%s-%s" % ("lease" if only else "local", mode))
            o, r = d / "o.git", d / "r"
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(o)], check=True)
            subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
            git("remote", "add", "origin", str(o), top=r)
            commit_doc(r, "# Widget\n", rel="docs/w.md")
            git("branch", br, top=r)
            git("push", "-q", "origin", "main", br, top=r)
            git("fetch", "-q", top=r)
            base = git("rev-parse", "refs/remotes/origin/" + br, top=r)
            moved_sha = ""
            if mode == "refused":
                hook = o / "hooks" / "pre-receive"
                hook.parent.mkdir(exist_ok=True)
                hook.write_text("#!/bin/sh\nexit 1\n")
                hook.chmod(0o755)
            elif mode == "moved":
                other = d / "other"
                subprocess.run(["git", "clone", "-q", str(o), str(other)], check=True)
                git("checkout", "-q", "-B", br, "origin/" + br, top=other)
                commit_doc(other, "# Widget\n\nother\n", msg="other", rel="docs/w.md")
                git("push", "-q", "origin", br, top=other)
                moved_sha = git("rev-parse", "refs/heads/" + br, top=o)
            elif mode == "gone":
                git("update-ref", "-d", "refs/heads/" + br, top=o)
            loc = {"top": r, "rel": "docs/w.md", "branch": br, "base": base, "wt": None, "origin_only": only}
            done = k.plumb_commit(loc, "# Widget\n\napproved\n", "an approval")
            stopped = False
            try:
                k.stranded(loc, done)
            except k.Stop:
                stopped = True
            at_o = git("rev-parse", "-q", "--verify", "refs/heads/" + br, top=o, ok=False)
            at_r = git("rev-parse", br, top=r)
            if not only and mode == "lands":
                check((stopped, done[1], at_o == done[0], at_r == done[0]), (False, "pushed", True, True),
                      "local push lands: pushed, origin and local moved")
            elif not only and mode == "refused":
                check((stopped, done[1].startswith("not pushed"), at_o == base, at_r == done[0]), (False, True, True, True),
                      "local push refused: not stopped by stranded, local moved")
            elif not only and mode == "gone":
                check((stopped, done[1], at_o, at_r == base), (True, k.LEASE_LOST, "", True),
                      "local push on dropped branch: leased too, never brought back, the local branch where it was")
            elif not only and mode == "moved":
                check((stopped, done[1], at_o == moved_sha, at_r == base), (True, k.LEASE_LOST, True, True),
                      "local push when origin moved: refused, both branches where they were")
            elif only and mode == "lands":
                track = git("rev-parse", "refs/remotes/origin/" + br, top=r)
                check((stopped, done[1], at_o == done[0], track == done[0], at_r == done[0]),
                      (False, "pushed", True, True, True),
                      "lease push lands: origin stamped, tracking ref updated, local ancestor fast-forwarded")
            elif only and mode == "refused":
                pend = git("rev-parse", "-q", "--verify", "refs/keel/pending/%s/%s" % (br, done[0][:12]), top=r, ok=False)
                check((stopped, at_o == base, at_r == base, pend == done[0]), (True, True, True, True),
                      "lease push refused: stranded stops, origin and local untouched, commit kept pending")
            elif only and mode == "moved":
                check((stopped, at_o == moved_sha, at_r == base), (True, True, True),
                      "lease push when origin moved: lease refuses, stranded stops, origin keeps newer tip")
            else:
                check((stopped, at_o, at_r == base), (True, "", True),
                      "lease push when origin dropped branch: lease refuses, dropped branch never brought back")


def test_worktree_guards_and_clean():
    print("== dirty, held, and mid-rebase worktrees stop & keep Save; clean takes it in")
    br, key = scene(name="wt-dirty")
    wt = TIP / "wt-dirty"
    git("worktree", "add", "-q", str(wt), br)
    (wt / REL).write_text(DOC + "\nlocal edit\n")
    ap(DOC)
    out, _, _ = pull(key)
    pin = k.pins()[key]
    check(("uncommitted changes" in out.get("stop", ""), k.approval_of(origin_doc(br)), pin.get("saves"),
           pin.get("events_after")), (True, None, None, None), "dirty worktree stops before drain, origin untouched")

    # Held worktree (another session's fresh owner file) stops
    git("checkout", "-q", "--", REL, top=wt)
    gd = Path(git("rev-parse", "--absolute-git-dir", top=wt))
    (gd / "claude").mkdir(exist_ok=True)
    (gd / "claude" / "owner.json").write_text(json.dumps({"session": "other-session-1234", "seen": time.time()}))
    out, _, _ = pull(key)
    check(("held by session" in out.get("stop", ""), k.approval_of(origin_doc(br))),
          (True, None), "held worktree stops, origin untouched")
    (gd / "claude" / "owner.json").unlink()

    # Mid-rebase worktree (detached HEAD with rebase-merge/head-name) stops
    git("checkout", "-q", "main")
    commit_doc(TOP, "# Conflict on main\n", msg="main-conflict", rel="conflict.txt")
    git("checkout", "-q", br, top=wt)
    commit_doc(wt, "# Conflict on branch\n", msg="br-conflict", rel="conflict.txt")
    git("push", "-q", "origin", br, top=wt)
    subprocess.run(["git", "-C", str(wt), "rebase", "main"], capture_output=True, text=True)
    assert (gd / "rebase-merge" / "head-name").exists(), "fixture expected active rebase"
    out, _, _ = pull(key)
    check(("a git rebase-merge in progress" in out.get("stop", ""), k.approval_of(origin_doc(br))),
          (True, None), "mid-rebase worktree (detached HEAD) stops, origin untouched")
    git("rebase", "--abort", top=wt)
    # Restore main before later scenes so main does not hold conflict.txt
    git("reset", "-q", "--hard", "HEAD~1")

    # Clean worktree: Approve taken in, origin stamped, local branch and worktree fast-forwarded
    out, _, drew = pull(key)
    o_sha = git("rev-parse", "refs/heads/" + br, top=ORIGIN)
    check((out.get("stop"), k.approval_of(origin_doc(br)), git("rev-parse", br) == o_sha,
           git("rev-parse", "HEAD", top=wt) == o_sha, k.approval_of((wt / REL).read_text()),
           len(k.pins()[key].get("saves") or []), drew),
          (None, TODAY, True, True, TODAY, 0, 1),
          "clean worktree: Approve stamped on origin, local branch & worktree fast-forwarded, Save leaves pin")
    git("worktree", "remove", "--force", str(wt))


def test_failed_fetch():
    print("== failed fetch stops & keeps Save")
    br, key = scene(name="bad-fetch")
    ap(DOC)
    k.update_pin(key, lambda p: dict(p, saves=[{"seq": 1, "at": "2026-12-24T12:00:01Z", "from": {"name": "sam"},
                                                "data": {"items": {}, "comments": [], "feedback": "",
                                                         "savedAt": "2026-12-24T12:00:01Z",
                                                         "approve": True, "seal": k.seal(DOC)}}]))
    old_url = git("remote", "get-url", "origin")
    git("remote", "set-url", "origin", str(TIP / "no-such-origin.git"))
    out, _, _ = pull(key)
    git("remote", "set-url", "origin", old_url)
    check(("fetch failed" in out.get("stop", ""), len(k.pins()[key].get("saves") or []), k.approval_of(origin_doc(br))),
          (True, 1, None), "failed fetch stops, Save stays in pin, origin untouched")


def test_local_equal_still_leased_and_no_local():
    print("== local equal to origin still leased; no local branch")
    br, key = scene(name="eq-lease")
    loc = k.plumb_where(key, origin_tip=True)
    check((loc["origin_only"], loc["base"] == git("rev-parse", br)), (True, True),
          "local == origin: plumb_where(origin_tip=True) still sets origin_only=True")
    # Move origin after plumb_where -> lease refuses push
    other = TIP / "eq-other"
    subprocess.run(["git", "clone", "-q", str(ORIGIN), str(other)], check=True)
    git("checkout", "-q", "-B", br, "origin/" + br, top=other)
    commit_doc(other, DOC + "\nmoved\n", msg="moved")
    git("push", "-q", "origin", br, top=other)
    done = k.plumb_commit(loc, k.approve_text(DOC, TODAY), "an approval")
    stopped = False
    try:
        k.stranded(loc, done)
    except k.Stop:
        stopped = True
    check((stopped, k.approval_of(origin_doc(br))), (True, None),
          "local == origin: lease rejects push when origin moved meanwhile")

    # No local branch at all
    br2, key2 = scene(name="no-local")
    git("branch", "-D", br2)
    err = ""
    try:
        k.plumb_where(key2, origin_tip=False)
    except k.Stop as e:
        err = str(e)
    ap(DOC)
    out, _, drew = pull(key2)
    has_local = git("rev-parse", "-q", "--verify", "refs/heads/" + br2, ok=False)
    check(("no local branch" in err, out.get("stop"), k.approval_of(origin_doc(br2)), has_local, drew,
           len(k.pins()[key2].get("saves") or [])),
          (True, None, TODAY, "", 1, 0),
          "no local branch: origin_tip=False stops; origin_tip=True stamps origin, redraws, creates no local branch")


def test_ahead_vs_diverged_and_ancestor_ff():
    print("== ahead-of-origin stops; diverged leaves local untouched; ancestor fast-forwarded")
    # Strictly ahead of origin -> stops
    br_a, key_a = scene(name="ahead")
    git("checkout", "-q", br_a)
    commit_doc(TOP, DOC + "\nunpushed\n", msg="unpushed")
    git("checkout", "-q", "main")
    ap(DOC)
    out, _, _ = pull(key_a)
    check(("ahead of origin's tip" in out.get("stop", ""), k.approval_of(origin_doc(br_a))),
          (True, None), "local strictly ahead of origin stops, origin untouched")

    # Diverged from origin -> commits on origin, leaves diverged local (and its clean worktree) untouched
    br_d, key_d = scene(name="diverged")
    other = TIP / "div-other"
    subprocess.run(["git", "clone", "-q", str(ORIGIN), str(other)], check=True)
    git("checkout", "-q", "-B", br_d, "origin/" + br_d, top=other)
    origin_text = DOC.replace("One paragraph of the doc.", "Origin paragraph.")
    commit_doc(other, origin_text, msg="origin-side")
    git("push", "-q", "origin", br_d, top=other)
    wt_d = TIP / "wt-diverged"
    git("worktree", "add", "-q", str(wt_d), br_d)
    commit_doc(wt_d, DOC.replace("One paragraph of the doc.", "Local paragraph."), msg="local-side")
    local_before = git("rev-parse", br_d)
    ap(origin_text)
    out, _, drew = pull(key_d)
    check((out.get("stop"), k.approval_of(origin_doc(br_d)), "Origin paragraph." in origin_doc(br_d),
           git("rev-parse", br_d) == local_before, "Local paragraph." in (wt_d / REL).read_text(), drew),
          (None, TODAY, True, True, True, 1),
          "diverged branch: stamps origin's tip, leaves diverged local branch and worktree untouched")
    git("worktree", "remove", "--force", str(wt_d))

    # Ancestor local branch (strictly behind origin): fast-forwarded via plumb_advance (no worktree + with worktree)
    for with_wt in (False, True):
        br_b, key_b = scene(name="behind-%s" % ("wt" if with_wt else "bare"))
        wt_b = None
        if with_wt:
            wt_b = TIP / ("wt-behind-%s" % br_b.split("-")[-1])
            git("worktree", "add", "-q", str(wt_b), br_b)
        other_b = TIP / ("beh-other-%s" % ("wt" if with_wt else "bare"))
        subprocess.run(["git", "clone", "-q", str(ORIGIN), str(other_b)], check=True)
        git("checkout", "-q", "-B", br_b, "origin/" + br_b, top=other_b)
        newer = DOC.replace("One paragraph of the doc.", "Ahead on origin.")
        commit_doc(other_b, newer, msg="origin-ahead")
        git("push", "-q", "origin", br_b, top=other_b)
        ap(newer)
        out, _, _ = pull(key_b)
        o_sha = git("rev-parse", "refs/heads/" + br_b, top=ORIGIN)
        wt_ok = (git("rev-parse", "HEAD", top=wt_b) == o_sha and k.approval_of((wt_b / REL).read_text()) == TODAY) if wt_b else True
        check((out.get("stop"), k.approval_of(origin_doc(br_b)), git("rev-parse", br_b) == o_sha, wt_ok),
              (None, TODAY, True, True),
              "ancestor local branch (%s) fast-forwarded to origin's stamped tip via plumb_advance"
              % ("with worktree" if with_wt else "ref only"))
        if wt_b:
            git("worktree", "remove", "--force", str(wt_b))

    # Worktree becoming dirty before plumb_commit: origin push still lands, dirty worktree left alone
    br_ld, key_ld = scene(name="late-dirty")
    loc = k.plumb_where(key_ld, origin_tip=True)
    wt_ld = TIP / "wt-late-dirty"
    git("worktree", "add", "-q", str(wt_ld), br_ld)
    (wt_ld / REL).write_text(DOC + "\nlate edit\n")
    done = k.plumb_commit(loc, k.approve_text(DOC, TODAY), "an approval")
    check((done[1], k.approval_of(origin_doc(br_ld)), git("rev-parse", br_ld) == loc["base"],
           "late edit" in (wt_ld / REL).read_text()),
          ("pushed", TODAY, True, True),
          "plumb_commit skips local fast-forward if worktree became dirty, while origin push lands")
    git("worktree", "remove", "--force", str(wt_ld))


def test_wake_park_false():
    print("== wake_park=False leaves parked job un-resumed even when a note is taken")
    WOKE.clear()
    br1, key1 = scene(name="wake-off")
    add_save({"feedback": "looks fine"})
    out1, _, _ = pull(key1, origin_tip=True, wake_park=False)
    check((out1.get("stop"), out1.get("words"), len(WOKE), "looks fine" in origin_doc(br1)),
          (None, True, 0, True), "wake_park=False takes note onto origin and skips wake_answer_park")

    WOKE.clear()
    br2, key2 = scene(name="wake-on")
    add_save({"feedback": "also fine"})
    out2, _, _ = pull(key2, origin_tip=True, wake_park=True)
    check((out2.get("stop"), out2.get("words"), len(WOKE), "also fine" in origin_doc(br2)),
          (None, True, 1, True), "wake_park=True (default) still calls wake_answer_park for a note")


test_tip_pushes()
test_worktree_guards_and_clean()
test_failed_fetch()
test_local_equal_still_leased_and_no_local()
test_ahead_vs_diverged_and_ancestor_ff()
test_wake_park_false()

print("approve_tip: all ok" if not fails else "approve_tip: %d failing" % fails)
sys.exit(1 if fails else 0)

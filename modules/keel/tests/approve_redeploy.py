"""R8 drain scope, minimal reads, and redraw guards (keel-approve-split S7), run by approve.sh: R8 never-drawn and
redrawn-without-button boundaries, Row 1 same-pass skip without a 30-day bar, dropped and un-adopted landed skips, and
never deploying a page this host did not draw or adopt on Approve roads while plain answer pulls redeploy as today."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

if not os.environ.get("APPROVE_T"):
    sys.exit("approve_redeploy.py: run it through approve.sh")
D = Path(__file__).resolve().parent
T = Path(os.environ["APPROVE_T"]) / "redeploy"
KEEL = D.parent / "bin" / "keel"
for d in ("sheep", "state", "ask", "runs", "bin"):
    (T / d).mkdir(parents=True, exist_ok=True)
SHIM = T / "bin" / "spacesheep"
SHIM.write_text("#!/usr/bin/env bash\n"
                "[ \"$1\" = deploy ] || { echo '{\"versions\":[]}'; exit 0; }\n"
                "printf '%s\\n' \"$@\" | grep -A1 '^-m$' | tail -1 >> \"$(dirname \"$0\")/deploys\"\n"
                "echo '{\"uuid\":\"sp-1\",\"url\":\"https://spacesheep.example/sp-1\",\"is_update\":true}'\n")
SHIM.chmod(SHIM.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
os.environ.update(MEMO_SHEEP_STATE=str(T / "sheep"), MEMO_STATE_DIR=str(T / "state"), ASK_CACHE_DIR=str(T / "ask"),
                  LOOKOUT_RUNS_DIR=str(T / "runs"), LOOKOUT_HOST="buildbox", MEMO_SHEEP_BIN=str(SHIM))
sys.argv = ["keel"]
ld = importlib.machinery.SourceFileLoader("keel_redeploy", str(KEEL))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel_redeploy", ld))
sys.modules["keel_redeploy"] = k
ld.exec_module(k)
fails, N = 0, [0]


def check(got, want, name):
    global fails
    ok = got == want
    fails += not ok
    print("  ok   %s" % name if ok else "  FAIL %s\n    got:  %r\n    want: %r" % (name, got, want))


def git(*a, top=None):
    r = subprocess.run(["git", "-C", str(top or TOP)] + list(a), capture_output=True, text=True)
    if r.returncode:
        sys.exit("git %s: %s" % (" ".join(a), r.stderr.strip()))
    return r.stdout.strip()


ORIGIN, TOP = T / "origin.git", T / "p" / "widget"
subprocess.run(["git", "init", "-q", "--bare", str(ORIGIN)], check=True)
subprocess.run(["git", "init", "-q", str(TOP)], check=True)
git("remote", "add", "origin", str(ORIGIN))
git("commit", "-q", "--allow-empty", "-m", "first")
git("push", "-q", "origin", "main")
(T / "state" / k.LOOKOUT_ARMED).write_text("{}\n")

CLOSED = """# Widget — a fixture (design, 2026-12-24)

Status: answered — 1 of 1 decision answered · handed over 2026-12-24

One paragraph of the doc.

- **D\x31 — Which store** (context).
  - A — the file
  - B — the table

  Reversible: yes

  \u27a4 Recommended: A

  \u27a4 Answer: A

## Open feedback
"""
OPEN = CLOSED.replace("Answer: A", "Answer:").replace("1 of 1", "0 of 1")
ROOMS, CALLS, ROUTED, FETCHED, DEPLOYS = {}, [], {}, [], []


class Room:
    """spacesheep's MCP, recording every live_events and live_push call."""
    def __init__(self, *a, **kw):
        self.key, self.timeout = "k", 5

    def call(self, name, args):
        sp = args.get("uuid") or args.get("space")
        CALLS.append((name, sp))
        if name == "live_events":
            evs = [e for e in ROOMS.get(sp, []) if e["seq"] > args["after"]]
            return {"events": evs, "next_after": max([args["after"]] + [e["seq"] for e in evs])}
        return {"ok": True, "tabs": 0, "id": "r-1"}


def comments(mcp, key, space, *a, **kw):
    CALLS.append(("comments", space))
    return {"comments": []}


real_fetch, real_drain, real_blob, real_sheep = k.fetch, k.drain_saves, k.sheep_blob, k.sheep


def fetch(top, branch, *a, **kw):
    FETCHED.append(branch)
    return real_fetch(top, branch, *a, **kw)


def drain(mcp, key, space, **kw):
    CALLS.append(("drain", key))
    return real_drain(mcp, key, space, **kw)


def tracked_blob(key, *a, **kw):
    DEPLOYS.append(("blob", key))
    return real_blob(key, *a, **kw)


def tracked_sheep(memo, *a, **kw):
    if memo is not None:
        DEPLOYS.append(("sheep", str(memo)))
    return real_sheep(memo, *a, **kw)


k.Mcp, k.sheep_comments, k.fetch, k.drain_saves = Room, comments, fetch, drain
k.sheep_blob, k.sheep = tracked_blob, tracked_sheep
k.run_where = lambda *a, **kw: ("none", None, None)
k.resolve_session = lambda *a, **kw: ("none", None, None)
k.routed_docs = lambda *a, **kw: dict(ROUTED)
k.notes_pass = lambda dry: []
k.queue_prefetch = lambda *a: None
k.wake_answer_park = lambda *a, **kw: None
k.lookout_gone = lambda ev, kind, row, dry: {"action": "card", "card": "main's rules had it"}


def reset():
    for f in [T / "sheep" / "sheep.json", T / "state" / k.LOOKOUT_LOG, T / "state" / k.LOOKOUT_STATE, T / "bin" / "deploys"]:
        if f.exists():
            f.unlink()
    for box in (ROOMS, CALLS, ROUTED, FETCHED, DEPLOYS):
        box.clear()
    k.ACT_HEADS.clear()
    asks()


def asks(*keys):
    rows = [dict(zip(("repo", "branch", "rel", "item"), k.key_parts(key) + ("D1",))) for key in keys]
    (T / "ask" / "asks.json").write_text(json.dumps({"t": time.time(), "asks": rows}))


def put(ref, rel, text):
    """Commit REL as TEXT on REF of origin from a sibling clone, leaving TOP's refs untouched."""
    tree = T / "elsewhere"
    if not tree.exists():
        subprocess.run(["git", "clone", "-q", str(ORIGIN), str(tree)], check=True)
    git("fetch", "-q", "origin", top=tree)
    held = subprocess.run(["git", "-C", str(tree), "rev-parse", "-q", "--verify", "origin/" + ref], capture_output=True).returncode == 0
    git("checkout", "-q", "-B", "w", "origin/" + (ref if held else "main"), top=tree)
    (tree / rel).parent.mkdir(parents=True, exist_ok=True)
    (tree / rel).write_text(text)
    git("add", "-A", top=tree)
    git("commit", "-q", "--allow-empty", "-m", "doc", top=tree)
    git("push", "-q", "origin", "w:refs/heads/" + ref, top=tree)


def sync_ref(branch):
    git("fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (branch, branch))


def drop(key):
    git("push", "-q", "origin", ":refs/heads/" + k.key_parts(key)[1], top=T / "elsewhere")


def of_main(key):
    return "widget@main:" + k.key_parts(key)[2]


def scene(text=CLOSED, main=None, name=None, keep=False, drawn=True, rel=None, space=None, with_url=True):
    if not keep:
        reset()
    N[0] += 1
    branch = "claude/x/2026-12-24-%s" % (name or "r%d" % N[0])
    rel = rel or "docs/r%d-2026-12-24.md" % N[0]
    put(branch, rel, text)
    sync_ref(branch)
    git("branch", "-q", "-f", branch, "origin/" + branch)
    if main is not None:
        put("main", rel, main)
    key = "widget@%s:%s" % (branch, rel)
    sp = space or "sp-%d" % N[0]
    pin = {"space": sp, "branch": branch, "repo_path": str(TOP), "events_after": 0, "sha": git("rev-parse", branch)}
    if with_url:
        pin["url"] = "https://spacesheep.example/" + sp
    if drawn:
        pin["approve_drawn"] = k.now_ts()
    k.update_pin(key, lambda p: pin)
    return key


def save(key, ago=60, who="sam", **data):
    sp = k.pins()[key]["space"]
    room = ROOMS.setdefault(sp, [])
    n = len(room) + 1
    at = k.dt.datetime.fromtimestamp(time.time() - ago + n, k.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    room.append({"seq": n, "at": at, "name": k.SAVE_EVENT, "from": {"name": who},
                 "data": dict({"items": {}, "comments": [], "feedback": "", "savedAt": at}, **data)})


def ap(key, text=CLOSED, **kw):
    save(key, approve=True, seal=k.seal(text), **kw)


def look(dry=False, only=None):
    del CALLS[:], FETCHED[:], DEPLOYS[:]
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        rows = k.lookout(dry=dry, only=only)
    look.said = said.getvalue()
    return sorted((r["event"], r["doc"], r["action"]) for r in rows if r["event"] != "answer")


def call_kinds():
    return [c[0] for c in CALLS]


def pull_doc(rel, **kw):
    del DEPLOYS[:]
    out, said = {}, io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        try:
            k.sheep_pull(str(TOP / rel), write=True, out=out, **kw)
        except k.Stop as e:
            out["stop"] = str(e)
    return out, said.getvalue(), list(DEPLOYS)


print("== R8 drain scope and minimal spacesheep reads")
nobody, k.run_where = k.run_where, lambda *a, **kw: ("elsewhere", "a run is on peer", None)   # a pull with nobody there (S6) drains too
a = scene(name="drawn")
b = scene(name="never", keep=True, drawn=False)
c = scene(name="old", keep=True, drawn=True)
k.update_pin(c, lambda p: dict(p, approve_drawn=k.now_ts() - (k.LOOKOUT_DAYS + 1) * 86400))
# expired page WITH an Approve already in pin["saves"] is still read (R8 second clause)
d = scene(name="old-waiting", keep=True, drawn=True)
k.update_pin(d, lambda p: dict(p, approve_drawn=k.now_ts() - (k.LOOKOUT_DAYS + 1) * 86400,
                               saves=[{"seq": 1, "at": "2026-12-24T10:00:01Z", "from": {"name": "sam"},
                                       "data": {"approve": True, "seal": k.seal(CLOSED), "items": {}, "comments": [],
                                                "feedback": "", "savedAt": "2026-12-24T10:00:01Z"}}]))
ap(b), ap(c)
look()
check((sorted(doc for n, doc in CALLS if n == "drain"), call_kinds().count("live_events"), call_kinds().count("comments"),
       "2 spacesheep calls" in look.said),
      (sorted([a, d]), 2, 0, True),
      "R8: never-drawn and expired-empty pages stay unread; drawn and expired-with-Approve read with 0 comments")

# redrawn without the button within LOOKOUT_DAYS still keeps approve_drawn and is still read
key = scene(name="redraw-nobtn")
real_render = k._render_form
k._render_form = lambda *x, **kw: (lambda pg, ctx: (pg, dict(ctx, approve="approve")))(*real_render(*x, **kw))
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv2\n")
sync_ref(k.key_parts(key)[1])
with contextlib.redirect_stdout(io.StringIO()):
    real_blob(key, "refs/remotes/origin/" + k.key_parts(key)[1])
drawn_at = k.pins()[key].get("approve_drawn")
k._render_form = lambda *x, **kw: (lambda pg, ctx: (pg, {f: v for f, v in ctx.items() if f != "approve"}))(*real_render(*x, **kw))
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv3\n")
sync_ref(k.key_parts(key)[1])
with contextlib.redirect_stdout(io.StringIO()):
    real_blob(key, "refs/remotes/origin/" + k.key_parts(key)[1])
k._render_form = real_render
ap(key, CLOSED + "\nv3\n")
got = look()
check((bool(drawn_at), k.pins()[key].get("approve_drawn") == drawn_at, [doc for n, doc in CALLS if n == "drain"],
       call_kinds().count("live_events"), call_kinds().count("comments"), "1 spacesheep call" in look.said, got),
      (True, True, [key], 2, 0, True, [(k.APPROVE_SAVE, key, k.GATED)]),
      "R8: page redrawn without the button within LOOKOUT_DAYS keeps approve_drawn and is still read")

# dry pass performs minimal reads: 1 live_events per in-scope page, 0 comments, 0 live_push, 0 fetches, 0 deploys
d1 = scene(name="dry1", main=CLOSED)
d2 = scene(name="dry2", keep=True)
d3 = scene(name="dry3", keep=True, drawn=False)
put(k.key_parts(d1)[1], k.key_parts(d1)[2], CLOSED + "\nbranch-tip\n")
sync_ref(k.key_parts(d1)[1])
sync_ref("main")
ap(d1)
got = look(dry=True)
check((got, sorted(doc for n, doc in CALLS if n == "drain"), call_kinds().count("live_events"),
       call_kinds().count("comments"), call_kinds().count("live_push"), "2 spacesheep calls" in look.said,
       FETCHED, DEPLOYS, len(k.pins()[d1]["saves"])),
      ([(k.APPROVE_SAVE, d1, "would refuse")], sorted([d1, d2]), 3, 0, 0, True, [], [], 1),
      "R8: dry pass performs minimal reads (no comments, push, fetch or deploy)")

# unadopted routed landed page is drained once, under the branch's key
u = scene(name="unadopted", main=CLOSED)
ROUTED[of_main(u)] = {"space": k.pins()[u]["space"], "landed": k.key_parts(u)[1], "at": k.now_ts()}
asks(of_main(u))
ap(u)
look()
check(([doc for n, doc in CALLS if n == "drain"], call_kinds().count("live_events"), call_kinds().count("comments"),
       "2 spacesheep calls" in look.said),
      ([u], 2, 1, True),
      "R8: unadopted routed landed page is drained once under its branch key")
k.run_where = nobody

print("== Row 1 same-pass skip (R7) without barring future passes")
# Branch key: Row 1 refusal skips redraw on its own pass, and stays skipped as un-adopted landed on pass 2
key = scene(name="row1-branch")
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nnewer-branch\n")
sync_ref(k.key_parts(key)[1])
put("main", k.key_parts(key)[2], CLOSED)
ap(key)
got1, dep1 = look(), list(DEPLOYS)
got2, dep2 = look(), list(DEPLOYS)
check((got1, dep1, got2, dep2), ([(k.APPROVE_SAVE, key, "refused")], [], [], []),
      "Row 1 on branch key skips redraw on its own pass (R7) and stays skipped as un-adopted landed")

# Branch key: words-only Row 1 end also skips redraw on its own pass
key = scene(name="row1-words")
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nnewer-branch\n")
sync_ref(k.key_parts(key)[1])
put("main", k.key_parts(key)[2], CLOSED)
save(key, feedback="a note after landing")
check((look(), DEPLOYS), ([(k.APPROVE_SAVE, key, "refused")], []),
      "Row 1 words-only on branch key skips redraw on its own pass")

# The key still in asks, so no landed skip hides the page: the refusal's own pass leaves it alone, dry as live
for label, words in (("an Approve", None), ("words only", "a note after landing")):
    key = scene(name="row1-asks-" + label.split()[-1])
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nnewer-branch\n")
    sync_ref(k.key_parts(key)[1])
    put("main", k.key_parts(key)[2], CLOSED)
    sync_ref("main")
    asks(key)
    if words:
        save(key, feedback=words)
    else:
        ap(key)
    dry_got, dry_said = look(dry=True), "would redeploy" in look.said
    check((dry_got, dry_said, look(), DEPLOYS),
          ([(k.APPROVE_SAVE, key, "would refuse")], False, [(k.APPROVE_SAVE, key, "refused")], []),
          "Row 1 (%s) with the key in asks: neither the dry pass nor the live one redraws it" % label)

# Adopted main pin: Row 1 skips redraw on its own pass (R7), and the NEXT pass redeploys main's newer commit
key = scene(name="adopted-main", main=CLOSED)
sync_ref("main")
m1 = git("rev-parse", "origin/main")
mk = of_main(key)
k.update_pin(mk, lambda p: dict(k.pins()[key], branch="main", sha=m1, adopted_from=key))
k.update_pin(key, lambda p: {"repo_path": str(TOP), "moved_to": mk})
put("main", k.key_parts(key)[2], CLOSED + "\nmain-v2\n")
sync_ref("main")
ap(mk)
got1, dep1 = look(), list(DEPLOYS)
got2, dep2 = look(), list(DEPLOYS)
check((got1, dep1, got2, dep2), ([(k.APPROVE_SAVE, mk, "card")], [], [], [("blob", mk)]),
      "adopted main pin: Row 1 skips redraw on its own pass (R7), then pass 2 redeploys main's newer commit")

# Freshly adopted main pin (sha dropped by adopt_page, url + adopted_from present) still redeploys on pass 2
key = scene(name="adopted-nosha", main=CLOSED)
sync_ref("main")
mk = of_main(key)
k.update_pin(mk, lambda p: {f: v for f, v in dict(k.pins()[key], branch="main", adopted_from=key).items() if f != "sha"})
k.update_pin(key, lambda p: {"repo_path": str(TOP), "moved_to": mk})
ap(mk)
got1, dep1 = look(), list(DEPLOYS)
got2, dep2 = look(), list(DEPLOYS)
check((got1, dep1, got2, dep2), ([(k.APPROVE_SAVE, mk, "card")], [], [], [("blob", mk)]),
      "freshly adopted main pin without sha: skipped on Row 1 pass, redeployed on next pass")

# Active non-asks Approve branch with a prior refusal row in lookout.jsonl still redeploys (no 30-day bar)
key = scene(name="active-after-refusal")
k.lookout_log({"event": "approve", "doc": key, "id": "verdict:old", "items": [], "action": "approve refused",
               "why": "Not approved: stale.", "ts": k.now_ts() - 60})
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv2\n")
sync_ref(k.key_parts(key)[1])
look()
check(DEPLOYS, [("blob", key)], "active non-asks Approve branch still redeploys after an earlier refusal")

print("== Dropped and un-adopted landed skips vs active branches")
# Dropped Approve branch skipped even if listed in asks (and even when only in pass_rows after Save left pin)
key = scene(name="dropped-ask")
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv2\n")
sync_ref(k.key_parts(key)[1])
drop(key)
asks(key)
look()
check(DEPLOYS, [], "dropped Approve branch is skipped by lookout_redeploy even when in asks")

k.update_pin(key, lambda p: {f: v for f, v in p.items() if f != "approve_drawn"})
k.lookout_log({"event": k.APPROVE_SAVE, "doc": key, "id": "approve-save:old", "items": [], "action": "refused",
               "why": "dropped", "ts": k.now_ts() - 60})
asks()
look()
check(DEPLOYS, [], "dropped branch known only via recent approve-save log row is also skipped")

# Un-adopted landed Approve branch (still on origin, not in asks, even before local origin/main is synced!) is skipped
key = scene(name="landed-unadopted")
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv2\n")
sync_ref(k.key_parts(key)[1])
put("main", k.key_parts(key)[2], CLOSED)   # origin/main not yet fetched locally
look()
check(DEPLOYS, [], "un-adopted landed Approve branch not in asks is skipped even when local origin/main lags")

# Main not read this pass: nothing says whether the doc landed, so the page waits; the next pass redeploys it
key = scene(name="main-unread")
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv2\n")
sync_ref(k.key_parts(key)[1])


def no_main(top, branch, *a, **kw):
    if branch == "main":
        raise k.Stop("fetch failed (no route) — nothing checked")
    return fetch(top, branch, *a, **kw)


k.fetch = no_main
look()
dep1, k.fetch = list(DEPLOYS), fetch
look()
check((dep1, DEPLOYS), ([], [("blob", key)]), "Approve branch waits while origin/main does not read, then redeploys")

# An origin with no main at all: nothing lands there, so the page follows its branch
key = scene(name="no-main")
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv2\n")
sync_ref(k.key_parts(key)[1])
k.fetch = lambda top, branch, *a, **kw: "branch main is not on GitHub" if branch == "main" else fetch(top, branch, *a, **kw)
look()
k.fetch = fetch
check(DEPLOYS, [("blob", key)], "Approve branch on an origin with no main still redeploys")

# A Team page and a subscribed one ask what asks.json lacks: landed, they follow their branch as one listed there does
for found in ("team_asks", "sub_asks"):
    key = scene(OPEN, name="landed-" + found.replace("_", "-"))
    put(k.key_parts(key)[1], k.key_parts(key)[2], OPEN + "\nv2\n")
    sync_ref(k.key_parts(key)[1])
    put("main", k.key_parts(key)[2], CLOSED)
    sync_ref("main")
    real_found = getattr(k, found)
    setattr(k, found, lambda *a, **kw: {key: ["D1"]})
    look()
    setattr(k, found, real_found)
    check(DEPLOYS, [("blob", key)], "landed Approve branch whose question only %s found still redeploys" % found)

# An adopted main pin with no sha on a page never drawn with the button is left to its own deploy, as before S7
key = scene(OPEN, name="adopted-plain", main=OPEN, drawn=False)
sync_ref("main")
mk = of_main(key)
k.update_pin(mk, lambda p: {f: v for f, v in dict(k.pins()[key], branch="main", adopted_from=key).items() if f != "sha"})
k.update_pin(key, lambda p: {"repo_path": str(TOP), "moved_to": mk})
asks(mk)
look()
check(DEPLOYS, [], "adopted main pin without sha, never drawn with the button: not redeployed")

# Landed Approve branch IN asks (branch still on origin with open D-item) and non-Approve active branch still redeploy
key_ask = scene(OPEN, name="landed-in-asks")
put(k.key_parts(key_ask)[1], k.key_parts(key_ask)[2], OPEN + "\nv2\n")
sync_ref(k.key_parts(key_ask)[1])
put("main", k.key_parts(key_ask)[2], CLOSED)
sync_ref("main")
key_plain = scene(OPEN, name="plain-active", keep=True, drawn=False)
put(k.key_parts(key_plain)[1], k.key_parts(key_plain)[2], OPEN + "\nv2\n")
sync_ref(k.key_parts(key_plain)[1])
asks(key_ask, key_plain)
look()
check(sorted(DEPLOYS), sorted([("blob", key_ask), ("blob", key_plain)]),
      "landed Approve branch still in asks and non-Approve active branch both redeploy")

print("== Never deploy a page this host did not draw or adopt")
# lookout_redeploy on Approve pages: from_line, team_pin_foreign, missing url, missing draw/adoption fields
for label, mutate, want_msg in (
        ("from_line", lambda p: dict(p, from_line=True), True),
        ("team_pin_foreign", lambda p: dict(p, team="t1", checkout="/other/checkout"), True),
        ("lacking local url", lambda p: {f: v for f, v in p.items() if f != "url"}, True),
        ("lacking draw/adoption fields", lambda p: {f: v for f, v in p.items() if f not in ("sha", "deployed", "adopted_from")}, False)):
    key = scene(name="guard-" + label.split()[0])
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\nv2\n")
    sync_ref(k.key_parts(key)[1])
    k.update_pin(key, mutate)
    del DEPLOYS[:]
    out = k.lookout_redeploy({}, k.pins(), False, only={key})
    check((DEPLOYS, any("the host holding the page's pin redeploys it" in l for l in out)), ([], want_msg),
          "lookout_redeploy (%s): never calls sheep_blob" % label)

# sheep_pull judging an Approve (deploy_now=True session pull AND refused stale Approve) on a page not drawn here
for label, kind, setup_pin in (
        ("from_line, approved (deploy_now=True)", "approved", lambda key, sp: None),
        ("from_line, refused stale", "refused", lambda key, sp: None),
        ("lacking url, approved (deploy_now=True)", "approved",
         lambda key, sp: k.update_pin(key, lambda p: {"space": sp, "sha": git("rev-parse", "HEAD"), "repo_path": str(TOP)})),
        ("lacking draw/adoption fields, approved (deploy_now=True)", "approved",
         lambda key, sp: k.update_pin(key, lambda p: {"space": sp, "url": "https://spacesheep.example/" + sp, "repo_path": str(TOP)}))):
    reset()
    N[0] += 1
    branch, rel, sp = "claude/x/2026-12-24-p%d" % N[0], "docs/p%d-2026-12-24.md" % N[0], "sp-p%d" % N[0]
    routed_doc = k.with_routed(CLOSED, "2026-12-24", sp, branch)
    git("checkout", "-q", "-B", branch, "main")
    (TOP / rel).parent.mkdir(parents=True, exist_ok=True)
    (TOP / rel).write_text(routed_doc)
    git("add", "-A")
    git("commit", "-q", "-m", "doc")
    git("push", "-q", "-u", "origin", branch)
    key = "widget@%s:%s" % (branch, rel)
    setup_pin(key, sp)
    ROOMS[sp] = [{"seq": 1, "at": "2026-12-24T10:00:01Z", "name": k.SAVE_EVENT, "from": {"name": "sam"},
                  "data": {"items": {}, "comments": [], "feedback": "", "savedAt": "2026-12-24T10:00:01Z",
                           "approve": True, "seal": k.seal(routed_doc if kind == "approved" else CLOSED)}}]
    out, said, deps = pull_doc(rel)
    check(([v for v, _ in out.get("approves") or []], deps, "the host holding the page's pin redeploys it" in said),
          ([kind], [], True), "sheep_pull (%s): never calls sheep, prints pin-holding host redeploys it" % label)

# sheep_pull with a foreign Team pin (present at start -> Stop; appearing before deploy -> no deploy)
reset()
N[0] += 1
branch, rel, sp = "claude/x/2026-12-24-pf%d" % N[0], "docs/pf%d-2026-12-24.md" % N[0], "sp-pf%d" % N[0]
routed_doc = k.with_routed(CLOSED, "2026-12-24", sp, branch)
git("checkout", "-q", "-B", branch, "main")
(TOP / rel).parent.mkdir(parents=True, exist_ok=True)
(TOP / rel).write_text(routed_doc)
git("add", "-A")
git("commit", "-q", "-m", "doc")
git("push", "-q", "-u", "origin", branch)
key = "widget@%s:%s" % (branch, rel)
k.update_pin(key, lambda p: {"space": sp, "url": "https://spacesheep.example/" + sp, "sha": git("rev-parse", "HEAD"),
                             "team": "t1", "checkout": "/other/checkout", "repo_path": str(TOP)})
ROOMS[sp] = [{"seq": 1, "at": "2026-12-24T10:00:01Z", "name": k.SAVE_EVENT, "from": {"name": "sam"},
              "data": {"items": {}, "comments": [], "feedback": "", "savedAt": "2026-12-24T10:00:01Z",
                       "approve": True, "seal": k.seal(routed_doc)}}]
out, _, deps = pull_doc(rel)
check((bool(out.get("stop")), deps), (True, []), "sheep_pull (foreign Team pin): stops and never deploys")

# foreign Team pin written concurrently before sheep_pull's deploy check -> never deploys, prints pin-holding host message
k.update_pin(key, lambda p: {"space": sp, "url": "https://spacesheep.example/" + sp, "sha": git("rev-parse", "HEAD"),
                             "repo_path": str(TOP)})
def foreign_during_drain(mcp, dk, space, **kw):
    res = real_drain(mcp, dk, space, **kw)
    k.update_pin(dk, lambda p: dict(p, team="t1", checkout="/other/checkout"))
    return res
k.drain_saves = foreign_during_drain
out, said, deps = pull_doc(rel)
k.drain_saves = drain
check(([v for v, _ in out.get("approves") or []], deps, "the host holding the page's pin redeploys it" in said),
      (["approved"], [], True), "sheep_pull (foreign Team pin at deploy): never deploys, prints pin-holding host redeploys it")

# pin drawn here via url + deployed (no sha) DOES redeploy on Approve
reset()
N[0] += 1
branch, rel, sp = "claude/x/2026-12-24-pd%d" % N[0], "docs/pd%d-2026-12-24.md" % N[0], "sp-pd%d" % N[0]
git("checkout", "-q", "-B", branch, "main")
(TOP / rel).parent.mkdir(parents=True, exist_ok=True)
(TOP / rel).write_text(CLOSED)
git("add", "-A")
git("commit", "-q", "-m", "doc")
git("push", "-q", "-u", "origin", branch)
key = "widget@%s:%s" % (branch, rel)
k.update_pin(key, lambda p: {"space": sp, "url": "https://spacesheep.example/" + sp,
                             "deployed": "2026-12-24T10:00:00", "repo_path": str(TOP)})
ROOMS[sp] = [{"seq": 1, "at": "2026-12-24T10:00:01Z", "name": k.SAVE_EVENT, "from": {"name": "sam"},
              "data": {"items": {}, "comments": [], "feedback": "", "savedAt": "2026-12-24T10:00:01Z",
                       "approve": True, "seal": k.seal(CLOSED)}}]
out, _, deps = pull_doc(rel)
check(([v for v, _ in out.get("approves") or []], len(deps)), (["approved"], 1),
      "sheep_pull (local url + deployed): redeploys on Approve")

# Plain answer pull (no Approve) on a host that did NOT draw the page (from_line=True, deploy_now=True) STILL redeploys
reset()
N[0] += 1
branch, rel, sp = "claude/x/2026-12-24-plain%d" % N[0], "docs/plain%d-2026-12-24.md" % N[0], "sp-plain%d" % N[0]
routed_open = k.with_routed(OPEN, "2026-12-24", sp, branch)
git("checkout", "-q", "-B", branch, "main")
(TOP / rel).parent.mkdir(parents=True, exist_ok=True)
(TOP / rel).write_text(routed_open)
git("add", "-A")
git("commit", "-q", "-m", "doc")
git("push", "-q", "-u", "origin", branch)
ROOMS[sp] = [{"seq": 1, "at": "2026-12-24T10:00:01Z", "name": k.SAVE_EVENT, "from": {"name": "sam"},
              "data": {"items": {"D1": "B"}, "comments": [], "feedback": "", "savedAt": "2026-12-24T10:00:01Z"}}]
out, _, deps = pull_doc(rel)
check((out.get("approves"), len(deps), k.answers_of((TOP / rel).read_text())[0]["D1"]), ([], 1, "B"),
      "plain answer pull on a host that did not draw the page still redeploys as today")

print("approve_redeploy: %s" % ("%d FAILED" % fails if fails else "all ok"))
sys.exit(1 if fails else 0)

"""Rows 3 to 5 of the lookout's Approve pass (keel-approve-split S6), run by approve.sh: pulling onto origin's tip
with nobody on the branch, hailing an idle session once, wait_lock, and Row 5 waits/ends on the real pass and git."""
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
    sys.exit("approve_act.py: run it through approve.sh")
D = Path(__file__).resolve().parent
T = Path(os.environ["APPROVE_T"]) / "act"
KEEL = D.parent / "bin" / "keel"
for k_env in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
    os.environ.pop(k_env, None)
os.environ.update(MEMO_SHEEP_STATE=str(T / "sheep"), MEMO_STATE_DIR=str(T / "state"), ASK_CACHE_DIR=str(T / "ask"),
                  LOOKOUT_RUNS_DIR=str(T / "runs"), LOOKOUT_HOST="buildbox")
sys.argv = ["keel"]
ld = importlib.machinery.SourceFileLoader("keel_act", str(KEEL))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel_act", ld))
sys.modules["keel_act"] = k
ld.exec_module(k)
fails, N, HOUR, TODAY = 0, [0], 3600, k.dt.date.today().isoformat()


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
for d in ("sheep", "state", "ask", "runs"):
    (T / d).mkdir(parents=True)
subprocess.run(["git", "init", "-q", "--bare", str(ORIGIN)], check=True)
subprocess.run(["git", "init", "-q", str(TOP)], check=True)
git("remote", "add", "origin", str(ORIGIN))
git("commit", "-q", "--allow-empty", "-m", "first")
git("push", "-q", "origin", "main")
(T / "state" / k.LOOKOUT_ARMED).write_text("{}\n")

CLOSED = """# Widget — a fixture (design, 2026-12-24)

Status: answered — 1 of 1 decision answered · action plan: 0 of 1 steps done · handed over 2026-12-24

One paragraph of the doc.

- **D\x31 — Which store** (context).
  - A — the file
  - B — the table

  Reversible: yes

  \u27a4 Recommended: A

  \u27a4 Answer: A

## Action plan

- **S1 — First** — it builds. · session `worker` · after: — · lines: 300 · status: not started

## Open feedback
"""
ROOMS, CALLS, HAILS, ACTED, WOKEN, THREADS = {}, [], [], [], [], []
NOW_BASE = time.time()
CLOCK = [NOW_BASE]
WHERE = ("none", None, None)
HAIL_REPLY = {"verdict": "delivered", "road": "inbox"}
PULL_HOOK = [None]
BROKEN = set()
READ_HOOK = [None]   # runs once, as row 3 reads origin again before a pull
real_fetch = k.fetch


class Room:
    def __init__(self, *a, **kw):
        self.key, self.timeout = "k", 5

    def call(self, name, args):
        CALLS.append((name, args.get("uuid") or args.get("space")))
        if name == "live_events":
            evs = [e for e in ROOMS.get(CALLS[-1][1], []) if e["seq"] > args["after"]]
            return {"events": evs, "next_after": max([args["after"]] + [e["seq"] for e in evs])}
        return {"ok": True, "tabs": 0}


def hail_stub(rec, about, kind, here, when=None):
    HAILS.append((rec.get("session_id"), about, kind, k.hail_text(kind), when))
    return dict(HAIL_REPLY)


def wake_stub(*a, **kw):
    WOKEN.append(a)
    return 0


def fetch_stub(top, branch, *a, **kw):
    if branch in BROKEN:
        raise k.Stop("fetch failed (no network)")
    return real_fetch(top, branch, *a, **kw)


real_pull = k.sheep_pull


def pull_stub(*a, **kw):
    if PULL_HOOK[0]:
        fn = PULL_HOOK[0]
        PULL_HOOK[0] = None
        fn()
    return real_pull(*a, **kw)


real_by_read = k._approve_by_read


def by_read_stub(ev, *a):
    out, fn = real_by_read(ev, *a), READ_HOOK[0]   # the pass's own read is judged; then the world moves
    READ_HOOK[0] = None
    if fn:
        fn()
    return out


k._approve_by_read = by_read_stub
k.Mcp = Room
k.sheep_comments = lambda *a, **kw: {"comments": THREADS}
k.run_where = lambda *a, **kw: WHERE
k.hail_session = hail_stub
k.wake_answer_park = wake_stub
k.fetch = fetch_stub
k.sheep_pull = pull_stub
k.routed_docs = lambda *a, **kw: {}
k.notes_pass = lambda dry: []
k.queue_prefetch = lambda *a: None
k.lookout_spawn = lambda *a, **kw: ACTED.append("spawn") or "no"
GONE = k.lookout_gone
k.lookout_gone = lambda *a, **kw: ACTED.append("gone") or {"action": "card", "card": "gone"}
k.lookout_redeploy = lambda *a, **kw: []
k.now_ts = lambda: CLOCK[0]


def reset():
    global WHERE, HAIL_REPLY
    WHERE, HAIL_REPLY = ("none", None, None), {"verdict": "delivered", "road": "inbox"}
    CLOCK[0] = NOW_BASE
    PULL_HOOK[0] = READ_HOOK[0] = None
    BROKEN.clear()
    for f in [T / "sheep" / "sheep.json", T / "state" / k.LOOKOUT_LOG, T / "state" / k.LOOKOUT_STATE, T / "state" / k.PAGE_SAVES]:
        if f.exists():
            f.unlink()
    deploys = Path(os.environ["MEMO_SHEEP_BIN"]).parent / "deploys"
    if deploys.exists():
        deploys.unlink()
    for box in (ROOMS, CALLS, HAILS, ACTED, WOKEN, THREADS):
        box.clear()
    (T / "ask" / "asks.json").write_text(json.dumps({"t": CLOCK[0], "asks": []}))


def put(ref, rel, text):
    tree = T / "elsewhere"
    if not tree.exists():
        subprocess.run(["git", "clone", "-q", str(ORIGIN), str(tree)], check=True)
    git("fetch", "-q", "origin", top=tree)
    held = subprocess.run(["git", "-C", str(tree), "rev-parse", "-q", "--verify", "origin/" + ref], capture_output=True).returncode == 0
    git("checkout", "-q", "-B", "w", "origin/" + (ref if held else "main"), top=tree)
    (tree / rel).parent.mkdir(exist_ok=True)
    (tree / rel).write_bytes(text.encode("utf-8"))
    git("add", "-A", top=tree)
    git("commit", "-q", "--allow-empty", "-m", "doc", top=tree)
    git("push", "-q", "origin", "w:refs/heads/" + ref, top=tree)


def drop(key):
    git("push", "-q", "origin", ":refs/heads/" + k.key_parts(key)[1], top=T / "elsewhere")


def scene(text=CLOSED, name=None, local=True):
    reset()
    N[0] += 1
    branch, rel = "claude/x/2026-12-24-%s" % (name or "a%d" % N[0]), "docs/a%d-2026-12-24.md" % N[0]
    put(branch, rel, text)
    git("fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (branch, branch))
    if local:
        git("branch", "-q", branch, "origin/" + branch)
    key = "widget@%s:%s" % (branch, rel)
    k.update_pin(key, lambda p: {"space": "sp-%d" % N[0], "branch": branch, "repo_path": str(TOP), "events_after": 0,
                                 "sha": git("rev-parse", "origin/" + branch), "approve_drawn": CLOCK[0]})
    return key


def save(key, ago=60, who="sam", **data):
    room = ROOMS.setdefault(k.pins()[key]["space"], [])
    n = len(room) + 1
    at = k.dt.datetime.fromtimestamp(CLOCK[0] - ago + n, k.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    room.append({"seq": n, "at": at, "name": k.SAVE_EVENT, "from": {"name": who},
                 "data": dict({"items": {}, "comments": [], "feedback": "", "savedAt": at}, **data)})


def ap(key, text=CLOSED, **kw):
    save(key, approve=True, seal=k.seal(text), **kw)


def look(dry=False, only=None):
    del CALLS[:]
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        rows = k.lookout(dry=dry, only=only)
    look.said = said.getvalue()
    return sorted((r["event"], r["doc"], r["action"]) for r in rows if r["event"] != "answer")


def cards():
    latest, out = {}, {}
    for r in k.lookout_rows():
        latest[(r["doc"], r["id"])] = r
    for r in latest.values():
        if r.get("card"):
            out.setdefault(r["doc"], []).append(r["card"])
    return out


def origin_doc(key):
    _, branch, rel = k.key_parts(key)
    r = subprocess.run(["git", "-C", str(ORIGIN), "show", "refs/heads/%s:%s" % (branch, rel)], capture_output=True, text=True)
    if r.returncode:
        sys.exit("git show %s:%s: %s" % (branch, rel, r.stderr.strip()))
    return r.stdout


def outcomes():
    p = T / "state" / k.PAGE_SAVES
    rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []
    return [r["outcome"] for r in rows if r["space"] == "sp-%d" % N[0]]


def of_main(key):
    return "widget@main:" + k.key_parts(key)[2]


AP = k.APPROVE_SAVE

print("== row 3: pull onto origin's tip, stops, note-then-Approve, races, unattended")
key = scene(local=False)
ap(key)
dry_got = look(dry=True)
check((dry_got, len(k.pins()[key].get("saves") or []), k.approval_of(origin_doc(key)), k.lookout_rows()),
      ([(AP, key, "would pull")], 1, None, []), "dry run: would pull, writes nothing, keeps Save")
got = look()
verdicts = [r["action"] for r in k.lookout_rows() if r.get("event") == "approve"]
check((got, k.approval_of(origin_doc(key)), len(k.pins()[key]["saves"]), cards(), verdicts, outcomes(), WOKEN, ACTED),
      ([(AP, key, "taken")], TODAY, 0, {}, ["approve approved"], ["taken"], [], []),
      "Approve alone with no local branch: stamped on origin's tip, no card, no wake, no run")
check((look(), k.lookout_state()["pending"]), ([], []), "…next pass does nothing")

key = scene()
br = k.key_parts(key)[1]
wt = T / "wt-dirty"
git("worktree", "add", "-q", str(wt), br)
(wt / k.key_parts(key)[2]).write_text(CLOSED + "\ndirty edit\n")
ap(key, ago=60)
first = look()
check((first, cards(), len(k.pins()[key]["saves"]), outcomes()),
      ([(AP, key, k.GATED)], {}, 1, ["held"]), "dirty worktree stops Row 3 quietly under 2h, Save stays in pin")
CLOCK[0] = NOW_BASE + 2 * HOUR + 120
second = look()
check((second, len(cards().get(key, [])), k.approval_of(origin_doc(key))),
      ([(AP, key, k.GATED)], 1, None), "…past 2h from Save's own time: one card")
check(("uncommitted changes in wt-dirty" in cards()[key][0], str(wt) in cards()[key][0]), (True, False), "…which names the folder, never its path")
git("commit", "-qam", "kept", top=wt)
look()
check((len(cards()[key]), "ahead of origin" in cards()[key][0]), (1, True), "…and the next pass's reason, once it is another")
git("reset", "-q", "--hard", "HEAD~1", top=wt)
third = look()
check((third, cards(), k.approval_of(origin_doc(key)), len(k.pins()[key]["saves"])),
      ([(AP, key, "taken")], {}, TODAY, 0), "…cleaned worktree: pulled on next pass, 2h card closes")
git("worktree", "remove", "--force", str(wt))

key = scene()
br = k.key_parts(key)[1]
wt = T / "wt-ahead"
git("worktree", "add", "-q", str(wt), br)
(wt / "local.txt").write_text("ahead\n")
git("add", "local.txt", top=wt)
git("commit", "-q", "-m", "local ahead", top=wt)
ap(key, ago=60)
look()
check((cards(), len(k.pins()[key]["saves"])), ({}, 1), "local branch ahead of origin stops Row 3 quietly under 2h")
CLOCK[0] = NOW_BASE + 2 * HOUR + 120
look()
check((len(cards().get(key, [])), k.approval_of(origin_doc(key))), (1, None), "…ahead stop past 2h: one card")
git("worktree", "remove", "--force", str(wt))

key = scene()
save(key, feedback="looks good overall")
got = look()
doc_after_note = origin_doc(key)
check((got, "looks good overall" in doc_after_note, len(cards()[key]), "no run started" in cards()[key][0], WOKEN, ACTED),
      ([(AP, key, "card")], True, 1, True, [], []),
      "note alone: taken in on origin's tip, one no-run card, parked job not woken, no run")
ap(key, doc_after_note)
got2 = look()
check((got2, k.approval_of(origin_doc(key)), len(cards()[key]), WOKEN, ACTED),
      ([(AP, key, "taken")], TODAY, 1, [], []),
      "…then Approve matching new seal: stamped, no new card, parked job not woken")

key = scene()
ap(key, CLOSED + "\nstale\n")
got = look()
check((got, len(cards()[key]), "changed after this page" in cards()[key][0], k.approval_of(origin_doc(key)), len(k.pins()[key]["saves"])),
      ([(AP, key, "card")], 1, True, None, 0), "stale seal in Row 3: refused with one card, Save leaves pin")

key = scene()
ap(key, CLOSED + "\nold\n", ago=90)
ap(key, ago=60)
got = look()
check((sorted(a for _, _, a in got), k.approval_of(origin_doc(key)), len(k.pins()[key]["saves"]), cards(), look()),
      (["taken", "waiting"], TODAY, 0, {}, []), "a click on the old page, then one on the new: approved, and no card says refused")

key = scene()
save(key, feedback="and rename it", ago=90)
ap(key, ago=60)
look()
check((len(cards()[key]), "other words were taken in" in cards()[key][0], "no run started" in cards()[key][0],
       "and rename it" in origin_doc(key), k.approval_of(origin_doc(key))), (1, True, True, True, None),
      "a note, then an Approve, in one pull: one card says both the words taken in and the refusal")

key = scene()
other = "widget@%s:%s" % ("claude/x/2026-12-24-other", "docs/other-2026-12-24.md")
put(*k.key_parts(other)[1:], CLOSED)
k.update_pin(other, lambda p: {"space": "sp-other", "branch": k.key_parts(other)[1], "repo_path": str(TOP), "events_after": 0,
                               "approve_drawn": CLOCK[0]})
ap(key)
ap(other)
PULL_HOOK[0] = lambda: {}["an answer of a new shape"]
got = {d: a for _, d, a in look()}
check((sorted(got.values()), len(k.pins()[key]["saves"]) + len(k.pins()[other]["saves"]), {d: a for _, d, a in look()}),
      ([k.GATED, "taken"], 1, {d: "taken" for d, a in got.items() if a == k.GATED}),
      "a pull that fails in a way nobody listed: that Save waits, the pass goes on to the next page, and the next pass takes it")

for name, hook in (("before", READ_HOOK), ("inside", PULL_HOOK)):
    key = scene()
    save(key, feedback="a last word", ago=90)
    ap(key, ago=60)
    hook[0] = lambda: put("main", k.key_parts(key)[2], CLOSED)
    look()
    said = " ".join(cards()[of_main(key)])
    check((len(k.pins()[key]["saves"]), "a last word" in origin_doc(key), cards().get(key), "main already holds" in said, "left there" in said),
          (1, False, None, True, True), "a note and an Approve, the doc landing %s the pull: the note stays on the page, the Approve is refused" % name)

key = scene()
save(key, feedback="a word too late")
READ_HOOK[0] = lambda: put("main", k.key_parts(key)[2], CLOSED)
got = look()
check((got, len(k.pins()[key]["saves"]), "a word too late" in origin_doc(key), cards().get(key), "main holds the doc" in cards()[of_main(key)][0]),
      ([(AP, key, "refused")], 1, False, None, True), "a note alone, the doc landing after the pass read it: left on the page, main's card")

for name, land in (("and the doc on main by then", True), ("the doc on its branch", False)):
    key = scene()
    save(key, feedback="and one thing", ago=90)
    ap(key, ago=60)
    PULL_HOOK[0] = lambda: (land and put("main", k.key_parts(key)[2], CLOSED), BROKEN.add("main"))
    got = [a for _, _, a in look()]
    BROKEN.clear()
    check((got[0], len(k.pins()[key]["saves"]), "and one thing" in origin_doc(key), cards()), (k.GATED, 2, False, {}),
          "main unread inside the pull, a note beside an Approve, %s: both wait" % name)
    look()
    check((len(k.pins()[key]["saves"]), "and one thing" in origin_doc(key)), (1, False) if land else (0, True), "…and the next pass judges them")

for name, picked, note, want in (("changed on the page", "B", {}, ["D1 kept another answer"]),
                                 ("changed on the page, with a note", "B", {"feedback": "hm"}, ["D1 kept another answer", "no run started"]),
                                 ("only sent again, with a note", "A", {"feedback": "hm"}, ["no run started"])):
    key = scene()
    old = k.pins()[key]["sha"]
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED.replace("Answer: A", "Answer: A, with the nightly copy"))
    save(key, items={"D\x31": picked}, sha=old, **note)
    look()
    said = cards().get(key, [""])
    check((len(said), [w for w in ("D1 kept another answer", "no run started") if w in said[0]], "nightly copy" in origin_doc(key)),
          (1, want, True), "an answer git changed since the page was drawn, %s" % name)

TWO = CLOSED.replace("## Action plan", "- **D\x32 — Which name** (context).\n  - A — this\n  - B — that\n\n  Reversible: yes\n\n  \u27a4 Recommended: A\n\n  \u27a4 Answer: A\n\n## Action plan")
for name, sha, picked, want in (("its page's commit read", None, "B", 1), ("its page's commit lost", "0" * 40, "B", 1), ("only sent again", None, "A", 0)):
    key = scene(TWO)
    old = k.pins()[key]["sha"]
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
    save(key, items={"D\x32": picked}, sha=sha or old)
    look()
    said = " ".join(cards().get(key, []))
    check((said.count("D\x32 is not in the doc any more"), "kept another answer" in said), (want, False), "an answer to a D-item the doc lost, %s" % name)

for again in ("B", "A"):
    key = scene()
    old = k.pins()[key]["sha"]
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED.replace("Answer: A", "Answer: A, with the nightly copy"))
    save(key, items={"D\x31": "B"}, sha=old, ago=90)
    save(key, items={"D\x31": again}, sha=git("rev-parse", "origin/" + k.key_parts(key)[1], top=T / "elsewhere"), ago=60)
    look()
    check(["kept another answer" in c for c in cards()[key]], [False], "B from the old page, then %s from the new one: taken, and no card says it was not" % again)

for name, first in (("the new page's Save", "save"), ("a comment", "comment"), ("the new page's Save, sent again after", "again")):
    key = scene()
    old = k.pins()[key]["sha"]
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED.replace("Answer: A", "Answer: A, with the nightly copy"))
    drawn = git("rev-parse", "origin/" + k.key_parts(key)[1], top=T / "elsewhere")
    if first == "comment":
        wall = time.time()
        CLOCK[0] = wall + 200   # the comment is newer than git's change, however long the cases before took
        THREADS.append({"id": "t1", "body": "A", "anchor": "D\x31", "created_at": k.dt.datetime.fromtimestamp(wall + 100, k.dt.timezone.utc).isoformat()})
    else:
        save(key, items={"D\x31": "A"}, sha=drawn, ago=90)
    save(key, items={"D\x31": "B"}, sha=old, ago=60)
    if first == "again":   # the owner's last word on it is the new page's
        save(key, items={"D\x31": "A"}, sha=drawn, feedback="and a note", ago=30)
    look()
    check((["D\x31 kept another answer" in c for c in cards()[key]], "nightly copy" in origin_doc(key)), ([first != "again"], False),
          "%s answered, then B from the old page: the card names it unless a newer word answered" % name)

key = scene()
twice = CLOSED.replace("## Action plan", "- **D\x31 — Which store** (again).\n\n  \u27a4 Answer: A\n\n## Action plan")
put(k.key_parts(key)[1], k.key_parts(key)[2], twice)
other = "widget@claude/x/2026-12-24-other2:docs/other2-2026-12-24.md"
put(*k.key_parts(other)[1:], CLOSED)
k.update_pin(other, lambda p: {"space": "sp-other2", "branch": k.key_parts(other)[1], "repo_path": str(TOP), "events_after": 0,
                               "approve_drawn": CLOCK[0]})
ap(key, twice)
ap(other)
check({d: a for _, d, a in look()}, {key: k.GATED, other: "taken"}, "an Approve of a doc that does not parse waits, and the pass goes on")

key = scene()
ap(key)
real_what, k.receipt_what = k.receipt_what, lambda rep: (_ for _ in ()).throw(ValueError("502 after the write"))
look()
k.receipt_what = real_what
row = [r for r in k.lookout_rows() if r["event"] == AP][-1]
check((row["action"], "502 after the write" in row["plumb"], row["plumb"].startswith("committed "), k.approval_of(origin_doc(key))),
      ("taken", True, True, TODAY), "a pull that fails after its write: taken, and the row says what failed")

key = scene()
os.environ["REGATTA_UNATTENDED"] = "1"
try:
    ap(key)
    got_ap = look()
    save(key, feedback="unattended note")
    got_note = look()
finally:
    os.environ.pop("REGATTA_UNATTENDED", None)
check((got_ap, got_note, k.approval_of(origin_doc(key)), "unattended note" in origin_doc(key), ACTED, WOKEN),
      ([(AP, key, "taken")], [(AP, key, "card")], TODAY, True, [], []),
      "REGATTA_UNATTENDED=1: Row 3 takes Approve and note onto origin's tip and starts no run")

key = scene()
ap(key)
PULL_HOOK[0] = lambda: put("main", k.key_parts(key)[2], CLOSED)
got = look()
check((got, cards().get(key), len(cards()[of_main(key)]), "main already holds" in cards()[of_main(key)][0]),
      ([(AP, key, "refused")], None, 1, True), "race: doc lands before sheep_pull judges Approve -> card under main's key")

key = scene()
ap(key)
PULL_HOOK[0] = lambda: (put("main", k.key_parts(key)[2], CLOSED), drop(key))
got = look()
check((got, len(k.pins()[key]["saves"]), cards().get(key), len(cards()[of_main(key)]), "main already holds" in cards()[of_main(key)][0]),
      ([(AP, key, "refused")], 0, None, 1, True),
      "race: doc lands and branch drops before plumb_where -> Row 1 fallback refuses under main's key")

print("== row 4: idle session here, approve-held vs save-held, hail once, working-then-idle, followed hail, multi-Save")
IDLE = ("here", "session sess1234 is idle here", {"session_id": "sess1234-full", "state": "idle", "machine": "buildbox"})
WORK = ("here", "session sess1234 is working here", {"session_id": "sess1234-full", "state": "working", "machine": "buildbox"})

key = scene()
WHERE = IDLE
ap(key, ago=60)
check((look(dry=True), HAILS), ([(AP, key, "would hail")], []), "Row 4 dry run: would hail, sends none")
got = look()
check((got, len(HAILS), HAILS[0][1], HAILS[0][2], "start nothing" in HAILS[0][3], HAILS[0][4], k.APPROVE_HAILED in k.SETTLED),
      ([(AP, key, k.APPROVE_HAILED)], 1, "widget:%s:%s" % k.key_parts(key)[1:], "approve-held", True, "now", False),
      "Approve alone with idle session: approve-held hail, action not in SETTLED")
CLOCK[0] = NOW_BASE + 600
check((look(), len(HAILS), cards()), ([(AP, key, k.GATED)], 1, {}), "…under 2h: not hailed again, quiet")
CLOCK[0] = NOW_BASE + 2 * HOUR + 120
check((look(), len(HAILS), len(cards()[key])), ([(AP, key, k.GATED)], 1, 1), "…ignored hail past 2h: carded once, no second hail")
rows_at_2h = len([r for r in k.lookout_rows() if r.get("doc") == key and r.get("card")])
CLOCK[0] = NOW_BASE + 2 * HOUR + 900
look()
rows_later = len([r for r in k.lookout_rows() if r.get("doc") == key and r.get("card")])
check((rows_at_2h, rows_later, len(HAILS)), (1, 1, 1), "…later pass: still one card row, no second hail")

key = scene(CLOSED + "\nold note already in doc\n")
WHERE = IDLE
save(key, feedback="old note already in doc", ago=120)
ap(key, CLOSED + "\nold note already in doc\n", ago=60)
look()
check((len(HAILS), HAILS[0][2]), (1, "approve-held"),
      "already-applied note sitting in pin beside Approve: still hails approve-held (only approve-save-owned Saves count)")

key = scene()
WHERE = IDLE
save(key, feedback="a note", ago=60)
look()
check((len(HAILS), HAILS[0][2], "act on the answers" in HAILS[0][3]), (1, "save-held", True),
      "note alone with idle session: save-held hail")

key = scene()
WHERE = IDLE
HAIL_REPLY = {"verdict": "refused", "why": "busy"}
ap(key, ago=60)
first = look()
HAIL_REPLY = {"verdict": "delivered", "road": "inbox"}
second = look()
check((first, second, len(HAILS)), ([(AP, key, k.GATED)], [(AP, key, k.APPROVE_HAILED)], 2),
      "refused hail waits without marking hailed, then succeeds on next pass")

key = scene()
WHERE = IDLE
HAIL_REPLY = {"verdict": "refused", "why": "busy"}
ap(key, ago=90)
ap(key, ago=60)
look()
tries = len(HAILS)
HAIL_REPLY = {"verdict": "delivered", "road": "inbox"}
look()
look()
check((tries, len(HAILS)), (1, 2), "two Saves: one try a pass, and one delivered hail serves both")
CLOCK[0] = NOW_BASE + 600
ap(key, ago=30)
look()
check(len(HAILS), 3, "…a Save made after that hail has one of its own")

key = scene()
WHERE = IDLE
ap(key, ago=-20)
ap(key, ago=-20)
for n in range(3):
    CLOCK[0] = NOW_BASE + n * 900
    look()
check(len(HAILS), 1, "a page's clock ahead of this host's, two Saves: still one hail")

key = scene()
WHERE = IDLE
ap(key, ago=60)
look()
save(key, feedback="made after the hail", ago=600)
look()
check(len(HAILS), 2, "a page's clock behind this host's, a Save made after the hail: told of it")

key = scene()
WHERE = IDLE
HAIL_REPLY = {"verdict": "refused", "why": "busy"}
ap(key, ago=3 * HOUR)
look()
WHERE = ("here", "session bbbbbbb2 is idle here", {"session_id": "bbbbbbb2-full", "state": "idle", "machine": "buildbox"})
look()
first = cards()[key][0]
WHERE = ("here", "session ccccccc3 is idle here", {"session_id": "ccccccc3-full", "state": "idle", "machine": "buildbox"})
look()
check(("bbbbbbb2" in first, "ccccccc3" in cards()[key][0]), (True, True), "hails refused past two hours: the card names the session there now")

key = scene()
WHERE = WORK
ap(key, ago=60)
CLOCK[0] = NOW_BASE + 2 * HOUR + 120
look()
WHERE = ("elsewhere", "session ccccccc3 is working on yard-3", None)
look()
WHERE = ("elsewhere", "session bbbbbbb2 is working on yard-2", None)
look()
rows = len(k.lookout_rows())
look()
check(("yard-2" in cards()[key][0], len(k.lookout_rows()) - rows), (True, 0), "the two-hour card names who holds the branch now, and a like pass adds no row")

key = scene()
WHERE = WORK
ap(key, ago=60)
CLOCK[0] = NOW_BASE + 2 * HOUR + 120
look()
said = [len(cards().get(key, []))]
WHERE = IDLE
for _ in range(2):
    CLOCK[0] += 900
    look()
    said.append(len(cards().get(key, [])))
check((said, len(HAILS)), ([1, 1, 1], 1), "a first hail past two hours: the card stands through it")

key = scene()
WHERE = IDLE
ap(key, ago=60)
look()
WHERE = WORK
CLOCK[0] = NOW_BASE + 1800
mid_work = look()
WHERE = IDLE
CLOCK[0] = NOW_BASE + 3600
mid_idle = look()
CLOCK[0] = NOW_BASE + 2 * HOUR + 120
late_idle = look()
check((mid_work, mid_idle, late_idle, len(HAILS), len(cards()[key])),
      ([(AP, key, k.GATED)], [(AP, key, k.GATED)], [(AP, key, k.GATED)], 1, 1),
      "hailed, then working, then idle again: no second hail and one card at 2h from Save's own time")

key = scene()
WHERE = IDLE
ap(key, ago=60)
look()
k.update_pin(key, lambda p: dict(p, saves=[]))
CLOCK[0] = NOW_BASE + 120
check((look(), cards(), k.lookout_state()["pending"]), ([], {}, []),
      "followed hail (Save pulled by session): ends cleanly with no card")

key = scene()
WHERE = IDLE
ap(key, ago=90)
save(key, feedback="second save", ago=60)
first = look()
CLOCK[0] = NOW_BASE + 600
second = look()
CLOCK[0] = NOW_BASE + 2 * HOUR + 120
third = look()
check((sorted(a for _, _, a in first), len(HAILS), HAILS[0][2], sorted(a for _, _, a in second), len(HAILS), len(cards()[key])),
      (sorted([k.APPROVE_HAILED, k.GATED]), 1, "save-held", [k.GATED, k.GATED], 1, 2),
      "multi-Save page with idle session: hailed once per doc/pass with save-held, never again on later passes")

print("== row 5: wait_lock, working, queued, elsewhere -> ended, unknown, failed fetch")
key = scene()
ap(key, ago=60)
lock_path = k.wait_lock(key)
lock_path.parent.mkdir(parents=True, exist_ok=True)
holder = subprocess.Popen(
    [sys.executable, "-c",
     "import fcntl, sys, time; f = open(sys.argv[1], 'a'); fcntl.flock(f, fcntl.LOCK_EX); print('ready', flush=True); time.sleep(60)",
     str(lock_path)],
    stdout=subprocess.PIPE, text=True,
)
try:
    assert holder.stdout.readline().strip() == "ready"
    WHERE = ("none", None, None)
    got_none = look()
    WHERE = IDLE
    got_idle = look()
    CLOCK[0] = NOW_BASE + 2 * HOUR + 120
    got_late = look()
    check((got_none, got_idle, got_late, HAILS, k.approval_of(origin_doc(key)), len(cards()[key])),
          ([(AP, key, k.GATED)], [(AP, key, k.GATED)], [(AP, key, k.GATED)], [], None, 1),
          "held wait_lock waits with no pull and no hail, cards past 2h")
finally:
    holder.terminate()
    holder.wait(timeout=10)
WHERE = ("none", None, None)
check((look(), cards(), k.approval_of(origin_doc(key))), ([(AP, key, "taken")], {}, TODAY),
      "…once wait_lock releases: Row 3 pulls Approve and closes the 2h card")

for label, where_val in (("working", WORK), ("queued", ("queued", "the queue holds a run for it", None)),
                         ("unknown queue", ("unknown", "dispatch-queue timed out", None))):
    key = scene()
    WHERE = where_val
    ap(key, ago=60)
    first = look()
    CLOCK[0] = NOW_BASE + 2 * HOUR + 120
    second = look()
    check((first, second, HAILS, k.approval_of(origin_doc(key)), len(cards()[key])),
          ([(AP, key, k.GATED)], [(AP, key, k.GATED)], [], None, 1),
          "Row 5 %s: waits quietly under 2h, cards past 2h, no pull or hail" % label)

key = scene()
WHERE = ("elsewhere", "the queue runs it on peer", None)
ap(key, ago=60)
first = look()
WHERE = ("none", None, None)
CLOCK[0] = NOW_BASE + 120
second = look()
check((first, second, k.approval_of(origin_doc(key)), cards()),
      ([(AP, key, k.GATED)], [(AP, key, "taken")], TODAY, {}),
      "Row 5 elsewhere, then run ends unpulled: Row 3 pulls it (not skipped as elsewhere)")

key = scene()
WHERE = ("elsewhere", "the queue runs it on peer", None)
ap(key, ago=60)
look()
put(k.key_parts(key)[1], k.key_parts(key)[2], k.approve_text(CLOSED, TODAY))
WHERE = ("none", None, None)
CLOCK[0] = NOW_BASE + 120
check((look(), len(k.pins()[key]["saves"]), cards()), ([(AP, key, "taken")], 0, {}),
      "Row 5 elsewhere, Approve already pulled on peer: clears pin as taken with no card")

for name, where_val in (("elsewhere", ("elsewhere", "session s1 is idle on peer", None)), ("working here", WORK), ("idle here", IDLE)):
    key = scene()
    WHERE = where_val if name != "idle here" else WORK
    ap(key, ago=60)
    look()
    put(k.key_parts(key)[1], k.key_parts(key)[2], k.approve_text(CLOSED, TODAY))
    WHERE = where_val
    CLOCK[0] = NOW_BASE + 2 * HOUR + 120
    git("fetch", "-q", "origin")   # a dry pass reads the refs as last fetched
    dry_got = look(dry=True)
    check((dry_got, look(), len(k.pins()[key]["saves"]), k.pins()[key]["receipt"]["approved"], cards(), HAILS),
          ([(AP, key, "would take")], [(AP, key, "taken")], 0, TODAY, {}, []),
          "an Approve a peer recorded, a session still on the branch (%s): taken past two hours, no card, no hail" % name)

key = scene()
WHERE = ("elsewhere", "the queue runs it on peer", None)
save(key, feedback="peer pulled note", ago=3 * HOUR)
look()
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED + "\npeer pulled note\n")
WHERE = ("none", None, None)
check((look(), cards(), k.lookout_state()["pending"]), ([], {}, []),
      "Row 5 elsewhere, words pulled on peer: closes card and ends cleanly")

key = scene()
WHERE = ("none", None, None)
ap(key, ago=60)
BROKEN.add(k.key_parts(key)[1])
check((look(), len(k.pins()[key]["saves"]), k.approval_of(origin_doc(key))),
      ([(AP, key, k.GATED)], 1, None), "Row 5 failed origin read: waits, Save stays in pin (R5)")

key = scene()
ap(key, ago=60)
k.lookout_log({"doc": key, "id": "answer:x", "event": "answer", "action": k.WAKING, "target": "sess-woken", "ts": CLOCK[0] - 60})
first = look()
CLOCK[0] += k.START_LIMIT
check((first, look(), k.approval_of(origin_doc(key))), ([(AP, key, k.GATED)], [(AP, key, "taken")], TODAY),
      "a session of the branch being woken: no pull beside it, and one once the wake died")

key = scene(CLOSED)
save(key, feedback="a slip of the pen", savedAt="2026-12-24T10:07:00Z", ago=90)
sv = k.room_save(ROOMS[k.pins()[key]["space"]][-1], k.pins()[key]["space"])
settled_text = CLOSED + "\n> **Settled.** Save 2026-12-24T10:07:00Z: [event %s] a slip\n" % k.source_save_id(sv)
put(k.key_parts(key)[1], k.key_parts(key)[2], settled_text)
ap(key, settled_text)
check((look(), k.approval_of(origin_doc(key)), "slip of the pen" in origin_doc(key), len(k.pins()[key]["saves"]), cards()),
      ([(AP, key, "taken")], TODAY, False, 0, {}), "a Save the doc settles, beside an Approve: left out, and no card says it was set aside")

real_judge, real_gone, real_routed, real_act = k.judge_threads, k.lookout_gone, k.routed_docs, k.lookout_page_act
ASK = "rewrite section 2, please"


def stamp(ago):
    return k.dt.datetime.fromtimestamp(CLOCK[0] - ago, k.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ask(*marks):
    """The owner's thread, with MARKS under it: the lookout's own, or the owner's `go`."""
    THREADS[:] = [{"id": "c1", "body": ASK, "anchor": "b-para", "created_at": stamp(90), "replies": [
        dict({"id": "c%d" % (n + 2), "body": m, "created_at": stamp(80 - n)}, **({"via": "claude"} if m.startswith("memo:") else {})) for n, m in enumerate(marks)]}]


CLAIM = "memo: claiming for yard-9, " + stamp(80)
TOOK = "memo: taken into docs/x.md as open feedback"
OFFER = "memo: would start: drop G2 (act-unclear) \u2014 reply go to start, no to close"
for name, marks, note, left in (("claimed, its start under way or its claim another host's", [CLAIM], {}, True), ("offered a run", [OFFER], {}, True),
                                ("offered a run, and told go since", [OFFER, "go"], {}, True), ("claimed, beside a note's Save", [CLAIM], {"feedback": "and a note"}, True),
                                ("taken once, asked anew in a reply and claimed", [TOOK, "and once more", CLAIM], {}, True),
                                ("claimed once and taken since, a new word under it", [CLAIM, TOOK, "and once more"], {}, False),
                                ("that nobody took up", [], {}, False)):
    key = scene()
    ask(*marks)
    save(key, **note) if note else ap(key)
    got = look()
    doc = origin_doc(key)
    check((got, ASK in doc or "and once more" in doc, k.approval_of(doc)),
          ([(AP, key, "card" if note or not left else "taken")], not left, TODAY if left and not note else None),
          "a thread %s: %s" % (name, "left on the page for its run" if left else "taken in, and the Approve refused for it"))

key = scene()
ask("memo: claiming for yard-9, " + stamp(3 * HOUR))
THREADS[0]["replies"][0]["created_at"] = stamp(3 * HOUR)
ap(key)
check((look(), ASK in origin_doc(key), "Not approved" in " ".join(cards().get(key, []))), ([(AP, key, "card")], True, True),
      "a claim whose host never acted, two hours on: the words are taken in, and a card says so")

# the real claim, its read-back and the start's row, on a page that keeps the marks
stubs = {f: getattr(k, f) for f in ("lookout_gone", "post_mark", "lookout_spawn", "lookout_tool", "lookout_week", "claim_wait")}
k.lookout_gone, k.lookout_tool, k.lookout_week, k.claim_wait = GONE, lambda n: "/bin/true", lambda top: None, lambda: None
k.post_mark = lambda key, pin, tid, body: THREADS[0]["replies"].append({"id": "m%d" % len(THREADS[0]["replies"]), "body": body, "via": "claude", "created_at": stamp(0)})
k.lookout_spawn = lambda *a, **kw: ACTED.append("spawn") and None
k.judge_threads = lambda ts, *a, **kw: {t["id"]: ("act-plain", "rule", "") for t in ts}
for name, late in (("in the ask's own pass", 0), ("two passes later", 2)):
    key = scene()
    k.routed_docs = lambda *a, **kw: {key: {"space": k.pins()[key]["space"], "at": CLOCK[0]}}
    ask(TOOK, "and once more: section 3")
    acts = []
    for n in range(4):
        if n == late:
            ap(key, ago=5)
        acts += [a for _, _, a in look()]
        CLOCK[0] += 900
    check((ACTED, "taken" in acts, "section 3" in origin_doc(key), k.approval_of(origin_doc(key))), (["spawn"], True, False, TODAY),
          "work asked for anew under a comment taken once, the Approve %s: its run starts, and the Approve is taken" % name)


def reply(text, tid=0):
    THREADS[tid]["replies"].append(dict({"id": "r%d" % sum(len(t["replies"]) for t in THREADS), "body": text, "created_at": stamp(0)},
                                        **({"via": "claude"} if text.startswith("memo:") else {})))


def at_min(m):
    CLOCK[0] = NOW_BASE + 60 * m


k.post_mark = lambda key, pin, tid, body: reply(body, [t["id"] for t in THREADS].index(tid))
k.lookout_spawn = lambda req: ACTED.append((round((CLOCK[0] - NOW_BASE) / 60), req["text"])) and None


def asked_again(first, last=()):
    """The owner's ask, taken in at 2 min and typed anew at 4: FIRST's passes run before the take, then those at 5, 15 and 20.
    LAST: what is on the page beside it from 4 min on. The runs, each (its minute, the sections its brief holds), and the last acts."""
    key = scene()
    k.routed_docs = lambda *a, **kw: {key: {"space": k.pins()[key]["space"], "at": CLOCK[0]}}
    ask()
    first()
    at_min(2), reply(TOOK)
    at_min(4), reply("and once more: section 3")
    THREADS.extend(last)
    for m in (5, 15, 20):
        at_min(m)
        look()
    ends = {r["id"]: r["action"] for r in k.lookout_rows() if r["event"] == "request"}
    return [(m, [n for n in (2, 3, 4) if "section %d" % n in text]) for m, text in ACTED], sorted(ends.values())


check(asked_again(look), ([(20, [2, 3])], ["dispatching", "skipped"]),
      "a request claimed and then taken, a new one under the same comment: the old one lets go, and one run holds both sections")
check(asked_again(lambda: (at_min(1), reply("memo: claiming for yard-9, " + stamp(0)))), ([(20, [2, 3])], ["dispatching"]),
      "another host's claim from before the take, its lease still running: no hold on the ask typed anew")
check(asked_again(look, [{"id": "d1", "body": "and rewrite section 4", "anchor": "b-para", "created_at": k.dt.datetime.fromtimestamp(
    NOW_BASE + 270, k.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "replies": []}]), ([(20, [2, 3, 4])], ["dispatching", "skipped"]),
      "a request over two threads, one of them taken before its newest words: one run holds both")

# a claim names the session it was hailed to, and that session ends without acting
os.environ.update(KEEL_TRANSCRIPTS=str(T / "transcripts"), KEEL_SESSIONS=str(T / "sessions"))
(T / "transcripts" / "p").mkdir(parents=True)
(T / "sessions").mkdir()
SID, real_state, real_sess = "sess1234-5678", k.session_state, k.resolve_session
RUN_CLAIM = "memo: claiming for buildbox, 2026-12-24T10:00:00Z, run sess1234"
for name, rec, here, live, before, ended in (
        ("read ended", {"session_id": SID, "state": "completed"}, False, False, [], True),
        ("read ended, a bare claim before it", {"session_id": SID, "state": "failed"}, False, False, [CLAIM], True),
        ("read ended, the ask an offer told go", {"session_id": SID, "state": "completed"}, False, False, [OFFER, "go"], True),
        ("with no record, its transcript here and no live process", None, True, False, [], True),
        ("with no record and no transcript here", None, False, False, [], False),
        ("read ended, a registry here naming its live process", {"session_id": SID, "state": "completed"}, False, True, [], False),
        ("read live", {"session_id": SID, "state": "working"}, True, False, [], False)):
    for f, on, text in ((T / "transcripts" / "p" / (SID + ".jsonl"), here, "{}\n"),
                        (T / "sessions" / "x.json", live, json.dumps({"sessionId": SID, "pid": os.getpid()}))):
        f.write_text(text) if on else f.unlink(missing_ok=True)
    key = scene()
    k.routed_docs = lambda *a, **kw: {key: {"space": k.pins()[key]["space"], "at": CLOCK[0]}}
    ask(*before)
    if before:   # its hail, made before the first pass here
        reply(RUN_CLAIM)
        k.routed_docs = lambda *a, **kw: {}
    else:
        WHERE = IDLE
        k.resolve_session = lambda *a, **kw: ("idle", {"session_id": SID, "state": "idle"}, "x")
        look()
        assert [h[2] for h in HAILS] == ["request"] and THREADS[0]["replies"][-1]["body"].endswith(", run sess1234"), THREADS
    WHERE, k.resolve_session, k.session_state = ("none", None, None), real_sess, lambda sid: rec
    CLOCK[0] += 900
    ap(key, ago=5)
    look()
    doc = origin_doc(key)
    check((ASK in doc, k.approval_of(doc), "Not approved" in " ".join(cards().get(key, []))), (ended, None if ended else TODAY, ended),
          "a claim naming a session %s: %s" % (name, "the words are taken in, and a card says so" if ended else "the thread is left for it"))
k.session_state = real_state
for f, v in stubs.items():
    setattr(k, f, v)

for label, kind in (("act-plain", "request"), ("act-unclear", "offer")):
    key = scene()
    k.judge_threads = lambda ts, *a, **kw: {t["id"]: (label, "rule", "") for t in ts}
    k.routed_docs = lambda *a, **kw: {key: {"space": k.pins()[key]["space"], "at": CLOCK[0]}}   # a thread's ask is judged on a routed doc
    k.lookout_gone = lambda ev, kind, row, dry: {"action": "claimed", "why": "the claim waits a pass"}
    k.lookout_page_act = lambda ev, dry: {"action": "card", "card": "offered"}
    ask()
    ap(key)
    got = look()
    check((got, ASK in origin_doc(key), k.approval_of(origin_doc(key))), ([(AP, key, "taken"), (kind, key, "claimed" if kind == "request" else "card")], False, TODAY),
          "an ask with no mark yet, its %s in the Approve's own pass: left for it" % kind)

k.judge_threads = lambda ts, *a, **kw: {t["id"]: ("act-plain", "rule", "") for t in ts}
key = scene()
k.routed_docs = lambda *a, **kw: {key: {"space": k.pins()[key]["space"], "at": CLOCK[0]}}
real_sess, k.resolve_session = k.resolve_session, lambda *a, **kw: ("idle", {"session_id": "sess1234", "state": "idle"}, "x")
WHERE = IDLE
ask()
ap(key)
first, told = look(), [h[2] for h in HAILS]
CLOCK[0] += 900
look()
check((first[0], told, [h[2] for h in HAILS][len(told):]), ((AP, key, k.GATED), ["request"], ["approve-held"]),
      "an idle session, and work asked for beside an Approve: told of the work first, of the Approve a pass later")
k.resolve_session = real_sess
THREADS.clear()

for name, road in (("the next pass", "pass"), ("a session's pull", "session")):
    for beside in ("", "one word"):
        key = scene()
        ap(key, CLOSED + "old", ago=90)
        if beside:
            save(key, feedback=beside, ago=80)
        look()
        was = cards()[key]
        CLOCK[0] += 60
        if road == "pass":
            ap(key, origin_doc(key), ago=0)
            look()
        else:
            k.approve_log(key, "sp", [({"seq": 9, "at": stamp(0), "data": {}}, "approved", "Approved")])
        now = cards().get(key, [])
        check((["Not approved" in c for c in was], [("Not approved" in c, "no run started" in c) for c in now]), ([True], [(False, True)] if beside else []),
              "refused%s, then approved by %s: no card asks for another Approve" % (" beside a note" if beside else "", name))
k.judge_threads, k.lookout_gone, k.routed_docs, k.lookout_page_act = real_judge, real_gone, real_routed, real_act

print("approve_act: %s" % ("%d FAILED" % fails if fails else "all ok"))
sys.exit(1 if fails else 0)

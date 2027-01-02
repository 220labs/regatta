"""The lookout's half of the page's Approve (keel-approve-split S5), run by approve.sh: which event a Save on such a page
raises, from one read of origin, and the pass's first two rows. The real pass, state, pins and git over a scratch origin;
the room, who is on the branch and main's start of a run are stand-ins."""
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
    sys.exit("approve_events.py: run it through approve.sh")
D = Path(__file__).resolve().parent
T = Path(os.environ["APPROVE_T"]) / "events"
KEEL = D.parent / "bin" / "keel"
os.environ.update(MEMO_SHEEP_STATE=str(T / "sheep"), MEMO_STATE_DIR=str(T / "state"), ASK_CACHE_DIR=str(T / "ask"),
                  LOOKOUT_RUNS_DIR=str(T / "runs"), LOOKOUT_HOST="buildbox")
sys.argv = ["keel"]
ld = importlib.machinery.SourceFileLoader("keel", str(KEEL))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel", ld))
sys.modules["keel"] = k
ld.exec_module(k)
fails, N, HOUR = 0, [0], 3600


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
ROOMS, CALLS, ACTED, ROUTED, FETCHED = {}, [], [], {}, []


class Room:
    """spacesheep's MCP, a room per page: what was drained, and the receipts pushed."""
    def __init__(self, *a, **kw):
        self.key, self.timeout = "k", 5

    def call(self, name, args):
        CALLS.append((name, args.get("uuid") or args.get("space")))
        if name == "live_events":
            evs = [e for e in ROOMS.get(CALLS[-1][1], []) if e["seq"] > args["after"]]
            return {"events": evs, "next_after": max([args["after"]] + [e["seq"] for e in evs])}
        return {"ok": True, "tabs": 0}


def comments(mcp, key, space, *a, **kw):
    CALLS.append(("comments", space))
    return {"comments": []}


def run_where(top, branch, here, runs=None):
    return WHERE


def gone(ev, kind, row, dry):
    """main's act for a Save with nobody on the branch, which would start a run."""
    ACTED.append(ev["id"])
    return {"action": "card", "card": "main's rules had it"}


def drain(mcp, key, space, **kw):
    CALLS.append(("drain", key))
    return real_drain(mcp, key, space, **kw)


def spawn(*a, **kw):
    ACTED.append("spawned")
    return "a run"


real_fetch, real_drain, real_gone = k.fetch, k.drain_saves, k.lookout_gone


def fetch(top, branch, *a, **kw):
    FETCHED.append(branch)
    if branch in ONCE:
        ONCE.pop(branch)()
    if branch in BROKEN:
        raise k.Stop("fetch failed (no network) — nothing checked")
    return real_fetch(top, branch, *a, **kw)


k.Mcp, k.sheep_comments, k.run_where, k.lookout_gone, k.fetch, k.drain_saves = \
    Room, comments, run_where, gone, fetch, drain
k.resolve_session = lambda *a, **kw: ("none", None, None)
k.routed_docs = lambda *a, **kw: dict(ROUTED)
k.notes_pass = lambda dry: []
k.queue_prefetch = lambda *a: None
k.lookout_spawn = spawn
k.lookout_redeploy = lambda *a, **kw: []   # what a refusal redraws is S7's
QUEUED, NOBODY = ("queued", "a run is queued for the branch", None), ("none", None, None)
WHERE, BROKEN, ONCE = NOBODY, set(), {}   # ONCE: {branch: what happens on origin as it is fetched}


def reset():
    global WHERE, BROKEN
    WHERE, BROKEN = NOBODY, set()
    for f in [T / "sheep" / "sheep.json", T / "state" / k.LOOKOUT_LOG, T / "state" / k.LOOKOUT_STATE]:
        if f.exists():
            f.unlink()
    for box in (ROOMS, CALLS, ACTED, ROUTED, FETCHED):
        box.clear()
    asks()


def asks(*keys):
    rows = [dict(zip(("repo", "branch", "rel", "item"), k.key_parts(key) + ("D1",))) for key in keys]
    (T / "ask" / "asks.json").write_text(json.dumps({"t": time.time(), "asks": rows}))


def put(ref, rel, text):
    """REL as TEXT on a branch of origin: a commit made elsewhere, no ref here moved."""
    tree = T / "elsewhere"
    if not tree.exists():
        subprocess.run(["git", "clone", "-q", str(ORIGIN), str(tree)], check=True)
    git("fetch", "-q", "origin", top=tree)
    held = subprocess.run(["git", "-C", str(tree), "rev-parse", "-q", "--verify", "origin/" + ref], capture_output=True).returncode == 0
    git("checkout", "-q", "-B", "w", "origin/" + (ref if held else "main"), top=tree)
    (tree / rel).parent.mkdir(exist_ok=True)
    (tree / rel).write_bytes(text.encode("utf-8", "surrogateescape"))
    git("add", "-A", top=tree)
    git("commit", "-q", "--allow-empty", "-m", "doc", top=tree)
    git("push", "-q", "origin", "w:refs/heads/" + ref, top=tree)


def scene(text=CLOSED, main=None, name=None, keep=False, drawn=True, rel=None, space=None):
    """A branch whose doc is TEXT on origin and here, its page drawn with Approve; MAIN: main's copy, where it holds one."""
    if not keep:
        reset()
    N[0] += 1
    branch, rel = "claude/x/2026-12-24-%s" % (name or "e%d" % N[0]), rel or "docs/e%d-2026-12-24.md" % N[0]
    put(branch, rel, text)
    git("fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (branch, branch))
    git("branch", "-q", branch, "origin/" + branch)
    if main:
        put("main", rel, main)
    key = "widget@%s:%s" % (branch, rel)
    k.update_pin(key, lambda p: dict({"space": space or "sp-%d" % N[0], "branch": branch, "repo_path": str(TOP), "events_after": 0,
                                      "sha": git("rev-parse", branch)}, **({"approve_drawn": k.now_ts()} if drawn else {})))
    return key


def save(key, ago=60, who="sam", **data):
    room = ROOMS.setdefault(k.pins()[key]["space"], [])
    n = len(room) + 1
    at = k.dt.datetime.fromtimestamp(time.time() - ago + n, k.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    room.append({"seq": n, "at": at, "name": k.SAVE_EVENT, "from": {"name": who},
                 "data": dict({"items": {}, "comments": [], "feedback": "", "savedAt": at}, **data)})


def ap(key, text=CLOSED, **kw):
    save(key, approve=True, seal=k.seal(text), **kw)


def drop(key):
    git("push", "-q", "origin", ":refs/heads/" + k.key_parts(key)[1], top=T / "elsewhere")


def look(dry=False, only=None):
    """One pass: [(event kind, doc, action)] of its rows on the pages' Saves, in order of the kind."""
    del CALLS[:], ACTED[:], FETCHED[:]
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        rows = k.lookout(dry=dry, only=only)
    look.said = said.getvalue()
    return sorted((r["event"], r["doc"], r["action"]) for r in rows if r["event"] != "answer")   # main's, for git's commits


def cards():
    """{doc: [card, …]} the board would show: the latest row of each event."""
    latest, out = {}, {}
    for r in k.lookout_rows():
        latest[(r["doc"], r["id"])] = r
    for r in latest.values():
        if r.get("card"):
            out.setdefault(r["doc"], []).append(r["card"])
    return out


def outcomes():
    p = T / "state" / k.PAGE_SAVES
    rows = [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []
    return [r["outcome"] for r in rows if r["space"] == "sp-%d" % N[0]]


def relog(**fields):
    """Each row of the log with FIELDS, one that is None left out."""
    rows = [{f: v for f, v in dict(r, **fields).items() if v is not None} for r in k.lookout_rows()]
    (T / "state" / k.LOOKOUT_LOG).write_text("".join(json.dumps(r) + "\n" for r in rows))


def pending():
    return sorted((q["kind"], q["doc"]) for q in k.lookout_state()["pending"])


def drains():
    return [key for n, key in CALLS if n == "drain"]


def of_main(key):
    return "widget@main:" + k.key_parts(key)[2]


AP, HARD = k.APPROVE_SAVE, "main holds the doc"
print("== row 1: main holds the doc, or origin let its branch go")
for name, how, words in (("main's copy the page's", {"main": CLOSED}, "main already holds"),
                         ("another copy on main", {"main": CLOSED + "\nmore\n"}, "main's copy of this doc differs"),
                         ("the branch dropped", {}, "no longer on GitHub"),
                         ("main's copy with a D-item open", {"main": OPEN}, "main's copy of this doc differs")):
    key = scene(**how)
    if not how:
        drop(key)
    refs = git("ls-remote", "origin").split()
    ap(key)
    got = look()
    pin, rows = k.pins()[key], k.lookout_rows()
    check((got, pin["saves"], [words in c for c in cards().get(of_main(key), [])], cards().get(key)),
          ([(AP, key, "refused")], [], [True], None), "%s: the Approve refused, one card, under main's key" % name)
    check((words in pin["receipt"]["refused"][0]["why"], pin["receipt"]["refused"][0]["approve"], ("live_push", pin["space"]) in CALLS,
           [r["action"] for r in rows if r["event"] == "approve"], git("ls-remote", "origin").split() == refs),
          (True, True, True, ["approve " + ("landed" if how else "dropped")], True),
          "%s: the receipt says why, its verdict is logged, and nothing is pushed to git" % name)
    check((look(), pending(), cards() == {of_main(key): cards()[of_main(key)]}), ([], [], True), "%s: the next pass does nothing more" % name)

for name, how in (("landed", {"main": CLOSED}), ("dropped", {})):
    key = scene(**how)
    if not how:
        drop(key)
    save(key, feedback="one more thing")
    got = look()
    check((got, len(k.pins()[key]["saves"]), len(cards()[of_main(key)]), "receipt" in k.pins()[key], look(), ACTED, outcomes()),
          ([(AP, key, "refused")], 1, 1, False, [], [], ["held"]), "%s, words with no D-item open: left on the page, one card, no run" % name)
SAID = "2026-12-24T10:07:00Z"
for name, line, want in (("the doc settles", SAID, ([], {}, 1)), ("whose time no line names", "2026-12-24T10:08:00Z", ([(AP, "refused")], {1}, 1))):
    key = scene(main=CLOSED)
    save(key, feedback="one more thing", savedAt=SAID)
    sv = k.room_save(ROOMS[k.pins()[key]["space"]][-1], k.pins()[key]["space"])
    put("main", k.key_parts(key)[2], CLOSED + "\n> **Settled.** Save %s: [event %s] a slip\n" % (line, k.source_save_id(sv)))
    got, card = look(), cards().get(of_main(key))
    check(([(e, a) for e, _, a in got], {len(card)} if card else {}, len(k.pins()[key]["saves"])), want,
          "landed, no D-item open, a Save %s: %s" % (name, "one card" if want[0] else "no event and no card"))

for case in ("proved on main", "missing source", "ambiguous stamp", "wrong room", "proved only on branch"):
    key = scene(main=CLOSED)
    space, branch, rel = k.pins()[key]["space"], k.key_parts(key)[1], k.key_parts(key)[2]
    source = "f" * 40 if case == "missing source" else k.pins()[key]["sha"]
    save(key, feedback="legacy words", savedAt=SAID, sha=source)
    if case == "ambiguous stamp":
        save(key, feedback="another event", savedAt=SAID, sha=source)
    legacy = CLOSED + "\n> **Settled.** Save %s: old disposition\n" % SAID
    if case == "proved only on branch":
        put(branch, rel, k.with_routed(legacy, SAID, space, branch))
    put("main", rel, k.with_routed(legacy, SAID, "another-room" if case in ("wrong room", "proved only on branch") else space, branch))
    refs = git("ls-remote", "origin")
    got = look()
    want = [] if case == "proved on main" else [(AP, key, "refused")] * len(ROOMS[space])
    check((got, len(k.pins()[key]["saves"]), bool(cards()), git("ls-remote", "origin") == refs),
          (want, len(ROOMS[space]), bool(want), True), "legacy settlement %s: classify against main's own history" % case)
    if not want:
        check((look(), outcomes(), cards()), ([], [], {}), "a proven legacy disposition posts no refusal on the next pass either")

for name, how, want in (("open here", {"text": OPEN}, [("save", "card")]), ("landed, nothing open", {"main": CLOSED}, [(AP, "refused")])):
    key = scene(**how)
    ref = "main" if how.get("main") else k.key_parts(key)[1]
    save(key, ago=90, feedback="one", **({"items": {"D1": "B"}} if ref != "main" else {}))
    save(key, feedback="one and two", savedAt=SAID, **({"items": {"D1": "A"}} if ref != "main" else {}))
    sv = k.room_save(ROOMS[k.pins()[key]["space"]][-1], k.pins()[key]["space"])
    line = "\n> **Settled.** Save %s: [event %s] a slip\n" % (SAID, k.source_save_id(sv))
    put(ref, k.key_parts(key)[2], (how.get("main") or OPEN) + line)
    got = look()
    check([(e, a) for e, _, a in got], want, "%s, the newer of two Saves settled: the older is still heard" % name)

key = scene(OPEN + "\ncaf\udce9\n")   # Latin-1
save(key, items={"D1": "B"})
real, hailed = (k.resolve_session, k.hail_session, k.lookout_take), []
k.resolve_session = lambda *a, **kw: ("idle", {"session_id": "s" * 8, "state": "idle"}, "x")
k.lookout_take = lambda *a, **kw: (None, None)
k.hail_session = lambda rec, about, kind, *a, **kw: hailed.append(kind) or {"verdict": "delivered"}
got = look()
k.resolve_session, k.hail_session, k.lookout_take = real
check(([(e, a) for e, _, a in got], len(hailed)), ([("save", "hailed")], 1), "a doc no UTF-8 whose session is live: its Save is hailed, and the pass goes on")

key = scene(main=CLOSED)
ap(key, feedback="and a word")
look()
check(([s["data"]["feedback"] for s in k.pins()[key]["refused_saves"]], ["words saved with it were not taken in" in c for c in cards()[of_main(key)]], outcomes()),
      (["and a word"], [True], ["refused"]), "an Approve with words: its words are set aside, not lost, and the card and the board's note say so")
key = scene(main=CLOSED)
ap(key)
push = k.push_receipt
k.push_receipt = lambda *a: (_ for _ in ()).throw(__import__("http.client").client.IncompleteRead(b""))
first = look()
k.push_receipt = push
check((first, len(cards()[of_main(key)]), k.pins()[key]["receipt"]["refused"][0]["approve"], "not pushed" in look.said),
      ([(AP, key, "refused")], 1, True, True), "the page's answer cut short as the receipt is pushed: refused all the same, with its card")
key = scene(main=CLOSED + "\ncaf\udce9\n")   # Latin-1
ap(key)
check((look(), ["main's copy of this doc differs" in c for c in cards()[of_main(key)]]), ([(AP, key, "refused")], [True]), "main's copy no UTF-8: judged all the same")
key = scene()
ap(key)
ONCE[k.key_parts(key)[1]] = lambda: (put("main", k.key_parts(key)[2], CLOSED), drop(key))
check((look(), "main already holds" in cards()[of_main(key)][0]), ([(AP, key, "refused")], True), "a doc that lands as its own page is read: refused as landed")
key = scene(main=CLOSED)
k.update_pin(key, lambda p: dict(p, let_go=[p["space"]]))
ap(key)
check((look(), [c for c in CALLS if c[0] == "live_push"], len(cards()[of_main(key)])), ([(AP, key, "refused")], [], 1), "a page this pin let go: no receipt is pushed there")
key = scene(main=CLOSED.replace("Answer: A", "Answer: B"))
save(key, items={"D1": "B"})
check((look(), cards()), ([], {}), "words main's copy holds already: no event, no card")

key = scene(main=OPEN)
ap(key)
save(key, items={"D1": "B"})
k.lookout_gone = real_gone
check((look(), ACTED, ["this answer intake needs a PR" in c for c in cards()[of_main(key)]], cards().get(key), look(), sorted(outcomes())),
      ([(AP, key, "refused"), ("save", of_main(key), k.GATED)], [], [False, True], None, [("save", of_main(key), k.GATED)], ["held", "refused"]),
      "main's copy with a D-item open: the Approve refused, the answer a card under main's key, no run off the landed branch")
key = scene(OPEN)
WHERE = QUEUED
save(key, items={"D1": "B"})
first = look()
put("main", k.key_parts(key)[2], OPEN)
drop(key)
WHERE = NOBODY
check((first, look(), pending(), len(cards()[of_main(key)]), cards().get(key)),
      ([("save", key, k.GATED)], [("save", of_main(key), k.GATED)], [("save", of_main(key))], 1, None),
      "a `save` that waits as its doc lands: one card, under main's key, and the branch's event is gone")
key = scene(OPEN, main=OPEN)
k.update_pin(of_main(key), lambda p: {"space": "sp-own", "branch": "main", "repo_path": str(TOP), "events_after": 0})
save(key, items={"D1": "B"})
check((look(), len(cards().get(of_main(key), []))), ([("save", of_main(key), k.GATED)], 1),
      "main's pin with a page of its own and no Save: the branch page's answer under main's key is held and carded, not skipped")
put("main", k.key_parts(key)[2], CLOSED)
check((look(), [q for q in pending() if q[0] == "save"], len(cards().get(of_main(key), []))), ([(AP, key, "refused")], [], 1),
      "main then answers it another way: the pass's event takes the Save over, the held retry and its card are withdrawn")
key = scene(OPEN)
put("main", k.key_parts(key)[2], OPEN)
put("main", k.key_parts(key)[2], CLOSED.replace("Answer: A", "Answer: B"))
save(key, items={"D1": "B"})
first = look()
save(key, items={"D1": "A"})
check((first, look(), cards().get(key), ACTED), ([], [(AP, key, "refused")], None, []),
      "landed with a D-item open that main then answered, the merged branch still there: main's answer again raises nothing, another is carded, no run")
k.lookout_gone = gone
for pick in "BA":
    key = scene(OPEN, main=CLOSED)
    WHERE = QUEUED
    save(key, items={"D1": pick})
    check((look(), cards()), ([("save", key, k.GATED)], {}), "a branch that went on past its landing with a D-item open: its answer %s stays main's `save` there" % pick)
key = scene(OPEN + "\nmore\n", main=OPEN)
WHERE = QUEUED
save(key, items={"D1": "B"})
check((look(), cards()), ([("save", key, k.GATED)], {}), "the same with the item open on main too: the branch's run gets the answer")
key = scene(OPEN)
drop(key)
save(key, items={"D1": "B"})
check(look(), [("save", key, k.GATED)], "a dropped branch, a D-item open at its last tracking ref: the answer is main's `save`")
key = scene(OPEN)
drop(key)
branch = k.key_parts(key)[1]
git("config", "branch.%s.remote" % branch, "origin")
git("config", "branch.%s.merge" % branch, "refs/heads/" + branch)
git("update-ref", "-d", "refs/remotes/origin/" + branch)
save(key, items={"D1": "B"})
check((look(), "no longer on GitHub" in cards()[of_main(key)][0]), ([(AP, key, "refused")], True),
      "a dropped branch with no tracking ref: nothing is open, so the words are carded")
ap(key)
look()
check("priority" in k.pins()[key]["receipt"], False, "and an Approve's receipt names no priority, as no copy says one")

for name, says, want in (("an answer the owner took back", ({"items": {"D1": "B"}}, {"items": {"D1": "A"}}), []),
                         ("feedback saved three times as it grew", ({"feedback": "one"}, {"feedback": "one two"}, {"feedback": "one two three"}), [(AP, "refused")]),
                         ("two Saves of different notes", ({"comments": [{"text": "one"}]}, {"comments": [{"text": "two"}]}), [(AP, "refused")] * 2)):
    key = scene(main=CLOSED)
    for words in says:
        save(key, **words)
    check(([(kind, a) for kind, _, a in look()], len(cards().get(of_main(key), []))), (want, len(want)), "%s, on a landed doc: one card a word" % name)

print("== one page, one key")
for name, main_pin in (("no pin under main's key", None), ("a pin with only its marks", {"sent": ["m1"], "events_after": 0})):
    key = scene(main=CLOSED)
    ROUTED[of_main(key)] = {"space": k.pins()[key]["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
    if main_pin:
        k.update_pin(of_main(key), lambda p: main_pin)
    asks(of_main(key))
    ap(key)
    check((look(), drains(), len(cards()[of_main(key)]), look()), ([(AP, key, "refused")], [key], 1, []),
          "a routed doc landed, its page not adopted, %s: refused once, the room drained once" % name)
key = scene(main=CLOSED)
ROUTED[of_main(key)] = {"space": k.pins()[key]["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
k.update_pin(of_main(key), lambda p: {"space": "sp-own", "branch": "main", "repo_path": str(TOP), "events_after": 0})
ap(key)
check((look(), drains(), len(cards()[of_main(key)]), look()), ([(AP, key, "refused")], [key], 1, []),
      "a routed doc landed, main's pin with a page of its own: refused once, the room drained once")
key = scene(OPEN, main=OPEN)
line = k.pins()[key]["space"]
ROUTED[of_main(key)] = {"space": line, "landed": k.key_parts(key)[1], "at": k.now_ts()}
k.update_pin(of_main(key), lambda p: {"space": "sp-new", "old_space": line, "branch": "main", "repo_path": str(TOP), "events_after": 0})
asks(of_main(key))
save(of_main(key), items={"D1": "B"})
check((look(), drains()), ([("save", of_main(key), k.GATED)], [key, of_main(key)]),
      "a landed doc whose main pin lost the line's page and has one of its own: the answer there is main's `save`")
key = scene(main=CLOSED)
pin = k.pins()[key]
ROUTED[of_main(key)] = {"space": pin["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
k.update_pin(of_main(key), lambda p: dict(pin, adopted_from=key))
ap(key)
k.update_pin(key, lambda p: {"repo_path": str(TOP), "moved_to": of_main(key)})
pin_update, k.update_pin = k.update_pin, lambda key, f: pin_update(key, lambda p: f(p) if "receipt" not in f(p) else sys.exit("killed"))
try:
    look()
except SystemExit as e:
    cut = str(e)
k.update_pin = pin_update
check((cut, look(), drains(), look(), len(cards()[of_main(key)]), "receipt" in k.pins()[of_main(key)]),
      ("killed", [(AP, of_main(key), "card")], [of_main(key)], [], 1, True), "adopted, a pass cut short as it refuses: the next refuses it under main's key, its row the card")
key = scene(OPEN)
save(key, items={"D1": "B"})
look()
put("main", k.key_parts(key)[2], CLOSED)
k.update_pin(of_main(key), lambda p: dict(k.pins()[key], adopted_from=key))
k.update_pin(key, lambda p: {"repo_path": str(TOP), "moved_to": of_main(key)})
check((look(), cards().get(of_main(key))), ([], None), "a Save main's `save` settled before main's key adopted its page: no second card")
def adopt(key):
    k.update_pin(of_main(key), lambda p: dict(k.pins()[key], adopted_from=key))
    k.update_pin(key, lambda p: {"repo_path": str(TOP), "moved_to": of_main(key)})


for name, main, again in (("answered there", CLOSED, 0), ("open there too", OPEN, 0), ("answered there, a newer Save saying it again", CLOSED, 1),
                          ("open there too, a newer Save saying it again", OPEN, 1)):
    key = scene(OPEN)
    WHERE = QUEUED
    save(key, items={"D1": "B"}, ago=3 * HOUR)
    first = look()
    if again:
        save(key, items={"D1": "B"}, feedback="and why")
        real_drain(Room(), key, k.pins()[key]["space"])
    put("main", k.key_parts(key)[2], main)
    k.update_pin(of_main(key), lambda p: dict(k.pins()[key], adopted_from=key))
    k.update_pin(key, lambda p: {"repo_path": str(TOP), "moved_to": of_main(key)})
    WHERE = NOBODY
    look()
    check((first, {doc: len(c) for doc, c in cards().items()}), ([("save", key, k.GATED)], {of_main(key): 1}),
          "a `save` that waits as main's key adopts its page, the D-item %s: one card, under main's key" % name)
for name, broken, held in (("main not read, a run still queued", {"main"}, [("save", False)]), ("main read, and not by the full pass after it", set(), [])):
    key = scene(OPEN)
    WHERE = QUEUED
    save(key, items={"D1": "B"}, ago=3 * HOUR)
    look()
    put("main", k.key_parts(key)[2], CLOSED)
    adopt(key)
    WHERE, BROKEN = QUEUED if held else NOBODY, broken
    one = look(only={of_main(key)})
    left, BROKEN = [(kind, doc != key) for kind, doc in pending()], {"main"}
    look()
    check((len(one), left, sum(map(len, cards().values()))), (1, held, 1),
          "a one-doc pass for main's key after it adopted the page, %s: one event for the Save" % name)
key = scene(OPEN, main=OPEN)
pin = k.pins()[key]
k.update_pin(of_main(key), lambda p: {"space": "sp-own", "branch": "main", "repo_path": str(TOP), "events_after": 0})
save(of_main(key), feedback="a word on main's page")
real_drain(Room(), of_main(key), "sp-own")
ROUTED[of_main(key)] = {"space": pin["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
asks(of_main(key))
save(key, items={"D1": "B"})
check((look(), sorted(r["items"] for r in k.lookout_rows())), ([("save", of_main(key), k.GATED)] * 2, [[], ["D1"]]),
      "main's own page and the branch's, a Save of one seq on each: two events, neither lost")
old = scene(name="old")
new = scene(name="new", keep=True, rel=k.key_parts(old)[2], space=k.pins()[old]["space"])
WHERE = QUEUED
ROUTED[new] = {"space": k.pins()[old]["space"], "at": k.now_ts()}
ap(new)
check((look(), drains(), pending()), ([(AP, new, k.GATED)], [new], [(AP, new)]),
      "a page routed to a live successor, both pins drawn: one event, the successor's")
def unread(tops, horizon, keys=None, unread=None, **kw):
    unread.add("widget")
    return {}


drop(old)
k.routed_docs = unread
asks(old)   # listed as open by an older poll: drained, as ever, but still no key to end a Save under
listed = look()
check((listed, k.pins()[old].get("saves") != [], "Routed: lines" in k.lookout_rows()[-1].get("why", "")),
      ([(AP, new, k.GATED), (AP, old, k.GATED)], True, True), "the Routed: lines not read, the older branch gone and in asks.json: its Approve waits, unjudged")
k.update_pin(old, lambda p: {f: v for f, v in p.items() if f != "saves"})
asks()
first = look()
k.routed_docs = lambda *a, **kw: dict(ROUTED)
check((first, k.pins()[old].get("saves"), cards(), look()), ([(AP, new, k.GATED)], None, {}, [(AP, new, k.GATED)]),
      "the Routed: lines not read, the older branch gone: nothing is refused in its name")
put("main", k.key_parts(old)[2], CLOSED)
ROUTED.clear()
ROUTED[of_main(new)] = {"space": k.pins()[new]["space"], "landed": k.key_parts(new)[1], "at": k.now_ts()}
check((look(), len(cards()[of_main(new)]), cards().get(old)), ([(AP, new, "refused")], 1, None),
      "the successor landed: the older branch's key still raises nothing")

old = scene(name="older")
new = scene(name="newer", keep=True, rel=k.key_parts(old)[2], space=k.pins()[old]["space"])
ROUTED[new] = {"space": k.pins()[old]["space"], "at": k.now_ts()}
ap(old)
real_drain(Room(), old, k.pins()[old]["space"])
drop(old)
key_was, k.sheep_key = k.sheep_key, lambda *a, **kw: None
check(([r for r in look() if r[0] == AP], cards().get(of_main(old))), ([(AP, old, k.GATED)], None),
      "no key on this host, so no page's owner known, the older branch gone: its Approve waits, unjudged")
k.sheep_key = key_was

key = scene(main=OPEN)
ROUTED[of_main(key)] = {"space": k.pins()[key]["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
save(key, items={"D1": "B"})
check((look(only={of_main(key)}), drains()), ([("save", of_main(key), k.GATED)], [key]),
      "a one-doc pass named for main's key reads the page it has not adopted")
key = scene(OPEN)
WHERE = QUEUED
save(key, items={"D1": "B"}, ago=3 * HOUR)
look()
put("main", k.key_parts(key)[2], OPEN)
ROUTED[of_main(key)] = {"space": k.pins()[key]["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
BROKEN = {"main"}
check((look(only={of_main(key)}), pending()), ([("save", key, k.GATED)], [("save", key)]),
      "the same, origin not read and a `save` waiting under the branch's key: the Save stays its")
key = scene(OPEN)
WHERE = QUEUED
ap(key, OPEN, items={"D1": "B"})
look()
put("main", k.key_parts(key)[2], CLOSED)
ROUTED[of_main(key)] = {"space": k.pins()[key]["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
WHERE = NOBODY
check((look(only={of_main(key)}), pending(), look(), sum(map(len, cards().values()))), ([(AP, key, "refused")], [], [], 1),
      "the same, the Save then refused as landed: the `save` that waited is gone from the file too, and one card stands")
key = scene(main=CLOSED)
adopt(key)
save(of_main(key), feedback="a word")
check((look(), FETCHED), ([(AP, of_main(key), "card")], ["main"]), "words on main's own page: main is fetched once")

print("== row 2: a D-item open again")
key = scene(OPEN)
ap(key, OPEN)
check((look(), cards(), pending(), look(), len(k.lookout_rows())), ([(AP, key, k.GATED)], {}, [(AP, key)], [(AP, key, k.GATED)], 1),
      "the Approve waits, with no card and one row")
key = scene(OPEN)
ap(key, OPEN, ago=2 * HOUR + 60)
check((look(), ["an Approve waits — a D-item is open" in c for c in cards()[key]], look(), len(k.lookout_rows()), len(k.pins()[key]["saves"])),
      ([(AP, key, k.GATED)], [True], [(AP, key, k.GATED)], 1, 1), "two hours after the Save was made, whenever it was seen: one card, tried on")
state = (T / "sheep" / "sheep.json").read_text()
(T / "sheep" / "sheep.json").write_text(state[:40])
torn = look()
(T / "sheep" / "sheep.json").write_text(state)
check((torn, look(), len(cards()[key])), ([], [(AP, key, k.GATED)], 1), "the pin map torn for a pass: the Approve waits again once it reads")
k.update_pin(key, lambda p: dict(p, saves=[]))
check((look(), cards(), pending()), ([], {}, []), "taken in elsewhere: the card closes")
for name, listed in (("the doc not in asks.json", False), ("the doc in asks.json", True)):
    key = scene(OPEN)
    if listed:
        asks(key)
    save(key, items={"D1": "B"})
    check((look(), ACTED), ([("save", key, "card")], [k.lookout_rows()[0]["id"]]), "an answer, %s: main's `save` alone" % name)
key = scene(OPEN)
ap(key, OPEN, feedback="and a word")
check((look(), "(empty)" in look.said, pending()), ([("save", key, "card")], False, []), "an Approve with words: main's `save` alone")

k.routed_docs = unread
key = scene(OPEN)
asks(key)
save(key, items={"D1": "B"}, ago=3 * HOUR)
check((look(), drains()), ([("save", key, "card")], [key]), "the Routed: lines not read: an answer to an open D-item is main's `save` all the same")
key = scene(OPEN, main=OPEN)
ROUTED[of_main(key)] = {"space": k.pins()[key]["space"], "landed": k.key_parts(key)[1], "at": k.now_ts()}
k.routed_docs = lambda *a, unread=None, **kw: unread.add("widget") or dict(ROUTED)   # the cache's hits
asks(of_main(key))
save(key, items={"D1": "B"})
check((look(), drains()), ([("save", of_main(key), k.GATED)], [key]), "the same of a landed doc whose page is not adopted, listed under main's key")
k.routed_docs = lambda *a, **kw: dict(ROUTED)
key = scene(OPEN)
save(key, items={"D1": "B"})
real_drain(Room(), key, k.pins()[key]["space"])
k.drain_saves = lambda *a, **kw: (_ for _ in ()).throw(k.Stop("space not found"))
check(look(), [("save", key, "card")], "an answer on the pin, its page gone from the server: main's `save`")
k.drain_saves = drain
for name, words in (("a priority", {"priority": "high"}), ("words the doc holds", {"feedback": "one more thing"})):
    key = scene(OPEN + "\none more thing\n")
    ap(key, OPEN, ago=3 * HOUR, **words)
    check((look(), len(cards()[key])), ([(AP, key, k.GATED)], 1), "an Approve with %s: it waits, with its card" % name)

key = scene(drawn=True)
WHERE = QUEUED
save(key, feedback="a word", ago=3 * HOUR)
look()
k.update_pin(key, lambda p: dict(p, approve_drawn=k.now_ts() - 15 * 86400))
look()
state = (T / "sheep" / "sheep.json").read_text()
(T / "sheep" / "sheep.json").write_text(state[:40])
torn, held = look(), pending()
(T / "sheep" / "sheep.json").write_text(state)
check((torn, held, look(), len(cards()[key])), ([], [(AP, key)], [(AP, key, k.GATED)], 1),
      "words on a page drawn over fourteen days ago, the pin map torn for a pass: they still wait")

print("== the open items are origin's, now")
key = scene(OPEN)
asks(key)
WHERE = QUEUED
mirror = k.ask_mirror(TOP)
subprocess.run(["git", "clone", "-q", "--mirror", str(ORIGIN), str(mirror)], check=True)
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
save(key, feedback="a word")
check(look(), [(AP, key, k.GATED)],
      "asks.json and helm's mirror both older than the answer: the pass's own event, never both")
subprocess.run(["rm", "-rf", str(mirror)], check=True)

key = scene(OPEN)
asks(key)
save(key, feedback="a word", ago=3 * HOUR)
WHERE = QUEUED
first, held = look(), pending()
k.lookout_log(dict(k.lookout_rows()[-1], card="main's late card"))
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
asks()
second = look()
check((first, held, second, [q for q in pending() if q[0] != "answer"], [c for c in cards().get(key, []) if "main's late" in c]),
      ([("save", key, k.GATED)], [("save", key)], [(AP, key, k.GATED)], [(AP, key)], []),
      "the last D-item closes while main's `save` waits: the pass's event alone, main's card closed")
put(k.key_parts(key)[1], k.key_parts(key)[2], OPEN)
third, held = look(), [q for q in pending() if q[0] != "answer"]
check((third, held, cards().get(key)), ([("save", key, k.GATED)], [("save", key)], None), "and opens again: main's `save` alone, the pass's card closed")

for name, main in (("a live branch", None), ("a doc main holds", CLOSED)):
    key = scene(OPEN)
    WHERE = QUEUED
    save(key, items={"D1": "B"})
    first = look()
    save(key, items={"D1": "B"}, feedback="and why")
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
    if main:
        put("main", k.key_parts(key)[2], main)
    WHERE = NOBODY
    check((first, look(), ACTED), ([("save", key, k.GATED)], [(AP, key, "refused" if main else "card")], []),
          "a `save` that waits, a newer Save that says it again, then the D-item closed, %s: the pass's event alone" % name)
key = scene(OPEN)
asks(key)
save(key, feedback="a word")
first = look()
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
asks()
check((first, look(), len(k.pins()[key]["saves"])), ([("save", key, "card")], [], 1),
      "words main's settled `save` had while a D-item was open: no event once it closes")
ap(key)
WHERE = QUEUED
check(look(), [(AP, key, k.GATED)], "an Approve made after that is still the pass's")
for name, old in (("", False), (", its row older than this step", True)):
    key = scene(OPEN, drawn=False)
    asks(key)
    save(key, items={"D1": "B"}, ago=3 * HOUR)
    first = look()
    if old:
        relog(save_ats=None)
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
    asks()
    k.update_pin(key, lambda p: dict(p, approve_drawn=k.now_ts()))
    check((first, look()), ([("save", key, "card")], []), "an answer main's `save` settled before the page had the button%s: no event" % name)

print("== what cannot be read, and what is not")
key = scene()
ap(key, ago=3 * HOUR)
BROKEN = {"main"}
check((look(), "fetch failed" in cards()[key][0], len(k.pins()[key]["saves"])), ([(AP, key, k.GATED)], True, 1),
      "main not fetched: the Approve waits, judged by nothing")
BROKEN = set()
put("main", k.key_parts(key)[2], CLOSED)
check((look(), cards().get(key), len(cards()[of_main(key)])), ([(AP, key, "refused")], None, 1), "read again and landed: refused, the wait's card closed")
key = scene(OPEN)
WHERE = QUEUED
save(key, items={"D1": "B"}, ago=3 * HOUR)
look()
relog(gated_since=k.now_ts() - 3 * HOUR)
look()
for name, how in (("main not fetched", "fetch"), ("the page not answering", "drain")):
    BROKEN = {"main"} if how == "fetch" else set()
    k.drain_saves = drain if how == "fetch" else lambda *a, **kw: (_ for _ in ()).throw(k.Stop("no answer"))
    first = look()
    BROKEN, k.drain_saves = set(), drain
    check((first, look(), cards()), ([("save", key, k.GATED)], [("save", key, k.GATED)], {key: [k.lookout_rows()[1]["card"]]}),
          "%s while main's `save` waits: the Save stays its, its card up" % name)
key = scene(OPEN)
WHERE = QUEUED
save(key, items={"D1": "B"}, ago=3 * HOUR)
look()
relog(gated_since=k.now_ts() - 3 * HOUR)
look()
up = cards()
save(key, items={"D1": "B"}, feedback="and why")
BROKEN = {"main"}
look()
check((list(cards()) == list(up), [("main could not be read" in c) for c in cards()[key]], len(up), ("save", key) in pending()),
      (True, [True], 1, True), "main not fetched as a newer Save says a waiting `save`'s again: the `save` stays, its card naming the read")
BROKEN = set()
key = scene(CLOSED + "\none more thing\n")
save(key, feedback="one more thing", ago=3 * HOUR)
BROKEN = {"main"}
check((look(), cards()), ([], {}), "main not fetched, a Save whose words the doc holds: no event, no card")
head = lambda key: git("rev-parse", "origin/" + k.key_parts(key)[1])
for name, who, words, want in (("a guest's priority", "kim", True, []), ("the owner's priority", "sam", True, [k.GATED])):
    key = scene(CLOSED + "\none more thing\n")
    WHERE = QUEUED
    save(key, feedback="one more thing", priority="high", sha=head(key), who=who, ago=-5)
    check([a for _, _, a in look()], want, "%s beside words the doc holds: %s" % (name, "waits" if want else "no event, as no pull takes it"))
HIGH = CLOSED.replace("handed over 2026-12-24\n", "handed over 2026-12-24\nPriority: high\n")
for name, how, want in (("landed by a squash", [CLOSED], [(AP, "refused")]), ("landed with the word", [HIGH], []),
                        ("landed with the word, which main then dropped", [HIGH, CLOSED], [])):
    for rewritten in (False, True):
        key = scene()
        save(key, priority="high", sha="f" * 40 if rewritten else head(key), ago=5)
        for text in how:
            put("main", k.key_parts(key)[2], text + "\nmore\n")   # else the branch's own commit, made in the same second
        check(([(kind, a) for kind, _, a in look()], len(cards().get(of_main(key), [])), look()), (want, len(want), []),
              "the owner's priority alone, the doc %s%s: %s" % (name, ", the branch rewritten" * rewritten, "one card" if want else "nothing"))
key = scene()
save(key, priority="high", sha="f" * 40)
ROOMS[k.pins()[key]["space"]][0]["at"] = ""
os.environ["GIT_COMMITTER_DATE"] = "2026-06-01T00:00:00Z"
for text in (HIGH, CLOSED + "\nmore\n"):
    put("main", k.key_parts(key)[2], text)
del os.environ["GIT_COMMITTER_DATE"]
check((look(), cards()), ([], {}), "a priority with no time on its Save, which main's copy showed months ago: nothing")
key = scene()
save(key, priority="high", feedback="note one", sha=head(key), ago=9)
save(key, priority="normal", feedback="note two", sha=head(key), ago=8)
put("main", k.key_parts(key)[2], CLOSED + "\nnote one\n\nnote two\n")
check((look(), cards()), ([], {}), "a priority the owner took back in a newer Save, both taken in elsewhere: nothing")
key = scene()
sha = head(key)
drop(key)
git("branch", "--unset-upstream", k.key_parts(key)[1])
git("update-ref", "-d", "refs/remotes/origin/" + k.key_parts(key)[1])
save(key, priority="high", sha=sha, ago=-5)
check([a for _, _, a in look()], [k.GATED], "the owner's priority alone, on a branch origin never had: it waits")
key = scene()
WHERE = QUEUED
ap(key)
look()
WHERE = NOBODY
put("main", k.key_parts(key)[2], CLOSED)
k.drain_saves = lambda *a, **kw: (_ for _ in ()).throw(k.Stop("space not found"))
check((look(), len(cards()[of_main(key)])), ([(AP, key, "refused")], 1), "landed, and its page gone from the server: the Approve on the pin is refused")
k.drain_saves = drain
odd = scene(name="a-latin", text=CLOSED + "\ncaf\udce9\n")   # Latin-1
key = scene(OPEN, name="b-after", keep=True)
save(odd, feedback="a word")
save(key, items={"D1": "B"})
check(look(), [(AP, odd, k.GATED), ("save", key, "card")], "a doc no UTF-8, on a pin main's own reader of answers leaves alone: its words wait, and the page after it is read")
bytes_text = k.git_bytes_text


def show_fails(at, after=0):
    """git_bytes_text, its reads at AT failing past the first AFTER, as a git killed at its bound does."""
    n = []

    def read(top, *a, **kw):
        if a[0] == "show" and a[1].startswith(at + ":"):
            n.append(a)
            if len(n) > after:
                return None
        return bytes_text(top, *a, **kw)
    return read


key = scene(main=CLOSED.replace("Answer: A", "Answer: B"))
save(key, items={"D1": "B"})
k.git_bytes_text = show_fails("refs/remotes/origin/main", 1)
check((look(), cards()), ([], {}), "main's copy read once, a second read failing: no event for words it holds")
k.git_bytes_text = show_fails("refs/remotes/origin/main")
check((look(), "did not read" in k.lookout_rows()[-1]["why"]), ([(AP, key, k.GATED)], True), "main's copy not read at all: nothing is ended")
key = scene(OPEN)
WHERE = QUEUED
save(key, items={"D1": "B"}, ago=3 * HOUR)
first = look()
k.git_bytes_text = show_fails("refs/remotes/origin/" + k.key_parts(key)[1])
second = look()
k.git_bytes_text, WHERE = bytes_text, NOBODY
check((first, second, cards().get(key)), ([("save", key, k.GATED)],) * 2 + (None,), "the branch's copy not read while main's `save` waits: the Save stays its")
rel = "docs/feature-2026-12-24.md"
key = "widget@feature/x:" + rel
put("feature/x", rel, OPEN)
git("fetch", "-q", "origin", "+refs/heads/feature/x:refs/remotes/origin/feature/x")
k.update_pin(key, lambda p: {"space": "sp-feature", "branch": "feature/x", "repo_path": str(TOP), "events_after": 0})
asks(key)
ap(key, OPEN)
look()
save(key, items={"D1": "B"})
check(look(), [(AP, key, k.GATED), ("save", key, "card")], "a branch no Approve is taken on, one on its pin: the answer is main's `save` at once")
key = scene(OPEN)
plain = T / "plain" / "gone"
plain.mkdir(parents=True)
bad = "gone@claude/x/2026-12-24-g:docs/g-2026-12-24.md"
k.update_pin(bad, lambda p: {"space": "sp-bad", "branch": "claude/x/2026-12-24-g", "repo_path": str(plain), "events_after": 0, "approve_drawn": k.now_ts()})
ap(bad)
save(key, items={"D1": "B"})
check(look(), [(AP, bad, k.GATED), ("save", key, "card")], "a page whose checkout is no repository waits, and the page after it is read")
key = scene(OPEN)
ap(key, OPEN, ago=3 * HOUR)
BROKEN = {"main"}
look()
first, BROKEN = cards()[key], set()
look()
check((["fetch failed" in c for c in first], ["D-item is open" in c for c in cards()[key]]), ([True], [True]),
      "the wait's reason changes: its card says the new one")
key = scene(OPEN)
drop(key)
git("branch", "--unset-upstream", k.key_parts(key)[1])
git("update-ref", "-d", "refs/remotes/origin/" + k.key_parts(key)[1])
save(key, items={"D1": "B"})
check(look(), [("save", key, k.GATED)], "a branch origin never had, a D-item open here: the answer is main's `save`")
key = scene()
ap(key, ago=3 * HOUR)
BROKEN = {"main"}
look()
BROKEN, k.drain_saves = set(), lambda *a, **kw: (_ for _ in ()).throw(k.Stop("503"))
look()
k.drain_saves = drain
check(["did not answer (503)" in c for c in cards()[key]], [True], "origin reads again and the page does not: the card says the page")
a = scene()
z = scene(keep=True)
WHERE = QUEUED
ap(a), ap(z)
ONCE[k.key_parts(a)[1]] = lambda: (put("main", k.key_parts(z)[2], CLOSED), drop(z))
check((look(), "main already holds" in cards()[of_main(z)][0]), ([(AP, a, k.GATED), (AP, z, "refused")], True),
      "a doc that lands while the pass reads another page: refused as landed, not as a branch gone")
dead = [scene(name="a%d" % n, keep=n > 0, main=CLOSED) for n in range(3)]
key = scene(name="b", keep=True, text=OPEN)
asks(key)
save(key, items={"D1": "B"})
k.drain_saves = lambda mcp, doc, *a, **kw: (_ for _ in ()).throw(k.Stop("space not found")) if doc in dead else drain(mcp, doc, *a, **kw)
check(look(), [("save", key, "card")], "three landed pages the server no longer has: the page after them is read")
k.drain_saves = drain
a = scene()
b = scene(keep=True)
c = scene(keep=True, drawn=False)
WHERE = QUEUED
asks()
ap(a), ap(b), ap(c)
look()
check((sorted(drains()), [n for n, _ in CALLS if n == "comments"], FETCHED.count("main")),
      (sorted([a, b]), [], 1), "a page never drawn with the button is not read, comments are not either, main is fetched once")
k.update_pin(a, lambda p: dict(p, approve_drawn=k.now_ts() - 15 * 86400, saves=[]))
look(), look()   # the first closes the Approve's own event
check(drains(), [b], "nor one drawn with it fifteen days ago with no Approve waiting")
key = scene(main=CLOSED)
git("fetch", "-q", "origin", "+main:refs/remotes/origin/main")
ap(key)
check((look(dry=True), FETCHED, len(k.pins()[key]["saves"]), k.lookout_rows()), ([(AP, key, "would refuse")], [], 1, []),
      "a dry pass fetches nothing and writes nothing")
key = scene(main=CLOSED)
ap(key)
real, Room.call = Room.call, lambda self, name, args: (_ for _ in ()).throw(k.Stop("no answer"))
first = look()
Room.call = real
check((first, look()), ([], [(AP, key, "refused")]), "a room that does not answer: nothing, then the next pass refuses")

print("== the board, once the branch's PR ended")
key = scene(main=OPEN)
k.lookout_gone = real_gone
ap(key)
save(key, items={"D1": "B"})
look()
code = r'''
import importlib.machinery, importlib.util, json, sys
from pathlib import Path
path, top, branch = sys.argv[1:4]
sys.path.insert(0, str(Path(path).parent))
ld = importlib.machinery.SourceFileLoader("helm_render", path)
hr = importlib.util.module_from_spec(importlib.util.spec_from_loader("helm_render", ld))
sys.modules["helm_render"] = hr
ld.exec_module(hr)
hr.helmlib.repo_tops = lambda: {"widget": [Path(top)]}
hr.helmlib.branch_ended = lambda states, repo, b, *tip: "merged" if b == branch else None
hr.peer_lookout_rows = lambda: {}
print(json.dumps([c.get("doc") for c in hr.lookout_cards()]))
'''
render = D.parents[1] / "helm" / "bin" / "helm_render.py"
if render.is_file():
    r = subprocess.run([sys.executable, "-c", code, str(render), str(TOP), k.key_parts(key)[1]], capture_output=True, text=True,
                       env=dict(os.environ, PLAN_KEEL=str(KEEL)), timeout=120)
    check(r.stdout.strip() or r.stderr[-600:], json.dumps([of_main(key)] * 2), "helm keeps the refusal's card, and the answer's")
else:
    print("  skip helm is not here: the board's case")

key = scene(OPEN)
save(key, items={"D1": "B"})
(TOP / ".claude").mkdir(exist_ok=True)
(TOP / ".claude" / "workflow.json").write_text('{"main": "trunk"}')
put("trunk", k.key_parts(key)[2], OPEN)
drop(key)
seen = [look(), look()]
check((seen, [k.card_open(r, {}) for r in k.lookout_rows() if r.get("card")][-1:], len(k.pins()[key]["saves"])),
      ([[("save", of_main(key), k.GATED)]] * 2, [True], 1),
      "landed on a main of another name, its branch gone: the Save is held and carded each pass")
key = scene(CLOSED)
save(key, ago=8 * 3600, priority="high")
put("trunk", k.key_parts(key)[2], CLOSED)
drop(key)
was = git("rev-parse", "refs/heads/main", top=ORIGIN)
for repo, ref in ((ORIGIN, "refs/heads/main"), (TOP, "refs/remotes/origin/main")):   # an origin with no main at all
    git("update-ref", "-d", ref, top=repo)
check(([a for _, _, a in look()], HARD in str(cards())), (["refused"], True),
      "a priority alone, landed on a main of another name, its branch gone: carded as on main")
git("update-ref", "refs/heads/main", was, top=ORIGIN)
(TOP / ".claude" / "workflow.json").unlink()

key = scene(OPEN)
save(key, items={"D1": "B"}, sha=head(key))
put("main", k.key_parts(key)[2], OPEN)
check([look(), look()], [[("save", of_main(key), k.GATED)]] * 2, "a landed doc's Save, on its branch's pin alone: held")
put("main", k.key_parts(key)[2], OPEN.replace("➤ Answer:", "➤ Answer: B"))
check(([a for _, _, a in look()], pending(), cards()), (["skipped"], [], {}), "and over once main holds the answer")
key = scene(OPEN)
save(key, items={"D1": "B"}, sha=head(key))
put("main", k.key_parts(key)[2], OPEN)
look()
sv = k.pins()[key]["saves"][0]
put("main", k.key_parts(key)[2], OPEN + "\n> **Settled.** Save %s: [event %s] not needed\n" % (k.sent_stamp(sv), k.source_save_id(sv, k.pins()[key]["space"])))
check(([a for _, _, a in look()], pending(), cards()), (["skipped"], [], {}), "and over once a line on main settles that Save")
key = scene(OPEN)
save(key, items={"D1": "B"}, sha=head(key))
put("main", k.key_parts(key)[2], OPEN)
look()
ROOMS.clear()
k.update_pin(key, lambda p: dict(p, saves=[]))
check(([a for _, _, a in look()], pending()), (["skipped"], []), "and once its Save left the branch's pin")

print("== ship-priority S4")
key = scene(main=CLOSED)   # ship-priority S4: a priority alone wakes no pass, so it can wait in the pin when the Approve comes
save(key, priority="high")
ap(key)
refs, got = git("ls-remote", "origin"), look()
check((sorted(set(got)), [sv["data"].get("priority") for sv in k.pins()[key]["saves"]], "receipt" in k.pins()[key], git("ls-remote", "origin") == refs),
      ([(AP, key, "refused")], ["high"], True, True), "landed, a priority alone waiting: the Approve still gets its receipt, and nothing is written")

print("== keel-save-notes S3: issue [keel-restated-by-text] through approve_split and lookout grouping")
row_a = {"at": 4, "row": "A", "quote": "One paragraph of the doc.", "text": "yes"}
row_z = {"at": 4, "row": "z", "quote": "One paragraph of the doc.", "text": "yes"}
for label, pair in (("A then z, identical words", (row_a, row_z)), ("z then A, identical words", (row_z, row_a)),
                    ("same row repeated, identical words", (row_a, row_a))):
    key = scene(main=CLOSED)
    for note in pair:
        save(key, comments=[dict(note)])
    check(([(kind, a) for kind, _, a in look()], len(cards().get(of_main(key), []))), ([(AP, "refused")] * 2, 2),
          "landed, %s: neither Save restates the other" % label)
for label, who1, who2, d1, d2 in (("different viewers, identical notes", "sam", "kim", {"comments": [row_a]}, {"comments": [row_a]}),
                                  ("different viewers, identical items", "sam", "kim", {"items": {"D1": "B"}}, {"items": {"D1": "B"}})):
    key = scene(main=CLOSED)
    save(key, who=who1, **d1)
    save(key, who=who2, **d2)
    got = look()
    check(([(kind, a) for kind, _, a in got], len(cards().get(of_main(key), []))), ([(AP, "refused")] * 2, 2),
          "landed, %s: two separate events" % label)
# Mixed Saves in both orders on the no-open-item path (landed):
# 1) mixed (item + note) then item-only taking D1 back to A: mixed Save is NOT restated (its note still raises an event)
key = scene(main=CLOSED)
save(key, items={"D1": "B"}, comments=[row_a])
save(key, items={"D1": "A"})
check(([(kind, a) for kind, _, a in look()], len(cards().get(of_main(key), []))), ([(AP, "refused")], 1),
      "mixed Save then item-only Save: note Save is not restated even when item-only matches doc")
# 2) item-only then mixed Save: item-only replacement rule kept (only the mixed Save raises an event)
key = scene(main=CLOSED)
save(key, items={"D1": "B"})
save(key, items={"D1": "A"}, comments=[row_a])
check(([(kind, a) for kind, _, a in look()], len(cards().get(of_main(key), []))), ([(AP, "refused")], 1),
      "item-only Save then mixed Save: item-only replacement rule kept, one event for the mixed Save")
# Carried `save` events across the open -> closed transition (mixed, reverse, and taken-back item-only)
for label, first_save, second_save, want_events, want_cards in (
        ("carried mixed Save then item-only closing to A", {"items": {"D1": "B"}, "comments": [row_a]}, {"items": {"D1": "A"}}, [(AP, "refused")], 1),
        ("carried item-only Save then mixed Save closing to A", {"items": {"D1": "B"}}, {"items": {"D1": "A"}, "comments": [row_a]}, [(AP, "refused")], 1),
        ("carried item-only Save then item-only taking back to A", {"items": {"D1": "B"}}, {"items": {"D1": "A"}}, [], 0)):
    key = scene(OPEN)
    WHERE = QUEUED
    save(key, **first_save)
    first = look()
    save(key, **second_save)
    put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
    put("main", k.key_parts(key)[2], CLOSED)
    WHERE = NOBODY
    second = look()
    check((first, [(kind, a) for kind, _, a in second], len(cards().get(of_main(key), [])), [q for q in pending() if q[0] == "save"]),
          ([("save", key, k.GATED)], want_events, want_cards, []),
          "%s: carried event retired cleanly" % label)
# The newer Save's own `save` event was settled without its words: nothing else stands for the older one, whose event stays
key = scene(OPEN)
WHERE = QUEUED
save(key, items={"D1": "B"})
look()
save(key, items={"D1": "A"})
space, newer = k.pins()[key]["space"], ROOMS[k.pins()[key]["space"]][1]
k.lookout_log(dict([r for r in k.lookout_rows() if r["event"] == "save"][-1], id="save:%s:2" % space, action="card", card="told",
                   seqs=[2], save_ats=[[2, k.epoch(newer["at"]), space]], ts=k.now_ts()))
for ref in (k.key_parts(key)[1], "main"):
    put(ref, k.key_parts(key)[2], CLOSED.replace("Answer: A", "Answer: neither"))
look()
check([e["seqs"] for e in k.lookout_state()["pending"] if e["kind"] == "save"], [[1]], "a Save said again by one a settled `save` skipped: its event stays")
# One event for two people's Saves: one's answer is taken back, the other's note was left by a settled `save`, so the event stays
key = scene(OPEN)
WHERE = QUEUED
save(key, who="kim", comments=[row_a])
look()
row = [r for r in k.lookout_rows() if r["event"] == "save"][-1]
k.lookout_log(dict(row, action="card", card="told", ts=k.now_ts()))
save(key, items={"D1": "B"})
look()
both = [e["seqs"] for e in k.lookout_state()["pending"] if e["kind"] == "save"]
save(key, items={"D1": "A"})
put(k.key_parts(key)[1], k.key_parts(key)[2], CLOSED)
look()
check((both, [e["seqs"] for e in k.lookout_state()["pending"] if e["kind"] == "save"]), ([[1, 2]], [[1, 2]]),
      "an event for two Saves, one of them taken back: it stays for the other's note")
# Open-item path: grouping preserves both note Saves (both orders + different viewers) while keeping item-only replacement
for label, s1, s2, want_seqs, want_by in (
        ("A then z identical notes", ("sam", {"comments": [row_a]}), ("sam", {"comments": [row_z]}), [1, 2], ["sam"]),
        ("z then A identical notes", ("sam", {"comments": [row_z]}), ("sam", {"comments": [row_a]}), [1, 2], ["sam"]),
        ("different viewers identical notes", ("sam", {"comments": [row_a]}), ("kim", {"comments": [row_a]}), [1, 2], ["kim", "sam"]),
        ("mixed then item-only", ("sam", {"items": {"D1": "B"}, "comments": [row_a]}), ("sam", {"items": {"D1": "A"}}), [1, 2], ["sam"]),
        ("item-only then mixed", ("sam", {"items": {"D1": "B"}}), ("sam", {"items": {"D1": "A"}, "comments": [row_a]}), [2], ["sam"])):
    key = scene(OPEN)
    WHERE = QUEUED
    save(key, who=s1[0], **s1[1])
    save(key, who=s2[0], **s2[1])
    got = look()
    rows = [r for r in k.lookout_rows() if r["doc"] == key and r["event"] == "save"]
    seqs = [a[0] for a in rows[-1].get("save_ats") or []]
    check((got, seqs, rows[-1].get("saved_by")), ([("save", key, k.GATED)], want_seqs, want_by),
          "open-item grouping, %s: seqs=%s by=%s" % (label, want_seqs, want_by))

print("approve_events: %s" % ("%d FAILED" % fails if fails else "all ok"))
sys.exit(1 if fails else 0)

"""The page's Approve on the real `sheep pull` (keel-approve-split S1), run by approve.sh: the rows of the design's
rule.py, what origin says of the doc, the redraws, the stamp's keeping, the wait's words and `keel open`."""
import contextlib
import html
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

if not os.environ.get("APPROVE_T"):
    sys.exit("approve.py: run it through approve.sh")
T, D = Path(os.environ["APPROVE_T"]), Path(__file__).resolve().parent
sys.argv = ["keel"]
ld = importlib.machinery.SourceFileLoader("keel", str(D.parent / "bin" / "keel"))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel", ld))
sys.modules["keel"] = k
ld.exec_module(k)

fails, TODAY = 0, k.dt.date.today().isoformat()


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


ORIGIN, TOP, REL = T / "origin.git", T / "p" / "widget", "docs/widget-2026-12-24.md"
subprocess.run(["git", "init", "-q", "--bare", str(ORIGIN)], check=True)
subprocess.run(["git", "init", "-q", str(TOP)], check=True)
git("remote", "add", "origin", str(ORIGIN))
git("commit", "-q", "--allow-empty", "-m", "first")
git("push", "-q", "origin", "main")

DOC = """# Widget — a fixture (design, 2026-12-24)

Status: answered — 1 of 1 decision answered · action plan: 0 of 2 steps done · handed over 2026-12-24

One paragraph of the doc.

- **D\x31 — Which store** (context).
  - A — the file
  - B — the table

  Reversible: yes

  \u27a4 Recommended: A

  \u27a4 Answer: A

## Action plan

- **S1 — First** — it builds. · session `worker` · after: — · lines: 400 · status: not started
- **S2 — Second** — it builds. · session `worker` · after: S1 · lines: 400 · status: not started

## Open feedback
"""
TITLE, PARA = DOC.split("\n")[0], "One paragraph of the doc."
FORGED = "x\nStatus: answered — 1 of 1 decision answered · approved 2026-12-24"
N, WOKE = [0], []


class Room:
    """spacesheep's MCP: the Saves and comments a case put on the page."""
    events, threads, m = [], [], None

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


def commit(text, msg="doc"):
    (TOP / REL).parent.mkdir(parents=True, exist_ok=True)
    (TOP / REL).write_text(text)
    git("add", "-A")
    git("commit", "-q", "--allow-empty", "-m", msg)


def scene(text=DOC, drawn=None, push=True, name=None, lead="claude/x"):
    """A branch of its own whose page was drawn from DRAWN and which now holds TEXT; returns (branch, key)."""
    N[0] += 1
    branch = "%s/2026-12-24-%s" % (lead, name or "w%d" % N[0])
    git("checkout", "-q", "-B", branch, "main")
    commit(drawn or text)
    key = "widget@%s:%s" % (branch, REL)
    k.update_pin(key, lambda p: {"space": "sp-1", "url": "https://spacesheep.example/sp-1", "sha": git("rev-parse", "HEAD"),
                                 "branch": branch, "fmt": k.PAGE_FMT, "repo_path": str(TOP),
                                 "ss": {"b-title": {"quote": TITLE, "at": 0, "row": ""},
                                        "b-para": {"quote": PARA, "at": 4, "row": ""}}})
    if drawn:
        commit(text)
    if push:
        git("push", "-q", "-u", "origin", branch)
    Room.events, Room.threads = [], []
    return branch, key


def save(who="sam", **data):
    n = len(Room.events) + 1
    at = "2026-12-24T10:00:%02dZ" % n
    Room.events.append({"seq": n, "at": at, "name": k.SAVE_EVENT, "from": {"name": who},
                        "data": dict({"items": {}, "comments": [], "feedback": "", "savedAt": at}, **data)})


def ap(text, who="sam", **more):
    save(who, approve=True, seal=k.seal(text), **more)


def pull(key=None, write=True, **kw):
    """(what `out` got, what was printed, how many deploys the pull made). With KEY, the pass's road."""
    before, out, said = len(deploys()), {}, io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        try:
            k.sheep_pull(key or str(TOP / REL), write=write, plumb=bool(key), out=out, **kw)
        except k.Stop as e:
            out["stop"] = str(e)
    return out, said.getvalue(), len(deploys()) - before


def verdicts(out):
    return [v for v, _ in out.get("approves") or []]


def why_of(out):
    return (out.get("approves") or [("", "")])[0][1]


def held():
    return git("show", "HEAD:" + REL)


def stamped():
    return k.approval_of(held())


def shown(text):
    """Whether the last page deployed carries TEXT's seal."""
    return '"seal": "%s"' % k.seal(text) in (T / "bin" / "page.html").read_text()


def sub(a, b):
    assert a in DOC, a
    return DOC.replace(a, b, 1)


print("== the rule's rows, on the real pull")
note = {"text": "why?", "quote": PARA, "row": "", "at": 4}
begun, opened = sub("status: not started", "status: wip"), sub("Answer: A", "Answer:").replace("1 of 1", "0 of 1")
for name, new in (("a step's words changed", sub("it builds.", "it drops the table.")),
                  ("a paragraph changed", sub("One paragraph", "Another paragraph")),
                  ("an option reworded", sub("A — the file", "A — the queue")),
                  ("a recommendation changed", sub("Recommended: A", "Recommended: B")),
                  ("an answer changed", sub("Answer: A", "Answer: B")),
                  ("a note taken in", k.merge(DOC, {"items": {}, "comments": [note], "feedback": ""})[0]),
                  ("a banner added", sub("One paragraph", "> a banner\n\nOne paragraph")),
                  ("a step begun since the page", begun)):
    scene(new, drawn=DOC)
    ap(DOC)
    out, _, drew = pull()
    check((verdicts(out), "changed after this page was drawn" in why_of(out), stamped(), drew), (["refused"], True, None, 1),
          "%s: refused, and the page redrawn" % name)
for name, text, words in (
        ("a step begun", begun, "(Status: building)"), ("D1 open", opened, "D1 is open."),
        ("a component", sub("action plan: 0 of 2 steps done", "built by entry S2 (0 of 1 done)"), "part of a set"),
        ("superseded", sub("answered —", "superseded —"), "(Status: superseded)"),
        ("no Status line", "\n".join(l for l in DOC.split("\n") if not l.startswith("Status:")), "no Status line"),
        ("a scaffold blank", sub(PARA, PARA + "\n\n<fill: the rest>"), "a blank is still")):
    scene(text)
    ap(text)
    out, _, _ = pull()
    check((verdicts(out), words in why_of(out), stamped()), (["refused"], True, None), "the page current, %s: refused" % name)
plain_rel, REL = REL, k.COURSE_REL
scene(name="backlog")
ap(DOC)
out, _, _ = pull()
check((verdicts(out), "helm's backlog" in why_of(out), stamped()), (["refused"], True, None), "helm's backlog Course doc: refused")
REL = plain_rel

branch, key = scene()
ap(DOC)
out, _, drew = pull(write=False)
check((verdicts(out), stamped(), len(k.pins()[key]["saves"]), drew), (["approved"], None, 1, 0),
      "a preview writes nothing and keeps the Approve")
WOKE.clear()
out, _, drew = pull()
check((verdicts(out), stamped(), drew, WOKE), (["approved"], TODAY, 1, []),
      "the text the owner read stands: approved, the page redrawn, no run woken")
check([l for l in held().split("\n") if l not in DOC.split("\n")],
      ["Status: answered — 1 of 1 decision answered · action plan: 0 of 2 steps done · handed over 2026-12-24 · approved " + TODAY,
       "**Sam, %s (page):** approved" % TODAY], "two lines differ: the stamp and the owner's line")
check((git("rev-parse", "origin/" + branch), k.owners_commit(git("log", "-1", "--format=%B"))), (git("rev-parse", "HEAD"), True),
      "one commit, pushed, read as the owner's")
pin = k.pins()[key]
check((pin["saves"], pin["receipt"]["what"], pin["receipt"]["approved"], pin["receipt"]["refused"]),
      ([], "the approval of " + TODAY, TODAY, []), "the Save leaves the pin, and the receipt names the approval")
check(shown((TOP / REL).read_text()), True, "the page redrawn carries the new text's seal")
was = git("rev-parse", "HEAD")
Room.events = [dict(Room.events[0], seq=9, at="2026-12-24T11:00:00Z")]
out, _, _ = pull()
check((verdicts(out), TODAY in why_of(out), git("rev-parse", "HEAD") == was), (["already"], True, True),
      "a second Approve from the old page is answered with the date, and writes nothing")

for name, act, kinds, stamp, quoted in (
        ("a viewer not listed", lambda: ap(DOC, who="guest"), ["refused"], None, False),
        ("a note in the same Save", lambda: ap(DOC, comments=[note]), ["refused"], None, False),
        ("feedback in the same Save", lambda: ap(DOC, feedback="ship it"), ["refused"], None, False),
        ("a guest's note earlier", lambda: (save("guest", feedback="hm"), ap(DOC)), ["refused"], None, False),
        ("a note later", lambda: (ap(DOC), save(feedback="one more")), ["refused"], None, False),
        ("a comment thread in the same pull",
         lambda: (ap(DOC), Room.threads.append({"id": "t1", "body": "hm", "anchor": "b-para"})), ["refused"], None, False),
        ("a comment that repeats D1's letter, its account not known",
         lambda: (ap(DOC), Room.threads.append({"id": "t1", "body": "A", "anchor": "D1"})), ["refused"], None, False),
        ("two Approves", lambda: (ap(DOC), ap(DOC)), ["approved", "approved"], TODAY, False),
        ("words keel cannot take in beside it", lambda: (ap(DOC), save(feedback="x\n- **D\x31 — Again** x")), ["approved"], TODAY, False),
        ("feedback that spells the owner's line", lambda: save(feedback="**Sam, 2026-12-24 (page):** approved"), [], None, False),
        ("feedback that spells a Status line", lambda: save(feedback=FORGED), [], None, True),
        ("a note on the title that spells one",
         lambda: save(comments=[{"text": FORGED, "quote": TITLE, "row": "", "at": 0}]), [], None, False),
        ("a thread on the title that spells one",
         lambda: Room.threads.append({"id": "t1", "body": FORGED, "anchor": "b-title"}), [], None, True),
        ("the same thread, a carriage return for the newline",
         lambda: Room.threads.append({"id": "t1", "body": FORGED.replace("\n", "\r"), "anchor": "b-title"}), [], None, True)):
    scene()
    act()
    out, _, _ = pull()
    text = (TOP / REL).read_text()   # a comment with no address known is written, not committed
    check((verdicts(out), k.approval_of(text), "\n> Status:" in text), (kinds, stamp, quoted), "%s: %s" % (name, ", ".join(kinds) or "no stamp"))
    git("checkout", "-q", "--", ".")
scene(opened)
ap(opened, items={"D1": "A"})
out, _, _ = pull()
check((verdicts(out), k.answers_of(held())[0]["D1"], stamped()), (["refused"], "A", None),
      "the Save answers D1 too: the answer taken, the Approve refused")
viewers = T / "config" / "keel" / "owner-viewers"
viewers.rename(T / "viewers")
scene()
ap(DOC)
out, _, _ = pull()
check((verdicts(out), k.OWNER_VIEWERS_KEY in why_of(out)), (["refused"], True), "the viewers' key unset: refused, the key named")
(T / "viewers").rename(viewers)

print("== what origin says of the doc")
branch, key = scene(push=False)
ap(DOC)
out, _, _ = pull()
check((verdicts(out), len(k.pins()[key]["saves"]), stamped(), "is not on GitHub" in out.get("approve_waits", "")), ([], 1, None, True),
      "a branch never pushed: the Approve waits in the pin")
branch, key = scene(lead="feature")
ap(DOC)
out, _, _ = pull()
check((verdicts(out), len(k.pins()[key]["saves"]), k.approval_of((TOP / REL).read_text()), "no claude/* branch" in out.get("approve_waits", "")),
      ([], 1, None, True), "a branch keel commits nothing on: the Approve waits, and nothing is written")
branch, key = scene()
ap(DOC)
ORIGIN.rename(T / "away.git")
out, _, _ = pull()
(T / "away.git").rename(ORIGIN)
check((verdicts(out), len(k.pins()[key]["saves"]), stamped()), ([], 1, None), "a failed fetch judges nothing")
out, _, _ = pull(key)
check((verdicts(out), stamped()), (["approved"], TODAY), "…and the next pull takes it, on the pass's road")
for how in ("a tracking ref", "a prune"):
    for road in ("the session's", "the pass's"):
        branch, key = scene()
        git("update-ref", "-d", "refs/heads/" + branch, top=ORIGIN)
        if how == "a prune":
            git("fetch", "-q", "--prune", "origin")
        ap(DOC)
        was = git("rev-parse", "HEAD")
        out, _, drew = pull(key if road == "the pass's" else None)
        check((verdicts(out), git("rev-parse", "HEAD") == was, git("for-each-ref", "refs/heads/" + branch, top=ORIGIN), drew, k.pins()[key]["saves"]),
              (["dropped"], True, "", 0, []), "a branch origin let go, known by %s, on %s road: nothing written, pushed or redrawn" % (how, road))
for road in ("the session's", "the pass's"):
    for words in ("in the same Save", "in a second Save", "in a thread"):
        branch, key = scene()
        git("update-ref", "-d", "refs/heads/" + branch, top=ORIGIN)
        ap(DOC, **({"items": {"D1": "B"}} if words == "in the same Save" else {}))
        if words == "in a second Save":
            save(items={"D1": "B"})
        elif words == "in a thread":
            Room.threads.append({"id": "t1", "body": "Keep these words for the next pass."})
        was = git("rev-parse", "HEAD")
        out, _, drew = pull(key if road == "the pass's" else None)
        check(("absent from origin" in out.get("stop", ""), verdicts(out), git("rev-parse", "HEAD") == was,
               (TOP / REL).read_text() == DOC, git("for-each-ref", "refs/heads/" + branch, top=ORIGIN), drew,
               [sv["data"] for sv in k.pins()[key]["saves"]]),
              (True, [], True, True, "", 0, [ev["data"] for ev in Room.events]),
              "a deleted branch, an Approve and words %s, on %s road: the words retained, no write or receipt" % (words, road))
    branch, key = scene()
    ap(DOC)
    was, guard = git("rev-parse", "HEAD"), k.landed_answer_refusal
    k.landed_answer_refusal = lambda *a, **kw: ("the landing proof could not be read; saved words wait", False)
    try:
        out, _, drew = pull(key if road == "the pass's" else None)
    finally:
        k.landed_answer_refusal = guard
    check(("landing proof could not be read" in out.get("stop", ""), verdicts(out), stamped(),
           git("rev-parse", "HEAD") == was, git("rev-parse", branch, top=ORIGIN) == was,
           len(k.pins()[key]["saves"]), drew), (True, [], None, True, True, 1, 0),
          "an unread landing proof, an Approve on %s road: kept, no approval commit or receipt" % road)
base = git("rev-parse", "main")
for name, text, words in (("the same", DOC, "main already holds this doc"),
                          ("another", sub("One paragraph", "Another"), "Ask a session to read it, then to run")):
    branch, key = scene()
    git("checkout", "-q", "--detach", "main")
    commit(text)
    git("push", "-q", "origin", "HEAD:main")
    git("checkout", "-q", branch)
    ap(DOC)
    was = git("rev-parse", "HEAD")
    out, _, drew = pull()
    check((verdicts(out), words in why_of(out), "dispatch --ship " + REL in why_of(out), git("rev-parse", "HEAD") == was, drew),
          (["landed"], True, True, True, 0), "main holds the doc, its copy %s: nothing written or redrawn, the command named" % name)
    check(k.pins()[key]["receipt"]["refused"], [{"saved": Room.events[0]["at"], "why": why_of(out), "approve": True}],
          "…the whole sentence on the receipt")
    git("update-ref", "refs/heads/main", base, top=ORIGIN)

for state in ("landed", "deleted"):
    for road in ("the session's", "the pass's"):
        for intake in ("consumed comment", "new reply", "new thread", "mixed Save"):
            branch, key = scene()
            if state == "landed":
                git("checkout", "-q", "--detach", "main")
                commit(DOC)
                git("push", "-q", "origin", "HEAD:main")
                git("checkout", "-q", branch)
            else:
                git("update-ref", "-d", "refs/heads/" + branch, top=ORIGIN)
            Room.threads.append({"id": "old", "body": "Earlier feedback, already taken.", "created_at": "2026-12-24T09:00:00Z"})
            Room.threads.append({"id": "seen", "parent_id": "old", "body": "A reply taken too.", "created_at": "2026-12-24T09:30:00Z"})
            k.update_pin(key, lambda p: dict(p, taken=["old"], seen_replies={"old": ["seen"]}))
            ap(DOC)
            if intake == "new reply":
                Room.threads.append({"id": "late", "parent_id": "old", "body": "New words to keep.", "created_at": "2026-12-24T11:00:00Z"})
            elif intake == "new thread":
                Room.threads.append({"id": "fresh", "body": "New words to keep."})
            elif intake == "mixed Save":
                save(feedback="New words to keep.")
            was = git("rev-parse", "HEAD")
            out, _, drew = pull(key if road == "the pass's" else None)
            pin = k.pins()[key]
            check((verdicts(out), bool(out.get("stop")), git("rev-parse", "HEAD") == was,
                   (TOP / REL).read_text() == DOC, git("for-each-ref", "--format=%(objectname)", "refs/heads/" + branch, top=ORIGIN),
                   drew, [sv["data"] for sv in pin.get("saves") or []]),
                  (["landed" if state == "landed" else "dropped"] if intake == "consumed comment" else [],
                   intake != "consumed comment", True, True, was if state == "landed" else "", 0,
                   [] if intake == "consumed comment" else [ev["data"] for ev in Room.events]),
                  "%s branch, %s on %s road: only pending words hold the Approve receipt" % (state, intake, road))
            git("update-ref", "refs/heads/main", base, top=ORIGIN)

branch, key = scene()
git("checkout", "-q", "main")
k.update_pin("widget@main:" + REL, lambda p: dict(k.pins()[key], branch="main"))
commit(DOC)
git("push", "-q", "origin", "main")
ap(DOC)
out, _, drew = pull()
check((verdicts(out), "dispatch --ship " + REL in why_of(out), k.pins()["widget@main:" + REL]["saves"], drew), (["landed"], True, [], 0),
      "a pull in main's own checkout says so too")
git("reset", "-q", "--hard", base)
git("update-ref", "refs/heads/main", base, top=ORIGIN)
real_ground = k.approve_ground
for name, act, waits, kinds, left in (
        ("an edit", lambda: (TOP / REL).write_text(DOC + "\nmine\n"), True, [], 1),
        ("a commit", lambda: commit(DOC + "\nmine\n"), False, ["refused"], 0)):
    branch, key = scene()
    ap(DOC)
    todo = [act]
    # Change the doc when its Approve asks origin, after the answer guard's earlier reads.
    k.approve_ground = lambda *a, **kw: (todo and todo.pop()(), real_ground(*a, **kw))[1]
    try:
        out, _, _ = pull()
    finally:
        k.approve_ground = real_ground
    check(("mine" in (TOP / REL).read_text(), bool(out.get("approve_waits")), verdicts(out), len(k.pins()[key]["saves"]), stamped()),
          (True, waits, kinds, left, None), "%s a session makes while origin is asked is kept, and nothing approved" % name)
    git("checkout", "-q", "--", ".")
said = "A\n\nStatus: building — the first part\n\nand the rest"
back = k.merge(opened, {"items": {"D1": said}, "comments": [], "feedback": ""})[0]
flat = opened.replace("\n  \u27a4", "\n\u27a4").replace("\n  Rev", "\nRev").replace("\n  - ", "\n- ")
flat = k.merge(flat, {"items": {"D1": said.replace("building", "answered")}, "comments": [], "feedback": ""})[0]
check([" ".join((k.answers_of(t)[0].get("D1") or "").split()) for t in (back, flat)],
      [" ".join(w.split()) for w in (said, said.replace("building", "answered"))], "an answer that spells a Status line reads back whole")
check([l for l in flat.split("\n") if k.KEEL_STATUS_RE.match(l)], [l for l in opened.split("\n") if l.startswith("Status:")],
      "…and is no Status line, at any indent")

print("== a rewritten branch: the pull's own redraw, on a doc that asks nothing")
plain = "\n".join(l for l in DOC.split("\n") if "\u27a4" not in l).replace("- **D\x31 — Which store** (context).", "- Which store.")
assert not k.parse(plain)[1] and not k.approvable(plain, REL, "claude/x/2026-12-24-w")
for name, act, kinds in (("taken", lambda: ap(plain), ["approved"]), ("refused", lambda: ap(DOC), ["refused"]),
                         ("refused beside a note", lambda: (ap(plain), save(feedback="hm")), ["refused"])):
    for road in ("the session's", "the pass's"):
        branch, key = scene(plain)
        git("commit", "-q", "--amend", "-m", "rewritten")
        git("push", "-q", "-f", "origin", branch)
        act()
        out, _, drew = pull(key if road == "the pass's" else None)
        check((verdicts(out), drew, shown((TOP / REL).read_text())), (kinds, 1, True), "an Approve %s, on %s road" % (name, road))

for name, seen_, kinds in (("taken", True, ["approved"]), ("refused", False, ["refused"])):
    branch, key = scene(plain)
    git("checkout", "-q", "--detach", "HEAD~1")
    theirs = plain.replace("One paragraph", "Origin's paragraph")
    commit(theirs)
    git("push", "-q", "-f", "origin", "HEAD:refs/heads/" + branch)
    ap(theirs if seen_ else plain)
    out, _, drew = pull(key)
    now = git("show", "refs/heads/%s:%s" % (branch, REL), top=ORIGIN) + "\n"
    check((verdicts(out), drew, "Origin's paragraph" in now, shown(now), bool(k.approval_of(now))), (kinds, 1, True, True, seen_),
          "a branch diverged from origin, an Approve %s: the page is drawn from origin's tip" % name)

print("== the stamp is kept, and one row a verdict")
stamp_doc = k.approve_text(DOC, "2026-12-24")
scene(stamp_doc.replace("1 of 1 decision answered", "0 of 1 decision answered"))
subprocess.run([sys.executable, str(D.parent / "bin" / "keel"), "status", str(TOP / REL), "--stamp"], capture_output=True)
text = (TOP / REL).read_text()
check((k.approval_of(text), "1 of 1 decision" in text), ("2026-12-24", True), "keel status --stamp keeps the date")
git("checkout", "-q", "--", ".")
other = sub("lines: 400 · status: not started", "lines: 400 · status: done 2026-12-24").replace("0 of 2 steps", "1 of 2 steps")
check([k.approval_of(k.merge_plan_text(DOC, a, b) or "") for a, b in ((stamp_doc, other), (other, stamp_doc))], ["2026-12-24"] * 2,
      "a merge keeps it, from either side")
crew = k.approve_text(sub("handed over 2026-12-24", "handed over 2026-12-24 · crew: run since 2026-12-24"), "2026-12-24")
check(crew.split("\n")[2].endswith("· approved 2026-12-24 · crew: run since 2026-12-24"), True, "the crew part stays the line's last")
fence = k.approve_text(DOC + "\n```\nleft open\n", "2026-12-24").split("\n")
check(k.fenced(fence)[fence.index("**Sam, 2026-12-24 (page):** approved")], False,
      "a fence the feedback leaves open is closed before the owner's line")
rows = [r for r in k.lookout_rows() if r.get("event") == "approve"]
check(({r["action"] for r in rows}, all(r["doc"] and r["why"] and r["seal"] and "card" not in r for r in rows)),
      ({"approve approved", "approve already", "approve refused", "approve landed", "approve dropped"}, True),
      "each verdict is a row of the lookout's log")
scene()
ap(DOC)
lock = k.lookout_lock("a test's pass")
out, said, _ = pull()
lock.close()
check((verdicts(out), "not in the lookout's log" in said, stamped()), (["approved"], True, TODAY), "a pass that keeps its lock costs the row alone")

n = len([r for r in k.lookout_rows() if r.get("event") == "approve"])
scene()
ap(DOC)
Room.threads = [{"id": "t1", "body": "hm", "anchor": "b-para"}]
real_call = Room.call


def no_reply(self, name, args):
    if name == "add_comment":
        raise k.Stop("no reply today")
    return real_call(self, name, args)


Room.call = no_reply
out, _, _ = pull()
Room.call = real_call
check((out.get("stop"), len([r for r in k.lookout_rows() if r.get("event") == "approve"]) - n), ("no reply today", 1),
      "a reply that fails loses no verdict's row")
scene()
ap(DOC)
real_log, k.lookout_log = k.lookout_log, lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device"))
out, said, _ = pull()
k.lookout_log = real_log
check((out.get("stop"), stamped(), "No space left" in said), (None, TODAY, True), "a log that cannot be written costs the row alone")
branch, key = scene()
git("checkout", "-q", "--detach", "HEAD")
commit(DOC + "\nmore\n")
git("push", "-q", "origin", "HEAD:refs/heads/" + branch)
git("checkout", "-q", branch)
ap(DOC)
out, said, _ = pull()
check((bool(out.get("stop")), out.get("approves"), "recorded in the doc" in said, len(k.pins()[key].get("saves") or [])), (True, None, False, 1),
      "a pull that stopped says nothing of an approval")

print("== separate Saves, and the pages a pass redraws")
branch, key = scene()
ap(DOC)
save(feedback="one more")
out, _, _ = pull(key, separate_saves=True)
check((verdicts(out), [sv["seq"] for sv in k.pins()[key]["saves"]], stamped(), "one more" in held()), ([], [1], None, True),
      "a pull of separate Saves takes the words and leaves the Approve on the pin")
check(key in k.approve_pages(k.pins()), True, "a pin that holds an Approve is a page the pass reads")
branch, key = scene(plain)
commit(plain + "\nmore\n")
with contextlib.redirect_stdout(io.StringIO()):
    k.sheep_blob(key)
drawn = k.pins()[key].get("approve_drawn")
commit(plain.replace("Status: answered", "Status: superseded", 1) + "\nmore still\n")
git("push", "-q", "origin", branch)
before = len(deploys())
said = k.lookout_redeploy({}, k.pins(), False, only={key})
check((bool(drawn), len(deploys()) - before, k.pins()[key].get("approve_drawn")), (True, 1, drawn),
      "a page drawn with the button follows origin though its doc asks nothing, and a redraw without it keeps the time")
check("approve_drawn" in k.ADOPT_ALWAYS, True, "a pin that takes the page over takes the time too")
k.update_pin(key, lambda p: dict(p, approve_drawn=k.now_ts() - (k.LOOKOUT_DAYS + 1) * 86400))
check(key in k.approve_pages(k.pins()), False, "past LOOKOUT_DAYS it is read no more")

print("== the button (S3)")
SERVED = k.render_form(DOC, "widget.md", post="http://localhost:1/answers")[0]
check(('id="approve"' in SERVED, 'id="noapprove"' in SERVED), (False, False), "memo serve's page has no Approve, nor a line about it")


def draw():
    """(whether the page has the button, its sheet's reason or None, who starts the plan, whether this call deployed)."""
    before = len(deploys())
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        k.sheep(TOP / REL, plain=True)
    page = (T / "bin" / "page.html").read_text()
    memo = json.loads(re.search(r"window\.MEMO = (.*);</script>", page).group(1))
    why = re.search(r'id="noapprove"( hidden)?>No Approve here: (.*?)</p>', page)
    return ('id="approve"' in page, None if why.group(1) else html.unescape(why.group(2)), memo["approve"]["next"], len(deploys()) > before)


SHIP, HERE = "dispatch --ship " + REL, "Answer and save; Approve comes once the doc holds the answer."
NEXT = "Nothing starts by itself: once the doc is on main, ask a session to run %s." % SHIP
unplanned = DOC[:DOC.index("## Action plan")] + "## Open feedback\n"
for name, text, want in (("an answered plan", DOC, (True, None, NEXT, True)),
                         ("a doc that asks nothing", plain, (True, None, NEXT, True)),
                         ("a doc with no plan", unplanned, (True, None, "Nothing starts: it has no plan.", True)),
                         ("an open D-item", opened, (False, "D\x31 is open. " + HERE, NEXT, True)),
                         ("a plan under way", begun, (False, "the plan is under way or over (Status: building).", NEXT, True)),
                         ("an approval that stands", k.approve_text(DOC, TODAY), (False, "approved %s, recorded in the doc. %s" % (TODAY, NEXT), NEXT, True)),
                         ("no Status line", DOC.replace("Status: ", "State: ", 1), (False, "the doc has no Status line.", NEXT, True))):
    branch, key = scene(text)
    check((draw(), "approve_drawn" in k.pins()[key]), (want, want[0]), "%s: %s" % (name, "the button" if want[0] else "none, and the sheet says why"))
scene(DOC, lead="topic")
check(draw()[:2], (False, "%s is no claude/* branch, the only kind a doc is approved on." % git("branch", "--show-current")), "a branch that is no claude/* one: none")
git("update-ref", "refs/remotes/origin/main", git("rev-parse", "main"))
LANDED = "Nothing starts by itself: ask a session to run %s." % SHIP
for name, text, want, then in (
        ("the same", DOC, "main already holds this doc. Ask a session to run %s." % SHIP, LANDED),
        ("another", DOC + "\nmore\n", "main's copy of this doc differs from this page. Ask a session to read it, then to run %s." % SHIP, LANDED),
        ("under way", begun, "main already holds this doc, and its plan is under way or over.", ""),
        ("the same, with no plan", unplanned, "main already holds this doc.", "Nothing starts: it has no plan.")):
    scene(unplanned if "no plan" in name else DOC)
    at = git("rev-parse", "HEAD")
    git("checkout", "-q", "--detach", "main")
    commit(text)
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("checkout", "-q", "-")
    check((git("rev-parse", "HEAD") == at, draw()[:3]), (True, (False, want, then)), "main holds the doc, its copy %s: none" % name)
git("update-ref", "-d", "refs/remotes/origin/main")
scene(DOC)
check(draw()[:2], (False, "this host cannot tell whether main holds this doc."), "main unread: none")
ENV, real_git = [], k.git_bytes_text
k.git_bytes_text = lambda *a, **kw: ENV.append((kw["env"].get("GIT_NO_LAZY_FETCH"), kw["env"].get("GIT_ALLOW_PROTOCOL"), kw["timeout"]))
git("checkout", "-q", "-B", "held", "HEAD")
git("update-ref", "refs/remotes/origin/main", "HEAD")
check((k.approve_page(DOC, REL, "claude/x", TOP)["why"], ENV), ("this host cannot tell whether main holds this doc.", [("1", "", k._LOCAL_GIT_TIMEOUT)]),
      "main's copy whose blob a blobless clone lacks: unread at once, nothing fetched")
k.git_bytes_text = real_git
git("update-ref", "refs/remotes/origin/main", git("rev-parse", "main"))

branch, key = scene(DOC)
draw()
draw()   # the page's address, which its first deploy gave it
check(draw()[3], False, "a page still in its days is current")
past = k.now_ts() - k.APPROVE_DAYS * 86400 - 60
k.update_pin(key, lambda p: dict(p, approve_drawn=past))
down = T / "bin" / "down"
down.write_text("#!/bin/sh\nexit 1\n")
down.chmod(0o755)
real_cli, k.sheep_bin = k.sheep_bin, lambda: str(down)
with contextlib.redirect_stderr(io.StringIO()) as err:
    got = k.sheep(TOP / REL, plain=True)
check((got, "stands without its Approve button" in err.getvalue()), ((k.pins()[key]["url"], git("rev-parse", "HEAD"), False), True),
      "past them, a deploy that fails still hands over the page, which shows this commit")
k.sheep_bin = real_cli
check((draw()[3], k.pins()[key]["approve_drawn"] > past, draw()[3]), (True, True, False), "past them a deploy brings the button back, once")
commit(k.approve_text(DOC, TODAY))
draw()
check(json.loads(re.search(r"window\.MEMO = (.*);</script>", (T / "bin" / "page.html").read_text()).group(1))["approve"]["holds"], TODAY,
      "the page names the approval its own text holds")
k.update_pin(key, lambda p: dict(p, approve_drawn=past))
check(draw()[3], False, "an approved page past the days is not deployed again")
check(k.APPROVE_DAYS < k.LOOKOUT_DAYS, True, "the button goes before the lookout stops reading the page")

print("== the wait's words")


def wait():
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        rc = k.sheep_wait(str(TOP / REL), idle=3, poll=0, quiet=0)
    return rc, [l for l in said.getvalue().split("\n") if l.startswith(("next:", "keel sheep wait: an Approve", "keel sheep wait: 1 thread"))]


scene()
ap(DOC)
check(wait(), (0, ["next: the Approve: Approved %s, recorded in the doc. It is a record: start nothing for it" % TODAY]),
      "an Approve: recorded, start nothing")
scene(opened)
save(items={"D1": "A"})
rc, said = wait()
check((rc, len(said), "act on them the memo's way" in "".join(said)), (0, 1, True), "an answer: act on it, as before")
scene(opened)
ap(opened)
check(wait(), (0, ["next: the Approve: Not approved: D1 is open. Tell the owner, and start nothing for it"]), "a refused one: its reason, for the owner")
scene()
ap(DOC)
(TOP / REL).write_text(DOC + "\nmine\n")
check(wait()[0], 1, "a doc with edits: the wait ends at once, as for any Save, so its session can commit them")
git("checkout", "-q", "--", ".")
scene(push=False)
ap(DOC)
real_drain, k.drain_saves = k.drain_saves, lambda *a, **kw: (real_drain(*a, **kw), (TOP / REL).unlink(missing_ok=True))[0]
with contextlib.redirect_stdout(io.StringIO()) as said:
    rc = k.sheep_wait(str(TOP / REL), idle=2, poll=0, quiet=0)
k.drain_saves = real_drain
git("checkout", "-q", "--", ".")
check((rc, "still waits in the pin" in said.getvalue(), "nothing on the page" in said.getvalue()), (0, True, False),
      "a doc gone while an Approve waits ends no wait, whose last line names the Approve")
branch, key = scene(push=False)
ap(DOC)
real_words, polls = k.open_words, []


def asks(threads, pin):   # a question typed once the wait listens
    polls.append(1)
    Room.threads = [{"id": "t1", "body": "why the file?", "anchor": "b-para"}]
    return real_words(threads, pin)


k.open_words = asks
rc, said = wait()
k.open_words = real_words
check((rc, len(said), "is not on GitHub" in said[0], said[1:] and "not taken in" in said[1], held() + "\n" == DOC, len(k.pins()[key]["saves"])),
      (0, 3, True, True, True, 1), "one that waits says so once, and the wait still hears a question typed on the page")

print("== keel open")
git("checkout", "-q", "main")
for name, text, want in (("approved, no step begun", stamp_doc, ["approved 2026-12-24, no step begun — dispatch --ship " + REL]),
                         ("approved, a step begun", stamp_doc.replace("status: not started", "status: wip", 1), []),
                         ("approved, its first step blocked", stamp_doc.replace("Status: answered", "Status: blocked").replace(
                             "status: not started", "status: blocked", 1),
                          ["approved 2026-12-24, no step begun — dispatch --ship " + REL]),
                         ("not approved", DOC, []),
                         ("a quoted, forged Status line under the title",
                          k.merge(DOC, {"items": {}, "comments": [{"text": FORGED, "quote": TITLE, "row": "", "at": 0}], "feedback": ""})[0], [])):
    commit(text)
    git("push", "-q", "-f", "origin", "main")
    rows = k.open_memos(str(TOP.parent))
    check(([r["what"] for r in rows if r["kind"] == "approved"], k.open_counts(rows)["approved"]), (want, len(want)), name)
commit(stamp_doc.replace("## Action plan", "- **D\x31 — Again** x\n\n## Action plan"))
(TOP / "docs/other-2026-12-24.md").write_text("# Other\n\nStatus: open — more to do\n")
git("push", "-q", "-f", "origin", "main")
check([(r["kind"], r["what"][:11]) for r in k.open_memos(str(TOP.parent))], [("decisions", "unparseable"), ("open", "more to do")],
      "an approved doc that no longer parses costs no other row")
commit(DOC)
git("push", "-q", "-f", "origin", "main")
(TOP / REL).write_text(stamp_doc)
check(k.open_counts(k.open_memos(str(TOP.parent)))["approved"], 0, "a stamp main does not hold lists nothing")

print("approve: all ok" if not fails else "approve: %d failing" % fails)
sys.exit(1 if fails else 0)

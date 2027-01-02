#!/usr/bin/env python3
"""ship-other-project-redo S5's cases: the pair of branches of a step built in another project, left half made by a run cut
short, a cancel or a park, or with its build lost, as the next ship puts it right or says what does (the design's states.md).
test_ship.sh builds the scratch HOME and its queue home, then runs this beside ship_foreign_plan.py:

    ship_foreign_repair.py BIN SCRATCH SHIPREPO

On ship_foreign_fixture.py's clones and stand-in dispatch. Prints one line a case."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from ship_foreign_fixture import (BIN, DESK, F, MINE, ORIGINS, PICKUP, R, SCRATCH, STANDIN, branch, case, course, drop, entry, f, git, listed,
                                  over, q, queue, refs, rows, ship, state)

ROW = {"id": "S1", "what": "part 1", "tier": "worker", "waits": []}
FAR = F.name + ":"


def head(rel):
    return {"repo": str(R), "doc": rel, "main": "main", "slug": "x"}


def pair(slug, lines=400, **row):
    """(doc, branch) of a one-step doc built in F, its build and its return on their origins alone: neither clone holds a copy."""
    rel, name = course(slug, (F.name, "—", lines)), DESK + slug + "-s1"
    for at, brief in ((F, f.build_brief(head(rel), dict(ROW, **row))), (R, f.return_brief(head(rel), ROW, F.name, name))):
        branch(at, name, brief, "Seed: x\n\n> a step\n\nSeeded-By: desk")   # a seed to `pickup archive` too
    return rel, name


def names(repo, slug):
    return [x.split("refs/heads/")[1] for x in refs(repo).splitlines() if slug + "-s1" in x]


print("  a run cut after each of its four writes: held with no person behind the next, put right by one")
for n, (slug, refuse, held, puts) in enumerate((
        ("cutone", "seed " + R.name, "its build %s%scutone-s1 has no queue entry: run --ship attended to put it again" % (FAR, MINE), 2),
        ("cuttwo", "put " + F.name, "no queue entry: run `dispatch --ship docs/cuttwo-2026-12-05.md` attended to put it again", 2),
        ("cutthree", "put " + R.name, "no queue entry: run `dispatch --ship docs/cutthree-2026-12-05.md` attended to put it again", 1),
        ("cutfour", "", "", 0)), 1):
    queue()
    rel, name = course(slug, (F.name, "—", 400)), MINE + slug + "-s1"
    ship(rel, refuse=refuse)
    left = listed()
    case("after the %s write: unattended" % ("first", "second", "third", "fourth")[n - 1], (state(rel, alone=True), ship(rel, alone=True)[2]), (
        ("held", held) if held else ("queued", ""), []))
    rc, out, dry = ship(rel, "--dry-run")
    case("  the dry run shows what is put, and puts nothing", (rc, dry, listed() == left, [x.strip() for x in out.splitlines() if "waits on: " in x]), (
        0, [], True, ["waits on: its build %s%s (%s)" % (FAR, name, "queue" if n < 3 else "moving")] + ["the build waits on: —"] * (n < 3)))
    rc, out, made = ship(rel)
    case("  attended: what is missing is put, the build first", (rc, made), (0, ["%s %s" % (F.name, name), "%s %s %s%s" % (R.name, name, FAR, name)][2 - puts:]))
    case("  no second pair, and the run after it finds nothing to do", (names(F, slug), names(R, slug), ship(rel)[2]), ([name], [name], []))
queue()
rel, name = course("nogate", (F.name, "—", 400)), DESK + "nogate-s1"
branch(F, name, f.build_brief(head(rel), ROW))
case("a build seed whose return the gate refuses: held by the dry run too", (
    "S1   held       part 1\n         (pickup: no)" in ship(rel, "--dry-run", refuse="gate " + R.name)[1], ship(rel, refuse="gate " + R.name)[2]), (True, []))

print("  the build of a queued return: put again alone, its entry gone")
rel, name = pair("alone")
case("no copy of the build in this clone", git(F, "branch", "--list", name), "")
for how, gone in (("a cancelled entry", {"state": "ended", "job_id": "j", "outcome": "cancelled"}), ("a plain one the cap ended", {"state": "ended"})):
    kept = entry(R, name, note="kept")
    queue(kept, entry(F, name, **gone))
    case("%s: unattended" % how, state(rel, alone=True)[1], "its build %s%s has no queue entry: run --ship attended to put it again" % (FAR, name))
    rc, out, puts = ship(rel)
    case("  attended: the build alone, the return's entry as it was", (rc, puts, listed()[0] == kept, "is queued" in out.splitlines()[-1]), (
        0, ["%s %s" % (F.name, name)], True, True))
    case("  and nothing the next time", (ship(rel)[2], state(rel)), ([], ("queued", "")))
git(F, "branch", "-q", "--no-track", name, "origin/" + name)   # as a fire copies a seed; origin closes the branch once it lands
git(F, "push", "-q", "origin", ":" + name)
os.environ["LANDED_PRS"] = str(SCRATCH / "repair-prs.json")
Path(os.environ["LANDED_PRS"]).write_text("not json")
queue(entry(R, name))
TELL = "this host cannot tell whether its build %s%s, not on its origin now, landed" % (FAR, name)
case("a bare copy here of a branch origin lacks, GitHub not answering: not put, it may have landed", (state(rel), ship(rel)[2]), (("queued", TELL), []))
Path(os.environ["LANDED_PRS"]).write_text("{}")
for kept in (F / ".git/claude").glob("after-landed.json"):
    kept.unlink()
case("  once GitHub names no pull request of it: pushed and put", (ship(rel)[2], names(F, "alone")), (["%s %s" % (F.name, name)], [name]))
del os.environ["LANDED_PRS"]
queue(entry(R, name))
rc, out, puts = ship(rel, refuse="put " + F.name)
case("  a put that is refused holds the step, the return's entry left", (rc, "S1 build: dispatch %s refused" % name in out, len(listed())), (1, True, 1))
at = SCRATCH / "repair-work"
git(R, "worktree", "add", "-q", "--detach", at, "refs/remotes/origin/" + name)
git(at, "commit", "-q", "--allow-empty", "-m", "the work")
git(at, "push", "-q", "origin", "HEAD:refs/heads/" + name)
queue()
case("under a live return nothing is put", (state(rel), ship(rel)[2]), (("live", ""), []))
rel, name = pair("stopped")
doc = R / rel
doc.write_text(doc.read_text().replace("status: not started", "status: blocked on a part"))
git(R, "commit", "-qam", "blocked")
git(R, "push", "-q", "origin", "HEAD:refs/heads/main")
queue(entry(R, name))
case("a blocked step's build stays off the queue, attended or not", (state(rel), state(rel, alone=True), ship(rel)[2]), (
    *[("held", "S1 is blocked: unblock it in the doc, then run `dispatch --ship %s` again" % rel)] * 2, []))

print("  what a build put again waits on, and the place it is put from")
queue()
rel = course("renamed", (R.name, "—", 400), (F.name, "S1", 400))
ship(rel, refuse="put " + F.name)
old, new, name = MINE + "renamed-s1", DESK + "renamed-s1", MINE + "renamed-s2"
drop(R, old)
branch(R, new, q.brief_text(dict(head(rel), slug="renamed"), dict(ROW, id="S1")))
queue(entry(R, new))
rc, out, puts = ship(rel)
case("its predecessor seeded anew under another name: the put and the brief's After: line name that one", (rc, puts, [
    x for x in q.briefs_at(F, "refs/remotes/origin/" + name, "renamed-s2")[-1].splitlines() if x.startswith("After:")]), (
        0, ["%s %s %s:%s" % (F.name, name, R.name, new), "%s %s %s%s" % (R.name, name, FAR, name)], ["After: %s:%s" % (R.name, new)]))
queue()
hook = ORIGINS / (F.name + ".git") / "hooks" / "pre-receive"
hook.write_text("#!/bin/sh\nexit 1\n")
hook.chmod(0o755)
rel, name = course("unsent", (F.name, "—", 400)), MINE + "unsent-s1"
rc, out, puts = ship(rel)
case("a build whose push failed: nothing is put", (rc, puts, names(F, "unsent")), (1, [], []))
hook.unlink()
rc, out, puts = ship(rel)
case("  pushed first by the next run, then put", (rc, "S1 build pushed %s (it was on this machine only)" % name in out, len(puts), names(F, "unsent")), (
    0, True, 2, [name]))

rel, name = course("byhand", (F.name, "—", 400)), DESK + "byhand-s1"
own = "claude/desk/2026-12-01-foundation"
branch(F, name, f.build_brief(head(rel), ROW) + "After: %s, %s:claude/desk/2026-12-01-old\n" % (own, R.name))
queue()
rc, out, puts = ship(rel)
case("a build made by hand keeps its author's own wait, and loses one of the doc's repo the plan does not name", (rc, len(puts), [
    x for x in q.briefs_at(F, "refs/remotes/origin/" + name, "byhand-s1")[-1].splitlines() if x.startswith("After:")]), (0, 2, ["After: " + own]))

print("  a build put again is held as one to be seeded is: its size and its note (R10, R18)")
queue()
rel, name = pair("broad", 1250)
queue(entry(R, name))
case("outside the step-size rule, under a queued return", (state(rel)[0], state(rel)[1].endswith(": pass --size-why TEXT to ship it anyway"), ship(rel)[2]), (
    "held", True, []))
rc, out, puts = ship(rel, "--size-why", "one slice")
case("  let through by a reason, which its entry keeps", (rc, puts, q.sized_keys(listed()[-1]["size_why"], rel)), (0, ["%s %s" % (F.name, name)], {"S1=1250"}))
queue()
rel, name = course("huge", (F.name, "—", 400), extra="x" * f.NOTE_MAX + "\n"), DESK + "huge-s1"
branch(F, name, f.build_brief(head(rel), ROW))
case("its note past what a prompt can hold", (state(rel)[0], "past the 65536 a run's prompt can take" in state(rel)[1]), ("held", True))

print("  a parked entry keeps its row, which names the park and the put that clears it")
rel, name = pair("parks")
WHY = "refused for now, S1's doc did not read here (x)"
build, back = (entry(at, name, "parked", job_id="j", park={"code": "ship-source", "reason": WHY}) for at in (F, R))


def said(what, at):
    return "%s is parked (%s): once that is settled, `dispatch %s --repo %s --person` puts it again" % (what, WHY, name, at)


for how, entries, want in (("the build's", (build, entry(R, name)), said("its build", F)), ("the return's", (entry(F, name), back), said("its return", R)),
                           ("both", (build, back), said("its build", F) + "; " + said("its return", R))):
    queue(*entries)
    case("%s, attended or not" % how, [state(rel), state(rel, alone=True)], [("queued", want)] * 2)
case("  the printed plan says so, and nothing is put", (said("its build", F) in ship(rel, "--dry-run")[1], ship(rel)[2]), (True, []))
queue(dict(build, shown_built=True), entry(R, name))
case("  built work waits for its landing: no put is named", state(rel)[1], "its build is parked (%s)" % WHY)
for how, park, history, want in (
        ("a question to the owner", "open for the owner: docs/x.md D1", [], ": the answer starts it again"),
        ("a question in its docs", "its relayed or waiting question has no settled answer: docs/x.md D3", [{"outcome": "asked"}], ": the answer starts it again"),
        ("built, its last words a free question no answer wakes", "its last reply stops for the owner: shall I drop it?", [{"outcome": "built"}], ": once that is settled, `dispatch %s --repo %s --person` puts it again" % (name, F))):
    queue(dict(build, park={"code": "ask", "wake": "answer", "why": park}, history=history), entry(R, name))
    case("  %s" % how, state(rel)[1], "its build is parked (%s)%s" % (park, want))
asked = dict(build, state="relayed", park=None)
for how, entries, what in (("build", (asked, entry(R, name)), "its build"), ("return", (entry(F, name), dict(asked, repo=str(R))), "its return")):
    queue(*entries)
    case("  a %s that relayed its question" % how, state(rel), ("queued", what + " is parked (its run relayed a question): the answer starts it again"))
queue(dict(build, park=None), entry(R, name))
case("  a park with no words", state(rel)[1].startswith("its build is parked (no reason kept)"), True)
rel, name = course("parkwait", (F.name, "D2", 400), extra="\n## Decisions\n\n### D2 · A choice\n\n- A — one\n- B — two\n\n➤ Answer:\n"), DESK + "parkwait-s1"
for at, brief in ((F, f.build_brief(head(rel), ROW)), (R, f.return_brief(head(rel), ROW, F.name, name))):
    branch(at, name, brief)
queue(entry(F, name), entry(R, name))
waits = state(rel)[1]
queue(entry(F, name, "parked", job_id="j", park={"reason": WHY}), entry(R, name))
case("  beside what else holds the step back", (waits, state(rel)[1]), ("waits on D2, not answered", "%s; %s" % (said("its build", F), waits)))

print("  a lost build: the line its hold carries puts it back, under its own name")
tools = SCRATCH / "repair-bin"
tools.mkdir()
(tools / "dispatch").write_text("""#!%s
import os, sys
a = sys.argv[1:]
if a[0] == "--ship":
    os.execv(sys.executable, [sys.executable, %r, "queue", a[1], *a[2:], "--dispatch", %r, "--pickup", %r])
os.execv(%r, ["dispatch", *a])
""" % (sys.executable, str(BIN / "shipqueue.py"), str(STANDIN), str(PICKUP), str(STANDIN)))
(tools / "pickup").write_text("#!/bin/sh\nexec '%s' \"$@\"\n" % (BIN / "pickup"))
for tool in tools.iterdir():
    tool.chmod(0o755)


def pasted(line):
    """The run of LINE, a row's own words, in a shell that finds the stand-in dispatch and the real pickup."""
    return subprocess.run(["sh", "-c", line], capture_output=True, text=True, stdin=subprocess.DEVNULL, env=dict(os.environ, PATH="%s:%s" % (tools, os.environ["PATH"])))


os.environ["LANDED_PRS"] = str(SCRATCH / "repair-prs.json")   # GitHub's answer: no pull request of any branch
Path(os.environ["LANDED_PRS"]).write_text("{}")
for slug, what, waiting in (("lostarchive", "archived, its return queued", "R"), ("lostseed", "a copy left here, its return on no queue", ""),
                            ("losttree", "a worktree standing on its copy", "R"), ("lostentry", "its entry still on the queue", "FR"), ("lostparked", "its entry parked by the queue's sweep", "FR"),
                            ("lostwork", "work of its own on it", "R"), ("lostwide", "let through by a reason its return's entry keeps", "R")):
    rel, name = pair(slug, 1250 if slug == "lostwide" else 400)
    if slug == "lostwork":
        at = SCRATCH / "repair-lost"
        git(F, "fetch", "-q", "origin")
        git(F, "worktree", "add", "-q", "--detach", at, "refs/remotes/origin/" + name)
        git(at, "commit", "-q", "--allow-empty", "-m", "the work")
        git(at, "push", "-q", "origin", "HEAD:refs/heads/" + name)
        git(F, "worktree", "remove", "--force", at)
    git(F, "fetch", "-q", "origin")   # `gone` is said of a branch this clone holds a trace of alone: its archive, or a copy
    tip = git(F, "rev-parse", "origin/" + name).strip()
    if slug == "lostseed":
        git(F, "branch", "-q", "--track", name, "origin/" + name)
    elif slug == "losttree":
        git(F, "worktree", "add", "-q", "--track", "-b", name, SCRATCH / "repair-stood", "origin/" + name)
    else:
        git(F, "update-ref", "refs/archive/origin/" + name, tip)
    git(F, "push", "-q", "origin", ":" + name)
    more = {"size_why": q.sized_stamp("one slice", {"S1=1250"}, rel)} if slug == "lostwide" else {}
    before = [entry({"F": F, "R": R}[x], name, **more) for x in waiting]
    if slug == "lostparked":
        queue(dict(before[0], state="parked", job_id="j", park={"code": "branch-gone", "reason": "its branch is gone"}), before[1])
        case("a parked build this host cannot tell of: its park is named too", state(rel, verdict="unknown"), ("queued", "this host cannot tell whether its build %s%s, not on its "
             "origin now, landed; its build is parked (its branch is gone): once that is settled, `dispatch %s --repo %s --person` puts it again" % (FAR, name, name, F)))
    else:
        queue(*before)
    got, why = state(rel)
    PUT = "`dispatch %s --repo %s" % (name, F)
    case("%s: the put is said beside the line, never in it" % what, why.split("`; ")[-1] if "`; " in why else "", {
        "lostparked": "its build is parked (its branch is gone): once that is settled, %s --person` puts it again" % PUT,
        "lostwork": "a ship puts no branch with work of its own: %s` does, once nothing else holds the step" % PUT}.get(slug, ""))
    line = re.search(r"; to put it back, a person runs: `([^`]+)`", why)
    case("%s: held, with one line" % what, (got, why.startswith("its build %s%s is gone from its origin and never landed; " % (FAR, name)), bool(line)), (
        "held", True, True))
    ran = pasted(line.group(1) if line else "exit 9")
    if slug in ("lostparked", "lostwork"):
        case("  the line puts nothing itself", sorted(e["state"] for e in listed()), ["parked", "queued"] if slug == "lostparked" else ["queued"])
        pasted("dispatch %s --repo %s --person" % (name, F))
    case("  run as it stands: the same branch and tip, each of the two on the queue once, no entry touched but a parked one", (
        ran.returncode, names(F, slug), names(R, slug), git(F, "ls-remote", "origin", "refs/heads/" + name)[:40] == tip,
        [dict(e, job_id=None, park=None) if slug == "lostparked" else e for e in listed()[:len(before)]] == [
            dict(e, job_id=None, park=None) if slug == "lostparked" else e for e in before], sorted(
            (Path(e["repo"]).name, e["branch"]) for e in listed()), state(rel)), (
                0, [name], [name], True, True, [(F.name, name), (R.name, name)], ("queued", "")))
    if ran.returncode:
        print(ran.stdout + ran.stderr)
for slug, message, want in (("lostblocked", "the work", "; S1 is blocked: unblock it in the doc, then run `dispatch --ship %s` again"),
                            ("lostbrief", "", None), ("lostretired", "", None), ("lostlocal", "", None), ("lostkept", "", None)):
    rel, name = pair(slug)
    if message:
        doc = R / rel
        git(R, "pull", "-q", "origin", "main")
        doc.write_text(doc.read_text().replace("status: not started", "status: blocked on a part"))
        git(R, "commit", "-qam", "blocked")
        git(R, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(F, "fetch", "-q", "origin")
    git(F, "update-ref", "refs/archive/origin/" + name, "origin/main" if not message else "origin/" + name)
    git(F, "push", "-q", "origin", ":" + name)
    if slug == "lostretired":   # its review loop ended: the saved brief stays for the review alone, restored at no fire
        blob = git(F, "hash-object", "-w", "--stdin", input=json.dumps({"branch": name, "carried": [["docs/handoff/2026-12-04-%s-s1.md" % slug, "Tier: worker\n"]]})).strip()
        tree = git(F, "mktree", input="100644 blob %s\tcarried.json\n" % blob).strip()
        git(F, "update-ref", "refs/build-intent/" + name, git(F, "commit-tree", tree, "-m", "x").strip())
        case("its retired intent's brief reads", len(q._intent_briefs(F, name, slug + "-s1")), 1)
    if slug in ("lostlocal", "lostkept"):   # a live one, on this clone alone or on origin, where a fire looks
        kept = {"receipt": {"branch": name, "brief_path": "docs/handoff/2026-12-04-%s-s1.md" % slug, "intent": "Tier: worker\n"}, "bundle": ""}
        tree = git(F, "mktree", input="100644 blob %s\tintent.json\n" % git(F, "hash-object", "-w", "--stdin", input=json.dumps(kept)).strip()).strip()
        git(F, "update-ref", "refs/build-intent/" + name, git(F, "commit-tree", tree, "-m", "x").strip())
        case("its live intent's brief reads", len(q._intent_briefs(F, name, slug + "-s1")), 1)
    queue(entry(R, name))
    if slug == "lostkept":
        git(F, "push", "-q", "origin", "refs/build-intent/" + name)
        case("a brief a fire restores from origin's intent: one line", "; to put it back, a person runs: `git " in state(rel)[1], True)
        continue
    at = "--repo %s" % F
    want = want % rel if want else (
        "; no brief a run could start on is left of it: to put it back, a person runs `git -C %s push origin refs/archive/origin/%s:refs/heads/%s`, "
        "writes one with the line `Ship: %s:%s S1` (`pickup brief %s --text - %s < FILE`), then runs `dispatch --ship %s --repo %s`; a ship puts no branch with work of its own: `dispatch %s %s` does, "
        "once nothing else holds the step" % (F, name, name, R.name, rel, name, at, rel, R, name, at))
    case("%s: held, with no line that puts it at once" % ("a blocked step" if message else "no brief left of it"), state(rel), (
        "held", "its build %s%s is gone from its origin and never landed%s" % (FAR, name, want)))
    if slug == "lostbrief":   # its return on no queue either
        queue()
        new = SCRATCH / "repair-brief.md"
        new.write_text(f.build_brief(head(rel), ROW))
        ran = [pasted(x.replace("FILE", str(new))) for x in re.findall("`([^`]+)`", want)[:4] if not x.startswith("Ship: ")]
        case("  its steps run as they stand: the brief written is the file's, and the ship puts both", ([x.returncode for x in ran], f.build_brief(
            head(rel), ROW).strip() in "".join(q.briefs_at(F, "refs/remotes/origin/" + name, slug + "-s1")), [Path(e["repo"]).name for e in listed()]), (
                [0, 0, 0], True, [F.name, R.name]))
        for x in ran:
            print(x.stderr if x.returncode else "", end="")
for slug, what, waits, more, last in (
        ("lostasked", "parked on a question", "—", {"park": {"code": "ask", "wake": "answer", "why": "open for the owner: docs/x.md D1"}},
         "its build is parked (open for the owner: docs/x.md D1): the answer starts it again"),
        ("lostlanding", "a parked landing", "—", {"kind": "finish", "park": {"code": "branch-gone", "why": "its branch is gone"}},
         "its build is parked (its branch is gone): with its branch back on origin, a person's /finish of it lands it"),
        ("lostheld", "held for a decision too", "D2", None, "waits on D2, not answered")):
    rel, name = course(slug, (F.name, waits, 400), extra="\n## Decisions\n\n### D2 · A choice\n\n- A — one\n- B — two\n\n➤ Answer:\n"), DESK + slug + "-s1"
    # a landing's brief is off its tip by then; the decision's step has work, which the line may not put
    branch(F, name, None if slug == "lostlanding" else f.build_brief(head(rel), ROW), "the work", {slug + ".txt": "work\n"})
    branch(R, name, f.return_brief(head(rel), ROW, F.name, name))
    git(F, "fetch", "-q", "origin")
    git(F, "update-ref", "refs/archive/origin/" + name, "origin/" + name)
    git(F, "push", "-q", "origin", ":" + name)
    queue(*([entry(F, name, "parked", job_id="j", **more)] if more else []), entry(R, name))
    left, (got, why) = listed(), state(rel)
    case("%s: the line, and what else holds it" % what, (got, why.endswith("; " + last), "--person" in why, "writes one" in why), ("held", True, False, False))
    ran = pasted(re.search("a person runs: `([^`]+)`", why).group(1))
    case("  the line puts nothing over it", (ran.returncode, listed() == left, last in state(rel)[1]), (0, True, True))
rel, name = course("lostname", (F.name, "—", 400)), DESK + "another-name"
branch(F, name, f.build_brief(head(rel), ROW))
branch(R, DESK + "lostname-s1", f.return_brief(head(rel), ROW, F.name, name))
git(F, "fetch", "-q", "origin")
git(F, "update-ref", "refs/archive/origin/" + name, "origin/" + name)
git(F, "push", "-q", "origin", ":" + name)
queue(entry(R, DESK + "lostname-s1"))
case("a build of another topic than its step's: its own brief is read", "; to put it back, a person runs: `git " in state(rel)[1], True)
del os.environ["LANDED_PRS"]

print("  the plan says where a build runs at another tier than the doc's (R15)")
for slug, tier, want in (("tiersame", "worker", None), ("tierup", "sr-worker", "sr-worker"), ("tiernone", "", "none")):
    rel, name = pair(slug, tier=tier)
    queue(entry(F, name), entry(R, name))
    row, out = rows(rel)["S1"], ship(rel, "--dry-run")[1]
    case("a build's brief at %r" % tier, (row.get("build_tier"), "\n         its build's brief says `Tier: %s`, the doc `worker`" % want in out, row["state"]), (
        want, bool(want), "queued"))
rel, name = course("tiername", (F.name, "—", 400)), DESK + "tier-of-another"
branch(F, name, f.build_brief(head(rel), dict(ROW, tier="sr-worker")))
branch(R, DESK + "tiername-s1", f.return_brief(head(rel), ROW, F.name, name))
queue(entry(F, name), entry(R, DESK + "tiername-s1"))
case("a build of another topic than its step's: its own brief's", rows(rel)["S1"].get("build_tier"), "sr-worker")
for now, older, want in (("worker", "sr-worker", None), ("sr-worker", "worker", "sr-worker")):
    # origin's tip has no brief; the copy here is the seed
    with patch.object(q, "briefs_at", lambda repo, ref, topic: ["Tier: worker\n"] if "/heads/" in ref else []), patch.object(q, "_intent_briefs", lambda *a: ["Tier: %s\n" % x for x in (now, older)]):
        row = {"id": "S1", "topic": "x", "tier": "worker", "branch": name, "status": "not started"}
        q.far_words(R, rel, row, (F, "moving", name), [], "queued", "queued", "")
    case("  in its landing, its saved brief at %r, an older one at %r" % (now, older), row.get("build_tier"), want)
rel, name = pair("tierlocal")
git(F, "fetch", "-q", "origin")
git(F, "worktree", "add", "-q", "-b", name, SCRATCH / "repair-tier", "origin/" + name)
brief = SCRATCH / "repair-tier" / "docs/handoff/2026-12-04-tierlocal-s1.md"
brief.write_text(brief.read_text().replace("Tier: worker", "Tier: sr-worker"))
git(SCRATCH / "repair-tier", "commit", "-qam", "Brief: x")
queue(entry(R, name))
case("  a newer brief on this machine only, which the ship pushes first", (rows(rel)["S1"].get("build_tier"), rows(rel)["S1"]["build_state"]), ("sr-worker", "seed"))
over("foreign repair")

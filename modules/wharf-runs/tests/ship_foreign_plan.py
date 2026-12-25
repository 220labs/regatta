#!/usr/bin/env python3
"""ship-other-project-redo S4's cases: a ship that seeds and queues a step built in another project, as two branches, the
build in that project's clone and the return in the doc's, and each state a later ship meets them in (the design's
states.md). test_ship.sh builds the scratch HOME and its queue home, then runs this:

    ship_foreign_plan.py BIN SCRATCH SHIPREPO

Three clones of its own under the scratch projects folder; the real shipqueue.py and `pickup seed`, a stand-in dispatch that
keeps a queue in a file and may refuse a put, and once the real dispatch. Prints one line a case."""
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

BIN, SCRATCH, SHIPREPO = (Path(a).resolve() for a in sys.argv[1:4])
sys.path.insert(0, str(BIN))
import shipforeign as f  # noqa: E402
import shipqueue as q  # noqa: E402

PROJECTS, ORIGINS, STANDIN, PICKUP = SHIPREPO.parent, SCRATCH / "plan-origins", SCRATCH / "plan-dispatch", SCRATCH / "plan-pickup"
QUEUE, PUTS, NOT = SCRATCH / "plan-queue.json", SCRATCH / "plan-puts", SCRATCH / "plan-refused"
MINE = "claude/laptop/%s-" % datetime.date.today().isoformat()
DESK = "claude/desk/2026-12-04-"
LINE = "- **S%d — part %d** — a part · session `worker` | project `%s` | — · after: %s · lines: %s · status: not started\n"
fails = 0


def case(name, got, want):
    global fails
    if got == want:
        print("  ok   " + name)
        return
    fails += 1
    print("  FAIL %s:\n         got  %r\n         want %r" % (name, got, want))


def git(repo, *args, **kw):
    return subprocess.run(["git", "-C", str(repo), *map(str, args)], check=True, capture_output=True, text=True, **kw).stdout


def write(at, files, message, to):
    for path, text in files.items():
        (at / path).parent.mkdir(parents=True, exist_ok=True)
        (at / path).write_text(text, encoding="utf-8")
    git(at, "add", "-A")
    git(at, "commit", "-q", "--allow-empty", "-m", message)
    git(at, "push", "-q", "origin", "HEAD:refs/heads/" + to)


def clone(name):
    at, origin = PROJECTS / name, ORIGINS / (name + ".git")
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(at)], check=True, capture_output=True)
    write(at, {".claude/workflow.json": '{"checkpoint": true, "main": "main"}', "AGENTS.md": "# Test repository\n"}, "init", "main")
    return at


def course(slug, *steps, extra="", carry=()):
    """The path of a new Course doc on R's origin/main: a step for each (project, after, lines)."""
    rel = "docs/%s-2026-12-05.md" % slug
    write(R, dict({rel: "# %s (design, 2026-12-05)\n\n## Action plan\n\n" % slug.capitalize() + "".join(
        LINE % (n, n, *step) for n, step in enumerate(steps, 1)) + extra}, **dict(carry)), "the doc " + slug, "main")
    return rel


def branch(repo, name, brief=None, message="Seed: x", files=None):
    """Branch NAME of REPO's origin alone, at main, with its topic's BRIEF and FILES in one commit."""
    at = SCRATCH / "plan-branch"
    git(repo, "worktree", "add", "-q", "--detach", at, "origin/main")
    topic = name.rsplit("/", 1)[-1][11:]
    write(at, dict(files or {}, **({"docs/handoff/2026-12-04-%s.md" % topic: brief} if brief else {})), message, name)
    git(repo, "worktree", "remove", "--force", at)
    return name


def drop(repo, name):
    git(repo, "push", "-q", "origin", ":" + name)
    subprocess.run(["git", "-C", str(repo), "branch", "-D", name], capture_output=True)


def queue(*entries, **more):
    QUEUE.write_text(json.dumps(dict({"entries": list(entries)}, **more)), encoding="utf-8")


def entry(repo, name, state="queued", **more):
    return dict({"repo": str(repo), "branch": name, "topic": name.rsplit("/", 1)[-1][11:], "state": state}, **more)


def listed():
    return json.loads(QUEUE.read_text(encoding="utf-8"))["entries"]


def ship(rel, *flags, alone=False, refuse=""):
    """(exit, output, the puts) of the real shipqueue.py; REFUSE, `put <repo>`, `seed <repo>` or `gate <repo>` (its dry run too), is a call that fails."""
    PUTS.write_text("")
    NOT.write_text(refuse)
    env = dict(os.environ, **({"REGATTA_UNATTENDED": "1"} if alone else {}))
    ran = subprocess.run([sys.executable, str(BIN / "shipqueue.py"), "queue", rel, "--repo", str(R), "--dispatch", str(STANDIN),
                          "--pickup", str(PICKUP), *flags], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
    return ran.returncode, ran.stdout + ran.stderr, PUTS.read_text().splitlines()


def rows(rel, **kw):
    return {r["id"]: r for r in q.plan(R, rel, STANDIN, **kw)[1]}


def state(rel, sid="S1", verdict=None, alone=False, **kw):
    """(state, why) of a step in the plan, landed.py answering VERDICT, a word or {branch: word}, where one is given."""
    real = q.landed_verdict

    def said(repo, b, github=None, fetch=False):
        return (verdict.get(b) or real(repo, b)) if isinstance(verdict, dict) else verdict if Path(repo) == F else real(repo, b)
    with patch.object(q, "landed_verdict", said if verdict else real), patch.dict(
            os.environ, {"REGATTA_UNATTENDED": "1"} if alone else {}):
        row = rows(rel, **kw)[sid]
    return row["state"], row["why"]


def refs(repo):
    return git(repo, "ls-remote", "origin", "refs/heads/claude/*")


ORIGINS.mkdir()
registry = SCRATCH / "plan-repos.json"
registry.write_text('{"repos": {}, "scopes": {}}')
os.environ["CLAUDE_REPOS_JSON"] = str(registry)
for var in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED"):
    os.environ.pop(var, None)
R, F, G = clone("docrepo"), clone("buildrepo"), clone("restrepo")
STANDIN.write_text("""#!%s -I
import json, os, sys
a, put, puts, no = sys.argv[1:], %r, %r, open(%r).read()
if a[0] == "--queue":
    print(open(put).read()); sys.exit()
repo = a[a.index("--repo") + 1]
open(puts, "a").write(" ".join([repo.rsplit("/", 1)[-1], a[0], *(a[i + 1] for i, x in enumerate(a) if x == "--after")]) + "\\n")
open(puts + "-steps", "a").write(os.environ.get("DISPATCH_SHIP_STEP", "") + "\\n")
if no == "put " + repo.rsplit("/", 1)[-1]:
    sys.exit("dispatch: no")
d = json.load(open(put))
d["entries"].append({"repo": repo, "branch": a[0], "topic": a[0].rsplit("/", 1)[-1][11:], "state": "queued",
                     "size_why": a[a.index("--size-why") + 1] if "--size-why" in a else None})
json.dump(d, open(put, "w"))
""" % (sys.executable, str(QUEUE), str(PUTS), str(NOT)))
PICKUP.write_text("#!/bin/sh\nhere=$(basename \"$6\"); case \"$*\" in *' --dry-run') real=dry;; *) real=seed;; esac\n"
                  "case \"$(cat '%s')\" in \"gate $here\"|\"$real $here\") echo 'pickup: no' >&2; exit 1;; esac\nexec '%s' \"$@\"\n"
                  % (NOT, BIN / "pickup"))
STANDIN.chmod(0o755)
PICKUP.chmod(0o755)

print("  a step in another project, from nothing: two branches, in one order (R5 to R7)")
queue()
DOC = course("fresh", ("docrepo", "—", 400), ("buildrepo", "S1", 400), ("docrepo", "S2", 400), carry={
    "docs/fresh-2026-12-05/carry/S2-from-S1.md": "a note\n"})
S1, S2, S3 = (MINE + "fresh-s%d" % n for n in (1, 2, 3))
before = refs(R), refs(F)
rc, out, puts = ship(DOC, "--dry-run")
case("the dry run seeds and queues nothing", (rc, puts, (refs(R), refs(F))), (0, [], before))
for text in ("S2   seed+queue part 2\n         branch %s\n         waits on: its build buildrepo:%s (seed+queue)\n"
             "         the build waits on: docrepo:%s (S1)\n" % (S2, S2, S1), "waits on: %s (S2)" % S2, "would seed and queue 3, queue 0"):
    case("  it says %r" % text[:70], text in out, True)
rc, out, puts = ship(DOC)
case("each put waits as its branch does: the build on S1 in R, the return on the build, S3 on the return", (rc, puts), (0, [
    "docrepo " + S1, "buildrepo %s docrepo:%s" % (S2, S1), "docrepo %s buildrepo:%s" % (S2, S2), "docrepo %s %s" % (S3, S2)]))
case("  each put names the step it builds, the build's as a step of the doc's repo", Path(str(PUTS) + "-steps").read_text().splitlines(), [
    "%s S1 %s" % (S1, DOC), "%s S2 docrepo:%s" % (S2, DOC), "%s S2 %s" % (S2, DOC), "%s S3 %s" % (S3, DOC)])
case("  both seeded before either is put, the build first", [x for x in out.splitlines() if x.startswith(("S2 ",))], [
    "S2 build seeded " + S2, "S2 seeded " + S2, "S2 build queued " + S2, "S2 queued " + S2])
build, back = (q.briefs_at(x, "refs/remotes/origin/" + S2, "fresh-s2")[-1] for x in (F, R))
case("the build's brief names the doc's repo, the return's its build", (
    f.ship_word(q.brief_ship(build)), q.brief_ship(back), q.brief_built(back)), (
        ("docrepo", DOC, "S2"), (DOC, "S2"), "buildrepo:" + S2))
both = refs(R), refs(F)
rc, out, puts = ship(DOC)
case("a second ship puts nothing, and names the build", (rc, puts, (refs(R), refs(F)) == both,
     "S2   queued     part 2\n         branch %s\n         waits on: its build buildrepo:%s (moving)" % (S2, S2) in out), (0, [], True, True))
plain = rows(DOC)
case("only a foreign row has keys of its own", sorted(set(plain["S2"]) - set(plain["S1"])), ["build", "build_state", "far", "project"])

print("  the return and the build as a later ship finds them (states.md)")
WHOLE = listed()
BUILD, BACK = entry(F, S2), entry(R, S2)
WORD = "buildrepo:" + S2
UNPUT = ("held", "its build %s is seeded and has no queue entry: put it (`dispatch %s --repo <projects>/buildrepo`), then run "
         "--ship again" % (WORD, S2))
GONE = ("held", "its build %s is gone from its origin and never landed" % WORD)
TELL = "this host cannot tell whether its build %s, gone from its origin, landed" % WORD
ATTEND = ("held", "no queue entry: run `dispatch --ship %s` attended to put it again" % DOC)
queue(BUILD, BACK)
case("queued, its build landed", state(DOC, "S2", "landed"), ("queued", ""))
queue(BACK)
case("queued, its build a seed with no entry: held until S5", state(DOC, "S2"), UNPUT)
queue(BACK, dict(BUILD, state="ended", job_id="j", outcome="cancelled"))
case("  a cancelled entry is none", state(DOC, "S2"), UNPUT)
queue(BUILD, *(e for e in WHOLE if e["branch"] != S2))
case("a return with no entry, its build moving: put, attended", state(DOC, "S2"), ("put", ""))
case("  held, unattended", state(DOC, "S2", alone=True, fetch=False), ATTEND)
rc, out, puts = ship(DOC)
case("  and the ship puts that return alone, on its build", (rc, puts), (0, ["docrepo %s buildrepo:%s" % (S2, S2)]))
queue()
case("neither has one: held until S5, its dependents behind it, S1 free", [(r["state"], r["why"]) for r in rows(DOC).values()], [
    ("put", ""), UNPUT, ("held", "waits on S2, held")])
tip = git(F, "rev-parse", "refs/remotes/origin/" + S2).strip()
drop(F, S2)
for entries, verdict, want in (((BACK,), "gone", GONE), ((BACK,), "unknown", ("queued", TELL)), ((), "gone", GONE),
                               ((), "unknown", ("held", TELL)), ((BACK,), "landed", ("queued", "")), ((), "landed", ("put", ""))):
    queue(*entries)   # the first plan's fetch prunes the branch; each verdict is the stand-in's
    case("%s, its build's branch gone, landed.py reads %s" % ("queued" if entries else "a return with no entry", verdict),
         state(DOC, "S2", verdict, fetch=(entries, verdict) == ((BACK,), "gone")), want)
git(F, "push", "-q", "origin", "%s:refs/heads/%s" % (tip, S2))
git(R, "fetch", "-q", "origin")
at = SCRATCH / "plan-live"
git(R, "worktree", "add", "-q", at, S2)
write(at, {"x": "1\n"}, "work", S2)
git(R, "worktree", "remove", "--force", at)
queue()
case("a live return is live, whatever its build reads", state(DOC, "S2"), ("live", ""))
with patch.object(q, "landed_verdict", lambda repo, b, **kw: "landed" if Path(repo) == R and b == S2 else "waiting"):
    case("a return that landed with its line reads done, its build not asked", state(DOC, "S2")[0], "done")

print("  a build that stands already: adopted by the exact Ship: word alone (R8, R11)")
queue()
DOC2 = course("adopt", ("buildrepo", "—", 1250))
HAND = branch(F, DESK + "adopt-s1", "# Adopt S1, by hand\nTask: build S1 of docrepo %s\n" % DOC2)
want = ("held", "%s in buildrepo has the step's topic, but its brief has no `Ship: docrepo:%s S1` line" % (HAND, DOC2))
case("a hand-made branch of the topic holds the step, the line its brief lacks named", state(DOC2), want)
drop(F, HAND)
queue(entry(F, HAND))
case("  a queue entry alone too", state(DOC2)[1].startswith("a queue entry of buildrepo holds the step's topic for " + HAND), True)
queue(entry(F, HAND, "ended"))
OVER = "a finished queue entry of buildrepo has the step's topic (%s)" % HAND
WIDE = "step S1: 1,250 expected code lines"
case("a finished one: held, unattended", state(DOC2, alone=True, size_why="big"), ("held", OVER + ": run --ship attended to seed it anew"))
case("  seeded anew and said, attended", state(DOC2, size_why="big"), ("seed", OVER + ": seeded anew"))
case("  the plan naming the build the run would seed, not the old one", rows(DOC2, size_why="big")["S1"]["build"], MINE + "adopt-s1")
ROW = {"id": "S1", "what": "part 1", "tier": "worker", "waits": []}
HEAD = {"repo": str(R), "doc": DOC2, "main": "main", "slug": "adopt"}
branch(F, HAND, f.build_brief(HEAD, ROW))
queue()
case("one with the word and no entry: held until S5", state(DOC2)[1].split(": put it")[0],
     "its build buildrepo:%s is seeded and has no queue entry" % HAND)
queue(entry(F, HAND))
rc, out, puts = ship(DOC2)
case("with its entry, its return alone is seeded and put, whatever the step's size (R18)", (rc, puts, "S1 build" in out), (
    0, ["docrepo %sadopt-s1 buildrepo:%s" % (MINE, HAND)], False))
drop(R, MINE + "adopt-s1")
queue()
NEWER = branch(F, "claude/desk/2026-12-05-adopt-s1", f.build_brief(HEAD, ROW))
FOUND = F, ("docrepo", DOC2, "S1"), "adopt-s1", []
git(F, "fetch", "-q", "origin")
case("of two proved seeds with no entry, the newest", q.find_build(*FOUND)[:2], ("seed", NEWER))
with patch.object(q, "landed_verdict", lambda repo, b, **kw: "landed" if b == HAND else "waiting"):
    case("  one that landed before a later seed", q.find_build(*FOUND)[:2], ("landed", HAND))
drop(F, HAND)
branch(F, HAND, f.build_brief(HEAD, ROW), "the work", {"x": "1\n"})
drop(F, NEWER)
branch(F, NEWER, f.build_brief(HEAD, ROW))
git(F, "fetch", "-q", "--prune", "origin")
case("  one that holds work too", q.find_build(*FOUND)[:2], ("moving", HAND))

print("  a copy left here of a branch closed on origin is no open branch (states.md)")


def closed(name, *made):
    """Branch NAME of F made as branch() has it, a tracking copy left here and origin's deleted."""
    branch(F, name, *made)
    git(F, "fetch", "-q", "origin")
    git(F, "branch", "-q", "--track", name, "origin/" + name)
    git(F, "push", "-q", "origin", ":" + name)


queue()
SEEDS = ("seed", "")
rel = course("copies", *[("buildrepo", "—", 400)] * 12)
closed(DESK + "copies-s1", "# by hand\nTask: x\n")
closed(DESK + "copies-s2", f.build_brief(dict(HEAD, doc=rel), dict(ROW, id="S2")))
closed(DESK + "copies-s3", "# x\nShip: docs/copies-2026-11-01.md S3 (queued whole)\n", "work", {"c3": "1\n"})
closed(DESK + "copies-s4", "# by hand\nTask: x\n", "work", {"c4": "1\n"})
closed(DESK + "copies-s5", "# by hand\nSteps: S5 of %s\n" % rel, "work", {"c5": "1\n"})
closed(DESK + "copies-s6", "# by hand\nSteps: S6 of docrepo:%s\n" % rel, "work", {"c6": "1\n"})
closed(DESK + "copies-s7", None, "work", {"c7": "1\n"})   # its landing took the brief, which its saved intent keeps
OLD = git(F, "hash-object", "-w", "--stdin", input=json.dumps({"branch": DESK + "copies-s7", "carried": [
    ["docs/handoff/2026-11-01-copies-s7.md", "# x\nShip: docs/copies-2026-11-01.md S7 (queued whole)\n"]]})).strip()
OLD = git(F, "mktree", input="100644 blob %s\tcarried.json\n" % OLD).strip()
git(F, "update-ref", "refs/build-intent/" + DESK + "copies-s7", git(F, "commit-tree", OLD, "-m", "Build-intent: ended").strip())
HELD8, TODAY9, TODAY10 = DESK + "copies-s8", MINE + "copies-s9", MINE + "copies-s10"
closed(HELD8, f.build_brief(dict(HEAD, doc=rel), dict(ROW, id="S8")), "work", {"c8": "1\n"})
git(F, "worktree", "add", "-q", SCRATCH / "plan-held", HELD8)
closed(TODAY9, f.build_brief(dict(HEAD, doc=rel), dict(ROW, id="S9")), "work", {"c9": "1\n"})
closed(TODAY10, f.build_brief(dict(HEAD, doc=rel), dict(ROW, id="S10")))
closed(DESK + "copies-s11", "# by hand\nSteps: 1) read docs/setup.md 2) build S11 of copies-2026-12-05\n", "work", {"c11": "1\n"})
closed(MINE + "copies-s12", "# by hand\nTask: x\n")
write(F, {"c%d" % n: "1\n" for n in (3, 4, 5, 6, 7, 11)}, "six land", "main")
got = [(r["state"], r["why"]) for r in rows(rel).values()]
case("a hand-made one that never landed, and a build's own seed: seeded, as on a host with no copy", got[:2], [SEEDS, SEEDS])
case("  one that landed as another doc's step too", got[2], SEEDS)
case("  one that landed and may be this step's still holds it", [(s, "has the step's topic" in why, why.endswith(
    "a copy is left in buildrepo: stamp the step if that branch built it, else delete the copy")) for s, why in got[3:6] + got[10:11]], [("held", True, True)] * 4)
case("  one whose brief its landing took is told by its saved intent", got[6], SEEDS)
case("  a build's own that a worktree stands on, or that holds work under the name to be seeded: held", [
    (s, why.startswith("its build buildrepo:%s is gone from its origin and never landed; origin has closed it" % name)) for (s, why), name in zip(
        got[7:9], (HELD8, TODAY9))], [("held", True)] * 2)
case("  a bare seed under that name: held by hand, or with no person to put it again, as the run would hold it", (
    got[9], got[11][0], "has the step's topic" in got[11][1], state(rel, "S10", alone=True)[0]), (SEEDS, "held", True, "held"))
stopped = subprocess.run(["git", "-C", str(SCRATCH / "plan-held"), "rebase", "-q", "--force-rebase", "--exec", "false", "HEAD~1"], capture_output=True)
case("  a worktree stopped in a rebase, detached, stands on its branch still", (
    stopped.returncode != 0, HELD8 in git(F, "worktree", "list", "--porcelain"), state(rel, "S8")[0]), (True, False, "held"))
with patch.object(f, "git", lambda repo, *a, **kw: subprocess.CompletedProcess(a, 124, "", "") if a[:2] == ("worktree", "list") else q.git(repo, *a, **kw)):
    case("  as where git did not say which branches the worktrees stand on", state(rel, "S8")[0], "held")
git(SCRATCH / "plan-held", "rebase", "--abort")
git(SCRATCH / "plan-held", "bisect", "start")
git(SCRATCH / "plan-held", "checkout", "-q", "--detach")
case("  one in a bisect too", (HELD8 in git(F, "worktree", "list", "--porcelain"), state(rel, "S8")[0]), (False, "held"))
queue(entry(F, DESK + "copies-s2"))
case("  as does a copy with a queue entry", state(rel, "S2"), (
    "held", "its build buildrepo:%s is gone from its origin and never landed%s" % (DESK + "copies-s2", f.leftover(F, DESK + "copies-s2"))))
queue()
git(F, "worktree", "remove", "--force", SCRATCH / "plan-held")
rc, out, puts = ship(rel)
case("  what the plan would seed is seeded, a bare seed of today's taken up again", (rc, [x.split()[1] for x in puts if x.startswith("buildrepo")]), (
    0, [MINE + "copies-s%d" % n for n in (1, 2, 3, 7, 8, 10)]))
queue()
OPENLY = registry.read_text()
registry.write_text(json.dumps({"repos": {}, "scopes": {"laptop": {"confidential": True}}}))   # this host's name is a scope's: seeds carry a stand-in
rel, AS = course("standin", *[("buildrepo", "—", 400)] * 2), "claude/%s/%s-" % (q.host_word(F), datetime.date.today().isoformat())
closed(AS + "standin-s1", "# by hand\nTask: x\n")
closed(AS + "standin-s2", f.build_brief(dict(HEAD, doc=rel), dict(ROW, id="S2")))
got = rows(rel)
case("  a host that seeds under a stand-in: the name to be seeded is that one, and a hand-made copy of it holds", (
    AS != MINE, got["S1"]["state"], "has the step's topic" in got["S1"]["why"], got["S2"]["state"]), (True, "held", True, "seed"))
rc, out, puts = ship(rel)
case("  and the bare seed under it is taken up again", (rc, [x.split()[1] for x in puts]), (0, [AS + "standin-s2"] * 2))
registry.write_text(OPENLY)
queue()
rel = course("cut", *[("buildrepo", "—", 400)] * 2)
branch(F, DESK + "cut-from", None, "a base")
CUT = [DESK + "cut-s%d" % n for n in (1, 2)]
branch(F, CUT[1], f.build_brief(dict(HEAD, doc=rel), dict(ROW, id="S2")), "work", {"c2": "2\n"})
git(F, "fetch", "-q", "origin")
for name, at in zip(CUT, ("origin/" + DESK + "cut-from", "origin/" + CUT[1])):
    git(F, "branch", "-q", "--no-track", name, at)
    git(F, "branch", "-q", "--set-upstream-to", "origin/" + DESK + "cut-from", name)
git(F, "push", "-q", "origin", ":" + DESK + "cut-from")
got = rows(rel)
case("a branch cut from another, that one closed since, is no copy: unpushed work holds, a build open on origin is adopted", (
    got["S1"]["state"], got["S1"]["why"].startswith(CUT[0] + " in buildrepo has the step's topic"), [got["S2"][k] for k in ("state", "build", "build_state")]), (
        "held", True, ["seed", CUT[1], "moving"]))
rel = course("cuthere", ("docrepo", "—", 400), ("docrepo", "S1", 400))
branch(R, DESK + "cut-from", None, "a base")
git(R, "fetch", "-q", "origin")
at = SCRATCH / "plan-cut"
git(R, "worktree", "add", "-q", "--no-track", "-b", DESK + "cuthere-s1", at, "origin/main")
(at / "docs/handoff").mkdir(parents=True, exist_ok=True)
(at / "docs/handoff/2026-12-04-cuthere-s1.md").write_text("# x\nTask: y\n")
git(at, "add", "-A")
git(at, "commit", "-q", "-m", "Seed: x")
git(R, "worktree", "remove", "--force", at)
git(R, "branch", "-q", "--set-upstream-to", "origin/" + DESK + "cut-from", DESK + "cuthere-s1")
case("  a stray seed here with a live upstream holds a local step", [r["state"] for r in rows(rel).values()], ["held", "held"])
git(R, "push", "-q", "origin", ":" + DESK + "cut-from")
case("  and once that upstream is gone it is no open seed to a local step, as pickup reads it", [r["state"] for r in rows(rel).values()], ["seed", "seed"])

print("  a branch of the doc's repo with no Built in: line holds the step, named (R5)")
queue()
DOC3 = course("stray", *[("buildrepo", "—", 400)] * 3)
NAMES = [branch(R, DESK + "stray-s1", "# x\nShip: %s S1 (queued whole)\nSteps: S1 of %s\n" % (DOC3, DOC3)),
         branch(R, DESK + "elsewhere", "# x\nTask: y\n", "the work (stray S2)"), branch(R, DESK + "pinned", "# x\nTask: y\n")]
git(R, "fetch", "-q", "origin")
for n, (how, name) in enumerate(zip(("its brief", "a commit subject", "a --step pin"), NAMES), 1):
    sid = "S%d" % n
    kw = {"pins": ["S3=" + name]} if n == 3 else {}
    case("found by %s" % how, state(DOC3, sid, **kw), ("held", f.no_word(name, "docrepo", sid)))
was, asked = q.git, []
with patch.object(q, "git", lambda repo, *a, **kw: (asked.append(a) if a[0] == "fetch" else None, was(repo, *a, **kw))[1]):
    state(DOC3, "S1", fetch=False)
case("  with --no-fetch, origin asked nothing for it", asked, [])
case("  its landing never reads the step done", state(DOC3, "S1", {NAMES[0]: "landed"}), ("held", f.no_word(NAMES[0], "docrepo", "S1")))
case("  with an entry of its own alike", (queue(entry(R, NAMES[0])), state(DOC3))[1], ("held", f.no_word(NAMES[0], "docrepo", "S1")))
queue()
rel = course("shares", ("buildrepo", "—", 400), ("docrepo", "—", 400), ("docrepo", "S2", 400))
SHARED = branch(R, DESK + "shares-s1", "# x\nSteps: S1, S2 of %s\n" % rel, "work", {"both": "1\n"})
queue(entry(R, SHARED))
rc, out, puts = ship(rel)
case("  that row alone: a local step the branch builds too, and the step after it, go on", (
    rows(rel)["S1"]["state"], rows(rel)["S2"]["state"], rc, puts), ("held", "queued", 0, ["docrepo %sshares-s3 %s" % (MINE, SHARED)]))
queue(entry(R, branch(R, DESK + "stray-s3", "# x\nShip: %s S3 (queued whole)\nBuilt in: restrepo:claude/x/y\n" % DOC3)))
case("one whose line names another project than the doc does: said, a queued one never undone", state(DOC3, "S3"), (
    "queued", "its build was not looked at: its brief says `Built in: restrepo:claude/x/y`, and the doc names project buildrepo"))

print("  the step-size rule holds that row alone (R18)")
queue()
DOC4 = course("wide", ("docrepo", "—", 400), ("buildrepo", "S1", 1250), ("docrepo", "—", 400), ("docrepo", "S2", 400), ("docrepo", "—", 400))
got = {sid: (r["state"], r["why"]) for sid, r in rows(DOC4).items()}
case("held, named, with what lets it through; its dependents behind it, a local step free", (
    got["S4"], got["S3"], got["S2"][0], got["S2"][1].startswith("step S2: 1,250 expected code lines"), got["S2"][1].endswith(
        ": pass --size-why TEXT to ship it anyway")), (("held", "waits on S2, held"), ("seed", ""), "held", True, True))
rc, out, puts = ship(DOC4, "--size-why", "one slice", "--skip", "S1,S4,S5")
case("--size-why given while its predecessor is held lets nothing of it through", [x["size_why"] for x in listed()], ["one slice"])
git(R, "push", "-q", "origin", ":refs/ship-picks/" + q.picks_name(DOC4))
rc, out, puts = ship(DOC4, "--size-why", "one slice", refuse="put docrepo")
case("  a put that fails holds what waits on it", (rc, "S2 build" in out, [x["branch"] for x in listed()]), (1, False, [MINE + "wide-s3"]))
rc, out, puts = ship(DOC4, "--size-why", "one slice", refuse="seed buildrepo")
case("a seed that fails after the reason was given", (rc, [x.split()[0] for x in puts]), (1, ["docrepo", "docrepo"]))
case("  leaves the step's key on the ship's other entries", all(q.sized_keys(e["size_why"], DOC4) == {"S2=1250"} for e in listed() if
     e["branch"] != MINE + "wide-s3"), True)
rc, out, puts = ship(DOC4)
case("  and a plain re-ship lets it through", (rc, puts[0].split()[:2]), (0, ["buildrepo", MINE + "wide-s2"]))
LET = "let through by this ship's recorded --size-why"
case("  saying so in the words --at refuses on, since that entry may be gone by then", (LET in out, LET in (BIN / "dispatch").read_text()), (True, True))
queue()
rel = course("lent", ("buildrepo", "—", 1250), ("docrepo", "—", 1400))
ship(rel, "--size-why", "one slice", refuse="put docrepo")
drop(R, MINE + "lent-s2")
case("a reason the build's entry alone carries", [(Path(e["repo"]).name, q.sized_keys(e["size_why"], rel)) for e in listed()], [
    ("buildrepo", {"S1=1250", "S2=1400"})])
rc, out, puts = ship(rel, alone=True)
case("  lets an unattended re-ship go on, the return held", (rc, [x.split()[:2] for x in puts], "S1   held" in out), (
    0, [["docrepo", MINE + "lent-s2"]], True))

queue()
BOTH = course("both", ("buildrepo", "—", 1250), ("docrepo", "—", 1300))
rc, out, puts = ship(BOTH)
case("beside a local step outside the rule, the refusal names both", (rc, puts, "step S2: 1,300" in out, "step S1: 1,250" in out,
                                                                    "(built in buildrepo: held by itself)" in out), (2, [], True, True, True))
at = subprocess.run([str(BIN / "dispatch"), "--ship", DOC4, "--repo", str(R), "--at", "@%d" % (time.time() + 86400), "--dry-run"],
                    capture_output=True, text=True, stdin=subprocess.DEVNULL)
print("  a reason another doc's branch of the topic holds is none of this ship's")
rel = course("borrow", ("buildrepo", "—", 400), ("docrepo", "—", 400), ("docrepo", "—", 1250))
theirs = branch(F, DESK + "borrow-s1", "# x\nShip: %s S1 (queued whole)\n" % rel)   # that repo's own doc, its path the same
queue(entry(F, theirs, size_why=q.sized_stamp("theirs", {"S3=1250"}, rel)))
rc, out, puts = ship(rel)
case("its oversized step is refused", (rc, puts, "step S3: 1,250" in out, "theirs" in out), (2, [], True, False))
case("--at warns of no whole ship refused over it", (at.returncode, "would schedule" in at.stdout, "S2: 1,250" in at.stderr), (0, True, False))

print("  a build another host built and landed, this host's seed of it left here")
queue()
rel = course("landed", ("buildrepo", "—", 400), ("docrepo", "S1", 400))
ship(rel)
LEFT = MINE + "landed-s1"
queue(*(e for e in listed() if Path(e["repo"]) == R))
at = SCRATCH / "plan-lands"
git(F, "worktree", "add", "-q", "--detach", at, "refs/remotes/origin/" + LEFT)
write(at, {"landed.txt": "as built\n"}, "the work", LEFT)
TIP = git(at, "rev-parse", "HEAD").strip()
git(at, "checkout", "-q", "--detach", "refs/remotes/origin/main")
write(at, {"landed.txt": "as landed\n"}, "the work, squashed", "main")
git(F, "worktree", "remove", "--force", at)
git(F, "push", "-q", "origin", ":" + LEFT)
PRS = SCRATCH / "plan-prs.json"
os.environ["LANDED_PRS"] = str(PRS)
UNTOLD = "\n         (this host cannot tell whether its build buildrepo:%s, gone from its origin, landed)" % LEFT


def merged(sha):
    return json.dumps({LEFT: [{"number": 1, "state": "closed", "merged_at": "2099-01-01T00:00:00Z", "head": {"ref": LEFT, "sha": sha},
                               "base": {"ref": "main"}}]})


for prs, said, name in (("not json", UNTOLD, "does not answer"), (merged("1" * 40), UNTOLD, "names a head this clone never fetched"),
                        (merged(TIP), "(landed)", "has its merged pull request")):
    PRS.write_text(prs)
    (F / ".git/claude/after-landed.json").unlink(missing_ok=True)
    rc, out, puts = ship(rel, "--dry-run")
    case("GitHub %s: the queued return stands, and what waits on it" % name, (
        rc, "S1   queued" in out, said in out, "S2   queued" in out, "put it" in out), (0, True, True, True, False))
BARE = ORIGINS / "buildrepo.git"   # built in another clone: its head is on origin's pull ref alone
seed = git(F, "rev-parse", LEFT).strip()
FAR = git(BARE, "commit-tree", seed + "^{tree}", "-p", seed, "-m", "the work, elsewhere").strip()
git(BARE, "update-ref", "refs/pull/1/head", FAR)
PRS.write_text(merged(FAR))
(F / ".git/claude/after-landed.json").unlink(missing_ok=True)
queue()
case("a return with no entry: the plan fetches that head, and puts it", (state(rel, "S1", fetch=False)[0], state(rel, "S1")), ("held", ("put", "")))
rel = course("fired", ("buildrepo", "—", 400), ("docrepo", "S1", 400))   # a host whose fire copied the seed here, with no upstream
FIRED = branch(F, DESK + "fired-s1", f.build_brief(dict(HEAD, doc=rel), ROW))
branch(R, FIRED, f.return_brief(dict(HEAD, doc=rel), ROW, "buildrepo", FIRED))
git(F, "fetch", "-q", "origin")
git(F, "branch", "-q", "--no-track", FIRED, "origin/" + FIRED)
git(F, "push", "-q", "origin", ":" + FIRED)
sha = git(F, "rev-parse", FIRED).strip()
sha = git(F, "commit-tree", sha + "^{tree}", "-p", sha, "-m", "the work, elsewhere").strip()
git(F, "push", "-q", "origin", sha + ":refs/pull/3/head")
PRS.write_text(merged(sha).replace(LEFT, FIRED).replace('"number": 1', '"number": 3'))
(F / ".git/claude/after-landed.json").unlink(missing_ok=True)
queue(entry(R, FIRED))
case("a copy here with no upstream, its build landed from another host: the return stays queued", [
    (r["state"], r.get("build_state")) for r in rows(rel).values()], [("queued", "landed"), ("seed", None)])
queue()
rel = course("late", ("buildrepo", "—", 400))
LATE = DESK + "late-s1"
closed(LATE, f.build_brief(dict(HEAD, doc=rel), ROW), "work", {"late": "1\n"})
sha = git(F, "rev-parse", LATE).strip()
git(F, "update-ref", "refs/heads/" + LATE, git(F, "commit-tree", sha + "^{tree}", "-p", sha, "-m", "a later commit").strip())
for how, base, head in (("with a commit past its merged head", "main", sha), ("merged into the branch it was stacked on", DESK + "x", LATE)):
    PRS.write_text(json.dumps({LATE: [{"number": 2, "state": "closed", "merged_at": "2026-12-20T00:00:00Z", "base": {"ref": base},
                                       "head": {"ref": LATE, "sha": git(F, "rev-parse", head).strip()}}]}))
    (F / ".git/claude/after-landed.json").unlink(missing_ok=True)
    case("a copy left here %s: this host cannot tell, and builds nothing twice" % how, (
        [state(rel), state(rel, alone=True)], ship(rel, alone=True)[2]), ([("held", TELL.replace(WORD, "buildrepo:" + LATE) + (
            "; origin has closed it and a copy is left in buildrepo: stamp the step if that branch built it, else delete the copy"))] * 2, []))
del os.environ["LANDED_PRS"]

print("  what holds one step, or one project's, never the ship (R9, R10)")
queue()
CARRY = {"docs/long-2026-12-05/carry/S1-from-S9.md": "n" * 4000 + "\n"}
DOC5 = course("long", ("buildrepo", "—", 400), ("docrepo", "—", 400), extra="x" * (f.NOTE_MAX - 6000) + "\n")
case("a doc just under the note's cap is seeded", state(DOC5)[0], "seed")
write(R, CARRY, "a carry note", "main")
got = rows(DOC5)
case("  held once its carry notes pass it, a step beside it free", (got["S1"]["state"], "past the 65536 a run's prompt can take" in got[
    "S1"]["why"], got["S2"]["state"]), ("held", True, "seed"))
DOC6 = course("apart", ("buildrepo", "—", 400), ("restrepo", "—", 400), ("docrepo", "—", 400), ("buildrepo", "—", 400))
ship(DOC6, "--only", "S4")
moved = ORIGINS / "buildrepo.git"
moved.rename(ORIGINS / "away.git")
got = [(r["state"], r["why"]) for r in rows(DOC6, only=["S1,S2,S3,S4"]).values()]
(ORIGINS / "away.git").rename(moved)
case("a clone that does not fetch holds its steps, another project's and a local one free", (got[0][0], got[0][1].startswith(
    "project buildrepo: could not fetch origin/main and its claude/* branches: "), got[1], got[2]), ("held", True, ("seed", ""), ("seed", "")))
case("  its reason in one line, whatever git printed: the closing line ends the output", "\n" in got[0][1], False)
case("  a queued return stays queued and says so", (got[3][0], got[3][1].startswith("its build was not looked at: project buildrepo: could "
                                                                                   "not fetch")), ("queued", True))
queue(*listed(), unreadable=True, bad_stores=[{"store": "x"}], why="a stand-in")
with patch.object(q, "stores_hold", lambda repo, bad, topics: repo == F):
    got = [(r["state"], r["why"]) for sid, r in rows(DOC6, only=["S1,S2,S3,S4"], fetch=False).items() if sid != "S3"]
case("a queue store that could hold its entries and does not read: the same", [(s, "the queue did not read" in why) for s, why in got],
     [("held", True), ("seed", False), ("queued", True)])
queue()
git(F, "remote", "rename", "origin", "off")
case("a clone with no origin", state(DOC6, only=["S1"]), ("held", "project buildrepo has no origin: a build's landing and its carry "
                                                          "files are read there"))
git(F, "remote", "rename", "off", "origin")
git(F, "fetch", "-q", "origin")

print("  a write that fails holds the row and what waits on it; nothing is put before both branches stand (R7)")
for slug, refuse, want, seeds in (
        ("nobuild", "seed buildrepo", "S1 build: pickup seed failed — pickup: no", (False, False)),
        ("noreturn", "seed docrepo", "S1: pickup seed failed — pickup: no", (True, False)),
        ("nogate", "gate docrepo", "S1: not seeded — pickup: no", (False, False)),
        ("noput", "put buildrepo", "S1 build: dispatch %snoput-s1 refused (exit 1) — dispatch: no" % MINE, (True, True))):
    queue()
    rel = course(slug, ("buildrepo", "—", 400), ("docrepo", "S1", 400))
    rc, out, puts = ship(rel, refuse=refuse)
    case("%s fails: said, and no other put" % refuse, (rc, len(puts), "⚠ " + want in out, tuple(slug + "-s1" in refs(x) for x in (F, R))),
         (1, int(refuse.startswith("put")), True, seeds))
    case("  no step behind it is seeded", slug + "-s2" in refs(R), False)
    if slug == "nogate":
        case("  and once that gate passes, both are seeded and put", (ship(rel)[0], [x.split()[1] for x in PUTS.read_text().splitlines()]), (
            0, [MINE + "nogate-s1"] * 2 + [MINE + "nogate-s2"]))

queue()
rel = course("picks", ("buildrepo", "D1", 400), ("docrepo", "S1", 400))
PLAN = (R / rel).read_text().split("## Action plan")
ASKED = PLAN[0] + "## D-list\n\n- **D1 — a pick** (the one question)\n  - A — one road\n  - B — other road\n\n  Reversible: yes\n\n" \
    "  ➤ Recommended: A\n\n  ➤ Answer:%s\n\n## Action plan" + PLAN[1]
write(R, {rel: ASKED % "\n  B - with tests"}, "Answer D1", "main")
git(R, "fetch", "-q", "origin")
rc, out, puts = ship(rel, "--dry-run")
case("an answer that picks no option: the dry run holds the step, and the one behind it", (
    rc, "S1   held" in out, "keel's hold refused" in out, "S2   held" in out, "picks-s1" in refs(F) + refs(R)), (0, True, True, True, False))
rc, out, puts = ship(rel)
case("an answer that picks no option: held before the build is seeded, which would stand alone", (
    rc, "keel's hold refused" in out, puts, "picks-s1" in refs(F) + refs(R)), (1, True, [], False))
write(R, {rel: ASKED % " A"}, "Answer D1 again", "main")
case("  and shipped once the answer picks one", (ship(rel)[0], [x.split()[1] for x in PUTS.read_text().splitlines()]), (0, [MINE + "picks-s1"] * 2 + [MINE + "picks-s2"]))

print("  a return whose step or whose build changed since")
queue()
rel = course("moved", ("docrepo", "—", 400), ("buildrepo", "S1", 400))
ship(rel)
M2 = MINE + "moved-s2"
WAS = listed()
write(R, {rel: (R / rel).read_text().replace("project `buildrepo`", "project `docrepo`")}, "S2 is built here", "main")
queue(*(e for e in WAS if e["branch"] != M2))
rc, out, puts = ship(rel)
case("the doc names no other project now: a return with no entry is held, never put on its predecessors", (
    puts, rows(rel)["S2"]["state"], "`Built in: buildrepo:%s`" % M2 in rows(rel)["S2"]["why"]), ([], "held", True))
case("  the way out named whole: a copy left here holds it too", "close both branches, on origin and here" in rows(rel)["S2"]["why"], True)
queue(*WAS)
case("  a queued one stays", state(rel, "S2")[0], "queued")
queue()
rel = course("again", ("buildrepo", "—", 400))
AGAIN = [branch(F, "claude/desk/2026-12-0%d-again-s1" % n, f.build_brief(dict(HEAD, doc=rel), ROW), "the work", {"x": str(n)}) for n in (4, 5)]
RET = branch(R, DESK + "again-s1", f.return_brief(dict(HEAD, doc=rel), ROW, "buildrepo", AGAIN[0]), files={
    "docs/handoff/2026-12-09-again-s1.md": f.return_brief(dict(HEAD, doc=rel), ROW, "buildrepo", AGAIN[1])})
queue(entry(R, RET))
row = rows(rel)["S1"]
case("a return briefed anew on a later day is judged by the build its newest brief names", (row["state"], row["build"]), ("queued", AGAIN[1]))

git(R, "fetch", "-q", "origin")
git(R, "branch", "-q", RET, "refs/remotes/origin/" + RET)
at = SCRATCH / "plan-ahead"
git(R, "worktree", "add", "-q", at, RET)
(at / "docs/handoff/2026-12-10-again-s1.md").write_text(f.return_brief(dict(HEAD, doc=rel), ROW, "buildrepo", AGAIN[0]))
git(at, "add", "-A")
git(at, "commit", "-q", "-m", "Brief: x")
case("  and by a newer one committed here alone", rows(rel)["S1"]["build"], AGAIN[0])
queue()
rel = course("words", ("buildrepo", "—", 400), ("buildrepo", "—", 400))
OPEN = branch(R, DESK + "words-s1", "# x\nTask: y\n")
write(R, {rel: (R / rel).read_text().replace("lines: 400 · status: not started", "lines: 400 · status: wip claude/desk/x", 2).replace(
    "status: wip claude/desk/x", "status: not started", 1)}, "a stamp by hand", "main")
got = rows(rel)
case("an open seed of the topic that names no step: close it, never a pin", (got["S1"]["state"], got["S1"]["why"]), (
    "held", "%s is open in docrepo, and S1 builds in another project: close that branch" % OPEN))
case("a hand stamp naming the build's branch: held, the way back said", (got["S2"]["state"], got["S2"]["why"].startswith(
    "status wip names claude/desk/x, which is no branch of docrepo: a step built in buildrepo is stamped by its return")), ("held", True))

print("  another host's run at the same moment: its two branches are taken up, never a second pair")
for slug, built, want in (("race", "race-s1", 0), ("cross", "gone-s1", 1)):
    queue()
    rel = course(slug, ("buildrepo", "—", 400))
    head = dict(HEAD, doc=rel, slug=slug)
    if not want:
        branch(F, DESK + built, f.build_brief(head, ROW))
        git(F, "fetch", "-q", "origin")
    branch(R, DESK + slug + "-s1", f.return_brief(head, ROW, "buildrepo", DESK + built))
    for repo in (R, F):   # as this host read them just before the other's push
        for name in (DESK + slug + "-s1",):
            subprocess.run(["git", "-C", str(repo), "update-ref", "-d", "refs/remotes/origin/" + name], check=True)
    rc, out, puts = ship(rel, "--no-fetch")
    if want:
        case("a return that names a build its project's origin lacks is not put, and no other build is seeded", (
            rc, puts, "names the build buildrepo:%s, which buildrepo's origin does not show" % (DESK + built) in out, slug + "-s1" in refs(F)), (1, [], True, False))
    else:
        case("both are put, once", (rc, puts), (0, ["buildrepo %srace-s1" % DESK, "docrepo {0}race-s1 buildrepo:{0}race-s1".format(DESK)]))

for slug, brief, want, early in (("queued", "", "names the build buildrepo:%squeued-s1, which buildrepo's origin does not show" % DESK, True),
                                 ("wordless", "# x\nShip: %s S1 (queued whole)\n", "has no `Built in: F:<branch>` line", True),
                                 ("after", "", "names another build than buildrepo:%safter-s1, which stays off the queue" % MINE, False)):
    rel = course(slug, ("buildrepo", "—", 400))
    head, topic = dict(HEAD, doc=rel, slug=slug), slug + "-s1"
    THEIRS = branch(R, DESK + topic, brief % rel if brief else f.return_brief(head, ROW, "buildrepo", DESK + topic))
    queue(entry(R, THEIRS))   # both since this run's plan, which found nothing
    row, failed = dict(ROW, topic=topic, state="seed", branch=MINE + topic, project="buildrepo", build=MINE + topic, build_state="none", why=""), []
    PUTS.write_text("")
    with patch.object(q, "far_refused", q.far_refused if early else lambda *a: None):   # pushed since that look, where not EARLY
        q.queue_far(R, head, row, STANDIN, PICKUP, failed, None)
    case("a return another host queued meanwhile, %s: held, said, nothing put, no build left alone where it was seen first" % slug, (
        row["state"], len(failed), want in failed[0], PUTS.read_text(), topic in refs(F)), ("held", 1, True, "", not early))
for alone in (True, False):
    slug = "unput" + str(alone).lower()
    rel, topic = course(slug, ("buildrepo", "—", 400)), slug + "-s1"
    head, BOTH = dict(HEAD, doc=rel, slug=slug), DESK + topic
    branch(F, BOTH, f.build_brief(head, ROW))
    branch(R, BOTH, f.return_brief(head, ROW, "buildrepo", BOTH))
    queue(*[] if alone else [entry(R, BOTH)])   # both since this run's plan; the build has no entry
    row, failed = dict(ROW, topic=topic, state="seed", branch=MINE + topic, project="buildrepo", build=MINE + topic, build_state="none", why=""), []
    PUTS.write_text("")
    with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"} if alone else {}):
        q.queue_far(R, head, row, STANDIN, PICKUP, failed, None)
    case("another host's pair, %s: held as the next plan holds it, no failure" % ("neither queued yet, unattended" if alone else "its return queued without its build"), (
        row["state"], row["branch"], ("no queue entry: run `dispatch --ship" if alone else "is seeded and has no queue entry") in row["why"], failed, PUTS.read_text()), (
            "held", BOTH, True, [], ""))
case("no row can go on, one of a step's two branches queued or not: the closing line claims no empty queue", [
    said in q.closing([], rel, [dict({"id": "S1", "state": "held", "why": "x"}, **far)]) for far in ({"far": True}, {}) for said in (
        "no step of %s can go on" % rel, "nothing of %s is queued" % rel)], [True, False, False, True])

print("  through the real dispatch and its queue")
rel = course("real", ("buildrepo", "—", 400), ("docrepo", "S1", 400))
ran = [subprocess.run([str(BIN / "dispatch"), "--ship", rel, "--repo", str(R)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
       for _ in range(2)]
names = [MINE + "real-s1", MINE + "real-s2"]
case("both branches are taken, in order, and a second ship finds them", [(r.returncode, [x for x in r.stdout.splitlines() if " queued " in x and
     x.startswith("S")]) for r in ran], [(0, ["S1 build queued " + names[0], "S1 queued " + names[0], "S2 queued " + names[1]]), (0, [])])
held = {e["key"] if e.get("key") else Path(str(e["repo"])).name + "--" + e["topic"]: [
    (w.get("repo") and Path(str(w["repo"])).name, w["branch"]) for w in e.get("after") or []] for e in q.queue_entries(BIN / "dispatch")
    if "real-s" in e["branch"]}
case("  the queue holds the build, the return on it, and S2 on the return", (held.get("buildrepo--real-s1"), held.get("docrepo--real-s1"), [
    b for _, b in held.get("docrepo--real-s2") or []]), ([], [("buildrepo", names[0])], [names[0]]))
print("foreign plan: %s" % ("%d failed" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""ship-other-project-redo's cases that need no fire: which clones a step of a ship may be built in (shipforeign.admit),
the crossing that reads one (shipforeign.cross), the `Ship: R:<path>` word, the hold each names in the plan (S1), and
what a build there is told and judged by (S2: shipqueue.py's `note` and `waits`; the fires are ship_foreign_fire.py's);
then the two briefs, the finder and the return's note (S3). test_ship.sh builds the scratch HOME, its `shiprepo` and the stand-in names, then runs this:

    ship_foreign.py BIN SCRATCH SHIPREPO

Every clone here is real, under the scratch home's projects folder; nothing is queued. Prints one line a case."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

BIN, SCRATCH, SHIPREPO = (Path(a).resolve() for a in sys.argv[1:4])
sys.path.insert(0, str(BIN))
import shipforeign as f  # noqa: E402
import shipqueue as q  # noqa: E402

PROJECTS, DOC, STANDIN = SHIPREPO.parent, "docs/far-2026-12-01.md", SCRATCH / "far-dispatch"
ORIGINS = SCRATCH / "far-origins"
STEP = "- **S%d — part %d** — a part · session `worker` | %s · after: %s · lines: 400 · status: not started\n"
fails = 0


def case(name, got, want):
    global fails
    if got == want:
        print("  ok   " + name)
        return
    fails += 1
    print("  FAIL %s:\n         got  %r\n         want %r" % (name, got, want))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *map(str, args)], check=True, capture_output=True, text=True).stdout


def state(repo):
    """REPO's main and its files: the suite's earlier cases leave worktrees in it, so a case compares two reads."""
    return git(repo, "rev-parse", "main"), git(repo, "status", "--porcelain")


def push(repo, files, message):
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    git(repo, "push", "-q", "origin", "HEAD:main")


def clone(at, files=None):
    """A clone at the path AT of a bare origin of its own, on the workflow unless FILES says otherwise."""
    origin = ORIGINS / (at.name + ".git")
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(at)], check=True, capture_output=True)
    push(at, dict({".claude/workflow.json": '{"checkpoint": true, "main": "main"}'}, **(files or {})), "init")
    return at


def said(call, *args):
    """What CALL answers: a path's name, or `<the exception>: <its words>`."""
    try:
        return call(*args).name
    except (f.Unread, f.Final) as e:
        return "%s: %s" % (type(e).__name__, e)


def registry(text):
    path = SCRATCH / "far-repos.json"
    path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    os.environ["CLAUDE_REPOS_JSON"] = str(path)


def sealed(*repos):
    return {"repos": {}, "scopes": {"qz-sealed": {"confidential": True, "repos": list(repos)}}}


ORIGINS.mkdir()
registry({"repos": {}, "scopes": {}})
far = clone(PROJECTS / "farrepo", {DOC: "# the far repo's own doc of the same path\n"})
plain = clone(PROJECTS / "plainrepo", {".claude/workflow.json": '{"main": "main"}'})
nested = clone(PROJECTS / "nest" / "inner")
outside = clone(SCRATCH / "outsiderepo")
(PROJECTS / "outlink").symlink_to(outside)
(PROJECTS / "nestlink").symlink_to(nested)
(PROJECTS / "farlink").symlink_to(far)
(PROJECTS / "selflink").symlink_to(SHIPREPO)
git(far, "worktree", "add", "-q", "--detach", PROJECTS / "farcopy")

print("  the admission: which clones qualify, each failure named")
case("a clone under the projects folder, on the workflow, is admitted", said(f.admit, SHIPREPO, "farrepo"), "farrepo")
case("a link to one is that clone", said(f.admit, SHIPREPO, "farlink"), "farrepo")
case("a missing clone", said(f.admit, SHIPREPO, "norepo"), "Unread: project norepo has no clone in the projects folder")
case("a link out of the projects folder", said(f.admit, SHIPREPO, "outlink"),
     "Unread: project outlink is a link out of the projects folder")
case("a link to a nested clone", said(f.admit, SHIPREPO, "nestlink"),
     "Unread: project nestlink is a link to a clone nested inside the projects folder")
for word in ("nest/inner", "..", str(far)):
    case("`%s` is no bare name" % word.replace(str(SCRATCH), "<scratch>"), said(f.admit, SHIPREPO, word),
         "Unread: project %s is no bare name: a project is a clone directly under the projects folder" % word)
case("a plain folder", said(f.admit, SHIPREPO, "nest"), "Unread: project nest is no main checkout of a clone")
case("another clone's worktree", said(f.admit, SHIPREPO, "farcopy"),
     "Unread: project farcopy is no main checkout of a clone")
case("the doc's own repo by another name", said(f.admit, SHIPREPO, "selflink"),
     "Final: project selflink is this repo itself, shiprepo: a step names it so, a Ship: line its doc's path alone")
case("a clone off the worktree workflow", said(f.admit, SHIPREPO, "plainrepo"),
     "Unread: project plainrepo is not on the worktree workflow")
(far / ".claude/no-workflow").write_text("why\n")
case("one whose no-workflow file wins", said(f.admit, SHIPREPO, "farrepo"),
     "Unread: project farrepo is not on the worktree workflow")
(far / ".claude/no-workflow").unlink()
for text in ("{", "[]"):
    (far / ".claude/workflow.json").write_text(text)
    case("one whose workflow.json reads %s" % text, said(f.admit, SHIPREPO, "farrepo"),
         "Unread: project farrepo is not on the worktree workflow")
git(far, "checkout", "-q", "--", ".claude/workflow.json")
case("a doc's repo off the workflow", said(f.admit, plain, "farrepo"), "Unread: project farrepo: this repo does "
     "not qualify (project plainrepo is not on the worktree workflow)")
for repo in (nested, outside):
    case("a doc's repo %s, not directly under the projects folder" % repo.name, said(f.admit, repo, "farrepo"),
         "Unread: project farrepo: this repo %s is not directly under the projects folder" % repo.name)

print("  the confidential scopes: apart for good, a registry that does not read for now")
APART = ("Apart: project farrepo and this repo shiprepo are not in the same confidential scopes, so neither's text may "
         "reach the other")
registry(sealed("farrepo"))
case("the project's clone alone in a scope", said(f.admit, SHIPREPO, "farrepo"), APART)
registry(sealed("shiprepo"))
case("the doc's repo alone in one", said(f.admit, SHIPREPO, "farrepo"), APART)
registry(sealed("shiprepo", "farrepo"))
case("both in the same one", said(f.admit, SHIPREPO, "farrepo"), "farrepo")
(PROJECTS / "shipalias").symlink_to(SHIPREPO)
for alias, ours in (("shipalias", True), ("farlink", False)):
    registry(dict(sealed(alias), repos={alias: {}}))   # its folder, the link, is in the scope; its checkout is not
    got = said(f.admit, SHIPREPO, "farrepo")
    case("%s's folder and checkout apart: that repo is the one named" % ("the doc's repo" if ours else "the project"),
         (got.startswith("Apart: project farrepo: "), ": this repo shiprepo: " in got), (True, ours))
(PROJECTS / "shipalias").unlink()
for names in (["farrepo"], ["shiprepo"]):
    registry({"repos": {}, "scopes": {}, "guarded": names})
    case("%s alone on the guarded list" % names[0], said(f.admit, SHIPREPO, "farrepo"), "Apart: project farrepo and this "
         "repo shiprepo are not both on the guarded list, so neither's text may reach the other")
registry({"repos": {}, "scopes": {}, "guarded": ["farrepo", "shiprepo"]})
case("both on it", said(f.admit, SHIPREPO, "farrepo"), "farrepo")
registry({"repos": {}, "scopes": {}})
harness = f.landed._mod("harness", BIN / "harness")
for names in (("farrepo",), ("shiprepo",), ("farrepo", "shiprepo")):
    with patch.object(harness, "PUBLIC", names):
        case("%s public" % (" alone ".join(names) + " alone" if len(names) == 1 else "both"), said(f.admit, SHIPREPO, "farrepo"),
             "farrepo" if len(names) == 2 else "Apart: project farrepo and this repo shiprepo are not both public repos, so "
             "neither's text may reach the other")
with patch.object(harness, "PUBLIC", ()):   # a builder row: no such list there, the registry alone
    for names, mark in ((("farrepo",), "published"), (("shiprepo",), "twin_of"), (("farrepo", "shiprepo"), "published")):
        registry({"repos": {x: {mark: "x"} for x in names}, "scopes": {}})
        case("%s marked %s in the registry, no list set" % (" and ".join(names), mark), said(f.admit, SHIPREPO, "farrepo"),
             "farrepo" if len(names) == 2 else "Apart: project farrepo and this repo shiprepo are not both public repos, so "
             "neither's text may reach the other")
    registry({"repos": {"farlink": {"published": True}}, "scopes": {}})
    case("  marked by a link's name", said(f.admit, SHIPREPO, "farrepo").split(":")[0], "Apart")
registry({"repos": {}, "scopes": {}})
core = f.landed.core()
with patch.object(core, "config_read", lambda key, was=core.config_read: (None, "a stand-in") if key == f.PUBLIC_KEY else was(key)):
    case("a public list that does not read: for now, never taken as none", said(f.admit, SHIPREPO, "farrepo"), "Unread: project "
         "farrepo: wharf-runs/public-repos does not read (a stand-in), so whether it is a public repo cannot be told")
away = SCRATCH / "far-config"
(away / "file/wharf-runs").mkdir(parents=True)
(away / "file" / f.PUBLIC_KEY).symlink_to(SCRATCH / "far-gone")
(away / "folder").mkdir()
(away / "folder/wharf-runs").symlink_to(SCRATCH / "far-gone")
for name in ("file", "folder"):
    with patch.object(core, "CONFIG", away / name):
        case("  one whose %s is a link to nothing" % name, said(f.admit, SHIPREPO, "farrepo").split("(")[-1],
             "a link to nothing), so whether it is a public repo cannot be told")
registry("{")
case("a torn registry", said(f.admit, SHIPREPO, "farrepo"),
     "Unread: project farrepo: the registry does not read, so its confidential scopes cannot be told")
registry({"repos": {}, "scopes": {}})
with patch.object(f.landed, "core", return_value=None), patch.object(f.landed, "_projects", return_value=PROJECTS):
    case("a core that does not load", said(f.admit, SHIPREPO, "farrepo"),
         "Unread: project farrepo: the regatta core does not load, so its confidential scopes cannot be told")

print("  the crossing: origin/main as it is now, never a stale ref or this repo's doc of the same path")
wt = SCRATCH / "far-s1"
git(far, "worktree", "add", "-q", "-b", "claude/laptop/2026-12-02-far-s1", wt)
pusher = SCRATCH / "far-pusher"
subprocess.run(["git", "clone", "-q", git(SHIPREPO, "remote", "get-url", "origin").strip(), str(pusher)], check=True)
push(pusher, {DOC: "# the ship's doc, first\n"}, "the doc")
git(SHIPREPO, "fetch", "-q", "origin")
push(pusher, {DOC: "# the ship's doc, as origin holds it now\n"}, "the doc again")
stale = git(SHIPREPO, "show", "refs/remotes/origin/main:" + DOC)
here = state(SHIPREPO)
root = f.cross(wt, "shiprepo")
case("a worktree of the project's clone reaches the doc's repo", root, SHIPREPO)
case("its ref was behind", stale, "# the ship's doc, first\n")
case("and is now what origin holds", git(root, "show", "refs/remotes/origin/main:" + DOC),
     "# the ship's doc, as origin holds it now\n")
case("the clone's own branch and files stay", state(SHIPREPO), here)
case("a folder in no checkout", said(f.cross, ORIGINS, "shiprepo"),
     "Unread: project shiprepo: %s is in no git checkout" % ORIGINS)
real, asked = f.git, []


def fetch_fails(times, words):
    """f.git with its first TIMES fetches refused in WORDS; every fetch is counted in ASKED."""
    asked.clear()

    def stub(repo, *args, **kw):
        if args[0] == "fetch":
            asked.append(args)
            if len(asked) <= times:
                return subprocess.CompletedProcess(args, 1, "", words)
        return real(repo, *args, **kw)
    return patch.object(f, "git", stub)


with fetch_fails(1, "error: cannot lock ref 'refs/remotes/origin/main'"):
    case("a ref another fetch holds is asked for once more", (said(f.cross, wt, "shiprepo"), len(asked)), ("shiprepo", 2))
with fetch_fails(9, "error: cannot lock ref"):
    case("  and refused for now where it stays held", (said(f.cross, wt, "shiprepo"), len(asked)),
         ("Unread: project shiprepo: its origin/main did not fetch here: error: cannot lock ref", 2))
gone = ORIGINS / "farrepo.git"
gone.rename(ORIGINS / "moved.git")
answer = said(f.cross, SHIPREPO, "farrepo")
case("a missing origin is refused, though an older fetch left the ref",
     (answer.startswith("Unread: project farrepo: its origin/main did not fetch here: "),
      git(far, "show", "refs/remotes/origin/main:" + DOC)), (True, "# the far repo's own doc of the same path\n"))
(ORIGINS / "moved.git").rename(gone)
registry(sealed("shiprepo"))
with fetch_fails(0, ""):
    case("a clone apart by scope is never fetched", (said(f.cross, wt, "shiprepo").split(":")[0], asked), ("Apart", []))
registry({"repos": {}, "scopes": {}})

print("  the Ship: word: only R:<path> names another clone")


def word(doc):
    return f.ship_word(q.brief_ship("# x\nShip: %s S3 (queued whole)\n" % doc))


case("R:<path> S<n>", word("shiprepo:" + DOC), ("shiprepo", DOC, "S3"))
case("a brief with no Ship: line", f.ship_word(q.brief_ship("# x\nTask: y\n")), None)
for doc in (DOC, "%s/%s" % (SHIPREPO, DOC), os.path.join("~", "projects/shiprepo", DOC), ":" + DOC, "shiprepo:", "shiprepo:/" + DOC,
            "shiprepo:../far/x.md", "nest/inner:" + DOC, "..:" + DOC, "https://host/x.md", "a:b:" + DOC):
    case("  %s names none" % doc.replace(str(SCRATCH), "<scratch>"), word(doc), None)

print("  the who: line: every project it names, in one column or several")
for text, want in (
        ("`a` + `b`", ["a", "b"]), ("`a`, then `b`", ["a", "b"]), ("`a` and `b`", ["a", "b"]), ("`a`, `b`, `a`", ["a", "b"]),
        ("`a` | project `b`", ["a", "b"]), ("`a` (its docs, `b/c` + more)", ["a"]), ("`a` (one (two) three)", ["a"]),
        ("`a` (cut by a | bar)", ["a"]), ("a", ["a"]), ("a,", ["a"]), ("a — a note", ["a"]),
        ("`a` — the gate row, the hook", ["a"]), ("`a` — core, b and c", ["a"]), ("`a`: the core, the hook", ["a"]),
        ("`a`; the owner lands it, then b", ["a"]), ("`a` + `b` — both, and more", ["a", "b"]), ("rock-and-roll", ["rock-and-roll"]),
        ("`a` + the other team's repo", ["a", "the other team's repo"]), ("a fork of `x/y`", ["a fork of `x/y"]),
        ("—", []), ("–", []), ("(none)", []), ("", [])):
    case("  project %s" % text, q.projects_of("`worker` in the project a, b | project %s | —" % text), want)

print("  the plan: a foreign step in a project that is admitted is judged by its branches there, any other held, the reason named")
NAMED = ("project `farrepo` | —", "project `farrepo` | project `shiprepo`", "project `norepo` | —",
         "project `nest/inner` | —", "project `plainrepo` | —", "project `shiprepo` | project `shiprepo`",
         "project — | —", "project `shiprepo` | —", "project `farrepo` + `shiprepo` | —", "project `shiprepo` (its docs) | —")
push(pusher, {DOC: "# Far (design, 2026-12-01)\n\n## Action plan\n\n" + "".join(
    STEP % (n, n, who, "S1" if n == 8 else "—") for n, who in enumerate(NAMED, 1))}, "a doc with steps elsewhere")
STANDIN.write_text("#!/bin/sh\necho '{\"entries\": []}'\n")
STANDIN.chmod(0o755)


def why():
    return [r["why"] or r["state"] for r in q.plan(SHIPREPO, DOC, STANDIN)[1]]


TWO = "projects farrepo, shiprepo: a step builds in one project, so split it into a step for each"
WHY = ["claude/laptop/2026-12-02-far-s1 in farrepo has the step's topic, but its brief has no `Ship: shiprepo:%s S1` line" % DOC, TWO, "project norepo has no clone in the projects folder",
       "project nest/inner is no bare name: a project is a clone directly under the projects folder",
       "project plainrepo is not on the worktree workflow", "seed", "seed", "waits on S1, held", TWO, "seed"]
case("admitted, two projects, no clone, nested, off the workflow; its own repo and `—` seed", why(), WHY)
registry(sealed("farrepo"))
case("a scope apart holds that project's step alone", why(), [APART[len("Apart: "):]] + WHY[1:])
registry({"repos": {}, "scopes": {}})
push(nested, {DOC: "# Near (design, 2026-12-01)\n\n## Action plan\n\n" + STEP % (1, 1, "project `nest/inner` | —", "—")
              + STEP % (2, 2, "project `inner` | —", "—")}, "a nested repo's own doc")
case("a nested repo's step that names it by its path is its own", [r["state"] for r in q.plan(nested, DOC, STANDIN)[1]],
     ["seed", "seed"])
pin = subprocess.run([sys.executable, str(BIN / "shipqueue.py"), "queue", DOC, "--repo", str(SHIPREPO), "--dispatch",
                      str(STANDIN), "--only", "S1", "--step", "S1=farrepo:claude/laptop/2026-12-02-far-s1"],
                     capture_output=True, text=True, stdin=subprocess.DEVNULL)
case("--step takes a branch of the doc's repo alone (R14)", (pin.returncode, "is not a supported claude/* branch" in pin.stderr),
     (2, True))
case("  and writes no pick", git(SHIPREPO, "for-each-ref", "refs/ship-picks", "refs/ship-picks-origin").count(
    q.picks_name(DOC)), 0)

print("  a build's note and waits: the doc as its own repo's origin/main holds it, never this repo's doc of that path (S2)")
FIRE, CARRY = "docs/fire-2026-12-03.md", "docs/fire-2026-12-03/carry/"
LINE = "- **S%d — part %d** — a part · session `worker` | project `farrepo` | — · after: %s · lines: 400 · status: %s\n"
HELD = """## Decisions

- **D1 — Which way** — (a question).
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer: %s

"""
FAR = "# This repo's own doc, never the step's\n\n## Action plan\n\n" + LINE % (3, 3, "—", "done 2026-12-03 claude/x")
push(far, {FIRE: FAR}, "a doc of the same path here")
git(wt, "fetch", "-q", "origin")
git(wt, "reset", "-q", "--hard", "origin/main")


def doc(two="not started", one="done 2026-12-03 claude/y", answer="", after="S1", extra=""):
    return ("# Fire (design, 2026-12-03)\n\n" + (HELD % answer if answer else "") + "## Action plan\n\n" + LINE % (1, 1, "—", one)
            + LINE % (2, 2, "S1", two) + LINE % (3, 3, after, "not started")
            + "  - carry: from S1: the table lives\n    in lib/table.py\n" + extra)


def fire(verb, word="shiprepo:%s S3" % FIRE, *flags, more=""):
    """(exit, output) of shipqueue.py VERB on a brief of the far clone's worktree whose Ship: line is WORD, MORE after it."""
    brief = SCRATCH / "fire-brief.md"
    brief.write_text("# Fire S3\nTier: worker\nShip: %s (queued whole)\n%s" % (word, more), encoding="utf-8")
    ran = subprocess.run([sys.executable, str(BIN / "shipqueue.py"), verb, str(wt), str(brief), *flags],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return ran.returncode, ran.stdout.rstrip("\n")


def put(text, message, **files):
    push(pusher, dict({FIRE: text}, **files), message)


git(pusher, "pull", "-q", "origin", "main")
FULL = doc(extra="\nA last line, naming `$(this)` and \"that\".\n")
put(FULL, "the doc", **{CARRY + "S3-from-S2.md": "the index is\nby name\n", CARRY + "S2-from-S1.md": "S2's alone\n"})
sha = git(pusher, "rev-parse", "HEAD").strip()
(SHIPREPO / FIRE).parent.mkdir(parents=True, exist_ok=True)
(SHIPREPO / FIRE).write_text("a dirty copy\n")
(SHIPREPO / CARRY).mkdir(parents=True)
(SHIPREPO / CARRY / "S3-from-S1.md").write_text("a dirty note\n")
rc, note = fire("note")
marks = ["===== shiprepo:%s at %s: %s =====" % (FIRE, sha, x) for x in ("begins", "ends")]
case("the doc whole between two marks naming the repo, the path and the commit", (rc, note.split(marks[0] + "\n")[-1].split(
    "\n" + marks[1])[0]), (0, FULL.rstrip("\n")))
carried = [x for x in note.split(marks[1])[-1].splitlines() if x.startswith("- ")]
case("its carry notes at that commit alone, the entry's and the folder's", carried,
     ["- from S1: the table lives in lib/table.py", "- from S2: the index is by name"])
case("  neither this repo's doc nor a dirty checkout's text", [x for x in ("This repo's own doc", "dirty", "S2's alone") if x in note], [])
for text in ("This branch builds S3 of shiprepo:%s, a step of a ship queued whole" % FIRE, "Quote each one in your record",
             "in the file docs/ship-carry/fire-2026-12-03/<that step>-from-S3.md of this repo", "Where this repo's own check refuses "
             "that path, write none and say it in your closing reply", "no `dispatch --next` for one and no `dispatch --ship`"):
    case("  it says: %s" % text[:60], text in note, True)
rc, vendor = fire("note", "shiprepo:%s S3" % FIRE, "--vendor")
case("the vendor form is that note, the brief to name and the hand-over sentence", (rc, vendor.startswith(note[:-2]), vendor[
    len(note) - 2:][:83]), (0, True, "; name such a brief in your final answer). S3 is this branch's last step: the doc's"))
case("a commit of this repo's (--ref) changes neither", fire("note", "shiprepo:%s S3" % FIRE, "--ref", "HEAD"), (0, note))
case("the step's tier is the brief's own", fire("fired")[0], q.NO_SHIP)
case("a step whose predecessors are finished or not stamped starts", fire("waits"), (0, ""))

print("  refused for good (9) or for now (8), each in its words")
for word, want in (
        ("shiprepo:docs/none.md S3", "shiprepo:docs/none.md: origin/main of shiprepo has no such file"),
        ("shiprepo:docs S3", "shiprepo:docs: origin/main of shiprepo has no such file"),
        ("shiprepo:%s S9" % FIRE, "shiprepo:%s: its Action plan has no step S9 on origin's main" % FIRE),
        ("shiprepo:../x.md S3", "Ship: shiprepo:../x.md names no file of a repo: another repo's doc is spelled R:<path>"),
        ("farrepo:%s S3" % FIRE, "project farrepo is this repo itself, farrepo: a step names it so, a Ship: line its doc's "
         "path alone")):
    case("%s: for good" % word, (fire("note", word), fire("waits", word)), ((9, want), (9, want)))
(pusher / FIRE).write_bytes(FULL.encode() + b"caf\xe9\n")
push(pusher, {}, "a doc that is not UTF-8")
case("a doc keel cannot read as text: for good", (fire("note"), fire("waits")),
     ((9, "shiprepo:%s: the doc is not UTF-8 (byte %d)" % (FIRE, len(FULL.encode()) + 3)),) * 2)
put(FULL.replace("\n", "\r\n"), "the doc, in CRLF")
case("one in CRLF is given as any doc is", (fire("waits"), fire("note")[1].split(": begins =====\n")[1].split("\n===== ")[0]),
     ((0, ""), FULL.rstrip("\n")))
put(FULL, "the doc again")
case("a repo with no clone here: for now", fire("note", "norepo:%s S3" % FIRE),
     (8, "project norepo has no clone in the projects folder"))
registry(sealed("shiprepo"))
case("scopes apart: for good", fire("note"), (9, "project shiprepo and this repo farrepo are not in the same confidential "
                                               "scopes, so neither's text may reach the other"))
registry({"repos": {}, "scopes": {}})
real = f.git


def failing(*words):
    """git with each call that holds one of WORDS among its arguments answering 128."""
    def stub(repo, *args, **kw):
        if any(w in a for w in words for a in args):
            return subprocess.CompletedProcess(args, 128, "", "a stand-in")
        return real(repo, *args, **kw)
    return stub


for name, words in (("the commit's tree", ("ls-tree",)), ("the doc's text", (":" + FIRE,))):
    with patch.object(f, "git", failing(*words)):
        case("%s does not read: for now" % name, said(lambda: f.source(wt, ("shiprepo", FIRE, "S3"))).split(":")[0], "Unread")
for name, word in (("the carry folder", "/carry/"), ("a carry file", "S3-from-S2.md")):
    with patch.object(f, "git", failing(word)):
        case("%s does not read: for now, never a note without it" % name, said(lambda: q.note(wt, SCRATCH / "fire-brief.md")),
             "Unread: %s: its carry files did not read here" % FIRE)
with patch.object(q, "KEEL", SCRATCH / "no-keel"):
    case("keel does not run: for now", said(lambda: q.note(wt, SCRATCH / "fire-brief.md")).split(":")[0], "Unread")

print("  the size: the longer form at the cap, to the byte")
room = f.NOTE_MAX - len(fire("note", "shiprepo:%s S3" % FIRE, "--vendor")[1].encode())
for over in (0, 1):
    put(FULL + "x" * (room + over - 1 - 2 * ((room + over) // 200)) + "é" * ((room + over) // 200) + "\n", "padded, %d over" % over)
    rc, vendor = fire("note", "shiprepo:%s S3" % FIRE, "--vendor")
    if over:
        case("one byte past it: both forms refused for good", (rc, fire("note")[0], vendor.split(" bytes")[0]),
             (9, 9, "shiprepo:%s: the note for S3 is %d" % (FIRE, f.NOTE_MAX + 1)))
        ROUND = "\n## Fix round 2026-12-04\n\nReview: landing codex %s\n" % ("a" * 40)
        case("  a vendor's landing review round, which is given no such note, is not", fire(
            "note", "shiprepo:%s S3" % FIRE, "--vendor", more=ROUND), (0, ""))
        rc, note = fire("note", more=ROUND)
        case("  nor one a Claude run takes, told where the doc is and what not to do", (
            rc, "S3 of shiprepo:%s (commit %s " % (FIRE, git(pusher, "rev-parse", "HEAD").strip()) in note,
            "no `dispatch --next` for one and no `dispatch --ship`" in note, "xxx" in note,
            "neither is given here (the notes are the `carry:` lines under its entry and %sS3-from-S*.md there)" % CARRY in note),
             (0, True, True, False, True))
        case("  but still where the doc has no such step", fire("note", "shiprepo:%s S9" % FIRE, more=ROUND)[0], 9)
    else:
        case("at it: both forms are given", (rc, fire("note")[0], len(vendor.encode())), (0, 0, f.NOTE_MAX))
        case("  a Claude run's landing review round too", fire("note", more="\n## Fix round 2026-12-04\n\nReview: landing codex "
             + "a" * 40 + "\n"), fire("note"))

print("  what the doc says of the step at its fire")
SELF, OPEN = (q.WAITS_SELF, "S3 (done)"), (q.WAITS_OPEN, "S2 (wip)")
put(doc().replace("after: S1 · lines: 400 · status: not started\n  - carry", "after: S1 · lines: 400 · status: done 2026-12-03 "
                  "claude/z\n  - carry"), "S3 done elsewhere")
case("stamped done there", fire("waits"), SELF)
put(doc(two="wip 2026-12-03 claude/z", after="S2"), "S2 part done")
case("a predecessor stamped part done", fire("waits"), OPEN)
put(doc(answer="neither of these roads", after="D1"), "an answer that picks none")
rc, reason = fire("waits")
case("an answer that picks no listed option, as keel reads it in the doc's own clone",
     (rc, reason.startswith("shiprepo:%s S3 is held on an answer that picks no listed option — waits on D1 — " % FIRE)), (9, True))
(SHIPREPO / FIRE).unlink()
(SHIPREPO / "docs/fire-old.md").write_text(doc(answer="A", after="D1"), encoding="utf-8")
(SHIPREPO / FIRE).symlink_to("fire-old.md")
case("  whatever a link at its path in that clone's checkout leads to", fire("waits"), (rc, reason))
(SHIPREPO / FIRE).unlink()
(SHIPREPO / "docs/fire-old.md").unlink()
(SHIPREPO / FIRE).write_text("a dirty copy\n")
put(doc(answer="A", after="D1"), "an answer that picks one")
case("one that picks starts", fire("waits"), (0, ""))
shim = SCRATCH / "far-git"   # a git that does not answer keel's walk of the doc's history
shim.mkdir()
(shim / "git").write_text("#!/bin/sh\ncase \"$*\" in *\"$NO_GIT\"*) exit 128;; esac\nexec '%s' \"$@\"\n" % shutil.which("git"))
(shim / "git").chmod(0o755)
LOG, PICKS = "log --first-parent", ("a step after an answer that picks", doc(answer="A", after="D1"), 0)
for (name, text, rc), call, word in ((("a split step with no design pass", doc() + "\n## Split from S1 into S3\n\nWhat S1 left.\n", 9),
                                      LOG, "history"), (PICKS, LOG, "history"), (PICKS, "cat-file --batch", "cat-file failed")):
    put(text + "<!-- %s -->\n" % call, name + ", " + call)
    plain = fire("waits")[0]
    with patch.dict(os.environ, PATH="%s:%s" % (shim, os.environ["PATH"]), NO_GIT=call):
        unread, reason = fire("waits")
    case("%s: %d; a `git %s` that fails just then: for now" % (name, rc, call), (plain, unread, word in reason or reason), (rc, 8, True))
put(doc() + "\n" + HELD % "A" + HELD.replace("## Decisions", "## More") % "A", "D1 twice")
got = [fire("note"), fire("waits")]
case("a doc keel refuses to parse: for good, in keel's words", ([rc for rc, _ in got], [": memo: D1 appears twice" in x for _, x in got]),
     ([9, 9], [True, True]))
torn = SCRATCH / "torn-keel"
torn.write_text("def (\n", encoding="utf-8")
os.environ["SHIP_KEEL"] = str(torn)
got = [fire("note"), fire("waits")]
del os.environ["SHIP_KEEL"]
case("a keel no python here can read is this host's failure, never the doc's", [rc for rc, _ in got], [8, 8])
shutil.rmtree(SHIPREPO / FIRE[:-3])
(SHIPREPO / FIRE).unlink()

print("  the two briefs, committed by the real `pickup seed`, F holding a doc of its own at that path (S3)")
put(doc(two="not started"), "the doc, S2 open")
git(SHIPREPO, "fetch", "-q", "origin")
git(SHIPREPO, "worktree", "prune")
S2 = "claude/laptop/2026-12-03-fire-s2"
HEAD = {"repo": str(SHIPREPO), "doc": FIRE, "main": "main", "slug": "fire"}
ROW = {"id": "S3", "what": "part 3", "tier": "sr-worker", "waits": [("S2", S2)], "topic": "fire-s3"}
WORD = ("shiprepo", FIRE, "S3")


def seeded(repo, topic, text):
    """The branch the real `pickup seed` makes in REPO of TEXT, and the brief it committed, or what it said."""
    given = SCRATCH / "fire-seed.md"
    given.write_text(text, encoding="utf-8")
    ran = subprocess.run([str(BIN / "pickup"), "seed", topic, "--file", str(given), "--repo", str(repo), "--no-start",
                          "--no-blueprint", "--no-route", "--base-origin"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    branch = next((x.split()[1] for x in ran.stdout.splitlines() if x.startswith("seeded claude/")), None)
    if not branch:
        return None, ran.stdout[-300:] + ran.stderr[-600:]
    return branch, q.briefs_at(repo, "refs/remotes/origin/" + branch, topic)[-1]


def worked(text):
    """The steps a seeded brief's own `Work:` header names, and the brief below it."""
    head, _, rest = (text or "").partition("\n")
    return (json.loads(head[len("Work: "):])["members"], rest) if head.startswith("Work: ") else (None, text)


sent = f.build_brief(HEAD, ROW)
build, kept = seeded(far, "fire-s3", sent)
case("the build's is seeded in F as written, no absolute path in it", (*worked(kept), str(SCRATCH) in kept), (["shiprepo:%s#S3" % FIRE], sent, False))
case("  its Ship: word is the crossing's, and no reader takes F's own doc for its step", (
    f.ship_word(q.brief_ship(kept)), q._brief_steps(kept, FIRE), q.brief_built(kept)), (WORD, set(), None))
case("  it waits on its predecessor's branch in R", f.landed.brief_afters(
    [x for x in kept.splitlines() if x.startswith("After: ")][0], str(far)), ["shiprepo:" + S2])
bare = f.build_brief(HEAD, dict(ROW, tier="", waits=[]))
case("  with no tier and no wait, neither line", [x for x in bare.splitlines() if x.startswith(("Tier:", "After:"))], [])
sent = f.return_brief(HEAD, ROW, "farrepo", build)
back, kept = seeded(SHIPREPO, "fire-s3", sent)
case("the return's is seeded in R as written", worked(kept), ([FIRE + "#S3"], sent))
case("  it is the step's row there, naming its build and waiting on it alone", (
    q._brief_steps(kept, FIRE), q.brief_built(kept), f.landed.brief_afters("\n".join(
        x for x in kept.splitlines() if x.startswith("After: ")), str(SHIPREPO))), ({"S3"}, "farrepo:" + build, ["farrepo:" + build]))
for text, want in (("Built in: `farrepo:claude/x/y`\n", "farrepo:claude/x/y"), ("- **Built in:** farrepo:claude/x/y (S3)\n",
                   "farrepo:claude/x/y"), ("Built in:\nTier: worker\n", ""), ("    Built in: a:claude/x\n", None),
                   ("```\nBuilt in: a:claude/x\n```\n", None), ("It was Built in: a\n", None)):
    case("  %r reads %r" % (text, want), q.brief_built(text), want)

print("  the tier: each brief's own line, never the doc's at that path (R13)")
gate = f.landed._mod("review_gate", BIN.parents[1] / "wharf/bin/review-gate")
STEP3 = LINE % (3, 3, "S1", "not started")
put(doc(two="not started").replace(STEP3, STEP3.replace("`worker`", "`principal-worker`")), "S3 principal in the doc")
push(far, {FIRE: FAR.replace("`worker`", "`principal-worker`")}, "a principal step in F's own doc")
for repo, name in ((far, build), (SHIPREPO, back)):
    git(repo, "fetch", "-q", "origin")
    at = SCRATCH / ("tier-" + repo.name)
    git(repo, "worktree", "add", "-q", at, name)
    git(at, "merge", "-q", "--no-edit", "origin/main")
    brief = next((at / "docs/handoff").glob("*-fire-s3.md"))
    case("%s's: the fire and review-gate's reader both take the brief's line" % repo.name, (
        q.fired(at, brief), gate.principal_brief(str(at), "origin/main")), (None, None))
    text = brief.read_text(encoding="utf-8")
    case("  where the same brief with neither word follows the doc there", q.ship_tier("\n".join(
        x for x in text.replace("Ship: shiprepo:", "Ship: ").splitlines() if not x.startswith("Built in:")),
        lambda d, at=at: (at / d).read_text(encoding="utf-8")), "principal-worker")
    git(repo, "worktree", "remove", "--force", at)

print("  the finder: a build is one by the return's Built in: line, or by the exact Ship: word alone (R8)")
OTHER = "claude/desk/2026-12-04-fire-s3"


def entry(branch, state="queued", **more):
    return dict({"repo": str(far), "branch": branch, "topic": "fire-s3", "state": state}, **more)


def found(*entries, built="", word=WORD, topic="fire-s3"):
    return q.find_build(far, word, topic, list(entries), built)[:2]


def branch_of(name, files, message="Seed: x"):
    """A branch of F's origin at main with FILES committed on it, fetched."""
    at = SCRATCH / "far-branch"
    git(far, "worktree", "add", "-q", "--detach", at, "origin/main")
    for path, text in files.items():
        (at / path).parent.mkdir(parents=True, exist_ok=True)
        (at / path).write_text(text, encoding="utf-8")
    git(at, "add", "-A")
    git(at, "commit", "-qm", message)
    git(at, "push", "-q", "origin", "HEAD:refs/heads/" + name)
    git(far, "worktree", "remove", "--force", at)
    git(far, "fetch", "-q", "origin")


BRIEF = "docs/handoff/2026-12-04-fire-s3.md"
case("nothing of the topic", found(topic="fire-s4", word=WORD[:2] + ("S4",)), ("none", None))
case("a finished entry alone", found(entry(OTHER, "ended", topic="fire-s4"), topic="fire-s4"), ("finished", OTHER))
case("the exact word on an open seed", found(), ("seed", build))
case("  with its entry", found(entry(build)), ("moving", build))
case("  a parked ledger job's too", found(entry(build, "parked", job_id="j1")), ("moving", build))
case("  a cancelled one, or a plain one ended, is none", found(entry(build, "ended", job_id="j1", outcome="cancelled"),
                                                             entry(build, "ended")), ("seed", build))
case("  a landed finish's tombstone is no live entry", (found(entry(OTHER, "ended", job_id="j1", kind="finish", outcome="launched",
     topic="fire-s4"), topic="fire-s4"), found(entry(build, "ended", job_id="j1", kind="finish", outcome="launched"), built=build)),
     (("finished", OTHER), ("seed", build)))
case("  another project's of the same topic is not read", found(entry(OTHER, repo=str(SHIPREPO))), ("seed", build))
case("an entry whose branch no brief proves holds, beside a proved build", found(entry(OTHER)), ("unproved", OTHER))
for word in (("shiprepo", FIRE, "S2"), ("shiprepo", "docs/fire-2026-12-02.md", "S3"), ("plainrepo", FIRE, "S3")):
    case("a brief of %s:%s %s is no build of this step" % word, found(word=word), ("unproved", build))
branch_of(OTHER, {BRIEF: "# Fire S3, by hand\nTask: build S3 of shiprepo %s\n" % FIRE})
state, name, why = q.find_build(far, WORD, "fire-s3", [], "")
case("a hand-made branch of the topic holds, named with the line its brief lacks", (state, name, "no `Ship: shiprepo:%s S3` line"
     % FIRE in why), ("unproved", OTHER, True))
case("  but not where the return names its build", found(built=build), ("seed", build))
branch_of("claude/desk/2026-12-05-fire-s3", {BRIEF: f.build_brief(HEAD, ROW)})
git(far, "push", "-q", "origin", ":" + OTHER)
git(far, "fetch", "-q", "--prune", "origin")
SECOND = "claude/desk/2026-12-05-fire-s3"
case("of two proved builds the queue's entry names the one", (found(entry(build)), found(entry(SECOND))), (
    ("moving", build), ("moving", SECOND)))
git(far, "push", "-q", "origin", ":" + SECOND)
git(far, "fetch", "-q", "--prune", "origin")
receipt = {"receipt": {"branch": OTHER, "brief_path": BRIEF, "intent": f.build_brief(HEAD, ROW)}}
branch_of(OTHER, {"lib/x.py": "x = 1\n"}, "the work")
(SCRATCH / "intent.json").write_text(json.dumps(receipt), encoding="utf-8")
blob = git(far, "hash-object", "-w", SCRATCH / "intent.json").strip()
tree = subprocess.run(["git", "-C", str(far), "mktree"], input="100644 blob %s\tintent.json\n" % blob, check=True,
                      capture_output=True, text=True).stdout.strip()
git(far, "update-ref", "refs/build-intent-origin/" + OTHER, git(far, "commit-tree", "-m", "intent", tree).strip())
case("a build whose brief preparation removed is proved by its saved intent, and its work is moving", found(built="") if not git(
    far, "push", "-q", "origin", ":" + build) and not git(far, "update-ref", "-d", "refs/heads/" + build) and not git(
        far, "fetch", "-q", "--prune", "origin") else None, ("moving", OTHER))
with patch.object(q, "landed_verdict", return_value="landed"):
    case("one that landed, its branch still open", found(), ("landed", OTHER))
for verdict, want in (("gone", "gone"), ("unknown", "unknown"), ("waiting", "unknown"), ("landed", "landed")):
    with patch.object(q, "landed_verdict", return_value=verdict):
        case("the return's build with no ref left, landed.py reads %s" % verdict, found(built=build), (want, build))
git(far, "push", "-q", "origin", ":" + OTHER)
git(far, "fetch", "-q", "--prune", "origin")

print("  the return's note: what the build left on F's origin/main, and the stamp")
at = SCRATCH / "fire-return"
git(SHIPREPO, "worktree", "add", "-q", at, back)
brief, LEFT = next((at / "docs/handoff").glob("*-fire-s3.md")), "docs/ship-carry/fire-2026-12-03/"


def returned(*flags, more="", built=""):
    given = SCRATCH / "return-brief.md"
    text = brief.read_text(encoding="utf-8")
    given.write_text((text.replace("Built in: farrepo:" + build, "Built in: " + built) if built else text) + more, encoding="utf-8")
    ran = subprocess.run([sys.executable, str(BIN / "shipqueue.py"), "note", str(at), str(given), *flags],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return ran.returncode, ran.stdout.rstrip("\n")


rc, note = returned()
case("no carry file is a plain note", (rc, "It left no carry file under %s there" % LEFT in note, "=====" in note), (0, True, False))
STAMP = "python3 %s step %s S3 done --branch %s --note 'built in farrepo:%s' --stamp" % (q.KEEL, FIRE, back, build)
for text in ("S3 was built in the farrepo repo on %s, which has landed there" % build, "build nothing of it here", "`%s`" % STAMP,
             "run `dispatch --ship %s` once more" % FIRE):
    case("  it says: %s" % text[:60].replace(str(q.KEEL), "<keel>"), text in note, True)
rc, vendor = returned("--vendor")
case("the vendor form: the same with no --ship to run, and the hand-over sentence", (
    rc, "`%s`" % STAMP in vendor, "dispatch --ship %s" % FIRE in vendor, "S3 is this branch's last step" in vendor), (0, True, False, True))
push(far, {LEFT + "S10-from-S3.md": "ten\n", LEFT + "S4-from-S3.md": "the table\nis `t`\n", LEFT + "S4-from-S2.md": "S2's\n",
           LEFT + "README.md": "none\n", "docs/ship-carry/other/S4-from-S3.md": "another doc's\n"}, "carries")
sha = git(far, "rev-parse", "HEAD").strip()
git(far, "update-ref", "refs/remotes/origin/main", "HEAD~1")
rc, note = returned()
case("each file this step left for a later one, by its number, as F's origin holds it now", [
    x for x in note.splitlines() if x.startswith("=====")], ["===== docs/fire-2026-12-03/carry/%s-from-S3.md: %s =====" % (n, x)
                                                            for n in ("S4", "S10") for x in ("begins", "ends")])
case("  its text whole, the commit named", ("begins =====\nthe table\nis `t`\n=====" in note, "read at %s" % sha in note), (True, True))
ROUND = "\n## Fix round 2026-12-04\n\nReview: landing codex %s\n" % ("a" * 40)
PLAIN = "\n## Fix round 2026-12-04\n\nS4 names no table.\n"
CUT = "\n## Continue from here (requeued from buildbox)\n\nIts commits stand.\n"
gone.rename(ORIGINS / "moved.git")
unread, landing = returned(), [returned("--vendor", more=x) for x in (ROUND, PLAIN, PLAIN + CUT)]
own_round = [returned("--vendor", more=x, built=y) for x, y in ((ROUND, ""), (ROUND, "farrepo"))]
(ORIGINS / "moved.git").rename(gone)
case("an F that does not fetch: for now, whatever an older fetch left", (unread[0], unread[1].startswith(
    "project farrepo: its origin/main did not fetch here: ")), (8, True))
case("  a fix round's alike, a vendor's, a plain one or a cut one: the run before it may have missed a file", [
    rc for rc, _ in landing], [0, 8, 8])
case("  a vendor's landing review round reads nothing there and is handed nothing: it builds nothing, and holds on nothing", (
    own_round[0][0], "=====" in own_round[0][1], "built in the farrepo repo on %s: build nothing" % build in own_round[0][1],
    "fixed under %s." % CARRY in own_round[0][1], own_round[1][0]), (0, False, True, True, 9))
case("  given what the branch lacks once F reads", [
    (rc, "S4-from-S3.md: begins" in x, "`%s`" % STAMP in x, "A finding on a carry file is fixed under %s." % CARRY in x) for rc, x in (
        returned("--vendor", more=y) for y in (PLAIN, PLAIN + CUT))], [(0, True, True, True)] * 2)
case("  a first run cut and handed back is given them again", "S4-from-S3.md: begins" in returned(more=CUT)[1], True)
with patch.object(f, "git", failing("S4-from-S3.md")):
    case("a carry file that does not read: for now, never a note without it", said(lambda: q.note(at, brief)),
         "Unread: project farrepo: the carry files S3's build left did not read here")
for line, want in (("Built in: Python 3.9, stdlib only", None), ("Built in: Python (3.9), stdlib only", None), ("- Built in: farrepo:claude/x/y — landed", "farrepo:claude/x/y"), ("Built in: farrepo:claude/x/y.", "farrepo:claude/x/y"),
                   ("Built in: 3 parts: a, b\nBuilt in: `farrepo:claude/x/y` (landed)", "farrepo:claude/x/y"), ("Built in:", "")):
    case("`%s` is read as %r" % (line.splitlines()[0], want), q.brief_built("Ship: x S1\n%s\nmore\n" % line), want)
for line, word in (("farrepo: claude/x/y", "farrepo:"), ("farrepo claude/x/y", "farrepo"), ("claude/x/y — landed there", "claude/x/y")):
    case("`Built in: %s`, misspelled: for good, never read as prose" % line, returned(built=line), (
        9, "Built in: %s names no build: another project's branch is spelled F:claude/…" % word))
TWO = "Ship: shiprepo:%s S3\nBuilt in: farrepo:claude/x/y\n" % FIRE
case("a brief with both lines is a build, whose doc is no carry file to bring home", (q.returns(TWO), q.unhomed(
    at, TWO, "===== a at b: begins =====\nx\n===== a at b: ends =====")), (False, []))
for more in ("", ROUND, PLAIN):
    given = SCRATCH / "return-lost.md"
    given.write_text(brief.read_text(encoding="utf-8").replace("Built in: farrepo:%s\n" % build, "") + more, encoding="utf-8")
    case("a return's later brief that lost its Built in: line%s: for good, never told to build the step here" % (", a fix round" * bool(more)),
         said(lambda: q.note(at, given)), "Final: S3 of %s was built in another project, but the brief carries no `Built in: farrepo:%s` "
         "line: add it beside its Ship: line, commit it, and dispatch the branch again" % (FIRE, build))
for spelled in ("./" + FIRE, str(at / FIRE)):
    given.write_text(brief.read_text(encoding="utf-8").replace("Built in: farrepo:%s\n" % build, "").replace(
        "Ship: %s S3" % FIRE, "Ship: %s S3" % spelled), encoding="utf-8")
    case("  its doc spelled %s alike" % spelled.replace(str(at), "<this checkout>"), said(lambda: q.note(at, given)).split(":")[0], "Final")
for word in ("nowhere", "claude/x/y", "nest/inner:claude/x/y", "`"):
    case("`Built in: %s`: for good, never a run told to build the step here" % word, returned(built=word), (
        9, "Built in: %s names no build: another project's branch is spelled F:claude/…" % (word.strip("`") or "(nothing)")))
registry(sealed("farrepo"))
case("scopes apart since the ship: for good", returned()[0], 9)
registry({"repos": {}, "scopes": {}})
at_bytes = SCRATCH / "far-bytes"
git(far, "worktree", "add", "-q", "--detach", at_bytes, "origin/main")
(at_bytes / LEFT / "S7-from-S3.md").write_bytes(b"caf\xe9\n")
(at_bytes / LEFT / "S8-from-S3.md").write_bytes(b"one\r\ntwo\r\n")
git(at_bytes, "add", "-A")
git(at_bytes, "commit", "-qm", "bytes")
git(at_bytes, "push", "-q", "origin", "HEAD:refs/heads/main")
git(far, "worktree", "remove", "--force", at_bytes)
rc, note = returned()
case("one that is no UTF-8 text is named by path and commit, never handed over changed", (
    rc, "S7-from-S3.md: begins" in note, "not UTF-8 text: %sS7-from-S3.md, in the farrepo repo at " % LEFT in note, "\ufffd" in note,
    "S8-from-S3.md: begins =====\none\ntwo\n=====" in note), (0, False, True, False, True))
git(far, "fetch", "-q", "origin")
git(far, "merge", "-q", "--ff-only", "origin/main")
push(far, {LEFT + "S7-from-S3.md": "seven\n"}, "text again")
push(far, {LEFT + "S5-from-S3.md": "x" * f.NOTE_MAX, LEFT + "S6-from-S3.md": "é" * (f.NOTE_MAX // 3)}, "carries past the cap")
rc, note = returned()
rc2, vendor = returned("--vendor")
case("past the cap the largest is named by path and commit, the rest given, and it stamps", (
    rc, "%sS5-from-S3.md, in the farrepo repo at %s" % (LEFT, git(far, "rev-parse", "HEAD").strip()) in note, "stamp the step all the "
    "same" in note, "S4-from-S3.md: begins" in note, "S6-from-S3.md: begins" in note, len(note.encode()) <= f.NOTE_MAX), (0,) + (True,) * 5)
case("  the vendor form holds the same files", (rc2, "S6-from-S3.md: begins" in vendor, "xxx" in vendor), (0, True, False))
tip = git(at, "rev-parse", "HEAD").strip()
push(pusher, {CARRY + "S10-from-S3.md": "an older ten\n"}, "main's own copy of one")
git(at, "fetch", "-q", "origin")
git(at, "merge", "-q", "--no-edit", "origin/main")
for name in ("S4", "S5"):
    (at / CARRY / ("%s-from-S3.md" % name)).write_text("mended\n", encoding="utf-8")
git(at, "add", "-A")
git(at, "commit", "-qm", "brought home, then mended")
HELD = "an earlier run of this branch committed %sS4-from-S3.md, %sS5-from-S3.md: keep each as the branch has it" % (CARRY, CARRY)
for name, args in (("again", {}), ("again after a cut", {"more": CUT})):
    for flags in ((), ("--vendor",)):
        rc, note = returned(*flags, **args)
        case("dispatched %s, a file the branch committed is named and never given over its mend, one past the cap too%s" % (
            name, " (vendor)" * len(flags)), (rc, HELD in note, "the table" in note, "Not given here" in note, "`%s`" % STAMP in note), (
                0, True, False, False, True))
rc, note = returned(more=PLAIN)
case("  a fix round keeps what the branch committed, and is given the one its first run missed", (
    rc, HELD in note, sorted(f.handed(note)), sorted(q.unhomed(at, brief.read_text(encoding="utf-8") + PLAIN, note))), (
        0, True, *[[CARRY + "%s-from-S3.md" % n for n in ("S10", "S6", "S7", "S8")]] * 2))
rc, note = returned()
case("  main's older copy of another is no work of this branch: the build's is given", "S10-from-S3.md: begins =====\nten\n" in note, True)
case("  nor is that copy the file brought home", (f.handed(note)[CARRY + "S10-from-S3.md"], q.only_stamps(at, brief.read_text(
    encoding="utf-8"), note)), ("ten", False))
case("  a marker line quoted in a carry file is that file's text", f.handed(
    "===== a: begins =====\n===== b: begins =====\nx\n===== a: ends ====="), {"a": "===== b: begins =====\nx"})
git(at, "rm", "-q", CARRY + "S4-from-S3.md")
git(at, "commit", "-qm", "taken out again")
for flags in ((), ("--vendor",)):
    rc, note = returned(*flags)
    case("  one the branch committed and then removed is named so, never handed again%s" % (" (vendor)" * len(flags)), (
        rc, "removed %sS4-from-S3.md: do not commit it again" % CARRY in note, "S4-from-S3.md: begins" in note), (0, True, False))
whole = git(at, "rev-parse", "HEAD").strip()
git(at, "branch", "-f", back + "-raw", whole)
git(at, "reset", "-q", "--soft", "origin/main")
git(at, "commit", "-qm", "curated")
rc, note = returned()
case("  and still once a preparation squashed the branch, its backup beside it", (
    rc, "removed %sS4-from-S3.md: do not commit it again" % CARRY in note, "S4-from-S3.md: begins" in note, q.unhomed(at, brief.read_text(
        encoding="utf-8"), "===== {0}: begins =====\nx\n===== {0}: ends =====".format(CARRY + "S4-from-S3.md"))), (0, True, False, []))
git(at, "branch", "-D", back + "-raw")
git(at, "reset", "-q", "--hard", whole)
FULL_NOTE = "".join("===== {0}: begins =====\n{1}\n===== {0}: ends =====\n".format(CARRY + n, t) for n, t in (
    ("S4-from-S3.md", "removed since"), ("S5-from-S3.md", "mended since"), ("S10-from-S3.md", "ten"), ("S6-from-S3.md", "six")))
case("  what did not come home: main's older copy and one with no file, never a mended or a removed one", q.unhomed(at, brief.read_text(
    encoding="utf-8"), FULL_NOTE), [CARRY + "S10-from-S3.md", CARRY + "S6-from-S3.md"])
for verb in ("log", "ls-tree"):
    with patch.object(f, "git", failing(verb)), patch.object(f, "left_carries", return_value={LEFT + "S4-from-S3.md": "x"}):
        case("  a branch that does not read (%s): for now, never as one that committed or removed something" % verb, said(
            lambda: q.note(at, brief)).split(":")[0], "Unread")
git(at, "reset", "-q", "--hard", tip)
git(at, "commit", "-q", "--allow-empty", "-m", "its own")
git(at, "merge", "-q", "--no-commit", "--no-ff", "origin/main")
(at / CARRY).mkdir(parents=True, exist_ok=True)
(at / CARRY / "S4-from-S3.md").write_text("mended\n", encoding="utf-8")
git(at, "add", "-A")
git(at, "commit", "-qm", "over a half merge")
case("  one committed over a half merge is the branch's own too, and main's merged copy is not", (
    len(git(at, "log", "-1", "--format=%P").split()), f.brought(at, [CARRY + "S4-from-S3.md", CARRY + "S10-from-S3.md"])), (
        2, {CARRY + "S4-from-S3.md": True}))
git(at, "reset", "-q", "--hard", tip)

print("  --next on either branch: nothing scheduled, or the rest of the step with every line its run needs")


def guard(repo, ref, *flags):
    ran = subprocess.run([sys.executable, str(BIN / "shipqueue.py"), "next-guard", str(repo), ref, "fire-s3", *flags],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return ran.returncode, ran.stdout


def rest(text):
    """The return's branch with TEXT as its newest brief, the seed's own replaced."""
    brief.write_text(text, encoding="utf-8")
    git(at, "add", "-A")
    git(at, "commit", "-qm", "the rest")


seed = git(at, "rev-parse", "HEAD:" + str(brief.relative_to(at))).strip()
ref, own = "refs/heads/" + back, brief.read_text(encoding="utf-8")
case("a return's own brief, read again by its run", guard(SHIPREPO, ref, "--started", seed)[0], q.NEXT_SHIP)
lacks = "".join(x for x in own.splitlines(True) if not x.startswith("Built in:")) + "The rest.\n"
rest(lacks)
rc, said_ = guard(SHIPREPO, ref, "--started", seed)
case("the rest of a return with no Built in: line is refused, the line named", (rc, "`Built in: farrepo:%s`" % build in said_),
     (q.NEXT_REFUSE, True))
case("  at its fire too, the seed rewritten in place with no backup of it", said(lambda: q.note(at, brief)).split(":")[0], "Final")
git(at, "checkout", "-q", "--detach")   # the seed curated away, as on a host that never prepared the branch: its intent alone says
git(SHIPREPO, "branch", "-f", back, "origin/main")
git(at, "checkout", "-q", back)
brief.parent.mkdir(parents=True, exist_ok=True)
rest(lacks)
case("  no brief of it here or published: an ordinary step", q.lost_built(at, (FIRE, "S3")), "")
(SCRATCH / "intent.json").write_text(json.dumps({"receipt": {"branch": back, "brief_path": str(brief.relative_to(at)), "intent": own}}),
                                     encoding="utf-8")
blob = git(at, "hash-object", "-w", SCRATCH / "intent.json").strip()
tree = subprocess.run(["git", "-C", str(at), "mktree"], input="100644 blob %s\tintent.json\n" % blob, check=True,
                      capture_output=True, text=True).stdout.strip()
git(at, "push", "-q", "origin", "%s:refs/build-intent/%s" % (git(at, "commit-tree", "-m", "intent", tree).strip(), back))
case("  its published intent names the build on a host that holds neither the seed nor a backup", (
    said(lambda: q.note(at, brief)).startswith("Final: S3 of %s was built in another project" % FIRE), guard(SHIPREPO, ref, "--started", "")[0]),
     (True, q.NEXT_REFUSE))
with patch.object(q, "git", wraps=q.git) as asked:
    case("  and a branch of no build-intent's name asks origin nothing", (q.run_built(str(at), "HEAD", "fire-s3", "", (FIRE, "S3")), [
        c for c in asked.call_args_list if "fetch" in c.args]), ("", []))
git(at, "push", "-q", "origin", ":refs/build-intent/" + back)
rest(own + "The rest.\n")
case("  and scheduled with it", guard(SHIPREPO, ref, "--started", seed)[0], q.NEXT_NOT)
branch_of(build, {"docs/handoff/2026-12-09-fire-s3.md": "# next\nSteps: S4 of %s\n" % FIRE})
rc, said_ = guard(far, "refs/remotes/origin/" + build, "--ship", "shiprepo:%s S3 refs/remotes/origin/%s" % (FIRE, build))
case("a build is told where its carries go, and no command that cannot run from there", (
    rc, "docs/ship-carry/fire-2026-12-03/<that step>-from-S3.md" in said_, "dispatch --ship" in said_), (q.NEXT_SHIP, True, False))
git(SHIPREPO, "worktree", "remove", "--force", at)
print("foreign: %s" % ("%d failed" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)

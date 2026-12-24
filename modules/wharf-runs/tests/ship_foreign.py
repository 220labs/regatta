#!/usr/bin/env python3
"""ship-other-project-redo's cases that need no fire: which clones a step of a ship may be built in (shipforeign.admit),
the crossing that reads one (shipforeign.cross), the `Ship: R:<path>` word, the hold each names in the plan (S1), and
what a build there is told and judged by (S2: shipqueue.py's `note` and `waits`; the fires are ship_foreign_fire.py's).
test_ship.sh builds
the scratch HOME, its `shiprepo` and the stand-in names, then runs this:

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

print("  the plan: each foreign step held as before, its reason named")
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
WHY = ["project farrepo, not shiprepo", TWO, "project norepo has no clone in the projects folder",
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
             "name in your closing reply what later steps of that doc must know", "no `dispatch --next` for one and no `dispatch --ship`"):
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
    with patch.object(q, "git", failing(word)):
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
print("foreign: %s" % ("%d failed" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)

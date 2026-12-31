"""What the suites of a ship with a step in another project share (ship_foreign_plan.py, ship_foreign_repair.py): three clones
of a suite's own under the scratch projects folder, a stand-in dispatch that keeps a queue in a file and may refuse a put, and
the real shipqueue.py and `pickup seed`. A suite imports it as it starts, its own arguments BIN SCRATCH SHIPREPO."""
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

BIN, SCRATCH, SHIPREPO = (Path(a).resolve() for a in sys.argv[1:4])
TAG = Path(sys.argv[0]).stem.rsplit("_", 1)[-1]   # plan or repair: two suites may share one scratch folder, at once
NAMES = [("" if TAG == "plan" else TAG) + n for n in ("docrepo", "buildrepo", "restrepo")]
sys.path.insert(0, str(BIN))
import shipforeign as f  # noqa: E402
import shipqueue as q  # noqa: E402

PROJECTS, ORIGINS, STANDIN, PICKUP = SHIPREPO.parent, SCRATCH / (TAG + "-origins"), SCRATCH / (TAG + "-dispatch"), SCRATCH / (TAG + "-pickup")
QUEUE, PUTS, NOT = SCRATCH / (TAG + "-queue.json"), SCRATCH / (TAG + "-puts"), SCRATCH / (TAG + "-refused")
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


def over(what):
    """The suite WHAT's last line, and its exit."""
    print("%s: %s" % (what, "%d failed" % fails if fails else "all passed"))
    sys.exit(1 if fails else 0)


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
    at = SCRATCH / (TAG + "-branch")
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
NOT.write_text("")
registry = SCRATCH / (TAG + "-repos.json")
registry.write_text('{"repos": {}, "scopes": {}}')
os.environ["CLAUDE_REPOS_JSON"] = str(registry)
for var in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED"):
    os.environ.pop(var, None)
R, F, G = (clone(n) for n in NAMES)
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
parked = [e for e in d["entries"] if (e["repo"], e["branch"], e["state"]) == (repo, a[0], "parked")] if "--person" in a else []
for e in parked:   # the real put clears a person's park in place
    e.update(state="queued", park=None)
parked or d["entries"].append({"repo": repo, "branch": a[0], "topic": a[0].rsplit("/", 1)[-1][11:], "state": "queued",
                     "size_why": a[a.index("--size-why") + 1] if "--size-why" in a else None})
json.dump(d, open(put, "w"))
""" % (sys.executable, str(QUEUE), str(PUTS), str(NOT)))
PICKUP.write_text("#!/bin/sh\nhere=$(basename \"$6\"); case \"$*\" in *' --dry-run') real=dry;; *) real=seed;; esac\n"
                  "case \"$(cat '%s')\" in \"gate $here\"|\"$real $here\") echo 'pickup: no' >&2; exit 1;; esac\nexec '%s' \"$@\"\n"
                  % (NOT, BIN / "pickup"))
STANDIN.chmod(0o755)
PICKUP.chmod(0o755)

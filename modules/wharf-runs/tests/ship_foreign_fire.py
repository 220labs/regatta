#!/usr/bin/env python3
"""ship-other-project-redo S2's cases that need the real fire: a brief written by hand in one clone whose Ship: line names
another clone's doc (`Ship: R:<path> S<n>`), started by the real dispatch as a one-shot and as a claimed queue entry.
test_ship.sh builds the scratch HOME, its `shiprepo`, the stand-in claude and launchctl and the queue home, and
ship_foreign.py, run before this, the `farrepo` clone; then:

    ship_foreign_fire.py BIN SCRATCH SHIPREPO

Prints one line a case."""
import datetime
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

BIN, SCRATCH, SHIPREPO = (Path(a).resolve() for a in sys.argv[1:4])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(str(SCRATCH), "test_ship.sh")   # it moves the queue home's key aside: only ever its suite's own
sys.path.insert(0, str(BIN))
import shipforeign  # noqa: E402
FAR, ORIGIN = SHIPREPO.parent / "farrepo", SCRATCH / "origin.git"
DAY, DOC = datetime.date.today().isoformat(), "docs/afar-2026-12-04.md"
ARG_MAX, NOTE_MAX = 131072, 65536   # what Linux refuses as one argument; shipforeign's own cap, written again
LINE = "- **S%d — part %d** — a part · session `worker` | project `farrepo` | — · after: %s · lines: 400 · status: %s\n"
MORE = {}   # {topic: what its brief holds after the Ship: line}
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


def commit(repo, files, message, to):
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    git(repo, "push", "-q", "origin", "HEAD:" + to)


def doc(one="done 2026-12-04 claude/y", two="not started", extra=""):
    return ("# Afar (design, 2026-12-04)\n\n## Action plan\n\n" + LINE % (1, 1, "—", one) + LINE % (2, 2, "S1", two)
            + "  - carry: from S1: the table lives in lib/table.py\n" + extra)


def registry(scopes):
    path = SCRATCH / "afar-repos.json"
    path.write_text(json.dumps({"repos": {}, "scopes": scopes}), encoding="utf-8")
    os.environ["CLAUDE_REPOS_JSON"] = str(path)


def seed(topic, repo=FAR):
    """A branch of REPO, here and on its origin: by default the far clone's, whose brief points S2 at the other clone's
    doc; one MORE gives a whole brief for (a return's) holds that."""
    branch, at = "claude/laptop/%s-%s" % (DAY, topic), SCRATCH / ("afar-" + topic)
    git(repo, "fetch", "-q", "origin")
    git(repo, "worktree", "add", "-q", "-b", branch, at, "origin/main")
    commit(at, {"docs/handoff/%s-%s.md" % (DAY, topic): MORE[topic] if repo != FAR else "# afar S2, built here\nTask: build S2 of shiprepo %s\nTier: "
                "worker\nShip: shiprepo:%s S2 (queued whole)\n%s" % (DOC, DOC, MORE.get(topic, ""))}, "Seed: " + topic, branch)
    git(repo, "worktree", "remove", at)
    return branch


def started(run):
    """(RUN's output, what the stand-in claude was given or None): each argument and DISPATCH_SHIP_* value apart."""
    seen = SCRATCH / "afar-seen.json"
    if seen.exists():
        seen.unlink()
    out = run()
    return out, json.loads(seen.read_text()) if seen.exists() else None


def one_shot(topic, *flags, repo=FAR, **more):
    """TOPIC's branch fired as a one-shot, with no queue home: started()'s pair."""
    branch, log = seed(topic, repo), SCRATCH / ("afar-%s.log" % topic)

    def run():
        env = dict(os.environ, DISPATCH_LOG=str(log), DISPATCH_LABEL="org.example.claude.dispatch.%s.%s" % (repo.name, topic), **more)
        ran = subprocess.run([str(BIN / "dispatch"), branch, "--repo", str(repo), *flags], env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        return ran.stdout + (log.read_text(encoding="utf-8", errors="replace") if log.exists() else "")
    home, off = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/queue-repo", SCRATCH / "afar-queue-repo"
    home.rename(off)
    try:
        return started(run)
    finally:
        off.rename(home)


def fire(topic, repo=FAR):
    return one_shot(topic, "--headless", repo=repo)


def screened(topic, repo=FAR, held=DOC):
    """An interactive start in a stand-in screen that notes its script's mode and runs it: (the mode, what stands
    at the script's path after the end, whether the run was given HELD), or the dispatch's own words where no screen was started."""
    noted, stub = SCRATCH / "afar-runner", SCRATCH / "afar-screen"
    # once the script is gone, the topic's next run writes its own under the same name, which this run's end must leave
    stub.write_text("#!/bin/sh\n[ \"$1\" = -U ] || exit 0\nshift 3\n{ ls -l \"$2\" | cut -c1-10; echo \"$2\"; } > '%s'\n"
                    "( \"$@\"; n=0; while [ -e \"$2\" ] && [ $n -lt 200 ]; do sleep 0.05; n=$((n+1)); done\n"
                    "[ -e \"$2\" ] || echo next > \"$2\" ) > /dev/null 2>&1 &\n" % noted, encoding="utf-8")
    stub.chmod(0o755)
    if noted.exists():
        noted.unlink()
    out, seen = one_shot(topic, repo=repo, DISPATCH_SCREEN=str(stub), DISPATCH_OPEN="true", DISPATCH_YABAI="true",
                         DISPATCH_POLL="0.2", DISPATCH_START_WAIT="2")
    if not noted.exists():
        return out[-900:]
    mode, runner = noted.read_text(encoding="utf-8").splitlines()
    left = Path(runner)
    return mode, left.read_text(encoding="utf-8")[:40] if left.exists() else "nothing", held in max((seen or {"args": [""]})["args"], key=len)


def failed(out):
    return next((x for x in out.splitlines() if x.startswith("FAILED: ")), out[-600:])


claude = SCRATCH / "afar-claude"
claude.write_text("#!%s\nimport json, os, sys\njson.dump({'args': sys.argv[1:], 'env': {k: v for k, v in os.environ.items() "
                  "if k.startswith('DISPATCH_SHIP_')}}, open(%r, 'w'))\nprint('ok')\n"
                  % (sys.executable, str(SCRATCH / "afar-seen.json")))
claude.chmod(0o755)
os.environ["DISPATCH_CLAUDE"] = str(claude)
os.environ["DISPATCH_MAX_RUNS"] = "50"   # test_ship.sh's earlier claims still hold their slots
registry({})
pusher = SCRATCH / "afar-pusher"
subprocess.run(["git", "clone", "-q", str(ORIGIN), str(pusher)], check=True)
main_far = SCRATCH / "afar-main"
git(FAR, "fetch", "-q", "origin")
git(FAR, "worktree", "add", "-q", "--detach", main_far, "origin/main")
commit(main_far, {DOC: "# This repo's own doc, never the step's\n"}, "a doc of the same path here", "main")
git(FAR, "worktree", "remove", main_far)
git(FAR, "fetch", "-q", "origin")

print("  a step of another clone's doc, fired: the run is given the doc and the notes")
FULL = doc(extra="  - a part, with `$(this)`, \"that\" and 'the other'\n")
commit(pusher, {DOC: FULL}, "the doc", "main")
out, seen = fire("afar-s2")
prompt = max((seen or {"args": [""]})["args"], key=len)
case("the doc reaches the run whole, as its own repo's origin/main holds it", (FULL.rstrip("\n") in prompt, out[-600:] if seen is None
     else ""), (True, ""))
case("  its carry note too, and never this repo's doc of the same path",
     ("- from S1: the table lives in lib/table.py" in prompt, "This repo's own doc" in prompt), (True, False))
env = (seen or {"env": {}})["env"]
case("the session carries its ship marker, the doc's repo in it", env.get("DISPATCH_SHIP_DOC"),
     "shiprepo:%s S2 claude/laptop/%s-afar-s2" % (DOC, DAY))
case("  and the vendor road's note, the doc in it", (FULL.rstrip("\n") in env.get("DISPATCH_SHIP_NOTE", ""),
     "S2 is this branch's last step" in env.get("DISPATCH_SHIP_NOTE", "")), (True, True))

ran = subprocess.run([str(BIN / "dispatch"), "claude/laptop/%s-afar-s2" % DAY, "--repo", str(FAR), "--cancel"], capture_output=True,
                     text=True, stdin=subprocess.DEVNULL)
case("its cancel names the stamp to set, a command to run in the doc's clone",
     "(in shiprepo's clone: keel step %s S2 superseded --stamp)" % DOC in ran.stderr or ran.stderr[-600:], True)
case("an interactive start's script is this login's alone, gone once the run was given the doc, and the next run's stays",
     screened("afar-rc-s2"), ("-rw-------", "next\n", True))

print("  a note at the cap leaves dispatch's prompt under one argument's limit")
room = NOTE_MAX - len(env.get("DISPATCH_SHIP_NOTE", "").encode())
commit(pusher, {DOC: FULL + "x" * (room - 1) + "\n"}, "at the cap", "main")
out, seen = fire("afar-cap-s2")
sizes = [len(a.encode()) for a in (seen or {"args": []})["args"]]
note = (seen or {"env": {}})["env"].get("DISPATCH_SHIP_NOTE", "")
case("the run starts, its note at the cap to the byte", (len(note.encode()), seen is None and out[-600:]), (NOTE_MAX, False))
case("  its whole prompt over the note and under the limit", (max(sizes, default=0) > NOTE_MAX - 1000, max(sizes, default=0) < ARG_MAX),
     (True, True))
print("         (the prompt: %d bytes)" % max(sizes, default=0))
commit(pusher, {DOC: FULL + "x" * room + "\n"}, "one past", "main")
out, seen = fire("afar-past-s2")
case("one byte past it: refused for good, nothing started", (failed(out).split(" bytes")[0], seen),
     ("FAILED: refused for good, shiprepo:%s: the note for S2 is %d" % (DOC, NOTE_MAX + 1), None))

MORE["afar-round-s2"] = "\n## Fix round 2026-12-04\n\nReview: landing codex %s\n" % ("a" * 40)
out, seen = fire("afar-round-s2")
case("a landing review round, given no such note, is refused as Claude's alone, never for the doc's size", ("the note for S2" in out, failed(out)[:60], seen),
     (False, "FAILED: refused for good, docs/handoff/%s-afar-round" % DAY, None))

print("  judged against the doc at the fire")
commit(pusher, {DOC: doc(one="wip 2026-12-04 claude/y")}, "S1 part done", "main")
out, seen = fire("afar-wait-s2")
case("a predecessor stamped part done: refused for good", (failed(out), seen), (
    "FAILED: refused for good, shiprepo:%s S2 waits on S1 (wip), not finished in its doc though its branch landed; not "
    "running — finish or mark it, then dispatch claude/laptop/%s-afar-wait-s2 again" % (DOC, DAY), None))
commit(pusher, {DOC: doc(two="done 2026-12-04 claude/z")}, "S2 done elsewhere", "main")
out, seen = fire("afar-self-s2")
case("the step itself stamped done: refused for good", (failed(out), seen), (
    "FAILED: refused for good, shiprepo:%s S2 is stamped S2 (done) on origin's main already; not running — nothing to "
    "build" % DOC, None))

print("  the return, in the doc's own repo: given what its build left, it commits that and the stamp (S3)")
commit(pusher, {DOC: doc(extra="  - a part\n")}, "S2 open again", "main")
BUILD, LEFT, KEEL = "claude/laptop/%s-built-s2" % DAY, "docs/ship-carry/afar-2026-12-04/S3-from-S2.md", BIN.parents[1] / "keel/bin/keel"
git(FAR, "worktree", "add", "-q", main_far, "-b", BUILD, "origin/main")
commit(main_far, {LEFT: "the index is `i`,\nby name\n"}, "the build, landed", "main")
git(FAR, "worktree", "remove", main_far)
MORE["back-s2"] = MORE["back-rc-s2"] = MORE["back-crash-s2"] = MORE["back-unread-s2"] = shipforeign.return_brief(
    {"repo": str(SHIPREPO), "doc": DOC, "main": "main", "slug": "afar"}, {"id": "S2", "what": "part 2"}, "farrepo", BUILD)
out, seen = fire("back-s2", SHIPREPO)
prompt = max((seen or {"args": [""]})["args"], key=len)
AT = "docs/afar-2026-12-04/carry/S3-from-S2.md"
case("its run starts, handed the file the build left", ("===== {0}: begins =====\nthe index is `i`,\nby name\n===== {0}: ends =====".format(
    AT) in prompt, out[-600:] if seen is None else ""), (True, ""))
case("  never told to build the step", ("This branch builds S2" in prompt, "build nothing of it here" in prompt), (False, True))
case("  an interactive one's script, which holds that file, is this login's alone and gone too",
     screened("back-rc-s2", SHIPREPO, "the index is `i`"), ("-rw-------", "next\n", True))
at = next((Path(x[len("worktree "):]) for x in git(SHIPREPO, "worktree", "list", "--porcelain").splitlines()
           if x.startswith("worktree ") and x.endswith("back-s2")), None)
stamp = next((x for x in prompt.split("`") if x.startswith("python3 %s step %s S2 done " % (KEEL, DOC)) and "--note" in x), "false")


def gate():
    return subprocess.run([sys.executable, str(KEEL), "landing", str(at)], capture_output=True, text=True, stdin=subprocess.DEVNULL).returncode


git(at, "fetch", "-q", "origin")
before = gate()
(at / AT).parent.mkdir(parents=True, exist_ok=True)
(at / AT).write_text("the index is `i`,\nby name\n", encoding="utf-8")
ran = subprocess.run(["sh", "-c", stamp], cwd=at, capture_output=True, text=True, stdin=subprocess.DEVNULL)
git(at, "add", "-A")
git(at, "commit", "-qm", "S2 comes home")
case("keel's landing gate refuses the branch unstamped, and passes it once the note's own command stamped it", (
    before != 0, ran.returncode, gate()), (True, 0, 0))
case("  the stamp naming the build", "status: done %s claude/laptop/%s-back-s2 — built in farrepo:%s" % (DAY, DAY, BUILD) in (
    at / DOC).read_text(encoding="utf-8"), True)
git(SHIPREPO, "worktree", "remove", "--force", at)
(FAR / ".claude/no-workflow").write_text("why\n")   # an F gone from origin holds the run at its --after already
out, seen = fire("back-unread-s2", SHIPREPO)
(FAR / ".claude/no-workflow").unlink()
case("an F that may not be read here now: refused for now, never a run without the files", (failed(out).split(" (")[0], failed(out).endswith(
    "): the next step waits for a run to end; not running"), seen), ("FAILED: refused for now, %s S2's build did not read here" % DOC, True, None))

MORE["back-lost-s2"] = MORE["back-s2"].replace("Built in: farrepo:%s\n" % BUILD, "")
RAW = "claude/laptop/%s-back-lost-s2-raw" % DAY   # the backup a preparation keeps, its brief whole
git(SHIPREPO, "worktree", "add", "-q", "-b", RAW, SCRATCH / "back-lost", "origin/main")
commit(SCRATCH / "back-lost", {"docs/handoff/%s-back-lost-s2.md" % DAY: MORE["back-s2"]}, "Seed: back-lost-s2", RAW)
out, seen = fire("back-lost-s2", SHIPREPO)
case("a return's later brief that lost its Built in: line: refused for good, never told to build the step here", (failed(out), seen), (
    "FAILED: refused for good, S2 of %s was built in another project, but the brief carries no `Built in: farrepo:%s` line: add it beside "
    "its Ship: line, commit it, and dispatch the branch again; not running" % (DOC, BUILD), None))
git(SHIPREPO, "worktree", "remove", "--force", SCRATCH / "back-lost")

print("  a doc that does not read, and one that may not be read")
commit(pusher, {DOC: doc()}, "the doc again", "main")
# a python3 whose shipqueue.py `step` crashes, as a broken module would: in the home's own bin, which dispatch puts first
borrow = Path.home() / ".local/bin/python3"
borrow.parent.mkdir(parents=True, exist_ok=True)
borrow.write_text("#!/bin/sh\ncase \"$*\" in *'shipqueue.py note '*back-quoted*) exit 1;; *back-quoted*) ;; *'shipqueue.py step '*) exit 1;; esac\nexec '%s' \"$@\"\n" % sys.executable)
borrow.chmod(0o755)
try:
    out, seen = fire("afar-crash-s2")
    back = fire("back-crash-s2", SHIPREPO)
    MORE["back-quoted-s2"] = "# afar S2\nTask: build S2 of %s\nTier: worker\nShip: %s S2 (queued whole)\n\n```\nBuilt in: farrepo:%s\n```\n" % (
        DOC, DOC, BUILD)
    quoted = fire("back-quoted-s2", SHIPREPO)
finally:
    borrow.unlink()
case("a Ship: line whose reader crashed: refused for now by its spelling, never a run without the doc", (failed(out), seen), (
    "FAILED: refused for now, docs/handoff/%s-afar-crash-s2.md's doc did not read here (shipqueue.py step exit 1): the next "
    "step waits for a run to end; not running" % DAY, None))
case("  a return's alike", (failed(back[0]), back[1]), (
    "FAILED: refused for now, docs/handoff/%s-back-crash-s2.md's build did not read here (shipqueue.py step exit 1): the next "
    "step waits for a run to end; not running" % DAY, None))
case("  a plain step that only quotes a Built in: line is no return: its note crashed, it runs without one, as main has it", (
    failed(quoted[0]) if quoted[1] is None else "ran", "the run starts without it" in quoted[0]), ("ran", True))
registry({"qz-sealed": {"confidential": True, "repos": ["shiprepo"]}})
out, seen = fire("afar-split-s2")
case("scopes apart: refused for good", (failed(out), seen), (
    "FAILED: refused for good, project shiprepo and this repo farrepo are not in the same confidential scopes, so neither's "
    "text may reach the other; not running", None))
registry({})
ORIGIN.rename(SCRATCH / "afar-gone.git")
out, seen = fire("afar-unread-s2")
line = failed(out)
case("an origin that does not answer: refused for now, never on the ref an older fetch left", (
    line.startswith("FAILED: refused for now, shiprepo:%s S2's doc did not read here (project shiprepo: its origin/main did not "
                    "fetch here: " % DOC), line.endswith("): the next step waits for a run to end; not running"), seen),
     (True, True, None))

QUEUE = [sys.executable, str(BIN / "dispatch-queue")]
branch = seed("afar-claimed-s2")
subprocess.run(QUEUE + ["enqueue", "--repo", str(FAR), "--branch", branch, "--claim", "--cap", "50", "--prefix", "org.example.claude",
                        "--launchctl", os.environ["DISPATCH_LAUNCHCTL"], "--jobbin", str(BIN / "dispatch")],
               capture_output=True, stdin=subprocess.DEVNULL)
jobs = [p for d in (".local/state/wharf-runs/jobs", "Library/LaunchAgents") for p in (Path.home() / d).glob("*afar-claimed-s2*.plist")]


def claimed():
    job = plistlib.loads(jobs[0].read_bytes()) if jobs else {"ProgramArguments": ["/dispatch"], "EnvironmentVariables": {}}
    args = job["ProgramArguments"]
    args = args[next(i for i, x in enumerate(args) if x.endswith("/dispatch")) + 1:]
    subprocess.run([str(BIN / "dispatch"), *args], env=dict(os.environ, **job["EnvironmentVariables"]), capture_output=True,
                   stdin=subprocess.DEVNULL)
    return subprocess.run(QUEUE + ["list", "--json"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout


out, seen = started(claimed)
rows = [e for e in json.loads(out)["entries"] if e.get("branch") == branch]
case("  a claimed entry goes back to the queue, this host's failure counted", (
    len(jobs), [(e.get("state"), e.get("host_fails"), "S2's doc did not read here" in str(e.get("last_refusal"))) for e in rows], seen),
     (1, [("queued", 1, True)], None))
(SCRATCH / "afar-gone.git").rename(ORIGIN)
subprocess.run(QUEUE + ["cancel", "--repo", str(FAR), "--branch", branch], capture_output=True, stdin=subprocess.DEVNULL)
print("foreign fire: %s" % ("%d failed" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)

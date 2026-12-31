#!/usr/bin/env python3
"""third-reader-redo S3 (docs/third-reader-redo-2026-12-26.md): `build-review third-reader`, the third blind reader's one
bounded turn beside round 1 of a Claude build, and the merge that follows it.

Run by test_build_review.sh; alone: python3 test_third_reader.py. review-gate, build-review, and in their own cases
dispatch-queue and council, are the real ones; the vendor's turn is a stand-in. Every name is synthetic."""
import atexit
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
BR, QB = (str(REPO / "modules/wharf-runs/bin" / n) for n in ("build-review", "dispatch-queue"))
GATE, COUNCIL = (str(REPO / "modules/wharf/bin" / n) for n in ("review-gate", "council"))
ROOT = Path(os.path.realpath(tempfile.mkdtemp(prefix="third-reader.")))
atexit.register(shutil.rmtree, ROOT, True)
spec = importlib.util.spec_from_file_location("third_reader", REPO / "modules/wharf-runs/lib/third_reader.py")
TR = importlib.util.module_from_spec(spec)
spec.loader.exec_module(TR)
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def stub(name, body):
    p = ROOT / name
    p.write_text("import json, os, signal, sys, time\n"
                 "open(os.environ['TR_CALLS'], 'a').write(json.dumps([%r] + sys.argv[1:]) + chr(10))\n%s" % (name, body))
    return str(p)


QUEUE = stub("queue", "print(os.environ.get('TR_QUEUE', '{\"state\": \"open\"}'))\nsys.exit(int(os.environ.get('TR_QUEUE_EXIT', 0)))\n")
ROOM = stub("room", "print('disk: 99% used')\nsys.exit(int(os.environ.get('TR_ROOM', 0)))\n")
# the arm's row for a check and for a turn; TR_ARM is laid over the turn's, TR_CHECK over the check's
ARM = stub("arm", """
check, at = "--check" in sys.argv, os.environ["TR_CALLS"]
row = dict(state="ready", why=None) if check else dict(state="ok", why=None, seconds=812.4, report=at + ".report",
    requested=dict(model="gemini-4-neon-xhigh", effort="xhigh"), observed=dict(model="neon-seen"), cost=dict(usage=dict(total_tokens=70)))
row.update(json.loads(os.environ.get("TR_CHECK" if check else "TR_ARM", "{}")))
if row["state"] == "refused-whole":
    print("council: refused: %s" % row["why"], file=sys.stderr)
    sys.exit(2)
if row["state"] == "crash":
    raise RuntimeError("a crash")
open(at + ".report", "w").write(os.environ.get("TR_REPORT") or json.dumps([dict(file="tr.py", line=3, summary="the third's catch")]))
print(json.dumps(dict(run="/runs/1", arms=dict(antigravity=row))))
sys.exit(row["state"] not in ("ready", "ok"))
""")
NONE = str(ROOT / "no-account")   # a host with no registry: account's own exit 4
Path(NONE).write_text("#!/bin/sh\nexit 4\n")
Path(NONE).chmod(0o755)
CFG = ROOT / "cfg"
(CFG / "wharf-runs").mkdir(parents=True)
(CFG / "home").write_text(str(REPO) + "\n")
REG = ROOT / "repos.json"
REG.write_text(json.dumps({"repos": {}, "scopes": {"harbour-nine": {"confidential": True, "repos": [str(ROOT / "shut"), "hw-*"]}}}))
(ROOT / "projects").mkdir()
(ROOT / "projects/hw-work").symlink_to(ROOT / "far")
ENV = {k: v for k, v in os.environ.items() if "UNATTENDED" not in k and not k.startswith(("REGATTA_", "GIT_", "BUILD_REVIEW", "COUNCIL"))}
ENV.update(HOME=str(ROOT), REGATTA_CONFIG=str(CFG), CLAUDE_REPOS_JSON=str(REG), CLAUDE_CODE_SESSION_ID="s1", DISPATCH_HOST="mast",
           GIT_CONFIG_GLOBAL=os.devnull, REVIEW_GATE_LOG=str(ROOT / "gate.jsonl"), BUILD_REVIEW_LOG=str(ROOT / "br.jsonl"),
           BUILD_REVIEW_QUEUE=QUEUE, BUILD_REVIEW_HEADROOM=ROOM, BUILD_REVIEW_COUNCIL=ARM, BUILD_REVIEW_ACCOUNT=NONE)


def git(at, *args):
    return subprocess.run(["git", "-C", str(at), "-c", "user.name=t", "-c", "user.email=t@t", *args], env=ENV, check=True,
                          capture_output=True, text=True).stdout.strip()


def checkout(name, lines=400):
    """A checkout on a branch LINES of code past its main: 400 plan both Claude readers, 20 one."""
    at = ROOT / name
    at.mkdir()
    git(at, "init", "-q", "-b", "main")
    (at / "a.py").write_text("a = 1\n")
    git(at, "add", "-A")
    git(at, "commit", "-qm", "base")
    git(at, "checkout", "-qb", "claude/mast/2026-12-29-work")
    (at / "tr.py").write_text("".join("x%d = %d\n" % (i, i) for i in range(lines)))
    git(at, "add", "-A")
    git(at, "commit", "-qm", "work")
    return at


OPEN, SMALL, SHUT, FAR = checkout("open"), checkout("small", 20), checkout("shut"), checkout("far")
HEAD = git(OPEN, "rev-parse", "HEAD")


def third(tag, *args, at=OPEN, **env):
    """(the receipt, the calls its stand-ins took, the ended process) of one `third-reader`."""
    out, calls = ROOT / ("r-%s.json" % tag), ROOT / ("c-%s" % tag)
    out.write_text('{"ran": true, "state": "an earlier round"}')
    calls.unlink(missing_ok=True)
    full = {k: v for k, v in dict(ENV, TR_CALLS=str(calls), **env).items() if v is not None}
    p = subprocess.run([sys.executable, BR, "third-reader", str(at), "--base", "main", "--out", str(out), *args], env=full,
                       capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL)
    return json.loads(out.read_text()), [json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else [], p


def merged(tag, phase="build", at=OPEN, more=()):
    """The merge of the two Claude readers' reports with TAG's receipt."""
    rev, cr = ROOT / ("rev-%s.md" % tag), ROOT / ("cr-%s.json" % tag)   # its own: the cases run four at a time
    rev.write_text("tr.py:9 — [S2] the reviewer's catch\nverdict: WRONG\nevidence: e\nfix: f\n")
    cr.write_text(json.dumps([{"file": "tr.py", "line": 30, "summary": "the code reviewer's catch"}]))
    p = subprocess.run([sys.executable, GATE, "merge", "--repo", str(at), *more, "--base", "main", "--phase", phase, "--no-model", "--no-shadow",
                        "--reviewer", str(rev), "--code-review", str(cr),
                        "--third-reader", str(ROOT / ("r-%s.json" % tag))],
                       env=dict(ENV, REVIEW_GATE_LOG=str(ROOT / ("g-%s.jsonl" % tag))), capture_output=True, text=True, check=False)
    return p.returncode, p.stdout


def record(at, **kw):
    path = Path(git(at, "rev-parse", "--absolute-git-dir")) / "claude/build-review.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(dict({"branch": "claude/mast/2026-12-29-work", "session": "s1", "rounds": []}, **kw)))


def names(calls):
    return [c[0] for c in calls]


print("the turn: foreground, one council read at HEAD, its report in the merge the verifier reads")
(ROOT / "intent.md").write_text("what was asked\n")
got, calls, p = third("ok", "--intent", str(ROOT / "intent.md"))
ok((p.returncode, got["ran"], got["state"], got["commit"], got["base"]) == (0, True, "ok", HEAD, "main"), "a receipt for HEAD, exit 0: %r %s" % (got, p.stderr))
ok((got["seconds"], got["tokens"], got["observed_model"], got["effort"]) == (812.4, {"total_tokens": 70}, "neon-seen", "xhigh"), "  council's own figures in it")
ok(names(calls) == ["queue", "room", "arm", "arm"] and calls[0][1:] == ["trial", "status", "--json", "--repo", str(OPEN)]
   and calls[1][1:] == ["check", "--no-log"], "  the trial, the room, council's check and its read, in turn: %r" % calls[:2])
want = ["read", "--home", str(OPEN), "--commit", HEAD, "--base", "main", "--role", "code-review", "--arms", "antigravity", "--json",
        "--intent", str(ROOT / "intent.md"), "--timeout", "1500"]
ok(calls[2][1:] == want + ["--check"] and calls[3][1:-1] == want[:-1] and 1400 <= int(calls[3][-1]) <= 1500, "  the production role, the intent: %r" % calls[3])
rc, text = merged("ok")
ok(rc == 0 and all(w in text for w in ("the third's catch", "the reviewer's catch", "the code reviewer's catch", "1 from third-reader")), "  its finding stands in the merged list")
rc, text = merged("ok", "finish")
ok(rc == 0 and "the third's catch" not in text and "the reviewer's catch" in text, "  and in no landing's")

print("no third reader starts, and nothing is asked past the first no")
hit = json.dumps({"state": "cap", "count": 30, "cap": 30, "complete": True})
CASES = {   # tag: (the receipt's state, the stand-ins asked, what its why says, third()'s words)
    "finish": ("skipped", [], "a build's round alone", dict(args=("--phase", "finish"))),
    "attended": ("skipped", [], "a build's round alone", dict(args=("--phase", "attended"))),
    "vendor-marker": ("skipped", [], "vendor", dict(REGATTA_UNATTENDED="vendor-build")),
    "vendor-old-marker": ("skipped", [], "vendor", dict(CLAUDE_UNATTENDED="vendor-build")),
    "vendor-agent": ("skipped", [], "vendor", dict(REGATTA_BUILD_AGENT="codex")),
    "vendor-session": ("skipped", [], "vendor", dict(CLAUDE_CODE_SESSION_ID="codex:x")),
    "small": ("skipped", [], "both Claude readers", dict(at=SMALL)),
    "no-base": ("skipped", [], "names no commit", dict(args=("--base", "nowhere"))),
    "cap": ("cap", ["queue"], "30 of 30", dict(TR_QUEUE=hit)),
    "failing": ("failing", ["queue"], "failing", dict(TR_QUEUE='{"state": "failing"}')),
    "unsent": ("unsent", ["queue"], "unsent", dict(TR_QUEUE='{"state": "unsent"}')),
    "unread": ("skipped", ["queue"], "is unread: gone", dict(TR_QUEUE='{"state": "unread", "why": "gone"}', TR_QUEUE_EXIT="4")),
    "no-home": ("skipped", ["queue"], "no-home", dict(TR_QUEUE='{"state": "no-home"}', TR_QUEUE_EXIT="7")),
    "torn": ("skipped", ["queue"], "unread", dict(TR_QUEUE="[]")),
    "odd": ("skipped", ["queue"], "unread", dict(TR_QUEUE='{"state": ["open"]}')),
    "no-room": ("no-room", ["queue", "room"], "99% used", dict(TR_ROOM="3")),
}
FAULTS = {
    "guarded": ("refused", ["arm"], "a quote is owed", dict(TR_CHECK='{"state": "refused", "why": "a quote is owed"}')),
    "no-login": ("refused", ["arm"], "no login", dict(TR_CHECK='{"state": "no-login", "why": "no login"}')),
    "whole": ("refused", ["arm"], "refused: x", dict(TR_CHECK='{"state": "refused-whole", "why": "x"}')),
    "check-crash": ("failed", ["arm"], "a crash", dict(TR_CHECK='{"state": "crash"}')),
    "failed": ("failed", ["arm", "arm"], "INCOMPLETE", dict(TR_ARM='{"state": "failed", "why": "INCOMPLETE: UNREAD"}')),
    "held": ("held", ["arm", "arm"], "a held turn", dict(TR_ARM='{"state": "held", "why": "a held turn"}')),
    "arm-timeout": ("timeout", ["arm", "arm"], "did not answer", dict(TR_ARM='{"state": "timeout", "why": "agy did not answer"}')),
    "crash": ("failed", ["arm", "arm"], "a crash", dict(TR_ARM='{"state": "crash"}')),
    "off-format": ("off-format", ["arm", "arm"], "no list", dict(TR_ARM='{"off_format": "no list"}')),
    "strict": ("off-format", ["arm", "arm"], "the merge reads no", dict(TR_REPORT="NO_FINDINGS\nI read every changed file.")),
    # agy ends a turn at its own limit by itself: council calls it failed, or takes the half sentence it left
    "cut-empty": ("timeout", ["arm", "arm"], "an empty", dict(TR_ARM='{"state": "failed", "why": "an empty response", "seconds": 1495.5}')),
    "cut-half": ("timeout", ["arm", "arm"], "no list", dict(TR_ARM='{"off_format": "no list", "seconds": 1495.5}')),
    "too-long": ("off-format", ["arm", "arm"], "characters", dict(TR_REPORT="[" + " " * TR.REPORT_MAX + "]")),
    "no-report": ("failed", ["arm", "arm"], "", dict(TR_ARM='{"report": null}')),
    "no-council": ("refused", [], "absent", dict(BUILD_REVIEW_COUNCIL=str(ROOT / "absent"))),
}
CASES.update({tag: (state, ["queue", "room", *asked], why, kw) for tag, (state, asked, why, kw) in FAULTS.items()})


def case(tag):
    kw = dict(CASES[tag][3])
    got, calls, p = third(tag, *kw.pop("args", ()), **kw)
    return tag, got, names(calls), p, merged(tag)


with ThreadPoolExecutor(4) as pool:
    for tag, got, asked, p, (rc, text) in pool.map(case, CASES):
        state, want, why, _ = CASES[tag]
        ok((p.returncode, got["ran"], got["state"], asked) == (0, False, state, want) and why in (got["why"] or "") and rc == 0
           and "the reviewer's catch" in text and "the code reviewer's catch" in text and "from third-reader" not in text,
           "%s: %s, and the two readers' merge is whole: %r" % (tag, state, (p.returncode, got["state"], got["why"], asked, p.stderr[-200:])))
for value, state in (("0", "off"), ("many", "off"), ("1", "ok")):
    (CFG / "wharf-runs/third-reader").write_text(value + "\n")
    got, calls, _ = third("limit-" + value)
    ok(got["state"] == state and bool(calls) == (state == "ok"), "the limit %s: %s" % (value, got["state"]))
(CFG / "wharf-runs/third-reader").unlink()

print("round 1 of this session's own loop alone")
LOOPS = []
for what, kw, ran in (("a round recorded", dict(rounds=[{}]), False), ("a held loop its round goes on in", dict(rounds=[{}], ended=5, outcome="held"), False),
                      ("a loop that ended clean", dict(rounds=[{}], ended=5, outcome="clean"), False), ("another session's rounds", dict(rounds=[{}], session="s0"), True),
                      ("another branch's rounds", dict(rounds=[{}], branch="b"), True), ("this session's vendor record", dict(agent="codex"), False),
                      ("a vendor build that died here", dict(agent="codex", session="codex-7"), True)):
    at = ROOT / ("loop-%d" % len(LOOPS))
    shutil.copytree(OPEN, at)
    record(at, **kw)
    LOOPS.append((what, at, ran))
with ThreadPoolExecutor(4) as pool:
    for (what, at, ran), (got, _, _) in zip(LOOPS, pool.map(lambda x: third(x[1].name, at=x[1]), LOOPS)):
        ok(got["ran"] is ran, "%s: %s" % (what, "starts" if ran else "starts none"))
record(OPEN)
gd = Path(git(OPEN, "rev-parse", "--absolute-git-dir")) / "claude"
(gd / "autofinish.json").write_text('{"session": "s1"}')
ok(third("landing")[0]["state"] == "skipped", "a landing's own session: starts none")
(gd / "autofinish.json").unlink()
(gd / "landing-brief.md").write_text("the brief\n")
ok(all(str(gd / "landing-brief.md") in third("saved", *a)[1][3] for a in ((), ("--intent", str(ROOT / "gone.md")))), "with no intent file, the brief prepare saved")

print("a replacement's review in its copy (early-redesign S24): a first look, every other question asked of its build")


def copy_of(name, build, lines=390, **more):
    """A copy of BUILD's replacement, LINES of code past its main, as `rebuild --finish` leaves it for review; MORE is laid over that state."""
    at = build / ".claude" / "worktrees" / ("%s-redesign.%s" % (build.name, name)) / build.name
    at.parent.mkdir(parents=True)
    git(build, "clone", "-q", str(build), str(at))
    git(at, "branch", "main", "origin/main")
    git(at, "remote", "remove", "origin")
    git(at, "checkout", "-q", "main")
    git(at, "checkout", "-qB", "claude/mast/2026-12-29-work")
    (at / "tr.py").write_text("".join("y%d = %d\n" % (i, i) for i in range(lines)))
    git(at, "add", "-A")
    git(at, "commit", "-qm", "replacement")
    said = {"reservation": "r1", "tip": git(at, "rev-parse", "HEAD"), "folder": str(at), "said": {"action": "review"}}
    ruled = {"action": "rebuild", "branch": "claude/mast/2026-12-29-work", "session": "s1", "reservation": {"tip": "r1"}}
    kept = Path(git(build, "rev-parse", "--absolute-git-dir")) / "claude"
    kept.mkdir(exist_ok=True)
    (kept / "rebuild.json").write_text(json.dumps(dict(said, **{k: x for k, x in more.items() if k in said})))
    (kept / "approach.json").write_text(json.dumps(dict(ruled, **{k: x for k, x in more.items() if k in ruled and k not in said})))
    return at


record(OPEN, rounds=[{}])
NEW = copy_of("aaaaaaaa", OPEN)
TIP = git(NEW, "rev-parse", "HEAD")
got, calls, p = third("copy", "--as", str(OPEN), at=NEW)
ok((got["ran"], got["commit"]) == (True, TIP) and TIP != HEAD, "it starts at the copy's own commit, with a round of the loop on record: %r %s" % (got, p.stderr))
ok(calls[0][1:] == ["trial", "status", "--json", "--repo", str(OPEN)] and calls[3][1:6] == ["read", "--home", str(NEW), "--commit", TIP]
   and str(gd / "landing-brief.md") in calls[3], "  the trial asked of the build's repo, the read at home in the copy, by the build's saved brief: %r" % calls)
rc, text = merged("copy", at=NEW, more=("--as", str(OPEN)))
ok(rc == 0 and "the third's catch" in text and "1 from third-reader" in text, "  its finding stands in that review's merged list")
PICK = ROOT / "account"   # a login by the path's last folder: the copy's own, or the build's with TR_ONE set
PICK.write_text("#!%s\nimport json, os, sys\nat = sys.argv[sys.argv.index('--repo') + 1]\n"
                "if os.environ.get('TR_NONE'):\n    sys.exit(4)\n"
                "print(json.dumps(dict(account='acct-a' if os.environ.get('TR_ONE') or 'redesign' not in at else 'acct-b')))\n" % sys.executable)
PICK.chmod(0o755)
got, calls, _ = third("copy-login", "--as", str(OPEN), at=NEW, BUILD_REVIEW_ACCOUNT=str(PICK))
ok((got["state"], "arm" in names(calls)) == ("refused", False) and "not the one its build's repo takes" in got["why"],
   "a login its build's repo does not take (a tenant's glob on how a path ends): council is never asked: %r" % got["why"])
for what, kw in (("one login for both", dict(TR_ONE="1")), ("no registry for either", dict(TR_NONE="1"))):
    ok(third("copy-one", "--as", str(OPEN), at=NEW, BUILD_REVIEW_ACCOUNT=str(PICK), **kw)[0]["ran"] is True, "  %s: it starts" % what)
ok(third("copy-bare", at=OPEN)[0]["state"] == "skipped", "the build's own second round takes none")
for what, more in (("one whose review was not asked for", dict(said={"action": "spawn"})), ("one dropped or promoted", dict(action="settled")),
                   ("another commit than the one checked", dict(tip=HEAD)), ("another session's", dict(session="s0")),
                   ("another branch's", dict(branch="b")), ("another ruling's", dict(reservation="r0")), ("another folder's", dict(folder=str(OPEN)))):
    shutil.rmtree(OPEN / ".claude")
    got, calls, _ = third("copy-no", "--as", str(OPEN), at=copy_of("bbbbbbbb", OPEN, **more))
    ok((got["state"], calls) == ("skipped", []) and "no replacement of this session's build" in got["why"], "%s: starts none: %r" % (what, got["why"]))
shutil.rmtree(OPEN / ".claude")
NEW = copy_of("cccccccc", OPEN)
for what, kw in (("a vendor's build", dict(REGATTA_BUILD_AGENT="codex")), ("a vendor build's marker", dict(REGATTA_UNATTENDED="vendor-build"))):
    got, calls, _ = third("copy-vendor", "--as", str(OPEN), at=NEW, **kw)
    ok((got["state"], calls) == ("skipped", []) and "a vendor's build" in got["why"], "%s keeps its own readers there too" % what)
record(OPEN, agent="codex")
ok("a vendor's build" in third("copy-record", "--as", str(OPEN), at=NEW)[0]["why"], "  by the build's record, which the copy has not")
record(OPEN)
(gd / "autofinish.json").write_text('{"session": "s1"}')
ok("landing" in third("copy-landing", "--as", str(OPEN), at=NEW)[0]["why"], "a landing's session: none")
(gd / "autofinish.json").unlink()
got, calls, _ = third("copy-cap", "--as", str(OPEN), at=NEW, TR_QUEUE='{"state": "cap", "count": 30, "cap": 30}')
ok((got["state"], names(calls)) == ("cap", ["queue"]), "past the trial's cap: none")
shutil.rmtree(OPEN / ".claude")
got, calls, _ = third("copy-small", "--as", str(OPEN), at=copy_of("dddddddd", OPEN, lines=20))
ok((got["state"], calls) == ("skipped", []) and "both Claude readers" in got["why"], "a replacement small enough for one reader: none")
shutil.rmtree(OPEN / ".claude")
shut = copy_of("eeeeeeee", SHUT)
got, calls, _ = third("copy-shut", "--as", str(SHUT), at=shut, BUILD_REVIEW_COUNCIL=COUNCIL)
ok(got["state"] == "refused" and "confidential scope" in got["why"], "council refuses the copy of a confidential repo's build: %r" % got["why"])

print("the fleet's own count, from the real dispatch-queue")
subprocess.run(["git", "init", "-q", "--bare", str(ROOT / "home.git")], env=ENV, check=True)
(CFG / "wharf-runs/queue-repo").write_text(str(ROOT / "home.git") + "\n")
(CFG / "wharf-runs/third-reader").write_text("2\n")


def trial(*words):
    return subprocess.run([sys.executable, QB, "trial", *words], env=ENV, capture_output=True, text=True, check=False).stdout


for n, state in ((0, "ok"), (1, "ok"), (2, "cap")):
    got, calls, _ = third("fleet", BUILD_REVIEW_QUEUE=QB)
    ok(got["state"] == state and ("arm" in names(calls)) == (state == "ok"), "with %d of 2 rounds counted: %s %s" % (n, got["state"], got["why"]))
    trial("record", "--key", "k%d" % n)
(CFG / "wharf-runs/third-reader").write_text("30\n")
for n in range(5):
    trial("attempt", "--key", "f%d" % n)
got, calls, _ = third("fleet-failing", BUILD_REVIEW_QUEUE=QB)
ok((got["state"], names(calls)) == ("failing", []), "five failed attempts in a row: %s" % got["state"])

print("a confidential repo's text reaches no vendor")
for at, what in ((SHUT, "by its path"), (FAR, "by a link's name alone")):
    got, calls, _ = third("shut-copy", "--as", str(at), at=copy_of("ffffffff", at), BUILD_REVIEW_QUEUE=QB)
    ok((got["state"], names(calls)) == ("refused", []) and "confidential" in got["why"], "the copy of a build in one its scope lists %s: %r" % (what, got["why"]))
    shutil.rmtree(at / ".claude")
    got, calls, _ = third("shut", at=at, BUILD_REVIEW_QUEUE=QB)
    ok((got["state"], names(calls)) == ("refused", []) and "confidential" in got["why"], "one its scope lists %s: %r" % (what, got["why"]))
agy = ROOT / "bin"
agy.mkdir()
(agy / "agy").write_text("#!/bin/sh\necho started >> '%s'\n" % (ROOT / "agy.calls"))
(agy / "agy").chmod(0o755)
got, _, _ = third("council", at=SHUT, BUILD_REVIEW_COUNCIL=COUNCIL, PATH="%s:%s" % (agy, ENV["PATH"]))
ok(got["state"] == "refused" and "confidential scope" in got["why"] and not (ROOT / "agy.calls").exists(), "council's own refusal stands behind it, agy never started: %r" % got["why"])
good = REG.read_text()
REG.write_text('{"repos":')
got, calls, _ = third("torn-registry", BUILD_REVIEW_QUEUE=QB)
ok((got["state"], "arm" in names(calls)) == ("skipped", False), "a registry that does not read: %r" % got["why"])
REG.write_text(good)

broken = stub("gate", "raise RuntimeError('GateError: a torn table')\n")
os.environ.pop("REGATTA_BUILD_AGENT", None)   # a vendor's shell may run this file
os.environ.update(TR_CALLS=str(ROOT / "c-gate"), CLAUDE_CODE_SESSION_ID="s1")
core = SimpleNamespace(tool=lambda _: broken, unattended=lambda: None, config_read=lambda _: (["30"], None), CONFIG=str(CFG))
try:
    TR._may_start(SimpleNamespace(landing_session=lambda *_: False, where=lambda _: ("p", "b", str(OPEN)), load=lambda _: None, VENDORS=("codex",),
                                  core=lambda: core), str(OPEN), "main", "build", time.monotonic())
except TR.NotRun as e:
    ok(e.args[0] == "skipped" and "a torn table" in e.args[1], "a review-gate that breaks: skipped, in its words: %r" % (e.args,))
else:
    ok(False, "a review-gate that breaks starts one")

print("the time it takes")
now = time.monotonic()
ok([TR._arm_seconds(x, now + TR.WALL_S) for x in ("nan", "inf", "-inf", "0", "-5", "x", None, "1e999", "9000", "90")] == [1500] * 9 + [90], "a timeout that is no number above 0 is 1500 s, and none is longer")
left = TR._arm_seconds(None, now + 1510)
ok(1380 <= left <= 1390, "  what the checks took is taken off it: %d" % left)
ok(TR.WALL_S + 5 < 1800 and TR.DEFAULT_TIMEOUT + TR.ARM_OVER_S + TR.GRACE_S + 5 <= TR.WALL_S, "  the whole verb ends inside dispatch's 1800 s")
slow = ROOT / "slow"
slow.write_text("""import json, os, signal, sys, time
if "--check" in sys.argv:
    print('{"arms": {"antigravity": {"state": "ready"}}}'); sys.exit()
def end(*_):
    open(os.environ["TR_AT"] + "/cleaned", "w").close()
    print('{"arms": {"antigravity": {"state": "failed", "seconds": 4.5, "cost": {"usage": {"total_tokens": 9}}}}}'); sys.exit(143)
signal.signal(signal.SIGTERM, signal.SIG_IGN if os.environ.get("TR_DEAF") else end)
open(os.environ["TR_AT"] + "/began", "w").close()
time.sleep(60)
""")
fake = SimpleNamespace(park_tool=lambda key, *_: str(slow), core=lambda: SimpleNamespace(tool=lambda _: None), git=lambda *_: "")
for deaf in ("", "1"):   # 11 s for the stand-in to start in, and to clean up in where it does; a deaf one is killed at once
    TR.ARM_OVER_S, TR.GRACE_S = 10, 1 if deaf else 20
    os.environ.update(TR_AT=str(ROOT), TR_DEAF=deaf)
    (ROOT / "cleaned").unlink(missing_ok=True)
    began = time.monotonic()
    try:
        TR._turn(fake, TR._ready(fake, str(OPEN), "main", "", HEAD, began + 90), "1", began + 90, {})
        state = "ran"
    except TR.NotRun as e:
        state = e.args[0]
    took = time.monotonic() - began
    ok(state == "timeout" and took < 40 and (ROOT / "cleaned").exists() is not bool(deaf),
       "council past its time: SIGTERM, then what it does to clean up%s: %s in %.1f s" % (", then SIGKILL where it does nothing" if deaf else "", state, took))
(ROOT / "began").unlink()
asks = ROOT / "asks"
asks.write_text("import os, time\nopen(os.environ['TR_AT'] + '/began', 'w').close()\ntime.sleep(60)\n")
early = ROOT / "r-early.json"
p = subprocess.Popen([sys.executable, BR, "third-reader", str(OPEN), "--base", "main", "--out", str(early)], stdout=subprocess.DEVNULL,
                     env=dict(ENV, TR_AT=str(ROOT), BUILD_REVIEW_QUEUE=str(asks)))
until = time.monotonic() + 60
while not (ROOT / "began").exists() and time.monotonic() < until:
    time.sleep(0.05)
p.send_signal(signal.SIGTERM)
ok(p.wait(30) == 0 and json.loads(early.read_text())["state"] == "skipped" and not TR.round_started({"third_reader": json.loads(early.read_text())}),
   "a stop before the reader started: no failed attempt")
(ROOT / "began").unlink()
out = ROOT / "r-stop.json"
p = subprocess.Popen([sys.executable, BR, "third-reader", str(OPEN), "--base", "main", "--out", str(out)], stdout=subprocess.DEVNULL,
                     env=dict(ENV, TR_CALLS=str(ROOT / "c-stop"), TR_AT=str(ROOT), BUILD_REVIEW_COUNCIL=str(slow)))
until = time.monotonic() + 60
while not (ROOT / "began").exists() and time.monotonic() < until:
    time.sleep(0.05)
(ROOT / "cleaned").unlink(missing_ok=True)
p.send_signal(signal.SIGTERM)
left = p.wait(30), json.loads(out.read_text())
ok(left[0] == 0 and (ROOT / "cleaned").exists() and left[1]["state"] == "failed" and left[1]["seconds"] == 4.5 and left[1]["tokens"]["total_tokens"] == 9,
   "a stop of the verb reaches council, and the receipt says what the turn cost: %r" % (left,))
got, _, p = third("unwritten", "--out", str(ROOT / "intent.md/x.json"))
ok(p.returncode == 0 and "receipt was not written" in p.stderr, "a receipt that cannot be written: said, exit 0")

got, _, p = third("odd-model", TR_ARM='{"observed": {"model": "x\\ud800"}}')
ok(p.returncode == 0 and got["ran"], "a model named in no UTF-8: said, exit 0")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)

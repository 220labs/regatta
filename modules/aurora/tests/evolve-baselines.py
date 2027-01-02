"""One scope's baseline over two berths (evolve-any-node S5), run by evolve-schemas.sh: evolve-baselines.py <module> <scratch>.

Each berth has its own config, logs and checkout paths; they share bare origins and nothing else. A pass here is its
opening run, --promote, and land_baseline's commit of what `evolve record` commits (evolve-pass.sh runs that verb)."""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402
import land_baseline  # noqa: E402
own_config.own(Path(sys.argv[2]), "evolve-schemas.sh")
D, T = Path(sys.argv[1]), Path(sys.argv[2]) / "berths"
FORGE, NOTES, APP = T / "forge", "duo-notes", "duo-app"
RUN = ("import sys; sys.path[:0] = [%r, %r]; import common, evolve_baseline as b\n"
       "b.addresses = lambda m, reg: ['%s/' + common.repo_key(m) + '.git']\n"   # the registry's address, on this disk
       "ev = common.load_source('evolve_berth', %r); sys.exit(ev.main(sys.argv[1:]))"
       % (find_core.hooks(), str(D / "lib"), FORGE, str(D / "bin/evolve")))
fails, days = 0, 0


def check(got, want, label):
    global fails
    fails += got != want
    print("  %s  %s%s" % ("ok" if got == want else "FAIL", label, "" if got == want else "\n       got:  %r\n       want: %r" % (got, want)))


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


def work(repo, name="work.txt", push=True, branch=None):
    """One commit in REPO, pushed unless told not to, on a new branch where one is named."""
    if branch:
        git(repo, "switch", "-qc", branch)
    (repo / name).parent.mkdir(exist_ok=True)
    (repo / name).write_text(dt.datetime.now().isoformat())
    git(repo, "add", "--", name)
    git(repo, "commit", "-qm", "work")
    if push:
        git(repo, "push", "-q", "origin", "HEAD")


def key(repo):
    return hashlib.sha256(("repo:%s" % repo).encode()).hexdigest()[:16]


class Berth:
    def __init__(self, name, folder):
        self.name, self.top, self.repos = name, T / name, T / name / folder
        self.conf, self.log = self.top / "config", self.top / "log"
        for d in (self.repos, self.conf / "regatta", self.conf / "wharf-runs", self.conf / "sextant", self.log, self.top / "login"):
            d.mkdir(parents=True)
        (self.conf / "regatta/projects").write_text("%s\n" % self.repos)
        (self.conf / "regatta/log-dir").write_text("%s\n" % self.log)
        (self.conf / "wharf-runs/host").write_text(name + "\n")
        self.state = self.log / "aurora/evolve/manifests"
        self.env = {**os.environ, "HOME": str(self.top / "login"), "REGATTA_CONFIG": str(self.conf), "EVOLVE_STATE": str(self.state.parent),
                    "CLAUDE_REPOS_JSON": str(self.conf / "repos.json"), "USAGE_DATA": str(self.log), "USAGE_HOST": name,
                    "EVOLVE_LENSES": str(T / "lenses.json")}
        self.registry()

    def registry(self, app=None):
        (self.conf / "repos.json").write_text(json.dumps(
            {"repos": {NOTES: {}, APP: app or {}}, "scopes": {"duo": {"repos": [NOTES, APP]}}}))

    def clone(self, *repos):
        for r in repos:
            git(self.repos, "clone", "-q", str(FORGE / (r + ".git")), r)

    def run(self, *args):
        r = subprocess.run([sys.executable, "-c", RUN, *args], capture_output=True, text=True, timeout=90, env=self.env)
        assert r.returncode in (0, 1, 3) and "Traceback" not in r.stderr, (self.name, args, r.returncode, r.stdout, r.stderr)
        return r

    def open(self):
        """(quiet, why) of the pass's opening run."""
        rc = self.run("open", "duo", "--day", "2026-11-07", "--quiet-exit", "--json").returncode
        return rc == 3, " | ".join(json.loads((self.state / "duo.why.json").read_text())["why"])

    def patched(self, code, *args):
        """RUN with CODE before evolve loads: its output."""
        r = subprocess.run([sys.executable, "-c", RUN.replace("ev = ", code + "\nev = "), *args], capture_output=True, text=True, timeout=90, env=self.env)
        assert "Traceback" not in r.stderr, r.stderr
        return r.stdout

    def refs(self):
        return json.loads((self.state / "duo.json").read_text())["refs"]

    def settle(self, land=True):
        """A complete pass of this berth's; its records reach origin's main from a clone of their own."""
        self.run("coverage", "--scope", "duo", "--open")
        self.run("coverage", "--scope", "duo", "--promote")
        if land:
            land_manifest(json.loads((self.state / "duo.complete.json").read_text()))


def land_manifest(m, tamper=None):
    """Commit M and its receipt as a new day's on origin's main; TAMPER is written over the manifest afterwards."""
    global days
    days += 1
    day, desk, src = (dt.date(2026, 11, 7) + dt.timedelta(days=days)).isoformat(), T / "desk", T / "manifest.json"
    git(desk, "pull", "-q", "--ff-only")
    src.write_text(json.dumps(m))
    land_baseline.land(src, desk, day)
    if tamper:
        (desk / "evolve" / (day + "-manifest.json")).write_text(json.dumps(tamper))
        git(desk, "commit", "-qam", "tampered")
        git(desk, "push", "-q", "origin", "HEAD")


def held(m):
    """Every string a manifest holds, keys too."""
    return json.dumps(m)


T.mkdir()
FORGE.mkdir()
(T / "lenses.json").write_text(json.dumps({"lenses": [{"id": "process", "sources": [
    {"id": "repo-git", "kind": "git", "at": "{repo}", "need": "all", "reader": "pass"},
    {"id": "todo", "kind": "path", "at": "{repo}/TODO.md", "need": "any", "reader": "pass"},
    {"id": "conformance-rules", "kind": "path", "at": "{config}/aurora/conformance.json", "reader": "evolve", "wakes": True},
    {"id": "north-star", "kind": "path", "at": "{config}/sextant/north-star.json", "reader": "pass", "wakes": True},
    {"id": "research", "kind": "path", "at": "{log}/research.jsonl", "reader": "pass", "wakes": True}]}]}))
for repo in (NOTES, APP):
    git(T, "init", "-q", "--bare", str(FORGE / (repo + ".git")))
    seed = T / ("seed-" + repo)
    git(T, "clone", "-q", str(FORGE / (repo + ".git")), str(seed))
    work(seed, "AGENTS.md")
git(T, "clone", "-q", str(FORGE / (NOTES + ".git")), str(T / "desk"))
a, b = Berth("qzberth-one", "projects"), Berth("qzberth-two", "code/work")
a.clone(NOTES, APP)
b.clone(NOTES, APP)

print("baselines: one scope's, on its records home, over two berths")
quiet, why = a.open()
check((quiet, "no complete pass yet" in why), (False, True), "absent: no berth has a baseline, so the pass is a full one")
a.settle(land=False)
quiet, why = a.open()
check((quiet, "no commit of the records home" in why), (False, True), "a local baseline no commit holds: quiet refused, one full pass")
a.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "adopted: the berth that ran it is quiet, and so is one at another checkout path")
m = json.loads((a.state / "duo.complete.json").read_text())
check([w for w in (a.name, b.name, NOTES, APP, str(T), "why") if w in held(m)], [], "the manifest names no host, repo or path, and holds no `why`")
check(sorted(re.sub(r"[0-9a-f]{16}", "#", k) for k in m["refs"]), ["#:local:#", "#:local:#", "#:origin", "#:origin"], "  its keys are hashes")

work(T / "seed-duo-app")
check((b.open()[0], b.refs()[key(APP) + ":origin"] == [git(T / "seed-duo-app", "rev-parse", "HEAD")]), (False, True),
      "landed work a clone has not fetched: the opening run fetches it, a change")
b.settle()
check((a.open()[0], b.open()[0]), (True, True), "  a pass on either berth settles it for both")
for rel in ("evolve/2026-11-01.md", "dreams/2026-11-01.md"):
    git(T / "desk", "pull", "-q", "--ff-only")
    work(T / "desk", rel)
check((a.open()[0], b.open()[0]), (True, True), "a records-only commit is no change")
work(T / "desk", "notes.md")
check(a.open()[0], False, "  any other commit of the records home is")
a.settle()

work(T / "seed-duo-app", "TODO.md")
a.settle()
b.open()
git(b.repos / APP, "merge", "-q", "--ff-only", "origin/main")
check(b.open(), (True, ""), "a checkout that catches up with work the baseline has seen is no change")
(b.repos / APP / "TODO.md").write_text("not committed\n")
check("todo" in b.open()[1], True, "  a file changed there and not committed is")
a.settle()
check((a.open()[0], "todo" in b.open()[1]), (True, True), "  still, after a pass of the other berth's, which cannot see it")
git(b.repos / APP, "checkout", "-q", "--", "TODO.md")
b.settle()
away = T / "outside.md"
away.write_text("one\n")
(T / "seed-duo-notes/TODO.md").symlink_to(away)
git(T / "seed-duo-notes", "pull", "-q", "--ff-only")
git(T / "seed-duo-notes", "add", "TODO.md")
git(T / "seed-duo-notes", "commit", "-qm", "a link")
git(T / "seed-duo-notes", "push", "-q", "origin", "HEAD")
for berth in (a, b):
    git(berth.repos / NOTES, "pull", "-q", "--ff-only")
    berth.settle()
check(b.open(), (True, ""), "a committed link, its target as it was")
away.write_text("two\n")
check("todo" in b.open()[1], True, "  and its target written: no head holds that, a change")
b.settle()
git(b.repos / APP, "switch", "-q", "--detach")
work(b.repos / APP, "TODO.md", push=False)
check("todo" in b.open()[1], True, "a commit on no branch: a change")
git(b.repos / APP, "switch", "-q", "main")
b.settle()
r = subprocess.run([sys.executable, "-c", RUN.replace("sys.exit(ev.main(sys.argv[1:]))",
                    "from pathlib import Path as P; print([ev.committed_as_is(P(x), [P(sys.argv[1])]) for x in sys.argv[2:]])"),
                    *map(str, (b.repos / APP, b.repos / APP / "TODO.md", b.repos / NOTES / "AGENTS.md"))], capture_output=True, text=True, env=b.env)
check(r.stdout.strip(), "[True, False]", "a committed file of a repo that is no member (a vault's) is judged by its write time")

print("baselines: what only one berth can read, no other's pass has seen")
b.settle()
talk = b.top / "login/.claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(b.repos / APP))
talk.mkdir(parents=True)
(talk / "s1.jsonl").write_text(json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {"content": "Fix the button"}}) + "\n")
a.settle()
quiet, why = b.open()
check((a.open()[0], quiet, "sessions" in why), (True, False, True), "an owner's session on one berth still wakes it after the other's pass")
b.settle()
check(b.open()[0], True, "  until its own")
(b.log / "research.jsonl").write_text('{"night": 1}\n')
a.settle()
quiet, why = b.open()
check((quiet, "research" in why), (False, True), "  and so does a record in its own log")
b.settle()
for berth in (a, b):
    (berth.conf / "aurora/scopes").mkdir(parents=True)
    (berth.conf / "aurora/scopes/duo.json").write_text(json.dumps({"sources": [
        {"id": "misfires", "lens": "process", "kind": "path", "at": "{config}/aurora/misfires.json", "reader": "pass"},
        {"id": "owner-notes", "lens": "process", "kind": "path", "at": "{anchor}/evolve/owner-notes.md", "reader": "pass"}]}))
a.settle()
b.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "neither berth holds the rules file or a profile's own")
for name, sid in (("conformance.json", "conformance-rules"), ("misfires.json", "misfires")):
    for text, step in (("[]", "made"), ("[1]", "written again")):
        a.settle()   # before it too: the baseline is the other berth's, and holds no word of the file
        before = (dt.datetime.now().astimezone() - dt.timedelta(seconds=1)).isoformat()   # a file's clock is coarser
        (b.conf / "aurora" / name).write_text(text)
        woke = sid in b.open()[1]
        a.settle()
        check((woke, sid in b.open()[1], a.open()), (True, True, (True, "")),
              "  %s %s on one: a change there, after a pass of the other's too, which holds none" % (sid, step))
        b.settle()
        check(b.open(), (True, ""), "    until its own")
        since = json.loads(b.run("coverage", "--scope", "duo", "--since", before, "--no-record", "--json").stdout)
        check(sid in since["scopes"][0]["manifest"]["changed_sources"], True, "    and by its time under --since")
git(b.repos / NOTES, "pull", "-q", "--ff-only", "origin", "main")
work(b.repos / NOTES, "evolve/owner-notes.md")
check("owner-notes" in b.open()[1], True, "a committed file under `evolve/`, which no head is read for: judged by its write time")
a.settle()
b.settle()
since = json.loads(b.run("coverage", "--scope", "duo", "--since", "2026-01-01T00:00:00+00:00", "--no-record", "--json").stdout)
check((b.open(), "todo" in since["scopes"][0]["manifest"]["changed_sources"]), ((True, ""), True), "--since lists a committed file by its write time")
out = b.patched("real = b.fetch\nb.fetch = lambda *x: (real(*x), print(__import__('time').time()))", "coverage", "--scope", "duo", "--open")
cut = dt.datetime.fromisoformat(json.loads((b.state / "duo.opening.json").read_text())["cutoff"]).timestamp()
check(cut >= float(out.split("\n")[0]), True, "coverage --open is cut off after its fetch, as `evolve open` is")
found = {"findings": [{"id": "f1", "date": "2026-11-01", "status": {"proposal": "routed", "execution": "shipped", "outcome": "pending"},
                       "benefit_check": {"check": "none broken", "due": "2026-11-05"}}]}
desk = T / "desk"
git(desk, "pull", "-q", "--ff-only")
git(desk, "switch", "-qc", "claude/other/2026-11-02-scope-pass")
for name, obj in (("findings", found), ("receipt", {"receipt": "complete"})):
    (desk / ("evolve/2026-11-02%s%s.json" % ("." if name == "findings" else "-", name))).write_text(json.dumps(obj))
git(desk, "add", "-A")
git(desk, "commit", "-qm", "another host's pass")
git(desk, "push", "-q", "origin", "HEAD")
git(desk, "switch", "-q", "main")
owed = lambda berth: json.loads(berth.run("open", "duo", "--day", "2026-11-07", "--quiet-exit", "--json").stdout)["why"]   # noqa: E731
check(owed(b), ["1 benefit check due"], "a benefit check another host's pass left due, on its records branch")
git(desk, "merge", "-q", "--no-edit", "claude/other/2026-11-02-scope-pass")
git(desk, "push", "-q", "origin", "HEAD", ":claude/other/2026-11-02-scope-pass")
check(owed(b), ["1 benefit check due"], "  and merged, with this checkout behind")
r = subprocess.run([sys.executable, "-c", RUN.replace("ev = ", "real = b.ask_origin\nb.ask_origin = lambda r, args, s: None if 'claude/*' in args[-1] "
                    "else real(r, args, s)\nev = "), "open", "duo", "--day", "2026-11-07", "--json"], capture_output=True, text=True, env=b.env)
check("a carried findings read did not finish" in json.loads(r.stdout)["why"], True, "  a list of records branches that did not finish is no `none`")
git(b.repos / NOTES, "merge", "-q", "--ff-only", "origin/main")
again, day3 = "claude/qz/2026-11-03-scope-pass", "evolve/2026-11-03.findings.json"   # one day recorded twice, the second not merged
git(desk, "switch", "-qc", again)
(desk / day3).write_text(json.dumps({"findings": [dict(found["findings"][0], id="f2")]}))
(desk / "evolve/2026-11-03-receipt.json").write_text('{"receipt": "complete"}')
git(desk, "add", "-A")
git(desk, "commit", "-qm", "the second")
git(desk, "push", "-q", "origin", "HEAD")
git(desk, "switch", "-q", "main")
(desk / day3).write_text('{"findings": []}')
git(desk, "add", "-A")
git(desk, "commit", "-qm", "the first")
git(desk, "push", "-q", "origin", "HEAD")
check(owed(b), ["2 benefit checks due"], "  a day main holds and another host's unmerged branch again: what only the branch found is owed too")
mine = b.state.parent / "receipts/duo/2026-11-03-receipt.json"
mine.parent.mkdir(parents=True, exist_ok=True)
mine.write_text(json.dumps({"receipt": "complete", "day": "2026-11-03", "records_ref": again}))
check(owed(b), ["2 benefit checks due"], "  a day this host recorded again is read from its own branch, not main's first record of it")
mine.unlink()
git(desk, "push", "-q", "origin", ":" + again)
opened = json.loads(b.run("open", "duo", "--day", "2026-11-07", "--json").stdout)["reconciled"]
later = subprocess.run([sys.executable, "-c", RUN.replace("sys.exit(ev.main(sys.argv[1:]))",
    "_, sc, fence, *_ = ev.resolve_scope_one('duo'); print(ev.reconcile_carried(sc, '2026-11-07', fence)['digest'])")],
    capture_output=True, text=True, env=b.env).stdout.strip()
check((opened["carried_total"], later == opened["digest"], again in git(b.repos / NOTES, "branch", "-r")), (1, True, True),
      "  a branch origin dropped: a later read of the day carries what the opening did, though the clone still holds it")
torn = "claude/qz/2026-11-04-scope-pass"
git(desk, "switch", "-qc", torn)
(desk / "evolve/2026-11-04-receipt.json").write_text('["complete"]')
(desk / "evolve/2026-11-04.findings.json").write_text(json.dumps(found))
git(desk, "add", "-A")
git(desk, "commit", "-qm", "torn")
git(desk, "push", "-q", "origin", "HEAD")
git(desk, "switch", "-q", "main")
check(owed(b), ["1 benefit check due"], "  a receipt that is no object certifies nothing, and stops no pass")
git(desk, "push", "-q", "origin", ":" + torn)
found["findings"][0]["status"]["outcome"] = "benefit_observed"
(desk / "evolve/2026-11-02.findings.json").write_text(json.dumps(found))
git(desk, "commit", "-qam", "graded")
git(desk, "push", "-q", "origin", "HEAD")
check(b.open(), (True, ""), "  graded on main: settled here too, though this checkout holds the older copy")

git(T / "seed-duo-app", "push", "-q", "origin", "HEAD:refs/heads/a\u2028b")
check(b.open()[0], True, "a branch whose name holds a line separator stops no pass")
if sys.platform != "darwin":   # a Mac's disk holds no such name
    subprocess.run([b"git", b"-C", str(T / "seed-duo-app").encode(), b"push", b"-q", b"origin", b"HEAD:refs/heads/caf\xe9"], check=True)
    check(b.open()[0], True, "a branch whose name is not UTF-8 stops no pass")

git(desk, "push", "-q", "origin", "HEAD:refs/heads/develop")
b.open()
git(b.repos / NOTES, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop")
land_manifest(json.loads((b.state / "duo.complete.json").read_text()))   # on main, which develop does not follow
git(desk, "push", "-q", "origin", ":refs/heads/develop", "HEAD~1:refs/heads/develop2")
check("no commit of the records home" in b.open()[1], False, "origin's default another branch, the workflow naming none: main's baseline is read")
git(b.repos / NOTES, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
b.settle()

prof = a.conf / "aurora/scopes/duo.json"
prof.write_text(json.dumps({**json.loads(prof.read_text()), "findings_max": 3}))
check("changed: profile" in a.open()[1], True, "a profile edited on one berth: a change there")
a.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "  two berths that hold it apart do not wake each other")
b.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "  after the other's pass too")
prof.write_text(json.dumps({**json.loads(prof.read_text()), "findings_max": 4}))
check("changed: profile" in a.open()[1], True, "  and the next edit is a change")
a.settle()
last = json.loads((b.state / "duo.complete.json").read_text())
old_cut = (dt.datetime.now().astimezone() - dt.timedelta(days=20)).isoformat()
(b.state / "duo.complete.json").write_text(json.dumps({**last, "cutoff": old_cut}))
(T / "opening.json").write_text(b.run("open", "duo", "--day", "2026-11-07", "--json").stdout)
r = subprocess.run([sys.executable, "-c", RUN.replace("sys.exit(ev.main(sys.argv[1:]))", "import json, scope_packet as p\n"
                    "_, sc, _, _, _, lens = ev.resolve_scope_one('duo'); print(p.opened(ev, sc, lens, json.load(open(sys.argv[1])))[1].isoformat())"),
                    str(T / "opening.json")], capture_output=True, text=True, env=b.env)
check(r.stdout.strip(), old_cut, "the packet's window goes back to this berth's own last pass, from which its sessions are judged")
b.settle()

print("baselines: a pass under another text is no baseline of this one's")
profs = [berth.conf / "aurora/scopes/duo.json" for berth in (a, b)]
one = {**json.loads(profs[1].read_text()), "findings_max": 3}
two = {**one, "exclude": {"todo": {"reason": "not read", "review": "2099-01-01"}}}


def hold(text, *at):
    for f in at or profs:
        f.write_text(json.dumps(text))


hold(one)
a.settle()
b.settle()
hold(two)
b.settle()
hold(one)
check((a.open(), b.open()), ((True, ""), (False, "changed: profile")), "an edit taken back, nothing landed: quiet, but on the berth whose own last pass ran under it")
hold(two)
work(T / "seed-duo-app", "TODO.md")
b.settle()
hold(one)
check(["git" in x.open()[1] for x in (a, b)], [True, True], "  with work landed that only the pass under the edit has read: a change")
a.settle()
check((a.open(), b.open()), ((True, ""), (False, "changed: profile")), "  until a pass under the text taken back to, and one of its own on the berth that ran the edit")
b.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "    once")
hold(two, profs[0])
a.settle()
work(T / "seed-duo-app", "TODO.md")
b.settle()
check(("changed: git" in a.open()[1], b.open()), (True, (True, "")), "two berths that hold it apart: each reads what landed under its own")
a.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "  once, and neither's pass wakes the other")
hold({**two, "findings_max": 5}, profs[0])
a.settle(land=False)
check("changed: profile" in a.open()[1], True, "an edit whose pass was never committed: still a change on the berth that ran it")
b.settle()
check("changed: profile" in a.open()[1], True, "  after another berth's committed pass too")
hold({**one, "exclude": {"research": {"reason": "not read", "review": "2099-01-01"}}})
(a.log / "research.jsonl").write_text('{"night": 1}\n')
a.settle()
b.settle()
hold(one)
b.settle()
check(a.open()[0], False, "a source both berths' texts left out, taken in: the other's pass has not read this one's own log")
a.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "  until its own pass, and that wakes the other no more")
hold(two)
work(a.repos / APP, push=False, branch="aside")
a.settle()
b.settle()
hold({**one, "findings_max": 7})   # a text no pass ran under: the other's next starts from the manifest these left
b.settle()
check(a.open()[0], False, "  nor a branch only this one holds, whose heads ride on in the other's manifest")
a.settle()
since = json.loads((a.state / "duo.complete.json").read_text())["cutoff"]
(a.conf / "repos.json").write_text(json.dumps({"repos": {NOTES: {}, APP: {}}, "scopes": {"duo": {"repos": [NOTES]}}}))
talk = a.top / "login/.claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(a.repos / APP))
talk.mkdir(parents=True)
(talk / "s1.jsonl").write_text(json.dumps({"type": "user", "origin": {"kind": "human"}, "message": {"content": "Fix the button"}}) + "\n")
a.settle()
check(a.open(), (True, ""), "an owner's session in a repo this berth's registry entry left out")
a.registry()
b.settle()
quiet, why = a.open()
check((quiet, "sessions" in why), (False, True), "  the entry put back: a change, after the other berth's pass too")
check(json.loads((a.state / "duo.opening.why.json").read_text())["own_since"], since, "  and the packet's window goes back to this berth's last pass under that entry")
git(a.repos / APP, "switch", "-q", "main")   # one text on both again, for the cases below
a.settle()
b.settle()
check((a.open(), b.open()), ((True, ""), (True, "")), "  until its own")

print("baselines: a berth's local heads are its own")
work(b.repos / APP, push=False, branch="side")
check((a.open()[0], b.open()[0]), (True, False), "an extra local branch wakes the berth that holds it, no other")
b.settle()
mine = {k: v for k, v in b.refs().items() if ":local:" in k}
check((a.open()[0], b.open()[0]), (True, True), "  once: that berth's pass has seen it")
check({k: v for k, v in a.refs().items() if k in mine}, mine, "  and its keys ride on in the other's next manifest")
a.settle()
check(b.open()[0], True, "  so the other's pass wakes it no more")

print("baselines: which committed manifest is the baseline")
good = json.loads((a.state / "duo.complete.json").read_text())
land_manifest({**good, "cutoff": dt.datetime.now().astimezone().isoformat(), "refs": {k: ["--all"] for k in good["refs"]}})
check("changed: git" in b.open()[1], True, "heads that are no commit ids: a change, never an option git would take")
a.settle()
b.settle()
work(T / "seed-duo-app")
a.settle(land=False)
quiet, why = a.open()
check((quiet, "changed: git" in why, "no commit" in why), (False, True, False), "older than the local one: the committed one is read, on every berth")
a.settle()
newer = json.loads((a.state / "duo.complete.json").read_text())
land_manifest(newer, tamper={**newer, "refs": good["refs"]})
check((a.open()[0], b.open()[0]), (True, True), "tampered: a hash its receipt does not name is none, and the one before it stands")
ahead = {**newer, "cutoff": "2999-01-01T00:00:00+00:00", "refs": {}}
land_manifest(ahead)
check(b.open()[0], True, "  one cut off ahead of the clock is none")
git(T / "desk", "pull", "-q", "--ff-only")
for f in (T / "desk/evolve").glob("*-manifest.json"):
    f.unlink()
git(T / "desk", "commit", "-qam", "no manifests")
git(T / "desk", "push", "-q", "origin", "HEAD")
old = {**newer, "refs": {hashlib.sha256(str(a.repos / r).encode()).hexdigest()[:16]: [] for r in (NOTES, APP)}}
land_manifest(old)
for berth in (a, b):
    (berth.state / "duo.complete.json").write_text(json.dumps(old))
check([("no complete pass yet" in why, quiet) for quiet, why in (a.open(), b.open())], [(True, False)] * 2,
      "an old manifest, its keys hashed from paths: no baseline on any berth, committed or local")
a.settle()
check((a.open()[0], b.open()[0]), (True, False), "  one full pass sets the new keys, and a branch only the other berth holds wakes that berth once more")
b.settle()
check((a.open()[0], b.open()[0]), (True, True), "  then quiet on both")

print("baselines: a member one berth of two holds")
a.registry({"hosts": [a.name]})
b.registry({"hosts": [a.name]})
shutil.rmtree(b.repos / APP)
quiet, why = b.open()
check((quiet, "changed: git" in why), (False, True), "gone from a berth that watched it: a change there")
kept = [(b.state / ("duo%s.json" % s)).read_text() for s in ("", ".opening")]
check((a.name in why, [a.name in x or '"why"' in x for x in kept]), (True, [False, False]), "  a `why` that names a host is printed and kept beside the manifest, never in it")
r = subprocess.run([sys.executable, "-c", RUN.replace(str(FORGE), "").replace("['/' + common.repo_key(m) + '.git']", "[]"), "open", "duo", "--json"],
                   capture_output=True, text=True, timeout=90, env=b.env)
check("no `github` address in the registry for a repo not cloned here: duo-app" in r.stdout, True, "  a registry with no address for it: the reason says so")
(b.log / a.name / "calls").mkdir(parents=True)
(b.log / a.name / "calls" / (dt.date.today() - dt.timedelta(days=1)).isoformat()).with_suffix(".csv").write_text("project,calls\n")   # its usage share, no work in it
a.settle()
check(b.open()[0], False, "  until that berth's own pass")
b.settle()
check((a.open()[0], b.open()[0]), (True, True), "then quiet on both: the berth without it reads its origin's heads")
theirs = {k: v for k, v in a.refs().items() if k.startswith(key(APP))}
check({k: b.refs().get(k) for k in theirs}, theirs, "  its keys ride on in the manifest of the berth without it")
work(T / "seed-duo-app")
check((a.open()[0], b.open()[0]), (False, False), "work landed there wakes the berth without it too")
b.settle()
check((a.open()[0], b.open()[0]), (True, True), "  and that berth's pass settles it for the one that holds it")

(b.log / a.name / "calls" / dt.date.today().isoformat()).with_suffix(".csv").write_text("project,calls\n%s,3\n" % APP)
quiet, why = b.open()
check((a.open()[0], quiet, "off-yard-calls" in why), (True, False, True), "the calls of an unheld member wake the berth whose usage share has them")
b.settle()
a.settle()
check((a.open()[0], b.open()[0]), (True, True), "  once: its marks ride on through the other berth's pass")

print("baselines: what cannot be read is a change, and the heads known ride on")
known = b.refs()[key(APP) + ":origin"]
gone, there = FORGE / "away.git", FORGE / (APP + ".git")
there.rename(gone)
quiet, why = b.open()
check((quiet, "changed: git" in why, b.refs()[key(APP) + ":origin"]), (False, True, known), "an unheld member whose origin does not answer")
quiet, why = a.open()
check((quiet, "1 of its repos not fetched" in why, a.refs()[key(APP) + ":origin"]), (False, True, known), "an unfetched one")
gone.rename(there)
out = a.patched("b.FETCH_ALL = 10", "open", "duo", "--json")
check(("ran out" in out, "did not answer" in out), (True, False), "repos the time for all of them left unasked: said so, no origin blamed")
out = a.patched("import types\nclock, real, b.FETCH_ALL = [0], b.ask_origin, 100\nb.time = types.SimpleNamespace(monotonic=lambda: clock[0])\n"
                "def cut(repo, args, s):\n    if args[0] != 'fetch': return real(repo, args, s)\n    clock[0] += s\nb.ask_origin = cut",
                "open", "duo", "--json")
check(("2 of its repos not fetched: the 100 s" in out, "did not answer" in out), (True, False), "  and so is a fetch that time cut short")
check(a.open()[0], True, "  quiet again once it answers")
head = a.repos / APP / ".git/HEAD"
text = head.read_text()
head.unlink()
quiet, why = a.open()
check((quiet, "changed: git" in why, a.refs()[key(APP) + ":origin"]), (False, True, known), "an unreadable repository")
head.write_text(text)

print("baselines: a berth with no North Star")
star = a.conf / "sextant/north-star.json"
star.write_text('{"goals": ["one"]}')
check((a.open(), b.open()[0]), ((False, "new records since the last complete pass: north-star"), True), "made on one: new there, its hash no change by itself")
b.settle()
check("north-star" in a.open()[1], True, "  still, after a pass of the berth without the file, which leaves no hash of it")
a.settle()
check((a.open()[0], b.open()[0]), (True, True), "  on either side")
b.settle()
check(a.open()[0], True, "  and the hash known rides on through the pass of a berth without the file")
star.write_text('{"goals": ["two"]}')
quiet, why = a.open()
check((quiet, "north_star" in why), (False, True), "  so a changed one is still a change")
star.unlink()
a.settle()
b.settle()
star.write_text('{"goals": ["two"]}')
b.settle()
check("north-star" in a.open()[1], True, "back on a berth whose own last pass had none: new there, whoever passed since")
a.settle()
check(a.open()[0], True, "  until its own pass")
print("evolve-baselines: %s" % ("%d failed" % fails if fails else "all ok"))
sys.exit(bool(fails))

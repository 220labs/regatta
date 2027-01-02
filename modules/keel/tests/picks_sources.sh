#!/usr/bin/env bash
# S19: source policy, verdict caching and real intake with fixture Git trees and a recording Jev request.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
_SL="$D/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$D/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d) || exit 1
T=$(cd "$T" && pwd -P) || exit 1
trap 'rm -rf "$T"' EXIT
. "$D/config.sh"; keel_config "$T/config"; keel_git_config "$T/git-config"
B="$(cd "$D/../bin" && pwd)"
export HOME="$T/source-user" MEMO_STATE_DIR="$T/source-state" MEMO_SHEEP_STATE="$T/source-pins"
cat > "$T/condition-sources.py" <<'PY'
import contextlib, io, json, os, subprocess, sys, time
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

T, CFG = Path(os.environ["T"]), Path(os.environ["REGATTA_CONFIG"])
assert str(CFG).startswith(str(T) + "/") and str(Path.home()).startswith(str(T) + "/")
P = Path.home() / "projects"
P.mkdir(parents=True)
(CFG / "regatta/projects").write_text(str(P) + "\n")
(CFG / "regatta/guarded").write_text("sealed\n")
(CFG / "wharf").mkdir(exist_ok=True)
(CFG / "keel").mkdir(exist_ok=True)
registry = CFG / "wharf/repos.json"
reg = {"repos": {s: {} for s in ("open", "org/app", "other/app", "org/alias", "org/team")},
       "scopes": {"private": {"confidential": True, "repos": ["client/*", "team/locked"]}}}
registry.write_text(json.dumps(reg))
os.environ["CLAUDE_REPOS_JSON"] = str(registry)
table = CFG / "models.json"
table.write_text(json.dumps({"defaults": {"jev": {"model": "jev-1.14.0"}},
                            "sites": {"keel.letter-condition": {"kind": "classify", "provider": "jev"}}}))
os.environ["GATE_TABLE"] = str(table)
doc = ("# Roads\n\n- **D1 — go?**\n  - A — one road\n  - B — another road\n\n"
       "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n  B - with tests\n")
def git(top, *args):
    return subprocess.run(["git", "-C", str(top), *args], check=True, capture_output=True, text=True)
def repo(path):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "maintenance.auto", "false")
    git(path, "config", "gc.auto", "0")
    (path / "docs").mkdir()
    (path / "docs/d.md").write_text(doc)
    git(path, "add", "-A")
    git(path, "commit", "-qm", "design")
    return path
open_r, app, other, target, secret, team = [repo(P / s) for s in
                                         ("open", "org/app", "other/app", "myrepo", "client/secret", "org/team")]
wt = T / "app-wt"
git(app, "worktree", "add", "-q", str(wt), "-b", "topic")
(P / "org/alias").symlink_to(target, target_is_directory=True)
(open_r / "notes").mkdir()
(open_r / "sub").mkdir()
(open_r / "docs/to-listed.md").symlink_to(target / "docs/d.md")
(open_r / "docs/to-secret.md").symlink_to(secret / "docs/d.md")
(secret / "docs/to-open.md").symlink_to(open_r / "docs/d.md")
(P / "client/open-alias").symlink_to(open_r, target_is_directory=True)
(open_r / "docs/private-hop").symlink_to(secret / "docs", target_is_directory=True)
(secret / "d.md").symlink_to(open_r / "docs/d.md")
hop = open_r / "docs/private-hop/../d.md"   # final target open; the shared judge must retain the confidential hop
sys.argv = ["keel"]
k = SourceFileLoader("keel_sources", os.environ["KEEL"]).load_module()
c, gate = k._conditions(), k._gate()
j = gate._jev_module()
k._gate = lambda: gate
calls, logs, jlogs = [], [], []
def request(method, path, body, key, timeout, attempts):
    calls.append(body)
    return {"model": "jev-1.14.0", "answers": {
        n: {"noul": 0.95 if q["instructions"].startswith(c.QUESTIONS["accepts"][0]) else 0.02}
        for n, q in body["questions"].items()}}, "fixture", 1
j._request, j._key_and_path = request, lambda: ("stub", None)
gate._log, j._log = logs.append, jlogs.append
options = [("A", "one road"), ("B", "another road")]
pairs = [("B - with tests", options)]
def judge(where, **kw):
    with contextlib.redirect_stderr(io.StringIO()):
        return k.judge_conditions(where, pairs, **kw)
def judge_all(where, many):
    with contextlib.redirect_stderr(io.StringIO()):
        return k.judge_conditions(where, many)
def refused(rep, final=True):
    assert not rep["verdicts"] and rep["why"] and rep["final"] is final, rep
def fresh(name):
    os.environ["MEMO_STATE_DIR"] = str(T / ("source-cache-" + name))
    c._CACHE.clear()

fresh("labels")
first = judge(app, raw_source=app / "docs/d.md")
assert first["picked"] == 1 and len(calls) == 4, first
assert judge(wt, raw_source=wt / "docs/d.md")["verdicts"] == first["verdicts"]
assert judge(app / "docs", call=False)["verdicts"] == first["verdicts"] and len(calls) == 4
assert judge(other)["picked"] == 1 and len(calls) == 8
assert {r["source"] for r in logs} == {"org/app", "other/app"} == {r["source"] for r in jlogs}
assert all(str(P) not in json.dumps(body) for body in calls), calls
assert judge(open_r)["picked"] == 1
before = len(calls)
refused(judge(P / "client/open-alias", call=False))   # warm yes, confidential alias
for raw, parent in ((secret / "docs/to-open.md", open_r), (open_r / "docs/to-secret.md", open_r), (hop, open_r)):
    refused(judge(parent, raw_source=raw))
assert len(calls) == before
# A previous short claim can refuse an otherwise open primary source. The primary owns the label and the keys.
assert gate._vet(gate.resolve(c.SITE), str(team), None)[1].label == "org/team"
refused(judge(team))   # old repo_name is team, an upward claim on team/locked
# Both privacy failures and unread policy block a warm hit, including read-only polls, before loading the cache.
with patch.object(k, "never_mirrored", return_value=None), patch.object(c, "_load", return_value={}) as load:
    registry.write_text("{")
    refused(judge(open_r, call=False), final=False)
    assert not load.called
    registry.write_text(json.dumps(reg))
    missing = SimpleNamespace(resolve=gate.resolve, vet=lambda *a, **kw: None,
                              classify=lambda *a, **kw: calls.append("must not send"))
    with patch.object(k, "_gate", return_value=missing):
        refused(judge(open_r, call=False), final=False)
        refused(judge(open_r), final=False)
    assert not load.called and len(calls) == before
# An unknown name can retain guarded evidence; finality comes from the same vet's Verdict, never error text.
sealed = repo(P / "sealed")
(sealed / "loop").symlink_to("loop")
with patch.object(k, "never_mirrored", return_value=None):
    r = c.judge(k, pairs, "open", raw_source=sealed / "loop/d.md", call=False)
refused(r)
# Refusal at classify's send clears even this pass's warm hits. A torn snapshot remains a passing failure.
v = j.Verdict(j.named(str(open_r)), "confidential", False, True)
def changed(site, items, ask, labels, **kw):
    if ask == c.QUESTIONS["accepts"][0]:
        raise RuntimeError("vendor down")
    raise gate.GateError("changed", refused=v)
for torn in (False, True):
    v = v._replace(torn=torn)
    with patch.object(gate, "classify", side_effect=changed):
        refused(judge_all(open_r, pairs + [("B - with docs", options)]), final=not torn)
assert len(calls) == before
# The private helper accepts repo identities only. Relative paths are judged in the worktree, never as notes.
nm = CFG / "keel/never-mirrored"
nm.write_text("notes\nmyrepo\n")
assert c.refusal(k, "notes")[1]
cwd = os.getcwd()
try:
    for base, raw in ((open_r, "./notes"), (open_r / "sub", "../notes"), (open_r, "~" + "/projects/open/notes")):
        os.chdir(base)
        assert k.condition_fence(raw)[0] is None, k.condition_fence(raw)
        assert judge(raw)["verdicts"], raw
        refused(c.judge(k, pairs, raw), final=False)   # no raw path in the identity slot
    os.chdir(P)
    refused(judge(open_r, raw_source="./org/alias/docs/d.md"))
    refused(judge(P / "org/alias"))
    refused(judge(open_r, raw_source=open_r / "docs/to-listed.md"))
finally:
    os.chdir(cwd)
assert len(calls) == before
# Whole-repo matching stays as on main: a file, arbitrary alias or enclosing repo is no new whole-repo rule.
nm.write_text("open/docs/d.md\norg\nintermediate\n")
(P / "intermediate").symlink_to(open_r, target_is_directory=True)
nested = repo(open_r / "nested")
for where, raw in ((open_r, open_r / "docs/d.md"), (open_r, P / "intermediate/docs/d.md"), (app, app / "docs/d.md"),
                   (nested, nested / "docs/d.md")):
    assert k.condition_fence(where)[0] is None
    assert judge(where, raw_source=raw)["verdicts"]
nm.write_text("")
# Unregistered paths and absolute keys with the same leaf store no verdict, only an opaque row per checkout for a failure.
clones = [repo(T / s / "app") for s in ("outside-a", "outside-b", "absolute")]
reg["repos"][str(clones[2])] = {}
registry.write_text(json.dumps(reg))
fresh("outside")
for clone in clones:
    before = len(calls)
    for n in (4, 8):   # a Save whose push failed is judged again by the next plumb: the same yes, never an empty reading
        assert judge(clone, retry=False)["picked"] == 1 and len(calls) == before + n
    assert not c._path(k).exists() or str(clone) not in c._path(k).read_text()
for clone in clones:
    with patch.object(gate, "classify", side_effect=RuntimeError("vendor down")):
        assert not judge(clone, retry=False)["verdicts"]
    before = len(calls)
    assert not judge(clone, retry=False)["verdicts"] and len(calls) == before
store = json.loads(c._path(k).read_text())
assert len(store) == 3 and all("failed" in row and "pick" not in row for row in store.values()), store
assert all(str(clone) not in c._path(k).read_text() for clone in clones)
assert c.judge(k, pairs, "app", raw_source=clones[0], retry=False, now=time.time() + 3601)["picked"] == 1
assert judge(clones[2])["picked"] == judge(clones[2], retry=False)["picked"] == 1   # a verdict ends the failure's hold
registry.unlink()   # the missing-registry control keeps S5's behaviour
assert judge(clones[1], retry=True)["picked"] == 1
registry.write_text(json.dumps(reg))
# Real intake roads, with only external reads/provenance stubbed: raw links survive and target/parent fences hold.
fresh("roads")
answers = T / "source-answers.json"
answers.write_text(json.dumps({"items": {"D1": "B - with tests"}}))
before = len(calls)
with patch.object(k, "unowned_answers", return_value=set()), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    for raw in (secret / "docs/to-open.md", open_r / "docs/to-secret.md", hop):
        Path(raw).write_text(doc)
        assert k.main(["conditions", str(raw), "--judge"]) == 0
        assert k.main(["merge", str(raw), str(answers), "--write"]) == 0
        assert "(judged " not in Path(raw).read_text()
    # light takes the original memo spelling even though it opens the resolved target's checkout.
    q = "D1 — go?"
    uses = {"u": (1, {"questions": [{"question": q}]})}
    results = {"u": (2, {"answers": {q: "B - with tests"}})}
    with patch.object(k, "light_unattended", return_value=""), patch.object(k, "light_review"), \
         patch.object(k, "light_transcripts", return_value=["fixture"]), patch.object(k, "light_records", return_value=(uses, results)):
        (open_r / "docs/d.md").write_text(doc)
        assert k.light_write(str(secret / "docs/to-open.md"), "fixture") == 0
    # Pull's direct intake and both released-pick roads keep the raw memo. No fetch, merge or wake runs here.
    real_git = k.git
    raw = str(secret / "docs/to-open.md")
    git(open_r, "remote", "add", "origin", "https://github.com/example/open.git")
    def pull_git(top, *args, **kw):
        if args[0] in ("merge-base", "status", "merge"):
            if args[0] == "merge":
                (open_r / "docs/d.md").write_text(doc)
            return SimpleNamespace(stdout="", stderr="", returncode=0 if args[0] != "merge-base" else ancestor)
        return real_git(top, *args, **kw)
    with patch.object(k, "fetch", return_value=None), patch.object(k, "git", side_effect=pull_git), \
         patch.object(k, "wake_answer_park"), patch.object(k, "answer_others", return_value=set()), \
         patch.object(k, "nopick_holds", return_value={"D1": "fixture"}):
        for ancestor in (0, 1):
            (open_r / "docs/d.md").write_text(doc if ancestor == 0 else doc.replace("  B - with tests\n", ""))
            assert k.pull(raw) == 0
            assert "(judged " not in (open_r / "docs/d.md").read_text()
assert len(calls) == before
# Sheep's session and branch-blob roads reach the actual judge. Stop at that boundary before receipts or commits.
class Reached(BaseException):
    pass
real_judge, reached = k.judge_conditions, []
key = "open@claude/fixture:docs/d.md"
pin = {"space": "fixture", "saves": []}
loc = {"top": open_r, "branch": "claude/fixture", "rel": "docs/d.md", "slug": None,
       "key": key, "base": git(open_r, "rev-parse", "HEAD").stdout.strip(), "text": doc}
def boundary(where, pairs_, **kw):
    reached.append(kw["raw_source"])
    rep = real_judge(where, pairs_, **kw)
    if plumbing:
        assert rep["verdicts"], rep
    else:
        refused(rep)
    raise Reached()
with contextlib.ExitStack() as stack:
    for name, value in {"pins": {key: pin}, "doc_page": pin, "sheep_key": "stub", "Mcp": None,
                        "sheep_comments": {"comments": []}, "drain_saves": None, "team_read": False,
                        "missed_view": None, "fence_unread": None, "keep_git_answers": None,
                        "landed_answer_refusal": None, "_main_branch_refusal": None,
                        "sheep_where": (open_r / "docs/d.md", open_r, "claude/fixture", "docs/d.md", None, key, "open"),
                        "plumb_where": loc, "saves_priority": {}}.items():
        stack.enter_context(patch.object(k, name, return_value=value))
    stack.enter_context(patch.object(k, "sheep_answers", side_effect=lambda *a, **kw:
                                    ({"items": {"D1": "B - with tests"}, "comments": [], "feedback": ""}, [], [])))
    stack.enter_context(patch.object(k, "git", side_effect=lambda top, *a, **kw:
                                    SimpleNamespace(stdout="", returncode=0) if a[0] == "status" else real_git(top, *a, **kw)))
    stack.enter_context(patch.object(k, "judge_conditions", side_effect=boundary))
    for plumbing in (False, True):
        try:
            k.sheep_pull(key if plumbing else raw, write=True, plumb=plumbing)
        except Reached:
            pass
assert reached == [raw, open_r], reached
# The original merge parent fence still holds when the memo points to an open target.
nm.write_text("secret\n")
refused(judge(secret / "docs", raw_source=secret / "docs/to-open.md"))
loose = T / "loose.md"
loose.write_text(doc)
(open_r / "docs/no-checkout.md").symlink_to(loose)
refused(judge(open_r, raw_source=open_r / "docs/no-checkout.md"), final=False)
print("ok S19 source vet, cache and intake")
PY
KEEL="$B/keel" T="$T" python3 "$T/condition-sources.py"

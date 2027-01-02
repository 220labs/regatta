"""The cases of tests/ops_scopes.sh, which makes the scratch folders: python3 ops_scopes_cases.py <bin/ops> <scratch>."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

OPS, T = sys.argv[1], Path(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("ops", OPS)
ops = importlib.util.module_from_spec(importlib.util.spec_from_loader("ops", loader))
loader.exec_module(ops)
S, LOGS = ops.ops_scopes, T / "logs"
OWN = T / "projects" / "secret" / ".git" / "ops-desk"
FILES = ("intake.jsonl", "ops-verdicts.jsonl", "intake-state.json", "classify-state.json")
NOW, DAY = 1800000000, "2027-01-15T08:00:00Z"
fails = 0


def check(got, want, what):
    global fails
    print("  ok   " + what if got == want else "  FAIL %s: got %r, want %r" % (what, got, want))
    fails += got != want


REG = {"machine_account": "acct-bot",
       "repos": {"alpha": {"github": "acme/alpha"}, "den": {"github": "vlt/den"}, "secret": {"github": "vlt/secret"}},
       "scopes": {"lab": {"repos": ["alpha"]}, "conf": {"confidential": True, "yard": "box", "repos": ["den", "secret"]}}}
GH, READ, GATE, WRITES = {}, [], [], []


def issue(n, slug, title="a planted title", updated=DAY, body="planted words", labels=("bug",)):
    return {"id": n, "number": n, "state": "open", "title": title, "body": body, "created_at": updated, "updated_at": updated,
            "labels": [{"name": x} for x in labels], "user": {"login": "acct-guest"}, "author_association": "MEMBER",
            "html_url": "https://github.com/%s/issues/%d" % (slug, n), "repository_url": "https://api.github.com/repos/" + slug}


def read_repo(slug, since, csince=None, reconcile=False):
    READ.append(slug)
    got = GH.get(slug, [])
    return got, [], None, None


def gh_json(path, jq=None):
    if path.startswith("search/"):
        return {"total_count": 0}
    slug, n = path[len("repos/"):].split("/issues/")
    return next(i for i in GH[slug] if i["number"] == int(n))


def run_gate(items, sources):
    GATE.extend(items.values())
    pick = {"importance": "2", "urgency": "2", "cost": "s", "clarity": "clear"}
    return {d: ({i: v for i in items}, None) for d, v in pick.items()}, 0.01 * len(items), {"provider": "stand-in"}


def gh_write(method, path, body):
    WRITES.append((method, path))


ops.read_repo, ops.gh_json, ops.run_gate, ops.gh_write, ops.gate_down = read_repo, gh_json, run_gate, gh_write, lambda: None
ops.common.read_registry = lambda *a, **k: (REG, False)
ops.common.host_name = lambda: "box"


def rows(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def obj(path):
    return json.loads(path.read_text()) if path.exists() else {}


def shared():
    """Every byte of the log dir, which the board, the digest and plumb's publisher read, and nothing else of the desk's."""
    return b"".join(p.read_bytes() for p in sorted(LOGS.rglob("*")) if p.is_file()).decode()


def both():
    return {p: p.read_bytes() for d in (LOGS, OWN) for p in (d / f for f in FILES) if p.exists()}


def per_repo(where):
    return Counter(r["repo"] for f in FILES[:2] for r in rows(where / f) if r.get("repo"))


def old_row(repo, slug, n, **kw):
    return dict({"seen": NOW - 9, "repo": repo, "slug": slug, "scope": None, "event": "seen", "state": "open", "number": n,
                 "kind": "bug", "label": "bug", "body_sha": "b%d" % n, "url": "https://github.com/%s/issues/%d" % (slug, n)}, **kw)


def before(cand=None):
    """The shared files as an ops from before S7 left them, and a fresh set of checkouts: only `secret` has one here."""
    for d in (LOGS, T / "projects"):
        shutil.rmtree(d, ignore_errors=True)
    for p in (LOGS, T / "projects" / "alpha" / ".git", T / "projects" / "secret" / ".git"):
        p.mkdir(parents=True)
    its = [old_row("secret", "vlt/secret", 1), old_row("alpha", "acme/alpha", 1), old_row("den", "vlt/den", 2), old_row("secret", "vlt/secret", 3),
           old_row(None, "vlt/unlisted", 4, event="item", project="org/vlt/1"), old_row("was-den", "vlt/den", 5), old_row("alpha", "acme/alpha", 6)]
    (LOGS / FILES[0]).write_text("".join(json.dumps(r) + "\n" for r in its))
    vs = [{"ts": NOW - 50, "key": "%s#%d" % (r, n), "repo": r, "number": n, "kind": "bug", "would": "none", "rung": 2, "scope": sc}
          for r, n, sc in (("secret", 1, "conf"), ("alpha", 1, "lab"), ("gone", 7, "conf"), ("den", 2, "conf"))]
    (LOGS / FILES[1]).write_text("".join(json.dumps(r) + "\n" for r in vs))
    state = {"since": DAY, "edge": [], "reconciled": NOW, "open": {"1": {"number": 1, "kind": "bug", "created": NOW}}}
    (LOGS / FILES[2]).write_text(json.dumps({"as_of": NOW, "repos": {"alpha": state, "secret": state, "den": state}}))
    (LOGS / FILES[3]).write_text(json.dumps({
        "offset": (LOGS / FILES[0]).stat().st_size, "done": {"alpha#1": ["b1", "bug"], "secret#1": ["b1", "bug"], "den#2": ["b2", "bug"]},
        "aside": {"secret#3": ["b3", "bug"]}, "pending": {"secret#3": {"row": its[3], "tries": 1}}, "cand": cand or {}}))
    for x in (GH, READ, GATE, WRITES):
        x.clear()
    GH.update({"acme/alpha": [], "vlt/secret": [], "vlt/den": []})


print("the move")
before()
was, size = per_repo(LOGS), (LOGS / FILES[0]).stat().st_size
at = (LOGS / FILES[0]).read_bytes().index(b'"number": 6')
_, said, why, read = ops.ingest(NOW)
check((why, read), (None, 4), "the pass reads the open repo, the logbook and the scope's two")
check([w for w in ("secret", "vlt/", "den", "gone#7") if w in shared()], [], "nothing of the scope is left in the log dir")
now_ = per_repo(OWN)
check((dict(now_ + per_repo(LOGS)), dict(per_repo(LOGS))), (dict(was), {"alpha": 3}), "every row moved: the counts per repo before and after agree")
check([r["slug"] for r in rows(OWN / FILES[0]) if not r["repo"]], ["vlt/unlisted"], "a repo the registry does not list, of an owner the scope holds whole, is the scope's")
check(((LOGS / FILES[0]).stat().st_size, (LOGS / FILES[0]).read_bytes().index(b'"number": 6')), (size, at), "the open rows stand where they stood, so no reader's offset is wrong")
check((sorted(obj(LOGS / FILES[2])["repos"]), sorted(obj(OWN / FILES[2])["repos"])), (["acme/logbook", "alpha"], ["den", "secret"]), "the intake's state is split")
mine = obj(OWN / FILES[3])
check((sorted(obj(LOGS / FILES[3])["done"]), sorted(mine["done"]), list(mine["aside"]), mine["pending"]["secret#3"]["tries"]),
      (["alpha#1"], ["den#2", "secret#1"], ["secret#3"], 1), "and the classifier's")
check("confidential scope conf: read, 14 entries moved" in said and "secret" not in said, True, "the job's line names the scope and a number, no repo of it")
check("secret 2" in (OWN / "desk.log").read_text(), True, "the counts per repo are in the scope's own log")
check([oct(p.stat().st_mode & 0o777) for p in (OWN, OWN / FILES[0], OWN / FILES[2])], ["0o700", "0o600", "0o600"], "its folder is this user's alone")
had = both()
ops.ingest(NOW)
check([p.name for p, b in both().items() if b != had.get(p)], [], "a second run changes no byte of either set")

print("a pass")
GH.update({"acme/alpha": [issue(11, "acme/alpha", "an open title")], "vlt/secret": [issue(12, "vlt/secret")], "vlt/den": [issue(13, "vlt/den")]})
for i in (x for v in GH.values() for x in v):
    i["updated_at"] = i["created_at"] = "2027-01-15T09:00:00Z"
ops.ingest(NOW + 60)
check(([r["number"] for r in rows(LOGS / FILES[0])][-1], sorted(r["number"] for r in rows(OWN / FILES[0]) if r["event"] == "opened")), (11, [12, 13]), "a new issue's row: an open repo's shared, the scope's in its own folder")
_, said, code = ops.classify(NOW + 60)
check((code, len(GATE), "an open title" in GATE[0]), (0, 1, True), "the classifier rates the open issue, and hands no other to a model")
check([r["repo"] for r in rows(LOGS / FILES[1]) if r["ts"] > NOW], ["alpha"], "one verdict, the open issue's")
check([c["repo"] for c in ops.open_items()[0]], ["alpha", "alpha"], "the board's cards: the open repo's alone")
check(ops.digest(7, NOW + 90)["issues"], 2, "the digest counts the open issues alone")
check([w for w in ("secret", "vlt/", "den", "planted") if w in shared()], [], "nothing of the scope's new issues is in the log dir")
report = ops.ops_intake.intake_check(ops.OPS, NOW + 60)[0]
check((report["ok"], sorted(r["repo"] for r in report["repos"])), (True, ["acme/logbook", "alpha"]), "`ops intake --check` asks nothing about the scope's repos")
q = {"row": old_row("secret", "vlt/secret", 12), "tries": 0}
with contextlib.ExitStack() as stack:   # a row that stands in the shared queue all the same: the wall, not the split
    keep = ops.ops_intake.pending_rows
    stack.callback(setattr, ops.ops_intake, "pending_rows", keep)
    ops.ops_intake.pending_rows = lambda *a: ({"secret#12": q}, 0)
    GATE.clear()
    got, _, _ = ops.classify(NOW + 70)
check((GATE, got), ([], []), "a scope's issue in the classifier's own queue is not fetched, rated or written")

print("a move that does not finish")
before()
OWN.mkdir()
(OWN / "scope").write_text("conf\n")
first = (LOGS / FILES[0]).read_text().splitlines(True)
(OWN / FILES[0]).write_text(first[0] + first[2][:20])
ops.ingest(NOW)
got = [json.loads(x) for x in (OWN / FILES[0]).read_text().splitlines() if x.endswith("}")]
check(Counter(r["number"] for r in got), Counter([1, 2, 3, 4, 5]), "a copy cut short: what it held is not written twice, and the rest follows")
before()
had, keep = both(), S.add_lines
S.add_lines = lambda path, lines: keep(path, lines[1:])
_, said, _, read = ops.ingest(NOW)
S.add_lines = keep
check((per_repo(LOGS), read, "vlt/secret" in READ, sorted(obj(LOGS / FILES[2])["repos"])), (was, 2, False, ["acme/logbook", "alpha", "den", "secret"]),
      "a copy that does not read back: the shared rows and state stay, and the scope is not read in that pass")
check("conf: not read: its rows of intake.jsonl were not moved (ValueError)" in said, True, "and the job's line says so")
ops.ingest(NOW)
check((dict(per_repo(LOGS)), sorted(obj(OWN / FILES[2])["repos"])), ({"alpha": 3}, ["den", "secret"]), "the next pass moves them")

print("who has a place")
before({"secret#1": {"row": old_row("secret", "vlt/secret", 1), "slug": "vlt/secret", "by": "desk", "state": "labelled", "ts": NOW},
        "den#2": {"row": old_row("den", "vlt/den", 2), "slug": "vlt/den", "ts": NOW}})
ops.armed = lambda: (True, None)
ops.ingest(NOW)
check((list(obj(LOGS / FILES[3])["cand"]), list(obj(OWN / FILES[3])["cand"])), (["secret#1"], ["den#2"]), "a candidate the desk labelled stays until its label is back")
ops.classify(NOW)
check((WRITES, obj(LOGS / FILES[3])["cand"]), ([("DELETE", "repos/vlt/secret/issues/1/labels/ops%3Atakeable")], {}), "which the next classify sees to")
before()
shutil.rmtree(T / "projects" / "secret")
_, said, _, read = ops.ingest(NOW)
check((read, per_repo(LOGS), "conf: not read: no checkout of it here" in said, "still in the shared files" in said), (2, was, True, True), "no checkout of the scope here: it is not read, its rows stay, and the job's line says both")
check(([c["repo"] for c in ops.open_items()[0]], ops.digest(7, NOW)["issues"]), (["alpha"], 1), "the board and the digest leave them out all the same")
before()
REG["scopes"]["other"] = {"confidential": True, "yard": "box", "repos": ["secret"]}
ops.ingest(NOW)
check(("vlt/secret" in READ, per_repo(LOGS)["secret"], "secret" in obj(LOGS / FILES[2])["repos"], (OWN / "scope").exists()), (False, 3, True, False),
      "a repo two confidential scopes hold is neither read nor moved to one of them, nor its cursor dropped")
del REG["scopes"]["other"]
before()
REG["scopes"]["conf"]["repos"] = ["den"]
ops.ingest(NOW)
check(per_repo(LOGS)["secret"], 3, "a repo in no confidential scope keeps its rows where they are")
REG["scopes"]["conf"]["repos"] = ["den", "secret"]
ops.ingest(NOW + 9)
check((per_repo(LOGS)["secret"], per_repo(OWN)["secret"], sorted(obj(OWN / FILES[2])["repos"])), (0, 3, ["den", "secret"]), "and they follow it when its scope closes")

print("a checkout that changes hands")
before()
(T / "projects" / "den" / ".git").mkdir(parents=True)
ops.ingest(NOW)
DEN = T / "projects" / "den" / ".git" / "ops-desk"
(DEN / "drafts").mkdir()
(DEN / "drafts" / "one").write_text("a planted draft")
check((DEN.exists(), OWN.exists()), (True, False), "the folder stands in the scope's first checkout here")
REG["scopes"]["conf"]["repos"] = ["secret"]
kept = (DEN / FILES[0]).read_bytes()
ops.ingest(NOW + 9)
check((DEN.exists(), (OWN / FILES[0]).read_bytes() == kept, (OWN / "drafts" / "one").exists(), sorted(obj(OWN / FILES[2])["repos"])),
      (False, True, True, ["secret"]), "that checkout leaves the scope: the whole folder goes on to one it still holds")
DEN.mkdir()
(DEN / "scope").write_text("conf\n")
(DEN / FILES[0]).write_text("other bytes\n")
_, said, _, _ = ops.ingest(NOW + 18)
check((DEN / FILES[0]).exists() and "not read: its folder stands in a checkout it does not hold alone" in said, True, "one that cannot go stops the scope, and the job's line says so")
shutil.rmtree(DEN)
REG["scopes"]["conf"]["repos"] = ["den", "secret"]
REG["scopes"]["vault"] = REG["scopes"].pop("conf")
_, said, _, _ = ops.ingest(NOW + 27)
check("scope vault: not read: the mark in a checkout of it" in said, True, "a scope renamed: its folder is named as the reason, never started over")
REG["scopes"]["conf"] = REG["scopes"].pop("vault")
REG["scopes"]["conf"]["repos"] = [str(T / "projects" / "secret"), "den"]
check("conf: read" in ops.ingest(NOW + 36)[1], True, "a scope that lists a checkout by its path has a place in it")
REG["scopes"]["conf"]["repos"] = ["den", "secret"]
REG["scopes"]["other"] = {"confidential": True, "yard": "box", "repos": ["den"]}
ops.ingest(NOW + 45)
check(sorted(obj(OWN / FILES[2])["repos"]), ["den", "secret"], "a repo a second scope lists for a while keeps its cursor in the first's")
del REG["scopes"]["other"]


def checkouts(**scopes):
    """A fresh set of files, a checkout here of every repo of SCOPES ({name: its repos}), which take the place of conf."""
    before()
    REG["scopes"] = dict({"lab": {"repos": ["alpha"]}}, **{n: {"confidential": True, "yard": "box", "repos": list(ks)} for n, ks in scopes.items()})
    for k in (k for ks in scopes.values() for k in ks):
        REG["repos"].setdefault(k, {"github": "%s/x" % k})
        (T / "projects" / k / ".git").mkdir(parents=True, exist_ok=True)


def marks():
    return {str(p.parent.parent.parent.relative_to(T / "projects")): p.read_text().strip() for p in (T / "projects").rglob("scope")}


KEEP = json.dumps(REG)
for gone in ("den", "team/den"):
    checkouts(conf=[gone, "secret"])
    REG["repos"] = {gone: {"github": "vlt/den"}, "alpha": REG["repos"]["alpha"], "secret": REG["repos"]["secret"]}
    ops.ingest(NOW)
    had = (T / "projects" / gone / ".git" / "ops-desk" / FILES[0]).read_bytes()
    del REG["repos"][gone]
    REG["scopes"]["conf"]["repos"] = ["secret"]
    _, said, _, _ = ops.ingest(NOW + 9)
    check((marks(), (OWN / FILES[0]).read_bytes() == had, "conf: read" in said), ({"secret": "conf"}, True, True), "the repo whose checkout (%s) holds the folder leaves the registry: the folder goes on all the same" % gone)
shutil.copytree(T / "projects" / "secret", T / "projects" / "secret.bak")
(OWN / "desk.log").write_text("newer\n")
_, said, _, _ = ops.ingest(NOW + 18)
check((marks(), "conf: read, 1 more folders marked for it" in said), ({"secret": "conf", "secret.bak": "conf"}, True), "a copy of a checkout that differs neither stops the scope nor is touched, and is said")
(T / "projects" / "linked").symlink_to(T / "projects" / "secret")
REG["repos"]["linked"] = REG["repos"].pop("secret")
REG["scopes"]["conf"]["repos"] = ["linked"]
ops.ingest(NOW + 27)
check((OWN / FILES[0]).read_bytes() == had, True, "a checkout the registry now names by a link to it keeps its folder")
REG.update(json.loads(KEEP))
checkouts(sa=["a"], sb=["b"])
ops.ingest(NOW)
REG["scopes"]["sa"]["repos"], REG["scopes"]["sb"]["repos"] = [], ["a", "b"]
READ.clear()
_, said, _, _ = ops.ingest(NOW + 9)
check((marks(), "scope sb: read" in said, {"a/x", "b/x"} <= set(READ)), ({"a": "sa", "b": "sb"}, True, True), "a scope with its own folder is read, though another's words stand in a checkout it was given")
REG.update(json.loads(KEEP))
checkouts(sa=["a", "a2"], sb=["b", "b2"])
ops.ingest(NOW)
check(marks(), {"a": "sa", "b": "sb"}, "two scopes, a folder each")
(T / "projects" / "a" / ".git" / "ops-desk" / "one").write_text("of sa")
REG["scopes"]["sa"]["repos"], REG["scopes"]["sb"]["repos"] = ["b", "a2"], ["a", "b2"]
_, said, _, _ = ops.ingest(NOW + 9)
check((marks(), (T / "projects" / "a2" / ".git" / "ops-desk" / "one").read_text(), "not read" in said), ({"a2": "sa", "a": "sb"}, "of sa", False),
      "they trade those checkouts: each folder goes on to one its scope holds, and both are read")
checkouts(conf=["den", "secret"])
_, said, _, _ = ops.ingest(NOW)
check("a new folder started" in said, True, "a folder started is said")
(T / "projects" / "den").rename(T / "away")
_, said, _, _ = ops.ingest(NOW + 9)
(T / "away").rename(T / "projects" / "den")
_, back, _, _ = ops.ingest(NOW + 18)
check(("a new folder started" in said, "1 more folders marked for it" in back, "started" in back), (True, True, False), "its checkout away for a pass: the second folder is said as it starts, and again while both stand")
checkouts(conf=["den", "secret"])
ops.ingest(NOW)
REG["scopes"] = {"lab": {"repos": ["alpha", "den"]}, "vault": {"confidential": True, "yard": "box", "repos": ["secret"]}}
check("; 1 folders (.git/ops-desk) marked for a scope the registry does not name" in ops.ingest(NOW + 9)[1], True, "a scope renamed as its checkout leaves it: the folder left there is said")
REG["scopes"] = {"lab": {"repos": ["alpha", "den"]}}
check("marked for a scope the registry does not name" in ops.ingest(NOW + 18)[1], True, "with no confidential scope left at all, too")
checkouts(conf=["secret"])
ops.ingest(NOW)
(OWN.parent.parent).chmod(0)
READ.clear()
_, said, _, _ = ops.ingest(NOW + 9)
(OWN.parent.parent).chmod(0o755)
check(("acme/alpha" in READ, "vlt/secret" in READ, "conf: not read: a checkout of it" in said), (True, False, True), "a checkout that does not open, its rows moved before: the scope is not read, the open repos are")
(OWN / FILES[2]).write_text("[" * 200000)
READ.clear()
_, said, _, _ = ops.ingest(NOW + 18)
check(("acme/alpha" in READ, "conf: not read: its intake-state.json does not read" in said), (True, True), "so with a state of its own nested too deep to read")
REG.update(json.loads(KEEP))

print("a Project")
ITEMS = []


def item(i, slug, **kw):
    return dict({"id": "IT_%d" % i, "type": "ISSUE", "createdAt": DAY, "updatedAt": DAY, "fieldValues": {"nodes": []},
                 "content": {"__typename": "Issue", "number": i, "issueState": "OPEN", "url": "u%d" % i, "body": "planted words",
                             "repository": {"nameWithOwner": slug}, "labels": {"nodes": []}}}, **kw)


def numbers(where):
    return sorted(r["number"] or 0 for r in rows(where / FILES[0]) if r.get("event") == "item" and r.get("project") == "org/vlt/9")


ops.tokens, ops.project_items = (lambda: ({"GITHUB_TOKEN": "x"}, None)), (lambda spec, tok: ([dict(x) for x in ITEMS], False))
(T / "config" / "lighthouse" / "ops-projects").write_text("org/vlt/9\n")
before()
ITEMS[:] = [item(21, "vlt/secret"), item(22, "vlt/new"), item(23, "acme/alpha"), {"id": "IT_0", "type": "DRAFT_ISSUE", "createdAt": DAY, "updatedAt": DAY, "content": {}}]
held = ops.classify_lock()
ops.ingest(NOW)
held.close()
check((numbers(LOGS), numbers(OWN)), ([23], []), "a pass beside a classify at work writes the open item alone")
ops.ingest(NOW + 9)
check((numbers(LOGS), numbers(OWN)), ([23], [0, 21, 22]), "the next writes the scope's, a repo not listed and a draft among them, and the open one no second time")
ops.ingest(NOW + 18)
check((numbers(OWN), "owed" in obj(LOGS / FILES[2])["projects"]["org/vlt/9"]), ([0, 21, 22], False), "and the one after, nothing")
before()
ops.ingest(NOW)
ITEMS.append(item(24, "vlt/secret", updatedAt="2027-01-15T10:00:00Z"))
keep = S.add_lines


def full(path, lines):
    raise OSError("no space")


S.add_lines = full
_, said, _, _ = ops.ingest(NOW + 9)
S.add_lines = keep
check((24 in numbers(OWN), "conf: not read: its rows were not written (OSError)" in said), (False, True), "a write that fails is said")
ops.ingest(NOW + 18)
check(numbers(OWN).count(24), 1, "and its item is written by the next pass")
before()
REG["scopes"]["conf2"] = {"confidential": True, "yard": "box", "repos": ["den"]}
REG["scopes"]["conf"]["repos"] = ["secret"]
ops.ingest(NOW)
check(numbers(LOGS), [23], "an owner two scopes share: its unlisted repo's item and its draft are in no shared file")
del REG["scopes"]["conf2"]
REG["scopes"]["conf"]["repos"] = ["den", "secret"]
before()
ops.ingest(NOW)
had = obj(OWN / FILES[2])["repos"]
REG["scopes"]["conf"]["yard"] = "elsewhere"
ITEMS.append(item(25, "vlt/new", updatedAt="2027-01-15T11:00:00Z"))
ops.ingest(NOW + 9)
check((25 in numbers(OWN) + numbers(LOGS), obj(OWN / FILES[2])["repos"] == had), (False, True), "off the scope's yard, its items are left out and its state is not touched")
REG["scopes"]["conf"]["yard"] = "box"
before()
ops.ingest(NOW)
REG["scopes"]["vault"] = REG["scopes"].pop("conf")
ITEMS.append(item(26, "vlt/secret", updatedAt="2027-01-15T12:00:00Z"))
_, said, _, _ = ops.ingest(NOW + 9)
REG["scopes"]["conf"] = REG["scopes"].pop("vault")
check(("vault: not read" in said, 26 in numbers(OWN) + numbers(LOGS)), (True, False), "an item changed while its scope is stopped as renamed stands in no file")
(T / "projects" / "secret").rename(T / "away")
ITEMS.append(item(27, "vlt/secret", updatedAt="2027-01-15T13:00:00Z"))
ops.ingest(NOW + 18)
(T / "away").rename(T / "projects" / "secret")
ops.ingest(NOW + 27)
ops.ingest(NOW + 36)
check([numbers(OWN).count(n) for n in (26, 27)], [1, 1], "it is written once the scope is read again, as is one of a pass with no checkout")
(T / "config" / "lighthouse" / "ops-projects").unlink()

print("what else names a repo")
before()
st = obj(LOGS / FILES[3])
st["done"]["gone#7"] = ["b7", "bug"]
st["pending"]["was-den#5"] = {"row": old_row("was-den", "vlt/den", 5), "tries": 0}
(LOGS / FILES[3]).write_text(json.dumps(st))
with (LOGS / FILES[0]).open("a") as f:
    f.write(json.dumps(old_row("secret", "vlt/secret", 8, event="closed", outcome="recovery")) + "\n")
where = T / "projects" / "secret"
where.rename(T / "away")
d = ops.digest(7, NOW)
check((d["issues"], d["outcomes"]["recovery"]), (1, 0), "a scope's rows that still stand in the shared files are in no count of the digest")
(T / "away").rename(where)
ops.ingest(NOW)
check([w for w in ("gone#7", "was-den") if w in shared()], [], "a repo renamed or gone from the registry leaves the classifier's state too")
before()
keep = S.save
S.save = lambda path, d: keep(path, dict(d, repos={}) if "repos" in d and path.parent == OWN else d)
_, said, _, _ = ops.ingest(NOW)
S.save = keep
check((sorted(obj(LOGS / FILES[2])["repos"]), "its part of intake-state.json was not moved" in said), (["acme/logbook", "alpha", "den", "secret"], True), "a state whose copy does not read back stays shared")
before()
st = obj(LOGS / FILES[3])
st["done"]["gone#7"] = ["b7", "bug"]
(LOGS / FILES[3]).write_text(json.dumps(st))
S.save = lambda path, d: full(path, d) if path == LOGS / FILES[3] else keep(path, d)
ops.ingest(NOW)
S.save = keep
ops.ingest(NOW + 9)
check(("gone#7" in shared(), "gone#7" in obj(OWN / FILES[3])["done"]), (False, True), "a state not moved with its rows: the next pass still knows whose a repo gone from the registry was")
before()
(LOGS / FILES[1]).chmod(0)
_, said, _, _ = ops.ingest(NOW)
(LOGS / FILES[1]).chmod(0o600)
check((READ.count("acme/alpha"), "vlt/secret" in READ, "the shared ops-verdicts.jsonl does not read" in said), (1, False, True), "a shared file that does not read stops the scope, never the open repos")
before()


def refused(slug, *a, **k):
    if slug == "vlt/secret":
        raise ops.Refused("planted reason")
    return read_repo(slug, *a, **k)


ops.read_repo = refused
_, said, _, _ = ops.ingest(NOW)
ops.read_repo = read_repo
check(("confidential scope conf: 1 repos unread" in said, "planted reason" in said + shared(), "secret" in said), (True, False, False), "a scope's repo that does not read: a number in the job's line, its name and reason in its own rows")
before()
REG["repos"]["logbook"] = {"github": "acme/logbook"}
REG["scopes"]["conf"]["repos"].append("logbook")
GH["acme/logbook"] = [issue(30, "acme/logbook")]
ops.ingest(NOW)
GH["acme/logbook"] += [issue(31, "acme/logbook", updated="2027-01-15T12:00:00Z")]
opened = []
ops.ingest(NOW + 9, openings=opened)
del GH["acme/logbook"], REG["repos"]["logbook"]
REG["scopes"]["conf"]["repos"].remove("logbook")
check((opened, 31 in [r["number"] for r in rows(OWN / FILES[0]) if r["event"] == "opened"], "planted" in shared()), ([], True, False), "a logbook the scope holds: no title of it waits in a shared file")
before({"acme/logbook#9": {"row": old_row("acme/logbook", "acme/logbook", 9), "slug": "acme/logbook", "by": "desk", "state": "labelled", "ts": NOW}})
REG["scopes"]["conf"]["repos"].append("acme/*")
ops.classify(NOW)
REG["scopes"]["conf"]["repos"].remove("acme/*")
check(WRITES, [], "the open logbook under a scope's glob keeps its labels")
ops.common.read_registry = lambda *a, **k: ({}, True)
out = io.StringIO()
with contextlib.redirect_stderr(out):
    rc = ops.main(["digest"])
check((rc, "torn registry" in out.getvalue()), (3, True), "a registry that does not read: no digest, as no board card")
print("ops_scopes: %s" % ("%d FAILED" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)

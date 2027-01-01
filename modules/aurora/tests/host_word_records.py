#!/usr/bin/env python3
"""The records branches of scope-pass and evolve on a host named after a confidential scope (scope-host-names).

    host_word_records.py <bin> <core's hooks dir> <temp dir>     prints ok

An open scope's anchor gets a stand-in in the branch and the commit's identity, a confidential scope's own anchor
the host's name and git's identity, and a torn registry a refusal. Scratch repos, every name made up.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

B, HOOKS, T = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]) / "host-word"
ADDRESS = "t@" + "zeta-agent.tail.test"   # built, never one address: the publish gate reads this file
(T / "projects").mkdir(parents=True)
(T / "config" / "regatta").mkdir(parents=True)
(T / "config" / "regatta" / "projects").write_text("%s\n" % (T / "projects"))
os.environ.update(REGATTA_CONFIG=str(T / "config"), CLAUDE_REPOS_JSON=str(T / "repos.json"), GIT_AUTHOR_NAME="t",
                  GIT_COMMITTER_NAME="t", GIT_AUTHOR_EMAIL=ADDRESS, GIT_COMMITTER_EMAIL=ADDRESS)
REGISTRY = json.dumps({"repos": {"open": {}, "inside": {}},
                       "scopes": {"zeta": {"confidential": True, "repos": ["inside"]}, "pub": {"repos": ["open"]}}})
(T / "repos.json").write_text(REGISTRY)
sys.dont_write_bytecode = True
sys.path.insert(0, HOOKS)
import common  # noqa: E402

HOST = common.host_name()   # this machine's own, as a shell caller's python reads it
common._host = "zeta-agent"
evolve = common.load_source("host_word_evolve", str(B / "evolve"))
scope_pass = common.load_source("host_word_scope_pass", str(B / "scope-pass"))
DAY = "2026-01-02"


def git(repo, *a):   # cq: git-wrapper the case's own scratch repos
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def records(repo, name):
    """The raw commits evolve's and scope-pass's record make on REPO's records branch."""
    (repo / "dreams").mkdir(exist_ok=True)
    out = []
    for n, make in enumerate((lambda br, rel: evolve._plumb_commit_repo(repo, br, "main", "Evolve: x", [rel])[0],
                              lambda br, rel: scope_pass.anchor_commit({"anchor": repo, "main": "main", "scope": name}, DAY, [rel]))):
        rel = "dreams/%s-%d.md" % (DAY, n)
        (repo / rel).write_text("x\n")
        br = scope_pass.records_branch(DAY, repo)
        assert br == evolve.records_branch_name(DAY, repo), br
        out.append((br, bool(make(br, rel)), subprocess.run(["git", "-C", str(repo), "cat-file", "commit", br],
                                                            capture_output=True, text=True).stdout))
    return out


for repo in ("open", "inside"):
    subprocess.run(["git", "init", "-q", "-b", "main", str(T / "projects" / repo)], check=True)
    git(T / "projects" / repo, "commit", "-q", "--allow-empty", "-m", "init")
OWN = "claude/%s/%s-scope-pass" % (common.own_word(T / "projects" / "open"), DAY)
assert OWN.startswith("claude/node-x"), OWN
for br, made, raw in records(T / "projects" / "open", "pub"):
    assert made and br == OWN and "zeta" not in raw and "author node " in raw, (br, made, raw)
for br, made, raw in records(T / "projects" / "inside", "zeta"):
    assert made and br == "claude/zeta-agent/%s-scope-pass" % DAY and ADDRESS in raw, (br, made, raw)
# two hosts named after scopes share the word, never the branch: each record of the same file stays on its maker's own
(T / "repos.json").write_text(json.dumps({"repos": {"two": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": []}, "acme": {"confidential": True, "repos": []}, "pub": {"repos": ["two"]}}}))
bodies = []
common.repo_slug, common.token, common.find_pr = lambda url: "o/r", lambda: "t", lambda *a: None
common.open_pr = lambda slug, br, main, title, body, tok: bodies.append(body)
for tool, make in (("evolve", lambda top, rel: evolve._plumb_commit_repo(top, evolve.records_branch_name(DAY, top), "main", "E", [rel])[0]),
                   ("scope-pass", lambda top, rel: scope_pass.anchor_commit(
                       {"anchor": top, "main": "main", "scope": "pub", "records-branch": scope_pass.records_branch(DAY, top)}, DAY, [rel]))):
    origin, rel = T / ("%s.git" % tool), "dreams/%s.md" % DAY
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git(T / "projects" / "open", "push", "-q", str(origin), "main")
    made = {}
    for host, text in (("zeta-agent", "z1"), ("acme-agent", "a1"), ("zeta-agent", "z2")):
        common._host, top = host, T / tool / host / "two"
        if not top.exists():
            subprocess.run(["git", "clone", "-q", str(origin), str(top)], check=True)
        (top / "dreams").mkdir(exist_ok=True)
        (top / rel).write_text(text)
        assert make(top, rel), (tool, host)
        made[scope_pass.records_branch(DAY, top)] = text
    heads = git(origin, "for-each-ref", "--format=%(refname:short)", "refs/heads/claude/").split()
    assert sorted(made) == heads and len(heads) == 2, (tool, made, heads)
    assert all(re.fullmatch(r"claude/node-x[0-9a-f]{8}/%s-scope-pass" % DAY, h) for h in heads), heads
    assert {h: git(origin, "show", "%s:%s" % (h, rel)) for h in heads} == made, (tool, made)
assert bodies and all("from `node-x" in b and "agent" not in b for b in bodies), bodies
common._host = "zeta-agent"
(T / "repos.json").write_text('{"scopes":')
for br, made, _raw in records(T / "projects" / "open", "pub"):
    assert not made and "<no host word>" in br, (br, made)
assert git(T / "projects" / "open", "for-each-ref", "--format=%(refname:short)", "refs/heads/claude/") == OWN
# a core that has own_word but lets a bad entry's own error out: no records branch named, never a crash
real_own = common.own_word
for err in (PermissionError(13, "no", "/srv/shut"), ValueError("/srv/shut"), RuntimeError("/srv/shut")):
    def own_raises(*_a, err=err):
        raise err
    common.own_word = own_raises
    assert scope_pass.NO_HOST_WORD in scope_pass.records_branch(DAY, T / "projects" / "open"), type(err).__name__
common.own_word = real_own
# a core from before the rule (modules install apart): the host's own name and git's own identity, in the shell's face too
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": []}, "pub": {"repos": ["open"]}}}))
for name in ("own_word", "outbound_names", "commit_identity", "HostWordError"):
    delattr(common, name)
for br, made, raw in records(T / "projects" / "open", "pub"):
    assert made and br == "claude/zeta-agent/%s-scope-pass" % DAY and ADDRESS in raw, (br, made, raw)
text = (B / "weekly-run").read_text()
shell = text[text.index("core_host() {"):text.index("HOST_RULE=")]
(T / "old-regatta").write_text("#!/bin/sh\necho \"regatta: $1 not installed\" >&2\nexit 2\n")
(T / "old-regatta").chmod(0o755)
(T / "torn-regatta").write_text("#!/bin/sh\nexit 1\n")
(T / "torn-regatta").chmod(0o755)
for reg, want in (("old-regatta", [HOST, "made"]), ("torn-regatta", ["", "refused"])):
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", shell + 'core_host "$1"; commit_in "$1" commit -q --allow-empty -m x && echo made || echo refused',
                        "x", str(T / "projects" / "open")], capture_output=True, text=True,
                       env=dict(os.environ, REG=str(T / reg), HOOKS=HOOKS))
    assert r.stdout.split("\n")[:2] == want, (reg, r.stdout, r.stderr)
# the night's charts under a registry that does not read: a failure said, never a quiet week
charts = text[text.index("charts_launch() {"):text.index("# The words after `env` that start a session of its own")]
docs = T / "docs"
cwt = docs / ".claude" / "worktrees" / ("charts-" + DAY)
subprocess.run(["git", "init", "-q", "-b", "main", str(cwt)], check=True)
git(cwt, "commit", "-q", "--allow-empty", "-m", "base")
git(cwt, "checkout", "-q", "-b", "claude/x/charts")
(cwt / "chart.md").write_text("new\n")
r = subprocess.run(["bash", "-uo", "pipefail", "-c", shell + charts + '''
run_days() { echo "$day"; }; cap_note() { :; }; charts_wt_ok() { :; }; post() { echo "POST $1"; }; post_failure() { post "$@"; }
charts_launch''', "x"], capture_output=True, text=True,
                   env=dict(os.environ, REG=str(T / "torn-regatta"), HOOKS=HOOKS, DOCS_REPO=str(docs), DOCS_INDEX="", ON_LAYER="",
                            C=str(cwt), LAYER_NAME="layer", log=str(T / "charts.log"), day=DAY))
assert "FAILED charts %s: the commit in" % DAY in r.stdout and "POST " in r.stdout and "DRY none" not in r.stdout, (r.stdout, r.stderr)
assert git(cwt, "diff", "--cached", "--name-only") == "chart.md", "the charts stay staged"
print("ok")

#!/usr/bin/env python3
"""keel's commits and its wake host's branches on a host named after a confidential scope (scope-host-names).

    host_word_saves.py <bin> <core's hooks dir> <temp dir>     prints ok

A keel commit in an open repo carries a stand-in's identity, in the scope's own repo git's, and a torn registry stops
it with the doc uncommitted. A stand-in branch belongs to the one wake host it stands in for. Every name made up.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import types
from pathlib import Path

B, HOOKS, T = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]) / "host-word-saves"
ADDRESS = "t@" + "zeta-agent.tail.test"   # built, never one address: the publish gate reads this file
P = T / "projects"
P.mkdir(parents=True)
(T / "config" / "regatta").mkdir(parents=True)
(T / "config" / "regatta" / "projects").write_text("%s\n" % P)
os.environ.update(REGATTA_CONFIG=str(T / "config"), CLAUDE_REPOS_JSON=str(T / "repos.json"), GIT_AUTHOR_NAME="t",
                  GIT_COMMITTER_NAME="t", GIT_AUTHOR_EMAIL=ADDRESS, GIT_COMMITTER_EMAIL=ADDRESS)
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}, "inside": {}}, "scopes": {
    "zeta": {"confidential": True, "repos": ["inside"]}, "acme": {"confidential": True, "repos": []}}}))
sys.dont_write_bytecode = True
sys.path.insert(0, HOOKS)
import common  # noqa: E402

common._host = "zeta-agent"
keel = common.load_source("host_word_keel", str(B / "keel"))
stop_docs = keel.load_lib("stop_docs")


def saved(name, text):
    """The raw commit stop_docs' writer makes of a doc in NAME, by keel's own git()."""
    top = P / name
    if not top.exists():
        subprocess.run(["git", "init", "-q", "-b", "main", str(top)], check=True)
    (top / "d.md").write_text(text)
    stop_docs.commit(keel, top, "d.md", "Doc: d", [])
    return keel.git(top, "cat-file", "commit", "HEAD").stdout


raw = saved("open", "one\n")
assert "zeta" not in raw and "author node <node@node>" in raw and "committer node <node@node>" in raw, raw
assert ADDRESS in saved("inside", "one\n")

# a pull that rebases writes a new committer
top, far = P / "open", T / "far.git"


def git(*a):   # cq: git-wrapper the case's own scratch repos
    return subprocess.run(["git", "-C", str(top), *a], capture_output=True, text=True, check=True).stdout.strip()


git("init", "-q", "--bare", "-b", "main", str(far))
git("remote", "add", "origin", str(far))
git("switch", "-q", "-c", "claude/node/2026-01-02-d")
git("commit", "-q", "--allow-empty", "-m", "theirs")
(top / "e.md").write_text("theirs\n")
git("add", "e.md")
git("commit", "-q", "--amend", "-m", "theirs")
git("push", "-q", "-u", "origin", "HEAD")
git("reset", "-q", "--hard", "HEAD~1")
(top / "d.md").write_text("mine\n")
git("commit", "-q", "-am", "mine")
keel.locate = lambda memo: (memo, top, "claude/node/2026-01-02-d", "d.md", None)   # the origin is no GitHub
with contextlib.redirect_stdout(io.StringIO()):
    keel.pull(top / "d.md")
raw = git("cat-file", "commit", "HEAD")
assert "committer node <node@node>" in raw and git("log", "-2", "--format=%s") == "mine\ntheirs", raw

wakes = ["zeta-agent", "studio"]
keel.wake_words = lambda: wakes
fleet = {"zeta-agent": {}, "zeta-agent-gpt": {}, "studio": {}, "laptop": {}}
keel._hosts_rows = lambda: fleet


def read_fleet(rows):
    """The next pass's read of the hosts ref."""
    global fleet
    fleet = rows
    keel.PEER_MEMO.clear()


OPEN, STANDIN = str(P / "open"), "claude/node/2026-01-02-x"
assert keel.wake_branch(STANDIN, OPEN) == "zeta-agent" and keel.wake_branch("claude/studio/2026-01-02-x", OPEN) == "studio"
assert keel.wake_branch("claude/laptop/2026-01-02-x", OPEN) is None and keel.wake_branch(STANDIN, str(P / "inside")) is None
# a marked one (a day's memo, the backlog) is known the same way, and still where two wake hosts share the bare word
MARKED = ["claude/%s/2026-01-02-x" % common.own_word(OPEN, h) for h in ("zeta-agent", "acme-agent")]
assert MARKED[0].startswith("claude/node-x") and [keel.wake_branch(b, OPEN) for b in MARKED] == ["zeta-agent", None]
# a bare one may be of a host that is no wake host, or of one the fleet list does not show
for rows in ({**fleet, "acme-agent": {}}, {**fleet, "node": {}}, {}, None):
    read_fleet(rows)
    assert keel.wake_branch(STANDIN, OPEN) is None and keel.wake_branch(MARKED[0], OPEN) == "zeta-agent", rows
wakes.append("node")   # a machine so named: its own branch and a stand-in read alike
assert keel.wake_branch(STANDIN, OPEN) is None and keel.wake_branch(STANDIN, str(P / "inside")) == "node"
wakes.remove("node")
read_fleet({"zeta-agent": {}, "studio": {}})
assert keel.wake_branch(STANDIN, OPEN) == "zeta-agent"
wakes.append("acme-agent")
assert keel.wake_branch(STANDIN, OPEN) is None, "two wake hosts share the stand-in: neither is told from the other"
assert [keel.wake_branch(b, OPEN) for b in MARKED] == ["zeta-agent", "acme-agent"]

(T / "repos.json").write_text('{"scopes":')
try:
    saved("open", "two\n")
except keel.Stop as e:
    assert "nothing committed" in str(e), e
else:
    raise AssertionError("a torn registry committed")
# a stop question under a torn registry: nothing written, so the same call works once it is mended
keel.git(top, "checkout", "-q", "-f", "HEAD")
keel.git(top, "reset", "-q", "--hard")
ask = types.SimpleNamespace(repo=str(top), source="e.md#x", doc=None, option=["A=one", "B=two"], recommend="A", question="which", why="w")
stop_docs.source = lambda *a: None
for registry in ('{"scopes":', json.dumps({"scopes": {"zeta": {"confidential": True, "repos": []}}})):
    (T / "repos.json").write_text(registry)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            stop_docs.add(keel, ask)
    except keel.Stop as e:
        assert registry == '{"scopes":' and "nothing committed" in str(e), e
        assert not git("status", "--porcelain"), git("status", "--porcelain")
assert git("log", "-1", "--format=%s %cn") == "keel: record a stop question node", git("log", "-1", "--format=%s %cn")
(T / "repos.json").write_text('{"scopes":')
assert keel.wake_branch(STANDIN, OPEN) is None
# a core from before the rule (modules install apart): git's own identity, a wake host's branch by its name alone
for name in ("commit_env", "may_stand_in", "standin_hosts", "host_word", "HostWordError"):
    delattr(common, name)
assert ADDRESS in saved("open", "three\n")
assert keel.wake_branch("claude/studio/2026-01-02-x", OPEN) == "studio" and keel.wake_branch(STANDIN, OPEN) is None
print("ok")

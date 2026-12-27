#!/usr/bin/env python3
"""Sparks filing into an open repo from a host named after a confidential scope (scope-host-names).

    host_word_launch.py <bin/sparks> <the suite's temp dir>

launch_git alone, on a scratch origin with a stand-in for GitHub: no audio, no network. Prints ok.
"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

T = Path(sys.argv[2]) / "host-word"
T.mkdir()
ADDRESS = "t@" + "zeta-agent.tail.test"   # built, never one address: the publish gate reads this file
os.environ.update(CLAUDE_REPOS_JSON=str(T / "repos.json"), GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t",
                  GIT_AUTHOR_EMAIL=ADDRESS, GIT_COMMITTER_EMAIL=ADDRESS)
os.environ.pop("SPARKS_FAKE_MERGE", None)
loader = importlib.machinery.SourceFileLoader("sparks", sys.argv[1])
sparks = importlib.util.module_from_spec(importlib.util.spec_from_loader("sparks", loader))
loader.exec_module(sparks)
ORIGIN, FILM = T / "origin.git", T / "film"


def git(*a):   # cq: git-wrapper the case's own scratch repos
    return subprocess.run(["git", *a], capture_output=True, text=True, check=True).stdout.strip()


git("init", "-q", "--bare", "-b", "main", str(ORIGIN))
git("init", "-q", "-b", "main", str(FILM))
git("-C", str(FILM), "remote", "add", "origin", str(ORIGIN))
git("-C", str(FILM), "commit", "-q", "--allow-empty", "-m", "init")
git("-C", str(FILM), "push", "-q", "origin", "main")
sparks.CFG["launch"] = "pr"
bodies = []


def filed(host, registry, title):
    """(branch, why, the raw commit, the PR's body) of one memo filed from HOST."""
    (T / "repos.json").write_text(registry)
    sparks.common._host = host
    bodies.clear()
    with mock.patch.object(sparks.common, "token", return_value="t"), \
            mock.patch.object(sparks.common, "repo_slug", return_value="o/r"), \
            mock.patch.object(sparks.common, "open_pr", side_effect=lambda *a: bodies.append(a[4]) or {"html_url": "u"}):
        got, why = sparks.launch_git("film", {"dir": FILM, "main": "main"}, title + ".md", "x\n", title, "0" * 12)
    branch = (got or {}).get("branch")
    return branch, why, git("-C", str(ORIGIN), "cat-file", "commit", branch) if branch else "", "".join(bodies)


def scoped(name):
    return json.dumps({"scopes": {name: {"confidential": True, "repos": []}}})


branch, why, raw, body = filed("zeta-agent", scoped("zeta"), "one")
assert branch and branch.startswith("claude/node/"), (branch, why)
assert "zeta" not in raw and "node <node" in raw, raw
assert "`node`" in body and "zeta" not in body, body
branch, why, raw, body = filed("studio", scoped("other"), "two")
assert branch and branch.startswith("claude/studio/") and ADDRESS in raw and "`studio`" in body, (branch, why, raw, body)
branch, why, raw, body = filed("studio", '{"scopes":', "three")
assert branch is None and "registry cannot be read" in why and not body, (branch, why)
assert len(git("-C", str(ORIGIN), "for-each-ref", "refs/heads/claude/").splitlines()) == 2, "a torn registry pushed a branch"
print("ok")

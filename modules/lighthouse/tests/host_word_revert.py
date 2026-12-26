#!/usr/bin/env python3
"""hookwatch's revert on a host named after a confidential scope (scope-host-names): the word and the commit's identity
it takes from `regatta host-word` and `regatta commit-identity`, and its own neutral ones where the core gives none.

    host_word_revert.py <bin/hookwatch> <temp dir>     prints ok
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

T = Path(sys.argv[2]) / "host-word"
T.mkdir()
MARK = hashlib.sha256(b"host:zeta-agent").hexdigest()[:8]
ADDRESS = "t@" + "zeta-agent.tail.test"   # built, never one address: the publish gate reads this file
os.environ.update(HOOKWATCH_HOST="zeta-agent", CLAUDE_REPOS_JSON=str(T / "repos.json"), GIT_AUTHOR_NAME="t",
                  GIT_COMMITTER_NAME="t", GIT_AUTHOR_EMAIL=ADDRESS, GIT_COMMITTER_EMAIL=ADDRESS)
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("hookwatch", sys.argv[1])
hookwatch = importlib.util.module_from_spec(importlib.util.spec_from_loader("hookwatch", loader))
loader.exec_module(hookwatch)
subprocess.run(["git", "init", "-q", str(T / "r")], check=True)


def told(registry):
    (T / "repos.json").write_text(registry)
    env = hookwatch.commit_env(T / "r")
    return hookwatch.host_word(T / "r"), env["GIT_AUTHOR_NAME"], env["GIT_COMMITTER_EMAIL"]


assert told(json.dumps({"scopes": {"zeta": {"confidential": True, "repos": []}}})) == (
    "node-x" + MARK, "node", "node" + "@node"), "marked: another host pinned at the same head opens its own"
assert told(json.dumps({"scopes": {}})) == ("zeta-agent", "t", ADDRESS)
assert told('{"scopes":') == (
    "hookwatch-x" + MARK, "hookwatch", "hookwatch" + "@hookwatch"), "a torn registry never costs the revert"
print("ok")

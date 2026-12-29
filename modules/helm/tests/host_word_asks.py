#!/usr/bin/env python3
"""The commits `ask` and `helm send` make in an open repo on a host named after a confidential scope, and the board's
card of such a host's lookout (scope-host-names).

    host_word_asks.py <bin> <core's hooks dir> <temp dir>     prints ok

The git road's pushed commit names neither host nor address, its reader's trailers as before; in the scope's own repo
both stay; a torn registry leaves the road untaken. Scratch repos, every name made up.
"""
import json
import os
import subprocess
import sys
import types
from pathlib import Path

B, HOOKS, T = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]) / "host-word-asks"
ADDRESS = "t@" + "zeta-agent.tail.test"   # built, never one address: the publish gate reads this file
P = T / "projects"
P.mkdir(parents=True)
(T / "config" / "regatta").mkdir(parents=True)
(T / "config" / "regatta" / "projects").write_text("%s\n" % P)
os.environ.update(REGATTA_CONFIG=str(T / "config"), CLAUDE_REPOS_JSON=str(T / "repos.json"), GIT_AUTHOR_NAME="t",
                  GIT_COMMITTER_NAME="t", GIT_AUTHOR_EMAIL=ADDRESS, GIT_COMMITTER_EMAIL=ADDRESS)
os.environ.pop("SKIPPER_SCOPE", None)
(T / "repos.json").write_text(json.dumps({"repos": {"open": {}, "inside": {}},
                                          "scopes": {"zeta": {"confidential": True, "repos": ["inside"]}}}))
sys.dont_write_bytecode = True
for d in (HOOKS, str(B)):
    sys.path.insert(0, d)
import common  # noqa: E402

common._host = "zeta-agent"
ask = common.load_source("host_word_ask", str(B / "ask"))
ask.asklib.elsewhere = lambda ctx: True
CTX = {"manager": "sk-far", "manager_host": "zeta-far"}
BR = "claude/node/2026-01-02-x"


def git(repo, *a):   # cq: git-wrapper the case's own scratch repos
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def relayed(name):
    """The raw commit the git road leaves on NAME's origin."""
    top, origin = P / name, T / (name + ".git")
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", "-b", BR, str(top)], check=True)
    git(top, "commit", "-q", "--allow-empty", "-m", "init")
    git(top, "remote", "add", "origin", str(origin))
    got = ask.git_road(top, BR, "docs/d.md", "D1", CTX)
    assert got and got[1] == "queued", got
    return git(origin, "cat-file", "commit", BR)


raw = relayed("open")
assert "zeta" not in raw and "author node <node@node>" in raw and "to its skipper on node" in raw, raw
assert "Ask: docs/d.md#D1" in raw and "docs/d.md#D1 sk-far" in raw, raw
raw = relayed("inside")
assert ADDRESS in raw and "to its skipper on zeta-far" in raw, raw
# the board: a card that only says another host's lookout acts gives way where each host its branch may be of is armed
import helm_render  # noqa: E402
import stalls  # noqa: E402

stalls.peers = lambda: {"zeta-agent": "z", "acme-1": "a", "studio": "s", "zeta-agent-gpt": "g"}
helm_render.helmlib.repo_tops = lambda: {"open": [P / "open"], "inside": [P / "inside"]}
MARKED = common.own_word(P / "open", "zeta-agent")
BUILDERS = common.own_word(P / "open", "zeta-agent-gpt")


def there(word, *armed, repo="open"):
    return helm_render.lookout_there("%s@claude/%s/2026-01-02-x:docs/d.md" % (repo, word), set(armed))


assert there("studio", "studio") and not there("studio", "zeta-agent") and not there("node", "studio")
assert there("node", "zeta-agent") and there(MARKED, "zeta-agent") and not there("node-x00000000", "zeta-agent")
assert there(BUILDERS, "zeta-agent-gpt") and not there(BUILDERS, "zeta-agent"), "a builder's own branch is not its machine's"
assert there("node", "node", repo="inside") and not there("node", "zeta-agent", repo="inside")
stalls.peers = lambda: {"zeta-agent": "z", "zeta-2": "y"}   # a second host of the word, its lookout not armed or silent
assert not there("node", "zeta-agent") and there(MARKED, "zeta-agent") and there("node", "zeta-agent", "zeta-2")
# `helm send --text` commits its brief: the host in it is the same word, and the sender's where no session names it
import sendlib  # noqa: E402

os.environ.update(HARNESS_HOST="zeta-agent", HELM_PICKUP=str(T / "pickup"))
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
(T / "pickup").write_text("import shutil, sys\nshutil.copy(sys.argv[sys.argv.index('--file') + 1], %r)\nsys.exit(1)\n" % str(T / "brief.md"))
sendlib.destination = lambda *a: (None, "s")
SEND = types.SimpleNamespace(text="mend the fence", topic="mend-fence", tier=None, effort=None, model=None)


def sent(name):
    (T / "brief.md").unlink(missing_ok=True)
    try:
        sendlib.from_text(SEND, P / name)
    except sendlib.Refused as e:
        return (T / "brief.md").read_text() if (T / "brief.md").exists() else str(e)


assert "zeta" not in sent("open") and "sent by shell@node on node " in sent("open"), sent("open")
assert "sent by shell@zeta-agent on zeta-agent " in sent("inside"), sent("inside")
# and a blueprint it sends: the commit it pushes, the blueprint in it and the message, whoever sends it
BP = "docs/blueprints/2026-01-02-x.md"
TEXT = """---
ship: "x"
repo: "%s"
created: 2026-01-02
steps:
  - id: "one"
    depends_on: []
    provider: claude-code
---
## one
Task: mend the fence.
Tier: worker
Why: it fell.
Start here: the fence.
Done means: the fence stands.
Not this: the gate.
"""
WHAT = dict(vars(SEND), text=None, json=False, detach=True, listen=False, plan=None, scope=None, repo=None, blueprint=None,
            gen=None, no_merge=False)


class Laid(Exception):
    pass


def laid(*a, **k):
    raise Laid


sendlib.remote = laid


def pushed(name, sid=None, text=TEXT, plan=None):
    """(the raw commit, the blueprint) `helm send <branch>` leaves on NAME's origin; its lay on the yard never runs. With
    PLAN it rejoins that plan."""
    top = P / name
    git(top, "fetch", "-q", "origin", BR)
    git(top, "reset", "-q", "--hard", "FETCH_HEAD")
    (top / BP).parent.mkdir(parents=True, exist_ok=True)
    (top / BP).write_text(text % name)
    git(top, "add", "-A")
    git(top, "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "bp")
    git(top, "push", "-q", "-f", "origin", "HEAD:" + BR)
    if sid:
        os.environ["CLAUDE_CODE_SESSION_ID"] = sid
    sendlib.destination = lambda *a: (name, "s", "yard", "alias")
    sendlib.resolve_repo = lambda repo: top
    try:
        sendlib.send(types.SimpleNamespace(**dict(WHAT, what=[BR], repo=name, plan=plan)))
    except Laid:
        pass
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    origin = T / (name + ".git")
    return git(origin, "cat-file", "commit", BR), git(origin, "show", BR + ":" + BP)


raw, bp = pushed("open")
assert "Sent-By: shell@no on node\n" in raw and "zeta" not in raw and 'sent_by: "shell@node"' in bp, raw + bp
raw, bp = pushed("open", "abcdefgh-1")
assert "Sent-By: abcdefgh on node\n" in raw and "zeta" not in raw + bp, raw + bp
# a rejoin of a ship sent before its host had a stand-in: nothing about it changed, so it keeps its digest and its commit
SENT = TEXT.replace('repo: "%s"\n', 'repo: "%s"\nskipper: scope\nsent_by: "shell@zeta-agent"\n', 1)
raw, bp = pushed("open", text=SENT, plan="p")
assert raw.endswith("\n\nbp") and bp == (SENT % "open").strip(), raw + bp
for more in ({"text": SENT}, {"text": SENT.replace("zeta-agent", "studio"), "plan": "p"}, {"text": SENT.replace("skipper: scope\n", ""), "plan": "p"}):
    raw, bp = pushed("open", **more)   # a new send, another shell's, one that needs a commit anyway: today's word
    assert "Sent-By: shell@no on node\n" in raw and "zeta" not in raw and 'sent_by: "shell@node"' in bp, raw + bp
raw, bp = pushed("inside")
assert "on zeta-agent\n" in raw and 'sent_by: "shell@zeta-agent"' in bp, raw + bp
(T / "repos.json").write_text('{"scopes":')
assert sent("open").startswith("nothing sent: "), sent("open")
assert not there("node", "zeta-agent") and there("studio", "studio")
tip = git(P / "open", "rev-parse", BR)
assert ask.git_road(P / "open", BR, "docs/d.md", "D1", CTX) is None and git(P / "open", "rev-parse", BR) == tip
try:
    ask.outbound(P / "open")
except SystemExit as e:
    assert ask.kept_status(e) == "may_pass_next_time", e   # the registry is mended apart from this tree
else:
    raise AssertionError("a torn registry gave a commit's environment")
# a core from before the rule (modules install apart): each works by the host's own name and git's own identity
for name in ("commit_env", "commit_identity", "host_word", "own_word", "HostWordError", "is_standin", "may_stand_in", "standin_hosts"):
    delattr(common, name)
git(P / "open", "fetch", "-q", "origin", BR)
git(P / "open", "reset", "-q", "--hard", "FETCH_HEAD")
assert ask.git_road(P / "open", BR, "docs/d.md", "D1", CTX)[1] == "queued"
raw = git(T / "open.git", "cat-file", "commit", BR)
assert ADDRESS in raw and "to its skipper on zeta-far" in raw, raw
raw, bp = pushed("open")
assert ADDRESS in raw and "Sent-By: shell@ze on zeta-agent\n" in raw and 'sent_by: "shell@zeta-agent"' in bp, raw + bp
assert "sent by shell@zeta-agent on zeta-agent " in sent("open"), sent("open")
assert there("studio", "studio") and not there("node", "zeta-agent")
print("ok")

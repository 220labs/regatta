"""secrets_guard's log line and its fence's one door, kept beside it: each is loaded only when asked for, so a copy
that is missing or broken costs the row and the door alone, and every refusal still stands. Neither imports the
guard: it hands its own names over as `g` (its Helpers).

fence.log, one line per refusal inside the hook's budget, tab-separated: time, scope, tool, cwd, session, kind. The
kind (since cr-s2-redo S1) is `in` for a call that would read into a scope from outside; `out` for a listed command
a session inside one would send its text out by, its cwd always `-` and its tool the closed list's word; `out?` for
text that names a listed command and could not be read whole, which passed (secrets_out.py). Never the path asked
for or the command.

The door (fence-start-door, 2026-10-31; wharf-runs' bin/door.py is the tools' half): a session
outside a scope may start a fresh run inside it, write-in only, by exactly these two commands —
  pickup seed TOPIC --file BRIEF --no-start --repo REPO       dispatch BRANCH --next --repo REPO
REPO a checkout of the scope's repos, BRIEF outside it, each flag once and nothing else; the tool word bare
(PATH, no runner) or this checkout's own `modules/wharf-runs/bin/` tool by path, after `bash` or `python3` at most. One simple
command: no operator, redirection, substitution, variable, glob, comment or second line, so nothing the
tools print can be piped, saved or re-read here. Never for an unattended caller. The tools judge the same
door again and, through it, print only a summary (names, counts, the branch) and keep their own words inside
the node, so the pass here lets the brief flow in and nothing out.
"""
import os
import re
import shlex
import time
from pathlib import Path

from secrets_policy import topic_pattern

RUNNERS = {"pickup": re.compile(r"^python3?(\.[0-9]+)?$"), "dispatch": re.compile(r"^bash$")}
BAD = re.compile(r"[\n\r;&|<>()`$*?\[\]{}#!\\]")
UNATTENDED = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")


def log_row(folder, row):
    """Append one line to FOLDER's fence.log. ROW: scope, tool, cwd, session, kind."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "fence.log", "a", encoding="utf-8", errors="replace") as f:   # in place, it runs before the refusal
        f.write("\t".join([time.strftime("%Y-%m-%dT%H:%M:%S%z")] + [v or "" for v in row]) + "\n")


def shapes(g):
    """{tool: ({flag: whether it takes a value}, the pattern of its one name)}."""
    return {"pickup": ({"--file": True, "--repo": True, "--no-start": False},
                       topic_pattern(g.TOOLS, g.config_lines("home"), g.expanduser, g.TEXT_ONLY, g.may_look)),
            "dispatch": ({"--repo": True, "--next": False}, re.compile(r"^claude/[A-Za-z0-9._/-]+$"))}


def door_tool(g, word, tool, cwd, runner):
    """WORD runs the real TOOL, which asks bin/door.py first: bare with no runner (PATH's shim), or by path this
    checkout's own wharf-runs tool (the one beside this hook) or the `home` file's. A runner before a bare name
    runs a file of the cwd's, and another folder's copy (an old worktree's, a forged one) has no door."""
    if "/" not in word:
        return not runner
    at = g.resolve(word, cwd)
    home = g.module_tool("wharf-runs", tool)   # its bare name when no `home` file names a checkout: never a path then
    own = {g.real(os.path.join(os.path.dirname(g.TOOLS), "wharf-runs", "bin", tool))} \
        | ({g.real(home)} if os.path.isabs(home) else set())
    # a way through the NAS root proves nothing: a link on the share is not followed, and may lead to another copy
    return at in own and not g.passed(g.joined(word, cwd)) and g.may_look(at) and os.path.isfile(at)


def door_ok(g, cmd, cwd, scope, r):
    """True when CMD is the door's exact shape into SCOPE (the header). The guard never asks past its budget."""
    if any(os.environ.get(n) for n in UNATTENDED) or BAD.search(cmd):
        return False
    try:
        words = shlex.split(cmd)
    except ValueError:
        return False
    runner = len(words) > 1 and os.path.basename(words[1]) in RUNNERS and RUNNERS[os.path.basename(words[1])].match(words[0])
    if runner:
        words = words[1:]
    tool = os.path.basename(words[0]) if words else ""
    if tool not in RUNNERS or not door_tool(g, words[0], tool, cwd, runner):
        return False
    shape, name_re = shapes(g)[tool]
    got, pos, rest = {}, [], words[1:]
    i = 0
    while i < len(rest):
        w = rest[i]
        if w.startswith("-"):
            if w not in shape or w in got:
                return False
            if shape[w]:
                if i + 1 >= len(rest) or rest[i + 1].startswith("-"):
                    return False
                got[w], i = rest[i + 1], i + 2
                continue
            got[w] = True
        else:
            pos.append(w)
        i += 1
    if set(got) != set(shape):
        return False
    if tool == "pickup" and (name_re is None or not (len(pos) == 2 and pos[0] == "seed" and name_re.match(pos[1]))):
        return False
    if tool == "dispatch" and not (len(pos) == 1 and name_re.match(pos[0])):
        return False
    repos, scopes = g._registry()
    projects = g._path_key("projects", Path.home() / "projects")
    checkouts = {g.real(projects / k) for k in g._members(scopes.get(scope), repos) if k in repos}
    if g.resolve(got["--repo"], cwd) not in checkouts:
        return False
    return tool != "pickup" or not g.inside(got["--file"], cwd, r)

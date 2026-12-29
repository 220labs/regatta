#!/usr/bin/env python3
"""door — the fence's one door: a session outside a confidential scope starts a fresh run inside it,
write-in only (fence-start-door, 2026-10-31).

lighthouse's secrets_guard refuses every command that names a confidential scope's path to a session
outside the scope, and its refusal names the way out: do the work in a session started inside it. Until
this door nothing outside could start that session, so the owner opened it by hand (2026-10-31: `pickup
seed … --repo <the node's repo>` was refused). The door is exactly two commands, from an attended caller:

    pickup seed TOPIC --file BRIEF --no-start --repo REPO      (BRIEF outside the scope)
    dispatch BRANCH --next --repo REPO

REPO is a confidential scope's checkout and the caller started outside that scope. The guard lets those two
shapes through, and nothing else (its `door_ok`); this file is the tools' half, which both call before they do
anything (pickup's `main`, dispatch's head). It takes that exact shape from an attended caller and nothing
else: every other call — another flag (the owner's `--on` at a terminal, wharf's `--no-blueprint`), an
unattended caller (a run's own chained --next, run-vendor's), a core that does not load — is not the door's
(75) and the tool goes on exactly as it did before the door; a Claude session's such call into the scope is
the guard's to refuse, as before.

- **write-in only.** The tool runs again as a child with REGATTA_DOOR set to the scope's name, its
  stdout and stderr written as it runs to `<REPO's git dir>/claude/door/<time>-<verb>.log`, inside the node,
  which only a session inside the scope reads (a call cut short keeps its words there too). The caller sees
  a summary built here: for a seed, pickup's own `seeded …` line rebuilt from names alone (the branch, the
  repo's name, the brief's path and line count, pushed or not) and its blueprint line, which helm send and
  wharf read; for dispatch, started or queued; for a refusal, a fixed phrase from a short list — never a line
  of the tool's own output, so no file content, listing or log tail leaves (dispatch's `confirm` quotes the
  run log's last lines on a failed start; pickup quotes git's stderr and names routed docs).
- **the owner's start.** dispatch's child gets `--wip-caller attended` too: admit passed an attended caller
  alone, and the child (stdin closed, no session id) would otherwise read as a run's own --next to the WIP limit.
- **the scope's own login.** dispatch's child gets `--account auto`: a --next otherwise stays on the
  caller's login (`account which`), which `account limits` refuses for a scope with a `login`; auto asks
  `account pick --repo`, which picks the scope's `login` row alone (scope_login) at fire time. The run's
  host is berth's pick for the scope (dispatch's `--on auto` default), its queue node-local
  (dispatch-queue's route judges the repo, not the caller's cwd).
- **who is outside.** Everyone but a caller proven inside: its session started, by its transcript's first
  cwd (`session_start_dirs`), in the scope's own registered checkouts or a worktree of one. A vendor shell, a
  terminal, a session whose record is not found, a folder only a glob takes, a scratch folder: outside, and
  the door takes the call — never wider than the guard's inside, so a call the guard passed as the door
  never reaches the tool's raw words.
- **no skipper out.** dispatch's child runs without the caller's session id or any DISPATCH_SKIPPER*/
  MANAGER*/SHIP/PLAN*, so the outside session never becomes the run's skipper; its asks end on the WAITING
  line, for the owner.
- **a tool's own call.** pickup's `dispatch_fresh` and keel's `notes go` read dispatch's words; they set
  REGATTA_DOOR for their dispatch, which keeps their road as before (neither is a shape the guard passes).
- **the brief and the repo.** A brief inside a confidential scope, a REPO that is a worktree or a subfolder
  rather than the checkout: refused, judged on one read of the registry; a torn one refuses the door's
  shape unless the caller's cwd is in REPO itself (a fence fails closed, regatta AGENTS.md's Traps).

Exit codes: 75 — not the door's: the tool goes on as before; 2 — refused, one line on stderr; else the
child's own code.

    door.py seed|dispatch TOOL ARGS…   (TOOL: the tool's own path, re-run as the child)
    door.py summary seed|dispatch RC < OUTPUT   (the summary alone, for the tests)

Tests: tests/test_door.sh; the guard's half in lighthouse's tests/hooks.sh ("the door").
"""
import datetime
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN.parent / "lib"))  # cq: path-load the module's own lib, as pickup's head
try:   # no core, or one whose config fails its import: not the door's, and the tool judges as it did before
    import core_path  # noqa: E402 — the regatta core (C2)
    core_path.add()
    import common  # noqa: E402
except ImportError:
    common = None
# The shape alone, never pickup's backup refusal: the door stays at least as wide as the guard and lets pickup refuse a
# backup-named topic inside the node (lib/topicname.py says why).
from topicname import SHAPE_RE as TOPIC_RE  # noqa: E402

DOOR_ENV = "REGATTA_DOOR"
NOT_MINE = 75
BRANCH_RE = re.compile(r"^claude/[A-Za-z0-9._/-]+$")
# the shapes, as the guard's door_ok reads them: each flag once, nothing else
SHAPES = {"seed": {"--file": True, "--repo": True, "--no-start": False},
          "dispatch": {"--repo": True, "--next": False}}


class Refused(Exception):
    pass


def parse(kind, argv):
    """{flag: value, "_pos": [positionals]} for argv in the door's shape, or Refused naming what is off."""
    shape, got, pos = SHAPES[kind], {}, []
    i = 0
    while i < len(argv):
        w = argv[i]
        if w.startswith("-"):
            if w not in shape:
                raise Refused(f"{w} is not the door's: it takes {door_line(kind)} and nothing else")
            if w in got:
                raise Refused(f"{w} given twice")
            if shape[w]:
                if i + 1 >= len(argv) or argv[i + 1].startswith("-"):
                    raise Refused(f"{w} takes a value")
                got[w] = argv[i + 1]
                i += 2
                continue
            got[w] = True
        else:
            pos.append(w)
        i += 1
    missing = [f for f in shape if f not in got]
    if missing:
        raise Refused(f"the door takes {door_line(kind)}: {', '.join(missing)} missing")
    if kind == "seed":
        if len(pos) != 2 or pos[0] != "seed" or not TOPIC_RE.match(pos[1]):
            raise Refused(f"the door takes {door_line(kind)}, TOPIC 3–40 characters of a-z, 0-9 and -")
    elif len(pos) != 1 or not BRANCH_RE.match(pos[0]):
        raise Refused(f"the door takes {door_line(kind)}, BRANCH a claude/* name")
    got["_pos"] = pos
    return got


def door_line(kind):
    return ("`pickup seed TOPIC --file BRIEF --no-start --repo REPO`" if kind == "seed"
            else "`dispatch BRANCH --next --repo REPO`")


def common_dir(path):
    try:
        r = subprocess.run(["git", "-C", str(path), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def members(scope, reg):
    """[real path] of SCOPE's registered checkouts by REG (worktrees live under them), as the guard's own paths."""
    repos, scopes = reg.get("repos") or {}, reg.get("scopes") or {}
    return [os.path.realpath(common.PROJECTS / k) for k in common.scope_members(scopes.get(scope) or {}, repos) if k in repos]


def proven_inside(scope, reg, env):
    """True only when the caller's session started, by its transcript (session_start_dirs), in SCOPE's own
    registered checkouts or a worktree of one. No transcript (a vendor shell, a terminal, a record not found), a
    folder a glob takes but the registry does not list, a scratch folder: outside, so the door takes the call and
    its words stay in the node — never wider than the guard's own inside (AGENTS.md: the guard-scratch trap)."""
    sid = env.get("CLAUDE_CODE_SESSION_ID")
    starts = [os.path.realpath(d) for d in common.session_start_dirs(sid) if d] if sid else []
    roots = members(scope, reg)
    return bool(starts) and all(any(s == r or s.startswith(r + os.sep) for r in roots) for s in starts)


def judge(repo, reg, env=None):
    """The confidential scope whose fence the call crosses (its name), or None: REPO is in no confidential
    scope, or the caller is proven inside every one its checkout is in. REG: one read_registry() parse, every
    judgement here made on it (AGENTS.md: asking once is not enough)."""
    env = os.environ if env is None else env
    for name in sorted(common.scope_resolver(reg).target(str(repo))[0]):
        if not proven_inside(name, reg, env):
            return name
    return None


def checkout_ok(repo, scope, reg):
    """REPO is the checkout of one of SCOPE's repos (not a worktree or a folder inside one), by REG."""
    return os.path.realpath(repo) in members(scope, reg)


def in_any_scope(path, reg):
    """The confidential scope PATH is one of the paths of, by REG, or None."""
    for name in common.confidential_scopes(reg=reg):
        if common.scope_match(name, reg=reg)(path):
            return name
    return None


def refuse(why):
    print(f"door: {why} (fence-start-door; nothing was written)", file=sys.stderr)
    return 2


# What a refusal may say: a fixed phrase per pattern of the tool's own words, never the words themselves.
SEED_WHY = [("is already open as", "the topic is open there already: pick another"),
            ("is not on the worktree workflow", "the repo is not on the worktree workflow"),
            ("a seed topic is", "the topic's shape: 3–40 characters of a-z, 0-9 and -"),
            ("may not end as a backup branch's name", "the topic ends as a backup branch's name does (-raw, -prerebase, -pre-reset, -stale-…): pick another"),
            ("as written — nothing to seed", "the same brief is on its main already"),
            ("no local main", "the repo has no local main"),
            ("seed: git ", "a git step failed"),
            ("is not inside a git repository", "the repo is not a git repository")]
DISPATCH_WHY = [("runs are busy already", "the host's cap is full: the next step waits for a run to end (dispatch --next once one has)"),
                ("room to free", "the host is short of memory, battery or disk: the next step waits for a run to end and room to free"),
                ("has no committed docs/handoff/", "the branch has no committed brief"),
                ("no local claude/", "no such branch in the repo"),
                ("NOT STARTED", "not started: no run header in the run's log"),
                ("already ended", "the run started and already ended"),
                ("push of ", "the push failed")]


def summary(kind, rc, text, scope, repo, log):
    """The lines the caller sees: built here from the child's exit code and a strict read of its words."""
    name = Path(repo).name if repo else "?"
    keep = f"its words stay in the node: {log}" if log else "its words were not kept (no git dir to keep them in)"
    if kind == "seed":
        m = re.search(r"^seeded (claude/[A-Za-z0-9._/-]+) in \S+ — (docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]+\.md), "
                      r"(\d+) lines; (.*)$", text, re.M)
        if rc == 0 and m:
            state = ("pushed" if m.group(4).startswith("pushed") else "no origin: on this machine only"
                     if m.group(4).startswith("no origin") else "⚠ not pushed — on that Mac only" if m.group(4).startswith("⚠ not pushed")
                     else "push state unread")
            bp = re.search(r"^  and its one-(step|block) blueprint (docs/blueprints/[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]+\.md) ", text, re.M)
            # pickup's own two lines, rebuilt from names alone: helm send and wharf read them
            return ([f"seeded {m.group(1)} in {name} — {m.group(2)}, {m.group(3)} lines; {state}"]
                    + ([f"  and its one-{bp.group(1)} blueprint {bp.group(2)} (wharf check <it> to see the ship)"] if bp else [])
                    + [f"  door: through the fence into scope {scope}, the brief in and nothing out; {keep}",
                       f"  start it: bash {shlex.quote(str(BIN / 'dispatch'))} {shlex.quote(m.group(1))} --next --repo "
                       f"{shlex.quote(str(repo))} (Bash timeout 300000)"])
        table = SEED_WHY
    else:
        m = re.search(r"^(started|queued)( on [A-Za-z0-9._-]+)?:", text, re.M)
        if rc == 0:
            how = f"{m.group(1)}{m.group(2) or ''}" if m else "taken"
            return [f"door: dispatch took the next step in {name} (scope {scope}) — {how}; it runs on the login "
                    f"`account pick --repo` names for the scope, picked at fire time; {keep}"]
        table = DISPATCH_WHY
    told = text.split("\n", 1)[1] if text.startswith("$ ") else text   # the tool's words, never the door's own `$` line
    why = next((say for pat, say in table if pat in told), "not said here")
    if rc == 0:   # a done seed whose line does not read: said as unread, never as a stop
        return [f"door: pickup seed exited 0 in {name} (scope {scope}), its line unread here; {keep}"]
    return [f"door: {'pickup seed' if kind == 'seed' else 'dispatch --next'} stopped (exit {rc}) in {name} "
            f"(scope {scope}): {why}; {keep} — a session started inside the scope reads it"]


def open_log(repo, kind):
    """(path, open file) for the tool's words inside the node, or (None, None) with no git dir to keep them."""
    d = common_dir(repo)
    if not d:
        return None, None
    p = Path(d) / "claude" / "door" / f"{datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}-{kind}-{os.getpid()}.log"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        return str(p), open(p, "w", encoding="utf-8")
    except OSError:
        return None, None


def admit(kind, argv, cwd):
    """(scope, repo, None) for the door's call, (None, None, None) for one not the door's, (.., .., code) refused."""
    try:
        got = parse(kind, argv)
    except Refused:
        return None, None, None   # another shape: the tool's own road, as before (the guard refuses a fenced session's)
    if common is None or common.unattended_caller():
        return None, None, None   # no core to judge by, or a run's own call: the tool judges it as before
    repo = os.path.realpath(os.path.join(cwd, os.path.expanduser(got["--repo"])))
    reg, torn = common.read_registry()
    reg = reg or {}   # no registry file: no scopes, judged from this one read
    if torn:
        own = common_dir(repo)
        if own and common_dir(cwd) == own:
            return None, None, None
        return None, None, refuse("the scope registry does not read, so whether --repo is a confidential scope's cannot be "
                                  "told and no door opens. End with the WAITING line — the next step waits for a run to "
                                  "end and for repos.json to read")
    scope = judge(repo, reg)
    if scope is None:
        return None, None, None
    if not checkout_ok(repo, scope, reg):
        return None, None, refuse(f"--repo {got['--repo']} is not a checkout of confidential scope {scope}'s repos")
    if kind == "seed":
        brief = os.path.realpath(os.path.join(cwd, os.path.expanduser(got["--file"])))
        other = in_any_scope(brief, reg)
        if other:
            return None, None, refuse(f"the brief is {other}'s: the door takes a brief from outside the scope, its words flowing in")
        if not os.path.isfile(brief):
            return None, None, refuse("the brief is not a file")
    return scope, repo, None


def run(kind, tool, argv, cwd=None):
    """The door for one call: NOT_MINE, a refusal (2), or the child's code after its summary."""
    if os.environ.get(DOOR_ENV):
        return NOT_MINE   # the child itself
    scope, repo, code = admit(kind, argv, cwd or os.getcwd())
    if code is not None:
        return code
    if scope is None:
        return NOT_MINE
    # --wip-caller attended: admit refused every unattended caller, and the child runs with stdin closed and no
    # session id, so dispatch could not tell a terminal's door call from a run's (the wip-limit build review)
    child = ([sys.executable, tool] if kind == "seed" else ["bash", tool]) + list(argv) \
        + (["--account", "auto", "--wip-caller", "attended"] if kind == "dispatch" else [])
    rc, text = 124, ""   # 124: cut at the timeout, its words kept so far
    log, fh = open_log(repo, kind)
    try:
        if fh:
            fh.write(f"$ {' '.join(child)}\n")
            fh.flush()
        r = subprocess.run(child, env=child_env(kind, scope), stdin=subprocess.DEVNULL,
                           stdout=fh or subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=900)
        rc, text = r.returncode, r.stdout or ""
    except subprocess.TimeoutExpired:
        pass
    finally:
        if fh:
            fh.write(f"# exit {rc}\n")
            fh.close()
    if log:
        text = Path(log).read_text(encoding="utf-8", errors="replace")
    for line in summary(kind, rc, text, scope, repo, log):
        print(line, file=sys.stdout if rc == 0 else sys.stderr)
    return 1 if rc == NOT_MINE else rc   # a child's own 75 is never "not the door's": the parent would run it again


def child_env(kind, scope):
    """The child's environment: the caller's, marked as the door's child; dispatch's without the caller's session
    or any skipper, so no outside session becomes the run's skipper (its asks would carry the node's doc names out:
    dispatch's skipper_env) and the run's asks end on the WAITING line, for the owner. Nor its launcher, whichever
    vendor's session asks: an empty DISPATCH_LAUNCHED_BY says none."""
    env = {**os.environ, DOOR_ENV: scope}
    if kind == "dispatch":
        for n in [n for n in env if n == "CLAUDE_CODE_SESSION_ID" or re.match(r"DISPATCH_(SKIPPER|MANAGER|SHIP|PLAN)", n)]:
            del env[n]
        env["DISPATCH_LAUNCHED_BY"] = ""
    return env


def main(argv):
    if argv[:1] == ["summary"] and len(argv) == 3:
        for line in summary(argv[1], int(argv[2]), sys.stdin.read(), "s", "/r/repo", "/r/repo/.git/claude/door/x.log"):
            print(line)
        return 0
    if len(argv) < 2 or argv[0] not in SHAPES:
        print(__doc__.split("\n\n")[0], file=sys.stderr)
        return 2
    return run(argv[0], argv[1], argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

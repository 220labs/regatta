#!/usr/bin/env python3
"""queue-no-eat S14: the judge of a base conflict's merge (D4-A of docs/queue-no-eat-2026-11-16.md).

    remedy.py judge REPO --main SHA --branch-tip SHA --merge SHA [--scratch DIR] [--question merge|sandbox]

D3-B's remedy is the one merge road every builder already takes (ships-default S2's `merge_conflict`, run-vendor's
`merge_run`: a resolver, the launcher's own proof from the worktree's state, its own check and its own commit). This
file is that road's judge, imported by run-vendor: another model than the resolver's, told nothing of it, reads three
diffs (main's change, the branch's and the merge's, each against the merge base unless said below) and says whether both
sides' intent survives. Only `pass` lands the merge; `fail` and `unsure` hold (S13's `-s ours` controls passed every check and
ancestry test while throwing main away, so a check is no proof of intent). The owner's D2 (2026-12-15): "If we have a
better way to merge, it should apply to all builders", so this step's own resolver in a throwaway clone went, and its
judge went onto the road every builder takes.

Which model judges is run-vendor's (MERGE_JUDGES): a Claude row's merge run is Sonnet, judged by Opus here, a `claude
-p` turn with no tools and no hooks in an empty folder of its own behind the writes wall (vendorbox's `tree_kind=
"clone"`, `wall="writes"`); a builder row is walled off from the Claude logins and asks the other vendor's CLI through
`judge(…, ask=…)`.

Which diffs the judge reads (fix round 2, 2026-12-15; merge-judge-hunks): the three whole diffs when their prompt
fits the judge's cap, else the same three scoped to the paths the merge
itself decided (the conflicted ones, and each path whose merge is not one side's change carried as it stands; plain,
then compact character edits), else the same three scoped to the hunks the merge itself decided (each conflicted hunk,
and each hunk where MERGE is not one side's change carried as it stands, with bounded context; plain, then compact
character edits): a conflict in a few hunks of a 20,000-line file still reads in a prompt the judge takes. A path
only one side changed and the merge edited further is read, in every view, as one labelled diff from that side's
version to the merge's (judge-one-side-file; _one_sided says which paths keep the base reading). Long
unchanged runs within scoped diffs may be abbreviated using character edits; every changed character stays
(merge-judge-small). Each judge has its own cap (CLAUDE_CAP here; a vendor CLI's, vendorlib.prompt_cap), and a caller
may name several judges in preference order (`judges`): the first whose cap takes the prompt reads it.

Past every judge's cap even so (merge-judge-split, 2026-12-21: a long-lived branch merging a busy main parked for
days, 17 both-changed paths at 405,564 characters against a 65,536 cap), the merge is judged in pieces: the decided
paths grouped so a rename's two names and a file and the folder that replaced it stay together, each group on its own
rung of the same ladder (its path-scoped diffs, then its decided hunks), packed into at most PIECES_MAX prompts, each
read by the first judge whose cap takes it. Every piece must pass; the first that does not holds, naming its paths.
Only a group past every cap alone, or more than PIECES_MAX pieces, is no judge: the merge holds. sized runs the
same arithmetic on main's and the branch's diffs, the shorter standing in for the merge's (for a `sandbox` remedy the snapshot's own, below), before the resolver is paid.

A `sandbox` remedy's merge is no merge of two sides' work: it opens the builder's saved snapshot, which its run is told
to fix until it builds, so its judge is asked SANDBOX_PROMPT (remedy-wall S1): is the builder's work still there,
repaired and not weakened. --main is then the snapshot, whose one parent must be the merge base, and every path it
changed is read (_asked), each against that base. The same ladder, pieces and time; QUESTIONS holds both.

private_merge (remedy-wall S2) prepares where a remedy will resolve its merge: a private candidate repository only the
launcher writes and a disposable copy of it for the walled editor. open_editor pins that copy before the turn starts and
import_edits (S3) takes its regular files' bytes back once it ended, on an answer by inventory id. check_copy (S5) runs the
installed `check` on one more copy, behind a wall of its own. live_takes (S6) asks the live checkout's own git, before
run-vendor's install_merge puts the judged commit there. No run takes them before S7.

`judge` prints one JSON object; exit 0 passed, 3 held (fail or unsure, diffs past the cap among them), 5 the judge
gave no result (a CLI that failed, a login that would not start, a git or a folder that failed here: the host's,
never the merge's word). REMEDY_CLAUDE names a stand-in CLI for the cases; REMEDY_NO_WALL, a reason, makes wall_why
report no writes wall (it can only refuse, never raise one).
"""
import argparse
import collections
import contextlib
import difflib
import errno
import functools
import hashlib
import itertools
import json
import os
import re
import selectors
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Dict, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))  # cq: path-load standalone tool resolves its module core
import core_path  # noqa: E402
core_path.require()
import common  # noqa: E402
import session_lineage  # noqa: E402
import vendorbox  # noqa: E402

JUDGE_MODEL, JUDGE_EFFORT = "opus", "high"   # another model than run-vendor's MERGE_MODEL, Sonnet (D4-A)
JUDGE_MAX, JUDGE_MIN = 900, 180   # seconds: a judge's turn at most, and the least worth starting one with
DIFF_MAX = 150_000   # characters of the Claude judge's three diffs together (S14's cap); past it the merge holds
# judge turns one merge may take when no judge reads it whole (merge-judge-split). A merge that keeps both sides about
# doubles main's and the branch's diffs: the two that parked, 405,564 characters against a vendor judge's 64 KiB and
# 1,107,506 against the Claude judge's cap, take about 17 pieces each; past 24 a person resolves it better
PIECES_MAX = 24
DIFF = ("diff", "-M", "--no-ext-diff", "--no-textconv", "--no-color")
# The judge's own git: no hooks, no replace refs, no global attributes, no background maintenance, no descent into a
# nested repository, no graft file. It reads a fresh bare repository of its own (judged_view) whose objects are the
# source's, so nothing in the source's config, info/ (attributes, grafts), hooks or replace refs steers its diffs
# A PATH search can mask E2BIG with an earlier candidate's EACCES; pin the executable before large pathname reads.
GIT = [shutil.which("git") or "git", "--no-replace-objects", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
       "-c", "core.attributesFile=/dev/null", "-c", "core.excludesFile=/dev/null",
       "-c", "advice.graftFileDeprecated=false", "-c", "gc.auto=0", "-c", "maintenance.auto=false",
       "-c", "diff.ignoreSubmodules=all", "-c", "submodule.recurse=false", "-c", "status.submoduleSummary=false"]
# a nested run inherits none of this session's identity (the S13 harness's list); the login's own variables stay
CHILD_DROP = ("CLAUDECODE", "CLAUDE_PID", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_CHILD_SESSION",
              "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_BRIDGE_SESSION_ID", "CLAUDE_CODE_MESSAGING_SOCKET",
              "CLAUDE_CODE_MESSAGING_TOKEN")


class Held(Exception):
    """The judge could not read the merge (a commit not there, a git that failed, a signal): no result, the host's."""


class TooLarge(Held):
    """The diffs do not fit the judge's cap, whole, scoped or in pieces: no judge is possible, so the merge holds. Its
    text leads with the size ("N > CAP chars"), which merge_size_why splits at; SHORT says in a few words how far the
    pieces got, for too_large's line, which the queue cuts at 300 characters."""
    def __init__(self, why, short=""):
        super().__init__(why)
        self.short = short


class Unfit(Held):
    """The merge itself, or how the live checkout is set up, cannot be prepared in private and would be refused alike at
    the next try, or its turn left what no import takes back: it holds for a person, where a plain Held is this host's
    failure."""


class Disturbed(Unfit):
    """A file touched, or given a second name, by another than its reader: the turn's doing once it ran, this host's before."""


class NotOnBase(Held):
    """The snapshot is not one commit on the merge base, which the sandbox question reads its work against: it holds."""


# the default login (~/.claude): a judge's turn on it carries no CLAUDE_CONFIG_DIR and no inherited credential
DEFAULT_LOGIN = object()


def signalled(signum, _frame):
    """TERM or HUP ends the judge through its handlers: a live turn's group is stopped and its box removed"""
    raise Held("signalled (%s): the judge stopped" % signal.Signals(signum).name)


def git(cwd, *a, ok=(0,), timeout=120, strip=True, errors="replace", argv=None, env=None, data=None):  # cq: git-wrapper a refusal here is the judge's Held, never a raw error
    """git in CWD, decoded with replacement: a Latin-1 file in a diff is no crash (traps-portable: a text
    subprocess's UnicodeDecodeError). STRIP=False keeps the output as git wrote it (a -z list's names), and
    ERRORS="surrogateescape" its bytes, for names handed back to git. ARGV and ENV stand in for this file's own git and
    the caller's environment; DATA, bytes, is the command's input (with STRIP=False)."""
    n = 0
    while a[n:n + 1] == ("-c",):
        n += 2
    said = " ".join(a[n:n + 3])   # the command itself, past its own -c pairs
    try:
        r = subprocess.run([*(argv or GIT), "-C", str(cwd), *a], capture_output=True, text=strip,
                           errors=errors if strip else None, timeout=timeout,
                           env=dict(os.environ if env is None else env, GIT_GRAFT_FILE=os.devnull),
                           **({"stdin": subprocess.DEVNULL} if data is None else {"input": data}))
    except subprocess.TimeoutExpired as e:   # its own words list every option of GIT before the command
        raise Held("git %s: timed out after %d s" % (said, e.timeout)) from e
    if not strip:   # NUL-delimited pathnames keep carriage returns too: text mode translates them even with surrogateescape.
        r.stdout = r.stdout.decode(sys.getfilesystemencoding(), errors)
        r.stderr = r.stderr.decode(sys.getfilesystemencoding(), errors)
    if r.returncode not in ok:
        raise Held("git %s: %s" % (said, (r.stderr or r.stdout).strip()[-200:] or "exit %d" % r.returncode))
    return (r.stdout.strip() if strip else r.stdout) if ok == (0,) else r


def box(tree, scratch):
    return vendorbox.Box(vendorbox.Spec("claude", str(tree), tree_kind="clone", wall="writes", temp="remedy-turn.",
                                        temp_parent=str(scratch)))


def caches(b):
    """A turn's caches in the box's temp folder: macOS's python3 compiles into ~/Library/Caches, outside the wall"""
    return dict(PYTHONPYCACHEPREFIX=os.path.join(b.temp, "pycache"), XDG_CACHE_HOME=os.path.join(b.temp, "cache"))


def wall_why():
    """Why no writes wall can be raised here for the Claude judge's turn, or "" (vendorbox's probe). REMEDY_NO_WALL,
    the suites' word, reports none: it can only refuse a judge, never let one run unwalled."""
    return os.environ.get("REMEDY_NO_WALL") or vendorbox.write_wall_why()


def login_env(env, login):
    """ENV for a judge's turn on LOGIN. None keeps the caller's own (`remedy.py judge` from a shell); a config dir is
    that login, and DEFAULT_LOGIN the default one (no CLAUDE_CONFIG_DIR): either way every inherited credential
    (common.LOGIN_TOKEN_VARS) goes first, as a token in the launcher's environment outranks the dir it names (fix round
    2: the judge ran on whatever login the launcher inherited). Then the core's one rule hands a token login's child
    its token (token_login_env); no token is read or copied here."""
    env = dict(env)
    if login is not None:
        for k in ("CLAUDE_CONFIG_DIR", *common.LOGIN_TOKEN_VARS):
            env.pop(k, None)
        if login is not DEFAULT_LOGIN:
            env["CLAUDE_CONFIG_DIR"] = str(login)
    env.update(common.token_login_env(env))
    return env


def turn(tree, scratch, prompt, *, model, effort, timeout, login=None, launcher=None):
    """One `claude -p` turn in TREE behind the writes wall, with no tools and no hooks: (the CLI's JSON result or {},
    seconds, why it gave none). LOGIN (login_env): the login the merge run's own start picked (run-vendor reads it
    from that run's record), else the caller's own. LAUNCHER: the session it is started for, `<harness>:<id>`
    (run-vendor's builder), else the caller the launcher carried, else this process's own session."""
    cli = os.environ.get("REMEDY_CLAUDE") or "claude"
    # the prompt on stdin: the diffs as one argument pass Linux's 128 KiB limit on one (E2BIG). No hooks: the login's
    # own Stop hook asked S14's first judge for a second turn and words after its verdict line
    argv = [cli, "-p", "--model", model, "--effort", effort, "--output-format", "json", "--no-session-persistence",
            "--permission-mode", "acceptEdits", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
            "--mcp-config", '{"mcpServers":{}}', "--settings", '{"disableAllHooks":true,"verbose":false}']
    t0 = time.time()
    with box(tree, scratch) as b:
        # The CLI's own state behind the wall (S14, probed with CLI 2.1.346): $CLAUDE_CODE_TMPDIR in the box's temp
        # folder; the login's HOME and config dir stay, read only (a write there is refused and the turn goes on)
        base = session_lineage.launch_env(
            common, os.environ, launcher=os.environ.get("DISPATCH_LAUNCHED_BY") if launcher is None else launcher)
        base = {k: v for k, v in base.items() if not k.startswith(("DISPATCH_", "GIT_", "BUILD_RESULT"))}
        env = b.environ(base, drop=CHILD_DROP, add=dict(PYTHONDONTWRITEBYTECODE="1", CLAUDE_HOOK_NO_PUSH="1",
                                                       CLAUDE_HOOK_NO_SHEEP="1", CLAUDE_CODE_TMPDIR=b.temp,
                                                       CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1", **caches(b)))
        env = login_env(env, login)
        p = b.run(argv, env=env, group=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                  errors="replace", stdin=subprocess.PIPE)
        try:
            out, err = p.communicate(input=prompt, timeout=timeout)
        except subprocess.TimeoutExpired:
            b.stop(p)
            return {}, round(time.time() - t0), "timed out after %d s" % timeout
        except BaseException:  # cq: broad-except a signal's Held or a KeyboardInterrupt: the turn's group stopped, then re-raised
            b.stop(p)
            raise
        b.stop(p)
    with contextlib.suppress(ValueError):
        j = _editor_answer(bytearray(out.encode()))
        if isinstance(j, dict) and j:   # {} is no answer: the exit and its words below say why
            return j, round(time.time() - t0), ""
    return {}, round(time.time() - t0), "exit %s, no JSON: %s" % (p.returncode, (err or out).strip()[-200:])


def served(j):
    """The ids that answered a turn asked by alias (the core's served_models); [] on a core from before it."""
    f = getattr(common, "served_models", None)
    return f(j, JUDGE_MODEL) if f else []


def spent(j, secs, why):
    """What a turn cost and did, for the record."""
    return {"cost_usd": j.get("total_cost_usd"), "model_served": served(j), "turns": j.get("num_turns"), "seconds": secs,
            "error": why or (j.get("is_error") and "is_error") or "", "reply": (j.get("result") or "")[-600:]}


def no_result(j, why):
    """True when a turn gave no result at all (no JSON, or the CLI's own error): the host's or the login's failure,
    never the judge's word. A turn that ran out of its time is the merge's: it holds."""
    return (not j or bool(j.get("is_error"))) and not str(why).startswith("timed out")


def claude_ask(login=None, launcher=None):
    """The Claude judge's ASK for judge(): (reply text, what it spent, whether it gave no result)."""
    def ask(prompt, seconds, scratch):
        with tempfile.TemporaryDirectory(prefix="remedy-judge.", dir=str(scratch)) as t:   # nothing of the repo in it
            j, secs, why = turn(t, scratch, prompt, model=JUDGE_MODEL, effort=JUDGE_EFFORT, timeout=seconds,
                                login=login, launcher=launcher)
        return j.get("result") or "", spent(j, secs, why), no_result(j, why)
    return ask


JUDGE_PROMPT = """You judge one git merge. Three diffs follow, each against the merge base but for a path marked `One-sided path`: MAIN is what the base \
branch changed, BRANCH is what the topic branch changed, MERGE is what the merge result changed. Decide whether the \
merge result keeps the intent of both sides: every behaviour, text or data that MAIN added, changed or removed, and \
every one BRANCH did, is present in MERGE, adapted where the other side moved, renamed, inlined or rewrote the code \
it touched. A side whose change is missing, reverted or only partly carried is lost. A change in MERGE that neither \
side made is allowed only where it reconciles the two. A path marked `One-sided path` stands under MERGE alone: the \
other side left it unchanged from the merge base, its diff compares the named side's version to MERGE's version, and \
all else in it is carried unchanged. Restoring what that side deleted loses its change; refuse any removal or edit \
there not needed to reconcile the two sides. You have no tools: judge from the diffs alone, and say unsure \
when they do not let you decide. End your answer with one line of JSON and nothing after it:
{"main": "kept|lost|unsure", "branch": "kept|lost|unsure", "verdict": "pass|fail|unsure", "why": "<one sentence>"}
The verdict is pass only when both sides are kept.

=== MAIN ===
%s
=== BRANCH ===
%s
=== MERGE ===
%s
"""
# the scoped prompts: JUDGE_PROMPT with one line saying what the three diffs leave out
SCOPE_NOTE = ("The three diffs below show only the paths the merge itself decided (each conflicted path, and each path "
              "where MERGE is not one side's change carried as it stands); on every other path the merge takes one "
              "side's change unaltered, so nothing there is lost.\n")
SCOPED_PROMPT = JUDGE_PROMPT.replace("\n=== MAIN ===\n", "\n" + SCOPE_NOTE + "=== MAIN ===\n", 1)
HUNK_NOTE = ("The three diffs below show only the hunks the merge itself decided (each conflicted hunk, and each hunk "
             "where MERGE is not one side's change carried as it stands), with bounded context; on every other path "
             "and hunk the merge takes one side's change unaltered, so nothing there is lost.\n")
HUNK_PROMPT = JUDGE_PROMPT.replace("\n=== MAIN ===\n", "\n" + HUNK_NOTE + "=== MAIN ===\n", 1)
# a piece's (merge-judge-split): what the other turns read is no loss in this one
PIECE_NOTE = ("The merge is judged in pieces, one turn each. The three diffs below show only some of the paths the "
              "merge itself decided (each conflicted path, and each path where MERGE is not one side's change carried "
              "as it stands); other turns judge the rest, and on every other path the merge takes one side's change "
              "unaltered. Judge only what this piece shows: a change on a path it does not show is not lost. If a "
              "change shown here is missing from MERGE and may have moved to a path this piece does not show, say "
              "unsure.\n")
PIECE_HUNK_NOTE = PIECE_NOTE + ("Some paths below show only the hunks the merge itself decided, with bounded context; "
                                "every other hunk there takes one side's change unaltered.\n")
PIECE_PROMPT = JUDGE_PROMPT.replace("\n=== MAIN ===\n", "\n" + PIECE_NOTE + "=== MAIN ===\n", 1)
PIECE_HUNK_PROMPT = JUDGE_PROMPT.replace("\n=== MAIN ===\n", "\n" + PIECE_HUNK_NOTE + "=== MAIN ===\n", 1)
TEMPLATES = {False: JUDGE_PROMPT, True: SCOPED_PROMPT, "hunks": HUNK_PROMPT, "piece": PIECE_PROMPT,
             "piece-hunks": PIECE_HUNK_PROMPT}
# a `sandbox` remedy's question (remedy-wall S1): MAIN's place is the builder's snapshot, and the run was told to fix
# what keeps it from building, which the merge's question ("a change neither side made only where it reconciles the
# two") calls a fail. What it guards instead: work dropped or a check weakened to make the suites pass
SANDBOX_PROMPT = """You judge one repaired build. A builder's sandbox stopped before it could commit or check its work, \
so the work was saved as it stood, unfinished or broken as it may be. A second run took it, was told to keep the \
builder's work and to fix what keeps it from building or its checks from passing, and staged a result. Three diffs \
follow, each against the commit the builder worked from: WORK is what the builder saved, BRANCH is what the topic branch \
changed meanwhile (often nothing: an empty diff loses nothing), RESULT is what the result changed. Decide whether \
RESULT keeps the intent of both: every behaviour, test, text or data that WORK added, changed or removed, and every one \
BRANCH did, is present in RESULT, as it was or repaired. A change in RESULT that neither made is allowed where it \
repairs or completes what WORK does: a syntax error, a missing import, a wrong name, a failing case's cause. It is a \
loss where it drops, stubs out or reverts part of WORK, or deletes, skips or weakens a test or a check so that it \
passes; and RESULT fails where it makes a change that has nothing to do with WORK or BRANCH. You have no tools: judge from \
the diffs alone, and say unsure when they do not let you decide. End your answer with one line of JSON and nothing after \
it:
{"work": "kept|lost|unsure", "branch": "kept|lost|unsure", "verdict": "pass|fail|unsure", "why": "<one sentence>"}
The verdict is pass only when both are kept and RESULT makes no unrelated change.

=== WORK ===
%s
=== BRANCH ===
%s
=== RESULT ===
%s
"""
SANDBOX_NOTE = ("The three diffs below show only the paths WORK changed and those where RESULT is not one side's change "
                "carried as it stands; on every other path RESULT takes BRANCH's change unaltered, so nothing there is "
                "lost.\n")
SANDBOX_HUNK_NOTE = ("The three diffs below show only the hunks WORK and BRANCH both changed and those where RESULT is not "
                     "one side's change carried as it stands, with bounded context; every other path and hunk RESULT takes "
                     "from one side unaltered, so nothing there is lost. WORK's hunks that RESULT carries as they stand "
                     "are not shown: a change in RESULT may repair one of them, so where you cannot tell, say unsure, "
                     "not fail.\n")
SANDBOX_PIECE_NOTE = ("The result is judged in pieces, one turn each. The three diffs below show only some of the paths WORK "
                      "changed and of those where RESULT is not one side's change carried as it stands; other turns judge the "
                      "rest. Judge only what this piece shows: a change on a path it does not show is not lost. If a change "
                      "shown here is missing from RESULT and may have moved to a path this piece does not show, say unsure. "
                      "A change in RESULT on a path WORK did not touch may repair work another piece shows: it is no "
                      "unrelated change where it plainly serves such a repair; where you cannot tell, say unsure, not fail.\n")
SANDBOX_PIECE_HUNK_NOTE = SANDBOX_PIECE_NOTE + ("Some paths below show only their hunks where RESULT is not one side's change "
                                                "carried as it stands, or that both sides changed, with bounded context; "
                                                "every other hunk there is one side's, unaltered, and a change shown may "
                                                "repair one of WORK's.\n")
# QUESTION -> its templates by scope: `merge`, every merge of main; `sandbox`, a sandbox remedy's repaired snapshot
QUESTIONS = {"merge": TEMPLATES, "sandbox": {
    scope: SANDBOX_PROMPT.replace("\n=== WORK ===\n", "\n" + note + "=== WORK ===\n", 1) for scope, note in
    ((False, ""), (True, SANDBOX_NOTE), ("hunks", SANDBOX_HUNK_NOTE), ("piece", SANDBOX_PIECE_NOTE),
     ("piece-hunks", SANDBOX_PIECE_HUNK_NOTE))}}
HUNK_CONTEXT = 3
HUNK_HDR_RE = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
# a judge a caller names: NAME (its CLI, for the record), MODEL, CAP (chars_cap's pair) and ASK (judge()'s)
Judge = collections.namedtuple("Judge", "name model cap ask")
# how one judge turn reads its share of a merge: JUDGE, the index of its judge; PATHS, the decided paths it shows
# (None: the whole diffs); THREE, main's, the branch's and the merge's diffs; SCOPE, a TEMPLATES key
Piece = collections.namedtuple("Piece", "judge paths three scope")


def prompt_for(three, scope, question="merge"):
    # SCOPE: diffs()'s False (whole), True (path-scoped) or "hunks", or a piece's "piece" or "piece-hunks"
    return QUESTIONS[question][scope if isinstance(scope, str) else bool(scope)] % tuple(three)


def chars_cap(limit):
    """A judge's input cap: (LIMIT, fits), where fits(prompt) holds a prompt to LIMIT characters. Every cap is such a
    pair: fits is the judge's exact test, and LIMIT a bound no fitting prompt's length in characters passes."""
    return limit, lambda prompt: len(prompt) <= limit


# the Claude judge's: S14's 150,000 characters of diffs, and the question around them
CLAUDE_CAP = chars_cap(DIFF_MAX + len(SCOPED_PROMPT % ("", "", "")))


def judged_view(repo, shas, scratch):
    """A fresh bare repo under SCRATCH that borrows REPO's objects (objects/info/alternates) and nothing else: none of
    REPO's config, hooks, info/ or replace refs. The merge is a commit no branch holds yet (run-vendor's commit-tree of
    the staged merge), so the view reads objects, never refs."""
    objects = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "objects"
    bare = tempfile.mkdtemp(prefix="remedy-judge-git.", dir=str(scratch))
    git(".", "init", "-q", "--bare", "--template=", bare)
    (Path(bare) / "objects" / "info" / "alternates").write_text(str(objects) + "\n")
    for s in shas:
        if git(bare, "cat-file", "-e", s + "^{commit}", ok=(0, 1, 128)).returncode:
            raise Held("%s is not a commit in %s: nothing to judge" % (s[:12], repo))
    return bare


def names(g, a, b):
    """The paths that differ between commits A and B, renames as a deletion and an addition (each name, as git wrote
    it: NUL-separated, never C-quoted, a byte that is no UTF-8 kept: a name decoded with replacement matches nothing
    when it goes back to git, and the judge would never see that path)."""
    return {n for n in git(g, "diff", "--no-renames", "--name-only", "-z", a, b, timeout=300, strip=False,
                           errors="surrogateescape").split("\0") if n}


def decided(g, base, main, tip, merge, files=()):
    """The paths the merge itself decided: FILES (the conflicted ones), and each path where MERGE is not one side's
    change carried as it stands, i.e. neither (main left it and MERGE is the branch's) nor (the branch left it and
    MERGE is main's). A path both sides changed is always one; a path neither changed is one only where MERGE changed
    it. Every other path takes one side's change unaltered, which the judge need not read."""
    m, b, xm, xb = names(g, base, main), names(g, base, tip), names(g, main, merge), names(g, tip, merge)
    return sorted(set(files or ()) | {f for f in m | b | xm | xb
                                      if not ((f not in m and f not in xb) or (f not in b and f not in xm))})


def scoped(g, base, shas, paths):
    """The diffs of SHAS against BASE on PATHS alone (literal: a path git printed is no pathspec magic)."""
    return [git(g, "--literal-pathspecs", *DIFF, base, x, "--", *paths, timeout=300) for x in shas]


def _batches(paths):
    """PATHS in lists one Git call can take. Classification precedes piece planning, so the decided paths and their
    ancestors may exceed exec's limit: count encoded bytes, leaving room for Git's other arguments and the environment
    on small exec limits."""
    batches, size = [[]], 0
    for path in paths:
        cost = len(os.fsencode(path)) + 1
        if batches[-1] and size + cost > 32768:
            batches.append([])
            size = 0
        batches[-1].append(path)
        size += cost
    return batches


def _tree_entries(g, commit, paths):
    """Map each path in PATHS present in COMMIT to (mode, kind, sha), with bounded pathname arguments."""
    if not paths:
        return {}
    out = {}
    for batch in _batches(paths):
        raw = git(g, "--literal-pathspecs", "ls-tree", "-z", commit, "--", *batch, timeout=300, strip=False,
                  errors="surrogateescape")
        for rec in raw.split("\0"):
            if not rec:
                continue
            meta, _, path = rec.partition("\t")
            parts = meta.split(" ", 2)
            if len(parts) == 3:
                out[path] = (parts[0], parts[1], parts[2])
    return out


def _read_blobs(g, shas):
    """Read raw bytes of each unique blob SHA in SHAS via one `git cat-file --batch` call."""
    unique = sorted(set(shas))
    if not unique:
        return {}
    p = subprocess.run([*GIT, "-C", str(g), "cat-file", "--batch"], input=("\n".join(unique) + "\n").encode("ascii"),
                       capture_output=True, timeout=300, env=dict(os.environ, GIT_GRAFT_FILE=os.devnull))
    if p.returncode != 0:
        raise Held("git cat-file --batch: %s" % (p.stderr or p.stdout).decode("utf-8", "replace").strip()[-200:])
    raw, out, pos = p.stdout, {}, 0
    for sha in unique:
        nl = raw.find(b"\n", pos)
        if nl < 0:
            raise Held("git cat-file --batch: truncated header for %s" % sha[:12])
        header = raw[pos:nl].decode("ascii", "replace").split()
        pos = nl + 1
        if len(header) != 3 or header[1] != "blob":
            raise Held("git cat-file --batch: unexpected %s" % " ".join(header))
        size = int(header[2])
        if pos + size > len(raw):
            raise Held("git cat-file --batch: truncated body for %s" % sha[:12])
        out[sha] = raw[pos:pos + size]
        pos += size + 1
    return out


def _split_lf(data):
    """Split raw bytes on LF alone (matching git diff's line numbering, never CR or Unicode line breaks)."""
    if not data:
        return []
    parts = data.split(b"\n")
    lines = [p + b"\n" for p in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def _blob_hunks(g, b_sha, x_sha, b_lines, x_lines):
    """Sorted 0-based (b0, b1, x0, x1) edit spans from B_SHA to X_SHA, or None if alignment cannot be proved."""
    if b_sha == x_sha:
        return []
    r = subprocess.run([*GIT, "-C", str(g), "diff", "-U0", "--inter-hunk-context=0", "--no-ext-diff", "--no-textconv",
                        "--no-color", b_sha, x_sha], capture_output=True, timeout=120, stdin=subprocess.DEVNULL,
                       env=dict(os.environ, GIT_GRAFT_FILE=os.devnull))
    if r.returncode != 0:
        raise Held("git diff -U0: %s" % (r.stderr or r.stdout).decode("utf-8", "replace").strip()[-200:])
    hunks = []
    for m in HUNK_HDR_RE.finditer(r.stdout):
        bs, bc = int(m.group(1)), 1 if m.group(2) is None else int(m.group(2))
        xs, xc = int(m.group(3)), 1 if m.group(4) is None else int(m.group(4))
        b0, b1 = (bs, bs) if bc == 0 else (bs - 1, bs - 1 + bc)
        x0, x1 = (xs, xs) if xc == 0 else (xs - 1, xs - 1 + xc)
        hunks.append((b0, b1, x0, x1))
    pb = px = 0
    for b0, b1, x0, x1 in hunks:
        if b0 < pb or b1 > len(b_lines) or x0 < px or x1 > len(x_lines):
            return None
        if b0 - pb != x0 - px or b_lines[pb:b0] != x_lines[px:x0]:
            return None
        pb, px = b1, x1
    if len(b_lines) - pb != len(x_lines) - px or b_lines[pb:] != x_lines[px:]:
        return None
    return hunks


def _map_clusters(clusters, hs):
    """Map each disjoint base cluster (s, e) to (xs, xe, sub_hunks) in one side's coordinates."""
    out, idx, delta = [], 0, 0
    for s, e in clusters:
        xs, sub = s + delta, []
        while idx < len(hs) and hs[idx][1] <= e:
            h = hs[idx]
            sub.append(h)
            delta += (h[3] - h[2]) - (h[1] - h[0])
            idx += 1
        out.append((xs, e + delta, sub))
    return out


def _emit_lines(out, prefix, raw_lines):
    for raw in raw_lines:
        has_nl = raw.endswith(b"\n")
        out.append(prefix + (raw[:-1] if has_nl else raw).decode("utf-8", "replace"))
        if not has_nl:
            out.append("\\ No newline at end of file")


def _is_regular_blob(entry):
    return entry is not None and entry[1] == "blob" and entry[0] in ("100644", "100755")


class _Sides(dict):
    """_one_sided()'s answer, {path: its changed side's index}. Its labelled side-to-merge texts are read once, on the
    first ask, for every view, rung and piece: one Git call a path and rung took minutes on a merge of many files."""
    def __init__(self, g, targets, sides, facts):
        super().__init__(sides)
        self._read, self._facts = (g, targets), facts

    @functools.cached_property
    def shown(self):
        g, targets = self._read
        out = {}
        for side, name in enumerate(("MAIN", "BRANCH")):
            # git's own order: by the name's bytes, with no order file of the login's
            mine = sorted((p for p in self if self[p] == side), key=os.fsencode)
            for batch in _batches(mine) if mine else ():
                raw = git(g, "--literal-pathspecs", *DIFF, "-O/dev/null", targets[side], targets[2], "--", *batch,
                          timeout=300, strip=False)
                # Split before a lone CR reads as a newline: a file's own text must not start a section.
                texts = re.split(r"^(?=diff --git )", raw, flags=re.M)[1:]
                if len(texts) != len(batch):
                    raise Held("git diff: %d texts for %d one-sided paths" % (len(texts), len(batch)))
                for p, text in zip(batch, texts):
                    # Only the closing newline goes: trailing spaces may be the edit. A CR read as a newline would hide
                    # a line-ending edit, and let a file's own text pose as a section of the prompt;
                    # its mark is U+240D, since source text may hold a written \r.
                    text, cr = text.strip("\n"), "\r" in text
                    out[p] = "One-sided path %s, %s's version to MERGE's version: %s%s.\n%s" % (
                        json.dumps(p), name, self._facts[p] % name,
                        "; \u240d below is a carriage return" if cr else "", text.replace("\r", "\u240d"))
        return out


def _one_sided(g, base, targets, paths, files=(), question="merge"):
    """Paths safely read from their changed side to the merge, mapped to that side's index (MAIN=0, BRANCH=1).
    Conflicts, renames, deletions, type/mode changes and file/directory replacements keep the base reading.
    Before a merge exists there is nothing to replace: sized() reads only both-changed and conflicted paths. None
    for the sandbox QUESTION, whose prompt says every diff is against the commit the builder worked from."""
    if len(targets) != 3 or question != "merge":
        return {}
    entries = [_tree_entries(g, c, paths) for c in (base, *targets)]
    sides, facts, files = {}, {}, set(files or ())
    for p in paths:
        if p in files:
            continue
        b, m, t, r = (e.get(p) for e in entries)
        side = 1 if b == m and b != t else 0 if b == t and b != m else None
        if side is None:
            continue
        changed = (m, t)[side]
        present = [e for e in (b, changed, r) if e is not None]
        if r != changed and _is_regular_blob(changed) and _is_regular_blob(r) and all(
                _is_regular_blob(e) and e[0] == changed[0] for e in present):
            sides[p] = side
            # The changed side's own diff is not shown, so nothing else says what a + line may be.
            facts[p] = ("%s added this file" if b is None else "MERGE undoes all of %s's change" if r == b else
                        "a + line may restore what %s deleted")
    if not sides:
        return {}
    # Read ancestors separately: ls-tree omits a requested folder when a path under it is requested too.
    parents = {p.rsplit("/", k)[0] for p in sides for k in range(1, len(p.split("/")))}
    blocked = {p for c in (base, *targets) for p, e in _tree_entries(g, c, sorted(parents)).items()
               if e[1] != "tree"}
    # Use whole name lists, so a rename's other name need not be among the decided paths.
    all_paths = sorted(set(paths).union(*(names(g, base, c) for c in targets)))
    related = {p for group in units(g, base, targets, all_paths) if len(group) > 1 for p in group}
    return _Sides(g, targets, {p: side for p, side in sides.items() if p not in related
                               and not any(p.startswith(q + "/") for q in blocked)}, facts)


def _read_diffs(g, base, targets, paths, sides, hunks=False):
    """Base-relative diffs for ordinary paths, plus explicitly labelled side-to-merge diffs for SIDES."""
    ordinary = [p for p in paths if p not in sides]
    read = hunk_scoped if hunks else scoped
    diffs = read(g, base, targets, ordinary) if ordinary else ["" for _ in targets]
    texts = [sides.shown[p] for p in paths if p in sides]
    if texts:
        diffs[2] = "\n".join([*filter(None, diffs[2:]), *texts])
    return diffs


def _hunk_diff_file(g, path, base, targets, entries, blobs, hunk_cache, context):
    """Per-target hunk-scoped unified diffs for PATH, or None to fall back to path-scoped git diff."""
    # git's own diff C-quotes a name that is no UTF-8 (a vendor's cap cannot encode it raw) or holds a line
    # break (what follows it could pass for one of the prompt's own section lines)
    if _shown(path) != path or "\n" in path or "\r" in path:
        return None
    all_entries = [entries[c].get(path) for c in (base, *targets)]
    if not all(_is_regular_blob(e) for e in all_entries):
        return None
    shas = [e[2] for e in all_entries]
    if any(b"\x00" in blobs[s] for s in shas):
        return None
    lines = [_split_lf(blobs[s]) for s in shas]
    b_lines, side_lines = lines[0], lines[1:]
    b_sha, side_shas = shas[0], shas[1:]
    side_hunks = []
    for x_sha, x_lines in zip(side_shas, side_lines):
        key = (b_sha, x_sha)
        if key not in hunk_cache:
            hunk_cache[key] = _blob_hunks(g, b_sha, x_sha, b_lines, x_lines)
        hs = hunk_cache[key]
        if hs is None:
            return None
        side_hunks.append(hs)
    all_spans = sorted((b0, b1) for hs in side_hunks for b0, b1, _, _ in hs)
    clusters = []
    for b0, b1 in all_spans:
        if clusters and b0 <= clusters[-1][1]:
            clusters[-1] = (clusters[-1][0], max(clusters[-1][1], b1))
        else:
            clusters.append((b0, b1))
    mapped = [_map_clusters(clusters, hs) for hs in side_hunks]
    has_merge = len(targets) == 3
    decided_idx = []
    for i, (s, e) in enumerate(clusters):
        b_slice = b_lines[s:e]
        m_slice = side_lines[0][mapped[0][i][0]:mapped[0][i][1]]
        t_slice = side_lines[1][mapped[1][i][0]:mapped[1][i][1]]
        m_changed, t_changed = m_slice != b_slice, t_slice != b_slice
        if has_merge:
            r_slice = side_lines[2][mapped[2][i][0]:mapped[2][i][1]]
            carried = (not m_changed and r_slice == t_slice) or (not t_changed and r_slice == m_slice)
            if not carried:
                decided_idx.append(i)
        elif m_changed and t_changed:
            decided_idx.append(i)
    modes = [e[0] for e in all_entries]
    b_mode, m_mode, t_mode = modes[0], modes[1], modes[2]
    if has_merge:
        r_mode = modes[3]
        mode_decided = not ((m_mode == b_mode and r_mode == t_mode) or (t_mode == b_mode and r_mode == m_mode))
    else:
        mode_decided = m_mode != b_mode and t_mode != b_mode
    # Merge adjacent decided clusters into one display window only when no non-decided cluster sits between them
    windows = []
    for ci in decided_idx:
        s, e = clusters[ci]
        prev_e = clusters[ci - 1][1] if ci > 0 else 0
        next_s = clusters[ci + 1][0] if ci + 1 < len(clusters) else len(b_lines)
        ws, we = s - min(context, s - prev_e), e + min(context, next_s - e)
        if windows and windows[-1][3] + 1 == ci and windows[-1][1] >= ws:
            windows[-1] = (windows[-1][0], we, windows[-1][2], ci)
        else:
            windows.append((ws, we, ci, ci))
    per_target = []
    for ti in range(len(targets)):
        x_mode, x_lines, x_map = modes[ti + 1], side_lines[ti], mapped[ti]
        hunk_lines = []
        for ws, we, first_ci, last_ci in windows:
            sub = [h for ci in range(first_ci, last_ci + 1) for h in x_map[ci][2]]
            if not sub:
                continue
            d_before = x_map[first_ci][0] - clusters[first_ci][0]
            d_after = x_map[last_ci][1] - clusters[last_ci][1]
            xws, xwe = ws + d_before, we + d_after
            bc, xc = we - ws, xwe - xws
            bh = "%d,%d" % (ws if bc == 0 else ws + 1, bc)
            xh = "%d,%d" % (xws if xc == 0 else xws + 1, xc)
            hunk_lines.append("@@ -%s +%s @@" % (bh, xh))
            pos = ws
            for b0, b1, x0, x1 in sub:
                _emit_lines(hunk_lines, " ", b_lines[pos:b0])
                _emit_lines(hunk_lines, "-", b_lines[b0:b1])
                _emit_lines(hunk_lines, "+", x_lines[x0:x1])
                pos = b1
            _emit_lines(hunk_lines, " ", b_lines[pos:we])
        mode_changed = mode_decided and x_mode != b_mode
        if not hunk_lines and not mode_changed:
            per_target.append("")
            continue
        hdr = ["diff --git a/%s b/%s" % (path, path)]
        if mode_changed:
            hdr.append("old mode %s" % b_mode)
            hdr.append("new mode %s" % x_mode)
        if hunk_lines:
            hdr.append("--- a/%s" % path)
            hdr.append("+++ b/%s" % path)
            hdr.extend(hunk_lines)
        per_target.append("\n".join(hdr))
    return per_target


def hunk_scoped(g, base, targets, paths, context=HUNK_CONTEXT):
    """The diffs of TARGETS against BASE on PATHS, scoped to the hunks the merge decided (when TARGETS is
    (main, tip, merge), every conflicted hunk and every hunk where MERGE is not one side's change carried as it
    stands; when TARGETS is (main, tip), every hunk both sides changed) with bounded context. Paths that are not
    regular text blobs across all revisions keep their path-scoped git diff."""
    if not paths:
        return ["" for _ in targets]
    commits = (base, *targets)
    entries = {c: _tree_entries(g, c, paths) for c in commits}
    blob_shas = [entries[c][p][2] for p in paths
                 if all(_is_regular_blob(entries[c].get(p)) for c in commits)
                 for c in commits]
    blobs = _read_blobs(g, blob_shas)
    hunk_cache, parts, fallback = {}, [[] for _ in targets], []
    for path in paths:
        res = _hunk_diff_file(g, path, base, targets, entries, blobs, hunk_cache, context)
        if res is None:
            fallback.append(path)
            continue
        for ti, text in enumerate(res):
            if text:
                parts[ti].append(text)
    if fallback:
        for ti, text in enumerate(scoped(g, base, targets, fallback)):
            if text:
                parts[ti].append(text)
    return ["\n".join(p) for p in parts]


class _Matcher(difflib.SequenceMatcher):
    """difflib's own answer on two strings with no junk, found faster: the longest match, of those the earliest in a,
    then in b. A match of length k holds one of every shorter length, so its length is doubled, then bisected, on
    slices. difflib's table costs a repetitive window its square at every step (compact-no-budget)."""
    def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
        a, b = self.a, self.b
        ahi, bhi = len(a) if ahi is None else ahi, len(b) if bhi is None else bhi

        def first(k):
            there = {b[j:j + k] for j in range(blo, bhi - k + 1)}
            return next((i for i in range(alo, ahi - k + 1) if a[i:i + k] in there), None)

        size, at, past = 0, alo, min(ahi - alo, bhi - blo) + 1   # a match of SIZE stands AT; none of PAST does
        while past - size > 1:
            k = min(2 * size or 1, (size + past) // 2)
            i = first(k)
            if i is None:
                past = k
            else:
                size, at = k, i
        return difflib.Match(at, b.find(a[at:at + size], blo, bhi) if size else blo, size)


def _common_prefix(a, i, b, j):
    """How many characters A from I and B from J share, by slices that double, then halve."""
    n, step, most = 0, 64, min(len(a) - i, len(b) - j)
    while step and n < most:
        if a[i + n:i + n + step] == b[j + n:j + n + step]:
            n, step = n + step, 2 * step
        else:
            step //= 2
    return min(n, most)


def character_edits(old, new):
    """Keep repetitive equal runs without SequenceMatcher's quadratic work on an entire long line.
    Match at most 1024 characters per side, then scan equal prefixes directly. A clipped window's trailing
    change waits for the next window: it may just be a shifted boundary. Every input character is emitted."""
    a = b = 0
    while a < len(old) or b < len(new):
        equal = _common_prefix(old, a, new, b)
        if equal:
            yield "equal", old[a:a + equal], new[b:b + equal]
            a += equal; b += equal
        if a == len(old) or b == len(new):
            yield "replace", old[a:], new[b:]
            return
        left, right = old[a:a + 1024], new[b:b + 1024]
        ops = _Matcher(None, left, right, autojunk=False).get_opcodes()
        if (a + len(left) < len(old) or b + len(right) < len(new)) and ops[-1][0] != "equal":
            ops.pop()
        if not ops:
            ops = [("replace", 0, len(left), 0, len(right))]
        for tag, i, j, start, end in ops:
            yield tag, left[i:j], right[start:end]
        a += ops[-1][2]; b += ops[-1][4]


class _Past(Exception):
    """compact()'s text passed its limit."""


def compact(diffs, limit=None):
    """Compact unified hunks without losing edits, including newline-only edits (git word-diff ignores those).
    Changed blocks use JSON strings so newline edits stay visible; only equal character runs are abbreviated.
    None as soon as the texts together pass LIMIT characters: what is left could only add to them."""
    def unchanged(text):
        if len(text) > 240:
            return text[:120] + "[%d unchanged characters omitted]" % (len(text) - 240) + text[-120:]
        return text

    note = ("Compact diff: within changed blocks, - removes, + adds, = keeps a JSON string (\\n is a newline). "
            "Only unchanged runs may contain [N unchanged characters omitted].\n")
    out, size = [], 0

    def put(line):
        nonlocal size
        size += len(line) + 1
        if limit is not None and size > limit:
            raise _Past
        lines.append(line)

    for diff in diffs:
        lines, before, after = [], [], []
        size += len(note) - 1   # the last line ends in no newline

        def flush():
            old, new = "".join(before), "".join(after)
            for tag, removed, added in character_edits(old, new):
                if tag == "equal":
                    put("=" + json.dumps(unchanged(removed), ensure_ascii=False))
                else:
                    if removed:
                        put("-" + json.dumps(removed, ensure_ascii=False))
                    if added:
                        put("+" + json.dumps(added, ensure_ascii=False))
            before.clear(); after.clear()

        try:
            hunk, side = False, None
            for line in diff.split("\n"):
                if line.startswith("diff --git "):
                    hunk = False
                if hunk and line.startswith(("-", "+")):
                    side = before if line[0] == "-" else after
                    side.append(line[1:] + "\n")
                    continue
                if hunk and side and line.startswith("\\"):
                    # "\ No newline at end of file" qualifies the -/+ line above it: that line has no newline, and
                    # the block stays open so a long last line still pairs with its other side
                    side[-1] = side[-1][:-1]
                    side = None
                    continue
                side = None
                flush()
                put(" " + unchanged(line[1:]) if line.startswith(" ") else line)
                if line.startswith("@@ "):
                    hunk = True
            flush()
        except _Past:
            return None
        out.append(note + "\n".join(lines))
    return out


def size_why(prompt, cap):
    """Size as the judge measures it (vendor caps include UTF-8 and agy's message escaping)."""
    return "%d > %d chars" % (getattr(cap[1], "measure", len)(prompt), cap[0])


def _smaller(a, b, cap):
    measure = getattr(cap[1], "measure", len)
    return a if measure(a) <= measure(b) else b


def _three(d):
    """D, one diff per target (main's, the branch's and, but for too_large, the merge's), as the prompt's three."""
    return list(d) + [""] * (3 - len(d))


def _headers(paths):
    """The least PATHS cost a prompt: each is in one diff at least, its header `diff --git a/P b/P`. A list past a cap
    by that alone is never handed to git, whose argument list it could outgrow."""
    return sum(2 * len(p) + 16 for p in paths)


def _shown(path):
    """PATH as text any stream or record can write: a byte that is no UTF-8 replaced."""
    return os.fsencode(path).decode("utf-8", "replace")


def _named(paths, most=3):
    paths = [_shown(p) for p in paths or ()]
    return ", ".join(paths[:most]) + (" and %d more" % (len(paths) - most) if len(paths) > most else "")


def _rungs(g, base, targets, paths, floor=False, limit=None, sides=None, question="merge"):
    """PATHS' ladder, fullest first: the diffs of TARGETS against BASE path-scoped, plain then compact character edits,
    then scoped to the hunks the merge decided, plain then compact. Each rung is a call giving (hunks, the diffs), read
    once and only when first asked: a judge the first rung fits never pays for the hunks. FLOOR stands the shorter side
    in for a merge not made yet: a side's diff counts the old lines it rewrote, which a merge need not carry where the
    other side deleted or moved them, so the longer one would refuse a merge the judge can read. A compact rung whose
    diffs alone take any prompt past LIMIT, the widest judge's, fits none: its diffs are None. SIDES' paths instead
    show just their changed side to the merge, labelled in MERGE, on every rung. Under the sandbox QUESTION the FLOOR is
    the snapshot's own diff: a result that keeps the work repeats it, and the branch's side is often empty."""
    sides = _one_sided(g, base, targets, paths, question=question) if sides is None else sides
    done, room = [], None if limit is None else limit - min(len(t % ("", "", "")) for t in QUESTIONS[question].values())

    def rung(k):
        while len(done) <= k:
            if len(done) == 0:
                done.append((False, _read_diffs(g, base, targets, paths, sides)))
            elif len(done) == 2:
                done.append((True, _read_diffs(g, base, targets, paths, sides, hunks=True)))
            else:
                done.append((done[-1][0], compact(done[-1][1], room)))
        hunks, d = done[k]
        return (hunks, [*d, d[0] if question == "sandbox" else min(d, key=len)]) if floor and d is not None else done[k]
    return [functools.partial(rung, k) for k in range(4)]


def _least(rungs, scope, cap, question="merge"):
    """The smaller of a ladder's two hunk rungs' prompts in SCOPE, as CAP measures it: what a refusal reports. The plain
    one where compact stopped at the widest cap: its text's whole size was never read."""
    plain, d = prompt_for(_three(rungs[2]()[1]), scope, question), rungs[3]()[1]
    return plain if d is None else _smaller(plain, prompt_for(_three(d), scope, question), cap)


def units(g, base, targets, paths):
    """PATHS grouped for pieces, in path order: a rename's two names (git pairs them only in one diff naming both, as
    hunk_scoped's batched fallback does) and a file with a folder that replaced it, or that it replaced, stay in one
    group. The renames are read from each target's whole name-status, never with PATHS as git's arguments."""
    parent = {p: p for p in paths}

    def find(p):
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    for x in targets:
        words = git(g, "diff", "-M", "--name-status", "-z", base, x, timeout=300, strip=False,
                    errors="surrogateescape").split("\0")
        i = 0
        while i < len(words) and words[i]:
            n = 2 if words[i][:1] in ("R", "C") else 1
            pair = words[i + 1:i + 1 + n]
            i += 1 + n
            if len(pair) == 2 and all(p in parent for p in pair):
                parent[find(pair[0])] = find(pair[1])
    for p in paths:
        parts = p.split("/")
        for k in range(1, len(parts)):
            if "/".join(parts[:k]) in parent:
                parent[find(p)] = find("/".join(parts[:k]))
    groups = {}
    for p in paths:
        groups.setdefault(find(p), []).append(p)
    return sorted(groups.values(), key=lambda u: u[0])


def plan(g, base, targets, paths, caps, whole=None, split=True, files=(), sides=None, question="merge"):
    """How judges with CAPS (chars_cap's pairs, in preference order) read PATHS' diffs of TARGETS (main's, the branch's
    and the merge's; for sized, before any merge, _rungs' FLOOR in its place) against BASE: [Piece], every path in one. One piece where any judge takes it,
    judge by judge: WHOLE (the whole diffs, where given), then PATHS' ladder (_rungs), so the first judge reads it as it
    did before pieces. Else, with SPLIT, pieces (merge-judge-split): each group of units() on the first judge, and the
    first rung, that takes it alone, then packed first-fit into an earlier piece where that piece's judge takes both;
    past PIECES_MAX, packed again with each group's hunk rungs first (less context, fewer turns). TooLarge, its size measured
    as the first judge measures it, when SPLIT is off and no judge takes one piece, when a group fits no judge alone,
    or past PIECES_MAX even so. SIDES is _one_sided()'s answer, read here (FILES the conflicted paths) where not given.
    QUESTION: whose templates every prompt is measured in."""
    caps = list(caps)
    if not paths:   # nothing decided: every path takes one side's change unaltered (and git reads `--` alone as all)
        return [Piece(0, [], _three(()), True)]
    lead, widest = caps[0], max(c[0] for c in caps)
    floor = len(targets) == 2
    sides = _one_sided(g, base, targets, paths, files, question) if sides is None else sides
    headers, rungs = _headers(paths), _rungs(g, base, targets, paths, floor, widest, sides, question)
    for i, (limit, fits) in enumerate(caps):
        if whole is not None and fits(prompt_for(_three(whole), False, question)):
            return [Piece(i, None, _three(whole), False)]
        if headers > limit:
            continue
        for r in rungs:
            hunks, d = r()
            scope = "hunks" if hunks else True
            if d is not None and fits(prompt_for(_three(d), scope, question)):
                return [Piece(i, list(paths), _three(d), scope)]
    single = ("%d > %d chars (path headers alone)" % (headers, lead[0]) if headers > widest
              else size_why(_least(rungs, "hunks", lead, question), lead))
    if not split:
        raise TooLarge("%s; the diffs are too large to judge, even on the hunks the merge decided (%d paths)"
                       % (single, len(paths)), "one piece")
    if headers > PIECES_MAX * widest:
        raise TooLarge("%s; the diffs are too large to judge, even in %d pieces (%d paths)"
                       % (single, PIECES_MAX, len(paths)), "pieces: more than %d" % PIECES_MAX)
    # one group is PATHS themselves: their ladder is read already
    groups = [(u, rungs if u == list(paths) else _rungs(g, base, targets, u, floor, widest, sides, question))
              for u in units(g, base, targets, paths)]
    for first in (0, 2):
        out = _pack(groups, caps, first, len(paths), question)
        if out:
            return out
    raise TooLarge("%s; the diffs are too large to judge, even in %d pieces (%d paths)"
                   % (single, PIECES_MAX, len(paths)), "pieces: more than %d" % PIECES_MAX)


def _pack(groups, caps, first, total, question="merge"):
    """GROUPS ([(paths, their ladder)]) as [Piece], each on the first judge of CAPS and the first rung, from FIRST
    on and then those before it, that takes it alone, packed first-fit; None past PIECES_MAX. TooLarge when a group of the merge's TOTAL paths fits no
    judge alone."""
    lead, widest, out = caps[0], max(c[0] for c in caps), []
    for unit, ladder in groups:
        mine, uh = None, _headers(unit)
        for i, (limit, fits) in enumerate(caps):
            for r in ((*ladder[first:], *ladder[:first]) if uh <= limit else ()):
                hunks, d = r()
                scope = "piece-hunks" if hunks else "piece"
                if d is not None and fits(prompt_for(_three(d), scope, question)):
                    mine = Piece(i, list(unit), _three(d), scope)
                    break
            if mine:
                break
        if mine is None:
            size = ("%d > %d chars (path headers alone)" % (uh, lead[0]) if uh > widest
                    else size_why(_least(ladder, "piece-hunks", lead, question), lead))
            raise TooLarge("%s; the diffs are too large to judge, even in pieces: %s alone, on the hunks the merge "
                           "decided (%d paths)" % (size, _named(unit), total),
                           "pieces: %s alone" % _named(unit, 1)[:80])
        for k, pc in enumerate(out):
            three = [a + "\n" + b if a and b else a or b for a, b in zip(pc.three, mine.three)]
            scope = "piece-hunks" if "piece-hunks" in (pc.scope, mine.scope) else "piece"
            if caps[pc.judge][1](prompt_for(three, scope, question)):
                out[k] = Piece(pc.judge, pc.paths + mine.paths, three, scope)
                break
        else:
            out.append(mine)
            if len(out) > PIECES_MAX:
                return None
    return out


def _asked(g, base, snap, files, question):
    """FILES, and under the sandbox QUESTION every path the snapshot SNAP changed, whoever names them (this command
    names none): its scoped prompts say so. NotOnBase where SNAP's one parent is not BASE: its work reads against no other."""
    if question != "sandbox":
        return files
    if git(g, "rev-list", "--parents", "-n", "1", snap).split()[1:] != [base]:
        raise NotOnBase("the snapshot %s is not one commit on the merge base %s" % (snap[:12], base[:12]))
    return sorted({*(files or ()), *names(g, base, snap)})


def pieces(repo, main, tip, merge, scratch, files=(), caps=(CLAUDE_CAP,), split=True, question="merge"):
    """How CAPS' judges read MERGE (a merge of TIP and MAIN in REPO): plan() over the three diffs against their merge
    base, whole first, else on the paths the merge decided (FILES, the conflicted ones, among them). Safe one-sided
    paths show their changed side to the merge instead, even when whole fits. TooLarge when no judge may read it,
    Held when git fails."""
    g = judged_view(repo, (main, tip, merge), scratch)
    try:
        base = git(g, "merge-base", tip, main)
        targets, files = (main, tip, merge), _asked(g, base, main, files, question)
        paths = decided(g, base, main, tip, merge, files)
        sides = _one_sided(g, base, targets, paths, files, question)
        whole = None
        if sides:
            all_paths = sorted(set().union(*(names(g, base, x) for x in targets)))
            # Skip whole views whose headers cannot fit; even fitting character counts can overflow argv
            # in bytes (multibyte paths or a low exec limit). This view is optional: plan() can scope it.
            if _headers(all_paths) <= max(c[0] for c in caps):
                try:
                    whole = _read_diffs(g, base, targets, all_paths, sides)
                except OSError as e:
                    if e.errno != errno.E2BIG:
                        raise
        else:
            whole = [git(g, *DIFF, base, x, timeout=300) for x in targets]
        if whole is not None and caps[0][1](prompt_for(whole, False, question)):   # the common case: one prompt, no ladder read
            return [Piece(0, None, whole, False)]
        return plan(g, base, targets, paths, caps, whole, split, files, sides, question)
    finally:
        vendorbox._rmtree(g)


def diffs(repo, main, tip, merge, scratch, files=(), cap=CLAUDE_CAP):
    """(the three diffs against the merge base of TIP and MAIN, a one-sided path's from its side to MERGE, scope) as one prompt CAP's judge takes (pieces()
    without pieces): whole (False) when they fit, else scoped to the paths the merge decided (True: plain, then compact
    character edits), else scoped to the hunks the merge decided ('hunks': plain, then compact character edits).
    TooLarge when even those do not fit, Held when git fails."""
    (p,) = pieces(repo, main, tip, merge, scratch, files, (cap,), split=False)
    return p.three, p.scope


def too_large(repo, main, tip, files, cap=CLAUDE_CAP, caps=None):
    """sized()'s refusal alone: why no merge of TIP into MAIN could be judged, or None."""
    return sized(repo, main, tip, files, list(caps or (cap,)))[0]


def sized(repo, main, tip, files, caps, question="merge"):
    """Before the resolver is paid: (why no merge of TIP into MAIN could be judged by CAPS' judges (chars_cap's pairs,
    in preference order), or None; how many judge turns one may take, for the time to keep). Main's and the branch's
    diffs on the hunks every merge decides (every hunk both sides changed in FILES or any both-changed path, and full
    diffs of non-hunk-scopable paths) are in any prompt the judge would read, and a merge that keeps both sides adds
    its own, for which the shorter of them stands in (under the sandbox QUESTION the snapshot's), so plan() reads those three. A merge may still come out past the caps
    once made: the judge's own read decides, and the turns are a third over plan()'s for it. Resolve source refs before
    borrowing objects. Best effort: a git that fails here says (None, 1)."""
    try:
        # The bare view borrows objects, not refs. Resolve source ref names here: previously origin/main was
        # absent in the view, silently returning None while a builder's identical SHA reached the size check.
        main, tip = (git(repo, "rev-parse", "--verify", x + "^{commit}") for x in (main, tip))
        with tempfile.TemporaryDirectory(prefix="remedy-size.") as t:
            g = judged_view(repo, (main, tip), t)
            try:
                base = git(g, "merge-base", tip, main)
                both = sorted(set(_asked(g, base, main, files, question) or ()) | (names(g, base, main) & names(g, base, tip)))
                try:
                    n = len(plan(g, base, (main, tip), both, caps, question=question))
                    return None, 1 if n == 1 else min(PIECES_MAX, -(-4 * n // 3))
                except TooLarge as h:
                    big = h
            finally:
                vendorbox._rmtree(g)
    except (Held, OSError, ValueError, subprocess.SubprocessError):
        return None, 1
    # the size first, the cause and the running core before the paths the queue cuts (merge_size_why adds the core)
    return "%s; files %d, both %d; %s; main %s, branch %s; paths %s" % (
        str(big).partition("; ")[0], len(files), len(both), big.short, main[:12], tip[:12],
        ", ".join(_shown(p) for p in both)), 1


def verdict_of(reply, question="merge"):
    """The verdict in REPLY: its last line alone (a closing fence aside), so a verdict-shaped line quoted earlier never
    outranks a last line that does not read, which is unsure (S14's second review). The sandbox QUESTION names main's
    side `work`: its word, once read, is the record's `main`, and a reply with a `main` of its own answered another."""
    said = {}
    lines = [l.strip().strip("`").strip() for l in (reply or "").splitlines()]
    lines = [l for l in lines if l]
    with contextlib.suppress(ValueError):
        said = json.loads(lines[-1]) if lines else {}
    if not isinstance(said, dict) or "verdict" not in said:
        said = {}
    v = said.get("verdict") if said.get("verdict") in ("pass", "fail") else "unsure"
    if question == "sandbox":
        work, stray = said.pop("work", None), "main" in said
        said["main"] = work if work in ("kept", "lost", "unsure") and not stray else None
    if v == "pass" and (said.get("main"), said.get("branch")) != ("kept", "kept"):
        v = "unsure"   # a pass that does not keep both sides is no pass
    return v, said


def judge(repo, main, tip, merge, scratch, timeout=JUDGE_MAX, ask=None, model=JUDGE_MODEL, files=(), cap=CLAUDE_CAP,
          judges=None, budget=None, question="merge"):
    """D4-A's judge of MERGE (a merge of TIP and MAIN in REPO): {verdict: pass|fail|unsure, why, no_result, scoped,
    …}. ASK, (prompt, seconds, scratch) -> (reply, spent, no_result): the judge's model (claude_ask() by default);
    MODEL names it for the record, CAP (chars_cap's pair) its input cap, FILES the conflicted paths; JUDGES ([Judge],
    in preference order) in place of the three names several (merge-judge-split). TIMEOUT, or a callable giving it
    once the diffs are read: one turn's most; BUDGET, seconds or such a callable, every turn's together (TIMEOUT a turn
    by default). Diffs past every cap, whole, scoped and in pieces (pieces), are unsure, asked of no model: no judge is
    possible, so the merge holds. A read that failed (a commit not there, a git or a folder that failed, a signal) is
    no result, asked of no model: the host's, never the merge's word. The vendor judges read it in a read-only turn, where "no tools" means none worth
    using. A merge read in pieces asks each piece of its own judge in turn, with at most its even share of the budget
    left; the first that does not pass ends it and is the merge's verdict, its paths named. Time the launcher cut is
    never the merge's word: a share under JUDGE_MIN (a minute, for a merge in one prompt) asks nothing and is no
    result, and so is a piece timed out on a share under JUDGE_MAX. `pieces` records every turn asked. QUESTION `sandbox` (QUESTIONS):
    MAIN is a builder's snapshot, MERGE its repaired work; one that is not a commit on the merge base holds (_asked)."""
    js = [Judge(*j) for j in judges] if judges else [Judge(None, model, cap, ask)]
    try:
        parts = pieces(repo, main, tip, merge, scratch, files, [j.cap for j in js], question=question)
    except TooLarge as h:
        return dict(verdict="unsure", why=str(h)[:400], model=js[0].model, judge=js[0].name, no_result=False,
                    too_large=True)
    except NotOnBase as h:
        return dict(verdict="unsure", why=str(h), model=js[0].model, judge=js[0].name, no_result=False)
    except (Held, OSError, ValueError, subprocess.SubprocessError) as h:
        return dict(verdict="unsure", why=("the judge could not read the merge: %s" % (str(h) or type(h).__name__))[:400],
                    model=js[0].model, judge=js[0].name, no_result=True)
    most = timeout() if callable(timeout) else timeout
    total = most * len(parts) if budget is None else (budget() if callable(budget) else budget)
    if len(parts) == 1:
        p, j = parts[0], js[parts[0].judge]
        seconds = int(min(most, total))
        if budget is not None and seconds < 60:   # the diffs' read spent it
            return dict(verdict="unsure", why="no time left for the judge: %d s" % max(seconds, 0), model=j.model,
                        judge=j.name, no_result=True, scoped=p.scope)
        reply, cost, lost = (j.ask or claude_ask())(prompt_for(p.three, p.scope, question), seconds, scratch)
        v, said = verdict_of(reply, question)
        return dict(verdict=v, why=str(said.get("why") or cost.get("error") or "no verdict line")[:400],
                    main=said.get("main"), branch=said.get("branch"), model=j.model, judge=j.name, no_result=bool(lost),
                    scoped=p.scope, **cost)
    end, asked = time.time() + total, []

    def ended(v, why, said, cost, lost):
        """The merge's verdict once a piece did not pass, or every piece did: what every turn spent, summed."""
        spent_ = dict(cost)
        paid = [a["cost_usd"] for a in asked if a.get("cost_usd") is not None]
        spent_.update(cost_usd=round(sum(paid), 6) if paid else None,
                      seconds=sum(a.get("seconds") or 0 for a in asked),
                      model_served=sorted({m for a in asked for m in a["model_served"]}))
        return dict(verdict=v, why=why[:400], main=said.get("main"), branch=said.get("branch"),
                    model=", ".join(sorted({a["model"] for a in asked})) or j.model,
                    judge=", ".join(sorted({a["judge"] for a in asked if a["judge"]})) or j.name,
                    no_result=bool(lost), scoped="pieces", pieces=asked, **spent_)
    for k, p in enumerate(parts):
        j = js[p.judge]
        label = "piece %d of %d (%s)" % (k + 1, len(parts), _named(p.paths))
        seconds = int(min(most, (end - time.time()) / (len(parts) - k)))
        if seconds < JUDGE_MIN:
            return ended("unsure", "no time left for the judge's %s: %d s" % (label, max(seconds, 0)), {}, {}, True)
        reply, cost, lost = (j.ask or claude_ask())(prompt_for(p.three, p.scope, question), seconds, scratch)
        v, said = verdict_of(reply, question)
        lost = lost or (seconds < JUDGE_MAX and str(cost.get("error") or "").startswith("timed out"))
        asked.append(dict(paths=[_shown(x) for x in p.paths], judge=j.name, model=j.model, scoped=p.scope, verdict=v,
                          why=str(said.get("why") or cost.get("error") or "no verdict line")[:200],
                          cost_usd=cost.get("cost_usd"), seconds=cost.get("seconds"),
                          model_served=cost.get("model_served") or []))
        if lost or v != "pass":
            return ended(v, "%s: %s" % (label, asked[-1]["why"]), said, cost, lost)
    return ended("pass", "every piece passed (%d)" % len(parts), {"main": "kept", "branch": "kept"}, cost, False)


# --- the private merge (remedy-wall S2, docs/remedy-wall-2026-12-26.md) ---------------------------------------------
# Three siblings under one folder no box is ever granted: `candidate`, whose git only the launcher runs; `editor`, a
# copy of it that one walled turn may ruin, git dir and all; `check`, a copy of the candidate a local check may ruin (S5).
# Nothing registers them (no worktree, remote or ref in the live repository), so a launcher that dies here leaves a folder
# no later git enters.

# the live checkout's own git, its config and hooks as they stand: what an installation there would run
LIVE_GIT = [GIT[0], "-c", "core.fsmonitor=false"]
FILES = ("100644", "100755")
Stages = Dict[int, Tuple[str, str]]


class Entry(NamedTuple):
    """One path of the candidate as it stood before the turn."""
    stages: Stages                      # index stage -> (mode, object id): 0 alone, or a conflict's 1, 2 and 3
    work: Optional[Tuple[str, str]]     # the work file's (mode, raw blob id), a folder's ("040000", ""), None: no file


class Merge(NamedTuple):
    """What private_merge prepared. Every path is the bytes git holds."""
    root: Path
    candidate: Path
    editor: Path
    check: Path                         # not made here: check_copy's, once the turn's work is in the candidate
    editor_temp: Path                   # each box's own temp leaf (box()'s scratch), beside its tree, never above it
    check_temp: Path
    head: str
    second: str
    question: str
    inventory: Dict[bytes, Entry]
    markers: Dict[bytes, List[int]]     # the marker sizes written in each conflicted path, or its attribute's (no marker)
    whole: Set[bytes]                   # conflicts git merged no text of (`-merge`, a binary): one side's alone is there
    turns: int                          # judge turns the merge may take (sized)
    git: Callable[..., str]             # git() in the candidate on `env`; a caller's own env= and timeout= win
    env: Dict[str, str]                 # _private_env: none of the caller's git settings
    kept: List[str]                     # a word added here keeps the folders (an editor whose end nobody saw)


def _private_env() -> Dict[str, str]:
    """The candidate's git environment: no inherited GIT_* but the launcher's identity, no global or system settings,
    no replace refs, and no fetch of an object the source lacks. The stand-in identity is for the open merge alone: whoever
    commits names its own GIT_AUTHOR_* and GIT_COMMITTER_*, which a `-c user.name` does not beat."""
    ids = {k: os.environ.get(k) or v for k, v in (
        ("GIT_AUTHOR_NAME", "remedy"), ("GIT_AUTHOR_EMAIL", "remedy@example.invalid"),
        ("GIT_COMMITTER_NAME", "remedy"), ("GIT_COMMITTER_EMAIL", "remedy@example.invalid"))}
    return dict({k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **ids, LC_ALL="C",
                GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1",
                GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def _outside(scratch: str, away: Sequence[str]) -> None:
    """Held where SCRATCH, a resolved folder the copies are made fresh in, lies in a folder of AWAY, a checkout or a git dir."""
    for a in away:
        if _under(scratch, os.path.realpath(a)):
            raise Held("the private merge's folder %s is inside %s" % (_shown(scratch), _shown(a)))
    for up in (scratch, *map(str, Path(scratch).parents)):
        if os.path.lexists(os.path.join(up, ".git")) or all(os.path.exists(os.path.join(up, n)) for n in ("HEAD", "objects", "refs")):
            raise Held("the private merge's folder %s is inside the repository %s" % (_shown(scratch), _shown(up)))


# a command whose text says whole which files it runs: one program and its arguments, each a whole path (the home folder's,
# or git's own `.git/…`), a long option, a single letter, `.` or the hook's own argument
_WHOLE, _HOME = r"(?:/[\w.@%+-]+)+/?", r"\$HOME|\$\{HOME\}"
_PATH = r"(?:~|\.git|%s)?%s" % (_HOME, _WHOLE)
_PLAIN = re.compile(r"""[ \t]*%s(?:[ \t]+(?:--[\w-]+(?:=(?:%s)?%s)?|-\w|%s|\.|("?)\$(?:[@*#0-9]|\{[@*#0-9]\})\1))*(?:[ \t]+2>[ \t]*/dev/null)?[ \t]*"""
                    % (_PATH, _HOME, _WHOLE, _PATH))   # after a `=` no shell reads `~` as the home folder


def _command_files(value: str, top: str) -> Optional[List[str]]:
    """The paths the shell command VALUE names, run in TOP. None where it is no _PLAIN one: a word looked up by name, a
    relative path, a quoted program or an expansion may each reach a file of the checkout, and no reading of it is whole."""
    if not _PLAIN.fullmatch(value):
        return None
    home = os.path.expanduser("~")
    named = re.findall(r"(?:(?<=[\s=])|^)" + _PATH, value)
    return [os.path.join(top, re.sub(r"^(?:~|\$HOME|\$\{HOME\})", lambda _: home, p)) for p in named]


def _hops(path: str) -> List[str]:
    """Every link on the way to the absolute PATH, a folder's included, each by its folder's real name, and where it ends."""
    at, todo, links = os.sep, path.split(os.sep)[::-1], []
    while todo:
        name = todo.pop()
        if name in ("", ".", ".."):
            at = os.path.dirname(at) if name == ".." else at
            continue
        here = os.path.join(at, name)
        if len(links) < 40 and os.path.islink(here):   # past 40 the kernel follows none
            links.append(here)
            to = os.readlink(here)
            at, todo = os.sep if to.startswith(os.sep) else at, todo + to.split(os.sep)[::-1]
        else:
            at = here
    return [*links, at]


def _hooks_outside(live: Callable[..., str], top: str, gits: Sequence[str]) -> None:
    """Unfit where git machinery of the live checkout TOP is a path of its own, there now or not: a hook, a hook or
    fsmonitor command (hook.<name>.command, git 2.54), a config or attributes file git reads. Installing the merge would
    run it, or let it choose what runs. A command whose text does not say what it runs is refused alike; what a hook
    outside the checkout, or a program such as `/usr/bin/make`, goes on to read is the project's, and so are git's other
    command settings (core.sshCommand)."""
    rows = live("config", "--show-origin", "-z", "--list", strip=False, errors="surrogateescape").split("\0")
    config = [(o.partition(":"), kv.partition("\n")) for o, kv in zip(rows[::2], rows[1::2])]
    last = {k: v for _, (k, _, v) in config}
    # the places git reads by itself: a link there may name a file the merge brings, which holds no setting yet
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    named = [live("rev-parse", "--path-format=absolute", "--git-path", "info/attributes"), os.path.expanduser("~/.gitconfig"),
             *(os.path.join(xdg, "git", n) for n in ("config", "attributes")),
             *(os.path.join(top, f) for f in map(os.environ.get, ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM")) if f)]
    if last.get("core.hookspath") != "":   # git finds no hook by an empty one, and does not print its folder
        named.append(live("rev-parse", "--path-format=absolute", "--git-path", "hooks"))
        if os.path.isdir(named[-1]):
            named += [os.path.join(named[-1], n) for n in os.listdir(named[-1]) if not n.endswith(".sample")]
    no = ("false", "no", "off", "0", "")
    off = {k for k, on in {k: v if eq else "true" for _, (k, eq, v) in config if k.startswith("hook.")}.items()
           if k.endswith(".enabled") and on.lower() in no}   # a key with no `=` is true
    monitor = ["", *(v for _, (k, _, v) in config if k == "core.fsmonitor")][-2:][0]   # the last one is LIVE_GIT's own
    runs = [("core.fsmonitor", monitor)] if monitor.lower() not in (*no, "true", "yes", "on", "1") else []
    for (kind, _, origin), (key, _, value) in config:
        home = os.path.join(top, origin) if kind == "file" else ""
        named += [home] if home else []
        if home and re.fullmatch(r"include(if\..+)?\.path", key, re.S):   # beside the path git opened, a link or not
            named.append(os.path.join(os.path.dirname(home), os.path.expanduser(value)))
        if key == "core.attributesfile" and value:
            named.append(os.path.join(top, os.path.expanduser(value)))
        if re.fullmatch(r"hook\..+\.command", key, re.S) and key[:-7] + "enabled" not in off:
            runs.append((key, value))
    for key, value in runs:
        files = _command_files(value, top)
        if files is None:
            raise Unfit("the checkout's %s does not say by whole paths what it runs (%s)" % (_shown(key), _shown(value)))
        named += files
    # in one case: a Mac's disk opens a file under any. No merge brings `.git` or a git dir in the checkout; one around it
    # (a worktree in its bare repository) excuses nothing
    mine = top.casefold()
    inner = [os.path.join(mine, ".git"), *(g.casefold() for g in gits if g.casefold() != mine and _under(g.casefold(), mine))]
    for f in (f for h in named for f in _hops(h)):   # a link of the checkout's own is its content too
        if _under(f.casefold(), mine) and not any(_under(f.casefold(), g) for g in inner):
            raise Unfit("the checkout runs a git hook or setting of its own content (%s)" % _shown(os.path.relpath(f, top)))


def _changed(run: Callable[..., str], *revs: str) -> Set[bytes]:
    return {os.fsencode(p) for p in run("diff", "--name-only", "--no-renames", "--ignore-submodules=none", "-z", *revs,
                                        strip=False, errors="surrogateescape").split("\0") if p}


def _attrs(run: Callable[..., str], paths: Set[bytes], *wanted: str) -> Dict[Tuple[bytes, str], str]:
    f = run("check-attr", "-z", "--stdin", *wanted, strip=False, errors="surrogateescape",
            data=b"".join(p + b"\0" for p in sorted(paths))).split("\0") if paths else []
    return {(os.fsencode(f[i]), f[i + 1]): f[i + 2] for i in range(0, len(f) - 2, 3)}


def _settings(run: Callable[..., "subprocess.CompletedProcess[str]"], pattern: str, *form: str) -> Dict[str, str]:
    rows = run("config", *form, "-z", "--get-regexp", pattern, ok=(0, 1), strip=False).stdout.split("\0")
    return {k: v for k, _, v in (r.partition("\n") for r in rows if r)}


def _filters(live: Callable[..., "subprocess.CompletedProcess[str]"]) -> Set[str]:
    """The filters the live checkout would run a command for."""
    return {k.split(".", 1)[1].rpartition(".")[0] for k, v in _settings(live, r"^filter\..+\.(clean|smudge|process)$").items() if v}


def _drivers(run: Callable[..., str], paths: Set[bytes]) -> Dict[bytes, Tuple[str, Optional[str]]]:
    """Which merge driver takes each of PATHS, and the command behind its name."""
    cfg = _settings(run, r"^merge\.(default|.+\.driver)$")
    named = {p: v if v != "unspecified" else cfg.get("merge.default", v) for (p, _), v in _attrs(run, paths, "merge").items()}
    return {p: (v, cfg.get("merge.%s.driver" % v)) for p, v in named.items()}


def _install_drivers(live: Callable[..., str], cand: Path, env: Dict[str, str], timeout: float) -> None:
    """wharf's list, traps and keel drivers in the candidate, as run-vendor's merge_drivers sets them in the clone, on the
    paths the clone's own info/attributes gives them (list-merge judges that file by origin's main, which is not here).
    A failure is no stop: _drivers' compare holds where the two then differ."""
    tool = common.tool("list-merge")
    if tool:
        subprocess.run([sys.executable, str(tool), "install", str(cand)], capture_output=True, timeout=timeout,
                       stdin=subprocess.DEVNULL, env=env)
    info = Path(live("rev-parse", "--path-format=absolute", "--git-path", "info/attributes"))
    lines = info.read_bytes().splitlines() if info.is_file() else []
    (cand / ".git" / "info").mkdir(exist_ok=True)
    (cand / ".git" / "info" / "attributes").write_bytes(
        b"".join(l + b"\n" for l in lines if re.fullmatch(rb"\S+ merge=(union|traps|keel)", l)))


# a merge driver as it is set, and what git never says of it: that it failed and added no conflict marker to the branch's file
_WATCH = r"""n=$(grep -ac '^<<<' %A)
( DRIVER
) || {
  rc=$?
  [ "$(grep -ac '^<<<' %A)" -gt "$n" ] || printf '%%s\0' %P >> NOTE
  exit $rc
}"""


def _watched(own: Callable[..., "subprocess.CompletedProcess[str]"], note: Path) -> List[str]:
    """The `-c` settings that run every merge driver of the candidate under _WATCH, which writes each such path into NOTE."""
    told = _WATCH.replace("NOTE", shlex.quote(str(note)).replace("%", "%%"))
    return [w for k, v in _settings(own, r"^merge\..+\.driver$").items() if v for w in ("-c", "%s=%s" % (k, told.replace("DRIVER", v)))]


def stages(run: Callable[..., str], *only: str) -> Dict[bytes, Stages]:
    """The index RUN's git holds, by path and stage; ONLY `-u`, the conflicts alone (a live probe's, for private_merge)."""
    out: Dict[bytes, Stages] = {}
    for row in run("ls-files", "-s", "-z", *only, strip=False, errors="surrogateescape").split("\0")[:-1]:
        meta, _, path = row.partition("\t")
        mode, oid, stage = meta.split()
        out.setdefault(os.fsencode(path), {})[int(stage)] = (mode, oid)
    return out


def _work(path: bytes) -> Optional[Tuple[str, str]]:
    """PATH's own (mode, raw blob id), as an index would hold its bytes with no conversion."""
    try:
        st = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    if stat.S_ISDIR(st.st_mode):
        return "040000", ""
    link = stat.S_ISLNK(st.st_mode)
    data = os.readlink(path) if link else Path(os.fsdecode(path)).read_bytes()
    return "120000" if link else FILES[bool(st.st_mode & 0o100)], hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _file(top: bytes, p: bytes) -> Optional[Tuple[str, str]]:
    """The index's path P under TOP, as _work says it; None where a folder on the way is a link, which git never follows
    (one side may link the folder a file moved out of)."""
    parts = p.split(b"/")
    if any(os.path.islink(os.path.join(top, *parts[:n])) for n in range(1, len(parts))):
        return None
    return _work(os.path.join(top, p))


def _open_merge(own: Callable[..., str], head: str, second: str, probe: Optional[Dict[bytes, Stages]], watch: Sequence[str]) -> Dict[bytes, Stages]:
    """SECOND merged into the detached HEAD and left open: its conflicts, which are PROBE's exactly where one is given."""
    rc = own(*watch, "merge", "--no-ff", "--no-commit", "--no-edit", "-q", second, ok=(0, 1)).returncode
    left = stages(own, "-u")
    if own("rev-parse", "HEAD") != head or own("rev-parse", "-q", "--verify", "MERGE_HEAD", ok=(0, 1)).stdout.strip() != second:
        raise Unfit("the merge of %s into %s does not stay open" % (second[:12], head[:12]))
    odd = [p for p, s in left.items() if any(mode not in FILES for mode, _ in s.values())]
    if odd:   # said before the compare: a live checkout fast-forwards a submodule it holds, which is not here
        raise Unfit("a conflict of links or submodules is a person's: %s" % _named(sorted(odd)))
    if bool(rc) != bool(left) or probe is not None and left != probe:
        raise Unfit("the private merge of %s stops on other conflicts than the checkout's: %s" % (
            second[:12], _named([p for p in sorted({*left, *(probe or {})}) if left.get(p) != (probe or {}).get(p)]) or "none"))
    return left


def _foretold(own: Callable[..., str], second: str, watch: Sequence[str]) -> Tuple[Set[bytes], Set[bytes], Dict[bytes, List[bytes]]]:
    """(every path git's merge of SECOND into HEAD speaks of, those whose two texts it did not merge, each file both sides
    renamed -> its new name in HEAD and in SECOND), in its own words, asked while the folder is HEAD's: it reads the
    attributes there, and the merge may change them. HEAD by that name: git parks a file as `<name>~HEAD`, as the merge will."""
    out = own(*watch, "merge-tree", "--write-tree", "-z", "--messages", "HEAD", second, ok=(0, 1), strip=False,   # cq: git-floor asked in _prepare
              errors="surrogateescape").stdout.split("\0")
    named: Set[bytes] = set()
    kept: Set[bytes] = set()
    apart: Dict[bytes, List[bytes]] = {}
    at = out.index("") + 1   # past the tree and its conflicts: (how many paths, each of them, the kind, the words) a message
    while at < len(out) and re.fullmatch("[0-9]+", out[at]):   # advice on submodules ends it, in no such form
        n = int(out[at])
        paths, kind = [os.fsencode(p) for p in out[at + 1:at + 1 + n]], out[at + 1 + n]
        named.update(paths)
        if kind == "CONFLICT (binary)":
            kept.update(paths)
        elif kind == "CONFLICT (rename/rename)" and n == 3:
            apart[paths[0]] = paths[1:]
        at += n + 3
    return named, kept, apart


def _widths(path: Optional[Path], size: int, sides: Sequence[bytes]) -> List[int]:
    """The marker sizes in a conflicted file, read off the lines git and wharf's drivers label (a renamed path's inner
    conflict is wider, a driver may keep to 7); SIZE, its attribute's when the merge ran, where it holds none. A line one
    of the SIDES held before the merge is the file's own."""
    text, marker = path.read_bytes() if path and path.is_file() else b"", rb"^(<+) (?:HEAD|ours|component|\.merge_file_\w+)(?::.*)?$"
    own = {line.rstrip(b"\r") for side in sides for line in side.split(b"\n")}
    found = (re.match(marker, line) for line in {x.rstrip(b"\r") for x in text.split(b"\n")} - own)
    return sorted({len(m.group(1)) for m in found if m}) or [size]


def _blob(own: Callable[..., str], oid: str) -> bytes:
    return os.fsencode(own("cat-file", "blob", oid, strip=False, errors="surrogateescape"))


def _tree(own: Callable[..., str], commit: str) -> Dict[bytes, Tuple[str, str]]:
    """COMMIT's every path -> (blob or commit, id)."""
    rows = own("ls-tree", "-r", "-z", commit, strip=False, errors="surrogateescape").split("\0")[:-1]
    return {os.fsencode(name): (kind, oid) for meta, _, name in (r.partition("\t") for r in rows) for _, kind, oid in [meta.split()]}


def _sides(own: Callable[..., str], both: Sequence[Dict[bytes, Tuple[str, str]]], left: Dict[bytes, Stages]) -> Dict[bytes, List[bytes]]:
    """Each conflicted path's files as BOTH commits' trees hold them. A stage may be a text git wrote itself, markers included (a path
    both sides renamed), so one counts only where a commit has that file."""
    if not left:
        return {}
    trees = [{p: oid for p, (kind, oid) in t.items() if kind == "blob"} for t in both]
    held = {oid for t in trees for oid in t.values()}
    return {p: [_blob(own, o) for o in sorted({t[p] for t in trees if p in t} | {oid for _, oid in s.values() if oid in held})]
            for p, s in left.items()}


def _inventory(own: Callable[..., str], live: Callable[..., str], cand: Path, left: Dict[bytes, Stages],
               time_left: Callable[[], float]) -> Dict[bytes, Entry]:
    """Every path of the open merge with its work file. Unfit where a file could not go back as the bytes it holds: an
    untracked leftover, a path the merge touches that git converts on its way to or from the folder (CRLF bytes under a
    `text` attribute go back as LF), or that a filter of the live checkout would run on."""
    top, inv = os.fsencode(cand), {}
    for p, s in stages(own).items():
        time_left()
        inv[p] = Entry(s, _file(top, p))
    loose = own("ls-files", "--others", "-z", strip=False, errors="surrogateescape").split("\0")[:-1]
    if loose:
        raise Unfit("the merge leaves files outside the index: %s" % _named(loose))
    touched = (_changed(own, "--cached", "HEAD") | set(left)) & set(inv)   # a path the merge deletes has nothing to convert
    said = _attrs(own, touched, "filter", "text", "crlf", "ident", "eol", "working-tree-encoding")
    # the checkout's own attributes beside its files now, and beside the merged ones: either may name a filter by the other
    theirs = [_attrs(run, touched, "filter") for run in (live, functools.partial(live, "--work-tree=%s" % cand))]
    active = _filters(live)
    ends = {k: v.lower() for k, v in _settings(live, r"^core\.(autocrlf|eol)$").items()}
    # a key with no value is true to git, and so is any other number
    auto, native = ends.get("core.autocrlf", "no") not in ("false", "no", "off", "0", "input"), ends.get("core.eol") == "crlf"
    plain = ("unspecified", "unset")
    # the folders whose rules the answer decides: a side's .gitattributes there says more than comments
    asked = [p[:-len(b".gitattributes")] for p, s in left.items() if p.rsplit(b"/", 1)[-1] == b".gitattributes" and any(
        re.search(rb"^[ \t]*[^#\s]", _blob(own, oid), re.M) for n, (_, oid) in s.items() if n > 1)]

    def turns(p: bytes, oid: str, text: str) -> bool:
        """The merge brought P an attribute that turns the file OID on its way out or in: git left it, no import takes it."""
        data, path = _blob(own, oid), "--path=%s" % os.fsdecode(p)
        if data != os.fsencode(own("cat-file", "--filters", path, oid, strip=False, errors="surrogateescape")):
            return True
        back, lf = own("hash-object", "--stdin", path, data=data, strip=False).strip(), data.replace(b"\r\n", b"\n")
        # hash-object reads no index: git's add leaves CRLF alone under `auto` where the branch's file holds one already
        return back != oid and not (text == "auto" and back == hashlib.sha1(b"blob %d\0" % len(lf) + lf).hexdigest()
                                    and 2 in inv[p].stages and b"\r\n" in _blob(own, inv[p].stages[2][1]))

    for p in sorted(touched):
        if active & {t[p, "filter"] for t in (said, *theirs)}:
            raise Unfit("a filter of the checkout runs on %s" % _shown(p))
        settled, work, eol = inv[p].stages.get(0), inv[p].work, said[p, "eol"]
        text = said[p, "crlf"] if said[p, "text"] == "unspecified" else said[p, "text"]   # `crlf` is its older name
        # a settled path's bytes tell, and a conflict's left as one side's; git's own mix of the two has attributes alone
        turned = said[p, "ident"] not in plain or said[p, "working-tree-encoding"] not in plain or eol == "crlf" and text != "unset"
        out = settled[0] != "160000" and work != settled if settled else work and work not in inv[p].stages.values() and turned
        data = (cand / os.fsdecode(p)).read_bytes() if work and work[0] in FILES else b""
        back = b"\r\n" in data and (text in ("set", "input") or text == "unspecified" and eol in ("lf", "crlf")
                                    # `auto` leaves a binary alone, and a file whose side here holds CRLF already
                                    or text == "auto" and not settled and b"\0" not in data
                                    and (2 not in inv[p].stages or b"\r\n" not in _blob(own, inv[p].stages[2][1])))
        # the checkout's own settings, which the candidate has not, would write the file with CRLF
        wide = eol == "unspecified" and b"\n" in data and (b"\0" not in data or text == "set") and (
            auto and text != "unset" or native and text in ("set", "auto"))
        side = not settled and (turned or text not in plain) and not p.startswith(tuple(asked)) and set(inv[p].stages) != {1} and all(
            turns(p, oid, text) for n, (_, oid) in inv[p].stages.items() if n > 1)
        if out or back or wide or side:
            raise Unfit("git converts %s between its index and the folder" % _shown(p))
    return inv


def _fetch_missing(live: Callable[..., str], commits: Sequence[str]) -> None:
    """The live store holds every object of COMMITS' trees, asked of its promisor remote where the clone is partial (the
    nodes' are): the candidate borrows that store and has no remote. Objects alone, as git's own lazy fetch: no ref."""
    def missing() -> List[str]:
        rows = live("rev-list", "--objects", "--missing=print", "--no-walk", *commits, strip=False).split("\n")
        return [r[1:] for r in rows if r.startswith("?")]
    lacks, why = missing(), ""
    remotes = [k.split(".", 1)[1].rpartition(".")[0]
               for k, v in _settings(live, r"^remote\..+\.promisor$", "--type=bool").items() if v == "true"] if lacks else []
    for remote in remotes:   # each in turn, as git's own
        before: List[str] = []
        while lacks and lacks != before:   # again where a tree came: the files it names are missing too
            # the filter is named as a setting too: git would write it to the clone's config where it has none
            got = live("-c", "fetch.negotiationAlgorithm=noop", "-c", "gc.auto=0", "-c", "maintenance.auto=false",
                       "-c", "remote.%s.partialclonefilter=blob:none" % remote, "fetch", "-q", remote, "--no-tags",
                       "--no-write-fetch-head", "--recurse-submodules=no", "--filter=blob:none", "--refmap=", "--stdin",
                       ok=range(-64, 256), strip=False, data="".join(o + "\n" for o in lacks).encode())
            if got.returncode:
                why = ": git fetch %s: %s" % (_shown(remote), got.stderr.strip()[-200:])
                break
            lacks, before = missing(), lacks
    if lacks:
        raise Held("the checkout's store lacks %d objects of the merge (%s)%s" % (len(lacks), lacks[0][:12], why))


def _bases(own: Callable[..., "subprocess.CompletedProcess[str]"], *tips: str) -> List[str]:
    """Every merge base a merge of TIPS may read: where there are several, git first merges those, on their own bases."""
    level, out = set(tips), set()
    while len(level) > 1:
        level = {b for x, y in itertools.combinations(sorted(level), 2)
                 for b in own("merge-base", "--all", x, y, ok=(0, 1)).stdout.split()}
        out |= level
    return sorted(out)


def _prepare(root: Path, live: Callable[..., str], top: str, gits: Sequence[str], head: str, second: str, question: str,
             probe: Optional[Dict[bytes, Stages]], caps: Sequence, time_left: Callable[[], float]) -> Merge:
    """private_merge's work inside ROOT, its folder."""
    cand, env = root / "candidate", _private_env()

    def own(*a: str, **k: object) -> str:
        return git(cand, *a, env=env, timeout=time_left(), **k)

    def trusted(*a: str, **k: object) -> str:   # Merge.git: the preparation's time is not the caller's
        return git(cand, *a, **{"env": env, **k})

    if live("rev-parse", "--show-object-format") != "sha1":
        raise Unfit("no judge reads a repository of another object format than sha1")
    cand.mkdir()
    own("init", "-q", "--template=")
    version = re.match(r"git version (\d+)\.(\d+)", own("version"))
    if not version or tuple(map(int, version.groups())) < (2, 38):
        raise Held("the private merge needs git 2.38 or newer")   # _foretold's merge-tree, said before anything is fetched
    (cand / ".git" / "objects" / "info" / "alternates").write_text(os.path.join(gits[1], "objects") + "\n")
    for s in (head, second):
        if not re.fullmatch("[0-9a-f]{40}", s) or own("cat-file", "-t", s, ok=(0, 1, 128)).stdout.strip() != "commit":
            raise Held("%s names no commit the private merge can read" % _shown(s[:64]))
    base = own("merge-base", head, second, ok=(0, 1)).stdout.strip()
    if not base:
        raise Unfit("%s and %s have no commit in common" % (head[:12], second[:12]))
    if question == "sandbox" and own("rev-list", "--parents", "-n", "1", second).split()[1:] != [base]:
        raise Unfit("the snapshot %s is not one commit on a commit of the branch" % second[:12])
    _fetch_missing(live, [head, second, *_bases(own, head, second)])
    own("checkout", "-q", "--detach", head)
    _install_drivers(live, cand, env, time_left())
    mine, theirs = (_changed(own, base, x) for x in (head, second))

    def same_drivers(paths: Set[bytes]) -> None:
        here, there = _drivers(own, paths), _drivers(live, paths)
        if here != there:
            raise Unfit("the checkout merges with a driver the private one lacks: %s" % _named(
                [p for p in sorted(here) if here[p] != there.get(p)]))

    # before the merge, as git reads it: the merge may change .gitattributes itself
    same_drivers(mine | theirs)
    note = root / "gave-up"
    watch = _watched(own, note)
    named, kept, apart = _foretold(own, second, watch)
    same_drivers(named - mine - theirs)   # a rename can put a file where neither side has a change
    sizes = {p: v for (p, _), v in _attrs(own, mine | theirs | named, "conflict-marker-size").items()}
    left = _open_merge(own, head, second, probe, watch)
    if note.exists():   # its timeout may pass at another try, a text it cannot read does not: a person's, not a wait with no end
        raise Unfit("a merge driver gave up on %s and marked no conflict there" % _quoted(_named(sorted(set(note.read_bytes().split(b"\0")) - {b""})), 300))
    trees = [_tree(own, x) for x in (head, second)]
    new = {p for old in kept & set(apart) for p in apart[old] if p in left}
    # a renamed file's change is in no stage where the other side took its new name, or, as a text in `kept` is two unlike
    # ones, where git wrote one blob as the branch's at its new name and as SECOND's at the other
    lost = sorted(kept - set(apart) - set(left) | {b for a, b in (apart[old] for old in kept & set(apart))
                                                   if left.get(a, {}).get(2, ("", a))[1] == left.get(b, {}).get(3, ("", b))[1]})
    if lost:
        raise Unfit("git kept one side's text of %s and shows the other's nowhere" % _quoted(_named(lost), 300))
    whole = kept | {p for p in new if not {2, 3} <= set(left[p])}   # with both, git merged two files that met there
    sides = _sides(own, trees, left)
    markers = {p: _widths(cand / os.fsdecode(p) if _file(os.fsencode(cand), p) else None, int(sizes[p]) if re.fullmatch("0*[1-9][0-9]*", sizes.get(p, "")) else 7,
                          sides[p])
               for p in left}
    inv = _inventory(own, live, cand, left, time_left)
    lost = sorted(set(trees[0]) & set(trees[1]) - set(inv))   # git's own slip, on a file whose name a folder takes
    if lost:
        raise Unfit("git drops %s, which both sides hold" % _quoted(_named(lost), 300))
    _hooks_outside(live, top, gits)
    why, turns = sized(str(cand), second, head, [os.fsdecode(p) for p in sorted(theirs if question == "sandbox" else left)],
                       caps, question)
    if why:
        raise TooLarge(why)
    # a second name for one file would let the turn write past the wall: the copy shares no inode with anything
    shutil.copytree(cand, root / "editor", symlinks=True, copy_function=lambda a, b: time_left() and shutil.copy2(a, b))
    for d in ("editor-temp", "check-temp"):
        (root / d).mkdir()
    return Merge(root, cand, root / "editor", root / "check", root / "editor-temp", root / "check-temp", head, second,
                 question, inv, markers, whole, turns, trusted, env, [])


@contextlib.contextmanager
def private_merge(repo: str, head: str, second: str, scratch: str, *, question: str = "merge",
                  probe: Optional[Dict[bytes, Stages]] = None, caps: Sequence = (CLAUDE_CAP,), away: Sequence[str] = (),
                  timeout: float = 600) -> Iterator[Merge]:
    """The merge of SECOND into HEAD (both whole ids: a ref may move) opened in a private copy of REPO, the live
    checkout, under SCRATCH, and copied for the editor. PROBE, a `merge` question's: the conflicts the live checkout met
    (stages(run, "-u")), which must come out the same here; a snapshot may merge with none. AWAY: folders the copies
    must lie clear of (the logins), beside REPO's own. Unfit or TooLarge holds for a person; any other Held is the host's,
    TIMEOUT seconds run out among them (sized's own git reads are bounded one by one, the clock read after them).
    The folders go at the end, unless `kept` says otherwise; what will not go is named on stderr."""
    root = merge = None
    try:
        try:
            ends = time.time() + timeout

            def time_left() -> float:
                left = ends - time.time()
                if left <= 0:
                    raise Held("the private merge was not prepared within %d s" % timeout)
                return left

            def live(*a: str, **k: object) -> str:
                return git(top, *a, argv=LIVE_GIT, timeout=time_left(), env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), **k)

            top = repo
            top = os.path.realpath(live("rev-parse", "--show-toplevel"))
            gits = [os.path.realpath(live("rev-parse", "--path-format=absolute", x)) for x in ("--git-dir", "--git-common-dir")]
            real = os.path.realpath(scratch)
            _outside(real, [top, *gits, os.path.expanduser("~/.claude"), "/dev/shm", *away,
                            *filter(None, [os.environ.get("CLAUDE_CONFIG_DIR")])])
            if question not in QUESTIONS or question == "merge" and not probe:
                raise Held("a remedy names its question, and a merge's the conflicts it is for")
            root = Path(tempfile.mkdtemp(prefix="remedy-merge.", dir=real))
            merge = _prepare(root, live, top, gits, head, second, question, probe, caps, time_left)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            raise Held("the private merge could not be prepared: %s" % (str(e)[:300] or type(e).__name__)) from e
        yield merge
    finally:
        if root and not (merge and merge.kept):
            _drop_editor(root)


# --- the import (remedy-wall S3) -------------------------------------------------------------------------------------
# What a turn left is read once, by descriptors under a root opened before it started, and its bytes alone come back:
# every name, mode and index entry is the launcher's own, and no git ever runs in the editor's folder again.

ANSWER_MAX = 64 << 10   # bytes of the turn's answer
EDIT_MAX = 16 << 20     # bytes of one file the turn changed, and what the whole folder may grow by
ACTIONS = ("edited", "ours", "theirs", "delete")
_OPEN = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC   # nonblocking: a FIFO put there holds no launcher
_LEFT = (errno.EACCES, errno.EPERM, errno.ENOENT, errno.ENOTDIR, errno.ELOOP, errno.EINVAL)   # what a turn can leave
Clock = Callable[[], float]                         # the seconds left; raises Held once the time is up
Changes = Dict[bytes, Tuple[str, Optional[bytes]]]  # path -> its new raw blob id and bytes, None past EDIT_MAX
Plan = Dict[bytes, Optional[Tuple[str, str, Optional[bytes]]]]   # path -> _settled's (mode, blob id, the turn's own bytes)


class Editor(NamedTuple):
    """The editor's folder, pinned before its turn starts."""
    fd: int                 # its root; Python hands it to no child
    answer: str             # the name, at the folder's top, the turn writes its answer under; not there yet
    ids: Tuple[bytes, ...]  # the inventory's paths: an answer's id is a place in here, from 0
    size: int               # bytes of its files before the turn


class Imported(NamedTuple):
    """The candidate's index and work files with the turn's result in them."""
    tree: str                       # its write-tree
    changed: Dict[bytes, str]       # each path resolved or repaired -> its action


def _quoted(text: object, most: int = 160) -> str:
    """TEXT, a name or words of the turn's, on one line a record can hold: what is no printable character is escaped."""
    said = text.decode("utf-8", "backslashreplace") if isinstance(text, bytes) else str(text)
    said = "".join(c if c.isprintable() else c.encode("unicode_escape", "backslashreplace").decode() for c in said)
    return said if len(said) <= most else said[:most] + "…"


def _clock(what: str, timeout: float, *, now: Optional[Callable[[], float]] = None, over: type = Held) -> Clock:
    clock = now or time.time
    ends = clock() + timeout

    def tick() -> float:
        left = ends - clock()
        if left <= 0:
            raise over("%s took more than %d s" % (what, timeout))
        return left
    return tick


def _unread(why: str, e: OSError) -> Held:
    """WHY with E's own words: Unfit for what a turn can leave behind, a plain Held for this host's failure."""
    return (Unfit if e.errno in _LEFT else Held)("%s (%s)" % (why, e.strerror))


@contextlib.contextmanager
def _told(what: str) -> Iterator[None]:
    """Whatever fails here but an Unfit is this host's: one plain Held, on one printable line."""
    try:
        yield
    except Unfit:
        raise
    except (Held, OSError, ValueError, subprocess.SubprocessError) as x:
        raise Held(("" if isinstance(x, Held) else what + ": ") + _quoted(x, 300)) from x


def _regular(at: int, name: bytes, path: bytes, most: float, tick: Clock,
             over: str = "") -> Tuple[Tuple[str, str], int, Optional[bytes]]:
    """((mode, raw blob id), size, bytes) of the regular file NAME in the folder AT; no bytes for one past EDIT_MAX. Unfit
    where it is anything else, has a second name, is larger than MOST (OVER says so) or moved while it was read."""
    def seen(st: os.stat_result) -> Tuple[int, ...]:
        return st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size, st.st_mtime_ns, st.st_ctime_ns
    st = os.stat(name, dir_fd=at, follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode):
        raise Unfit("%s is no regular file" % _quoted(path))
    if st.st_nlink != 1:
        raise Disturbed("%s has a second name" % _quoted(path))
    if st.st_size > most:
        raise Unfit(over or "%s is too large (%d bytes)" % (_quoted(path), st.st_size))
    fd = os.open(name, _OPEN, dir_fd=at)
    try:
        same, read, digest = seen(os.fstat(fd)) == seen(st), 0, hashlib.sha1(b"blob %d\0" % st.st_size)
        kept: Optional[List[bytes]] = [] if st.st_size <= EDIT_MAX else None
        while same and read <= st.st_size:
            tick()
            data = os.read(fd, 1 << 20)
            if not data:
                break
            read += len(data)
            digest.update(data)
            if kept is not None:
                kept.append(data)
        if not same or read != st.st_size or seen(os.fstat(fd)) != seen(st):
            raise Disturbed("%s changed while it was read" % _quoted(path))
    finally:
        os.close(fd)
    return (FILES[bool(st.st_mode & 0o100)], digest.hexdigest()), read, None if kept is None else b"".join(kept)


@contextlib.contextmanager
def _folder(at: int, name: bytes, path: bytes) -> Iterator[int]:
    try:
        fd = os.open(name, _OPEN | os.O_DIRECTORY, dir_fd=at)
    except OSError as e:
        raise _unread("%s is no folder that opens" % _quoted(path), e) from e
    try:
        yield fd
    finally:
        os.close(fd)


def _walk(root: int, inventory: Dict[bytes, Entry], answer: str, room: float,
          tick: Clock, by: str = " the turn left") -> Tuple[Changes, Set[bytes], int]:
    """(the files whose bytes are not the prepared ones, with their id and bytes; the files gone; the size of all) of the folder
    open at ROOT, its git entry and ANSWER left unread. Unfit where it holds anything but the inventory's own files,
    links and folders at their own modes, or is larger than ROOM; BY says whose a new path is."""
    folders = {b"/".join(p.split(b"/")[:n]) for p, e in inventory.items() if e.work for n in range(1, p.count(b"/") + 1)}
    found: Set[bytes] = set()
    changed: Changes = {}
    size = 0
    fresh: List[bytes] = []   # the first path the merge does not have, a person's, and
    marks: List[bytes] = []   # the first such file with conflict markers, said before it, as the proof says them
    looks = 1000              # new files and folders looked into for them, a MiB each

    def marked(at: int, name: bytes, path: bytes, deep: int = 20) -> Optional[bytes]:
        """The file at or under the new PATH that holds conflict markers, looked for DEEP folders down."""
        nonlocal looks
        looks -= 1
        if looks < 0:
            return None
        with contextlib.suppress(OSError, Unfit):
            if deep and stat.S_ISDIR(os.stat(name, dir_fd=at, follow_symlinks=False).st_mode):
                with _folder(at, name, path) as fd, os.scandir(fd) as inside:
                    for n in (os.fsencode(e.name) for e in inside):
                        tick()
                        hit = marked(fd, n, path + b"/" + n, deep - 1)
                        if hit:
                            return hit
            elif re.search(rb"^(?:<{7,}|>{7,})(?: |\r?$)", _regular(at, name, path, 1 << 20, tick)[2] or b"", re.M):
                return path
        return None

    def into(at: int, prefix: bytes) -> None:
        nonlocal size
        with os.scandir(at) as names:
            for name in (os.fsencode(e.name) for e in names):
                tick()
                path = prefix + name
                if not prefix and name in (b".git", os.fsencode(answer)):
                    continue
                work = inventory[path].work if path in inventory else None
                found.add(path)
                try:
                    if path in folders:
                        with _folder(at, name, path) as fd:
                            into(fd, path + b"/")
                    elif work is None:
                        fresh.append(path)
                        hit = None if marks else marked(at, name, path)
                        marks.extend([hit] if hit else [])
                    elif work[0] == "040000":   # a submodule's, empty here
                        with _folder(at, name, path) as fd, os.scandir(fd) as inside:
                            if next(inside, None):
                                raise Unfit("the submodule %s holds files" % _quoted(path))
                    elif work[0] == "120000":
                        link = os.readlink(name, dir_fd=at)
                        if hashlib.sha1(b"blob %d\0" % len(link) + link).hexdigest() != work[1]:
                            raise Unfit("the link %s changed" % _quoted(path))
                    else:
                        now, read, data = _regular(at, name, path, room - size, tick, "the folder grew by more than %d bytes" % EDIT_MAX)
                        size += read
                        if now[0] != work[0]:
                            raise Unfit("the mode of %s changed" % _quoted(path))
                        if now != work:
                            changed[path] = (now[1], data)
                except OSError as e:
                    raise _unread("%s does not read" % _quoted(path), e) from e

    with _folder(root, b".", b"the folder") as top:   # a listing of its own: ROOT's offset is shared with every copy of it
        into(top, b"")
    if fresh:
        raise Unfit(("conflict markers in %s, a new path" % _quoted(marks[0]) if marks else "%s is a new path" % _quoted(fresh[0])) + by)
    lost = sorted(folders - found) or sorted(p for p, e in inventory.items() if e.work and e.work[0] not in FILES and p not in found)
    if lost:
        raise Unfit("%s is gone" % _quoted(lost[0]))
    return changed, {p for p, e in inventory.items() if e.work and p not in found}, size


@contextlib.contextmanager
def open_editor(m: Merge, *, timeout: float = 300) -> Iterator[Editor]:
    """M's editor pinned before its turn starts, proved to be what the inventory says: what the import could never take
    back (two names one disk folds, a file git put beside a folder of its name) is Unfit before the turn is paid."""
    for p, e in m.inventory.items():
        # git parks a file under `<name>~<side>` where the other side has a folder: keeping it means a rename
        was = re.match(rb"(.+)~(?:HEAD|%s)(?:_\d+)?$" % m.second.encode(), p, re.S)
        if was and 0 not in e.stages and any(q.startswith(was.group(1) + b"/") for q in m.inventory):
            raise Unfit("a file and a folder both named %s are a person's" % _quoted(was.group(1)))
    left = [n for n, p in enumerate(sorted(m.inventory)) if 0 not in m.inventory[p].stages]
    if len(json.dumps({"completion": "resolved", "resolutions": [{"id": n, "action": "edited"} for n in left]})) > ANSWER_MAX:
        raise Unfit("%d conflicts are more than one answer of %d bytes can name" % (len(left), ANSWER_MAX))
    answer = "resolution-%s.json" % os.urandom(8).hex()   # a path of the merge so named would read as gone below
    with _told("the editor's folder does not open"):
        fd = os.open(m.editor, _OPEN | os.O_DIRECTORY)
    try:
        # before the turn no word of it: what does not read is this host's, and a stray path the disk's
        with _told("the editor's folder does not read"):
            try:
                changed, gone, size = _walk(fd, m.inventory, answer, float("inf"), _clock("reading the editor's folder", timeout), "")
            except Unfit as x:
                raise (Held(str(x)) if isinstance(x, Disturbed) or isinstance(x.__cause__, OSError) else x) from x.__cause__
        if changed or gone:
            raise Unfit("this disk does not hold the merge's files as git does: %s" % _quoted(min([*changed, *gone])))
        yield Editor(fd, answer, tuple(sorted(m.inventory)), size)
    finally:
        os.close(fd)


def _folded(name: bytes) -> str:
    """NAME as a disk that ignores case, and the characters HFS+ ignores, would take it."""
    return re.sub("[\u200c-\u200f\u202a-\u202e\u206a-\u206f\ufeff]", "", _shown(name)).casefold()


def _answer(e: Editor, tick: Clock) -> Dict[bytes, str]:
    """The turn's word on each path: a JSON object, `completion` "resolved" and `resolutions` a list of {"id", "action"}."""
    def once(pairs: List[Tuple[str, object]]) -> Dict[str, object]:
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("a key given twice")
        return dict(pairs)
    out: Dict[bytes, str] = {}
    try:
        said = json.loads((_regular(e.fd, e.answer.encode(), b"the answer", ANSWER_MAX, tick)[2] or b"").decode(),
                          object_pairs_hook=once)
        if not isinstance(said, dict) or said.get("completion") != "resolved":
            word = said.get("completion") if isinstance(said, dict) else None
            raise Unfit("the turn did not say it resolved the merge: %s" % _quoted(word if isinstance(word, str) else json.dumps(said), 300))
        rows = said.get("resolutions")
        if set(said) != {"completion", "resolutions"} or not isinstance(rows, list):
            raise Unfit("the turn's answer is not of its form: %s" % _quoted(json.dumps(said)))
        for row in rows:
            # `type`, not isinstance: true is an int
            if not isinstance(row, dict) or set(row) != {"id", "action"} or type(row["id"]) is not int \
                    or not 0 <= row["id"] < len(e.ids) or row["action"] not in ACTIONS:
                raise Unfit("the turn's answer names no path and action: %s" % _quoted(json.dumps(row)))
            path = e.ids[row["id"]]
            if path in out:
                raise Unfit("the turn's answer names %s twice" % _quoted(path))
            out[path] = row["action"]
    except FileNotFoundError as x:
        raise Unfit("the turn left no answer") from x
    except OSError as x:
        raise _unread("the turn's answer does not read", x) from x
    except (ValueError, RecursionError) as x:
        raise Unfit("the turn's answer is no JSON object of its own form: %s" % _quoted(x)) from x
    return out


def _binary(data: bytes) -> bool:
    """As git judges it, by the first bytes alone: past them it merges the text."""
    return b"\0" in data[:8000]


def _edited_mode(p: bytes, stages_: Stages) -> str:
    """The mode of a file the turn wrote at P: the index's, or a conflict's sides merged as git merges modes."""
    if 0 in stages_:
        return stages_[0][0]
    base, sides = stages_.get(1, ("",))[0], [stages_[n][0] for n in (2, 3) if n in stages_]
    moved = [mode for mode in sides if mode != base] or sides
    if len(set(moved)) != 1:
        raise Unfit("the sides of %s disagree on its mode: that takes a side, not an edit" % _quoted(p))
    return moved[0]


def _settled(m: Merge, p: bytes, action: str, now: Optional[Tuple[str, Optional[bytes]]],
             gone: bool) -> Optional[Tuple[str, str, Optional[bytes]]]:
    """(mode, blob id, the turn's own bytes) ACTION gives P, None for a deletion. NOW: its new id and bytes where they
    changed. Unfit where the file does not bear the action out."""
    s, work = m.inventory[p].stages, m.inventory[p].work
    told = "the turn answered %s for %s" % (action, _quoted(p))
    side = {"ours": 2, "theirs": 3}.get(action)
    control = _folded(p.rsplit(b"/", 1)[-1]) in (".gitattributes", ".gitmodules")
    if 0 in s and (s[0][0] not in FILES or side):
        raise Unfit("%s: it is no file in conflict" % told)
    if side:
        if side not in s:
            raise Unfit("%s: that side has no such file" % told)
        if gone or now and now[0] != s[side][1]:
            raise Unfit("%s: the file is neither that side's nor as it was" % told)
        return (*s[side], None)
    if control and (action == "edited" or 0 in s or 2 in s and 3 in s):
        raise Unfit("%s: what steers git takes a side" % told)
    if action == "delete":
        if now:
            raise Unfit("%s: the file was edited" % told)
        return None
    if gone or not now:
        raise Unfit("%s: the file is %s" % (told, "gone" if gone else "as it was"))
    if now[1] is None:
        raise Unfit("%s: it is past %d bytes" % (told, EDIT_MAX))
    if 0 in s and work != s[0]:
        raise Unfit("%s: git converts it between its index and the folder" % told)
    # every stage: of a conflict with one binary side git leaves the other's text in the folder, and no marker
    were = [_blob(m.git, oid) for _, oid in s.values()]
    if any(map(_binary, (now[1], *were))) or b"\0" in now[1] and not any(b"\0" in x for x in were):
        raise Unfit("%s: a binary file takes a side" % told)
    if p in m.whole:
        raise Unfit("%s: git merges no text of it and left one side alone there, so it takes a side" % told)
    return (_edited_mode(p, s), *now)


def import_edits(m: Merge, e: Editor, *, timeout: float = 300) -> Imported:
    """What the ended turn left in E, staged in M's candidate: one read of the folder, every conflict resolved as the answer
    says and the file bears out, every other change named there too. Unfit where the turn's result is not that; a plain
    Held is this host's failure; either may leave the candidate half staged, so M is spent. A turn whose end nobody saw is
    never handed here. Nothing reads the editor afterwards."""
    tick = _clock("taking the turn's work back", timeout)
    git_ = m.git
    m = m._replace(git=lambda *a, **k: git_(*a, **{"timeout": tick(), **k}))   # each call by the time left
    with _told("the turn's work could not be taken back"):
        said = _answer(e, tick)
        changed, gone, _ = _walk(e.fd, m.inventory, e.answer, e.size + EDIT_MAX, tick)
        left = {p for p, x in m.inventory.items() if 0 not in x.stages}
        silent = sorted((left | set(changed) | gone) - set(said))
        if silent:
            raise Unfit("the turn's answer leaves out %s, %s" % (
                _quoted(silent[0]), "in conflict" if silent[0] in left else "gone" if silent[0] in gone else "edited"))
        plan = {p: _settled(m, p, a, changed.get(p), p in gone) for p, a in sorted(said.items())}
        return _stage(m, said, plan, left, tick)


def _converted(m: Merge, plan: Plan, paths: Set[bytes]) -> Set[bytes]:
    """Those of PATHS that git does not carry between the candidate's index, PLAN in it, and a folder as the bytes they
    are, under the attributes the merge ends with: read back from the work files, written out anew (`eol=crlf` adds a CR
    there alone), or CRLF an edit brought into a `text=auto` file, where git's own add takes it out."""
    off = _changed(m.git) & paths
    auto = _attrs(m.git, {p for p, to in plan.items() if to and b"\r\n" in (to[2] or b"")}, "text", "crlf")
    for p in {p for p, _ in auto}:
        was = m.inventory[p].stages.get(0) or m.inventory[p].stages.get(2)   # git's add asks this one whether it held any
        if "auto" == (auto[p, "crlf"] if auto[p, "text"] == "unspecified" else auto[p, "text"]) and not (
                was and b"\r\n" in _blob(m.git, was[1])) and plan[p][1] != m.git(   # one lone CR, and it leaves the file alone
                    "hash-object", "--stdin", "--path=%s" % os.fsdecode(p), data=plan[p][2], strip=False).strip():
            off.add(p)
    files = {p: s[0] for p, s in stages(m.git).items() if p in paths and s[0][0] in FILES}
    with tempfile.TemporaryDirectory(prefix="written.", dir=m.root) as out:
        m.git("checkout-index", "-q", "-z", "--stdin", "--prefix=%s/" % out, data=b"".join(p + b"\0" for p in sorted(files)), strip=False)
        return off | {p for p, entry in files.items() if _work(os.path.join(os.fsencode(out), p)) != entry}


def _stage(m: Merge, said: Dict[bytes, str], plan: Plan, left: Set[bytes], tick: Clock) -> Imported:
    """PLAN in the candidate's index and work files, both read back: git is given ids, modes and names of the launcher's own."""
    want, rows, top = {p: x.stages for p, x in m.inventory.items()}, [], os.fsencode(m.candidate)
    for p, to in plan.items():
        tick()
        rows.append(b"0 %s\t%s\0" % (b"0" * 40, p))   # every stage of it out first
        del want[p]
        file = m.candidate / os.fsdecode(p)
        if to:
            mode, oid, data = to
            if data is None:
                data = _blob(m.git, oid)
            else:
                m.git("hash-object", "-w", "--no-filters", "--stdin", data=data, strip=False)
            want[p] = {0: (mode, oid)}
            rows.append(b"%s %s 0\t%s\0" % (mode.encode(), oid.encode(), p))
        # a fresh file each time; the folders above it are the candidate's, which only the launcher writes
        mine = _file(top, p)   # None: nothing of P's own is there, a side may have made its folder a file or a link
        if mine:
            file.unlink()
        if to:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            file.chmod(0o755 if mode == FILES[1] else 0o644)
        elif mine:
            with contextlib.suppress(OSError):   # as git leaves no empty folder; the first one in use ends it
                os.removedirs(file.parent)
    m.git("update-index", "-z", "--index-info", data=b"".join(rows), strip=False)
    tree = m.git("write-tree")
    # an index of that tree alone knows no file's times, so each is read again under the attributes the merge ends with
    m.git("read-tree", tree)
    m.git("update-index", "-q", "--refresh", ok=(0, 1))
    off = _converted(m, plan, left | set(plan) | _changed(m.git, "--cached", "HEAD"))
    if off:
        raise Unfit("git converts %s between its index and the folder" % _quoted(min(off)))
    odd = [p for p in plan if _file(top, p) != want.get(p, {}).get(0)]
    if odd or stages(m.git) != want:
        raise Held("the candidate does not hold the turn's result as it was staged (%s)" % _quoted(min(odd, default=b"its index")))
    tick()
    return Imported(tree, said)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="remedy.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("judge")
    j.add_argument("repo")
    j.add_argument("--main", required=True)
    j.add_argument("--branch-tip", required=True)
    j.add_argument("--merge", required=True)
    j.add_argument("--scratch", default="")
    j.add_argument("--question", choices=sorted(QUESTIONS), default="merge")
    a = ap.parse_args(argv)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signalled)
    scratch = Path(a.scratch or tempfile.mkdtemp(prefix="remedy."))
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        try:
            out = judge(a.repo, a.main, a.branch_tip, a.merge, scratch, question=a.question)
        except (Held, OSError, ValueError, subprocess.SubprocessError, vendorbox.Refused) as h:
            # a signal's Held, or a box that would not start: the host's, never the merge's word
            out = {"verdict": "unsure", "why": (str(h) or type(h).__name__)[:200], "no_result": True}
    finally:
        if not a.scratch:
            vendorbox._rmtree(str(scratch))
    print(json.dumps(out, indent=2))
    return 0 if out["verdict"] == "pass" else 5 if out.get("no_result") else 3


# --- one headless editor (remedy-wall S4; connected to merge_run in S7) -----------------------------------------------
NOT_STARTED = "remedy-not-started.%s"
TRIAL_MAX, STOP_MAX, OUTPUT_MAX = 60, 2, 1 << 20
EDITOR_TOOLS = "Read,Glob,Grep,Edit,Write"
# Isolated Python, supplied by the launcher, never a script or import from the editor. Only this supervisor gets
# the ready endpoint; close_fds closes it in the CLI. A caught TERM lets it reap its child during group shutdown.
# The CLI gives up on a silent stdin after 3 s, so it starts at the go byte, once its supervisor is identified: one byte
# of the stdin it then inherits, which is no word of the prompt.
# Its start and the CLI's block no signal (_editor_stops): a blocked mask passes through exec, and TERM would do nothing.
_EDITOR_SUPERVISOR = """\
import os, signal, subprocess, sys
fd = int(sys.argv[1])
os.set_inheritable(fd, False)
if not os.read(0, 1):
    sys.exit(1)
signal.signal(signal.SIGTERM, lambda *a: None)
try:
    p = subprocess.Popen(sys.argv[2:], close_fds=True)
except OSError as ex:
    print(ex, file=sys.stderr, flush=True)
    os.close(fd)
    sys.exit(127)
os.write(fd, b'R')
os.close(fd)
code = p.wait()
sys.exit(code if code >= 0 else 128 - code)
"""


class EditorWait(Held):
    """A proved pre-prompt refusal. Only this launcher-minted instance authorizes an unspent wait, never a file."""
    def __init__(self, common_dir: Path, session: str, why: str) -> None:
        super().__init__(_quoted(why, 300))
        self.cause, self.path, self.identity = str(self), None, None
        try:
            folder = Path(common_dir) / "claude"
            folder.mkdir(exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=".remedy-refusal.", dir=folder)
            try:
                with os.fdopen(fd, "w") as f:
                    f.write(self.cause)
                    self.identity = os.fstat(f.fileno()).st_ino
                self.path = folder / (NOT_STARTED % session)
                os.replace(name, self.path)
            finally:
                with contextlib.suppress(OSError):
                    os.unlink(name)
        except OSError:
            self.path = None   # the in-memory cause survives a full or unwritable receipt directory

    def consume(self) -> Optional[str]:
        cause, self.cause = self.cause, None
        if self.path:
            with contextlib.suppress(OSError):
                if self.path.lstat().st_ino == self.identity:
                    self.path.unlink()
        return cause


class EditorStopped(Unfit):
    """The outer run requested a stop, including a stop observed after the CLI exited."""


class _Silent(Held):
    """ps ran out of its time: no answer, and no stop of the launcher's own."""


_STOPS: dict = {"wait": False, "noted": [], "old": {}}   # whether the turn holds its stops now, those that came, whose they are


@contextlib.contextmanager
def _editor_stops() -> Iterator[None]:
    """For one turn, the launcher's own INT, TERM and HUP handlers behind one that only notes a stop once _editor_run says
    wait, just before its first start: a stop during the preparation, whose wall probe may take 30 s, raises at once. The
    turn takes a noted one at _editor_due, or it is delivered here at the end, so no stop raises between a spawn and its
    pid's record, inside Popen's wait lock, or on the way into a shutdown. A mask cannot do it: the child inherits it,
    another thread takes the signal all the same, and a handler can raise inside the masking call. A signal with no
    Python handler ends the launcher as before."""
    if threading.current_thread() is not threading.main_thread():
        yield   # no handler runs here
        return
    old = {n: signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

    def through(signum: int, frame: object) -> None:
        if _STOPS["wait"]:
            _STOPS["noted"].append(signum)
        else:
            old[signum](signum, frame)
    _STOPS.update(wait=False, noted=[], old=old)
    try:
        for n, handler in old.items():
            if callable(handler):
                signal.signal(n, through)
        yield
    finally:   # a stop that raises among these leaves `through` in place, which hands on to the same handler
        _STOPS["wait"] = False
        for n, handler in old.items():
            if callable(handler) and signal.getsignal(n) is through:   # one that replaced itself keeps its word
                signal.signal(n, handler)
        for n in _STOPS["noted"][:1]:   # one stop is enough; a raise here is the caller's
            signal.raise_signal(n)


def _editor_due() -> None:
    """Hand a stop that came to the launcher's own handler, where a raise is safe. Those that follow go on waiting."""
    noted, _STOPS["noted"] = _STOPS["noted"], []
    for n in noted[:1]:
        _STOPS["old"][n](n, None)


def _editor_poll(p: subprocess.Popen) -> Optional[int]:
    return p.poll()


def _editor_start(p: subprocess.Popen, tick: Clock) -> str:
    """When P began, by ps and in the form run-vendor's proc_start and dispatch-rc compare (UTC, C): asked up to three times while it runs, as a loaded Mac's ps now and then says nothing."""
    for _ in range(3):
        said = " ".join(_editor_ps(["-o", "lstart=", "-p", str(p.pid)], min(2, tick())).decode("ascii", "replace").split())
        if said or _editor_poll(p) is not None:
            return said
    return ""


def _editor_ended(p: subprocess.Popen) -> bool:
    """An independent group check after reaping the leader; zombies have no running code or writable handles."""
    if _editor_poll(p) is None:
        return False
    try:
        os.killpg(p.pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:  # cq: silent-handler macOS refuses a group of zombies alone; ps below tells it from a live one
        pass
    try:
        rows = [line.split() for line in _editor_ps(["-axo", "pgid=,stat="], 1).splitlines()]
        return bool(rows) and all(len(s) == 2 for s in rows) and not any(
            int(g) == p.pid and not state.startswith(b"Z") for g, state in rows)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _editor_stop(p: subprocess.Popen) -> bool:
    """TERM, KILL and reap are bounded even when a normal exit left a child holding a pipe. Never Box.stop()."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if _editor_ended(p):
            return True
        with contextlib.suppress(OSError):
            os.killpg(p.pid, sig)
        until = time.monotonic() + STOP_MAX
        while time.monotonic() < until:
            if _editor_ended(p):
                return True
            time.sleep(.05)
    return _editor_ended(p)


def _drop_editor(path: Path) -> None:
    try:
        vendorbox._rmtree(path)
    except (OSError, RecursionError):  # cq: silent-handler the remainder is reported below without replacing the outcome
        pass   # a deep tree must not replace a turn's outcome with its cleanup's failure
    if os.path.lexists(path):
        print("remedy: the private folder did not go: %s" % path, file=sys.stderr)


def _editor_exchange(p: subprocess.Popen, ready: Optional[int], prompt: bytes, tick: Clock,
                     stopped: Callable[[], bool], handoff: Callable[[], None], said: Dict[str, bytearray],
                     who: str = "the editor") -> None:
    """Bounded pipes, including output size. The prompt remains withheld until the supervisor's private ready byte.
    SAID takes what P wrote, by `out` and `err`, a failed exchange's too; WHO names P in a refusal."""
    sent = 0
    with selectors.DefaultSelector() as watch:
        for f, key in ((p.stdout, "out"), (p.stderr, "err"), (ready, "ready")):
            if f is not None:
                os.set_blocking(f if isinstance(f, int) else f.fileno(), False)
                watch.register(f, selectors.EVENT_READ, key)
        while watch.get_map() or _editor_poll(p) is None:
            left = tick()
            if stopped():
                raise EditorStopped("the remedy was stopped")
            events = watch.select(min(.05, left))
            if not events and _editor_poll(p) is not None and not watch.select(0):   # its last words came before its end
                break   # stop any surviving pipe holder without waiting out the turn's whole deadline
            for key, _ in sorted(events, key=lambda x: x[0].data == "ready"):   # a refused start's words before its end
                if key.data == "in":
                    if not sent:
                        handoff()   # an ambiguous partial write spends the attempt, exactly once
                    gone = False
                    try:
                        sent += os.write(p.stdin.fileno(), prompt[sent:sent + 65536])
                    except BrokenPipeError:   # its last words and its exit code, read on for, say why
                        gone = True
                    if gone or sent == len(prompt):
                        watch.unregister(p.stdin)
                        p.stdin.close()
                    continue
                data = os.read(key.fd, 65536)
                if not data:
                    watch.unregister(key.fileobj)
                if key.data == "ready":
                    if data != b"R" or _editor_poll(p) is not None:
                        raise Held("the walled supervisor ended before prompt handoff")
                    watch.unregister(key.fileobj)
                    os.set_blocking(p.stdin.fileno(), False)
                    watch.register(p.stdin, selectors.EVENT_WRITE, "in")
                else:
                    said[key.data].extend(data)
                    if len(said[key.data]) > OUTPUT_MAX:
                        raise Unfit("%s's output exceeded its bound" % who)
    if sent < len(prompt) and not p.returncode:
        raise Unfit("the editor ended before it had read its prompt")


def _editor_ps(args: List[str], timeout: float) -> bytes:
    """Inspection cannot hide an unbounded communicate/wait after its timeout, including a ps stuck in the kernel."""
    p, said = None, {"out": bytearray(), "err": bytearray()}
    try:
        p = subprocess.Popen(["/bin/ps", *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=dict(os.environ, TZ="UTC", LC_ALL="C"))
        _editor_exchange(p, None, b"", _clock("process inspection", timeout, now=time.monotonic, over=_Silent), lambda: False,
                         lambda: None, said)
        return bytes(said["out"]) if p.returncode == 0 else b""
    except (_Silent, Unfit, OSError):   # never a plain Held, which is how a stop of the launcher's arrives
        return b""
    finally:
        if p is not None:
            with contextlib.suppress(OSError):
                if _editor_poll(p) is None:
                    p.kill()
            until = time.monotonic() + .1
            while _editor_poll(p) is None and time.monotonic() < until:
                time.sleep(.01)
            p.stdout.close()
            p.stderr.close()


def _editor_admit(m: Merge, e: Editor, login: object, said: Dict[str, bytearray]) -> None:
    if m.kept:
        raise Unfit("an abandoned editor is never reopened")
    pinned, path = os.fstat(e.fd), m.editor.lstat()
    if (pinned.st_dev, pinned.st_ino) != (path.st_dev, path.st_ino):
        raise Unfit("the pinned editor moved before launch")
    if any(any(part.lower() == b".claude" for part in path.split(b"/")) for path in m.markers):
        raise Unfit("a conflict under .claude holds before an unattended acceptEdits turn")
    if login is not DEFAULT_LOGIN and not (login and os.path.isabs(str(login))):   # an empty one would read as the default's
        raise Held("no explicit Claude login pick")
    login_path = os.path.realpath(os.path.expanduser("~/.claude") if login is DEFAULT_LOGIN else str(login))
    if login is not DEFAULT_LOGIN and not os.path.isdir(login_path):
        raise Held("the picked login's folder is not here")
    if _under(login_path, str(m.root)) or _under(str(m.root), login_path):
        raise Held("the editor and its read-only login overlap")
    why = wall_why()
    if why:
        said["err"].extend(why.encode("utf-8", "replace"))   # the cause stays one text; the receipt has the words
        raise Held("no writes wall here for the editor")


def _editor_closed(m: Merge) -> List[str]:
    """The deny rules that keep the turn's reads out of the login's home, where the checkouts, transcripts, logins and vaults
    are. A turn with no settings and no hooks has none of the denials a dispatched run is given, and the wall stops writes
    alone. The private folders lie outside the home, as a temp root does."""
    homes = sorted({os.path.abspath(os.path.expanduser("~")), os.path.realpath(os.path.expanduser("~"))})
    if any(_under(os.path.realpath(m.root), os.path.realpath(h)) for h in homes):
        raise Unfit("the private merge lies in the login's home, which the editor may not read")
    if any(h == "/" or re.search(r"[^\w/. @+-]", h) for h in homes):
        raise Unfit("the login's home has a name no deny rule can spell")
    return ["Read(/%s/**)" % h for h in homes]


def _whole_path(m: Merge, path: str) -> str:
    """PATH without a relative folder or one of M's own."""
    return os.pathsep.join(x for x in path.split(os.pathsep) if os.path.isabs(x) and not _under(os.path.realpath(x), str(m.root)))


def _editor_env(b: vendorbox.Box, m: Merge, login: object, launcher: Optional[str]) -> Dict[str, str]:
    base = session_lineage.launch_env(common, os.environ, launcher=launcher)
    env = {k: v for k, v in base.items() if k in ("HOME", "PATH", "USER", "LOGNAME", "LANG", "LC_ALL",
                                               "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "SESSIONPIPE_LAUNCHED_BY")}
    env["PATH"] = _whole_path(m, env.get("PATH", os.defpath))
    return login_env(b.environ(env, drop=CHILD_DROP, worktree=m.editor,
                    add=dict(CLAUDE_CODE_TMPDIR=b.temp, CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1",
                             CLAUDE_HOOK_NO_PUSH="1", CLAUDE_HOOK_NO_SHEEP="1", DISABLE_AUTOUPDATER="1",
                             npm_config_cache=os.path.join(b.temp, "npm"), **caches(b))), login)


def _editor_argv(m: Merge, env: dict, session: str, model: str, effort: str) -> List[str]:
    cli = shutil.which(os.environ.get("REMEDY_CLAUDE") or "claude", path=env["PATH"])
    if not cli or any(_under(f(cli), str(m.root)) for f in (os.path.realpath, os.path.abspath)):
        raise Held("no trusted Claude executable on the launch PATH")
    settings = json.dumps({"disableAllHooks": True, "remoteControlAtStartup": False, "verbose": False,   # else every message, past OUTPUT_MAX
                           "permissions": {"denyInsteadOfPrompting": True, "blockReadsOutsideWorkingDirectories": True}})
    # by the name it was found under: a version manager's shim picks its tool by it. No allow rule: one for Read would
    # approve reads anywhere, and acceptEdits needs none in the working folder
    return [os.path.abspath(cli), "-p", "--model", model, "--effort", effort, "--session-id", session,
            "--output-format", "json", "--no-session-persistence", "--permission-mode", "acceptEdits",
            "--tools", EDITOR_TOOLS, "--disallowedTools", ",".join(["Bash", "Agent", "Task", "AskUserQuestion", *_editor_closed(m)]),
            "--setting-sources", "", "--settings", settings, "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            *(["--add-dir", str(m.root / "inputs")] if (m.root / "inputs").is_dir() else [])]


def _editor_close(p: Optional[subprocess.Popen], *fds: Optional[int]) -> None:
    for fd in fds:
        if fd is not None:
            os.close(fd)
    for f in (p.stdin, p.stdout, p.stderr) if p is not None else ():
        if f is not None:
            f.close()


def _editor_words(prompt: str) -> bytes:
    try:
        return prompt.encode()
    except UnicodeEncodeError as ex:   # the merge's own names, the same at every try: no wait
        raise Unfit("the editor's prompt holds a name that is no UTF-8") from ex


def _editor_answer(out: bytearray) -> object:
    """The CLI's one JSON answer, {} where none reads. A CLI that is verbose all the same (_editor_argv turns it off) prints
    a list of every message instead: its last result is the answer."""
    j: object = {}
    with contextlib.suppress(ValueError, RecursionError):
        j = json.loads(out)
    if isinstance(j, list):
        return next((x for x in reversed(j) if isinstance(x, dict) and x.get("type") == "result"), {})
    return j


def _editor_bill(j: object, said: Dict[str, bytearray], why: str, model: str) -> dict:
    """What the turn cost and which models served it, and WHY's own words behind it: never a reply's, which may quote the
    files it read."""
    j = j if isinstance(j, dict) else {}
    told, more = (j.get("result"), j.get("errors")) if j.get("is_error") else (None, None)
    told = told or "; ".join(map(str, more if isinstance(more, list) else [])) or said["err"].decode("utf-8", "replace")
    cost, models = j.get("total_cost_usd"), getattr(common, "served_models", lambda *a: [])(j, model)
    return dict(detail=_quoted(str(told).strip()[-300:], 4000)[-300:] if why else "",   # cut after quoting: the end says why
                cost_usd=cost if type(cost) in (int, float) and 0 <= cost < float("inf") else None,
                model_served=[_quoted(x, 100) for x in models[:8]])


def editor_turn(m: Merge, e: Editor, prompt: str, **kw: object) -> dict:
    """_editor_run with the launcher's stop signals held from its first start, and taken only where a raise is safe."""
    with _editor_stops():
        return _editor_run(m, e, prompt, **kw)


def _editor_run(m: Merge, e: Editor, prompt: str, *, session: str, common_dir: Path, login: object, timeout: float,
                launcher: Optional[str] = None, model: str = "sonnet", effort: str = "high",
                on_run: Callable[[float], None], on_receipt: Callable[[dict], None], stopped: Callable[[], bool]) -> dict:
    """One helper-only turn; S7 supplies the outer ledger callbacks and the pinned common Git directory. Returns
    bounded accounting only on successful, proved exit; import_edits remains the launcher's separate next operation.
    No missing login implies default. An unknown end keeps the box and Merge roots and never authorizes a wait."""
    if str(uuid.UUID(session)) != session:
        raise Held("the editor requires a fresh session UUID")
    tick, at = _clock("the editor turn", timeout, now=time.monotonic), time.monotonic()
    p = None
    started, ended, why, j = False, True, "", {}
    said = {"out": bytearray(), "err": bytearray()}
    receipt = {"session": session, "attempt": 0, "started": False, "ended": True}

    def handoff() -> None:
        nonlocal started
        started = True
        receipt.update(started=True, attempt=1)
        on_run(time.time())

    def asked() -> bool:
        _editor_due()
        return stopped()

    try:
        words = _editor_words(prompt)
        _editor_admit(m, e, login, said)
        with box(m.editor, m.editor_temp) as b:
            temp = b.temp
            env = _editor_env(b, m, login, launcher)
            argv = _editor_argv(m, env, session, model, effort)
            guard = "editor session " + session
            _STOPS["wait"] = True   # from here on a stop is taken at _editor_due alone
            m.kept.append(guard)   # set before either child starts; a raising signal must not remove live roots
            try:
                for command, trial in ((["/usr/bin/true"], True),
                                       ([os.path.realpath(sys.executable), "-I", "-B", "-c", _EDITOR_SUPERVISOR], False)):
                    ready, writer = (None, None) if trial else os.pipe()
                    p, said = None, {"out": bytearray(), "err": bytearray()}
                    try:
                        tick()
                        _editor_due()
                        p = b.run(command if trial else [*command, str(writer), *argv], env=env, group=True,
                                  stdin=subprocess.DEVNULL if trial else subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, close_fds=True, pass_fds=() if trial else (writer,))
                        ended = False
                        if writer is not None:
                            os.close(writer)
                            writer = None
                        if not trial:
                            receipt["pid_start"] = _editor_start(p, tick)
                            if not receipt["pid_start"]:
                                raise Held("the walled supervisor ended or its identity did not read before prompt handoff")
                            with contextlib.suppress(BrokenPipeError):   # one that ended meanwhile gives no ready byte
                                os.write(p.stdin.fileno(), b"G")
                        _editor_exchange(p, ready, b"" if trial else words,
                                         _clock("the wall's trial", min(TRIAL_MAX, tick()), now=time.monotonic) if trial else tick,
                                         asked, handoff, said)
                    finally:
                        if p is not None:
                            ended = _editor_stop(p)
                        _editor_close(p, ready, writer)
                        if not trial:   # an answer that came before a timeout or a stop was paid for too
                            j = _editor_answer(said["out"])
                    if not ended:
                        raise Unfit("the editor's process group end is unproved")
                    if p.returncode:
                        raise Held("the wall's trial failed") if trial else Unfit("the editor exited %s" % p.returncode)
                if not isinstance(j, dict) or j.get("is_error") or not j:
                    raise Unfit("the editor supplied no successful result")
            finally:
                b.disown()   # Box.stop and automatic recursive cleanup cannot prove an end
                if ended:
                    m.kept.remove(guard)
                    _drop_editor(temp)
    except (Held, OSError, ValueError, subprocess.SubprocessError, vendorbox.Refused) as ex:
        why = str(ex) if isinstance(ex, Held) else "the editor start or pipes failed (%s)" % type(ex).__name__
        if not isinstance(ex, Held) and not said["err"]:
            said["err"].extend(str(ex).encode("utf-8", "replace"))   # the cause stays short; the receipt has the words
        _editor_due()
        if stopped() or isinstance(ex, EditorStopped):
            raise EditorStopped("the remedy was stopped") from ex
        if not ended:
            raise Unfit("the editor's end is unknown; private roots retained") from ex
        if started or isinstance(ex, Unfit):
            raise Unfit(why) from ex
        raise EditorWait(common_dir, session, why) from ex
    except BaseException as ex:  # cq: broad-except named for the receipt and raised again: the launcher's stop handler raises its own type
        why = "the turn was cut short: %r" % ex
        raise
    finally:
        _STOPS["wait"] = True   # a stop during the preparation came here with none held: the receipt is written whole
        receipt.update(ended=ended, seconds=round(time.monotonic() - at, 3), error=_quoted(why, 300), **_editor_bill(j, said, why, model))
        if p is not None:
            receipt.update(pid=p.pid, private_root=str(m.root) if not ended else "")
        on_receipt(receipt)
    _editor_due()
    if stopped():
        raise EditorStopped("the remedy was stopped")
    return receipt


# --- the check's copy (remedy-wall S5; connected to merge_run in S7) --------------------------------------------------
# A check runs the merge's own code, so it gets one copy of the candidate with git files of its own, behind a wall of its
# own. Its exit code and the lines it printed come back through pipes; no git and no reader outside that wall enters the copy
# afterwards: after a pass a git behind it compares the copy with the tree.
CHECK_UP = "the check's wall is up"   # said from behind the wall before the program starts: without it, whatever exit is the wall's
CHECK_STOP = 25   # seconds TERM has: `check` itself gives a script that ignores it 20 before it kills it
# all a check is told of the launcher's environment: no login, no token, no git setting, no pass memory, no run's identity
CHECK_ENV = ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "DEVELOPER_DIR", "JAVA_HOME",
             "REGATTA_CONFIG", "REGATTA_HOME", "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS",
             "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
Checker = Callable[[Sequence[str], float], Tuple[int, List[str]]]


class CheckLate(Held):
    """The check's time ran out: this host's, never the merge's word."""


def check_refs(repo: str, head: str, main: str = "main", *, timeout: float = 300) -> Dict[str, str]:
    """The refs `check` reads its line and its scope from (origin's MAIN, and the checkout's own where that
    has no AGENTS.md; and `main`'s, the name it asks for), at the ids the live checkout REPO holds now, every file of them and
    of their forks from HEAD in its store: the copy has no remote to ask. Before the editor starts."""
    tick = _clock("reading the check's base", timeout)

    def live(*a: str, **k: object) -> str:
        return git(repo, *a, argv=LIVE_GIT, timeout=tick(), env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), **k)
    out: Dict[str, str] = {}
    for name in sorted({"main", main}):
        for ref in ("refs/remotes/origin/" + name, "refs/heads/" + name):
            sha = live("rev-parse", "-q", "--verify", ref + "^{commit}", ok=(0, 1)).stdout.strip()
            if sha:
                out[ref] = sha
                # `check` reads the second only where the first holds no AGENTS.md: a stale one's files are not asked for
                if live("rev-parse", "-q", "--verify", ref + ":AGENTS.md", ok=(0, 1)).stdout.strip():
                    break
    if out:
        _fetch_missing(live, sorted({x for sha in out.values() for x in (sha, *_bases(live, head, sha))}))
    return out


def _session_groups(p: subprocess.Popen) -> Optional[Set[int]]:
    """The process groups that still run in P's session, or None where ps gave no answer. P's own group is not enough:
    `check` puts each script in a group of its own."""
    rows = [r.split() for r in _editor_ps(["-axo", "pid=,pgid=,stat="], 5).splitlines()]
    if not rows or any(len(r) != 3 for r in rows):
        return None
    left: Set[int] = set()
    for pid, group, state in rows:
        with contextlib.suppress(OSError):   # it ended since
            if not state.startswith(b"Z") and os.getsid(int(pid)) == p.pid:
                left.add(int(group))
    return left


def _check_stop(p: subprocess.Popen) -> bool:
    """P's whole session ended, seen by ps: TERM to the wrapper, which stops its own script, then KILL to every group left."""
    until = time.monotonic() + CHECK_STOP
    if _editor_poll(p) is None:
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGTERM)
        while _editor_poll(p) is None and time.monotonic() < until:
            time.sleep(.05)
    until = time.monotonic() + CHECK_STOP
    while time.monotonic() < until:
        if _editor_poll(p) is None:   # its own group is known without ps, and is still P's while P is not reaped
            with contextlib.suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)
        left = _session_groups(p)
        if left is not None and not left and _editor_poll(p) is not None:
            return True
        for group in left or ():
            with contextlib.suppress(OSError):
                os.killpg(group, signal.SIGKILL)
        time.sleep(.05)
    return False


def _check_env(b: vendorbox.Box, m: Merge, given: Dict[str, str]) -> Dict[str, str]:
    env = {k: v for k, v in given.items() if k in CHECK_ENV}
    env["PATH"] = _whole_path(m, env.get("PATH", os.defpath))
    # the wrapper's log root is in the box, and it neither reads nor keeps a pass
    return b.environ(env, worktree=m.check, add=dict(CHECK_LOGS=os.path.join(b.temp, "logs"), CHECK_PASS_TTL="0",
                                                     npm_config_cache=os.path.join(b.temp, "npm"), **caches(b)))


def _check_run(m: Merge, b: vendorbox.Box, env: Dict[str, str], argv: Sequence[str], seconds: float,
               stopped: Callable[[], bool]) -> Tuple[int, List[str]]:
    """ARGV in M's check copy: its exit code and what it printed, once its session is seen to have ended. CheckLate past
    SECONDS; Held where the wall never started it; Unfit where the end is unproved, which keeps the folders, or where it
    printed past the bound."""
    said, guard, late = {"out": bytearray(), "err": bytearray()}, "the check's copy", None
    tick = _clock("the launcher's check", seconds, now=time.monotonic, over=CheckLate)

    def asked() -> bool:
        _editor_due()
        return stopped()

    p, ended = None, True
    _STOPS["wait"] = True   # a stop is taken at _editor_due alone, as the editor's
    m.kept.append(guard)
    try:
        _editor_due()
        p = b.run(["/bin/sh", "-c", 'echo "$0" && exec "$@"', CHECK_UP, *argv], env=env, group=True, stdin=subprocess.DEVNULL,
                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)
        ended = False
        _editor_exchange(p, None, b"", tick, asked, lambda: None, said, "the launcher's check")
    except CheckLate as ex:
        late = ex
    finally:
        if p is not None:
            ended = _check_stop(p)
        _editor_close(p)
        if ended:
            m.kept.remove(guard)
    if not ended:
        raise Unfit("the end of the launcher's check is unproved; its private folder is kept") from late
    if late:
        raise late
    out, err = ([_quoted(x, 300) for x in said[k].decode("utf-8", "replace").splitlines() if x.strip()] for k in ("out", "err"))
    if out[:1] != [CHECK_UP]:
        raise Held("the writes wall did not start it (exit %d: %s)" % (p.returncode, (out + err or ["no word"])[-1]))
    out = out[1:]
    done = any(x.startswith("DONE ") for x in out)
    return p.returncode, out if done else out + err[-1:]


@contextlib.contextmanager
def check_copy(m: Merge, exe: str, refs: Dict[str, str], *, timeout: float,
               stopped: Callable[[], bool] = lambda: False, env: Optional[Dict[str, str]] = None) -> Iterator[Checker]:
    """M's one check copy, made of the candidate as it stands, with REFS (check_refs) its only refs. Yields RUN(selection,
    seconds): EXE, the installed `check`, on the copy with that selection; CHECK_ENV picks what it is told from ENV,
    the launcher's own by default. A plain Held, or an OSError, is this host's: no wall, no room, no such program, a compare
    that failed. The copy goes with M's folder, unless an end was never seen."""
    tick, copy = _clock("the check's copy", timeout), functools.partial(git, m.check, env=m.env)
    if m.kept or os.path.lexists(m.check):
        raise Unfit("a candidate is checked once, in a copy nobody has entered")
    why = wall_why()
    if why:
        raise Held("no writes wall here for the check (%s)" % _quoted(why))
    if not os.path.isabs(exe) or not os.access(exe, os.X_OK) or _under(os.path.realpath(exe), str(m.root)):
        raise Held("no installed check to run (%s)" % _quoted(exe))
    tree = m.git("write-tree", timeout=tick())
    shutil.copytree(m.candidate, m.check, symlinks=True, copy_function=lambda a, z: tick() and shutil.copy2(a, z))
    for ref, sha in refs.items():
        copy("update-ref", ref, sha, timeout=tick())
    with box(m.check, m.check_temp) as b:
        try:
            told, runs = _check_env(b, m, dict(os.environ) if env is None else env), itertools.count(1)

            def started(argv: Sequence[str], seconds: float, **more: str) -> Tuple[int, List[str]]:
                with _editor_stops():
                    return _check_run(m, b, dict(told, **more), argv, seconds, stopped)

            def run(sel: Sequence[str], seconds: float) -> Tuple[int, List[str]]:
                left = _clock("the launcher's check", seconds, now=time.monotonic, over=CheckLate)
                rc, lines = started([exe, str(m.check), *sel, "--out", os.path.join(b.temp, "check-%d" % next(runs))], left())
                if rc in (0, 3):
                    if not any(x.startswith("DONE ") for x in lines):
                        raise Unfit("the launcher's check ended with no verdict of its own")
                    # its pass is the tree's only where the copy still is that tree, for the next selection too: a git of the
                    # box's own looks, and its answer is its exit code. A submodule moved or edited is a change too, one with
                    # new files alone is not (git's default, so the worktree's road reads it the same)
                    code, words = started([*GIT, "-C", str(m.check), "diff", "--quiet", "--no-ext-diff", "--no-textconv",
                                           "--ignore-submodules=untracked", tree], left(),
                                          **{k: v for k, v in m.env.items() if k.startswith("GIT_")})
                    if code == 1:
                        raise Unfit("the launcher's check changed the staged merge")
                    if code:
                        raise Held("the check's copy did not read back (exit %d: %s)" % (code, (words or ["no word"])[-1]))
                return rc, lines
            if started(["/usr/bin/true"], min(TRIAL_MAX, tick()))[0]:
                raise Held("the wall's trial failed")   # known before the check runs
            yield run
        finally:
            b.disown()   # its own cleanup asks for no proof of an end; private_merge's does


# --- the installation (remedy-wall S6) -------------------------------------------------------------------------------
# run-vendor's install_merge moves the live checkout; what its git would run or turn there is asked here, as it stands then.

INSTALL_S = 600   # seconds one git of the installation may take: a large tree's checkout, never cut short for a deadline


def live_git(repo: str) -> Callable[..., str]:
    """git() on REPO's own settings and hooks, its objects as they are: a replace ref would write other bytes than were judged."""
    return functools.partial(git, repo, argv=LIVE_GIT, timeout=INSTALL_S,
                             env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C"))


def live_takes(m: Merge, live: Callable[..., str], commit: str) -> None:
    """Unfit where the checkout of LIVE (live_git) would run content of its own as git's, or would not hold a file COMMIT
    changes as the bytes that were judged. private_merge asked it of the merge before the turn, on the settings of then;
    COMMIT may change more paths, a .gitattributes too. Its git writes them in an empty folder first, through an index of its
    own: no reading of the attributes says what `core.autocrlf` or a line of `info/attributes` does to a file as surely. An untracked
    `.gitattributes` of the checkout is not in that folder: what it converts goes in as any checkout there would write it."""
    top = os.path.realpath(live("rev-parse", "--show-toplevel"))
    _hooks_outside(live, top, [os.path.realpath(live("rev-parse", "--path-format=absolute", x)) for x in ("--git-dir", "--git-common-dir")])
    changed, rows = _changed(live, m.head, commit), {}
    for row in live("ls-tree", "-r", "-z", "--full-tree", commit, strip=False, errors="surrogateescape").split("\0")[:-1]:
        meta, _, name = row.partition("\t")
        if os.fsencode(name) in changed or name.rsplit("/", 1)[-1] == ".gitattributes":
            rows[os.fsencode(name)] = (meta.split(), os.fsencode(row) + b"\0")
    files = {p for p in changed & set(rows) if rows[p][0][0] != "160000"}
    at = Path(tempfile.mkdtemp(prefix="rehearsal.", dir=m.root))
    (at / "tree").mkdir()
    there = functools.partial(live, "-c", "core.hooksPath=" + os.devnull, "-c", "diff.autoRefreshIndex=true", "--work-tree=%s" % (at / "tree"),
                              env=dict(live.keywords["env"], GIT_INDEX_FILE=str(at / "index")))
    there("update-index", "-z", "--index-info", strip=False, data=b"".join(row for _, row in rows.values()))
    active = _filters(live)
    said = [_attrs(run, files, "filter") for run in (live, there)]   # by its attributes now, and by the ones COMMIT brings
    for p in sorted(files):
        if active & {s[p, "filter"] for s in said}:
            raise Unfit("a filter of the checkout runs on %s" % _shown(p))
    there("checkout-index", "-q", "-z", "--stdin", strip=False, data=b"".join(p + b"\0" for p in sorted(files)))
    turned = _changed(there) | {p for p in files if _file(os.fsencode(at / "tree"), p) != (rows[p][0][0], rows[p][0][2])}
    if turned & files:
        raise Unfit("git converts %s between the checkout's index and its folder" % _named(sorted(turned & files)))


if __name__ == "__main__":
    sys.exit(main())

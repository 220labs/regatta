#!/usr/bin/env python3
"""A stale copy of a branch: one whose every change origin's tip already holds (finish-stale-tip (a) and (h), 2026-11-09).

After a `/finish` on one host curates a branch (squashed, reworded, rebased onto main) and force-pushes it, every other
host's worktree of that branch still holds the pre-curation commits: apart from origin's tip, neither an ancestor nor a
descendant. Both roads that meet such a copy, the landing (autofinish-run's origin gate, tip_gate) and dispatch's build
road, used to refuse it for good ("settle by hand", "here has diverged from origin … not running"). The settle is a
reset to origin, and this file is the one test and the one settle both roads use.

The test, held(): history first (unseen()). Every commit the copy has since its merge base with origin must be one
origin's branch held here once (its remote-tracking ref's reflog: the checkpoint push, a fetch); a commit made here and
never pushed is work origin lacks, whatever its content (a later commit that deletes what the branch added nets to
nothing a content test sees). With the branch named (both roads name it), that is the whole test: a copy whose every
commit origin held lies in the history of a value origin's branch held, and the roads that curate a branch prove the
tip they push over is in what they curated (build-review prepare: an ancestry proof and an exact lease, framework
overhead S7, 2026-11-21; /finish's step 11: the same proof in its prose, its exact lease since queue-no-eat S9,
2026-11-23; `pr restack` rebases the head it read), so whatever replaced that value took the copy's work in. A bare
lease (knowledge-commit's rebase of its own checkpoints) or a hand force-push proves nothing: a copy such a push
replaced is reset too, its old tip on the backup. Two guards: REMOTE must be origin's branch as this host holds it
(its tracking ref now), and origin's own change since main must touch a path the copy changed (a branch name made
again on origin, with no prune here between its lives, keeps the old life's reflog).
Later rounds may rewrite the lines the copy changed (stalecopy-history, 2026-11-23: trim-node-usage's fix round was
refused for good on four hosts, each copy an ancestor of the tip origin held before the curation, whose own unpushed
rounds had rewritten those lines, so no content test of the curation could hold them). Until then a content test from
every snapshot origin held stood in for that proof (finish-stale-tip, 2026-11-10 to 11-12), and it refused exactly those
copies; it is gone, and the backup branch keeps every old tip.
Without the branch (the CLI's `judge` with three arguments, a probe), content alone, never commits, with one deadline
(held()'s `timeout`, past which there is no verdict):
for each path the copy changed since its merge base with origin, the copy's file equals origin's, or a three-way merge of the copy's
change onto origin's file (git merge-file, base = the merge base's file) gives origin's file back unchanged. Never
`git patch-id`, which ignores whitespace (AGENTS.md's patch-id trap); never `merge-tree --write-tree`, newer (2.38) than
the oldest runner Mac's git. A copy holding any line origin lacks (an added line, a removed one, a mode, a file origin
deleted or never had) is not stale; a binary that is not byte-equal is not either, and anything that does not read
gives no verdict (5).
An empty commit holds no change. Two allowances, both for what a peer's curation does: a `docs/handoff/` path the base
lacks is held, whatever origin has at that name (the seed or fix-round brief /finish's step 5 drops or replaces; the
backup keeps the copy's text), and two insertions at one spot (a CHANGELOG line beside main's, a line the later work
extended) are held when the copy's lines stand whole at the start or the end of origin's block and hold a letter or a
digit (_at_edge(): lines met anywhere inside origin's block were held by chance), unless main itself added them
(_insertions_held()).

The settle, settle(): a clean worktree on the branch, judged again; then a local backup branch
`<branch>-local-pre-reset` (`-2`, `-3`… when that name holds another commit; reused when it holds this one), never
pushed, then `git reset --keep` to origin's tip. A copy that holds work origin lacks is refused, naming the commits and
paths origin lacks, as today.

CLI (dispatch's build road):
  stalecopy.py judge  WORKTREE TIP REMOTE [BRANCH]   exit 0 held, 3 not held (why on stdout), 5 could not tell;
                                               BRANCH judges by history (both roads), in place of content
  stalecopy.py settle WORKTREE BRANCH REMOTE   exit 0 reset (one line), 3 origin lacks work here, 4 refused here
                                               (dirty, not on the branch, the backup or reset failed), 5 could not tell
  either verb takes a last --main=REF: the main the caller fetched; --main= (empty) says it has none, and no
  insertion beside origin's own lines is held; without it, MAIN_REFS as this host last saw them (history, with
  BRANCH or under settle, reads it only for the fork its path guard diffs origin's tip from)
Never exit 1 for a verdict: python exits 1 on any crash (AGENTS.md's probe trap); callers read every non-zero as no reset.
"""
import collections
import os
import re
import subprocess
import sys
import tempfile
import time

HELD, LACKS, REFUSED, UNSURE = 0, 3, 4, 5
SEED_DIR = "docs/handoff/"   # a branch's seed and fix-round briefs (and their .review): /finish drops them, never main
MARKER = 41   # merge-file's least conflict marker length; a merge whose texts hold a longer run at a line start takes
              # one more than that run (_marker_size(): an RST underline is no reason to give no verdict)
BACKUP_SUFFIX = "-local-pre-reset"
NAMES_SHOWN = 5   # commits and paths a refusal names before "and N more"


def _git(where, *args, timeout=120, text=True, raw=False):
    """(rc, out, err); never a prompt, never a hang. Paths are literal (GIT_LITERAL_PATHSPECS: a name like `:x` is no
    pathspec magic), output decoded with surrogateescape (a name that is no UTF-8 round-trips as an argument), and `raw`
    keeps stdout unstripped: a -z list's first path may begin with a space."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LITERAL_PATHSPECS="1")
    try:
        r = subprocess.run(["git", "-C", where, *args], capture_output=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return 124, "" if text else b"", "no answer in %d s" % timeout
    except OSError as e:
        return 127, "" if text else b"", str(e)
    err = r.stderr.decode("utf-8", "replace").strip()
    if not text:
        return r.returncode, r.stdout, err
    out = r.stdout.decode("utf-8", "surrogateescape")
    return r.returncode, (out if raw else out.strip()), err


MOVE_WAIT_S = 600   # the CLI's reset (dispatch's build road): waited on as long as main's, never killed
STILL_MOVING = "git is still moving the tree after %d s and finishes on its own (never killed mid-move)"


def tree_move(where, *args, wait=MOVE_WAIT_S):
    """(rc, out, err) of a git call that writes the tree (a fast-forward, a reset): waited on up to `wait`, never
    killed. A killed checkout leaves index.lock and half a tree (the landing review's probe), so past `wait` git goes
    on in its own session and the answer is 124 with STILL_MOVING: a later start meets git's own lock until it ends."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")   # no GIT_LITERAL_PATHSPECS: a merge's hooks see globs as globs
    try:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p = subprocess.Popen(["git", "-C", where, *args], stdout=out, stderr=err, stdin=subprocess.DEVNULL,
                                 env=env, start_new_session=True)
            try:
                p.wait(timeout=max(1, wait))
            except subprocess.TimeoutExpired:
                return 124, "", STILL_MOVING % max(1, wait)
            out.seek(0)
            err.seek(0)
            return (p.returncode, out.read().decode("utf-8", "surrogateescape").strip(),
                    err.read().decode("utf-8", "replace").strip())
    except OSError as e:
        return 127, "", str(e)


def _ancestor(where, a, b, timeout):
    """True / False / None (a missing object exits 1 with an error, which is no verdict)."""
    rc, _, err = _git(where, "merge-base", "--is-ancestor", a, b, timeout=timeout)
    return True if rc == 0 else (False if rc == 1 and not err else None)


def _entries(where, tree, paths, timeout, end=None):
    """{path: (mode, type, sha)} of `paths` in `tree` (absent paths are missing), or None when ls-tree failed."""
    out = {}
    for i in range(0, len(paths), 200):   # a long path list in chunks: an argv has a limit
        rc, raw, _ = _git(where, "ls-tree", "-z", "--full-tree", tree, "--", *paths[i:i + 200], timeout=_rest(end, timeout), raw=True)
        if rc:
            return None
        for rec in raw.split("\0"):
            if not rec:
                continue
            meta, _, path = rec.partition("\t")
            parts = meta.split()
            if len(parts) == 3:
                out[path] = tuple(parts)
    return out


def _blob(where, sha, timeout):
    rc, raw, _ = _git(where, "cat-file", "blob", sha, timeout=timeout, text=False)
    return None if rc else raw


class _Late(Exception):
    """held()'s or settle()'s one deadline passed: no verdict (the caller's refusal, never a guess)."""


class _Unread(Exception):
    """A read the judgement needs did not answer: no verdict (held() returns None with the text), never "nothing"."""


def _rest(end, timeout):
    """Seconds the next call may take: `timeout`, or what is left before the deadline `end`; _Late past it."""
    if end is None:
        return timeout
    left = end - time.monotonic()
    if left < 1:
        raise _Late()
    return min(timeout, left)


def _path_held(where, path, b, l, o, timeout, scratch, end=None, main_added=None):
    """Whether origin's entry `o` holds the change base `b` → copy `l` made to `path`; None when it does not read.
    `end`: held()'s deadline, asked before every call here, so one slow path never runs past it (_Late)."""
    if l is None and b is None:
        return None    # a path the copy changed that no tree lists: a lookup that missed, never "equal"
    if b is None and path.startswith(SEED_DIR):
        return True    # a seed or fix-round brief the copy added: /finish's step 5 drops it, and origin's brief at that
                       # name (a same-day fix round's) replaces it; the backup keeps the copy's text
    if l == o:
        return True
    if l is None or o is None:
        return False   # the copy deleted what origin keeps, or has a file origin lacks
    if l[1] != "blob" or o[1] != "blob" or (b is not None and b[1] != "blob"):
        return False   # a submodule or a type change that is not equal: never merged here
    if l[0] != o[0] and (b is None or l[0] != b[0]):
        return False   # the copy set a mode origin lacks (an exec bit, a symlink), on a file it changed or added
    if l[2] == o[2] or (b is not None and l[2] == b[2]):
        return True    # the content is origin's, or the copy changed only the mode, which origin holds (above)
    texts = [_blob(where, o[2], _rest(end, timeout)),
             _blob(where, b[2], _rest(end, timeout)) if b is not None else b"",
             _blob(where, l[2], _rest(end, timeout))]
    if any(x is None for x in texts):
        return None
    size = _marker_size(texts)   # longer than any run of <, |, = or > a text holds, so no text line reads as a marker
    files = []
    for name, data in zip(("ours", "base", "theirs"), texts):
        p = os.path.join(scratch, name)
        with open(p, "wb") as f:
            f.write(data)
        files.append(p)
    try:
        r = subprocess.run(["git", "merge-file", "-p", "-q", *files], capture_output=True,
                           timeout=_rest(end, timeout), cwd=scratch)
        if r.returncode >= 128 and r.returncode != 255:
            return None    # git itself failed (a cwd gone, a usage error): no verdict; 255 is merge-file's own error
        if r.returncode > 0 and r.returncode < 128:
            # a conflict: two insertions at one spot conflict too (main's CHANGELOG line beside the branch's, a line
            # the later work extended). Read again with the base shown
            r = subprocess.run(["git", "merge-file", "-p", "-q", "--diff3", "--marker-size=%d" % size, *files],
                               capture_output=True, timeout=_rest(end, timeout), cwd=scratch)
            return _insertions_held(r.stdout, texts[0], size, main_added) if 0 < r.returncode < 128 else None
    except (subprocess.TimeoutExpired, OSError):
        return None
    # 0: a clean merge; >0 conflicts; <0 (255 here) an error, a binary among them
    return r.returncode == 0 and r.stdout == texts[0]


def _marker_size(texts):
    """One more than the longest run of <, |, = or > that starts a line of `texts`, and at least MARKER."""
    n = 0
    for x in texts:
        for ln in x.split(b"\n"):
            c = ln[:1]
            if c in (b"<", b"|", b"=", b">"):
                n = max(n, len(ln) - len(ln.lstrip(c)))
    return max(MARKER, n + 1)


def _at_edge(small, big):
    """Whether `small` stands whole at the start or the end of `big`, and holds a letter or a digit when it holds
    anything: a line beside origin's own at one spot (a CHANGELOG line beside main's, a line later work extended)
    sits at its block's edge. Lines met in order anywhere inside origin's block were held by chance (a blank line
    and a `}` inside origin's new function, a call origin put under an `if`), and a reset over them drops work (the
    landing's review, 2026-11-12)."""
    n = len(small)
    if not n:
        return True
    if not any(re.search(rb"[A-Za-z0-9]", x) for x in small):
        return False
    return big[:n] == small or big[-n:] == small


def _insertions_held(merged, origin, size=MARKER, main_added=None):
    """Whether a --diff3 merge (ours = origin, theirs = the copy) gives origin's file back once each conflict block
    takes origin's side, and every block is an insertion at one spot on both sides whose copy lines all stand in
    origin's, whole at its block's start or end (`_at_edge`): the copy then holds no line origin lacks. A block that
    changed a base line, or a clean hunk of the copy's that origin lacks, is not held: the content rule, never a guess."""
    lines = merged.split(b"\n")
    mark = [b"<" * size, b"|" * size, b"=" * size, b">" * size]
    state, ours, base, theirs, seen, out = None, [], [], [], False, []
    for ln in lines:
        head = ln[:size]
        if state is None and head == mark[0] and ln[size:size + 1] in (b" ", b""):
            state, ours, base, theirs = "ours", [], [], []
        elif state == "ours" and head == mark[1] and ln[size:size + 1] in (b" ", b""):
            state = "base"
        elif state == "base" and ln.rstrip(b"\r") == mark[2]:   # merge-file ends a marker as the file's lines end
            state = "theirs"
        elif state == "theirs" and head == mark[3] and ln[size:size + 1] in (b" ", b""):
            if not _at_edge(theirs, ours):
                return False
            if theirs and (main_added is None or any(main_added()[x] for x in theirs)):
                return False   # a line main itself added since the merge base: origin's copy may be main's own
            if base:
                return False   # the copy changed a line of the base's: a change, never an insertion beside origin's
            out.extend(ours)
            state, seen = None, True
        elif state is None:
            out.append(ln)
        elif state == "ours":
            ours.append(ln)
        elif state == "base":
            base.append(ln)
        elif state == "theirs":
            theirs.append(ln)
    return seen and state is None and b"\n".join(out) == origin


MAIN_REFS = ("refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main",
             "refs/heads/master")


def _main_fork(where, remote, main, end, timeout):
    """The commit of main origin's tip sits on (merge-base of `remote` and main), or None when no main reads: an
    insertion beside origin's own lines is then never held (_insertions_held). `main` None reads MAIN_REFS; "" is a
    caller's "no main" (its fetch of main failed), read as none, never a fallback to a ref this host last saw."""
    if main == "":
        return None
    for ref in ([main] if main else MAIN_REFS):
        rc, sha, _ = _git(where, "rev-parse", "--verify", "--quiet", ref + "^{commit}", timeout=_rest(end, timeout))
        if not rc and sha:
            rc, mf, _ = _git(where, "merge-base", remote, sha, timeout=_rest(end, timeout))
            return mf if not rc and mf else None
    return None


def _added_by_main(where, base, mf, path, timeout, end):
    """A callable giving the Counter of `path`'s lines main added between `base` and `mf`, or None (no main read)."""
    if mf is None:
        return None
    memo = []
    def added():
        if not memo:
            texts = []
            for c in (base, mf):
                # absent at that commit is an empty file; any other read that fails (a timeout, a tree or a gitlink
                # there) is no verdict: read as empty on main's side, it would hold main's own line (fails open)
                rc, entry, err = _git(where, "ls-tree", c, "--", path, timeout=_rest(end, timeout))
                if rc:
                    raise _Unread("%s at %s does not read: %s" % (shown(path), c[:7], err[-160:] or "exit %d" % rc))
                if not entry:
                    texts.append(b"")
                    continue
                if entry.split()[1:2] != ["blob"]:
                    raise _Unread("%s at %s is no file (%s)" % (shown(path), c[:7], entry.split("\t")[0]))
                rc, raw, err = _git(where, "cat-file", "blob", "%s:%s" % (c, path), timeout=_rest(end, timeout),
                                    text=False)
                if rc:
                    raise _Unread("%s at %s does not read: %s" % (shown(path), c[:7], err[-160:] or "exit %d" % rc))
                texts.append(raw)
            memo.append(collections.Counter(texts[1].split(b"\n")) - collections.Counter(texts[0].split(b"\n")))
        return memo[0]
    return added


def seen_values(where, branch, timeout=120, end=None):
    """(values, why): every value origin's branch had here, newest first — its remote-tracking ref's current value, then
    its reflog (a push and a fetch each write one). [] when this host has no such ref; None with why when the reflog
    will not read."""
    ref = "refs/remotes/origin/" + branch
    rc, cur, _ = _git(where, "rev-parse", "--verify", "--quiet", ref, timeout=_rest(end, timeout))
    if rc or not cur:   # no such ref here: nothing seen (asked by existence, never error text)
        return [], ""
    rc, out, err = _git(where, "reflog", "show", "--format=%H", ref, "--", timeout=_rest(end, timeout))
    if rc:
        return None, "the reflog of %s does not read: %s" % (ref, err[-160:] or "exit %d" % rc)
    return list(dict.fromkeys([cur] + out.split())), ""


def unseen(where, tip, base, branch, timeout=120, end=None, seen=None):
    """(commits, why) of base..tip that no value origin's branch ever had here holds (seen_values(), or `seen` when the
    caller read them), so no peer's /finish ever saw them: made here and never pushed. None with why when the reflog
    will not read. An empty reflog leaves every commit unseen: today's refusal (a later commit that only deletes what
    the branch added nets to nothing a content test can see; only history tells it apart)."""
    if seen is None:
        seen, why = seen_values(where, branch, timeout, end)
        if seen is None:
            return None, why
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(["git", "-C", where, "rev-list", "--stdin", tip, "^" + base], input="".join(
            "^%s\n" % s for s in sorted(seen)), capture_output=True, text=True, timeout=_rest(end, timeout), env=env)
    except (subprocess.TimeoutExpired, OSError) as e:
        return None, "git rev-list failed: %s" % e
    if r.returncode:
        return None, "git rev-list failed: %s" % (r.stderr.strip()[-160:] or "exit %d" % r.returncode)
    return r.stdout.split(), ""


def _changed(where, a, b, end, timeout):
    """(paths, why): the paths a..b changes, whatever a .gitmodules `ignore` or a diff config hides; None with why."""
    rc, raw, err = _git(where, "diff", "--name-only", "--no-renames", "-z", "--ignore-submodules=none", "--no-ext-diff",
                        "--no-textconv", a, b, timeout=_rest(end, timeout), raw=True)
    if rc:
        return None, "git diff %s..%s failed: %s" % (a[:7], b[:7], err[-160:] or "exit %d" % rc)
    return [p for p in raw.split("\0") if p], ""


def held(where, tip, remote, timeout=120, branch=None, main=None):
    """(verdict, why): True when origin's branch took in every change `tip` has (the header's test), False with the
    commits (or, judged by content, the paths) it lacks, None with why it could not tell. A tip that is an ancestor
    of `remote` (a fast-forward) is held. With `branch` (both roads pass it), history alone: held, `why` naming the
    value origin's branch held whose history holds `tip`, when every commit of the copy's is one origin held; a
    commit origin's branch never held here is work origin lacks, whatever its content (unseen()). Without it,
    content alone (the CLI's `judge` with three arguments, for probes). `timeout` is the whole judgement's deadline,
    every git call's within it; past it there is no verdict (None)."""
    end = time.monotonic() + timeout
    try:
        return _held(where, tip, remote, timeout, branch, end, main)
    except _Late:
        return None, "judging it took longer than %d s" % timeout
    except _Unread as e:
        return None, str(e)


def _held(where, tip, remote, timeout, branch, end, main=None):
    if tip == remote:
        return True, ""
    rc, base, err = _git(where, "merge-base", tip, remote, timeout=_rest(end, timeout))
    if rc or not base:
        return None, "no common history between %s and %s (%s)" % (tip[:7], remote[:7], err[-160:] or "exit %d" % rc)
    if base == tip:
        return True, ""   # a fast-forward: origin's tip holds the copy whole, whatever ref it is (the docstring)
    if branch:
        seen, why = seen_values(where, branch, _rest(end, timeout), end)
        if seen is None:
            return None, why
        commits, why = unseen(where, tip, base, branch, _rest(end, timeout), end, seen=seen)
        if commits is None:
            return None, why
        if commits:
            return False, "origin never held commit(s) %s: made here after its last push or fetch" % _some(
                [c[:7] for c in reversed(commits)])
        # the history verdict is about origin's branch as this host holds it: `remote` must be its tracking ref's
        # value now, or a REMOTE typed by hand (origin/main, an older value) reads held and the settle resets onto it
        rc, rfull, _ = _git(where, "rev-parse", "--verify", "--quiet", remote + "^{commit}", timeout=_rest(end, timeout))
        if rc or not rfull or not seen or rfull != seen[0]:
            return None, ("%s is not origin's %s as this host holds it (%s): fetch it, then judge again" % (
                (rfull or remote)[:7], branch, "its tracking ref is at %s" % seen[0][:7] if seen else
                "no refs/remotes/origin/%s here" % branch))
        # every commit here is one origin's branch held, so the tip lies in the history of a value it held, and
        # whatever replaced that value took it in (the header's containment proof). One backstop: a branch name made
        # again on origin from main, with no prune here between its two lives, keeps the old life's reflog; origin's
        # own change then touches none of the paths the copy changed, which no rewrite of the copy does
        mf = _main_fork(where, remote, main, end, timeout)
        mine, why = _changed(where, base, tip, end, timeout)
        if mine is None:
            return None, why
        mine = [p for p in mine if not p.startswith(SEED_DIR)]   # a seed brief: /finish drops it (the header)
        if mine:
            theirs, why = _changed(where, mf or base, remote, end, timeout)
            if theirs is None:
                return None, why
            if not set(mine) & set(theirs):
                return False, ("origin's tip %s changes none of the paths this copy changed (%s): no rewrite of it, "
                               "maybe a branch of that name made again on origin" % (remote[:7], _some(mine)))
        rc, full, _ = _git(where, "rev-parse", "--verify", "--quiet", tip + "^{commit}", timeout=_rest(end, timeout))
        full = full if not rc and full else tip   # a caller's short sha names the commit as the reflog does
        for v in seen:   # the newest value that holds the tip, named; a read that fails only skips the name
            if _ancestor(where, tip, v, _rest(end, timeout)):
                return True, ("origin's branch held %s" % tip[:7] if v == full else
                              "origin's branch held %s, whose history holds %s" % (v[:7], tip[:7]))
        return True, "origin's branch held every commit of %s" % tip[:7]   # a fast-forward, or a name that did not read
    mf = _main_fork(where, remote, main, end, timeout)
    # every change, whatever a .gitmodules `ignore` or a diff config hides (wharf's branches.py DIFF_FLAGS)
    rc, raw, err = _git(where, "diff", "--name-only", "--no-renames", "-z", "--ignore-submodules=none", "--no-ext-diff",
                        "--no-textconv", base, tip, timeout=_rest(end, timeout), raw=True)
    if rc:
        return None, "git diff %s..%s failed: %s" % (base[:7], tip[:7], err[-160:] or "exit %d" % rc)
    paths = [p for p in raw.split("\0") if p]
    if not paths:
        return True, ""
    trees = [_entries(where, x, paths, _rest(end, timeout), end) for x in (base, tip, remote)]
    if any(x is None for x in trees):
        return None, "git ls-tree failed on %s, %s or %s" % (base[:7], tip[:7], remote[:7])
    lacks = []
    with tempfile.TemporaryDirectory(prefix="stalecopy-") as scratch:
        for p in paths:
            v = _path_held(where, p, trees[0].get(p), trees[1].get(p), trees[2].get(p), _rest(end, timeout), scratch,
                              end=end, main_added=_added_by_main(where, base, mf, p, timeout, end))
            if v is None:
                return None, "%s could not be compared with origin's" % shown(p)
            if not v:
                lacks.append(p)
    if not lacks:
        return True, ""
    return False, lacks_text(where, base, tip, lacks, 10)   # outside the deadline: a verdict reached stands (the landing's review)


def shown(name):
    """A path as text a strict UTF-8 log or terminal takes, on one line: a name that is no UTF-8 (surrogate-escaped)
    backslashed, and a control character (a newline in a name splits a refusal, whose last line cold_prompt reads) as
    its backslash-x escape."""
    text = name.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")
    return "".join(c if c.isprintable() else "\\x%02x" % ord(c) for c in text)


def _some(items, n=NAMES_SHOWN):
    items = [shown(x) for x in items]
    return ", ".join(items[:n]) + (" and %d more" % (len(items) - n) if len(items) > n else "")


def lacks_text(where, base, tip, paths, timeout=120):
    """What origin lacks, for a refusal: the paths, then this copy's commits since the fork that touch them (a commit
    named may be one origin holds in part: the paths are the verdict, the commits where to look)."""
    rc, out, _ = _git(where, "log", "--format=%h", "%s..%s" % (base, tip), "--", *paths[:200], timeout=timeout)
    commits = out.split() if not rc else []
    return "origin lacks changes to path(s) %s%s" % (
        _some(paths), ("; commit(s) here touching them: %s" % _some(commits)) if commits else "")


def backup_name(where, branch, head, timeout=120, end=None):
    """(name, exists) of the backup for `head`: `<branch>-local-pre-reset`, else the first `-N` free or already at
    `head`; (None, why) when none of 99 is."""
    stem = branch + BACKUP_SUFFIX
    for n in range(1, 100):
        name = stem if n == 1 else "%s-%d" % (stem, n)
        rc, cur, _ = _git(where, "rev-parse", "--verify", "--quiet", "refs/heads/" + name, timeout=_rest(end, timeout))
        if rc or not cur:
            return name, False
        if cur == head:
            return name, True
    return None, "%s-2 … -99 all hold other commits" % stem


def settle(where, branch, remote, timeout=120, main=None, bounded=True):
    """(code, text, backup): HELD with the line saying the copy was reset and the backup branch holding its old tip
    (None on a fast-forward or a copy at origin already), or LACKS / REFUSED / UNSURE with why not and None (the
    header's CLI codes). Judged here on the tree as it is: clean, on `branch`.
    `bounded` (autofinish-run's tip_gate): the judgement and the backup inside one `timeout` deadline, refused with
    under 5 s left to reset; the reset then waits at least 5 s and its read-back 3 s, past the deadline when it is
    spent. Unbounded (the CLI, dispatch's build road): each read `timeout`, held() its own `timeout`, as before
    finish-stale-tip (c). Either way the reset is never killed (tree_move): past its wait it is REFUSED, git going on."""
    end = time.monotonic() + timeout if bounded else None
    try:
        rc, st, err = _git(where, "--no-optional-locks", "status", "--porcelain", timeout=_rest(end, timeout))
        if rc:
            return REFUSED, "git status failed in %s: %s" % (where, err[-160:] or "exit %d" % rc), None
        dirty = [x for x in st.splitlines() if x.strip()]
        if dirty:
            return REFUSED, "%d uncommitted file(s) in %s keep it from being reset to origin" % (len(dirty), where), None
        rc, cur, _ = _git(where, "symbolic-ref", "--quiet", "--short", "HEAD", timeout=_rest(end, timeout))
        if rc or cur != branch:
            return REFUSED, "%s is not on %s (%s)" % (where, branch, cur or "detached"), None
        rc, head, err = _git(where, "rev-parse", "HEAD", timeout=_rest(end, timeout))
        rc2, rsha, err2 = _git(where, "rev-parse", "--verify", "--quiet", remote + "^{commit}", timeout=_rest(end, timeout))
        if rc or not head or rc2 or not rsha:
            return UNSURE, "could not read HEAD or %s in %s: %s" % (remote, where, (err or err2)[-160:] or "no such commit"), None
        if head == rsha:
            return HELD, "%s is at origin's tip %s already" % (branch, rsha[:7]), None
        verdict, why = held(where, head, rsha, max(0.5, end - time.monotonic()) if end else timeout, branch=branch, main=main)
        if verdict is None:
            return UNSURE, why, None
        if not verdict:
            return LACKS, why, None
        ff = _ancestor(where, head, rsha, _rest(end, timeout)) is True
        rc, again, _ = _git(where, "rev-parse", "HEAD", timeout=_rest(end, timeout))
        if rc or again != head:
            # asked before the backup too, so a commit during the judgement leaves no backup of a tip never reset away
            return UNSURE, "%s moved from %s to %s while it was judged: not reset under it" % (branch, head[:7], (again or "?")[:7]), None
        if end and end - time.monotonic() < 5:
            return UNSURE, "judging it left under 5 s to reset (%d s budget)" % timeout, None
        backup = None
        if not ff:   # a fast-forward drops nothing: no backup owed
            backup, exists = backup_name(where, branch, head, timeout, end=end)
            if backup is None:
                return REFUSED, exists, None
            if not exists:
                rc, _, err = _git(where, "branch", "--no-track", backup, head, timeout=_rest(end, timeout))
                rc2, at, _ = _git(where, "rev-parse", "--verify", "--quiet", "refs/heads/" + backup, timeout=_rest(end, timeout))
                if rc or rc2 or at != head:
                    return REFUSED, "saving backup branch %s at %s failed: %s" % (backup, head[:7], err[-160:] or "exit %d" % rc), None
        rc, again, _ = _git(where, "rev-parse", "HEAD", timeout=_rest(end, timeout))
        if rc or again != head:
            # a commit since the judgement (a live session's turn): it is on no backup, and never reset away
            return UNSURE, "%s moved from %s to %s while it was judged: not reset under it" % (branch, head[:7], (again or "?")[:7]), None
    except _Late:
        return UNSURE, "settling it took longer than %d s" % timeout, None
    rc, _, err = tree_move(where, "reset", "--keep", "-q", rsha,
                           wait=max(5, min(timeout, end - time.monotonic())) if end else max(timeout, MOVE_WAIT_S))
    if rc == 124:   # git goes on: its HEAD read now would race it
        return REFUSED, "resetting %s to origin's %s: %s" % (branch, rsha[:7], err), None
    rc2, now, _ = _git(where, "rev-parse", "HEAD", timeout=max(3, min(timeout, end - time.monotonic())) if end else timeout)
    if rc or rc2 or now != rsha:
        return REFUSED, "resetting %s to origin's %s failed: %s" % (branch, rsha[:7], err[-160:] or "exit %d" % rc), None
    if ff:
        return HELD, "%s fast-forwarded from %s to %s, origin's tip" % (branch, head[:7], rsha[:7]), None
    # `why` names the value origin's branch held whose history holds the old tip (history's verdict, both roads)
    return HELD, ("%s reset from %s to %s, origin's tip, a peer's curated rewrite of what it held (%s); "
                  "the old tip is on the local backup branch %s" % (branch, head[:7], rsha[:7],
                                                                    why or "every change %s had" % head[:7], backup)), backup


def main(argv):
    main_ref = None
    if argv and argv[-1].startswith("--main="):   # the caller's fetched main; "--main=" is "no main" (_main_fork)
        main_ref, argv = argv[-1][len("--main="):], argv[:-1]
    if not (argv[:1] == ["judge"] and len(argv) in (4, 5) or argv[:1] == ["settle"] and len(argv) == 4):
        print(__doc__.split("CLI (dispatch's build road):\n", 1)[1].split("\nNever", 1)[0], file=sys.stderr)
        return 2
    verb, where, a, b = argv[:4]
    if verb == "judge":
        verdict, why = held(where, a, b, branch=argv[4] if len(argv) == 5 else None, main=main_ref)
        if why:
            print(why)
        return HELD if verdict else (UNSURE if verdict is None else LACKS)
    code, text, _ = settle(where, a, b, main=main_ref, bounded=False)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

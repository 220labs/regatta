#!/usr/bin/env python3
"""carried: discard a primary checkout's uncommitted edit that a launch already carries.

The owner answers in a doc on the primary checkout (`/keel --on-main`; the rule that put docs
on main to be answered was retired 2026-09-29, but answers typed there still happen). The agent may not commit there, so the session copies the
doc into its branch, replies under each hunk, and launches. The answers then sit on main AND,
uncommitted, in the primary — and `git merge --ff-only` refuses to overwrite them, so the
primary never fast-forwards: knowledge-commit says "did not fast-forward (dirty or
diverged)" and sync.py "left alone — the tree is dirty" at every start, until someone
discards the copy by hand (docs/handoff/2026-09-29-doc-answers-carry.md).

settle(repo, ref) runs before that fast-forward. It looks only at Markdown files (the docs
the owner answers in) under SIZE_CAP, modified plainly — status ` M` or `M ` (index equal to the
worktree); never `MM`, whose staged text the checkout would lose, and never untracked (bar `--pull`, below),
deleted, renamed or symlinked ones. For each it compares three texts — base = HEAD's,
ours = the file on disk, theirs = `ref`'s — and discards ours only when `ref` carries it
line for line, or when a commit between HEAD and `ref` holds ours byte for byte (`recorded`):
  - every line of ours appears in theirs, in order (theirs = ours plus inserted lines only:
    the replies), and
  - every base line ours removed is removed in theirs too (a deletion the owner made is not
    silently undone by a main that kept the line).
Lines are split on "\n" only, so a changed line ending or final newline is a change.
Anything else is left exactly as it is. `ref` must be a descendant of HEAD (a diverged
primary is not this case), and nothing is done mid-merge or mid-rebase. Each discarded copy is
saved first under <git-dir>/claude/carried-stash/<stamp>/<path>, and the file is re-read just
before the checkout, so an autosave in between keeps it. `whole=True` (sync.py) discards only
when that leaves the tree clean: otherwise the fast-forward would not happen and the answers
would vanish from the open doc for nothing (review, 2026-09-29).

The stash folder was <git-dir>/claude/carried/ until 2026-11-16, a name the carries record
(branches.CARRIED_NAME, written by sync.py and `pickup seed`) holds as a file in the common git
dir: on a primary that had one, `--pull` died "Not a directory" with nothing settled. Nothing
here reads a copy saved under the old folder back; sync.py moves that folder whole, once, to
<stash>/legacy-<stamp>/ (branches.free_carried, 2026-11-24), so the record can be written again.

Untracked files (`--pull` only: never `whole`, so sync.py's own fast-forward is as it was, and never
the plain `<repo> <ref>` form, which has no fast-forward to put them back after):
one `ref` adds (HEAD has none) whose bytes equal `ref`'s regular blob there is saved the same way
and removed, so `merge --ff-only` can write it back; one that differs, that `ref` holds as a link or a
submodule, or that has its x bit where `ref`'s blob has none, is left and still blocks the fast-forward
(carried-stash-collision, 2026-11-16: five memory notes byte-identical to origin/main held a primary
back). `--pull` settles nothing, untracked or modified, while any other dirty path `ref` changes would
still block the fast-forward (review: each blocked pull removed, put back and said "discarded"); and
should the fast-forward fail anyway, or the run raise or be signalled midway (a signal waits for the git
call it meets, then the put-back, then exits), each removed untracked
file is written back, so a pull that changed nothing leaves no untracked file missing.

Why not `git merge-file`: an answer the owner typed and a reply inserted right under it are
adjacent changes, and merge-file reports them as a conflict (tried 2026-09-29). difflib's
alignment of repeated identical lines (blank lines) can differ from git's; the error that
allows is at worst a discarded deletion of a duplicate blank line, with the copy kept.

  carried.py <repo> <ref>     settle, and say what was discarded (silent when nothing was)
  carried.py <repo> --pull    fetch origin, settle against origin/<branch>, pull --ff-only —
                              the primary's pull after a merge (/finish step 11,
                              knowledge-commit); a script run by path, so a session in a
                              worktree may run it where `git -C <primary>` is refused

Stdlib only; never exits non-zero, bar 128+signal when `--pull` is signalled.
"""
import difflib
import hashlib
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

SIZE_CAP = 256 * 1024  # difflib is quadratic at worst, and this runs at every session start
UNTRACKED_CAP = 64 * 1024 * 1024  # an untracked file is compared byte for byte, no difflib (review)
BUSY = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")
STASH_NAME = "carried-stash"  # never "carried": that name is the carries record's file (see above)


def git(repo, *args):
    # --literal-pathspecs: a doc named `why?.md` or `a [draft].md` is that file, not a glob.
    return subprocess.run(["git", "-C", str(repo), "--literal-pathspecs", *args],
                          capture_output=True, timeout=30)


def carries(base, ours, theirs):
    """Whether `theirs` holds every change `ours` made to `base`, line for line."""
    if ours == theirs:
        return True
    if Counter(ours) - Counter(theirs):  # a line of ours main lacks: no alignment can fix it
        return False
    to_theirs = difflib.SequenceMatcher(None, ours, theirs, autojunk=False).get_opcodes()
    if any(tag not in ("equal", "insert") for tag, *_ in to_theirs):
        return False

    def removed(new):
        ops = difflib.SequenceMatcher(None, base, new, autojunk=False).get_opcodes()
        return {i for tag, i1, i2, _, _ in ops if tag in ("delete", "replace") for i in range(i1, i2)}
    return removed(ours) <= removed(theirs)


def status(repo, every_file=False):
    """(xy, path) for every entry, untracked included; a rename's source is not an entry.
    `every_file`: an untracked folder is listed file by file, not as `dir/`."""
    flags = ["--untracked-files=all"] if every_file else []
    tokens = git(repo, "status", "--porcelain=v1", "-z", *flags).stdout.decode("utf-8", "replace").split("\0")
    out, skip = [], False
    for tok in tokens:
        if skip:
            skip = False
            continue
        if len(tok) > 3:
            out.append((tok[:2], tok[3:]))
            skip = "R" in tok[:2] or "C" in tok[:2]
    return out


def tree_entry(repo, rev, path):
    """(mode, type, oid) of `path` in `rev`, or None when `rev` has no entry there. Read with ls-tree, not
    `git show rev:path`: show takes a missing `why?.md` as a pathspec and exits 0 with nothing (review)."""
    r = git(repo, "ls-tree", "-z", rev, "--", path)
    meta, _, name = r.stdout.decode("utf-8", "replace").partition("\t")
    parts = meta.split()
    if r.returncode or name.rstrip("\0") != path or len(parts) != 3:
        return None
    return tuple(parts)


def regular_blob(repo, rev, path):
    """`rev`'s bytes at `path` when it is a plain file there (mode 100644 or 100755), else None."""
    e = tree_entry(repo, rev, path)
    if not e or e[:2] not in (("100644", "blob"), ("100755", "blob")):
        return None
    r = git(repo, "cat-file", "blob", e[2])
    return r.stdout if r.returncode == 0 else None


def sparse(repo):
    return git(repo, "config", "--bool", "core.sparseCheckout").stdout.decode().strip() == "true"


def blob(repo, rev, path):
    # by ls-tree and cat-file, never `git show rev:path`, which reads a missing `why?.md` as empty (review)
    return regular_blob(repo, rev, path)


def names(repo, *args):
    r = git(repo, "diff", "--name-only", "-z", "--no-renames", *args)
    return set(r.stdout.decode("utf-8", "replace").split("\0")) - {""} if r.returncode == 0 else None


def lines(data):
    try:
        return data.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        return None


def recorded(repo, ref, path, ours, base, theirs):
    """Whether a commit between HEAD and `ref` holds `path` exactly as `ours`, and `ref` still keeps
    every change ours made to `base` — the commit that recorded the owner's answers verbatim before
    replies and edits went on top. It covers the branch that also changed lines the owner left alone,
    which `carries` rightly refuses (autofinish-everything, 2026-10-12: the primary sat 27
    commits behind on a copy identical to adf29ab); a later commit that undid one of the owner's
    lines or deletions makes it refuse (code review, 2026-10-13). One `git log --raw`; the blob
    id is hashed here."""
    ops = difflib.SequenceMatcher(None, base, ours, autojunk=False).get_opcodes()
    added = Counter(l for tag, _, _, j1, j2 in ops if tag in ("insert", "replace") for l in ours[j1:j2])
    if added - Counter(theirs):
        return False

    def removed(new):
        o = difflib.SequenceMatcher(None, base, new, autojunk=False).get_opcodes()
        return {i for tag, i1, i2, _, _ in o if tag in ("delete", "replace") for i in range(i1, i2)}
    if not removed(ours) <= removed(theirs):
        return False
    data = "\n".join(ours).encode("utf-8")
    want = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    raw = git(repo, "log", "--format=", "--raw", "--no-abbrev", "--no-renames", f"HEAD..{ref}", "--", path)
    return any(ln.split()[3] == want for ln in raw.stdout.decode("utf-8", "replace").splitlines()
               if ln.startswith(":") and len(ln.split()) > 4)


def settle(repo, ref, whole=False):
    """Discard what `ref` carries; return the discarded paths."""
    return _settle(repo, ref, whole)


def _settle(repo, ref, whole=False, untracked_too=False, removed=None):
    """settle(); `untracked_too` (pull() alone, which puts them back when its fast-forward fails) also
    settles untracked files `ref` adds byte for byte, and settles nothing while another dirty path `ref`
    changes would still block the fast-forward. `removed`, when given, is filled with {path: (bytes, mode)}
    as each untracked file goes, so a caller whose call raises midway still knows what to put back. Never
    untracked files in a sparse checkout: one outside the cone is not written back by the fast-forward
    (review)."""
    removed = {} if removed is None else removed
    repo = Path(repo)
    gitdir = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-dir").stdout.decode().strip())
    if any((gitdir / m).exists() for m in BUSY):
        return []
    if git(repo, "merge-base", "--is-ancestor", "HEAD", ref).returncode:
        return []
    untracked_too = untracked_too and not whole and not sparse(repo)
    entries = status(repo, every_file=untracked_too)
    if whole and any(xy not in (" M", "M ") or not path.endswith(".md") for xy, path in entries):
        return []
    added = changed = set()
    if untracked_too:  # one diff each, so a tree of untracked files costs nothing per file (review)
        added, changed = names(repo, "--diff-filter=A", "HEAD", ref), names(repo, "HEAD", ref)
        if added is None or changed is None:
            return []
    found, untracked = {}, set()
    for xy, path in entries:
        f = repo / path
        if xy == "??" and untracked_too:
            # an untracked copy of what `ref` adds, byte for byte: the fast-forward writes it back
            if path not in added:
                continue
            try:
                st = f.lstat()
                if f.is_symlink() or not f.is_file() or st.st_size > UNTRACKED_CAP:
                    continue
                ours = f.read_bytes()
            except OSError:
                continue
            e = tree_entry(repo, ref, path)
            if e and e[0] == "100644" and st.st_mode & 0o111:  # the fast-forward would drop its x bit (review)
                continue
            if regular_blob(repo, ref, path) == ours:
                found[path] = ours
                untracked.add(path)
            continue
        if xy not in (" M", "M ") or not path.endswith(".md") or f.is_symlink():
            continue
        try:
            ours = f.read_bytes()
        except OSError:
            continue
        base, theirs = blob(repo, "HEAD", path), blob(repo, ref, path)
        if base is None or theirs is None or max(len(ours), len(base), len(theirs)) > SIZE_CAP:
            continue
        b, o, t = lines(base), lines(ours), lines(theirs)
        if None not in (b, o, t) and (carries(b, o, t) or recorded(repo, ref, path, o, b, t)):
            found[path] = ours
        elif whole:  # one doc not carried: the tree cannot end clean, so stop here
            return []
    if whole and len(found) != len(entries):
        return []
    if untracked_too and blocked(repo, changed, found, entries):
        return []  # the fast-forward would still refuse: discarding anything now gains nothing
    # every copy first: one that cannot be kept settles nothing (review: whole mode lost a later doc's answers)
    stash = gitdir / "claude" / STASH_NAME / time.strftime("%Y%m%d-%H%M%S")
    for path, ours in found.items():
        keep = stash / path
        try:
            keep.parent.mkdir(parents=True, exist_ok=True)
            keep.write_bytes(ours)
        except OSError as e:
            print(f"{repo.name}: no copy could be kept of {path} ({e}) — nothing discarded", file=sys.stderr)
            return []
    done = []
    for path, ours in found.items():
        if _pending:  # pull() was signalled: discard nothing more, it will not fast-forward (review)
            break
        try:
            if (repo / path).read_bytes() != ours:  # edited since it was read
                continue
        except OSError:
            continue
        if path in untracked:
            try:
                mode = (repo / path).stat().st_mode & 0o777
                (repo / path).unlink()
            except OSError:
                continue
            done.append(path)
            removed[path] = (ours, mode)
        elif git(repo, "checkout", "HEAD", "--", path).returncode == 0:
            done.append(path)
    return done


def blocked(repo, changed, found, entries):
    """Whether a dirty path outside `found` meets a path `ref` changes: the same path, or one a folder of
    the other (an untracked `notes` where `ref` adds `notes/x.md`). The tracked side is read from git with
    --no-renames, so a staged rename's source counts too (status() keeps only its destination; review)."""
    dirty = names(repo, "HEAD")
    if dirty is None:
        return True
    dirty |= {path.rstrip("/") for xy, path in entries if xy == "??"}
    dirty -= set(found)
    if git(repo, "config", "--bool", "core.ignorecase").stdout.decode().strip() == "true":
        # a Mac's default: an untracked README.MD blocks a ref adding readme.md (review)
        dirty, changed = {p.casefold() for p in dirty}, {c.casefold() for c in changed}
    return any(p == c or c.startswith(p + "/") or p.startswith(c + "/") for p in dirty for c in changed)


def said(repo, ref, done):
    return (f"{Path(repo).name}: discarded the primary's copy of {', '.join(done)} — "
            f"{ref} carries it, line for line, recorded verbatim or byte for byte "
            f"(a copy is kept under .git/claude/{STASH_NAME}/)")


_pending = []


def _signalled(signum, _frame):
    # only noted: raising here would make subprocess.run SIGKILL a git mid-merge (review); pull() exits
    # with it once its git calls and its put-back are done
    _pending.append(signum)


def pull(repo):
    branch = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.decode().strip()
    if not branch:
        print(f"{Path(repo).name}: the primary is not on a branch — not pulled", file=sys.stderr)
        return
    removed, moved, done = {}, False, []
    _pending.clear()
    old = {s: signal.signal(s, _signalled) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        if git(repo, "fetch", "-q", "origin", branch).returncode == 0:
            # one commit for settle and merge alike: a fetch meanwhile cannot move what is judged
            sha = git(repo, "rev-parse", "--verify", "-q", f"origin/{branch}^{{commit}}").stdout.decode().strip()
            if sha and not _pending:  # signalled during the fetch: settle nothing (review)
                try:  # a fault here never costs the fast-forward (as sync.py guards it)
                    done = _settle(repo, sha, untracked_too=True, removed=removed)
                except Exception as e:
                    print(f"carried: {e}", file=sys.stderr)
                if not _pending:  # a signal before the merge: put back and go, no fast-forward started
                    moved = git(repo, "merge", "-q", "--ff-only", sha).returncode == 0
        else:
            moved = git(repo, "merge", "-q", "--ff-only", f"origin/{branch}").returncode == 0
    finally:
        # whatever happened above (a refused fast-forward, a raise, a timeout, a signal), no removed
        # file stays missing: one the fast-forward wrote back exists and is skipped
        back = []
        for path, (ours, mode) in removed.items():
            f = Path(repo) / path
            try:  # one path that cannot be read or written never stops the rest
                if f.exists() or f.is_symlink():
                    continue
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(ours)
                f.chmod(mode)
                back.append(path)
            except OSError:
                pass
        for s, h in old.items():
            signal.signal(s, h)
        if back:
            print(f"{Path(repo).name}: put back the untracked {', '.join(back)}", file=sys.stderr)
    if _pending:
        raise SystemExit(128 + _pending[0])
    done = [p for p in done if p not in back]
    if done:  # said after the fast-forward, naming only what stayed discarded (review)
        print(said(repo, f"origin/{branch}", done))
    if not moved:
        print(f"{Path(repo).name}: merged, but the primary did not fast-forward (dirty or diverged) "
              "— sync.py retries at the next session start", file=sys.stderr)


def main():
    args = sys.argv[1:]
    if len(args) != 2:
        print(__doc__.split("\n\n")[-2].strip(), file=sys.stderr)
        return 0
    repo, ref = args
    if ref == "--pull":
        pull(repo)
        return 0
    done = settle(repo, ref)
    if done:
        print(said(repo, ref, done))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"carried: {e}", file=sys.stderr)
        sys.exit(0)

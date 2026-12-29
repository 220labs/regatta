#!/usr/bin/env python3
"""Which `claude/*` branches are done, and which never launched — read-only, for `sync.py` at
session start, `bin/repos --branches`, `bin/pr` and Aurora's weekly dream.

The gap this fills (the home repo, 2026-09-24): a branch whose content reached `main` through
ANOTHER branch's pull request — carried across when a session merged a sibling's live drift —
keeps its own branch and PR, because GitHub deletes only the merged PR's head and an agent may
never delete a branch. And a branch that never launched at all (a session that ended without
`/finish`) was invisible for five days: `bin/repos` said what was not on origin, never what
was not on `main`. Nothing here decides a deletion by itself: archive() acts on the "launched"
group, and — since docs/record/branch-reaping-2026-10-04.md — on two more, past REAP_AFTER idle:
empty branches (empty(): nothing committed, or a seed with nothing after it; an unstarted seed
after SEED_TTL), and superseded ones, every commit's patch on main — C1 with every added line
there too, C2 (`bin/repos --branches --classify --reap` only) with up to 2 % of its lines gone,
removed by main after it took the patches, so still in main's history. Only when sync.py or that flag calls it
(The owner, 2026-09-26: branches are a last-resort backup and managing them is never the owner's job —
coding-on-workflow D4–D6). An archived branch is moved to `refs/archive/…` with a reason, its
GitHub copy removed, and the archive pruned after ARCHIVE_TTL. No paste reaches the owner any more.

Three groups, and only the first is archived by the hooks — a wrong "launched" costs real
work, so it rests on proof that cannot be wrong:

  launched   (a) every tip of the branch, local and on origin, is an ancestor of origin/main; or
             (b) every path the branch changed since each merge-base — deletions, renames and
                 submodule links included — has the same `ls-tree` entry (mode and blob) on
                 origin/main; a branch with no net change against main passes (b) vacuously.
             A line in `<common git dir>/claude/landed` (LANDED_NAME; S4 moves it to `launched`, both read), written by `bin/pr merge`
             only AFTER (a)/(b) held for that branch, counts while every current tip of the branch
             is still an ancestor of the commit the line names (the branch has not moved since).
  probably   `git cherry` finds a patch-equivalent for every commit (only when the branch has no
  launched   merge commits — cherry skips those), or the whole diff applies to origin/main's tree
             in reverse (never for a diff with a mode change). Both are fooled by whitespace, an
             edit to the second of two identical blocks, or a later edit to the same lines
             (review of 2026-09-24), so this group is a hint to check, never a command.
  not on     everything else, with age, files and PR.
  main

A worktree with uncommitted work vetoes both launched groups (a site repo, 2026-09-25: pickup said
"landed: merged" of a branch whose commits were all on main while its worktree held the real
remaining edit). The proofs above speak for commits, never for a working tree: a worktree with a
modified, staged or untracked file that is not ignored — or whose status git could not read —
puts its branch in "not on main", with the count and the proof its commits had.

Launched is a fact about content; finished is another question (the owner, 2026-09-25: "a proposal
was built and pushed on main but never implemented"). For every launched or probably-launched
branch, evidence() reads the .md files it changed and counts only the open-item markers the
branch itself added (between its fork point and tip) that remain open on origin/main: unstruck
list items under a heading matching open / still manual / not built / deferred / ideas not built
(or `- [id]` items in TODO.md), unticked `- [ ]` checkboxes, and `➤ Answer:` lines with no
`> **Done.**` (or Applied, Superseded, Revised, Checked) reply beneath. The
result rides beside the proof — "open items: docs/x.md (3)" or "no open items found". Open items
are not lost by archiving: they live in files already on main.

A carries record (`.git/…/claude/carries`, written by checkpoint.py when a session took content
from another branch) is a POINTER, never proof: a merge refused on a dirty tree, a resolution
that dropped a file, `merge --abort` and `merge -s ours` all leave the same record (second
review, 2026-09-24). It only annotates a branch outside the launched group: "carried by <branch>
(whole|part), not proved", so a reader knows where to look. When sync.py removes a merged
worktree, its record moves to the common dir's `carried` file first and is read from there.

Bounded on purpose: only branches idle longer than IDLE_AFTER are examined (a young branch is
somebody's live work), a branch held by a worktree whose lock is fresh is skipped, a diff above
MAX_REVERSE_BYTES is not reverse-applied, and the caller may pass a deadline after which the
rest come back unchecked. Stdlib only; every git call has a timeout; any git failure — a
timeout, an argv too long, a bad ref — is "not proved", never "nothing changed".
"""
import calendar
import difflib
from collections import Counter
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
CORE_MISSING = ("regatta core not found — clone the regatta repo, then write the config dir "
                "(the core's install.sh, or the overlay's bootstrap.sh --config)")
try:
    sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "lib"))
    import core_path  # noqa: E402 — the regatta core's hooks/ on the path (C2), or nothing
    core_path.add()
    import common  # noqa: E402 — the GitHub client, shared with checkpoint.py, sync.py and bin/pr
except Exception as exc:  # a broken core as well as a missing one: never exit 1
    # No core (docs/regatta-modules-2026-10-16.md C4). Imported — by sync.py, bin/pr, bin/repos,
    # bin/pickup — the error goes to the importer, which says it its own way (sync.py: one quiet
    # line; a CLI: its traceback, a failure it must not hide). Run as a script: one line, exit 0.
    if __name__ != "__main__":
        raise
    print(f"branches: {CORE_MISSING} ({exc})", file=sys.stderr)
    sys.exit(0)

IDLE_AFTER = 24 * 3600
LOCK_TTL = common.OWNER_TTL  # a lock idle this long has gone
MAX_REVERSE_BYTES = 400_000
GIT_TIMEOUT = 20
LS_TREE_CHUNK = 500  # paths per ls-tree call: tens of thousands in one argv is E2BIG
SESSION_NOTE_MAX = 6  # entries per group in the session-start note; the CLI shows all
CARRIES_NAME = "carries"  # per worktree: `<kind> <sha> <branch>` per line — written by checkpoint.py
LANDED_NAME = "landed"  # per repo (common git dir): `<branch> <sha> via #N <date>` — by bin/pr merge
# Rename S2 (docs/wharf-rename-2026-10-16.md, M5): bin/pr merge writes here from S4; readers take
# this file first, then LANDED_NAME, forever — the old file is never moved (launched_lines()).
LAUNCHED_NAME = "launched"
# per repo (common git dir): `<carrier> <kind> <sha> <branch>` — the carries record of a worktree
# sync.py removed, kept so the pointer outlives the worktree (sync.carries_open, 2026-09-29)
CARRIED_NAME = "carried"
# carried.py's stash folder beside it (its STASH_NAME, the same word; test_carried.sh holds them equal).
# Until 2026-11-16 that stash was a folder named CARRIED_NAME, which free_carried() moves aside.
CARRIED_STASH = "carried-stash"
ARCHIVE_NAME = "archived"  # per repo (common git dir): `<date> <sha> <ref> <reason>[ · pruned <date>]`
ARCHIVE_TTL_DAYS = 7  # the owner, 2026-09-26: "stick around as an archive for a week, then get pruned"
# pickup archive --confirmed; agents are denied it. The person is the core's owner key (the same
# words as before the scrub on the owner's Macs), else "the owner".
WHO = common.OWNER_NAME or "the owner"   # the person the lists and the archive reason name
CONFIRMED = f"Probably launched, confirmed by {WHO}"
WHOLE_KINDS = {"merge", "rebase", "seed"}  # the carry kinds that meant to take a whole branch (seed: pickup seed --beside)
# --ignore-submodules=none: with diff.ignoreSubmodules=all set, a gitlink the branch added
# would vanish from the changed paths and an empty list reads as "no net change" (review).
DIFF_FLAGS = ("--no-ext-diff", "--no-color", "--no-textconv", "--ignore-submodules=none",
              "--src-prefix=a/", "--dst-prefix=b/")
EVIDENCE_MAX_FILES = 12  # .md files read per branch for the finished-or-not check
# Headings under which a list item means "not done yet" — the repo's own vocabulary, widened
# after the fourth review found `## Still to do`, `## Next steps`, `## TODO` unread.
OPEN_HEADING_RE = re.compile(r"open|still (?:manual|to do)|to ?do|next|remaining|pending|follow|later"
                             r"|phase|unresolved|not built|deferred|ideas", re.I)
HEADING_RE = re.compile(r"^#{1,6}\s")
BOLD_HEADING_RE = re.compile(r"^\s*\*\*[^*]+\*\*\s*$")  # `**Open items**` alone on a line
ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
STRUCK_RE = re.compile(r"^(?:~~.*~~\s*$|\[x\]|done\b|✅)", re.I)  # an item that is finished
ANSWER_RE = re.compile(r"➤\s*Answer:")
CODE_SPAN_RE = re.compile(r"`[^`]*`")  # `➤ Answer:` in a code span is prose about the shape
OPTION_RE = re.compile(r"^\*{0,2}([A-Z])\*{0,2}\s*[—–-]\s")  # a bulleted option, `- A — …`
# A D-item line as agents write one (bin/keel's ITEM_RE, bold or list-led): its options follow it.
D_ITEM_RE = re.compile(r"^\s*(?:(?:[-*]|\d+\.)\s+)?\*{0,2}(D\d+)\*{0,2}\s*[—–\-.:]")
ID_ITEM_RE = re.compile(r"^\[((?=[a-z0-9-]*[a-z])(?=[a-z0-9-]{2})[a-z0-9]+(?:-[a-z0-9]+)*)\]\s")
REC_RE = re.compile(r"^\s*(?:(?:[-*]|\d+\.)\s+)?➤\s*Recommended:")


def asks_answer(line):
    return bool(ANSWER_RE.search(CODE_SPAN_RE.sub("", line)))


# The reply that settles an answer (the rules on working with the owner, "How to talk"): `> **Done.** …`,
# or the verbs the digests also use for one — Applied, Superseded, Revised, Checked
# (docs/record/architect-process-2026-10-04.md; memo-lint-fixes, 2026-10-05).
DONE_REPLY_RE = re.compile(r"^\s*>\s*\*\*(?:Done|Applied|Superseded|Revised|Checked)\.\*\*")
# Seeds (`pickup seed`, docs/record/followup-handoff-2026-09-29.md): one home for what a seed commit is;
# bin/pickup imports these (docs/record/branch-reaping-2026-10-04.md E1, R7).
SEED_SUBJECT = "Seed: "
SEEDED_BY_RE = re.compile(r"^Seeded-By: (.+?)\s*$", re.M)  # "<repo>/<session id8> on <host>"
# `pickup seed --beside <branch>` (routed comments S3): the seed bases on that branch's tip, not main, and
# names it — "<branch> <sha>"; the seed is then the commits after <sha>, and the branch carries <branch>
SEEDED_FROM_RE = re.compile(r"^Seeded-From: (\S+) ([0-9a-f]{40})\s*$", re.M)
HANDOFF_DIR = "docs/handoff"
# A seed also carries the handoff as a one-step blueprint, docs/blueprints/<date>-<topic>.md, beside
# its brief (wharf-on-orca S5, B9): a path there is still "nothing a session wrote" in a seed.
BLUEPRINT_DIR = "docs/blueprints"
# Reaping (docs/record/branch-reaping-2026-10-04.md): an empty branch, or one whose work code proves is
# on main, goes after this long untouched — the grace the owner chose on 2026-09-29 (== sync.py's
# UNPUSHED_GRACE) — and a seed nobody started after SEED_TTL (the owner's D1 = B, 2026-10-04).
REAP_AFTER = 7 * 86400
SEED_TTL = 14 * 86400
MOVED_SHARE = 0.98  # C2: share of a branch's added lines found anywhere on main
DOC_SHARE = 0.90  # C5: share of a doc-only branch's added lines found in main's .md files
MAIN_BLOB_MAX = 2_000_000  # main_lines(): text blobs above this are not read
EMPTY_NEVER = "seed never started"  # the one empty reason that waits SEED_TTL, not REAP_AFTER


def git(repo, *args, input=None, timeout=GIT_TIMEOUT, env=None, text=True):
    try:
        return subprocess.run(["git", "-C", str(repo), *args], input=input, capture_output=True,
                              text=text, errors="surrogateescape" if text else None, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "" if text else b"", "timeout")
    except OSError as exc:  # E2BIG, ENOENT…: a failure, not an answer
        return subprocess.CompletedProcess(args, 1, "" if text else b"", str(exc))


def out(repo, *args, **kw):
    r = git(repo, *args, **kw)
    return r.stdout.strip() if r.returncode == 0 else ""


def main_branch(repo):
    """The branch the primary checkout rests on: workflow.json's `main`, else `main`."""
    for root in (Path(repo), common_dir(repo).parent):
        try:
            return json.loads((root / ".claude" / "workflow.json").read_text()).get("main") or "main"
        except (OSError, ValueError, AttributeError):
            continue
    return "main"


def common_dir(repo):
    return Path(out(repo, "rev-parse", "--path-format=absolute", "--git-common-dir") or (Path(repo) / ".git"))


def age(seconds):
    if seconds < 3600:
        return "<1 h"
    if seconds < 48 * 3600:
        return f"{int(seconds // 3600)} h"
    return f"{int(seconds // 86400)} d"


def is_ancestor(repo, commit, of):
    return git(repo, "merge-base", "--is-ancestor", commit, of).returncode == 0


class Branch:
    def __init__(self, name):
        self.name = name
        self.local = None  # sha
        self.remote = None  # sha on origin
        self.when = 0  # last commit, unix (the later of the two tips)
        self.worktree = None  # path of the worktree holding it, if any
        self.worktree_gitdir = None  # cached by survey for removal eligibility
        self.live = False  # that worktree's lock is fresh
        self.proof = None  # why it counts as launched / probably launched, or None
        self.probed = False  # True once survey() ran prove() and probably() against tgt
        self.checked = True  # False when the deadline cut it off
        self.uncommitted = None  # files its worktree holds that no commit has; None = no worktree read
        self.vetoed = None  # "on main: <proof>" / "probably on main: <hint>" that uncommitted work overruled
        self.files = None  # files the branch changes against main (unlaunched only)
        self.pr = None  # (number, state) when the caller knows
        self.carried = []  # [(carrier branch, "whole"|"part")] — pointers, never proof
        self.evidence = None  # [(path, open items)] for a launched branch; None = not checked
        self.docs_checked = 0  # how many changed .md files evidence() read
        self.docs_total = 0  # how many the branch changed (the cap may leave some unread)
        self.empty = None  # (reason, task) when it holds nothing (empty()); pending branches only
        self.touched = 0  # last_touch(): the newest sign of anyone at it, unix
        self.superseded = None  # C1's reason when every commit's patch and added line is on main
        self.reviews = []  # [(doc, phrase)] — the review status of each D-list doc it carries (E14)

    @property
    def open_items(self):
        """One phrase, always: "open items: docs/x.md (3), TODO.md (1)", "no open-item markers
        in 2 changed docs" (or "in 12 of 13" when the cap left some unread), or "not checked"
        (no docs changed, no fork point, or the deadline)."""
        if self.evidence is None or not self.docs_checked and not self.evidence:
            return "not checked"
        if not self.evidence:
            n, total = self.docs_checked, self.docs_total
            of = f"{n} of {total}" if total > n else str(n)
            return f"no open-item markers in {of} changed doc{'s' if total != 1 else ''}"
        return "open items: " + ", ".join(f"{p} ({n})" for p, n in self.evidence)

    @property
    def where(self):
        return "local+origin" if self.local and self.remote else ("local" if self.local else "origin")

    @property
    def tips(self):
        return sorted({s for s in (self.local, self.remote) if s})


def worktrees(repo, strict=False):
    """[(path, branch, git dir)] for every worktree of the repo, the primary first. The git
    dir is where checkpoint.py keeps that worktree's lock and carries record. A guard asks with
    strict: a listing git did not give, a worktree whose git dir is not found or whose HEAD does not
    read, or a record git's listing leaves out (it exits 0 past a torn one) raises OSError instead of
    reading as no worktree."""
    result = []
    listing = git(repo, "worktree", "list", "--porcelain")
    if strict and (listing.returncode or not listing.stdout.strip()):
        raise OSError(f"git worktree list did not read (exit {listing.returncode})")
    text = listing.stdout.strip() if listing.returncode == 0 else ""
    common_git = common_dir(repo)
    by_path = {}
    entries = (common_git / "worktrees").glob("*/gitdir")
    if strict:   # glob says nothing of a folder it cannot list, nor of a record with no gitdir file
        try:
            with os.scandir(common_git / "worktrees") as found:
                entries = [Path(e.path) / "gitdir" for e in found if e.is_dir()]
        except FileNotFoundError:
            entries = []
    for entry in entries:
        try:
            p = Path(entry.read_text().strip())
            if strict and p == Path():
                raise OSError(f"the worktree record {entry} is empty (`git worktree repair <its folder>` writes it again)")
            by_path[(p if p.is_absolute() else entry.parent / p).parent.resolve()] = entry.parent
        except OSError:
            if strict:
                raise
            continue
    for block in text.split("\n\n"):
        path = branch = None
        torn = False
        for line in block.splitlines():
            if line.startswith("worktree "):
                path = Path(line[9:])
            elif line.startswith("HEAD "):
                torn = not line[5:].strip("0")
            elif line.startswith("branch refs/heads/"):
                branch = line[len("branch refs/heads/"):]
        if path is None:
            continue
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        if strict and torn and branch is None:   # an unborn branch is named; a HEAD file that does not read is not
            raise OSError(f"the HEAD of worktree {path} did not read")
        gitdir = by_path.get(resolved, common_git if not result else None)
        if strict and gitdir is None:
            raise OSError(f"the git dir of worktree {path} was not found")
        result.append((path, branch, gitdir))
    if strict:
        lost = set(by_path.values()) - {gitdir for _, _, gitdir in result}
        if lost:
            raise OSError(f"git worktree list leaves out the record {min(lost)}")
    return result


def uncommitted(path):
    """Paths in a worktree no commit has — modified, staged, or untracked and not ignored —
    counted as `git status` lists them (an untracked folder is one); 0 for a worktree gone from
    disk, where nothing can be left; None when git could not say, which vetoes like a dirty
    tree. `-unormal` and `--ignore-submodules=none` override a config that would hide some."""
    if not Path(path).is_dir():
        return 0
    r = git(path, "--no-optional-locks", "status", "--porcelain", "--untracked-files=normal",
            "--ignore-submodules=none")
    if r.returncode:
        return None
    return sum(1 for line in r.stdout.splitlines() if line.strip())


def lock_fresh(gitdir, now):
    try:
        owner = json.loads((gitdir / "claude" / "owner.json").read_text())
        return now - owner.get("seen", 0) < LOCK_TTL
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def free_carried(repo, common=None):
    """Move a pre-2026-11-16 carried.py stash folder off the carries record's path, once: from
    `<common>/claude/carried/` to `<common>/claude/carried-stash/legacy-<stamp>/`, whole, by one rename,
    so the discarded edits it backs up stay as they were. Until then the record (CARRIED_NAME, a file)
    cannot be written there: sync.py's keep_carries kept every merged worktree, and `pickup seed`
    raised after its update-ref (TODO.md carried-old-folder, 2026-11-19). Returns the folder it made,
    or None when there was nothing to move (no folder, a file, a link: a link is left as it is, and
    its record stays unwritable). Raises OSError when the move fails while the folder is still there;
    a parallel start that moved it first is None."""
    claude = Path(common or common_dir(repo)) / "claude"
    old = claude / CARRIED_NAME
    if old.is_symlink() or not old.is_dir():
        return None
    stash = claude / CARRIED_STASH
    stash.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest, n = stash / f"legacy-{stamp}", 1
    while dest.exists() or dest.is_symlink():  # never onto anything, an empty folder included
        dest, n = stash / f"legacy-{stamp}-{n}", n + 1
    try:
        # The trailing slash makes rename(2) move a folder only: where a parallel start moved the folder
        # and wrote the record between the check above and here, the record is a file and the rename
        # fails ENOTDIR, so the live record is never taken into the stash (POSIX; probed on macOS, which
        # does follow a link with the slash: the is_symlink() check above keeps one out). A bare rename
        # took the record and a put-back could strand its lines (build review, 2026-11-24).
        os.rename(f"{old}/", dest)
    except OSError:
        # ENOTDIR (the record), ENOENT (moved), EISDIR/ENOTEMPTY (moved onto this very dest first):
        # nothing left to move unless the folder is still there
        if old.is_dir() and not old.is_symlink():
            raise
        return None
    return dest


def read_lines(path):
    try:
        return [l.strip() for l in path.read_text().splitlines() if l.strip()]
    except OSError:
        return []


def parse_record(line):
    """A carries line → (kind, sha, branch). `<kind> <sha> <branch>` is the format; a bare
    branch name (the first day's format) parses as an unpinned partial record."""
    parts = line.split()
    if len(parts) >= 3 and re.fullmatch(r"[0-9a-f]{7,40}", parts[1]):
        return parts[0], parts[1], parts[2]
    return "unpinned", None, parts[0]


def launched_lines(repo):
    """bin/pr merge's lines for this repo: the LAUNCHED_NAME file's, then LANDED_NAME's."""
    cdir = common_dir(repo) / "claude"
    return read_lines(cdir / LAUNCHED_NAME) + read_lines(cdir / LANDED_NAME)


def parse_launched(line):
    """A launched line → (branch, sha or None, via). New: `<branch> <sha> via #N <date>`; the
    first day's `<branch> via #N <date>` has no commit and is not proof."""
    parts = line.split()
    if len(parts) >= 2 and re.fullmatch(r"[0-9a-f]{7,40}", parts[1]):
        return parts[0], parts[1], " ".join(parts[2:4])
    return parts[0], None, " ".join(parts[1:3])


parse_landed = parse_launched  # the old name, for bin/pr until rename S4 moves its caller (S8 drops it)


def collect(repo):
    """Every claude/* branch, local and on origin, merged by name; `-raw` backups skipped
    (checkpoint.py sweeps those once their plain branch is gone)."""
    branches = {}
    text = out(repo, "for-each-ref", "--format=%(refname)%09%(objectname)%09%(committerdate:unix)",
               "refs/heads/claude/", "refs/remotes/origin/claude/")
    for line in text.splitlines():
        ref, sha, when = line.split("\t")
        if ref.startswith("refs/heads/"):
            name, side = ref[len("refs/heads/"):], "local"
        else:
            name, side = ref[len("refs/remotes/origin/"):], "remote"
        if name.endswith("-raw"):
            continue
        b = branches.setdefault(name, Branch(name))
        setattr(b, side, sha)
        b.when = max(b.when, int(when or 0))
    return branches


def target(repo, main):
    """Where "launched" is measured: origin's main (the hub); the local main only when there is
    no origin copy at all."""
    for ref in (f"origin/{main}", main):
        if out(repo, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}"):
            return ref
    return None


def changed_paths(repo, base, tip):
    """Paths the branch touched, renames as delete + add; None when git could not say. Read as
    bytes: text mode turns a `\\r` in a name into `\\n`, a path neither side has, which would read as proved."""
    r = git(repo, "diff", *DIFF_FLAGS, "--name-only", "--no-renames", "-z", base, tip, text=False)
    if r.returncode:
        return None
    return [os.fsdecode(p) for p in r.stdout.split(b"\0") if p]


def tree_entries(repo, treeish, paths):
    """{path: "mode sha"} for the paths that exist in treeish, or None when git failed.
    Chunked: one argv per LS_TREE_CHUNK paths, taken literally (a name may start with `:`) and
    byte for byte (Apple's git composes an accent in an argument, and finds neither side's file)."""
    entries = {}
    for start in range(0, len(paths), LS_TREE_CHUNK):
        r = git(repo, "-c", "core.precomposeunicode=false", "--literal-pathspecs", "ls-tree", "-z", treeish, "--",
                *paths[start:start + LS_TREE_CHUNK], text=False)
        if r.returncode:
            return None
        for item in map(os.fsdecode, r.stdout.split(b"\0")):
            if not item:
                continue
            meta, _, path = item.partition("\t")
            mode, _, rest = meta.partition(" ")
            _, _, sha = rest.partition(" ")
            entries[path] = f"{mode} {sha}"
    return entries


def files_identical(repo, tip, tgt):
    """(b): every path the branch changed reads the same — mode and blob — on the target.
    A path deleted on the branch must be absent on the target too. Returns the proof text
    or None."""
    bases = out(repo, "merge-base", "--all", tgt, tip).split()
    if not bases:
        return None
    # each side may have merged the other's line: against one base alone, a change the branch undid shows as none
    changed = [changed_paths(repo, base, tip) for base in bases]
    if None in changed:
        return None
    paths = sorted(set().union(*changed))
    if not paths:
        return "no net change against main"
    ours, theirs = tree_entries(repo, tip, paths), tree_entries(repo, tgt, paths)
    if ours is None or theirs is None:
        return None
    return "every changed file identical on main" if all(ours.get(p) == theirs.get(p) for p in paths) else None


def prove(repo, branch, tgt):
    """Why every tip of `branch` is certainly on `tgt`, or None. (a) then (b), per tip."""
    proofs = set()
    for tip in branch.tips:
        if is_ancestor(repo, tip, tgt):
            proofs.add("merged")
            continue
        proof = files_identical(repo, tip, tgt)
        if not proof:
            return None
        proofs.add(proof)
    return " / ".join(sorted(proofs)) if proofs else None


def probably(repo, branch, tgt):
    """The hint-only signals, per tip; None unless every tip has one."""
    hints = set()
    for tip in branch.tips:
        base = out(repo, "merge-base", tgt, tip)
        if not base:
            return None
        merges = git(repo, "rev-list", "--merges", "-n", "1", f"{base}..{tip}")
        cherry = git(repo, "cherry", tgt, tip)
        if merges.returncode == 0 and not merges.stdout.strip() and cherry.returncode == 0 \
                and cherry.stdout.strip() and all(l.startswith("-") for l in cherry.stdout.splitlines()):
            hints.add("every commit has an equivalent on main")
            continue
        diff = git(repo, "diff", *DIFF_FLAGS, "--binary", base, tip, text=False)
        if diff.returncode or not diff.stdout or len(diff.stdout) > MAX_REVERSE_BYTES:
            return None
        if b"\nold mode " in diff.stdout:
            return None  # a mode change is exactly what `git apply --check` only warns about
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, GIT_INDEX_FILE=os.path.join(d, "index"))
            if git(repo, "read-tree", tgt, env=env).returncode:
                return None
            if git(repo, "apply", "--cached", "--check", "-R", input=diff.stdout, env=env, text=False).returncode:
                return None
        hints.add("net diff applies to main in reverse")
    return " / ".join(sorted(hints)) if hints else None


def changed_files(repo, branch, tgt):
    tip = branch.local or branch.remote
    base = out(repo, "merge-base", tgt, tip)
    paths = changed_paths(repo, base, tip) if base else None
    return len(paths) if paths is not None else None


def open_item_keys(text: str, todo: bool = False, closed: Counter = None) -> Counter:
    """Counter of open-item markers in one Markdown document — keyed so a branch's added open items
    can be compared against main without counting pre-existing items it never touched. `closed`, when
    given, gathers the keys of the asks someone answered (a `> **Done.**` reply or its kin)."""
    lines = text.splitlines()
    in_open, in_todo_id = False, False
    heading = ""
    counts = Counter()
    fence = common.fenced(lines)
    # The next option letter a D-item's run may take (None outside one), and the D-item's indent
    # and whether it is a list item: its options sit under it — deeper than a list-item D-item,
    # at least as deep as a bold paragraph one — and before its ➤ lines (review, 2026-10-05).
    option, d_indent, d_list = None, 0, False
    for i, (line, fenced) in enumerate(zip(lines, fence)):
        if fenced:
            continue  # an example D-item in a fence (agents/architect.md) asks nothing; nor do its headings or checkboxes
        if HEADING_RE.match(line) or BOLD_HEADING_RE.match(line):
            in_open = bool(OPEN_HEADING_RE.search(line))
            if not line[:1].isspace():
                heading = line.strip()  # an indented `**As written:**` inside a D-item is no section of its own
            option, in_todo_id = None, False
            continue
        indent = len(line) - len(line.lstrip())
        if indent == 0 and line.strip():
            in_todo_id = False
        dm = D_ITEM_RE.match(line)
        is_d = bool(dm)
        if is_d:
            option, d_indent, d_list = "A", indent, bool(ITEM_RE.match(line))
        elif REC_RE.match(line) or asks_answer(line):
            option = None  # options come before the ➤ lines; nothing after them is one
        m = ITEM_RE.match(line)
        if m:
            body = m.group(1).strip()
            o = OPTION_RE.match(body)
            under = indent > d_indent or (not d_list and indent >= d_indent)
            if o and o.group(1) == option and under:
                # `- A — …`, `- B — …`: a D-item's options (agents/architect.md), not to-dos. Only
                # that run, in order: a `- X — …` item anywhere else is a list item like any other.
                option = chr(ord(option) + 1)
                continue
            if option and not is_d and (option != "A" or not under):
                option = None  # the run is over, or the list left the D-item
            # TODO.md's `- [id]` items count by id, their sub-bullets with them; elsewhere such an
            # item is a list item like any other, as open_items_in always read it.
            im = ID_ITEM_RE.match(body) if todo and indent == 0 else None
            if body.startswith("[ ]"):
                counts[("checkbox", body[3:].strip())] += 1  # an unticked checkbox is open wherever it sits
            elif (in_open or (todo and im)) and not STRUCK_RE.match(body):
                if im:
                    in_todo_id = True
                    counts[("todo", im.group(1))] += 1
                elif not in_todo_id:
                    counts[("item", body)] += 1
        if asks_answer(line):
            answered = False
            for k in range(i + 1, len(lines)):  # the item's block: up to the next item, heading or answer
                nxt = lines[k]
                if fence[k]:
                    continue  # a fenced example under an answer neither settles nor ends it
                if HEADING_RE.match(nxt) or asks_answer(nxt) or ITEM_RE.match(nxt):
                    break
                if DONE_REPLY_RE.match(nxt):
                    answered = True
                    break
            # Keyed by its section and its own lead (its D-number, else its wording): two asks are
            # two keys, so settling an old one never hides a new one (review, 2026-12-08).
            key = ("answer", f"{heading}{ASK_SEP}{ask_prompt(lines, fence, i)}")
            if not answered:
                counts[key] += 1
            elif closed is not None:
                closed[key] += 1
    return counts


ASK_SEP = "\n"  # between an answer key's heading and its prompt: no line holds one


MARKER_RE = re.compile(r"^(?:\s*(?:[-*+>]|\d+[.)])\s+|\s*>)+")  # list and quote markers before a line's words
REVERSIBLE_RE = re.compile(r"^\s*(?:[-*+]\s+)?\**Reversible:", re.I)


QUOTE_RE = re.compile(r"^\s*((?:>\s?)*)")


def _quote_depth(line):
    return QUOTE_RE.match(line).group(1).count(">")


def _ask_skip(line, depth=0):
    """A line between an ask's words and its `➤ Answer:` that is no part of its wording: a blank, a
    `➤ Recommended:` (or any other ➤ line), `Reversible:`, a reply (a `> **Done.**`, or any line quoted
    deeper than the ask), a `- A — …` option. `depth` is the ask's own quote depth: an ask written in
    a blockquote keeps its quoted wording (review, 2026-12-08)."""
    if _quote_depth(line) > depth or DONE_REPLY_RE.match(line):
        return True
    rest = line[QUOTE_RE.match(line).end():]
    s = rest.strip()
    if not s or "➤" in s or REVERSIBLE_RE.match(rest):
        return True
    m = ITEM_RE.match(rest)
    return bool(m and OPTION_RE.match(m.group(1).strip()) and not D_ITEM_RE.match(rest))


HEADING_D_RE = re.compile(r"^#{1,6}\s+\*{0,2}(D\d+)\*{0,2}\s*[—–\-.:]")  # `### D1 — …` over its ask


def _d_line(lines, fence, k, own=False):
    """The `D<n>` that line k opens as a D-item, else None: a D_ITEM_RE line that leads a block (bold-
    or list-led, or after a blank or a heading), never a wrapped line that only cites one (`D1-A of …`)."""
    line = lines[k]
    dm = D_ITEM_RE.match(line)
    if not dm or (asks_answer(line) and not own):
        return None  # a D-item with its own `➤ Answer:` on its line is its own ask, not the next one's
    if re.match(r"^\s*(?:(?:[-*]|\d+\.)\s+)?\*\*", line) or ITEM_RE.match(line):
        return dm.group(1)
    prev = next((lines[j] for j in range(k - 1, -1, -1) if not fence[j]), "")
    return dm.group(1) if not prev.strip() or HEADING_RE.match(prev) else None


def _d_marker(line):
    """A line only a D-item's body holds: an option, a ➤ line, `Reversible:`, a table row."""
    m = ITEM_RE.match(line)
    return bool("➤" in line or REVERSIBLE_RE.match(line) or line.lstrip().startswith("|")
                or (m and OPTION_RE.match(m.group(1).strip())))


# A decisions-taken entry (`- D1 — A, as recommended`, `**D1** — A.`, `D1-B: …`): its text after
# the number is an answer letter, wrapped or not. A plain ask below one, with its own options, table or
# `➤ Recommended:`, is never that entry's; a D-item titled with a question keeps its number, whatever
# its line breaks (the landing review, 2026-12-08: a line-break rule missed wrapped entries and took a
# list-led D-item with a column-0 body for one).
TAKEN_ENTRY_RE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?\**D\d+(?:-[A-Z]\b|\**\s*[—–:.-]\s*\**[A-Z]\**"
                            r"(?=[,.;:)]|\s*$|\s+[—–(]|\s+as\s))")


def _d_lead(lines, fence, i):
    """The `D<n>` whose block holds the `➤ Answer:` at line i: walked up past its options, a
    trade-offs table, labels, replies, context and wrapped lines, stopping at an earlier ask, a
    heading, a column-0 bold heading or a column-0 list item that is no option (architect.md's
    shape, embark's quoted labels; review, 2026-12-08). A D-item reached across a paragraph of its
    own is the ask's only when the walk passed an option, a table row, a ➤ or `Reversible:` line,
    and never when it is a decisions-taken entry (`TAKEN_ENTRY_RE`) above a plain ask of its own.
    None when no D-item holds it."""
    crossed = marked = False
    for k in range(i - 1, -1, -1):
        if fence[k]:
            continue
        line = lines[k]
        if asks_answer(line):
            return None
        d = _d_line(lines, fence, k)
        if d:
            if crossed and TAKEN_ENTRY_RE.match(line):
                return None  # a decisions-taken entry above a plain ask of its own (the landing review)
            return d if marked or not crossed else None
        if HEADING_RE.match(line) or (BOLD_HEADING_RE.match(line) and not line[:1].isspace()):
            return None
        m = ITEM_RE.match(line)
        if m and not line[:1].isspace() and not OPTION_RE.match(m.group(1).strip()):
            return None
        if _d_marker(line):
            marked = True
        elif line.strip() and not line[:1].isspace() and not line.lstrip().startswith(">") \
                and (k == 0 or not lines[k - 1].strip()):
            crossed = True  # a column-0 paragraph of its own between the D-item and the arrow
    return None


def ask_prompt(lines, fence, i):
    """The lead of the ask whose `➤ Answer:` is line i, for its key: `D<n>` where it is a D-item,
    else its own wording — the words before the arrow on its line, or the paragraph or list item
    above it past its options, `➤ Recommended:`, `Reversible:` and replies — wrapped lines joined,
    markers dropped, so a rewrap keeps the key (review, 2026-12-08)."""
    masked = CODE_SPAN_RE.sub(lambda m: "x" * len(m.group(0)), lines[i])  # an arrow in a code span is prose
    hit = ANSWER_RE.search(masked)
    before = lines[i][:hit.start() if hit else len(lines[i])]
    words = MARKER_RE.sub("", before).strip(" *_")
    part, k = [], i
    depth = _quote_depth(lines[i])
    if words:
        part = [before]
    else:
        d = _d_lead(lines, fence, i)
        if d:
            return d
        k = i - 1
        while k >= 0 and (fence[k] or _ask_skip(lines[k], depth)):
            if not fence[k] and (asks_answer(lines[k]) or HEADING_RE.match(lines[k])):
                return ""  # no words of its own between it and the ask before
            k -= 1
        if k >= 0 and HEADING_D_RE.match(lines[k]):
            return HEADING_D_RE.match(lines[k]).group(1)
        if k < 0 or HEADING_RE.match(lines[k]) or BOLD_HEADING_RE.match(lines[k]) and not lines[k][:1].isspace():
            return ""
        part = [lines[k]]
    # back to its item's first line or its paragraph's, never past a blank, a heading or another item
    while not (ITEM_RE.match(part[0]) or _d_line(lines, fence, k, k == i)) and k > 0:
        up = lines[k - 1]
        if fence[k - 1] or not up.strip() or HEADING_RE.match(up) or asks_answer(up) or _ask_skip(up, depth):
            break
        part.insert(0, up)
        k -= 1
    d = _d_line(lines, fence, k, k == i)
    if d:
        return d
    return " ".join(" ".join(MARKER_RE.sub("", x, count=1).split()) for x in part).strip(" *_")


def open_items_in(text):
    """(unstruck items under an open-ish heading or an unticked `- [ ]` anywhere, `➤ Answer:`
    lines nobody replied to with `> **Done.**` or its kin, DONE_REPLY_RE) in one Markdown document — the repo's own
    conventions for "not done"."""
    counts = open_item_keys(text)
    answers = sum(v for (kind, _), v in counts.items() if kind == "answer")
    items = sum(v for (kind, _), v in counts.items() if kind != "answer")
    return items, answers


# E14 of docs/autofinish-design-2026-10-02.md: an unlaunched branch that carries a D-list doc says
# whether the owner looked at it — `docs/x.md: unseen 0/5, stands Mon 09:12` — in the 🌿 note and
# `bin/repos --branches`. bin/keel computes it (one rule, the same `memo status` prints); loaded
# as a module, as sync.py loads bin/sheep. Anything it raises costs the phrase, never the survey.
MEMO_TOOL = common.tool("keel")  # a peer (G5): None → the review reads no D-lists
REVIEW_MAX_DOCS = 4  # D-list docs read per branch
D_ID_RE = re.compile(r"\bD\d+\b")
_memo = None


def memo_tool():
    global _memo
    if _memo is None:
        try:
            if not MEMO_TOOL:
                raise ImportError("keel not installed")
            _memo = common.load_source("memo_tool", str(MEMO_TOOL))
            _memo.GIT_TIMEOUT = GIT_TIMEOUT  # its git calls are bounded like this hook's own
        except Exception:
            _memo = False
    return _memo or None


def doc_reviews(repo, branch, tgt, late=lambda: False):
    """[(doc, phrase)] for the D-list docs the branch adds or changes (docs/handoff/ is a seed's
    brief, not a memo). The text is the worktree's file when one holds the branch — an answer
    typed and not committed is the owner's — else the tip's blob; `stands <time>` only with a
    worktree (bin/keel's verdict reads the checkout, never fetching here)."""
    memo = memo_tool()
    tip = branch.local or branch.remote
    if memo is None or not tip:
        return []
    base = out(repo, "merge-base", tgt, tip)
    paths = changed_paths(repo, base, tip) if base else None
    found = []
    held = branch.worktree and Path(branch.worktree).is_dir()  # a listed but deleted worktree is none
    for rel in [p for p in (paths or []) if p.endswith(".md") and not p.startswith(HANDOFF_DIR + "/")]:
        if late() or len(found) >= REVIEW_MAX_DOCS:
            break
        wt = Path(branch.worktree) / rel if held else None
        try:
            if wt is not None and wt.is_file():
                text = wt.read_text(encoding="utf-8")
            else:
                wt = None
                r = git(repo, "show", f"{tip}:{rel}")
                if r.returncode:
                    continue
                text = r.stdout
            if not D_ID_RE.search(text):
                continue  # cheap: no D-list, no parse (any D<n>: a revision doc may start at D6)
            if not memo.parse(text)[1]:
                continue  # D<n> in prose, no D-items: no git call spent on it
            if wt is not None:
                # stand_status computes the review status too: one pass, with the verdict beside it
                try:
                    st = memo.stand_status(str(wt), fetch_first=False)
                    if st.get("review"):
                        found.append((rel, st["review"]["phrase"]))
                        continue
                except Exception:  # cq: broad-silent no link yet, no GitHub origin: no verdict, the status still reads
                    pass
            rv = memo.review_status(Path(branch.worktree) if wt is not None else repo, branch.tips, rel, text,
                                    branch=branch.name, path=wt, primary=repo)
            if rv is None:
                continue
            # without a worktree there is no blame to tell an architect's pre-filled pick from
            # the owner's answer: the phrase says it was read from the tip
            found.append((rel, memo.review_phrase(rv) + ("" if wt is not None else " (tip)")))
        except Exception:  # cq: broad-silent memo is a peer: a doc that will not read gives no review phrase
            continue
    return found


def close_text(a, b):
    """Whether two open items' wordings are one item edited: a longer text kept whole inside the
    other, kept as its start up to a word's end (`Use Y?` → `Use Y (or Z)?`, `S3` → `S3 (blocked)`, but
    `S1` is no `S12 …`), or most of its characters in order. An empty text never pairs."""
    if not a:
        return False
    stem = a.rstrip("?.:!; ")
    return ((len(a) >= 12 and a in b)
            or (bool(stem) and re.match(re.escape(stem) + r"(?!\w)", b) is not None)
            or _close_ratio(a, b))


def _close_ratio(a, b):
    sm = difflib.SequenceMatcher(None, a, b)
    return sm.real_quick_ratio() >= 0.75 and sm.quick_ratio() >= 0.75 and sm.ratio() >= 0.75


SECTION_NO_RE = re.compile(r"^(#+\s*)\d+(?:\.\d+)*[.)]?\s+")


def reworded(lost, fresh, late=lambda: False):
    """How many of the branch's open items whose text main no longer holds (`lost`) main still
    holds reworded: a plain item, a checkbox and a plain ask are keyed by their text, so an
    annotation main added after the launch reads as the branch's item closed and another branch's
    opened (review, 2026-12-08). Each lost one pairs with at most one `fresh` key (open on main, not
    at the fork point) of its kind whose text is close to it, an ask only under its own heading; an
    id, a D-item or an unrelated new item never pairs. Either text may be the longer: main may
    annotate the branch's item or drop the branch's annotation. A heading's section number is no
    part of it, and an ask worded the same pairs under any heading. None once `late()` says the
    caller's time is up: the pairing is quadratic (review, 2026-12-08)."""
    def parts(kind, text):
        if kind != "answer":
            return "", text
        head, _, prompt = text.partition(ASK_SEP)
        return head, prompt
    def pairs(kind, head, words, h2, w2):
        if kind == "answer" and re.fullmatch(r"D\d+", words):
            return w2 == words  # a D-item keeps its number when its section is renamed
        if kind == "answer" and not words:
            return not w2 and (close_text(head, h2) or close_text(h2, head))  # the heading is its wording
        if kind == "answer" and len(words) >= 12 and words == w2:
            return True  # its section renamed, its wording kept
        same = (kind != "answer" or SECTION_NO_RE.sub(r"\1", h2) == SECTION_NO_RE.sub(r"\1", head))
        return same and (close_text(words, w2) or close_text(w2, words))
    kinds = ("item", "checkbox", "answer")
    pool = [(k, *parts(k, t)) for (k, t), v in fresh.items() if k in kinds for _ in range(v)]
    n = 0
    for (kind, text), v in lost.items():
        head, words = parts(kind, text) if kind in kinds else ("", "")
        for _ in range(v if words or kind == "answer" else 0):
            if late():
                return None
            for i, (k2, h2, w2) in enumerate(pool):
                if k2 == kind and pairs(kind, head, words, h2, w2):
                    del pool[i]
                    n += 1
                    break
    return n


def own_open(base_text, tip_text, tgt_text, todo=False, late=lambda: False):
    """How many open items of one document the branch added itself (in the tip, not at the fork
    point) are still open on the target, one main reworded since included; None once `late()`."""
    base_keys = open_item_keys(base_text, todo=todo)
    added = open_item_keys(tip_text, todo=todo) - base_keys
    if not added:
        return 0
    answered = Counter()
    tgt_keys = open_item_keys(tgt_text, todo=todo, closed=answered)
    still_open = added & tgt_keys
    # an ask main answered is closed, never one reworded: it pairs with no sibling's new ask
    moved = reworded(added - still_open - answered, tgt_keys - base_keys - still_open, late)
    return None if moved is None else sum(still_open.values()) + moved


def evidence(repo, branch, tgt, late=lambda: False):
    """([(path, open items)], docs read, total docs) for the .md files the branch changed,
    counting only open items the branch itself added (between its fork point and tip) that
    remain open on the target (a file gone from main is skipped). ([], n, total) = nothing
    found in n docs; (None, 0, 0) = git could not say, no fork point is known, or the deadline
    passed — reported as "not checked"."""
    tip = branch.local or branch.remote
    base = out(repo, "merge-base", tgt, tip)
    if base == tip and branch.local:
        # An ancestor of main (a fast-forward): its commits are main's now, so the merge-base
        # is the tip itself. Where the branch forked is its oldest reflog entry — the commit
        # `git switch -c` created it on. A rebase-merge keeps a real merge-base.
        log = out(repo, "reflog", "show", "--format=%H", f"refs/heads/{branch.name}").splitlines()
        base = log[-1] if log else ""  # one entry = never moved since creation: nothing changed
    elif base == tip:
        base = ""  # origin-only and fast-forwarded: no reflog to say where it forked
    paths = changed_paths(repo, base, tip) if base else None
    if paths is None:
        return None, 0, 0
    all_docs = [p for p in paths if p.endswith(".md")]
    # TODO.md first: past the cap behind `.claude/…` or `AGENTS.md` it would go unread (review, 2026-12-08).
    docs = sorted(all_docs, key=lambda p: Path(p).name != "TODO.md")[:EVIDENCE_MAX_FILES]
    if not docs:
        return [], 0, 0
    base_tree = tree_entries(repo, base, docs)
    tip_tree = tree_entries(repo, tip, docs)
    tgt_tree = tree_entries(repo, tgt, docs)
    if base_tree is None or tip_tree is None or tgt_tree is None:
        return None, 0, 0
    found, read = [], 0
    for p in docs:
        if late():
            return None, 0, 0
        if p not in tgt_tree:
            continue
        read += 1
        if p not in tip_tree or base_tree.get(p) == tgt_tree.get(p):
            continue
        is_todo = Path(p).name == "TODO.md"
        tgt_r = git(repo, "show", f"{tgt}:{p}")
        if tgt_r.returncode:
            return None, 0, 0
        if tip_tree.get(p) == tgt_tree.get(p):
            tip_text = tgt_r.stdout
        else:
            tip_r = git(repo, "show", f"{tip}:{p}")
            if tip_r.returncode:
                return None, 0, 0
            tip_text = tip_r.stdout
        if p in base_tree:
            base_r = git(repo, "show", f"{base}:{p}")
            if base_r.returncode:
                return None, 0, 0
            base_text = base_r.stdout
        else:
            base_text = ""
        n = own_open(base_text, tip_text, tgt_r.stdout, todo=is_todo, late=late)
        if n is None:
            return None, 0, 0
        if n:
            found.append((p, n))
    return found, read, len(all_docs)


def survey(repo, main=None, prs=None, now=None, deadline=None, idle_after=IDLE_AFTER, reaping=False,
           reviews=False, only=None):
    """The three groups for one repo: (launched, probably, pending), each a list of Branch, idle
    branches only, oldest first. `prs` maps branch name → (number, state, title, updated) when
    the caller looked them up (GitHub is not consulted here). `deadline` is a time.monotonic()
    value; work not done by then is skipped and the branch comes back checked=False.
    `reaping` (sync.py's session start, `bin/repos --classify`): also test C1 on the branches
    a reaper could take — read-only callers skip its cost and its merge-tree objects.
    `reviews` (`bin/repos --branches`): also E14's review status of each pending branch's D-list
    docs; sync.py asks for it separately (add_reviews), after the PR lookup it must not starve.
    `only`, when given, is a predicate over branch names: only matching branches are surveyed."""
    repo = Path(repo).resolve()
    now = now or time.time()
    main = main or main_branch(repo)
    branches = collect(repo)
    if only is not None:
        branches = {n: b for n, b in branches.items() if only(n)}
    tgt = target(repo, main)
    wts = worktrees(repo)
    late = lambda: deadline is not None and time.monotonic() > deadline  # noqa: E731
    gitdirs = {}
    for path, name, gitdir in wts:
        if name in branches:
            branches[name].worktree = path
            branches[name].worktree_gitdir = gitdir
            branches[name].live = bool(gitdir) and lock_fresh(gitdir, now)
            gitdirs[name] = gitdir
    # bin/pr's launched lines: proof was established when the line was written; it holds while the
    # branch has not moved past the commit named. The worktrees' carries records only annotate.
    recorded = {}
    for line in launched_lines(repo):
        name, sha, via = parse_launched(line)
        b = branches.get(name)
        if b and sha and b.tips and all(is_ancestor(repo, t, sha) for t in b.tips):
            recorded.setdefault(name, f"recorded launched {via} (proved then, unchanged since)")
    held = [(name, [parse_record(l) for l in read_lines(gitdir / "claude" / CARRIES_NAME)] if gitdir else [])
            for path, name, gitdir in wts]
    for line in read_lines(common_dir(repo) / "claude" / CARRIED_NAME):
        carrier, _, rest = line.partition(" ")
        held.append((carrier, [parse_record(rest)] if rest.strip() else []))
    for name, records in held:
        if not records or not name or not name.startswith("claude/"):
            continue
        for kind, sha, source in records:
            src = branches.get(source)
            if src is not None and source != name:
                tag = (name, "whole" if kind in WHOLE_KINDS else "part")
                if tag not in src.carried:
                    src.carried.append(tag)
    done, maybe, pending = [], [], []
    for b in sorted(branches.values(), key=lambda b: b.when):
        if now - b.when < idle_after or b.live:
            continue
        b.pr = (prs or {}).get(b.name)
        if b.worktree is not None:
            # Read before any verdict, so it can veto one; out of time, the branch stays unchecked
            # rather than launched on its commits alone.
            if late():
                b.checked = False
                pending.append(b)
                continue
            b.uncommitted = uncommitted(b.worktree)
        group = pending
        if b.name in recorded:
            b.proof, group = recorded[b.name], done
        elif late():
            b.checked = False
        elif tgt:
            b.proof = prove(repo, b, tgt)
            if b.proof:
                group = done
            else:
                b.proof = probably(repo, b, tgt)
                group = maybe if b.proof else pending
            b.probed = True
        if group is done:
            b.carried = []  # the commits are proved: the pointer mattered only until now
        if group is not pending and b.worktree is not None and b.uncommitted != 0:
            # Its commits launched; its worktree did not. The proof moves to the description.
            b.vetoed = f"{'on' if group is done else 'probably on'} main: {b.proof}"
            b.proof, group = None, pending
        if group is not pending and b.name not in recorded and not late():
            # launched is a fact about content; finished is the next question (D2)
            b.evidence, b.docs_checked, b.docs_total = evidence(repo, b, tgt, late)
        elif group is pending and b.checked and tgt and not b.vetoed and not late():
            b.files = changed_files(repo, b, tgt)
        if group is not done and b.checked and tgt and not b.vetoed and not late():
            # The reaping clock first (docs/record/branch-reaping-2026-10-04.md): a verdict without its
            # clock would read as idle since 1970, so empty/superseded are set only after it,
            # and only once it read a real time (review, 2026-10-04).
            b.touched = last_touch(repo, b.name, gitdirs.get(b.name), b.tips)
            if b.touched and group is pending and not late():
                b.empty = empty(repo, b, tgt, b.worktree)
            # C1 costs a cherry, carried(), a diff per file and a merge-tree (which writes tree
            # objects): only for a caller that may reap, and only for a branch it could reap.
            if (reaping and b.touched and group is maybe and b.worktree is None and not b.carried
                    and now - b.touched >= REAP_AFTER and not late()):
                b.superseded = superseded(repo, b, tgt, late=late)
        group.append(b)
    for b in done:  # the record-proved ones, checked last: they cost the same and are fewer
        if b.name in recorded and not late():
            b.evidence, b.docs_checked, b.docs_total = evidence(repo, b, tgt, late) if tgt else (None, 0, 0)
    if reviews:
        add_reviews(repo, pending, tgt=tgt, deadline=deadline)
    return done, maybe, pending


def add_reviews(repo, pending, main=None, tgt=None, deadline=None):
    """E14's review status on each pending branch, last of all: it spends only what is left of
    the budget (the session start's is 6 s; about 0.1 s a doc, 0.3 s with `stands <time>` —
    the layer, 2026-10-08), so sync.py calls it after open_prs, never before."""
    repo = Path(repo).resolve()
    tgt = tgt or target(repo, main or main_branch(repo))
    late = lambda: deadline is not None and time.monotonic() > deadline  # noqa: E731
    for b in pending:
        if b.files is not None and tgt and not late():
            b.reviews = doc_reviews(repo, b, tgt, late)


def never_pushed(repo, name):
    """No upstream configured and no origin copy: a branch that can never read `[gone]`, so
    sync.py's merged-worktree removal never sees it (branch-hygiene-2, 2026-09-29)."""
    return not out(repo, "config", "--get", f"branch.{name}.merge") and \
        not out(repo, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{name}")


def reflog(repo, name):
    """[(sha, unix time)] of the branch's reflog, newest first; [] when it has none."""
    entries = []
    for line in out(repo, "reflog", "show", "--date=unix", "--format=%H %gd", f"refs/heads/{name}").splitlines():
        m = re.fullmatch(r"([0-9a-f]{40}) .*@\{(\d+)\}", line)
        if m:
            entries.append((m.group(1), int(m.group(2))))
    return entries


def committed_nothing(repo, name, tip):
    """Whether the branch still points where it was created: its tip is on main because it
    never left it, which proves nothing launched (a worktree made a minute ago)."""
    log = reflog(repo, name)
    return bool(log) and log[-1][0] == tip


def carried(repo, name, tip, tgt, late=lambda: False):
    """Hint, never proof, for a branch gone on GitHub with commits after its merge: every line
    the branch itself added is on `tgt` or on one other local claude/* branch, at the same path.
    The case (a guarded repo, 2026-10-01): the owner answered a memo in a worktree whose PR had merged, the
    session-start sweep committed the answers there, and another branch took them on — so the
    worktree showed no lock. "Added" is the branch's own work: lines of tip:path that neither
    merge-base:path nor tgt:path has, so main moving on or rewriting its own lines changes
    nothing (review, 2026-10-01). Line containment is fooled by reordering and repeated lines,
    so it only ever makes "probably" (the lock), never "launched" (removal). A binary file, a git
    failure or the deadline: None. Contents are bytes, decoded with "replace": a Latin-1 file
    must not raise out of a hook."""
    base = out(repo, "merge-base", tgt, tip)
    paths = changed_paths(repo, base, tip) if base else None
    if not paths:
        return None

    def lines(ref, path):
        r = git(repo, "show", f"{ref}:{path}", text=False)
        if r.returncode:
            return None
        if b"\0" in r.stdout[:8000]:
            raise ValueError("binary")
        return {l.rstrip() for l in r.stdout.decode("utf-8", "replace").splitlines()}

    added = {}
    try:
        for path in paths:
            if late():
                return None
            mine, old, on_main = lines(tip, path), lines(base, path), lines(tgt, path)
            if mine is None:
                if old is not None and on_main is not None:
                    return None  # deleted here, still on main: a removal is work main lacks
                continue
            if old and on_main and (old - mine) & on_main:
                return None  # a line removed here that main still has (review, 2026-10-01)
            left = mine - (old or set()) - (on_main or set())
            if left:
                added[path] = left
        if not added:
            return "every line it adds is on main"
        others = [n for n in out(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/claude/").splitlines()
                  if n and n != name and not n.endswith("-raw")]
        for other in others:
            if late():
                return None
            if all(want <= (lines(f"refs/heads/{other}", path) or set()) for path, want in added.items()):
                return f"carried by {other}: every line it adds is there or on main"
    except ValueError:
        return None
    return None


def carried_hint(repo, name, b, tgt, known=None):
    """carried() for EVERY tip, local and origin, like prove() and probably() — a commit the
    other machine pushed must not ride along unchecked (review, 2026-10-01). Worded so a review
    never calls content on another unlaunched branch "launched". `known` maps a tip already
    checked by classify() to its carried() result, so the same tip is not read twice and a
    second tip is skipped once the first returned None."""
    known = known or {}
    hints = []
    for t in b.tips:
        h = known[t] if t in known else carried(repo, name, t, tgt)
        if not h:
            return None
        hints.append(h)
    if not hints:
        return None
    h = next((h for h in hints if h != "every line it adds is on main"), hints[0])
    return h.replace("carried by ", "not on main yet, but carried by ", 1)


def removable_worktree(path, gitdir=None):
    """Read Git's no-force removal restrictions; an empty, uninitialized gitlink is allowed."""
    path = Path(path)
    if gitdir is None:
        where = out(path, "rev-parse", "--absolute-git-dir")
        if not where:
            return False
        gitdir = Path(where)
    else:
        gitdir = Path(gitdir)
    try:
        (gitdir / "locked").lstat()
    except FileNotFoundError:
        pass
    except OSError:
        return False
    else:
        return False
    try:
        registered = Path((gitdir / "gitdir").read_text().strip())
        if not registered.is_absolute():
            registered = gitdir / registered
        if registered.resolve() != (path / ".git").resolve():
            return False
    except OSError:
        return False
    try:
        path.lstat()
    except FileNotFoundError:
        # Git removes the retained registration without inspecting checkout contents when
        # the directory is gone. Only a matching registration establishes that case.
        return True
    except OSError:
        return False
    try:
        dotgit = path / ".git"
        if not dotgit.is_file() or dotgit.is_symlink():
            return False
        head = dotgit.read_text(errors="replace").splitlines()
        if not head or not head[0].startswith("gitdir:"):
            return False
        linked = Path(head[0][7:].strip())
        if not linked.is_absolute():
            linked = path / linked
        if linked.resolve() != gitdir.resolve() or (gitdir / "modules").is_dir():
            return False
        entries = git(path, "ls-files", "--stage", "-z")
        if entries.returncode:
            return False
        for entry in entries.stdout.split("\0"):
            meta, _, subpath = entry.partition("\t")
            if not meta.startswith("160000 "):
                continue
            try:
                (path / subpath / ".git").lstat()
            except FileNotFoundError:
                continue
            return False
    except OSError:
        return False
    return True


def archive_proof(repo, b, tgt, known=None, now=None):
    """Why `pickup archive --confirmed` would take a non-seed branch — the same prove(),
    probably() and carried_hint() chain cmd_archive runs, plus its worktree-removal guards,
    reusing b.proof when survey() already probed the branch and `known` ({tip: carried()
    result}) when classify() already ran carried()."""
    if not tgt or b.live:
        return None
    if b.worktree is not None:
        dirty = b.uncommitted if b.uncommitted is not None else uncommitted(b.worktree)
        if ((b.worktree_gitdir and lock_fresh(b.worktree_gitdir, now or time.time()))
                or dirty != 0 or not removable_worktree(b.worktree, b.worktree_gitdir)):
            return None
    elif not b.probed:
        for path, wname, gitdir in worktrees(repo):
            if wname == b.name:
                if ((gitdir and lock_fresh(gitdir, now or time.time())) or uncommitted(path) != 0
                        or not removable_worktree(path, gitdir)):
                    return None
    proof = b.proof if b.probed else (b.proof or prove(repo, b, tgt) or probably(repo, b, tgt))
    return proof or carried_hint(repo, b.name, b, tgt, known=known)


# ---- reaping: empty branches, and what code can prove superseded (docs/record/branch-reaping-2026-10-04.md)

ROUTED_BY_RE = re.compile(r"^Routed-By:[^(\n]*\(([^)\n]*)\)[ \t]*$", re.M)


def seed_paths_ok(repo, base, tip, paths, bodies):
    """Whether a seed's changed paths are a seed's: each under docs/handoff/ or docs/blueprints/,
    one brief under docs/handoff/ at least — or a doc a `Routed-By: pickup seed (<doc>, …)` trailer
    names whose diff base..tip is its `Routed:` line alone (keel's routed comments, S2: the seed
    commit writes that line into the doc it routes; the S2 landing review, 2026-10-26)."""
    if not paths or not any(p.startswith(HANDOFF_DIR + "/") for p in paths):
        return False
    routed = {d.strip() for b in bodies for m in ROUTED_BY_RE.finditer(b or "") for d in m.group(1).split(",")}
    for p in paths:
        if p.startswith((HANDOFF_DIR + "/", BLUEPRINT_DIR + "/")):
            continue
        if p not in routed:
            return False
        r = git(repo, "diff", *DIFF_FLAGS, "--no-renames", "-U0", base, tip, "--", p)
        if r.returncode:
            return False
        body = [l for l in r.stdout.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        if not body or any(not l[1:].startswith("Routed:") for l in body):
            return False
    return True


def seed_task(repo, base, tip):
    """The task of a branch that is nothing but a seed — every commit base..tip a `Seed:` commit
    with a `Seeded-By:` trailer, every changed path under docs/handoff/ (or the seed's blueprint
    beside it, docs/blueprints/, with a brief under docs/handoff/ all the same) — as the first `> ` line
    of the oldest commit's body ("" when it has none); None for anything else, and for any git
    failure: only a certain seed is ever reaped as one. A seed made off another branch's tip
    (`Seeded-From:`, seed_base) is judged from that tip, not from main."""
    base = seed_base(repo, base, tip)
    if not base or base == tip:
        return None
    r = git(repo, "log", "--reverse", "--format=%s%x1f%b%x1e", f"{base}..{tip}")
    if r.returncode:
        return None
    records = [x.strip("\n") for x in r.stdout.split("\x1e") if x.strip()]
    if not records:
        return None
    for rec in records:
        subject, _, body = rec.partition("\x1f")
        if not subject.startswith(SEED_SUBJECT) or not SEEDED_BY_RE.search(body):
            return None
    paths = changed_paths(repo, base, tip)
    if not seed_paths_ok(repo, base, tip, paths, [rec.partition("\x1f")[2] for rec in records]):
        return None
    body = records[0].partition("\x1f")[2]
    return next((l[2:].strip() for l in body.splitlines() if l.startswith("> ")), "")


def seed_only(repo, base, tip):
    return seed_task(repo, base, tip) is not None


def seed_base(repo, base, tip):
    """Where a seed's own commits start: the sha its tip's `Seeded-From:` trailer names when that is
    the tip's parent (one Seed: commit off another branch's tip, `pickup seed --beside`), else `base`.
    The source's own commits are then never read as the seed's (routed comments S3)."""
    if not tip:
        return base
    r = git(repo, "log", "-1", "--format=%P%x1f%s%x1f%b", tip)
    parents, subject, body = (r.stdout.split("\x1f", 2) + ["", ""])[:3] if not r.returncode else ("", "", "")
    m = SEEDED_FROM_RE.search(body)
    if m and subject.startswith(SEED_SUBJECT) and parents.split()[:1] == [m.group(2)]:
        return m.group(2)
    return base


def empty(repo, b, tgt, worktree=None):
    """(reason, task) when every tip of the branch holds nothing a session wrote — from git alone,
    never transcripts, which see one machine (section 2) — or None. Reasons:
      "nothing committed"   the tip is on main and the branch never moved from where it was made
                            (its reflog's oldest entry), or its commits net to nothing (S1, S4);
      "seed never started"  seed commits only, no worktree here and no open PR (S2);
      "seed, nothing committed after it"
                            the same with a worktree here or an open PR: a session ran and wrote
                            nothing (S3; three of them headless on the other Mac, 2026-10-04).
    A tip on main that DID move (a fast-forward merge) is launched, not empty: prove() has it."""
    if not tgt or not b.tips:
        return None
    reasons, task = set(), ""
    for tip in b.tips:
        if is_ancestor(repo, tip, tgt):
            if tip != b.local or not committed_nothing(repo, b.name, tip):
                return None
            reasons.add("nothing committed")
            continue
        base = out(repo, "merge-base", tgt, tip)
        paths = changed_paths(repo, base, tip) if base else None
        if paths is None:
            return None
        if not paths:
            reasons.add("nothing committed")
            continue
        t = seed_task(repo, base, tip)
        if t is None:
            return None
        task = task or t
        reasons.add("seed, nothing committed after it" if worktree is not None or b.pr else EMPTY_NEVER)
    if not reasons:
        return None
    # a seed beside a nothing-committed twin is still a seed: its brief is what the note quotes
    seed = sorted(r for r in reasons if r.startswith("seed"))
    return (seed[0] if seed else "nothing committed"), task


def pr_time(pr):
    """The open PR's `updated_at` (open_prs' fourth field) as unix time, or 0."""
    try:
        return calendar.timegm(time.strptime(pr[3], "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, IndexError, ValueError):
        return 0


def reap_reason(b):
    """(reason, task, ttl, clock) for a branch empty() named — the one place the reapers, the
    note and `bin/repos --classify` read it from. An open PR means a session ran the seed (S3,
    7 days), and its update time joins the clock: a seed adopted elsewhere today, its first
    push just made, is not reaped on its commit date (review, 2026-10-04)."""
    reason, task = b.empty
    if reason == EMPTY_NEVER and b.pr:
        reason = "seed, nothing committed after it"
    ttl = SEED_TTL if reason == EMPTY_NEVER else REAP_AFTER
    return reason, task, ttl, max(b.touched, pr_time(b.pr))


def last_touch(repo, name, gitdir=None, tips=()):
    """The idle clock (section 2): the newest of each tip's committer date, the branch's newest
    reflog entry, and — with the worktree's git dir — its `logs/HEAD` newest entry (`worktree
    add` writes that, not the branch reflog: probed 2026-10-04), the lock's `seen`, and the
    mtime of anything in its `claude/` state. Too fresh only delays a reap; the committer date
    bounds it from below (R6)."""
    times = []
    for tip in tips:
        t = out(repo, "log", "-1", "--format=%ct", tip)
        if t.isdigit():
            times.append(int(t))
    log = reflog(repo, name)
    if log:
        times.append(log[0][1])
    if gitdir is not None:
        gitdir = Path(gitdir)
        try:
            tail = (gitdir / "logs" / "HEAD").read_text(errors="replace").splitlines()
        except OSError:
            tail = []
        m = re.search(r"> (\d+) [+-]\d{4}\t", tail[-1]) if tail else None
        if m:
            times.append(int(m.group(1)))
        state = gitdir / "claude"
        try:
            owner = json.loads((state / "owner.json").read_text())
            times.append(float(owner.get("seen") or 0))
        except (OSError, ValueError, AttributeError, TypeError):
            pass
        for p in [state, *(state.iterdir() if state.is_dir() else [])]:
            try:
                times.append(p.lstat().st_mtime)
            except OSError:
                continue
    return max(times or [0])


def file_states(repo, base, tip, tgt, paths=None):
    """{path: "identical" | "edited since" | "differs"} for each path the branch changed — the
    per-file test `pickup review` prints: the same entry on main; main changed the path after the
    branch left it (a pick, a rename, a later edit); or main never touched it, so the branch's
    change is not there. None when git could not say."""
    paths = changed_paths(repo, base, tip) if paths is None else paths
    if paths is None:
        return None
    ours, theirs = tree_entries(repo, tip, paths), tree_entries(repo, tgt, paths)
    if ours is None or theirs is None:
        return None
    states = {}
    for p in paths:
        if ours.get(p) == theirs.get(p):
            states[p] = "identical"
        else:
            r = git(repo, "-c", "core.precomposeunicode=false", "--literal-pathspecs", "diff", "--quiet", *DIFF_FLAGS[:4],
                    base, tgt, "--", p)
            if r.returncode not in (0, 1):
                return None
            states[p] = "edited since" if r.returncode == 1 else "differs"
    return states


def cherry_counts(repo, base, tip, tgt):
    """(commits with an equivalent patch on main, commits) since base, or None when the branch
    has merge commits — `git cherry` skips those — or git failed."""
    merges = git(repo, "rev-list", "--merges", "-n", "1", f"{base}..{tip}")
    cherry = git(repo, "cherry", tgt, tip)
    if merges.returncode or merges.stdout.strip() or cherry.returncode:
        return None
    marks = [l[:1] for l in cherry.stdout.splitlines() if l.strip()]
    return sum(1 for m in marks if m == "-"), len(marks)


def added_lines(repo, base, tip, md_only=False):
    """The lines the branch adds (right-stripped, more than three characters — a brace or a blank
    proves nothing), or None when git failed."""
    r = git(repo, "diff", *DIFF_FLAGS[:4], "-U0", base, tip, *(["--", "*.md"] if md_only else []), text=False)
    if r.returncode:
        return None
    lines, in_hunk = [], False
    for raw in r.stdout.decode("utf-8", "replace").splitlines():
        if raw.startswith("diff --git "):
            in_hunk = False  # the `--- a/…` / `+++ b/…` header follows; an added `++x` line does not
        elif raw.startswith("@@"):
            in_hunk = True
        elif in_hunk and raw.startswith("+"):
            s = raw[1:].rstrip()  # leading whitespace kept: an indent-only change is not "the same line" (R8)
            if len(s.strip()) > 3:
                lines.append(s)
    return lines


_MAIN_LINES = {}


def main_lines(repo, tgt, timeout=120):
    """(every line, every line of a .md file) in main's text blobs — right-stripped, longer than three
    characters — for C2's "content moved" and C5's "doc launched elsewhere": one `ls-tree -r` and
    one `cat-file --batch`, cached per main commit. A blob over MAIN_BLOB_MAX or with a NUL in
    its first 8 kB is skipped. None when git failed."""
    sha = out(repo, "rev-parse", "--verify", "-q", f"{tgt}^{{commit}}")
    key = (str(repo), sha)
    if not sha:
        return None
    if key in _MAIN_LINES:
        return _MAIN_LINES[key]
    r = git(repo, "ls-tree", "-r", "-z", "-l", sha)
    if r.returncode:
        return None
    blobs = []
    for item in r.stdout.split("\0"):
        meta, _, path = item.partition("\t")
        parts = meta.split()
        if len(parts) == 4 and parts[1] == "blob" and parts[3].isdigit() and int(parts[3]) <= MAIN_BLOB_MAX:
            blobs.append((parts[2], path.endswith(".md")))
    batch = git(repo, "cat-file", "--batch", input="".join(f"{s}\n" for s, _ in blobs).encode(),
                timeout=timeout, text=False)
    if batch.returncode:
        return None
    data, pos, every, md = batch.stdout, 0, set(), set()
    for _, is_md in blobs:
        nl = data.find(b"\n", pos)
        if nl < 0:
            return None
        head = data[pos:nl].split()
        if len(head) < 3 or not head[2].isdigit():
            return None  # "<sha> missing": the batch is out of step, so nothing after it is right
        size = int(head[2])
        body = data[nl + 1:nl + 1 + size]
        pos = nl + 1 + size + 1
        if b"\0" in body[:8000]:
            continue
        for line in body.decode("utf-8", "replace").splitlines():
            s = line.rstrip()
            if len(s.strip()) > 3:
                every.add(s)
                if is_md:
                    md.add(s)
    _MAIN_LINES.clear()  # one repo at a time: a run over 17 repos must not hold them all
    _MAIN_LINES[key] = (every, md)
    return every, md


def merge_adds(repo, tip, tgt):
    """The paths where merging the branch into main would change main — `git merge-tree
    --write-tree -X` (git ≥ 2.43; `--write-tree` 2.38, `-X` 2.43, per git's release notes; an
    older git prints merge-tree's usage and this is None, so neither C1 nor C2 fires there: safe,
    nothing reaped, but silent), a three-way merge in the object store that touches no ref, index
    or worktree — or None on any failure. [] means launching the branch is a no-op. The signal
    that tells position apart: the review's "second of two identical stanzas" (2026-09-24)
    passes cherry, line containment and the per-file test alike, and fails here (the build of
    2026-10-04 found it, docs/record/branch-reaping-2026-10-04.md section 6 "Built"). `-X ours`: a
    conflicting hunk is one main rewrote after taking the branch's patch (generalized-2, kids/
    start: production.yaml edited again since) — main's side is the newer word; a hunk main
    never touched merges cleanly and shows up here."""
    # git hands -X to no external driver, so a `merge=keel` doc (regatta's docs/) conflicted here and C1/C2 went
    # silent: the keel driver is swapped for merge-file's hunk-level --ours for this call (plan-header-merge review),
    # and so is list-merge's `traps` driver for the traps files (S6's landing review, probed)
    r = git(repo, "-c", "merge.keel.driver=git merge-file --ours %A %O %B",  # cq: git-floor an older git fails the call, read as no tree
            "-c", "merge.traps.driver=git merge-file --ours %A %O %B",
            "merge-tree", "--write-tree", "--no-messages", "-X", "ours", tgt, tip)
    tree = r.stdout.split("\n", 1)[0].strip() if r.returncode == 0 else ""
    if not re.fullmatch(r"[0-9a-f]{40,64}", tree):
        return None
    d = git(repo, "diff-tree", "-r", "--name-only", "-z", "--no-renames", "--ignore-submodules=none", f"{tgt}^{{tree}}", tree, text=False)
    if d.returncode:
        return None
    return [os.fsdecode(p) for p in d.stdout.split(b"\0") if p]   # as changed_paths() reads them


def share(lines, pool):
    return sum(1 for l in lines if l in pool) / len(lines) if lines else 1.0


def superseded(repo, b, tgt, anywhere=False, late=lambda: False):
    """C1 (and with `anywhere`, C2): the reason every tip's work is on main although the branch
    is not — or None. C1 needs four signals that agree: `git cherry` finds every commit's patch
    on main (no merge commits), carried() finds every line the branch adds on main at the same
    path, no changed file "differs" (each is identical on main, or main edited it since), and a
    three-way merge of the branch into main changes nothing (merge_adds). The design named three;
    the fourth was added at the build, when the first three called the review's "second of two
    identical stanzas" fixture superseded. A whitespace-only difference fails carried() and the
    merge both (R8). C2, weekly only (`bin/repos --branches --classify --reap`): every patch on
    main, MOVED_SHARE of the added lines anywhere in main's text, and the merge changes no path
    main still has — the branch's files were renamed or merged away, nothing else."""
    if not tgt or not b.tips:
        return None
    for tip in b.tips:
        if late():
            return None
        base = out(repo, "merge-base", tgt, tip)
        if not base or base == tip:
            return None
        counts = cherry_counts(repo, base, tip, tgt)
        if not counts or counts[0] != counts[1] or not counts[1]:
            return None
        if anywhere:
            pool = main_lines(repo, tgt)
            added = added_lines(repo, base, tip)
            if pool is None or added is None or share(added, pool[0]) < MOVED_SHARE:
                return None
            # The merge may differ from main only where main no longer has the path at all.
            # Without this, an edit main never took would pass on line containment; a conflict
            # (main rewrote the same lines, whitespace included) is C3's "launched, then edited".
            changed = merge_adds(repo, tip, tgt)
            still = tree_entries(repo, tgt, changed) if changed else {}
            if changed is None or still is None or still:
                return None
            continue
        if carried(repo, b.name, tip, tgt, late) != "every line it adds is on main":
            return None
        states = file_states(repo, base, tip, tgt)
        if states is None or "differs" in states.values():
            return None
        if merge_adds(repo, tip, tgt) != []:
            return None
    return ("superseded: patches on main, content moved" if anywhere
            else "superseded: every commit's patch and every added line are on main")


def last_asked(repo, base, tip):
    """The newest prompt a checkpoint commit quotes (`Prompt:` / `Prompts (oldest first):`
    then `> ` lines), or "" — what the branch was last asked to do, from git alone."""
    text = out(repo, "log", "-n", "30", "--format=%b%x1e", f"{base}..{tip}")
    for body in text.split("\x1e"):
        quoted, inside = [], False
        for line in body.splitlines():
            if re.match(r"^(?:Prompt|Prompts \(oldest first\)):\s*$", line):
                inside, quoted = True, []
            elif inside and line.startswith("> "):
                quoted.append(line[2:].strip())
            elif inside and line.strip():
                inside = False
        if quoted:
            return quoted[-1]
    return ""


CASES = {"C1": "superseded", "C2": "superseded, moved", "C3": "carried", "C4": "PR closed unmerged",
         "C5": "doc launched elsewhere", "C6": "abandoned", "C7": "live"}


def classify(repo, b, tgt, closed=None, now=None):
    """(case, facts) for one idle branch, by section 5's table — C7 (live) checked first, since
    nothing live is ever a candidate, then C1…C6 in order, the first that holds — except that a
    branch a carries pointer names is never C1/C2: the session start skips it, its carrier's
    `bin/pr carried` still has a PR to close, and one rule serves both reapers (review). `closed` maps
    branch → (number, closed date) of PRs closed unmerged (closed_prs()). Facts are what the
    weekly judge reads: patches on main, share of added lines on main, files missing on main,
    idle days, PR, carries pointer, last asked, and for C3–C6 whether `pickup archive --confirmed`
    would take the branch (`archive` proof/hint, `archivable` bool). Reads only; archive() is the caller's."""
    now = now or time.time()
    tip = b.local or b.remote
    base = out(repo, "merge-base", tgt, tip) if tgt and tip else ""
    facts = {"idle": int((now - (b.touched or b.when)) // 86400), "pr": b.pr, "carried": list(b.carried),
             "cherry": None, "share": None, "missing": None, "asked": last_asked(repo, base, tip) if base else ""}
    if b.live or now - (b.touched or b.when) < REAP_AFTER:
        return "C7", facts
    if not base:
        facts["archive"], facts["archivable"] = None, False
        return "C6", facts
    facts["base"] = base
    facts["cherry"] = cherry_counts(repo, base, tip, tgt)
    paths = changed_paths(repo, base, tip) or []
    on_main = tree_entries(repo, tgt, paths) if paths else {}
    facts["missing"] = None if on_main is None else sum(1 for p in paths if p not in on_main)
    pool = main_lines(repo, tgt)
    added = added_lines(repo, base, tip)
    if pool is not None and added is not None:
        facts["share"] = share(added, pool[0])
    all_patches = bool(facts["cherry"]) and facts["cherry"][0] == facts["cherry"][1] > 0
    if not b.carried and (b.superseded or (all_patches and superseded(repo, b, tgt))):
        return "C1", facts
    if not b.carried and all_patches and superseded(repo, b, tgt, anywhere=True):
        return "C2", facts
    raw_hint = carried(repo, b.name, tip, tgt)
    proof = archive_proof(repo, b, tgt, known={tip: raw_hint} if tip else None, now=now)
    facts["archive"], facts["archivable"] = proof, bool(proof)
    hint = raw_hint or ""
    if b.carried or hint.startswith("carried by ") or all_patches:
        facts["hint"] = hint if hint.startswith("carried by ") else (
            f"launched, then edited: {round(100 * (facts['share'] or 0))} % of its lines remain" if all_patches else "")
        return "C3", facts
    if closed and b.name in closed:
        facts["closed"] = closed[b.name]
        return "C4", facts
    if paths and all(p.endswith(".md") for p in paths) and facts["missing"] == len(paths) and pool is not None:
        md = added_lines(repo, base, tip, md_only=True)
        if md and share(md, pool[1]) >= DOC_SHARE:
            facts["doc_share"] = share(md, pool[1])
            return "C5", facts
    return "C6", facts


def classify_line(b, case, facts):
    """One line per idle branch for `bin/repos --branches --classify` and the weekly judge."""
    parts = []
    if facts.get("cherry"):
        parts.append(f"{facts['cherry'][0]}/{facts['cherry'][1]} patches on main")
    elif "cherry" in facts and facts["cherry"] is None and case != "C7" and facts.get("base"):
        parts.append("patches not compared (merge commits, or git failed)")
    if facts.get("share") is not None:
        parts.append(f"{round(100 * facts['share'])} % of lines anywhere on main")
    if facts.get("missing"):
        parts.append(f"{facts['missing']} file{'s' if facts['missing'] != 1 else ''} missing on main")
    if facts.get("hint"):
        parts.append(facts["hint"])
    if facts.get("closed"):
        parts.append(f"PR #{facts['closed'][0]} closed unmerged {facts['closed'][1]}")
    if facts.get("doc_share") is not None:
        parts.append(f"{round(100 * facts['doc_share'])} % of its lines in main's docs")
    if facts.get("carried"):
        parts.append("carries pointer: " + ", ".join(f"{c} ({how})" for c, how in facts["carried"]))
    parts.append(f"idle {facts['idle']} d")
    pr = facts.get("pr")
    parts.append(f"PR #{pr[0]}" if pr else "PR none")
    if facts.get("asked"):
        asked = facts["asked"]
        parts.append(f"last asked \"{asked[:100] + '…' if len(asked) > 100 else asked}\"")
    if case in ("C3", "C4", "C5", "C6"):
        parts.append(f"archive would take it ({facts['archive']})" if facts.get("archive")
                     else "set aside — archive would refuse")
    return f"{case} {CASES[case]} · {b.name} · " + ", ".join(parts)


def worktree_states(repo, main=None, deadline=None, known=None):
    """[(path, branch, state, why, tip)] for every claude/* worktree — young ones too, unlike
    survey() — for the indicator in VS Code's Repositories view (docs/record/landed-indicator-2026-09-29.md).
    state is "launched" (its branch is gone on GitHub, or recorded by bin/pr, and proved: sync.py
    removes it once nobody is in it), "probably" (its commits are on main but nothing removes it
    yet: never pushed, or its origin copy is still there; or only a hint says so — for a branch
    gone on GitHub, carried(): every line it adds is on main or another claude/* branch) or "wip".
    A worktree with uncommitted work is wip whatever its commits say. A branch gone on GitHub
    that the files cannot prove asks GitHub for a merged PR with exactly its tip (the home repo,
    2026-09-29: six such worktrees, all merged) — once; `known` is the last run's
    {branch: [tip, state, why]}, and a launched verdict for an unchanged tip is reused. None when
    the deadline cut it short — the caller keeps what it wrote last time."""
    repo = Path(repo).resolve()
    main = main or main_branch(repo)
    tgt = target(repo, main)
    late = lambda: deadline is not None and time.monotonic() > deadline  # noqa: E731
    track = dict(l.partition(" ")[::2] for l in out(
        repo, "for-each-ref", "--format=%(refname:short) %(upstream:track)", "refs/heads/claude/").splitlines())
    recorded = {}
    for line in launched_lines(repo):
        name, sha, via = parse_launched(line)
        if sha:
            recorded.setdefault(name, (sha, via))
    states, slug = [], None
    for path, name, gitdir in worktrees(repo)[1:]:
        if not name or not name.startswith("claude/") or name.endswith("-raw") or not path.is_dir():
            continue
        if late():
            return None
        state, why = "wip", "not on main"
        tip = out(repo, "rev-parse", "-q", "--verify", f"refs/heads/{name}")
        dirty = uncommitted(path)
        if dirty != 0:
            why = "uncommitted work" if dirty else "status unreadable"
        elif tip and committed_nothing(repo, name, tip):
            why = "nothing committed yet"
        elif tip and tgt:
            b = Branch(name)
            b.local = tip
            proof = prove(repo, b, tgt)
            rec = recorded.get(name)
            if rec and is_ancestor(repo, tip, rec[0]):
                state, why = "launched", f"recorded launched {rec[1]}"
            elif proof and track.get(name, "").strip() == "[gone]":
                state, why = "launched", f"merged on GitHub: {proof}"
            elif proof:
                state, why = "probably", f"{proof}, " + ("never pushed" if never_pushed(repo, name)
                                                         else "its GitHub copy is still there")
            elif track.get(name, "").strip() == "[gone]":
                why = "gone on GitHub, but commits after the merge"
                prev = (known or {}).get(name) or []
                # the persisted state (sync.py's worktree-states): `launched` from rename S3, both read
                if prev[:2] in ([tip, "landed"], [tip, "launched"]):
                    state, why = "launched", prev[2]
                elif not os.environ.get("CLAUDE_HOOK_NO_GITHUB") and not late():
                    if slug is None:
                        slug = common.repo_slug(out(repo, "remote", "get-url", "origin")) or ""
                    pr = common.merged_pr(slug, name, tip) if slug else None
                    if pr:
                        state, why = "launched", f"merged on GitHub: PR #{pr['number']} with this tip"
                if state == "wip":
                    hint = carried(repo, name, tip, tgt, late)
                    if hint:
                        state, why = "probably", f"gone on GitHub, {hint}"
            else:
                hint = probably(repo, b, tgt)
                if hint:
                    state, why = "probably", hint
        states.append((path, name, state, why, tip))
    if late():
        return None  # a carried() cut short reads as wip: keep the last write instead
    return states


def archive_ref(name, remote=False):
    return f"refs/archive/{'origin/' if remote else ''}{name}"


BASE_UNREAD_FOR = 60   # seconds a repo's unread answer stands: one start archives many, and each ask may wait 5 s
_base_unread = {}      # repo path -> until when GitHub's last missing answer to based_on stands


def based_on(repo, name):
    """Why the branch's copy on GitHub must stay now, or None: without it GitHub closes every open pull request
    based on it (a stacked one), and GitHub that did not say is never a no. A remote that is not GitHub has none."""
    slug = common.repo_slug(out(repo, "remote", "get-url", "origin"))
    if not slug:
        return None
    unread = "GitHub did not answer whether an open PR is based on it"
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB") or time.monotonic() < _base_unread.get(str(repo), 0):
        return unread
    st, prs = common.api("GET", f"/repos/{slug}/pulls?state=open&per_page=1&base={urllib.parse.quote(name, safe='')}",
                         timeout=5)
    if st != 200 or not isinstance(prs, list):
        _base_unread[str(repo)] = time.monotonic() + BASE_UNREAD_FOR
        return unread
    return f"open PR #{prs[0].get('number')} is based on it" if prs else None


def archive(repo, b, reason, now=None):
    """Move one branch out of every list, keeping it as a backup: first each tip to
    refs/archive/… (with the reason in its reflog and a line in the `archived` record), then —
    each pinned to the commit archived — the local branch (`branch -D`, which also clears its
    config) and its copy on origin (a push --delete under a lease; the pre-push guard refuses
    deletions from anyone else, hence GIT_PUSH_OK, on the owner's standing D5). Returns (ok, phrase).
    Nothing is removed until its backup exists; a tip that moved since the proof stops there.
    `ok` is None where nothing was touched because its copy on GitHub must stay (based_on): no failure, the
    next start looks again."""
    repo = Path(repo)
    held = based_on(repo, b.name) if b.remote else None
    if held:
        return None, f"{b.name}: kept, {held}"
    date = time.strftime("%Y-%m-%d", time.localtime(now or time.time()))
    records = []
    for sha, remote in ((b.local, False), (b.remote, True)):
        if not sha or (remote and sha == b.local):
            continue  # one ref when both tips are the same commit
        ref = archive_ref(b.name, remote)
        r = git(repo, "update-ref", "--create-reflog", "-m", f"archived: {reason}", ref, sha)
        if r.returncode:
            return False, f"{b.name}: not archived ({(r.stderr or '').strip()[:80]})"
        records.append(f"{date} {sha} {ref} {reason}")
    path = common_dir(repo) / "claude" / ARCHIVE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write("".join(f"{l}\n" for l in records))
    if b.local:
        if out(repo, "rev-parse", "-q", "--verify", f"refs/heads/{b.name}") != b.local:
            return False, f"{b.name}: archived, but the branch moved since the proof — kept"
        if git(repo, "branch", "-D", b.name).returncode:
            return False, f"{b.name}: archived, but the local branch could not be removed"
    if b.remote:
        r = git(repo, "push", "-q", f"--force-with-lease=refs/heads/{b.name}:{b.remote}", "origin",
                "--delete", b.name, env=dict(os.environ, GIT_PUSH_OK="1"), timeout=40)
        if r.returncode:
            return True, f"{b.name} (its GitHub copy kept: {(r.stderr or 'push failed').strip().splitlines()[-1][:60]})"
        git(repo, "update-ref", "-d", f"refs/remotes/origin/{b.name}")  # gone from VS Code without a fetch
    drop_intent(repo, b.name)
    return True, b.name


INTENT_REFS = ("refs/build-intent/", "refs/build-intent-origin/")


def drop_intent(repo, name):
    """A prepared build's saved intent goes with its archived branch (wharf-runs' landingready, overhead-s7 D2-C): the
    per-branch ref the preparation published to origin, deleted under a lease on what this clone knows of it (the
    owner's standing D5, as for the branch's own copy, hence GIT_PUSH_OK), then this clone's copies. Only where this
    clone published or adopted one, so archiving a branch that never prepared costs no network call. Best effort: a
    lease another host's newer write broke keeps origin's copy, and the clone's copies go either way (nothing archives
    the branch again to retry)."""
    if not name.startswith("claude/"):
        return
    known = [(ns, out(repo, "rev-parse", "-q", "--verify", ns + name)) for ns in INTENT_REFS]
    sha = next((v for _, v in known if v), "")
    if not sha:
        return
    git(repo, "push", "-q", f"--force-with-lease=refs/build-intent/{name}:{sha}", "origin",
        "--delete", f"refs/build-intent/{name}", env=dict(os.environ, GIT_PUSH_OK="1"), timeout=40)
    for ns, v in known:
        if v:
            git(repo, "update-ref", "-d", ns + name, v)


PINS_NAME = "pins"   # wharf-runs' landingready.PINS_NAME: `<date> <sha> <ref> <branch|->`, one line per pin and branch
PIN_RE = re.compile(r"refs/(?:build-intent|claude-accepted)/[0-9a-f]{40}")   # never refs/build-intent/claude/…
PIN_RECEIPTS = ("landing-ready.json", "strays-accepted.json")   # per git dir: landingready's receipt, pr's acceptance


def prune_pins(repo, now=None):
    """Drop each local source pin (wharf-runs' refs/build-intent/<sha>, pr's refs/claude-accepted/<tip>) ARCHIVE_TTL_DAYS
    after its `claude/pins` line's date, once nothing live names it: no receipt in any of the repo's git dirs holds its
    sha, and no line's branch is live here (refs/heads, origin's copy, or its archive, which this prune ages out).
    A pin no line records (made before the record, or its line lost) is dated today: it goes a week later, never
    stays for good (overhead-s7 D1-B, the owner's Save, 2026-11-17). A receipt that will not read keeps every pin.
    Returns how many pins went."""
    gd = common_dir(Path(repo))
    now = now or time.time()
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    cutoff = time.strftime("%Y-%m-%d", time.localtime(now - ARCHIVE_TTL_DAYS * 86400))
    # a listing that fails reads as no answer, never as no refs: every pin stays (out() would read it as nothing live)
    pins = git(repo, "for-each-ref", "--format=%(objectname) %(refname)", "refs/build-intent/", "refs/claude-accepted/")
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/", "refs/remotes/origin/", "refs/archive/")
    if pins.returncode or refs.returncode:
        return 0
    present = {}
    for line in pins.stdout.splitlines():
        sha, _, ref = line.partition(" ")
        if PIN_RE.fullmatch(ref):
            present[ref] = sha
    path = gd / "claude" / PINS_NAME
    if not present and not path.exists():
        return 0
    path.parent.mkdir(exist_ok=True)
    receipts = []
    for d in [gd, *sorted((gd / "worktrees").glob("*"))]:
        for name in PIN_RECEIPTS:
            f = d / "claude" / name
            try:
                receipts.append(f.read_text())
            except FileNotFoundError:
                continue
            except OSError:
                return 0
    live = set()
    for ref in refs.stdout.splitlines():
        for ns in ("refs/heads/", "refs/remotes/origin/", "refs/archive/origin/", "refs/archive/"):
            if ref.startswith(ns):
                live.add(ref[len(ns):])
                break
    pruned = 0
    with open(path, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        lines = [l for l in f.read().splitlines() if len(l.split()) == 4]
        by_ref = {}
        for l in lines:
            by_ref.setdefault(l.split()[2], []).append(l)
        for ref in present:
            if ref not in by_ref:
                by_ref[ref] = [f"{today} {ref.rsplit('/', 1)[-1]} {ref} -"]
        kept = []
        for ref, group in by_ref.items():
            expired = all(l.split()[0] <= cutoff for l in group)
            sha = ref.rsplit("/", 1)[-1]
            named = (any(sha in r for r in receipts)
                     or any(l.split()[3] != "-" and l.split()[3] in live for l in group))
            if ref in present:
                if expired and not named and not git(repo, "update-ref", "-d", ref, present[ref]).returncode:
                    pruned += 1
                    continue
            elif expired:
                continue   # gone already (deleted by hand): its line goes once it has aged out too
            kept += group
        if kept != lines:
            f.seek(0)
            f.truncate()
            f.write("".join(f"{l}\n" for l in kept))
    return pruned


def prune_archive(repo, now=None):
    """Delete each archive ref ARCHIVE_TTL_DAYS after its record's date — only if it still
    points at the recorded commit — and mark the line ` · pruned <date>`, so the record keeps
    answering "what happened to branch x" after the ref is gone. Returns how many. The archive's
    pass prunes the preparations' source pins after it (prune_pins), best effort."""
    try:
        return _prune_archive(repo, now)
    finally:
        try:
            prune_pins(repo, now)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass   # the next sync's pass tries again


def _prune_archive(repo, now=None):
    path = common_dir(Path(repo)) / "claude" / ARCHIVE_NAME
    lines = read_lines(path)
    if not lines:
        return 0
    today = time.strftime("%Y-%m-%d", time.localtime(now or time.time()))
    cutoff = time.strftime("%Y-%m-%d", time.localtime((now or time.time()) - ARCHIVE_TTL_DAYS * 86400))
    kept, pruned = [], 0
    for line in lines:
        parts = line.split(" ", 3)
        if len(parts) >= 3 and " · pruned " not in line and parts[0] <= cutoff:
            date, sha, ref = parts[:3]
            if out(repo, "rev-parse", "-q", "--verify", ref) == sha:
                git(repo, "update-ref", "-d", ref, sha)
                line += f" · pruned {today}"
                pruned += 1
            elif not out(repo, "rev-parse", "-q", "--verify", ref):
                line += f" · pruned {today}"  # already gone (restored, or removed by hand)
        kept.append(line)
    path.write_text("".join(f"{l}\n" for l in kept))
    return pruned


def review_line(b):
    """The one command the owner runs for a probably-launched branch (D6): its evidence, then carry on
    or archive with their confirmation. `pickup` is wharf-runs' (G3): its path when installed, else
    the bare name and the module it comes with."""
    p = common.tool("pickup")
    return f"{p} review {b.name}" if p else f"pickup review {b.name} (with wharf-runs installed)"


def describe(b, now, full=False):
    parts = [age(now - b.when)]
    if b.empty:
        reason = reap_reason(b)[0]
        parts.insert(0, "seed" if reason == EMPTY_NEVER else
                     "seed, nothing committed after it" if reason.startswith("seed") else "empty")
    if b.superseded:
        parts.insert(0, "superseded")
    if b.files is not None:
        parts.append(f"{b.files} file{'s' if b.files != 1 else ''}")
    parts += [f"{doc}: {phrase}" for doc, phrase in b.reviews]
    if b.uncommitted is None and b.vetoed:
        parts.append("worktree status unreadable")
    elif b.uncommitted:
        parts.append(f"worktree has {b.uncommitted} uncommitted file{'s' if b.uncommitted != 1 else ''}")
    if b.vetoed:
        parts.append(f"commits {b.vetoed}")
    if not b.checked:
        parts.append("unchecked")
    if b.pr:
        parts.append(f"PR #{b.pr[0]}" + ("" if b.pr[1] == "open" else f" {b.pr[1]}"))
    if b.carried:  # survey() clears this for a proved branch: the pointer matters only until then
        parts.append("carried by " + ", ".join(f"{c} ({how})" for c, how in b.carried) + ", not proved")
    if full:
        parts.insert(0, b.where + (f", worktree {b.worktree}" if b.worktree else ""))
    return f"{b.name} ({', '.join(parts)})"


def session_note(repo, done, maybe, pending, now=None, archived=(), pruned=0, reaped=(), superseded_=()):
    """(for the owner, for the model) — the SessionStart message and the context line, or (None,
    None) when there is nothing to say. `archived` are the names sync.py just archived, `done`
    what stays launched (a worktree still holds it). No paste for the owner any more (D4–D6): launched
    branches are archived by the hook; a probably-launched one comes with its review command.
    Capped at SESSION_NOTE_MAX per group; `bin/repos --branches` has the rest. `reaped` are (branch, reason, task) for the empty ones sync.py just archived — each
    seed's task said once, so the idea is seen before it goes (R5); `superseded_` the names it
    archived as C1."""
    now = now or time.time()
    if not done and not maybe and not pending and not archived and not pruned and not reaped and not superseded_:
        return None, None
    repo = Path(repo).resolve()
    lines, capped = [], False

    def cap(group):
        nonlocal capped
        shown = group[:SESSION_NOTE_MAX]
        capped |= len(group) > len(shown)
        return shown, (f" (+{len(group) - len(shown)} more)" if len(group) > len(shown) else "")

    unfinished = [b for b in done if b.evidence]
    if archived:
        names = list(archived)
        lines.append(f"archived {len(names)} launched (kept {ARCHIVE_TTL_DAYS} days, then pruned): "
                     + ", ".join(names[:SESSION_NOTE_MAX]) + (f" +{len(names) - SESSION_NOTE_MAX}" if len(names) > SESSION_NOTE_MAX else ""))
    if reaped:
        clip = lambda t: t if len(t) <= 100 else t[:99] + "…"  # noqa: E731
        lines.append(f"reaped {len(reaped)} empty (kept {ARCHIVE_TTL_DAYS} days, then pruned): " + " · ".join(
            f"{name} ({reason})" + (f" — \"{clip(task)}\"" if task else "") for name, reason, task in reaped[:SESSION_NOTE_MAX])
            + (f" +{len(reaped) - SESSION_NOTE_MAX} (bin/repos --branches)" if len(reaped) > SESSION_NOTE_MAX else ""))
    if superseded_:
        names = list(superseded_)
        lines.append(f"archived {len(names)} superseded — every patch and added line on main (kept "
                     f"{ARCHIVE_TTL_DAYS} days, then pruned): " + ", ".join(names[:SESSION_NOTE_MAX])
                     + (f" +{len(names) - SESSION_NOTE_MAX}" if len(names) > SESSION_NOTE_MAX else ""))
    if pruned:
        lines.append(f"pruned {pruned} archive{'s' if pruned != 1 else ''} older than {ARCHIVE_TTL_DAYS} days")
    if done:
        shown, more = cap(done)
        suffix = ""
        if unfinished:
            suffix += " · open items — " + "; ".join(
                f"{b.name}: {b.open_items[len('open items: '):]}" for b in unfinished[:SESSION_NOTE_MAX])
        lines.append(f"{len(done)} launched, archived once nothing holds it{more}: "
                     + " · ".join(describe(b, now) for b in shown) + suffix)
    if maybe:
        shown, more = cap(maybe)
        lines.append("probably launched — yours to review: " + " · ".join(
            f"{describe(b, now)} → {review_line(b)}" for b in shown) + more)
    if pending:
        shown, more = cap(pending)
        lines.append("not on main: " + " · ".join(describe(b, now) for b in shown) + more)
    if capped:
        lines.append("the rest: bin/repos --branches")
    user = f"🌿 {repo.name}: " + "\n   ".join(lines)
    names = lambda group: ", ".join(b.name for b in group[:SESSION_NOTE_MAX]) + (  # noqa: E731
        f" +{len(group) - SESSION_NOTE_MAX}" if len(group) > SESSION_NOTE_MAX else "")
    model = f"{repo.name} idle claude/* branches — " + "; ".join(
        [f"archived {len(archived)}"] * bool(archived) + [f"reaped {len(reaped)} empty"] * bool(reaped)
        + [f"archived {len(superseded_)} superseded"] * bool(superseded_) + [
            f"{label} {len(group)}: {names(group)}" for label, group in
            (("launched", done), ("launched but open items", unfinished), ("probably launched", maybe),
             ("not on main", pending)) if group]) + \
        (". Launched branches are archived by the hook; probably-launched ones are " + WHO + "'s to review "
         "with `pickup review` — never run `pickup archive --confirmed`, which records their confirmation.")
    return user, model


def report(repo, done, maybe, pending, now=None, with_repo=True):
    """The full listing for the CLI and the weekly digest."""
    now = now or time.time()
    repo = Path(repo).resolve()
    lines = []
    finished = lambda b: f" · {b.open_items}"  # noqa: E731 — always a phrase, "not checked" included
    if done:
        lines.append(f"  launched ({len(done)}) — archived at the next session start once nothing holds them:")
        for b in done:
            lines.append(f"    {describe(b, now, full=True)} — {b.proof}{finished(b)}")
    if maybe:
        lines.append(f"  probably launched ({len(maybe)}) — {WHO}'s to review:")
        for b in maybe:
            lines.append(f"    {describe(b, now, full=True)} — {b.superseded or b.proof}{finished(b)}")
            if b.superseded:
                lines.append("      C1: archived at the next session start in this repo")
            else:
                lines.append(f"      {review_line(b)}")
    if pending:
        lines.append(f"  not on main ({len(pending)}):")
        for b in pending:
            if b.empty:
                reason, task, ttl, _ = reap_reason(b)
                lines.append(f"    {describe(b, now, full=True)} — {reason}, reaped after {ttl // 86400} days idle"
                             + (f": \"{task}\"" if task else ""))
            else:
                lines.append(f"    {describe(b, now, full=True)}")
    live = [l.split(" ", 3) for l in read_lines(common_dir(repo) / "claude" / ARCHIVE_NAME) if " · pruned " not in l]
    live = [a for a in live if len(a) == 4 and out(repo, "rev-parse", "-q", "--verify", a[2]) == a[1]]
    if live:
        lines.append(f"  archived ({len(live)}) — pruned {ARCHIVE_TTL_DAYS} days after the date; restore with the line shown:")
        for date, sha, ref, reason in live:
            name = re.sub(r"^refs/archive/(?:origin/)?", "", ref)
            lines.append(f"    {name} ({date}, {reason}) → git -C {shlex.quote(str(repo))} branch {shlex.quote(name)} {ref}")
    if not lines:
        lines.append("  no idle claude/* branches")
    return "\n".join(lines)


def open_prs(repo, timeout=5, strict=False):
    """{branch: (number, state, title)} for the repo's open pull requests, one request, or {}
    when there is no token, no GitHub remote, or CLAUDE_HOOK_NO_GITHUB is set (the tests).
    `strict`: None instead of {} whenever GitHub did not answer — a reaper must tell "no PR"
    from "not asked" (docs/record/branch-reaping-2026-10-04.md E2: no answer, no reap)."""
    miss = None if strict else {}
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        return miss
    slug = common.repo_slug(out(repo, "remote", "get-url", "origin"))
    tok = common.token() if slug else None
    if not tok:
        return miss
    st, prs = common.api("GET", f"/repos/{slug}/pulls?state=open&per_page=100", tok=tok, timeout=timeout)
    if st != 200 or not isinstance(prs, list) or (strict and len(prs) >= 100):
        return miss  # a full page may hide more: "cannot tell" is never "no PR" to a reaper
    return {pr["head"]["ref"]: (pr["number"], pr["state"], pr.get("title") or "", pr.get("updated_at") or "")
            for pr in prs if pr.get("head")}


def closed_prs(repo, timeout=10):
    """{branch: (number, closed date)} for pull requests closed WITHOUT merging (C4), the newest
    100; {} offline or under CLAUDE_HOOK_NO_GITHUB."""
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        return {}
    slug = common.repo_slug(out(repo, "remote", "get-url", "origin"))
    tok = common.token() if slug else None
    if not tok:
        return {}
    st, prs = common.api("GET", f"/repos/{slug}/pulls?state=closed&per_page=100&sort=updated&direction=desc",
                         tok=tok, timeout=timeout)
    if st != 200 or not isinstance(prs, list):
        return {}
    return {pr["head"]["ref"]: (pr["number"], (pr.get("closed_at") or "")[:10])
            for pr in prs if pr.get("head") and not pr.get("merged_at")}


def reap_guard(b, prs):
    """Why a branch with a GitHub copy may not be reaped now, or None. `prs` is open_prs(strict)
    — None when GitHub did not answer: skip this start, say nothing. An open PR not titled `WIP:`
    is a /finish in flight (`bin/pr ready` renames it). A never-pushed branch has no PR and
    reaps offline (E2)."""
    if not b.remote:
        return None
    if prs is None:
        return "GitHub did not answer whether it has a PR"
    pr = prs.get(b.name)
    if pr and not (pr[2] if len(pr) > 2 else "").startswith("WIP:"):
        return f"its PR #{pr[0]} is no longer WIP: — a /finish may be under way"
    return None

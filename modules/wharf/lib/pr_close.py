"""pr_close — close a pull request shown obsolete, and never anything else.

Implements `pr close <N> --reason TEXT [--superseded-by M] [--dry-run]`, and the close of what a
verified landing says it supersedes (`pr merge`, `pr carried --launched-via M`).

The obsolescence rule. #N is closed only when every guard and at least one proof hold.

Guards (each fails closed):
  - #N is an open pull request from a `claude/*` branch of this repository, never a fork's;
  - `--reason` holds text: it is posted as it stands, as the closing comment;
  - `origin/<base>` and #N's branch were fetched just now, and origin's branch stands at the head GitHub names, then
    and again right before the comment;
  - git's worktree listing reads, and in no worktree here that holds #N's branch (a bisect's too, and a detached one
    whose session lock names it, or names none where that branch is the last it left, by a checkout or a rebase, or it
    last went to origin's copy of it, or it stands on top of a head the base does not hold, or where nothing says which
    it left and it stands on #N's work) does another session hold a live lock, a rebase stand half done, or a file stay
    uncommitted;
  - the local copy of the branch, if any, and the head of such a detached worktree have no commit that neither #N's head nor
    `origin/<base>` holds, nor #M's head where P2 holds too;
  - #N, read again right before the comment, is still open at the same head on the same base.
Proofs:
  - P1, its work is on the base: the head is an ancestor of `origin/<base>`, `branches.prove()` holds
    (every file it changes, against each merge base, reads the same there), or both have one tree;
  - P2, a merged landing took it whole: #M (`--superseded-by M`), merged into #N's base, says
    `Supersedes #N`, `Replaces #N` or `Closes #N` on a line of its own (a colon and a final period
    allowed, LF or CRLF), in its body or a commit message, and #N's head is an ancestor of #M's. A
    commit #N gained after #M took it breaks the ancestry, so it stays open.
A hint is no proof: a mention inside a sentence, a `Carries:` line, an equal patch-id, a commit time.

Only the worktrees and locks of the caller's own clone are read; work in another clone, on this host or another,
shows by its pushes alone.
Nothing here merges, or deletes a branch or a worktree.

Exit codes: 0 closed (or would be, with --dry-run); 2 not now (usage, no token, no GitHub, a failed API
call, git that did not answer, a head that moved meanwhile); 3 refused: it stands until something
changes; 1 an uncaught error only.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import branches
import common
from pr_rerun import ApiWait, GitStall, _api_list, _read_comments, git_run, primary_checkout

CLOSE_WAIT_RC = 2
CLOSE_REFUSED_RC = 3
USAGE = "usage: pr close <N> --reason TEXT [--superseded-by M] [--dry-run]"
OPTIONS = ("--reason", "--superseded-by", "--dry-run")
SUPERSEDES_RE = re.compile(
    r"^[ \t]*(?:supersedes|replaces|closes):?[ \t]+#([0-9]{1,10})[ \t]*(?:\.[ \t]*)?\r?$", re.IGNORECASE | re.MULTILINE
)
Link = Callable[[str, dict], str]


class Refused(Exception):
    """A guard does not hold, or no proof does: the pull request stays open."""


def pr_ref(slug: str, n: int, what: str = "pull request") -> str:
    """#N as the link a reply may quote (libexec/pr's pr_link), where only its number is known."""
    return f"[{slug.split('/')[-1]}#{n} ({what})](https://github.com/{slug}/pull/{n})"


def superseded_numbers(text: str) -> set[int]:
    """The numbers TEXT supersedes, each said on a line of its own."""
    return {int(m.group(1)) for m in SUPERSEDES_RE.finditer(text)}


def _pull(slug: str, n: int, tok: str) -> dict[str, Any] | None:
    """Pull request N, or None where GitHub has none by that number (an issue's reads 404 too)."""
    st, body = common.api("GET", f"/repos/{slug}/pulls/{n}", tok=tok)
    if st == 404:
        return None
    if st != 200 or not isinstance(body, dict):
        raise ApiWait(f"{pr_ref(slug, n)} could not be read (HTTP {st})")
    return body


def _commit_messages(slug: str, m: dict[str, Any], n: int, tok: str) -> str:
    """The commit messages of pull request M, number N; Refused where GitHub lists only some (250 at most)."""
    rows = _api_list(slug, f"pulls/{n}/commits", tok)
    if len(rows) < (m.get("commits") or 0):
        raise Refused(f"GitHub lists {len(rows)} of the {m['commits']} commits of {pr_ref(slug, n)}, so only its body can say it")
    return "\n".join(str((c.get("commit") or {}).get("message") or "") for c in rows)


def _shape(p: dict[str, Any]) -> tuple[Any, ...]:
    """What must not change between the judgement and the close."""
    head, base = p.get("head") or {}, p.get("base") or {}
    return p.get("state"), (head.get("repo") or {}).get("full_name"), head.get("ref"), head.get("sha"), base.get("ref")


def _eligible(slug: str, n: int, p: dict[str, Any]) -> tuple[str, str, str]:
    """(branch, head sha, base) of a pull request this verb may close at all."""
    state, repo, ref, sha, base = _shape(p)
    if state != "open":
        raise Refused(f"it is not open ({state})")
    if str(repo or "").lower() != slug.lower():   # the origin URL's letter case need not be GitHub's
        raise Refused(f"it comes from a fork, {repo or 'one that is gone'}, or {slug} was renamed since origin was set")
    if not str(ref or "").startswith("claude/"):
        raise Refused(f"its branch {ref} is not a claude/* branch")
    if not re.fullmatch(r"[0-9a-f]{40}", str(sha or "")) or not base:
        raise ApiWait("its head or base is unreadable")
    return str(ref), str(sha), str(base)


def _is_ancestor(primary: str, commit: str, of: str) -> bool:
    r = git_run(primary, "merge-base", "--is-ancestor", commit, of, timeout=60)
    if r.returncode not in (0, 1):
        raise GitStall(f"ancestry of {commit[:12]} did not read: {r.stderr.strip()[:200]}")
    return r.returncode == 0


def _fetch(primary: str, sha: str, *refspecs: str) -> None:
    """Fetch REFSPECS, moving no other tracking ref, and prove SHA is here."""
    # no maintenance: git 2.54 deletes a worktree record that does not read there, before _local_guard() asks for it
    f = git_run(primary, "fetch", "-q", "--no-auto-maintenance", "--no-tags", "--refmap=", "origin", *refspecs, timeout=180)
    if f.returncode:
        raise GitStall(f"the fetch failed: {(f.stderr or f.stdout).strip()[:200]}")
    if git_run(primary, "cat-file", "-e", f"{sha}^{{commit}}", timeout=60).returncode:
        raise GitStall(f"head {sha[:12]} is not on origin yet")


def _at_origin(primary: str, ref: str, sha: str) -> None:
    """Raise ApiWait unless origin's REF stands at SHA: GitHub's API may name a head a push has just moved."""
    r = git_run(primary, "ls-remote", "origin", f"refs/heads/{ref}", timeout=60)
    if r.returncode:
        raise GitStall(f"origin's {ref} did not read: {r.stderr.strip()[:200]}")
    tip = next((row.split("\t")[0] for row in r.stdout.splitlines() if row.endswith(f"\trefs/heads/{ref}")), "")
    if tip != sha:
        raise ApiWait(f"origin's {ref} stands at {tip[:12] or 'nothing'}, and GitHub names {sha[:12]}")


def _tree(primary: str, commit: str) -> str:
    r = git_run(primary, "rev-parse", "--verify", "-q", f"{commit}^{{tree}}", timeout=60)
    if r.returncode or not r.stdout.strip():
        raise GitStall(f"the tree of {commit} did not read")
    return r.stdout.strip()


def _on_base(primary: str, ref: str, sha: str, tgt: str, base: str) -> str | None:
    """P1: why the head's work is on TGT, or None."""
    if _is_ancestor(primary, sha, tgt):
        return f"its head is on {base}"
    b = branches.Branch(ref)
    b.remote = sha
    proof = branches.prove(primary, b, tgt)
    if proof:   # its words name main, whatever branch it was asked about
        return re.sub(r"\b(on|against) main\b", lambda w: f"{w[1]} {base}", str(proof))
    # prove() answers None where git did not answer too: ask what it asked, so that is a wait and never a refusal
    fork = git_run(primary, "merge-base", "--all", tgt, sha, timeout=60)
    if fork.returncode not in (0, 1):
        raise GitStall(f"the fork point of {sha[:12]} did not read")
    if fork.returncode == 0:
        changed = [branches.changed_paths(primary, at, sha) for at in fork.stdout.split()]
        paths = None if None in changed else sorted(set().union(*changed))
        ours, theirs = (None if paths is None else branches.tree_entries(primary, t, paths) for t in (sha, tgt))
        if paths is None or ours is None or theirs is None:
            raise GitStall(f"the files {sha[:12]} changes did not read")
        if all(ours.get(f) == theirs.get(f) for f in paths):
            return f"every changed file identical on {base}"
    return f"its tree is {base}'s own" if _tree(primary, sha) == _tree(primary, tgt) else None


def _superseded(slug: str, tok: str, primary: str, n: int, sha: str, base: str, by: int, link: Link) -> tuple[str, str]:
    """P2: (the proof that merged #BY took head SHA whole, #BY's own head); Refused names what is missing."""
    m = _pull(slug, by, tok) if by != n else None
    it = link(slug, m) if m else pr_ref(slug, by)
    if m is None or not m.get("merged_at"):
        raise Refused(f"its work is not on {base}, and {it} is not another, merged pull request")
    if (m.get("base") or {}).get("ref") != base:
        raise Refused(f"its work is not on {base}, and {it} did not merge into {base}")
    if n not in superseded_numbers(str(m.get("body") or "")) \
            and n not in superseded_numbers(_commit_messages(slug, m, by, tok)):
        raise Refused(f"its work is not on {base}, and {it} has no line `Supersedes #{n}` of its own")
    m_sha = str((m.get("head") or {}).get("sha") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", m_sha):
        raise ApiWait(f"the head of {it} is unreadable")
    _fetch(primary, m_sha, f"refs/pull/{by}/head")
    if not _is_ancestor(primary, sha, m_sha):
        raise Refused(f"{it} says it supersedes it but did not take its head {sha[:12]}")
    return f"superseded by merged {it}, which took its head", m_sha


def _lock(gitdir: Path, now: float) -> tuple[bool, str]:
    """(is another session's lock live in this worktree, the branch it names). A handed-over one is live, whoever's: its
    next session is due."""
    try:
        owner = json.loads((gitdir / "claude" / common.OWNER_FILE).read_text())
        handed = owner.get("handover")   # when it was, while `seen` keeps the time before it (common.hand_over_lock)
        fresh = now - max(float(owner.get("seen") or 0), float(handed or 0)) < common.OWNER_TTL
        session, branch = None if handed else owner.get("session"), str(owner.get("branch") or "")
    except FileNotFoundError:
        return False, ""
    except (OSError, ValueError, TypeError, AttributeError, RecursionError) as e:
        raise GitStall(f"the session lock in {gitdir} did not read ({type(e).__name__})") from e
    return fresh and (not session or session != os.environ.get("CLAUDE_CODE_SESSION_ID")), branch


def _rebased(gitdir: Path) -> set[str]:
    """The branches being rebased here. git lists that worktree as detached meanwhile."""
    found = set()
    for step in ("rebase-merge", "rebase-apply"):
        try:
            head = (gitdir / step / "head-name").read_text().strip()
        except (FileNotFoundError, NotADirectoryError):
            continue
        if head.startswith("refs/heads/"):   # else "detached HEAD"
            found.add(head[len("refs/heads/"):])
    return found


def _left(primary: str, gitdir: Path) -> tuple[str, str, set[str]]:
    """What git's record of a detached worktree's moves says: the branch it was on last or "", where its newest checkout
    went, and the commits it stood at then and before each rebase since that branch; where it never checked anything out,
    where it was made. A rebase of a detached HEAD, or one that was quit, writes no end, so none is told from another.
    Its session's next write leaves the lock naming none."""
    r = git_run(primary, f"--git-dir={gitdir}", "log", "-g", "--format=%H %gs", "HEAD", timeout=60)
    if r.returncode:
        raise GitStall(f"the moves of {gitdir} did not read: {r.stderr.strip()[:200]}")
    moves = [row.partition(" ")[::2] for row in r.stdout.splitlines()]   # newest first
    went, stood = "", set()
    for i, (at, why) in enumerate(moves):
        if re.match(r"(rebase|pull)\b[^(]*\(start\): ", why):
            stood.update(older for older, _ in moves[i + 1:i + 2])
        if m := re.match(r"checkout: moving from (\S+) to (\S+)", why):
            if not went:
                went = m[2]
                stood.add(at)
            if not re.fullmatch(r"[0-9a-f]{40,64}", m[1]):   # a full hash is no branch
                return m[1], went, stood
    if moves and not went:   # made detached: a rebase or an amend since would else leave no trace of what it was made at
        stood.add(moves[-1][0])
    return "", went, stood


def _head(primary: str, gitdir: Path, path: Path) -> str:
    at = git_run(primary, f"--git-dir={gitdir}", "rev-parse", "--verify", "-q", "HEAD", timeout=60).stdout.strip()
    if not at:
        raise GitStall(f"the head of {path} did not read")
    return at


def _elsewhere(primary: str, path: Path, gitdir: Path, held: str, ref: str, sha: str, local: str, tgt: str) -> bool:
    """Is this detached worktree some other branch's? HELD is the branch its lock names. Where nothing names one, it is
    #N's if it stands on #N's work: an unknown is never read as another branch's."""
    if _bisecting(gitdir, ref):
        return False
    named = held or next(iter(_rebased(gitdir)), "")
    if named:
        return named != ref
    left, went, stood = _left(primary, gitdir)
    at = _head(primary, gitdir, path)
    # before LEFT: it may have come here from another. Origin's copy counts by name, as origin may have moved past AT
    if left == ref or went in (ref, f"origin/{ref}") or at == sha or stood & {sha, local}:
        return False
    # work on top of a head the base lacks is #N's, however it got back there: a hash or HEAD~1 names no branch
    if _is_ancestor(primary, sha, at) and not _is_ancestor(primary, sha, tgt):
        return False
    if left:
        return True
    return _is_ancestor(primary, at, tgt) or not (_is_ancestor(primary, at, sha) or _is_ancestor(primary, sha, at))


def _bisecting(gitdir: Path, ref: str) -> bool:
    """Is REF the branch a bisect here returns to? git lists that worktree as detached meanwhile."""
    try:
        return (gitdir / "BISECT_START").read_text().strip() in (ref, f"refs/heads/{ref}")
    except FileNotFoundError:
        return False


def _local_guard(primary: str, ref: str, sha: str, tgt: str, took: str, now: float) -> None:
    """Raise Refused where this host holds work on REF that closing #N would leave behind. TOOK is the head of the merged
    #M that took #N, or "": what it holds is not left behind."""
    def kept(commit: str) -> bool:
        return any(_is_ancestor(primary, commit, of) for of in (sha, tgt, took) if of)

    r = git_run(primary, "for-each-ref", "--format=%(objectname) %(refname)", f"refs/heads/{ref}", timeout=60)
    if r.returncode or r.stderr.strip():   # git warns of a broken ref and exits 0
        raise GitStall(f"the local {ref} did not read: {r.stderr.strip()[:200]}")
    # the pattern also matches every branch below the name
    local = next((row.split(" ")[0] for row in r.stdout.splitlines() if row.endswith(f" refs/heads/{ref}")), "")
    for path, name, gitdir in branches.worktrees(primary, strict=True):
        if ref in _rebased(gitdir):
            raise Refused(f"a rebase of {ref} stands half done in {path}")
        if name not in (ref, None):
            continue
        foreign, held = _lock(gitdir, now)
        if name is None and _elsewhere(primary, path, gitdir, held, ref, sha, local, tgt):
            continue
        if foreign:
            raise Refused(f"another session holds its worktree {path}")
        dirt = branches.uncommitted(path)
        if path.is_dir():   # one that lost its .git file is read as the checkout around it, and clean
            at = git_run(str(path), "rev-parse", "--absolute-git-dir", timeout=60).stdout.strip()
            dirt = dirt if at and Path(at).resolve() == gitdir.resolve() else None
        if dirt is None:
            raise GitStall(f"the status of {path} did not read")
        if dirt:
            raise Refused(f"its worktree {path} holds {dirt} uncommitted path(s)")
        if name is None:
            at = _head(primary, gitdir, path)
            if not kept(at):
                raise Refused(f"its worktree {path}, off the branch, holds commits its head {sha[:12]} lacks")
    if local and not kept(local):
        raise Refused(f"the local {ref} ({local[:12]}) holds commits its head {sha[:12]} lacks")


def _judged_close(
    slug: str, tok: str, n: int, p: dict[str, Any], primary: str, reason: str, by: int | None, dry: bool, link: Link
) -> tuple[int, str]:
    ref, sha, base = _eligible(slug, n, p)
    tgt = f"refs/remotes/origin/{base}"
    _fetch(primary, sha, f"+refs/heads/{base}:{tgt}", f"refs/heads/{ref}")
    _at_origin(primary, ref, sha)
    proof, took = _on_base(primary, ref, sha, tgt, base), ""
    if by is not None:
        try:   # with P1 too: a worktree at #M's own head stands on #N's work, and the guard asks who holds it
            taken, took = _superseded(slug, tok, primary, n, sha, base, by, link)
            proof = proof or taken
        except Refused:
            if not proof:
                raise
    if not proof:
        raise Refused(f"its work is not on {base}; a merged pull request that took it is named with --superseded-by M")
    _local_guard(primary, ref, sha, tgt, took, time.time())
    label = link(slug, p)
    if dry:
        return 0, f"{label} — would close ({proof}); {ref} stays"
    said = any(str(c.get("body") or "").strip() == reason.strip() for c in _read_comments(slug, n, tok))
    _at_origin(primary, ref, sha)
    again = _pull(slug, n, tok)   # last, with only the writes after it
    if again is None or _shape(again) != _shape(p):
        raise ApiWait("it changed while it was judged")
    if not said:   # else a try that failed left it
        st, _ = common.api("POST", f"/repos/{slug}/issues/{n}/comments", {"body": reason}, tok=tok)
        if st != 201:
            raise ApiWait(f"the closing comment could not be posted (HTTP {st})")
    st, done = common.api("PATCH", f"/repos/{slug}/pulls/{n}", {"state": "closed"}, tok=tok)
    if st != 200:   # GitHub may have closed it all the same
        try:
            done = _pull(slug, n, tok)
        except ApiWait:
            done = None
    if not isinstance(done, dict) or done.get("state") != "closed":
        raise ApiWait(f"the comment is posted but the close failed (HTTP {st})")
    return 0, f"{label} — closed ({proof}); {ref} stays" + ("; a comment with this text stood there already" if said else "")


def close_one(
    slug: str, tok: str, n: int, primary: str, reason: str, link: Link, by: int | None = None, dry: bool = False
) -> tuple[int, str]:
    """Judge #N by the rule above and, unless DRY, close it with REASON. (exit code, one line)."""
    label = pr_ref(slug, n)
    try:
        p = _pull(slug, n, tok)
        if p is None:
            raise Refused("no such pull request")
        label = link(slug, p)
        return _judged_close(slug, tok, n, p, primary, reason, by, dry, link)
    except Refused as e:
        return CLOSE_REFUSED_RC, f"{label} — refused: {e}"
    except (ApiWait, GitStall, OSError, ValueError) as e:   # ValueError: a path or an answer git gave that does not decode
        return CLOSE_WAIT_RC, f"{label} — not now: {e}"


def close_superseded(slug: str, tok: str, merged: dict[str, Any], by: int, link: Link, cwd: str = ".",
                     closed: set[int] | None = None) -> list[str]:
    """After #BY's verified landing: close each pull request it says it supersedes, through every guard and proof of
    `pr close`. One line for each still open; a number that is an issue's or a closed pull request's is passed over.
    CLOSED gets the number of each it closed."""
    lines: list[str] = []
    said = superseded_numbers(str(merged.get("body") or ""))
    try:
        said |= superseded_numbers(_commit_messages(slug, merged, by, tok))
    except (ApiWait, Refused) as e:
        lines.append(f"Supersedes: the commit messages of {pr_ref(slug, by, 'this landing')} did not read, "
                     f"its body alone was judged ({e})")
    for n in sorted(said - {by}):
        try:
            p = _pull(slug, n, tok)
            if p is None or p.get("state") != "open":
                continue
            primary = primary_checkout(cwd)
        except (ApiWait, GitStall) as e:
            lines.append(f"Supersedes: {pr_ref(slug, n)} — not now: {e}")
            continue
        # its first words are the ones lighthouse's bug desk follows a closed fix by (ops_land.py's relink)
        reason = f"Launched via #{by}, which merged and says it supersedes this one. This close deletes no branch."
        code, line = close_one(slug, tok, n, primary, reason, link, by=by)
        lines.append("Supersedes: " + line)
        if not code and closed is not None:
            closed.add(n)
    return lines


def _number(text: str) -> int | None:
    m = re.fullmatch(r"#?([0-9]{1,10})", text)
    return int(m.group(1)) or None if m else None


def close_cli(args: list[str], slug: str, tok: str, link: Link, cwd: str = ".") -> int:
    """`pr close <N> --reason TEXT [--superseded-by M] [--dry-run]`."""
    reason, by, dry, pos, rest, bad = "", None, False, [], list(args[1:]), ""
    while rest and not bad:
        flag, eq, val = rest.pop(0).partition("=")
        if flag in ("--reason", "--superseded-by"):
            if not eq:
                val = rest.pop(0) if rest else ""
                if val.partition("=")[0] in OPTIONS:   # the text was left out; `--reason=TEXT` posts such a one
                    bad = f"{flag} needs a value, and the next word is {val.partition('=')[0]}"
                    break
            if flag == "--reason":
                reason = val
            else:
                by = _number(val)
                bad = "" if by else "--superseded-by needs a pull request's number"
        elif flag == "--dry-run" and not eq:
            dry = True
        elif flag.startswith("-"):
            bad = f"unknown option {flag}"
        else:
            pos.append(flag + eq + val)
    n = _number(pos[0]) if len(pos) == 1 else None
    if not bad and n and not reason.strip():
        bad = "--reason needs text: it is the closing comment"
    if bad or not n:
        print(f"pr close: {bad or 'one pull request number'}\n{USAGE}", file=sys.stderr)
        return CLOSE_WAIT_RC
    try:
        primary = primary_checkout(cwd)
    except GitStall as e:
        print(f"pr close: #{n} — not now: {e}", file=sys.stderr)
        return CLOSE_WAIT_RC
    code, line = close_one(slug, tok, n, primary, reason, link, by=by, dry=dry)
    print(f"pr close: {line}")
    return code

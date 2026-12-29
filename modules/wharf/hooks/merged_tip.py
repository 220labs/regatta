"""Merged, and GitHub held this tip: its word on many clean claude/* worktrees in one question.

sync.py's worktree pass (tend_worktrees) removes a worktree whose branch reads `[gone]`. A merge made with
the automerge workflow's own token leaves the head branch on GitHub, so its worktree never read that and
piled up until the count alone slowed every hook and scan. This file answers for the ones merged at exactly
the commit they stand on, a small part of a pile (65 of one Mac's 673 on 2026-12-22), and for the ones merged at
another commit than their own (327 there):

  proof(name, tip)   Stage 1, exact: a merged pull request from this branch into main whose head is exactly `tip`, GitHub's
                     branch at that same commit now, and no open pull request from the branch or based on it. For a branch
                     that reads `[gone]` (the merge deleted it), GitHub's branch still absent instead.

Every commit the worktree holds is then in the merged PR, which GitHub keeps, so removing the worktree loses
none; the local branch stays too.

  proof(name, tip, history=True)   and where that PR's head is another commit, still GitHub's branch (or the
                     branch is gone): Stage 2, `tip` among the newest such PR's last 100 commits, or a commit a
                     force-push of it replaced (its last 50). GitHub held that commit, so nothing unsent is in
                     it; a commit made since is in no list and keeps its worktree. HEADS_BATCH PRs a request,
                     counted in `stats`. The pass leaves the branch: it goes, 7 days in the archive, once it reads
                     `[gone]`, or once it is idle and the branch report proves it on main by its files.

One GraphQL request asks about BATCH branches, in the pass's own order from the one it stands at, because a
request per kept worktree at every session start would eat the pass's 20 s (50 branches took 1.4 s,
2026-12-22): every branch origin has and every `[gone]` one together, whoever asks. An error or no answer
proves nothing and ends that stage's asking for this pass: every doubt keeps the worktree.

  here(…)            that proof for a worktree nobody attends.
  left(…)            the same for one whose lock or queued prompt names a session that still runs, though the
                     registry shows it standing elsewhere: a long-lived session keeps its id in every worktree
                     it ever wrote in. Safe only because the proof leaves nothing to lose, and while nothing
                     shows anyone here (its docstring lists what is asked). Exact only, never Stage 2.
  process_in(path)   whether a process of this login stands in a worktree, for sync's drop(): every removal
                     asks it, whatever proved it. torn(gitdir) likewise: a lock or prompt queue that does not
                     read names nobody, so it is no word that nobody is here.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

BATCH = 50
HEADS_BATCH = 25   # pull requests in one Stage 2 request, each with up to 150 commits
ASK_TIMEOUT = 10   # seconds for one batch, of either stage
NOT_ASKED = "GitHub was not asked"
UNREAD = "GitHub's answer did not read"
CWDS_TIMEOUT = 10  # seconds for lsof (0.9 s for 1220 processes, 2026-12-22)
CWDS_FRESH = 3     # seconds one reading stands for: a shell opened during a pass must be seen before a removal
PRS = ("(headRefName: $h{0}, states: [OPEN, MERGED], last: 20) "
       "{{ pageInfo {{ hasPreviousPage }} nodes {{ id number state headRefOid baseRefName isCrossRepository }} }} "
       "s{0}: pullRequests(baseRefName: $h{0}, states: OPEN, first: 1) {{ nodes {{ number }} }}")
HEADS = ("query($ids: [ID!]!) { nodes(ids: $ids) { ... on PullRequest { id headRefOid "
         "commits(last: 100) { pageInfo { hasPreviousPage } nodes { commit { oid } } } "
         "timelineItems(itemTypes: [HEAD_REF_FORCE_PUSHED_EVENT], last: 50) { pageInfo { hasPreviousPage } "
         "nodes { ... on HeadRefForcePushedEvent { beforeCommit { oid } } } } } } }")


def process_cwds(timeout: float = CWDS_TIMEOUT) -> Optional[List[str]]:
    """The working directory of every process of this login, or None when they could not be read. Another
    login's are not visible without root, nor is a Linux process that hides its own (an agent, never a
    shell). This process's own must be in the answer, or the reading is not believed."""
    if Path("/proc/self/cwd").exists():
        found = []
        for p in Path("/proc").glob("[0-9]*"):
            try:
                if p.stat().st_uid == os.getuid():
                    found.append(os.readlink(p / "cwd"))
            except OSError:  # it ended meanwhile, or hides its cwd
                continue
    else:
        lsof = shutil.which("lsof") or "/usr/sbin/lsof"
        try:
            # -b: no call that can block on a mount that does not answer. Not subprocess.run: past its timeout
            # that waits for the killed child without a bound.
            p = subprocess.Popen([lsof, "-w", "-b", "-a", "-u", str(os.getuid()), "-d", "cwd", "-Fn"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError:
            return None
        try:
            raw, _ = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            return None
        found = [l[1:] for l in os.fsdecode(raw).splitlines() if l.startswith("n")]
    try:
        return found if os.path.realpath(os.getcwd()) in found else None
    except OSError:
        return None


_cwds = {}   # {"at": time.monotonic(), "cwds": the last reading}


def process_in(path: Path) -> Optional[bool]:
    """Whether a process of this login stands in `path`, None when that could not be read. One reading serves
    CWDS_FRESH seconds; compared as text (resolving each could block on a mount) and without case (a Mac's disk)."""
    if not _cwds or time.monotonic() - _cwds["at"] > CWDS_FRESH:
        _cwds.update(cwds=process_cwds(), at=time.monotonic())
    if _cwds["cwds"] is None:
        return None
    top = os.path.realpath(path).casefold()
    cwds = [re.sub(r" \(deleted\)$", "", c).casefold() for c in _cwds["cwds"]]
    return any(c == top or c.startswith(top + os.sep) for c in cwds)


def used(gitdir: Path, now: float) -> bool:
    """Whether a worktree's lock or prompt queue (a prompt typed in it joins that at once) was touched within
    the lock's own OWNER_TTL, or could not be looked at."""
    import branches  # noqa: E402 — sync.py has put hooks/ on the path
    for f in ("owner.json", "prompts.json"):
        try:
            if now - (gitdir / "claude" / f).stat().st_mtime < branches.LOCK_TTL:
                return True
        except FileNotFoundError:
            continue
        except OSError:
            return True
    return False


def torn(gitdir: Path) -> bool:
    """Whether a worktree's lock or prompt queue is there and does not read. sync's attended() takes one for no
    lock, so that uncommitted work under it is still rescued; a removal must not."""
    for f, kind in (("owner.json", dict), ("prompts.json", list)):
        try:
            if not isinstance(json.loads((gitdir / "claude" / f).read_text()), kind):
                return True
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            return True
    return False


def summary(stats: dict) -> str:
    """`--worktrees`' last line, of a Pass's `stats`."""
    return (f"GitHub Stage 2: {stats['requests']} request(s), max {stats['slowest']:.1f} s; {stats['commit']} by commit, "
            f"{stats['beforeCommit']} by beforeCommit, {stats['missed']} merged but in no list"
            + (f"; stopped: {stats['stopped']}" if stats["stopped"] else ""))


class Pass:
    """One worktree pass's answers. `order`: the branch names it walks, in its order; `deadline`: its
    time.monotonic() end, past which nothing more is asked; `gone`: the branches whose upstream reads `[gone]`."""

    def __init__(self, repo: Path, main: str, order: List[str], deadline: float, gone: Set[str]):
        self.repo, self.main, self.order, self.deadline, self.gone = repo, main, order, deadline, gone
        self.answers: Dict[str, Optional[dict]] = {}
        self.heads: Dict[str, Optional[dict]] = {}   # Stage 2's answers, by pull request id
        self.stopped = None         # why nothing more is asked in this pass
        self.heads_stopped = None   # the same for Stage 2 alone: Stage 1 goes on without it
        self.late = False      # a worktree went unjudged for want of time: the walk stops there, not past it
        self.requests, self.slowest = 0, 0.0   # Stage 2's
        self.found = {"commit": 0, "beforeCommit": 0, "missed": 0}
        self._tips = self._origin = None

    @property
    def stats(self) -> dict:
        """What Stage 2 asked and found, for summary()."""
        return dict(self.found, requests=self.requests, slowest=self.slowest, stopped=self.heads_stopped)

    def tips(self) -> Tuple[Dict[str, str], Dict[str, str]]:
        """({branch: local tip}, {branch: origin's tip as last fetched}) of the claude/* branches."""
        if self._tips is None:
            import branches  # noqa: E402 — sync.py has put hooks/ on the path
            local, origin = {}, {}
            for line in branches.out(self.repo, "for-each-ref", "--format=%(refname) %(objectname)",
                                     "refs/heads/claude/", "refs/remotes/origin/claude/").splitlines():
                ref, _, sha = line.partition(" ")
                if ref.startswith("refs/heads/"):
                    local[ref[len("refs/heads/"):]] = sha
                else:
                    origin[ref[len("refs/remotes/origin/"):]] = sha
            self._tips = local, origin
        return self._tips

    def _slug_tok(self) -> Tuple[Optional[str], Optional[str]]:
        """origin's owner/repo and a token, read once a pass; no token where GitHub is not to be asked."""
        if self._origin is None:
            import common  # noqa: E402
            slug = None if os.environ.get("CLAUDE_HOOK_NO_GITHUB") else common.repo_slug(
                subprocess.run(["git", "-C", str(self.repo), "remote", "get-url", "origin"],
                               capture_output=True, text=True, timeout=30).stdout.strip())
            self._origin = slug, common.token() if slug else None
        return self._origin

    def _next(self, name: str) -> List[str]:
        """The walk's branches after `name`."""
        return [n for n in self.order[self.order.index(name) if name in self.order else 0:] if n != name]

    def _ask(self, name: str) -> None:
        """Ask GitHub about `name` and the next branches of the walk that could be proved."""
        import common  # noqa: E402
        slug, tok = self._slug_tok()
        if not tok:
            self.stopped = NOT_ASKED
            return
        local, origin = self.tips()

        def fits(n: str) -> bool:
            return (n in self.gone or n in origin) and not n.endswith("-raw")   # sync judges no -raw
        names = [name] + [n for n in self._next(name) if n not in self.answers and local.get(n) and fits(n)][:BATCH - 1]
        owner, _, repo = slug.partition("/")
        query = ("query($owner: String!, $repo: String!"
                 + "".join(f", $h{i}: String!, $r{i}: String!" for i in range(len(names)))
                 + ") { repository(owner: $owner, name: $repo) { "
                 + " ".join(f"r{i}: ref(qualifiedName: $r{i}) {{ target {{ oid }} }} p{i}: pullRequests"
                            + PRS.format(i) for i in range(len(names))) + " } }")
        ask = {"owner": owner, "repo": repo}
        for i, n in enumerate(names):
            ask[f"h{i}"], ask[f"r{i}"] = n, f"refs/heads/{n}"
        st, res = common.api("POST", "/graphql", {"query": query, "variables": ask}, tok=tok, timeout=ASK_TIMEOUT)
        got = ((res.get("data") or {}).get("repository") if isinstance(res, dict) else None)
        # A partial answer comes with `errors`, and its null ref would read as "deleted": none of it is used
        if st != 200 or not isinstance(got, dict) or res.get("errors"):
            self.stopped = "GitHub did not answer"
            return
        for i, n in enumerate(names):
            self.answers[n] = {"ref": got.get(f"r{i}"), "prs": got.get(f"p{i}"), "stacked": got.get(f"s{i}")}

    def _ask_heads(self, name: str, pr: dict) -> None:
        """Stage 2: ask for the commits of `pr`, and of the pull requests the walk's next branches already
        answered for would ask about."""
        import common  # noqa: E402
        ids, local = [pr["id"]], self.tips()[0]
        for n in self._next(name):
            if len(ids) >= HEADS_BATCH:
                break
            other = self._judge(n, local.get(n), True)[2] if self.answers.get(n) else None
            if other and other["id"] not in self.heads and other["id"] not in ids:
                ids.append(other["id"])
        began = time.monotonic()
        st, res = common.api("POST", "/graphql", {"query": HEADS, "variables": {"ids": ids}},
                             tok=self._slug_tok()[1], timeout=ASK_TIMEOUT)
        self.requests, self.slowest = self.requests + 1, max(self.slowest, time.monotonic() - began)
        got = ((res.get("data") or {}).get("nodes") if isinstance(res, dict) else None)
        if st != 200 or not isinstance(got, list) or res.get("errors"):
            self.heads_stopped = "GitHub did not answer"
            return
        self.heads.update(dict.fromkeys(ids))
        self.heads.update({p["id"]: p for p in got if isinstance(p, dict) and p.get("id") in ids})

    def _judge(self, name: str, tip: Optional[str], history: bool) -> Tuple[Optional[str], Optional[str], Optional[dict]]:
        """Stage 1's answer on `name`: (proof, None, None), (None, why not, None), or with `history` (None, None,
        the pull request whose commits Stage 2 looks for `tip` in)."""
        want = None if name in self.gone else tip
        ref = self.answers[name]["ref"]
        try:
            now = ref["target"]["oid"] if ref else None
            prs = self.answers[name]["prs"]["nodes"]
            cut = self.answers[name]["prs"]["pageInfo"]["hasPreviousPage"] is not False
            opened = [p["number"] for p in prs if p["state"] == "OPEN"]
            stacked = [p["number"] for p in self.answers[name]["stacked"]["nodes"]]
            merged = sorted((p for p in prs if p["state"] == "MERGED" and p["baseRefName"] == self.main
                             and p["isCrossRepository"] is False), key=lambda p: p["number"])
            exact = [p["number"] for p in merged if p["headRefOid"] == tip]
            newest = merged[-1] if history and merged and merged[-1]["id"] and merged[-1]["headRefOid"] else None
        except (KeyError, TypeError):
            return None, UNREAD, None
        if now is None and name not in self.gone:
            return None, "GitHub has no such branch now", None
        if newest and now != (None if name in self.gone else newest["headRefOid"]):
            newest = None
        if now != want and not newest:   # still at origin's copy: it is the worktree that differs
            ahead = now == self.tips()[1].get(name)
            return None, "origin's copy is at another commit" if ahead else "GitHub's branch has moved on", None
        if opened:
            return None, f"PR #{opened[0]} from it is open", None
        if stacked:   # its branch must stay on GitHub (branches.based_on), and so does its worktree
            return None, f"open PR #{stacked[0]} is based on it", None
        if cut:   # an open one may be in the part that did not come
            return None, "it has more pull requests than GitHub listed", None
        if exact and now == want:
            return f"PR #{exact[-1]} merged with this tip", None, None
        return None, None if newest else f"no PR merged into {self.main} at this tip", newest

    def _held(self, pr: dict, tip: str) -> Tuple[Optional[str], Optional[str]]:
        """Stage 2's answer on `tip`, as proof()'s."""
        node, number = self.heads[pr["id"]], pr["number"]
        try:
            if node["headRefOid"] != pr["headRefOid"]:
                return None, UNREAD
            # An event whose commit GitHub no longer has names none; a listed tip is proof in a cut list too
            commits = {(n.get("commit") or {}).get("oid") for n in node["commits"]["nodes"] if n}
            before = {(n.get("beforeCommit") or {}).get("oid") for n in node["timelineItems"]["nodes"] if n}
            by = "commit" if tip in commits else "beforeCommit" if tip in before else None
            cut = not by and any(node[k]["pageInfo"]["hasPreviousPage"] is not False for k in ("commits", "timelineItems"))
        except (KeyError, TypeError, AttributeError):
            return None, UNREAD
        self.found[by or "missed"] += 1
        if by:
            return f"PR #{number} merged, held this tip ({by})", None
        return None, f"PR #{number} merged, tip not in its lists" + (" (GitHub cut them)" if cut else "")

    def _out_of_time(self) -> Optional[str]:
        if time.monotonic() > self.deadline:
            self.late = True
            return "out of time to ask GitHub"
        return None

    def proof(self, name: str, tip: str, history: bool = False) -> Tuple[Optional[str], Optional[str]]:
        """(proof, None), or (None, why it is not proved). `history`: Stage 2 too."""
        there = self.tips()[1].get(name)
        if not tip or (name not in self.gone and (not there or there != tip and not history)):
            return None, "origin's copy is at another commit"
        if name not in self.answers:
            self.stopped = self.stopped or self._out_of_time()
            if not self.stopped:
                self._ask(name)
            if name not in self.answers:
                return None, self.stopped
        proof, why, pr = self._judge(name, tip, history)
        if not pr:
            return proof, why
        if pr["id"] not in self.heads:
            self.heads_stopped = self.heads_stopped or self._out_of_time()
            if not self.heads_stopped:
                self._ask_heads(name, pr)
            if pr["id"] not in self.heads:
                return None, f"PR #{pr['number']} merged at another commit: {self.heads_stopped}"
        return self._held(pr, tip)

    def here(self, path: Path, name: str, history: bool = False) -> Tuple[Optional[str], Optional[str]]:
        """proof() for the commit a worktree stands on."""
        import branches  # noqa: E402
        return self.proof(name, branches.out(path, "rev-parse", "HEAD"), history)

    def left(self, path: Path, name: str, gitdir: Path, now: float) -> Tuple[Optional[str], Optional[str]]:
        """here(), for a worktree whose session runs elsewhere (the caller read the registry: no session stands
        in it). Also asked: the lock and the prompt queue unused for 2 h, and nothing uncommitted. Cheapest
        first; drop() asks again for whoever came since."""
        import branches  # noqa: E402
        if used(gitdir, now):
            return None, "used within 2 h"
        proof, why = self.here(path, name)
        if not proof:
            return None, why
        if branches.uncommitted(path) != 0:
            return None, "merged, but it holds uncommitted files"
        return proof, None

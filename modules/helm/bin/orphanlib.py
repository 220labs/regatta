"""Held orphans, the rule (held-orphans-steps S1): an open `hold` PR no live queue entry speaks for, judged on one
snapshot of its repo that was read whole, or not judged at all.

    gather(repo, reads, deadline)   a whole Snapshot, or the Unread that names the input and why
    classify(snapshot)              one Row a candidate, from the snapshot alone

This file reads nothing itself: each name in INPUTS has one reader, in orphan_reads.py, which returns its value or
raises. A new input is one name here, one Snapshot field, one reader and its row in the suite's fault table. Nothing
here writes a queue entry, a PR or a card; `helm orphans` prints what classify says. Python 3.9, stdlib only.
"""
import time
from dataclasses import dataclass
from typing import NamedTuple, Optional

import adoptlib

HOLD = "hold"
BRANCHES = "claude/"


class Guard(NamedTuple):
    fence: Optional[str]   # "confidential", "guarded", or None: the repo's rows may name it


class Entry(NamedTuple):
    branch: str
    state: str
    said: str   # how a finished one ended (landed, cancelled, …), "" where it does not say
    at: float   # its newest stamp


class PR(NamedTuple):
    number: int
    branch: str
    sha: str
    labels: tuple
    opened: float


# In reading order. The queue goes before the PRs: a landing that ends between the two leaves its PR off the later list,
# where the other order would show that PR beside a finished entry. A job put between the two is missed until the next
# pass. A type in a tuple is a tuple of them.
INPUTS = {"guard": Guard, "queue": (Entry,), "prs": (PR,)}


@dataclass(frozen=True)
class Snapshot:
    repo: str   # its registry key
    at: float   # when the last input was read
    guard: Guard
    queue: tuple
    prs: tuple


class Unread(adoptlib.Unread):
    """An input that did not read, by name: nothing that rests on it is judged. WHY never names a repo or a branch, as
    a fenced repo's is printed too. gather adds the repo, and its guard once that was read."""

    def __init__(self, name, why):
        super().__init__("%s: %s" % (name, why))
        self.input, self.why = name, why
        self.repo = self.guard = None


class Row(NamedTuple):
    repo: str
    number: int
    branch: str
    sha: str
    age: float   # seconds since the PR was opened
    entry: Optional[str]   # its newest entry's state, None with no entry
    why: str   # why no live entry speaks for it
    fence: Optional[str]


def whole(value, kind):
    """True when VALUE has the shape INPUTS says, each member of a tuple too."""
    if isinstance(kind, tuple):
        return type(value) is tuple and all(isinstance(x, kind) for x in value)
    return isinstance(value, kind)


def read(name, reads, repo, deadline):
    """Input NAME of REPO through its reader: the one wrapper every read goes through. Raises Unread for a reader that is
    missing, raises, returns another shape or answers past DEADLINE."""
    if time.time() >= deadline:
        raise Unread(name, "no time left to read it")
    try:
        value = reads[name](repo, deadline)
    except adoptlib.Unread as e:
        raise Unread(name, getattr(e, "why", None) or str(e)) from e
    except Exception as e:   # noqa: BLE001  # cq: broad-except any fault of a reader is its input unread, never a pass
        raise Unread(name, type(e).__name__) from e   # the type alone: a message may hold a path or a branch
    if time.time() >= deadline:
        raise Unread(name, "it answered past the deadline")
    if not whole(value, INPUTS[name]):
        raise Unread(name, "its reader returned a wrong %s" % type(value).__name__)
    return value


def gather(repo, reads, deadline, known=None):
    """REPO's Snapshot with every input read, or the Unread of the first that did not. KNOWN: what `read` gave of REPO
    already, {name: value}."""
    got = dict(known or {})
    for name in INPUTS:
        try:
            if name not in got:
                got[name] = read(name, reads, repo, deadline)
        except Unread as e:
            e.repo, e.guard = repo, got.get("guard")
            return e
    return Snapshot(repo=repo, at=time.time(), **got)


def classify(snapshot):
    """One Row a candidate, by PR number: an open `hold` PR from a claude/ branch none of whose entries is live."""
    live, last = set(), {}
    for e in snapshot.queue:
        if e.state in adoptlib.OPEN_STATES:
            live.add(e.branch)
        elif e.branch not in last or e.at >= last[e.branch].at:
            last[e.branch] = e
    rows = []
    for pr in sorted(snapshot.prs):
        if HOLD not in pr.labels or not pr.branch.startswith(BRANCHES) or pr.branch in live:
            continue
        e = last.get(pr.branch)
        why = "no queue entry" if e is None else "its last entry is %s%s" % (e.state, " (%s)" % e.said if e.said else "")
        rows.append(Row(snapshot.repo, pr.number, pr.branch, pr.sha, max(0, snapshot.at - pr.opened),
                        e.state if e else None, why, snapshot.guard.fence))
    return tuple(rows)


# ---- the report -------------------------------------------------------------------------------------------

def public(row):
    """ROW as the report shows it: a confidential or guarded repo's by its age, its entry's state and its mark alone."""
    if row.fence:
        return {"fence": row.fence, "age_s": int(row.age), "entry": row.entry}
    return {"repo": row.repo, "pr": row.number, "branch": row.branch, "head": row.sha, "age_s": int(row.age),
            "entry": row.entry, "why": row.why}


def public_unread(u):
    """An unread repo as the report shows it: named only where its guard was read and lets it be."""
    out = {"input": u.input, "why": u.why}
    if u.guard and not u.guard.fence:
        return dict(out, repo=u.repo)
    return dict(out, fence=u.guard.fence if u.guard else "unknown")


def age_said(s):
    return "%d d" % (s // 86400) if s >= 2 * 86400 else "%d h" % (s // 3600) if s >= 7200 else "%d min" % (s // 60)


def report(results, skipped=0, unreached=0):
    """What `helm orphans` says of RESULTS, gather's answer for each repo: {"rows", "unread", "read", "skipped",
    "unreached", "lines"}. SKIPPED: the repos cloned here that the registry gives no GitHub address. UNREACHED: the
    confidential scopes whose queue has no store here, where a spawn on an open repo may sit unseen."""
    unread = [public_unread(r) for r in results if isinstance(r, Unread)]
    shots = [r for r in results if not isinstance(r, Unread)]
    rows = [public(row) for s in shots for row in classify(s)]
    lines = []
    for r in rows:
        if "fence" in r:
            lines.append("a %s repo's PR: opened %s ago, %s" % (
                r["fence"], age_said(r["age_s"]), "its last entry is %s" % r["entry"] if r["entry"] else "no queue entry"))
        else:
            lines.append("%s #%d %s: opened %s ago, %s" % (r["repo"], r["pr"], r["branch"], age_said(r["age_s"]), r["why"]))
    for u in unread:
        who = u.get("repo") or ("a repo" if u["fence"] == "unknown" else "a %s repo" % u["fence"])
        lines.append("%s: unread, none of its PRs judged (%s: %s)" % (who, u["input"], u["why"]))
    lines.append("orphans: %d hold PR(s) with no live queue entry in %d repo(s) read; %d repo(s) unread%s" % (
        len(rows), len(shots), len(unread), "; %d not on GitHub" % skipped if skipped else ""))
    if unreached:
        lines.append("orphans: %d confidential scope(s) queue where this host does not read: a build of an open repo put "
                     "there is not seen" % unreached)
    return {"rows": rows, "unread": unread, "read": len(shots), "skipped": skipped, "unreached": unreached, "lines": lines}

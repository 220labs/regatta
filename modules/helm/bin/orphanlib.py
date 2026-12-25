"""Held orphans, the rule (held-orphans-steps S1, S6, S7): an open `hold` PR no live queue entry speaks for, judged on one
snapshot of its repo that was read whole, or not judged at all.

    gather(repo, reads, deadline)   a whole Snapshot, or the Unread that names the input and why
    classify(snapshot)              one Row a candidate, from the snapshot alone

An input is the repo's or, by OF_BRANCH, one branch's own. The first that does not read stops the repo; the second is
kept in the snapshot as its Unread, and stops that branch's row alone.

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


class Mirror(NamedTuple):
    base: str   # main's commit there


class Head(NamedTuple):
    at: float   # when the head GitHub names was committed


class Item(NamedTuple):
    doc: str
    n: int   # 3 of D3
    title: str
    said: bool   # its Answer box holds words
    waits: bool   # open, reopened or held by keel: the owner has it
    retired: bool   # a later `Void.` took its answer back
    pick: str   # what keel reads in its answer: a letter, "recommended" or "set A + C"; "" for none it can read


class Docs(NamedTuple):
    items: tuple   # each Item of the docs the head added or changed since it left main, by doc and place


# In reading order. The queue goes before the PRs: a landing that ends between the two leaves its PR off the later list,
# where the other order would show that PR beside a finished entry. A job put between the two is missed until the next
# pass. A type in a tuple is a tuple of them.
INPUTS = {"guard": Guard, "queue": (Entry,), "prs": (PR,), "mirror": Mirror, "head": Head, "docs": Docs}
OF_BRANCH = ("head", "docs")   # read for each candidate


@dataclass(frozen=True)
class Snapshot:
    repo: str   # its registry key
    at: float   # when the last input was read
    guard: Guard
    queue: tuple
    prs: tuple
    mirror: Mirror
    head: tuple   # (PR number, Head or its Unread) of each candidate
    docs: tuple   # (PR number, Docs or its Unread, the head's own where that did not read)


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
    kind: str   # "unread" where an input of the branch did not read, "waits-on-owner" with an item open, else "read"
    input: Optional[str]   # that input's name, None on a row that read
    because: str   # and why it did not read, "" on a row that read
    waits: Optional[int]   # how many items of its docs wait for the owner; None on an unread row
    age: Optional[float]   # its head's, in seconds; None where the head did not read
    entry: Optional[str]   # its newest entry's state, None with no entry
    why: str   # why no live entry speaks for it
    fence: Optional[str]


def whole(value, kind):
    """True when VALUE has the shape INPUTS says, each member of a tuple too."""
    if isinstance(kind, tuple):
        return type(value) is tuple and all(isinstance(x, kind) for x in value)
    return isinstance(value, kind)


def read(name, reads, repo, deadline, *of):
    """Input NAME of REPO through its reader: the one wrapper every read goes through. OF: the PR and the mirror, for an
    input of one branch. Raises Unread for a reader that is missing, raises, returns another shape or answers past
    DEADLINE."""
    if time.time() >= deadline:
        raise Unread(name, "no time left to read it")
    try:
        value = reads[name](repo, deadline, *of)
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
    """REPO's Snapshot with every input of the repo read, or the Unread of the first that did not. A candidate's own
    input that did not read is its Unread there. KNOWN: what `read` gave of REPO already, {name: value}."""
    got = dict(known or {})
    for name in INPUTS:
        try:
            if name not in got and name not in OF_BRANCH:
                got[name] = read(name, reads, repo, deadline)
        except Unread as e:
            e.repo, e.guard = repo, got.get("guard")
            return e
    own = {name: [] for name in OF_BRANCH}
    for pr in candidates(got["queue"], got["prs"]):
        value = None
        for name in OF_BRANCH:   # past the first that did not read, the next is not asked for: it stands for both
            if not isinstance(value, Unread):
                try:
                    value = read(name, reads, repo, deadline, pr, got["mirror"])
                except Unread as e:
                    value = e
            own[name].append((pr.number, value))
    return Snapshot(repo=repo, at=time.time(), **got, **{name: tuple(rows) for name, rows in own.items()})


def candidates(queue, prs):
    """The open `hold` PRs from a claude/ branch none of whose entries is live, by number."""
    live = {e.branch for e in queue if e.state in adoptlib.OPEN_STATES}
    return tuple(pr for pr in sorted(prs)
                 if HOLD in pr.labels and pr.branch.startswith(BRANCHES) and pr.branch not in live)


def classify(snapshot):
    """One Row a candidate, by PR number."""
    last, heads, docs = {}, dict(snapshot.head), dict(snapshot.docs)
    for e in snapshot.queue:
        if e.branch not in last or e.at >= last[e.branch].at:
            last[e.branch] = e
    rows = []
    for pr in candidates(snapshot.queue, snapshot.prs):
        e, head, doc = last.get(pr.branch), heads[pr.number], docs[pr.number]
        torn = next((x for x in (head, doc) if isinstance(x, Unread)), None)
        waits = None if torn else sum(i.waits for i in doc.items)
        age = None if isinstance(head, Unread) else max(0, snapshot.at - head.at)
        why = "no queue entry" if e is None else "its last entry is %s%s" % (e.state, " (%s)" % e.said if e.said else "")
        rows.append(Row(snapshot.repo, pr.number, pr.branch, pr.sha, *(
            ("unread", torn.input, torn.why) if torn else ("waits-on-owner" if waits else "read", None, "")),
                        waits, age, e.state if e else None, why, snapshot.guard.fence))
    return tuple(rows)


# ---- the report -------------------------------------------------------------------------------------------

def public(row):
    """ROW as the report shows it: a confidential or guarded repo's by its class, its age, its entry's state and its mark
    alone. The age is the head's, None where that did not read."""
    age = None if row.age is None else int(row.age)
    if row.fence:
        return {"fence": row.fence, "class": row.kind, "age_s": age, "entry": row.entry}
    return {"repo": row.repo, "pr": row.number, "branch": row.branch, "head": row.sha, "class": row.kind,
            "input": row.input, "because": row.because, "open": row.waits, "age_s": age, "entry": row.entry, "why": row.why}


def public_unread(u):
    """An unread repo as the report shows it: named only where its guard was read and lets it be."""
    out = {"input": u.input, "why": u.why}
    if u.guard and not u.guard.fence:
        return dict(out, repo=u.repo)
    return dict(out, fence=u.guard.fence if u.guard else "unknown")


def age_said(s):
    if s is None:
        return "head's age not read"
    return "head %s old" % ("%d d" % (s // 86400) if s >= 2 * 86400 else "%d h" % (s // 3600) if s >= 7200 else "%d min" % (s // 60))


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
            lines.append("a %s repo's PR: %s; %s, %s" % (r["fence"], r["class"], age_said(r["age_s"]),
                                                         "its last entry is %s" % r["entry"] if r["entry"] else "no queue entry"))
        else:
            more = "%s: %s" % (r["input"], r["because"]) if r["input"] else "%d open" % r["open"] if r["open"] else ""
            lines.append("%s #%d %s: %s%s; %s, %s" % (r["repo"], r["pr"], r["branch"], r["class"],
                                                      " (%s)" % more if more else "", age_said(r["age_s"]), r["why"]))
    for u in unread:
        who = u.get("repo") or ("a repo" if u["fence"] == "unknown" else "a %s repo" % u["fence"])
        lines.append("%s: unread, none of its PRs judged (%s: %s)" % (who, u["input"], u["why"]))
    lines.append("orphans: %d hold PR(s) with no live queue entry in %d repo(s) read; %d repo(s) unread%s" % (
        len(rows), len(shots), len(unread), "; %d not on GitHub" % skipped if skipped else ""))
    for kind, said in (("waits-on-owner", "with a question open for the owner"), ("unread", "unread, each by its own branch")):
        n = sum(r["class"] == kind for r in rows)
        if n:
            lines.append("orphans: %d of these PR(s) %s" % (n, said))
    if unreached:
        lines.append("orphans: %d confidential scope(s) queue where this host does not read: a build of an open repo put "
                     "there is not seen" % unreached)
    return {"rows": rows, "unread": unread, "read": len(shots), "skipped": skipped, "unreached": unreached, "lines": lines}

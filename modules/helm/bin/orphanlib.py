"""Held orphans, the rule (held-orphans-steps S1, S3, S6–S8): an open `hold` PR no live queue entry speaks for, judged
on one snapshot of its repo that was read whole, or not judged at all.

    gather(repo, reads, deadline)   a whole Snapshot, or the Unread that names the input and why
    classify(snapshot)              one Row a candidate, with its class, from the snapshot alone
    report(results, …, overlap)     what `helm orphans` says; OVERLAP adds a hint to a finished row, and no input to it

An input is the repo's or, by OF_BRANCH, one branch's own. The first that does not read stops the repo; the second is
kept in the snapshot as its Unread, and stops that branch's row alone.

This file reads nothing itself: each name in INPUTS has one reader, in orphan_reads.py, which returns its value or
raises. A new input is one name here, one Snapshot field, one reader and its row in the suite's fault table. Nothing
here writes a queue entry, a PR or a card; `helm orphans` prints what classify says. Python 3.9, stdlib only.
"""
import re
import time
from dataclasses import dataclass
from typing import NamedTuple, Optional, Union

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
    owner_hold: str = ""   # "lander-hold", or a "hold" no note in its body explains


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
    fix_round: bool   # the branch's brief holds the section build-review's park writes


# In reading order. The queue goes before the PRs: a landing that ends between the two leaves its PR off the later list,
# where the other order would show that PR beside a finished entry. A job put between the two is missed until the next
# pass. A type in a tuple is a tuple of them.
INPUTS = {"guard": Guard, "queue": (Entry,), "prs": (PR,), "mirror": Mirror, "head": Head, "docs": Docs}
OF_BRANCH = ("head", "docs")   # read for each candidate

# What a letter means for the branch in the two items build-review generates: its CAP_ANSWERS (A one more fix round, B
# split and redo, C stop here) and REDESIGN_LETTERS (A split, B continue, C land). The suite binds both, and PARK_HEAD.
STOPS = {("cap-park", "B"), ("cap-park", "C"), ("redesign", "A")}
RUNS = {("cap-park", "A"), ("redesign", "B"), ("redesign", "C")}
PARK_RE = re.compile(r"(?m)^#{2,3} Build fix round\b")   # build-review's PARK_HEAD, a hash deeper in a stopped landing's brief
CLASSES = ("unread", "waits-on-owner", "retired", "run-owed", "answered", "unowned")   # the first that holds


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
        self.shared = False   # True: the pass reads it once for every repo here, so its fault is the host's
        self.asked = True     # False: raised before its reader was asked, so it says nothing of what other repos share
        self.cut = False      # True: the pass ran out of time on it, so it says nothing of the repo (sweep sets it)


class Row(NamedTuple):
    repo: str
    number: int
    branch: str
    sha: str
    kind: str   # one of CLASSES
    input: Optional[str]   # the failing input's name on an unread row, None on a row that read
    because: str   # why it has that class, or why its input did not read
    answer: str   # the standing own answer(s), "" with none
    waits: Optional[int]   # how many items of its docs wait for the owner; None on an unread row
    age: Optional[float]   # its head's, in seconds; None where the head did not read
    entry: Optional[str]   # its newest entry's state, None with no entry
    why: str   # why no live entry speaks for it
    fence: Optional[str]
    owner_hold: str   # its PR's; it changes no class


class Overlap(NamedTuple):
    """How much of a branch's own work stands on main, or in the later open PR that itself adds more of it. A hint in
    words: no class, no exit code and no card rests on it."""
    where: Union[str, int]   # "main", or a later open PR's number
    lines: int   # how many of the lines the branch adds stand there, each in its own file
    of: int   # how many it adds
    standing: int   # how many of the lines it removes still stand there
    unread: tuple = ()   # the later PRs that did not read: any of them may hold more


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
        late = Unread(name, "no time left to read it")
        late.asked = False
        raise late
    try:
        value = reads[name](repo, deadline, *of)
    except adoptlib.Unread as e:
        out = Unread(name, getattr(e, "why", None) or str(e))
        out.shared, out.asked = getattr(e, "shared", False), getattr(e, "asked", True)
        raise out from e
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


def _names(branch):
    """(dated, topic): the branch's last part, and that without its date, as build-review reads both: a branch with no
    date has one name for the two."""
    dated = branch.rsplit("/", 1)[-1]
    return dated, re.sub(r"^\d{4}-\d{2}-\d{2}-", "", dated)


def is_brief(branch, doc, ask=""):
    """True when DOC is a dispatch brief of BRANCH, by its topic; ASK: the suffix of keel's stop doc for it instead."""
    return bool(re.fullmatch(r"docs/handoff/\d{4}-\d{2}-\d{2}-%s%s\.md" % (re.escape(_names(branch)[1]), ask), doc))


def generated(title):
    """The title's lead of an item build-review writes, "" for any other."""
    return next((lead for lead in ("Redesign?", "Cap park: ") if title.startswith(lead)), "")


def about(branch, doc, title):
    """What the item TITLE of DOC asks about BRANCH itself: "redesign", "cap-park" or "other", None for an item that is
    not its own. A generated item names its branch in its title, as a step's Redesign? item sits in the step's doc beside
    its siblings'; any other is the branch's own in its brief, or in the stop doc keel makes beside that."""
    dated, topic = _names(branch)
    lead = generated(title)
    if lead == "Redesign?":
        return "redesign" if title.startswith("Redesign? %s at " % dated) else None
    if lead:
        return "cap-park" if title.startswith("Cap park: %s's " % topic) else None
    return "other" if is_brief(branch, doc) or is_brief(branch, doc, "-ask") else None


def _answer_class(kind, pick):
    if (kind, pick) in STOPS:
        return "retired"
    if (kind, pick) in RUNS:
        return "run-owed"
    return "answered"


def judge(branch, head, docs):
    """(class, input, because, answer, waits) of a candidate, by the first of CLASSES that holds."""
    for got in (head, docs):
        if isinstance(got, Unread):
            return "unread", got.input, got.why, "", None
    opened = sum(i.waits for i in docs.items)
    own = sorted((i.doc, i.n, kind, i.pick) for i in docs.items for kind in (about(branch, i.doc, i.title),)
                 if kind and not i.waits and not i.retired and (i.said or kind == "other"))
    if len(own) == 1:
        answer = "%s %s" % (own[0][2], own[0][3] or "?")
    else:
        answer = ", ".join("%s#D%d %s %s" % (doc, n, kind, pick or "?") for doc, n, kind, pick in own)
    if opened:
        return "waits-on-owner", None, "%d item(s) open in the docs it changed" % opened, answer, opened
    if own:
        classes = {_answer_class(kind, pick) for _, _, kind, pick in own}
        if len(classes) > 1:
            return "answered", None, "answers disagree, check before acting", answer, 0
        cls = next(iter(classes))
        reasons = {
            "retired": ("the answer stops the branch", "the answers stop the branch"),
            "run-owed": ("the answer asks for a run", "the answers ask for a run"),
            "answered": ("an answer that neither stops it nor asks for a run",
                         "answers that neither stop it nor ask for a run"),
        }
        return cls, None, reasons[cls][len(own) > 1], answer, 0
    if docs.fix_round:
        return "run-owed", None, "its brief holds park's fix round", "", 0
    return "unowned", None, "no item of its own and no fix round", "", 0


def classify(snapshot):
    """One Row a candidate, by PR number."""
    last, heads, docs = {}, dict(snapshot.head), dict(snapshot.docs)
    for e in snapshot.queue:
        if e.branch not in last or e.at >= last[e.branch].at:
            last[e.branch] = e
    rows = []
    for pr in candidates(snapshot.queue, snapshot.prs):
        e, head = last.get(pr.branch), heads[pr.number]
        age = None if isinstance(head, Unread) else max(0, snapshot.at - head.at)
        why = "no queue entry" if e is None else "its last entry is %s%s" % (e.state, " (%s)" % e.said if e.said else "")
        rows.append(Row(snapshot.repo, pr.number, pr.branch, pr.sha, *judge(pr.branch, head, docs[pr.number]),
                        age, e.state if e else None, why, snapshot.guard.fence, pr.owner_hold))
    return tuple(rows)


# ---- the report -------------------------------------------------------------------------------------------

def public(row, hint=None):
    """ROW as the report shows it: a confidential or guarded repo's by its class, its age, its entry's state and its mark
    alone. The age is the head's, None where that did not read. HINT: its Overlap, None where that did not read."""
    age = None if row.age is None else int(row.age)
    if row.fence:
        return {"fence": row.fence, "class": row.kind, "age_s": age, "entry": row.entry}
    return {"repo": row.repo, "pr": row.number, "branch": row.branch, "head": row.sha, "class": row.kind,
            "input": row.input, "because": row.because, "answer": row.answer, "open": row.waits,
            "age_s": age, "entry": row.entry, "why": row.why, "owner_hold": row.owner_hold,
            "overlap": hint and hint._asdict()}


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


def overlap_said(o):
    """An Overlap in words, None too."""
    if o is None:
        return "overlap not read"
    where = "main" if o.where == "main" else "#%d" % o.where
    said = "%d of the %d lines it adds are on %s" % (o.lines, o.of, where) if o.of else "it adds no line to look for"
    return "".join((said, ", %d it removes still on %s" % (o.standing, where) if o.standing else "",
                    ", overlap not read on %d later PR(s)" % len(o.unread) if o.unread else ""))


def report(results, skipped=0, unreached=0, overlap=lambda row, snapshot: None):
    """What `helm orphans` says of RESULTS, gather's answer for each repo: {"rows", "unread", "read", "skipped",
    "unreached", "lines"}. SKIPPED: the repos cloned here that the registry gives no GitHub address. UNREACHED: the
    confidential scopes whose queue has no store here, where a spawn on an open repo may sit unseen. OVERLAP: asked for
    the hint of each row that may name its repo, once every class stands."""
    unread = [public_unread(r) for r in results if isinstance(r, Unread)]
    shots = [r for r in results if not isinstance(r, Unread)]
    judged = [(row, s) for s in shots for row in classify(s)]
    rows = [public(row, None if row.fence else overlap(row, s)) for row, s in judged]
    lines = []
    for r in rows:
        if "fence" in r:
            lines.append("a %s repo's PR: %s; %s, %s" % (r["fence"], r["class"], age_said(r["age_s"]),
                                                         "its last entry is %s" % r["entry"] if r["entry"] else "no queue entry"))
        else:
            why = "%s: %s" % (r["input"], r["because"]) if r["input"] else r["because"]
            said = "standing answer: " if r["open"] else ""   # beside an open item, the answer is another item's
            lines.append("%s #%d %s: %s — %s%s; %s, %s; %s%s" % (
                r["repo"], r["pr"], r["branch"], r["class"], why,
                " (%s%s)" % (said, r["answer"]) if r["answer"] else "", age_said(r["age_s"]), r["why"],
                "owner-hold (%s), " % r["owner_hold"] if r["owner_hold"] else "",
                overlap_said(r["overlap"] and Overlap(**r["overlap"]))))
    for u in unread:
        who = u.get("repo") or ("a repo" if u["fence"] == "unknown" else "a %s repo" % u["fence"])
        lines.append("%s: unread, none of its PRs judged (%s: %s)" % (who, u["input"], u["why"]))
    lines.append("orphans: %d hold PR(s) with no live queue entry in %d repo(s) read; %d repo(s) unread%s" % (
        len(rows), len(shots), len(unread), "; %d not on GitHub" % skipped if skipped else ""))
    counts = [(c, sum(r["class"] == c for r in rows)) for c in CLASSES]
    if rows:
        lines.append("orphans: %s" % ", ".join("%d %s" % (n, c) for c, n in counts if n))
    if unreached:
        lines.append("orphans: %d confidential scope(s) queue where this host does not read: a build of an open repo put "
                     "there is not seen" % unreached)
    return {"rows": rows, "unread": unread, "read": len(shots), "skipped": skipped, "unreached": unreached, "lines": lines}

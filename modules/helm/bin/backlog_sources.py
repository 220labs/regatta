"""Backlog's read-only adapters. Missing peers and unread sources remain visible as unknown.

The pending candidates/tidy producers are optional JSON inputs; their item records use repo,
scope, title, source_key (an explicit key to fold), and action_id or class/key respectively.
No command or answer field in these files is interpreted.
"""
import os
import posixpath
import hashlib
import re
import time
import base64
import json
import math
from pathlib import Path

import backlog_bugs
from backlog import (STEP_FIELD, citations, item, load_peer, peer_read, read_json, run)

BRIEF_STEPS = re.compile(r"^Steps:\s*(?P<ids>S\d+(?:\s*,\s*S\d+)*)\s+(?:of|in)\s+[`<]?(?P<doc>[^`>\s]+)", re.M)
BRIEF_TASK = re.compile(r"^Task:\s*build\s+(?:step\s+)?(?P<ids>S\d+(?:\s*(?:,|and)\s*S\d+)*)\b(?P<rest>[^\n]*)",
                        re.M | re.I)
# the step's doc on a Task line: the first dated doc name, as the design's rank.py read it, else the first `.md`
TASK_DATED = re.compile(r"/?(?:[\w.-]+/)*[\w-]+-\d{4}-\d{2}-\d{2}\.md")
TASK_ANY = re.compile(r"/?(?:[\w.-]+/)*[\w-]+\.md")
BUG_LINES = {"xs": 20, "s": 100, "m": 400, "l": 1081}  # estimates, not measured sizes

# `pickup seeds` walks every claude/* branch of the repo (its collect()): on a checkout with about 1,150 such refs it
# took 2:00.7 on the backlog host (2026-12-15), past peer_read's 60 s, so every pass read "what is at sea did not read
# (seeds)" and skipped every bug it would have started. The read is once a repo a pass, inside an hourly job.
SEEDS_TIMEOUT = 300


def issue_identity(value):
    """Only qualified GitHub slugs ignore case; unqualified bug keys keep their spelling."""
    m = re.fullmatch(r"(bug:)?([\w.-]+/[\w.-]+)(#[1-9]\d*)", value)
    return (m.group(1) or "") + m.group(2).casefold() + m.group(3) if m else value


def label_names(labels):
    names = (x.get("name") if isinstance(x, dict) else x for x in labels or [])
    return {name.casefold() for name in names if isinstance(name, str)}


def bug_head(ops, body):
    """A parsed head, {} for legacy prose, or None for malformed structured metadata."""
    head = ops.head_fields(body)
    if head is not None:
        return head if head.get("Repo") else None
    fields = {name.casefold() for name in ops.HEAD_KEYS}
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        if not line.strip():
            break
        name, sep, _ = line.partition(":")
        if sep and name.strip().casefold() in fields:
            return None
    return {}


def bug_evidence(body, head):
    """The issue body's prose after its head's first blank line, never comments."""
    lines = str(body or "").replace("\r\n", "\n").split("\n")
    if head:
        for idx, line in enumerate(lines):
            if not line.strip():
                return "\n".join(lines[idx + 1:]).strip()
        return ""
    return "\n".join(lines).strip()


def s24_fields(row, head, filers, ops):
    """Issue loop S24's fields of a bug item: `related`, a `similar` filing's link to its near bug (a reason to ride
    beside the shared file), read by lighthouse ops' one reader (`related_of`, the desk's too; none where ops is not
    here); `issue_comments` and `issue_filers`, which the seed's brief reads the filer's `Seen again` comments by
    (backlog_start's seen_again_lines; no count, no read), the filer as the desk reads R6's."""
    reader = getattr(ops, "related_of", None)
    return {"related": reader(row.get("body")) if head and callable(reader) else None,
            "issue_comments": row["comments"] if type(row.get("comments")) is int else None,
            "issue_filers": [f.lower() for f in filers if isinstance(f, str) and f]}


def issue_keys(text):
    """Issue references outside quoted examples. Only qualified references count: a bare `#N` may name any
    repo's own tracker (twin issues share numbers), so it never marks a logbook bug at sea. The todo skill's
    line, `Issue: <owner/name>#<n> [<key>]`, yields both the reference and its key."""
    out, fence = set(), None
    for line in text.splitlines():
        mark = re.match(r"^\s*(`{3,}|~{3,})", line)
        if mark:
            token = mark.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        m = re.fullmatch(r"Issue:\s*(.+?)\s*", line) if fence is None else None
        if not m:
            continue
        ref = m.group(1).strip("`<>")
        cite = re.fullmatch(r"issue \[([\w-]+)\]", ref)
        tail = None if cite else re.fullmatch(r"(\S+?)\s*\[([\w-]+)\]", ref)
        for one in [cite.group(1)] if cite else [tail.group(1).strip("`<>"), tail.group(2)] if tail else [ref]:
            url = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)/issues/([1-9]\d*)", one)
            one = (url.group(1) + "#" + url.group(2)) if url else one.removeprefix("bug:")
            if re.fullmatch(r"[\w-]+|[\w.-]+/[\w.-]+#[1-9]\d*", one):
                out.add(issue_identity("bug:" + one))
    return out


def bug_judgement(v, head, labels, repo):
    """One logbook bug's standing from its head, its labels and the desk's newest verdict on it:
    (failed, takeable, word, desk line, wait reason). Split out of Sources.bugs for the length ratchet."""
    size = head.get("Size")
    state = desk_state(head, labels, v)
    latent, held = state == "latent", state == "held"
    # S7's row names `target` and leaves it None when the desk refused the place; rows before S7 and alarm rows
    # carry no `target` at all, and are reduced like a verdict on an earlier Repo (the narrow round's review)
    placeless = bool(v) and not v.get("error") and "target" in v and v["target"] is None
    if v and not v.get("error") and not placeless and v.get("target") != repo:
        v = {"target": v.get("target")}  # a verdict on an earlier Repo: its caps and rung judge nothing here
    # The desk's decision is reused, never reclassified here. Its latest refusal beats an old label.
    caps = v.get("caps") if isinstance(v.get("caps"), dict) else {}
    waits = [str(x) for x in caps.values() if x != "ok"]
    failed = "ops:failed" in labels
    safe = size in ("xs", "s") and head.get("Auto") == "yes" and head.get("Reversible") == "yes"
    # Takeable needs the issue's own `ops:takeable` label, as S10's starter and ops land read it: a verdict
    # only vetoes. An unarmed desk logs `takeable` with no label (laid false), and a label the owner removed
    # leaves that verdict newest (S9's landing review).
    labelled = "ops:takeable" in labels
    # backlog-flow S5: a latent bug only rides and a held one starts on an approve alone, whatever label the desk left
    takeable = safe and labelled and not latent and not held and not failed and not waits and not v.get("error") and not v.get("unlabel") and (
        not v or v.get("target") == repo and (v.get("takeable") is True or v.get("rung") == 1))
    confirmed = v.get("takeable") is True and not labelled and v.get("target") == repo
    unlaid = confirmed and not v.get("laid") and not v.get("label_error")
    desk = ("desk verdict unread" if not v or v.get("error") or v.get("rung") is None else
            "rung %s · %s · %s" % (v["rung"], v.get("would") or "unread", v.get("rung_why") or "")) \
        if v or not takeable else "takeable (ops:takeable)"
    wait = ("failed attempt; needs you" if failed else backlog_bugs.LATENT_WHY if latent else backlog_bugs.HELD_WHY if held else "; ".join(waits) if waits else
            "Size unread" if size not in BUG_LINES else "Auto, Size or Reversible needs your word" if not safe else
            "desk verdict unread" if v.get("error") else "desk refused its place" if placeless else
            "desk must judge current Repo" if v and v.get("target") != repo else
            "backlog starter and budgets" if takeable else
            "desk confirmed; label not written (desk unarmed)" if unlaid else
            "desk's label write failed" if confirmed and v.get("label_error") and not v.get("laid") else
            "desk's label since removed" if confirmed else
            "second desk verdict a day apart" if v.get("rung") == 1 else
            "desk verdict unread" if not v else v.get("rung_why") or "desk review")
    if latent:   # no word starts it either: it is asked nothing
        return failed, False, False, desk, wait
    word = failed or held or not safe or v.get("rung") in (2, 3, 4) or any(
        caps.get(k, "ok") != "ok" for k in APPROVE_OVERRIDES)
    return failed, takeable, word, desk, wait


def desk_state(head, labels, v):
    """"held", "latent" (R3, R9: a class B bug, or one the desk's valve moved) or None, by the order lighthouse's
    ops_bound state_of keeps: a held or failed label or an importance of 4 or 5, class B, an import, and what outranks a
    `latent` label on class A: a head or a verdict that asks the owner's word (with no such label bug_judgement asks it
    and says which). The desk writes its labels only once armed, so a bug is read here as it would be labelled."""
    cls = str(head.get("Class") or "").split(" ")[0].strip(".,;:").upper()
    judged = v.get("labels") if isinstance(v.get("labels"), dict) else {}
    if labels & {"held", "ops:failed"} or judged.get("importance") in ("4", "5"):
        return "held"
    if cls == "B":
        return "latent"
    if "latent" not in labels or "imported" in labels:
        return "held" if "imported" in labels else None
    size, *yes = [str(head.get(k) or "").split(" ")[0].strip(".,;:").lower() for k in ("Size", "Auto", "Reversible")]
    asks = size not in ("xs", "s") or yes != ["yes", "yes"] or judged.get("cost") in ("m", "l") \
        or any(" unread" not in str(x) for x in v.get("held") or [])
    return "held" if asks else "latent"


def latent_refusal(ops, v, row, repo, filers):
    """Why a latent bug may not ride, or None. The desk never judges one, so its rung 1 refusals are read here: a held
    class in its text, a filer neither the machine account nor the owner, and what an older verdict of it said, its
    refused caps among them but those on the room of a day or a week, which the lead's start meets."""
    scan, filer_of = getattr(ops, "held_classes", None), getattr(ops, "filer_of", None)
    if not callable(scan) or not callable(filer_of):
        return "held classes or its filer unread"
    held = scan(str(row.get("title") or "") + "\n" + str(row.get("body") or ""), None) or v.get("held")
    if held:
        return "held: %s" % ", ".join(str(x) for x in held)
    if filer_of(row, *filers) not in ("self", "owner"):
        return "filed by neither the machine account nor the owner"
    caps = v.get("caps") if isinstance(v.get("caps"), dict) else {}
    if v and (v.get("error") or v.get("rung") not in (None, 1) or v.get("target", repo) != repo
              or any(x != "ok" for k, x in caps.items() if k not in ROOM_WINDOW)):
        return "the desk's last verdict on it is not the unattended class"
    return None


# The desk's caps an owner's approve overrides (S19): the unattended class's own, rung 1's alone in ops' judge_caps
# (its cost and importance limits, and its label and repo allowlists, which a rung-2 verdict never carries: without
# them a rung-1 bug in an unlisted repo was neither the desk's to label nor an approve's to start; S19's build review).
# Its room caps (ops' ROOM_CAPS) wait, time-based caps only while their readings are inside the window. Open PRs have no reset: a refused count stays held
# until the desk reads capacity again and records a passing verdict. Any other refused cap refuses the approve.
APPROVE_OVERRIDES = ("cost_auto", "importance_auto_max", "labels", "repos")
ROOM_WINDOW = {"week_share": 7 * 86400, "max_auto_runs_day": 86400, "max_auto_runs_repo_day": 86400,
               "max_open_auto_prs": None}


def approve_judgement(v, head, repo, filer, now=None):
    """(why an owner's approve could never start this bug, or None; why its start waits now, or None): issue loop
    S19's road, R6's refusals kept — `Reversible:` not `yes`, an alarm, a place the desk refused or has not judged on the
    current Repo, a held class in its text, a filer neither the machine account nor the owner. A confidential target is
    never listed at all. Time-based room caps wait inside their windows; open-PR refusals need a newer desk reading."""
    if head.get("Reversible") != "yes":
        return "its head's Reversible is not yes: no word starts it", None
    if not v or v.get("error"):
        return "the desk has not judged it: an approve waits for its verdict", None
    if v.get("rung") == 4 or v.get("would") == "alarm":
        return "the desk reads it as an alarm", None
    if v.get("target") != repo:
        return "the desk refused its place" if "target" in v and v["target"] is None else \
            "the desk must judge its current Repo", None
    if v.get("held"):
        return "held: %s" % ", ".join(str(x) for x in v["held"]), None
    if filer not in ("self", "owner"):
        return "filed by neither the machine account nor the owner", None
    caps = v.get("caps") if isinstance(v.get("caps"), dict) else {}
    refused = {k: str(x) for k, x in sorted(caps.items()) if x != "ok" and k not in APPROVE_OVERRIDES}
    never = [x for k, x in refused.items() if k not in ROOM_WINDOW]
    if never:
        return "the desk's caps: %s" % "; ".join(never), None
    ts = v.get("ts")
    age = (time.time() if now is None else now) - ts if isinstance(ts, (int, float)) and not isinstance(ts, bool) \
        else float("inf")
    waits = [x for k, x in refused.items() if ROOM_WINDOW[k] is None or age < ROOM_WINDOW[k]]
    return None, "; ".join(waits) or None


# S23: a bug start's brief names each rider at column 0 (backlog_start's bug_brief), apart from its `Issue:` and
# `Backlog:` lines: a rider is never at sea by the brief alone, only while the lead it rides with is (Sources.ride)
RIDER_LINE = re.compile(r"^Rider:[ \t]*([\w.-]+/[\w.-]+#[1-9]\d*)(?:[ \t]+\[[\w-]{1,24}\])?[ \t]*$", re.M)
BRIEF_LEAD = re.compile(r"^Backlog:[ \t]*(bug:\S+)[ \t]*$", re.M)


def brief_riders(text):
    """[(rider identity, lead key)] of a bug brief's `Rider:` lines, the lead its `Backlog:` line's; [] for any other
    brief. Quoted issue prose sits behind `    | `, so it never forges a line here."""
    lead = BRIEF_LEAD.search(text or "")
    return [(issue_identity("bug:" + m.group(1)), lead.group(1)) for m in RIDER_LINE.finditer(text or "")] if lead else []


def bug_queue_live(i, queue):
    """Whether a failed bug's earlier attempt may still be queued; an unread queue holds it too."""
    srcs = set(i.get("sea_by") or [])
    return queue is None or any(isinstance(e, dict) and e.get("state") in LIVE_ENTRY
                                and sea_source(e.get("branch")) in srcs for e in queue)


def match_doc(m):
    if "doc" in m.groupdict():
        return m.group("doc")
    d = TASK_DATED.search(m.group("rest")) or TASK_ANY.search(m.group("rest"))
    return d.group(0) if d else None


def brief_keys(text, repo, docs, root=None):
    out = set(re.findall(r"^Backlog:\s*(\S+)", text, re.M))
    out.update(issue_keys(text))
    for pat in (BRIEF_STEPS, BRIEF_TASK):
        for m in pat.finditer(text):
            doc = match_doc(m)
            if not doc:
                continue
            doc = posixpath.normpath(doc.rstrip("`>:) "))
            if doc.startswith("/"):
                if root is None:
                    continue
                try:
                    doc = Path(doc).resolve().relative_to(Path(root).resolve()).as_posix()
                except (OSError, ValueError, RuntimeError):   # RuntimeError: a symlink loop, Python <= 3.12
                    # a brief written on another host names its own checkout: the tail after the part named
                    # as this repo's folder, kept only when it is one of this repo's docs (keel's brief_doc_rel)
                    # keel's loop: the first part so named whose tail (past a worktree's folder) is a doc here
                    # the name is the repo's own (its key's last part: a worktree root's key is its main
                    # checkout's), and the walk stops at the first tail that is a file here, as keel's does
                    parts = doc.split("/")
                    name = repo.rsplit("/", 1)[-1]
                    tail = None
                    for n, part in enumerate(parts):
                        if part != name:
                            continue
                        rest = parts[n + 1:]
                        if rest[:2] == [".claude", "worktrees"]:
                            rest = rest[3:]
                        try:
                            here = bool(rest) and (Path(root) / "/".join(rest)).is_file()
                        except OSError:
                            here = False   # an unreadable folder skips this path alone (EACCES)
                        if here:
                            tail = "/".join(rest)
                            break
                    if tail is None or tail not in docs:
                        continue
                    doc = tail
                # a doc named inside one of this repo's worktrees is the same doc
                if doc.startswith(".claude/worktrees/") and doc.count("/") >= 3:
                    doc = doc.split("/", 3)[3]
            hits = [d for d in docs if d == doc or Path(d).name == doc]
            if len(hits) == 1:
                out.update(repo + ":" + hits[0] + "#" + sid for sid in re.findall(r"S\d+", m.group("ids")))
    return out


def selected_brief(paths, branch):
    """Pickup's newest_brief name rule, over local or PR file names without a fetch."""
    if not isinstance(branch, str) or not branch:
        return None
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    rule = re.compile(r"^docs/handoff/\d{4}-\d{2}-\d{2}-" + re.escape(topic) + r"\.md$")
    return max((p for p in paths if isinstance(p, str) and rule.fullmatch(p)), default=None)


def plan_aside(parts):
    """A doc that is no plan of record: a council's drafts, papers and rounds (any `council*` folder) and a bench's
    blind arms (`docs/plumb/bench-*/`). Their steps repeat their entry doc's, and two once ranked ready."""
    return any(x.startswith("council") for x in parts[:-1]) or (
        len(parts) > 3 and parts[:2] == ("docs", "plumb") and parts[2].startswith("bench-"))


def whole_shas(text):
    """{id: sha} of each TODO item whole, as tidy's sort hashes it (todo-md's own reading of where an item ends)."""
    td = load_peer("todo-md")
    try:
        lines, items = td.parse(text)
    except (AttributeError, TypeError, ValueError, IndexError):   # no todo-md or no parse: no sha, no D2-B start
        return {}
    out = {}
    for start, end, iid, _num, _width in items:
        if iid and iid not in out:
            out[iid] = hashlib.sha256("\n".join(lines[start:end]).rstrip().encode("utf-8")).hexdigest()[:16]
    return out


def project_names(seg):
    """Every name a project segment gives: each backticked one, a parenthesised one included unless it holds a `/`
    (a path in the step's prose: `project `demo` (`bin/x` is born in …)`, the finish review's reading; so a
    second repo written only as a path in parentheses reads as this one: write it as a name), and each
    part of the prose outside backticks and parentheses split at `+`, `,`, `&`, `and` or a dash. keel's
    step_project_names is its twin (keel's ours() reads a step's project as this does): change both."""
    inner = " ".join(re.findall(r"\(([^)]*)\)", seg))
    names = re.findall(r"`([^`]+)`", re.sub(r"\([^)]*\)", " ", seg)) + [n for n in re.findall(r"`([^`]+)`", inner) if "/" not in n]
    plain = re.sub(r"`[^`]*`|\([^)]*\)", " ", seg)
    return names + [t for t in (x.strip(" .;:") for x in re.split(r"[+,&\u2014\u2013]|\band\b", plain)) if t]


# A queue entry that holds its item at sea: queued, or live in dispatch-queue's sense (its LIVE: claimed, waiting —
# a claimed run keeping its reservation while it waits for a slot — and running).
LIVE_ENTRY = ("queued", "transferring", "claimed", "waiting", "running")   # dispatch-queue's STATES, ended aside


def sea_source(ref):
    """A branch ref as one name, whichever spelling read it: `claude/x` for refs/heads/, origin/ or a bare name."""
    return re.sub(r"^(?:refs/heads/|refs/remotes/origin/|origin/)", "", str(ref or ""))


class Sources:
    def __init__(self, common, fence, repos=None, fetch_entries=False):
        self.common, self.fence, self.fetch_entries = common, fence, bool(fetch_entries)
        self.states, self.docs, self.items, self.sea, self.takeable = {}, {}, [], set(), {}
        self.filed = {}   # {project: (ts, takeable bugs filed in 7 days)}, the desk's newest count
        self.sea_by = {}   # key -> what read it at sea (a branch's name, `pr:<head>`): the starter's retry road reads it
        self.ideas_whole = False   # the ideas' source answered, be some notes without a proposal
        self.repos = {}
        roots = [Path(p).expanduser().absolute() for p in repos] if repos else [common.PROJECTS / k for k in (fence.reg.get("repos") or {})]
        if not roots and not repos:
            # A plain install without a registry still has the core's projects directory. Never
            # substitute the poll's cwd: launchd's cwd is not a project and tests pin PROJECTS.
            roots = sorted({p.parent for pat in ("*/.git", "*/*/.git") for p in common.PROJECTS.glob(pat)})
        if not roots:
            self.states["repos"] = "no repositories configured or found"
        for root in roots:
            # Preserve the written identity until both it and the resolved location
            # have passed the fence. A registry may name the link itself.
            try:
                key = common.repo_key(str(root))
            except (OSError, RuntimeError):
                key = None    # a root outside the projects folder resolves, and a loop raises: fenced
            try:
                real = common.repo_key(str(root.resolve()))
            except (OSError, RuntimeError):
                real = None   # a looping or unreadable link: fenced, never assumed open
            # A worktree outside its checkout is judged by the checkout git names for it too, as the core
            # judges a run's repo: its own path names no scope.
            top = getattr(common, "git_checkout", lambda p: None)(str(root))
            try:
                top_key = common.repo_key(top) if top else None
            except (OSError, RuntimeError):
                top, top_key = str(root), None   # judged below as fenced
            top_hidden = bool(top) and (top_key is None or self.fence.hidden(top_key) or self.fence.source_hidden(Path(top)))
            if key is None or real is None or self.fence.hidden(key) or self.fence.source_hidden(root) or self.fence.hidden(real) \
                    or top_hidden:
                if key is not None and real is not None and self.fence.outside(key) and self.fence.outside(real) \
                        and not self.fence.source_hidden(root) and not (top and (top_key is None or not self.fence.outside(top_key)
                                                                               or self.fence.source_hidden(Path(top)))):
                    continue   # a scoped read: an open repo out of view, never counted as confidential
                self.fence.fenced_repos.add(key or str(root))
                self.states["repos"] = "some repository locations fenced; their item counts unavailable"
                continue
            try:
                readable = root.is_dir()
            except OSError:
                readable = False
            if not readable:
                self.states["repos"] = "some configured repositories are absent or unread"
                continue
            self.repos[key] = root
        self.selected = set(self.repos) if repos else None
        self.keel = load_peer("keel")
        self.queue = None if os.environ.get("PLAN_NO_WHARF") else peer_read("dispatch-queue", ["list", "--all", "--json"])
        has_entries = isinstance(self.queue, dict) and isinstance(self.queue.get("entries"), list)
        self.states["queue"] = "ok" if has_entries and not self.queue.get("unreadable") else "unread or peer absent"
        self.entries = self.queue["entries"] if has_entries else []  # known at-sea entries still hold on a partial read
        self.prs = {}
        self.bug_aliases = {}
        self.rides = []   # S23: (rider, lead) pairs, each a (node_id, key) of which either may be None

    def add(self, i, repo=None, scope=None, origin=None):
        if origin and self.fence.hidden(origin):
            self.fence.take(origin)  # one counted unit, never the source's label
        elif self.fence.take(repo, scope):
            if self.selected is None or repo in self.selected:
                self.items.append(i)

    def add_external(self, i, repo, *records, origin=None):
        # A row's destination label never overrides the source envelope's scope, nor
        # does `scope` override `target_scope`. Judge every supplied label, including
        # falsey malformed values, against the same registry snapshot.
        labels = [record[f] for record in records for f in ("scope", "target_scope") if f in record]
        held = [x for x in labels if x is None or self.fence.hidden(scope=x)]
        if held:
            # every label is judged before the verdict: uncounted only when each held one is merely another
            # open scope out of a scoped read's view; a confidential, null or unknown label counts
            if not all(x is not None and self.fence.outside(repo, x) for x in held):
                self.fence.fenced_items += 1
            return
        self.add(i, repo, origin=origin)

    def steps(self, key, root):
        if not self.keel:
            self.states["steps"] = "keel absent; steps skipped"
            return
        for p in sorted(set(root.glob("*.md")) | set(root.glob("docs/**/*.md"))):
            if "handoff" in p.relative_to(root).parts:  # the repo's own folders: a checkout under `handoff/` still reads
                continue
            if plan_aside(p.relative_to(root).parts):
                continue
            if self.fence.source_hidden(p):
                self.states["steps"] = "some source locations fenced; their item counts unavailable"
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                self.states["steps"] = "some docs unread"
                continue
            rel = p.relative_to(root).as_posix()
            try:
                lines, decisions, _ = self.keel.parse(text)
                parsed = self.keel.keel_parse(lines)
            except (Exception, SystemExit):
                self.states["steps"] = "some docs did not parse"
                continue
            # keel's own judge: a reply-only answer counts, and a later `> **Reopened.**` opens it again
            open_d = {d["id"] for d in decisions if not self.keel.answered(d, text.split("\n"))}
            irreversible = any(d["id"] in open_d and d.get("reversible") == "no" for d in decisions)
            # every doc that reads is kept, a decisions-only component included: another doc's
            # `after: outward D5` is judged against it; only a doc with steps makes items
            self.docs[(key, rel)] = {"steps": {s["id"]: s for s in parsed["steps"]}, "open": open_d,
                                     "decisions": {d["id"] for d in decisions}}
            if not parsed["steps"]:
                continue
            # a superseded doc is replaced work: its unmarked steps (keel still counts them open) are neither ranked nor a word owed
            if parsed["status"] and parsed["status"]["word"] == "superseded":
                continue
            answered = parsed["status"] and parsed["status"]["word"] in ("answered", "building", "built", "measured")
            for s in parsed["steps"]:
                # A status keel cannot read (none written, or `not started.`) is unbuilt work as often as
                # not: it shows as an item owing a word, never dropped and never sailing
                unread = s["status"] is None
                if unread:
                    # never over a fenced, unparsed or unread doc's state, which says more; an earlier
                    # repo's "ok" says less
                    if self.states.get("steps") in (None, "ok"):
                        self.states["steps"] = "some step statuses unread"
                elif s["status"] not in ("not started", "blocked", "wip"):
                    continue
                rest = lines[s["line"]]
                fields = dict(STEP_FIELD.findall(rest))
                # keel reads `after:` only behind `·`; one written behind `|` is still the step's order
                # keel's value runs on past a `|` (`· after: S1 | lines: 300`): keep its head, as STEP_FIELD reads it
                # Cut the raw `· after:` segment at its first `|` before splitting at commas: keel splits first, so
                # a comma in a tail (`| lines: 1,081`) would read as a dependency
                raw_after = re.findall(r"·\s*after\s*:\s*([^·]*)", rest)
                heads = [re.split(r"\|(?=(?:[^`]*`[^`]*`)*[^`]*$)", v, maxsplit=1) for v in raw_after]
                own = [t.strip() for h in heads for t in h[0].split(",")] if raw_after else \
                      [a.split("|", 1)[0].strip() for a in s["after"]]
                # what follows the `|` is judged below, with the kind segment's parts: only a known shape may ride there
                tails = [p.strip() for h in heads if len(h) > 1
                         for p in re.split(r"\|(?=(?:[^`]*`[^`]*`)*[^`]*$)", h[1]) if p.strip()]
                after = [a for a in own if a not in ("", "—", "-", "–")] + [t.strip() for k, v in STEP_FIELD.findall(rest) if k == "after"
                                                 for t in v.split(",") if t.strip() not in ("", "—", "-", "–") and t.strip() not in own]
                # The tier, hands and project come from keel's parsed kind segment (`· session `x` | project
                # `y``), as keel's ours() reads them, never from the step's free-text description.
                segs = re.findall(r"·\s*(session|project|human)\b\s*([^·]*)", rest)
                who = " ".join("%s %s" % kw for kw in segs)
                # the tier only from a `|` part that starts with `session`, never a word after "session" in prose
                session = None
                for k, w in segs:
                    for part in re.split(r"\|(?=(?:[^`]*`[^`]*`)*[^`]*$)", k + " " + w):
                        session = session or re.match(r"session\s+(?:`([^`]+)`|([\w.-]+))", part.strip())
                anyh = any(k == "human" and not re.match(r"\(no\)", w.strip()) for k, w in segs)
                # `session `—`` (hands, no session) names no tier: it must not price as a build
                tname = (session.group(1) or session.group(2)) if session else None
                tier = tname if tname and tname.strip() not in ("—", "–", "-") else "human" if anyh else None
                human = anyh or bool(re.search(r"\|\s*human\b(?!\s*\(no\))", who))
                if tier is None and human:
                    tier = "human"   # a hands step with no session prices as hands, not as a build
                # Every repo a project segment names (`project `a` + `b``, a parenthesised one, a prose one) must be
                # this one, or the step is a word owed; keel names a project by its checkout's folder (`api` for
                # `org/api`); a session placed `in` another repo (`session `x` in `org/repo``) is that repo's, as
                # keel's ours() reads it
                names = []
                for k, w in segs:
                    for m in re.finditer(r"\bproject\s+([^|]*)", k + " " + w):
                        names += project_names(m.group(1))
                # placed only at a session segment's start, never "the session `sr` in docs/x/" in prose (keel's
                # ours() reads it alike; the finish review)
                placed = any(k == "session" and re.match(r"(?:`[^`]*`|[^\s|(]+)\s+in\s+`?[\w.-]+/", w.strip())
                             for k, w in segs)
                foreign = any(n not in (key, key.rsplit("/", 1)[-1]) for n in names) or bool(placed)
                # A `|` part of the kind segment this reader does not know (`module <repo> `x``, a pinned
                # `host <name>`, `live (…)`) may name another repo, a host or a live system: fail closed, a word owed
                # Every part is judged whole, the segment's first included; an unpaired backtick leaves the parts
                # unreadable, so the whole segment is odd.
                known = re.compile(r"project\s|human\s*\(no\)\s*$|human(?!\s*\(no\))(?=[\s,(]|$)|session\s+[\w.-]+\s*$"
                                   r"|[—–-]\s*(?:\([^()]*\))?\s*$|(?:after:|lines:\s*\d[\d,]*\s*$)|host\s+any\s*$")
                odd = [(k + " " + w).strip() for k, w in segs if (k + " " + w).count("`") % 2]
                odd += [p.strip() for k, w in segs if not (k + " " + w).count("`") % 2
                        for p in re.split(r"\|(?=(?:[^`]*`[^`]*`)*[^`]*$)", k + " " + w)
                        if p.strip() and not known.match(p.strip().replace("`", ""))]
                # a tail reaches no tier, hands or project read: only a shape that is safe to ignore may ride there
                tail_ok = re.compile(r"(?:after:|lines:\s*\d[\d,]*\s*$)|[—–-]\s*(?:\([^()]*\))?\s*$|host\s+any\s*$|human\s*\(no\)\s*$")
                odd += [p for p in tails if not tail_ok.match(p.replace("`", ""))]
                # only a bare `D<n>` is this doc's own item; `outward D5` names another component's
                ds = {t.strip() for t in after if re.fullmatch(r"D\d+", t.strip())} & open_d
                sails = (tier in ("worker", "sr-worker") and not human and not foreign and not odd and not unread
                         and not irreversible and bool(answered))
                reason = ("step status unread" if unread else "hands" if human
                          else "project names another repo; its contract and scope need a word" if foreign
                          else "the kind segment's `%s` is unread; it may name a repo, a host or a live system" % odd[0] if odd
                          else "an irreversible decision is open" if irreversible else "doc is not answered" if not answered
                          else "tier is outside the unattended class" if not sails else None)
                n = re.fullmatch(r"\s*(\d[\d,]*)\s*", fields.get("lines", ""))
                i = item(key, "step", key + ":" + rel + "#" + s["id"], s["what"],
                         tier=tier, human=human, after=after, decisions=len(ds) + int(human) + int(irreversible),
                         blocked=s["status"] == "blocked", blocked_why=s["status_text"] if s["status"] == "blocked" else None,
                         class_sails=sails, word_why=reason, lines=int(n.group(1).replace(",", "")) if n else None)
                # the starter's guards read these whole, beyond the one reason word_why names
                i.update(doc=rel, step=s["id"], status=s["status"], irreversible=irreversible, foreign=foreign, odd=bool(odd))
                if s["status"] == "wip":
                    i["at_sea"] = True
                self.add(i, key)
        self.states.setdefault("steps", "ok")

    def todos(self, key, root):
        if self.fence.source_hidden(root / "TODO.md"):
            self.states["todo"] = "some source locations fenced; their item counts unavailable"
            return
        if not (root / "TODO.md").exists():
            return
        text = peer_read("todo-md", ["list", root], as_json=False)
        if text is None:
            self.states["todo"] = "todo-md unread or absent"
            return
        # list gives heads; retain whole-item text for citations and the later two-sort reader.
        try:
            full = (root / "TODO.md").read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            self.states["todo"] = "TODO.md unread"
            return
        bodies = dict((m.group(1), m.group(2)) for m in re.finditer(
            r"^- \[([\w-]+)\] ([^\n]*(?:\n(?!- \[)[^\n]*)*)", full, re.M))
        shas = whole_shas(full)
        seen = {}
        used = set()
        for line in text.splitlines():
            sid, sep, title = line.partition("\t")
            if not sep:
                # over "ok" and the two softer notes, never over a state that says more (an unread file, a fenced location)
                if self.states.get("todo") in (None, "ok", "some TODO items have no id", "some TODO items share a key"):
                    self.states["todo"] = "todo-md returned an unread row"
                continue
            orig = sid
            if sid == "?":
                # todo-md prints `?` for an item with neither an id nor a number; one key for all would fold
                # them into the first. Key each by its head line's hash, an ordinal only for equal heads.
                h = hashlib.sha256(title.encode("utf-8")).hexdigest()[:8]
                seen[h] = seen.get(h, 0) + 1
                sid = "?" + h + ("" if seen[h] == 1 else "-%d" % seen[h])
                if self.states.get("todo") in (None, "ok"):
                    self.states["todo"] = "some TODO items have no id"
            elif sid.startswith("#") and sid in used:
                # a numbered item prints `#<n>`, and each numbered list restarts at 1: a repeated key would fold
                # the later item into the first. Number the repeat, as an id-less head's equal is.
                seen[sid] = seen.get(sid, 1) + 1
                sid = "%s-%d" % (sid, seen[sid])
                if self.states.get("todo") in (None, "ok"):
                    self.states["todo"] = "some TODO items share a key"
            used.add(sid)
            i = item(key, "todo", key + ":TODO.md[" + sid + "]", title, sha=shas.get(orig),
                     citations=citations(bodies.get(orig, title)), word_why="TODO item: two whole-item sorts a day apart owed")
            self.add(i, key)
        self.states.setdefault("todo", "ok")

    def bug_verdicts(self):
        path = self.common.LOG_DIR / "ops-verdicts.jsonl"
        if self.fence.source_hidden(path):
            self.states["bug_verdicts"] = "source location fenced; verdicts unavailable"
            return {}
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            self.states["bug_verdicts"] = "unread (the desk's local verdict log is unavailable)"
            return {}
        out, counts = {}, {}
        self.states["bug_verdicts"] = "ok"
        for line in lines:
            if not line.strip():
                continue   # a row the desk moved to its scope's own folder (lighthouse's ops_scopes)
            try:
                row = json.loads(line)
            except ValueError:
                self.states["bug_verdicts"] = "some verdict rows unread"
                continue
            if isinstance(row, dict) and row.get("event") == "bound" and isinstance(row.get("bound_of"), str) \
                    and isinstance(row.get("ts"), (int, float)):
                counts[row["bound_of"]] = (row["ts"], row.get("filed_week"))   # the desk's counts of a repo, its newest row
            elif isinstance(row, dict) and isinstance(row.get("key"), str) and "amends" not in row:
                key = issue_identity(row["key"])
                out.pop(key, None)
                out[key] = row  # append order breaks whole-second ties; cost amendments are no verdict
        # each name's identity once: the log holds a row an hour of each. Two names can be one repo (a sub-folder's key since
        # dropped): the newest row stands, and of one pass's the repo's own, the shorter name
        for name, count in sorted(counts.items(), key=lambda c: -len(c[0])):
            repo = self.repo_identity(name)
            if repo and not self.fence.key_hidden(repo) and count[0] >= self.filed.get(repo, count)[0]:
                self.filed[repo] = count
        return out

    def bug_words(self, wait, latent, *road):
        """(approve_why, approve_waits, approvable, wait) of a bug that WAITs so: no word starts a LATENT one, and a held
        one that no approve starts as it stands (ROAD, approve_road's arguments) says why, not that one would."""
        never, waits, approvable = (backlog_bugs.LATENT_WHY, None, False) if latent else self.approve_road(*road)
        why = never if never or approvable else "the desk's verdicts are unread"
        if wait == backlog_bugs.HELD_WHY and not approvable:
            wait = why if why.startswith("held: ") else "held: " + why
        return why, waits, approvable, wait

    def approve_road(self, ops, row, filers, v, head, repo, outside):
        """(never, waits, approvable) for one bug (S19): a bug outside the unattended class (OUTSIDE) that an owner's
        approve may start is no blocked item: rank lists it as a word, the Course doc asks its approve, and the starter
        judges it on that road alone. FILERS: (the machine account, the owner)."""
        if outside:
            scan = getattr(ops, "held_classes", None)
            if not callable(scan):
                return "held classes unread", None, False
            held = scan(str(row.get("title") or "") + "\n" + str(row.get("body") or ""), None)
            if held:
                return "held: %s" % ", ".join(held), None, False
        filer = ops.filer_of(row, *filers) if hasattr(ops, "filer_of") else None
        never, waits = approve_judgement(v, head, repo, filer) if outside \
            else ("inside the unattended class: the desk's label starts it", None)
        return never, waits, never is None and self.states.get("bug_verdicts") == "ok"

    def bugs(self):
        words, why = self.common.config_read("helm/logbook-repo")
        slug = (words or [None])[0]
        if why or not isinstance(slug, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", slug):
            self.states["bugs"] = "logbook unread or not configured"
            return
        origins = [k for k, v in (self.fence.reg.get("repos") or {}).items()
                   if isinstance(v, dict) and isinstance(v.get("github"), str) and v["github"].casefold() == slug.casefold()]
        # a scoped read leaves the shared logbook out only when it is confidential, never merely out of view
        if any(self.fence.key_hidden(k) and not self.fence.out_of_view(k) for k in [slug, *origins]):
            self.states["bugs"] = "logbook source fenced; item counts unavailable"
            return
        ops = load_peer("ops")
        if ops is None or not hasattr(ops, "head_fields"):
            self.states["bugs"] = "lighthouse ops absent; bugs skipped"
            return
        raw = None if os.environ.get("PLAN_NO_GH") else run(["gh", "api", "--paginate", "--slurp",
                    "repos/" + slug + "/issues?state=open&labels=bug&per_page=100"])
        try:
            pages = json.loads(raw) if raw is not None else None
        except ValueError:
            pages = None
        if not isinstance(pages, list) or not all(isinstance(p, list) for p in pages):
            self.states["bugs"] = "logbook bugs unread"
            return
        self.states["bugs"] = "ok"
        verdicts, seen, keyed, untargeted = self.bug_verdicts(), {}, {}, 0
        # R6's filer (S19): the registry's machine account or the owner's login (`helm/mention`), as the desk reads it
        filers = (self.fence.reg.get("machine_account") if isinstance(self.fence.reg.get("machine_account"), str)
                  else None, ops.owner_login() if hasattr(ops, "owner_login") else None)
        for row in (r for page in pages for r in page):
            if not isinstance(row, dict) or type(row.get("number")) is not int or row["number"] <= 0 or not isinstance(row.get("labels"), list):
                self.states["bugs"] = "some bugs unread"
                continue
            labels = label_names(row["labels"])
            if row.get("state") != "open" or "pull_request" in row or "bug" not in labels or labels & set(ops.ALARM_KINDS):
                continue
            head = bug_head(ops, row.get("body"))
            if head is None:
                # a malformed head is no confidential item: counted on the source's own state (S9's landing review)
                untargeted += 1
                continue
            target = head.get("Repo") or (origins[0] if len(origins) == 1 else None)
            registered = target in (self.fence.reg.get("repos") or {})
            if not registered:
                untargeted += 1  # no head and no registered logbook, or an unregistered Repo: unknown, not hidden
                continue
            ref = issue_identity(slug + "#" + str(row["number"]))
            sid = head.get("Key", "")
            key = "bug:" + (sid if re.fullmatch(r"[\w-]{1,24}", sid) else ref)
            # Identity is shared across views, even when another member's target is fenced or out of view.
            seen.setdefault(key, set()).add(ref)
            repo = self.repo_identity(target)
            if not repo or self.fence.key_hidden(repo):
                if not (repo and self.fence.outside(repo)):  # out of a scoped read's view: left out uncounted
                    self.fence.fenced_items += 1
                continue
            size = head.get("Size")
            aliases = {ref} | {issue_identity(k + "#" + str(row["number"])) for k in origins}
            v = next((v for k, v in reversed(verdicts.items()) if k in aliases), {})
            failed, takeable, word, desk, wait = bug_judgement(v, head, labels, repo)
            if takeable and self.states.get("bug_verdicts") != "ok":
                # an unread verdict log may hide the desk's veto: blocked here, so rank gives the bug no Sailing slot
                # that the starter would only refuse (the S10 landing review)
                takeable, wait = False, "the desk's verdicts are unread"
            num = row["number"] if isinstance(row.get("number"), int) and not isinstance(row.get("number"), bool) else None
            node_id = row.get("node_id") if isinstance(row.get("node_id"), str) and row.get("node_id").strip() else None
            latent = desk_state(head, labels, v) == "latent"
            approve_why, waits, approvable, wait = self.bug_words(
                wait, latent, ops, row, filers, v, head, repo, word and not takeable)
            i = item(repo, "bug", key, str(row.get("title") or ref), lines=BUG_LINES.get(size),
                     size=size if size in BUG_LINES else None, approvable=approvable,
                     approve_why=approve_why, approve_waits=waits,
                     class_sails=not word, decisions=int(word), blocked=not takeable and not approvable,
                     blocked_why=wait if not takeable and not word else None, word_why=wait if word else None,
                     failed_attempt=failed, at_sea=not failed and "ops:auto" in labels,
                     labelled_takeable="ops:takeable" in labels, latent=latent,
                     latent_why=latent_refusal(ops, v, row, repo, filers) if latent else None,
                     issue_ref=ref, issue_url="https://github.com/" + slug + "/issues/" + str(row["number"]),
                     desk_verdict=desk, wait_why=wait, takeable=bool(takeable), node_id=node_id, issue_slug=slug, issue_number=num,
                     issue_key=sid if re.fullmatch(r"[\w-]{1,24}", sid) else None,
                     issue_auto=head.get("Auto"), issue_reversible=head.get("Reversible"),
                     issue_where=head.get("Where"), done_means=head.get("Done means"),
                     # S23: the files its Where names, the first its own: a lead's riders share it (the desk's reader)
                     where_files=ops.where_files(head.get("Where")) if callable(getattr(ops, "where_files", None)) else [],
                     evidence=bug_evidence(row.get("body"), head), **s24_fields(row, head, filers, ops))
            keyed.setdefault(key, []).append(i)
            self.add(i, repo)
            self.bug_aliases.setdefault("bug:" + ref, i["key"])
        for key, members in keyed.items():
            if len(seen[key]) > 1:
                for conflict in members:
                    conflict.update(class_sails=False, decisions=1, blocked=True, blocked_why=None, approvable=False,
                                    approve_why="duplicate Key; needs repair",
                                    word_why="duplicate Key; needs repair", wait_why="duplicate Key; needs repair")
                    # Every visible member takes its own reference; no hidden member's fields leave the source.
                    conflict["key"] = conflict["source"] = "bug:" + conflict["issue_ref"]
                    self.bug_aliases["bug:" + conflict["issue_ref"]] = conflict["key"]
        if untargeted and self.states["bugs"] == "ok":
            self.states["bugs"] = "%d bugs name no known target repo" % untargeted

    def ideas(self):
        import backlog_ideas
        rows = peer_read("sparks", ["acts", "--days", str(backlog_ideas.READ_DAYS)])
        self.states["ideas"] = "ok" if isinstance(rows, list) else "unread or sparks absent (or another host)"
        if isinstance(rows, list):
            backlog_ideas.collect(self, rows)

    def external(self):
        d = peer_read("soundings", ["list", "--json"])
        rows = d.get("entries") if isinstance(d, dict) else None
        self.states["soundings"] = "ok" if isinstance(rows, list) else "soundings unread or absent"
        pool = self.repo_identity(d.get("queue")) if isinstance(d, dict) else None
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict) or not isinstance(r.get("slug"), str) or not r["slug"] or r.get("state") in ("done", "dropped", "killed", "parked"):
                continue
            repo = self.repo_identity(r.get("repo")) if r.get("repo") else pool
            if not repo or (d.get("queue") and not pool):  # unknown source or destination is never assumed open
                self.fence.fenced_items += 1
                continue
            key = "ideas:proposals/" + r["slug"]
            i = item(repo, "proposal", key, r["title"] if isinstance(r.get("title"), str) and r["title"] else r["slug"],
                     at_sea=r.get("state") in ("scheduled", "launched", "running", "dispatched"),
                     citations=citations(str(r.get("source_key") or "")), word_why="proposal needs an owner's word")
            self.add_external(i, repo, d, r, origin=pool)
        # These producers land later. Absence is optional; a malformed existing file is unread.
        paths = {"evolve": Path(os.environ.get("EVOLVE_STATE") or Path(self.common.LOG_DIR) / "aurora" / "evolve") / "candidates.json",
                 "tidy": Path(self.common.LOG_DIR) / "tidy" / "last-report.json"}
        for source, path in paths.items():
            if self.fence.source_hidden(path):
                self.states[source] = "source location fenced; item counts unavailable"
                continue
            data = read_json(path)
            if data is None:
                self.states[source] = "unread" if path.exists() or path.is_symlink() else "absent (optional)"
                continue
            rows = data.get("candidates" if source == "evolve" else "followups") if isinstance(data, dict) else None
            self.states[source] = "ok" if isinstance(rows, list) else "unread"
            for r in rows if isinstance(rows, list) else []:
                if not isinstance(r, dict) or r.get("state") in ("done", "killed", "dropped"):
                    continue
                repo = self.repo_identity(r.get("repo") or r.get("project"))
                # Scope-only records may be fenced without resolving their repo; otherwise the
                # producer must identify a repo. Never guess a public repo for an unknown row.
                if not repo:
                    self.fence.fenced_items += 1
                    continue
                rid = r.get("action_id") if source == "evolve" else (str(r.get("class", "")) + ":" + str(r.get("key", "")))
                if not isinstance(rid, str) or not rid or rid == ":":
                    self.states[source] = "some rows unread"
                    continue
                # D2-B: a TODO item two whole-item sorts a day apart called `auto` (tidy's C11 row), on its text as sorted
                if source == "tidy" and r.get("class") == "C11" and isinstance(r.get("auto_sorts"), int) \
                        and not isinstance(r.get("auto_sorts"), bool) and r["auto_sorts"] >= 2 \
                        and isinstance(r.get("source_key"), str) and isinstance(r.get("sha"), str):
                    self.takeable[r["source_key"]] = r["sha"]
                i = item(repo, source, source + ":" + rid, str(r.get("title") or r.get("what") or rid),
                         citations=citations(str(r.get("source_key") or r.get("item_key") or "")),
                         at_sea=r.get("state") in ("running", "queued", "started"),
                         word_why="candidate needs an owner's word")
                self.add_external(i, repo, data, r)

    def repo_identity(self, value):
        if not isinstance(value, str) or not value:
            return None
        try:
            original = Path(value).expanduser()
            location = original if original.is_absolute() else self.common.PROJECTS / original
            # Judged where it lives: a relative value is under the projects folder, never the process's cwd.
            if self.fence.source_hidden(location):
                return None
            key = self.common.repo_key(str(location))
        except (OSError, RuntimeError, ValueError):
            return None   # a malformed value (`~nobody/x`, a NUL): an unknown repo, fenced by its caller
        # A private path below a known public checkout must not lose its identity
        # when a queue file or candidate is resolved to its enclosing repository.
        for candidate in (key, *(str(p) for p in Path(key).parents)):
            if any(self.fence.matches(candidate, name, scope) for name, scope in self.fence.conf.items()):
                return candidate
        keys = set(self.repos) | set(self.fence.reg.get("repos") or {})
        return next((k for k in sorted(keys, key=lambda k: (-len(k), k)) if key == k or key.startswith(k + "/")), None)

    def git(self, root, *args):
        return run(["git", "-C", root, *args])

    def entry_brief(self, root, branch):
        """A queued or running entry's branch with no ref here is fetched (its remote-tracking ref only) in the
        starter's own non-dry pass, or its work cannot be read: "not at sea" would then be a guess, so the branches
        read says unread."""
        if not re.fullmatch(r"claude/[\w./-]+", branch) or ".." in branch:
            if self.states.get("branches") in (None, "ok"):
                self.states["branches"] = "some branch briefs unread"
            return
        for ref in (branch, "origin/" + branch):
            if self.git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}"):
                return
        if not getattr(self, "fetch_entries", False) or self.git(
                root, "fetch", "--quiet", "--no-tags", "--refmap=", "origin",
                "+refs/heads/%s:refs/remotes/origin/%s" % (branch, branch)) is None \
                or not self.git(root, "rev-parse", "--verify", "--quiet", "origin/%s^{commit}" % branch):
            if self.states.get("branches") in (None, "ok"):
                self.states["branches"] = "some branch briefs unread"

    def mark_sea(self, keys, source):
        """Put KEYS at sea, remembering SOURCE (a branch name without its remote, or `pr:<head>`) for each."""
        keys = set(keys)
        self.sea.update(keys)
        for k in keys:
            self.sea_by.setdefault(k, set()).add(source)

    def at_sea(self, key, root):
        if self.fence.hidden(key):
            return
        docs = [d for k, d in self.docs if k == key]
        refs = self.git(root, "for-each-ref", "--format=%(refname)", "refs/heads/claude/", "refs/remotes/origin/claude/")
        if refs is None:
            self.states["branches"] = "unread"
            return
        workflow = read_json(root / ".claude/workflow.json")
        main = workflow.get("main", "main") if isinstance(workflow, dict) else "main"
        base = "origin/" + main if self.git(root, "rev-parse", "--verify", "origin/" + main) else main
        prs = self.gh_prs(root)
        if isinstance(prs, list):
            self.states.setdefault("prs", "ok")
        else:
            self.states["prs"] = "unread"
        prs = prs if isinstance(prs, list) else []
        self.prs[key] = prs
        seeds = None if os.environ.get("PLAN_NO_WHARF") else peer_read("pickup", ["seeds", "--repo", root, "--no-fetch"],
                                                                        as_json=False, timeout=SEEDS_TIMEOUT)
        if seeds is not None:
            self.states.setdefault("seeds", "ok")
        else:
            self.states["seeds"] = "pickup unread or absent"
        branches = set(refs.splitlines())
        pr_branches = {}
        for r in self.entries:
            if isinstance(r, dict) and r.get("state") in LIVE_ENTRY and self.repo_identity(r.get("repo")) == key:
                branch = r.get("branch")
                topic = r.get("topic")
                if branch:
                    if not isinstance(branch, str):
                        if self.states.get("branches") in (None, "ok"):
                            self.states["branches"] = "some branch briefs unread"
                        continue
                    branches.update([branch, "origin/" + branch])
                    self.entry_brief(root, branch)
                elif isinstance(topic, str) and topic:
                    branches.update(ref for ref in refs.splitlines() if re.sub(r"^\d{4}-\d{2}-\d{2}-", "", ref.rsplit("/", 1)[-1]) == topic)
        if seeds:
            branches.update(re.findall(r"·\s+(claude/\S+)\s+in\s+", seeds))
        for p in prs:
            if not isinstance(p, dict):
                continue
            keys = brief_keys(str(p.get("body") or ""), key, docs, root=root)
            self.mark_sea(keys, "pr:%s" % p.get("headRefName"))
            labels = label_names(p.get("labels"))
            topic = str(p.get("headRefName") or "").rsplit("/", 1)[-1]
            bug = re.fullmatch(r"(?:\d{4}-\d{2}-\d{2}-)?bl-bug-([1-9]\d*)-[\w-]+", topic)
            if "ops:auto" in labels and bug and not any(k.startswith("bug:") for k in keys):
                self.mark_sea((i["key"] for i in self.items if i["kind"] == "bug" and i["project"] == key
                               and i["issue_ref"].endswith("#" + bug.group(1))), "pr:%s" % p.get("headRefName"))
            # An open PR may have no local ref (a different builder or a fork). Read its brief
            # directly as data through GitHub, never by fetching or checking out the branch.
            if p.get("number") and self.git(root, "cat-file", "-e", str(p.get("headRefOid")) + "^{commit}") is None:
                self.pr_briefs(p, root, key, docs)
            if p.get("headRefOid"):
                branches.add(p["headRefOid"])
                pr_branches[p["headRefOid"]] = p.get("headRefName")
        seen = set()
        for ref in sorted(branches):
            oid = self.git(root, "rev-parse", "--verify", ref + "^{commit}")
            branch = pr_branches.get(ref, ref)
            identity = (oid, branch.rsplit("/", 1)[-1] if branch else None)
            if not oid or identity in seen:
                continue
            seen.add(identity)
            # Old refs that are already in main are not open work.
            if self.git(root, "merge-base", "--is-ancestor", ref, base) is not None:
                continue
            files = self.git(root, "ls-tree", "-r", "--name-only", ref, "--", "docs/handoff/")
            if files is None:
                if self.states.get("branches") in (None, "ok"):
                    self.states["branches"] = "some branch briefs unread"
                continue
            path = selected_brief(files.splitlines(), branch)
            if path:
                text = self.git(root, "show", ref + ":" + path)
                if text is None:
                    if self.states.get("branches") in (None, "ok"):
                        self.states["branches"] = "some branch briefs unread"
                elif text:
                    self.mark_sea(brief_keys(text, key, docs, root=root), sea_source(branch))
                    self.rides += [((None, r), (None, ld)) for r, ld in brief_riders(text)]
        self.states.setdefault("branches", "ok")

    def gh_prs(self, root):
        # gh is an executable, not a Regatta peer; never fetch the repository to read a PR.
        if os.environ.get("PLAN_NO_GH"):
            return None
        text = run(["gh", "pr", "list", "--state", "open", "--limit", "1000", "--json", "number,headRefName,headRefOid,body,headRepository,headRepositoryOwner,labels"], root)
        try:
            return json.loads(text) if text is not None else None
        except ValueError:
            return None

    def pr_briefs(self, pr, root, key, docs):
        owner = (pr.get("headRepositoryOwner") or {}).get("login")
        repo = (pr.get("headRepository") or {}).get("name")
        oid = pr.get("headRefOid")
        if not all(isinstance(x, str) and re.fullmatch(r"[\w.-]+", x) for x in (owner, repo, oid)):
            self.states["prs"] = "some PR briefs unread"
            return
        text = run(["gh", "pr", "view", str(pr["number"]), "--json", "files"], root)
        try:
            files = json.loads(text or "null")
            files = files.get("files") if isinstance(files, dict) else None
        except ValueError:
            files = None
        if not isinstance(files, list):
            self.states["prs"] = "some PR briefs unread"
            return
        from urllib.parse import quote
        path = selected_brief((r.get("path") for r in files if isinstance(r, dict)), pr.get("headRefName"))
        if path:
            content = run(["gh", "api", "repos/" + owner + "/" + repo + "/contents/" + quote(path, safe="/") + "?ref=" + oid], root)
            try:
                record = json.loads(content or "null")
                if not isinstance(record, dict) or record.get("encoding") != "base64":
                    raise ValueError()
                brief = base64.b64decode(record["content"]).decode("utf-8")
            except (ValueError, KeyError, UnicodeError):
                self.states["prs"] = "some PR briefs unread"
                return
            self.mark_sea(brief_keys(brief, key, docs, root=root), "pr:%s" % pr.get("headRefName"))
            self.rides += [((None, r), (None, ld)) for r, ld in brief_riders(brief)]

    def set_of(self, project, rel):
        """{slug: rel} of the nested set `rel` is in, the entry's under "entry" — keel's set_names over the
        working tree these docs were read from; {} when it is in none, {"?": None} when a sibling was fenced or
        unreadable and no set was found (the set may be hidden behind it)."""
        memo = self.__dict__.setdefault("_sets", {})
        if (project, rel) not in memo:
            out = {}
            try:
                d = (Path(self.repos[project]) / rel).parent
                names = sorted(p.name for p in d.glob("*.md"))
                # a fenced sibling is never read: keel sees it as a file with no text
                refused = []
                def read(n):
                    if self.fence.source_hidden(d / n):
                        refused.append(n)
                        return None
                    try:
                        return (d / n).read_text(encoding="utf-8")
                    except (OSError, UnicodeError):
                        refused.append(n)   # unreadable is unknown, as fenced is: keel's own reader says None
                        return None
                st = self.keel.set_names(Path(rel).name, names, read)
                if not st and refused:
                    # the set may be hidden behind a fenced entry: name no slug, so `entry D1` reads unresolved
                    # rather than as this doc's own D1
                    out = {"?": None}
                elif st:
                    base = Path(rel).parent
                    out = {k: (base / n).as_posix() for k, n in st["slugs"].items()}
                    out["entry"] = (base / st["entry"]).as_posix()
            except (Exception, SystemExit):
                out = {}
            memo[(project, rel)] = out
        return memo[(project, rel)]

    def dependencies(self, i):
        if i["kind"] != "step":
            return
        own = self.docs[(i["project"], i["doc"])]
        for dep in i["after"]:
            refs = re.findall(r"\b[SD]\d+\b", dep)
            doc_names = re.findall(r"(?:[\w.-]+/)*[\w-]+\.md", dep)
            target = own
            qualified = re.match(r"([\w./-]+):(?=[\w./-]+\.md)", dep)
            dep_repo = self.repo_identity(qualified.group(1)) if qualified else i["project"]
            if doc_names:
                hits = [v for (k, d), v in self.docs.items() if k == dep_repo and
                        (d == doc_names[0] or Path(d).name == doc_names[0])]
                target = hits[0] if len(hits) == 1 else None
            if refs:
                used = []
                # a filler word (`step S1`, `S1 and D1`, any case) or a ref (`S3 S1`) is never read as a set slug;
                # a slug is read whole, hyphens and all (`in-flight S2`), as keel's ref() reads it
                for m in re.finditer(r"(?:(?<![\w-])(?!(?i:of|in|steps?|and|the|done)(?![\w-])|[SD]\d+(?![\w-]))([\w-]+)\s+)?\b([SD]\d+)\b", dep):
                    ref, where = m.group(2), target
                    # keel's set-relative form: `entry D1`, `<member slug> S2`, judged in that file of the set
                    if m.group(1) and not doc_names:
                        sets = self.set_of(i["project"], i["doc"])
                        rel = sets.get(m.group(1)) or (i["doc"] if m.group(1) == "entry" and not sets else None)
                        if rel:
                            where = self.docs.get((i["project"], rel))
                            used.append(m.group(1))
                        elif "?" in sets:
                            where = None   # a set hidden behind a fenced file: the ref is owed, never this doc's own
                    if ref.startswith("S") and (not where or where["steps"].get(ref, {}).get("status") not in ("done", "superseded")):
                        i["blocked"], i["blocked_why"] = True, dep + " is not done"
                    if ref.startswith("D") and (not where or ref not in where["decisions"] or ref in where["open"]):
                        i["decisions"] = max(1, i["decisions"])
                        i["word_why"] = dep + " needs an answer"
                rest = dep
                for text in doc_names + used + ([qualified.group(0)] if qualified else []):
                    rest = rest.replace(text, " ")
                # refs as whole words: `S1` must not eat the start of `S10`
                rest = re.sub(r"\b(?:%s)\b" % "|".join(map(re.escape, refs)), " ", rest)
                rest = re.sub(r"\b(?:of|in|step|steps|and|the|done)\b|[\s`#():;.-]", "", rest, flags=re.I)
                if rest:
                    i["blocked"], i["blocked_why"] = True, dep + " is unresolved"
                continue
            # `#459`, `PR #459`, or the docs' `<repo>#459` when <repo> is this step's own repo; another repo's is unread
            pr = re.fullmatch(r"(?:PR\s*)?([\w.-]+(?:/[\w.-]+)?)?#(\d+)(?:\s+(?:merged|landed))?", dep, re.I)
            if pr and pr.group(1) and pr.group(1).split("/")[-1] != i["project"].split("/")[-1]:
                pr = None
            if os.environ.get("PLAN_NO_GH") and pr:
                done = False
            elif pr:
                # an owner-qualified `<owner>/<name>#N` names that repo's PR, never this checkout's PR N
                where = ["--repo", pr.group(1)] if pr.group(1) and "/" in pr.group(1) else []
                v = run(["gh", "pr", "view", pr.group(2)] + where + ["--json", "mergedAt"], self.repos[i["project"]])
                try:
                    done = bool(json.loads(v or "{}").get("mergedAt"))
                except ValueError:
                    done = False
            elif re.fullmatch(r"claude/[^\s`]+(?:\s+(?:landed|landing|merged))?", dep.replace("`", "")):
                branch = dep.replace("`", "").split()[0]
                root = self.repos[i["project"]]
                # a branch built on another host is here as origin's ref alone: pruned only when neither is
                tip = self.git(root, "rev-parse", "--verify", branch) or self.git(root, "rev-parse", "--verify", "origin/" + branch)
                if not tip and not os.environ.get("PLAN_NO_GH"):
                    # no ref here: origin's own answer, never "landed" under any merged PR of that head name
                    # (issue [backlog-s4-reads]); a branch origin still holds keeps its tip, and an unread origin holds
                    remote = self.git(root, "ls-remote", "origin", "refs/heads/" + branch)
                    tip = remote.split()[0] if remote and remote.split() else None if remote is not None else "unread"
                raw = None if os.environ.get("PLAN_NO_GH") else run(["gh", "pr", "list", "--head", branch,
                    "--state", "merged", "--json", "headRefOid,mergedAt"], root)
                try:
                    merged = json.loads(raw or "null")
                    # A landed branch is pruned once GitHub deletes it: no ref left is no newer work. A ref
                    # still here must be the merged head, or it holds work past the merge.
                    done = bool(isinstance(merged, list) and any(isinstance(p, dict) and
                        p.get("mergedAt") and (not tip or p.get("headRefOid") == tip.strip()) for p in merged))
                except ValueError:
                    done = False
            else:
                done = False
            if not done:
                i["blocked"], i["blocked_why"] = True, dep + " is unresolved"

    def collect(self):
        for key, root in self.repos.items():
            self.steps(key, root)
            self.todos(key, root)
        self.external()
        self.ideas()
        self.bugs()
        for key, root in self.repos.items():
            self.at_sea(key, root)
        self.sea = {self.bug_aliases.get(k, k) for k in map(issue_identity, self.sea)}
        by = {}
        for k, srcs in self.sea_by.items():
            by.setdefault(self.bug_aliases.get(issue_identity(k), issue_identity(k)), set()).update(srcs)
        for i in self.items:
            self.dependencies(i)
            if i["kind"] == "bug":   # what reads a bug at sea; its own label counts as one more reason
                i["sea_by"] = sorted(by.get(i["key"], set()) | ({"label:ops:auto"} if i["at_sea"] else set()))
                if i.get("failed_attempt"):
                    i["live_run"] = bug_queue_live(i, self.entries if self.states.get("queue") == "ok" else None)
            i["at_sea"] = not i.get("failed_attempt", False) and (i["at_sea"] or i["key"] in self.sea)
            if i["kind"] == "todo" and i.get("sha") and self.takeable.get(i["key"]) == i["sha"]:
                i.update(takeable=True, class_sails=True, word_why=None)
        self.ride()
        return self.items

    def started_rides(self):
        """(rider, lead) pairs of the starter's own record on this host (backlog_start's backlog-started.json): each
        bug's newest start row and the riders it carried, so a group whose seed branch is pruned still holds its riders
        while its lead is out (a merged fix waits for its proof). A record that does not read adds none: the briefs
        still say it where their branches stand."""
        d = read_json(self.common.CONFIG / "state" / "helm" / "backlog-started.json")
        rows = d.get("rows") if isinstance(d, dict) and isinstance(d.get("rows"), list) else []
        newest = {}
        for r in rows:
            if isinstance(r, dict) and r.get("kind") == "bug" and isinstance(r.get("at"), (int, float)):
                lead = r.get("node_id") or r.get("key")
                if isinstance(lead, str) and (lead not in newest or r["at"] >= newest[lead]["at"]):
                    newest[lead] = r
        return [((x.get("node_id"), x.get("key")), (r.get("node_id"), r.get("key"))) for r in newest.values()
                for x in r.get("riders") or [] if isinstance(x, dict)]

    def ride(self):
        """S23: a rider reads at sea while the lead it rides with does (read before any ride is applied) and neither has
        failed: never started alone, never a second group's rider, meanwhile. Once the lead closes, fails or is out of
        view, a rider no fix named is the backlog's again as it was. The pairs: each brief's `Rider:` lines (the
        branch or pull request that carries it, any host) and this host's start record."""
        bugs = [i for i in self.items if i["kind"] == "bug"]
        by_node = {i["node_id"]: i for i in bugs if i.get("node_id")}
        by_key = {i["key"]: i for i in bugs}

        def find(ref):
            node, key = ref
            hit = by_node.get(node) if isinstance(node, str) else None
            if hit is None and isinstance(key, str):
                hit = by_key.get(self.bug_aliases.get(key, key))
            return hit
        sea = {id(i): i["at_sea"] for i in bugs}
        for rider, lead in self.rides + self.started_rides():
            r, ld = find(rider), find(lead)
            if r is None or ld is None or r is ld or not sea[id(ld)] or ld.get("failed_attempt") or r.get("failed_attempt"):
                continue
            r.update(at_sea=True, rider_of=ld["key"])
            r["sea_by"] = sorted(set(r.get("sea_by") or []) | {"rider:" + ld["key"]})

    def ci(self):
        """Read the pick anew. A rate absent from the lane remains null, never a guessed zero.

        ci-provider's pick currently prints text. Its pick, share state and share-lane
        moves select the matching optional usd_per_minute in the live ci-lanes file.
        """
        result = {}
        lanes = read_json(self.common.CONFIG / "lighthouse" / "ci-lanes.json")
        lanes = lanes if isinstance(lanes, dict) and isinstance(lanes.get("lanes"), list) else {"lanes": []}
        for key, root in self.repos.items():
            if self.fence.hidden(key):
                continue
            text = None if os.environ.get("PLAN_NO_GH") else peer_read("ci-provider", [root, "--pick", "--dry-run"], as_json=False)
            # The Linux-share lane wins when the pick names it; otherwise the whole-check lane.
            picks = re.findall(r"^\s+pick:\s+([^\s,(]+)", text or "", re.M)
            share = []
            share_on = None
            for variable, line in re.findall(r"^\s+share (CI_LINUX_ELSEWHERE|CI_LINUX_TARGET|CI_LINUX_RUNS_ON):\s+(.+)$", text or "", re.M):
                if variable == "CI_LINUX_ELSEWHERE":
                    final = line.rsplit("→", 1)[-1].strip()
                    share_on = bool(re.match(r"true\b", final))
                    if share_on:
                        share.extend(re.findall(r"\blane ([^\s:,)]+)", line))
                elif "→" in line:
                    # An enabled share's lane move may print only its target or
                    # runs-on change, without an ELSEWHERE line. A later off
                    # verdict still overrides these selections.
                    share.extend(re.findall(r"\blane ([^\s:,)]+)", line))
            if share and share_on is not False:
                picks = share
            lane = next((r for r in lanes.get("lanes", []) if isinstance(r, dict) and picks and r.get("name") == picks[-1]), None)
            price = lane.get("usd_per_minute") if lane else None
            if isinstance(price, bool) or not isinstance(price, (float, int)) or not math.isfinite(price) or price < 0:
                price = None
            result[key] = {"lane": picks[-1] if picks else None, "usd_per_minute": price,
                           "state": "ok" if picks and lane else "unread", "rate_state": "ok" if price is not None else "unread"}
        return result

    def infra(self):
        valid = [r for r in self.entries if isinstance(r, dict)]
        states = {"queue_waiting": sum(r.get("state") == "queued" for r in valid) if self.states["queue"] == "ok" else None,
                  "queue_running": sum(r.get("state") == "running" for r in valid) if self.states["queue"] == "ok" else None,
                  "backlog_queued": None, "start_floor": {}}
        for provider in ("claude", "codex", "antigravity"):
            text = peer_read("dispatch-queue", ["start-floor", "--provider", provider], as_json=False)
            states["start_floor"][provider] = text.strip() if text and text.strip() in ("low", "normal", "high", "force") else None
        return states

    def course_url(self):
        # S3 owns the Course branch. Read only its explicitly published https URL, no repo path
        # fabricated into a link and no token-bearing URLs allowed through to the page.
        state = read_json(self.common.CONFIG / "state" / "helm" / "backlog-course.json")
        text = state.get("url") if isinstance(state, dict) else None
        from backlog import course_url
        return course_url(text)

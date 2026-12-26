#!/usr/bin/env python3
"""runwhy — the reason a run record states (the issue loop's S6, docs/issue-loop-2026-11-21.md R16, G5).

  runwhy.py record --topic T [--brief PATH] [--start NAME] [--probe] [--by WORD] [--session ID] [--manager ID] [--depth N]
                     one line of JSON, the record's `why`: {"kind", "ref", "by"}
  runwhy.py verb --brief PATH
                     prints `fix` and exits 0 when the brief has an `Issue:` line (dispatch names that run
                     `fix-<topic>`, the core's SESSION_VERBS); exits 1 otherwise, printing nothing
  runwhy.py work --repo DIR --branch B [--brief PATH]
                     the branch's frozen planning record (work-sizing S2) as JSON; DISPATCH_WORK hands it a carried
                     one. `null` when planning is unavailable; exits 2 on a malformed record
  runwhy.py links [--merge | --repo DIR --branch B --brief PATH]
                     what ties the run to other work (work-sizing S10), as JSON for its record: a fix round's kind and
                     brief blob (fix_links), or, for a merge run, the source work DISPATCH_WORK hands it; {} for neither
  runwhy.py estimate the prompt's `Estimate:` line from DISPATCH_WORK alone; `Estimate: unknown` for none or one that
                     does not read

dispatch writes `why` into every run record it makes (its chain_record, all three record calls), so a report of a
day's runs (plumb's day-report) can lead each row with its reason instead of deriving one. The kind, the first
that applies:
  - a `--start` (a launcher's run, no brief): the verb its NAME leads with (`finish · <topic>`, autofinish-run's
    landing), else `work`; ref: the topic;
  - `probe`: dispatch --probe, a start that only proves a session can run; ref: the topic;
  - `issue`: the brief's `Issue:` line (a bug the backlog's starter took, S10), its value the ref;
  - `step`: the brief's `Steps:` line, its value the ref (`S6 of docs/x.md`, `regatta:docs/x.md#S6`);
  - `task`: the brief's `Task:` line, its value the ref;
  - `none`: a brief with none of them, or none read; ref: the topic.
`by`, who asked: a start's `--by` word (autofinish-run passes its landing's: handed, lander, yolo, dnd, sweep,
typed…), else `skipper:<its id's first 8>` where a skipper sent the run, else `next` for a step an unattended run
started (the chain's depth above 1), else `dispatch` (a person's or a launcher's first start). Words only: a ref is
one line of at most REF_MAX characters, control characters dropped; nothing reads `why` to allow anything.
An optional `session` names the launching session, distinct from the new run's own id. The daily report joins
it to its vouched owner sessions; this label alone proves no person and grants no permission.
"""
import argparse
import hashlib
import importlib
import importlib.util
import itertools
import json
import os
import posixpath
import re
import subprocess
import sys
import time
from pathlib import Path

REF_MAX = 200
FROZEN_WORK = ("version", "original_id", "bundle_id", "kind", "members", "first_put_at", "planned", "shared_work")
VERBS_LEAD = re.compile(r"\s*(\w+)\s+·\s")   # as the core's session_name reads a lead, lower-cased below
LINE = {k: re.compile(r"^%s:[ \t]*(\S[^\n]*)$" % k, re.M) for k in ("Issue", "Steps", "Task")}
KINDS = (("Issue", "issue"), ("Steps", "step"), ("Task", "task"))
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
OUTSIDE = re.compile(r"(?:[^/]*:)?(?:/|~|\.\.(?:/|$))")   # a normalized doc no checkout holds, any `<repo>:` before it
NO_ISSUE = re.compile(r"[^\w#]*$|[\s`*_\"'(]*(?:none|no|n/a|not(?=\s+(?:filed|needed|required|applicable)\b))(?:\s+(?:yet|filed|open|known|needed|required|applicable|so\s+far|issues?|bugs?|for\s+(?:this|the)\s+(?:step|task)))*[\s`*_\"')]*(?:(?:[.,;:(\u2014\u2013]|-+(?=\s|$)).*)?$", re.I)
BUG_REF = re.compile(r"([\w.-]+/[\w.-]+#[1-9]\d*)(?![\w#])(?:[ \t]*(\[[\w-]{1,24}\]))?")   # wharf's pr reads the same shape


def clean(text):
    """One line of at most REF_MAX characters, control characters dropped, ends trimmed."""
    return CONTROL.sub("", str(text or "")).strip()[:REF_MAX].strip()


def read_brief(path):
    """The brief's text, or '' when it does not read (a run never refused for its reason)."""
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(64 * 1024)
    except OSError:
        return ""


FENCE = re.compile(r"^\s*(`{3,}|~{3,})")


def own_lines(text):
    """TEXT without its fenced blocks and `>` quotes: a brief that quotes an example `Issue:` line (a later step's
    brief describing the issue loop) is no fix of its own (round 2's review)."""
    keep, fence = [], None
    for line in (text or "").splitlines():
        m = FENCE.match(line)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark
                continue
            if mark[0] == fence[0] and len(mark) >= len(fence):   # only its own kind, as long or longer, closes it
                fence = None
                continue
        if fence is None and not line.lstrip().startswith(">"):
            keep.append(line)
    return "\n".join(keep)


def brief_reason(text):
    """(kind, ref) from a brief's first Issue:, Steps: or Task: line, in that order, outside its fenced blocks and
    quotes, or (None, None)."""
    text = own_lines(text)
    for key, kind in KINDS:
        m = LINE[key].search(text or "")
        if m and clean(m.group(1)):
            return kind, clean(m.group(1))
    return None, None


def by_of(by=None, manager=None, depth=1):
    if by:
        return clean(by)
    if manager:
        return "skipper:" + clean(manager)[:8]
    try:
        deep = int(depth) > 1
    except (TypeError, ValueError):
        deep = False
    return "next" if deep else "dispatch"


def why(topic, brief_text="", start=None, probe=False, by=None, manager=None, depth=1, verbs=None, session=None):
    """The record's `why`, {kind, ref, by}. VERBS: the verbs a start's NAME may lead with (the core's
    SESSION_VERBS), else any word; a lead is compared lower-cased, as the core does."""
    if start is not None:
        m = VERBS_LEAD.match(start or "")
        lead = m.group(1).lower() if m else None
        kind = lead if lead and (verbs is None or lead in verbs) else "work"
        ref = clean(topic)
    elif probe:
        kind, ref = "probe", clean(topic)
    else:
        kind, ref = brief_reason(brief_text)
        if not kind:
            kind, ref = "none", clean(topic)
    result = {"kind": kind, "ref": ref, "by": by_of(by, manager, depth)}
    if isinstance(session, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
        result["session"] = session
    return result


def core_verbs():
    """The core's SESSION_VERBS, or None where the core does not load (any lower-case lead word then counts)."""
    try:
        import os
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))  # cq: path-load the module lib finds the core
        import core_path  # noqa: E402 — the regatta core (C2)
        hooks = core_path.find_hooks()  # None where the core is missing; hooks() would exit 2 (code-quality S6)
        if hooks and str(hooks) not in sys.path:
            sys.path.insert(0, str(hooks))  # cq: path-load the core hooks hold common
        import common  # noqa: E402
        return tuple(common.SESSION_VERBS)
    except Exception:  # noqa: BLE001  # cq: broad-except a reason never stops a run; no core, any lead word
        return None


def load_common():
    """Put the core's hooks on sys.path, as core_verbs does: the CLI starts with only bin/ there, and a brief-less
    branch reads common before any sizing import would add it. ImportError where the core is missing."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))  # cq: path-load the module lib finds the core
    import core_path  # noqa: E402
    hooks = core_path.find_hooks()
    if hooks is None:
        raise ImportError("work planning has no discoverable core")
    if str(hooks) not in sys.path:
        sys.path.insert(0, str(hooks))  # cq: path-load the core hooks hold common
    import common  # noqa: E402,F401


class BadWork(ValueError):
    """A work record that is malformed: the one planning failure a dispatch, an enqueue or a seed refuses on. Any other
    exception while planning (core, peer, git or history) leaves the observation unknown."""


def handed_work():
    """The record DISPATCH_WORK carries, or None."""
    try:
        value = json.loads(os.environ.get("DISPATCH_WORK") or "null")
    except (ValueError, RecursionError):
        raise BadWork("DISPATCH_WORK is no JSON") from None
    return None if value is None else checked_work(value)


def checked_work(record):
    """Validate transported observations independently of later outcome fields."""
    if not isinstance(record, dict) or type(record.get("version")) is not int or record.get("version") != 1 or record.get("kind") not in ("bug", "step", "task"):
        raise BadWork("unreadable work version or kind")
    if any(not re.fullmatch(r"[0-9a-f]{24}", str(record.get(k) or "")) for k in ("original_id", "bundle_id")):
        raise BadWork("unreadable work identity")
    members = record.get("members")
    if not isinstance(members, list) or not members or any(
            not isinstance(m, str) or not m or len(m) > 64 * 1024 or CONTROL.search(m) for m in members):
        raise BadWork("unreadable work membership")
    if "planned" in record:
        p = record["planned"]
        if not isinstance(p, dict) or any(p.get(k) is not None and (type(p[k]) is not int or p[k] < 0)
                                          for k in ("code", "tests", "doc_lines")):
            raise BadWork("unreadable planned counts")
        if (p.get("code") is None) != (p.get("tests") is None) or type(record.get("first_put_at")) is not int or record["first_put_at"] < 0:
            raise BadWork("incomplete planning observation")
    return json.loads(json.dumps(record))


def work_sizer():
    """Resolve the same-module peer for CLI and source-loaded callers alike."""
    try:
        import blueprintlib as bp
    except ModuleNotFoundError:
        import common
        bp = common.load_source("work_sizing", str(Path(__file__).with_name("blueprintlib.py")))
    try:
        importlib.import_module("size_split")
    except ImportError:
        import core_path
        if core_path.find_hooks() is None:
            raise ImportError("work planning has no discoverable core") from None
    bp.size_reader()
    return bp


def step_path(project, doc, keel=None, ref="HEAD"):
    """Normalize identity paths even when the optional Course reader is absent."""
    doc = os.path.expanduser(doc)
    parts = Path(str(project)).parts   # a worktree's repo is the folder that holds its .claude
    own = (parts[parts.index(".claude", 1) - 1] if ".claude" in parts[1:] else parts[-1] if parts else "") + ":"
    if doc.lower().startswith(own.lower()):
        doc = doc[len(own):]
    if not doc.startswith("/"):
        return posixpath.normpath(doc)
    if keel:
        doc = keel.brief_doc_rel(project, ref, doc)[0] or doc
    if doc.startswith("/"):
        listed = subprocess.run(["git", "-C", str(project), "worktree", "list", "--porcelain", "-z"],
                                capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        roots = [str(project)] + [os.fsdecode(x[len(b"worktree "):]) for x in listed.stdout.split(b"\0")
                                 if x.startswith(b"worktree ")]
        path = os.path.realpath(doc)
        for root in sorted({os.path.realpath(r) for r in roots}, key=len, reverse=True):
            if path.startswith(root.rstrip("/") + "/"):
                doc = path[len(root.rstrip("/")) + 1:]
                break
    return posixpath.normpath(doc)


def task_member(text):
    """A task's member is a digest of its Task text, never the text: work.json and queue entries reach the fleet
    refs every host clones, guarded repos included, and a guarded repo's words never leave the Mac."""
    return "task:" + hashlib.sha256(CONTROL.sub("", text).strip().encode()).hexdigest()[:24]


def step_member(doc, sid):
    """A doc outside the repo is a digest: its path names a login and what lies outside the repo (task_member)."""
    return "%s#%s" % ("doc:" + task_member(doc).split(":", 1)[1] if OUTSIDE.match(doc) else doc, sid)


def bug_member(value, task=""):
    """An `Issue:` or `Rider:` line's member: its reference and bracketed key alone, a digest where neither reads,
    since prose typed after them would reach the fleet refs as a Task's text would (task_member). A value that names
    no issue number (`TBD`) is digested with TASK, the brief's Task text, so two such briefs never share one."""
    m = BUG_REF.match(value.strip())
    if not m and task and not re.search(r"#[1-9]", value):
        value = "%s\n%s" % (value.strip(), task)
    return " ".join(filter(None, m.groups())) if m else "issue:" + task_member(value).split(":", 1)[1]


def outcome(kind, member):
    """What a member's identity is made of: a bug's reference without its key, which an issue may gain, lose or change."""
    return member.split(" [", 1)[0].lower() if kind == "bug" else member


def work_header(text):
    """The brief's one `Work:` header as a dict, or None. A `Work:` line whose value is no JSON object is prose
    (a brief may say "Work: the parser and its tests"); an object that fails checked_work still refuses."""
    found = []
    for value in re.findall(r"^Work: (.+)$", own_lines(text), re.M):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            continue
        if isinstance(parsed, dict):
            found.append((value, parsed))
    if len(found) > 1:
        raise BadWork("Work header given twice")
    return (found[0][0], checked_work(found[0][1])) if found else (None, None)


def sibling(name):
    """The file NAME.py beside this one, loaded by its path: a loader of this file need not have its folder on sys.path."""
    spec = importlib.util.spec_from_file_location("work_" + name, Path(__file__).with_name(name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)   # cq: path-load the same-module grammar must load without core configuration
    return mod


def work_intent(text, project, keel=None, ref="HEAD", fallback=None, raw=""):
    """Read outcome membership before loading sizing or configuration, including for carried retries. FALLBACK (the
    branch) stands for the outcome of a brief that states none, so two such briefs never share one. RAW: the whole
    brief, whose shell fences may hold the `keel step` call."""
    issue = LINE["Issue"].search(text)
    if issue and not NO_ISSUE.match(issue.group(1).strip()):
        task = LINE["Task"].search(text)
        lead = bug_member(issue.group(1), task.group(1) if task else fallback or "")
        return "bug", list(dict.fromkeys([lead] + [bug_member(x) for x in re.findall(r"^Rider: (.+)$", text, re.M)])), []
    # This same-module reader has no core dependency: a valid retry survives unavailable configuration.
    bd = sibling("briefdocs")
    steps = list(dict.fromkeys((step_path(project, doc, keel, ref), sid) for doc, sid in bd.work_steps(text, raw)))
    task = LINE["Task"].search(text)
    members = [step_member(*x) for x in steps] or [task_member(task.group(1) if task else fallback) if task or fallback else "unspecified"]
    return "step" if steps else "task", members, steps


def matches_intent(project, saved, kind, members):
    if saved["kind"] != kind:
        return False
    if outcome(kind, saved["members"][0]) == outcome(kind, members[0]):
        return True
    if kind != "step":
        return False
    left, right = (m.rsplit("#", 1) for m in (saved["members"][0], members[0]))
    return (len(left) == len(right) == 2 and left[1] == right[1]
            and step_path(project, left[0]) == step_path(project, right[0]))


def same_original(project, old, new):
    """Legacy step spellings are aliases; a changed task or lead is another outcome."""
    if old["kind"] != new["kind"]:
        return False
    if old["original_id"] == new["original_id"]:
        return True
    if old["kind"] != "step":
        return False
    left, right = (w["members"][0].rsplit("#", 1) for w in (old, new))
    return (len(left) == len(right) == 2 and left[1] == right[1]
            and step_path(project, left[0]) == step_path(project, right[0]))


def made_here(project, saved):
    """Whether this repo made a header's id: a committed brief may be seeded again in another repo, whose step or
    task of the same name is other work. A step's member names no repo, so only the id says."""
    try:
        import common
    except ImportError:
        return True
    keys, first = {repo_id(project), common.repo_key(project)}, saved["members"][0]
    return saved["original_id"] in {hashlib.sha256((k + "\n" + m).encode()).hexdigest()[:24]
                                    for k in keys for m in (first, outcome(saved["kind"], first))}


def work_record(text, project, read_doc=None, previous=None, at=None, sizer=None, keel=None, ref="HEAD", fallback=None):
    """Version 1 planning record. Missing counts stay unknown; this grants no authority.

    Identity is outcome-based, so a reseed retains its family. The first observation
    wins through retries, even when a later brief sheds a rider or changes an estimate.
    """
    previous = checked_work(previous) if previous is not None else None
    if previous is not None and not text:
        return previous
    saved = work_header(text)[1]
    saved = saved if saved and made_here(project, saved) else None   # the queue's own carried record is never judged so
    raw, text = text, own_lines(text)
    try:
        kind, members, steps = work_intent(text, project, keel, ref, fallback, raw)
        for carried in (previous, saved):
            if carried and "planned" in carried and matches_intent(project, carried, kind, members):
                return carried
    except (OSError, subprocess.SubprocessError):
        if previous is not None:
            return previous   # an intent git could not read names no other outcome (as branch_work's unread brief)
        raise
    bp = sizer or work_sizer()
    size = bp.size_reader()
    import common
    try:
        if keel is None and kind == "step":
            path = common.tool("keel")
            keel = common.load_source("work_keel", str(path)) if path else None
            kind, members, steps = work_intent(text, project, keel, ref, fallback, raw)
        key, dial = repo_id(project), common.repo_key(project)   # a linked checkout: one identity, its own name's limit
        digest = lambda value: hashlib.sha256((key + "\n" + value).encode()).hexdigest()[:24]
        outcomes = [outcome(kind, m) for m in members]
        identity = {"version": 1, "original_id": digest(outcomes[0]), "bundle_id": digest("\n".join(outcomes)),
                    "kind": kind, "members": members}
        for carried in (previous, saved):   # again: keel may resolve a spelling the first compare could not
            if carried and "planned" in carried and same_original(project, carried, identity):
                return carried
        if saved and same_original(project, saved, identity):
            # A shed member stays in the seeded bundle; one added since is another bundle, as the pair below counts it.
            grown = set(outcomes) - {outcome(kind, m) for m in saved["members"]}
            identity = dict(identity, original_id=saved["original_id"]) if grown else saved
    except (OSError, subprocess.SubprocessError):
        if previous is not None:
            return previous   # as above
        raise
    pairs, docs = [], []
    estimate = {tuple(map(int, m.groups())) if m else None for m in (
        re.match(r"code=([0-9]+)(?:[ \t]+|,[ \t]*)tests=([0-9]+)$", x.strip(), re.I)
        for x in re.findall(r"^Estimate:[ \t]*(.*)$", text, re.M | re.I))}
    if estimate and (len(estimate) > 1 or None in estimate):
        source = "unknown"   # a line that gives no one pair: unknown, as review-gate reads it, never the Course's
    elif estimate:
        pairs = list(estimate)
        source = "bug-prior" if re.search(r"^Estimate-Source: bug-prior$", text, re.M) else "handoff"
    else:
        source = "course" if steps and keel else "unknown"
        for doc, sid in steps if keel else []:
            try:
                rows = bp.plan_sizing(read_doc(doc) if read_doc else "", dial)
            except ValueError as error:
                # A typo in any step's sizing (test_lines above lines) leaves this observation unknown: an
                # estimate gates nothing, so it never refuses a dispatch.
                print("runwhy: %s sizing unreadable (%s); observation unknown" % (doc, error), file=sys.stderr)
                rows = []
            row = next((r for r in rows if r["id"] == sid), None)
            observation = row["sizing"] if row else {}
            pairs.append((observation.get("code"), observation.get("tests")))
            docs.append(row.get("doc_lines") or 0 if row and observation.get("code") is not None else None)
    pair = tuple(sum(p[n] for p in pairs) for n in (0, 1)) if pairs and all(
        type(v) is int and v >= 0 for p in pairs for v in p) else None
    return dict(identity, first_put_at=int(at if at is not None else time.time()),
                planned=dict(size.bundle_advice(pair, bp.bundle_limit(dial)), source=source,
                             doc_lines=sum(docs) if docs and all(v is not None for v in docs) else None),
                shared_work="lead file or direct Related link; builder must verify" if kind == "bug" else
                            "committed Course acceptance" if steps else "single task")


def git_said(repo, *args):
    """What one git read in REPO prints, "" where it fails; it raises only where git does not run or answer in time."""
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace",
                       stdin=subprocess.DEVNULL, timeout=30)
    return p.stdout if p.returncode == 0 else ""


def git_text(repo, ref, path):
    return git_said(repo, "show", "%s:%s" % (ref, path))


def read_record(path):
    """Run records can contain a complete vendor answer; never apply the brief's display bound."""
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def repo_id(repo):
    """REPO's registry key with links resolved, as the queue's repo_word names it."""
    import common
    return common.repo_key(os.path.realpath(os.path.join(str(common.PROJECTS), str(repo)))) if repo else ""


def work_history(history, entries):
    """Retain the first published observation per canonical repo and original ID, beyond queue removal."""
    import common
    kept = {}
    rows = list(history.values()) + list(entries.values())
    for row in rows:
        if not isinstance(row, dict):
            continue
        rows.extend(row[k] for k in ("next", "replace") if isinstance(row.get(k), dict))
        try:
            work = checked_work(row.get("work"))
            if "planned" not in work or not row.get("repo"):
                continue
            repo = common.repo_key(row["repo"])
            key = hashlib.sha256((repo + "\n" + work["original_id"]).encode()).hexdigest()
            if key not in kept:
                kept[key] = dict(repo=repo, branch=row.get("branch"), work={k: work[k] for k in FROZEN_WORK if k in work})
            row["work"] = dict(work, **checked_work(kept[key]["work"]))
        except (ValueError, TypeError, RecursionError):
            continue
    return kept


def shared_work_rows(repo, branch, cached=False):
    """Read only the store selected by the existing scope fence; no source from another scope. CACHED: this host's
    copy alone, no fetch (`pickup seed --no-fetch`)."""
    import common
    queue = common.load_source("work_queue_history", str(Path(__file__).with_name("dispatch-queue")))
    try:
        store, _ = queue.route(repo, branch or "", str(repo))
        if store is None:
            return []
        fleet = isinstance(store, queue.Fleet)
        entries = {} if cached and fleet else store.view()[0]
        if fleet:
            # view's fresh-entry cache does not populate a new store instance's archive.
            entries = store.with_outbox(store.read(store.cached(), cached=True))
    except (queue.Refused, queue.Unreachable, queue.Torn) as error:
        if isinstance(error, queue.Refused) and error.code == 1 and not queue.home():
            return []   # no shared queue configured; existing local history still applies
        raise ImportError("work history cannot be read through its scope fence") from error
    return list(getattr(store, "work_history", {}).values()) + list(entries.values())


def earlier_work(repo, branch, work=None, cached=False, shared=None):
    """Recover an outcome's first observation; branch history alone must identify one outcome. SHARED: the store's rows,
    where the caller read them already."""
    import common
    key = repo_id(repo)
    shared = shared_work_rows(repo, branch, cached) if shared is None else shared
    found, current, published = [], [], []
    records = Path.home() / "Library/Logs/claude-weekly/run-seed-runs"
    rows = itertools.chain(((row, True) for row in shared),
                           ((read_record(path), False) for path in records.glob("*.json")))
    for row, live in rows:
        try:
            if not isinstance(row, dict) or repo_id(row.get("repo")) != key:
                continue
            old = checked_work(row.get("work"))
            if "planned" not in old:
                continue
            if live:
                published.append(old)
            if work is not None and same_original(repo, old, work):
                if live:
                    return old
                found.append(old)
            elif work is None and row.get("branch") == branch:
                found.append(old)
                if live and "state" in row:
                    current.append(old)
        except (ValueError, TypeError, RecursionError):
            continue   # old records without work supply no observation
    if work is None and found:
        choices = current or found
        if any(not same_original(repo, choices[0], old) for old in choices[1:]):
            raise ImportError("missing brief has ambiguous work history; a current identity is required")
        found = [old for old in found if same_original(repo, old, choices[0])]
        # The entry selects identity; the archive retains the first observation even across clock steps or reseeds.
        return next((old for old in published if same_original(repo, old, choices[0])),
                    min(found, key=lambda w: w["first_put_at"]))
    # A stored observation wins even within one second or after a clock step back.
    return min(found, key=lambda w: w["first_put_at"]) if found else work


def committed_brief(repo, ref, topic):
    listed = git_said(repo, "ls-tree", "-r", "--name-only", ref, "--", "docs/handoff")
    paths = sorted(x for x in listed.splitlines() if re.fullmatch(
        r"docs/handoff/\d{4}-\d{2}-\d{2}-" + re.escape(topic) + r"\.md", x))
    return git_text(repo, ref, paths[-1]) if paths else ""


def branch_work(repo, branch, previous=None, brief=None):
    """Committed brief at dispatch, or the fired run's selected brief. A first observation is looked up in the shared
    store, one fetch (30 s where the home hangs): never call it with a lock held or after a time was judged."""
    shared = None
    previous = checked_work(previous) if previous is not None else None
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    if brief:
        text = read_brief(brief)
        ref = "HEAD"
    else:
        # a local branch may lag its origin copy: the first ref that holds the brief, as dispatch's own reader takes it
        for ref in ("refs/heads/" + branch, "refs/remotes/origin/" + branch):
            try:
                text = committed_brief(repo, ref, topic)
            except (OSError, subprocess.SubprocessError):
                if previous is not None:
                    return previous   # an unread brief names no other outcome: the carried record stands
                raise
            if text:
                break
    if not text:
        # Preparation removes the brief before enqueue. Read its source-validated
        # intent locally, without fetching or restoring anything during planning.
        try:
            load_common()
            import common
            review = common.load_source("work_review", str(Path(__file__).with_name("build-review")))
            source = review.prepared_source(repo, branch)
        except ImportError:
            if previous is not None:
                return previous
            raise
        if source:
            try:
                ref, text = source, committed_brief(repo, source, topic)
            except (OSError, subprocess.SubprocessError):
                if previous is not None:
                    return previous   # as above
                raise
        if not text:
            if previous is not None:
                return previous
            work_sizer()   # reject unavailable planning before a queue peer's hard core require()
            shared = shared_work_rows(repo, branch)
            prior = earlier_work(repo, branch, shared=shared)
            if prior:
                return prior
            # the route above read the preparation, so a source the first read missed (a git that failed once) reads now
            source = review.prepared_source(repo, branch)
            if source:
                ref, text = source, committed_brief(repo, source, topic)
    work = work_record(text or "Task: " + branch, repo, lambda doc: git_text(repo, ref, doc), previous=previous, ref=ref,
                       fallback=branch)
    if previous is not None and work == previous:
        return work
    return earlier_work(repo, branch, work, shared=shared)


def object_id(value):
    """VALUE where it is a full git object id, else None."""
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) else None


def session_links(repo, session):
    """What SESSION's own run records in REPO tie it to: the frozen work's `original_id`, and a fix round's `fix_kind` and
    `fix_blob`; {} where they name none. Records that disagree on the work leave `original_id` None, unknown for good,
    rather than one of them to a reader that meets it once the other has expired. Never by branch or topic, which a later
    work may reuse."""
    if not repo or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(session or "")):
        return {}
    at, ids, fixes = os.path.realpath(str(repo)), set(), set()
    for path in (Path.home() / "Library/Logs/claude-weekly/run-seed-runs").glob("*.%s.json" % session[:8]):
        row = read_record(path)
        if not isinstance(row, dict) or row.get("session") != session or os.path.realpath(str(row.get("repo") or "")) != at:
            continue
        try:
            ids.add(checked_work(row.get("work"))["original_id"])
        except (ValueError, TypeError, RecursionError):
            pass   # a stretch whose work was not known names no other
        if row.get("fix_kind") in ("build", "landing") and object_id(row.get("fix_blob")):
            fixes.add((row["fix_kind"], row["fix_blob"]))
    return {**({"original_id": ids.pop() if len(ids) == 1 else None} if ids else {}),
            **(dict(zip(("fix_kind", "fix_blob"), fixes.pop())) if len(fixes) == 1 else {})}


def fix_links(top, brief, branch=None):
    """A fix round's `fix_kind` and `fix_blob` from its brief, BRIEF's path in checkout TOP at HEAD; {} for any other brief.
    The blob is the brief's as the round was first written: an owner's answer, a requeue's note or a restore rewrites the
    file, and the stop that wrote it and the run that takes it, on another clone too, must name one blob. A preparation
    folds the commits that hold it away, so past HEAD's own history BRANCH's prepared source is read (prepared_from). A
    version that does not read may be another round's: {}, never a later blob. It may fetch: never call it under a lock."""
    handover = sibling("handover")

    def versions(start):
        """The brief's blobs in START's history, the newest first, bar the ones that took it off."""
        for line in git_said(top, "--literal-pathspecs", "log", "-100", "--format=", "--raw", "--no-abbrev", "--no-renames",
                             start, "--", brief).splitlines():
            old = object_id((line.split(" ") + [""] * 4)[3])
            if old and old.strip("0"):
                yield old

    blob = object_id(git_said(top, "rev-parse", "HEAD:%s" % brief).strip())
    text = git_said(top, "cat-file", "blob", blob) if blob else ""
    kind = handover.fix_kind(text)
    if not kind:
        return {}
    for start in ("HEAD", None):
        start = start or prepared_from(top, branch)
        for old in versions(start) if start else ():
            if old == blob:
                continue
            was = git_said(top, "cat-file", "blob", old)
            if not was:
                return {}
            if not handover.same_fix_round(was, text):
                return {"fix_kind": kind, "fix_blob": blob}
            blob, text = old, was
    return {"fix_kind": kind, "fix_blob": blob}


def prepared_from(top, branch, holds=None):
    """The commit BRANCH's last preparation in checkout TOP curated its brief off (build-review's _preparation_sources), the
    preparation HEAD stands on, or the one HOLDS, a commit from before a rebase, stood on. None where there is none, or no core to ask."""
    if not branch:
        return None
    try:
        load_common()
        import common
    except ImportError:
        return None
    review = common.load_source("work_review", str(Path(__file__).with_name("build-review")))
    # the receipt as it reads (validated=False): an end that put the brief back is done with it, and its source still
    # holds the round; it must still name this branch and a preparation HEAD stands on
    return next(review._preparation_sources(str(top), branch, git_said(top, "rev-parse", "HEAD").strip(), validated=False, holds=holds), None)


DOC_SHAPE = re.compile(r"(?:[\w.-]{1,100}:)?[\w.@+-][\w./@+-]{0,199}\.md|doc:[0-9a-f]{24}", re.A)   # plumb's DOC_REF: a doc's
                                                                          # name that may leave the node as it stands


def split_ref(project, doc, sid):
    """A split's child, step SID of DOC, as an export spells that step in the child's own `work.members`: a doc in no
    shape that may leave is its digest. None for no step's id."""
    if not re.fullmatch(r"S\d{1,4}[a-z]?", str(sid or ""), re.A):
        return None
    name = step_member(step_path(project, doc), sid).rsplit("#", 1)[0]
    if not DOC_SHAPE.fullmatch(name) or ".." in name:
        name = "doc:" + hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:24]
    return "%s#%s" % (name, sid)


def estimate_header(work):
    p = (work or {}).get("planned") or {}
    if p.get("code") is not None and p.get("tests") is not None:
        return "Estimate: code=%d tests=%d" % (p["code"], p["tests"])
    return "Estimate: unknown"


def seed_work(text, project, sizer=None, cached=False):
    """New work freezes at dispatch; a reseed transports the first known observation. CACHED: no fetch for it."""
    seeded, carried = work_header(text)
    w = work_record(text, project, sizer=sizer)
    if seeded and carried == w:
        return text
    try:
        old = earlier_work(project, None, w, cached)
    except ImportError as error:
        # Advisory history that does not read (a torn queue, a refused route) never refuses a seed: the
        # identity-only header goes in and the observation is frozen at dispatch, as the CLI does.
        print("runwhy: work history unreadable (%s); observation unknown" % error, file=sys.stderr)
        old = w
    identity = old if old is not w else {k: v for k, v in w.items() if k not in ("planned", "first_put_at", "shared_work")}
    header = "Work: " + json.dumps(identity, separators=(",", ":")) + "\n"
    if seeded:
        # The header is the line without which none is left: a fenced quote of the same JSON may stand above it.
        rows = text.splitlines(keepends=True)
        at = next(n for n, x in enumerate(rows) if x.rstrip("\r\n") == "Work: " + seeded
                  and work_header("".join(rows[:n] + rows[n + 1:]))[0] is None)
        rows[at] = rows[at].replace("Work: " + seeded, header.rstrip("\n"), 1)
        return "".join(rows)
    lines = text.splitlines(keepends=True)
    if lines and lines[0].strip() == "---":
        end = next((n for n, line in enumerate(lines[1:], 1) if line.strip() == "---"), None)
        if end is None:
            return text   # an unclosed block still reads as frontmatter elsewhere: no header; dispatch freezes the work
        pos = sum(map(len, lines[:end + 1]))
        return text[:pos].rstrip("\n") + "\n" + header + text[pos:]
    return header + text


def main(argv):
    ap = argparse.ArgumentParser(prog="runwhy.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--topic", required=True)
    r.add_argument("--brief")
    r.add_argument("--start")
    r.add_argument("--probe", action="store_true")
    r.add_argument("--by")
    r.add_argument("--session")
    r.add_argument("--manager")
    r.add_argument("--depth", default="1")
    v = sub.add_parser("verb")
    v.add_argument("--brief", required=True)
    w = sub.add_parser("work")
    w.add_argument("--repo", required=True)
    w.add_argument("--branch", required=True)
    w.add_argument("--brief")
    k = sub.add_parser("links")
    k.add_argument("--repo")
    k.add_argument("--branch")
    k.add_argument("--brief")
    k.add_argument("--merge", action="store_true")
    sub.add_parser("estimate")   # the prompt's line, from DISPATCH_WORK alone: what the run record holds
    a = ap.parse_args(argv)
    if a.cmd == "estimate":
        try:
            record = handed_work()
        except BadWork:
            record = None
        print(estimate_header(record))
        return 0
    if a.cmd == "work":
        try:
            load_common()   # a brief's full `Work:` header is judged and matched with the core, before any sizing loads it
        except (Exception, SystemExit):   # noqa: BLE001  # cq: broad-except no core, or a broken one: branch_work says so below
            pass
        try:
            record = branch_work(a.repo, a.branch, previous=handed_work(), brief=a.brief)
        except BadWork as error:
            print("runwhy: the work record does not read: %s" % error, file=sys.stderr)
            return 2
        except (Exception, SystemExit) as error:   # noqa: BLE001  # cq: broad-except planning is advisory: only BadWork refuses
            # Advisory metadata must leave dispatch's existing no-core fence and floor checks in charge.
            print("runwhy: work planning unavailable (core, peer, git or work history: %s); observation unknown"
                  % type(error).__name__, file=sys.stderr)
            record = None
        print(json.dumps(record, separators=(",", ":")))
        return 0
    if a.cmd == "links":
        try:
            work = handed_work() if a.merge else None
            links = {"original_id": work["original_id"], "relation": "merge"} if work else \
                fix_links(a.repo, os.path.relpath(a.brief, a.repo), a.branch) if a.repo and a.brief and not a.merge else {}
        except (Exception, SystemExit) as error:   # noqa: BLE001  # cq: broad-except a link never costs the start
            print("runwhy: links not read (%s)" % type(error).__name__, file=sys.stderr)
            links = {}
        print(json.dumps(links, separators=(",", ":")))
        return 0
    if a.cmd == "verb":
        if brief_reason(read_brief(a.brief))[0] == "issue":
            print("fix")
            return 0
        return 1
    w = why(a.topic, read_brief(a.brief), start=a.start, probe=a.probe, by=a.by, manager=a.manager,
            depth=a.depth, verbs=core_verbs() if a.start is not None else None, session=a.session)
    print(json.dumps(w, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

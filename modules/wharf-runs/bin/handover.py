#!/usr/bin/env python3
"""A done build's hand-over: read its asks, with narrow exceptions for landing and stamps.

No writes, network, or change to the attended Stop rules. Dispatch also checks the run, review,
mode, switches and origin; the finish re-reads these facts on its own host for its prompt.
"""
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))


def _load_source(name, path):
    """The core's common.load_source, copied for a file that runs without the core: load_module() without
    load_module(), which Python 3.15 removed. The core's check holds the two bodies equal (tests/load_source.py)."""
    import importlib.machinery
    import importlib.util
    import sys
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_file_location(name, str(path), loader=loader)
    mod = sys.modules.get(name)
    fresh = mod is None
    if fresh:
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
    else:
        mod.__spec__, mod.__file__, mod.__loader__ = spec, spec.origin, loader
        if spec.cached is not None:
            mod.__cached__ = spec.cached
    try:
        loader.exec_module(mod)  # cq: path-load the loader itself
    except BaseException:  # cq: broad-except re-raised, a fresh entry dropped first
        if fresh:
            sys.modules.pop(name, None)
        raise
    return sys.modules[name]


def git(top, *args):
    r = subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise ValueError("git %s did not read" % args[0])
    return r.stdout.strip()


def keel_module(path=None):
    if not path:
        import core_path
        core_path.require()
        import common
        path = common.tool("keel")
    if not path:
        raise ValueError("keel is not installed")
    return _load_source("handover_keel", str(path))


def prepared_intent(top):
    peer = Path(__file__).resolve().parent / "build-review"
    br = _load_source("handover_intent", str(peer))
    return br.prepared_intent(top)


def prepared_carried(top):
    """The briefs the preparation carries beside its intent (earlier chained steps', older ones it took)."""
    peer = Path(__file__).resolve().parent / "build-review"
    br = _load_source("handover_intent", str(peer))
    return br.prepared_carried(top) if hasattr(br, "prepared_carried") else []


def _doc_asks(k, top, fork, branch, texts, out):
    """Each changed doc's D-items into `out`'s open and landing lists (facts' item judgement, kept apart
    so facts stays under the quality gate's long-function bound)."""
    blanks = getattr(k, "blanks", None)   # an older keel without scaffold blanks reads none
    for name, text in texts.items():
        # A `keel choice` scaffold with a blank left is open whatever its items read: an unfilled item line parses as
        # no item, and an answered one may keep a blank row. Under docs/ only, as autofinish's `_open_d_items` holds
        # it (the finish review of ad-hoc-decisions S2: the handed and yard roads read this list alone).
        if blanks and name.startswith("docs/") and blanks(text):
            out["open"].append("%s (a scaffold blank)" % name)
            continue
        lines, items, _ = k.parse(text)
        before = subprocess.run(["git", "-C", str(top), "show", "%s:%s" % (fork, name)], capture_output=True, timeout=30)
        old = set()
        if before.returncode == 0:   # absent at the fork: every item is the branch's
            old = {it["id"] for it in k.parse(before.stdout.decode("utf-8"))[1]}
        for it in items:
            key = "%s %s" % (name, it["id"])
            landing = it["id"] not in old and k.landing_subject(it["title"], branch, implicit=k.build_digest(text))
            if k.yolo_settled(it, lines):
                if landing and not answer_lands(it):   # the owner said hold: their word stands
                    out["open"].append(key + " (answered: " + (it["answer"] or "a reply").strip()[:60] + ")")
                continue
            target = "landing" if (landing and not k.reopened(it, lines)) else "open"
            out[target].append(key)
            out["titles"][key] = it["title"]


def facts(top, branch, base, keel=None, session=None, intent=None):
    """Only branch-added/changed asks count. An unreadable doc is a hold, never an empty list. A D-item
    reads as an obsolete landing question only where this branch added it: one the doc held at the fork
    point (an owner's, from main) is the owner's decision, open as on main."""
    top = Path(top)
    k = keel or keel_module()
    intent = intent if intent is not None else prepared_intent(top)
    names = git(top, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=AM", base + "...HEAD", "--", "*.md")
    fork = git(top, "merge-base", base, "HEAD")
    out = {"open": [], "landing": [], "stamps": [], "owed": [], "wip": set(), "titles": {}, "top": str(top.absolute()),
           "relays": [], "asked": []}
    # bin/ask's display omits the document. Its per-worktree record is the identity of that question,
    # including one in an unchanged doc that this branch's diff cannot tell us about.
    try:
        recorded = json.loads((Path(git(top, "rev-parse", "--absolute-git-dir")) / "claude/ask.json").read_text())
        rows = recorded.get("asks", []) if isinstance(recorded, dict) else []
        if isinstance(rows, list):
            mine = [r for r in rows if isinstance(r, dict) and r.get("branch") == branch
                    and (session is None or r.get("session") == session) and not r.get("answered")]
            out["relays"] = [r for r in mine if r.get("verdict") not in (None, "none", "unreachable", "dry-run")]
            # Every question this run put through bin/ask and nobody answered, one that reached nobody included:
            # the ending need not name it, and its doc need not be one this branch changed (judge() holds on it).
            # This run's own session only: an earlier session's relay may have been answered through a resume
            # run that never set `answered` (the landing review's pick A, 2026-11-06).
            out["asked"] = [r for r in mine if r.get("verdict") != "dry-run"]
    except (OSError, ValueError):
        pass   # a title-only relay with no readable record holds
    texts = {name: (top / name).read_text() for name in filter(None, names.split("\0"))}
    # the briefs an earlier chained step's preparation carried hold as main held them on the branch (round 2's item 8)
    saved = ([intent] + list(prepared_carried(top))) if intent else []
    for rel, text in saved:
        texts.setdefault(rel, text)
    _doc_asks(k, top, fork, branch, texts, out)
    # Every step the brief names that its doc does not mark done. Only waived() may excuse one,
    # and only as a status mark: an unstarted or missing step is unfinished work, and holds.
    open_steps = list(k.landing_open(top, base))
    # A done step that names a must `not met:` (keel-requirements S6, D2-B) is refused by G4's `keel landing`: it holds
    # here too, never as a waivable stamp (a done step is no `wip`). An older keel without landing_unmet reads none.
    cuts = [(doc, sid, "done, but names %s, a must, not met — %s" % (rid, why or "no reason given"))
            for _, doc, sid, rid, why in (k.landing_unmet(top, base) if hasattr(k, "landing_unmet") else ())]
    # Preparation removed the original brief from the branch's tree. The caller
    # supplies its validated source text; never open a source-host receipt path.
    seen = {(doc, sid) for _, doc, sid, _ in open_steps}
    for rel, text in saved:
        # `Steps:` lines only, as G4 reads a brief on the tree: brief_steps also counts a `keel step <doc> S<n>` command
        # the text mentions, so after curation a step that never held the hand-over held it (the D5-A round's build
        # review); an older keel without brief_step_pairs keeps the old reader
        for doc, sid in (k.brief_step_pairs(text) if hasattr(k, "brief_step_pairs") else k.brief_steps(text)):
            if doc.startswith("/") and "/docs/" in doc:
                doc = doc[doc.index("/docs/") + 1:]
            if (doc, sid) in seen:
                continue
            seen.add((doc, sid))
            try:
                doc_lines = (top / doc).read_text().split("\n")
                steps = {x["id"]: x for x in k.keel_parse(doc_lines)["steps"]}
            except (OSError, UnicodeDecodeError):
                open_steps.append((rel, doc, sid, DOC_ABSENT))
                continue
            step = steps.get(sid)
            if step is None:
                open_steps.append((rel, doc, sid, "no such step in its Action plan"))
            elif step["status"] not in ("done", "superseded"):
                open_steps.append((rel, doc, sid, step["status_text"] or "no status"))
            elif step["status"] == "done" and hasattr(k, "must_cuts"):
                cuts += [(doc, sid, "done, but names %s, a must, not met — %s" % (rid, why or "no reason given"))
                         for rid, why in k.must_cuts(top / doc, doc_lines, step)]
    for _, doc, step, why in open_steps:
        if why == DOC_ABSENT and any((top / d).exists() for d in (doc, doc.rstrip(".,;:)"))):
            why = "the brief names %s, which is on this branch but does not read as its Course doc" % doc
        elif why != DOC_ABSENT:
            try:
                st = {x["id"]: x for x in k.keel_parse((top / doc).read_text().split("\n"))["steps"]}.get(step)
            except (OSError, UnicodeDecodeError):
                st = None
            if st and st.get("status") == "wip":   # keel's word for started and not done: built, its stamp owed
                out["wip"].add((doc, step))
        out["stamps"].append("%s %s — %s" % (doc, step, why))
        out["owed"].append((doc, step, why))
    for doc, step, why in dict.fromkeys(cuts):
        out["stamps"].append("%s %s — %s" % (doc, step, why))
        out["owed"].append((doc, step, why))
    return out


PLAIN_LAND = re.compile(r"(?:yes|(?:land|launch|merge|ship|finish)(?:\s+(?:it|now|this branch|the branch|this build))*)", re.I)


def answer_lands(it):
    """The owner's answer picks landing only as a bare option letter whose option is a plain land, or a bare
    yes or land; every other answer (a hold, a condition, a free word, a dated reply) is the owner's, and holds."""
    answer = (it.get("answer") or "").strip().rstrip(".!")
    if re.fullmatch(r"[A-Z]", answer):
        answer = dict(it.get("options") or []).get(answer, "").strip().rstrip(".!")
    return bool(PLAIN_LAND.fullmatch(answer))


DOC_ABSENT = "the doc is not on this branch"   # keel's landing_open reason: no stamp can be made here


OWED_WORD = re.compile(r"[\w./-]{1,200}\.md S\d{1,4}")   # dispatch-queue's: what a queued finish may carry


def waivable(row, said, wip):
    """One owed (doc, step, why) row: its doc is truly off this branch, or `said` names it and keel reads the
    step as `wip` (built, its stamp owed); not started, blocked, no status or no such step always holds, and
    so does a doc no queued finish could carry (the queue's OWED_WORD), so both roads judge alike."""
    if not OWED_WORD.fullmatch("%s %s" % row[:2]):
        return False
    return row[2] == DOC_ABSENT or ((row[0], row[1]) in wip and said(row))


def doc_path(doc, top=""):
    """One spelling for a document under this checkout; an outside path stays outside it."""
    if not top:
        return posixpath.normpath(doc)
    root = Path(top).resolve()
    path = (root / doc).resolve()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def named(line, row, top=""):
    """The closing line names this one stamp exactly: its step and its doc, in the stamp grammar."""
    payload = (line or "").split(" — ", 1)[-1].strip().strip("` .")   # stamp_only's own cut: a closing period is no word
    doc, step = row[0], row[1]
    ids = re.findall(r"(?<![/\w])S\d+(?![\w.])", payload)
    docs = [d.strip("`") for d in re.findall(r"[^\s`]+\.md", payload)]
    return step in ids and any(doc_path(d, top) == doc_path(doc, top) for d in docs)


def waived(data, kind, line):
    """(waived, held): a stamp is waived only when its doc is not on this branch, or when the run's
    ⏳ line is a stamp-only wait that names that doc and step; every other open step holds."""
    top = data.get("top", "")
    stamp_wait = kind == "pending" and stamp_only(line, data["stamps"], top=top)
    out, held = [], []
    for row in data.get("owed", []):
        (out if waivable(row, lambda r: stamp_wait and named(line, r, top), data.get("wip", ())) else held).append(row)
    return out, held


def stamp_line(line):
    """The ⏳ line is a stamp wait in the grammar below, whatever is owed."""
    return bool(line) and stamp_only(line, None, grammar_only=True)


def stamp_only(line, stamps, grammar_only=False, top=""):
    """Accept one explicit stamp wait, never 'review then stamp' or an unrelated pending task."""
    if (not stamps and not grammar_only) or not line:
        return False
    payload = line.split(" — ", 1)[-1].strip().strip("` .")
    # A small grammar: naming another activity alongside a stamp must keep the run held.
    matched = re.fullmatch(
        r"(?:the )?(?:keel step\s+`?[^\s`]+\.md`?\s+S\d+\s+done"
        r"(?:\s+--branch\s+[A-Za-z0-9_./-]+)?(?:\s+--stamp)?(?:\s+--branch\s+[A-Za-z0-9_./-]+)?|"
        r"(?:step )?stamp(?:\s+S\d+)?(?:\s+(?:in|of|for)\s+`?[^\s`]+\.md`?)?|"
        r"stamps? owed\s*[:—-]?\s*`?[^\s`]+\.md`?\s+S\d+(?:\s*,\s*S\d+)*)"
        r"(?:\s*[—:;-]\s*(?:the )?(?:doc (?:is )?not on (?:main|this branch)|"
        r"could not (?:make|write) (?:the )?stamp|stamp (?:is )?owed))?", payload, re.I)
    if not matched or grammar_only:
        return bool(matched)
    ids = re.findall(r"(?<![/\w])S\d+(?![\w.])", payload)
    docs = re.findall(r"[^\s`]+\.md", payload)
    pairs = [s.split(" — ", 1)[0].rsplit(" ", 1) for s in stamps]
    return bool(ids or len(stamps) == 1) and all(
        any((not doc or doc_path(doc, top) == doc_path(d, top)) and (not sid or sid == step) for d, step in pairs)
        for doc in (docs or [""]) for sid in (ids or [""]))


def recorded_next(state, repo, branch, session, queue):
    """A continuation belongs to this run's marker or running queue entry, never to its reply alone."""
    if Path(str(state) + ".next").exists():
        return True
    if not session:
        return False
    from queue_holds import Holds
    holds = Holds(queue)
    entries, bad, _ = holds.read()
    if entries is None or (bad and holds._store_holds(repo, branch, bad)):
        return False
    return any(e.get("state") == "running" and e.get("session") == session
               and isinstance(e.get("next"), dict) and e["next"] for e in holds._of(repo, branch))


def reply_stop(text, ending, problem=False):
    """The reply's own holds, read from TEXT alone (no build facts), or empty: a ⚠ stop, a Do-this-now step, a note
    for the owner, work moved elsewhere. judge() asks them first; dispatch-queue's lander asks them of a build no
    hand-over judged (a `no-handover` park: park-prevention S5's review), with no facts to read. PROBLEM also reads
    judge()'s text-only closing-line problem last (the lander's ask, S5's narrow review); judge() leaves it off and
    asks it in its own place, so its first reason stays as it was."""
    kind, line, issue = ending(text)
    common = sys.modules.get(getattr(ending, "__module__", "")) or _common()
    if "⚠" in text:
        return "its last reply contains a ⚠ stop"
    if common.do_this_now_block(text):
        return "its last reply hands the owner a Do-this-now step"
    if kind == "done" and line == common.FINISH_LINES[1]:
        return "its last reply leaves a note for the owner: " + (line or "")
    if kind == "done" and line not in (common.FINISH_LINES[0],) + tuple(common.DECLARED_LINES):
        return "its last reply moved its work elsewhere: " + (line or "")
    if problem and issue:
        return "its closing line is incomplete or followed by more work"
    return ""


def judge(text, data, ending, next_branch=None):
    """A hold reason, or empty. NEXT_BRANCH is supplied only for this run's recorded continuation."""
    kind, line, problem = ending(text)
    stop = reply_stop(text, ending)
    if stop:
        return stop
    if data["open"]:
        return "open for the owner: " + "; ".join(data["open"])
    top = data.get("top", "")
    unanswered = ["%s %s" % (doc_path(r["rel"], top), r.get("item")) if isinstance(r.get("rel"), str) else
                  "%s (no doc recorded)" % r.get("item") for r in data.get("asked", [])]
    unanswered = [x for x in unanswered if x not in data["landing"]]
    if unanswered:
        return "its relayed or waiting question has no settled answer: " + "; ".join(unanswered) + " (relayed, unanswered)"
    if problem:
        return "its closing line is incomplete or followed by more work"
    held = waived(data, kind, line)[1]
    if held:
        return "its brief names open steps: " + "; ".join("%s %s — %s" % row for row in held)
    if kind in ("waiting", "relayed"):
        # Every referenced D-item must be one of the landing questions; a relayed real ask
        # outside the changed docs is not cleared by a landing D1 elsewhere on the branch.
        refs = re.findall(r"\bD\d+\b", line or "")
        if not data["landing"] or not refs:
            return "its last reply stops for the owner: " + (line or "")
        titles = data.get("titles", {})
        relay = re.fullmatch(r"RELAYED TO \S.* — (D\d+), (.+)", line or "")
        if kind == "relayed" and relay:   # bin/ask's relay line: the item and its title, no doc
            hits = [r for r in data.get("relays", []) if r.get("item") == relay.group(1)
                    and isinstance(r.get("title"), str) and r["title"][:60].strip() == relay.group(2).strip()]
            if len(hits) == 1:
                row = hits[0]
                doc = row.get("rel")
                if isinstance(doc, str):
                    key = "%s %s" % (doc_path(doc, data.get("top", "")), row["item"])
                    if key in data["landing"] and titles.get(key, "")[:60].strip() == relay.group(2).strip():
                        return ""
            return "its relayed or waiting question has no settled answer: " + (line or "")
        said = (line or "").replace("`", "").replace("[", "").replace("]", "")
        mentioned = re.findall(r"[\w./~-]+\.md", said)
        paths = {}
        for doc in mentioned:   # one spelling, as named() and the relay read it: a resolved or linked top alike
            paths[doc] = doc_path(doc[2:] if doc.startswith("./") else doc, data.get("top", ""))
        allowed = {x.rsplit(" ", 1)[0] for x in data["landing"]}
        if not paths or any(rel not in allowed for rel in paths.values()):
            return "its relayed or waiting question has no settled answer: " + (line or "")
        for ref in refs:
            docs = [x.rsplit(" ", 1)[0] for x in data["landing"] if x.endswith(" " + ref)]
            if not any(rel in docs and (re.search(r"\b" + ref + r"\s+(?:of|in)\s+" + re.escape(doc), said)
                                       or re.search(re.escape(doc) + r"(?:#|:\s*|\s+)" + ref + r"\b", said))
                       for doc, rel in paths.items()):
                return "its relayed or waiting question has no settled answer: " + (line or "")
        # The line may say nothing beyond those landing refs: a second ask or a manual step in its
        # prose ("…, and paste the token") is the owner's, whatever D-ref rides beside it.
        rest = said.split(" — ", 1)[1] if " — " in said else said
        for x in data["landing"]:   # bin/ask's WAITING line: `D1 in <doc> (<its title[:60]>)`
            t = titles.get(x, "")[:60].replace("`", "").replace("[", "").replace("]", "")
            if t:
                rest = rest.replace("(" + t + ")", " ")
        for doc in sorted(paths, key=len, reverse=True):
            for ref in refs:
                rest = re.sub(r"\b" + ref + r"\s+(?:of|in)\s+" + re.escape(doc), " ", rest)
                rest = re.sub(re.escape(doc) + r"(?:#|:\s*|\s+)" + ref + r"\b", " ", rest)
        if re.sub(r"\b(?:and|the)\b|[\s,;.&()]+", "", rest, flags=re.I):
            return "its relayed or waiting question says more than its landing question: " + (line or "")
    elif kind in ("pending", "lander") and not stamp_only(line, data["stamps"], top=data.get("top", "")) and not (not data["stamps"] and stamp_line(line)):
        if kind == "pending" and next_branch and re.fullmatch(
                r"queued " + re.escape(next_branch) + r" \((?:force|high|normal|low)\); "
                r"the next step waits for a run to end; the skipper finishes it", (line or "").split(" — ", 1)[-1]):
            return ""
        return "its last reply waits on its own work: " + (line or "")
    return ""


def _common():
    import core_path
    core_path.require()
    import common
    return common


def finish_note(top, branch, base, keel=None, owed=None):
    """The finish's prompt note. `owed`: the "doc step" pairs dispatch's judge waived on the run's
    closing line (HANDOVER_OWED); without it only a doc absent from the branch is waived here."""
    data = facts(top, branch, base, keel)
    said = set(filter(None, (owed or "").split("\n"))) if isinstance(owed, str) else set(owed or ())
    notes = ["This is a done build handed to its landing. Never ask whether to land it."]
    if data["landing"]:
        notes.append("Before the open-items gate, remove these obsolete landing questions from the build digest "
                     "(do not invent owner answers): " + "; ".join(data["landing"]) + ".")
    ok = [r for r in data["owed"] if waivable(r, lambda x: "%s %s" % x[:2] in said, data["wip"])]
    if ok:
        notes.append("Stamp owed: " + "; ".join("%s %s — %s" % r for r in ok) + ". These are the build's missing "
                     "status marks. Carry each doc and step into the PR body as owed; do not wait for a stamp or "
                     "write it on another branch. This hand-over may pass the open-step gate with these stamps "
                     "owed, and only these. All implementation, review and other open-item gates still apply.")
    rest = [r for r in data["owed"] if r not in ok]
    if rest:
        notes.append("Still open, and the open-step gate holds them: " + "; ".join("%s %s — %s" % r for r in rest) + ".")
    return "\n".join(notes)


FIX_ROUND_HEAD = re.compile(r"^## Fix round\b")
SECTION_HEAD = re.compile(r"^#{1,2} ")   # a level-1 heading (a next step's brief written after it) ends a section too
D_SECTION = re.compile(r"^## D-list\b")   # a stop's D-items, in keel's `- **D<n> — …**` lines under their own heading
# the owner's Open feedback as its own heading, which keel keeps last: a stop doc's insert writes its section above it
# (keel's stop_docs.insert), so a trailing one hides no fix round (logbook #2614)
FEEDBACK_SECTION = re.compile(r"^ {0,3}#{1,6}\s+(?:\d+(?:\.\d+)*\.?\s+)?[*_]*open feedback\b", re.I)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HEADING_ITEM = re.compile(r"^#{3,6}\s+\**D\d+\**\s*[—–\-.:]")   # a D-item written as a heading: keel reads none
BLOB = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def fix_round(text):
    """True when a brief's last `#` or `##` section is a `## Fix round …` one, bar a `## D-list` a stop may write after
    it (its D-items in keel's `- **D<n> — …**` lines, which keel reads; a heading-form item, `## D<n>` or `### D<n>`,
    keel never reads, so it makes no fix round and the switch, a person, decides): the section /finish's review stop appends to the branch's brief (or writes as a
    new brief) before it stops (the finish skill, step 1; autofinish-run's fix_round_line). A brief with no such
    section, or one whose fix round is followed by another `#` or `##` section (a next step written over it), is no
    fix round.
    Fenced code is skipped as CommonMark fences it (a backtick or tilde run of three or more, closed only by a run of
    the same character at least as long with nothing after it), so a quoted heading never counts. A trailing Open
    feedback heading (FEEDBACK_SECTION), the owner's, is skipped as a D-list is."""
    heads, fence, heading_item, in_round = [], None, False, False
    for line in (text or "").splitlines():
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
            continue
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            continue
        if SECTION_HEAD.match(line):
            heads.append(line)
            if FIX_ROUND_HEAD.match(line):
                heading_item, in_round = False, True   # judged from the last fix round's head on
            elif not (D_SECTION.match(line) or FEEDBACK_SECTION.match(line)):
                in_round = False
        elif in_round and HEADING_ITEM.match(line):
            heading_item = True
    while heads and (D_SECTION.match(heads[-1]) or FEEDBACK_SECTION.match(heads[-1])):
        heads.pop()
    return bool(heads and FIX_ROUND_HEAD.match(heads[-1])) and not heading_item


def fix_round_brief(top, ref, topic, blob=None):
    """Whether the brief at `ref` stands for a fix round (framework-overhead S11): True, False, or None when `ref` is
    not readable in `top` (a tip this clone has not fetched yet: the caller judges again where it is). Without `blob`,
    the brief dispatch reads at `ref` (its own `brief_re`: the newest docs/handoff/<date>-<topic>.md) is a fix round's
    (fix_round). With `blob`, the brief a run started from (dispatch's DISPATCH_BRIEF): that blob is a fix round's and
    some commit up to `ref` wrote it as the topic's brief, so a round that later appends to its own brief keeps it.
    What will not read is no fix round: the landing switch then decides, as before."""
    pat = re.compile(r"^docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-%s\.md$" % re.escape(topic))
    try:
        listed = git(top, "ls-tree", "-r", "--name-only", ref, "--", "docs/handoff")
    except (ValueError, OSError, subprocess.SubprocessError):
        return None
    try:
        names = sorted(n for n in listed.splitlines() if pat.match(n))
        if not names:
            return False
        if blob is None:
            return fix_round(git(top, "show", "%s:%s" % (ref, names[-1])))
        if not BLOB.fullmatch(str(blob)) or not fix_round(git(top, "cat-file", "blob", blob)):
            return False
        raw = git(top, "log", "-m", "--raw", "--no-abbrev", "--format=", ref, "--", *names)   # -m: a merge may write it
        return any(len(f) >= 4 and f[3] == blob for f in (line.split() for line in raw.splitlines()))
    except (ValueError, OSError, subprocess.SubprocessError):
        return False


def next_action(why):
    """One next action for every retained refusal, including failures outside the ask judge. Read on dispatch's
    own phrases, in order: the specific causes first, a path or a parenthesised detail never a cause."""
    if re.match(r"origin/\S+ unreadable", why):
        return "fetch origin's main branch on this host, then retry the hand-over"
    if re.match(r"its last reply (?:stops for|leaves a note)|its relayed or waiting question", why):
        return "answer the named non-landing question and resume the build"
    head = re.sub(r"\([^()]*\)|\S+/\S+", " ", why)
    checks = (
        (r"no such step", "make each step the brief's Steps line names exist in its Course doc, then resume the build"),
        (r"a must, not met", "build the must the done step names not met, or set the step back and park it "
                             "(keel-requirements D2-B), then retry the hand-over"),
        (r"\bopen steps?\b", "finish each open step and mark it done (keel step <doc> <S> done --stamp), then retry the hand-over"),
        (r"review loop|review record", "fix the review loop's unfixed findings in the build, then retry the hand-over"),
        (r"waits for a run to end|refused twice|runs are busy|\bcap\b", "wait for run capacity, then retry the hand-over"),
        (r"a next step is (?:scheduled|queued)|\brequeued\b", "let the queued or scheduled build finish, then hand over its result"),
        (r"\bmode is now (?:unreadable|\(|$)", "restore a readable landing mode for this branch, then retry the hand-over"),
        (r"\bmode is now\b", "nothing here: the sweep judges the branch under the mode the owner set"),
        (r"autofinish is disarmed", "arm autofinish on this host (bin/autofinish arm), then retry the hand-over"),
        (r"landing switch is off", "enable this host's landing switch, then retry the hand-over"),
        (r"^open for\b|no settled answer|more than its landing question|\bstops for\b",
         "answer the named non-landing question and resume the build"),
        (r"origin does not hold|origin could not vouch|uncommitted changes", "commit and publish this build's tip to origin, then retry the hand-over"),
        (r"\bbudget\b|\bweek\b|\baccount\b|\blogin\b", "provide a login with budget, then retry the hand-over"),
        (r"\breview\b|⚠|its own work|ended with|not idle|API error|half done|closing line|completed build",
         "resume the build, finish its work and review, and commit the result"),
    )
    for pattern, action in checks:
        if re.search(pattern, head, re.I):
            return action
    return "repair the named refusal, then retry the hand-over on this branch"

#!/usr/bin/env python3
"""shipforeign — a ship's step built in another project (docs/ship-other-project-redo-2026-12-21.md, S1 to S5): which
clones qualify, the one road by which another clone's text may be read, and the briefs and the notes of the step's two
branches, the build in the project's clone and the return in the doc's. shipqueue.py imports it; it is no command.

R is the repo that holds the Course doc, F the project a step's `| project X` names, both bare names directly under the
projects folder, as `--after F:<branch>` spells a repo already.

    ship_word((doc, step))  (repo, path, step) of a build's `Ship: R:<path> S<n>`, or None for any other spelling: a
                            relative or absolute path names no other clone, so no fire reads one by it
    admit(repo, name)       the clone of project NAME that a step of a doc in REPO may be built in, or read from:
                            both main checkouts directly under the projects folder, on the worktree workflow, in the
                            same confidential scopes, both guarded or neither, both public or neither. Raises Final
                            or Unread, each naming the project and the reason
    cross(wt, name)         the crossing: NAME admitted for the repo of the worktree WT, its origin/<main> fetched
                            now; its root. The caller reads refs/remotes/origin/<main> there and nothing else, so
                            neither a stale ref nor a dirty checkout's text is ever read (the
                            main branch's name and the opt-in are the checkout's workflow.json's, as landed.py has it)
    at_main(wt, name)       (root, commit): the crossing, and the one commit of origin/<main> its caller reads at
    source(wt, ship)        (root, commit, text) of the doc a ship_word names, read through the crossing at one commit
    build_note(...)         the paragraph a build's run is given: the doc whole, its carry notes, what to leave
    build_brief(...), return_brief(...)   the two briefs `pickup seed` commits, in F and in R (the doc's briefs.md)
    built_in(word)          (project, branch) of a return's `Built in: F:<branch>`, the one record of its build
    brought(wt, paths)      which of PATHS a return's branch wrote or removed: a carry file among them is not given it again
    return_note(...)        the paragraph a return's run is given: the carry files its build left, and the stamp
    clone_of(repo, named)   the clone the plan seeds a step's build in, admitted, for the projects its who: names
    paired(...)             the plan's state of a step from its return's and its build's (the doc's states.md)
    plan_lines(text), carry_notes(text, sid), own_lines(text)   what a Course doc's plan and a brief say, fences apart
    replaces(text), replaces_word(row)   what a redo's brief or doc says it replaces, and the word its put is handed

Unread is a failure of this host or this moment (no clone here, an origin that does not answer, a registry that does not
read): another host or the next try may read it. Final is not: the two repos' confidential scopes differ (Apart), a word
names the run's own repo, the doc is not on origin's main, the note is past NOTE_MAX, and no wait mends that. The plan
holds a step on either; a fire refuses for now on the first and for good on the second.

Python 3.9, stdlib; the core through landed.py.
"""
import contextlib
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # cq: path-load the sibling landed.py, blueprintlib.py and holdcode.py readers
import blueprintlib  # noqa: E402
import holdcode  # noqa: E402
import landed  # noqa: E402

MUST_ANSWER = []   # not empty while the launch guard groups a branch's steps (shipqueue's grouped_left)


class NoAnswer(Exception):
    """A git that timed out or never ran, where MUST_ANSWER asks for a real answer: no "none" may be read from it."""


def git(repo, *args, **kw):   # cq: git-wrapper runs landed's own _git, only strict about no answer while MUST_ANSWER
    """landed's git: its env drops a hook's GIT_DIR and GIT_INDEX_FILE, a timeout answers 124, and it decodes leniently."""
    r = landed._git(repo, *args, **kw)
    if MUST_ANSWER and r.returncode in (124, 125):
        raise NoAnswer("git %s did not answer" % args[0])
    return r


NAME_RE = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._-]*")   # one folder name, as landed.AFTER_RE spells a repo's part
PUBLIC_KEY = "wharf-runs/public-repos"   # the config key harness's public_repo reads
NOTE_MAX = 65536   # a build's note, in bytes: half of what Linux takes as one argument; dispatch's own prompt has the rest
SHIP_CARRY = "docs/ship-carry"   # where a build leaves its carry files, in its own repo: <stem>/S<m>-from-S<n>.md
UNBUILT = ("none", "finished")   # find_build's words for a step with no build in F: the ship seeds one
TO_PUT = (*UNBUILT, "seed")   # and for a build the ship puts on the queue
STEP_LINE = re.compile(r"^(?P<ind>\s*)[-*]\s+\*\*S(?P<n>\d+)\s*[—–-]")
CARRY_RE = re.compile(r"^(?P<ind>\s+)[-*]\s+(?:\*\*)?carry(?:\*\*)?\s*:\s*(?:\*\*)?\s*(?P<text>.*)$", re.I)
BULLET_RE = re.compile(r"^(?P<ind>\s*)[-*]\s+")
PLAN_HEAD = re.compile(r"^(?P<h>#{1,6})\s+(?:\d+(?:\.\d+)*\.?\s+)?[*_]*action plan\b", re.I)   # keel's action_plan()
ANY_HEAD = re.compile(r"^(?P<h>#{1,6})\s")
FENCE = landed.BRIEF_FENCE
FETCH_TRIES = 2   # another session's fetch of the same clone holds the ref's lock for a moment


class Unread(Exception):
    """This host could not read, or could not judge, the other clone now."""


class Final(Exception):
    """No retry and no other host mends it."""


class Apart(Final):
    """The two clones' confidential scopes differ, or one alone is guarded: neither's text may reach the other."""


def top_of(path: Path) -> Optional[Path]:
    """The main checkout of the repo holding PATH (a worktree's common dir's parent), or None."""
    r = git(path if path.is_dir() else path.parent, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(r.stdout.strip()).parent if r.returncode == 0 and r.stdout.strip() else None


def bare_name(word: str) -> bool:
    return bool(NAME_RE.fullmatch(word)) and word not in (".", "..")


def ship_word(ship: Optional[Tuple[str, str]]) -> Optional[Tuple[str, str, str]]:
    """(repo, path, step) of SHIP, a `Ship:` line's (doc, step) as shipqueue's brief_ship reads it, where the doc is
    spelled `R:<path>`; None for no line, a plain path, or a word that names no file of a clone."""
    repo, sep, path = (ship[0] if ship else "").partition(":")
    parts = path.split("/")
    if not sep or not bare_name(repo) or ":" in path or any(p in ("", ".", "..") for p in parts):
        return None
    return repo, path, ship[1]


def on_workflow(root: Path) -> bool:
    """Whether the checkout ROOT opted in to the worktree workflow (git-workflow's rule: no-workflow wins)."""
    try:
        opted = json.loads((root / ".claude/workflow.json").read_text(encoding="utf-8")).get("checkpoint") is True
        return opted and not (root / ".claude/no-workflow").exists()
    except (OSError, RuntimeError, ValueError, AttributeError):
        return False


def names_clone(key: str, clone: Path) -> bool:
    """Whether the registry's KEY is CLONE's: its folder's name, or a link's in the same projects folder that leads there."""
    try:
        return key.casefold() == clone.name.casefold() or (clone.parent / key).resolve() == clone
    except (OSError, RuntimeError):   # a link loop, as in project_repo
        return False


def project_repo(project: str) -> Path:
    """The clone of PROJECT, links resolved: a main checkout directly under the projects folder, on the worktree
    workflow. Raises Unread, naming what it is instead: a wait is spelled `F:<branch>`, so a nested or linked-away clone
    would be waited on, and read, as the wrong one or none."""
    if not bare_name(project):
        raise Unread("project %s is no bare name: a project is a clone directly under the projects folder" % project)
    try:
        projects = landed._projects().resolve()
        root = (projects / project).resolve()
        there = root.is_dir()
    except (OSError, RuntimeError):   # a link loop raises RuntimeError before Python 3.13
        raise Unread("project %s: its folder does not read here" % project)
    if not there:
        raise Unread("project %s has no clone in the projects folder" % project)
    if root.parent != projects:
        raise Unread("project %s is a link %s" % (project, "to a clone nested inside the projects folder"
                                                  if projects in root.parents else "out of the projects folder"))
    if top_of(root) != root:
        raise Unread("project %s is no main checkout of a clone" % project)
    if not on_workflow(root):
        raise Unread("project %s is not on the worktree workflow" % project)
    return root


def scope_split(repo: Path, target: Path, project: str) -> None:
    """Raise Apart where REPO, the repo the caller stands in, and TARGET, the clone of PROJECT, are not in the same
    confidential scopes, or the core's guarded list (which keeps a repo's text from another vendor's run) names one of
    them alone, or one of them alone is a public repo (harness's public_repo, as the vendor fence asks it, or marked
    `published` or `twin_of` in the registry): a build's note holds the doc and a return's the build's carry files, so
    text crosses both ways, into runs judged by their own repo and commits read where it is. Unread where the core or the registry does not read, never taken as no scopes."""
    c = landed.core()
    if c is None:
        raise Unread("project %s: the regatta core does not load, so its confidential scopes cannot be told" % project)
    reg, torn = c.read_registry()
    if torn:
        raise Unread("project %s: the registry does not read, so its confidential scopes cannot be told" % project)
    at = c.scope_resolver(reg or {})
    (ours, odd), (theirs, too) = at.target(str(repo)), at.target(str(target))
    if odd:
        raise Apart("project %s: this repo %s: %s" % (project, repo.name, odd))
    if too:
        raise Apart("project %s: %s" % (project, too))
    if ours != theirs:
        raise Apart("project %s and this repo %s are not in the same confidential scopes, so neither's text may reach the "
                    "other" % (project, repo.name))
    if len({"guarded" in c.fenced_scopes(str(x), reg or {}) for x in (repo, target)}) > 1:
        raise Apart("project %s and this repo %s are not both on the guarded list, so neither's text may reach the other"
                    % (project, repo.name))
    # harness takes a list that does not read for none, so its own words are asked first; a link to nothing on
    # the way to it too (a place that is not there just now), which config_read calls no such key
    names, why = c.config_read(PUBLIC_KEY)
    at = c.CONFIG / PUBLIC_KEY
    if names is None and not why and any(x.is_symlink() and not x.exists() for x in (at, at.parent, c.CONFIG)):
        why = "a link to nothing"
    h = landed._mod("harness", HERE / "harness")
    if h is None or why:
        raise Unread("project %s: %s, so whether it is a public repo cannot be told"
                     % (project, "%s does not read (%s)" % (PUBLIC_KEY, why) if why else "harness does not load"))
    # the registry's own marks too (sparks reads them so): a builder row is given no such list, and holds the registry.
    # With no list set, an admitted clone, directly under the projects folder, is none of public_repo's
    marked = [k for k, v in ((reg or {}).get("repos") or {}).items()
              if isinstance(v, dict) and (v.get("published") or v.get("twin_of"))]
    if len({any(names_clone(k, x) for k in marked) or bool(h.PUBLIC) and h.public_repo(str(x)) for x in (repo, target)}) > 1:
        raise Apart("project %s and this repo %s are not both public repos, so neither's text may reach the other"
                    % (project, repo.name))


def admit(repo: Path, name: str) -> Path:
    """The clone of project NAME, admitted for REPO, the repo the caller stands in (R9): the doc's for the plan and a
    return, the project's own for a build, whose NAME is then the doc's repo. Or Unread or Final."""
    target = project_repo(name)
    repo = Path(repo).resolve()
    if target == repo:
        raise Final("project %s is this repo itself, %s: a step names it so, a Ship: line its doc's path alone"
                    % (name, repo.name))
    if repo.parent != target.parent:
        raise Unread("project %s: this repo %s is not directly under the projects folder" % (name, repo.name))
    try:
        project_repo(repo.name)
    except Unread as e:
        raise Unread("project %s: this repo does not qualify (%s)" % (name, e))
    scope_split(repo, target, name)
    return target


def cross(wt: Path, name: str) -> Path:
    """The crossing (R2): the root of project NAME's clone, admitted for the repo of WT and its origin/<main> fetched
    now. A fetch that fails is Unread, whatever an older one left in the ref."""
    repo = top_of(Path(wt))
    if repo is None:
        raise Unread("project %s: %s is in no git checkout" % (name, wt))
    root = admit(repo, name)
    main = landed.main_name(root)
    for _ in range(FETCH_TRIES):
        r = git(root, "fetch", "-q", "--no-tags", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (main, main),
                timeout=120)
        if r.returncode == 0:
            return root
        if "lock" not in r.stderr:
            break
    raise Unread("project %s: its origin/%s did not fetch here: %s" % (name, main, " ".join(r.stderr.split())[-200:]))


def at_main(wt: Path, name: str) -> Tuple[Path, str]:
    """(root, commit) of project NAME's origin/<main>, crossed to from the worktree WT now: the one commit the caller
    reads every file at, since another session may move the ref between two reads."""
    root = cross(wt, name)
    main = landed.main_name(root)
    sha = git(root, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/%s^{commit}" % main).stdout.strip()
    if not sha:
        raise Unread("project %s: its origin/%s did not read here" % (name, main))
    return root, sha


def source(wt: Path, ship: Tuple[str, str, str]) -> Tuple[Path, str, str]:
    """(root, commit, text) of the doc SHIP (ship_word's answer) names, for a run in the worktree WT: read through the
    crossing at one commit of origin/<main>, which the caller reads the doc's carry files at too. A path that commit holds no file at is Final, as is a doc that is not UTF-8."""
    repo, path, _ = ship
    root, sha = at_main(wt, repo)
    main = landed.main_name(root)
    listed = git(root, "ls-tree", "-z", sha, "--", path)
    if listed.returncode:
        raise Unread("%s:%s: origin/%s did not read here" % (repo, path, main))
    if not listed.stdout.startswith("100"):   # a file's mode; a link's text would be the path it points at
        raise Final("%s:%s: origin/%s of %s has no such file" % (repo, path, main, repo))
    shown = git(root, "show", "%s:%s" % (sha, path), raw=True)
    if shown.returncode:
        raise Unread("%s:%s: the doc did not read here" % (repo, path))
    try:   # strict: `keel held` reads the commit's own bytes, and dies on what a lenient read here would let through
        text = shown.stdout.decode("utf-8")
    except UnicodeDecodeError as e:
        raise Final("%s:%s: the doc is not UTF-8 (byte %d)" % (repo, path, e.start))
    return root, sha, text.replace("\r\n", "\n").replace("\r", "\n")


def not_here(ship: Tuple[str, str, str]) -> str:
    """What a run on SHIP's step may not do from this repo; the caller closes its bracket."""
    repo, _, sid = ship
    return ("Not from here: no stamp and no Steps: line for that doc (its own branch in %s stamps %s once this one "
            "lands), no brief for a later step, no `dispatch --next` for one and no `dispatch --ship`: this overrides any "
            "line here that says a clean end writes the next step's brief or runs either (build-review park's fix round of "
            "this branch, and a brief for the rest of %s itself that carries this brief's Ship: line, are the --next a "
            "ship step makes" % (repo, sid, sid))


def short_note(ship: Tuple[str, str, str], sha: str) -> str:
    """The note of a built step's landing review round that a Claude run takes (on the owner's answer) once the doc and
    its carry notes have outgrown build_note's cap: built work is never refused for that, and the run is told what it was not given."""
    repo, path, sid = ship
    return ("This branch builds %s of %s:%s (commit %s of its origin/main), a step of a ship queued whole (dispatch --ship). "
            "That doc lives in the %s repo, not in this one, and with the carry notes earlier steps left for %s it is past what "
            "a prompt can hold, so neither is given here (the notes are the `carry:` lines under its entry and "
            "%s/carry/%s-from-S*.md there): judge by this branch's own commits and brief, and write what only they could "
            "settle as a D-item. %s)." % (sid, repo, path, sha, repo, sid, path[:-3], sid, not_here(ship)))


def build_note(ship: Tuple[str, str, str], sha: str, text: str, carried: str, vendor: bool) -> str:
    """The note a build's run is given (R4; briefs.md's "The build's note"): TEXT, the doc SHIP names as commit SHA holds
    it, whole; CARRIED, its step's carry notes; what to leave and what not to do. VENDOR adds what run-vendor's
    closing prompt needs. Final past NOTE_MAX, judged on the longer form, so both forms of one note get one answer."""
    repo, path, sid = ship
    word = "%s:%s" % (repo, path)
    note = ("This branch builds %s of %s, a step of a ship queued whole (dispatch --ship). The doc lives in the %s repo, "
            "not in this one: no file here is that doc, and your sandbox may not reach it. It stands whole between the two "
            "marker lines below, as %s's origin/main held it at this start. Build the step as its entry there reads, not "
            "from the brief, which only points at it.\n\n"
            "===== %s at %s: begins =====\n%s\n===== %s at %s: ends =====\n\n%s\n\n"
            "Before your wrap-up, carry what later steps of that doc must know: where this step changed what one will "
            "meet, write it in the file %s/%s/<that step>-from-%s.md of this repo (one file a later step, a few lines) and "
            "commit it on this branch: the step's own branch in %s takes it home once this one lands. Where this repo's own "
            "check refuses that path, write none and say it in your closing reply instead, a paragraph a step. %s"
            % (sid, word, repo, repo, word, sha, text.rstrip("\n"), word, sha, carried, SHIP_CARRY, Path(path).stem, sid,
               repo, not_here(ship)))
    # run-vendor keeps a brief rewritten in place only when the final answer names it (next_ready), as main's note says
    last = ("; name such a brief in your final answer)."
            " %s is this branch's last step: the doc's later steps are other branches' on the queue, so once %s is built "
            "and nothing of it is open, end on the hand-over line." % (sid, sid))
    size = len((note + last).encode("utf-8", "replace"))
    if size > NOTE_MAX:
        raise Final("%s: the note for %s is %d bytes with the doc whole, past the %d a run's prompt can take: shorten the "
                    "doc or build the step by hand" % (word, sid, size, NOTE_MAX))
    return note + (last if vendor else ").")


def brief_text(head: dict, row: dict) -> str:
    """A ship step's seed brief, for R's own repo."""
    rel, main = head["doc"], head["main"]
    lines = [
        "# %s %s — %s (a step of a queued ship)" % (head["slug"], row["id"], row["what"]),
        "Task: build %s of %s (%s) as its entry in the doc's Action plan reads when this run starts." % (row["id"], rel, row["what"]),
    ]
    if row["tier"]:
        lines.append("Tier: %s" % row["tier"])
    lines += [
        "Steps: %s of %s" % (row["id"], rel),
        "Ship: %s %s (queued whole by dispatch --ship on %s: each later step not held then waits on the queue already)"
        % (rel, row["id"], datetime.date.today().isoformat()),
    ]
    if row["waits"]:
        lines.append("After: %s" % ", ".join(blueprintlib.dedup_branches(row["waits"])))
    lines += [
        "Start here: the step's entry under the doc's Action plan (`git show origin/%s:%s`): its sub-bullets, each "
        "`carry:` note an earlier step left under it, and the sections it names. This brief copies none of it: the "
        "doc is the step's text." % (main, rel),
        "Done means: what the entry names is built, its cases pass, the project's check is green, and %s is marked "
        "done in %s." % (row["id"], rel),
        "Not this: another step of %s (each is its own entry, or held until `dispatch --ship` is run again); "
        "`dispatch --next` for a later step." % rel,
    ]
    return "\n".join(lines) + "\n"


def rewrite_after_text(text: str, want: list, doc_repo: Optional[str], top: Path,
                       after_re: re.Pattern, ship_re: re.Pattern) -> Optional[Tuple[str, list]]:
    """Return (rewritten_brief, want_list) when TEXT's unfenced After: lines differ from WANT (or hold duplicates),
    else None. Scans own_lines so fenced Ship:/After: lines are never matched or overwritten."""
    lines = text.splitlines()
    own = own_lines(text).split("\n") if lines else []
    at = [i for i, l in enumerate(own) if after_re.match(l)]
    raw_have = landed.brief_afters(
        "\n".join(after_re.match(own[i]).group("names") for i in at), str(top), dedup=False) if at else []
    have = list(dict.fromkeys(raw_have))
    want = list(dict.fromkeys(want))
    if doc_repo:   # a build elsewhere: the plan names branches of the doc's repo alone, any other wait is its author's
        want = list(dict.fromkeys(want + [n for n in have if not n.startswith(doc_repo + ":")]))
    if sorted(have) == sorted(want) and len(raw_have) == len(have):
        return None
    new = [l for i, l in enumerate(lines) if i not in at]
    new_own = [l for i, l in enumerate(own) if i not in at]
    if want:
        k = next((i + 1 for i, l in enumerate(new_own) if ship_re.match(l)), len(new))
        new.insert(k, "After: %s" % ", ".join(want))
    return "\n".join(new) + "\n", want


def build_brief(head: dict, row: dict) -> str:
    """The build's brief (briefs.md), for F, of the plan's ROW under its HEAD, whose `repo` is R's clone. `Task:` spells
    the doc `R <path>`, with a space: `pickup seed`'s gate looks for a doc spelled as one word on F's base. There is no
    `Steps:` line, which keel reads as a stamp owed in F."""
    repo, rel, sid, what = Path(head["repo"]).name, head["doc"], row["id"], row["what"]
    lines = [
        "# %s %s — %s (a step of a queued ship, built in another project)" % (head["slug"], sid, what),
        "Task: build %s of %s %s (%s), a doc of the %s repo, as the note this run is given reads it." % (
            sid, repo, rel, what, repo)]
    if row["tier"]:
        lines.append("Tier: %s" % row["tier"])
    lines.append("Ship: %s:%s %s (queued whole by dispatch --ship on %s; %s holds the doc and its stamp)" % (
        repo, rel, sid, datetime.date.today().isoformat(), repo))
    if row["waits"]:
        lines.append("After: %s" % ", ".join("%s:%s" % (repo, b) for b in blueprintlib.dedup_branches(row["waits"])))
    return "\n".join(lines + [
        "Start here: the note dispatch gives this run. It holds the doc as %s's origin/%s read at this start, and the "
        "carry notes for %s. No file of this repo is that doc." % (repo, head["main"], sid),
        "Done means: what the entry names is built here, its cases pass and this repo's check is green. The step is "
        "stamped in %s by its own branch there, once this one lands." % repo,
        "Not this: a stamp or a Steps line for that doc from here; another step of it; dispatch --next or dispatch "
        "--ship for it."]) + "\n"


def return_brief(head: dict, row: dict, project: str, branch: str) -> str:
    """The return's brief (briefs.md), for R, of the plan's ROW, built in PROJECT on BRANCH: `Steps:` makes keel's
    landing gate want the stamp, `Built in:` is the one record of the build, and it waits on that build alone."""
    rel, sid, built = head["doc"], row["id"], "%s:%s" % (project, branch)
    return "\n".join([
        "# %s %s — %s (a step of a queued ship: the return of a build in %s)" % (head["slug"], sid, row["what"], project),
        "Task: close %s of %s (%s): it is built in %s on %s, and this branch brings the result home once that lands."
        % (sid, rel, row["what"], project, branch),
        "Tier: worker",
        "Steps: %s of %s" % (sid, rel),
        "Ship: %s %s (queued whole by dispatch --ship on %s: each later step not held then waits on the queue already)"
        % (rel, sid, datetime.date.today().isoformat()),
        "Built in: %s" % built,
        "After: %s" % built,
        "Review: finish only",
        "Start here: the note dispatch gives this run: where the build landed and the carry files it left.",
        "Done means: each carry file handed over is committed under %s/carry/, %s is marked done in %s, and the "
        "project's check is green." % (rel[:-3], sid, rel),
        "Not this: building any part of %s here; another step of %s; dispatch --next for a later step." % (sid, rel)]) + "\n"


def built_in(word: str) -> Tuple[str, str]:
    """(project, branch) of WORD, a return's `Built in:` line as written, or Final."""
    got = landed.after_word(word)
    if not got or not bare_name(got[0]):
        raise Final("Built in: %s names no build: another project's branch is spelled F:claude/…" % (word or "(nothing)"))
    return got


def left_carries(root: Path, sha: str, stem: str, sid: str) -> Dict[str, Optional[str]]:
    """{path: text, None for bytes that are no UTF-8} of the carry files step SID's build left for later steps of the doc STEM, at commit SHA of the clone
    ROOT, by the later step's number. Unread where one does not read, never taken as none."""
    listed = git(root, "ls-tree", "-z", sha, "--", "%s/%s/" % (SHIP_CARRY, stem))
    found, failed = {}, listed.returncode
    for line in listed.stdout.split("\0") if not failed else []:
        meta, _, path = line.partition("\t")
        m = re.fullmatch(r"S(\d+)-from-%s\.md" % re.escape(sid), path.rsplit("/", 1)[-1])
        if m and meta.startswith("100"):   # a file, never a link's target path
            shown = git(root, "show", "%s:%s" % (sha, path), raw=True)   # a text read would swap a bad byte, unsaid
            if shown.returncode:
                failed = shown.returncode
                break
            try:
                found[int(m.group(1)), path] = shown.stdout.decode("utf-8").replace("\r\n", "\n")
            except UnicodeDecodeError:
                found[int(m.group(1)), path] = None
    if failed:
        raise Unread("project %s: the carry files %s's build left did not read here" % (root.name, sid))
    return {path: found[n, path] for n, path in sorted(found)}


def brought(wt: Path, paths: List[str]) -> Dict[str, bool]:
    """{path: whether HEAD holds it still} of those of PATHS a commit of the branch of the worktree WT wrote or removed since
    its own origin/<main> (--cc: one made over a half merge too); main's own copy of one is no work of the branch. A
    preparation squashes a file added and taken out to nothing, so its `-raw` backup is asked too: this host's alone, and
    the last preparation's. Unread where git cannot say, never none."""
    if not paths:
        return {}
    raw = "refs/heads/%s-raw" % git(wt, "branch", "--show-current").stdout.strip()
    tips = ["HEAD"] + [raw] * (git(wt, "rev-parse", "--verify", "--quiet", raw).returncode == 0)
    said = git(wt, "log", "--cc", "--no-renames", "--name-only", "-z", "--format=", *tips,
               "^refs/remotes/origin/" + landed.main_name(wt))
    here = git(wt, "--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *paths)
    for r in (said, here):
        if r.returncode:
            raise Unread("what this branch committed did not read here: %s" % " ".join(r.stderr.split())[-200:])
    touched, held = {x.lstrip("\n") for x in said.stdout.split("\0")}, here.stdout.split("\0")
    return {p: p in held for p in paths if p in touched}


def return_note(wt: Path, doc: str, sid: str, word: str, keel: Path, vendor: bool, fixing: bool) -> str:
    """The note a return's run is given (R12; briefs.md's "The return's note"), in the worktree WT, for step SID of its own
    repo's DOC, whose brief's `Built in:` line is WORD: each carry file the build left on F's origin/<main>, and the stamp,
    by KEEL. Both forms hold the same files: one that is no UTF-8, and past NOTE_MAX the largest, are named by path and
    commit instead, never a refusal, the build having landed. One this branch committed already, in a run before this
    one, is named and not given: the branch's copy may be mended, or removed, and the build's text would undo that. FIXING, a
    fix round, reads F alike, since the run before it may have missed one."""
    project, branch = built_in(word)
    stem = Path(doc).stem
    home = (Path(doc).parent / stem / "carry").as_posix()

    def at(p: str) -> str:   # where the build's file P goes in this repo
        return "%s/%s" % (home, p.rsplit("/", 1)[-1])
    root, sha = at_main(wt, project)
    read = left_carries(root, sha, stem, sid)
    own = brought(wt, [at(p) for p in read])
    read = {p: t for p, t in read.items() if at(p) not in own}
    files, left = {p: t for p, t in read.items() if t is not None}, [p for p, t in read.items() if t is None]
    mine = git(wt, "branch", "--show-current").stdout.strip() or "<this branch>"
    stamp = " ".join(["python3", *map(shlex.quote, (str(keel), "step", doc, sid, "done"))]
                     + (["--branch", mine, "--note", shlex.quote("built in %s:%s" % (project, branch)), "--stamp"]))

    def form(for_vendor: bool) -> str:
        if files:
            carried = ("It left %d carry file%s for later steps. Commit each under the path its marker lines name, its text as it "
                       "stands between them:\n\n%s\n" % (len(files), "s" * (len(files) > 1), "\n\n".join(
                           "===== {0}: begins =====\n{1}\n===== {0}: ends =====".format(at(p), t.rstrip("\n"))
                           for p, t in files.items())))
        else:
            carried = "" if left or own else (
                "It left no carry file under %s/%s/ there: no later step needed one, or that repo's check refuses the path and "
                "the build's closing reply alone says them, so say in yours that none came." % (SHIP_CARRY, stem))
        held, gone = [p for p in own if own[p]], [p for p in own if not own[p]]
        if held:
            carried += ("\nOf the carry files it left, an earlier run of this branch committed %s: keep each as the branch has it, "
                        "even where the build's own text differs, since that is a mend." % ", ".join(held))
        if fixing:
            carried += "\nA finding on a carry file is fixed under %s/." % home
        if gone:
            carried += ("\nOf the carry files it left, an earlier run of this branch removed %s: do not commit it again, and name it "
                        "in your closing reply as not brought home." % ", ".join(gone))
        if left:
            carried += ("\nNot given here, past what a prompt can hold or not UTF-8 text: %s, in the %s repo at %s. Name each in your closing "
                        "reply as not brought home, and stamp the step all the same."
                        % (", ".join(sorted(left)), project, sha))
        note = ("This branch closes %s of %s, a step of a ship queued whole (dispatch --ship). %s was built in the %s repo on "
                "%s, which has landed there%s: build nothing of it here, and look for none of it in this repo. %s\n\n"
                "Then stamp the step with this command, in place of any plainer one above, and commit that%s: `%s`. Write no brief for a later step and never run dispatch --next for "
                "one: this overrides any line here that says a clean end writes the next step's brief (build-review park's fix "
                "round of this branch, and a brief for the rest of %s itself that carries this brief's Steps:, Ship:, "
                "Built in: and Review: lines, are the --next a ship step makes%s)."
                % (sid, doc, sid, project, branch, " (its origin/main read at %s)" % sha, carried.strip("\n"),
                   ", unless a line here says the launcher stamps it" if for_vendor else "", stamp, sid,
                   "; name such a brief in your final answer" if for_vendor else ""))
        if for_vendor:
            return note + (" %s is this branch's last step: the doc's later steps are other branches' on the queue, so once it "
                           "is stamped and nothing of it is open, end on the hand-over line." % sid)
        return note + (" Last, before your closing line, run `dispatch --ship %s` once more from the worktree: it queues a later "
                       "step that was held when the ship was queued and is free now, and nothing twice; its output's lines are "
                       "no closing line." % doc)
    while files and max(len(form(x).encode("utf-8", "replace")) for x in (False, True)) > NOTE_MAX:
        big = max(files, key=lambda p: len(files[p].encode("utf-8", "replace")))
        left.append(big)
        del files[big]
    return form(vendor)


def round_note(doc: str, sid: str, word: str) -> str:
    """What a vendor landing review round of a return is given: no carry file and no stamp, for it builds nothing, F is not
    read, and a file still missing is the landing's to judge."""
    project, branch = built_in(word)
    return ("This branch closes %s of %s, a step built in the %s repo on %s: build nothing of it here. A finding on a carry file is "
            "fixed under %s/. Write no brief for a later step."
            % (sid, doc, project, branch, (Path(doc).parent / Path(doc).stem / "carry").as_posix()))


def handed(note: str) -> Dict[str, str]:
    """{path: text} of the carry files NOTE, a return_note, holds for its run to commit; a marker line quoted inside one is
    that file's text."""
    return dict(re.findall(r"^===== ([^\n]+): begins =====\n(.*?)\n===== \1: ends =====$", note, re.M | re.S))


def doc_cands(doc):
    """Where a Ship: line's DOC may be in a checkout: as written when relative; for an absolute (or ~) path, written
    in another checkout, each of its suffixes, the longest first, as _doc_is admits it (the build review's round 1: a
    join onto the worktree read the other checkout's copy)."""
    d = os.path.expanduser(doc)
    if not d.startswith("/"):
        return [doc]
    parts = [x for x in d.split("/") if x]
    return ["/".join(parts[i:]) for i in range(len(parts))]


def doc_in(wt, doc):
    """DOC's repo-relative path that exists in the checkout WT (doc_cands' first), or None."""
    return next((c for c in doc_cands(doc) if (Path(wt) / c).is_file()), None)


def status_branches(text):
    """The claude/* branches a step's status TEXT names, bar one it only waits for (`after claude/…`)."""
    return [m.group().rstrip(".,;)") for m in re.finditer(r"claude/[A-Za-z0-9._/-]+", text or "")
            if not re.search(r"\bafter\s+$", text[:m.start()])]   # each mention by itself: `wip X — the rest after X lands`


def projects_of(who):
    """Every project a who: names in its `| project X` columns, once and in order (a word "project" in the tier's prose
    is no project: the build review's round 1). One column may name several (`a` + `b`, `a`, then `b`). Prose, never a
    project: what stands in parentheses (keel's step_project_names counts a backticked name there), what follows a
    spaced dash, a colon or a semicolon, and what follows a name in backticks up to the next separator. Words that are
    no name (the other team's repo) are kept as written, so a step elsewhere is held."""
    found = []
    for col in (who or "").split("|")[1:]:
        m = re.match(r"\s*project\s+(.*)$", col, re.S)
        text, before = m.group(1) if m else "", None
        while text != before:   # innermost first; then one left open by a `|` or `·` inside it
            text, before = re.sub(r"\([^()]*\)", " ", text), text
        text = re.split(r"\s[—–-]\s|:\s|;", text.split("(")[0], maxsplit=1)[0]   # before the parts: prose holds commas
        for part in re.split(r"[+,&]|\s(?:and|then)\s", text):
            part = re.sub(r"^(?:and|then)\s+", "", part.strip())
            quoted = re.match(r"`([^`]+)`", part)
            name = quoted.group(1) if quoted else part.strip(" .:`")
            if name not in ("", "—", "–", "-") and name not in found:
                found.append(name)
    return found


def project_of(who):
    """The first project a who: names (projects_of), or ""."""
    return next(iter(projects_of(who)), "")


def elsewhere(repo: Path, named: List[str]) -> List[str]:
    """NAMED, the projects a step names, or [] where each is REPO itself: by its folder's name, or by its path under the
    projects folder, as the registry spells a nested clone."""
    own = {Path(repo).name}
    try:
        own.add(Path(repo).resolve().relative_to(landed._projects().resolve()).as_posix())
    except (OSError, RuntimeError, ValueError):
        pass   # a repo outside the projects folder has its folder's name alone
    return [] if own.issuperset(named) else named


def clone_of(repo: Path, named: List[str]) -> Path:
    """The clone a step of a doc in REPO is built in, admitted, NAMED the projects its who: names (`elsewhere`'s); or Unread
    or Final."""
    if len(named) > 1:
        # one run builds in one clone: the first project's part built and the step stamped would drop the rest
        raise Final("projects %s: a step builds in one project, so split it into a step for each" % ", ".join(named))
    root = admit(repo, named[0])
    if git(root, "remote", "get-url", "origin").returncode:
        raise Unread("project %s has no origin: a build's landing and its carry files are read there" % named[0])
    return root


def no_word(branch: str, repo: str, sid: str) -> str:
    """Why BRANCH of the doc's repo REPO holds step SID, which another project builds: it names no build (R5)."""
    return ("%s in %s names %s, which builds in another project, but its brief has no `Built in: F:<branch>` line: stamp the step "
            "if it is built, or close that branch" % (branch, repo, sid))


def no_branch(step: dict, repo: str, named: list) -> str:
    """Why STEP, whose status is no `not started` and names no branch of the doc's repo REPO, is held; NAMED its projects elsewhere."""
    word, held = step.get("status") or "unread", re.search(r"claude/[\w./-]+", step.get("status_text") or "")
    if not named or not held:
        return "status %s names no branch" % word
    return ("status %s names %s, which is no branch of %s: a step built in %s is stamped by its return, so set the status back to "
            "`not started`, and a build whose brief has the step's exact `Ship:` line is adopted" % (
                word, held.group().rstrip(".,;)"), repo, " and ".join(named)))


def tips_of(top: Path, branch: str) -> tuple:
    """BRANCH's two refs, the newer tip first: origin's where it holds the local one (another host refreshed it; plan()
    fetched only the remote-tracking refs), else the local one, which may be ahead (round 5's second review)."""
    loc, rem = "refs/heads/" + branch, "refs/remotes/origin/" + branch
    have_loc, have_rem = (git(top, "rev-parse", "--verify", "--quiet", r).returncode == 0 for r in (loc, rem))
    newer = have_rem and (not have_loc or git(top, "merge-base", "--is-ancestor", loc, rem).returncode == 0)
    return (rem, loc) if newer else (loc, rem)


def left_behind(repo: Path, name: str) -> bool:
    """Whether REPO's local branch NAME is a copy of one gone from origin: its own, never another it was cut from and tracks."""
    r = git(repo, "for-each-ref", "--format=%(upstream) %(upstream:track)", "refs/heads/" + name)
    return r.returncode == 0 and r.stdout.strip() == "refs/remotes/origin/%s [gone]" % name


def ever_merged(repo: Path, name: str) -> bool:
    """Whether GitHub lists a merged pull request of REPO's branch NAME, whatever its head or base, or did not say: landed.py's
    `gone` is no word that such a branch never landed (a copy with a later commit, or one merged into its stack)."""
    try:
        return any(p.get("merged_at") for p in landed._prs(str(repo), name) or [])
    except landed.Unknown:
        return True


def seed_refused(pickup: Path, repo: Path, topic: str, brief: str) -> str:
    """Why `pickup seed` would refuse BRIEF as TOPIC's branch of REPO, or "": its own dry run, so each of its gates is asked
    (keel's hold and the doc's page too) before the step's build is seeded in another clone."""
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as f:
        f.write(brief)
        f.flush()
        try:
            r = subprocess.run([str(pickup), "seed", topic, "--file", f.name, "--repo", str(repo), "--no-start", "--no-blueprint",
                                "--no-route", "--base-origin", "--dry-run"], capture_output=True, text=True, errors="replace",
                               timeout=300, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            return "pickup seed did not answer: %s" % e
    said = [x.strip() for x in (r.stderr or r.stdout).splitlines() if x.strip()]
    return (said or ["pickup seed said nothing (exit %d)" % r.returncode])[-1] if r.returncode else ""


def open_there(root: Path, word: str) -> bool:
    """Whether the build WORD (F:<branch>) is a branch of the origin of F's clone ROOT, asked now."""
    project, branch = built_in(word)
    return names_clone(project, root) and git(root, "fetch", "-q", "--refmap=", "origin", "+refs/heads/{0}:refs/remotes/origin/{0}".format(
        branch), timeout=60).returncode == 0


def checked_out(repo: Path) -> Optional[List[str]]:
    """The branches REPO's worktrees stand on, one a stopped rebase or a bisect left detached too (git lists no branch for it,
    and the operation's own record names it): work may go on there, whatever origin has closed. None where git did not answer."""
    listed = git(repo, "worktree", "list", "--porcelain")
    if listed.returncode:
        return None
    said = listed.stdout
    found = re.findall(r"^branch refs/heads/(\S+)$", said, re.M)
    for at in re.findall(r"^worktree (.+)\nHEAD \S+\ndetached$", said, re.M):
        gitdir = git(at, "rev-parse", "--absolute-git-dir")
        if gitdir.returncode:
            if os.path.lexists(at):
                return None
            continue   # its folder is gone, and any work in it
        for kept in ("rebase-merge/head-name", "rebase-apply/head-name", "BISECT_START"):
            try:
                name = (Path(gitdir.stdout.rstrip("\n")) / kept).read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            found.append(name[len("refs/heads/"):] if name.startswith("refs/heads/") else name)
    return found


def leftover(root: Path, name: str) -> str:
    """What more to say of branch NAME of the project's clone ROOT, which holds a step no return stands for: "" unless it is a copy of one closed on origin."""
    return ("; origin has closed it and a copy is left in %s: stamp the step if that branch built it, else delete the copy" % root.name
            if left_behind(root, name) else "")


def paired(state: str, there: str, word: str, why: str, alone: bool) -> Tuple[str, str]:
    """(state, why) of a foreign step's row (states.md): STATE its return's own, `seed` for none yet; THERE and WHY
    find_build's answer on its build WORD (F:<branch>); ALONE, no person behind this run. A build seed with no queue entry is put
    again by a person's run, `put` where its return is queued already. Only a queued or live return, and a step nothing
    stands for, passes a build that is neither landed, on its way nor to be put."""
    if state == "live" or there in ("moving", "landed", "none"):
        return state, ""
    if there == "finished":
        return ("held", why + ": run --ship attended to seed it anew") if alone else (state, why + ": seeded anew")
    if there == "unproved":
        return "held", why
    if there == "seed":   # a run cut short, or a person's cancel, which no record tells apart: as main holds a seed
        if alone:
            return "held", "its build %s has no queue entry: run --ship attended to put it again" % word
        return ("put", "its return is queued already: the build alone is put again") if state == "queued" else (state, "")
    if there == "gone":
        return "held", "its build %s is gone from its origin and never landed%s" % (word, why)
    said = "this host cannot tell whether its build %s, not on its origin now, landed%s" % (word, why)
    return (state if state == "queued" else "held"), said


def restore_line(repo: Path, doc: str, clone: Path, branch: str, trace: str, sid: str, work: bool, brief: bool) -> str:
    """What puts a lost build back: BRANCH pushed to CLONE's origin again from TRACE, the ref of it left here, under its own name,
    which its return and the steps after it wait on; then DOC of REPO shipped, whose step is SID, which puts a seed and holds what the plan holds. The
    line makes no other put, which would pass over those holds. WORK: no queue entry, and more than a seed, which no ship puts: that
    put is said apart. BRIEF: a run of it would find one; without, its fire is refused for good, so the steps that write one are said."""
    at = "--repo " + shlex.quote(str(clone))
    push = "git -C %s push origin %s:refs/heads/%s" % (shlex.quote(str(clone)), trace, branch)
    again = "dispatch --ship %s --repo %s" % (shlex.quote(doc), shlex.quote(str(repo)))
    said = "; to put it back, a person runs: `%s && %s`" % (push, again) if brief else (
        "; no brief a run could start on is left of it: to put it back, a person runs `%s`, writes one with the line `Ship: %s:%s %s` "
        "(`pickup brief %s --text - %s < FILE`), then runs `%s`" % (push, repo.name, doc, sid, branch, at, again))
    return said + ("; a ship puts no branch with work of its own: `dispatch %s %s` does, once nothing else holds the step" % (branch, at) if work else "")


def park_words(what: str, clone: Path, branch: str, entry: Optional[dict]) -> str:
    """What a row says of WHAT, one of its two branches (BRANCH of CLONE), whose queue ENTRY is parked: the park's own words, and
    the put that clears it, a person's; "" for any other entry. Built work, a landing and an owner's question take no such put."""
    if not entry or entry.get("state") not in ("parked", "relayed"):
        return ""
    # a relayed question is kept with no park of its own: dispatch-queue's park_of
    park = entry["park"] if isinstance(entry.get("park"), dict) else {
        "why": "its run relayed a question", "code": "ask", "wake": "answer"} if entry["state"] == "relayed" else {}
    said = " ".join(str(park.get("why") or park.get("reason") or park.get("code") or "no reason kept").split())
    if entry.get("shown_built") or entry.get("kind") == "finish":
        gone = entry.get("kind") == "finish" and park.get("code") == "branch-gone"   # nothing wakes that one
        return "%s is parked (%s)%s" % (what, said, ": with its branch back on origin, a person's /finish of it lands it" if gone else "")
    if park.get("wake") == "answer" and holdcode.describe(entry, park)["move"] == holdcode.ROWS["ask"]["move"]:   # not every question's answer does
        return "%s is parked (%s): the answer starts it again" % (what, said)
    return "%s is parked (%s): once that is settled, `dispatch %s --repo %s --person` puts it again" % (
        what, said, branch, shlex.quote(str(clone)))


def tier_apart(text: str, tier: str) -> str:
    """The `Tier:` line of a build's brief TEXT as written ("none" for no line) where it names another tier than TIER, the doc's
    own for the step, else "": the build runs at its brief's (R13), so the plan says so (R15)."""
    line = blueprintlib.TIER_LINE_RE.search(text)
    if blueprintlib.brief_tier(text) == blueprintlib.brief_tier("Tier: " + tier):
        return ""
    return line.group(1).strip() if line else "none"


def build_lines(repo: str, row: dict) -> str:
    """The plan's lines on ROW's build, REPO the doc's: the return waits on it alone, and one this run seeds or puts waits on
    the step's predecessors, branches of REPO (R6)."""
    there, goes = row["build_state"], row["state"] in ("seed", "put")
    todo = {"seed": "queue", **dict.fromkeys(UNBUILT, "seed+queue")}.get(there) if goes else None
    said = "\n         waits on: its build %s:%s (%s)" % (row["project"], row["build"], todo or there)
    if todo:
        waits = row.get("build_waits", row["waits"])
        said += "\n         the build waits on: %s" % (", ".join("%s:%s (%s)" % (repo, b, i) for i, b in waits) or "—")
    if row.get("build_tier"):
        said += "\n         its build's brief says `Tier: %s`, the doc `%s`" % (row["build_tier"], row["tier"] or "none")
    return said


def plan_lines(text):
    """The Action plan section's lines (keel's action_plan(): a heading that opens "Action plan", to the next heading
    of its level or higher), fenced lines blanked."""
    out, depth, fence = [], None, None
    for line in text.splitlines():
        f = FENCE.match(line)
        if fence or f:
            if not fence:
                fence = f.group(1)
            elif f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence):
                fence = None
            if depth:
                out.append("")
            continue
        h = ANY_HEAD.match(line)
        if depth is None:
            m = PLAN_HEAD.match(line)
            if m:
                depth = len(m.group("h"))
            continue
        if h and len(h.group("h")) <= depth:
            break
        out.append(line)
    return out


def carry_notes(text, sid):
    """The `carry:` sub-bullets under step SID's entry in the Action plan, each with its continuation lines folded in."""
    n = sid[1:] if sid[:1] in "Ss" else sid
    lines, notes, inside, cur, cind = plan_lines(text), [], False, None, 0
    for line in lines:
        m = STEP_LINE.match(line)
        if m:
            if inside:
                break
            inside = m.group("n") == n
            continue
        if not inside:
            continue
        if line.strip() and not line[:1].isspace():   # the entry ends at the next line that is not indented
            break
        c = CARRY_RE.match(line)
        if c:
            if cur is not None:
                notes.append(cur)
            cur, cind = c.group("text").strip(), len(c.group("ind"))
            continue
        b = BULLET_RE.match(line)
        if cur is not None and line.strip() and len(line) - len(line.lstrip()) > cind and not (b and len(b.group("ind")) <= cind):
            cur += " " + line.strip()
            continue
        if cur is not None and (b or not line.strip() or len(line) - len(line.lstrip()) <= cind):
            notes.append(cur)
            cur = None
    if cur is not None:
        notes.append(cur)
    return [x for x in notes if x]


own_lines = landed.own_lines   # the rewriter and dispatch's dependency reader share one block filter


def carry_files(docfile: Path, sid: str, shown: Optional[Dict[str, str]] = None) -> List[str]:
    """[text] of <doc's folder>/<stem>/carry/SID-from-S<m>.md, by the writing step's number. SHOWN, {name: text}, is
    the folder at another commit (carry_at), whose copy of a file wins over the worktree's."""
    d = Path(docfile).parent / Path(docfile).stem / "carry"
    texts = {}
    for f in d.glob("%s-from-S*.md" % sid.upper()):
        with contextlib.suppress(OSError):
            texts[f.name] = f.read_text(encoding="utf-8", errors="replace")
    return carry_lines(dict(texts, **(shown or {})))


def carry_lines(texts: Dict[str, str]) -> List[str]:
    """[text] of the carry files TEXTS, {name: text}, by the writing step's number, each folded to one line."""
    found = []
    for name, text in texts.items():
        m = re.match(r"^S\d+-from-S(\d+)\.md$", name)
        if m:
            body = " ".join(x.strip() for x in text.splitlines() if x.strip())
            if body:
                found.append((int(m.group(1)), "from S%s: %s" % (m.group(1), body) if not body.lower().startswith("from s") else body))
    return [t for _, t in sorted(found)]


def carry_at(wt: Path, ref: str, doc: str, sid: str, strict: bool = False) -> Dict[str, str]:
    """{name: text} of DOC's carry files for step SID at commit REF. STRICT: one that does not read raises
    Unread, never reads as none."""
    folder = "%s/carry" % (Path(doc).parent / Path(doc).stem).as_posix()
    listed = git(wt, "ls-tree", "-z", "--name-only", ref, "%s/" % folder)
    out, failed = {}, listed.returncode
    for p in (listed.stdout.split("\0") if listed.returncode == 0 else []):
        if re.match(r"^%s-from-S\d+\.md$" % re.escape(sid.upper()), os.path.basename(p)):
            shown = git(wt, "show", "%s:%s" % (ref, p))
            if shown.returncode == 0:
                out[os.path.basename(p)] = shown.stdout
            failed = failed or shown.returncode
    if strict and failed:
        raise Unread("%s: its carry files did not read here" % doc)
    return out


def show(head: dict, rows: List[dict], dry: bool) -> str:
    """The plan as a ship prints it: a line or more for each step, and the count. DRY: nothing is seeded."""
    out = ["ship %s in %s, as origin/%s reads it (%s): %d steps"
           % (head["doc"], Path(head["repo"]).name, head["main"], head["base"], len(rows))]
    word = {"seed": "seed+queue", "put": "queue", "queued": "queued", "live": "live", "done": "done", "held": "held"}
    for r in rows:
        waits = ", ".join("%s (%s)" % (b, i) for i, b in r["waits"]) or "—"
        line = "  %-4s %-10s %s" % (r["id"], word[r["state"]], r["what"])
        if r["branch"] and r["state"] != "done":
            line += "\n         branch %s" % r["branch"]
        if r["state"] in ("seed", "put", "queued", "live"):
            line += build_lines(Path(head["repo"]).name, r) if r.get("project") else "\n         waits on: %s" % waits
        if r["why"]:
            line += "\n         (%s)" % r["why"]
        out.append(line)
    n = {k: sum(1 for r in rows if r["state"] == k) for k in word}
    out.append("%s %d, queue %d; %d queued or live already, %d done, %d held"
               % ("would seed and queue" if dry else "seed and queue", n["seed"], n["put"], n["queued"] + n["live"],
                  n["done"], n["held"]))
    return "\n".join(out)


def closing(failed: list, doc: str, rows: Sequence[dict] = ()) -> str:
    """A ship run's last line, a closing line of its kind (the core's marks): the queue goes on without anyone (naming
    what stays held), the owner settles what stopped it or what holds every step, or nothing is left."""
    c = landed.core()
    wait = c.marked("waiting", c.WAITING_PREFIX) if c else "🛑 THIS SESSION IS WAITING FOR YOU — "
    if failed:
        return "%sdispatch --ship %s stopped short: settle what it named, then run it again" % (wait, doc)
    held = ["%s (%s)" % (r["id"], r["why"] or "held") for r in rows if r["state"] == "held"]
    going = any(r["state"] in ("put", "queued", "live") for r in rows)
    if held and not going:
        # a held step built in another project may have one of its two branches on the queue
        said = "no step of %s can go on" if any(r.get("far") for r in rows) else "nothing of %s is queued"
        return "%s%s, every open step is held: %s — then run dispatch --ship again" % (wait, said % doc, "; ".join(held))
    if not going:
        idle = c.marked("idle", c.IDLE_PREFIX) if c else "✅ THIS SESSION IS WAITING FOR NOTHING — "
        return "%severy step of %s is done or superseded: nothing to queue" % (idle, doc)
    # a step held on an unanswered D-item or a human part waits on the owner's move: the owner's mark (the landing review)
    owners = [h for r, h in zip([r for r in rows if r["state"] == "held"], held)
              if "not answered" in (r["why"] or "") or r["why"] == "a human step"]
    if owners:
        return "%sthe ship %s is queued, but these wait on you: %s — then run dispatch --ship again" % (
            wait, doc, "; ".join(owners))
    pre = c.marked("pending", c.PENDING_PREFIX) if c else "⏳ THIS SESSION IS WAITING FOR SOMETHING — "
    return "%sthe ship %s is queued; its steps start as their waits land (dispatch --ship)%s" % (
        pre, doc, ("; held until their run of --ship: " + "; ".join(held)) if held else "")


REPLACES_RE = re.compile(r"^[ \t]*(?:[-*][ \t]+)?(?:\*\*)?Replaces(?:\*\*)?:(?:\*\*)?[ \t]*[`\[<\"']*(?:S\d+[ \t]+of[ \t]+[`\[<\"']*)?(?P<word>[^\s`\[\]<>()\"']+)", re.M)
SHIP_REPLACES_ENV = "DISPATCH_SHIP_REPLACES"   # shipqueue.py's word to its put: "<branch> <what the doc's head says it replaces>"


def replaces(text: Optional[str], head: bool = False) -> Optional[str]:
    """The branch or doc TEXT, a redo's brief, says it replaces (ship-order S2): the first word of its first `Replaces:`
    line, a code span's or a link's marks and an `S<n> of ` before it off, or None. HEAD: TEXT is a Course doc, whose lines above its first section alone say it."""
    own = own_lines(text)
    m = REPLACES_RE.search(re.split(r"(?m)^##\s", own, maxsplit=1)[0] if head else own)
    return m.group("word").rstrip(".,;:") or None if m else None


def replaces_word(row: dict) -> str:
    """SHIP_REPLACES_ENV's value for the put of the plan's ROW, "" where its doc replaces nothing: over whatever an outer
    put left there. A build in another project names it in the doc's own repo."""
    old = row.get("replaces")
    if not old:
        return ""
    return "%s %s" % (row["branch"], old if ":" in old or not row.get("doc_repo") else "%s:%s" % (row["doc_repo"], old))

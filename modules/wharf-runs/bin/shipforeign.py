#!/usr/bin/env python3
"""shipforeign — a ship's step built in another project (docs/ship-other-project-redo-2026-12-21.md, S1 and S2): which
clones qualify, the one road by which another clone's text may be read, and the note a build there is given. shipqueue.py
imports it; it is no command.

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
    source(wt, ship)        (root, commit, text) of the doc a ship_word names, read through the crossing at one commit
    build_note(...)         the paragraph a build's run is given: the doc whole, its carry notes, what to leave

Unread is a failure of this host or this moment (no clone here, an origin that does not answer, a registry that does not
read): another host or the next try may read it. Final is not: the two repos' confidential scopes differ (Apart), a word
names the run's own repo, the doc is not on origin's main, the note is past NOTE_MAX, and no wait mends that. The plan
holds a step on either; a fire refuses for now on the first and for good on the second.

Python 3.9, stdlib; the core through landed.py.
"""
import json
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # cq: path-load the sibling landed.py reader
import landed  # noqa: E402

git = landed._git
NAME_RE = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._-]*")   # one folder name, as landed.AFTER_RE spells a repo's part
PUBLIC_KEY = "wharf-runs/public-repos"   # the config key harness's public_repo reads
NOTE_MAX = 65536   # a build's note, in bytes: half of what Linux takes as one argument; dispatch's own prompt has the rest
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


def source(wt: Path, ship: Tuple[str, str, str]) -> Tuple[Path, str, str]:
    """(root, commit, text) of the doc SHIP (ship_word's answer) names, for a run in the worktree WT: read through the
    crossing at one commit of origin/<main>, which the caller reads the doc's carry files at too, since another session
    may move the ref between two reads. A path that commit holds no file at is Final, as is a doc that is not UTF-8."""
    repo, path, _ = ship
    root = cross(wt, repo)
    main = landed.main_name(root)
    tip = git(root, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/%s^{commit}" % main)
    sha = tip.stdout.strip()
    listed = git(root, "ls-tree", "-z", sha, "--", path) if sha else tip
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
            "Before your wrap-up, name in your closing reply what later steps of that doc must know: where this step "
            "changed what one will meet, a paragraph a step. %s"
            % (sid, word, repo, repo, word, sha, text.rstrip("\n"), word, sha, carried, not_here(ship)))
    # run-vendor keeps a brief rewritten in place only when the final answer names it (next_ready), as main's note says
    last = ("; name such a brief in your final answer)."
            " %s is this branch's last step: the doc's later steps are other branches' on the queue, so once %s is built "
            "and nothing of it is open, end on the hand-over line." % (sid, sid))
    size = len((note + last).encode("utf-8", "replace"))
    if size > NOTE_MAX:
        raise Final("%s: the note for %s is %d bytes with the doc whole, past the %d a run's prompt can take: shorten the "
                    "doc or build the step by hand" % (word, sid, size, NOTE_MAX))
    return note + (last if vendor else ").")


def elsewhere(repo: Path, named: List[str]) -> List[str]:
    """NAMED, the projects a step names, or [] where each is REPO itself: by its folder's name, or by its path under the
    projects folder, as the registry spells a nested clone."""
    own = {Path(repo).name}
    try:
        own.add(Path(repo).resolve().relative_to(landed._projects().resolve()).as_posix())
    except (OSError, RuntimeError, ValueError):
        pass   # a repo outside the projects folder has its folder's name alone
    return [] if own.issuperset(named) else named


def hold_why(repo: Path, named: List[str]) -> str:
    """Why the plan holds a session step whose who: names the projects NAMED (`elsewhere`'s). An admitted one keeps the
    hold every foreign step had: the ship seeds none yet (S4 of the doc above)."""
    if len(named) > 1:
        # one run builds in one clone: the first project's part built and the step stamped would drop the rest
        return "projects %s: a step builds in one project, so split it into a step for each" % ", ".join(named)
    try:
        admit(repo, named[0])
    except (Unread, Final) as e:
        return str(e)
    return "project %s, not %s" % (named[0], Path(repo).name)

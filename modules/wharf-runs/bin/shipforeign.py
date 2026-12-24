#!/usr/bin/env python3
"""shipforeign — a ship's step built in another project (docs/ship-other-project-redo-2026-12-21.md, S1 to S3): which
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

Unread is a failure of this host or this moment (no clone here, an origin that does not answer, a registry that does not
read): another host or the next try may read it. Final is not: the two repos' confidential scopes differ (Apart), a word
names the run's own repo, the doc is not on origin's main, the note is past NOTE_MAX, and no wait mends that. The plan
holds a step on either; a fire refuses for now on the first and for good on the second.

Python 3.9, stdlib; the core through landed.py.
"""
import datetime
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # cq: path-load the sibling landed.py reader
import landed  # noqa: E402

git = landed._git
NAME_RE = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._-]*")   # one folder name, as landed.AFTER_RE spells a repo's part
PUBLIC_KEY = "wharf-runs/public-repos"   # the config key harness's public_repo reads
NOTE_MAX = 65536   # a build's note, in bytes: half of what Linux takes as one argument; dispatch's own prompt has the rest
SHIP_CARRY = "docs/ship-carry"   # where a build leaves its carry files, in its own repo: <stem>/S<m>-from-S<n>.md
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
        lines.append("After: %s" % ", ".join("%s:%s" % (repo, b) for _, b in row["waits"]))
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

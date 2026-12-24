"""The build review loop's text, for `build-review prompt`, and its attended opening, for `build-review start`.

One template, review-loop.md beside this file, holds the text (docs/attended-review-split-2026-12-22.md S10): dispatch's
build prompt reads it with dispatch's own values. `start` (S11) opens the loop a person's own session runs, as the phase
`attended`. The record, the rounds, the verifier's rule, the bar and the cap stay build-review's: `br`, that module, is
handed in."""

import os
from pathlib import Path
import re
import time

TEMPLATE = Path(__file__).resolve().with_name("review-loop.md")
READERS = {"build"}
# what dispatch's build prompt fills in, beside the worktree: shell values, printed as they come
BUILD_VALUES = {"brief", "p_check", "p_review", "rv_answer", "rv_cap", "rv_file", "rv_gate", "rv_main", "rv_route"}
MARK_RE = re.compile(r"\[([a-z]+(?: [a-z]+)*)\] ")
SLOT_RE = re.compile(r"@([a-z_]+)@")
FINISHING_TTL = 2 * 3600   # wharf's checkpoint.FINISHING_TTL: an older `finishing` marker is an abandoned /finish
# owner/name of an address on GitHub itself: a mirror's or a look-alike's holds the same words further in
GITHUB_RE = re.compile(r"(?:(?:https?|git|(?:git\+)?ssh)://(?:[^/@\s]*@)?(?:www\.|ssh\.)?github\.com\.?(?::\d+)?/"
                       r"|(?:[^/@\s]+@)?(?:ssh\.)?github\.com\.?:)([^/\s]+/[^/\s]+?)(?:\.git)?/?", re.I)


def render(readers, values, template=None):
    """The template as `readers` (a set of READERS) read it, each slot filled once: a value that holds a mark or a slot
    of its own is printed as it is. ValueError on a mark or a slot nothing answers."""
    out = []
    for line in (TEMPLATE.read_text(encoding="utf-8") if template is None else template).splitlines():
        if line.startswith("#") or not line.strip():
            continue
        mark = MARK_RE.match(line)
        if mark:
            names = set(mark.group(1).split())
            if names - READERS:
                raise ValueError("the loop's template names no reader %s" % ", ".join(sorted(names - READERS)))
            if not names & readers:
                continue
            line = line[mark.end():]
        out.append(line)
    text = " ".join(out)
    missing = sorted(set(SLOT_RE.findall(text)) - set(values))
    if missing or not text:
        raise ValueError("the loop's template has no value for %s" % (", ".join(missing) or "any line"))
    return SLOT_RE.sub(lambda m: values[m.group(1)], text)


def build_prompt(wt, values):
    """The loop as dispatch's build prompt holds it: `values` are dispatch's own (BUILD_VALUES), all of them, each text."""
    if not isinstance(values, dict) or set(values) != BUILD_VALUES or any(not isinstance(v, str) for v in values.values()):
        raise ValueError("--mode build reads dispatch's values as one JSON object of text on stdin: %s"
                         % ", ".join(sorted(BUILD_VALUES)))
    return render({"build"}, dict(values, wt=wt, base="origin/" + values["rv_main"]))


def start(br, wt):
    """Open this session's attended loop on the checkout WT, or keep the one it has open with its rounds: what was done,
    in one line. ValueError names why it refuses."""
    path, branch, repo = br.where(wt, br.ATTENDED)
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    why = refusal(br, wt, path, branch, repo, session)
    if why:
        raise ValueError(why)
    old, base = br.load(path), br.base_ref(wt, repo)
    if old and old.get("branch") == branch and old.get("session") == session and not old.get("ended"):
        return "this session's attended loop on %s is open already, %d round(s) recorded; it reads %s...HEAD" % (
            branch, len(old.get("rounds") or []), base)
    br.replace_record(wt, path, old, br.fresh_record(wt, branch, repo, session, br.ATTENDED), branch, repo, session)
    return "attended loop opened on %s; it reads %s...HEAD" % (branch, base)


def refusal(br, wt, path, branch, repo, session):
    """Why no attended loop opens here now, or None. PATH is the attended record's; its folder is the checkout's state."""
    common = br.core()
    if common is None:
        return "Regatta's core does not load, and it says who is at work here and which repos are ours"
    who = common.unattended_caller()
    if who:
        return "this run is unattended (%s): its loop is its launcher's" % who
    if not session:
        return "no CLAUDE_CODE_SESSION_ID: run it from the session that made the change"
    if br.landing_session(wt, session) or finishing(path.parent / "finishing"):
        return "a landing is under way in this checkout, and it keeps its own loop (--phase finish)"
    if branch in ("", "HEAD"):
        return "HEAD is on no branch, and a loop's record is a branch's: check out the work's branch first"
    if not origin_ours(br, wt):
        return ("this checkout's origin is no repo the registry lists as its owner's, or the registry does not read: a "
                "review leaves nothing of ours in someone else's repo")
    other = at_work(br, common, path, session)
    if other:
        return ("session %s is at work in this checkout (its last write is under %d hours old): let it end, or hand the "
                "checkout over, first" % (other[:8], common.OWNER_TTL // 3600))
    base = br.base_ref(wt, repo)
    tip = br.git(wt, "rev-parse", "--verify", "-q", base + "^{commit}")
    if not tip:
        return "no main here to read the change against (%s names no commit): fetch it first" % base
    if br.git(wt, "merge-base", "--is-ancestor", "HEAD", tip) is not None:
        return ("nothing on %s is past %s: " % (branch, base)
                + ("put the work on a branch of its own first" if branch == base else "commit the work first"))
    if br.git(wt, "merge-base", tip, "HEAD") is None:
        return "%s shares no history with %s, so there is no change to read against it" % (branch, base)
    return None


def at_work(br, common, path, session):
    """The other session at work in this checkout, or None: whom checkpoint's owner marker names, unless it handed the
    checkout over or was last seen OWNER_TTL ago. With no marker (a guest clone, a repo off the workflow) the open attended
    record speaks for its session, by its own last write."""
    owner = common.read_owner(path.parent)
    if owner:
        who, seen = None if owner.get("handover") else owner.get("session"), owner.get("seen", 0)
    else:
        rec = br.load(path) or {}
        who = None if rec.get("ended") else rec.get("session")
        seen = path.stat().st_mtime if who else 0
    return who if who and who != session and time.time() - seen < common.OWNER_TTL else None


def finishing(marker):
    """True while a /finish or a preparation holds the checkout; a marker that does not read holds it too."""
    try:
        return time.time() - marker.stat().st_mtime < FINISHING_TTL
    except FileNotFoundError:
        return False
    except OSError:
        return True


def origin_ours(br, wt):
    """Whether every address origin is read from or pushed to is a repo the registry lists under its `owner_account` or a
    twin's owner. A guest's repo is listed too, so being listed is not enough. True with no remote at all: nothing can
    leave. With no `origin` every remote is asked (`git clone -o upstream`). An absent or unread registry lists none."""
    remotes = (br.git(wt, "remote") or "").split()
    if not remotes:
        return True
    urls = set()
    for name in ["origin"] if "origin" in remotes else remotes:
        for key in ("url", "pushurl"):   # as configured: `remote get-url` applies the login's rewrites
            urls.update((br.git(wt, "config", "--get-all", "remote.%s.%s" % (name, key)) or "").split("\n"))
    urls.discard("")
    if not urls:
        return False
    common = br.core()
    reg, unreadable = common.read_registry() if common else (None, True)
    reg = reg if isinstance(reg, dict) and not unreadable else {}
    rows = [e for e in (reg.get("repos") or {}).values() if isinstance(e, dict) and e.get("github")]
    owner = reg.get("owner_account")
    owners = {str(e["github"]).lower().partition("/")[0] for e in rows if e.get("twin_of")}
    if isinstance(owner, str):
        owners.add(owner.strip().lstrip("@").lower())
    listed = {str(e["github"]).lower() for e in rows}
    slugs = {m.group(1).lower() if m else "" for m in map(GITHUB_RE.fullmatch, urls)}
    return all(s in listed and s.partition("/")[0] in owners for s in slugs)

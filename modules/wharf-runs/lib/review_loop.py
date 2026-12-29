"""The build review loop's text, for `build-review prompt`, and its attended opening, for `build-review start`.

One template, review-loop.md beside this file, holds the text (docs/attended-review-split-2026-12-22.md S10): dispatch's
build prompt reads it with dispatch's own values, an attended session with its checkout's (S13). `start` (S11) opens the loop a person's own session runs, as the phase
`attended`; after a stop, only on the user's word (S12). The record, the rounds, the verifier's rule, the bar and the cap
stay build-review's: `br`, that module, is handed in."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

TEMPLATE = Path(__file__).resolve().with_name("review-loop.md")
# an attended session is `ours` or `guest` too, by every address of its origin, and `finish` or `publish` by the one it is read
# from, as wharf's `reviewed` reads it (which asks for a workflow.json too): a mirror our own repo pushes to makes its loop a
# guest's, and its brief, its plan's steps and its landing /finish's still
# and a build is `early` too where a ruling on its approach may act
READERS = {"build", "early", "attended", "ours", "guest", "finish", "publish"}
# what dispatch's build prompt fills in, beside the worktree: shell values, printed as they come
BUILD_VALUES = {"brief", "p_check", "p_review", "rv_answer", "rv_cap", "rv_file", "rv_gate", "rv_main", "rv_route"}
MARK_RE = re.compile(r"\[([a-z]+(?: [a-z]+)*)\] ")
SLOT_RE = re.compile(r"@([a-z_]+)@")
# a mark no reader's rule reads: one that opens a line in another spelling, or a reader's name marked further in
NEAR_RE = re.compile(r"\s*\[|.*\[\s*(?:%s)\b[^\]]*\]" % "|".join(sorted(READERS)), re.I)
NO_CORE = "Regatta's core does not load, and it says who is at work here and which repos are ours"
FINISHING_TTL = 2 * 3600   # wharf's checkpoint.FINISHING_TTL: an older `finishing` marker is an abandoned /finish
# owner/name of an address on GitHub itself: a mirror's or a look-alike's holds the same words further in
GITHUB_RE = re.compile(r"(?:(?:https?|git|(?:git\+)?ssh)://(?:[^/@\s]*@)?(?:www\.|ssh\.)?github\.com\.?(?::\d+)?/"
                       r"|(?:[^/@\s]+@)?(?:ssh\.)?github\.com\.?:/?)([^/\s]+/[^/\s]+?)(?:\.git)?/?", re.I)


def render(readers, values, template=None):
    """The template as `readers` (a set of READERS) read it, each slot filled once: a value that holds a mark or a slot
    of its own is printed as it is. ValueError on a mark or a slot nothing answers, in a near spelling too: those would
    print as text to whoever reads the line."""
    out = []
    for line in (TEMPLATE.read_text(encoding="utf-8") if template is None else template).splitlines():
        if line.startswith("#") or not line.strip():
            continue
        mark = MARK_RE.match(line)
        if mark:
            names = set(mark.group(1).split())
            if names - READERS:
                raise ValueError("the loop's template names no reader %s" % ", ".join(sorted(names - READERS)))
        rest = line[mark.end():] if mark else line
        if NEAR_RE.match(rest) or "@" in SLOT_RE.sub("", rest):
            raise ValueError("the loop's template has a mark or a slot it does not read in: %s" % line[:60])
        if not mark or names & readers:
            out.append(rest)
    text = " ".join(out)
    missing = sorted(set(SLOT_RE.findall(text)) - set(values))
    if missing or not text:
        raise ValueError("the loop's template has no value for %s" % (", ".join(missing) or "any line"))
    return SLOT_RE.sub(lambda m: values[m.group(1)], text)


def build_prompt(wt, values, early=False):
    """The loop as dispatch's build prompt holds it: `values` are dispatch's own (BUILD_VALUES), all of them, each text.
    EARLY: a redesign may be proposed, as its ruling may act."""
    if not isinstance(values, dict) or set(values) != BUILD_VALUES or any(not isinstance(v, str) for v in values.values()):
        raise ValueError("--mode build reads dispatch's values as one JSON object of text on stdin: %s"
                         % ", ".join(sorted(BUILD_VALUES)))
    return render({"build", "early"} if early else {"build"}, dict(values, wt=wt, base="origin/" + values["rv_main"], phase="build", loop_phase="", gate_repo="",
                                                                       gate_cli=""))


def gate_cli(br, gate):
    """` --cli <vendor>` for review-gate in a loop a vendor's own session runs, whose reader slot it is, else "". A GATE
    installed apart, older than the flag, would refuse it, so its text goes without."""
    flag = br.session_flag()
    if not flag:
        return ""
    try:
        said = subprocess.run([sys.executable, str(gate), "plan", "--help"], capture_output=True, text=True, timeout=30,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    return " --cli " + flag.split()[-1].partition(":")[0] if "--cli" in said.stdout else ""


def attended_prompt(br, wt):
    """The loop as a person's own session reads it, for the checkout WT, from any folder of it: the base is the repo's
    main, as `start` reads it. ValueError names why there is no text."""
    top = br.git(wt, "rev-parse", "--show-toplevel")
    if not top:
        raise ValueError("%s is no git checkout" % wt)
    common = br.core()
    if common is None:
        raise ValueError(NO_CORE)
    gate = common.tool("review-gate")
    if not gate:
        raise ValueError("wharf's review-gate is not installed here, and the loop plans and merges its reviews with it")
    base, at = br.base_ref(top, br.where(top, br.ATTENDED)[2]), shlex.quote(top)
    fetched, fetch = base.startswith("origin/"), ""
    if "origin" in (br.git(top, "remote") or "").split():   # a ref of it may outlive the remote (traps-landing)
        ref = base if fetched else "origin/" + base
        # by its destination: a clone of one branch fetches no main otherwise (traps-landing)
        fetch = " run `git -C %s fetch origin %s`" % (at, shlex.quote(
            "+refs/heads/%s:refs/remotes/%s" % (ref[len("origin/"):], ref)))
        fetch += " so that %s is current," % shlex.quote(ref) if fetched else (
            " (never fetched here: where that brings %s, print this text again and follow that one, which reads the change "
            "against it; where origin has none yet, go on)," % shlex.quote(ref))
    values = dict(wt=at, base=shlex.quote(base), phase=br.ATTENDED, loop_phase=br.phase_flag(br.ATTENDED), as_session=br.session_flag(), gate_repo=" --repo " + at,
                  gate_cli=gate_cli(br, gate),
                  p_review=shlex.quote(str(br.HERE / "build-review")), p_check=shlex.quote(str(br.HERE / "check")),
                  rv_gate=shlex.quote(str(gate)), p_keel=shlex.quote(str(common.tool("keel") or "keel")),
                  p_reviewed=shlex.quote(str(common.tool("reviewed") or "reviewed")),
                  rv_cap=str(br.rounds_cap()), rv_file="", fetch=fetch)
    if (br.git(top, "remote") or "") and common.registry_unreadable():
        print("build-review: the registry does not read, so this is the text for a clone whose origin is not ours: mend it "
              "and print the text again where the repo is ours", file=sys.stderr)
    return render({br.ATTENDED, "ours" if origin_ours(br, top) else "guest",
                   "finish" if origin_ours(br, top, fetch=True) else "publish"}, values)


def start(br, wt, go_on=None):
    """Open this session's attended loop on the checkout WT, or keep the one it has open with its rounds: what was done,
    in one line. After a stop only GO_ON, the user's own words, opens one. ValueError names why it refuses."""
    path, branch, repo = br.where(wt, br.ATTENDED)
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    why = refusal(br, wt, path, branch, repo, session)
    if why:
        raise ValueError(why)
    old, base = br.load(path), br.base_ref(wt, repo)
    mine = bool(old) and old.get("branch") == branch and old.get("session") == session and not old.get("ended")
    if mine and go_on is None:
        return "this session's attended loop on %s is open already, %d round(s) recorded; it reads %s...HEAD" % (
            branch, len(old.get("rounds") or []), base)
    stop, tip = stopped(br, wt, branch)
    if go_on is not None:
        go_on_from(br, wt, branch, session, go_on, stop, tip, mine)
    elif stop:
        held = br.held_goes_on(wt, old, branch, session)
        raise ValueError("%s. Tell the user what is open and why; on their word alone: build-review start %s%s "
                         "--go-on '<their words>'%s" % (stop, wt, br.session_flag(), ", or this session's next round goes on in its held loop" if held
                                                else ""))
    br.replace_record(wt, path, old, br.fresh_record(wt, branch, repo, session, br.ATTENDED), branch, repo, session)
    return "attended loop opened on %s; it reads %s...HEAD%s" % (
        branch, base, "; its origin does not read as ours, so the loop's record stays in this clone" if not origin_ours(br, wt) else "; origin's round ref did not read, so a stop made elsewhere is not known here"
        if br._SYNCED.get((str(wt), branch)) == "failed" else "")


def stopped(br, wt, branch):
    """(what stopped this branch's reviews and waits for the user's word, or None; the round ref's tip it was read at).
    The ref alone says it, origin's copy fetched first; ValueError where it does not read."""
    tip, why = br.sync_ref(wt, branch)
    ts = br.trailers(wt, tip) if why is None else None
    if ts is None:
        raise ValueError("whether a stop stands on %s is unknown: its round ref does not read (%s)" % (
            branch, why or "git could not read it"))
    hit, said = br.armed_since_continue(ts), []   # every one that stands: one word of the user's answers them all
    if hit:
        item = br.written_item(wt, branch, br.armed_round_sha(ts))
        said.append("round %d of %s's count hit an armed rule and %s" % (hit, branch, (
            "%s in %s, the owner's question about it, is answered: build-review answer %s acts on that" % (item[1], item[0], wt)
            if item[2] else "nobody answered it (%s in %s asks the owner about it already)" % (item[1], item[0]))
            if item else "nobody answered it"))
    stops = br.open_stops(ts)
    last = [t for t in stops if t["kind"] == "cap"][-1:]   # a build's earlier caps had their own fix rounds
    for stop in [t for t in stops if t["kind"] == "stop" or t in last]:
        taken = stop["kind"] == "cap" and any(t["kind"] == "park-taken" for t in ts[ts.index(stop):])   # its Cap park answered
        said.append("%s loop on %s, session %s's, ended %s and %s" % (
            "an attended" if stop["kind"] == "stop" else "a build's", branch, br.short_session(stop.get("session") or "?"),
            stop.get("outcome") or "cap", "the round its owner's answer started has not ended clean" if taken else
            "nobody answered it"))
    return "; ".join(said) or None, tip


def go_on_from(br, wt, branch, session, words, stop, tip, mine):
    """The user's WORDS, written on the round ref as the answer to STOP, read at TIP. ValueError where nothing is written."""
    # one line of plain text: a line break of any kind before a `Build-review:` would write a second trailer
    said = " ".join("".join(c if c.isprintable() else " " for c in words).split())
    if not said:
        raise ValueError("--go-on takes the user's own words")
    if not stop:
        raise ValueError("nothing is stopped on %s: run it without --go-on" % branch)
    if mine:
        raise ValueError("this session's loop on %s is open still, and %s: end it first (build-review end %s%s "
                         "--outcome held, or diverging after an armed hit)" % (branch, stop, wt, br.phase_flag(br.ATTENDED)))
    sha, why = br.append(wt, branch, "The user said to go on: " + said,
                         "continue session=%s by=user source=%s" % (session, br.ATTENDED), expect=tip)
    if not sha:
        raise ValueError("the user's word was not written on the round ref (%s): run it again" % why)


def refusal(br, wt, path, branch, repo, session):
    """Why no attended loop opens here now, or None. PATH is the attended record's; its folder is the checkout's state."""
    common = br.core()
    if common is None:
        return NO_CORE
    who = common.unattended_caller()
    if who:
        return "this run is unattended (%s): its loop is its launcher's" % who
    if not session:
        return ("no CLAUDE_CODE_SESSION_ID: run it from the session that made the change (Codex's or Antigravity's: with "
                "--session <cli>:<id>)")
    if br.landing_session(wt, session) or finishing(path.parent / "finishing"):
        return "a landing is under way in this checkout, and it keeps its own loop (--phase finish)"
    if branch in ("", "HEAD"):
        return "HEAD is on no branch, and a loop's record is a branch's: check out the work's branch first"
    other = at_work(br, common, path, session)
    if other:
        return ("session %s is at work in this checkout (its last write is under %d hours old): let it end, or hand the "
                "checkout over, first" % (br.short_session(other), common.OWNER_TTL // 3600))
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


def origin_ours(br, wt, fetch=False):
    """Whether every address origin is read from or pushed to is a repo the registry lists under its `owner_account` or a
    twin's owner. A guest's repo is listed too, so being listed is not enough. True with no remote at all: nothing can
    leave. With no `origin` every remote is asked (`git clone -o upstream`). An absent or unread registry lists none.
    FETCH: the first address it is read from alone, which is the repository gh opens a pull request on."""
    remotes = (br.git(wt, "remote") or "").split()
    if not remotes:
        return True
    urls = set()
    for name in ["origin"] if "origin" in remotes else remotes:
        for key in ("url",) if fetch else ("url", "pushurl"):   # as configured: `remote get-url` applies the login's rewrites
            urls.update((br.git(wt, "config", "--get-all", "remote.%s.%s" % (name, key)) or "").split("\n")[:1 if fetch else None])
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

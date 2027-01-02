"""One idea's attempt, split at each write outside this host (idea-start S8). begin() keeps the topic, the way, its estimate and
its charge on the idea's row before anything is seeded; seed() makes the seed and binds the branch and tip git shows for it;
send() keeps the queue's single-use grant, then puts the branch in; settle() reads what the queue says of an attempt whose
answer is not known, and closes it where nothing took it.

No reply of pickup or dispatch is believed: git, GitHub and the queue's receipt say what stands, so a lost reply, a killed call
and a crash are one case. No timer sends a put again, and no attempt's topic is used again. The Course lock is held for each
row alone, never over a call. Nothing calls this before S10, whose pass owes the room, the arms, the board's stops and the
instant a start waits for. Every `why` is a fixed sentence: no path, name or word of the note."""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import backlog as b
import backlog_course as course
import backlog_idea_brief as ib
import backlog_rows as rows
import backlog_start as st
import gh_prs
import helmlib

PULLS = 1000   # the newest pull requests read; where they do not reach back to the attempt, none is known to be absent
STATES = ("admitted", "terminal", "sealed", "absent")
UNREAD = "the queue's answer on its start does not read yet"
UNUSED = "its seed was made but never queued"   # the card says after it whether the choice is tried again


class Unclear(Exception):
    """Why an attempt's seed may be in someone's hands, or cannot be read: it is neither sent nor closed meanwhile."""


def begin(i, now=None):
    """({"attempt", "text"}, None) once raw backlog item I's Go has an attempt on its row, charged, or (None, why). TEXT holds the
    note's words, for seed() alone: it is kept nowhere, so a crash before the seed costs this attempt and not the Go."""
    row = course.load().get("ideas", {}).get(i.get("identity"))
    why = _may_begin(row, i)
    if why:
        return None, why
    grant = row["grant"]
    got, why = ib.prepare(i, grant["choice"])
    if why:
        return None, why
    receipts = b.load_peer("idea_receipts.py")
    if receipts is None:
        return None, "the queue's rules for an idea are absent here"
    if gh_prs.origin_slug(got["root"]) is None:   # idle() could never clear its seed, so the charge would stand for good
        return None, "its home's origin is not read as a GitHub repo, so its pull requests could not be"
    way = i["proposal"]["pick"] if grant["choice"] == "go" else grant["choice"][len("way:"):]
    usd = (i.get("way_usd") or {}).get(way)
    if not rows.number(usd) or not usd:
        return None, "its estimate does not read"
    event = dict(event="start", at=time.time() if now is None else now, attempt=receipts.make_topic(i["key"]), usd=usd,
                 lines=got["lines"], home=i["proposal"]["home"], brief=digest(got["text"]))
    with course.locked():
        state = course.load()
        row = state.get("ideas", {}).get(i["identity"])
        why = _may_begin(row, i) or (None if row["grant"] == grant else "its Go changed meanwhile")
        if why:
            return None, why
        rows.transition(state, i["identity"], event)
        course.save(state)
    return dict(attempt=event["attempt"], text=got["text"]), None


def _may_begin(row, i):
    if not row or row["state"] != "go":
        return "no Go stands on it"
    if row["grant"]["by"] not in rows.TAPS:
        return "a start word alone starts nothing yet"
    return None if row["revision"] == rows.revision(i) else "its note or proposal changed since the Go"


def seed(identity, attempt, text, now=None):
    """(branch, None) once ATTEMPT's seed, whose brief is TEXT, stands on origin and its branch and tip are on the row; else
    (None, why), for settle() to close."""
    a, root = _mine(identity, attempt)
    if a is None or a["branch"] is not None or a["brief"] != digest(text):
        return None, "this attempt waits for no seed"
    with tempfile.NamedTemporaryFile("w", suffix=".md", prefix="backlog-brief-", delete=False, encoding="utf-8") as f:
        f.write(text)
    try:
        st.run_tool("pickup", ["seed", attempt, "--file", f.name, "--repo", root, "--no-start"], st.start_env(), cwd=root)
    finally:
        os.unlink(f.name)
    try:
        branch, tip, sent = standing(root, a)
    except Unclear as e:
        return None, str(e)
    if not sent:
        return None, "its seed did not reach origin" if branch else "no seed was made"
    return (branch, None) if _keep(identity, event="seeded", attempt=attempt, branch=branch, tip=tip, now=now) \
        else (None, "this attempt was closed meanwhile")


def send(identity, attempt, expires, now=None):
    """Put ATTEMPT's seed in the queue, once the caller's last checks are done, by a grant that is good until EXPIRES; then what
    settle() says. The grant is on the row before the put, and a second call uses that very one."""
    a, root = _mine(identity, attempt)
    if a is None or a["branch"] is None:
        return None, "this attempt has no seed to send"
    state, got = _queue(root, a, "read")
    if state is None:
        return "starting", UNREAD
    if state != "absent":   # put by hand, or closed: the queue's word comes first
        return settle(identity, now)
    at = time.time() if now is None else now
    try:
        idle(root, a)
        grant = a["queue_grant"] or b.load_peer("idea_receipts.py").issue_grant(
            helmlib._common().CONFIG, destination=got["destination"], attempt=attempt, branch=a["branch"], seed_tip=a["tip"],
            issued_at=int(at), expires_at=int(expires))
    except Unclear as e:
        return "starting", str(e)
    except (AttributeError, KeyError, TypeError, ValueError, OSError):
        return "starting", "no grant for the queue could be made"
    if _keep(identity, event="queue_grant", attempt=attempt, grant=grant, now=at):
        st.run_tool("dispatch", [a["branch"], "--repo", root, "--queue-only", "--idea-grant", json.dumps(grant), "--seed-tip", a["tip"]],
                    st.start_env(), cwd=root)
    return settle(identity, now)


def settle(identity, now=None):
    """(the row's state, why it is not settled or None) after the queue was asked about the idea's open attempt. An admission binds
    its job; an attempt nobody took is closed there first, and only the queue's own seal gives the charge back. Work on the seed
    that the queue does not know of keeps the attempt as it is, sealed or not."""
    a, root = _mine(identity)
    if a is None:
        return (course.load().get("ideas", {}).get(identity) or {}).get("state"), None
    state, got = _queue(root, a, "read")
    try:
        if state == "absent":
            idle(root, a)
            state, got = _queue(root, a, "close")
        if state == "sealed":
            idle(root, a)   # asked again: it may have been taken up between the first look and the seal
    except Unclear as e:
        return "starting", str(e)
    if state in ("admitted", "terminal"):   # an ended job was admitted: how it ended is S9's to read
        taken = got["idea_receipt"]
        if a["branch"] is None and rows.text(taken.get("branch")) and rows.text(taken.get("seed_tip")):   # put by hand before its seed was bound
            _keep(identity, event="seeded", attempt=a["id"], branch=taken["branch"], tip=taken["seed_tip"], now=now)
        _keep(identity, event="admitted", attempt=a["id"], job=taken["job_id"], now=now)
    elif state == "sealed":
        _keep(identity, event="sealed", attempt=a["id"], why=UNUSED if a["branch"] else "its start was cut off before it was queued", now=now)
    else:
        return "starting", UNREAD
    return course.load()["ideas"][identity]["state"], None


# ---- the row ----------------------------------------------------------------------------------

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _mine(identity, attempt=None):
    """(the open attempt of a starting row, its home's checkout), or (None, None); ATTEMPT names the one that is meant."""
    row = course.load().get("ideas", {}).get(identity) or {}
    a = next((x for x in row.get("attempts", []) if row["state"] == "starting" and x["id"] == row["attempt"]), None)
    return (None, None) if a is None or attempt not in (None, a["id"]) else (a, os.fspath(Path(helmlib._common().PROJECTS) / a["home"]))


def _keep(identity, now=None, **event):
    """Give the row EVENT on disk; False where it does not fit the row any more, which another pass or a stop changed."""
    with course.locked():
        state = course.load()
        try:
            rows.transition(state, identity, dict(event, at=time.time() if now is None else now))
        except rows.Refused:
            return False
        course.save(state)
    return True


# ---- what the queue, git and GitHub say ---------------------------------------------------------

def _queue(root, a, verb):
    """(state, its whole answer) of attempt A from the queue's own ref; (None, {}) where it gave none that reads."""
    known = ["--branch", a["branch"], "--seed-tip", a["tip"]] if verb == "close" and a["branch"] else []
    rc, out = st.run_tool("dispatch-queue", ["idea", verb, "--repo", root, "--attempt", a["id"], *known], st.start_env(), cwd=root)
    try:
        got = json.loads(out) if rc == 0 else None
    except (ValueError, RecursionError):
        got = None
    if not isinstance(got, dict) or got.get("attempt") != a["id"] or got.get("state") not in STATES:
        return None, {}
    receipt = got.get("idea_receipt")
    if got["state"] != "absent" and not (isinstance(receipt, dict) and (receipt.get("attempt"), receipt.get("state")) == (a["id"], got["state"])
                                         and (got["state"] == "sealed" or rows.text(receipt.get("job_id")))):
        return None, {}
    return got["state"], got


def idle(root, a):
    """Raise Unclear unless attempt A's seed is untouched or was never made: no worktree, no other commit, no pull request."""
    standing(root, a)
    slug = gh_prs.origin_slug(root)
    try:
        pulls = gh_prs.listed(slug, "number,headRefName,createdAt", "all", PULLS, top=root) if slug and not os.environ.get("PLAN_NO_GH") else None
        oldest = min((dt.datetime.fromisoformat(p["createdAt"].replace("Z", "+00:00")).timestamp() for p in pulls or []), default=0)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        pulls = None
    if pulls is None or len(pulls) >= PULLS and oldest >= a["at"] - rows.CLOCKS:
        raise Unclear("its home's pull requests do not read")
    if any(a["id"] in str(p.get("headRefName")) for p in pulls):
        raise Unclear("a pull request holds its seed")


def standing(root, a):
    """(branch, tip, whether origin has it) of attempt A's own untouched seed, (None, None, False) where none was made, found by
    its topic, which no other attempt has. Unclear for anything else: a worktree, a second commit, another copy, a seed that left,
    a repo that does not read whole. Work under another name that kept neither the seed's commit, its message nor its brief is not seen."""
    topic = a["id"]
    refs = _lines(root, "for-each-ref", "--format=%(objectname) %(refname)")
    far = _lines(root, "ls-remote", "origin", "refs/heads/*" + topic + "*")
    trees = _lines(root, "worktree", "list", "--porcelain")
    here = {ref: tip for tip, _, ref in (ln.partition(" ") for ln in refs) if topic in ref}
    there = {ref.removeprefix("refs/heads/"): tip for tip, _, ref in (ln.partition("\t") for ln in far if ln)}
    names = {ref.removeprefix("refs/heads/").removeprefix("refs/remotes/origin/") for ref in here} | set(there)
    tips = {*here.values(), *there.values()}
    if any(topic in ln for ln in trees) or tips & {ln.removeprefix("HEAD ") for ln in trees}:
        raise Unclear("a worktree holds its seed")
    heads = _heads(root, trees)
    since = ["rev-list", "--all", *heads, "--since=@%d" % (a["at"] - rows.CLOCKS)]
    said = _lines(root, *since, "--fixed-strings", "--grep=Seed: " + topic)          # the seed rebased, under any name
    held = _lines(root, *since, "--full-history", "--", ":(glob)**/*" + topic + "*")   # reworded or squashed, its brief kept
    if {*said, *held} - {"", *tips}:
        raise Unclear("its seed has another commit or copy")
    if not names and a["branch"] is None:
        return None, None, False
    name, tip = min(names, default=""), min(tips, default="")
    if not there and (a["branch"] is not None or "refs/remotes/origin/" + name in here):
        raise Unclear("its seed left origin, so its work may have landed")
    if len(names) != 1 or len(tips) != 1:
        raise Unclear("its seed has another commit or copy")
    if not (_made(root, name, tip, a) if a["branch"] is None else [name, tip] == [a["branch"], a["tip"]]):
        raise Unclear("its seed is not as it was made")
    if _built_on(root, tip, here, heads):
        raise Unclear("other work is built on its seed")
    return name, tip, bool(there)


def _heads(root, trees):
    """The commits the worktrees in TREES stand at. Git lists short, and exits 0, where a worktree's HEAD or a folder of refs
    does not read: Unclear there, since the work it leaves out may be on the seed."""
    def unread(e):
        if not isinstance(e, FileNotFoundError):   # none was made, or git packed it meanwhile
            raise Unclear("its home's refs or worktrees do not read whole")
    for name in ("refs", "worktrees"):
        for _ in os.walk(Path(root) / ".git" / name, onerror=unread):
            pass
    heads = set()
    for tree in "\n".join(trees).split("\n\n"):
        of = dict(ln.partition(" ")[::2] for ln in tree.split("\n"))
        if "HEAD" in of and set(of["HEAD"]) != {"0"}:
            heads.add(of["HEAD"])
        elif "HEAD" in of and "branch" not in of:   # an unborn branch is named
            unread(None)
    return sorted(heads)


def _built_on(root, tip, own, heads):
    """Whether a ref not among the seed's OWN, or a worktree's commit in HEADS, holds the seed's TIP: work on it under another name."""
    if set(_lines(root, "for-each-ref", "--contains", tip, "--format=%(refname)")) - {"", *own}:
        return True
    return _lines(root, "rev-list", "--max-count=1", "--ancestry-path", "^" + tip, *heads) != [""]


def _made(root, name, tip, a):
    """Whether TIP is the one commit `pickup seed` makes for attempt A: its brief, by digest, and that brief's blueprint."""
    at = name.rsplit("/", 1)[-1]
    said = _lines(root, "log", "-1", "--no-show-signature", "--format=%P %s", tip)
    files = _lines(root, "diff-tree", "--root", "--no-commit-id", "-r", "--no-renames", "--name-status", tip)
    brief = "\n".join(_lines(root, "show", "%s:docs/handoff/%s.md" % (tip, at)))
    if brief.startswith("Work: "):   # pickup's own line, which no compare counts (its own_brief)
        brief = brief.partition("\n")[2]
    return bool(name.startswith("claude/") and name.endswith("-" + a["id"]) and re.fullmatch("[0-9a-f]{40} Seed: " + a["id"], said[0])
                and all(ln.startswith(("A\tdocs/handoff/" + at, "A\tdocs/blueprints/" + at)) for ln in files if ln)
                and digest(brief) == a["brief"])


def _lines(root, *args):
    """Git's answer in ROOT, line by line; an empty answer is [""]."""
    try:
        rc, out = st.git_out(root, *args)
    except UnicodeError:
        rc, out = 1, ""
    if rc != 0:
        raise Unclear("its home's git or origin does not answer")
    return out.split("\n")

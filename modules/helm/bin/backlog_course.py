"""Backlog's rolling Course branch and answer ledger (S3). No build starts here.

The branch has no worktree. Its commits are the word ledger; local state keeps the
D-number leases, the consumed tip and grace clocks. All remote page work goes through keel.
"""
import contextlib
import copy
import datetime as dt
import fcntl
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

import backlog as b
import backlog_answers as answers
import backlog_ideas as ideas
import backlog_road as road
import backlog_rows
from backlog_rows import CLOCKS, Refused
import durable
import helmlib

DOC = "docs/backlog/backlog.md"
DAY = 86400
LEASE = 14 * DAY  # a D-number is held per item key this long after its last pass
OPTIONS = {"sail": ("sail", "hold", "kill"), "approve": ("approve", "hold", "kill"),
           "raise": ("raise", "hold", "kill"), "release": ("release", "hold"), "go": ("go", "hold", "kill")}
DETAILS = ("Proposal", "Owner steps", "Start", "Estimate")  # an idea's generated rows, in ideas.lines' order
TITLE = re.compile(r"^(sail|approve|raise|release|go): .* · (.+)$")


def state_path():
    return helmlib._common().CONFIG / "state/helm/backlog-course.json"


def initialized():
    """The marker beside the state: it was saved here once, so its absence is a loss and never a first run."""
    return state_path().with_suffix(".initialized")


def load():
    try:
        s = durable.read(state_path())
        lost = s is None and durable.stands(initialized())
    except durable.Unread:
        raise Refused("helm backlog: Course state unreadable; no words taken")
    if s is None:
        if lost:
            raise Refused("helm backlog: Course state is gone from a host that had one; restore it, or remove its "
                          ".initialized marker to start afresh; no words taken")
        return {"version": 1, "numbers": {}, "next_id": 1, "words": {}, "asked": {}, "cards": []}
    return backlog_rows.cut(check(s), time.time())


def check(s):
    """The whole state, judged alike as it is read and before it is written."""
    if not isinstance(s, dict) or not all(isinstance(s.get(k), dict) for k in ("numbers", "words", "asked")):
        raise Refused("helm backlog: Course state unreadable; no words taken")
    if type(s.get("stop_sequence", 0)) is not int or s.get("stop_sequence", 0) < 0:
        raise Refused("helm backlog: Course stop sequence unreadable; no words taken")
    ids = []
    for key, row in s["numbers"].items():
        if not isinstance(key, str) or not isinstance(row, dict) or not re.fullmatch(r"D[1-9]\d*", row.get("id", "")) \
                or not isinstance(row.get("seen"), (int, float)) or row.get("action") not in OPTIONS:
            raise Refused("helm backlog: Course number leases unreadable; no words taken")
        if row["action"] == "go" and (not re.fullmatch(r"[0-9a-f]{64}", str(row.get("proposal") or "")) or
                not isinstance(row.get("options"), list) or not 3 <= len(row["options"]) <= 5 or
                row["options"][0] != "go" or row["options"][-2:] != ["hold", "kill"] or
                any(not isinstance(w, str) or not re.fullmatch(r"way:[a-z-]+", w) for w in row["options"][1:-2])):
            raise Refused("helm backlog: Course number leases unreadable; no words taken")
        ids.append(row["id"])
    if len(ids) != len(set(ids)) or type(s.get("next_id")) is not int or s["next_id"] <= max(
            (int(x[1:]) for x in ids), default=0):
        raise Refused("helm backlog: Course number leases unreadable; no words taken")
    if s.get("branch") and (not isinstance(s.get("repo"), str) or not road.BRANCH.fullmatch(s["branch"]) or not re.fullmatch(
                r"[0-9a-f]{40}|[0-9a-f]{64}", s.get("cursor", ""))):
        raise Refused("helm backlog: Course branch state unreadable; no words taken")
    if "origin_tip" in s and not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", str(s["origin_tip"])):
        raise Refused("helm backlog: Course branch state unreadable; no words taken")
    if "dropped" in s and (not isinstance(s["dropped"], list) or not all(
            isinstance(x, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", x) for x in s["dropped"])):
        raise Refused("helm backlog: Course branch state unreadable; no words taken")
    details = s.get("idea_details", {})
    if not isinstance(details, dict) or any(
            not re.fullmatch(r"note-[0-9a-f]{12}", key) or not isinstance(rows, list) or not rows or len(rows) % 4 or
            any(not isinstance(line, str) or "\n" in line or not line.startswith("  " + DETAILS[n % 4] + ": ")
                for n, line in enumerate(rows))
            for key, rows in details.items()):
        raise Refused("helm backlog: Course detail manifest unreadable; no words taken")
    if any(not isinstance(s.get(f, []), list) or not all(isinstance(k, str) for k in s.get(f, [])) for f in ("urgent", "told")):
        raise Refused("helm backlog: Course ask state unreadable; no words taken")
    return backlog_rows.check(s)


def save(state):
    """Replace the state whole, on disk before this returns: a crash leaves the old file or the new one."""
    check(state)
    # A conservative stop fence, including recorded ids and releases. Identical Saves do not force endless drains.
    # The caller holds the Course lock; the state and sequence share the same durable replacement.
    before = load()
    stops = lambda s: (s["words"], s.get("lifted", {}), {
        n: {k: r.get(k) for k in ("stop", "seen", "released", "kill_released")} for n, r in s.get("ideas", {}).items()})
    state["stop_sequence"] = max(state.get("stop_sequence", 0), before.get("stop_sequence", 0)) + int(stops(state) != stops(before))
    try:
        data = json.dumps(state, indent=2, sort_keys=True, allow_nan=False) + "\n"
    except ValueError:
        raise Refused("helm backlog: Course state holds no finite number where one is due; nothing written")
    durable.write(state_path(), data, initialized())


class Busy(Refused):
    """Another process holds the Course state's lock."""


@contextlib.contextmanager
def locked(wait=True):
    p = state_path().with_suffix(".lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Busy("helm backlog: Course state is in use; nothing changed")
        yield


@contextlib.contextmanager
def repository_env():
    """The named repository wins over a caller's hook/index environment, for keel too."""
    keep = {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM"}
    old = {k: v for k, v in os.environ.items() if k.startswith("GIT_") and k not in keep
           and not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    try:
        for k in old:
            os.environ.pop(k, None)
        yield
    finally:
        os.environ.update(old)


class Unread(Refused):
    """Git did not answer; the caller must retry rather than refuse an answer for good."""


class Held(BaseException):
    """Carry Unread through Keel's Save handler, which permanently refuses any Exception."""


def git(repo, *args, data=None, env=None, optional=False):  # cq: git-wrapper a fixed Refused, never git's stderr; an unstarted git is Unread even to an optional caller
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], input=data, env=env, text=True,
                           capture_output=True, timeout=60)
    except OSError as e:
        raise Unread("helm backlog: Course git operation did not start") from e
    except subprocess.TimeoutExpired:
        # A stalled push or fetch is a failed one: its caller's rewind must still run.
        r = subprocess.CompletedProcess(args, 124, "", "")
    if r.returncode and not optional:
        raise Unread("helm backlog: Course git operation refused; no build started")
    return None if r.returncode else r.stdout.strip()


def unchecked(repo, branch):
    if "branch refs/heads/" + branch in git(repo, "worktree", "list", "--porcelain").splitlines() or rebasing(repo, branch):
        raise Refused("helm backlog: the Course branch has a worktree; release it before publishing")


def rebasing(repo, branch):
    """Whether a worktree is in the middle of a rebase of BRANCH: its HEAD is detached, so git's list names no branch there."""
    common = Path(repo, git(repo, "rev-parse", "--git-common-dir"))
    for head in (h for d in ("rebase-merge", "rebase-apply") for h in (common / d, *common.glob("worktrees/*/" + d))):
        try:
            if (head / "head-name").read_text(encoding="utf-8", errors="replace").strip() == "refs/heads/" + branch:
                return True
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as e:
            raise Unread("helm backlog: a worktree's rebase record does not read; nothing written") from e
    return False


def commit(repo, branch, base, text, message):
    """A compare-and-swap of just the Course blob, with a private index; never checkout."""
    unchecked(repo, branch)
    blob = git(repo, "hash-object", "-w", "--stdin", data=text)
    with tempfile.TemporaryDirectory(prefix="backlog-index-") as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git(repo, "read-tree", base, env=env)
        git(repo, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, DOC), env=env)
        tree = git(repo, "write-tree", env=env)
    core = helmlib._common()
    try:
        env = dict(os.environ, **(core.commit_identity(repo) if hasattr(core, "commit_identity") else {}))   # none: an older core
    except core.HostWordError as e:
        raise Refused("helm backlog: %s" % e)
    sha = git(repo, "commit-tree", tree, "-p", base, "-F", "-", env=env,
              data="Helm: %s\n\nMarked-By: helm backlog\n" % message)
    git(repo, "update-ref", "refs/heads/" + branch, sha, base)
    return sha


def version(repo, ref):
    """The doc at REF, empty only where that commit has no doc or a root has no parent."""
    text = git(repo, "show", ref + ":" + DOC, optional=True)
    if text is not None:
        return text
    if ref.endswith("^") and not git(repo, "show", "-s", "--format=%P", ref[:-1]):
        return ""
    if git(repo, "ls-tree", "--name-only", ref, "--", DOC):
        raise Unread("helm backlog: a version of the Course doc did not read; nothing judged by it")
    return ""


def pruned(repo, sha):
    """Whether git holds no object SHA. It says ` missing` of one it could not open too, and then names the error."""
    try:
        r = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch-check"], input=sha, text=True, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unread("helm backlog: a Save's own commit did not read; Course publication held") from e
    gone = r.stdout.strip().endswith(" missing")
    if r.returncode or gone and re.search(r"^(error|fatal):", r.stderr, re.M):
        raise Unread("helm backlog: a Save's own commit did not read; Course publication held")
    return gone


def snapshot(keel, repo, ref):
    return {it["id"]: it for it in read_boxes(keel, version(repo, ref))[1]}


def yolo(keel, answer):
    answer = (answer or "").strip()
    return answer.startswith("Taken unattended") or bool(keel.YOLO_ANSWER_RE.match(answer))


def fixed_item(action, answer):
    """A D-item as render writes it for `action`, holding `answer`: what a box read by title alone
    (a doc that does not parse) is judged against, so `word` reads it as it reads a parsed one."""
    return {"answer": answer, "options": list(zip("ABC", OPTIONS[action])),
            "recommended": "B" if action in ("approve", "release") else "A"}


def word(keel, it, action):
    answer = (it.get("answer") or "").strip()
    if not answer or yolo(keel, answer):
        return None
    offered = OPTIONS[action]
    if answer.lower() in ("hold", "kill") and answer.lower() in offered:
        return answer.lower()  # an explicit narrowing word needs no option-letter interpretation
    opts = dict(it.get("options") or [])
    if opts != dict(zip("ABCDE", offered)):
        return None
    if answer.lower() in offered:
        return answer.lower()
    # A letter keeps the meaning this pass offered, never a rewritten option's meaning.
    # the owner's judged `B - <words>` too, passed only when set: a keel older than the keyword still reads the rest
    if it.get("judged") and it.get("typed") not in (None, it["answer"]) and getattr(keel, "tags_apart", str)(it["typed"]) == it["answer"]:
        answer = it["typed"]   # the judged line's grant is of the words as typed; another answer put in the box has none
    kind, pick = keel.pick_of(answer, it["options"], **({"judged": it["judged"]} if it.get("judged") else {}))
    if kind == "recommended":
        pick = keel.rec_letter(it)
    return dict(zip("ABCDE", offered)).get(pick)


def told(state, events):
    """Remember the stops whose words the page now carries, by their events: it may show the words rewritten. Only once
    they are there, for words a failed pass or a refused Save held are carried again."""
    state["told"] = ([e for e in state.get("told", []) if e not in events] + list(events))[-200:]


OTHERS_KEY = "answer title key differs from the D-number lease; refused"


def salvage_idea(state, ident, title, answer, at, sha):
    """An idea's stop from a doc that does not parse; a yes waits for the commit that fixes the doc, under a reworded
    title too. IDENT is the box's number. With no lease nothing says what a letter past A meant: it stops, for the pass rewrites this doc whole."""
    row = answers.lease_of(state, ident) or state["numbers"].get(answers.key_of(title)) or {}
    words = answers.asked(row, title, []) if row else ()
    if not words and answers.YES.fullmatch(answer.strip().lower()):
        return
    if answers.read(answer, list(zip("ABCDE", words)), words) in answers.STOPS:
        why = answers.take(state, row.get("id") or ident, title, answer, list(zip("ABCDE", words)), at, "gap:%s:%s" % (sha, title[-17:]),
                           False, False, sha)
        if why:
            save_card(state, row.get("id") or "commit " + sha[:12], why)


def salvage(keel, repo, sha, state, before, at, gap=None, floor=0):
    """Hold and kill from a commit whose doc does not parse, each box read by the title above it
    (keel's gap_answers: a title two items share reads as no answer). Only narrowing words: they
    need no owner commit, and a letter means the fixed option render writes for that action. `gap`
    holds the unparseable commits before this one; an idea's stop is no older than FLOOR (answers.take)."""
    text = version(repo, sha)
    by_lease = {key: row for key, row in state["numbers"].items()}
    # an idea's box is known by its number, so that a reworded title makes no old answer a new one: its newest answer counts
    was = {ident: folded(it) for ident, it in before.items()}
    last = {(g[5], answers.key_of(t)): g[0] for t, g in (gap or {}).items()}   # another item's box may stand under its number there
    lines = text.split("\n")
    fence = keel.fenced(lines)
    heads = [m for m in (None if fence[k] else keel.item_match(line) for k, line in enumerate(lines)) if m]
    idents = {keel.split_title(m.group("rest"))[0]: "D" + m.group("n") for m in heads}
    numbers = ["D" + m.group("n") for m in heads]
    for title, answer in gapped(keel, text):
        if answer and answers.key_of(title):
            ident, own = idents.get(title), (by_lease.get(answers.key_of(title)) or {}).get("id")
            if numbers.count(ident) > 1 and own and own not in numbers:
                ident = own   # the idea's heading was retyped as another item's: its own number is gone, that one stands twice
            if not answers.is_idea(state, ident, title):   # another item's box, its title edited to name an idea
                save_card(state, ident, OTHERS_KEY)
                continue
            if not yolo(keel, answer) and answer != last.get((ident, answers.key_of(title)), was.get(ident)):
                salvage_idea(state, ident, title, answer, max(at, floor), sha)
            continue
        m = TITLE.fullmatch(title or "")
        row = by_lease.get(m.group(2)) if m else None
        if not answer or not row or row["action"] != m.group(1) or yolo(keel, answer):
            continue
        if row["seen"] < at - LEASE:
            continue  # the lease had expired when this commit was written: read_answers' window
        if answer == " ".join((before.get(row["id"], {}).get("answer") or "").split()):
            continue  # unchanged since the last doc that parsed
        if gap and title in gap and gap[title][0] == answer and gap[title][1] != sha:
            continue  # unchanged since an earlier unparseable commit: its word and time stand
        # Read as a parsed box is (a plain word, a letter, "as recommended"), never by letter alone.
        w = word(keel, fixed_item(row["action"], answer), row["action"])
        if w is None and row["action"] == "sail":
            w = "hold"  # a sail stands only while its box is empty, as read_answers holds it
        if w in ("hold", "kill"):
            state["words"][m.group(2)] = {"word": w, "at": at, "sha": sha}


def gap_boxes(keel, repo, sha, before, gap, gap_shared, at):
    """Record who wrote each box of an unparseable commit `sha`, and when (`at`): a box whose words
    equal its last version (the doc before the gap, or an earlier gap commit) keeps that version's
    author and time. The box's number comes last."""
    text = version(repo, sha)
    body = git(repo, "show", "-s", "--format=%B", sha)
    parents = len(git(repo, "show", "-s", "--format=%P", sha).split())
    lines = text.split("\n")
    fence = keel.fenced(lines)
    heads = [(keel.split_title(m.group("rest"))[0], "D" + m.group("n")) for m in
             (None if fence[k] else keel.item_match(line) for k, line in enumerate(lines)) if m]
    titles, idents = [t for t, _ in heads], dict(heads)
    gap_shared.update(t for t in titles if titles.count(t) > 1)
    was = {it["title"]: " ".join((it.get("answer") or "").split()) for it in before.values()}
    for title, answer in gapped(keel, text):
        if title is None or title in gap_shared:
            continue
        if title in gap and gap[title][0] == answer:
            continue  # unchanged since an earlier gap commit: its author stands
        if title not in gap and answer == was.get(title, ""):
            continue  # unchanged since the last doc that parsed
        gap.pop(title, None)   # the newest box stands last
        gap[title] = (answer, sha, body, parents, at, idents.get(title))


def newest(repo, sha):
    """The latest time any of the last commits up to SHA claims: what is read after them on the branch came after them."""
    return max(map(int, git(repo, "log", "--first-parent", "-n", "200", "--format=%ct", sha).split()))


def idea_answer(keel, state, ident, it, author, when, floor, ahead=False):
    """Take one changed answer on an idea's question; AUTHOR is (sha, body, parents), its body None where
    no one commit can be named. AHEAD means its commit clock cannot date the answer."""
    said = it.get("answer") or ""
    if yolo(keel, said):
        why = "no explicit backlog word picked; refused"
    else:
        lease, tie = answers.lease_of(state, ident), road.event(author[1] or "", ident)
        why = answers.take(state, ident, it["title"], said, it["options"], when, "save:%s:%s" % (author[0], ident),
                           author[1] is not None and road.owners(keel, author[1], author[2], ident),
                           bool(lease) and lease["seen"] >= when - LEASE, author[0], floor,
                           ahead or any(t in (author[1] or "") for t in (keel.TAKEN_BY, keel.SAVED_BY)),
                           answers.event_of(tie[0]) if tie else None)
        if why == answers.ROOM and author[1] is None:
            why = "answer written in an unparseable commit; retype it; refused"
    if why:
        save_card(state, ident, why)   # once: a stop from a broken doc is read again at the commit that mends it


def read_answers(keel, repo, branch, state, now):
    tip = git(repo, "rev-parse", "refs/heads/" + branch)
    cursor = state.get("cursor")
    if not cursor or not on_branch(repo, branch, cursor):
        raise Refused("helm backlog: Course history changed; no words taken")
    # The answers as of the newest commit at or before the cursor whose doc parses: a cursor left
    # on an unparseable tip (its push refused) must not credit the commit fixing it with every
    # answer already in the doc, a refused one included.
    before, unparsed = {}, []
    for sha in git(repo, "rev-list", "--first-parent", "-n", "200", cursor).splitlines():
        try:
            before = snapshot(keel, repo, sha)
            break
        except keel.Stop:
            unparsed.append(sha)
    # One lease window on every road: a page Save judges it in prepare_save, a GitHub edit here and
    # in salvage, a session word in narrow (the landing's review, 2026-11-28: a late hold typed on
    # GitHub was taken). Each word is judged at its own commit's time, so a hold typed while its
    # lease was live stands when the next pass comes later (the landing's review, 2026-11-29).
    by_id = {r["id"]: (key, r) for key, r in state["numbers"].items()}
    # Boxes written in unparseable commits since `before`, by title: {title: (folded answer, sha,
    # body, parents, commit time)}, and the titles two items shared there (no box can be read for
    # them). The commit that fixes the doc never authors an answer it left as it was (build review,
    # 2026-11-27). A cursor left on an unparseable commit seeds them from the commits a previous
    # pass read after `before` (their narrowing words were salvaged then), so the fix is no author
    # of what they wrote (the landing's review, 2026-11-30).
    gap, gap_shared, floor = {}, set(), newest(repo, cursor)
    for sha in reversed(unparsed):
        gap_boxes(keel, repo, sha, before, gap, gap_shared, int(git(repo, "show", "-s", "--format=%ct", sha)))
    for place, sha in enumerate(git(repo, "rev-list", "--reverse", "--first-parent", cursor + ".." + tip).splitlines()):
        at = int(git(repo, "show", "-s", "--format=%ct", sha))
        floor, tick = max(floor, at), place * answers.TICK
        try:
            after = snapshot(keel, repo, sha)
        except keel.Stop:
            # One unparseable commit never stops the ledger: a later commit that fixes the doc is read.
            # Its narrowing words are taken now: the pass rewrites an unparseable tip whole, so a hold
            # typed in the same edit would otherwise never become a word (build review, 2026-11-27).
            salvage(keel, repo, sha, state, before, min(at, now) + tick, gap, min(floor, now) + tick)
            gap_boxes(keel, repo, sha, before, gap, gap_shared, at)
            state["cards"].append({"id": "commit " + sha[:12],
                                   "why": "Course doc unparseable in this commit; only hold and kill taken"})
            continue
        parents = git(repo, "show", "-s", "--format=%P", sha).split()
        body = git(repo, "show", "-s", "--format=%B", sha)
        confirmed = {n for n in after if road.signed(body, n) or keel.saved_event(body) and n in (keel.saved_items(body) or ())}
        for ident, it in after.items():
            old = before.get(ident, {})
            if not it.get("answer") or (ident not in confirmed and
                    (it.get("answer"), it["title"]) == (old.get("answer"), old.get("title"))):
                continue
            folded = " ".join(it["answer"].split())
            if answers.is_idea(state, ident, it["title"]):
                if ident in confirmed or folded != " ".join((old.get("answer") or "").split()):
                    author, when = (sha, body, len(parents)), at
                    if ident not in confirmed and it["title"] in gap and gap[it["title"]][0] == folded:
                        author, when = gap[it["title"]][1:4], gap[it["title"]][4]
                    elif ident not in confirmed and it["title"] in gap_shared:
                        author = (sha, None, 0)
                    idea_answer(keel, state, ident, it, author, min(when, now) + tick, min(floor, now) + tick, when > now + CLOCKS)
                continue
            expected = by_id.get(ident)
            title = TITLE.fullmatch(it["title"])
            if not expected or not title or title.group(2) != expected[0] or title.group(1) != expected[1]["action"]:
                state["cards"].append({"id": ident, "why": OTHERS_KEY})
                continue
            if ident not in confirmed and " ".join(it["answer"].split()) == " ".join((old.get("answer") or "").split()):
                continue  # a display-title edit never changes the answer's original author
            key, row = expected
            author, when = (sha, body, len(parents)), min(at, now)
            if ident not in confirmed and it["title"] in gap and gap[it["title"]][0] == folded:
                # Typed in an unparseable commit: its author, and its time for the lease and the word.
                author, when = gap[it["title"]][1:4], min(gap[it["title"]][4], now)
            elif ident not in confirmed and it["title"] in gap_shared:
                author = None  # written where its title was shared: no commit can be named its author
            if row["seen"] < when - LEASE:
                state["cards"].append({"id": ident, "why": "D-number lease had expired when written; refused"})
                continue
            w = word(keel, it, row["action"])
            if not w and row["action"] == "sail" and not yolo(keel, it.get("answer")):
                # An answer that picks no word still says "not as is": a sail stands only while its
                # box is empty, so the item is held until released (keel's no-pick rule holds too).
                state["cards"].append({"id": ident, "why": "no backlog word picked on a sail; held until released"})
                w = "hold"
            if not w:
                state["cards"].append({"id": ident, "why": "no explicit backlog word picked; refused"})
                continue
            if w not in ("hold", "kill") and author is None:
                state["cards"].append({"id": ident, "why": "answer written in an unparseable commit; retype it; refused"})
                continue
            if w not in ("hold", "kill") and not road.owners(keel, author[1], author[2], ident):
                state["cards"].append({"id": ident, "why": "sail, approve and raise require an owner commit; refused"})
                continue
            if w == "release":
                state["words"].pop(key, None)  # an owner's release lifts a hold; the item is judged afresh
                continue
            state["words"][key] = {"word": w, "at": when, "sha": author[0] if author else sha}
        before, gap, gap_shared = after, {}, set()
    state.update(cursor=tip, cards=state["cards"][-40:])
    return tip


def stopped(taken):
    """What a hold or a kill shows as its reason."""
    return "killed: 90-day cooldown" if taken["word"] == "kill" else "held on the Course doc"


def proved(state, key, taken):
    """Whether the Course branch still shows the owner giving TAKEN, a Go or a way recorded before the rows, whole, on the
    question leased then. An unread proof aborts migration, keeping the ledger word for retry; a changed proof asks again."""
    keel, row, sha = b.load_peer("keel"), state["numbers"].get(key) or {}, str(taken.get("sha"))
    if not keel or not state.get("repo") or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha) \
            or row.get("action") != "go" or row["proposal"] != taken.get("proposal"):
        return False
    repo, ident = state["repo"], row["id"]
    with repository_env():
        try:
            if not on_branch(repo, state["branch"], sha):
                return False
            body, parents = (git(repo, "show", "-s", "--format=" + f, sha) for f in ("%B", "%P"))
            it, old = snapshot(keel, repo, sha).get(ident), snapshot(keel, repo, sha + "^").get(ident, {})
        except Unread:
            raise
        except (Refused, keel.Stop):
            return False
    said = " ".join((it.get("answer") or "").split()) if it else ""
    match = TITLE.fullmatch(it["title"]) if it else None
    fresh = said != " ".join((old.get("answer") or "").split()) or (
        keel.saved_event(body) and ident in (keel.saved_items(body) or set())) or road.signed(body, ident)
    return bool(match and match.groups() == ("go", key) and fresh and road.owners(keel, body, len(parents.split()), ident)
                and answers.read(said, it["options"], row["options"]) == taken["word"])


def weekly_asks(state, now):
    """The week's asks that spend the owner's allowance: a stamped idea's stands outside it."""
    urgent = set(state.get("urgent") or [])
    return sum(t > now - 7 * DAY for k, t in state["asked"].items() if k not in urgent)


def constrain(items, state, now, whole=True, preview=False):
    """Narrow raw candidates before rank spends sailing slots; eligibility is still available here. Each idea is brought
    to its row first (answers.settle, whose word on the ideas that left ITEMS this returns)."""
    def shown(key, taken):
        try:
            return proved(state, key, taken)
        except Unread:
            if not preview:
                raise
            return False   # a read that saves nothing asks the idea again; only a pass waits for the proof
    why = answers.settle(items, state, now, whole, shown, preview)
    for i in items:
        if i.get("kind") == "idea":
            answers.show(i, answers.row_of(state, i["key"])[1], now)
            continue
        taken = state["words"].get(i["key"], {})
        w = taken.get("word")
        if w == "hold" or w == "kill" and now < taken["at"] + 90 * DAY:
            i.update(blocked=True, blocked_why=stopped(taken))
        elif w == "kill":
            i.update(decisions=max(1, i["decisions"]), word_why="kill cooldown ended; a new word is owed")
    return why


def apply(doc, state, now):
    """Apply local words before the caller's final public projection and scrub."""
    grace = int(doc["limits"]["grace"]) * 60
    for i in doc["items"]:
        key = i["key"]
        row, taken = state["numbers"].get(key, {}), state["words"].get(key, {})
        w = taken.get("word")
        i["approval"] = None
        i["approval_at"] = None   # never public: the starter judges an ops:failed bug's approve by it (S19)
        i["sail_after"] = None
        if i.get("kind") == "idea":
            idea = answers.row_of(state, key)[1]
            if idea:
                answers.show(i, idea, now)
        elif w == "hold" or w == "kill" and now < taken["at"] + 90 * DAY:
            if i["group"] != "at_sea":
                i.update(group="blocked", blocked=True, blocked_why=stopped(taken))
        elif w == "kill":
            if i["group"] != "at_sea" and not i.get("barred"):   # the starter could never start it: no word to ask
                i.update(group="word", word_why="kill cooldown ended; a new word is owed")
        elif w in ("approve", "sail", "raise"):
            i["approval"], i["approval_at"] = w, taken.get("at")
            if i["group"] not in ("at_sea", "blocked") and not i.get("blocked"):
                i["group"] = "sailing"
        elif row.get("action") == "sail" and i["group"] in ("sailing", "ready"):
            since = row.get("published")
            i["sail_after"] = since + grace if since is not None else None
            if since is not None and now >= since + grace:
                i["approval"] = "standing sail"
    regroup(doc)
    doc["budgets"]["attention"]["used_decisions"] = weekly_asks(state, now)
    url = b.course_url(state.get("url"))
    doc["course"].update(url=url, state="published" if url else "not published")
    return doc


def regroup(doc):
    """DOC's order, ranks, shown cards and counts, by the groups its items are in now."""
    doc["items"].sort(key=lambda i: (b.GROUPS.index(i["group"]), i.get("approval") != "raise", i.get("rank", 0)))
    for g in b.GROUPS:
        rows = [i for i in doc["items"] if i["group"] == g]
        for n, i in enumerate(rows, 1):
            i["rank"] = n
        if g == "word":
            b.mark_shown(rows, doc["limits"])
        doc["counts"][g] = doc["counts_real"][g] = len(rows)


AWAY = "its row is on the backlog host; not read here"
MOVED = "no pass has read its note and proposal as they stand here; the next pass shows it"


def away():
    """Whether another host keeps the ideas' rows, or none can be told: a state file here may be an old one."""
    judge = getattr(helmlib._common(), "weekly_host", None)
    return bool(judge) and judge("backlog")[0] != "run"


def refresh(doc):
    """An earlier pass's or child's DOC with each idea as its row stands now, however late DOC is written or read: the
    row wins over what built DOC. A row of another revision than the card's answers for no question on it."""
    if not any(i.get("kind") == "idea" for i in doc.get("items") or []):
        return doc
    doc = dict(doc, items=[dict(i) for i in doc["items"]], counts=dict(doc["counts"]), counts_real=dict(doc["counts_real"]))   # the caller keeps its own
    mine = [i for i in doc["items"] if i.get("kind") == "idea"]
    now, state, why = time.time(), None, AWAY
    if not away():
        try:
            state = load()
        except Refused:
            why = "the Course state does not read here"
    for i in mine:
        if (i.get("start_state") or {}).get("state") == "unread":
            continue   # what else held it was lost with that display: the next build shows it whole
        row = answers.row_of(state, i["key"])[1] if state else None
        if not state or not row and "ideas" in state:
            answers.unread(i, MOVED if state else why)
        elif row:
            answers.show(i, row, now)
            now_ = row["revision"]
            if row["state"] in ("waiting", "go", "refused") and (   # what a changed revision resets
                    ideas.signature(i) != now_["binding"] or (i.get("start") or None) != now_["start"]):
                answers.unread(i, MOVED)
    regroup(doc)
    return doc


def lease(i, action, state, now):
    """An item's D-number, kept while its lease lives; an idea's follows its row (answers.lease)."""
    if i.get("kind") == "idea":
        return answers.lease(i, action, state, now)
    key = i["key"]
    row = state["numbers"].get(key)
    if row is None:
        row = state["numbers"][key] = {"id": "D%d" % state["next_id"], "seen": now, "action": action}
        state["next_id"] += 1
    if row["action"] != action:
        row.pop("published", None)
    row.update(seen=now, action=action)
    return row


def choose(doc, state, now, only=None):
    # Leases survive fourteen days after their last listing. Numbers grow monotonically,
    # so even a late Save cannot acquire a retired number's new meaning.
    state["numbers"] = {k: r for k, r in state["numbers"].items() if r["seen"] >= now - LEASE}
    for i in doc["items"]:
        if i.get("kind") == "idea":
            answers.reask(i["key"], state)
    only = {only} if isinstance(only, str) else set(only or ())
    week = {k: t for k, t in state["asked"].items() if t > now - 7 * DAY}
    stamped = {k for k in state.get("urgent") or [] if k in state["asked"]}
    room = max(0, int(doc["limits"]["decisions-week"]) - weekly_asks(state, now))
    # a pass the drain's slack lifted (account-drain S6) offers sails up to its lifted starts-pass, or the rows the lift
    # added to Sailing next could never stand, and would lose the raise they are asked otherwise; the lift reaches the
    # sail rows alone: the page's other rows keep the owner's cap, raised only by each sail shown past the owner's
    # starts-pass (the landing review: a lift Sailing next could not fill offered its room as raises)
    owner = int(doc["limits"]["starts-pass"])
    sails = int((doc.get("lift") or {}).get("starts-pass") or owner)
    cap = owner + int(doc["limits"]["decisions-week"])
    selected, free = [], set()  # free: listed keys that take none of the page's capacity
    held = {k for k, t in state["words"].items() if t.get("word") == "hold"} | {
        r["revision"]["key"] for r in state.get("ideas", {}).values() if r["state"] == "held"}
    offered = sorted(doc["items"], key=lambda i: (-1 if i.get("kind") == "idea" and i.get("start") else
        {"sailing": 0, "word": 1, "ready": 2}.get(i["group"], 3 if i["key"] in held else 4)))
    for i in offered:
        idea = i.get("kind") == "idea" and i["group"] != "at_sea"
        asks = answers.action_of(answers.row_of(state, i["key"])[1], now) if idea else None
        if idea and not asks:
            continue
        release = asks == "release" or not idea and i["key"] in held and i["group"] == "blocked"
        urgent = idea and bool(i.get("start")) and not release
        settled = idea and not release and answers.answered(i, state)  # a Go stands: listed, owing no question
        if only and i["key"] not in only and i["key"] not in state["numbers"]:
            continue
        if i["group"] not in ("sailing", "word", "ready") and not release and not idea:
            continue
        if i.get("kind") == "bug" and not release and (i["group"] != "word" or i.get("blocked")):
            # A logbook bug is the desk's to judge, not a Course answer's, bar one road (issue loop S19): a bug outside
            # the unattended class that the owner's approve may start (backlog_sources' approvable, the one such bug
            # left unblocked in the word group) is asked its approve. Any other bug's approve would spend a weekly ask
            # that changes nothing (S9's landing review); its row on the Backlog view still names what it waits on. A
            # hold already on one still gets its release request: no hold is left with no answer that can lift it.
            continue
        # A release request sits outside the cap: a full page of sails, words and raises must
        # never leave a hold with no answer that can lift it.
        shown_sails = sum(a == "sail" for _, a in selected)
        charged = sum(a != "release" and x["key"] not in free for x, a in selected)
        if not release and not urgent and not settled and charged >= cap + max(0, shown_sails - owner) + (
                i["group"] == "sailing" and shown_sails >= owner):
            continue
        if i["group"] == "sailing" and shown_sails >= sails:
            continue
        key = i["key"]
        if not re.fullmatch(r"[^\s*|`<>]+", key):
            continue  # a scrubbed or malformed identity must never acquire an approval
        # A held item stays on the page as a release request, so a forged hold costs one answer.
        action = "release" if release else "go" if idea else {"sailing": "sail", "word": "approve", "ready": "raise"}[i["group"]]
        if urgent or settled:
            free.add(key)
        if action in ("approve", "go") and not settled and key not in week and not (idea and answers.pending(i, state)):
            if room <= 0 and not urgent:
                continue
            state["asked"][key] = week[key] = now
            if urgent:
                stamped.add(key)
            else:
                room -= 1
        lease(i, action, state, now)
        selected.append((i, action))
    # A sail's grace runs from the showing it stands on: one left off this page starts afresh.
    shown = {i["key"] for i, _ in selected}
    for key, row in state["numbers"].items():
        if key not in shown:
            row.pop("published", None)
    state["urgent"] = sorted(stamped)
    return selected


def clean(value):
    # No source text can manufacture a heading, D-item, link, or step line.
    return re.sub(r"[\\`*_[\]<>|]", "", " ".join(str(value or "").split()))


def parses(keel, text):
    try:
        keel.parse(text or "")
        return True
    except keel.Stop:
        return False


# The page header's fixed sentences: render writes them and carried() ends a note at them.
INTRO = ("Sail, approve, raise and release need an owner commit. Hold lasts until released; kill cools down for 90 days.",
         "The pass pulls Saves before each rewrite. Answer on this Course page or edit its branch by hand.",
         "Hours and week points are priors; live start budgets are judged by the starter.",
         "Needs-your-word allowance: %s / week; standing sail grace: %s minutes.")
# Every refusal card's reason, as the passes append it: a Refused answers row is helm's only whole,
# so a comment typed after one carries (a case holds each append site to this list).
CARD_WHYS = ("answer title key differs from the D-number lease; refused",
             *answers.WHYS,
             "answer written in an unparseable commit; retype it; refused",
             "Course doc unparseable in this commit; only hold and kill taken",
             "Course doc unparseable; Saves wait one pass",
             "D-number lease had expired when written; refused",
             "no backlog word picked on a sail; held until released",
             "no explicit backlog word picked; refused",
             "sail, approve and raise require an owner commit; refused",
             "Save's offered action or options changed; refused")
# The lines render writes, per section: a note ends at the first of them, never at a blank line or
# the owner's own list line, so a note of several paragraphs or bullets carries whole (finish
# review, 2026-11-24, pick A). A row's shape counts as helm's only in the section render writes it
# in, so an owner's `- D3: …` bullet in a note on the header stays the owner's (landing round 2).
WRITTEN = {
    # Whole lines only: an owner's note line that merely starts like one of them stays theirs.
    "head": re.compile(r"^- \*\*D\d+ — "  # keel reads any such line as a D-item, so it is helm's
                       r"|^  - [A-E] — (?:way:[a-z-]+|%s)\s*$" % "|".join(sorted({w for ws in OPTIONS.values() for w in ws})) +
                       r"|^  Reversible: yes\s*$|^  ➤ (?:Recommended: [AB]|Answer:)\s*$|^  Estimate: .*\(prior\)\.\s*$"
                       r"|^Status: \S+ — \d+ of \d+ decisions answered\s*$"
                       r"|^Routed:[ \t]*\S+[ \t]+·[ \t]+page[ \t]+\S+[ \t]+·[ \t]+\S+[ \t]*$"  # keel's ROUTED_RE
                       r"|^(?:%s)\s*$" % "|".join(re.escape(s).replace(re.escape("%s"), r"\S+") for s in INTRO)),
    # A row's whole shape, so words appended to one are the owner's (finish review, 2026-12-02).
    "## Other items": re.compile(r"^- (?:%s) · .* · \S+\s*$" % "|".join(b.GROUPS)),
    "## Refused answers": re.compile(r"^- \S[^:]*: (?:%s)\s*$" % "|".join(re.escape(w) for w in CARD_WHYS)),
}
# A card's or an Other items row's start, whatever was typed after it: the Refused heading closes
# hand-typed feedback by its first card's start, and only a row-shaped line is deduplicated below.
CARD_START = re.compile(r"^- \S[^:]*: (?:%s)" % "|".join(re.escape(w) for w in CARD_WHYS))
ROW_START = re.compile(r"^- (?:%s) · " % "|".join(b.GROUPS))
ANSWER_ROW = re.compile(r"^\s*➤ Answer:")


RENDERED_HEADINGS = {"# Backlog", "## Other items", "## Refused answers", "## Session word", "## Retained narrowing Save"}


OWN_ITEM = re.compile(r"^- \*\*D\d+ — (?:sail|approve|raise|release|go): ")


HEAD_END = re.compile(r"^%s\s*$" % re.escape(INTRO[3]).replace(re.escape("%s"), r"\S+"))


def rendered_item(fence, lines, k):
    """Line k opens a D-item render wrote: its title, then option rows and an Answer row before
    the next item or heading. A title the owner pasted alone into feedback has neither."""
    if fence[k] or not OWN_ITEM.match(lines[k]):
        return False
    rows = set()
    for line in lines[k + 1:]:
        if OWN_ITEM.match(line) or line.startswith("#"):
            break
        if re.match(r"^  - [A-C] — ", line):
            rows.add("option")
        elif re.match(r"^  ➤ Answer:", line):
            rows.add("answer")
            break
    return rows == {"option", "answer"}


def feedback_at(keel, lines):
    """The first unfenced feedback marker after render's header ends, when Other items anchors
    the page. Pasted D-items inside early or trailing feedback must not move its opening marker,
    on an empty D-list too. Without that anchor, take keel's reading or a marker below the last
    D-item render writes; a marker above the D-list or in a fence never opens feedback."""
    fence = keel.fenced(lines)
    other = next((k for k, l in enumerate(lines) if not fence[k] and l.rstrip() == "## Other items"), None)
    if other is not None:
        first = next((k for k, l in enumerate(lines) if k < other and not fence[k] and HEAD_END.match(l)), None)
        if first is None:
            first = next((k for k, l in enumerate(lines) if k < other and not fence[k] and OWN_ITEM.match(l)), -1)
        return next((k for k, l in enumerate(lines) if k > first and not fence[k] and keel.is_feedback_marker(l)), None)
    text = "\n".join(lines)
    at = keel.parse(text)[2] if parses(keel, text) else None
    if at is not None:
        return at
    last = max((k for k, l in enumerate(lines) if not fence[k] and OWN_ITEM.match(l)), default=-1)
    return next((k for k, l in enumerate(lines) if k > last and not fence[k] and keel.is_feedback_marker(l)), None)


def carried_anchors(lines, fence):
    """Where carried() must close or skip: render's own blocks that end a hand-typed feedback
    block, the end of render's header, and each D-item block (True where render wrote it)."""
    other = next((k for k, l in enumerate(lines) if not fence[k] and l.rstrip() == "## Other items"), None)
    # Render's own blocks end a hand-typed feedback block: a D-item it wrote below a marker typed
    # inside the D-list, Other items, and the Refused answers heading below a marker typed under
    # Other items. A title the owner pasted alone into feedback stays theirs.
    closers = {other} if other is not None else set()
    if other is not None:
        closers |= {k for k in range(other) if rendered_item(fence, lines, k)}
        refused = next((k for k, l in enumerate(lines) if k > other and not fence[k]
                        and l.rstrip() == "## Refused answers"), None)
        if refused is not None:
            # render writes the heading only above a card; an owner's own stays theirs. A page comment
            # on the heading sits between it and the first card, so look down to the next heading.
            end = next((k for k in range(refused + 1, len(lines)) if not fence[k] and lines[k].startswith("#")),
                       len(lines))
            if any(not fence[k] and CARD_START.match(lines[k]) for k in range(refused + 1, end)):
                closers.add(refused)
    # A marker typed in render's header (under the title, among its fixed sentences) opens no
    # feedback for keel, but its words are the owner's: carry them up to the next line render
    # wrote there (build review, 2026-11-27). Inside an owner's note it is part of the note.
    head_end = -1
    if other is not None:
        head_end = next((k for k, l in enumerate(lines) if k < other and not fence[k] and
                         (HEAD_END.match(l) or OWN_ITEM.match(l))), other)
    # Every other line render did not write is the owner's too, typed on GitHub as the page's intro
    # invites: a paragraph under the header, Other items or Refused answers, an owner's own heading,
    # and a D-item the owner added, carried whole (the landing's review, 2026-12-01, pick A). A D-item
    # block runs from its title to the next title or heading. In render's own (rendered_item) only
    # the lines render writes stay helm's: its rows, blanks and the answer box, which read_answers
    # and no_pick_boxes own. A line typed between them, or words after a title's closing `**`, is
    # the owner's (finish review, 2026-12-02, pick A). block[k]: True helm's, False the owner's
    # whole line, a string the owner's tail of render's title.
    block, cur, answering, idea = {}, None, False, False
    for k, line in enumerate(lines):
        title = not fence[k] and re.match(r"^- \*\*D\d+ — ", line)
        if title:
            cur, answering = rendered_item(fence, lines, k), False
            idea = bool(re.search(r" · note-[0-9a-f]{12}\*\*", line))
        elif not fence[k] and line.startswith("#"):
            cur = None
        if cur is None:
            continue
        if not cur:
            block[k] = False
        elif title:
            tail = re.match(r"^- \*\*D\d+ — [^*]*\*\*(.*)$", line)
            block[k] = tail.group(1).strip() if tail and tail.group(1).strip() else True
        else:
            answering = answering or (not fence[k] and ANSWER_ROW.match(line) is not None)
            written = WRITTEN["head"].match(line) is not None and not (idea and line.startswith("  Estimate:"))
            block[k] = answering or (not fence[k] and (not line.strip() or written))
    return closers, head_end, block


def detail_rows(lines: list, fence: list, details: dict) -> dict:
    """Only an idea's exact generated rows belong to helm, each once, wherever they stand in its block: a line
    the owner typed among them claims none. A changed row stays the owner's; a suffix appended to a generated row
    carries alone. The manifest of the page on the branch recognizes old values after the proposal changes; it
    may hold several renders' rows, four to each.
    """
    out = {}
    for k, line in enumerate(lines):
        if fence[k] or not (OWN_ITEM.match(line) or ROW_START.match(line)):
            continue
        key = re.search(r" · (note-[0-9a-f]{12})(?:\*\*.*|\s.*)?$", line)
        if not key or key[1] not in details:
            continue
        rows = details[key[1]]
        left = [sorted(rows[f::4], key=len, reverse=True) for f in range(4)]
        for n in range(k + 1, len(lines)):
            if fence[n]:
                continue
            if lines[n].startswith("#") or re.match(r"^- \*\*D\d+ — ", lines[n]) or ROW_START.match(lines[n]) \
                    or ANSWER_ROW.match(lines[n]):
                break
            for field in left:
                expected = next((e for e in field if lines[n].startswith(e)), None)
                if expected is not None:
                    out[n] = lines[n][len(expected):].strip()
                    left.remove(field)
                    break
    return out


def carried(keel, text, details=None):
    """Every line on the previous page render did not write (notes, Open feedback, hand-typed
    paragraphs, headings and D-items), as quoted lines: render rebuilds the page, and words taken
    in from it must stay where the owner and a session can read them. Quoting keeps any carried
    line from reading as a heading or a D-item."""
    owner = re.compile(r"^\s*\*\*%s, [0-9-]+:\*\*" % keel.OWNER_RE)
    out, section, note, feedback = [], "head", False, False
    lines = (text or "").split("\n")  # keel's own indexing: splitlines() would drift on a stray \r
    at, fence = feedback_at(keel, lines), keel.fenced(lines)
    generated = detail_rows(lines, fence, details or {})
    closers, head_end, block = carried_anchors(lines, fence)
    loose = False  # the last line read outside feedback and notes was the owner's
    in_head, outside = False, set()  # outside: indexes in out of lines carried from outside feedback and notes
    for k, line in enumerate(lines):
        if in_head:
            if k < head_end and (fence[k] or not WRITTEN["head"].match(line)):
                s = line.strip()
                out.append(s if s.startswith(">") else ("> " + s if s else ""))
                continue
            in_head = False
        if not feedback and not note and k < head_end and k != at and not fence[k] \
                and keel.is_feedback_marker(line):
            in_head = True
            lead = keel.FEEDBACK_LEAD_RE.match(line)
            rest = line[lead.end():].strip() if lead else ""
            if rest:
                out.append(rest if rest.startswith(">") else "> " + rest)
            continue
        if feedback and k in closers:
            # A hand-typed marker can open feedback before helm's sections. Close it at their
            # anchor and resume parsing notes, cards and any trailing feedback normally.
            # The next marker reopens it: the page's anchors stand, so a D-item title pasted into
            # the trailing feedback moves nothing (keel's own reading of the tail would).
            feedback, note = False, False
            at = next((j for j in range(k + 1, len(lines)) if not fence[j] and keel.is_feedback_marker(lines[j])), None)
        if k == at or (feedback and not fence[k] and keel.is_feedback_marker(line)):
            # A later marker while feedback is open reopens it (render's own heading included),
            # never a quoted line (the landing's review, 2026-11-30).
            # Any marker keel reads opens the section, not only render's own heading; a lead with
            # words after it ("Open feedback: …") keeps them (landing round 2).
            feedback, note = True, False
            lead = keel.FEEDBACK_LEAD_RE.match(line)
            line = line[lead.end():] if lead else ""
            if not line.strip():
                continue
        # Apart from the earlier anchor, a heading the owner wrote inside feedback is theirs.
        elif not feedback and not fence[k] and (line.startswith("## ") or line.startswith("# ")):
            section, note = (line.strip() if line.startswith("## ") else "head"), False
            loose = line.strip() not in RENDERED_HEADINGS
            if loose:  # a heading the owner typed: quoted, so it never reads as one
                out.append("> " + line.strip())
            continue
        if not feedback:
            if k in generated:
                line = generated[k]
                if not line:
                    note, loose = False, False
                    continue
                out.append("> " + line)
                continue
            if note and WRITTEN.get(section, WRITTEN["head"]).match(line):
                note = False  # the rows below a note are not the owner's
            if owner.match(line):
                note, loose = True, False
            elif note and not line.strip():
                out.append("")
                continue
            elif not note:
                if k in block:
                    if isinstance(block[k], str):
                        line, loose = block[k], True  # the owner's words after render's title
                    else:
                        loose = not block[k]  # render's rows are helm's; an owner's line carries whole
                elif not line.strip():
                    if loose and out and out[-1]:
                        out.append("")
                    continue
                else:
                    loose = fence[k] or not WRITTEN.get(section, WRITTEN["head"]).match(line)
                if not loose:
                    continue
                if not line.strip():
                    if out and out[-1]:
                        out.append("")
                    continue
                outside.add(len(out))
        s = line.strip()
        out.append(s if s.startswith(">") else ("> " + s if s else ""))
    # A row-shaped line carried from outside feedback that the page's feedback already quotes was
    # carried by an earlier pass: carried again, a row whose shape WRITTEN misreads would grow the
    # page every pass. Only rows: an owner's own line that repeats an earlier one is new words
    # (finish review round 2, 2026-12-02, pick A).
    quoted = {l for i, l in enumerate(out) if i not in outside and l}
    out = [l for i, l in enumerate(out) if i not in outside or l not in quoted
           or not (ROW_START.match(l[2:]) or CARD_START.match(l[2:]))]
    while out and not out[-1]:
        out.pop()
    while out and not out[0]:
        out.pop(0)
    return out


def above_feedback(keel, text, heading, item):
    """`text` with a section of helm's own (`heading`, one D-item) placed above the page's Open
    feedback: carried() quotes that section as the owner's, so helm's block must precede its
    opening marker to avoid carrying generated content into every later page."""
    lines = text.rstrip("\n").split("\n")
    at = feedback_at(keel, lines)
    at = len(lines) if at is None else at
    block = [heading, "", *item, ""]
    if at and lines[at - 1].strip():
        block.insert(0, "")
    return "\n".join(lines[:at] + block + lines[at:]).rstrip("\n") + "\n"


def no_pick_boxes(keel, state, text, numbers=None):
    """[(id, action, words)] of every answer box on `text` that picked no word, whatever this pass
    selects: the owner's words there carry to Open feedback even when their item leaves the page.
    A doc that does not parse is read box by box under its titles (keel's gap_answers). `numbers`: the
    leases `text` was rendered with, where this pass has re-leased an answered idea since."""
    leased = state["numbers"] if numbers is None else numbers
    if parses(keel, text):
        boxes = [(it["title"], (it.get("answer") or "").strip(), it) for it in read_boxes(keel, text)[1]]
    else:
        boxes = [(t, a, None) for t, a in gapped(keel, text) if t]
    out, seen = [], set()
    for title, raw, it in boxes:
        m = TITLE.fullmatch(title or "")
        row = leased.get(m.group(2)) if m else None
        if not raw or not row or m.group(2) in seen or yolo(keel, raw):
            continue
        if answers.key_of(title):
            words = answers.asked(row, title, it["options"]) if it else answers.offered(row, [])
            none = answers.read(raw, it["options"] if it else list(zip("ABCDE", words)), words) == "ambiguous"
        else:
            none = word(keel, it or fixed_item(m.group(1), raw), m.group(1)) is None
        if none:
            seen.add(m.group(2))
            out.append((it["id"] if it else row["id"], m.group(1), raw))
    return out


def render(doc, state, selected, previous="", keel=None, dropped=(), numbers=None, outgoing=None):
    """The page's text. OUTGOING, a list, gets the event of every box whose words it takes to Open feedback: the caller
    hands them to told() once the page is out."""
    asked = {i["key"] for i, action in selected if action == "go"}
    details = {i["key"]: ideas.lines(i, i["key"] in asked) for i in doc["items"] if i.get("kind") == "idea"}
    # Old state has no manifest: use today's exact rows as a conservative migration.
    # Unrecognized edits carry whole rather than being discarded by vocabulary.
    before = {**details, **state.get("idea_details", {})}
    keep = carried(keel, previous, before) if previous and keel else []
    for text in (dropped if keel else ()):
        keep += [l for l in carried(keel, text, before) if l.strip() and l not in keep]
    boxes, ids = [], set()
    for text in ([previous] if previous and keel else []) + list(dropped if keel else ()):
        for box in no_pick_boxes(keel, state, text, numbers):
            once = (box[0], " ".join(box[2].split()))
            if once not in ids:  # a dropped Save's box carries too, once per D-number and text
                ids.add(once)
                boxes.append(box)
    for ident, action, raw in boxes:
        # Words in a box that picked none are the owner's: the box empties, the text carries.
        box = ["> %s, %s's answer box (no word picked):" % (ident, action)]
        box += ["> " + l.strip() if l.strip() else "" for l in raw.splitlines()]
        keep += [""] + box if keep else box
    if outgoing is not None:
        outgoing += [answers.said(ident, raw) for ident, _, raw in boxes]
    previous = {i["id"]: i for i in read_boxes(keel, previous)[1]} if previous and keel and parses(keel, previous) else {}
    lines = ["# Backlog", "", "Status: proposed — the rolling backlog; no build starts on this page.", "",
             *INTRO[:3], INTRO[3] % (doc["limits"]["decisions-week"], doc["limits"]["grace"]), ""]
    for i, action in selected:
        key = i["key"]
        row = state["numbers"][key]
        old = previous.get(row["id"], {})
        match = TITLE.fullmatch(old.get("title", ""))
        answer = (old.get("answer") or "") if match and match.groups() == (action, key) else ""
        taken = state["words"].get(key)
        if i.get("kind") == "idea":
            # the hold that answered a release question stands as the doc has it: keel knows the words it folded there, no others
            kept = row.get("kept") and answers.read(answer, old.get("options") or [], answers.RELEASE) == "hold"
            answer = answer if kept else answers.shown(answers.row_of(state, key)[1], row)
        elif answer and (not keel or not taken or word(keel, old, action) != taken.get("word")):
            answer = ""  # the refusal card keeps the receipt; the owner can now give a fresh Save
        lines += ["- **%s — %s: %s · %s**" % (row["id"], action, clean(i["title"]), key)]
        est = i.get("est") or {}
        if i.get("kind") == "idea":
            lines += details[key] + [""]
        elif est:
            cost = est.get("cost_eff")
            lines += ["  Estimate: %s; %s lines; ~%s hours (prior)." % (
                "$%.2fe" % cost if cost is not None else "effective cost unread", est.get("lines"), est.get("run_hours")), ""]
        lines += ["  - %s — %s" % (letter, w) for letter, w in zip("ABCDE", row.get("options") if action == "go" else OPTIONS[action])]
        lines += ["", "  Reversible: yes", "", "  ➤ Recommended: " + ("B" if action in ("approve", "release") else "A"),
                  "", "  ➤ Answer:", *("  " + l for l in answer.splitlines()), ""]
    lines += ["## Other items", ""]
    picked = {i["key"] for i, _ in selected}
    for i in doc["items"]:
        if i["key"] not in picked:
            lines.append("- %s · %s · %s" % (i["group"], clean(i["title"]), clean(i["key"])))  # group: the fixed GROUPS word
            if i.get("kind") == "idea":
                lines += details[i["key"]]
    if state["cards"]:
        lines += ["", "## Refused answers", ""]
        lines += ["- %s: %s" % (c["id"], c["why"]) for c in state["cards"]]
    if keep:
        lines += ["", "## Open feedback", "", *keep]  # last: keel appends new feedback at the end
    text = "\n".join(lines) + "\n"
    if keel:
        derived = keel.keel_derive(text)
        status = "Status: %s — %d of %d decisions answered" % ((derived["word"],) + derived["decisions"])
        text = text.replace(lines[2], status, 1)
        if state.get("page"):
            page = state["page"]
            text = keel.with_routed(text, page["at"], page["space"], state["branch"])
    # A departed idea's rows stay known while its lease does: a dropped commit's page may still show them.
    state["idea_details"] = {**{k: rows for k, rows in state.get("idea_details", {}).items() if k in state["numbers"]},
                             **details}
    return text


def ask_mode(repo, branch):
    with helmlib.branch_modes_locked():
        path = helmlib.branch_modes_file()
        modes = b.read_json(path) if os.path.lexists(path) else {}
        if not isinstance(modes, dict):
            raise Refused("helm backlog: branch modes unreadable; Course publication held")
        key = helmlib.branch_key(branch, str(repo))
        if not key:
            raise Refused("helm backlog: the Course branch's mode cannot be keyed")
        modes[key] = {"mode": "ask", "ts": int(time.time())}
        tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(modes, sort_keys=True) + "\n")
        os.replace(tmp, path)


def origin_lacks(repo, head):
    """True only when origin answered and holds no such branch (ls-remote's --exit-code 2)."""
    try:
        return subprocess.run(["git", "-C", str(repo), "ls-remote", "--exit-code", "--heads", "origin", head],
                              capture_output=True, text=True, timeout=60).returncode == 2
    except OSError as e:
        raise Unread("helm backlog: Course git operation did not start") from e
    except subprocess.TimeoutExpired:
        return False


def restore_branch(repo, branch, state):
    """The state names a branch this clone lost. A first pass refused before its first commit leaves
    the branch at main's tip, which wharf reads as merged and a session start archives (build review,
    2026-11-27). Make it again from origin's copy, else, where origin never had it, at the cursor."""
    head, remote = "refs/heads/" + branch, "refs/remotes/origin/" + branch
    cursor = state.get("cursor") or ""
    if git(repo, "fetch", "--no-tags", "--refmap=", "origin", "+%s:%s" % (head, remote), optional=True) is not None:
        far = git(repo, "rev-parse", remote)
        git(repo, "update-ref", head, far, "0" * len(far))
    elif origin_lacks(repo, head) and git(repo, "cat-file", "-e", cursor + "^{commit}", optional=True) is not None:
        git(repo, "update-ref", head, cursor, "0" * len(cursor))
    else:
        raise Refused("helm backlog: the Course branch is missing here and origin's copy is unread; nothing written")


def location(state, repo, now):
    repo = Path(repo or helmlib.current_repo() or ".").resolve()
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    repo = common.parent if common.name == ".git" else common
    if state.get("repo") and Path(state["repo"]).resolve() != repo.resolve():
        raise Refused("helm backlog: this Course state belongs to another repository")
    branch = state.get("branch")
    if not branch:
        core = helmlib._common()
        try:
            host = core.own_word(repo) if hasattr(core, "own_word") else core.host_name()   # the topic is every host's
        except core.HostWordError as e:
            raise Refused("helm backlog: %s" % e)
        if not re.fullmatch(r"[\w.-]+", host):
            raise Refused("helm backlog: host has no valid Course branch name")
        branch = "claude/%s/%s-backlog" % (host, dt.datetime.fromtimestamp(now, dt.timezone.utc).date())
        if git(repo, "rev-parse", "--verify", "refs/heads/" + branch, optional=True):
            raise Refused("helm backlog: a Course branch exists without its state; reconcile it first")
        base = git(repo, "rev-parse", "refs/heads/main")
        git(repo, "update-ref", "refs/heads/" + branch, base, "0" * len(base))
        state.update(repo=str(repo), branch=branch, cursor=base)
    elif git(repo, "rev-parse", "--verify", "-q", "refs/heads/" + branch, optional=True) is None:
        restore_branch(repo, branch, state)
    unchecked(repo, branch)
    return repo, branch


def spent(repo, before, far):
    """Whether every commit of BEFORE that origin's tip FAR lacks is a board's, each of its events one origin holds by another
    commit or a signed choice refused for its conflict with another: nothing here is still to be sent."""
    lines = (git(repo, "log", "--format=%x1e%H%n%B", "%s..%s" % (far, before), optional=True) or "").split("\x1e")
    events = [set(re.findall(r"^Board-Event:[ \t]*(\S+)", rec, re.M)) for rec in lines if rec.strip()]
    if not events or not all(events):
        return False
    have = set(re.findall(r"^Board-Event:[ \t]*(\S+)", git(repo, "log", "--format=%B", far, optional=True) or "", re.M))
    return all(ids <= have for ids in events) or all(ids <= have | conflicted() for ids in events)


def conflicted():
    """The ids of the signed choices this host's board refused as conflicting; none where its inbox does not read."""
    import board_inbox
    try:
        done = board_inbox.load(board_inbox.actions_log())["done"]
    except board_inbox.InboxError:
        return set()
    return {i[len("ev:"):] for i, row in done.items() if i.startswith("ev:") and row["outcome"] == "conflicted"}


def sync_branch(repo, branch, state, unpushed_ok=False):
    """Fast-forward the Course branch from origin before a pass or a word reads or commits.
    `unpushed_ok`: a branch origin has never seen (a first pass) is left as it is."""
    unchecked(repo, branch)
    head, remote = "refs/heads/" + branch, "refs/remotes/origin/" + branch
    before = git(repo, "rev-parse", head)
    if git(repo, "fetch", "--no-tags", "--refmap=", "origin", "+refs/heads/%s:%s" % (branch, remote),
           optional=unpushed_ok) is None:
        if origin_lacks(repo, head):
            return
        raise Refused("helm backlog: Course git operation refused; no build started")
    far, last = git(repo, "rev-parse", remote), state.get("origin_tip")
    if far != before and (not last or git(repo, "merge-base", "--is-ancestor", last, far, optional=True) is not None) \
            and spent(repo, before, far):
        # a push refused under a worktree left the board's commit here alone, and its answer went onto origin past it
        git(repo, "update-ref", head, far, before)
        before = far
    cursor = state.get("cursor")
    if far == before and cursor and git(repo, "merge-base", "--is-ancestor", cursor, far, optional=True) is None \
            and spent(repo, cursor, far):
        # read here before it was dropped, by the lines above or by the board's drain: read on from where the two part
        state["cursor"] = git(repo, "merge-base", cursor, far)
        save(state)
    if far == before or git(repo, "merge-base", "--is-ancestor", far, before, optional=True) is not None:
        # Origin behind the local tip: confirm it only when it moved on from the tip last confirmed,
        # never when it was rewound past it (a later replay on the rewound tip would read as moving
        # on); this pass's own push takes origin forward again (the landing's review, 2026-11-30).
        if not last or git(repo, "merge-base", "--is-ancestor", last, far, optional=True) is not None:
            confirmed(state, far)
        return
    if git(repo, "merge-base", "--is-ancestor", before, far, optional=True) is not None:
        git(repo, "update-ref", head, far, before)
        confirmed(state, far)
        return
    # Diverged. Local-only commits the cursor has already read (a keel Save commit whose push an
    # owner's GitHub edit beat) hold no unread word: their words are in state. Take origin's branch
    # and read from the fork, so the edit is read rather than jamming every pass. A local-only
    # commit the cursor has not read is still refused: its word would be lost.
    # Only origin moving on from the tip last confirmed there is adopted: a rewritten origin (a
    # force-push that replays read commits or drops a hold) would have its words read twice, and a
    # dropped hold lifted with no release (the landing's review, 2026-11-30).
    fork = git(repo, "merge-base", before, far, optional=True)
    cursor = state.get("cursor")
    if not fork or not cursor or git(repo, "merge-base", "--is-ancestor", before, cursor, optional=True) is None \
            or not last or git(repo, "merge-base", "--is-ancestor", last, far, optional=True) is None:
        raise Refused("helm backlog: the Course branch diverged from origin; nothing written")
    git(repo, "update-ref", head, far, before)
    state["cursor"], state["origin_tip"] = fork, far
    # Their words are in state, but a Save's notes and Open feedback live only in its page text:
    # the next publish carries them from this commit (landing round 4; reflog keeps it reachable).
    # A list: a second adoption before a publish lands keeps the first one's words too (round 5).
    if before not in state.setdefault("dropped", []):
        state["dropped"].append(before)
    save(state)


def confirmed(state, sha):
    """Record `sha` as origin's tip, read or pushed: sync_branch adopts only origin moving on from it."""
    if state.get("origin_tip") != sha:
        state["origin_tip"] = sha
        save(state)


def pushed(repo, branch, sha):
    """Push the Course branch; a push git gave up on (its timeout) may still have landed: origin's tip says.
    A git that never started is no push either, so that the caller's rewind still runs."""
    try:
        if git(repo, "push", "origin", "refs/heads/%s:refs/heads/%s" % (branch, branch), optional=True) is not None:
            return True
        remote = git(repo, "ls-remote", "origin", "refs/heads/" + branch, optional=True) or ""
    except Unread:
        return False
    return remote.split()[:1] == [sha]


def push_or_rewind(repo, branch, base, sha, state, leases=None):
    """Put one Course commit on origin before any page shows it (D1-A, 2026-11-23). A refused push
    (an owner's GitHub edit landed meanwhile, origin unreachable or stalled) moves the branch back
    to `base` and the cursor with it, so the next pass fast-forwards onto the edit and reads it; a
    local commit left past origin's tip would jam every later pass as diverged. `leases`: the
    number leases, asks and ideas' detail rows as they stood before this pass chose, put back so the live page's
    titles still match them (`next_id` stays advanced: a number is never given twice). `state["ideas"]` keeps what the pass recorded."""
    if not pushed(repo, branch, sha):
        git(repo, "update-ref", "refs/heads/" + branch, base, sha)
        state["cursor"] = base
        state.update(leases or {})
        save(state)
        raise Refused("helm backlog: the Course push was refused (origin moved or unreachable); "
                      "the next pass reads origin's branch first")
    state["cursor"] = sha
    confirmed(state, sha)
    save(state)


def deployable(keel, repo):
    """keel.sheep's own local refusals, asked before a pass marks a page pending (D2-A, 2026-11-23):
    a deploy that cannot start must never leave `publication_pending` to hold every later pass. The fence
    is keel's page writers' own, `mirror_target` (sheep-mirror-default S1: never_mirrored and three more
    refusals, a malformed registry `guarded` list among them), else never_mirrored for an older keel; any
    refusal holds, a Team scope's included, as this road publishes no Team page."""
    name = keel.repo_name(repo)
    judge = getattr(keel, "mirror_target", None)
    why = judge(name, DOC, Path(repo) / DOC)[1] if judge else keel.never_mirrored(name, DOC)
    if why:
        raise Refused("helm backlog: the Course repository is never mirrored (%s); nothing published" % why)
    if not keel.sheep_key():
        raise Refused("helm backlog: no page key on this host; nothing published")
    if not keel.sheep_bin():
        raise Refused("helm backlog: no page CLI on this host; nothing published")


def page_identity(keel, key, state, text, now):
    """Resolve the original page before a rewrite; an absent pin is never permission to replace it."""
    pin = keel.doc_page(key, text or "", write=False) or {}
    previous = state.get("page") or {}
    space = pin.get("space")
    known = previous or state.get("url") or state.get("publication_pending") or keel.routed_line(text or "")
    if (known and (not text or not space)) or previous and (
            previous.get("key") != key or previous.get("space") != space):
        raise Refused("helm backlog: published Course page identity unresolved; Save pull and rewrite held")
    if space:
        state["page"] = {"key": key, "space": space, "at": previous.get("at") or
            dt.datetime.fromtimestamp(now, dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
    return bool(space)


def read_boxes(keel, text):
    """keel's parse of TEXT, each box read as merge writes it: a `reader-hide` tag typed on GitHub stands there raw."""
    lines, items, feedback = keel.parse(text)
    return lines, [dict(it, answer=getattr(keel, "tags_apart", lambda w: w)(it.get("answer")), typed=it.get("answer")) for it in items], feedback


def gapped(keel, text):
    """keel's gap_answers of TEXT, read as read_boxes() reads a box."""
    return [(t, a and " ".join(getattr(keel, "tags_apart", str)(a).split())) for t, a in keel.gap_answers(text).items()]


def on_page(keel, text):
    """TEXT's questions by number; none where it does not read."""
    try:
        return {it["id"]: it for it in read_boxes(keel, text)[1]}
    except keel.Stop:
        return {}


def freed(state, current):
    """Whether CURRENT is the release question a held idea still leases, and its box shows the release."""
    lease = answers.lease_of(state, current["id"]) if current else None
    return bool(lease) and lease["action"] == "release" \
        and answers.read(folded(current), current["options"], answers.asked(lease, current["title"], current["options"])) == "release"


def stop_ideas(keel, state, historical, data, text="", kept=(), at=None, before=None):
    """Every non-yes a Save gives an idea stops it here, on disk before keel folds, refuses or acknowledges the Save.
    HISTORICAL: the items of the page it was typed on, None where that version does not read; a box that page already
    held is no new word, unless TEXT, the doc now, shows a release there since. KEPT: the answers keel folds in this pull, by
    number, whose commits tell their own order: AT, from the second before the pass began, is earlier than them all. BEFORE(number, words):
    the Save's own instant where it is surely older than the commit that put WORDS in that box, else None. Returns {number: (the stop, its words' standing)}, the standing None where an open tab only sent
    them again, else answers.typed's word, or why the stop waits for its note."""
    old, heard, now = {it["id"]: it for it in historical or []}, {}, on_page(keel, text)
    for ident, said in (data.get("items") or {}).items():
        it = old.get(ident) or {}
        if not isinstance(said, str) or not said.strip() or yolo(keel, said) or not answers.is_idea(state, ident, it.get("title")) \
                or " ".join(said.split()) == folded(it) and not freed(state, now.get(ident)) \
                or not it and answers.YES.fullmatch(said.strip().lower()):
            continue
        lease = answers.lease_of(state, ident)
        options = it.get("options") or []
        if not it and lease:   # the page does not read, but a number's options never change
            options = list(zip(answers.LETTERS, answers.offered(lease, [])))
        w = answers.read(said, options, answers.asked(lease, it.get("title"), options))
        if w not in answers.STOPS:
            continue
        key = answers.note_of(state, ident, it.get("title"))
        targets = answers.named(state, ident, answers.key_of(it.get("title")))
        if targets:
            over = freed(state, now.get(ident)) and folded(now[ident]) != dict(kept).get(ident) \
                and any("stop" in state["ideas"][n] for n in targets)   # else that release was read, and the stop came after it
            older = before(ident, folded(now[ident])) if over and before else None
            when = older or (time.time() if over or at is None else at)
            heard[ident] = w, answers.typed(state, ident, targets, said, w, when, over and not older)
            if w == "hold" and heard[ident][1] is None and freed(state, now.get(ident)):
                heard[ident] = w, "stands"   # said before, but later than the release in the box: read_answers judges its commit
        elif key:
            taken, event = state["words"].get(key), answers.said(ident, said)
            if isinstance(taken, dict) and taken.get("event") == event:
                heard[ident] = w, "stands"
                continue
            answers.record(state, key, w, time.time(), event=event)
            heard[ident] = w, answers.KEPT if "ideas" in state else "new"
            if "ideas" in state:   # saved with the word: a Save that waits reads it as standing next time
                save_card(state, ident, answers.KEPT)
    if any(standing for _, standing in heard.values()):
        save(state)
    return heard


def folded(it):
    return " ".join(((it or {}).get("answer") or "").split())


def save_card(state, ident, why):
    """A refusal card, once, for a pass that failed after it kept the Save and reads it again; and the newest, for the cut
    takes the oldest."""
    card = {"id": ident, "why": why}
    state["cards"] = [k for k in state["cards"] if k != card] + [card]


def off_page(keel, state, it, answer, heard, text):
    """What a stop that keel folds into no box still owes the owner on the page: its card, and its words for Open feedback
    ("" when none). Words the page carried, or TEXT (the doc as keel has folded it so far) holds, owe nothing again."""
    w, standing = heard
    if not standing or w != "ambiguous" and standing != answers.KEPT:
        return ""
    title = TITLE.fullmatch(it["title"])
    words = "%s, %s's answer box (no word picked):\n%s" % (it["id"], title.group(1) if title else "go", answer.strip())
    if w == "ambiguous" and (answers.said(it["id"], answer) in state.get("told", []) or keel.in_doc(words, text, feedback=True)):
        return ""
    save_card(state, it["id"], answers.KEPT if standing == answers.KEPT else answers.UNPICKED)
    return words if w == "ambiguous" else ""


def message(repo, sha):
    """(commit SHA's body, how many parents it has)."""
    return git(repo, "show", "-s", "--format=%B", sha), len(git(repo, "show", "-s", "--format=%P", sha).split())


def stops(keel, it, words):
    """The stop that WORDS in question IT's box are to read_answers, an idea's or a sail's unlisted words among them, else
    None. A box is read as an idea's by its go or its key, and where its title was edited to no form of one."""
    title, words = TITLE.fullmatch(it["title"]), str(words or "").strip()
    if not words or yolo(keel, words):
        return None
    if not title or title.group(1) == "go" or answers.key_of(it["title"]):
        said = answers.read(words, it["options"], tuple(w for _, w in it["options"]))
        return said if said in answers.STOPS else None
    said = word(keel, dict(it, answer=words, typed=None, judged=None), title.group(1))
    return said if said in ("hold", "kill") else "ambiguous" if not said and title.group(1) == "sail" else None


def rooms(keel, repo, ref, it):
    """Whether the words in question IT's box, as the doc at REF holds them, are proved a room's (road.room) by the commit
    that put them there, the owner having given them no second time since. Any doubt of whose they are says no."""
    said, ident = folded(it), it["id"]
    if not said:
        return False
    shas = git(repo, "rev-list", "--first-parent", "-n", "200", ref).splitlines()
    with contextlib.suppress(keel.Stop):   # a version that does not parse names no author
        if folded(snapshot(keel, repo, shas[0]).get(ident)) != said:
            return False   # another answer of this pull, on no commit yet
        for one, older in zip(shas, shas[1:]):
            by, was = message(repo, one), snapshot(keel, repo, older)
            if road.gave_again(keel, *by, ident):
                return False
            if folded(was.get(ident)) != said:
                return bool(was) and road.room(keel, *by, ident)   # no boxes before: the doc came in with its answers
    return False


def gives_way(keel, repo, ref, it, words, own):
    """Whether WORDS, the owner's where OWN, replace what stands in question IT's box at REF: a room's yes grants nothing, so
    any answer of the owner's does, and a stop of anyone's. A room's stop stands, bar its hold on a release question,
    which the owner's own answer there lifts or takes over."""
    held = stops(keel, it, it.get("answer"))
    if held and not (own and held == "hold" and tuple(w for _, w in it["options"]) == answers.RELEASE):
        return False
    return bool(own or stops(keel, it, words)) and rooms(keel, repo, ref, it)


def wrote(keel, repo, branch, sha, ident, words):
    """The newest commit since the page at SHA that put WORDS in IDENT's box, or by which the owner gave them there again,
    or None where no version tells."""
    for one in git(repo, "rev-list", "--first-parent", sha + "..refs/heads/" + branch).splitlines():
        try:
            if words != folded(snapshot(keel, repo, one).get(ident)) or words == folded(snapshot(keel, repo, one + "^").get(ident)) \
                    and not road.gave_again(keel, *message(repo, one), ident):
                continue
        except keel.Stop:
            continue
        return one
    return None


def not_owners(keel, repo, branch, sha, ident, words):
    """Whether the commit that put WORDS in IDENT's box, since the page at SHA, is an agent's or a guest's. One whose
    author no version tells reads as the owner's, for two choices of the owner's only hold. An unread version raises Unread."""
    one = wrote(keel, repo, branch, sha, ident, words)
    if not one:
        return False
    return not road.owners(keel, *message(repo, one), ident)


def older_save(keel, repo, branch, sv, ident, words, last=None):
    """The instant of Save SV where it is surely older than the commit that put WORDS in IDENT's box, else None: within
    CLOCKS of each other, or with either unread, no order is known, and the caller takes the stop as the later. Words on no
    commit yet are a comment's of this pull, whose commit comes after LAST, the pull's instant for SV, and before SV's own."""
    at = keel.epoch(str(sv.get("at") or ""))
    try:
        if words != folded(on_page(keel, version(repo, "refs/heads/" + branch)).get(ident)):
            return last
        one = wrote(keel, repo, branch, sv["data"]["sha"], ident, words)
        return at if at and one and at + CLOCKS < int(git(repo, "show", "-s", "--format=%ct", one)) else None
    except Unread:
        return None   # no known order: the stop stands


def stopped_since(keel, repo, branch, sv, it, lease):
    """Whether a commit since the page of Save SV put a stop in IT's box that is not surely older than the Save, though other
    words stand over it now. A commit that only leaves the stop there is not the one that gave it, bar the owner's own in its words. A doc that does
    not parse counts as such a stop, its next version's box as a new one: which of its boxes salvage() took for the idea
    turns on the numbers leased then, so none is read a second time here, and the release is only asked again."""
    at = keel.epoch(str(sv.get("at") or "")) or 0
    for one in git(repo, "rev-list", "--first-parent", sv["data"]["sha"] + "..refs/heads/" + branch).splitlines():
        if int(git(repo, "show", "-s", "--format=%ct", one)) + CLOCKS < at:
            continue
        try:
            box = snapshot(keel, repo, one).get(it["id"])
        except keel.Stop:
            return True
        said, was = folded(box), ""
        with contextlib.suppress(keel.Stop):
            was = folded(snapshot(keel, repo, one + "^").get(it["id"]))
        if said and (said != was or road.gave_again(keel, *message(repo, one), it["id"])) and not yolo(keel, said) and answers.read(
                said, box["options"], answers.asked(lease and lease[1], box["title"], box["options"])) in answers.STOPS:
            return True
    return False


def signed_since(keel, repo, branch, sv, it, current, answer, owner, guests):
    """Whether Save SV's ANSWER to question IT, a pick that is no stop, meets a stop the owner signed on the board after its page.
    Where that stop came in words the box held already no text moved, so keel would fold the older word over it. The Save's own time
    tells nothing, since an open tab sends its boxes again with each Save; a release counts from a page that shows the signed stop.
    GUESTS: the words this pull's guests left in a box, by number, on no commit yet."""
    if not current or stops(keel, it, answer) or " ".join(answer.split()) == folded(it):
        return False
    said = folded(current)
    if said and not stops(keel, current, current["answer"]) and said != guests.get(it["id"]) \
            and not not_owners(keel, repo, branch, sv["data"]["sha"], it["id"], said):
        return False   # the owner gave another answer since
    title = TITLE.fullmatch(it["title"])
    if owner and title and not answers.key_of(it["title"]) and not word(keel, dict(it, answer=answer), title.group(1)):
        return False   # the owner's words that pick nothing go into a step's box, which stays held
    for one in git(repo, "rev-list", "--first-parent", sv["data"]["sha"] + "..refs/heads/" + branch).splitlines():
        by = message(repo, one)
        if not road.gave_again(keel, *by, it["id"]):
            continue
        with contextlib.suppress(keel.Stop):   # a version that does not parse counts as the stop
            if not stops(keel, current, folded(snapshot(keel, repo, one).get(it["id"]))):
                return False   # the owner's later answer took the stop's place
        if road.signed(by[0], it["id"]):
            return True
    return False


def as_shown(keel, text, it):
    """TEXT with IT's answer box as the page it was asked on showed it."""
    lines, items, _ = keel.parse(text)
    now = next(i for i in items if i["id"] == it["id"])
    head = lines[now["answer_line"]]
    lines[now["answer_line"]:now["answer_end"]] = [head[:len(head) - len(head.lstrip())] + keel.ANSWER, ""]
    return keel.merge("\n".join(lines), {"items": {it["id"]: it["answer"]} if folded(it) else {}, "comments": [], "feedback": ""})[0]


def idea_save(keel, state, it, current, answer, lease, moved, others):
    """What becomes of one idea answer of a Save: folded by keel onto its question ("keep"); settled here, where keel would
    drop it, for its question left the page, lost its title or shows another answer since ("gone", a stop's; "changed",
    another choice than the Go that stands, or than one typed on the branch that no pass has read yet); refused; or None
    where its box held it already. MOVED: the box shows another answer than its page did, and no Save of this pull put it
    there. OTHERS: an agent or a guest did."""
    if " ".join(answer.split()) == folded(it) and not freed(state, current):
        return None
    if yolo(keel, answer):
        return "refuse"
    title, now = TITLE.fullmatch(it["title"]), TITLE.fullmatch(current["title"]) if current else None
    here = title and now and now.groups() == title.groups()
    offered = answers.asked(lease and lease[1], it["title"], it["options"])
    w = answers.read(answer, it["options"], offered)
    if w in answers.STOPS:
        return None if current and folded(current) == " ".join(answer.split()) else "keep" if here and (not moved or w == "hold" and freed(state, current)) else "gone"
    asked = [state["ideas"][n] for n in answers.named(state, it["id"])]
    if w == "release" and any("stop" not in r and it["id"] in r["spent"] for r in asked):
        return None   # it counted already: an open tab sends every box again
    if not (here and lease and title.groups() == (lease[1]["action"], lease[0]) and it["options"] == current["options"]):
        return "refuse"
    row = answers.row_of(state, lease[0])[1] or {}
    stands = answers.standing(row) or w if row.get("offer") == it["id"] else w
    typed = answers.read(folded(current), current["options"], offered) if moved and not others and folded(current) else w
    return "changed" if moved and (stands != w or typed not in answers.STOPS + (w,)) else "keep"


def boxed(keel, text, ident, answer):
    """The words IDENT's box holds once keel has folded ANSWER into TEXT: a line that starts with a Markdown mark is no answer."""
    after = keel.merge(text, {"items": {ident: answer}, "comments": [], "feedback": ""})[0]
    return folded(on_page(keel, after).get(ident))


def folds(keel, text, ident, answer):
    """Whether keel, folding ANSWER into IDENT's box, reads the same words back: a line that starts with a Markdown mark is no answer."""
    try:
        after = keel.merge(text, {"items": {ident: answer}, "comments": [], "feedback": ""})[0]
    except keel.Stop:
        return False
    return folded(on_page(keel, after).get(ident)) == " ".join(answer.split())


def unanswered(keel, state, it, current, lease):
    """Whether CURRENT's box holds a mere refused yes: the question is the page's own, and no Go stands on it."""
    said, row = folded(current), (answers.row_of(state, lease[0])[1] or {}) if lease else {}
    return bool(lease) and answers.standing(row) is None and not folded(it) and current["answer_line"] is not None \
        and current["title"] == it["title"] and current["options"] == it["options"] \
        and (yolo(keel, said) or answers.read(said, it["options"], answers.asked(lease[1], it["title"], it["options"])) not in answers.STOPS)


def keeps_words(state, data, historical, rejected):
    """Whether a Save whose every answer is refused still folds, for its feedback or comments: an idea's old number, like an
    unchanged or resent box, is no reason to lose them."""
    comments = data.get("comments")
    return any([data.get("feedback"), *(comments if isinstance(comments, list) else [])]) \
        and all(answers.is_idea(state, it["id"], it["title"]) for it in historical if it["id"] in rejected)


def second_choice(state, ident, answer, key, owner):
    """Another choice than the one standing on question IDENT: the owner's holds the idea, a guest's only gets its card."""
    if not owner:
        save_card(state, ident, answers.ROOM)
        return
    both, at = answers.named(state, ident), time.time()
    if both:
        answers.typed(state, ident, both, answer, "ambiguous", at)
    else:   # no row yet: the ledger holds the stop for the pass that makes them
        answers.record(state, key, "ambiguous", at, event=answers.said(ident, answer))
    save_card(state, ident, answers.CHANGED)
    save(state)


def on_branch(repo, branch, sha):
    """Prove ancestry from the branch's commit list if merge-base gives no answer."""
    ref = "refs/heads/" + branch
    return isinstance(sha, str) and bool(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha)) and (
        git(repo, "merge-base", "--is-ancestor", sha, ref, optional=True) is not None or sha in git(repo, "rev-list", ref).split())


def given(keel, repo, branch, sha, ident, words):
    """Whether the owner gave WORDS on question IDENT since the page at SHA already: an open tab sends its boxes again."""
    for one in git(repo, "rev-list", "--first-parent", sha + "..refs/heads/" + branch).splitlines():
        with contextlib.suppress(keel.Stop):
            if folded(snapshot(keel, repo, one).get(ident)) == words and road.gave_again(keel, *message(repo, one), ident):
                return True
    return False


def over_room(keel, repo, branch, text, sha, it, current, answer, owner):
    """TEXT, with question IT's box as a Save's page showed it where the Save's ANSWER takes the place of a room's yes that came
    after the page and fills the box now (CURRENT): keel would keep that yes. Only new words do: a tab sends every box again."""
    if not current or current["answer_line"] is None or " ".join(answer.split()) == folded(it) or folded(it) == folded(current) \
            or stops(keel, current, current["answer"]) or not gives_way(keel, repo, "refs/heads/" + branch, current, answer, owner) \
            or owner and not stops(keel, it, answer) and given(keel, repo, branch, sha, it["id"], " ".join(answer.split())):
        return text
    return as_shown(keel, text, it)


def note_guests(guests, present, allowed, owner):
    """Keep in GUESTS the words a guest's Save of this pull puts in a box, by number, until a Save of the owner's takes the box."""
    for ident, answer in allowed.items():
        if owner:
            guests.pop(ident, None)
        elif folded(present.get(ident)) != " ".join(answer.split()):   # the owner's words, said again, stay the owner's
            guests[ident] = " ".join(answer.split())


def prepare_save(keel, repo, branch, state, text, sv, pulled=None):
    """Validate each answer against its offered version; restore only retained narrowing items. PULLED is one pull's own
    memory: the idea answers keel folds for it by number (`kept`), the words its Saves carry, by event (`sent`), those a guest's put in a box (`guests`), and `at`, the last of its Saves' instants."""
    pulled = {"kept": {}, "sent": {}} if pulled is None else pulled
    data = sv.get("data") or {}
    if data.get("items"):   # as keel's merge writes them: a `reader-hide` tag typed in one stands in its box as plain text
        data = dict(data, items={n: getattr(keel, "tags_apart", lambda w: w)(w) for n, w in data["items"].items()})
    sha = data.get("sha")
    if not on_branch(repo, branch, sha):
        stop_ideas(keel, state, None, data, text)
        raise Refused("helm backlog: Save's offered page version unreadable; refused")
    then = version(repo, sha)
    try:
        lines, historical, _ = read_boxes(keel, then)
    except keel.Stop:
        stop_ideas(keel, state, None, data, text)
        raise
    if "at" in pulled:
        pulled["at"] += answers.TICK   # a later Save's words are the newer
    heard = stop_ideas(keel, state, historical, data, text, pulled["kept"], pulled.get("at"),
                       lambda ident, words: older_save(keel, repo, branch, sv, ident, words, pulled.get("at")))
    settled = {n for n, (_, standing) in heard.items() if not standing}   # boxes with nothing left to fold or refuse
    owed, owner, guests = [], keel.owner_viewer(keel.save_viewer(sv)), pulled.setdefault("guests", {})
    present = {it["id"]: it for it in read_boxes(keel, text)[1]}
    by_id = {row["id"]: (key, row) for key, row in state["numbers"].items() if row["seen"] >= time.time() - LEASE}
    allowed, rejected = {}, []
    for it in historical:
        lease = by_id.get(it["id"])
        answer = (data.get("items") or {}).get(it["id"])
        title = TITLE.fullmatch(it["title"])
        if not isinstance(answer, str) or not answer.strip() or it["id"] in settled:
            continue
        old_action = title.group(1) if title else None
        current = present.get(it["id"])
        if signed_since(keel, repo, branch, sv, it, current, answer, owner, guests):
            settled.add(it["id"])
            save_card(state, it["id"], answers.SIGNED if owner else answers.ROOM)
            continue
        if answers.is_idea(state, it["id"], it["title"]):
            moved = folded(current) not in (folded(it), pulled["kept"].get(it["id"]))
            others = moved and bool(folded(current)) and not_owners(keel, repo, branch, sha, it["id"], folded(current))
            # an agent may respell a release of the owner's that is later than this Save's stop
            stale = it["id"] in heard and freed(state, current) and older_save(keel, repo, branch, sv, it["id"], folded(current))
            if owner and others and unanswered(keel, state, it, current, lease) and not stale \
                    and not stopped_since(keel, repo, branch, sv, it, lease):
                text = as_shown(keel, text, it)   # else keel keeps the refused yes over the owner's answer
                present = {i["id"]: i for i in read_boxes(keel, text)[1]}
                current, moved = present[it["id"]], False
            verdict = idea_save(keel, state, it, current, answer, lease, moved, others)
            if verdict == "keep" and it["id"] in heard and not folds(keel, text, it["id"], answer):
                verdict = "gone"   # keel would show an empty box: its card and its words go the way of an old page's
            if verdict == "refuse":
                rejected.append(it["id"])
                if owner and not yolo(keel, answer):
                    answers.refused_yes(state, it["id"], time.time())
            elif verdict == "keep":
                allowed[it["id"]] = answer
                if not moved or folded(current) != " ".join(answer.split()):   # where keel keeps the box, it shows other words
                    pulled["kept"][it["id"]] = " ".join(answer.split())
            else:
                settled.add(it["id"])
                if verdict == "gone" and it["id"] in heard:
                    words = off_page(keel, state, it, answer, heard[it["id"]], text)
                    if words:
                        owed.append(words)
                        pulled["sent"][answers.said(it["id"], answer)] = words
                if verdict == "changed":
                    second_choice(state, it["id"], answer, lease[0], owner)
            continue
        offered = word(keel, dict(it, answer=answer), old_action) if old_action else None
        current_title = TITLE.fullmatch(current["title"]) if current else None
        same_lease = lease and title and title.group(2) == lease[0]
        stable = same_lease and current_title and current_title.groups() == (lease[1]["action"], lease[0]) and \
            old_action == lease[1]["action"] and it["options"] == current["options"] and \
            offered == word(keel, dict(current, answer=answer), lease[1]["action"])
        narrowing = same_lease and offered in ("hold", "kill") and (not current or
            current_title and current_title.groups() == (lease[1]["action"], lease[0]) and
            offered == word(keel, dict(current, answer=answer), lease[1]["action"]))
        if not stable and not narrowing:
            rejected.append(it["id"])
            continue
        if not current and narrowing:
            # A removed item still needs its original action lease before restoration.
            if old_action != lease[1]["action"]:
                rejected.append(it["id"])
                continue
            text = above_feedback(keel, text, "## Retained narrowing Save", lines[it["start"]:it["end"]])
        text = over_room(keel, repo, branch, text, sha, it, current, answer, owner)
        allowed[it["id"]] = answer
    if rejected and not allowed and not settled and not keeps_words(state, data, historical, rejected):
        raise Refused("helm backlog: Save's offered action or options changed; widening refused")
    note_guests(guests, present, allowed, owner)
    for ident in rejected:
        save_card(state, ident, "Save's offered action or options changed; refused")
    if owed:
        own = data["feedback"].strip() if isinstance(data.get("feedback"), str) else ""
        if own and keel.in_doc(own, text, feedback=True):
            own = ""   # keel knows a resent feedback by its whole text, which the words below would change
        data = dict(data, feedback="\n\n".join(filter(None, [own, *owed])))
    return text, dict(sv, data=dict(data, items=allowed))


def pull(keel, key, repo, branch, state, since=None):
    """Fold the page's Saves, one commit each; unread history leaves every Save pending.
    SINCE is the pass's clock, which read_answers takes no commit to be later than."""
    if not callable(getattr(keel, "recover_save_progress", None)):
        raise Refused("helm backlog: keel cannot preserve individual Saves; Course rewrite held")
    pulled = {"kept": {}, "sent": {}, "at": int(time.time() if since is None else since) - 1}

    def prepare(text, sv):
        try:
            return prepare_save(keel, repo, branch, state, text, sv, pulled)
        except Unread as e:
            raise Held(str(e)) from e
        except OSError as e:   # the state did not save (a full disk): the Save waits as for an unread git
            raise Held("helm backlog: the Course state did not save; Saves wait one pass") from e

    with contextlib.redirect_stdout(io.StringIO()):
        try:
            keel.sheep_pull(key, write=True, plumb=True, separate_saves=True, save_prepare=prepare)
        except Held as e:
            raise Unread(str(e)) from e
        finally:   # a pull that fails has committed the Saves before
            try:
                if pulled["sent"]:
                    now = version(repo, "refs/heads/" + branch)
                    told(state, [e for e, words in pulled["sent"].items() if keel.in_doc(words, now, feedback=True)])
            finally:
                # Keel may have consumed Saves already: keep their cards even if the receipt read failed.
                save(state)


def scrub_page(text, fence, keel, public_doc, state):
    """Public proposal metadata is already fenced. Preserve its generated protocol, and
    exact leased option rows; scrub every owner addition and other free-text line."""
    safe = {line for i in public_doc["items"] if i.get("kind") == "idea" for asked in (False, True) for line in ideas.lines(i, asked)}
    # These fixed generated sentences carry no source text. Rewriting a vocabulary
    # collision here would turn the header itself into fresh feedback each pass.
    safe.update(INTRO[:3])
    safe.add(INTRO[3] % (public_doc["limits"]["decisions-week"], public_doc["limits"]["grace"]))
    tools = ideas.libraries(fence.common) if safe else None
    allowed = {"go", "release", "hold", "kill"} | ({"way:" + w for w in tools[0].WAYS} if tools else set())
    keys = {i["key"] for i in public_doc["items"] if i.get("kind") == "idea" and
            re.fullmatch(r"note-[0-9a-f]{12}", str(i.get("key") or ""))}
    lines, protected = text.split("\n"), {}
    try:
        for it in keel.parse(text)[1]:
            title = TITLE.fullmatch(it["title"])
            row = state["numbers"].get(title.group(2)) if title else None
            if row and title.group(1) == row["action"] and row["id"] == it["id"] and title.group(2) in keys:
                head = "- **%s — %s**" % (it["id"], it["title"])
                if lines[it["start"]].startswith(head):
                    display = it["title"].split(": ", 1)[1].rsplit(" · ", 1)[0]
                    protected[it["start"]] = "- **%s — %s: %s · %s**%s" % (
                        it["id"], row["action"], fence.scrub(display), title.group(2),
                        fence.scrub(lines[it["start"]][len(head):]))
            if row and title.group(1) == row["action"] and row["action"] in ("go", "release") and row["id"] == it["id"]:
                offered = list(zip("ABCDE", row["options"] if row["action"] == "go" else OPTIONS["release"]))
                if row.get("kept") and answers.read(folded(it), it["options"], answers.RELEASE) == "hold":
                    protected.update((n, lines[n]) for n in range(it["answer_line"] + 1, it["answer_end"]))
                if it["options"] == offered and all(w in allowed for _, w in offered):
                    safe.update("  - %s — %s" % pair for pair in offered)
    except keel.Stop:
        return fence.scrub(text)
    other, fenced = False, keel.fenced(lines)
    for n, line in enumerate(lines):
        if fenced[n]:
            continue
        if line.startswith("#"):
            other = line == "## Other items"
        match = re.fullmatch(r"(- (?:%s) · )(.*) · (note-[0-9a-f]{12})(.*)" % "|".join(b.GROUPS), line) if other else None
        if match and match[3] in keys:
            protected[n] = match[1] + fence.scrub(match[2]) + " · " + match[3] + fence.scrub(match[4])
    return "\n".join(protected.get(n, line if line in safe else fence.scrub(line)) for n, line in enumerate(lines))


def built(args, state, fence, only, bar, now):
    """(a pass's backlog, whether the board may read it). The board reads the starter's view for two hours: an
    unbarred or one-repo ranking never replaces it. A scoped kick takes the starter's own bar, or an item it can never
    start would hold a standing sail's slot until its next pass."""
    if only and bar is None:
        import backlog_start
        bar = backlog_start.pre_bar(backlog_start.started_rows(now), now, queue=backlog_start.Reads().queue())
    more = {}
    if bar is None:   # a typed publish ranks by the bugs' line as the starter does, or a step's sail and grace end with it
        import backlog_start
        more["started"] = []   # a record that does not read holds every start, never this page nor a step's slot
        with contextlib.suppress(Refused, b.ScopeRefused):
            more["started"] = backlog_start.started_rows(now)
    doc = b.build(args.repo, None, course_state=state, fence=fence, keep=getattr(args, "keep", None),
                  fetch_entries=bool(only) or getattr(args, "fetch_entries", False), bar=bar,
                  extra=pass_extra(args, state, now), **more)
    if only and not set([only] if isinstance(only, str) else only) <= {i["key"] for i in doc["items"]}:
        raise Refused("helm backlog: scoped idea unread or absent; card pending")
    if doc["fenced"]["items"] is None:
        raise Refused("helm backlog: sources fenced; Course rewrite held")
    return doc, bar is not None and not args.repo


def shows(keel, key, tip):
    """Whether the live page names TIP, or no commit. keel's own redraw, after a Save it refused whole, names the last commit that
    moved a line, and an owner's hold in the box's words may be past it: a release from that page would read as older."""
    return (keel.pins().get(key) or {}).get("sha") in (None, tip)


def publish(args):
    if args.scope:
        raise Refused("helm backlog: scoped reads stay local; the shared Course pass takes no --scope")
    keel = b.load_peer("keel")
    if not keel:
        raise Refused("helm backlog: keel not installed; Course publication skipped")
    with locked(), repository_env():
        now, state = time.time(), load()
        only, bar = getattr(args, "only", None), getattr(args, "bar", None)
        if only and not state.get("repo"):
            # sparks' own kick, from whatever folder it runs in: only a person's first publish picks the Course's repo
            raise Refused("helm backlog: Course not published yet; card pending")
        target = Path(args.course_repo or state.get("repo") or helmlib.current_repo() or ".").resolve()
        fence = b.Fence(helmlib._common())
        if fence.source_hidden(target) or fence.hidden(helmlib._common().repo_key(str(target))):
            raise Refused("helm backlog: the Course repository is fenced; nothing published")
        repo, branch = location(state, target, now)
        save(state)  # retain ownership even if the first source read or page publish fails
        sync_branch(repo, branch, state, unpushed_ok=True)  # an owner's GitHub edit is read this pass
        deployable(keel, repo)
        ask_mode(repo, branch)
        key = "%s@%s:%s" % (keel.repo_name(repo), branch, DOC)
        exists = version(repo, "refs/heads/" + branch)
        if page_identity(keel, key, state, exists, now):
            save(state)
            if parses(keel, exists):
                # A failed pull holds the rewrite: an unread Save never loses its page version.
                pull(keel, key, repo, branch, state, now)
            else:
                # A hand edit left the tip unparseable, and keel cannot fold a Save onto it. This
                # pass rewrites the doc whole; the page keeps its Saves for the next pass's pull.
                save_card(state, "branch tip", "Course doc unparseable; Saves wait one pass")
        tip = read_answers(keel, repo, branch, state, now)
        save(state)   # a stop outlives a build or a deploy that fails after it
        previous = version(repo, tip)
        doc, cache = built(args, state, fence, only, bar, now)
        leases = json.loads(json.dumps({"numbers": state["numbers"], "asked": state["asked"],
                                        "urgent": state.get("urgent", []), "idea_details": state.get("idea_details", {})}))
        selected = choose(doc, state, now, only=only)
        # A pruned commit holds no pass; an existing commit whose doc did not read holds it.
        dropped = [version(repo, sha) for sha in state.get("dropped", [])
                   if not pruned(repo, sha)]
        outgoing = []
        text = scrub_page(render(doc, state, selected, previous, keel, dropped, leases["numbers"], outgoing), fence, keel, doc, state)
        same = bool(previous) and text.rstrip("\n") == previous.rstrip("\n") and b.course_url(state.get("url")) \
            and not state.get("publication_pending") and not state.get("dropped")
        if same and shows(keel, key, tip) and state.get("deployed") == tip and state.get("origin_tip") == tip:
            # An hourly pass over an unchanged backlog commits, pushes and deploys nothing (S4 runs it each hour).
            # A Save the pull committed since the last deploy moved the tip: the page is redeployed, uncommitted.
            save(state)
            doc = b.public(apply(doc, state, time.time()), fence)
            if cache:
                b.write_pass(doc, fence, time.time())
            print(json.dumps(doc, ensure_ascii=False) if args.json else
                  "Backlog Course unchanged; nothing committed or deployed; no build started.")
            return
        # Persist leases before exposing their D-ids. A failure can leave an unused lease,
        # never an exposed number that a later pass silently gives another key.
        save(state)
        if not same:
            base, tip = tip, commit(repo, branch, tip, text, "refresh the backlog Course doc")
            push_or_rewind(repo, branch, base, tip, state, leases)
        elif state.get("origin_tip") != tip:
            # A Save keel committed but could not push: on origin before any page shows it (D1-A).
            if not pushed(repo, branch, tip):
                raise Refused("helm backlog: the Course push was refused (origin moved or unreachable); "
                              "the page keeps its last version")
            confirmed(state, tip)
        told(state, outgoing)
        state.pop("dropped", None)  # on origin now, in this page's Open feedback
        state["publication_pending"] = True
        save(state)
        remote = git(repo, "config", "--get", "remote.origin.url", optional=True) or ""
        match = keel.GITHUB_RE.match(remote)
        def deploy():
            with contextlib.redirect_stdout(io.StringIO()):
                return keel.sheep(None, plain=True, src={"top": repo, "branch": branch, "rel": DOC,
                    "slug": match.group(1) if match else None, "key": key, "repo": keel.repo_name(repo),
                    "text": text, "sha": tip, "figs": {}})[0]
        url = deploy()
        # Keel writes the server's identity into its pin. Persist it before another operation
        # can fail, and carry it in the branch so another host can find the same page.
        if not page_identity(keel, key, state, text, now) or not b.course_url(url):
            raise Refused("helm backlog: published Course page identity unreadable; rewrite held")
        state["url"] = url
        save(state)
        routed = keel.with_routed(text, state["page"]["at"], state["page"]["space"], branch)
        if routed != text:
            # The first deploy assigned the identity. Pull even before this metadata-only
            # rewrite: an owner can already Save on the newly published page.
            pull(keel, key, repo, branch, state)
            tip = read_answers(keel, repo, branch, state, time.time())
            # git() strips its answer: give the Course doc its final newline back.
            text = scrub_page(keel.with_routed(git(repo, "show", tip + ":" + DOC) + "\n",
                state["page"]["at"], state["page"]["space"], branch), fence, keel, doc, state)
            base, tip = tip, commit(repo, branch, tip, text, "retain the backlog Course page identity")
            push_or_rewind(repo, branch, base, tip, state)
            url = deploy()
        publication_done(doc, state, selected, tip, url, fence, args, cache)


def publication_done(doc, state, selected, tip, url, fence, args, cache):
    published = time.time()
    for i, action in selected:
        if action == "sail":
            state["numbers"][i["key"]].setdefault("published", published)
        elif action == "go":   # the seven days of an idea's question run from its page
            backlog_rows.transition(state, state["numbers"][i["key"]]["idea"], {
                "event": "published", "offer": state["numbers"][i["key"]]["id"], "at": published})
    state.update(url=url, publication_pending=False, deployed=tip)
    save(state)
    doc = b.public(apply(doc, state, published), fence)
    if cache:
        b.write_pass(doc, fence, published)
    print(json.dumps(doc, ensure_ascii=False) if args.json else
          "Backlog Course published; no build started. " + str(doc["course"]["url"] or ""))


LIFT_FRESH = 2 * 3600   # s a starter pass's lift stands for a typed publish: past the next hourly pass, which sets it anew


def pass_extra(args, state, now):
    """The starts the drain's slack grants this build (account-drain S6). The starter's pass gives its own and STATE keeps
    it; a typed publish takes the last pass's while it is fresh, so it neither demotes the sails the lift added nor drops
    their stamps and restarts their grace (the fix round's review). A lift that does not read, or is stale, is none."""
    extra = getattr(args, "extra", None)
    if isinstance(extra, int) and not isinstance(extra, bool):
        state["lift"] = {"extra": max(0, extra), "at": now}
        return max(0, extra)
    last = state.get("lift") if isinstance(state.get("lift"), dict) else {}
    x, at = last.get("extra"), last.get("at")
    ok = isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 1000 and isinstance(at, (int, float)) \
        and not isinstance(at, bool) and 0 <= now - at < LIFT_FRESH
    return x if ok else 0


def at_home(word):
    """Refuse WORD, which goes into this host's Course state, off the backlog host: no pass would read it there."""
    where, line, _notes = helmlib._common().weekly_host("backlog")
    if where != "run":
        raise Refused("helm backlog: %s is the backlog host's word, where its pass reads it (%s); give it "
                      "there, or answer the Course page" % (word, line))


def approve(args):
    """`helm backlog approve bug:<Key>` (issue loop S19): the owner's approve of a logbook bug outside the unattended
    class, given in an attended session. It writes no Course commit: keel takes no session's commit as the owner's
    (owners_commit), so the word goes straight into the Course state's ledger, where a page answer read from the branch
    lands too, and the starter's next pass judges the bug afresh by every guard. Refused to every unattended marker (a
    builder's, a skipper's, dispatch's depth and ship markers), to any key but an approvable bug's, and over a hold."""
    from charterlib import unattended
    if unattended() or os.environ.get("SKIPPER_SCOPE"):
        raise Refused("helm backlog: approve requires an attended session; unattended caller refused")
    if not args.key or not re.fullmatch(r"bug:[^\s*|`<>]+", args.key):
        raise Refused("helm backlog: approve takes a logbook bug's key (bug:<Key>); any other item's is a Course answer")
    # the word, the start record and the desk's verdicts are this host's files, and only the backlog host's starter
    # reads them: elsewhere a word would sit unread, or be refused for a verdict that never arrives (S19's build review)
    at_home("approve")
    import backlog_start   # the starter's own bar, so an approve is refused where its start would be (round 2)
    keep, at = {}, time.time()
    try:
        bar = backlog_start.pre_bar(backlog_start.started_rows(at), at, queue=backlog_start.Reads().queue())
    except b.ScopeRefused as e:
        raise Refused("helm backlog: the start record does not read (%s); no word written" % e)
    b.build(getattr(args, "repo", None), None, keep=keep, bar=bar)
    item = next((i for i in (keep.get("raw") or {}).get("items") or [] if i.get("key") == args.key), None)
    if not item or item.get("kind") != "bug":
        raise Refused("helm backlog: item key is absent or fenced; no word written")
    if not item.get("approvable"):
        raise Refused("helm backlog: no approve starts this bug: %s" % keep["fence"].scrub(
            item.get("approve_why") or "its start is the desk's"))
    live = backlog_start.failed_live(item)
    if not live and item.get("failed_attempt"):
        # a failed bug's earlier attempt is found through what reads it at sea; one of those unread could hide it
        unread = sorted(k for k in backlog_start.AT_SEA_READS
                        if ((keep.get("raw") or {}).get("sources") or {}).get(k) != "ok")
        live = "what is at sea did not read (%s)" % ", ".join(unread) if unread else None
    if item.get("at_sea") or item.get("barred") or live:
        # an approve given now would outlive the run at sea, and count as fresh once it failed (S19's build review)
        raise Refused("helm backlog: this bug is at sea or barred (%s); approve it once that clears" % keep["fence"].scrub(
            "at sea" if item.get("at_sea") else live or item.get("blocked_why") or "barred"))
    with locked():
        state = load()
        now, taken = time.time(), state["words"].get(args.key) or {}
        if taken.get("word") == "hold" or taken.get("word") == "kill" and now < float(taken.get("at") or 0) + 90 * DAY:
            raise Refused("helm backlog: this bug is held or killed on the Course doc; release it there first")
        state["words"][args.key] = {"word": "approve", "at": now, "sha": None, "by": "session"}
        save(state)
    print("Backlog approve recorded for %s; the starter's next pass judges it by every guard." % args.key)


def spend_approve(key):
    """Drop KEY's approve once a start it made is queued (S19): an approve starts one run, so an ops:failed bug asks
    a fresh one. None, or why the word could not be dropped (the start record's one-run rule still holds the bug)."""
    try:
        with locked():
            state = load()
            if (state["words"].get(key) or {}).get("word") == "approve":
                del state["words"][key]
                save(state)
    except (Refused, OSError) as e:
        return "its approve was not spent (%s)" % (e if isinstance(e, Refused) else type(e).__name__)
    return None


def narrow_idea(args, state):
    """An idea's hold or kill goes straight onto its row, so no refused push, stale page or edited note loses it; the next
    pass shows it. The row is found by the key as the board or the page showed it, or by the note's location where its
    edit was read by no pass yet; an idea with no row keeps its stop in the ledger, for a word that publishes no page makes
    no rows and no new numbers."""
    at_home(args.action)
    now, keep = time.time(), {}
    took = answers.session_stop(state, args.key, args.action, now)
    if not took:
        if args.key not in {i["key"] for i in b.build(getattr(args, "repo", None), None, keep=keep)["items"]}:
            raise Refused("helm backlog: item key is absent or fenced; no answer written")
        raw = (keep.get("raw") or {}).get("items") or []
        identity = next((i.get("identity") for i in raw if i["key"] == args.key), None)
        if not answers.session_stop(state, args.key, args.action, now, identity):
            answers.record(state, args.key, args.action, now, event="session:" + uuid.uuid4().hex)
    save(state)
    if took == "kept" and "ideas" in state:
        print("Backlog %s kept: %s." % (args.action, answers.KEPT))
    else:
        print("Backlog %s recorded; the next Course pass shows it." % args.action)


def narrow(args):
    from charterlib import unattended
    if unattended():
        raise Refused("helm backlog: hold and kill require an attended session; unattended caller refused")
    if not args.key:
        raise Refused("helm backlog: hold or kill needs an item key")
    keel = b.load_peer("keel")
    if not keel:
        raise Refused("helm backlog: keel not installed; no answer written")
    with locked(), repository_env():
        state = load()
        if not state.get("repo") or not state.get("branch"):
            raise Refused("helm backlog: publish the Course doc before writing a word")
        repo, branch = location(state, args.course_repo or state["repo"], time.time())
        if answers.key_of(args.key):
            return narrow_idea(args, state)
        sync_branch(repo, branch, state)
        row = state["numbers"].get(args.key)
        if row and row["seen"] < time.time() - LEASE:
            raise Refused("helm backlog: this item's D-number lease has expired; publish the Course doc before a word")
        tip = git(repo, "rev-parse", "refs/heads/" + branch)
        text = git(repo, "show", tip + ":" + DOC) + "\n"  # git() strips the doc's final newline
        try:
            items = keel.parse(text)[1]
        except keel.Stop:
            raise Refused("helm backlog: the Course doc on its branch does not parse; "
                          "publish rewrites it, then give the word again")
        it = next((i for i in items if row and i["id"] == row["id"]), None)
        title = TITLE.fullmatch(it["title"]) if it else None
        if it and (not title or title.group(2) != args.key or title.group(1) != row["action"]):
            raise Refused("helm backlog: answer title key differs from the D-number lease; refused")
        if not it:
            doc = b.build(getattr(args, "repo", None), None, course_state=copy.deepcopy(state), preview=True)
            item = next((i for i in doc["items"] if i["key"] == args.key), None)
            if not item or not re.fullmatch(r"[^\s*|`<>]+", args.key):
                raise Refused("helm backlog: item key is absent or fenced; no answer written")
            if item.get("kind") == "bug" and state["words"].get(args.key, {}).get("word") not in ("hold", "approve"):
                # an approved bug (S19) leaves the page for Sailing next: a hold or kill still reaches it here
                raise Refused("helm backlog: a bug is the desk's; remove its ops:takeable label to stop it")
            # Off the page, the lease's action may be stale (a release the owner already gave):
            # judge the item as it stands now, a release only while a hold is on it.
            action = ("release" if state["words"].get(args.key, {}).get("word") == "hold" else
                      {"sailing": "sail", "word": "approve", "ready": "raise"}.get(item["group"], "approve"))
            row = lease(item, action, state, time.time())
            known = state.get("idea_details", {})
            piece = render(doc, state, [(item, row["action"])])
            state["idea_details"] = known   # this item's block alone joins the page: the ideas' rows are the last publish's
            lines, items, _ = keel.parse(piece)
            text = above_feedback(keel, text, "## Session word", lines[items[0]["start"]:items[0]["end"]])
            save(state)
        if args.action not in OPTIONS[row["action"]]:
            # A held item's D-item offers release or hold: a kill written there reads as no word.
            raise Refused("helm backlog: this item is held; release it before a kill")
        ask_mode(repo, branch)
        # Words in the box that pick no word are the owner's: they carry to Open feedback, as a
        # rewrite carries them, before the session's word takes the box (the landing's review, 2026-11-30).
        kept = "\n\n".join("%s, %s's answer box (no word picked):\n%s" % box
                             for box in no_pick_boxes(keel, state, text) if box[0] == row["id"])
        text = keel.merge(text, {"items": {row["id"]: args.action}, "comments": [], "feedback": kept})[0]
        sha = commit(repo, branch, tip, text, args.action + " a backlog item")
        if not pushed(repo, branch, sha):
            git(repo, "update-ref", "refs/heads/" + branch, tip, sha)  # never left past origin's tip
            raise Refused("helm backlog: the Course push was refused; no answer written, try again")
        confirmed(state, sha)
        print("Backlog %s committed; the next Course pass reads the word." % args.action)

"""Backlog's rolling Course branch and answer ledger (S3). No build starts here.

The branch has no worktree. Its commits are the word ledger; local state keeps the
D-number leases, the consumed tip and grace clocks. All remote page work goes through keel.
"""
import contextlib
import datetime as dt
import fcntl
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

import backlog as b
import backlog_ideas as ideas
import backlog_rows
from backlog_rows import Refused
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


def _unique(pairs):
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError("a key stands twice")
    return dict(pairs)


def _finite(word):
    if not math.isfinite(float(word)):
        raise ValueError("no finite number")
    return float(word)


def load():
    p = state_path()
    if not os.path.lexists(p):
        if os.path.lexists(initialized()):
            raise Refused("helm backlog: Course state is gone from a host that had one; restore it, or remove its "
                          ".initialized marker to start afresh; no words taken")
        return {"version": 1, "numbers": {}, "next_id": 1, "words": {}, "asked": {}, "cards": []}
    try:
        s = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique, parse_float=_finite, parse_constant=_finite)
    except (OSError, ValueError, RecursionError):   # a torn, doubled or non-finite file; bad UTF-8 is a ValueError
        raise Refused("helm backlog: Course state unreadable; no words taken")
    return check(s)


def check(s):
    """The whole state, judged alike as it is read and before it is written."""
    if not isinstance(s, dict) or not all(isinstance(s.get(k), dict) for k in ("numbers", "words", "asked")):
        raise Refused("helm backlog: Course state unreadable; no words taken")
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
    if s.get("branch") and (not isinstance(s.get("repo"), str) or not re.fullmatch(
            r"claude/[\w.-]+/\d{4}-\d{2}-\d{2}-backlog", s["branch"]) or not re.fullmatch(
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
    if not isinstance(s.get("urgent", []), list) or not all(isinstance(k, str) for k in s.get("urgent", [])):
        raise Refused("helm backlog: Course ask state unreadable; no words taken")
    return backlog_rows.check(s)


def save(state):
    """Replace the state whole, on disk before this returns: a crash leaves the old file or the new one."""
    p = state_path()
    check(state)
    try:
        data = json.dumps(state, indent=2, sort_keys=True, allow_nan=False) + "\n"
    except ValueError:
        raise Refused("helm backlog: Course state holds no finite number where one is due; nothing written")
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".%s." % p.name, dir=p.parent)   # mode 0600, for the ideas' identities
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        Path(tmp).unlink(missing_ok=True)
    initialized().touch()   # after the state: a crash between the two is mended by the next save
    folder = os.open(p.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


@contextlib.contextmanager
def locked():
    p = state_path().with_suffix(".lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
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


def git(repo, *args, data=None, env=None, optional=False):  # cq: git-wrapper a fixed Refused, never git's stderr; a timeout counts as refused
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], input=data, env=env, text=True,
                           capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        # A stalled push or fetch is a failed one: its caller's rewind must still run.
        r = subprocess.CompletedProcess(args, 124, "", "")
    if r.returncode and not optional:
        raise Refused("helm backlog: Course git operation refused; no build started")
    return None if r.returncode else r.stdout.strip()


def unchecked(repo, branch):
    if "branch refs/heads/" + branch in git(repo, "worktree", "list", "--porcelain").splitlines():
        raise Refused("helm backlog: the Course branch has a worktree; release it before publishing")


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


def snapshot(keel, repo, ref):
    text = git(repo, "show", ref + ":" + DOC, optional=True)
    return {it["id"]: it for it in keel.parse(text or "")[1]}


def yolo(keel, answer):
    answer = (answer or "").strip()
    return answer.startswith("Taken unattended") or bool(keel.YOLO_ANSWER_RE.match(answer))


def fixed_item(action, answer, offered=None):
    """A D-item as render writes it for `action`, holding `answer`: what a box read by title alone
    (a doc that does not parse) is judged against, so `word` reads it as it reads a parsed one."""
    return {"answer": answer, "options": list(zip("ABCDE", offered or OPTIONS[action])),
            "recommended": "B" if action in ("approve", "release") else "A"}


def word(keel, it, action, offered=None):
    answer = (it.get("answer") or "").strip()
    if not answer or yolo(keel, answer):
        return None
    offered = tuple(offered or OPTIONS[action])
    if answer.lower() in ("hold", "kill") and answer.lower() in offered:
        return answer.lower()  # an explicit narrowing word needs no option-letter interpretation
    opts = dict(it.get("options") or [])
    if opts != dict(zip("ABCDE", offered)):
        return None
    if answer.lower() in offered:
        return answer.lower()
    # A letter keeps the meaning this pass offered, never a rewritten option's meaning.
    # the owner's judged `B - <words>` too, passed only when set: a keel older than the keyword still reads the rest
    kind, pick = keel.pick_of(answer, it["options"], **({"judged": it["judged"]} if it.get("judged") else {}))
    if kind == "recommended":
        pick = keel.rec_letter(it)
    return dict(zip("ABCDE", offered)).get(pick)


def salvage(keel, repo, sha, state, before, at, gap=None):
    """Hold and kill from a commit whose doc does not parse, each box read by the title above it
    (keel's gap_answers: a title two items share reads as no answer). Only narrowing words: they
    need no owner commit, and a letter means the fixed option render writes for that action."""
    text = git(repo, "show", sha + ":" + DOC, optional=True) or ""
    by_lease = {key: row for key, row in state["numbers"].items()}
    for title, answer in keel.gap_answers(text).items():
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
        offered = row.get("options")
        w = word(keel, fixed_item(row["action"], answer, offered), row["action"], offered)
        if w is None and row["action"] == "sail":
            w = "hold"  # a sail stands only while its box is empty, as read_answers holds it
        if w in ("hold", "kill"):
            state["words"][m.group(2)] = {"word": w, "at": at, "sha": sha}


def gap_boxes(keel, repo, sha, before, gap, gap_shared, at):
    """Record who wrote each box of an unparseable commit `sha`, and when (`at`): a box whose words
    equal its last version (the doc before the gap, or an earlier gap commit) keeps that version's
    author and time."""
    text = git(repo, "show", sha + ":" + DOC, optional=True) or ""
    body = git(repo, "show", "-s", "--format=%B", sha)
    parents = len(git(repo, "show", "-s", "--format=%P", sha).split())
    lines = text.split("\n")
    fence = keel.fenced(lines)
    titles = [keel.split_title(m.group("rest"))[0] for k, m in
              ((k, None if fence[k] else keel.item_match(line)) for k, line in enumerate(lines)) if m]
    gap_shared.update(t for t in titles if titles.count(t) > 1)
    was = {it["title"]: " ".join((it.get("answer") or "").split()) for it in before.values()}
    for title, answer in keel.gap_answers(text).items():
        if title is None or title in gap_shared:
            continue
        if title in gap and gap[title][0] == answer:
            continue  # unchanged since an earlier gap commit: its author stands
        if title not in gap and answer == was.get(title, ""):
            continue  # unchanged since the last doc that parsed
        gap[title] = (answer, sha, body, parents, at)


def read_answers(keel, repo, branch, state, now):
    tip = git(repo, "rev-parse", "refs/heads/" + branch)
    cursor = state.get("cursor")
    if not cursor or git(repo, "merge-base", "--is-ancestor", cursor, tip, optional=True) is None:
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
    gap, gap_shared = {}, set()
    for sha in reversed(unparsed):
        gap_boxes(keel, repo, sha, before, gap, gap_shared, int(git(repo, "show", "-s", "--format=%ct", sha)))
    for sha in git(repo, "rev-list", "--reverse", "--first-parent", cursor + ".." + tip).splitlines():
        at = int(git(repo, "show", "-s", "--format=%ct", sha))
        try:
            after = snapshot(keel, repo, sha)
        except keel.Stop:
            gap_boxes(keel, repo, sha, before, gap, gap_shared, at)
            # One unparseable commit never stops the ledger: a later commit that fixes the doc is read.
            # Its narrowing words are taken now: the pass rewrites an unparseable tip whole, so a hold
            # typed in the same edit would otherwise never become a word (build review, 2026-11-27).
            salvage(keel, repo, sha, state, before, min(at, now), gap)
            state["cards"].append({"id": "commit " + sha[:12],
                                   "why": "Course doc unparseable in this commit; only hold and kill taken"})
            continue
        parents = git(repo, "show", "-s", "--format=%P", sha).split()
        body = git(repo, "show", "-s", "--format=%B", sha)
        confirmed = (keel.saved_items(body) or set()) if keel.saved_event(body) else set()
        for ident, it in after.items():
            old = before.get(ident, {})
            if not it.get("answer") or (ident not in confirmed and
                    (it.get("answer"), it["title"]) == (old.get("answer"), old.get("title"))):
                continue
            expected = by_id.get(ident)
            title = TITLE.fullmatch(it["title"])
            if not expected or not title or title.group(2) != expected[0] or title.group(1) != expected[1]["action"]:
                state["cards"].append({"id": ident, "why": "answer title key differs from the D-number lease; refused"})
                continue
            if ident not in confirmed and " ".join(it["answer"].split()) == " ".join((old.get("answer") or "").split()):
                continue  # a display-title edit never changes the answer's original author
            key, row = expected
            author, when = (sha, body, len(parents)), min(at, now)
            folded = " ".join(it["answer"].split())
            if ident not in confirmed and it["title"] in gap and gap[it["title"]][0] == folded:
                # Typed in an unparseable commit: its author, and its time for the lease and the word.
                author, when = gap[it["title"]][1:4], min(gap[it["title"]][4], now)
            elif ident not in confirmed and it["title"] in gap_shared:
                author = None  # written where its title was shared: no commit can be named its author
            if row["seen"] < when - LEASE:
                state["cards"].append({"id": ident, "why": "D-number lease had expired when written; refused"})
                continue
            w = word(keel, it, row["action"], row.get("options"))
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
            if w not in ("hold", "kill") and not keel.owners_commit(author[1], author[2]):
                state["cards"].append({"id": ident, "why": "sail, approve and raise require an owner commit; refused"})
                continue
            if w == "release":
                state["words"].pop(key, None)  # an owner's release lifts a hold; the item is judged afresh
                if row["action"] == "release" and key.startswith("note-"):
                    state["asked"].pop(key, None)  # a fresh seven-day answer window
                continue
            state["words"][key] = {"word": w, "at": when, "sha": author[0] if author else sha,
                                   **({"proposal": row["proposal"]} if row.get("proposal") else {})}
        before, gap, gap_shared = after, {}, set()
    state["cursor"] = tip
    state["cards"] = state["cards"][-40:]
    return tip


def stopped(taken):
    """What a hold or a kill shows as its reason."""
    if taken["word"] == "kill":
        return "killed: 90-day cooldown"
    return "held: unanswered for seven days" if taken.get("why") == "unanswered for seven days" else "held on the Course doc"


def weekly_asks(state, now):
    """The week's asks that spend the owner's allowance: a stamped idea's stands outside it."""
    urgent = set(state.get("urgent") or [])
    return sum(t > now - 7 * DAY for k, t in state["asked"].items() if k not in urgent)


def constrain(items, state, now):
    """Narrow raw candidates before rank spends sailing slots; eligibility is still available here."""
    for i in items:
        taken = state["words"].get(i["key"], {})
        if i.get("kind") == "idea":
            ideas.retire_word(i, state)
            taken = state["words"].get(i["key"], {})
            asked = state["asked"].get(i["key"])
            # a kill whose cooldown ended is asked again: that ask, never the one before the kill, times out too
            ended = taken["at"] + 90 * DAY if taken.get("word") == "kill" else None
            owed = not taken or ended is not None and asked is not None and asked >= ended
            if owed and asked is not None and now >= asked + 7 * DAY:
                taken = state["words"][i["key"]] = {"word": "hold", "at": now, "why": "unanswered for seven days"}
        w = taken.get("word")
        if w == "hold" or w == "kill" and now < taken["at"] + 90 * DAY:
            i.update(blocked=True, blocked_why=stopped(taken))
        elif w == "kill":
            i.update(decisions=max(1, i["decisions"]), word_why="kill cooldown ended; a new word is owed")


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
        if w == "hold" or w == "kill" and now < taken["at"] + 90 * DAY:
            if i["group"] != "at_sea":
                i.update(group="blocked", blocked=True, blocked_why=stopped(taken))
        elif w == "kill":
            if i["group"] != "at_sea" and not i.get("barred"):   # the starter could never start it: no word to ask
                i.update(group="word", word_why="kill cooldown ended; a new word is owed")
        elif w in ("approve", "sail", "raise"):
            i["approval"], i["approval_at"] = w, taken.get("at")
            if i["group"] not in ("at_sea", "blocked") and not i.get("blocked"):
                i["group"] = "sailing"
        elif i.get("kind") == "idea" and (w == "go" or str(w).startswith("way:")):
            if taken.get("proposal") == ideas.signature(i):
                i["approval"], i["approval_at"] = w, taken.get("at")
        elif row.get("action") == "sail" and i["group"] in ("sailing", "ready"):
            since = row.get("published")
            i["sail_after"] = since + grace if since is not None else None
            if since is not None and now >= since + grace:
                i["approval"] = "standing sail"
    doc["items"].sort(key=lambda i: (b.GROUPS.index(i["group"]), i.get("approval") != "raise", i.get("rank", 0)))
    for g in b.GROUPS:
        rows = [i for i in doc["items"] if i["group"] == g]
        for n, i in enumerate(rows, 1):
            i["rank"] = n
        if g == "word":
            b.mark_shown(rows, doc["limits"])
        doc["counts"][g] = doc["counts_real"][g] = len(rows)
    doc["budgets"]["attention"]["used_decisions"] = weekly_asks(state, now)
    url = b.course_url(state.get("url"))
    doc["course"].update(url=url, state="published" if url else "not published")
    return doc


def lease(i, action, state, now):
    """Keep the action, offered options and proposal binding together on every writer road."""
    key = i["key"]
    row = state["numbers"].get(key)
    opts = ideas.options(i) if action == "go" else None
    sig = ideas.signature(i) if action == "go" else None
    if row and action == "go" and (row.get("proposal") != sig or tuple(row.get("options") or ()) != opts):
        row = None  # another proposal gets another D-id; a delayed Save cannot approve it
    if row is None:
        row = state["numbers"][key] = {"id": "D%d" % state["next_id"], "seen": now, "action": action}
        state["next_id"] += 1
    if row["action"] != action:
        row.pop("published", None)
    for field in ("options", "proposal"):
        row.pop(field, None)
    row.update(seen=now, action=action)
    if action == "go":
        row.update(options=list(opts), proposal=sig)
    return row


def choose(doc, state, now, only=None):
    # Leases survive fourteen days after their last listing. Numbers grow monotonically,
    # so even a late Save cannot acquire a retired number's new meaning.
    state["numbers"] = {k: r for k, r in state["numbers"].items() if r["seen"] >= now - LEASE}
    for i in doc["items"]:
        if i.get("kind") == "idea":
            ideas.retire_word(i, state)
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
    held = {k for k, t in state["words"].items() if t.get("word") == "hold"}
    offered = sorted(doc["items"], key=lambda i: (-1 if i.get("kind") == "idea" and i.get("start") else
        {"sailing": 0, "word": 1, "ready": 2}.get(i["group"], 3 if i["key"] in held else 4)))
    for i in offered:
        release = i["key"] in held and i["group"] == "blocked"
        idea = i.get("kind") == "idea" and i["group"] != "at_sea"
        taken = state["words"].get(i["key"], {})
        if idea and taken.get("word") == "kill" and now < taken["at"] + 90 * DAY:
            continue
        urgent = idea and bool(i.get("start")) and not release
        settled = idea and not release and ideas.answered(i, state)  # a Go stands: listed, owing no question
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
        if action in ("approve", "go") and not settled and key not in week:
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
             "unanswered for seven days",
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
    may hold several renders' rows (narrow adds one), four to each.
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
        boxes = [(it["title"], (it.get("answer") or "").strip(), it) for it in keel.parse(text)[1]]
    else:
        boxes = [(t, a, None) for t, a in keel.gap_answers(text).items() if t]
    out, seen = [], set()
    for title, raw, it in boxes:
        m = TITLE.fullmatch(title or "")
        row = leased.get(m.group(2)) if m else None
        if not raw or not row or m.group(2) in seen or yolo(keel, raw):
            continue
        if word(keel, it or fixed_item(m.group(1), raw, row.get("options")), m.group(1), row.get("options")) is None:
            seen.add(m.group(2))
            out.append((row["id"], m.group(1), raw))
    return out


def render(doc, state, selected, previous="", keel=None, dropped=(), numbers=None):
    details = {i["key"]: ideas.lines(i) for i in doc["items"] if i.get("kind") == "idea"}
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
    previous = {i["id"]: i for i in keel.parse(previous)[1]} if previous and keel and parses(keel, previous) else {}
    lines = ["# Backlog", "", "Status: proposed — the rolling backlog; no build starts on this page.", "",
             *INTRO[:3], INTRO[3] % (doc["limits"]["decisions-week"], doc["limits"]["grace"]), ""]
    for i, action in selected:
        key = i["key"]
        row = state["numbers"][key]
        old = previous.get(row["id"], {})
        match = TITLE.fullmatch(old.get("title", ""))
        answer = (old.get("answer") or "") if match and match.groups() == (action, key) else ""
        taken = state["words"].get(key)
        if answer and (not keel or not taken or word(keel, old, action, row.get("options")) != taken.get("word")):
            answer = ""  # the refusal card keeps the receipt; the owner can now give a fresh Save
        lines += ["- **%s — %s: %s · %s**" % (row["id"], action, clean(i["title"]), key)]
        est = i.get("est") or {}
        if i.get("kind") == "idea":
            lines += ideas.lines(i) + [""]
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
                lines += ideas.lines(i)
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
    # A departed idea's rows stay known while its lease does: a late narrowing Save puts its block back.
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
    far = git(repo, "rev-parse", remote)
    if far == before or git(repo, "merge-base", "--is-ancestor", far, before, optional=True) is not None:
        # Origin behind the local tip: confirm it only when it moved on from the tip last confirmed,
        # never when it was rewound past it (a later replay on the rewound tip would read as moving
        # on); this pass's own push takes origin forward again (the landing's review, 2026-11-30).
        last = state.get("origin_tip")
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
    cursor, last = state.get("cursor"), state.get("origin_tip")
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
    """Push the Course branch; a push git gave up on (its timeout) may still have landed: origin's tip says."""
    if git(repo, "push", "origin", "refs/heads/%s:refs/heads/%s" % (branch, branch), optional=True) is not None:
        return True
    remote = git(repo, "ls-remote", "origin", "refs/heads/" + branch, optional=True) or ""
    return remote.split()[:1] == [sha]


def push_or_rewind(repo, branch, base, sha, state, leases=None):
    """Put one Course commit on origin before any page shows it (D1-A, 2026-11-23). A refused push
    (an owner's GitHub edit landed meanwhile, origin unreachable or stalled) moves the branch back
    to `base` and the cursor with it, so the next pass fast-forwards onto the edit and reads it; a
    local commit left past origin's tip would jam every later pass as diverged. `leases`: the
    number leases, asks and idea rows as they stood before this pass chose, put back so the live page's
    titles still match them (`next_id` stays advanced: a number is never given twice)."""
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


def prepare_save(keel, repo, branch, state, text, sv):
    """Validate each answer against its offered version; restore only retained narrowing items."""
    data = sv.get("data") or {}
    sha = data.get("sha")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha) or git(
            repo, "merge-base", "--is-ancestor", sha, "refs/heads/" + branch, optional=True) is None:
        raise Refused("helm backlog: Save's offered page version unreadable; refused")
    then = git(repo, "show", sha + ":" + DOC, optional=True) or ""
    lines, historical, _ = keel.parse(then)
    present = {it["id"]: it for it in keel.parse(text)[1]}
    by_id = {row["id"]: (key, row) for key, row in state["numbers"].items()
             if row["seen"] >= time.time() - LEASE}
    allowed, rejected = {}, []
    for it in historical:
        lease = by_id.get(it["id"])
        answer = (data.get("items") or {}).get(it["id"])
        title = TITLE.fullmatch(it["title"])
        if not isinstance(answer, str) or not answer.strip():
            continue
        old_action = title.group(1) if title else None
        current = present.get(it["id"])
        offered = word(keel, dict(it, answer=answer), old_action, lease[1].get("options") if lease else None) if old_action else None
        current_title = TITLE.fullmatch(current["title"]) if current else None
        same_lease = lease and title and title.group(2) == lease[0]
        stable = same_lease and current_title and current_title.groups() == (lease[1]["action"], lease[0]) and \
            old_action == lease[1]["action"] and it["options"] == current["options"] and \
            offered == word(keel, dict(current, answer=answer), lease[1]["action"], lease[1].get("options"))
        narrowing = same_lease and offered in ("hold", "kill") and (not current or
            current_title and current_title.groups() == (lease[1]["action"], lease[0]) and
            offered == word(keel, dict(current, answer=answer), lease[1]["action"], lease[1].get("options")))
        if not stable and not narrowing:
            rejected.append(it["id"])
            continue
        if not current and narrowing:
            # A removed item still needs its original action lease before restoration.
            if old_action != lease[1]["action"]:
                rejected.append(it["id"])
                continue
            text = above_feedback(keel, text, "## Retained narrowing Save", lines[it["start"]:it["end"]])
        allowed[it["id"]] = answer
    if rejected and not allowed:
        raise Refused("helm backlog: Save's offered action or options changed; widening refused")
    for ident in rejected:
        state["cards"].append({"id": ident, "why": "Save's offered action or options changed; refused"})
    return text, dict(sv, data=dict(data, items=allowed))


def pull(keel, key, repo, branch, state):
    if not callable(getattr(keel, "recover_save_progress", None)):
        raise Refused("helm backlog: keel cannot preserve individual Saves; Course rewrite held")
    with contextlib.redirect_stdout(io.StringIO()):
        keel.sheep_pull(key, write=True, plumb=True, separate_saves=True,
            save_prepare=lambda text, sv: prepare_save(keel, repo, branch, state, text, sv))
    # keel has taken the Saves off the pin: a refusal card lives nowhere else, so keep it now
    save(state)


def scrub_page(text, fence, keel, public_doc, state):
    """Public proposal metadata is already fenced. Preserve its generated protocol, and
    exact leased option rows; scrub every owner addition and other free-text line."""
    safe = {line for i in public_doc["items"] if i.get("kind") == "idea" for line in ideas.lines(i)}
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
    doc = b.build(args.repo, None, course_state=state, fence=fence, keep=getattr(args, "keep", None),
                  fetch_entries=bool(only) or getattr(args, "fetch_entries", False), bar=bar,
                  extra=pass_extra(args, state, now))
    if only and not set([only] if isinstance(only, str) else only) <= {i["key"] for i in doc["items"]}:
        raise Refused("helm backlog: scoped idea unread or absent; card pending")
    if doc["fenced"]["items"] is None:
        raise Refused("helm backlog: sources fenced; Course rewrite held")
    return doc, bar is not None and not args.repo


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
        exists = git(repo, "show", "refs/heads/%s:%s" % (branch, DOC), optional=True)
        if page_identity(keel, key, state, exists, now):
            save(state)
            if parses(keel, exists):
                # A failed pull holds the rewrite: an unread Save never loses its page version.
                pull(keel, key, repo, branch, state)
            else:
                # A hand edit left the tip unparseable, and keel cannot fold a Save onto it. This
                # pass rewrites the doc whole; the page keeps its Saves for the next pass's pull.
                state["cards"].append({"id": "branch tip", "why": "Course doc unparseable; Saves wait one pass"})
        tip = read_answers(keel, repo, branch, state, now)
        previous = git(repo, "show", tip + ":" + DOC, optional=True) or ""
        doc, cache = built(args, state, fence, only, bar, now)
        leases = json.loads(json.dumps({"numbers": state["numbers"], "asked": state["asked"],
                                        "urgent": state.get("urgent", []), "idea_details": state.get("idea_details", {})}))
        selected = choose(doc, state, now, only=only)
        dropped = [git(repo, "show", sha + ":" + DOC, optional=True) or "" for sha in state.get("dropped", [])]
        text = scrub_page(render(doc, state, selected, previous, keel, dropped, leases["numbers"]), fence, keel, doc, state)
        same = bool(previous) and text.rstrip("\n") == previous.rstrip("\n") and b.course_url(state.get("url")) \
            and not state.get("publication_pending") and not state.get("dropped")
        if same and state.get("deployed") == tip and state.get("origin_tip") == tip:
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
    where, line, _notes = helmlib._common().weekly_host("backlog")
    if where != "run":
        raise Refused("helm backlog: approve is the backlog host's word, where its starter reads it (%s); give it "
                      "there, or answer the Course page" % line)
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
            doc = b.build(getattr(args, "repo", None), None, course_state=state)
            item = next((i for i in doc["items"] if i["key"] == args.key), None)
            if not item or not re.fullmatch(r"[^\s*|`<>]+", args.key):
                raise Refused("helm backlog: item key is absent or fenced; no answer written")
            if item.get("kind") == "bug" and state["words"].get(args.key, {}).get("word") not in ("hold", "approve"):
                # an approved bug (S19) leaves the page for Sailing next: a hold or kill still reaches it here
                raise Refused("helm backlog: a bug is the desk's; remove its ops:takeable label to stop it")
            # Off the page, the lease's action may be stale (a release the owner already gave):
            # judge the item as it stands now, a release only while a hold is on it.
            action = ("release" if state["words"].get(args.key, {}).get("word") == "hold" else
                      "go" if item.get("kind") == "idea" else
                      {"sailing": "sail", "word": "approve", "ready": "raise"}.get(item["group"], "approve"))
            row = lease(item, action, state, time.time())
            known = state.get("idea_details", {})
            piece = render(doc, state, [(item, row["action"])])
            # Only this item's block joins the page: the others' rows there are still the last publish's, and its
            # own old rows may stand under Other items, so both renders' are known until the next publish.
            now_rows = state["idea_details"].get(args.key)
            state["idea_details"] = dict(known)
            if now_rows:
                state["idea_details"][args.key] = known.get(args.key, []) + now_rows
            lines, items, _ = keel.parse(piece)
            text = above_feedback(keel, text, "## Session word", lines[items[0]["start"]:items[0]["end"]])
            save(state)
        if args.action not in (row.get("options") or OPTIONS[row["action"]]):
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

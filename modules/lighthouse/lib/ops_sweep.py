"""ops_sweep: `ops sweep`, a marked job's logbook issue closed on its own fresh reading (issue-loop S30, R12;
docs/issue-loop-2026-11-21.md, the table under S33).

Each open `stall` issue of the logbook is judged on the subject lines its producers wrote (the core's subject_of, S29),
grouped by writer (notes_of, S34): it closes only when every writer's newest note is covered by its own reading. The title
and the prose are never read for an identity. What covers a note:

  queue          the fleet queue's row with that job_id reads `done`; or that row is gone and the branch's one pull request
                 merged, under the head rule
  step, landing  the branch's one pull request merged or closed unmerged, under the head rule
  breaker        that exact breaker reads `closed` in an uncached health read
  the head rule  the pull request's head contains the note's `tip` and the tip of every queue row on that repo and branch
                 that is not done

Everything else is kept: no subject, no tip, a standing ask, a repo off the registry, guarded or confidential, two pull
requests on one branch, an absent row alone. An issue whose reopen no settle marker names is a person's, and is never
closed again (nor is one helm reopened before S35, whose reopens carried none). Nor is one that reads open while its newest
listed event is a close: GitHub may list the reopen late.

A pass reads everything first, and a read that fails closes nothing at all (exit 3). It closes at most
`lighthouse/sweep-max` issues (50; 0 pauses it), each read once more before its two writes: a comment with the reading,
then the close, which carries no settle marker, so no writer takes it for a settled one. Each close is written to
sweep-owed.json first and stays there until finish() has read the issue again: a writer's `open` note that came in as it
closed reopens it, as settle would, whatever call was lost on the way, unless that writer has said `cleared` since. One that cannot be finished is a row of its own and
closes nothing new in that pass. An issue that mentions the owner is held, its late look too, as helm holds its own
closes, while the notify seam does not read or says quiet hours, and where it sets an hourly cap, which only helm's tick
counts. It runs in the desk's ingest job after `land`, at most once in SWEEP_EVERY, a failed pass included, and writes
only once `ops arm` armed the desk. `ops sweep --dry-run` prints the verdicts from anywhere and writes nothing;
`--limit` prints the cap. A verdict other than keep is a row in ops-sweep.jsonl.
"""

import fcntl
import hashlib
import json
import os
import re
import sys
import time
from types import SimpleNamespace
from typing import Any, Optional
from urllib.parse import quote

import ops_land

CAP_KEY = "lighthouse/sweep-max"
CAP_DEFAULT = 50
SWEEP_EVERY = 3600       # s between two passes: each reads the comments of every open stall issue that has any
PEER_TIMEOUT = 90        # s a queue or health read
QUEUE_KEY = "wharf-runs/queue-repo"
STORE = "fleet"          # the one store a producer names (S29)
KINDS = ("queue", "step", "landing", "breaker")
MARK = "<!-- ops-sweep: %s -->"


def read_cap(o: Any, key: str = CAP_KEY, default: int = CAP_DEFAULT) -> int:
    words, why = o.common.config_read(key)
    value = " ".join(words) if words else str(default)
    if why or not re.fullmatch(r"[0-9]{1,6}", value):
        raise o.Refused("%s does not read as a whole number" % key)
    return int(value)


class Reading:
    """One pass's fresh reads, each made once. A read that fails raises o.Refused, which ends the pass."""

    def __init__(self, o: Any, reg: dict) -> None:
        self.o, self.reg, self.memo = o, reg, {}

    def once(self, key: object, read: Any) -> Any:
        if key not in self.memo:
            self.memo[key] = read()
        return self.memo[key]

    def peer(self, name: str, args: list) -> dict:
        data, why = self.o.peer_json(name, args, timeout=PEER_TIMEOUT)
        if why or not isinstance(data, dict) or data.get("unreadable"):
            said = data.get("why") or data.get("unreadable") if isinstance(data, dict) else "no object"
            raise self.o.Refused(why or "%s is unreadable: %s" % (name, str(said)[:300]))
        return data

    def queue(self) -> list:
        def read() -> list:
            why = self.o.peer_out("dispatch-queue", ["home"], timeout=PEER_TIMEOUT)[1]
            if why == "dispatch-queue exited 1":   # no home, which lists as empty; or a writes-only host, which reads one
                words, why = self.o.common.config_read(QUEUE_KEY)
                why = why or (None if words and words[0].strip().lower() != "off" else "no queue home reads here")
            if why:
                raise self.o.Refused(why)
            rows = self.peer("dispatch", ["--queue", "--all", "--json"]).get("entries")
            if not isinstance(rows, list) or any(not isinstance(e, dict) for e in rows):
                raise self.o.Refused("the queue answered no entries")
            return rows
        return self.once("queue", read)

    def breakers(self) -> "list | None":
        """The fleet store's breakers, or None when health answered from its cache: no fresh reading."""
        def read() -> "list | None":
            stores = self.peer("dispatch-queue", ["health", "--json", "--store", STORE]).get("stores")
            snap = stores.get(STORE) if isinstance(stores, dict) else None
            rows = snap.get("breakers") if isinstance(snap, dict) else None
            if not isinstance(rows, list) or any(not isinstance(b, dict) for b in rows):
                raise self.o.Refused("health answered no breakers")
            return rows if snap.get("cached") is False else None
        return self.once("health", read)

    def slug(self, repo: object) -> "tuple[Optional[str], str]":
        """(owner/name, "") of a registry repo this desk may read, or (None, why)."""
        if not isinstance(repo, str) or not repo:
            return None, "its subject names no repo"
        place = self.o.place_of(repo, self.reg)
        if place != "ok":
            if place not in self.o.PLACE_GONE:
                raise self.o.Refused(place)
            return None, "its repo is off the registry, guarded or confidential"
        slug = self.reg["repos"][repo].get("github") if isinstance(self.reg["repos"][repo], dict) else None
        return (slug, "") if isinstance(slug, str) and slug.count("/") == 1 else (None, "its repo has no GitHub name")

    def answer(self, path: str, jq: Optional[str] = None) -> Any:
        """gh_json's answer, None where GitHub says it holds no such thing: an unknown commit or repo is no failed read."""
        def read() -> Any:
            try:
                return self.o.gh_json(path, jq=jq)
            except self.o.Refused as e:
                if e.status in (404, 422):
                    return None
                raise
        return self.once(path, read)

    def pull(self, slug: str, branch: str) -> "tuple[Optional[dict], str]":
        """(the branch's one pull request, ""), or (None, why). A fork's branch of that name is another branch."""
        rows = self.answer("repos/%s/pulls?state=all&per_page=100&head=%s" %
                           (slug, quote("%s:%s" % (slug.split("/")[0], branch), safe="")))
        if rows is None:
            return None, "its repo does not read on GitHub"
        if not isinstance(rows, list) or any(not isinstance(p, dict) for p in rows):
            raise self.o.Refused("the pull requests did not read")
        mine = [p for p in rows if (p.get("head") or {}).get("ref") == branch
                and str(((p["head"].get("repo") or {}).get("full_name")) or "").casefold() == slug.casefold()]
        if len(mine) != 1:
            return None, "no pull request on its branch: absence proves nothing" if not mine else "two pull requests on one branch"
        return mine[0], ""

    def covers(self, slug: str, base: object, head: object) -> bool:
        """Whether commit HEAD contains commit BASE: a branch name is reused, a commit is not."""
        if not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{40}", v) for v in (base, head)):
            return False
        if base == head:
            return True
        d = self.answer("repos/%s/compare/%s...%s" % (slug, base, head), jq="{status: .status}")
        if d is None:
            return False
        if not isinstance(d, dict) or d.get("status") not in ("ahead", "identical", "behind", "diverged"):
            raise self.o.Refused("a commit comparison did not read")
        return d["status"] in ("ahead", "identical")

    def rows_on(self, repo: str, branch: str) -> list:
        """The queue rows still owed on REPO's BRANCH. A row whose repo no registry entry names may be this one's."""
        out = []
        for e in self.queue():
            key = self.o.common.repo_key(e.get("repo"))
            if e.get("branch") == branch and e.get("state") != "done" and (key == repo or key not in self.reg["repos"]):
                out.append(e)
        return out

    def landed(self, d: dict, slug: str, unmerged: bool) -> "tuple[bool, str]":
        """Whether the branch's one pull request ended and holds the subject's commit and every owed row's."""
        repo, branch, tip = d["repo"], d.get("branch"), d.get("tip")
        if not branch or not tip:
            return False, "its subject names no %s" % ("branch" if not branch else "commit")
        pr, why = self.pull(slug, branch)
        if pr is None:
            return False, why
        said = "%s#%s" % (slug, pr.get("number"))
        if pr.get("state") != "closed" or not (pr.get("merged_at") or unmerged):
            return False, "%s is %s" % (said, "open" if pr.get("state") != "closed" else "closed unmerged")
        head = (pr.get("head") or {}).get("sha")
        if not self.covers(slug, tip, head):
            return False, "%s's head lacks the subject's commit" % said
        if not all(self.covers(slug, e.get("tip"), head) for e in self.rows_on(repo, branch)):
            return False, "%s's head lacks the commit of a job still in the queue" % said
        return True, "%s (`%s`) was %s and its head holds commit %s" % (
            said, branch, "merged" if pr.get("merged_at") else "closed unmerged", tip[:12])

    def queued(self, d: dict, slug: str) -> "tuple[bool, str]":
        if d.get("store") != STORE:
            return False, "its store is not the fleet's"
        job, rows = d.get("job_id"), self.queue()
        if job:
            mine = [e for e in rows if e.get("job_id") == job and str(e.get("qid") or "").startswith(STORE + ":")]
        else:   # an older writer's card: its row is gone only when nothing on its id or branch is owed
            mine = [e for e in rows if d.get("qid") and e.get("qid") == d["qid"] and e.get("state") != "done"]
            mine += self.rows_on(d["repo"], d["branch"]) if d.get("branch") else []
        if not mine:
            ok, why = self.landed(d, slug, unmerged=False)
            return ok, ("its row left the queue, and " if ok else "its row is not in the queue; ") + why
        if any(self.o.common.repo_key(e.get("repo")) != d["repo"] for e in mine):
            return False, "its row names another repo"
        if job and all(e.get("state") == "done" for e in mine):
            return True, "queue job %s reads done" % job
        return False, "its queue row reads %s" % next((e.get("state") for e in mine if e.get("state") != "done"), None)

    def breaker(self, d: dict) -> "tuple[bool, str]":
        if d.get("store") != STORE:
            return False, "its store is not the fleet's"
        rows = self.breakers()
        if rows is None:
            return False, "health answered from its cache: no fresh reading"
        mine = [b for b in rows if b.get("name") == d.get("breaker")]
        if not mine:
            return False, "health lists no such breaker: absence proves nothing"
        if all(b.get("state") == "closed" for b in mine):
            return True, "breaker `%s` reads closed" % d["breaker"]
        return False, "its breaker is not closed"

    def judge(self, d: dict) -> "tuple[bool, str]":
        """(covered, the reading or why it is kept) of one writer's newest subject."""
        if d.get("kind") not in KINDS:
            return False, "its subject is a standing ask" if d.get("kind") else "no subject line"
        if d["kind"] == "breaker":
            return self.breaker(d)
        slug, why = self.slug(d.get("repo"))
        if slug is None:
            return False, why
        return self.queued(d, slug) if d["kind"] == "queue" else self.landed(d, slug, unmerged=True)


def logbook(o: Any, reg: dict) -> "tuple[Optional[str], Any]":
    """(the logbook's owner/name, helm's ask), or (None, None): no key names one, or helm, whose key it is, is not here."""
    if not o.common.tool("ask"):
        return None, None
    ask, why = o.helm_ask()
    if why or ask is None:
        raise o.Refused(why or "helm's ask did not load")
    words, why = o.common.config_read(ask.LOGBOOK_KEY)
    if why:
        raise o.Refused(why)
    if not words:
        return None, None
    slug, why = ask.logbook()
    if why or not slug:
        raise o.Refused(why or "no logbook")
    host = o.common.host_name()
    for k, v in reg["repos"].items():
        if isinstance(v, dict) and str(v.get("github") or "").casefold() == slug.casefold() and o.repo_fenced(k, reg, host):
            raise o.Refused("the logbook is fenced here")
    return slug, ask


def trusted(comments: list, logins: set) -> list:
    return [c for c in comments if str((c.get("user") or {}).get("login") or "").lower() in logins]


def verdict(o: Any, r: Reading, slug: str, issue: dict, logins: set) -> dict:
    """ISSUE's row: `close` with the reading, or `keep` with why."""
    n, row = issue["number"], {"number": issue["number"], "event": "keep", "commented": False}
    base = "repos/%s/issues/%d" % (slug, n)
    count = issue.get("comments")
    comments = o.gh_lines(base + "/comments?per_page=100") if count else []
    if type(count) is not int or len(comments) < count:
        return dict(row, reading="its comments did not all read")
    notes = o.common.notes_of(issue, comments, logins)
    if not notes:
        return dict(row, reading="no subject line of a trusted writer")
    said = []
    for writer in sorted(notes):
        ok, why = r.judge(notes[writer]["subject"])
        if not ok:
            return dict(row, reading=why if len(notes) == 1 else   # the kind alone: the rest names a branch
                        "%s: %s" % (writer.split("|")[0] or "the unnamed writer", why))
        said += [why] if why not in said else []
    events = o.common.state_events(o.gh_lines(base + "/events?per_page=100"), comments, logins)
    if events and events[-1]["event"] == "closed":   # listed open: whose reopen it was is not known yet
        return dict(row, reading="open, and its newest listed event is a close: its reopen is not listed yet")
    if any(e["event"] == "reopened" and not e["settled"] for e in events):
        return dict(row, reading="reopened, and no settle marker names it: a person's, never closed again")
    reading = "; ".join(said)
    mark = MARK % hashlib.sha256(reading.encode("utf-8")).hexdigest()[:16]
    back = max([str(e["at"]) for e in events if e["event"] == "reopened"], default="")   # said before that: said again
    return dict(row, event="close", reading=reading, mark=mark, seen=issue.get("updated_at"),
                last=max([c["id"] for c in comments], default=0), newest=max([e["id"] for e in events], default=0),
                commented=any(mark in str(c.get("body") or "") and str(c.get("created_at") or "") > back
                              for c in trusted(comments, logins)))


def plan(o: Any) -> "tuple[Any, list]":
    """(the pass: slug, cap, me, logins and helm's ask; every open stall issue's row, oldest first), (None, []) with no
    logbook, or o.Refused: every read is made here, before a write."""
    reg, torn = o.common.read_registry()
    if torn:
        raise o.Refused("the registry does not read")
    reg = dict(reg or {})
    reg["repos"] = reg["repos"] if isinstance(reg.get("repos"), dict) else {}
    slug, ask = logbook(o, reg)
    if slug is None:
        return None, []
    logins, why = o.common.note_logins()
    if why:
        raise o.Refused(why)
    user = o.gh_json("user")   # the login the changes go out as, which finish() knows its own by: never the registry's word
    me = o.common._login(user.get("login")) if isinstance(user, dict) else ""
    if me not in logins:
        raise o.Refused("gh is signed in as no login whose notes count here")
    ctx = SimpleNamespace(slug=slug, cap=read_cap(o), me=me, logins=logins, ask=ask)
    issues = {i["number"]: i for i in o.gh_lines("repos/%s/issues?state=open&labels=stall&per_page=100" % slug)
              if type(i.get("number")) is int and i.get("state") == "open" and "pull_request" not in i}
    r, rows, owner = Reading(o, reg), [], o.common.owner_login()   # a card of before S22 leads its body with the owner's
    for n in sorted(issues):
        try:
            row = verdict(o, r, slug, issues[n], logins)
        except o.Refused as e:
            raise o.Refused("#%d: %s" % (n, e))
        labels = [x.get("name") if isinstance(x, dict) else x for x in issues[n].get("labels") or []]
        named = owner and re.search(r"(?<![\w@/-])@%s(?![\w-])" % re.escape(owner), str(issues[n].get("body") or ""), re.I)
        rows.append(dict(row, mentions=row["event"] == "close" and
                         bool(named or ask.class_mentions(issues[n].get("title"), labels))))
    return ctx, rows


def phone_hold(ask: Any) -> Optional[str]:
    """Why a comment or close on an issue that mentions the owner waits, or None: helm's notify seam, read as its tick does."""
    try:
        snap = ask.surfaces.snapshot()
        if ask.surfaces.notify_unreadable(text=snap):
            return "the notify seam does not read"
        quiet, cap = ask.surfaces.quiet(text=snap), ask.surfaces.cap(text=snap)
        if quiet.get("bad"):
            return "notify.quiet does not read"
        if ask.surfaces.in_quiet(time.time(), "stall", q=quiet):
            return "quiet hours"
        if cap == 0:
            return "notify.cap does not read"
        return None if cap is None else "notify.cap counts helm's own closes only"
    except Exception as e:   # cq: broad-except a seam that will not read holds, as in helm's tick
        return "the notify seam did not read (%s)" % type(e).__name__


class Owed:
    """sweep-owed.json: {issue number: {"slug", "last": the newest comment read, "event": the newest event accounted for,
    "asked": when the close was, an epoch, "sure": it was answered, "back": a reopen was asked, "mentions": the issue
    mentions the owner}}, each close not yet known to have met no note."""

    def __init__(self, o: Any) -> None:
        self.path = o.common.LOG_DIR / "sweep-owed.json"
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            d = {}
        except (OSError, ValueError) as e:
            raise o.Refused("%s does not read (%s)" % (self.path, type(e).__name__))
        self.rows = d if isinstance(d, dict) else {}

    def put(self, n: int, entry: Optional[dict]) -> None:
        """ENTRY for issue N, or none any more; on disk before the call returns."""
        self.rows.pop(str(n), None)
        if entry:
            self.rows[str(n)] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.rows, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)


def finish(o: Any, ctx: Any, owed: Owed, n: int) -> bool:
    """Whether the sweep's close of issue N was taken back. Read after it: a writer whose newest note is newer than the
    plan's read and says `open` has no reading, so the issue opens again under a settle marker, and a later pass judges the
    note. One that says `cleared` (S35: a writer told that someone else closed its issue leaves it so) opens nothing. Any state change that
    is not the sweep's own ends it: that one stands. A close that got no answer may never have been made, so its event is
    the sweep's only near the time it was asked, and one a settle marker names is a writer's. What GitHub does not list
    yet, or a call that fails, stays owed."""
    e, path = dict(owed.rows[str(n)]), "repos/%s/issues/%d" % (ctx.slug, n)
    try:
        issue = o.gh_json(path)
    except o.Refused as x:
        if x.status not in (404, 410):
            raise
        issue = None
    comments = o.gh_lines(path + "/comments?per_page=100") if issue else []
    if issue and len(comments) < int(issue.get("comments") or 0):
        raise o.Refused("the comments of #%d did not all read" % n)
    notes = o.common.notes_of(issue, comments, ctx.logins) if issue else {}
    live = any(x["id"] > e["last"] and x["state"] == "open" for x in notes.values())
    if not issue or not live and not e["back"]:   # a reopen already asked still owes its marker, whatever was said since
        owed.put(n, None)
        return False

    def since() -> list:
        events = o.common.state_events(o.gh_lines(path + "/events?per_page=100"), comments, ctx.logins)
        return [x for x in events if x["id"] > e["event"]]

    def ours(x: dict, kind: str) -> bool:
        mine = x["event"] == kind and x["by"] == ctx.me and not x["settled"]
        return mine and (e["sure"] or o.common._near(x["at"], e["asked"]))

    def reopen() -> None:
        e.update(back=True, sure=False, asked=int(time.time()))
        owed.put(n, e)
        o.gh_write("PATCH", path, {"state": "open"})
        e.update(sure=True)
        owed.put(n, e)

    new = since()
    if not e["back"]:
        if not new and (e["sure"] or issue["state"] == "closed"):
            return False   # the close is not listed yet, whatever state a stale read shows: owed
        if len(new) != 1 or not ours(new[0], "closed"):
            owed.put(n, None)   # it never took, or someone changed the state since: theirs stands
            return False
        e.update(event=new[0]["id"])
        reopen()
        new = since()
    elif issue["state"] == "closed" and not new and not e["sure"]:
        if not live:
            owed.put(n, None)
            return False
        reopen()   # an earlier pass's, which never took
        new = since()
    if new and ours(new[0], "reopened"):   # one a marker names already is settled: a lost reply never posts it twice
        o.gh_write("POST", path + "/comments", {"body": "Reopened: a note came in as the sweep closed it.\n\n%s" %
                                                (o.common._SETTLE_MARK % ("open", new[0]["id"]))})
    if new:
        owed.put(n, None)   # with none, the reopen is not listed yet: its marker stays owed
    return True


def close(o: Any, ctx: Any, owed: Owed, row: dict) -> None:
    """Close ROW's issue: read once more, the comment, the close, finish(). A change since the plan's read keeps it."""
    n, path = row["number"], "repos/%s/issues/%d" % (ctx.slug, row["number"])
    now = o.gh_json(path)
    if not isinstance(now, dict) or now.get("state") != "open" or not row["seen"] or now.get("updated_at") != row["seen"]:
        row["event"] = "changed"
        return
    if not row["commented"]:   # helm's own form, which issue_classes reads as a recovery and plumb's day_fixed as a closer's
        o.gh_write("POST", path + "/comments", {"body": "Cleared on %s: %s, read fresh by the desk's sweep.\n\n%s" %
                                                (o.common.host_name(), o.common.unmark_subject(row["reading"]), row["mark"])})
    entry = {"slug": ctx.slug, "last": row["last"], "event": row["newest"], "asked": int(time.time()), "sure": False,
             "back": False, "mentions": row["mentions"]}
    owed.put(n, entry)
    o.gh_write("PATCH", path, {"state": "closed", "state_reason": "completed"})
    row["event"] = "closed"
    owed.put(n, dict(entry, sure=True))
    if finish(o, ctx, owed, n):
        row["event"] = "owed" if str(n) in owed.rows else "reopened"


def failed(o: Any, x: Exception) -> str:
    return str(x) if isinstance(x, (o.Refused, OSError)) else type(x).__name__


def finish_owed(o: Any, ctx: Any, owed: Owed, held: Optional[str]) -> "tuple[list, int]":
    """(a row for each close an earlier pass left owed, 3 when one did not read), before this pass closes anything: what
    one entry did is logged whatever the next one meets. One that mentions the owner waits while HELD says why."""
    out, code = [], 0
    for n in sorted(int(k) for k in owed.rows):
        entry, row = owed.rows[str(n)], {"number": n, "reading": "an earlier pass's close"}
        if entry.get("slug") != ctx.slug:   # another logbook's: not this one's to touch
            owed.put(n, None)
            continue
        out.append(row)
        if held and entry.get("mentions"):
            row.update(event="held", why=held)
            continue
        try:
            back = finish(o, ctx, owed, n)
            row["event"] = "owed" if str(n) in owed.rows else "reopened" if back else "finished"
        except Exception as x:   # cq: broad-except one entry's failed read or malformed answer never hides what another did
            row.update(event="unread", why=failed(o, x))
            code = 3
    return out, code


def sweep(o: Any, dry: bool = False) -> "tuple[list, str, int]":
    """(rows, summary, exit code) of one pass; code 3 when a read or a write failed."""
    try:
        ctx, rows = plan(o)
        if ctx is None:
            return [], "off: no logbook configured", 0
        armed, why = o.armed()
        write = armed and not dry
        owed = Owed(o) if write else None
        mentions = [r["mentions"] for r in rows] + [e.get("mentions") for e in (owed.rows.values() if owed else ())]
        held = phone_hold(ctx.ask) if any(mentions) else None
        done, code = finish_owed(o, ctx, owed, held) if owed else ([], 0)
    except Exception as e:   # cq: broad-except any read or malformed answer that fails closes nothing, and says so
        return [], "unread: %s; nothing closed" % failed(o, e), 3
    spent = 0
    for row in [r for r in rows if r["event"] == "close"]:
        if held and row["mentions"]:
            row.update(event="held", why=held)
            continue
        if code or spent >= ctx.cap:   # one refused call is no reason to try the next
            row["event"] = "skipped" if code else "cap"
            continue
        spent += 1
        if not write:
            row["event"] = "would"
            continue
        try:
            close(o, ctx, owed, row)
        except Exception as e:   # cq: broad-except a refused call or a malformed answer is this row's; the pass is still logged
            left = owed.rows.get(str(row["number"])) or {}
            row.update(event="unread" if row["event"] != "closed" else "reopened" if left.get("back") and left.get("sure")
                       else "closed", why=failed(o, e))
            code = 3
    rows += done
    if not dry:
        at = int(time.time())
        ops_land.write_rows(o.common.LOG_DIR / "ops-sweep.jsonl",
                            [dict(ts=at, **{k: row[k] for k in ("number", "event", "reading", "why") if k in row})
                             for row in rows if row["event"] != "keep"])
    said = ["%d %s" % (k, w) for w in ("closed", "would", "cap", "held", "changed", "unread", "skipped", "reopened", "finished", "owed", "keep")
            for k in [sum(r["event"] == w for r in rows)] if k or w == "closed"]
    return rows, "%d open: %s%s" % (len(rows) - len(done), ", ".join(said), "" if armed or dry else "; %s" % why), code


def say(rows: list, summary: str, code: int, kept: bool) -> int:
    for row in rows:
        if kept or row["event"] != "keep":
            print("ops sweep: #%d %s: %s%s" % (row["number"], row["event"], row["reading"], " (%s)" % row["why"] if "why" in row else ""))
    print("ops sweep: %s" % summary, file=sys.stderr if code else sys.stdout)
    return code


def hourly(o: Any, name: str, every: int, act: Any, now: Optional[float] = None) -> int:
    """ACT's exit code: an ingest job's pass of `ops NAME`, under its own lock, whose text is when the last pass began, at
    most once in EVERY s: a failed one waits its time too, as it spends the same reads."""
    now = time.time() if now is None else now
    path = o.common.LOG_DIR / ("%s.lock" % name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("ops %s: another pass holds %s; this one skipped" % (name, path))
            return 0
        lock.seek(0)
        last = lock.read().strip()
        if re.fullmatch(r"[0-9]{1,12}", last) and 0 <= now - int(last) < every:
            return 0
        lock.truncate(0)
        lock.write("%d\n" % now)
        lock.flush()
        return act()


def run(o: Any, now: Optional[float] = None) -> int:
    return hourly(o, "sweep", SWEEP_EVERY, lambda: say(*sweep(o), kept=False), now)


def cmd(o: Any, a: Any) -> int:
    if a.limit:
        try:
            print(read_cap(o))
        except o.Refused as e:
            print("ops sweep: %s" % e, file=sys.stderr)
            return 2
        return 0
    if a.dry_run:
        return say(*sweep(o, dry=True), kept=True)
    off = o.stands_off("sweep")
    return run(o) if off is None else off


def add_parser(sub: Any) -> None:
    p = sub.add_parser("sweep")
    p.add_argument("--dry-run", action="store_true", help="print every verdict and write nothing; runs anywhere")
    p.add_argument("--limit", action="store_true", help="print lighthouse/sweep-max and read nothing else")

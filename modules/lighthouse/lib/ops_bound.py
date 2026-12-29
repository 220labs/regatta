"""ops_bound: `ops bound`, the bound on the bugs the fixer may take (backlog-flow S3; docs/backlog-flow-2026-12-18.md,
"The bound").

Each logbook bug belongs to the repo its head's `Repo:` names, and is in one state (`state_of`, R17):

  live     class A in the desk's unattended class: size xs or s, Auto and Reversible yes, importance 3 or less, no held
           class, cost xs or s
  held     any other class A, one labelled `held` or `ops:failed`, and any bug the ladder read at importance 4 or 5
  latent   class B, and a live bug the valve moved (label `latent`)
  (none)   no class in its head: counted, and touched by a prune alone. A bug whose repo the desk may not touch (place_of), or
           that carries an alarm's label, is neither counted nor named

One pass, a repo at a time:
  fixed    a bug closed as completed is fixed (R18) once a pull request merged to the repo's main branch after the filing
           names its key, or is linked in its closing comment, and does not say it left the bug (`Left:`). GitHub's search
           reads no branch name, so the state keeps those of the repo's merges, from the first pass's window on; until
           that list is whole a close with no other proof is unread. The state keeps the proof, and only that is
           counted; the label `fixed` shows it
  bound    the live-class bugs fixed in lighthouse/bug-bound-days, at least lighthouse/bug-bound-floor (R8)
  valve    over the bound, the live bugs seen longest ago get `latent` and a comment saying why. One a fix has
           (ops:takeable, ops:auto, or followed by `ops land`) counts and is not moved, nor is one whose importance is
           unread, or a held class of it: it may be a 4 or a 5
  expiry   a latent bug unseen lighthouse/bug-latent-days (R9), or a held one of importance 1 to 3 unseen
           lighthouse/bug-held-days (R19; `off`: never), is labelled `expired` and closed as not planned, then told its
           age, its sightings and the commits on its file: the close first, so no open bug says it was closed. One whose
           text changed since its verdict waits for a new one: a latent bug of the live class loses `latent`, so the
           ladder reads it again
  prune    a `recurring` bug whose key S13's table shows quiet for seven days (lib/ops_prune.py), none of it before the
           arming, is labelled `pruned` and closed as not planned, by the same close. It needs no `Repo:`. The state keeps
           the dates it was judged on. Any other bug a commit of main shows to be over is closed so too, once a model read
           the two together: the commit that removed a file its `Where:` names (ops-prune S5)
  labels   an open bug lacking its state's label gets it; one open again loses `expired`, `pruned` and `fixed`, and one closed again
           other than as completed loses `fixed`

A clock starts at the latest of the filing, the arming, the valve's move, the last `Seen again` comment, a reopening and
the marker comment of a fix run that carries the bug as a rider (helm's `helm-riders`, on the lead).
The pass reads sightings from the logbook's comments since its cursor; an expiry reads the bug's own comments and events
again before it writes. A bug changed since the pass's list is left for the next pass, and a `Seen again` or a fix run's
marker that landed as the desk closed its bug reopens it on the next one.

A read that fails changes nothing (R10): the lists, the comments, a limit or a state file unread end the pass, and a repo with a
completed close nobody has asked about yet has nothing moved, expired, reopened, told or relabelled. A confidential scope's
logbook is never read, and a guard list or a required registry that does not read stops the pass before any read. A bug `ops
judge` still owes a verdict is neither moved nor closed.

The pass runs in the desk's ingest job, once in BOUND_EVERY, and writes to GitHub only while both `ops arm` and `ops bound
--arm` stand, asked again before each act; until then its rows say `would`. Rows go to ops-bound.jsonl; the counts, a row a repo, to the verdict log,
where the digest reads them (`line` prints one). `ops bound` prints the counts and the moves on the ops host and writes
nothing. `--reopen DATE` undoes the desk's expiries and prunes since DATE, the owner's word as the arming is.
"""

import errno
import fcntl
import fnmatch
import glob
import json
import math
import os
import re
import sys
import time
from types import SimpleNamespace
from typing import Any, Iterator, Optional
from urllib.parse import quote

import ops_judge
import ops_land
import ops_prune
import ops_sweep

LATENT, HELD, EXPIRED, FIXED, PRUNED = "latent", "held", "expired", "fixed", "pruned"
RECURRING = "recurring"
PRUNE_HEAD = "Closed as not planned: pruned on proof ("   # plumb's day_fixed.AFTER_CLOSE; S2 and S5 keep this prefix
FAILED = "ops:failed"     # bin/ops' FAILED, the desk's one attempt that failed
# name: (config key, default, least value, may be `off`)
LIMITS = {"bound-days": ("lighthouse/bug-bound-days", 14, 1, False),
          "latent-days": ("lighthouse/bug-latent-days", 14, 1, False),
          "bound-floor": ("lighthouse/bug-bound-floor", 40, 0, False),
          "held-days": ("lighthouse/bug-held-days", 28, 1, True)}
BOUND_EVERY = 3600        # s between two passes
BOUND_DEADLINE = 240      # s after which a pass starts no further write: the ingest job's other passes follow it
ACTS_MAX = 60             # bugs one pass writes to
FAILS_MAX = 3             # failed writes that end a pass's writing
RETRY = 86400             # s a bug whose write failed is left alone, and a close with no proof yet is not asked again
SEARCH_MAX = 14           # completed closes one pass asks about, two searches each
SEARCHES_MAX = 28         # pages of searches one pass reads: GitHub allows 30 a minute
SEARCH_PAGE = 100         # pull requests a page
SEARCH_PAGES = 10         # pages GitHub gives of one search
COMMENT_PAGES = 40        # pages of the logbook's comments one pass reads; past them the next pass goes on
COMMENT_LAP = 3600        # s the comments' cursor stays behind the newest one read
MERGE_LATE = 86400        # s after a close its fix may still merge
CLOSE_NEAR = 900          # s around a close: its closing comment, and the desk's own close by its time
KEEP = 90 * 86400         # s a closed bug's clock is kept: one missing from one list keeps its sightings
SEEN_HEAD = "Seen again: "   # wharf's todo-md, seen_text
SEEN_RE = re.compile(r"^Seen: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)[ \t]*$", re.M)
MARK = "<!-- ops-bound: %s %s -->"   # `moved`, `expired` or `pruned`, and when
MARK_RE = ops_land.BOUND_MARK
BUSY = "a land pass is running"
S13_BUSY = "an intake or a recurrence pass is running"
MAPS = ("seen", "posted", "moved", "back", "expired", "pruned", "failed", "recur_seen", "rides")   # {issue number: epoch}


def state_file(o: Any) -> Any:
    return o.common.LOG_DIR / "ops-bound.json"


def log_file(o: Any) -> Any:
    return o.common.LOG_DIR / "ops-bound.jsonl"


def arm_file(o: Any) -> Any:
    return o.common.CONFIG / "lighthouse" / "ops-bound.json"


def read_limit(o: Any, name: str) -> Optional[int]:
    """The limit's whole number, None for `off` where it may be off; Refused when it does not read."""
    key, default, least, may_off = LIMITS[name]
    words, why = o.common.config_read(key)
    value = " ".join(words) if words else str(default)
    if not why and may_off and value == "off":
        return None
    if why or not re.fullmatch(r"[0-9]{1,4}", value) or int(value) < least:
        raise o.Refused("%s does not read as a whole number of at least %d%s" % (key, least, " or `off`" if may_off else ""))
    return int(value)


def armed(o: Any) -> "tuple[Optional[int], Optional[str]]":
    """(when `ops bound --arm` armed the bound, None), else (None, why): a file that does not read is unarmed."""
    p = arm_file(o)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "the bound is not armed (`ops bound --arm` on the ops host, the owner's word)"
    except (OSError, ValueError) as e:
        return None, "the bound is not armed (%s does not read: %s)" % (p, type(e).__name__)
    at = o.epoch(d.get("at")) if isinstance(d, dict) and d.get("armed") is True else None
    return (at, None) if at else (None, "the bound is not armed (%s says so)" % p)


def labels_of(issue: dict) -> list:
    return [str(x.get("name") if isinstance(x, dict) else x) for x in issue.get("labels") or []]


def is_latent(kind: str, labels: Optional[list]) -> bool:
    """True for a bug labelled `latent` (R3, R9): no fix's lead, so the intake and the lays skip it."""
    return kind == "bug" and LATENT in {x.lower() for x in labels_of({"labels": labels})}


def is_held(kind: str, labels: Optional[list]) -> bool:
    """True for a bug labelled `held`."""
    return kind == "bug" and HELD in {x.lower() for x in labels_of({"labels": labels})}


def open_card(o: Any, i: dict, kind: str, label: Optional[str], author: Optional[str]) -> dict:
    """What the intake's state keeps of open issue I: no title and no body."""
    card = {"number": i.get("number"), "kind": kind, "label": label, "created": o.epoch(i.get("created_at")),
            "author": author, "body_sha": o.body_sha(i.get("body")), "url": i.get("html_url")}
    low = {x.lower() for x in labels_of(i)} if kind == "bug" else set()
    return dict(card, **{x: True for x in (LATENT, HELD) if x in low})


def aside_keys(st: dict) -> set:
    """The `<repo>#<n>` of each open bug the intake's state ST holds as latent or held: no verdict of it is kept as done,
    so it is judged anew once the label goes."""
    return {"%s#%s" % (repo, n) for repo, rst in (st.get("repos") or {}).items()
            for n, card in ((rst or {}).get("open") or {}).items() if card.get(LATENT) or card.get(HELD)}


def verdicts(o: Any, logkey: str) -> dict:
    """{issue number: the last verdict row} of the logbook's bugs. An error or alarm row stands as the last too: its
    importance is unread, so nothing expires on an older one."""
    return {r["number"]: r for r in o.read_verdicts(0)
            if r.get("repo") == logkey and isinstance(r.get("number"), int) and "rung" in r}


def held_unread(v: Optional[dict]) -> list:
    """The held classes verdict V could not read (bin/ops' held_classes says `<class> unread`)."""
    return [x for x in (v or {}).get("held") or [] if " unread" in str(x)]


def importance(v: Optional[dict]) -> Optional[int]:
    got = ((v or {}).get("labels") or {}).get("importance")
    return int(got) if got in ("1", "2", "3", "4", "5") else None


def state_of(head: dict, low: set, v: Optional[dict]) -> Optional[str]:
    """A bug's state from its head's fields, its labels (lowercased) and the desk's last verdict; None with no class. A
    `held` label is a person's word or an earlier verdict's, and wins. (wharf's todo_gate, target_own_state, puts a bug
    seen again back in its own state by the same rules, less the verdict.)"""
    cls = (head.get("Class") or "").split(" ")[0].strip(".,;:").upper()
    if cls not in ("A", "B"):
        return None
    if low & {HELD, FAILED} or (importance(v) or 0) >= 4:
        return HELD
    if cls == "B":
        return LATENT
    small = [(head.get(k) or "").split(" ")[0].strip(".,;:").lower() for k in ("Size", "Auto", "Reversible")]
    if "imported" in low or small[0] not in ("xs", "s") or small[1:] != ["yes", "yes"] \
            or len((v or {}).get("held") or []) > len(held_unread(v)) or ((v or {}).get("labels") or {}).get("cost") in ("m", "l"):
        return HELD
    return LATENT if LATENT in low else "live"


def key_of(issue: dict, head: dict) -> Optional[str]:
    m = re.search(r" \[([\w-]{1,24})\]$", str(issue.get("title") or ""))
    return head.get("Key") or (m.group(1) if m else None)


def raw_repo(body: Any) -> Optional[str]:
    """The first non-blank block's `Repo:` value (case-insensitive, tolerant of spacing), even when head_fields fails."""
    seen = False
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        if not line.strip():
            if seen:
                return None
            continue
        seen = True
        m = re.match(r"(?i)^\s*Repo\s*:(.*)$", line)
        if m:
            return m.group(1).strip()
    return None


def prune_comment(o: Any, detail: str, at: int) -> str:
    """Prune close comment with the fixed opening words (PRUNE_HEAD) and desk marker."""
    return "%s%s\n\n%s" % (PRUNE_HEAD, detail, MARK % (PRUNED, o.iso(at)))


def bug(o: Any, issue: dict, verdict: Optional[dict], judged: Any = None) -> SimpleNamespace:
    """What the pass keeps of one issue: no title and no body. JUDGED, classify's own [body_sha, label] of it, says which
    text a verdict of before `body_sha` read; with neither, no edit is known of."""
    head, names = ops_land.head_fields(issue.get("body")) or {}, labels_of(issue)
    low, rrepo = {x.lower() for x in names}, head.get("Repo") if head else raw_repo(issue.get("body"))
    # a judging that failed in part names no held class, whatever importance it did read
    sha = (verdict or {}).get("body_sha") or (judged[0] if isinstance(judged, list) and judged else None)
    unread = held_unread(verdict) or (verdict or {}).get("rung") is None or (verdict or {}).get("error")
    return SimpleNamespace(
        n=issue["number"], repo=head.get("Repo"), raw_repo=rrepo, low=low, state=state_of(head, low, verdict),
        importance=None if unread else importance(verdict),
        takeable=state_of(head, low - {LATENT}, verdict) == "live", key=key_of(issue, head),
        files=ops_land.where_files(head.get("Where")), where=head.get("Where") or "", found=head.get("Found") or "",
        recur_key=ops_prune.body_key(issue.get("body")) if RECURRING in low else None,
        recur=RECURRING in low and not (low & set(o.ALARM_KINDS)) and (head.get("Repo") is not None or rrepo is None),
        created=o.epoch(issue.get("created_at")) or 0,
        closed=o.epoch(issue.get("closed_at")) or 0, reason=issue.get("state_reason"), updated=issue.get("updated_at"),
        comments=issue.get("comments"), words=o.body_sha("%s\n%s" % (issue.get("title"), issue.get("body"))), edited=sha not in (None, o.body_sha(issue.get("body"))),
        judged=state_of(head, low, verdict) != state_of(head, low, None), rejudged=False, queued=False, busy=FAILED not in low and bool(low & {o.AUTO, o.TAKEABLE}))


def load_state(o: Any, slug: str) -> dict:
    st = ops_land.read_whole(o, state_file(o))
    if st.get("slug") != slug:   # another logbook's numbers are other bugs; the day's judgments are the desk's
        st = {"slug": slug, "prune_calls": st.get("prune_calls", [])}
    for k in MAPS + ("fixed", "asked", "tried", "owed", "merges", "prune_checked", "proof"):
        st[k] = st[k] if isinstance(st.get(k), dict) else {}
    calls = st.get("prune_calls", [])
    if not isinstance(calls, list) or any(not isinstance(t, (int, float)) or isinstance(t, bool) or not math.isfinite(t) for t in calls):
        raise o.Refused("%s holds invalid prune_calls" % state_file(o))
    st["prune_calls"] = list(calls)
    first = st.get("prune_from")   # [filed, number] of the bug the code prunes go on from; any other shape: the oldest
    st["prune_from"] = first if isinstance(first, list) and [type(x) for x in first] == [int, int] else [0, 0]
    return st


def save_state(o: Any, st: dict) -> None:
    path = state_file(o)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(st, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class NoRoom(Exception):
    """The pass may search no more."""


class Pass:
    """One pass: its reads, its state and what it wrote. `write` False makes every act a `would` row."""

    def __init__(self, o: Any, slug: str, logins: set, now: float, armed_at: Optional[int], write: bool) -> None:
        self.o, self.slug, self.logins, self.now, self.write = o, slug, logins, int(now), write
        self.armed_at = armed_at or self.now   # unarmed: no clock has started
        self.started = bool(armed_at)
        self.stands = write                    # both switches stand, whether or not this run may write
        self.limits = {name: read_limit(o, name) for name in LIMITS}
        self.st, self.rows, self.wanted, self.acts, self.fails = load_state(o, slug), [], {}, 0, 0
        self.finding = False   # facts are looked for: ops_prune's git stops where the pass's room ends
        self.unasked: set = set()   # the bugs, as text, whose code prune this pass did not get to read
        self.off = False      # an arming taken back while the pass ran
        self.unread = {}      # {repo: its closes nobody has asked about yet}
        self.report = False   # the verb's own reading: it lists every act, told before or not
        self.end = time.monotonic() + BOUND_DEADLINE
        self.asking = self.end - BOUND_DEADLINE / 2   # the questions about the closes stop here: the writes keep the rest
        self.looked = set()   # the repos whose list of merges this pass read on
        self.searches = 0     # pages of searches read
        self.gh = ops_land.GitHub(o)
        self.open, self.closed, self.slugs, self.logkey = [], [], {}, ""
        self.reg, self.places, self.unsettled = {}, {}, set()

    # ---- the reads

    def path(self, n: int) -> str:
        return "repos/%s/issues/%d" % (self.slug, n)

    def note(self, c: dict) -> None:
        """A comment's word on its bug's clock: a sighting (anyone's: it only makes a bug live longer), or the desk's own
        marker of a move."""
        n = str(c.get("issue_url") or "").rstrip("/").rsplit("/", 1)[-1]
        at = self.o.epoch(c.get("updated_at")) or self.o.epoch(c.get("created_at"))
        if not n.isdigit() or not at:
            return
        body = str(c.get("body") or "").replace("\r\n", "\n")
        if body.startswith(SEEN_HEAD):
            m = SEEN_RE.search(body)
            seen, made = self.o.epoch(m.group(1)) if m else None, self.o.epoch(c.get("created_at")) or at
            self.later("seen", n, min(seen or made, at))
            self.later("posted", n, min(max(seen or 0, made), at))   # an edit of an old one is no word that landed now
        elif body.startswith(self.o.ops_s13.SAID_AGAIN):
            self.later("recur_seen", n, self.o.epoch(c.get("created_at")) or at)
        elif self.mine(c):
            for kind, when in MARK_RE.findall(body):
                if MARK % (kind, when) in self.st["owed"].get(n, ""):
                    del self.st["owed"][n]   # it stands there, whatever its reply said; an earlier move's is no word of this one
                moved = self.o.epoch(when) or 0
                if kind == "moved" and moved > (self.st["back"].get(n) or 0):   # an older one is over: read again, no new move
                    self.later("moved", n, moved)
            if ops_land.RIDERS_MARK.search(body):   # a fix run carries these (S5): no label says so, and it may take days
                for slug, rider, _ in ops_land.RIDER_LINE.findall(body):
                    if slug.casefold() == self.slug.casefold():
                        self.later("rides", rider, at)

    def mine(self, c: dict) -> bool:
        return str((c.get("user") or {}).get("login") or "").lower() in self.logins

    def later(self, name: str, n: object, at: int) -> None:
        self.st[name][str(n)] = max(at, self.st[name].get(str(n)) or 0)

    def read_comments(self) -> bool:
        """The logbook's comments since the cursor, a page from the newest time the page before gave, so that one edited
        meanwhile shifts none past the read; False when COMMENT_PAGES did not reach the end (the next pass goes on)."""
        back = max(self.limits[k] or 0 for k in ("bound-days", "latent-days", "held-days")) + 2
        since, page = self.st.get("cursor") or self.o.iso(self.now - back * 86400), 1
        for _ in range(COMMENT_PAGES):
            got = self.o.gh_lines("repos/%s/issues/comments?sort=updated&direction=asc&per_page=100&page=%d&since=%s"
                                  % (self.slug, page, quote(since, safe="")), paginate=False)
            for c in got:
                self.note(c)
            top = max([since] + [str(c.get("updated_at") or "") for c in got])
            page, since = (page + 1 if top == since else 1), top
            if len(got) < 100:
                lap = self.o.iso(min(self.o.epoch(top) or 0, self.now) - COMMENT_LAP)
                self.st["cursor"] = max(self.st.get("cursor") or lap, lap)
                return True
        self.st["cursor"] = since
        return False

    def place(self, repo: Optional[str]) -> str:
        """Whether the desk may touch REPO: `ok`, or why not for good (PLACE_GONE); Refused where that does not read."""
        if repo not in self.places:
            self.places[repo] = self.o.place_of(repo, self.reg)
        place = self.places[repo]
        if place != "ok" and repo is not None and place not in self.o.PLACE_GONE:
            raise self.o.Refused(place)
        return place

    def read(self, logkey: str) -> bool:
        """The open bugs, the ones closed since the count's window opened, and the comments; False when these go on."""
        self.logkey = logkey
        since = self.o.iso(self.now - self.limits["bound-days"] * 86400)
        base, seen = "repos/%s/issues?labels=bug&per_page=100&state=" % self.slug, verdicts(self.o, logkey)
        land = ops_land.read_state(self.o).get("bugs")   # a fix followed, by hand or labelled
        land = {k for k, x in land.items() if isinstance(x, dict) and x.get("state") not in ops_land.ENDED} \
            if isinstance(land, dict) else set()
        cst = ops_land.read_whole(self.o, self.o.classify_state_file())
        queue, done, aside = (x if isinstance(x, dict) else {} for x in map(cst.get, ("pending", "done", "aside")))
        # `held` on an entry: judged under that label already, and only looked at again
        new = {k for k, q in queue.items() if not (isinstance(q, dict) and q.get("held"))}
        again = set(queue)   # to be judged again, or whose card still says `held`
        again |= {"%s#%s" % (logkey, n) for n, card in (((self.o.load_intake_state().get("repos") or {}).get(logkey) or {}).get(
            "open") or {}).items() if card.get(HELD)}
        rows: dict = {}
        for q in ("closed&since=%s" % quote(since, safe=""), "open"):   # a bug reopened between the two reads is open
            rows.update({i["number"]: i for i in self.o.gh_lines(base + q)
                         if isinstance(i.get("number"), int) and "pull_request" not in i})
        for n in sorted(rows):
            key = "%s#%d" % (logkey, n)
            b = bug(self.o, rows[n], seen.get(n), aside.get(key) or done.get(key))
            b.busy = b.busy or key in land
            b.rejudged, b.queued = key in again, key in new
            row = self.reg["repos"].get(b.repo) if self.place(b.repo) == "ok" else None
            tslug = row.get("github") if isinstance(row, dict) else None
            if not isinstance(tslug, str) or tslug.count("/") != 1 or b.low & set(self.o.ALARM_KINDS):
                if b.raw_repo is not None or b.low & set(self.o.ALARM_KINDS):
                    b.recur = False
                b.repo, b.state, b.takeable = None, None, False   # no repo the desk may touch, or an alarm: never named or touched
            else:
                self.slugs[b.repo] = tslug
            (self.open if rows[n].get("state") == "open" else self.closed).append(b)
        return self.read_comments()

    # ---- the clocks

    def settle(self) -> None:
        """What the lists say of the state: a bug open again after an expiry or prune is seen as of its reopening, one whose
        `latent` a person took off is seen now; a latent class A bug no move is known of starts its clock now. Entries past KEEP go."""
        st, self.unsettled = self.st, set()
        for b in self.open:
            n = str(b.n)
            st["fixed"].pop(n, None)
            for kind in (EXPIRED, PRUNED):
                if n in st[kind]:   # opened again, or its close never landed: its events say which
                    try:
                        again = self.gh.reopened_at(self.slug, b.n)
                        if again >= st[kind][n]:
                            self.later("back", n, again)
                        if kind not in b.low:   # kept until mend drops the stale label
                            del st[kind][n]
                    except self.o.Refused:
                        self.unsettled.add((kind, n))   # asked again on the next pass: the bug's move, expiry and prune read the events themselves
                elif kind in b.low:   # a person's reopening, or a close that failed past its label: its events say which
                    try:
                        self.later("back", n, self.gh.reopened_at(self.slug, b.n))
                    except self.o.Refused:
                        pass   # a move and a close read the events themselves
            if b.takeable and b.state == LATENT and n not in st["moved"]:
                st["moved"][n] = self.now
            elif b.state == "live" and n in st["moved"]:
                if (st["seen"].get(n) or 0) < st["moved"].pop(n):
                    self.later("back", n, self.now)
        alive = {str(b.n) for b in self.open}   # whatever the limits say, an open bug's clock is kept
        for name in MAPS:
            st[name] = {n: t for n, t in st[name].items() if self.now - t <= KEEP or n in alive}
        st["prune_checked"] = {n: v for n, v in st["prune_checked"].items() if n in alive}
        st["proof"] = {n: v for n, v in st["proof"].items() if n not in alive and self.now - v["at"] <= KEEP}
        st["prune_calls"] = [t for t in st["prune_calls"] if self.now - t < 86400]
        gone = {str(b.n) for b in self.closed}
        for name in ("fixed", "asked", "tried"):
            st[name] = {n: v for n, v in st[name].items() if n in gone}

    def last_seen(self, b: SimpleNamespace) -> int:
        n = str(b.n)
        return max(b.created, self.st["seen"].get(n) or 0, self.st["back"].get(n) or 0)

    def clock(self, b: SimpleNamespace) -> int:
        moved = self.st["moved"].get(str(b.n)) or 0 if b.state == LATENT else 0
        return max(self.last_seen(b), self.armed_at, moved, self.st["rides"].get(str(b.n)) or 0)

    # ---- fixed (R18)

    def names(self, pr: dict, b: SimpleNamespace) -> bool:
        """Whether the text of pull request PR names bug B as its fix: its key in the title (a one-word key in brackets
        alone, as it may be any word there), or its key or ref on a `Covers:`, `Duplicate:` or `Lead:` line. A body names
        the bugs its branch only filed too."""
        body = ops_land.unfenced(pr.get("body"))   # a claim it quotes is no word of its own
        lead = ops_land.lead_line(body)
        if ops_land.claim_on(body, self.slug, b.n, b.key) in ("Covers", "Duplicate") \
                or lead and (lead[0].casefold(), lead[1]) == (self.slug.casefold(), b.n):
            return True
        if not b.key:
            return False
        rx = r"\[%s\]" % re.escape(b.key) if "-" not in b.key else r"(?<![\w-])%s(?![\w-])" % re.escape(b.key)
        return bool(re.search(rx, str(pr.get("title") or ""))) or bool(lead and lead[2] == b.key)

    def list_start(self) -> int:
        return self.now - (self.limits["bound-days"] + 2) * 86400

    def widen(self) -> None:
        """A window raised past the start of a repo's list of merges: the list is read again from the window's start, and
        its closes with no proof are asked about again."""
        for repo, m in self.st["merges"].items():
            if self.list_start() < (m.get("start") or 0):
                m.update(at=self.list_start(), start=self.list_start(), page=None, seen=None)
                for b in self.closed:
                    if b.repo == repo and str(b.n) not in self.st["fixed"]:
                        self.st["asked"].pop(str(b.n), None)

    def branches(self, repo: str) -> "tuple[dict, bool]":
        """({number: [its branch's topic, when it merged]} of REPO's merges, whether a look came to the list's end), read on
        from where the last one stopped."""
        m, start = self.st["merges"].get(repo) or {}, self.list_start()
        if m.get("slug") != self.slugs[repo]:
            m = {"slug": self.slugs[repo], "at": start, "start": start, "topics": {}}
        if repo not in self.looked:
            prs, page, seen = self.gh.merged_since(m["slug"], m["at"], m.get("page"), m.get("seen"), self.asking)
            self.looked.add(repo)
            at = {str(p["number"]): self.o.epoch(p["merged_at"]) for p in prs}
            for p in prs:
                topic = ops_land.TOPIC.match(str((p.get("head") or {}).get("ref") or ""))
                if topic:
                    m["topics"][str(p["number"])] = [topic.group(1), at[str(p["number"])]]
            keep = max(KEEP, self.now - self.list_start())   # a window longer than KEEP needs its whole list
            m["topics"] = {n: t for n, t in m["topics"].items() if self.now - t[1] <= keep}
            m["start"] = max(m["start"], self.now - keep)   # what was dropped is read again when the window is raised
            if page is None:
                m["at"] = max([m["at"]] + [t - ops_land.COVERS_LAP for t in at.values()])
            m.update(page=page, seen=seen)
            self.st["merges"][repo] = m
        return m["topics"], m.get("page") is None

    def on_branch(self, b: SimpleNamespace) -> list:
        return [int(n) for n, (topic, _) in self.branches(b.repo)[0].items()
                if topic == b.key or re.match(r"bl-bug-%d(?:-|$)" % b.n, topic)]

    def found(self, b: SimpleNamespace, words: str) -> Iterator[int]:
        """The numbers of the repo's pull requests, merged from B's filing to MERGE_LATE past its close, whose text holds
        WORDS and names B; NoRoom where the pass may search no more, Refused past the pages GitHub gives."""
        q = quote('repo:%s is:pr is:merged merged:%s..%s "%s"' % (
            self.slugs[b.repo], self.o.iso(b.created)[:10], self.o.iso(b.closed + MERGE_LATE)[:10], words), safe="")
        read = 0
        for page in range(1, SEARCH_PAGES + 1):
            if self.searches >= SEARCHES_MAX or page > 1 and time.monotonic() > self.asking:
                raise NoRoom
            self.searches += 1
            d = self.o.gh_json("search/issues?per_page=%d&page=%d&sort=created&order=asc&q=%s" % (SEARCH_PAGE, page, q))
            if not isinstance(d, dict) or not isinstance(d.get("items"), list) or d.get("incomplete_results"):
                raise self.o.Refused("the pull request search did not read")
            yield from [it["number"] for it in d["items"] if isinstance(it.get("number"), int) and self.names(it, b)]
            read += len(d["items"])
            if read >= (d.get("total_count") or 0):
                return
            if not d["items"]:
                break
        raise self.o.Refused("the pull request search found more than it gives")

    def merged(self, b: SimpleNamespace, number: int) -> Optional[str]:
        """The url of the repo's pull request NUMBER, which names or closed B, when it can have fixed it, else None."""
        try:
            pr = self.o.gh_json("repos/%s/pulls/%d" % (self.slugs[b.repo], number))
        except self.o.Refused as e:
            if e.status == 404:   # an issue's number, or none
                return None
            raise
        base = pr.get("base") or {}
        main = (base.get("repo") or {}).get("default_branch") or "main"
        if not pr.get("merged") or base.get("ref") != main \
                or not b.created < (self.o.epoch(pr.get("merged_at")) or 0) <= b.closed + MERGE_LATE \
                or ops_land.left_names(ops_land.unfenced(pr.get("body")), self.slug, b.n, b.key):
            return None
        return pr.get("html_url")

    def prove(self, b: SimpleNamespace) -> Any:
        """The pull request that fixed closed bug B; None for none, False while the list of merges is still read in part;
        Refused when a read failed and no other proved it, NoRoom when the pass's searches ran out first."""
        owner, name = self.slugs[b.repo].split("/")
        said = sorted(self.o.gh_lines(self.path(b.n) + "/comments?per_page=100"),
                      key=lambda c: str(c.get("created_at"))) if b.comments else []
        when = [(self.o.epoch(c.get("created_at")) or 0, str(c.get("body") or "")) for c in said]
        text = min(((abs(at - b.closed), t) for at, t in when if abs(at - b.closed) <= CLOSE_NEAR   # the closing comment
                    and not t.startswith(SEEN_HEAD) and not MARK_RE.search(t)), default=(0, ""), key=lambda x: x[0])[1]
        found = re.findall(r"(?:([\w.-]+)/|(?<![\w./-]))%s(?:/pull/|#)(\d+)\b" % re.escape(name), text, re.I)
        links = dict.fromkeys(int(n) for who, n in found if who.lower() in ("", owner.lower()))
        refused = None
        for look in (*(lambda num=num: [num] for num in links), lambda: self.on_branch(b),
                     lambda: self.found(b, b.key) if b.key else [], lambda: self.found(b, "%s#%d" % (self.slug, b.n))):
            try:
                for num in look():
                    url = self.merged(b, num)
                    if url:
                        return url
            except self.o.Refused as e:   # a repo GitHub will not search for this account too: unread, never "no fix" (R10)
                refused = refused or e
        if refused:
            raise refused
        return None if self.branches(b.repo)[1] else False

    def judge_fixed(self) -> dict:
        """Asks SEARCH_MAX of the completed closes that have no proof, never asked ones first and one whose reads failed
        (`tried`) behind them; {repo: how many of its closes in the window nobody has asked about}, whose count is
        unread."""
        st, cut = self.st, self.now - self.limits["bound-days"] * 86400
        due = []
        self.widen()
        for b in self.closed:
            n = str(b.n)
            if (st["fixed"].get(n) or {}).get("closed") != b.closed or b.reason != "completed":   # GitHub keeps a re-marked one's time
                st["fixed"].pop(n, None)
            if (st["asked"].get(n) or [None])[0] != b.closed:
                st["asked"].pop(n, None)   # closed again since: another close
            if b.repo and b.reason == "completed" and b.closed >= cut and n not in st["fixed"]:
                due.append(b)
        misses, tries = {}, 0
        asked = {b.n: (st["asked"].get(str(b.n)) or [0, 0])[1] for b in due}
        for b in sorted(due, key=lambda b: (max(asked[b.n], st["tried"].get(str(b.n)) or 0), b.closed)):
            if tries >= SEARCH_MAX:
                break   # no room
            if self.now - asked[b.n] < RETRY:
                continue   # asked within the day
            if tries and time.monotonic() > self.asking:
                break   # a slow GitHub: the rest wait, unread
            if misses.get(b.repo, 0) >= FAILS_MAX:
                continue   # its repo refuses: the others are still asked about
            tries += 1
            try:
                url = self.prove(b)
            except self.o.Refused as e:
                self.row(b, "unread", why="whether it was fixed: %s" % e)
                misses[b.repo] = misses.get(b.repo, 0) + 1
                st["tried"][str(b.n)] = self.now
                continue
            except NoRoom:
                break   # not asked: it comes first in the next pass, with the whole room
            if url is False:
                continue   # not asked: its branch may be on the part of the list still to come
            st["asked"][str(b.n)] = [b.closed, self.now]
            if url:
                st["fixed"][str(b.n)] = {"closed": b.closed, "pr": url}
        unread = {}
        for b in due:
            if str(b.n) not in st["asked"]:
                unread[b.repo] = unread.get(b.repo, 0) + 1
        return unread

    # ---- the writes

    def row(self, b: SimpleNamespace, event: str, **kw: object) -> None:
        self.rows.append(dict({"ts": self.now, "number": b.n, "of": b.repo, "event": event}, **kw))

    def act(self, b: SimpleNamespace, what: str, do: Any) -> bool:
        """One write for bug B, named WHAT: unarmed, a `would` row the first time it is wanted; past the pass's room, or
        after a failure of its own within RETRY, left for a later pass. DO returns why it left the bug as it was, or
        None once written. True once written, or wanted unarmed."""
        if not self.write:
            self.wanted["%d:%s" % (b.n, what)] = 1
            if self.report or "%d:%s" % (b.n, what) not in (self.st.get("wanted") or {}):
                self.row(b, "would", what=what)
            return True
        if self.now - (self.st["failed"].get(str(b.n)) or 0) < RETRY:
            return False
        if self.acts >= ACTS_MAX or self.fails >= FAILS_MAX or time.monotonic() > self.end:
            self.wanted[what] = self.wanted.get(what, 0) + 1
            return False
        if not self.still_armed():
            return False
        self.acts, done = self.acts + 1, False
        try:
            why = do()
            done = not why
            if why in (BUSY, S13_BUSY):
                self.acts -= 1   # nothing was asked of GitHub: the acts that need no lock keep the room
            self.row(b, "left" if why else what, **({"what": what, "why": why} if why else {}))
        except ops_prune.Unread as e:   # asked before any write: the next pass asks again
            self.row(b, "unread", what=what, why=str(e))
        except self.o.Refused as e:
            self.fails += 1
            self.st["failed"][str(b.n)] = self.now
            self.row(b, "error", what=what, why=str(e))
        save_state(self.o, self.st)
        return done

    def still_armed(self) -> bool:
        """Whether both switches stand now as they did when the pass began: armed anew, the clocks are others."""
        self.off = self.off or armed(self.o)[0] != self.armed_at or not self.o.armed()[0]
        return not self.off

    def fresh(self, b: SimpleNamespace) -> "tuple[Optional[dict], Optional[str]]":
        """(B's issue read now, None), or (None, why): it changed since the pass's list."""
        now = self.o.gh_json(self.path(b.n))
        if not isinstance(now, dict) or now.get("updated_at") != b.updated:
            return None, "it changed since the list was read"
        return now, None

    def judge_owes(self, n: int) -> bool:
        """Whether `ops judge` still owes any verdict on bug N; Refused on a torn state file."""
        path = ops_judge.state_file(self.o)
        st = ops_land.read_whole(self.o, path)
        if not st:
            return False
        log, owed = st.get("log"), st.get("owed")
        if (log is not None and not isinstance(log, str)) or (owed is not None and not isinstance(owed, dict)):
            raise self.o.Refused("%s does not read" % path)
        if not log or log.casefold() != self.slug.casefold() or not owed:
            return False
        e = owed.get(str(n))
        if e is None:
            return False
        if not isinstance(e, dict):
            raise self.o.Refused("%s does not read" % path)
        if not e.get("verdict"):
            return False
        if e.get("tried"):
            return True
        at = e.get("at")
        if not isinstance(at, (int, float)) or isinstance(at, bool) or not math.isfinite(at):
            raise self.o.Refused("%s does not read" % path)
        return self.now - at <= ops_judge.WEEK

    def waits_on_judge(self, b: SimpleNamespace) -> bool:
        """Whether B takes no place among the pass's moves and expiries, dry or armed: `ops judge` owes it a verdict. A state
        that does not read keeps its place, and `alone` refuses the act."""
        try:
            return self.judge_owes(b.n)
        except self.o.Refused:
            return False

    def alone(self, b: SimpleNamespace, do: Any) -> Optional[str]:
        """DO under the land lock, unless `ops land` follows a fix of B by now, or `ops judge` still owes a verdict on it."""
        with ops_land.lock_held(self.o) as held:
            if not held:
                return BUSY
            if ops_land.handed(self.o, "%s#%d" % (self.logkey, b.n), whole=True):
                return "a fix has it"
            if ops_judge.owes_fix(self.o, self.slug, b.n, self.now):
                return "`ops judge` found its fix and has yet to hand it over"
            if self.judge_owes(b.n):
                return "`ops judge` still owes a verdict on it"
            return do()

    def add_label(self, b: SimpleNamespace, label: str) -> None:
        self.o.gh_write("POST", self.path(b.n) + "/labels", {"labels": [label]})

    def drop_label(self, b: SimpleNamespace, label: str) -> None:
        try:
            self.o.gh_write("DELETE", "%s/labels/%s" % (self.path(b.n), quote(label)), {})
        except self.o.Refused as e:
            if e.status != 404 and "HTTP 404" not in str(e):   # gone already
                raise

    def relabel(self, b: SimpleNamespace, add: Optional[str] = None, drop: Any = ()) -> Optional[str]:
        """B's label ADD put on and those of DROP taken off, where it still is as the list had it."""
        _, why = self.fresh(b)
        if why:
            return why
        for label in drop:
            self.drop_label(b, label)
        if add:
            self.add_label(b, add)
        return None

    def holds(self, text: str, now: dict) -> bool:
        """Whether issue NOW still is as the owed comment TEXT says: moved, an open latent bug; expired, closed by the desk's
        own close, its label aside (a `Seen again` crossing the close may have taken it off); pruned, closed as not planned
        wearing `pruned` near its stamp."""
        kind, when = MARK_RE.findall(text)[-1]
        low = {x.lower() for x in labels_of(now)}
        if kind == "moved":
            return now.get("state") == "open" and LATENT in low
        closed_near = now.get("state") == "closed" and now.get("state_reason") == "not_planned" \
            and abs((self.o.epoch(now.get("closed_at")) or 0) - (self.o.epoch(when) or 0)) <= CLOSE_NEAR
        return closed_near and (kind != PRUNED or (PRUNED in low and not (low & {FIXED, EXPIRED})))

    def tell(self, b: SimpleNamespace) -> None:
        """The comment B's move or close owes, right after it: one that fails is posted by the next pass, unless that pass
        reads it there."""
        try:
            self.owe(str(b.n))
        except self.o.Refused as e:
            self.fails += 1
            self.row(b, "owed", what="comment", why=str(e))

    def owe(self, n: str, late: bool = False) -> Optional[str]:
        """Posts the comment a move or a close owes: that was written first, so the text waits in the state until it lands.
        LATE, a pass after it: a bug no longer as its comment says, out of reach or on an unread repo is told nothing."""
        try:
            if late:
                now = self.o.gh_json(self.path(int(n)))
                if not isinstance(now, dict):
                    raise self.o.Refused("the issue did not read")
                b = bug(self.o, now, None)
                if b.low & set(self.o.ALARM_KINDS):
                    self.st["owed"].pop(n, None)
                    return "its repo is out of reach"
                if b.raw_repo is not None or not b.recur:
                    row = self.reg["repos"].get(b.repo) if self.place(b.repo) == "ok" else None
                    tslug = row.get("github") if isinstance(row, dict) else None
                    if not isinstance(tslug, str) or tslug.count("/") != 1:
                        self.st["owed"].pop(n, None)
                        return "its repo is out of reach"
                if b.repo in self.unread:
                    return "its repo has unread fixed counts"
                if not self.holds(self.st["owed"][n], now):
                    self.st["owed"].pop(n, None)
                    return "it is no longer as its comment says"
            self.o.gh_write("POST", self.path(int(n)) + "/comments", {"body": self.st["owed"][n]})
        except self.o.Refused as e:
            if e.status not in (404, 410) and not re.search(r"HTTP 4(04|10)", str(e)):   # an issue that is gone is owed nothing
                raise
        self.st["owed"].pop(n, None)
        return None

    def move(self, b: SimpleNamespace, live: int, bound: int) -> Optional[str]:
        """The valve's move of live bug B to latent, unless a reopening no pass has read says it was seen since."""
        _, why = self.fresh(b)
        if why:
            return why
        again = self.gh.reopened_at(self.slug, b.n)
        if again > self.last_seen(b):
            self.later("back", b.n, again)
            return "reopened since it was last seen"
        text = (
            "Moved to `latent`: %s has %d live bugs the fixer may take, over its bound of %d (those it fixed in %d days, at "
            "least %d), and this one was seen longest ago (%s). A fix of its file may still carry it. Not seen again for %d "
            "days, it is closed as not planned; a `Seen again` puts it back.\n\n%s" % (
                b.repo, live, bound, self.limits["bound-days"], self.limits["bound-floor"], self.o.iso(self.last_seen(b))[:10],
                self.limits["latent-days"], MARK % ("moved", self.o.iso(self.now))))
        try:
            self.add_label(b, LATENT)
        except self.o.Refused:   # a write whose reply was lost may have landed: then its reason is owed too
            try:
                landed = LATENT in {x.lower() for x in labels_of(self.o.gh_json(self.path(b.n)))}
            except self.o.Refused:
                self.st["owed"][str(b.n)] = text   # nobody knows: `mend` looks before it posts
                raise
            if not landed:
                raise
        self.st["moved"][str(b.n)] = self.now
        self.st["owed"][str(b.n)] = text
        save_state(self.o, self.st)
        self.tell(b)
        return None

    def commits(self, b: SimpleNamespace) -> str:
        """What main did to B's file since the filing, for the expiry's comment."""
        if not b.files:
            return "it names no file"
        try:
            n = len(self.o.gh_lines("repos/%s/commits?per_page=100&since=%s&path=%s" % (
                self.slugs[b.repo], quote(self.o.iso(b.created), safe=""), quote(b.files[0])), paginate=False))
        except self.o.Refused:
            return "the commits on `%s` did not read" % b.files[0]
        return "%s commits on `%s` since the filing" % ("100 or more" if n >= 100 else n, b.files[0])

    def close_not_planned(self, b: SimpleNamespace, kind: str, verify: Any, comment_text: Any) -> Optional[str]:
        """Close B as not_planned labelled KIND (`expired` or `pruned`) on fresh comments, events and VERIFY(comments).
        COMMENT_TEXT (str or callable(comments) -> str) and the close stamp are persisted before POSTing the label; races
        and confirmed-open failures restore prior debt and drop the label, while uncertain writes retain recovery."""
        comments, n = self.o.gh_lines(self.path(b.n) + "/comments?per_page=100"), str(b.n)
        for c in comments:
            self.note(dict(c, issue_url="/%d" % b.n))
        self.later("back", b.n, self.gh.reopened_at(self.slug, b.n))
        why = verify(comments)
        if why:
            return why
        text = comment_text(comments) if callable(comment_text) else comment_text   # it may read GitHub: before `fresh`, the last look
        issue, why = self.fresh(b)
        if why:
            return why
        if len(comments) < int(issue.get("comments") or 0):
            raise self.o.Refused("its comments did not all read")
        issue_low = {x.lower() for x in labels_of(issue)}
        if issue.get("state") != "open":
            return "it is no longer open"
        if kind == PRUNED and issue_low & {FIXED, EXPIRED}:
            return "it already wears `fixed` or `expired`"
        prev_owed, prev_at = self.st["owed"].get(n), self.st[kind].get(n)
        self.st[kind][n], self.st["owed"][n] = self.now, text   # both before the close: its reply may be lost
        save_state(self.o, self.st)
        refused, last, back, patched = None, None, None, False
        try:   # the label first, so no close stands without the label it is found by, and none is overwritten
            self.add_label(b, kind)
            last = self.o.gh_json(self.path(b.n))
            if not isinstance(last, dict) or [last.get("state"), last.get("body")] != ["open", issue.get("body")] \
                    or {x.lower() for x in labels_of(last)} != issue_low | {kind} \
                    or (last.get("comments") or 0) > len(comments):
                why = "it changed as it was being closed"
            else:
                patched = True
                self.o.gh_write("PATCH", self.path(b.n), {"state": "closed", "state_reason": "not_planned"})
        except self.o.Refused as e:
            refused = e
        if not why:
            try:
                back = self.o.gh_json(self.path(b.n))   # unread after PATCH: the entries stand, as the close may
            except self.o.Refused as e:
                if patched:
                    raise
                refused = refused or e
        back_low = {x.lower() for x in labels_of(back)} if isinstance(back, dict) else set()
        wears = kind in back_low
        if patched and wears and back.get("state") == "closed" and back.get("state_reason") == "not_planned" \
                and (kind != PRUNED or not (back_low & {FIXED, EXPIRED})):
            self.tell(b)
            return None
        bad_back = isinstance(back, dict) and (
            back.get("state") != "closed"
            or back.get("state_reason") != "not_planned"
            or (kind == PRUNED and bool(back_low & {FIXED, EXPIRED})))
        if why or not patched or bad_back:   # never closed as our not_planned: nothing to tell
            self.st["owed"].pop(n, None)
            if prev_owed is not None:
                self.st["owed"][n] = prev_owed
            seen = last if why else back
            if not isinstance(seen, dict) or seen.get("state") != "open":   # never claim a person's, foreign or unread close
                if prev_at is not None:
                    self.st[kind][n] = prev_at
                else:
                    self.st[kind].pop(n, None)
            if why or wears or (not patched and not isinstance(back, dict)):
                self.drop_label(b, kind)   # refused too: `mend` takes it off, and when open the entry tells `settle` it never closed
            if prev_at is not None:
                self.st[kind][n] = prev_at
            else:
                self.st[kind].pop(n, None)
        if why:
            return why
        raise refused or self.o.Refused("the close did not read back")

    def expire(self, b: SimpleNamespace, days: int) -> Optional[str]:
        """Closes B, unseen DAYS days, on its own comments and events read now, and then tells it so."""
        start = [0]

        def check(_comments: list) -> Optional[str]:
            start[0] = self.clock(b)
            return "seen, moved or reopened since the pass's reading of it" if self.now - start[0] < days * 86400 else None

        def text(comments: list) -> str:
            seen = sum(1 for c in comments if str(c.get("body") or "").startswith(SEEN_HEAD))
            return ("Closed as not planned: this %s bug was not seen for %d days. Filed %s, %d days ago; %d `Seen again` comments, last "
                    "seen %s; its clock started %s; %s. It was not fixed: a `Seen again` within 30 days reopens it.\n\n%s" % (
                        b.state, (self.now - start[0]) // 86400, self.o.iso(b.created)[:10], (self.now - b.created) // 86400, seen,
                        self.o.iso(self.last_seen(b))[:10], self.o.iso(start[0])[:10], self.commits(b), MARK % (EXPIRED, self.o.iso(self.now))))
        return self.close_not_planned(b, EXPIRED, check, text)

    def activity(self, b: SimpleNamespace, keys: dict, late: dict, began: int) -> Optional[dict]:
        """The dates a recurring bug's quiet is judged on, and the `last` of them; None where S13's table names no key of it."""
        sha, n = ops_prune.key_of(b, self.slug, keys), str(b.n)
        if sha is None:
            return None
        dates = dict(ops_prune.openings(keys[sha]), undrained=[late.get(sha) or 0], created=[b.created],
                     **{name: [self.st[name].get(n) or 0] for name in ("seen", "back", "recur_seen", "rides")})
        moved = max(t for ts in dates.values() for t in ts)   # what happened to the bug, apart from what only starts the clock
        dates.update(armed=[self.armed_at], intake=[began])
        return {"key": sha, "class": str(keys[sha].get("class_id") or "?"), "moved": moved,
                "last": max(moved, self.armed_at, began), "dates": dates, "at": self.now}

    def prune_quiet(self, b: SimpleNamespace) -> Optional[str]:
        """Closes recurring bug B on S13's state read again under its locks, which stay held until the close is told."""
        cutoff, proof = self.now - ops_prune.QUIET, {}

        def check(_comments: list) -> Optional[str]:
            got = self.activity(b, *ops_prune.recur_state(self.o, self.logkey))
            if got is None:
                return "S13's table names no key of it any more"
            proof.update(got)
            if got["last"] > cutoff:
                return "its key opened, or it was seen or reopened, within seven days"
            return "its key moved on GitHub after the last intake" if ops_prune.opened_since(self.o, self.slug, self.logkey, got["key"]) else None

        def text(_comments: list) -> str:
            return prune_comment(self.o, "recurring `%s`, key `%s`, quiet for seven days). Its latest activity was %s and its seven days run "
                                 "from %s, no later than the cutoff %s, checked %s. That proves no fix: three more openings in a week file a new bug." % (
                                     proof["class"], proof["key"], *map(self.o.iso, (proof["moved"], proof["last"], cutoff, self.now))), self.now)
        with ops_prune.s13_still(self.o) as held:
            return self.close_proved(b, proof, check, text) if held else S13_BUSY

    def close_proved(self, b: SimpleNamespace, proof: dict, check: Any, text: Any) -> Optional[str]:
        """`close_not_planned` as a prune, with PROOF kept for as long as the close stands: what it was judged on may be gone
        elsewhere by then (S13's table drops an opening after 30 days)."""
        def say(comments: list) -> str:
            self.st["proof"][str(b.n)] = proof   # saved with the close's debt
            return text(comments)
        try:
            why = self.close_not_planned(b, PRUNED, check, say)
        except self.o.Refused:
            if str(b.n) not in self.st["pruned"]:   # a close still uncertain keeps its proof
                self.st["proof"].pop(str(b.n), None)
            raise
        if why:
            self.st["proof"].pop(str(b.n), None)   # nothing was closed on it
        return why

    def may_prune(self, b: SimpleNamespace) -> bool:
        """Whether nothing else has open bug B: its repo's fixes are counted, and no fix, verdict, edit or stale label waits."""
        return b.repo not in self.unread and not (
            b.busy or b.queued or b.edited or b.low & {EXPIRED, FIXED, PRUNED} or self.waits_on_judge(b))

    def prune_recurring(self, taken: set) -> set:
        """Prunes the open recurring bugs whose key is quiet, but those TAKEN by this pass's moves and expiries; the numbers of
        those closed. A state that does not read is one row, and prunes none. Nothing is read while the bound has no arming."""
        if not self.started:
            return set()
        due = [b for b in self.open if b.recur and b.n not in taken and self.may_prune(b)]
        done: set = set()
        try:
            state = ops_prune.recur_state(self.o, self.logkey) if due else ({}, {}, 0)
        except ops_prune.Unread as e:
            self.row(due[0], "unread", what="every recurring prune", why=str(e))
            return done
        for b in sorted(due, key=lambda b: (b.created, b.n)):
            try:
                got = self.activity(b, *state)
            except ops_prune.Unread as e:
                self.row(b, "unread", what=PRUNED, why=str(e))
                continue
            if got and self.now - got["last"] >= ops_prune.QUIET \
                    and self.act(b, PRUNED, lambda b=b: self.alone(b, lambda: self.prune_quiet(b))):
                done.add(b.n)
        return done

    def reopen(self, b: SimpleNamespace, seen: bool = True) -> Optional[str]:
        """An expired or pruned bug open again, in its own state; one no sighting brought back (SEEN) keeps the `latent` of its move."""
        issue, why = self.fresh(b)
        if why:
            return why
        wears = {x.lower(): x for x in labels_of(issue)}
        dropped_latent = LATENT in wears and (seen and b.takeable or b.state == HELD)
        if dropped_latent:
            self.drop_label(b, wears[LATENT])
        self.o.gh_write("PATCH", self.path(b.n), {"state": "open"})
        for lbl in (EXPIRED, PRUNED):   # last: a close that stands keeps the label it is found by
            if lbl in wears:
                self.drop_label(b, wears[lbl])
        for name in (EXPIRED, PRUNED, "owed") + (("moved",) if dropped_latent else ()):
            self.st[name].pop(str(b.n), None)
        self.later("back", b.n, self.now)
        return None

    # ---- the pass

    def mend(self) -> None:
        """What earlier passes left: a bug seen or taken by a fix as the desk closed it, a comment owed, a closed bug's label
        on an open one."""
        for b in self.closed:
            if b.repo in self.unread:
                continue
            posted, rides = (self.st[k].get(str(b.n)) or 0 for k in ("posted", "rides"))
            for kind in (EXPIRED, PRUNED):
                at = self.st[kind].get(str(b.n))
                if at and (self.st["back"].get(str(b.n)) or 0) < at and (b.repo or b.recur) and kind in b.low and b.reason == "not_planned" \
                        and abs(b.closed - at) <= CLOSE_NEAR and max(posted, rides) >= at - 60:   # the pass that closed it read every earlier one (60 s: two clocks)
                    self.act(b, "reopened", lambda b=b, seen=posted >= at - 60: self.reopen(b, seen))
                    break
        by_repo = {str(b.n): b.repo for b in self.open + self.closed}
        away = {str(b.n) for b in self.open + self.closed if not b.repo and not b.recur}   # out of the desk's reach since: told nothing
        for n in sorted(self.st["owed"], key=int):   # after the reopenings, which owe no word of the close
            if n in away:
                del self.st["owed"][n]
                continue
            if by_repo.get(n) in self.unread:
                continue
            self.act(SimpleNamespace(n=int(n), repo=by_repo.get(n)), "comment", lambda n=n: self.owe(n, late=True))
        for b in self.open:
            if b.repo in self.unread:
                continue
            stale = [label for label in (EXPIRED, FIXED, PRUNED) if (b.repo or b.recur) and label in b.low]
            if stale:
                def drop_stale(b: SimpleNamespace = b, stale: list = stale) -> Optional[str]:
                    why = self.relabel(b, drop=stale)
                    if why is None:
                        for lbl in stale:
                            if lbl in (EXPIRED, PRUNED) and (lbl, str(b.n)) not in self.unsettled:
                                self.st[lbl].pop(str(b.n), None)
                    return why
                self.act(b, "drop %s" % ", ".join(stale), drop_stale)

    def expiries(self, bugs: list) -> list:
        """[(bug, days)] of the open BUGS whose clock ran out, the longest unseen first. One a fix has is left, and one
        whose state's label is still to be written, by which a `Seen again` puts it back."""
        out = []
        for b in bugs:
            days = self.limits["latent-days"] if b.state == LATENT else self.limits["held-days"] if b.state == HELD \
                and b.importance in (1, 2, 3) else None
            if b.takeable and not b.importance:
                days = None   # moved by a person, never judged: it may be a 4 or a 5
            if b.state == HELD and (b.edited or b.queued) or b.state == LATENT and b.takeable and b.edited:
                days = None   # its text waits for its verdict, as in the valve
            if days and not b.busy and b.state in b.low and self.now - self.clock(b) >= days * 86400 \
                    and not self.waits_on_judge(b):
                out.append((b, days))
        return sorted(out, key=lambda x: (self.clock(x[0]), x[0].n))

    def run(self) -> list:
        """Every write the pass has room for, and the counts, a row a repo: as the pass found it, before its own moves."""
        unread, cut = self.judge_fixed(), self.now - self.limits["bound-days"] * 86400
        self.unread = unread
        self.settle()
        self.mend()
        counts, closed_now, taken = [], set(), set()
        for repo in sorted(self.slugs):
            mine, gone = [b for b in self.open if b.repo == repo], [b for b in self.closed if b.repo == repo]
            live = [b for b in mine if b.state == "live"]
            fixed = sum(1 for b in gone if b.takeable and str(b.n) in self.st["fixed"] and b.closed >= cut)
            bound = max(self.limits["bound-floor"], fixed)
            # `bound_of`, no `repo`: aurora wakes a scope on each new row of the verdict log that names one of its repos
            row = {"ts": self.now, "event": "bound", "bound_of": repo, "armed": self.stands, "days": self.limits["bound-days"],
                   "live": len(live), "bound": bound, "fixed": fixed, "over": max(0, len(live) - bound),
                   "latent": sum(1 for b in mine if b.state == LATENT), "held": sum(1 for b in mine if b.state == HELD),
                   "unsorted": sum(1 for b in mine if b.state is None),
                   "filed": sum(1 for b in mine + gone if b.takeable and b.created >= cut),
                   # helm's starter follows it (S5); a window under a week does not read every close it needs
                   "filed_week": sum(1 for b in mine + gone if b.takeable and b.created >= self.now - 7 * 86400)
                   if self.limits["bound-days"] >= 7 else None,
                   "forgotten": sum(1 for b in gone if b.takeable and EXPIRED in b.low and b.reason == "not_planned"
                                    and b.closed >= cut),
                   "pruned": sum(1 for b in gone if PRUNED in b.low and b.reason == "not_planned"
                                 and b.closed >= cut)}
            if repo in unread:   # its fixes are not all counted: nothing leaves this repo's pile on a guess (R10)
                row.update(fixed=None, bound=None, over=None, unread="%d closes not asked about yet" % unread[repo])
            else:
                # a bug edited or queued waits for its new verdict, and one whose write failed rests a day (`act`): the next one moves
                idle = sorted((b for b in live if not b.busy and b.importance and not b.edited and not b.rejudged
                               and self.now - (self.st["failed"].get(str(b.n)) or 0) >= RETRY
                               and not self.waits_on_judge(b)), key=lambda b: (self.last_seen(b), b.n))
                for b in idle[:row["over"]]:
                    taken.add(b.n)
                    self.act(b, "moved", lambda b=b: self.alone(b, lambda: self.move(b, len(live), bound)))
                for b, days in self.expiries(mine):
                    taken.add(b.n)
                    if self.act(b, EXPIRED, lambda b=b, days=days: self.alone(b, lambda: self.expire(b, days))):
                        closed_now.add(b.n)
            counts.append(row)
        closed_now |= self.prune_recurring(taken)
        closed_now |= ops_prune.prune_code(self, taken)
        for b in self.closed:
            if b.repo in unread:
                continue
            if b.repo and str(b.n) in self.st["fixed"] and FIXED not in b.low:
                self.act(b, FIXED, lambda b=b: self.relabel(b, FIXED))
            elif b.repo and FIXED in b.low and b.reason != "completed":   # reopened, and closed again as something else
                self.act(b, "drop fixed", lambda b=b: self.relabel(b, drop=(FIXED,)))
        for b in self.open:
            if b.n in closed_now or b.repo in unread:
                continue
            stale = b.state == HELD and b.judged and (b.rejudged or b.edited)   # its last verdict is not its last word
            if b.edited and LATENT in b.low and (stale or b.state == LATENT and b.takeable) and not b.busy:
                self.act(b, "drop latent", lambda b=b: self.relabel(b, drop=(LATENT,)))   # live again: classify reads the new text
            elif stale:
                continue   # nor is `held` written on it: a person may just have taken it off, and it would outlive the new verdict
            elif b.state in (LATENT, HELD) and b.state not in b.low and not b.busy:
                self.act(b, "label %s" % b.state, lambda b=b: self.relabel(b, b.state))
            elif b.state == HELD and LATENT in b.low:
                self.act(b, "drop latent", lambda b=b: self.relabel(b, drop=(LATENT,)))
        return counts


def _check_path(o: Any, path: str) -> None:
    if "\x00" in path:
        raise o.Refused("invalid path")
    try:
        os.fsencode(path)
    except ValueError:
        raise o.Refused("invalid path")
    if path.startswith("/"):
        try:
            os.stat(path)
        except ValueError:
            raise o.Refused("invalid path")
        except OSError as e:
            if e.errno == errno.ELOOP:
                raise o.Refused("symlink loop: %s" % path)


def _safe_real(o: Any, path: str) -> str:
    try:
        _check_path(o, path)
        return os.path.realpath(path)
    except (OSError, RuntimeError, ValueError) as e:
        raise o.Refused(str(e))


def _safe_key(o: Any, path: str) -> Optional[str]:
    try:
        _check_path(o, path)
        return o.common.repo_key(path)
    except (OSError, RuntimeError, ValueError) as e:
        raise o.Refused(str(e))


def _strip_bases(path: str, bases: list) -> list:
    p = os.path.normpath(path)
    if not p.startswith("/"):
        return []
    parts = [x for x in p.split("/") if x]
    for i in range(len(parts) - 1):
        if parts[i] == ".claude" and parts[i + 1] == "worktrees":
            parts = parts[:i]
            break
    parts_low = [x.casefold() for x in parts]
    out = []
    for b in bases:
        b_norm = os.path.normpath(b)
        if not b_norm.startswith("/"):
            continue
        b_parts = [x.casefold() for x in b_norm.split("/") if x]
        if len(parts) > len(b_parts) and parts_low[:len(b_parts)] == b_parts:
            out.append("/".join(parts[len(b_parts):]))
    return list(dict.fromkeys(out))


def _glob_split(o: Any, path: str, base: Optional[str] = None) -> "tuple[list, str]":
    segs = [x for x in path.split("/") if x]
    for i, seg in enumerate(segs):
        if o.common.is_glob(seg):
            if base is not None:
                cand = os.path.join(base, *segs[:i + 1])
                _check_path(o, cand)
                if os.path.lexists(cand):
                    continue
            return segs[:i], "/".join(segs[i:])
    return segs, ""


def _fold_glob_tail(o: Any, base: Optional[str], lit_segs: list, tail: str) -> "tuple[list, str]":
    """Fold '..' segments after a glob in TAIL without crossing a symlink in LIT_SEGS,
    then advance LIT_SEGS past any leading literal or existing on-disk segments."""
    folded = []
    for seg in (x for x in tail.split("/") if x and x != "."):
        if seg == ".." and folded and folded[-1] != ".." and any(o.common.is_glob(x) for x in folded):
            folded.pop()
        else:
            folded.append(seg)
    new_lit = list(lit_segs)
    i = 0
    while i < len(folded):
        seg = folded[i]
        if o.common.is_glob(seg):
            if base is not None:
                cand = os.path.join(base, *new_lit, seg) if new_lit else os.path.join(base, seg)
                _check_path(o, cand)
                if os.path.lexists(cand):
                    new_lit.append(seg)
                    i += 1
                    continue
            break
        new_lit.append(seg)
        i += 1
    return new_lit, "/".join(folded[i:])


def _strip_glob_prefix(prefix: str, tail: str, bases: list) -> list:
    p = os.path.normpath(prefix)
    if not p.startswith("/"):
        return []
    parts = [x for x in p.split("/") if x]
    wt = False
    for i in range(len(parts) - 1):
        if parts[i] == ".claude" and parts[i + 1] == "worktrees":
            parts, wt = parts[:i], True
            break
    parts_low = [x.casefold() for x in parts]
    out = []
    for b in bases:
        b_norm = os.path.normpath(b)
        if not b_norm.startswith("/"):
            continue
        b_parts = [x.casefold() for x in b_norm.split("/") if x]
        if len(parts) >= len(b_parts) and parts_low[:len(b_parts)] == b_parts:
            rel = "/".join(parts[len(b_parts):])
            if wt:
                if rel:
                    out.append(glob.escape(rel))
            elif rel:
                out.append(glob.escape(rel) + "/" + tail)
            elif tail:
                out.append(tail)
    return list(dict.fromkeys(out))


def _path_forms(o: Any, path: str) -> list:
    real = _safe_real(o, path)
    if ".." in path.split("/"):
        return [real]
    return list(dict.fromkeys((os.path.normpath(path), real)))


def _same_path(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _match_base_prefix(o: Any, path: str, bases: list) -> Optional["tuple[str, str, list]"]:
    """If absolute PATH addresses any base in BASES by case-folded segments (lexically or via _safe_real,
    allowing exact base matches), return (matched_base, raw_prefix, remaining_segments); else None."""
    if not path.startswith("/"):
        return None
    segs = [x for x in path.split("/") if x and x != "."]
    segs_low = [x.casefold() for x in segs]
    base_specs = []
    for b in bases:
        b_norm = os.path.normpath(b)
        if not b_norm.startswith("/"):
            continue
        b_segs = [x for x in b_norm.split("/") if x]
        if b_segs:
            base_specs.append((b_norm, b_segs, [x.casefold() for x in b_segs]))
    if not base_specs:
        return None
    best = None
    for b_norm, b_segs, b_low in base_specs:
        n = len(b_segs)
        if len(segs) >= n and ".." not in segs[:n] and segs_low[:n] == b_low:
            if best is None or n > best[0]:
                raw_pre = "/" + "/".join(segs[:n])
                best = (n, b_norm, raw_pre, segs[n:])
    if best is not None:
        return best[1], best[2], best[3]
    b_seg_pool = {s for _, _, b_low in base_specs for s in b_low}
    for i in range(1, len(segs) + 1):
        seg = segs[i - 1]
        raw_pre = "/" + "/".join(segs[:i])
        if o.common.is_glob(seg) and seg.casefold() not in b_seg_pool and not os.path.lexists(raw_pre):
            break
        real_pre = _safe_real(o, raw_pre)
        real_low = [x.casefold() for x in real_pre.split("/") if x]
        for b_norm, _, b_low in base_specs:
            if real_low == b_low:
                return b_norm, raw_pre, segs[i:]
    return None


def _rel_glob_forms(o: Any, rel: str, bases: list) -> list:
    out = []
    for b in bases:
        lit_segs, tail = _glob_split(o, rel, b)
        if tail and ".." in tail.split("/"):
            lit_segs, tail = _fold_glob_tail(o, b, lit_segs, tail)
        lit = os.path.join(b, *lit_segs) if lit_segs else b
        for p in _path_forms(o, lit):
            out.append(((glob.escape(p).rstrip("/") + "/" + tail) if tail else glob.escape(p)).casefold())
    return out


def _scope_entry(o: Any, m: str, bases: list) -> "tuple[list, list, bool, tuple]":
    """For scope entry M, return (cross_entries, cross_low, is_glob, m_forms) with literal glob prefixes escaped."""
    _check_path(o, m)
    if not m.startswith("/"):
        is_g = o.common.is_glob(m)
        if is_g:
            forms = tuple(dict.fromkeys(_rel_glob_forms(o, m, bases)))
        else:
            forms = tuple(dict.fromkeys(
                p.casefold() for b in bases for j in (os.path.join(b, m),) for p in _path_forms(o, j)))
        return [m], [m.casefold()], is_g, forms
    matched = _match_base_prefix(o, m, bases)
    if matched is not None:
        base, raw_pre, rem = matched
        if not os.path.lexists(raw_pre) or _safe_real(o, raw_pre) == _safe_real(o, base) or _same_path(raw_pre, base):
            bp = base
        else:
            bp = _safe_real(o, raw_pre) if ".." in raw_pre.split("/") else raw_pre
        if not rem:
            p_forms = _path_forms(o, bp)
            return [], [], False, tuple(dict.fromkeys(p.casefold() for p in p_forms))
        rem_str = "/".join(rem)
        lit_segs, tail = _glob_split(o, rem_str, bp)
        if tail and ".." in tail.split("/"):
            lit_segs, tail = _fold_glob_tail(o, bp, lit_segs, tail)
        if tail:
            lit = os.path.join(bp, *lit_segs) if lit_segs else bp
            lit_forms = _path_forms(o, lit)
            ce = list(dict.fromkeys(x for p in lit_forms for x in _strip_glob_prefix(p, tail, bases)))
            forms = tuple(dict.fromkeys((glob.escape(p).rstrip("/") + "/" + tail).casefold() for p in lit_forms))
            return ce, [x.casefold() for x in ce], True, forms
        joined = os.path.join(bp, *lit_segs) if lit_segs else bp
        has_dd = ".." in lit_segs
        p_forms = _path_forms(o, joined)
        real = _safe_real(o, joined)
        ce = [] if has_dd else _strip_bases(joined, bases)
        ce = list(dict.fromkeys(ce + [glob.escape(x) for x in _strip_bases(real, bases)]))
        return ce, [x.casefold() for x in ce], False, tuple(dict.fromkeys(p.casefold() for p in p_forms))
    if o.common.is_glob(m):
        lit_segs, tail = _glob_split(o, m, "/")
        if tail and ".." in tail.split("/"):
            lit_segs, tail = _fold_glob_tail(o, "/", lit_segs, tail)
        lit = "/" + "/".join(lit_segs)
        lit_forms = _path_forms(o, lit)
        if tail:
            stripped = list(dict.fromkeys(x for p in lit_forms for x in _strip_glob_prefix(p, tail, bases)))
            if stripped:
                ce = stripped
            elif ".." in lit_segs:
                nl = os.path.normpath(lit)
                ce = [glob.escape(nl).rstrip("/") + "/" + tail] if _safe_real(o, lit) == _safe_real(o, nl) else []
            else:
                ce = [m]
            forms = tuple(dict.fromkeys((glob.escape(p).rstrip("/") + "/" + tail).casefold() for p in lit_forms))
            return ce, [x.casefold() for x in ce], True, forms
        has_dd = ".." in lit_segs
        rm = _safe_real(o, lit)
        p_forms = [rm] if has_dd else list(dict.fromkeys((os.path.normpath(lit), rm)))
        stripped = list(dict.fromkeys(glob.escape(x) for x in _strip_bases(rm, bases)))
        if stripped:
            ce = stripped
        elif has_dd:
            nl = os.path.normpath(lit)
            ce = ([nl] if not o.common.is_glob(nl) else [glob.escape(nl)]) if rm == _safe_real(o, nl) else []
        else:
            ce = [m]
        return ce, [x.casefold() for x in ce], False, tuple(dict.fromkeys(p.casefold() for p in p_forms))
    has_dd = ".." in m.split("/")
    rm = _safe_real(o, m)
    p_forms = [rm] if has_dd else list(dict.fromkeys((os.path.normpath(m), rm)))
    stripped = list(dict.fromkeys(glob.escape(x) for x in _strip_bases(rm, bases)))
    if stripped:
        ce = stripped
    elif has_dd:
        nm = os.path.normpath(m)
        ce = ([nm] if not o.common.is_glob(nm) else [glob.escape(nm)]) if rm == _safe_real(o, nm) else []
    else:
        ce = [m]
    return ce, [x.casefold() for x in ce], False, tuple(dict.fromkeys(p.casefold() for p in p_forms))


def logbook_confidential(o: Any, slug: str, logkey: str, reg: dict) -> bool:
    """True when logbook SLUG/LOGKEY belongs to any confidential scope in REG (registered, unregistered, alias, basename,
    case variant, symlink, cross-host path or glob); each confidential scope is checked separately. Refused on torn scopes."""
    repos, scopes = reg.get("repos") or {}, reg.get("scopes")
    if scopes is not None and not isinstance(scopes, dict):
        raise o.Refused("the registry's scopes do not read")
    conf_scopes = []
    for sn, sc in sorted((scopes or {}).items()):
        if not isinstance(sc, dict) or (sc.get("confidential") is not None and type(sc.get("confidential")) is not bool):
            raise o.Refused("scope %r does not read" % sn)
        if sc.get("confidential") is not True:
            continue
        ms = sc.get("repos")
        if ms is not None and not (isinstance(ms, list) and all(isinstance(m, str) for m in ms)):
            raise o.Refused("scope %r: `repos` does not read" % sn)
        conf_scopes.append((sn, sc, ms))
    if not conf_scopes:
        return False
    proj = str(o.common.PROJECTS)
    bases = list(dict.fromkeys((os.path.normpath(proj), _safe_real(o, proj))))
    aliases = [k for k, e in sorted(repos.items()) if isinstance(e, dict) and str(e.get("github") or "").casefold() == slug.casefold()]
    full_lows, expanded = set(), []
    for n in aliases + [logkey, slug]:
        if not n:
            continue
        if n.startswith("/"):
            full_lows.update(p.casefold() for p in _path_forms(o, n))
            rn = _safe_real(o, n)
            rels = [x for x in (_safe_key(o, n), _safe_key(o, rn), *_strip_bases(n, bases), *_strip_bases(rn, bases))
                    if x and not x.startswith("/")]
            if rels:
                expanded.extend(rels)
            else:
                expanded.append(n)
        else:
            expanded.append(n)
    seed_names = list(dict.fromkeys(f for n in expanded for f in (n, n.rsplit("/", 1)[-1]) if f))
    extra = []
    for name in seed_names:
        if name.startswith("/"):
            continue
        for base in bases:
            joined = os.path.join(base, name)
            nj, rj = os.path.normpath(joined), _safe_real(o, joined)
            full_lows.update(p.casefold() for p in _path_forms(o, joined))
            if rj != nj:
                extra.extend(x for x in (_safe_key(o, rj), *_strip_bases(rj, bases)) if x and not x.startswith("/"))
    names = list(dict.fromkeys(seed_names + [f for n in extra for f in (n, n.rsplit("/", 1)[-1]) if f]))
    conf_takes = getattr(o.common, "confidential_takes", None)
    for sn, sc, ms in conf_scopes:
        cross_entries, cross_low, m_checks = [], [], []
        for m in ms or ():
            if not m:
                continue
            ce, cl, is_g, m_forms = _scope_entry(o, m, bases)
            cross_entries.extend(ce)
            cross_low.extend(cl)
            m_checks.append((is_g, m_forms))
        sc_cross = dict(sc, repos=list(dict.fromkeys(cross_entries))) if isinstance(ms, list) else sc
        sc_low = dict(sc, repos=list(dict.fromkeys(cross_low))) if isinstance(ms, list) else sc
        for name in names:
            try:
                if o.common.scope_of_repo(name, reg={"scopes": {sn: sc_cross}, "repos": repos})[0] \
                        or o.common.scope_of_repo(name.casefold(), reg={"scopes": {sn: sc_low}, "repos": repos})[0] \
                        or (conf_takes is not None and (
                            conf_takes({"scopes": {sn: sc_cross}, "repos": repos}, name, o.common.PROJECTS)
                            or conf_takes({"scopes": {sn: sc_low}, "repos": repos}, name.casefold(), o.common.PROJECTS))):
                    return True
            except (TypeError, OSError, RuntimeError, ValueError) as e:
                raise o.Refused(str(e))
        for is_g, m_forms in m_checks:
            if any((fnmatch.fnmatchcase(p, mf) if is_g else p == mf) for p in full_lows for mf in m_forms):
                return True
    return False


def plan(o: Any, now: float, write: bool, read: bool = True) -> "tuple[Optional[Pass], str, str]":
    """(the pass, its lists read unless READ is False; the logbook's registry key; why it writes nothing), or o.Refused."""
    reg, torn = o.common.read_registry()
    if torn or (reg is not None and not isinstance(reg, dict)):
        raise o.Refused("the registry does not read")
    if reg is None:
        try:
            missing = o.common.repos_json() is not None or o.common.overlay_installed(dangling_too=True)
        except OSError:
            missing = True
        if missing:
            raise o.Refused("the registry does not read")
    reg = dict(reg or {})
    guarded = reg.get("guarded")
    if reg.get("repos") is not None and not isinstance(reg.get("repos"), dict) \
            or reg.get("scopes") is not None and not isinstance(reg.get("scopes"), dict) \
            or guarded is not None and not (isinstance(guarded, list) and all(isinstance(x, str) for x in guarded)):
        raise o.Refused("the registry does not read")
    reg["repos"] = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    try:
        slug, _ = ops_sweep.logbook(o, reg)
    except (TypeError, OSError, RuntimeError, ValueError) as e:
        raise o.Refused(str(e))
    if slug is None:
        return None, "", "off: no logbook configured"
    keys = [k for k, e in sorted(reg["repos"].items()) if isinstance(e, dict)
            and str(e.get("github") or "").casefold() == slug.casefold()] or [slug]
    logkey = keys[0]
    glines, gwhy = o.common.config_read("regatta/guarded")
    if gwhy:
        raise o.Refused("the guarded list does not read (%s)" % gwhy)
    if glines is None:
        try:
            gexists = os.path.lexists(o.common.CONFIG / "regatta" / "guarded")
            ov = o.common.overlay_installed(dangling_too=True)
        except OSError as e:
            raise o.Refused("the guarded list does not read (%s)" % e)
        if gexists or ov:
            raise o.Refused("the guarded list does not read")
    if logbook_confidential(o, slug, logkey, reg):
        return None, "", "off: a confidential scope's logbook is never aged"
    places = [o.place_of(k, reg) for k in keys]
    for place in places:
        if place != "ok" and place not in o.PLACE_GONE:
            raise o.Refused(place)
    if "in a confidential scope" in places:
        return None, "", "off: a confidential scope's logbook is never aged"
    logins, why = o.common.note_logins()
    if why:
        raise o.Refused(why)
    at, unarmed = armed(o)
    desk, desk_why = o.armed()
    stands = bool(at) and desk
    p = Pass(o, slug, logins, now, at, write and stands)
    p.report, p.stands, p.reg = not write, stands, reg
    if read and not p.read(logkey):
        raise Unfinished(p)
    return p, logkey, unarmed or ("" if desk else desk_why)


class Unfinished(Exception):
    """The comments go on past one pass's pages: its cursor is kept, and nothing is judged."""


def bound(o: Any, now: Optional[float] = None, write: bool = True) -> "tuple[list, list, str, int]":
    """(the counts, the rows, the summary, exit code) of one pass; WRITE False writes nothing, not even its own state."""
    now = time.time() if now is None else now
    try:
        p, _, why = plan(o, now, write)
        if p is None:
            return [], [], why, 0
    except Unfinished as e:
        if write:
            save_state(o, e.args[0].st)
        return [], [], "unread: the logbook's comments go on past %d pages; the next pass goes on, nothing judged" % (
            COMMENT_PAGES), 0
    except Exception as e:   # cq: broad-except a read or a malformed answer that fails changes nothing, and says so
        return [], [], "unread: %s; nothing changed" % ops_sweep.failed(o, e), 3
    stopped = ""
    try:
        counts = p.run()
    except Exception as e:   # cq: broad-except the acts before it stand and are logged; its counts are no reading
        counts, stopped = [], "stopped: %s; " % ops_sweep.failed(o, e)
    if write:
        if not stopped:
            quiet = {str(b.n) for b in p.open + p.closed if b.repo in p.unread}   # not judged this time: what was told of them stands
            unasked = {"%s:%s" % (n, PRUNED) for n in p.unasked}
            told = {k: 1 for k in p.st.get("wanted") or {} if k.split(":", 1)[0] in quiet or k in unasked}
            p.st["wanted"] = {} if p.write else dict(told, **p.wanted)
        save_state(o, p.st)
        ops_land.write_rows(log_file(o), p.rows)
        o.append_verdicts(counts)
    by = {}
    for r in p.rows:
        by[r["event"]] = by.get(r["event"], 0) + 1
    waits = sum(p.wanted.values()) if p.write else 0
    why = why or ("the arming was taken back while it ran" if p.off else "")
    return counts, p.rows, "%s%s%s%s" % (stopped, ", ".join("%d %s" % (k, w) for w, k in sorted(by.items())) or "nothing to do",
                                       "; %d wait for the next pass" % waits if waits else "", "; %s" % why if why else ""), \
        3 if stopped or p.fails or "unread" in by else 0


def line(r: dict) -> str:
    """One repo's counts as the report prints them (R15): what is unread says so."""
    return "%s: %d takeable live, bound %s · %d days: %d filed, %s fixed, %d forgotten · latent %d · held %d%s%s" % (
        r["bound_of"], r["live"], "unread" if r["bound"] is None else r["bound"], r["days"], r["filed"],
        "unread" if r["fixed"] is None else r["fixed"], r["forgotten"], r["latent"], r["held"],
        " · %d with no class" % r["unsorted"] if r["unsorted"] else "", " (%s)" % r["unread"] if r.get("unread") else "")


def say(counts: list, rows: list, summary: str, code: int, every: bool) -> int:
    for r in counts:
        print("ops bound: %s" % line(r))
    for r in rows if every else []:
        print("ops bound: #%d %s%s%s" % (r["number"], r["event"], " %s" % r["what"] if "what" in r else "",
                                         ": %s" % r["why"] if "why" in r else ""))
    print("ops bound: %s" % summary, file=sys.stderr if code else sys.stdout)
    return code


def run(o: Any, now: Optional[float] = None) -> int:
    """The ingest job's pass, where the desk is on (lighthouse/ops.json)."""
    cfg, why = o.ops_config()
    if cfg is None:
        if why:
            print("ops bound: %s" % why, file=sys.stderr)
        return 3 if why else 0
    return ops_sweep.hourly(o, "bound", BOUND_EVERY, lambda: say(*bound(o), every=False), now)


def undo(o: Any, day: str) -> int:
    """`--reopen DAY`: each bug the desk closed as expired or pruned on or after DAY, by its own marker or, where
    that comment never landed, the state's entry, open again. A close at another time than theirs, or one a person reopened
    since, is a person's."""
    since = o.epoch(day + "T00:00:00Z")
    if since is None:
        print("ops bound: --reopen takes a day, YYYY-MM-DD", file=sys.stderr)
        return 2
    path = o.common.LOG_DIR / "bound.lock"   # the hourly pass's own (ops_sweep.hourly): both write the state
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("ops bound: a pass is running; run it again once it ended", file=sys.stderr)
            return 3
        return undo_since(o, since)


def undo_since(o: Any, since: int) -> int:
    done = left = out = 0
    try:
        p, logkey, why = plan(o, time.time(), False, read=False)
        if p is None:
            print("ops bound: %s" % why)
            return 0
        seen, handled = verdicts(o, logkey), set()
        for label in (EXPIRED, PRUNED):
            for issue in o.gh_lines("repos/%s/issues?labels=bug,%s&per_page=100&state=closed&since=%s" % (
                    p.slug, label, quote(o.iso(since), safe=""))):
                if "pull_request" in issue or issue["number"] in handled:
                    continue
                b = bug(o, issue, seen.get(issue["number"]))
                if b.closed < since or b.reason != "not_planned":
                    continue
                if b.low & set(o.ALARM_KINDS) or (b.raw_repo is not None or not b.recur) and p.place(b.repo) != "ok":
                    out += 1   # out of the desk's reach since: never touched
                    handled.add(b.n)
                    continue
                marks = [o.epoch(at) or 0 for c in o.gh_lines(p.path(b.n) + "/comments?per_page=100") if p.mine(c)
                         for kind, at in MARK_RE.findall(str(c.get("body") or "")) if kind == label]
                marks.append(p.st[label].get(str(b.n)) or 0)
                at = max((at for at in marks if abs(at - b.closed) <= CLOSE_NEAR), default=0)
                if at and p.gh.reopened_at(p.slug, b.n) <= at:
                    handled.add(b.n)
                    if p.reopen(b):
                        left += 1
                    else:
                        done += 1
                        save_state(o, p.st)   # the next pass knows it was reopened, and when
    except o.Refused as e:
        print("ops bound: %d reopened, then stopped (%s); run it again for the rest" % (done, e), file=sys.stderr)
        return 3
    if out:
        print("ops bound: %d left closed: the desk may not touch their repo" % out)
    if left:
        print("ops bound: %d reopened, %d left closed as they changed while this ran; run it again for those" % (done, left),
              file=sys.stderr)
        return 3
    print("ops bound: %d reopened" % done)
    return 0


def cmd(o: Any, a: Any) -> int:
    if a.limit:
        try:
            n = read_limit(o, a.limit)
        except o.Refused as e:
            print("ops bound: %s" % e, file=sys.stderr)
            return 2
        print("off" if n is None else n)
        return 0
    if a.arm or a.off or a.check:
        return ops_land.switch(o, a, "ops bound", arm_file(o), lambda: armed(o), " --arm",
                               "armed: the desk moves bugs over the bound to latent, closes those unseen and the recurring ones whose key was "
                               "quiet for seven days, every clock from now, and those a model finds over by the commit that removed their file",
                               "off: the desk moves, closes and labels no bug for the bound")
    if a.reopen is not None:
        why = ops_land.owner_only(o, "ops bound --reopen %s" % a.reopen, "it reopens what the desk closed")
        if why:
            print("ops bound: refused: %s" % why, file=sys.stderr)
            return 2
        return undo(o, a.reopen)
    off, why = o.ops_host()
    if off:   # its clocks, verdicts and arming are that host's files: elsewhere the report would be wrong
        print("ops bound: the report reads the desk's own files, so it runs on its host alone: %s" % why, file=sys.stderr)
        return 2
    counts, rows, summary, code = bound(o, write=False)
    if a.json:
        print(json.dumps({"counts": counts, "rows": rows, "summary": summary}, sort_keys=True))
        return code
    return say(counts, rows, summary, code, every=True)


def digest(o: Any, every: list, since: float) -> dict:
    """The digest's part: each repo's last counts among the verdict log's rows EVERY, and the pass's events by name."""
    events: dict = {}
    for r in o.ops_s13._read_jsonl(log_file(o)):
        if o.num(r.get("ts")) and r["ts"] >= since and isinstance(r.get("event"), str):
            name = "would %s" % r.get("what") if r["event"] == "would" else r["event"]
            events[name] = events.get(name, 0) + 1
    return {"repos": {r["bound_of"]: r for r in every if r.get("event") == "bound" and r.get("bound_of")}, "events": events}


def add_parser(sub: Any) -> None:
    p = sub.add_parser("bound")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true", help="the counts and the moves as JSON; writes nothing")
    g.add_argument("--limit", choices=sorted(LIMITS), help="print one limit and read nothing else")
    g.add_argument("--arm", action="store_true", help="the owner's word, on the ops host: moves and closes are made")
    g.add_argument("--off", action="store_true", help="take the arming back")
    g.add_argument("--check", action="store_true", help="exit 0 armed, 3 not")
    g.add_argument("--reopen", metavar="DATE", help="reopen what the desk closed as expired or pruned since DATE, the owner's word")

"""helm issues pass — a job's queue lines and state under its step's or its day's issue (queue-issues S3 and S7 to S9).

The first pass arms its cursor at the moves log's tip with an empty issue map.
Later passes write one comment per job, with file/index markers and no mentions.
A job's issue carries its queue state as one label (the issue is read first, so a
person's labels stay), closes at its entry's end by the outcome the line says and
opens again at a re-put; its day's issue closes with its last job, by its state
alone. A state a refusal left is owed, and settled at the next pass's start.
A job whose put names steps (its brief's `Steps:` line) hangs from the first one's
issue; each of them takes the label of its newest job, never once it is closed. A
later put that names none follows its branch's steps, and one that names others moves
the job. A step closes by wharf's `Closes` line, else here once its doc on main reads
it done. GitHub's answers past 299 are three kinds: a limit or no answer ends the pass
(Stop; a limit's own time is kept, and no request goes out before it), a gone issue
is let go of while the repo still answers by name (Gone; a job's row stays without one,
so its steps still hear its lines, and its next put opens it anew), and a 422 is that write's
alone (Refused: a create's lines are counted, a state is tried for SETTLE_TRIES passes).
A create and a comment are recorded before they are sent, so one whose answer was lost
is found by its marker, never sent twice. The rebuild on a new host and the timer are
S10's. Until S5 the command refuses unattended callers and requires helm/issues-armed=yes.
"""
import copy
import datetime as dt
from collections import deque
import fcntl
import functools
import heapq
import html
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import struct
import subprocess
import sys
import time

import helmlib
import issues as home

WRITE_GAP = 1.0
HOUR_CONTENT_MAX = 400       # content-creating writes in any rolling hour (GitHub's limit is 500)
NOT_BEFORE_DEFAULT = 60      # the wait after a refusal that names none
COMMENT_LINES = 60           # lines in one comment: a catch-up's batch goes as several, each under GitHub's body size
SETTLE_TRIES = 10            # passes a state GitHub answers 422 is tried in, then it is left and counted
REMAKE_MAX = 2               # issues made anew for one day or step whose own keep going; then the last one's row stays
TOO_FAST_RE = re.compile(r"submitted too quickly|secondary rate|spammed", re.I)   # a 422 that asks for a wait, not a no
CACHED_CODE = 5              # == dispatch-queue's MOVES_CACHED: `moves --cached-code` read this host's last fetch
CLOCK_SKEW = 120   # how far apart two hosts' clocks may stand and an entry's lines still be put in the order written
ARM_LOOKBACK = 14 * 86400
# The arming dates itself from before its read, less this margin for the hosts' clock skew, so a line another host
# writes while the read runs, into a file the read missed, is pending rather than history.
ARM_SKEW = 120
LOOKBACK = 3 * 86400
PASS_MAX = 600
DOC_EVERY = 15 * 60   # the open steps' docs on main are read at most this often
SF = "America/Los_Angeles"
KINDS = {"build": "build", "finish": "landing"}
OUTCOME_OK = ("launched", "landed", "built", "merged", "done", "clean")
STATE_OF = {"queued": "queued", "transferring": "queued", "claimed": "claimed", "waiting": "claimed",
            "running": "running", "landing": "landing", "relayed": "stopped", "parked": "stopped"}
ENDED = ("ended", "done")
LANDER_PUTS = ("land", "no-handover")   # == dispatch-queue's LAND_PUT_CODES: the built parks whose landing the lander puts
# the two shapes dispatch-queue writes an outcome in: end_op's reason, and a finish's commit
END_WHY_RE = re.compile(r"^(?:its run ended|finished \S+ on \S+):\s*([\w-]+)")
FAILED_WHY = ("FAILED", "refused", "cancelled", "failed on every host", "failed on its host")
# ASCII: GitHub reads a non-ASCII letter before `@` as a word break, so `café@owner` is a mention there.
MENTION_RE = re.compile(r"(?<!\w)@(?=[A-Za-z0-9])", re.ASCII)
ISSUE_REF_RE = re.compile(r"(?<!&)#(?=\d)")
# GFM's extended email autolink (a name, `@`, a dotted domain; `mailto:` too) takes the `@` MENTION_RE leaves after a word character:
# cell() breaks every `@` before a domain's first character, so an address in a why is no mailto link either.
# Titles are plain text and do not autolink, so title_text() keeps quiet() alone.
EMAIL_AT_RE = re.compile(r"@(?=[A-Za-z0-9])", re.ASCII)
GH_REF_RE = re.compile(r"(?i)\b(gh)-(?=\d)", re.ASCII)   # `GH-12` is GitHub's other issue reference
# GitHub links `<owner>/<repo>/issues/<n>` (and a bare `/pull/<n>`) wherever it stands, scheme or no scheme.
ISSUE_PATH_RE = re.compile(r"(?i)\b((?:issues|pull)/)(?=\d)", re.ASCII)   # ASCII \b: GitHub's word test, as MENTION_RE's
ISSUE_URL_RE = re.compile(r"(?:(?:https?:)?//|(?<![\w.-])(?=www\.))(?:www\.)?github\.com\.?(?::\d*)?/+"
                          r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:issues|pull)/\d+)\b", re.I)
# GFM's extended autolinks start at a scheme's `://` or a bare `www.`; a zero-width space inside either keeps them
# from becoming links (`https:/\u200b/`, `www\u200b.` read the same). GitHub's own reference filter still links an issue
# path wherever it stands, so cell() breaks that path too (ISSUE_PATH_RE).
AUTOLINK_RE = re.compile(r"(?<=:/)(?=/)|(?<=www)(?=\.)", re.I)


class StateUnread(Exception):
    """A state file that exists but does not read: the pass writes nothing and never saves over it."""


class Stop(Exception):
    """The pass ends here: GitHub said no or did not answer. The cursor keeps what was not written."""


class Gone(Stop):
    """An issue no longer in the ships repo (deleted, transferred), while the repo itself still answers by its name."""


class Refused(Stop):
    """GitHub will not take one write as sent (a 422): that write's alone, the pass goes on."""


def _common():
    return helmlib._common()


def state_dir():
    d = os.environ.get("HELM_ISSUES_STATE")
    if d:
        return Path(d)
    try:
        return Path(_common().LOG_DIR) / "helm-issues"
    except (ImportError, AttributeError):
        return Path.home() / ".local" / "state" / "regatta" / "helm-issues"


def now():
    return time.time()


# ZoneInfo's whole failure family (traps-portable), as dispatch-rc catches it.
ZONE_ERRORS = (ImportError, LookupError, OSError, RuntimeError, ValueError, struct.error, AssertionError)


def sf_day(t):
    """The San Francisco day of epoch T (a `jobs-day` issue's), UTC's where the zone database is missing."""
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.fromtimestamp(t, ZoneInfo(SF)).strftime("%Y-%m-%d")
    except ZONE_ERRORS:   # no zone database (ZoneInfoNotFoundError is a KeyError) or a malformed TZif file
        return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d")


def sf_clock(t, form="%H:%M"):
    """Epoch T's time of day in San Francisco, UTC's (with a Z) where the zone database is missing."""
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.fromtimestamp(t, ZoneInfo(SF)).strftime(form)
    except ZONE_ERRORS:
        return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime(form + "Z")


def sf_time(t):
    return sf_clock(t, "%H:%M:%S")


def not_before(hdrs):
    """The time GitHub asks the next request to wait for: retry-after (seconds), else x-ratelimit-reset (an epoch)
    where nothing remains, else NOT_BEFORE_DEFAULT seconds from now. A header that does not read is as absent."""
    def number(key):
        try:
            return int(float(hdrs.get(key) or 0))
        except (TypeError, ValueError, OverflowError):
            return 0
    if number("retry-after") > 0:
        return int(now()) + number("retry-after")
    if number("x-ratelimit-reset") and str(hdrs.get("x-ratelimit-remaining", "0")).strip() == "0":
        return max(int(now()) + 1, number("x-ratelimit-reset"))
    return int(now()) + NOT_BEFORE_DEFAULT


def quiet(text):
    """TEXT with every `@word` broken, so nothing the writer posts is a mention (G4)."""
    return MENTION_RE.sub("@\u200b", str(text or ""))


def cell(text, n=200):
    """One line of free text from the queue (a why, a branch) as a comment shows it: no newline, no mention, and every
    issue reference (`#12`, `repo#12`) broken, so no queue text links an unrelated issue of the ships repo, nor puts an
    event on its timeline. The writer's own links to its issues are written outside cell()."""
    text = " ".join(html.unescape(str(text or "")).split())
    # Drop the URL scheme and separate host from path: plain URLs and Markdown targets
    # no longer link a GitHub issue or PR, while the reference remains readable.
    text = ISSUE_URL_RE.sub(r"github.com /\1", text)
    text = AUTOLINK_RE.sub("\u200b", text)
    text = ISSUE_PATH_RE.sub("\\1\u200b", text)
    text = GH_REF_RE.sub("\\1\u200b-", text)
    # Queue text is literal: entities, escaped destinations and reference-style links
    # must not introduce Markdown links or HTML anchors around a missed URL spelling.
    text = text.replace("&", "&amp;")   # do not decode a nested entity again when Markdown renders
    # A backtick too: an odd one in a why would pair with the next line's code span and flip every later line.
    text = re.sub(r"([\\\[\]<>`])", r"\\\1", text)
    return EMAIL_AT_RE.sub("@\u200b", ISSUE_REF_RE.sub("#\u200b", quiet(text)))[:n]


def title_text(text, n=200):
    """An issue title from queue text: GitHub shows a title as plain text, so cell()'s Markdown escapes would show
    as `&amp;` and `\\<`; a title still links `#12`, mentions and URLs, so those breaks stay."""
    text = " ".join(str(text or "").split())
    text = ISSUE_URL_RE.sub(r"github.com /\1", text)
    text = AUTOLINK_RE.sub("\u200b", text)
    text = ISSUE_PATH_RE.sub("\\1\u200b", text)
    text = GH_REF_RE.sub("\\1\u200b-", text)
    return ISSUE_REF_RE.sub("#\u200b", quiet(text))[:n]


def code(text, n=200):
    """One line of free text inside a code span, where GitHub links nothing: no newline, no backtick to close the span
    early, no mention (call()'s guard reads the whole body), and nothing else changed, so a branch copied from it is
    the branch."""
    return quiet(" ".join(str(text or "").split()).replace("`", "'"))[:n]


def key_line(kind, key):
    """An issue's own marker, its key through mark_key(), so quiet() leaves the marker as it is and no key ends it early;
    later marker readers (and wharf's `pr`, for a step) write and read it the same way."""
    return "<!-- helm-issues %s %s -->" % (kind, mark_key(key))


def mark_key(key):
    """KEY as a marker holds it: `%`, `@` and `>` percent-encoded, so no key is a mention or ends its HTML comment
    (a branch may hold `-->`)."""
    return str(key).replace("%", "%25").replace("@", "%40").replace(">", "%3E")


def fkey(line):
    """The cursor's key of LINE's file, `<day>/<host>`, the host as a word (a field no writer would make holds no
    mention and no space: what a comment's marker names stays a marker)."""
    return "%s/%s" % (line["day"], re.sub(r"[^A-Za-z0-9._-]", "_", str(line.get("host"))))


def mark(line):
    return "%s:%d" % (fkey(line), line["index"])


def moves_tag(marks):
    """The marker of a comment holding MARKS, {marker: uid}: the lines' places in the log, then a digest of their uids,
    since a line may take a lost one's place."""
    return "<!-- moves %s uids %s -->" % (" ".join(marks), hashlib.sha256(json.dumps(marks).encode()).hexdigest()[:12])


def uids(lines):
    """{marker: uid} of LINES: what passed() keeps of a line written."""
    return {mark(x): x.get("uid") for x in lines}


def step_keys(repo, line):
    """The step keys a put or held LINE of REPO names, `<repo>:<doc>#S<n>`, from its `steps` (["docs/x.md S3", …]), the
    path normalised as keel's and wharf's `pr` do: `./docs/x.md` is the same step, and so is the archived
    `docs/record/x.md` (doc_steps reads either)."""
    out = []
    for s in line["steps"] if isinstance(line.get("steps"), list) else ():
        doc, _, sid = str(s).rpartition(" ")
        key = "%s:%s#%s" % (repo, re.sub(r"^docs/record/(?=[^/]+$)", "docs/", posixpath.normpath(doc)), sid)
        if doc and re.fullmatch(r"S\d+", sid) and key not in out:
            out.append(key)
    return out


def step_parts(key):
    """(repo, doc, "S<n>") of a step's key."""
    repo, _, rest = key.partition(":")
    doc, _, sid = rest.rpartition("#")
    return repo, doc, sid


@functools.lru_cache(maxsize=1)
def keel():
    """keel's module, the peer that parses a plan, loaded once a process; None where it is missing or does not load."""
    path = helmlib.peer("keel")
    try:
        return _common().load_source("keel_issues", str(path)) if path else None
    except Exception:   # noqa: BLE001  # cq: broad-except a peer that does not load closes no step
        return None


def doc_steps(repo, doc):
    """{"S<n>": status word} of DOC's Action plan on REPO's main (origin's; the local one only where there is no origin's), by
    keel's own parser; {} where the checkout, the doc or keel does not read: such a step waits for its landing's keyword.
    A doc archived since its step was named reads under docs/record/."""
    root = helmlib.repo_dir(repo)
    if not (root and keel()):
        return {}
    main = _common().primary_branch(root)
    at, quiet = ["git", "-C", str(root)], dict(capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
    try:
        origin = subprocess.run(at + ["rev-parse", "-q", "--verify", "refs/remotes/origin/" + main], **quiet).returncode == 0
        for path in (doc, re.sub(r"^docs/(?=[^/]+$)", "docs/record/", doc)):
            r = subprocess.run(at + ["show", "%s:%s" % ("origin/" + main if origin else main, path)], **quiet)
            if r.returncode == 0:
                break
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}
    if r.returncode != 0:
        return {}
    try:
        return {x["id"]: x["status"] for x in keel().keel_parse(r.stdout.decode("utf-8", "replace").split("\n"))["steps"]}
    except Exception:   # noqa: BLE001  # cq: broad-except keel is a peer: a doc it cannot parse closes no step
        return {}


def read_moves(since):
    """([line], fresh) of the moves log from SINCE on (dispatch-queue's `moves --json`). Fresh is False where the queue's
    home did not answer and the lines are this host's last fetch (`--cached-code`'s exit 5)."""
    exe = os.environ.get("HELM_ISSUES_DQ") or helmlib.peer("dispatch-queue")
    if not exe:
        raise Stop("dispatch-queue is not installed here (wharf-runs)")
    try:
        r = subprocess.run([exe, "moves", "--json", "--cached-code", "--since", str(int(since))], capture_output=True, text=True,
                           timeout=180, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Stop("dispatch-queue moves: %s" % e.__class__.__name__)
    if r.returncode not in (0, CACHED_CODE):
        raise Stop("dispatch-queue moves exited %d: %s" % (r.returncode, (r.stderr.strip().splitlines() or [""])[-1][:160]))
    out = []
    for line in r.stdout.splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if not (isinstance(x, dict) and type(x.get("index")) is int and isinstance(x.get("day"), str)
                and isinstance(x.get("host"), str) and x["host"]):
            continue   # no file key: a host-less line would share `<day>/None` with every other such file
        if not well_formed(x):
            x = {"index": x["index"], "day": x["day"], "host": x["host"], "uid": x.get("uid"), "malformed": True}
        out.append(x)
    return out, r.returncode == 0


TEXT_FIELDS = ("move", "kind", "why", "action", "state", "held", "claimed_by", "priority", "repo", "branch",
               "was", "word", "outcome", "cls", "park_code", "road")


def well_formed(x):
    """Whether LINE's fields have the types the writer reads: a line from another version or a hand edit is
    skipped and counted, never a TypeError that stops every later pass on it (as dispatch-queue's moves_rows)."""
    at, ident, fields = x.get("at"), x.get("id"), x.get("fields")
    return (isinstance(x.get("move"), str) and x["move"]
            and type(at) in (int, float)
            and (ident is None or type(ident) in (str, int))
            and all(type(x.get(k)) in (str, int, type(None)) for k in ("next_id", "live_id"))
            and isinstance(x.get("proof") or {}, dict)
            and (fields is None or (isinstance(fields, list) and all(isinstance(f, str) for f in fields)))
            and all(x.get(k) is None or isinstance(x.get(k), str) for k in TEXT_FIELDS))


def end_verdict(line, kind):
    """(label, close) of a line that ends its entry, or None when it says too little to judge. The outcome is the
    line's own, else the one its why holds in END_WHY_RE's two shapes, never any other text: an outbox replay's
    `outbox of <host>` says nothing of how it ended."""
    why = str(line.get("why") or "")
    m = END_WHY_RE.match(why)
    out = str(line.get("outcome") or (m.group(1) if m else "")).lower()
    if out == "ended":
        # the ledger's settle before its outcome came (settled_class: no failure): the departure's verdict stands, and
        # a later finish-result refines it
        out = ""
        if not m and why != "its run ended":
            return None
    if line.get("cls") == "lost" or out in ("lost", "died") or why.startswith("its claude is gone"):
        return "lost", "not_planned"
    if out in OUTCOME_OK:
        return None, "completed"
    if out or why.startswith(FAILED_WHY):
        return "stopped", "not_planned"
    # the plain end of a run: a build's own, while a landing's says nothing until its finish-result (some 48 s later)
    return (None, "completed") if why == "its run ended" and kind != "finish" else None


def depart_state(line, kind, built):
    """job_state for a departure. Another job taking the key ends this one: a build is done where it ran to its end or
    was BUILT (its park, or its landing under the same entry), a landing never (its merge is its proof), nor is one
    that never ran. A landing's tombstone that says no outcome keeps the job as it is: its result is still to come."""
    road = (line.get("proof") or {}).get("road")
    if road == "transferred":
        return None, None   # a copy moved to its scope's store: a line only
    if line.get("state") in ENDED:
        # a line only: its own word said how it ended (a `done` one's always). But a built build is done whatever its
        # landing's tombstone said, bar a cancel. `superseded` here is any other job taking the key: no word on the work
        done = built and line.get("action") == "replaced" and line.get("state") == "ended" and road != "cancelled"
        return None, "completed" if done else None
    v = end_verdict(line, kind)
    if v:
        return v
    if line.get("action") == "tombstoned" and kind == "finish":
        return None, None
    if line.get("action") == "replaced" and (built or (kind != "finish" and line.get("state") == "running")):
        return None, "completed"
    return ("stopped" if line.get("state") in ("relayed", "parked") else None), "not_planned"


def job_state(line, kind, built=False):
    """(label, close) that LINE gives a job of KIND, its work BUILT or not: close is None, "completed" or "not_planned", and
    (None, None) keeps what the job has. A later word or set of an ended entry refines its close where it says how
    it ended; a held put and a set of other fields say nothing."""
    mv, st = line.get("move"), line.get("state")
    if mv == "depart":
        return depart_state(line, kind, built)
    if mv == "held":
        return None, None
    if st in ENDED:
        v = end_verdict(line, kind)
        if v or st != "done" or mv != "word":
            return v or (None, None)
        if line.get("road") in ("superseded", "cancelled") or line.get("word") == "cancel":
            return "stopped", "not_planned"   # superseded: its work never landed (its PR closed unmerged, its branch gone)
        return None, "completed"
    if mv == "set" and not (st == "parked" and line.get("park_code")):
        return None, None   # a park reclassed in place is judged as a park is
    now_ = STATE_OF.get(st)
    if (st == "parked" and line.get("built") and line.get("park_code") in LANDER_PUTS) or (now_ == "running" and kind == "finish"):
        now_ = "landing"   # a built park waits for its landing's put: no stop
    return now_, None


def person_labels(data, own=()):
    """The labels of an issue's read that are not the writer's: every name bar the state names and OWN. GitHub's PATCH
    replaces the whole label set, so each label write sends these back."""
    names = [x.get("name") for x in data.get("labels") or [] if isinstance(x, dict) and x.get("name")]
    # GitHub finds a label whatever its case, so a repo's own `Queued` is the writer's `queued`
    return [x for x in names if x.lower() not in home.STATE_NAMES and x.lower() not in own]


def line_text(line):
    """One comment line for a move: when (San Francisco), what, where, and the entry's short id."""
    mv, host = line.get("move"), cell(line.get("host"), 40)
    if mv == "put":
        what = "put · %s · %s · from %s" % (KINDS.get(line.get("kind"), cell(line.get("kind"), 20)),
                                            cell(line.get("priority") or "normal", 10), host)
    elif mv == "held":
        what = "held (%s) · from %s" % (cell(line.get("held"), 20), host)
    elif mv == "claim":
        what = "claimed · %s%s" % (cell(line.get("claimed_by") or host, 40), " · lease %d" % line["n"] if type(line.get("n")) is int and line["n"] else "")
    elif mv == "start":
        what = "running · %s" % host
    elif mv == "depart":
        what = "**%s** · by %s · was %s" % (cell(line.get("action"), 20), host, cell(line.get("state"), 20))
    elif mv == "set":
        what = "set %s · %s" % (", ".join(cell(f, 30) for f in (line.get("fields") or [])[:8]), host)
    else:
        what = "%s · %s" % (cell(line.get("state") or mv, 20), host)
    why = cell(line.get("why"))
    if why and mv not in ("put", "claim", "start"):
        what += " · " + why
    return "`%s` · %s · `%s`" % (sf_clock(line["at"]), what, code(line.get("id"), 6))


def queues(x):
    """X puts its entry in the queue: the line a claim of the same second comes after."""
    return bool(x.get("id")) and (x.get("move") == "put" or (x.get("move") == "word" and x.get("state") == "queued"))


def key_line_of(lines, own, took):
    """The position in LINES of the line that gave an entry the key, of its own lines' positions OWN: its put, or, for a
    held entry, which has none, the word written with TOOK, its predecessor's departure. None where neither is here."""
    for i in own:
        if lines[i].get("move") == "put":
            return i
    for i in own if took else ():
        if lines[i].get("move") == "word" and (lines[i].get("host"), lines[i]["at"]) == (took.get("host"), took["at"]):
            return i
    return None


def took_from(lines):
    """By entry: the `replaced` departure in LINES that handed it the key."""
    return {str(x["next_id"]): x for x in lines
            if x.get("move") == "depart" and x.get("action") == "replaced" and x.get("id") and x.get("next_id")}


def states_of(x):
    """(before, after): the state an entry's line X says the entry was in, None where it says nothing, and the one it
    leaves it in."""
    mv, st = x.get("move"), x.get("state")
    if mv == "put":
        return None, "queued"
    if mv == "claim":
        return "queued", st or "claimed"
    if mv == "depart":   # its state is the one it left; a tombstone's own word follows it
        return st, st if x.get("action") == "tombstoned" else None
    return x.get("was") or (st if mv == "set" else None), st


def entry_chain(lines, own, first, read=()):
    """The positions in LINES of one entry's lines, OWN, in the order the queue wrote them, or None where that cannot be
    said or the order they stand in explains them as well (a line may be missing): the files' lines merged, each file's own order kept, by what a line carries. A line of a lease (a claim's `n`)
    follows every line of the leases before it, and among the files' next lines the one whose `was` is the state the
    entry stands in goes first, the earliest stamped where several or none are; never one stamped over CLOCK_SKEW past
    another still waiting. READ is the entry's lines of earlier passes, ahead of all: the state it stood in. FIRST gave it the key."""
    rows = [(x["at"], 0, i, x) for i, x in enumerate(read)] + [(lines[i]["at"], 1, i, lines[i]) for i in own]
    files = {}
    for row in rows:
        files.setdefault(row[3].get("host"), []).append(row)
    files = [deque(sorted(f, key=lambda r: (str(r[3].get("day")), r[3]["index"]))) for f in files.values()]

    def lease(r):   # a job-less entry's lines carry none, or 0
        n = r[3].get("n" if r[3].get("move") == "claim" else "lease")
        return n if type(n) is int and n > 0 else None

    leases = {id(r): lease(r) for r in rows}

    def last(r):   # the word that made it done, and its replaced departure: after every other line of it
        x = r[3]
        return 2 if x.get("move") == "depart" and x.get("action") == "replaced" else int(x.get("state") == "done" and x.get("move") != "depart")

    def breaks(order):   # the lines that do not follow from those before them
        n, state, top = 0, None, 0
        for r in order:
            was, after = states_of(r[3])
            n += (None not in (was, state) and was != state) + ((leases[id(r)] or top) < top)
            state, top = after, max(top, leases[id(r)] or 0)
        return n

    out, state = [], None
    left = sorted(rows, key=lambda r: r[:3])
    stands = sorted(rows, key=lambda r: (r[1], r[0], r[2]) if not r[1] else (1, r[2]))
    while left:
        heads = [f[0] for f in files if f]
        heads = [r for r in heads if not r[1]] or heads
        start = [r for r in heads if r[1] and r[2] == first and not out]
        low = min((leases[id(r)] for r in left if leases[id(r)]), default=None)
        end = min(last(r) for r in left)
        can = start or [r for r in heads if last(r) == end and r[0] <= left[0][0] + CLOCK_SKEW
                        and (leases[id(r)] or low) == low]
        if not can:
            return None
        fits = [r for r in can if state is not None and states_of(r[3])[0] in (None, state)]
        row = min(fits or can, key=lambda r: r[:3])
        for f in files:
            if f and f[0] is row:
                f.popleft()
        left.remove(row)
        state = states_of(row[3])[1]
        out.append(row)
    return [r[2] for r in out if r[1]] if breaks(out) < breaks(stands) else None


def in_turn(lines, took=None, read=None):
    """LINES, one job's, with each entry's in the order the queue wrote them, whatever clock stamped them (two hosts in
    one second, or one's clock off): the line that gave it the key first, the word that made it done after its others (a
    done entry never goes live again), its `replaced` departure last, and that departure before any line of the next
    entry of the job; its other lines as entry_chain merges them, READ being the lines of earlier passes by entry. TOOK is
    took_from() of every job's lines, since a landing may hold the key between two builds. All else keeps its place, and
    so does every line where these contradict. A `held` line is before its entry has the key, and is not one of them.
    One limit: nothing links an entry removed with no `next_id` (one with no job_id) to its re-put, so a re-put stamped
    before the first put, both read in one pass, folds before it."""
    took = took_from(lines) if took is None else took
    own, left = {}, {}   # by entry: its lines, its replaced departure
    for i, x in enumerate(lines):
        if not x.get("id") or x.get("move") == "held":
            continue
        own.setdefault(str(x["id"]), []).append(i)
        if x.get("move") == "depart" and x.get("action") == "replaced" and x.get("next_id"):
            left[str(x["id"])] = i
    pairs, chained = [], []
    for eid, mine in own.items():
        by, seen = took.get(eid), {eid}
        first = key_line_of(lines, mine, by)
        while by and str(by["id"]) not in left and str(by["id"]) not in seen:   # past another job's entries
            seen.add(str(by["id"]))
            by = took.get(str(by["id"]))
        prev = left.get(str(by["id"])) if by else None
        pairs += [(a, i) for i in mine for a in (first, prev) if a is not None]
        live = [i for i in mine if lines[i].get("move") != "depart" and lines[i].get("state") != "done"]
        pairs += [(i, d) for d in mine if d != first and lines[d].get("move") == "word" and lines[d].get("state") == "done"
                  for i in live]
        if eid in left:
            pairs += [(i, left[eid]) for i in mine]
        chain = entry_chain(lines, mine, first, (read or {}).get(eid, ())) or []
        chained += zip(chain, chain[1:])
    return in_pairs(lines, pairs + chained) or in_pairs(lines, pairs) or lines


def in_pairs(lines, pairs):
    """LINES with the first of each of PAIRS, positions in it, ahead of the second and all else in its place; None where
    the pairs contradict."""
    then, waits = [set() for _ in lines], [0] * len(lines)
    for a, i in pairs:
        if a != i and i not in then[a]:
            then[a].add(i)
            waits[i] += 1
    ready = [i for i, n in enumerate(waits) if not n]
    out = []
    while ready:
        i = heapq.heappop(ready)
        out.append(lines[i])
        for k in then[i]:
            waits[k] -= 1
            if not waits[k]:
                heapq.heappush(ready, k)
    return out if len(out) == len(lines) else None


def in_order(lines, took=None, read=None):
    """Merge files by time, preserving each file's index order. A cross-host claim waits
    for the put or the word that queued its entry in the same second, including any file
    lines preceding it, and each entry's lines then stand in turn (in_turn, which reads TOOK and READ)."""
    files = {}
    for pos, x in enumerate(lines):
        files.setdefault(fkey(x), []).append((pos, x))
    files = {k: deque(sorted(rows, key=lambda row: row[1]["index"])) for k, rows in files.items()}
    puts = {}
    for x in lines:
        if queues(x):
            puts.setdefault((x["at"], x["id"]), []).append(fkey(x))
    out = []
    while files:
        ready = []
        for k, rows in files.items():
            _, x = rows[0]
            if x.get("move") != "claim" or set(puts.get((x["at"], x.get("id")), ())) <= {k}:
                ready.append(rows[0])
        # Contradictory cross-host claims must never override file order or stall the merge.
        if not ready:
            ready = [rows[0] for rows in files.values()]
        _, x = min(ready, key=lambda row: (row[1]["at"], row[0]))
        out.append(x)
        k = fkey(x)
        files[k].popleft()
        if not files[k]:
            del files[k]
        if queues(x):
            puts[(x["at"], x["id"])].remove(k)
    return in_turn(out, took, read)


class Writer:
    def __init__(self, repo, tok, registry, out=print):
        self.repo, self.tok, self.out = repo, tok, out
        self.registry, self.guards = registry, {}
        self.dir = state_dir()
        self.path = self.dir / "state.json"
        self.st = self.load()
        self.last_write = None
        self.started = now()
        self.since = self.st and dt.datetime.fromtimestamp(read_since(self.st), dt.timezone.utc).strftime("%Y-%m-%d")
        self.counts = {"lines": 0, "writes": 0, "content": 0, "unknown": 0, "guarded": 0, "skipped": 0, "refused": 0}
        self.tried = set()   # the rows whose state a 422 refused in this pass: one try counted a pass

    STATE_TYPES = {"cursor": dict, "sent": list, "jobs": dict, "days": dict, "ids": dict, "steps": dict,
                   "branch_steps": dict, "checked": (int, float), "armed_at": (int, float), "armed_files": list,
                   "uids": dict, "content": list, "creating": dict, "pending": (dict, type(None)), "not_before": (int, float), "asked": (int, float), "lost": dict, "displaced": dict}
    # what a state written before S8 (the first three) or S9 lacks, and an arming starts with
    EMPTY = {"steps": {}, "branch_steps": {}, "checked": 0,
             "uids": {}, "content": [], "creating": {}, "pending": None, "not_before": 0, "asked": 0, "lost": {}, "displaced": {}}

    def load(self):
        """None (arm afresh) only for no state file, or one for another ships repo (S10's re-arm). A file that exists
        but does not read raises StateUnread: re-arming over it would drop its pending lines and open a second issue
        for a day it already has."""
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError, RecursionError) as e:
            raise StateUnread("%s: %s" % (self.path, e.__class__.__name__))
        if not isinstance(d, dict) or d.get("v") != 2:
            raise StateUnread("%s: not a v2 state" % self.path)
        repo = d.get("repo")
        if not (isinstance(repo, str) and repo):   # no repo names no other ships repo: not S10's re-arm
            raise StateUnread("%s: repo does not read" % self.path)
        if repo != self.repo:
            return None
        d = dict(copy.deepcopy(self.EMPTY), **d)
        bad = [k for k, t in self.STATE_TYPES.items() if not isinstance(d.get(k), t) or isinstance(d.get(k), bool)]
        if bad:
            raise StateUnread("%s: %s do not read" % (self.path, ", ".join(bad)))
        return d

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.st, sort_keys=True, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def wait_gap(self):
        """The rest of the second a write keeps from the one before it, waited out."""
        if self.last_write is not None:
            gap = WRITE_GAP - (now() - self.last_write)
            if gap > 0:
                time.sleep(min(gap, WRITE_GAP))   # a clock stepped back never stretches the gap
            self.last_write = None

    def call(self, method, path, body=None, content=False, again=False):
        """One REST call, a write waiting one second after the last (wait_gap). A 403, a 429 or a 422 that says too fast
        keeps the time GitHub asks to wait for and ends the pass; no answer, or any other past 299, ends it too, bar two:
        an issue that is not there raises Gone, once the repo itself answers (and a 404, which may pass, came twice:
        AGAIN), and a write's 422 raises Refused."""
        write = method != "GET"
        if write:
            for text in (body or {}).get("body"), (body or {}).get("title"):
                if text and MENTION_RE.search(text):
                    raise Stop("refused to post a mention")
            self.wait_gap()
        if content:   # counted as sent: GitHub counts one whose answer is lost
            self.st["content"].append(int(now()))
        st, data, hdrs = home.rest(method, path, body, tok=self.tok)
        if write:
            self.last_write = now()
        said = "GitHub answered %s to %s %s" % (st or "nothing", method, path.split("?")[0])
        if st in (403, 429) or (st == 422 and TOO_FAST_RE.search(json.dumps(data))):
            self.st["not_before"], self.st["asked"] = not_before(hdrs or {}), int(now())
            raise Stop("%s; no request before %s" % (said, sf_time(self.st["not_before"])))
        if st in (301, 404, 410) and re.search(r"/issues/\d+(/|$)", path.split("?")[0]):
            self.repo_answers()
            if st == 404 and not again:
                return self.call(method, path, body, content, again=True)
            raise Gone(said)
        if st == 422 and write:
            raise Refused(said)
        if not 200 <= st < 300:
            raise Stop(said)
        if write:
            self.counts["writes"] += 1
            self.counts["content"] += int(content)
        return st, data

    def repo_answers(self):
        """Stop unless the ships repo answers under its own name, its issues on and open to this account: a repo renamed,
        out of the account's sight, or with its issues or the account's write access off answers 301, 404 or 410 for
        every issue, and none of them is gone."""
        path = "/repos/%s" % self.repo
        data = self.call("GET", path)[1]
        data = data if isinstance(data, dict) else {}
        may = data.get("permissions")
        if (str(data.get("full_name") or "").lower() != self.repo.lower() or data.get("has_issues") is False
                or (isinstance(may, dict) and not (may.get("push") or may.get("triage")))):
            raise Stop("%s does not answer under that name with its issues open to this account" % self.repo)

    def room(self):
        """Stop where the rolling hour holds HOUR_CONTENT_MAX content-creating writes: asked before one is recorded as sent."""
        # one stamped by a clock that ran ahead counts as sent now
        self.st["content"] = [min(t, int(now())) for t in self.st["content"] if now() - t < 3600]
        if len(self.st["content"]) >= HOUR_CONTENT_MAX:
            raise Stop("%d content-creating writes in the last hour; the rest wait" % len(self.st["content"]))

    def read_issue(self, n):
        """Issue N as GitHub holds it now, read past the write gap."""
        path = "/repos/%s/issues/%d" % (self.repo, n)
        self.wait_gap()
        return self.need(*self.call("GET", path), "reading %s" % path)

    def give_up(self, row, what, key="tries"):
        """GitHub answered 422 to WHAT, a state ROW is owed: True once SETTLE_TRIES passes met it, and it is left and
        counted; until then it stays owed. Another state is counted afresh; KEY holds the count, one for each write a
        row can owe at once."""
        was, n = row.get(key) or [None, 0]
        if was != what:
            n = 0
        elif (id(row), key) in self.tried:
            return False
        self.tried.add((id(row), key))
        row[key] = [what, n + 1]
        if n + 1 < SETTLE_TRIES:
            return False
        del row[key]
        self.counts["refused"] += 1
        return True

    def need(self, st, data, what):
        if not 200 <= st < 300 or not isinstance(data, dict) or not data.get("number") or not data.get("id"):
            raise Stop("%s: GitHub answered no issue identity (%s)" % (what, st))
        return data

    def create(self, kind, key, title, body, labels):
        """{n, id} of a new issue for KIND's KEY. `creating` names it before it is sent and until the caller's save: one
        GitHub made though its answer or that save was lost is found by its marker, never made twice."""
        mine, creating = "%s:%s" % (kind, key), self.st["creating"]
        hit = self.find_marker(kind, key) if mine in creating else None
        if not hit:
            self.room()
            creating[mine] = int(now())
            self.save()
            try:
                st, data = self.call("POST", "/repos/%s/issues" % self.repo,
                                     {"title": title_text(title), "body": quiet(body), "labels": list(labels)}, content=True)
            except Refused:
                del creating[mine]   # said no, so none was made
                raise
            hit = self.need(st, data, "opening an issue")
        del creating[mine]
        return {"n": hit["number"], "id": hit["id"]}

    def find_marker(self, kind, key):
        """The newest issue labelled KIND whose body holds KEY's marker, among the last thousand, or None."""
        tag = key_line(kind, key)
        for page in range(1, 11):
            data = self.listed("/repos/%s/issues?state=all&sort=created&direction=desc&labels=%s&per_page=100&page=%d" % (self.repo, kind, page))
            for it in data:
                if isinstance(it, dict) and tag in str(it.get("body") or "") and "pull_request" not in it and it.get("number") and it.get("id"):
                    return it
            if len(data) < 100:
                break
        return None

    def listed(self, path):
        data = self.call("GET", path)[1]
        if not isinstance(data, list):   # never read as an empty one: what it holds would be sent again
            raise Stop("GitHub answered no list to GET %s" % path.split("?")[0])
        return data

    def comment(self, n, text, tag, **owner):
        """TEXT on issue N, ending in TAG. `pending` names it, with OWNER (recover's), before it is sent and until the
        caller's save after it, so one whose answer or save was lost is found by its tag, never sent twice."""
        self.room()
        self.st["pending"] = dict(owner, n=n, tag=tag)
        self.save()
        try:
            self.call("POST", "/repos/%s/issues/%d/comments" % (self.repo, n), {"body": text + "\n" + tag}, content=True)
        except (Gone, Refused):
            self.st["pending"] = None   # said no, so nothing was posted
            raise
        self.st["pending"] = None

    def recover(self):
        """A comment an earlier pass sent and never knew the end of: where its tag stands on the issue its lines are
        written (or its step's close is said); else the job goes back to the entry it was at, and its lines come again.
        `back`: until they do, the job's steps wait for their labels too, since it still hangs from its old ones."""
        p = self.st["pending"]
        if not p:
            return
        found = False
        try:
            for page in range(1, 101):
                data = self.listed("/repos/%s/issues/%d/comments?per_page=100&page=%d" % (self.repo, p["n"], page))
                found = any(p["tag"] in str(c.get("body") or "") for c in data if isinstance(c, dict))
                if found or len(data) < 100:
                    break
        except Gone:
            pass
        j, s = self.st["jobs"].get(p.get("job")), self.st["steps"].get(p.get("step"))
        if found and s:
            s.pop("say", None)
        elif found and j:
            self.wrote(j, p["lines"])
        elif j:
            j.update(p["before"], back=True)
        self.st["pending"] = None
        self.save()

    def passed(self, marks):
        """MARKS, {marker: uid}, written or passed by. A lost line's index goes to the next line of its file, and only
        the uid tells the two apart; `displaced` keeps the lost one's, by file, since it may come back at another."""
        self.st["sent"].extend(marks)
        for m, u in marks.items():
            was = self.st["uids"].get(m)
            if was not in (None, u):
                self.st["displaced"].setdefault(m.rpartition(":")[0], []).append(was)
        self.st["uids"].update({m: u for m, u in marks.items() if isinstance(u, str)})

    def wrote(self, j, marks):
        """A comment holding MARKS stands on job J's issue."""
        self.passed(marks)
        self.took_key(j)   # only now: a comment that did not land folds again
        self.counts["lines"] += len(marks)

    def refuse(self, lines):
        """LINES GitHub will not take: counted, never sent again."""
        self.counts["refused"] += len(lines)
        self.passed(uids(lines))

    def lose(self, rows, key):
        """Day or step KEY's issue is gone: its row leaves ROWS (the map's days or steps), to be made anew at its next
        use, REMAKE_MAX times in all. After that the row stays on the last one's number and this is False: an issue
        that goes each time it is made is not made without end, and one a passing 404 hid is found again."""
        n = self.st["lost"].get(key, 0)
        if n >= REMAKE_MAX:
            return False
        self.st["lost"][key] = n + 1
        del rows[key]
        return True

    def hang(self, parent, child_id, moved=False):
        """CHILD a sub-issue of PARENT; MOVED takes it from the parent it hangs from. A 422 reads as hung (it hangs there
        already, its answer lost; or GitHub's 100 sub-issues are full), and so does an issue that is gone: a parent leaves
        the map here, to be made anew at its next use, and a child's own next write meets it."""
        body = {"sub_issue_id": child_id}
        if moved:
            body["replace_parent"] = True
        try:
            self.call("POST", "/repos/%s/issues/%d/sub_issues" % (self.repo, parent), body)
        except Refused:
            pass
        except Gone:
            try:
                self.read_issue(parent)
            except Gone:
                for rows in self.st["days"], self.st["steps"]:
                    for k in [k for k, row in rows.items() if row["n"] == parent]:
                        self.lose(rows, k)
        return True

    def astray(self, j):
        """Whether J is open, or owed that, and hangs from an issue that was gone: its step's or its day's is made anew,
        or still to be (not by a job left `alone`, which waits for another's or for its own next put). A closed job
        stays as it was until its next put."""
        steps, day = j.get("steps"), j.get("day")
        if not (j["n"] and (steps or day)) or not (j.get("owed") or [j.get("open", True)])[0]:
            return False
        row = self.st["steps"].get(steps[0]) if steps else self.st["days"].get(day)
        return not j.get("alone") if row is None else row["n"] != j["parent"]

    def rehome(self, j):
        """J, astray, hangs from its parent's new issue, which its body names then. A new step's label is its newest
        job's. Where GitHub will not open that issue the job is left `alone` and asks for it no more."""
        try:
            row = self.step_issue(j["steps"][0]) if j.get("steps") else self.day_issue(j["day"])
            j.update(parent=row["n"], hung=False, moved=True)
            j.pop("alone", None)
            if j.get("steps"):
                j["left"] = sorted({*(j.get("left") or []), j["steps"][0]})
        except Refused:
            self.counts["refused"] += 1
            j["alone"] = True
        self.save()

    def set_issue(self, n, open_=None, reason=None, labels=None, text=None):
        """Issue N's state, label set and body TEXT, each sent only where given."""
        body = {} if text is None else {"body": quiet(text)}
        if open_ is not None:
            body["state"] = "open" if open_ else "closed"
            if not open_:
                body["state_reason"] = reason or "completed"
        if labels is not None:
            body["labels"] = labels
        self.call("PATCH", "/repos/%s/issues/%d" % (self.repo, n), body)

    def day_issue(self, day):
        d = self.st["days"].get(day)
        if d and not d.get("open", True):   # its state alone: a label set here would drop a person's labels
            try:
                self.set_issue(d["n"], open_=True)
                d["open"] = True
            except Refused:
                pass   # day_follow opens it, its tries counted there
            except Gone:
                if self.lose(self.st["days"], day):
                    d = None
                else:
                    d["open"] = True   # as day_follow leaves it
            self.save()
        if d:
            return d
        body = "Jobs of %s (San Francisco) that implement no step: each is a sub-issue here.\n\n%s" % (day, key_line("jobs-day", day))
        d = dict(self.create("jobs-day", day, "Jobs %s" % day, body, ["jobs-day"]), open=True)
        self.st["days"][day] = d
        self.save()
        return d

    def step_issue(self, key):
        """KEY's row in the map, its issue made at the first put naming it."""
        s = self.st["steps"].get(key)
        if s is None:
            repo, doc, sid = step_parts(key)
            # the `Key:` line is what wharf's `pr ready` searches for; the marker is what it matches
            body = "Step %s of `%s` in `%s`. Its jobs are its sub-issues.\n\nKey: `%s`\n%s" % (
                sid, code(doc), code(repo, 100), code(key, 400), key_line("step", key))
            s = dict(self.create("step", key, "Step %s of %s (%s)" % (sid, doc, repo), body, ["step", "planned"]),
                     open=True, state="planned", newest=None, newest_at=0)
            self.st["steps"][key] = s
            if key in self.st["lost"]:   # made anew: each body that names the old number is written again
                for j in self.st["jobs"].values():
                    if j["n"] and key in (j.get("steps") or []):
                        j["moved"] = True
            self.save()
        return s

    def arm(self, rows):
        """Start at the tip with an empty issue map; remember puts only to identify later lines."""
        cursor = {}
        for x in rows:
            k = fkey(x)
            cursor[k] = max(cursor.get(k, 0), x["index"] + 1)
        self.st = {"v": 2, "repo": self.repo, "armed_at": int(self.started) - ARM_SKEW, "cursor": cursor,
                   "armed_files": sorted(cursor), "sent": [], "jobs": {}, "days": {}, "ids": {}, **copy.deepcopy(self.EMPTY)}
        ordered = in_order([x for x in rows if not x.get("malformed")])
        self.learn_all(ordered)
        for x in ordered:   # once every put and held put is learned: a departure comes before the put it makes room for
            self.key_taken(x)

    def learn_all(self, lines):
        """LINES learned until none names a new entry: one stamped before the line that makes its live entry known (a
        chained hand-over, another host's clock) is learned the next time round."""
        known = -1
        while known != len(self.st["ids"]):
            known = len(self.st["ids"])
            for x in lines:
                self.learn(x)

    def learn(self, x):
        """The job of a line that names a new entry: a put; a held put (the ledger's waiting --next or --replace),
        whose own id becomes the entry's when the live job yields; a replaced departure, whose next entry, with no
        held line and no put of its own (a resume answered while the run lives), goes on as the same job."""
        ids = self.st["ids"]
        if x.get("move") == "held":
            live = self.job_known(x)
            if live and x.get("id"):
                rec = {"job": "%s|%s" % (live.rpartition("|")[0], x.get("kind") or "build"), "at": x.get("at") or 0, "held": True}
                took = (ids.get(str(x["id"])) or {}).get("took")
                if took:   # its predecessor's departure sorted first
                    rec["took"] = took
                self.keep_steps(rec, x)
                ids[str(x["id"])] = rec
            return live
        if self.replaced(x):
            job = self.job_known(x)
            if job:
                rec = ids.setdefault(str(x["next_id"]), {"job": job, "at": x.get("at") or 0})
                rec["took"] = [x.get("host"), x.get("at")]
                old = ids.get(str(x["id"])) or {}
                # the predecessor's own rank: a held one's from when it took the key, a bumped one's as bumped
                rec["after"] = self.put_at(x["id"], max(old.get("at") or 0, (old.get("took") or [0, 0])[1] or 0))
            return job
        if x.get("move") != "put" or not x.get("id"):
            return None
        repo, branch, kind = x.get("repo"), x.get("branch"), x.get("kind") or "build"
        if not (repo and branch):
            return None
        job = "%s|%s|%s" % (repo, branch, kind)
        rec = {"job": job, "at": x.get("at") or 0}
        self.keep_steps(rec, x)
        ids[str(x["id"])] = rec
        return job

    def keep_steps(self, rec, x):
        """The steps line X names, on its entry's new record REC, and those the entry follows already, where an earlier
        pass read the same line: key_taken judges an entry once."""
        old, named = self.st["ids"].get(str(x["id"])) or {}, step_keys(rec["job"].split("|", 1)[0], x)
        if named:
            rec["named"] = named
        if "after" in old:
            rec["after"] = old["after"]
        if "steps" in old and old.get("named") == rec.get("named"):
            rec["steps"] = old["steps"]

    def key_taken(self, x):
        """The steps the entry follows that takes the key at line X: those its put or held put named, which are its
        branch's from here on, else its branch's as they stand. Kept on the entry, and judged once: neither a line read
        again after a refusal nor a later put moves it, save one that followed none, by an older put read after it. A held put's switch nothing until it takes the key."""
        mv, ids = x.get("move"), self.st["ids"]
        eid = str((x["next_id"] if self.replaced(x) else x.get("id")) or "")
        if self.replaced(x):
            rec = ids.get(eid)
            if not rec or rec["job"].rpartition("|")[0] != (self.job_known(x) or "").rpartition("|")[0]:
                return   # another branch's entry: its own line is judged among that branch's
        else:
            rec = ids.get(eid)
            if not rec or mv != "put" and not (rec.get("held") and mv not in ("held", "depart") and STATE_OF.get(x.get("state"))):
                return
        if "steps" not in rec:
            branch = rec["job"].rpartition("|")[0]
            last = self.st["branch_steps"].get(branch) or {}
            if rec.get("named") and x["at"] >= last.get("at", 0) - CLOCK_SKEW:   # not a line that came passes late
                self.st["branch_steps"][branch] = {"steps": rec["named"], "at": x["at"]}
                since = self.put_at(eid, x["at"])
                for rid, r in ids.items():   # judged before this older put was read, so it followed no step
                    if r.get("steps") == [] and r["job"].rpartition("|")[0] == branch and self.put_at(rid, r["at"]) >= since:
                        r["steps"] = list(rec["named"])
            rec["steps"] = list((self.st["branch_steps"].get(branch) or {}).get("steps") or [])

    @staticmethod
    def replaced(x):
        return x.get("move") == "depart" and x.get("action") == "replaced" and bool(x.get("next_id"))

    def job_of(self, x):
        return self.learn(x) if x.get("move") in ("put", "held") or self.replaced(x) else self.job_known(x)

    def job_known(self, x):
        """X's job as the lines learned so far say it (a held line's is its live entry's), or None."""
        eid = x.get("live_id") if x.get("move") == "held" else x.get("id")
        return (self.st["ids"].get(str(eid or "")) or {}).get("job")

    def entry(self, x, kind):
        """(kind, built) of X's entry: its kind as its last claim said it, else KIND, its job's (a build's built settle
        makes the same entry its landing with no put, dispatch-queue's ledger_to_finish, and the next claim names the
        kind); built once its build settled so, or its run ended with no word and parked for its landing (`land`), until
        it is claimed as a build again. A settle that hands the key on says the outcome of the entry it ended under the
        next one's id, in the same write: that is not the next one's. A park its own review gate declined (`fixable`) is
        unfinished work, whatever its settle said."""
        rec = self.st["ids"].get(str(x.get("id") or ""), {})
        if x.get("move") == "claim" and x.get("kind"):
            rec["kind"] = x["kind"]
            if x["kind"] == "build":
                rec.pop("built", None)
        kind = rec.get("kind") or kind
        if x.get("move") == "word" and rec.get("took") != [x.get("host"), x.get("at")] and (
                x.get("built") or x.get("outcome") == "built" or (kind != "finish" and x.get("park_code") == "land")):
            rec["built"] = True
        if x.get("fixable"):
            rec.pop("built", None)
        return kind, bool(rec.get("built") or (x.get("move") == "depart" and x.get("built")))

    def guarded(self, job):
        repo = job.split("|", 1)[0]
        if repo not in self.guards:   # one judgement a pass: the registry is this pass's snapshot
            self.guards[repo] = self.judge_guard(repo)
        return self.guards[repo] is not False

    def judge_guard(self, repo):
        """True, False, or None where the guard could not judge REPO (its text is hidden all the same)."""
        try:
            # The registry's `guarded` list, from the same snapshot: helmlib's include_scopes=False road reads only
            # `regatta/guarded`, and main's logbook card skips a repo either list names.
            names = _common().guarded_names(self.registry)
            parts = {p.casefold() for p in re.split(r"[\\/]+", repo) if p}
            return bool(parts & names
                        or _common().confidential_takes(self.registry, repo)
                        or helmlib.guarded(repo, include_scopes=False))
        except Exception:   # noqa: BLE001  # cq: broad-except a guard that cannot judge fails closed
            return None

    def advance(self, rows):
        """Advance each file past contiguous sent lines; keep sent markers beyond a gap."""
        sent, cursor, old = set(self.st["sent"]), self.st["cursor"], self.st["uids"]
        at, by = uids(rows), {}
        for x in rows:
            by.setdefault(fkey(x), []).append(x["index"])
        for k, idx in by.items():
            c = cursor.get(k, 0)
            for i in sorted(idx):
                if i < c:
                    continue
                if i != c or "%s:%d" % (k, i) not in sent:
                    break
                c += 1
            cursor[k] = c

        def below(m):
            k, _, i = m.rpartition(":")
            return int(i) < cursor.get(k, 0)
        # the days this pass reads alone (read_since, whatever files stand now: one missing may come back): an older line
        # is never read again, while one lost from a day in reach leaves its place to the next line there. A line the
        # arming passed, or a state from before S9, takes the uid that stands there now. A pass that read nothing prunes
        # nothing: its clock may be days ahead
        first = min([self.since, *(k.partition("/")[0] for k in by)]) if by else ""
        self.st["uids"] = {m: u for m, u in old.items() if m.partition("/")[0] >= first}
        self.st["uids"].update({m: u for m, u in at.items() if m not in old and isinstance(u, str) and below(m)})
        self.st["displaced"] = {k: sorted(set(us)) for k, us in self.st["displaced"].items() if k.partition("/")[0] >= first}
        self.st["sent"] = sorted(m for m in sent if not below(m))

    def pending_rows(self, rows):
        sent = set(self.st["sent"])
        out, known = [], {(m.rpartition(":")[0], u) for m, u in self.st["uids"].items()}
        known |= {(k, u) for k, us in self.st["displaced"].items() for u in us}
        for x in rows:
            k, was = fkey(x), self.st["uids"].get(mark(x))
            if isinstance(x.get("uid"), str) and was != x["uid"] and (k, x["uid"]) in known:   # written at another place of its file, before lines moved
                self.passed(uids([x]))
                continue
            if mark(x) in sent or x["index"] < self.st["cursor"].get(k, 0):
                # written, unless another line took a lost line's index since
                if was is None or not isinstance(x.get("uid"), str) or x["uid"] == was:
                    continue
            if not x.get("malformed") and x["at"] < self.st["armed_at"] and k not in self.st["armed_files"]:
                self.passed(uids([x]))
                continue
            out.append(x)
        return out

    def run(self, rows, fresh=True):
        """The lines written of ROWS, those past the cursor. FRESH False (the queue's home did not answer): `read_at`
        stays, so an outage's lines are still read after it, however long it was."""
        if self.st is None:
            if not fresh:
                raise Stop("the queue's home did not answer; the arming waits for the log's own tip")
            self.arm(rows)
            self.save()
            self.out("armed at the log's tip: %d file(s), empty issue map" % len(self.st["cursor"]))
            return 0
        if now() < self.st["asked"] - CLOCK_SKEW:   # kept by a clock that ran ahead, and is right again: as long from now
            wait, self.st["asked"] = self.st["not_before"] - self.st["asked"], int(now())
            self.st["not_before"] = self.st["asked"] + wait
            self.save()
        if self.st["not_before"] > now():
            self.out("helm issues: waiting: GitHub asked for no request before %s" % sf_time(self.st["not_before"]))
            return 0
        try:
            self.recover()
            self.settle_owed()
            todo = []
            for x in self.pending_rows(rows):
                if x.get("malformed"):
                    self.counts["skipped"] += 1
                    self.passed(uids([x]))
                else:
                    todo.append(x)
            # Learn puts first: another host's claim can precede its put in this same second, and its file (a held put, a
            # departure) can be read before the one that holds the put its job is known by.
            self.learn_all(sorted(todo, key=lambda x: (x.get("move") != "put", x["at"])))
            # every line read, a written one too: a pass that ended between two jobs leaves one its other's hand-over
            took, waits = took_from([x for x in rows if not x.get("malformed")]), []
            unwritten, read = {mark(x) for x in todo}, {}
            for x in rows:
                if not x.get("malformed") and x.get("id") and x.get("move") != "held" and mark(x) not in unwritten:
                    read.setdefault(str(x["id"]), []).append(x)
            branches = {}
            for x in todo:
                job = self.job_known(x)
                if job:
                    branches.setdefault(job.rpartition("|")[0], []).append(x)
            for lines in branches.values():   # a branch's jobs together: its landing follows the steps its build's put named
                for x in in_order(lines, took, read):
                    self.key_taken(x)
            groups, hidden = {}, {}
            for x in todo:
                job = self.job_of(x)
                if not job or self.guarded(job):
                    self.counts["unknown" if not job else "guarded"] += 1
                    if job and self.guards[job.split("|", 1)[0]] is None:
                        waits.append(x["at"])
                        continue   # no judgement: its lines wait for a pass that can
                    self.passed(uids([x]))
                    if job in self.st["jobs"]:
                        hidden.setdefault(job, []).append(x)
                    continue
                groups.setdefault(job, []).append(x)
            for job, lines in hidden.items():
                # a job guarded since its issue opened: its lines go unwritten, and the state they leave is owed, for
                # settle_owed to write once the guard is lifted
                self.take(job, self.st["jobs"][job], in_order(lines, took, read))
                self.took_key(self.st["jobs"][job])
            for job, lines in groups.items():
                if now() - self.started > PASS_MAX:
                    raise Stop("the pass ran %d s" % PASS_MAX)
                self.write_job(job, in_order(lines, took, read))
            if fresh:
                self.st["read_at"] = int(min([self.started] + waits))   # a line still waiting is read again
            self.doc_sweep()
        finally:
            self.advance(rows)
            self.save()
        return self.counts["lines"]

    def open_job(self, job, first):
        """JOB's issue, made at its put FIRST. A job whose issue is gone has its row still, and goes on from where that
        stands: its steps or its day, its entry and the words its steps are owed. `was` is the state the row held, which its
        lines fold from (take), so a put read late, of an entry another replaced, leaves an ended job closed and a
        running one so; until they do the new issue is owed nothing."""
        old = self.st["jobs"].get(job)
        was = old and (old.get("was") or old.pop("owed", None) or list(self.has(old)))
        j = old or {"day": None, "steps": self.steps_of(first.get("id")), "put": first["at"]}
        steps = j.get("steps") or []
        for k in steps:   # every one before the body names it
            self.step_issue(k)
        day = None if steps else j["day"] or sf_day(first["at"])
        parent = self.st["steps"][steps[0]] if steps else self.day_issue(day)
        branch, kind = job.split("|", 1)[1].rsplit("|", 1)   # a git branch may hold `|`; a kind (build, finish) never does
        got = self.create("job", job, "Job: %s of %s" % (KINDS.get(kind, kind), branch),
                          self.job_body(job, steps, parent["n"]), ["job", "queued"])
        j.update(got, parent=parent["n"], hung=False, day=day, steps=steps, open=True, state="queued", reason=None)
        if was:
            j["was"] = was
        self.st["jobs"][job] = j
        self.save()
        return j

    def job_body(self, job, steps, parent):
        repo, rest = job.split("|", 1)
        branch, kind = rest.rsplit("|", 1)
        at = {k: self.st["steps"][k]["n"] for k in steps if k in self.st["steps"]}   # one just found gone has no number
        named = ", ".join("`%s`" % code(k, 400) + (" (#%d)" % at[k] if k in at else "") for k in steps)
        what = "implements step%s %s" % ("s" * (len(steps) > 1), named) if steps else "implements no step: listed in #%s" % parent
        return "Job: %s of `%s` in `%s` · %s\n\nEach comment holds the queue's moves for it.\n\n%s" % (
            cell(KINDS.get(kind, kind)), code(branch), code(repo, 100), what, key_line("job", job))

    def steps_of(self, eid):
        """The steps entry EID follows (key_taken's), or []."""
        return (self.st["ids"].get(str(eid or "")) or {}).get("steps") or []

    def put_at(self, eid, at):
        """When entry EID took the key, as its line's clock said it (AT), but never before the put of the entry it
        replaced: another host's clock may run behind, and the newest job is the one that took over."""
        after = (self.st["ids"].get(str(eid)) or {}).get("after") or 0
        return at if at > after else after + 1

    def strays(self, j):
        """The steps J's entry follows where the job hangs from others, else []."""
        steps = self.steps_of(j.get("entry"))
        return steps if steps != (j.get("steps") or []) else []

    def place(self, job, j):
        """JOB hung where it belongs: from its first step's issue, or its day's. An entry that follows other steps moves
        it, their issues made first; its body then names them. Each write is owed until it lands. A step no line of the
        job reached (its branch's steps came with a put read late) is owed the job's last word."""
        steps, day = self.strays(j), j.get("day")
        try:
            for k in steps:
                self.step_issue(k)
        except Refused:
            self.stay(j, steps)
            steps = []
        if steps:
            parent = self.st["steps"][steps[0]]["n"]
            left = [k for k in j.get("steps") or [] if k not in steps]
            for k in steps if j.get("said") else ():
                if k not in (j.get("steps") or []):
                    j.setdefault("follow", {}).setdefault(k, [j["said"], j["put"]])
            j.update(steps=steps, left=sorted({*(j.get("left") or []), *left}), day=None, moved=True, hung=j["hung"] and parent == j["parent"], parent=parent)
            if day in self.st["days"]:
                self.st["days"][day]["left"] = True   # it may close with no job left in it
            j.pop("alone", None)
            self.save()
        if not j["n"]:   # only its steps are kept: there is nothing to hang and no body
            j["hung"] = True
            j.pop("moved", None)
        if self.astray(j):
            self.rehome(j)
        if not j["hung"]:
            j["hung"] = self.hang(j["parent"], j["id"], moved=j.get("moved", False))
            self.save()
        if j.get("moved"):
            try:
                self.rewrite_body(job, j)
            except Refused:
                self.counts["refused"] += 1   # its words alone: where it hangs is written
            del j["moved"]
            self.save()
        if steps and day:
            self.day_follow(day)

    def stay(self, j, steps):
        """GitHub will not open an issue of STEPS, which J's entry follows: the job stays on the steps it has, and they
        take the word those were owed. Judged once an entry."""
        self.counts["refused"] += 1
        mine = j.get("steps") or []
        self.st["ids"][str(j["entry"])]["steps"] = list(mine)
        j["follow"] = {k: v for k, v in (j.get("follow") or {}).items() if k not in steps or k in mine}
        if j.get("said"):
            j["follow"].update({k: [j["said"], j["put"]] for k in mine})
        self.save()

    def rewrite_body(self, job, j):
        """The writer's own text in the body of JOB's issue made anew; what a person wrote around it stays, and a body the
        text is gone from is left alone."""
        data = self.read_issue(j["n"])
        old, mine = str(data.get("body") or "").replace("\r\n", "\n"), quiet(self.job_body(job, j["steps"], j["parent"]))
        head, marker, tail = old.partition(key_line("job", job))
        at = ("\n" + head).rfind("\nJob: ")
        if marker and at >= 0:
            self.set_issue(j["n"], text=head[:at] + mine + tail)

    def write_job(self, job, lines, again=False):
        """LINES, in order, on JOB's issue. A job GitHub will not open goes without them. One whose issue is gone gives
        its steps what they say all the same, and a put among them opens it anew, once (AGAIN)."""
        j = self.st["jobs"].get(job)
        put = next((x for x in lines if x.get("move") == "put"), None)
        if j is None and not put:
            self.counts["skipped"] += len(lines)
            self.passed(uids(lines))
            return
        if put and not (j and j["n"]):
            try:
                j = self.open_job(job, put)
            except Refused:
                if j is None:
                    self.refuse(lines)
                    day = sf_day(put["at"])
                    if day in self.st["days"] and not self.steps_of(put.get("id")):
                        self.st["days"][day]["left"] = True   # it may have been made for this job alone
                        self.day_follow(day)
                    return
        try:
            if j["n"]:
                self.place(job, j)
            while j["n"] and lines:
                self.write_part(job, j, lines[:COMMENT_LINES])
                lines = lines[COMMENT_LINES:]
        except Gone:
            self.drop_issue(j)
            if not again:
                self.write_job(job, lines, again=True)
                return
        if lines:
            self.take(job, j, lines)
            self.refuse(lines)
            self.took_key(j)
        self.settle(job, j)

    def write_part(self, job, j, lines):
        """One comment of LINES. The state they leave is owed before it is sent, so whatever ends the pass after it
        (a refusal, a kill) leaves that for the next one's settle_owed; BEFORE is where recover folds them from again:
        `said` stays, as `owed` does, since once settle_owed has closed the job, folding them says nothing."""
        before = {"entry": j.get("entry"), "gone": list(j.get("gone") or []), "put": j.get("put")}
        self.room()   # a full hour ends the pass before these lines fold
        self.take(job, j, lines)
        marks = uids(lines)
        try:
            self.comment(j["n"], "\n".join(line_text(x) for x in lines), moves_tag(marks), job=job, lines=marks, before=before)
            self.wrote(j, marks)
        except Refused:   # locked, or a body GitHub will not take: the state they leave is written all the same
            self.refuse(lines)
            self.took_key(j)
        self.save()

    def drop_issue(self, j):
        """The issue of job J is gone: its row stays with no number until its next put opens it anew, so its steps still
        hear its lines. A job with none holds its day open no longer (day_follow)."""
        j.update(n=None, id=None)
        for k in ("back", "alone", "tries"):
            j.pop(k, None)
        self.save()

    @staticmethod
    def has(j):
        return j.get("open", True), j.get("state", "queued"), j.get("reason")

    def take(self, job, j, lines):
        want = self.fold(job, j, lines)
        j.pop("was", None)
        self.owe(j, want)

    def took_key(self, j):
        j.pop("back", None)
        (self.st["ids"].get(str(j.get("entry"))) or {}).pop("held", None)

    def fold(self, job, j, lines):
        """(open, label, reason) that LINES, in order, leave the job in, from the state it is owed or has. `j["entry"]`
        is the entry the job runs under and `j["gone"]` those another entry replaced: a line of one, its put
        included, sorted late (another host's line in the same second, or its clock ahead) says nothing of the job.
        `j["put"]` is when that entry took the key, and `j["follow"]` the label each step it follows is owed: the last
        one a line gives while the job is on that step, or `planned` where the job closes with its work not done and no
        label (removed from the queue before it ran), or as completed after a landing or a `stopped` or `lost`: nothing runs, and the
        step's doc or keyword closes it if it is done. Folding the same lines again gives the same state."""
        want_open, label, reason = j.get("was") or j.get("owed") or self.has(j)
        gone = j.setdefault("gone", [])

        def says(word):
            for k in self.steps_of(j.get("entry")):
                j.setdefault("follow", {})[k] = [word, j["put"]]
            j["said"] = word
            return word

        for x in lines:
            mv, eid = x.get("move"), str(x.get("id") or "")
            if eid in gone:
                continue
            if self.replaced(x):
                gone.append(eid)
            kind, built = self.entry(x, job.rpartition("|")[2])
            if self.replaced(x) and (self.st["ids"].get(str(x["next_id"])) or {}).get("job") == job:
                if j.get("entry") in (None, eid):
                    j["entry"], j["put"] = str(x["next_id"]), x["at"]
                continue   # the same job goes on under its next entry
            held = (self.st["ids"].get(eid) or {}).get("held") and j.get("entry") != eid
            if mv == "put" or (mv not in ("held", "depart") and STATE_OF.get(x.get("state"))
                               and (x.get("was") in ENDED or held)):
                # a re-put, an ended entry live again with none (never_started_set), or a held entry taking the key
                want_open, reason, j["entry"], j["put"] = True, None, eid, self.put_at(eid, x["at"])
                if mv == "put":
                    label = says("queued")
                    j.pop("alone", None)   # GitHub is asked for its parent's issue once more
            elif mv == "held" or j.get("entry") not in (None, eid):
                continue
            lb, close = job_state(x, kind, built)
            if mv == "depart" and x.get("state") == "ended" and want_open and not close:
                close = "not_planned"   # its tombstone leaves with no outcome ever said: nothing more will close it
            if close == "not_planned" and not lb and want_open:
                says("planned")   # the step's alone, its newest job gone undone (an older one's word moves no step)
            if close == "completed" and (want_open or reason != close) and (kind == "finish" or j.get("said") in ("stopped", "lost")):
                says("planned")   # a build that ended leaves its step its label, until its landing's put
            if close and x.get("road") == "superseded" and not want_open and reason == close:
                continue   # a tombstone spent about 7 days on: closed so already, its own label kept
            if close:
                want_open, label, reason = False, lb and says(lb), close   # stopped or lost stays on a closed job; no other state does
            elif lb and want_open:
                label = says(lb)
        return want_open, label, reason

    def owe(self, j, want):
        """J owes the state WANT where its issue's differs: a newer word replaces an owed one."""
        if tuple(want) != self.has(j):
            j["owed"] = list(want)
        else:
            j.pop("owed", None)
            j.pop("tries", None)

    def settle(self, job, j):
        """JOB placed, its owed state written, then its day's and its steps'. The issue is read first: the PATCH replaces
        its label set, and what GitHub holds, not the map, says whether to send the state (a person may have closed it). GitHub ignores a
        `state_reason` sent with no change of state, so a close whose reason moved is opened and closed again. The write gap is waited out before the read, and the
        labels go in the first write after it: a label a person adds meanwhile is lost only within that one round trip."""
        try:
            self.place(job, j)
            if j.get("owed") and j["n"]:
                self.write_state(j)
        except Gone:
            self.drop_issue(j)
            self.place(job, j)
        if j.get("owed") and not j["n"]:   # no issue to write it on: the row alone keeps it
            j.update(zip(("open", "state", "reason"), j.pop("owed")))
        self.save()
        if j["day"]:
            self.day_follow(j["day"])
        self.steps_follow(job, j)

    def write_state(self, j):
        """J's owed state on its issue; a 422 leaves it owed (give_up)."""
        want_open, label, reason = j["owed"]
        data = self.read_issue(j["n"])
        labels = ["job"] + person_labels(data, own=("job",)) + ([label] if label else [])
        is_open = data.get("state") != "closed"
        try:
            if not (want_open or is_open) and data.get("state_reason") != reason:
                self.set_issue(j["n"], open_=True, labels=labels)
                is_open, labels = True, None
            self.set_issue(j["n"], open_=want_open if want_open != is_open else None, reason=reason, labels=labels)
            j.pop("tries", None)
        except Refused:
            if not self.give_up(j, j["owed"]):
                return
        # one left goes in the map as written, so the entry's next word folds onto it; the read above meets the truth
        j.update(open=want_open, state=label, reason=reason)
        del j["owed"]

    def steps_follow(self, job, j):
        """Each step JOB owes a label given it, and each it left the label of the newest job still there."""
        follow = {} if j.get("back") else j.get("follow") or {}   # a refused comment's: the job still hangs from its old steps
        if passed := {k for k in follow if k not in (j.get("steps") or [])}:
            j["left"] = sorted({*(j.get("left") or []), *passed})   # a step the job went through within this pass
        for k, (label, put) in sorted(follow.items()):
            if self.step_follow(k, job, label, put):
                del j["follow"][k]
            self.save()
        for k in list(j.get("left") or []):
            # with no job there it is `planned` again, or keeps a `stopped` or `lost`, which stays true of it
            on, s = {n: o for n, o in self.st["jobs"].items() if k in (o.get("steps") or [])}, self.st["steps"].get(k)
            done = True
            if any(o.get("said") for o in on.values()):
                put, heir = max((o["put"], n) for n, o in on.items() if o.get("said"))
                done = self.step_follow(k, heir, on[heir]["said"], put)
            elif s and not on and (s.get("want") or s["state"]) not in ("stopped", "lost"):
                try:
                    done = self.relabel(k, "planned")
                except Gone:
                    pass
            if done:
                j["left"].remove(k)
            self.save()

    def step_follow(self, key, job, label, put):
        """Step KEY's label moved to LABEL, its newest JOB's, whose entry took the key at PUT: an older job's word moves
        nothing (of two put in one second, the later name's is the newest), nor does any on a closed step. A job that
        left the step yields to any still on it. A step whose issue is gone is made anew, once. False where the label is
        still owed (a 422)."""
        for _ in range(2):
            try:
                if self.step_moves(key, job, label, put):
                    return self.relabel(key, label)
                return True
            except Refused:   # an issue GitHub will not open again: the word goes unsaid
                break
            except Gone:
                continue
        self.counts["refused"] += 1
        return True

    def step_moves(self, key, job, label, put):
        """Whether JOB is step KEY's newest, which it is from here on."""
        s, jobs = self.step_issue(key), self.st["jobs"]
        rank = {n: (key in ((jobs.get(n) or {}).get("steps") or []), at, n) for n, at in ((s["newest"] or "", s["newest_at"]), (job, put))}
        if s["newest"] not in (None, job) and rank[job] < rank[s["newest"]]:
            return False
        s.update(newest=job, newest_at=put)
        return True

    def relabel(self, key, label):
        """Step KEY given LABEL, where it is open and has another. The issue is read first, as a job's is: its
        landing's keyword (or a person) may have closed it, and a person's labels go back with the PATCH. A closed one
        keeps the label it missed as `want`, which doc_sweep writes should a person open it again. False where a 422
        leaves it owed; one whose issue is gone leaves the map and raises Gone, or goes without the label where its row
        stays (lose)."""
        s = self.st["steps"][key]
        if label == s["state"]:
            s.pop("want", None)
            s.pop("tries", None)   # owed no more: a later label is counted afresh
            return True
        try:
            data = self.read_step(s)
            if not s["open"]:
                s["want"] = label
                return True
            self.set_issue(s["n"], labels=["step"] + person_labels(data, own=("step",)) + [label])
            s["state"] = label
            s.pop("tries", None)
        except Gone:
            if self.lose(self.st["steps"], key):
                raise
            self.counts["refused"] += 1
        except Refused:
            if not self.give_up(s, label):
                return False
        s.pop("want", None)   # only now: a refusal leaves it for the next sweep
        return True

    def read_step(self, s):
        """A step's issue as GitHub holds it now; whether it is open goes on its row S."""
        data = self.read_issue(s["n"])
        s["open"] = data.get("state") != "closed"
        return data

    def doc_sweep(self):
        """Every open step whose doc on main reads it done closed (superseded: as not planned), with one comment, at most
        every DOC_EVERY: the road for a landing whose `Closes` GitHub did not take. The comment is owed from its close on.
        A step is `settled` once seen closed with its doc done: one a person opens again after that stays open, while one
        closed too early and opened again still closes here, and so does one whose doc reads it undone meanwhile, which
        is owed the label of its newest job, or `planned`. A settled one is read again only for a label a live job owes it."""
        if 0 <= now() - self.st["checked"] < DOC_EVERY:
            return
        self.st["checked"], docs, said = int(now()), {}, False
        for key, s in sorted(self.st["steps"].items()):
            repo, doc, sid = step_parts(key)
            if self.guarded(repo):
                continue
            if not s.get("say") and not keel() and not s.get("settled"):
                if not said:
                    self.out("helm issues: keel not installed or not loading; no step closes from its doc")
                said = True
                continue   # a later step's owed comment needs no keel
            if not s.get("say") and (repo, doc) not in docs:
                docs[repo, doc] = doc_steps(repo, doc)
            try:
                self.sweep_step(key, s, docs.get((repo, doc), {}).get(sid))
            except Gone:
                # nothing to close; made anew should a job follow it. A row that stays is read for its doc no more
                if key in self.st["steps"] and not self.lose(self.st["steps"], key):
                    s["settled"] = True
                    s.pop("say", None)
            self.save()

    def sweep_step(self, key, s, word):
        """Step KEY, its row S, by the WORD its doc says of it: doc_sweep's rules."""
        if not s.get("say"):
            if word and word not in ("done", "superseded") and s.pop("settled", None):
                last = s.get("want") or s["state"]   # said since the close from its doc, which cleared both
                s["want"] = self.live_word(key) or (last if last in ("stopped", "lost") else "planned")
                self.save()   # taken up again; a doc that does not read (no word) says nothing
            if word not in ("done", "superseded") or s.get("settled"):
                if s.get("want") and (not s.get("settled") or self.live_word(key)):
                    self.relabel(key, s["want"])
                return
            data = self.read_step(s)
            if s["open"]:
                try:
                    self.set_issue(s["n"], open_=False, reason="not_planned" if word == "superseded" else "completed",
                                   labels=["step"] + person_labels(data, own=("step",)))
                    s.update(open=False, state=None, say=word)
                except Refused:
                    if not self.give_up(s, word, "close_tries"):
                        return
            s["settled"] = True
            for k in ("want", "tries", "close_tries"):
                s.pop(k, None)
            self.save()
        if s.get("say"):
            try:
                self.comment(s["n"], "Closed from its doc: `%s` on main reads this step %s." % (code(key, 400), s["say"]),
                             key_line("closed", "%s %d" % (key, now())), step=key)
            except Refused:
                self.counts["refused"] += 1
            del s["say"]

    def live_word(self, key):
        """The last label the newest job still on step KEY gave it, while that job is open; else None."""
        on = [(o["put"], n) for n, o in self.st["jobs"].items() if key in (o.get("steps") or []) and o.get("said")]
        j = self.st["jobs"][max(on)[1]] if on else {}
        return j.get("said") if j.get("open") else None

    def settle_owed(self):
        """Every state an earlier pass left owed, before this pass's lines; a repo guarded since stays unwritten."""
        for job, j in sorted(self.st["jobs"].items()):
            if (j.get("owed") or j.get("follow") or j.get("left") or j.get("moved") or not j["hung"] or self.strays(j) or self.astray(j)) and not self.guarded(job):
                self.settle(job, j)
        for day in sorted(self.st["days"]):
            self.day_follow(day)

    def day_follow(self, day):
        """DAY's issue closed with its last job (or once that moved to a step), opened again with a new one: its state
        alone, never a label set. A job of a repo guarded since is no longer followed, so it holds no day open; one whose guard could not judge says
        neither, and the day waits for a pass that can."""
        d = self.st["days"].get(day)
        jobs = {k: j for k, j in self.st["jobs"].items() if j.get("day") == day}
        opened = [k for k, j in jobs.items() if j["n"] and j.get("open", True)]
        live = any(not self.guarded(k) for k in opened)
        unread = not live and any(self.guards[k.split("|", 1)[0]] is None for k in opened)
        if d and not unread and live == d.get("open", True):
            d.pop("tries", None)   # owed no more: a later state is counted afresh
        elif d and (jobs or d.get("left")) and not unread:
            try:
                self.set_issue(d["n"], open_=live)
                d["open"] = live
                d.pop("tries", None)
            except Refused:
                if self.give_up(d, live):
                    d["open"] = live   # left as if written: asked again only at the day's next change
            except Gone:
                if not self.lose(self.st["days"], day):
                    d["open"] = live
            self.save()


def config():
    """(ships repo, issues host, why): the writer's two keys, read and judged; the host is the home of the registry's role
    `desk` where a line names it."""
    repo_lines, why = home.config_read_key("helm/ships-repo")
    if why or not repo_lines or len(repo_lines) != 1 or not home.SLUG_RE.match(repo_lines[0]):
        return None, None, "helm/ships-repo is not one <owner>/<repo> line (`helm issues setup --check`)"
    host, _by, why = _common().role_home("desk", "helm/issues-host")
    if why or not home.HOST_RE.match(host):
        return repo_lines[0], None, why if why and why.startswith("refused:") else (
            "helm/issues-host is not one host name (`helm issues setup --check`)")
    return repo_lines[0], host, None


def this_host():
    try:
        return _common().host_name()
    except (ImportError, AttributeError, OSError):
        return os.uname().nodename.split(".")[0].lower()


def machine_token(registry=None):
    """The machine account's token, or None. A registry that does not read gives none, and one that names no
    `machine_account` gives only HELM_MACHINE_TOKEN: the fallback (the first credential, GH_TOKEN, gh's default login)
    is often the owner's, and the writer writes as the machine account."""
    try:
        reg, torn = _common().read_registry() if registry is None else (registry, False)
        acct = (reg or {}).get("machine_account")
    except (ImportError, AttributeError, OSError, ValueError, TypeError):
        return None
    if torn:
        return None
    if not (isinstance(acct, str) and acct.strip()):
        # no machine_account named: only a token set for the machine by name (HELM_MACHINE_TOKEN), never the fallback
        return home.machine_token(None) if os.environ.get("HELM_MACHINE_TOKEN", "").strip() else None
    return home.machine_token(acct.strip())


def read_since(st):
    """Where a pass reads the log from: LOOKBACK back, or from the last pass that read it when that is older (an
    outage longer than LOOKBACK loses no line), never past ARM_LOOKBACK (the log's own days); the arming reads it all."""
    if st is None:
        return now() - ARM_LOOKBACK
    last = st.get("read_at") or st.get("armed_at") or now()
    return max(now() - ARM_LOOKBACK, min(now() - LOOKBACK, last - LOOKBACK))


def run_pass(out=print, err=None):
    """Exit 3: not armed/attended/on its host; 4: unread input; 5: GitHub ended the pass."""
    err = err or (lambda m: print(m, file=sys.stderr))
    if home.unattended() or os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
        err("helm issues: pass refuses an unattended caller until S5")
        return 3
    verdict, _home, line = _common().role_host("desk")
    if verdict in ("standby", "skip"):   # its timer stays loaded there: one line, no failure, armed or not
        out("helm issues: %s" % line)
        return 0
    armed, why = home.config_read_key("helm/issues-armed")
    if why or armed != ["yes"]:
        err("helm issues: pass is not armed (helm/issues-armed); S5 arms it")
        return 3
    repo, host, why = config()
    if why:
        err("helm issues: %s" % why)
        return 4 if why.startswith("refused:") else 3   # a closed role is a registry that does not read
    if this_host() != host:
        err("helm issues: this is %s; the writer runs on %s (helm/issues-host) alone" % (this_host(), host))
        return 3
    try:
        registry, torn = _common().read_registry()
        registry = {} if registry is None else registry
        unread = (torn or not isinstance(registry, dict)
                  or not isinstance(registry.get("repos", {}), dict)
                  or not isinstance(registry.get("scopes", {}), dict)
                  or not (registry.get("guarded") is None or (isinstance(registry["guarded"], list)
                          and all(isinstance(g, str) for g in registry["guarded"])))
                  or helmlib.guard_unread(include_scopes=False))
    except Exception:   # noqa: BLE001  # cq: broad-except an unreadable guard list fails closed
        unread = True
    if unread:
        err("helm issues: the guard list does not read; nothing written")
        return 4
    tok = machine_token(registry)
    if not tok:
        err("helm issues: no machine token here (or the registry does not read); nothing written")
        return 4
    d = state_dir()
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "pass.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            out("helm issues: a pass is running")
            return 0
        try:
            w = Writer(repo, tok, registry, out=out)
        except StateUnread as e:
            err("helm issues: the state does not read (%s); nothing written" % e)
            return 4
        try:
            rows, fresh = read_moves(read_since(w.st))
        except Stop as e:
            err("helm issues: %s" % e)
            return 4
        try:
            n = w.run(rows, fresh)
        except Stop as e:
            err("helm issues: the pass ended: %s" % e)
            return 5
        c = w.counts
        if n or any(c[k] for k in ("writes", "unknown", "guarded", "skipped", "refused")):
            out("helm issues: %d line(s) written in %d write(s) (%d content); %d of jobs this writer never saw put; %d of guarded repos skipped%s" % (
                c["lines"], c["writes"], c["content"], c["unknown"] + c["skipped"], c["guarded"],
                "; %d refused (an issue gone or locked, or a write GitHub will not take)" % c["refused"] if c["refused"] else ""))
        return 0


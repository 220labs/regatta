"""helm issues pass, report, timer — a job's queue lines and state under its step's or its day's issue, and the ships above the steps (queue-issues S3, S4, S7 to S10).

The first pass arms its cursor at the moves log's tip, its issue map read back from
the ships repo's issues (a dry run's starts empty).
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
is found by its marker, never sent twice. A host with no state (the key moved there) or one
of another ships repo rebuilds the map from the issues' own markers as it arms, and
catches it up with the log, writing nothing (rebuild, catch_up). A doc whose step a put
names is a ship: its issue holds every step of the plan as a sub-issue (a done one closed,
an open one blocked by the steps its `after:` names) and a table, edited every DOC_EVERY at
most, and closes when the doc on main reads built, measured or superseded (sail). Ships,
steps and days stand on the Project (helm/ships-project), with a Status and a Host there;
with no Project, or one the token may not write, the labels alone carry the state (board_sweep). `pass --dry-run` prints
what a pass would write, with a cursor and a map of its own; `report` reads the writer's own
record of its calls; `timer` is the 60-second job. Until S5 a real pass refuses unattended
callers and requires helm/issues-armed=yes.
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
import math
import os
from pathlib import Path
import plistlib
import posixpath
import re
import struct
import subprocess
import sys
import time
import urllib.parse

import helmlib
import issues as home

WRITE_GAP = 1.0
HOUR_CONTENT_MAX = 400       # content-creating writes in any rolling hour (GitHub's limit is 500)
LINES_KEEP = 100             # of them, what the Project's adds leave to the jobs' lines
NOT_BEFORE_DEFAULT = 60      # the wait after a refusal that names none
COMMENT_LINES = 60           # lines in one comment: a catch-up's batch goes as several, each under GitHub's body size
SETTLE_TRIES = 10            # passes a state GitHub answers 422 is tried in, then it is left and counted
REMAKE_MAX = 2               # issues made anew for one day or step whose own keep going; then the last one's row stays
TOO_FAST_RE = re.compile(r"submitted too quickly|secondary rate|spammed", re.I)   # a 422 that asks for a wait, not a no
LIMIT_RE = re.compile(r"rate limit|submitted too quickly", re.I)   # and a GraphQL error that does
CACHED_CODE = 5              # == dispatch-queue's MOVES_CACHED: `moves --cached-code` read this host's last fetch
CLOCK_SKEW = 120   # how far apart two hosts' clocks may stand and an entry's lines still be put in the order written
ARM_LOOKBACK = 14 * 86400
# The arming dates itself from before its read, less this margin for the hosts' clock skew, so a line another host
# writes while the read runs, into a file the read missed, is pending rather than history.
ARM_SKEW = 120
LOOKBACK = 3 * 86400
PASS_MAX = 600
DOC_EVERY = 15 * 60   # the open steps' docs on main are read at most this often
KEEP_CLOSED = 60 * 86400   # a closed job or day stays in the map this long after its last word; a re-put past it opens a new issue
IDS_MAX = 5000        # entries remembered; the oldest puts go first, never an open job's
RECORD_MAX = 32 << 20   # bytes of the call record (writes.jsonl) before it is set aside as writes.jsonl.1
TIMER_LABEL = "dev.regatta.helm.issues"
INTERVAL = 60         # seconds between the timer's passes
AWAY = 90             # seconds with no pass here after which another host may have written (overtaken)
SAID_MAX = 100        # tags of this host's last job comments kept, so one a person deletes leaves another to know it by
UNLOAD_WAIT = 30      # seconds a job booted out may take to leave the launcher
SF = "America/Los_Angeles"
KINDS = {"build": "build", "finish": "landing"}
OUTCOME_OK = ("launched", "landed", "built", "merged", "done", "clean")
STATE_OF = {"queued": "queued", "transferring": "queued", "claimed": "claimed", "waiting": "claimed",
            "running": "running", "landing": "landing", "relayed": "stopped", "parked": "stopped"}
ENDED = ("ended", "done")
STEP_SHUT = ("done", "superseded", "removed")   # a step's words in its plan that close its issue; the last is this writer's own, for one the plan dropped
SHIP_SHUT = {"built": "completed", "measured": "completed", "superseded": "not_planned"}   # a doc's words that close its ship
SHIP_STATES = ("running", "landing", "claimed", "queued", "stopped", "lost", "planned")   # an open ship's Status: the first of these a step of it has
PROJECT_EVERY = 86400        # the Project's ids are read again after this long
PROJECT_RETRY = 3600         # and one that did not answer, after this
OFF_AFTER = 7 * 86400        # a new host leaves an issue closed longer than this as the Project has it
ADD_ITEM = """mutation($project: ID!, $content: ID!) {
  addProjectV2ItemById(input: {projectId: $project, contentId: $content}) { item {
    id
    status: fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } }
    host: fieldValueByName(name: "Host") { ... on ProjectV2ItemFieldTextValue { text } }
  } }
}"""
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


class NoScope(Refused):
    """The Project is not this token's to read or to write."""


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


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def key_line(kind, key):
    """An issue's own marker, its key through mark_key(), so quiet() leaves the marker as it is and no key ends it early;
    later marker readers (and wharf's `pr`, for a step) write and read it the same way."""
    return "<!-- helm-issues %s %s -->" % (kind, mark_key(key))


def mark_key(key):
    """KEY as a marker holds it: `%`, `@` and `>` percent-encoded, so no key is a mention or ends its HTML comment
    (a branch may hold `-->`)."""
    return str(key).replace("%", "%25").replace("@", "%40").replace(">", "%3E")


def key_of(marked):
    """The key a marker holds, as mark_key() wrote it."""
    return re.sub("%(25|40|3E)", lambda m: chr(int(m.group(1), 16)), marked)


def iso_time(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_epoch(text):
    """Epoch seconds of GitHub's `2026-11-14T10:00:00Z`; 0 where it does not read."""
    try:
        return int(dt.datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp())
    except ValueError:
        return 0


def fkey(line):
    """The cursor's key of LINE's file, `<day>/<host>`, the host as a word (a field no writer would make holds no
    mention and no space: what a comment's marker names stays a marker)."""
    return "%s/%s" % (line["day"], re.sub(r"[^A-Za-z0-9._-]", "_", str(line.get("host"))))


def mark(line):
    return "%s:%d" % (fkey(line), line["index"])


def moves_tag(marks):
    """The marker of a comment holding MARKS, {marker: uid}: the lines' places in the log, then a digest of their uids,
    since a line may take a lost one's place."""
    return "<!-- moves %s uids %s -->" % (" ".join(marks), digest(json.dumps(marks)))


MOVES_RE = re.compile(r"<!-- moves ((?:\S+:\d+ )+)uids [0-9a-f]+ -->\s*$")   # moves_tag's, at a comment's end


def uids(lines):
    """{marker: uid} of LINES: what passed() keeps of a line written."""
    return {mark(x): x.get("uid") for x in lines}


def step_keys(repo, line):
    """The step keys a put or held LINE of REPO names, `<repo>:<doc>#S<n>`, from its `steps` (["docs/x.md S3", …]), the
    path normalised as keel's and wharf's `pr` do: `./docs/x.md` is the same step, and so is the archived
    `docs/record/x.md` (doc_plan reads either)."""
    out = []
    for s in line["steps"] if isinstance(line.get("steps"), list) else ():
        doc, _, sid = str(s).rpartition(" ")
        key = "%s:%s#%s" % (repo, re.sub(r"^docs/record/(?=[^/]+$)", "docs/", posixpath.normpath(doc)), sid)
        if doc and re.fullmatch(r"S\d+", sid) and key not in out:
            out.append(key)
    return out


def ship_of(key):
    """The key of the ship a step's KEY is of: `<repo>:<doc>`."""
    return key.rpartition("#")[0]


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


def doc_plan(repo, doc):
    """DOC's Action plan on REPO's main (origin's; the local one only where there is no origin's), by keel's own parser:
    {"words": {"S<n>": status word}, "steps": keel's rows, "word", "status": the doc's own, "title", "url": its address on
    GitHub, "repo_url"}; {} where the checkout, the doc or keel does not read: such a step waits for its landing's
    keyword, and its ship for a later sweep. A doc archived since its step was named reads under docs/record/."""
    root = helmlib.repo_dir(repo)
    if not (root and keel()):
        return {}
    main = _common().primary_branch(root)
    at, quiet_ = ["git", "-C", str(root)], dict(capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
    try:
        origin = subprocess.run(at + ["rev-parse", "-q", "--verify", "refs/remotes/origin/" + main], **quiet_).returncode == 0
        for path in (doc, re.sub(r"^docs/(?=[^/]+$)", "docs/record/", doc)):
            r = subprocess.run(at + ["show", "%s:%s" % ("origin/" + main if origin else main, path)], **quiet_)
            if r.returncode == 0:
                break
        remote = subprocess.run(at + ["config", "--get", "remote.origin.url"], **quiet_).stdout.decode("utf-8", "replace").strip()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}
    if r.returncode != 0:
        return {}
    text = r.stdout.decode("utf-8", "replace")
    try:
        plan = keel().keel_parse(text.split("\n"))
        steps, status, title = plan["steps"], plan.get("status") or {}, keel().title_of(text, doc)
        words = {x["id"]: x["status"] for x in steps}
    except Exception:   # noqa: BLE001  # cq: broad-except keel is a peer: a doc it cannot parse closes no step
        return {}
    slug = _common().repo_slug(remote)
    home_ = "https://github.com/%s" % slug if slug else None
    return {"words": words, "steps": steps, "word": status.get("word"), "title": title,
            "status": str(status.get("text") or "").partition(":")[2].strip(), "repo_url": home_,
            "url": home_ and "%s/blob/%s/%s" % (home_, urllib.parse.quote(main), urllib.parse.quote(path))}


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
    def __init__(self, repo, tok, registry, out=print, dry=False):
        self.repo, self.tok, self.out, self.dry = repo, tok, out, dry
        self.registry, self.guards = registry, {}
        self.dir = state_dir()
        self.path = self.dir / ("dry.json" if dry else "state.json")
        self.told = {}     # what the rebuild read of an issue and no row holds: a job's close, a step's last touch
        self.job, self.answered = None, {}   # the job the next call is for (the record's), the last answer's headers
        self.st = self.load()
        self.last_write = None
        self.started = now()
        self.since = self.st and dt.datetime.fromtimestamp(read_since(self.st), dt.timezone.utc).strftime("%Y-%m-%d")
        self.counts = {"lines": 0, "writes": 0, "content": 0, "unknown": 0, "guarded": 0, "skipped": 0, "refused": 0}
        self.pages = None
        self.plans, self.new = {}, set()   # each doc's plan as this pass read it; the ships whose steps' issues it made
        self.found = None    # the issue the last create found by its marker, not made
        self.tried = set()   # the rows whose state a 422 refused in this pass: one try counted a pass

    STATE_TYPES = {"cursor": dict, "sent": list, "jobs": dict, "days": dict, "ids": dict, "steps": dict, "ships": dict, "project": dict,
                   "branch_steps": dict, "checked": (int, float), "armed_at": (int, float), "armed_files": list,
                   "uids": dict, "content": list, "creating": dict, "pending": (dict, type(None)), "not_before": (int, float), "asked": (int, float), "lost": dict, "displaced": dict, "ran": (int, float), "said": list}
    # what a state written before S8 (the first three), S4 (the next two) or S9 lacks, and an arming starts with
    EMPTY = {"steps": {}, "branch_steps": {}, "checked": 0, "ships": {}, "project": {},
             "uids": {}, "content": [], "creating": {}, "pending": None, "not_before": 0, "asked": 0, "lost": {}, "displaced": {}, "ran": 0, "said": []}

    def load(self):
        """None (arm afresh) only for no state file, or one for another ships repo (its numbers mean nothing here). A file that exists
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
        if not (isinstance(repo, str) and repo):   # no repo names no other ships repo: no re-arm
            raise StateUnread("%s: repo does not read" % self.path)
        if repo != self.repo:
            return None
        d = dict(copy.deepcopy(self.EMPTY), **d)
        bad = [k for k, t in self.STATE_TYPES.items() if not isinstance(d.get(k), t) or isinstance(d.get(k), bool)]
        if bad:
            raise StateUnread("%s: %s do not read" % (self.path, ", ".join(bad)))
        return d

    def save(self):
        self.write(self.path, self.st)

    def write(self, path, d):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(d, sort_keys=True, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    def prune(self):
        """The map kept to what a later line can still ask for: a closed job owed nothing, and a closed day no job of the
        map hangs from, leave it KEEP_CLOSED after their last word, a branch's steps with its last job, and entries past
        IDS_MAX by their put's time, bar the one an open job runs under (a job may stand parked for weeks)."""
        st, old = self.st, now() - KEEP_CLOSED
        for k, j in list(st["jobs"].items()):
            owes = not j["hung"] or any(j.get(x) for x in ("owed", "follow", "left", "moved", "back", "was"))
            if not (self.has(j)[0] or owes or max(j.get("put") or 0, j.get("seen") or 0) >= old):
                del st["jobs"][k]
        first, held = sf_day(old), {j.get("day") for j in st["jobs"].values()}
        for k, d in list(st["days"].items()):
            if k < first and k not in held and not d.get("open", True):
                del st["days"][k]
        for k in [k for k in st["lost"] if ":" not in k and k < first and k not in st["days"]]:
            del st["lost"][k]
        branches = {k.rpartition("|")[0] for k in st["jobs"]}
        for k in [k for k, b in st["branch_steps"].items() if b["at"] < old and k not in branches]:
            del st["branch_steps"][k]
        if self.dry:
            on = {str(row["n"]) for rows in (st["jobs"], st["days"], st["steps"], st["ships"]) for row in rows.values()}
            st["made"] = {n: it for n, it in st.get("made", {}).items() if n in on}
        live = {str(j.get("entry")) for j in st["jobs"].values() if self.has(j)[0]}
        spare = sorted((r["at"], k) for k, r in st["ids"].items() if k not in live)
        for _, k in spare[:max(0, len(st["ids"]) - IDS_MAX)]:
            del st["ids"][k]

    def record(self, **row):
        """One call in the writer's record, which `report` reads. The pass never ends for a record that does not write."""
        if self.dry:
            return
        path = self.dir / "writes.jsonl"
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > RECORD_MAX:
                os.replace(path, self.dir / "writes.jsonl.1")
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict({k: v for k, v in row.items() if v is not None}, at=int(now())), sort_keys=True) + "\n")
        except OSError as e:
            self.out("helm issues: the call record does not write (%s)" % e.__class__.__name__)

    def wait_gap(self):
        """The rest of the second a write keeps from the one before it, waited out."""
        if self.last_write is not None:
            gap = WRITE_GAP - (now() - self.last_write)
            if gap > 0:
                time.sleep(min(gap, WRITE_GAP))   # a clock stepped back never stretches the gap
            self.last_write = None

    def call(self, method, path, body=None, content=False, again=False, lag=None, tag=None):
        """One REST call, a write waiting one second after the last (wait_gap). A 403, a 429 or a 422 that says too fast
        keeps the time GitHub asks to wait for and ends the pass; no answer, or any other past 299, ends it too, bar two:
        an issue that is not there raises Gone, once the repo itself answers (and a 404, which may pass, came twice:
        AGAIN), and a write's 422 raises Refused. LAG, a comment's, is how old each of its lines is, and TAG, a create's or
        a comment's own, what `report` counts once, both for the record."""
        write = method != "GET"
        if write:
            for text in (body or {}).get("body"), (body or {}).get("title"):
                if text and MENTION_RE.search(text):
                    raise Stop("refused to post a mention")
        if content:   # counted as sent: GitHub counts one whose answer is lost
            self.st["content"].append(int(now()))
        if self.dry:
            return self.pretend(method, path, body, content)
        if write:
            self.wait_gap()
        st, data, hdrs = home.rest(method, path, body, tok=self.tok)
        self.answered = hdrs or {}
        if write:
            self.last_write = now()
        self.record(method=method, path=re.sub(r"/\d+(?=/|$)", "/N", path.split("?")[0]), status=st, content=content, job=self.job, lag=lag, tag=tag)
        said = "GitHub answered %s to %s %s" % (st or "nothing", method, path.split("?")[0])
        if st in (403, 429) or (st == 422 and TOO_FAST_RE.search(json.dumps(data))):
            self.limited(said, hdrs)
        if st in (301, 404, 410) and re.search(r"/issues/\d+(/|$)", path.split("?")[0]):
            self.repo_answers()
            if st == 404 and not again:
                return self.call(method, path, body, content, again=True, lag=lag, tag=tag)
            raise Gone(said)
        if st == 422 and write:
            raise Refused(said)
        if not 200 <= st < 300:
            raise Stop(said)
        if write:
            self.counts["writes"] += 1
            self.counts["content"] += int(content)
        return st, data

    def limited(self, said, hdrs):
        self.st["not_before"], self.st["asked"] = not_before(hdrs or {}), int(now())
        raise Stop("%s; no request before %s" % (said, sf_time(self.st["not_before"])))

    def gql(self, query, variables, content=False, write=True):
        """The `data` of one GraphQL call, the Project's road. GitHub says no there with a 200 and an `errors` row: a limit
        is kept and ends the pass as call()'s, and any other no is Refused, that one write's; no answer, or a status past
        299, ends the pass."""
        if content:
            self.room(LINES_KEEP)
            self.st["content"].append(int(now()))
        if self.dry:
            self.out("would POST /graphql %s" % json.dumps(variables, sort_keys=True)[:300])
            self.counts["writes"] += 1
            self.counts["content"] += int(content)
            return {}
        if write:
            self.wait_gap()
        st, data, hdrs = home.request("POST", home.github_api() + "/graphql", {"Authorization": "Bearer " + self.tok, "Accept": "application/json"},
                                      {"query": query, "variables": variables})
        if write:
            self.last_write = now()
        errs = home.gql_errors(data) if st == 200 and isinstance(data, dict) else []
        self.record(method="POST", path="/graphql", status=422 if errs else st, content=content)
        why = "; ".join(str(e.get("message") or e.get("type")) for e in errs)[:200]
        said = "GitHub answered %s to POST /graphql" % (why or st or "nothing")
        if st in (403, 429) or any(e.get("type") == "RATE_LIMITED" for e in errs) or LIMIT_RE.search(why):
            self.limited(said, hdrs)
        if errs:
            raise (NoScope if home.is_scope_refusal(errs) else Refused)(said)
        if st != 200 or not isinstance(data, dict) or not isinstance(data.get("data"), dict):
            raise Stop(said)
        if write:
            self.counts["writes"] += 1
            self.counts["content"] += int(content)
        return data["data"]

    def pretend(self, method, path, body, content):
        """call() of a dry run: GitHub as its own passes left it. A write is printed and counted, and what it made or
        changed is kept in the dry state (`made`), so a read of it answers as GitHub would, and every write a real pass
        makes after that read is counted too. Nothing else is known here: a listing is empty."""
        made = self.st.setdefault("made", {})
        m = re.search(r"/issues(?:/(\d+))?(/comments|/sub_issues|/dependencies/blocked_by(?:/\d+)?)?$", path.split("?")[0])
        n = int(m.group(1) or 0)
        if method == "GET":
            return 200, made.get(str(n), {"number": n, "id": n, "state": "open", "labels": []}) if n and not m.group(2) else []
        self.out("would %s %s %s" % (method, path, json.dumps(body, sort_keys=True)[:300]))
        self.counts["writes"] += 1
        self.counts["content"] += int(content)
        if m.group(2):
            return 201, {}
        if not n:
            n = self.st["made_n"] = self.st.get("made_n", 0) + 1
            made[str(n)] = {"number": n, "id": n, "state": "open", "state_reason": None}
        it = made.setdefault(str(n), {"number": n, "id": n, "labels": []})
        it.update({k: v for k, v in body.items() if k != "labels"})
        if "labels" in body:
            it["labels"] = [{"name": x} for x in body["labels"]]
        return 200, dict(it)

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

    def room(self, keep=0):
        """Stop where the rolling hour holds HOUR_CONTENT_MAX content-creating writes, KEEP of them left to others: asked
        before one is recorded as sent."""
        # one stamped by a clock that ran ahead counts as sent now
        self.st["content"] = [min(t, int(now())) for t in self.st["content"] if now() - t < 3600]
        if len(self.st["content"]) >= HOUR_CONTENT_MAX - keep:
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
        hit = self.found = self.find_marker(kind, key, creating[mine] - KEEP_CLOSED // 2) if mine in creating else None
        if hit:
            self.record(found=True, status=201, content=True, job=self.job, tag=digest("%s %d" % (mine, creating[mine])))
        else:
            self.room()
            creating[mine] = int(now())
            self.save()
            try:
                st, data = self.call("POST", "/repos/%s/issues" % self.repo,
                                     {"title": title_text(title), "body": quiet(body), "labels": list(labels)}, content=True,
                                     tag=digest("%s %d" % (mine, creating[mine])))
            except Refused:
                del creating[mine]   # said no, so none was made
                raise
            hit = self.need(st, data, "opening an issue")
        del creating[mine]
        return dict({"n": hit["number"], "id": hit["id"]}, **self.node(hit))

    @staticmethod
    def node(it):
        """Issue IT's GraphQL id, which its Project item is made from, as a row keeps it."""
        return {"node": it["node_id"]} if it.get("node_id") else {}

    def find_marker(self, kind, key, since):
        """The newest issue labelled KIND whose body holds KEY's marker, among the last thousand, or None; none made before
        SINCE, which is an earlier job's of that key, pruned from the map KEEP_CLOSED after its last word: half of that
        tells the two apart whatever this host's clock says."""
        tag = key_line(kind, key)
        for page in range(1, 11):
            data = self.listed("/repos/%s/issues?state=all&sort=created&direction=desc&labels=%s&per_page=100&page=%d" % (self.repo, kind, page))
            for it in data:
                if isinstance(it, dict) and tag in str(it.get("body") or "") and "pull_request" not in it and it.get("number") and it.get("id"):
                    return it if iso_epoch(it.get("created_at")) >= since else None
            if len(data) < 100:
                break
        return None

    def listed(self, path):
        data = self.call("GET", path)[1]
        if not isinstance(data, list):   # never read as an empty one: what it holds would be sent again
            raise Stop("GitHub answered no list to GET %s" % path.split("?")[0])
        return data

    def every(self, query):
        """The issues a listing of QUERY holds, all of them. By GitHub's cursor: it refuses a `page` past 10,000 rows. The
        cursor alone is taken from its link, on this same path: a token goes to no address an answer names."""
        after = ""
        while True:
            yield from self.listed("/repos/%s/issues?per_page=100&%s%s" % (self.repo, query, after))
            link = self.answered.get("link") or ""
            if 'rel="next"' not in link:
                return
            m = re.search(r'[?&]after=([^&>]+)[^>]*>;\s*rel="next"', link)
            if not m:   # never read as the last page: the issues past it would be opened again
                raise Stop("GitHub named no cursor for the rest of the issues of %s" % query)
            after = "&after=" + m.group(1)

    def comment(self, n, text, tag, lag=None, **owner):
        """TEXT on issue N, ending in TAG. `pending` names it, with OWNER (recover's), before it is sent and until the
        caller's save after it, so one whose answer or save was lost is found by its tag, never sent twice."""
        self.room()
        self.st["pending"] = dict(owner, n=n, tag=tag, lag=lag)
        self.save()
        try:
            self.call("POST", "/repos/%s/issues/%d/comments" % (self.repo, n), {"body": text + "\n" + tag}, content=True, lag=lag, tag=digest(tag))
        except (Gone, Refused):
            self.st["pending"] = None   # said no, so nothing was posted
            raise
        self.st["pending"] = None
        self.said(tag)

    def said(self, tag):
        """TAG, a job comment's, stands in the ships repo by this host's hand: overtaken tells another host's by it."""
        if MOVES_RE.search(tag):
            self.st["said"] = [digest(tag), *self.st["said"]][:SAID_MAX]

    def commented(self, n, tag):
        """The newest comment of issue N that holds TAG, its text; "" where none does or the issue is gone."""
        last = ""
        try:
            for page in range(1, 101):
                data = self.listed("/repos/%s/issues/%d/comments?per_page=100&page=%d" % (self.repo, n, page))
                last = next((c["body"] for c in reversed(data) if isinstance(c, dict) and tag in str(c.get("body") or "")), last)
                if len(data) < 100:
                    break
        except Gone:
            pass
        return last

    def recover(self):
        """A comment an earlier pass sent and never knew the end of: where its tag stands on the issue its lines are
        written (or its step's close is said); else the job goes back to the entry it was at, and its lines come again.
        `back`: until they do, the job's steps wait for their labels too, since it still hangs from its old ones."""
        p = self.st["pending"]
        if not p:
            return
        found = self.commented(p["n"], p["tag"])
        j, s = self.st["jobs"].get(p.get("job")), self.st["steps"].get(p.get("step"))
        if found and s:
            s.pop("say", None)
        elif found and j:
            self.record(found=True, status=201, content=True, job=p["job"], lag=p.get("lag"), tag=digest(p["tag"]))
            self.wrote(j, p["lines"])
            self.said(p["tag"])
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
        """Day, step or ship KEY's issue is gone: its row leaves ROWS (the map's of that kind), to be made anew at its next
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
                for rows in self.st["days"], self.st["steps"], self.st["ships"]:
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

    def step_issue(self, key, word=None):
        """KEY's row in the map, its issue made at the first put naming it, or for its ship by the WORD its plan says of it:
        one done or superseded there opens with no label, and is `born` closed (sweep_step then closes it without a word)."""
        s = self.st["steps"].get(key)
        if s is None:
            repo, doc, sid = step_parts(key)
            # the `Key:` line is what wharf's `pr ready` searches for; the marker is what it matches
            body = "Step %s of `%s` in `%s`. Its jobs are its sub-issues.\n\nKey: `%s`\n%s" % (
                sid, code(doc), code(repo, 100), code(key, 400), key_line("step", key))
            state = None if word in STEP_SHUT else "planned"
            made = self.create("step", key, "Step %s of %s (%s)" % (sid, doc, repo), body, ["step"] + ([state] if state else []))
            if self.found:   # made by an earlier word of its plan, its answer lost: its own label
                state = self.row(self.found)["state"]
            s = dict(made, open=True, state=state, newest=None, newest_at=0, blocked=[], **({} if state and word not in STEP_SHUT else {"born": True}))
            self.st["steps"][key] = s
            self.new.add(ship_of(key))
            if key in self.st["lost"]:   # made anew: each body that names the old number is written again
                for j in self.st["jobs"].values():
                    if j["n"] and key in (j.get("steps") or []):
                        j["moved"] = True
                        if j.get("open", True):   # and it has that job's label
                            j["left"] = sorted({*(j.get("left") or []), key})
            self.save()
        return s

    def held(self):
        """GitHub's limits as a cut arming, or the state another took the place of, kept them (`arming.json`: no state holds them)."""
        try:
            return limits(json.loads((self.dir / "arming.json").read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError):
            return limits(None)

    def waits(self, kept, save):
        """Whether the not-before time KEPT holds still; one a clock that ran ahead kept, and is right again, holds as
        long from now (SAVE keeps that)."""
        if now() < kept["asked"] - CLOCK_SKEW:
            wait, kept["asked"] = kept["not_before"] - kept["asked"], int(now())
            kept["not_before"] = kept["asked"] + wait
            save()
        if kept["not_before"] > now():
            self.out("helm issues: waiting: GitHub asked for no request before %s" % sf_time(kept["not_before"]))
            return True
        return False

    def overtaken(self):
        """Whether another host wrote job comments since this one's last pass: the role went there and came back. This
        state's cursor is old then, and would write their lines again. Asked only where no pass ran here for AWAY, of the
        newest job comment in the ships repo, by its tag. A host that was merely down, or once misread its own name, finds
        its own comment there and keeps its cursor, and takes in what else changed meanwhile (changed)."""
        st = self.st
        if self.dry or not st or 0 <= now() - st["ran"] < AWAY or now() < st["not_before"]:
            return False
        heard = self.heard()
        if heard and heard[0] not in st["said"] and heard[0] != digest((st["pending"] or {}).get("tag") or ""):
            return True
        self.changed()
        return False

    def heard(self):
        """The tags' digests of the ships repo's newest job comments, the newest first: those of the first page with one."""
        for page in range(1, 11):
            data = self.listed("/repos/%s/issues/comments?sort=created&direction=desc&per_page=100&page=%d" % (self.repo, page))
            tags = [MOVES_RE.search(str(c.get("body") or "")) for c in data if isinstance(c, dict)]
            if any(tags) or len(data) < 100:
                return [digest(m.group(0).strip()) for m in tags if m][:SAID_MAX]
        return []

    def changed(self):
        """The issues touched since this host's last pass, taken into its map: another host may have made one or written a
        state and been stopped before its first comment. One the map lacks goes in, so none is made twice. A job known here
        and found in another state is `apart`: its row keeps what the log said, and the next line that changes its state
        writes that, whatever the row holds (take); until then it stays as it was found, a person's doing or a
        writer's. A step found in another state is read as a new host reads it (step_row); a ship's table, its steps'
        blockers and what the Project reads are asked for again. The hour more covers a clock that is off by less."""
        st, since = self.st, "&since=" + iso_time(min(self.st["ran"], now()) - 3600)
        found = self.marked((kind, "state=all" + since) for kind in ("ship", "step", "jobs-day", "job"))
        last = min(st["ran"], now()) - CLOCK_SKEW
        for key, it in found["ship"].items():
            row = st["ships"].get(key)
            if "ship:" + key not in st["creating"] and (row or {"n": 0})["n"] < it["number"]:
                st["ships"][key] = self.ship_row(it)
            elif row and row["n"] == it["number"] and iso_epoch(it.get("updated_at")) >= last:
                if it.get("state") == "open" or iso_epoch(it.get("closed_at")) >= last:   # one a person closed before stays so
                    row["open"] = it.get("state") == "open"
                row["sent"] = None
                self.unread(row)
                for k, s in st["steps"].items():
                    if ship_of(k) == key:
                        s.pop("blocked", None)
        for kind, k in ("step", "steps"), ("jobs-day", "days"), ("job", "jobs"):
            at = {x: {r["n"]: key for key, r in st[x].items()} for x in ("steps", "days")}
            for key, it in found[kind].items():
                row = st[k].get(key)
                if "%s:%s" % (kind, key) in st["creating"] or row and (row["n"] or 0) > it["number"]:
                    continue   # this host's own, its answer lost (create finds it); or an older one of that key
                new = self.step_row(key, it) if k == "steps" and not row else self.day_row(it) if k == "days" else self.row(it)
                if k == "jobs":
                    new = self.job_row(key, it, at["steps"], at["days"])
                if not row:
                    st[k][key] = new
                elif k == "jobs":
                    if row["n"] != new["n"]:   # its jobs, and it, hang from the new one's parent
                        row.update({x: new[x] for x in ("n", "id", "parent", "day", "steps", "hung")}, apart=True)
                    elif self.has(row) != self.has(new):
                        row["apart"] = True
                else:
                    for x in ("node", "board", "blocked") if row["n"] != new["n"] else ():
                        row.pop(x, None)   # the older issue's
                    if k == "steps" and any(row[x] != new[x] for x in ("n", "open", "state")):
                        new, owed = self.step_row(key, it), None
                        if row["n"] == new["n"]:
                            if row.get("settled") and new["open"] and row["state"] == new["state"]:
                                new["settled"] = True   # a person opened it: a writer sets a label
                            if new.get("removed") and row.get("removed") and row["open"]:   # this host's own close: its comment is owed yet
                                del new["settled"]
                                new["removed"] = row["removed"]
                            owed = row["state"] == new["state"] and row.get("want")
                        for x in "settled", "removed", "lost", "born", "say", "want", "tries", "close_tries", "open_tries":
                            row.pop(x, None)
                        row.update({x: new[x] for x in ("settled", "removed", "ran") if x in new}, **({"want": owed} if owed else {}))
                    if row.get("open", True) != new["open"] or k == "steps" and row["state"] != new["state"]:
                        self.unread(row)
                    row.update({x: new[x] for x in ("n", "id", "open", "state") if x in new})

    @staticmethod
    def unread(row):
        """What ROW's Project item reads is not known any more: the next sweep of the Project asks (put_item)."""
        if row.get("board"):
            row["board"]["on"] = None

    def below(self, m):
        """Whether marker M's place is one the cursor has passed."""
        k, _, i = m.rpartition(":")
        return int(i) < self.st["cursor"].get(k, 0)

    def start(self, rows, fresh):
        """The first pass here: the state saved only once the rebuild is whole, so a cut one arms again, rather than
        keeping a map whose missing issues would be opened a second time."""
        if not self.dry:
            leave(self.dir)   # a state for another ships repo, or one another host overtook, if one stands
        kept = limits(None) if self.dry else self.held()
        if self.waits(kept, lambda: self.write(self.dir / "arming.json", kept)):
            return 0
        if not fresh:
            raise Stop("the queue's home did not answer; the arming waits for the log's own tip")
        try:
            self.arm(rows, kept)
        except Stop:
            self.write(self.dir / "arming.json", limits(self.st))
            raise
        self.prune()
        self.st["ran"] = int(now())
        self.save()
        self.out("armed at the log's tip: %d file(s); %d job(s), %d step(s), %d ship(s) and %d day(s) in the map" % tuple(
            len(self.st[k]) for k in ("cursor", "jobs", "steps", "ships", "days")))
        return 0

    def arm(self, rows, kept):
        """Start at the log's tip, the map rebuilt from the ships repo's issues; the log's lines are read to identify
        later ones and to catch that map up, never written."""
        cursor = {}
        for x in rows:
            k = fkey(x)
            cursor[k] = max(cursor.get(k, 0), x["index"] + 1)
        self.st = {"v": 2, "repo": self.repo, "armed_at": int(self.started) - ARM_SKEW, "cursor": cursor,
                   "armed_files": sorted(cursor), "sent": [], "jobs": {}, "days": {}, "ids": {}, **copy.deepcopy(self.EMPTY)}
        self.st.update(kept)
        if not self.dry:   # a dry run holds no token: its map is its own passes'
            self.st["said"] = self.heard()
            self.rebuild()
        rows = [x for x in rows if not x.get("malformed")]
        ordered = in_order(rows)
        self.learn_all(ordered)
        for x in ordered:   # once every put and held put is learned: a departure comes before the put it makes room for
            self.key_taken(x)
        self.catch_up(rows)

    def rebuild(self):
        """The map from the markers of the ships repo's issues: every step's and day's, and the jobs' that are open or had a
        word within KEEP_CLOSED. Of two issues with one key (a job put again long after it left the map) the newest is it."""
        since = "&since=" + iso_time(now() - KEEP_CLOSED)
        found = self.marked((("ship", "state=all"), ("step", "state=all"), ("jobs-day", "state=all"), ("job", "state=all" + since), ("job", "state=open")))
        for key, it in found["step"].items():
            self.st["steps"][key] = self.step_row(key, it)
            self.told[key] = iso_epoch(it.get("updated_at"))
        for day, it in found["jobs-day"].items():
            self.st["days"][day] = self.day_row(it)
        self.st["ships"] = {key: self.ship_row(it) for key, it in found["ship"].items()}
        for k, kind in ("ships", "ship"), ("steps", "step"), ("days", "jobs-day"):   # one closed long before the move is on the Project as it ended
            for key, r in self.st[k].items():
                r.update({"off": True} if not r["open"] and iso_epoch(found[kind][key].get("closed_at")) < now() - OFF_AFTER else {})
        at = {k: {r["n"]: key for key, r in self.st[k].items()} for k in ("steps", "days")}
        for job, it in found["job"].items():
            self.st["jobs"][job] = self.job_row(job, it, at["steps"], at["days"])
            self.told[job] = (iso_epoch(it.get("closed_at")), it.get("state_reason") == "reopened")

    def marked(self, queries):
        """{kind: {key: issue}} of the issues QUERIES, (kind, query) pairs, list that hold the writer's marker."""
        found = {"ship": {}, "step": {}, "jobs-day": {}, "job": {}}
        for kind, query in queries:
            for it in self.every("labels=%s&%s" % (kind, query)):
                m = re.search("<!-- helm-issues %s (.+?) -->" % kind, str(it.get("body") or "")) if isinstance(it, dict) else None
                if not m or "pull_request" in it or not (it.get("number") and it.get("id")):
                    continue
                old = found[kind].get(key_of(m.group(1)))
                if not old or old["number"] < it["number"]:
                    found[kind][key_of(m.group(1))] = it
        return found

    def step_row(self, key, it):
        """Step KEY's row from its issue IT. One a person opened again after the sweep closed it stays open; a closed one
        costs the sweep one read, once its doc is done. Only the writer's close takes the state label off, and its newest closing
        comment says why: a step its plan had dropped (`removed`), or one with no such comment, which its ship opened closed
        (`removed` is "born"), opens again once the plan has it undone. An open one with a label after a drop was opened by `back`, not a person. A
        label past `planned` says a job ran it, whatever is left of that job."""
        s = dict(self.row(it), newest=None, newest_at=0, **self.node(it))
        why = it.get("state_reason")
        bare = not s["open"] and not s["state"] and it.get("comments") == 0
        shut = not s["open"] and not s["state"] and why == "not_planned" and not bare
        said = self.commented(it["number"], "<!-- helm-issues closed %s " % mark_key(key)) if shut or s["open"] and why == "reopened" else ""
        dropped = "reads this step removed." in said
        if bare or shut and (dropped or not said):
            s.update(settled=True, removed=True if dropped else "born")
        elif s["open"] and said and not (dropped and s["state"]):
            s["settled"] = True
        s["read_back" if s["state"] in (None, "planned") else "ran"] = True
        return s

    def ship_row(self, it):
        """A ship's row from its issue IT: its sub-issues are read at its next sweep, its table compared there."""
        d = self.row(it)
        return dict({"n": d["n"], "id": d["id"], "open": d["open"], "kids": None, "sent": None}, **self.node(it))

    def day_row(self, it):
        d = self.row(it)
        return {"n": d["n"], "id": d["id"], "open": d["open"], "left": True}   # it may close with no open job

    @staticmethod
    def row(it):
        """What a step's and a job's row share, from its issue IT as GitHub lists it."""
        names = [str(x.get("name")).lower() for x in it.get("labels") or [] if isinstance(x, dict)]
        return {"n": it["number"], "id": it["id"], "open": it.get("state") == "open",
                "state": next((x for x in names if x in home.STATE_NAMES), None)}

    def job_row(self, job, it, steps, days):
        """JOB's row from its issue IT: where it hangs as the writer's own line of its body says it (job_body), by the
        numbers of the STEPS and DAYS found. `put` is the issue's birth until a put the log still holds says better; `seen`
        its last touch. One with no comment yet may have been cut before its hang, which is asked for again."""
        j, born = self.row(it), iso_epoch(it.get("created_at"))
        head = "\n" + str(it.get("body") or "").replace("\r\n", "\n").partition(key_line("job", job))[0]
        what = head[head.rfind("\nJob: "):].strip().partition("\n")[0].rpartition(" · implements ")[2]
        named, on = [], re.findall(r"`([^`]+)`(?: \(#(\d+)\))?", what)
        for text, n in on:
            text = text.replace("\u200b", "")   # code()'s break
            key = steps.get(int(n or 0)) or next((k for k in steps.values() if code(k, 400).replace("\u200b", "") == text), text)
            if re.fullmatch(r"[^:]+:.+#S\d+", key) and key not in named:
                named.append(key)
        listed = re.search(r"listed in #(\d+)", what)
        parent = int((on[0][1] if on else listed and listed.group(1)) or 0) or None
        day = None if named else days.get(parent) or sf_day(born)
        if not (named or parent):   # a person took the line out: its birthday's, where that day has an issue
            parent = (self.st["days"].get(day) or {}).get("n")
            day = day if parent else None
        j.update(reason=None if j["open"] else it.get("state_reason"), put=born, seen=iso_epoch(it.get("updated_at")), steps=named,
                 day=day, parent=parent, entry=None, gone=[],
                 hung=not (parent and j["open"] and it.get("comments") == 0))
        if named and j["state"]:
            j["said"] = j["state"]
        return j

    def catch_up(self, rows):
        """The rebuilt map brought up to ROWS, the log as it stands, with no write: each job folds its own lines, so what
        no writer wrote (an end while none ran, a move to its newest put's steps) is owed for the next pass, and each
        step knows its newest job. An entry whose line named no step, nor any of its branch before it in the log, follows
        what its job's issue says, or, of a job with none, its branch's newest."""
        jobs, steps = self.st["jobs"], self.st["steps"]
        branches = {}
        for job, j in sorted(jobs.items(), key=lambda kv: (kv[1]["put"], kv[0])):
            if j["steps"]:
                branches[job.rpartition("|")[0]] = {"steps": list(j["steps"]), "at": j["put"]}
        for rec in self.st["ids"].values():
            if rec.get("steps") == []:
                rec["steps"] = list((jobs.get(rec["job"]) or branches.get(rec["job"].rpartition("|")[0]) or rec)["steps"])
        for branch, b in branches.items():
            self.st["branch_steps"].setdefault(branch, b)
        groups, took = {}, took_from(rows)
        for x in rows:
            groups.setdefault(self.job_known(x), []).append(x)
        for job, j in jobs.items():
            if job in groups:
                seen = []
                self.take(job, j, in_order(groups[job], took), seen)
                self.took_key(j)
                if self.by_hand(job, j, seen):
                    want = j.pop("owed")
                    if not (j["open"] or want[0]):   # closed both ways: the person's reason, the log's label
                        self.owe(j, (False, want[1], j["reason"]))
                    elif want[0]:   # the row says what the log does, as on a host that never moved: a later line moves it from there
                        j.update(zip(("open", "state", "reason"), want))
                # the steps it only went through had its words, and a closed one takes none
                on = [k for k in self.steps_of(j["entry"]) or j["steps"] if (steps.get(k) or {}).get("open", True)]
                j["follow"] = {k: v for k, v in (j.get("follow") or {}).items() if k in on}
            for k in j["steps"]:
                s = steps.get(k)
                if s and (j["put"], job) > (s["newest_at"], s["newest"] or ""):
                    s.update(newest=job, newest_at=j["put"])
        for key, s in steps.items():
            # its last job moved away and the pass ended before its label: one no job of the map names, touched since the
            # jobs left out of it
            if s["open"] and not s["newest"] and s["state"] not in (None, "planned", "stopped", "lost") and self.told[key] >= now() - KEEP_CLOSED:
                s["want"] = "planned"

    def by_hand(self, job, j, seen):
        """Whether a person, not a writer, left JOB's rebuilt issue as GitHub holds it, where the log says otherwise. SEEN is
        each state the job's lines gave it, in turn, with its time: an issue in one of them is where a writer stopped,
        and is owed the rest. In any other, a closed one stays closed until a line newer than its close changes the job's
        state, as on a host that never moved; an open one stays where GitHub says it was opened again and its label is
        the one its last end left it: any other means no writer wrote that end."""
        if not j.get("owed") or self.has(j) in [state for state, _ in seen]:
            return False
        closed, again = self.told[job]
        if j["open"]:
            return not j["owed"][0] and again and j["state"] == j["owed"][1]
        return max((at for i, (state, at) in enumerate(seen) if not i or state != seen[i - 1][0]), default=0) <= closed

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

        # the days this pass reads alone (read_since, whatever files stand now: one missing may come back): an older line
        # is never read again, while one lost from a day in reach leaves its place to the next line there. A line the
        # arming passed, or a state from before S9, takes the uid that stands there now. A pass that read nothing prunes
        # nothing: its clock may be days ahead
        first = min([self.since, *(k.partition("/")[0] for k in by)]) if by else ""
        self.st["uids"] = {m: u for m, u in old.items() if m.partition("/")[0] >= first}
        self.st["uids"].update({m: u for m, u in at.items() if m not in old and isinstance(u, str) and self.below(m)})
        self.st["displaced"] = {k: sorted(set(us)) for k, us in self.st["displaced"].items() if k.partition("/")[0] >= first}
        self.st["sent"] = sorted(m for m in sent if not self.below(m))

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
            return self.start(rows, fresh)
        if self.waits(self.st, self.save):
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
                self.job = job
                self.write_job(job, in_order(lines, took, read))
            self.job = None
            if fresh:
                self.st["read_at"] = int(min([self.started] + waits))   # a line still waiting is read again
            self.ship_sweep(self.doc_sweep())
            self.board_sweep()
        finally:
            self.advance(rows)
            self.prune()
            self.st["ran"] = int(now())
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
                self.rewrite_body("job", job, j["n"], self.job_body(job, j["steps"], j["parent"]))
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

    def rewrite_body(self, kind, key, n, mine):
        """MINE, the writer's own text, in the body of KIND's issue N made anew; what a person wrote around it stays, and a
        body the text is gone from is left alone."""
        data = self.read_issue(n)
        old = str(data.get("body") or "").replace("\r\n", "\n")
        head, marker, tail = old.partition(key_line(kind, key))
        at = ("\n" + head).rfind("\n%s: " % kind.capitalize())
        new = head[:max(at, 0)] + quiet(mine) + tail
        if marker and at >= 0 and new != old:
            self.set_issue(n, text=new)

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
            self.comment(j["n"], "\n".join(line_text(x) for x in lines), moves_tag(marks),
                         lag=[max(0, int(now() - x["at"])) for x in lines], job=job, lines=marks, before=before)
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

    def take(self, job, j, lines, seen=None):
        seen, base = [] if seen is None else seen, tuple(j.get("was") or j.get("owed") or self.has(j))
        want = self.fold(job, j, lines, seen)
        j.pop("was", None)
        j["seen"] = int(now())
        self.owe(j, want)
        if j.get("apart") and any(state != base for state, _ in seen):   # GitHub's issue is not as the row has it (changed)
            del j["apart"]
            j["owed"] = list(want)

    def took_key(self, j):
        j.pop("back", None)
        (self.st["ids"].get(str(j.get("entry"))) or {}).pop("held", None)

    def fold(self, job, j, lines, seen=None):
        """(open, label, reason) that LINES, in order, leave the job in, from the state it is owed or has. `j["entry"]`
        is the entry the job runs under and `j["gone"]` those another entry replaced: a line of one, its put
        included, sorted late (another host's line in the same second, or its clock ahead) says nothing of the job.
        `j["put"]` is when that entry took the key, and `j["follow"]` the label each step it follows is owed: the last
        one a line gives while the job is on that step, or `planned` where the job closes with its work not done and no
        label (removed from the queue before it ran), or as completed after a landing or a `stopped` or `lost`: nothing runs, and the
        step's doc or keyword closes it if it is done. Folding the same lines again gives the same state. SEEN, a list, takes the state each line
        that says one leaves the job in, and the line's time."""
        want_open, label, reason = j.get("was") or j.get("owed") or self.has(j)
        gone = j.setdefault("gone", [])

        def says(word):
            for k in self.steps_of(j.get("entry")):
                j.setdefault("follow", {})[k] = [word, j["put"]]
            j["said"], j["said_at"] = word, x["at"]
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
            if mv in ("claim", "start") or lb == "queued":   # its step's Host: none while it waits for one
                j["host"] = None if lb == "queued" else mv == "claim" and x.get("claimed_by") or x["host"]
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
            if seen is not None and (lb or close):
                seen.append(((want_open, label, reason), x["at"]))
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
        labels go with each write after it: a label a person adds meanwhile is lost only within that round trip or two."""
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
                # `queued` until the close lands: cut here, it reads as the writer's opening (by_hand), never a person's
                self.set_issue(j["n"], open_=True, labels=["job"] + person_labels(data, own=("job",)) + ["queued"])
                is_open = True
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
        # a newest one pruned since stays the newest till a later put
        rank = {n: (n not in jobs or key in (jobs[n].get("steps") or []), at, n) for n, at in ((s["newest"] or "", s["newest_at"]), (job, put))}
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
        s.pop("lost", None)
        return data

    def doc_sweep(self):
        """Every open step whose doc on main reads it done closed (superseded: as not planned), with one comment, at most
        every DOC_EVERY: the road for a landing whose `Closes` GitHub did not take. The comment is owed from its close on.
        A step is `settled` once seen closed with its doc done: one a person opens again after that stays open, while one
        closed too early and opened again still closes here, and so does one whose doc reads it undone meanwhile, which
        is owed the label of its newest job, or `planned`. A settled one is read again only for a label a live job owes it.
        Whether the sweep was due."""
        if 0 <= now() - self.st["checked"] < DOC_EVERY:
            return False
        self.st["checked"], said = int(now()), False
        for key, s in sorted(self.st["steps"].items()):
            repo, _doc, sid = step_parts(key)
            if self.guarded(repo) or s.get("lost"):
                continue
            if not s.get("say") and not keel() and not s.get("settled"):
                if not said:
                    self.out("helm issues: keel not installed or not loading; no step closes from its doc")
                said = True
                continue   # a later step's owed comment needs no keel
            words, was = {} if s.get("say") else self.plan(ship_of(key)).get("words", {}), repr(s)
            try:   # a word keel does not read (None) says nothing; a plan that reads and lacks the step does, and one that has it back
                gone = words and sid not in words and not s.get("settled") and self.alone(key, s)
                back = s.get("removed") is True and sid in words and "not started"
                self.sweep_step(key, s, "removed" if gone else words.get(sid) or back or None)
            except Gone:
                self.step_gone(key, s)
            self.kept("steps", key, was)
        return True

    def alone(self, key, s):
        """Whether no job ran step KEY, its row S: the ship's own issue, which closes when the plan drops the step. The map
        forgets old jobs, so a row read back on a new host is judged by its sub-issues, asked once. One closed so
        already, its answer lost, is still that, whatever job named it since."""
        if s.get("removed") is True and not s["open"]:
            return True
        if s["newest"] or s.get("ran") or self.live_word(key):
            return False
        if s.get("read_back"):
            s["ran"] = bool(self.listed("/repos/%s/issues/%d/sub_issues?per_page=100" % (self.repo, s["n"])))
            del s["read_back"]
        return not s.get("ran")

    def kept(self, rows, key, was):
        """The state saved where row KEY of ROWS reads other than WAS, its repr before: an idle sweep writes no file."""
        if repr(self.st[rows].get(key)) != was:
            self.save()

    def step_gone(self, key, s):
        """Nothing to close on step KEY's issue, which is gone: made anew should a job follow it or its ship sail. A row S
        that stays is `lost`: read for its doc and its blockers no more, until a job's word finds it there again."""
        if key in self.st["steps"] and not self.lose(self.st["steps"], key):
            s["settled"] = s["lost"] = True
            for k in "say", "born", "removed":
                s.pop(k, None)

    def plan(self, ship):
        """SHIP's plan as its doc on main reads (doc_plan), read once a pass."""
        if ship not in self.plans:
            repo, _, doc = ship.partition(":")
            self.plans[ship] = doc_plan(repo, doc)
        return self.plans[ship]

    def sweep_step(self, key, s, word):
        """Step KEY, its row S, by the WORD its doc says of it: doc_sweep's rules."""
        if not s.get("say"):
            if word == "done" and s.get("removed") is True:   # closed as dropped, and done after all
                self.read_step(s)
                if s["open"]:
                    del s["removed"]   # settled, where a person opened it
                else:   # GitHub takes another reason with a change of state alone
                    s.pop("settled", None)
                    if not self.back(s):
                        return
            if word and word not in STEP_SHUT and s.pop("settled", None):
                last = s.get("want") or s["state"]   # said since the close from its doc, which cleared both
                s["want"] = self.live_word(key) or (last if last in ("stopped", "lost") else "planned")
                self.save()   # taken up again; a doc that does not read (no word) says nothing
            if word and word not in STEP_SHUT:
                if s.pop("born", None) and not s["state"]:   # its close was cut, and it is not done after all
                    s.setdefault("want", self.live_word(key) or "planned")
                    s["removed"] = "born"   # or that close landed, its answer lost
                if s.get("removed") and not self.back(s):
                    return
            if word not in STEP_SHUT or s.get("settled"):
                if s.get("want") and (not s.get("settled") or self.live_word(key)):
                    self.relabel(key, s["want"])
                return
            data = self.read_step(s)
            if not s["open"] and s.pop("born", None):
                s["removed"] = "born"
            if word == "removed" and s["open"]:
                s["removed"] = True
                self.save()   # before the close, whose answer may be lost
            elif word == "removed" and s.get("removed"):   # that close landed: its comment is owed yet
                s["say"] = word
            if s["open"]:
                try:
                    self.set_issue(s["n"], open_=False, reason="completed" if word == "done" else "not_planned",
                                   labels=["step"] + person_labels(data, own=("step",)))
                    s.update(open=False, state=None)
                    if s.pop("born", None):
                        s["removed"] = "born"   # `back` opens it, should its doc read it undone
                    else:
                        s["say"] = word
                except Refused:
                    if not self.give_up(s, word, "close_tries"):
                        return
                    s.pop("removed", None)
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

    def back(self, s):
        """Step S, closed here as its plan dropped it or made closed, open again now the plan has it undone, with the label it is owed. False
        where a 422 leaves that owed."""
        data, label = self.read_step(s), s.get("want") or "planned"
        if not s["open"]:
            try:
                self.set_issue(s["n"], open_=True, labels=["step"] + person_labels(data, own=("step",)) + [label])
                s.update(open=True, state=label)
                s.pop("want", None)
            except Refused:
                if not self.give_up(s, label, "open_tries"):
                    return False
        for k in "removed", "open_tries":
            s.pop(k, None)
        self.save()
        return True

    def ship_sweep(self, due):
        """Each ship brought to what its doc on main reads: all of them where the docs' sweep was DUE, else those this pass
        opened a step of. A ship is any doc one of whose steps a put named, its steps' issues gone since or not; one that does not read waits."""
        for key in sorted({ship_of(k) for k in self.st["steps"]} | set(self.st["ships"]) if due else self.new):
            plan = {} if self.guarded(key.partition(":")[0]) else self.plan(key)
            if not plan.get("steps") or (self.st["ships"].get(key) or {}).get("lost"):
                continue
            if now() - self.started > PASS_MAX:
                raise Stop("the pass ran %d s" % PASS_MAX)
            was = repr(self.st["ships"].get(key))
            try:
                self.sail(key, plan, due)
            except Gone:   # made anew at its next sweep; a row that stays is left alone
                if key in self.st["ships"] and not self.lose(self.st["ships"], key):
                    self.st["ships"][key]["lost"] = True
            except Refused:
                self.counts["refused"] += 1
            self.kept("ships", key, was)

    def sail(self, key, plan, due):
        """Ship KEY as PLAN reads: its issue, each step's under it, an open step's blockers, its table (a new ship's, else where
        the sweep was DUE), and its close, where the doc's word reads. Each
        write is kept as it lands, so a pass that ends between two goes on there. A closed ship read back after a move
        stays as it is while its doc reads so."""
        shut, steps = SHIP_SHUT.get(plan.get("word")), self.st["steps"]
        rows = {"%s#%s" % (key, x["id"]): x for x in plan["steps"]}   # an id written twice reads its last line
        ship = self.st["ships"].get(key)
        if ship and ship["kids"] is None:
            if shut and not ship["open"]:
                return
            ship["kids"] = [x.get("id") for x in self.listed("/repos/%s/issues/%d/sub_issues?per_page=100" % (self.repo, ship["n"])) if isinstance(x, dict)]
        if not ship:
            title = "Ship: %s (%s)" % (re.split(r"\s+[—–]\s+", plan["title"])[0], key.partition(":")[0])
            ship = dict(self.create("ship", key, title, self.ship_body(key, plan, rows), ["ship"]), open=True, kids=[], sent=None)
            self.st["ships"][key] = ship
            self.save()
        ship["plan"] = sorted(rows)   # the steps its Status on the Project is read from
        for k, x in rows.items():
            was = repr(steps.get(k))
            try:
                s = self.step_issue(k, x["status"])
                if s.get("born"):
                    self.sweep_step(k, s, x["status"])
                if s["id"] not in ship["kids"]:
                    self.hang(ship["n"], s["id"], moved=key in self.st["lost"])
                    if self.st["ships"].get(key) is not ship:
                        return   # gone: made anew at the next sweep
                    ship["kids"].append(s["id"])
                    self.save()
            except Gone:
                self.step_gone(k, steps.get(k))
            except Refused:
                self.counts["refused"] += 1
            self.kept("steps", k, was)
        for k, x in rows.items():
            if k in steps and steps[k]["open"] and not (steps[k].get("settled") or steps[k].get("lost")):
                self.block(k, steps[k], [steps[a]["id"] for a in ("%s#%s" % (key, a) for a in x["after"]) if a in rows and a in steps and a != k])
        text = self.ship_body(key, plan, rows)
        if digest(text) != ship["sent"] and (due or not ship["sent"]):
            try:
                self.rewrite_body("ship", key, ship["n"], text)
            except Refused:
                self.counts["refused"] += 1
            ship["sent"] = digest(text)
            self.save()
        # `open` is the doc's word as last written: a person's close or reopening stands until it changes. `sending` stands
        # while a write is out: one with no answer is sent again, whatever the doc says by then
        if plan.get("word") and (ship.get("sending") or ship["open"] == bool(shut)):
            ship["sending"] = True
            self.save()
            try:
                self.set_issue(ship["n"], open_=not shut, reason=shut)
            except Refused:
                if not self.give_up(ship, shut):
                    return
            ship["open"] = not shut
            del ship["sending"]

    def block(self, key, s, want):
        """Step KEY's issue blocked by the issues of ids WANT, and by no other step of its ship. `blocked` holds the ids that
        stand, and leaves the row while a write is out: one whose answer was lost, and a new host, read them from GitHub.
        A 422 reads as done (it stands already), and so does a blocker that is gone."""
        path = "/repos/%s/issues/%d/dependencies/blocked_by" % (self.repo, s["n"])
        try:
            if s.get("blocked") is None:
                own = {r["id"] for k, r in self.st["steps"].items() if ship_of(k) == ship_of(key)}
                s["blocked"] = [x["id"] for x in self.listed(path + "?per_page=100") if isinstance(x, dict) and x.get("id") in own]
            have = s["blocked"]
            for one in [i for i in want if i not in have] + [i for i in have if i not in want]:
                s.pop("blocked", None)
                self.save()
                try:
                    if one in want:
                        self.call("POST", path, {"issue_id": one})
                    else:
                        self.call("DELETE", "%s/%d" % (path, one))
                except Refused:
                    pass
                except Gone:
                    self.read_issue(s["n"])   # the blocker, or the step itself
                (have.append if one in want else have.remove)(one)
                s["blocked"] = have
                self.save()
        except Gone:
            self.step_gone(key, s)
            self.save()

    def ship_body(self, key, plan, rows):
        """The writer's text of ship KEY's issue: its doc, its page and a row for each step (ROWS, by key), from the map."""
        repo, _, doc = key.partition(":")

        def link(text, url):
            return "[%s](%s)" % (text, url) if url else text

        table = []
        for k, x in rows.items():
            s = self.st["steps"].get(k) or {}
            m = re.match(r"done (?:\d{4}-\d\d-\d\d )?([^\s/]+/\S+)", x["status_text"])
            branch = s["newest"].split("|", 1)[1].rpartition("|")[0] if s.get("newest") else m and m.group(1).rstrip(".,;:)")
            found = plan["repo_url"] and branch and "%s/pulls?q=%s" % (plan["repo_url"], urllib.parse.quote("is:pr head:" + branch, safe=""))
            table.append("| %s — %s%s | %s | %s |" % (
                link(x["id"], plan["url"] and "%s?plain=1#L%d" % (plan["url"], x["line"] + 1)), cell(x["what"], 120).replace("|", "\\|"),
                " · #%d" % s["n"] if s.get("n") else "", self.step_now(x, s).replace("|", "\\|"), link("by branch", found) if found else ""))
        page = self.page(repo, doc)
        about = ["Doc: " + link("`%s`" % code(doc), plan["url"])] + ([link("page", page)] if page else []) + ([cell(plan["status"], 300)] if plan["status"] else [])
        return "Ship: **%s**\n%s\n\n| Step | Now | PR |\n| --- | --- | --- |\n%s\n\n%s" % (
            cell(plan["title"], 300), " · ".join(about), "\n".join(table), key_line("ship", key))

    def step_now(self, x, s):
        """What the table says of step X, its row S: its plan's word once that ends it, else its label, with the host and the
        time of its newest job's last word, or what it waits for."""
        if x["status"] in STEP_SHUT:
            return " ".join([x["status"], *re.findall(r"^done (\d{4}-\d\d-\d\d)", x["status_text"])])
        if not s.get("open", True):
            return "closed"
        state, j = s.get("state") or "planned", self.st["jobs"].get(s.get("newest")) or {}
        if state == "planned":
            return " · ".join([state] + (["after " + cell(", ".join(x["after"]))] if x["after"] else []))
        return " · ".join([state] + ([cell(j["host"], 40)] if j.get("host") else []) + ([sf_clock(j["said_at"], "%m-%d %H:%M")] if j.get("said_at") else []))

    def page(self, repo, doc):
        """The address of DOC's spacesheep page, by keel's pins of this host and of its peers as last read, or None."""
        if self.pages is None:
            import doc_pages
            try:
                self.pages = doc_pages.Pages(keel().pins(), doc_pages.peer_pins())
            except Exception:   # noqa: BLE001  # cq: broad-except pins that do not read cost the ship its page's link alone
                self.pages = doc_pages.Pages({})
        return (self.pages.find(repo, "main", doc) or {}).get("url", "").replace("@", "%40") or None

    def project(self):
        """The Project's ids, {"id", "status_id", "host_id", "options": {state in small letters: id}}, or None: helm/ships-project
        names none, or one this token may not write or that lacks a field, asked again after PROJECT_RETRY. Ids read
        before stay where a later read is refused in passing."""
        lines, why = home.config_read_key("helm/ships-project")
        spec = home.parse_project_spec(lines[0], default_owner=self.repo.split("/")[0]) if not why and lines and len(lines) == 1 else None
        if not spec:
            return None
        p = self.st["project"]
        if p.get("spec") != spec[4] or not 0 <= now() - p["at"] < (PROJECT_EVERY if p.get("id") else PROJECT_RETRY):
            held, p = p if p.get("spec") == spec[4] and p.get("id") else None, {"spec": spec[4], "at": int(now())}
            try:
                if lines[0].strip().isdigit():
                    raise ValueError("a number alone names no owner: write user/<login>/<n> or org/<login>/<n>")
                if self.dry:
                    got = {"id": "project", "fields": {"nodes": [{"name": "Host", "id": "Host"}, {"name": "Status", "id": "Status", "options": [
                        {"name": x, "id": x} for x in home.STATUS_OPTION_NAMES]}]}}
                else:
                    query = home.PROJECT_QUERY.replace("      closed\n", "      closed\n      viewerCanUpdate\n", 1)
                    got = (self.gql(query % spec[0], {"login": spec[2], "number": spec[3]}, write=False).get(spec[0]) or {}).get("projectV2") or {}
                if got.get("closed") or got.get("viewerCanUpdate") is False:
                    raise ValueError("closed" if got.get("closed") else "the token may not write it")
                fields = {str(f.get("name")).lower(): f for f in got["fields"]["nodes"] if isinstance(f, dict)}
                p.update(id=got["id"], status_id=fields["status"]["id"], host_id=fields["host"]["id"],
                         options={o["name"].lower(): o["id"] for o in fields["status"]["options"]})
                lacks = [x for x in home.STATUS_OPTION_NAMES if x.lower() not in p["options"]]
                if lacks:
                    self.out("helm issues: the Project %s has no Status option for %s; such a Status is not written" % (spec[4], ", ".join(lacks)))
            except (Refused, KeyError, TypeError, ValueError) as e:
                if held and isinstance(e, Refused) and not isinstance(e, NoScope):
                    p = dict(held, at=int(now()) - PROJECT_EVERY + PROJECT_RETRY)
                else:
                    self.no_project(spec[4], e)
            self.st["project"] = p   # only now: a read with no answer is asked again next pass
            self.save()
        return p if p.get("id") else None

    def no_project(self, spec, why):
        self.out("helm issues: the Project %s does not answer as `setup --check` wants it (%s); the labels alone carry the state" % (spec, why))

    def board_sweep(self):
        """Every ship, step and day on the Project with its Status, and a step with its newest job's Host, where the map says
        other than was last written there; never a job. An item GitHub refuses is tried in SETTLE_TRIES passes; one it
        refuses for the token's scope sets the Project aside for PROJECT_RETRY."""
        p = self.project()
        if not p:
            return
        rows = [("", d, None if d.get("open", True) else "Done", "") for _, d in sorted(self.st["days"].items())]
        states = {}
        for k, s in sorted(self.st["steps"].items()):
            j = self.st["jobs"].get(s["newest"])   # one the map holds no more, or whose claim the log forgot, leaves the Host as it stands (None)
            rows.append((k, s, s["state"] if s["open"] else "Done", code(j["host"] or "", 40) if j and "host" in j else None))
            if s["open"] and k in (self.st["ships"].get(ship_of(k)) or {}).get("plan", [k]):
                states.setdefault(ship_of(k), set()).add(s["state"])
        for k, r in sorted(self.st["ships"].items()):
            rows.append((k, r, next((x for x in SHIP_STATES if x in states.get(k, ())), "planned") if r["open"] else "Done", ""))

        def turn(r):   # a known item first, as an add may meet the hour's limit; the one that met NoScope last goes last
            b = r[1].get("board") or {}
            return "barred" in r[1], b.get("project") != p["id"] or not b.get("on")
        for key, row, status, host in sorted(rows, key=turn):
            if row.get("open", True):
                row.pop("off", None)
            b = row.get("board") or {}
            on, here = b.get("on") or b.get("left"), b.get("project") == p["id"]
            if here and on and on[0] == status and host in (None, on[1]) or row.get("off") or (key and self.guarded(key.partition(":")[0])):
                continue
            if now() - self.started > PASS_MAX:
                raise Stop("the pass ran %d s" % PASS_MAX)
            was = repr(row)
            try:
                self.put_item(p, row, status, host)
                for k in "board_tries", "barred":
                    row.pop(k, None)
            except NoScope as e:   # the token's, not the item's: no try is counted
                row["barred"] = True
                self.no_project(p["spec"], e)
                self.st["project"] = {"spec": p["spec"], "at": int(now())}
                self.save()
                return
            except (Gone, Refused):
                if self.give_up(row, [status, host], "board_tries"):
                    row["board"] = {"project": p["id"], "on": None, "left": [status, host]}
                p["at"] = 0   # its ids may have changed: read again
            if repr(row) != was:
                self.save()

    def put_item(self, p, row, status, host):
        """ROW's issue on Project P, then its two fields in one call, a blank one cleared. The add gives an item that is there
        already back with what it reads, so it is asked wherever that is not known: on a new host, and after a field
        write with no answer or a no (`on` is None while one is out)."""
        b = row.get("board") or {}
        if b.get("project") != p["id"] or not b["on"]:
            node = row.get("node") or self.read_issue(row["n"]).get("node_id")
            got = self.gql(ADD_ITEM, {"project": p["id"], "content": node}, content=True).get("addProjectV2ItemById") or {}
            item = {"id": "item"} if self.dry else got.get("item") or {}
            if not item.get("id"):
                raise Refused("GitHub named no Project item")
            reads = (item.get("status") or {}).get("name")
            b = row["board"] = {"project": p["id"], "item": item["id"], "on": [
                next((x for x in home.STATUS_OPTION_NAMES if x.lower() == str(reads).lower()), reads), (item.get("host") or {}).get("text") or ""]}
            self.save()
        on, names, inputs = list(b["on"]), [], {}
        for i, (name, field, want, value) in enumerate((("status", p["status_id"], status, {"singleSelectOptionId": p["options"].get(str(status).lower())}),
                                                        ("host", p["host_id"], on[1] if host is None else host, {"text": host}))):
            if want == on[i] or want and None in value.values():
                continue   # as it was, or a state the Project's Status has no option for
            verb = "update" if want else "clear"
            names.append(("$%s: %sProjectV2ItemFieldValueInput!" % (name, verb.capitalize()),
                          "%s: %sProjectV2ItemFieldValue(input: $%s) { clientMutationId }" % (name, verb, name)))
            inputs[name] = dict({"projectId": p["id"], "itemId": b["item"], "fieldId": field}, **({"value": value} if want else {}))
            on[i] = want
        if names:
            b["on"] = None
            self.save()
            self.gql("mutation(%s) {\n  %s\n}" % (", ".join(a for a, _ in names), "\n  ".join(x for _, x in names)), inputs)
            b["on"] = on

    def live_word(self, key):
        """The last label the newest job still on step KEY gave it, while that job is open; else None."""
        on = [(o["put"], n) for n, o in self.st["jobs"].items() if key in (o.get("steps") or []) and o.get("said")]
        j = self.st["jobs"][max(on)[1]] if on else {}
        return j.get("said") if j.get("open") else None

    def settle_owed(self):
        """Every state an earlier pass left owed, before this pass's lines; a repo guarded since stays unwritten."""
        for job, j in sorted(self.st["jobs"].items()):
            if (j.get("owed") or j.get("follow") or j.get("left") or j.get("moved") or not j["hung"] or self.strays(j) or self.astray(j)) and not self.guarded(job):
                self.job = job
                self.settle(job, j)
        self.job = None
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


def limits(d):
    """What state D holds of GitHub's limits on the account, which outlive any map: none where it does not read."""
    try:
        return {"not_before": int(d["not_before"]), "asked": int(d["asked"]), "content": [int(t) for t in d.get("content") or []]}
    except (ValueError, KeyError, TypeError, OverflowError):
        return {"not_before": 0, "asked": 0, "content": []}


def leave(d):
    """The state in folder D, if one stands, out of the way as `state.left.json`, GitHub's limits kept in `arming.json`."""
    try:
        text = (d / "state.json").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return
    try:
        kept = limits(json.loads(text))
    except (ValueError, RecursionError):
        kept = limits(None)
    (d / "arming.json").write_text(json.dumps(kept) + "\n", encoding="utf-8")
    os.replace(d / "state.json", d / "state.left.json")


def no_person():
    """What says no person is at this command, or None. No marker proves nobody: an ssh, a cron job and a launchd job
    carry none, so without the CLI's word a terminal has to stand on stdin."""
    if by_itself() or os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "1":
        return by_itself()
    try:
        return None if sys.stdin and sys.stdin.isatty() else "no terminal on stdin"
    except (OSError, ValueError):
        return "stdin does not read"


def by_itself():
    """What says no person started this process, or None: the unattended markers, dispatch's own, and a session the CLI
    itself calls unattended."""
    return home.unattended() or next((n for n, bad in (("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", None), ("CLAUDE_CODE_SESSION_ATTENDED", "0"))
                                      if os.environ.get(n) and bad in (None, os.environ[n])), None)


def may_write(out, err):
    """(ships repo, None) where a real pass may run here, else (None, its exit code), said."""
    if by_itself():
        err("helm issues: pass refuses an unattended caller until S5")
        return None, 3
    verdict, _home, line = _common().role_host("desk")
    if verdict in ("standby", "skip"):   # its timer stays loaded there: one line, no failure, armed or not
        out("helm issues: %s" % line)
        return None, 0
    repo, host, unset = config()
    armed, why = home.config_read_key("helm/issues-armed")
    if why or armed != ["yes"]:
        err("helm issues: pass is not armed (helm/issues-armed); S5 arms it")
        return None, 3
    if unset:
        err("helm issues: %s" % unset)
        return None, 4 if unset.startswith("refused:") else 3   # a closed role is a registry that does not read
    if this_host() != host:
        err("helm issues: this is %s; the writer runs on %s (helm/issues-host) alone" % (this_host(), host))
        return None, 3
    return repo, None


def run_pass(dry=False, out=print, err=None):
    """Exit 3: not armed/attended/on its host; 4: unread input; 5: GitHub ended the pass. DRY runs anywhere and for any
    caller: it holds no token and asks GitHub nothing."""
    err = err or (lambda m: print(m, file=sys.stderr))
    if dry:
        repo, _host, why = config()
        if not repo:
            err("helm issues: %s" % why)
            return 3
    else:
        repo, code_ = may_write(out, err)
        if not repo:
            return code_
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
    tok = None if dry else machine_token(registry)
    if not (dry or tok):
        err("helm issues: no machine token here (or the registry does not read); nothing written")
        return 4
    d = state_dir()
    d.mkdir(parents=True, exist_ok=True)
    with open(d / ("dry.lock" if dry else "pass.lock"), "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            out("helm issues: a pass is running")
            return 0
        try:
            w = Writer(repo, tok, registry, out=out, dry=dry)
        except StateUnread as e:
            err("helm issues: the state does not read (%s); nothing written" % e)
            return 4
        try:
            if w.overtaken():
                out("helm issues: another host wrote since the last pass here: the map is read back from the issues")
                leave(d)
                w = Writer(repo, tok, registry, out=out)
        except Stop as e:
            w.save()   # with the time GitHub asked to wait
            err("helm issues: the pass ended: %s" % e)
            return 5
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
            out("helm issues: %d line(s) written in %d write(s) (%d content); %d of jobs this writer never saw put; %d of guarded repos skipped%s%s" % (
                c["lines"], c["writes"], c["content"], c["unknown"] + c["skipped"], c["guarded"],
                "; %d refused (an issue gone or locked, or a write GitHub will not take)" % c["refused"] if c["refused"] else "", " (dry run: nothing written)" if dry else ""))
        return 0


def pct(xs, p):
    """The nearest-rank percentile P of XS, None of none."""
    return sorted(xs)[max(0, math.ceil(p * len(xs)) - 1)] if xs else None


def call_rows(since):
    """The calls the writer recorded from SINCE on, the set-aside file's first."""
    rows = []
    for name in "writes.jsonl.1", "writes.jsonl":
        try:
            text = (state_dir() / name).read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            continue
        for line in text.splitlines():
            try:
                x = json.loads(line)
            except (ValueError, RecursionError):
                continue   # a line cut by a kill
            if isinstance(x, dict) and type(x.get("at")) is int and x["at"] >= since:
                rows.append(x)
    return rows


def report(as_json=False, days=7, out=print, err=None):
    """G2 to G5 over the last DAYS days, from the writer's own record of its calls. Exit 4: it does not read."""
    err = err or (lambda m: print(m, file=sys.stderr))
    if not days > 0:
        err("helm issues report: --days takes a number above 0")
        return 2
    try:
        rows = call_rows(now() - days * 86400)
    except OSError as e:
        err("helm issues report: the call record does not read (%s)" % e)
        return 4
    calls = [x for x in rows if not x.get("found")]   # one found after its lost answer is that call's, landed
    landed = {}   # a refused try wrote no line; one found by its marker after its save alone was lost is there twice
    for i, x in enumerate(rows):
        if x.get("content") and 200 <= (x.get("status") or 0) < 300:
            landed.setdefault(x.get("tag") or i, x)
    landed = list(landed.values())
    lags = [v / 60 for x in landed for v in x.get("lag") or []]
    per_job, hours = {}, {}
    for x in calls:
        if x.get("job"):
            per_job[x["job"]] = per_job.get(x["job"], 0) + 1
    for x in landed:
        hours[x["at"] // 3600] = hours.get(x["at"] // 3600, 0) + 1
    span = max(1, (now() - min(x["at"] for x in rows)) / 86400) if rows else 1   # a writer armed yesterday has one day to divide by
    res = {"days": days, "calls": len(calls), "lines": len(lags),
           "g2_median_min": pct(lags, 0.5), "g2_p90_min": pct(lags, 0.9), "g2_p95_min": pct(lags, 0.95), "g2_p99_min": pct(lags, 0.99),
           "g3_calls_a_day": round(len(calls) / span, 1), "g3_calls_per_job_median": pct(list(per_job.values()), 0.5),
           "g3_content_peak_hour": max(hours.values(), default=0), "g4_mentions": 0, "g5_model_calls": 0}
    if as_json:
        out(json.dumps(res, sort_keys=True))
        return 0

    def f(k):
        return "-" if res[k] is None else "%.4g" % res[k]
    out("helm issues report: the last %g day(s), %d call(s), %d line(s) written (%s)" % (days, len(calls), len(lags), state_dir() / "writes.jsonl"))
    out("G2 minutes from a move to its line: median %s, p90 %s (targets 2, 5); p95 %s, p99 %s (watch 10, 20)" % tuple(
        f("g2_%s_min" % k) for k in ("median", "p90", "p95", "p99")))
    out("G3 calls a day %s (target 1600); a job, median %s (15); content writes in the peak hour %s (100 of 500)" % (
        f("g3_calls_a_day"), f("g3_calls_per_job_median"), f("g3_content_peak_hour")))
    out("G4 mentions 0: a write that holds one is refused before it is sent")
    out("G5 model calls 0: the writer calls none")
    return 0


def module_dir():
    """The module in the main checkout: a worktree's own goes when its branch lands (as install.sh names it)."""
    here = Path(__file__).resolve().parent.parent
    try:
        r = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return here
    top = Path(r.stdout.strip()) if r.returncode == 0 else here
    return top.parent / "modules" / "helm" if top.name == ".git" and (top.parent / "modules" / "helm").is_dir() else here


def timer_plist():
    """The timer's job: a pass every INTERVAL seconds, with the config and the registry of whoever installs it, since a
    scheduled job inherits none of its installer's environment."""
    env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:%s/.local/bin" % Path.home()}
    env.update({k: os.environ[k] for k in ("REGATTA_CONFIG", "REGATTA_HOME", "CLAUDE_REPOS_JSON", "HELM_ISSUES_STATE") if os.environ.get(k)})
    log = str(state_dir() / "timer.log")
    return dict({"Label": TIMER_LABEL, "ProgramArguments": ["/usr/bin/python3", str(module_dir() / "libexec" / "helm"), "issues", "pass"],
                 "StartInterval": INTERVAL, "RunAtLoad": True, "EnvironmentVariables": env,
                 "StandardOutPath": log, "StandardErrorPath": log}, **_common().launchd_session_keys())


class Launcher:
    """The timer's job in launchd, or in systemd's user manager through wharf-runs' systemd-launchctl."""

    def __init__(self):
        self.lc = os.environ.get("HELM_LAUNCHCTL") or str(sys.platform != "darwin" and helmlib.peer("systemd-launchctl") or "launchctl")
        self.path = Path(os.environ.get("HELM_LAUNCH_DIR") or Path.home() / "Library" / "LaunchAgents") / (TIMER_LABEL + ".plist")
        self.domain = _common().launchd_domain()
        self.absent = self.lc == "launchctl" and sys.platform != "darwin" and not os.environ.get("HELM_LAUNCHCTL")

    def run(self, *a):
        try:
            r = subprocess.run([self.lc, *a], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            return r.returncode, (r.stderr or r.stdout or "").strip()[:200]
        except (OSError, subprocess.TimeoutExpired) as e:
            return 127, e.__class__.__name__

    def loaded(self):
        """True, False, or None where the launcher did not answer: that is no word that the job is gone."""
        rc, said = self.run("print", "%s/%s" % (self.domain, TIMER_LABEL))
        return True if rc == 0 else False if "could not find" in said.lower() else None

    def refusal(self):
        """Why wharf-runs' jobguard keeps this process off the launcher (a scratch HOME's job never reaches the real one)."""
        guard = helmlib.peer("jobguard.py")
        if not guard:
            return "wharf-runs' jobguard.py is not installed; no job is loaded or removed without it"
        try:
            r = subprocess.run([sys.executable, str(guard), "check", self.lc, str(self.path), "--timed"], capture_output=True, text=True,
                               timeout=60, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            return "jobguard did not answer (%s)" % e.__class__.__name__
        return (r.stderr or r.stdout).strip()[:200] or "refused by jobguard" if r.returncode else None

    def unload(self):
        """The job out of the launcher: a bootout returns before it is gone, and one that failed may leave it. False where
        it may be there still."""
        self.run("bootout", "%s/%s" % (self.domain, TIMER_LABEL))
        for _ in range(UNLOAD_WAIT * 2):
            if self.loaded() is False:
                return True
            time.sleep(0.5)
        return False

    def load(self, data):
        """DATA the job's plist, loaded where none is; else why not."""
        try:
            if not self.path.exists() or self.path.read_bytes() != data:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_name(self.path.name + ".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, self.path)
        except OSError as e:
            return "its plist does not write (%s)" % e
        for wait in 2, 0:   # launchd may refuse one just booted out: once more
            _, said = self.run("bootstrap", self.domain, str(self.path))
            if self.loaded():   # asked, whatever the word: a launcher that timed out may have loaded it
                return None
            time.sleep(wait)
        return "%s bootstrap failed: %s" % (self.lc, said)


def timer(mode, out=print, err=None):
    """`helm issues timer --plist | --check | --install | --remove`. Exit 1: the launcher; 3: not the issues host; 6: an
    unattended caller, who installs and removes nothing. A failed install puts back the job that was there, bar one the launcher took too long
    to let go, which the line says."""
    err = err or (lambda m: print(m, file=sys.stderr))
    if mode == "plist":
        out(plistlib.dumps(timer_plist()).decode().rstrip("\n"))
        return 0
    job = Launcher()
    if mode == "check" and job.absent:
        out("timer: wharf-runs' systemd-launchctl is not installed; no job is loaded here without it")
        return 0
    if mode == "check":
        on = job.loaded()
        out("timer: " + ("loaded (%s, every %d s)" % (TIMER_LABEL, INTERVAL) if on else "%s did not answer" % job.lc if on is None else
                         "its plist is written but not loaded (%s)" % job.path if job.path.exists() else "off"))
        return 0
    if no_person():
        err("helm issues timer: refused, an unattended caller (%s): the owner puts it on or takes it off" % no_person())
        return 6
    if mode == "install":
        verdict, _home, line = _common().role_host("desk")
        if verdict in ("skip", "closed"):   # a standby loads it too: its passes skip until the role moves there
            err("helm issues timer: %s" % line)
            return 3
        _repo, host, why = config()
        if why or (not verdict and this_host() != host):
            err("helm issues timer: %s" % (why or "this is %s; the timer goes on %s (helm/issues-host)" % (this_host(), host)))
            return 3
    why = job.refusal()
    if why:
        err("helm issues timer: %s" % why)
        return 1
    if mode == "install":   # all that can fail before the old job goes
        try:
            state_dir().mkdir(parents=True, exist_ok=True)   # its log's folder: the launcher makes none
            was, new = job.path.read_bytes() if job.path.exists() else None, plistlib.dumps(timer_plist())
        except OSError as e:
            err("helm issues timer: %s; nothing changed" % e)
            return 1
    if not job.unload():
        err("helm issues timer: %s has not left the launcher after %d s and may yet; its plist stays as it is (%s): ask `timer "
            "--check`, and run this again" % (TIMER_LABEL, UNLOAD_WAIT, job.path))
        return 1
    if mode == "remove":
        if job.path.exists():
            job.path.unlink()
        out("helm issues: removed %s" % TIMER_LABEL)
        return 0
    why = job.load(new)
    if why:
        if not job.unload():   # it may have loaded and not said so
            why += "; the job may be loaded all the same: `timer --check`, then `timer --remove`"
        elif not was:
            job.path.unlink(missing_ok=True)
        elif job.load(was):
            why += "; the job before it did not load again (%s)" % job.path
        else:
            why += "; the job before it runs again"
        err("helm issues timer: %s" % why)
        return 1
    out("helm issues: the timer is loaded (%s, every %d s): %s" % (TIMER_LABEL, INTERVAL, job.path))
    return 0

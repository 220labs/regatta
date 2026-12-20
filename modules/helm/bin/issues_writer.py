"""helm issues pass — a job's queue lines under its day's issue (queue-issues S3).

The first pass arms its cursor at the moves log's tip with an empty issue map.
Later passes write one comment per job, with file/index markers and no mentions.
State changes, steps, recovery and timers belong to S7–S10. Until S5 the command
refuses unattended callers and requires helm/issues-armed=yes.
"""
import datetime as dt
from collections import deque
import fcntl
import html
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time

import helmlib
import issues as home

WRITE_GAP = 1.0
ARM_LOOKBACK = 14 * 86400
# The arming dates itself from before its read, less this margin for the hosts' clock skew, so a line another host
# writes while the read runs, into a file the read missed, is pending rather than history.
ARM_SKEW = 120
LOOKBACK = 3 * 86400
PASS_MAX = 600
SF = "America/Los_Angeles"
KINDS = {"build": "build", "finish": "landing"}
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


def sf_clock(t):
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.fromtimestamp(t, ZoneInfo(SF)).strftime("%H:%M")
    except ZONE_ERRORS:
        return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%H:%MZ")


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


def read_moves(since):
    """The moves log from SINCE on, through main's `moves --json --since N`."""
    exe = os.environ.get("HELM_ISSUES_DQ") or helmlib.peer("dispatch-queue")
    if not exe:
        raise Stop("dispatch-queue is not installed here (wharf-runs)")
    try:
        r = subprocess.run([exe, "moves", "--json", "--since", str(int(since))], capture_output=True, text=True,
                           timeout=180, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Stop("dispatch-queue moves: %s" % e.__class__.__name__)
    if r.returncode != 0:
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
            x = {"index": x["index"], "day": x["day"], "host": x["host"], "malformed": True}
        out.append(x)
    return out


TEXT_FIELDS = ("move", "kind", "why", "action", "state", "held", "claimed_by", "priority", "repo", "branch")


def well_formed(x):
    """Whether LINE's fields have the types the writer reads: a line from another version or a hand edit is
    skipped and counted, never a TypeError that stops every later pass on it (as dispatch-queue's moves_rows)."""
    at, ident, fields = x.get("at"), x.get("id"), x.get("fields")
    return (isinstance(x.get("move"), str) and x["move"]
            and type(at) in (int, float)
            and (ident is None or type(ident) in (str, int))
            and (fields is None or (isinstance(fields, list) and all(isinstance(f, str) for f in fields)))
            and all(x.get(k) is None or isinstance(x.get(k), str) for k in TEXT_FIELDS))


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


def in_order(lines):
    """Merge files by time, preserving each file's index order. A cross-host claim waits
    for its matching put in the same second, including any file lines preceding that put."""
    files = {}
    for pos, x in enumerate(lines):
        files.setdefault(fkey(x), []).append((pos, x))
    files = {k: deque(sorted(rows, key=lambda row: row[1]["index"])) for k, rows in files.items()}
    puts = {(x["at"], x.get("id")): fkey(x) for x in lines if x.get("move") == "put" and x.get("id")}
    out = []
    while files:
        ready = []
        for k, rows in files.items():
            _, x = rows[0]
            source = puts.get((x["at"], x.get("id")))
            if x.get("move") != "claim" or source is None or source == k:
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
        if x.get("move") == "put":
            puts.pop((x["at"], x.get("id")), None)
    return out


class Writer:
    def __init__(self, repo, tok, registry, out=print):
        self.repo, self.tok, self.out = repo, tok, out
        self.registry = registry
        self.dir = state_dir()
        self.path = self.dir / "state.json"
        self.st = self.load()
        self.last_write = None
        self.started = now()
        self.counts = {"lines": 0, "writes": 0, "content": 0, "unknown": 0, "guarded": 0, "skipped": 0}

    STATE_TYPES = {"cursor": dict, "sent": list, "jobs": dict, "days": dict, "ids": dict,
                   "armed_at": (int, float), "armed_files": list}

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
        bad = [k for k, t in self.STATE_TYPES.items() if not isinstance(d.get(k), t) or isinstance(d.get(k), bool)]
        if bad:
            raise StateUnread("%s: %s do not read" % (self.path, ", ".join(bad)))
        return d

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.st, sort_keys=True, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def call(self, method, path, body=None, content=False):
        """A write waits one second after the last. Every refused or absent answer ends the pass."""
        write = method != "GET"
        if write:
            for text in (body or {}).get("body"), (body or {}).get("title"):
                if text and MENTION_RE.search(text):
                    raise Stop("refused to post a mention")
            if self.last_write is not None:
                gap = WRITE_GAP - (now() - self.last_write)
                if gap > 0:
                    time.sleep(min(gap, WRITE_GAP))   # a clock stepped back never stretches the gap
        st, data, _ = home.rest(method, path, body, tok=self.tok)
        if write:
            self.last_write = now()
        if not 200 <= st < 300:
            raise Stop("GitHub answered %s to %s %s" % (st or "nothing", method, path))
        if write:
            self.counts["writes"] += 1
            self.counts["content"] += int(content)
        return st, data

    def need(self, st, data, what):
        if not 200 <= st < 300 or not isinstance(data, dict) or not data.get("number") or not data.get("id"):
            raise Stop("%s: GitHub answered no issue identity (%s)" % (what, st))
        return data

    def create(self, kind, key, title, body, labels):
        st, data = self.call("POST", "/repos/%s/issues" % self.repo,
                             {"title": title_text(title), "body": quiet(body), "labels": list(labels)}, content=True)
        data = self.need(st, data, "opening an issue")
        return {"n": data["number"], "id": data["id"]}

    def hang(self, parent, child_id):
        self.call("POST", "/repos/%s/issues/%d/sub_issues" % (self.repo, parent), {"sub_issue_id": child_id})
        return True

    def day_issue(self, day):
        d = self.st["days"].get(day)
        if d:
            return d
        body = "Jobs of %s (San Francisco): each is a sub-issue here.\n\n%s" % (day, key_line("jobs-day", day))
        d = self.create("jobs-day", day, "Jobs %s" % day, body, ["jobs-day"])
        self.st["days"][day] = d
        self.save()
        return d

    def arm(self, rows):
        """Start at the tip with an empty issue map; remember puts only to identify later lines."""
        cursor = {}
        for x in rows:
            k = fkey(x)
            cursor[k] = max(cursor.get(k, 0), x["index"] + 1)
        self.st = {"v": 2, "repo": self.repo, "armed_at": int(self.started) - ARM_SKEW, "cursor": cursor,
                   "armed_files": sorted(cursor), "sent": [], "jobs": {}, "days": {}, "ids": {}}
        for x in in_order([x for x in rows if not x.get("malformed")]):
            self.learn(x)

    def learn(self, x):
        if x.get("move") != "put" or not x.get("id"):
            return None
        repo, branch, kind = x.get("repo"), x.get("branch"), x.get("kind") or "build"
        if not (repo and branch):
            return None
        job = "%s|%s|%s" % (repo, branch, kind)
        self.st["ids"][str(x["id"])] = {"job": job, "at": x.get("at") or 0}
        return job

    def job_of(self, x):
        return self.learn(x) if x.get("move") == "put" else self.job_known(x)

    def job_known(self, x):
        return (self.st["ids"].get(str(x.get("id") or "")) or {}).get("job")

    def guarded(self, job):
        try:
            repo = job.split("|", 1)[0]
            # The registry's `guarded` list, from the same snapshot: helmlib's include_scopes=False road reads only
            # `regatta/guarded`, and main's logbook card skips a repo either list names.
            names = _common().guarded_names(self.registry)
            parts = {p.casefold() for p in re.split(r"[\\/]+", repo) if p}
            return bool(parts & names
                        or _common().confidential_takes(self.registry, repo)
                        or helmlib.guarded(repo, include_scopes=False))
        except Exception:   # noqa: BLE001  # cq: broad-except a guard that cannot judge fails closed
            return True

    def advance(self, rows):
        """Advance each file past contiguous sent lines; keep sent markers beyond a gap."""
        sent, cursor = set(self.st["sent"]), self.st["cursor"]
        by = {}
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
        self.st["sent"] = sorted(m for m in sent if int(m.rpartition(":")[2]) >= cursor.get(m.rpartition(":")[0], 0))

    def pending_rows(self, rows):
        sent = set(self.st["sent"])
        out = []
        for x in rows:
            k = fkey(x)
            if mark(x) in sent or x["index"] < self.st["cursor"].get(k, 0):
                continue
            if not x.get("malformed") and x["at"] < self.st["armed_at"] and k not in self.st["armed_files"]:
                self.st["sent"].append(mark(x))
                continue
            out.append(x)
        return out

    def run(self, rows):
        if self.st is None:
            self.arm(rows)
            self.save()
            self.out("armed at the log's tip: %d file(s), empty issue map" % len(self.st["cursor"]))
            return 0
        try:
            todo = []
            for x in self.pending_rows(rows):
                if x.get("malformed"):
                    self.counts["skipped"] += 1
                    self.st["sent"].append(mark(x))
                else:
                    todo.append(x)
            # Learn puts first: another host's claim can precede its put in this same second.
            for x in todo:
                self.learn(x)
            groups = {}
            for x in todo:
                job = self.job_of(x)
                if not job or self.guarded(job):
                    self.counts["unknown" if not job else "guarded"] += 1
                    self.st["sent"].append(mark(x))
                    continue
                groups.setdefault(job, []).append(x)
            for job, lines in groups.items():
                if now() - self.started > PASS_MAX:
                    raise Stop("the pass ran %d s" % PASS_MAX)
                self.write_job(job, in_order(lines))
            self.st["read_at"] = int(self.started)
        finally:
            self.advance(rows)
            self.save()
        return self.counts["lines"]

    def open_job(self, job, first):
        repo, rest = job.split("|", 1)
        branch, kind = rest.rsplit("|", 1)   # a git branch may hold `|`; a kind (build, finish) never does
        day = sf_day(first["at"])
        parent = self.day_issue(day)
        body = "Job: %s of `%s` in `%s` · implements no step: listed in #%s\n\nEach comment holds the queue's moves for it.\n\n%s" % (
            cell(KINDS.get(kind, kind)), code(branch), code(repo, 100), parent["n"], key_line("job", job))
        got = self.create("job", job, "Job: %s of %s" % (KINDS.get(kind, kind), branch), body, ["job", "queued"])
        j = dict(got, parent=parent["n"], hung=False, day=day, put=first["at"])
        self.st["jobs"][job] = j
        self.save()
        return j

    def write_job(self, job, lines):
        j = self.st["jobs"].get(job)
        if j is None:
            puts = [x for x in lines if x.get("move") == "put"]
            if not puts:
                self.counts["skipped"] += len(lines)
                self.st["sent"].extend(mark(x) for x in lines)
                return
            j = self.open_job(job, puts[0])
        if not j["hung"]:
            j["hung"] = self.hang(j["parent"], j["id"])
            self.save()
        marks = [mark(x) for x in lines]
        tag = "<!-- moves %s -->" % " ".join(marks)
        self.call("POST", "/repos/%s/issues/%d/comments" % (self.repo, j["n"]),
                  {"body": "\n".join(line_text(x) for x in lines) + "\n" + tag}, content=True)
        self.st["sent"].extend(marks)
        self.counts["lines"] += len(lines)
        self.save()


def config():
    """(ships repo, issues host, why): the writer's two keys, read and judged."""
    repo_lines, why = home.config_read_key("helm/ships-repo")
    if why or not repo_lines or len(repo_lines) != 1 or not home.SLUG_RE.match(repo_lines[0]):
        return None, None, "helm/ships-repo is not one <owner>/<repo> line (`helm issues setup --check`)"
    host_lines, why = home.config_read_key("helm/issues-host")
    if why or not host_lines or len(host_lines) != 1 or not home.HOST_RE.match(host_lines[0]):
        return repo_lines[0], None, "helm/issues-host is not one host name (`helm issues setup --check`)"
    return repo_lines[0], host_lines[0].lower(), None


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
    armed, why = home.config_read_key("helm/issues-armed")
    if why or armed != ["yes"]:
        err("helm issues: pass is not armed (helm/issues-armed); S5 arms it")
        return 3
    repo, host, why = config()
    if why:
        err("helm issues: %s" % why)
        return 3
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
            rows = read_moves(read_since(w.st))
        except Stop as e:
            err("helm issues: %s" % e)
            return 4
        try:
            n = w.run(rows)
        except Stop as e:
            err("helm issues: the pass ended: %s" % e)
            return 5
        c = w.counts
        if n or any(c[k] for k in ("unknown", "guarded", "skipped")):
            out("helm issues: %d line(s) written in %d write(s) (%d content); %d of jobs this writer never saw put; %d of guarded repos skipped" % (
                c["lines"], c["writes"], c["content"], c["unknown"] + c["skipped"], c["guarded"]))
        return 0


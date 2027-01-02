"""The fleet's records as Evolve reads them on any host (evolve-any-node-build S8); stdlib, Python 3.9.

A pooled source (`{pool}/<record>` in lenses.json) is this host's own live log beside every other host's published copy,
`<data>/refs/<host mark>/`, which `usage-report pull` fetches with a stamp. With no queue home there are no copies, and
the pool is the live log alone. Here are the copies, the grade of one source over them, and the two wake classes: the
ops desk's verdicts and the calls of repos not cloned on this host.

A grade never takes a file's time for a row's. A wake is judged a host at a time by a mark in the manifest: the newest
time of the scope's rows read from that host, and what each of the scope's projects had there a day (calls, or verdicts).
A day that holds more, or on a published copy other rows, wakes, however late its row was published or stamped, and one
that leaves the window does not. Any host's pass may be judged by the mark, so under a queue home this host's calls and verdicts are read as the others read
them, off its own published copy alone: its day files name subfolders, and its logs hold rows no copy has. One not yet
published when a pass runs wakes the next. The one exception is a scope with a fenced repo, whose verdicts no copy holds:
the desk's host alone can tell it quiet, so there its own log is read. The copies may lie on a network share, so a
child reads them (evolve_wakes.bounded), once a run.

Not seen, and not said: a row the fence dropped at its host, an open project's too where its session also touched a
confidential one (a verdict, where its target did); a host that never published, for a source every host writes; a
builder login's calls, as it publishes no copy; a vendor CLI's work, which is in no day file; a second torn line of the
desk's verdicts.
"""
import csv
import datetime as dt
import functools
import hashlib
import io
import json
import re
from pathlib import Path

import common
import evolve_wakes as wakes

ROOT = "{pool}/"
VERDICTS, INTAKE, FENCE = "ops-verdicts.jsonl", "intake-state.json", "fence.log"
SEEN = "intake.jsonl"   # its rows are touched again: `seen`, then `updated`, dates one, not the day it was made
HOMES = {"desk": "lighthouse/ops-host", "night": "aurora/host"}   # a source's `role`: the config key role_home falls back on
FETCH_FRESH_H = 24     # the tick fetches hourly
FETCH_BOUND = 410      # past usage-report's own bounds: 90 s for its lock, 300 s for the fetch, and 10 s for each layer over it
COPY_FRESH_DAYS = 2    # a host pushes its copy at least once a day: the bound for a source with no fresh_days of its own
WINDOW_DAYS = 14       # what a published copy holds (plumb's records_publish), the day it was made among them
REVIEWS = ("review-gate.jsonl", "build-review.jsonl")   # written under usage-report's data folder, not the log dir
# the records a held copy goes short of: records_publish judges their rows by session (its `only`)
BY_SESSION = (*REVIEWS, FENCE, "limit-changes.jsonl", "branch-sessions.jsonl", "plumb/asks/asks.jsonl", "plumb/asks/overrules.jsonl", "plumb/asks/themes.json")
TORN = "torn"          # stands for the lines of a class that do not parse, which no copy carries
CLOCK_SLACK = 26 * 3600   # seconds a row may be stamped ahead: a date alone is its writer's day, read as midnight here
TAIL = 65536
MARK = re.compile(r"x[0-9a-f]{8}")   # common.own_mark's form


HELD = "%s's copy holds rows back: a source did not read there"


def mark_of(host):
    """HOST's folder under <data>/refs: its row name's mark, as the publisher makes it."""
    return common.own_mark(re.sub(r"[^a-z0-9._-]", "_", host.lower()))


def has_home():
    v = (common.config_line("wharf-runs/queue-repo") or "").strip()
    return bool(v) and v.lower() != "off"


# ---- what one file says: run in the child for a copy, so everything here is JSON -----------------------------------

def _parsed(line, name):
    """The row a LINE holds, None for none: fence.log's live lines are tab-separated, the time first; an intake row's time is
    when ops last saw it."""
    try:
        v = json.loads(line)
    except (ValueError, RecursionError):
        v = {"time": line.split("\t", 1)[0]} if name == FENCE else None
    if name == SEEN and isinstance(v, dict) and (v.get("seen") or v.get("updated")):
        v = dict(v, time=v.get("seen") or v["updated"])
    return v if isinstance(v, dict) else None


def _doc_time(v, when, depth=2):
    """The newest time in a JSON object: its own, else its entries' (the asks' themes hold theirs two levels down)."""
    t = when(v) if isinstance(v, dict) else None
    if t is None and isinstance(v, dict) and depth:
        t = max((x for x in (_doc_time(k, when, depth - 1) for k in v.values()) if x is not None), default=None)
    return t


def newest(path, when, now):
    """The newest time a record file's rows carry, None for no dated row. A row stamped ahead of the clock counts only
    where no other is dated: it would read as fresh long after its writer stopped."""
    def past(row):
        t = when(row)
        return None if t is None or t > now + CLOCK_SLACK else t
    t = _newest(path, past)
    return _newest(path, when) if t is None else t


def _newest(path, when):
    """newest by WHEN alone. Read from the end, further back only while no row there is dated: one coverage row can be
    longer than a first look."""
    with open(path, "rb") as fh:
        size = fh.seek(0, 2)
        if path.suffix == ".json":
            fh.seek(0)
            try:
                return _doc_time(json.loads(fh.read().decode("utf-8")), when)
            except (ValueError, RecursionError):
                return None
        back = TAIL
        while True:
            fh.seek(max(0, size - back))
            rows = (_parsed(x.rstrip("\r"), path.name) for x in fh.read().decode("utf-8", "replace").split("\n") if x.strip())
            t = max((x for x in (when(r) for r in rows if r) if x is not None), default=None)
            if t is not None or back >= size:
                return t
            back *= 16


class Tally:
    """One host's rows of a wake class: each owner's newest time and its weight a day (rows, or calls), and the rows no
    time can place (torn, undated, stamped ahead of the clock) by hash, so each of those wakes once."""

    def __init__(self, now):
        self.now, self.by, self.odd, self.rows = now, {}, {}, {}

    def add(self, owners, t, raw, weight=1, day=None):
        """DAY the row's own, where its time may move past it: None for the UTC day of T."""
        if t is None or owners is None:
            self.odd[hashlib.sha256(raw).hexdigest()[:12]] = owners
            return
        if day is None:
            try:
                day = dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat()
            except (OverflowError, OSError, ValueError):
                self.odd[hashlib.sha256(raw).hexdigest()[:12]] = owners
                return
        if t > self.now:
            self.odd[hashlib.sha256(raw).hexdigest()[:12]] = owners
        for o in owners:
            had = self.by.setdefault(o, [0, {}])
            had[0] = max(had[0], min(t, self.now))
            had[1][day] = had[1].get(day, 0) + weight
            self.rows.setdefault(o, {}).setdefault(day, []).append(hashlib.sha256(raw).hexdigest())

    def out(self):
        """`sums`: a digest of each owner's rows of a day, in no order: two rows of one weight are told apart by it."""
        return {"by": self.by, "odd": self.odd, "sums": {
            o: {d: hashlib.sha256("".join(sorted(rows)).encode()).hexdigest()[:12] for d, rows in days.items()} for o, days in self.rows.items()}}


def _not_here(name):
    """The `copies` row of a host whose stamped copy is gone, or swapped since the stamp: no copy here."""
    return {"name": name, "at": 0, "newest": {}, "missing": [], "unread": [], "left_out": ["calls", VERDICTS], "held": True,
            "verdicts": None, "intake": None}


def window(at, span):
    """The days a copy of SPAN days made AT holds whole: a row it lacks there is gone, not unread."""
    last = dt.datetime.fromtimestamp(at, dt.timezone.utc).date()
    return [(last - dt.timedelta(days=n)).isoformat() for n in range(span)]


def copied(got, torn, at, whole, span):
    """GOT, what read_copy says of a published copy of SPAN days made AT, its verdicts as every host counts them: a torn line, which no
    copy carries, is every scope's (`verdicts`), and a WHOLE copy with no file of them holds none (`none`: no mark comes of
    it, and one there is loses what is gone)."""
    if VERDICTS in torn:
        got["verdicts"] = got["verdicts"] or {"by": {}, "odd": {}}
        got["verdicts"]["odd"][TORN] = None
    if got["verdicts"] is None and whole and VERDICTS in got["missing"]:
        got["verdicts"] = {"by": {}, "odd": {}, "none": True}
    if got["verdicts"]:
        got["verdicts"]["days"] = window(at, span)
    return got


def verdicts(path, when, now):
    """The Tally of an ops-verdicts file; a line that does not read has no known owner, so it is every scope's."""
    got = Tally(now)
    with open(path, encoding="utf-8", errors="surrogateescape") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = _parsed(line, path.name)
            owners = [row.get(k) for k in ("repo", "target") if row.get(k) is not None] if row else None
            if owners is not None and not all(isinstance(o, str) for o in owners):
                owners = None
            got.add(owners and sorted(set(owners)), when(row) if row else None, line.encode("utf-8", "surrogateescape"))
    return got.out()


def day_files(folder):
    return [p for p in sorted(folder.iterdir()) if p.suffix == ".csv" and re.fullmatch(r"\d{4}-\d\d-\d\d", p.stem)]


def calls(files, when, now):
    """The Tally of a host's day CSVs, by project, a session of one a row, however many the file splits it into (`usage-report
    branches` does, later): it counts as its last call's time, and weighs its calls on its file's day, which stays where a session goes on past midnight. A file that does not read whole is one row of no known
    owner. `days` are those read whole: what a project had on one is all it has there now; `unread` those that were not."""
    got, days, unread = Tally(now), [], []
    for path in files:
        raw, rows, sums = path.read_bytes(), [], {}
        try:
            reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
            if not {"project", "calls"} <= set(reader.fieldnames or []):
                raise ValueError("no usage columns")
            for r in reader:
                if None in r or any(v is None for v in r.values()):
                    raise ValueError("a torn row")
                if int(r["calls"] or 0):
                    n, last = sums.get((r.get("session"), r["project"]), (0, None))
                    t = when({"time": r.get("last")})
                    sums[r.get("session"), r["project"]] = n + int(r["calls"]), max((x for x in (last, t) if x is not None), default=None)
            rows = [([project], t, json.dumps([path.stem, session, project, n]).encode(), n, path.stem)
                    for (session, project), (n, t) in sums.items()]
            days.append(path.stem)
        except (ValueError, csv.Error):
            rows = [(None, None, raw)]
            unread.append(path.stem)
        for row in rows:
            got.add(*row)
    return dict(got.out(), days=days, unread=unread)


def read_copy(root, names, when, now):
    """What the records under ROOT say, per name: its newest row time, or `missing`, or `unread`."""
    out = {"newest": {}, "missing": [], "unread": [], "verdicts": None, "intake": None}
    for name in sorted(names):
        path = root / name
        try:
            if name == INTAKE:
                try:
                    out["intake"] = json.loads(path.read_bytes().decode("utf-8"))
                except (ValueError, RecursionError):
                    out["unread"].append(name)
                continue
            t = newest(path, when, now)
            out["newest"][name] = None if t is None else min(t, now)   # a row stamped ahead is read as now
            if name == VERDICTS:
                out["verdicts"] = verdicts(path, when, now)
        except (FileNotFoundError, NotADirectoryError):
            out["missing"].append(name)
        except OSError:
            out["unread"].append(name)
    return out


def _copy_word(root):
    """(classes left out, whether rows are held back, classes with a line that did not parse there, the days it holds) as
    the copy's own copy.json says. One from before copy.json cannot say what it lacks, so no wake is judged by it."""
    try:
        v = json.loads((root / "copy.json").read_text(encoding="utf-8"))
        days = v.get("window", WINDOW_DAYS)
        return [x for x in v["left_out"] if isinstance(x, str)], v["held"] is not False, list(v.get("torn") or ()), \
            days if isinstance(days, int) and 0 < days < 367 else 1
    except (OSError, ValueError, RecursionError, KeyError, TypeError, AttributeError):
        return ["calls", VERDICTS], True, [], WINDOW_DAYS


def _intake_order(v):
    """Sort key picking the fresher intake-state repo entry when pooling across hosts with no desk role."""
    if not isinstance(v, dict):
        return (-1, -1, "")
    rec = v.get("reconciled")
    rec_n = rec if isinstance(rec, (int, float)) and not isinstance(rec, bool) else -1
    since = v.get("since") if isinstance(v.get("since"), str) else ""
    return (rec_n, 1 if since else 0, since)


def _tip(root):
    try:
        return (root / ".tip").read_text().strip()
    except (OSError, ValueError):
        return None


# ---- the pool ------------------------------------------------------------------------------------------------------

class Pool:
    """Every host's records, read once: `copies` {mark: what read_copy says, with name, at (None for this host's live
    log), left_out, held}, `mine` the verdicts of this host's own copy (None where it cannot say them, `mine_why` the reason), `calls` {mark: Tally}, `keys` {project label of a call: the repo keys it may stand for}, `why`
    nothing pooled can be trusted here, `calls_why` for the day files, `short` why this host's own copy cannot say its calls."""

    def __init__(self, names, usage, when, fenced_by, stalled=None):
        """NAMES the records the lenses read; USAGE usage-report as a module or None; WHEN(row) its time or None; STALLED
        why the data folder did not answer earlier in this run, so it is not asked again."""
        self.now = dt.datetime.now().timestamp()
        stamped = functools.partial(self._epoch, when)
        here = usage.publish_host() if hasattr(usage, "publish_host") else common.host_name()   # the name its copy goes out under
        self.me, self.refs, self.why, self.calls_why, self.calls = mark_of(here), has_home(), None, None, {}
        self.stalled, self.keys, self.short, self.role_why, self._homes = False, {}, None, {}, {}   # stalled: the data folder did not answer in time
        self.mine, self.mine_why, self.span = None, None, WINDOW_DAYS   # span: the days the shortest copy here holds
        names = {*names, VERDICTS, INTAKE}
        self.copies = {self.me: dict(read_copy(Path(common.LOG_DIR), names, stamped, self.now),
                                     name=here, at=None, left_out=[], held=False)}
        if usage is None or self.refs and not hasattr(usage, "refs_stamp"):
            self.calls_why = "usage-report is not installed or does not load" if usage is None else "usage-report predates the hosts' records"
            self.why = self.calls_why if self.refs else None
            return
        if stalled:
            self.calls_why, self.why = stalled, stalled if self.refs else None
            return
        try:
            got = wakes.bounded(lambda: self._shared(names, usage, stamped, fenced_by), wakes.CALLS_BOUND)
            self.calls_why = None if got else "usage-report's data could not be read"
        except TimeoutError as e:
            got, self.calls_why, self.stalled = None, "usage-report's data folder: %s" % e, True
        except OSError as e:
            got, self.calls_why = None, "no child to read usage-report's data (%s)" % (e.strerror or type(e).__name__)
        got = got or {"copies": {}, "calls": {}, "keys": {}, "own": None, "at": None, "calls_why": self.calls_why, "short": None, "mine": None, "mine_why": None,
                      "span": WINDOW_DAYS}
        self.calls, self.calls_why, self.keys, self.short, self.mine = got["calls"], got["calls_why"], got["keys"], got["short"], got["mine"]
        self.mine_why, self.span = got["mine_why"], got["span"]
        mine = self.copies[self.me]
        for part in ("missing", "unread") if got["own"] else ():
            mine[part] = [n for n in mine[part] if n not in REVIEWS] + got["own"][part]
        if got["own"]:
            mine["newest"] = {**{n: t for n, t in mine["newest"].items() if n not in REVIEWS}, **got["own"]["newest"]}
        if self.refs:
            self.copies.update(got["copies"])
            age = None if got["at"] is None else (self.now - got["at"]) / 3600
            if age is None or age > FETCH_FRESH_H:
                self.why = got["calls_why"] or "the hosts' records %s" % (
                    "were never fetched here" if age is None else "were last fetched %.0f h ago, fresh within %d" % (age, FETCH_FRESH_H))
                self.calls_why = self.why
            for role in HOMES:   # a ref carries its writer's mark alone, so the name comes from the role where no row has it
                self.home(role)

    @staticmethod
    def _epoch(when, row):
        t = when(row)
        return None if t is None else t.timestamp()

    def _shared(self, names, usage, when, fenced_by):
        """The child's part: this host's review logs where they lie outside the log dir, the copies, and each host's day
        files: off the published refs alone where a queue home is set (never raw local or ssh folders, whose unfenced
        counts would hide later open calls), else the local and ssh folders. This host's `calls`, and `mine`, its verdicts,
        are None where its own copy is `short` of them, absent or late: its mark waits for a whole one."""
        data = Path(usage.data_dir())
        out = {"copies": {}, "calls": {}, "keys": {}, "own": None, "at": None, "calls_why": None, "short": None, "mine": None, "mine_why": "is not here",
               "span": WINDOW_DAYS}
        if data != Path(common.LOG_DIR):
            out["own"] = read_copy(data, [n for n in REVIEWS if n in names], when, self.now)
        folders, spans = {}, {}
        if self.refs:
            stamp = usage.refs_stamp({"data": data})
            out["at"] = when({"time": stamp.get("at")})
            out["short"] = "is not here"
            for mark, h in (stamp.get("hosts") or {}).items():
                if not isinstance(h, dict):
                    continue
                root = data / "refs" / mark
                here = h.get("commit") is not None and _tip(root) == h["commit"]
                left, held, torn, spans[mark] = _copy_word(root)
                out["span"] = min(out["span"], spans[mark])
                if mark == self.me:
                    folders[mark], aged = root / "calls", self._aged(h.get("at") or 0, COPY_FRESH_DAYS)
                    late = "is not here" if not here else aged and aged[1]
                    out["short"] = "goes short of its calls" if here and (held or "calls" in left) else late
                    out["mine_why"] = "goes short of its verdicts" if here and (held or VERDICTS in left) else late
                    if not out["mine_why"]:
                        got = copied(read_copy(root, [VERDICTS], when, self.now), torn, h["at"], True, spans[mark])
                        out["mine"], out["mine_why"] = got["verdicts"], "does not read" if got["unread"] else None
                    continue
                if not here:   # gone, or swapped since the stamp: no copy here
                    out["copies"][mark] = _not_here(h.get("name"))
                    continue
                out["copies"][mark] = dict(copied(read_copy(root, names, when, self.now), torn, h.get("at") or 0,
                                                  not held and VERDICTS not in left, spans[mark]),
                                           name=h.get("name"), at=h.get("at") or 0, left_out=left, held=held)
                folders[mark] = root / "calls"
        published = set(folders)
        try:
            if not self.refs:
                for host in sorted(data.iterdir()) if data.is_dir() else ():
                    if host.name not in ("refs", "export") and not fenced_by(host) and host.is_dir():
                        own = hasattr(usage, "this_host") and host.name == usage.this_host()   # the kernel's name, not the row's
                        folders.setdefault(self.me if own else mark_of(host.name), host / "calls")
            for mark, folder in folders.items():
                files = day_files(folder) if folder.is_dir() and not fenced_by(folder) else []
                if mark == self.me and out["short"]:
                    out["calls"][mark] = None
                elif files or mark in published:   # a copy with no day file: the host made no call in its window
                    got = out["calls"][mark] = calls(files, when, self.now)
                    if mark in published:
                        got["days"] = sorted({*got["days"], *window(stamp["hosts"][mark].get("at") or 0, spans[mark])} - {*got["unread"]})
        except OSError as e:
            out["calls_why"] = "the data folder does not read (%s)" % (e.strerror or type(e).__name__)
        for mark in published:   # another fetch may have swapped a copy while it was read: then nothing read of it counts
            if _tip(data / "refs" / mark) != stamp["hosts"][mark]["commit"]:
                if mark == self.me:
                    out["calls"][mark], out["mine"], out["short"], out["mine_why"] = None, None, "is not here", "is not here"
                else:
                    out["copies"][mark] = _not_here(stamp["hosts"][mark].get("name"))
                    out["calls"].pop(mark, None)
        # resolved here, in the child: a label may be a path on a mount that does not answer
        out["keys"] = {o: wakes.label_keys(o, usage._candidate_keys) for got in out["calls"].values() if got for o in {
            *got["by"], *(x for owners in got["odd"].values() for x in owners or ())}}
        return out

    def mark(self, host):
        """HOST's mark; this host's own whatever name its copy goes out under (USAGE_HOST)."""
        got = mark_of(host)
        return self.me if got == mark_of(common.host_name()) else got

    def _aged(self, at, days):
        """(state, words) of a copy made AT that is older than DAYS, or stamped so far ahead that its age is unknown, else None."""
        age = (self.now - at) / 86400
        if -age * 86400 > CLOCK_SLACK:
            return "inaccessible", "is stamped %.0f days ahead of this clock" % -age
        return ("stale", "is %.0f days old, fresh within %s" % (age, days)) if age > days else None

    def name(self, mark):
        return self.copies.get(mark, {}).get("name") or mark

    def home(self, role):
        """The mark of the one host whose copy counts for a source of ROLE; None where every host writes it, or none is
        named for the role, or the role's home cannot be told (then self.role_why[role] holds the refusal reason)."""
        if not role or not self.refs:
            return None
        if role in self._homes:
            return self._homes[role]
        key = HOMES[role]
        host, by, why = common.role_home(role, key)
        if host is None:
            if by == key and why == "%s names no host" % key:
                try:
                    p = Path(common.CONFIG) / key
                    if p.is_symlink() and not p.exists():
                        self.role_why[role] = "%s is a dangling link" % key
                    else:
                        self.role_why.pop(role, None)
                except OSError as e:
                    self.role_why[role] = "%s cannot be read (%s)" % (key, e.strerror or type(e).__name__)
            else:
                self.role_why[role] = why or "role %s has no known home" % role
            self._homes[role] = None
            return None
        self.role_why.pop(role, None)
        mark = self.mark(host)
        c = self.copies.setdefault(mark, {"name": host, "at": 0, "newest": {}, "missing": [], "unread": [], "left_out": [],
                                          "held": False, "verdicts": None, "intake": None, "absent": True})
        c["name"] = c["name"] or host
        self._homes[role] = mark
        return mark

    def late(self, mark, name, days):
        """(state, why) where MARK's copy cannot be leaned on for the record NAME, else None."""
        c = self.copies[mark]
        if c["at"] is None:   # this host's own log
            return ("inaccessible", "declared, and unreadable here") if name in c["unread"] else None
        if c.get("absent") or not c["at"]:
            return "inaccessible", "no copy of %s's records here" % self.name(mark)
        if name in c["left_out"] or name in c["unread"]:
            return "inaccessible", "%s's copy goes without it: it did not read there" % self.name(mark)
        if c["held"] and name in BY_SESSION:
            return "inaccessible", HELD % self.name(mark)
        aged = self._aged(c["at"], days)
        return aged and (aged[0], "%s's copy %s" % (self.name(mark), aged[1]))

    def grade(self, src):
        """(state, newest row time or None, why) of a pooled source over the hosts that write it: the newest row judges
        it, a host that cannot be read or is late is named, and a class with no row is `inaccessible`."""
        name, days = src["at"][len(ROOT):], src.get("fresh_days") or COPY_FRESH_DAYS
        if self.why:
            return "inaccessible", None, self.why
        role = src.get("role")
        home = self.home(role)
        if role and role in self.role_why:
            return "inaccessible", None, self.role_why[role]
        marks = [home] if home else [m for m, c in self.copies.items() if not c.get("absent")]
        times = [self.copies[m]["newest"].get(name) for m in marks]
        t = max((x for x in times if x is not None), default=None)
        t = None if t is None else dt.datetime.fromtimestamp(t).astimezone()
        bad = [x for x in (self.late(m, name, days) for m in marks) if x]
        gone = [w for st, w in bad if st == "inaccessible"]
        if gone or bad:
            return "inaccessible" if gone else "stale", t, "; ".join(gone or [w for _, w in bad])
        if t is None:
            if not self.refs and name in self.copies[self.me]["missing"]:
                return "source_missing", None, "nothing at the declared path"
            return "inaccessible", None, "no dated row in %s" % ("%s's copy" % self.name(home) if home else "any host's copy" if self.refs else "it")
        return "observed", t, None

    def intake(self):
        """(ops' per-repo cursors, None, None) off the desk's host (or every non-absent host's copy where none is named),
        or (None, `source_missing` | `inaccessible`, why)."""
        home = self.home("desk")
        if "desk" in self.role_why:
            return None, "inaccessible", self.role_why["desk"]
        marks = [home] if home else sorted(m for m, c in self.copies.items() if not c.get("absent"))
        found = []
        for mark in marks:
            c = self.copies[mark]
            if INTAKE in c["left_out"]:
                return None, "inaccessible", "%s's copy goes without intake-state.json: it did not read there" % self.name(mark)
            if INTAKE in c["missing"]:
                continue
            if isinstance(c["intake"], dict):
                found.append(c["intake"])
            else:
                return None, "inaccessible", "intake-state.json does not read"
        if not found:
            return None, "source_missing", "no intake-state.json beside the intake log"
        if len(found) == 1:
            return found[0], None, None
        merged = {}
        for doc in found:
            for k, v in (doc.get("repos") if isinstance(doc.get("repos"), dict) else {}).items():
                if k not in merged or _intake_order(v) > _intake_order(merged[k]):
                    merged[k] = v
        return {"repos": merged}, None, None

    def verdict_rows(self, live=False):
        """{mark: Tally, or None where it does not read} of the desk's host, or of each host that holds an ops-verdicts file
        where none is named. A copy that holds rows back or goes without the class is one not read: its mark stays, so what
        it held back still wakes once it comes. This host's are its own copy's, as every other host counts them; LIVE, where
        no copy holds the scope's rows, its own log's."""
        home = self.home("desk")
        if "desk" in self.role_why:
            return {"desk": None}
        rows = {m: None if c["held"] or VERDICTS in c["left_out"] else c["verdicts"] for m, c in self.copies.items()
                if home in (None, m) and (c["verdicts"] is not None or VERDICTS in c["left_out"] + c["unread"])}
        if self.refs and not live and home in (None, self.me) and (self.mine or self.me in rows):
            rows[self.me] = self.mine
        return rows

    def call_rows(self):
        """{mark: Tally, or None as in verdict_rows} of each host whose day files are here."""
        short = {m for m, c in self.copies.items() if c["held"] or "calls" in c["left_out"]}
        return {m: None if m in short else got for m, got in self.calls.items()}

    def unseen(self, hosts):
        """None, or why the calls of off-yard repos cannot be told here: HOSTS is {repo: the hosts that clone it}. A
        fresh copy with no day file is a host that made no call; one with no copy is unseen, whatever ssh folder of it stands
        here, as nothing says how old that is. This host's own copy is asked too, whichever hosts clone them: it may have worked
        on one all the same."""
        homeless = sorted(k for k, on in hosts.items() if not on)
        if self.calls_why or homeless:
            return self.calls_why or "no host clones " + ", ".join(homeless)
        missing, bad = [], ["this host's own copy " + self.short] if self.short else []
        for h in sorted(set().union(*hosts.values())):
            m = self.mark(h)
            if m == self.me and self.refs:
                continue
            if m not in self.calls:
                if self.refs and (m not in self.copies or self.copies[m].get("absent")):
                    bad.append("no copy of %s's records here" % h)
                else:
                    missing.append(h)
            elif m == self.me:
                continue
            elif m in self.copies and not self.copies[m].get("absent"):
                self.copies[m]["name"] = h
                late = self.late(m, "calls", COPY_FRESH_DAYS)
                if late or self.copies[m]["held"]:
                    bad.append(late[1] if late else HELD % h)
            elif self.refs:
                bad.append("no copy of %s's records here" % h)
        return "; ".join((["no day file here from " + ", ".join(missing)] if missing else []) + bad) or None


# ---- the marks a wake is judged by ---------------------------------------------------------------------------------

def owner_hash(owner):
    return hashlib.sha256(owner.encode("utf-8", "surrogateescape")).hexdigest()[:12]


def _weight(v):
    """The weight in a mark's day: a bare number, or the first of [weight, digest of the rows]. None for neither."""
    v = v[0] if isinstance(v, list) and len(v) == 2 else v
    return v if isinstance(v, int) else None


def a_mark(v):
    return isinstance(v, list) and len(v) == 3 and isinstance(v[0], (int, float)) and isinstance(v[1], dict) and \
        all(isinstance(d, dict) and all(_weight(n) is not None for n in d.values()) for d in v[1].values()) and \
        isinstance(v[2], list) and all(isinstance(h, str) for h in v[2])


def judge(tallies, old, ours, watched, since=None, unread_wakes=True):
    """(whether a row wakes, {mark: value}) over TALLIES {mark: Tally or None for one that did not read} against OLD, the
    baseline's marks of the class. OURS(owner) the scope's rows, WATCHED(owner) those of them that wake it. A value is
    [newest time of the scope's rows on the host, {owner's hash: {day: weight}} of the scope's owners, its rows no time
    places, each ever read]. A tally that names its `days` was read alike by every host, so what a day of them holds now is
    all there is: it is kept as [weight, digest], less than before where the copy lost rows, and any other rows than those
    wake, since a new one may stand where a lost one stood. Any other day keeps the most it weighed and wakes on more. A host with no mark is a change; a host not read keeps the
    mark it had, and wakes unless UNREAD_WAKES is off (its caller says which unread hosts matter). SINCE, a time, judges by it
    instead of the marks."""
    woke, marks = False, dict(old)
    for mark, got in tallies.items():
        if got is None:
            woke |= unread_wakes
            continue
        if got.get("none") and mark not in old:
            continue
        was = old.get(mark) if a_mark(old.get(mark)) else None
        seen = was[1] if was else {}
        by = {o: v for o, v in got["by"].items() if ours(o)}
        odd = {h: o for h, o in got["odd"].items() if o is None or any(ours(x) for x in o)}
        whole, sums, grown = set(got.get("days") or ()), got.get("sums") or {}, set()
        # a day outside those may come back with a later copy
        kept = {o: {d: n for d, n in days.items() if d not in whole} for o, days in seen.items()}
        for o, (_, days) in by.items():
            had, before = kept.setdefault(owner_hash(o), {}), seen.get(owner_hash(o), {})
            for d, n in days.items():
                now = [n, sums.get(o, {}).get(d)] if d in whole else max(n, _weight(before.get(d, 0)))
                if now != before.get(d) if d in whole else n > _weight(before.get(d, 0)):
                    grown.add(o)
                had[d] = now
        marks[mark] = [max([was[0] if was else 0, *(t for t, _ in by.values())]), kept, sorted({*odd, *(was[2] if was else ())})]
        mine = {o: v for o, v in by.items() if watched(o)}
        if since is not None:
            woke |= any(t > since for t, _ in mine.values()) or any(o is None or any(watched(x) for x in o) for o in odd.values())
        elif was is None:
            woke = True
        else:
            woke |= any(o in grown for o in mine) or \
                any(o is None or any(watched(x) for x in o) for h, o in odd.items() if h not in was[2])
    return woke, marks


def class_marks(hashes, cls):
    """{host mark: value} of CLS among a manifest's source_hashes, whose keys are `<class>:<host mark>`."""
    return {k[len(cls) + 1:]: v for k, v in hashes.items() if k.startswith(cls + ":") and MARK.fullmatch(k[len(cls) + 1:])}

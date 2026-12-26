"""step_capture — the fortnight `step-report` reads (queue-root-cause S21, R16, G2): captures, their union, their coverage.

The queue's ref keeps 14 UTC day files a host, so one read at the end cannot prove a fortnight. `take` saves a dated
capture on a host: this login's queue.jsonl and attempts.jsonl and the fleet's moves log since KEEP_DAYS ago, through the
scope's Fence, with capture.json saying who took it, when, from when, what the moves audit said and each file's digest.
It holds FIELDS alone, so no free text. A confidential scope's lie in the .git of its own checkout, inside its wall; the
rest beside this login's logs. Folders are 0700, files 0600; a half-written one keeps a dot name nothing reads.

`load` joins captures, live log folders and moves files into one row a line. Two copies of one moves line (store, uid) or
one receipt event that disagree are both left out and counted. `coverage` says whether [since, until) is all there:

  moves      captures that read the ref, each reaching back to the one before
  writers    each host whose moves lie in the window, or whose own audit says the ledger lacks some of its lines there, or
             holds some of days older than the capture that asked:
             `missing` (never captured), `late` (first captured inside the window: that capture is what proves its code
             writes every receipt), `unaudited` (its own captures that both read the ledger and found this host's copy
             whole on it do not reach over all of it, each up to SETTLE before itself and none back over a change of the
             queue's home, or a day one found short of its lines is whole in none), `gap` (its queue.jsonl, or its attempts.jsonl where it claimed or started, is not
             there over all of it). A host whose capture holds lines of its logs, and could not read the ledger or audit
             it, is one too with no move in hand: a scope's store may be on another host alone
  lost       lines of which the fence here can place no captured copy, or not the ship their `cohort` names, or finds a
             copy's own words at odds; a writer may be known by them alone
  contradictory   lines whose copies disagree
  local      events and receipts of a scope's node-local folder, which keeps no moves log: nothing says all of them are here

Only captures cover: live logs and moves files alone are one host's view. A host that ran only what no queue took is in
no moves line, so nothing here misses it; nor does it miss a line its own host could not place (a capture's `counts`), or
a host whose lines are in no capture and whose own audits had no answer.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
from collections import Counter
from collections.abc import Callable, Container, Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple, Optional

from step_report import COUNTS, OPEN, Fence, LeftOut, Refused, Row, json_lines, parsed

DAY = 86400
SETTLE = 600   # a move is stamped before its push lands, so a capture answers for the ledger up to this long before itself
KEEP_DAYS = 12   # what every host's moves still hold: dispatch-queue's audit_floor, LOG_DAYS - 1 - LOG_SKEW_DAYS
ROOT, MANIFEST, VERSION = "step-captures", "capture.json", 1
LOGS = ("queue", "attempts")
KINDS = ("moves", *LOGS)
# fixed once captures are armed: a queue event has no id, so its copies are one line only while they hold the same names
FIELDS = frozenset("""at t event key qid store host uid move op op_id actor by person state was id job_id lease lease_n n kind
    entry_kind entry_id branch repo road word outcome result code cls gate session tip end_tip attempt attempts next_id ended_job
    live_id live_job running_on claimed_by holder action priority park_code park_cls park_poison built held arm put_at
    queued_at event_at deferred_at claim_s card issue spawn confined origin placed
    dropped_replace closing offline answered cohort_out""".split())
CODES = ("outcome", "result", "code", "cls", "gate", "park_code")   # typed words, though the ledger spells some with spaces
CODE = re.compile(r"\w[\w.-]*(?: \w[\w.-]*){0,2}")
# what `moves --audit` says of each day it compared: the day, and the lines this host's copy has of it, held or some missing
SAID = re.compile(rb"(?:FINDING )?(\d{4}-\d\d-\d\d) .*?: (?:the ref holds this host's (\d+) line|\d+ of this host's (\d+) "
                  rb"line\(s\) are missing from the ref)")
HOME = re.compile(rb"^home (\w+)$", re.M)   # and which queue home it read, as a digest
# how a `result` opens where a text follows: the opening is what is kept of it
OPENS = re.compile(r"(busy|refused|clash|not|needs|held|pinned|unread|unknown|ran|queued already|retired host|claimed here)\b")
WHOLE = ("clean", "noted")   # the audits that found this host's copy of the days it holds whole on the ref
COHORT = ("kind", "ship", "repo", "doc", "step", "id", "at")
PARTS = {"drawn": ("from", "to", "cause"), "proof": ("road", "next_id", "next_job"),   # what is kept of a moves line's own dicts
         "landed": ("at", "pr", "head", "merge", "base", "tip", "sha")}
# two words a cut line says of what was cut: `cohort_out`, its `cohort` was not this scope's to name or did not resolve;
# `proved`, what a landed proof says of its merge on a departure, which PARTS keeps the road of (a new name: copies of one
# line cut before and after this was kept must not disagree)
STEP = re.compile(r"docs/(?!\S*\.\.)\S+ S\w+")
Run = Callable[[list[str]], tuple[Optional[int], bytes]]


class Capture(NamedTuple):
    host: str
    scope: str   # `*`, or a confidential scope's marker
    at: int
    start: int
    moves: str   # read, cached (an older fetch), torn, unread, short (it lacks this host's lines, which the audit found)
    audit: str   # clean, noted (clean, with a finding of something else than this host's lines since `start`), finding, cached,
    #              unread, no-copy (its own copy lacks a day it wrote, so that was not compared)
    first: dict[str, Optional[int]]   # each log's oldest line, None where the host had none
    counts: dict[str, Optional[dict[str, int]]]   # of the lines since `start`; None where the host had no such file
    listed: dict[str, list[int]]   # when this host's lines in the ledger it read were made, by day file, `start`'s own day on
    lacked: dict[str, int]   # of each day the audit found short of this host's lines, and each one before `start` it named, the lines
    #                          there should be by then
    home: str   # which queue home it read, "" where the audit did not say
    counted: int   # when that audit had answered: `lacked` counts lines made up to then


class Read(NamedTuple):
    rows: dict[str, list[Row]]   # by kind, oldest first
    captures: list[Capture]
    inputs: dict[str, list[Optional[dict[str, int]]]]
    contradictory: list[set[int]]   # each such line's times
    lost: list[set[Optional[int]]]   # each lost line's times
    cached: tuple[int, ...] = ()   # of each capture of a cached copy, its last line's time: it tells of nothing later


def stamp(line: Any) -> Optional[int]:
    t = line.get("at", line.get("t")) if isinstance(line, dict) else None
    return t if isinstance(t, int) and not isinstance(t, bool) else None


def words(line: dict[str, Any], names: Iterable[str]) -> dict[str, Any]:
    """LINE's NAMES whose value is a number, a flag or one word."""
    return {k: line[k] for k in names if k in line and (line[k] is None or isinstance(line[k], (int, float))
                                                      or (isinstance(line[k], str) and not re.search(r"\s", line[k])))}


def told(fence: Fence, row: Row) -> Optional[bool]:
    """Whether ROW's cohort is its own scope's to name: its doc may be in another repo, a confidential one's too. None
    where the fence cannot say; True where there is none."""
    cohort = row.line.get("cohort")
    if not isinstance(cohort, dict):
        return cohort is None
    doc = fence.doc_row(row)
    return None if doc is None else doc.scope == row.scope


def trimmed(fence: Fence, row: Row) -> Row:
    """ROW with FIELDS alone, saying its owner and repo so that another host's fence reads it as this one did."""
    codes = {k: row.line[k].replace(" ", "-") for k in CODES   # as attempts.py writes them
             if isinstance(row.line.get(k), str) and CODE.fullmatch(row.line[k])}
    result, offline = row.line.get("result"), row.line.get("offline")
    if isinstance(result, str):
        opens = OPENS.match(result)
        codes["result"] = opens.group(1).replace(" ", "-") if opens else codes.get("result", "other" if " " in result else result)
    line = words({**row.line, **codes, "offline": bool(offline) if isinstance(offline, str) else offline}, sorted(FIELDS & {*row.line}))
    if row.scope:
        line["origin"] = fence.common.scope_marker(row.scope)
    if row.key and isinstance(row.line.get("repo"), str):
        line["repo"] = row.line["repo"]   # with a space in it too: every reader judges the line by it
    if not row.key:
        line["repo"] = row.repo   # a receipt's is a path here, and known by its store alone once that is gone
        if not row.repo:
            del line["repo"]
    elif row.repo and not row.repo.startswith("/") and row.repo != line.get("repo"):
        line["placed"] = row.repo   # what its path, its worktree's name or its key alone says, only this host may know
    elif row.repo:
        line.pop("placed", None)   # another host's reading, where the line's own words say it here
    steps, cohort, own = row.line.get("steps"), row.line.get("cohort"), told(fence, row)
    if own and cohort is not None:
        line["cohort"] = words(cohort, COHORT)
    elif not own:
        line["cohort_out"] = True
    proof = row.line.get("proof")
    if isinstance(row.line.get("proved"), dict):
        line["proved"] = words(row.line["proved"], PARTS["landed"])
    elif row.line.get("move") == "depart" and isinstance(proof, dict) and proof.get("road") == "landed" and proof.keys() - {*PARTS["proof"]}:
        line["proved"] = words(proof, PARTS["landed"])   # a proof cut before this was kept says its road alone, and gets none
    line.update({k: words(row.line[k], names) for k, names in PARTS.items() if isinstance(row.line.get(k), dict)})
    if isinstance(steps, list) and own:   # a step's text has lost its doc's repo: beside a cohort, its doc's alone are known
        line["steps"] = [s for s in steps if isinstance(s, str) and STEP.fullmatch(s)
                         and (cohort is None or s.rpartition(" ")[0] == cohort.get("doc"))]
    return row._replace(line=line)


def log_lines(folder: Path, kind: str) -> Optional[Iterator[Any]]:
    """FOLDER's KIND log, None where it holds none; a folder or a link that does not read is no such answer."""
    path = folder / (kind + ".jsonl")
    try:
        os.stat(folder)
        os.lstat(path)
    except (OSError, ValueError) as x:
        if isinstance(x, FileNotFoundError) and os.path.isdir(folder):
            return None
        raise Refused("an input does not read", 4) from None
    return json_lines(path)


def marker(fence: Fence) -> str:
    return fence.common.scope_marker(fence.scope) if fence.scope in fence.secret else OPEN


def roots(fence: Fence, logs: Path) -> list[Path]:
    """Where this host may keep the scope's captures, the first where it writes them: for a confidential scope the .git of
    each checkout of its own here, its queue's first; [] where it has none, never where one does not read. One only a glob takes counts where it is listed."""
    if fence.scope not in fence.secret:
        return [logs / ROOT]
    out: list[Path] = []
    for repo in [fence.reg["scopes"][fence.scope].get("queue_repo"), *fence.entries[fence.scope], *sorted(fence.listed)]:
        if isinstance(repo, str) and repo and not fence.common.is_glob(repo):
            git = fence.common.PROJECTS / repo / ".git"
            try:
                row = fence.row({"repo": repo, "store": "direct"})
                if row.scope != fence.scope or not fence.holds(row.repo or repo):
                    continue
            except (LeftOut, OSError, RuntimeError, ValueError):
                continue
            try:
                here = stat.S_ISDIR(os.stat(git).st_mode)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except (OSError, ValueError):   # is_dir() would say there is none
                raise Refused("an input does not read", 4) from None
            if here and git / ROOT not in out:
                out.append(git / ROOT)
    return out


def take(fence: Fence, logs: Path, root: Path, host: str, at: int, run: Run, clock: Callable[[], float]) -> Capture:
    """Save one capture under ROOT. RUN calls dispatch-queue: (its exit, None for no answer; its stdout). CLOCK: the time now."""
    start = at - at % DAY - KEEP_DAYS * DAY
    scope = marker(fence)
    ask = ["moves", "--cached-code", "--store", "fleet" if scope == OPEN else "scope=" + scope.partition(":")[2]]
    since_day = dt.datetime.fromtimestamp(start, dt.timezone.utc).strftime("%Y-%m-%d")
    for _ in range(3):   # a write of this host's between the audit's two reads is a finding too
        audited, days = run([*ask, "--audit"])
        counted = max(at, int(clock()))
        said = {m[1].decode(): m for m in map(SAID.match, days.splitlines()) if m}
        lacked = {d: int(m[3] or m[2]) for d, m in said.items() if m[3] or d < since_day}   # an older day's lines are not in this capture
        recent = any(m[3] and d >= since_day for d, m in said.items())
        if audited != 3 or not recent:
            break
    code, out = run([*ask, "--json", "--since", str(start)])
    answers: dict[Optional[int], str] = {0: "read", 5: "cached"}
    moves = answers.get(code, "unread")
    audit = {0: "clean", 3: "finding" if recent else "noted", 5: "cached"}.get(audited, "unread")
    ledger = list(parsed(out.splitlines())) if moves != "unread" else None
    mine = [x for x in ledger or () if isinstance(x, dict) and x.get("host") == host]
    listed: dict[str, list[int]] = {}
    for x in mine:
        listed.setdefault(str(x.get("day")), []).append(stamp(x) or 0)
    if moves == "read" and not mine and any(m[2] and d >= since_day for d, m in said.items()):
        moves = "short"   # two calls, so two reads of the ref
    if audit in WHOLE and any(str(x.get("day")) not in said and (stamp(x) or 0) < at - SETTLE for x in mine):
        audit = "no-copy"   # of that day, or of all
    first: dict[str, Optional[int]] = {}
    counts: dict[str, Optional[dict[str, int]]] = {}
    digests: dict[str, str] = {}
    tmp = root / (".%d-%d" % (at, os.getpid()))
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        root.chmod(0o700)
        tmp.mkdir(mode=0o700)
        for kind in KINDS:
            lines = log_lines(logs, kind) if kind in LOGS else ledger
            seen: list[int] = []
            got = None if lines is None else fence.slice(_since(lines, start, seen, ("attempt",) if kind == "attempts" else ()))
            if kind in LOGS:
                first[kind] = min(seen, default=None)
            counts[kind] = None
            if got:
                kept = [trimmed(fence, r).line for r in got.rows if stamp(r.line) is not None]
                counts[kind] = {**got.counts, "kept": len(kept), "undated": len(got.rows) - len(kept),
                                "cohort": sum(told(fence, r) is None for r in got.rows)}   # kept without it
                digests[kind] = _write(tmp / (kind + ".jsonl"), "".join(json.dumps(x, sort_keys=True) + "\n" for x in kept))
        if (counts["moves"] or {}).get("torn"):
            moves = "torn"
        taken = Capture(host, scope, at, start, moves, audit, first, counts,
                        {d: ts for d, ts in listed.items() if d >= since_day}, lacked if audited in (0, 3) else {},   # a first day listed short makes nothing whole
                        "".join(m[1].decode() for m in [HOME.search(days)] if m), counted)
        _write(tmp / MANIFEST, json.dumps({"v": VERSION, **taken._asdict(), "sha256": digests}, sort_keys=True))
        tmp.rename(root / ("%s-%s" % (dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ"),
                                      re.sub(r"[^a-z0-9._-]", "_", host))))
    except OSError:
        raise Refused("a capture could not be written", 4) from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return taken


def _since(lines: Iterable[Any], start: int, seen: list[int], dates: tuple[str, ...]) -> Iterator[Any]:
    """LINES from START on; one with no time stands where the line before it does. Noted in SEEN: the times of those that
    date the log, DATES' events (all, for none): a receipt but `attempt` may be written with an earlier time than its own."""
    at = start
    for line in lines:
        t = stamp(line)
        if t is not None:
            at = t
            if not dates or line.get("event") in dates:
                seen.append(t)
        if at >= start:
            yield line


def _write(path: Path, text: str) -> str:
    data = text.encode("utf-8")
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())   # before the rename that makes it a capture
    return hashlib.sha256(data).hexdigest()


def _captures(folder: Path) -> list[Path]:
    """The captures FOLDER is, holds, or keeps under ROOT. One this login may not look into is refused, never passed over
    (as a glob or `exists` would)."""
    def there(p: Path) -> bool:
        try:
            os.stat(p / MANIFEST)
        except (FileNotFoundError, NotADirectoryError):
            return False
        return True

    try:
        near = [folder / name for name in os.listdir(folder)]
        if folder / ROOT in near:
            near += [folder / ROOT / name for name in os.listdir(folder / ROOT)]
        return sorted(p for p in (folder, *near) if (p is folder or not p.name.startswith(".")) and there(p))
    except (OSError, ValueError):
        raise Refused("an input does not read", 4) from None


def _opened(folder: Path, scope: str) -> Capture:
    """The capture in FOLDER, each of its files whole where it is SCOPE's: a cut one of another scope's is not read."""
    try:
        got = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        c = Capture(*(got[k] for k in Capture._fields))
        whole = got["v"] == VERSION and all(isinstance(x, str) for x in (c.host, c.scope, c.moves, c.audit, c.home)) \
            and all(isinstance(x, int) for x in (c.at, c.start, c.counted)) and set(c.first) == set(LOGS) and set(c.counts) == set(KINDS) \
            and all(x is None or isinstance(x, int) for x in [*c.first.values(), *c.lacked.values(), *(t for ts in c.listed.values() for t in ts)]) \
            and set(got["sha256"]) == {k for k in KINDS if c.counts[k] is not None} \
            and all(hashlib.sha256((folder / (k + ".jsonl")).read_bytes()).hexdigest() == x
                    for k, x in got["sha256"].items() if c.scope == scope)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        whole = False
    if not whole:
        raise Refused("a capture does not read", 4)
    return c


def _name(kind: str, line: dict[str, Any]) -> tuple[str, ...]:
    """What names LINE: its store and id, else its whole text, for an event of the queue's log, which has no id. `placed` is
    how one host read a line, so no copy is told apart by it."""
    store = max(line.get("store") or "", *((line.get(k) or "").rpartition(":")[0] for k in ("key", "qid")))
    if kind == "moves" and line.get("uid"):
        return (store, str(line["uid"]))
    if kind == "attempts" and line.get("attempt"):
        return (store, str(line["attempt"]), str(line.get("event")))
    return (json.dumps({k: v for k, v in line.items() if k != "placed"}, sort_keys=True),)


def _union(kind: str, sources: list[list[Row]], listed: Container[Optional[str]] = ()
           ) -> tuple[list[Row], dict[tuple[str, ...], set[int]], set[tuple[str, ...]]]:
    """(one row a line, the times of each line whose copies disagree, every line's name). One with no id that a single source
    holds twice stays two. A copy that knows the line's repo goes before one that does not; two that know it as different
    repos disagree, but for a line with no key whose repo one alone knows as LISTED: its worktree went between the two."""
    named: dict[tuple[str, ...], Row] = {}
    bad: dict[tuple[str, ...], set[int]] = {}
    most: Counter[tuple[str, ...]] = Counter()
    for rows in sources:
        here: Counter[tuple[str, ...]] = Counter()
        for row in rows:
            name = _name(kind, row.line)
            here[name] = here[name] + 1 if len(name) == 1 else 1
            old = named.setdefault(name, row)
            apart = {k for k in old.line.keys() & row.line.keys() if old.line[k] != row.line[k]}
            knows = old if row.repo is None or ("placed" in old.line and "placed" not in row.line) else row
            line = {**old.line, **row.line}
            if "repo" in apart and not row.key and (old.repo in listed) != (row.repo in listed):
                apart.discard("repo")
                knows = old if old.repo in listed else row
                line["repo"] = knows.repo
            if apart:
                bad.setdefault(name, set()).update((stamp(old.line) or 0, stamp(row.line) or 0))
            named[name] = knows._replace(line=line)
        most |= here
    out = [r for n, r in named.items() if n not in bad for _ in range(most[n])]
    return sorted(out, key=lambda r: stamp(r.line) or 0), bad, set(named)


def load(fence: Fence, folders: Iterable[Path], moves: Iterable[Path]) -> Read:
    """Everything the scope may read in FOLDERS (live logs, captures or both) and the MOVES files. A line with no time is
    left out, as `undated`."""
    inputs: dict[str, list[Optional[dict[str, int]]]] = {k: [] for k in (*LOGS, "moves")}
    sources: dict[str, list[list[Row]]] = {k: [] for k in KINDS}
    captures: dict[Path, Capture] = {}
    cached: list[int] = []
    most: dict[str, Counter[tuple[str, ...]]] = {k: Counter() for k in KINDS}   # the lost lines, by name
    times: dict[tuple[str, ...], set[Optional[int]]] = {}
    hidden: dict[str, set[tuple[str, ...]]] = {k: set() for k in KINDS}   # the lines one copy says are a confidential scope's
    split: dict[str, set[tuple[str, ...]]] = {k: set() for k in KINDS}   # those of which one copy's parts disagree: no row
    untold: set[tuple[str, ...]] = set()   # those whose cohort is not known here, which no copy without it makes good
    openly = fence.scope not in fence.secret

    def add(kind: str, lines: Iterable[Any], captured: bool = False) -> dict[str, int]:
        dated, counts = [], dict.fromkeys((*COUNTS, "undated"), 0)
        lost: Counter[tuple[str, ...]] = Counter()
        for line in lines:
            got = fence.slice([line])
            said = "undated" if got.rows and stamp(line) is None else next(k for k, n in got.counts.items() if n)
            counts[said] += 1
            if said == "outside":
                row = fence.row(line) if openly else None
                if row and row.scope:   # its name as written, and as a capture that read it as open would have cut it
                    cut = {k: v for k, v in trimmed(fence, row).line.items() if k != "origin"}
                    hidden[kind].update((_name(kind, line), _name(kind, cut)))
            elif said == "kept" and not (captured and told(fence, got.rows[0]) is None):
                dated.append(trimmed(fence, got.rows[0]))
            elif captured:   # its own host placed it, and its cohort
                name = _name(kind, line) if isinstance(line, dict) else ("",)
                lost[name] += 1
                if said == "kept":
                    untold.add(name)
                elif said == "conflict" and openly:   # over a confidential scope, where `placed` is one's
                    split[kind].add(name)
                times.setdefault(name, set()).add(stamp(line))
        sources[kind].append(dated)
        most[kind] |= lost
        return counts

    for folder in folders:
        found = _captures(folder)
        if folder not in found and folder.name != ROOT:   # else its logs are the captures' own
            for kind in LOGS:
                lines = log_lines(folder, kind)
                inputs[kind].append(None if lines is None else add(kind, lines))
        for path in found:
            c = _opened(path, marker(fence))
            if c.scope == marker(fence) and path.resolve() not in captures:
                captures[path.resolve()] = c
                for kind in KINDS:
                    if c.counts[kind] is not None:
                        add(kind, json_lines(path / (kind + ".jsonl")), captured=True)
                if c.moves == "cached" and c.counts["moves"] is not None:   # this scope's lines, or its own host's of any
                    cached.append(max([stamp(r.line) or 0 for r in sources["moves"][-1]] + [t for ts in c.listed.values() for t in ts], default=0))
    for path in moves:
        inputs["moves"].append(add("moves", json_lines(path)))
    joined = {k: _union(k, [[r for r in rows if _name(k, r.line) not in no] for rows in sources[k]], fence.listed)
              for k in KINDS for no in (hidden[k] | split[k],)}
    return Read({k: rows for k, (rows, *_) in joined.items()}, sorted(captures.values(), key=lambda c: (c.at, c.host)), inputs,
                [t for _, bad, _ in joined.values() for t in bad.values()],
                [times[n] for k in KINDS for n, m in most[k].items()
                 if n not in hidden[k] and (n in untold or n not in joined[k][2]) for _ in range(m)], tuple(cached))


def covered(spans: Iterable[tuple[int, int]], since: int, until: int) -> bool:
    """True where SPANS, each reaching back to the one before, hold all of [since, until)."""
    at = since
    for a, b in sorted(spans):
        if a > at:
            break
        at = max(at, b)
    return at >= until


def _log_spans(caps: list[Capture], kind: str) -> list[tuple[int, int]]:
    """What each of one host's captures holds of its KIND log, whose first line is where it starts: a log made anew since
    the capture before leaves a gap; one first made since then, or not yet, does not."""
    out: list[tuple[int, int]] = []
    none_at: Optional[int] = None   # the capture before, where it saw no log
    for c in caps:
        first = c.first[kind]
        begins = [t for t in (first, none_at) if t is not None]
        out.append((max(c.start, min(begins)) if begins else c.at, c.at))
        none_at = c.at if first is None else None
    return out


def _logged(caps: list[Capture], kind: str, wrote: list[int], since: int, until: int) -> bool:
    """True where CAPS hold all their host's KIND log has of [since, until). WROTE: when the host did what that log records,
    from its first capture on. After a capture that saw no log, the log there was none of until the next one, or until its
    first line there, was lost, not empty, where one of those is SETTLE before that: the move is stamped first. One before
    the window counts where the captures from there on still saw no log in it, whatever the one before it saw: its run may
    end in it. A log that no line of dates is there, but the ends it holds may be other runs': a claim made since the
    capture that saw none counts too."""
    none: list[tuple[int, int]] = []
    last = None   # of the captures in a row that saw no log, the latest
    for c, after in reversed(list(zip(caps, caps[1:]))):
        first = after.first[kind]
        gone = first is None and after.counts.get(kind) is None
        last = (last or after.at) if gone else None
        if (c.first[kind] is None or (gone and after.at <= since)) and (last or first or after.at) >= since:
            none.append((c.at, after.at if first is None else first))
    return covered(_log_spans(caps, kind), since, until) \
        and not any(a - SETTLE <= t < b - SETTLE for a, b in none for t in wrote)


def _day(at: int) -> str:
    return dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime("%Y-%m-%d")


def _restored(caps: list[Capture], since: int, until: int) -> bool:
    """True where each day of [since, until) that one of a host's CAPS found short of its lines is whole in one of them,
    read from the same home. The host's next write puts them back from its copy, and a copy lost before that leaves later audits nothing to miss. Lines
    made since that audit make up for none."""
    return all(any(o.moves == "read" and o.home == c.home and sum(t <= c.counted for t in o.listed.get(d, ())) >= n for o in caps)
               for c in caps for d, n in c.lacked.items() if _day(since) <= d <= _day(until - 1))


def _reach(caps: list[Capture], audited: bool) -> list[tuple[int, int]]:
    """What each of one host's CAPS that read the ledger (AUDITED: and found this host's copy whole on it) answers for. The
    ledger of another home than the one before holds nothing of the time before it: that reaches back to the change's
    first capture alone, and so does the first home known where a capture before it could not say its own."""
    out, home, floor = [], "", 0
    for c in caps:
        if c.home and c.home != home:
            floor, home = c.at if home or c is not caps[0] else 0, c.home
        if c.moves == "read" and (c.audit in WHOLE if audited else c.home):   # one that cannot say its home may be past a change
            out.append((max(c.start, floor), c.at - SETTLE))
    return out


def coverage(read: Read, since: int, until: int) -> dict[str, Any]:
    """Whether READ holds all of [since, until), and what of it is not there; counts alone, no host's name."""
    wrote: dict[str, list[int]] = {}
    ran: dict[str, list[int]] = {}   # a run claimed before the window may end in it
    for row in read.rows["moves"]:
        t = stamp(row.line) or 0
        if t < until:
            wrote.setdefault(str(row.line.get("host")), []).append(t)
            if row.line.get("move") in ("claim", "start"):
                ran.setdefault(str(row.line.get("host")), []).append(t)
    hosts = {h for h, at in wrote.items() if max(at) >= since} | {   # the lines the ledger lacks may be all it wrote
        c.host for c in read.captures if (c.moves == "short" and c.start < until and c.at > since)
        or any(_day(since) <= d <= _day(until - 1) for d in c.lacked)
        or ((c.moves != "read" or c.audit in ("unread", "cached")) and c.start < until and c.at > since and any((c.counts[k] or {}).get("kept") for k in LOGS))}
    writers = dict.fromkeys(("covered", "missing", "late", "unaudited", "gap"), 0)
    for host in hosts:
        caps = [c for c in read.captures if c.host == host]
        writers["missing" if not caps else "late" if caps[0].at > since
                else "unaudited" if not covered(_reach(caps, True), since, until)   # what one read proves whole, another host's need not hold
                or not _restored(caps, since, until)
                else "gap" if not _logged(caps, "queue", [t for t in wrote.get(host, []) if t >= since] + ran.get(host, []), since, until)
                or (host in ran and not _logged(caps, "attempts", ran[host], since, until)) else "covered"] += 1
    moves = covered([x for h in {c.host for c in read.captures} for x in _reach([c for c in read.captures if c.host == h], False)],
                    since, until)
    contradictory = sum(any(since <= t < until for t in times) for times in read.contradictory)
    lost = sum(any(t is None or since <= t < until for t in times) for times in read.lost)
    local = sum(r.store.startswith("local=") and since <= (stamp(r.line) or 0) < until for k in LOGS for r in read.rows[k])
    return {"complete": moves and writers["covered"] == len(hosts) and not (contradictory or lost or local), "moves": moves,
            "writers": writers, "contradictory": contradictory, "lost": lost, "local": local}

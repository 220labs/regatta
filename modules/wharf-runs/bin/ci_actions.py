"""Bounded, read-only answers from GitHub Actions: a JSON object or the log of one job (park-wakes-redo S41), and whole
listings of runs, attempts, jobs, statuses and check runs (S42), by docs/park-wakes-redo-2026-12-22/ci-comparison.md.
Internal, never a command: the CI comparison's readers build on it.

Evidence is whole or it is `Unknown`. A call that is refused, cut by the deadline, past its size or not readable raises
`Unknown`, whose text is a fixed reason: never a byte of the answer or of gh's stderr, which may hold a token, a URL or a
name. Every call of one `Actions` shares the deadline it was made with (a park pass's `until`); at the deadline or past a
size its gh is killed with its process group and reaped before the call ends. They share MAX_REQUESTS too. Nothing here
writes: every request is a GET on github.com, of a path in PATHS or of one job's log.

A listing is every row GitHub counts, each once, or `Unknown`: never a prefix. It hides nothing by state, so a pending,
failed or cancelled row is in it, and it comes in the order of its ids, which is no order of time.
"""
from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import selectors
import signal
import subprocess
import time
from typing import NamedTuple
from urllib.parse import urlencode

import check_ci   # beside this file: who imports this by name has its folder on the path

check_ci.core_path.require()
import common  # noqa: E402, F401 — at import the core takes the gh gate and its no-token out of the environment

MAX_BYTES = 4 * 1024 * 1024   # of one answer's raw bytes, a job's log or a JSON page
MAX_ERR = 64 * 1024   # gh says a refusal in a line or two: more is no gh this can read
REAP_S = 5   # a killed process stuck in the kernel is left behind past this
OUT_OF_TIME = "out of time"
MAX_REQUESTS = 120   # of one Actions: a park pass has 120 s for all its proofs, and a login 5,000 requests an hour
PER_PAGE, MAX_ROWS = 100, 1000   # GitHub gives a search's first 1,000 rows; the page after them says it counts 0
COUNT_CAP = 2500   # and it counts no further than this (seen 2026-12-26: two days of 1,576 and 1,639 runs count 2,500)
MAX_DEPTH = 24   # halvings of one window: enough to bring half a year down to a second
SPAN_S = 7 * 86400   # the comparison's window on either side of a failure: it spans Sunday, which has no nightly

ID, SHA, STAMP = r"[1-9]\d{0,18}", r"[0-9a-f]{40}", r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}")
PATHS = re.compile("|".join((
    "actions/jobs/" + ID,
    "actions/runs/%s(?:/attempts/%s(?:/jobs)?)?" % (ID, ID),
    r"actions/workflows/[A-Za-z0-9_-]+\.ya?ml/runs",
    "commits/%s/(?:status|check-runs)" % SHA)), re.ASCII)
QUERY = {name: re.compile(shape, re.ASCII) for name, shape in (
    ("per_page", r"[1-9]\d?|100"), ("page", r"[1-9]\d{0,3}"), ("event", "pull_request|push|schedule"),
    ("head_sha", SHA), ("branch", r"[^\x00-\x20\x7f\ud800-\udfff]{1,255}"), ("created", r"%s\.\.%s" % (STAMP, STAMP)),
    ("filter", "latest|all"))}
STATUS_RE = re.compile(r"^gh: .*\bHTTP (\d{3})\b", re.M)
# what turns gh's stderr into a trace, or its JSON into coloured text
NOISE = ("GH_DEBUG", "DEBUG", "GH_FORCE_TTY", "CLICOLOR_FORCE")


class Unknown(Exception):
    """No whole answer. Its text is safe to print and to put on the shared queue."""


class Log(NamedTuple):
    job: dict   # the API's own row of the job: a log line supplies no identity
    text: str
    sha256: str   # of the raw bytes, before any decoding


def at(stamp: object) -> int:
    """GitHub's `2026-12-01T00:00:00Z`, in seconds."""
    if isinstance(stamp, str) and re.fullmatch(STAMP, stamp, re.ASCII):
        with contextlib.suppress(ValueError, OverflowError):
            return int(datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z").timestamp())
    raise Unknown("a time that does not read")


def _stamp(second: int) -> str:
    with contextlib.suppress(ValueError, OverflowError):   # before year 1: Go's zero time less a week
        return datetime.fromtimestamp(second, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    raise Unknown("a time that does not read")


def around(failed: str, now: str) -> "tuple[str, str]":
    """The comparison's window of creation times, both ends in it: SPAN_S either side of FAILED, and none past NOW, the
    time of reading. A release's is (the recorded red's creation, NOW)."""
    first, last = at(failed), at(now)
    if last < first:
        raise Unknown("the failure is later than the time of reading")
    return _stamp(first - SPAN_S), _stamp(min(first + SPAN_S, last))


def _count(n: object) -> bool:
    return type(n) is int and n > 0


def _whole(rows: list) -> list:
    """ROWS by id, each there once: a row that moved between two pages is read twice, and another not at all."""
    if len({r["id"] for r in rows}) != len(rows):
        raise Unknown("a listing repeats a row")
    return sorted(rows, key=lambda r: r["id"])


def _refused(rc: int, err: bytes) -> Unknown:
    said = err.decode("utf-8", "replace")
    status = STATUS_RE.findall(said)
    if status and status[-1] in ("404", "410"):   # GitHub answers 404 too where the login may not see it
        return Unknown("gone, or not this login's to read (HTTP %s)" % status[-1])
    parts = [check_ci.gh_refusal(said) or "exit %d" % rc] + ["HTTP " + s for s in status[-1:]]
    return Unknown("refused (%s)" % ", ".join(parts))


def _end(p: subprocess.Popen) -> None:
    """Kill what still runs of P's group and reap P. A leader that ended unreaped still names its group, so a helper
    that outlived it, holding the pipe, goes too; a GET has nothing to clean up, so no TERM first."""
    if p.returncode is None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(p.pid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.wait(timeout=REAP_S)
    p.stdout.close()
    p.stderr.close()


class Actions:
    """GETs of one repository, SLUG (`owner/name`), all of them ended by UNTIL, a time.monotonic() time."""

    def __init__(self, slug: str, until: float) -> None:
        if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug):
            raise Unknown("no repository name")
        self.slug, self.until, self.requests = slug, until, 0

    def _left(self) -> float:
        left = self.until - time.monotonic()
        if left <= 0:
            raise Unknown(OUT_OF_TIME)
        return left

    def _run(self, path: str, *flags: str) -> "tuple[int, bytes, bytes]":
        """gh's exit, stdout and stderr, each whole and within its bound, or Unknown."""
        self._left()
        if self.requests >= MAX_REQUESTS:
            raise Unknown("out of requests (%d)" % MAX_REQUESTS)
        self.requests += 1
        env = {k: v for k, v in os.environ.items() if k not in NOISE}
        try:
            p = subprocess.Popen(("gh", "api", "repos/%s/%s" % (self.slug, path), "--method", "GET",
                                  "--hostname", "github.com", *flags),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 start_new_session=True, env=dict(env, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1"))
        except OSError as x:
            raise Unknown("gh did not start (%s)" % type(x).__name__) from None
        out, err = bytearray(), bytearray()
        try:
            with selectors.DefaultSelector() as pipes:
                pipes.register(p.stdout, selectors.EVENT_READ, (out, MAX_BYTES, "the answer"))
                pipes.register(p.stderr, selectors.EVENT_READ, (err, MAX_ERR, "gh's stderr"))
                while pipes.get_map():
                    for key, _ in pipes.select(self._left()):
                        got, most, what = key.data
                        chunk = os.read(key.fd, 65536)
                        got += chunk
                        if len(got) > most:
                            raise Unknown("%s is past %d bytes" % (what, most))
                        if not chunk:
                            pipes.unregister(key.fileobj)
            rc = p.wait(timeout=self._left())
        except subprocess.TimeoutExpired:   # both pipes closed, and it stays
            raise Unknown(OUT_OF_TIME) from None
        finally:
            _end(p)
        return rc, bytes(out), bytes(err)

    def json(self, path: str, **query: object) -> dict:
        """The JSON object at PATH, one of PATHS, asked with QUERY's fields alone."""
        if not isinstance(path, str) or not PATHS.fullmatch(path):
            raise Unknown("no path this reads")
        for name, value in query.items():
            # a None or a list has a text too, and a branch may be spelled as that text
            if type(value) not in (str, int) or name not in QUERY or not QUERY[name].fullmatch(str(value)):
                raise Unknown("no query this asks")
        rc, out, err = self._run(path + ("?" + urlencode(query) if query else ""))
        if rc:
            raise _refused(rc, err)
        try:
            body = json.loads(out.decode("utf-8"))
        except (ValueError, RecursionError):   # bad UTF-8 is a ValueError too
            body = None
        if not isinstance(body, dict):
            raise Unknown("the answer is no JSON object")
        return body

    def job(self, job_id: int, run_id: int, attempt: int) -> dict:
        """The job JOB_ID as the API has it, only where it is of RUN_ID's ATTEMPT: a rerun gives a job a new id."""
        want = (job_id, run_id, attempt)
        if not all(map(_count, want)):
            raise Unknown("no job, run or attempt number")
        row = self.json("actions/jobs/%d" % job_id)
        if (row.get("id"), row.get("run_id"), row.get("run_attempt")) != want:
            raise Unknown("the job is not that run attempt's")
        return row

    def log(self, job_id: int, run_id: int, attempt: int, listed: "dict | None" = None) -> Log:
        """The whole log of that one job, once it has ended. LISTED is its row as `jobs` just gave it: no second read."""
        row = self.job(job_id, run_id, attempt) if listed is None else listed
        if (row.get("id"), row.get("run_id"), row.get("run_attempt")) != (job_id, run_id, attempt):
            raise Unknown("the job is not that run attempt's")
        if row.get("status") != "completed":
            raise Unknown("the job has not ended")
        path = "actions/jobs/%d/logs" % job_id
        # gh refuses an answer holding terminal escapes, as most logs do, unless told to pass them; an older gh has
        # neither the flag nor that refusal
        rc, out, err = self._run(path, "--allow-escape-sequences")
        if rc and b"unknown flag" in err:
            rc, out, err = self._run(path)
        if rc:
            raise _refused(rc, err)
        try:
            text = out.decode("utf-8")
        except UnicodeDecodeError:
            raise Unknown("the log is not UTF-8") from None
        if not text.strip():
            raise Unknown("the log is empty")
        return Log(row, text, hashlib.sha256(out).hexdigest())

    def _rows(self, path: str, key: str, of: "str | None" = None, **query: object) -> "tuple[int, list | None]":
        """GitHub's count at PATH and every row it counts, or None for the rows where they are past MAX_ROWS. OF is the
        commit each page must name, where the rows themselves name none."""
        total, rows = None, []
        while total is None or len(rows) < total:
            body = self.json(path, **query, per_page=PER_PAGE, page=len(rows) // PER_PAGE + 1)
            count, got = body.get("total_count"), body.get(key)
            if type(count) is not int or count < 0 or not isinstance(got, list) \
                    or not all(isinstance(r, dict) and _count(r.get("id")) for r in got):
                raise Unknown("a listing that does not read")
            if of is not None and body.get("sha") != of:
                raise Unknown("a listing of another commit")
            if total not in (None, count):
                raise Unknown("the listing changed while it was read")
            total = count
            if total > MAX_ROWS:
                return total, None
            if len(got) != min(PER_PAGE, total - len(rows)):
                raise Unknown("a page of the listing is not whole")
            rows += got
        return total, rows

    def _all(self, path: str, key: str, **query: object) -> list:
        total, rows = self._rows(path, key, **query)
        if rows is None:
            raise Unknown("a listing of more than %d rows" % MAX_ROWS)
        return _whole(rows)

    def _window(self, path: str, first: int, last: int, depth: int, **query: object) -> list:
        """The runs created from second FIRST to second LAST, both included; past MAX_ROWS, from its two halves."""
        total, rows = self._rows(path, "workflow_runs", **query, created="%s..%s" % (_stamp(first), _stamp(last)))
        if rows is not None:
            if not all(first <= at(r.get("created_at")) <= last for r in rows):
                raise Unknown("a run from outside the window asked for")
            return rows
        if first == last:
            raise Unknown("more than %d runs in one second" % MAX_ROWS)
        if depth >= MAX_DEPTH:
            raise Unknown("a window halved %d times" % MAX_DEPTH)
        mid = (first + last) // 2
        rows = [r for half in ((first, mid), (mid + 1, last)) for r in self._window(path, *half, depth + 1, **query)]
        if len(rows) != total and not len(rows) > total == COUNT_CAP:
            raise Unknown("the halves of a window do not add up to it")
        return rows

    def runs(self, workflow: str, event: str, *, head_sha: "str | None" = None, branch: "str | None" = None,
             created: "tuple[str, str] | None" = None) -> list:
        """Every run of the file WORKFLOW for EVENT, of the exact HEAD_SHA, on BRANCH, or created in the window CREATED
        (its first and last second). A run is one row, at its newest attempt with its first one's creation time."""
        path = "actions/workflows/%s/runs" % workflow
        asked = {"event": event, **{k: v for k, v in (("head_sha", head_sha), ("branch", branch)) if v is not None}}
        if created is not None:
            first, last = map(at, created)
            if first > last:
                raise Unknown("a window that ends before it starts")
            rows = _whole(self._window(path, first, last, 0, **asked))
        elif head_sha is not None:
            rows = self._all(path, "workflow_runs", **asked)
        else:
            raise Unknown("neither a head nor a window to list")
        for r in rows:
            if not _count(r.get("run_number")) or not _count(r.get("run_attempt")) \
                    or any(r.get("head_branch" if k == "branch" else k) != v for k, v in asked.items()):
                raise Unknown("a run that is not of what was asked for")
        return rows

    def run(self, run_id: int, attempt: "int | None" = None) -> dict:
        """The run RUN_ID at its newest attempt, or at ATTEMPT."""
        if not _count(run_id) or not (attempt is None or _count(attempt)):
            raise Unknown("no run or attempt number")
        row = self.json("actions/runs/%d" % run_id + ("" if attempt is None else "/attempts/%d" % attempt))
        if row.get("id") != run_id or not _count(row.get("run_number")) or not _count(row.get("run_attempt")) \
                or attempt not in (None, row["run_attempt"]):
            raise Unknown("the answer is not that run attempt")
        return row

    def attempts(self, run_id: int) -> list:
        """Every attempt of RUN_ID, the first one first, each from its own address: the run's row mixes two of them."""
        now = self.run(run_id)
        rows = [self.run(run_id, n) for n in range(1, now["run_attempt"] + 1)]
        if self.run(run_id)["run_attempt"] != now["run_attempt"]:
            raise Unknown("the run was started again while it was read")
        if any(r.get(k) != now.get(k) for r in rows for k in ("run_number", "head_sha")):
            raise Unknown("the attempts are not of one run")
        return rows

    def jobs(self, run_id: int, attempt: int) -> list:
        """Every job GitHub lists for that attempt. A rerun of the failed jobs alone lists the others again, under new ids
        and the new attempt, with their old runner and times (docs/ci-solid-2026-12-04/probes): they did not run in it."""
        if not _count(run_id) or not _count(attempt):
            raise Unknown("no run or attempt number")
        rows = self._all("actions/runs/%d/attempts/%d/jobs" % (run_id, attempt), "jobs")
        if not all(r.get("run_id") == run_id and _count(r.get("run_attempt")) and r["run_attempt"] <= attempt
                   for r in rows):
            raise Unknown("a job that is not of that run attempt")
        return rows

    def statuses(self, sha: str) -> list:
        """The newest status of each context on the commit SHA."""
        return self._all("commits/%s/status" % sha, "statuses", of=sha)

    def check_runs(self, sha: str, which: str = "all") -> list:
        """Every check run on the commit SHA, or with `latest` as WHICH GitHub's pick of the newest: a name may still come
        more than once, as two runs of a workflow on one head each give theirs."""
        rows = self._all("commits/%s/check-runs" % sha, "check_runs", filter=which)
        if any(r.get("head_sha") != sha for r in rows):
            raise Unknown("a check run of another commit")
        return rows
